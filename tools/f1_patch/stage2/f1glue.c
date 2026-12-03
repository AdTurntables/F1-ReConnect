/*
 * f1glue.c - Bruecke zwischen NIs Threads (F1 FW 0x000B) und f1midi.
 *
 * Laeuft nur ueber die Haken in hooks.S (gen_hooks.py): diese schalten auf einen eigenen Stack und
 * auf cp/dp des Blobs um. Der Blob hat KEINE dp-Daten: aller Zustand liegt an festen Adressen im
 * freien RAM (f1layout.h), uninitialisiert; die Initialisierung macht der erste RX-Aufruf je Start
 * (Startwort f1_boot_word im Image = 0 nach jedem Laden durch den Bootloader, zusaetzlich Magic).
 *
 * Keine eigenen Threads, Timer, Locks oder Kanalenden (Ressourcenbilanz exakt wie NI):
 *   RX   = NIs HID-Thread 0x104d0 (Haken an 0x1056e, statt 0x167a4): MIDI vom Host -> LED-Report 0x1bec0
 *   TX   = NIs Sender-Thread 0x1062e (Haken an 0x10646, statt 0x17188): sendet selbst ueber 0x17188 wie
 *          das Original und darf dabei blockieren
 *   Gate = NIs Eingabe-Thread fn_10e74 (0x10fb4, hooks.S f1_gate): stoesst den Sender nur an, wenn er
 *          nicht gerade sendet (busy == 0); sonst merkt es pending. Damit blockiert der Eingabe-Thread
 *          nie im Handshake 0x10fba (Flash-Dienst und DFU-Stopp bleiben erreichbar).
 * Protokoll f1_gate_flags (im Image, nach jedem Laden 0): g[0] = busy, g[1] = pending.
 *   Gate:  busy == 0 und (Aenderung oder pending) -> busy := 1, pending := 0, Handshake
 *          busy != 0 und Aenderung                -> pending := 1, kein Handshake
 *   TX:    Schleife { pending := 0; senden } solange pending; dann busy := 0 (zuletzt), Rueckgabe.
 *   Wer ausserhalb des TX-Hakens eine Sendung braucht (Init, Dump-Anforderung, unkonfiguriert),
 *   setzt pending; das Gate (laeuft >= 1x je ms, Handler 0x11352) startet dann den Sender.
 */
#include "f1midi.h"
#include "f1layout.h"

/* NI-Routinen (Adressen per --defsymbol, siehe build_blob.sh) */
extern int ni_xud_getbuf(void *ep, void *buf, int size);                  /* 0x1715c -> 0x17a38 */
extern int ni_xud_setbuf(void *ep, const void *buf, int len, int size);   /* 0x17188 -> 0x17a76 */
/* hooks.S */
extern volatile unsigned *f1_boot_ptr(void);
extern volatile unsigned *f1_gate_ptr(void);    /* [0] busy, [1] pending */

#define NI32(a) (*(volatile unsigned *)(a))
#define NI8(a)  (*(volatile unsigned char *)(a))

#ifndef F1_SNAP_TRIES
#define F1_SNAP_TRIES F1_SNAP_TRIES_DEFAULT
#endif

typedef struct {
    unsigned magic;
    volatile unsigned need_dump;   /* vollen Zustand senden (Start, Busreset, Konfiguration, Kanal 16 CC 127) */
    /* Zaehler (nur zur Diagnose per Debugger) */
    volatile unsigned n_tx_call, n_tx_xfer, n_tx_reset, n_rx_xfer, n_rx_reset, n_rx_led, n_snap_retry;
    f1m_tx_t tx;
    uint8_t rep[24];               /* Momentaufnahme des Input-Reports */
    uint8_t txbuf[64];             /* wortausgerichtet (Offset pruefen: s.u.) */
} f1_state_t;

#define S ((f1_state_t *)F1_STATE_ADDR)
#define RXBUF ((uint8_t *)F1_RXBUF_ADDR)

/* Groesse/Ausrichtung zur Uebersetzungszeit pruefen (C99 ohne static_assert) */
typedef char chk_state_size[(sizeof(f1_state_t) <= F1_STATE_SIZE) ? 1 : -1];
typedef char chk_txbuf_align[((F1_STATE_ADDR + __builtin_offsetof(f1_state_t, txbuf)) % 4 == 0) ? 1 : -1];
typedef char chk_snap_tries[(F1_SNAP_TRIES >= 1) ? 1 : -1];

/* Report 0x1bf14 lesen, bis zwei aufeinanderfolgende Lesungen gleich sind (hoechstens F1_SNAP_TRIES
   Lesungen). NI schreibt die Reglerwerte als zwei getrennte Byte-RMW (0x11244 / 0x11256 -> 0x11d10);
   eine einzelne Lesung kann "Lo neu, Hi alt" sehen (PRUEFUNG_S2_FUNKTION B1). */
static void snapshot(f1_state_t *s)
{
    int i, t;
    for (i = 0; i < F1M_REPORT_LEN; i++) s->rep[i] = NI8(NI_REPORT_ADDR + i);
    for (t = 1; t < F1_SNAP_TRIES; t++) {
        int same = 1;
        for (i = 0; i < F1M_REPORT_LEN; i++) {
            uint8_t b = NI8(NI_REPORT_ADDR + i);
            if (b != s->rep[i]) { same = 0; s->rep[i] = b; }
        }
        if (same) return;
        s->n_snap_retry++;
    }
}

