# Building and running `nikon-z63`

Everything here is host-side emulation. **The repository does not contain any
Nikon firmware or ROM dump** — you extract those from your own camera or update
package. This document is the complete path from a fresh machine to a camera
GUI on your screen.

---

## 1. Build

Tested on Ubuntu 24.04 (x86_64), including WSL2.

```sh
# packages
sudo apt install -y build-essential ninja-build meson pkg-config python3 \
    libglib2.0-dev libpixman-1-dev libfdt-dev zlib1g-dev libx264-dev libx265-dev

# QEMU 10.2.4
curl -LO https://download.qemu.org/qemu-10.2.4.tar.xz
tar xf qemu-10.2.4.tar.xz
cd qemu-10.2.4

# the patches
git init -q && git add -A && git -c user.email=a@b -c user.name=a commit -qm base
git am /path/to/z63-qemu/patches/*.patch      # 59 patches

./configure --target-list=aarch64-softmmu --enable-plugins --disable-docs --disable-werror
ninja -C build qemu-system-aarch64

# the tracing plugins (z63log / z63watch / z63ftrace); optional but they are
# how the machine is debugged
sh z63-tools/plugins/build.sh
```

About two minutes on 16 cores. Products: `build/qemu-system-aarch64` and
`z63-tools/plugins/libz63*.so`.

`--enable-plugins` is needed for the `-plugin` instruments; the machine itself
works without it. `--disable-werror` matters: the patches add code that newer
compilers warn about.

## 2. Prepare the camera inputs

Put these in one directory (`ASSETS` below). None of them are in this
repository.

| file | `-machine` property | what it is | where it comes from |
|---|---|---|---|
| `eg.bi` | `-bios` | the EXPEED 7 module image (≈88 MB) | decrypted from a Nikon update package; the in-tree `z63-tools/` has the modules' hash check the machine enforces |
| `li.bi` | `li-image=` | the second module (≈27 MB), alternative boot path | same package |
| `loader.bin` | `loader=` | the loader band, `0x40000000–0x40160000` (1.4 MB) | the first 0x161000 bytes of a NOR dump of the body |
| `snor_user.bin` | `snor-user=` | SNOR_USER, the per-unit settings body (`0x2680000` bytes) | the `0x45980000–0x48000000` slice of the same NOR dump; `z63-tools/snor_user_extract.py` |
| `ex.bi` | `mcu-image=` | the body MCU's Cortex-M4 firmware (512 KB) | read out of the MCU's flash, or the same update package |
| `nand.img` | `nand=` | the "ANAND" store (132 MB used of 1 GB) | provisioned once by the camera itself; `z63-tools/nand_provision.py` |
| `bars.raw` | `z9-capture-raw=` | a raw sensor frame to stream as live view (640×480 RGGB) | `z63-tools/make_raw.py`, or any raw file of that shape |
| `card.raw` | `-drive` | a CFexpress card image (2 GB, blank is fine) | `truncate -s 2G card.raw` |

The machine checks the module hashes of `eg.bi`/`li.bi` and refuses a mismatch;
`docs/plan.md` and `docs/serial-nor-resources.md` inside the patched tree say
exactly what each input is and how the board uses it.

## 3. Run

`tools/run_z63.sh` is the generic launcher; it checks the inputs and prints the
machine line it used:

```sh
mkdir -p $HOME/z63card
tools/run_z63.sh --assets /path/to/ASSETS --card $HOME/z63card/card.raw --tag A
```

or by hand:

```sh
A=/path/to/ASSETS
qemu-system-aarch64 -name z63 \
  -machine nikon-z63,power-off=continue,lens=on,\
loader=$A/loader.bin,nand=$A/nand.img,snor-user=$A/snor_user.bin,\
mcu-image=$A/ex.bi,z9-capture=on,z9-capture-raw=$A/bars.raw,\
gfx-skip-unmodelled=on,sio-sink=5:9:8:7,cfexpress=on,\
scanout-dump=$A/frame.ppm,scanout-live=$A/live.bin \
  -drive if=none,id=cf,file=$A/card.raw,format=raw \
  -device nvme,drive=cf,serial=Z63CF,bus=dw-pcie,addr=0 \
  -cpu cortex-a53 -smp 4,maxcpus=5 -bios $A/eg.bi \
  -serial file:$A/serial.log -display none \
  -monitor tcp:127.0.0.1:4544,server=on,wait=off \
  -qmp tcp:127.0.0.1:4545,server=on,wait=off \
  -accel tcg,thread=single
```

Four options are not optional in practice:

* `lens=on` — without it the body reports a lens error and powers itself off.
* `sio-sink=5:9:8:7` — instance 5 has TX words and no peer, and the UI waits.
* `-accel tcg,thread=single` — see §6; with the default MTTCG the body MCU's
  button scan usually never starts.
