/*
 * f1midi - Uebersetzungskern Traktor Kontrol F1 (MK1) <-> USB-MIDI 1.0 (Kabel 0).
 *
 * Reines C99 ohne Hardware, ohne Bibliothek, ohne statische Variablen (der Blob hat kein dp):
 * aller Zustand liegt in den Strukturen, die der Aufrufer bereitstellt.
 * Host-Test: gcc -std=c99 -Wall -Wextra -Werror f1midi.c test_f1midi.c
 *
 * Bedienelemente -> MIDI (Kanal 1):
 *   Tasten (Report-Byte 1..4, Bit 7 zuerst): Note 36 + (Byte-1)*8 + (7-Bit), Note On 127 / Note Off 0
 *     36-51 Pads 1-16, 52 SHIFT, 53 REVERSE, 54 TYPE, 55 SIZE, 56 BROWSE, 57 Encoder-Druck,
 *     60-63 Stop 1-4, 64 SYNC, 65 QUANT, 66 CAPTURE (58/59/67 = feste Null-Bits der Firmware)
 *   Knoepfe 1-4 -> CC 20-23, Fader 1-4 -> CC 24-27 (12 Bit -> 7 Bit, Hysterese, Endwerte erzwungen)
 *   Encoder -> CC 16 relativ, Zweierkomplement: +1..+7 = 1..7, -1..-7 = 127..121
 * MIDI -> LEDs (Output-Report 0x80, Byte 1..80, Werte 0..127):
 *   Kanal 1 Note = Tastennote, Velocity = Helligkeit (Stop: beide LEDs); Pads: Velocity -> Palette
 *   Kanal 2 CC n (1..80) = Byte n roh;  Kanal 1 CC 100 = Zahl 0..99 auf der 7-Segment-Anzeige
 * Steuerung: Kanal 16 CC 127 (beliebiger Wert) = kompletten Zustand erneut senden (F1M_REQ_DUMP)
 */
#ifndef F1MIDI_H
#define F1MIDI_H

#include <stdint.h>

#define F1M_REPORT_LEN   22
#define F1M_LED_LEN      81          /* Byte 0 = Report-ID 0x80, 1..80 LEDs */
#define F1M_MAX_PKTS     15          /* je USB-Transfer (60 Byte < 64, nie ZLP) */

#define F1M_NOTE_BASE    36
#define F1M_CC_ENC       16
#define F1M_CC_ANALOG    20          /* 20..23 Knoepfe, 24..27 Fader */
#define F1M_CC_DISPLAY   100
#define F1M_ENC_MAX      7
#define F1M_HYST         6           /* von 4096 */
#define F1M_LOW          10          /* v <= 10   -> 0   */
#define F1M_HIGH         4080        /* v >= 4080 -> 127 */
#define F1M_CH_CTRL      15          /* Kanal 16 (0-basiert 15): Steuerkanal */
#define F1M_CC_DUMP      127         /* Kanal 16 CC 127: Zustand anfordern */
#define F1M_REQ_DUMP     1           /* Bit in *req von f1m_rx_parse_ex */

typedef struct {
    uint8_t  btn[4];        /* zuletzt gemeldete Tastenbits, Report-Byte 1..4 (maskiert) */
    uint8_t  enc;           /* zuletzt gemeldeter Encoder-Zaehler */
    uint8_t  enc_valid;
    uint8_t  ana_force;     /* Bit i: Regler i ohne Hysterese senden (Initialzustand) */
    uint8_t  pad_;
    uint8_t  ana_q[8];      /* zuletzt gesendeter 7-Bit-Wert */
    uint16_t ana_v[8];      /* 12-Bit-Wert beim letzten Senden */
} f1m_tx_t;

/* Zustand zuruecksetzen; der naechste collect-Aufruf meldet den vollen Zustand
   (alle 8 Regler, Note On fuer gedrueckte Tasten, Encoder nur als Referenz). */
void f1m_tx_init(f1m_tx_t *t);
void f1m_tx_dump(f1m_tx_t *t);

/* Vergleicht den Report (22 Byte, Byte 0 = 0x01) mit dem gemeldeten Stand und schreibt hoechstens
   maxpk USB-MIDI-Pakete (je 4 Byte) nach out. Der gemeldete Stand wird nur fuer geschriebene
   Pakete nachgefuehrt; was nicht mehr passt, kommt beim naechsten Aufruf. Rueckgabe: Pakete. */
int f1m_tx_collect(f1m_tx_t *t, const uint8_t *rep, uint8_t *out, int maxpk);

/* USB-MIDI-Pakete (len Byte, nur volle 4er) in den LED-Report led[0..80] eintragen.
   led[0] wird nicht angefasst. Rueckgabe: Anzahl geaenderter LED-Bytes. */
int f1m_rx_parse(const uint8_t *pk, int len, uint8_t *led);
/* wie f1m_rx_parse; zusaetzlich *req |= F1M_REQ_DUMP bei Kanal 16 CC 127 (req darf nicht NULL sein) */
int f1m_rx_parse_ex(const uint8_t *pk, int len, uint8_t *led, int *req);

/* Leerlauf-Muster (Pads schwach blau, Anzeige "--"); Rueckgabe: geaenderte Bytes. */
int f1m_rx_idle(uint8_t *led);

/* Farbpalette: Velocity v -> B/R/G (0..127). v = 0 aus, sonst Ton = v & 15, Stufe = v >> 4 (0..7),
   Helligkeit (Stufe+1)/8. Velocity 127 = Weiss voll. */
void f1m_pad_color(int v, uint8_t *b, uint8_t *r, uint8_t *g);

#endif
