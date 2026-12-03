# Re:Connect F1 – Flashen, Kontrolle und Rückweg

Gilt für den Traktor Kontrol F1 (MK1) mit NI-Firmware 0x000B. Erprobt ist das Schreiben unter **Windows**, über NIs
eigenen Treiber `kf1usb` (kein Treibertausch, keine Adminrechte). Am Mac geht es über libusb; das ist
**experimentell und am Gerät noch nicht getestet** (Abschnitt 9).

## 1. Voraussetzungen

1. Windows 10/11 mit dem Treiber „Traktor Kontrol F1“ von Native Instruments. Mac: siehe Abschnitt 9.
2. Python 3.9 oder neuer (nur für den Weg ohne Installer).
3. NIs „Device Updater“ (z. B. `DeviceUpdater_170_PC.zip`) von native-instruments.com. Daraus entsteht die
   Firmware; dieses Projekt enthält keinen NI-Code.
4. USB-Kabel direkt am Rechner (kein Hub). Traktor und Controller Editor sind geschlossen.

## 2. Wie der F1 seine Firmware speichert

- Im Flash liegen das **Werks-Image** (von NI, wird hier nie beschrieben) und eine **Update-Kopie**.
- Beim Start läuft die Update-Kopie, falls sie gültig ist, sonst das Werks-Image.
- Schreiben (DFU-Download) ersetzt nur die Update-Kopie. Lesen (DFU-Upload) liest nur die Update-Kopie.
- `revert` löscht die Update-Kopie: Danach läuft wieder NIs Werks-Firmware. Das ist der sichere Rückweg.

## 3. Der einfache Weg: Installer

Windows: `F1-ReConnect-<Version>-Windows-Setup.exe` aus den Releases installieren, dann Startmenü →
**Re:Connect F1 Installer**. Mac: aus der DMG (bzw. ZIP) **Re-Connect F1 Installer** nach Programme ziehen und starten
(Abschnitt 9). Aus den Quellen: `python installer/reconnect_f1_installer.py`. Er führt durch alle Schritte, macht vor jedem Schreiben ein Backup
(`Dokumente\ReConnect-F1-Backup`), liest nach dem Schreiben zur Kontrolle zurück und spielt bei einer Abweichung
automatisch den vorherigen Stand zurück. „Wiederherstellen …“ aktiviert NIs Werks-Firmware oder schreibt ein Backup.

## 4. Mit Re:Edit schreiben

Re:Edit („In den F1 schreiben“) nimmt den Weg aus Abschnitt 5 automatisch: Datei prüfen → Update-Modus →
schreiben → Neustart → Kontroll-Upload mit Vergleich → Neustart. Re:Edit ist im Windows-Setup und in der Mac-DMG
enthalten. Voraussetzung ist die Basis-Firmware aus NIs Device Updater (aus den Quellen: einmal
`python tools/f1_patch/aus_ni_firmware.py <Device-Updater-Datei>`).

## 5. Von Hand mit f1dfu

Alle Befehle im Projektordner, PowerShell:

```powershell
python -I tools/f1dfu/f1dfu.py diag
python -I tools/f1dfu/f1dfu.py enter
python -I tools/f1dfu/f1dfu.py diag
python -I tools/f1dfu/f1dfu.py upload work/backup_vorher.bin
python -I tools/f1dfu/f1dfu.py download work/stage4/f1_stage4_raw.bin --schreiben-freigegeben
python -I tools/f1dfu/f1dfu.py exit
python -I tools/f1dfu/f1dfu.py diag
python -I tools/f1dfu/f1dfu.py upload work/kontrolle.bin
python -I tools/f1dfu/f1dfu.py exit
```

- `enter` startet den F1 im Update-Modus (USB-ID 17CC:1122); beim ersten Mal installiert Windows dafür kurz den Treiber.
  Mit `diag` prüfen, ob „Modus DFU“ angezeigt wird, sonst einige Sekunden warten bzw. `enter` wiederholen.
- `upload` vor dem Schreiben sichert die bisherige Update-Kopie. **0 Byte** heißt: Es gibt keine, NIs Werks-Firmware läuft.
- Nach dem `download` kommt der F1 beim ersten `exit` meist wieder im Update-Modus zurück: Dann den Kontroll-Upload
  machen und mit dem Original vergleichen (`fc /b work\kontrolle.bin work\stage4\f1_stage4_raw.bin`), danach erneut `exit`.
- `download` sendet nur vollständige, gültige F1-Images, deren SHA-256 bekannt ist (NI-Original, Re:Connect F1,
  Re:Edit-Belegung auf der geprüften Basis). Alles andere wird abgelehnt.
