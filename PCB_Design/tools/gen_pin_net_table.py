# -*- coding: utf-8 -*-
"""从立创 EDA 工程 + 固件 config.h 生成《外围元器件引脚与网络标签对应表》"""
import os
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

OUT = r"C:\ESP32-SmartHome-Graduation\PCB_Design\docs"
os.makedirs(OUT, exist_ok=True)

RAW = "待确认"

# 每组: (组名, 元件位号, 封装, [(脚号, 引脚名称, 网络标签, GPIO/连接)])
GROUPS = [
    ("屏幕 ST7789", "P1", "1×8P 排母", [
        (1, "BLK",       "BLK",         "待确认（固件 DISPLAY_BACKLIGHT_PIN = NC）"),
        (2, "RES / RESET", "RES / RESET", "GPIO14"),
        (3, "DC",        "DC",          "GPIO13"),
        (4, "CS",        "CS",          "GPIO10"),
        (5, "SDA / MOSI", "SDA / MOSI", "GPIO11"),
        (6, "SCL",       "SCL",         "GPIO12"),
        (7, "VCC",       "VCC",         "3.3V"),
        (8, "GND",       "GND",         "GND"),
    ]),
    ("麦克风 INMP441（第 1 排）", "U2", "1×3P 排母", [
        (1, "L/R", "L/R", "GND"),
        (2, "WS",  "WS",  "GPIO5"),
        (3, "SCK", "SCK", "GPIO4"),
    ]),
    ("麦克风 INMP441（第 2 排）", "U3", "1×3P 排母", [
        (1, "GND", "GND", "GND"),
        (2, "VDD", "VDD", "3.3V"),
        (3, "SD",  "SD",  "GPIO6"),
    ]),
    ("温湿度 AHT20", "U1", "1×4P 排母", [
        (1, "VIN", "VIN", "3.3V"),
        (2, "GND", "GND", "GND"),
        (3, "SCL", "SCL", "GPIO9"),
        (4, "SDA", "SDA", "GPIO8"),
    ]),
    ("功放 MAX98357A", "U4", "1×7P 排母", [
        (1, "VIN",  "VIN",  "3.3V"),
        (2, "GND",  "GND",  "GND"),
        (3, "SD",   "SD",   "3.3V"),
        (4, "GAIN", "GAIN", "悬空（不接）"),
        (5, "DIN",  "DIN",  "GPIO17"),
        (6, "BCLK", "BCLK", "GPIO15"),
        (7, "LRC",  "LRC",  "GPIO16"),
    ]),
    ("外置继电器接口", "H4", "1×3P 排针", [
        (1, "IN",  "IN",  "GPIO18"),
        (2, "VCC", "VCC", "3.3V"),
        (3, "GND", "GND", "GND"),
    ]),
    ("3.3V 扩展接口", "U5", "1×4P 排针", [
        (1, "3V3", "3V3", "3.3V"),
        (2, "GND", "GND", "GND"),
        (3, "3V3", "3V3", "3.3V"),
        (4, "GND", "GND", "GND"),
    ]),
]

J1 = [  # 工程文件中 x=520 一列，22 脚
    (1, "（无网络标签）", RAW), (2, "3.3V", "3.3V"), (3, "RST", "RST"),
    (4, "4", "GPIO4"), (5, "5", "GPIO5"), (6, "6", "GPIO6"), (7, "7", "GPIO7"),
    (8, "15", "GPIO15"), (9, "16", "GPIO16"), (10, "17", "GPIO17"), (11, "18", "GPIO18"),
    (12, "8", "GPIO8"), (13, "3", "GPIO3"), (14, "46", "GPIO46"), (15, "9", "GPIO9"),
    (16, "10", "GPIO10"), (17, "11", "GPIO11"), (18, "12", "GPIO12"), (19, "13", "GPIO13"),
    (20, "14", "GPIO14"), (21, "5Vin", "5V（未使用）"), (22, "GND", "GND"),
]
J9 = [  # 工程文件中 x=680 一列，22 脚
    (1, "GND", "GND"), (2, "Tx", "GPIO43/U0TXD"), (3, "Rx", "GPIO44/U0RXD"),
    (4, "1", "GPIO1"), (5, "2", "GPIO2"), (6, "42", "GPIO42"), (7, "41", "GPIO41"),
    (8, "40", "GPIO40"), (9, "39", "GPIO39"), (10, "38", "GPIO38"), (11, "37", "GPIO37"),
    (12, "36", "GPIO36"), (13, "35", "GPIO35"), (14, "0", "GPIO0"), (15, "45", "GPIO45"),
    (16, "48", "GPIO48"), (17, "47", "GPIO47"), (18, "21", "GPIO21"), (19, "20", "GPIO20"),
    (20, "19", "GPIO19"), (21, "GND", "GND"), (22, "GND", "GND"),
]

