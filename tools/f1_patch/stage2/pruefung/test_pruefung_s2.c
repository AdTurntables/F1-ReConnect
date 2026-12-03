/* Zusatztest (Pruefung Stufe 2/3, Funktion) fuer f1midi - Grenzfaelle und Abgleich mit NI-Code.
 *
 * gcc -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined -I.. ../f1midi.c test_pruefung_s2.c
 *
 * Teil A: Zuordnungen gegen NIs eigenen Werkstest fn_1681c (core0.lst) statt gegen die Doku:
 *   - Tastenwort (Byte3 & 0xF8) | Byte4 << 8 -> Index 0..11 (0x16c3e-0x16cde) -> LED-Index aus 0x1b52c
 *     {79,77,75,73,23,22,21,20,19,18,17,16}, Stops zusaetzlich LED-1 (0x16d54/0x16d8c); Report-Byte = LED+1
 *     (Funktions-LEDs 0x105a2: Byte 17..24 -> LED 16..23, Stops 0x105f6: Byte 73..80 -> LED 72..79).
 *   - Pad-Wort Byte1 << 8 | Byte2, Bit 0x8000 -> Pad 0 (0x168de-0x16b86) -> Kanal j = 3p..3p+2 = Report-Byte 25+j.
 *   - 7-Segment-Font NIs (0x16dec ff.) Bit k -> LED base+k, base 8 = Einer, base 0 = Zehner (0x16ac8-0x16b02),
 *     LED i <- Report-Byte segmap[i] (cp 0x1AD0C, 0x10580).
 * Teil B: Grenzfaelle TX (Encoder, Regler, Paketgrenzen, Zufall), RX (Fuzz, Laengen, CC-100-Grenzen, Palette).
 * Teil C: zerrissene Lesung des Reports (NI schreibt Regler-Lo/Hi getrennt, 0x11244 / 0x11256 ueber 0x11d10).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "f1midi.h"

static int fails, checks, known;
#define CHECK(c) do { checks++; if (!(c)) { printf("FAIL Zeile %d: %s\n", __LINE__, #c); fails++; } } while (0)
/* KNOWN: belegt einen Befund (erwartetes Fehlverhalten), zaehlt nicht als Fehlschlag */
#define KNOWN(c, txt) do { if (c) { known++; printf("BEFUND: %s\n", txt); } else printf("(Befund nicht reproduziert: %s)\n", txt); } while (0)

static uint8_t rep[F1M_REPORT_LEN];
static uint8_t out[64];

static void set_ana(uint8_t *r, int i, int v) { r[6 + 2 * i] = (uint8_t)(v & 0xFF); r[7 + 2 * i] = (uint8_t)(v >> 8); }
static int quant_ref(int v) { return v <= 10 ? 0 : v >= 4080 ? 127 : v >> 5; }

static int drain(f1m_tx_t *t, const uint8_t *r)
{
    int n, total = 0, guard = 0;
    while ((n = f1m_tx_collect(t, r, out, F1M_MAX_PKTS)) > 0 && guard++ < 100) total += n;
    return total;
}

/* ---------------- Teil A: Abgleich mit NI ---------------- */
static const unsigned ni_btn_bit[12] = {0x8000, 0x4000, 0x2000, 0x1000, 0x800, 0x400, 0x200, 0x80, 0x40, 0x20, 0x10, 0x08};
static const int ni_btn_led[12] = {79, 77, 75, 73, 23, 22, 21, 20, 19, 18, 17, 16};
static const uint8_t ni_segmap[16] = {11, 14, 9, 15, 16, 10, 12, 13, 3, 6, 1, 7, 8, 2, 4, 5};
static const uint8_t ni_font[10] = {0xdb, 0x41, 0xf8, 0xf1, 0x63, 0xb3, 0xbb, 0xc1, 0xfb, 0xf3};

static int one_note(const uint8_t *r)
{
    f1m_tx_t t;
    uint8_t base[F1M_REPORT_LEN];
    int n;
    memset(base, 0, sizeof base); base[0] = 1;
    f1m_tx_init(&t);
    drain(&t, base);                                  /* Initialzustand ohne Taste */
    n = f1m_tx_collect(&t, r, out, F1M_MAX_PKTS);
    if (n != 1 || out[0] != 0x09 || out[1] != 0x90 || out[3] != 127) return -1;
    return out[2];
}

