# F1 (MK1, FW 0x000B) – Stufe 2 (Bedienelemente → USB-MIDI) und Stufe 3 (USB-MIDI → LEDs)

Stand 22.11.2026, **Umbau „Gate statt eigener Sende-Thread“** (Abschnitt 9 listet alle Änderungen gegenüber dem
vorigen Stand `81f7d4a0…`). Baut auf Stufe 1 auf (`tools/f1_patch/f1_stage1.py`, Layout: If0 AudioControl, If1 DFU,
If2 MIDIStreaming). Es wurde **nichts ans Gerät gesendet und nichts geflasht**. [B] = im Listing/Image/Test beobachtet
(mit Adresse), [V] = Vermutung. Ersetzt die Abschnitte 3/4 von `PATCH_PLAN.md`.

## 1. Ergebnis

| Datei | Inhalt | SHA-256 |
|---|---|---|
| `work/stage2/f1_stage2_raw.bin` | **DFU-Image Stufe 2/3** (xflash, Upgrade 0, Factory 12), 48 640 B, `xflash_image_check`: „Valid Image found on sector boundary @0“, `z2image.py check`: gültig (Seiten-CRC 7cc59a86, Image-CRC 1c972a2d) | `a491d4e79ef34c88c9e00d6416113fa5583f25455d0abb5518dfc009ba14b08e` |
| `work/stage2/core0_s2.bin` | Kern ab 0x10000, 12 118 Wörter, letztes Wort = altes Prüfwort 0x50c0601e (xflash rechnet es neu) | `22059fbd1290d608e93a683adc8bc6994f1611ad9796ecdcad56a54664ad18e6` |
| `work/stage2/tile0_s2.bin` | Kern ohne Prüfwort (Eingabe für `build_f1.sh`) | `0652db914899df8990f8cbe8cd0d7f1a5ad8c3bba8d1f75e8a15faecaa7efd83` |
| `work/stage1/f1_stage1_raw.bin` | **DFU-Image Stufe 1** (neu: Testmodi aus, iInterface 4), gleiche Prüfungen gültig | `010a43d0e84004198a774ea6bb5c55aeb03e9be67ea1cff6565db5e86df6c60b` |
| `work/stage1/core0_s1.bin` / `tile0_s1.bin` | Kern Stufe 1 (300 Byte gegenüber NI geändert) | `db2e06f9…6b4c73` / `7dade101…6c1c12` |
| `work/stage2/build/blob.elf` | Blob-Programm-ELF (Inhalt reproduzierbar; die ELF-Datei selbst enthält Pfade/Zeitstempel) | wechselt je Bau |
| `work/stage1/core0_s1.lst`, `work/stage2/core0_s2.lst` | xdis-Listings der Ergebnisse | |
| `work/stage2/stage2_report.json` | Bericht des Patch-Skripts (Symbole, Größen, Layout, Stackbedarf) | |

Zwei vollständige Läufe von `build_all.py` ergaben byte-gleiche Images (SHA oben) [B].
Image-Größe unverändert (Kopf: Größe 0xbd80) [B] → der DFU-Merker dp[0x612] = 0x1c72c bleibt außerhalb des Images.
Gegenüber dem Original 3 499 Byte geändert (3 199 im Blob-Bereich, 300 außerhalb); gegenüber Stufe 1 außerhalb des Blobs 11 Byte
(drei Stellen, Abschnitt 2) [B].

Quellen: `tools/f1_patch/stage2/` (`f1midi.c/.h` Übersetzungskern, `test_f1midi.c` Host-Test, `f1glue.c` Glue, `f1layout.h` Adressen,
`gen_hooks.py` → `hooks.S`, `build_blob.sh`, `sim/` xsim-Tests, `verify_s2.py`, `build_all.py`), Patch-Skripte
`tools/f1_patch/f1_stage1.py`, `f1_stage2.py`.

Alles neu bauen und prüfen (Windows-Python mit capstone, Rest in WSL; Zwischendateien unter `work/tmp`, nicht `/tmp`):
```
python -I tools/f1_patch/stage2/build_all.py
```

## 2. Patch-Stellen

### 2.1 Stufe 1 (jede Stelle per `assert` gegen das Original)
Unverändert wie in `PRUEFUNG_S1_FIRMWARE.md` §1, dazu **neu**:

| Adresse | Original | Stufe 1 | Zweck |
|---|---|---|---|
| 0x10e68 | `d1a6` mkmsk r0,1 | `0068` ldc r0,0 | fn_10e34: kein Werkstest (Modus 1) |
| 0x10e6e | `0268` ldc r0,2 | `0068` ldc r0,0 | fn_10e34: kein LED-Test (Modus 2) |
| 0x1b12d / 0x1b1ad | (Report-Deskriptor) | `04` | iInterface von If2 (MIDIStreaming) in HS- und FS-Config = String 4 „Traktor Kontrol F1 MIDI“; Config bleibt 127 B |

