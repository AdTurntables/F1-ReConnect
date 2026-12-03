"""Stufe 2 + 3 fuer den Traktor Kontrol F1 (MK1, NI-Firmware 0x000B): Bedienelemente -> USB-MIDI, USB-MIDI -> LEDs.

  python -I f1_stage2.py ../../work/core0.bin ../../work/stage2/build/blob.elf ../../work/stage2/core0_s2.bin

Baut auf Stufe 1 (f1_stage1.py, wird hier aufgerufen; Testmodi sind dort schon aus) auf. Aenderungen gegenueber Stufe 1:
  * Blob (stage2/: hooks.S + f1glue.c + f1midi.c, fuer 0x14374 gelinkt) in die tote LED-Testfunktion fn_14374
    (0x14374..0x15037, einziger Aufrufer bl @0x1066e im Testmodus 2, seit Stufe 1 unerreichbar). Rest des Bereichs = 0.
  * 0x10646 (Sender-Thread):  bl 0x17188 -> bl f1_tx_hook   (Stufe 1: ldc r0,0; nop)
  * 0x1056e (HID-Thread):     bl 0x167a4 -> bl f1_rx_hook   (Stufe 1: clre; waiteu)
  * 0x10fb4 (Eingabe-Thread): ldw r1,dp[0x412] -> bl f1_gate (wie Original und Stufe 1)
Keine neuen Hardware-Ressourcen (kein Thread/Timer/Lock/Kanalende).
Image-Groesse bleibt gleich (DFU-Merker 0x1c72c bleibt ausserhalb des Images). Blob-RAM liegt uninitialisiert
ab 0x1c800 (stage2/f1layout.h), wird nicht ins Image geschrieben.
Jede Stelle wird gegen die Original-Bytes (und den Stufe-1-Stand) geprueft.
"""
import hashlib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import f1_stage1  # noqa: E402

BASE = 0x10000
REGION = (0x14374, 0x15038)                     # fn_14374 .. vor fn_15038 (Startanimation, lebt)
REGION_HEAD = "01f061770255435584"              # entsp 0x61; stw r4,sp[2]; stw r5,sp[3]; ...
REGION_SHA = None                               # wird aus dem Original berechnet und gegen Stufe 1 verglichen
SITES = {   # Adresse: (Hook-Symbol, Original-Ziel, Original-Bytes, Stufe-1-Bytes)
    0x10646: ("f1_tx_hook", 0x17188, "0df09fd1", "00680090"),
    0x1056e: ("f1_rx_hook", 0x167a4, "0cf019d1", "ed07ec07"),
}
GATE_SITE = (0x10fb4, "f1_gate", "10f05258")   # ldw r1, dp[0x412] (Original = Stufe 1)
MODE_PATCHES = [(0x10e68, "d1a6", "0068"), (0x10e6e, "0268", "0068")]   # macht Stufe 1, hier nur geprueft
TEST_CALLERS = (0x1066e, 0x10676)               # bl 0x14374 / bl 0x1681c im Testmodus-Thread 0x10658
DFU_FLAG = 0x1C72C
RAM_LIMIT = (0x1C730, 0x1E000)
NI_DEEPEST_SP = 0x1EE5C                          # tiefster sp laut stacktiefe.py (EP0-Thread), [V]


def layout():
    vals = {}
    for line in open(os.path.join(HERE, "stage2", "f1layout.h"), encoding="utf-8"):
        m = re.match(r"\s*#define\s+(\w+)\s+(.+?)\s*(/\*.*)?$", line)
        if m:
            expr = m.group(2).rstrip("u")
            try:
                vals[m.group(1)] = int(eval(re.sub(r"\b([A-Z_][A-Z0-9_]*)\b", lambda x: str(vals[x.group(1)]), expr)))
            except Exception:
                pass
    return vals


