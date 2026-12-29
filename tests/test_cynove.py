"""Tests sans matériel, avec une caméra simulée. Linux, compilateur C nécessaire.

    python3 -m unittest discover tests -v
"""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
SO = os.path.join(tempfile.mkdtemp(), "fausse_libusb.so")
subprocess.check_call(["cc", "-O2", "-w", "-shared", "-fPIC", "-o", SO, os.path.join(ICI, "fausse_libusb.c")])
os.environ["LIBUSB"] = SO

import cynove  # noqa: E402
import visionneuse  # noqa: E402

simu = ctypes.CDLL(SO)
simu.octet_mire.argtypes, simu.octet_mire.restype = [ctypes.c_long, ctypes.c_int], ctypes.c_ubyte


def mire(largeur, hauteur):
    return bytes(simu.octet_mire(i, largeur) for i in range(largeur * 2)) * hauteur


def attendre(condition, delai=20):
    fin = time.time() + delai
    while time.time() < fin:
        if condition():
            return True
        time.sleep(0.05)
    return False


class TestCamera(unittest.TestCase):
    def setUp(self):
        simu.simuler_panne(0)

    def test_image_exacte_dans_les_trois_tailles(self):
        for largeur, hauteur in ((800, 600), (1280, 960), (1600, 1200)):
            with self.subTest(largeur=largeur), cynove.Camera(largeur) as cam:
                self.assertEqual((cam.largeur, cam.hauteur), (largeur, hauteur))
                self.assertEqual(cam.lire(), mire(largeur, hauteur))

    def test_reglages(self):
        with cynove.Camera() as cam:
            self.assertEqual(cam.regler("exposition", 999), 150)
            self.assertEqual(simu.lire_variable(0xA206), 150)
            cam.regler("pose", 20)
            self.assertEqual(simu.lire_variable(0xA102), 14)  # exposition auto coupée
            cam.regler("pose", 0)
            self.assertEqual(simu.lire_variable(0xA102), 15)
            self.assertRaises(ValueError, cam.regler, "antistries", 55)
            self.assertRaises(KeyError, cam.regler, "inconnu", 1)
            self.assertIn("luminosite", cam.mesures())

    def test_reprise_apres_une_panne(self):
        for panne in (1, 2):  # flux coupé, puis caméra muette
            with self.subTest(panne=panne), cynove.Camera() as cam:
                cam.regler("exposition", 90)
                simu.simuler_panne(panne)
                self.assertTrue(attendre(lambda: cam.reprises))
                self.assertTrue(attendre(lambda: cam.pret))
                self.assertEqual(cam.lire(), mire(800, 600))
                self.assertEqual(simu.lire_variable(0xA206), 90)

    def test_debranchee_puis_rebranchee(self):
        with cynove.Camera() as cam:
            simu.simuler_panne(1)
            self.assertTrue(attendre(lambda: not cam.pret))
            simu.simuler_panne(3)
            time.sleep(1.5)
            cam.regler("exposition", 40)  # gardé pour la reprise
            simu.simuler_panne(0)
            self.assertTrue(attendre(lambda: cam.pret))
            self.assertEqual(simu.lire_variable(0xA206), 40)

    def test_camera_absente(self):
        simu.simuler_panne(3)
        self.assertRaises(cynove.Erreur, cynove.Camera)
        self.assertRaises(ValueError, cynove.Camera, 640)

    def test_visionneuse(self):
        visionneuse.PORT = 0
        with cynove.Camera() as cam:
            web = visionneuse.serveur(cam)
            threading.Thread(target=web.serve_forever, daemon=True).start()
            url = "http://127.0.0.1:%d" % web.server_port
            ouvrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
            self.assertIn("Caméra Cynove", ouvrir(url).read().decode())
            self.assertEqual(ouvrir(url + "/image?apres=0").read(), mire(800, 600))
            etat = json.load(ouvrir(url + "/reglage?nom=exposition&v=70"))
            self.assertEqual(etat["exposition"], 70)
            web.shutdown()
            web.server_close()


if __name__ == "__main__":
    unittest.main()
