"""Wo Re:Connect F1 seine eigenen Dateien ablegt (erzeugte Images, Re:Edit-Stand, Kontroll-Uploads).

  Aus den Quellen gestartet:   der Projektordner (wie bisher: work/ liegt im Repository, per .gitignore ausgenommen)
  Als fertiges Programm:       Dokumente/ReConnect-F1 (Windows und macOS), weil der Programmordner schreibgeschuetzt ist
  Umgebungsvariable F1_RECONNECT_DATA setzt den Ordner fest (Tests, Sonderfaelle).

Relative Pfade in known_images.json ("datei": "work/stage4/f1_stage4_raw.bin") gelten relativ zu data_root().
"""
import os
import sys

ENV = "F1_RECONNECT_DATA"
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
FROZEN = bool(getattr(sys, "frozen", False)) or bool(os.environ.get("F1_RECONNECT_PACKAGED"))
BASE_REL = "work/stage4/f1_stage4_raw.bin"


def documents_dir():
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:   # CSIDL_PERSONAL
                return buf.value
        except Exception:      # noqa: BLE001
            pass
    return os.path.join(os.path.expanduser("~"), "Documents")


def data_root():
    env = os.environ.get(ENV)
    if env:
        return os.path.abspath(env)
    if FROZEN:
        return os.path.join(documents_dir(), "ReConnect-F1")
    return PROJECT_ROOT


def data_path(*parts):
    return os.path.join(data_root(), *parts)


def base_image_path():
    return data_path(*BASE_REL.split("/"))
