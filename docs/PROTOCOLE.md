# Protocole USB de la caméra MICV3-9131

Notes tirées de l'étude du driver Linux GPL `ovcynove` 215, de la fiche technique du capteur et d'essais sur une vraie caméra.

## Vue d'ensemble

```mermaid
flowchart LR
    subgraph CAM["Caméra"]
        O[Objectif] --> S[Capteur MT9D131<br/>1600 × 1200]
        S -->|pixels UYVY| P[Pont USB 2.0<br/>type Cypress FX2]
        P -->|commandes| S
    end
    P <-->|"contrôle : registres"| L[libusb]
    P -->|"isochrone 0x82 : images"| L
    L <--> D[cynove.py]
    D --> V[visionneuse.py<br/>webcam.py<br/>votre programme]
```

- Le capteur Micron / Aptina MT9D131 s'identifie par son registre 0, qui vaut `0x1519`.
- Le type de pont est déduit du driver d'origine, qui se décrit comme « ovfx2 ».
- Le périphérique se déclare de classe Vidéo, mais ses descripteurs ne sont pas conformes à UVC. C'est pourquoi aucun système ne l'utilise tout seul.

## Commandes

Ce sont des requêtes de contrôle avec `bmRequestType = 0xC0`. Toutes lisent 2 octets en retour, même les écritures.

| Requête | Rôle | wValue | wIndex | Retour |
|---|---|---|---|---|
| `0xB3` | lire un registre | 0 | registre | valeur, octet de poids fort en premier |
| `0xB4` | écrire un registre | voir ci-dessous | voir ci-dessous | non utilisé |

Pour écrire la valeur `V` (16 bits) dans le registre `R` (8 bits) :

- `wIndex = (V & 0xFF00) | R`
- `wValue = 0x8800 | (V & 0x00FF)`

Exemple : écrire `0xA206` dans le registre `0xC6` donne `wIndex = 0xA2C6` et `wValue = 0x8806`.

Le driver d'origine contient aussi des écritures codées autrement, que la caméra décode elle-même. `cynove.py` rejoue telles quelles celles du démarrage et du choix de la taille.

### Registres utiles

Le registre `0xF0` choisit la page.

| Page | Registre | Rôle |
|---|---|---|
| 0 | `0x00` | identifiant du capteur |
| 0 | `0x09` | temps de pose, en lignes |
| 1 | `0xC6` | adresse d'une variable interne |
| 1 | `0xC8` | valeur de cette variable |

| Variable | Rôle |
|---|---|
| `0xA102` | automatismes ; le bit 0 active l'exposition automatique |
| `0xA103` | commande au séquenceur ; 6 = appliquer les réglages |
| `0xA206` | luminosité visée |
| `0xA20D`, `0xA20E` | pose minimale et maximale, en pas d'anti-scintillement |
| `0xA21B`, `0xA21F` | luminosité mesurée et gain actuel |
| `0xA404` | fréquence du secteur ; `0xC0` = 50 Hz, `0x80` = 60 Hz |
| `0x2411`, `0x2413` | durée d'un pas à 60 Hz et à 50 Hz, en lignes |

## Démarrage

```mermaid
sequenceDiagram
    participant P as Programme
    participant C as Caméra
    P->>C: page 0, réglage de l'horloge
    Note over P,C: attendre 100 ms
    P->>C: registre 0x65 = 0
    P->>C: taille d'image
    P->>C: lire l'état du capteur (0xC8)
    C-->>P: 3 = aperçu (800 × 600), 7 = capture (grandes tailles)
    P->>C: réglage alternatif USB 1 ou 2
    loop en continu
        C-->>P: paquets d'image
    end
```

Le flux part dès le choix du réglage alternatif de l'interface 0, sans autre commande.

| Taille | Réglage alternatif | Octets par micro-trame (125 µs) |
|---|---|---|
| 800 × 600 | 1 | 3 × 1000 |
| 1280 × 960 | 2 | 3 × 960 |
| 1600 × 1200 | 1 | 3 × 1000 |

## Images

Les pixels sont en UYVY, 2 octets par pixel, sans aucun en-tête. Une seule chose sépare deux images : quelques micro-trames vides.

```mermaid
flowchart LR
    A["image n"] --> B["micro-trames vides<br/>(environ 30 en 800 × 600)"] --> C["image n + 1"]
```

Le driver d'origine considère l'image finie après plus de 2 micro-trames vides de suite.

**Piège sous Linux :** plus de la moitié des paquets portent le statut `EPROTO`, y compris les vides. C'est normal avec cette caméra. Il faut garder leurs données et compter les vides, sinon on ne voit jamais la fin d'une image. Leur longueur peut aussi être fausse : quand un paquet en erreur annonce la taille maximale, on retire les tiers restés à zéro.

**Piège sous Windows :** WinUSB coupe le flux si le programme ne redemande pas des données à temps. `cynove.py` garde donc un quart de seconde de demandes d'avance, et ne parle à l'USB que depuis un seul fil d'exécution.

## Scintillement

Le capteur lit l'image ligne par ligne. Une lampe sur secteur à 50 Hz varie 100 fois par seconde : si la pose n'est pas un multiple de 10 ms, chaque ligne reçoit une quantité de lumière différente, d'où des stries.

`cynove.py` mesure la durée d'une ligne à partir du flux (environ 0,14 ms en 800 × 600), puis donne au capteur la durée d'un pas, soit environ 70 lignes à 50 Hz.
