"""Gemeinsame Bauteile der Release-Bauten und der Windows-Bau mit PyInstaller.

  python installer/build_programs.py            baut dist_win/ReEdit.exe, dann dist_win/ReConnect-F1-Installer.exe
                                                 (mit ReEdit.exe darin) und release/F1-ReConnect-<Version>-Windows.exe
  (oder installer/build_windows.ps1)

Es gibt kein eigenes Setup: heruntergeladen wird nur der Installer. Er spielt die Firmware auf den F1 und legt den
Editor Re:Edit mit auf den Rechner (installer/reedit_install.py).

Aufbau der fertigen Programme: eingefroren werden nur Python und ein kleiner Starter (installer/run_installer.py
bzw. tools/reedit/reedit_start.py). Die Projektdateien liegen als Daten unter <RES> im selben Aufbau wie im
Repository (RES_REEDIT, RES_INSTALLER) und werden von der Platte importiert. make_mac_app.py benutzt dieselben
Listen fuer die Mac-Bundles.

Sicherheitsnetz gegen NIs Firmware im Programm: ni_guard() prueft jede mitgegebene Datei (kein work/, keine
*.bin/*.f1backup, kein bekannter NI-SHA-256, keine Bytefolge aus einem lokal vorhandenen NI-Image) und nach dem Bau
den Inhalt der fertigen EXE (PyInstaller-Archiv).
"""
import ast
import glob
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "reedit"))
import reedit_start  # noqa: E402

PRODUCT = "Re:Connect F1"
VERSION_TEXT = "1.0 Beta 1"                    # = reconnect_f1_installer.VERSION
VERSION_TAG = "1.0.0-beta1"                    # Git-Tag v1.0.0-beta1, Dateinamen
VERSION_NUM = "1.0.0.1"                        # Windows-Dateiversion (4 Zahlen)
REPO_URL = "https://github.com/AdTurntables/F1-ReConnect"
DIST_WIN = os.path.join(ROOT, "dist_win")
DIST_MAC = os.path.join(ROOT, "dist_mac")
RELEASE = os.path.join(ROOT, "release")
BUILD = os.path.join(ROOT, "work", "tmp", "release_build")

# Dateien unter <RES> (Glob-Muster relativ zum Projektordner)
RES_REEDIT = list(reedit_start.RESOURCES)
RES_INSTALLER = RES_REEDIT + [
    "installer/reconnect_f1_installer.py",
    "installer/reconnect_f1_gui.py",
    "installer/run_installer.py",
    "installer/intro.frames",
    "installer/reedit_install.py",
    "LICENSE",
    "THIRD_PARTY_NOTICES.txt",
    "installer/licenses/*",
]
STARTER_INSTALLER = "installer/run_installer.py"
STARTER_REEDIT = "tools/reedit/reedit_start.py"
# Projektmodule (kommen als Daten mit, werden nie eingefroren)
LOCAL_MODULES = {"f1", "f1dfu", "f1cfg", "reedit", "reedit_start", "aus_ni_firmware", "reconnect_f1_installer",
                 "reconnect_f1_gui", "run_installer", "reedit_install"}
OPTIONAL_MODULES = {"usb", "libusb_package"}   # nur macOS/Linux, unter Windows bewusst nicht dabei

# NIs Firmware (Original-Image in voller xflash-Form) und das daraus gebaute Re:Edit-Basis-Image
NI_SHA256 = {
    "210017e6d1879533612be6b2e950a8a106e8eee1fb3045f48c07cf8190358953",
    "e8739d57a9d171d55f6e28bb5553abf7598208bef18ccd26d3896f39385194c9",
}
NI_LOCAL = ["work/original/f1_ni_original.bin", "work/stage4/f1_stage4_raw.bin"]
FORBIDDEN_EXT = (".bin", ".f1backup", ".zip", ".exe", ".dmg")


