#!/bin/bash
# xsim-Tests Stufe 4 (in WSL):  tools/f1_patch/stage4/sim/run_sim.sh <ordner mit hooks.S>  [ausgabeordner]
#  1) f1midi-Kern fuer XS1 uebersetzt (gleiche Flags wie der Blob) + test_f1midi.c
#  2) echte Haken (hooks.S) + f1glue.c + f1midi.c mit Attrappen der NI-Routinen (sim_hooks.c, hook_test.S)
set -eo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/.."
HOOKS="$(realpath "$1")/hooks.S"
OUT="$(realpath -m "${2:-$HERE/../../../../work/stage4/sim}")"
TOOLS="${XMOS_TOOLS:-$HOME/xmos/XMOS/xTIMEcomposer/Community_14.4.1}"
cd "$TOOLS" && source SetEnv >/dev/null && cd - >/dev/null
export LD_LIBRARY_PATH="$HOME/xmos/compat:$LD_LIBRARY_PATH"
ROOT="$(realpath "$HERE/../../../..")"
mkdir -p "$ROOT/work/tmp"; export TMPDIR="$ROOT/work/tmp" TMP="$ROOT/work/tmp" TEMP="$ROOT/work/tmp"
mkdir -p "$OUT"; cd "$OUT"
CF=(-Os -target=XK-1A -std=gnu99 -fno-builtin -Wall -Werror "-I$SRC")
xcc "${CF[@]}" "$SRC/test_f1midi.c" "$SRC/f1midi.c" "$SRC/anim.c" -o kern.xe
xsim kern.xe | tee kern.txt
grep -q "alle .* bestanden" kern.txt
xcc "${CF[@]}" "$SRC/test_reedit.c" "$SRC/f1midi.c" "$SRC/anim.c" -o reedit.xe
xsim reedit.xe | tee reedit.txt
grep -q "alle .* bestanden" reedit.txt
xcc "${CF[@]}" -DF1_SNAP_TRIES_TEST=4 "$HERE/sim_hooks.c" "$HERE/hook_test.S" "$HOOKS" "$SRC/f1glue.c" "$SRC/f1midi.c" "$SRC/anim.c" -o haken.xe
# Speicherlage: alle geladenen Sektionen des Testprogramms unter 0x1BE80 (NI-Attrappen/Blob-RAM liegen darueber)
xobjdump --split haken.xe >/dev/null
for f in image_n0c0*.elf; do
  readelf -SW "$f" | awk '$0 ~ /\] \./ && $8 ~ /A/ { a=strtonum("0x"$4); s=strtonum("0x"$6); if (a+s > 0x1BE80 && a < 0x20000 && s > 0) { print "Sektion zu hoch: " $0; bad=1 } } END { exit bad }'
done
xsim haken.xe | tee haken.txt
grep -q "alle .* bestanden" haken.txt
# Gegenprobe: dieselbe Pruefung mit Einfachlesung (F1_SNAP_TRIES=1) muss zerrissene Reglerwerte finden,
# sonst ist der Nebenlaeufigkeitstest wirkungslos.
xcc "${CF[@]}" -DF1_SNAP_TRIES=1 -DF1_SNAP_TRIES_TEST=1 "$HERE/sim_hooks.c" "$HERE/hook_test.S" "$HOOKS" "$SRC/f1glue.c" "$SRC/f1midi.c" "$SRC/anim.c" -o haken_snap1.xe
xsim haken_snap1.xe > haken_snap1.txt || true
grep "SCHREIBER" haken_snap1.txt | tee -a haken.txt
N1="$(sed -n 's/.*ZERRISSEN \([0-9]*\).*/\1/p' haken_snap1.txt)"
test -n "$N1" && test "$N1" -gt 0 || { echo "Gegenprobe F1_SNAP_TRIES=1 fand keine zerrissene Lesung" >&2; exit 1; }
echo "Gegenprobe Einfachlesung: $N1 zerrissene Werte erkannt (erwartet > 0)" | tee -a haken.txt
