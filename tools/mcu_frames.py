"""Compare the MCU <-> EXPEED frame sequences of two boots.

  python3 mcu_frames.py <log-a> <log-b>

Each Z63_MCU_FRAME line carries the direction, the frame's family/route/kind
and its index, so the two boots can be lined up and the first frame that only
one of them has is where the handshakes diverge.
"""
import re
import sys

LINE = re.compile(r"MCU_FRAME: (EXPEED->MCU|MCU->EXPEED) "
                  r"#(\d+) family (\d+) route (\d+) kind (\d+) len (\d+)"
                  r" count (\d+) index (\d+) sum (\w+)")


def seq(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = LINE.search(line)
            if m:
                out.append(m.groups())
    return out


a, b = seq(sys.argv[1]), seq(sys.argv[2])
print("%-14s %d frames" % (sys.argv[1].split("/")[-1], len(a)))
print("%-14s %d frames" % (sys.argv[2].split("/")[-1], len(b)))
n = max(len(a), len(b))
for i in range(n):
    x = a[i] if i < len(a) else None
    y = b[i] if i < len(b) else None
    mark = "" if x == y else "   <<<"
    fmt = lambda t: ("%s #%s fam%s rt%s k%s len%s cnt%s idx%s %s" % t) if t else "-"
    print("%3d  %-52s | %-52s%s" % (i, fmt(x), fmt(y), mark))
