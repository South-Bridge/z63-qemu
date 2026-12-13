# Nikon Z 6III (`nikon-z63`) on QEMU

A patch series that adds a **`nikon-z63`** machine to QEMU 10.2.4: the EXPEED 7
image boots to the camera's GUI, live view runs, the settings menus draw, the
body MCU's buttons reach the application, and stills are written to a CFexpress
card.

This repository contains **patches and host-side tools only**. It contains no
Nikon firmware, no ROM dump, and no camera image of any kind — you supply those
yourself.

![the settings menu](docs/images/menu_setup.png)

---

## What it is

* **Base**: QEMU 10.2.4 (`git am` applies cleanly on the release tarball).
* **Patches**: `patches/0001..0059`. They build the machine, the display
  controller's scanout, the body MCU (an STM32F469 model linked to the EXPEED
  by its own SPI frames), the storage stack (NAND, SNOR, SD, CFexpress/NVMe),
  USB, the sensor/ISP models imported from `../z9-qemu`, and the tools.
* **Machine**: `-machine nikon-z63`, a second ARMv7-M CPU for the body MCU, and
  a `scanout-live` file every composed frame is written to.

## Build

The complete path from a fresh machine — the packages, the two build steps, and
what each camera input file is and where it comes from — is in
**[docs/BUILD.md](docs/BUILD.md)**. In short:

```sh
git init -q && git add -A && git -c user.email=a@b -c user.name=a commit -qm base
git am /path/to/patches/*.patch
./configure --target-list=aarch64-softmmu --enable-plugins --disable-docs --disable-werror
ninja -C build qemu-system-aarch64
sh z63-tools/plugins/build.sh          # z63log / z63watch / z63ftrace
```

About two minutes on a 16-core host.

## Run

```sh
tools/run_z63.sh --assets /path/to/ASSETS --card /path/to/card.raw --tag A
```

It checks the inputs, prints the machine line it used, and starts the camera;
`--assets` is the directory holding `eg.bi`, `loader.bin`, `snor_user.bin`,
`ex.bi`, `nand.img` and `bars.raw` (see BUILD.md §2). By hand, the same machine
line is:

```sh
qemu-system-aarch64 -name z63 \
  -machine nikon-z63,power-off=continue,lens=on,\
loader=loader.bin,nand=nand.img,snor-user=snor_user.bin,\
mcu-image=ex.bi,z9-capture=on,z9-capture-raw=bars.raw,\
gfx-skip-unmodelled=on,sio-sink=5:9:8:7,cfexpress=on,\
scanout-dump=frame.ppm,scanout-live=live.bin \
  -drive if=none,id=cf,file=card.raw,format=raw \
  -device nvme,drive=cf,serial=Z63CF,bus=dw-pcie,addr=0 \
  -cpu cortex-a53 -smp 4,maxcpus=5 -bios eg.bi \
  -serial file:serial.log -display none \
  -monitor tcp:127.0.0.1:4544,server=on,wait=off \
  -qmp tcp:127.0.0.1:4545,server=on,wait=off \
  -accel tcg,thread=single
```

`lens=on` is required (without it the body reports a lens error and powers
off). `-accel tcg,thread=single` is required for reliable key handling — see
below.

`-display none` is deliberate: the screen is `scanout-live`, a mapped file with
a 4096-byte header (`Z63LIVE1`, width, height, a seqlock) followed by
`0x00RRGGBB` pixels. `tools/live2png.py` turns it into a PNG, and
`tools/webview.py` serves it in a browser with the camera's keys as buttons:

```sh
TAG=U1 python3 tools/webview.py       # http://127.0.0.1:8080/
```

## What works