# ESP32 汇总（只列被外围占用的 GPIO）
ESP = [
    ("GPIO4",  "MIC_SCK（工程标签：SCK）",  "麦克风 U2 → 3 脚"),
    ("GPIO5",  "MIC_WS（工程标签：WS）",    "麦克风 U2 → 2 脚"),
    ("GPIO6",  "MIC_SD（工程标签：SD）",    "麦克风 U3 → 3 脚"),
    ("GPIO8",  "I2C_SDA（工程标签：SDA）",  "AHT20 U1 → 4 脚"),
    ("GPIO9",  "I2C_SCL（工程标签：SCL）",  "AHT20 U1 → 3 脚"),
    ("GPIO10", "LCD_CS（工程标签：CS）",    "屏幕 P1 → 4 脚"),
    ("GPIO11", "LCD_MOSI（标签：SDA / MOSI）", "屏幕 P1 → 5 脚"),
    ("GPIO12", "LCD_SCLK（工程标签：SCL）", "屏幕 P1 → 6 脚"),
    ("GPIO13", "LCD_DC（工程标签：DC）",    "屏幕 P1 → 3 脚"),
    ("GPIO14", "LCD_RST（标签：RES / RESET）", "屏幕 P1 → 2 脚"),
    ("GPIO15", "SPK_BCLK（工程标签：BCLK）", "功放 U4 → 6 脚"),
    ("GPIO16", "SPK_LRC（工程标签：LRC）",  "功放 U4 → 7 脚"),
    ("GPIO17", "SPK_DIN（工程标签：DIN）",  "功放 U4 → 5 脚"),
    ("GPIO18", "RELAY_IN（工程标签：IN）",  "继电器 H4 → 1 脚"),
    ("GPIO48", "BUILTIN_LED（开发板板载）",  "无需外接"),
]

TODO = [
    ("屏幕 BLK 背光", "工程中有网络标签 BLK，但 PCB 上该网络 0 个焊盘；固件 DISPLAY_BACKLIGHT_PIN = GPIO_NUM_NC", "待确认最终接法（建议硬接 3.3V）"),
    ("屏幕 8 针顺序", "工程符号顺序为 BLK→GND；实物丝印为 GND→BLK，两者相反，且 RES 与 CS 位置互换", "待确认，需按实物重排符号引脚"),
    ("J1 第 1 脚", "工程中该脚没有任何网络标签", "待确认是否有意悬空"),
    ("麦克风针距", "工程中用两个 1×3P 排母；模块实际针距未在文件中记录", "待确认（需卡尺实测）"),
    ("AHT20 功能", "工程连接完整，但实物未验证", "待验证"),
    ("继电器功能", "工程连接完整（IN→GPIO18），但实物未验证", "待验证"),
    ("命名一致性", "工程中同时存在数字（10/11/12）与信号名（CS/DC/SCL）两套标签，两端靠导线而非同名标签连接", "建议统一命名"),
]

HDR_FILL = PatternFill("solid", fgColor="1F3864")
HDR_FONT = Font(color="FFFFFF", bold=True, size=10)
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WARN_FILL = PatternFill("solid", fgColor="FFF2CC")