- fn_10e34 ist der einzige Schreiber von dp[0x3e8] (0x106bc), Leser nur 0x10502 [B] → dp[0x3e8] = 0, der Testmodus-Zweig
  0x10512–0x1053c ist unerreichbar, also auch **0x10538 `bl 0x167a4` mit 0x80-Byte-Stackpuffer** (Überlauf bei HS-Bulk 512,
  PRUEFUNG_S1_FIRMWARE §6.1) und Thread 0x10658 [B]. Das gilt jetzt schon für das Stufe-1-Image.
- `check_cfg` prüft iInterface je Interface (0 / 5 / 4) und Offset 0x3D [B].

### 2.2 Stufe 2 (jede Stelle per `assert` gegen Original **und** Stufe-1-Stand)

| Adresse | Original | Stufe 1 | Stufe 2 | Zweck |
|---|---|---|---|---|
| 0x10646 | `0df09fd1` bl 0x17188 | `00680090` ldc r0,0; nop | `07f09fd2` bl 0x14388 = **f1_tx_hook** | Sender-Thread 0x1062e |
| 0x1056e | `0cf019d1` bl 0x167a4 | `ed07ec07` clre; waiteu | `07f02cd3` bl 0x143ca = **f1_rx_hook** | HID-Thread 0x104d0 |
| 0x10fb4 | `10f05258` ldw r1,dp[0x412] | = Original | `06f039d2` bl 0x1442a = **f1_gate** | Eingabe-Thread fn_10e74 |
| 0x14374–0x15037 | fn_14374 (LED-Test) | = Original | Blob 2 584 B + 684 B Nullen | Code, Flags, Literale, cp-Tabellen |

- Einzige Verweise von außen in 0x14374–0x15037: 0x1056e, 0x10646, 0x10fb4 und der tote Testmodus-Aufruf 0x1066e
  (zeigt jetzt auf das Startwort, unerreichbar) [B, `verify_s2.py`]. Außerhalb des Blobs unterscheiden sich Stufe 1 und 2 nur an
  diesen drei Stellen [B].
- Kodierung `bl` = BLRF lu10: `F000 | u>>10`, `D000 | u & 0x3FF`, u = (Ziel − (pc+4))/2; capstone/xdis bestätigen die Ziele [B].

## 3. Speicherkarte und Ressourcen

### Code (im Image)
| Adresse | Inhalt |
|---|---|
| 0x14374 | `f1_boot_word` (.word 0): Startwort, nach jedem Laden 0, der erste RX-Aufruf setzt 1 |
| 0x14378 / 0x1437c | `f1_gate_flags`: **busy** / **pending** (im Image 0, also nach jedem Laden 0; `f1_stage2.py` prüft das) |
| 0x14380 / 0x14384 | Literale: Stack-Spitzen TX / RX |
| 0x14388 / 0x143ca | `f1_tx_hook` (ohne F1_ORIG-Zweig) / `f1_rx_hook` |
| 0x1442a | `f1_gate` (40 B, nur r1/r11) |
| 0x14452 / 0x1445a | `f1_boot_ptr` / `f1_gate_ptr` |
| 0x14462 … | C: `f1_tx_c`, `f1_rx_c`, f1midi |
| 0x14cc4 (_cp) – 0x14d8c | cp-Bereich des Blobs: Palette, Segmenttabellen, Konstanten |
| 0x14d8c (_dp) | leer: **der Blob hat keine dp-Daten** (Patch-Skript bricht ab, wenn .dp*/.bss Inhalt haben) |
| 0x14d8c–0x15037 | 684 B frei (Nullen) |

Gelinkt mit `xcc -target=XK-1A -nostartfiles -nostdlib -Xmapper --retain -Xmapper --image-base -Xmapper 0x14374`; NI-Routinen als
absolute Symbole (`ni_xud_setbuf=0x17188`, `ni_xud_getbuf=0x1715c`, `ni_orig_rx=0x167a4`, Stackbedarf als `.nstackwords`).

### RAM (uninitialisiert, nicht im Image; `f1layout.h`)
| Bereich | Größe | Inhalt |
|---|---|---|
| 0x1c800–0x1c9ff | 0x200 | `f1_state_t` (Magic 0xF1D1C0DE, need_dump, Zähler, TX-Schatten, Report-Kopie, TX-Puffer 64 B wortausgerichtet) |
| 0x1ca00–0x1cc0f | 0x210 | Empfangspuffer EP 0x01 (528 B ≥ 516: HS 512 + CRC, 0x17a38 schreibt wortweise ohne Grenze [B]) |
| 0x1cc10–0x1d00f | 0x400 | Stack RX-Haken |
| 0x1d010–0x1d40f | 0x400 | Stack TX-Haken |

