"""Re:Connect F1 - Installer fuer den Traktor Kontrol F1 (MK1). Windows ueber NIs Treiber kf1usb; macOS/Linux
ueber libusb (pyusb, f1/usbio.py) - dieser Weg ist experimentell und am Geraet noch nicht getestet.

  ReConnect-F1-Installer.exe                 Assistent (Fenster)
  ReConnect-F1-Installer.exe --cli           Textmenue
  ReConnect-F1-Installer.exe --cli check | backup | install | restore [DATEI|werk] | reedit
  Optionen: --lang de|en   --updater PFAD (NIs DeviceUpdater_170_PC.zip)   --backup-dir ORDNER   --no-intro
            --reedit-dir ORDNER (Re:Edit in diesen Ordner statt in den Programmordner, fuer Tests)

Was er tut:
  1. Die Firmware wird aus NIs eigenem "Device Updater" 1.7.0 gebaut, den du selbst bei Native Instruments
     herunterlaedst. Das Programm enthaelt keinen NI-Code, nur die eigenen, geaenderten Bytes (Patch-Datei).
     Danach liegt die Re:Edit-Basis (Standardbelegung) im Datenordner (f1/paths.py), damit Re:Edit sofort laeuft.
  2. Geraet pruefen: Update-Kopie zweimal lesen, IMMER automatisch als Backup sichern, Inhalt erkennen.
  3. Installieren: schreiben, Neustart, zuruecklesen und vergleichen. Weicht etwas ab, wird automatisch
     zurueckgespielt (Backup oder NIs Werks-Firmware).
  4. Wiederherstellen: NIs Werks-Firmware (die Update-Kopie wird geloescht, das Werks-Image im F1 wird nie
     beschrieben) oder ein Backup.
  5. Re:Edit: der Installer bringt den Editor mit und legt ihn beim Installieren mit auf den Rechner
     (reedit_install.py; "reedit" macht nur diesen Schritt).
"""
import datetime
import glob
import hashlib
import json
import locale
import os
import struct
import sys
import time


def _here():
    return [d for d in (getattr(sys, "_MEIPASS", ""), os.path.dirname(os.path.abspath(sys.argv[0])),
                        os.path.dirname(os.path.abspath(__file__))) if d]


_SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # Quellordner (nicht gepackt)
for _p in (os.path.join(_SRC, "tools", "f1dfu"), os.path.join(_SRC, "tools", "reedit"),
           os.path.join(_SRC, "tools", "f1_patch")):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

from f1 import dfu, image, known, paths, transport  # noqa: E402
import f1cfg  # noqa: E402
import aus_ni_firmware  # noqa: E402

PRODUCT = "Re:Connect F1"
VERSION = "1.0 Beta 1"
PATCH_NAME = "reedit_stufe4.patch.json"
UPDATER_ENV = "F1_DEVICE_UPDATER"
OLDER = {   # fruehere Entwicklungsstaende (nur zum Erkennen; ersetzt werden sie wie NIs Firmware)
    "010a43d0e84004198a774ea6bb5c55aeb03e9be67ea1cff6565db5e86df6c60b": "Stufe 1",
    "a491d4e79ef34c88c9e00d6416113fa5583f25455d0abb5518dfc009ba14b08e": "Stufe 2/3",
}
KNOWN_KINDS = ("ni", "ziel", "belegung", "aelter")

