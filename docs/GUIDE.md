# Guide

- [Windows](#windows)
- [Linux](#linux)
- [macOS](#macos)
- [Utiliser la visionneuse](#utiliser-la-visionneuse)
- [Utiliser la caméra comme webcam](#utiliser-la-caméra-comme-webcam)
- [Problèmes courants](#problèmes-courants)

Commencez par télécharger le projet : bouton vert **Code** → **Download ZIP**, puis décompressez-le.

## Windows

### 1. Installer le driver WinUSB

Windows ne sait pas quoi faire de cette caméra. L'outil gratuit [Zadig](https://zadig.akeo.ie/) lui associe un driver USB générique, à faire une seule fois.

1. Branchez la caméra, puis ouvrez Zadig.
2. Menu **Options** → cochez **List All Devices**.
3. Dans la liste, choisissez **MICV3-9131**, parfois suivi de « (Interface 0) ».
4. **Vérifiez que « USB ID » affiche `17DB` et `9195`.** Sinon, n'installez rien : vous remplaceriez le driver d'un autre appareil, comme votre clavier.
5. À droite de la flèche verte, choisissez **WinUSB**.
6. Cliquez sur **Install Driver** ou **Replace Driver**.

Pour revenir en arrière : Gestionnaire de périphériques → clic droit sur la caméra → **Désinstaller l'appareil**, en cochant la suppression du driver.

### 2. Lancer le programme

Installez [Python](https://www.python.org/downloads/) si besoin. Ouvrez ensuite un terminal dans le dossier du projet et tapez :

```
python -m pip install -r requirements.txt
python visionneuse.py
```

Avec Anaconda, utilisez la fenêtre **Anaconda Prompt**.

## Linux

`libusb-1.0` est déjà présente sur la plupart des distributions. Dans le dossier du projet :

```
sudo python3 visionneuse.py
```

Lancée avec `sudo`, la visionneuse n'ouvre pas le navigateur : allez vous-même sur <http://127.0.0.1:8765>.

**Pour se passer de `sudo`**, autorisez les utilisateurs connectés à ouvrir la caméra :

```
echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="17db", ATTR{idProduct}=="9195", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/70-cynove.rules
sudo udevadm control --reload
```

Débranchez puis rebranchez la caméra.

## macOS

Pas encore essayé. En théorie :

```
python3 -m pip install -r requirements.txt
python3 visionneuse.py
```

Si macOS réserve la caméra, essayez avec `sudo`. Votre retour est utile, que cela marche ou non.

## Utiliser la visionneuse

```
python visionneuse.py [800|1280|1600]
```

- **Enregistrer la photo** : télécharge l'image affichée, en PNG.
- **Exposition auto** : luminosité que la caméra cherche à atteindre.
- **Pose** : temps de pose fixe. Tout à gauche, il est automatique. Plus il est long, plus l'image est claire, mais plus les mouvements sont flous.
- **Anti-stries** : 50 Hz en Europe, 60 Hz en Amérique du Nord.

La même scène, une lampe allumée, avec l'exposition au minimum puis au maximum :

| Exposition auto à 10 | Exposition auto à 150 |
|---|---|
| ![Seule la lampe est visible](images/exposition-min.jpg) | ![Le décor est visible, la lampe est éblouissante](images/exposition-max.jpg) |

L'image est floue ? Tournez doucement l'objectif : il est monté sur un filetage. `Ctrl+C` dans le terminal arrête le programme.

## Utiliser la caméra comme webcam

Teams, Zoom et les navigateurs ne voient que les caméras reconnues par le système. `webcam.py` leur présente l'image à travers une caméra virtuelle.

```mermaid
flowchart LR
    A[Caméra Cynove] -->|USB| B[webcam.py]
    B --> C[Caméra virtuelle<br/>OBS ou v4l2loopback]
    C --> D[Teams, Zoom,<br/>navigateur...]
```

**1. Installer une caméra virtuelle, une seule fois**

- **Windows et macOS** : installez [OBS Studio](https://obsproject.com/), ouvrez-le, cliquez sur **Démarrer la caméra virtuelle**, puis sur **Arrêter la caméra virtuelle**, et fermez OBS.
- **Linux (Ubuntu, Debian, Mint)** : `sudo apt install v4l2loopback-dkms`, puis `sudo modprobe v4l2loopback devices=1`. La seconde commande est à refaire après chaque redémarrage.

**2. Lancer le script**

```
python -m pip install pyvirtualcam numpy
python webcam.py
```

Sous Linux, faites d'abord le réglage « se passer de `sudo` ».

**3. Choisir la caméra** « OBS Virtual Camera » dans le logiciel, et laisser le terminal ouvert.

Ce script n'a pas encore été essayé avec une vraie caméra virtuelle. La visionneuse et `webcam.py` ne peuvent pas fonctionner en même temps.

## Problèmes courants

| Ce que vous voyez | Que faire |
|---|---|
| « Caméra absente ou accès refusé » | Vérifiez le câble. Sous Windows, refaites l'étape Zadig. Sous Linux, ajoutez `sudo`. Fermez tout autre programme qui utilise la caméra. |
| « libusb est introuvable » | `python -m pip install libusb-package` |
| Image noire ou très sombre | Rien devant l'objectif ? Éclairez la scène. La luminosité notée dans `journal.txt` va de 0 à 255. |
| Stries claires et sombres | C'est l'éclairage qui clignote. Choisissez 50 ou 60 Hz. Avec une pose fixe, prenez un multiple de 10 ms (à 50 Hz). |
| Stries malgré tout | La lumière est trop forte : la pose descend sous 10 ms. Éloignez la lampe ou utilisez la lumière du jour. |
| L'image se fige quelques secondes | Le flux USB s'est coupé et reprend seul. Si c'est fréquent, évitez les hubs. |
| Page inaccessible | Le programme tourne-t-il encore ? Un autre programme utilise peut-être le port 8765 : changez `PORT` dans `visionneuse.py`. |
| Image bizarre après un arrêt brutal | Débranchez et rebranchez la caméra : elle oublie ses réglages. |
