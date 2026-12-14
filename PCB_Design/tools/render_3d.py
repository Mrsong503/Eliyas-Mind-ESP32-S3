#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3D 轴测预览 + 侧视剖面（真比例，几何全部取自 design.py）。

不是 CAD 渲染：用画家算法把板/模块/排母/支柱按 z 排序后绘制，
用于检查"高度关系、遮挡、离地间隙、圆角"，不作为外形确认依据。
"""

import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design as D   # noqa: E402

C30, S30 = math.cos(math.pi / 6), 0.5
FONT = r"C:\Windows\Fonts\Noto Sans SC (TrueType).otf"
FONT_M = r"C:\Windows\Fonts\Noto Sans SC Medium (TrueType).otf"

C_BG = (22, 24, 28)
C_DESK = (44, 47, 52)
C_PCB_SIDE = (12, 62, 44)
C_PCB_TOP = (18, 78, 54)
C_PCB_BOT = (14, 58, 42)
C_MOD_F = (86, 120, 148)
C_MOD_F_TOP = (126, 166, 196)
C_SOCK = (26, 28, 32)
C_MOD_B = (150, 96, 58)
C_MOD_B_BOT = (182, 126, 84)
C_STANDOFF = (120, 126, 136)
C_EDGE = (206, 224, 210)
C_TEXT = (238, 243, 248)


def f(px, med=False):
    return ImageFont.truetype(FONT_M if med else FONT, px)


def rounded_rect_pts(w, h, r, seg=12):
    """生成圆角矩形轮廓点（板坐标，CCW 视觉顺序）。"""
    pts = []
    for cx, cy, a0 in ((w - r, r, -90), (w - r, h - r, 0), (r, h - r, 90), (r, r, 180)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


class Scene:
    def __init__(self, view, scale, pad):
        self.view = view
        self.s = scale
        self.pad = pad
        self.items = []          # (depth, kind, payload)

    def proj(self, x, y, z):
        u = (x - y) * C30
        if self.view == "front":
            v = (x + y) * S30 - z
            dep = x + y + z
        else:
            v = (x + y) * S30 + z
            dep = x + y - z
        return u, v, dep

    # ---- 图元 ----
    def quad(self, pts3, fill, outline=None, prio=2):
        dep = sum(self.proj(*p)[2] for p in pts3) / len(pts3)
        self.items.append(((prio, dep), "quad", (pts3, fill, outline)))

    def box(self, x0, y0, z0, x1, y1, z1, top, side_x, side_y, prio=2):
        if self.view == "front":
            # 可见面：+X、+Y、+Z
            self.quad([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], side_x, prio=prio)
            self.quad([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], side_y, prio=prio)
            self.quad([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], top, prio=prio)
        else:
            # 背面视图（相机在 -Z 侧）：可见面 +X、+Y、-Z
            self.quad([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], side_x, prio=prio)
            self.quad([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], side_y, prio=prio)
            self.quad([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], top, prio=prio)

    def prism(self, pts_xy, z0, z1, top, side, bottom=None, prio=1):
        """凸多边形棱柱：只画朝向相机的外侧面 + 上/下表面。"""
        cx = sum(p[0] for p in pts_xy) / len(pts_xy)
        cy = sum(p[1] for p in pts_xy) / len(pts_xy)
        cam = (1, 1) if self.view == "front" else (1, 1)
        for i in range(len(pts_xy)):
            a, b = pts_xy[i], pts_xy[(i + 1) % len(pts_xy)]
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            nx, ny = mx - cx, my - cy
            if nx * cam[0] + ny * cam[1] > 0:
                self.quad([(a[0], a[1], z0), (b[0], b[1], z0),
                           (b[0], b[1], z1), (a[0], a[1], z1)], side, prio=prio)
        if self.view == "front":
            self.quad([(p[0], p[1], z1) for p in pts_xy], top, prio=prio)
        else:
            self.quad([(p[0], p[1], z0) for p in pts_xy], bottom or top, prio=prio)

    def draw(self, canvas_size, offx=110, offy=130):
        img = Image.new("RGB", canvas_size, C_BG)
        d = ImageDraw.Draw(img)
        # 先算投影范围
        us, vs = [], []
        for _, _, payload in self.items:
            for p in payload[0]:
                u, v, _ = self.proj(*p)
                us.append(u)
                vs.append(v)
        if not us:
            return img
        ox = offx - min(us) * self.s
        oy = offy - min(vs) * self.s

        def tp(p):
            u, v, _ = self.proj(*p)
            return (ox + u * self.s, oy + v * self.s)

        for _, kind, payload in sorted(self.items, key=lambda t: t[0]):
            pts, fill, outline = payload
            d.polygon([tp(p) for p in pts], fill=fill, outline=outline)
        return img, d, tp


def build(view, scale=5.2):
    sc = Scene(view, scale, 0)
    dz = D.DESK_Z
    if view == "front":
        # 桌面 + 板下阴影 + 支柱（背面视图不画，否则桌面平面会挡住视线）
        sc.quad([(-16, -16, dz), (D.BOARD_W + 16, -16, dz),
                 (D.BOARD_W + 16, D.BOARD_H + 16, dz), (-16, D.BOARD_H + 16, dz)], C_DESK, prio=0)
        sc.quad([(6, 6, dz + 0.15), (D.BOARD_W + 12, 6, dz + 0.15),
                 (D.BOARD_W + 12, D.BOARD_H + 12, dz + 0.15), (6, D.BOARD_H + 12, dz + 0.15)],
                (30, 33, 38), prio=0)
        for hx, hy in D.MOUNT_HOLES:
            sc.box(hx - 3, hy - 3, dz, hx + 3, hy + 3, -D.THICKNESS,
                   C_STANDOFF, (96, 102, 112), (78, 84, 94), prio=0)

    # ---- PCB ----
    sc.prism(rounded_rect_pts(D.BOARD_W, D.BOARD_H, D.CORNER_R),
             -D.THICKNESS, 0.0,
             C_PCB_TOP if view == "front" else C_PCB_BOT,
             C_PCB_SIDE,
             bottom=C_PCB_BOT)

    socks = {"MOD_LCD": ["J2"], "MOD_DEVKITC1": ["J1", "J9"], "MOD_INMP441": ["J4"],
             "MOD_AHT20": ["J3M"], "MOD_MAX98357A": ["J5"]}
    for ref, pl in D.PLACEMENT.items():
        if ref not in D.MODULES or not ref.startswith("MOD_"):
            continue
        m = D.MODULES[ref]
        front = pl["layer"] == "F"
        if (view == "front") != front:
            continue
        # 排母
        for sref in socks.get(ref, []):
            b = D.conn_bbox(D.PLACEMENT[sref], len(D.CONNECTORS[sref]["pins"]))
            if front:
                sc.box(b[0], b[1], 0, b[0] + b[2], b[1] + b[3], 8.5,
                       (38, 42, 48), (24, 26, 30), (20, 22, 26), prio=1.5)
            else:
                sc.box(b[0], b[1], -D.THICKNESS - 8.5, b[0] + b[2], b[1] + b[3], -D.THICKNESS,
                       (38, 42, 48), (24, 26, 30), (20, 22, 26), prio=1.5)
        # 模块本体
        if front:
            top, sx, sy = C_MOD_F_TOP, C_MOD_F, tuple(int(c * 0.82) for c in C_MOD_F)
            sc.box(pl["x"], pl["y"], 8.5, pl["x"] + m["L"], pl["y"] + m["W"], m["H"], top, sx, sy)
        else:
            top, sx, sy = C_MOD_B_BOT, C_MOD_B, tuple(int(c * 0.82) for c in C_MOD_B)
            sc.box(pl["x"], pl["y"], -D.THICKNESS - m["H"], pl["x"] + m["L"], pl["y"] + m["W"],
                   -D.THICKNESS - 8.5, top, sx, sy)

    # ---- 外接连接器（J6/J7/J8，8.5mm 排针） ----
    if view == "front":
        for ref in ("J7", "J8"):
            b = D.conn_bbox(D.PLACEMENT[ref], len(D.CONNECTORS[ref]["pins"]))
            sc.box(b[0], b[1], 0, b[0] + b[2], b[1] + b[3], 8.5,
                   (44, 48, 54), (30, 33, 38), (24, 27, 31))

    # ---- 无源件 ----
    for ref, pl in D.PLACEMENT.items():
        if ref.startswith("MOD_") or ref in D.CONNECTORS:
            continue
        front = pl["layer"] == "F"
        if (view == "front") != front:
            continue
        z0, z1 = (0, 0.65) if front else (-D.THICKNESS - 0.65, -D.THICKNESS)
        sc.box(pl["x"] - 1.0, pl["y"] - 0.65, z0, pl["x"] + 1.0, pl["y"] + 0.65, z1,
               (196, 150, 96), (166, 124, 76), (146, 108, 66))

    # ---- 前视图补一个屏幕面 ----
    if view == "front":
        pl = D.PLACEMENT["MOD_LCD"]
        m = D.MODULES["MOD_LCD"]
        sc.quad([(pl["x"] + 2.5, pl["y"] + 2.5, m["H"] + 0.02),
                 (pl["x"] + m["L"] - 2.5, pl["y"] + 2.5, m["H"] + 0.02),
                 (pl["x"] + m["L"] - 2.5, pl["y"] + m["W"] - 2.5, m["H"] + 0.02),
                 (pl["x"] + 2.5, pl["y"] + m["W"] - 2.5, m["H"] + 0.02)], (16, 20, 26))
    return sc


def render_iso(view, scale=5.2, size=(1180, 900)):
    sc = build(view, scale)
    img, d, tp = sc.draw(size)

    labels = {
        "front": [("MOD_LCD", "ST7789 2.4\" 320×240", 0),
                  ("MOD_DEVKITC1", "ESP32-S3 DevKitC-1", 0),
                  ("MOD_INMP441", "INMP441", 0)],
        "back": [("MOD_AHT20", "AHT20", 0),
                 ("MOD_MAX98357A", "MAX98357A", 0)],
    }[view]
    for ref, text, _ in labels:
        pl, m = D.PLACEMENT[ref], D.MODULES[ref]
        cx, cy = pl["x"] + m["L"] / 2, pl["y"] + m["W"] / 2
        z = m["H"] if view == "front" else -D.THICKNESS - m["H"]
        u, v = tp((cx, cy, z))
        d.text((u, v), text, font=f(14, True), fill=(250, 250, 250), anchor="mm",
               stroke_width=3, stroke_fill=(20, 22, 26))

    title = "3D 预览 · 正面（屏幕面朝上）" if view == "front" else "3D 预览 · 背面（板已翻面，背面朝上）"
    sub = (f"{D.BOARD_W:.0f} × {D.BOARD_H:.0f} × 1.6 mm · R{D.CORNER_R:.0f} 圆角 · "
           f"正面最高 {max(D.MODULES[r]['H'] for r in ('MOD_DEVKITC1','MOD_LCD')):.1f} mm · "
           f"背面最高 12.0 mm · 支柱 {D.STANDOFF_H:.0f} mm")
    d.text((40, 30), title, font=f(22, True), fill=C_TEXT)
    d.text((40, 62), sub, font=f(12), fill=(150, 160, 172))
    if view == "back":
        d.text((40, 92), "翻面观察：背面模块朝上，便于核对占位；柱高与离地间隙见 preview_profile",
               font=f(12), fill=(120, 200, 150))
    return img


def text_v(img, center, text, font, fill):
    tmp = Image.new("RGBA", (260, 24), (0, 0, 0, 0))
    ImageDraw.Draw(tmp).text((130, 12), text, font=font, fill=fill, anchor="mm")
    tmp = tmp.rotate(90, expand=True)
    img.paste(tmp, (int(center[0] - tmp.width / 2), int(center[1] - tmp.height / 2)), tmp)


def render_profile():
    """侧视剖面：核对 Z 向高度、支柱与离地间隙。"""
    s = 6.4
    Wm = D.BOARD_W
    ox, oy = 132, 214
    canvas = (int(Wm * s) + 330, 430)
    img = Image.new("RGB", canvas, C_BG)
    d = ImageDraw.Draw(img)
    ztop = max(D.MODULES[r]["H"] for r in ("MOD_DEVKITC1", "MOD_LCD"))
    zback = -D.THICKNESS - 12.0

    def X(x):
        return ox + x * s

    def Z(z):
        return oy - z * s

    # 桌面
    d.rectangle([X(-7), Z(D.DESK_Z), X(Wm + 7), Z(D.DESK_Z) + 6], fill=(92, 98, 106))
    d.line([(X(-7), Z(D.DESK_Z)), (X(Wm + 7), Z(D.DESK_Z))], fill=(140, 148, 158), width=2)

    # 支柱
    for hx in (5.0, Wm - 5.0):
        d.rectangle([X(hx - 3), Z(-D.THICKNESS), X(hx + 3), Z(D.DESK_Z)],
                    fill=(128, 134, 144), outline=(176, 182, 192))

    # 模块（半透明，便于看出重叠）
    lay = Image.new("RGBA", canvas, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    for ref, col in (("MOD_LCD", (96, 156, 205)), ("MOD_DEVKITC1", (120, 186, 236)),
                     ("MOD_INMP441", (150, 200, 235))):
        pl, m = D.PLACEMENT[ref], D.MODULES[ref]
        dl.rectangle([X(pl["x"]), Z(m["H"]), X(pl["x"] + m["L"]), Z(8.5)], fill=col + (150,),
                     outline=col + (255,))
        dl.rectangle([X(pl["x"]), Z(8.5), X(pl["x"] + m["L"]), Z(0)], fill=(34, 36, 42, 190),
                     outline=(70, 74, 82, 255))
    for ref, col in (("MOD_AHT20", (196, 132, 78)), ("MOD_MAX98357A", (214, 148, 92))):
        pl, m = D.PLACEMENT[ref], D.MODULES[ref]
        dl.rectangle([X(pl["x"]), Z(-D.THICKNESS - 8.5), X(pl["x"] + m["L"]), Z(-D.THICKNESS - m["H"])],
                     fill=col + (150,), outline=col + (255,))
        dl.rectangle([X(pl["x"]), Z(-D.THICKNESS), X(pl["x"] + m["L"]), Z(-D.THICKNESS - 8.5)],
                     fill=(34, 36, 42, 190), outline=(70, 74, 82, 255))
    img.paste(lay, (0, 0), lay)

    # PCB
    d.rectangle([X(0), Z(0), X(Wm), Z(-D.THICKNESS)], fill=(22, 96, 66), outline=C_EDGE)

    # 尺寸
    def vdim(x, z0, z1, label, tx=None, leader=None):
        d.line([(x, Z(z0)), (x, Z(z1))], fill=(196, 204, 212), width=1)
        for z in (z0, z1):
            d.line([(x - 5, Z(z)), (x + 5, Z(z))], fill=(196, 204, 212), width=1)
        if leader:
            d.line([(x, (Z(z0) + Z(z1)) / 2), (leader, (Z(z0) + Z(z1)) / 2)],
                   fill=(120, 128, 138), width=1)
        text_v(img, (tx if tx else x - 14, (Z(z0) + Z(z1)) / 2), label, f(12), (208, 216, 224))

    vdim(X(Wm) + 34, 0, ztop, f"正面 {ztop:.1f}")
    vdim(X(Wm) + 62, -D.THICKNESS, zback, "背面 12.0")
    vdim(74, -D.THICKNESS, D.DESK_Z, f"支柱 {D.STANDOFF_H:.0f}", tx=60, leader=X(2))
    # 离地间隙：短竖线 + 横向文字（避免竖排文字压到桌面线）
    d.line([(X(66), Z(zback)), (X(66), Z(D.DESK_Z))], fill=(196, 204, 212), width=1)
    for z in (zback, D.DESK_Z):
        d.line([(X(66) - 4, Z(z)), (X(66) + 4, Z(z))], fill=(196, 204, 212), width=1)
    d.text((X(66) + 9, Z(-15.1)), "离地 3.0", font=f(11), fill=(208, 216, 224), anchor="lm")

    # 标签：模块名放在各段左侧/右侧的空当，避免压到图元
    d.text((X(5.0), Z(12.0) - 8), 'ST7789 60.3×43', font=f(11), fill=C_TEXT, anchor="lb")
    d.text((X(70.8), Z(13.0) - 8), "DevKitC-1 25.4×63", font=f(11), fill=C_TEXT, anchor="lb")
    d.text((X(25.2), Z(-12.4)), "AHT20 15.5×20", font=f(11), fill=(226, 176, 130), anchor="lb")
    d.text((X(61.0), Z(-12.4)), "MAX98357A 15.5×21", font=f(11), fill=(226, 176, 130), anchor="lb")
    d.text((X(50), Z(0) - 8), "PCB 1.6 mm", font=f(11), fill=(200, 210, 218), anchor="mb")

    d.text((ox - 10, 26), "侧视剖面（Z 向高度核对）", font=f(20, True), fill=C_TEXT)
    d.text((ox - 10, 58),
           f"板面 z=0 ｜ 正面最高 {ztop:.1f} ｜ 背面 12.0 ｜ 支柱 {D.STANDOFF_H:.0f} ｜ "
           f"桌面 z={D.DESK_Z:.1f} ｜ 背面模块离地 3.0",
           font=f(12), fill=(150, 160, 172))
    return img


def main():
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
    os.makedirs(out, exist_ok=True)
    for view, name in (("front", "preview_3d_front"), ("back", "preview_3d_back")):
        im = render_iso(view)
        im.save(os.path.join(out, name + ".png"))
        im.resize((int(im.width * 1.4), int(im.height * 1.4)), Image.LANCZOS).save(
            os.path.join(out, name + "_14x.png"))
    p = render_profile()
    p.save(os.path.join(out, "preview_profile.png"))
    p.resize((int(p.width * 1.5), int(p.height * 1.5)), Image.LANCZOS).save(
        os.path.join(out, "preview_profile_15x.png"))
    print("3d ok")


if __name__ == "__main__":
    main()
