/* Host-Test fuer f1midi (auch unter xsim lauffaehig, siehe sim/sim_test.c).
   gcc -std=c99 -Wall -Wextra -Werror f1midi.c test_f1midi.c -o test_f1midi && ./test_f1midi */
#include <stdio.h>
#include <string.h>
#include "f1midi.h"

static int fails, checks;
#define CHECK(c) do { checks++; if (!(c)) { printf("FAIL Zeile %d: %s\n", __LINE__, #c); fails++; } } while (0)

static uint8_t rep[F1M_REPORT_LEN];
static uint8_t out[64];

static void set_ana(int i, int v) { rep[6 + 2 * i] = (uint8_t)(v & 0xFF); rep[7 + 2 * i] = (uint8_t)(v >> 8); }

static int has(const uint8_t *o, int n, int b0, int b1, int b2, int b3)
{
    int i;
    for (i = 0; i < n; i++)
        if (o[4 * i] == b0 && o[4 * i + 1] == b1 && o[4 * i + 2] == b2 && o[4 * i + 3] == b3) return 1;
    return 0;
}

static int drain(f1m_tx_t *t)
{
    int n, total = 0, guard = 0;
    while ((n = f1m_tx_collect(t, rep, out, F1M_MAX_PKTS)) > 0 && guard++ < 100) total += n;
    return total;
}

