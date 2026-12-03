"""Re:Edit - grafischer MIDI-Editor fuer den Traktor Kontrol F1 (MK1) mit Custom-Firmware Stufe 4.

  python -I tools/reedit/reedit.py            startet den Editor im eigenen Fenster (Chrome/Edge im App-Modus)
  python -I tools/reedit/reedit.py --browser  im normalen Browser;  --kein-browser  nur Server;  --port N
  ReEdit.exe (Windows) / Re-Edit.app (macOS)  dasselbe als fertiges Programm (Starter reedit_start.py)

Laeuft auf Windows und macOS (Python-Standardbibliothek; Flashen auf dem Mac zusaetzlich pyusb + libusb). Der Editor
selbst ist eine lokale Webseite (ui/); fuer den Live-Test braucht er einen Browser mit Web MIDI (Chrome, Edge, Opera;
Safari kann es nicht).

Ressourcen (ui/, vorlagen/, f1dfu, aus_ni_firmware, Patch-Datei) liegen relativ zu dieser Datei (ROOT = zwei Ebenen
hoeher). Alles Erzeugte (Basis-Image, work/reedit/...) liegt im Datenordner f1.paths.data_root(): aus den Quellen der
Projektordner, als fertiges Programm Dokumente/ReConnect-F1 (Umgebungsvariable F1_RECONNECT_DATA ueberschreibt).

Was der Server macht:
  * Belegung (JSON) pruefen und in die Tabelle umrechnen (f1cfg.py)
  * Basis-Firmware einrichten: fehlt das gepruefte Stufe-4-Image, sucht Re:Edit NIs Device Updater (Downloads,
    Schreibtisch, neben dem Programm) oder nimmt die Datei per Upload aus der Oberflaeche und baut daraus mit
    tools/f1_patch/aus_ni_firmware.py + firmware/reedit_stufe4.patch.json die Basis (Hash aus der Whitelist)
  * Firmware-Datei erzeugen: Basis + Tabelle -> neue .bin (nur die Tabelle und das Pruefwort aendern sich)
  * Belegung aus einer Firmware-Datei lesen
  * Flashen (ueber tools/f1dfu/f1dfu.py; Windows: NIs Treiber kf1usb, macOS/Linux: libusb ueber pyusb,
    experimentell): pruefen -> enter -> download -> exit -> Kontroll-Upload mit Hash-Vergleich -> exit.
Der Server hoert nur auf 127.0.0.1.

Sprache: Die Oberflaeche schickt bei jeder Anfrage "X-ReEdit-Lang: de|en" (fehlt er: de). Alle Texte, die an die
Oberflaeche gehen (fehler, Meldungen zur Basis-Firmware, flashen_grund, Protokoll der Flash-/Lese-Vorgaenge), kommen
in dieser Sprache; ein Flash-/Lese-Vorgang merkt sich die Sprache beim Start. Rohe f1dfu-Ausgabe bleibt unuebersetzt.
Kennungen (state, step, basis_suche) bleiben deutsch und unveraendert.
"""
import argparse
import datetime
import glob
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))                     # Projektordner bzw. <RES> im fertigen Programm
for _p in (os.path.join(ROOT, "tools", "f1dfu"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import f1cfg  # noqa: E402
from f1 import known, paths  # noqa: E402

UI = os.path.join(HERE, "ui")
PRESETS = os.path.join(HERE, "vorlagen")
BASE_REL = paths.BASE_REL
F1DFU = os.path.join(ROOT, "tools", "f1dfu", "f1dfu.py")
F1PATCH_DIR = os.path.join(ROOT, "tools", "f1_patch")
PATCH_FILE = os.path.join(ROOT, "firmware", "reedit_stufe4.patch.json")
MAX_UPLOAD = 300 * 1024 * 1024        # Device Updater (ZIP/EXE) hochladen: hoechstens 300 MB
VERSION = "1.0"


def out_dir():
    """Ablage fuer im_f1.json, flash_*.bin, kontrolle_*.bin, gelesen_*.bin (im Datenordner)."""
    return paths.data_path("work", "reedit")


def im_f1_path():
    return os.path.join(out_dir(), "im_f1.json")


def inside(path, root):
    r = os.path.normcase(os.path.realpath(root))
    p = os.path.normcase(os.path.realpath(path))
    return p.startswith(r + os.sep)


# ------------------------------------------------------------------------------------------- Sprache
LANGS = ("de", "en")
Msg = f1cfg.Msg                     # Text deutsch (str), englische Fassung in .en


def lang_of(value):
    """Wert des Headers X-ReEdit-Lang -> "de" oder "en" (fehlt/unbekannt: "de")."""
    v = (value or "").strip().lower()
    return "en" if v.startswith("en") else "de"


def tr(lang, de, en):
    return en if lang == "en" else de


class ReEditError(f1cfg.CfgError):
    """Zweisprachiger Fehler des Servers (ValueError; str(e) deutsch, e.text(lang))."""


# deutsche Meldungen anderer Module (aus_ni_firmware, f1.image) -> Englisch; Unbekanntes bleibt deutsch
_EXT = [
    (r"Kein F1-Image \(17CC:1120\) in (.*) gefunden\. Benoetigt wird NIs Device Updater \(z\. B\. 1\.7\.0 oder "
     r"1\.2\.0, Windows oder Mac\)\.",
     r"No F1 image (17CC:1120) found in \1. You need NI's Device Updater (e.g. 1.7.0 or 1.2.0, Windows or Mac)."),
    (r"Das gefundene F1-Image ist nicht NIs Firmware 0x000B \(SHA-256 (\w+)\)\.",
     r"The F1 image found is not NI's firmware 0x000B (SHA-256 \1)."),
    (r"Ergebnis stimmt nicht \(SHA-256 (\w+)\)\.", r"Result does not match (SHA-256 \1)."),
    (r"Ergebnis ist kein sendbares F1-Image: (.*)", r"Result is not a sendable F1 image: \1"),
    (r"zu kurz fuer einen Image-Kopf", r"too short for an image header"),
    (r"Datei hat nur (\d+) Byte", r"File has only \1 bytes"),
    (r"Datei hat (\d+) Byte, Image laut Kopf (\d+)", r"File has \1 bytes, image according to header \2"),
    (r"Tag (\w+) statt (\w+)", r"Tag \1 instead of \2"),
]


# Namen aus tools/f1dfu/known_images.json (die Whitelist bleibt unveraendert) -> Englisch fuer die Oberflaeche
_BASE_NAME_EN = {
    "F1 Stufe 4 (Re:Edit-Basis, Tabellenformat 2 mit Pad-Baenken, Startanimation als eigener Blob): frei belegbar, "
    "SHIFT-Ebene, Umschalter, lokale LEDs; Standardbelegung = Stufe 2/3":
    "F1 stage 4 (Re:Edit base, table format 2 with pad banks, start animation as its own blob): freely mappable, "
    "SHIFT layer, toggles, local LEDs; default mapping = stage 2/3",
}


def base_name(name, lang):
    """Name eines Whitelist-Eintrags in der Sprache lang (unbekannte Namen bleiben, wie sie sind)."""
    return _BASE_NAME_EN.get(name, name) if lang == "en" else name


def ext_text(text, lang):
    """Bekannte deutsche Meldung eines anderen Moduls uebersetzen; Unbekanntes bleibt, wie es ist."""
    text = str(text)
    if lang != "en":
        return text
    for pat, repl in _EXT:
        m = re.fullmatch(pat, text, re.S)
        if m:
            return m.expand(repl)
    return text


def err_text(e, lang):
    """Text einer Ausnahme in der Sprache lang (zweisprachige Fehler direkt, sonst bekannte Texte uebersetzen)."""
    if isinstance(e, f1cfg.CfgError):
        return e.text(lang)
    return ext_text(e, lang)


def msg_text(m, lang):
    return m.text(lang) if isinstance(m, Msg) else str(m)


MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".svg": "image/svg+xml", ".json": "application/json; charset=utf-8", ".png": "image/png", ".ico": "image/x-icon"}


# ------------------------------------------------------------------------------------------- Basis-Image
def base_image(lang="de"):
    """(bytes, Eintrag) des geprueften Stufe-4-Images oder (None, Grund in der Sprache lang)."""
    try:
        kn = known.load()
    except known.KnownListError as e:
        return None, tr(lang, "Whitelist kaputt: %s" % e, "Whitelist broken: %s" % e)
    entries = [(h, e) for h, e in kn.items() if e.get("rolle") == "stufe4" and e.get("datei")]
    if not entries:
        return None, tr(lang, "Kein Stufe-4-Image in tools/f1dfu/known_images.json eingetragen.",
                        "No stage 4 image listed in tools/f1dfu/known_images.json.")
    for h, e in entries:
        path = base_path_for(e)
        if not os.path.exists(path):
            continue
        with open(path, "rb") as fh:
            raw = fh.read()
        if known.sha256(raw) == h:
            return raw, dict(e, sha256=h)
    return None, tr(lang, "Die Basis-Firmware fehlt noch oder passt nicht zur Whitelist (%s). Re:Edit baut sie aus NIs "
                          "kostenlosem Device Updater 1.7.0 (DeviceUpdater_170_PC.zip)." % paths.base_image_path(),
                    "The base firmware is still missing or does not match the whitelist (%s). Re:Edit builds it from "
                    "NI's free Device Updater 1.7.0 (DeviceUpdater_170_PC.zip)." % paths.base_image_path())


def base_path_for(entry):
    """Pfad des Basis-Images eines Whitelist-Eintrags; relative Angaben gelten relativ zum Datenordner."""
    return os.path.join(paths.data_root(), *entry["datei"].replace("\\", "/").split("/"))


# ------------------------------------------------------------------------------------------- Basis einrichten
def _aus_ni():
    if F1PATCH_DIR not in sys.path:
        sys.path.insert(0, F1PATCH_DIR)
    import aus_ni_firmware
    return aus_ni_firmware


def _write_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".neu"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def build_base_from(src):
    """Baut die Basis-Firmware aus einer Datei von NIs Device Updater (ZIP, DeviceUpdater.exe oder F1-Image).

    Nur wenn das Ergebnis als Stufe-4-Basis in der Whitelist steht, wird es in den Datenordner geschrieben
    (dazu NIs Original als Rueckweg, falls noch nicht vorhanden). Rueckgabe: Name aus der Whitelist.
    ValueError/OSError/KeyError, wenn die Datei nicht passt; dann wird nichts geschrieben."""
    mod = _aus_ni()
    orig, out = mod.build_from(src, PATCH_FILE)
    kn = known.load()
    h = known.sha256(out)
    e = kn.get(h)
    if not e or e.get("rolle") != "stufe4" or not e.get("datei"):
        raise ReEditError("Ergebnis (SHA-256 %s) steht nicht als Stufe-4-Basis in der Whitelist." % h[:16],
                          "Result (SHA-256 %s) is not listed as stage 4 base in the whitelist." % h[:16])
    root = paths.data_root()
    target = base_path_for(e)
    orig_path = paths.data_path("work", "original", "f1_ni_original.bin")
    for p in (target, orig_path):
        if not inside(p, root):
            raise ReEditError("Ziel %s liegt nicht im Datenordner %s." % (p, root),
                              "Target %s is not inside the data folder %s." % (p, root))
    _write_atomic(target, out)
    if not os.path.exists(orig_path):
        _write_atomic(orig_path, orig)
    return e["name"]


def program_dirs():
    """Ordner 'neben dem Programm': Ordner der ReEdit.exe bzw. der Ordner, in dem Re-Edit.app liegt."""
    out = []
    if getattr(sys, "frozen", False):
        out.append(os.path.dirname(os.path.abspath(sys.executable)))
    d = HERE
    while True:
        if d.lower().endswith(".app"):
            out.append(os.path.dirname(d))
            break
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    if not paths.FROZEN:
        out.append(ROOT)
    return out


def updater_places(dirs=None):
    """Wo NIs Device Updater (vom Nutzer selbst geladen) liegen koennte. Es wird nur gelesen."""
    if dirs is None:
        home = os.path.expanduser("~")
        dirs = program_dirs() + [os.path.join(home, "Downloads"), os.path.join(home, "Desktop"), paths.data_root()]
    out = []
    for d in dirs:
        for pat in ("*Device*Updater*.zip", "DeviceUpdater*.exe",
                    os.path.join("DeviceUpdater*", "DeviceUpdater.exe"),
                    os.path.join("DeviceUpdater*", "*", "DeviceUpdater.exe")):
            for p in sorted(glob.glob(os.path.join(d, pat))):
                if p not in out and os.path.isfile(p):
                    out.append(p)
    return out[:12]


class BaseSetup:
    """Zustand der Basis-Einrichtung (automatische Suche beim Start bzw. Upload aus der Oberflaeche)."""
    lock = threading.Lock()
    state = "aus"              # aus | sucht | fertig | fehlt
    message = ""               # Msg (deutsch, englisch in .en) oder ""


def auto_build_base(places=None):
    """Fehlt die Basis, NIs Device Updater suchen und die Basis bauen. Rueckgabe True, wenn die Basis danach da ist."""
    if base_image()[0]:
        if BaseSetup.state == "sucht":
            BaseSetup.state, BaseSetup.message = "aus", ""
        return True
    try:
        known.load()
    except known.KnownListError as e:
        BaseSetup.state, BaseSetup.message = "fehlt", Msg("Whitelist kaputt: %s" % e, "Whitelist broken: %s" % e)
        return False                                   # kaputte Whitelist: nichts bauen
    if not BaseSetup.lock.acquire(blocking=False):
        return False
    try:
        BaseSetup.state, BaseSetup.message = "sucht", Msg("Suche NIs Device Updater ...",
                                                          "Searching for NI's Device Updater ...")
        cands = updater_places() if places is None else places
        errs = []
        for c in cands:
            try:
                name = build_base_from(c)
            except (OSError, ValueError, KeyError) as e:
                errs.append(Msg("%s: %s" % (os.path.basename(c), err_text(e, "de")),
                                "%s: %s" % (os.path.basename(c), err_text(e, "en"))))
                continue
            BaseSetup.state = "fertig"
            BaseSetup.message = Msg("Basis-Firmware aus %s eingerichtet (%s)." % (os.path.basename(c), name),
                                    "Base firmware set up from %s (%s)." % (os.path.basename(c), base_name(name, "en")))
            return True
        BaseSetup.state = "fehlt"
        BaseSetup.message = (Msg("Kein passender Device Updater gefunden.", "No suitable Device Updater found.")
                             if not errs else
                             Msg("Keine passende Datei gefunden: " + "; ".join(errs),
                                 "No suitable file found: " + "; ".join(x.en for x in errs)))
        return False
    finally:
        BaseSetup.lock.release()


def is_mac():
    return sys.platform == "darwin"


def windows():
    return sys.platform == "win32"


def _transport():
    """f1.transport (Geraetezugriff je System) oder None, falls in dieser Version noch nicht vorhanden."""
    try:
        from f1 import transport
        return transport
    except ImportError:
        return None


def can_flash(lang="de", lesen=False):
    """(moeglich, Grund in der Sprache lang). Windows: NIs Treiber kf1usb. macOS/Linux: libusb ueber pyusb
    (f1/transport.py, f1/usbio.py). lesen=True: Grund fuer 'Belegung aus dem F1 lesen' formuliert."""
    if windows():
        return True, ""
    where = tr(lang, "auf dem Mac" if is_mac() else "unter Linux", "on the Mac" if is_mac() else "on Linux")
    what = tr(lang, "Lesen aus dem F1" if lesen else "Flashen", "Reading from the F1" if lesen else "Writing to the F1")
    tport = _transport()
    if tport is None:
        return False, tr(lang, "%s %s fehlt in dieser Version (kein USB-Zugriff). Firmware-Datei erzeugen und unter "
                               "Windows flashen." % (what, where),
                         "%s %s is not available in this version (no USB access). Create a firmware file and write "
                         "it to the F1 on Windows." % (what, where))
    try:
        if hasattr(tport, "problem"):
            prob = tport.problem()
        else:
            prob = None if importlib.util.find_spec("usb") else tr(lang, "pyusb fehlt", "pyusb missing")
    except Exception as e:     # noqa: BLE001
        prob = "%s: %s" % (type(e).__name__, e)
    if prob:
        return False, tr(lang, "%s %s geht hier nicht: %s. Re:Edit braucht dafür pyusb und libusb (pip install pyusb "
                               "libusb-package; im fertigen Programm enthalten). Sonst: Firmware-Datei erzeugen und "
                               "unter Windows flashen." % (what, where, str(prob).rstrip(". ")),
                         "%s %s does not work here: %s. Re:Edit needs pyusb and libusb for this (pip install pyusb "
                         "libusb-package; included in the finished program). Otherwise: create a firmware file and "
                         "write it to the F1 on Windows." % (what, where, str(prob).rstrip(". ")))
    return True, ""


def flash_info(lang="de"):
    """Kurzer Text fuer die Oberflaeche, wie hier geflasht wird."""
    if windows():
        return tr(lang, "Windows, NI-Treiber", "Windows, NI driver")
    return ("macOS" if is_mac() else "Linux") + tr(lang, ", libusb - experimentell, am Gerät noch nicht getestet",
                                                   ", libusb - experimental, not yet tested on the device")


def not_found_text(lang="de"):
    if windows():
        return tr(lang, "F1 nicht erreichbar. Angeschlossen? NI-Treiber installiert? Traktor/Controller Editor beendet?",
                  "F1 not reachable. Connected? NI driver installed? Traktor/Controller Editor closed?")
    return tr(lang, "F1 nicht erreichbar. Angeschlossen (am besten direkt, ohne USB-Hub)? Traktor/Controller Editor "
                    "beendet? (Flashen %s ist experimentell.)" % ("auf dem Mac" if is_mac() else "unter Linux"),
              "F1 not reachable. Connected (preferably directly, without a USB hub)? Traktor/Controller Editor "
              "closed? (Writing to the F1 %s is experimental.)" % ("on the Mac" if is_mac() else "on Linux"))


def safe_name(s):
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", s or "Belegung").strip("_")
    return (s or "Belegung")[:40]


# ------------------------------------------------------------------------------------------- Flashen
FROZEN = paths.FROZEN      # fertiges Programm (PyInstaller bzw. Mac-Bundle mit F1_RECONNECT_PACKAGED=1)


def run_f1dfu(args, timeout):
    """f1dfu ausfuehren -> (Rueckgabewert, Ausgabe). Als Skript in einem eigenen Python-Prozess (wie von Hand);
    im fertigen Programm gibt es kein Python daneben, dann im selben Prozess (f1dfu.main von der Platte)."""
    if not FROZEN:
        p = subprocess.run([sys.executable, "-I", F1DFU] + args, cwd=ROOT, capture_output=True, text=True,
                           timeout=timeout, encoding="utf-8", errors="replace")
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    import contextlib
    import io
    import importlib
    buf = io.StringIO()
    rc = 0
    old = os.getcwd()
    try:
        os.chdir(ROOT)
        f1dfu_mod = importlib.import_module("f1dfu")
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                rc = f1dfu_mod.main(args) or 0
            except SystemExit as e:
                if isinstance(e.code, str):
                    buf.write(e.code + "\n")
                    rc = 1
                else:
                    rc = e.code or 0
    except Exception as e:     # noqa: BLE001
        buf.write("%s: %s\n" % (type(e).__name__, e))
        rc = 1
    finally:
        os.chdir(old)
    return rc, buf.getvalue()


def save_im_f1(mapping, sha):
    """Merkt sich die Belegung, die zuletzt geschrieben bzw. aus dem F1 gelesen wurde."""
    try:
        os.makedirs(out_dir(), exist_ok=True)
        with open(im_f1_path(), "w", encoding="utf-8") as fh:
            json.dump({"sha256": sha, "zeit": datetime.datetime.now().isoformat(timespec="seconds"),
                       "belegung": mapping}, fh, ensure_ascii=False, indent=1)
    except OSError:
        pass


class FlashJob:
    """Ein Flash-Vorgang in einem eigenen Thread; die Oberflaeche fragt log/state ab."""
    lock = threading.Lock()
    current = None

    def __init__(self, raw, label, kind="schreiben", mapping=None, lang="de"):
        self.raw = raw
        self.lang = lang               # Sprache der Protokollzeilen (beim Start festgelegt)
        self.label = label
        self.kind = kind               # schreiben | lesen
        self.mapping = mapping         # nach dem Schreiben als "im F1" merken
        self.result = None             # lesen: gelesene Belegung
        self.log = []
        self.state = "laeuft"          # laeuft | fertig | fehler
        self.step = ""
        self.started = time.time()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def say(self, text):
        self.log.append("%6.1f s  %s" % (time.time() - self.started, text))

    def t(self, de, en):
        return tr(self.lang, de, en)

    def f1dfu(self, *args, timeout=180):
        self.say("$ f1dfu " + " ".join(args))
        rc, out = run_f1dfu(list(args), timeout)
        for line in out.strip().splitlines():
            if line.strip() and not line.startswith("  Block "):
                self.say("    " + line.rstrip())
        return rc, out

    def mode(self):
        rc, out = self.f1dfu("diag", timeout=30)
        if rc != 0:
            return None
        if "Modus DFU" in out:
            return "dfu"
        if "Modus Laufzeit" in out:
            return "laufzeit"
        return None

    def wait_mode(self, want, seconds=45):
        t0 = time.time()
        while time.time() - t0 < seconds:
            time.sleep(3)
            m = self.mode()
            if m == want:
                return True
        return False

    def fail(self, text):
        self.say(self.t("FEHLER: ", "ERROR: ") + text)
        self.state = "fehler"

    def run(self):
        try:
            self._run_lesen() if self.kind == "lesen" else self._run()
        except Exception as e:     # noqa: BLE001 - jede Ausnahme in den Log
            self.fail("%s: %s" % (type(e).__name__, err_text(e, self.lang)))
        finally:
            with FlashJob.lock:
                pass

    def _run(self):
        od = out_dir()
        os.makedirs(od, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        sha = hashlib.sha256(self.raw).hexdigest()
        path = os.path.join(od, "flash_%s_%s.bin" % (stamp, sha[:8]))
        with open(path, "wb") as fh:
            fh.write(self.raw)
        rel = path                     # absoluter Pfad im Datenordner (f1dfu prueft gegen paths.data_root())
        self.say(self.t("Firmware-Datei %s (SHA-256 %s)", "Firmware file %s (SHA-256 %s)") % (rel, sha))

        self.step = "Datei pruefen"
        rc, _ = self.f1dfu("pruefen", rel, timeout=60)
        if rc != 0:
            return self.fail(self.t("Datei nicht zulässig (prüfen = %d), nichts gesendet.",
                                    "File not allowed (check = %d), nothing sent.") % rc)

        self.step = "F1 suchen"
        m = self.mode()
        if m is None:
            return self.fail(not_found_text(self.lang))
        if m == "laufzeit":
            self.step = "In den DFU-Modus wechseln"
            rc, _ = self.f1dfu("enter", timeout=30)
            if rc != 0 or not self.wait_mode("dfu"):
                return self.fail(self.t("F1 kam nicht im DFU-Modus zurück. Nichts geschrieben. USB kurz abziehen, "
                                        "dann erneut.",
                                        "F1 did not come back in DFU mode. Nothing written. Briefly unplug USB, "
                                        "then try again."))

        self.step = "Firmware schreiben"
        rc, _ = self.f1dfu("download", rel, "--schreiben-freigegeben", timeout=300)
        if rc != 0:
            return self.fail(self.t("Schreiben fehlgeschlagen. Der F1 bleibt im DFU-Modus; Werks-Image/Rückweg siehe "
                                    "docs/ANLEITUNG_FLASHEN.md (revert bzw. Original schreiben).",
                                    "Writing failed. The F1 stays in DFU mode; for the factory image/way back see "
                                    "docs/ANLEITUNG_FLASHEN.md (revert or write the original)."))

        self.step = "Neustart und Kontrolle"
        self.f1dfu("exit", timeout=30)
        m = None
        t0 = time.time()
        while time.time() - t0 < 45 and m is None:
            time.sleep(3)
            m = self.mode()
        if m == "laufzeit":
            rc, _ = self.f1dfu("enter", timeout=30)
            if rc != 0 or not self.wait_mode("dfu"):
                self.say(self.t("Hinweis: Kontroll-Upload übersprungen (DFU nicht erreicht). Firmware läuft.",
                                "Note: check read-back skipped (DFU not reached). Firmware is running."))
                self.state = "fertig"
                return
        elif m != "dfu":
            return self.fail(self.t("F1 nach dem Schreiben nicht wieder erreichbar. USB abziehen/anstecken und "
                                    "'f1dfu diag'.",
                                    "F1 not reachable again after writing. Unplug/replug USB and run 'f1dfu diag'."))
        ctl = os.path.join(od, "kontrolle_%s_%s.bin" % (stamp, sha[:8]))
        rc, _ = self.f1dfu("upload", ctl, timeout=120)
        ok = False
        if rc == 0 and os.path.exists(ctl):
            got = open(ctl, "rb").read()
            ok = got == self.raw or got == self.raw[:len(got)] and not any(self.raw[len(got):])
            self.say(self.t("Kontroll-Upload: %d Byte, %s", "Check read-back: %d bytes, %s")
                     % (len(got), self.t("identisch", "identical") if ok else self.t("ABWEICHUNG", "MISMATCH")))
        self.f1dfu("exit", timeout=30)
        if not self.wait_mode("laufzeit", 45):
            self.f1dfu("exit", timeout=30)
            if not self.wait_mode("laufzeit", 30):
                return self.fail(self.t("F1 startet nicht im Laufzeitmodus. USB kurz abziehen.",
                                        "F1 does not start in runtime mode. Briefly unplug USB."))
        if not ok:
            return self.fail(self.t("Kontroll-Upload weicht ab - bitte Anleitung (docs/ANLEITUNG_FLASHEN.md) befolgen.",
                                    "Check read-back differs - please follow the guide (docs/ANLEITUNG_FLASHEN.md)."))
        self.step = "Fertig"
        self.say(self.t("Fertig: Belegung \"%s\" ist im F1.", "Done: mapping \"%s\" is on the F1.") % self.label)
        if self.mapping is not None:
            save_im_f1(self.mapping, sha)
        self.state = "fertig"

    def _run_lesen(self):
        """Belegung aus dem F1 lesen: Update-Modus, Update-Kopie hochladen, Neustart. Schreibt nichts in den Flash."""
        od = out_dir()
        os.makedirs(od, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.step = "F1 suchen"
        m = self.mode()
        if m is None:
            return self.fail(not_found_text(self.lang))
        if m == "laufzeit":
            self.step = "In den DFU-Modus wechseln"
            rc, _ = self.f1dfu("enter", timeout=30)
            if rc != 0 or not self.wait_mode("dfu"):
                return self.fail(self.t("F1 kam nicht im DFU-Modus zurück. USB kurz abziehen, dann erneut.",
                                        "F1 did not come back in DFU mode. Briefly unplug USB, then try again."))
        self.step = "Firmware lesen"
        path = os.path.join(od, "gelesen_%s.bin" % stamp)
        rc, _ = self.f1dfu("upload", path, timeout=120)
        raw = open(path, "rb").read() if rc == 0 and os.path.exists(path) else b""
        self.step = "Neustart"
        self.f1dfu("exit", timeout=30)
        if not self.wait_mode("laufzeit", 45):
            self.f1dfu("exit", timeout=30)
            if not self.wait_mode("laufzeit", 30):
                return self.fail(self.t("F1 startet nicht im Laufzeitmodus. USB kurz abziehen.",
                                        "F1 does not start in runtime mode. Briefly unplug USB."))
        if not raw:
            return self.fail(self.t("Nichts gelesen (keine Update-Kopie im F1 = NI-Werks-Firmware?).",
                                    "Nothing read (no update copy on the F1 = NI factory firmware?)."))
        try:
            table = f1cfg.read_table(raw)
        except Exception as e:     # noqa: BLE001
            return self.fail(self.t("Gelesene Datei ist kein F1-Image: %s", "File read is not an F1 image: %s")
                             % err_text(e, self.lang))
        if table is None:
            return self.fail(self.t("Im F1 ist keine Re:Edit-Firmware (Stufe 4), z. B. Stufe 2/3 oder NI-Original.",
                                    "The F1 has no Re:Edit firmware (stage 4), e.g. stage 2/3 or NI original."))
        self.result = f1cfg.decode(table)
        save_im_f1(self.result, hashlib.sha256(raw).hexdigest())
        self.step = "Fertig"
        self.say(self.t("Fertig: Belegung \"%s\" aus dem F1 gelesen.", "Done: mapping \"%s\" read from the F1.")
                 % self.result.get("name", ""))
        self.state = "fertig"


# ------------------------------------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "ReEdit/" + VERSION

    def log_message(self, fmt, *args):   # leise
        pass

    @property
    def lang(self):
        """Sprache dieser Anfrage (Header X-ReEdit-Lang; fehlt er: de)."""
        return lang_of(self.headers.get("X-ReEdit-Lang"))

    def t(self, de, en):
        return tr(self.lang, de, en)

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000:
            raise ReEditError("Anfrage zu groß", "Request too large")
        return self.rfile.read(n)

    def discard_body(self):
        """Abgelehnte Anfrage: kleinen Inhalt lesen und verwerfen (sauberes Ende), grossen gar nicht erst annehmen."""
        self.close_connection = True
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return
        if 0 < n <= 2_000_000:
            self.rfile.read(n)

    def same_origin(self):
        """Schreibende Anfragen nur von der eigenen Seite (Schutz gegen fremde Webseiten im selben Browser)."""
        host = self.headers.get("Host", "")
        if host.rsplit(":", 1)[0].lower() not in ("127.0.0.1", "localhost"):
            return False                     # Schutz gegen DNS-Rebinding: nur die lokale Adresse
        origin = self.headers.get("Origin")
        if origin is None:
            return self.headers.get("X-ReEdit") == "1"
        return origin in ("http://%s" % host,) and self.headers.get("X-ReEdit") == "1"

    # ---- GET
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            path = "/index.html"
        if path == "/api/status":
            lang = self.lang
            raw, info = base_image(lang)
            fl, why = can_flash(lang)
            job = FlashJob.current
            return self.send(200, {
                "version": VERSION, "sprache": lang, "basis": bool(raw),
                "basis_info": (base_name(info.get("name"), lang) + " (" + info["sha256"][:16] + ")") if raw else info,
                "basis_suche": BaseSetup.state, "basis_meldung": msg_text(BaseSetup.message, lang),
                "datenordner": paths.data_root(), "max_upload": MAX_UPLOAD,
                "flashen": fl, "flashen_grund": why, "flashen_info": flash_info(lang) if fl else "",
                "flashen_experimentell": bool(fl and not windows()), "plattform": sys.platform,
                "flash_laeuft": bool(job and job.state == "laeuft")})
        if path == "/api/ping":                     # Lebenszeichen des Fensters (App-Modus beendet sich ohne)
            App.last_ping = time.time()
            return self.send(200, {"ok": True, "app": "ReEdit"})
        if path == "/api/default":
            return self.send(200, f1cfg.default_mapping())
        if path == "/api/vorlagen":
            out = []
            if os.path.isdir(PRESETS):
                for f in sorted(os.listdir(PRESETS)):
                    if f.endswith(".json"):
                        try:
                            with open(os.path.join(PRESETS, f), encoding="utf-8") as fh:
                                m = json.load(fh)
                            f1cfg.encode(m)
                            out.append({"datei": f, "name": m.get("name", f), "beschreibung": m.get("beschreibung", ""),
                                        "name_en": m.get("name_en") or m.get("name", f),
                                        "beschreibung_en": m.get("beschreibung_en") or m.get("beschreibung", ""),
                                        "belegung": m})
                        except (ValueError, f1cfg.CfgError) as e:
                            out.append({"datei": f, "fehler": err_text(e, self.lang)})
            return self.send(200, out)
        if path == "/api/flash/status":
            job = FlashJob.current
            if not job:
                return self.send(200, {"state": "keiner", "log": []})
            return self.send(200, {"state": job.state, "step": job.step, "log": job.log[-400:], "art": job.kind,
                                   "belegung": job.result})
        if path == "/api/im_f1":
            try:
                d = json.load(open(im_f1_path(), encoding="utf-8"))
                f1cfg.encode(d["belegung"])
                return self.send(200, d)
            except (OSError, ValueError, KeyError, f1cfg.CfgError):
                return self.send(404, {"fehler": self.t("noch nichts bekannt", "nothing known yet")})
        # statische Dateien
        rel = os.path.normpath(path.lstrip("/"))
        full = os.path.join(UI, rel)
        if rel.startswith("..") or not os.path.isfile(full):
            return self.send(404, {"fehler": self.t("nicht gefunden", "not found")})
        with open(full, "rb") as fh:
            data = fh.read()
        return self.send(200, data, MIME.get(os.path.splitext(full)[1], "application/octet-stream"))

    # ---- POST
    def do_POST(self):
        path = self.path.split("?")[0]
        if not self.same_origin():
            self.discard_body()
            return self.send(403, {"fehler": self.t("nur von der Re:Edit-Seite", "only from the Re:Edit page")})
        if path == "/api/basis":
            return self.post_basis()
        lang = self.lang
        try:
            if path == "/api/pruefen":
                m = json.loads(self.body() or b"{}")
                try:
                    t = f1cfg.encode(m)
                    return self.send(200, {"ok": True, "tabelle": t.hex(), "groesse": len(t)})
                except f1cfg.CfgError as e:
                    return self.send(200, {"ok": False, "fehler": e.text(lang)})
            if path == "/api/image":
                m = json.loads(self.body() or b"{}")
                raw, info = base_image(lang)
                if not raw:
                    return self.send(409, {"fehler": info})
                img = f1cfg.patch_image(raw, f1cfg.encode(m))
                name = "ReEdit_%s.bin" % safe_name(m.get("name"))
                return self.send(200, img, "application/octet-stream",
                                 {"Content-Disposition": 'attachment; filename="%s"' % name,
                                  "X-SHA256": hashlib.sha256(img).hexdigest()})
            if path == "/api/lesen":
                data = self.body()
                if len(data) == f1cfg.CFG_SIZE:
                    t = data
                else:
                    t = f1cfg.read_table(data)
                    if t is None:
                        return self.send(200, {"ok": False, "fehler": self.t(
                            "Keine Re:Edit-Belegung in dieser Datei (kein Stufe-4-Image?).",
                            "No Re:Edit mapping in this file (not a stage 4 image?).")})
                return self.send(200, {"ok": True, "belegung": f1cfg.decode(t)})
            if path == "/api/flash":
                fl, why = can_flash(lang)
                if not fl:
                    return self.send(409, {"fehler": why})
                req = json.loads(self.body() or b"{}")
                if req.get("bestaetigt") is not True:
                    return self.send(400, {"fehler": self.t("Flashen muss bestätigt werden.",
                                                            "Writing to the F1 must be confirmed.")})
                with FlashJob.lock:
                    if FlashJob.current and FlashJob.current.state == "laeuft":
                        return self.send(409, {"fehler": self.t("Es läuft schon ein Flash-Vorgang.",
                                                                "A write to the F1 is already running.")})
                    raw, info = base_image(lang)
                    if not raw:
                        return self.send(409, {"fehler": info})
                    m = req.get("belegung") or {}
                    img = f1cfg.patch_image(raw, f1cfg.encode(m))
                    if not known.lookup(img, known.load()):
                        return self.send(409, {"fehler": self.t(
                            "Erzeugtes Image wird von der Whitelist nicht erkannt.",
                            "The generated image is not recognized by the whitelist.")})
                    FlashJob.current = FlashJob(img, m.get("name", ""), mapping=m, lang=lang)
                    FlashJob.current.thread.start()
                return self.send(200, {"ok": True})
            if path == "/api/geraet_lesen":
                fl, why = can_flash(lang, lesen=True)
                if not fl:
                    return self.send(409, {"fehler": why})
                with FlashJob.lock:
                    if FlashJob.current and FlashJob.current.state == "laeuft":
                        return self.send(409, {"fehler": self.t("Es läuft schon ein Vorgang am F1.",
                                                                "An operation on the F1 is already running.")})
                    FlashJob.current = FlashJob(b"", "", kind="lesen", lang=lang)
                    FlashJob.current.thread.start()
                return self.send(200, {"ok": True})
            return self.send(404, {"fehler": self.t("unbekannt", "unknown")})
        except (ValueError, f1cfg.CfgError) as e:
            return self.send(400, {"fehler": err_text(e, lang)})


    def post_basis(self):
        """NIs Device Updater (ZIP/EXE) hochladen -> Basis-Firmware bauen. Die Datei wird nur voruebergehend im
        Datenordner (work/tmp) abgelegt und danach geloescht."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        lang = self.lang
        if n <= 0 or n > MAX_UPLOAD:
            self.discard_body()
            return self.send(413 if n > MAX_UPLOAD else 400,
                             {"ok": False, "fehler": self.t("Datei leer oder zu groß (höchstens %d MB).",
                                                            "File empty or too large (at most %d MB).")
                              % (MAX_UPLOAD >> 20)})
        if not BaseSetup.lock.acquire(blocking=False):
            self.discard_body()
            return self.send(409, {"ok": False, "fehler": self.t("Die Basis-Firmware wird gerade schon eingerichtet.",
                                                                 "The base firmware is already being set up.")})
        tmp = None
        try:
            code, reply = 200, None
            tdir = paths.data_path("work", "tmp")
            os.makedirs(tdir, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix="upload_", suffix=".bin", dir=tdir)
            left = n
            with os.fdopen(fd, "wb") as fh:
                while left > 0:
                    chunk = self.rfile.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    fh.write(chunk)
                    left -= len(chunk)
            name = os.path.basename(urllib.parse.unquote(self.headers.get("X-Dateiname", "Datei")))[:120] or "Datei"
            if left:
                self.close_connection = True
                code, reply = 400, {"ok": False, "fehler": self.t("Upload unvollständig.", "Upload incomplete.")}
            else:
                try:
                    info = build_base_from(tmp)
                except (OSError, ValueError, KeyError) as e:
                    BaseSetup.state = "fehlt"
                    BaseSetup.message = Msg("%s: %s" % (name, err_text(e, "de")), "%s: %s" % (name, err_text(e, "en")))
                    reply = {"ok": False, "fehler": err_text(e, lang)}
                else:
                    BaseSetup.state = "fertig"
                    BaseSetup.message = Msg("Basis-Firmware aus %s eingerichtet (%s)." % (name, info),
                                            "Base firmware set up from %s (%s)." % (name, base_name(info, "en")))
                    reply = {"ok": True, "basis_info": base_name(info, lang), "meldung": BaseSetup.message.text(lang)}
        finally:
            if tmp and os.path.exists(tmp):          # hochgeladene Datei nie behalten (vor der Antwort loeschen)
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            BaseSetup.lock.release()
        return self.send(code, reply)


class App:
    """App-Modus: eigenes Fenster (Chromium-Browser mit --app, eigenes Profil), Ende mit dem Fenster."""
    last_ping = 0.0
    PING_TIMEOUT = 150          # s; versteckte Fenster drosseln Timer bis auf 1x/min
    FIRST_PING = 90             # s bis zum ersten Lebenszeichen


def app_browsers():
    """Moegliche Chromium-Browser fuer ein Fenster ohne Browser-Oberflaeche (Web MIDI geht nur dort)."""
    out = []
    if os.name == "nt":
        roots = [os.environ.get(k, "") for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
        rel = [r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe",
               r"BraveSoftware\Brave-Browser\Application\brave.exe", r"Chromium\Application\chrome.exe"]
        out += [os.path.join(r, x) for x in rel for r in roots if r]
        try:
            import winreg
            for exe in ("chrome.exe", "msedge.exe", "brave.exe"):
                for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                    try:
                        with winreg.OpenKey(hive, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + exe) as k:
                            out.append(winreg.QueryValue(k, None))
                    except OSError:
                        pass
        except ImportError:
            pass
    elif sys.platform == "darwin":
        for name in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium"):
            for base in ("/Applications", os.path.expanduser("~/Applications")):
                out.append("%s/%s.app/Contents/MacOS/%s" % (base, name, name))
    else:
        import shutil
        out += [shutil.which(x) or "" for x in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")]
    seen = []
    for x in out:
        if x and os.path.isfile(x) and x not in seen:
            seen.append(x)
    return seen


def profile_dir():
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    d = os.path.join(base, "ReEdit", "fenster")
    os.makedirs(d, exist_ok=True)
    return d


def open_window(url):
    """Fenster oeffnen; Rueckgabe Prozess (App-Fenster) oder None (normaler Browser als Notloesung)."""
    for exe in app_browsers():
        try:
            flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW
            return subprocess.Popen([exe, "--app=" + url, "--user-data-dir=" + profile_dir(), "--window-size=1440,920",
                                     "--no-first-run", "--no-default-browser-check", "--disable-features=Translate"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        except OSError:
            continue
    webbrowser.open(url)
    return None


def running_instance(port):
    """Laeuft Re:Edit schon auf diesem Port?"""
    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/ping" % port, timeout=1.5) as r:
            return json.loads(r.read()).get("app") == "ReEdit"
    except Exception:      # noqa: BLE001
        return False


def message(text):
    """Fehlermeldung auch ohne Konsole (fertiges Programm)."""
    print(text)
    if not FROZEN:
        return
    try:
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, "Re:Edit", 0x10)
        elif is_mac():
            subprocess.run(["osascript", "-e", 'display dialog %s with title "Re:Edit" buttons {"OK"} '
                            'default button 1 with icon stop' % applescript_text(text)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
    except Exception:      # noqa: BLE001
        pass


def applescript_text(text):
    """Text als AppleScript-Zeichenkette (Anfuehrungszeichen und Backslash maskiert)."""
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def main(argv=None):
    ap = argparse.ArgumentParser(description="Re:Edit - MIDI-Editor fuer den Traktor Kontrol F1")
    ap.add_argument("--port", type=int, default=8642)
    ap.add_argument("--kein-browser", action="store_true", help="nur Server, kein Fenster (Entwicklung)")
    ap.add_argument("--browser", action="store_true", help="im normalen Browser statt im eigenen Fenster")
    a = ap.parse_args(argv)
    url = "http://127.0.0.1:%d/" % a.port
    if not a.kein_browser and running_instance(a.port):     # schon offen: nur ein weiteres Fenster
        if a.browser:
            webbrowser.open(url)
        else:
            open_window(url)
        return
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except OSError as e:
        return message("Re:Edit kann Port %d nicht oeffnen (%s). Laeuft dort ein anderes Programm?" % (a.port, e))
    raw, info = base_image()
    print("Re:Edit %s laeuft: %s" % (VERSION, url))
    print("  Datenordner: %s" % paths.data_root())
    print("  Basis-Firmware: %s" % (info["name"] if raw else "FEHLT - wird aus NIs Device Updater eingerichtet"))
    if not raw:
        BaseSetup.state = "sucht"            # sofort sichtbar, bevor der Such-Thread laeuft
        threading.Thread(target=auto_build_base, daemon=True).start()
    fl, why = can_flash()
    print("  Flashen: %s" % (("moeglich (%s)" % flash_info()) if fl else why))
    if a.kein_browser:
        print("  Beenden mit Strg+C.")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    proc = None if a.browser else open_window(url)
    t0 = time.time()
    print("  Fenster offen - Re:Edit endet mit dem Fenster.")
    try:
        while True:
            time.sleep(1)
            if FlashJob.current and FlashJob.current.state == "laeuft":
                continue                                   # nie mitten im Schreiben beenden
            if proc is not None and proc.poll() is not None and time.time() - t0 > 8:
                break                                      # Fenster geschlossen
            last = App.last_ping
            if last == 0 and time.time() - t0 > App.FIRST_PING:
                break
            if last and time.time() - last > App.PING_TIMEOUT:
                break
    except KeyboardInterrupt:
        pass
    srv.shutdown()


if __name__ == "__main__":
    main()
