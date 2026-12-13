#!/bin/bash
# Boot until the camera answers a key, judged the way the user sees it: the
# live frame changes after MENU.  Nothing is read out of the log.
#
#   serve3.sh <tag> [tries] [1|0]
#
# The third argument picks the accelerator: 1 = single-threaded TCG (keys
# reliable, boot slow when the host is busy), 0 = the default multi-threaded
# TCG (boot fast, keys often dead).  It retries either way.
TAG=${1:?tag}
TRIES=${2:-8}
SINGLE=${3:-0}
if [ "$SINGLE" = 1 ]; then
  export QEXTRA="-accel tcg,thread=single"
else
  export QEXTRA=""
fi
D=/mnt/h/z63port
ST=$D/serve.status
for attempt in $(seq 1 "$TRIES"); do
  echo "BOOTING $TAG attempt $attempt ($([ "$SINGLE" = 1 ] && echo single-thread || echo MTTCG))" >"$ST"
  bash "$D/kill_mine.sh" >/dev/null 2>&1
  sleep 1
  bash "$D/blankcard.sh" "$TAG" >/dev/null 2>&1
  setsid /tmp/qemu-src/build/z63qemu -name "z63-$TAG" \
    -machine "nikon-z63,power-off=continue,lens=on,loader=$D/loader.bin,nand=$D/nand0200.img,snor-user=$D/snor.bin,mcu-image=$D/ex.bi,z9-capture=on,z9-capture-raw=$D/bars.raw,gfx-skip-unmodelled=on,sio-sink=5:9:8:7,cfexpress=on,scanout-dump=$D/frame_$TAG.ppm,scanout-live=$D/live_$TAG.bin" \
    -drive "if=none,id=cf,file=$D/cf_$TAG.raw,format=raw" \
    -device "nvme,drive=cf,serial=Z63CF$TAG,bus=dw-pcie,addr=0" \
    -cpu cortex-a53 -smp 4,maxcpus=5 -bios "$D/eg.bi" \
    -serial "file:$D/serial_$TAG.log" \
    -display none $QEXTRA \
    -monitor tcp:127.0.0.1:4544,server=on,wait=off \
    -qmp tcp:127.0.0.1:4545,server=on,wait=off \
    </dev/null >/dev/null 2>"$D/qemu_$TAG.err" &
  pid=$!
  echo $pid >"$D/pid_$TAG"

  w=0
  for _ in $(seq 1 300); do
    w=$(od -An -tu4 -j24 -N4 "$D/live_$TAG.bin" 2>/dev/null | tr -d ' ')
    [ "${w:-0}" -gt 0 ] && break
    sleep 0.5
    kill -0 "$pid" 2>/dev/null || break
  done
  if [ "${w:-0}" -eq 0 ]; then
    echo "  attempt $attempt: no frame" >>"$ST"
    kill "$pid" 2>/dev/null
    continue
  fi
  sleep 4
  cp -f "$D/live_$TAG.bin" /tmp/snap_$TAG.bin 2>/dev/null
  python3 "$D/qmp_hz.py" >/dev/null 2>&1
  sleep 3
  if cmp -s "$D/live_$TAG.bin" /tmp/snap_$TAG.bin; then
    echo "  attempt $attempt: frame up but MENU ignored" >>"$ST"
    kill "$pid" 2>/dev/null
    continue
  fi
  echo "READY pid=$pid attempt=$attempt" >>"$ST"
  while :; do sleep 3600; done
done
echo "BAD none of $TRIES boots answered a key" >>"$ST"
exit 1