static void test_ni_mapping(void)
{
    int i, p, d;
    for (i = 0; i < 12; i++) {                        /* Funktionstasten und Stops */
        uint8_t led[F1M_LED_LEN], m[4];
        int note, e;
        memset(rep, 0, sizeof rep); rep[0] = 1;
        rep[3] = (uint8_t)(ni_btn_bit[i] & 0xF8);
        rep[4] = (uint8_t)(ni_btn_bit[i] >> 8);
        note = one_note(rep);
        CHECK(note >= 52 && note <= 66);
        memset(led, 0, sizeof led);
        m[0] = 0x09; m[1] = 0x90; m[2] = (uint8_t)note; m[3] = 99;
        f1m_rx_parse(m, 4, led);
        CHECK(led[ni_btn_led[i] + 1] == 99);          /* Report-Byte = LED-Index + 1 */
        for (e = 1; e <= 80; e++) {
            int expect = (e == ni_btn_led[i] + 1) || (i < 4 && e == ni_btn_led[i]);
            if ((led[e] != 0) != expect) { CHECK(0); printf("  Taste %d: Byte %d\n", i, e); }
        }
    }
    for (p = 0; p < 16; p++) {                        /* Pads */
        uint8_t led[F1M_LED_LEN], m[4];
        int note, e;
        memset(rep, 0, sizeof rep); rep[0] = 1;
        rep[1] = (uint8_t)((0x8000u >> p) >> 8);
        rep[2] = (uint8_t)((0x8000u >> p) & 0xFF);
        note = one_note(rep);
        CHECK(note == 36 + p);
        memset(led, 0, sizeof led);
        m[0] = 0x09; m[1] = 0x90; m[2] = (uint8_t)note; m[3] = 127;
        f1m_rx_parse(m, 4, led);
        for (e = 1; e <= 80; e++) {
            int expect = e >= 25 + 3 * p && e <= 27 + 3 * p;
            if ((led[e] == 127) != expect) { CHECK(0); printf("  Pad %d: Byte %d\n", p, e); }
        }
    }
    /* Encoder-Druck: Kettenbyte0 Bit0 -> Report Byte 3 Bit 2 (0x11312) -> Note 57, keine LED */
    memset(rep, 0, sizeof rep); rep[0] = 1; rep[3] = 0x04;
    CHECK(one_note(rep) == 57);
    /* 7-Segment: CC 100 = 0..99 gegen NIs Font */
    for (d = 0; d <= 99; d++) {
        uint8_t led[F1M_LED_LEN], m[4] = {0x0B, 0xB0, 100, 0};
        int k, bits_lo = 0, bits_hi = 0;
        memset(led, 0, sizeof led);
        m[3] = (uint8_t)d;
        f1m_rx_parse(m, 4, led);
        for (k = 0; k < 8; k++) {
            if (led[ni_segmap[8 + k]]) bits_lo |= 1 << k;   /* LED 8..15 = Einer */
            if (led[ni_segmap[k]]) bits_hi |= 1 << k;       /* LED 0..7  = Zehner */
        }
        if (bits_lo != ni_font[d % 10] || bits_hi != ni_font[d / 10]) { CHECK(0); printf("  Anzeige %d: %02x %02x\n", d, bits_hi, bits_lo); }
        else checks++;
    }
}

/* ---------------- Teil B: TX-Grenzfaelle ---------------- */
static int is_valid_pkt(const uint8_t *o)
{
    if (o[0] == 0x09 && o[1] == 0x90) return o[3] == 127 && ((o[2] >= 36 && o[2] <= 57) || (o[2] >= 60 && o[2] <= 66));
    if (o[0] == 0x08 && o[1] == 0x80) return o[3] == 0 && ((o[2] >= 36 && o[2] <= 57) || (o[2] >= 60 && o[2] <= 66));
    if (o[0] == 0x0B && o[1] == 0xB0) return (o[2] == 16 || (o[2] >= 20 && o[2] <= 27)) && o[3] < 0x80 && !(o[2] == 16 && o[3] == 0);
    return 0;
}

