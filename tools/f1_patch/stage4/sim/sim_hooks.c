/* xsim-Test der echten Haken und des Gates (hooks.S aus gen_hooks.py) + f1glue.c + f1midi.c auf XS1.
   NIs Routinen sind Attrappen (unten bzw. hook_test.S), NIs Datenadressen (0x1bf14 Report, 0x1bf2c
   Sendemerker dp[0x412], 0x1bf40 Konfiguration, 0x1bf44 DFU) und der Blob-RAM (0x1c800..0x1d410) sind
   dieselben festen Adressen wie im Geraet; das Testprogramm liegt darunter (run_sim.sh prueft das).
   Geprueft:
   - Gate (Eingabe-Thread 0x10fb4): Wahrheitstabelle busy/pending/dp[0x412], Erhalt von r0, r2-r10, dp, cp,
     sp (nur r1 = Ergebnis und r11 duerfen sich aendern), dp[0x412] und Nachbarwoerter unberuehrt;
     waehrend der TX-Haken sendet, gibt das Gate nie einen Handshake frei (O5)
   - TX-Haken: Registererhalt r4-r10/dp/cp/sp, busy am Ende 0, pending-Schleife (Aenderung waehrend des
     Sendens wird im selben Aufruf nachgesendet), Rueckgabe 0/-1 wie das Original, DFU -> sofort 0 ohne
     Senden (auch waehrend des Sendens gesetzt), unkonfiguriert -> pending (Abfrage je ms), Dump
   - RX-Haken: Init, Leerlauf-Muster, Kanal 16 CC 127 -> Dump, n < 0 -> Rueckkehr ohne Reset (wie 0x167a4),
     DFU -> Original 0x167a4 mit Originalargumenten, Original-sp und NI-dp
   - Momentaufnahme gegen einen nebenlaeufigen Schreiber (eigener Test-Thread, schreibt Lo/Hi getrennt):
     keine zerrissenen Reglerwerte (mit -DF1_SNAP_TRIES=1 muss der Test anschlagen, siehe run_sim.sh) */
#include <stdio.h>
#include <stdlib.h>
#include "../f1midi.h"
#include "../f1layout.h"

extern int call_hook(void);
extern int f1_tx_hook(void);
extern int f1_rx_hook(void);
extern int f1_gate(void);
extern int gate_probe(void);
extern int test_spawn(void *sp_top);
extern volatile unsigned *f1_boot_ptr(void);   /* Startwort liegt im Code (.text) */
extern volatile unsigned *f1_gate_ptr(void);   /* [0] busy, [1] pending (.text) */

#define W(a)    (*(volatile unsigned *)(a))
#define B(a)    (*(volatile unsigned char *)(a))
#define IN(i)   W(0x1E000 + 4 * (i))
#define IN2(i)  W(0x1E030 + 4 * (i))
#define OUT(i)  W(0x1E040 + 4 * (i))
#define ORIG(i) W(0x1E080 + 4 * (i))
#define REP(i)  B(NI_REPORT_ADDR + (i))
#define NIFLAG  W(NI_SEND_FLAG_ADDR)
#define NI_DP   0x1AEE4u
/* f1_state_t: [0] magic [1] need_dump [2] n_tx_call [3] n_tx_xfer [4] n_tx_reset [5] n_rx_xfer [6] n_rx_reset
   [7] n_rx_led [8] n_snap_retry */
#define ST(i)   W(F1_STATE_ADDR + 4 * (i))

static int fails, checks;
#define CHECK(c) do { checks++; if (!(c)) { printf("FAIL Zeile %d: %s\n", __LINE__, #c); fails++; } } while (0)

static unsigned ep_in[8], ep_out[8];
static unsigned char led[F1M_LED_LEN + 3] __attribute__((aligned(4)));
static volatile unsigned *G;

