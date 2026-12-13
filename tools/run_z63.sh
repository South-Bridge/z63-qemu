#!/bin/bash
# Launch the nikon-z63 machine with the inputs you have, checking first that
# the ones the machine cannot start without are there.
#
#   run_z63.sh --assets DIR --card FILE [--tag NAME] [--accel single|mt]
#              [--extra-machine ",foo=bar"]
#
# --assets is the directory holding the camera inputs (see docs/BUILD.md §2):
#   eg.bi  loader.bin  snor_user.bin (or snor.bin)  ex.bi  nand.img  bars.raw
# --card is a raw image file for the CFexpress card; a blank 2 GiB file is fine:
#   truncate -s 2G card.raw
#
# Everything the machine writes goes next to the card image, named after --tag.
set -u

ASSETS=""
CARD=""
TAG="z63"
ACCEL="single"
EXTRA=""
MPORT="${MPORT:-4544}"
QPORT="${QPORT:-4545}"

# The binary: $QEMU, then PATH, then the usual in-tree build directory.
if [ -n "${QEMU:-}" ]; then
  :
elif command -v qemu-system-aarch64 >/dev/null 2>&1; then
  QEMU=$(command -v qemu-system-aarch64)
elif [ -x ./build/qemu-system-aarch64 ]; then
  QEMU=./build/qemu-system-aarch64
elif [ -x ../build/qemu-system-aarch64 ]; then
  QEMU=../build/qemu-system-aarch64
else
  QEMU=qemu-system-aarch64
fi

usage() { sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-1}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --assets) ASSETS=${2:?}; shift 2 ;;
    --card)   CARD=${2:?};   shift 2 ;;
    --tag)    TAG=${2:?};    shift 2 ;;
    --accel)  ACCEL=${2:?};  shift 2 ;;
    --extra-machine) EXTRA=${2:?}; shift 2 ;;
    -h|--help) usage 0 ;;
    *) echo "unknown option: $1" >&2; usage 1 ;;
  esac
done

[ -n "$ASSETS" ] || { echo "--assets is required" >&2; usage 1; }
[ -n "$CARD" ]   || { echo "--card is required" >&2; usage 1; }
[ -d "$ASSETS" ] || { echo "no such directory: $ASSETS" >&2; exit 1; }
[ -x "$(command -v "$QEMU")" ] || { echo "cannot run $QEMU (set QEMU=)" >&2; exit 1; }

missing=0
for f in eg.bi loader.bin ex.bi nand.img; do
  if [ ! -f "$ASSETS/$f" ]; then
    echo "missing $ASSETS/$f -- see docs/BUILD.md section 2" >&2
    missing=1
  fi
done
# The SNOR_USER body turns up under either name depending on how it was cut.
if [ -f "$ASSETS/snor_user.bin" ]; then
  SNOR="$ASSETS/snor_user.bin"
elif [ -f "$ASSETS/snor.bin" ]; then
  SNOR="$ASSETS/snor.bin"
else
  echo "missing $ASSETS/snor_user.bin (or snor.bin) -- see docs/BUILD.md section 2" >&2
  missing=1
fi
[ "$missing" = 0 ] || exit 1

RAW=""
[ -f "$ASSETS/bars.raw" ] && RAW=",z9-capture=on,z9-capture-raw=$ASSETS/bars.raw" \
  || echo "note: no bars.raw, starting without live view" >&2

OUT=$(dirname "$CARD")
if [ ! -f "$CARD" ]; then
  echo "note: $CARD does not exist; making a blank 2 GiB card there" >&2
  truncate -s 2G "$CARD" || exit 1
fi

case "$ACCEL" in
  single) ACCEL_ARGS="-accel tcg,thread=single" ;;   # keys work; see BUILD.md §6
  mt|multi) ACCEL_ARGS="" ;;
  *) echo "--accel wants single or mt" >&2; exit 1 ;;
esac

MACHINE="nikon-z63,power-off=continue,lens=on"
MACHINE="$MACHINE,loader=$ASSETS/loader.bin"
MACHINE="$MACHINE,nand=$ASSETS/nand.img"
MACHINE="$MACHINE,snor-user=$SNOR"
MACHINE="$MACHINE,mcu-image=$ASSETS/ex.bi"
MACHINE="$MACHINE$RAW"
MACHINE="$MACHINE,gfx-skip-unmodelled=on,sio-sink=5:9:8:7,cfexpress=on"
MACHINE="$MACHINE,scanout-live=$OUT/live_$TAG.bin,scanout-dump=$OUT/frame_$TAG.ppm"
MACHINE="$MACHINE$EXTRA"

echo "assets  $ASSETS"
echo "card    $CARD"
echo "outputs $OUT/live_$TAG.bin, $OUT/serial_$TAG.log"
echo "keys    QMP 127.0.0.1:$QPORT  (qom-set /machine mcu-keys menu, hold ~0.2 s)"
echo "screen  python3 $(dirname "$0")/webview.py   (TAG=$TAG, watch $OUT/live_$TAG.bin)"
echo "machine $MACHINE"
echo

exec "$QEMU" -name "z63-$TAG" \
  -machine "$MACHINE" \
  -drive "if=none,id=cf,file=$CARD,format=raw" \
  -device "nvme,drive=cf,serial=Z63CF$TAG,bus=dw-pcie,addr=0" \
  -cpu cortex-a53 -smp 4,maxcpus=5 -bios "$ASSETS/eg.bi" \
  -serial "file:$OUT/serial_$TAG.log" \
  -display none $ACCEL_ARGS \
  -monitor "tcp:127.0.0.1:$MPORT,server=on,wait=off" \
  -qmp "tcp:127.0.0.1:$QPORT,server=on,wait=off"