static void test_tx_edges(void)
{
    f1m_tx_t t;
    int n, i;
    memset(rep, 0, sizeof rep); rep[0] = 1;
    for (i = 0; i < 8; i++) set_ana(rep, i, 2048);
    f1m_tx_init(&t);
    drain(&t, rep);

    /* Encoder: genau +-7, +-8 (7 + 1), Ueberlauf 0 -> 255 = -1 = 127, +127 und -128 */
    rep[5] = 7;   n = f1m_tx_collect(&t, rep, out, 15); CHECK(n == 1 && out[3] == 7);
    rep[5] = 0;   n = f1m_tx_collect(&t, rep, out, 15); CHECK(n == 1 && out[3] == 121);
    rep[5] = 255; n = f1m_tx_collect(&t, rep, out, 15); CHECK(n == 1 && out[3] == 127);
    rep[5] = 7;   n = f1m_tx_collect(&t, rep, out, 15); CHECK(n == 1 && out[3] == 7);
                  n = f1m_tx_collect(&t, rep, out, 15); CHECK(n == 1 && out[3] == 1);
    {   /* Summe der Relativwerte = tatsaechliche Bewegung (+127 und -128 Sprung) */
        int sum = 0, guard = 0, dlt;
        uint8_t start = rep[5];
        rep[5] = (uint8_t)(start + 127);
        while ((n = f1m_tx_collect(&t, rep, out, 15)) > 0 && guard++ < 100) { dlt = out[3] < 64 ? out[3] : out[3] - 128; sum += dlt; }
        CHECK(sum == 127);
        sum = 0; guard = 0; start = rep[5];
        rep[5] = (uint8_t)(start - 128);
        while ((n = f1m_tx_collect(&t, rep, out, 15)) > 0 && guard++ < 100) { dlt = out[3] < 64 ? out[3] : out[3] - 128; sum += dlt; }
        CHECK(sum == -128);
    }
    /* Paketgrenze: 29 Tasten + Encoder + 8 Regler = 38 -> 15 / 15 / 8, Encoder und Regler gehen nicht verloren */
    rep[1] = rep[2] = 0xFF; rep[3] = 0xFC; rep[4] = 0xFE; rep[5] = (uint8_t)(rep[5] + 3);
    for (i = 0; i < 8; i++) set_ana(rep, i, 100 + 400 * i);
    n = f1m_tx_collect(&t, rep, out, 15); CHECK(n == 15);
    n = f1m_tx_collect(&t, rep, out, 15); CHECK(n == 15);
    n = f1m_tx_collect(&t, rep, out, 15); CHECK(n == 8);
    CHECK(f1m_tx_collect(&t, rep, out, 15) == 0);
    /* maxpk 0 / negativ: nichts, kein Zustandsverlust */
    rep[1] = 0;
    CHECK(f1m_tx_collect(&t, rep, out, 0) == 0 && f1m_tx_collect(&t, rep, out, -3) == 0);
    CHECK(drain(&t, rep) == 8);
    /* maxpk > 15 wird auf 15 begrenzt (txbuf 64 B) */
    rep[1] = rep[2] = rep[3] = rep[4] = 0; drain(&t, rep);
    rep[1] = rep[2] = 0xFF; rep[3] = 0xFC;
    CHECK(f1m_tx_collect(&t, rep, out, 100) == 15);
    drain(&t, rep);

    /* Regler: Abwaertsfahrt monoton bis 0, Aufwaertsfahrt bis 127 (Schritt 1) */
    {
        int last = 127, mono = 1, got0 = 0, v;
        set_ana(rep, 2, 4095); drain(&t, rep);
        for (v = 4095; v >= 0; v--) {
            set_ana(rep, 2, v);
            n = f1m_tx_collect(&t, rep, out, 15);
            for (i = 0; i < n; i++) if (out[4 * i + 2] == 22) { if (out[4 * i + 3] > last) mono = 0; last = out[4 * i + 3]; if (!last) got0 = 1; }
        }
        CHECK(mono && got0);
    }
    /* Eigenschaft: nach Stillstand |q_gesendet - quant(v)| <= 1, Endbereiche exakt (Zufallsfahrten) */
    {
        int seed, bad = 0;
        for (seed = 1; seed <= 300; seed++) {
            int v = 2048, step, lastq = -1;
            srand((unsigned)seed);
            f1m_tx_init(&t);
            for (step = 0; step < 400; step++) {
                v += (rand() % 61) - 30;
                if (v < 0) v = 0;
                if (v > 4095) v = 4095;
                set_ana(rep, 7, v);
                while ((n = f1m_tx_collect(&t, rep, out, 15)) > 0)
                    for (i = 0; i < n; i++) if (out[4 * i] == 0x0B && out[4 * i + 2] == 27) lastq = out[4 * i + 3];
            }
            if (lastq < 0) bad++;
            else {
                int d = lastq - quant_ref(v);
                if (d < -1 || d > 1) bad++;
                if ((v <= 10 && lastq != 0) || (v >= 4080 && lastq != 127)) bad++;
            }
        }
        CHECK(bad == 0);
    }
    /* Rauschen mit Amplitude 6 genau ueber einer 7-Bit-Grenze: wie oft wird gesendet? (Dokumentation) */
    {
        int k, cnt = 0;
        f1m_tx_init(&t);
        set_ana(rep, 0, 2016); drain(&t, rep);
        for (k = 0; k < 100; k++) {             /* 100 Abtastungen = 1 s bei 10 ms NI-Takt */
            set_ana(rep, 0, (k & 1) ? 2016 : 2010);
            cnt += f1m_tx_collect(&t, rep, out, 15);
        }
        printf("info: Rauschen +-6 ueber Grenze 2016: %d CC je 100 Abtastungen\n", cnt);
        CHECK(cnt == 100);                      /* keine Unterdrueckung ab Amplitude 6 (by design) */
        cnt = 0;
        for (k = 0; k < 100; k++) { set_ana(rep, 0, (k & 1) ? 2016 : 2011); cnt += f1m_tx_collect(&t, rep, out, 15); }
        CHECK(cnt <= 1);                        /* Amplitude 5: hoechstens ein Nachzuegler */
    }
    /* Fuzz: zufaellige Reports -> nur gueltige Pakete, Zustand konvergiert */
    {
        int it, bad = 0;
        srand(12345);
        f1m_tx_init(&t);
        for (it = 0; it < 20000; it++) {
            int k;
            for (k = 1; k < F1M_REPORT_LEN; k++) if (rand() % 8 == 0) rep[k] = (uint8_t)rand();
            n = f1m_tx_collect(&t, rep, out, 1 + rand() % 15);
            for (k = 0; k < n; k++) if (!is_valid_pkt(out + 4 * k)) bad++;
            if (n < 0 || n > 15) bad++;
        }
        drain(&t, rep);
        CHECK(bad == 0);
        CHECK(t.btn[0] == rep[1] && t.btn[1] == rep[2] && t.btn[2] == (rep[3] & 0xFC) && t.btn[3] == (rep[4] & 0xFE));
        CHECK(t.enc == rep[5]);
    }
    /* dump nach Busreset: Note On nur fuer gedrueckte Tasten, KEIN Note Off fuer inzwischen losgelassene */
    {
        f1m_tx_init(&t);
        memset(rep, 0, sizeof rep); rep[0] = 1; rep[1] = 0x80;
        drain(&t, rep);                              /* Pad 1 gedrueckt gemeldet */
        rep[1] = 0x00;                               /* losgelassen waehrend unkonfiguriert */
        f1m_tx_dump(&t);
        n = f1m_tx_collect(&t, rep, out, 15);
        CHECK(n == 8);                               /* nur 8 CC, kein Note Off 36 (Host hat ggf. haengende Note) */
    }
}

