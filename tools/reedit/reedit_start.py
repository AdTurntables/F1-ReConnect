"""Starter fuer das fertige Programm ReEdit.exe / ReEdit.app (wird mit baue_programm.py gebaut).

Das Programm enthaelt nur Python selbst. Editor, Oberflaeche, Vorlagen, f1cfg und das Flash-Werkzeug f1dfu liest
es aus dem Projektordner (ReConnect-F1) (in dem das Programm liegt oder ueber dem es liegt). So gelten immer die
aktuellen, geprueften Dateien und die Whitelist; Aenderungen an der Oberflaeche brauchen keinen Neubau.
"""
import importlib
import os
import sys

# Module, die reedit/f1cfg/f1dfu von der Platte nachladen: hier importieren, damit PyInstaller sie einpackt.
import argparse, contextlib, datetime, hashlib, io, json, re, shutil, struct, subprocess, threading, time  # noqa: E401,F401
import urllib.request, webbrowser, dataclasses, ctypes  # noqa: E401,F401
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler  # noqa: F401
try:
    import winreg, ctypes.wintypes  # noqa: E401,F401
except (ImportError, ValueError):
    pass


def find_root():
    start = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
    d = start
    for _ in range(8):
        for cand in (d, os.path.join(d, "ReConnect-F1")):
            if os.path.isfile(os.path.join(cand, "tools", "reedit", "reedit.py")):
                return cand
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return None


def fail(text):
    if os.name == "nt":
        import ctypes as c
        c.windll.user32.MessageBoxW(None, text, "Re:Edit", 0x10)
    else:
        print(text)
    sys.exit(1)


def main():
    root = find_root()
    if not root:
        fail("Re:Edit findet den Projektordner nicht.\n\nDas Programm muss im Projektordner "
             "(oder darunter) liegen, denn es benutzt die Dateien unter tools\\reedit und tools\\f1dfu.")
    for sub in ("tools/reedit", "tools/f1dfu"):
        sys.path.insert(0, os.path.join(root, *sub.split("/")))
    os.chdir(root)
    reedit = importlib.import_module("reedit")
    reedit.main(sys.argv[1:])


if __name__ == "__main__":
    main()
