"""XMOS-Update-Image des Z2: Kopf lesen, Pruefsummen pruefen und neu setzen.

Zwei Fassungen eines Images:
  roh      so wie es im SPI-Flash liegt und per DFU uebertragen wird: jedes Byte bit-gespiegelt
  lesbar   Bits je Byte zurueckgespiegelt; 32-Bit-Woerter little-endian, Code direkt disassemblierbar

Kopf (lesbare Fassung, Wortindex). Layout der XMOS-Tools <= 12 (Tag 0x01A551E5):
  0 Tag 0x01A551E5   1 Seiten-CRC   2 Image-CRC   3 Image-Groesse   4 Version   5 Image-Laenge
  6 Anzahl Kern-Images, danach je Kern [Offset, Flags, Wortanzahl]
Quelle des Layouts: XMOS-Mitarbeiter auf xcore.com (t=5041) und libflash (xcore/sc_flash, flashlib.c).

CRC = Befehl crc32 des XCore (Poly 0xEDB88320, Start 0xFFFFFFFF, wortweise, LSB zuerst),
am Ende ein Nullwort angehaengt, Ergebnis invertiert. Am Original-Image des Z2 nachgerechnet:
  Seiten-CRC  ueber Bytes 0x10 .. 0x100
  Image-CRC   ueber Bytes 0x10 .. Laenge
(Das XMOS-Forum nennt als Start "Wort 3" = 0x0C; fuer dieses Image passt nur 0x10. Massgeblich ist der Test
gegen das echte Image, siehe tests/test_firmware_dump.py.)
"""
import struct
from dataclasses import dataclass, field

TAG = 0x01A551E5
RAW_TAG_BYTES = bytes.fromhex("a78aa580")   # Tag in der rohen (bit-gespiegelten) Fassung
POLY = 0xEDB88320
CRC_START = 0x10
PAGE_END = 0x100
HEADER_WORDS = 7

_REV = bytes(int("{:08b}".format(i)[::-1], 2) for i in range(256))


def bitrev(data):
    """Spiegelt die Bits jedes Bytes (roh <-> lesbar; die Operation ist ihre eigene Umkehrung)."""
    return bytes(data).translate(_REV)


def crc_step(crc, word):
    """Ein crc32-Befehl des XCore: 32 Datenbits LSB zuerst in das Register schieben."""
    for b in range(32):
        top = crc & 1
        crc = (crc >> 1) | (((word >> b) & 1) << 31)
        if top:
            crc ^= POLY
    return crc


def xmos_crc(readable, start, end):
    """CRC im XMOS-Image-Stil ueber readable[start:end] (Laenge Vielfaches von 4)."""
    if start % 4 or end % 4 or end < start:
        raise ValueError("CRC-Bereich muss wortweise sein: %#x..%#x" % (start, end))
    if end > len(readable):
        raise ValueError("CRC-Bereich %#x..%#x reicht ueber die Daten (%#x Byte)" % (start, end, len(readable)))
    crc = 0xFFFFFFFF
    for (w,) in struct.iter_unpack("<I", readable[start:end]):
        crc = crc_step(crc, w)
    return crc_step(crc, 0) ^ 0xFFFFFFFF


@dataclass
class Header:
    tag: int
    page_crc: int
    image_crc: int
    size: int
    version: int
    length: int
    ncores: int = 0
    cores: list = field(default_factory=list)   # [(offset, flags, words)]


def parse_header(readable):
    if len(readable) < HEADER_WORDS * 4:
        raise ValueError("zu kurz fuer einen Image-Kopf")
    w = struct.unpack_from("<%dI" % HEADER_WORDS, readable, 0)
    h = Header(*w[:6])
    h.ncores = w[6]
    if 1 <= h.ncores <= MAX_CORES and len(readable) >= core_table_end(h.ncores):
        for i in range(h.ncores):
            h.cores.append(struct.unpack_from("<3I", readable, HEADER_WORDS * 4 + i * 12))
    return h


MAX_CORES = 8


def core_table_end(ncores):
    return HEADER_WORDS * 4 + ncores * 12


def image_end(h):
    """Bytes, die zum Image gehoeren: Laenge plus ein Abschlusswort (im Original 0, von keiner CRC erfasst)."""
    return h.length + 4


def padded_size(h, block=64):
    n = image_end(h)
    return n + (-n % block)


def page_crc(readable):
    return xmos_crc(readable, CRC_START, PAGE_END)


def image_crc(readable, length=None):
    if length is None:
        length = parse_header(readable).length
    return xmos_crc(readable, CRC_START, length)


