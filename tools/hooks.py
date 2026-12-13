"""Count the hooked MCU function entries in a z63log file.

  python3 hooks.py <log> [address ...]

Lines look like
  43 1864336 cpu4 call pc=0x8034d18 r0=0x… r1=0x… r2=0x… r3=0x… from=0x8034c45
so this also shows the call sites and the spacing in virtual time, which is
how a periodic task differs from a one-shot call.
"""
import collections
import re
import sys

CALL = re.compile(r"^(\d+) (\d+) cpu(\d+) call pc=0x([0-9a-f]+) .* from=0x([0-9a-f]+)")

path = sys.argv[1]
want = [a.lower().lstrip("0x") for a in sys.argv[2:]]
seen = collections.Counter()
sites = collections.Counter()
times = collections.defaultdict(list)
with open(path, encoding="utf-8", errors="replace") as f:
    for line in f:
        m = CALL.match(line)
        if not m:
            continue
        _, t, _, pc, frm = m.groups()
        if want and pc.lstrip("0") not in [w.lstrip("0") for w in want]:
            continue
        seen[pc] += 1
        sites[(pc, frm)] += 1
        times[pc].append(int(t))
print("-- entries")
for pc, c in seen.most_common():
    ts = times[pc]
    print("  %s  %d  first=%d last=%d span=%d"
          % (pc, c, ts[0], ts[-1], ts[-1] - ts[0]))
print("-- call sites")
for (pc, frm), c in sites.most_common(12):
    print("  %s <- %s  x%d" % (pc, frm, c))