- Abstand zum DFU-Merker 0x1c72c: 0xd0 B; 0x1c72c wird nie berührt [B Patch-Skript]. Der Worker-Stack (0x1d410–0x1d80f) entfällt.
- Stackbedarf laut xcc (`nstackwords` + 8 Haken-Wörter, inkl. NI-Routinen): RX 49, TX 33 von je 256 Wörtern [B]; Gate 0 (kein Stack).
- Tiefster NI-sp laut `stacktiefe.py` ≈ 0x1ee5c [V, statisch] → Abstand zum Blob-RAM-Ende 0x1d410: 0x1a4c ≈ 6,6 KB.
- Initialisierung: beim ersten RX-Aufruf je Start (Startwort 0 **oder** Magic falsch).

### Ressourcen (XS1-L: 8 Threads, 10 Timer, 4 Locks, 32 Kanalenden)
**Exakt wie im NI-Original** [B]: Der Blob läuft nur in NIs Sender-, HID- und Eingabe-Thread. `verify_s2.py` bricht ab, wenn der
Blob-Code einen der Befehle getr, freer, getst, setsr, clrsr, ecallf/ecallt, freet, init t, start t, msync, mjoin, ssync, tsetr,
setc, setd, setv, eeu, waiteu, in, out, outct, chkct, kentsp, kcall enthält. Ergebnis: keiner [B]. Die Timer-Spitze ist damit
die des Originals (P4 aus PRUEFUNG_S2_SICHERHEIT entfällt: kein zusätzlicher Timer, fn_19a14 0x19a4e/0x19a5a/0x19a98 bekommt
seine Timer wie bei NI).

## 4. Haken und Gate

### 4.1 Haken-Muster (`gen_hooks.py`)
```
stw r4, sp[0]          ; S0[0] = freier Slot des Aufrufers (dort legt 0x17188/0x167a4 sonst lr ab)
ldaw r4, sp[0]         ; r4 = S0 (NI-sp)
sp := eigener Stack; entsp 8   ; lr -> eigene Spitze
r0..r3, r5, r6 sichern; r5/r6 = NI-dp/cp; dp/cp := _dp/_cp des Blobs
bl f1_xx_c             ; C hält r4..r10 nach ABI
dp/cp, r5, r6 zurück
TX:  r11 = lr; sp := S0; r4 := S0[0]; bau r11          (immer, kein Originalaufruf durch den Haken)
RX:  Rückgabe -2 (F1_ORIG)? ja: r0..r3 := Originalargumente; sp := S0; r4 := S0[0]; bl 0x167a4; lr von der
     eigenen Spitze, bau (r0 = Ergebnis des Originals)   nein: wie TX
```
- Auf dem NI-Stack wird nur S0[0] benutzt. Keine Interrupts gesperrt, kein `setsr`/`clrsr` im Blob [B].
- Aufgerufene NI-Routinen: 0x17188 (XUD_SetBuffer, aus `f1_tx_c`), 0x1715c (XUD_GetBuffer, aus `f1_rx_c`), 0x167a4 (Original,
  RX im DFU-Modus) – sonst nichts [B verify_s2]. 0x17b08 ruft der Blob nicht mehr; das macht bei −1 wieder NIs Sender (0x1064e).

### 4.2 Gate `f1_gate` @0x10fb4 (Eingabe-Thread fn_10e74)
Original 0x10fb4–0x10fce: `ldw r1, dp[0x412]; bf r1 → 0x10f62;` sonst Handshake auf Kanal sp[1] (`outct; chkct; out r1; outct; chkct`)
mit dem Sender 0x10634. dp[0x412] ist NIs Merker „Report geändert“ (gesetzt 0x10e1a/0x10e2e/0x11276–0x112e4/0x1134a, gelöscht 0x10f62
mit r4 = 0) [B].
```
f1_gate:  ldap r11, f1_gate_flags
          ldw  r1, r11[0]        ; busy
          bt   r1, busy
          ldw  r1, dp[0x412]     ; NI-dp ist aktiv
          bt   r1, claim
          ldw  r1, r11[1]        ; pending
          bf   r1, ret           ; nichts zu tun, r1 = 0
claim:    stw  r1, r11[0]        ; busy := r1 (≠ 0): Gate belegt den Sender VOR dem Handshake
          ldc  r1, 0
          stw  r1, r11[1]        ; pending := 0
          mkmsk r1, 1            ; r1 = 1 -> NI macht den Handshake
ret:      retsp 0
busy:     ldw  r1, dp[0x412]
          bf   r1, ret           ; keine Änderung: r1 = 0
          stw  r11, r11[1]       ; pending := ≠ 0 (Adresse)
          ldc  r1, 0             ; kein Handshake
          retsp 0
```
Registerprüfung im Listing [B]:
- **lr:** fn_10e74 sichert lr mit `entsp 0x1b` (0x10e74) und kehrt nie zurück (Schleifen 0x10f62 ↔ Handler, `bu` 0x10f9c/0x10fce);
  lr wird schon vorher durch `bl 0x10d64` (0x10fb0) und die `bl` in den Handlern überschrieben → tot.
