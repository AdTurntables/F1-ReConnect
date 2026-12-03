/* f1midi.c - siehe f1midi.h. Im Blob nur Konstanten-Tabellen (landen im cp-Bereich), keine veraenderlichen Statics. */
#include "f1midi.h"

/* gueltige Tastenbits je Report-Byte 1..4: Byte 3 Bit 1/0 und Byte 4 Bit 0 setzt die Firmware fest auf 0 */
static const uint8_t btn_mask[4] = {0xFF, 0xFF, 0xFC, 0xFE};

/* Slot 16..30 -> LED-Byte; Bit 7 = zweite LED (Byte+1) gleich mit setzen (Stop-Tasten), 0 = keine LED */
static const uint8_t slot_led[15] = {
    21,          /* 16 SHIFT   */
    20,          /* 17 REVERSE */
    19,          /* 18 TYPE    */
    18,          /* 19 SIZE    */
    17,          /* 20 BROWSE  */
    0, 0, 0,     /* 21 Encoder-Druck, 22, 23: keine LED */
    0x80 | 79,   /* 24 Stop 1 -> 79/80 */
    0x80 | 77,   /* 25 Stop 2 -> 77/78 */
    0x80 | 75,   /* 26 Stop 3 -> 75/76 */
    0x80 | 73,   /* 27 Stop 4 -> 73/74 */
    24,          /* 28 SYNC    */
    23,          /* 29 QUANT   */
    22,          /* 30 CAPTURE */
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

/* ---------------- Belegungstabelle ---------------- */
#ifdef F1M_CFG_ADDR
#define CFG ((const uint8_t *)(F1M_CFG_ADDR))
#else
static uint8_t cfg_std[F1M_CFG_SIZE];
static const uint8_t *cfg_cur;

void f1m_cfg_default(uint8_t *c)
{
    int i, s, l;
    for (i = 0; i < F1M_CFG_SIZE; i++) c[i] = 0;
    c[0] = 'R'; c[1] = 'E'; c[2] = 'D'; c[3] = '1';
    for (i = 1; i < 4; i++)                     /* Baenke 2..4: Pads Note 36..51 auf Kanal 2..4, Licht an 127 */
        for (s = 0; s < 16; s++) {
            uint8_t *b = c + F1M_C_BANK + (i - 1) * F1M_BANK_SIZE;
            for (l = 0; l < 2; l++) {
                b[(s * 2 + l) * 4] = (uint8_t)(F1M_T_NOTE | (i << 4)); b[(s * 2 + l) * 4 + 1] = (uint8_t)(F1M_NOTE_BASE + s);
                b[(s * 2 + l) * 4 + 2] = 127;
            }
            b[128 + s * 2 + 1] = 127;
        }
    c[4] = F1M_CFG_VERSION;
    c[F1M_C_SHIFTSLOT] = 16;
    c[F1M_C_DISP_CH] = 0;  c[F1M_C_DISP_CC] = 100;
    c[F1M_C_RAW_CH] = 1;
    c[F1M_C_DUMP_CH] = 15; c[F1M_C_DUMP_CC] = 127;
    for (s = 0; s < F1M_SLOTS; s++) {
        if (!((F1M_SLOT_MASK >> s) & 1)) continue;
        for (l = 0; l < 2; l++) {
            uint8_t *e = c + F1M_C_BTN + (s * 2 + l) * 4;
            e[0] = F1M_T_NOTE; e[1] = (uint8_t)(F1M_NOTE_BASE + s); e[2] = 127; e[3] = 0;
        }
        c[F1M_C_LED + s * 2 + 1] = 127;
    }
    for (i = 0; i < 8; i++)
        for (l = 0; l < 2; l++) {
            uint8_t *e = c + F1M_C_ANA + (i * 2 + l) * 4;
            e[0] = F1M_T_CC; e[1] = (uint8_t)(20 + i); e[2] = 0; e[3] = 127;
        }
    for (l = 0; l < 2; l++) { c[F1M_C_ENC + l * 4] = F1M_T_CC; c[F1M_C_ENC + l * 4 + 1] = 16; }
    {
        static const char nm[] = "Standard (Stufe 2/3)";
        for (i = 0; nm[i]; i++) c[F1M_C_NAME + i] = (uint8_t)nm[i];
    }
}

void f1m_cfg_use(const uint8_t *c) { cfg_cur = c; }

static const uint8_t *cfg_get(void)
{
    if (!cfg_cur) { f1m_cfg_default(cfg_std); cfg_cur = cfg_std; }
    return cfg_cur;
}
#define CFG (cfg_get())
#endif

static int cfg_ok(const uint8_t *c)
{
    static const uint8_t magic[5] = {'R', 'E', 'D', '1', F1M_CFG_VERSION};
    int i;
    for (i = 0; i < 5; i++)
        if (c[i] != magic[i]) return 0;
    return 1;
}

int f1m_cfg_flags(void)
{
    const uint8_t *c = CFG;
    return cfg_ok(c) ? c[F1M_C_FLAGS] : 0;
}

/* ---------------- Hilfen ---------------- */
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

/* Nachricht einer Tastenbelegung; on = 1 an, 0 aus. Rueckgabe 1 = Paket geschrieben, 0 = nichts zu senden */
static int btn_msg(uint8_t *o, const uint8_t *e, int on)
{
    int ty = e[0] & 3, ch = e[0] >> 4;
    if (ty == F1M_T_NOTE) {
        if (on) put(o, (uint8_t)(0x90 | ch), e[1], e[2]);
        else    put(o, (uint8_t)(0x80 | ch), e[1], e[3]);
        return 1;
    }
    if (ty == F1M_T_CC) { put(o, (uint8_t)(0xB0 | ch), e[1], on ? e[2] : e[3]); return 1; }
    if (ty == F1M_T_PC && on) { put(o, (uint8_t)(0xC0 | ch), e[1], 0); return 1; }
    return 0;
}

static int set(uint8_t *led, int idx, int v)
{
    if (idx < 1 || idx > 80) return 0;
    if (led[idx] == (uint8_t)v) return 0;
    led[idx] = (uint8_t)v;
    return 1;
}

/* LED(s) eines Tasten-Slots setzen (Pads: v = Palettenwert) */
static int slot_to_led(int s, int v, uint8_t *led)
{
    if (s < 16) {
        int p = s + 1;                          /* Pad 1..16 */
        uint8_t b, r, g;
        int c;
        f1m_pad_color(v, &b, &r, &g);
        c = set(led, 22 + 3 * p, b);
        c += set(led, 23 + 3 * p, r);
        c += set(led, 24 + 3 * p, g);
        return c;
    }
    if (s <= 30) {
        int e = slot_led[s - 16];
        int idx = e & 0x7F, c;
        if (!idx) return 0;
        c = set(led, idx, v);
        if (e & 0x80) c += set(led, idx + 1, v);
        return c;
    }
    return 0;
}

/* Eintrag einer Taste auf Ebene l; Pads in Bank 2..4 aus dem Bank-Block */
static const uint8_t *bent(const uint8_t *c, int s, int l, int bank)
{
    if (s < 16 && bank) return c + F1M_C_BANK + (bank - 1) * F1M_BANK_SIZE + (s * 2 + l) * 4;
    return c + F1M_C_BTN + (s * 2 + l) * 4;
}

static int local_led(const uint8_t *c, uint8_t *led, int s, int on, int bank)
{
    const uint8_t *v = (s < 16 && bank) ? c + F1M_C_BANK + (bank - 1) * F1M_BANK_SIZE + 128 : c + F1M_C_LED;
    if (!led || !(c[F1M_C_FLAGS] & F1M_F_LOCAL_LED)) return 0;
    return slot_to_led(s, v[s * 2 + (on ? 1 : 0)] & 0x7F, led);
}

static int set_digit(uint8_t *led, int first, int bits, int level);

/* ---------------- Bedienelemente -> MIDI ---------------- */
void f1m_tx_dump(f1m_tx_t *t)
{
    t->dumpm = F1M_SLOT_MASK;                   /* gedrueckte Tasten -> an, Umschalter -> Zustand */
    t->enc_valid = 0;
    t->ana_force = 0xFF;
}

void f1m_tx_init(f1m_tx_t *t)
{
    unsigned i;
    for (i = 0; i < sizeof *t; i++) ((uint8_t *)t)[i] = 0;
    f1m_tx_dump(t);
}

#ifndef F1M_CFG_ADDR   /* nur fuer Tests: im Blob ruft niemand die Kurzformen */
int f1m_tx_collect(f1m_tx_t *t, const uint8_t *rep, uint8_t *out, int maxpk)
{
    int nled = 0;
    return f1m_tx_collect_led(t, rep, out, maxpk, 0, &nled);
}
#endif

/* Report-Byte b Bit k <-> Slot (b-1)*8 + 7-k: Bits je Byte spiegeln (Slot s <-> Bit s ^ 7, Umkehrung von sich selbst) */
static uint32_t mirror(uint32_t x)
{
    uint32_t r = 0;
    int s;
    for (s = 0; s < 32; s++)
        if ((x >> s) & 1) r |= 1u << (s ^ 7);
    return r;
}

/* Paket fuer eine Tastenbelegung anhaengen: 1 geschrieben, 0 nichts zu senden, -1 kein Platz mehr */
static int emit(uint8_t **o, int *n, int maxpk, const uint8_t *e, int on)
{
    int ty = e[0] & 3;
    if (ty == F1M_T_OFF || (ty == F1M_T_PC && !on)) return 0;
    if (*n >= maxpk) return -1;
    btn_msg(*o, e, on);
    *o += 4;
    (*n)++;
    return 1;
}

int f1m_tx_collect_led(f1m_tx_t *t, const uint8_t *rep, uint8_t *out, int maxpk, uint8_t *led, int *nled)
{
    const uint8_t *c = CFG;
    int n = 0, s, layer = 0, flags, shslot = 32, full = 0;
    uint8_t *o = out;
    uint32_t cur = 0, known = 0;
    if (maxpk > F1M_MAX_PKTS) maxpk = F1M_MAX_PKTS;
    if (!cfg_ok(c)) return 0;                   /* ohne gueltige Tabelle nie senden */
    flags = c[F1M_C_FLAGS];

    for (s = 0; s < 4; s++) {
        cur |= (uint32_t)(rep[1 + s] & btn_mask[s]) << (8 * s);
        known |= (uint32_t)t->btn[s] << (8 * s);
    }
    cur = mirror(cur);
    known = mirror(known);
    if (flags & F1M_F_SHIFT) {
        shslot = c[F1M_C_SHIFTSLOT] & 31;
        layer = (int)((cur >> shslot) & 1);
    }

    /* Tasten. Stand (known) wird nur fuer verarbeitete Slots nachgefuehrt; kein Platz -> Rest beim naechsten Aufruf */
    for (s = 0; s < F1M_SLOTS; s++) {
        uint32_t m = 1u << s;
        int down = (cur & m) != 0, l, on, tg;
        const uint8_t *e;
        if (!(F1M_SLOT_MASK & m)) continue;
        if (t->dumpm & m) {                     /* Zustand melden, ohne Umschalter zu kippen */
            l = layer;
            e = bent(c, s, l, t->bank);
            tg = e[0] & F1M_E_TOGGLE;
            on = tg ? (int)((t->tog[l] >> s) & 1) : down;
            if ((on || tg) && s != shslot && emit(&o, &n, maxpk, e, on) < 0) { full = 1; break; }
            *nled += local_led(c, led, s, on, t->bank);
            t->dumpm &= ~m;
            if (down) { known |= m; if (l) t->lay |= m; else t->lay &= ~m; }
            else known &= ~m;
            continue;
        }
        if (down == ((known & m) != 0)) continue;
        if (s == shslot) {                      /* SHIFT als Umschalter: sendet nichts */
            *nled += local_led(c, led, s, down, 0);
            known ^= m;
            continue;
        }
        l = down ? layer : (int)((t->lay >> s) & 1);
        e = bent(c, s, l, t->bank);
        tg = e[0] & F1M_E_TOGGLE;
        if (down) {
            on = tg ? !((t->tog[l] >> s) & 1) : 1;
            if (emit(&o, &n, maxpk, e, on) < 0) { full = 1; break; }
            if (tg) t->tog[l] ^= m;
            if (l) t->lay |= m; else t->lay &= ~m;
            *nled += local_led(c, led, s, on, t->bank);
        } else if (!tg) {
            if (emit(&o, &n, maxpk, e, 0) < 0) { full = 1; break; }
            *nled += local_led(c, led, s, 0, t->bank);
        }
        known ^= m;
    }
    known = mirror(known);                      /* gemeldeten Stand zurueck in Report-Bitfolge */
    for (s = 0; s < 4; s++) t->btn[s] = (uint8_t)(known >> (8 * s));
    if (full) return n;

    /* Encoder */
    if (!t->enc_valid) {
        t->enc = rep[5];
        t->enc_valid = 1;
    } else {
        int d = (int8_t)(uint8_t)(rep[5] - t->enc);
        if (d != 0) {
            const uint8_t *e = c + F1M_C_ENC + layer * 4;
            if (d > F1M_ENC_MAX) d = F1M_ENC_MAX;
            if (d < -F1M_ENC_MAX) d = -F1M_ENC_MAX;
            if ((flags & F1M_F_BANKS) && ((cur >> (c[F1M_C_SHIFTSLOT] & 31)) & 1)) {
                /* SHIFT + Encoder: Pad-Bank wechseln (nicht, solange ein Pad gedrueckt ist) */
                int nb = t->bank + (d > 0 ? 1 : -1), l;
                if (nb >= 0 && nb < 4 && !(cur & 0xFFFFu)) {
                    for (l = 0; l < 2; l++) {
                        t->ptog[t->bank][l] = (uint16_t)t->tog[l];
                        t->tog[l] = (t->tog[l] & ~0xFFFFu) | t->ptog[nb][l];
                    }
                    t->bank = (uint8_t)nb;
                    if (led) {
                        *nled += set_digit(led, DIGIT_LEFT, 0x7C, SEG_ON);          /* "b" */
                        *nled += set_digit(led, DIGIT_RIGHT, seg_font[nb + 1], SEG_ON);
                        for (s = 0; s < 16; s++)
                            *nled += local_led(c, led, s, (bent(c, s, 0, nb)[0] & F1M_E_TOGGLE) && ((t->tog[0] >> s) & 1), nb);
                    }
                }
            } else if ((e[0] & 3) == F1M_T_CC) {
                int v, mode = e[2];
                if (n >= maxpk) return n;
                if (mode == 1) v = 64 + d;
                else if (mode == 2) {
                    v = t->enc_abs[layer] + d;
                    if (v < 0) v = 0;
                    if (v > 127) v = 127;
                    t->enc_abs[layer] = (uint8_t)v;
                } else v = d & 0x7F;
                o = put(o, (uint8_t)(0xB0 | (e[0] >> 4)), e[1], (uint8_t)v);
                n++;
            }
            t->enc = (uint8_t)(t->enc + d);
        }
    }

    /* Regler: 8 x uint16 LE ab Byte 6, 12 Bit */
    for (s = 0; s < 8; s++) {
        int v = (rep[6 + 2 * s] | (rep[7 + 2 * s] << 8)) & 0x0FFF;
        int q = quant(v);
        int force = (t->ana_force >> s) & 1;
        int edge = (v <= F1M_LOW || v >= F1M_HIGH);   /* Endbereich: ohne Hysterese */
        int dv = v - t->ana_v[s];
        const uint8_t *e = c + F1M_C_ANA + (s * 2 + layer) * 4;
        if (dv < 0) dv = -dv;
        if (!force) {
            if (q == t->ana_q[s]) continue;
            if (dv < F1M_HYST && !edge) continue;
        }
        if ((e[0] & 3) == F1M_T_CC) {
            int lo = e[2] & 0x7F, hi = e[3] & 0x7F;
            if (n >= maxpk) return n;
            o = put(o, (uint8_t)(0xB0 | (e[0] >> 4)), e[1], (uint8_t)(lo + (hi - lo) * q / 127));
            n++;
        }
        t->ana_q[s] = (uint8_t)q;
        t->ana_v[s] = (uint16_t)v;
        t->ana_force = (uint8_t)(t->ana_force & ~(1u << s));
    }
    return n;
}

/* ---------------- MIDI -> LEDs ---------------- */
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

static int set_digit(uint8_t *led, int first, int bits, int level)
{
    int s, c = 0;
    for (s = 0; s < 7; s++) c += set(led, first + seg_off[s], ((bits >> s) & 1) ? level : 0);
    return c;
}

#ifndef F1M_CFG_ADDR
int f1m_rx_parse(const uint8_t *pk, int len, uint8_t *led)
{
    int req = 0;
    return f1m_rx_parse_b(pk, len, led, &req, 0);
}

int f1m_rx_parse_ex(const uint8_t *pk, int len, uint8_t *led, int *req)
{
    return f1m_rx_parse_b(pk, len, led, req, 0);
}
#endif

int f1m_rx_parse_b(const uint8_t *pk, int len, uint8_t *led, int *req, int bank)
{
    const uint8_t *c = CFG;
    int i, changed = 0;
    if (!cfg_ok(c)) return 0;
    for (i = 0; i + 3 < len; i += 4) {
        const uint8_t *p = pk + i;
        int cin = p[0] & 0x0F, st = p[1], ch = st & 0x0F, d1 = p[2] & 0x7F, d2 = p[3] & 0x7F;
        int ty, s, hit = 0;
        if (p[0] >> 4) continue;                          /* nur Kabel 0 */
        if ((st >> 4) != cin) continue;                    /* CIN und Status muessen passen */
        if (cin == 0x9 || cin == 0x8) {
            ty = F1M_T_NOTE;
            if (cin == 0x8) d2 = 0;
        } else if (cin == 0xB) ty = F1M_T_CC;
        else continue;                                     /* SysEx 0x4-0x7, Clock 0xF, ... ignoriert */
        /* Rueckmeldung an die Taste, die genau diese Note/diesen CC sendet (Ebene 0, Pads der aktiven Bank) */
        for (s = 0; s < F1M_SLOTS; s++) {
            const uint8_t *e = bent(c, s, 0, bank);
            if (!((F1M_SLOT_MASK >> s) & 1)) continue;
            if ((e[0] & 3) == ty && (e[0] >> 4) == ch && e[1] == d1) {
                changed += slot_to_led(s, d2, led);
                hit = 1;
            }
        }
        if (hit || ty != F1M_T_CC) continue;
        if (ch == c[F1M_C_DUMP_CH] && d1 == c[F1M_C_DUMP_CC]) {
            *req |= F1M_REQ_DUMP;                         /* Zustand anfordern */
        } else if (ch == c[F1M_C_RAW_CH]) {
            changed += set(led, d1, d2);                  /* Roh-LED-Kanal: Byte n roh (1..80) */
        } else if (ch == c[F1M_C_DISP_CH] && d1 == c[F1M_C_DISP_CC]) {
            if (d2 <= 99) {
                changed += set_digit(led, DIGIT_LEFT, seg_font[d2 / 10], SEG_ON);
                changed += set_digit(led, DIGIT_RIGHT, seg_font[d2 % 10], SEG_ON);
            } else {
                changed += set_digit(led, DIGIT_LEFT, 0, 0);
                changed += set_digit(led, DIGIT_RIGHT, 0, 0);
            }
        }
    }
    return changed;
}

/* Startanimation f1m_anim: anim.c (im Geraet eigener Blob, siehe dort) */

int f1m_rx_idle(uint8_t *led)
{
    const uint8_t *c = CFG;
    int p, c2 = 0;
    for (p = 1; p <= 16; p++) {
        c2 += set(led, 22 + 3 * p, IDLE_PAD_B);
        c2 += set(led, 23 + 3 * p, 0);
        c2 += set(led, 24 + 3 * p, 0);
    }
    if (cfg_ok(c) && (c[F1M_C_FLAGS] & F1M_F_BANKS)) {   /* Pad-Baenke: "b1" */
        c2 += set_digit(led, DIGIT_LEFT, 0x7C, SEG_ON);
        c2 += set_digit(led, DIGIT_RIGHT, seg_font[1], SEG_ON);
    } else {
        c2 += set_digit(led, DIGIT_LEFT, 0x40, IDLE_SEG);     /* "-" = Segment g */
        c2 += set_digit(led, DIGIT_RIGHT, 0x40, IDLE_SEG);
    }
    if (cfg_ok(c))
        for (p = 0; p < F1M_SLOTS; p++)
            if ((F1M_SLOT_MASK >> p) & 1) c2 += local_led(c, led, p, 0, 0);
    return c2;
}
