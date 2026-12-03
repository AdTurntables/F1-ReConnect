"""Re:Edit - Belegungstabelle des F1 (Stufe 4): Format, Standardbelegung, JSON <-> Bytes, Pruefung und
Einsetzen in ein fertiges Stufe-4-Image (ohne Neubau, ohne xTIMEcomposer).

Das Format steht gleichlautend in tools/f1_patch/stage4/f1midi.h (C-Seite). test_f1midi.c vergleicht die
C-Standardtabelle mit default_table() (work/stage4/test/default_cfg.bin).

Tabelle im Kern ab CFG_ADDR (frueher tote Werkstest-Funktion fn_1681c, nur aus Testmodus 1 erreichbar,
seit Stufe 1 aus), CFG_SIZE Byte, Rest des Bereichs bis 0x16E74 = 0:
  0   'RED1'                          4  Version 1, Flags, SHIFT-Slot, 0
  8   Anzeige Kanal/CC, Roh-LED-Kanal, Dump Kanal/CC, 0, 0, 0
  16  Tasten 32 Slots x 2 Ebenen x 4 B [Typ|Umschalter<<2|Kanal<<4, Nummer, Wert an, Wert aus]
  272 LED je Slot [aus, an]           336 Regler 8 x 2 Ebenen x 4 B [Typ|Kanal<<4, CC, min, max]
  400 Encoder 2 Ebenen x 4 B [Typ|Kanal<<4, CC, Modus, 0]     408 Name (24 B ASCII)

Image einsetzen (patch_image): lesbare Fassung, Tabelle in den Kern schreiben, das Pruefwort (letztes Kernwort)
so neu rechnen, dass die Image-CRC gleich bleibt (genau das macht xflash beim Bau), dann Seiten-/Image-CRC
pruefen. Ergebnis = Byte fuer Byte, was build_f1.sh aus demselben Kern bauen wuerde (Test: test_f1cfg.py).
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "f1dfu"))
from f1 import image  # noqa: E402

LOAD_BASE = 0x10000
CFG_ADDR = 0x1681C
CFG_REGION_END = 0x16E74
ANIM_ADDR = 0x16BB0            # fester Animations-Blob (Startanimation) hinter der Tabelle - nie aendern
CFG_SIZE = 912                 # Format 2 (mit Pad-Baenken); Format 1 = 432 Byte (nur lesen)
CFG_SIZE_V1 = 432
MAGIC = b"RED1"
VERSION = 2

F_SHIFT = 1
F_LOCAL_LED = 2
F_BANKS = 4
O_BANK, BANK_SIZE = 432, 160   # Bank b (2..4): O_BANK + (b-2)*BANK_SIZE: Pads 16 x 2 Ebenen x 4 B, dann LED 16 x 2
PADS = ["pad%d" % (i + 1) for i in range(16)]
T_OFF, T_NOTE, T_CC, T_PC = 0, 1, 2, 3
TYPES = {"aus": T_OFF, "note": T_NOTE, "cc": T_CC, "pc": T_PC}
TYPE_NAMES = {v: k for k, v in TYPES.items()}
ENC_MODES = {"relativ": 0, "relativ64": 1, "absolut": 2}
ENC_MODE_NAMES = {v: k for k, v in ENC_MODES.items()}

O_BTN, O_LED, O_ANA, O_ENC, O_NAME = 16, 272, 336, 400, 408
NAME_LEN = 24

# Slot -> (Schluessel, Anzeigename); Slot = (Report-Byte - 1) * 8 + (7 - Bit)
SLOTS = {}
for _i in range(16):
    SLOTS[_i] = ("pad%d" % (_i + 1), "Pad %d" % (_i + 1))
SLOTS.update({16: ("shift", "SHIFT"), 17: ("reverse", "REVERSE"), 18: ("type", "TYPE"), 19: ("size", "SIZE"),
              20: ("browse", "BROWSE"), 21: ("enc_push", "Encoder drücken"),
              24: ("stop1", "Stop 1"), 25: ("stop2", "Stop 2"), 26: ("stop3", "Stop 3"), 27: ("stop4", "Stop 4"),
              28: ("sync", "SYNC"), 29: ("quant", "QUANT"), 30: ("capture", "CAPTURE")})
SLOT_BY_KEY = {k: s for s, (k, _) in SLOTS.items()}
SLOT_LABEL_EN = {21: "Encoder push"}                         # englische Anzeigenamen, wo sie abweichen
LED_SLOTS = {s for s in SLOTS if s != 21}                     # Encoder-Druck hat keine LED
ANALOG = ["knob1", "knob2", "knob3", "knob4", "fader1", "fader2", "fader3", "fader4"]


class Msg(str):
    """Meldung: der Text selbst ist deutsch (wie bisher), die englische Fassung steht in .en."""
    def __new__(cls, de, en=None):
        s = str.__new__(cls, de)
        s.en = str(de) if en is None else str(en)
        return s

    def text(self, lang="de"):
        return self.en if lang == "en" else str(self)


def _en(x):
    return getattr(x, "en", str(x))


def _cat(w, de, en):
    """Meldungsteil anhaengen (beide Sprachen)."""
    return Msg(str(w) + de, _en(w) + en)


def _label(s):
    return Msg(SLOTS[s][1], SLOT_LABEL_EN.get(s, SLOTS[s][1]))


def _layer(w, l):
    return Msg("%s Ebene %d" % (w, l), "%s layer %d" % (_en(w), l))


class CfgError(ValueError):
    """Fehler in Belegung/Tabelle/Image. str(e) und .de deutsch, .en englisch, e.text(lang) je Sprache."""
    def __init__(self, de, en=None):
        super().__init__(str(de))
        self.de = str(de)
        self.en = _en(de) if en is None else str(en)

    def text(self, lang="de"):
        return self.en if lang == "en" else self.de


def _join(problems):
    return Msg("; ".join(problems), "; ".join(_en(p) for p in problems))


# ---------------------------------------------------------------- JSON-Form (Re:Edit) <-> Bytes
def default_mapping():
    """Standardbelegung = Stufe 2/3 (Noten 36-66, CC 20-27, Encoder CC 16 relativ, alles Kanal 1)."""
    btn = {}
    for s, (key, _) in SLOTS.items():
        e = {"typ": "note", "kanal": 1, "nummer": 36 + s, "an": 127, "aus": 0, "umschalter": False}
        btn[key] = {"ebene": [dict(e), dict(e)], "led_aus": 0, "led_an": 127}
    ana = {}
    for i, key in enumerate(ANALOG):
        e = {"typ": "cc", "kanal": 1, "nummer": 20 + i, "min": 0, "max": 127}
        ana[key] = {"ebene": [dict(e), dict(e)]}
    enc = {"ebene": [{"typ": "cc", "kanal": 1, "nummer": 16, "modus": "relativ"} for _ in range(2)]}
    baenke = []
    for b in range(3):                          # Baenke 2..4: Pads Note 36-51 auf Kanal 2..4
        bank = {}
        for i, key in enumerate(PADS):
            e = {"typ": "note", "kanal": b + 2, "nummer": 36 + i, "an": 127, "aus": 0, "umschalter": False}
            bank[key] = {"ebene": [dict(e), dict(e)], "led_aus": 0, "led_an": 127}
        baenke.append(bank)
    return {"format": 1, "name": "Standard (Stufe 2/3)", "shift_umschalter": False, "lokale_leds": False,
            "pad_baenke": False,
            "anzeige": {"kanal": 1, "cc": 100}, "roh_led_kanal": 2, "dump": {"kanal": 16, "cc": 127},
            "tasten": btn, "regler": ana, "encoder": enc, "baenke": baenke}


def _btn_bytes(e, w):
    ty = _typ(e.get("typ", "aus"), TYPES, w)
    ch = _int(e.get("kanal", 1), 1, 16, _cat(w, " Kanal", " channel")) - 1
    b0 = ty | (4 if e.get("umschalter", False) else 0) | (ch << 4)
    return bytes([b0, _int(e.get("nummer", 0), 0, 127, _cat(w, " Nummer", " number")),
                  _int(e.get("an", 127), 0, 127, _cat(w, " Wert an", " on value")),
                  _int(e.get("aus", 0), 0, 127, _cat(w, " Wert aus", " off value"))])


def _btn_dict(b0, num, on, off):
    return {"typ": TYPE_NAMES[b0 & 3], "kanal": (b0 >> 4) + 1, "nummer": num, "an": on, "aus": off,
            "umschalter": bool(b0 & 4)}


def _int(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise CfgError("%s: %r liegt nicht in %d..%d" % (what, v, lo, hi),
                       "%s: %r is not in %d..%d" % (_en(what), v, lo, hi))
    return v


def _typ(v, allowed, what):
    if v not in allowed:
        raise CfgError("%s: Typ %r nicht erlaubt (%s)" % (what, v, ", ".join(sorted(allowed))),
                       "%s: type %r not allowed (%s)" % (_en(what), v, ", ".join(sorted(allowed))))
    return TYPES[v]


def encode(m):
    """JSON-Belegung -> Tabelle (bytes, CFG_SIZE). Fehlende Elemente = Standard; Fehler -> CfgError."""
    d = default_mapping()
    if not isinstance(m, dict):
        raise CfgError("Belegung muss ein Objekt sein", "Mapping must be an object")
    if m.get("format", 1) != 1:
        raise CfgError("unbekanntes Format %r" % m.get("format"), "unknown format %r" % m.get("format"))
    c = bytearray(CFG_SIZE)
    c[0:4] = MAGIC
    c[4] = VERSION
    flags = 0
    if m.get("shift_umschalter", False):
        flags |= F_SHIFT
    if m.get("lokale_leds", False):
        flags |= F_LOCAL_LED
    if m.get("pad_baenke", False):
        flags |= F_BANKS
    c[5] = flags
    c[6] = 16
    disp = m.get("anzeige", d["anzeige"])
    dump = m.get("dump", d["dump"])
    c[8] = _int(disp.get("kanal", 1), 1, 16, Msg("Anzeige Kanal", "Display channel")) - 1
    c[9] = _int(disp.get("cc", 100), 0, 127, Msg("Anzeige CC", "Display CC"))
    c[10] = _int(m.get("roh_led_kanal", 2), 1, 16, Msg("Roh-LED-Kanal", "Raw LED channel")) - 1
    c[11] = _int(dump.get("kanal", 16), 1, 16, Msg("Dump Kanal", "Dump channel")) - 1
    c[12] = _int(dump.get("cc", 127), 0, 127, Msg("Dump CC", "Dump CC"))
    tasten = m.get("tasten", {})
    for key in tasten:
        if key not in SLOT_BY_KEY:
            raise CfgError("unbekannte Taste %r" % key, "unknown button %r" % key)
    for s, (key, _) in SLOTS.items():
        label = _label(s)
        t = tasten.get(key, d["tasten"][key])
        ebenen = t.get("ebene", d["tasten"][key]["ebene"])
        if len(ebenen) != 2:
            raise CfgError("%s: genau 2 Ebenen erwartet" % label, "%s: exactly 2 layers expected" % label.en)
        for l, e in enumerate(ebenen):
            w = _layer(label, l + 1)
            ty = _typ(e.get("typ", "aus"), TYPES, w)
            ch = _int(e.get("kanal", 1), 1, 16, _cat(w, " Kanal", " channel")) - 1
            b0 = ty | (4 if e.get("umschalter", False) else 0) | (ch << 4)
            o = O_BTN + (s * 2 + l) * 4
            c[o:o + 4] = bytes([b0, _int(e.get("nummer", 0), 0, 127, _cat(w, " Nummer", " number")),
                                _int(e.get("an", 127), 0, 127, _cat(w, " Wert an", " on value")),
                                _int(e.get("aus", 0), 0, 127, _cat(w, " Wert aus", " off value"))])
        c[O_LED + 2 * s] = _int(t.get("led_aus", 0), 0, 127, _cat(label, " LED aus", " LED off"))
        c[O_LED + 2 * s + 1] = _int(t.get("led_an", 127), 0, 127, _cat(label, " LED an", " LED on"))
    regler = m.get("regler", {})
    for key in regler:
        if key not in ANALOG:
            raise CfgError("unbekannter Regler %r" % key, "unknown control %r" % key)
    for i, key in enumerate(ANALOG):
        ebenen = regler.get(key, d["regler"][key]).get("ebene", d["regler"][key]["ebene"])
        if len(ebenen) != 2:
            raise CfgError("%s: genau 2 Ebenen erwartet" % key, "%s: exactly 2 layers expected" % key)
        for l, e in enumerate(ebenen):
            w = _layer(key, l + 1)
            ty = _typ(e.get("typ", "aus"), ("aus", "cc"), w)
            ch = _int(e.get("kanal", 1), 1, 16, _cat(w, " Kanal", " channel")) - 1
            o = O_ANA + (i * 2 + l) * 4
            c[o:o + 4] = bytes([ty | (ch << 4), _int(e.get("nummer", 0), 0, 127, _cat(w, " CC", " CC")),
                                _int(e.get("min", 0), 0, 127, _cat(w, " min", " min")),
                                _int(e.get("max", 127), 0, 127, _cat(w, " max", " max"))])
    ebenen = m.get("encoder", d["encoder"]).get("ebene", d["encoder"]["ebene"])
    if len(ebenen) != 2:
        raise CfgError("Encoder: genau 2 Ebenen erwartet", "Encoder: exactly 2 layers expected")
    for l, e in enumerate(ebenen):
        w = _layer("Encoder", l + 1)
        ty = _typ(e.get("typ", "aus"), ("aus", "cc"), w)
        ch = _int(e.get("kanal", 1), 1, 16, _cat(w, " Kanal", " channel")) - 1
        mode = e.get("modus", "relativ")
        if mode not in ENC_MODES:
            raise CfgError("%s: Modus %r unbekannt" % (w, mode), "%s: unknown mode %r" % (w.en, mode))
        o = O_ENC + l * 4
        c[o:o + 4] = bytes([ty | (ch << 4), _int(e.get("nummer", 0), 0, 127, _cat(w, " CC", " CC")),
                            ENC_MODES[mode], 0])
    baenke = m.get("baenke", d["baenke"])
    if not isinstance(baenke, list) or len(baenke) != 3:
        raise CfgError("baenke: genau 3 Einträge (Bank 2..4) erwartet",
                       "baenke: exactly 3 entries (pad bank 2..4) expected")
    for b, bank in enumerate(baenke):
        for key in bank:
            if key not in PADS:
                raise CfgError("Bank %d: unbekanntes Pad %r" % (b + 2, key), "Pad bank %d: unknown pad %r" % (b + 2, key))
        for i, key in enumerate(PADS):
            t = bank.get(key, d["baenke"][b][key])
            ebenen = t.get("ebene", d["baenke"][b][key]["ebene"])
            if len(ebenen) != 2:
                raise CfgError("Bank %d %s: genau 2 Ebenen erwartet" % (b + 2, key),
                               "Pad bank %d %s: exactly 2 layers expected" % (b + 2, key))
            base = O_BANK + b * BANK_SIZE
            for l, e in enumerate(ebenen):
                o = base + (i * 2 + l) * 4
                c[o:o + 4] = _btn_bytes(e, _layer(Msg("Bank %d Pad %d" % (b + 2, i + 1),
                                                      "Pad bank %d Pad %d" % (b + 2, i + 1)), l + 1))
            pad = Msg("Bank %d Pad %d" % (b + 2, i + 1), "Pad bank %d Pad %d" % (b + 2, i + 1))
            c[base + 128 + 2 * i] = _int(t.get("led_aus", 0), 0, 127, _cat(pad, " LED aus", " LED off"))
            c[base + 129 + 2 * i] = _int(t.get("led_an", 127), 0, 127, _cat(pad, " LED an", " LED on"))
    name = str(m.get("name", "")).encode("ascii", "replace")[:NAME_LEN - 1]
    c[O_NAME:O_NAME + len(name)] = name
    return bytes(c)


def decode(c):
    """Tabelle -> JSON-Belegung (Umkehrung von encode)."""
    problems = validate(c)
    if problems:
        raise CfgError(_join(problems))
    m = {"format": 1, "name": c[O_NAME:O_NAME + NAME_LEN].split(b"\0")[0].decode("ascii", "replace"),
         "shift_umschalter": bool(c[5] & F_SHIFT), "lokale_leds": bool(c[5] & F_LOCAL_LED),
         "pad_baenke": bool(c[5] & F_BANKS),
         "anzeige": {"kanal": c[8] + 1, "cc": c[9]}, "roh_led_kanal": c[10] + 1,
         "dump": {"kanal": c[11] + 1, "cc": c[12]}, "tasten": {}, "regler": {}, "encoder": {"ebene": []}}
    for s, (key, _) in SLOTS.items():
        ebenen = []
        for l in range(2):
            o = O_BTN + (s * 2 + l) * 4
            b0, num, on, off = c[o:o + 4]
            ebenen.append({"typ": TYPE_NAMES[b0 & 3], "kanal": (b0 >> 4) + 1, "nummer": num, "an": on, "aus": off,
                           "umschalter": bool(b0 & 4)})
        m["tasten"][key] = {"ebene": ebenen, "led_aus": c[O_LED + 2 * s], "led_an": c[O_LED + 2 * s + 1]}
    for i, key in enumerate(ANALOG):
        ebenen = []
        for l in range(2):
            o = O_ANA + (i * 2 + l) * 4
            b0, num, lo, hi = c[o:o + 4]
            ebenen.append({"typ": TYPE_NAMES[b0 & 3], "kanal": (b0 >> 4) + 1, "nummer": num, "min": lo, "max": hi})
        m["regler"][key] = {"ebene": ebenen}
    for l in range(2):
        o = O_ENC + l * 4
        b0, num, mode, _ = c[o:o + 4]
        m["encoder"]["ebene"].append({"typ": TYPE_NAMES[b0 & 3], "kanal": (b0 >> 4) + 1, "nummer": num,
                                      "modus": ENC_MODE_NAMES[mode]})
    if len(c) == CFG_SIZE_V1:                   # Format 1 (alte Images): Baenke wie Standard, aus
        m["baenke"] = default_mapping()["baenke"]
        return m
    m["baenke"] = []
    for b in range(3):
        base, bank = O_BANK + b * BANK_SIZE, {}
        for i, key in enumerate(PADS):
            ebenen = [_btn_dict(*c[base + (i * 2 + l) * 4:base + (i * 2 + l) * 4 + 4]) for l in range(2)]
            bank[key] = {"ebene": ebenen, "led_aus": c[base + 128 + 2 * i], "led_an": c[base + 129 + 2 * i]}
        m["baenke"].append(bank)
    return m


def default_table():
    return encode(default_mapping())


def validate(c):
    """Pruefung einer Tabelle (Bytes): Liste der Probleme, leer = gueltig. Gilt auch fuer Tabellen aus Images.
    Jedes Problem ist ein Msg (deutscher Text, englische Fassung in .en)."""
    out = []
    v1 = len(c) == CFG_SIZE_V1 and c[4:5] == b"\x01"
    if len(c) != CFG_SIZE and not v1:
        return [Msg("Tabelle hat %d statt %d Byte" % (len(c), CFG_SIZE),
                    "Table has %d instead of %d bytes" % (len(c), CFG_SIZE))]
    if c[0:4] != MAGIC or c[4] != (1 if v1 else VERSION):
        return [Msg("Kopf %r/%d ist nicht RED1/Version %d" % (bytes(c[0:4]), c[4], VERSION),
                    "Header %r/%d is not RED1/version %d" % (bytes(c[0:4]), c[4], VERSION))]
    if c[5] & ~(F_SHIFT | F_LOCAL_LED | (0 if v1 else F_BANKS)):
        out.append(Msg("unbekannte Flags %#x" % c[5], "unknown flags %#x" % c[5]))
    if c[6] != 16 or c[7] != 0 or any(c[13:16]):
        out.append(Msg("reservierte Kopfbytes nicht Standard", "reserved header bytes are not standard"))
    if c[9] > 127 or c[12] > 127 or any(x > 15 for x in (c[8], c[10], c[11])):
        out.append(Msg("Kopfwerte außerhalb des Bereichs", "header values out of range"))
    for s in range(32):
        for l in range(2):
            o = O_BTN + (s * 2 + l) * 4
            e = c[o:o + 4]
            if s not in SLOTS:
                if any(e):
                    out.append(Msg("Slot %d ist kein Bedienelement, Eintrag muss 0 sein" % s,
                                   "slot %d is not a control, entry must be 0" % s))
                continue
            if e[0] & 0x08 or any(x > 127 for x in e[1:4]):
                out.append(Msg("Taste %s Ebene %d ungültig" % (SLOTS[s][1], l + 1),
                               "button %s layer %d invalid" % (_label(s).en, l + 1)))
        led = c[O_LED + 2 * s:O_LED + 2 * s + 2]
        if (s not in SLOTS and any(led)) or any(x > 127 for x in led):
            out.append(Msg("LED-Werte Slot %d ungültig" % s, "LED values slot %d invalid" % s))
    for i in range(16):
        e = c[O_ANA + 4 * i:O_ANA + 4 * i + 4]
        if (e[0] & 3) not in (T_OFF, T_CC) or e[0] & 0x0C or any(x > 127 for x in e[1:4]):
            out.append(Msg("Regler %s ungültig" % ANALOG[i // 2], "control %s invalid" % ANALOG[i // 2]))
    for l in range(2):
        e = c[O_ENC + 4 * l:O_ENC + 4 * l + 4]
        if (e[0] & 3) not in (T_OFF, T_CC) or e[0] & 0x0C or e[1] > 127 or e[2] > 2 or e[3]:
            out.append(Msg("Encoder Ebene %d ungültig" % (l + 1), "Encoder layer %d invalid" % (l + 1)))
    name = c[O_NAME:O_NAME + NAME_LEN]
    if 0 not in name or any(x > 126 for x in name):
        out.append(Msg("Name ungültig", "name invalid"))
    if not v1:
        for b in range(3):
            base = O_BANK + b * BANK_SIZE
            for k in range(32):
                e = c[base + 4 * k:base + 4 * k + 4]
                if e[0] & 0x08 or any(x > 127 for x in e[1:4]):
                    out.append(Msg("Bank %d Pad %d Ebene %d ungültig" % (b + 2, k // 2 + 1, k % 2 + 1),
                                   "pad bank %d Pad %d layer %d invalid" % (b + 2, k // 2 + 1, k % 2 + 1)))
            if any(x > 127 for x in c[base + 128:base + 160]):
                out.append(Msg("Bank %d LED-Werte ungültig" % (b + 2), "pad bank %d LED values invalid" % (b + 2)))
    return out


# ---------------------------------------------------------------- Image
def _solve(f, target):
    """w mit f(w) == target fuer eine lineare Abbildung f: GF(2)^32 -> GF(2)^32 (Gauss)."""
    rows = []   # (Bild, Urbild)
    for k in range(32):
        v, u = f(1 << k), 1 << k
        for rv, ru in rows:
            if v ^ rv < v:
                v, u = v ^ rv, u ^ ru
        if v:
            rows.append((v, u))
            rows.sort(reverse=True)
    if len(rows) != 32:
        raise ValueError("Abbildung nicht umkehrbar")
    w, t = 0, target
    for rv, ru in rows:
        if t ^ rv < t:
            t, w = t ^ rv, w ^ ru
    if t:
        raise ValueError("keine Loesung")
    return w


def _core(readable):
    h = image.parse_header(readable)
    if h.ncores != 1:
        raise CfgError("Image hat %d Kern-Images" % h.ncores, "Image has %d core images" % h.ncores)
    off, _flags, words = h.cores[0]
    if off + words * 4 != h.length:
        raise CfgError("Kern endet nicht am Image-Ende", "Core does not end at the end of the image")
    return h, off


def table_offset(readable):
    h, off = _core(readable)
    return off + (CFG_ADDR - LOAD_BASE)


def read_table(raw):
    """Tabelle aus einem rohen Image (bytes) lesen; None, wenn es kein Stufe-4-Image ist."""
    r = image.bitrev(raw)
    o = table_offset(r)
    if r[o:o + 4] != MAGIC:
        return None
    return bytes(r[o:o + (CFG_SIZE_V1 if r[o + 4] == 1 else CFG_SIZE)])


def patch_image(raw, table):
    """Rohes Stufe-4-Image + Tabelle -> neues rohes Image (gleiche Laenge, CRCs gueltig, Image-CRC unveraendert)."""
    p = image.transfer_problems(raw)
    if p:
        raise CfgError("Basis-Image ungültig: " + "; ".join(p), "Base image invalid: " + "; ".join(p))
    problems = validate(table)
    if problems:
        raise CfgError("Tabelle ungültig: " + _join(problems), "Table invalid: " + _join(problems).en)
    r = bytearray(image.bitrev(raw))
    h, off = _core(r)
    o = table_offset(r)
    if r[o:o + 4] != MAGIC or r[o + 4] != VERSION or len(table) != CFG_SIZE:
        raise CfgError("Basis ist kein Stufe-4-Image mit Tabellenformat 2 (keine Belegungstabelle bei %#x)" % CFG_ADDR,
                       "Base is not a stage 4 image with table format 2 (no mapping table at %#x)" % CFG_ADDR)
    end = off + (ANIM_ADDR - LOAD_BASE)         # dahinter liegt die feste Startanimation (bleibt wie in der Basis)
    if any(r[o + CFG_SIZE:end]):
        raise CfgError("Bereich hinter der Tabelle ist nicht leer", "Area after the table is not empty")
    r[o:o + CFG_SIZE] = table
    # Pruefwort (letztes Kernwort, letztes Wort im CRC-Bereich) so, dass die Image-CRC gleich bleibt
    pw = h.length - 4
    crc = 0xFFFFFFFF
    for (w,) in struct.iter_unpack("<I", bytes(r[image.CRC_START:pw])):
        crc = image.crc_step_fast(crc, w)
    y = _solve(lambda v: image.crc_step(v, 0), h.image_crc ^ 0xFFFFFFFF)       # Zustand vor dem Nullwort
    w = _solve(lambda v: image.crc_step(0, v), y ^ image.crc_step(crc, 0))     # crc_step linear
    struct.pack_into("<I", r, pw, w)
    r = bytes(r)
    p = image.problems(r)
    if p or image.image_crc(r) != h.image_crc or image.page_crc(r) != h.page_crc:
        raise CfgError("CRC nach dem Einsetzen falsch: %s" % "; ".join(p), "CRC wrong after inserting: %s" % "; ".join(p))
    out = image.bitrev(r)
    p = image.transfer_problems(out)
    if p:
        raise CfgError("Ergebnis nicht sendbar: " + "; ".join(p), "Result cannot be sent: " + "; ".join(p))
    return out


def same_except_table(base_raw, raw):
    """True, wenn raw genau base_raw mit einer gueltigen eigenen Tabelle ist (fuer die Flash-Freigabe)."""
    t = read_table(raw)
    if t is None or validate(t):
        return False
    try:
        return patch_image(base_raw, t) == bytes(raw)
    except CfgError:
        return False


if __name__ == "__main__":
    # python -I f1cfg.py default AUSGABE.bin   -> Standardtabelle schreiben (fuer test_f1midi.c)
    if len(sys.argv) == 3 and sys.argv[1] == "default":
        with open(sys.argv[2], "wb") as fh:
            fh.write(default_table())
        print("Standardtabelle: %d Byte -> %s" % (CFG_SIZE, sys.argv[2]))
    else:
        print(__doc__)
