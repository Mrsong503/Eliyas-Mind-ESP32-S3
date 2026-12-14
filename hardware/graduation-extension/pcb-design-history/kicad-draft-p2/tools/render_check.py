#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""布线前三个待确认项的对照图（只读 design.py，不改任何数据）。

输出：
  docs/check1_kit_width.png    开发板宽度
  docs/check2_lcd_header.png   屏幕 8pin 排针所在边
  docs/check3_pin1.png         J1/J9 1 脚方向
"""

import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design as D   # noqa: E402

FONT = r"C:\Windows\Fonts\Noto Sans SC (TrueType).otf"
FONT_M = r"C:\Windows\Fonts\Noto Sans SC Medium (TrueType).otf"

C_BG = (22, 24, 28)
C_BOARD = (16, 46, 33)
C_EDGE = (206, 224, 210)
C_PAD = (214, 176, 62)
C_PAD_E = (108, 82, 18)
C_FRONT = (96, 196, 255)
C_BACK = (255, 168, 96)
C_TEXT = (236, 241, 246)
C_SUB = (150, 160, 172)
C_DIM = (196, 204, 212)
C_WARN = (255, 120, 120)
C_OK = (140, 220, 160)
C_GHOST = (150, 120, 220)


def f(px, med=False):
    return ImageFont.truetype(FONT_M if med else FONT, px)


class Canvas:
    def __init__(self, x0, y0, x1, y1, s, ml, mt, mr, mb, title, sub):
        self.x0, self.y0, self.x1, self.y1, self.s = x0, y0, x1, y1, s
        self.ml, self.mt = ml, mt
        self.W = int((x1 - x0) * s) + ml + mr
        self.H = int((y1 - y0) * s) + mt + mb
        self.img = Image.new("RGB", (self.W, self.H), C_BG)
        self.d = ImageDraw.Draw(self.img)
        self.d.text((ml, 24), title, font=f(20, True), fill=C_TEXT)
        self.d.text((ml, 54), sub, font=f(11), fill=C_SUB)

    def px(self, x):
        return self.ml + (x - self.x0) * self.s

    def py(self, y):
        return self.mt + (y - self.y0) * self.s

    def box(self, x, y, w, h):
        return [self.px(x), self.py(y), self.px(x + w), self.py(y + h)]

    def board(self):
        self.d.rectangle(self.box(self.x0, self.y0, self.x1 - self.x0, self.y1 - self.y0),
                         fill=C_BOARD, outline=C_EDGE, width=2)

    def rect(self, x, y, w, h, color, width=2, dash=False):
        b = self.box(x, y, w, h)
        if not dash:
            self.d.rectangle(b, outline=color, width=width)
            return
        step, gap = 9, 6
        for t in range(0, int(b[2] - b[0]), step + gap):
            self.d.line([(b[0] + t, b[1]), (min(b[0] + t + step, b[2]), b[1])], fill=color, width=width)
            self.d.line([(b[0] + t, b[3]), (min(b[0] + t + step, b[2]), b[3])], fill=color, width=width)
        for t in range(0, int(b[3] - b[1]), step + gap):
            self.d.line([(b[0], b[1] + t), (b[0], min(b[1] + t + step, b[3]))], fill=color, width=width)
            self.d.line([(b[2], b[1] + t), (b[2], min(b[1] + t + step, b[3]))], fill=color, width=width)

    def pads(self, ref, r_mm=0.85, ghost=False):
        pl = D.PLACEMENT[ref]
        n = len(D.CONNECTORS[ref]["pins"])
        for i, (x, y) in enumerate(D.pad_positions(pl, n)):
            cx, cy = self.px(x), self.py(y)
            rad = r_mm * self.s
            if ghost:
                self.d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=C_GHOST, width=2)
            else:
                self.d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=C_PAD, outline=C_PAD_E)
                if i == 0:
                    self.d.rectangle([cx - rad - 1, cy - rad - 1, cx + rad + 1, cy + rad + 1],
                                     outline=(255, 255, 255))

    def hatch(self, x, y, w, h, color, step=10):
        b = self.box(x, y, w, h)
        x0, y0, x1, y1 = b
        k = -int(y1 - y0)
        while k < int(x1 - x0):
            t0 = max(0, -k)
            t1 = min(x1 - x0, y1 - y0, (x1 - x0) - k)
            if t1 > t0:
                self.d.line([(x0 + k + t0, y0 + t0), (x0 + k + t1, y0 + t1)], fill=color, width=1)
            k += step
        self.d.rectangle(b, outline=color, width=1)

    def dim_h(self, xa, xb, y, label, color=C_DIM, above=True, size=11):
        self.d.line([(self.px(xa), self.py(y)), (self.px(xb), self.py(y))], fill=color, width=1)
        for x in (xa, xb):
            self.d.line([(self.px(x), self.py(y) - 5), (self.px(x), self.py(y) + 5)], fill=color, width=1)
        self.d.text(((self.px(xa) + self.px(xb)) / 2, self.py(y) - 8 if above else self.py(y) + 8),
                    label, font=f(size), fill=color, anchor="mb" if above else "ma")

    def panel(self, x, y, w, lines, title=None, color=C_TEXT, pad=8, size=10):
        """右上角说明面板，自动高度。"""
        tw = max([self.d.textlength(s, font=f(size)) for _, s in lines] + [0])
        h = pad * 2 + (22 if title else 0) + len(lines) * (size + 6)
        b = [x, y, x + max(w, tw + pad * 2), y + h]
        self.d.rounded_rectangle(b, radius=6, fill=(28, 31, 36), outline=(70, 76, 84))
        cy = y + pad
        if title:
            self.d.text((x + pad, cy), title, font=f(size + 2, True), fill=color)
            cy += 22
        for col, s in lines:
            self.d.text((x + pad, cy), s, font=f(size), fill=col)
            cy += size + 6
        return b


# ---------------------------------------------------------------------------
# 图 1：开发板宽度
# ---------------------------------------------------------------------------
def fig1():
    c = Canvas(62, 6, 100, 78, 11, 70, 108, 292, 40,
               "待确认 ①：ESP32-S3 DevKitC-1 实际宽度",
               "区域 = 开发板所在位置（背面/正面同投影）｜ 1 mm = 11 px ｜ 当前假设 25.4 mm")
    c.board()

    scr = D.PLACEMENT["MOD_LCD"]; ms = D.MODULES["MOD_LCD"]
    c.rect(scr["x"], scr["y"], ms["L"], ms["W"], C_FRONT, 2, dash=True)
    c.d.text((c.px(62.3), c.py(30)), "屏幕\n（正面）", font=f(10), fill=C_FRONT, anchor="la")

    dev = D.PLACEMENT["MOD_DEVKITC1"]; md = D.MODULES["MOD_DEVKITC1"]
    # 若 28.0 的“幽灵”右缘
    c.rect(dev["x"], dev["y"], 28.0, md["W"], C_WARN, 1, dash=True)


    c.rect(dev["x"], dev["y"], md["L"], md["W"], C_BACK, 2)
    c.d.text((c.px(83), c.py(15)), "DevKitC-1  25.4 × 63.0", font=f(11, True), fill=C_BACK, anchor="ma")
    c.pads("J1"); c.pads("J9")
    c.d.text((c.px(71.57), c.py(73.4)), "J1 · 22P", font=f(9, True), fill=(255, 226, 140), anchor="ma")
    c.d.text((c.px(94.43), c.py(73.4)), "J9 · 22P", font=f(9, True), fill=(255, 226, 140), anchor="ma")

    # 尺寸
    c.dim_h(dev["x"], dev["x"] + md["L"], 10.4, "25.4（假设）", C_OK, above=True, size=10)
    c.dim_h(64.8, dev["x"], 6.0, "5.5 通道", C_DIM, above=True, size=10)
    c.dim_h(dev["x"] + md["L"], 100, 10.4, "4.3", C_DIM, above=True, size=10)
    c.dim_h(dev["x"] + 28.0, 100, 8.2, "1.7", C_WARN, above=True, size=10)

    c.panel(504, 112, 250, [
        (C_TEXT, "实测值 → 右边距 / 通道影响"),
        (C_OK, "25.4（当前）→ 4.30 mm 合格"),
        (C_SUB, "26.0 → 3.70 mm 合格"),
        (C_SUB, "27.0 → 2.70 mm 合格"),
        (C_SUB, "27.5 → 2.20 mm 勉强合格"),
        (C_WARN, "28.0 → 1.70 mm 低于 2 mm 规则"),
        (C_WARN, ">28.8 → 直接超出 100 mm"),
        (C_WARN, "红虚线 = 28.0 mm 时的右缘"),
        (C_TEXT, "补救：屏幕左移 1.0 + 通道压到 3.9"),
        (C_SUB, "（需重排两个模块，不能只改一个数）"),
    ], title="① 宽度敏感性")

    c.panel(504, 430, 250, [
        (C_TEXT, "怎么量"),
        (C_SUB, "· 卡尺量两条长边外缘（含板边毛刺）"),
        (C_SUB, "· 同时量 J1↔J9 两排中心距（应 22.86）"),
        (C_SUB, "· 量排针中心到板边（应 1.27）"),
    ], title="② 需要的数据")
    return c.img


# ---------------------------------------------------------------------------
# 图 2：屏幕 8pin 位置
# ---------------------------------------------------------------------------
def fig2():
    c = Canvas(0, 12, 68, 66, 9.0, 60, 108, 340, 40,
               "待确认 ②：2.4\" ST7789 的 8Pin 排针在哪条边",
               "屏幕模块 60.3 × 43.0 @ (4.5, 16)｜ 1 mm = 9 px ｜ 实线 = 当前假设（左侧短边）")
    c.board()

    scr = D.PLACEMENT["MOD_LCD"]; ms = D.MODULES["MOD_LCD"]
    c.rect(scr["x"], scr["y"], ms["L"], ms["W"], C_FRONT, 2)
    c.d.text((c.px(34.5), c.py(34)), "ST7789  60.3 × 43.0", font=f(12, True), fill=C_FRONT, anchor="mm")
    c.d.text((c.px(34.5), c.py(38.5)), "可视区 48.0 × 36.0（320×240）", font=f(9), fill=(150, 210, 240), anchor="mm")

    # 当前：左侧短边
    c.pads("J2")
    b = D.conn_bbox(D.PLACEMENT["J2"], 8)
    c.rect(b[0], b[1], b[2], b[3], C_PAD, 1)
    c.d.text((c.px(9.2), c.py(46.8)), "J2（当前）", font=f(10, True), fill=C_PAD, anchor="la")

    # 备选：上/下长边
    for yy, tag in ((scr["y"] + 1.9, "若在上长边"), (scr["y"] + ms["W"] - 4.44, "若在下长边")):
        x_start = scr["x"] + 21.3
        c.rect(x_start - 1.27, yy - 1.27, 8 * 2.54, 2.54, C_GHOST, 1, dash=True)
        for i in range(8):
            cx, cy = c.px(x_start + i * 2.54), c.py(yy)
            c.d.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], outline=C_GHOST, width=2)
        c.d.text((c.px(x_start + 8 * 2.54) + 6, c.py(yy)), tag, font=f(9), fill=C_GHOST, anchor="lm")

    c.dim_h(scr["x"], scr["x"] + ms["L"], 14.4, "60.3", C_DIM, above=True, size=10)
    c.d.text((c.px(4.5), c.py(61.5)), "8 针跨度 17.78 mm（短边 43 剩 12.6 余量）",
             font=f(9), fill=C_SUB, anchor="la")

    c.panel(690, 112, 300, [
        (C_TEXT, "影响范围"),
        (C_SUB, "· J2 的 8 个焊盘位置（当前 x=7.5, y=28.61…46.39）"),
        (C_SUB, "· LCD 5 根信号走向（现从屏幕下方横穿到 5.5 通道）"),
        (C_SUB, "· 屏幕下方 31 mm 空带的用途"),
        (C_OK, "模块外形/板框/其他器件都不受影响"),
        (C_TEXT, "若在长边：J2 需转 90°，y≈19 或 y≈56"),
        (C_WARN, "走线通道要重排，但板子尺寸不变"),
    ], title="② 只影响这一块")
    c.panel(690, 360, 300, [
        (C_TEXT, "怎么确认"),
        (C_SUB, "· 看模块背面：排针焊在 PCB 的哪条边"),
        (C_SUB, "· 量针 1 到该边距离、相邻针距 2.54"),
        (C_SUB, "· 看丝印 1 脚（方标/GND 标记）在左还是右"),
    ], title="③ 需要的数据")
    return c.img


# ---------------------------------------------------------------------------
# 图 3：1 脚方向
# ---------------------------------------------------------------------------
def fig3():
    c = Canvas(66, 4, 100, 40, 17, 70, 108, 372, 40,
               "待确认 ③：J1 / J9 的 1 脚在天线端还是 USB 端",
               "开发板顶端（天线端）局部 ｜ 1 mm = 17 px ｜ 实线 = 当前假设：1 脚在天线端")
    c.board()

    # 天线净空区：只在模块上方铺斜线，其余用虚线框标出（避免压住引脚名）
    z = D.KEEPOUT_ANTENNA
    c.hatch(68.0, 0.0, 32.0, 11.5, (110, 52, 52), step=13)
    c.d.rectangle(c.box(z[0], z[1], z[2] - z[0], 28.0), outline=(150, 70, 70), width=1)
    c.d.text((c.px(99.0), c.py(10.2)), "天线净空区 →", font=f(8), fill=(180, 120, 120), anchor="ra")

    dev = D.PLACEMENT["MOD_DEVKITC1"]; md = D.MODULES["MOD_DEVKITC1"]
    c.rect(dev["x"], dev["y"], md["L"], md["W"], C_BACK, 2)

    # 引脚 1..6 + 名称
    for ref, names in (("J1", D.DEV_J1), ("J9", D.DEV_J3)):
        pl = D.PLACEMENT[ref]
        n = len(D.CONNECTORS[ref]["pins"])
        for i, (x, y) in enumerate(D.pad_positions(pl, n)[:6]):
            cx, cy = c.px(x), c.py(y)
            c.d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=C_PAD, outline=C_PAD_E)
            if i == 0:
                c.d.rectangle([cx - 10, cy - 10, cx + 10, cy + 10], outline=(255, 255, 255), width=2)
            dark = i == 0
            col = (255, 255, 255) if dark else C_SUB
            if ref == "J1":
                c.d.text((cx + 14, cy), f"{i+1}  {names[i]}", font=f(9), fill=col, anchor="lm")
            else:
                c.d.text((cx - 14, cy), f"{names[i]}  {i+1}", font=f(9), fill=col, anchor="rm")

    # 端头标注
    c.d.text((c.px(83), c.py(10.6)), "天线端（顶端）", font=f(10, True), fill=C_WARN, anchor="mm")
    c.d.text((c.px(83), c.py(38.2)), "↓ 往 USB 端（第 22 脚）", font=f(10, True), fill=C_SUB, anchor="mm")


    c.panel(666, 112, 330, [
        (C_TEXT, "若 1 脚实际在 USB 端 → 整表镜像 180°"),
        (C_WARN, "LCD_SCLK  J1-18(GPIO12) → J1-5 (GPIO5)"),
        (C_WARN, "LCD_MOSI  J1-17(GPIO11) → J1-6 (GPIO6)"),
        (C_WARN, "LCD_DC    J1-19(GPIO13) → J1-4 (GPIO4)"),
        (C_WARN, "I2C_SDA   J1-12(GPIO8)  → J1-11(GPIO18)"),
        (C_WARN, "LAMP_IN   J1-11(GPIO18) → J1-12(GPIO8)"),
        (C_SUB, "= 屏幕与麦克风/继电器互相串到对方引脚"),
        (C_TEXT, "这是“板子回来才发现”的错误，必须目视"),
    ], title="③ 代价")
    c.panel(666, 452, 330, [
        (C_TEXT, "怎么确认"),
        (C_SUB, "· 看开发板丝印：两排各有一个“1”或方形焊盘"),
        (C_SUB, "· 1 脚所在端应靠近 PCB 天线（金属蛇形）"),
        (C_SUB, "· 也可量：确认 3V3 两针与 GND 分别在哪端"),
    ], title="④ 需要的数据")
    return c.img


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
    os.makedirs(out, exist_ok=True)
    for fn, name in ((fig1, "check1_kit_width"), (fig2, "check2_lcd_header"),
                     (fig3, "check3_pin1")):
        im = fn()
        im.save(os.path.join(out, name + ".png"))
        im.resize((int(im.width * 1.4), int(im.height * 1.4)), Image.LANCZOS).save(
            os.path.join(out, name + "_14x.png"))
        print(name, im.size)
