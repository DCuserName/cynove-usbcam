# cynove-usbcam

Faire revivre les caméras USB **Cynove USBCAM MIC 2M** (`MICV3-9131`, USB `17db:9195`) sur un ordinateur actuel, sans le vieux driver Linux d'origine.

*English: a small Python viewer for Cynove USBCAM MIC 2M cameras (MT9D131 sensor, USB `17db:9195`). These cameras look like webcams but are not UVC compliant, so no OS supports them out of the box. This program talks to them directly through libusb and shows the live picture in your browser.*

Ces caméras équipaient notamment des appareils de prise de mesures pour opticiens. Elles se déclarent comme des webcams, mais ne respectent pas le standard UVC : Windows, macOS et Linux les détectent sans pouvoir afficher d'image.

## Fonctions

- Image en direct dans le navigateur, en local uniquement (`127.0.0.1`)
- Trois tailles : 800 × 600 (environ 11 images/s), 1280 × 960 et 1600 × 1200 (environ 5 images/s)
- Enregistrement de photos en PNG
- Réglages : luminosité automatique, temps de pose manuel, saturation, contraste, gamma, miroir
- Anti-scintillement 50 / 60 Hz, contre les stries dues à l'éclairage
- Reprise automatique si le flux USB se coupe ou si la caméra est débranchée puis rebranchée

## État des tests

| Système | Image | Remarque |
|---|---|---|
| Windows 11 | oui | driver WinUSB installé avec Zadig |
| Linux Mint 27 | oui | lancé avec `sudo` |
| macOS | pas encore testé | |

Seule la taille 800 × 600 a été essayée sur une vraie caméra. Les deux autres, et les réglages d'image, n'ont été vérifiés qu'avec une caméra simulée. Vos retours sont bienvenus.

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
python camera_cynove.py
```

### Linux

```
sudo python3 camera_cynove.py
```

`libusb-1.0` est déjà présente sur la plupart des distributions.

### macOS (non testé)

```
python3 -m pip install -r requirements.txt
python3 camera_cynove.py
```

## Utilisation

```
python camera_cynove.py [800|1280|1600]
```

La page s'ouvre sur <http://127.0.0.1:8765>. `Ctrl+C` arrête le programme. Un fichier `journal.txt` est créé à côté du programme : joignez-le si vous signalez un problème.

## Limites

- La caméra n'apparaît pas comme une webcam dans Zoom, Teams ou OBS.
- Une seule caméra à la fois.
- Le driver d'origine gère aussi les modèles `17db:9132` et `17db:ace2`, pas ce programme.

## Fonctionnement

Le protocole est décrit dans [docs/PROTOCOLE.md](docs/PROTOCOLE.md).

## Licence et origine

Licence **GPL v2**, voir [LICENSE](LICENSE).

Les séquences USB proviennent de l'étude du driver Linux `ovcynove` (version 215), publié sous GPL par Cynove et écrit par Jean-Philippe François et Damien Lebrun. Ce projet est indépendant : il n'est ni affilié à Cynove, ni approuvé par elle. Le driver d'origine n'est pas distribué ici.
