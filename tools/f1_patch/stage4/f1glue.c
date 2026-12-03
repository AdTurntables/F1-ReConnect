/*
 * f1glue.c - Bruecke zwischen NIs Threads (F1 FW 0x000B) und f1midi (Stufe 4: Belegung aus der Tabelle
 * F1_CFG_ADDR, lokales LED-Feedback).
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
    /* Stufe 4: lokales LED-Feedback */
    unsigned t1_arr;               /* gefundene Lage der PWM-Stufen von T1 (0 = noch nicht gefunden) */
    volatile unsigned n_t1_scan, n_led_push;
    /* Startanimation (RX-Haken, HID-Thread): Versuche ohne Uhr, Start der Uhr (T1-Zeit, 0 = noch nicht) */
    unsigned anim, anim_last, anim_ticks;   /* Bilder, letzte T1-Zeit (0 = noch keine), aufsummierte Zeit */
} f1_state_t;

#define S ((f1_state_t *)F1_STATE_ADDR)
#define RXBUF ((uint8_t *)F1_RXBUF_ADDR)

/* Groesse/Ausrichtung zur Uebersetzungszeit pruefen (C99 ohne static_assert) */
typedef char chk_state_size[(sizeof(f1_state_t) <= F1_STATE_SIZE) ? 1 : -1];
typedef char chk_txbuf_align[((F1_STATE_ADDR + __builtin_offsetof(f1_state_t, txbuf)) % 4 == 0) ? 1 : -1];
typedef char chk_snap_tries[(F1_SNAP_TRIES >= 1) ? 1 : -1];
#ifdef F1M_CFG_ADDR
typedef char chk_cfg_addr[(F1M_CFG_ADDR == F1_CFG_ADDR) ? 1 : -1];
#endif
typedef char chk_cfg_size[(F1_CFG_ADDR + F1M_CFG_SIZE <= F1_ANIM_ADDR) ? 1 : -1];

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

/* ---------------- lokales LED-Feedback ----------------
   NIs HID-Thread setzt die LEDs nur, wenn vom Host ein Report kommt (Umsetzung 0x1057e..0x10618 -> c_B -> T1).
   Fuer Rueckmeldungen ohne Host schreibt der TX-Haken die PWM-Stufen direkt in T1s Array (fn_11d34 sp[7..86];
   T1 liest es bei jedem PWM-Schritt, 0x11e14 ff.). Die Lage wird gesucht: alle 80 Woerter muessen genau zu dem
   passen, was NIs Umsetzung aus dem aktuellen Report 0x1BEC0 berechnet (Segmente/Tasten exakt, RGB auf
   F1_T1_RGB_TOL). Erst danach wird geschrieben; ohne Fund bleibt es bei den Report-Bytes. */
static unsigned gam(unsigned v)
{
    return v > 127 ? 0 : NI32(NI_GAMMA_ADDR + 4 * v);
}

static unsigned kal(unsigned v, unsigned j)    /* = fn_10190 bis auf Float-Rundung */
{
    return gam(v) * (NI8(NI_RGBCAL_ADDR + j) + 255) / 510;
}

/* Was NIs Umsetzung (0x1057e..0x10618) aus dem Report an T1 schickt: e[0..79].
   cal = 0: RGB ohne Kalibrierfaktor (0x17F - gamma) - Basis fuer die Suche, siehe t1_ok.
   [B Geraet 2026-12-02] Ohne Startanimation kommt NIs erster LED-Aufbau, bevor fn_15f40 die Kalibrierung
   (0x1BE88) aus dem Flash geladen hat: Faktor dann 0.5 statt 1 (cal 0 statt 255). */
static void t1_expect(const volatile uint8_t *led, unsigned *e, int cal)
{
    unsigned i, j;
    for (i = 0; i < 16; i++) e[i] = NI_PWM_MAX - gam(led[NI8(NI_SEGMAP_ADDR + i)]);
    for (i = 16; i < 24; i++) e[i] = gam(led[i + 1]);
    for (i = 72; i < 80; i++) e[i] = gam(led[i + 1]);
    for (j = 0; j < 48; j++) {
        unsigned idx = NI8(NI_RGBMAP_ADDR + j);
        if (idx >= 24 && idx < 72) e[idx] = NI_PWM_MAX - (cal ? kal(led[25 + j], j) : gam(led[25 + j]));
    }
}

/* RGB: kal = gamma * (cal/510 + 0.5) liegt fuer jede Kalibrierung zwischen gamma/2 und gamma */
static int t1_ok(unsigned got, unsigned want, unsigned i)
{
    if (i < 24 || i >= 72) return got == want;
    return got + F1_T1_RGB_TOL >= want && got <= NI_PWM_MAX - (NI_PWM_MAX - want) / 2 + F1_T1_RGB_TOL;
}

static void led_push(f1_state_t *s);

/* passen alle 80 Woerter an Stelle a? */
static int t1_match(unsigned a, const unsigned *e)
{
    unsigned i;
    for (i = 0; i < 80; i++)
        if (!t1_ok(NI32(a + 4 * i), e[i], i)) return 0;
    return 1;
}

