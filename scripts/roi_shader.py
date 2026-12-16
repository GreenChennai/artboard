"""artboard V2.2.3 多 ROI 像素着色器与照片后期合成器（单行 JSON stdout，失败退出码 1）。

对照片 / 3D 底图（--in）做非破坏式后期：既可以全图 apply，也可以用 JSON 规格
（--rois，归一化 0..1 或像素坐标）在多个锐利 ROI 包围盒内分别套用不同着色器。

  python scripts/roi_shader.py apply --in in.jpg --shader duotone --out out.png
  python scripts/roi_shader.py multi-roi --in r2_brain_cloud.jpg --rois rois.json --out r2_roi_preview.png

内置着色器：thermal / op-wave / halftone / dither / duotone / glitch-rgb /
crt-scanlines / hud-tint。全部 numpy 向量化 + PIL，确定性、离线可用。

ROI JSON 规格示例（列表，或 {"rois": [...]}）：
  [
    {"x": 0.08, "y": 0.10, "w": 0.40, "h": 0.32, "shader": "thermal",
     "params": {"palette": ["#06031F", "#00E5FF", "#FF2E93", "#FFE14D"]},
     "border": "#F5F0E4,3", "label": "THERMAL"},
    {"x": 420, "y": 520, "w": 260, "h": 210, "shader": "op-wave",
     "params": {"angle": -8, "pitch": 9}, "border": "#FF2E93", "label": "OP"}
  ]

输出：合成 PNG（--out）+ 单行 JSON 元数据（含每个 ROI 的像素 / 归一化包围盒、
着色器、参数、边框、标签）；可用 --meta 另存 JSON 文件。
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import re
import sys
from xml.sax.saxutils import escape as xml_escape  # noqa: F401  (保持与套件同构)

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SHADER_NAMES = ("thermal", "op-wave", "halftone", "dither", "duotone",
                "glitch-rgb", "crt-scanlines", "hud-tint")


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
    if isinstance(value, (list, tuple)):
        vals = list(value)
        if len(vals) not in (3, 4):
            raise CliError("BAD_COLOR", f"颜色数组长度需为 3 或 4: {value!r}")
        try:
            nums = [int(round(float(v))) for v in vals]
        except Exception as exc:
            raise CliError("BAD_COLOR", f"颜色数组含非数值: {value!r}") from exc
        if any(n < 0 or n > 255 for n in nums):
            raise CliError("BAD_COLOR", f"颜色通道需在 0..255: {value!r}")
        if len(nums) == 3:
            nums.append(255)
        return tuple(nums)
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


def color01(value):
    r, g, b, _ = parse_color(value, allow_none=False)
    return np.array([r / 255.0, g / 255.0, b / 255.0], dtype=np.float32)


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


# --------------------------------------------------------------------------- #
# 参数读取 / 数学辅助
# --------------------------------------------------------------------------- #
def _p(params: dict, keys, default=None):
    for k in keys:
        if k in params and params[k] is not None:
            return params[k]
    return default


def _p_float(params: dict, keys, default: float, lo: float | None = None,
             hi: float | None = None) -> float:
    v = _p(params, keys, default)
    try:
        f = float(v)
    except Exception as exc:
        raise CliError("BAD_PARAMS", f"参数 {keys[0]} 需要数值，收到 {v!r}") from exc
    if not math.isfinite(f):
        raise CliError("BAD_PARAMS", f"参数 {keys[0]} 必须为有限数值")
    if lo is not None and f < lo:
        f = lo
    if hi is not None and f > hi:
        f = hi
    return f


def _p_int(params: dict, keys, default: int) -> int:
    v = _p(params, keys, default)
    try:
        if isinstance(v, bool):
            raise ValueError
        return int(round(float(v)))
    except Exception as exc:
        raise CliError("BAD_PARAMS", f"参数 {keys[0]} 需要整数，收到 {v!r}") from exc


def _p_bool(params: dict, keys, default: bool) -> bool:
    v = _p(params, keys, default)
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    s = str(v).strip().lower()
    if s in ("1", "true", "yes", "on"):
        return True
    if s in ("0", "false", "no", "off", ""):
        return False
    return default


def _p_str(params: dict, keys, default: str) -> str:
    v = _p(params, keys, default)
    return default if v is None else str(v)


def _p_palette(params: dict, keys, default: list[str], min_len: int = 2) -> np.ndarray:
    v = _p(params, keys, None)
    if v is None:
        raw = list(default)
    elif isinstance(v, str):
        raw = [p.strip() for p in v.split(",") if p.strip()]
    elif isinstance(v, (list, tuple)):
        raw = list(v)
    else:
        raise CliError("BAD_PARAMS", f"参数 {keys[0]} 需为颜色列表或逗号分隔字符串")
    if len(raw) < min_len:
        raise CliError("BAD_PARAMS", f"参数 {keys[0]} 至少需要 {min_len} 个颜色")
    return np.stack([color01(c) for c in raw], axis=0).astype(np.float32)


def _p_color01(params: dict, keys, default: str) -> np.ndarray:
    v = _p(params, keys, default)
    try:
        return color01(v)
    except CliError as exc:
        raise CliError("BAD_PARAMS", f"参数 {keys[0]} 颜色无效: {exc.message}") from exc


def luma(img: np.ndarray) -> np.ndarray:
    return (img[..., 0] * 0.2126 + img[..., 1] * 0.7152 + img[..., 2] * 0.0722).astype(np.float32)


def _smoothstep(e0, e1, x: np.ndarray) -> np.ndarray:
    a0 = np.asarray(e0, dtype=np.float32)
    a1 = np.asarray(e1, dtype=np.float32)
    denom = a1 - a0
    denom = np.where(np.abs(denom) < 1e-9, 1e-9, denom)
    t = np.clip((x - a0) / denom, 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def _gradient_map(v: np.ndarray, stops: np.ndarray) -> np.ndarray:
    v = np.clip(v, 0.0, 1.0)
    k = stops.shape[0]
    if k == 1:
        return np.broadcast_to(stops[0].reshape(1, 1, 3), v.shape + (3,)).astype(np.float32).copy()
    pos = np.linspace(0.0, 1.0, k)
    out = np.empty(v.shape + (3,), dtype=np.float32)
    for ch in range(3):
        out[..., ch] = np.interp(v, pos, stops[:, ch]).astype(np.float32)
    return out


def _shift_x(channel: np.ndarray, dx: int) -> np.ndarray:
    """水平平移，边缘钳制复制（不产生环绕接缝）。"""
    h, w = channel.shape
    if dx == 0 or w <= 1:
        return channel.copy()
    dx = max(-w + 1, min(w - 1, dx))
    out = np.empty_like(channel)
    if dx > 0:
        out[:, dx:] = channel[:, :w - dx]
        out[:, :dx] = channel[:, :1]
    else:
        out[:, :w + dx] = channel[:, -dx:]
        out[:, w + dx:] = channel[:, -1:]
    return out


# --------------------------------------------------------------------------- #
# 着色器 1：thermal —— 伪彩色热成像 / 蓝晒红外 LUT 梯度映射
# --------------------------------------------------------------------------- #
_THERMAL_DEFAULT = ["#06031F", "#1C1A8C", "#0057FF", "#00E5FF",
                    "#FF2E93", "#FF7A00", "#FFE14D", "#FFFBDC"]


def sh_thermal(img: np.ndarray, params: dict, seed: int) -> np.ndarray:
    stops = _p_palette(params, ("palette", "colors", "lut"), _THERMAL_DEFAULT, 2)
    contrast = _p_float(params, ("contrast",), 1.18, 0.05, 8.0)
    gamma = _p_float(params, ("gamma",), 0.92, 0.1, 6.0)
    invert = _p_bool(params, ("invert",), False)
    mix = _p_float(params, ("mix", "original"), 0.0, 0.0, 1.0)
    l = luma(img)
    l = (l - 0.5) * contrast + 0.5
    l = np.clip(l, 0.0, 1.0) ** gamma
    if invert:
        l = 1.0 - l
    out = _gradient_map(l, stops)
    if mix > 0:
        out = out * (1.0 - mix) + img * mix
    return np.clip(out, 0.0, 1.0)


# --------------------------------------------------------------------------- #
# 着色器 2：op-wave —— 亮度调制欧普波状等高线
# --------------------------------------------------------------------------- #
def sh_op_wave(img: np.ndarray, params: dict, seed: int) -> np.ndarray:
    H, W = img.shape[:2]
    lum = luma(img)
    pitch = _p_float(params, ("pitch", "gap"), max(6.0, min(W, H) / 30.0), 2.0, 400.0)
    amp = _p_float(params, ("amplitude", "amp"), pitch * 1.15, 0.0, 4000.0)
    waves = _p_float(params, ("waves", "frequency"), 2.4, 0.05, 40.0)
    angle = _p_float(params, ("angle",), 0.0, -180.0, 180.0)
    thickness = _p_float(params, ("thickness", "weight"), 0.5, 0.0, 1.0)
    invert = _p_bool(params, ("invert",), False)
    ink = _p_color01(params, ("ink", "fg", "line", "color"), "#141019")
    paper = _p_color01(params, ("paper", "bg"), "#F2EADB")
    shade = _p_float(params, ("shade", "paper-shade"), 0.10, 0.0, 0.6)

    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    th = math.radians(angle)
    ca, sa = math.cos(th), math.sin(th)
    u = xs * ca + ys * sa
    v = -xs * sa + ys * ca
    l = (1.0 - lum) if invert else lum
    # 振幅与线宽均由局部亮度调制：亮处波纹更大、线条更粗
    amp_field = amp * (0.18 + 0.82 * l)
    span = float(max(W, H, 1))
    warp = np.sin(2.0 * math.pi * (u / (span * 0.58)) * waves
                  + 0.55 * np.sin(v * (2.0 * math.pi / max(pitch * 5.0, 1.0))))
    phase = (2.0 * math.pi / pitch) * (v + amp_field * warp)
    w = 0.5 + 0.5 * np.sin(phase)
    cov = np.clip((0.07 + 0.58 * l) * (0.55 + 0.9 * thickness), 0.0, 0.92)
    thr = np.cos(math.pi * cov)
    aa = 0.045 + 0.02 * min(1.0, pitch / 12.0)
    alpha = _smoothstep(thr - aa, thr + aa, w)
    base = paper.reshape(1, 1, 3) * (1.0 - shade + shade * l[..., None])
    out = base + (ink.reshape(1, 1, 3) - base) * alpha[..., None]
    return np.clip(out, 0.0, 1.0)


# --------------------------------------------------------------------------- #
# 着色器 3：halftone —— p5.riso 旋转网点半调（单色 / CMYK 叠印）
# --------------------------------------------------------------------------- #
HALFTONE_CMYK_DEFAULT = ["#00AEEF", "#FF48B0", "#FFE800", "#1A1A1A"]


def _dot_screen(density: np.ndarray, pitch: float, angle_deg: float,
                max_dot: float) -> np.ndarray:
    """旋转方格网点屏：按格子中心采样密度，输出覆盖率 0..1（带抗锯齿）。"""
    H, W = density.shape
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    th = math.radians(angle_deg)
    ca, sa = math.cos(th), math.sin(th)
    u = xs * ca + ys * sa
    v = -xs * sa + ys * ca
    iu = np.floor(u / pitch)
    iv = np.floor(v / pitch)
    cu = (iu + 0.5) * pitch
    cv = (iv + 0.5) * pitch
    px = cu * ca - cv * sa
    py = cu * sa + cv * ca
    ix = np.clip(np.rint(px).astype(np.int32), 0, W - 1)
    iy = np.clip(np.rint(py).astype(np.int32), 0, H - 1)
    d = np.clip(density[iy, ix], 0.0, 1.0)
    du = u - cu
    dv = v - cv
    dist = np.sqrt(du * du + dv * dv)
    radius = 0.5 * pitch * max_dot * 1.32 * np.sqrt(d)
    return np.clip(radius - dist + 0.5, 0.0, 1.0).astype(np.float32)


def sh_halftone(img: np.ndarray, params: dict, seed: int) -> np.ndarray:
    H, W = img.shape[:2]
    mode = _p_str(params, ("mode", "screen"), "mono").strip().lower()
    pitch = _p_float(params, ("pitch", "dot-pitch", "spacing"),
                     max(5.0, min(W, H) / 46.0), 2.0, 200.0)
    max_dot = _p_float(params, ("max-dot", "max_dot", "dot-scale"), 0.74, 0.05, 1.6)
    contrast = _p_float(params, ("contrast",), 1.0, 0.05, 8.0)
    gamma = _p_float(params, ("gamma",), 1.0, 0.1, 6.0)
    invert = _p_bool(params, ("invert",), False)
    if mode in ("mono", "single", "bw", "1bit"):
        lum = luma(img)
        l = np.clip((lum - 0.5) * contrast + 0.5, 0.0, 1.0) ** gamma
        density = l if invert else 1.0 - l
        fg = _p_color01(params, ("fg", "ink", "color"), "#121016")
        bg = _p_color01(params, ("bg", "paper"), "#F4EFE3")
        angle = _p_float(params, ("angle",), 45.0, -360.0, 360.0)
        cov = _dot_screen(density, pitch, angle, max_dot)
        out = bg.reshape(1, 1, 3) * (1.0 - cov[..., None]) + fg.reshape(1, 1, 3) * cov[..., None]
        return np.clip(out, 0.0, 1.0).astype(np.float32)
    if mode in ("cmyk", "cmy", "riso"):
        inks = _p_palette(params, ("inks", "colors", "palette"), HALFTONE_CMYK_DEFAULT, 4)
        if inks.shape[0] > 4:
            inks = inks[:4]
        elif inks.shape[0] < 4:
            raise CliError("BAD_PARAMS", "cmyk 半调需要 4 个油墨色（C/M/Y/K）")
        bg = _p_color01(params, ("bg", "paper"), "#FBFAF4")
        angle_base = _p_float(params, ("angle",), 0.0, -360.0, 360.0)
        angles = [15.0 + angle_base, 75.0 + angle_base, 0.0 + angle_base, 45.0 + angle_base]
        r, g, b = img[..., 0], img[..., 1], img[..., 2]
        k = 1.0 - np.maximum(np.maximum(r, g), b)
        denom = np.maximum(1.0 - k, 1e-4)
        c = np.where(k < 0.999, np.clip((1.0 - r - k) / denom, 0.0, 1.0), 0.0)
        m = np.where(k < 0.999, np.clip((1.0 - g - k) / denom, 0.0, 1.0), 0.0)
        y = np.where(k < 0.999, np.clip((1.0 - b - k) / denom, 0.0, 1.0), 0.0)
        dens_list = [c, m, y, k]
        out = np.broadcast_to(bg.reshape(1, 1, 3), (H, W, 3)).astype(np.float32).copy()
        for dens, ink, ang in zip(dens_list, inks[:4], angles):
            cov = _dot_screen(dens.astype(np.float32), pitch, ang, max_dot)
            # 孔版叠印：白纸 × 油墨（multiply），多色叠加处自然变深
            out = out * (1.0 - cov[..., None] * (1.0 - ink.reshape(1, 1, 3)))
        if contrast != 1.0 or gamma != 1.0:
            # 对比度 / gamma 作用于成品明暗，保持纸白
            out = np.clip(out, 0.0, 1.0)
        if invert:
            out = 1.0 - out
        return np.clip(out, 0.0, 1.0).astype(np.float32)
    raise CliError("BAD_PARAMS", f"未知 halftone mode: {mode!r}（可选 mono / cmyk）")


# --------------------------------------------------------------------------- #
# 着色器 4：dither —— Bayer 8x8 有序抖动 / Floyd-Steinberg / Atkinson 误差扩散
# --------------------------------------------------------------------------- #
BAYER8 = np.array([
    [0, 32, 8, 40, 2, 34, 10, 42],
    [48, 16, 56, 24, 50, 18, 58, 26],
    [12, 44, 4, 36, 14, 46, 6, 38],
    [60, 28, 52, 20, 62, 30, 54, 22],
    [3, 35, 11, 43, 1, 33, 9, 41],
    [51, 19, 59, 27, 49, 17, 57, 25],
    [15, 47, 7, 39, 13, 45, 5, 37],
    [63, 31, 55, 23, 61, 29, 53, 21],
], dtype=np.float32)
_BAYER_TILE = (BAYER8 + 0.5) / 64.0


def _bayer_dither_index(l: np.ndarray, n_levels: int) -> np.ndarray:
    H, W = l.shape
    tile = np.tile(_BAYER_TILE, (H // 8 + 1, W // 8 + 1))[:H, :W]
    x = l * (n_levels - 1)
    base = np.floor(x).astype(np.int32)
    frac = x - base
    idx = base + (frac > tile).astype(np.int32)
    return np.clip(idx, 0, n_levels - 1)


def _error_diffusion_levels(l: np.ndarray, n_levels: int, mode: str) -> np.ndarray:
    """对灰度 0..1 做误差扩散量化，返回 0..n_levels-1 的索引。"""
    H, W = l.shape
    nl = max(1, n_levels - 1)
    buf = [[float(v) for v in row] for row in l]
    out = [[0] * W for _ in range(H)]
    if mode == "atkinson":
        for y in range(H):
            row = buf[y]
            for x in range(W):
                old = row[x]
                q = int(old * nl + 0.5)
                if q < 0:
                    q = 0
                elif q > nl:
                    q = nl
                out[y][x] = q
                err = (old - q / nl) / 8.0
                if x + 1 < W:
                    row[x + 1] += err
                if x + 2 < W:
                    row[x + 2] += err
                if y + 1 < H:
                    nxt = buf[y + 1]
                    if x - 1 >= 0:
                        nxt[x - 1] += err
                    nxt[x] += err
                    if x + 1 < W:
                        nxt[x + 1] += err
                if y + 2 < H:
                    buf[y + 2][x] += err
    else:  # Floyd-Steinberg
        for y in range(H):
            row = buf[y]
            for x in range(W):
                old = row[x]
                q = int(old * nl + 0.5)
                if q < 0:
                    q = 0
                elif q > nl:
                    q = nl
                out[y][x] = q
                err = old - q / nl
                if x + 1 < W:
                    row[x + 1] += err * 0.4375
                if y + 1 < H:
                    nxt = buf[y + 1]
                    if x - 1 >= 0:
                        nxt[x - 1] += err * 0.1875
                    nxt[x] += err * 0.3125
                    if x + 1 < W:
                        nxt[x + 1] += err * 0.0625
    return np.array(out, dtype=np.int32)


def sh_dither(img: np.ndarray, params: dict, seed: int) -> np.ndarray:
    mode = _p_str(params, ("mode", "algorithm"), "bayer").strip().lower()
    if mode in ("floyd-steinberg", "floyd_steinberg", "fs"):
        mode = "floyd"
    if mode not in ("bayer", "floyd", "atkinson"):
        raise CliError("BAD_PARAMS", f"未知 dither mode: {mode!r}（可选 bayer / floyd / atkinson）")
    stops = _p_palette(params, ("palette", "colors"), ["#101018", "#F4EFE4"], 2)
    if stops.shape[0] > 8:
        stops = stops[:8]
    contrast = _p_float(params, ("contrast",), 1.0, 0.05, 8.0)
    gamma = _p_float(params, ("gamma",), 1.0, 0.1, 6.0)
    invert = _p_bool(params, ("invert",), False)
    l = luma(img)
    l = np.clip((l - 0.5) * contrast + 0.5, 0.0, 1.0) ** gamma
    if invert:
        l = 1.0 - l
    n_levels = stops.shape[0]
    if mode == "bayer":
        idx = _bayer_dither_index(l, n_levels)
    else:
        idx = _error_diffusion_levels(l, n_levels, mode)
    out = stops[idx]
    return np.clip(out, 0.0, 1.0).astype(np.float32)


# --------------------------------------------------------------------------- #
# 着色器 5：duotone —— 编辑部风格双色调 / 三段渐变映射
# --------------------------------------------------------------------------- #
def sh_duotone(img: np.ndarray, params: dict, seed: int) -> np.ndarray:
    shadow = _p_color01(params, ("shadow", "dark", "shadow-color"), "#261B52")
    highlight = _p_color01(params, ("highlight", "light", "highlight-color"), "#F3ECFF")
    mid_v = _p(params, ("mid", "midtone", "mid-color"), None)
    if mid_v is not None:
        try:
            mid = color01(mid_v)
        except CliError as exc:
            raise CliError("BAD_PARAMS", f"参数 mid 颜色无效: {exc.message}") from exc
        stops = np.stack([shadow, mid, highlight], axis=0)
    else:
        stops = np.stack([shadow, highlight], axis=0)
    contrast = _p_float(params, ("contrast",), 1.08, 0.05, 8.0)
    gamma = _p_float(params, ("gamma",), 1.0, 0.1, 6.0)
    invert = _p_bool(params, ("invert",), False)
    blend = _p_float(params, ("blend", "original", "amount"), 0.0, 0.0, 1.0)
    l = luma(img)
    l = np.clip((l - 0.5) * contrast + 0.5, 0.0, 1.0) ** gamma
    if invert:
        l = 1.0 - l
    out = _gradient_map(l, stops)
    if blend > 0:
        out = out * (1.0 - blend) + img * blend
    return np.clip(out, 0.0, 1.0).astype(np.float32)


# --------------------------------------------------------------------------- #
# 着色器 6：glitch-rgb —— RGB 通道错位 + 水平扫描线切片位移
# --------------------------------------------------------------------------- #
def sh_glitch_rgb(img: np.ndarray, params: dict, seed: int) -> np.ndarray:
    H, W = img.shape[:2]
    shift = _p_float(params, ("shift", "rgb-shift", "split", "channel-shift"), 6.0, -400.0, 400.0)
    shift_i = int(round(shift))
    slices = _p_int(params, ("slices", "slice-count"), max(4, H // 56))
    slices = max(0, min(400, slices))
    slice_h = _p_int(params, ("slice-height", "slice_h", "band"), max(3, H // 90))
    slice_h = max(2, min(H, slice_h))
    slice_shift = _p_float(params, ("slice-shift", "slice_shift", "displace"), 28.0, 0.0, 2000.0)
    eff_seed = _p_int(params, ("seed",), int(seed))

    r = _shift_x(img[..., 0], shift_i)
    g = img[..., 1].copy()
    b = _shift_x(img[..., 2], -shift_i)
    out = np.stack([r, g, b], axis=-1).astype(np.float32)
    if slices > 0 and slice_shift > 0:
        rng = np.random.default_rng((eff_seed * 2654435761 + 977) & 0x7FFFFFFF)
        for _ in range(slices):
            y0 = int(rng.integers(0, max(1, H)))
            h = int(rng.integers(max(2, slice_h // 2), max(3, slice_h * 2 + 1)))
            y1 = min(H, y0 + h)
            if y1 <= y0:
                continue
            dx = int(round(float(rng.uniform(-1.0, 1.0)) * slice_shift))
            if dx != 0:
                out[y0:y1] = np.roll(out[y0:y1], dx, axis=1)
        # 少量细亮故障线
        for _ in range(max(0, slices // 4)):
            yy = int(rng.integers(0, max(1, H)))
            dx = int(round(float(rng.uniform(-1.0, 1.0)) * slice_shift * 0.8))
            band = np.roll(out[yy:min(H, yy + 1)], dx, axis=1)
            out[yy:min(H, yy + 1)] = np.clip(band * 1.12 + 0.04, 0.0, 1.0)
    return np.clip(out, 0.0, 1.0).astype(np.float32)


# --------------------------------------------------------------------------- #
# 着色器 7：crt-scanlines —— 荧光 CRT 扫描线 + RGB 荫栅 + 暗角
# --------------------------------------------------------------------------- #
def sh_crt_scanlines(img: np.ndarray, params: dict, seed: int) -> np.ndarray:
    H, W = img.shape[:2]
    pitch = _p_float(params, ("pitch", "line-pitch"), 4.0, 2.0, 200.0)
    strength = _p_float(params, ("strength", "scanline"), 0.22, 0.0, 1.0)
    vignette = _p_float(params, ("vignette",), 0.32, 0.0, 1.0)
    tint_strength = _p_float(params, ("tint-strength", "tint_strength"), 0.07, 0.0, 1.0)
    tint = _p_color01(params, ("tint-color", "phosphor", "tint"), "#D8FFE6")
    mask_strength = _p_float(params, ("mask", "grille"), 0.0, 0.0, 1.0)
    ys = np.arange(H, dtype=np.float32).reshape(H, 1)
    wave = 0.5 + 0.5 * np.cos(2.0 * math.pi * ys / pitch)
    mod = 1.0 - strength * wave
    xs = np.arange(W, dtype=np.float32).reshape(1, W)
    nx = (xs / max(1.0, W - 1.0)) * 2.0 - 1.0
    ny = (ys / max(1.0, H - 1.0)) * 2.0 - 1.0
    rr = np.sqrt((nx * nx + ny * ny) / 2.0)
    vig = 1.0 - vignette * _smoothstep(0.28, 1.0, rr)
    out = img * (mod * vig)[..., None]
    if tint_strength > 0:
        ratio = tint / max(float(tint.max()), 1e-6)
        out = out * ((1.0 - tint_strength) + tint_strength * ratio.reshape(1, 1, 3))
    if mask_strength > 0:
        phases = [0.0, 2.0 * math.pi / 3.0, 4.0 * math.pi / 3.0]
        cols = np.empty((1, W, 3), dtype=np.float32)
        for ch in range(3):
            g = 0.5 + 0.5 * np.cos(2.0 * math.pi * xs / 3.0 + phases[ch])
            cols[0, :, ch] = 1.0 - mask_strength * 0.45 * g[0]
        out = out * cols
    return np.clip(out, 0.0, 1.0).astype(np.float32)


# --------------------------------------------------------------------------- #
# 着色器 8：hud-tint —— 取景器色罩 + 四角准星括号 + 可选 REC 标记
# --------------------------------------------------------------------------- #
def _find_font(kind: str = "cjk", explicit: str = "") -> str:
    cands: list[str] = []
    if explicit:
        if os.path.isfile(explicit):
            cands.append(explicit)
        else:
            cands.append(os.path.join(ROOT, "fonts", explicit))
            for ext in ("ttf", "otf", "TTF", "OTF"):
                cands.extend(sorted(glob.glob(os.path.join(ROOT, "fonts", explicit, f"*.{ext}"))))
    if kind == "cjk":
        cands += [
            os.path.join(ROOT, "fonts", "lxgw-wenkai", "LXGWWenKai-Regular.ttf"),
            os.path.join(ROOT, "fonts", "zcool-kuaile", "ZCOOLKuaiLe-Regular.ttf"),
            os.path.join(ROOT, "fonts", "misans", "MiSans-Regular.ttf"),
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        ]
    elif kind == "mono":
        cands += [
            r"C:\Windows\Fonts\consolab.ttf", r"C:\Windows\Fonts\consola.ttf",
            r"C:\Windows\Fonts\courbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/System/Library/Fonts/Menlo.ttc",
        ]
    else:
        cands += [
            r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return ""


_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def _load_font(path: str, size: int):
    size = max(6, int(size))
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


def _bracket_alpha(W: int, H: int, margin: float, size: float, width: float) -> np.ndarray:
    ss = 2
    Ws, Hs = W * ss, H * ss
    m = Image.new("L", (Ws, Hs), 0)
    d = ImageDraw.Draw(m)
    w2 = max(1, int(round(width * ss)))
    sz = max(2.0, size * ss)
    mg = max(0.0, margin * ss)
    ex = Ws - 1 - mg
    ey = Hs - 1 - mg
    corners = [
        [(mg + sz, mg), (mg, mg), (mg, mg + sz)],
        [(ex - sz, mg), (ex, mg), (ex, mg + sz)],
        [(ex, ey - sz), (ex, ey), (ex - sz, ey)],
        [(mg + sz, ey), (mg, ey), (mg, ey - sz)],
    ]
    for poly in corners:
        d.line(poly, fill=255, width=w2, joint="curve")
        # 端点圆帽
        r = w2 / 2.0
        for px, py in (poly[0], poly[-1]):
            d.ellipse([px - r, py - r, px + r, py + r], fill=255)
    small = m.resize((W, H), Image.Resampling.LANCZOS)
    return np.asarray(small, dtype=np.float32) / 255.0


def sh_hud_tint(img: np.ndarray, params: dict, seed: int) -> np.ndarray:
    H, W = img.shape[:2]
    color = _p_color01(params, ("color", "tint-color", "hud-color", "tint"), "#00E5A8")
    opacity = _p_float(params, ("opacity", "wash"), 0.18, 0.0, 1.0)
    # 半透明取景器色罩（正片叠底式染色再按比例混合）
    tinted = img * (0.30 + 0.70 * color.reshape(1, 1, 3)) + 0.03 * color.reshape(1, 1, 3)
    out = img * (1.0 - opacity) + np.clip(tinted, 0.0, 1.0) * opacity

    show_brackets = _p_bool(params, ("brackets", "reticle", "corners"), True)
    if show_brackets:
        margin_f = _p_float(params, ("margin-frac", "margin"), 0.045, 0.0, 0.45)
        size_f = _p_float(params, ("bracket-size", "bracket_size", "corner-size"), 0.10, 0.01, 0.6)
        width = _p_float(params, ("bracket-width", "bracket_width"),
                         max(2.0, min(W, H) * 0.0055), 1.0, 40.0)
        bcol = _p_color01(params, ("bracket-color", "bracket_color"), None) \
            if _p(params, ("bracket-color", "bracket_color"), None) is not None else color
        mdim = float(min(W, H))
        alpha = _bracket_alpha(W, H, margin_f * mdim, size_f * mdim, width)
        balpha = alpha * _p_float(params, ("bracket-opacity",), 0.96, 0.0, 1.0)
        out = out * (1.0 - balpha[..., None]) + bcol.reshape(1, 1, 3) * balpha[..., None]

    rec = _p_bool(params, ("rec", "show-rec"), False)
    rec_text = _p_str(params, ("rec-text", "rec_text", "label-text"), "REC")
    if rec and rec_text:
        base = Image.fromarray((np.clip(out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB").convert("RGBA")
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        fs = int(max(11, min(64, round(min(W, H) * 0.032))))
        fpath = _find_font("mono")
        font = _load_font(fpath, fs)
        margin_f = _p_float(params, ("margin-frac", "margin"), 0.045, 0.0, 0.45)
        mdim = float(min(W, H))
        mg = margin_f * mdim + max(6.0, mdim * 0.028)
        dot_col = parse_color(_p(params, ("rec-dot", "rec-dot-color"), "#FF3B4E"), allow_none=False)
        txt_col = parse_color(_p(params, ("rec-color", "rec-text-color"), "#F7FFF9"), allow_none=False)
        rr = max(3.0, fs * 0.36)
        cx, cy = mg + rr, mg + fs * 0.55
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=dot_col)
        try:
            tb = d.textbbox((0, 0), rec_text, font=font)
            th = tb[3] - tb[1]
        except Exception:
            th = fs
        d.text((mg + rr * 2.0 + fs * 0.45, mg - tb[1] + (fs - th) / 2.0), rec_text,
               font=font, fill=txt_col)
        # 右上角小点阵装饰（取景器电量感）
        if _p_bool(params, ("battery", "blink"), True):
            for k in range(3):
                bx = W - mg - (3 - k) * (fs * 0.42)
                d.rectangle([bx, mg + fs * 0.18, bx + fs * 0.30, mg + fs * 0.18 + fs * 0.42],
                            fill=txt_col[:3] + (235 if k < 2 else 110,))
        comp = Image.alpha_composite(base, ov).convert("RGB")
        out = np.asarray(comp, dtype=np.float32) / 255.0
    return np.clip(out, 0.0, 1.0).astype(np.float32)


SHADERS = {
    "thermal": sh_thermal,
    "op-wave": sh_op_wave,
    "halftone": sh_halftone,
    "dither": sh_dither,
    "duotone": sh_duotone,
    "glitch-rgb": sh_glitch_rgb,
    "crt-scanlines": sh_crt_scanlines,
    "hud-tint": sh_hud_tint,
}

_SHADER_ALIASES = {
    "opwave": "op-wave", "op_wave": "op-wave", "wave": "op-wave",
    "glitch": "glitch-rgb", "glitch_rgb": "glitch-rgb", "rgb-glitch": "glitch-rgb",
    "crt": "crt-scanlines", "crt_scanlines": "crt-scanlines", "scanlines": "crt-scanlines",
    "hud": "hud-tint", "hud_tint": "hud-tint",
    "heat": "thermal", "thermal-ir": "thermal",
    "half-tone": "halftone",
}


def _norm_shader(name) -> str:
    if name is None:
        raise CliError("BAD_ARGS", "缺少 shader")
    s = str(name).strip().lower().replace("_", "-")
    s = _SHADER_ALIASES.get(s, _SHADER_ALIASES.get(str(name).strip().lower(), s))
    if s not in SHADERS:
        raise CliError("UNKNOWN_SHADER",
                       f"未知着色器: {name!r}（可选: {', '.join(SHADER_NAMES)}）")
    return s


# --------------------------------------------------------------------------- #
# 参数 / ROI 规格 / 边框解析
# --------------------------------------------------------------------------- #
def _parse_params(value, context: str = "params", allow_file: bool = True) -> dict:
    if value is None or value == "":
        return {}
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return {}
        data = None
        if s[0] in "{[":
            try:
                data = json.loads(s)
            except json.JSONDecodeError as exc:
                raise CliError("BAD_PARAMS", f"{context} JSON 解析失败: {exc}") from exc
        elif not allow_file:
            # 安全：ROI 规格中的 params 只允许 JSON 字典或内联 JSON 字符串，
            # 绝不从 ROI 字段读取任意文件路径（文件读取仅限顶层 --rois / --params）。
            raise CliError(
                "BAD_PARAMS",
                f"{context} 仅接受 JSON 对象(字典)或内联 JSON 字符串，禁止文件路径或其它字符串",
            )
        elif os.path.isfile(s):
            try:
                with open(s, encoding="utf-8") as fh:
                    text = fh.read()
            except OSError as exc:
                raise CliError("BAD_PARAMS", f"{context} 文件读取失败: {exc}") from exc
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                raise CliError("BAD_PARAMS", f"{context} 文件 JSON 解析失败: {exc}") from exc
        else:
            # 兼容 key=value,key2=value2 形式（仅顶层 --params 允许）
            data = {}
            for pair in s.split(","):
                if "=" not in pair:
                    raise CliError("BAD_PARAMS", f"{context} 需为 JSON 对象或 key=value 列表")
                k, v = pair.split("=", 1)
                k = k.strip()
                v = v.strip()
                if not k:
                    raise CliError("BAD_PARAMS", f"{context} 含空键名")
                try:
                    data[k] = json.loads(v)
                except Exception:
                    data[k] = v
        if not isinstance(data, dict):
            raise CliError("BAD_PARAMS", f"{context} 需为 JSON 对象")
        return data
    raise CliError("BAD_PARAMS", f"{context} 类型无效")


def _load_roi_spec(value):
    if value is None or str(value).strip() == "":
        raise CliError("BAD_ARGS", "缺少 --rois")
    s = str(value).strip()
    if s[0] in "[{":
        try:
            data = json.loads(s)
        except json.JSONDecodeError as exc:
            raise CliError("BAD_ROIS", f"ROI JSON 解析失败: {exc}") from exc
    else:
        if not os.path.isfile(s):
            raise CliError("ROIS_NOT_FOUND", f"ROI 规格文件不存在: {value}")
        try:
            with open(s, encoding="utf-8-sig") as fh:
                text = fh.read()
        except OSError as exc:
            raise CliError("BAD_ROIS", f"ROI 规格文件读取失败: {exc}") from exc
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise CliError("BAD_ROIS", f"ROI 规格 JSON 解析失败: {exc}") from exc
    defaults: dict = {}
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        if "rois" in data:
            items = data["rois"]
            if not isinstance(items, list):
                raise CliError("BAD_ROIS", "rois 字段需为数组")
            defaults = {k: data[k] for k in ("border", "border-width", "label-bg") if k in data}
        elif "shader" in data:
            items = [data]
        else:
            raise CliError("BAD_ROIS", "ROI 规格需为数组，或含 rois 数组 / shader 字段的对象")
    else:
        raise CliError("BAD_ROIS", "ROI 规格需为数组或对象")
    if not items:
        raise CliError("BAD_ROIS", "ROI 列表为空")
    if len(items) > 200:
        raise CliError("BAD_ROIS", "ROI 数量超过上限 200")
    return items, defaults


def _resolve_bbox(item, W: int, H: int, idx: int = 0) -> dict:
    label = ""
    unit = None
    if isinstance(item, dict):
        if all(k in item for k in ("x", "y", "w", "h")):
            vals = [item["x"], item["y"], item["w"], item["h"]]
        elif "bbox" in item:
            vals = item["bbox"]
            if isinstance(vals, dict):
                vals = [vals.get("x"), vals.get("y"), vals.get("w"), vals.get("h")]
        else:
            raise CliError("BAD_ROI", f"ROI #{idx} 缺少 x/y/w/h（或 bbox）")
        unit = item.get("unit", item.get("coords", item.get("space")))
        if item.get("label") is not None:
            label = str(item.get("label"))
    else:
        vals = item
    if not isinstance(vals, (list, tuple)) or len(vals) != 4:
        raise CliError("BAD_ROI", f"ROI #{idx} 坐标需为 [x, y, w, h] 四个数")
    try:
        x, y, w, h = [float(v) for v in vals]
    except Exception as exc:
        raise CliError("BAD_ROI", f"ROI #{idx} 坐标含非数值: {vals!r}") from exc
    if not all(math.isfinite(v) for v in (x, y, w, h)):
        raise CliError("BAD_ROI", f"ROI #{idx} 坐标含非有限数值")
    if w <= 0 or h <= 0:
        raise CliError("BAD_ROI", f"ROI #{idx} 宽高必须大于 0（收到 w={w}, h={h}）")
    norm = None
    if unit is not None:
        us = str(unit).strip().lower()
        if us in ("px", "pixel", "pixels"):
            norm = False
        elif us in ("norm", "normalized", "fraction", "relative", "ratio", "0..1"):
            norm = True
        else:
            raise CliError("BAD_ROI", f"ROI #{idx} 未知 unit: {unit!r}")
    if norm is None:
        norm = (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 and 0.0 <= w <= 1.0 and 0.0 <= h <= 1.0)
    if norm:
        eps = 1e-4
        if x < -eps or y < -eps or x + w > 1.0 + eps or y + h > 1.0 + eps:
            raise CliError("BAD_ROI",
                           f"ROI #{idx} 归一化坐标越界（需在 0..1 且 x+w<=1, y+h<=1）: {x},{y},{w},{h}")
        fx0, fy0 = max(0.0, x), max(0.0, y)
        fx1, fy1 = min(1.0, x + w), min(1.0, y + h)
        x0 = int(round(fx0 * W))
        y0 = int(round(fy0 * H))
        x1 = int(round(fx1 * W))
        y1 = int(round(fy1 * H))
    else:
        if x < -0.5 or y < -0.5:
            raise CliError("BAD_ROI", f"ROI #{idx} 像素坐标为负: x={x}, y={y}")
        x0 = int(round(x))
        y0 = int(round(y))
        x1 = int(round(x + w))
        y1 = int(round(y + h))
        if x1 > W + 1 or y1 > H + 1:
            raise CliError("BAD_ROI",
                           f"ROI #{idx} 超出图像范围 {W}x{H}: x={x}, y={y}, w={w}, h={h}")
        x0 = max(0, min(W, x0))
        y0 = max(0, min(H, y0))
        x1 = max(0, min(W, x1))
        y1 = max(0, min(H, y1))
    if x1 <= x0 or y1 <= y0:
        raise CliError("BAD_ROI", f"ROI #{idx} 面积为 0（像素取整后为空）")
    return {"bbox": (x0, y0, x1, y1), "normalized": bool(norm), "label": label}


def _parse_border(value, default_width: float = 3.0):
    """解析边框：'#FF2E93' / '#FF2E93,3' / '#FF2E93:3' / {'color','width'} / ['#hex', 3]。"""
    if value is None or value is False:
        return None
    if isinstance(value, dict):
        color_v = value.get("color", value.get("stroke", value.get("fill", "#FFFFFF")))
        try:
            width = float(value.get("width", value.get("size", default_width)))
        except Exception as exc:
            raise CliError("BAD_BORDER", f"border.width 需为数值: {value.get('width')!r}") from exc
    elif isinstance(value, (list, tuple)):
        if len(value) == 0:
            return None
        color_v = value[0]
        try:
            width = float(value[1]) if len(value) > 1 else default_width
        except Exception as exc:
            raise CliError("BAD_BORDER", f"border 宽度需为数值: {value[1]!r}") from exc
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        color_v = "#FFFFFF"
        width = float(value)
    elif isinstance(value, str):
        s = value.strip()
        if not s or s.lower() in ("none", "false", "off", "0"):
            return None
        tokens = [t for t in re.split(r"[,;:\s]+", s) if t]
        color_v = None
        width = default_width
        for tok in tokens:
            try:
                width = float(tok)
            except ValueError:
                if color_v is None:
                    color_v = tok
                else:
                    raise CliError("BAD_BORDER", f"border 含多个颜色/无效片段: {value!r}")
        if color_v is None:
            color_v = "#FFFFFF"
    else:
        raise CliError("BAD_BORDER", f"border 类型无效: {value!r}")
    try:
        rgba = parse_color(color_v, allow_none=False)
    except CliError as exc:
        raise CliError("BAD_BORDER", f"border 颜色无效: {exc.message}") from exc
    if not math.isfinite(width) or width <= 0:
        return None
    if width > 200:
        raise CliError("BAD_BORDER", f"border 宽度过大: {width}")
    return (rgba, float(width))


# --------------------------------------------------------------------------- #
# 标注绘制 / 输入输出 / 着色器调度
# --------------------------------------------------------------------------- #
def _draw_annotations(pil_rgb: Image.Image, entries: list[dict]) -> Image.Image:
    if not entries or not any(e.get("border") or e.get("label") for e in entries):
        return pil_rgb
    W, H = pil_rgb.size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    fs = int(max(12, min(34, round(min(W, H) * 0.024))))
    font = _load_font(_find_font("cjk"), fs)
    for e in entries:
        x0, y0, x1, y1 = e["bbox"]
        border = e.get("border")
        bcol = None
        if border:
            bcol, bw = border
            draw.rectangle([x0, y0, x1 - 1, y1 - 1], outline=bcol,
                           width=max(1, int(round(bw))))
        label = e.get("label") or ""
        if label:
            bg = bcol if bcol is not None else (17, 17, 19, 255)
            bgr = (bg[0], bg[1], bg[2])
            lum = (0.2126 * bgr[0] + 0.7152 * bgr[1] + 0.0722 * bgr[2]) / 255.0
            fg = (17, 17, 19, 255) if lum > 0.58 else (250, 248, 242, 255)
            try:
                tb = draw.textbbox((0, 0), label, font=font)
            except Exception:
                tb = (0, 0, len(label) * fs, fs)
            tw_, th_ = tb[2] - tb[0], tb[3] - tb[1]
            pad_x = max(5, int(round(fs * 0.55)))
            pad_y = max(3, int(round(fs * 0.28)))
            cw, ch = tw_ + 2 * pad_x, th_ + 2 * pad_y
            lx = min(max(2, x0), max(2, W - cw - 2))
            ly = y0 - ch - 3
            if ly < 2:
                ly = min(max(2, y0 + 3), max(2, H - ch - 2))
            radius = min(ch / 2.0, fs * 0.32)
            draw.rounded_rectangle([lx, ly, lx + cw, ly + ch], radius=radius,
                                   fill=(bgr[0], bgr[1], bgr[2], 238))
            draw.text((lx + pad_x - tb[0], ly + pad_y - tb[1]), label, font=font, fill=fg)
    return Image.alpha_composite(pil_rgb.convert("RGBA"), overlay).convert("RGB")


def _load_input(path: str) -> Image.Image:
    if not path:
        raise CliError("BAD_ARGS", "缺少 --in")
    if not os.path.isfile(path):
        raise CliError("INPUT_NOT_FOUND", f"输入图像不存在: {path}")
    try:
        im = Image.open(path)
        im.load()
    except Exception as exc:
        raise CliError("BAD_INPUT", f"无法读取图像: {exc}") from exc
    try:
        if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            im = Image.alpha_composite(bg, rgba).convert("RGB")
        else:
            im = im.convert("RGB")
    except Exception as exc:
        raise CliError("BAD_INPUT", f"无法转换图像为 RGB: {exc}") from exc
    W, H = im.size
    if W < 1 or H < 1:
        raise CliError("BAD_INPUT", "输入图像尺寸为空")
    if W * H > 60_000_000:
        raise CliError("IMAGE_TOO_LARGE", f"输入图像过大: {W}x{H}")
    return im


def _run_shader(shader: str, region: np.ndarray, params: dict, seed: int) -> np.ndarray:
    fn = SHADERS[shader]
    out = fn(region.astype(np.float32), params, seed)
    out = np.asarray(out, dtype=np.float32)
    if out.shape != region.shape:
        raise CliError("SHADER_ERROR", f"{shader} 输出形状异常: {out.shape} vs {region.shape}")
    return np.clip(out, 0.0, 1.0)


def _effective_seed(params: dict, base_seed: int, context: str = "params") -> int:
    if "seed" not in params:
        return int(base_seed)
    try:
        return int(round(float(params["seed"])))
    except Exception as exc:
        raise CliError("BAD_PARAMS", f"{context}.seed 需为整数") from exc


def _write_json_file(path: str, obj: dict) -> int:
    ensure_parent(path)
    try:
        data = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        with open(path, "wb") as fh:
            fh.write(data)
    except OSError as exc:
        raise CliError("WRITE_FAILED", f"元数据写入失败: {exc}") from exc
    return len(data)


def _to_pil(arr: np.ndarray) -> Image.Image:
    return Image.fromarray((np.clip(arr, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB")


# --------------------------------------------------------------------------- #
# 子命令：apply
# --------------------------------------------------------------------------- #
def cmd_apply(args) -> dict:
    out_png(args.out)
    shader = _norm_shader(args.shader)
    params = _parse_params(args.params, "--params")
    im = _load_input(args.inp)
    arr = np.asarray(im, dtype=np.float32) / 255.0
    H, W = arr.shape[:2]
    seed = _effective_seed(params, int(args.seed), "--params")
    annotations = []
    roi_meta = None
    border = _parse_border(args.border) if args.border else None
    label = args.label or ""
    if args.roi:
        parts = [p.strip() for p in str(args.roi).split(",")]
        if len(parts) != 4:
            raise CliError("BAD_ROI", f"--roi 需为 x,y,w,h 四个数: {args.roi!r}")
        try:
            vals = [float(p) for p in parts]
        except ValueError as exc:
            raise CliError("BAD_ROI", f"--roi 含非数值: {args.roi!r}") from exc
        binfo = _resolve_bbox(vals, W, H, 0)
        x0, y0, x1, y1 = binfo["bbox"]
        crop = arr[y0:y1, x0:x1].copy()
        arr[y0:y1, x0:x1] = _run_shader(shader, crop, params, seed)
        if border or label:
            annotations.append({"bbox": (x0, y0, x1, y1), "border": border, "label": label})
        roi_meta = {
            "unit": "normalized" if binfo["normalized"] else "px",
            "bbox": {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0},
            "bbox_normalized": {"x": round(x0 / W, 4), "y": round(y0 / H, 4),
                                "w": round((x1 - x0) / W, 4), "h": round((y1 - y0) / H, 4)},
            "label": label,
            "border": ({"color": "#%02X%02X%02X" % border[0][:3], "width": border[1]}
                       if border else None),
        }
    else:
        arr = _run_shader(shader, arr, params, seed)
        if border or label:
            annotations.append({"bbox": (0, 0, W, H), "border": border, "label": label})
    pil = _draw_annotations(_to_pil(arr), annotations)
    nbytes = save_png(pil, args.out)
    meta = {
        "ok": True, "cmd": "roi_shader", "mode": "apply", "in": args.inp,
        "out": args.out, "width": W, "height": H, "shader": shader,
        "params": params, "seed": seed, "roi": roi_meta, "bytes": nbytes,
    }
    if args.meta:
        _write_json_file(args.meta, meta)
    return meta


# --------------------------------------------------------------------------- #
# 子命令：multi-roi
# --------------------------------------------------------------------------- #
def cmd_multi_roi(args) -> dict:
    out_png(args.out)
    im = _load_input(args.inp)
    arr = np.asarray(im, dtype=np.float32) / 255.0
    H, W = arr.shape[:2]
    base_seed = int(args.seed)
    items, defaults = _load_roi_spec(args.rois)
    if getattr(args, "border", "") and "border" not in defaults:
        defaults["border"] = args.border
    annotations = []
    roi_metas = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise CliError("BAD_ROIS", f"ROI #{i} 需为 JSON 对象")
        if "shader" not in item:
            raise CliError("BAD_ROIS", f"ROI #{i} 缺少 shader 字段")
        shader = _norm_shader(item.get("shader"))
        params = _parse_params(item.get("params"), f"ROI #{i} params", allow_file=False)
        binfo = _resolve_bbox(item, W, H, i)
        x0, y0, x1, y1 = binfo["bbox"]
        label_raw = item.get("label", binfo.get("label", ""))
        label = "" if label_raw is None else str(label_raw)
        eff_seed = base_seed + i * 101
        if "seed" in params:
            eff_seed = _effective_seed(params, eff_seed, f"ROI #{i} params")
        crop = arr[y0:y1, x0:x1].copy()
        arr[y0:y1, x0:x1] = _run_shader(shader, crop, params, eff_seed)
        border = _parse_border(item.get("border", defaults.get("border")))
        if border or label:
            annotations.append({"bbox": (x0, y0, x1, y1), "border": border, "label": label})
        roi_metas.append({
            "index": i,
            "label": label,
            "shader": shader,
            "params": params,
            "unit": "normalized" if binfo["normalized"] else "px",
            "bbox": {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0},
            "bbox_normalized": {"x": round(x0 / W, 4), "y": round(y0 / H, 4),
                                "w": round((x1 - x0) / W, 4), "h": round((y1 - y0) / H, 4)},
            "border": ({"color": "#%02X%02X%02X" % border[0][:3], "width": border[1]}
                       if border else None),
            "seed": eff_seed,
        })
    pil = _draw_annotations(_to_pil(arr), annotations)
    nbytes = save_png(pil, args.out)
    meta = {
        "ok": True, "cmd": "roi_shader", "mode": "multi-roi", "in": args.inp,
        "out": args.out, "width": W, "height": H, "seed": base_seed,
        "count": len(roi_metas), "rois": roi_metas, "bytes": nbytes,
    }
    if args.meta:
        _write_json_file(args.meta, meta)
    return meta


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> JsonArgumentParser:
    p = JsonArgumentParser(
        prog="roi_shader.py",
        description="artboard V2.2.3 多 ROI 像素着色器与照片后期合成器",
    )
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    a = sub.add_parser("apply", help="全局或单个 ROI 叠加一种着色器")
    a.add_argument("--in", "--input", dest="inp", required=True, help="输入图像路径")
    a.add_argument("--out", required=True, help="输出 PNG 路径")
    a.add_argument("--shader", required=True,
                   help="着色器：thermal / op-wave / halftone / dither / duotone / "
                        "glitch-rgb / crt-scanlines / hud-tint")
    a.add_argument("--params", default="", help="JSON 对象字符串、JSON 文件路径或 key=value 列表")
    a.add_argument("--roi", default="", help="可选遮罩区域 x,y,w,h（归一化 0..1 或像素）")
    a.add_argument("--border", default="", help="可选 ROI 边框，如 '#FF2E93,3'")
    a.add_argument("--label", default="", help="可选 ROI 标签")
    a.add_argument("--seed", type=int, default=42)
    a.add_argument("--meta", default="", help="可选：另存 JSON 元数据到文件")

    m = sub.add_parser("multi-roi", help="按 JSON 规格在多个 ROI 内组合多种着色器")
    m.add_argument("--in", "--input", dest="inp", required=True, help="输入图像路径")
    m.add_argument("--out", required=True, help="输出 PNG 路径")
    m.add_argument("--rois", required=True,
                   help="ROI 规格：JSON 文件路径，或内联 JSON 数组 / {\"rois\": [...]}")
    m.add_argument("--border", default="", help="可选：所有 ROI 的默认边框")
    m.add_argument("--seed", type=int, default=42)
    m.add_argument("--meta", default="", help="可选：另存 JSON 元数据到文件")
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
        if args.command == "apply":
            result = cmd_apply(args)
        elif args.command == "multi-roi":
            result = cmd_multi_roi(args)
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
