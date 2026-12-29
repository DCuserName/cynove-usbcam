#!/usr/bin/env python3
"""Affiche l'image d'une camera Cynove USBCAM MIC 2M (MICV3-9131, USB 17db:9195).

Usage :  python3 camera_cynove.py [800|1280|1600]
L'image s'ouvre dans le navigateur (http://127.0.0.1:8765). Ctrl+C pour arreter.

Les echanges USB reproduisent ceux du driver Linux GPL "ovcynove" 215 de Cynove
(Jean-Philippe Francois, Damien Lebrun). Ce programme est donc aussi sous GPL v2.
"""
import ctypes as C
import ctypes.util
import json
import os
import platform
import queue
import struct
import sys
import threading
import time
import webbrowser
from urllib.parse import parse_qs, urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VID, PID, PORT = 0x17DB, 0x9195, 8765
ICI = os.path.dirname(os.path.abspath(__file__))
WINDOWS = sys.platform == "win32"

# --- Sequences du driver d'origine : couples (wIndex, wValue) ---------------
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
# Reglages d'image du driver : adresses, puis valeurs 0 a 255 deja codees
SAT = [(0x00A6, 0x5157), (0xA373, 0xFFE7)]
GAMMA_A = [(0x003E, 0x29CF), (0xA72E, 0xCDAB)]
GAMMA_B = [(0xA768, 0xBAEA)]
RAFRAICHIR = [(0xA101, 0xABC4), (0x0078, 0xF2B5), (0xA374, 0xFBE0)]
MIROIR = [(0x0051, 0xE3A1), (0x0377, 0x4657), (0x0363, 0x7C41)]  # page, non, oui
_v = (
    "000ac2c2006b54a2009cf85600a41b6f00b0e87c0014e7d900658dab00dc761300ed5a2d000e2ecf"
    "001f63dd00ac336f00d89f1c0098c95d004c9a8a006366a4000032d8008c0d550075b7af0095314e"
    "008c5850008da35000ed5a3300d8250700935d4300ab057a00e61734008c585f00e8e93c00c55e10"
    "004bd49d000fabd8003ab2d20020cdc90060c68a00ca9b2100e2b40e006b5486003711d9004e0ea1"
    "00718291005874b9004741a5002b21c800843d6000badc5f000e87e8003a70dd00e8e91000223edb"
    "0033a1c9004741bc0056e1aa003cfcc10091676f00223edd009c016c00b37e420065ea9700badc49"
    "00146be000939666006b8f9d00ee381900e35c6b00102a99006aece00065b0ee00783bf4007afbf7"
    "0000328e00cfaf40001c3c9c006b54ea006aece80093181000c9db4d00e35c6600870201000d1a8a"
    "0033feab002643bf007afbe0003cfaa700aaaa36000a3a97007afbe4000629990069d1f90085e614"
    "00ab0539001c3c8f008b7c1f006894fd002075b60021d8b6005cbef4009a6133007b89d100f6f95d"
    "00e35c4f0067bbca008aa82400e7994800a20f0200c395620047b1e50011ebb200eef14a00cbb36e"
    "00ab050d003aef9d002ef796000300ba00e8e9520033a188000a3ab60075e5c80035ca8b00da0b65"
    "0087cb370083d032003d488f00c1477200ea645e005dbde800521fe4005123e600321e7a008aa8c3"
    "002c1c66008b7bc000ea64a60041c50c0001144f00ac73e300ed5aad0041c50000c55e8700c24b81"
    "00177953001f635a00783b3e003a707d00ea64b2000b24520037116d00839ed800a609fa00badce7"
    "00aaaaf4004bd41400cbac9b0078f22900a41bf600b310e000cfaf9b00783b2d00ac33fa0020cd77"
    "0069e30100ef5086003d485700c147aa00ef158300e35c8e0067bb0900376f5800782218004e192f"
    "0066ba0400ca9ba900ba7dde0064f50100da0bbc0056e131000d1a75002c1c5500fb7f810051232a"
    "009cf8e00006297b009cf8e20090a4ef00a41bd4001d136c00afb5dd0035ca4600e34e9700b0e8c5"
    "001598630000327700ee38e60038e0310017791d00aa4da100843d8800b534b800c6bcc800345f3b"
    "00e34ee300f877f9003cfa3e0087cb84001a6c1e00ab05ae00cbaccd00268621002b213300922b8b"
    "00aaaab0000d1a16004d555100cba2d6005cbe42003a702500afb5bf00ac73bd00783b6a00ae04bd"
    "00e35cf70094d381002136370068947f00cbb3e300cfafe60045e26f0017f03c00eae4c600839eae"
    "002c4f020000322f00ef15cf006f494e00b0fd920071825200e34ec7001aa93f00210807003a701d"
    "004bd473003ab20300898ab30006293d006b5457003d4800004c9a72007e0a4100c6bcf600bed58f"
    "004e0e7c009318a0008aa8be002c441900cbacfd00745b43"
)
VALEURS = [(int(_v[i:i + 4], 16), int(_v[i + 4:i + 8], 16)) for i in range(0, 2048, 8)]
BORNES = {"cible": (10, 150), "manuel": (0, 1), "pose": (1, 80), "saturation": (0, 127),
          "contraste": (0, 4), "gamma": (0, 2), "miroir": (0, 1)}
