"""Wait for a live frame, then report the time it took.

  python3 waitgui.py <live-file> [seconds]

Prints the header each time it changes shape, and exits 0 once a sized frame
appears (or 1 on timeout).
"""
import os
import struct
import sys
import time

path = sys.argv[1]
limit = float(sys.argv[2]) if len(sys.argv) > 2 else 240
t0 = time.time()
last = None
while time.time() - t0 < limit:
    try:
        with open(path, "rb") as f:
            h = f.read(4096)
    except OSError:
        time.sleep(0.5)
        continue
    if len(h) >= 4096 and h[:8] == b"Z63LIVE1":
        seq, = struct.unpack_from("<Q", h, 16)
        w, hh = struct.unpack_from("<II", h, 24)
        note = h[48:248].split(b"\0")[0].decode("ascii", "replace")
        cur = (w, hh, note)
        if cur != last:
            print("%6.1fs seq=%d %dx%d %r" % (time.time() - t0, seq, w, hh, note))
            last = cur
        if w and hh:
            print("GUI after %.0fs" % (time.time() - t0))
            sys.exit(0)
    time.sleep(0.5)
print("no GUI in %.0fs" % limit)
sys.exit(1)