static void test_tx(void)
{
    f1m_tx_t t;
    int n, i;
    memset(rep, 0, sizeof rep);
    rep[0] = 0x01;
    for (i = 0; i < 8; i++) set_ana(i, 1000 + 300 * i);
    rep[5] = 200;
    rep[1] = 0x80;                       /* Pad 1 beim Start gedrueckt */
    f1m_tx_init(&t);

    /* Initialzustand: Note On Pad 1 + 8 CC, kein Encoder */
    n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS);
    CHECK(n == 9);
    CHECK(has(out, n, 0x09, 0x90, 36, 127));
    CHECK(has(out, n, 0x0B, 0xB0, 20, 1000 >> 5));
    CHECK(has(out, n, 0x0B, 0xB0, 27, (1000 + 2100) >> 5));
    CHECK(f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS) == 0);

    /* Ruhe: nichts */
    CHECK(f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS) == 0);

    /* Pad 1 los, SHIFT (Byte 3 Bit 7) und CAPTURE (Byte 4 Bit 1) gedrueckt */
    rep[1] = 0x00; rep[3] = 0x80; rep[4] = 0x02;
    n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS);
    CHECK(n == 3);
    CHECK(has(out, n, 0x08, 0x80, 36, 0));
    CHECK(has(out, n, 0x09, 0x90, 52, 127));
    CHECK(has(out, n, 0x09, 0x90, 66, 127));
    /* Reihenfolge: Byte 1 vor 3 vor 4 */
    CHECK(out[2] == 36 && out[6] == 52 && out[10] == 66);

    /* Stop 1..4 = Byte 4 Bit 7..4 -> Noten 60..63, SYNC Bit 3 = 64, QUANT Bit 2 = 65 */
    rep[4] = 0xFC | 0x02;
    n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS);
    CHECK(n == 6);
    CHECK(has(out, n, 0x09, 0x90, 60, 127) && has(out, n, 0x09, 0x90, 63, 127));
    CHECK(has(out, n, 0x09, 0x90, 64, 127) && has(out, n, 0x09, 0x90, 65, 127));

    /* feste Null-Bits (Byte 3 Bit 1/0, Byte 4 Bit 0) werden ignoriert */
    rep[3] |= 0x03; rep[4] |= 0x01;
    CHECK(f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS) == 0);
    /* Encoder-Druck = Byte 3 Bit 2 -> Note 57; Pad 16 = Byte 2 Bit 0 -> Note 51 */
    rep[3] |= 0x04; rep[2] = 0x01;
    n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS);
    CHECK(n == 2 && has(out, n, 0x09, 0x90, 51, 127) && has(out, n, 0x09, 0x90, 57, 127));

    /* Encoder +3, -2, Ueberlauf 255 -> 1 (+2), grosser Sprung +20 -> 7, 7, 6 */
    rep[5] = 203; n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS);
    CHECK(n == 1 && has(out, 1, 0x0B, 0xB0, 16, 3));
    rep[5] = 201; n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS);
    CHECK(n == 1 && has(out, 1, 0x0B, 0xB0, 16, 126));
    rep[5] = 255; drain(&t);
    rep[5] = 1;   n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS);
    CHECK(n == 1 && has(out, 1, 0x0B, 0xB0, 16, 2));
    rep[5] = 21;
    n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS); CHECK(n == 1 && out[3] == 7);
    n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS); CHECK(n == 1 && out[3] == 7);
    n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS); CHECK(n == 1 && out[3] == 6);
    CHECK(f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS) == 0);
    rep[5] = 1;                           /* -20 -> 121, 121, 122 */
    n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS); CHECK(n == 1 && out[3] == 121);
    drain(&t);

    /* Hysterese: Rauschen +-5 um 2000 erzeugt nichts, auch ueber die 7-Bit-Grenze 2015/2016 */
    set_ana(0, 2014); drain(&t);
    for (i = 0; i < 20; i++) { set_ana(0, 2014 + (i & 1) * 5); CHECK(f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS) == 0); }
    /* +6 und neuer 7-Bit-Wert -> senden */
    set_ana(0, 2020); n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS);
    CHECK(n == 1 && has(out, 1, 0x0B, 0xB0, 20, 2020 >> 5));
    /* Endwerte: 4085 -> 127, 3 -> 0 (auch bei kleinem Schritt) */
    set_ana(4, 4060); drain(&t);                      /* q 126 */
    set_ana(4, 4065); CHECK(f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS) == 0);   /* q 127, aber nur +5 */
    set_ana(4, 4081); n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS);
    CHECK(n == 1 && has(out, 1, 0x0B, 0xB0, 24, 127));                         /* Endbereich erzwingt */
    set_ana(4, 40); drain(&t);                        /* q 1 */
    set_ana(4, 9); n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS);
    CHECK(n == 1 && has(out, 1, 0x0B, 0xB0, 24, 0));
    set_ana(4, 10); CHECK(f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS) == 0);
    /* Fader komplett hoch: monoton, letzter Wert 127 */
    {
        int last = 0, mono = 1, got127 = 0, v;
        for (v = 0; v <= 4095; v += 3) {
            set_ana(5, v);
            n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS);
            for (i = 0; i < n; i++) if (out[4 * i + 2] == 25) {
                if (out[4 * i + 3] < last) mono = 0;
                last = out[4 * i + 3];
                if (last == 127) got127 = 1;
            }
        }
        CHECK(mono && got127);
    }
    /* obere 4 Bit eines Reglerworts werden ignoriert */
    set_ana(6, 0x1000 | 3000); drain(&t);
    set_ana(6, 3000); CHECK(f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS) == 0);

    /* Grenze 15 Pakete: 26 Tasten auf einmal -> 15 + 11, nichts geht verloren */
    rep[1] = rep[2] = 0xFF; rep[3] = 0xFC; rep[4] = 0xFE; drain(&t);
    rep[1] = rep[2] = 0x00; rep[3] = 0x00; rep[4] = 0x00;
    n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS); CHECK(n == 15);
    n = f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS); CHECK(n == 29 - 15);
    CHECK(f1m_tx_collect(&t, rep, out, F1M_MAX_PKTS) == 0);
    /* maxpk kleiner */
    rep[1] = 0xFF;
    n = f1m_tx_collect(&t, rep, out, 3); CHECK(n == 3);
    CHECK(drain(&t) == 5);

    /* Busreset: dump -> alle 8 Regler + gedrueckte Tasten erneut */
    f1m_tx_dump(&t);
    CHECK(drain(&t) == 8 + 8);
}

