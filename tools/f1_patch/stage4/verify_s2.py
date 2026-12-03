"""Gegenpruefung des Stufe-2-Kerns anhand der xdis-Listings (nur lesen).

  python -I verify_s2.py work/stage1/core0_s1.lst work/stage2/core0_s2.lst work/stage2/build/blob.elf

Prueft: (1) ausserhalb des Blob-Bereichs unterscheiden sich Stufe 1 und 2 nur an 0x1056e, 0x10646, 0x10fb4;
(2) einzige Verweise von aussen in 0x14374..0x15037: die drei Haken-bl und der tote Testmodus-Aufruf 0x1066e;
(3) die Haken-bl zeigen auf f1_tx_hook / f1_rx_hook / f1_gate laut ELF; (4) der RX-Haken ruft im DFU-Fall
0x167a4, der TX-Haken ruft kein NI-Original direkt; (5) aus dem Blob gehen bl nur an die erlaubten NI-Routinen;
(6) Ressourcenbilanz wie NI: im Blob-Code kein getr/freer/getst/setsr/clrsr/ecall*/freet/init t/start t/msync/
mjoin/ssync/tsetr/setc/setd/eeu/waiteu (keine Threads, Timer, Locks, Kanalenden, Events, Interrupts);
(7) das Gate schreibt nur r1/r11, benutzt kein sp und liest dp nur als dp[0x412].
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from f1_stage2 import elf_load, REGION  # noqa: E402

ALLOWED_NI = {0x1715c, 0x17188, 0x167a4}
FORBIDDEN = ("getr", "freer", "getst", "setsr", "clrsr", "ecallf", "ecallt", "freet", "init", "start",
             "msync", "mjoin", "ssync", "tsetr", "tsetmr", "setc", "setd", "setv", "eeu", "waiteu", "kentsp",
             "kcall", "krestsp", "outct", "chkct", "out", "in", "testct", "setrdy", "setclk")
GATE_EXPECT = [("ldap", "r11"), ("ldw", "r1, r11[0]"), ("bt", "r1"), ("ldw", "r1, dp[0x412]"), ("bt", "r1"),
               ("ldw", "r1, r11[1]"), ("bf", "r1"), ("stw", "r1, r11[0]"), ("ldc", "r1, 0"),
               ("stw", "r1, r11[1]"), ("mkmsk", "r1, 1"), ("retsp", "0"), ("ldw", "r1, dp[0x412]"),
               ("bf", "r1"), ("stw", "r11, r11[1]"), ("ldc", "r1, 0"), ("retsp", "0")]


def parse(path):
    ins = {}
    for l in open(path, encoding="utf-8", errors="replace"):
        m = re.match(r"^([0-9a-f]{5})\s+([0-9a-f]+)\s+(\S+)\s*(.*?)\s*$", l)
        if m:
            a = int(m.group(1), 16)
            refs = [int(x, 16) for x in re.findall(r"(?:->|@)\s*0x([0-9a-f]+)", m.group(4))]
            ins[a] = (m.group(2), m.group(3), m.group(4), refs)
    return ins


def norm(op):
    return re.sub(r"\s*(->|@).*$", "", op).strip()


def main(l1, l2, elf):
    s1, s2 = parse(l1), parse(l2)
    _, _, syms = elf_load(elf)
    ok = True

    def need(cond, txt):
        nonlocal ok
        if not cond:
            print("FEHLER:", txt)
            ok = False

    inside = lambda a: REGION[0] <= a < REGION[1]
    diff = sorted(a for a in set(s1) | set(s2) if not inside(a) and s1.get(a, ("",))[0] != s2.get(a, ("",))[0])
    print("Unterschiede Stufe 1 -> 2 ausserhalb des Blob-Bereichs:", [hex(a) for a in diff])
    # Stufe 1 hatte an 0x1056e/0x10646 je zwei 2-Byte-Befehle (clre; waiteu / ldc; nop); 0x10fb4 ist 4 Byte
    need(diff == [0x1056e, 0x10570, 0x10646, 0x10648, 0x10fb4], "Diff ausserhalb des Blobs")
    need(s1[0x10fb4][1:3] == ("ldw", s1[0x10fb4][2]) and "dp[0x412]" in s1[0x10fb4][2], "0x10fb4 in Stufe 1")
    ext = sorted((a, r) for a, v in s2.items() if not inside(a) for r in v[3] if inside(r))
    print("Verweise von aussen in den Blob:", [(hex(a), hex(r)) for a, r in ext])
    need(ext == [(0x1056e, syms["f1_rx_hook"]), (0x10646, syms["f1_tx_hook"]), (0x1066e, 0x14374),
                 (0x10fb4, syms["f1_gate"])], "Verweise in den Blob")
    for name in ("f1_tx_hook", "f1_rx_hook"):
        a = syms[name]
        need(s2[a][1] == "stw" and "r4, sp[0" in s2[a][2], "%s beginnt nicht mit stw r4, sp[0]" % name)
    code_lo = syms["f1_tx_hook"]
    code = lambda a: code_lo <= a < syms["_cp"]        # ohne Startwort/Flags/Literale am Anfang und cp-Tabellen
    blob_calls = sorted({r for a, v in s2.items() if code(a) and v[1] in ("bl", "bla") for r in v[3] if not inside(r)})
    print("bl aus dem Blob nach aussen:", [hex(r) for r in blob_calls])
    need(set(blob_calls) <= ALLOWED_NI and ALLOWED_NI <= set(blob_calls), "NI-Aufrufe aus dem Blob")
    for name, want in (("f1_tx_hook", set()), ("f1_rx_hook", {0x167a4})):
        a = syms[name]
        calls = {r for x, v in sorted(s2.items()) if a <= x < a + 0x62 and v[1] == "bl" for r in v[3] if not inside(r)}
        print("%s ruft NI direkt: %s" % (name, sorted(hex(c) for c in calls)))
        need(calls == want, "%s: NI-Aufrufe %s" % (name, calls))
    # (6) Ressourcen
    bad = sorted((a, v[1], v[2]) for a, v in s2.items() if code(a) and v[1] in FORBIDDEN)
    print("Ressourcen-/Event-Befehle im Blob-Code:", [("%x" % a, m, o) for a, m, o in bad])
    need(not bad, "Blob enthaelt Ressourcen-/Event-Befehle")
    # (7) Gate
    g0 = syms["f1_gate"]
    gins = [(x, v) for x, v in sorted(s2.items()) if g0 <= x < g0 + 0x40][:len(GATE_EXPECT)]
    gate = [(v[1], norm(v[2])) for x, v in gins]
    need(gins and gins[0][1][3] == [syms["f1_gate_flags"]], "Gate: ldap zeigt nicht auf f1_gate_flags")
    print("f1_gate:", gate)
    for (m, o), (em, eo) in zip(gate, GATE_EXPECT):
        need(m == em and (o == eo or (m in ("ldap", "bt", "bf") and o.startswith(eo + ","))),
             "Gate: %s %s statt %s %s" % (m, o, em, eo))
    need(len(gate) == len(GATE_EXPECT), "Gate-Laenge")
    for m, o in gate:
        regs = set(re.findall(r"\b(r\d+|sp|lr|cp)\b", o))
        need(regs <= {"r1", "r11"} or (m == "ldw" and regs <= {"r1"} and "dp[0x412]" in o),
             "Gate benutzt fremdes Register: %s %s" % (m, o))
    print("ERGEBNIS:", "ok" if ok else "FEHLER")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