/* ---- Attrappen der NI-XUD-Routinen ---- */
static volatile int sb_calls, sb_ret, sb_bad;
static volatile int sb_npk;
static unsigned char sb_pk[512][4];
static volatile int sb_hook, hk_c0;            /* Szenario, das im Senden laeuft (nebenlaeufiger Eingabe-Thread) */
static void run_sb_hook(int call);
int ni_xud_setbuf(void *ep, const void *buf, int len, int size)
{
    const unsigned char *b = buf;
    int i;
    if (ep != ep_in || len % 4 || len > 60 || size != 64 || ((unsigned)buf & 3)) sb_bad++;
    if (G[0] == 0) sb_bad++;                    /* Senden nur mit busy != 0 */
    for (i = 0; i + 3 < len && sb_npk < 512; i += 4, sb_npk++) {
        sb_pk[sb_npk][0] = b[i]; sb_pk[sb_npk][1] = b[i + 1]; sb_pk[sb_npk][2] = b[i + 2]; sb_pk[sb_npk][3] = b[i + 3];
    }
    sb_calls++;
    if (sb_hook) run_sb_hook(sb_calls - hk_c0);   /* 1 = erster Sendeaufruf im Szenario */
    return sb_ret;
}

/* Empfangs-Skript: Laenge (-1 = Busreset) + Daten */
static const int *gb_len; static const unsigned char (*gb_dat)[8]; static int gb_n, gb_pos, gb_over;
int ni_xud_getbuf(void *ep, void *buf, int size)
{
    unsigned char *b = buf;
    int l, i;
    if (ep != ep_out || size != F1_RXBUF_SIZE || buf != (void *)F1_RXBUF_ADDR) sb_bad++;
    if (gb_pos >= gb_n) {                       /* Skript zu Ende: Aenderung erzwingen, damit der Haken zurueckkehrt */
        gb_over++;
        b[0] = 0x0B; b[1] = 0xB1; b[2] = 1; b[3] = (unsigned char)(gb_over & 0x7F);
        return 4;
    }
    l = gb_len[gb_pos];
    if (l > 0) for (i = 0; i < l; i++) b[i] = gb_dat[gb_pos][i];
    gb_pos++;
    return l;
}

static int count_pk(int from, int b0, int b1, int b2, int b3)
{
    int i, c = 0;
    for (i = from; i < sb_npk; i++)
        if (sb_pk[i][0] == b0 && sb_pk[i][1] == b1 && (b2 < 0 || sb_pk[i][2] == b2) && (b3 < 0 || sb_pk[i][3] == b3)) c++;
    return c;
}
#define has_pk(f, a, b, c, d) (count_pk(f, a, b, c, d) > 0)

/* Haken bzw. Gate wie NI aufrufen; prueft Registererhalt und dp/cp/sp. dp = NI-dp (Gate) bzw. fremdes dp. */
static int call(int (*fn)(void), unsigned a0, unsigned a1, unsigned a2, unsigned a3, unsigned dp)
{
    int i, r;
    IN(0) = (unsigned)fn; IN(1) = a0; IN(2) = a1; IN(3) = a2; IN(4) = a3;
    for (i = 0; i < 7; i++) IN(5 + i) = 0x40400000u + i;     /* IN(5+i) = r(4+i) */
    IN2(0) = dp; IN2(1) = 0x1E300;                            /* fremdes cp wie NIs 0x1aadc */
    r = call_hook();
    for (i = 0; i < 7; i++) CHECK(OUT(i) == IN(5 + i));
    CHECK(OUT(8) == dp && OUT(9) == 0x1E300);
    CHECK(OUT(10) == OUT(11));
    return r;
}

/* Gate wie an 0x10fb4: r0 und r2/r3 muessen erhalten bleiben, Ergebnis in r1 */
static unsigned gate(void)
{
    call(f1_gate, 0x0BADC0DEu, 0x5A5A5A5Au, 0x22222222u, 0x33333333u, NI_DP);
    CHECK(OUT(7) == 0x0BADC0DEu && OUT(13) == 0x22222222u && OUT(14) == 0x33333333u);
    return OUT(12);
}
static int tx(void) { return call(f1_tx_hook, (unsigned)ep_in, NI_REPORT_ADDR, 22, 0x18, 0x1E200); }
static int rx(unsigned a3) { return call(f1_rx_hook, (unsigned)led, (unsigned)ep_out, 0x51, a3, 0x1E200); }

/* Ein Eingabe-Ereignis wie in fn_10e74: Handler setzt dp[0x412] (changed), dann Gate an 0x10fb4; gibt das
   Gate den Handshake frei, laeuft der Sender (TX-Haken). 0x10f62 setzt dp[0x412] danach wieder 0.
   Rueckgabe: -9 = kein Handshake, sonst Rueckgabe des TX-Hakens. */