- **r1:** Ergebnis (Original lädt dort r1). Danach liest der bf-Zweig r1 nicht mehr (0x10f72 lädt r1 neu), der Handshake sendet r1
  (`out` 0x10fc4); der Sender liest den Wert mit `in r0` (0x10638) und überschreibt r0 sofort (0x1063e) → der Wert ist egal, 1 genügt.
- **r11:** Nachfolger 0x10f62–0x10f6a lesen r11 nicht, 0x10f6c (`ldap r11`) überschreibt ihn; im Handshake-Zweig kein Zugriff → tot.
- **r0, r2–r10, sp, dp, cp:** unberührt (r0 an 0x10fb4 ebenfalls tot – 0x10fba bzw. 0x10f68 laden r0 neu –, wird aber nicht benutzt).
- Einsprünge nach 0x10fb4: 0x10fb0 (Kanal-Handler r6), 0x11228/0x11262 (10-ms-Handler 0x10fd0), 0x11382/0x11390 (**1-ms-Handler
  0x11352**, Timer sp[6], Periode cp[0xb0] = 100 000 Takte) [B] → das Gate läuft mindestens einmal je ms, auch ohne Änderung.

### 4.3 TX: `f1_tx_hook` @0x10646 (Sender-Thread 0x1062e)
Eingang wie Original: r0 = EP 0x81 (r7), r1 = 0x1bf14 (r6), r2 = 22, r3 = 0x18, lr = 0x1064a. Der Aufrufer braucht danach r5 (= 0),
r6, r7, r8 [B 0x1064a–0x10656] – erhalten (xsim). Er läuft nur nach einem Handshake, also mit busy ≠ 0 (vom Gate gesetzt).
```
Schleife:
  pending := 0
  DFU (dp[0x418] ≠ 0)            -> Ende, 0        (F2: nie senden)
  vor dem ersten RX-Aufruf        -> Ende, 0
  nicht konfiguriert (dp[0x417]=0)-> need_dump := 1, pending := 1, Ende, 0   (Gate fragt jede ms erneut an)
  need_dump? -> Dump vorbereiten (alle 8 Regler-CC, Note On für gedrückte Tasten)
  senden: { DFU? -> 0; Momentaufnahme; Pakete (≤ 15); 0x17188(ep, txbuf, 4n, 64) } bis nichts mehr geändert ist
  0x17188 < 0 -> need_dump := 1, Ende, -1           (Aufrufer ruft 0x17b08 wie NI 0x1064e)
  pending ≠ 0 (Gate hat während des Sendens eine Änderung gemerkt) -> nochmal, sonst Ende, 0
Ende: busy := 0 (zuletzt), Rückgabe 0 bzw. -1
```
**Momentaufnahme (F4/B1):** Report 0x1bf14 (22 B) lesen, bis zwei aufeinanderfolgende Lesungen gleich sind, höchstens 4 Lesungen
(`F1_SNAP_TRIES`). NI schreibt die Reglerwerte als zwei getrennte Byte-RMW (0x11244/0x11256 → 0x11d10) [B]. Die TX-Schleife kann
wegen pending auch lesen, während der Eingabe-Thread schreibt. Ein Schreibblock (~300 Befehle für 8 Regler) ist kürzer als wenige
Lesedurchläufe [V].

### 4.4 Warum keine Änderung verloren geht und der Eingabe-Thread nie blockiert
Schreiber: busy setzt nur das Gate (vor dem Handshake), löscht nur der TX-Haken (als Letztes). pending setzen Gate, TX und RX und
löschen Gate (beim Belegen) und TX (am Schleifenanfang). Auf dem XS1-L (ein Kern, Wortzugriffe atomar, Befehle der Threads
verschränkt) gilt [V, Argument; Fälle in xsim nachgestellt]:
- **Gate sieht busy = 0:** Der TX-Haken ist fertig oder führt nur noch `return` aus (er schreibt nach busy := 0 nichts mehr). Der
  Sender steht nach wenigen Befehlen wieder in `chkct` 0x10634 → der Handshake blockiert nicht. Die neue Runde liest den Report
  nach der Änderung (Handler schreibt den Report vor dp[0x412]).
