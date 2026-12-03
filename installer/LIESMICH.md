# Re:Connect F1 – Installer

Assistent zum Aufspielen der Firmware Re:Connect F1 auf einen Traktor Kontrol F1 (MK1), nach dem Vorbild des
Z2-Re:Connect-Installers. Für Windows und macOS (Mac experimentell).

## Installieren

| System | So geht es |
|---|---|
| Windows | `F1-ReConnect-<Version>-Windows-Setup.exe` aus den Releases ausführen. Installation nur für den eigenen Benutzer, keine Adminrechte. Danach im Startmenü, Ordner **Re-Connect F1**: **Re-Connect F1 Installer** und **Re-Edit**. Deinstallieren über Einstellungen → Apps. NIs Treiber „Traktor Kontrol F1“ muss installiert sein. |
| macOS | `F1-ReConnect-<Version>-Mac.pkg` öffnen und dem Assistenten folgen (legt beide Apps nach Programme). Oder: `F1-ReConnect-<Version>-Mac.dmg` öffnen, **Re-Connect F1 Installer** und **Re-Edit** nach Programme ziehen. Beim ersten Start Rechtsklick → Öffnen (nicht beglaubigt; ab macOS 15: Systemeinstellungen → Datenschutz & Sicherheit → Dennoch öffnen). Kein Treiber nötig (libusb). Ersatz, falls die DMG fehlt: `…-Mac.zip` mit denselben Apps. |
| Aus den Quellen | `python installer/reconnect_f1_installer.py` (Mac/Linux zusätzlich `pip install pyusb libusb-package`) |

**Das Schreiben am Mac ist experimentell und am Gerät noch nicht getestet.** Unter Windows läuft der Zugriff über
NIs Treiber `kf1usb`, am Mac und unter Linux über libusb (`tools/f1dfu/f1/usbio.py`).

In beiden Fällen gehört NIs Device Updater 1.7.0 für PC (`DeviceUpdater_170_PC.zip`) in den Ordner **Downloads**.
Auch Mac-Nutzer nehmen diese PC-ZIP; sie dient nur als Quelle für die Firmware.

## Ablauf

Sprache → Willkommen → Hinweis (muss bestätigt werden) → NI-Firmware → Gerät prüfen → Installieren → Fertig

- **NI-Firmware:** sucht NIs Device Updater (`DeviceUpdater*.zip` / `DeviceUpdater.exe`) neben dem Programm, in
  „Downloads“ und auf dem Schreibtisch, oder „Datei wählen …“. Daraus wird die Firmware gebaut und per SHA-256 geprüft.
- **Gerät prüfen:** startet den F1 in den Update-Modus, liest die Update-Kopie zweimal, sichert sie **immer**
  automatisch (`Dokumente/ReConnect-F1-Backup/F1_<Datum>_<SHA>.f1backup`) und erkennt den Inhalt: NIs
  Werks-Firmware, NIs Firmware als Update-Kopie, Re:Connect F1 (auch mit eigener Re:Edit-Belegung), ältere
  Testfassung oder unbekannt. Unbekannte Firmware wird nicht überschrieben.
- **Installieren:** schreiben, Neustart, zurücklesen und vergleichen. Bei einer Abweichung oder einem Fehler wird
  automatisch der vorherige Stand zurückgespielt (Backup bzw. NIs Werks-Firmware).
- **Wiederherstellen …:** NIs Werks-Firmware aktivieren (Update-Kopie löschen) oder ein Backup zurückschreiben.
  Vorher wird der aktuelle Stand gesichert.

Während des Schreibens das USB-Kabel nicht trennen. Den F1 direkt am Rechner anschließen (kein Hub), Traktor und
NIs Controller Editor schließen.

## Dateien des Programms

Die fertigen Programme legen erzeugte Firmware und den Stand von Re:Edit in `Dokumente/ReConnect-F1` ab (aus den
Quellen gestartet: im Projektordner unter `work/`). Die Umgebungsvariable `F1_RECONNECT_DATA` setzt einen anderen
Ordner. Backups liegen immer in `Dokumente/ReConnect-F1-Backup`.

## Aufruf

| Befehl | Wirkung |
|---|---|
| Startmenü bzw. App | Assistent |
| `python reconnect_f1_installer.py --cli` | Textmenü |
| `… --cli check` / `backup` / `install` / `restore [DATEI\|werk]` | einzelner Schritt |
| `--lang de\|en`, `--updater DATEI`, `--backup-dir ORDNER`, `--no-intro` | Optionen |

## Für Entwickler

- `reconnect_f1_installer.py`: Klasse `Installer` (die ganze Logik), Texte DE/EN, Textmenü.
- `reconnect_f1_gui.py`: Oberfläche (tkinter); die Arbeit läuft in einem Thread über `Installer`.
- Die fertigen Programme enthalten Python und einen kleinen Starter. Die Projektdateien (`tools/f1dfu`,
  `tools/reedit` mit `ui/` und `vorlagen/`, `tools/f1_patch/aus_ni_firmware.py`, `firmware/reedit_stufe4.patch.json`,
  `installer/*.py`) liegen darin als Daten im selben Aufbau wie im Repository und werden von der Platte geladen.
- Windows: `build_windows.ps1` baut `ReConnect-F1-Installer.exe` und `ReEdit.exe` (PyInstaller) und daraus mit
  Inno Setup das Setup.
- macOS: eigenständige `.app`-Bundles mit python-build-standalone (Apple Silicon + Intel, mit pyusb und
  libusb-package), auch unter Windows baubar. Die ZIP entsteht lokal, DMG (`build_mac_dmg.sh`) und PKG (`build_mac_pkg.sh`) brauchen macOS (z. B. GitHub Actions).
- Tests ohne Gerät: `python -I -m unittest discover -s tests` im Projektordner (`tests/test_installer.py` gegen
  den simulierten F1).

## Rechtliches

Die Programme enthalten **keine** Firmware von Native Instruments. Die Patch-Datei enthält nur die eigenen,
geänderten Bytes; NIs Firmware kommt aus dem Device Updater, den du selbst herunterlädst. Backups (`*.f1backup`)
können NIs Firmware enthalten und dürfen **nicht** weitergegeben werden. Fremde Bestandteile der Programme:
[`THIRD_PARTY_NOTICES.txt`](../THIRD_PARTY_NOTICES.txt).
