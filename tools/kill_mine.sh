#!/bin/bash
# Kill this session's instances (anything holding 4544/4545) and wait until
# the ports are free.  SIGTERM first, then SIGKILL: a QEMU blocked in a
# syscall ignores the first one, and a survivor here makes every later boot
# fail to bind -- which looks exactly like "no frame".
for round in 1 2 3; do
  pids=""
  for p in $(ps -eo pid,comm | awk '$2 ~ /^(qemu-system-aar|z63qemu)/ {print $1}'); do
    cl=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null)
    case "$cl" in
      *127.0.0.1:4544*|*127.0.0.1:4545*) pids="$pids $p" ;;
    esac
  done
  [ -z "$pids" ] && break
  kill $pids 2>/dev/null
  sleep 1
  for p in $pids; do kill -9 "$p" 2>/dev/null; done
  sleep 1
done
for _ in $(seq 1 20); do
  ss -ltn 2>/dev/null | grep -qE ':4544|:4545' || exit 0
  sleep 0.5
done
echo "ports still busy" >&2
exit 1