- **Gate sieht busy ≠ 0 und setzt pending:** Entweder prüft der TX-Haken pending danach noch (→ neue Runde, liest den Report
  danach), oder er hatte schon geprüft; dann bleibt pending stehen, busy wird gleich 0, und das nächste Gate (≤ 1 ms, Handler
  0x11352) startet den Sender ohne neue Änderung (Zweig `pending`). Hat TX pending := 0 erst nach dem Gate geschrieben, liegt seine
  Momentaufnahme ohnehin nach der Änderung.
- **RX/Init/Dump-Anforderung:** setzen erst need_dump bzw. den Zustand, dann pending → die nächste TX-Runde sieht beides.
- Der Eingabe-Thread wartet im Handshake nur, wenn busy = 0 war, also nie auf einen Sender, der in 0x17188 hängt
  (xsim Schritt 8: 50 Ereignisse während des Sendens, kein Handshake).
- **Ausnahme −1:** gibt 0x17188 −1 zurück, steckt der Sender danach in 0x17b08 (wie NI). Ein Gate in dieser Zeit wartet, bis
  0x17b08 fertig ist. −1 kommt laut XUD nur nach einem Reset-Token; EP1 hat kein Statusbit und bekommt keins (PRUEFUNG_S1 §5.1)
  [B] → praktisch unerreichbar. Der TX-Haken setzt in diesem Fall bewusst kein pending.

### 4.5 RX: `f1_rx_hook` @0x1056e (HID-Thread 0x104d0)
Eingang wie Original: r0 = 0x1bec0, r1 = EP 0x01 (sp[8]), r2 = 0x51. Der Aufrufer braucht danach r4, r6, r7, r8, r10 [B 0x10572–0x10618] –
erhalten (xsim); r0 wird bei 0x10572 überschrieben.
- DFU-Modus: **Originalaufruf 0x167a4 mit Originalargumenten auf dem Originalstack** (xsim: Argumente, sp, NI-dp).
- Erster Aufruf je Start: Zustand initialisieren (need_dump = 1), Startwort 1, pending := 1 (Sender anstoßen), **Leerlauf-Muster** in
  0x1bec0, `buf[0] = 0x80`, sofort zurück.
- Danach: `0x1715c(ep, rxbuf, 528)`. **n < 0 (F3):** sofort mit −1 zurück, ohne 0x17b08 – wie das Original 0x167de–0x16802
  (dort: kein Kopieren, n < 0x40 → `bu 0x167cc` → Rückgabe r7 + n, kein Reset) [B]; die NI-Schleife 0x10572 prüft buf[0] und ruft
  den Haken erneut. Sonst parsen; Kanal 16 CC 127 → need_dump := 1, pending := 1; sobald mindestens ein LED-Byte geändert ist:
  `buf[0] = 0x80`, zurück. Ohne Änderung wird gleich weiter empfangen.

### 4.6 DFU-Modus und Sonderfälle
- DFU-Modus = dp[0x418] ≠ 0 (gesetzt 0x1627e beim Start mit Merker, 0x16790 nach Busreset mit DETACH) [B].
- **TX im DFU-Modus (F2): immer sofort 0, kein Senden** – auch vor der Initialisierung, auch mit pending, und wenn DFU während des
  Sendens gesetzt wird (keine weiteren Transfers) [B xsim 13/14]. Der Originalaufruf 0x17188 im DFU-Modus (P1) entfällt.
- RX im DFU-Modus: Original 0x167a4 (blockiert nur den HID-Thread; im DFU-Deskriptor gibt es keine Endpunkte).
- Testmodi: seit Stufe 1 abgeschaltet (Abschnitt 2.1).

## 5. O5 – kann ein hängender Sender EP0/DFU blockieren? (Ergebnis nach dem Umbau)

- Kanäle des Eingabe-Threads 0x10e74 [B Register, V Paarung]: r6 = Flash-Dienst ↔ EP0 (Hersteller-Requests 0xB3/0x53/0x54, fn_15824),
  sp[4] = Stopp ↔ EP0 r10 (DFU-Eintritt 0x16270 beim Start und **0x16794 nach Busreset**).
- **Original-Gefahr:** XUD_SetBuffer blockiert, bis der Host EP 0x81 liest; dann blockiert der Eingabe-Thread beim nächsten Ereignis
  im Handshake 0x10fba–0x10fcc und bedient weder r6 noch sp[4] → Hersteller-Requests und DFU-Eintritt über DETACH + Busreset hängen.
