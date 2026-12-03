/*
 * f1midi - Uebersetzungskern Traktor Kontrol F1 (MK1) <-> USB-MIDI 1.0 (Kabel 0), Stufe 4 (Re:Edit).
 *
 * Reines C99 ohne Hardware, ohne Bibliothek. Im Blob (F1M_CFG_ADDR definiert) ohne veraenderliche Statics:
 * aller Zustand liegt in den Strukturen des Aufrufers, die Belegung liest der Kern aus der Belegungstabelle
 * an F1M_CFG_ADDR (im Image, von Re:Edit beschrieben). Ohne F1M_CFG_ADDR (Host-/Simulationstest) gilt eine
 * eigene Tabelle (Standard = Belegung von Stufe 2/3, umschaltbar mit f1m_cfg_use).
 * Host-Test: gcc -std=c99 -Wall -Wextra -Werror f1midi.c test_f1midi.c
 *
 * Belegungstabelle (F1M_CFG_SIZE Byte, Format 1; dieselbe Beschreibung steht in tools/reedit/f1cfg.py):
 *   0   'R','E','D','1'
 *   4   Version (1), Flags (Bit 0 SHIFT ist Umschalter, Bit 1 lokales LED-Feedback), SHIFT-Slot (16), 0
 *   8   Anzeige Kanal, Anzeige CC, Roh-LED-Kanal, Dump Kanal, Dump CC, 0, 0, 0       (Kanaele 0..15)
 *   16  Tasten: 32 Slots x 2 Ebenen x 4 Byte  [Typ|Taster/Umschalter|Kanal, Nummer, Wert an, Wert aus]
 *   272 LED je Slot: [Wert aus, Wert an]  (Pads: Palettenwert, sonst Helligkeit 0..127)
 *   336 Regler: 8 x 2 Ebenen x 4 Byte      [Typ|Kanal, CC, min, max]   (Regler 0..3 Knoepfe, 4..7 Fader)
 *   400 Encoder: 2 Ebenen x 4 Byte          [Typ|Kanal, CC, Modus, 0]
 *   408 Name (24 Byte ASCII, nur fuer Re:Edit)
 *   Byte 0 eines Eintrags: Bit 0..1 Typ (0 aus, 1 Note, 2 CC, 3 Programmwechsel), Bit 2 Umschalter, Bit 4..7 Kanal.
 *   Slot = (Report-Byte - 1) * 8 + (7 - Bit): 0..15 Pads, 16 SHIFT, 17 REVERSE, 18 TYPE, 19 SIZE, 20 BROWSE,
 *   21 Encoder-Druck, 24..27 Stop 1..4, 28 SYNC, 29 QUANT, 30 CAPTURE (22, 23, 31 = feste Null-Bits).
 *   Encoder-Modus: 0 relativ Zweierkomplement (+1..+7 = 1..7, -1..-7 = 127..121), 1 relativ 64 +/- d, 2 absolut 0..127.
 *
 * MIDI -> LEDs (Output-Report 0x80, Byte 1..80, Werte 0..127):
 *   Note/CC, die eine Taste (Ebene 0) sendet -> LED dieser Taste (Pads: Velocity -> Palette, Stop: beide LEDs)
 *   sonst: Roh-LED-Kanal CC n (1..80) = Byte n roh;  Anzeige-Kanal/CC = Zahl 0..99 auf der 7-Segment-Anzeige
 *   Dump-Kanal/CC (beliebiger Wert) = kompletten Zustand erneut senden (F1M_REQ_DUMP)
 */
#ifndef F1MIDI_H
#define F1MIDI_H

#include <stdint.h>

#define F1M_REPORT_LEN   22
#define F1M_LED_LEN      81          /* Byte 0 = Report-ID 0x80, 1..80 LEDs */
#define F1M_MAX_PKTS     15          /* je USB-Transfer (60 Byte < 64, nie ZLP) */

#define F1M_NOTE_BASE    36
#define F1M_ENC_MAX      7
#define F1M_HYST         6           /* von 4096 */
#define F1M_LOW          10          /* v <= 10   -> 0   */
#define F1M_HIGH         4080        /* v >= 4080 -> 127 */
#define F1M_REQ_DUMP     1           /* Bit in *req von f1m_rx_parse_ex */

/* ---- Belegungstabelle ---- */
#define F1M_CFG_SIZE     912
#define F1M_CFG_MAGIC    0x31444552u /* "RED1" little-endian */
#define F1M_CFG_VERSION  2           /* 2: mit Pad-Baenken 2..4 ab F1M_C_BANK */
#define F1M_C_FLAGS      5
#define F1M_C_SHIFTSLOT  6
#define F1M_C_DISP_CH    8
#define F1M_C_DISP_CC    9
#define F1M_C_RAW_CH     10
#define F1M_C_DUMP_CH    11
#define F1M_C_DUMP_CC    12
#define F1M_C_BTN        16          /* + (slot * 2 + ebene) * 4 */
#define F1M_C_LED        272         /* + slot * 2 */
#define F1M_C_ANA        336         /* + (regler * 2 + ebene) * 4 */
#define F1M_C_ENC        400         /* + ebene * 4 */
#define F1M_C_NAME       408
#define F1M_C_BANK       432         /* Bank b (1..3): + (b-1) * F1M_BANK_SIZE: Pads 16 x 2 Ebenen x 4 B, dann LED 16 x 2 */
#define F1M_BANK_SIZE    160
#define F1M_F_SHIFT      1           /* SHIFT schaltet Ebene 1 statt selbst zu senden */
#define F1M_F_LOCAL_LED  2           /* Tasten-LEDs folgen Tastendruck/Umschaltzustand */
#define F1M_F_BANKS      4           /* Pad-Baenke 1..4: SHIFT + Encoder waehlt, Anzeige "b1".."b4" */
#define F1M_T_OFF        0
#define F1M_T_NOTE       1
#define F1M_T_CC         2
#define F1M_T_PC         3
#define F1M_E_TOGGLE     4
#define F1M_SLOTS        32
#define F1M_SLOT_MASK    0x7F3FFFFFu /* gueltige Slots (ohne 22, 23, 31) */