# --------------------------------------------------------------------------------------------- Ressourcen
def resource_files(patterns, root=ROOT):
    """[(absoluter Pfad, relativer Zielordner)] fuer alle Dateien der Muster (wie reedit_start.resource_files)."""
    out = []
    for pat in patterns:
        hits = sorted(p for p in glob.glob(os.path.join(root, *pat.split("/"))) if os.path.isfile(p))
        if not hits and "*" not in pat:
            raise FileNotFoundError(os.path.join(root, pat))
        for p in hits:
            if "__pycache__" in p:
                continue
            rel = os.path.relpath(os.path.dirname(p), root).replace("\\", "/")
            if (p, rel) not in out:
                out.append((p, rel))
    return out


def resource_map(patterns, root=ROOT):
    """{Zielpfad relativ zu <RES> (mit /): absoluter Quellpfad}"""
    return {(rel + "/" if rel != "." else "") + os.path.basename(p): p for p, rel in resource_files(patterns, root)}


# --------------------------------------------------------------------------------------------- NI-Schutz
def _ni_samples():
    """Bytefolgen aus lokal vorhandenen NI-Images (nur zum Vergleichen, verlassen den Rechner nie)."""
    out = []
    for rel in NI_LOCAL:
        p = os.path.join(ROOT, *rel.split("/"))
        if os.path.isfile(p):
            with open(p, "rb") as fh:
                raw = fh.read()
            for off in range(0x200, min(len(raw), 0xB000), 0x1000):
                chunk = raw[off:off + 48]
                if len(set(chunk)) > 8:                       # keine Fuellbytes
                    out.append(chunk)
    return out


_SAMPLES = None


def ni_check_bytes(name, data, strict=True):
    """Fehlertext, wenn data nach NI-Firmware aussieht, sonst None. strict: auch Ort/Dateiart pruefen
    (fuer die eigenen Ressourcen; Pythons eigene Dateien heissen z. B. base_library.zip)."""
    global _SAMPLES
    if _SAMPLES is None:
        _SAMPLES = _ni_samples()
    low = name.replace("\\", "/").lower()
    if strict and ("/work/" in "/" + low):
        return "Datei aus work/: %s" % name
    if strict and low.endswith(FORBIDDEN_EXT):
        return "verbotene Dateiart: %s" % name
    if hashlib.sha256(data).hexdigest() in NI_SHA256:
        return "NI-Firmware (SHA-256): %s" % name
    for s in _SAMPLES:
        if s in data:
            return "enthaelt Bytes aus NIs Firmware: %s" % name
    return None


def ni_guard(items, strict=True):
    """items: [(Name, Bytes)] -> Abbruch bei NI-Firmware. Rueckgabe: Anzahl gepruefter Dateien."""
    n = 0
    for name, data in items:
        err = ni_check_bytes(name, data, strict)
        if err:
            raise SystemExit("ABBRUCH - " + err)
        n += 1
    return n


def ni_guard_files(patterns):
    items = []
    for rel, p in resource_map(patterns).items():
        if os.path.relpath(p, ROOT).replace("\\", "/").startswith("work/"):
            raise SystemExit("ABBRUCH - Ressource aus work/: " + p)
        with open(p, "rb") as fh:
            items.append((rel, fh.read()))
    return ni_guard(items)


def ni_guard_exe(exe):
    """Inhalt einer PyInstaller-EXE (CArchive + PYZ-Namen) pruefen."""
    from PyInstaller.archive.readers import CArchiveReader
    arch = CArchiveReader(exe)
    items = []
    for name in arch.toc:
        try:
            data = arch.extract(name)
        except Exception:                          # noqa: BLE001 - z. B. eingebettetes PYZ
            continue
        if isinstance(data, (bytes, bytearray)):
            items.append((name, bytes(data)))
    return ni_guard(items, strict=False)


# --------------------------------------------------------------------------------------------- Importe
def imported_modules(patterns):
    """Alle Module, die die Ressourcen-Dateien importieren (absolute Importe, auch Untermodule aus 'from')."""
    mods = set()
    for rel, p in resource_map(patterns).items():
        if not p.endswith(".py"):
            continue
        with open(p, "rb") as fh:
            tree = ast.parse(fh.read(), p)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                mods.add(node.module)
                for a in node.names:
                    mods.add(node.module + "." + a.name)
    return mods