static void test_rx(void)
{
    uint8_t led[F1M_LED_LEN], b, r, g;
    int c;
    memset(led, 0, sizeof led);
    led[0] = 0x80;

    {   /* SHIFT 52 vel 100, Stop 1 (60) vel 127 -> 79+80, SYNC 64 vel 5 */
        const uint8_t m[] = {0x09, 0x90, 52, 100, 0x09, 0x90, 60, 127, 0x09, 0x90, 64, 5};
        c = f1m_rx_parse(m, sizeof m, led);
        CHECK(c == 4 && led[21] == 100 && led[79] == 127 && led[80] == 127 && led[24] == 5);
        CHECK(f1m_rx_parse(m, sizeof m, led) == 0);        /* gleich -> keine Aenderung */
    }
    {   /* Note Off (CIN 8) und Note On vel 0 schalten aus; Stop 4 (63) -> 73/74 */
        const uint8_t m[] = {0x08, 0x80, 52, 64, 0x09, 0x90, 60, 0, 0x09, 0x90, 63, 50};
        c = f1m_rx_parse(m, sizeof m, led);
        CHECK(c == 5 && led[21] == 0 && led[79] == 0 && led[80] == 0 && led[73] == 50 && led[74] == 50);
    }
    {   /* alle Einzel-LEDs */
        const int note[8] = {52, 53, 54, 55, 56, 64, 65, 66}, idx[8] = {21, 20, 19, 18, 17, 24, 23, 22};
        int i;
        for (i = 0; i < 8; i++) {
            uint8_t m[4] = {0x09, 0x90, 0, 77};
            m[2] = (uint8_t)note[i];
            CHECK(f1m_rx_parse(m, 4, led) == 1 && led[idx[i]] == 77);
        }
    }
    {   /* Pads: Pad 1 (36) vel 127 = Weiss voll; Pad 16 (51) vel 10 = Blau Stufe 1 */
        const uint8_t m[] = {0x09, 0x90, 36, 127, 0x09, 0x90, 51, 10};
        f1m_rx_parse(m, sizeof m, led);
        CHECK(led[25] == 127 && led[26] == 127 && led[27] == 127);     /* B R G Pad 1 */
        CHECK(led[70] == (127 * 1) >> 3 && led[71] == 0 && led[72] == 0);
        f1m_pad_color(0x20 | 0, &b, &r, &g);                            /* Rot Stufe 3 */
        CHECK(r == (127 * 3) >> 3 && g == 0 && b == 0);
        f1m_pad_color(0, &b, &r, &g);
        CHECK(r == 0 && g == 0 && b == 0);
    }
    {   /* Kanal 2 CC n = Byte n roh, Grenzen 0 und 81 werden ignoriert */
        const uint8_t m[] = {0x0B, 0xB1, 1, 11, 0x0B, 0xB1, 80, 99, 0x0B, 0xB1, 0, 5, 0x0B, 0xB1, 81, 5};
        c = f1m_rx_parse(m, sizeof m, led);
        CHECK(c == 2 && led[1] == 11 && led[80] == 99 && led[0] == 0x80);
    }
    {   /* Anzeige: 42 -> links 4 (b c f g), rechts 2 (a b d e g) */
        const uint8_t m[] = {0x0B, 0xB0, 100, 42};
        f1m_rx_parse(m, 4, led);
        /* links Byte 9..16: DP g c b a f e d */
        CHECK(led[10] == 127 && led[11] == 127 && led[12] == 127 && led[13] == 0 && led[14] == 127 && led[15] == 0 && led[16] == 0);
        /* rechts Byte 1..8: DP(11 roh von oben) g c b a f e d */
        CHECK(led[1] == 11 && led[2] == 127 && led[3] == 0 && led[4] == 127 && led[5] == 127 && led[6] == 0 && led[7] == 127 && led[8] == 127);
        {
            const uint8_t blank[] = {0x0B, 0xB0, 100, 127};
            f1m_rx_parse(blank, 4, led);
            CHECK(led[2] == 0 && led[5] == 0 && led[10] == 0 && led[1] == 11);
        }
    }
    {   /* ignoriert: Kabel 1, SysEx, Kanal 3, CIN/Status-Mismatch, Pitchbend, Note auf Kanal 2, Restbytes */
        uint8_t copy[F1M_LED_LEN];
        const uint8_t m[] = {0x19, 0x90, 52, 99, 0x04, 0xF0, 0x7E, 0x7F, 0x07, 0x01, 0x02, 0xF7,
                             0x0B, 0xB2, 5, 5, 0x09, 0xB0, 52, 9, 0x0E, 0xE0, 0, 64, 0x09, 0x91, 52, 9,
                             0x09, 0x90, 52};
        memcpy(copy, led, sizeof led);
        CHECK(f1m_rx_parse(m, sizeof m, led) == 0 && memcmp(copy, led, sizeof led) == 0);
    }
    {   /* Leerlauf-Muster */
        uint8_t l2[F1M_LED_LEN];
        memset(l2, 0, sizeof l2);
        CHECK(f1m_rx_idle(l2) == 16 + 2);
        CHECK(l2[25] == 24 && l2[70] == 24 && l2[26] == 0 && l2[2] == 40 && l2[10] == 40 && l2[0] == 0);
    }
    {   /* 512-Byte-Transfer mit 128 Paketen (HS) */
        uint8_t big[512];
        int i;
        for (i = 0; i < 128; i++) { big[4 * i] = 0x0B; big[4 * i + 1] = 0xB1; big[4 * i + 2] = (uint8_t)(1 + i % 80); big[4 * i + 3] = (uint8_t)(i & 0x7F); }
        c = f1m_rx_parse(big, 512, led);
        CHECK(c > 0 && led[1 + 127 % 80] == 127);
    }
    {   /* Kanal 16 CC 127 (beliebiger Wert) = Zustand anfordern, aendert keine LED */
        uint8_t copy[F1M_LED_LEN];
        const uint8_t dump0[] = {0x0B, 0xBF, 127, 0};
        const uint8_t dump1[] = {0x0B, 0xBF, 127, 99};
        const uint8_t nodump[] = {0x0B, 0xBF, 126, 0, 0x0B, 0xBE, 127, 0, 0x1B, 0xBF, 127, 0,
                                  0x09, 0x9F, 127, 1, 0x0B, 0xB0, 127, 5};
        const uint8_t mixed[] = {0x09, 0x90, 52, 33, 0x0B, 0xBF, 127, 127};
        int req = 0;
        memcpy(copy, led, sizeof led);
        CHECK(f1m_rx_parse_ex(dump0, sizeof dump0, led, &req) == 0 && req == F1M_REQ_DUMP);
        req = 0;
        CHECK(f1m_rx_parse_ex(dump1, sizeof dump1, led, &req) == 0 && req == F1M_REQ_DUMP);
        CHECK(memcmp(copy, led, sizeof led) == 0);
        req = 0;
        CHECK(f1m_rx_parse_ex(nodump, sizeof nodump, led, &req) == 0 && (req & F1M_REQ_DUMP) == 0);   /* CC 126 (Stufe 4: Diagnose, kein Dump), Kanal 15, Kabel 1, Note */
        CHECK(memcmp(copy, led, sizeof led) == 0);
        req = 0;
        CHECK(f1m_rx_parse_ex(mixed, sizeof mixed, led, &req) == 1 && req == F1M_REQ_DUMP && led[21] == 33);
        req = 0;
        CHECK(f1m_rx_parse_ex(dump0, 3, led, &req) == 0 && req == 0);   /* unvollstaendiges Paket */
        CHECK(f1m_rx_parse(dump0, sizeof dump0, led) == 0);
    }
}

int main(void)
{
    test_tx();
    test_rx();
    if (fails) printf("f1midi: %d von %d Pruefungen FEHLGESCHLAGEN\n", fails, checks);
    else printf("f1midi: alle %d Pruefungen bestanden\n", checks);
    return fails != 0;
}
