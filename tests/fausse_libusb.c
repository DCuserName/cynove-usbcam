/* Fausse libusb qui simule la caméra, pour tester sans matériel.
 *
 * Elle imite ce qui a été observé sur la vraie caméra : paquets de 1000 ou 2000
 * octets, statuts d'erreur sur la moitié des paquets, longueurs fausses, pause
 * vide entre deux images. L'image envoyée est une mire de 8 barres de couleur.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

struct iso { unsigned length, actual_length; int status; };
struct transfert {
    void *handle; uint8_t flags; unsigned char endpoint, type; unsigned timeout;
    int status, length, actual_length; void (*callback)(struct transfert *);
    void *user_data; unsigned char *buffer; int nb; struct iso iso[];
};

static struct transfert *file[64];
static int entree, sortie, annule, pause_restante;
static int largeur = 800, hauteur = 600, etat, page, adresse, direct, variables[65536];
static long position;

/* Commandes des tests : 1 = refuser le prochain envoi, 2 = ne plus rien envoyer,
 * 3 = caméra débranchée, 0 = tout va bien. */
static int panne;
void simuler_panne(int p) { panne = p; }
int lire_variable(int a) { return variables[a]; }

int libusb_init(void **c) { *c = (void *)1; return 0; }
const char *libusb_error_name(int r) { return r == -99 ? "LIBUSB_ERROR_OTHER" : "ERREUR"; }
void *libusb_open_device_with_vid_pid(void *c, uint16_t v, uint16_t p) {
    if (panne == 3) return 0;
    panne = 0;
    return v == 0x17db && p == 0x9195 ? (void *)2 : 0;
}
void libusb_close(void *h) { entree = sortie = annule = 0; }
void *libusb_get_device(void *h) { return h; }
int libusb_get_device_speed(void *d) { return 3; }
int libusb_set_auto_detach_kernel_driver(void *h, int e) { return 0; }
int libusb_claim_interface(void *h, int i) { return 0; }
int libusb_release_interface(void *h, int i) { return 0; }
int libusb_set_interface_alt_setting(void *h, int i, int a) { return 0; }

int libusb_control_transfer(void *h, uint8_t type, uint8_t requete, uint16_t valeur,
                            uint16_t index, unsigned char *b, uint16_t n, unsigned delai) {
    int x = 0;
    if (requete == 0xb4) {
        direct = (valeur >> 8) == 0x88;
        if (direct) {
            int reg = index & 255, v = (index & 0xff00) | (valeur & 255);
            if (reg == 0xf0) page = v;
            if (reg == 0xc6) adresse = v;
            if (reg == 0xc8 && page == 1) variables[adresse] = v;
        }
        switch (index) {
        case 0xa1e9: etat = 7; break;
        case 0xa1df: etat = 3; break;
        case 0xa166: largeur = 800; hauteur = 600; break;
        case 0xa18d: largeur = 1280; hauteur = 960; break;
        case 0xa111: largeur = 1600; hauteur = 1200; break;
        }
    } else {
        x = index == 0xc8 ? (direct ? variables[adresse] : etat)
          : index == 0x00 ? 0x1519 : index == 0x09 ? 276 : 1;
    }
    b[0] = x >> 8;
    b[1] = x;
    return 2;
}

void *libusb_alloc_transfer(int n) {
    return calloc(1, sizeof(struct transfert) + n * sizeof(struct iso));
}
int libusb_submit_transfer(struct transfert *t) {
    if (panne == 1) return -99;
    file[entree++ % 64] = t;
    return 0;
}
int libusb_cancel_transfer(struct transfert *t) { annule = 1; return 0; }

static const unsigned char barres[8][3] = {
    {235, 128, 128}, {210, 16, 146}, {170, 166, 16}, {145, 54, 34},
    {106, 202, 222}, {81, 90, 240}, {41, 240, 110}, {16, 128, 128}};
unsigned char octet_mire(long p, int l) {
    const unsigned char *c = barres[((p % (l * 2)) / 2 & ~1) * 8 / l];
    return (p & 3) == 0 ? c[1] : (p & 3) == 2 ? c[2] : c[0];
}

int libusb_handle_events_timeout(void *c, void *tv) {
    usleep(4000);
    if (entree == sortie || (panne == 2 && !annule)) return 0;
    struct transfert *t = file[sortie++ % 64];
    if (annule) {
        t->status = 3;
        t->callback(t);
        return 0;
    }
    long total = (long)largeur * hauteur * 2;
    unsigned char *b = t->buffer;
    for (int k = 0; k < t->nb; k++) {
        int max = t->iso[k].length, n = 0;
        t->iso[k].status = 0;
        if (pause_restante) {
            pause_restante--;
            t->iso[k].status = 1;
        } else {
            n = max * (1 + rand() % 2) / 3;
            if (position + n > total) n = total - position;
            for (int j = 0; j < n; j++) b[j] = octet_mire(position + j, largeur);
            position += n;
            if (position == total) { position = 0; pause_restante = 20; }
            t->iso[k].status = rand() % 2;
        }
        /* parfois, en cas d'erreur, la longueur annoncée est le maximum */
        t->iso[k].actual_length =
            n && t->iso[k].status && n % (max / 3) == 0 && rand() % 2 ? max : n;
        b += max;
    }
    t->status = 0;
    t->callback(t);
    return 0;
}