def hidden_imports(patterns, exclude=()):
    """Stdlib-Module (und installierte optionale), die PyInstaller zusaetzlich einpacken muss."""
    out = set()
    for m in imported_modules(patterns):
        top = m.split(".")[0]
        if top in LOCAL_MODULES or top in exclude:
            continue
        if top not in sys.stdlib_module_names and top not in OPTIONAL_MODULES:
            continue
        try:
            if importlib.util.find_spec(m) is None:
                continue
        except (ImportError, ValueError, AttributeError):
            continue                                       # "from x import Klasse" ist kein Modul
        out.add(m)
    return sorted(out)


def check_py312(patterns):
    """Die Mac-Apps und GitHub Actions nutzen Python 3.12: Syntax der Ressourcen dagegen pruefen."""
    for rel, p in resource_map(patterns).items():
        if p.endswith(".py"):
            with open(p, "rb") as fh:
                ast.parse(fh.read(), p, feature_version=(3, 12))


# --------------------------------------------------------------------------------------------- Symbole
def icon_png(kind="reedit"):
    """PNG-Symbol (512 px) im Bauordner oder None ohne Pillow. kind='installer': mit Pfeil-Plakette."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("Hinweis: Pillow fehlt, Programme ohne eigenes Symbol (pip install pillow).")
        return None
    import baue_programm                                   # tools/reedit (make_icon zeichnet den kleinen F1)
    baue_programm.make_icon()
    src = os.path.join(baue_programm.BUILD, "reedit.png")
    os.makedirs(BUILD, exist_ok=True)
    out = os.path.join(BUILD, "%s.png" % kind)
    im = Image.open(src).convert("RGBA")
    if kind == "installer":
        d = ImageDraw.Draw(im)
        d.ellipse((300, 300, 500, 500), fill=(255, 255, 255, 255))
        d.ellipse((312, 312, 488, 488), fill=(36, 160, 90, 255))
        d.rectangle((386, 340, 414, 420), fill=(255, 255, 255, 255))
        d.polygon([(350, 410), (450, 410), (400, 462)], fill=(255, 255, 255, 255))
    im.save(out)
    return out


def icon_ico(kind="reedit"):
    png = icon_png(kind)
    if not png:
        return None
    from PIL import Image
    ico = png[:-4] + ".ico"
    Image.open(png).save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico


def icon_icns(kind="reedit"):
    """PNG-basiertes .icns (laeuft auch unter Windows) oder None ohne Pillow."""
    import io
    import struct
    png = icon_png(kind)
    if not png:
        return None
    from PIL import Image
    im = Image.open(png).convert("RGBA")
    body = b""
    for typ, size in ((b"ic09", 512), (b"ic08", 256), (b"ic07", 128), (b"ic14", 512), (b"ic13", 256)):
        buf = io.BytesIO()
        im.resize((size, size), Image.LANCZOS).save(buf, "PNG")
        body += typ + struct.pack(">I", 8 + len(buf.getvalue())) + buf.getvalue()
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


# --------------------------------------------------------------------------------------------- Texte
def disclaimer_texts():
    """(deutsch, englisch) aus reconnect_f1_installer; prueft dabei, dass die Versionen zusammenpassen."""
    sys.path.insert(0, HERE)
    import reconnect_f1_installer as zi
    if zi.VERSION != VERSION_TEXT:
        raise SystemExit("Versionen passen nicht: reconnect_f1_installer.VERSION=%r, build_programs=%r"
                         % (zi.VERSION, VERSION_TEXT))
    return zi.DISCLAIMER_DE.strip("\n"), zi.DISCLAIMER.strip("\n")


LICENSE_DIR = os.path.join(ROOT, "installer", "licenses")


# --------------------------------------------------------------------------------------------- PyInstaller
def version_file(name, exe, description):
    os.makedirs(BUILD, exist_ok=True)
    nums = tuple(int(x) for x in VERSION_NUM.split("."))
    text = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=%(n)r, prodvers=%(n)r, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
                    date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'AdTurntables'),
    StringStruct('FileDescription', %(desc)r),
    StringStruct('FileVersion', %(ver)r),
    StringStruct('InternalName', %(name)r),
    StringStruct('LegalCopyright', 'MIT License'),
    StringStruct('OriginalFilename', %(exe)r),
    StringStruct('ProductName', %(prod)r),
    StringStruct('ProductVersion', %(ver)r)])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
""" % {"n": nums, "desc": description, "ver": VERSION_TEXT, "name": name, "exe": exe, "prod": PRODUCT}
    p = os.path.join(BUILD, name + "_version.txt")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    return p


