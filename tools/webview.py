#!/usr/bin/env python3
"""Web window for the Z63 QEMU instance.

  http://127.0.0.1:8080/      live picture + key buttons
  /frame.png                  current frame from scanout-live
  /key?name=menu              send an MCU key through QMP (press + release)

Runs wherever `python3` and Pillow are; by default in WSL, reading the live
file the instance writes and talking to its QMP port.  Override with env:

  LIVE=/mnt/h/z63port/live_U1.bin
  DUMP=/mnt/h/z63port/frame_U1.ppm
  QMP_PORT=4545
  WEB_PORT=8080
"""
import io
import json
import os
import socket
import struct
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

TAG = os.environ.get("TAG", "U1")
LIVE = os.environ.get("LIVE", "/mnt/h/z63port/live_%s.bin" % TAG)
DUMP = os.environ.get("DUMP", "/mnt/h/z63port/frame_%s.ppm" % TAG)
QMP = ("127.0.0.1", int(os.environ.get("QMP_PORT", 4545)))
PORT = int(os.environ.get("WEB_PORT", 8080))


def frame_image():
    try:
        with open(LIVE, "rb") as f:
            h = f.read(4096)
            if h[:8] == b"Z63LIVE1":
                seq, = struct.unpack_from("<Q", h, 16)
                w, hh = struct.unpack_from("<II", h, 24)
                note = h[48:48 + 200].split(b"\0")[0].decode("ascii", "replace")
                if w and hh and w <= 2048 and hh <= 2048 and not (seq & 1):
                    pix = f.read(w * hh * 4)
                    if len(pix) == w * hh * 4:
                        return (Image.frombytes("RGB", (w, hh), pix, "raw",
                                                "BGRX"), note)
    except OSError:
        pass
    try:
        return Image.open(DUMP).convert("RGB"), ""
    except OSError:
        return Image.new("RGB", (1024, 682), (0, 0, 0)), "no frame"


def qmp_key(name, hold=0.18):
    """Press and release one key.

    The hold matters: the MCU polls its button expanders every ~12 ms, so a
    press that ends the same instant it starts can fall entirely between two
    polls and never be seen.  0.18 s is several polls.
    """
    import time
    s = socket.create_connection(QMP, timeout=5)
    s.settimeout(30)
    f = s.makefile("rwb")

    def rd():
        while True:
            line = f.readline()
            if not line:
                return None
            o = json.loads(line)
            if "event" in o:
                continue
            return o

    rd()                                    # the QMP greeting

    def set_key(v):
        f.write(json.dumps({"execute": "qom-set",
                            "arguments": {"path": "/machine",
                                          "property": "mcu-keys",
                                          "value": v}}).encode() + b"\n")
        f.flush()
        return rd()

    f.write(json.dumps({"execute": "qmp_capabilities"}).encode() + b"\n")
    f.flush()
    rd()
    set_key(name)
    time.sleep(hold)
    set_key("")
    s.close()


PAGE = b"""<!doctype html><meta charset=utf-8>
<title>Z 6III QEMU</title>
<style>
body{background:#111;color:#ddd;font:14px system-ui;margin:0;padding:8px}
#w{position:relative;max-width:1024px}
img{width:100%;background:#000;image-rendering:pixelated}
#k{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
button{background:#222;color:#ddd;border:1px solid #444;padding:8px 12px;border-radius:6px}
button:active{background:#444}
#note{color:#f66;font:12px monospace;margin-top:4px}
</style>
<div id=w><img id=f src="/frame.png"></div>
<div id=k></div>
<div id=note></div>
<script>
const keys=["menu","ok","up","down","left","right","play","disp","fn","delete","half","full"];
const k=document.getElementById('k');
for(const n of keys){const b=document.createElement('button');b.textContent=n;
 b.onclick=()=>fetch('/key?name='+n);k.appendChild(b);}
function tick(){const i=document.getElementById('f');
 const im=new Image();im.onload=()=>{i.src=im.src};im.src='/frame.png?'+Date.now();}
setInterval(tick,400);
</script>
"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/frame.png"):
            img, note = frame_image()
            buf = io.BytesIO()
            img.save(buf, "PNG")
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("X-Note", note.encode("ascii", "replace").decode() or "-")
            self.send_header("Content-Length", str(len(buf.getvalue())))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(buf.getvalue())
            return
        if self.path.startswith("/key"):
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            name = (q.get("name") or [""])[0]
            try:
                qmp_key(name)
                body = b"ok"
            except Exception as exc:  # noqa: BLE001
                body = str(exc).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), H)
    print("http://127.0.0.1:%d/  live=%s qmp=%s:%d"
          % (PORT, LIVE, QMP[0], QMP[1]))
    srv.serve_forever()
