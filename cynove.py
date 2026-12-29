"""Driver minimal pour la caméra USB Cynove USBCAM MIC 2M (MICV3-9131, 17db:9195).

    import cynove

    with cynove.Camera(800) as cam:       # 800, 1280 ou 1600 pixels de large
        image = cam.lire()                # octets UYVY, 2 par pixel
        cam.regler("exposition", 80)

Dépend seulement de libusb (python -m pip install libusb-package).

Les échanges USB reproduisent ceux du driver Linux GPL "ovcynove" 215 de Cynove
(Jean-Philippe François, Damien Lebrun). Ce fichier est donc aussi sous GPL v2.
"""
import ctypes as C
import ctypes.util
import logging
import os
import queue
import struct
import sys
import threading
import time

VID, PID = 0x17DB, 0x9195
WINDOWS = sys.platform == "win32"
log = logging.getLogger("cynove")

# Réglages : (minimum, maximum, valeur de départ)
REGLAGES = {
    "exposition": (10, 150, 60),   # luminosité visée par l'exposition automatique
    "pose": (0, 80, 0),            # temps de pose en ms ; 0 = automatique
    "antistries": (0, 60, 50),     # fréquence du secteur : 50, 60, ou 0 pour rien
}

# --- Séquences du driver d'origine : couples (wIndex, wValue) ---------------
PLL = [(0x00B5, 0xA345), (0x80C4, 0xE3A1), (0x14AF, 0x14C8)]
MODES = {
    1600: [(0x008B, 0x7E7A), (0x2790, 0x5151), (0x06D8, 0x2550),
           (0x27C5, 0xB30A), (0x043D, 0x4845), (0xA111, 0x84D3)],
    1280: [(0x0004, 0xFAF5), (0x2761, 0x49A0), (0x0530, 0x69F8),
           (0x278B, 0xE644), (0x0351, 0x2359), (0xA18D, 0xD04F)],
    800: [(0x0040, 0xF2B1), (0x27BD, 0x1078), (0x038A, 0xA862),
          (0x27C3, 0xF600), (0x02AB, 0x053B), (0xA166, 0x94A4)],
}
AB = [(0x005D, 0x53AD), (0x05A5, 0x3AC0), (0x0050, 0x94A1),
      (0xA174, 0xFBB1), (0x0095, 0x315F), (0xA1E9, 0x992B)]
BA = [(0xA1EB, 0x902E), (0x0000, 0x32C9), (0xA1DF, 0x571D), (0x0014, 0x44E4)]
GC = [(0xA101, 0xABC4), (0x0078, 0xF2B5)]
# largeur : (hauteur, réglage USB, paquets vides consécutifs = fin d'image)
TAILLES = {800: (600, 1, 4), 1280: (960, 2, 2), 1600: (1200, 1, 2)}


class Erreur(Exception):
    """Caméra absente, débranchée, ou qui refuse une commande."""


# --- libusb par ctypes ------------------------------------------------------
class IsoDesc(C.Structure):
    _fields_ = [("length", C.c_uint), ("actual_length", C.c_uint), ("status", C.c_int)]


NPAQ, NTRANS = 64, 32  # 32 x 8 ms : un quart de seconde de réserve
FUNC = C.WINFUNCTYPE if WINDOWS else C.CFUNCTYPE
CB = FUNC(None, C.c_void_p)


class Timeval(C.Structure):
    _fields_ = [("s", C.c_long), ("us", C.c_int if sys.platform == "darwin" else C.c_long)]


class Transfer(C.Structure):
    _fields_ = [("dev_handle", C.c_void_p), ("flags", C.c_uint8),
                ("endpoint", C.c_ubyte), ("type", C.c_ubyte), ("timeout", C.c_uint),
                ("status", C.c_int), ("length", C.c_int), ("actual_length", C.c_int),
                ("callback", CB), ("user_data", C.c_void_p), ("buffer", C.c_void_p),
                ("num_iso_packets", C.c_int), ("iso", IsoDesc * NPAQ)]