# --------------------------------------------------------------------------------------------- Texte
T = {
    "title": ("%s - Installer %s", "%s - installer %s"),
    "menu": ("\n  1  Gerät prüfen (liest nur, sichert automatisch)\n  2  Nur Backup\n  3  %s installieren\n"
             "  4  Wiederherstellen (NI-Werks-Firmware oder Backup)\n  5  Beenden",
             "\n  1  Check device (read only, automatic backup)\n  2  Backup only\n  3  Install %s\n"
             "  4  Restore (NI factory firmware or backup)\n  5  Quit"),
    "choice": ("Auswahl: ", "Choice: "),
    "enter": ("Enter zum Beenden ...", "Press Enter to quit ..."),
    "err": ("FEHLER: %s", "ERROR: %s"),
    "cancel": ("Abgebrochen. Es wurde nichts geschrieben.", "Cancelled. Nothing was written."),
    "nodev": ("Kein F1 gefunden. F1 per USB anschließen (kein Hub), Traktor und Controller Editor beenden. "
              "Der Treiber 'Traktor Kontrol F1' von Native Instruments muss installiert sein.",
              "No F1 found. Connect the F1 via USB (no hub) and close Traktor and Controller Editor. "
              "The Native Instruments 'Traktor Kontrol F1' driver must be installed."),
    "nodev_usb": ("Kein F1 gefunden. F1 per USB anschließen (kein Hub), Traktor und Controller Editor beenden. "
                  "Linux: Zugriffsrechte für USB 17cc:1120/1122 (udev-Regel) nötig.",
                  "No F1 found. Connect the F1 via USB (no hub) and close Traktor and Controller Editor. "
                  "Linux: access rights for USB 17cc:1120/1122 (udev rule) are needed."),
    "mac_note": ("Hinweis: Unter macOS/Linux spricht der Installer den F1 direkt über libusb an (kein NI-Treiber "
                 "nötig). Dieser Weg ist experimentell und am Gerät noch nicht getestet. Backup und automatischer "
                 "Rückweg gelten wie unter Windows.",
                 "Note: on macOS/Linux the installer talks to the F1 directly via libusb (no NI driver needed). "
                 "This path is experimental and not yet tested on the device. Backup and automatic rollback work "
                 "as on Windows."),
    "base_saved": ("Re:Edit-Basis gespeichert: %s", "Re:Edit base saved: %s"),
    "base_fail": ("Re:Edit-Basis konnte nicht gespeichert werden (%s). Re:Edit fragt dann selbst nach NIs Updater.",
                  "Could not save the Re:Edit base (%s). Re:Edit will then ask for NI's updater itself."),
    "updater_none": ("NIs Device Updater nicht gefunden. Lade 'Device Updater 1.7.0' (DeviceUpdater_170_PC.zip) bei "
                     "Native Instruments herunter und lege die Datei in 'Downloads' oder neben dieses Programm.",
                     "NI's Device Updater not found. Download 'Device Updater 1.7.0' (DeviceUpdater_170_PC.zip) from "
                     "Native Instruments and put it in 'Downloads' or next to this program."),
    "updater_ok": ("NI-Firmware 0x000B aus %s gelesen, %s gebaut und geprüft.",
                   "NI firmware 0x000B read from %s, %s built and verified."),
    "mode_enter": ("F1 startet in den Update-Modus ...", "F1 restarts into update mode ..."),
    "mode_exit": ("F1 startet neu ...", "F1 restarts ..."),
    "no_dfu": ("Der F1 kam nicht im Update-Modus zurück. USB kurz abziehen und erneut versuchen.",
               "The F1 did not come back in update mode. Unplug USB briefly and try again."),
    "no_run": ("Der F1 startet nicht normal. USB kurz abziehen und wieder anstecken.",
               "The F1 does not start normally. Unplug USB briefly and plug it in again."),
    "reading": ("Lese die Firmware im F1 (Durchgang %d) ...", "Reading the firmware in the F1 (pass %d) ..."),
    "read_diff": ("Zwei Lesedurchgänge lieferten Verschiedenes. USB-Kabel prüfen, kein Hub.",
                  "Two read passes differ. Check the USB cable, no hub."),
    "backup_saved": ("Backup gespeichert: %s", "Backup saved: %s"),
    "backup_same": ("Backup schon vorhanden: %s", "Backup already exists: %s"),
    "backup_none": ("Im F1 ist keine Update-Kopie: es läuft NIs Werks-Firmware. Die bleibt immer im F1 und wird nie "
                    "beschrieben, ein Backup ist nicht nötig.",
                    "The F1 holds no update copy: NI's factory firmware is running. It always stays in the F1 and is "
                    "never written, so no backup is needed."),
    "k_werk": ("NIs Werks-Firmware (keine Update-Kopie)", "NI factory firmware (no update copy)"),
    "k_ni": ("NIs Firmware 0x000B (Update-Kopie)", "NI firmware 0x000B (update copy)"),
    "k_ziel": ("%s (Standardbelegung)", "%s (default mapping)"),
    "k_belegung": ("%s mit eigener Belegung \"%s\"", "%s with your own mapping \"%s\""),
    "k_aelter": ("ältere Testfassung (%s)", "older test build (%s)"),
    "k_unbekannt": ("unbekannte Firmware (SHA-256 %s...)", "unknown firmware (SHA-256 %s...)"),
    "fw_is": ("Im F1: %s", "In the F1: %s"),
    "v_ok": ("Der F1 ist geeignet. %s kann installiert werden.", "The F1 is suitable. %s can be installed."),
    "v_done": ("%s ist schon installiert.", "%s is already installed."),
    "v_mapping": ("%s ist installiert, mit deiner eigenen Belegung. Neu installieren setzt die Standardbelegung "
                  "(deine Belegung ist im Backup und in Re:Edit).",
                  "%s is installed with your own mapping. Installing again sets the default mapping "
                  "(your mapping is in the backup and in Re:Edit)."),
    "v_no": ("Diese Firmware ist unbekannt. Es wird nichts geschrieben. Zurück zu NIs Werks-Firmware geht über "
             "'Wiederherstellen'.",
             "This firmware is unknown. Nothing will be written. 'Restore' returns to NI's factory firmware."),
    "warn": ("Während des Schreibens (etwa 20 Sekunden) das USB-Kabel nicht trennen.",
             "Do not unplug the USB cable while writing (about 20 seconds)."),
    "yes_word": ("JA", "YES"),
    "confirm": ("Jetzt schreiben? %s eintippen: ", "Write now? Type %s: "),
    "confirm_mapping": ("Deine eigene Belegung im F1 wird durch die Standardbelegung ersetzt. Weiter? %s eintippen: ",
                        "Your own mapping in the F1 will be replaced by the default mapping. Continue? Type %s: "),
    "disclaimer_ask": ("Zum Fortfahren %s eintippen: ", "Type %s to continue: "),
    "writing": ("Schreibe %d Byte ...", "Writing %d bytes ..."),
    "progress": ("\r  %3d %%", "\r  %3d %%"),
    "verify": ("Lese zur Kontrolle zurück ...", "Reading back for verification ..."),
    "verify_ok": ("Kontrolle: identisch.", "Verification: identical."),
    "verify_bad": ("Kontrolle: ABWEICHUNG.", "Verification: MISMATCH."),
    "auto_restore": ("Spiele automatisch den vorherigen Stand zurück ...", "Restoring the previous state automatically ..."),
    "restore_ok": ("Vorheriger Stand wiederhergestellt.", "Previous state restored."),
    "restore_bad": ("Wiederherstellen fehlgeschlagen. Backup: %s. NIs Werks-Firmware bleibt immer im F1: "
                    "'Wiederherstellen' -> 'Werks-Firmware'.",
                    "Restore failed. Backup: %s. NI's factory firmware always stays in the F1: "
                    "'Restore' -> 'factory firmware'."),
    "done": ("Fertig. %s läuft. Der F1 ist jetzt ein USB-MIDI-Gerät (auch am iPad). Belegung ändern: Re:Edit.",
             "Done. %s is running. The F1 is now a USB MIDI device (also on the iPad). Change the mapping: Re:Edit."),
    "done_win": ("Windows: Taucht der MIDI-Port nicht auf, F1 kurz abziehen oder den Dienst 'midisrv' neu starten.",
                 "Windows: if the MIDI port does not show up, unplug the F1 briefly or restart the 'midisrv' service."),
    "done_mac": ("macOS: Der F1 erscheint als MIDI-Gerät in 'Audio-MIDI-Setup'. Fehlt er, F1 kurz abziehen.",
                 "macOS: the F1 shows up as a MIDI device in 'Audio MIDI Setup'. If it is missing, unplug the F1 "
                 "briefly."),
    "pick_restore": ("\n  w  NIs Werks-Firmware (Update-Kopie löschen)\n%s\nAuswahl: ",
                     "\n  w  NI factory firmware (delete update copy)\n%s\nChoice: "),
    "no_backups": ("(keine Backups in %s)", "(no backups in %s)"),
    "backup_bad": ("Backup-Datei ist beschädigt oder unbekannt: %s", "Backup file is damaged or unknown: %s"),
    "same_already": ("Diese Firmware ist schon im F1.", "This firmware is already in the F1."),
    "reverting": ("Lösche die Update-Kopie (NIs Werks-Firmware wird aktiv) ...",
                  "Deleting the update copy (NI's factory firmware becomes active) ..."),
    "revert_ok": ("NIs Werks-Firmware läuft wieder.", "NI's factory firmware is running again."),
    "revert_bad": ("Die Update-Kopie ist noch da. USB kurz abziehen und erneut versuchen.",
                   "The update copy is still there. Unplug USB briefly and try again."),
}

