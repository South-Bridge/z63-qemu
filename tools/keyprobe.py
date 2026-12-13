"""Does a key press reach the MCU's button scan?

  python3 keyprobe.py <tag> [wait-seconds]

Waits for the GUI, then presses MENU and DOWN and looks for the one thing that
proves the press was seen: a new "button expander ... inputs read" line with a
different value.  In a healthy boot the MCU reads both expanders every ~12 ms;
in a broken one it read them once at power-on and never again.

Exit 0 = a press changed the expander inputs, 1 = it did not, 2 = no GUI.
"""
import json
import os
import re
import socket
import struct
import sys
import time

OUT = "/mnt/h/z63port"
PORT = int(os.environ.get("QMP_PORT", 4545))
EXP = re.compile(r"button expander (0x[0-9a-f]+) inputs read: (0x[0-9a-f]+) \(pc=0x[0-9a-f]+, read (\d+)\)")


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
        s.settimeout(120)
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
            w, hh = struct.unpack_from("<II", h, 24)
            return w, hh
    except OSError:
        return None


def reads(tag):
    try:
        with open("%s/qemu_%s.err" % (OUT, tag), encoding="utf-8",
                  errors="replace") as f:
            t = f.read()
    except OSError:
        return [], 0
    return EXP.findall(t), t.count("MCU->EXPEED")


def main():
    tag = sys.argv[1]
    live = "%s/live_%s.bin" % (OUT, tag)
    q = Qmp()
    t0 = time.time()
    wait = float(os.environ.get("GUI_WAIT", "120"))
    while time.time() - t0 < wait:
        st = frame(live)
        if st and st[0]:
            break
        time.sleep(0.2)
    else:
        print("  no GUI")
        return 2
    time.sleep(4)                       # let the app settle
    before, frames0 = reads(tag)
    q.key("menu")
    time.sleep(2.5)
    q.key("down")
    time.sleep(2.5)
    after, frames1 = reads(tag)
    n0 = len(before)
    new = after[n0:]
    print("  GUI %.0fs; expander lines %d -> %d, MCU->EXPEED lines %d -> %d"
          % (time.time() - t0, n0, len(after), frames0, frames1))
    for addr, val, cnt in new[:4]:
        print("    %s = %s (read %s)" % (addr, val, cnt))
    if new:
        return 0
    last = after[-1] if after else ("-", "-", "0")
    print("    last read before the press: %s = %s (read %s)"
          % (last[0], last[1], last[2]))
    return 1


if __name__ == "__main__":
    sys.exit(main())