def pyinstaller(name, starter, patterns, description, icon=None, exclude=(), distpath=DIST_WIN, extra=()):
    """extra: [(Quelldatei, Zielordner unter <RES>)] zusaetzlich (z. B. die fertige ReEdit.exe im Installer)."""
    work = os.path.join(BUILD, "pyi_" + name)
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
            "--name", name, "--distpath", distpath, "--workpath", work, "--specpath", work,
            "--version-file", version_file(name, name + ".exe", description)]
    if icon:
        args += ["--icon", icon]
    for mod in sorted(LOCAL_MODULES | set(exclude)):
        args += ["--exclude-module", mod]                 # kommen als Daten mit bzw. werden nicht gebraucht
    for mod in hidden_imports(patterns, exclude):
        args += ["--hidden-import", mod]
    for src, dest in list(resource_files(patterns)) + list(extra):
        args += ["--add-data", "%s%s%s" % (src, os.pathsep, dest)]
    args.append(os.path.join(ROOT, *starter.split("/")))
    print("PyInstaller:", name, "(%d Ressourcen)" % len(resource_files(patterns)))
    subprocess.run(args, check=True)
    exe = os.path.join(distpath, name + (".exe" if os.name == "nt" else ""))
    n = ni_guard_exe(exe)
    print("  %s: %.1f MB, %d Teile geprueft (keine NI-Firmware)" % (exe, os.path.getsize(exe) / 1e6, n))
    return exe


# Kein HTTPS noetig (Re:Edit spricht nur mit 127.0.0.1): ohne ssl/_hashlib kommt OpenSSL nicht mit in die EXE,
# hashlib nimmt dann seine eingebauten SHA-Funktionen.
NO_SSL = ("ssl", "_ssl", "_hashlib")


WIN_OUT = os.path.join(RELEASE, "F1-ReConnect-%s-Windows.exe" % VERSION_TAG)


def build_windows():
    if os.name != "nt":
        print("Hinweis: die Windows-Programme werden unter Windows gebaut (hier entstehen Programme fuer", sys.platform + ").")
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit("PyInstaller fehlt: python -m pip install pyinstaller")
    disclaimer_texts()                                    # Versionen pruefen
    check_py312(RES_INSTALLER)
    print("Ressourcen geprueft:", ni_guard_files(RES_INSTALLER), "Dateien, keine NI-Firmware")
    os.makedirs(DIST_WIN, exist_ok=True)
    for old in ("ReConnect-F1-Installer.exe", "ReEdit.exe"):
        p = os.path.join(DIST_WIN, old)
        if os.path.exists(p):
            os.remove(p)
    # 1. Re:Edit (kommt danach in den Installer)
    reedit = pyinstaller("ReEdit", STARTER_REEDIT, RES_REEDIT, "Re:Edit - MIDI editor for Re:Connect F1",
                         icon_ico("reedit"), exclude=("tkinter", "_tkinter") + NO_SSL)
    # 2. Installer mit ReEdit.exe (<RES>/reedit_app) und Pythons Lizenztext (<RES>/installer/licenses)
    extra = [(reedit, "reedit_app")]
    pylic = os.path.join(sys.base_prefix, "LICENSE.txt")
    if os.path.isfile(pylic):
        os.makedirs(BUILD, exist_ok=True)
        dst = os.path.join(BUILD, "Python-LICENSE.txt")
        shutil.copyfile(pylic, dst)
        extra.append((dst, "installer/licenses"))
    inst = pyinstaller("ReConnect-F1-Installer", STARTER_INSTALLER, RES_INSTALLER,
                       "Re:Connect F1 Installer", icon_ico("installer"), exclude=NO_SSL, extra=extra)
    os.makedirs(RELEASE, exist_ok=True)
    shutil.copyfile(inst, WIN_OUT)
    print("Fertig: %s (%.1f MB)" % (WIN_OUT, os.path.getsize(WIN_OUT) / 1e6))


if __name__ == "__main__":
    build_windows()