def charger_libusb():
    chemins = []
    if os.environ.get("LIBUSB"):
        chemins.append(os.environ["LIBUSB"])
    try:
        import libusb_package
        chemins.append(str(libusb_package.get_library_path()))
    except Exception:
        pass
    chemins += [ctypes.util.find_library("usb-1.0"), "libusb-1.0.so.0",
                "/opt/homebrew/lib/libusb-1.0.dylib", "/usr/local/lib/libusb-1.0.dylib"]
    for ch in chemins:
        if not ch:
            continue
        try:
            lib = (C.WinDLL if WINDOWS else C.CDLL)(ch)
        except OSError:
            continue
        P, I = C.c_void_p, C.c_int
        for nom, res, args in (
                ("init", I, [P]),
                ("open_device_with_vid_pid", P, [P, C.c_uint16, C.c_uint16]),
                ("close", None, [P]), ("get_device", P, [P]),
                ("get_device_speed", I, [P]),
                ("set_auto_detach_kernel_driver", I, [P, I]),
                ("claim_interface", I, [P, I]), ("release_interface", I, [P, I]),
                ("set_interface_alt_setting", I, [P, I, I]),
                ("control_transfer", I, [P, C.c_uint8, C.c_uint8, C.c_uint16,
                                         C.c_uint16, P, C.c_uint16, C.c_uint]),
                ("alloc_transfer", P, [I]), ("submit_transfer", I, [P]),
                ("cancel_transfer", I, [P]), ("handle_events_timeout", I, [P, P]),
                ("error_name", C.c_char_p, [I])):
            f = getattr(lib, "libusb_" + nom)
            f.restype, f.argtypes = res, args
        log.info("libusb : %s", ch)
        return lib
    raise Erreur("libusb est introuvable. Tape :  %s -m pip install libusb-package"
                 % ("py" if WINDOWS else "python3"))


