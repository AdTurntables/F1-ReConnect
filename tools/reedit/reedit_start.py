"""Starter fuer das fertige Programm Re:Edit: ReEdit.exe (Windows, PyInstaller) bzw. Re-Edit.app (macOS).

Das Programm "friert" nur Python und diesen Starter ein. Editor, Oberflaeche, Vorlagen, f1cfg, f1dfu und
aus_ni_firmware liegen als normale Dateien unter einem Ressourcen-Ordner <RES> und werden von der Platte importiert
(der Code findet seine Dateien relativ zu __file__: ROOT = zwei Ebenen ueber tools/reedit).

<RES> ist
  * PyInstaller (Windows, onefile):   sys._MEIPASS (Dateien per --add-data mitgegeben, siehe RESOURCES)
  * Mac-Bundle (python-build-standalone): Contents/Resources/app; der Bundle-Starter setzt F1_RECONNECT_PACKAGED=1
    und ruft  python3 -I <RES>/tools/reedit/reedit_start.py  auf (oder diese Datei liegt direkt in <RES>)
  * Quellbetrieb:                      der Projektordner (diese Datei liegt in tools/reedit)
Gesucht wird der erste Ordner, der tools/reedit/reedit.py enthaelt: _MEIPASS, dann ab dieser Datei aufwaerts,
dann ab dem Programm (sys.executable) aufwaerts.

Unter <RES> muessen liegen (Spiegel des Repository-Ausschnitts, Liste RESOURCES unten):
  tools/reedit/reedit.py, tools/reedit/f1cfg.py, tools/reedit/reedit_start.py
  tools/reedit/ui/*            (index.html, app.js, style.css, ...)
  tools/reedit/vorlagen/*.json
  tools/f1dfu/f1dfu.py, tools/f1dfu/known_images.json
  tools/f1dfu/f1/*.py          (__init__, dfu, image, known, paths, transport, usbio, winio)
  tools/f1_patch/aus_ni_firmware.py
  firmware/reedit_stufe4.patch.json
(installer/*.py braucht nur der Installer, nicht Re:Edit.) NIs Firmware gehoert NICHT dazu: die Basis entsteht beim
Nutzer im Datenordner (f1.paths.data_root(), Dokumente/ReConnect-F1) aus NIs Device Updater.

Fuer das Flashen auf dem Mac muessen pyusb (Modul usb) und libusb-package (bringt libusb mit) im Python des Bundles
installiert sein; unter Windows sind sie nicht noetig (NIs Treiber kf1usb ueber ctypes).
"""
import glob
import importlib
import os
import sys

# Module, die reedit/f1cfg/f1dfu/f1/aus_ni_firmware von der Platte nachladen: hier importieren, damit PyInstaller
# sie einpackt (die eigentlichen Programmdateien werden bewusst nicht eingefroren).
import argparse, contextlib, dataclasses, datetime, hashlib, io, json, re, shutil, struct, subprocess  # noqa: E401,F401
import tempfile, threading, time, zipfile, fnmatch, binascii, zlib, copy, platform, errno  # noqa: E401,F401
import importlib.util, urllib.parse, urllib.request, webbrowser, ctypes, ctypes.util, html, mimetypes  # noqa: E401,F401
import socketserver, email.utils, base64, traceback, collections, functools, itertools, locale  # noqa: E401,F401
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler  # noqa: F401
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

# Dateien unter <RES> (Glob-Muster relativ zum Projektordner); baue_programm.py und die Release-Bauten benutzen sie.
RESOURCES = [
    "tools/reedit/reedit.py",
    "tools/reedit/f1cfg.py",
    "tools/reedit/reedit_start.py",
    "tools/reedit/ui/*",
    "tools/reedit/vorlagen/*.json",
    "tools/f1dfu/f1dfu.py",
    "tools/f1dfu/known_images.json",
    "tools/f1dfu/f1/*.py",
    "tools/f1_patch/aus_ni_firmware.py",
    "firmware/reedit_stufe4.patch.json",
]
MARKER = os.path.join("tools", "reedit", "reedit.py")


def resource_files(root):
    """[(absoluter Pfad, relativer Zielordner)] fuer alle Dateien aus RESOURCES unter root."""
    out = []
    for pat in RESOURCES:
        hits = sorted(p for p in glob.glob(os.path.join(root, *pat.split("/"))) if os.path.isfile(p))
        if not hits and "*" not in pat:
            raise FileNotFoundError(os.path.join(root, pat))
        for p in hits:
            rel = os.path.relpath(os.path.dirname(p), root).replace("\\", "/")
            out.append((p, rel))
    return out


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
    if getattr(sys, "frozen", False):                  # aelterer Bau: Programm im Projektordner
        for d in _up(os.path.dirname(os.path.abspath(sys.executable))):
            for cand in (d, os.path.join(d, "ReConnect-F1")):
                if os.path.isfile(os.path.join(cand, MARKER)):
                    return cand, False
    return None, False


def fail(text):
    try:
        if os.name == "nt":
            import ctypes as c
            c.windll.user32.MessageBoxW(None, text, "Re:Edit", 0x10)
        elif sys.platform == "darwin":
            import subprocess as sp
            t = '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
            sp.run(["osascript", "-e", 'display dialog %s with title "Re:Edit" buttons {"OK"} default button 1 '
                    'with icon stop' % t], timeout=600)
    except Exception:                                  # noqa: BLE001
        pass
    print(text, file=sys.stderr)
    sys.exit(1)


def main():
    res, packaged = find_res()
    if not res:
        fail("Re:Edit findet seine Programmdateien nicht (tools/reedit/reedit.py).\n\n"
             "Bitte Re:Edit neu installieren.")
    if packaged:
        os.environ["F1_RECONNECT_PACKAGED"] = "1"      # f1.paths: Datenordner Dokumente/ReConnect-F1
    for sub in ("tools/f1dfu", "tools/reedit"):
        p = os.path.join(res, *sub.split("/"))
        if p not in sys.path:
            sys.path.insert(0, p)
    try:
        os.chdir(res)
    except OSError:
        pass
    reedit = importlib.import_module("reedit")
    reedit.main(sys.argv[1:])


if __name__ == "__main__":
    main()
