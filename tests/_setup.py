"""Gemeinsame Hilfen fuer die F1-Tests: Importpfad, Projektpfade, synthetische F1-Images (ohne NI-Daten).

Aufruf (Projektordner):  python -I -m unittest discover -s tests -v
"""
import os
import struct
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools", "f1dfu")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

from f1 import image  # noqa: E402

# echte Images im Projekt (optional; Tests mit ihnen werden sonst uebersprungen)
ORIGINAL_FULL = os.path.join(ROOT, "work", "original", "f1_ni_original.bin")   # tools/f1_patch/aus_ni_firmware.py
ORIGINAL_CUT = os.path.join(ROOT, "reference", "f1_fw_000B_DeviceUpdater170_raw.bin")
STAGE1 = os.path.join(ROOT, "work", "stage1", "f1_stage1_raw.bin")
STAGE2 = os.path.join(ROOT, "work", "stage2", "f1_stage2_raw.bin")

# Zwischendateien nur im Projekt (Regel: Firmware-Bytes nicht nach %TEMP%)
WORK_TMP = os.path.join(ROOT, "work", "tmp", "tests")

F1_IDS = ((0x17CC, 0x1120), (0x17CC, 0x1122))


def tmpdir():
    os.makedirs(WORK_TMP, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=WORK_TMP)


def _desc(vid, pid, bcd=0x000B):
    return struct.pack("<BBHBBBBHHHBBBB", 18, 1, 0x0200, 0xEF, 2, 1, 64, vid, pid, bcd, 1, 2, 6, 1)


def make_readable(seed=1, ids=F1_IDS, length=image.F1_IMAGE_LENGTH, ncores=1, version=0):
    """Synthetisches, gueltiges Image (lesbare Fassung) im F1-Format: Kopf, Kern ab 40, Deskriptoren, CRCs."""
    table = 7 * 4 + ncores * 12
    words_total = (length - table) // 4
    body = bytearray()
    x = seed
    for _ in range(words_total):
        x = (x * 1103515245 + 12345) & 0xFFFFFFFF
        body += struct.pack("<I", x & 0xFEFEFEFE)      # kein zufaelliges 12 01 ... Muster
    for n, (vid, pid) in enumerate(ids):
        body[0x200 + n * 0x40:0x200 + n * 0x40 + 18] = _desc(vid, pid)
    hdr = struct.pack("<7I", image.TAG, 0, 0, length, version, length, ncores)
    per = words_total // ncores
    for c in range(ncores):
        hdr += struct.pack("<3I", table + c * per * 4, 2, per)
    v = (hdr + bytes(body)).ljust(length, b"\x00") + b"\x00" * 4
    return image.with_crcs(v)


def make_raw(pad=True, **kw):
    raw = image.bitrev(make_readable(**kw))
    if pad:
        raw += b"\x00" * (-len(raw) % image.FLASH_PAGE)
    return raw


def write_file(path, data):
    with open(path, "wb") as fh:
        fh.write(data)


def read_file(path):
    with open(path, "rb") as fh:
        return fh.read()


def known_with(*raws, roles=None):
    """Whitelist-dict wie known.load(), mit dem Original und den gegebenen Images."""
    from f1 import known
    k = known.original_only()
    for n, r in enumerate(raws):
        k[known.sha256(r)] = {"name": "Test %d" % n, "rolle": (roles or ["stufe1"] * len(raws))[n]}
    return k
