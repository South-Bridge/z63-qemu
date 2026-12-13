"""Press MENU once on the instance on 4545, with a hold the MCU can see."""
import json
import os
import socket
import time

PORT = int(os.environ.get("QMP_PORT", 4545))
s = socket.create_connection(("127.0.0.1", PORT), timeout=5)
s.settimeout(20)
f = s.makefile("rwb")
f.readline()


def cmd(m):
    f.write(json.dumps(m).encode() + b"\n")
    f.flush()
    while True:
        line = f.readline()
        if not line:
            raise SystemExit(1)
        o = json.loads(line)
        if "event" not in o:
            return o


cmd({"execute": "qmp_capabilities"})
cmd({"execute": "qom-set",
     "arguments": {"path": "/machine", "property": "mcu-keys", "value": "menu"}})
time.sleep(0.25)
cmd({"execute": "qom-set",
     "arguments": {"path": "/machine", "property": "mcu-keys", "value": ""}})
s.close()
