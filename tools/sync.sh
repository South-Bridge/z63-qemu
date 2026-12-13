#!/bin/bash
# Copy the working copies under /mnt/h/z63port/src into the build tree,
# then rebuild qemu-system-aarch64 incrementally.
#
#   sync.sh          copy only
#   sync.sh build    copy and run ninja
set -e
SRC=/mnt/h/z63port/src
TREE=/tmp/qemu-src
for f in "$SRC"/*; do
  b=$(basename "$f")
  case "$b" in
    *.h|*.c) : ;;
    *) continue ;;
  esac
  if [ -f "$TREE/hw/arm/$b" ]; then
    cp "$f" "$TREE/hw/arm/$b"
    echo "hw/arm/$b"
  elif [ -f "$TREE/$b" ]; then
    cp "$f" "$TREE/$b"
    echo "$b"
  else
    echo "SKIP $b (not in the tree)"
  fi
done
if [ "${1:-}" = build ]; then
  ninja -C "$TREE/build" qemu-system-aarch64
fi
