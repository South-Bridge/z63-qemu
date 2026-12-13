"""Walk the menu on a running instance and save a PNG per step.

  python3 walk.py <tag> <key,key,key,...> [--live NAME] [--prefix P]

<tag> is only used to name the PNGs; the live file is <live file> (default
/mnt/h/z63x).
Each key is followed by a settle, then a snapshot.
"""
import json
import os
import socket
import struct
import sys
import time

from PIL import Image

OUT = "/mnt/h/z63port"
PORT = int(os.environ.get("QMP_PORT", 4545))


def live_path(tag):
    env = os.environ.get("LIVE")
    if env:
        return env
    p = "/tmp/z63run/%s/live.bin" % tag
    if os.path.exists(p):
        return p
    return "%s/live_%s.bin" % (OUT, tag)


class Qmp:
    def __init__(self):
        for _ in range(120):
            try:
                s = socket.create_connection(("127.0.0.1", PORT), timeout=10)
                break
            except OSError:
                time.sleep(1)
        else:
            raise SystemExit("no qmp on %d" % PORT)
        s.settimeout(180)
        self.f = s.makefile("rwb")
        self.rd()
        self.cmd("qmp_capabilities")

    def rd(self):
        while True:
            line = self.f.readline()
            if not line:
                raise SystemExit("qmp closed")
            o = json.loads(line)
            if "event" in o:
                continue
            return o

    def cmd(self, name, **args):
        self.f.write(json.dumps({"execute": name, "arguments": args}).encode() + b"\n")
        self.f.flush()
        return self.rd()

    def key(self, name, hold=0.2):
        self.cmd("qom-set", path="/machine", property="mcu-keys", value=name)
        time.sleep(hold)
        self.cmd("qom-set", path="/machine", property="mcu-keys", value="")


def frame(path):
    try:
        with open(path, "rb") as f:
            h = f.read(4096)
            if h[:8] != b"Z63LIVE1":
                return None
            seq, = struct.unpack_from("<Q", h, 16)
            w, hh = struct.unpack_from("<II", h, 24)
            if seq & 1 or not w or not hh:
                return seq, 0, 0, "", None
            f.seek(4096)
            pix = f.read(w * hh * 4)
        return seq, w, hh, "", pix
    except OSError:
        return None


def settle(path, quiet=1.5, timeout=120):
    t0 = time.time()
    last, lastt = None, t0
    while time.time() - t0 < timeout:
        st = frame(path)
        if st and st[1]:
            if st[0] != last:
                last, lastt = st[0], time.time()
            elif time.time() - lastt > quiet:
                return True
        time.sleep(0.2)
    return False


def snap(path, tag, name):
    st = frame(path)
    if not st or not st[1]:
        print("  %s: no frame" % name)
        return
    p = "%s/live_%s_%s.png" % (OUT, tag, name)
    Image.frombytes("RGB", (st[1], st[2]), st[4], "raw", "BGRX").save(p)
    print("  %s: seq=%d %dx%d -> %s" % (name, st[0], st[1], st[2], p))


def main():
    tag = sys.argv[1]
    keys = [k for k in (sys.argv[2].split(",") if len(sys.argv) > 2 else []) if k]
    prefix = time.strftime("%H%M%S")
    path = live_path(tag)
    q = Qmp()
    settle(path)
    snap(path, tag, "%s_00start" % prefix)
    for i, k in enumerate(keys, 1):
        q.key(k)
        settle(path)
        snap(path, tag, "%s_%02d%s" % (prefix, i, k))


if __name__ == "__main__":
    main()
