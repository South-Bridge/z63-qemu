"""One acceptance check: does MENU open the settings menu on this boot?

  python3 accept.py <tag> [settle-seconds]

Waits for the GUI, lets live view settle, presses MENU once, and scores the
frame.  A camera menu has a yellow selection bar and no warning disc; the
fatal "turn the camera off" dialog is the opposite, a salmon disc and no
yellow.  Prints both numbers and saves the frame.

exit 0 menu, 2 the fatal dialog, 1 neither, 3 no GUI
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


class Qmp:
    def __init__(self):
        for _ in range(120):
            try:
                s = socket.create_connection(("127.0.0.1", PORT), timeout=10)
                break
            except OSError:
                time.sleep(1)
        else:
            raise SystemExit("no qmp")
        s.settimeout(240)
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


def score(st):
    img = Image.frombytes("RGB", (st[1], st[2]), st[3], "raw", "BGRX")
    small = img.resize((img.size[0] // 4, img.size[1] // 4))
    px = list(small.getdata())
    n = len(px)
    yellow = 100.0 * sum(1 for r, g, b in px if r > 200 and g > 170 and b < 90) / n
    salmon = 100.0 * sum(1 for r, g, b in px if r > 200 and 90 < g < 160 and 90 < b < 160) / n
    dark = 100.0 * sum(1 for r, g, b in px if r < 90 and g < 90 and b < 90) / n
    return img, yellow, salmon, dark


def plane_percent(tag):
    """The last menu-sized slot plane in the log, from the scanout's report."""
    import re
    best = 0
    try:
        with open("%s/qemu_%s.err" % (OUT, tag), encoding="utf-8",
                  errors="replace") as f:
            for line in f:
                if "slot 0:" not in line:
                    continue
                m = re.search(r"\(%(\d+)\)", line)
                if m:
                    best = max(best, int(m.group(1)))
    except OSError:
        pass
    return best


def main():
    tag = sys.argv[1]
    settle = float(sys.argv[2]) if len(sys.argv) > 2 else 12.0
    live = "%s/live_%s.bin" % (OUT, tag)
    q = Qmp()
    t0 = time.time()
    while time.time() - t0 < 240:
        st = frame(live)
        if st and st[1]:
            break
        time.sleep(0.3)
    else:
        print("  no GUI")
        return 3
    print("  GUI %.0fs; settling %.0fs" % (time.time() - t0, settle))
    time.sleep(settle)
    q.key("menu")
    time.sleep(3.0)
    st = frame(live)
    if not st or not st[1]:
        print("  no frame after MENU")
        return 3
    img, y, s, d = score(st)
    p = "%s/live_%s_ACCEPT.png" % (OUT, tag)
    img.save(p)
    plane = plane_percent(tag)
    print("  plane %d%%  yellow %.2f%%  salmon %.2f%%  dark %.1f%%  -> %s"
          % (plane, y, s, d, p))
    if s > 0.2:
        print("  the fatal dialog is up")
        return 2
    if plane >= 25:
        print("  a full-screen UI is up (menu)")
        return 0
    print("  only the live-view HUD; MENU was ignored")
    return 1


if __name__ == "__main__":
    sys.exit(main())