# Etat normal du capteur : il garde les reglages tant qu'il est branche
NORMAL = {"cible": 60, "manuel": 0, "pose": 40, "saturation": 127,
          "contraste": 3, "gamma": 2, "miroir": 0}
# largeur : (hauteur, reglage USB, paquets vides consecutifs = fin d'image)
TAILLES = {800: (600, 1, 4), 1280: (960, 2, 2), 1600: (1200, 1, 2)}

_journal = open(os.path.join(ICI, "journal.txt"), "w", encoding="utf-8")


def log(msg):
    print(msg, flush=True)
    _journal.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
    _journal.flush()


class Erreur(Exception):
    pass


# --- libusb par ctypes ------------------------------------------------------
class IsoDesc(C.Structure):
    _fields_ = [("length", C.c_uint), ("actual_length", C.c_uint), ("status", C.c_int)]


NPAQ, NTRANS = 64, 32  # 32 x 8 ms : un quart de seconde de reserve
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
                ("init", I, [P]), ("exit", None, [P]),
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
        log("libusb : %s" % ch)
        return lib
    raise Erreur("libusb est introuvable. Tape :  %s -m pip install libusb-package"
                 % ("py" if WINDOWS else "python3"))


# --- Camera -----------------------------------------------------------------
class Camera:
    """Un seul fil d'execution (_vie) parle a l'USB : images, reglages et reprises.

    Les autres lui confient leurs demandes avec demander().
    """

    def __init__(self, largeur):
        self.l = largeur
        self.h, self.alt, self.vides_max = TAILLES[largeur]
        self.taille = self.l * self.h * 2
        self.derniere, self.numero = None, 0
        self.tampon, self.vides, self.synchro = bytearray(), 0, False
        self.nb = dict(paquets=0, pleins=0, erreurs=0, octets=0, courtes=0)
        self.plus_grande, self.reprises = 0, 0
        self.usb, self.ctx, self.h_usb = None, C.c_void_p(), None
        self.gen, self.panne, self.garde = 0, None, []
        self.vivants, self.dernier = 0, 0.0
        self.message, self.fin = "Demarrage...", False
        self.ligne_ms, self.hz, self.etat, self.pret = None, 50, dict(NORMAL), False
        self.bilan = 0
        self.demandes, self.brut = queue.Queue(), queue.Queue()

    def nom_err(self, r):
        return self.usb.libusb_error_name(r).decode()

    # --- Fil USB -------------------------------------------------------------
    def lancer(self):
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
                if self.l != 800:
                    self.format(self.l)
                self.demarrer()
                self.appliquer_tout()
                self.pret, self.message = True, ""
                log("Camera prete.")
                while not self.fin:
                    self.pomper(0.01)
                    self._une_demande()
                    if self.bilan and time.monotonic() > self.bilan:
                        self.bilan = 0
                        self.bilan_exposition()
            except Erreur as e:
                if str(e) != self.message:
                    log("Interruption : %s" % e)
                self.message = str(e)
            except Exception as e:
                self.message = "erreur interne : %r" % e
                log(self.message)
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

    def demander(self, fonction, *args):
        if not self.pret:
            raise Erreur(self.message or "camera pas encore prete")
        boite = queue.Queue()
        self.demandes.put((fonction, args, boite))
        try:
            res, err = boite.get(timeout=12)
        except queue.Empty:
            raise Erreur("pas de reponse, la camera redemarre")
        if err:
            raise Erreur(err)
        return res

    def pomper(self, duree):
        """Attendre sans jamais arreter la reception des images."""
        fin = time.monotonic() + duree
        while True:
            reste = max(0.0, fin - time.monotonic())
            tv = Timeval(0, int(min(reste, 0.05) * 1e6))
            r = self.usb.libusb_handle_events_timeout(self.ctx, C.byref(tv))
            if r < 0 and r != -10:
                raise Erreur("evenements USB : " + self.nom_err(r))
            self.verifier()
            if time.monotonic() >= fin:
                return

    def verifier(self):
        if self.panne:
            raise Erreur(self.panne)
        if self.vivants and time.monotonic() - self.dernier > 2:
            raise Erreur("la camera n'envoie plus rien")

    def ouvrir(self):
        u = self.usb
        self.panne, self.vivants = None, 0
        self.h_usb = u.libusb_open_device_with_vid_pid(self.ctx, VID, PID)
        if not self.h_usb:
            aide = ("Sinon, installe le driver WinUSB avec Zadig." if WINDOWS
                    else "Sinon, relance la commande avec sudo devant.")
            raise Erreur("Camera absente ou acces refuse. Verifie le branchement. " + aide)
        log("Camera ouverte (vitesse USB : %d, attendu 3)"
            % u.libusb_get_device_speed(u.libusb_get_device(self.h_usb)))
        u.libusb_set_auto_detach_kernel_driver(self.h_usb, 1)
        r = u.libusb_claim_interface(self.h_usb, 0)
        if r < 0:
            raise Erreur("Le systeme garde la camera pour lui (%s). Essaie avec sudo." % self.nom_err(r))

    def fermer_usb(self):
        if not self.h_usb:
            return
        u = self.usb
        self.gen += 1  # les transferts en cours ne seront plus relances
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

    def arreter(self):
        self.fin = True
        self.fil.join(4)

    def _ctrl(self, req, index, valeur):
        buf = (C.c_ubyte * 2)()
        r = self.usb.libusb_control_transfer(self.h_usb, 0xC0, req, valeur, index, buf, 2, 3000)
        return r, (buf[0] << 8) | buf[1]

    def lire(self, reg):
        r, v = self._ctrl(0xB3, reg, 0)
        if r < 0:
            log("lecture 0x%02x : %s" % (reg, self.nom_err(r)))
            return -1
        return v

    def ecrire(self, index, valeur):
        for _ in range(2):  # le driver d'origine essaie aussi deux fois
            r, _v = self._ctrl(0xB4, index, valeur)
            if r >= 0:
                return
        raise Erreur("ecriture 0x%04x : %s" % (index, self.nom_err(r)))

    def ecrire_simple(self, reg, valeur):
        self.ecrire((valeur & 0xFF00) | reg, 0x8800 | (valeur & 0xFF))

    def suite(self, table):
        for i, v in table:
            self.ecrire(i, v)

    def attendre_etat(self, voulu):
        fin, v = time.time() + 5, -1
        while time.time() < fin:
            v = self.lire(0xC8)
            if v == voulu:
                return
            self.pomper(0.01)
        raise Erreur("le capteur reste dans l'etat %d au lieu de %d" % (v, voulu))

    def initialiser(self):
        self.ecrire_simple(0xF0, 0)
        ident = self.lire(0x00)
        log("Registre 0 du capteur : 0x%04x (0x1519 = MT9D131)" % (ident & 0xFFFF))
        if self.lire(0x0D) == 0:
            self.lire(0xF5)
        self.suite(PLL)
        self.pomper(0.1)
        self.ecrire_simple(0x65, 0)

    def format(self, largeur):
        for essai in range(4):
            try:
                self._format(largeur)
                log("Format %d x %d accepte" % (largeur, TAILLES[largeur][0]))
                return
            except Erreur as e:
                log("format %d, essai %d : %s" % (largeur, essai + 1, e))
        raise Erreur("le capteur refuse le format %d" % largeur)

    def _format(self, largeur):
        grand = largeur != 800
        self.suite(MODES[largeur])
        etat = max(self.lire(0xC8), 0)
        log("etat du capteur : %d" % etat)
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

    # --- Anti-scintillement (stries dues a l'eclairage 50/60 Hz) ---------
    # Variables du MT9D131 : identifiant du pilote et numero, taille en octets.
    VARS = {"seq.mode": 0xA102, "seq.fd": 0xA12A, "ae.minIndex": 0xA20D,
            "ae.maxR12": 0x220B, "ae.saut": 0xA209, "ae.vitesse": 0xA20A,
            "ae.cible": 0xA206, "fd.mode": 0xA404, "fd.pas60": 0x2411, "fd.pas50": 0x2413}

    def var_lire(self, adr):
        self.ecrire_simple(0xC6, adr)
        return self.lire(0xC8)

    def var_ecrire(self, nom, valeur):
        self.ecrire_simple(0xC6, self.VARS[nom])
        self.ecrire_simple(0xC8, valeur)
        relu = self.var_lire(self.VARS[nom])
        if nom == "fd.mode" and relu >= 0:  # les autres bits sont des temoins
            relu &= 0xC0
            valeur &= 0xC0
        if relu != valeur:
            log("  %s : ecrit %d, relu %d" % (nom, valeur, relu))
        return relu == valeur

    def mesurer_ligne(self):
        """Duree d'une ligne du capteur, deduite du flux USB (1 paquet = 0,125 ms)."""
        fin = time.time() + 6
        while self.numero < self.premiere + 3 and time.time() < fin:
            self.pomper(0.05)
        p0, i0 = self.nb["pleins"], self.numero
        while self.numero < i0 + 15 and time.time() < fin:
            self.pomper(0.05)
        n = self.numero - i0
        if n < 5:
            raise Erreur("pas assez d'images recues")
        self.ligne_ms = (self.nb["pleins"] - p0) * 0.125 / n / (600 if self.l == 800 else 1200)
        log("Duree d'une ligne : %.4f ms" % self.ligne_ms)

    def anti(self, hz):
        if self.ligne_ms is None:
            self.mesurer_ligne()
        self.hz = hz
        self.ecrire_simple(0xF0, 1)
        mode = 15 - (1 if self.etat["manuel"] else 0)
        if hz:
            pas = {f: int(round(500.0 / f / self.ligne_ms)) for f in (50, 60)}
            vals = {"fd.pas50": pas[50], "fd.pas60": pas[60],
                    "fd.mode": 0xC0 if hz == 50 else 0x80, "ae.minIndex": 1,
                    "seq.fd": 1, "seq.mode": mode}
        else:
            vals = {"fd.pas50": 188, "fd.pas60": 157, "fd.mode": 2, "ae.minIndex": 0,
                    "seq.fd": 2, "seq.mode": mode}
        # Exposition automatique plus rapide que d'origine (2 et 8)
        vals.update({"ae.maxR12": 1200, "ae.saut": 1, "ae.vitesse": 32})
        ok = all([self.var_ecrire(n, v) for n, v in vals.items()])
        self.ecrire_simple(0xC6, 0xA103)  # seq.cmd = 6 : appliquer
        self.ecrire_simple(0xC8, 6)
        self.pomper(0.8)
        if self.etat["manuel"]:
            self.poser(self.etat["pose"])
        pose = self.lire_pose()
        msg = "%s ; pose = %.0f ms" % (
            "Anti-stries %d Hz" % hz if hz else "Reglage d'origine", pose * self.ligne_ms)
        if not ok:
            msg += " (certains reglages non confirmes)"
        log(msg)
        return msg

    def lire_pose(self):
        self.ecrire_simple(0xF0, 0)
        n = self.lire(0x09)
        self.ecrire_simple(0xF0, 1)
        return n

    def poser(self, ms):
        self.ecrire_simple(0xF0, 0)
        self.ecrire_simple(0x09, max(1, int(round(ms / self.ligne_ms))))
        self.ecrire_simple(0xF0, 1)

    def bilan_exposition(self):
        """Noter dans le journal ou en est l'exposition automatique."""
        y, zone, gain, etat = [self.var_lire(a) for a in (0xA21B, 0xA21E, 0xA21F, 0xA21A)]
        log("  exposition : voulu %d, mesure %d, zone %d, gain %d, etat 0x%02x, pose %.0f ms" % (
            self.etat["cible"], y, zone, gain, etat & 0xFF, self.lire_pose() * self.ligne_ms))

    def lire_gamma(self):
        self.suite(GAMMA_A)
        return max(self.lire(0xC8), 0) & 0xFF

    def regler(self, nom, v):
        mini, maxi = BORNES[nom]
        v = min(max(v, mini), maxi)
        self.ecrire_simple(0xF0, 1)
        if nom == "cible":
            self.var_ecrire("ae.cible", v)
            self.bilan = time.monotonic() + 2.5
        elif nom == "manuel":
            if v and not self.etat["manuel"]:  # partir de la pose automatique
                ms = self.lire_pose() * self.ligne_ms
                self.etat["pose"] = min(80, max(1, int(round(ms))))
            self.var_ecrire("seq.mode", 14 if v else 15)
        elif nom == "pose":
            if not self.etat["manuel"]:
                self.regler("manuel", 1)
            self.poser(v)
        elif nom == "saturation":
            self.suite(SAT)
            self.suite([VALEURS[v]])
        elif nom in ("gamma", "contraste"):
            g = self.lire_gamma()
            g = (g & 0xF0) | v if nom == "gamma" else (g & 0x0F) | (v << 4)
            self.suite([VALEURS[g]] + GAMMA_B + [VALEURS[g]])
            self.suite(RAFRAICHIR[:2])
        elif nom == "miroir":
            self.suite([MIROIR[0], MIROIR[1 + v]])
            self.ecrire_simple(0xF0, 1)
        self.etat[nom] = v
        log("reglage %s = %d" % (nom, v))

    def appliquer_tout(self):
        """Au demarrage et apres une coupure : remettre les reglages voulus."""
        voulu = dict(self.etat)
        self.anti(self.hz)
        for nom in ("cible", "contraste", "gamma", "saturation", "miroir"):
            self.regler(nom, voulu[nom])
        if voulu["manuel"]:
            self.regler("manuel", 1)
            self.regler("pose", voulu["pose"])

    def reinitialiser(self):
        for nom in ("manuel", "cible", "contraste", "gamma", "saturation", "miroir"):
            if self.etat[nom] != NORMAL[nom]:
                self.regler(nom, NORMAL[nom])

    def demarrer(self):
        u = self.usb
        r = u.libusb_set_interface_alt_setting(self.h_usb, 0, self.alt)
        if r < 0:
            raise Erreur("reglage USB %d : %s" % (self.alt, self.nom_err(r)))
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
        # Garder aussi la serie precedente : un transfert perdu peut encore exister
        self.garde = self.garde[-NTRANS:] + nouveaux
        self.dernier = time.monotonic()
        for p, _t in nouveaux:
            r = u.libusb_submit_transfer(p)
            if r < 0:
                raise Erreur("lancement du flux : " + self.nom_err(r))
            self.vivants += 1

    def _recu(self, p, gen):
        """Appele par libusb : copier, relancer, rien de plus."""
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

    # --- Fil images : reconstituer les images a partir des paquets -----------
    def _images(self):
        while True:
            lot = self.brut.get()
            if lot is None or self.brut.qsize() > 100:
                self.tampon, self.synchro, self.vides = bytearray(), False, 0
                continue
            infos, brut = lot
            pas, pos = len(brut) // NPAQ, 0
            for _l, n, statut in struct.iter_unpack("=IIi", infos):
                # Comme le driver d'origine : l'erreur "protocole" (1) est normale
                # avec cette camera, y compris sans donnees (= pause entre images).
                if statut in (0, 1):
                    if statut and n == pas:
                        # longueur non fiable : retirer les tiers restes a zero
                        while n > 0 and brut[pos + n - 1] == 0 and brut[pos + n - 2] == 0:
                            n -= pas // 3
                    self._paquet(brut[pos:pos + n])
                if statut:
                    self.nb["erreurs"] += 1
                pos += pas

    def _paquet(self, data):
        self.nb["paquets"] += 1
        if data:
            self.nb["pleins"] += 1
            self.nb["octets"] += len(data)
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
            self.plus_grande = max(self.plus_grande, n)
            if n >= self.taille:
                self.derniere = bytes(self.tampon[:self.taille])
                self.numero += 1
            else:
                self.nb["courtes"] += 1
                if n >= self.taille // 2:  # incomplete : montrer quand meme, fin en gris
                    self.derniere = bytes(self.tampon) + b"\x80" * (self.taille - n)
                    self.numero += 1
        self.tampon = bytearray()
        self.synchro = True