* `-display none` — the screen is the `scanout-live` file (§4). There is no
  window: this build has no GTK/SDL backend, and a window would not help
  because the camera's buttons are driven through the MCU model, not QEMU's
  keyboard.

## 4. See the picture

`scanout-live` is a memory-mapped file, one frame per change:

```
0      magic "Z63LIVE1"
16     u64 sequence (odd while a frame is being written)
24     u32 width, u32 height
4096   width × height × u32 0x00RRGGBB
```

```sh
python3 tools/live2png.py live.bin out.png     # one frame
TAG=A python3 tools/webview.py                 # http://127.0.0.1:8080/
```

`webview.py` serves the frame and a row of buttons (`menu`, `ok`, the
multi-selector, `play`, `disp`, `half`, `full`, …) that send real key presses.

## 5. Press keys

Keys go through the body MCU's I²C button expanders, as on the camera:

```sh
qmp-shell --qmp 127.0.0.1:4545     # or any QMP client
{"execute":"qmp_capabilities"}
{"execute":"qom-set","arguments":{"path":"/machine","property":"mcu-keys","value":"menu"}}
# hold it, then release
{"execute":"qom-set","arguments":{"path":"/machine","property":"mcu-keys","value":""}}
```

* **Hold the key.** The MCU polls its expanders every ~12 ms; a press that ends
  in the same instant it starts can fall between two polls and be lost.
  0.15–0.2 s is enough.
* The touch panel is separate: `qom-set /machine touch 512:341`, `… touch up`.
* The shutter button's contacts reach the EXPEED directly as well, which is why
  `half`/`full` still work when nothing else does.

## 6. Troubleshooting

| symptom | cause |
|---|---|
| `错误。请关闭照相机，然后重新开启。` at boot | `lens=on` missing, or a key pressed during start-up. `power-off=continue` keeps the machine alive but the application ignores input. |
| picture is up but every key is ignored | MTTCG. The body MCU lost its boot handshake and never started its task loop — it read the button expanders once and never again. Add `-accel tcg,thread=single`. |
| no picture for a minute, then it appears | normal: the display is programmed by the firmware, and the first frame is composed only when it is. |
| black screen after 30 s idle | standby. Any key leaves it before the timer expires; after it nothing wakes the camera (not modelled). |
| `此卡未格式化` / a format dialog | the card image is blank. Format it from the camera's menu, or start from a card the camera has already formatted. |
| `Z63_UNMAPPED write … stopping` | the guest touched something the model does not implement; the board stops on purpose rather than inventing a value. That is a modelling gap, not a crash — the report names the address and the PC. |

## 7. What the two newest patches do

`patches/0058` — the 1548 display controller used to latch its slot registers
only on the firmware's layer request at `+0x2684`, which this image does not
always send; the window then froze on the first frame it composed while the GUI
drew into buffers nothing read. A rewrite stable for one period now counts as a
frame boundary, and each slot reports its addresses, strides and how many alpha
pixels are not transparent once per change.

`patches/0059` — the graphics engine's clear report names the bus and physical
address it wrote, which is how the GUI's clear of the colour plane, its alpha
plane and two 720×480 canvases were told apart.

---

## 中文摘要

1. **构建**：QEMU 10.2.4 解包 → `git am patches/*.patch`（59 个）→
   `./configure --target-list=aarch64-softmmu --enable-plugins --disable-docs --disable-werror`
   → `ninja`；插件另跑 `z63-tools/plugins/build.sh`。
2. **素材**：仓库不含任何固件。需要自己准备 `eg.bi`（EXPEED 模块）、`loader.bin`、
   `snor_user.bin`、`ex.bi`（机身 MCU）、`nand.img`、`bars.raw`（取景用 raw）、`card.raw`（2 GB 空白即可），
   来源和生成工具见 §2 的表。
3. **跑**：`tools/run_z63.sh --assets <素材目录> --card <卡镜像> --tag A`；手工命令行见 §3。
   `lens=on`、`sio-sink=5:9:8:7`、`-accel tcg,thread=single`、`-display none` 四项不要动。
4. **看画面**：`-display none` 是故意的，画面写在 `scanout-live` 文件里；
   `tools/live2png.py` 转 PNG，`tools/webview.py` 做成网页加按键按钮。
5. **按键**：QMP `qom-set /machine mcu-keys menu`，**要按住 0.15–0.2 s** 再松开
   （MCU 每 ~12 ms 轮询一次，瞬时按下会漏）。
6. **常见问题**：§6 的表；最常踩的是"画面有、按键全无"——加 `-accel tcg,thread=single`。