static int event(unsigned changed)
{
    unsigned r1;
    int r = -9;
    NIFLAG = changed;
    r1 = gate();
    CHECK(NIFLAG == changed);                   /* Gate schreibt dp[0x412] nie */
    if (r1) {
        CHECK(G[0] != 0);                       /* Gate hat den Sender vor dem Handshake belegt */
        r = tx();
        CHECK(G[0] == 0);                       /* TX-Haken gibt busy immer frei */
    }
    NIFLAG = 0;
    return r;
}

/* ---- Szenario-Haken im Senden ---- */
static volatile unsigned probe_r1, probe_busy, probe_pend, probe_n;
static void hook_change_pad2(int c)             /* Eingabe-Thread meldet eine Aenderung, waehrend gesendet wird */
{
    if (c != 1) return;
    REP(1) = 0x40;                              /* Pad 2 */
    NIFLAG = 1;
    probe_r1 = gate_probe();
    probe_busy = G[0]; probe_pend = G[1];
    NIFLAG = 0;
}
static void hook_many_events(int c)             /* Sender haengt: viele Ereignisse, keins darf durch */
{
    int i;
    (void)c;
    for (i = 0; i < 50; i++) {
        NIFLAG = (unsigned)(i & 1);
        if (gate_probe()) probe_r1++;
        probe_n++;
    }
    NIFLAG = 0;
}
static void hook_dfu(int c)                     /* DFU wird gesetzt, waehrend gesendet wird, dazu eine Aenderung */
{
    if (c != 1) return;
    W(NI_DFU_ADDR) = 1;
    REP(1) = 0x10;
    NIFLAG = 1;
    probe_r1 = gate_probe();
    NIFLAG = 0;
}

enum { HK_NONE, HK_PAD2, HK_MANY, HK_DFU };
static void run_sb_hook(int c)
{
    if (sb_hook == HK_PAD2) hook_change_pad2(c);
    else if (sb_hook == HK_MANY) hook_many_events(c);
    else if (sb_hook == HK_DFU) hook_dfu(c);
}

/* ---- nebenlaeufiger Schreiber (eigener Test-Thread): Regler 0 pendelt 0x0FF <-> 0x100, Lo vor Hi ---- */
static volatile int wr_run, wr_count;
static unsigned wr_stack[256];
void writer_c(void)
{
    volatile int k;
    while (wr_run) {
        REP(6) = 0x00;                          /* 0x0FF -> 0x100: Zwischenstand 0x000 */
        for (k = 0; k < 4; k++) ;
        REP(7) = 0x01;
        for (k = 0; k < 300; k++) ;
        REP(6) = 0xFF;                          /* 0x100 -> 0x0FF: Zwischenstand 0x1FF */
        for (k = 0; k < 4; k++) ;
        REP(7) = 0x00;
        for (k = 0; k < 300; k++) ;
        wr_count++;
    }
    wr_count = -1;
}

