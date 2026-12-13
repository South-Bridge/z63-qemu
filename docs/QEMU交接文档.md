# Z63 QEMU 交接文档（第 2 版，2026-12-13 05:20）

目标不变：用 QEMU 验证 Z6III 固件补丁（菜单 / 按键 / 显示）。

第 1 版（04:2x）的 §6 结论 **"菜单不显示，因为 Z63 缺 Z8 的索引调色板 overlay 合成" 是错的**，
据此写下的移植方案（`QEMU显示补齐方案.md`）不必再做。下面是实测到的东西。

---

## 0. 先说纠正

1. **Z63 的 GUI（含菜单）整套画在 slot 0 的 format-6 平面里**：4:2:2 `Y0 Y1 U V` + 独立的 A8 alpha，
   由 `z63_scanout_yuva()` 合成。Z8 那套 `engine1548_overlay_indexed()`（10 个 region、
   `0x05030027` 格式字、`coefficients` 里 256 色调色板）在 Z63 这条路径上**用不到**；
   Z63 的 region 表本来也只有 slot 0 被使能。
2. **菜单能显示**。证据（当次 QEMU 就是原来的 57 补丁构建，没改过显示代码）：

   | 图 | 内容 |
   |---|---|
   | `evidence/live_P_boot.png` | 设定 → 格式化存储卡，选中项高亮、左栏图标齐全 |
   | `evidence/live_P_menu.png` | 设定菜单整屏（格式化存储卡 / 保存用户设定 / 语言 / 时区 / 亮度 …） |
   | `evidence/live_P_down.png` | 按 `down` 后翻到网络菜单（飞行模式 / 尼康云创 / 无线遥控 …） |

   ⇒ 上一版看到的"GFX 在画字形但画面不变"，原因不是缺合成，而是 §6.1 的 latch 冻结。

---

## 1. 结论速览

| 项 | 状态 |
|---|---|
| 打补丁的 QEMU 构建 | ✅ 现在 **58** 个补丁（新增 0058，见 §2），WSL 增量编译约 30 s |
| Z6III 2.00 / 2.01 固件解密 | ✅ 模块哈希与 QEMU 期望一致 |
| loader 带 / SNOR_USER / NAND 灌写 | ✅（同上版；2.00 + 2.00 li 的 NAND 才能到 GUI） |
| 启动到 GUI | ✅ 稳定，约 10–15 s |
| GUI + 菜单合成 | ✅ 能显示（见 §0 证据） |
| slot 寄存器三缓冲轮换 | ✅ **已修**（0058）：现在跟随 GUI 的 3 个缓冲区 |
| 按键到 MCU | ✅ `Z63_MCUKEYS: held: menu` |
| 取景影像（direct input） | ⚠️ 与 GUI 绘图互斥出现（§6.1）：取景起来时 GUI 不画，GUI 画时取景没起来 |
| 按键 → 应用 | ⚠️ MCU 一定收到；应用只有在"两个都在"的那次状态里才响应 MENU（§6.1） |
| 菜单 overlay 合成 | ✅ 不用做（§0） |

---

## 2. 这次改了 QEMU 什么（补丁 0058）

`hw/arm/nikon-z63-scanout.h`，两处，都在宿主侧、不改 guest 可见行为：

### 2.1 latch 跟随"写完的"槽寄存器改写

原逻辑：`+0x2400..+0x26ff` 只在固件写 `+0x2684`（layer request）时才重新锁存。
实测这条固件**有时不写请求**，于是 latch 永远停在"显示第一次合成的那个缓冲"，
之后 GUI 画的每一帧都进了没人读的缓冲 —— 表现就是"画面不动、GFX 日志却在画"。

新逻辑：请求仍然立即生效；**另外**，若 live 块与 latch 副本不同、且与上一周期看到的完全相同
（连续两周期一致 = 固件已写完），也当作帧边界，并一次性报告：

```
Z63_SCANOUT: the slot registers were rewritten without the layer request at +0x2684;
             composing from the whole block instead (see nikon-z63-scanout.h)
```

