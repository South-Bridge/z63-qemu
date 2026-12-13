#!/bin/bash
# Rewrite the tail of /mnt/h/z63port/patches from the tree's last N commits.
#   reemit.sh <count> <first-number>
# Use it whenever the newest patches need regenerating (mkpatch.sh always
# starts at 58, which overwrites the previous one).
set -e
N=${1:?count}
FIRST=${2:?first number}
cd /tmp/qemu-src
for i in $(seq 0 $((N - 1))); do
  rm -f /mnt/h/z63port/patches/$(printf '%04d' $((FIRST + i)))-*.patch
done
git format-patch -"$N" --no-signature --start-number "$FIRST" -o /mnt/h/z63port/patches
ls -l /mnt/h/z63port/patches/ | tail -n "$N"
