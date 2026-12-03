"""XMOS-Update-Image des F1: Kopf lesen, Pruefsummen pruefen, F1-spezifische Pruefungen.

F1-Fassung von tools/ni_xmos_tools/z2/image.py. Format, Tag, Bitspiegelung und CRC sind wie beim Z2 [B: am
Original-Image des F1 nachgerechnet, ANALYSE.md 22.11.2026: Seiten-CRC 7cc59a86, Image-CRC 1c972a2d].

Zwei Fassungen eines Images:
  roh      so wie es im SPI-Flash liegt und per DFU uebertragen wird: jedes Byte bit-gespiegelt
  lesbar   Bits je Byte zurueckgespiegelt; 32-Bit-Woerter little-endian

Kopf (lesbare Fassung, Wortindex): 0 Tag 0x01A551E5, 1 Seiten-CRC, 2 Image-CRC, 3 Groesse, 4 Version, 5 Laenge,
6 Anzahl Kern-Images, danach je Kern [Offset, Flags, Wortanzahl].
CRC = crc32-Befehl des XCore (Poly 0xEDB88320, Start 0xFFFFFFFF, wortweise, LSB zuerst), Nullwort angehaengt,
Ergebnis invertiert. Seiten-CRC ueber 0x10..0x100, Image-CRC ueber 0x10..Laenge.

F1-Pruefungen (transfer_problems), alle [B] an Original, Stufe 1 und Stufe 2 gemessen:
  - 1 Kern-Image, Kopf-Laenge = Groesse = 0xBD80, Kern ab Offset 40 mit 12118 Woertern (Ladebereich 0x10000-0x1BD58).
    Die Groesse muss gleich bleiben: der DFU-Merker dp[0x612] = 0x1C72C liegt direkt hinter dem bss und muss beim
    Booten unberuehrt bleiben, sonst ginge der Neustart in den DFU-Modus (0xF2) verloren (ANALYSE.md, Entscheidung 3).
  - Geraete-Deskriptoren im Image nur 17CC:1120 (Laufzeit) und 17CC:1122 (DFU-Modus), beide vorhanden.
  - Datei = volle xflash-Ausgabe: Image (Laenge + Abschlusswort = 0xBD84) mit Nullen auf volle 256-Byte-Flashseiten
    aufgefuellt = 0xBE00 Byte = 760 DFU-Bloecke zu 64 Byte.
"""
import struct
from dataclasses import dataclass, field

TAG = 0x01A551E5
RAW_TAG_BYTES = bytes.fromhex("a78aa580")   # Tag in der rohen (bit-gespiegelten) Fassung
POLY = 0xEDB88320
CRC_START = 0x10
PAGE_END = 0x100
HEADER_WORDS = 7
MAX_CORES = 8

# --- F1 ---------------------------------------------------------------------------------------------
F1_VID = 0x17CC
F1_PID_RUNTIME = 0x1120
F1_PID_DFU = 0x1122
F1_IDS = {(F1_VID, F1_PID_RUNTIME), (F1_VID, F1_PID_DFU)}
F1_NCORES = 1
F1_IMAGE_LENGTH = 0xBD80        # Kopf-Laenge/-Groesse des NI-Images und aller Stufen [B]
FLASH_PAGE = 0x100              # xflash fuellt auf volle Seiten auf [B: 0xBD84 -> 0xBE00]
F1_FILE_LENGTH = 0xBE00         # volle xflash-Ausgabe = 760 * 64
DFU_BLOCK = 64                  # wTransferSize des F1 (Funktionsdeskriptor 07 21 07 FA00 4000) [B]
LOAD_BASE = 0x10000
DFU_MARKER = 0x1C72C            # dp[0x612], muss ausserhalb des Ladebereichs bleiben [B LANDKARTE_SPEICHER_BAU]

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


_TABLES = None


def _tables():
    """crc_step ist linear in (crc, word) - Test CrcTest.test_fast_equals_reference. Daher reicht je Byte-Stelle
    eine Tabelle: crc_step(c, w) = XOR der Beitraege der 4 crc-Bytes und der 4 Wort-Bytes."""
    global _TABLES
    if _TABLES is None:
        tc = [[crc_step(b << (8 * k), 0) for b in range(256)] for k in range(4)]
        tw = [[crc_step(0, b << (8 * k)) for b in range(256)] for k in range(4)]
        _TABLES = (tc, tw)
    return _TABLES


def crc_step_fast(crc, word):
    (c0, c1, c2, c3), (w0, w1, w2, w3) = _tables()
    return (c0[crc & 0xFF] ^ c1[(crc >> 8) & 0xFF] ^ c2[(crc >> 16) & 0xFF] ^ c3[crc >> 24]
            ^ w0[word & 0xFF] ^ w1[(word >> 8) & 0xFF] ^ w2[(word >> 16) & 0xFF] ^ w3[word >> 24])


