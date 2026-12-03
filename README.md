<h1 align="center">Re:Connect F1</h1>

<p align="center">
  <img src="grafik/re_connect_intro_f1.gif" alt="F1 Re:Connect animation" width="400">
</p>

## F1-Re:Connect

**Use the Native Instruments Traktor Kontrol F1 (MK1) without drivers as a freely assignable USB-MIDI controller:
on iPad, Mac, Windows and probably Linux and Android. With Re:Edit, a graphical editor, you decide what every
pad, button, knob and fader sends. The assignment is stored in the F1 itself.**

| Device | Status |
|---|---|
| iPad | **tested** on my own unit: the F1 shows up as a standard USB-MIDI device without drivers. Tested with an earlier build of the firmware; the current build with Re:Edit assignment has not been checked on the iPad yet. |
| iPhone | **tested**: works like on the iPad (same power requirement, see below). |
| Windows (10/11) | **tested** (Windows 11): MIDI, writing the firmware, Re:Edit assignments on the device. The setup and the installer window are new in this release: the installer logic is tested against a simulated F1, not yet on a device. |
| Mac | MIDI: should work, the F1 is a standard USB-MIDI device. **Not tested yet.** Writing the firmware from the Mac is **experimental and not yet tested on a device**. |
| Linux, Android | should work as a standard USB-MIDI device. **Not tested yet.** Android needs USB host (OTG). Feedback welcome. |

