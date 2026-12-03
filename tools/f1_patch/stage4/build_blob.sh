#!/bin/bash
# Baut den Stufe-4-Blob (Re:Edit) fuer feste Adresse 0x14374 (in WSL, xTIMEcomposer 14.4.1).
#   tools/f1_patch/stage2/build_blob.sh <ausgabeordner>
# Ergebnis: <ausgabeordner>/blob.elf (Programm-ELF des Blobs, nur eigene Sektionen) + hooks.S + Objekte.
set -eo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$(realpath -m "${1:-$HERE/../../../work/stage4/build}")"
TOOLS="${XMOS_TOOLS:-$HOME/xmos/XMOS/xTIMEcomposer/Community_14.4.1}"
cd "$TOOLS" && source SetEnv >/dev/null && cd - >/dev/null
export LD_LIBRARY_PATH="$HOME/xmos/compat:$LD_LIBRARY_PATH"
mkdir -p "$OUT"
# Zwischendateien der Werkzeuge im Projekt halten (nicht /tmp)
ROOT="$(realpath "$HERE/../../..")"
mkdir -p "$ROOT/work/tmp"; export TMPDIR="$ROOT/work/tmp" TMP="$ROOT/work/tmp" TEMP="$ROOT/work/tmp"
cd "$OUT"
rm -f ./*.o ./*.xe ./image_n0c0*.elf blob.elf anim.elf
python3 "$HERE/gen_hooks.py" "$HERE/f1layout.h" hooks.S
CF=(-Os -target=XK-1A -std=gnu99 -fno-builtin -Wall -Werror "-I$HERE" -DF1M_CFG_ADDR=0x1681C)
# --- Animations-Blob (anim.c + anim_tramp.S) fuer F1_ANIM_ADDR im Tabellenbereich, eigener cp ---
ANIM_ADDR="$(awk '$1=="#define" && $2=="F1_ANIM_ADDR" {print $3}' "$HERE/f1layout.h")"
mkdir -p anim && cd anim && rm -f ./*.o ./*.xe ./image_n0c0*.elf
xcc "${CF[@]}" -DF1M_ANIM_BLOB -c "$HERE/anim.c" -o anim.o
xcc -target=XK-1A -c "$HERE/anim_tramp.S" -o anim_tramp.o
xcc -target=XK-1A -nostartfiles -nostdlib -Xmapper --retain -Xmapper --image-base -Xmapper "$ANIM_ADDR"     anim_tramp.o anim.o -o anim.xe 2>&1 | grep -v -E "Image base on command line|No _start symbol" || true
test -f anim.xe
xobjdump --split anim.xe >/dev/null
for f in image_n0c0*.elf; do
  if xobjdump -t "$f" | grep -q " f1m_anim_impl$"; then cp "$f" ../anim.elf; fi
done
cd ..
test -f anim.elf
xobjdump -d anim.elf > anim.dis
xobjdump -t anim.elf > anim.sym
ANIM_ENTRY="$(awk '$NF=="f1m_anim" && $0 !~ /ABS/ {print $1}' anim.sym)"
ANIM_STK="$(awk '$NF=="f1m_anim.nstackwords" {print $1}' anim.sym)"
test -n "$ANIM_ENTRY" && test -n "$ANIM_STK"
echo "anim.elf: Einstieg $ANIM_ENTRY, Stack $ANIM_STK Woerter"
xcc "${CF[@]}" -c "$HERE/f1midi.c" -o f1midi.o
xcc "${CF[@]}" -c "$HERE/f1glue.c" -o f1glue.o
xcc -target=XK-1A -c hooks.S -o hooks.o
# NI-Routinen als absolute Symbole; .nstackwords = Stackbedarf laut Listing (0x17188: entsp 4 + 0x17a76 entsp 7)
NI=(ni_xud_getbuf=0x1715c ni_xud_setbuf=0x17188 ni_orig_rx=0x167a4 f1m_anim=$ANIM_ENTRY)
STK=(ni_xud_getbuf.nstackwords=1 ni_xud_setbuf.nstackwords=11 f1m_anim.nstackwords=$((ANIM_STK)))
MAP=()
for s in "${NI[@]}" "${STK[@]}"; do MAP+=(-Xmapper --defsymbol -Xmapper "$s"); done
for f in ni_xud_getbuf ni_xud_setbuf f1m_anim; do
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
