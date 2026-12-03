**First public test run.** Use the Traktor Kontrol F1 (MK1) without drivers as a freely assignable USB-MIDI
controller: on iPad, Mac, Windows and probably Linux and Android. With **Re:Edit** you decide what every control
sends; the assignment is stored in the F1 itself.

### What's in it
- Standard USB-MIDI, no drivers needed. Every pad, button, knob, fader and the encoder freely assignable (note, CC,
  program change), SHIFT layer, momentary or toggle buttons.
- Pad colours and local button light, four pad banks (hold SHIFT and turn the encoder, the display shows b1 … b4),
  start animation.
- **Re:Connect F1 Installer:** checks your F1, always makes a backup first, writes, reads back and compares. If
  anything does not match, it restores the previous state. "Restore …" brings back NI's factory firmware.
- **Re:Edit:** graphical editor in German and English, with templates, live test (Chrome/Edge/Brave) and writing to the F1.

### Downloads
| File | What for |
|---|---|
| `F1-ReConnect-1.0.0-beta1-Windows-Setup.exe` | Setup for Windows: Re:Connect F1 Installer + Re:Edit, per user, no admin rights. NI's driver "Traktor Kontrol F1" must be installed |
| `F1-ReConnect-1.0.0-beta1-Mac.pkg` | Installer for macOS (Apple Silicon + Intel): puts both apps into Applications. Not signed: right-click → Open on first start (macOS 15+: System Settings → Privacy & Security → Open Anyway) |
| `F1-ReConnect-1.0.0-beta1-Mac.dmg` | macOS (Apple Silicon + Intel): both apps, drag them into Applications. Not notarised: right-click → Open on first start (macOS 15+: System Settings → Privacy & Security → Open Anyway). Writing to the F1 is experimental, not yet tested on a device |
| `F1-ReConnect-1.0.0-beta1-Mac.zip` | the same Mac apps as a ZIP, in case the DMG does not open |

**Requirements:** NI's free Device Updater 1.7.0 for PC (`DeviceUpdater_170_PC.zip`, also on the Mac) in your
Downloads folder; the firmware is built from it on your computer. F1 directly via USB (no hub), Traktor and NI's
Controller Editor closed. **Never unplug USB while writing.** On the iPad the F1 needs a camera adapter with power
input or a USB-C adapter/hub with its own power supply (480 mA).

Tested on Windows 11, on the iPad and on the iPhone (USB-MIDI, with an earlier build of the firmware). The installer logic was tested against a simulated F1;
the setup itself is new. Mac, Linux and Android are not tested yet.
Please report every test, also a successful one, as an issue: operating system, device, app, what happened.

No NI firmware in the repository or in the programs. Private hobby project, not affiliated with Native Instruments.
No warranty, use at your own risk.

---

**Erster öffentlicher Testlauf.** Den Traktor Kontrol F1 (MK1) ohne Treiber als frei belegbaren USB-MIDI-Controller
nutzen: am iPad, Mac, unter Windows und vermutlich auch unter Linux und Android. Mit **Re:Edit** legst du fest, was
jedes Element sendet; die Belegung steckt im F1 selbst.

### Was drin ist
- Standard-USB-MIDI, keine Treiber nötig. Jedes Pad, jede Taste, jeder Knopf, jeder Fader und der Encoder frei
  belegbar (Note, CC, Programmwechsel), SHIFT-Ebene, Taster oder Umschalter.
- Pad-Farben und lokales Tastenlicht, vier Pad-Bänke (SHIFT halten und Encoder drehen, die Anzeige zeigt b1 … b4),
  Startanimation.
- **Re:Connect F1 Installer:** prüft deinen F1, legt immer zuerst ein Backup an, schreibt, liest zurück und
  vergleicht. Passt etwas nicht, stellt er den vorherigen Stand wieder her. „Wiederherstellen …“ holt NIs
  Werks-Firmware zurück.
- **Re:Edit:** grafischer Editor auf Deutsch und Englisch, mit Vorlagen, Live-Test (Chrome/Edge/Brave) und Schreiben in den F1.

### Downloads
| Datei | Wofür |
|---|---|
| `F1-ReConnect-1.0.0-beta1-Windows-Setup.exe` | Setup für Windows: Re:Connect F1 Installer + Re:Edit, pro Benutzer, ohne Adminrechte. NIs Treiber „Traktor Kontrol F1“ muss installiert sein |
| `F1-ReConnect-1.0.0-beta1-Mac.pkg` | Installer für macOS (Apple Silicon + Intel): legt beide Apps nach Programme. Nicht signiert: beim ersten Start Rechtsklick → Öffnen (ab macOS 15: Systemeinstellungen → Datenschutz & Sicherheit → Dennoch öffnen) |
| `F1-ReConnect-1.0.0-beta1-Mac.dmg` | macOS (Apple Silicon + Intel): beide Apps, nach Programme ziehen. Nicht beglaubigt: beim ersten Start Rechtsklick → Öffnen (ab macOS 15: Systemeinstellungen → Datenschutz & Sicherheit → Dennoch öffnen). Schreiben in den F1 experimentell, am Gerät noch nicht getestet |
| `F1-ReConnect-1.0.0-beta1-Mac.zip` | dieselben Mac-Apps als ZIP, falls sich die DMG nicht öffnen lässt |

**Voraussetzungen:** NIs kostenloser Device Updater 1.7.0 für PC (`DeviceUpdater_170_PC.zip`, auch am Mac) im Ordner
Downloads; daraus entsteht die Firmware auf deinem Rechner. F1 direkt per USB (kein Hub), Traktor und NIs Controller
Editor geschlossen. **USB beim Schreiben nie trennen.** Am iPad braucht der F1 einen Kamera-Adapter mit Stromeingang
bzw. einen USB-C-Adapter/Hub mit eigenem Netzteil (480 mA).

Getestet unter Windows 11, am iPad und am iPhone (USB-MIDI, mit einer früheren Fassung der Firmware). Die Installer-Logik ist gegen einen simulierten F1
getestet, das Setup selbst ist neu. Mac, Linux und Android sind noch nicht getestet.
Bitte melde jeden Test, auch einen erfolgreichen, als Issue: Betriebssystem, Gerät, App, was passiert ist.

Keine NI-Firmware im Repository oder in den Programmen. Privates Hobby-Projekt, kein Produkt von Native Instruments.
Ohne Gewähr, Benutzung auf eigene Gefahr.
