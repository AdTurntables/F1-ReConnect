# Re:Edit – MIDI-Editor für den Traktor Kontrol F1

Re:Edit belegt jedes Bedienelement des F1 neu: Pads, Tasten, Knöpfe, Fader und Encoder. Gebraucht wird die
Custom-Firmware **Stufe 4**. Die Belegung steckt danach im F1 selbst und funktioniert überall, auch am iPad,
ohne dass ein Rechner läuft.

## Starten

| System | So geht es |
|---|---|
| Windows | Der Installer aus den Releases legt Re:Edit mit auf den Rechner: Startmenü → **Re-Connect F1** → **Re-Edit** oder Desktop. |
| macOS | Der Installer aus den Releases legt **Re-Edit** nach Programme; von dort starten. |
| Aus den Quellen | `python -I tools/reedit/reedit.py` (`--browser` = normaler Browser, `--kein-browser` = nur Server). Am Mac auch `Re-Edit starten.command` (einmal `chmod +x`). |

Re:Edit öffnet sich in einem **eigenen Fenster** ohne Adressleiste. Technisch ist das Chrome, Edge oder Brave im
App-Modus mit eigenem Profil, weil nur diese Browser MIDI können. Schließt du das Fenster, beendet sich Re:Edit.
Während des Schreibens in den F1 läuft es weiter, bis das Schreiben fertig ist. Ein zweiter Start öffnet nur ein
weiteres Fenster. Ist kein solcher Browser installiert, öffnet sich der normale Browser (dann ohne Live-Test,
falls es Safari ist: Safari kann kein Web MIDI).

Voraussetzung ist die Basis-Firmware `work/stage4/f1_stage4_raw.bin`. Sie entsteht aus NIs Device Updater
(`DeviceUpdater_170_PC.zip`, auch am Mac): aus den Quellen einmal
`python tools/f1_patch/aus_ni_firmware.py DeviceUpdater_170_PC.zip` (siehe README). Die fertigen Programme legen
`work/` nicht im Programmordner an, sondern in `Dokumente/ReConnect-F1`.

Eigenes Programm aus den Quellen (nur für Entwickler): `python tools/reedit/baue_programm.py` (braucht
`pip install pyinstaller pillow`). Die Programme der Releases baut `installer/` (siehe `installer/LIESMICH.md`).

## Bedienen

- **Sprache:** Deutsch oder Englisch, Umschalter **DE | EN** oben rechts. Beim ersten Start gilt die Sprache des
  Browsers bzw. Systems; die Wahl bleibt gespeichert.

- **Element anklicken.** Rechts erscheinen die Einstellungen. Esc oder „Übersicht“ führt zurück zu den
  Grundeinstellungen.
- **Einfach:** Für jedes Element wählst du, was es sendet (Note, CC, Programmwechsel oder nichts), die Nummer und
  den Kanal. Tasten können Taster oder Umschalter sein. Pads bekommen eine Farbe, Tasten eine Helligkeit. Dazu
  kommen die Vorlagen und der Knopf „Auf alle Pads übertragen“.
- **Experte:** Zusätzlich gibt es
  - Velocity- bzw. Werte für an und aus,
  - einen eigenen Bereich je Regler (auch umgekehrt),
  - die Encoder-Art (relativ, relativ 64, absolut),
  - Kanäle und CCs für Anzeige, Roh-LEDs und Zustandsabfrage,
  - eine Übersichtstabelle, den Hex-Blick auf die Tabelle im Image und das Kopieren zwischen den Ebenen.
- **Pad-Bänke** (Übersicht): vier Bänke für die 16 Pads, jede mit eigenen Noten/CCs, Umschaltern und Farben.
  - Am F1: SHIFT halten und Encoder drehen, die Anzeige zeigt „b1“–„b4“. Ohne SHIFT sendet der Encoder weiter
    seinen CC. Während ein Pad gedrückt ist, wird nicht gewechselt.
  - In Re:Edit wählst du oben links „Pad-Bank 1–4“; Pads bearbeiten wirkt auf die gewählte Bank.
  - Im Live-Test springt die Ansicht zur Bank, aus der der F1 gerade sendet.
- **SHIFT als Umschalter** (Übersicht): Solange SHIFT gedrückt ist, gilt für alle Elemente die zweite Ebene.
  Oben links schaltest du die Ansicht auf „Mit SHIFT“ und belegst diese Ebene.
- **Tasten leuchten selbst** (Übersicht): Die Tasten zeigen gedrückt bzw. eingeschaltet ohne Software-Rückmeldung.
  Schickt die Software selbst Licht (dieselbe Note bzw. denselben CC zurück), gilt das, bis du die Taste wieder
  drückst.