- **Jetzt:** Das Gate gibt den Handshake nur frei, wenn der Sender nicht sendet (busy = 0). Hängt der TX-Haken in 0x17188 (Host liest
  nicht, oder DFU-Konfiguration ohne EP 0x81), bleibt busy ≠ 0, jedes Ereignis setzt nur pending, und der Eingabe-Thread kehrt sofort
  nach `waiteu` 0x10f86 zurück → **Flash-Dienst (0xB3/0x53/0x54) und DFU-Stopp 0x16794 bleiben erreichbar** [B Gate-Code, xsim 8;
  V: Gesamtverhalten am Gerät]. Ohne eigenen Thread gibt es keinen Direktmodus mehr, in dem die alte Gefahr zurückkäme.
- Rest-Risiko: (1) −1-Fall (4.4), praktisch unerreichbar. (2) Hängt der TX-Haken für immer in 0x17188, bleibt MIDI-IN zum Host bis
  zum Neustart stumm (wie zuvor mit dem Worker) [V].

## 6. MIDI-Belegung

### 6.1 F1 → Host (Kanal 1, Kabel 0)
| Element | Nachricht |
|---|---|
| Pads 1–16 (Byte 1 Bit 7 … Byte 2 Bit 0) | Note 36–51, Note On vel 127 / Note Off (0x80, vel 0) |
| SHIFT, REVERSE, TYPE, SIZE, BROWSE, Encoder-Druck (Byte 3 Bit 7…2) | Note 52, 53, 54, 55, 56, 57 |
| Stop 1–4, SYNC, QUANT, CAPTURE (Byte 4 Bit 7…1) | Note 60–63, 64, 65, 66 |
| Knöpfe 1–4 (Byte 6–13) | CC 20–23 |
| Fader 1–4 (Byte 14–21) | CC 24–27 |
| Encoder (Byte 5, 8-Bit-Zähler) | CC 16 relativ |

- Tasten: Note = 36 + (Byte−1)·8 + (7−Bit); Byte 3 Bit 1/0 und Byte 4 Bit 0 sind fest 0 [B 0x112ec ff.] und werden maskiert.
- Regler: 12 Bit → 7 Bit `v >> 5`; Senden nur bei geändertem 7-Bit-Wert **und** |v − v_gesendet| ≥ 6; Endbereich (v ≤ 10 → 0,
  v ≥ 4080 → 127) ohne Schwelle.
- Encoder: Δ = (int8)(neu − gemeldet), auf ±7 begrenzt, Rest im nächsten Durchlauf; relativ, Zweierkomplement (+1…+7 = 1…7, −1…−7 = 127…121).
- Höchstens 15 Pakete je Transfer (60 B, nie ZLP).
- **Zustand (Dump)** = alle 8 Regler-CC + Note On für gedrückte Tasten; Encoder nur als Referenz. Für **nicht gedrückte Tasten
  sendet der Dump nichts** (kein Note Off, B4) – ein Host, der vor dem Dump eine Note für gedrückt hielt, bekommt kein Note Off.
  Gesendet: beim ersten Konfigurieren, nach jeder erkannten Abmeldung (dp[0x417] = 0 gesehen), nach −1 und **auf Anforderung
  Kanal 16 CC 127** (F5).

### 6.2 Host → F1 (LEDs, Output-Report 0x80, Byte 1..80)
| Nachricht | Wirkung |
|---|---|
| Kanal 1 Note On/Off, gleiche Note wie die Taste | Velocity = Helligkeit 0..127 (Note Off / vel 0 = aus) |
| Note 52/53/54/55/56 | SHIFT 21, REVERSE 20, TYPE 19, SIZE 18, BROWSE 17 |
| Note 64/65/66 | SYNC 24, QUANT 23, CAPTURE 22 |
| Note 60/61/62/63 (Stop 1–4) | beide LEDs: 79+80, 77+78, 75+76, 73+74 |
| Note 36–51 (Pads) | Velocity → **Palette** (unten), Bytes B/R/G = 22+3n / 23+3n / 24+3n |
| Kanal 2 CC n (1..80) | Byte n roh (0..127) |
| Kanal 1 CC 100 | Anzeige: 0..99 zweistellig, 100..127 = leer; Helligkeit 127; Punkte bleiben (Kanal 2 CC 1/9) |
| **Kanal 16 CC 127 (beliebiger Wert)** | **kompletten Zustand erneut senden** (keine LED-Wirkung) |
| alles andere | ignoriert (SysEx CIN 4–7, andere Kabel, CIN ≠ Statusnibble, andere Kanäle, Restbytes) |

**Palette** (Pads): v = 0 aus; sonst Ton = v & 15, Stufe = v >> 4 (0..7), Helligkeit (Stufe+1)/8 der Grundfarbe (R, G, B 0..127):

