# Re:Connect F1

Eine eigene Firmware für den **Native Instruments Traktor Kontrol F1 (MK1)** und **Re:Edit**, ein grafischer
MIDI-Editor dafür. Der F1 wird damit ein frei belegbarer, class-compliant USB-MIDI-Controller: Er läuft ohne Treiber
am iPad (Kamera-Adapter), am Mac, unter Linux und Windows, und die Belegung steckt im Gerät selbst.

> **Privates, nicht kommerzielles Hobbyprojekt. Keine Verbindung zu Native Instruments. Keine Gewährleistung:
> Benutzung vollständig auf eigene Gefahr.** Traktor und Kontrol sind Marken von Native Instruments.

## Was die Firmware kann

- Standard-USB-MIDI (Audio-Class-MIDI), keine Treiber nötig
- jedes Bedienelement frei belegbar: Pads und Tasten senden Note, CC oder Programmwechsel (Kanal, Nummer, Werte an/aus),
  Knöpfe und Fader CC mit eigenem Bereich, der Encoder relativ, relativ 64 oder absolut
- SHIFT-Ebene (zweite Belegung für alles), Taster oder Umschalter je Taste
- Licht: Pads in vielen Farben, Tasten in Helligkeitsstufen; per MIDI von der Software oder lokal beim Drücken
- vier Pad-Bänke: SHIFT halten und Encoder drehen, die Anzeige zeigt b1 … b4, jede Bank mit eigenen Noten und Farben
- Startanimation beim Anstecken (Regenbogen-Welle, Laufschrift)

## Inhalt

| Ordner | Inhalt |
|---|---|
| `installer/` | **Re:Connect F1 Installer** (Windows-Assistent + Textmenü): prüft, sichert, schreibt, kontrolliert, stellt wieder her |
| `tools/reedit/` | **Re:Edit**, der Editor (Windows und macOS); Anleitung: [tools/reedit/LIESMICH.md](tools/reedit/LIESMICH.md) |
| `firmware/` | `reedit_stufe4.patch.json`: nur die eigenen, geänderten Bytes gegenüber NIs Firmware 0x000B |
| `tools/f1_patch/` | Quellen der Firmware-Erweiterung (C/Assembler für XMOS XS1) und Patch-Skripte |
| `tools/f1dfu/` | DFU-Werkzeug für den F1 über NIs Treiber `kf1usb` (lesen, schreiben, Rückweg) |
| `tools/f1_build/`, `tools/ni_xmos_tools/`, `tools/z2_patch/tools/` | Bau des Images (xflash), Disassembler, Hilfen |
| `tests/` | Tests (Python, ohne Gerät; ein simulierter F1) |
| `docs/` | [Flash-Anleitung und Rückweg](docs/ANLEITUNG_FLASHEN.md), Technik ([Stufe 2/3](docs/STUFE2_3.md), [Stufe 4 / Re:Edit](docs/STUFE4_REEDIT.md)) |

## Kein NI-Code in diesem Projekt

Die Firmware entsteht erst auf deinem Rechner aus NIs eigenem **Device Updater** (z. B. `DeviceUpdater_170_PC.zip`
oder die Mac-Fassung, kostenlos bei Native Instruments). Das Projekt enthält nur die eigenen Änderungen; beide Wege
unten prüfen NIs Datei und das Ergebnis per SHA-256. Erzeugte Images, Backups und NIs Dateien gehören nicht ins
Repository (siehe `.gitignore`).

## Installieren (Windows)

1. Treiber „Traktor Kontrol F1“ von Native Instruments installieren, Device Updater herunterladen (in „Downloads“ lassen).
2. Installer starten: `installer/dist/ReConnect-F1-Installer.exe` (bauen mit `installer/build_windows.ps1`) oder
   `python installer/reconnect_f1_installer.py`.
3. Dem Assistenten folgen: Sprache → Hinweis → NI-Firmware → Gerät prüfen (mit automatischem Backup) → Installieren.

Zurück zu NIs Firmware: im Installer „Wiederherstellen …“ → „NIs Werks-Firmware aktivieren“. Das Werks-Image im F1
wird von diesem Projekt nie beschrieben. Details und der Weg von Hand: [docs/ANLEITUNG_FLASHEN.md](docs/ANLEITUNG_FLASHEN.md).

Textmenü ohne Fenster: `python installer/reconnect_f1_installer.py --cli` (`check`, `backup`, `install`,
`restore [DATEI|werk]`, `--lang en`).

## Re:Edit (Belegung ändern)

```powershell
python tools/f1_patch/aus_ni_firmware.py "$HOME\Downloads\DeviceUpdater_170_PC.zip"
```

```powershell
python -I tools/reedit/reedit.py
```

Der erste Befehl legt die Basis-Firmware unter `work/` an (einmalig), der zweite öffnet den Editor. Als Programm:
`python tools/reedit/baue_programm.py` → `ReEdit.exe` bzw. `ReEdit.app`. Auf dem Mac lassen sich Belegungen und
Firmware-Dateien erstellen; in den F1 geschrieben wird unter Windows.

## Aus den Quellen bauen

Braucht Windows mit WSL, darin XMOS xTIMEcomposer 14.4.1 (`xcc`, `xobjdump`, `xflash`, `xsim`) und gcc, sowie unter
Windows Python mit `capstone`.

```powershell
python tools/f1_patch/aus_ni_firmware.py <Device-Updater-Datei>
```

```powershell
python -I tools/f1_patch/stage4/build_all.py
```

`build_all.py` baut Blob und Animation, lässt die C-Tests, die Simulation (xsim) und die Gegenprüfung des
Disassemblats laufen und baut das Image mit xflash. Das Ergebnis muss Byte für Byte der Patch-Datei entsprechen
(SHA-256 `e8739d57…`).

Tests ohne Gerät:

```powershell
python -I -m unittest discover -s tests
```

## Hinweise

- Getestet mit einem F1 (MK1) mit NI-Firmware 0x000B unter Windows 11.
- Das lokale Tastenlicht braucht ein Programm, das den MIDI-Eingang des F1 offen hält.
- Kommentare im Code verweisen teils auf interne Entwicklungsnotizen (z. B. `ANALYSE.md`), die nicht veröffentlicht sind.