# --- Page web : la conversion des couleurs se fait dans le navigateur --------
PAGE = """<!doctype html><html lang=fr><meta charset=utf-8><title>Caméra Cynove</title>
<style>body{margin:0;background:#16181d;color:#eee;font:16px system-ui;text-align:center}
canvas{max-width:96vw;max-height:70vh;margin:12px auto;display:block;background:#000}
button,select{font:inherit;padding:8px 18px;margin:4px}#r{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:8px 28px;max-width:1000px;margin:8px auto;padding:0 16px;text-align:left}
#r label{display:grid;grid-template-columns:8em minmax(0,1fr) 3.8em;gap:8px;align-items:center}#r input[type=checkbox]{justify-self:start;width:20px;height:20px}
#r input[type=range]{width:100%;margin:0}#r input:disabled{opacity:.35}#r b{font-weight:500;text-align:right}</style>
<canvas id=c width=800 height=600></canvas><button id=b>Enregistrer la photo</button>
<label>Anti-stries <select id=z><option value=50>50 Hz (Europe)<option value=60>60 Hz<option value=0>Origine</select></label>
<p id=s>En attente de la première image…</p><p id=g></p><div id=r>
<label>Luminosité auto<input type=range id=cible min=10 max=150><b></b></label>
<label>Pose manuelle<input type=checkbox id=manuel><b></b></label>
<label>Temps de pose<input type=range id=pose min=1 max=80 data-u=" ms"><b></b></label>
<label>Saturation<input type=range id=saturation min=0 max=127><b></b></label>
<label>Contraste<input type=range id=contraste min=0 max=4><b></b></label>
<label>Gamma<input type=range id=gamma min=0 max=2><b></b></label>
<label>Miroir<input type=checkbox id=miroir><b></b></label>
<button id=raz>Tout réinitialiser</button></div><script>
const c=document.getElementById('c'),x=c.getContext('2d'),s=document.getElementById('s');let n=0,t0=0;
async function tour(){try{const r=await fetch('/image?apres='+n);
if(r.status==200){const w=+r.headers.get('X-Largeur'),h=+r.headers.get('X-Hauteur'),m=+r.headers.get('X-Numero');
const d=new Uint8Array(await r.arrayBuffer());if(c.width!=w||c.height!=h){c.width=w;c.height=h}
const im=x.createImageData(w,h),o=im.data;
for(let i=0,j=0;i<d.length;i+=4){const u=d[i]-128,v=d[i+2]-128;
const a=1.402*v,b=-.344*u-.714*v,e=1.772*u;
for(let k=1;k<4;k+=2){const y=d[i+k];o[j++]=y+a;o[j++]=y+b;o[j++]=y+e;o[j++]=255}}
x.putImageData(im,0,0);const t=performance.now();
s.textContent=w+' × '+h+' — image n° '+m+(t0?' — '+((m-n)*1000/(t-t0)).toFixed(1)+' images/s':'');t0=t;n=m}
else{s.textContent=await r.text();await new Promise(f=>setTimeout(f,500))}}
catch(e){s.textContent='Programme arrêté.';await new Promise(f=>setTimeout(f,1000))}
setTimeout(tour,0)}tour();
const z=document.getElementById('z'),g=document.getElementById('g');
z.onchange=async()=>{g.textContent='Réglage en cours…';try{g.textContent=await(await fetch('/anti?hz='+z.value)).text()}catch(e){g.textContent='Échec'}};
const el=[...document.querySelectorAll('#r input')],coche=e=>e.type=='checkbox';
function dire(e){e.parentNode.lastChild.textContent=coche(e)?(e.checked?'oui':'non'):e.value+(e.dataset.u||'')}
function gris(){const m=document.getElementById('manuel').checked;document.getElementById('cible').disabled=m;document.getElementById('pose').disabled=!m}
let attente={},enCours=false;
function maj(e){if(e.erreur)g.textContent=e.erreur;for(const i of el)if(i.id in e&&!(i.id in attente)){coche(i)?i.checked=!!e[i.id]:i.value=e[i.id];dire(i)}gris()}
async function lire(q){return(await fetch('/reglage'+(q||''))).json()}
async function envoyer(){if(enCours)return;enCours=true;let k;try{while((k=Object.keys(attente)[0])){const v=attente[k];delete attente[k];g.textContent='';maj(await lire('?nom='+k+'&v='+v));await new Promise(f=>setTimeout(f,80))}}catch(e){g.textContent='Échec'}enCours=false}
for(const i of el)i.oninput=()=>{dire(i);attente[i.id]=coche(i)?+i.checked:i.value;gris();envoyer()};
document.getElementById('raz').onclick=async()=>maj(await lire('?nom=reinit'));
(async function init(){try{const e=await lire();if(e.pret)return maj(e)}catch(x){}setTimeout(init,1000)})();
document.getElementById('b').onclick=()=>c.toBlob(b=>{const a=document.createElement('a');
a.href=URL.createObjectURL(b);a.download='photo_'+n+'.png';a.click()});
</script></html>""".encode("utf-8")