/* ---------------- Teil B: RX-Grenzfaelle ---------------- */
static void test_rx_edges(void)
{
    uint8_t *led = malloc(F1M_LED_LEN);              /* genau 81 Byte auf dem Heap: ASan meldet jedes Ueberschreiten */
    int i, c;
    memset(led, 0, F1M_LED_LEN); led[0] = 0x80;
    {   /* Laengen 0, 3, 7, negativ: nur volle Pakete */
        const uint8_t m[8] = {0x0B, 0xB1, 5, 55, 0x0B, 0xB1, 6, 66};
        CHECK(f1m_rx_parse(m, 0, led) == 0 && f1m_rx_parse(m, 3, led) == 0 && f1m_rx_parse(m, -4, led) == 0);
        CHECK(f1m_rx_parse(m, 7, led) == 1 && led[5] == 55 && led[6] == 0);
    }
    {   /* CC 100: 0 -> "00", 99 -> "99", 100 -> leer, DP (Byte 1, 9) unberuehrt */
        uint8_t m[4] = {0x0B, 0xB0, 100, 0};
        led[1] = 7; led[9] = 8;
        f1m_rx_parse(m, 4, led);
        CHECK(led[5] == 127 && led[13] == 127 && led[2] == 0 && led[10] == 0);   /* a an, g aus beidseitig */
        m[3] = 100; f1m_rx_parse(m, 4, led);
        for (c = 0, i = 2; i <= 16; i++) if (i != 9 && led[i]) c++;
        CHECK(c == 0 && led[1] == 7 && led[9] == 8);
    }
    {   /* Datenbytes mit Bit 7 werden maskiert, nie > 127 im Report */
        const uint8_t m[] = {0x0B, 0xB1, 0x85, 0xFF, 0x09, 0x90, 0xB4, 0xFF};    /* CC 5 = 127, Note 52 (0xB4&0x7F) vel 127 */
        f1m_rx_parse(m, sizeof m, led);
        CHECK(led[5] == 127 && led[21] == 127);
    }
    {   /* Pad: Note Off loescht alle drei Kanaele; Noten 57/58/59/67..127/0..35 aendern nichts */
        const uint8_t on[] = {0x09, 0x90, 40, 127}, off[] = {0x08, 0x80, 40, 99};
        uint8_t copy[F1M_LED_LEN];
        int nt;
        f1m_rx_parse(on, 4, led);
        CHECK(led[37] == 127 && led[38] == 127 && led[39] == 127);
        f1m_rx_parse(off, 4, led);
        CHECK(led[37] == 0 && led[38] == 0 && led[39] == 0);
        memcpy(copy, led, F1M_LED_LEN);
        for (nt = 0; nt < 128; nt++) {
            uint8_t m[4] = {0x09, 0x90, 0, 77};
            if ((nt >= 36 && nt <= 56) || (nt >= 60 && nt <= 66)) continue;
            m[2] = (uint8_t)nt;
            if (f1m_rx_parse(m, 4, led) != 0) { CHECK(0); printf("  Note %d wirkt\n", nt); }
        }
        CHECK(memcmp(copy, led, F1M_LED_LEN) == 0);
    }
    {   /* Palette: alle Werte <= 127, Stufe monoton je Ton, v=0 aus, v=127 Weiss voll */
        int v, bad = 0;
        uint8_t b, r, g, pb = 0, pr = 0, pg = 0;
        for (v = 0; v < 256; v++) {
            f1m_pad_color(v, &b, &r, &g);
            if (b > 127 || r > 127 || g > 127) bad++;
            if ((v & 0x7F) == 0 && (b | r | g)) bad++;
            if ((v & 0x7F) > 0 && !(b | r | g)) bad++;
        }
        for (v = 0; v < 16; v++) {
            int s;
            pb = pr = pg = 0;
            for (s = 0; s < 8; s++) {
                int vel = 16 * s + v;
                if (!vel) continue;
                f1m_pad_color(vel, &b, &r, &g);
                if (b < pb || r < pr || g < pg) bad++;
                pb = b; pr = r; pg = g;
            }
        }
        f1m_pad_color(127, &b, &r, &g);
        CHECK(bad == 0 && b == 127 && r == 127 && g == 127);
        f1m_pad_color(1, &b, &r, &g);
        printf("info: vel 1 -> R%d G%d B%d (Rotorange Stufe 0); vel 100 -> Ton %d Stufe %d\n", r, g, b, 100 & 15, 100 >> 4);
    }
    {   /* Fuzz: zufaellige Pakete, led[0] bleibt, alles <= 127, ASan prueft Grenzen */
        uint8_t *buf = malloc(528);
        int it, bad = 0;
        srand(777);
        for (it = 0; it < 20000; it++) {
            int len = rand() % 529, k;
            for (k = 0; k < len; k++) buf[k] = (uint8_t)rand();
            for (k = 0; k + 3 < len; k += 4) if (rand() & 1) { buf[k] = (uint8_t)(buf[k] & 0x0F); buf[k + 1] = (uint8_t)((buf[k] << 4) | (buf[k + 1] & 0x0F)); }
            f1m_rx_parse(buf, len, led);
            if (led[0] != 0x80) bad++;
            for (k = 1; k <= 80; k++) if (led[k] > 127) bad++;
        }
        CHECK(bad == 0);
        free(buf);
    }
    free(led);
}

