# Z63 QEMU 显示补齐方案（参考本地 Z8/Z9 项目）

> **2026-12-13 05:20 作废。** 本文的前提"Z63 缺 Z8 的索引调色板 overlay 合成"经实测不成立：
> Z63 的 GUI（含菜单）整套画在 slot 0 的 format-6（4:2:2 + A8）平面里，
> `z63_scanout_yuva()` 已经在合成它，菜单能正常显示（证据见 `evidence/live_P_*.png`）。
> 画面"不动"的真正原因是槽寄存器 latch 冻结，已由补丁 0058 修掉。
> 请看 `QEMU交接文档.md`（第 2 版）。下面内容只作为 Z8 侧的资料保留。

日期：2026-12-13
参考：`z8-qemu-main`（QEMU 11.1.1，nikon-z8-lab）、`Z9-QEMU forS3`（z9-qemu 源码树）

---

## 1. 为什么 Z63 看不到菜单

Z8 的机器在 `qemu/nikon-z8-lab.c:4628` 有一个专门的合成函数：

```c
engine1548_overlay_indexed(s, surface, width, height)
```

它按 1548 的 layer 寄存器（10 个 region）、`pair_parameters` 的格式字
（`0x05030027` / `0x03020100`）和 `coefficients` 里的 256 色调色板，
把**字节索引 + 调色板**的 overlay 逐像素 alpha 混合进合成帧。菜单就是这个 overlay。

Z63 这边（`hw/arm/nikon-z63-scanout.h`）：

- `z63_scanout_pick()` 已经支持最多 10 个 region（`ROIEN & 0x3ff`）；
- 但合成只实现了 **YUV slot**（`z63_scanout_yuva`），**没有索引调色板路径**；
- 所以菜单的 region 被选中了，内容却画不出来 —— 与实测一致（GFX 在画字形、合成帧不变）。

## 2. 移植所需的字段在 Z63 侧都存在

`hw/arm/nikon-z63-z9lab.c` 里已经有完整的 1548 状态（从 z9-qemu 继承）：

```
engine1548_layer_fields[2][2][0x294/4]
engine1548_pair_parameters[2][2][4]
engine1548_ratio_fields[2][2][6]
engine1548_addresses[2][10][2]
engine1548_coefficients[2][0x4000/4]
engine1548_subunit_control[2][2]
```

但那是 **z9lab 的捕获侧状态**，板级显示模型用的是 `Z63Display.unit_regs[u]`。
所以移植不是复制一个函数，而是要把「调色板 overlay」接到板级 scanout 上。

## 3. 移植步骤（估计 3–5 小时，含编译验证）

1. 在 `nikon-z63-display.h` 暴露 1548 的 `pair_parameters` / `coefficients` /
   `addresses`（或让 scanout 能拿到 `Z63State` 的对应字段）；
2. 在 `nikon-z63-scanout.h` 的合成循环之后（现 731 行 `memcpy(surface_data(surf), dst, ...)` 之前），
   照 Z8 的 `engine1548_overlay_indexed` 加一个 `z63_overlay_indexed()`：
   - 读 `ROIEN`、region 的 w/h/stride/position、地址表；
   - 从 guest 内存取索引字节；
   - 用 `coefficients[0x3000/4 + bank*256 + idx]` 取颜色，做 alpha 混合；
   - Z63 的帧缓冲是 `0x00RRGGBB`（Z8 是 ARGB surface），像素打包要改；
3. 先加一次性日志打印 `format[0]/format[3]`，确认 Z63 的格式字是否也是
   `0x05030027` / `0x03020100`，不同就按实测值判断；
4. 重新编译（约 2 分钟）→ 启动 → 按 MENU → 看 `scanout-live` 是否出现菜单。

## 4. 备选：直接用 Z8 的窗口方案

Z8 项目用 `http://127.0.0.1:8778/` 提供网页窗口（`tools/run.py`）。
我们的 `webview.py`（8080）已经等价，**问题不在传输，而在合成** ——
所以窗口方案不需要换，缺的是 overlay 合成。

## 5. 现状小结

| 项 | 状态 |
|---|---|
| 网页窗口 / 按键 | 已有（8080 端口 + QMP） |
| 取景层合成 | 已实现（`z63_scanout_yuva`） |
| 菜单 overlay 合成 | **缺**（本次要补） |
| Z8/Z9 参考实现 | `nikon-z8-lab.c:4628`（约 55 行） |
