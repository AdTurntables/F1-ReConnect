#!/bin/bash
# Build a Traktor Kontrol F1 (MK1) DFU upgrade image from ONE raw tile memory image (loaded at 0x10000).
# Abgeleitet aus tools/z2_patch/firmware/build/build_image.sh (Z2, zwei Kerne).
#
# Usage (in WSL):  ./build_f1.sh tile0.bin out.bin [upgrade-version] [factory-version]
# tile0.bin = Speicherabbild ab 0x10000 OHNE abschliessendes Pruefwort (xflash haengt es an).
#   Aus work/core0.bin (12118 Woerter inkl. Pruefwort): head -c -4 core0.bin > tile0.bin
# Probe: mit NIs unveraendertem Kern ist out.bin byte-identisch zu
#   reference/f1_fw_000B_DeviceUpdater170_raw.bin (siehe docs/LANDKARTE_SPEICHER_BAU.md).
set -eo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
TOOLS="${XMOS_TOOLS:-$HOME/xmos/XMOS/xTIMEcomposer/Community_14.4.1}"
T0="$(realpath "$1")"; OUT="$(realpath -m "$2")"; VER="${3:-0}"; FAC="${4:-12}"
MKELF="${MKELF:-$HERE/../z2_patch/tools/mkelf.py}"
cd "$TOOLS" && source SetEnv >/dev/null && cd - >/dev/null
export LD_LIBRARY_PATH="$HOME/xmos/compat:$LD_LIBRARY_PATH"   # libtinfo.so.5 -> .so.6 shim
# Temp-Ordner im Projekt (Firmware-Bytes nur unter dem Projektordner), nicht /tmp
ROOT="$(realpath "$HERE/../..")"
mkdir -p "$ROOT/work/tmp"
W="$(mktemp -d "$ROOT/work/tmp/build_f1.XXXXXX")"
export TMPDIR="$W" TMP="$W" TEMP="$W"
trap 'rm -rf "$W"' EXIT
python3 "$MKELF" "$T0" "$W/t0.elf"
xcc -O2 "$HERE/f1.xn" "$HERE/stub.xc" -o "$W/base.xe"
xobjdump --replace "0,0,$W/t0.elf" "$W/base.xe" >/dev/null
xflash --noinq --factory-version "$FAC" --no-compression --upgrade "$VER" "$W/base.xe" -o "$OUT"
xflash_image_check -f "$OUT" -v tools_12 -t SPI || echo "WARN: xflash_image_check meldet Fehler" >&2
sha256sum "$OUT"
