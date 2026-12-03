# F1 (MK1, FW 0x000B) – Stufe 4: frei belegbare Firmware für Re:Edit

Stand 02.12.2026. **Am Gerät geprüft**: Belegung, SHIFT-Ebene, Umschalter, lokales Licht (mit offenem MIDI-Port), Startanimation. Aktuelle Basis siehe `tools/f1dfu/known_images.json` (Rolle `stufe4`). [B] = belegt (Code/Test),
[V] = Vermutung bzw. noch nicht am Gerät bestätigt.

## 1. Ergebnis

| Datei | Inhalt | SHA-256 |
|---|---|---|
| `work/stage4/f1_stage4_raw.bin` | DFU-Image Stufe 4 mit Standardbelegung (= Verhalten von Stufe 2/3) | `e8739d57a9d171d55f6e28bb5553abf7598208bef18ccd26d3896f39385194c9` |
| `work/stage4/core0_s4.bin` | Kern ab 0x10000 | `56adcb748b8ad20113c2f79e9a2592af70dc3d75f93abb1a9559cee937afa690` |
| `work/stage4/build/blob.elf` | Blob (Haken + Glue + Kern) | wechselt je Bau (enthält Pfade) |

Bau und alle Prüfungen: `python -I tools/f1_patch/stage4/build_all.py` (Ausgabe `work/stage4/build_all.log`).
In `tools/f1dfu/known_images.json` ist das Image als Rolle `stufe4` mit `datei` eingetragen (Re:Edit-Basis).

Neu gegenüber Stufe 2/3:
- Belegung aus einer **Tabelle im Image** statt fester Formel. Jede Taste und jedes Pad sendet Note, CC,
  Programmwechsel oder nichts, mit Kanal, Nummer und Wert an/aus. Knöpfe und Fader senden CC mit Kanal und Bereich
  min/max (auch umgekehrt). Der Encoder sendet CC relativ (Zweierkomplement), relativ 64 oder absolut.
- **Umschalter** je Taste (Zustand im RAM, je Ebene).
- **SHIFT-Ebene**: Mit Flag wird SHIFT zum Umschalter und sendet selbst nichts. Gedrückt gilt Ebene 1.
  Losgelassen wird eine Taste auf der Ebene, auf der sie gedrückt wurde.
- **Lokales LED-Feedback** (Flag): Tasten-LEDs folgen Druck bzw. Umschaltzustand, mit eigenem Aus/An-Wert je Taste
  (Pads: Palette).
- **Host-Rückmeldung über die Tabelle**: Note/CC, die eine Taste auf Ebene 0 sendet, setzt ihre LED. Anzeige-,
  Roh-LED- und Dump-Kanal/CC stehen ebenfalls in der Tabelle (Standard wie Stufe 2/3).
- **Startanimation entfällt** (Platz für den Code, siehe §2).

## 2. Patch-Stellen (gegen Stufe 1, `f1_stage4.py`, jede Stelle per `assert` gegen Original und Stufe 1)

| Adresse | Stufe 1 | Stufe 4 | Zweck |
|---|---|---|---|
| 0x10646 / 0x1056e / 0x10fb4 | wie Stufe 2 | Haken TX / RX / Gate | unverändert gegenüber Stufe 2 |
| **0x1050c** | `09f094d1` bl 0x15038 | `00680090` ldc r0,0; nop | Startanimation aus |
| 0x14374–0x157cb | fn_14374 (LED-Test) + **fn_15038 (Startanimation)** | Blob 4 704 B + 504 B Nullen | Code, Flags, cp-Tabellen |
| **0x1681c–0x16e73** | fn_1681c (Werkstest, Testmodus 1) | Belegungstabelle 432 B + Nullen | Re:Edit schreibt nur hier |

- fn_15038 hat genau einen Aufrufer (0x1050c) [B]. Danach liest der HID-Thread nur r7 (vor dem Aufruf gesetzt) sowie
  r4/r5/r8–r10 und setzt r0/r1 neu (0x10510–0x1055e) [B Listing]. Folge: Nach dem Einschalten fehlt die 0,9-s-Welle,
  sofort erscheint das Leerlauf-Muster.