def serveur(cam):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def rep(self, code, corps, genre, **ent):
            self.send_response(code)
            self.send_header("Content-Type", genre)
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", "no-store")
            for k, v in ent.items():
                self.send_header("X-" + k, str(v))
            self.end_headers()
            self.wfile.write(corps)

        def do_GET(self):
            try:
                if self.path in ("/anti?hz=50", "/anti?hz=60", "/anti?hz=0"):
                    try:
                        msg = cam.demander(cam.anti, int(self.path.rpartition("=")[2]))
                    except Erreur as e:
                        msg = "Echec : %s" % e
                    return self.rep(200, msg.encode("utf-8"), "text/plain; charset=utf-8")
                if self.path.startswith("/reglage"):
                    q, err = parse_qs(urlsplit(self.path).query), ""
                    try:
                        nom = q.get("nom", [""])[0]
                        if nom == "reinit":
                            cam.demander(cam.reinitialiser)
                        elif nom in BORNES:
                            cam.demander(cam.regler, nom, int(q["v"][0]))
                    except (Erreur, KeyError, ValueError) as e:
                        err = "Echec : %s" % e
                        log(err)
                    corps = json.dumps(dict(cam.etat, erreur=err, pret=cam.pret)).encode("utf-8")
                    return self.rep(200, corps, "application/json")
                if not self.path.startswith("/image"):
                    return self.rep(200, PAGE, "text/html; charset=utf-8")
                apres = int(self.path.rpartition("=")[2] or 0)
                fin = time.time() + 3
                while cam.numero == apres and time.time() < fin and not cam.message:
                    time.sleep(0.01)
                num, img = cam.numero, cam.derniere
                if num == apres or img is None:
                    msg = cam.message or "Pas d'image complète pour l'instant…"
                    return self.rep(503, msg.encode("utf-8"), "text/plain; charset=utf-8")
                self.rep(200, img, "application/octet-stream",
                         Largeur=cam.l, Hauteur=cam.h, Numero=num)
            except (BrokenPipeError, ConnectionError):
                pass
    return ThreadingHTTPServer(("127.0.0.1", PORT), H)


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "800"
    if arg not in ("800", "1280", "1600"):
        sys.exit("Taille possible : 800, 1280 ou 1600")
    log("Systeme : %s, Python %s" % (platform.platform(), platform.python_version()))
    cam = Camera(int(arg))
    try:
        srv = serveur(cam)
        cam.lancer()
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d" % PORT
        log("Ouvre cette adresse dans le navigateur : " + url)
        if not (hasattr(os, "geteuid") and os.geteuid() == 0):
            webbrowser.open(url)
        log("Ctrl+C pour arreter.")
        tours = 0
        while True:
            time.sleep(3)
            tours += 1
            if tours <= 5 or tours % 10 == 0:
                log("images : %d | courtes : %d | reprises : %d | plus grande : %d/%d | paquets : %d "
                    "dont %d pleins, %d erreurs (normal)" % (
                        cam.numero, cam.nb["courtes"], cam.reprises, cam.plus_grande, cam.taille,
                        cam.nb["paquets"], cam.nb["pleins"], cam.nb["erreurs"]))
    except KeyboardInterrupt:
        log("Arret demande.")
        cam.arreter()
    except (Erreur, OSError) as e:
        log("ERREUR : %s" % e)


if __name__ == "__main__":
    main()
