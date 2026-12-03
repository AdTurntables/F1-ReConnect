"""Starter fuer das fertige Programm "Re:Connect F1 Installer": ReConnect-F1-Installer.exe (Windows, PyInstaller)
bzw. "Re-Connect F1 Installer.app" (macOS, python-build-standalone).

Wie reedit_start.py fuer Re:Edit: eingefroren werden nur Python und dieser Starter. Installer, Oberflaeche,
f1dfu, f1cfg, aus_ni_firmware und die Patch-Datei liegen als normale Dateien unter einem Ressourcen-Ordner <RES>
(Spiegel des Repository-Ausschnitts) und werden von der Platte importiert. reconnect_f1_installer.py findet seine
Nachbarn wie im Quellbetrieb relativ zu __file__ (<RES>/tools/f1dfu, <RES>/tools/reedit, <RES>/tools/f1_patch,
<RES>/firmware).

<RES> ist
  * PyInstaller (Windows, onefile):        sys._MEIPASS
  * Mac-Bundle (python-build-standalone):   Contents/Resources/app (diese Datei liegt dort unter installer/);
                                            der Bundle-Starter setzt F1_RECONNECT_PACKAGED=1
  * Quellbetrieb:                           der Projektordner

Ohne Konsole (Windows-Fensterprogramm) gehen Ausgaben und Fehler in eine Protokolldatei:
  %TEMP%\\ReConnect-F1-Installer.log   (auf dem Mac leitet der Bundle-Starter nach ~/Library/Logs um)
"""
import importlib
import os
import sys

# Module, die der Installer, seine Oberflaeche und f1dfu/f1cfg/aus_ni_firmware von der Platte nachladen: hier
# importieren, damit PyInstaller sie einpackt (die Programmdateien selbst werden bewusst nicht eingefroren).
# build_programs.py prueft zusaetzlich per Quelltext-Analyse, dass nichts fehlt (--hidden-import).
import argparse, contextlib, dataclasses, datetime, glob, hashlib, io, json, locale, re, shutil, struct  # noqa: E401,F401
import subprocess, tempfile, threading, time, zipfile, queue, colorsys, errno, binascii, zlib, traceback  # noqa: E401,F401
import importlib.util, ctypes, ctypes.util, platform, collections, functools, itertools, copy  # noqa: E401,F401
try:                                    # Oberflaeche (tkinter); fehlt es, laeuft der Installer im Textmodus
    import tkinter, tkinter.ttk, tkinter.filedialog, tkinter.font, tkinter.messagebox  # noqa: E401,F401
except Exception:                       # noqa: BLE001
    pass
try:
    import winreg, ctypes.wintypes  # noqa: E401,F401
except (ImportError, ValueError):
    pass
try:                                    # optional: USB-Zugriff auf macOS/Linux (f1/usbio.py)
    import usb, usb.core, usb.util, usb.backend.libusb1  # noqa: E401,F401
except Exception:                       # noqa: BLE001 - fehlt unter Windows absichtlich
    pass
try:
    import libusb_package  # noqa: F401
except Exception:                       # noqa: BLE001
    pass

MARKER = os.path.join("installer", "reconnect_f1_installer.py")
LOG_NAME = "ReConnect-F1-Installer.log"


def _up(start, levels=8):
    d = os.path.abspath(start)
    for _ in range(levels):
        yield d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent


def find_res():
    """Ressourcen-Ordner <RES> -> (Pfad, verpackt?) oder (None, False)."""
    mei = getattr(sys, "_MEIPASS", None)
    if mei:
        for cand in (mei, os.path.join(os.path.dirname(mei), "Resources")):      # macOS-.app von PyInstaller
            if os.path.isfile(os.path.join(cand, MARKER)):
                return cand, True
    for d in _up(os.path.dirname(os.path.abspath(__file__))):
        if os.path.isfile(os.path.join(d, MARKER)):
            packaged = bool(os.environ.get("F1_RECONNECT_PACKAGED")) or (".app" + os.sep + "Contents") in d
            return d, packaged
    return None, False


def log_without_console():
    """Fensterprogramm ohne Konsole: stdout/stderr sind None -> Protokolldatei im Temp-Ordner."""
    if sys.stdout is not None and sys.stderr is not None:
        return None
    import tempfile as _tf
    path = os.path.join(_tf.gettempdir(), LOG_NAME)
    try:
        fh = open(path, "w", encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        return None
    if sys.stdout is None:
        sys.stdout = fh
    if sys.stderr is None:
        sys.stderr = fh
    return path


def fail(text):
    try:
        if os.name == "nt":
            import ctypes as c
            c.windll.user32.MessageBoxW(None, text, "Re:Connect F1", 0x10)
        elif sys.platform == "darwin":
            import subprocess as sp
            t = '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
            sp.run(["osascript", "-e", 'display dialog %s with title "Re:Connect F1" buttons {"OK"} '
                    'default button 1 with icon stop' % t], timeout=600)
    except Exception:                                  # noqa: BLE001
        pass
    print(text, file=sys.stderr)
    sys.exit(1)


def main():
    log_without_console()
    res, packaged = find_res()
    if not res:
        fail("Der Installer findet seine Programmdateien nicht (installer/reconnect_f1_installer.py).\n"
             "The installer cannot find its program files.\n\nBitte neu installieren / please reinstall.")
    if packaged:
        os.environ["F1_RECONNECT_PACKAGED"] = "1"      # f1.paths: Datenordner Dokumente/ReConnect-F1
    p = os.path.join(res, "installer")
    if p not in sys.path:
        sys.path.insert(0, p)
    argv = [a for a in sys.argv[1:] if not a.startswith("-psn_")]     # aeltere macOS-Versionen haengen -psn_... an
    inst = importlib.import_module("reconnect_f1_installer")
    try:
        code = inst.main(argv)
    except Exception:                                  # noqa: BLE001 - ins Protokoll, dann Meldung
        import traceback as tb
        tb.print_exc()
        fail("Unerwarteter Fehler / unexpected error:\n\n%s" % (sys.exc_info()[1],))
        return
    sys.exit(code)


if __name__ == "__main__":
    main()