- **Doppelt belegt:** Ein gelbes Ausrufezeichen am Element und eine Liste in der Übersicht zeigen gleiche Belegungen.
- **Editor und F1 abgleichen:** Re:Edit merkt sich, was zuletzt in den F1 geschrieben oder aus ihm gelesen wurde
  (`work/reedit/im_f1.json`), lädt das beim ersten Start und prüft alle 5 s, ob sich etwas geändert hat (ohne ungespeicherte Änderungen wird die neue Belegung automatisch übernommen). Die Übersicht zeigt unter „Im F1“, ob der Editor
  dieselbe Belegung zeigt. Der Live-Test passt nur dann, sonst meldet er „passt zu keinem Element“.
- **Live-Test:** „Verbinden“ (unten rechts) öffnet den F1 über Web MIDI. Was du am Gerät drückst, leuchtet in der
  Grafik mit, und das Protokoll zeigt jede Nachricht.

## Speichern, Firmware, Schreiben

| Knopf | Wirkung |
|---|---|
| Speichern (Strg+S) | Belegung als `NAME.reedit.json` |
| Öffnen | `.reedit.json` laden oder eine Firmware `.bin` öffnen: Die Belegung wird aus dem Image gelesen |
| Vom F1 lesen | liest die Belegung direkt aus dem angeschlossenen F1 (Update-Modus, Upload, Neustart; schreibt nichts). Am Mac experimentell |
| Firmware-Datei | `ReEdit_NAME.bin` = geprüfte Stufe-4-Basis + deine Tabelle |
| In den F1 schreiben | Datei prüfen → Update-Modus → schreiben → Kontroll-Upload mit Vergleich → Neustart. Windows über NIs Treiber `kf1usb`, Mac über libusb (experimentell) |

Am Mac läuft das Lesen und Schreiben über libusb, ohne Treiber. **Das ist experimentell und am Gerät noch nicht
getestet.** Sicherer Weg: am Mac die Firmware-Datei erzeugen und unter Windows schreiben (Re:Edit „Öffnen“ →
„In den F1 schreiben“ oder `f1dfu download DATEI --schreiben-freigegeben`).

**USB nie trennen, während geschrieben wird.** Den F1 direkt am Rechner anschließen (kein Hub).

Sicherheit: `f1dfu` nimmt eine Re:Edit-Datei nur an, wenn sie Byte für Byte der geprüften Basis plus einer gültigen
Tabelle entspricht. Jede andere Änderung wird abgelehnt. Der Rückweg zum NI-Original steht in
`docs/ANLEITUNG_FLASHEN.md`, Abschnitt 6.

## Startanimation

Beim Anstecken zeigt der F1 etwa 4,5 Sekunden lang eine Animation: eine Regenbogen-Welle über die Pads und die
Laufschrift „rE.connEct by Adt“ in der Anzeige. Danach kommt das normale Bild der Belegung. Animation und Schriftzug
sind fest in der Firmware und lassen sich mit Re:Edit **nicht** ändern. Re:Edit schreibt nur die Belegungstabelle,
und das Flash-Werkzeug lehnt jede andere Änderung ab.

**Gut zu wissen:** Damit die Tasten selbst leuchten, muss am PC ein Programm den F1 geöffnet haben (djay, DAW oder
Re:Edit mit „Verbinden“). Ohne Programm holt Windows die MIDI-Daten nicht ab, und das Licht bleibt nach dem ersten
Druck stehen. Fehlt der MIDI-Port unter Windows ganz, hilft `Restart-Service midisrv -Force` (PowerShell als
Administrator).

## Licht vom Host (z. B. djay)

- Eine Taste leuchtet, wenn genau die Note bzw. der CC zurückkommt, den sie auf der Ebene „Normal“ sendet.
  - Pads: Der Wert ist die Farbe, 16 Farbtöne × 8 Stufen (Wert = 16·Stufe + Ton, 127 = Weiß voll).
  - Andere Tasten: Der Wert ist die Helligkeit.
- Anzeige: Kanal 1 CC 100 = Zahl 0–99 (Standard).
- Roh-LEDs: Kanal 2 CC n = LED-Byte n.
- Zustand neu senden: Kanal 16 CC 127.
- Alle drei sind in der Experten-Ebene einstellbar.

## Dateien

| Datei | Inhalt |
|---|---|
| `reedit.py` | lokaler Server (nur 127.0.0.1): prüfen, Firmware erzeugen/lesen, Flashen über `tools/f1dfu` |
| `f1cfg.py` | Tabellenformat, Standardbelegung, JSON ↔ Bytes, Einsetzen ins Image (Prüfwort/CRC) |
| `ui/` | Oberfläche (HTML/CSS/JS, keine externen Bibliotheken) |
| `vorlagen/` | Vorlagen (JSON, wie gespeicherte Belegungen) |

Technik und Prüfungen (Entwicklungsnotizen, Stand 1.0 Beta 1): [STUFE4_REEDIT.md](https://github.com/AdTurntables/F1-ReConnect/blob/bdc4748/docs/STUFE4_REEDIT.md).