"真实控制器在没有请求时也会锁存"这一条**没有证据**，代码里标成 declared choice。

### 2.2 slot 报告：一个平面里到底有没有内容

黑屏有两种完全不同的原因——读错缓冲，或缓冲对但 alpha 全是 0——以前分不出来。现在每次变化报一次：

```
Z63_SCANOUT: slot 0: colour 0xe1e8fe400 stride 2048, alpha 0xe1ea53400 stride 1024
             -- 0 of 698368 pixels (%0) are not transparent
Z63_SCANOUT: slot 0: colour 0xe1ee7c800 stride 2048, alpha 0xe1efd1800 stride 1024
             -- 75907 of 698368 pixels (%10) are not transparent
```

第一行是冻结时的空缓冲，第二行是 GUI 真正在画的那个。GUI 现在在三个缓冲间轮换
（`0xe1e8fe400` / `0xe1ee7c800` / `0xe1f3fac00`），日志里能看到它跟着换。

补丁文件：`0058-scanout-follows-slot-rewrite.patch`（也已放进 `H:\z63port\patches\`，
`rebuild_plugins.sh` 会一起 `git am`）。

### 2.3 补丁 0059：GFX 的 clear 报目标地址

`hw/arm/nikon-z63-gfx.h` 里 clear 的报告多两个字段（总线地址与解析后的物理地址）：

```
Z63_GFX: clear 3: 512x682, 4 bytes a pixel, color 0x80800000,
         target bus 0x5e8fe400 (phys 0xa1e8fe400)
Z63_GFX: clear 4: 1024x682, 1 bytes a pixel, color 0x00000000,
         target bus 0x5ea53400 (phys 0xa1ea53400)