| Ton | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Farbe | Rot | Rotorange | Orange | Bernstein | Gelb | Limette | Grün | Frühling | Cyan | Himmelblau | Blau | Indigo | Violett | Magenta | Pink | Weiß |
| R,G,B | 127,0,0 | 127,24,0 | 127,56,0 | 127,90,0 | 127,127,0 | 64,127,0 | 0,127,0 | 0,127,48 | 0,127,127 | 0,64,127 | 0,0,127 | 40,0,127 | 80,0,127 | 127,0,127 | 127,0,56 | 127,127,127 |

Velocity = 16·Stufe + Ton; **vel 127 = Weiß voll**. Gamma und Weißabgleich macht weiterhin NIs Code.
**Leerlauf-Muster** (erster RX-Aufruf nach jedem Start): alle Pads Blau 24 (B-Byte), Anzeige „--“ (Segment g, Helligkeit 40), Rest aus.

## 7. Tests (ohne Gerät, alle in `build_all.py`)

| Test | Befehl | Ergebnis |
|---|---|---|
| Host-Test f1midi | `gcc -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all`, -O0 und -O2 | **88/88** je Lauf [B] (neu: 8 Prüfungen Kanal 16 CC 127) |
| Prüfungs-Test `pruefung/test_pruefung_s2.c` (ASan/UBSan) | wie oben | **175/175**, 3 Befunde im *Modell* der Einfachlesung (B1-Modell, unverändert; die Behebung prüft xsim Schritt 15) [B] |
| f1midi auf XS1 (xcc -Os) | `sim/run_sim.sh` → `work/stage2/sim/kern.txt` | **88/88** (xsim) [B] |
| Echte Haken + Gate + Glue + Kern auf XS1 mit NI-Attrappen | `sim/run_sim.sh` → `work/stage2/sim/haken.txt` | **9448/9448** (xsim) [B] |
| Gegenprobe Momentaufnahme | dasselbe mit `-DF1_SNAP_TRIES=1` | **12 zerrissene Werte erkannt** (muss > 0 sein, sonst bricht der Bau ab); mit 4 Lesungen 0 bei 131 Wiederholungen [B] |
| Mutationsprobe Gate (von Hand, nicht in build_all) | `bt r1, busy` bzw. `stw r1, r11[0]` aus hooks.S entfernt | Gate-Tabelle und Schritt 1b schlagen an [B] |
| Patch-Skripte | `f1_stage1.py` (asserts inkl. iInterface), `f1_stage2.py` (Original- + Stufe-1-Bytes, Testmodi aus Stufe 1, Blobgröße, keine dp/bss, Flags = 0, keine Worker-/Lock-/Timer-Symbole, Layout, Stackbedarf) | ok, Blob 2 584 B [B] |
| Images | `build_f1.sh`, `xflash_image_check`, `z2image.py check` (Stufe 1 und 2) | gültig [B] |
| Listing | `xdis.py` + `verify_s2.py` (Diff, Verweise, NI-Aufrufe, **keine Ressourcenbefehle**, Gate-Befehlsfolge nur r1/r11) | ok [B] |

Ablauf des Haken-Tests (`sim_hooks.c`, `hook_test.S`; Haken/Gate wie NI aufgerufen mit fremdem dp/cp bzw. NI-dp 0x1aee4 und
Testwerten in r0–r10; geprüft werden r4–r10, dp, cp, sp, beim Gate zusätzlich r0, r2, r3):
1. Gate-Wahrheitstabelle (busy, pending, dp[0x412]) mit 10 Fällen; dp[0x412], Nachbarwort und Report-Ende bleiben unberührt; 1b: Änderung
   während busy geht nicht verloren (nächstes Gate ohne Änderung startet den Sender).
2. TX vor Init (Altlast-Magic im RAM) → 0, nichts gesendet. 3. Erster RX → Init, Leerlauf-Muster, pending.
4. Unkonfiguriert → nichts, pending bleibt (Abfrage je ms). 5. Konfiguriert → Dump 8 CC, danach Ruhe (kein Handshake).
6. Pad + Encoder. 7. **Änderung während des Sendens** (Gate aus der Attrappe heraus): kein Handshake, pending, TX sendet im selben
   Aufruf nach. 8. **Sender hängt**: 50 Ereignisse, keins führt zum Handshake. 9. −1 → Rückgabe −1, Dump mit der nächsten Sendung.
10. Konfiguration weg/da → Dump. 11. RX n < 0 → −1 ohne Reset, LED-Report unberührt. 12. RX: Kabel 1 ignoriert, Kanal 16 CC 127 →
   Dump-Anforderung, LED-Änderung → Rückkehr; nächstes Ereignis → Dump. 13. DFU während des Sendens → kein weiterer Transfer.
