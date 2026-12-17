"""artboard 程序化 SVG 纹理/装饰生成器(纯 stdlib,--seed 可复现;stdout 单行 JSON)。

  procedural_svg.py <pattern> [--seed 1] [--bg #F6F1E7] [--ink #1F1A17] [--accent #A92B23]
                    [--intensity subtle|hero|accent] [--width 1080] [--height 1440] [--out out.svg]
  procedural_svg.py <pattern> --spec '<json>'|spec.json   # 声明式参数（CLI 显式参数优先）
  procedural_svg.py --list

旧 9 种:东方 ink-mist / mountains / seal-grain;复古 halftone / riso-grain / paper-torn;
        现代 flow-field / topo-contour / bauhaus-geo。
V2.2.8 精密几何装饰原语:ticks(标尺/环形刻度) / grid(坐标工程网格) /
        array(linear|polar 阵列) / waveform(sine|am|harmonic|bars 波形)。
产物带 data-kind="procedural"(check_slop 放行)。
"""
from __future__ import annotations

import argparse
import html as _html
import json
import math
import os
import random
import sys

PATTERNS = {
    "ink-mist": "东方·水墨晕雾", "mountains": "东方·层叠远山", "seal-grain": "东方·印泥颗粒",
    "halftone": "复古·网点", "riso-grain": "复古·孔版颗粒", "paper-torn": "复古·撕纸边",
    "flow-field": "现代·流场线", "topo-contour": "现代·等高线", "bauhaus-geo": "现代·包豪斯几何",
    "ticks": "精密·标尺与表盘刻度", "grid": "精密·坐标工程网格",
    "array": "精密·线性/极坐标阵列", "waveform": "精密·波形图（sine/am/harmonic/bars）",
}
DECLARATIVE = ("ticks", "grid", "array", "waveform")
ALPHA = {"subtle": 0.12, "accent": 0.35, "hero": 0.8}


SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import _cli_contract as contract

SVG_SCHEMA = {
    "name": "procedural_svg.py",
    "description": "程序化 SVG 纹理/精密几何装饰生成器（旧 9 pattern 向后兼容 + V2.2.8 新增 ticks/grid/array/waveform）",
    "usage": "procedural_svg.py <pattern> [--seed N] [--width W] [--height H] [--out file.svg] [--spec JSON_OR_FILE]",
    "patterns": {
        "legacy": ["ink-mist", "mountains", "seal-grain", "halftone", "riso-grain",
                   "paper-torn", "flow-field", "topo-contour", "bauhaus-geo"],
        "declarative": {
            "ticks": {"mode": "linear|radial", "params": ["count", "major_every", "minor_len",
                      "major_len", "start_deg", "end_deg", "radius", "labels", "stroke",
                      "stroke_width", "font_size"]},
            "grid": {"params": ["cols", "rows", "subdivisions", "crosshair", "cross_size",
                                "border", "coords", "stroke", "opacity"]},
            "array": {"mode": "linear|polar", "shape": "circle|rect|line|diamond|cross",
                      "params": ["count", "cols", "rows", "radius", "size", "rotate_tangent",
                                 "scale_ramp", "opacity_ramp", "color", "opacity"]},
            "waveform": {"mode": "sine|am|harmonic|bars", "params": ["freq", "mod_freq",
                         "harmonics", "amp", "samples", "phase", "stroke", "stroke_width",
                         "fill_under"]},
        },
    },
    "args": {"pattern": "纹理/原语名（--list 查看）", "--seed": "随机种子（旧 9 pattern 使用）",
             "--width": "宽 px", "--height": "高 px", "--bg": "背景色", "--ink": "主色",
             "--accent": "强调色", "--intensity": "subtle|accent|hero", "--out": "输出 SVG 路径",
             "--spec": "JSON 对象字符串或 JSON 文件路径；声明式参数与 CLI 合并，CLI 显式参数优先"},
    "flags": ["--schema", "--example", "--brief"],
    "output": {"ok": "bool", "pattern": "str", "out": "str", "bytes": "int", "spec_applied": "bool"},
    "exit_codes": {"0": "成功", "1": "UNKNOWN_PATTERN / BAD_SPEC"},
}
SVG_EXAMPLE = {
    "commands": [
        "python scripts/procedural_svg.py halftone --seed 1 --width 1080 --height 1440 --out halftone.svg",
        "python scripts/procedural_svg.py ticks --spec '{\"mode\":\"radial\",\"count\":24,\"major_every\":6,\"labels\":true}' --width 1000 --height 1000 --out dial.svg",
        "python scripts/procedural_svg.py grid --spec '{\"cols\":12,\"rows\":8,\"subdivisions\":4,\"crosshair\":true,\"coords\":true,\"border\":true}' --out grid.svg",
        "python scripts/procedural_svg.py array --spec '{\"mode\":\"polar\",\"shape\":\"diamond\",\"count\":18,\"radius\":320,\"size\":22,\"rotate_tangent\":true,\"scale_ramp\":true}' --out array.svg",
        "python scripts/procedural_svg.py waveform --spec '{\"mode\":\"harmonic\",\"freq\":3,\"harmonics\":5,\"amp\":0.3,\"samples\":360,\"fill_under\":true}' --out wave.svg",
        "python scripts/procedural_svg.py --list",
        "python scripts/procedural_svg.py --schema",
    ],
    "spec_file_example": {"pattern": "array", "params": {"mode": "linear", "shape": "cross",
                            "count": 12, "cols": 4, "size": 18, "opacity_ramp": True}},
}


