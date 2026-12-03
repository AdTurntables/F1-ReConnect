# Re:Connect F1 – Installer

Assistent zum Aufspielen der Firmware Re:Connect F1 auf einen Traktor Kontrol F1 (MK1), nach dem Vorbild des
Z2-Re:Connect-Installers. Für Windows und macOS (Mac experimentell).

## Installieren

| System | So geht es |
|---|---|
| Windows | `F1-ReConnect-<Version>-Windows.exe` aus den Releases starten. Keine Adminrechte, kein eigenes Setup. Beim Installieren legt er den Editor Re:Edit mit auf den Rechner (Startmenü **Re-Connect F1** → **Re-Edit** und Desktop; entfernen über Einstellungen → Apps → „Re:Edit (Re:Connect F1)“). NIs Treiber „Traktor Kontrol F1“ muss installiert sein. |
| macOS | `F1-ReConnect-<Version>-Mac.dmg` öffnen und **Re-Connect F1 Installer** starten. Beim Installieren legt er **Re-Edit** nach Programme. Beim ersten Start Rechtsklick → Öffnen (nicht beglaubigt; ab macOS 15: Systemeinstellungen → Datenschutz & Sicherheit → Dennoch öffnen). Kein Treiber nötig (libusb). |
| Aus den Quellen | `python installer/reconnect_f1_installer.py` (Mac/Linux zusätzlich `pip install pyusb libusb-package`) |

**Das Schreiben am Mac ist experimentell und am Gerät noch nicht getestet.** Unter Windows läuft der Zugriff über
NIs Treiber `kf1usb`, am Mac und unter Linux über libusb (`tools/f1dfu/f1/usbio.py`).

In beiden Fällen gehört NIs Device Updater 1.7.0 für PC (`DeviceUpdater_170_PC.zip`) in den Ordner **Downloads**.
Auch Mac-Nutzer nehmen diese PC-ZIP; sie dient nur als Quelle für die Firmware.

## Ablauf

Sprache → Willkommen → Hinweis (muss bestätigt werden) → NI-Firmware → Gerät prüfen → Installieren → Fertig

Beim Installieren wird, wenn „Editor Re:Edit mit installieren“ angehakt ist (Standard), nach der Firmware auch Re:Edit
eingerichtet; „Fertig“ hat dann den Knopf „Re:Edit öffnen“.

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
| Installer-Programm bzw. App | Assistent |
| `python reconnect_f1_installer.py --cli` | Textmenü |
| `… --cli check` / `backup` / `install` / `restore [DATEI\|werk]` | einzelner Schritt |
| `… --cli reedit` | nur Re:Edit auf den Rechner legen (kein F1 nötig) |
| `--lang de\|en`, `--updater DATEI`, `--backup-dir ORDNER`, `--reedit-dir ORDNER`, `--no-intro` | Optionen |

## Für Entwickler

- `reconnect_f1_installer.py`: Klasse `Installer` (die ganze Logik), Texte DE/EN, Textmenü.
- `reconnect_f1_gui.py`: Oberfläche (tkinter); die Arbeit läuft in einem Thread über `Installer`.
- `reedit_install.py`: legt den mitgebrachten Editor auf den Rechner (Windows: `%LOCALAPPDATA%\Programs\Re-Connect F1`,
  Verknüpfungen, Eintrag unter „Installierte Apps“ mit `uninstall.cmd`; macOS: `/Applications`, sonst `~/Applications`).
- Die fertigen Programme enthalten Python und einen kleinen Starter. Die Projektdateien (`tools/f1dfu`,
  `tools/reedit` mit `ui/` und `vorlagen/`, `tools/f1_patch/aus_ni_firmware.py`, `firmware/reedit_stufe4.patch.json`,
  `installer/*.py`) liegen darin als Daten im selben Aufbau wie im Repository und werden von der Platte geladen.
- Windows: `build_windows.ps1` baut erst `ReEdit.exe`, dann `ReConnect-F1-Installer.exe` mit `ReEdit.exe` darin
  (PyInstaller) und legt ihn als `release/F1-ReConnect-<Version>-Windows.exe` ab.
- macOS: eigenständige `.app` mit python-build-standalone (Apple Silicon + Intel, mit pyusb und libusb-package),
  `Re-Edit.app` steckt in `Contents/Resources`. Auch unter Windows baubar (ZIP); die DMG (`build_mac_dmg.sh`) braucht
  macOS (z. B. GitHub Actions).
- Tests ohne Gerät: `python -I -m unittest discover -s tests` im Projektordner (`tests/test_installer.py` gegen
  den simulierten F1).

## Rechtliches

Die Programme enthalten **keine** Firmware von Native Instruments. Die Patch-Datei enthält nur die eigenen,
geänderten Bytes; NIs Firmware kommt aus dem Device Updater, den du selbst herunterlädst. Backups (`*.f1backup`)
können NIs Firmware enthalten und dürfen **nicht** weitergegeben werden. Fremde Bestandteile der Programme:
[`THIRD_PARTY_NOTICES.txt`](../THIRD_PARTY_NOTICES.txt).