DISCLAIMER = """
==============================================================================
  PLEASE READ BEFORE FLASHING
==============================================================================
  Re:Connect F1 is a private, non-commercial hobby project. Its only purpose
  is to keep old but good hardware - the Traktor Kontrol F1 - in use with
  today's devices such as the iPad, as a freely mappable USB MIDI controller.

  - It is not affiliated with, endorsed or supported by Native Instruments.
  - There is no commercial background. Nothing is sold, nothing is offered
    as a product or service.
  - There is NO WARRANTY of any kind. You use this software and firmware
    entirely at your own risk. Nobody accepts any liability for damage to
    your device, loss of data or any other consequence.
  - Flashing a modified firmware can, in rare cases, leave a device unusable.

  If you do not know what you need this firmware for, do NOT install it.
==============================================================================
"""
DISCLAIMER_DE = """
==============================================================================
  BITTE VOR DEM AUFSPIELEN LESEN
==============================================================================
  Re:Connect F1 ist ein privates, nicht kommerzielles Hobbyprojekt. Sein
  einziger Zweck ist, alte, aber gute Hardware - den Traktor Kontrol F1 - mit
  heutigen Geräten wie dem iPad weiter nutzen zu können, als frei belegbaren
  USB-MIDI-Controller.

  - Es steht in keiner Verbindung zu Native Instruments und wird von Native
    Instruments weder unterstützt noch empfohlen.
  - Es gibt keinen kommerziellen Hintergrund. Es wird nichts verkauft und
    nichts als Produkt oder Dienstleistung angeboten.
  - Es gibt KEINE GEWÄHRLEISTUNG irgendeiner Art. Du benutzt diese Software
    und Firmware vollständig auf eigene Gefahr. Niemand übernimmt eine Haftung
    für Schäden am Gerät, Datenverlust oder andere Folgen.
  - Das Aufspielen einer veränderten Firmware kann in seltenen Fällen ein
    Gerät unbrauchbar machen.

  Wenn du nicht weißt, wofür du diese Firmware brauchst, installiere sie NICHT.
==============================================================================
"""
DISCLAIMER_WORD = "I UNDERSTAND"
LANG = 0