14. DFU → TX sofort 0 (auch mit pending), RX → Original 0x167a4 mit Originalargumenten, Original-sp, NI-dp; danach wieder normal.
15. Momentaufnahme gegen einen **nebenläufigen Test-Thread** (nur im Test, nicht im Blob), der Regler 0 mit getrennten Lo/Hi-Schreibzugriffen
    zwischen 0x0FF und 0x100 pendeln lässt: kein zerrissener CC.

## 8. Offene Punkte / NICHT geprüft

1. **Nichts am Gerät:** Enumeration, MIDI am PC/iPad, LED-Wirkung, Stabilität, Strom – alles ungetestet. Reihenfolge beim ersten
   Flashen wie PATCH_PLAN §1: zuerst DFU-Eintritt (0xF2 über nidfu.py, MI_01) und Rücklesen prüfen.
2. Die echten NI-Routinen (XUD_SetBuffer/GetBuffer, Handshake, Eingabe-Thread) liefen in keinem Test – nur Attrappen. Die
   Nebenläufigkeit Gate ↔ TX ist in xsim nur **deterministisch nachgestellt** (Gate aus der Sende-Attrappe heraus aufgerufen), nicht
   mit echten parallelen NI-Threads [V für das Zusammenspiel am Gerät].
3. Das Argument „keine Änderung geht verloren / Eingabe-Thread blockiert nie“ (4.4) ist eine Fallunterscheidung, kein formaler Beweis [V].
4. Latenz: Der Sender startet frühestens nach dem Handler des Ereignisses; nachgeholte Änderungen (pending nach dem Ende einer Runde)
   kommen spätestens mit dem nächsten 1-ms-Handler [V aus Listing-Perioden, nicht gemessen].
5. Unkonfiguriert (z. B. Ladegerät ohne Host) laufen Gate → Handshake → TX-Haken einmal je ms ohne Senden [B Code, V Last unkritisch].
6. −1 aus 0x17188 und der Weg 0x17b08 sind unerreichbar angenommen (EP1 ohne Statusbit) [B XUD-Tabelle, V Laufzeit].
7. Bitbedeutungen der Tasten/LED-Bytes aus Community-Quellen [Q] (HID_PROTOKOLL); Encoder-Drehsinn/Rastung (O11) offen.
8. RAM-Lage 0x1c800–0x1d410: „frei“ nur statisch [V, O4]; dass das SRAM den Chip-Reset überlebt, ist Vermutung (deshalb Startwort und
   Gate-Flags im Image).
9. Windows/iOS: ob der MIDI-Treiber EP 0x81 ohne geöffneten Port abfragt (O7) – für EP0/DFU jetzt unkritisch.
10. bMaxPower 480 mA unverändert (O10); FS-Pfad (USB-1.1-Hub) ungetestet. B3 (Encoder-Überlauf bei langem Blockieren) unverändert.

## 9. Änderungen des Umbaus 2026-11-22 (alt → neu)

| Stelle | alt (Stand 81f7d4a0…) | neu |
|---|---|---|
| Stufe 1, 0x10e68 | `d1a6` (erst in Stufe 2 gepatcht) | `0068` schon in Stufe 1 (F6) |
| Stufe 1, 0x10e6e | `0268` (erst in Stufe 2 gepatcht) | `0068` schon in Stufe 1 (F6) |
| Stufe 1, 0x1b12d / 0x1b1ad (iInterface If2) | `00` | `04` (F7) |
| 0x10fb4 | `10f05258` ldw r1,dp[0x412] (unverändert) | `06f039d2` bl f1_gate (F1) |
| 0x10646 | bl 0x14384 (alter TX-Haken, kehrt sofort zurück) | `07f09fd2` bl 0x14388 (TX-Haken sendet selbst, F1/F2) |
| 0x1056e | bl 0x143e4 | `07f02cd3` bl 0x143ca |
| Blob | 2 880 B: Worker-Thread (`getr 4`), Timer (`getr 1`), Lock (`getr 5`), `hw_spawn`/`hw_lock_*`/`hw_timer_*`/`hw_res_free`, Direktmodus, `hook_owns`/`ep_busy` | 2 584 B: kein Thread/Timer/Lock; Gate + busy/pending-Flags im Image |
| TX im DFU-Modus | Originalaufruf 0x17188 (P1) | sofort 0 (F2) |
| RX bei n < 0 | `0x17b08(ep, 0)` und weiter (P3) | sofort −1 wie 0x167a4 (F3) |
| Momentaufnahme | einmal byteweise (B1) | bis zwei gleiche Lesungen, max. 4 (F4) |
| Dump-Anforderung | keine (B2) | Kanal 16 CC 127 (F5) |
| RAM | bis 0x1d810 (Worker-Stack) | bis 0x1d410 |
| `build_f1.sh` | `mktemp -d` unter /tmp | Temp unter `work/tmp` (auch TMPDIR für build_blob.sh, run_sim.sh, build_all.py) |
