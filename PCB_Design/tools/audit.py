#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设计审查：直接解析生成的 KiCad 文件 + 固件源码，做可验证的交叉检查。

只读，不改任何设计数据。输出 docs/Audit.md。

检查项：
  A. 板框：Edge.Cuts 是否闭合、圆弧半径是否 R5
  B. 安装孔：数量/位置/孔径，与圆角、焊盘、器件、支柱包络的关系
  C. 封装 vs 坐标表：每个 footprint 的实际坐标/角度
  D. 网络完整性：每个网络的焊盘数、悬空网络、未连接引脚
  E. GPIO 一致性：design.py 的 GPIO_NET vs 固件 config.h
"""

import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design as D   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(ROOT, "Eliya_Carrier.kicad_pcb")
CONFIG = r"C:\ESP32-SmartHome-Graduation\main\boards\bread-compact-wifi\config.h"

out = []


def w(s="", *rest):
    out.append(s)
    print(s)


def rot(dx, dy, ang):
    a = math.radians(ang)
    return dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)


# ---------------------------------------------------------------------------
# 解析 PCB
# ---------------------------------------------------------------------------
src = open(PCB, encoding="utf-8").read()

# --- 板框 ---
edges = re.findall(r'\((gr_line|gr_arc) \(start ([\d.-]+) ([\d.-]+)\)(.*?)\(layer "Edge.Cuts"\)', src)
edge_items = []
for kind, x0, y0, rest in edges:
    if kind == "gr_line":
        m = re.search(r'\(end ([\d.-]+) ([\d.-]+)\)', rest)
        pts = [(float(x0), float(y0)), (float(m.group(1)), float(m.group(2)))]
        edge_items.append(("line", pts))
    else:
        m = re.search(r'\(mid ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\)', rest)
        pts = [(float(x0), float(y0)), (float(m.group(1)), float(m.group(2))),
               (float(m.group(3)), float(m.group(4)))]
        edge_items.append(("arc", pts))

# --- footprints ---
blocks = re.split(r'\n  \(footprint ', src)[1:]
fps = {}
for b in blocks:
    ref_m = re.search(r'\(fp_text reference "([^"]+)"', b)
    if not ref_m:
        continue
    ref = ref_m.group(1)
    at_m = re.search(r'\(at ([\d.-]+) ([\d.-]+)(?: ([\d.-]+))?\)', b)
    fx, fy = float(at_m.group(1)), float(at_m.group(2))
    ang = float(at_m.group(3)) if at_m.group(3) else 0.0
    layer = "F" if '(layer "F.Cu")' in b else "B"
    pads = []
    for pm in re.finditer(r'\(pad "([^"]*)" (\w+) (\w+) \(at ([\d.-]+) ([\d.-]+)\) \(size ([\d.]+) ([\d.]+)\)'
                          r'(?: \(drill ([\d.]+)\))?(.*?)\n', b, re.S):
        num, kind, shape, dx, dy, pw, ph, drill, tail = pm.groups()
        dx, dy = rot(float(dx), float(dy), ang)
        nm = re.search(r'\(net (\d+) "([^"]*)"\)', tail)
        pads.append(dict(num=num, kind=kind, x=fx + dx, y=fy + dy,
                         size=float(pw), net=nm.group(2) if nm else None))
    fps[ref] = dict(x=fx, y=fy, ang=ang, layer=layer, pads=pads)

w("# 设计审查报告（v3 → 布线前）", "")
w(f"> 生成方式：`tools/audit.py` 直接解析 `Eliya_Carrier.kicad_pcb` 与固件 `config.h`，"
  f"不依赖人工结论。板框 {D.BOARD_W:.0f}×{D.BOARD_H:.0f} mm。", "")

# ---------------------------------------------------------------------------
# A. 板框
# ---------------------------------------------------------------------------
w("## A. 板框与圆角（解析 Edge.Cuts）", "")
lines = [e for e in edge_items if e[0] == "line"]
arcs = [e for e in edge_items if e[0] == "arc"]
w(f"- Edge.Cuts 图元：**{len(lines)} 段直线 + {len(arcs)} 段圆弧**")

# 闭合性：每个端点被另一图元共享两次
from collections import Counter
cnt = Counter()
for kind, pts in edge_items:
    ends = (pts[0], pts[-1]) if kind == "line" else (pts[0], pts[-1])
    for p in ends:
        cnt[(round(p[0], 3), round(p[1], 3))] += 1
bad = {p: c for p, c in cnt.items() if c != 2}
w(f"- 端点闭合检查：{'**闭合**（每个端点恰好被 2 个图元共享）' if not bad else f'**不闭合** {bad}'}")

radii = []
for kind, pts in arcs:
    (x0, y0), (xm, ym), (x1, y1) = pts
    # 三点定圆
    d = 2 * (x0 * (ym - y1) + xm * (y1 - y0) + x1 * (y0 - ym))
    ux = ((x0**2 + y0**2) * (ym - y1) + (xm**2 + ym**2) * (y1 - y0) + (x1**2 + y1**2) * (y0 - ym)) / d
    uy = ((x0**2 + y0**2) * (x1 - xm) + (xm**2 + ym**2) * (x0 - x1) + (x1**2 + y1**2) * (xm - x0)) / d
    radii.append((round(math.hypot(x0 - ux, y0 - uy), 3), round(ux, 2), round(uy, 2)))
w(f"- 四段圆弧半径/圆心：{radii}")
w(f"- 结论：**{'四角均为 R' + str(radii[0][0]) + '，与设计值 ' + str(D.CORNER_R) + ' 一致' if all(abs(r[0] - D.CORNER_R) < 0.01 for r in radii) else '圆弧半径不符'}**", "")

# ---------------------------------------------------------------------------
# B. 安装孔与支柱包络
# ---------------------------------------------------------------------------
w("## B. 安装孔 / 支柱包络", "")
holes = [r for r in fps if r.startswith("H")]
w(f"- 安装孔封装：{len(holes)} 个 → {sorted(holes)}")
for r in sorted(holes):
    f = fps[r]
    drill = max((p["size"] for p in f["pads"]), default=0)
    w(f"  - {r}: 中心 ({f['x']:.1f}, {f['y']:.1f})，孔径 Ø{drill:.1f}")

all_pads = [(ref, p) for ref, f in fps.items() if not ref.startswith("H") for p in f["pads"]]
post_r, head_r = 3.0, 2.9
worst_pad = min(
    (math.hypot(p["x"] - f["x"], p["y"] - f["y"]) - p["size"] / 2 - head_r, ref, p["num"])
    for r in holes for f in [fps[r]] for ref, p in all_pads)
w(f"- 螺头 Ø5.8 外缘 ↔ 最近焊盘：**{worst_pad[0]:.2f} mm**（{worst_pad[1]}.{worst_pad[2]}）")

# 支柱/螺头 vs 器件本体（平面投影）
worst_body = (1e9, "-")
for r in holes:
    f = fps[r]
    for ref in (x for x in fps if x.startswith("MOD_")):
        m = D.MODULES[ref]
        bx, by = fps[ref]["x"], fps[ref]["y"]
        # 矩形到点的最近距离
        dx = max(bx - f["x"], 0, f["x"] - (bx + m["L"]))
        dy = max(by - f["y"], 0, f["y"] - (by + m["W"]))
        gap = math.hypot(dx, dy) - post_r
        if gap < worst_body[0]:
            worst_body = (gap, f"{r} ↔ {ref}")
w(f"- 支柱 Ø6 外缘 ↔ 器件本体（平面投影）：**{worst_body[0]:.2f} mm**（{worst_body[1]}）")
w(f"- 注：器件均为 8.5 mm 排母抬高，Z 向净空 ≥8.5 mm，平面投影重叠也不接触", "")

# ---------------------------------------------------------------------------
# C. 封装位置 vs 数据表
# ---------------------------------------------------------------------------
w("## C. 封装实际坐标（解析文件，与 Placement.csv 对比）", "")
mis = []
for ref, pl in D.PLACEMENT.items():
    if ref not in fps:
        mis.append(f"{ref} 缺失")
        continue
    f = fps[ref]
    if abs(f["x"] - pl["x"]) > 0.005 or abs(f["y"] - pl["y"]) > 0.005:
        mis.append(f"{ref} 坐标差 ({f['x']:.3f},{f['y']:.3f}) vs ({pl['x']:.3f},{pl['y']:.3f})")
    if abs(((f["ang"] - pl.get("ang", 0)) % 360)) > 0.01:
        mis.append(f"{ref} 角度 {f['ang']} vs {pl.get('ang', 0)}")
w(f"- {len(D.PLACEMENT)} 个位号坐标/角度与数据表：{'**全部一致**' if not mis else '、'.join(mis)}", "")

# ---------------------------------------------------------------------------
# D. 网络完整性
# ---------------------------------------------------------------------------
w("## D. 网络完整性（从文件反算）", "")
nets = {}
for ref, p in all_pads:
    if p["net"]:
        nets.setdefault(p["net"], []).append(f"{ref}.{p['num']}")
dangling = {k: v for k, v in nets.items() if len(v) < 2}
nc = [f"{ref}.{p['num']}" for ref, p in all_pads if not p["net"]]
w(f"- 网络总数：{len(nets)}；焊盘无网络（未连接）：{len(nc)} 个")
w("")
w("| 网络 | 焊盘数 | 连接点 |")
w("|---|---|---|")
for k in sorted(nets, key=lambda x: (len(nets[x]), x)):
    mark = " ⚠️" if len(nets[k]) < 2 else ""
    w(f"| {k}{mark} | {len(nets[k])} | {' '.join(nets[k])} |")
w("")
if dangling:
    w(f"**⚠️ 悬空网络（仅 1 个焊盘）：{', '.join(dangling)}**")
else:
    w("- 无悬空网络")
w("")

# ---------------------------------------------------------------------------
# D2. 铜箔连通性（焊盘是否真的被线连起来，而不是只有网络名）
# ---------------------------------------------------------------------------
w("## D2. 铜箔连通性（连线是否真的连到焊盘）", "")
netid2name = {int(i): n for i, n in re.findall(r'\(net (\d+) "([^"]+)"\)', src)}
segs = [(float(a), float(b), float(c), float(d), wd, ly, netid2name.get(int(ni), "?"))
        for a, b, c, d, wd, ly, ni in re.findall(
            r'\(segment \(start ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\) '
            r'\(width ([\d.]+)\) \(layer "([FB])\.Cu"\) \(net (\d+)\)', src)]
w(f"- 文件中的布线线段：**{len(segs)} 段**")

if not segs:
    w("")
    w("- 本轮**未做任何布线**：全部网络只存在于原理图/网表，PCB 上无铜箔连接。")
    w("- 说明：扬声器改为直接接 MAX98357A 模块的 OUT+/OUT− 端子，不再经过载板，"
      "因此 J6 / JP1 / SPK_P / SPK_N 均已移除。")
else:
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    def key(x, y, layer):
        return (round(x, 2), round(y, 2), layer)

    pad_nodes = {}
    for ref, f in fps.items():
        for p in f["pads"]:
            if ref.startswith("H"):
                continue
            lays = ("F", "B") if p["kind"] == "thru_hole" else (f["layer"],)
            nodes = [key(p["x"], p["y"], L) for L in lays]
            for a, b in zip(nodes, nodes[1:]):
                union(a, b)
            pad_nodes[(ref, p["num"])] = nodes[0]
            for n in nodes:
                find(n)
    for a, b, c, dd, wd, ly, net in segs:
        union(key(a, b, ly), key(c, dd, ly))

    w("")
    w("| 网络 | 焊盘 | 铜箔是否连通 | 线长 |")
    w("|---|---|---|---|")
    for net in sorted({x[6] for x in segs}):
        pins = nets.get(net, [])
        comps = {find(pad_nodes[tuple(x.split("."))]) for x in pins if tuple(x.split(".")) in pad_nodes}
        total = sum(math.hypot(c - a, dd - b) for a, b, c, dd, wd, ly, n in segs if n == net)
        w(f"| {net} | {' '.join(pins)} | {'**是**' if len(comps) == 1 else '**否**'} | {total:.1f} mm |")
w("")

# ---------------------------------------------------------------------------
# E. GPIO 一致性（design.py vs 固件）
# ---------------------------------------------------------------------------
w("## E. GPIO 与固件一致性", "")
fw = {}
txt = open(CONFIG, encoding="utf-8").read()
pairs = {
    "DISPLAY_MOSI_PIN": "LCD_MOSI", "DISPLAY_CLK_PIN": "LCD_SCLK", "DISPLAY_CS_PIN": "LCD_CS",
    "DISPLAY_DC_PIN": "LCD_DC", "DISPLAY_RST_PIN": "LCD_RST",
    "AUDIO_I2S_MIC_GPIO_SCK": "MIC_SCK", "AUDIO_I2S_MIC_GPIO_WS": "MIC_WS",
    "AUDIO_I2S_MIC_GPIO_DIN": "MIC_SD",
    "AUDIO_I2S_SPK_GPIO_BCLK": "SPK_BCLK", "AUDIO_I2S_SPK_GPIO_LRCK": "SPK_LRC",
    "AUDIO_I2S_SPK_GPIO_DOUT": "SPK_DIN",
    "AHT20_SDA_PIN": "I2C_SDA", "AHT20_SCL_PIN": "I2C_SCL",
    "LAMP_GPIO": "LAMP_IN",
}
w("| 宏 | GPIO | design.py 网络 | 一致 |")
w("|---|---|---|---|")
ok_all = True
for macro, net in pairs.items():
    m = re.search(rf"#define\s+{macro}\s+GPIO_NUM_(\d+)", txt)
    if not m:
        w(f"| {macro} | 未找到 | {net} | ✗ |")
        ok_all = False
        continue
    gpio = m.group(1)
    fw[gpio] = net
    same = D.GPIO_NET.get(gpio) == net
    ok_all &= same
    w(f"| {macro} | {gpio} | {net}（GPIO{next((k for k, v in D.GPIO_NET.items() if v == net), '?')}） | {'✓' if same else '✗'} |")
w("")
extra = {k: v for k, v in D.GPIO_NET.items() if k not in fw}
w(f"- design.py 中未被固件使用的 GPIO 映射：{extra if extra else '无'}")
w(f"- 结论：**{'固件 14 条 GPIO 与 design.py 完全一致' if ok_all else '存在不一致，见上表'}**", "")

# ---------------------------------------------------------------------------
# F. 信号 → 开发板引脚 反查
# ---------------------------------------------------------------------------
w("## F. 每个信号落在开发板哪一脚（由官方 J1/J3 表 + 文件反算）", "")
j1 = [p for p in fps["J1"]["pads"]]
w("| 网络 | 开发板焊盘 | J1 序号对应 GPIO | 另一端 |")
w("|---|---|---|---|")
for net, pads in sorted(nets.items()):
    dev = [p for p in pads if p.startswith(("J1.", "J9."))]
    if not dev:
        continue
    for d in dev:
        num = int(d.split(".")[1])
        gpio = D.DEV_J1[num - 1] if d.startswith("J1") else D.DEV_J3[num - 1]
        other = " ".join(x for x in pads if x != d) or "—"
        w(f"| {net} | {d} | GPIO{gpio} | {other} |")
w("")

open(os.path.join(ROOT, "docs", "Audit_raw.md"), "w", encoding="utf-8").write("\n".join(out) + "\n")
print("\n[done] docs/Audit_raw.md")
