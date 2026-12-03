"""Stufe 4 (Re:Edit) komplett bauen und pruefen (Windows-Python mit capstone, Schritte in WSL ueber `wsl -e bash -lc`).

  python -I tools/f1_patch/stage4/build_all.py

   1. f1_stage1.py + xdis-Listing (Vergleichsbasis)             -> work/stage4/s1/core0_s1.bin, .lst
   2. Host-Tests: test_f1midi (Stufe-2/3-Verhalten mit Standardtabelle), Pruefungs-Test S2, test_reedit
      (Stufe-4-Funktionen, Vergleich der C- mit der Python-Standardtabelle); gcc -O0/-O2, ASan/UBSan    WSL
   3. Blob bauen (gen_hooks.py, xcc -Os, gelinkt fuer 0x14374, -DF1M_CFG_ADDR=0x1681C)               WSL
   4. xsim: Kern-Tests auf XS1 + echte Haken/Gate mit NI-Attrappen                                   WSL
   5. f1_stage4.py                                                -> work/stage4/core0_s4.bin, tile0_s4.bin
   6. build_f1.sh                                                 -> work/stage4/f1_stage4_raw.bin    WSL
   7. f1dfu-Strukturpruefung, xdis-Listing, verify_s4.py
   8. Gegenprobe Re:Edit: Kern mit Testtabelle ueber xflash gebaut == f1cfg.patch_image(Basis, Testtabelle)
Zwischendateien der Werkzeuge liegen unter work/tmp (nicht /tmp). Schickt nichts ans Geraet.
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
WROOT = ("/mnt/%s%s" % (ROOT[0].lower(), ROOT[2:].replace("\\", "/"))) if ROOT[1] == ":" else ROOT
PY = [sys.executable, "-I"]
TMP = 'export TMPDIR="%s/work/tmp" TMP="%s/work/tmp" TEMP="%s/work/tmp"; ' % ((WROOT,) * 3)
S4 = "tools/f1_patch/stage4"
SAN = "-Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all"

sys.path.insert(0, os.path.join(ROOT, "tools", "reedit"))
sys.path.insert(0, os.path.join(ROOT, "tools", "f1_patch"))


def wsl(cmd):
    print("WSL$", cmd)
    subprocess.run(["wsl", "-e", "bash", "-lc", 'cd "%s" && mkdir -p work/tmp && %s%s' % (WROOT, TMP, cmd)], check=True)


def run(args):
    print("$", " ".join(args))
    subprocess.run(args, check=True, cwd=ROOT)


def p(f):
    return os.path.join(ROOT, f)


def sha(f):
    return hashlib.sha256(open(p(f), "rb").read()).hexdigest()


def test_table():
    """Belegung, die moeglichst viele Bytes der Tabelle anders setzt als die Standardbelegung."""
    import f1cfg
    m = f1cfg.default_mapping()
    m["name"] = "Gegenprobe build_all"
    m["shift_umschalter"] = True
    m["lokale_leds"] = True
    for i, (key, t) in enumerate(sorted(m["tasten"].items())):
        t["ebene"][0].update(typ="cc", kanal=1 + i % 16, nummer=(i * 7) % 128, an=100, aus=3, umschalter=bool(i % 2))
        t["ebene"][1].update(typ="pc", kanal=16 - i % 16, nummer=i)
        t["led_aus"], t["led_an"] = (i * 5) % 128, 127 - i
    for i, key in enumerate(f1cfg.ANALOG):
        m["regler"][key]["ebene"][1].update(kanal=9, nummer=100 + i, min=127, max=0)
    m["encoder"]["ebene"][1].update(modus="absolut", kanal=3, nummer=1)
    return f1cfg.encode(m)


def main():
    for d in ("work/stage4/s1", "work/stage4/test", "work/stage4/check", "work/tmp"):
        os.makedirs(p(d), exist_ok=True)
    # ---- 1. Vergleichsbasis Stufe 1 ----
    run(PY + ["tools/f1_patch/f1_stage1.py", "work/core0.bin", "work/stage4/s1/core0_s1.bin"])
    run(PY + ["tools/z2_patch/tools/xdis.py", "work/stage4/s1/core0_s1.bin", "work/stage4/s1/core0_s1.lst"])
    # ---- 2. Host-Tests ----
    run(PY + ["tools/reedit/f1cfg.py", "default", "work/stage4/test/default_cfg.bin"])
    for opt in ("", "-O2 "):
        wsl("gcc -std=c99 %s%s %s/f1midi.c %s/anim.c %s/test_f1midi.c -o work/stage4/test/test_f1midi && work/stage4/test/test_f1midi"
            % (opt, SAN, S4, S4, S4))
        wsl("gcc -std=c99 %s%s %s/f1midi.c %s/anim.c %s/test_reedit.c -o work/stage4/test/test_reedit && "
            "work/stage4/test/test_reedit work/stage4/test/default_cfg.bin" % (opt, SAN, S4, S4, S4))
    wsl("gcc -std=c99 %s -I%s %s/f1midi.c %s/pruefung/test_pruefung_s2.c -o work/stage4/test/test_pruefung_s2 && "
        "work/stage4/test/test_pruefung_s2 > work/stage4/test/pruefung_s2.txt; r=$?; tail -1 work/stage4/test/pruefung_s2.txt; "
        "exit $r" % (SAN, S4, S4, S4))
    # ---- 3./4. Blob + Simulation ----
    wsl("bash %s/build_blob.sh work/stage4/build" % S4)
    wsl("bash %s/sim/run_sim.sh work/stage4/build work/stage4/sim" % S4)
    # ---- 5./6. Kern + Image ----
    run(PY + ["tools/f1_patch/f1_stage4.py", "work/core0.bin", "work/stage4/build/blob.elf", "work/stage4/core0_s4.bin"])
    wsl("bash tools/f1_build/build_f1.sh work/stage4/tile0_s4.bin work/stage4/f1_stage4_raw.bin 0 12")
    # ---- 7. Pruefungen ----
    import f1cfg
    from f1 import image
    raw = open(p("work/stage4/f1_stage4_raw.bin"), "rb").read()
    probs = image.transfer_problems(raw)
    assert not probs, probs
    assert f1cfg.read_table(raw) == f1cfg.default_table(), "Standardtabelle nicht im Image"
    run(PY + ["tools/z2_patch/tools/xdis.py", "work/stage4/core0_s4.bin", "work/stage4/core0_s4.lst"])
    run(PY + ["%s/verify_s4.py" % S4, "work/stage4/s1/core0_s1.lst", "work/stage4/core0_s4.lst",
              "work/stage4/build/blob.elf"])
    # ---- 8. Gegenprobe Re:Edit-Einsetzen gegen echten xflash-Bau ----
    import f1_stage4
    tab = test_table()
    core = open(p("work/core0.bin"), "rb").read()
    core_t, _ = f1_stage4.patch(core, p("work/stage4/build/blob.elf"), table=tab)
    with open(p("work/stage4/check/tile0_test.bin"), "wb") as fh:
        fh.write(core_t[:-4])
    wsl("bash tools/f1_build/build_f1.sh work/stage4/check/tile0_test.bin work/stage4/check/f1_test_xflash.bin 0 12")
    built = open(p("work/stage4/check/f1_test_xflash.bin"), "rb").read()
    patched = f1cfg.patch_image(raw, tab)
    assert patched == built, "Re:Edit-Einsetzen weicht vom xflash-Bau ab"
    assert f1cfg.same_except_table(raw, patched) and not f1cfg.same_except_table(raw, built[:-1] + b"\x01")
    assert f1cfg.patch_image(raw, f1cfg.default_table()) == raw
    print("Gegenprobe Re:Edit: Einsetzen == xflash-Bau (%d Byte, SHA %s)" % (len(built), hashlib.sha256(built).hexdigest()[:16]))
    for f in ("work/stage4/build/blob.elf", "work/stage4/core0_s4.bin", "work/stage4/tile0_s4.bin",
              "work/stage4/f1_stage4_raw.bin"):
        print("%s  %s" % (sha(f), f))


if __name__ == "__main__":
    main()