# --- Caméra -----------------------------------------------------------------
class Camera:
    """Ouvre la caméra et la garde ouverte, même si on la débranche un instant.

    Un seul fil d'exécution (_vie) parle à l'USB. Les autres lui confient leurs
    demandes avec _demander().
    """

    def __init__(self, largeur=800, attendre=True):
        if largeur not in TAILLES:
            raise ValueError("largeur possible : 800, 1280 ou 1600")
        self.largeur = largeur
        self.hauteur, self.alt, self.vides_max = TAILLES[largeur]
        self.taille = self.largeur * self.hauteur * 2
        self.reglages = {nom: depart for nom, (_a, _b, depart) in REGLAGES.items()}
        self.pret, self.message, self.fin = False, "démarrage", False
        self.numero, self.derniere, self.nouvelle = 0, None, threading.Condition()
        self.nb = dict(paquets=0, pleins=0, erreurs=0, courtes=0)
        self.reprises, self.ligne_ms, self.premiere = 0, None, 0
        self.tampon, self.vides, self.synchro = bytearray(), 0, False
        self.usb, self.ctx, self.h_usb = None, C.c_void_p(), None
        self.gen, self.panne, self.garde = 0, None, []
        self.vivants, self.dernier = 0, 0.0
        self.demandes, self.brut = queue.Queue(), queue.Queue()
        self._lancer()
        fin = time.monotonic() + 15
        while attendre and not self.pret:
            time.sleep(0.05)
            if time.monotonic() > fin or self.reprises > 2:
                self.fermer()
                raise Erreur(self.message)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fermer()

    def lire(self, apres=None, delai=5):
        """Attendre et renvoyer une nouvelle image (octets UYVY).

        apres : numéro de la dernière image déjà vue (par défaut, la plus récente).
        """
        with self.nouvelle:
            vu = self.numero if apres is None else apres
            if not self.nouvelle.wait_for(lambda: self.numero != vu and self.derniere, delai):
                raise Erreur(self.message or "aucune image reçue")
            return self.derniere

    def regler(self, nom, valeur):
        """Changer un réglage de REGLAGES. Renvoie la valeur retenue."""
        mini, maxi, _depart = REGLAGES[nom]
        valeur = min(max(int(valeur), mini), maxi)
        if nom == "antistries" and valeur not in (0, 50, 60):
            raise ValueError("antistries : 0, 50 ou 60")
        self.reglages[nom] = valeur
        try:
            self._demander(self._regler, nom, valeur)
        except Erreur:
            log.info("%s sera appliqué à la reprise", nom)
        return valeur

    def mesures(self):
        """Ce que voit l'exposition automatique : luminosité (0-255), pose, gain.

        Une luminosité bien plus basse que le réglage "exposition" veut dire
        que la scène est trop sombre pour la caméra.
        """
        return self._demander(self._mesures)

    def nom_err(self, r):
        return self.usb.libusb_error_name(r).decode()

    # --- Fil USB -------------------------------------------------------------
    def _lancer(self):
        self.usb = charger_libusb()
        r = self.usb.libusb_init(C.byref(self.ctx))
        if r < 0:
            raise Erreur("libusb_init : " + self.nom_err(r))
        threading.Thread(target=self._images, daemon=True).start()
        self.fil = threading.Thread(target=self._vie, daemon=True)
        self.fil.start()

    def _vie(self):
        while not self.fin:
            try:
                self.ouvrir()
                self.initialiser()
                self.format(800)
                if self.largeur != 800:
                    self.format(self.largeur)
                self.demarrer()
                self._appliquer()
                self.pret, self.message = True, ""
                log.info("Caméra prête.")
                while not self.fin:
                    self.pomper(0.01)
                    self._une_demande()
            except Erreur as e:
                if str(e) != self.message:
                    log.info("Interruption : %s" % e)
                self.message = str(e)
            except Exception as e:
                self.message = "erreur interne : %r" % e
                log.info(self.message)
            self.pret = False
            self.fermer_usb()
            if not self.fin:
                self.reprises += 1
                time.sleep(0.5)

    def _une_demande(self):
        try:
            fonction, args, boite = self.demandes.get_nowait()
        except queue.Empty:
            return
        try:
            boite.put((fonction(*args), None))
        except Erreur as e:
            boite.put((None, str(e)))
            raise

    def _demander(self, fonction, *args):
        if not self.pret:
            raise Erreur(self.message or "caméra pas encore prête")
        boite = queue.Queue()
        self.demandes.put((fonction, args, boite))
        try:
            res, err = boite.get(timeout=12)
        except queue.Empty:
            raise Erreur("pas de réponse, la caméra redémarre")
        if err:
            raise Erreur(err)
        return res

    def pomper(self, duree):
        """Attendre sans jamais arrêter la réception des images."""
        fin = time.monotonic() + duree
        while True:
            reste = max(0.0, fin - time.monotonic())
            tv = Timeval(0, int(min(reste, 0.05) * 1e6))
            r = self.usb.libusb_handle_events_timeout(self.ctx, C.byref(tv))
            if r < 0 and r != -10:
                raise Erreur("événements USB : " + self.nom_err(r))
            self.verifier()
            if time.monotonic() >= fin:
                return

    def verifier(self):
        if self.panne:
            raise Erreur(self.panne)
        if self.vivants and time.monotonic() - self.dernier > 2:
            raise Erreur("la caméra n'envoie plus rien")

    def ouvrir(self):
        u = self.usb
        self.panne, self.vivants = None, 0
        self.h_usb = u.libusb_open_device_with_vid_pid(self.ctx, VID, PID)
        if not self.h_usb:
            aide = ("Sinon, installe le driver WinUSB avec Zadig." if WINDOWS
                    else "Sinon, relance la commande avec sudo devant.")
            raise Erreur("Caméra absente ou accès refusé. Vérifie le branchement. " + aide)
        log.info("Caméra ouverte (vitesse USB : %d, attendu 3)"
            % u.libusb_get_device_speed(u.libusb_get_device(self.h_usb)))
        u.libusb_set_auto_detach_kernel_driver(self.h_usb, 1)
        r = u.libusb_claim_interface(self.h_usb, 0)
        if r < 0:
            raise Erreur("Le système garde la caméra pour lui (%s). Essaie avec sudo." % self.nom_err(r))

    def fermer_usb(self):
        if not self.h_usb:
            return
        u = self.usb
        self.gen += 1  # les transferts en cours ne seront plus relancés
        for p, _t in self.garde[-NTRANS:]:
            u.libusb_cancel_transfer(p)
        fin = time.monotonic() + 0.5
        while self.vivants > 0 and time.monotonic() < fin:
            tv = Timeval(0, 20000)
            u.libusb_handle_events_timeout(self.ctx, C.byref(tv))
        u.libusb_set_interface_alt_setting(self.h_usb, 0, 0)
        u.libusb_release_interface(self.h_usb, 0)
        u.libusb_close(self.h_usb)
        self.h_usb = None

    def fermer(self):
        """Arrêter la caméra et la libérer."""
        self.fin = True
        self.fil.join(4)
        self.brut.put(None)  # réveiller le fil des images

    def _ctrl(self, req, index, valeur):
        buf = (C.c_ubyte * 2)()
        r = self.usb.libusb_control_transfer(self.h_usb, 0xC0, req, valeur, index, buf, 2, 3000)
        return r, (buf[0] << 8) | buf[1]

    def lire_registre(self, reg):
        r, v = self._ctrl(0xB3, reg, 0)
        if r < 0:
            log.info("lecture 0x%02x : %s" % (reg, self.nom_err(r)))
            return -1
        return v

    def ecrire(self, index, valeur):
        for _ in range(2):  # le driver d'origine essaie aussi deux fois
            r, _v = self._ctrl(0xB4, index, valeur)
            if r >= 0:
                return
        raise Erreur("écriture 0x%04x : %s" % (index, self.nom_err(r)))

    def ecrire_simple(self, reg, valeur):
        self.ecrire((valeur & 0xFF00) | reg, 0x8800 | (valeur & 0xFF))

    def suite(self, table):
        for i, v in table:
            self.ecrire(i, v)

    def attendre_etat(self, voulu):
        fin, v = time.time() + 5, -1
        while time.time() < fin:
            v = self.lire_registre(0xC8)
            if v == voulu:
                return
            self.pomper(0.01)
        raise Erreur("le capteur reste dans l'état %d au lieu de %d" % (v, voulu))

    def initialiser(self):
        self.ecrire_simple(0xF0, 0)
        ident = self.lire_registre(0x00)
        log.info("Registre 0 du capteur : 0x%04x (0x1519 = MT9D131)" % (ident & 0xFFFF))
        if self.lire_registre(0x0D) == 0:
            self.lire_registre(0xF5)
        self.suite(PLL)
        self.pomper(0.1)
        self.ecrire_simple(0x65, 0)

    def format(self, largeur):
        for essai in range(4):
            try:
                self._format(largeur)
                log.info("Format %d x %d accepté" % (largeur, TAILLES[largeur][0]))
                return
            except Erreur as e:
                log.info("format %d, essai %d : %s" % (largeur, essai + 1, e))
        raise Erreur("le capteur refuse le format %d" % largeur)

    def _format(self, largeur):
        grand = largeur != 800
        self.suite(MODES[largeur])
        etat = max(self.lire_registre(0xC8), 0)
        log.info("état du capteur : %d" % etat)
        if (etat == 3 and not grand) or (etat == 7 and grand):
            self.suite(GC)
        elif grand:
            self.suite(AB[:1])
            self.pomper(0.001)
            self.suite(AB[2:5])
            self.pomper(0.010)
            self.suite(AB[5:])
            self.attendre_etat(7)
        else:
            self.suite(BA[:3])
            self.attendre_etat(3)
            self.suite(BA[3:])

    # --- Réglages (variables internes du MT9D131) ----------------------------
    VARS = {"seq.mode": 0xA102, "seq.fd": 0xA12A, "ae.minIndex": 0xA20D,
            "ae.maxIndex": 0xA20E, "ae.maxR12": 0x220B, "ae.saut": 0xA209, "ae.vitesse": 0xA20A,
            "ae.cible": 0xA206, "fd.mode": 0xA404, "fd.pas60": 0x2411, "fd.pas50": 0x2413}

    def var_lire(self, adr):
        self.ecrire_simple(0xC6, adr)
        return self.lire_registre(0xC8)

    def var_ecrire(self, nom, valeur):
        self.ecrire_simple(0xC6, self.VARS[nom])
        self.ecrire_simple(0xC8, valeur)
        relu = self.var_lire(self.VARS[nom])
        if nom == "fd.mode" and relu >= 0:  # les autres bits sont des témoins
            relu &= 0xC0
            valeur &= 0xC0
        if relu != valeur:
            log.info("  %s : ecrit %d, relu %d" % (nom, valeur, relu))
        return relu == valeur

    def mesurer_ligne(self):
        """Durée d'une ligne du capteur, déduite du flux USB (1 paquet = 0,125 ms)."""
        fin = time.time() + 6
        while self.numero < self.premiere + 3 and time.time() < fin:
            self.pomper(0.05)
        p0, i0 = self.nb["pleins"], self.numero
        while self.numero < i0 + 15 and time.time() < fin:
            self.pomper(0.05)
        n = self.numero - i0
        if n < 5:
            raise Erreur("pas assez d'images reçues")
        self.ligne_ms = (self.nb["pleins"] - p0) * 0.125 / n / (600 if self.largeur == 800 else 1200)
        log.info("Durée d'une ligne : %.4f ms" % self.ligne_ms)

    def lire_pose(self):
        self.ecrire_simple(0xF0, 0)
        n = self.lire_registre(0x09)
        self.ecrire_simple(0xF0, 1)
        return n

    def poser(self, ms):
        self.ecrire_simple(0xF0, 0)
        self.ecrire_simple(0x09, max(1, int(round(ms / self.ligne_ms))))
        self.ecrire_simple(0xF0, 1)

    def _mesures(self):
        self.ecrire_simple(0xF0, 1)
        return {"luminosite": self.var_lire(0xA21B), "gain": self.var_lire(0xA21F),
                "pose_ms": round(self.lire_pose() * self.ligne_ms, 1)}

    def _antistries(self, hz):
        if self.ligne_ms is None:
            self.mesurer_ligne()
        vals = {"fd.pas50": 188, "fd.pas60": 157, "fd.mode": 2, "ae.minIndex": 0, "seq.fd": 2}
        if hz:
            vals = {"fd.pas50": int(round(10 / self.ligne_ms)),
                    "fd.pas60": int(round(500 / 60 / self.ligne_ms)),
                    "fd.mode": 0xC0 if hz == 50 else 0x80, "ae.minIndex": 1, "seq.fd": 1}
        # Exposition automatique : jusqu'à 8 pas de 10 ms (au-delà, la cadence
        # baisserait), et adaptation plus rapide que d'origine (2 et 8).
        vals.update({"ae.maxIndex": 8, "ae.maxR12": 1200, "ae.saut": 1, "ae.vitesse": 32})
        for nom, v in vals.items():
            self.var_ecrire(nom, v)
        self.ecrire_simple(0xC6, 0xA103)  # seq.cmd = 6 : appliquer
        self.ecrire_simple(0xC8, 6)
        self.pomper(0.8)

    def _regler(self, nom, v):
        self.ecrire_simple(0xF0, 1)  # page des variables
        if nom == "exposition":
            self.var_ecrire("ae.cible", v)
        elif nom == "pose":
            self.var_ecrire("seq.mode", 14 if v else 15)  # bit 0 : exposition auto
            if v:
                self.poser(v)
        elif nom == "antistries":
            self._antistries(v)
            if self.reglages["pose"]:
                self.poser(self.reglages["pose"])
        log.info("%s = %d", nom, v)

    def _appliquer(self):
        """Au démarrage et après une coupure : remettre les réglages voulus."""
        for nom in ("antistries", "exposition", "pose"):
            self._regler(nom, self.reglages[nom])

    # --- Réception des images ------------------------------------------------
    def demarrer(self):
        u = self.usb
        r = u.libusb_set_interface_alt_setting(self.h_usb, 0, self.alt)
        if r < 0:
            raise Erreur("réglage USB %d : %s" % (self.alt, self.nom_err(r)))
        self.pas = {1: 3000, 2: 2880}[self.alt]
        self.gen += 1
        self.brut.put(None)  # repartir sur une nouvelle image
        self.premiere = self.numero
        cb = CB(lambda p, gen=self.gen: self._recu(p, gen))
        nouveaux = []
        for _ in range(NTRANS):
            p = u.libusb_alloc_transfer(NPAQ)
            t = C.cast(p, C.POINTER(Transfer)).contents
            buf = C.create_string_buffer(self.pas * NPAQ)
            t.dev_handle, t.endpoint, t.type = self.h_usb, 0x82, 1
            t.timeout, t.length = 0, self.pas * NPAQ
            t.callback, t.buffer = cb, C.addressof(buf)
            t.num_iso_packets = NPAQ
            for d in t.iso:
                d.length = self.pas
            nouveaux.append((p, (buf, cb)))
        # Garder aussi la série précédente : un transfert perdu peut encore exister
        self.garde = self.garde[-NTRANS:] + nouveaux
        self.dernier = time.monotonic()
        for p, _t in nouveaux:
            r = u.libusb_submit_transfer(p)
            if r < 0:
                raise Erreur("lancement du flux : " + self.nom_err(r))
            self.vivants += 1

    def _recu(self, p, gen):
        """Appelé par libusb : copier, relancer, rien de plus."""
        try:
            t = C.cast(p, C.POINTER(Transfer)).contents
            if gen != self.gen:
                self.vivants -= 1
                return
            if t.status in (0, 1):
                if t.status == 0:
                    self.brut.put((C.string_at(C.addressof(t.iso), 12 * NPAQ),
                                   C.string_at(t.buffer, t.length)))
                self.dernier = time.monotonic()
                C.memset(t.buffer, 0, t.length)
                r = self.usb.libusb_submit_transfer(p)
                if r == 0:
                    return
                self.panne = "relance du flux : " + self.nom_err(r)
            else:
                self.panne = "flux interrompu (code %d)" % t.status
        except Exception as e:  # ne jamais laisser remonter dans libusb
            self.panne = repr(e)
        self.vivants -= 1

    # --- Fil images : reconstituer les images à partir des paquets -----------
    def _images(self):
        while not self.fin:
            lot = self.brut.get()
            if lot is None or self.brut.qsize() > 100:
                self.tampon, self.synchro, self.vides = bytearray(), False, 0
                continue
            infos, brut = lot
            pas, pos = len(brut) // NPAQ, 0
            for _l, n, statut in struct.iter_unpack("=IIi", infos):
                # Comme le driver d'origine : l'erreur "protocole" (1) est normale
                # avec cette caméra, y compris sans données (= pause entre images).
                if statut in (0, 1):
                    if statut and n == pas:
                        # longueur non fiable : retirer les tiers restés à zéro
                        while n > 0 and brut[pos + n - 1] == 0 and brut[pos + n - 2] == 0:
                            n -= pas // 3
                    self._paquet(brut[pos:pos + n])
                if statut:
                    self.nb["erreurs"] += 1
                pos += pas

    def _publier(self, image):
        with self.nouvelle:
            self.derniere = image
            self.numero += 1
            self.nouvelle.notify_all()

    def _paquet(self, data):
        self.nb["paquets"] += 1
        if data:
            self.nb["pleins"] += 1
            self.vides = 0
            if self.synchro:
                self.tampon += data
            return
        self.vides += 1
        if self.vides != self.vides_max + 1:
            return
        # Assez de paquets vides : fin d'image
        n = len(self.tampon)
        if self.synchro and n:
            if n >= self.taille:
                self._publier(bytes(self.tampon[:self.taille]))
            else:
                self.nb["courtes"] += 1
                if n >= self.taille // 2:  # incomplète : montrer quand même, fin en gris
                    self._publier(bytes(self.tampon) + b"\x80" * (self.taille - n))
        self.tampon = bytearray()
        self.synchro = True
