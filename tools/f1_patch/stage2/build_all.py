"""Stufe 1 und Stufe 2/3 komplett bauen und pruefen (Windows-Python mit capstone, Schritte in WSL ueber `wsl -e bash -lc`).

  python -I tools/f1_patch/stage2/build_all.py

  Stufe 1
   1. f1_stage1.py                                              -> work/stage1/core0_s1.bin, tile0_s1.bin
   2. build_f1.sh (xflash, Upgrade 0, Factory 12)               -> work/stage1/f1_stage1_raw.bin      WSL
   3. z2image.py check, xdis.py-Listing                         -> work/stage1/core0_s1.lst
  Stufe 2/3
   4. Host-Test f1midi (gcc -std=c99 -Wall -Wextra -Werror, mit ASan/UBSan, -O0 und -O2)            WSL
   5. Pruefungs-Test pruefung/test_pruefung_s2.c (ASan/UBSan)                                         WSL
   6. Blob bauen (gen_hooks.py, xcc -Os, gelinkt fuer 0x14374)  -> work/stage2/build/blob.elf        WSL
   7. xsim: f1midi auf XS1 + echte Haken/Gate mit NI-Attrappen  -> work/stage2/sim/*.txt            WSL
   8. f1_stage2.py (ruft Stufe 1)                                -> work/stage2/core0_s2.bin, tile0_s2.bin
   9. build_f1.sh                                                -> work/stage2/f1_stage2_raw.bin    WSL
  10. z2image.py check, xdis.py-Listing, verify_s2.py
Zwischendateien der Werkzeuge liegen unter work/tmp (nicht /tmp). Schickt nichts ans Geraet.
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
WROOT = "/mnt/c" + ROOT[2:].replace("\\", "/") if ROOT[1] == ":" else ROOT
PY = [sys.executable, "-I"]
TMP = 'export TMPDIR="%s/work/tmp" TMP="%s/work/tmp" TEMP="%s/work/tmp"; ' % ((WROOT,) * 3)


def wsl(cmd):
    print("WSL$", cmd)
    subprocess.run(["wsl", "-e", "bash", "-lc", 'cd "%s" && mkdir -p work/tmp && %s%s' % (WROOT, TMP, cmd)], check=True)


def run(args):
    print("$", " ".join(args))
    subprocess.run(args, check=True, cwd=ROOT)


def sha(f):
    return hashlib.sha256(open(os.path.join(ROOT, f), "rb").read()).hexdigest()


def main():
    for d in ("work/stage1", "work/stage2/test", "work/tmp"):
        os.makedirs(os.path.join(ROOT, d), exist_ok=True)
    # ---- Stufe 1 ----
    run(PY + ["tools/f1_patch/f1_stage1.py", "work/core0.bin", "work/stage1/core0_s1.bin"])
    s1 = open(os.path.join(ROOT, "work/stage1/core0_s1.bin"), "rb").read()
    with open(os.path.join(ROOT, "work/stage1/tile0_s1.bin"), "wb") as f:
        f.write(s1[:-4])                           # ohne Pruefwort, fuer build_f1.sh
    wsl("bash tools/f1_build/build_f1.sh work/stage1/tile0_s1.bin work/stage1/f1_stage1_raw.bin 0 12")
    run(PY + ["tools/ni_xmos_tools/z2image.py", "check", "work/stage1/f1_stage1_raw.bin"])
    run(PY + ["tools/z2_patch/tools/xdis.py", "work/stage1/core0_s1.bin", "work/stage1/core0_s1.lst"])
    # ---- Stufe 2/3 ----
    for opt in ("", "-O2 "):
        wsl("gcc -std=c99 %s-Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all "
            "tools/f1_patch/stage2/f1midi.c tools/f1_patch/stage2/test_f1midi.c -o work/stage2/test/test_f1midi "
            "&& work/stage2/test/test_f1midi" % opt)
    wsl("gcc -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all "
        "-Itools/f1_patch/stage2 tools/f1_patch/stage2/f1midi.c tools/f1_patch/stage2/pruefung/test_pruefung_s2.c "
        "-o work/stage2/test/test_pruefung_s2 && work/stage2/test/test_pruefung_s2 > work/stage2/test/pruefung_s2.txt; "
        "r=$?; tail -3 work/stage2/test/pruefung_s2.txt; exit $r")
    wsl("bash tools/f1_patch/stage2/build_blob.sh work/stage2/build")
    wsl("bash tools/f1_patch/stage2/sim/run_sim.sh work/stage2/build work/stage2/sim")
    run(PY + ["tools/f1_patch/f1_stage2.py", "work/core0.bin", "work/stage2/build/blob.elf", "work/stage2/core0_s2.bin"])
    wsl("bash tools/f1_build/build_f1.sh work/stage2/tile0_s2.bin work/stage2/f1_stage2_raw.bin 0 12")
    run(PY + ["tools/ni_xmos_tools/z2image.py", "check", "work/stage2/f1_stage2_raw.bin"])
    run(PY + ["tools/z2_patch/tools/xdis.py", "work/stage2/core0_s2.bin", "work/stage2/core0_s2.lst"])
    run(PY + ["tools/f1_patch/stage2/verify_s2.py", "work/stage1/core0_s1.lst", "work/stage2/core0_s2.lst",
              "work/stage2/build/blob.elf"])
    for f in ("work/stage1/core0_s1.bin", "work/stage1/tile0_s1.bin", "work/stage1/f1_stage1_raw.bin",
              "work/stage2/build/blob.elf", "work/stage2/core0_s2.bin", "work/stage2/tile0_s2.bin",
              "work/stage2/f1_stage2_raw.bin"):
        print("%s  %s" % (sha(f), f))


if __name__ == "__main__":
    main()
