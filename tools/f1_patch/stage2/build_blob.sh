#!/bin/bash
# Baut den Stufe-2/3-Blob fuer feste Adresse 0x14374 (in WSL, xTIMEcomposer 14.4.1).
#   tools/f1_patch/stage2/build_blob.sh <ausgabeordner>
# Ergebnis: <ausgabeordner>/blob.elf (Programm-ELF des Blobs, nur eigene Sektionen) + hooks.S + Objekte.
set -eo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$(realpath -m "${1:-$HERE/../../../work/stage2/build}")"
TOOLS="${XMOS_TOOLS:-$HOME/xmos/XMOS/xTIMEcomposer/Community_14.4.1}"
cd "$TOOLS" && source SetEnv >/dev/null && cd - >/dev/null
export LD_LIBRARY_PATH="$HOME/xmos/compat:$LD_LIBRARY_PATH"
mkdir -p "$OUT"
# Zwischendateien der Werkzeuge im Projekt halten (nicht /tmp)
ROOT="$(realpath "$HERE/../../..")"
mkdir -p "$ROOT/work/tmp"; export TMPDIR="$ROOT/work/tmp" TMP="$ROOT/work/tmp" TEMP="$ROOT/work/tmp"
cd "$OUT"
rm -f ./*.o ./*.xe ./image_n0c0*.elf blob.elf
python3 "$HERE/gen_hooks.py" "$HERE/f1layout.h" hooks.S
CF=(-Os -target=XK-1A -std=gnu99 -fno-builtin -Wall -Werror "-I$HERE")
xcc "${CF[@]}" -c "$HERE/f1midi.c" -o f1midi.o
xcc "${CF[@]}" -c "$HERE/f1glue.c" -o f1glue.o
xcc -target=XK-1A -c hooks.S -o hooks.o
# NI-Routinen als absolute Symbole; .nstackwords = Stackbedarf laut Listing (0x17188: entsp 4 + 0x17a76 entsp 7)
NI=(ni_xud_getbuf=0x1715c ni_xud_setbuf=0x17188 ni_orig_rx=0x167a4)
STK=(ni_xud_getbuf.nstackwords=1 ni_xud_setbuf.nstackwords=11)
MAP=()
for s in "${NI[@]}" "${STK[@]}"; do MAP+=(-Xmapper --defsymbol -Xmapper "$s"); done
for f in ni_xud_getbuf ni_xud_setbuf; do
  MAP+=(-Xmapper --defsymbol -Xmapper "$f.maxcores=1" -Xmapper --defsymbol -Xmapper "$f.maxtimers=0"
        -Xmapper --defsymbol -Xmapper "$f.maxchanends=0")
done
xcc -target=XK-1A -nostartfiles -nostdlib -Xmapper --retain -Xmapper --image-base -Xmapper 0x14374 \
    "${MAP[@]}" hooks.o f1glue.o f1midi.o -o blob.xe 2>&1 | grep -v -E "Image base on command line|No _start symbol" || true
test -f blob.xe
xobjdump --split blob.xe >/dev/null
# das Programm-ELF ist das mit f1_tx_hook (das andere ist der Lader-Stub des Mappers)
for f in image_n0c0*.elf; do
  if xobjdump -t "$f" | grep -q " f1_tx_hook$"; then cp "$f" blob.elf; fi
done
test -f blob.elf
xobjdump -d blob.elf > blob.dis
xobjdump -t blob.elf > blob.sym
echo "blob.elf: $(sha256sum blob.elf | cut -c1-16)"