```

一眼能看出：相机 GUI 清的正是 slot 0 的彩色面（512×682 个 4 字节 YUVA 对 = 1024 宽）
和它的 alpha 面（1024×682 个 A8，清成 0）；另外还清 `0x62430400` 与 `0x6419ab80`
两块 **720×480** 画布 —— 那两块既不是彩色面也不是 alpha 面，是 GUI 自己的中间画布。
没有这一步，"黑屏"就只是黑屏。

改代码的正确姿势：WSL 读不了中文路径，所以工作副本在 **`H:\z63port\src\nikon-z63-scanout.h`**
（本目录那份只是留档）；改完 `bash /mnt/h/z63port/sync.sh build` 拷进 `/tmp/qemu-src` 并增量编译，
最后 `bash /mnt/h/z63port/mkpatch.sh` 生成下一个补丁号。

---

## 3. 工具（都在本目录，`H:\z63port` 里有同名副本）

| 脚本 | 干什么 |
|---|---|
| `run_p.sh <tag> [bg]` | 启动一个实例。`bg` = setsid 后台，写 `pid_<tag>`；默认前台（当后台 job 跑） |
| `oneshot.sh <tag> <keys>` | **一次调用里**完成"启动 → 等 GUI → 按键 → 截图 → 杀掉"，并发会话来不及干扰 |
| `oneshot2.sh <tag>` | 同上，但先等 live view 起来再按键（`menutest.py`） |
| `poke1.sh <tag> [keys] [gap] [rounds]` | 启动后一直按键、每拍截图，用来判断"应用到底有没有在画" |
| `blankcard.sh <tag>` | 把 `cf_<tag>.raw` 清成空白 2 GB（`truncate`，瞬时）；进菜单前先做这一步 |
| `hunt.sh <tag> [tries]` | 反复启动，直到 slot 平面的不透明百分比越过 25%（= 出来一个满屏 UI），成功后实例留着 |
| `menu_walk.sh <tag> [tries]` | `hunt.sh` + 按行数走 `设定菜单 → 照相机声音 → 快门音 → 类型`，每步存图 |
| `watch_menu.py` / `waitkeys.py` | 上面两个用到的检测器：前者看平面百分比，后者看 MCU 的扩展器读次数与 GFX 绘制数 |
| `kill_mine.sh` | 只杀本会话端口（4544/4545）上的实例，不碰别的会话 |
| `kill_tag.sh <tag>` | 只按 pidfile 杀，绝不按名字通配 |
| `qps.sh` | 列出正在跑的实例（pid / 存活秒数 / tag） |
| `demo.py <tag> <keys>` | 等 GUI、等画面稳定、逐键截图成 PNG |
| `walk.py` / `menutest.py` | 同上，`menutest.py` 额外等 live view 起来并打印判定标记 |
| `waitgui.py <live> [秒]` | 只等第一帧 |
| `live2png.py f...` / `imgdiff.py a b` | live 文件转 PNG / 两图差异统计 |
| `sync.sh [build]` | 把 `src/*.{c,h}` 拷进构建树，`build` 再跑 ninja |
| `mkpatch.sh` | `git commit` 工作树改动并 `format-patch` 到 `patches/`（本版 0058 就这么来的） |
| `dis.sh <va> [len]` | 反汇编 `eg.bi` 里 VA 附近（镜像装载在 `0x40160000`） |
| `logdiff.py good bad` | 两个 `qemu_*.err` 的"消息种类"差集，找分叉点 |
| `after.py log 模式 [n]` | 打印匹配行之后的 n 行 |
| `whereis.py` / `moving.py` | 各 CPU 的 PC；隔 5 s 再看一次判断是否在动 |
| `keytest.py <port>` | 直接验 `qom-set mcu-keys` 有没有生效 |

端口固定 **4544（HMP）/ 4545（QMP）**，不要用 4444/4445 —— 那个被另一个会话占着。

---

## 4. 启动（当前配方）

```sh
# WSL 里
bash /mnt/h/z63port/run_p.sh X bg        # 或 run_p.sh X（前台，配合后台 job）
wsl -e python3 /mnt/h/z63port/walk.py X "menu,down,right"
bash /mnt/h/z63port/kill_tag.sh X
```

一次到位（推荐）：`wsl -e bash /mnt/h/z63port/oneshot.sh M "menu,down,down,right"`

`-machine` 关键项（与上版一致，`lens=on` 必加，`sio-sink=5:9:8:7` 必加）：

```
nikon-z63,power-off=continue,lens=on,loader=…,nand=…,snor-user=…,mcu-image=ex.bi,
z9-capture=on,z9-capture-raw=bars.raw,gfx-skip-unmodelled=on,sio-sink=5:9:8:7,
cfexpress=on,scanout-dump=…,scanout-live=…
```

要点：
- **`scanout-live` 是唯一可靠的"是否出画面"判据**（4096 头 + `0x00RRGGBB`，`live2png.py` 转 PNG）；
- 相机 **30 s 无按键就进待机**，live view 起来后 68 s 左右会关机（`power-off=continue` 让机器留着但应用已死）。
  ⇒ 按键要在 GUI 出来后 10 s 内打第一个，之后持续有按键；
- 每个 tag 一张独立 `cf_<tag>.raw`（2 GB，drvfs 上 `cp --sparse` 不省空间，首次复制要 20–40 s）。

---

## 5. 看不到画面时先看这三行

```sh
grep -n 'Z63_SCANOUT' qemu_<tag>.err
```

| 行 | 含义 |
|---|---|
| `no frame -- output size is 0x0` | 显示还没被编程（正常，前几秒） |
| `slot 0: … 0 of N pixels … not transparent` | 槽寄存器指到的缓冲是空的（§2.1 的症状） |
| `direct input enabled but not drawn: format 0 (+0x200), not 4` | 取景源格式不是 NV12，模型拒画（§6.1） |
| `direct input (live view) under the slots -- 1024x682 NV12 …` | 取景已经在合成，这条出现后菜单才可能弹 |

---

## 6. 仍未解决

### 6.1 取景（direct input）和应用绘图，两个只出一个

2026-12-13 05:0x–05:2x 连跑 8 次（补丁 0058 之后），只出现两种状态，**没有再出现"两个都在"**：

| 状态 | 画面 | 日志标记 | 键 |
|---|---|---|---|
| A | 只有 HUD（`evidence/live_H_01menu.png`），取景全黑 | `slot 0: … %10 … not transparent`；**没有** `direct input (live view)` | MCU 收到（`Z63_MCUKEYS: held: menu`），画面不变 |
| B | 只有彩条（`evidence/live_R_r10down.png`），没有任何 HUD | `direct input (live view) under the slots`；slot 报告 `%0` | 同上，画面不变 |

而 04:2x 那次是**两者都在**：彩条 + HUD + 菜单（`evidence/live_P_*.png`）。所以这条流水线能通，
只是启动顺序上有竞态：Linux 的 LaMainApp 还没开始画（状态 B），或取景源没被使能/格式不对（状态 A，
`direct input enabled but not drawn: format 0 (+0x200), not 4`）。

模型目前只实现 direct input 的 **format 4（NV12）**（与 Z8 侧一致）。下一步二选一：
1. 弄清 `+0x200` 何时是 4 何时是 0、format 0 是不是"这一路暂未配置"的另一种写法 → 补 format；或
2. 顺着 Linux 侧（CPU3 在 `0xffff0000_080184cc` 说明已经交接过去）查 LaMainApp 为什么没画。

判断"应用起来没有"的可靠标记：`slot 0: … not transparent` 的百分比从 0 变成非 0。
判断"取景起来没有"：`direct input (live view) under the slots` 这一行。

### 6.2 latch 不带请求时的真伪

见 §2.1：现在是 declared choice。要在真实机上证明，需要一个能观测 1548 的场合。

### 6.3 菜单要等"应用在画 + 取景在走"两件事同时成立

按键只到 MCU（`Z63_MCUKEYS: held: menu`）不代表应用会画菜单；§6.1 的状态 A/B 都是反例。
两个标记同时出现时（04:2x 那次），MENU 才能弹出菜单并翻页。

### 6.4 2026-12-13 18:xx：按键不反应的根因是宿主线程调度 —— 已修

**根因**：默认的 MTTCG（每个 vCPU 一条宿主线程）下，MCU（Cortex-M4）开机时要和四个 A53
抢虚拟时间完成握手上的超时判断；宿主调度一变，MCU 的周期任务就起不来，按键扫描永远不跑。
日志上的区别是硬的：坏的一次 `button expander` 只有上电那 **1 次读**，
好的一次读到 **15 万+**（值在 `0xffffff` ↔ `0xffdfff` 之间随按键变）。

**改法**：整个机器用单线程 TCG 跑 —— 虚拟 CPU 轮转执行、每次固定时间片，
相对进度不再随宿主调度漂移：

```
QEXTRA="-accel tcg,thread=single"
```

`run_p.sh` 已把它做成默认值（`QEXTRA` 环境变量可覆盖）。

**实测（空白卡、其它输入一致，只按键后看 MCU 是否读到扩展器）**：

| 运行模式 | 结果 |
|---|---|
| 默认 MTTCG | 1/6、1/4（约 20%） |
| `-accel tcg,thread=single` | 4/5、2/2（6/7），唯一没命中的一次是"没出 GUI"，不是"按键被忽略" |

⇒ **单线程下没有一次"按键被忽略"**；剩下的失败是启动本身没到 GUI。

**仍然要注意的三件事**（都不是按键模型的问题）：

1. 相机 **30 s 无按键就进待机**，待机之后按键不再改变画面；交互要在窗口内，
   或者持续按（`watch_menu.py` 就是每 3 s 一次）。
2. 开机阶段按太早，相机会自己进 `错误。请关闭照相机，然后重新开启。` 致命态；
   等 GUI 出来后再等约 12 s 再按（`accept.py` 的 settle）。
3. 约 1/5 的启动拿不到 GUI（有的被 NVMe BAR 那条未映射写规则停下，§6.4 末）。

**用法**（一条命令走完"启动 → 确认 MENU 能开 → 走到 照相机声音 → 快门音 → 类型"）：

```sh
bash /mnt/h/z63port/accept.sh V2 3
```

判据不再靠"画面有没有变"：`accept.py` 读 scanout 的 slot 平面百分比
（HUD ≈ 10%，菜单/对话框 ≥ 25%）并用 salmon 色比例排除致命错误对话框。

---

## 7. 并发会话冲突（这一版踩得最惨的坑）

同一台机器上还有**另一个会话**在跑 Z63（tag 见 `qps.sh`：`z63-wav` / `z63-dbg` / `z63-hit` …），它：

- 用 **4444 / 4445**（所以本会话改用 4544 / 4545）；
- 启动脚本里带"杀掉所有 `qemu-system-aarch64`"的循环（`run_q63.sh` 那一套），
  **每次它启动，本会话的实例就在 1–2 s 内被杀**。

症状很迷惑人：`qemu_<tag>.err` 是 **空文件**、`live_<tag>.bin` 根本没生成、进程消失，
看起来像"QEMU 启动就崩"。识别方法：`qps.sh` 里看不到自己的 tag，但 `err` 里也没有任何报错。

对策：本会话只用 pidfile 杀自己的进程；测试走 `oneshot.sh`（一次调用内完成，窗口 ~25 s）。

上一版文档建议的 `pkill -f 'qemu-system-aarch64 -name'` 这类写法是这件事的根源之一，别再用了。

---

## 8. 其他已验证事实（别重复）

- **K 修正**：`.data` 映射 `K = 0xa02808000 - 0x5095000 = 0x9FD773000`；
  菜单描述符真实 VA = **`0xa028d6940`**（行表 +0x10、事件表 +0x18、行数 +0x20）。
- **"加一行"补丁在运行期生效**（QEMU 内存验证）：`0xa028d6950 = 0x40990000`、
  `0xa028d6960` 低 u16 = 6、`0x409900dc` 是追加的第 6 行。
- 2.01 的 NAND 灌写不行（`STSQNAND` / 连接断）；2.01 只能走 `li-image=`，但那条路径画面是黑的。
- 错误框根因是缺镜头（`lens=on`）。
- `eg.bi` = 2.01 模块，`eg0200.bi` = 2.00；`ex.bi` 是机身 MCU 固件，两者版本号在
  `Z63_MCU_FRAME` 里对不上（EXPEED 报 `02.01.i0`，MCU 报 `02.00.a0`），目前不影响启动。
- 启动失败的实例里，三个 A53 核常常都停在 `PC=0x40190bd8`（`wfi` 之后那条），那是 RTOS 的
  idle 循环，**不是死循环**；CPU3 在 Linux 里（`0xffff0000_080184cc`）说明已经交接过去了。

---

## 9. 环境坑（更新）

1. **别按名字杀 qemu**（见 §7）。用 `kill_tag.sh`。
2. WSL 的 `/tmp` 会随 WSL 停止清空，源码树会丢；重建（`rebuild_plugins.sh`）约 2 分钟。
3. WSL 不能由 Python 子进程启动（pipe 失败），必须由 shell 工具直接调 `wsl`。
4. PowerShell 直接内联 bash 会被 `$` / 引号吃掉；**一律写成 `.sh` 再 `wsl -e bash 脚本`**。
5. WSL 拿不到中文路径；素材放 `H:\z63port\`。
6. QEMU 10.2 的 HMP **没有 `pmemsave`**（会被当表达式解析报 `invalid char`）；要看内存用 `xp`
   或临时在模型里打日志。
7. `xp` 读 `0x15484000` 窗口返回 0 时不要下结论 —— 那可能是固件已经把寄存器清掉（待机之后），
   模型内部仍持有自己的 `unit_regs`；判断状态以模型日志为准。
8. `-display none` 下唯一看画面的路径是 `scanout-live`（每帧）与 `scanout-dump`（每秒 PPM）。