- fn_1681c hat genau einen Aufrufer (0x10676 im Testmodus 1). Die Moduswahl liefert seit Stufe 1 immer 0 [B]. Weder
  ein Wort im Image noch ein anderer Befehl verweist in den Bereich [B Suchlauf, verify_s4].
- `verify_s4.py` prüft Folgendes:
  - Außerhalb von Blob und Tabelle ändern sich gegenüber Stufe 1 nur 0x1050c/0x1050e, 0x1056e/0x10570, 0x10646/0x10648
    und 0x10fb4.
  - In den Blob verweisen nur die drei Haken und der tote Testaufruf 0x1066e, in die Tabelle nur 0x10676.
  - Die NI-Aufrufe sind dieselben wie in Stufe 2.
  - Der Blob enthält keine Ressourcen- oder Event-Befehle und schreibt nicht cp-/dp-relativ.
  - Das Gate ist unverändert.

## 3. Tabelle (Format 1, 432 Byte, ab 0x1681C)

Gleich beschrieben in `stage4/f1midi.h` und `tools/reedit/f1cfg.py`. `test_reedit.c` vergleicht die C-Standardtabelle
Byte für Byte mit der Python-Standardtabelle [B].

| Offset | Inhalt |
|---|---|
| 0 | `RED1`, Version 1, Flags (Bit 0 SHIFT-Umschalter, Bit 1 lokale LEDs), SHIFT-Slot 16, 0 |
| 8 | Anzeige Kanal/CC, Roh-LED-Kanal, Dump Kanal/CC (Kanäle 0-basiert) |
| 16 | Tasten: 32 Slots × 2 Ebenen × `[Typ \| Umschalter<<2 \| Kanal<<4, Nummer, an, aus]` |
| 272 | LED je Slot `[aus, an]` |
| 336 | Regler 8 × 2 Ebenen × `[Typ \| Kanal<<4, CC, min, max]` (0–3 Knöpfe, 4–7 Fader) |
| 400 | Encoder 2 Ebenen × `[Typ \| Kanal<<4, CC, Modus, 0]` |
| 408 | Name, 24 Byte ASCII |

Slot = (Report-Byte − 1)·8 + (7 − Bit). Ohne gültigen Kopf (`RED1`, Version 1) sendet der Kern nichts und setzt
keine LEDs [B test_reedit k].

## 4. Re:Edit setzt die Tabelle ein (ohne Neubau)

`f1cfg.patch_image(basis, tabelle)` schreibt die Tabelle in die lesbare Fassung und rechnet das Prüfwort (letztes
Kernwort) neu. Weil crc32 linear ist, lässt sich das passende Wort direkt lösen: Die Image-CRC bleibt gleich, genau
wie xflash es beim Bau macht. Gegenprobe in `build_all.py`, Schritt 8: Ein Kern mit Testtabelle, über
`build_f1.sh`/xflash gebaut, ist **byte-identisch** zum eingesetzten Image [B].

Flash-Freigabe (`tools/f1dfu/f1/known.py`, `lookup_reedit`): Ein unbekannter Hash gilt als bekannt, wenn das Image
genau der eingetragenen Stufe-4-Basis (Datei und Hash geprüft) plus seiner eigenen, gültigen Tabelle entspricht.
`tests/test_reedit.py` zeigt [B]:
- Ein einzelnes geändertes Code-Byte oder ein Byte hinter der Tabelle wird abgelehnt.
- Ohne Basisdatei wird nichts angenommen.

## 5. Lokales LED-Feedback

NIs HID-Thread gibt LEDs nur weiter, wenn vom Host ein Report kommt (0x1057e–0x10618 → c_B → LED-Treiber T1). Der
RX-Haken blockiert in XUD_GetBuffer. Für Licht ohne Host schreibt der TX-Haken (Sender-Thread) deshalb:
1. die LED-Bytes in die Report-Kopie 0x1BEC0. Die nächste Host-Aktualisierung übernimmt sie.
2. die PWM-Stufen direkt in das Array von T1 (fn_11d34, `sp[7..86]`). T1 liest es bei jedem PWM-Schritt neu
   (0x11e14 ff.: `ldw r1, r0[k]` je Stufe) [B Listing].

