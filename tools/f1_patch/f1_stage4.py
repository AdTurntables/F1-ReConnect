"""Stufe 4 (Re:Edit) fuer den Traktor Kontrol F1 (MK1, NI-Firmware 0x000B): Stufe 2/3 mit frei belegbaren
Bedienelementen (Belegungstabelle im Image), SHIFT-Ebene, Umschaltern und lokalem LED-Feedback.

  python -I f1_stage4.py ../../work/core0.bin ../../work/stage4/build/blob.elf ../../work/stage4/core0_s4.bin

Baut auf Stufe 1 (f1_stage1.py, wird hier aufgerufen) auf. Aenderungen gegenueber Stufe 1:
  * Blob (stage4/: hooks.S + f1glue.c + f1midi.c, fuer 0x14374 gelinkt) in die tote LED-Testfunktion fn_14374
    UND die Startanimation fn_15038 (zusammen 0x14374..0x157cb). Rest des Bereichs = 0.
  * 0x1050c (HID-Thread):     bl 0x15038 (Startanimation) -> ldc r0, 0; nop    (Platz fuer den groesseren Blob;
    danach liest der HID-Thread nur r7 (vorher gesetzt), r4/r5/r8..r10 und setzt r0/r1 neu - geprueft per Listing)
  * Belegungstabelle (Standard = Stufe-2/3-Belegung, tools/reedit/f1cfg.py) ab 0x1681c in der toten
    Werkstest-Funktion fn_1681c (einziger Aufrufer bl @0x10676 im Testmodus 1, seit Stufe 1 unerreichbar);
    Rest bis 0x16e73 = 0. Re:Edit ersetzt spaeter nur diese Tabelle (+ Pruefwort).
  * 0x10646 / 0x1056e / 0x10fb4: Haken wie Stufe 2.
Keine neuen Hardware-Ressourcen (kein Thread/Timer/Lock/Kanalende). Image-Groesse bleibt gleich.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "reedit"))
import f1_stage1  # noqa: E402
import f1_stage2  # noqa: E402
import f1cfg  # noqa: E402
from f1_stage2 import BASE, SITES, GATE_SITE, MODE_PATCHES, TEST_CALLERS, elf_load, enc_bl, dis, check_layout  # noqa: E402

REGION = (0x14374, 0x157CC)                       # fn_14374 + fn_15038 .. vor fn_157cc (Flash-Dienst, lebt)
REGION_HEAD = "01f061770255435584"
ANIM_SITE = (0x1050c, "09f094d1", "00680090")     # bl 0x15038 -> ldc r0, 0; add r0, r0, 0 (wie Stufe 1)
CFG_REGION = (f1cfg.CFG_ADDR, f1cfg.CFG_REGION_END)
CFG_HEAD = "5e77"                                  # fn_1681c: entsp 0x1e


def layout():
    vals = {}
    import re
    for line in open(os.path.join(HERE, "stage4", "f1layout.h"), encoding="utf-8"):
        m = re.match(r"\s*#define\s+(\w+)\s+(.+?)\s*(/\*.*)?$", line)
        if m:
            expr = m.group(2).rstrip("u")
            try:
                vals[m.group(1)] = int(eval(re.sub(r"\b([A-Z_][A-Z0-9_]*)\b", lambda x: str(vals[x.group(1)]), expr)))
            except Exception:
                pass
    return vals


def place_anim(t, anim_path, L):
    """Animations-Blob (anim.c + anim_tramp.S, eigener cp) bei F1_ANIM_ADDR in den Tabellenbereich legen."""
    segs, sections, syms = elf_load(anim_path)
    a0, end = L["F1_ANIM_ADDR"], CFG_REGION[1]
    assert CFG_REGION[0] + f1cfg.CFG_SIZE <= a0 and a0 == f1cfg.ANIM_ADDR, "Animations-Blob ueberlappt die Tabelle"
    for name, lst in sections.items():
        for va, size, typ in lst:
            if size == 0:
                continue
            assert name == ".text" or name.startswith(".cp."), "Sektion %s (%d B) im Animations-Blob" % (name, size)
            assert a0 <= va and va + size <= end, "%s ausserhalb des Bereichs" % name
    lo = min(va for va, b, m in segs if m)
    hi = max(va + m for va, b, m in segs if m)
    assert lo == a0 == syms["f1m_anim"], "Animations-Blob beginnt nicht mit f1m_anim bei %#x" % a0
    assert hi <= end, "Animations-Blob zu gross: %#x > %#x" % (hi, end)
    for va, b, m in segs:
        if m:
            t[va - BASE:va - BASE + len(b)] = b
    return {"von": hex(lo), "bis": hex(hi), "bytes": hi - lo, "frei": end - hi, "einstieg": hex(syms["f1m_anim"]),
            "_cp": hex(syms["_cp"])}


def patch(core, blob_path, table=None, anim_path=None):
    L = layout()
    assert (L["F1_BLOB_AT"], L["F1_BLOB_END"]) == REGION, "f1layout.h passt nicht zu REGION"
    assert (L["F1_CFG_ADDR"], L["F1_CFG_REGION_END"]) == CFG_REGION, "f1layout.h passt nicht zu f1cfg.py"
    orig = bytes(core)
    region_orig = orig[REGION[0] - BASE:REGION[1] - BASE]
    assert region_orig.hex().startswith(REGION_HEAD), "fn_14374 nicht am erwarteten Ort"
    cfg_orig = orig[CFG_REGION[0] - BASE:CFG_REGION[1] - BASE]
    assert cfg_orig.hex().startswith(CFG_HEAD), "fn_1681c nicht am erwarteten Ort"
    t = bytearray(f1_stage1.patch(core))
    assert t[REGION[0] - BASE:REGION[1] - BASE] == region_orig, "Stufe 1 hat den Blob-Bereich veraendert"
    assert t[CFG_REGION[0] - BASE:CFG_REGION[1] - BASE] == cfg_orig, "Stufe 1 hat den Tabellen-Bereich veraendert"

    segs, sections, syms = elf_load(blob_path)
    for name, lst in sections.items():
        for va, size, typ in lst:
            if size == 0:
                continue
            assert name == ".text" or name.startswith(".cp."), "Sektion %s (%d B) im Blob nicht erlaubt" % (name, size)
            assert REGION[0] <= va and va + size <= REGION[1], "%s ausserhalb des Bereichs" % name
    lo = min(va for va, b, m in segs if m)
    hi = max(va + m for va, b, m in segs if m)
    assert lo == REGION[0], "Blob beginnt nicht bei 0x14374 (%#x)" % lo
    assert hi <= REGION[1], "Blob zu gross: %#x > %#x" % (hi, REGION[1])
    blob = bytearray(REGION[1] - REGION[0])
    for va, b, m in segs:
        if m:
            blob[va - REGION[0]:va - REGION[0] + len(b)] = b
    assert syms["f1_boot_word"] == REGION[0] and blob[0:4] == bytes(4), "Startwort muss 0 sein"
    for s in ("f1_tx_hook", "f1_rx_hook", "f1_gate", "f1_gate_flags", "_cp", "_dp"):
        assert REGION[0] <= syms[s] < REGION[1] or (s == "_dp" and syms[s] <= REGION[1]), s
    assert syms["ni_orig_rx"] == 0x167a4
    assert syms["ni_xud_setbuf"] == 0x17188 and syms["ni_xud_getbuf"] == 0x1715c
    g = syms["f1_gate_flags"] - REGION[0]
    assert blob[g:g + 8] == bytes(8), "f1_gate_flags muss im Image 0 sein"
    t[REGION[0] - BASE:REGION[1] - BASE] = blob

    for site, (hook, orig_target, ob, s1b) in SITES.items():
        assert orig[site - BASE:site - BASE + 4].hex() == ob == enc_bl(site, orig_target).hex(), hex(site)
        assert t[site - BASE:site - BASE + 4].hex() == s1b, "%#x: Stufe-1-Stand fehlt" % site
        t[site - BASE:site - BASE + 4] = enc_bl(site, syms[hook])
    a, hook, ob = GATE_SITE
    assert orig[a - BASE:a - BASE + 4].hex() == ob and t[a - BASE:a - BASE + 4].hex() == ob, "%#x: Gate-Stelle" % a
    t[a - BASE:a - BASE + 4] = enc_bl(a, syms[hook])
    a, ob, nb = ANIM_SITE
    assert orig[a - BASE:a - BASE + 4].hex() == ob == enc_bl(a, 0x15038).hex(), "Startanimations-Aufruf unerwartet"
    assert t[a - BASE:a - BASE + 4].hex() == ob, "Stufe 1 hat 0x1050c veraendert"
    t[a - BASE:a - BASE + 4] = bytes.fromhex(nb)
    for a, ob, nb in MODE_PATCHES:
        assert orig[a - BASE:a - BASE + 2].hex() == ob and t[a - BASE:a - BASE + 2].hex() == nb, \
            "%#x: Stufe 1 hat die Testmodi nicht abgeschaltet" % a
    for a, tgt in zip(TEST_CALLERS, (0x14374, 0x1681c)):
        assert t[a - BASE:a - BASE + 4] == enc_bl(a, tgt), "Testmodus-Aufruf %#x unerwartet" % a

    # Belegungstabelle
    table = f1cfg.default_table() if table is None else table
    assert not f1cfg.validate(table), f1cfg.validate(table)
    region = bytearray(CFG_REGION[1] - CFG_REGION[0])
    region[:len(table)] = table
    t[CFG_REGION[0] - BASE:CFG_REGION[1] - BASE] = region
    anim_path = anim_path or os.path.join(os.path.dirname(os.path.abspath(blob_path)), "anim.elf")
    anim_rep = place_anim(t, anim_path, L)
    assert syms["f1m_anim"] == f1cfg.ANIM_ADDR, "Haupt-Blob ruft f1m_anim nicht bei %#x" % f1cfg.ANIM_ADDR

    assert len(t) == len(orig), "Image-Groesse geaendert"
    assert struct.unpack_from("<I", t, len(t) - 4)[0] == 0x50C0601E

    rep = {
        "blob": {"von": hex(lo), "bis": hex(hi), "bytes": hi - lo, "platz": REGION[1] - REGION[0],
                 "frei": REGION[1] - hi},
        "animation": anim_rep,
        "tabelle": {"von": hex(CFG_REGION[0]), "bytes": len(table), "platz": f1cfg.ANIM_ADDR - CFG_REGION[0],
                    "sha256": hashlib.sha256(table).hexdigest()},
        "symbole": {k: hex(syms[k]) for k in ("f1_boot_word", "f1_gate_flags", "f1_tx_hook", "f1_rx_hook",
                                              "f1_gate", "f1_tx_c", "f1_rx_c", "_cp", "_dp")},
        "stellen": [dis(t, s)[0] for s in SITES] + [dis(t, GATE_SITE[0])[0]] + [dis(t, ANIM_SITE[0], 2)[0]]
                   + [dis(t, a)[0] for a, *_ in MODE_PATCHES],
        "layout": check_layout(L, syms),
        "diff_bytes_gegen_original": sum(1 for a, b in zip(orig, t) if a != b),
    }
    return bytes(t), rep


def main(src, blob_path, dst):
    core = open(src, "rb").read()
    out, rep = patch(core, blob_path)
    with open(dst, "wb") as f:
        f.write(out)
    d = os.path.dirname(os.path.abspath(dst))
    with open(os.path.join(d, "tile0_s4.bin"), "wb") as f:
        f.write(out[:-4])                          # ohne Pruefwort, fuer build_f1.sh
    rep["core0_s4_sha256"] = hashlib.sha256(out).hexdigest()
    rep["tile0_s4_sha256"] = hashlib.sha256(out[:-4]).hexdigest()
    rep["blob_elf_sha256"] = hashlib.sha256(open(blob_path, "rb").read()).hexdigest()
    with open(os.path.join(d, "stage4_report.json"), "w") as f:
        json.dump(rep, f, indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