def elf_load(path):
    d = open(path, "rb").read()
    assert d[:4] == b"\x7fELF" and struct.unpack_from("<H", d, 18)[0] == 0xCB, "kein XCore-ELF"
    phoff, = struct.unpack_from("<I", d, 28); phsz, phn = struct.unpack_from("<HH", d, 42)
    shoff, = struct.unpack_from("<I", d, 32); shsz, shn, shstr = struct.unpack_from("<HHH", d, 46)
    segs = []
    for i in range(phn):
        t, off, va, pa, fsz, msz, fl, al = struct.unpack_from("<8I", d, phoff + i * phsz)
        if t == 1 and msz:
            segs.append((va, d[off:off + fsz], msz))
    secs = [struct.unpack_from("<10I", d, shoff + i * shsz) for i in range(shn)]
    names = secs[shstr]
    def nm(off):
        return d[names[4] + off:d.index(b"\0", names[4] + off)].decode()
    sections = {}
    for s in secs:
        if s[2] & 2:   # SHF_ALLOC
            sections.setdefault(nm(s[0]), []).append((s[3], s[5], s[1]))
    syms = {}
    for s in secs:
        if s[1] == 2:
            strtab = secs[s[6]]
            for j in range(s[5] // 16):
                n, val, size, info, oth, shndx = struct.unpack_from("<IIIBBH", d, s[4] + j * 16)
                name = d[strtab[4] + n:d.index(b"\0", strtab[4] + n)].decode()
                if name:
                    syms[name] = val
    return segs, sections, syms


def enc_bl(pc, target):
    u = (target - (pc + 4)) // 2
    assert target % 2 == 0
    if u >= 0:
        assert u < (1 << 20)
        return struct.pack("<HH", 0xF000 | (u >> 10), 0xD000 | (u & 0x3FF))
    u = -u
    assert u < (1 << 20)
    return struct.pack("<HH", 0xF000 | (u >> 10), 0xD400 | (u & 0x3FF))


def dis(t, a, n=1):
    import capstone as cs
    md = cs.Cs(cs.CS_ARCH_XCORE, cs.CS_MODE_BIG_ENDIAN)
    return ["%x: %s %s" % (i.address, i.mnemonic, i.op_str) for i in md.disasm(t[a - BASE:a - BASE + 4 * n], a, count=n)]


def check_layout(L, syms):
    regions = [("state", L["F1_STATE_ADDR"], L["F1_STATE_SIZE"]),
               ("rxbuf", L["F1_RXBUF_ADDR"], L["F1_RXBUF_SIZE"]),
               ("stack_rx", L["F1_STACK_RX_BASE"], L["F1_STACK_SIZE"]),
               ("stack_tx", L["F1_STACK_TX_BASE"], L["F1_STACK_SIZE"])]
    regions.sort(key=lambda r: r[1])
    end = RAM_LIMIT[0]
    for name, a, n in regions:
        assert a % 4 == 0 and n % 4 == 0, name
        assert a >= end, "%s ueberlappt (%#x < %#x)" % (name, a, end)
        assert not (a <= DFU_FLAG < a + n), "%s beruehrt den DFU-Merker" % name
        end = a + n
    assert L["F1_RAM_START"] == regions[0][1] and end == L["F1_RAM_END"] <= RAM_LIMIT[1], hex(end)
    assert L["F1_RXBUF_SIZE"] >= 516 and L["F1_STACK_SIZE"] >= 0x300
    # Stackbedarf: Haken 8 Woerter + C-Funktion (nstackwords enthaelt die Aufgerufenen, NI-Routinen per defsymbol)
    need = {"stack_rx": 8 + syms["f1_rx_c.nstackwords"], "stack_tx": 8 + syms["f1_tx_c.nstackwords"]}
    assert syms["f1_gate.nstackwords"] == 0
    for k, w in need.items():
        assert 4 * w + 16 <= L["F1_STACK_SIZE"], (k, w)
    return {"ram": [(n, hex(a), hex(a + s)) for n, a, s in regions],
            "stack_words_needed": need, "stack_words_avail": L["F1_STACK_SIZE"] // 4,
            "gap_to_ni_stack": hex(NI_DEEPEST_SP - end)}


def patch(core, blob_path):
    L = layout()
    assert (L["F1_BLOB_AT"], L["F1_BLOB_END"]) == REGION
    orig = bytes(core)
    region_orig = orig[REGION[0] - BASE:REGION[1] - BASE]
    assert region_orig.hex().startswith(REGION_HEAD), "fn_14374 nicht am erwarteten Ort"
    t = bytearray(f1_stage1.patch(core))
    assert t[REGION[0] - BASE:REGION[1] - BASE] == region_orig, "Stufe 1 hat den Blob-Bereich veraendert"

    segs, sections, syms = elf_load(blob_path)
    # nur Code (.text) und Konstanten (.cp.*) duerfen Inhalt haben; dp/bss muessen leer sein (Blob hat kein dp)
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
    blob = bytearray(REGION[1] - REGION[0])     # Rest des Bereichs = 0
    for va, b, m in segs:
        if m:
            blob[va - REGION[0]:va - REGION[0] + len(b)] = b
    assert syms["f1_boot_word"] == REGION[0] and blob[0:4] == bytes(4), "Startwort muss 0 sein"
    for s in ("f1_tx_hook", "f1_rx_hook", "f1_gate", "f1_gate_flags", "_cp", "_dp"):
        assert REGION[0] <= syms[s] < REGION[1] or (s == "_dp" and syms[s] <= REGION[1]), s
    assert syms["ni_orig_rx"] == 0x167a4
    assert syms["ni_xud_setbuf"] == 0x17188 and syms["ni_xud_getbuf"] == 0x1715c
    for gone in ("ni_orig_tx", "ni_xud_reset", "f1_worker", "hw_spawn", "hw_lock_alloc", "hw_timer_alloc"):
        assert gone not in syms, "%s darf es nicht mehr geben" % gone
    g = syms["f1_gate_flags"] - REGION[0]
    assert blob[g:g + 8] == bytes(8), "f1_gate_flags muss im Image 0 sein"
    t[REGION[0] - BASE:REGION[1] - BASE] = blob

    for site, (hook, orig_target, ob, s1b) in SITES.items():
        assert orig[site - BASE:site - BASE + 4].hex() == ob == enc_bl(site, orig_target).hex(), hex(site)
        assert t[site - BASE:site - BASE + 4].hex() == s1b, "%#x: Stufe-1-Stand fehlt" % site
        t[site - BASE:site - BASE + 4] = enc_bl(site, syms[hook])
    a, hook, ob = GATE_SITE
    assert orig[a - BASE:a - BASE + 4].hex() == ob and t[a - BASE:a - BASE + 4].hex() == ob, "%#x: Gate-Stelle unerwartet" % a
    t[a - BASE:a - BASE + 4] = enc_bl(a, syms[hook])
    for a, ob, nb in MODE_PATCHES:
        assert orig[a - BASE:a - BASE + 2].hex() == ob and t[a - BASE:a - BASE + 2].hex() == nb, \
            "%#x: Stufe 1 hat die Testmodi nicht abgeschaltet" % a
    for a, tgt in zip(TEST_CALLERS, (0x14374, 0x1681c)):
        assert t[a - BASE:a - BASE + 4] == enc_bl(a, tgt), "Testmodus-Aufruf %#x unerwartet" % a
    assert len(t) == len(orig), "Image-Groesse geaendert"
    assert struct.unpack_from("<I", t, len(t) - 4)[0] == 0x50C0601E

    rep = {
        "blob": {"von": hex(lo), "bis": hex(hi), "bytes": hi - lo, "platz": REGION[1] - REGION[0],
                 "frei": REGION[1] - hi},
        "symbole": {k: hex(syms[k]) for k in ("f1_boot_word", "f1_gate_flags", "f1_tx_hook", "f1_rx_hook",
                                              "f1_gate", "f1_tx_c", "f1_rx_c", "_cp", "_dp")},
        "stellen": [dis(t, s)[0] for s in SITES] + [dis(t, GATE_SITE[0])[0]] + [dis(t, a)[0] for a, *_ in MODE_PATCHES],
        "layout": check_layout(L, syms),
        "diff_bytes_gegen_original": sum(1 for a, b in zip(orig, t) if a != b),
    }
    return bytes(t), rep


def main(src, blob_path, dst):
    core = open(src, "rb").read()
    out, rep = patch(core, blob_path)
    with open(dst, "wb") as f:
        f.write(out)
    tile = os.path.join(os.path.dirname(os.path.abspath(dst)), "tile0_s2.bin")
    with open(tile, "wb") as f:
        f.write(out[:-4])                          # ohne Pruefwort, fuer build_f1.sh
    rep["core0_s2_sha256"] = hashlib.sha256(out).hexdigest()
    rep["tile0_s2_sha256"] = hashlib.sha256(out[:-4]).hexdigest()
    rep["blob_elf_sha256"] = hashlib.sha256(open(blob_path, "rb").read()).hexdigest()
    with open(os.path.join(os.path.dirname(os.path.abspath(dst)), "stage2_report.json"), "w") as f:
        json.dump(rep, f, indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
