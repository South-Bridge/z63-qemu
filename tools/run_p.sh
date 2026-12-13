#!/bin/bash
# The proven recipe, with a blank CFexpress image by default.
#   run_p.sh <tag>                        -> foreground (use as a background job)
#   run_p.sh <tag> bg                     -> detached with setsid
#   run_p.sh <tag> bg blank ",mcu-rtc=..."-> extra -machine args, note the comma
#   run_p.sh <tag> bg old                 -> reuse cf_<tag>.raw, make it a copy of cf_P.raw
TAG=${1:-P}
MODE=${2:-fg}
CARD=${3:-blank}
MEXTRA=${4:-}
D=/mnt/h/z63port
# A copy under another name: the machine's other session kills everything
# whose process name is qemu-system-*, and this one must survive that.
QEMU=${QEMU_BIN:-/tmp/qemu-src/build/z63qemu}
[ -x "$QEMU" ] || QEMU=/tmp/qemu-src/build/qemu-system-aarch64

if [ ! -f "$D/cf_$TAG.raw" ]; then
  if [ "$CARD" = old ]; then
    cp --sparse=always "$D/cf_P.raw" "$D/cf_$TAG.raw"
  else
    truncate -s 2G "$D/cf_$TAG.raw"     # blank, instant
  fi
fi
cd "$D" || exit 1
rm -f "live_$TAG.bin" "frame_$TAG.ppm"

ARGS=(-name "z63-$TAG"
  -machine "nikon-z63,power-off=continue,lens=on,loader=$D/loader.bin,nand=$D/nand0200.img,snor-user=$D/snor.bin,mcu-image=$D/ex.bi,z9-capture=on,z9-capture-raw=$D/bars.raw,gfx-skip-unmodelled=on,sio-sink=5:9:8:7,cfexpress=on,scanout-dump=$D/frame_$TAG.ppm,scanout-live=$D/live_$TAG.bin$MEXTRA"
  -drive "if=none,id=cf,file=$D/cf_$TAG.raw,format=raw"
  -device "nvme,drive=cf,serial=Z63CF$TAG,bus=dw-pcie,addr=0"
  -cpu cortex-a53 -smp 4,maxcpus=5 -bios "$D/eg.bi"
  -serial "file:$D/serial_$TAG.log"
  -display none
  -monitor tcp:127.0.0.1:4544,server=on,wait=off
  -qmp tcp:127.0.0.1:4545,server=on,wait=off)
# QEXTRA holds extra QEMU arguments (not -machine ones), split on spaces.
# The default is single-threaded TCG: with the default multi-threaded TCG the
# body MCU's boot handshake loses its race against the four A53 vCPUs on most
# boots and the button scan never starts (see QEMU交接文档.md §6.4).
QEXTRA=${QEXTRA-"-accel tcg,thread=single"}
if [ -n "${QEXTRA:-}" ]; then
  # shellcheck disable=SC2206
  ARGS+=($QEXTRA)
fi

if [ "$MODE" = bg ]; then
  setsid "$QEMU" "${ARGS[@]}" </dev/null >/dev/null 2>"$D/qemu_$TAG.err" &
  echo $! >"$D/pid_$TAG"
  exit 0
fi
exec "$QEMU" "${ARGS[@]}" 2>"$D/qemu_$TAG.err"
