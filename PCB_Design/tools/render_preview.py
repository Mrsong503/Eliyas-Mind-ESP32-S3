#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 design.py 的同一份坐标渲染正/反面布局图（真比例：1 mm = S px）。

约束：
- 所有几何（板框、器件本体、焊盘、安装孔、禁布区）全部来自 design.py，
  本文件不重复定义任何尺寸，避免"图与报告不一致"。
- 线宽只为可读性，不代表铜箔宽度/间距。
"""

import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design as D   # noqa: E402

S = 6                                   # px / mm（真比例）
W, H = int(D.BOARD_W * S), int(D.BOARD_H * S)
MARGIN_L, MARGIN_T, MARGIN_R, MARGIN_B = 100, 108, 214, 100
CANVAS = (W + MARGIN_L + MARGIN_R, H + MARGIN_T + MARGIN_B)

FONT = r"C:\Windows\Fonts\Noto Sans SC (TrueType).otf"
FONT_M = r"C:\Windows\Fonts\Noto Sans SC Medium (TrueType).otf"

C_BG = (23, 25, 29)
C_BOARD = (16, 46, 33)
C_EDGE = (206, 224, 210)
C_PAD = (214, 176, 62)
C_PAD_EDGE = (120, 92, 24)
C_HOLE = (10, 10, 10)
C_FRONT = (96, 196, 255)
C_BACK = (255, 168, 96)
C_DIM = (188, 196, 204)
C_TEXT = (236, 241, 246)
C_SUB = (150, 160, 172)
C_ANT = (240, 96, 96)
C_USB = (110, 200, 140)


def f(px, med=False):
    return ImageFont.truetype(FONT_M if med else FONT, px)


def hatch(d, box, color, step=9):
    """45° 剖线填充，严格裁剪在矩形内。"""
    x0, y0, x1, y1 = box
    span = int(x1 - x0 + y1 - y0)
    for k in range(-int(y1 - y0), int(x1 - x0) + 1, step):
        # 线：x = x0 + t + k, y = y0 + t, t ∈ [0, min(w,h)]，裁剪到矩形
        t0 = max(0, -k)
        t1 = min(x1 - x0, y1 - y0, (x1 - x0) - k)
        if t1 <= t0:
            continue
        d.line([(x0 + k + t0, y0 + t0), (x0 + k + t1, y0 + t1)], fill=color, width=1)


def dim_h(d, x0, x1, y, label, color=C_DIM, above=True, size=12):
    d.line([(x0, y), (x1, y)], fill=color, width=1)
    for x in (x0, x1):
        d.line([(x, y - 4), (x, y + 4)], fill=color, width=1)
    d.text(((x0 + x1) / 2, y - 9 if above else y + 9), label, font=f(size),
           fill=color, anchor="mb" if above else "ma")


def text_v(img, center, text, font, fill):
    tmp = Image.new("RGBA", (240, 26), (0, 0, 0, 0))
    ImageDraw.Draw(tmp).text((120, 13), text, font=font, fill=fill, anchor="mm")
    tmp = tmp.rotate(90, expand=True)
    img.paste(tmp, (int(center[0] - tmp.width / 2), int(center[1] - tmp.height / 2)), tmp)


def dim_v(img, d, y0, y1, x, label, color=C_DIM, size=12):
    d.line([(x, y0), (x, y1)], fill=color, width=1)
    for y in (y0, y1):
        d.line([(x - 4, y), (x + 4, y)], fill=color, width=1)
    text_v(img, (x - 12, (y0 + y1) / 2), label, f(size), color)


def render(layer, mirror=False):
    img = Image.new("RGB", CANVAS, C_BG)
    d = ImageDraw.Draw(img)
    ox, oy = MARGIN_L, MARGIN_T

    def tx(x):
        return ox + (D.BOARD_W - x if mirror else x) * S

    def ty(y):
        return oy + y * S

    def rect(x, y, w, h):
        a, b = tx(x), tx(x + w)
        return [min(a, b), ty(y), max(a, b), ty(y + h)]

    # ---------------- 板框 ----------------
    # 圆角矩形板框（与 Edge.Cuts 的 R5 圆弧一致）
    d.rounded_rectangle([ox, oy, ox + W, oy + H], radius=D.CORNER_R * S,
                        fill=C_BOARD, outline=C_EDGE, width=2)
    for gx in range(10, int(D.BOARD_W), 10):
        d.line([(tx(gx), oy + 1), (tx(gx), oy + H - 1)], fill=(255, 255, 255, 6), width=1)
    for gy in range(10, int(D.BOARD_H), 10):
        d.line([(ox + 1, ty(gy)), (ox + W - 1, ty(gy))], fill=(255, 255, 255, 6), width=1)

    # ---------------- 禁布区 ----------------
    for box, color, label in ((D.KEEPOUT_ANTENNA, C_ANT, "天线净空区 · 禁铺铜"),
                              (D.KEEPOUT_USB, C_USB, "USB 插拔空间")):
        r = rect(box[0], box[1], box[2] - box[0], box[3] - box[1])
        hatch(d, r, color, step=10)
        d.rectangle(r, outline=color, width=1)
        # 标签压在斜线上会读不清：垫一块同底色小块；天线区文字放到两排焊盘之间、首排焊盘上方
        tw = d.textlength(label, font=f(10))
        if color == C_ANT:
            lx = tx(69.0) + 12
            ly = r[1] + 26
        else:
            lx = r[0] + 5
            ly = r[3] - 17
        d.rectangle([lx - 3, ly - 2, lx + tw + 3, ly + 14], fill=C_BOARD)
        d.text((lx, ly), label, font=f(10), fill=color)

    # ---------------- 器件本体 ----------------
    for ref, pl in D.PLACEMENT.items():
        if pl["layer"] != layer or not ref.startswith("MOD_"):
            continue
        m = D.MODULES[ref]
        r = rect(pl["x"], pl["y"], m["L"], m["W"])
        color = C_FRONT if layer == "F" else C_BACK
        d.rectangle(r, outline=color, width=2)
        for cx, cy in ((r[0], r[1]), (r[2], r[1]), (r[0], r[3]), (r[2], r[3])):
            d.line([(cx - 5, cy), (cx + 5, cy)], fill=color, width=1)
            d.line([(cx, cy - 5), (cx, cy + 5)], fill=color, width=1)
        cxm, cym = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        name = ref.replace("MOD_", "")
        size = f'{m["L"]:.1f} × {m["W"]:.1f} mm'
        if ref == "MOD_DEVKITC1":
            # 两排排母之间只有 20.3mm，文字竖排放在正中
            text_v(img, (cxm, cym - 26), name, f(14, True), color)
            text_v(img, (cxm, cym + 54), size, f(11), color)
            d.text((cxm, r[3] - 20), "USB-C ↓", font=f(10), fill=color, anchor="mm")
        elif ref == "MOD_INMP441":
            # 本体只有 84px 宽，标签放到本体下方
            d.text((cxm, r[3] + 19), name, font=f(11, True), fill=color, anchor="mm")
            d.text((cxm, r[3] + 33), size, font=f(9), fill=color, anchor="mm")
        elif ref == "MOD_LCD":
            d.text((cxm, cym - 14), name, font=f(14, True), fill=color, anchor="mm")
            d.text((cxm, cym + 4), size, font=f(11), fill=color, anchor="mm")
            d.text((cxm, cym + 22), '2.4" 320×240 横屏', font=f(10), fill=(150, 215, 245), anchor="mm")
        elif m["L"] < 22:
            # 15.5mm 窄模块：本体内部放不下两行字，标签放到本体上方
            d.text((r[0] + 1, r[1] - 27), name, font=f(10, True), fill=color, anchor="la")
            d.text((r[0] + 1, r[1] - 13), size, font=f(9), fill=color, anchor="la")
        else:
            d.text((cxm, cym - 14), name, font=f(14, True), fill=color, anchor="mm")
            d.text((cxm, cym + 4), size, font=f(11), fill=color, anchor="mm")

    # ---------------- 连接器 ----------------
    label_here = {"J2": (17, -16), "J7": (0, 12), "J8": (0, 12)}
    for ref, c in D.CONNECTORS.items():
        pl = D.PLACEMENT[ref]
        if pl["layer"] != layer:
            continue
        n = len(c["pins"])
        color = C_FRONT if layer == "F" else C_BACK
        b = D.conn_bbox(pl, n)
        d.rectangle(rect(b[0], b[1], b[2], b[3]), outline=color, width=1)
        for i, (px, py) in enumerate(D.pad_positions(pl, n)):
            cx, cy = tx(px), ty(py)
            rad = D.PAD_D / 2 * S
            d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=C_PAD, outline=C_PAD_EDGE)
            if i == 0:
                d.rectangle([cx - rad - 1, cy - rad - 1, cx + rad + 1, cy + rad + 1],
                            outline=(255, 255, 255))
        if ref in label_here:
            dx, dy = label_here[ref]
            lx = tx(pl["x"]) + (dx if pl.get("ang", 0) == 0 else dx - 1)
            ly = ty(pl["y"]) + dy
            d.text((lx, ly), f"{ref} · {n}P", font=f(10, True), fill=(255, 226, 140))

    # ---------------- 无源件 ----------------
    for ref, pl in D.PLACEMENT.items():
        if pl["layer"] != layer or ref.startswith("MOD_") or ref in D.CONNECTORS:
            continue
        b = (pl["x"] - 1.0, pl["y"] - 0.65, 2.0, 1.3)
        r = rect(*b)
        d.rectangle(r, fill=(190, 140, 90), outline=(255, 220, 170))
        d.text((r[0] + 3, r[1] - 11), ref, font=f(9), fill=(230, 190, 150))

    # ---------------- 安装孔 ----------------
    for hx, hy in D.MOUNT_HOLES:
        cx, cy = tx(hx), ty(hy)
        rad = D.HOLE_D / 2 * S
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=C_HOLE, outline=C_EDGE)
        d.ellipse([cx - rad - 3, cy - rad - 3, cx + rad + 3, cy + rad + 3], outline=(110, 135, 120))

    # ---------------- 尺寸标注 ----------------
    dim_h(d, ox, ox + W, oy + H + 36, f"{D.BOARD_W:.1f} mm", above=False, size=13)
    dim_v(img, d, oy, oy + H, ox - 30, f"{D.BOARD_H:.1f} mm", size=13)

    scr, ms = D.PLACEMENT["MOD_LCD"], D.MODULES["MOD_LCD"]
    r = rect(scr["x"], scr["y"], ms["L"], ms["W"])
    if layer == "F":
        dim_h(d, r[0], r[2], r[1] - 11, f'{ms["L"]:.1f}', size=11)

    dev = D.PLACEMENT["MOD_DEVKITC1"]
    rd = rect(dev["x"], dev["y"], D.MODULES["MOD_DEVKITC1"]["L"], D.MODULES["MOD_DEVKITC1"]["W"])
    gap_mm = dev["x"] - (scr["x"] + ms["L"])
    if not mirror:
        gy = ty(40)
        dim_h(d, r[2], rd[0], gy, f"{gap_mm:.1f}", size=10, above=True)

    # ---------------- 标题 / 图例 / 比例尺 ----------------
    title = "正面布局（FRONT）" if layer == "F" else "背面布局（BACK · 镜像视角）"
    d.text((MARGIN_L, 24), title, font=f(21, True), fill=C_TEXT)
    d.text((MARGIN_L, 56),
           f"{D.BOARD_W:.1f} × {D.BOARD_H:.1f} mm · R{D.CORNER_R:.0f} 圆角 · 真比例 1 mm = {S} px · 2 层 / 1.6 mm / 1 oz",
           font=f(12), fill=C_SUB)

    bx, by = ox + W + 26, MARGIN_T + 4
    d.line([(bx, by), (bx + 20 * S, by)], fill=C_TEXT, width=2)
    for i in (0, 10, 20):
        d.line([(bx + i * S, by - 5), (bx + i * S, by + 5)], fill=C_TEXT, width=2)
    d.text((bx, by + 8), "0      10      20 mm", font=f(10), fill=C_SUB)

    ly = MARGIN_T + 44
    for text, color in (("■ 正面器件（朝上）", C_FRONT),
                        ("■ 背面器件（朝下）", C_BACK),
                        ("● 焊盘 Ø1.7", C_PAD),
                        ("○ 安装孔 Ø3.2×4", (170, 185, 172)),
                        ("▨ 天线净空区", C_ANT),
                        ("▨ USB 插拔区", C_USB)):
        d.text((bx, ly), text, font=f(11), fill=color)
        ly += 19

    return img


def main():
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
    os.makedirs(out, exist_ok=True)
    for layer, name, mir in (("F", "preview_front", False), ("B", "preview_back", True)):
        im = render(layer, mirror=mir)
        im.save(os.path.join(out, name + ".png"))
        im.resize((int(im.width * 1.5), int(im.height * 1.5)), Image.LANCZOS).save(
            os.path.join(out, name + "_15x.png"))
        im.resize((im.width * 2, im.height * 2), Image.LANCZOS).save(
            os.path.join(out, name + "_2x.png"))
    print("preview ok")


if __name__ == "__main__":
    main()
