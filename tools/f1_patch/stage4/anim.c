/*
 * anim.c - Startanimation des F1 (Stufe 4): f1m_anim(led, t).
 *
 * Im Geraet ein eigener kleiner Blob im Tabellenbereich (F1_ANIM_ADDR, hinter der Belegungstabelle), mit eigenem
 * cp-Bereich: der Einstieg anim_tramp.S (f1m_anim) schaltet cp auf diesen Blob und ruft f1m_anim_impl; danach
 * wieder zurueck. Darum ist diese Datei eigenstaendig (eigene Tabellen, keine Aufrufe in den Haupt-Blob, keine
 * veraenderlichen Daten). In Host- und Simulationsbauten wird sie normal als f1m_anim mitgelinkt.
 *
 * Bild: diagonale Regenbogen-Welle ueber die Pads (dreimal), Tasten/Stops im Takt, Laufschrift "rE.connEct by Adt"
 * (Re:connect by AdT) ueber die 7-Segment-Anzeige, F1M_ANIM_CHAR_MS je Zeichen. Bei F1M_ANIM_MS ist alles dunkel.
 * Fest in der Firmware; Re:Edit aendert nur die Belegungstabelle.
 */
#include "f1midi.h"

#ifdef F1M_ANIM_BLOB
#define ANIM_FN f1m_anim_impl
void f1m_anim_impl(uint8_t *led, unsigned t);
#else
#define ANIM_FN f1m_anim
#endif

/* Laufschrift als 7-Segment-Bits (a=0x01 .. g=0x40, 0x80 = Punkt), vorn/hinten leer */
static const uint8_t text[18] = {
    0x00, 0x50, 0xF9, 0x58, 0x5C, 0x54, 0x54, 0x79, 0x58, 0x78, 0x00, 0x7C, 0x6E, 0x00, 0x77, 0x5E, 0x78, 0x00
};
/* 16 Farbtoene R, G, B bei voller Stufe (wie f1midi.c, Palette des Hosts) */
static const uint8_t hue[16][3] = {
    {127, 0, 0}, {127, 24, 0}, {127, 56, 0}, {127, 90, 0}, {127, 127, 0}, {64, 127, 0}, {0, 127, 0}, {0, 127, 48},
    {0, 127, 127}, {0, 64, 127}, {0, 0, 127}, {40, 0, 127}, {80, 0, 127}, {127, 0, 127}, {127, 0, 56}, {127, 127, 127}
};
/* Offsets der Segmente a..g ab erstem Ziffernbyte (DP = Offset 0) */
static const uint8_t segoff[7] = {4, 3, 2, 7, 6, 5, 1};

/* Dreieck 0..7..0 ueber 16 Schritte, ausserhalb 0 */
static int tri(int x)
{
    if (x < 0 || x > 15) return 0;
    return x < 8 ? x : 15 - x;
}

void ANIM_FN(uint8_t *led, unsigned t)
{
    int i, w = (int)((t % 1500) / 50);           /* Wellenschritt 0..29, je 1,5 s ein Durchlauf */
    for (i = 1; i <= 80; i++) led[i] = 0;
    for (i = 0; i < 16; i++) {                   /* Pads: Diagonale d = Reihe + Spalte */
        int d = (i >> 2) + (i & 3), l = tri(w - 3 * d);
        if (l) {
            const uint8_t *h = hue[(d * 2 + (int)(t / 120)) & 15];
            led[25 + 3 * i] = (uint8_t)((h[2] * (l + 1)) >> 3);   /* B, R, G wie f1m_pad_color(l<<4 | Ton) */
            led[26 + 3 * i] = (uint8_t)((h[0] * (l + 1)) >> 3);
            led[27 + 3 * i] = (uint8_t)((h[1] * (l + 1)) >> 3);
        }
    }
    for (i = 0; i < 8; i++) {                    /* Tasten 17..24 und Stops 73..80: kurz vor/nach den Pads */
        led[17 + i] = (uint8_t)(tri(w - i) * 18);
        led[73 + i] = (uint8_t)(tri(w - 18 - (i >> 1)) * 18);
    }
    i = (int)(t / F1M_ANIM_CHAR_MS);             /* Laufschrift: links Zeichen i, rechts i + 1 */
    if (i < 17) {
        int k, s, bits, first;
        for (k = 0; k < 2; k++) {
            bits = text[i + k];
            first = k ? 1 : 9;                   /* rechte Ziffer ab Byte 1, linke ab Byte 9 */
            for (s = 0; s < 7; s++) led[first + segoff[s]] = ((bits >> s) & 1) ? 127 : 0;
            if (bits & 0x80) led[first] = 127;   /* Punkt */
        }
    }
}
