# Protocole USB de la caméra MICV3-9131

Notes tirées de l'étude du driver Linux GPL `ovcynove` 215 et d'essais sur une vraie caméra.

## Matériel

- Capteur Micron / Aptina MT9D131 (registre 0 = `0x1519`)
- Pont USB 2.0 de type Cypress FX2 (déduit du driver, dont la description est « ovfx2 »)
- Flux vidéo : interface 0, point d'accès isochrone `0x82`

| Réglage alternatif | Octets par micro-trame | Utilisé pour |
|---|---|---|
| 1 | 3 × 1000 | 800 × 600 et 1600 × 1200 |
| 2 | 3 × 960 | 1280 × 960 |

## Commandes

Requêtes de contrôle `bmRequestType = 0xC0`, 2 octets lus en retour, même pour une écriture.

| Requête | Rôle | wValue | wIndex |
|---|---|---|---|
| `0xB3` | lire un registre | 0 | registre |
| `0xB4` | écrire un registre | voir ci-dessous | voir ci-dessous |

La valeur lue est en gros-boutiste.

Pour écrire la valeur `V` (16 bits) dans le registre `R` (8 bits) :

- `wIndex = (V & 0xFF00) | R`
- `wValue = 0x8800 | (V & 0x00FF)`

Le driver contient aussi des écritures codées autrement, que la caméra décode elle-même. Le programme les rejoue telles quelles.

Le registre `0xF0` choisit la page. Les variables internes du MT9D131 passent par `0xC6` (adresse) et `0xC8` (valeur), page 1.

## Démarrage

1. Page 0, réglage de l'horloge, attente de 100 ms, registre `0x65` à 0.
2. Envoi du format, puis lecture de l'état du capteur dans `0xC8` : 3 = aperçu (800 × 600), 7 = capture (grandes tailles).
3. Choix du réglage alternatif : le flux part aussitôt, sans autre commande.

## Images

- Pixels UYVY, 2 octets par pixel, sans en-tête.
- Fin d'image : plusieurs micro-trames vides de suite (plus de 2 dans le driver d'origine).
- Sous Linux, beaucoup de paquets portent le statut `EPROTO`, y compris les vides. C'est normal : il faut garder leurs données et compter les vides.

## Scintillement

Le capteur lit l'image ligne par ligne. Sous un éclairage à 50 Hz, le temps de pose doit être un multiple de 10 ms. Le programme mesure la durée d'une ligne (environ 0,15 ms en 800 × 600), puis l'indique au pilote anti-scintillement du capteur (`0x2413` pour 50 Hz, `0x2411` pour 60 Hz).
