/*
 * f1layout.h - feste Adressen fuer den Stufe-2/3-Blob (Traktor Kontrol F1 MK1, NI-Firmware 0x000B).
 *
 * Wird von f1glue.c, gen_hooks.py (liest die #define-Zeilen) und f1_stage2.py (prueft die Werte) benutzt.
 * Alle NI-Adressen sind im Listing work/core0.lst belegt (siehe STUFE2_3.md, Abschnitt Haken; Entwicklungsnotizen, in der Git-Historie bis Commit bdc4748).
 */
#ifndef F1LAYOUT_H
#define F1LAYOUT_H

/* ---- Code: tote LED-Testfunktion fn_14374 (einziger Aufrufer bl @0x1066e im Testmodus 2) ---- */
#define F1_BLOB_AT        0x14374
#define F1_BLOB_END       0x15038      /* exklusiv; 0x15038 = fn_15038 Startanimation (lebt!) */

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

#define F1_MAGIC          0xF1D1C0DEu
#define F1_ORIG           (-2)         /* Rueckgabe an den Haken: NI-Original mit Original-Argumenten aufrufen */
#define F1_TICKS_1MS      100000u      /* Referenztakt 100 MHz */

#endif
