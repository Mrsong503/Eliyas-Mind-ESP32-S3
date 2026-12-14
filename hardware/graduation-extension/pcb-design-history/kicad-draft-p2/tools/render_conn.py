#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MAX98357A 局部图（背面视角，真比例 1 mm = 15 px）。

载板侧只到 J5（7 脚）；扬声器直接接模块自带 OUT+/OUT− 端子，不在本板上。
几何取自 design.py。
"""

import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design as D   # noqa: E402

S = 15
X0, Y0, X1, Y1 = 38.0, 58.0, 66.0, 88.0
ML, MT, MR, MB = 44, 120, 386, 70
W = int((X1 - X0) * S) + ML + MR
H = int((Y1 - Y0) * S) + MT + MB

FONT = r"C:\Windows\Fonts\Noto Sans SC (TrueType).otf"
FONT_M = r"C:\Windows\Fonts\Noto Sans SC Medium (TrueType).otf"

C_BG = (23, 25, 29)
C_BOARD = (16, 46, 33)
C_EDGE = (206, 224, 210)
C_PAD = (214, 176, 62)
C_PAD_E = (110, 84, 20)
C_BACK = (255, 168, 96)
C_TEXT = (236, 241, 246)
C_SUB = (152, 162, 174)
C_ACC = (255, 226, 140)
C_RED = (255, 130, 130)
C_GRN = (140, 220, 160)

PINS = [("1", "3V3", "VIN"), ("2", "GND", "GND"), ("3", "3V3", "SD"),
        ("4", None, "GAIN"), ("5", "SPK_DIN", "DIN"), ("6", "SPK_BCLK", "BCLK"),
        ("7", "SPK_LRC", "LRC")]
SRC = {"SPK_DIN": "J1-10 · GPIO17", "SPK_BCLK": "J1-8 · GPIO15",
       "SPK_LRC": "J1-9 · GPIO16", "3V3": "J1-1/2", "GND": "J1-22"}


def f(px, med=False):
    return ImageFont.truetype(FONT_M if med else FONT, px)


def main():
    img = Image.new("RGB", (W, H), C_BG)
    d = ImageDraw.Draw(img)

    def X(x):
        return ML + (x - X0) * S

    def Y(y):
        return MT + (y - Y0) * S

    d.rectangle([X(X0), Y(Y0), X(X1), Y(Y1)], fill=C_BOARD, outline=C_EDGE, width=2)

    amp = D.PLACEMENT["MOD_MAX98357A"]
    m = D.MODULES["MOD_MAX98357A"]
    box = [X(amp["x"]), Y(amp["y"]), X(amp["x"] + m["L"]), Y(amp["y"] + m["W"])]
    d.rectangle(box, outline=C_BACK, width=2)

    # 模块名放在框外上方
    d.text((box[0], box[1] - 32), "MAX98357A", font=f(14, True), fill=C_BACK)
    d.text((box[0], box[1] - 14), "15.5 × 21 mm", font=f(10), fill=C_BACK)

    # J5 焊盘 + 脚名
    for i, (px, py) in enumerate(D.pad_positions(D.PLACEMENT["J5"], 7)):
        cx, cy = X(px), Y(py)
        d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=C_PAD, outline=C_PAD_E)
        if i == 0:
            d.rectangle([cx - 9, cy - 9, cx + 9, cy + 9], outline=(255, 255, 255))
        num, net, name = PINS[i]
        col = C_SUB if net is None else (C_TEXT if net.startswith("SPK") else C_GRN)
        d.text((cx + 15, cy - 1), f"{num}  {name}", font=f(10), fill=col, anchor="lm")
    d.text((box[0] + 4, box[3] - 16), "J5 · 7P（1 脚方标）", font=f(10, True),
           fill=C_ACC, anchor="la")

    # 模块自带喇叭端子（位置以实物为准）
    t0, t1 = Y(69.5), Y(77.5)
    d.line([(box[2], t0), (box[2] + 12, t0), (box[2] + 12, t1), (box[2], t1)],
           fill=C_RED, width=2)
    d.text((box[2] + 18, (t0 + t1) / 2 - 12), "OUT+", font=f(10, True), fill=C_RED, anchor="lm")
    d.text((box[2] + 18, (t0 + t1) / 2 + 10), "OUT−", font=f(10, True), fill=C_RED, anchor="lm")
    d.text((box[2] + 18, t1 + 10), "模块自带端子", font=f(9), fill=C_SUB, anchor="la")
    d.text((box[2] + 18, t1 + 23), "位置以实物为准", font=f(9), fill=C_SUB, anchor="la")

    # ---------------- 标题 ----------------
    d.text((ML, 24), "MAX98357A 局部（载板侧只到 J5）", font=f(20, True), fill=C_TEXT)
    d.text((ML, 54),
           f"背面视角 ｜ 1 mm = {S} px ｜ 扬声器直接接模块 OUT+/OUT−，不经过载板 ｜ 本板无 J6、无相关走线",
           font=f(11), fill=C_SUB)

    # ---------------- 右侧：引脚表 ----------------
    lx = X(X1) + 26
    ly = Y(Y0) + 4
    d.text((lx, ly), "J5 引脚（1 脚方标）", font=f(12, True), fill=C_TEXT)
    ly += 24
    d.text((lx, ly), "脚  功能    网络         来自", font=f(9), fill=C_SUB)
    ly += 16
    for num, net, name in PINS:
        col = (200, 130, 130) if net is None else (C_TEXT if net.startswith("SPK") else C_GRN)
        d.text((lx, ly), f"{num}   {name:<5} {net or '—':<10} {SRC.get(net, '不接')}",
               font=f(9), fill=col)
        ly += 16
    ly += 14
    d.text((lx, ly), "扬声器（板外）", font=f(12, True), fill=C_RED)
    ly += 22
    d.text((lx, ly), "4Ω / 3W 两线直接接\n模块的 OUT+ 与 OUT−。\n"
                     "差分输出：OUT− 不得接 GND，\n两线也不得短接。",
           font=f(9), fill=(210, 170, 170), spacing=6)
    ly += 76
    d.text((lx, ly), "载板侧", font=f(12, True), fill=C_TEXT)
    ly += 20
    d.text((lx, ly), "· VIN/SD 并接 3.3V；GND → J1-22\n"
                     "· GAIN 悬空（默认 9 dB）\n"
                     "· 已无扬声器接口与扬声器铜箔",
           font=f(9), fill=(190, 200, 210), spacing=6)
    return img


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
    os.makedirs(out, exist_ok=True)
    im = main()
    im.save(os.path.join(out, "conn_amp.png"))
    im.resize((int(im.width * 1.3), int(im.height * 1.3)), Image.LANCZOS).save(
        os.path.join(out, "conn_amp_13x.png"))
    print("conn ok", im.size)