def t(key, *a):
    s = T[key][LANG]
    return s % a if a else s


def say(key, *a):
    print(t(key, *a), flush=True)


def disclaimer_text():
    return DISCLAIMER_DE if LANG == 0 else DISCLAIMER


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


class F1Error(Exception):
    pass


# --------------------------------------------------------------------------------------------- Dateien
def find_file(name):
    for d in _here() + [os.path.join(_SRC, "firmware")]:
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
    return None


def load_intro_frames():
    """intro.frames (installer/make_intro_frames.py): b"F1FRAMES", Anzahl, Bilddauer in ms, dann je Bild Laenge + PNG.
    Rueckgabe (Liste PNG-Bytes, ms) oder None (fehlt/kaputt -> der Installer zeigt die eingebaute Animation)."""
    p = find_file("intro.frames")
    if not p:
        return None
    try:
        with open(p, "rb") as fh:
            raw = fh.read()
        if raw[:8] != b"F1FRAMES":
            return None
        n, ms = struct.unpack_from("<II", raw, 8)
        o, out = 16, []
        for _ in range(n):
            ln = struct.unpack_from("<I", raw, o)[0]
            o += 4
            out.append(raw[o:o + ln])
            o += ln
        return (out, max(20, ms)) if out else None
    except (OSError, struct.error):
        return None


MAC_APP_PATTERNS = ("Device*Updater*.app", os.path.join("Device*Updater*", "Device*Updater*.app"))


def default_updater_places():
    """Wo NIs Device Updater (vom Nutzer selbst geladen) ueblicherweise liegt. Es wird nur gelesen.
    Auf dem Mac auch die Programmfassung (Device Updater.app, z. B. aus der geoeffneten DMG unter /Volumes)."""
    home = os.path.expanduser("~")
    out = []
    dirs = _here() + [os.getcwd(), os.path.join(home, "Downloads"), os.path.join(home, "Desktop")]
    if sys.platform == "darwin":
        dirs += ["/Applications", os.path.join("/Applications", "Native Instruments")] + glob.glob("/Volumes/*")
    for d in dirs:
        for pat in ("DeviceUpdater*.zip", "Device*Updater*.zip", "DeviceUpdater.exe",
                    os.path.join("DeviceUpdater*", "DeviceUpdater.exe"),
                    os.path.join("DeviceUpdater*", "*", "DeviceUpdater.exe")):
            for p in sorted(glob.glob(os.path.join(d, pat))):
                if p not in out and os.path.isfile(p):
                    out.append(p)
        if sys.platform == "darwin":
            for pat in MAC_APP_PATTERNS:
                for p in sorted(glob.glob(os.path.join(d, pat))):
                    if p not in out and os.path.isdir(p):
                        out.append(p)
    return out[:12]


