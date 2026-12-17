"""artboard V2.2.3 手工印刷质感与程序化纹理工具箱（稳定 --seed；stdout 单行 JSON）。

吸收 perfect-freehand（变压力笔画轮廓多边形）、rough.js（抖动双线/排线填充）、
p5.riso（半调加网 / 随机颗粒 / 多色孔版叠印）算法，生成可直接叠进 HTML/CSS
海报的透明 PNG 图层或清晰 SVG：

  python scripts/procedural_fx.py brush-stroke --preset highlighter --out swipe.png
  python scripts/procedural_fx.py brush-stroke --preset dry-brush --out dry.svg
  python scripts/procedural_fx.py torn-paper --out torn.png --edge all --seed 7
  python scripts/procedural_fx.py paper-crumple --out crease.png --paper kraft
  python scripts/procedural_fx.py riso-grain --out riso.png --style chromatic
  python scripts/procedural_fx.py tape --out tape.png --text "2026 限定"
  python scripts/procedural_fx.py ascii-field --field radial --out ascii.svg
  python scripts/procedural_fx.py rough-frame --shape rect --fill "#FFD9A0" --out frame.svg

失败时仍输出单行 {"ok": false, "error": ...} JSON，退出码 1。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import glob
from xml.sax.saxutils import escape as xml_escape

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CliError(Exception):
    def __init__(self, code: str, message: str = "", **extra):
        super().__init__(message or code)
        self.code = code
        self.message = message
        self.extra = extra


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise CliError("BAD_ARGS", message)


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False), flush=True)


def fmt(v: float, places: int = 2) -> str:
    s = f"{float(v):.{places}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


_NAMED = {
    "white": (255, 255, 255, 255), "black": (0, 0, 0, 255),
    "red": (255, 0, 0, 255), "yellow": (255, 255, 0, 255),
    "blue": (0, 0, 255, 255), "green": (0, 128, 0, 255),
}


def parse_color(value, allow_none: bool = True):
    if value is None:
        if allow_none:
            return None
        raise CliError("BAD_COLOR", "缺少颜色值")
    s = str(value).strip()
    if s.lower() in ("transparent", "none", ""):
        if allow_none:
            return None
        raise CliError("BAD_COLOR", f"颜色不能为空或透明: {value!r}")
    if s.lower() in _NAMED:
        return _NAMED[s.lower()]
    if s.startswith("#"):
        h = s[1:]
    elif len(s) in (3, 4, 6, 8) and all(c in "0123456789abcdefABCDEF" for c in s):
        h = s
    else:
        raise CliError("BAD_COLOR", f"无效颜色: {value!r}")
    if len(h) == 3:
        h = "".join(c * 2 for c in h) + "ff"
    elif len(h) == 4:
        h = "".join(c * 2 for c in h)
    elif len(h) == 6:
        h = h + "ff"
    elif len(h) != 8:
        raise CliError("BAD_COLOR", f"无效颜色: {value!r}")
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4, 6))
    except ValueError as exc:
        raise CliError("BAD_COLOR", f"无效颜色: {value!r}") from exc


def css_hex(c, with_alpha: bool = False) -> str:
    if c is None:
        return "none"
    if with_alpha and c[3] < 255:
        return f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}{c[3]:02x}"
    return f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}"


def resolve_font(font: str) -> str:
    if font and os.path.isfile(font):
        return font
    if font:
        for ext in ("ttf", "otf", "TTF", "OTF"):
            hit = sorted(glob.glob(os.path.join(ROOT, "fonts", font, f"*.{ext}")))
            if hit:
                return hit[0]
    raise CliError("FONT_NOT_FOUND", f"字体未找到: {font}")


def ensure_parent(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def write_text(path: str, text: str) -> int:
    ensure_parent(path)
    data = text.encode("utf-8")
    with open(path, "wb") as fh:
        fh.write(data)
    return len(data)


def save_png(img: Image.Image, path: str) -> int:
    ensure_parent(path)
    img.save(path, format="PNG")
    return os.path.getsize(path)


def out_format(out: str, allowed: tuple[str, ...]) -> str:
    low = out.lower()
    for ext in allowed:
        if low.endswith("." + ext):
            return ext
    raise CliError("BAD_OUTPUT", f"输出文件需以 {'/'.join('.' + a for a in allowed)} 结尾: {out}")


def check_dims(w: int, h: int, max_side: int = 8000) -> None:
    if w <= 0 or h <= 0:
        raise CliError("BAD_ARGS", f"width/height 必须为正整数: {w}x{h}")
    if w > max_side or h > max_side:
        raise CliError("BAD_ARGS", f"尺寸过大（上限 {max_side}px）: {w}x{h}")


def shift2d(arr: np.ndarray, dx: int, dy: int) -> np.ndarray:
    out = np.zeros_like(arr)
    h, w = arr.shape[:2]
    if abs(dx) >= w or abs(dy) >= h:
        return out
    xs0, xs1 = max(0, -dx), min(w, w - dx)
    ys0, ys1 = max(0, -dy), min(h, h - dy)
    xd0, xd1 = max(0, dx), min(w, w + dx)
    yd0, yd1 = max(0, dy), min(h, h + dy)
    out[yd0:yd1, xd0:xd1] = arr[ys0:ys1, xs0:xs1]
    return out


def resize_float_mask(mask: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    img = Image.fromarray((np.clip(mask, 0.0, 1.0) * 255.0).astype(np.uint8), "L")
    return np.asarray(img.resize(size, Image.Resampling.LANCZOS), dtype=np.float32) / 255.0


def resize_l_premult(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    a = arr[..., 3:4] / 255.0
    prem = np.concatenate([arr[..., :3] * a, arr[..., 3:4]], axis=-1)
    chans = []
    for i in range(4):
        ch = Image.fromarray(np.clip(prem[..., i], 0, 255).astype(np.uint8), "L")
        chans.append(np.asarray(ch.resize(size, Image.Resampling.LANCZOS), dtype=np.float32))
    out = np.stack(chans, axis=-1)
    a2 = out[..., 3:4] / 255.0
    rgb = np.where(a2 > 1e-4, out[..., :3] / np.maximum(a2, 1e-4), 0.0)
    res = np.concatenate([np.clip(rgb, 0, 255), np.clip(out[..., 3:4], 0, 255)], axis=-1)
    return Image.fromarray(res.astype(np.uint8), "RGBA")


def rgba_arrays_from_layers(W: int, H: int, layers: list[tuple[np.ndarray, tuple, float]]) -> Image.Image:
    """按顺序把 (alpha_mask HxW, (r,g,b), opacity) 合成为透明 RGBA 图像。"""
    rgb = np.zeros((H, W, 3), dtype=np.float32)
    alpha = np.zeros((H, W), dtype=np.float32)
    for mask, col, opacity in layers:
        sa = np.clip(mask * opacity, 0.0, 1.0)
        cf = np.array([col[0] / 255.0, col[1] / 255.0, col[2] / 255.0], dtype=np.float32)
        out_a = sa + alpha * (1.0 - sa)
        num = cf.reshape(1, 1, 3) * sa[..., None] + rgb * alpha[..., None] * (1.0 - sa[..., None])
        rgb = np.where(out_a[..., None] > 1e-6, num / np.maximum(out_a[..., None], 1e-6), 0.0)
        alpha = out_a
    arr = np.concatenate([np.clip(rgb, 0, 1) * 255.0, np.clip(alpha, 0, 1)[..., None] * 255.0], axis=-1)
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


# --------------------------------------------------------------------------- #
# 程序化噪声工具（确定性）与折痕光照
# --------------------------------------------------------------------------- #
def value_noise_2d(shape: tuple[int, int], seed: int, cells=(8, 8), octaves: int = 4,
                   persistence: float = 0.5) -> np.ndarray:
    """多倍频 value noise（双线性/双三次上采样），返回 0..1。cells=(网格行数, 网格列数)。"""
    rng = np.random.default_rng(seed)
    h, w = shape
    total = np.zeros((h, w), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    cy, cx = float(cells[0]), float(cells[1])
    for _ in range(max(1, octaves)):
        gh, gw = max(2, int(round(cy))), max(2, int(round(cx)))
        small = rng.random((gh, gw)).astype(np.float32)
        img = Image.fromarray((small * 255.0).astype(np.uint8), "L").resize(
            (w, h), Image.Resampling.BICUBIC)
        total += (np.asarray(img, dtype=np.float32) / 255.0) * amp
        norm += amp
        amp *= persistence
        cx *= 2.0
        cy *= 2.0
    arr = total / max(norm, 1e-6)
    mn, mx = float(arr.min()), float(arr.max())
    if mx > mn:
        arr = (arr - mn) / (mx - mn)
    return np.clip(arr, 0.0, 1.0).astype(np.float32)


def fbm_1d(n: int, seed: int, octaves: int = 5, persistence: float = 0.55,
           base_freq: int = 3) -> np.ndarray:
    rng = np.random.default_rng(seed)
    total = np.zeros(n, dtype=np.float64)
    amp = 1.0
    norm = 0.0
    freq = float(base_freq)
    for _ in range(octaves):
        k = max(2, int(round(freq))) + 1
        pts = rng.random(k)
        pos = np.linspace(0.0, k - 1.0, n)
        i = np.floor(pos).astype(int)
        i = np.minimum(i, k - 2)
        u = pos - i
        u = (1.0 - np.cos(u * np.pi)) / 2.0
        total += (pts[i] * (1 - u) + pts[i + 1] * u) * amp
        norm += amp
        amp *= persistence
        freq *= 2.0
    arr = total / max(norm, 1e-9)
    mn, mx = float(arr.min()), float(arr.max())
    return (arr - mn) / (mx - mn) if mx > mn else np.zeros(n)


def crumple_shade(W: int, H: int, seed: int, strength: float = 1.0,
                  folds: int = 32) -> np.ndarray:
    """生成揉皱纸折痕光照图（0.4..1.5 的亮度系数），Voronoi 折面 + 随机折线脊。"""
    rng = np.random.default_rng(seed)
    work = 2 if max(W, H) > 720 else 1
    Ww, Hw = max(48, W // work), max(48, H // work)
    yy, xx = np.mgrid[0:Hw, 0:Ww].astype(np.float32)
    n_cells = 18
    cx = rng.uniform(-0.12, 1.12, n_cells) * Ww
    cy = rng.uniform(-0.12, 1.12, n_cells) * Hw
    f1 = np.full((Hw, Ww), np.inf, dtype=np.float32)
    f2 = np.full((Hw, Ww), np.inf, dtype=np.float32)
    idx = np.zeros((Hw, Ww), dtype=np.int32)
    for k in range(n_cells):
        d = (xx - cx[k]) ** 2 + (yy - cy[k]) ** 2
        closer = d < f1
        f2 = np.where(closer, f1, np.minimum(f2, d))
        idx = np.where(closer, k, idx)
        f1 = np.where(closer, d, f1)
    f1 = np.sqrt(f1)
    f2 = np.sqrt(f2)
    pa = rng.uniform(-0.55, 0.55, n_cells).astype(np.float32)
    pb = rng.uniform(-0.55, 0.55, n_cells).astype(np.float32)
    pc = rng.uniform(-0.45, 0.45, n_cells).astype(np.float32)
    height = (pa[idx] * (xx - Ww / 2.0) / Ww
              + pb[idx] * (yy - Hw / 2.0) / Hw + pc[idx])
    mdim = float(min(Ww, Hw))
    for _ in range(max(0, int(folds))):
        ang = rng.uniform(0.0, math.pi)
        px = rng.uniform(0.0, Ww)
        py = rng.uniform(0.0, Hw)
        dist = (xx - px) * math.cos(ang) + (yy - py) * math.sin(ang)
        width = rng.uniform(0.07, 0.22) * mdim
        amp = rng.uniform(0.18, 0.50) * (1.0 if rng.random() < 0.5 else -1.0)
        ridge = np.maximum(0.0, 1.0 - np.abs(dist) / width)
        height += amp * ridge * ridge
    nx = (xx / max(1.0, Ww - 1) - 0.5) * 2.0
    ny = (yy / max(1.0, Hw - 1) - 0.5) * 2.0
    height += 0.16 * np.sin(nx * 2.3 + 0.6) * np.cos(ny * 1.9 - 0.5)
    gy, gx = np.gradient(height)
    k = mdim * 1.15
    nx_n = -gx * k
    ny_n = -gy * k
    nz = np.ones_like(nx_n)
    ln = np.sqrt(nx_n ** 2 + ny_n ** 2 + nz ** 2)
    nx_n /= ln
    ny_n /= ln
    nz /= ln
    light = np.array([-0.42, -0.56, 0.715], dtype=np.float32)
    light /= np.linalg.norm(light)
    lam = np.clip(nx_n * light[0] + ny_n * light[1] + nz * light[2], 0.0, 1.0)
    shade = 1.0 + (lam - float(light[2])) * 1.95 * strength
    boundary = np.exp(-((f2 - f1) / max(0.8, mdim * 0.004)) ** 2)
    shade *= (1.0 - 0.20 * strength * boundary)
    shade = np.clip(shade, 0.42, 1.52)
    # 编码到 8bit 再放大（保留浮点范围）
    lo, hi = 0.35, 1.60
    enc = np.clip((shade - lo) / (hi - lo), 0.0, 1.0)
    enc_img = Image.fromarray((enc * 255.0).astype(np.uint8), "L").resize(
        (W, H), Image.Resampling.BICUBIC)
    full = np.asarray(enc_img, dtype=np.float32) / 255.0 * (hi - lo) + lo
    return full.astype(np.float32)


# --------------------------------------------------------------------------- #
# perfect-freehand 移植（变压力笔画 → 轮廓多边形）
# --------------------------------------------------------------------------- #
def _pf_simulate_pressure(prev_pressure: float, distance: float, size: float) -> float:
    sp = min(1.0, distance / max(size, 1e-6))
    rp = min(1.0, 1.0 - sp)
    return min(1.0, prev_pressure + (rp - prev_pressure) * (sp * 0.275))


def _pf_radius(size: float, thinning: float, pressure: float, easing) -> float:
    return size * easing(0.5 - thinning * (0.5 - pressure))


def _pf_lrp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _pf_dist(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _pf_unit(v):
    l = math.hypot(v[0], v[1])
    return (v[0] / l, v[1] / l) if l > 0 else (0.0, 0.0)


def _pf_per(v):
    return (v[1], -v[0])


def _pf_dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _pf_rot_around(a, c, r):
    s, co = math.sin(r), math.cos(r)
    px, py = a[0] - c[0], a[1] - c[1]
    return (px * co - py * s + c[0], px * s + py * co + c[1])


def _pf_add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def _pf_sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _pf_mul(a, s):
    return (a[0] * s, a[1] * s)


def get_stroke_points(points, options: dict) -> list[dict]:
    streamline = float(options.get("streamline", 0.5))
    size = float(options.get("size", 16))
    is_complete = bool(options.get("last", False))
    if not points:
        return []
    t = 0.15 + (1.0 - streamline) * 0.85
    pts = []
    for p in points:
        if isinstance(p, dict):
            pr = p.get("pressure")
            pts.append([float(p["x"]), float(p["y"]), pr])
        else:
            pr = p[2] if len(p) > 2 else None
            pts.append([float(p[0]), float(p[1]), pr])
    if len(pts) == 1:
        pts.append([pts[0][0] + 1.0, pts[0][1] + 1.0, pts[0][2]])
    elif len(pts) == 2:
        first, last = pts[0], pts[1]
        pts = [first]
        for i in range(1, 5):
            pts.append([first[0] + (last[0] - first[0]) * i / 4.0,
                        first[1] + (last[1] - first[1]) * i / 4.0,
                        first[2] if len(last) < 3 or last[2] is None else
                        (first[2] if first[2] is not None else last[2])])
    p0 = pts[0]
    stroke_points = [{
        "point": (p0[0], p0[1]),
        "pressure": p0[2] if (p0[2] is not None and p0[2] >= 0) else 0.25,
        "vector": (1.0, 1.0), "distance": 0.0, "runningLength": 0.0,
    }]
    has_min = False
    running = 0.0
    prev = stroke_points[0]
    max_i = len(pts) - 1
    for i in range(1, len(pts)):
        if is_complete and i == max_i:
            point = (pts[i][0], pts[i][1])
        else:
            point = _pf_lrp(prev["point"], (pts[i][0], pts[i][1]), t)
        if point == prev["point"]:
            continue
        distance = _pf_dist(point, prev["point"])
        running += distance
        if i < max_i and not has_min:
            if running < size:
                continue
            has_min = True
        vec = _pf_unit((prev["point"][0] - point[0], prev["point"][1] - point[1]))
        pr = pts[i][2] if (pts[i][2] is not None and pts[i][2] >= 0) else 0.5
        prev = {"point": point, "pressure": pr, "vector": vec,
                "distance": distance, "runningLength": running}
        stroke_points.append(prev)
    stroke_points[0]["vector"] = stroke_points[1]["vector"] if len(stroke_points) > 1 else (0.0, 0.0)
    return stroke_points


def get_stroke_outline_points(points: list[dict], options: dict) -> list[tuple[float, float]]:
    FIXED_PI = math.pi + 0.0001
    size = float(options.get("size", 16))
    smoothing = float(options.get("smoothing", 0.5))
    thinning = float(options.get("thinning", 0.5))
    should_sim = bool(options.get("simulatePressure", True))
    easing = options.get("easing") or (lambda t: t)
    start = options.get("start") or {}
    end = options.get("end") or {}
    is_complete = bool(options.get("last", False))
    cap_start = bool(start.get("cap", True))
    cap_end = bool(end.get("cap", True))
    taper_start_ease = start.get("easing") or (lambda t: t * (2.0 - t))
    taper_end_ease = end.get("easing") or (lambda t: 1.0 - (1.0 - t) ** 3)
    if not points or size <= 0:
        return []
    total_length = points[-1]["runningLength"]

    def taper_distance(taper, total):
        if taper is False or taper is None:
            return 0.0
        if taper is True:
            return max(size, total)
        return float(taper)

    taper_start = taper_distance(start.get("taper"), total_length)
    taper_end = taper_distance(end.get("taper"), total_length)
    min_distance = (size * smoothing) ** 2
    left_pts: list[tuple[float, float]] = []
    right_pts: list[tuple[float, float]] = []
    prev_pressure = points[0]["pressure"]
    for curr in points[:10]:
        pr = _pf_simulate_pressure(prev_pressure, curr["distance"], size) if should_sim else curr["pressure"]
        prev_pressure = (prev_pressure + pr) / 2.0
    prev_pressure = prev_pressure
    radius = _pf_radius(size, thinning, points[-1]["pressure"], easing)
    first_radius = None
    prev_vector = points[0]["vector"]
    prev_left = points[0]["point"]
    prev_right = prev_left
    is_prev_sharp = False

    for i, sp in enumerate(points):
        pressure = sp["pressure"]
        point = sp["point"]
        vector = sp["vector"]
        distance = sp["distance"]
        running = sp["runningLength"]
        is_last = i == len(points) - 1
        if not is_last and total_length - running < 3:
            continue
        if thinning:
            if should_sim:
                pressure = _pf_simulate_pressure(prev_pressure, distance, size)
            radius = _pf_radius(size, thinning, pressure, easing)
        else:
            radius = size / 2.0
        if first_radius is None:
            first_radius = radius
        if taper_start > 0 and running < taper_start:
            ts = taper_start_ease(running / taper_start)
        else:
            ts = 1.0
        if taper_end > 0 and total_length - running < taper_end:
            te = taper_end_ease((total_length - running) / taper_end)
        else:
            te = 1.0
        radius = max(0.01, radius * min(ts, te))
        next_vector = points[i + 1]["vector"] if not is_last else vector
        next_dpr = _pf_dot(vector, next_vector) if not is_last else 1.0
        prev_dpr = _pf_dot(vector, prev_vector)
        is_point_sharp = prev_dpr < 0 and not is_prev_sharp
        is_next_sharp = next_dpr is not None and next_dpr < 0
        if is_point_sharp or is_next_sharp:
            offset = _pf_mul(_pf_per(prev_vector), radius)
            for k in range(14):
                t = k / 13.0
                tl = _pf_rot_around(_pf_sub(point, offset), point, FIXED_PI * t)
                left_pts.append(tl)
                tr = _pf_rot_around(_pf_add(point, offset), point, FIXED_PI * -t)
                right_pts.append(tr)
            prev_left, prev_right = tl, tr
            if is_next_sharp:
                is_prev_sharp = True
            continue
        is_prev_sharp = False
        if is_last:
            offset = _pf_mul(_pf_per(vector), radius)
            left_pts.append(_pf_sub(point, offset))
            right_pts.append(_pf_add(point, offset))
            continue
        # lrp(nextVector, vector, nextDpr)
        off_v = _pf_lrp(next_vector, vector, next_dpr)
        offset = _pf_mul(_pf_per(off_v), radius)
        temp_left = _pf_sub(point, offset)
        if i <= 1 or ((prev_left[0] - temp_left[0]) ** 2 + (prev_left[1] - temp_left[1]) ** 2) > min_distance:
            left_pts.append(temp_left)
            prev_left = temp_left
        temp_right = _pf_add(point, offset)
        if i <= 1 or ((prev_right[0] - temp_right[0]) ** 2 + (prev_right[1] - temp_right[1]) ** 2) > min_distance:
            right_pts.append(temp_right)
            prev_right = temp_right
        prev_pressure = pressure
        prev_vector = vector

    first_point = points[0]["point"]
    last_point = points[-1]["point"] if len(points) > 1 else (points[0]["point"][0] + 1.0, points[0]["point"][1] + 1.0)
    start_cap: list[tuple[float, float]] = []
    end_cap: list[tuple[float, float]] = []

    if len(points) == 1:
        if not (taper_start or taper_end) or is_complete:
            center = first_point
            rdot = first_radius or radius
            offset_point = _pf_add(center, (1.0, 1.0))
            start = _pf_mul(_pf_unit(_pf_per(_pf_sub(center, offset_point))), -rdot)
            start = _pf_add(center, start)
            for k in range(1, 14):
                start_cap.append(_pf_rot_around(start, center, FIXED_PI * 2.0 * (k / 13.0)))
            return start_cap
    else:
        if taper_start or (taper_end and len(points) == 1):
            pass
        elif cap_start:
            center = first_point
            rp = right_pts[0] if right_pts else _pf_add(center, (0.0, radius))
            for k in range(1, 14):
                start_cap.append(_pf_rot_around(rp, center, FIXED_PI * (k / 13.0)))
        else:
            lp = left_pts[0] if left_pts else _pf_sub(first_point, (0.0, radius))
            rp = right_pts[0] if right_pts else _pf_add(first_point, (0.0, radius))
            cv = _pf_sub(lp, rp)
            a = _pf_mul(cv, 0.5)
            b = _pf_mul(cv, 0.51)
            start_cap.extend([_pf_sub(first_point, a), _pf_sub(first_point, b),
                              _pf_add(first_point, b), _pf_add(first_point, a)])
        direction = _pf_per((-points[-1]["vector"][0], -points[-1]["vector"][1]))
        if taper_end or (taper_start and len(points) == 1):
            end_cap.append(last_point)
        elif cap_end:
            start_pt = _pf_add(last_point, _pf_mul(direction, radius))
            for k in range(1, 29):
                t = k / 29.0
                if t < 1.0:
                    end_cap.append(_pf_rot_around(start_pt, last_point, FIXED_PI * 3.0 * t))
        else:
            end_cap.extend([
                _pf_add(last_point, _pf_mul(direction, radius)),
                _pf_add(last_point, _pf_mul(direction, radius * 0.99)),
                _pf_sub(last_point, _pf_mul(direction, radius * 0.99)),
                _pf_sub(last_point, _pf_mul(direction, radius)),
            ])
    return left_pts + end_cap + list(reversed(right_pts)) + start_cap


def make_stroke(points, **options) -> list[tuple[float, float]]:
    sp = get_stroke_points(points, options)
    return get_stroke_outline_points(sp, options)


def poly_to_path(poly: list[tuple[float, float]], close: bool = True) -> str:
    if not poly:
        return ""
    parts = [f"M{fmt(poly[0][0])} {fmt(poly[0][1])}"]
    for x, y in poly[1:]:
        parts.append(f"L{fmt(x)} {fmt(y)}")
    if close:
        parts.append("Z")
    return "".join(parts)


def rasterize_polys(W: int, H: int, polys: list[list[tuple[float, float]]], ss: int = 2) -> np.ndarray:
    img = Image.new("L", (W * ss, H * ss), 0)
    d = ImageDraw.Draw(img)
    for poly in polys:
        if len(poly) >= 3:
            d.polygon([(x * ss, y * ss) for x, y in poly], fill=255)
    if ss > 1:
        return np.asarray(img.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    return np.asarray(img, dtype=np.float32) / 255.0


def _safe_json_color_list(value: str) -> list[tuple]:
    cols = []
    for p in str(value).split(","):
        p = p.strip()
        if p:
            cols.append(parse_color(p, allow_none=False))
    if not cols:
        raise CliError("BAD_COLOR", "colors 不能为空")
    return cols


# --------------------------------------------------------------------------- #
# 效果 1：brush-stroke（perfect-freehand 移植）
# --------------------------------------------------------------------------- #
def _brush_svg(W: int, H: int, strokes: list[dict], seed: int, preset: str) -> str:
    parts = []
    for st in strokes:
        d = poly_to_path(st["poly"])
        if not d:
            continue
        col = css_hex(st["color"])
        op = st.get("opacity", 1.0)
        parts.append(
            f'<path d="{d}" fill="{col}" fill-opacity="{fmt(op, 3)}" '
            f'fill-rule="nonzero" stroke="none"/>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="procedural" '
        f'data-effect="brush-stroke" data-preset="{preset}" data-seed="{seed}" '
        f'width="{W}" height="{H}" viewBox="0 0 {W} {H}">{"".join(parts)}</svg>\n'
    )


def _brush_png(W: int, H: int, strokes: list[dict], preset: str, args, rng_seed: int) -> Image.Image:
    rgb = np.zeros((H, W, 3), dtype=np.float32)
    alpha = np.zeros((H, W), dtype=np.float32)
    by_opacity = {}
    for st in strokes:
        key = (tuple(st["color"][:3]), round(float(st.get("opacity", 1.0)), 3))
        by_opacity.setdefault(key, []).append(st["poly"])
    for (col, opacity), polys in by_opacity.items():
        mask = rasterize_polys(W, H, polys, ss=2)
        sa = np.clip(mask * opacity, 0.0, 1.0)
        cf = np.array([col[0] / 255.0, col[1] / 255.0, col[2] / 255.0], dtype=np.float32)
        out_a = sa + alpha * (1.0 - sa)
        num = cf.reshape(1, 1, 3) * sa[..., None] + rgb * alpha[..., None] * (1.0 - sa[..., None])
        rgb = np.where(out_a[..., None] > 1e-6, num / np.maximum(out_a[..., None], 1e-6), 0.0)
        alpha = out_a
    # 预设专属纹理
    if preset == "highlighter":
        streak = value_noise_2d((H, W), rng_seed + 17, cells=(5, 2), octaves=3)
        fine = value_noise_2d((H, W), rng_seed + 23, cells=(24, 12), octaves=2)
        mod = 0.80 + 0.14 * streak + 0.06 * fine
        alpha *= mod
    elif preset == "dry-brush":
        dry = float(args.dry) if args.dry is not None else 0.55
        streaks = value_noise_2d((H, W), rng_seed + 31, cells=(46, 2), octaves=3)
        grain = value_noise_2d((H, W), rng_seed + 37, cells=(60, 30), octaves=2)
        interior = Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8), "L").filter(
            ImageFilter.GaussianBlur(radius=max(1.0, min(W, H) * 0.035)))
        interior = np.asarray(interior, dtype=np.float32) / 255.0
        edge = np.clip(1.0 - interior, 0.0, 1.0)
        thresh = 0.66 - 0.28 * dry
        holes = np.clip((streaks - thresh) / 0.16, 0.0, 1.0) * (0.45 + 0.55 * edge)
        holes = np.maximum(holes, np.clip((grain - 0.80) / 0.12, 0.0, 1.0) * 0.55)
        alpha *= (1.0 - 0.90 * holes)
    elif preset == "scribble":
        grain = value_noise_2d((H, W), rng_seed + 41, cells=(90, 50), octaves=2)
        low = value_noise_2d((H, W), rng_seed + 43, cells=(12, 10), octaves=2)
        chalk = np.clip((grain - 0.18) / 0.55, 0.0, 1.0) * (0.72 + 0.28 * low)
        alpha *= (0.42 + 0.62 * chalk)
    img = rgba_arrays_from_layers(W, H, [(np.ones((H, W), np.float32), (0, 0, 0), 0.0)])
    arr = np.concatenate([np.clip(rgb, 0, 1) * 255.0, np.clip(alpha, 0, 1)[..., None] * 255.0], axis=-1)
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def _brush_underline_loop(strokes, args, rng, W, H):
    variant = args.variant
    size = args.size if args.size and args.size > 0 else max(5.0, min(W, H) * 0.028)
    color = parse_color(args.color or "#E63946", allow_none=False)
    opacity = args.opacity if args.opacity is not None else 0.94
    common = {"thinning": 0.78, "smoothing": 0.62, "streamline": 0.55,
              "simulatePressure": True, "start": {"cap": True}, "end": {"cap": True}, "last": True}

    def stroke(points, sz, taper=True, op=opacity):
        opts = dict(common)
        opts["size"] = sz
        if taper:
            opts["start"] = dict(opts["start"], taper=sz * 3.2)
            opts["end"] = dict(opts["end"], taper=sz * 3.2)
        poly = make_stroke(points, **opts)
        strokes.append({"poly": poly, "color": color, "opacity": op})

    if variant in ("underline", "loop"):
        x0, x1 = W * 0.075, W * 0.925
        y_mid = H * 0.62
        pts = []
        n = 64
        for i in range(n):
            t = i / (n - 1)
            x = x0 + (x1 - x0) * t
            y = (y_mid + math.sin(t * math.pi * 1.15 - 0.2) * H * 0.045
                 + math.sin(t * math.pi * 2.4) * H * 0.010
                 + rng.uniform(-1, 1) * H * 0.006)
            pts.append((x, y))
        stroke(pts, size)
        pts2 = []
        x2_0, x2_1 = W * 0.16, W * 0.80
        for i in range(46):
            t = i / 45.0
            x = x2_0 + (x2_1 - x2_0) * t
            y = H * 0.77 + math.sin(t * math.pi * 1.4) * H * 0.02 + rng.uniform(-1, 1) * H * 0.004
            pts2.append((x, y))
        stroke(pts2, size * 0.62, op=opacity * 0.82)
        if variant == "loop":
            # 末尾绕成一个手绘圈，圈住中部关键词
            cx, cy = W * 0.70, H * 0.40
            rr = min(W, H) * 0.23
            loop_pts = []
            for i in range(70):
                t = i / 69.0
                ang = -1.9 + t * (math.pi * 2.0 + 0.55)
                rad = 1.0 + 0.045 * math.sin(ang * 2.0 + 0.4) + rng.uniform(-0.018, 0.018)
                loop_pts.append((cx + math.cos(ang) * rr * 1.22 * rad,
                                 cy + math.sin(ang) * rr * 0.82 * rad))
            stroke(loop_pts, size * 0.9, op=opacity * 0.92)
    elif variant == "circle":
        cx, cy = W * 0.5, H * 0.5
        rx, ry = W * 0.36, H * 0.31
        pts = []
        n = 110
        for i in range(n):
            t = i / (n - 1)
            ang = -2.05 + t * (math.pi * 2.0 + 0.50)
            rad = 1.0 + 0.045 * math.sin(ang * 2.0 + 0.6) + 0.025 * math.sin(ang * 3.0) + rng.uniform(-0.012, 0.012)
            pts.append((cx + math.cos(ang) * rx * rad, cy + math.sin(ang) * ry * rad))
        stroke(pts, size)
    elif variant == "arrow":
        x0, y0 = W * 0.10, H * 0.78
        x1, y1 = W * 0.86, H * 0.24
        pts = []
        n = 40
        for i in range(n):
            t = i / (n - 1)
            # 柔和上拱曲线
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t - math.sin(t * math.pi) * H * 0.10
            pts.append((x, y))
        stroke(pts, size, taper=True)
        # 箭头头部
        dx, dy = pts[-1][0] - pts[-3][0], pts[-1][1] - pts[-3][1]
        ang = math.atan2(dy, dx)
        L = min(W, H) * 0.16
        tip = pts[-1]
        for delta in (math.radians(152), math.radians(-152)):
            ex = tip[0] + math.cos(ang + delta) * L
            ey = tip[1] + math.sin(ang + delta) * L
            head = [(tip[0] + (ex - tip[0]) * t + rng.uniform(-1, 1) * 1.5,
                     tip[1] + (ey - tip[1]) * t + rng.uniform(-1, 1) * 1.5)
                    for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
            stroke(head, size * 0.95, taper=True)
    else:
        raise CliError("BAD_ARGS", f"未知 variant: {variant}")


def _brush_scribble(strokes, args, rng, W, H):
    color = parse_color(args.color or "#222222", allow_none=False)
    opacity = args.opacity if args.opacity is not None else 0.88
    size = args.size if args.size and args.size > 0 else max(4.0, H * 0.085)
    zigzags = int(args.zigzags) if args.zigzags else 12
    if zigzags < 1:
        raise CliError("BAD_ARGS", "zigzags 必须 >= 1")
    for layer in range(4):
        pts = []
        x0, x1 = W * (0.055 + 0.008 * layer), W * (0.945 - 0.006 * layer)
        n = zigzags * 2 + 1
        for i in range(n):
            t = i / (n - 1)
            x = x0 + (x1 - x0) * t + rng.uniform(-1, 1) * W * 0.004
            base = H * 0.5 + math.sin(t * math.pi * 0.5) * H * 0.03
            amp = H * 0.24 * (1.0 - 0.10 * layer)
            y = base + (amp if i % 2 == 0 else -amp) + rng.uniform(-1, 1) * H * 0.025
            pts.append((x, y))
        # 让每个拐角稍微多一个过渡点，形成手绘折线而非死直角
        dense = []
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            dense.append((ax, ay))
            dense.append((ax + (bx - ax) * 0.5 + rng.uniform(-1, 1) * H * 0.012,
                          ay + (by - ay) * 0.5 + rng.uniform(-1, 1) * H * 0.012))
        dense.append(pts[-1])
        opts = {
            "size": size * (0.9 + 0.08 * layer), "thinning": 0.68, "smoothing": 0.5,
            "streamline": 0.38, "simulatePressure": True,
            "start": {"cap": True, "taper": size * 2.2},
            "end": {"cap": True, "taper": size * 2.6},
            "last": True,
        }
        poly = make_stroke(dense, **opts)
        strokes.append({"poly": poly, "color": color, "opacity": opacity * (0.82 if layer else 1.0)})


def _brush_dry(strokes, args, rng, W, H):
    color = parse_color(args.color or "#1D1A17", allow_none=False)
    opacity = args.opacity if args.opacity is not None else 0.92
    size = args.size if args.size and args.size > 0 else H * 0.44
    taper = float(getattr(args, "taper", 0.65))
    bristle_jitter = float(getattr(args, "bristle_jitter", 0.45))
    ang = math.radians(args.angle if args.angle is not None else -3.0)
    x0, x1 = W * 0.055, W * 0.945
    y_c = H * 0.52
    n = 90
    center = []
    for i in range(n):
        t = i / (n - 1)
        x = x0 + (x1 - x0) * t
        y = y_c + math.tan(ang) * (x - W / 2.0) + math.sin(t * math.pi * 1.1 + 0.3) * H * 0.035
        center.append((x, y))

    def width_profile(t: float) -> float:
        """两端按 --taper 收锋，中部保持饱满（t=0/1 处收窄为 1-taper）。"""
        s = math.sin(math.pi * min(1.0, max(0.0, t)))
        return (1.0 - taper) + taper * (s ** 0.7)

    base_opts = {
        "size": size, "thinning": 0.70, "smoothing": 0.55, "streamline": 0.5,
        "simulatePressure": True,
        "start": {"cap": False, "taper": size * (0.55 + 1.5 * taper)},
        "end": {"cap": False, "taper": size * (0.65 + 1.7 * taper)},
        "last": True,
    }
    center_pts = [(x, y, max(0.12, width_profile(i / (n - 1))))
                  for i, (x, y) in enumerate(center)]
    base_poly = make_stroke(center_pts, **base_opts)
    strokes.append({"poly": base_poly, "color": color, "opacity": opacity * 0.26})
    # 计算中心线切向 / 法向和宽度曲线
    tangents = []
    normals = []
    for i in range(n):
        a = center[max(0, i - 1)]
        b = center[min(n - 1, i + 1)]
        tx, ty = b[0] - a[0], b[1] - a[1]
        l = math.hypot(tx, ty) or 1.0
        tangents.append((tx / l, ty / l))
        normals.append((ty / l, -tx / l))
    m = 22
    jscale = 0.5 + 2.5 * bristle_jitter
    frac_jitter = 0.02 + 0.07 * bristle_jitter
    for j in range(m):
        frac = -0.84 + 1.68 * (j / (m - 1)) + rng.uniform(-frac_jitter, frac_jitter)
        start_i = int(n * (0.02 + 0.06 * rng.random()))
        end_i = int(n * (0.98 - 0.10 * rng.random()))
        bpts = []
        for i in range(start_i, max(start_i + 4, end_i), 2):
            t = i / (n - 1)
            profile = width_profile(t) ** 0.85
            halfw = size * 0.5 * (0.35 + 0.65 * profile)
            off = frac * halfw * (0.85 + 0.15 * math.sin(t * math.pi * 2.3 + j))
            jit_n = rng.uniform(-1, 1) * jscale
            jit_t = rng.uniform(-1, 1) * jscale * 0.35
            px = center[i][0] + normals[i][0] * (off + jit_n) + tangents[i][0] * jit_t
            py = center[i][1] + normals[i][1] * (off + jit_n) + tangents[i][1] * jit_t
            bpts.append((px, py))
        if len(bpts) < 4:
            continue
        # 每根笔毛随机中止/起笔，制造干笔断续
        if rng.random() < 0.35:
            cut = int(len(bpts) * rng.uniform(0.02, 0.12))
            bpts = bpts[cut:]
        if rng.random() < 0.35:
            cut = int(len(bpts) * rng.uniform(0.02, 0.10))
            bpts = bpts[:max(4, len(bpts) - cut)]
        opts = {
            "size": max(1.5, size * rng.uniform(0.07, 0.13)),
            "thinning": 0.35, "smoothing": 0.55, "streamline": 0.55,
            "simulatePressure": False,
            "start": {"cap": False, "taper": size * (0.15 + 0.45 * taper)},
            "end": {"cap": False, "taper": size * (0.2 + 0.6 * taper)},
            "last": True,
        }
        poly = make_stroke([(px, py, rng.uniform(0.45, 1.0)) for px, py in bpts], **opts)
        strokes.append({"poly": poly, "color": color,
                        "opacity": opacity * rng.uniform(0.45, 0.85)})


def cmd_brush_stroke(args) -> dict:
    kind = out_format(args.out, ("svg", "png"))
    W, H = int(args.width), int(args.height)
    check_dims(W, H)
    preset = args.preset
    if preset not in ("highlighter", "dry-brush", "underline-loop", "scribble"):
        raise CliError("BAD_ARGS", f"未知 preset: {preset}")
    taper = float(args.taper)
    bristle_jitter = float(args.bristle_jitter)
    if not math.isfinite(taper) or not (0.0 <= taper <= 1.0):
        raise CliError("BAD_ARGS", "taper 需在 0..1 之间")
    if not math.isfinite(bristle_jitter) or not (0.0 <= bristle_jitter <= 1.0):
        raise CliError("BAD_ARGS", "bristle-jitter 需在 0..1 之间")
    rng = random.Random(args.seed)
    strokes: list[dict] = []
    if preset == "highlighter":
        size = args.size if args.size and args.size > 0 else H * 0.5
        color = parse_color(args.color or "#FFE95C", allow_none=False)
        opacity = args.opacity if args.opacity is not None else 0.55
        ang = math.radians(args.angle if args.angle is not None else -2.0)
        x0, x1 = W * 0.065, W * 0.935
        y_c = H * 0.5
        for layer in range(2):
            prng = random.Random(args.seed * 977 + layer * 131 + 3)
            pts = []
            n = 96
            for i in range(n):
                t = i / (n - 1)
                x = x0 + (x1 - x0) * t
                y = (y_c + math.tan(ang) * (x - W / 2.0)
                     + math.sin(t * math.pi * 1.25 + 0.4) * H * 0.022
                     + prng.uniform(-1, 1) * H * 0.006 + (H * 0.012 if layer else 0.0))
                pr = 0.30 + 0.70 * (math.sin(math.pi * t) ** 0.5) + prng.uniform(-0.035, 0.035)
                pts.append((x + (W * 0.006 if layer else 0.0), y, max(0.05, min(1.0, pr))))
            opts = {
                "size": size * (0.98 if layer == 0 else 0.88), "thinning": 0.36,
                "smoothing": 0.55, "streamline": 0.45, "simulatePressure": False,
                "start": {"cap": False, "taper": size * 0.16},
                "end": {"cap": False, "taper": size * 0.2},
                "last": True,
            }
            poly = make_stroke(pts, **opts)
            strokes.append({"poly": poly, "color": color,
                            "opacity": opacity * (1.0 if layer == 0 else 0.58)})
    elif preset == "dry-brush":
        _brush_dry(strokes, args, rng, W, H)
    elif preset == "underline-loop":
        _brush_underline_loop(strokes, args, rng, W, H)
    else:
        _brush_scribble(strokes, args, rng, W, H)

    if not strokes or not any(len(s["poly"]) >= 3 for s in strokes):
        raise CliError("EMPTY_OUTPUT", "笔画轮廓为空，请检查尺寸与坐标")
    meta = {
        "ok": True, "cmd": "procedural_fx", "effect": "brush-stroke", "preset": preset,
        "out": args.out, "format": kind, "width": W, "height": H, "seed": args.seed,
        "strokes": len(strokes), "points": sum(len(s["poly"]) for s in strokes),
    }
    if preset == "dry-brush":
        meta["taper"] = round(taper, 4)
        meta["bristle_jitter"] = round(bristle_jitter, 4)
    if kind == "svg":
        svg = _brush_svg(W, H, strokes, args.seed, preset)
        meta["bytes"] = write_text(args.out, svg)
        return meta
    img = _brush_png(W, H, strokes, preset, args, args.seed)
    meta["bytes"] = save_png(img, args.out)
    return meta


# --------------------------------------------------------------------------- #
# 效果 2：torn-paper（纤维撕裂纸边）
# --------------------------------------------------------------------------- #
EDGE_CHOICES = ("all", "horizontal", "vertical", "top", "bottom", "left", "right")


def cmd_torn_paper(args) -> dict:
    out_format(args.out, ("png",))
    seed = int(args.seed)
    inp = getattr(args, "inp", "") or ""
    req_w = int(args.width)
    req_h = int(args.height)
    if req_w < 0 or req_h < 0:
        raise CliError("BAD_ARGS", "width / height 不能为负")
    src_img = None
    if inp:
        if not os.path.isfile(inp):
            raise CliError("INPUT_NOT_FOUND", f"输入图像不存在: {inp}")
        try:
            src_img = Image.open(inp)
            src_img.load()
        except Exception as exc:
            raise CliError("BAD_INPUT", f"无法读取图像: {exc}") from exc
        src_img = src_img.convert("RGBA")
        W = req_w if req_w > 0 else int(src_img.width)
        H = req_h if req_h > 0 else int(src_img.height)
    else:
        W = req_w if req_w > 0 else 900
        H = req_h if req_h > 0 else 640
    check_dims(W, H)
    edge = args.edge
    if edge not in EDGE_CHOICES:
        raise CliError("BAD_ARGS", f"未知 edge: {edge}")
    paper = parse_color(args.color or "#F4EFE4", allow_none=False)
    rough = float(args.roughness)
    if rough <= 0:
        raise CliError("BAD_ARGS", "roughness 必须大于 0")
    margin_frac = float(args.margin)
    if not (0 < margin_frac < 0.4):
        raise CliError("BAD_ARGS", "margin 需在 (0, 0.4) 之间")
    fringe_px = float(args.fringe)
    crumple = float(args.crumple)
    mdim = float(min(W, H))
    inset = mdim * margin_frac
    amp = mdim * 0.022 * rough
    # 每条边：1D 多倍频分形噪声 + 高频纤维抖动
    def edge_offsets(n, side_seed):
        v = fbm_1d(n, seed * 13 + side_seed, octaves=5, persistence=0.56, base_freq=3)
        v2 = fbm_1d(n, seed * 13 + side_seed + 401, octaves=3, persistence=0.5, base_freq=17)
        return ((v - 0.5) * 1.75 + (v2 - 0.5) * 0.5) * amp

    top_on = edge in ("all", "horizontal", "top")
    bottom_on = edge in ("all", "horizontal", "bottom")
    left_on = edge in ("all", "vertical", "left")
    right_on = edge in ("all", "vertical", "right")
    # 单边撕纸条带（top/bottom/left/right）的非撕裂边必须 100% 满幅贴齐画布边缘（0 透明缝），
    # 才能与相邻同色面板严丝合缝咬合；仅 all/horizontal/vertical 整张纸片保留边缘留白。
    straight = -1.0 if edge in ("top", "bottom", "left", "right") else (mdim * margin_frac * 0.72)
    top_off = edge_offsets(W, 1) if top_on else np.zeros(W)
    bot_off = edge_offsets(W, 2) if bottom_on else np.zeros(W)
    left_off = edge_offsets(H, 3) if left_on else np.zeros(H)
    right_off = edge_offsets(H, 4) if right_on else np.zeros(H)
    top_bound = (inset + top_off) if top_on else np.full(W, straight)
    bot_bound = (H - inset + bot_off) if bottom_on else np.full(W, H - straight)
    left_bound = (inset + left_off) if left_on else np.full(H, straight)
    right_bound = (W - inset + right_off) if right_on else np.full(H, W - straight)

    X = np.arange(W, dtype=np.float32).reshape(1, W)
    Y = np.arange(H, dtype=np.float32).reshape(H, 1)
    signed = np.minimum.reduce([
        X - left_bound.astype(np.float32).reshape(H, 1),
        right_bound.astype(np.float32).reshape(H, 1) - X,
        Y - top_bound.astype(np.float32).reshape(1, W),
        bot_bound.astype(np.float32).reshape(1, W) - Y,
    ])
    alpha = np.clip(signed + 0.5, 0.0, 1.0).astype(np.float32)

    # 外侧白色纸纤维毛边（fringe）
    fringe_alpha = np.zeros((H, W), dtype=np.float32)
    if fringe_px > 0:
        def fw(n, side_seed):
            base = 0.35 + 0.95 * fbm_1d(n, seed * 29 + side_seed, octaves=4,
                                          persistence=0.6, base_freq=12)
            return (fringe_px * base).astype(np.float32)

        ft = fw(W, 11) if top_on else np.zeros(W, dtype=np.float32)
        fb = fw(W, 12) if bottom_on else np.zeros(W, dtype=np.float32)
        fl = fw(H, 13) if left_on else np.zeros(H, dtype=np.float32)
        fr = fw(H, 14) if right_on else np.zeros(H, dtype=np.float32)
        top2 = top_bound - (ft if top_on else 0.0)
        bot2 = bot_bound + (fb if bottom_on else 0.0)
        left2 = left_bound - (fl if left_on else 0.0)
        right2 = right_bound + (fr if right_on else 0.0)
        signed2 = np.minimum.reduce([
            X - left2.astype(np.float32).reshape(H, 1),
            right2.astype(np.float32).reshape(H, 1) - X,
            Y - top2.astype(np.float32).reshape(1, W),
            bot2.astype(np.float32).reshape(1, W) - Y,
        ])
        fringe = np.clip(signed2 + 0.5, 0.0, 1.0).astype(np.float32) * (1.0 - alpha)
        fiber_noise = value_noise_2d((H, W), seed + 71, cells=(max(8, H // 5), max(8, W // 5)), octaves=2)
        fiber_mod = 0.30 + 0.70 * np.clip((fiber_noise - 0.22) / 0.60, 0.0, 1.0)
        fringe_alpha = (fringe * fiber_mod * 0.86).astype(np.float32)

    # 纸张底色 + 揉皱光照 + 轻微云状色差（crumple==0 时保持精确纯色零偏色，确保与同色背景无缝衔接零横带断层）
    if crumple > 0:
        shade = crumple_shade(W, H, seed + 5, strength=crumple, folds=26)
        mottle = 0.965 + 0.07 * value_noise_2d((H, W), seed + 9, cells=(6, 5), octaves=3)
    else:
        shade = np.ones((H, W), dtype=np.float32)
        mottle = np.ones((H, W), dtype=np.float32)
    paper_rgb = np.zeros((H, W, 3), dtype=np.float32)
    for c in range(3):
        paper_rgb[..., c] = (paper[c] / 255.0) * shade * mottle
    # 极细纸纹（仅在 crumple > 0 时叠加，避免纯色撕纸边与相邻纯色块产生色差接缝）
    if crumple > 0:
        rng = np.random.default_rng(seed + 17)
        grain = rng.normal(0.0, 0.010, (H, W)).astype(np.float32)
        paper_rgb = np.clip(paper_rgb + grain[..., None], 0.0, 1.0)

    # --in：把有机撕裂 alpha 遮罩直接套用到任意纹理 / 报纸 / 照片
    if src_img is not None:
        if src_img.size != (W, H):
            src_img = src_img.resize((W, H), Image.Resampling.LANCZOS)
        src_arr = np.asarray(src_img, dtype=np.float32) / 255.0
        src_alpha = src_arr[..., 3].copy()
        paper_rgb = src_arr[..., :3].copy()
        alpha = (alpha * src_alpha).astype(np.float32)
        fringe_alpha = (fringe_alpha * src_alpha).astype(np.float32)

    if args.fringe_color:
        fringe_col = parse_color(args.fringe_color, allow_none=False)
    else:
        fringe_col = (min(255, int(paper[0] + (255 - paper[0]) * 0.72)),
                      min(255, int(paper[1] + (255 - paper[1]) * 0.72)),
                      min(255, int(paper[2] + (255 - paper[2]) * 0.72)), 255)
    fringe_rgb = np.array([fringe_col[0] / 255.0, fringe_col[1] / 255.0, fringe_col[2] / 255.0],
                          dtype=np.float32)

    if args.mask_only:
        # 纯白形状遮罩：纸面保留实心，毛边半透明
        fa = fringe_alpha * 0.55
        out_alpha = np.clip(alpha + fa * (1.0 - alpha), 0.0, 1.0)
        rgb = np.ones((H, W, 3), dtype=np.float32)
        arr = np.concatenate([rgb * 255.0, out_alpha[..., None] * 255.0], axis=-1)
        img = Image.fromarray(arr.astype(np.uint8), "RGBA")
        nbytes = save_png(img, args.out)
        return {"ok": True, "cmd": "procedural_fx", "effect": "torn-paper", "out": args.out,
                "format": "png", "width": W, "height": H, "seed": seed, "edge": edge,
                "mask_only": True, "source": inp or None,
                "applied_to_input": bool(src_img is not None), "bytes": nbytes}

    out_alpha = np.clip(alpha + fringe_alpha * (1.0 - alpha), 0.0, 1.0)
    num = paper_rgb * alpha[..., None] + fringe_rgb.reshape(1, 1, 3) * (
        fringe_alpha * (1.0 - alpha))[..., None]
    rgb = np.where(out_alpha[..., None] > 1e-6,
                   num / np.maximum(out_alpha[..., None], 1e-6), 0.0)
    arr = np.concatenate([np.clip(rgb, 0, 1) * 255.0, out_alpha[..., None] * 255.0], axis=-1)
    img = Image.fromarray(arr.astype(np.uint8), "RGBA")
    nbytes = save_png(img, args.out)
    return {"ok": True, "cmd": "procedural_fx", "effect": "torn-paper", "out": args.out,
            "format": "png", "width": W, "height": H, "seed": seed, "edge": edge,
            "fringe_px": fringe_px, "crumple": crumple,
            "source": inp or None, "applied_to_input": bool(src_img is not None),
            "coverage": round(float(alpha.mean()), 4), "bytes": nbytes}


# --------------------------------------------------------------------------- #
# 效果 3：paper-crumple（揉皱纸 / 牛皮纸 / 宣纸 / 新闻纸光照贴图）
# --------------------------------------------------------------------------- #
PAPERS = {
    "white": {"rgb": (246, 243, 234), "grain": 2.2, "fibers": 160, "specks": 280, "strength": 1.0},
    "kraft": {"rgb": (200, 162, 112), "grain": 3.1, "fibers": 240, "specks": 560, "strength": 1.0},
    "xuan": {"rgb": (243, 237, 222), "grain": 1.8, "fibers": 560, "specks": 360, "strength": 0.85},
    "newsprint": {"rgb": (228, 222, 207), "grain": 2.9, "fibers": 200, "specks": 440, "strength": 0.92},
}


def _paper_fiber_layer(W: int, H: int, seed: int, n_fibers: int, n_specks: int,
                       fiber_strength: float, speck_strength: float) -> np.ndarray:
    """在 2x 画布上绘制纸纤维与斑点，再降采回 (H,W) 亮度增量（约 -1..1）。

    返回 (fibers_delta, light_arr, dark_arr)。
    """
    n_fibers = max(0, int(round(n_fibers)))
    n_specks = max(0, int(round(n_specks)))
    rng = random.Random(seed)
    ss = 2
    Ws, Hs = W * ss, H * ss
    dark = Image.new("L", (Ws, Hs), 0)
    light = Image.new("L", (Ws, Hs), 0)
    dd = ImageDraw.Draw(dark)
    dl = ImageDraw.Draw(light)
    for _ in range(max(0, n_fibers)):
        x = rng.uniform(0, Ws)
        y = rng.uniform(0, Hs)
        ang = rng.uniform(0, math.tau)
        length = rng.uniform(6, 42) * ss * 0.5
        bend = rng.uniform(-0.5, 0.5)
        pts = []
        for k in range(5):
            t = k / 4.0
            a = ang + bend * t
            pts.append((x + math.cos(a) * length * t, y + math.sin(a) * length * t))
        target = dd if rng.random() < 0.55 else dl
        target.line(pts, fill=rng.randint(90, 255), width=rng.choice((1, 1, 2)))
    for _ in range(max(0, n_specks)):
        x = rng.uniform(0, Ws)
        y = rng.uniform(0, Hs)
        r = rng.uniform(0.4, 2.2) * ss * 0.5
        target = dd if rng.random() < 0.6 else dl
        target.ellipse((x - r, y - r, x + r, y + r), fill=rng.randint(100, 255))
    dark = dark.filter(ImageFilter.GaussianBlur(radius=0.45 * ss))
    light = light.filter(ImageFilter.GaussianBlur(radius=0.45 * ss))
    d_arr = np.asarray(dark.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    l_arr = np.asarray(light.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    return l_arr * fiber_strength - d_arr * fiber_strength * 0.85, l_arr, d_arr


def cmd_paper_crumple(args) -> dict:
    out_format(args.out, ("png",))
    W, H = int(args.width), int(args.height)
    check_dims(W, H)
    if args.paper not in PAPERS:
        raise CliError("BAD_ARGS", f"未知 paper: {args.paper}")
    cfg = PAPERS[args.paper]
    seed = int(args.seed)
    strength = float(args.strength)
    folds = int(args.folds)
    if strength <= 0:
        raise CliError("BAD_ARGS", "strength 必须大于 0")
    shade = crumple_shade(W, H, seed, strength=strength * cfg["strength"], folds=folds)
    if args.paper == "white":
        # 白点保护：以 99 分位高光重新归一化白点，并压缩暗部压暗幅度，
        # 让揉皱白纸保持明亮通透的高光，而不是整体塌成灰扑扑的中灰。
        p_hi = float(np.percentile(shade, 99.0))
        if p_hi > 1e-6:
            shade = shade / p_hi
        shade = 0.70 + 0.30 * np.clip(shade, 0.0, 1.0)
    base = np.array(cfg["rgb"], dtype=np.float32) / 255.0
    mottle = 1.0 + 0.05 * (value_noise_2d((H, W), seed + 3, cells=(4, 5), octaves=3) - 0.5) * 2.0
    rgb = base.reshape(1, 1, 3) * shade[..., None] * mottle[..., None]
    # 细颗粒
    rng = np.random.default_rng(seed + 13)
    fine = rng.normal(0.0, cfg["grain"] / 255.0, (H, W)).astype(np.float32)
    chroma = rng.normal(0.0, cfg["grain"] * 0.22 / 255.0, (H, W, 3)).astype(np.float32)
    rgb = rgb + fine[..., None] + chroma
    # 纤维 / 斑点
    fibers, l_arr, d_arr = _paper_fiber_layer(
        W, H, seed + 29, cfg["fibers"] * max(1.0, (W * H) / (1200.0 * 1600.0)),
        cfg["specks"] * max(1.0, (W * H) / (1200.0 * 1600.0)),
        fiber_strength=0.10 if args.paper != "kraft" else 0.13,
        speck_strength=0.08)
    fib_tint = np.array([1.0, 0.97, 0.9] if args.paper == "kraft" else [1.0, 1.0, 1.0], dtype=np.float32)
    rgb = rgb + fibers[..., None] * fib_tint.reshape(1, 1, 3)
    if args.paper == "xuan":
        # 宣纸云状水渍感 + 更明显长纤维
        cloud = value_noise_2d((H, W), seed + 41, cells=(4, 3), octaves=4)
        rgb = rgb * (0.965 + 0.07 * cloud[..., None])
    elif args.paper == "newsprint":
        # 轻微 45° 印刷网点与泛黄边缘
        X = np.arange(W, dtype=np.float32).reshape(1, W)
        Y = np.arange(H, dtype=np.float32).reshape(H, 1)
        u = (X + Y) / math.sqrt(2.0)
        v = (X - Y) / math.sqrt(2.0)
        pitch = 4.2
        du = (u % pitch) - pitch / 2.0
        dv = (v % pitch) - pitch / 2.0
        dot = (du * du + dv * dv) < (1.5 ** 2)
        rgb = rgb - dot[..., None].astype(np.float32) * 0.018
        rgb[..., 2] *= 0.985
        nx = (X / max(1, W - 1) - 0.5) * 2
        ny = (Y / max(1, H - 1) - 0.5) * 2
        vig = 1.0 - 0.035 * (nx * nx + ny * ny)
        rgb = rgb * vig[..., None]
    elif args.paper == "kraft":
        rgb[..., 2] *= 0.985
    rgb = np.clip(rgb, 0.0, 1.0)
    img = Image.fromarray((rgb * 255.0).astype(np.uint8), "RGB")
    nbytes = save_png(img, args.out)
    mean_l = float(np.asarray(img, dtype=np.float32).mean() / 255.0)
    return {"ok": True, "cmd": "procedural_fx", "effect": "paper-crumple", "out": args.out,
            "format": "png", "width": W, "height": H, "seed": seed, "paper": args.paper,
            "folds": folds, "strength": strength, "mean_luminance": round(mean_l, 4),
            "bytes": nbytes}


# --------------------------------------------------------------------------- #
# 效果 4：riso-grain（p5.riso 随机颗粒 / 多色叠印 / 滚筒缺墨）
# --------------------------------------------------------------------------- #
def _rotated_halftone_coverage(W: int, H: int, field: np.ndarray, pitch: float,
                               angle_deg: float, reg_x: float, reg_y: float,
                               max_ratio: float = 0.68) -> np.ndarray:
    """在旋转网格上按密度场生成半调圆点覆盖率（0..1，带抗锯齿）。"""
    X = np.arange(W, dtype=np.float32).reshape(1, W)
    Y = np.arange(H, dtype=np.float32).reshape(H, 1)
    th = math.radians(angle_deg)
    ca, sa = math.cos(th), math.sin(th)
    xs = X + reg_x
    ys = Y + reg_y
    u = xs * ca + ys * sa
    v = -xs * sa + ys * ca
    ci = np.floor(u / pitch)
    cj = np.floor(v / pitch)
    cu = (ci + 0.5) * pitch
    cv = (cj + 0.5) * pitch
    du = u - cu
    dv = v - cv
    dist = np.sqrt(du * du + dv * dv)
    # 旋转回像素坐标采样格子中心密度
    px = cu * ca - cv * sa - reg_x
    py = cu * sa + cv * ca - reg_y
    ix = np.clip(np.rint(px).astype(np.int32), 0, W - 1)
    iy = np.clip(np.rint(py).astype(np.int32), 0, H - 1)
    f = np.clip(field[iy, ix], 0.0, 1.0)
    radius = pitch * max_ratio * np.sqrt(f)
    cov = np.clip(radius + 0.55 - dist, 0.0, 1.0)
    cov = np.where(f > 0.015, cov, 0.0)
    return cov.astype(np.float32)


def _multiply_inks(W: int, H: int, ink_layers: list[tuple[np.ndarray, tuple]]) -> Image.Image:
    """多色孔版叠印：减色乘法 + 透明度并集。"""
    rgb = np.ones((H, W, 3), dtype=np.float32)
    alpha = np.zeros((H, W), dtype=np.float32)
    for cov, col in ink_layers:
        a = np.clip(cov * 0.88, 0.0, 1.0)
        ink_norm = np.array([col[0] / 255.0, col[1] / 255.0, col[2] / 255.0], dtype=np.float32)
        # 叠印乘法：白底逐色相乘
        rgb *= (1.0 - a[..., None] * (1.0 - ink_norm.reshape(1, 1, 3)))
        alpha = 1.0 - (1.0 - alpha) * (1.0 - np.clip(cov * 0.86, 0.0, 1.0))
    # 轻微油墨不匀
    arr = np.concatenate([
        np.clip(rgb, 0, 1) * 255.0,
        np.clip(alpha, 0, 1)[..., None] * 255.0,
    ], axis=-1)
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def cmd_riso_grain(args) -> dict:
    out_format(args.out, ("png",))
    W, H = int(args.width), int(args.height)
    check_dims(W, H)
    style = args.style
    seed = int(args.seed)
    density = float(args.density)
    if not (0.0 <= density <= 1.5):
        raise CliError("BAD_ARGS", "density 需在 0..1.5 之间")
    if style not in ("chromatic", "dust", "roller-skip", "halftone-burst"):
        raise CliError("BAD_ARGS", f"未知 style: {style}")
    X = np.arange(W, dtype=np.float32).reshape(1, W)
    Y = np.arange(H, dtype=np.float32).reshape(H, 1)

    if style == "chromatic":
        colors = _safe_json_color_list(args.colors or "#FF48B0,#0078BF,#FFE800")
        inks = []
        for idx, col in enumerate(colors):
            rng = np.random.default_rng(seed * 1009 + idx * 97 + 7)
            mod = value_noise_2d((H, W), seed + idx * 31 + 11,
                                 cells=(6 + 2 * idx, 5 + idx), octaves=3)
            p = np.clip(density * (0.24 + 1.30 * mod) * 0.90, 0.0, 1.0)
            cov = (rng.random((H, W)) < p).astype(np.float32)
            # 少量 1~2px 油墨结块
            flakes = Image.new("L", (W, H), 0)
            fd = ImageDraw.Draw(flakes)
            nf = int(W * H * 0.00012 * density * 6)
            for _ in range(min(nf, 8000)):
                fx = rng.uniform(0, W)
                fy = rng.uniform(0, H)
                fr = rng.uniform(0.8, 2.1)
                fd.ellipse((fx - fr, fy - fr, fx + fr, fy + fr), fill=255)
            cov = np.maximum(cov, (np.asarray(flakes, dtype=np.float32) / 255.0) * 0.85)
            inks.append((cov, col[:3]))
        img = _multiply_inks(W, H, inks)
        nbytes = save_png(img, args.out)
        return {"ok": True, "cmd": "procedural_fx", "effect": "riso-grain", "style": style,
                "out": args.out, "format": "png", "width": W, "height": H, "seed": seed,
                "density": density, "inks": len(inks),
                "coverage": [round(float(c.mean()), 4) for c, _ in inks], "bytes": nbytes}

    if style == "dust":
        color = parse_color(args.color or "#FFFFFF", allow_none=False)
        rng = np.random.default_rng(seed * 131 + 5)
        mod = value_noise_2d((H, W), seed + 3, cells=(7, 6), octaves=3)
        p = np.clip(density * 0.075 * (0.18 + 1.85 * mod), 0.0, 0.65)
        fine = (rng.random((H, W)) < p).astype(np.float32)
        # 2x 画布上的斑点与短纤维
        ss = 2
        Ws, Hs = W * ss, H * ss
        specks = Image.new("L", (Ws, Hs), 0)
        sd = ImageDraw.Draw(specks)
        n_specks = int(W * H * density * 0.00070)
        for _ in range(min(n_specks, 22000)):
            sx = rng.uniform(0, Ws)
            sy = rng.uniform(0, Hs)
            # 多尺度粉尘：细埃 / 1px 实点 / 2px 颗粒 / 柔和絮斑按权重混合
            tier = rng.random()
            if tier < 0.52:
                r_out = rng.uniform(0.42, 0.72)
                fill = int(rng.uniform(90, 210))
            elif tier < 0.84:
                r_out = rng.uniform(0.85, 1.25)
                fill = int(rng.uniform(140, 255))
            elif tier < 0.96:
                r_out = rng.uniform(1.65, 2.25)
                fill = int(rng.uniform(150, 255))
            else:
                r_out = rng.uniform(2.60, 4.00)
                fill = int(rng.uniform(70, 150))
            sr = r_out * ss
            sd.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=fill)
        n_fibers = int(W * H * density * 0.000055)
        for _ in range(min(n_fibers, 2500)):
            sx = rng.uniform(0, Ws)
            sy = rng.uniform(0, Hs)
            ang = rng.uniform(0, math.tau)
            ln = rng.uniform(3, 16) * ss
            sd.line([(sx, sy), (sx + math.cos(ang) * ln, sy + math.sin(ang) * ln)],
                    fill=int(rng.uniform(80, 200)), width=1)
        specks = specks.filter(ImageFilter.GaussianBlur(radius=0.35 * ss))
        speck_arr = np.asarray(specks.resize((W, H), Image.Resampling.LANCZOS),
                               dtype=np.float32) / 255.0
        # 细粉尘云团略微模糊
        dust = Image.fromarray((fine * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(radius=0.45))
        fine_arr = np.asarray(dust, dtype=np.float32) / 255.0
        alpha = np.clip(speck_arr * 1.15 + fine_arr * 0.62, 0.0, 1.0)
        alpha *= (0.55 + 0.45 * mod) * np.clip(0.55 + density * 0.75, 0.0, 1.0)
        tone = 0.88 + 0.12 * value_noise_2d((H, W), seed + 9, cells=(60, 40), octaves=2)
        rgb = np.clip(np.array([color[0], color[1], color[2]], np.float32).reshape(1, 1, 3)
                      / 255.0 * tone[..., None], 0, 1)
        arr = np.concatenate([rgb * 255.0, alpha[..., None] * 255.0], axis=-1)
        img = Image.fromarray(arr.astype(np.uint8), "RGBA")
        nbytes = save_png(img, args.out)
        return {"ok": True, "cmd": "procedural_fx", "effect": "riso-grain", "style": style,
                "out": args.out, "format": "png", "width": W, "height": H, "seed": seed,
                "density": density, "mean_alpha": round(float(alpha.mean()), 4),
                "bytes": nbytes}

    if style == "roller-skip":
        color = parse_color(args.color or "#111111", allow_none=False)
        streaks = value_noise_2d((H, W), seed + 3, cells=(max(8, H // 12), 3), octaves=3)
        bands = value_noise_2d((H, W), seed + 5, cells=(22, 2), octaves=2)
        blotch = value_noise_2d((H, W), seed + 7, cells=(5, 7), octaves=3)
        grain = value_noise_2d((H, W), seed + 11, cells=(max(16, H // 4), max(16, W // 4)), octaves=2)
        combined = 0.52 * streaks + 0.24 * bands + 0.24 * blotch
        thresh = 0.66 - 0.30 * min(density, 1.2)
        skip = np.clip((combined - thresh) / 0.13, 0.0, 1.0)
        # 针孔缺墨
        rng = np.random.default_rng(seed + 23)
        pinholes = rng.random((H, W)) < (0.0025 + 0.006 * min(density, 1.2))
        holes = Image.fromarray((pinholes * 255).astype(np.uint8), "L").filter(
            ImageFilter.GaussianBlur(radius=0.35))
        holes_arr = np.clip(np.asarray(holes, dtype=np.float32) / 255.0 * 2.2, 0.0, 1.0)
        skip = np.maximum(skip, holes_arr * 0.9)
        alpha = np.clip(0.93 * (1.0 - 0.97 * skip) * (0.86 + 0.14 * grain), 0.0, 1.0)
        # 极窄的干滚筒纵向微纹
        rib = value_noise_2d((H, W), seed + 29, cells=(max(16, H // 3), 80), octaves=2)
        alpha *= (0.88 + 0.12 * rib)
        rgb = np.broadcast_to(np.array([color[0] / 255.0, color[1] / 255.0, color[2] / 255.0],
                                       dtype=np.float32).reshape(1, 1, 3), (H, W, 3)).copy()
        rgb *= (0.93 + 0.07 * grain[..., None])
        arr = np.concatenate([np.clip(rgb, 0, 1) * 255.0, np.clip(alpha, 0, 1)[..., None] * 255.0], axis=-1)
        img = Image.fromarray(arr.astype(np.uint8), "RGBA")
        nbytes = save_png(img, args.out)
        return {"ok": True, "cmd": "procedural_fx", "effect": "riso-grain", "style": style,
                "out": args.out, "format": "png", "width": W, "height": H, "seed": seed,
                "density": density, "mean_alpha": round(float(alpha.mean()), 4),
                "bytes": nbytes}

    # halftone-burst
    colors = _safe_json_color_list(args.colors or "#FF48B0,#0078BF,#FFE800")
    pitch = float(args.pitch)
    if pitch <= 0:
        raise CliError("BAD_ARGS", "pitch 必须大于 0")
    rays = int(args.rays)
    if rays < 1:
        raise CliError("BAD_ARGS", "rays 必须 >= 1")
    base_angle = float(args.angle)
    reg = float(args.registration)
    nx = (X - W / 2.0) / max(1.0, W / 2.0)
    ny = (Y - H / 2.0) / max(1.0, H / 2.0)
    rr = np.sqrt(nx * nx + ny * ny)
    theta = np.arctan2(ny, nx)
    base = np.clip(1.0 - rr * 0.72, 0.0, 1.0)
    burst = 0.5 + 0.5 * np.cos(theta * rays + rr * 2.4)
    field = np.clip(base * (0.42 + 0.58 * burst) + 0.22 * base * base, 0.0, 1.0)
    field = field * (0.50 + 0.95 * min(density, 1.3))
    inks = []
    angles = [base_angle + k * 30.0 * 2.0 for k in range(len(colors))]
    for idx, col in enumerate(colors):
        mod = value_noise_2d((H, W), seed + idx * 17 + 3, cells=(5, 5), octaves=2)
        f_i = np.clip(field * (0.78 + 0.34 * mod), 0.0, 1.0)
        reg_x = (idx - (len(colors) - 1) / 2.0) * reg
        reg_y = (idx % 2 - 0.5) * reg * 0.8
        cov = _rotated_halftone_coverage(W, H, f_i, pitch, angles[idx], reg_x, reg_y)
        inks.append((cov, col[:3]))
    img = _multiply_inks(W, H, inks)
    nbytes = save_png(img, args.out)
    return {"ok": True, "cmd": "procedural_fx", "effect": "riso-grain", "style": style,
            "out": args.out, "format": "png", "width": W, "height": H, "seed": seed,
            "density": density, "pitch": pitch, "rays": rays, "inks": len(inks),
            "coverage": [round(float(c.mean()), 4) for c, _ in inks], "bytes": nbytes}


# --------------------------------------------------------------------------- #
# 效果 5：tape（半透明和纸胶带 / 锯齿端 / 可旋转标签）
# --------------------------------------------------------------------------- #
def _rotate_rgba_premult(img: Image.Image, angle_deg: float, expand: bool = True) -> Image.Image:
    """预乘 alpha 后旋转（PIL 角度为逆时针；这里接收 CSS 约定角度，正值顺时针）。"""
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    a = arr[..., 3:4] / 255.0
    prem = np.concatenate([arr[..., :3] * a, arr[..., 3:4]], axis=-1)
    pimg = Image.fromarray(np.clip(prem, 0, 255).astype(np.uint8), "RGBA")
    rot = pimg.rotate(-angle_deg, resample=Image.Resampling.BICUBIC, expand=expand)
    arr2 = np.asarray(rot, dtype=np.float32)
    a2 = arr2[..., 3:4] / 255.0
    rgb = np.where(a2 > 1e-4, arr2[..., :3] / np.maximum(a2, 1e-4), 0.0)
    res = np.concatenate([np.clip(rgb, 0, 255), np.clip(arr2[..., 3:4], 0, 255)], axis=-1)
    return Image.fromarray(res.astype(np.uint8), "RGBA")


def _tape_polygon(tw: float, th: float, ends: str, seed: int) -> list[tuple[float, float]]:
    if ends == "straight":
        return [(0.0, 0.0), (tw, 0.0), (tw, th), (0.0, th)]
    if ends == "serrated":
        depth = max(3.0, min(8.0, tw * 0.022))
        teeth = max(6, int(round(th / 7.0)))
        pts = [(depth, 0.0), (tw - depth, 0.0)]
        for k in range(1, teeth + 1):
            y = th * k / teeth
            x = tw - (depth if k % 2 == 1 else 0.0)
            pts.append((x, y))
        for k in range(teeth - 1, -1, -1):
            y = th * k / teeth
            x = depth if k % 2 == 1 else 0.0
            pts.append((x, y))
        return pts
    # torn：两端有机撕裂，带高频毛边
    pts = []
    n = 26
    jl = fbm_1d(n, seed * 7 + 1, octaves=4, persistence=0.55, base_freq=4)
    jr = fbm_1d(n, seed * 7 + 2, octaves=4, persistence=0.55, base_freq=4)
    amp = tw * 0.028
    pts.append((amp * (jl[0] - 0.5) * 1.2, 0.0))
    for k in range(1, n):
        y = th * k / (n - 1)
        if k == n - 1:
            break
        pts.append((amp * (jl[k] - 0.5) * 1.2, y))
    pts.append((amp * (jl[-1] - 0.5) * 1.2, th))
    for k in range(n - 1, -1, -1):
        y = th * k / (n - 1)
        pts.append((tw + amp * (jr[k] - 0.5) * 1.2, y))
    return pts


def cmd_tape(args) -> dict:
    out_format(args.out, ("png",))
    if args.ends not in ("serrated", "torn", "straight"):
        raise CliError("BAD_ARGS", f"未知 ends: {args.ends}")
    tw, th = float(args.tape_width), float(args.tape_height)
    if tw < 20 or th < 12:
        raise CliError("BAD_ARGS", "tape-width / tape-height 过小")
    if tw > 4000 or th > 2000:
        raise CliError("BAD_ARGS", "tape-width / tape-height 过大")
    color = parse_color(args.color or "#F2E3BE", allow_none=False)
    text_color = parse_color(args.text_color or "#2A2622", allow_none=False)
    opacity = float(args.opacity)
    if not (0 < opacity <= 1):
        raise CliError("BAD_ARGS", "opacity 需在 (0, 1] 之间")
    seed = int(args.seed)
    ss = 2
    tw_ss, th_ss = int(round(tw * ss)), int(round(th * ss))
    poly = _tape_polygon(tw, th, args.ends, seed)
    mask_img = Image.new("L", (tw_ss, th_ss), 0)
    ImageDraw.Draw(mask_img).polygon([(x * ss, y * ss) for x, y in poly], fill=255)
    mask = np.asarray(mask_img, dtype=np.float32) / 255.0

    # 胶带表面：纵向纤维、胶层高光、轻微边缘压暗
    ys = np.linspace(0.0, 1.0, th_ss, dtype=np.float32).reshape(-1, 1)
    xs = np.linspace(0.0, 1.0, tw_ss, dtype=np.float32).reshape(1, -1)
    fiber = value_noise_2d((th_ss, tw_ss), seed + 3, cells=(max(8, th_ss // 14), 4), octaves=3)
    sheen = (1.0 + 0.10 * np.exp(-((ys - 0.27) / 0.12) ** 2)
             - 0.055 * ys + 0.055 * (fiber - 0.5))
    edge_dark = 1.0 - 0.055 * (np.abs(xs - 0.5) * 2.0) ** 8 - 0.04 * (np.abs(ys - 0.5) * 2.0) ** 8
    rng = np.random.default_rng(seed + 11)
    grain = rng.normal(0.0, 0.012, (th_ss, tw_ss)).astype(np.float32)
    base = np.array([color[0] / 255.0, color[1] / 255.0, color[2] / 255.0], dtype=np.float32)
    rgb = base.reshape(1, 1, 3) * (sheen * edge_dark)[..., None] + grain[..., None]
    rgb = np.clip(rgb, 0.0, 1.0)
    alpha = mask * opacity

    if args.text:
        font_path = resolve_font(args.font)
        max_w = tw * 0.72
        max_h = th * 0.52
        fsize = max_h * ss
        font = ImageFont.truetype(font_path, max(8, int(round(fsize))))
        try:
            wlen = font.getlength(args.text)
        except Exception:
            wlen = font.getsize(args.text)[0]
        if wlen > max_w * ss:
            fsize = fsize * (max_w * ss) / max(wlen, 1.0)
            font = ImageFont.truetype(font_path, max(8, int(round(fsize))))
        tmask_img = Image.new("L", (tw_ss, th_ss), 0)
        ImageDraw.Draw(tmask_img).text(
            (tw_ss / 2.0, th_ss / 2.0), args.text, font=font, fill=255, anchor="mm")
        tmask = np.asarray(tmask_img, dtype=np.float32) / 255.0 * 0.92
        tmask *= mask
        tc = np.array([text_color[0] / 255.0, text_color[1] / 255.0, text_color[2] / 255.0],
                      dtype=np.float32)
        out_a = tmask + alpha * (1.0 - tmask)
        num = tc.reshape(1, 1, 3) * tmask[..., None] + rgb * alpha[..., None] * (1.0 - tmask[..., None])
        rgb = np.where(out_a[..., None] > 1e-6, num / np.maximum(out_a[..., None], 1e-6), 0.0)
        alpha = out_a

    strip = rgba_arrays_from_layers(tw_ss, th_ss, [(np.ones((th_ss, tw_ss), np.float32), (0, 0, 0), 0.0)])
    arr = np.concatenate([np.clip(rgb, 0, 1) * 255.0, np.clip(alpha, 0, 1)[..., None] * 255.0], axis=-1)
    strip = Image.fromarray(arr.astype(np.uint8), "RGBA")
    rotated_ss = _rotate_rgba_premult(strip, float(args.angle), expand=True)
    # 2x → 1x 预乘降采样
    rotated = resize_l_premult(rotated_ss, (max(1, rotated_ss.width // ss), max(1, rotated_ss.height // ss)))

    fixed = args.width > 0 or args.height > 0
    if fixed:
        if args.width <= 0 or args.height <= 0:
            raise CliError("BAD_ARGS", "width 与 height 需同时指定或同时省略")
        W, H = int(args.width), int(args.height)
        check_dims(W, H)
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        _alpha_paste(canvas, rotated, (W - rotated.width) // 2, (H - rotated.height) // 2)
    else:
        bbox = rotated.getbbox()
        if not bbox:
            raise CliError("EMPTY_OUTPUT", "胶带渲染结果为空")
        crop = rotated.crop(bbox)
        margin = 10
        W, H = crop.width + 2 * margin, crop.height + 2 * margin
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        canvas.alpha_composite(crop, dest=(margin, margin))
    nbytes = save_png(canvas, args.out)
    return {"ok": True, "cmd": "procedural_fx", "effect": "tape", "out": args.out,
            "format": "png", "width": W, "height": H, "seed": seed,
            "tape_width": tw, "tape_height": th, "angle": float(args.angle),
            "ends": args.ends, "has_text": bool(args.text), "bytes": nbytes}


def _alpha_paste(dst: Image.Image, src: Image.Image, x: int, y: int) -> None:
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dst.width, x + src.width), min(dst.height, y + src.height)
    if x1 <= x0 or y1 <= y0:
        return
    crop = src.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    dst.alpha_composite(crop, dest=(x0, y0))


# --------------------------------------------------------------------------- #
# 效果 6：ascii-field（密度映射 ASCII 字符场）
# --------------------------------------------------------------------------- #
def _find_mono_font(explicit: str = "") -> str:
    if explicit:
        return resolve_font(explicit)
    candidates = [
        r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\cour.ttf", r"C:\Windows\Fonts\lucon.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        "/System/Library/Fonts/Menlo.ttc",
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return ""


def cmd_ascii_field(args) -> dict:
    kind = out_format(args.out, ("svg", "png", "html"))
    ramp = args.ramp
    if len(ramp) < 2:
        raise CliError("BAD_ARGS", "ramp 至少需要 2 个字符")
    cols = int(args.cols)
    if cols < 4 or cols > 600:
        raise CliError("BAD_ARGS", "cols 需在 4..600 之间")
    fg = parse_color(args.fg or "#F4F1E8", allow_none=False)
    bg = parse_color(args.bg if args.bg is not None else "#0E0E0F")
    accent = parse_color(args.accent or "#FF5D8F", allow_none=False)
    font_size = float(args.font_size)
    if font_size <= 0:
        raise CliError("BAD_ARGS", "font-size 必须大于 0")
    contrast = float(args.contrast)
    if not math.isfinite(contrast) or contrast <= 0 or contrast > 8:
        raise CliError("BAD_ARGS", "contrast 需在 (0, 8] 之间")

    source = ""
    if args.inp:
        if not os.path.isfile(args.inp):
            raise CliError("INPUT_NOT_FOUND", f"输入图像不存在: {args.inp}")
        try:
            im = Image.open(args.inp).convert("L")
        except Exception as exc:
            raise CliError("BAD_INPUT", f"无法读取图像: {exc}") from exc
        if args.rows and args.rows > 0:
            rows = int(args.rows)
        else:
            rows = max(4, int(round(im.height / max(1, im.width) * cols * 0.50)))
        rows = max(4, min(rows, 600))
        small = im.resize((cols, rows), Image.Resampling.LANCZOS)
        lum = np.asarray(small, dtype=np.float32) / 255.0
        density = 1.0 - lum
        field_name = "image"
        source = args.inp
    else:
        field_name = args.field
        if field_name not in ("radial", "wave"):
            field_name = "radial"
        rows = int(args.rows) if args.rows and args.rows > 0 else max(8, int(round(cols * 0.46)))
        rows = max(4, min(rows, 600))
        xs = np.linspace(-1.0, 1.0, cols, dtype=np.float32)
        ys = np.linspace(-1.0, 1.0, rows, dtype=np.float32)
        X, Y = np.meshgrid(xs, ys)
        if field_name == "radial":
            rays = max(2, int(args.rays))
            rr = np.sqrt(X * X + (Y * 1.12) ** 2)
            theta = np.arctan2(Y * 1.12, X)
            base = np.clip(1.0 - rr * 0.94, 0.0, 1.0)
            ray_term = 0.5 + 0.5 * np.cos(theta * rays)
            ring_term = 0.86 + 0.14 * np.cos(rr * 16.0)
            density = np.clip(base * (0.42 + 0.58 * ray_term) * ring_term + 0.06 * base, 0.0, 1.0)
        else:
            w = (0.62 * np.sin(X * 3.2 + 1.35 * np.sin(Y * 2.2) + 0.4)
                 + 0.38 * np.sin(Y * 3.1 + 1.15 * np.cos(X * 2.1) - 0.3))
            density = np.clip(0.5 + 0.5 * w, 0.0, 1.0)
        source = field_name
    # 密度对比度增强：以 0.5 为支点拉开亮暗层次，让字符场在浅底上也读得清楚
    density = np.clip((density - 0.5) * contrast + 0.5, 0.0, 1.0)
    idx = np.clip(np.rint(density * (len(ramp) - 1)).astype(np.int32), 0, len(ramp) - 1)
    lines = ["".join(ramp[int(v)] for v in row) for row in idx]
    n_chars = int(np.count_nonzero([c != ramp[0] for line in lines for c in line]))

    def interp_color(t: float):
        t = max(0.0, min(1.0, t))
        return tuple(int(round(fg[k] + (accent[k] - fg[k]) * t)) for k in range(3))

    meta = {"ok": True, "cmd": "procedural_fx", "effect": "ascii-field", "out": args.out,
            "format": kind, "cols": cols, "rows": rows, "seed": args.seed,
            "source": source, "field": field_name, "contrast": round(contrast, 4),
            "density_chars": n_chars}

    if kind == "svg":
        cw = font_size * 0.62
        lh = font_size * 1.02
        pad = font_size * 0.85
        W = int(math.ceil(cols * cw + 2 * pad))
        H = int(math.ceil(rows * lh + 2 * pad))
        bg_rect = ""
        if bg is not None:
            bg_rect = f'<rect width="{W}" height="{H}" fill="{css_hex(bg)}"/>'
        texts = []
        for i, line in enumerate(lines):
            t = i / max(1, rows - 1)
            col = css_hex(interp_color(t) + (255,))
            y = pad + font_size + i * lh
            texts.append(f'<text x="{fmt(pad)}" y="{fmt(y)}" fill="{col}">{xml_escape(line)}</text>')
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="ascii-field" '
            f'data-field="{field_name}" data-cols="{cols}" data-rows="{rows}" '
            f'data-seed="{args.seed}" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'{bg_rect}<g font-family="ui-monospace, \'Cascadia Mono\', Consolas, \'Courier New\', monospace" '
            f'font-size="{fmt(font_size)}" xml:space="preserve">{"".join(texts)}</g></svg>\n'
        )
        meta.update({"width": W, "height": H})
        meta["bytes"] = write_text(args.out, svg)
        return meta

    if kind == "html":
        bg_css = "transparent" if bg is None else css_hex(bg)
        fg_css = css_hex(fg)
        body = xml_escape("\n".join(lines))
        pad = int(round(font_size * 0.85))
        html = (
            f'<pre class="artboard-ascii-field" data-kind="ascii-field" '
            f'data-field="{field_name}" data-cols="{cols}" data-rows="{rows}" '
            f'style="margin:0;padding:{pad}px;background:{bg_css};color:{fg_css};'
            f'font-family:ui-monospace,\'Cascadia Mono\',Consolas,\'Courier New\',monospace;'
            f'font-size:{fmt(font_size)}px;line-height:1.02;white-space:pre;'
            f'overflow:auto;letter-spacing:0;">{body}</pre>\n'
        )
        meta["bytes"] = write_text(args.out, html)
        return meta

    # PNG
    ss = 2
    fpath = _find_mono_font(args.mono_font)
    fs_ss = max(4.0, font_size * ss)
    if fpath:
        font = ImageFont.truetype(fpath, int(round(fs_ss)))
    else:
        try:
            font = ImageFont.load_default(size=int(round(fs_ss)))
        except TypeError:
            font = ImageFont.load_default()
    try:
        cw = float(font.getlength("M"))
    except Exception:
        cw = fs_ss * 0.6
    lh = fs_ss * 1.04
    pad = int(round(fs_ss * 0.85))
    W_ss = int(math.ceil(cols * cw)) + 2 * pad
    H_ss = int(math.ceil(rows * lh)) + 2 * pad
    if bg is not None:
        canvas = Image.new("RGB", (W_ss, H_ss), (bg[0], bg[1], bg[2]))
        alpha_bg = False
    else:
        canvas = Image.new("RGBA", (W_ss, H_ss), (0, 0, 0, 0))
        alpha_bg = True
    draw = ImageDraw.Draw(canvas)
    for i, line in enumerate(lines):
        t = i / max(1, rows - 1)
        col = interp_color(t)
        fill = col + (255,) if alpha_bg else col
        draw.text((pad, pad + i * lh), line, font=font, fill=fill)
    if ss > 1:
        W, H = max(1, W_ss // ss), max(1, H_ss // ss)
        final = resize_l_premult(canvas, (W, H)) if alpha_bg else canvas.resize((W, H), Image.Resampling.LANCZOS)
    else:
        W, H, final = W_ss, H_ss, canvas
    meta.update({"width": W, "height": H})
    meta["bytes"] = save_png(final, args.out)
    return meta


# --------------------------------------------------------------------------- #
# 效果 7：rough-frame（rough.js 手绘抖动线框 / 排线填充）
# --------------------------------------------------------------------------- #
class RoughRandom:
    """rough.js Random 的 xorshift32 移植（确定性、跨平台一致）。"""

    def __init__(self, seed: int):
        s = int(seed) & 0xFFFFFFFF
        self.s = s if s != 0 else 0x9E3779B9

    def next(self) -> float:
        x = self.s
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        self.s = x & 0xFFFFFFFF
        return self.s / 4294967296.0


class RoughOptions:
    def __init__(self, seed: int = 42, roughness: float = 1.0, bowing: float = 1.0,
                 max_randomness: float = 2.0, curve_step_count: int = 9,
                 curve_tightness: float = 0.0, curve_fitting: float = 0.95,
                 disable_multi_stroke: bool = False,
                 disable_multi_stroke_fill: bool = False,
                 preserve_vertices: bool = False, fill_weight: float = -1.0,
                 hachure_angle: float = -41.0, hachure_gap: float = 12.0):
        self.seed = int(seed)
        self.roughness = float(roughness)
        self.bowing = float(bowing)
        self.max_randomness = float(max_randomness)
        self.curve_step_count = int(curve_step_count)
        self.curve_tightness = float(curve_tightness)
        self.curve_fitting = float(curve_fitting)
        self.disable_multi_stroke = bool(disable_multi_stroke)
        self.disable_multi_stroke_fill = bool(disable_multi_stroke_fill)
        self.preserve_vertices = bool(preserve_vertices)
        self.fill_weight = float(fill_weight)
        self.hachure_angle = float(hachure_angle)
        self.hachure_gap = float(hachure_gap)
        self.randomizer = None

    def rnd(self) -> float:
        if self.randomizer is None:
            self.randomizer = RoughRandom(self.seed)
        return self.randomizer.next()


def _r_offset(min_v: float, max_v: float, o: RoughOptions, gain: float = 1.0) -> float:
    return o.roughness * gain * ((o.rnd() * (max_v - min_v)) + min_v)


def _r_offset_opt(x: float, o: RoughOptions, gain: float = 1.0) -> float:
    return _r_offset(-x, x, o, gain)


def _r_line_ops(x1: float, y1: float, x2: float, y2: float, o: RoughOptions,
                move: bool, overlay: bool) -> list[tuple]:
    length_sq = (x1 - x2) ** 2 + (y1 - y2) ** 2
    length = math.sqrt(length_sq)
    if length < 200:
        gain = 1.0
    elif length > 500:
        gain = 0.4
    else:
        gain = -0.0016668 * length + 1.233334
    offset = o.max_randomness or 0.0
    if offset * offset * 100 > length_sq:
        offset = length / 10.0
    half = offset / 2.0
    diverge = 0.2 + o.rnd() * 0.2
    mid_x = o.bowing * o.max_randomness * (y2 - y1) / 200.0
    mid_y = o.bowing * o.max_randomness * (x1 - x2) / 200.0
    mid_x = _r_offset_opt(mid_x, o, gain)
    mid_y = _r_offset_opt(mid_y, o, gain)
    pv = o.preserve_vertices
    ops: list[tuple] = []

    def rh() -> float:
        return _r_offset_opt(half, o, gain)

    def rf() -> float:
        return _r_offset_opt(offset, o, gain)

    if move:
        if overlay:
            ops.append(("move", (x1 + (0.0 if pv else rh()), y1 + (0.0 if pv else rh()))))
        else:
            ops.append(("move", (x1 + (0.0 if pv else _r_offset_opt(offset, o, gain)),
                                 y1 + (0.0 if pv else _r_offset_opt(offset, o, gain)))))
    if overlay:
        ops.append(("bcurve", (
            mid_x + x1 + (x2 - x1) * diverge + rh(), mid_y + y1 + (y2 - y1) * diverge + rh(),
            mid_x + x1 + 2 * (x2 - x1) * diverge + rh(), mid_y + y1 + 2 * (y2 - y1) * diverge + rh(),
            x2 + (0.0 if pv else rh()), y2 + (0.0 if pv else rh()))))
    else:
        ops.append(("bcurve", (
            mid_x + x1 + (x2 - x1) * diverge + rf(), mid_y + y1 + (y2 - y1) * diverge + rf(),
            mid_x + x1 + 2 * (x2 - x1) * diverge + rf(), mid_y + y1 + 2 * (y2 - y1) * diverge + rf(),
            x2 + (0.0 if pv else rf()), y2 + (0.0 if pv else rf()))))
    return ops


def _r_double_line(x1: float, y1: float, x2: float, y2: float, o: RoughOptions,
                   filling: bool = False) -> list[tuple]:
    single = o.disable_multi_stroke_fill if filling else o.disable_multi_stroke
    o1 = _r_line_ops(x1, y1, x2, y2, o, True, False)
    if single:
        return o1
    o2 = _r_line_ops(x1, y1, x2, y2, o, True, True)
    return o1 + o2


def _r_curve(points: list[tuple[float, float]], o: RoughOptions) -> list[tuple]:
    n = len(points)
    ops: list[tuple] = []
    if n > 3:
        s = 1.0 - o.curve_tightness
        ops.append(("move", (points[1][0], points[1][1])))
        for i in range(1, n - 2):
            p0 = points[i]
            p_prev = points[i - 1]
            p_next = points[i + 1]
            p_next2 = points[i + 2]
            b1 = (p0[0] + (s * p_next[0] - s * p_prev[0]) / 6.0,
                  p0[1] + (s * p_next[1] - s * p_prev[1]) / 6.0)
            b2 = (p_next[0] + (s * p0[0] - s * p_next2[0]) / 6.0,
                  p_next[1] + (s * p0[1] - s * p_next2[1]) / 6.0)
            ops.append(("bcurve", (b1[0], b1[1], b2[0], b2[1], p_next[0], p_next[1])))
    elif n == 3:
        ops.append(("move", (points[1][0], points[1][1])))
        ops.append(("bcurve", (points[1][0], points[1][1], points[2][0], points[2][1],
                               points[2][0], points[2][1])))
    elif n == 2:
        ops.extend(_r_line_ops(points[0][0], points[0][1], points[1][0], points[1][1], o, True, True))
    return ops


def _r_curve_with_offset(points: list[tuple[float, float]], offset: float,
                         o: RoughOptions) -> list[tuple]:
    if offset == 0:
        return _r_curve(points, o)
    n = len(points)
    ps: list[tuple[float, float]] = []
    for i, p in enumerate(points):
        if i == 0 or i == n - 1:
            for _ in range(2):
                ps.append((p[0] + _r_offset_opt(offset, o), p[1] + _r_offset_opt(offset, o)))
        else:
            ps.append((p[0] + _r_offset_opt(offset, o), p[1] + _r_offset_opt(offset, o)))
    return _r_curve(ps, o)


def _r_ellipse_params(width: float, height: float, o: RoughOptions) -> tuple[float, float, float]:
    psq = math.sqrt(math.pi * 2 * math.sqrt((width / 2.0) ** 2 + (height / 2.0) ** 2) / 2.0)
    step_count = math.ceil(max(o.curve_step_count, o.curve_step_count / math.sqrt(200.0) * psq))
    increment = (math.pi * 2.0) / max(4, step_count)
    rx = abs(width / 2.0)
    ry = abs(height / 2.0)
    fit = 1.0 - o.curve_fitting
    rx += _r_offset(-rx * fit, rx * fit, o)
    ry += _r_offset(-ry * fit, ry * fit, o)
    return increment, rx, ry


def _r_ellipse_points(cx: float, cy: float, rx: float, ry: float, increment: float,
                      overlap: float = 1.0) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    start_angle = -math.pi / 2.0 - increment * overlap
    end_angle = 1.5 * math.pi + 0.01
    n = max(6, int(math.ceil((end_angle - start_angle) / increment)))
    for i in range(n + 1):
        a = start_angle + (end_angle - start_angle) * i / n
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts


def _r_ellipse_ops(cx: float, cy: float, width: float, height: float,
                   o: RoughOptions) -> list[tuple]:
    increment, rx, ry = _r_ellipse_params(width, height, o)
    pts = _r_ellipse_points(cx, cy, rx, ry, increment)
    o1 = _r_curve_with_offset(pts, _r_offset(0.1, _r_offset(0.4, 1.0, o), o), o)
    if o.disable_multi_stroke or o.roughness == 0:
        return o1
    pts2 = _r_ellipse_points(cx, cy, rx, ry, increment, overlap=1.25)
    o2 = _r_curve_with_offset(pts2, _r_offset(0.1, _r_offset(0.4, 1.5, o), o), o)
    return o1 + o2


def _ops_to_d(ops: list[tuple]) -> str:
    parts = []
    for op, data in ops:
        if op == "move":
            parts.append(f"M{fmt(data[0])} {fmt(data[1])}")
        elif op == "bcurve":
            parts.append("C" + " ".join(fmt(v) for v in data))
        elif op == "line":
            parts.append(f"L{fmt(data[0])} {fmt(data[1])}")
    return " ".join(parts)


def _polygon_d(poly: list[tuple[float, float]]) -> str:
    if not poly:
        return ""
    return "M" + " L".join(f"{fmt(x)} {fmt(y)}" for x, y in poly) + " Z"


def _hachure_segments(poly: list[tuple[float, float]], gap: float,
                      angle_deg: float) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    rot = [(x * ca + y * sa, -x * sa + y * ca) for x, y in poly]
    ys = [p[1] for p in rot]
    ymin, ymax = min(ys), max(ys)
    segs = []
    y = ymin + gap * 0.5
    n = len(rot)
    guard = 0
    while y < ymax and guard < 20000:
        guard += 1
        xs = []
        for i in range(n):
            x1, y1 = rot[i]
            x2, y2 = rot[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                t = (y - y1) / (y2 - y1)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa, xb = xs[k], xs[k + 1]
            if xb - xa < 0.5:
                continue
            segs.append(((xa * ca - y * sa, xa * sa + y * ca),
                         (xb * ca - y * sa, xb * sa + y * ca)))
        y += gap
    return segs


def _rough_fill_ops(poly: list[tuple[float, float]] | None, o: RoughOptions,
                    fill_style: str, gap: float, angle: float) -> list[tuple]:
    if not poly or len(poly) < 3:
        return []
    if fill_style == "solid":
        return []
    ops: list[tuple] = []
    if fill_style == "cross-hatch":
        segs = _hachure_segments(poly, gap, angle) + _hachure_segments(poly, gap, angle + 90.0)
    else:
        segs = _hachure_segments(poly, gap, angle)
    if fill_style == "zigzag":
        a = math.radians(angle)
        dgx = gap / 2.0 * math.cos(a)
        dgy = gap / 2.0 * math.sin(a)
        zsegs = []
        for (p1, p2) in segs:
            zsegs.append(((p1[0] - dgx, p1[1] + dgy), p2))
            zsegs.append(((p1[0] + dgx, p1[1] - dgy), p2))
        segs = zsegs
    for (ax, ay), (bx, by) in segs:
        ops.extend(_r_double_line(ax, ay, bx, by, o, filling=True))
    return ops


def _shape_geometry(shape: str, W: float, H: float, inset: float, seed: int,
                    o: RoughOptions, starburst_points: int = 12,
                    starburst_inner_ratio: float = 0.62):
    x0, y0, x1, y1 = inset, inset, W - inset, H - inset
    if x1 - x0 < 20 or y1 - y0 < 20:
        raise CliError("BAD_ARGS", "inset 过大，画布内框不足 20px")
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    w, h = x1 - x0, y1 - y0
    if shape == "rect":
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        ops: list[tuple] = []
        for i in range(4):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % 4]
            ops.extend(_r_double_line(ax, ay, bx, by, o))
        return pts, ops
    if shape == "ellipse":
        ops = _r_ellipse_ops(cx, cy, w, h, o)
        poly = [(cx + w / 2.0 * math.cos(2 * math.pi * k / 64.0),
                 cy + h / 2.0 * math.sin(2 * math.pi * k / 64.0)) for k in range(64)]
        return poly, ops
    if shape == "starburst":
        rng = RoughRandom(seed * 31 + 5)
        spikes = int(starburst_points)
        inner_ratio = float(starburst_inner_ratio)
        pts = []
        for k in range(spikes * 2):
            a = -math.pi / 2.0 + math.pi * k / spikes
            rr = 1.0 if k % 2 == 0 else inner_ratio
            rr *= 0.93 + 0.14 * rng.next()
            pts.append((cx + math.cos(a) * w / 2.0 * rr, cy + math.sin(a) * h / 2.0 * rr))
        ops = []
        inner_r = min(w, h) * 0.075
        for k in range(0, spikes * 2, 2):
            ox, oy = pts[k]
            ang = math.atan2(oy - cy, ox - cx)
            sx, sy = cx + math.cos(ang) * inner_r, cy + math.sin(ang) * inner_r
            ops.extend(_r_double_line(sx, sy, ox, oy, o))
        ops.extend(_r_ellipse_ops(cx, cy, inner_r * 1.8, inner_r * 1.8, o))
        return pts, ops
    if shape == "arrow":
        sx, sy = x0 + w * 0.08, y0 + h * 0.80
        ex, ey = x0 + w * 0.88, y0 + h * 0.20
        mx, my = x0 + w * 0.48, y0 + h * 0.10
        pts = []
        n = 20
        for i in range(n + 1):
            t = i / n
            px = (1 - t) ** 2 * sx + 2 * (1 - t) * t * mx + t * t * ex
            py = (1 - t) ** 2 * sy + 2 * (1 - t) * t * my + t * t * ey
            pts.append((px, py))
        ops = []
        for i in range(len(pts) - 1):
            ops.extend(_r_double_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], o))
        ang = math.atan2(ey - pts[-2][1], ex - pts[-2][0])
        L = min(w, h) * 0.19
        w1 = (ex + L * math.cos(ang + math.radians(150.0)),
              ey + L * math.sin(ang + math.radians(150.0)))
        w2 = (ex + L * math.cos(ang - math.radians(150.0)),
              ey + L * math.sin(ang - math.radians(150.0)))
        ops.extend(_r_double_line(ex, ey, w1[0], w1[1], o))
        ops.extend(_r_double_line(ex, ey, w2[0], w2[1], o))
        return [(ex, ey), w1, w2], ops
    if shape == "brackets":
        lx = min(w * 0.16, 150.0)
        ly = min(h * 0.20, 150.0)
        segs = [
            ((x0, y0), (x0 + lx, y0)), ((x0, y0), (x0, y0 + ly)),
            ((x1 - lx, y0), (x1, y0)), ((x1, y0), (x1, y0 + ly)),
            ((x1, y1 - ly), (x1, y1)), ((x1, y1), (x1 - lx, y1)),
            ((x0, y1), (x0 + lx, y1)), ((x0, y1 - ly), (x0, y1)),
        ]
        ops = []
        for (ax, ay), (bx, by) in segs:
            ops.extend(_r_double_line(ax, ay, bx, by, o))
        return None, ops
    raise CliError("BAD_ARGS", f"未知 shape: {shape}")


def cmd_rough_frame(args) -> dict:
    out_format(args.out, ("svg",))
    shape = args.shape
    if shape not in ("rect", "ellipse", "starburst", "arrow", "brackets"):
        raise CliError("BAD_ARGS", f"未知 shape: {shape}")
    W, H = int(args.width), int(args.height)
    check_dims(W, H)
    if W < 60 or H < 60:
        raise CliError("BAD_ARGS", "width / height 至少 60")
    roughness = float(args.roughness)
    bowing = float(args.bowing)
    max_rnd = float(args.max_randomness)
    if roughness < 0 or bowing < 0 or max_rnd < 0:
        raise CliError("BAD_ARGS", "roughness / bowing / max-randomness 不能为负")
    gap = float(args.hachure_gap)
    if gap <= 0:
        raise CliError("BAD_ARGS", "hachure-gap 必须大于 0")
    fill_style = args.fill_style
    if fill_style not in ("hachure", "zigzag", "cross-hatch", "solid"):
        raise CliError("BAD_ARGS", f"未知 fill-style: {fill_style}")
    sw = float(args.stroke_width)
    if sw <= 0:
        raise CliError("BAD_ARGS", "stroke-width 必须大于 0")
    stroke = parse_color(args.stroke or "#111111", allow_none=False)
    fill = parse_color(args.fill) if args.fill else None
    bg = parse_color(args.bg) if args.bg else None
    seed = int(args.seed)
    points = int(args.points)
    inner_ratio = float(args.inner_ratio)
    if points < 3 or points > 120:
        raise CliError("BAD_ARGS", "points 需在 3..120 之间")
    if not math.isfinite(inner_ratio) or not (0.05 <= inner_ratio <= 0.95):
        raise CliError("BAD_ARGS", "inner-ratio 需在 0.05..0.95 之间")
    o = RoughOptions(seed=seed, roughness=roughness, bowing=bowing,
                     max_randomness=max_rnd, curve_step_count=int(args.curve_step_count),
                     disable_multi_stroke=bool(args.no_double_stroke),
                     hachure_angle=float(args.hachure_angle), hachure_gap=gap)
    fill_poly, outline_ops = _shape_geometry(
        shape, float(W), float(H), float(args.inset), seed, o,
        starburst_points=points, starburst_inner_ratio=inner_ratio)
    fill_ops: list[tuple] = []
    if fill is not None and fill_poly:
        fill_ops = _rough_fill_ops(fill_poly, o, fill_style, gap, o.hachure_angle)
    fill_weight = max(0.8, sw / 2.0)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="procedural" '
        f'data-effect="rough-frame" data-shape="{shape}" data-seed="{seed}" '
        f'data-fill-style="{fill_style if fill is not None else "none"}" '
        f'width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
    ]
    if bg is not None:
        parts.append(f'<rect width="{W}" height="{H}" fill="{css_hex(bg)}"/>')
    if fill is not None and fill_poly:
        if fill_style == "solid":
            parts.append(f'<path d="{_polygon_d(fill_poly)}" fill="{css_hex(fill)}" stroke="none"/>')
        elif fill_ops:
            parts.append(
                f'<path data-role="fill" d="{_ops_to_d(fill_ops)}" fill="none" '
                f'stroke="{css_hex(fill)}" stroke-width="{fmt(fill_weight)}" '
                f'stroke-linecap="round" stroke-linejoin="round"/>')
    parts.append(
        f'<path data-role="outline" d="{_ops_to_d(outline_ops)}" fill="none" '
        f'stroke="{css_hex(stroke)}" stroke-width="{fmt(sw)}" '
        f'stroke-linecap="round" stroke-linejoin="round"/>')
    parts.append("</svg>\n")
    svg = "".join(parts)
    nbytes = write_text(args.out, svg)
    meta = {"ok": True, "cmd": "procedural_fx", "effect": "rough-frame", "out": args.out,
            "format": "svg", "shape": shape, "width": W, "height": H, "seed": seed,
            "roughness": roughness, "fill_style": fill_style if fill is not None else "none",
            "stroke_ops": len(outline_ops), "fill_ops": len(fill_ops),
            "fill_weight": round(fill_weight, 3), "bytes": nbytes}
    if shape == "starburst":
        meta["points"] = points
        meta["inner_ratio"] = round(inner_ratio, 4)
    return meta


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _add_common_out(p, default_w: int, default_h: int) -> None:
    p.add_argument("--out", required=True, help="输出文件路径")
    p.add_argument("--width", type=int, default=default_w, help="画布宽度 px")
    p.add_argument("--height", type=int, default=default_h, help="画布高度 px")
    p.add_argument("--seed", type=int, default=42, help="随机种子（相同种子输出逐字节一致）")


def build_parser() -> JsonArgumentParser:
    p = JsonArgumentParser(
        prog="procedural_fx.py",
        description="artboard V2.2.3 手工印刷质感与程序化纹理生成器（透明 PNG / 清晰 SVG）",
    )
    sub = p.add_subparsers(dest="effect", required=True, metavar="EFFECT")

    # 1. brush-stroke
    b = sub.add_parser("brush-stroke", help="马克笔 / 干刷 / 下划线 / 涂鸦笔画")
    _add_common_out(b, 960, 320)
    b.add_argument("--preset", default="highlighter",
                   choices=["highlighter", "dry-brush", "underline-loop", "scribble"])
    b.add_argument("--color", default=None, help="笔触颜色（缺省按预设）")
    b.add_argument("--size", type=float, default=0.0, help="笔刷直径 px（0=按画布自动）")
    b.add_argument("--opacity", type=float, default=None)
    b.add_argument("--angle", type=float, default=None, help="倾角（度，顺时针为正）")
    b.add_argument("--dry", type=float, default=None, help="dry-brush 干枯程度 0..1")
    b.add_argument("--taper", type=float, default=0.65,
                   help="dry-brush 两端收锋强度 0..1（默认 0.65）")
    b.add_argument("--bristle-jitter", dest="bristle_jitter", type=float, default=0.45,
                   help="dry-brush 笔毛抖动/毛边强度 0..1（默认 0.45）")
    b.add_argument("--variant", default="underline",
                   choices=["underline", "loop", "circle", "arrow"],
                   help="underline-loop 预设的变体")
    b.add_argument("--zigzags", type=int, default=None, help="scribble 折线数量")

    # 2. torn-paper
    t = sub.add_parser("torn-paper", help="纤维撕裂纸边（透明 PNG 纸张图层 / 套用到 --in 图像）")
    t.add_argument("--out", required=True, help="输出文件路径")
    t.add_argument("--width", type=int, default=0,
                   help="画布宽度 px（0=有 --in 用原图宽度，否则 900）")
    t.add_argument("--height", type=int, default=0,
                   help="画布高度 px（0=有 --in 用原图高度，否则 640）")
    t.add_argument("--seed", type=int, default=42, help="随机种子（相同种子输出逐字节一致）")
    t.add_argument("--in", "--input", dest="inp", default="",
                   help="可选：输入纹理 / 报纸 / 照片，撕裂纤维 alpha 遮罩直接套用到该图")
    t.add_argument("--edge", default="all", choices=list(EDGE_CHOICES))
    t.add_argument("--color", default="#F4EFE4", help="纸张底色")
    t.add_argument("--roughness", type=float, default=1.0, help="撕裂起伏强度")
    t.add_argument("--margin", type=float, default=0.07, help="纸边平均内缩（画布短边比例 0..0.4）")
    t.add_argument("--fringe", type=float, default=8.0, help="外侧纸纤维毛边宽度 px")
    t.add_argument("--crumple", type=float, default=0.35, help="纸面褶皱明暗强度 0..1")
    t.add_argument("--fringe-color", default=None)
    t.add_argument("--mask-only", action="store_true", help="仅输出纸张 alpha 形状（白色）")

    # 3. paper-crumple
    c = sub.add_parser("paper-crumple", help="揉皱纸张纹理（不透明 RGB PNG）")
    _add_common_out(c, 1200, 1600)
    c.add_argument("--paper", default="white", choices=["white", "kraft", "xuan", "newsprint"])
    c.add_argument("--strength", type=float, default=1.0, help="褶皱强度")
    c.add_argument("--folds", type=int, default=5, help="随机折痕数量")

    # 4. riso-grain
    r = sub.add_parser("riso-grain", help="孔版印刷颗粒 / 多色叠印 / 滚筒缺墨 / 半调放射")
    _add_common_out(r, 1400, 1000)
    r.add_argument("--style", default="chromatic",
                   choices=["chromatic", "dust", "roller-skip", "halftone-burst"])
    r.add_argument("--density", type=float, default=0.5, help="颗粒 / 覆盖率密度")
    r.add_argument("--colors", default=None, help="逗号分隔油墨色（chromatic / halftone-burst）")
    r.add_argument("--color", default=None, help="单色（dust / roller-skip）")
    r.add_argument("--pitch", type=float, default=11.0, help="halftone-burst 网点间距 px")
    r.add_argument("--rays", type=int, default=24, help="halftone-burst 放射线数量")
    r.add_argument("--angle", type=float, default=15.0, help="halftone-burst 基准网角（度）")
    r.add_argument("--registration", type=float, default=1.0, help="套印偏移强度 px")

    # 5. tape
    tp = sub.add_parser("tape", help="半透明和纸胶带（锯齿 / 撕裂 / 平切，可带文字）")
    tp.add_argument("--out", required=True)
    tp.add_argument("--width", type=int, default=0, help="固定画布宽（0=按旋转后包围盒自动）")
    tp.add_argument("--height", type=int, default=0, help="固定画布高（0=自动）")
    tp.add_argument("--tape-width", type=float, default=460.0)
    tp.add_argument("--tape-height", type=float, default=112.0)
    tp.add_argument("--angle", type=float, default=-3.0, help="旋转角（度，顺时针为正）")
    tp.add_argument("--seed", type=int, default=42)
    tp.add_argument("--color", default="#F2E3BE")
    tp.add_argument("--text", default="")
    tp.add_argument("--text-color", default="#2A2622")
    tp.add_argument("--opacity", type=float, default=0.86)
    tp.add_argument("--ends", default="serrated", choices=["serrated", "torn", "straight"])
    tp.add_argument("--font", default="lxgw-wenkai")

    # 6. ascii-field
    a = sub.add_parser("ascii-field", help="密度映射 ASCII 字符场（SVG / PNG / HTML）")
    a.add_argument("--out", required=True, help="输出 .svg / .png / .html")
    a.add_argument("--in", dest="inp", default="", help="输入图像（可选，按亮度映射密度）")
    a.add_argument("--field", default="radial", choices=["radial", "wave"],
                   help="无输入图像时的程序化密度场")
    a.add_argument("--cols", type=int, default=96)
    a.add_argument("--rows", type=int, default=0, help="0=按比例自动")
    a.add_argument("--ramp", default=" .:-=+*#%@", help="由稀到密的字符梯度")
    a.add_argument("--fg", default="#F4F1E8")
    a.add_argument("--bg", default="#0E0E0F", help="背景色；传 transparent/none 可透明")
    a.add_argument("--accent", default="#FF5D8F")
    a.add_argument("--font-size", type=float, default=16.0)
    a.add_argument("--rays", type=int, default=18, help="radial 放射线数量")
    a.add_argument("--contrast", type=float, default=1.25,
                   help="密度对比度（默认 1.25，以 0.5 为支点拉开明暗层次）")
    a.add_argument("--seed", type=int, default=7)
    a.add_argument("--mono-font", default="", help="PNG 等宽字体路径（缺省自动探测 Consolas 等）")

    # 7. rough-frame
    rf = sub.add_parser("rough-frame", help="手绘抖动线框 / 排线填充（SVG）")
    rf.add_argument("--out", required=True)
    rf.add_argument("--shape", default="rect",
                    choices=["rect", "ellipse", "starburst", "arrow", "brackets"])
    rf.add_argument("--points", type=int, default=12,
                    help="starburst 尖角数量（默认 12，如 11 点编辑风爆炸贴）")
    rf.add_argument("--inner-ratio", dest="inner_ratio", type=float, default=0.62,
                    help="starburst 内凹半径比例 0.05..0.95（默认 0.62）")
    rf.add_argument("--width", type=int, default=800)
    rf.add_argument("--height", type=int, default=560)
    rf.add_argument("--inset", type=float, default=34.0)
    rf.add_argument("--seed", type=int, default=42)
    rf.add_argument("--roughness", type=float, default=1.0)
    rf.add_argument("--bowing", type=float, default=1.0)
    rf.add_argument("--max-randomness", type=float, default=2.0)
    rf.add_argument("--stroke", default="#111111")
    rf.add_argument("--stroke-width", type=float, default=3.0)
    rf.add_argument("--fill", default="", help="排线填充颜色（空=不填充）")
    rf.add_argument("--fill-style", default="hachure",
                    choices=["hachure", "zigzag", "cross-hatch", "solid"])
    rf.add_argument("--hachure-gap", type=float, default=12.0)
    rf.add_argument("--hachure-angle", type=float, default=-41.0)
    rf.add_argument("--no-double-stroke", action="store_true")
    rf.add_argument("--curve-step-count", type=int, default=9)
    rf.add_argument("--bg", default="", help="背景色（空=透明）")
    return p


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    try:
        parser = build_parser()
        args = parser.parse_args(argv)
        handlers = {
            "brush-stroke": cmd_brush_stroke,
            "torn-paper": cmd_torn_paper,
            "paper-crumple": cmd_paper_crumple,
            "riso-grain": cmd_riso_grain,
            "tape": cmd_tape,
            "ascii-field": cmd_ascii_field,
            "rough-frame": cmd_rough_frame,
        }
        fn = handlers.get(args.effect)
        if fn is None:
            raise CliError("BAD_ARGS", f"未知效果: {args.effect}")
        result = fn(args)
        emit(result)
        return 0
    except CliError as exc:
        payload = {"ok": False, "error": exc.code, "message": exc.message}
        payload.update(exc.extra)
        emit(payload)
        return 1
    except Exception as exc:
        emit({"ok": False, "error": "INTERNAL_ERROR",
              "message": f"{type(exc).__name__}: {exc}"})
        return 1


if __name__ == "__main__":
    sys.exit(main())



