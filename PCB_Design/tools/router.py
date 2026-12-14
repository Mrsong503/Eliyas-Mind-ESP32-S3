#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全板自动布线（网格 A*）+ 铺铜 + 脚本级 DRC。

不是 KiCad 的布线器：在 0.25 mm 网格上做 2 层迷宫布线，生成 (segment)/(via)/(zone)，
写入 Eliya_Carrier.kicad_pcb。真正的 DRC 仍需在嘉立创 EDA 里跑。

用法：python tools/router.py
"""

import heapq
import math
import os
import re
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design as D   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(ROOT, "Eliya_Carrier.kicad_pcb")

CELL = 0.25
NX = int(round(D.BOARD_W / CELL)) + 1
NY = int(round(D.BOARD_H / CELL)) + 1
N = NX * NY
CLEAR = 0.20          # 线到线/线到焊盘最小间距
HALF_OTHER = 0.10     # 预留余量（实际最粗 0.35，见 W_PWR）
VIA_COST = 8          # 一个过孔折算 2 mm 走线
W_SIG, W_PWR = 0.25, 0.35
VIA_D, VIA_DRILL = 0.60, 0.30

NETS = D.net_table()
NET_IDX = {n: i for i, n in enumerate(NETS)}     # 位序（用于位掩码）
NALL = (1 << len(NETS)) - 1

# ---------------------------------------------------------------------------
# 焊盘表
# ---------------------------------------------------------------------------
PAD_R_THT, PAD_R_SMD = 0.85, 0.62


def all_pads():
    out = []
    for ref, c in D.CONNECTORS.items():
        pos = D.pad_positions(D.PLACEMENT[ref], len(c["pins"]))
        for i, (num, sig) in enumerate(c["pins"]):
            net = D.pin_net(sig)
            if not net:
                continue
            x, y = pos[i]
            out.append(dict(ref=ref, num=num, net=net, x=x, y=y, r=PAD_R_THT, layers=("F", "B")))
    for ref, net1 in (("R1", "LAMP_IN"), ("C1", "3V3"), ("C2", "3V3"), ("C3", "3V3"), ("C4", "3V3")):
        pl = D.PLACEMENT[ref]
        lay = (pl["layer"],)
        out.append(dict(ref=ref, num="1", net=net1, x=pl["x"] - 0.9, y=pl["y"], r=PAD_R_SMD, layers=lay))
        out.append(dict(ref=ref, num="2", net="GND", x=pl["x"] + 0.9, y=pl["y"], r=PAD_R_SMD, layers=lay))
    return out


PADS = all_pads()

# ---------------------------------------------------------------------------
# 阻塞掩码
# ---------------------------------------------------------------------------
maskF = [0] * N
maskB = [0] * N


def layer_arr(layer):
    return maskF if layer == "F" else maskB


def idx(i, j):
    return j * NX + i


def cell_xy(i, j):
    return i * CELL, j * CELL


def block_disk(x, y, r, bits):
    """把半径 r 内所有网格单元按位或上 bits。"""
    if bits == 0:
        return
    i0, i1 = max(0, int((x - r) / CELL) - 1), min(NX - 1, int((x + r) / CELL) + 2)
    j0, j1 = max(0, int((y - r) / CELL) - 1), min(NY - 1, int((y + r) / CELL) + 2)
    r2 = r * r
    for j in range(j0, j1):
        cy = j * CELL - y
        for i in range(i0, i1):
            cx = i * CELL - x
            if cx * cx + cy * cy <= r2:
                maskF[idx(i, j)] |= bits
                maskB[idx(i, j)] |= bits


def block_layer_disk(layer, x, y, r, bits):
    arr = layer_arr(layer)
    i0, i1 = max(0, int((x - r) / CELL) - 1), min(NX - 1, int((x + r) / CELL) + 2)
    j0, j1 = max(0, int((y - r) / CELL) - 1), min(NY - 1, int((y + r) / CELL) + 2)
    r2 = r * r
    for j in range(j0, j1):
        cy = j * CELL - y
        for i in range(i0, i1):
            cx = i * CELL - x
            if cx * cx + cy * cy <= r2:
                arr[idx(i, j)] |= bits


def build_masks():
    """重建阻塞掩码（每次试布都从干净状态开始）。"""
    global maskF, maskB
    maskF = [0] * N
    maskB = [0] * N
    # 板边 0.5 mm 内不可走线
    for j in range(NY):
        for i in range(NX):
            x, y = cell_xy(i, j)
            if x < 0.55 or y < 0.55 or x > D.BOARD_W - 0.55 or y > D.BOARD_H - 0.55:
                maskF[idx(i, j)] = NALL
                maskB[idx(i, j)] = NALL
    # R5 圆角外
    for cx, cy in ((5, 5), (95, 5), (5, 95), (95, 95)):
        for j in range(NY):
            for i in range(NX):
                x, y = cell_xy(i, j)
                inx = x < 5.6 if cx == 5 else x > 94.4
                iny = y < 5.6 if cy == 5 else y > 94.4
                if inx and iny and math.hypot(x - cx, y - cy) > 4.9:
                    maskF[idx(i, j)] = NALL
                    maskB[idx(i, j)] = NALL
    # 安装孔
    for hx, hy in D.MOUNT_HOLES:
        block_disk(hx, hy, 1.6 + 0.45, NALL)

    # 焊盘：除自身网络外全部屏蔽
    for p in PADS:
        b = NALL & ~(1 << NET_IDX[p["net"]])
        for lay in p["layers"]:
            block_layer_disk(lay, p["x"], p["y"], p["r"] + CLEAR + HALF_OTHER, b)


# ---------------------------------------------------------------------------
# A*
# ---------------------------------------------------------------------------
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


HINF = 1e18


def astar(start, goals, net_bit, hx=None, hy=None):
    """start: ('F'|'B', i, j)；goals: 目标集合。返回路径或 None。

    用数组代替字典，320k 节点也能在数秒内跑完。
    """
    lay0, i0, j0 = start
    arr0 = layer_arr(lay0)
    c0 = idx(i0, j0)
    if arr0[c0] & net_bit:
        return None
    goal_ids = set()
    for (gl, gi, gj) in goals:
        goal_ids.add((0 if gl == "F" else 1) * N + idx(gi, gj))

    s_id = (0 if lay0 == "F" else 1) * N + c0
    if s_id in goal_ids and len(goal_ids) == 1 and goal_ids == {s_id}:
        return [(lay0, i0, j0)]

    g = [HINF] * (2 * N)
    prev = [-1] * (2 * N)
    closed = bytearray(2 * N)
    g[s_id] = 0.0

    def heur(cid):
        if hx is None:
            return 0.0
        ci = cid % N
        i, j = ci % NX, ci // NX
        return abs(i * CELL - hx) / CELL + abs(j * CELL - hy) / CELL

    pq = [(heur(s_id), 0.0, s_id)]
    while pq:
        f, gc, cid = heapq.heappop(pq)
        if closed[cid]:
            continue
        closed[cid] = 1
        if cid in goal_ids:
            path = []
            c = cid
            while c != -1:
                ci = c % N
                path.append(("F" if c < N else "B", ci % NX, ci // NX))
                c = prev[c]
            return path[::-1]
        layer_idx, ci = divmod(cid, N)
        lay = "F" if layer_idx == 0 else "B"
        arr = maskF if layer_idx == 0 else maskB
        i, j = ci % NX, ci // NX
        for di, dj in DIRS:
            ni, nj = i + di, j + dj
            if not (0 <= ni < NX and 0 <= nj < NY):
                continue
            nci = nj * NX + ni
            if arr[nci] & net_bit:
                continue
            nid = layer_idx * N + nci
            ng = gc + 1
            if ng < g[nid]:
                g[nid] = ng
                prev[nid] = cid
                heapq.heappush(pq, (ng + heur(nid), ng, nid))
        # 换层
        ol = 1 - layer_idx
        if not (maskF[nci := ci] & net_bit) and not (maskB[ci] & net_bit):
            nid = ol * N + ci
            ng = gc + VIA_COST
            if ng < g[nid]:
                g[nid] = ng
                prev[nid] = cid
                heapq.heappush(pq, (ng + heur(nid), ng, nid))
    return None


def path_line_ok(net, lay, p0, p1):
    """两点直线是否对本网络全程可走（按 0.12 mm 采样）。"""
    arr = layer_arr(lay)
    nb = 1 << NET_IDX[net]
    x0, y0 = p0
    x1, y1 = p1
    d = math.hypot(x1 - x0, y1 - y0)
    n = max(2, int(d / 0.12))
    for k in range(n + 1):
        x = x0 + (x1 - x0) * k / n
        y = y0 + (y1 - y0) * k / n
        i, j = int(round(x / CELL)), int(round(y / CELL))
        if not (0 <= i < NX and 0 <= j < NY):
            return False
        if arr[idx(i, j)] & nb:
            return False
    return True


def simplify(net, pts):
    """折叠共线 + 同层直线可见性短路。pts: [(layer,x,y)]"""
    if not pts:
        return pts
    out = [pts[0]]
    for p in pts[1:]:
        if abs(p[1] - out[-1][1]) < 1e-9 and abs(p[2] - out[-1][2]) < 1e-9:
            continue
        if len(out) >= 2:
            a, b = out[-2], out[-1]
            if a[0] == b[0] == p[0]:
                c1 = abs(b[1] - a[1]) * abs(p[2] - b[2])
                c2 = abs(b[2] - a[2]) * abs(p[1] - b[1])
                if c1 < 1e-9 and c2 < 1e-9:
                    out.pop()
        out.append(p)
    # 短路
    res = [out[0]]
    i = 0
    while i < len(out) - 1:
        j = len(out) - 1
        while j > i + 1:
            if out[i][0] == out[j][0] and path_line_ok(net, out[i][0],
                                                       (out[i][1], out[i][2]), (out[j][1], out[j][2])):
                break
            j -= 1
        res.append(out[j])
        i = j
    return res


# ---------------------------------------------------------------------------
# 布线
# ---------------------------------------------------------------------------
def pads_of(net):
    return [p for p in PADS if p["net"] == net]


def route_two(net, pa, pb):
    nb = 1 << NET_IDX[net]
    best = None
    for lay in pa["layers"]:
        for lb in pb["layers"]:
            goals = {(lb, int(round(pb["x"] / CELL)), int(round(pb["y"] / CELL)))}
            p = astar((lay, int(round(pa["x"] / CELL)), int(round(pa["y"] / CELL))),
                      goals, nb, pb["x"], pb["y"])
            if p and (best is None or len(p) < len(best[0])):
                best = (p, lay)
    if not best:
        return None
    return [(l, i * CELL, j * CELL) for (l, i, j) in best[0]]


def route_tree(net, pads):
    """多焊盘网络：以第一个焊盘为根，逐个接到已布树上。"""
    nb = 1 << NET_IDX[net]
    root = pads[0]
    tree = set()
    for lay in root["layers"]:
        tree.add((lay, int(round(root["x"] / CELL)), int(round(root["y"] / CELL))))
    segs = []
    rest = sorted(pads[1:], key=lambda p: math.hypot(p["x"] - root["x"], p["y"] - root["y"]))
    for p in rest:
        start = (p["layers"][0], int(round(p["x"] / CELL)), int(round(p["y"] / CELL)))
        path = astar(start, tree, nb, root["x"], root["y"])
        if not path:
            # 换一层起点再试
            if len(p["layers"]) > 1:
                path = astar((p["layers"][1], start[1], start[2]), tree, nb, root["x"], root["y"])
        if not path:
            segs.append(None)
            continue
        segs.append([(l, i * CELL, j * CELL) for (l, i, j) in path])
        tree.update(path)
    return segs


def mark_path(net, path, width):
    """把已布路径标记为对其它网络不可走。"""
    b = NALL & ~(1 << NET_IDX[net])
    r = width / 2 + CLEAR + HALF_OTHER
    for (lay, x, y) in path:
        block_layer_disk(lay, x, y, r, b)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
# GND 不单独走线：由正反两面 GND 铺铜连接（常规做法），否则 0.5 mm 地线会把板面切断。
ORDER = ["3V3", "LCD_SCLK", "LCD_MOSI", "LCD_CS", "LCD_DC", "LCD_RST",
         "MIC_SCK", "MIC_WS", "MIC_SD", "SPK_BCLK", "SPK_LRC", "SPK_DIN",
         "I2C_SDA", "I2C_SCL", "LAMP_IN"]


def run(order):
    """按给定顺序布一轮，返回结果（不改 PCB）。"""
    build_masks()
    segs, vias, failed = [], [], []
    stats = {}
    for net in order:
        ps = pads_of(net)
        if not ps:
            continue
        width = W_PWR if net in ("3V3", "GND") else W_SIG
        if len(ps) == 2:
            path = route_two(net, ps[0], ps[1])
            paths = [path] if path else [None]
        else:
            paths = route_tree(net, ps)
        ok = [p for p in paths if p]
        if len(ok) < len(paths):
            failed.append(net)
        for p in ok:
            sp = simplify(net, p)
            for a, b in zip(sp, sp[1:]):
                if a[0] != b[0]:
                    vias.append((a[0], a[1], a[2], net))
                    continue
                if abs(a[1] - b[1]) < 1e-9 and abs(a[2] - b[2]) < 1e-9:
                    continue
                segs.append(dict(net=net, layer=a[0], x1=a[1], y1=a[2],
                                 x2=b[1], y2=b[2], w=width))
            mark_path(net, p, width)
        stats[net] = (len(ps), len(ok), len(paths))
    total = sum(math.hypot(sg["x2"] - sg["x1"], sg["y2"] - sg["y1"]) for sg in segs)
    return dict(segs=segs, vias=vias, failed=failed, stats=stats, length=total)


ORDERS = [
    ["3V3", "SPK_BCLK", "SPK_LRC", "SPK_DIN", "I2C_SDA", "I2C_SCL",
     "LCD_SCLK", "LCD_MOSI", "LCD_CS", "LCD_DC", "LCD_RST",
     "MIC_SCK", "MIC_WS", "MIC_SD", "LAMP_IN"],
    ["3V3", "MIC_SCK", "MIC_WS", "MIC_SD", "LCD_SCLK", "LCD_MOSI", "LCD_CS",
     "LCD_DC", "LCD_RST", "SPK_BCLK", "SPK_LRC", "SPK_DIN", "I2C_SDA", "I2C_SCL", "LAMP_IN"],
    ["MIC_SCK", "MIC_WS", "MIC_SD", "SPK_BCLK", "SPK_LRC", "SPK_DIN",
     "I2C_SDA", "I2C_SCL", "LCD_SCLK", "LCD_MOSI", "LCD_CS", "LCD_DC", "LCD_RST",
     "LAMP_IN", "3V3"],
    ["SPK_BCLK", "SPK_LRC", "SPK_DIN", "I2C_SDA", "I2C_SCL", "MIC_SCK", "MIC_WS",
     "MIC_SD", "LCD_SCLK", "LCD_MOSI", "LCD_CS", "LCD_DC", "LCD_RST", "3V3", "LAMP_IN"],
    ["3V3", "LCD_RST", "LCD_DC", "LCD_CS", "LCD_MOSI", "LCD_SCLK", "MIC_SD",
     "MIC_WS", "MIC_SCK", "SPK_DIN", "SPK_LRC", "SPK_BCLK", "I2C_SCL", "I2C_SDA", "LAMP_IN"],
]


def main():
    best = None
    for i, order in enumerate(ORDERS):
        r = run(order)
        print(f"  试布 {i+1}: 失败 {len(r['failed'])} {r['failed']}  线段 {len(r['segs'])}  "
              f"过孔 {len(r['vias'])}  总长 {r['length']:.0f} mm")
        if best is None or (len(r["failed"]), len(r["vias"])) < (len(best["failed"]), len(best["vias"])):
            best = r
    segs, vias, failed = best["segs"], best["vias"], best["failed"]

    src = open(PCB, encoding="utf-8").read()
    src = re.sub(r'\n  \(segment .*?\)(?=\n)', "", src, flags=re.S)
    src = re.sub(r'\n  \(via .*?\)(?=\n)', "", src, flags=re.S)
    src = re.sub(r'\n  \(zone .*?\n  \)(?=\n)', "", src, flags=re.S)

    items = []
    for s in segs:
        items.append(
            f'  (segment (start {s["x1"]:.3f} {s["y1"]:.3f}) (end {s["x2"]:.3f} {s["y2"]:.3f}) '
            f'(width {s["w"]}) (layer "{s["layer"]}.Cu") (net {NETS[s["net"]]}) '
            f'(uuid "{uuid.uuid4()}"))')
    for (lay, x, y, net) in vias:
        items.append(
            f'  (via (at {x:.3f} {y:.3f}) (size {VIA_D}) (drill {VIA_DRILL}) '
            f'(layers "F.Cu" "B.Cu") (net {NETS[net]}) (uuid "{uuid.uuid4()}"))')

    # 圆角板框多边形（铺铜用）
    R, seg = D.CORNER_R, 10
    poly = []
    for cx, cy, a0 in ((D.BOARD_W - R, R, -90), (D.BOARD_W - R, D.BOARD_H - R, 0),
                       (R, D.BOARD_H - R, 90), (R, R, 180)):
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            poly.append((cx + R * math.cos(a), cy + R * math.sin(a)))
    pts = " ".join(f"(xy {x:.2f} {y:.2f})" for x, y in poly)

    gnd = NETS["GND"]
    for lay in ("F.Cu", "B.Cu"):
        items.append(f'''  (zone (net {gnd}) (net_name "GND") (layer "{lay}") (uuid "{uuid.uuid4()}")
    (hatch edge 0.5)
    (connect_pads (clearance 0.3))
    (min_thickness 0.25)
    (fill yes (arc_segments 32) (thermal_gap 0.4) (thermal_bridge_width 0.5))
    (polygon (pts {pts}))
  )''')

    # 天线净空：禁铺铜、禁过孔（走线不可避免要进到 J1 前几脚）
    z = D.KEEPOUT_ANTENNA
    items.append(f'''  (zone (net 0) (net_name "") (layers "F.Cu" "B.Cu") (uuid "{uuid.uuid4()}")
    (hatch edge 0.5)
    (connect_pads (clearance 0))
    (min_thickness 0.25)
    (keepout (tracks allowed) (vias not_allowed) (pads allowed) (copperpour not_allowed))
    (polygon (pts (xy {z[0]:.2f} {z[1]:.2f}) (xy {z[2]:.2f} {z[1]:.2f}) (xy {z[2]:.2f} {z[3]:.2f}) (xy {z[0]:.2f} {z[3]:.2f})))
  )''')

    out = src.rstrip()
    assert out.endswith(")")
    out = out[:-1] + "\n\n" + "\n".join(items) + "\n)\n"
    open(PCB, "w", encoding="utf-8").write(out)

    print(f"线段 {len(segs)}  过孔 {len(vias)}  未布通 {len(failed)}")
    for f_ in failed:
        print("  ✗", f_[0], f_[1])
    for n, (npads, ok, tot) in stats.items():
        if ok < tot:
            print(f"  {n}: {npads} 焊盘，{ok}/{tot} 段成功")

    with open(os.path.join(ROOT, "docs", "_routes.py"), "w", encoding="utf-8") as fh:
        fh.write("SEGS = " + repr([(s["net"], s["layer"], round(s["x1"], 3), round(s["y1"], 3),
                                    round(s["x2"], 3), round(s["y2"], 3), s["w"]) for s in segs]) + "\n")
        fh.write("VIAS = " + repr([(round(x, 3), round(y, 3), n) for (_, x, y, n) in vias]) + "\n")


if __name__ == "__main__":
    main()
