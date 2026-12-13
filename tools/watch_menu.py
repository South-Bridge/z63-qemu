"""Watch one running instance for a menu-sized plane.

  python3 watch_menu.py <tag> [seconds]

A camera menu covers most of the 1024x682 plane, so the slot report's
transparency percentage jumps from the HUD's ~10% to well over half.  That
number is the detector: this presses a key every few seconds and stops as
soon as the percentage passes THRESHOLD, saving the frame.
"""
import json
import os
import re
import socket
import struct
import sys
import time

from PIL import Image

OUT = "/mnt/h/z63port"
PORT = int(os.environ.get("QMP_PORT", 4545))
THRESHOLD = int(os.environ.get("MENU_PCT", 25))
PCT = re.compile(r"slot (\d+): .*\(%(\d+)\)")


class Qmp:
    def __init__(self):
        for _ in range(90):
            try:
                s = socket.create_connection(("127.0.0.1", PORT), timeout=10)
                break
            except OSError:
                time.sleep(1)
        else:
            raise SystemExit("no qmp")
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

    def key(self, name, hold=0.15):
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
                return seq, 0, 0, None
            f.seek(4096)
            return seq, w, hh, f.read(w * hh * 4)
    except OSError:
        return None


def logtext(tag):
    try:
        with open("%s/qemu_%s.err" % (OUT, tag), encoding="utf-8",
                  errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def save(tag, name, live):
    st = frame(live)
    if not st or not st[1]:
        return "-"
    p = "%s/live_%s_%s.png" % (OUT, tag, name)
    Image.frombytes("RGB", (st[1], st[2]), st[3], "raw", "BGRX").save(p)
    return p


def main():
    tag = sys.argv[1]
    limit = float(sys.argv[2]) if len(sys.argv) > 2 else 240
    live = "%s/live_%s.bin" % (OUT, tag)
    q = Qmp()
    t0 = time.time()
    while time.time() - t0 < 120:
        st = frame(live)
        if st and st[1]:
            break
        time.sleep(0.3)
    else:
        print("  no GUI")
        return 1
    print("  GUI %.0fs; live view %s"
          % (time.time() - t0,
             "yes" if "direct input (live view)" in logtext(tag) else "not yet"))
    keys = ["menu", "down", "down", "right", "up", "menu"]
    i = 0
    best = 0
    while time.time() - t0 < limit:
        txt = logtext(tag)
        pcts = [int(m.group(2)) for m in PCT.finditer(txt)]
        if pcts:
            best = max(best, max(pcts))
        if best >= THRESHOLD:
            p = save(tag, "MENU", live)
            print("  plane %d%% at %.0fs -> %s" % (best, time.time() - t0, p))
            return 0
        q.key(keys[i % len(keys)])
        i += 1
        time.sleep(3.0)
    p = save(tag, "NOMENU", live)
    print("  best plane %d%% in %.0fs -> %s" % (best, time.time() - t0, p))
    return 2


if __name__ == "__main__":
    sys.exit(main())
