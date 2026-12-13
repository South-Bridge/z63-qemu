#!/bin/bash
# Restart until a menu-sized plane shows up, then keep that instance up.
#   hunt.sh <tag> [tries] [seconds-per-try]
TAG=${1:?tag}
TRIES=${2:-6}
SECS=${3:-150}
D=/mnt/h/z63port
for i in $(seq 1 "$TRIES"); do
  echo "== attempt $i"
  bash "$D/kill_tag.sh" "$TAG" >/dev/null 2>&1
  bash "$D/run_p.sh" "$TAG" bg
  python3 "$D/watch_menu.py" "$TAG" "$SECS"
  rc=$?
  if [ "$rc" = 0 ]; then
    echo "== menu found on attempt $i; $TAG left running (pid $(cat "$D/pid_$TAG" 2>/dev/null))"
    exit 0
  fi
done
echo "== no menu in $TRIES attempts"
bash "$D/kill_tag.sh" "$TAG" >/dev/null 2>&1
exit 1