Die Lage des Arrays steht nicht fest (sie hängt am Stack von T1). Der Blob sucht sie deshalb zur Laufzeit im RAM
0x1D410–0x1FFFF (`t1_find`). Er nimmt eine Stelle nur, wenn **alle 80 Wörter** genau dem entsprechen, was NIs
Umsetzung aus dem aktuellen Report berechnet:
- Segmente `0x17F − gamma`, Tasten/Stops `gamma`, jeweils exakt,
- RGB `0x17F − kal` mit ±2 für die Float-Rundung von fn_10190.

Gesucht wird nur vor eigenen Änderungen am Report und höchstens 255-mal. Ohne Fund wird nichts in T1 geschrieben.
Dann bleibt es bei den Report-Bytes, und die LEDs folgen erst mit der nächsten Host-Nachricht.
- gamma = Tabelle cp 0x1AADC; kal = gamma·(cal+255)/510 mit cal = 0x1BE88 (Feature 0xF1). Am Gerät gemessen:
  mit geladener Kalibrierung kal = gamma für alle 48 Kanäle [B 2026-12-02].
- **Ohne Startanimation** kommt NIs erster LED-Aufbau, bevor die Kalibrierung geladen ist. Dann ist der Faktor 0,5
  [B Gerät]. Darum prüft die Suche RGB nur im Bereich [0x17F − gamma, 0x17F − gamma/2] (± 2). Nach dem Fund schreibt
  der Blob die Farben einmal mit Kalibrierung (behebt auch die halbe Helligkeit nach dem Start).
- **Synchronisierung mit T1** [B Gerät 2026-12-02]: T1 prüft je PWM-Schritt erst, welche LEDs noch an sind,
  und wählt dann die nächste Schwelle (Minimum, Wert zweimal gelesen). Ein Schreibzugriff dazwischen, der eine Stufe
  unter den Zähler senkt, macht Delta negativ, und der Timer wartet bis ~43 s (LEDs stehen).
  - `led_push` wartet deshalb auf eine Änderung von sp[3] (Array − 16, Ende der Auswahl bzw. Periodenanfang) und
    schreibt dann nur die geänderten Wörter (< 1 µs).
- (bis `c6b94b00`) Diagnose: Kanal 16 CC 126 → `tools/f1_test/f1_diag_led.py` (gefundene Stelle, Suchläufe, Schreibvorgänge, Treffer einer Vollsuche).
  Am Gerät: gefunden bei 0x1F5A4 im ersten Suchlauf, 80/80 [B].
- [V] Am Gerät zu prüfen:
  - Wird die Stelle nach dem Einschalten gefunden?
  - Reagieren die LEDs sofort?
  - Gibt es kein Flackern, wenn Host und lokale LEDs gleichzeitig schreiben?
  - Zähler: `n_t1_scan`, `n_led_push`, `t1_arr` im Blob-RAM (f1_state_t, ab 0x1C800).
- Rennen [V]: Hat T2 gerade eine Host-Aktualisierung mit älteren Werten in Arbeit, kann eine lokale Änderung bis zur
  nächsten Taste überschrieben werden. Schreibzugriffe sind Wortzugriffe, es gibt keine Kanäle und keine Locks.

## 6. Ressourcen

- Wie in Stufe 2: keine eigenen Threads, Timer, Locks, Kanalenden oder Events [B verify_s4].
- Stackbedarf laut xcc: RX 52 Wörter, TX 77 Wörter (von je 256) [B stage4_report.json].
- Blob-RAM wie in Stufe 2 (0x1C800–0x1D40F). f1_state_t wächst um 3 Wörter und bleibt ≤ 0x200 (Prüfung zur
  Übersetzungszeit).

## 7. Tests (alle in `build_all.py`, ohne Gerät)

