/* f1midi.c - siehe f1midi.h. Nur Konstanten-Tabellen (landen im cp-Bereich), keine veraenderlichen Statics. */
#include "f1midi.h"

/* gueltige Tastenbits je Report-Byte 1..4: Byte 3 Bit 1/0 und Byte 4 Bit 0 setzt die Firmware fest auf 0 */
static const uint8_t btn_mask[4] = {0xFF, 0xFF, 0xFC, 0xFE};

/* Note 52..66 -> LED-Byte; Bit 7 = zweite LED (Byte+1) gleich mit setzen (Stop-Tasten), 0 = keine LED */
static const uint8_t note_led[15] = {
    21,          /* 52 SHIFT   */
    20,          /* 53 REVERSE */
    19,          /* 54 TYPE    */
    18,          /* 55 SIZE    */
    17,          /* 56 BROWSE  */
    0, 0, 0,     /* 57 Encoder-Druck, 58, 59: keine LED */
    0x80 | 79,   /* 60 Stop 1 -> 79/80 */
    0x80 | 77,   /* 61 Stop 2 -> 77/78 */
    0x80 | 75,   /* 62 Stop 3 -> 75/76 */
    0x80 | 73,   /* 63 Stop 4 -> 73/74 */
    24,          /* 64 SYNC    */
    23,          /* 65 QUANT   */
    22,          /* 66 CAPTURE */
};

/* 16 Farbtoene, je R, G, B bei voller Stufe (0..127) */
static const uint8_t hue_rgb[16][3] = {
    {127,   0,   0},   /*  0 Rot        */
    {127,  24,   0},   /*  1 Rotorange  */
    {127,  56,   0},   /*  2 Orange     */
    {127,  90,   0},   /*  3 Bernstein  */
    {127, 127,   0},   /*  4 Gelb       */
    { 64, 127,   0},   /*  5 Limette    */
    {  0, 127,   0},   /*  6 Gruen      */
    {  0, 127,  48},   /*  7 Fruehling  */
    {  0, 127, 127},   /*  8 Cyan       */
    {  0,  64, 127},   /*  9 Himmelblau */
    {  0,   0, 127},   /* 10 Blau       */
    { 40,   0, 127},   /* 11 Indigo     */
    { 80,   0, 127},   /* 12 Violett    */
    {127,   0, 127},   /* 13 Magenta    */
    {127,   0,  56},   /* 14 Pink       */
    {127, 127, 127},   /* 15 Weiss      */
};

/* 7-Segment: Bits a=0x01 .. g=0x40; Offsets ab erstem Ziffernbyte: DP+0 g+1 c+2 b+3 a+4 f+5 e+6 d+7 */
static const uint8_t seg_font[10] = {0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F};
static const uint8_t seg_off[7] = {4, 3, 2, 7, 6, 5, 1};   /* a b c d e f g */
#define DIGIT_RIGHT 1
#define DIGIT_LEFT  9
#define SEG_ON      127
#define IDLE_PAD_B  24
#define IDLE_SEG    40

static uint8_t *put(uint8_t *o, uint8_t cin_status, uint8_t d1, uint8_t d2)
{
    o[0] = (uint8_t)(cin_status >> 4);   /* Kabel 0, CIN = Statusnibble */
    o[1] = cin_status;
    o[2] = d1;
    o[3] = d2;
    return o + 4;
}

static int quant(int v)
{
    if (v <= F1M_LOW) return 0;
    if (v >= F1M_HIGH) return 127;
    return v >> 5;
}

void f1m_tx_dump(f1m_tx_t *t)
{
    int i;
    for (i = 0; i < 4; i++) t->btn[i] = 0;      /* gedrueckte Tasten -> Note On */
    t->enc_valid = 0;
    t->ana_force = 0xFF;
}

void f1m_tx_init(f1m_tx_t *t)
{
    int i;
    for (i = 0; i < 8; i++) { t->ana_q[i] = 0; t->ana_v[i] = 0; }
    t->enc = 0;
    t->pad_ = 0;
    f1m_tx_dump(t);
}

int f1m_tx_collect(f1m_tx_t *t, const uint8_t *rep, uint8_t *out, int maxpk)
{
    int n = 0, i, bit;
    uint8_t *o = out;
    if (maxpk > F1M_MAX_PKTS) maxpk = F1M_MAX_PKTS;

    /* Tasten */
    for (i = 0; i < 4; i++) {
        uint8_t cur = (uint8_t)(rep[1 + i] & btn_mask[i]);
        uint8_t diff = (uint8_t)(cur ^ t->btn[i]);
        for (bit = 7; diff && bit >= 0; bit--) {
            uint8_t m = (uint8_t)(1u << bit);
            if (!(diff & m)) continue;
            if (n >= maxpk) return n;
            {
                uint8_t note = (uint8_t)(F1M_NOTE_BASE + i * 8 + (7 - bit));
                if (cur & m) o = put(o, 0x90, note, 127);
                else         o = put(o, 0x80, note, 0);
            }
            n++;
            t->btn[i] = (uint8_t)(t->btn[i] ^ m);
            diff = (uint8_t)(diff & ~m);
        }
    }

    /* Encoder: relativ, Zweierkomplement */
    if (!t->enc_valid) {
        t->enc = rep[5];
        t->enc_valid = 1;
    } else {
        int d = (int8_t)(uint8_t)(rep[5] - t->enc);
        if (d != 0) {
            if (n >= maxpk) return n;
            if (d > F1M_ENC_MAX) d = F1M_ENC_MAX;
            if (d < -F1M_ENC_MAX) d = -F1M_ENC_MAX;
            o = put(o, 0xB0, F1M_CC_ENC, (uint8_t)(d & 0x7F));
            n++;
            t->enc = (uint8_t)(t->enc + d);
        }
    }

    /* Regler: 8 x uint16 LE ab Byte 6, 12 Bit */
    for (i = 0; i < 8; i++) {
        int v = (rep[6 + 2 * i] | (rep[7 + 2 * i] << 8)) & 0x0FFF;
        int q = quant(v);
        int force = (t->ana_force >> i) & 1;
        int edge = (v <= F1M_LOW || v >= F1M_HIGH);   /* Endbereich: ohne Hysterese */
        int dv = v - t->ana_v[i];
        if (dv < 0) dv = -dv;
        if (!force) {
            if (q == t->ana_q[i]) continue;
            if (dv < F1M_HYST && !edge) continue;
        }
        if (n >= maxpk) return n;
        o = put(o, 0xB0, (uint8_t)(F1M_CC_ANALOG + i), (uint8_t)q);
        n++;
        t->ana_q[i] = (uint8_t)q;
        t->ana_v[i] = (uint16_t)v;
        t->ana_force = (uint8_t)(t->ana_force & ~(1u << i));
    }
    return n;
}