/* ---------------- Teil C: zerrissene Lesung ---------------- */
/* NI schreibt im 10-ms-Takt die Regler als zwei getrennte Byte-RMW (0x11244 Lo, dann 0x11256 Hi), der Worker liest
   den Report jederzeit byteweise (f1glue.c snapshot). Modell: Leser sieht den Zwischenzustand "Lo neu, Hi alt". */
static int torn_seq(int from, int to, int stable_read, int *glitch_q)
{
    f1m_tx_t t;
    uint8_t r[F1M_REPORT_LEN], mid[F1M_REPORT_LEN], snap[F1M_REPORT_LEN];
    int n, i, bad = 0, qmin = quant_ref(from < to ? from : to), qmax = quant_ref(from < to ? to : from);
    memset(r, 0, sizeof r); r[0] = 1;
    for (i = 0; i < 8; i++) set_ana(r, i, 2048);
    set_ana(r, 0, from);
    f1m_tx_init(&t); drain(&t, r);
    memcpy(mid, r, sizeof r);
    mid[6] = (uint8_t)(to & 0xFF);                     /* Lo schon neu, Hi noch alt */
    set_ana(r, 0, to);                                 /* Endzustand */
    /* Leser trifft den Zwischenzustand; mit stable_read: zweite Lesung (spaeter) muss gleich sein, sonst wiederholen */
    if (stable_read) memcpy(snap, memcmp(mid, r, sizeof r) ? r : mid, sizeof snap);   /* 1. mid, 2. r -> ungleich -> 3. r */
    else memcpy(snap, mid, sizeof snap);
    *glitch_q = -1;
    n = f1m_tx_collect(&t, snap, out, 15);
    for (i = 0; i < n; i++) if (out[4 * i + 2] == 20) { int q = out[4 * i + 3]; if (q < qmin || q > qmax) { bad++; *glitch_q = q; } }
    drain(&t, r);
    return bad;
}

