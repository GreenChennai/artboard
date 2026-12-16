"""artboard V2.2.3 Z 轴破框与模切贴纸合成器（单行 JSON stdout，失败退出码 1）。

把前景主体（透明 RGBA，或从纯白 / 纯色背景自动抠图：边界泛洪 + 边缘羽化 + 去色边）
做成两类空间纵深合成素材：

1. die-cut（模切贴纸 / 手撕纸边）：
   - 用精确欧氏距离变换（Felzenszwalb-Huttenlocher，numpy）生成光滑圆润的
     外扩白边 / 彩边贴纸轮廓（--edge smooth），或带分形撕边的手撕纸边
     （--edge deckled）；
   - 可选波普风纯色偏移剪影投影（--offset-shadow "#FF2E93,14,10"）与
     底部椭圆接触阴影（--contact-shadow 0.35）。
2. frame-popout（画框破框 Z 轴景深）：
   - polaroid / browser / card / circle 四种画框；
   - 主体下半身严格裁切在画框开窗内，顶部 --popout-top 比例（头、耳朵、相机…）
     干净地冲出画框上沿并投射真实软阴影；支持 --tilt 倾斜、--caption 文字；
   - 输出透明 RGBA PNG，可直接放进 HTML 海报。

  python scripts/popout_compose.py die-cut --in r4_singer.jpg --out sticker.png \\
      --edge smooth --border-width 28 --offset-shadow "#FF2E93,14,10"
  python scripts/popout_compose.py frame-popout --in r5_fashion_model.jpg \\
      --frame polaroid --tilt -4 --popout-top 0.28 --caption "SUMMER '26" --out frame.png

所有随机过程由 --seed 决定，输出逐字节可复现；错误时输出单行 JSON 且退出码 1。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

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
        return tuple(int(h[i:i + 2], 16) for i in range(0, 8, 2))
    except ValueError as exc:
        raise CliError("BAD_COLOR", f"无效颜色: {value!r}") from exc


def color01(value, allow_none: bool = False):
    c = parse_color(value, allow_none=allow_none)
    if c is None:
        return None
    return np.array([c[0] / 255.0, c[1] / 255.0, c[2] / 255.0], dtype=np.float32)


def color_hex(c) -> str:
    vals = [float(v) for v in c[:3]]
    if max(vals) <= 1.0 + 1e-6:
        vals = [v * 255.0 for v in vals]
    return "#%02X%02X%02X" % tuple(int(round(max(0.0, min(255.0, v)))) for v in vals)


def ensure_parent(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def out_png(path: str) -> None:
    if not path.lower().endswith(".png"):
        raise CliError("BAD_OUTPUT", f"输出文件需以 .png 结尾: {path}")


def save_png(img: Image.Image, path: str) -> int:
    ensure_parent(path)
    img.save(path, format="PNG")
    return os.path.getsize(path)


def shift2d(arr: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """整数平移，空出区域补 0；支持 (H,W) 与 (H,W,C)。"""
    dx = int(round(dx))
    dy = int(round(dy))
    squeeze = False
    if arr.ndim == 2:
        arr = arr[..., None]
        squeeze = True
    H, W, C = arr.shape
    out = np.zeros_like(arr)
    if abs(dx) < W and abs(dy) < H:
        sx0 = max(0, -dx)
        sx1 = min(W, W - dx)
        sy0 = max(0, -dy)
        sy1 = min(H, H - dy)
        out[sy0 + dy:sy1 + dy, sx0 + dx:sx1 + dx] = arr[sy0:sy1, sx0:sx1]
    return out[..., 0] if squeeze else out


def blur_mask(mask: np.ndarray, radius: float) -> np.ndarray:
    if radius <= 0.01:
        return mask.astype(np.float32)
    img = Image.fromarray(np.clip(mask * 255.0, 0, 255).astype(np.uint8), "L")
    img = img.filter(ImageFilter.GaussianBlur(radius=float(radius)))
    return np.asarray(img, dtype=np.float32) / 255.0


def rotate_rgba_premult(img: Image.Image, angle_deg: float, expand: bool = True) -> Image.Image:
    """预乘 alpha 后旋转；角度遵循 CSS 约定（正值顺时针）。"""
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    a = arr[..., 3:4] / 255.0
    prem = np.concatenate([arr[..., :3] * a, arr[..., 3:4]], axis=-1)
    pimg = Image.fromarray(np.clip(prem, 0, 255).astype(np.uint8), "RGBA")
    rot = pimg.rotate(-float(angle_deg), resample=Image.Resampling.BICUBIC, expand=expand)
    arr2 = np.asarray(rot, dtype=np.float32)
    a2 = arr2[..., 3:4] / 255.0
    rgb = np.where(a2 > 1e-4, arr2[..., :3] / np.maximum(a2, 1e-4), 0.0)
    res = np.concatenate([np.clip(rgb, 0, 255), np.clip(arr2[..., 3:4], 0, 255)], axis=-1)
    return Image.fromarray(res.astype(np.uint8), "RGBA")


def resize_rgba_premult(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """预乘 alpha 后 LANCZOS 缩放，避免透明边缘产生灰/白描边。"""
    if img.size == tuple(size):
        return img
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    a = arr[..., 3:4] / 255.0
    prem = np.concatenate([arr[..., :3] * a, arr[..., 3:4]], axis=-1)
    out = np.empty((size[1], size[0], 4), dtype=np.float32)
    for i in range(4):
        ch = Image.fromarray(np.clip(prem[..., i], 0, 255).astype(np.uint8), "L")
        out[..., i] = np.asarray(ch.resize(tuple(size), Image.Resampling.LANCZOS), dtype=np.float32)
    a2 = out[..., 3:4] / 255.0
    rgb = np.where(a2 > 1e-4, out[..., :3] / np.maximum(a2, 1e-4), 0.0)
    res = np.concatenate([np.clip(rgb, 0, 255), np.clip(out[..., 3:4], 0, 255)], axis=-1)
    return Image.fromarray(res.astype(np.uint8), "RGBA")


def _resolve_output_resize(args):
    """解析 --out-width / --scale；两者互斥，均未指定返回 (0, None)。"""
    out_w = int(getattr(args, "out_width", 0) or 0)
    scale_arg = getattr(args, "scale", None)
    if out_w < 0 or out_w > 12000:
        raise CliError("BAD_ARGS", "out-width 需在 1..12000 之间")
    if out_w > 0 and scale_arg is not None:
        raise CliError("BAD_ARGS", "--out-width 与 --scale 只能指定其一")
    if out_w > 0:
        return out_w, None
    if scale_arg is not None:
        s = float(scale_arg)
        if not math.isfinite(s) or s <= 0 or s > 8:
            raise CliError("BAD_ARGS", "scale 需在 (0, 8] 之间")
        return 0, s
    return 0, None


def _apply_output_resize(img: Image.Image, out_width: int, scale):
    """按 --out-width 或 --scale 缩放最终 RGBA；返回 (image, factor)。"""
    W, H = img.size
    if out_width > 0:
        new_w = int(out_width)
        new_h = max(1, int(round(H * new_w / float(W))))
    elif scale is not None:
        new_w = max(1, int(round(W * float(scale))))
        new_h = max(1, int(round(H * float(scale))))
    else:
        return img, 1.0
    if new_w > 12000 or new_h > 12000 or new_w * new_h > 80_000_000:
        raise CliError("IMAGE_TOO_LARGE", f"输出尺寸过大: {new_w}x{new_h}")
    if (new_w, new_h) == (W, H):
        return img, 1.0
    factor = new_w / float(W)
    return resize_rgba_premult(img, (new_w, new_h)), factor


def _scale_bbox(bbox, factor: float):
    x, y, w, h = bbox
    if abs(factor - 1.0) < 1e-12:
        return [int(x), int(y), int(w), int(h)]
    return [int(round(x * factor)), int(round(y * factor)),
            max(1, int(round(w * factor))), max(1, int(round(h * factor)))]


def over(canvas_rgb: np.ndarray, canvas_a: np.ndarray, layer_rgb, layer_a: np.ndarray):
    """straight-alpha over 合成；layer_rgb 可为 (3,) 常量色或 (H,W,3) 色场。"""
    la = np.clip(layer_a, 0.0, 1.0).astype(np.float32)
    out_a = la + canvas_a * (1.0 - la)
    if layer_rgb is None:
        return canvas_rgb, out_a.astype(np.float32)
    lr = np.asarray(layer_rgb, dtype=np.float32)
    if lr.ndim == 1:
        lr = lr.reshape(1, 1, 3)
    num = lr * la[..., None] + canvas_rgb * (canvas_a * (1.0 - la))[..., None]
    out_rgb = np.where(out_a[..., None] > 1e-6, num / np.maximum(out_a[..., None], 1e-6), 0.0)
    return out_rgb.astype(np.float32), out_a.astype(np.float32)


# --------------------------------------------------------------------------- #
# 精确欧氏距离变换（Felzenszwalb & Huttenlocher 1D 下包络）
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
    """每个像素到最近 True 像素的精确平方欧氏距离；无 True 返回 inf。"""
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
    return np.sqrt(np.maximum(edt_squared(mask), 0.0)).astype(np.float32)


# --------------------------------------------------------------------------- #
# 分形值噪声（手撕纸边 / 纸张颗粒）
# --------------------------------------------------------------------------- #
def value_noise(W: int, H: int, seed: int, cells_x: int, cells_y: int,
                octaves: int = 4, persistence: float = 0.55) -> np.ndarray:
    rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
    total = np.zeros((H, W), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    gx = max(1, int(cells_x))
    gy = max(1, int(cells_y))
    xs = np.linspace(0.0, gx, W, endpoint=False, dtype=np.float32)
    ys = np.linspace(0.0, gy, H, endpoint=False, dtype=np.float32)
    for _ in range(max(1, int(octaves))):
        grid = rng.random((gy + 1, gx + 1)).astype(np.float32)
        x0 = np.floor(xs).astype(np.int32)
        y0 = np.floor(ys).astype(np.int32)
        np.clip(x0, 0, gx - 1, out=x0)
        np.clip(y0, 0, gy - 1, out=y0)
        tx = (xs - x0).astype(np.float32)
        ty = (ys - y0).astype(np.float32)
        tx = tx * tx * (3.0 - 2.0 * tx)
        ty = ty * ty * (3.0 - 2.0 * ty)
        g00 = grid[np.ix_(y0, x0)]
        g01 = grid[np.ix_(y0, x0 + 1)]
        g10 = grid[np.ix_(y0 + 1, x0)]
        g11 = grid[np.ix_(y0 + 1, x0 + 1)]
        top = g00 * (1.0 - tx.reshape(1, -1)) + g01 * tx.reshape(1, -1)
        bot = g10 * (1.0 - tx.reshape(1, -1)) + g11 * tx.reshape(1, -1)
        val = top * (1.0 - ty.reshape(-1, 1)) + bot * ty.reshape(-1, 1)
        total += amp * val
        norm += amp
        amp *= persistence
        gx *= 2
        gy *= 2
    return total / max(norm, 1e-6)


# --------------------------------------------------------------------------- #
# 解析几何 SDF（抗锯齿圆角矩形 / 圆形）
# --------------------------------------------------------------------------- #
def _px_coords(W: int, H: int):
    xs = (np.arange(W, dtype=np.float32) + 0.5).reshape(1, W)
    ys = (np.arange(H, dtype=np.float32) + 0.5).reshape(H, 1)
    return xs, ys


def sdf_rounded_rect(W: int, H: int, x0: float, y0: float, x1: float, y1: float,
                     radius: float) -> np.ndarray:
    xs, ys = _px_coords(W, H)
    cx = (x0 + x1) * 0.5
    cy = (y0 + y1) * 0.5
    hw = max(0.5, (x1 - x0) * 0.5)
    hh = max(0.5, (y1 - y0) * 0.5)
    r = max(0.0, min(float(radius), hw, hh))
    qx = np.abs(xs - cx) - (hw - r)
    qy = np.abs(ys - cy) - (hh - r)
    outside = np.sqrt(np.maximum(qx, 0.0) ** 2 + np.maximum(qy, 0.0) ** 2)
    inside = np.minimum(np.maximum(qx, qy), 0.0)
    return (outside + inside - r).astype(np.float32)


def sdf_circle(W: int, H: int, cx: float, cy: float, r: float) -> np.ndarray:
    xs, ys = _px_coords(W, H)
    return (np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2) - r).astype(np.float32)


def mask_from_sdf(sdf: np.ndarray) -> np.ndarray:
    return np.clip(0.5 - sdf, 0.0, 1.0).astype(np.float32)


def circle_mask(W: int, H: int, cx: float, cy: float, r: float) -> np.ndarray:
    return mask_from_sdf(sdf_circle(W, H, cx, cy, r))


def rect_mask(W: int, H: int, x0: float, y0: float, x1: float, y1: float,
              radius: float = 0.0) -> np.ndarray:
    return mask_from_sdf(sdf_rounded_rect(W, H, x0, y0, x1, y1, radius))


# --------------------------------------------------------------------------- #
# 字体 / 文本
# --------------------------------------------------------------------------- #
def find_font(kind: str = "hand") -> str:
    cands = []
    if kind == "hand":
        cands += [
            os.path.join(ROOT, "fonts", "lxgw-wenkai", "LXGWWenKai-Regular.ttf"),
            os.path.join(ROOT, "fonts", "zcool-kuaile", "ZCOOLKuaiLe-Regular.ttf"),
            os.path.join(ROOT, "fonts", "misans", "MiSans-Regular.ttf"),
        ]
    elif kind == "mono":
        cands += [
            r"C:\Windows\Fonts\consolab.ttf", r"C:\Windows\Fonts\consola.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        ]
    cands += [
        os.path.join(ROOT, "fonts", "lxgw-wenkai", "LXGWWenKai-Regular.ttf"),
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return ""


_FONT_CACHE: dict[tuple[str, int], object] = {}


def load_font(path: str, size: int):
    size = max(6, int(round(size)))
    key = (path, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    font = None
    if path:
        try:
            font = ImageFont.truetype(path, size)
        except Exception:
            font = None
    if font is None:
        try:
            font = ImageFont.load_default(size=size)
        except TypeError:
            font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def text_bbox_size(text: str, font) -> tuple[int, int]:
    try:
        b = font.getbbox(text)
        return max(1, int(b[2] - b[0])), max(1, int(b[3] - b[1]))
    except Exception:
        return max(1, len(text) * 8), max(1, 10)


def fit_font(text: str, path: str, max_w: float, max_size: float, min_size: int = 9):
    size = max(min_size, int(round(max_size)))
    for _ in range(60):
        font = load_font(path, size)
        try:
            wlen = float(font.getlength(text))
        except Exception:
            wlen = float(text_bbox_size(text, font)[0])
        if wlen <= max_w or size <= min_size:
            return font, size
        size = max(min_size, int(size * 0.92))
    return load_font(path, min_size), min_size


def luminance(c) -> float:
    return 0.2126 * float(c[0]) + 0.7152 * float(c[1]) + 0.0722 * float(c[2])


def contrast_ink(bg):
    return np.array([0.12, 0.10, 0.09], dtype=np.float32) if luminance(bg) > 0.55 \
        else np.array([0.97, 0.95, 0.91], dtype=np.float32)


# --------------------------------------------------------------------------- #
# 自动抠图：边界泛洪 + 羽化 + 去色边
# --------------------------------------------------------------------------- #
def _spread_runs(cand: np.ndarray, seeds: np.ndarray, vertical: bool = False) -> np.ndarray:
    """把 seeds 沿 cand 的连续行/列区段整段点亮（向量化洪水填充的一步）。"""
    if vertical:
        return _spread_runs(cand.T, seeds.T, False).T
    if not seeds.any():
        return seeds.copy()
    prev = np.zeros_like(cand)
    prev[:, 1:] = cand[:, :-1]
    starts = cand & ~prev
    ids = np.cumsum(starts.ravel(), dtype=np.int64).reshape(cand.shape)
    max_id = int(ids[-1, -1])
    if max_id == 0:
        return np.zeros_like(cand)
    seed_ids = np.unique(ids[cand & seeds])
    lut = np.zeros(max_id + 1, dtype=bool)
    lut[seed_ids] = True
    return cand & lut[ids]


def flood_background(rgb: np.ndarray, tol: float):
    """从图像四边泛洪与背景色接近且连通的像素，返回 (foreground_alpha, bg_color01)。"""
    H, W = rgb.shape[:2]
    border = np.zeros((H, W), dtype=bool)
    border[0, :] = True
    border[-1, :] = True
    border[:, 0] = True
    border[:, -1] = True
    bpix = rgb[border]
    bg = np.median(bpix, axis=0).astype(np.float32)
    tol01 = max(0.0, float(tol)) / 255.0
    bdiff = np.max(np.abs(bpix - bg.reshape(1, 3)), axis=1)
    flat_ratio = float((bdiff <= tol01).mean())
    cand = np.max(np.abs(rgb - bg.reshape(1, 1, 3)), axis=-1) <= tol01
    seeds = cand & border
    if flat_ratio < 0.5 or not seeds.any():
        raise CliError(
            "NO_FLAT_BACKGROUND",
            "无法自动抠图：背景不是纯色（或主体贴边过多）；请提供透明 PNG 或使用 --cutout off",
        )
    reach = seeds.copy()
    for _ in range(2000):
        nxt = _spread_runs(cand, reach, False)
        nxt = _spread_runs(cand, nxt, True)
        if np.array_equal(nxt, reach):
            break
        reach = nxt
    alpha = (~reach).astype(np.float32)
    return alpha, bg


def prepare_subject(args) -> dict:
    path = getattr(args, "inp", "")
    if not path:
        raise CliError("BAD_ARGS", "缺少 --in")
    if not os.path.isfile(path):
        raise CliError("INPUT_NOT_FOUND", f"输入图像不存在: {path}")
    try:
        im = Image.open(path)
        im.load()
    except Exception as exc:
        raise CliError("BAD_INPUT", f"无法读取图像: {exc}") from exc
    W, H = im.size
    if W < 1 or H < 1:
        raise CliError("BAD_INPUT", "输入图像尺寸为空")
    if W * H > 40_000_000:
        raise CliError("IMAGE_TOO_LARGE", f"输入图像过大: {W}x{H}")

    cutout_mode = getattr(args, "cutout", "auto")
    if cutout_mode not in ("auto", "off"):
        raise CliError("BAD_ARGS", f"未知 cutout: {cutout_mode!r}")

    alpha_existing = None
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        arr = np.asarray(rgba, dtype=np.float32) / 255.0
        rgb = arr[..., :3].copy()
        a = arr[..., 3].copy()
        if float(a.min()) < 0.97:
            alpha_existing = a

    bg = None
    if cutout_mode == "off":
        if alpha_existing is not None:
            alpha = alpha_existing
            method = "alpha"
        elif "rgb" in locals():
            # RGBA 但 alpha 不透明：按不透明整图处理
            alpha = np.ones((H, W), dtype=np.float32)
            method = "opaque"
        else:
            rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
            alpha = np.ones((H, W), dtype=np.float32)
            method = "opaque"
    elif alpha_existing is not None:
        alpha = alpha_existing
        method = "alpha"
    else:
        if "rgb" not in locals():
            rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
        alpha, bg = flood_background(rgb, float(args.tolerance))
        method = "floodfill"

    feather = float(getattr(args, "feather", 1.2))
    if feather < 0 or feather > 20:
        raise CliError("BAD_ARGS", "feather 需在 0..20 之间")
    if feather > 0:
        alpha = blur_mask(alpha, feather)
        alpha = np.where(alpha > 0.995, 1.0, alpha).astype(np.float32)

    defringe = float(getattr(args, "defringe", 0.9))
    if method == "floodfill" and bg is not None and defringe > 0 and "rgb" in locals():
        a = alpha
        edge = (a > 0.01) & (a < 0.995)
        if edge.any():
            a_eff = np.maximum(a, 0.28)[..., None]
            unb = (rgb - (1.0 - a)[..., None] * bg.reshape(1, 1, 3) * defringe) / a_eff
            rgb = np.where(edge[..., None], np.clip(unb, 0.0, 1.0), rgb).astype(np.float32)
    elif "rgb" not in locals():
        rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0

    ys, xs = np.nonzero(alpha > 0.02)
    if len(xs) == 0:
        raise CliError("EMPTY_SUBJECT", "未检测到前景主体（抠图结果为空）")
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    rgb_c = np.ascontiguousarray(rgb[y0:y1, x0:x1]).astype(np.float32)
    alpha_c = np.ascontiguousarray(alpha[y0:y1, x0:x1]).astype(np.float32)
    return {
        "rgb": rgb_c, "alpha": alpha_c, "method": method,
        "bg": (None if bg is None else [float(v) for v in bg]),
        "orig_size": (W, H), "crop": (x0, y0, x1, y1), "source": path,
    }


def _rgba_from_arrays(rgb: np.ndarray, alpha: np.ndarray) -> Image.Image:
    arr = np.concatenate([
        np.clip(rgb, 0.0, 1.0) * 255.0 + 0.5,
        np.clip(alpha, 0.0, 1.0)[..., None] * 255.0 + 0.5,
    ], axis=-1)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


# --------------------------------------------------------------------------- #
# 子命令：die-cut（精确 EDT 模切贴纸 / 手撕纸边 + 波普偏移阴影 + 接触阴影）
# --------------------------------------------------------------------------- #
def _parse_offset_shadow(value):
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.lower() in ("none", "false", "off", "0"):
        return None
    parts = [p.strip() for p in s.split(",")]
    if len(parts) != 3:
        raise CliError("BAD_SHADOW", f"--offset-shadow 格式应为 \"#COLOR,dx,dy\": {value!r}")
    try:
        scol = color01(parts[0])
    except CliError as exc:
        raise CliError("BAD_SHADOW", f"--offset-shadow 颜色无效: {exc.message}") from exc
    try:
        dx = float(parts[1])
        dy = float(parts[2])
    except ValueError as exc:
        raise CliError("BAD_SHADOW", f"--offset-shadow 偏移需为数值: {value!r}") from exc
    if not (math.isfinite(dx) and math.isfinite(dy)):
        raise CliError("BAD_SHADOW", "--offset-shadow 偏移需为有限数值")
    if abs(dx) > 4000 or abs(dy) > 4000:
        raise CliError("BAD_SHADOW", "--offset-shadow 偏移过大")
    return (scol, dx, dy)


def cmd_die_cut(args) -> dict:
    out_png(args.out)
    edge = args.edge
    if edge not in ("smooth", "deckled"):
        raise CliError("BAD_ARGS", f"未知 edge: {edge!r}（可选 smooth / deckled）")
    bw = float(args.border_width)
    if not math.isfinite(bw) or bw < 0 or bw > 400:
        raise CliError("BAD_ARGS", "border-width 需在 [0, 400] 之间")
    out_width, out_scale = _resolve_output_resize(args)
    ow = float(args.outer_border or 0.0)
    if not math.isfinite(ow) or ow < 0 or ow > 400:
        raise CliError("BAD_ARGS", "outer-border 需在 [0, 400] 之间")
    pad = int(args.padding)
    if pad < 0 or pad > 600:
        raise CliError("BAD_ARGS", "padding 需在 0..600 之间")
    deckle_amp = float(args.deckle)
    if not math.isfinite(deckle_amp) or deckle_amp < 0 or deckle_amp > 100:
        raise CliError("BAD_ARGS", "deckle 需在 0..100 之间")
    contact = float(args.contact_shadow)
    if not math.isfinite(contact) or contact < 0 or contact > 1:
        raise CliError("BAD_ARGS", "contact-shadow 需在 0..1 之间")
    seed = int(args.seed)

    default_border = "#F6F1E6" if edge == "deckled" else "#FFFFFF"
    border_rgb = color01(args.border_color if args.border_color else default_border)
    if ow > 0:
        outer_rgb = color01(args.outer_color if args.outer_color else "#17161A")
    else:
        outer_rgb = None
    contact_rgb = color01(args.contact_color if args.contact_color else "#000000")
    shadow = _parse_offset_shadow(args.offset_shadow)

    subj = prepare_subject(args)
    rgb_s = subj["rgb"]
    a_s = subj["alpha"]
    hs, ws = a_s.shape

    sdx = int(round(shadow[1])) if shadow else 0
    sdy = int(round(shadow[2])) if shadow else 0
    reach = bw + ow + (deckle_amp * 1.5 if edge == "deckled" and bw > 0 else 0.0)
    reach = reach + 4.0 if reach > 0 else 0.0
    reach_i = int(math.ceil(reach))

    contact_rx = contact_ry = 0.0
    if contact > 0:
        ys_sub, xs_sub = np.nonzero(a_s > 0.35)
        if len(xs_sub) == 0:
            ys_sub, xs_sub = np.nonzero(a_s > 0.02)
        yb = int(ys_sub.max())
        band = ys_sub >= (yb - max(4, int(hs * 0.18)))
        xsb = xs_sub[band]
        cw = max(1, int(xsb.max() - xsb.min() + 1))
        contact_rx = max(10.0, 0.5 * cw * 1.35)
        contact_ry = max(4.0, min(26.0, hs * 0.032, contact_rx * 0.22))
        cs_extra = int(math.ceil(contact_ry * 1.6 + 4))
    else:
        cs_extra = 0

    left = pad + reach_i + max(0, -sdx)
    right = pad + reach_i + max(0, sdx)
    top = pad + reach_i + max(0, -sdy)
    bottom = pad + reach_i + max(0, sdy) + cs_extra
    Wc = ws + left + right
    Hc = hs + top + bottom
    if Wc > 9000 or Hc > 9000 or Wc * Hc > 60_000_000:
        raise CliError("IMAGE_TOO_LARGE", f"输出尺寸过大: {Wc}x{Hc}")

    subj_a = np.zeros((Hc, Wc), dtype=np.float32)
    subj_a[top:top + hs, left:left + ws] = a_s
    subj_rgb = np.zeros((Hc, Wc, 3), dtype=np.float32)
    subj_rgb[top:top + hs, left:left + ws] = rgb_s
    solid = subj_a >= 0.5
    if not solid.any():
        raise CliError("EMPTY_SUBJECT", "前景主体为空，无法生成贴纸轮廓")
    dist = edt_distance(solid)
    Xs, Ys = _px_coords(Wc, Hc)

    if edge == "smooth":
        lim = np.full((Hc, Wc), bw, dtype=np.float32)
        lim2 = np.full((Hc, Wc), bw + ow, dtype=np.float32)
        border_field = border_rgb.reshape(1, 1, 3)
    else:
        n1 = value_noise(Wc, Hc, seed * 13 + 7, max(3, Wc // 150), max(3, Hc // 150),
                         octaves=4, persistence=0.55)
        n2 = value_noise(Wc, Hc, seed * 13 + 19, max(6, Wc // 34), max(6, Hc // 34),
                         octaves=3, persistence=0.5)
        wob = (n1 - 0.5) * 2.0 * deckle_amp
        fib = (n2 - 0.5) * 2.0 * (deckle_amp * 0.42)
        lim = np.maximum(bw + wob + fib, 0.0).astype(np.float32)
        lim2 = (lim + ow).astype(np.float32)
        grain = value_noise(Wc, Hc, seed * 13 + 29, max(8, Wc // 6), max(8, Hc // 6),
                            octaves=2, persistence=0.5)
        tone = 0.962 + 0.06 * (0.55 * n1 + 0.45 * grain)
        border_field = np.clip(border_rgb.reshape(1, 1, 3) * tone[..., None], 0.0, 1.0).astype(np.float32)

    if bw > 0:
        border_alpha = np.clip(lim + 0.5 - dist, 0.0, 1.0).astype(np.float32)
    else:
        # border-width 0：无白边/彩边的纯模切剪影，仅保留主体 + 可选偏移/接触阴影
        border_alpha = np.zeros((Hc, Wc), dtype=np.float32)
    outer_alpha = np.clip(lim2 + 0.5 - dist, 0.0, 1.0).astype(np.float32) if ow > 0 else None
    union_a = np.maximum(subj_a, outer_alpha if outer_alpha is not None else border_alpha)

    canvas_rgb = np.zeros((Hc, Wc, 3), dtype=np.float32)
    canvas_a = np.zeros((Hc, Wc), dtype=np.float32)

    if contact > 0:
        ys_sub, xs_sub = np.nonzero(subj_a > 0.35)
        if len(xs_sub) == 0:
            ys_sub, xs_sub = np.nonzero(subj_a > 0.02)
        yb = int(ys_sub.max())
        band = ys_sub >= (yb - max(4, int(hs * 0.18)))
        xs_band = xs_sub[band]
        ccx = float(xs_band.min() + xs_band.max() + 1) * 0.5
        ccy = float(yb) + 0.5 + contact_ry * 0.25
        rr = ((Xs - ccx) / max(1.0, contact_rx)) ** 2 + ((Ys - ccy) / max(1.0, contact_ry)) ** 2
        ell = np.clip(1.0 - rr, 0.0, 1.0) ** 1.6
        ell_a = (ell * contact).astype(np.float32)
        if ell_a.max() > 0.001:
            canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, contact_rgb, ell_a)

    if shadow is not None:
        scol = shadow[0]
        sa = shift2d(union_a, sdx, sdy)
        sa = np.clip((sa - 0.12) / 0.76, 0.0, 1.0).astype(np.float32)
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, scol, sa)

    if outer_alpha is not None:
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, outer_rgb, outer_alpha)

    canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, border_field, border_alpha)
    canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, subj_rgb, subj_a)

    img = _rgba_from_arrays(canvas_rgb, canvas_a)
    final, factor = _apply_output_resize(img, out_width, out_scale)
    bbox = _scale_bbox([left, top, ws, hs], factor)
    nbytes = save_png(final, args.out)
    return {
        "ok": True, "cmd": "popout_compose", "mode": "die-cut", "out": args.out,
        "width": final.width, "height": final.height,
        "flat_width": Wc, "flat_height": Hc, "output_scale": round(factor, 6),
        "seed": seed, "edge": edge,
        "border_width": bw, "border_color": color_hex(border_rgb),
        "outer_border": ow,
        "outer_color": (color_hex(outer_rgb) if outer_rgb is not None else None),
        "offset_shadow": ({"color": color_hex(shadow[0]), "dx": shadow[1], "dy": shadow[2]}
                          if shadow is not None else None),
        "contact_shadow": contact,
        "deckle": deckle_amp if edge == "deckled" else 0.0,
        "cutout_method": subj["method"],
        "subject_bbox": bbox,
        "bytes": nbytes,
    }


# --------------------------------------------------------------------------- #
# 子命令：frame-popout（画框破框 Z 轴景深合成）
# --------------------------------------------------------------------------- #
FRAME_DEFAULTS = {
    "polaroid": {"bg": "#EFE7D8", "border": "#FAF7F0"},
    "browser": {"bg": "#1E2126", "border": "#F2EEE6"},
    "card": {"bg": "#EFE6D6", "border": "#F6EFE1"},
    "circle": {"bg": "#F2E8D5", "border": "#1F1D22"},
}


def _blit_circle(canvas_rgb, canvas_a, W, H, cx, cy, r, color, opacity=1.0):
    x0 = max(0, int(math.floor(cx - r - 2)))
    x1 = min(W, int(math.ceil(cx + r + 2)))
    y0 = max(0, int(math.floor(cy - r - 2)))
    y1 = min(H, int(math.ceil(cy + r + 2)))
    if x1 <= x0 or y1 <= y0:
        return
    xs = (np.arange(x0, x1, dtype=np.float32) + 0.5).reshape(1, -1)
    ys = (np.arange(y0, y1, dtype=np.float32) + 0.5).reshape(-1, 1)
    dist = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2)
    alpha = np.clip(r + 0.5 - dist, 0.0, 1.0).astype(np.float32) * opacity
    sub_rgb = canvas_rgb[y0:y1, x0:x1]
    sub_a = canvas_a[y0:y1, x0:x1]
    nrgb, na = over(sub_rgb, sub_a, color, alpha)
    canvas_rgb[y0:y1, x0:x1] = nrgb
    canvas_a[y0:y1, x0:x1] = na


def _text_layer(W, H, items):
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for it in items:
        d.text((it["x"], it["y"]), it["text"], font=it["font"],
               fill=it["fill"], anchor=it.get("anchor", "mm"))
    arr = np.asarray(overlay, dtype=np.float32) / 255.0
    return arr[..., :3].copy(), arr[..., 3].copy()


def _caption_color(explicit: str, default_rgb):
    if explicit:
        return color01(explicit)
    return default_rgb


def cmd_frame_popout(args) -> dict:
    out_png(args.out)
    frame = args.frame
    if frame not in FRAME_DEFAULTS:
        raise CliError("BAD_ARGS", f"未知 frame: {frame!r}（可选 polaroid / browser / card / circle）")
    tilt = float(args.tilt)
    if not math.isfinite(tilt) or abs(tilt) > 45:
        raise CliError("BAD_ARGS", "tilt 需在 -45..45 度之间")
    p = float(args.popout_top)
    if not math.isfinite(p) or p < 0.0 or p > 0.9:
        raise CliError("BAD_ARGS", "popout-top 需在 0..0.9 之间")
    fill_frac = float(args.subject_fill)
    if not math.isfinite(fill_frac) or fill_frac < 0.4 or fill_frac > 1.0:
        raise CliError("BAD_ARGS", "subject-fill 需在 0.4..1.0 之间")
    ring_frac = float(args.ring_width)
    if not math.isfinite(ring_frac) or ring_frac < 0.01 or ring_frac > 0.25:
        raise CliError("BAD_ARGS", "ring-width 需在 0.01..0.25 之间")
    frame_shadow = float(args.frame_shadow)
    if not math.isfinite(frame_shadow) or frame_shadow < 0 or frame_shadow > 1:
        raise CliError("BAD_ARGS", "frame-shadow 需在 0..1 之间")
    cast_shadow = float(args.cast_shadow)
    if not math.isfinite(cast_shadow) or cast_shadow < 0 or cast_shadow > 1:
        raise CliError("BAD_ARGS", "cast-shadow 需在 0..1 之间")
    pad = int(args.padding)
    if pad < 0 or pad > 600:
        raise CliError("BAD_ARGS", "padding 需在 0..600 之间")
    out_width, out_scale = _resolve_output_resize(args)
    seed = int(args.seed)
    caption = args.caption or ""
    if len(caption) > 120:
        raise CliError("BAD_ARGS", "caption 过长（最多 120 字符）")

    defaults = FRAME_DEFAULTS[frame]
    bg_rgb = color01(args.bg_color if args.bg_color else defaults["bg"])
    border_rgb = color01(args.border_color if args.border_color else defaults["border"])

    subj = prepare_subject(args)
    rgb_s, a_s = subj["rgb"], subj["alpha"]
    hs, ws = a_s.shape
    lower_h = (1.0 - p) * hs

    if frame == "circle":
        aw = int(round(max(ws / fill_frac, lower_h / 0.95, 120.0)))
        ah = aw
    else:
        aw = int(round(max(ws / fill_frac, 40.0)))
        ah = int(round(max(lower_h / 0.92, 20.0)))
    ax0, ay0, ax1, ay1 = 0.0, 0.0, float(aw), float(ah)
    sx0 = int(round((aw - ws) / 2.0))
    sy0 = int(round(-p * hs))

    G: dict = {"aw": aw, "ah": ah, "sx0": sx0, "sy0": sy0}
    cap = None
    min_x = min(0.0, float(sx0))
    max_x = max(float(aw), float(sx0 + ws))
    min_y = min(0.0, float(sy0))
    max_y = max(float(ah), float(sy0 + hs))
    fx0 = 0.0
    fx1 = float(aw)
    fy0 = 0.0
    fy1 = float(ah)

    if frame == "polaroid":
        lr = int(round(aw * 0.085))
        top_m = int(round(aw * 0.085))
        bottom_m = int(round(aw * (0.25 if caption else 0.14)))
        fx0, fx1 = ax0 - lr, ax1 + lr
        fy0, fy1 = ay0 - top_m, ay1 + bottom_m
        G.update({"fx0": fx0, "fy0": fy0, "fx1": fx1, "fy1": fy1,
                  "radius": float(max(2, min(30, round(aw * 0.018)))),
                  "ap_radius": float(max(0.0, round(aw * 0.008)))})
        min_x, max_x = min(min_x, fx0), max(max_x, fx1)
        min_y, max_y = min(min_y, fy0), max(max_y, fy1)
        if caption:
            font, fsize = fit_font(caption, find_font("hand"),
                                   (fx1 - fx0) * 0.80, min(bottom_m * 0.42, aw * 0.088))
            cc = _caption_color(args.caption_color, contrast_ink(border_rgb))
            cap = {"text": caption, "font": font, "cx": aw * 0.5,
                   "cy": ay1 + bottom_m * 0.52, "color": tuple(float(v) for v in cc)}
    elif frame == "browser":
        side = max(3, int(round(aw * 0.014)))
        tb = max(30, int(round(aw * 0.105)))
        wx0, wx1 = ax0 - side, ax1 + side
        wy0, wy1 = ay0 - tb, ay1 + side
        fx0, fx1 = wx0, wx1
        fy0, fy1 = wy0, wy1
        dot_r = max(4.0, tb * 0.155)
        dot_gap = dot_r * 0.72
        dot_x0 = wx0 + side + max(8.0, tb * 0.34)
        dot_cy = (wy0 + ay0) * 0.5
        dots = []
        dot_cols = [(1.0, 0.373, 0.341), (0.996, 0.737, 0.180), (0.157, 0.784, 0.251)]
        for k, dc in enumerate(dot_cols):
            dots.append((dot_x0 + k * (2.0 * dot_r + dot_gap) + dot_r, dot_cy, dot_r,
                         np.array(dc, dtype=np.float32)))
        G.update({"wx0": wx0, "wy0": wy0, "wx1": wx1, "wy1": wy1,
                  "side": side, "tb": tb,
                  "radius": float(max(6, round(aw * 0.032))), "dots": dots})
        min_x, max_x = min(min_x, fx0), max(max_x, fx1)
        min_y, max_y = min(min_y, fy0), max(max_y, fy1)
        if caption:
            font, fsize = fit_font(caption, find_font("hand"),
                                   (wx1 - wx0) * 0.56, tb * 0.44)
            cc = _caption_color(args.caption_color, contrast_ink(border_rgb))
            cap = {"text": caption, "font": font, "cx": (wx0 + wx1) * 0.5,
                   "cy": (wy0 + ay0) * 0.5, "color": tuple(float(v) for v in cc)}
    elif frame == "card":
        lr = int(round(aw * 0.065))
        top_m = int(round(aw * 0.065))
        bottom_m = int(round(aw * (0.19 if caption else 0.07)))
        fx0, fx1 = ax0 - lr, ax1 + lr
        fy0, fy1 = ay0 - top_m, ay1 + bottom_m
        G.update({"fx0": fx0, "fy0": fy0, "fx1": fx1, "fy1": fy1,
                  "radius": float(max(6, round(aw * 0.045))),
                  "ap_radius": float(max(2, round(aw * 0.025)))})
        min_x, max_x = min(min_x, fx0), max(max_x, fx1)
        min_y, max_y = min(min_y, fy0), max(max_y, fy1)
        if caption:
            font, fsize = fit_font(caption, find_font("hand"),
                                   (fx1 - fx0) * 0.82, min(bottom_m * 0.42, aw * 0.072))
            cc = _caption_color(args.caption_color, contrast_ink(border_rgb))
            cap = {"text": caption, "font": font, "cx": aw * 0.5,
                   "cy": ay1 + bottom_m * 0.52, "color": tuple(float(v) for v in cc)}
    else:  # circle
        d = float(aw)
        r_ap = d * 0.5
        cx_a = d * 0.5
        cy_a = d * 0.5
        ring_w = max(6.0, d * ring_frac)
        R_out = r_ap + ring_w
        fx0, fx1 = cx_a - R_out, cx_a + R_out
        fy0, fy1 = cy_a - R_out, cy_a + R_out
        G.update({"cx_a": cx_a, "cy_a": cy_a, "r_ap": r_ap, "R_out": R_out})
        min_x, max_x = min(min_x, fx0), max(max_x, fx1)
        min_y, max_y = min(min_y, fy0), max(max_y, fy1)
        if caption:
            font, fsize = fit_font(caption, find_font("hand"),
                                   max(aw * 1.15, 120.0), max(14.0, aw * 0.078))
            tw, th = text_bbox_size(caption, font)
            gap = max(8.0, round(aw * 0.035))
            cc = _caption_color(args.caption_color, border_rgb)
            cy_cap = fy1 + gap + th * 0.5
            cap = {"text": caption, "font": font, "cx": cx_a, "cy": cy_cap,
                   "color": tuple(float(v) for v in cc)}
            min_x = min(min_x, cx_a - tw * 0.5)
            max_x = max(max_x, cx_a + tw * 0.5)
            max_y = max(max_y, cy_cap + th * 0.5)

    fs_blur = max(10.0, aw * 0.035)
    fs_dy = max(8, int(round(aw * 0.028))) if frame_shadow > 0 else 0
    cast_blur = max(6.0, aw * 0.026)
    cast_dx = max(4, int(round(aw * 0.012)))
    cast_dy = max(6, int(round(aw * 0.016)))

    margin = pad + int(math.ceil(fs_blur * 3.1)) + 6
    ox = int(round(margin - min_x))
    oy = int(round(margin - min_y))
    Wc = int(math.ceil(max_x + ox + margin))
    Hc = int(math.ceil(max_y + oy + margin)) + fs_dy + int(math.ceil(fs_blur * 0.9))
    if Wc > 9000 or Hc > 9000 or Wc * Hc > 60_000_000:
        raise CliError("IMAGE_TOO_LARGE", f"输出尺寸过大: {Wc}x{Hc}")

    xs, ys = _px_coords(Wc, Hc)
    canvas_rgb = np.zeros((Hc, Wc, 3), dtype=np.float32)
    canvas_a = np.zeros((Hc, Wc), dtype=np.float32)

    def _zero_mask():
        return np.zeros((Hc, Wc), dtype=np.float32)

    grain = value_noise(Wc, Hc, seed * 7 + 3, max(4, Wc // 16), max(4, Hc // 16),
                        octaves=3, persistence=0.55)
    border_field = np.clip(border_rgb.reshape(1, 1, 3) * (0.985 + 0.03 * grain)[..., None],
                           0.0, 1.0).astype(np.float32)

    ay0_c = ay0 + oy
    text_items = []

    if frame == "polaroid":
        card_mask = rect_mask(Wc, Hc, G["fx0"] + ox, G["fy0"] + oy,
                              G["fx1"] + ox, G["fy1"] + oy, G["radius"])
        ap_mask = rect_mask(Wc, Hc, ax0 + ox, ay0 + oy, ax1 + ox, ay1 + oy, G["ap_radius"])
        surface_mask = card_mask
        aperture_mask = ap_mask
        outer_mask = card_mask
    elif frame == "browser":
        win_mask = rect_mask(Wc, Hc, G["wx0"] + ox, G["wy0"] + oy,
                             G["wx1"] + ox, G["wy1"] + oy, G["radius"])
        content_rect = ((xs >= ax0 + ox) & (xs < ax1 + ox) &
                        (ys >= ay0 + oy) & (ys < ay1 + oy)).astype(np.float32)
        content_mask = win_mask * content_rect
        surface_mask = win_mask
        aperture_mask = content_mask
        outer_mask = win_mask
    elif frame == "card":
        card_mask = rect_mask(Wc, Hc, G["fx0"] + ox, G["fy0"] + oy,
                              G["fx1"] + ox, G["fy1"] + oy, G["radius"])
        ap_mask = rect_mask(Wc, Hc, ax0 + ox, ay0 + oy, ax1 + ox, ay1 + oy, G["ap_radius"])
        surface_mask = card_mask
        aperture_mask = ap_mask
        outer_mask = card_mask
    else:
        disc_mask = circle_mask(Wc, Hc, G["cx_a"] + ox, G["cy_a"] + oy, G["R_out"])
        ap_mask = circle_mask(Wc, Hc, G["cx_a"] + ox, G["cy_a"] + oy, G["r_ap"])
        surface_mask = disc_mask
        aperture_mask = ap_mask
        outer_mask = disc_mask

    # 1) 画框整体投影
    if frame_shadow > 0:
        fsh = shift2d(outer_mask, 0, fs_dy)
        fsh = blur_mask(fsh, fs_blur)
        fsh = np.clip(fsh * frame_shadow * 1.05, 0.0, 1.0).astype(np.float32)
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, (0.02, 0.02, 0.03), fsh)

    # 2) 画框本体
    if frame in ("polaroid", "card"):
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, border_field, surface_mask)
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, bg_rgb, aperture_mask)
    elif frame == "browser":
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, border_field, surface_mask)
        tb_mask = surface_mask * (ys < ay0_c).astype(np.float32)
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, border_field * 0.90, tb_mask)
        # 细分割线
        line_mask = surface_mask * np.clip(1.0 - np.abs(ys - ay0_c) / 1.4, 0.0, 1.0)
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, (0.12, 0.11, 0.10), (line_mask * 0.22).astype(np.float32))
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, bg_rgb, aperture_mask)
        for (dx_, dy_, dr_, dc_) in G["dots"]:
            _blit_circle(canvas_rgb, canvas_a, Wc, Hc, dx_ + ox, dy_ + oy, dr_, dc_, 1.0)
    else:
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, border_field, surface_mask)
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, bg_rgb, aperture_mask)

    # 3) 标题 / 说明文字
    if cap is not None:
        c = cap["color"]
        text_items.append({
            "text": cap["text"], "font": cap["font"],
            "x": cap["cx"] + ox, "y": cap["cy"] + oy,
            "fill": (int(round(c[0] * 255)), int(round(c[1] * 255)),
                     int(round(c[2] * 255)), 255),
        })
    if text_items:
        trgb, ta = _text_layer(Wc, Hc, text_items)
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, trgb, ta)

    # 4) 主体图层（整幅画布坐标系）
    px = int(round(G["sx0"] + ox))
    py = int(round(G["sy0"] + oy))
    sub_a = np.zeros((Hc, Wc), dtype=np.float32)
    sub_rgb = np.zeros((Hc, Wc, 3), dtype=np.float32)
    x0c = max(0, px)
    y0c = max(0, py)
    x1c = min(Wc, px + ws)
    y1c = min(Hc, py + hs)
    if x1c <= x0c or y1c <= y0c:
        raise CliError("EMPTY_SUBJECT", "前景主体超出合成画布")
    sub_a[y0c:y1c, x0c:x1c] = a_s[y0c - py:y1c - py, x0c - px:x1c - px]
    sub_rgb[y0c:y1c, x0c:x1c] = rgb_s[y0c - py:y1c - py, x0c - px:x1c - px]

    if frame == "circle":
        # 圆形画框的“上沿”是上半圆弧：主体在其上方破框而出，其余部分严格裁切在圆形开窗内
        cx_c = float(G["cx_a"] + ox)
        cy_c = float(G["cy_a"] + oy)
        rr = float(G["r_ap"])
        dxs = xs - cx_c
        inside_span = np.abs(dxs) <= rr
        y_up = np.where(
            inside_span,
            cy_c - np.sqrt(np.maximum(rr * rr - dxs * dxs, 0.0)),
            -1.0e9,
        ).astype(np.float32)
        above = (ys < y_up).astype(np.float32)
    else:
        above = (ys < ay0_c).astype(np.float32)
    visible_a = sub_a * (above + (1.0 - above) * aperture_mask)

    # 5) 主体投射到画框 / 开窗背景上的软阴影
    if cast_shadow > 0:
        csh = shift2d(visible_a, cast_dx, cast_dy)
        csh = blur_mask(csh, cast_blur)
        csh = np.clip(csh * cast_shadow * 1.3, 0.0, 1.0).astype(np.float32) * surface_mask
        canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, (0.015, 0.015, 0.02), csh)

    # 6) 主体：上半部分破框而出，下半部分严格裁切在开窗内
    canvas_rgb, canvas_a = over(canvas_rgb, canvas_a, sub_rgb, visible_a)

    flat = _rgba_from_arrays(canvas_rgb, canvas_a)
    # 主体可见区域包围盒（flat 坐标系）：用于倾斜后/缩放后给版式脚本提供精确位置
    ys_b, xs_b = np.nonzero(visible_a > 0.02)
    if len(xs_b) == 0:
        ys_b, xs_b = np.nonzero(sub_a > 0.02)
    if len(xs_b):
        subj_bbox = [int(xs_b.min()), int(ys_b.min()),
                     int(xs_b.max() - xs_b.min() + 1), int(ys_b.max() - ys_b.min() + 1)]
    else:
        subj_bbox = [px, py, ws, hs]
    if abs(tilt) > 1e-6:
        final = rotate_rgba_premult(flat, tilt, expand=True)
        # 用同几何变换旋转主体 alpha 掩膜，得到倾斜后主体真实包围盒
        m_a = np.clip(visible_a, 0.0, 1.0)
        mask_rgba = np.empty((Hc, Wc, 4), dtype=np.uint8)
        mask_rgba[..., :3] = 255
        mask_rgba[..., 3] = (m_a * 255.0 + 0.5).astype(np.uint8)
        rot_mask = rotate_rgba_premult(Image.fromarray(mask_rgba, "RGBA"), tilt, expand=True)
        ra = np.asarray(rot_mask.getchannel("A"))
        ry, rx = np.nonzero(ra > 5)
        if len(rx):
            subj_bbox = [int(rx.min()), int(ry.min()),
                         int(rx.max() - rx.min() + 1), int(ry.max() - ry.min() + 1)]
    else:
        final = flat
    final, factor = _apply_output_resize(final, out_width, out_scale)
    subj_bbox = _scale_bbox(subj_bbox, factor)
    nbytes = save_png(final, args.out)
    return {
        "ok": True, "cmd": "popout_compose", "mode": "frame-popout", "out": args.out,
        "frame": frame, "width": final.width, "height": final.height,
        "flat_width": Wc, "flat_height": Hc, "output_scale": round(factor, 6),
        "tilt": tilt, "popout_top": p,
        "caption": caption, "bg_color": color_hex(bg_rgb),
        "border_color": color_hex(border_rgb), "seed": seed,
        "cutout_method": subj["method"],
        "subject_size": {"w": ws, "h": hs},
        "aperture_size": {"w": aw, "h": ah},
        "subject_bbox": subj_bbox,
        "bytes": nbytes,
    }


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _add_subject_args(p) -> None:
    p.add_argument("--in", "--input", dest="inp", required=True, help="输入主体图片路径")
    p.add_argument("--cutout", default="auto", choices=["auto", "off"],
                   help="auto=透明通道优先，否则从纯色背景边界泛洪抠图；off=整图视为主体")
    p.add_argument("--tolerance", type=float, default=46.0, help="背景抠图颜色容差（0..255）")
    p.add_argument("--feather", type=float, default=1.2, help="主体边缘羽化半径 px")
    p.add_argument("--defringe", type=float, default=0.9, help="去背景色边强度 0..1")
    p.add_argument("--seed", type=int, default=42)


def build_parser() -> JsonArgumentParser:
    p = JsonArgumentParser(
        prog="popout_compose.py",
        description="artboard V2.2.3 Z 轴破框与模切贴纸合成器",
    )
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    d = sub.add_parser("die-cut", help="模切贴纸 / 手撕纸边 + 波普偏移剪影阴影 + 接触阴影")
    _add_subject_args(d)
    d.add_argument("--out", required=True, help="输出透明 RGBA PNG")
    d.add_argument("--edge", default="smooth", choices=["smooth", "deckled"],
                   help="smooth=精确 EDT 圆润外扩边；deckled=手撕纸毛边")
    d.add_argument("--border-width", "--border", dest="border_width", type=float, default=26.0,
                   help="贴纸外扩边框宽度 px")
    d.add_argument("--border-color", default="", help="边框颜色（缺省 smooth=#FFFFFF / deckled=#F6F1E6）")
    d.add_argument("--outer-border", type=float, default=0.0, help="可选第二圈外边框宽度 px")
    d.add_argument("--outer-color", default="#17161A", help="第二圈外边框颜色")
    d.add_argument("--offset-shadow", default="", help='波普纯色偏移阴影 "#COLOR,dx,dy"，例如 "#FF2E93,14,10"')
    d.add_argument("--contact-shadow", type=float, default=0.0, help="底部椭圆接触阴影不透明度 0..1")
    d.add_argument("--contact-color", default="#000000")
    d.add_argument("--deckle", type=float, default=8.0, help="手撕纸边起伏幅度 px（deckled 时生效）")
    d.add_argument("--padding", type=int, default=28, help="输出四周透明留白 px")
    d.add_argument("--out-width", type=int, default=0,
                   help="可选：按目标输出宽度等比缩放（与 --scale 互斥）")
    d.add_argument("--scale", type=float, default=None,
                   help="可选：输出缩放倍率（如 0.5 / 2；与 --out-width 互斥）")

    f = sub.add_parser("frame-popout", help="画框破框景深合成（polaroid / browser / card / circle）")
    _add_subject_args(f)
    f.add_argument("--out", required=True, help="输出透明 RGBA PNG")
    f.add_argument("--frame", default="polaroid", choices=["polaroid", "browser", "card", "circle"])
    f.add_argument("--tilt", type=float, default=-4.0, help="整体倾斜角度（度，正值顺时针）")
    f.add_argument("--popout-top", type=float, default=0.28,
                   help="主体顶部冲出画框上沿的比例（0..0.9）")
    f.add_argument("--bg-color", default="", help="画框开窗背景色（缺省按画框类型）")
    f.add_argument("--border-color", default="", help="画框 / 卡纸颜色（缺省按画框类型）")
    f.add_argument("--caption", default="", help="画框标题 / 说明文字")
    f.add_argument("--caption-color", default="", help="文字颜色（缺省自动对比）")
    f.add_argument("--ring-width", type=float, default=0.04, help="circle 画框圆环宽度（相对开窗直径）")
    f.add_argument("--subject-fill", type=float, default=0.80,
                   help="主体宽度占开窗宽度的比例（0.4..1.0）")
    f.add_argument("--frame-shadow", type=float, default=0.28, help="画框外投影不透明度 0..1")
    f.add_argument("--cast-shadow", type=float, default=0.32, help="主体投射到画框上的软阴影 0..1")
    f.add_argument("--padding", type=int, default=40, help="输出四周透明留白 px")
    f.add_argument("--out-width", type=int, default=0,
                   help="可选：按目标输出宽度等比缩放（与 --scale 互斥）")
    f.add_argument("--scale", type=float, default=None,
                   help="可选：输出缩放倍率（如 0.5 / 2；与 --out-width 互斥）")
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
        if args.command == "die-cut":
            result = cmd_die_cut(args)
        elif args.command == "frame-popout":
            result = cmd_frame_popout(args)
        else:
            raise CliError("BAD_ARGS", f"未知子命令: {args.command}")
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