- Dateien für `upload` müssen im Projektordner liegen und dürfen noch nicht existieren.

## 6. Rückweg zu NIs Firmware

Variante A, Werks-Firmware aktivieren (empfohlen):

```powershell
python -I tools/f1dfu/f1dfu.py enter
python -I tools/f1dfu/f1dfu.py revert --schreiben-freigegeben
python -I tools/f1dfu/f1dfu.py exit
```

Kontrolle: `enter`, `upload work/nach_revert.bin` → 0 Byte (keine Update-Kopie mehr), `exit`.
`revert` wirkt nur im Update-Modus (im normalen Betrieb nimmt der F1 den Befehl an, löscht aber nichts).

Variante B, NIs Firmware als Update-Kopie schreiben: `download work/original/f1_ni_original.bin --schreiben-freigegeben`
(die Datei erzeugt `aus_ni_firmware.py`), danach wie in Abschnitt 5 kontrollieren. Alternativ NIs Device Updater
selbst benutzen.

## 7. Häufige Meldungen

| Meldung | Bedeutung | Abhilfe |
|---|---|---|
| Keine kf1usb-Schnittstelle erreichbar | F1 fehlt, Treiber fehlt oder ein anderes Programm hält ihn | anschließen, NI-Treiber installieren, Traktor/Controller Editor beenden |
| Fehler 1167 (DEVICE_NOT_CONNECTED) | F1 startet gerade neu | einige Sekunden warten, `diag` |
| Fehler 87 (INVALID_PARAMETER) | Befehl im falschen Modus (z. B. Upload im normalen Betrieb) | erst `enter` |
| dfuERROR | Zustand nach einem Fehler | `clear`, dann `exit` |
| MIDI-Port fehlt unter Windows | Windows MIDI Services hat den Port nicht neu angelegt | F1 abziehen/anstecken oder `Restart-Service midisrv -Force` (Admin) |
| Tasten leuchten nicht selbst | Das lokale Licht braucht ein Programm, das den MIDI-Eingang offen hält (z. B. DAW, Re:Edit-Live-Test) | MIDI-Port in einem Programm öffnen |

## 8. Abbruch während des Schreibens

Wird das Kabel während des Downloads getrennt, ist die Update-Kopie unvollständig. Laut XMOS-Dokumentation startet
der F1 dann NIs Werks-Firmware, weil die Update-Kopie ungültig ist (am F1 nicht ausprobiert). Danach einfach erneut schreiben (Installer oder Abschnitt 5) oder
mit `revert` (Abschnitt 6) aufräumen. Das Werks-Image selbst wird von keinem Schritt dieses Projekts beschrieben.

## 9. macOS (experimentell)

**Am F1 unter macOS noch nicht getestet.** Wer sicher gehen will, schreibt unter Windows; danach läuft der F1 am Mac
ohne Treiber als USB-MIDI-Gerät.

- Kein NI-Treiber nötig. Installer und Re:Edit sprechen den F1 über libusb an (`tools/f1dfu/f1/usbio.py`), mit
  denselben Prüfungen wie unter Windows (bekannte Images, Schreibfreigabe, Kontroll-Upload, Rückweg).
- Firmware-Quelle: NIs Device Updater 1.7.0 **für PC** (`DeviceUpdater_170_PC.zip`) in „Downloads“. Die PC-ZIP dient
  nur als Quelle für die Firmware und wird am Mac nicht ausgeführt.
- Programme: `F1-ReConnect-<Version>-Mac.dmg` öffnen, **Re-Connect F1 Installer** und **Re-Edit** nach Programme
  ziehen. Die Apps sind nicht beglaubigt: beim ersten Start Rechtsklick → Öffnen. Falls die DMG fehlt:
  `…-Mac.zip` mit denselben Apps.
- Backups: `~/Documents/ReConnect-F1-Backup`. Erzeugte Firmware und der Stand von Re:Edit: `~/Documents/ReConnect-F1`.
- F1 direkt am Mac anschließen (kein Hub), Traktor und Controller Editor beenden. **USB während des Schreibens nie
  trennen.**
- Aus den Quellen: `pip3 install pyusb libusb-package`, dann dieselben Befehle wie in Abschnitt 5 und 6 mit `python3`,
  z. B. `python3 -I tools/f1dfu/f1dfu.py diag`. Unter Linux braucht der Zugriff auf das USB-Gerät eventuell eine
  udev-Regel oder Root-Rechte.
- Bitte jedes Ergebnis als Issue melden (Betriebssystem, Mac-Modell, was passiert ist), damit der Mac-Weg als
  getestet gelten kann.