void f1m_pad_color(int v, uint8_t *b, uint8_t *r, uint8_t *g)
{
    int hue, lvl;
    v &= 0x7F;
    if (v == 0) { *b = *r = *g = 0; return; }
    hue = v & 15;
    lvl = (v >> 4) + 1;                         /* 1..8 */
    *r = (uint8_t)((hue_rgb[hue][0] * lvl) >> 3);
    *g = (uint8_t)((hue_rgb[hue][1] * lvl) >> 3);
    *b = (uint8_t)((hue_rgb[hue][2] * lvl) >> 3);
}

static int set(uint8_t *led, int idx, int v)
{
    if (idx < 1 || idx > 80) return 0;
    if (led[idx] == (uint8_t)v) return 0;
    led[idx] = (uint8_t)v;
    return 1;
}

static int set_digit(uint8_t *led, int first, int bits, int level)
{
    int s, c = 0;
    for (s = 0; s < 7; s++) c += set(led, first + seg_off[s], ((bits >> s) & 1) ? level : 0);
    return c;
}

static int note_to_led(int note, int vel, uint8_t *led)
{
    if (note >= F1M_NOTE_BASE && note < F1M_NOTE_BASE + 16) {
        int p = note - F1M_NOTE_BASE + 1;       /* Pad 1..16 */
        uint8_t b, r, g;
        int c;
        f1m_pad_color(vel, &b, &r, &g);
        c = set(led, 22 + 3 * p, b);
        c += set(led, 23 + 3 * p, r);
        c += set(led, 24 + 3 * p, g);
        return c;
    }
    if (note >= 52 && note <= 66) {
        int e = note_led[note - 52];
        int idx = e & 0x7F, c;
        if (!idx) return 0;
        c = set(led, idx, vel);
        if (e & 0x80) c += set(led, idx + 1, vel);
        return c;
    }
    return 0;
}

int f1m_rx_parse(const uint8_t *pk, int len, uint8_t *led)
{
    int req = 0;
    return f1m_rx_parse_ex(pk, len, led, &req);
}

int f1m_rx_parse_ex(const uint8_t *pk, int len, uint8_t *led, int *req)
{
    int i, changed = 0;
    for (i = 0; i + 3 < len; i += 4) {
        const uint8_t *p = pk + i;
        int cin = p[0] & 0x0F, st = p[1], ch = st & 0x0F, d1 = p[2] & 0x7F, d2 = p[3] & 0x7F;
        if (p[0] >> 4) continue;                          /* nur Kabel 0 */
        if ((st >> 4) != cin) continue;                    /* CIN und Status muessen passen */
        if (cin == 0x9 || cin == 0x8) {
            if (ch != 0) continue;
            changed += note_to_led(d1, cin == 0x9 ? d2 : 0, led);
        } else if (cin == 0xB) {
            if (ch == F1M_CH_CTRL && d1 == F1M_CC_DUMP) {
                *req |= F1M_REQ_DUMP;                     /* Kanal 16 CC 127: Zustand anfordern */
            } else if (ch == 1) {
                changed += set(led, d1, d2);              /* Kanal 2: Byte n roh (1..80) */
            } else if (ch == 0 && d1 == F1M_CC_DISPLAY) {
                if (d2 <= 99) {
                    changed += set_digit(led, DIGIT_LEFT, seg_font[d2 / 10], SEG_ON);
                    changed += set_digit(led, DIGIT_RIGHT, seg_font[d2 % 10], SEG_ON);
                } else {
                    changed += set_digit(led, DIGIT_LEFT, 0, 0);
                    changed += set_digit(led, DIGIT_RIGHT, 0, 0);
                }
            }
        }
        /* alle anderen CIN (SysEx 0x4-0x7, Clock 0xF, ...) werden ignoriert */
    }
    return changed;
}

int f1m_rx_idle(uint8_t *led)
{
    int p, c = 0;
    for (p = 1; p <= 16; p++) {
        c += set(led, 22 + 3 * p, IDLE_PAD_B);
        c += set(led, 23 + 3 * p, 0);
        c += set(led, 24 + 3 * p, 0);
    }
    c += set_digit(led, DIGIT_LEFT, 0x40, IDLE_SEG);     /* "-" = Segment g */
    c += set_digit(led, DIGIT_RIGHT, 0x40, IDLE_SEG);
    return c;
}
