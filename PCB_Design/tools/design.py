#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Eliya's Mind 载板 —— 设计数据单一来源（Single Source of Truth）

本文件同时生成：
  1) KiCad 工程（.kicad_pro / .kicad_sch / .kicad_pcb / .pretty/*.kicad_mod）
  2) 器件尺寸统计表（Dimensions.md）
  3) 网表与 BOM（Netlist.csv / BOM.csv / Placement.csv）
  4) 正反面布局预览（preview_front.png / preview_back.png）

用法：python tools/design.py

尺寸状态约定：
  datasheet : 来自厂商公开资料（已核对）
  measure   : 待用户实测（临时值，仅用于布局推演，不得视为已验证）
  confirm   : 数值可信但方向/顺序需按实物核对
"""

import json
import math
import os
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJ = "Eliya_Carrier"

# ---------------------------------------------------------------------------
# 0. 板框
# ---------------------------------------------------------------------------
BOARD_W = 100.0  # mm（100×100 上限，按器件与操作空间取满）
BOARD_H = 100.0
CORNER_R = 5.0   # mm，四角圆角半径（Edge.Cuts 真实圆弧，非仅预览）
THICKNESS = 1.6
STANDOFF_H = 15.0   # mm，背面支撑柱高度（背面最高模块 12.0 + 3.0 安全间隙）
DESK_Z = -(THICKNESS + STANDOFF_H)       # 桌面平面（以 PCB 上表面为 z=0）

# ---------------------------------------------------------------------------
# 1. 器件与封装的机械参数
#    L = 长度(X), W = 宽度(Y), H = 板面以上高度(含排针/插座)
# ---------------------------------------------------------------------------
MODULES = {
    "MOD_DEVKITC1": dict(
        desc="ESP32-S3-DevKitC-1 开发板（插座安装）",
        L=25.4, W=63.0, H=13.0,     # 8.5 排母 + 1.6 板 + 2.9 元件/USB 壳体
        pitch=2.54, rows=2, pins_per_row=22, row_gap=22.86,
        status="measure", source="Espressif 文档确认 2×22 pin / 2.54mm；外形 25.4×63、排距 22.86 为常规值；高度含 8.5 排母，需实测（高度含 8.5 排母）",
    ),
    "MOD_LCD": dict(
        desc="2.4\" ST7789 320x240 模块（8 pin，插座安装）",
        # 横屏使用：长边 60.3 沿 X（水平），短边 43.0 沿 Y（垂直）
        L=60.3, W=43.0, H=12.0,     # 8.5 排母 + 3.5 模块(PCB+屏体/边框)
        pitch=2.54, rows=1, pins_per_row=8, row_gap=0.0,
        status="measure", source="常见 2.4\" 8pin 模块外形 42.7~43.0×60.3；横屏时 60.3 沿 X；高度含 8.5 排母，需实测（高度含 8.5 排母）",
    ),
    "MOD_AHT20": dict(
        desc="AHT20 温湿度模块（4 pin）",
        L=15.5, W=20.0, H=11.5,
        pitch=2.54, rows=1, pins_per_row=4, row_gap=0.0,
        status="measure", source="常见 AHT20 小板 15.5×20；需实测（高度含 8.5 排母）",
    ),
    "MOD_INMP441": dict(
        desc="INMP441 麦克风模块（6 pin）",
        L=14.0, W=14.0, H=11.5,
        pitch=2.54, rows=1, pins_per_row=6, row_gap=0.0,
        status="measure", source="常见 INMP441 小板 14×14（另有 15.5×20 版本）；需实测（高度含 8.5 排母）",
    ),
    "MOD_MAX98357A": dict(
        desc="MAX98357A 功放模块（7 pin）",
        L=15.5, W=21.0, H=12.0,
        pitch=2.54, rows=1, pins_per_row=7, row_gap=0.0,
        status="measure", source="常见 MAX98357A 小板 15.5×21；需实测（高度含 8.5 排母）",
    ),
    "HDR_1x02": dict(desc="1×2 排针/排母（扬声器）", L=5.08, W=2.54, H=8.5,
                     pitch=2.54, rows=1, pins_per_row=2, row_gap=0.0,
                     status="datasheet", source="2.54mm 标准件"),
    "HDR_1x03": dict(desc="1×3 排针（继电器 IN/VCC/GND）", L=7.62, W=2.54, H=8.5,
                     pitch=2.54, rows=1, pins_per_row=3, row_gap=0.0,
                     status="datasheet", source="2.54mm 标准件"),
    "HDR_1x04": dict(desc="1×4 排针（3V3/GND/3V3/GND）", L=10.16, W=2.54, H=8.5,
                     pitch=2.54, rows=1, pins_per_row=4, row_gap=0.0,
                     status="datasheet", source="2.54mm 标准件"),
    "HDR_1x22": dict(desc="1×22 排母（开发板插座）", L=55.88, W=2.54, H=8.5,
                     pitch=2.54, rows=1, pins_per_row=22, row_gap=0.0,
                     status="datasheet", source="2.54mm 标准件"),
    "R_0805": dict(desc="10kΩ 下拉电阻（0805）", L=2.0, W=1.25, H=0.6,
                   pitch=0.0, rows=0, pins_per_row=0, row_gap=0.0,
                   status="datasheet", source="0805 标准封装"),
    "C_0805": dict(desc="去耦电容 100nF/10µF（0805）", L=2.0, W=1.25, H=0.6,
                   pitch=0.0, rows=0, pins_per_row=0, row_gap=0.0,
                   status="datasheet", source="0805 标准封装"),
}

# ---------------------------------------------------------------------------
# 2. 连接器引脚定义（顺序均需按实物丝印核对）
# ---------------------------------------------------------------------------
# 开发板 J1 / J3：官方 user guide v1.1 表格，已核对
DEV_J1 = ["3V3", "3V3", "RST", "4", "5", "6", "7", "15", "16", "17", "18",
          "8", "3", "46", "9", "10", "11", "12", "13", "14", "5V", "GND"]
DEV_J3 = ["GND", "TX", "RX", "1", "2", "42", "41", "40", "39", "38", "37",
          "36", "35", "0", "45", "48", "47", "21", "20", "19", "GND", "GND"]

# 模块侧：默认按常见排列，状态 confirm
CONNECTORS = {
    "J2": dict(mod="HDR_1x08" if False else "MOD_LCD", pins=[
        ("1", "GND"), ("2", "3V3"), ("3", "LCD_SCLK"), ("4", "LCD_MOSI"),
        ("5", "LCD_CS"), ("6", "LCD_DC"), ("7", "LCD_RST"), ("8", "3V3")],
        status="confirm", note="常见排列 GND/VCC/SCLK/MOSI/CS/DC/RST/BLK；BLK 接 3.3V 常亮。需按实物核对"),
    "J3M": dict(mod="MOD_AHT20", pins=[
        ("1", "3V3"), ("2", "GND"), ("3", "I2C_SDA"), ("4", "I2C_SCL")],
        status="confirm", note="常见 VCC/GND/SDA/SCL；需核对"),
    "J4": dict(mod="MOD_INMP441", pins=[
        ("1", "3V3"), ("2", "GND"), ("3", "MIC_SD"), ("4", "MIC_SCK"),
        ("5", "MIC_WS"), ("6", "GND")],
        status="confirm", note="常见 VDD/GND/SD/SCK/WS/L(R 接 GND 选左声道)；需核对"),
    "J5": dict(mod="MOD_MAX98357A", pins=[
        ("1", "3V3"), ("2", "GND"), ("3", "3V3"), ("4", ""),
        ("5", "SPK_DIN"), ("6", "SPK_BCLK"), ("7", "SPK_LRC")],
        status="confirm", note="常见 VIN/GND/SD/GAIN/DIN/BCLK/LRC；SD 接 3.3V 常开，GAIN 悬空；需核对"),
    "J7": dict(mod="HDR_1x03", pins=[("1", "LAMP_IN"), ("2", "3V3"), ("3", "GND")],
               status="confirm", note="继电器模块 IN/VCC/GND；需核对模块丝印"),
    "J8": dict(mod="HDR_1x04", pins=[("1", "3V3"), ("2", "GND"), ("3", "3V3"), ("4", "GND")],
               status="datasheet", note="3.3V 扩展"),
    "J1": dict(mod="HDR_1x22", pins=[(str(i + 1), DEV_J1[i]) for i in range(22)],
               status="datasheet", note="官方 J1 引脚表（ESP32-S3-DevKitC-1 v1.1）"),
    "J9": dict(mod="HDR_1x22", pins=[(str(i + 1), DEV_J3[i]) for i in range(22)],
               status="datasheet", note="官方 J3 引脚表（仅 GND 使用，其余留空）"),
}

# GPIO → 网络（与固件 config.h 逐条核对）
GPIO_NET = {
    "12": "LCD_SCLK", "11": "LCD_MOSI", "10": "LCD_CS", "13": "LCD_DC",
    "14": "LCD_RST", "4": "MIC_SCK", "5": "MIC_WS", "6": "MIC_SD",
    "15": "SPK_BCLK", "16": "SPK_LRC", "17": "SPK_DIN",
    "8": "I2C_SDA", "9": "I2C_SCL", "18": "LAMP_IN",
}

# ---------------------------------------------------------------------------
# 3. 布局坐标（mm，原点左上，Y 向下；KiCad 同向）
#
#    正面并排方案（v2）：屏幕长边(60.3) ∥ 开发板长边(63.0)，同面朝上，左右并排。
#    连接器 ang 语义：0 = 焊盘沿 +Y 排布（竖排，1 脚在上）；270 = 沿 +X 排布（横排，1 脚在左）。
# ---------------------------------------------------------------------------
PLACEMENT = {
    # ---------- 正面（组件朝上） ----------
    "MOD_LCD":       dict(x=4.5,   y=16.0, layer="F", rot=0),   # 60.3×43 横屏，长边沿 X
    "J2":            dict(x=7.5,   y=28.61, layer="F", rot=0, ang=0),   # 1×8 竖排，屏幕左缘内侧 3mm
    "MOD_DEVKITC1":  dict(x=70.3,  y=12.0, layer="F", rot=0),   # 25.4×63，长边沿 Y（与屏幕长边垂直）
    "J1":            dict(x=71.57, y=16.83, layer="F", rot=0, ang=0),   # 1×22
    # 实物确认：J1 的 1 脚在天线端（向下编号）；J9 的 1 脚在 USB 端（向上编号）→ ang=180
    "J9":            dict(x=94.43, y=70.17, layer="F", rot=0, ang=180),  # 1×22，排距 22.86
    "MOD_INMP441":   dict(x=8.0,   y=64.0, layer="F", rot=0),   # 14×14，屏幕下方空带
    "J4":            dict(x=10.0,  y=64.65, layer="F", rot=0, ang=0),   # 1×6 竖排
    "J8":            dict(x=10.0,  y=90.0, layer="F", rot=0, ang=270),  # 1×4 横排（3V3 扩展）
    "J7":            dict(x=40.0,  y=90.0, layer="F", rot=0, ang=270),  # 1×3 横排（继电器）

    # ---------- 背面（组件朝下） ----------
    "MOD_AHT20":     dict(x=8.0,   y=40.0, layer="B", rot=0),   # 15.5×20，左侧偏上，远离功放热源
    "J3M":           dict(x=20.0,  y=46.19, layer="B", rot=0, ang=0),
    "MOD_MAX98357A": dict(x=44.0,  y=62.0, layer="B", rot=0),   # 15.5×21，靠近扬声器接口
    "J5":            dict(x=46.5,  y=64.88, layer="B", rot=0, ang=0),
    "R1":            dict(x=52.0,  y=87.0, layer="B", rot=0),   # GPIO18 10k 下拉，贴近 J7
    "C1":            dict(x=26.0,  y=84.0, layer="B", rot=0),   # 3V3 去耦 2×2
    "C2":            dict(x=30.0,  y=84.0, layer="B", rot=0),
    "C3":            dict(x=26.0,  y=88.0, layer="B", rot=0),
    "C4":            dict(x=30.0,  y=88.0, layer="B", rot=0),
}

# 安装孔：Ø3.2（M3），与 R5 圆角同心（孔心即圆角圆心），四角各一
# 定向连线：本轮无。扬声器直接接模块 OUT+/OUT− 端子，不经过载板。
TRACES = []

MOUNT_HOLES = [(CORNER_R, CORNER_R), (BOARD_W - CORNER_R, CORNER_R),
               (CORNER_R, BOARD_H - CORNER_R), (BOARD_W - CORNER_R, BOARD_H - CORNER_R)]

KEEPOUT_ANTENNA = (68.0, 0.0, BOARD_W, 28.0)
# USB 插拔区：开发板 USB 端外侧 13mm，不得布置高于 3mm 的器件，便于线缆插入。
KEEPOUT_USB = (68.0, 75.0, BOARD_W, BOARD_H)

PAD_D = 1.7          # 焊盘直径(mm)
PAD_DRILL = 1.0      # 钻孔(mm)
HOLE_D = 3.2         # 安装孔(mm)


# ---------------------------------------------------------------------------
# 3b. 几何工具（生成脚本与自检共用同一套公式，避免"图上一套、报告另一套"）
# ---------------------------------------------------------------------------
def conn_bbox(pl, n):
    """连接器本体+焊盘包围盒；ang=0 竖排、270 横排。"""
    length = (n - 1) * 2.54 + 2.54      # 本体长度（两端各留 1.27）
    ang = pl.get("ang", 0)
    if ang == 180:
        return (pl["x"] - 1.27, pl["y"] - length + 1.27, 2.54, length)
    if ang == 0:
        return (pl["x"] - 1.27, pl["y"] - 1.27, 2.54, length)
    return (pl["x"] - 1.27, pl["y"] - 1.27, length, 2.54)


def pad_positions(pl, n):
    """按 ang 展开焊盘中心坐标（与 KiCad 旋转约定一致）。"""
    ang = pl.get("ang", 0)
    out = []
    for i in range(n):
        d = i * 2.54
        if ang == 0:
            out.append((pl["x"], pl["y"] + d))
        elif ang == 270:
            out.append((pl["x"] + d, pl["y"]))
        elif ang == 180:
            out.append((pl["x"], pl["y"] - d))
        else:
            out.append((pl["x"] - d, pl["y"]))
    return out


def body_bbox(ref):
    pl = PLACEMENT[ref]
    m = MODULES[ref]
    return (pl["x"], pl["y"], m["L"], m["W"])


def bbox_of(ref):
    if ref in CONNECTORS:
        return conn_bbox(PLACEMENT[ref], len(CONNECTORS[ref]["pins"]))
    if ref.startswith("MOD_"):
        return body_bbox(ref)
    return (PLACEMENT[ref]["x"] - 1.0, PLACEMENT[ref]["y"] - 0.65, 2.0, 1.3)


def overlap(a, b, tol=0.0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return (ax + tol < bx + bw) and (bx + tol < ax + aw) and (ay + tol < by + bh) and (by + tol < ay + ah)


def gap_x(a, b):
    """a 在左、b 在右时的水平净空。"""
    return b[0] - (a[0] + a[2])


def gap_y(a, b):
    return b[1] - (a[1] + a[3])


def dist_point_seg(px, py, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

# ---------------------------------------------------------------------------
# 4. 生成：尺寸表
# ---------------------------------------------------------------------------
def write_dimensions(path):
    rows = []
    for key, m in MODULES.items():
        rows.append("| {} | {} | {} | {} | {} | {} | {} | {} |".format(
            key, m["desc"], m["L"], m["W"], m["H"],
            m["pitch"] if m["pitch"] else "—",
            m["pins_per_row"] if m["pins_per_row"] else "—",
            "待实测" if m["status"] == "measure" else ("待核对" if m["status"] == "confirm" else "已确认"),
        ))
    body = "\n".join(rows)
    md = f"""# 器件尺寸统计表（第一阶段）

> 只有标记 **已确认** 的尺寸可直接用于生产。**待实测** 为临时值，仅用于布局推演。
> 板框：{BOARD_W} × {BOARD_H} mm（硬限制 100×100 mm 未突破）

| 位号/型号 | 说明 | 长 L(mm) | 宽 W(mm) | 高 H(mm) | 针距(mm) | 针数 | 状态 |
|---|---|---|---|---|---|---|---|
{body}

## 数据来源明细

"""
    for key, m in MODULES.items():
        md += f"- **{key}**：{m['source']} → 状态：{'待实测' if m['status']=='measure' else '待核对' if m['status']=='confirm' else '已确认'}\n"

    md += """
## 待用户实测清单（按重要性排序）

| # | 需测量项 | 为什么关键 |
|---|---|---|
| 1 | ESP32-S3-DevKitC-1 外形长×宽、两排排母中心距（预期 25.4×63.0、22.86） | 决定开发板占位与 J1/J9 排母坐标，错 1mm 就插不进 |
| 2 | 2.4\" 屏幕模块外形、8 pin 排针在模块上的相对位置与朝向 | 决定屏幕能否覆盖背面模块，以及 J2 插座坐标 |
| 3 | 排母塑高（8.5 / 11 mm） | 直接决定屏幕背面可用净空（≈ 排母高 − 屏背器件高） |
| 4 | 屏幕背面最高点（排针焊点/元件） | 与背面模块叠加判断干涉 |
| 5 | AHT20 / INMP441 / MAX98357A 小板外形与针序 | 三块模块占位与插座方向 |
| 6 | 各模块排针是 2.54 单排还是双排、是否已焊 | 决定用排母还是排针，以及插入高度 |
"""
    open(path, "w", encoding="utf-8").write(md)
    return md


# ---------------------------------------------------------------------------
# 5. 生成：KiCad 封装（.kicad_mod）
# ---------------------------------------------------------------------------
def fp_pads_text(pins, pitch, layer="*.Cu", pad_w=1.7, drill=1.0, vertical=True):
    out = []
    for i, (num, _) in enumerate(pins):
        x = 0.0
        y = i * pitch
        out.append(
            f'    (pad "{num}" thru_hole oval (at {x:.3f} {y:.3f}) (size {pad_w} {pad_w}) '
            f'(drill {drill}) (layers "{layer}" "*.Mask") (uuid "{uuid.uuid4()}"))')
    return "\n".join(out)


def make_connector_mod(name, pins, pitch, body_l, body_w, mount="female"):
    """排母/排针封装：1 列竖排 pads + 丝印外框 + courtyard。"""
    n = len(pins)
    length = max(body_l, (n - 1) * pitch + 2.54)
    silk = [
        f'    (fp_rect (start {-body_w/2:.2f} {-1.27:.2f}) (end {body_w/2:.2f} {length-1.27:.2f}) '
        f'(stroke (width 0.12) (type default)) (fill (type none)) (layer "F.SilkS") (uuid "{uuid.uuid4()}"))',
        f'    (fp_rect (start {-body_w/2-0.25:.2f} {-1.52:.2f}) (end {body_w/2+0.25:.2f} {length-1.02:.2f}) '
        f'(stroke (width 0.05) (type default)) (fill (type none)) (layer "F.CrtYd") (uuid "{uuid.uuid4()}"))',
    ]
    # 1 脚标记
    silk.append(f'    (fp_circle (center {-body_w/2-0.9:.2f} {-0.6:.2f}) (end {-body_w/2-0.4:.2f} {-0.6:.2f}) '
                f'(stroke (width 0.15) (type default)) (fill (type none)) (layer "F.SilkS") (uuid "{uuid.uuid4()}"))')
    txt = f'''(footprint "{name}"
  (version 20221018)
  (generator "eliyahand")
  (layer "F.Cu")
  (descr "{mount} 1x{n} pitch {pitch}mm")
  (attr through_hole)
  (fp_text reference "REF**" (at 0 -2.54) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (fp_text value "{name}" (at 0 {length+0.5:.2f}) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
{chr(10).join(silk)}
{fp_pads_text(pins, pitch)}
)
'''
    return txt


def make_module_outline_mod(name, L, W, label):
    """纯机械轮廓（无焊盘）：丝印 + courtyard，用于干涉检查。"""
    return f'''(footprint "{name}"
  (version 20221018)
  (generator "eliyahand")
  (layer "F.Cu")
  (descr "mechanical outline only - NOT a real footprint: {label}")
  (attr exclude_from_pos_files exclude_from_bom)
  (fp_text reference "MECH**" (at {L/2:.2f} {-1.0:.2f}) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (fp_text value "{label}" (at {L/2:.2f} {W+1.0:.2f}) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (fp_rect (start 0 0) (end {L:.2f} {W:.2f}) (stroke (width 0.15) (type dash)) (fill (type none)) (layer "F.SilkS") (uuid "{uuid.uuid4()}"))
  (fp_rect (start -0.5 -0.5) (end {L+0.5:.2f} {W+0.5:.2f}) (stroke (width 0.05) (type default)) (fill (type none)) (layer "F.CrtYd") (uuid "{uuid.uuid4()}"))
)
'''


def make_passive_mod(name, L, W):
    """0805 两脚贴片封装（仅用于占位）。"""
    return f'''(footprint "{name}"
  (version 20221018)
  (generator "eliyahand")
  (layer "F.Cu")
  (descr "0805 passive placeholder")
  (attr smd)
  (fp_text reference "REF**" (at 0 -1.5) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))
  (fp_text value "{name}" (at 0 1.6) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))
  (fp_rect (start {-W/2:.2f} {-L/2:.2f}) (end {W/2:.2f} {L/2:.2f}) (stroke (width 0.1) (type default)) (fill (type none)) (layer "F.SilkS") (uuid "{uuid.uuid4()}"))
  (pad "1" smd roundrect (at {-0.9:.2f} 0) (size 1.0 1.3) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.25) (uuid "{uuid.uuid4()}"))
  (pad "2" smd roundrect (at {0.9:.2f} 0) (size 1.0 1.3) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.25) (uuid "{uuid.uuid4()}"))
)
'''


def gen_footprints(outdir):
    os.makedirs(outdir, exist_ok=True)
    made = []
    # 连接器
    for ref, c in CONNECTORS.items():
        n = len(c["pins"])
        m = MODULES[c["mod"]]
        name = f"Conn_1x{n:02d}_P2.54mm"
        body_w = 2.54
        body_l = (n - 1) * m["pitch"] + 2.54
        p = os.path.join(outdir, name + ".kicad_mod")
        if not os.path.exists(p):
            open(p, "w", encoding="utf-8").write(
                make_connector_mod(f"carrier:{name}", c["pins"], 2.54, body_l, body_w))
            made.append(name)
    # 机械轮廓
    for key in ("MOD_LCD", "MOD_DEVKITC1", "MOD_AHT20", "MOD_INMP441", "MOD_MAX98357A"):
        m = MODULES[key]
        name = f"MECH_{key}"
        p = os.path.join(outdir, name + ".kicad_mod")
        open(p, "w", encoding="utf-8").write(
            make_module_outline_mod(f"carrier:{name}", m["L"], m["W"], m["desc"]))
        made.append(name)
    # 无源件
    for key, nm in (("R_0805", "R_0805_2012Metric"), ("C_0805", "C_0805_2012Metric")):
        m = MODULES[key]
        open(os.path.join(outdir, nm + ".kicad_mod"), "w", encoding="utf-8").write(
            make_passive_mod(f"carrier:{nm}", m["L"], m["W"]))
        made.append(nm)
    return made


# ---------------------------------------------------------------------------
# 6. 生成：PCB
# ---------------------------------------------------------------------------
def net_table():
    """按实际使用的网络生成编号：只包含连接器/无源件真正用到的网络。

    这样删掉的网络（例如已取消的 SPK_P/SPK_N）不会在 PCB 里留下空网络。
    """
    used = set()
    for c in CONNECTORS.values():
        for _, sig in c["pins"]:
            n = pin_net(sig)
            if n:
                used.add(n)
    used |= {"3V3", "GND", "LAMP_IN"}          # 无源件用到的网络
    order = ["GND", "3V3", "LCD_SCLK", "LCD_MOSI", "LCD_CS", "LCD_DC", "LCD_RST",
             "MIC_SCK", "MIC_WS", "MIC_SD", "SPK_BCLK", "SPK_LRC", "SPK_DIN",
             "I2C_SDA", "I2C_SCL", "LAMP_IN"]
    seq = [n for n in order if n in used] + sorted(used - set(order))
    return {n: i + 1 for i, n in enumerate(seq)}


def pin_net(conn_pin_name):
    """把连接器上写的名字（可能是 GPIO 号、电源名、网络名）映射到网络名。"""
    s = conn_pin_name
    if s in ("", None):
        return None
    if s == "GND" or s.startswith("GND"):
        return "GND"
    if s in ("3V3", "5V"):
        return "3V3" if s == "3V3" else None
    if s in ("RST", "TX", "RX"):
        return None
    if s.isdigit():
        return GPIO_NET.get(s)
    return s


def gen_pcb(path, nets):
    fps = []
    for ref, pl in PLACEMENT.items():
        layer = pl["layer"]
        kicad_layer = "F.Cu" if layer == "F" else "B.Cu"
        x, y, rot = pl["x"], pl["y"], pl["rot"]

        if ref in CONNECTORS:
            c = CONNECTORS[ref]
            n = len(c["pins"])
            fname = f"carrier:Conn_1x{n:02d}_P2.54mm"
            pads = []
            for i, (num, sig) in enumerate(c["pins"]):
                net = pin_net(sig)
                net_id = nets.get(net, 0) if net else 0
                net_txt = f' (net {net_id} "{net}")' if net else ""
                pads.append(
                    f'    (pad "{num}" thru_hole oval (at 0 {i*2.54:.3f}) (size 1.7 1.7) (drill 1.0) '
                    f'(layers "*.Cu" "*.Mask"){net_txt} (uuid "{uuid.uuid4()}"))')
            body_l = (n - 1) * 2.54 + 2.54
            ang = pl.get("ang", 0)
            fp = f'''  (footprint "{fname}" (layer "{kicad_layer}") (at {x:.3f} {y:.3f} {ang})
    (uuid "{uuid.uuid4()}")
    (attr through_hole)
    (fp_text reference "{ref}" (at 0 -2.2 {rot}) (layer "{"F.SilkS" if layer=="F" else "B.SilkS"}")
      (effects (font (size 1 1) (thickness 0.15)){" (justify mirror)" if layer=="B" else ""}))
    (fp_text value "{c['mod']}" (at 0 {body_l:.2f} {rot}) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12)){" (justify mirror)" if layer=="B" else ""}))
    (fp_rect (start -1.27 -1.27) (end 1.27 {body_l-1.27:.2f}) (stroke (width 0.12) (type default)) (fill (type none)) (layer "{"F.SilkS" if layer=="F" else "B.SilkS"}") (uuid "{uuid.uuid4()}"))
{chr(10).join(pads)}
  )'''
            fps.append(fp)

        elif ref.startswith("MOD_"):
            m = MODULES[ref]
            fp = f'''  (footprint "carrier:MECH_{ref}" (layer "{kicad_layer}") (at {x:.3f} {y:.3f} {rot})
    (uuid "{uuid.uuid4()}")
    (attr exclude_from_pos_files exclude_from_bom)
    (fp_text reference "{ref}" (at 0 -1.2 {rot}) (layer "{"F.SilkS" if layer=="F" else "B.SilkS"}")
      (effects (font (size 1 1) (thickness 0.15)){" (justify mirror)" if layer=="B" else ""}))
    (fp_rect (start 0 0) (end {m["L"]:.2f} {m["W"]:.2f}) (stroke (width 0.15) (type dash)) (fill (type none)) (layer "{"F.SilkS" if layer=="F" else "B.SilkS"}") (uuid "{uuid.uuid4()}"))
  )'''
            fps.append(fp)

        else:  # 无源件
            ref_net = {"R1": ("1", "LAMP_IN", "2", "GND"),
                       "C1": ("1", "3V3", "2", "GND"), "C2": ("1", "3V3", "2", "GND"),
                       "C3": ("1", "3V3", "2", "GND"), "C4": ("1", "3V3", "2", "GND")}[ref]
            pads = []
            for i in (0, 2):
                num, nt = ref_net[i], ref_net[i + 1]
                pads.append(f'    (pad "{num}" smd roundrect (at {-0.9 if i==0 else 0.9:.2f} 0) (size 1.0 1.3) '
                            f'(layers "{"F.Cu" if layer=="F" else "B.Cu"}" "{"F.Paste" if layer=="F" else "B.Paste"}" "{"F.Mask" if layer=="F" else "B.Mask"}") '
                            f'(roundrect_rratio 0.25) (net {nets[nt]} "{nt}") (uuid "{uuid.uuid4()}"))')
            fp = f'''  (footprint "carrier:{'R_0805_2012Metric' if ref.startswith('R') else 'C_0805_2012Metric'}" (layer "{kicad_layer}") (at {x:.3f} {y:.3f} {rot})
    (uuid "{uuid.uuid4()}")
    (attr smd)
    (fp_text reference "{ref}" (at 0 -1.4 {rot}) (layer "{"F.SilkS" if layer=="F" else "B.SilkS"}") (effects (font (size 0.8 0.8) (thickness 0.12)){" (justify mirror)" if layer=="B" else ""}))
{chr(10).join(pads)}
  )'''
            fps.append(fp)

    # 安装孔
    for i, (hx, hy) in enumerate(MOUNT_HOLES, 1):
        fps.append(f'''  (footprint "carrier:MountingHole_3.2mm_M3" (layer "F.Cu") (at {hx:.3f} {hy:.3f})
    (uuid "{uuid.uuid4()}")
    (attr exclude_from_pos_files)
    (fp_text reference "H{i}" (at 0 -2.2) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
    (pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask") (uuid "{uuid.uuid4()}"))
  )''')

    # 板框：圆角矩形（4 段直边 + 4 段 R5 圆弧），真实几何写入 Edge.Cuts
    R = CORNER_R
    k = R - R / (2 ** 0.5)          # 圆弧中点相对角点的内缩量（45°）
    edge = [
        f'  (gr_line (start {R} 0) (end {BOARD_W - R} 0) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{uuid.uuid4()}"))',
        f'  (gr_arc (start {R} 0) (mid {k:.4f} {k:.4f}) (end 0 {R}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{uuid.uuid4()}"))',
        f'  (gr_line (start 0 {R}) (end 0 {BOARD_H - R}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{uuid.uuid4()}"))',
        f'  (gr_arc (start 0 {BOARD_H - R}) (mid {k:.4f} {BOARD_H - k:.4f}) (end {R} {BOARD_H}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{uuid.uuid4()}"))',
        f'  (gr_line (start {R} {BOARD_H}) (end {BOARD_W - R} {BOARD_H}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{uuid.uuid4()}"))',
        f'  (gr_arc (start {BOARD_W - R} {BOARD_H}) (mid {BOARD_W - k:.4f} {BOARD_H - k:.4f}) (end {BOARD_W} {BOARD_H - R}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{uuid.uuid4()}"))',
        f'  (gr_line (start {BOARD_W} {BOARD_H - R}) (end {BOARD_W} {R}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{uuid.uuid4()}"))',
        f'  (gr_arc (start {BOARD_W} {R}) (mid {BOARD_W - k:.4f} {k:.4f}) (end {BOARD_W - R} 0) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{uuid.uuid4()}"))',
    ]
    net_defs = ['  (net 0 "")'] + [f'  (net {i} "{n}")' for n, i in nets.items()]

    seg = []
    for t in TRACES:
        nid = nets[t["net"]]
        for a, b in zip(t["pts"], t["pts"][1:]):
            seg.append(f'  (segment (start {a[0]:.3f} {a[1]:.3f}) (end {b[0]:.3f} {b[1]:.3f}) '
                       f'(width {t["width"]}) (layer "{t["layer"]}.Cu") (net {nid}) (uuid "{uuid.uuid4()}"))')

    pcb = f'''(kicad_pcb (version 20221018) (generator pcbnew)

  (general
    (thickness {THICKNESS})
  )

  (paper "A4")

  (layers
    (0 "F.Cu" signal)
    (31 "B.Cu" signal)
    (36 "B.SilkS" user "B.Silkscreen")
    (37 "F.SilkS" user "F.Silkscreen")
    (44 "Edge.Cuts" user)
    (46 "B.CrtYd" user "B.Courtyard")
    (47 "F.CrtYd" user "F.Courtyard")
  )

  (setup
    (pad_to_mask_clearance 0)
  )

{chr(10).join(net_defs)}

{chr(10).join(fps)}

{chr(10).join(seg)}

{chr(10).join(edge)}
)
'''
    open(path, "w", encoding="utf-8").write(pcb)


# ---------------------------------------------------------------------------
# 7. 生成：原理图（简化：符号 + 短线 + 全局标签，全部自动布局）
# ---------------------------------------------------------------------------
def gen_schematic(path):
    """每个连接器一个符号块，引脚端点拉短线接全局网络标签。
    注意：为自动生成，未做美观排版；导入后需人工整理走线外观。"""
    blocks = []
    libs = set()
    y_cursor = 30.0
    for ref, c in CONNECTORS.items():
        n = len(c["pins"])
        name = f"Conn_1x{n:02d}"
        libs.add(name)
        x = 40.0
        y = y_cursor
        pin_inst = "\n".join(
            f'    (pin "{num}" (uuid "{uuid.uuid4()}"))' for num, _ in c["pins"])
        props = f'''    (property "Reference" "{ref}" (at {x-2.54:.2f} {y-3.0:.2f} 0)
      (effects (font (size 1.27 1.27)) (justify left)))
    (property "Value" "{c['mod']}" (at {x-2.54:.2f} {y-1.0:.2f} 0)
      (effects (font (size 1.27 1.27)) (justify left)))
    (property "Footprint" "carrier:Conn_1x{n:02d}_P2.54mm" (at {x:.2f} {y:.2f} 0)
      (effects (font (size 1.27 1.27)) hide))'''
        blocks.append(f'''  (symbol (lib_id "carrier:{name}") (at {x:.2f} {y:.2f} 0) (unit 1)
    (in_bom yes) (on_board yes) (dnp no)
    (uuid "{uuid.uuid4()}")
{props}
{pin_inst}
  )''')
        # 短线 + 全局标签
        for i, (num, sig) in enumerate(c["pins"]):
            net = pin_net(sig)
            if not net:
                continue
            py = y - i * 2.54
            blocks.append(f'''  (wire (pts (xy {x:.2f} {py:.2f}) (xy {x-7.62:.2f} {py:.2f}))
    (stroke (width 0) (type default)) (uuid "{uuid.uuid4()}"))''')
            blocks.append(f'''  (global_label "{net}" (shape input) (at {x-7.62:.2f} {py:.2f} 180)
    (effects (font (size 1.27 1.27)) (justify right)) (uuid "{uuid.uuid4()}"))''')
        y_cursor += (n * 2.54) + 15.0

    lib_symbols = []
    for name in sorted(libs):
        n = int(name.split("x")[1])
        pins = "\n".join(
            f'''      (pin passive line (at 0 {-i*2.54:.2f} 0) (length 2.54)
        (name "Pin_{i+1}" (effects (font (size 1.27 1.27))))
        (number "{i+1}" (effects (font (size 1.27 1.27)))))'''
            for i in range(n))
        lib_symbols.append(f'''    (symbol "carrier:{name}" (pin_names (offset 1.016) hide) (in_bom yes) (on_board yes)
      (property "Reference" "J" (at 0 2.54 0) (effects (font (size 1.27 1.27))))
      (property "Value" "{name}" (at 0 -2.54 0) (effects (font (size 1.27 1.27))))
      (symbol "{name}_1_1"
        (rectangle (start 2.54 1.27) (end 10.16 {-(n-1)*2.54-1.27:.2f})
          (stroke (width 0.254) (type default)) (fill (type background)))
{pins}
      )
    )''')

    sch = f'''(kicad_sch (version 20230121) (generator eeschema)

  (uuid "{uuid.uuid4()}")

  (paper "A2")

  (title_block
    (title "Eliya's Mind Carrier Board")
    (rev "P1-draft")
    (comment 1 "Auto-generated draft. Mechanical dimensions marked TBD must be measured.")
  )

  (lib_symbols
{chr(10).join(lib_symbols)}
  )

{chr(10).join(blocks)}

  (sheet_instances
    (path "/" (page "1"))
  )
)
'''
    open(path, "w", encoding="utf-8").write(sch)


# ---------------------------------------------------------------------------
# 8. 生成：工程文件 / CSV
# ---------------------------------------------------------------------------
def gen_project(path):
    pro = {
        "meta": {"filename": f"{PROJ}.kicad_pro", "version": 1},
        "boards": [],
        "sheets": [],
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
    }
    open(path, "w", encoding="utf-8").write(json.dumps(pro, indent=2))


def gen_csv(outdir):
    # 网表（按网络聚合）
    agg = {}
    for ref, c in CONNECTORS.items():
        for num, sig in c["pins"]:
            net = pin_net(sig)
            if net:
                agg.setdefault(net, []).append(f"{ref}.{num}")
    rows = ["net,connected_pins"]
    for net in sorted(agg):
        rows.append(f'{net},"{" ".join(agg[net])}"')
    open(os.path.join(outdir, "Netlist.csv"), "w", encoding="utf-8").write("\n".join(rows) + "\n")

    # BOM
    bom = ["ref,value,package,qty,note"]
    seen = {}
    for ref, c in CONNECTORS.items():
        n = len(c["pins"])
        key = f"Conn_1x{n:02d}_P2.54mm"
        seen.setdefault(key, []).append(ref)
    for key, refs in seen.items():
        bom.append(f'"{key}","1x{key.split("x")[1].split("_")[0]} female header","THT,2.54mm",{len(refs)},"{" ".join(refs)}"')
    bom.append('"R1","10k","0805",1,"GPIO18 下拉（是否安装待定）"')
    for i in range(1, 5):
        bom.append(f'"C{i}","100nF","0805",1,"3V3 去耦"')
    open(os.path.join(outdir, "BOM.csv"), "w", encoding="utf-8").write("\n".join(bom) + "\n")

    # 坐标表
    rows = ["ref,x_mm,y_mm,layer,angle_deg,note"]
    for ref, p in PLACEMENT.items():
        ang = p.get("ang", 0)
        note = {0: "竖排/1脚在上" if ref in CONNECTORS else "", 270: "横排/1脚在左"}.get(ang, "")
        rows.append(f'{ref},{p["x"]:.3f},{p["y"]:.3f},{"top" if p["layer"]=="F" else "bottom"},{ang},{note}')
    open(os.path.join(outdir, "Placement.csv"), "w", encoding="utf-8").write("\n".join(rows) + "\n")


# ---------------------------------------------------------------------------
# 9. 自检：板框、重叠、未连通
# ---------------------------------------------------------------------------
def self_check():
    """几何自检（不是 DRC）：返回 (issues, checks, extra)。

    checks  : [(检查项, 实测值, 要求, 结论)]  —— 直接进报告表格
    extra   : 供报告附加的明细（边距表、跨面投影、钻孔最小间距等）
    """
    issues = []
    checks = []

    def add(item, measured, required, ok):
        checks.append((item, measured, required, "通过" if ok else "**不通过**"))
        if not ok:
            issues.append(f"{item}：{measured}（要求 {required}）")

    boxes = {ref: bbox_of(ref) for ref in PLACEMENT}
    layers = {ref: pl["layer"] for ref, pl in PLACEMENT.items()}

    # ---------------- 1. 板框 ----------------
    add("板框尺寸", f"{BOARD_W:.1f} × {BOARD_H:.1f} mm", "≤ 100 × 100 mm",
        BOARD_W <= 100.0 and BOARD_H <= 100.0)

    # ---------------- 2. 板边距 ----------------
    margins = []
    edge_bad = []
    for ref, (x, y, w, h) in boxes.items():
        m = min(x, y, BOARD_W - (x + w), BOARD_H - (y + h))
        margins.append((ref, x, y, w, h, m))
        if m < 2.0:
            edge_bad.append(f"{ref}（{m:.2f}mm）")
    add("器件到板边最小距离", f"{min(m[5] for m in margins):.2f} mm", "≥ 2.0 mm（V-CUT/铣边安全）",
        not edge_bad)

    # ---------------- 3. 同层重叠 ----------------
    allowed = {("MOD_LCD", "J2"), ("MOD_AHT20", "J3M"), ("MOD_INMP441", "J4"),
               ("MOD_MAX98357A", "J5"), ("MOD_DEVKITC1", "J1"), ("MOD_DEVKITC1", "J9")}
    overlaps = []
    keys = list(boxes)
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            a, b = keys[i], keys[j]
            if layers[a] != layers[b]:
                continue
            if (a, b) in allowed or (b, a) in allowed:
                continue
            if overlap(boxes[a], boxes[b]):
                overlaps.append(f"{a} × {b}")
    add("同层器件重叠", "无" if not overlaps else "、".join(overlaps), "0 处", not overlaps)

    # ---------------- 4. 屏幕 ↔ 开发板 并排净空 ----------------
    scr, dev = boxes["MOD_LCD"], boxes["MOD_DEVKITC1"]
    ch = gap_x(scr, dev)
    add("屏幕右缘 ↔ 开发板左缘（走线通道）", f"{ch:.2f} mm",
        "≥ 3.0 mm（courtyard 0.5×2 + 走线）", ch >= 3.0)

    # 朝向：本轮不要求长边平行，而是要"长边互相垂直、并排、同面"
    lcd_long_x = MODULES["MOD_LCD"]["L"] > MODULES["MOD_LCD"]["W"]
    dev_long_x = MODULES["MOD_DEVKITC1"]["L"] > MODULES["MOD_DEVKITC1"]["W"]
    add("屏幕/开发板长边方向",
        f"屏 {'X' if lcd_long_x else 'Y'} 向 / 板 {'X' if dev_long_x else 'Y'} 向 → 互相垂直",
        "错向并排（长边垂直），不强制平行", lcd_long_x != dev_long_x)

    side_by_side = (scr[0] + scr[2] <= dev[0]) or (dev[0] + dev[2] <= scr[0])
    y_ov = min(scr[1] + scr[3], dev[1] + dev[3]) - max(scr[1], dev[1])
    add("两件并排关系", f"X 向分离 {ch:.2f} mm，Y 向重叠 {y_ov:.1f} mm",
        "X 向不重叠、Y 向有重叠、同层（同面朝上）",
        side_by_side and y_ov > 0 and layers["MOD_LCD"] == layers["MOD_DEVKITC1"])

    # ---------------- 5. 开发板排母几何 ----------------
    j1 = PLACEMENT["J1"]; j9 = PLACEMENT["J9"]
    row_gap = abs(j9["x"] - j1["x"])
    add("J1↔J9 排距", f"{row_gap:.2f} mm", f"= {MODULES['MOD_DEVKITC1']['row_gap']:.2f} mm",
        abs(row_gap - MODULES["MOD_DEVKITC1"]["row_gap"]) < 0.01)
    span = 21 * 2.54
    add("J1 焊盘跨度 vs 开发板长度", f"{span:.2f} / {MODULES['MOD_DEVKITC1']['W']:.1f} mm",
        "焊盘跨度 < 板长，两端各留 ≥4 mm",
        span < MODULES["MOD_DEVKITC1"]["W"] and (MODULES["MOD_DEVKITC1"]["W"] - span) / 2 >= 4.0)

    # ---------------- 6. 屏幕插座在屏幕左缘内侧 ----------------
    j2 = bbox_of("J2")
    inset = j2[0] - scr[0]
    add("屏幕插座 J2 距屏幕左缘", f"焊盘中心 {PLACEMENT['J2']['x'] - scr[0]:.2f} mm / 本体内缩 {inset:.2f} mm",
        "焊盘内缩 ≤ 5 mm 且完全在屏幕投影内",
        0.0 < inset <= 5.0 and j2[1] >= scr[1] and j2[1] + j2[3] <= scr[1] + scr[3])

    # ---------------- 7. 天线净空区 ----------------
    ant_bad = []
    for ref in boxes:
        if ref in ("MOD_DEVKITC1", "J1", "J9"):
            continue
        if overlap(boxes[ref], KEEPOUT_ANTENNA):
            ant_bad.append(ref)
    add(f"天线投影区({KEEPOUT_ANTENNA[0]:.0f}..{KEEPOUT_ANTENNA[2]:.0f}, "
        f"{KEEPOUT_ANTENNA[1]:.0f}..{KEEPOUT_ANTENNA[3]:.0f})内其他器件",
        "无" if not ant_bad else "、".join(ant_bad),
        "0 个（该区仅允许 J1/J9 焊盘与扇出，禁铺铜）", not ant_bad)

    # ---------------- 8. USB 插拔区 ----------------
    usb_bad = []
    for ref in boxes:
        if ref in ("MOD_DEVKITC1", "J1", "J9"):
            continue
        if ref.startswith("MOD_") and overlap(boxes[ref], KEEPOUT_USB):
            usb_bad.append(ref)
    add(f"USB 插拔区({KEEPOUT_USB[0]:.0f}..{KEEPOUT_USB[2]:.0f}, "
        f"{KEEPOUT_USB[1]:.0f}..{KEEPOUT_USB[3]:.0f})内模块",
        "无" if not usb_bad else "、".join(usb_bad),
        f"0 个（保证 {KEEPOUT_USB[3] - KEEPOUT_USB[1]:.0f}mm 线缆插入空间）", not usb_bad)

    # ---------------- 9. 安装孔 ----------------
    pads = []
    for ref, c in CONNECTORS.items():
        for i, (x, y) in enumerate(pad_positions(PLACEMENT[ref], len(c["pins"]))):
            pads.append((ref, i + 1, x, y))

    hole_rows = []
    hole_bad = []
    for hx, hy in MOUNT_HOLES:
        best, who = 1e9, "-"
        for ref, num, px, py in pads:
            d = math.hypot(px - hx, py - hy) - PAD_D / 2 - HOLE_D / 2
            if d < best:
                best, who = d, f"{ref}.{num}"
        inside = [r for r, b in boxes.items()
                  if b[0] < hx < b[0] + b[2] and b[1] < hy < b[1] + b[3]]
        hole_rows.append((hx, hy, best, who, "、".join(inside) or "—"))
        if best < 1.0:
            hole_bad.append(f"({hx:.0f},{hy:.0f}) 距 {who} 仅 {best:.2f}mm")
    add("安装孔 ↔ 最近焊盘（孔边距）", f"{min(r[2] for r in hole_rows):.2f} mm", "≥ 1.0 mm", not hole_bad)

    # ---------------- 9b. 圆角区净空（R 角不得切到器件） ----------------
    def arc_gap(px, py):
        """点到板框（含圆角）的最小距离，负数=出界。"""
        d = min(px, py, BOARD_W - px, BOARD_H - py)
        for cx, cy in ((CORNER_R, CORNER_R), (BOARD_W - CORNER_R, CORNER_R),
                       (CORNER_R, BOARD_H - CORNER_R), (BOARD_W - CORNER_R, BOARD_H - CORNER_R)):
            inx = (px < CORNER_R) if cx == CORNER_R else (px > BOARD_W - CORNER_R)
            iny = (py < CORNER_R) if cy == CORNER_R else (py > BOARD_H - CORNER_R)
            if inx and iny:
                d = min(d, CORNER_R - math.hypot(px - cx, py - cy))
        return d

    worst_corner, worst_ref = 1e9, "-"
    for ref, (x, y, w, h) in boxes.items():
        for px, py in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)):
            g = arc_gap(px, py)
            if g < worst_corner:
                worst_corner, worst_ref = g, ref
    add("R5 圆角区净空（器件外框到板框）", f"{worst_corner:.2f} mm（{worst_ref}）",
        "≥ 0.50 mm（R 角不得切入器件）", worst_corner >= 0.5)

    # 四角安装孔与圆角同心
    hole_r = min(min(abs(hx - cx) + abs(hy - cy) for hx, hy in MOUNT_HOLES)
                 for cx, cy in ((CORNER_R, CORNER_R), (BOARD_W - CORNER_R, CORNER_R),
                                (CORNER_R, BOARD_H - CORNER_R),
                                (BOARD_W - CORNER_R, BOARD_H - CORNER_R)))
    add("安装孔与 R5 圆角同心度", f"偏差 {hole_r:.2f} mm（孔心 = 圆心）", "同心（≤0.5 mm）", hole_r <= 0.5)

    # 支柱/螺头是否被圆角切掉（支柱 Ø6、M3 螺头 Ø5.8，均以孔心为圆心）
    post_r, head_r = 3.0, 2.9
    add("支柱/螺头与 R5 圆角", f"柱 Ø6 外缘距圆角边 {CORNER_R - post_r:.1f} mm，"
        f"螺头 Ø5.8 外缘距边 {CORNER_R - head_r:.1f} mm",
        "支柱与螺头完全落在圆角内（≥0.5 mm）",
        CORNER_R - post_r >= 0.5 and CORNER_R - head_r >= 0.5)

    # ---------------- 9c. 背面机械（支撑柱） ----------------
    back_h = [MODULES[r]["H"] for r in ("MOD_AHT20", "MOD_MAX98357A")]
    max_back = max(back_h)
    clearance = STANDOFF_H - max_back
    add("支撑柱高度 vs 背面最高模块", f"柱 {STANDOFF_H:.1f} mm / 模块 {max_back:.1f} mm → 离地 {clearance:.1f} mm",
        "离地 2–3 mm（背面模块不触桌面）", 2.0 <= clearance <= 3.5)

    # ---------------- 9d. 板面利用率 ----------------
    used = 0.0
    for ref, m in MODULES.items():
        if ref.startswith("MOD_"):
            used += m["L"] * m["W"]
    add("主要模块占板面积比", f"{used:.0f} / {BOARD_W*BOARD_H:.0f} mm² = {used/(BOARD_W*BOARD_H)*100:.0f}%",
        "信息项（剩余空间用于 USB/线缆/散热）", True)

    # ---------------- 10. 钻孔最小间距（孔壁到孔壁） ----------------
    drills = [(x, y, PAD_DRILL) for _, _, x, y in pads] + [(x, y, HOLE_D) for x, y in MOUNT_HOLES]
    best_d, pair = 1e9, ("-", "-")
    for i in range(len(drills)):
        for j in range(i + 1, len(drills)):
            d = math.hypot(drills[i][0] - drills[j][0], drills[i][1] - drills[j][1]) \
                - drills[i][2] / 2 - drills[j][2] / 2
            if d < best_d:
                best_d = d
    add("最小孔壁间距", f"{best_d:.2f} mm", "≥ 0.30 mm（2 层板常规工艺）", best_d >= 0.30)

    # ---------------- 10b. 定向连线 vs 异网焊盘（分层、含 SMD 无源件） ----------------
    # 焊盘表：(ref, num, net, x, y, 该焊盘存在的层集合)
    pad_all = []
    for ref, c in CONNECTORS.items():
        for i, (num, sig) in enumerate(c["pins"]):
            px, py = pad_positions(PLACEMENT[ref], len(c["pins"]))[i]
            pad_all.append((ref, num, pin_net(sig), px, py, {"F", "B"}))   # 全部为 THT
    for ref, net in (("R1", "LAMP_IN"), ("C1", "3V3"), ("C2", "3V3"), ("C3", "3V3"), ("C4", "3V3")):
        pl = PLACEMENT[ref]
        lay = pl["layer"]
        other = "GND"
        for num, dx, nt in (("1", -0.9, net), ("2", 0.9, other)):
            pad_all.append((ref, num, nt, pl["x"] + dx, pl["y"], {lay}))

    if TRACES:
        worst_t = (1e9, "-")
        for t in TRACES:
            for a, b in zip(t["pts"], t["pts"][1:]):
                for ref, num, net, px, py, lays in pad_all:
                    if net == t["net"] or t["layer"] not in lays:
                        continue
                    d = dist_point_seg(px, py, a, b) - PAD_D / 2 - t["width"] / 2
                    if d < worst_t[0]:
                        worst_t = (d, f"{t['net']}({t['layer']}) ↔ {ref}.{num}")
        add("定向连线 ↔ 同层异网焊盘间距", f"{worst_t[0]:.2f} mm（{worst_t[1]}）",
            "≥ 0.20 mm（含 SMD 无源件）", worst_t[0] >= 0.20)
    else:
        add("布线线段数（本轮）", "0 段（未布线）", "信息项：扬声器不经载板", True)

    # 功放供电/音频：J5 七脚的网络必须与固件定义一致
    want = {"1": "3V3", "2": "GND", "3": "3V3", "4": None,
            "5": "SPK_DIN", "6": "SPK_BCLK", "7": "SPK_LRC"}
    got = {num: pin_net(sig) for num, sig in CONNECTORS["J5"]["pins"]}
    add("J5（功放）引脚网络", " ".join(f"{k}={v or 'NC'}" for k, v in got.items()),
        "VIN/SD=3V3, GND=GND, GAIN=NC, DIN/BCLK/LRC=对应信号", got == want)

    # ---------------- 11. 跨面投影（焊点 ↔ 对面器件本体） ----------------
    cross = []
    for ref, num, px, py in pads:
        for mref in (r for r in boxes if r.startswith("MOD_")):
            if layers[mref] == layers[ref]:
                continue
            x, y, w, h = boxes[mref]
            if x < px < x + w and y < py < y + h:
                cross.append(f"{ref}.{num}→{mref}")
    add("跨面焊点落在对面器件投影内", f"{len(cross)} 处",
        "允许但需排母塑高 ≥ 8.5mm（焊点凸起 ~1.5mm）", True)

    # ---------------- 12. 连接器朝向一致性 ----------------
    sockets = ["J2", "J4", "J3M", "J5"]
    angs = {r: PLACEMENT[r].get("ang", 0) for r in sockets}
    add("模块插座朝向（1 脚方向）", "全部 0°（1 脚在上，竖排）" if set(angs.values()) == {0} else str(angs),
        "屏幕/开发板/麦克风三块朝向一致", set(angs.values()) == {0})

    extra = dict(margins=margins, holes=hole_rows, cross=cross, pads=len(pads),
                 channel=ch, y_ov=y_ov)
    return issues, checks, extra


def main():
    os.makedirs(ROOT, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "fp-lib"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)

    gen_footprints(os.path.join(ROOT, "fp-lib"))
    nets = net_table()
    gen_pcb(os.path.join(ROOT, f"{PROJ}.kicad_pcb"), nets)
    gen_schematic(os.path.join(ROOT, f"{PROJ}.kicad_sch"))
    gen_project(os.path.join(ROOT, f"{PROJ}.kicad_pro"))
    gen_csv(os.path.join(ROOT, "docs"))
    write_dimensions(os.path.join(ROOT, "docs", "Dimensions.md"))

    issues, checks, extra = self_check()
    rep = ["# 布局自检报告（几何脚本，非 KiCad/嘉立创 DRC）", "",
           f"- 板框：**{BOARD_W} × {BOARD_H} mm**（硬限制 100×100，占用 {BOARD_W*BOARD_H/100:.0f}%）",
           f"- 位号数：{len(PLACEMENT)}；THT 焊盘 {extra['pads']} 个",
           f"- 结论：**{'全部通过' if not issues else str(len(issues)) + ' 项不通过'}**", "",
           "## 一、逐项检查", "",
           "| # | 检查项 | 实测值 | 要求 | 结论 |",
           "|---|---|---|---|---|"]
    for i, (item, measured, required, verdict) in enumerate(checks, 1):
        rep.append(f"| {i} | {item} | {measured} | {required} | {verdict} |")

    rep += ["", "## 二、器件边距明细", "",
            "| 位号 | X | Y | 宽 | 高 | 到最近板边 |", "|---|---|---|---|---|---|"]
    for ref, x, y, w, h, m in extra["margins"]:
        rep.append(f"| {ref} | {x:.2f} | {y:.2f} | {w:.2f} | {h:.2f} | {m:.2f} |")

    rep += ["", "## 三、安装孔核对（M3，Ø3.2）", "",
            "| 孔中心 | 到最近焊盘孔边距 | 最近焊盘 | 孔中心落在哪些器件投影内 |",
            "|---|---|---|---|"]
    for hx, hy, d, who, inside in extra["holes"]:
        rep.append(f"| ({hx:.0f}, {hy:.0f}) | {d:.2f} mm | {who} | {inside} |")

    rep += ["", "## 四、跨面投影（信息项）", ""]
    if extra["cross"]:
        rep.append(f"- 共 {len(extra['cross'])} 个焊点落在对面器件本体投影内："
                   f"{', '.join(extra['cross'][:12])}{' …' if len(extra['cross']) > 12 else ''}")
        rep.append("- 判定：**允许**。所有模块均由排母抬高（塑高 ≥8.5mm），焊点凸起约 1.5mm，"
                   "两者在 Z 向不接触；但需实测排母塑高确认。")
    else:
        rep.append("- 无")

    rep += ["", "## 五、本报告未覆盖的内容", "",
            "- 未做电气 DRC（间距/线宽/铜箔载流）——本阶段尚未布线。",
            "- 未做 DFM 检查（阻焊桥、字符上焊盘、板边间距）。",
            "- 所有 `待实测` 尺寸按临时值计算，实测后需重跑本脚本。",
            "",
            "> 真正的 DRC 必须在嘉立创 EDA 专业版导入后执行；本报告只保证『几何关系自洽』。"]
    open(os.path.join(ROOT, "docs", "SelfCheck.md"), "w", encoding="utf-8").write("\n".join(rep) + "\n")

    print(f"生成完成：{ROOT}")
    print("重叠/越界问题：", issues if issues else "无")
    print(f"板框 {BOARD_W}×{BOARD_H} mm，位号 {len(PLACEMENT)} 个")


if __name__ == "__main__":
    main()
