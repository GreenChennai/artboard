"""artboard V2.2.3 艺术字形引擎（稳定 --seed；stdout 单行 JSON）。

基于 fontTools + PIL + NumPy 的高质感标题字生成器，解决常规 CSS 字体无法完成的
非规则标题工艺：

  python scripts/glyph_art.py ransom --font zcool-kuaile --text "WANTED" --out out.svg
  python scripts/glyph_art.py sticker --font zcool-kuaile --text "HELLO *WORLD*" --out out.png
  python scripts/glyph_art.py halftone-word --font zcool-kuaile --text "ASCII" --angle 45 --out out.svg
  python scripts/glyph_art.py arch-extrude --font zcool-kuaile --text "时光机" --arc-deg 35 --out out.svg
  python scripts/glyph_art.py stroke-split --font zcool-kuaile --text "拆解" --accent-chars 解 --out out.svg

模式：
  ransom         勒索信/撕纸片单字拼贴（独立旋转、错位、缩放、撕纸多边形与柔和投影）
  sticker        平滑外扩圆润贴纸字（精确欧氏距离变换，外部圆润描边、双环、硬投影、*高亮*语法）
  halftone-word  变径半调点阵主标（字形距离场 + 外扩光晕密度场 + 旋转点阵）
  arch-extrude   弧形/波浪基线上的 3D 挤出复古漫画字（粗描边 + 多步实体挤出 + 渐变）
  stroke-split   fontTools 轮廓拆解（逐轮廓旋转/散落/换色，可选水平切片故障）

输出：--out 以 .svg 结尾输出可编辑 SVG；以 .png 结尾输出透明 RGBA PNG。
失败时 stdout 仍输出单行 {"ok": false, "error": ...} JSON，进程退出码 1。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from xml.sax.saxutils import escape as xml_escape

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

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


# --------------------------------------------------------------------------- #
# 颜色 / 文件 / 图像工具
# --------------------------------------------------------------------------- #
_NAMED = {
    "white": (255, 255, 255, 255), "black": (0, 0, 0, 255),
    "red": (255, 0, 0, 255), "yellow": (255, 255, 0, 255),
    "blue": (0, 0, 255, 255), "green": (0, 128, 0, 255),
}


def parse_color(value: str | None, allow_none: bool = True):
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


def color_css(value: str | None) -> str | None:
    c = parse_color(value)
    if c is None:
        return None
    if c[3] == 255:
        return f"#{c[0]:02X}{c[1]:02X}{c[2]:02X}"
    return f"#{c[0]:02X}{c[1]:02X}{c[2]:02X}{c[3]:02X}"


def parse_palette(value: str) -> list[tuple[int, int, int, int]]:
    cols = []
    for part in str(value).split(","):
        part = part.strip()
        if not part:
            continue
        c = parse_color(part, allow_none=False)
        cols.append(c)
    if not cols:
        raise CliError("BAD_COLOR", "palette 不能为空")
    return cols


def luminance(c) -> float:
    r, g, b = c[0] / 255.0, c[1] / 255.0, c[2] / 255.0
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def resolve_font(font: str) -> str:
    if font and os.path.isfile(font):
        return font
    if font:
        import glob
        for ext in ("ttf", "otf", "TTF", "OTF"):
            hit = sorted(glob.glob(os.path.join(ROOT, "fonts", font, f"*.{ext}")))
            if hit:
                return hit[0]
    raise CliError("FONT_NOT_FOUND", f"字体未找到: {font}",
                   hint="传字体文件路径或 fonts/ 下的 slug；缺失时 fetch_font.py <slug>")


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


def resize_rgba_premultiplied(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """预乘 alpha 后重采样，避免透明边缘出现黑/白描边晕圈。"""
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


def shift2d(arr: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """整数像素位移，空出的部分填 0（dx>0 向右，dy>0 向下）。"""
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


# --------------------------------------------------------------------------- #
# 精确欧氏距离变换（Felzenszwalb & Huttenlocher 1D 下包络，纯 NumPy/Python）
# --------------------------------------------------------------------------- #
def _edt_1d(f: list[float]) -> list[float]:
    n = len(f)
    if n == 0:
        return []
    v = [0] * n
    z = [0.0] * (n + 1)
    k = 0
    v[0] = 0
    z[0] = -1e30
    z[1] = 1e30
    for q in range(1, n):
        fq = f[q] + q * q
        while True:
            p = v[k]
            s = (fq - (f[p] + p * p)) / (2.0 * (q - p))
            if s > z[k] or k == 0:
                break
            k -= 1
        if s <= z[k]:
            # 只有 k == 0 时可能发生（z[0] = -1e30），直接覆盖
            v[0] = q
            z[0] = -1e30
            z[1] = 1e30
            continue
        k += 1
        v[k] = q
        z[k] = s
        z[k + 1] = 1e30
    d = [0.0] * n
    k = 0
    for q in range(n):
        while z[k + 1] < q:
            k += 1
        p = v[k]
        dq = q - p
        d[q] = dq * dq + f[p]
    return d


def edt_squared(mask: np.ndarray) -> np.ndarray:
    """精确二维平方欧氏距离：每个像素到最近 True 像素的距离平方；无 True 返回 inf。"""
    mask = np.asarray(mask, dtype=bool)
    h, w = mask.shape
    if h == 0 or w == 0 or not mask.any():
        return np.full((h, w), np.inf, dtype=np.float64)
    INF = 1.0e12
    f = np.where(mask, 0.0, INF)
    tmp = np.full((h, w), INF, dtype=np.float64)
    for y in range(h):
        if mask[y].any():
            tmp[y] = _edt_1d(f[y].tolist())
    out = np.full((h, w), INF, dtype=np.float64)
    for x in range(w):
        col = tmp[:, x]
        if (col < INF).any():
            out[:, x] = _edt_1d(col.tolist())
    return out


def edt_distance(mask: np.ndarray) -> np.ndarray:
    return np.sqrt(np.maximum(edt_squared(mask), 0.0))


# --------------------------------------------------------------------------- #
# fontTools 字形轮廓提取
# --------------------------------------------------------------------------- #
class _ContourPen:
    """收集字形闭合轮廓（三次贝塞尔统一表示，TrueType 二次曲线转三次）。"""

    def __init__(self, glyph_set):
        from fontTools.pens.basePen import BasePen

        pen = self
        self.contours: list[dict] = []
        self._cur: dict | None = None

        class _Pen(BasePen):
            def _moveTo(self, p):
                pen._cur = {"start": (float(p[0]), float(p[1])), "segs": []}
                pen.contours.append(pen._cur)

            def _lineTo(self, p):
                if pen._cur is not None:
                    pen._cur["segs"].append(("L", (float(p[0]), float(p[1]))))

            def _curveToOne(self, p1, p2, p3):
                if pen._cur is not None:
                    pen._cur["segs"].append((
                        "C",
                        (float(p1[0]), float(p1[1])),
                        (float(p2[0]), float(p2[1])),
                        (float(p3[0]), float(p3[1])),
                    ))

            def _qCurveToOne(self, p1, p2):
                if pen._cur is None:
                    return
                p0 = self._getCurrentPoint()
                c1 = (p0[0] + 2.0 / 3.0 * (p1[0] - p0[0]),
                      p0[1] + 2.0 / 3.0 * (p1[1] - p0[1]))
                c2 = (p2[0] + 2.0 / 3.0 * (p1[0] - p2[0]),
                      p2[1] + 2.0 / 3.0 * (p1[1] - p2[1]))
                pen._cur["segs"].append(("C", c1, c2, (float(p2[0]), float(p2[1]))))

            def _closePath(self):
                pass

            def _endPath(self):
                pass

        self._pen_cls = _Pen
        self.glyph_set = glyph_set

    def draw(self, glyph_name: str):
        p = self._pen_cls(self.glyph_set)
        # 使用 glyph_set 的绘制入口（支持复合字形展开）
        self.glyph_set[glyph_name].draw(p)
        return p


def _collect_contours(glyph_set, glyph_name: str) -> list[dict]:
    collector = _ContourPen(glyph_set)
    collector.draw(glyph_name)
    return collector.contours


class FontData:
    def __init__(self, path: str):
        from fontTools.ttLib import TTFont

        self.path = path
        self.tt = TTFont(path, fontNumber=0)
        self.upm = float(self.tt["head"].unitsPerEm)
        self.cmap = self.tt.getBestCmap() or {}
        self.gs = self.tt.getGlyphSet()
        self.hhea = self.tt["hhea"]
        self.asc = float(self.hhea.ascent)
        self.desc = float(self.hhea.descent)
        self._cache: dict[str, dict] = {}

    def glyph(self, ch: str) -> dict:
        if ch in self._cache:
            return self._cache[ch]
        gname = self.cmap.get(ord(ch))
        if gname is None:
            raise CliError("GLYPH_MISSING", f"字体缺少字符 {ch!r}",
                           font=self.path, char=ch)
        from fontTools.pens.boundsPen import BoundsPen

        bp = BoundsPen(self.gs)
        self.gs[gname].draw(bp)
        contours = _collect_contours(self.gs, gname)
        if ch.strip() and (not contours or bp.bounds is None):
            raise CliError("GLYPH_MISSING", f"字体缺少可见轮廓: {ch!r}",
                           font=self.path, char=ch)
        info = {
            "name": gname,
            "contours": contours,
            "bounds": bp.bounds,
            "advance": float(self.gs[gname].width),
        }
        self._cache[ch] = info
        return info

    def advance(self, ch: str, fallback: float = 0.3) -> float:
        try:
            return self.glyph(ch)["advance"]
        except CliError:
            if not ch.strip():
                return self.upm * fallback
            raise

    def has_char(self, ch: str) -> bool:
        return ord(ch) in self.cmap


def contour_to_d(contour: dict, tf) -> str:
    x, y = tf(*contour["start"])
    parts = [f"M{fmt(x)} {fmt(y)}"]
    for seg in contour["segs"]:
        if seg[0] == "L":
            px, py = tf(*seg[1])
            parts.append(f"L{fmt(px)} {fmt(py)}")
        else:
            x1, y1 = tf(*seg[1])
            x2, y2 = tf(*seg[2])
            x3, y3 = tf(*seg[3])
            parts.append(f"C{fmt(x1)} {fmt(y1)} {fmt(x2)} {fmt(y2)} {fmt(x3)} {fmt(y3)}")
    parts.append("Z")
    return "".join(parts)


def glyph_centered_path(info: dict, font: FontData, size_px: float) -> str:
    """字形路径，原点位于墨迹包围盒中心（y 向下）。"""
    xmin, ymin, xmax, ymax = info["bounds"]
    cx = (xmin + xmax) / 2.0
    cy = (ymin + ymax) / 2.0
    s = size_px / font.upm

    def tf(x, y):
        return ((x - cx) * s, -(y - cy) * s)

    return "".join(contour_to_d(c, tf) for c in info["contours"])


def glyph_baseline_path(info: dict, font: FontData, size_px: float, ox: float, baseline_y: float) -> str:
    s = size_px / font.upm

    def tf(x, y):
        return (ox + x * s, baseline_y - y * s)

    return "".join(contour_to_d(c, tf) for c in info["contours"])


def parse_highlight(text: str) -> list[tuple[str, bool]]:
    """解析 *highlight* 语法，返回 [(char, is_highlight)]。"""
    marker = "\x00STAR\x00"
    text = text.replace("\\*", marker)
    out: list[tuple[str, bool]] = []
    hot = False
    i = 0
    while i < len(text):
        if text.startswith(marker, i):
            out.append(("*", hot))
            i += len(marker)
            continue
        ch = text[i]
        if ch == "*":
            hot = not hot
            i += 1
            continue
        out.append((ch, hot))
        i += 1
    return out


def check_output_format(out: str) -> str:
    low = out.lower()
    if low.endswith(".svg"):
        return "svg"
    if low.endswith(".png"):
        return "png"
    raise CliError("BAD_OUTPUT", f"输出文件需以 .svg 或 .png 结尾: {out}")


def pil_font(path: str, size_px: float, text: str = "") -> ImageFont.FreeTypeFont:
    size = max(1, int(round(size_px)))
    font = ImageFont.truetype(path, size)
    # 已知问题字库在不同字号下损坏的字不同，不能用单字探针判定整行安全。
    if font.getname() == ('Microsoft YaHei', 'Bold'):
        safe = os.path.join(ROOT, 'fonts', 'source-han-sans', 'NotoSansSC-VF.ttf')
        if os.path.isfile(safe):
            replacement = ImageFont.truetype(str(safe), size)
            replacement.set_variation_by_axes([700])
            return replacement
        return ImageFont.truetype('simhei.ttf', size)
    return font


def _ink_bounds(font, text, tracking):
    """Line box expanded to contain ink, in supersampled baseline coordinates."""
    asc, desc = font.getmetrics()
    left, top, right, bottom = 0.0, -asc, 0.0, desc
    cursor = 0.0
    for ch in text:
        l, t, r, b = font.getbbox(ch, anchor="ls")
        left, top = min(left, cursor + l), min(top, t)
        right, bottom = max(right, cursor + r), max(bottom, b)
        cursor += font.getlength(ch) + tracking
    return left, top, right, bottom


def draw_glyph_centered(draw: ImageDraw.ImageDraw, ch: str, font, cx: float, cy: float,
                        fill, stroke_width: int = 0, stroke_fill=None) -> None:
    bbox = font.getbbox(ch, anchor="ls", stroke_width=stroke_width)
    l, t, r, b = bbox
    x = cx - (l + r) / 2.0
    y = cy - (t + b) / 2.0
    draw.text((x, y), ch, font=font, fill=fill, anchor="ls",
              stroke_width=stroke_width, stroke_fill=stroke_fill)


def _over(dst_rgb: np.ndarray, dst_a: np.ndarray, src_rgb, src_a: np.ndarray):
    """src over dst（0..1 直 alpha 合成）；2D alpha 输入返回 2D alpha 输出。"""
    src_rgb = np.asarray(src_rgb, dtype=np.float32)
    if src_rgb.ndim == 1:
        src_rgb = src_rgb.reshape(1, 1, 3)
    sa = np.asarray(src_a, dtype=np.float32)
    da = np.asarray(dst_a, dtype=np.float32)
    squeeze = (sa.ndim == 2 and da.ndim == 2)
    sa_e = sa[..., None] if sa.ndim == 2 else sa
    da_e = da[..., None] if da.ndim == 2 else da
    out_a_e = sa_e + da_e * (1.0 - sa_e)
    src_rgb_e = src_rgb[..., None] if src_rgb.ndim == 2 else src_rgb
    if src_rgb_e.ndim == 3 and src_rgb_e.shape[-2:] == out_a_e.shape[:2]:
        pass
    num = src_rgb_e * sa_e + dst_rgb * da_e * (1.0 - sa_e)
    out_rgb = np.where(out_a_e > 1e-6, num / np.maximum(out_a_e, 1e-6), 0.0)
    out_a = out_a_e[..., 0] if squeeze else out_a_e
    return out_rgb, out_a


def _rgba_float_to_image(rgb: np.ndarray, alpha: np.ndarray) -> Image.Image:
    if alpha.ndim == 2:
        alpha = alpha[..., None]
    arr = np.concatenate([np.clip(rgb, 0, 1) * 255.0, np.clip(alpha, 0, 1) * 255.0], axis=-1)
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


# --------------------------------------------------------------------------- #
# 模式 1：ransom — 勒索信 / 撕纸片单字拼贴
# --------------------------------------------------------------------------- #
def _torn_polygon(x0: float, y0: float, x1: float, y1: float,
                  rng: random.Random, amp: float, step: float) -> list[tuple[float, float]]:
    w, h = x1 - x0, y1 - y0
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    cj = [(cx + rng.uniform(-amp * 0.45, amp * 0.45),
           cy + rng.uniform(-amp * 0.45, amp * 0.45)) for cx, cy in corners]
    sides = [
        (cj[0], cj[1], (0.0, -1.0), w),
        (cj[1], cj[2], (1.0, 0.0), h),
        (cj[2], cj[3], (0.0, 1.0), w),
        (cj[3], cj[0], (-1.0, 0.0), h),
    ]
    pts: list[tuple[float, float]] = []
    for (ax, ay), (bx, by), (nx, ny), length in sides:
        n = max(3, int(round(length / max(step, 4.0))))
        coarse_n = max(2, n // 3)
        coarse = [rng.uniform(-amp * 0.65, amp * 0.65) for _ in range(coarse_n + 1)]
        for k in range(n):
            t = k / float(n)
            pos = t * coarse_n
            i = min(int(pos), coarse_n - 1)
            u = pos - i
            u = (1.0 - math.cos(u * math.pi)) / 2.0
            off = coarse[i] * (1 - u) + coarse[i + 1] * u + rng.uniform(-amp * 0.5, amp * 0.5)
            if rng.random() < 0.10:
                off -= rng.uniform(amp * 0.5, amp * 1.6)
            px = ax + (bx - ax) * t + nx * off
            py = ay + (by - ay) * t + ny * off
            pts.append((px, py))
    return pts


def _rotate_pt(px: float, py: float, deg: float) -> tuple[float, float]:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (px * c - py * s, px * s + py * c)


def cmd_ransom(args) -> dict:
    out_kind = check_output_format(args.out)
    if not args.text.strip():
        raise CliError("EMPTY_TEXT", "text 不能为空")
    main_path = resolve_font(args.font)
    alt_path = resolve_font(args.alt_font) if args.alt_font else None
    fonts: dict[str, FontData] = {}

    def fd(path: str) -> FontData:
        if path not in fonts:
            fonts[path] = FontData(path)
        return fonts[path]

    main_fd = fd(main_path)
    if alt_path:
        fd(alt_path)
    palette = parse_palette(args.palette)
    fixed_ink = parse_color(args.ink, allow_none=False) if args.ink else None
    bg = parse_color(args.bg)

    rng = random.Random(args.seed)
    size = float(args.size)
    cursor = 0.0
    glyphs = []
    prev_palette_idx = -1
    glyph_index = 0
    shadow_dx = size * 0.018
    shadow_dy = size * 0.024

    for ch in args.text:
        if ch.isspace():
            cursor += size * 0.34 + rng.uniform(-0.03, 0.05) * size
            continue
        use_alt = bool(alt_path and (glyph_index % 2 == 1))
        font_path = alt_path if use_alt else main_path
        f = fd(font_path)
        info = f.glyph(ch)
        scale_var = rng.uniform(args.scale_min, args.scale_max)
        angle = rng.uniform(-args.jitter_deg, args.jitter_deg)
        dy = rng.uniform(-0.09, 0.09) * size
        xmin, ymin, xmax, ymax = info["bounds"]
        scale_f = size / f.upm * scale_var
        iw = (xmax - xmin) * scale_f
        ih = (ymax - ymin) * scale_f
        pad_x = size * 0.19
        pad_y = size * 0.15
        pw = max(iw + 2 * pad_x, size * 0.52 * scale_var)
        ph = max(ih + 2 * pad_y, size * 0.60 * scale_var)

        if len(palette) == 1:
            pidx = 0
        else:
            pidx = rng.randrange(len(palette))
            if pidx == prev_palette_idx:
                pidx = (pidx + 1 + rng.randrange(len(palette) - 1)) % len(palette)
        prev_palette_idx = pidx
        patch_col = palette[pidx]
        if fixed_ink is not None:
            ink_col = fixed_ink
        else:
            ink_col = (23, 19, 15, 255) if luminance(patch_col) > 0.52 else (251, 246, 236, 255)

        if args.patch == "rect":
            patch_pts = [(-pw / 2, -ph / 2), (pw / 2, -ph / 2), (pw / 2, ph / 2), (-pw / 2, ph / 2)]
        else:
            amp = max(2.2, size * 0.030 * (0.8 + 0.4 * rng.random()))
            step = min(16.0, max(6.0, size * scale_var * 0.065))
            patch_pts = _torn_polygon(-pw / 2, -ph / 2, pw / 2, ph / 2, rng, amp, step)

        bold_px = size * scale_var * 0.012 if (args.weight_alternate and glyph_index % 2 == 1) else 0.0
        cx = cursor + pw / 2.0
        cy = dy
        glyphs.append({
            "char": ch, "index": glyph_index, "font_path": font_path,
            "contours": info["contours"], "font_upm": f.upm, "bounds": info["bounds"],
            "scale_var": scale_var, "angle": angle, "cx": cx, "cy": cy,
            "patch_pts": patch_pts, "patch_w": pw, "patch_h": ph,
            "patch_fill": patch_col, "ink": ink_col, "bold_px": bold_px,
            "use_alt": use_alt,
        })
        cursor += pw * 0.93 + rng.uniform(-0.015, 0.045) * size
        glyph_index += 1

    if not glyphs:
        raise CliError("EMPTY_TEXT", "没有可渲染的字形")

    # 计算旋转后的整体包围盒并平移
    minx = miny = 1e18
    maxx = maxy = -1e18
    for g in glyphs:
        for px, py in g["patch_pts"]:
            rx, ry = _rotate_pt(px, py, g["angle"])
            gx, gy = g["cx"] + rx, g["cy"] + ry
            minx, maxx = min(minx, gx), max(maxx, gx)
            miny, maxy = min(miny, gy), max(maxy, gy)
    margin = float(args.pad)
    shift_x = margin - minx
    shift_y = margin - miny
    for g in glyphs:
        g["cx"] += shift_x
        g["cy"] += shift_y
    W = int(math.ceil(maxx - minx + 2 * margin))
    H = int(math.ceil(maxy - miny + 2 * margin))
    W = max(W, 2)
    H = max(H, 2)

    if out_kind == "svg":
        defs = []
        if args.shadow:
            defs.append(
                f'<filter id="paperShadow" x="-25%" y="-25%" width="150%" height="150%">'
                f'<feGaussianBlur in="SourceAlpha" stdDeviation="{fmt(size * 0.022)}" result="b"/>'
                f'<feOffset in="b" dx="{fmt(shadow_dx)}" dy="{fmt(shadow_dy)}" result="o"/>'
                f'<feColorMatrix in="o" type="matrix" '
                f'values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 0.30 0" result="s"/>'
                f'<feMerge><feMergeNode in="s"/><feMergeNode in="SourceGraphic"/></feMerge>'
                f'</filter>'
            )
        parts = []
        for g in glyphs:
            patch = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in g["patch_pts"])
            fill_css = color_css("#%02x%02x%02x" % g["patch_fill"][:3])
            ink_css = color_css("#%02x%02x%02x" % g["ink"][:3])
            f = fd(g["font_path"])
            s = size * g["scale_var"] / f.upm
            xmin, ymin, xmax, ymax = g["bounds"]
            gcx = (xmin + xmax) / 2.0
            gcy = (ymin + ymax) / 2.0

            def tf(x, y, s=s, gcx=gcx, gcy=gcy):
                return ((x - gcx) * s, -(y - gcy) * s)

            d = "".join(contour_to_d(c, tf) for c in g["contours"])
            stroke_attr = ""
            if g["bold_px"] > 0:
                stroke_attr = (f' stroke="{ink_css}" stroke-width="{fmt(g["bold_px"])}"'
                               f' stroke-linejoin="round" paint-order="stroke"')
            parts.append(
                f'<g data-char="{xml_escape(g["char"])}" data-index="{g["index"]}" '
                f'transform="translate({fmt(g["cx"])} {fmt(g["cy"])}) rotate({fmt(g["angle"])})">'
                f'<polygon points="{patch}" fill="{fill_css}" stroke="#00000018" stroke-width="1"/>'
                f'<path d="{d}" fill="{ink_css}"{stroke_attr}/></g>'
            )
        body = "".join(parts)
        if args.shadow:
            body = f'<g filter="url(#paperShadow)">{body}</g>'
        bg_rect = ""
        if bg is not None:
            bg_rect = f'<rect width="{W}" height="{H}" fill="{color_css("#%02x%02x%02x" % bg[:3])}"/>'
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="glyph-art" data-mode="ransom" '
            f'data-seed="{args.seed}" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'<defs>{"".join(defs)}</defs>{bg_rect}{body}</svg>\n'
        )
        nbytes = write_text(args.out, svg)
        return {"ok": True, "cmd": "glyph_art", "mode": "ransom", "out": args.out,
                "format": "svg", "width": W, "height": H, "bytes": nbytes,
                "glyphs": len(glyphs), "font": main_path, "alt_font": alt_path or "",
                "seed": args.seed, "patch": args.patch}

    # PNG 渲染（2x 超采样）
    ss = 2
    Ws, Hs = W * ss, H * ss
    content = Image.new("RGBA", (Ws, Hs), (0, 0, 0, 0))
    for g in glyphs:
        f = fd(g["font_path"])
        pw_ss = g["patch_w"] * ss
        ph_ss = g["patch_h"] * ss
        pad_t = int(math.ceil(max(g["bold_px"] * ss, 6 * ss) + 8 * ss))
        tw = int(math.ceil(pw_ss + 2 * pad_t))
        th = int(math.ceil(ph_ss + 2 * pad_t))
        tile = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        d = ImageDraw.Draw(tile)
        tcx, tcy = tw / 2.0, th / 2.0
        poly = [(tcx + x * ss, tcy + y * ss) for x, y in g["patch_pts"]]
        fill_rgba = g["patch_fill"]
        d.polygon(poly, fill=fill_rgba[:3] + (255,))
        pfont = pil_font(g["font_path"], size * g["scale_var"] * ss, g["char"])
        sw = int(round(g["bold_px"] * ss))
        draw_glyph_centered(d, g["char"], pfont, tcx, tcy, g["ink"][:3] + (255,),
                            stroke_width=sw, stroke_fill=g["ink"][:3] + (255,))
        rot = tile.rotate(-g["angle"], resample=Image.Resampling.BICUBIC, expand=True)
        px = int(round(g["cx"] * ss - rot.width / 2.0))
        py = int(round(g["cy"] * ss - rot.height / 2.0))
        _composite_at(content, rot, px, py)

    if bg is not None:
        base = Image.new("RGBA", (Ws, Hs), bg[:3] + (255,))
        base.alpha_composite(content)
        content = base

    if args.shadow:
        alpha = content.getchannel("A")
        sh_alpha = Image.new("L", (Ws, Hs), 0)
        sh_alpha.paste(alpha, (int(round(shadow_dx * ss)), int(round(shadow_dy * ss))))
        sh_alpha = sh_alpha.filter(ImageFilter.GaussianBlur(radius=max(0.5, size * 0.022 * ss)))
        sh_arr = np.asarray(sh_alpha, dtype=np.float32) * 0.30
        shadow = Image.new("RGBA", (Ws, Hs), (0, 0, 0, 0))
        shadow.putalpha(Image.fromarray(np.clip(sh_arr, 0, 255).astype(np.uint8), "L"))
        shadow.alpha_composite(content)
        content = shadow

    final = resize_rgba_premultiplied(content, (W, H))
    nbytes = save_png(final, args.out)
    return {"ok": True, "cmd": "glyph_art", "mode": "ransom", "out": args.out,
            "format": "png", "width": W, "height": H, "bytes": nbytes,
            "glyphs": len(glyphs), "font": main_path, "alt_font": alt_path or "",
            "seed": args.seed, "patch": args.patch}


def _composite_at(dst: Image.Image, src: Image.Image, x: int, y: int) -> None:
    """将 src RGBA 安全合成到 dst 的 (x, y) 位置（允许越界裁剪）。"""
    dx0, dy0 = max(0, x), max(0, y)
    dx1, dy1 = min(dst.width, x + src.width), min(dst.height, y + src.height)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    crop = src.crop((dx0 - x, dy0 - y, dx1 - x, dy1 - y))
    dst.alpha_composite(crop, dest=(dx0, dy0))


# --------------------------------------------------------------------------- #
# 模式 2：sticker — 平滑外扩圆润贴纸字
# --------------------------------------------------------------------------- #
def _sticker_svg(args, out_kind_svg=True):
    main_path = resolve_font(args.font)
    fd = FontData(main_path)
    size = float(args.size)
    s = size / fd.upm
    parsed = parse_highlight(args.text)
    if not any(not ch.isspace() for ch, _ in parsed):
        raise CliError("EMPTY_TEXT", "text 不能为空")
    fill_main = parse_color(args.fill, allow_none=False)
    fill_hi = parse_color(args.highlight, allow_none=False)
    outer_col = parse_color(args.border_color, allow_none=False)
    inner_col = parse_color(args.inner_color, allow_none=False)
    shadow_col = parse_color(args.shadow_color, allow_none=False)
    shadow_dx, shadow_dy = _parse_offset(args.shadow)
    border = max(0.0, float(args.border))
    inner_border = max(0.0, min(float(args.inner_border), border))
    tracking = float(args.tracking)
    bg = parse_color(args.bg)

    # 计算位置 + 路径
    x_cur = 0.0
    glyph_items = []
    for i, (ch, hot) in enumerate(parsed):
        adv_units = fd.advance(ch) if not ch.isspace() else fd.advance(" ")
        adv = adv_units * s
        if not ch.isspace():
            info = fd.glyph(ch)
            glyph_items.append({"char": ch, "index": i, "x": x_cur, "info": info,
                                "color": fill_hi if hot else fill_main, "hot": hot})
        x_cur += adv + tracking
    total_w = max(0.0, x_cur - tracking)
    text_h = (fd.asc - fd.desc) * s
    pad_x = max(border, inner_border) + max(shadow_dx, 0) + 16.0
    pad_y = max(border, inner_border) + max(shadow_dy, 0) + 16.0
    # Keep layout advances; grow the viewport for actual ink, including accents.
    left = top = 0.0
    for it in glyph_items:
        l, b, r, t = it["info"]["bounds"]
        left = min(left, it["x"] + l * s)
        top = min(top, (fd.asc - t) * s)
        total_w = max(total_w, it["x"] + r * s)
        text_h = max(text_h, (fd.asc - b) * s)
    baseline_y = pad_y + fd.asc * s - top
    W = int(math.ceil(total_w - left + 2 * pad_x))
    H = int(math.ceil(text_h - top + 2 * pad_y))
    W, H = max(W, 2), max(H, 2)

    def tf_factory(ox):
        def tf(x, y):
            return (pad_x - left + ox + x * s, baseline_y - y * s)
        return tf

    ds_by_color: dict[tuple, list[tuple[str, str]]] = {}
    all_paths = []
    for it in glyph_items:
        tf = tf_factory(it["x"])
        d = "".join(contour_to_d(c, tf) for c in it["info"]["contours"])
        all_paths.append((d, it["char"], it["index"]))
        key = color_css("#%02x%02x%02x" % it["color"][:3])
        ds_by_color.setdefault(key, []).append((d, it["char"], it["index"]))

    def stroke_layer(paths, color, width):
        if width <= 0:
            return ""
        return (f'<g fill="{color}" stroke="{color}" stroke-width="{fmt(width * 2)}" '
                f'stroke-linejoin="round" stroke-linecap="round">'
                + "".join(f'<path data-char="{xml_escape(ch)}" data-index="{idx}" d="{d}"/>'
                          for d, ch, idx in paths) + "</g>")

    layers = []
    if shadow_dx or shadow_dy:
        sh_css = color_css("#%02x%02x%02x" % shadow_col[:3])
        layers.append(f'<g transform="translate({fmt(shadow_dx)} {fmt(shadow_dy)})">'
                      + stroke_layer(all_paths, sh_css, border)
                      + "</g>")
    layers.append(stroke_layer(all_paths, color_css("#%02x%02x%02x" % outer_col[:3]), border))
    if inner_border > 0:
        layers.append(stroke_layer(all_paths, color_css("#%02x%02x%02x" % inner_col[:3]), inner_border))
    for css, items in ds_by_color.items():
        layers.append(f'<g fill="{css}">' + "".join(
            f'<path data-char="{xml_escape(ch)}" data-index="{idx}" d="{d}"/>'
            for d, ch, idx in items) + "</g>")
    bg_rect = ""
    if bg is not None:
        bg_rect = f'<rect width="{W}" height="{H}" fill="{color_css("#%02x%02x%02x" % bg[:3])}"/>'
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="glyph-art" data-mode="sticker" '
        f'data-seed="{args.seed}" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
        f'{bg_rect}{"".join(layers)}</svg>\n'
    )
    return main_path, svg, W, H, glyph_items, {
        "border": border, "inner_border": inner_border, "shadow": [shadow_dx, shadow_dy],
        "colors": len(ds_by_color), "glyphs": len(glyph_items),
    }


def _parse_offset(value: str) -> tuple[float, float]:
    if not value or not str(value).strip():
        return (0.0, 0.0)
    parts = [p.strip() for p in str(value).replace("x", ",").replace(" ", ",").split(",") if p.strip()]
    if len(parts) == 1:
        v = float(parts[0])
        return (v, v)
    if len(parts) != 2:
        raise CliError("BAD_ARGS", f"offset 需为 dx,dy 或 dx: {value!r}")
    try:
        return float(parts[0]), float(parts[1])
    except ValueError as exc:
        raise CliError("BAD_ARGS", f"offset 需为数字: {value!r}") from exc


def cmd_sticker(args, out_kind: str) -> dict:
    if out_kind == "svg":
        main_path, svg, W, H, glyph_items, meta = _sticker_svg(args)
        nbytes = write_text(args.out, svg)
        return {"ok": True, "cmd": "glyph_art", "mode": "sticker", "out": args.out,
                "format": "svg", "width": W, "height": H, "bytes": nbytes,
                "font": main_path, "seed": args.seed, **meta}

    # ---- PNG：PIL 字形掩码 + 精确 EDT 外扩 ----
    main_path = resolve_font(args.font)
    size = float(args.size)
    parsed = parse_highlight(args.text)
    if not any(not ch.isspace() for ch, _ in parsed):
        raise CliError("EMPTY_TEXT", "text 不能为空")
    fill_main = parse_color(args.fill, allow_none=False)
    fill_hi = parse_color(args.highlight, allow_none=False)
    outer_col = parse_color(args.border_color, allow_none=False)
    inner_col = parse_color(args.inner_color, allow_none=False)
    shadow_col = parse_color(args.shadow_color, allow_none=False)
    shadow_dx, shadow_dy = _parse_offset(args.shadow)
    border = max(0.0, float(args.border))
    inner_border = max(0.0, min(float(args.inner_border), border))
    tracking = float(args.tracking)
    bg = parse_color(args.bg)

    ss = 2
    # Measure ink at the actual render size, not the nominal 1x line height.
    font_ss = pil_font(main_path, size * ss, args.text)
    left, top, right, bottom = _ink_bounds(font_ss, (ch for ch, _ in parsed), tracking * ss)
    pad = border + 16.0
    W = math.ceil((right - left) / ss + 2 * pad + abs(shadow_dx))
    H = math.ceil((bottom - top) / ss + 2 * pad + abs(shadow_dy))
    Ws, Hs = W * ss, H * ss
    baseline_ss = (pad + max(-shadow_dy, 0)) * ss - top

    # 每种颜色一张掩码
    colors = {}
    color_masks: dict[tuple, Image.Image] = {}
    for ch, hot in parsed:
        col = fill_hi if hot else fill_main
        colors[col] = True
    for col in colors:
        color_masks[col] = Image.new("L", (Ws, Hs), 0)
    draws = {col: ImageDraw.Draw(im) for col, im in color_masks.items()}
    x_ss = (pad + max(-shadow_dx, 0)) * ss - left
    for i, (ch, hot) in enumerate(parsed):
        col = fill_hi if hot else fill_main
        if not ch.isspace():
            draws[col].text((x_ss, baseline_ss), ch, font=font_ss, fill=255, anchor="ls")
        x_ss += font_ss.getlength(ch) + (tracking * ss if i < len(parsed) - 1 else 0.0)

    union = np.zeros((Hs, Ws), dtype=np.uint8)
    for im in color_masks.values():
        union = np.maximum(union, np.asarray(im, dtype=np.uint8))
    binary = union >= 100
    if not binary.any():
        raise CliError("EMPTY_TEXT", "字形掩码为空")
    dist = edt_distance(binary)

    def silhouette_alpha(radius_final: float) -> np.ndarray:
        if radius_final <= 0:
            return union.astype(np.float32) / 255.0
        r_ss = radius_final * ss
        ring = np.clip(r_ss + 0.5 - dist, 0.0, 1.0)
        return ring.astype(np.float32)

    def col_f(c):
        return np.array([c[0] / 255.0, c[1] / 255.0, c[2] / 255.0], dtype=np.float32)

    rgb = np.zeros((Hs, Ws, 3), dtype=np.float32)
    alpha = np.zeros((Hs, Ws), dtype=np.float32)

    outer_a = silhouette_alpha(border)
    if shadow_dx or shadow_dy:
        sh_a = shift2d(outer_a, int(round(shadow_dx * ss)), int(round(shadow_dy * ss)))
        rgb, alpha = _over(rgb, alpha, col_f(shadow_col), sh_a * (shadow_col[3] / 255.0))
    rgb, alpha = _over(rgb, alpha, col_f(outer_col), outer_a * (outer_col[3] / 255.0))
    if inner_border > 0:
        inner_a = silhouette_alpha(inner_border)
        rgb, alpha = _over(rgb, alpha, col_f(inner_col), inner_a * (inner_col[3] / 255.0))
    for col, im in color_masks.items():
        m = (np.asarray(im, dtype=np.float32) / 255.0) * (col[3] / 255.0)
        rgb, alpha = _over(rgb, alpha, col_f(col), m)

    if bg is not None:
        bg_f = np.array([bg[0] / 255.0, bg[1] / 255.0, bg[2] / 255.0], dtype=np.float32)
        rgb = bg_f.reshape(1, 1, 3) * (1 - alpha[..., None]) + rgb * alpha[..., None]
        alpha = np.ones_like(alpha)

    img = _rgba_float_to_image(rgb, alpha)
    final = resize_rgba_premultiplied(img, (W, H))
    nbytes = save_png(final, args.out)
    return {"ok": True, "cmd": "glyph_art", "mode": "sticker", "out": args.out,
            "format": "png", "width": W, "height": H, "bytes": nbytes,
            "font": main_path, "seed": args.seed, "glyphs": sum(1 for c, _ in parsed if not c.isspace()),
            "border": border, "inner_border": inner_border, "shadow": [shadow_dx, shadow_dy]}


# --------------------------------------------------------------------------- #
# 模式 3：halftone-word — 变径半调点阵主标
# --------------------------------------------------------------------------- #
def cmd_halftone_word(args, out_kind: str) -> dict:
    main_path = resolve_font(args.font)
    if not args.text.strip():
        raise CliError("EMPTY_TEXT", "text 不能为空")
    size = float(args.size)
    pitch = float(args.dot_pitch)
    if pitch <= 0:
        raise CliError("BAD_ARGS", "dot-pitch 必须大于 0")
    fg = parse_color(args.fg, allow_none=False)
    halo_col = parse_color(args.halo_color, allow_none=True)
    bg = parse_color(args.bg)
    tracking = float(args.tracking)
    halo_px = float(args.halo_px) if args.halo_px is not None else size * 0.16
    halo_strength = max(0.0, min(1.0, float(args.halo_strength)))
    max_dot_ratio = max(0.2, min(0.95, float(args.max_dot_ratio)))
    angle = float(args.angle)

    ss = 2
    font_ss = pil_font(main_path, size * ss, args.text)
    left, top, right, bottom = _ink_bounds(font_ss, args.text, tracking * ss)
    pad = halo_px * 1.25 + pitch * 0.9 + 8.0
    W = max(8, math.ceil((right - left) / ss + 2 * pad))
    H = max(8, math.ceil((bottom - top) / ss + 2 * pad))
    Ws, Hs = W * ss, H * ss
    mask_img = Image.new("L", (Ws, Hs), 0)
    md = ImageDraw.Draw(mask_img)
    x = pad * ss - left
    y = pad * ss - top
    for i, ch in enumerate(args.text):
        if not ch.isspace():
            md.text((x, y), ch, font=font_ss, fill=255, anchor="ls")
        x += font_ss.getlength(ch) + (tracking * ss if i < len(args.text) - 1 else 0.0)
    mask = np.asarray(mask_img, dtype=np.uint8)
    binary = mask >= 110
    if not binary.any():
        raise CliError("EMPTY_TEXT", "字形掩码为空")
    dist_out = edt_distance(binary) / ss          # 到字形边界的距离（final px）
    dist_in = edt_distance(~binary) / ss

    edge_soft = max(1.5, size * 0.045)
    inside_density = 0.50 + 0.50 * np.clip(dist_in / (size * 0.11), 0.0, 1.0)
    inside_density = np.where(binary, inside_density, 0.0)
    if halo_px > 0 and halo_strength > 0 and halo_col is not None:
        outside_density = halo_strength * np.exp(-(dist_out / max(halo_px, 1e-3)) ** 2)
        outside_density = np.where(binary, 0.0, outside_density)
    else:
        outside_density = np.zeros_like(inside_density)
    density = np.maximum(inside_density, outside_density)

    # 旋转点阵采样
    theta = math.radians(angle)
    ca, sa = math.cos(theta), math.sin(theta)
    max_r = pitch * max_dot_ratio
    # 让点阵中心对齐画布中心，使排列更均衡
    ox = (W / 2.0) % pitch
    oy = (H / 2.0) % pitch
    # 计算点阵索引范围
    corners = [(0, 0), (W, 0), (W, H), (0, H)]
    us = [((px - ox) * ca + (py - oy) * sa) / pitch for px, py in corners]
    vs = [(-(px - ox) * sa + (py - oy) * ca) / pitch for px, py in corners]
    i0, i1 = int(math.floor(min(us))) - 1, int(math.ceil(max(us))) + 1
    j0, j1 = int(math.floor(min(vs))) - 1, int(math.ceil(max(vs))) + 1
    dots = []
    fg_short = fg[:3]
    halo_short = halo_col[:3] if halo_col is not None else fg[:3]
    for i in range(i0, i1 + 1):
        for j in range(j0, j1 + 1):
            cx = ox + (i * ca - j * sa) * pitch
            cy = oy + (i * sa + j * ca) * pitch
            if cx < -pitch or cy < -pitch or cx > W + pitch or cy > H + pitch:
                continue
            ix = min(Ws - 1, max(0, int(round(cx * ss))))
            iy = min(Hs - 1, max(0, int(round(cy * ss))))
            is_inside = bool(binary[iy, ix])
            # 双线性略过，最近点足够平滑（点间距远大于像素）
            dval = float(density[iy, ix])
            r = max_r * math.sqrt(max(0.0, min(1.0, dval)))
            if r < 0.34:
                continue
            dots.append((cx, cy, r, fg_short if is_inside else halo_short))
    if not dots:
        raise CliError("EMPTY_OUTPUT", "没有生成任何半调点，请检查参数（dot-pitch / halo-px）")

    if out_kind == "svg":
        groups: dict[tuple, list[tuple[float, float, float]]] = {}
        for cx, cy, r, col in dots:
            groups.setdefault(col, []).append((cx, cy, r))
        parts = []
        for col, items in groups.items():
            css = color_css("#%02x%02x%02x" % col)
            parts.append(f'<g fill="{css}">' + "".join(
                f'<circle cx="{fmt(cx)}" cy="{fmt(cy)}" r="{fmt(r)}"/>' for cx, cy, r in items
            ) + "</g>")
        bg_rect = ""
        if bg is not None:
            bg_rect = f'<rect width="{W}" height="{H}" fill="{color_css("#%02x%02x%02x" % bg[:3])}"/>'
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="glyph-art" data-mode="halftone-word" '
            f'data-seed="{args.seed}" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'{bg_rect}{"".join(parts)}</svg>\n'
        )
        nbytes = write_text(args.out, svg)
        return {"ok": True, "cmd": "glyph_art", "mode": "halftone-word", "out": args.out,
                "format": "svg", "width": W, "height": H, "bytes": nbytes,
                "font": main_path, "seed": args.seed, "dots": len(dots),
                "dot_pitch": pitch, "angle": angle}

    canvas = Image.new("RGB", (Ws, Hs), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    for cx, cy, r, col in dots:
        if col == halo_short and halo_col is not None and halo_col != fg:
            continue
        draw.ellipse(((cx - r) * ss, (cy - r) * ss, (cx + r) * ss, (cy + r) * ss),
                     fill=tuple(col))
    for cx, cy, r, col in dots:
        if col == halo_short and halo_col is not None and halo_col != fg:
            draw.ellipse(((cx - r) * ss, (cy - r) * ss, (cx + r) * ss, (cy + r) * ss),
                         fill=tuple(col))
    # 用白色背景转 RGBA 再按 bg 决定透明度
    arr = np.asarray(canvas, dtype=np.float32) / 255.0
    # 计算覆盖率：每个点单独画在各自 alpha 层更准确，这里以与白底的差异估算 alpha 容易在浅色上误差；
    # 直接重建 alpha 通道：将点先画成白色遮罩不方便，因此使用逐层 alpha 渲染（见下）。
    # 重新渲染：在白色底上得到合成色，再反推 alpha 不可靠，改为直接以点覆盖率合成。
    halo_dots = [d for d in dots if d[3] == halo_short and halo_col is not None and halo_col != fg]
    fg_dots = [d for d in dots if not (d[3] == halo_short and halo_col is not None and halo_col != fg)]
    # 像素级精确 alpha：通过 2x 画点，按颜色分组计算覆盖
    canvas = None
    rgb = np.ones((Hs, Ws, 3), dtype=np.float32)
    alpha = np.zeros((Hs, Ws), dtype=np.float32)
    if bg is not None:
        bg_f = np.array([bg[0] / 255.0, bg[1] / 255.0, bg[2] / 255.0], dtype=np.float32)
        rgb[:] = bg_f.reshape(1, 1, 3)
        alpha[:] = 1.0
    # 用累积覆盖保证相邻点不产生错误合成：按分组画遮罩，再 over
    for group_dots, col in ((halo_dots, halo_short), (fg_dots, fg_short)):
        if not group_dots:
            continue
        gm = Image.new("L", (Ws, Hs), 0)
        gd = ImageDraw.Draw(gm)
        for cx, cy, r, _c in group_dots:
            gd.ellipse(((cx - r) * ss, (cy - r) * ss, (cx + r) * ss, (cy + r) * ss), fill=255)
        m = np.asarray(gm, dtype=np.float32) / 255.0
        cf = np.array([col[0] / 255.0, col[1] / 255.0, col[2] / 255.0], dtype=np.float32)
        if bg is not None:
            rgb = cf.reshape(1, 1, 3) * m[..., None] + rgb * (1 - m[..., None])
        else:
            rgb, alpha = _over(rgb, alpha, cf, m)
    img = _rgba_float_to_image(rgb, alpha) if bg is None else Image.fromarray(
        (np.clip(rgb, 0, 1) * 255).astype(np.uint8), "RGB").convert("RGBA")
    final = resize_rgba_premultiplied(img, (W, H))
    nbytes = save_png(final, args.out)
    return {"ok": True, "cmd": "glyph_art", "mode": "halftone-word", "out": args.out,
            "format": "png", "width": W, "height": H, "bytes": nbytes,
            "font": main_path, "seed": args.seed, "dots": len(dots),
            "dot_pitch": pitch, "angle": angle}


# --------------------------------------------------------------------------- #
# 模式 4：arch-extrude — 弧形/波浪基线上的 3D 挤出漫画字
# --------------------------------------------------------------------------- #
def _arch_layout(args, fd: FontData):
    size = float(args.size)
    s = size / fd.upm
    text = args.text
    if not text.strip():
        raise CliError("EMPTY_TEXT", "text 不能为空")
    items = []
    cursor = 0.0
    for i, ch in enumerate(text):
        if ch.isspace():
            cursor += fd.advance(" ") * s
            continue
        info = fd.glyph(ch)
        items.append({"char": ch, "index": i, "s0": cursor,
                      "s1": cursor + info["advance"] * s, "info": info})
        cursor += info["advance"] * s
    total = cursor
    if not items or total <= 0:
        raise CliError("EMPTY_TEXT", "没有可渲染的字形")
    for it in items:
        sc = (it["s0"] + it["s1"]) / 2.0 - total / 2.0
        it["s_center"] = sc
        if args.curve == "arc" and abs(args.arc_deg) > 0.05:
            kappa = math.radians(args.arc_deg) / total
            R = 1.0 / kappa
            phi = sc * kappa
            it["x"] = R * math.sin(phi)
            it["y"] = R * (1.0 - math.cos(phi))
            it["angle"] = math.degrees(phi)
        elif args.curve == "wave":
            amp = float(args.wave_amp)
            wl = max(8.0, float(args.wave_len))
            it["x"] = sc
            it["y"] = amp * math.sin(2.0 * math.pi * sc / wl)
            slope = amp * 2.0 * math.pi / wl * math.cos(2.0 * math.pi * sc / wl)
            it["angle"] = math.degrees(math.atan(slope))
        else:
            it["x"] = sc
            it["y"] = 0.0
            it["angle"] = 0.0
    return items, total


def cmd_arch_extrude(args, out_kind: str) -> dict:
    main_path = resolve_font(args.font)
    fd = FontData(main_path)
    size = float(args.size)
    outline = max(0.0, float(args.outline))
    ex, ey = float(args.extrude_x), float(args.extrude_y)
    dist = math.hypot(ex, ey)
    if args.extrude_steps > 0:
        steps = int(args.extrude_steps)
    else:
        steps = 0 if dist < 0.6 else max(6, min(48, int(math.ceil(dist / 1.4))))
    outline_col = parse_color(args.outline_color, allow_none=False)
    ext_col = parse_color(args.extrude_color, allow_none=False)
    fill_col = parse_color(args.fill, allow_none=False)
    grad_cols = [parse_color(c, allow_none=False) for c in args.gradient.split(",") if c.strip()] if args.gradient else []
    bg = parse_color(args.bg)

    items, total = _arch_layout(args, fd)
    # 计算整体包围盒（含描边、挤出、旋转）
    minx = miny = 1e18
    maxx = maxy = -1e18
    for it in items:
        info = it["info"]
        xmin, ymin, xmax, ymax = info["bounds"]
        s = size / fd.upm
        gcx = (xmin + xmax) / 2.0
        gcy = (ymin + ymax) / 2.0
        hw = (xmax - xmin) / 2.0 * s + outline
        hh = (ymax - ymin) / 2.0 * s + outline
        for cxp, cyp in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)):
            rx, ry = _rotate_pt(cxp, cyp, it["angle"])
            px, py = it["x"] + rx, it["y"] + ry
            for ox, oy in ((0, 0), (ex, ey)):
                minx, maxx = min(minx, px + ox), max(maxx, px + ox)
                miny, maxy = min(miny, py + oy), max(maxy, py + oy)
    margin = 18.0
    shift_x = margin - minx
    shift_y = margin - miny
    for it in items:
        it["x"] += shift_x
        it["y"] += shift_y
    W = int(math.ceil(maxx - minx + 2 * margin))
    H = int(math.ceil(maxy - miny + 2 * margin))
    W, H = max(W, 2), max(H, 2)

    if out_kind == "svg":
        fill_css = color_css("#%02x%02x%02x" % fill_col[:3])
        out_css = color_css("#%02x%02x%02x" % outline_col[:3])
        ext_css = color_css("#%02x%02x%02x" % ext_col[:3])
        defs = []
        if grad_cols:
            stops = []
            for k, c in enumerate(grad_cols):
                offset = 0.0 if len(grad_cols) == 1 else k / (len(grad_cols) - 1)
                stops.append(f'<stop offset="{fmt(offset * 100)}%" stop-color="{color_css("#%02x%02x%02x" % c[:3])}"/>')
            defs.append(f'<linearGradient id="faceGrad" x1="0%" y1="0%" x2="100%" y2="100%">{"".join(stops)}</linearGradient>')
            face_fill = "url(#faceGrad)"
        else:
            face_fill = fill_css

        glyph_paths = []
        for it in items:
            info = it["info"]
            xmin, ymin, xmax, ymax = info["bounds"]
            gcx = (xmin + xmax) / 2.0
            gcy = (ymin + ymax) / 2.0
            s = size / fd.upm

            def tf(x, y, s=s, gcx=gcx, gcy=gcy):
                return ((x - gcx) * s, -(y - gcy) * s)

            d = "".join(contour_to_d(c, tf) for c in it["info"]["contours"])
            glyph_paths.append((it, d))
        parts = []
        # 挤出层（从最远到最近）
        if steps > 0 and dist >= 0.1:
            for k in range(steps, 0, -1):
                ox = it_dx = ex * k / steps
                oy = ey * k / steps
                chunk = []
                for it, d in glyph_paths:
                    chunk.append(
                        f'<path transform="translate({fmt(it["x"] + ox)} {fmt(it["y"] + oy)}) '
                        f'rotate({fmt(it["angle"])})" d="{d}" fill="{ext_css}" stroke="{ext_css}" '
                        f'stroke-width="{fmt(outline * 2)}" stroke-linejoin="round"/>'
                    )
                parts.append(f'<g data-layer="extrude" data-step="{k}">{"".join(chunk)}</g>')
        face = []
        for it, d in glyph_paths:
            face.append(
                f'<path data-char="{xml_escape(it["char"])}" data-index="{it["index"]}" '
                f'transform="translate({fmt(it["x"])} {fmt(it["y"])}) rotate({fmt(it["angle"])})" '
                f'd="{d}" fill="{face_fill}" stroke="{out_css}" stroke-width="{fmt(outline * 2)}" '
                f'stroke-linejoin="round" paint-order="stroke"/>'
            )
        parts.append(f'<g data-layer="face">{"".join(face)}</g>')
        bg_rect = ""
        if bg is not None:
            bg_rect = f'<rect width="{W}" height="{H}" fill="{color_css("#%02x%02x%02x" % bg[:3])}"/>'
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="glyph-art" data-mode="arch-extrude" '
            f'data-seed="{args.seed}" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'<defs>{"".join(defs)}</defs>{bg_rect}{"".join(parts)}</svg>\n'
        )
        nbytes = write_text(args.out, svg)
        return {"ok": True, "cmd": "glyph_art", "mode": "arch-extrude", "out": args.out,
                "format": "svg", "width": W, "height": H, "bytes": nbytes,
                "font": main_path, "seed": args.seed, "glyphs": len(items),
                "curve": args.curve, "arc_deg": args.arc_deg, "extrude_steps": steps,
                "gradient": bool(grad_cols)}

    # ---- PNG：2x 掩码分层 ----
    ss = 2
    Ws, Hs = W * ss, H * ss
    ol_ss = outline * ss
    font_ss = pil_font(main_path, size * ss, args.text)
    outline_mask = np.zeros((Hs, Ws), dtype=np.float32)
    fill_mask = np.zeros((Hs, Ws), dtype=np.float32)
    for it in items:
        sw = int(round(2.0 * ol_ss))
        bbox_stroke = font_ss.getbbox(it["char"], anchor="ls", stroke_width=sw)
        l, t, r, b = bbox_stroke
        pad_t = 6
        tw = int(math.ceil((r - l) + 2 * pad_t))
        th = int(math.ceil((b - t) + 2 * pad_t))
        tw, th = max(tw, 2), max(th, 2)
        tcx, tcy = tw / 2.0, th / 2.0
        draw_x = tcx - (l + r) / 2.0
        draw_y = tcy - (t + b) / 2.0
        ol_tile = Image.new("L", (tw, th), 0)
        ImageDraw.Draw(ol_tile).text(
            (draw_x, draw_y), it["char"], font=font_ss, fill=255, anchor="ls",
            stroke_width=sw, stroke_fill=255)
        fl_tile = Image.new("L", (tw, th), 0)
        ImageDraw.Draw(fl_tile).text(
            (draw_x, draw_y), it["char"], font=font_ss, fill=255, anchor="ls")
        rot_ol = ol_tile.rotate(-it["angle"], resample=Image.Resampling.BICUBIC, expand=True)
        rot_fl = fl_tile.rotate(-it["angle"], resample=Image.Resampling.BICUBIC, expand=True)
        gx_ss = it["x"] * ss
        gy_ss = it["y"] * ss
        _max_paste(outline_mask, np.asarray(rot_ol, dtype=np.float32) / 255.0,
                   int(round(gx_ss - rot_ol.width / 2.0)), int(round(gy_ss - rot_ol.height / 2.0)))
        _max_paste(fill_mask, np.asarray(rot_fl, dtype=np.float32) / 255.0,
                   int(round(gx_ss - rot_fl.width / 2.0)), int(round(gy_ss - rot_fl.height / 2.0)))

    # 挤出轮廓并集
    ext_mask = np.zeros((Hs, Ws), dtype=np.float32)
    if steps > 0 and dist >= 0.1:
        for k in range(1, steps + 1):
            ox = int(round(ex * k / steps * ss))
            oy = int(round(ey * k / steps * ss))
            ext_mask = np.maximum(ext_mask, shift2d(outline_mask, ox, oy))

    def cf(c):
        return np.array([c[0] / 255.0, c[1] / 255.0, c[2] / 255.0], dtype=np.float32)

    prem_rgb = np.zeros((Hs, Ws, 3), dtype=np.float32)
    alpha = np.zeros((Hs, Ws), dtype=np.float32)

    def over_solid(prem, a, color, mask):
        m = mask.astype(np.float32)
        prem = prem * (1.0 - m[..., None]) + color.reshape(1, 1, 3) * m[..., None]
        a = m + a * (1.0 - m)
        return prem, a

    prem_rgb, alpha = over_solid(prem_rgb, alpha, cf(ext_col), ext_mask)
    prem_rgb, alpha = over_solid(prem_rgb, alpha, cf(outline_col), outline_mask)
    if grad_cols:
        cols = [cf(c) for c in grad_cols]
        xs = np.linspace(0.0, 1.0, Ws, dtype=np.float32).reshape(1, Ws)
        ys = np.linspace(0.0, 1.0, Hs, dtype=np.float32).reshape(Hs, 1)
        t = np.clip((xs + ys) / 2.0, 0.0, 1.0)
        seg = max(1, len(cols) - 1)
        grad = np.zeros((Hs, Ws, 3), dtype=np.float32)
        for ci in range(seg):
            c0, c1 = cols[ci], cols[ci + 1]
            lo, hi = ci / seg, (ci + 1) / seg
            tt = np.clip((t - lo) / (hi - lo), 0.0, 1.0)[..., None]
            part = c0.reshape(1, 1, 3) * (1 - tt) + c1.reshape(1, 1, 3) * tt
            mask_sel = ((t >= lo) & (t <= hi)).astype(np.float32)[..., None]
            grad = np.where(mask_sel > 0, part, grad)
        m = fill_mask
        prem_rgb = prem_rgb * (1.0 - m[..., None]) + grad * m[..., None]
        alpha = m + alpha * (1.0 - m)
    else:
        prem_rgb, alpha = over_solid(prem_rgb, alpha, cf(fill_col), fill_mask)

    if bg is not None:
        bgf = cf(bg)
        prem_rgb = bgf.reshape(1, 1, 3) * (1 - alpha[..., None]) + prem_rgb
        alpha = np.ones_like(alpha)
    raw = np.concatenate([np.clip(prem_rgb, 0, 1) * 255.0, np.clip(alpha, 0, 1)[..., None] * 255.0], axis=-1)
    # 预乘通道直接下采样再还原
    chans = []
    for i in range(4):
        ch = Image.fromarray(raw[..., i].astype(np.uint8), "L")
        chans.append(np.asarray(ch.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32))
    out = np.stack(chans, axis=-1)
    a2 = out[..., 3:4] / 255.0
    rgb = np.where(a2 > 1e-4, out[..., :3] / np.maximum(a2, 1e-4), 0.0)
    final = Image.fromarray(
        np.concatenate([np.clip(rgb, 0, 255), np.clip(out[..., 3:4], 0, 255)], axis=-1).astype(np.uint8),
        "RGBA")
    nbytes = save_png(final, args.out)
    return {"ok": True, "cmd": "glyph_art", "mode": "arch-extrude", "out": args.out,
            "format": "png", "width": W, "height": H, "bytes": nbytes,
            "font": main_path, "seed": args.seed, "glyphs": len(items),
            "curve": args.curve, "arc_deg": args.arc_deg, "extrude_steps": steps,
            "gradient": bool(grad_cols)}


def _max_paste(dst: np.ndarray, tile: np.ndarray, x: int, y: int) -> None:
    h, w = dst.shape[:2]
    th, tw = tile.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(w, x + tw), min(h, y + th)
    if x1 <= x0 or y1 <= y0:
        return
    sx0, sy0 = x0 - x, y0 - y
    sub = tile[sy0:sy0 + (y1 - y0), sx0:sx0 + (x1 - x0)]
    dst[y0:y1, x0:x1] = np.maximum(dst[y0:y1, x0:x1], sub)


# --------------------------------------------------------------------------- #
# 模式 5：stroke-split — 逐轮廓拆解 / 散落 / 换色 / 故障切片
# --------------------------------------------------------------------------- #
def _flatten_contour(contour: dict, cx: float, cy: float, deg: float,
                     dx: float, dy: float, samples: int = 10) -> list[tuple[float, float]]:
    """返回施加（绕中心旋转 + 平移）后的轮廓折线点。"""
    def tr(p):
        rx, ry = _rotate_pt(p[0] - cx, p[1] - cy, deg)
        return (cx + rx + dx, cy + ry + dy)

    pts = [tr(contour["start"])]
    cur = contour["start"]
    for seg in contour["segs"]:
        if seg[0] == "L":
            cur = seg[1]
            pts.append(tr(cur))
        else:
            p0 = cur
            p1, p2, p3 = seg[1], seg[2], seg[3]
            for k in range(1, samples + 1):
                t = k / float(samples)
                mt = 1.0 - t
                x = mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0]
                y = mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]
                pts.append(tr((x, y)))
            cur = p3
    return pts


def _contour_centroid(contour: dict) -> tuple[float, float]:
    pts = [contour["start"]]
    for seg in contour["segs"]:
        pts.append(seg[-1])
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def cmd_stroke_split(args, out_kind: str) -> dict:
    main_path = resolve_font(args.font)
    fd = FontData(main_path)
    size = float(args.size)
    if args.text == "":
        raise CliError("EMPTY_TEXT", "text 不能为空")
    s = size / fd.upm
    fill = parse_color(args.fill, allow_none=False)
    accent_col = parse_color(args.accent_color, allow_none=False)
    bg = parse_color(args.bg)
    accent_chars = "".join(ch for ch in args.accent_chars if ch not in " ,，")
    accent_indices: set[int] = set()
    if args.accent_indices.strip():
        for tok in args.accent_indices.replace("，", ",").split(","):
            tok = tok.strip()
            if not tok:
                continue
            try:
                accent_indices.add(int(tok))
            except ValueError as exc:
                raise CliError("BAD_ARGS", f"accent-indices 需为逗号分隔整数: {tok!r}") from exc
    scatter_rot = float(args.scatter_rot)
    scatter_px = float(args.scatter_px)
    glitch_slices = max(0, int(args.glitch_slices))
    glitch_shift = float(args.glitch_shift)

    rng = random.Random(args.seed)
    cursor = 0.0
    baseline_y = fd.asc * s
    char_boxes = []
    for ci, ch in enumerate(args.text):
        if ch.isspace():
            cursor += fd.advance(" ") * s
            continue
        info = fd.glyph(ch)
        x_off = cursor
        xmin, ymin, xmax, ymax = info["bounds"]

        def tf(x, y, x_off=x_off):
            return (x_off + x * s, baseline_y - y * s)

        base_contours = []
        for contour in info["contours"]:
            start = tf(*contour["start"])
            segs = []
            for seg in contour["segs"]:
                if seg[0] == "L":
                    segs.append(("L", tf(*seg[1])))
                else:
                    segs.append(("C", tf(*seg[1]), tf(*seg[2]), tf(*seg[3])))
            base_contours.append({"start": start, "segs": segs})
        # 字形包围盒中心（用于字形级抖动旋转）
        gx0, gy0 = tf(xmin, ymax)
        gx1, gy1 = tf(xmax, ymin)
        glyph_cx, glyph_cy = (gx0 + gx1) / 2.0, (gy0 + gy1) / 2.0
        char_rot = rng.uniform(-scatter_rot * 0.35, scatter_rot * 0.35) if scatter_rot else 0.0
        char_dx = rng.uniform(-scatter_px * 0.4, scatter_px * 0.4) if scatter_px else 0.0
        char_dy = rng.uniform(-scatter_px * 0.4, scatter_px * 0.4) if scatter_px else 0.0
        char_boxes.append({
            "char": ch, "char_index": ci, "advance_x": x_off, "advance": info["advance"] * s,
            "base_contours": base_contours, "center": (glyph_cx, glyph_cy),
            "char_rot": char_rot, "char_dx": char_dx, "char_dy": char_dy,
            "accent": ch in accent_chars,
        })
        cursor += info["advance"] * s
    if not char_boxes:
        raise CliError("EMPTY_TEXT", "没有可渲染的字形")

    global_contours = []
    gidx = 0
    for box in char_boxes:
        ccx, ccy = box["center"]
        local_list = []
        for j, c in enumerate(box["base_contours"]):
            # 先施加字形级抖动，再计算轮廓质心
            def gtr(p, ccx=ccx, ccy=ccy, cr=box["char_rot"], cdx=box["char_dx"], cdy=box["char_dy"]):
                rx, ry = _rotate_pt(p[0] - ccx, p[1] - ccy, cr)
                return (ccx + rx + cdx, ccy + ry + cdy)

            start = gtr(c["start"])
            segs = []
            for seg in c["segs"]:
                if seg[0] == "L":
                    segs.append(("L", gtr(seg[1])))
                else:
                    segs.append(("C", gtr(seg[1]), gtr(seg[2]), gtr(seg[3])))
            c2 = {"start": start, "segs": segs}
            pcx, pcy = _contour_centroid(c2)
            crot = rng.uniform(-scatter_rot, scatter_rot) if scatter_rot else 0.0
            cdx = rng.uniform(-scatter_px, scatter_px) if scatter_px else 0.0
            cdy = rng.uniform(-scatter_px, scatter_px) if scatter_px else 0.0
            accented = box["accent"] or (gidx in accent_indices)
            item = {
                "contour": c2, "local": j, "global": gidx, "pivot": (pcx, pcy),
                "rot": crot, "dx": cdx, "dy": cdy, "accent": accented,
                "char": box["char"], "char_index": box["char_index"],
                "flat": _flatten_contour(c2, pcx, pcy, crot, cdx, cdy),
            }
            local_list.append(item)
            global_contours.append(item)
            gidx += 1
        box["contours"] = local_list

    # 全局包围盒
    minx = miny = 1e18
    maxx = maxy = -1e18
    for it in global_contours:
        for px, py in it["flat"]:
            minx, maxx = min(minx, px), max(maxx, px)
            miny, maxy = min(miny, py), max(maxy, py)
    glitch_pad = (glitch_shift + 4.0) if glitch_slices > 0 else 0.0
    margin = 18.0
    shift_x = margin + glitch_pad - minx
    shift_y = margin - miny
    W = int(math.ceil(maxx - minx + 2 * margin + 2 * glitch_pad))
    H = int(math.ceil(maxy - miny + 2 * margin))
    W, H = max(W, 2), max(H, 2)
    for it in global_contours:
        it["flat_shifted"] = [(x + shift_x, y + shift_y) for x, y in it["flat"]]

    def shifted_contour(c: dict) -> dict:
        def st(p):
            return (p[0] + shift_x, p[1] + shift_y)
        segs = []
        for seg in c["segs"]:
            if seg[0] == "L":
                segs.append(("L", st(seg[1])))
            else:
                segs.append(("C", st(seg[1]), st(seg[2]), st(seg[3])))
        return {"start": st(c["start"]), "segs": segs}

    fill_css = color_css("#%02x%02x%02x" % fill[:3])
    acc_css = color_css("#%02x%02x%02x" % accent_col[:3])
    accent_count = sum(1 for it in global_contours if it["accent"])

    if out_kind == "svg":
        # 构造轮廓路径（按字符分组，data-char / data-contour 可编辑）
        groups = []
        for box in char_boxes:
            if not box["contours"]:
                continue
            paths = []
            for it in box["contours"]:
                c_shifted = shifted_contour(it["contour"])
                # 应用轮廓级旋转 + 位移（以平移后的轴心为基准）
                pcx, pcy = it["pivot"][0] + shift_x, it["pivot"][1] + shift_y

                def ctf(x, y, pcx=pcx, pcy=pcy, rot=it["rot"], dx=it["dx"], dy=it["dy"]):
                    rx, ry = _rotate_pt(x - pcx, y - pcy, rot)
                    return (pcx + rx + dx, pcy + ry + dy)

                d = contour_to_d(c_shifted, ctf)
                color = acc_css if it["accent"] else fill_css
                paths.append(
                    f'<path data-contour="{it["global"]}" data-contour-local="{it["local"]}" '
                    f'data-char="{xml_escape(box["char"])}" data-char-index="{box["char_index"]}" '
                    f'fill="{color}" d="{d}"/>'
                )
            groups.append(
                f'<g data-char="{xml_escape(box["char"])}" data-char-index="{box["char_index"]}">'
                + "".join(paths) + "</g>"
            )
        glyph_layer = "".join(groups)
        glitch_offsets = []
        if glitch_slices > 0:
            grng = random.Random(args.seed + 991)
            for i in range(glitch_slices):
                if grng.random() < 0.62:
                    off = grng.uniform(0.35, 1.0) * glitch_shift * grng.choice((-1, 1))
                    glitch_offsets.append(off)
                else:
                    glitch_offsets.append(0.0)
            if all(abs(o) < 1e-6 for o in glitch_offsets):
                glitch_offsets[len(glitch_offsets) // 2] = glitch_shift
            slice_h = H / float(glitch_slices)
            defs = [f'<g id="split-layer">{glyph_layer}</g>']
            body_parts = []
            for i, off in enumerate(glitch_offsets):
                y0 = i * slice_h
                y1 = (i + 1) * slice_h + (0.6 if i < glitch_slices - 1 else 0.0)
                defs.append(
                    f'<clipPath id="splitClip{i}"><rect x="0" y="{fmt(y0)}" width="{W}" height="{fmt(y1 - y0)}"/></clipPath>'
                )
                body_parts.append(
                    f'<g clip-path="url(#splitClip{i})"><use href="#split-layer" transform="translate({fmt(off)} 0)"/></g>'
                )
            inner_svg = f'<defs>{"".join(defs)}</defs>{"".join(body_parts)}'
        else:
            inner_svg = glyph_layer
        bg_rect = ""
        if bg is not None:
            bg_rect = f'<rect width="{W}" height="{H}" fill="{color_css("#%02x%02x%02x" % bg[:3])}"/>'
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="glyph-art" data-mode="stroke-split" '
            f'data-seed="{args.seed}" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'{bg_rect}{inner_svg}</svg>\n'
        )
        nbytes = write_text(args.out, svg)
        return {"ok": True, "cmd": "glyph_art", "mode": "stroke-split", "out": args.out,
                "format": "svg", "width": W, "height": H, "bytes": nbytes,
                "font": main_path, "seed": args.seed, "contours": len(global_contours),
                "accent_contours": accent_count, "glitch_slices": glitch_slices,
                "glyphs": len(char_boxes)}

    # ---- PNG：轮廓多边形奇偶填充 ----
    ss = 3
    Ws, Hs = W * ss, H * ss
    layer_rgb = np.zeros((Hs, Ws, 3), dtype=np.float32)
    layer_a = np.zeros((Hs, Ws), dtype=np.float32)
    fill_f = np.array([fill[0] / 255.0, fill[1] / 255.0, fill[2] / 255.0], dtype=np.float32)
    acc_f = np.array([accent_col[0] / 255.0, accent_col[1] / 255.0, accent_col[2] / 255.0], dtype=np.float32)

    for box in char_boxes:
        if not box["contours"]:
            continue
        parity = np.zeros((Hs, Ws), dtype=bool)
        acc_parity = np.zeros((Hs, Ws), dtype=bool)
        for it in box["contours"]:
            pts = [((x + shift_x) * ss, (y + shift_y) * ss) for x, y in it["flat"]]
            if len(pts) < 3:
                continue
            # 轮廓级变换后的实际坐标已在 it["flat"] 中（未含 shift）；加上 shift 后还需轮廓旋转? 已在 flat 中完成。
            # 注意 flat 已经含轮廓级旋转/位移；平移即可（见上方 flat 构建）。
            mask_img = Image.new("L", (Ws, Hs), 0)
            ImageDraw.Draw(mask_img).polygon(pts, fill=255)
            m = np.asarray(mask_img, dtype=np.uint8) > 127
            parity ^= m
            if it["accent"]:
                acc_parity ^= m
        if not parity.any():
            continue
        # 对字形掩码着色：accent 优先
        masked_acc = parity & acc_parity
        masked_fill = parity & (~acc_parity)
        # 覆盖写入
        layer_rgb[masked_fill] = fill_f
        layer_a[masked_fill] = 1.0
        layer_rgb[masked_acc] = acc_f
        layer_a[masked_acc] = 1.0

    # 先下采样到 1x（预乘）
    prem = layer_rgb * layer_a[..., None]
    raw = np.concatenate([prem * 255.0, layer_a[..., None] * 255.0], axis=-1)
    chans = []
    for i in range(4):
        ch = Image.fromarray(np.clip(raw[..., i], 0, 255).astype(np.uint8), "L")
        chans.append(np.asarray(ch.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32))
    out = np.stack(chans, axis=-1)
    a2 = out[..., 3:4] / 255.0
    rgb = np.where(a2 > 1e-4, out[..., :3] / np.maximum(a2, 1e-4), 0.0)
    content = np.concatenate([np.clip(rgb, 0, 255), np.clip(out[..., 3:4], 0, 255)], axis=-1)

    if glitch_slices > 0:
        grng = random.Random(args.seed + 991)
        slice_h = max(1.0, H / float(glitch_slices))
        offsets = []
        for i in range(glitch_slices):
            if grng.random() < 0.62:
                offsets.append(int(round(grng.uniform(0.35, 1.0) * glitch_shift * grng.choice((-1, 1)))))
            else:
                offsets.append(0)
        if all(o == 0 for o in offsets):
            offsets[len(offsets) // 2] = int(round(glitch_shift))
        glitched = np.zeros_like(content)
        for i, off in enumerate(offsets):
            y0 = int(round(i * slice_h))
            y1 = int(round((i + 1) * slice_h))
            if y1 <= y0:
                continue
            band = content[y0:y1]
            if off == 0:
                glitched[y0:y1] = band
            elif off > 0:
                glitched[y0:y1, off:] = band[:, :-off]
            else:
                glitched[y0:y1, :off] = band[:, -off:]
        content = glitched

    if bg is not None:
        bgf = np.array([bg[0] / 255.0, bg[1] / 255.0, bg[2] / 255.0], dtype=np.float32)
        a = content[..., 3:4] / 255.0
        rgb_out = content[..., :3] * a + (bgf.reshape(1, 1, 3) * 255.0) * (1 - a)
        final = Image.fromarray(
            np.concatenate([np.clip(rgb_out, 0, 255), np.full_like(content[..., 3:4], 255)], axis=-1).astype(np.uint8),
            "RGBA")
    else:
        final = Image.fromarray(content.astype(np.uint8), "RGBA")
    nbytes = save_png(final, args.out)
    return {"ok": True, "cmd": "glyph_art", "mode": "stroke-split", "out": args.out,
            "format": "png", "width": W, "height": H, "bytes": nbytes,
            "font": main_path, "seed": args.seed, "contours": len(global_contours),
            "accent_contours": accent_count, "glitch_slices": glitch_slices,
            "glyphs": len(char_boxes)}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _add_common(p: argparse.ArgumentParser, size: float = 160):
    p.add_argument("--font", default="zcool-kuaile", help="字体 slug 或字体文件路径")
    p.add_argument("--text", required=True, help="文字内容")
    p.add_argument("--out", required=True, help="输出 .svg 或 .png 路径")
    p.add_argument("--size", type=float, default=size, help="字号（px）")
    p.add_argument("--seed", type=int, default=42, help="确定性随机种子")
    p.add_argument("--bg", default="transparent", help="背景色，默认 transparent")


def build_parser() -> JsonArgumentParser:
    p = JsonArgumentParser(prog="glyph_art.py", description="artboard 艺术字形引擎")
    sub = p.add_subparsers(dest="mode", required=True)

    r = sub.add_parser("ransom", help="勒索信/撕纸片单字拼贴")
    _add_common(r, 160)
    r.add_argument("--patch", choices=["torn", "rect"], default="torn")
    r.add_argument("--palette", default="#FFE66D,#FF6B6B,#4ECDC4,#FDF6EC,#B8B8FF")
    r.add_argument("--ink", default="", help="墨色，留空按底色自动选对比色")
    r.add_argument("--alt-font", default="", help="奇数位字符使用的替代字体（改变风格/字重）")
    r.add_argument("--weight-alternate", action="store_true", help="奇数位字符加粗")
    r.add_argument("--jitter-deg", type=float, default=12.0, help="最大旋转角度 ±deg")
    r.add_argument("--scale-min", type=float, default=0.88)
    r.add_argument("--scale-max", type=float, default=1.16)
    r.add_argument("--pad", type=float, default=22.0)
    r.add_argument("--shadow", action="store_true", default=True)
    r.add_argument("--no-shadow", dest="shadow", action="store_false")

    s = sub.add_parser("sticker", help="平滑外扩圆润贴纸字")
    _add_common(s, 160)
    s.add_argument("--fill", default="#17130F")
    s.add_argument("--highlight", default="#FF3B7F", help="*高亮* 文字颜色")
    s.add_argument("--border", type=float, default=18.0, help="外圈描边半径 px")
    s.add_argument("--border-color", default="#FFFFFF")
    s.add_argument("--inner-border", type=float, default=0.0, help="内圈描边半径 px（0 关闭）")
    s.add_argument("--inner-color", default="#FFE14D")
    s.add_argument("--shadow", nargs="?", const="8,10", default="8,10", help="硬投影偏移 dx,dy；传空串关闭")
    s.add_argument("--shadow-color", default="#17130F")
    s.add_argument("--tracking", type=float, default=0.0)

    h = sub.add_parser("halftone-word", help="变径半调点阵主标")
    _add_common(h, 180)
    h.add_argument("--dot-pitch", type=float, default=14.0, help="点阵间距 px")
    h.add_argument("--angle", type=float, default=45.0, help="点阵旋转角 deg")
    h.add_argument("--fg", default="#111111")
    h.add_argument("--halo-color", default="#FF3B7F")
    h.add_argument("--halo-px", type=float, default=None, help="光晕衰减半径 px")
    h.add_argument("--halo-strength", type=float, default=0.85)
    h.add_argument("--max-dot-ratio", type=float, default=0.68)
    h.add_argument("--tracking", type=float, default=0.0)

    a = sub.add_parser("arch-extrude", help="弧形/波浪 + 3D 挤出漫画字")
    _add_common(a, 160)
    a.add_argument("--curve", choices=["arc", "wave", "straight"], default="arc")
    a.add_argument("--arc-deg", type=float, default=35.0, help="弧线总角度 deg（负值反向拱）")
    a.add_argument("--wave-amp", type=float, default=24.0)
    a.add_argument("--wave-len", type=float, default=190.0)
    a.add_argument("--extrude-x", type=float, default=8.0)
    a.add_argument("--extrude-y", type=float, default=10.0)
    a.add_argument("--extrude-color", default="#2B2B2B")
    a.add_argument("--extrude-steps", type=int, default=0, help="挤出步数（0 自动）")
    a.add_argument("--outline", type=float, default=7.0, help="粗描边半径 px")
    a.add_argument("--outline-color", default="#111111")
    a.add_argument("--fill", default="#FFD23F")
    a.add_argument("--gradient", default="", help="逗号分隔渐变色，如 #FFD93D,#FF6B35")

    st = sub.add_parser("stroke-split", help="轮廓拆解 / 散落 / 换色 / 故障切片")
    _add_common(st, 150)
    st.add_argument("--fill", default="#161412")
    st.add_argument("--accent-color", default="#FF3B30")
    st.add_argument("--accent-chars", default="", help="这些字符的轮廓使用强调色")
    st.add_argument("--accent-indices", default="", help="逗号分隔 0 基轮廓全局索引")
    st.add_argument("--scatter-rot", type=float, default=5.0, help="轮廓最大旋转 ±deg")
    st.add_argument("--scatter-px", type=float, default=5.0, help="轮廓最大散落位移 px")
    st.add_argument("--glitch-slices", type=int, default=0)
    st.add_argument("--glitch-shift", type=float, default=26.0)

    return p


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    try:
        args = build_parser().parse_args()
        out_kind = check_output_format(args.out)
        if args.size <= 0:
            raise CliError("BAD_ARGS", "size 必须大于 0")
        if args.mode == "ransom":
            result = cmd_ransom(args)
        elif args.mode == "sticker":
            result = cmd_sticker(args, out_kind)
        elif args.mode == "halftone-word":
            result = cmd_halftone_word(args, out_kind)
        elif args.mode == "arch-extrude":
            result = cmd_arch_extrude(args, out_kind)
        elif args.mode == "stroke-split":
            result = cmd_stroke_split(args, out_kind)
        else:
            raise CliError("UNKNOWN_MODE", f"未知模式: {args.mode}")
        emit(result)
        return 0
    except CliError as exc:
        emit({"ok": False, "error": exc.code, "message": exc.message, **exc.extra})
        return 1
    except Exception as exc:  # fail-closed
        emit({"ok": False, "error": "INTERNAL_ERROR", "message": f"{type(exc).__name__}: {exc}"})
        return 1


if __name__ == "__main__":
    sys.exit(main())