def load_updater(path, max_files=4000, min_size=50000, max_size=256 << 20):
    """NI-Original aus Datei (ZIP/EXE/Image, aus_ni_firmware.load_source) oder Ordner (z. B. Device Updater.app):
    im Ordner werden alle Dateien > 50 KB nach dem F1-Image durchsucht. Nur lesen."""
    if not os.path.isdir(path):
        return aus_ni_firmware.load_source(path)
    n = 0
    for root, _dirs, files in os.walk(path):
        for f in sorted(files):
            p = os.path.join(root, f)
            try:
                size = os.path.getsize(p)
            except OSError:
                continue
            if size <= min_size or size > max_size or os.path.islink(p):
                continue
            n += 1
            if n > max_files:
                break
            raw = aus_ni_firmware.find_f1_image(_read(p))
            if raw is not None:
                return image.pad_to_file(raw)
    raise ValueError("Kein F1-Image (17CC:1120) in %s gefunden." % os.path.basename(path.rstrip("/\\")))


def default_backup_dir():
    return os.path.join(paths.documents_dir(), "ReConnect-F1-Backup")


def device_opener():
    """Steuer-Schnittstelle des F1 oeffnen: Windows ueber kf1usb, sonst libusb (f1/transport.py). None = kein F1."""
    prob = transport.problem()
    if prob:
        raise F1Error(prob)
    return transport.open_control()[0]


winio_opener = device_opener        # alter Name (GUI/Tests)


def nodev_text():
    prob = transport.problem()
    if prob:
        return prob
    return t("nodev") if transport.is_windows() else t("nodev_usb")