def emit(o: dict) -> None:
    contract.emit_json(o)


def _noise(r: random.Random, n: int):
    """一维平滑噪声:随机控制点 + 余弦插值。"""
    pts = [r.random() for _ in range(n + 2)]
    def f(t: float) -> float:
        x = t * n; i = int(x); u = (1 - math.cos((x - i) * math.pi)) / 2
        return pts[i] * (1 - u) + pts[i + 1] * u
    return f


def build(p: str, r: random.Random, W: int, H: int, ink: str, acc: str, a: float) -> str:
    out = []
    if p == "ink-mist":
        out.append(f'<defs><filter id="b"><feGaussianBlur stdDeviation="{W*0.04:.0f}"/></filter></defs>')
        for _ in range(7):
            out.append(f'<ellipse cx="{r.uniform(0,W):.0f}" cy="{r.uniform(H*.3,H):.0f}" rx="{r.uniform(W*.2,W*.5):.0f}" ry="{r.uniform(H*.05,H*.15):.0f}" fill="{ink}" opacity="{a*r.uniform(.3,1):.3f}" filter="url(#b)"/>')
    elif p == "mountains":
        for k in range(4):
            f = _noise(r, 6); base = H * (0.45 + k * 0.13)
            d = f"M0 {H} " + " ".join(f"L{x} {base - f(x/W)*H*0.18:.0f}" for x in range(0, W + 1, W // 60)) + f" L{W} {H} Z"
            out.append(f'<path d="{d}" fill="{ink}" opacity="{a*(0.4+k*0.2):.3f}"/>')
    elif p in ("seal-grain", "riso-grain"):
        col = acc if p == "seal-grain" else ink
        for _ in range(int(W * H / 900)):
            out.append(f'<circle cx="{r.uniform(0,W):.0f}" cy="{r.uniform(0,H):.0f}" r="{r.uniform(.6,2.2):.1f}" fill="{col}" opacity="{a*r.random():.3f}"/>')
    elif p == "halftone":
        s = 24
        for y in range(0, H, s):
            for x in range(0, W, s):
                t = (x / W + y / H) / 2
                out.append(f'<circle cx="{x}" cy="{y}" r="{s*0.45*t:.1f}" fill="{ink}" opacity="{a:.3f}"/>')
    elif p == "paper-torn":
        y0 = H * r.uniform(.55, .75)
        d = f"M0 {H} L0 {y0:.0f} " + " ".join(f"L{x} {y0 + r.uniform(-14,14):.0f}" for x in range(0, W + 1, 12)) + f" L{W} {H} Z"
        out.append(f'<path d="{d}" fill="{ink}" opacity="{a:.3f}"/>')
    elif p == "flow-field":
        for _ in range(90):
            x, y = r.uniform(0, W), r.uniform(0, H); pts = [f"M{x:.0f} {y:.0f}"]
            for _ in range(40):
                ang = math.sin(x / W * 4 + r.random() * .2) * math.pi + math.cos(y / H * 3) * math.pi
                x += math.cos(ang) * 12; y += math.sin(ang) * 12; pts.append(f"L{x:.0f} {y:.0f}")
            out.append(f'<path d="{" ".join(pts)}" fill="none" stroke="{ink}" stroke-width="1.2" opacity="{a:.3f}"/>')
    elif p == "topo-contour":
        cx, cy = r.uniform(W*.3, W*.7), r.uniform(H*.3, H*.7)
        for k in range(1, 18):
            # 半径扰动用整数谐波叠加:g(t) 以 2π 严格周期,首尾相位连续,闭合无接缝
            hs = [(h, r.uniform(0, 2 * math.pi), r.uniform(.3, 1) / h) for h in (2, 3, 5)]
            norm = sum(w for _, _, w in hs); R = k * min(W, H) * 0.045; N = 144
            g = lambda t: 0.5 + 0.5 * sum(w * math.sin(h * t + ph) for h, ph, w in hs) / norm
            d = " ".join(f"{'M' if i == 0 else 'L'}{cx + math.cos(t)*R*(0.8+0.4*g(t)):.1f} {cy + math.sin(t)*R*(0.8+0.4*g(t)):.1f}"
                         for i, t in enumerate(j * 2 * math.pi / N for j in range(N)))
            out.append(f'<path d="{d} Z" fill="none" stroke="{ink}" stroke-width="1" stroke-linejoin="round" opacity="{a:.3f}"/>')
    elif p == "bauhaus-geo":
        g = 4; cw, ch = W / g, H / g
        for i in range(g):
            for j in range(g):
                x, y = i * cw, j * ch; col = acc if r.random() < .2 else ink; k = r.randint(0, 2)
                if k == 0: out.append(f'<circle cx="{x+cw/2:.0f}" cy="{y+ch/2:.0f}" r="{min(cw,ch)*.4:.0f}" fill="{col}" opacity="{a:.3f}"/>')
                elif k == 1: out.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{cw/2:.0f}" height="{ch:.0f}" fill="{col}" opacity="{a:.3f}"/>')
                else: out.append(f'<polygon points="{x:.0f},{y+ch:.0f} {x+cw:.0f},{y+ch:.0f} {x+cw/2:.0f},{y:.0f}" fill="{col}" opacity="{a:.3f}"/>')
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# V2.2.8 声明式精密几何装饰原语（ticks / grid / array / waveform）
# --------------------------------------------------------------------------- #
def _esc(v) -> str:
    return _html.escape(str(v), quote=True)


def _num(v, default: float) -> float:
    try:
        if isinstance(v, bool):
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


def _int(v, default: int) -> int:
    try:
        if isinstance(v, bool):
            return default
        return int(round(float(v)))
    except (TypeError, ValueError):
        return default


def _flag(v, default: bool = False) -> bool:
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    s = str(v).strip().lower()
    if s in ("1", "true", "yes", "on", "y"):
        return True
    if s in ("0", "false", "no", "off", "n", ""):
        return False
    try:
        return float(s) != 0
    except ValueError:
        return default


def _build_ticks(P, W, H, ink, acc):
    out = []
    mode = str(P.get("mode") or "linear").strip().lower()
    if mode not in ("linear", "radial"):
        raise ValueError(f"ticks mode 须为 linear|radial，收到 {mode!r}")
    count = max(1, _int(P.get("count"), 24))
    major_every = _int(P.get("major_every"), 4)
    minor_len = max(0.5, _num(P.get("minor_len"), 10.0))
    major_len = max(1.0, _num(P.get("major_len"), 22.0))
    stroke = str(P.get("stroke") or ink)
    sw = max(0.2, _num(P.get("stroke_width"), 2.0))
    fs = max(4.0, _num(P.get("font_size"), 18.0))
    labels = P.get("labels")
    show_labels = bool(labels) if not isinstance(labels, (list, tuple, dict)) else len(labels) > 0

    def is_major(i: int) -> bool:
        return major_every > 0 and i % major_every == 0

    def label_for(i: int) -> str:
        if isinstance(labels, (list, tuple)) and labels:
            return str(labels[i]) if i < len(labels) else str(i)
        if isinstance(labels, dict):
            return str(labels.get(str(i), labels.get(i, i)))
        return str(i)

    if mode == "radial":
        cx, cy = W / 2.0, H / 2.0
        radius = max(1.0, _num(P.get("radius"), min(W, H) * 0.34))
        start = _num(P.get("start_deg"), 0.0)
        end = _num(P.get("end_deg"), 360.0)
        full = abs(end - start) >= 360.0 - 1e-6
        out.append(
            f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{radius:.2f}" fill="none" '
            f'stroke="{_esc(stroke)}" stroke-width="{sw * 0.5:.2f}" opacity="0.35" data-role="ticks-ring"/>')
        for i in range(count):
            frac = (i / count) if full else (i / (count - 1) if count > 1 else 0.0)
            deg = start + (end - start) * frac
            ang = math.radians(deg - 90.0)  # 0° 在正上方（表盘惯例）
            L = major_len if is_major(i) else minor_len
            x1, y1 = cx + math.cos(ang) * radius, cy + math.sin(ang) * radius
            x2, y2 = cx + math.cos(ang) * (radius - L), cy + math.sin(ang) * (radius - L)
            out.append(
                f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
                f'stroke="{_esc(stroke)}" stroke-width="{sw:.2f}" stroke-linecap="round" '
                f'data-role="tick" data-major="{1 if is_major(i) else 0}"/>')
            if show_labels and is_major(i):
                lr = radius + fs * 0.95
                tx, ty = cx + math.cos(ang) * lr, cy + math.sin(ang) * lr
                out.append(
                    f'<text x="{tx:.2f}" y="{ty + fs * 0.35:.2f}" fill="{_esc(stroke)}" '
                    f'font-size="{fs:.2f}" font-family="monospace" text-anchor="middle" '
                    f'data-role="tick-label">{_esc(label_for(i))}</text>')
        return out

    # linear ruler
    x0, x1 = W * 0.06, W * 0.94
    y = H * 0.5
    out.append(
        f'<line x1="{x0:.2f}" y1="{y:.2f}" x2="{x1:.2f}" y2="{y:.2f}" '
        f'stroke="{_esc(stroke)}" stroke-width="{sw * 0.6:.2f}" opacity="0.55" data-role="ticks-axis"/>')
    for i in range(count):
        frac = i / (count - 1) if count > 1 else 0.0
        x = x0 + (x1 - x0) * frac
        L = major_len if is_major(i) else minor_len
        out.append(
            f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{x:.2f}" y2="{y - L:.2f}" '
            f'stroke="{_esc(stroke)}" stroke-width="{sw:.2f}" stroke-linecap="round" '
            f'data-role="tick" data-major="{1 if is_major(i) else 0}"/>')
        if show_labels and is_major(i):
            out.append(
                f'<text x="{x:.2f}" y="{y + fs * 1.25:.2f}" fill="{_esc(stroke)}" '
                f'font-size="{fs:.2f}" font-family="monospace" text-anchor="middle" '
                f'data-role="tick-label">{_esc(label_for(i))}</text>')
    return out


def _build_grid(P, W, H, ink, acc):
    out = []
    cols = max(1, _int(P.get("cols"), 12))
    rows = max(1, _int(P.get("rows"), 8))
    sub = max(1, _int(P.get("subdivisions"), 4))
    stroke = str(P.get("stroke") or ink)
    opacity = max(0.0, min(1.0, _num(P.get("opacity"), 0.25)))
    mx = max(16.0, W * 0.06)
    my = max(16.0, H * 0.06)
    x0, y0, x1, y1 = mx, my, W - mx, H - my
    crosshair = _flag(P.get("crosshair"), False)
    cross_size = max(1.0, _num(P.get("cross_size"), 6.0))
    border = _flag(P.get("border"), False)
    coords = _flag(P.get("coords"), False)

    # 垂直网格线：主格 cols 等分，每格 sub 细分
    for j in range(cols * sub + 1):
        x = x0 + (x1 - x0) * j / (cols * sub)
        major = j % sub == 0
        op = opacity if major else opacity * 0.45
        w = 1.4 if major else 0.7
        out.append(
            f'<line x1="{x:.2f}" y1="{y0:.2f}" x2="{x:.2f}" y2="{y1:.2f}" '
            f'stroke="{_esc(stroke)}" stroke-width="{w:.2f}" opacity="{op:.3f}" '
            f'data-role="{"grid-major" if major else "grid-minor"}"/>')
    # 水平网格线
    for j in range(rows * sub + 1):
        y = y0 + (y1 - y0) * j / (rows * sub)
        major = j % sub == 0
        op = opacity if major else opacity * 0.45
        w = 1.4 if major else 0.7
        out.append(
            f'<line x1="{x0:.2f}" y1="{y:.2f}" x2="{x1:.2f}" y2="{y:.2f}" '
            f'stroke="{_esc(stroke)}" stroke-width="{w:.2f}" opacity="{op:.3f}" '
            f'data-role="{"grid-major" if major else "grid-minor"}"/>')
    # 十字丝：主格交点 + 画布中心
    if crosshair:
        for r_i in range(rows + 1):
            for c_i in range(cols + 1):
                cx = x0 + (x1 - x0) * c_i / cols
                cy = y0 + (y1 - y0) * r_i / rows
                out.append(
                    f'<line x1="{cx - cross_size:.2f}" y1="{cy:.2f}" x2="{cx + cross_size:.2f}" y2="{cy:.2f}" '
                    f'stroke="{_esc(stroke)}" stroke-width="1.1" opacity="{min(1.0, opacity * 2.2):.3f}" data-role="crosshair"/>')
                out.append(
                    f'<line x1="{cx:.2f}" y1="{cy - cross_size:.2f}" x2="{cx:.2f}" y2="{cy + cross_size:.2f}" '
                    f'stroke="{_esc(stroke)}" stroke-width="1.1" opacity="{min(1.0, opacity * 2.2):.3f}" data-role="crosshair"/>')
    if border:
        out.append(
            f'<rect x="{x0:.2f}" y="{y0:.2f}" width="{x1 - x0:.2f}" height="{y1 - y0:.2f}" '
            f'fill="none" stroke="{_esc(stroke)}" stroke-width="1.6" opacity="{min(1.0, opacity * 2.5):.3f}" '
            f'data-role="grid-border"/>')
    if coords:
        fs = max(8.0, min(18.0, W * 0.014))
        for c_i in range(cols + 1):
            x = x0 + (x1 - x0) * c_i / cols
            out.append(
                f'<text x="{x:.2f}" y="{y0 - 8:.2f}" fill="{_esc(stroke)}" opacity="0.85" '
                f'font-size="{fs:.1f}" font-family="monospace" text-anchor="middle" data-role="coord">{c_i}</text>')
        for r_i in range(rows + 1):
            y = y0 + (y1 - y0) * r_i / rows
            out.append(
                f'<text x="{x0 - 8:.2f}" y="{y + fs * 0.35:.2f}" fill="{_esc(stroke)}" opacity="0.85" '
                f'font-size="{fs:.1f}" font-family="monospace" text-anchor="end" data-role="coord">{r_i}</text>')
    return out


def _build_array(P, W, H, ink, acc):
    out = []
    mode = str(P.get("mode") or "linear").strip().lower()
    shape = str(P.get("shape") or "circle").strip().lower()
    if mode not in ("linear", "polar"):
        raise ValueError(f"array mode 须为 linear|polar，收到 {mode!r}")
    if shape not in ("circle", "rect", "line", "diamond", "cross"):
        raise ValueError(f"array shape 须为 circle|rect|line|diamond|cross，收到 {shape!r}")
    count = max(1, _int(P.get("count"), 12))
    radius = max(1.0, _num(P.get("radius"), min(W, H) * 0.32))
    size = max(1.0, _num(P.get("size"), 14.0))
    color = str(P.get("color") or ink)
    rotate_tangent = _flag(P.get("rotate_tangent"), False)
    scale_ramp = P.get("scale_ramp")
    opacity_ramp = P.get("opacity_ramp")
    base_opacity = max(0.0, min(1.0, _num(P.get("opacity"), 0.9)))
    ramp_scale_on = _flag(scale_ramp, False)
    ramp_op_on = _flag(opacity_ramp, False)

    def t_at(i: int) -> float:
        return i / (count - 1) if count > 1 else 0.5

    def item(cx: float, cy: float, i: int, rot: float):
        t = t_at(i)
        s = size * ((0.55 + 0.85 * t) if ramp_scale_on else 1.0)
        op = (0.25 + 0.70 * t) if ramp_op_on else base_opacity
        tr = f' transform="rotate({rot:.2f} {cx:.2f} {cy:.2f})"' if abs(rot) > 1e-6 else ""
        if shape == "circle":
            return (f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{s / 2:.2f}" fill="{_esc(color)}" '
                    f'opacity="{op:.3f}" data-role="array-item" data-shape="circle"/>')
        if shape == "rect":
            return (f'<rect x="{cx - s / 2:.2f}" y="{cy - s / 2:.2f}" width="{s:.2f}" height="{s:.2f}" '
                    f'fill="{_esc(color)}" opacity="{op:.3f}"{tr} data-role="array-item" data-shape="rect"/>')
        if shape == "diamond":
            pts = [(cx, cy - s * 0.72), (cx + s * 0.62, cy), (cx, cy + s * 0.72), (cx - s * 0.62, cy)]
            pstr = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
            return (f'<polygon points="{pstr}" fill="{_esc(color)}" opacity="{op:.3f}"{tr} '
                    f'data-role="array-item" data-shape="diamond"/>')
        if shape == "line":
            return (f'<line x1="{cx - s:.2f}" y1="{cy:.2f}" x2="{cx + s:.2f}" y2="{cy:.2f}" '
                    f'stroke="{_esc(color)}" stroke-width="{max(1.0, s * 0.16):.2f}" stroke-linecap="round" '
                    f'opacity="{op:.3f}"{tr} data-role="array-item" data-shape="line"/>')
        # cross
        out1 = (f'<g opacity="{op:.3f}"{tr} data-role="array-item" data-shape="cross">'
                f'<line x1="{cx - s * 0.7:.2f}" y1="{cy:.2f}" x2="{cx + s * 0.7:.2f}" y2="{cy:.2f}" '
                f'stroke="{_esc(color)}" stroke-width="{max(1.0, s * 0.14):.2f}" stroke-linecap="round"/>'
                f'<line x1="{cx:.2f}" y1="{cy - s * 0.7:.2f}" x2="{cx:.2f}" y2="{cy + s * 0.7:.2f}" '
                f'stroke="{_esc(color)}" stroke-width="{max(1.0, s * 0.14):.2f}" stroke-linecap="round"/>'
                f'</g>')
        return out1

    if mode == "polar":
        cx, cy = W / 2.0, H / 2.0
        for i in range(count):
            ang = 2.0 * math.pi * i / count - math.pi / 2.0
            x = cx + math.cos(ang) * radius
            y = cy + math.sin(ang) * radius
            deg = math.degrees(ang)
            rot = deg + 90.0 if rotate_tangent else 0.0
            out.append(item(x, y, i, rot))
        return out

    cols = _int(P.get("cols"), 0)
    rows = _int(P.get("rows"), 0)
    if cols > 0:
        cols = max(1, cols)
        rows = max(1, rows) if rows > 0 else max(1, math.ceil(count / cols))
    elif rows > 0:
        rows = max(1, rows)
        cols = max(1, math.ceil(count / rows))
    else:
        cols = max(1, math.ceil(math.sqrt(count)))
        rows = max(1, math.ceil(count / cols))
    pad_x = max(size, W * 0.10)
    pad_y = max(size, H * 0.10)
    gx0, gx1 = pad_x, W - pad_x
    gy0, gy1 = pad_y, H - pad_y
    for i in range(count):
        c_i = i % cols
        r_i = i // cols
        x = (gx0 + (gx1 - gx0) * c_i / (cols - 1)) if cols > 1 else W / 2.0
        y = (gy0 + (gy1 - gy0) * r_i / (rows - 1)) if rows > 1 else H / 2.0
        out.append(item(x, y, i, 0.0))
    return out


def _harmonics(v):
    if isinstance(v, (list, tuple)):
        vals = [abs(_num(a, 1.0)) for a in v if _num(a, 0) != 0]
        return vals or [1.0]
    if isinstance(v, dict):
        vals = [abs(_num(a, 1.0)) for a in v.values() if _num(a, 0) != 0]
        return vals or [1.0]
    if isinstance(v, str):
        s = v.strip()
        try:
            if s.startswith("["):
                return _harmonics(json.loads(s))
            if s.isdigit():
                n = max(1, int(s))
                return [1.0 / k for k in range(1, n + 1)]
            parts = [p.strip() for p in s.split(",") if p.strip()]
            vals = [abs(_num(p, 1.0)) for p in parts if _num(p, 0) != 0]
            if vals:
                return vals
        except (ValueError, TypeError):
            pass
    n = max(1, _int(v, 4))
    return [1.0 / k for k in range(1, n + 1)]


def _build_waveform(P, W, H, ink, acc):
    out = []
    mode = str(P.get("mode") or "sine").strip().lower()
    if mode not in ("sine", "am", "harmonic", "bars"):
        raise ValueError(f"waveform mode 须为 sine|am|harmonic|bars，收到 {mode!r}")
    freq = _num(P.get("freq"), 3.0)
    mod_freq = _num(P.get("mod_freq"), 1.0)
    amp = _num(P.get("amp"), 0.28)
    amp_px = abs(amp) * H if abs(amp) <= 1.0 else abs(amp)
    amp_px = max(1.0, amp_px)
    samples = max(2, min(2000, _int(P.get("samples"), 240)))
    phase = math.radians(_num(P.get("phase"), 0.0))
    stroke = str(P.get("stroke") or ink)
    sw = max(0.5, _num(P.get("stroke_width"), 2.0))
    fill_under = _flag(P.get("fill_under"), False)
    amps = _harmonics(P.get("harmonics", 4)) if mode == "harmonic" else [1.0]
    norm = sum(amps) or 1.0

    def sample(t: float) -> float:
        if mode == "sine":
            return math.sin(2.0 * math.pi * freq * t + phase)
        if mode == "am":
            return (0.55 + 0.45 * math.sin(2.0 * math.pi * mod_freq * t + phase)) * math.sin(2.0 * math.pi * freq * t + phase * 0.5)
        if mode == "harmonic":
            return sum(a * math.sin(2.0 * math.pi * (k + 1) * freq * t + phase * (k + 1))
                       for k, a in enumerate(amps)) / norm
        # bars: abs envelope
        return abs(math.sin(2.0 * math.pi * freq * t + phase)) * (0.55 + 0.45 * abs(math.sin(2.0 * math.pi * mod_freq * t)))

    x0, x1 = W * 0.06, W * 0.94
    mid = H * 0.5
    span = x1 - x0

    if mode == "bars":
        n = samples
        cell = span / n
        bw = max(0.8, cell * 0.62)
        for i in range(n):
            t = (i + 0.5) / n
            v = sample(t)
            h = max(2.0, min(1.0, v) * amp_px)
            x = x0 + span * i / n
            out.append(
                f'<rect x="{x:.2f}" y="{mid - h:.2f}" width="{bw:.2f}" height="{h * 2:.2f}" '
                f'rx="{bw * 0.25:.2f}" fill="{_esc(stroke)}" opacity="0.85" data-role="bar"/>')
        return out

    pts = []
    for i in range(samples):
        t = i / (samples - 1)
        v = max(-1.4, min(1.4, sample(t)))
        pts.append((x0 + span * t, mid - amp_px * v))
    d = "M " + " L ".join(f"{x:.2f} {y:.2f}" for x, y in pts)
    out.append(
        f'<line x1="{x0:.2f}" y1="{mid:.2f}" x2="{x1:.2f}" y2="{mid:.2f}" '
        f'stroke="{_esc(stroke)}" stroke-width="{sw * 0.5:.2f}" opacity="0.3" data-role="waveform-axis"/>')
    if fill_under:
        df = d + f" L {x1:.2f} {mid:.2f} L {x0:.2f} {mid:.2f} Z"
        out.append(
            f'<path d="{df}" fill="{_esc(stroke)}" opacity="0.18" data-role="waveform-fill"/>')
    out.append(
        f'<path d="{d}" fill="none" stroke="{_esc(stroke)}" stroke-width="{sw:.2f}" '
        f'stroke-linecap="round" stroke-linejoin="round" data-role="waveform"/>')
    return out


def build_declarative(p: str, P: dict, W: int, H: int, ink: str, acc: str) -> str:
    if p == "ticks":
        out = _build_ticks(P, W, H, ink, acc)
    elif p == "grid":
        out = _build_grid(P, W, H, ink, acc)
    elif p == "array":
        out = _build_array(P, W, H, ink, acc)
    elif p == "waveform":
        out = _build_waveform(P, W, H, ink, acc)
    else:
        raise ValueError(f"unknown pattern {p!r}")
    return "\n".join(out)


NEW_OPTS = [
    ("mode", "--mode"), ("count", "--count"), ("major_every", "--major-every"),
    ("minor_len", "--minor-len"), ("major_len", "--major-len"), ("start_deg", "--start-deg"),
    ("end_deg", "--end-deg"), ("radius", "--radius"), ("labels", "--labels"),
    ("stroke", "--stroke"), ("stroke_width", "--stroke-width"), ("font_size", "--font-size"),
    ("cols", "--cols"), ("rows", "--rows"), ("subdivisions", "--subdivisions"),
    ("crosshair", "--crosshair"), ("cross_size", "--cross-size"), ("border", "--border"),
    ("coords", "--coords"), ("opacity", "--opacity"), ("shape", "--shape"), ("size", "--size"),
    ("rotate_tangent", "--rotate-tangent"), ("scale_ramp", "--scale-ramp"),
    ("opacity_ramp", "--opacity-ramp"), ("color", "--color"), ("freq", "--freq"),
    ("mod_freq", "--mod-freq"), ("harmonics", "--harmonics"), ("amp", "--amp"),
    ("samples", "--samples"), ("phase", "--phase"), ("fill_under", "--fill-under"),
]
_FLAG_OPTS = {"labels", "crosshair", "border", "coords", "rotate_tangent", "fill_under"}
_OPTIONAL_VALUE_OPTS = {"scale_ramp", "opacity_ramp"}


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    handled, argv, _flags = contract.prehandle_argv(
        list(sys.argv[1:]), script="procedural_svg.py", schema=SVG_SCHEMA, example=SVG_EXAMPLE)
    if handled is not None:
        return handled
    explicit = {tok.split("=", 1)[0] for tok in argv if tok.startswith("--")}
    p = argparse.ArgumentParser(description="artboard 程序化 SVG 纹理/精密装饰")
    p.add_argument("pattern", nargs="?")
    p.add_argument("--list", action="store_true")
    p.add_argument("--spec", default="", help="声明式 JSON 参数（JSON 字符串或 JSON 文件路径）")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--bg", default="#F6F1E7")
    p.add_argument("--ink", default="#1F1A17")
    p.add_argument("--accent", default="#A92B23")
    p.add_argument("--intensity", choices=list(ALPHA), default="subtle")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1440)
    p.add_argument("--out", default="")
    for dest, opt in NEW_OPTS:
        if dest in _FLAG_OPTS:
            p.add_argument(opt, dest=dest, action="store_true", default=None)
        elif dest in _OPTIONAL_VALUE_OPTS:
            p.add_argument(opt, dest=dest, nargs="?", const="true", default=None)
        else:
            p.add_argument(opt, dest=dest, default=None)
    a = p.parse_args(argv)
    if a.list or (not a.pattern and not a.spec):
        emit({"ok": True, "cmd": "list", "patterns": PATTERNS})
        return 0

    # ── 加载 --spec（JSON 字符串或 JSON 文件）与 CLI 参数合并，CLI 显式参数优先 ──
    spec = {}
    if a.spec:
        try:
            if os.path.isfile(a.spec):
                with open(a.spec, encoding="utf-8-sig") as f:
                    obj = json.load(f)
            else:
                obj = json.loads(a.spec)
            if not isinstance(obj, dict):
                raise ValueError("顶层须为 JSON 对象")
            spec = {str(k).replace("-", "_"): v for k, v in obj.items()}
            for nested_key in ("params", "options", "args"):
                nested = spec.get(nested_key)
                if isinstance(nested, dict):
                    for k, v in nested.items():
                        spec[str(k).replace("-", "_")] = v
        except Exception as exc:  # noqa: BLE001
            emit({"ok": False, "error": "BAD_SPEC", "detail": f"{type(exc).__name__}: {exc}",
                  "hint": "--spec 需为 JSON 对象字符串，或指向合法 JSON 对象的文件路径"})
            return 1

    def val(dest: str, opt: str, default):
        if opt in explicit:
            got = getattr(a, dest, None)
            if got is not None:
                return got
        for key in (dest, dest.replace("_", "-")):
            if key in spec:
                return spec[key]
        got = getattr(a, dest, None)
        return default if got is None else got

    pattern = (a.pattern or spec.get("pattern") or spec.get("name")
               or spec.get("primitive") or spec.get("kind") or spec.get("type"))
    if not pattern:
        emit({"ok": False, "error": "BAD_SPEC", "detail": "缺少 pattern（位置参数或 spec.pattern）"})
        return 1
    pattern = str(pattern).strip()
    if pattern not in PATTERNS:
        emit({"ok": False, "error": "UNKNOWN_PATTERN", "hint": f"可选 {', '.join(PATTERNS)}"})
        return 1

    W = max(16, _int(val("width", "--width", 1080), 1080))
    H = max(16, _int(val("height", "--height", 1440), 1440))
    seed = _int(val("seed", "--seed", 1), 1)
    bg = str(val("bg", "--bg", "#F6F1E7") or "#F6F1E7")
    ink = str(val("ink", "--ink", "#1F1A17") or "#1F1A17")
    accent = str(val("accent", "--accent", "#A92B23") or "#A92B23")
    intensity = str(val("intensity", "--intensity", "subtle") or "subtle")
    if intensity not in ALPHA:
        emit({"ok": False, "error": "BAD_SPEC", "detail": f"intensity 须为 {', '.join(ALPHA)}，收到 {intensity!r}"})
        return 1
    out = str(val("out", "--out", "") or "") or f"{pattern}-{seed}.svg"

    P = {}
    for dest, opt in NEW_OPTS:
        v = val(dest, opt, None)
        if v is not None:
            P[dest] = v

    if pattern in DECLARATIVE:
        try:
            body = build_declarative(pattern, P, W, H, ink, accent)
        except ValueError as exc:
            emit({"ok": False, "error": "BAD_SPEC", "pattern": pattern, "detail": str(exc)})
            return 1
    else:
        body = build(pattern, random.Random(seed), W, H, ink, accent, ALPHA[intensity])

    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="procedural" data-pattern="{_esc(pattern)}" data-seed="{seed}" '
           f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" aria-hidden="true">\n'
           f'<rect width="{W}" height="{H}" fill="{_esc(bg)}"/>\n{body}\n</svg>\n')
    try:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(svg)
    except OSError as exc:
        emit({"ok": False, "error": "BAD_OUTPUT", "detail": f"{out}: {exc}"})
        return 1
    emit({"ok": True, "cmd": "procedural_svg", "pattern": pattern, "seed": seed,
          "intensity": intensity, "out": out, "bytes": len(svg.encode("utf-8")),
          "spec_applied": bool(a.spec)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
