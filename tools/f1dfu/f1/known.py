"""Whitelist bekannter F1-Images (SHA-256 der rohen Datei, volle xflash-Ausgabe 0xBE00 Byte).

Das NI-Original ist fest eingetragen. Weitere Eintraege (Stufe 1, Stufe 2/3, ...) stehen in known_images.json neben
f1dfu.py; die Datei pflegt der Umbau-Agent/Leiter nach jedem gepruefen Bau. Ein Download sendet nur Images, deren
Hash hier steht - ausser mit --unbekannt-erlaubt (die Strukturpruefung aus image.transfer_problems gilt immer).

Format known_images.json:
  {"images": [{"sha256": "<64 hex>", "name": "<kurzer Name>", "rolle": "original|stufe1|stufe2|...",
               "quelle": "<Datei/Doku>", "datei": "<nur Rolle stufe4: Pfad des Images relativ zum Datenordner>"}]}
  Datenordner = paths.data_root(): aus den Quellen der Projektordner, als fertiges Programm Dokumente/ReConnect-F1.

Re:Edit (Stufe 4): Ein Image mit eigener Belegung hat je Belegung einen anderen Hash. Es gilt als bekannt, wenn es
nachweislich genau ein eingetragenes Stufe-4-Image (Rolle stufe4, Datei vorhanden, Hash stimmt) plus eine gueltige
Belegungstabelle ist: tools/reedit/f1cfg.same_except_table setzt die Tabelle des Kandidaten in die Basis ein und
verlangt Byte-Gleichheit (Unterschied also nur Tabelle + Pruefwort, CRCs gleich).
"""
import hashlib
import json
import os
import re

from . import image, paths

ORIGINAL_SHA256 = "210017e6d1879533612be6b2e950a8a106e8eee1fb3045f48c07cf8190358953"
ORIGINAL_NAME = "NI-Original FW 0x000B (volle xflash-Ausgabe 0xBE00)"
DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "known_images.json")

_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class KnownListError(ValueError):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def original_only():
    return {ORIGINAL_SHA256: {"name": ORIGINAL_NAME, "rolle": "original"}}


def load(path=None):
    """dict sha256 -> {"name", "rolle", ...}. Das Original ist immer enthalten.

    Fehlt die Datei, gilt nur das Original. Eine kaputte Datei ist ein Fehler (KnownListError), damit nie
    stillschweigend eine falsche Liste gilt."""
    path = DEFAULT_PATH if path is None else path
    out = original_only()
    if not os.path.exists(path):
        return out
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:   # W3: BOM von PowerShell 5.1 tolerieren
            doc = json.load(fh)
    except (OSError, ValueError) as e:
        raise KnownListError("%s nicht lesbar: %s" % (path, e))
    items = doc.get("images") if isinstance(doc, dict) else None
    if not isinstance(items, list):
        raise KnownListError("%s: Schluessel 'images' (Liste) fehlt" % path)
    for n, it in enumerate(items):
        if not isinstance(it, dict) or not isinstance(it.get("sha256"), str):
            raise KnownListError("%s: Eintrag %d ohne 'sha256'" % (path, n))
        h = it["sha256"].strip().lower()
        if not _HEX64.match(h):
            raise KnownListError("%s: Eintrag %d: '%s' ist kein SHA-256" % (path, n, it["sha256"]))
        if h == ORIGINAL_SHA256 and it.get("rolle", "original") != "original":
            raise KnownListError("%s: Eintrag %d traegt den Original-Hash mit Rolle '%s'" % (path, n, it.get("rolle")))
        if h != ORIGINAL_SHA256 and str(it.get("rolle", "")).strip().lower() == "original":
            # W4: Die Rolle 'original' ist dem fest eingetragenen NI-Hash vorbehalten.
            raise KnownListError("%s: Eintrag %d: Rolle 'original' nur fuer den NI-Hash %s" % (path, n, ORIGINAL_SHA256[:16]))
        if h == ORIGINAL_SHA256:
            continue   # fest im Code, Name/Rolle nicht ueberschreibbar
        out[h] = {"name": str(it.get("name", "?")), "rolle": str(it.get("rolle", "?")),
                  "quelle": str(it.get("quelle", ""))}
        if isinstance(it.get("datei"), str):
            out[h]["datei"] = it["datei"]
    return out


def lookup(data, known):
    """Eintrag fuer data oder None. Ein Upload ohne Auffuellung (Laenge + 4) wird zusaetzlich mit Null-Auffuellung
    auf volle Flashseiten verglichen; dann steht 'ohne_auffuellung': True im Ergebnis."""
    e = known.get(sha256(data))
    if e:
        return dict(e, sha256=sha256(data), ohne_auffuellung=False)
    try:
        padded = image.pad_to_file(data)
    except ValueError:
        return lookup_reedit(data, known)
    e = known.get(sha256(padded))
    if e:
        return dict(e, sha256=sha256(padded), ohne_auffuellung=True)
    return lookup_reedit(data, known)


# Programmordner (Quellen bzw. <RES> im fertigen Programm): dort liegt tools/reedit. Das Basis-Image dagegen liegt
# im Datenordner (paths.data_root()).
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def lookup_reedit(data, known):
    """Re:Edit-Image (Stufe-4-Basis + eigene Belegung) -> Eintrag oder None (siehe Modulbeschreibung)."""
    for h, e in known.items():
        if e.get("rolle") != "stufe4" or not e.get("datei"):
            continue
        rel = e["datei"]
        path = rel if os.path.isabs(rel) else os.path.join(paths.data_root(), *rel.replace("\\", "/").split("/"))
        try:
            with open(path, "rb") as fh:
                base = fh.read()
        except OSError:
            continue
        if sha256(base) != h:
            continue
        try:
            import sys
            rd = os.path.join(PROJECT_ROOT, "tools", "reedit")
            if rd not in sys.path:
                sys.path.insert(0, rd)
            import f1cfg
            if not f1cfg.same_except_table(base, data):
                continue
            name = f1cfg.decode(f1cfg.read_table(data)).get("name", "")
        except Exception:
            continue
        return {"name": "Re:Edit-Belegung \"%s\" auf %s" % (name, e["name"]), "rolle": "stufe4-belegung",
                "quelle": "tools/reedit (Basis %s)" % h[:16], "sha256": sha256(data), "basis": h,
                "ohne_auffuellung": False}
    return None


def describe(data, known):
    e = lookup(data, known)
    if not e:
        return "unbekannt (nicht in der Whitelist)"
    return "%s [%s]%s" % (e["name"], e["rolle"], " - nach Null-Auffuellung auf 0xBE00" if e["ohne_auffuellung"] else "")
