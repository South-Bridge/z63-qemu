#!/bin/bash
# Make the card image blank again: remove it and extend a fresh one.
#   blankcard.sh <tag>
TAG=${1:?tag}
IMG=/mnt/h/z63port/cf_$TAG.raw
rm -f "$IMG"
time truncate -s 2G "$IMG"
ls -l "$IMG"