| | |
|---|---|
| Boot | the RTOS runs on three A53 cores, hands over to Linux, LaMainApp starts |
| Display | the 1548 controller's scanout composes every frame; `scanout-live` shows it |
| Menus | `MENU` opens 設定メニュ and the tabs walk; `照相机声音 → 快门音 → 类型` shows Type A–E |
| Input | the body MCU's I2C button expanders, the shutter button's contacts, the touch panel |
| Live view | the sensor streams through the imported ISP models into the display's direct input |
| Stills | a release writes `DCIM/…/DSC_nnnn.JPG` to the CFexpress card |
| Storage | NAND, the SNOR_USER settings journal, SD (empty), CFexpress on PCIe |
| USB | device-mode DWC3 behind `-machine usbip=`, PTP from the host |

## Why single-threaded TCG

The body MCU boots with the same virtual clock the four A53 cores use. Under the
default multi-threaded TCG each vCPU runs on its own host thread, so how much
virtual time the MCU gets before the EXPEED finishes its side of the handshake
depends on host scheduling — and when it loses that race the MCU's periodic task
loop never starts, so the button expanders are read **once** at power-on and
never again. The camera then shows a live picture but ignores every key.

With `-accel tcg,thread=single` the measured result changes from

| accelerator | boots where a key press reached the MCU |
|---|---|
| default (MTTCG) | 1/6 and 1/4 |
| `tcg,thread=single` | 4/5 and 2/2 |

so the tools default to single-threaded. A press must also be **held**: the MCU
polls its expanders every ~12 ms, so the web viewer holds each key for 0.18 s.

## The two patches added here

`0058` — **the scanout follows a slot rewrite.** The 1548 window used to latch
its slot registers only when the firmware wrote the layer request at `+0x2684`.
This image does not always send it, so the window froze on the first frame it
composed while the GUI kept drawing into buffers nothing read. A rewrite that
has been stable for one period is now a frame boundary too, and the model says
so the first time it happens. The same patch reports, once per change, a slot's
two addresses, both strides, and how many pixels of the alpha plane are not
transparent — which turned "black screen" into a number: `0 of 698368` for the
frozen buffer against `75907 of 698368` for the one the GUI was drawing into.

`0059` — **the graphics engine's clears name their target.** The clear report
carried a size and a colour but not where it went. It now prints the bus address
and the physical address it resolves to, which is how the GUI's own clear of
`0x5e8fe400` (slot 0's colour plane) and `0x5ea53400` (its alpha plane) was
told apart from two 720×480 canvases that are neither.

## Known not to work

* Playback stops at the resizer; the histogram's bins read zero.
* Shutter types other than electronic stall the still capture.
* There is no wake from standby, and no standby after a key press.
* Settings in SNOR_USER are written but not saved to the file.
* Wi-Fi is not modelled at all (the radio is driven by Linux over SDIO).
* About one boot in five never reaches the GUI; restart it.

## Credit

The display and ISP models come from **`../z9-qemu`** (WonderLantern,
GPL-2.0-or-later), imported and adapted. The `nikon-z63` machine, the body MCU,
the storage and USB models and the tools are from the **z63-qemu** patch series
this repository extends. QEMU itself is GPL-2.0-or-later; see `COPYING`.

Everything here is host-side emulation. No Nikon code or data is distributed.

---

## 中文摘要

仓库里是 `nikon-z63` 机器的 **59 个补丁**（打在 QEMU 10.2.4 上）和配套的宿主侧工具，
不含任何尼康固件、ROM dump 或相机镜像。

- 完整构建步骤、每个素材文件是什么/从哪来：见 **`docs/BUILD.md`**（含依赖包、两步构建、素材表）
- 一键启动：`tools/run_z63.sh --assets <素材目录> --card <卡镜像> --tag A`
- 看画面：`-display none` 是故意的，画面在 `scanout-live` 文件里；`tools/webview.py` 做成网页 + 按键按钮
- 按键要**按住 0.15–0.2 s**（机身 MCU 每 ~12 ms 轮询一次，瞬时按下会漏）
- `-accel tcg,thread=single` 必加，否则多数启动按键无反应（原因见上面 "Why single-threaded TCG"）
- 本轮新增：`0058`（scanout 跟随槽寄存器改写 + slot 透明度报告）、`0059`（GFX clear 报目标地址）
- `docs/` 里还有交接文档与三张实拍图
