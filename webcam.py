#!/usr/bin/env python3
"""Utiliser la caméra Cynove dans Teams, Zoom, OBS, un navigateur...

    python webcam.py [800|1280|1600]

Envoie les images à une caméra virtuelle, à installer d'abord : OBS Studio sous
Windows et macOS, v4l2loopback sous Linux. Voir docs/GUIDE.md. Ctrl+C pour arrêter.
"""
import logging
import sys

import cynove

try:
    import numpy as np
    import pyvirtualcam
except ImportError:
    sys.exit("Il manque une bibliothèque. Tape :  python -m pip install pyvirtualcam numpy")


def main():
    largeur = sys.argv[1] if len(sys.argv) > 1 else "800"
    if largeur not in ("800", "1280", "1600"):
        sys.exit("Taille possible : 800, 1280 ou 1600")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        with cynove.Camera(int(largeur)) as cam, pyvirtualcam.Camera(
                cam.largeur, cam.hauteur, fps=11 if cam.largeur == 800 else 5,
                fmt=pyvirtualcam.PixelFormat.UYVY) as sortie:
            print("Choisis la caméra « %s » dans ton logiciel. Ctrl+C pour arrêter." % sortie.device)
            while True:
                try:
                    sortie.send(np.frombuffer(cam.lire(), np.uint8))
                except cynove.Erreur as e:
                    print("En attente de la caméra :", e)
    except KeyboardInterrupt:
        pass
    except (cynove.Erreur, RuntimeError) as e:
        sys.exit("Erreur : %s" % e)


if __name__ == "__main__":
    main()