def md():
    L = []
    L.append("# 外围元器件引脚与网络标签对应表\n")
    L.append("> 数据来源：`ProPrj_毕设_2026-11-22.epro2`（SCH_PAGE 中的网络标签、元件位号与引脚顺序）+ "
             "`main/boards/bread-compact-wifi/config.h`（GPIO 定义）。\n")
    L.append("> 引脚名称为工程文件中的实际网络标签；GPIO 一列为固件中确认的定义。无法确认者标「待确认」。\n")
    for name, ref, pkg, pins in GROUPS:
        L.append(f"\n## {name}（{ref}，{pkg}）\n")
        L.append("| 引脚编号 | 引脚名称 / 网络标签 | ESP32 对应 |")
        L.append("|---|---|---|")
        for num, pname, net, gpio in pins:
            L.append(f"| {num} | {pname} | {gpio} |")
    L.append("\n## ESP32-S3 汇总（按 GPIO 排列）\n")
    L.append("| GPIO | 网络标签 | 外围元器件引脚 |")
    L.append("|---|---|---|")
    for g, net, who in ESP:
        L.append(f"| {g} | {net} | {who} |")
    for ttl, pins in (("ESP32 排母 J1（工程 x=520 列）", J1), ("ESP32 排母 J9（工程 x=680 列）", J9)):
        L.append(f"\n### {ttl}\n")
        L.append("| 脚号 | 工程中的网络标签 | 实际 GPIO |")
        L.append("|---|---|---|")
        for n, lab, g in pins:
            L.append(f"| {n} | {lab} | {g} |")
    L.append("\n## 未确认项目清单\n")
    L.append("| 项目 | 工程文件中的现状 | 结论 |")
    L.append("|---|---|---|")
    for a, b, c in TODO:
        L.append(f"| {a} | {b} | {c} |")
    return "\n".join(L) + "\n"


def xlsx():
    wb = Workbook()
    ws = wb.active
    ws.title = "引脚网络总表"
    head = ["分组", "位号", "封装", "引脚编号", "引脚名称 / 网络标签", "ESP32 对应 / 连接"]
    ws.append(head)
    for name, ref, pkg, pins in GROUPS:
        for num, pname, net, gpio in pins:
            ws.append([name, ref, pkg, num, pname, gpio])
    for g, net, who in ESP:
        ws.append(["ESP32 汇总", "—", "—", g, net, who])
    for n, lab, g in J1:
        ws.append(["排母 J1", "H1", "1×22P", n, lab, g])
    for n, lab, g in J9:
        ws.append(["排母 J9", "H2", "1×22P", n, lab, g])

    ws2 = wb.create_sheet("ESP32 汇总")
    ws2.append(["GPIO", "网络标签", "外围元器件引脚"])
    for r in ESP:
        ws2.append(list(r))

    ws3 = wb.create_sheet("未确认清单")
    ws3.append(["项目", "工程文件中的现状", "结论"])
    for r in TODO:
        ws3.append(list(r))

    for sh in (ws, ws2, ws3):
        for c in sh[1]:
            c.fill = HDR_FILL; c.font = HDR_FONT
            c.alignment = Alignment(horizontal="center", vertical="center")
        for row in sh.iter_rows(min_row=2):
            for c in row:
                c.border = BORDER
                c.alignment = Alignment(vertical="center", wrap_text=True)
            if any(isinstance(c.value, str) and "待确认" in c.value for c in row):
                for c in row:
                    c.fill = WARN_FILL
        widths = {"A": 20, "B": 8, "C": 14, "D": 10, "E": 26, "F": 34}
        for k, v in widths.items():
            sh.column_dimensions[k].width = v
        sh.freeze_panes = "A2"

    p = os.path.join(OUT, "Pin_Net_Map.xlsx")
    wb.save(p)
    return p


if __name__ == "__main__":
    mp = os.path.join(OUT, "Pin_Net_Map.md")
    open(mp, "w", encoding="utf-8").write(md())
    xp = xlsx()
    print("MD  :", mp)
    print("XLSX:", xp)