# --------------------------------------------------------------------------------------------- Installer
class Installer:
    def __init__(self, opener=device_opener, backup_dir=None, ask=input, sleep=time.sleep, poll=1.0):
        self.opener, self.ask, self.sleep, self.poll = opener, ask, sleep, poll
        self.backup_dir = backup_dir or default_backup_dir()
        self.on_progress = None                     # GUI: Fortschritt 0..100
        self.last_backup = None
        self.orig = self.target = None
        self.updater_path = os.environ.get(UPDATER_ENV) or None
        p = find_file(PATCH_NAME)
        if not p:
            raise F1Error("%s fehlt neben dem Programm / missing next to the program" % PATCH_NAME)
        self.patch = aus_ni_firmware.load_patch(p)
        self.target_sha = self.patch["ergebnis_sha256"]

    # --- Firmware aus NIs Device Updater bauen (kein Geraet)
    def prepare(self, path=None):
        cands = [path] if path else ([self.updater_path] if self.updater_path else default_updater_places())
        errs = []
        for c in cands:
            try:
                self.orig = load_updater(c)
                self.target = aus_ni_firmware.apply_patch(self.orig, self.patch)
            except (OSError, ValueError, KeyError) as e:
                errs.append("%s: %s" % (os.path.basename(c), e))
                continue
            self.updater_path = c
            say("updater_ok", os.path.basename(c), PRODUCT)
            self.write_base()
            return True
        raise F1Error(t("updater_none") + ("\n" + "\n".join(errs) if errs else ""))

    def write_base(self):
        """Re:Edit-Basis (Standardbelegung) in den Datenordner legen, falls sie fehlt oder nicht passt.
        Geschrieben wird nur ein Image mit genau der SHA-256 aus der Patch-Datei. Fehler stoppen nichts."""
        if self.target is None or known.sha256(self.target) != self.patch.get("ergebnis_sha256") \
                or known.sha256(self.target) != self.target_sha:
            return None
        p = paths.base_image_path()
        try:
            if os.path.isfile(p) and _read(p) == self.target:
                return p
            os.makedirs(os.path.dirname(p), exist_ok=True)
            tmp = p + ".neu"
            with open(tmp, "wb") as fh:
                fh.write(self.target)
            if _read(tmp) != self.target:
                os.remove(tmp)
                raise OSError("Kontrolle nach dem Schreiben fehlgeschlagen")
            os.replace(tmp, p)
        except OSError as e:
            say("base_fail", e)
            return None
        say("base_saved", p)
        return p

    def known_list(self, extra=()):
        kn = known.original_only()
        kn[self.target_sha] = {"name": PRODUCT, "rolle": "stufe4"}
        for raw in extra:
            kn[known.sha256(raw)] = {"name": "Backup", "rolle": "backup"}
        return kn

    # --- Geraet
    def _with(self, fn):
        tr = self.opener()
        if tr is None:
            raise F1Error(nodev_text())
        with tr:
            return fn(dfu.Device(tr, sleep=self.sleep, log=lambda m: print(m, flush=True)))

    def mode(self):
        try:
            return self._with(lambda d: "dfu" if d.info().in_dfu else "run")
        except (F1Error, dfu.DfuError, OSError):
            return None

    def wait_mode(self, want, seconds=45):
        for _ in range(int(seconds / self.poll) + 1):
            m = self.mode()
            if m is not None and (want is None or m == want):
                return m
            self.sleep(self.poll)
        return None

    def ensure_dfu(self):
        m = self.mode()
        if m is None:
            raise F1Error(nodev_text())
        for _ in range(2):                          # nach REVERT kommt der F1 beim ersten ENTER im Laufzeitmodus
            if m == "dfu":
                break
            say("mode_enter")
            self._with(lambda d: d.enter_dfu())
            self.sleep(2 * self.poll)
            m = self.wait_mode(None)
        if m != "dfu":
            raise F1Error(t("no_dfu"))
        st = self._with(lambda d: d.status())
        if st.status != 0 or st.state == dfu.DFU_ERROR:
            self._with(lambda d: d.clear_status())

    def to_runtime(self):
        for _ in range(3):                          # nach einem Download kommt der F1 beim ersten EXIT im DFU-Modus
            if self.mode() == "run":
                return True
            say("mode_exit")
            try:
                self._with(lambda d: d.exit_dfu())
            except (dfu.DfuError, F1Error, OSError):
                pass
            self.sleep(2 * self.poll)
            if self.wait_mode(None) == "run":
                return True
        raise F1Error(t("no_run"))

    def _upload(self):
        data = self._with(lambda d: d.upload())
        if data and len(data) < image.F1_FILE_LENGTH:
            try:
                data = image.pad_to_file(data)
            except ValueError:
                pass
        return data

    def read_copy(self, passes=2):
        """Update-Kopie lesen (b"" = keine, NIs Werks-Firmware laeuft). Der F1 bleibt im Update-Modus."""
        self.ensure_dfu()
        got = []
        for n in range(passes):
            say("reading", n + 1)
            got.append(self._upload())
        if any(g != got[0] for g in got):
            raise F1Error(t("read_diff"))
        return got[0]

    # --- Erkennen
    def classify(self, img):
        """(Art, Text). Art: werk | ni | ziel | belegung | aelter | unbekannt"""
        if not img:
            return "werk", t("k_werk")
        sha = known.sha256(img)
        if sha == known.ORIGINAL_SHA256:
            return "ni", t("k_ni")
        if sha == self.target_sha:
            return "ziel", t("k_ziel", PRODUCT)
        if sha in OLDER:
            return "aelter", t("k_aelter", OLDER[sha])
        if self.target is not None:
            try:
                if f1cfg.same_except_table(self.target, img):
                    name = f1cfg.decode(f1cfg.read_table(img)).get("name", "")
                    return "belegung", t("k_belegung", PRODUCT, name)
            except Exception:                       # noqa: BLE001 - alles Unlesbare ist "unbekannt"
                pass
        return "unbekannt", t("k_unbekannt", sha[:16])

    # --- Backup
    def save_backup(self, img):
        if not img:
            say("backup_none")
            self.last_backup = None
            return None
        os.makedirs(self.backup_dir, exist_ok=True)
        sha = known.sha256(img)
        for p in glob.glob(os.path.join(self.backup_dir, "*_%s.f1backup" % sha[:12])):
            with open(p, "rb") as fh:
                if fh.read() == img:
                    say("backup_same", p)
                    self.last_backup = p
                    return p
        path = os.path.join(self.backup_dir, "F1_%s_%s.f1backup" % (
            datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S"), sha[:12]))
        with open(path, "wb") as fh:
            fh.write(img)
        with open(path, "rb") as fh:
            if fh.read() != img:
                raise F1Error("backup file could not be written correctly")
        with open(path + ".txt", "w", encoding="utf-8") as fh:
            fh.write("Traktor Kontrol F1 firmware backup (update copy)\nsha256 %s\nbytes %d\ncontent %s\n"
                     % (sha, len(img), self.classify(img)[1]))
        say("backup_saved", path)
        self.last_backup = path
        return path

    # --- Pruefen
    def check(self, stay=False):
        """Liest, sichert, erkennt. Schreibt nichts. Rueckgabe (Art, Text, Abbild)."""
        if self.target is None:
            self.prepare()
        img = self.read_copy()
        try:
            self.save_backup(img)
        finally:
            if not stay:
                self.to_runtime()
        kind, text = self.classify(img)
        say("fw_is", text)
        if kind == "ziel":
            say("v_done", PRODUCT)
        elif kind == "belegung":
            say("v_mapping", PRODUCT)
        elif kind == "unbekannt":
            say("v_no")
        else:
            say("v_ok", PRODUCT)
        return kind, text, img

    def backup(self):
        try:
            return self.save_backup(self.read_copy())
        finally:
            self.to_runtime()

    # --- Schreiben
    def write(self, raw, kn):
        self.ensure_dfu()
        say("writing", len(raw))

        def prog(n, total):
            pct = n * 100 // total
            if self.on_progress:
                self.on_progress(pct)
            elif n % 64 == 0 or n == total:
                sys.stdout.write(t("progress", pct))
                sys.stdout.flush()
        self._with(lambda d: d.download(raw, allow_write=True, known=kn, progress=prog))
        if not self.on_progress:
            print()

    def write_and_verify(self, raw, kn):
        self.write(raw, kn)
        say("mode_exit")
        try:
            self._with(lambda d: d.exit_dfu())
        except (dfu.DfuError, OSError):
            pass
        self.sleep(2 * self.poll)
        if self.wait_mode(None) is None:
            raise F1Error(t("no_run"))
        say("verify")
        back = self.read_copy(passes=1)
        self.to_runtime()
        good = back == raw
        say("verify_ok" if good else "verify_bad")
        return good

    def revert(self):
        """NIs Werks-Firmware: Update-Kopie loeschen (das Werks-Image wird nie beschrieben), dann kontrollieren."""
        self.ensure_dfu()
        say("reverting")
        self._with(lambda d: d.revert_factory(allow_write=True))
        self.to_runtime()
        left = self.read_copy(passes=1)
        self.to_runtime()
        say("revert_ok" if not left else "revert_bad")
        return not left

    def _ask(self, prompt, key):
        f = self.ask
        return f(prompt, key) if getattr(f, "keyed", False) else f(prompt)

    def accept_disclaimer(self):
        if not getattr(self.ask, "keyed", False):   # im Fenster steht der Hinweis schon auf einer eigenen Seite
            print(disclaimer_text())
        a = self._ask(t("disclaimer_ask", DISCLAIMER_WORD), "disclaimer")
        return " ".join(a.strip().upper().split()) == DISCLAIMER_WORD

    def confirm(self, key="confirm"):
        print(t("warn"))
        return self._ask(t(key, t("yes_word")), key).strip().upper() == t("yes_word")

    def install(self, expect_kind=None):
        kind, _text, img = self.check(stay=True)
        if kind == "ziel" or kind == "unbekannt" or (expect_kind is not None and kind != expect_kind):
            self.to_runtime()
            return kind == "ziel"
        if img and (not self.last_backup or _read(self.last_backup) != img):
            self.to_runtime()
            raise F1Error("no valid backup - nothing written")
        if not self.accept_disclaimer() or (kind == "belegung" and not self.confirm("confirm_mapping")) \
                or not self.confirm():
            self.to_runtime()
            say("cancel")
            return False
        try:
            good = self.write_and_verify(self.target, self.known_list())
        except (F1Error, dfu.DfuError, OSError) as e:
            say("err", e)
            good = False
        if good:
            say("done", PRODUCT)
            if sys.platform == "win32":
                say("done_win")
            elif sys.platform == "darwin":
                say("done_mac")
            return True
        say("auto_restore")
        try:
            ok = self.write_and_verify(img, self.known_list([img])) if img else self.revert()
            if ok:
                say("restore_ok")
                return False
        except (F1Error, dfu.DfuError, OSError) as e:
            say("err", e)
        say("restore_bad", self.last_backup or "-")
        return False

    # --- Wiederherstellen
    def backups(self):
        return sorted(glob.glob(os.path.join(self.backup_dir, "*.f1backup")))

    def restore(self, which=None):
        """which: "werk" | Pfad einer .f1backup-Datei | None (fragen)."""
        if self.target is None:
            try:
                self.prepare()
            except F1Error:
                pass                                # ohne Updater: nur NI/aeltere Backups erkennbar
        if which is None:
            files = self.backups()
            lines = "\n".join("  %d  %s  (%s)" % (i + 1, os.path.basename(p), self.classify(_read(p))[1])
                              for i, p in enumerate(files)) or "  " + t("no_backups", self.backup_dir)
            a = self._ask(t("pick_restore", lines), "pick").strip().lower()
            if a == "w":
                which = "werk"
            elif a.isdigit() and 1 <= int(a) <= len(files):
                which = files[int(a) - 1]
            else:
                say("cancel")
                return False
        if which == "werk":
            if not self.confirm():
                say("cancel")
                return False
            self.backup()                           # auch der Stand vor dem Loeschen wird gesichert
            return self.revert()
        img = _read(which)
        kind, text = self.classify(img)
        if kind not in KNOWN_KINDS or image.transfer_problems(img):
            say("backup_bad", text)
            return False
        current = self.read_copy()
        if current == img:
            self.to_runtime()
            say("same_already")
            return True
        self.save_backup(current)
        if not self.confirm():
            self.to_runtime()
            say("cancel")
            return False
        return self.write_and_verify(img, self.known_list([img]))


# --------------------------------------------------------------------------------------------- Start
def install_reedit(target=None, skip_missing=False):
    """Re:Edit aus dem Installer auf den Rechner legen (reedit_install.py). skip_missing: im Quellbetrieb still."""
    import reedit_install
    if skip_missing and not reedit_install.payload():
        return True
    ok, _path, lines = reedit_install.install(LANG, target)
    for ln in lines:
        print(ln)
    return ok


def main(argv=None, opener=None, ask=input):
    global LANG
    argv = list(sys.argv[1:] if argv is None else argv)
    lang = (locale.getlocale()[0] or os.environ.get("LANG") or "en").lower()
    backup_dir, updater, reedit_dir, interactive = None, None, None, False
    intro = opener is None and "--no-intro" not in argv
    if "--no-intro" in argv:
        argv.remove("--no-intro")
    cli = "--cli" in argv or opener is not None
    if "--cli" in argv:
        argv.remove("--cli")
    for opt in ("--lang", "--backup-dir", "--updater", "--reedit-dir"):
        if opt in argv:
            i = argv.index(opt)
            val = argv[i + 1]
            del argv[i:i + 2]
            if opt == "--lang":
                lang = val
            elif opt == "--backup-dir":
                backup_dir = val
            elif opt == "--reedit-dir":
                reedit_dir = val
            else:
                updater = val
    LANG = 0 if lang.startswith(("de", "german")) else 1
    if not argv and not cli:
        try:
            import reconnect_f1_gui
        except Exception:                           # noqa: BLE001
            reconnect_f1_gui = None
        if reconnect_f1_gui is not None and reconnect_f1_gui.available():
            return reconnect_f1_gui.run(sys.modules[__name__], backup_dir, updater, intro)
    say("title", PRODUCT, VERSION)
    if argv and argv[0] == "reedit":                # nur Re:Edit einrichten (kein F1, keine NI-Datei noetig)
        return 0 if install_reedit(reedit_dir) else 1
    if not transport.is_windows() and opener is None:
        say("mac_note")
    ok = False
    try:
        inst = Installer(opener or device_opener, backup_dir, ask)
        if updater:
            inst.updater_path = updater
        cmd = argv[0] if argv else None
        if cmd is None:
            interactive = True
            while True:
                print(t("menu", PRODUCT))
                c = ask(t("choice")).strip()
                try:
                    if c == "1":
                        inst.check()
                    elif c == "2":
                        inst.backup()
                    elif c == "3":
                        if inst.install() is True and opener is None:
                            install_reedit(reedit_dir, skip_missing=True)
                    elif c == "4":
                        inst.restore()
                    elif c == "5":
                        ok = True
                        break
                except (F1Error, dfu.DfuError, OSError) as e:
                    say("err", e)
        elif cmd == "check":
            ok = inst.check()[0] != "unbekannt"
        elif cmd == "backup":
            inst.backup()
            ok = True
        elif cmd == "install":
            ok = inst.install()
            if ok is True and opener is None:
                install_reedit(reedit_dir, skip_missing=True)
        elif cmd == "restore":
            ok = inst.restore(argv[1] if len(argv) > 1 else None)
        else:
            print(__doc__)
    except (F1Error, dfu.DfuError, OSError) as e:
        say("err", e)
    except (KeyboardInterrupt, EOFError):
        print()
    if interactive or (getattr(sys, "frozen", False) and not argv):
        try:
            ask(t("enter"))
        except (KeyboardInterrupt, EOFError):
            pass
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