def xmos_crc(readable, start, end):
    if start % 4 or end % 4 or end < start:
        raise ValueError("CRC-Bereich muss wortweise sein: %#x..%#x" % (start, end))
    if end > len(readable):
        raise ValueError("CRC-Bereich %#x..%#x reicht ueber die Daten (%#x Byte)" % (start, end, len(readable)))
    crc = 0xFFFFFFFF
    step = crc_step_fast
    for (w,) in struct.iter_unpack("<I", readable[start:end]):
        crc = step(crc, w)
    return step(crc, 0) ^ 0xFFFFFFFF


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


def core_table_end(ncores):
    return HEADER_WORDS * 4 + ncores * 12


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


def image_end(h):
    """Bytes, die zum Image gehoeren: Laenge plus ein Abschlusswort (von keiner CRC erfasst)."""
    return h.length + 4


def file_length(h):
    """Laenge der vollen xflash-Ausgabe: Image auf volle Flashseiten aufgefuellt."""
    n = image_end(h)
    return n + (-n % FLASH_PAGE)


def page_crc(readable):
    return xmos_crc(readable, CRC_START, PAGE_END)


def image_crc(readable, length=None):
    if length is None:
        length = parse_header(readable).length
    return xmos_crc(readable, CRC_START, length)


def problems(readable):
    """Allgemeine XMOS-Pruefung (wie Z2): Liste aller Abweichungen; leer = Image ist gueltig."""
    out = []
    try:
        h = parse_header(readable)
    except ValueError as e:
        return [str(e)]
    if h.tag != TAG:
        return ["Tag %08x statt %08x" % (h.tag, TAG)]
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


def is_valid(readable):
    return not problems(readable)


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


def f1_id_problems(readable):
    ids = {(v, p) for v, p, _ in usb_ids(readable)}
    names = ", ".join("%04x:%04x" % x for x in sorted(ids)) or "keine"
    out = []
    if ids - F1_IDS:
        out.append("Image enthaelt fremde USB-IDs (%s), erlaubt sind nur 17cc:1120 und 17cc:1122" % names)
    for vid, pid in sorted(F1_IDS - ids):
        out.append("Image ist nicht fuer den F1: Deskriptor %04x:%04x fehlt (USB-IDs im Image: %s)" % (vid, pid, names))
    return out


def transfer_problems(raw):
    """Strukturpruefung fuer eine Datei, die per DFU an den F1 gesendet werden soll (rohe Fassung).

    Prueft NICHT die Hash-Whitelist (das macht known.check / dfu.Device.download)."""
    if len(raw) < PAGE_END:
        return ["Datei hat nur %d Byte" % len(raw)]
    readable = bitrev(raw)
    p = problems(readable)
    if p:
        if raw[:4] == struct.pack("<I", TAG):
            p.append("Datei sieht nach der lesbaren Fassung aus; gesendet wird nur die rohe (bit-gespiegelte)")
        return p
    h = parse_header(readable)
    out = []
    if h.ncores != F1_NCORES:
        out.append("%d Kern-Images, der F1 hat genau %d" % (h.ncores, F1_NCORES))
    if h.length != F1_IMAGE_LENGTH:
        out.append("Image-Laenge %#x statt %#x: die Groesse darf sich nicht aendern (DFU-Merker 0x1C72C)"
                   % (h.length, F1_IMAGE_LENGTH))
    for n, (off, _flags, words) in enumerate(h.cores):
        end = LOAD_BASE + words * 4
        if end > DFU_MARKER:
            out.append("Kern %d laedt bis %#x und trifft den DFU-Merker %#x" % (n, end, DFU_MARKER))
    out += f1_id_problems(readable)
    if len(raw) != F1_FILE_LENGTH or len(raw) != file_length(h):
        hint = ""
        if len(raw) == image_end(h):
            hint = " (Ausschnitt ohne Auffuellung, z. B. aus DeviceUpdater.exe: mit 'auffuellen' auf 0xBE00 bringen)"
        out.append("Datei hat %d Byte (%#x), erwartet wird die volle xflash-Ausgabe %d Byte (%#x)%s"
                   % (len(raw), len(raw), F1_FILE_LENGTH, F1_FILE_LENGTH, hint))
    elif any(raw[image_end(h):]):
        out.append("Auffuellung nach dem Image (ab %#x) ist nicht Null" % image_end(h))
    return out


def pad_to_file(raw):
    """Gueltiger Ausschnitt (Laenge + 4) -> volle xflash-Form mit Null-Auffuellung (nur Datei, kein Geraet)."""
    h = parse_header(bitrev(raw[:PAGE_END]))
    if len(raw) != image_end(h):
        raise ValueError("Datei hat %d Byte, Image laut Kopf %d" % (len(raw), image_end(h)))
    return raw + b"\x00" * (file_length(h) - len(raw))


def with_crcs(readable):
    """Setzt Seiten- und Image-CRC neu (lesbare Fassung rein, lesbare Fassung raus)."""
    v = bytearray(readable)
    h = parse_header(v)
    struct.pack_into("<I", v, 4, page_crc(v))
    struct.pack_into("<I", v, 8, image_crc(v, h.length))
    return bytes(v)