static void test_torn(void)
{
    int g1, g2, g3, b;
    b = torn_seq(0x0FF, 0x100, 0, &g1);
    KNOWN(b && g1 == 0, "Regler 0x0FF->0x100 (CC 7->8): zerrissene Lesung 0x000 sendet kurz CC 0");
    b = torn_seq(0x100, 0x0FF, 0, &g2);
    KNOWN(b && g2 == 15, "Regler 0x100->0x0FF (CC 8->7): zerrissene Lesung 0x1FF sendet kurz CC 15");
    b = torn_seq(0x7FF, 0x800, 0, &g3);
    KNOWN(b && g3 == 56, "Regler 0x7FF->0x800 (CC 63->64, Mitte): zerrissene Lesung 0x700 sendet kurz CC 56");
    printf("info: Glitch-Werte %d / %d / %d\n", g1, g2, g3);
    /* mit Doppellesung (Vorschlag) kein Ausreisser */
    CHECK(torn_seq(0x0FF, 0x100, 1, &g1) == 0);
    CHECK(torn_seq(0x100, 0x0FF, 1, &g2) == 0);
}

int main(void)
{
    test_ni_mapping();
    test_tx_edges();
    test_rx_edges();
    test_torn();
    if (fails) printf("pruefung_s2: %d von %d Pruefungen FEHLGESCHLAGEN, %d Befunde belegt\n", fails, checks, known);
    else printf("pruefung_s2: alle %d Pruefungen bestanden, %d Befunde belegt\n", checks, known);
    return fails != 0;
}
