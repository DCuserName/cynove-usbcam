# cynove-usbcam

[![Tests](https://github.com/DCuserName/cynove-usbcam/actions/workflows/tests.yml/badge.svg)](https://github.com/DCuserName/cynove-usbcam/actions/workflows/tests.yml)

*[Read this in English](README.en.md)*

Un petit driver Python pour réutiliser les caméras USB **Cynove USBCAM MIC 2M** (`MICV3-9131`, USB `17db:9195`) sur un ordinateur actuel.

| Avant | Arrière |
|---|---|
| ![La carte vue côté objectif](docs/images/carte-avant.jpg) | ![Le dos de la carte, avec l'étiquette USBCAM MIC 2M](docs/images/carte-arriere.jpg) |

Une photo prise avec la caméra et la visionneuse, en 800 × 600, sans retouche :

![Voiture miniature blanche sur son socle](docs/images/exemple.jpg)

## Pourquoi

On trouve ces caméras dans d'anciens appareils, par exemple des miroirs de prise de mesures pour opticiens. Elles sont bonnes, mais inutilisables telles quelles : elles se présentent comme des webcams sans respecter le standard UVC. Windows, macOS et Linux les détectent, puis n'affichent rien. Le seul driver que j'ai trouvé date de Linux 3.16.

Ce projet parle directement à la caméra par l'USB. Il ne demande ni vieux système, ni module noyau.

## Est-ce ma caméra ?

- L'étiquette au dos indique **USBCAM MIC 2M**.
- L'ordinateur voit un appareil USB **`17db:9195`**, nommé **MICV3-9131** : `lsusb` sous Linux, Gestionnaire de périphériques sous Windows, Informations système sous macOS.
- Sous Windows, le numéro d'identification du matériel s'écrit **`USB\VID_17DB&PID_9195`**.

## Démarrage rapide

Il faut Python 3.9 ou plus récent.

**Windows** : installez d'abord le driver WinUSB avec Zadig ([marche à suivre](docs/GUIDE.md#windows)), puis :

```
python -m pip install -r requirements.txt
python visionneuse.py
```

**Linux** :

```
sudo python3 visionneuse.py
```

L'image s'affiche sur <http://127.0.0.1:8765>, accessible seulement depuis l'ordinateur. Le [guide](docs/GUIDE.md) détaille chaque étape, l'utilisation sans `sudo` et les problèmes courants.

## Dans votre programme

```python
import cynove

with cynove.Camera(800) as cam:     # 800, 1280 ou 1600 pixels de large
    cam.regler("exposition", 80)
    image = cam.lire()              # octets UYVY, 2 par pixel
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
| `exposition` | 10 à 150 (départ : 60) | luminosité visée par l'exposition automatique |
| `pose` | 0 à 80 (départ : 0) | temps de pose en ms, 0 = automatique |
| `antistries` | 0, 50 ou 60 (départ : 50) | fréquence du secteur, contre les stries dues à l'éclairage |

`cam.mesures()` renvoie la luminosité mesurée, la pose et le gain. Si le flux se coupe ou si la caméra est débranchée puis rebranchée, tout reprend avec les mêmes réglages.

## Dans Teams, Zoom ou OBS

`webcam.py` envoie l'image à une caméra virtuelle, que ces logiciels voient comme une webcam ordinaire. Voir le [guide](docs/GUIDE.md#utiliser-la-caméra-comme-webcam).

## Contenu

| Fichier | Rôle |
|---|---|
| [`cynove.py`](cynove.py) | le driver, un seul fichier à copier dans votre projet |
| [`visionneuse.py`](visionneuse.py) | l'image en direct dans le navigateur, avec un bouton photo |
| [`webcam.py`](webcam.py) | la sortie vers une caméra virtuelle |
| [`docs/GUIDE.md`](docs/GUIDE.md) | installation pas à pas et dépannage |
| [`docs/PROTOCOLE.md`](docs/PROTOCOLE.md) | comment la caméra communique, avec schémas |
| [`tests/`](tests) | tests automatiques avec une caméra simulée |

## Ce qui a été vérifié

| | Vraie caméra | Caméra simulée |
|---|---|---|
| Windows 11, 800 × 600 | oui, plus d'une heure d'affilée, avec une reprise automatique | |
| Linux Mint 27, 800 × 600 | oui | oui |
| 1280 × 960 et 1600 × 1200 | non | oui |
| `webcam.py` | non | en partie |
| macOS | non | non |

Cadence : environ 11 images/s en 800 × 600. Le driver d'origine annonce environ 5 images/s dans les grandes tailles.

## Limites

- Une seule caméra à la fois.
- La caméra manque vite de lumière en intérieur.
- Le driver d'origine gère aussi les modèles `17db:9132` et `17db:ace2`. Ce projet ne les reconnaît pas, faute d'exemplaire pour essayer.

## Contribuer

Les retours et les *pull requests* sont bienvenus, surtout pour macOS, le Raspberry Pi et les autres modèles Cynove. Pour signaler un problème, joignez le fichier `journal.txt` créé par la visionneuse. Avant de proposer une modification, lancez les tests (Linux, avec un compilateur C) :

```
python3 -m unittest discover tests -v
```
## Histoire du projet

J'ai récupéré ces caméras dans un ancien miroir de prise de mesures pour opticien. J'ai démarré la machine sur un Linux externe pour en extraire le driver d'origine, puis testé chaque version sur la vraie caméra, sous Linux et Windows. Le code a été écrit avec l'aide de Claude (IA).

## Licence et origine

Licence **GPL v2**, voir [LICENSE](LICENSE).

Les séquences USB proviennent de l'étude du driver Linux `ovcynove` (version 215), diffusé sous GPL par Cynove et écrit par Jean-Philippe François et Damien Lebrun. Ce projet est indépendant : il n'est ni affilié à Cynove, ni approuvé par elle. Le driver d'origine n'est pas distribué ici.
