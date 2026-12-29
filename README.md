# cynove-usbcam

Faire revivre les caméras USB **Cynove USBCAM MIC 2M** (`MICV3-9131`, USB `17db:9195`) sur un ordinateur actuel, sans le vieux driver Linux d'origine.

*English: a minimal Python driver for Cynove USBCAM MIC 2M cameras (MT9D131 sensor, USB `17db:9195`). They look like webcams but are not UVC compliant, so no OS supports them out of the box. `cynove.py` talks to them directly through libusb; `visionneuse.py` is a small example that shows the live picture in your browser.*

Ces caméras équipaient notamment des appareils de prise de mesures pour opticiens. Elles se déclarent comme des webcams, mais ne respectent pas le standard UVC : Windows, macOS et Linux les détectent sans pouvoir afficher d'image.

## Contenu

| Fichier | Rôle |
|---|---|
| `cynove.py` | le driver : ouvrir la caméra, recevoir les images, régler l'exposition |
| `visionneuse.py` | un exemple : l'image en direct dans le navigateur, avec un bouton photo |
| `docs/PROTOCOLE.md` | comment la caméra communique |

Trois tailles : 800 × 600 (environ 11 images/s), 1280 × 960 et 1600 × 1200 (environ 5 images/s). Si le flux se coupe ou si la caméra est débranchée puis rebranchée, l'image reprend toute seule.

## État des tests

| Système | Image | Remarque |
|---|---|---|
| Windows 11 | oui | driver WinUSB installé avec Zadig |
| Linux Mint 27 | oui | lancé avec `sudo` |
| macOS | pas encore testé | |

Essais faits en 800 × 600. Les deux grandes tailles n'ont été vérifiées qu'avec une caméra simulée. Vos retours sont bienvenus.

## Installation

Il faut Python 3.8 ou plus récent.

### Windows

1. Brancher la caméra et ouvrir [Zadig](https://zadig.akeo.ie/).
2. *Options* → *List All Devices*, puis choisir **MICV3-9131**.
3. **Vérifier que « USB ID » affiche `17DB 9195`** : se tromper de ligne remplacerait le driver d'un autre appareil.
4. Choisir **WinUSB**, puis *Install Driver* ou *Replace Driver*.
5. Dans un terminal :

```
python -m pip install -r requirements.txt
python visionneuse.py
```

### Linux

```
sudo python3 visionneuse.py
```

`libusb-1.0` est déjà présente sur la plupart des distributions.

### macOS (non testé)

```
python3 -m pip install -r requirements.txt
python3 visionneuse.py
```

## Utilisation

### Voir l'image

```
python visionneuse.py [800|1280|1600]
```

La page s'ouvre sur <http://127.0.0.1:8765>, accessible seulement depuis cet ordinateur. `Ctrl+C` arrête le programme. Il crée un fichier `journal.txt` : joignez-le si vous signalez un problème.

### Dans votre programme

```python
import cynove

with cynove.Camera(800) as cam:
    cam.regler("exposition", 80)
    image = cam.lire()          # octets UYVY, 2 par pixel
```

Avec NumPy et OpenCV, pour obtenir une image couleur ordinaire :

```python
import cv2
import numpy as np

pixels = np.frombuffer(image, np.uint8).reshape(cam.hauteur, cam.largeur, 2)
cv2.imwrite("photo.png", cv2.cvtColor(pixels, cv2.COLOR_YUV2BGR_UYVY))
```

| Réglage | Valeurs | Effet |
|---|---|---|
| `exposition` | 10 à 150 | luminosité visée par l'exposition automatique |
| `pose` | 0 à 80 | temps de pose en ms, 0 = automatique |
| `antistries` | 0, 50, 60 | évite les stries dues à l'éclairage (50 Hz en Europe) |

Dans une pièce sombre, l'exposition automatique atteint vite son maximum : il faut alors plus de lumière.

## Limites

- Ce n'est pas un driver système : la caméra n'apparaît pas dans Zoom, Teams ou OBS.
- Une seule caméra à la fois.
- Le driver d'origine gère aussi les modèles `17db:9132` et `17db:ace2`, pas ce programme.

## Fonctionnement

Le protocole est décrit dans [docs/PROTOCOLE.md](docs/PROTOCOLE.md).

## Licence et origine

Licence **GPL v2**, voir [LICENSE](LICENSE).

Les séquences USB proviennent de l'étude du driver Linux `ovcynove` (version 215), publié sous GPL par Cynove et écrit par Jean-Philippe François et Damien Lebrun. Ce projet est indépendant : il n'est ni affilié à Cynove, ni approuvé par elle. Le driver d'origine n'est pas distribué ici.
