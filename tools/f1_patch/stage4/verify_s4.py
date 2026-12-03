"""Gegenpruefung des Stufe-4-Kerns anhand der xdis-Listings (nur lesen).

  python -I verify_s4.py work/stage1/core0_s1.lst work/stage4/core0_s4.lst work/stage4/build/blob.elf

Wie verify_s2.py (Stufe 2), angepasst an Stufe 4:
(1) ausserhalb von Blob-Bereich (0x14374..0x157cb) und Tabellen-Bereich (0x1681c..0x16e73) unterscheiden sich
    Stufe 1 und 4 nur an 0x1056e, 0x10646, 0x10fb4 (Haken) und 0x1050c (Startanimation aus);
(2) einzige Verweise von aussen in den Blob: die drei Haken-bl und der tote Testmodus-Aufruf 0x1066e; in den
    Tabellen-Bereich nur der tote Testmodus-Aufruf 0x10676; NIs Code verweist nirgends mehr auf 0x15038;
(3)-(7) wie Stufe 2 (Haken-Ziele, NI-Aufrufe, Ressourcenbilanz, Gate);
(8) der Blob schreibt nie in NI-Code/-Daten ausser ueber die bekannten Wege (statisch nicht pruefbar, siehe
    STUFE4.md; hier nur: keine st*-Befehle mit cp/dp-Basis im Blob-Code).
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stage2"))
from f1_stage2 import elf_load  # noqa: E402
from f1_stage4 import REGION, CFG_REGION  # noqa: E402
from verify_s2 import ALLOWED_NI, FORBIDDEN, GATE_EXPECT, parse, norm  # noqa: E402


def main(l1, l4, elf):
    s1, s4 = parse(l1), parse(l4)
    _, _, syms = elf_load(elf)
    _, _, asyms = elf_load(os.path.join(os.path.dirname(os.path.abspath(elf)), "anim.elf"))
    anim_lo, anim_hi = asyms["f1m_anim"], asyms["_cp"]          # Code des Animations-Blobs
    ok = True

    def need(cond, txt):
        nonlocal ok
        if not cond:
            print("FEHLER:", txt)
            ok = False

    inside = lambda a: REGION[0] <= a < REGION[1]
    in_cfg = lambda a: CFG_REGION[0] <= a < CFG_REGION[1]
    diff = sorted(a for a in set(s1) | set(s4)
                  if not inside(a) and not in_cfg(a) and s1.get(a, ("",))[0] != s4.get(a, ("",))[0])
    print("Unterschiede Stufe 1 -> 4 ausserhalb von Blob und Tabelle:", [hex(a) for a in diff])
    need(diff == [0x1050c, 0x1050e, 0x1056e, 0x10570, 0x10646, 0x10648, 0x10fb4], "Diff ausserhalb")
    need(s4[0x1050c][1:3] == ("ldc", "r0, 0") and s4[0x1050e][1] == "add", "0x1050c: Startanimation nicht sauber aus")
    ext = sorted((a, r) for a, v in s4.items() if not inside(a) and not in_cfg(a) for r in v[3] if inside(r))
    print("Verweise von aussen in den Blob:", [(hex(a), hex(r)) for a, r in ext])
    need(ext == [(0x1056e, syms["f1_rx_hook"]), (0x10646, syms["f1_tx_hook"]), (0x1066e, 0x14374),
                 (0x10fb4, syms["f1_gate"])], "Verweise in den Blob")
    extc = sorted((a, r) for a, v in s4.items() if not inside(a) and not in_cfg(a) for r in v[3] if in_cfg(r))
    print("Verweise von aussen in die Tabelle:", [(hex(a), hex(r)) for a, r in extc])
    need(extc == [(0x10676, 0x1681c)], "Verweise in die Tabelle")
    for name in ("f1_tx_hook", "f1_rx_hook"):
        a = syms[name]
        need(s4[a][1] == "stw" and "r4, sp[0" in s4[a][2], "%s beginnt nicht mit stw r4, sp[0]" % name)
    code_lo = syms["f1_tx_hook"]
    code = lambda a: code_lo <= a < syms["_cp"]
    blob_calls = sorted({r for a, v in s4.items() if code(a) and v[1] in ("bl", "bla") for r in v[3] if not inside(r)})
    print("bl aus dem Blob nach aussen:", [hex(r) for r in blob_calls])
    allowed = ALLOWED_NI | {asyms["f1m_anim"]}
    need(set(blob_calls) <= allowed and allowed <= set(blob_calls), "Aufrufe aus dem Blob (NI + Animations-Einstieg)")
    # Animations-Blob: nur eigener Code, keine Ressourcen/Events, keine Aufrufe nach aussen
    acode = lambda a: anim_lo <= a < anim_hi
    abad = sorted((a, v[1], v[2]) for a, v in s4.items() if acode(a) and v[1] in FORBIDDEN)
    aout = sorted({r for a, v in s4.items() if acode(a) and v[1] in ("bl", "bla", "bu", "bt", "bf")
                   for r in v[3] if not acode(r) and not (anim_hi <= r < CFG_REGION[1])})
    print("Animations-Blob %#x..%#x: Ressourcen-Befehle %s, Spruenge nach aussen %s" %
          (anim_lo, anim_hi, abad, [hex(r) for r in aout]))
    need(not abad and not aout, "Animations-Blob nicht eigenstaendig")
    ext_anim = sorted(a for a, v in s4.items() if not acode(a) and anim_lo <= min(v[3] or [0]) < anim_hi)
    need(all(code(a) for a in ext_anim), "Verweise in den Animations-Blob nur aus dem Blob-Code: %s" % ext_anim)
    for name, want in (("f1_tx_hook", set()), ("f1_rx_hook", {0x167a4})):
        a = syms[name]
        calls = {r for x, v in sorted(s4.items()) if a <= x < a + 0x62 and v[1] == "bl" for r in v[3] if not inside(r)}
        print("%s ruft NI direkt: %s" % (name, sorted(hex(c) for c in calls)))
        need(calls == want, "%s: NI-Aufrufe %s" % (name, calls))
    bad = sorted((a, v[1], v[2]) for a, v in s4.items() if code(a) and v[1] in FORBIDDEN)
    print("Ressourcen-/Event-Befehle im Blob-Code:", [("%x" % a, m, o) for a, m, o in bad])
    need(not bad, "Blob enthaelt Ressourcen-/Event-Befehle")
    stcp = sorted((a, v[1], v[2]) for a, v in s4.items() if code(a) and v[1].startswith("st") and
                  re.search(r"\b(cp|dp)\[", v[2]))
    need(not stcp, "Blob schreibt cp/dp-relativ: %s" % stcp)
    g0 = syms["f1_gate"]
    gins = [(x, v) for x, v in sorted(s4.items()) if g0 <= x < g0 + 0x40][:len(GATE_EXPECT)]
    gate = [(v[1], norm(v[2])) for x, v in gins]
    need(gins and gins[0][1][3] == [syms["f1_gate_flags"]], "Gate: ldap zeigt nicht auf f1_gate_flags")
    for (m, o), (em, eo) in zip(gate, GATE_EXPECT):
        need(m == em and (o == eo or (m in ("ldap", "bt", "bf") and o.startswith(eo + ","))),
             "Gate: %s %s statt %s %s" % (m, o, em, eo))
    need(len(gate) == len(GATE_EXPECT), "Gate-Laenge")
    print("ERGEBNIS:", "ok" if ok else "FEHLER")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
