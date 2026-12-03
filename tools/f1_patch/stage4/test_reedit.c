/* Tests der Stufe-4-Funktionen (Re:Edit-Belegungstabelle) im Uebersetzungskern f1midi.c.
   gcc -std=c99 -Wall -Wextra -Werror f1midi.c test_reedit.c && ./a.out [default_cfg.bin]
   default_cfg.bin = Standardtabelle aus tools/reedit/f1cfg.py (python -I f1cfg.py default ...): muss Byte fuer
   Byte der C-Standardtabelle entsprechen (gleiches Format auf beiden Seiten). */
#include <stdio.h>
#include <string.h>
#include "f1midi.h"

static int fails, checks;
#define CHECK(c) do { checks++; if (!(c)) { printf("FAIL Zeile %d: %s\n", __LINE__, #c); fails++; } } while (0)

static uint8_t cfg[F1M_CFG_SIZE];
static uint8_t rep[F1M_REPORT_LEN];
static uint8_t out[4 * F1M_MAX_PKTS];
static uint8_t led[F1M_LED_LEN];
static f1m_tx_t t;

static uint8_t *E(int slot, int layer) { return cfg + F1M_C_BTN + (slot * 2 + layer) * 4; }
static uint8_t *A(int i, int layer) { return cfg + F1M_C_ANA + (i * 2 + layer) * 4; }
static uint8_t *ENC(int layer) { return cfg + F1M_C_ENC + layer * 4; }

static void press(int slot, int down)
{
    int b = 1 + slot / 8, bit = 7 - slot % 8;
    if (down) rep[b] |= (uint8_t)(1u << bit); else rep[b] &= (uint8_t)~(1u << bit);
}
static void set_ana(int i, int v) { rep[6 + 2 * i] = (uint8_t)(v & 0xFF); rep[7 + 2 * i] = (uint8_t)(v >> 8); }

static void fresh(void)
{
    f1m_cfg_default(cfg);
    f1m_cfg_use(cfg);
    memset(rep, 0, sizeof rep);
    rep[0] = 1;
    memset(led, 0, sizeof led);
    led[0] = 0x80;
}
/* Init + erster Dump abholen */
static void start(void)
{
    int nled = 0, guard = 0;
    f1m_tx_init(&t);
    while (f1m_tx_collect_led(&t, rep, out, F1M_MAX_PKTS, led, &nled) > 0 && guard++ < 10) {}
}
static int coll(void)
{
    int nled = 0;
    return f1m_tx_collect_led(&t, rep, out, F1M_MAX_PKTS, led, &nled);
}
static int pk(int i, int a, int b, int c, int d)
{
    return out[4 * i] == a && out[4 * i + 1] == b && out[4 * i + 2] == c && out[4 * i + 3] == d;
}

