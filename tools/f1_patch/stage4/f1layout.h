/*
 * f1layout.h - feste Adressen fuer den Stufe-4-Blob (Re:Edit; Stufe 2/3 + Belegungstabelle) (Traktor Kontrol F1 MK1, NI-Firmware 0x000B).
 *
 * Wird von f1glue.c, gen_hooks.py (liest die #define-Zeilen) und f1_stage2.py (prueft die Werte) benutzt.
 * Alle NI-Adressen sind im Listing work/core0.lst belegt (siehe STUFE2_3.md, Abschnitt Haken; Entwicklungsnotizen, in der Git-Historie bis Commit bdc4748).
 */
#ifndef F1LAYOUT_H
#define F1LAYOUT_H

/* ---- Code: tote LED-Testfunktion fn_14374 (einziger Aufrufer bl @0x1066e im Testmodus 2) + Startanimation ---- */
#define F1_BLOB_AT        0x14374
#define F1_BLOB_END       0x157CC      /* exklusiv; Stufe 4: inkl. Startanimation fn_15038 (Aufruf 0x1050c entfernt),
                                          0x157cc = fn_157cc (Flash-Dienst, lebt) */

/* ---- NI-Daten (dp = 0x1aee4) ---- */
#define NI_REPORT_ADDR    0x1BF14      /* dp[0x40c] Input-Report 0x01, 22 Byte (Eingabe-Thread schreibt) */
#define NI_CFG_ADDR       0x1BF40      /* dp[0x417] aktuelle Konfiguration (0 nach Busreset, SET_CONFIGURATION) */
#define NI_DFU_ADDR       0x1BF44      /* dp[0x418] != 0: DFU-Modus (0x1627e / 0x16790) */
#define NI_LEDREP_ADDR    0x1BEC0      /* dp[0x3f7] Kopie Output-Report 0x80, 81 Byte */

/* ---- Blob-RAM: uninitialisiert, nicht im Image, hinter bss-Ende 0x1c72c und DFU-Merker 0x1c72c ---- */
#define F1_RAM_START      0x1C800
#define F1_STATE_ADDR     0x1C800      /* f1_state_t, <= 0x200 Byte */
#define F1_STATE_SIZE     0x200
#define F1_RXBUF_ADDR     0x1CA00      /* Empfangspuffer EP 0x01, wortausgerichtet */
#define F1_RXBUF_SIZE     0x210        /* 528 >= 516 (HS 512 + CRC, siehe 0x17a38) */
#define F1_STACK_SIZE     0x400        /* je Haken, >= 0x300 verlangt */
#define F1_STACK_RX_BASE  0x1CC10      /* RX-Haken (HID-Thread 0x104d0) */
#define F1_STACK_TX_BASE  0x1D010      /* TX-Haken (Sender-Thread 0x1062e) */
#define F1_RAM_END        0x1D410      /* exklusiv; Budget bis 0x1E000 */
/* oberstes Stackwort = Basis + Groesse - 4 (entsp legt lr dort ab) */
#define F1_STACK_RX_TOP   (F1_STACK_RX_BASE + F1_STACK_SIZE - 4)
#define F1_STACK_TX_TOP   (F1_STACK_TX_BASE + F1_STACK_SIZE - 4)

/* ---- Gate im Eingabe-Thread (0x10fb4 ldw r1,dp[0x412] -> bl f1_gate) ----
   NI_SEND_FLAG_DP: Index des NI-Merkers "Report geaendert, Sender anstossen" (dp[0x412] = 0x1bf2c).
   f1_gate_flags (im Image, also nach jedem Laden 0): [0] busy (TX-Haken sendet), [1] pending (nachsenden). */
#define NI_SEND_FLAG_DP   0x412
#define NI_SEND_FLAG_ADDR 0x1BF2C
#define F1_SNAP_TRIES_DEFAULT 4        /* Report-Momentaufnahme: hoechstens 4 Lesungen bis zwei gleich sind */


/* ---- Stufe 4: Belegungstabelle (Re:Edit) in der toten Werkstest-Funktion fn_1681c ----
   einziger Aufrufer bl @0x10676 im Testmodus 1, seit Stufe 1 unerreichbar (Moduswahl liefert immer 0) */
#define F1_CFG_ADDR       0x1681C
#define F1_CFG_REGION_END 0x16E74      /* exklusiv; 0x16e74 = fn_16e74 (lebt) */
#define F1_ANIM_ADDR      0x16BB0      /* Animations-Blob (anim.c + anim_tramp.S) hinter der Tabelle, bis F1_CFG_REGION_END */

/* ---- NI-Konstanten fuer lokales LED-Feedback (nur lesen; LANDKARTE_LED.md) ---- */
#define NI_GAMMA_ADDR     0x1AADC      /* cp[0]: gamma[128], Woerter 0..383 */
#define NI_RGBMAP_ADDR    0x1ACDC      /* 48 B: Report-Byte 25+j -> LED-Index */
#define NI_SEGMAP_ADDR    0x1AD0C      /* 16 B: LED 0..15 <- Report-Byte */
#define NI_RGBCAL_ADDR    0x1BE88      /* 48 B: RGB-Kalibrierung live (Feature 0xF1) */
#define NI_PWM_MAX        0x17F
/* PWM-Stufen des LED-Treibers T1 (fn_11d34, sp[7..86]) liegen auf dessen Stack; die Lage wird zur Laufzeit
   gesucht (alle 80 Woerter muessen zum aktuellen Report 0x1BEC0 passen) und erst dann beschrieben. */
#define F1_T1_SCAN_LO     0x1D410      /* hinter dem Blob-RAM */
#define F1_T1_SCAN_HI     0x20000      /* RAM-Ende */
#define F1_T1_RGB_TOL     2            /* Rundung der NI-Float-Kalibrierung */
#define F1_T1_SYNC_MAX    4000000u     /* Warteschleifen auf einen T1-Schritt (> 1 PWM-Periode 8 ms) */
#define F1_T1_MAX_SCANS   255
#define F1_ANIM_STEP_MAX  (12u * F1_TICKS_1MS)   /* Animation: groesserer Sprung der T1-Zeit je Bild = Aufholen, zaehlt nicht */
#define F1_ANIM_MAX_FRAMES 8000        /* Animation endet spaetestens nach so vielen Bildern */
#define F1_ANIM_TRIES     400          /* Animations-Bilder ohne gefundene T1-Uhr, dann direkt Leerlauf */          /* danach keine Suche mehr (nur Report-Bytes) */

#define F1_MAGIC          0xF1D1C0DEu
#define F1_ORIG           (-2)         /* Rueckgabe an den Haken: NI-Original mit Original-Argumenten aufrufen */
#define F1_TICKS_1MS      100000u      /* Referenztakt 100 MHz */

#endif