*[Deutsche Version weiter unten](#deutsch)*

> **Private hobby project with no commercial background. Not a product of Native Instruments.
> Use at your own risk, without any warranty.** Current version: **1.0 Beta 1**, a public test run.

![Re:Edit, the editor for the F1 (German and English, switch at the top right)](grafik/reedit_en.png)

## Why this project?
I'm not a programmer or an IT specialist. I've been a DJ for many years and always loved my DJ gear, and it made me sad
that some devices simply can't be used anymore at some point. It's a real shame to watch good equipment gather dust until
it ends up in the bin.

That's how the idea for the **Re:Connect project** came about: breathing new life into old DJ and music hardware.
After the Traktor Kontrol Z2 ([Z2-Re:Connect](https://github.com/AdTurntables/Z2-ReConnect)), the Traktor Kontrol F1
is the second device.

## What the F1 can do with Re:Connect F1
- Standard USB-MIDI (class compliant), no drivers needed
- Every control freely assignable: pads and buttons send note, CC or program change (channel, number, on/off values),
  knobs and faders send CC with their own range (also reversed), the encoder sends relative, relative 64 or absolute
- SHIFT layer: a second assignment for every control; each button can be momentary or toggle
- Light: pads in 16 colours with 8 brightness levels, buttons in brightness levels; set by your software via MIDI or
  locally when pressed
- Four pad banks: hold SHIFT and turn the encoder, the display shows b1 … b4; each bank has its own notes and colours
- Start animation when plugged in (rainbow wave, scrolling text)

## Download
Under **[Releases](../../releases)**:

| File | What for |
|---|---|
| `F1-ReConnect-1.0.0-beta1-Windows-Setup.exe` | Setup for Windows: installs the **Re:Connect F1 Installer** and **Re:Edit** |
| `F1-ReConnect-1.0.0-beta1-Mac.pkg` | **Installer for macOS** (Apple Silicon + Intel): installs **Re-Connect F1 Installer** and **Re-Edit** into Applications |
| `F1-ReConnect-1.0.0-beta1-Mac.dmg` | the same two Mac apps as a disk image, to drag into Applications yourself |
| `F1-ReConnect-1.0.0-beta1-Mac.zip` | the same Mac apps as a ZIP, in case the DMG is missing or does not open |

You also need NI's free **Device Updater** (`DeviceUpdater_170_PC.zip`, version 1.7.0) from Native Instruments. The
firmware is built from it on your computer. Leave the ZIP file in your **Downloads** folder. Mac users also take
this PC ZIP; it only serves as a source for the firmware.

## Install on Windows
1. Install the driver "Traktor Kontrol F1" from Native Instruments. The installer writes to the F1 through this driver.
2. Download NI's Device Updater 1.7.0 (`DeviceUpdater_170_PC.zip`) and leave it in **Downloads**.
3. Run `F1-ReConnect-1.0.0-beta1-Windows-Setup.exe`. It installs for your user only and needs no admin rights.
   The setup is not signed: if Windows SmartScreen warns, click "More info" → "Run anyway".
4. Start menu → folder **Re-Connect F1** → **Re-Connect F1 Installer**. Follow the assistant: language → notice → NI firmware → check device →
   install.

The installer reads the F1 first, **always makes a backup** (`Documents\ReConnect-F1-Backup`) and does not overwrite
unknown firmware. After writing it reads the F1 back and compares. If something does not match, it restores the
previous state automatically. Uninstall: Windows Settings → Apps → "Re:Connect F1".

## Install on a Mac (experimental)
1. Open `F1-ReConnect-1.0.0-beta1-Mac.pkg` and follow the assistant (welcome → notice → install, with your Mac
   password). It puts both apps into **Applications**.
2. The package is not signed. If macOS refuses to open it: right-click → **Open** → **Open**. On macOS 15 or newer:
   try once, then System Settings → Privacy & Security → **Open Anyway**. The same applies to the apps if macOS asks again.
   Alternative without the assistant: open the `.dmg` and drag both apps into Applications.
3. Download NI's Device Updater 1.7.0 for **PC** (`DeviceUpdater_170_PC.zip`) and leave it in **Downloads**.
4. Start **Re-Connect F1 Installer** and follow the assistant.

No driver is needed on the Mac; the installer talks to the F1 through libusb. **Writing from the Mac has not been
tested on a device yet.** If you want to be on the safe side, write the firmware on a Windows PC; afterwards the F1
works on the Mac without any driver. Please report your result either way.

## Re:Edit (change the assignment)
Start **Re:Edit** from the Start menu (Windows: **Re-Connect F1** → **Re-Edit**) or from Applications (Mac). It opens in its own window. Click a
control, choose what it sends, then "Write to F1" or create a firmware file. Re:Edit only changes the assignment
table; the installer's checks apply here too.

- The live test (see in the editor what you press on the F1) needs **Chrome, Edge or Brave**. Safari has no Web MIDI.
- Re:Edit keeps its files in `Documents/ReConnect-F1`.
- Writing to the F1 from the Mac is experimental, like the installer.
- Manual (German): [tools/reedit/LIESMICH.md](tools/reedit/LIESMICH.md)

## Back to NI's firmware
In the installer: "Restore …" → "Activate NI's factory firmware". The F1 keeps NI's factory image in its own flash,
and this project never writes to it. It only replaces the update copy; deleting that copy brings back NI's firmware.
You can also write one of your backups back. Details and the manual way: [docs/ANLEITUNG_FLASHEN.md](docs/ANLEITUNG_FLASHEN.md)
(German).

> [!IMPORTANT]
> - **Never unplug USB while the firmware is being written.** Wait until the installer or Re:Edit says it is done.
> - For writing, connect the F1 **directly** to the computer, **no hub**. Close Traktor and NI's Controller Editor.
> - **iPad:** the F1 asks for 480 mA. Use a camera adapter with power input (Lightning) or a USB-C adapter/hub with
>   its own power supply. Without extra power the iPad often refuses the F1.
> - The buttons light up locally only while a program has the F1's MIDI input open (DAW, djay, Re:Edit live test).

Please report every test, also a successful one, as an **[issue](../../issues)**: operating system, device
(iPad/iPhone/Mac/PC/Android …), app, what happened. Do not attach backups or firmware files.

## What's inside?
| Folder | Contents |
|---|---|
| `installer/` | Re:Connect F1 Installer (Python, window and text version) and build scripts for Windows and Mac ([`installer/LIESMICH.md`](installer/LIESMICH.md)) |
| `tools/reedit/` | Re:Edit, the editor (local server + web interface), templates |
| `firmware/` | `reedit_stufe4.patch.json`: only the own, changed bytes compared to NI's firmware 0x000B |
| `tools/f1_patch/` | Source of the firmware extension (C/assembler for XMOS XS1) and patch scripts |
| `tools/f1dfu/` | DFU tool for the F1 (read, write, way back): Windows through NI's driver `kf1usb`, Mac/Linux through libusb |
| `tools/f1_build/`, `tools/ni_xmos_tools/`, `tools/z2_patch/tools/` | Image build (xflash), disassembler, helpers |
| `tests/` | Tests (Python, without a device; a simulated F1) |
| `docs/` | Flashing guide and way back, technical notes, all in German |

## Legal: no NI firmware in this repository
This repository contains **no firmware from Native Instruments**, and neither do the programs in the releases. The
patch file `firmware/reedit_stufe4.patch.json` only contains the own, changed bytes. The firmware is built on your
computer from NI's Device Updater that you downloaded yourself, and both the source file and the result are checked
by SHA-256. Generated images, backups (`*.f1backup`) and NI's files contain NI's firmware and must **not** be shared.
"Native Instruments", "Traktor" and "Kontrol" are trademarks of Native Instruments.

## Build from source
Needs Windows with WSL, inside it XMOS xTIMEcomposer 14.4.1 (`xcc`, `xobjdump`, `xflash`, `xsim`) and gcc, plus
Python with `capstone` on Windows.

```powershell
python tools/f1_patch/aus_ni_firmware.py <Device-Updater-file>
python -I tools/f1_patch/stage4/build_all.py
```

`build_all.py` builds the blob and the animation, runs the C tests, the simulation (xsim) and the cross-check of the
disassembly and builds the image with xflash. The result must match the patch file byte for byte
(SHA-256 `e8739d57…`).

Tests without a device:

```powershell
python -I -m unittest discover -s tests
```

How the Windows setup and the Mac apps are built: [`installer/LIESMICH.md`](installer/LIESMICH.md).

## License
Own code and own documents: [MIT](LICENSE). Third-party parts in the finished programs:
[THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). Changes: [CHANGELOG.md](CHANGELOG.md).

---

<a id="deutsch"></a>

## F1-Re:Connect (Deutsch)

**Den Native Instruments Traktor Kontrol F1 (MK1) ohne Treiber als frei belegbaren USB-MIDI-Controller nutzen:
am iPad, Mac, unter Windows und vermutlich auch unter Linux und Android. Mit Re:Edit, einem grafischen Editor,
legst du fest, was jedes Pad, jede Taste, jeder Knopf und jeder Fader sendet. Die Belegung steckt im F1 selbst.**

| Gerät | Stand |
|---|---|
| iPad | **getestet** am eigenen Gerät: Der F1 erscheint ohne Treiber als Standard-USB-MIDI-Gerät. Getestet mit einer früheren Fassung der Firmware; die aktuelle Fassung mit Re:Edit-Belegung ist am iPad noch nicht geprüft. |
| iPhone | **getestet**: läuft wie am iPad (gleicher Strombedarf, siehe unten). |
| Windows (10/11) | **getestet** (Windows 11): MIDI, Schreiben der Firmware, Re:Edit-Belegungen am Gerät. Setup und Installer-Fenster sind in dieser Version neu: die Installer-Logik ist gegen einen simulierten F1 getestet, am Gerät noch nicht. |
| Mac | MIDI: sollte gehen, der F1 ist ein Standard-USB-MIDI-Gerät. **Noch nicht getestet.** Das Schreiben der Firmware am Mac ist **experimentell und am Gerät noch nicht getestet**. |
| Linux, Android | sollten als Standard-USB-MIDI-Gerät gehen. **Noch nicht getestet.** Android braucht USB-Host (OTG). Rückmeldungen willkommen. |

> **Privates Hobbyprojekt ohne kommerziellen Hintergrund. Kein Produkt von Native Instruments.
> Benutzung auf eigene Gefahr, ohne Gewähr.** Aktuelle Version: **1.0 Beta 1**, ein öffentlicher Testlauf.

![Re:Edit, der Editor für den F1 (Deutsch und Englisch, Umschalter oben rechts)](grafik/reedit.png)

## Warum dieses Projekt?
Ich bin kein Programmierer und kein IT-Spezialist. Ich lege seit vielen Jahren auf und habe meine DJ-Geräte immer
geliebt. Es hat mich traurig gemacht, dass manche Geräte irgendwann einfach nicht mehr nutzbar sind. Es ist schade,
wenn gute Technik verstaubt, bis sie im Müll landet.

So entstand die Idee zum **Re:Connect-Projekt**: alter DJ- und Musik-Hardware neues Leben einhauchen.
Nach dem Traktor Kontrol Z2 ([Z2-Re:Connect](https://github.com/AdTurntables/Z2-ReConnect)) ist der Traktor
Kontrol F1 das zweite Gerät.

## Was der F1 mit Re:Connect F1 kann
- Standard-USB-MIDI (class-compliant), keine Treiber nötig
- jedes Bedienelement frei belegbar: Pads und Tasten senden Note, CC oder Programmwechsel (Kanal, Nummer, Werte
  an/aus), Knöpfe und Fader CC mit eigenem Bereich (auch umgekehrt), der Encoder relativ, relativ 64 oder absolut
- SHIFT-Ebene: eine zweite Belegung für jedes Element; jede Taste als Taster oder Umschalter
- Licht: Pads in 16 Farben mit 8 Helligkeitsstufen, Tasten in Helligkeitsstufen; per MIDI von der Software oder
  lokal beim Drücken
- vier Pad-Bänke: SHIFT halten und Encoder drehen, die Anzeige zeigt b1 … b4; jede Bank mit eigenen Noten und Farben
- Startanimation beim Anstecken (Regenbogen-Welle, Laufschrift)

## Download
Unter **[Releases](../../releases)**:

| Datei | Wofür |
|---|---|
| `F1-ReConnect-1.0.0-beta1-Windows-Setup.exe` | Setup für Windows: installiert den **Re:Connect F1 Installer** und **Re:Edit** |
| `F1-ReConnect-1.0.0-beta1-Mac.pkg` | **Installer für macOS** (Apple Silicon + Intel): installiert **Re-Connect F1 Installer** und **Re-Edit** nach Programme |
| `F1-ReConnect-1.0.0-beta1-Mac.dmg` | dieselben zwei Mac-Apps als Disk-Image, zum selbst nach Programme ziehen |
| `F1-ReConnect-1.0.0-beta1-Mac.zip` | dieselben Mac-Apps als ZIP, falls die DMG fehlt oder sich nicht öffnen lässt |

Dazu brauchst du NIs kostenlosen **Device Updater** (`DeviceUpdater_170_PC.zip`, Version 1.7.0) von Native
Instruments. Daraus entsteht die Firmware auf deinem Rechner. Die ZIP-Datei im Ordner **Downloads** lassen.
Auch am Mac nimmst du diese PC-ZIP; sie dient nur als Quelle für die Firmware.

## Installieren unter Windows
1. Den Treiber „Traktor Kontrol F1“ von Native Instruments installieren. Über diesen Treiber schreibt der Installer
   in den F1.
2. NIs Device Updater 1.7.0 (`DeviceUpdater_170_PC.zip`) herunterladen und in **Downloads** lassen.
3. `F1-ReConnect-1.0.0-beta1-Windows-Setup.exe` ausführen. Es installiert nur für deinen Benutzer und braucht keine
   Adminrechte. Das Setup ist nicht signiert: Warnt Windows SmartScreen, „Weitere Informationen“ → „Trotzdem ausführen“.
4. Startmenü → Ordner **Re-Connect F1** → **Re-Connect F1 Installer**. Dem Assistenten folgen: Sprache → Hinweis → NI-Firmware → Gerät prüfen →
   Installieren.

Der Installer liest zuerst den F1, **legt immer ein Backup an** (`Dokumente\ReConnect-F1-Backup`) und überschreibt
keine unbekannte Firmware. Nach dem Schreiben liest er den F1 zurück und vergleicht. Passt etwas nicht, spielt er
den vorherigen Stand automatisch zurück. Deinstallieren: Windows-Einstellungen → Apps → „Re:Connect F1“.

## Installieren am Mac (experimentell)
1. `F1-ReConnect-1.0.0-beta1-Mac.pkg` öffnen und dem Assistenten folgen (Willkommen → Hinweis → Installieren, mit
   deinem Mac-Passwort). Er legt beide Apps nach **Programme**.
2. Das Paket ist nicht signiert. Verweigert macOS das Öffnen: Rechtsklick → **Öffnen** → **Öffnen**. Ab macOS 15:
   einmal versuchen, dann Systemeinstellungen → Datenschutz & Sicherheit → **Dennoch öffnen**. Dasselbe gilt für die
   Apps, falls macOS noch einmal fragt. Ohne Assistent: die `.dmg` öffnen und beide Apps nach Programme ziehen.
3. NIs Device Updater 1.7.0 für **PC** (`DeviceUpdater_170_PC.zip`) herunterladen und in **Downloads** lassen.
4. **Re-Connect F1 Installer** starten und dem Assistenten folgen.

Am Mac ist kein Treiber nötig; der Installer spricht den F1 über libusb an. **Das Schreiben am Mac ist am Gerät noch
nicht getestet.** Wer auf Nummer sicher gehen will, schreibt die Firmware an einem Windows-PC; danach läuft der F1
auch am Mac ohne Treiber. Bitte melde dein Ergebnis in jedem Fall.

## Re:Edit (Belegung ändern)
**Re:Edit** über das Startmenü (Windows: **Re-Connect F1** → **Re-Edit**) bzw. aus Programme (Mac) starten. Es öffnet sich in einem eigenen Fenster.
Element anklicken, festlegen, was es sendet, dann „In den F1 schreiben“ oder eine Firmware-Datei erzeugen. Re:Edit
ändert nur die Belegungstabelle; es gelten dieselben Prüfungen wie im Installer.

- Der Live-Test (im Editor sehen, was du am F1 drückst) braucht **Chrome, Edge oder Brave**. Safari kann kein Web MIDI.
- Re:Edit legt seine Dateien in `Dokumente/ReConnect-F1` ab.
- Das Schreiben in den F1 ist am Mac experimentell, wie beim Installer.
- Anleitung: [tools/reedit/LIESMICH.md](tools/reedit/LIESMICH.md)

## Zurück zu NIs Firmware
Im Installer: „Wiederherstellen …“ → „NIs Werks-Firmware aktivieren“. Der F1 hat NIs Werks-Image fest in seinem Flash,
und dieses Projekt beschreibt es nie. Es ersetzt nur die Update-Kopie; wird sie gelöscht, läuft wieder NIs Firmware.
Du kannst auch eines deiner Backups zurückschreiben. Details und der Weg von Hand:
[docs/ANLEITUNG_FLASHEN.md](docs/ANLEITUNG_FLASHEN.md).

> [!IMPORTANT]
> - **USB nie trennen, während die Firmware geschrieben wird.** Warten, bis der Installer bzw. Re:Edit „fertig“ meldet.
> - Zum Schreiben den F1 **direkt** am Rechner anschließen, **kein Hub**. Traktor und NIs Controller Editor schließen.
> - **iPad:** Der F1 verlangt 480 mA. Einen Kamera-Adapter mit Stromeingang (Lightning) bzw. einen USB-C-Adapter/Hub
>   mit eigenem Netzteil verwenden. Ohne zusätzlichen Strom lehnt das iPad den F1 oft ab.
> - Die Tasten leuchten nur dann selbst, wenn ein Programm den MIDI-Eingang des F1 offen hat (DAW, djay,
>   Re:Edit-Live-Test).

Bitte melde jeden Test, auch einen erfolgreichen, als **[Issue](../../issues)**: Betriebssystem, Gerät
(iPad/iPhone/Mac/PC/Android …), App, was passiert ist. Bitte keine Backups oder Firmware-Dateien anhängen.

## Was ist drin?
| Ordner | Inhalt |
|---|---|
| `installer/` | Re:Connect F1 Installer (Python, Fenster- und Textversion) und Build-Skripte für Windows und Mac ([`installer/LIESMICH.md`](installer/LIESMICH.md)) |
| `tools/reedit/` | Re:Edit, der Editor (lokaler Server + Web-Oberfläche), Vorlagen |
| `firmware/` | `reedit_stufe4.patch.json`: nur die eigenen, geänderten Bytes gegenüber NIs Firmware 0x000B |
| `tools/f1_patch/` | Quellen der Firmware-Erweiterung (C/Assembler für XMOS XS1) und Patch-Skripte |
| `tools/f1dfu/` | DFU-Werkzeug für den F1 (lesen, schreiben, Rückweg): Windows über NIs Treiber `kf1usb`, Mac/Linux über libusb |
| `tools/f1_build/`, `tools/ni_xmos_tools/`, `tools/z2_patch/tools/` | Bau des Images (xflash), Disassembler, Hilfen |
| `tests/` | Tests (Python, ohne Gerät; ein simulierter F1) |
| `docs/` | [Flash-Anleitung und Rückweg](docs/ANLEITUNG_FLASHEN.md), Technik ([Stufe 2/3](docs/STUFE2_3.md), [Stufe 4 / Re:Edit](docs/STUFE4_REEDIT.md)) |

## Rechtliches: keine NI-Firmware in diesem Repo
Dieses Repository enthält **keine Firmware von Native Instruments**, die Programme in den Releases ebenfalls nicht.
Die Patch-Datei `firmware/reedit_stufe4.patch.json` enthält nur die eigenen, geänderten Bytes. Die Firmware entsteht
auf deinem Rechner aus NIs Device Updater, den du selbst herunterlädst; Ausgangsdatei und Ergebnis werden per SHA-256
geprüft. Erzeugte Images, Backups (`*.f1backup`) und NIs Dateien enthalten NIs Firmware und dürfen **nicht**
weitergegeben werden. „Native Instruments“, „Traktor“ und „Kontrol“ sind Marken von Native Instruments.

## Aus den Quellen bauen
Braucht Windows mit WSL, darin XMOS xTIMEcomposer 14.4.1 (`xcc`, `xobjdump`, `xflash`, `xsim`) und gcc, sowie unter
Windows Python mit `capstone`.

```powershell
python tools/f1_patch/aus_ni_firmware.py <Device-Updater-Datei>
python -I tools/f1_patch/stage4/build_all.py
```

`build_all.py` baut Blob und Animation, lässt die C-Tests, die Simulation (xsim) und die Gegenprüfung des
Disassemblats laufen und baut das Image mit xflash. Das Ergebnis muss Byte für Byte der Patch-Datei entsprechen
(SHA-256 `e8739d57…`).

Tests ohne Gerät:

```powershell
python -I -m unittest discover -s tests
```

Wie das Windows-Setup und die Mac-Apps gebaut werden: [`installer/LIESMICH.md`](installer/LIESMICH.md).
Kommentare im Code verweisen teils auf interne Entwicklungsnotizen (z. B. `ANALYSE.md`), die nicht veröffentlicht sind.

## Lizenz
Eigener Code und eigene Dokumente: [MIT](LICENSE). Fremde Bestandteile der fertigen Programme:
[THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). Änderungen: [CHANGELOG.md](CHANGELOG.md).