/* Suche nur, solange Report und T1 uebereinstimmen, also VOR eigenen Aenderungen am Report */
static void t1_find(f1_state_t *s)
{
    unsigned e[80], a;
    if (s->t1_arr) return;            /* ~0,2 ms je Suchlauf; nur bis zum Fund */
    t1_expect((const volatile uint8_t *)NI_LEDREP_ADDR, e, 0);
    for (a = F1_T1_SCAN_LO; a + 4 * 80 <= F1_T1_SCAN_HI; a += 4)
        if (t1_match(a, e)) { s->t1_arr = a; led_push(s); return; }   /* Farben gleich mit Kalibrierung */
}

static void led_push(f1_state_t *s)
{
    unsigned e[80], a = s->t1_arr, i, k = 0, x, n;
    if (!a) return;
    t1_expect((const volatile uint8_t *)NI_LEDREP_ADDR, e, 1);
    for (i = 0; i < 80; i++)                          /* nur Aenderungen (auch Anzeige), als (Index << 16 | Stufe) nach vorn */
        if (NI32(a + 4 * i) != e[i]) e[k++] = i << 16 | e[i];
    x = NI32(a - 16);
    for (n = 0; NI32(a - 16) == x; n++)
        if (n >= F1_T1_SYNC_MAX) return;              /* T1 steht? nichts schreiben (Report-Bytes bleiben) */
    for (i = 0; i < k; i++) NI32(a + 4 * (e[i] >> 16)) = e[i] & 0xFFFF;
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
        int n, r, nled = 0;
        if (NI32(NI_DFU_ADDR)) return 0;              /* DFU waehrend des Sendens: aufhoeren */
        snapshot(s);
        if (f1m_cfg_flags() & (F1M_F_LOCAL_LED | F1M_F_BANKS)) t1_find(s);
        n = f1m_tx_collect_led(&s->tx, s->rep, s->txbuf, F1M_MAX_PKTS, (uint8_t *)NI_LEDREP_ADDR, &nled);
        if (nled) led_push(s);                        /* LEDs vor dem (blockierenden) Senden */
        if (n == 0) return 0;
        r = ni_xud_setbuf(ep, s->txbuf, 4 * n, sizeof s->txbuf);   /* blockiert, bis der Host liest */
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
        s->anim = 1;                  /* Startanimation statt NIs fn_15038 (Aufruf 0x1050c entfernt) */
        f1m_anim(led, 0);
        led[0] = 0x80;
        return 0x51;
    }
    if (s->anim) {
        /* Uhr = T1-Zeitziel sp[2] (= Array - 20, 100 MHz, waechst je PWM-Periode um 8 ms); dafuer muss das Array
           gefunden sein. NIs HID-Thread setzt nach jeder Rueckgabe alle 80 LEDs (wie bei NIs Animation).
           [B Geraet 2026-12-02] Beim Start springt sp[2] (T1 holt einen Rueckstand auf): nur die Zeit zwischen zwei
           Bildern zaehlen; Spruenge ueber F1_ANIM_STEP_MAX (ein PWM-Schritt ist hoechstens 8 ms) gelten als Aufholen
           und zaehlen nicht. Nach F1_ANIM_MAX_FRAMES Bildern endet die Animation in jedem Fall. */
        unsigned a, t = 0;
        t1_find(s);
        a = s->t1_arr;
        if (a) {
            unsigned now = NI32(a - 20), d = now - s->anim_last;
            if (!s->anim_last || d > F1_ANIM_STEP_MAX) d = 0;
            s->anim_last = now | 1;
            s->anim_ticks += d;
            t = s->anim_ticks / F1_TICKS_1MS;
        } else if (s->anim >= F1_ANIM_TRIES) t = F1M_ANIM_MS;    /* ohne Uhr: Animation auslassen */
        if (s->anim >= F1_ANIM_MAX_FRAMES) t = F1M_ANIM_MS;     /* nie haengen bleiben */
        s->anim++;                    /* Bilder seit dem Start */
        if (t > F1M_ANIM_MS) t = F1M_ANIM_MS;
        f1m_anim(led, t);             /* bei F1M_ANIM_MS ist das Bild ganz dunkel */
        if (t == F1M_ANIM_MS) {
            f1m_rx_idle(led);         /* Leerlauf-Muster bzw. Aus-Licht der Belegung */
            s->anim = 0;
        }
        led[0] = 0x80;
        return 0x51;
    }
    for (;;) {
        int req = 0, n = ni_xud_getbuf(ep, RXBUF, F1_RXBUF_SIZE);
        if (n < 0) {                  /* wie Original 0x167de..0x16802: ohne Reset zurueck, NI-Schleife ruft neu */
            s->n_rx_reset++;
            return -1;
        }
        if (NI32(NI_DFU_ADDR)) return 0;
        if (n > F1_RXBUF_SIZE) n = F1_RXBUF_SIZE;
        n = f1m_rx_parse_b(RXBUF, n, led, &req, s->tx.bank);
        if (req & F1M_REQ_DUMP) {     /* Kanal 16 CC 127: kompletten Zustand erneut senden */
            s->need_dump = 1;
            f1_gate_ptr()[1] = 1;
        }
        if (n) {
            led[0] = 0x80;
            return 0x51;
        }
    }
}