typedef struct {
    uint8_t  btn[4];        /* zuletzt gemeldete Tastenbits, Report-Byte 1..4 (maskiert) */
    uint8_t  enc;           /* zuletzt gemeldeter Encoder-Zaehler */
    uint8_t  enc_valid;
    uint8_t  ana_force;     /* Bit i: Regler i ohne Hysterese senden (Initialzustand) */
    uint8_t  pad_;
    uint8_t  ana_q[8];      /* zuletzt gesendeter 7-Bit-Wert */
    uint16_t ana_v[8];      /* 12-Bit-Wert beim letzten Senden */
    uint32_t lay;           /* Bit s: Taste s wurde auf Ebene 1 gedrueckt (Loslassen auf derselben Ebene) */
    uint32_t tog[2];        /* Umschaltzustand je Ebene */
    uint32_t dumpm;         /* Slots, deren Zustand der naechste collect meldet */
    uint8_t  enc_abs[2];    /* Encoder-Modus 2: aktueller Wert je Ebene */
    uint8_t  bank;          /* aktive Pad-Bank 0..3 */
    uint8_t  pad2_;
    uint16_t ptog[4][2];    /* Umschaltzustand der Pads je Bank und Ebene (aktive Bank steht in tog) */
} f1m_tx_t;

/* Zustand zuruecksetzen; der naechste collect-Aufruf meldet den vollen Zustand
   (alle 8 Regler, Note On fuer gedrueckte Tasten, Umschalter mit ihrem Zustand, Encoder nur als Referenz). */
void f1m_tx_init(f1m_tx_t *t);
void f1m_tx_dump(f1m_tx_t *t);

/* Vergleicht den Report (22 Byte, Byte 0 = 0x01) mit dem gemeldeten Stand und schreibt hoechstens
   maxpk USB-MIDI-Pakete (je 4 Byte) nach out. Der gemeldete Stand wird nur fuer geschriebene
   Pakete nachgefuehrt; was nicht mehr passt, kommt beim naechsten Aufruf. Rueckgabe: Pakete. */
int f1m_tx_collect(f1m_tx_t *t, const uint8_t *rep, uint8_t *out, int maxpk);
/* wie f1m_tx_collect; mit led != 0 und Flag F1M_F_LOCAL_LED werden Tasten-LEDs dort nachgefuehrt,
   *nled = Anzahl geaenderter LED-Bytes (nled darf nicht NULL sein) */
int f1m_tx_collect_led(f1m_tx_t *t, const uint8_t *rep, uint8_t *out, int maxpk, uint8_t *led, int *nled);

/* USB-MIDI-Pakete (len Byte, nur volle 4er) in den LED-Report led[0..80] eintragen.
   led[0] wird nicht angefasst. Rueckgabe: Anzahl geaenderter LED-Bytes. bank = aktive Pad-Bank (Rueckmeldung). */
int f1m_rx_parse_b(const uint8_t *pk, int len, uint8_t *led, int *req, int bank);
int f1m_rx_parse(const uint8_t *pk, int len, uint8_t *led);
/* wie f1m_rx_parse; zusaetzlich *req |= F1M_REQ_DUMP bei Dump-Kanal/CC (req darf nicht NULL sein) */
int f1m_rx_parse_ex(const uint8_t *pk, int len, uint8_t *led, int *req);

/* Leerlauf-Muster (Pads schwach blau, Anzeige "--"); mit lokalem LED-Feedback danach alle Tasten-LEDs
   auf ihren Aus-Wert. Rueckgabe: geaenderte Bytes. */
int f1m_rx_idle(uint8_t *led);

/* Farbpalette: Velocity v -> B/R/G (0..127). v = 0 aus, sonst Ton = v & 15, Stufe = v >> 4 (0..7),
   Helligkeit (Stufe+1)/8. Velocity 127 = Weiss voll. */
void f1m_pad_color(int v, uint8_t *b, uint8_t *r, uint8_t *g);

/* Startanimation (4,5 s): Bild zum Zeitpunkt t (ms) in led[1..80] schreiben (alles andere 0).
   Diagonale Regenbogen-Welle ueber die Pads (dreimal), Tasten/Stops im Takt, Laufschrift "rE.connEct by Adt"
   (Re:connect by AdT) ueber die 7-Segment-Anzeige, 250 ms je Zeichen. Bei F1M_ANIM_MS ist alles dunkel. */
#define F1M_ANIM_MS      4500
#define F1M_ANIM_CHAR_MS 250
void f1m_anim(uint8_t *led, unsigned t);

/* Flags der aktiven Tabelle (0, wenn die Tabelle ungueltig ist) */
int f1m_cfg_flags(void);

#ifndef F1M_CFG_ADDR
/* nur Host/Simulation: Standardtabelle (= Stufe 2/3) erzeugen bzw. eine eigene Tabelle benutzen (0 = Standard) */
void f1m_cfg_default(uint8_t *cfg);
void f1m_cfg_use(const uint8_t *cfg);
#endif

#endif
