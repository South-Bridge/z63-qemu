#!/bin/bash
# Commit the working tree's change on top of the 57 applied patches and write
# it out as the next patch in /mnt/h/z63port/patches, so rebuild_plugins.sh
# reproduces this build from scratch.
set -e
cd /tmp/qemu-src
git -c user.email=a@b -c user.name=a commit -aqm "Z 6III: the scanout follows a slot rewrite, and says what a slot holds

The 1548 window froze on the first frame it composed in two runs: the
firmware rewrote the slot registers (+0x2400..+0x26ff) and never sent the
layer request at +0x2684 the latch waited for, so every later draw landed
in a buffer nothing read. It looked like the GUI had stopped drawing --
the graphics engine's own log said otherwise.

A rewrite that has been stable for one period is now taken as a frame
boundary too, and reported the first time it happens. That the real
controller latches without the request is not established; the note at
z63_scanout_latch() says so.

Second, a black screen could not distinguish the wrong buffer from a right
buffer whose alpha plane is zero. The slot now reports, once per change,
its two addresses, both strides, and how many pixels of the alpha plane
are not transparent. That reported 0 of 698368 for the frozen buffer and
75907 of 698368 for the one the GUI was drawing into -- the answer, on the
first frame, that this run had been guessing at."
git format-patch -1 --no-signature --start-number 58 -o /mnt/h/z63port/patches
ls -l /mnt/h/z63port/patches/0058*