| Test | Ergebnis |
|---|---|
| `test_f1midi.c` (Stufe 2/3, unverändert) mit Standardtabelle, gcc -O0/-O2, ASan/UBSan | 88/88 [B] |
| `pruefung/test_pruefung_s2.c` (Stufe 2/3) | 175/175 [B] |
| `test_reedit.c`: CC/Note/PC/aus, Umschalter mit Dump, SHIFT-Ebene inkl. Loslassen auf Druck-Ebene, Encoder-Modi und Grenzen, Regler-Bereich/Umkehr, lokale LEDs, Host-Rückmeldung über die Tabelle, umgestellte Sonderkanäle, Paketgrenze (maxpk 1 = gleiche Folge), ungültige Tabelle | 64 (xsim) bzw. 66 (gcc, mit Tabellenvergleich) [B] |
| xsim: Kern auf XS1 + echte Haken/Gate mit NI-Attrappen | 9 448/9 448, Gegenprobe Einfachlesung schlägt an [B] |
| verify_s4.py | ok [B] |
| Einsetzen == xflash-Bau | identisch [B] |
| `tests/` (f1dfu + test_reedit.py) | 78/78 [B] |

## 8. Offen / NICHT geprüft

1. Stufe 4 am Gerät: Bedienelemente mit Standardbelegung wie Stufe 2/3? DFU-Rückweg? [V]
2. Lokales LED-Feedback: Stelle gefunden, Schreiben kommt an [B]. Offen ist noch die Sichtprüfung beim Drücken.
3. Ohne Startanimation: Enumeration und Leerlauf-Muster wie gewohnt? [V]
4. iPad mit Stufe 4 [V].
5. Mac-Flashen (libusb) gibt es nicht. Auf dem Mac nur Editor, Live-Test und Datei erzeugen.

## 9. Startanimation (Stand 02.12.2026)

- RX-Haken (HID-Thread) an der Stelle von NIs fn_15038: `f1m_anim(led, t)` je Rückgabe 0x51.
  - Diagonale Regenbogen-Welle über die Pads (dreimal), Tasten/Stops im Takt.
  - Laufschrift **„rE.connEct by Adt“** (Re:connect by AdT) über die 7-Segment-Anzeige, 250 ms je Zeichen.
  - Dauer 4,5 s, danach Leerlauf bzw. Aus-Licht der Belegung.
- Uhr: T1-Zeitziel sp[2] (Array − 20). Gezählt wird nur die Zeit zwischen zwei Bildern; Sprünge > 12 ms (T1 holt
  beim Start einen Rückstand auf) zählen nicht [B Gerät].
  - Ohne gefundenes Array: nach 400 Bildern Leerlauf. Höchstens 8000 Bilder.
- Kein eigener Timer, keine neuen Ressourcen. Platz: Tastenverarbeitung gestrafft, LED-Diagnose entfernt; Blob jetzt
  genau voll (0 B frei).
- Am Gerät: Anfragen nach dem Neustart erst nach 6,1 s beantwortet (Port nach 1,1 s), also ~5 s Animation; vom
  Nutzer bestätigt (3-s-Fassung).

## 10. Pad-Bänke und Tabellenformat 2 (Stand 02.12.2026)

- Tabelle 912 B (Version 2). Ab Offset 432 die Bänke 2–4 zu je 160 B: Pads 16 × 2 Ebenen × 4 B, dann LED 16 × 2.
  Flags Bit 2 = Pad-Bänke.
- SHIFT (physisch) + Encoder wechselt die Bank 1–4, nicht solange ein Pad gedrückt ist. Die Anzeige zeigt „b1“–„b4“
  über die Report-Bytes und `led_push` (jetzt Index 0–79). Umschalter merken sich ihren Zustand je Bank (`ptog`).
  Host-Licht gilt den Pads der aktiven Bank. Ohne Flag verhält sich alles wie vorher.
- Startanimation: eigener Blob bei 0x16BB0 (`anim.c`, `anim_tramp.S`, eigener cp), aufgerufen über `f1m_anim`.
  Im Haupt-Blob sind dadurch 156 B frei. Re:Edit/f1cfg ändern nur die Tabelle; der Bereich dahinter bleibt wie in der
  Basis (Whitelist-Vergleich).