int main(int argc, char **argv)
{
    int n, i;

    /* --- a) Standardtabelle = Python-Standardtabelle --- */
    f1m_cfg_default(cfg);
    if (argc > 1) {
        uint8_t py[F1M_CFG_SIZE + 1];
        FILE *f = fopen(argv[1], "rb");
        size_t got = f ? fread(py, 1, sizeof py, f) : 0;
        if (f) fclose(f);
        CHECK(got == F1M_CFG_SIZE);
        CHECK(got == F1M_CFG_SIZE && memcmp(py, cfg, F1M_CFG_SIZE) == 0);
        if (got == F1M_CFG_SIZE)
            for (i = 0; i < F1M_CFG_SIZE; i++)
                if (py[i] != cfg[i]) { printf("  Unterschied bei Byte %d: Python %d, C %d\n", i, py[i], cfg[i]); break; }
    } else {
        printf("Hinweis: ohne default_cfg.bin kein Vergleich mit f1cfg.py\n");
    }

    /* --- b) Taste als CC, Kanal 3 --- */
    fresh();
    E(0, 0)[0] = F1M_T_CC | (2 << 4); E(0, 0)[1] = 10; E(0, 0)[2] = 100; E(0, 0)[3] = 5;
    start();
    press(0, 1); n = coll(); CHECK(n == 1 && pk(0, 0x0B, 0xB2, 10, 100));
    press(0, 0); n = coll(); CHECK(n == 1 && pk(0, 0x0B, 0xB2, 10, 5));
    CHECK(coll() == 0);

    /* --- c) Umschalter (Note) --- */
    fresh();
    E(1, 0)[0] = F1M_T_NOTE | F1M_E_TOGGLE; E(1, 0)[1] = 60; E(1, 0)[2] = 90; E(1, 0)[3] = 0;
    start();
    press(1, 1); n = coll(); CHECK(n == 1 && pk(0, 0x09, 0x90, 60, 90));
    press(1, 0); CHECK(coll() == 0);
    press(1, 1); n = coll(); CHECK(n == 1 && pk(0, 0x08, 0x80, 60, 0));
    press(1, 0); CHECK(coll() == 0);
    press(1, 1); n = coll(); CHECK(n == 1 && pk(0, 0x09, 0x90, 60, 90));
    /* Dump meldet den Zustand, ohne zu kippen */
    f1m_tx_dump(&t);
    n = coll();
    CHECK(n >= 1 && pk(0, 0x09, 0x90, 60, 90));
    press(1, 0); CHECK(coll() == 0);
    f1m_tx_dump(&t); n = coll(); CHECK(n >= 1 && pk(0, 0x09, 0x90, 60, 90));   /* losgelassen, Zustand an */

    /* --- d) Programmwechsel und aus --- */
    fresh();
    E(2, 0)[0] = F1M_T_PC | (15 << 4); E(2, 0)[1] = 33;
    E(3, 0)[0] = F1M_T_OFF;
    start();
    press(2, 1); n = coll(); CHECK(n == 1 && pk(0, 0x0C, 0xCF, 33, 0));
    press(2, 0); CHECK(coll() == 0);
    press(3, 1); CHECK(coll() == 0);
    press(3, 0); CHECK(coll() == 0);
    CHECK((t.btn[0] & 0x10) == 0);

    /* --- e) SHIFT-Ebene --- */
    fresh();
    cfg[F1M_C_FLAGS] = F1M_F_SHIFT;
    E(0, 1)[0] = F1M_T_CC | (1 << 4); E(0, 1)[1] = 77; E(0, 1)[2] = 127; E(0, 1)[3] = 0;
    ENC(1)[0] = F1M_T_CC | (4 << 4); ENC(1)[1] = 50;
    A(4, 1)[0] = F1M_T_CC | (5 << 4); A(4, 1)[1] = 70; A(4, 1)[2] = 0; A(4, 1)[3] = 127;
    rep[5] = 100;
    start();
    press(16, 1); CHECK(coll() == 0);                      /* SHIFT sendet nichts */
    press(0, 1); n = coll(); CHECK(n == 1 && pk(0, 0x0B, 0xB1, 77, 127));
    press(16, 0); CHECK(coll() == 0);
    press(0, 0); n = coll(); CHECK(n == 1 && pk(0, 0x0B, 0xB1, 77, 0));   /* Loslassen auf Ebene 1 */
    press(0, 1); n = coll(); CHECK(n == 1 && pk(0, 0x09, 0x90, 36, 127)); /* ohne SHIFT: Ebene 0 */
    press(0, 0); n = coll(); CHECK(n == 1 && pk(0, 0x08, 0x80, 36, 0));
    press(16, 1); coll();
    rep[5] = 102; n = coll(); CHECK(n == 1 && pk(0, 0x0B, 0xB4, 50, 2));
    set_ana(4, 2048); n = coll(); CHECK(n == 1 && pk(0, 0x0B, 0xB5, 70, 64));
    press(16, 0); coll();
    rep[5] = 101; n = coll(); CHECK(n == 1 && pk(0, 0x0B, 0xB0, 16, 127));
    /* SHIFT ohne Umschalter-Flag sendet seine Note */
    fresh(); start();
    press(16, 1); n = coll(); CHECK(n == 1 && pk(0, 0x09, 0x90, 52, 127));

    /* --- f) Encoder-Modi --- */
    fresh();
    ENC(0)[2] = 1;
    rep[5] = 10; start();
    rep[5] = 13; n = coll(); CHECK(n == 1 && pk(0, 0x0B, 0xB0, 16, 67));
    rep[5] = 11; n = coll(); CHECK(n == 1 && pk(0, 0x0B, 0xB0, 16, 62));
    fresh();
    ENC(0)[2] = 2;
    rep[5] = 10; start();
    rep[5] = 13; n = coll(); CHECK(n == 1 && pk(0, 0x0B, 0xB0, 16, 3));
    rep[5] = 9;  n = coll(); CHECK(n == 1 && pk(0, 0x0B, 0xB0, 16, 0));  /* -4 -> unten begrenzt */
    for (i = 0; i < 30; i++) { rep[5] = (uint8_t)(rep[5] + 7); coll(); }
    CHECK(pk(0, 0x0B, 0xB0, 16, 127));                                  /* oben begrenzt */
    fresh(); ENC(0)[0] = F1M_T_OFF; rep[5] = 0; start();
    rep[5] = 3; CHECK(coll() == 0);
    rep[5] = 4; CHECK(coll() == 0);

    /* --- g) Regler: Bereich und Umkehrung --- */
    fresh();
    A(0, 0)[2] = 127; A(0, 0)[3] = 0;       /* umgekehrt */
    A(1, 0)[2] = 20;  A(1, 0)[3] = 40;
    A(2, 0)[0] = F1M_T_OFF;
    set_ana(0, 0); set_ana(1, 4095); set_ana(2, 4095);
    f1m_tx_init(&t);
    n = coll();
    CHECK(n == 7);                            /* Regler 2 aus: 7 statt 8 */
    CHECK(pk(0, 0x0B, 0xB0, 20, 127) && pk(1, 0x0B, 0xB0, 21, 40) && pk(2, 0x0B, 0xB0, 23, 0));
    set_ana(0, 4095); set_ana(1, 0); n = coll();
    CHECK(n == 2 && pk(0, 0x0B, 0xB0, 20, 0) && pk(1, 0x0B, 0xB0, 21, 20));
    set_ana(2, 0); CHECK(coll() == 0);

    /* --- h) lokales LED-Feedback --- */
    fresh();
    cfg[F1M_C_FLAGS] = F1M_F_LOCAL_LED;
    cfg[F1M_C_LED + 0 * 2] = 0x10 | 6;       /* Pad 1 aus: Gruen Stufe 1 */
    cfg[F1M_C_LED + 0 * 2 + 1] = 0x70 | 0;   /* Pad 1 an: Rot voll */
    cfg[F1M_C_LED + 24 * 2 + 1] = 99;        /* Stop 1 an: 99 */
    E(28, 0)[0] |= F1M_E_TOGGLE;             /* SYNC Umschalter */
    cfg[F1M_C_LED + 28 * 2 + 1] = 111;
    CHECK(f1m_rx_idle(led) > 0);
    CHECK(led[25] == 0 && led[26] == 0 && led[27] == 31);   /* B/R/G Pad 1 aus = Gruen 2/8 */
    start();
    {
        int nled = 0;
        press(0, 1); n = f1m_tx_collect_led(&t, rep, out, F1M_MAX_PKTS, led, &nled);
        CHECK(n == 1 && nled == 2 && led[25] == 0 && led[26] == 127 && led[27] == 0);
        nled = 0; press(0, 0); f1m_tx_collect_led(&t, rep, out, F1M_MAX_PKTS, led, &nled);
        CHECK(nled == 2 && led[26] == 0 && led[27] == 31);
        nled = 0; press(24, 1); f1m_tx_collect_led(&t, rep, out, F1M_MAX_PKTS, led, &nled);
        CHECK(nled == 2 && led[79] == 99 && led[80] == 99);
        press(24, 0); f1m_tx_collect_led(&t, rep, out, F1M_MAX_PKTS, led, &nled);
        CHECK(led[79] == 0 && led[80] == 0);
        press(28, 1); f1m_tx_collect_led(&t, rep, out, F1M_MAX_PKTS, led, &nled); CHECK(led[24] == 111);
        press(28, 0); f1m_tx_collect_led(&t, rep, out, F1M_MAX_PKTS, led, &nled); CHECK(led[24] == 111);
        press(28, 1); f1m_tx_collect_led(&t, rep, out, F1M_MAX_PKTS, led, &nled); CHECK(led[24] == 0);
        /* ohne Flag: LED-Puffer bleibt unberuehrt */
        cfg[F1M_C_FLAGS] = 0;
        nled = 0; press(0, 1); f1m_tx_collect_led(&t, rep, out, F1M_MAX_PKTS, led, &nled);
        CHECK(nled == 0 && led[26] == 0);
    }

    /* --- i) Rueckmeldung vom Host ueber die Tabelle --- */
    fresh();
    E(0, 0)[0] = F1M_T_CC | (2 << 4); E(0, 0)[1] = 10;              /* Pad 1 = CC 10 Kanal 3 */
    E(17, 0)[0] = F1M_T_NOTE | (4 << 4); E(17, 0)[1] = 5;           /* REVERSE = Note 5 Kanal 5 */
    {
        uint8_t m1[4] = {0x0B, 0xB2, 10, 127}, m2[4] = {0x09, 0x94, 5, 66}, m3[4] = {0x08, 0x84, 5, 30};
        uint8_t m4[4] = {0x09, 0x90, 53, 99}, m5[4] = {0x09, 0x90, 36, 127}, m6[4] = {0x0B, 0xB1, 10, 44};
        CHECK(f1m_rx_parse(m1, 4, led) == 3 && led[25] == 127 && led[26] == 127 && led[27] == 127);
        CHECK(f1m_rx_parse(m2, 4, led) == 1 && led[20] == 66);
        CHECK(f1m_rx_parse(m3, 4, led) == 1 && led[20] == 0);          /* Note Off -> aus */
        CHECK(f1m_rx_parse(m4, 4, led) == 0);                          /* alte Note 53 gehoert nicht mehr zu REVERSE */
        CHECK(f1m_rx_parse(m5, 4, led) == 0);                          /* alte Note 36 nicht mehr Pad 1 */
        CHECK(f1m_rx_parse(m6, 4, led) == 1 && led[10] == 44);         /* Roh-LED-Kanal 2 unveraendert */
    }
    /* Anzeige/Dump/Roh-Kanal umgestellt */
    fresh();
    cfg[F1M_C_DISP_CH] = 9; cfg[F1M_C_DISP_CC] = 3; cfg[F1M_C_RAW_CH] = 12; cfg[F1M_C_DUMP_CH] = 0; cfg[F1M_C_DUMP_CC] = 0;
    {
        uint8_t d[4] = {0x0B, 0xB9, 3, 42}, oldd[4] = {0x0B, 0xB0, 100, 42}, raw[4] = {0x0B, 0xBC, 7, 55};
        uint8_t oldraw[4] = {0x0B, 0xB1, 8, 55}, dump[4] = {0x0B, 0xB0, 0, 1}, olddump[4] = {0x0B, 0xBF, 127, 0};
        int req = 0;
        CHECK(f1m_rx_parse(d, 4, led) > 0 && led[1 + 4] == 127);   /* 42: rechte Ziffer 2 hat Segment a */
        memset(led + 1, 0, 80);
        CHECK(f1m_rx_parse(oldd, 4, led) == 0);
        CHECK(f1m_rx_parse(raw, 4, led) == 1 && led[7] == 55);
        CHECK(f1m_rx_parse(oldraw, 4, led) == 0);
        CHECK(f1m_rx_parse_ex(dump, 4, led, &req) == 0 && req == F1M_REQ_DUMP);
        req = 0; CHECK(f1m_rx_parse_ex(olddump, 4, led, &req) == 0 && req == 0);
    }

    /* --- j) Paketgrenze: maxpk 1 liefert dieselbe Folge wie unbegrenzt --- */
    {
        uint8_t seq1[4 * 64], seq2[4 * 64];
        int n1 = 0, n2 = 0, k, g;
        for (k = 0; k < 2; k++) {
            fresh();
            cfg[F1M_C_FLAGS] = F1M_F_SHIFT;
            for (i = 0; i < 16; i++) { E(i, 0)[0] |= F1M_E_TOGGLE; E(i, 1)[0] = F1M_T_CC; E(i, 1)[1] = (uint8_t)i; }
            start();
            press(16, 1); for (i = 0; i < 8; i++) press(i, 1);
            set_ana(3, 3000); rep[5] = 5;
            for (g = 0; g < 40; g++) {
                int nn = f1m_tx_collect(&t, rep, out, k ? 1 : F1M_MAX_PKTS);
                if (!nn) break;
                memcpy((k ? seq2 + 4 * n2 : seq1 + 4 * n1), out, 4 * nn);
                if (k) n2 += nn; else n1 += nn;
            }
            press(16, 0); for (i = 0; i < 16; i++) press(i, 1);
            for (g = 0; g < 40; g++) {
                int nn = f1m_tx_collect(&t, rep, out, k ? 1 : F1M_MAX_PKTS);
                if (!nn) break;
                memcpy((k ? seq2 + 4 * n2 : seq1 + 4 * n1), out, 4 * nn);
                if (k) n2 += nn; else n1 += nn;
            }
        }
        CHECK(n1 == n2 && n1 == 8 + 1 + 1 + 8 && memcmp(seq1, seq2, 4 * n1) == 0);
    }

    /* --- k) ungueltige Tabelle: nie senden, keine LEDs --- */
    fresh();
    cfg[0] = 'X';
    start();
    press(0, 1); CHECK(coll() == 0);
    {
        uint8_t m[4] = {0x09, 0x90, 36, 127};
        CHECK(f1m_rx_parse(m, 4, led) == 0);
        CHECK(f1m_cfg_flags() == 0);
    }
    fresh(); cfg[4] = 3; start(); press(0, 1); CHECK(coll() == 0);

    /* --- l) Startanimation: Bild bei 3 s ganz dunkel, vorher Pads/Anzeige aktiv, nur Bytes 1..80 --- */
    {
        uint8_t a[F1M_LED_LEN + 4];
        unsigned t;
        int lit = 0, f1 = 0, k;
        for (t = 0; t <= F1M_ANIM_MS; t += 10) {
            memset(a, 0xEE, sizeof a);
            f1m_anim(a, t);
            CHECK(a[0] == 0xEE && a[81] == 0xEE);                  /* nur 1..80 */
            for (k = 1; k <= 80; k++) if (a[k] > 127) { CHECK(0); break; }
            for (k = 25; k <= 72; k++) if (a[k]) { lit++; break; }
            if (a[9 + 4] == 0 && a[9 + 6] == 127 && a[9 + 1] == 127 && a[1 + 4] == 127 && a[1 + 0] == 127) f1++;  /* "rE." */
        }
        f1m_anim(a, F1M_ANIM_MS);
        for (k = 1, t = 0; k <= 80; k++) t += a[k];
        CHECK(t == 0);
        CHECK(lit > 100 && f1 == F1M_ANIM_CHAR_MS / 10);          /* "rE." genau ein Zeichenschritt lang */
    }

    /* --- m) Pad-Baenke: SHIFT + Encoder waehlt Bank 1..4, Anzeige "b1".."b4", Pads je Bank, Farben je Bank --- */
    {
        uint8_t *b2 = cfg + F1M_C_BANK;                          /* Bank 2 */
        uint8_t *b4 = cfg + F1M_C_BANK + 2 * F1M_BANK_SIZE;      /* Bank 4 */
        int k, nled;
        fresh();
        cfg[F1M_C_FLAGS] = F1M_F_BANKS | F1M_F_LOCAL_LED;
        b2[0] = F1M_T_CC | (2 << 4); b2[1] = 5; b2[2] = 100; b2[3] = 0;     /* Bank 2, Pad 1: CC 5 Kanal 3 */
        b2[(1 * 2) * 4] = F1M_T_NOTE | F1M_E_TOGGLE | (1 << 4); b2[(1 * 2) * 4 + 1] = 70; b2[(1 * 2) * 4 + 2] = 127;  /* Pad 2 Umschalter */
        b2[128 + 0] = 0x10 | 6;                                   /* Bank 2, Pad 1 aus: Gruen */
        b4[0] = F1M_T_NOTE | (3 << 4); b4[1] = 99; b4[2] = 127;   /* Bank 4, Pad 1: Note 99 Kanal 4 */
        CHECK(f1m_rx_idle(led) > 0 && led[9 + 2] == 127 && led[9 + 4] == 0 && led[1 + 2] == 127 && led[1 + 4] == 0);  /* "b1" */
        rep[5] = 50; start();
        press(0, 1); CHECK(coll() == 1 && pk(0, 0x09, 0x90, 36, 127));       /* Bank 1 wie Standard */
        press(0, 0); coll();
        /* ohne SHIFT: Encoder sendet weiter CC 16 */
        rep[5] = 51; CHECK(coll() == 1 && pk(0, 0x0B, 0xB0, 16, 1) && t.bank == 0);
        /* SHIFT + Encoder rechts: Bank 2, kein MIDI, Anzeige "b2", Pad-Farbe der Bank 2 */
        press(16, 1); coll();
        rep[5] = 52; nled = 0;
        CHECK(f1m_tx_collect_led(&t, rep, out, F1M_MAX_PKTS, led, &nled) == 0 && t.bank == 1 && nled > 0);
        CHECK(led[1 + 4] == 127 && led[1 + 6] == 127 && led[1 + 2] == 0);    /* rechts "2": a, e an, c aus */
        CHECK(led[25] == 0 && led[26] == 0 && led[27] == 31);                 /* Pad 1 gruen (Bank 2 aus) */
        press(16, 0); coll();
        press(0, 1); CHECK(coll() == 1 && pk(0, 0x0B, 0xB2, 5, 100));        /* Bank 2: CC 5 Kanal 3 */
        /* waehrend ein Pad gedrueckt ist: kein Wechsel */
        press(16, 1); coll(); rep[5] = 53; CHECK(coll() == 0 && t.bank == 1);
        press(16, 0); coll();
        press(0, 0); CHECK(coll() == 1 && pk(0, 0x0B, 0xB2, 5, 0));          /* Loslassen in derselben Bank */
        /* Umschalter je Bank: Pad 2 in Bank 2 einschalten, dann Bank 1 -> dort aus, zurueck -> wieder an */
        press(1, 1); CHECK(coll() == 1 && pk(0, 0x09, 0x91, 70, 127)); press(1, 0); coll();
        press(16, 1); coll(); rep[5] = 52; coll(); CHECK(t.bank == 0 && !(t.tog[0] & 2));
        rep[5] = 53; coll(); CHECK(t.bank == 1 && (t.tog[0] & 2));
        /* Grenzen: nicht unter Bank 1, nicht ueber Bank 4 */
        for (k = 0; k < 6; k++) { rep[5] = (uint8_t)(rep[5] + 1); coll(); }
        CHECK(t.bank == 3 && led[1 + 4] == 0 && led[1 + 5] == 127);          /* rechts "4": a aus, f an */
        press(16, 0); coll();
        press(0, 1); CHECK(coll() == 1 && pk(0, 0x09, 0x93, 99, 127)); press(0, 0); coll();
        press(16, 1); coll();
        for (k = 0; k < 6; k++) { rep[5] = (uint8_t)(rep[5] - 1); coll(); }
        CHECK(t.bank == 0);
        press(16, 0); coll();
        /* Licht vom Host gehoert zu den Pads der aktiven Bank */
        {
            uint8_t m1[4] = {0x0B, 0xB2, 5, 127}, m2[4] = {0x09, 0x90, 36, 1};
            int req = 0;
            CHECK(f1m_rx_parse_b(m1, 4, led, &req, 1) == 3 && led[25] == 127);
            CHECK(f1m_rx_parse_b(m2, 4, led, &req, 1) == 0);                   /* Note 36 gehoert zu Bank 1 */
            CHECK(f1m_rx_parse_b(m2, 4, led, &req, 0) > 0);
        }
        /* ohne Flag: SHIFT + Encoder bleibt Encoder (Ebene 1) */
        fresh(); rep[5] = 10; start();
        press(16, 1); coll(); rep[5] = 11;
        CHECK(coll() == 1 && pk(0, 0x0B, 0xB0, 16, 1) && t.bank == 0);
    }

    f1m_cfg_use(0);
    printf("test_reedit: %s %d Pruefungen%s\n", fails ? "FEHLER in" : "alle", checks, fails ? "" : " bestanden");
    return fails ? 1 : 0;
}
