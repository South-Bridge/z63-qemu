"""live_*.bin (Z63LIVE1) -> PNG, for any number of files."""
import struct
import sys

from PIL import Image

for src in sys.argv[1:]:
    with open(src, "rb") as f:
        hdr = f.read(4096)
        magic = hdr[:8]
        seq, = struct.unpack_from("<Q", hdr, 16)
        w, h = struct.unpack_from("<II", hdr, 24)
        frames, = struct.unpack_from("<Q", hdr, 32)
        note = hdr[48:248].split(b"\0")[0].decode("ascii", "replace")
        if magic != b"Z63LIVE1":
            print(src, "bad magic")
            continue
        if seq & 1:
            print(src, "write in progress")
            continue
        if not w or not h or w > 2048 or h > 2048:
            print(src, "no frame %dx%d note=%r" % (w, h, note))
            continue
        f.seek(4096)
        pix = f.read(w * h * 4)
    out = src.rsplit(".", 1)[0] + ".png"
    Image.frombytes("RGB", (w, h), pix, "raw", "BGRX").save(out)
    print("%s seq=%d frames=%d %dx%d note=%r -> %s" % (src, seq, frames, w, h, note, out))