def problems(readable):
    """Liste aller Abweichungen; leer = Image ist gueltig."""
    out = []
    try:
        h = parse_header(readable)
    except ValueError as e:
        return [str(e)]
    if h.tag != TAG:
        out.append("Tag %08x statt %08x" % (h.tag, TAG))
        return out
    if h.size != h.length:
        out.append("Groesse %#x und Laenge %#x verschieden" % (h.size, h.length))
    if h.length % 4 or h.length < PAGE_END or image_end(h) > len(readable):
        out.append("Laenge %#x passt nicht zu %#x Byte Daten (Image braucht Laenge + 4)" % (h.length, len(readable)))
        return out
    if not 1 <= h.ncores <= MAX_CORES or core_table_end(h.ncores) > PAGE_END:
        out.append("Anzahl Kern-Images %d unplausibel" % h.ncores)
        return out
    p = page_crc(readable)
    if p != h.page_crc:
        out.append("Seiten-CRC %08x, erwartet %08x" % (h.page_crc, p))
    i = image_crc(readable, h.length)
    if i != h.image_crc:
        out.append("Image-CRC %08x, erwartet %08x" % (h.image_crc, i))
    for n, (off, _flags, words) in enumerate(h.cores):
        if off < core_table_end(h.ncores) or off % 4 or off + words * 4 > h.length:
            out.append("Kern %d (%#x + %d Woerter) liegt ausserhalb des Images" % (n, off, words))
    return out


Z2_VID, Z2_PID = 0x17CC, 0x1130


def is_for_z2(readable):
    """True, wenn das Image den Laufzeit-Geraete-Deskriptor des Z2 (17CC:1130) enthaelt."""
    return any(vid == Z2_VID and pid == Z2_PID for vid, pid, _ in usb_ids(readable))


def transfer_problems(raw):
    """Pruefungen fuer eine Datei, die per DFU gesendet werden soll (rohe Fassung).

    Zusaetzlich zu problems(): nur Z2-Images, und nach dem Image hoechstens Null-Auffuellung bis zur Blockgrenze."""
    readable = bitrev(raw)
    p = problems(readable)
    if p:
        return p
    h = parse_header(readable)
    if not is_for_z2(readable):
        ids = ", ".join("%04x:%04x" % (v, pid) for v, pid, _ in usb_ids(readable)) or "keine"
        return ["Image ist nicht fuer den Z2 (17CC:1130); USB-IDs im Image: %s" % ids]
    if len(raw) > padded_size(h):
        return ["Datei hat %d Byte, das Image nur %d (mit Auffuellung %d) - ueberzaehlige Daten" % (
            len(raw), image_end(h), padded_size(h))]
    if any(raw[image_end(h):]):
        return ["Auffuellung nach dem Image ist nicht Null"]
    return []


def is_valid(readable):
    return not problems(readable)


def with_crcs(readable):
    """Setzt Seiten- und Image-CRC neu (lesbare Fassung rein, lesbare Fassung raus)."""
    v = bytearray(readable)
    h = parse_header(v)
    struct.pack_into("<I", v, 4, page_crc(v))
    struct.pack_into("<I", v, 8, image_crc(v, h.length))
    return bytes(v)


def pack(readable):
    """Lesbare Fassung -> rohe Fassung mit frischen CRCs. Wirft ValueError, wenn danach etwas nicht stimmt."""
    v = with_crcs(readable)
    p = problems(v)
    if p:
        raise ValueError("; ".join(p))
    return bitrev(v)


def usb_ids(readable):
    """Alle (VID, PID, bcdDevice) aus Geraete-Deskriptoren, die im Image als Daten liegen."""
    out = []
    i = readable.find(b"\x12\x01")
    while i >= 0:
        d = readable[i:i + 18]
        if len(d) == 18 and d[2:4] in (b"\x00\x02", b"\x10\x01", b"\x00\x01") and d[7] in (8, 16, 32, 64):
            out.append(struct.unpack_from("<HHH", d, 8))
        i = readable.find(b"\x12\x01", i + 1)
    return out


def find_images(blob):
    """Sucht rohe XMOS-Images in einer beliebigen Datei (z. B. NIs DeviceUpdater.exe).

    Liefert je Fund ein dict: offset, header, problems, usb_ids, raw (die rohen Bytes des Images).
    Kandidaten, deren Kopf zu keinem Image passt (zufaelliges Tag-Muster), werden uebergangen; beschaedigte
    Images mit plausiblem Kopf erscheinen mit ihren problems."""
    found = []
    i = blob.find(RAW_TAG_BYTES)
    while i >= 0:
        if len(blob) - i >= HEADER_WORDS * 4:
            h = parse_header(bitrev(blob[i:i + PAGE_END]))
            if PAGE_END <= h.length and h.length == h.size and h.length % 4 == 0 and 1 <= h.ncores <= MAX_CORES:
                raw = blob[i:i + image_end(h)]
                readable = bitrev(raw)
                p = problems(readable)
                if len(raw) == image_end(h):
                    h = parse_header(readable)
                found.append({"offset": i, "header": h, "problems": p, "usb_ids": usb_ids(readable), "raw": raw})
        i = blob.find(RAW_TAG_BYTES, i + 1)
    return found