static void state_init(f1_state_t *s)
{
    unsigned *w = (unsigned *)s;
    unsigned i;
    for (i = 0; i < sizeof(f1_state_t) / 4; i++) w[i] = 0;
    f1m_tx_init(&s->tx);
    s->need_dump = 1;
}

/* alles Geaenderte senden; 0 = fertig (oder DFU), -1 = XUD meldet Busreset */
static int send_all(f1_state_t *s, void *ep)
{
    for (;;) {
        int n, r;
        if (NI32(NI_DFU_ADDR)) return 0;              /* DFU waehrend des Sendens: aufhoeren */
        snapshot(s);
        n = f1m_tx_collect(&s->tx, s->rep, s->txbuf, F1M_MAX_PKTS);
        if (n == 0) return 0;
        r = ni_xud_setbuf(ep, s->txbuf, 4 * n, sizeof s->txbuf);   /* blockiert, bis der Host liest */
        s->n_tx_xfer++;
        if (r < 0) return -1;
    }
}

/* ---------------- TX-Haken (Sender-Thread 0x1062e, statt bl 0x17188 @0x10646) ----------------
   r0 = EP 0x81 (r7), r1 = 0x1bf14, r2 = 22, r3 = 0x18. Rueckgabe 0 oder -1 wie das Original
   (bei -1 ruft der Aufrufer 0x17b08). Laeuft nur nach dem Handshake, also mit busy != 0 (Gate). */
int f1_tx_c(void *ep, const uint8_t *buf, int len, int size)
{
    volatile unsigned *g = f1_gate_ptr();
    f1_state_t *s = S;
    int r = 0;
    (void)buf; (void)len; (void)size;
    for (;;) {
        g[1] = 0;                                     /* pending: alles bis hier wird jetzt gesendet */
        if (NI32(NI_DFU_ADDR)) break;                 /* DFU-Modus: nie senden (EP 0x81 gibt es dort nicht) */
        if (*f1_boot_ptr() == 0 || s->magic != F1_MAGIC) break;   /* vor dem ersten RX-Aufruf */
        s->n_tx_call++;
        if (NI32(NI_CFG_ADDR) == 0) {                 /* nicht konfiguriert: nicht senden, spaeter nachholen */
            s->need_dump = 1;
            g[1] = 1;                                 /* Gate fragt jede ms erneut an (Konfiguration abwarten) */
            break;
        }
        if (s->need_dump) { s->need_dump = 0; f1m_tx_dump(&s->tx); }
        r = send_all(s, ep);
        if (r < 0) {                                  /* Busreset: Aufrufer ruft 0x17b08 wie NI 0x1064e */
            s->n_tx_reset++;
            s->need_dump = 1;                         /* Zustand mit der naechsten Sendung (kein pending: */
            break;                                    /*  der Sender steckt gleich in 0x17b08) */
        }
        if (g[1] == 0) break;                         /* waehrend des Sendens nichts Neues gemeldet */
    }
    g[0] = 0;                                         /* busy zuletzt freigeben */
    return r;
}

/* ---------------- RX-Haken (HID-Thread 0x104d0, statt bl 0x167a4 @0x1056e) ----------------
   r0 = 0x1bec0 (LED-Report), r1 = EP 0x01, r2 = 0x51. Rueckgabe egal (0x10572 ueberschreibt r0),
   F1_ORIG = Original 0x167a4 mit Originalargumenten. */
int f1_rx_c(uint8_t *led, void *ep, int len)
{
    f1_state_t *s = S;
    volatile unsigned *boot = f1_boot_ptr();
    (void)len;
    if (NI32(NI_DFU_ADDR)) return F1_ORIG;
    if (*boot == 0 || s->magic != F1_MAGIC) {
        state_init(s);
        s->magic = F1_MAGIC;
        *boot = 1;
        f1_gate_ptr()[1] = 1;         /* pending: Gate stoesst den Sender an -> Zustand senden */
        f1m_rx_idle(led);             /* Lebenszeichen, sofort anzeigen */
        led[0] = 0x80;
        return 0x51;
    }
    for (;;) {
        int req = 0, n = ni_xud_getbuf(ep, RXBUF, F1_RXBUF_SIZE);
        if (n < 0) {                  /* wie Original 0x167de..0x16802: ohne Reset zurueck, NI-Schleife ruft neu */
            s->n_rx_reset++;
            return -1;
        }
        s->n_rx_xfer++;
        if (NI32(NI_DFU_ADDR)) return 0;
        if (n > F1_RXBUF_SIZE) n = F1_RXBUF_SIZE;
        n = f1m_rx_parse_ex(RXBUF, n, led, &req);
        if (req & F1M_REQ_DUMP) {     /* Kanal 16 CC 127: kompletten Zustand erneut senden */
            s->need_dump = 1;
            f1_gate_ptr()[1] = 1;
        }
        if (n) {
            s->n_rx_led++;
            led[0] = 0x80;
            return 0x51;
        }
    }
}
