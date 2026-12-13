#!/bin/bash
# Smoke-test tools/run_z63.sh against this machine's real assets: start it,
# wait for a composed frame, press MENU, and report both.
#
#   smoke_runz63.sh <assets-dir> <card-file> [tag]
set -u
ASSETS=${1:?assets}
CARD=${2:?card}
TAG=${3:-SM}
HERE=$(dirname "$0")
rm -f "$(dirname "$CARD")/live_$TAG.bin"
bash "$HERE/run_z63.sh" --assets "$ASSETS" --card "$CARD" --tag "$TAG" \
  >/tmp/runz63.out 2>&1 &
pid=$!
w=0
for _ in $(seq 1 120); do
  w=$(od -An -tu4 -j24 -N4 "$(dirname "$CARD")/live_$TAG.bin" 2>/dev/null | tr -d ' ')
  [ "${w:-0}" -gt 0 ] && break
  sleep 0.5
done
echo "frame width=$w pid=$pid"
if [ "${w:-0}" -eq 0 ]; then
  tail -3 /tmp/runz63.out
  kill "$pid" 2>/dev/null
  exit 2
fi
sleep 3
cp -f "$(dirname "$CARD")/live_$TAG.bin" /tmp/z63snap.bin
python3 "$HERE/qmp_hz.py" >/dev/null 2>&1
sleep 2
if cmp -s "$(dirname "$CARD")/live_$TAG.bin" /tmp/z63snap.bin; then
  echo "frame up, MENU ignored (this boot's MCU task loop did not start)"
  kill "$pid" 2>/dev/null
  exit 1
fi
echo "frame up and MENU answered"
kill "$pid" 2>/dev/null
exit 0