int main(void)
{
    int r, n0, c0, i;
    unsigned a;
    G = f1_gate_ptr();
    for (a = 0x1E000; a < 0x1E100; a += 4) W(a) = 0;   /* Proben-Bereich */
    /* Speicherlage pruefen: Testprogramm-Daten unter dem NI-/Blob-Bereich, Stack darueber */
    CHECK((unsigned)led < NI_LEDREP_ADDR && (unsigned)sb_pk < NI_LEDREP_ADDR && (unsigned)wr_stack < NI_LEDREP_ADDR);
    CHECK((unsigned)&r > 0x1E100);
    /* NI-Zustand: nicht konfiguriert, kein DFU; Report mit Reglern */
    for (a = 0x1BE80; a < 0x1BF80; a += 4) W(a) = 0;
    REP(0) = 1;
    for (i = 0; i < 8; i++) { REP(6 + 2 * i) = (unsigned char)((500 + 400 * i) & 0xFF); REP(7 + 2 * i) = (unsigned char)((500 + 400 * i) >> 8); }
    W(NI_SEND_FLAG_ADDR + 4) = 0x22222222u;     /* Nachbar von dp[0x412] (davor liegt das Report-Ende 0x1bf29) */
    /* Blob-RAM mit Altlast fuellen (Magic aus einem frueheren Lauf!) */
    for (a = F1_RAM_START; a < F1_RAM_END; a += 4) W(a) = 0xA5A5A5A5u;
    ST(0) = F1_MAGIC;
    CHECK(*f1_boot_ptr() == 0 && G[0] == 0 && G[1] == 0);    /* im Image 0 */
    CHECK((unsigned)G == (unsigned)f1_boot_ptr() + 4);

    /* 1) Gate: Wahrheitstabelle (busy, pending, dp[0x412]) -> (Handshake?, busy, pending) */
    {
        static const unsigned tb[][3] = {{0, 0, 0}, {0, 0, 1}, {0, 0, 5}, {0, 1, 0}, {0, 7, 1},
                                         {1, 0, 0}, {1, 0, 1}, {1, 1, 0}, {1, 1, 1}, {9, 0, 3}};
        for (i = 0; i < (int)(sizeof tb / sizeof tb[0]); i++) {
            unsigned busy = tb[i][0], pend = tb[i][1], fl = tb[i][2], r1;
            G[0] = busy; G[1] = pend; NIFLAG = fl;
            r1 = gate();
            CHECK(NIFLAG == fl && *f1_boot_ptr() == 0);
            CHECK(W(NI_SEND_FLAG_ADDR + 4) == 0x22222222u && REP(21) == (unsigned char)(3300 >> 8) && REP(20) == (unsigned char)(3300 & 0xFF));
            if (busy == 0 && (fl || pend)) {      /* frei und etwas zu tun: belegen und Handshake */
                CHECK(r1 == 1 && G[0] != 0 && G[1] == 0);
            } else if (busy == 0) {               /* frei, nichts zu tun */
                CHECK(r1 == 0 && G[0] == 0 && G[1] == 0);
            } else {                              /* belegt: nie Handshake, Aenderung merken */
                CHECK(r1 == 0 && G[0] == busy && ((fl || pend) ? G[1] != 0 : G[1] == 0));
            }
        }
        G[0] = 0; G[1] = 0; NIFLAG = 0;
    }
    /* 1b) "Aenderung geht nicht verloren": Aenderung waehrend busy, dann gibt der TX-Haken frei -> naechstes
       Ereignis (auch ohne neue Aenderung, Handler 0x11352 je ms) startet den Sender */
    G[0] = 1; NIFLAG = 1; CHECK(gate() == 0 && G[1] != 0);
    G[0] = 0; NIFLAG = 0; CHECK(gate() == 1 && G[0] != 0 && G[1] == 0);
    G[0] = 0;

    /* 2) TX-Haken vor der Initialisierung (Altlast-Magic): 0, nichts gesendet */
    r = event(1);
    CHECK(r == 0 && sb_calls == 0 && G[1] == 0);

    /* 3) erster RX-Aufruf: Init, erstes Animationsbild, pending (Sender anstossen), sofort zurueck */
    for (i = 0; i < F1M_LED_LEN; i++) led[i] = 0;
    r = rx(0xDEAD);
    CHECK(r == 0x51 && led[0] == 0x80 && led[2] == 127 && led[13] == 0);   /* Laufschrift: rechts "r" (Segment g) */
    CHECK(ST(0) == F1_MAGIC && ST(1) == 1 && *f1_boot_ptr() == 1 && gb_pos == 0 && G[1] != 0 && G[0] == 0);
    /* 3a) Stufe 4: Startanimation. Ohne T1-Array (Simulation) keine Uhr -> F1_ANIM_TRIES Bilder, dann Leerlauf.
       Jeder Aufruf kehrt sofort zurueck (kein Empfang, wie NIs Animation vor der HID-Schleife). */
    {
        int k;
        for (k = 1; k <= F1_ANIM_TRIES + 5; k++) {
            led[0] = 0;
            r = rx(0xDEAD);
            if (!(r == 0x51 && led[0] == 0x80 && gb_pos == 0)) break;
            if (led[25] == 24 && led[70] == 24 && led[2] == 40) break;     /* Leerlauf-Muster erreicht */
        }
        printf("Startanimation in der Simulation: %d Bilder bis zum Leerlauf\n", k);
        CHECK(k == F1_ANIM_TRIES && led[25] == 24 && led[70] == 24 && led[2] == 40 && gb_pos == 0);
    }

    /* 4) nicht konfiguriert: Gate startet den Sender wegen pending, der sendet nichts und fragt erneut an */
    r = event(0);
    CHECK(r == 0 && sb_calls == 0 && G[1] != 0 && ST(1) == 1);
    r = event(0);
    CHECK(r == 0 && sb_calls == 0 && G[1] != 0);
    /* 5) konfiguriert: naechstes Ereignis (ohne Aenderung) -> Zustand (8 CC), danach Ruhe */
    W(NI_CFG_ADDR) = 1;
    r = event(0);
    CHECK(r == 0 && sb_calls == 1 && sb_npk == 8 && sb_bad == 0 && G[1] == 0 && ST(1) == 0);
    CHECK(has_pk(0, 0x0B, 0xB0, 20, 500 >> 5) && has_pk(0, 0x0B, 0xB0, 27, (500 + 2800) >> 5));
    CHECK(event(0) == -9 && sb_calls == 1);
    /* 6) Pad 1 + Encoder +2 */
    n0 = sb_npk;
    REP(1) = 0x80; REP(5) = 2;
    r = event(1);
    CHECK(r == 0 && has_pk(n0, 0x09, 0x90, 36, 127) && has_pk(n0, 0x0B, 0xB0, 16, 2) && sb_npk - n0 == 2);
    /* 7) Aenderung waehrend des Sendens: Gate gibt keinen Handshake frei, merkt pending, der TX-Haken sendet
       sie im selben Aufruf nach */
    n0 = sb_npk; c0 = sb_calls;
    REP(1) = 0x00; hk_c0 = sb_calls; sb_hook = HK_PAD2;
    r = event(1);
    sb_hook = HK_NONE;
    CHECK(r == 0 && probe_r1 == 0 && probe_busy != 0 && probe_pend != 0);
    CHECK(sb_calls == c0 + 2 && has_pk(n0, 0x08, 0x80, 36, 0) && has_pk(n0, 0x09, 0x90, 37, 127));
    CHECK(G[0] == 0 && G[1] == 0);
    /* 8) Sender haengt (Host liest EP 0x81 nicht): 50 Ereignisse, keins fuehrt zum Handshake (O5) */
    REP(1) = 0x00; probe_r1 = 0; probe_n = 0; hk_c0 = sb_calls; sb_hook = HK_MANY;
    r = event(1);
    sb_hook = HK_NONE;
    CHECK(r == 0 && probe_n == 50 && probe_r1 == 0);
    /* die dabei gemeldeten Aenderungen hat der TX-Haken danach nachgesendet (pending-Schleife) */
    CHECK(G[0] == 0 && G[1] == 0);
    /* 9) XUD meldet -1: Rueckgabe -1 wie das Original (Aufrufer ruft 0x17b08), Zustand danach neu */
    n0 = sb_npk; sb_ret = -1; REP(1) = 0x40;
    r = event(1);
    CHECK(r == -1 && ST(1) == 1 && ST(4) == 1 && G[0] == 0 && G[1] == 0);
    sb_ret = 0; n0 = sb_npk;
    REP(1) = 0x00;
    r = event(1);
    CHECK(r == 0 && count_pk(n0, 0x0B, 0xB0, -1, -1) >= 8 && ST(1) == 0);
    /* 10) Konfiguration weg (Busreset von EP0) und wieder da -> Zustand erneut */
    W(NI_CFG_ADDR) = 0;
    CHECK(event(0) == -9);                       /* nichts zu tun */
    CHECK(event(1) == 0 && G[1] != 0);           /* Aenderung, unkonfiguriert -> pending */
    W(NI_CFG_ADDR) = 1; n0 = sb_npk;
    CHECK(event(0) == 0 && sb_npk - n0 == 8 && G[1] == 0);

    /* 11) RX: n < 0 -> sofort zurueck wie 0x167a4 (kein Reset, LED-Report unberuehrt) */
    {
        static const int len[] = {-1};
        static const unsigned char dat[][8] = {{0}};
        gb_len = len; gb_dat = dat; gb_n = 1; gb_pos = 0; gb_over = 0;
        led[0] = 0; led[21] = 0;
        r = rx(0xDEAD);
        CHECK(r == -1 && gb_pos == 1 && gb_over == 0 && led[0] == 0 && led[21] == 0 && ST(6) == 1);
    }
    /* 12) RX: Paket ohne Wirkung (Kabel 1), Dump-Anforderung Kanal 16 CC 127, dann SHIFT vel 100 + Stop 1 */
    {
        static const int len[] = {4, 4, 8};
        static const unsigned char dat[][8] = {{0x19, 0x90, 52, 9}, {0x0B, 0xBF, 127, 42},
                                               {0x09, 0x90, 52, 100, 0x09, 0x90, 60, 127}};
        gb_len = len; gb_dat = dat; gb_n = 3; gb_pos = 0;
        led[0] = 0;
        r = rx(0xDEAD);
        CHECK(r == 0x51 && gb_pos == 3 && gb_over == 0 && led[0] == 0x80);
        CHECK(led[21] == 100 && led[79] == 127 && led[80] == 127);
        CHECK(ST(1) == 1 && G[1] != 0 && G[0] == 0);
        n0 = sb_npk;
        CHECK(event(0) == 0 && sb_npk - n0 == 8 && ST(1) == 0 && G[1] == 0);   /* Dump: 8 CC (keine Taste gedrueckt) */
    }
    /* 13) DFU waehrend des Sendens: kein weiteres Senden, obwohl eine Aenderung gemeldet wurde */
    c0 = sb_calls; REP(1) = 0x20; hk_c0 = sb_calls; sb_hook = HK_DFU; probe_r1 = 0;
    r = event(1);
    sb_hook = HK_NONE;
    CHECK(r == 0 && sb_calls == c0 + 1 && probe_r1 == 0 && G[0] == 0 && G[1] == 0);
    /* 14) DFU-Modus: TX-Haken sofort 0 ohne Senden; RX-Haken ruft das Original mit Original-Argumenten */
    c0 = sb_calls; REP(1) = 0x08;
    CHECK(event(1) == 0 && sb_calls == c0 && G[0] == 0 && G[1] == 0);
    G[1] = 1;                                    /* auch mit pending: kein Senden, pending geloescht */
    CHECK(event(0) == 0 && sb_calls == c0 && G[1] == 0);
    r = rx(0xBEEF);
    CHECK(r == 0x66 && ORIG(6) == 1);
    CHECK(ORIG(2) == (unsigned)led && ORIG(3) == (unsigned)ep_out && ORIG(4) == 0x51 && ORIG(5) == 0xBEEF);
    CHECK(ORIG(0) == OUT(10) && ORIG(1) == 0x1E200);   /* sp wie beim Aufrufer, NI-dp */
    W(NI_DFU_ADDR) = 0;
    n0 = sb_npk;
    CHECK(event(1) == 0 && has_pk(n0, 0x09, 0x90, 40, 127));   /* nach DFU wieder normal (Pad 5) */
    REP(1) = 0;
    CHECK(event(1) == 0);

    /* 15) Momentaufnahme gegen nebenlaeufigen Schreiber: Regler 0 pendelt 0x0FF/0x100 (CC 7/8, unter der
       Hysterese) -> jeder gesendete CC 20 waere ein zerrissener Wert (0x000 -> CC 0, 0x1FF -> CC 15) */
    REP(6) = 0xFF; REP(7) = 0x00;
    CHECK(event(1) == 0);
    n0 = sb_npk;
    wr_run = 1;
    CHECK(test_spawn(&wr_stack[255]) == 1);
    for (i = 0; i < 2000; i++) event(1);       /* genug Durchlaeufe, damit die Gegenprobe (Einfachlesung) sicher reisst */
    c0 = wr_count;
    wr_run = 0;
    while (wr_count >= 0) ;
    printf("SCHREIBER: %d Wechselpaare, Wiederholungen der Momentaufnahme %u, ZERRISSEN %d\n",
           c0, ST(8), count_pk(n0, 0x0B, 0xB0, 20, -1));
    CHECK(c0 > 10);
#if F1_SNAP_TRIES_TEST > 1
    CHECK(ST(8) > 0);                            /* der Schreiber hat Lesungen wirklich gestoert */
#endif
    CHECK(count_pk(n0, 0x0B, 0xB0, 20, -1) == 0);
    CHECK(sb_bad == 0);

    if (fails) printf("HAKEN-SIM: %d von %d Pruefungen FEHLGESCHLAGEN\n", fails, checks);
    else printf("HAKEN-SIM: alle %d Pruefungen bestanden\n", checks);
    exit(fails != 0);
    return 0;
}
