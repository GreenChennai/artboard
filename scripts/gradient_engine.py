"""artboard 感知渐变引擎 v2.2.3 —— 感知色彩空间插值 / 统一色域映射 / 跨引擎烘焙 / 图像取色与染色。

核心能力:
  generate   感知渐变生成(8 种色彩空间 · 4 种色相路线 · 5 种缓动 · 统一感知亮度)
  sample     输出 N 个采样色标(HEX / 相对亮度 Y / CIE L* / 灰度校验 HEX)
  extract    从图片横向/纵向切片中值提取渐变停靠点 + 可直接使用的 CSS
  recolor    图片天空染色(skycolor, 保原线性亮度) / 色调映射(tonal)
  presets    列出内置预设(G01–G24 升级版 + M01–M04 木东经典)

设计要点:
  * 纯 Python + numpy + PIL(仅 PNG/图像命令按需导入), 零额外色彩库依赖, 确定性输出。
  * 所有命令向 stdout 输出单行 UTF-8 JSON(出错时同样输出合法 JSON 并以非零码退出)。
  * 精确用户色标(t == stop.pos)绕过色域映射与统一亮度求解, 品牌 HEX 端点永不漂移。
  * 统一输出烘焙后的 sRGB 密集色标, 保证 Chromium / Kiln / SVG / PNG 渲染一致。

用法示例:
  python scripts/gradient_engine.py generate --stops "#9383CA,#F6E9BF" --space lch --route short --format css
  python scripts/gradient_engine.py generate --stops "#0D1016FF,#0D101600" --shape linear --format png --out fade.png
  python scripts/gradient_engine.py sample --stops "#9383CA,#F6E9BF" --space oklch --route long --samples 8
  python scripts/gradient_engine.py extract --in cover.png --stops-count 5 --space oklch
  python scripts/gradient_engine.py recolor --in photo.png --stops "#9383CA,#F6E9BF" --mode skycolor --out sky.png
  python scripts/gradient_engine.py presets
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import os
import re
import sys
from pathlib import Path

__all__ = [
    "VERSION",
    "SPACES",
    "ROUTES",
    "EASINGS",
    "SHAPES",
    "PRESETS",
    "CliError",
    "parse_color",
    "parse_stops",
    "GradientSampler",
    "sample_gradient",
    "generate_artifact",
    "paired_text_tokens",
    "gamut_map_srgb",
    "uniform_lightness_sample",
    "build_css",
    "build_svg",
    "render_png_bytes",
    "extract_gradient",
    "extract_gradient_from_array",
    "extract_image_gradient",
    "recolor_image",
    "recolor_rgba",
]

VERSION = "2.2.3"

SPACES = ("oklch", "lch", "lchuv", "okhsl", "okhsv", "hsl", "hsv", "srgb")
ROUTES = ("short", "long", "increasing", "decreasing")
EASINGS = ("none", "linear", "smoothstep", "smootherstep", "ease-in", "ease-out")
SHAPES = ("linear", "radial", "conic", "mesh")

# ---------------------------------------------------------------------------
# 数学与通用工具
# ---------------------------------------------------------------------------

_DEG = math.pi / 180.0
_EPSILON = 216.0 / 24389.0          # CIE Lab 线性段阈值 (6/29)^3
_KAPPA = 24389.0 / 27.0             # CIE Lab 斜率 903.296...
_D50 = (0.9642956764295677, 1.0, 0.8251046025104602)

# Culori 4.0.2 同源 sRGB <-> XYZ65 / XYZ50 矩阵(与 mudong-gradient 视觉一致)
_M_SRGB_TO_XYZ65 = (
    (0.4123907992659593, 0.357584339383878, 0.1804807884018343),
    (0.2126390058715102, 0.715168678767756, 0.0721923153607337),
    (0.0193308187155918, 0.119194779794626, 0.9505321522496607),
)
_M_XYZ65_TO_SRGB = (
    (3.2409699419045226, -1.537383177570094, -0.4986107602930034),
    (-0.9692436362808796, 1.8759675015077204, 0.0415550574071756),
    (0.0556300796969936, -0.2039769588889765, 1.0569715142428784),
)
# 线性 sRGB <-> XYZ50 直接矩阵(Culori LCH/LCHuv 路径使用)
_M_LRGB_TO_XYZ50 = (
    (0.436065742824811, 0.3851514688337912, 0.14307845442264197),
    (0.22249319175623702, 0.7168870538238823, 0.06061979053616537),
    (0.013923904500943465, 0.09708128566574634, 0.7140993584005155),
)
_M_XYZ50_TO_LRGB = (
    (3.1341359569958707, -1.6173863321612538, -0.4906619460083532),
    (-0.978795502912089, 1.916254567259524, 0.03344273116131949),
    (0.07195537988411677, -0.2289768264158322, 1.405386058324125),
)
_M_BRADFORD = (
    (1.0479298208405488, 0.0229467933410191, -0.0501922295431356),
    (0.0296278156881593, 0.990434484573249, -0.0170738250293851),
    (-0.0092430581525912, 0.0150551448965779, 0.7518742899580008),
)
_M_BRADFORD_INV = (
    (0.9554734527042182, -0.0230985368742614, 0.0632593086610217),
    (-0.0283697069632081, 1.0099954580058226, 0.021041398966943),
    (0.0123140016883199, -0.0205076964334779, 1.3303659366080753),
)

CHANNELS = {
    "lch": ("l", "c"),
    "oklch": ("l", "c"),
    "lchuv": ("l", "c"),
    "hsv": ("s", "v"),
    "hsl": ("s", "l"),
    "okhsv": ("s", "v"),
    "okhsl": ("s", "l"),
}


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def clamp01(value: float) -> float:
    return clamp(value, 0.0, 1.0)


def mod360(value: float) -> float:
    return ((value % 360.0) + 360.0) % 360.0


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def js_round(value: float) -> int:
    """等价于 JavaScript Math.round(四舍五入 .5 向 +∞)。"""
    return int(math.floor(value + 0.5))


def byte_from_unit(value: float) -> int:
    # 参考实现: Math.round(clamp01(value) * 255 + 1e-9)
    return js_round(clamp01(value) * 255.0 + 1e-9)


def format_num(value: float) -> str:
    """等价于 String(Number(value.toFixed(8)))。"""
    s = f"{float(value):.8f}".rstrip("0").rstrip(".")
    if s in ("", "-0"):
        return "0"
    return s


def _truthy(value) -> bool:
    """模拟 JS 真值(排除 None / 0 / NaN)。"""
    if value is None:
        return False
    if isinstance(value, float) and math.isnan(value):
        return False
    return value != 0


def _finite_num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _mat3(m, v):
    return [
        m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
        m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
        m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
    ]


def _ch(color: dict, key: str, default: float = 0.0) -> float:
    value = color.get(key, default)
    return default if value is None else value


def _hue_or_none(value):
    return float(value) if _finite_num(value) else None


# ---------------------------------------------------------------------------
# sRGB 传递函数与颜色空间转换(与 Culori 4.0.2 精确同源)
# ---------------------------------------------------------------------------

def decode_srgb(value: float) -> float:
    t = abs(value)
    if t <= 0.04045:
        return value / 12.92
    return (1.0 if value >= 0 else -1.0) * (((t + 0.055) / 1.055) ** 2.4)


def encode_srgb(value: float) -> float:
    t = abs(value)
    if t > 0.0031308:
        return (1.0 if value >= 0 else -1.0) * (1.055 * (t ** (1.0 / 2.4)) - 0.055)
    return value * 12.92


def linear_y(lin) -> float:
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def relative_luminance_rgb(rgb) -> float:
    lin = [decode_srgb(max(0.0, min(255.0, float(v))) / 255.0) for v in rgb[:3]]
    return linear_y(lin)


def lightness_from_y(y: float) -> float:
    if y > _EPSILON:
        return 116.0 * math.cbrt(y) - 16.0
    return y * _KAPPA


def y_from_lightness(lstar: float) -> float:
    if lstar > 8.0:
        return ((lstar + 16.0) / 116.0) ** 3
    return lstar / _KAPPA


def wcag_contrast(rgb_a, rgb_b) -> float:
    ya = relative_luminance_rgb(rgb_a)
    yb = relative_luminance_rgb(rgb_b)
    hi, lo = max(ya, yb), min(ya, yb)
    return (hi + 0.05) / (lo + 0.05)


# -- linear / encoded sRGB -> XYZ --

def rgb_unit_to_xyz65(color: dict) -> dict:
    lin = [decode_srgb(_ch(color, k)) for k in ("r", "g", "b")]
    x, y, z = _mat3(_M_SRGB_TO_XYZ65, lin)
    return {"mode": "xyz65", "x": x, "y": y, "z": z}


def xyz65_to_linear_rgb(color: dict):
    return _mat3(_M_XYZ65_TO_SRGB, [float(color.get("x", 0.0)), float(color.get("y", 0.0)), float(color.get("z", 0.0))])


def linear_rgb_to_rgb_unit(lin, mode: str = "rgb") -> dict:
    return {"mode": mode, "r": encode_srgb(lin[0]), "g": encode_srgb(lin[1]), "b": encode_srgb(lin[2])}


def rgb_unit_to_xyz50(color: dict) -> dict:
    lin = [decode_srgb(_ch(color, k)) for k in ("r", "g", "b")]
    x, y, z = _mat3(_M_LRGB_TO_XYZ50, lin)
    return {"mode": "xyz50", "x": x, "y": y, "z": z}


def xyz50_to_linear_rgb(color: dict):
    return _mat3(_M_XYZ50_TO_LRGB, [float(color.get("x", 0.0)), float(color.get("y", 0.0)), float(color.get("z", 0.0))])


def xyz50_to_rgb_unit(color: dict) -> dict:
    lin = xyz50_to_linear_rgb(color)
    return {"mode": "rgb", "r": encode_srgb(lin[0]), "g": encode_srgb(lin[1]), "b": encode_srgb(lin[2])}


def xyz50_to_xyz65(color: dict) -> dict:
    return {"mode": "xyz65", **dict(zip(("x", "y", "z"), _mat3(_M_BRADFORD_INV, [color["x"], color["y"], color["z"]])))}


def xyz65_to_xyz50(color: dict) -> dict:
    return {"mode": "xyz50", **dict(zip(("x", "y", "z"), _mat3(_M_BRADFORD, [color["x"], color["y"], color["z"]])))}


# -- CIE Lab / LCH D50 --

def _lab_f(t: float) -> float:
    if t > _EPSILON:
        return math.cbrt(t)
    return (_KAPPA * t + 16.0) / 116.0


def _lab_f_inv(t: float) -> float:
    t3 = t * t * t
    if t3 > _EPSILON:
        return t3
    return (116.0 * t - 16.0) / _KAPPA


def xyz50_to_lab(color: dict) -> dict:
    fx = _lab_f(color.get("x", 0.0) / _D50[0])
    fy = _lab_f(color.get("y", 0.0) / _D50[1])
    fz = _lab_f(color.get("z", 0.0) / _D50[2])
    return {"mode": "lab", "l": 116.0 * fy - 16.0, "a": 500.0 * (fx - fy), "b": 200.0 * (fy - fz)}


def lab_to_xyz50(color: dict) -> dict:
    l = float(color.get("l", 0.0))
    a = float(color.get("a", 0.0))
    b = float(color.get("b", 0.0))
    fy = (l + 16.0) / 116.0
    fx = a / 500.0 + fy
    fz = fy - b / 200.0
    return {
        "mode": "xyz50",
        "x": _lab_f_inv(fx) * _D50[0],
        "y": _lab_f_inv(fy) * _D50[1],
        "z": _lab_f_inv(fz) * _D50[2],
    }


def lab_to_lch(color: dict, mode: str = "lch") -> dict:
    l = color.get("l", 0.0)
    a = color.get("a", 0.0) or 0.0
    b = color.get("b", 0.0) or 0.0
    c = math.hypot(a, b)
    out = {"mode": mode, "l": l, "c": c}
    if c:
        out["h"] = mod360(math.degrees(math.atan2(b, a)))
    return out


def lch_to_lab(color: dict, mode: str = "lab") -> dict:
    h = color.get("h")
    h = 0.0 if h is None else float(h)
    c = color.get("c", 0.0) or 0.0
    l = color.get("l", 0.0) or 0.0
    return {
        "mode": mode,
        "l": l,
        "a": c * math.cos(h * _DEG) if c else 0.0,
        "b": c * math.sin(h * _DEG) if c else 0.0,
    }


def rgb_unit_to_lab(color: dict) -> dict:
    return xyz50_to_lab(rgb_unit_to_xyz50(color))


def rgb_unit_to_lch(color: dict) -> dict:
    # 精确中性灰保护: r === g === b 时 a=b=0
    if _ch(color, "r") == _ch(color, "g") == _ch(color, "b"):
        return lab_to_lch({"mode": "lab", "l": xyz50_to_lab(rgb_unit_to_xyz50(color))["l"], "a": 0.0, "b": 0.0})
    return lab_to_lch(rgb_unit_to_lab(color))


def lch_to_rgb_unit(color: dict) -> dict:
    return xyz50_to_rgb_unit(lab_to_xyz50(lch_to_lab(color)))


# -- CIE Luv / LCHuv D50 --

def _luv_prime(x: float, y: float, z: float):
    denom = x + 15.0 * y + 3.0 * z
    return 4.0 * x / denom, 9.0 * y / denom


_LUV_UN = 4.0 * _D50[0] / (_D50[0] + 15.0 * _D50[1] + 3.0 * _D50[2])
_LUV_VN = 9.0 * _D50[1] / (_D50[0] + 15.0 * _D50[1] + 3.0 * _D50[2])


def xyz50_to_luv(color: dict) -> dict:
    x = color.get("x", 0.0) or 0.0
    y = color.get("y", 0.0) or 0.0
    z = color.get("z", 0.0) or 0.0
    l = 116.0 * math.cbrt(y / _D50[1]) - 16.0 if (y / _D50[1]) > _EPSILON else _KAPPA * (y / _D50[1])
    denom = x + 15.0 * y + 3.0 * z
    if denom == 0 or not math.isfinite(denom):
        return {"mode": "luv", "l": 0.0, "u": 0.0, "v": 0.0}
    up, vp = 4.0 * x / denom, 9.0 * y / denom
    return {
        "mode": "luv",
        "l": l,
        "u": 13.0 * l * (up - _LUV_UN),
        "v": 13.0 * l * (vp - _LUV_VN),
    }


def luv_to_xyz50(color: dict) -> dict:
    l = color.get("l", 0.0) or 0.0
    if l == 0:
        return {"mode": "xyz50", "x": 0.0, "y": 0.0, "z": 0.0}
    u = color.get("u", 0.0) or 0.0
    v = color.get("v", 0.0) or 0.0
    up = u / (13.0 * l) + _LUV_UN
    vp = v / (13.0 * l) + _LUV_VN
    y = _D50[1] * (l / _KAPPA if l <= 8.0 else ((l + 16.0) / 116.0) ** 3)
    if vp == 0:
        return {"mode": "xyz50", "x": 0.0, "y": y, "z": 0.0}
    x = y * (9.0 * up) / (4.0 * vp)
    z = y * (12.0 - 3.0 * up - 20.0 * vp) / (4.0 * vp)
    return {"mode": "xyz50", "x": x, "y": y, "z": z}


def luv_to_lchuv(color: dict) -> dict:
    l = color.get("l", 0.0) or 0.0
    u = color.get("u", 0.0) or 0.0
    v = color.get("v", 0.0) or 0.0
    c = math.hypot(u, v)
    out = {"mode": "lchuv", "l": l, "c": c}
    if c:
        out["h"] = mod360(math.degrees(math.atan2(v, u)))
    return out


def lchuv_to_luv(color: dict) -> dict:
    h = color.get("h")
    h = 0.0 if h is None else float(h)
    c = color.get("c", 0.0) or 0.0
    l = color.get("l", 0.0) or 0.0
    return {
        "mode": "luv",
        "l": l,
        "u": c * math.cos(h * _DEG) if c else 0.0,
        "v": c * math.sin(h * _DEG) if c else 0.0,
    }


def rgb_unit_to_lchuv(color: dict) -> dict:
    return luv_to_lchuv(xyz50_to_luv(rgb_unit_to_xyz50(color)))


def lchuv_to_rgb_unit(color: dict) -> dict:
    return xyz50_to_rgb_unit(luv_to_xyz50(lchuv_to_luv(color)))


# -- OKLab / OKLCH (Culori 4.0.2 精确常量) --

def linear_to_oklab(lin) -> dict:
    r, g, b = lin[0], lin[1], lin[2]
    l_ = math.cbrt(0.412221469470763 * r + 0.5363325372617348 * g + 0.0514459932675022 * b)
    m_ = math.cbrt(0.2119034958178252 * r + 0.6806995506452344 * g + 0.1073969535369406 * b)
    s_ = math.cbrt(0.0883024591900564 * r + 0.2817188391361215 * g + 0.6299787016738222 * b)
    return {
        "mode": "oklab",
        "l": 0.210454268309314 * l_ + 0.7936177747023054 * m_ - 0.0040720430116193 * s_,
        "a": 1.9779985324311684 * l_ - 2.42859224204858 * m_ + 0.450593709617411 * s_,
        "b": 0.0259040424655478 * l_ + 0.7827717124575296 * m_ - 0.8086757549230774 * s_,
    }


def oklab_to_linear(color: dict):
    l = float(color.get("l", 0.0) or 0.0)
    a = float(color.get("a", 0.0) or 0.0)
    b = float(color.get("b", 0.0) or 0.0)
    l_ = (l + 0.3963377773761749 * a + 0.2158037573099136 * b) ** 3
    m_ = (l - 0.1055613458156586 * a - 0.0638541728258133 * b) ** 3
    s_ = (l - 0.0894841775298119 * a - 1.2914855480194092 * b) ** 3
    return [
        4.076741636075957 * l_ - 3.3077115392580616 * m_ + 0.2309699031821044 * s_,
        -1.2684379732850317 * l_ + 2.6097573492876887 * m_ - 0.3413193760026573 * s_,
        -0.0041960761386756 * l_ - 0.7034186179359362 * m_ + 1.7076146940746117 * s_,
    ]


def rgb_unit_to_oklab(color: dict) -> dict:
    lin = [decode_srgb(_ch(color, k)) for k in ("r", "g", "b")]
    lab = linear_to_oklab(lin)
    if _ch(color, "r") == _ch(color, "g") == _ch(color, "b"):
        lab["a"] = 0.0
        lab["b"] = 0.0
    return lab


def oklab_to_oklch(color: dict) -> dict:
    l = color.get("l", 0.0) or 0.0
    a = color.get("a", 0.0) or 0.0
    b = color.get("b", 0.0) or 0.0
    c = math.hypot(a, b)
    out = {"mode": "oklch", "l": l, "c": c}
    if c:
        out["h"] = mod360(math.degrees(math.atan2(b, a)))
    return out


def oklch_to_oklab(color: dict) -> dict:
    h = color.get("h")
    h = 0.0 if h is None else float(h)
    c = color.get("c", 0.0) or 0.0
    l = color.get("l", 0.0) or 0.0
    return {
        "mode": "oklab",
        "l": l,
        "a": c * math.cos(h * _DEG) if c else 0.0,
        "b": c * math.sin(h * _DEG) if c else 0.0,
    }


def rgb_unit_to_oklch(color: dict) -> dict:
    return oklab_to_oklch(rgb_unit_to_oklab(color))


def oklch_to_rgb_unit(color: dict) -> dict:
    return linear_rgb_to_rgb_unit(oklab_to_linear(oklch_to_oklab(color)))


# -- HSL / HSV --

def rgb_unit_to_hsl(color: dict) -> dict:
    r, g, b = _ch(color, "r"), _ch(color, "g"), _ch(color, "b")
    mx, mn = max(r, g, b), min(r, g, b)
    d = mx - mn
    out = {
        "mode": "hsl",
        "s": 0.0 if mx == mn else d / (1.0 - abs(mx + mn - 1.0)),
        "l": 0.5 * (mx + mn),
    }
    if d != 0:
        if mx == r:
            h = (g - b) / d + (6.0 if g < b else 0.0)
        elif mx == g:
            h = (b - r) / d + 2.0
        else:
            h = (r - g) / d + 4.0
        out["h"] = h * 60.0
    return out


def hsl_to_rgb_unit(color: dict) -> dict:
    h = mod360(float(color.get("h", 0.0) or 0.0))
    s = color.get("s", 0.0) or 0.0
    l = color.get("l", 0.0) or 0.0
    n = l + s * (l if l < 0.5 else 1.0 - l)
    a = n - (n - l) * 2.0 * abs((h / 60.0) % 2.0 - 1.0)
    idx = int(math.floor(h / 60.0))
    if idx == 0:
        r, g, b = n, a, 2.0 * l - n
    elif idx == 1:
        r, g, b = a, n, 2.0 * l - n
    elif idx == 2:
        r, g, b = 2.0 * l - n, n, a
    elif idx == 3:
        r, g, b = 2.0 * l - n, a, n
    elif idx == 4:
        r, g, b = a, 2.0 * l - n, n
    elif idx == 5:
        r, g, b = n, 2.0 * l - n, a
    else:
        r = g = b = 2.0 * l - n
    return {"mode": "rgb", "r": r, "g": g, "b": b}


def rgb_unit_to_hsv(color: dict) -> dict:
    r, g, b = _ch(color, "r"), _ch(color, "g"), _ch(color, "b")
    mx, mn = max(r, g, b), min(r, g, b)
    d = mx - mn
    out = {"mode": "hsv", "s": 0.0 if mx == 0 else 1.0 - mn / mx, "v": mx}
    if d != 0:
        if mx == r:
            h = (g - b) / d + (6.0 if g < b else 0.0)
        elif mx == g:
            h = (b - r) / d + 2.0
        else:
            h = (r - g) / d + 4.0
        out["h"] = h * 60.0
    return out


def hsv_to_rgb_unit(color: dict) -> dict:
    h = mod360(float(color.get("h", 0.0) or 0.0))
    s = color.get("s", 0.0) or 0.0
    v = color.get("v", 0.0) or 0.0
    n = abs((h / 60.0) % 2.0 - 1.0)
    idx = int(math.floor(h / 60.0))
    if idx == 0:
        r, g, b = v, v * (1.0 - s * n), v * (1.0 - s)
    elif idx == 1:
        r, g, b = v * (1.0 - s * n), v, v * (1.0 - s)
    elif idx == 2:
        r, g, b = v * (1.0 - s), v, v * (1.0 - s * n)
    elif idx == 3:
        r, g, b = v * (1.0 - s), v * (1.0 - s * n), v
    elif idx == 4:
        r, g, b = v * (1.0 - s * n), v * (1.0 - s), v
    elif idx == 5:
        r, g, b = v, v * (1.0 - s), v * (1.0 - s * n)
    else:
        r = g = b = v * (1.0 - s)
    return {"mode": "rgb", "r": r, "g": g, "b": b}


# -- OKHSL / OKHSV (Björn Ottosson 精确公式, 与 Culori 4.0.2 同源) --

def _toe(x: float) -> float:
    k1 = 0.206
    k2 = 0.03
    k3 = (1.0 + k1) / (1.0 + k2)
    t = k3 * x - k1
    return 0.5 * (t + math.sqrt(t * t + 4.0 * k2 * k3 * x))


def _toe_inv(x: float) -> float:
    k1 = 0.206
    k2 = 0.03
    k3 = (1.0 + k1) / (1.0 + k2)
    return (x * x + k1 * x) / (k3 * (x + k2))


def _compute_max_saturation(a: float, b: float) -> float:
    if -1.88170328 * a - 0.80936493 * b > 1.0:
        k0, k1, k2, k3, k4 = 1.19086277, 1.76576728, 0.59662641, 0.75515197, 0.56771245
        wl, wm, ws = 4.0767416621, -3.3077115913, 0.2309699292
    elif 1.81444104 * a - 1.19445276 * b > 1.0:
        k0, k1, k2, k3, k4 = 0.73956515, -0.45954404, 0.08285427, 0.12541070, 0.14503204
        wl, wm, ws = -1.2684380046, 2.6097574011, -0.3413193965
    else:
        k0, k1, k2, k3, k4 = 1.35733652, -0.00915799, -1.15130210, -0.50559606, 0.00692167
        wl, wm, ws = -0.0041960863, -0.7034186147, 1.7076147010
    s = k0 + k1 * a + k2 * b + k3 * a * a + k4 * a * b
    k_l = 0.3963377774 * a + 0.2158037573 * b
    k_m = -0.1055613458 * a - 0.0638541728 * b
    k_s = -0.0894841775 * a - 1.2914855480 * b
    l_ = 1.0 + s * k_l
    m_ = 1.0 + s * k_m
    s_ = 1.0 + s * k_s
    l = l_ * l_ * l_
    m = m_ * m_ * m_
    sv = s_ * s_ * s_
    l_ds = 3.0 * k_l * l_ * l_
    m_ds = 3.0 * k_m * m_ * m_
    s_ds = 3.0 * k_s * s_ * s_
    l_ds2 = 6.0 * k_l * k_l * l_
    m_ds2 = 6.0 * k_m * k_m * m_
    s_ds2 = 6.0 * k_s * k_s * s_
    f = wl * l + wm * m + ws * sv
    f1 = wl * l_ds + wm * m_ds + ws * s_ds
    f2 = wl * l_ds2 + wm * m_ds2 + ws * s_ds2
    denom = f1 * f1 - 0.5 * f * f2
    if denom != 0:
        s = s - f * f1 / denom
    return s


def _find_cusp(a: float, b: float):
    s_cusp = _compute_max_saturation(a, b)
    rgb = oklab_to_linear({"l": 1.0, "a": s_cusp * a, "b": s_cusp * b})
    mx = max(rgb[0], rgb[1], rgb[2])
    l_cusp = math.cbrt(1.0 / mx) if mx != 0 else 0.0
    c_cusp = l_cusp * s_cusp
    return l_cusp, c_cusp


def _find_gamut_intersection(a: float, b: float, L1: float, C1: float, L0: float, cusp=None) -> float:
    if cusp is None:
        cusp = _find_cusp(a, b)
    lc, cc = cusp
    if (L1 - L0) * cc - (lc - L0) * C1 <= 0.0:
        t = cc * L0 / (C1 * lc + cc * (L0 - L1))
    else:
        t = cc * (L0 - 1.0) / (C1 * (lc - 1.0) + cc * (L0 - L1))
        # 上半区一步 Halley 迭代(与 Culori/Ottosson 参考实现一致)
        di = L1 - L0
        lC = C1
        k_l = 0.3963377774 * a + 0.2158037573 * b
        k_m = -0.1055613458 * a - 0.0638541728 * b
        k_s = -0.0894841775 * a - 1.2914855480 * b
        d_l = di + lC * k_l
        d_m = di + lC * k_m
        d_s = di + lC * k_s
        L_t = L0 * (1.0 - t) + t * L1
        C_t = t * C1
        l_ = L_t + C_t * k_l
        m_ = L_t + C_t * k_m
        s_ = L_t + C_t * k_s
        l = l_ * l_ * l_
        m = m_ * m_ * m_
        sv = s_ * s_ * s_
        dl = 3.0 * d_l * l_ * l_
        dm = 3.0 * d_m * m_ * m_
        ds = 3.0 * d_s * s_ * s_
        ddl = 6.0 * d_l * d_l * l_
        ddm = 6.0 * d_m * d_m * m_
        dds = 6.0 * d_s * d_s * s_
        # red
        fr = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * sv - 1.0
        fr1 = 4.0767416621 * dl - 3.3077115913 * dm + 0.2309699292 * ds
        fr2 = 4.0767416621 * ddl - 3.3077115913 * ddm + 0.2309699292 * dds
        ur = fr1 / (fr1 * fr1 - 0.5 * fr * fr2) if (fr1 * fr1 - 0.5 * fr * fr2) != 0 else 0.0
        er = -fr * ur
        # green
        fg = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * sv - 1.0
        fg1 = -1.2684380046 * dl + 2.6097574011 * dm - 0.3413193965 * ds
        fg2 = -1.2684380046 * ddl + 2.6097574011 * ddm - 0.3413193965 * dds
        ug = fg1 / (fg1 * fg1 - 0.5 * fg * fg2) if (fg1 * fg1 - 0.5 * fg * fg2) != 0 else 0.0
        eg = -fg * ug
        # blue
        fb = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * sv - 1.0
        fb1 = -0.0041960863 * dl - 0.7034186147 * dm + 1.7076147010 * ds
        fb2 = -0.0041960863 * ddl - 0.7034186147 * ddm + 1.7076147010 * dds
        ub = fb1 / (fb1 * fb1 - 0.5 * fb * fb2) if (fb1 * fb1 - 0.5 * fb * fb2) != 0 else 0.0
        eb = -fb * ub
        er = er if ur >= 0 else 1e6
        eg = eg if ug >= 0 else 1e6
        eb = eb if ub >= 0 else 1e6
        t += min(er, eg, eb)
    return t


def _get_st(a: float, b: float, cusp=None):
    if cusp is None:
        cusp = _find_cusp(a, b)
    lc, cc = cusp
    return cc / lc, cc / (1.0 - lc)


def _get_cs(L: float, a: float, b: float):
    """返回 (C_0, C_mid, C_max), 对应 Ottosson get_Cs。"""
    cusp = _find_cusp(a, b)
    cmax = _find_gamut_intersection(a, b, L, 1.0, L, cusp)
    s_max, t_max = _get_st(a, b, cusp)
    f = 0.11516993 + 1.0 / (
        7.4477897 + 4.1590124 * b + a * (
            -2.19557347 + 1.75198401 * b + a * (
                -2.13704948 - 10.02301043 * b + a * (
                    -4.24894561 + 5.38770819 * b + 4.69891013 * a
                )
            )
        )
    )
    i = 0.11239642 + 1.0 / (
        1.6132032 - 0.68124379 * b + a * (
            0.40370612 + 0.90148123 * b + a * (
                -0.27087943 + 0.6122399 * b + a * (
                    0.00299215 - 0.45399568 * b - 0.14661872 * a
                )
            )
        )
    )
    denom = min(L * s_max, (1.0 - L) * t_max)
    if denom == 0.0:
        # 与 JS 数值语义一致: 0/0 -> NaN, 正数/0 -> Infinity
        l = float("nan") if cmax == 0.0 else math.copysign(float("inf"), cmax)
    else:
        l = cmax / denom
    m = L * f
    u = (1.0 - L) * i
    s = 0.9 * l * math.sqrt(math.sqrt(1.0 / (1.0 / (m ** 4) + 1.0 / (u ** 4))))
    m = L * 0.4
    u = (1.0 - L) * 0.8
    c0 = math.sqrt(1.0 / (1.0 / (m * m) + 1.0 / (u * u)))
    return c0, s, cmax


def okhsl_from_oklab(color: dict) -> dict:
    L = float(color.get("l", 0.0) or 0.0)
    a = float(color.get("a", 0.0) or 0.0)
    b = float(color.get("b", 0.0) or 0.0)
    out = {"mode": "okhsl", "l": _toe(L)}
    C = math.hypot(a, b)
    if C == 0 or not math.isfinite(C):
        out["s"] = 0.0
        return out
    c0, cmid, cmax = _get_cs(L, a / C, b / C)
    if C < cmid:
        u = 0.0
        s0 = 0.8 * c0
        hh = 1.0 - s0 / cmid
        m = (C - u) / (s0 + hh * (C - u)) * 0.8
    else:
        u = cmid
        s0 = 0.2 * cmid * cmid * 1.25 * 1.25 / c0
        hh = 1.0 - s0 / (cmax - cmid)
        m = 0.8 + 0.2 * ((C - u) / (s0 + hh * (C - u)))
    out["s"] = m
    if _truthy(m):
        out["h"] = mod360(math.degrees(math.atan2(b, a)))
    return out


def okhsl_to_oklab(color: dict) -> dict:
    h = float(color.get("h", 0.0) or 0.0)
    s = float(color.get("s", 0.0) or 0.0)
    l_in = float(color.get("l", 0.0) or 0.0)
    out = {"mode": "oklab", "l": _toe_inv(l_in), "a": 0.0, "b": 0.0}
    if s == 0 or l_in == 1.0:
        return out
    aa = math.cos(h * _DEG)
    bb = math.sin(h * _DEG)
    c0, cmid, cmax = _get_cs(out["l"], aa, bb)
    if s < 0.8:
        u = 1.25 * s
        s0 = 0.0
        hh = 0.8 * c0
        cc = 1.0 - hh / cmid
    else:
        u = 5.0 * (s - 0.8)
        s0 = cmid
        hh = 0.2 * cmid * cmid * 1.25 * 1.25 / c0
        cc = 1.0 - hh / (cmax - cmid)
    ch = s0 + u * hh / (1.0 - cc * u)
    out["a"] = ch * aa
    out["b"] = ch * bb
    return out


def okhsv_from_oklab(color: dict) -> dict:
    L = float(color.get("l", 0.0) or 0.0)
    a = float(color.get("a", 0.0) or 0.0)
    b = float(color.get("b", 0.0) or 0.0)
    C = math.hypot(a, b)
    if C == 0 or not math.isfinite(C):
        return {"mode": "okhsv", "s": 0.0, "v": _toe(L)}
    a_ = a / C
    b_ = b / C
    s_max, t_max = _get_st(a_, b_)
    s0 = 0.5
    u = 1.0 - s0 / s_max
    s = t_max / (C + L * t_max)
    h_var = s * L
    c_var = s * C
    b_var = _toe_inv(h_var)
    M = c_var * b_var / h_var
    g = oklab_to_linear({"l": b_var, "a": a_ * M, "b": b_ * M})
    mx = max(g[0], g[1], g[2], 0.0)
    z = math.cbrt(1.0 / mx) if mx != 0 else float("nan")
    L_scaled = L / z
    C_scaled = C / z * _toe(L_scaled) / L_scaled if L_scaled != 0 else float("nan")
    L_toe = _toe(L_scaled)
    sv = C_scaled
    if _truthy(C_scaled):
        sv = (s0 + t_max) * c_var / (t_max * s0 + t_max * u * c_var)
    vv = L_toe / h_var if _truthy(L_toe) else 0.0
    out = {"mode": "okhsv", "s": sv, "v": vv}
    if _truthy(sv):
        out["h"] = mod360(math.degrees(math.atan2(b, a)))
    return out


def okhsv_to_oklab(color: dict) -> dict:
    h = float(color.get("h", 0.0) or 0.0)
    s_in = float(color.get("s", 0.0) or 0.0)
    v_in = float(color.get("v", 0.0) or 0.0)
    if s_in == 0:
        return {"mode": "oklab", "l": _toe_inv(v_in), "a": 0.0, "b": 0.0}
    aa = math.cos(h * _DEG)
    bb = math.sin(h * _DEG)
    s_max, t_max = _get_st(aa, bb)
    s0 = 0.5
    u = 1.0 - s0 / s_max
    denom = s0 + t_max - t_max * u * s_in
    L_v = 1.0 - s_in * s0 / denom
    C_v = s_in * t_max * s0 / denom
    b_var = _toe_inv(L_v)
    M = C_v * b_var / L_v if L_v != 0 else 0.0
    g = oklab_to_linear({"l": b_var, "a": aa * M, "b": bb * M})
    mx = max(g[0], g[1], g[2], 0.0)
    g_scale = math.cbrt(1.0 / mx) if mx != 0 else float("nan")
    z_ref = _toe_inv(v_in * L_v)
    L_final = z_ref * g_scale
    C_final = C_v * z_ref / L_v * g_scale if L_v != 0 else 0.0
    return {"mode": "oklab", "l": L_final, "a": C_final * aa, "b": C_final * bb}


def rgb_unit_to_okhsl(color: dict) -> dict:
    return okhsl_from_oklab(rgb_unit_to_oklab(color))


def rgb_unit_to_okhsv(color: dict) -> dict:
    return okhsv_from_oklab(rgb_unit_to_oklab(color))


def okhsl_to_rgb_unit(color: dict) -> dict:
    return linear_rgb_to_rgb_unit(oklab_to_linear(okhsl_to_oklab(color)))


def okhsv_to_rgb_unit(color: dict) -> dict:
    return linear_rgb_to_rgb_unit(oklab_to_linear(okhsv_to_oklab(color)))


# -- 统一模式转 RGB / 线性 RGB / OKLCH --

def to_rgb_unit(color: dict) -> dict:
    mode = color.get("mode")
    if mode in (None, "rgb"):
        return {"mode": "rgb", "r": _ch(color, "r"), "g": _ch(color, "g"), "b": _ch(color, "b")}
    if mode == "lch":
        return lch_to_rgb_unit(color)
    if mode == "oklch":
        return oklch_to_rgb_unit(color)
    if mode == "lchuv":
        return lchuv_to_rgb_unit(color)
    if mode == "okhsl":
        return okhsl_to_rgb_unit(color)
    if mode == "okhsv":
        return okhsv_to_rgb_unit(color)
    if mode == "hsl":
        return hsl_to_rgb_unit(color)
    if mode == "hsv":
        return hsv_to_rgb_unit(color)
    if mode == "oklab":
        return linear_rgb_to_rgb_unit(oklab_to_linear(color))
    if mode == "lab":
        return xyz50_to_rgb_unit(lab_to_xyz50(color))
    if mode == "luv":
        return xyz50_to_rgb_unit(luv_to_xyz50(color))
    raise ValueError(f"未知颜色模式: {mode}")


def to_linear_rgb(color: dict):
    mode = color.get("mode")
    if mode in (None, "rgb"):
        return [decode_srgb(_ch(color, k)) for k in ("r", "g", "b")]
    if mode == "oklch":
        return oklab_to_linear(oklch_to_oklab(color))
    if mode == "okhsl":
        return oklab_to_linear(okhsl_to_oklab(color))
    if mode == "okhsv":
        return oklab_to_linear(okhsv_to_oklab(color))
    if mode == "lch":
        return xyz50_to_linear_rgb(lab_to_xyz50(lch_to_lab(color)))
    if mode == "lchuv":
        return xyz50_to_linear_rgb(luv_to_xyz50(lchuv_to_luv(color)))
    if mode == "hsl":
        rgb = hsl_to_rgb_unit(color)
        return [decode_srgb(_ch(rgb, k)) for k in ("r", "g", "b")]
    if mode == "hsv":
        rgb = hsv_to_rgb_unit(color)
        return [decode_srgb(_ch(rgb, k)) for k in ("r", "g", "b")]
    if mode == "oklab":
        return oklab_to_linear(color)
    if mode == "lab":
        return xyz50_to_linear_rgb(lab_to_xyz50(color))
    if mode == "luv":
        return xyz50_to_linear_rgb(luv_to_xyz50(color))
    raise ValueError(f"未知颜色模式: {mode}")


def to_oklch(color: dict) -> dict:
    if color.get("mode") == "oklch":
        return {
            "mode": "oklch",
            "l": _ch(color, "l"),
            "c": _ch(color, "c"),
            "h": _hue_or_none(color.get("h")),
        }
    if color.get("mode") == "oklab":
        return oklab_to_oklch(color)
    rgb = to_rgb_unit(color)
    lin = [decode_srgb(_ch(rgb, k)) for k in ("r", "g", "b")]
    return oklab_to_oklch(linear_to_oklab(lin))


# ---------------------------------------------------------------------------
# 色标解析与归一化(HEX / rgba / 显式位置 / 重复位置硬停靠 / alpha)
# ---------------------------------------------------------------------------

_HEX_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_RGBA_RE = re.compile(r"^rgba?\(\s*(.*?)\s*\)$", re.IGNORECASE)


def parse_color(text: str):
    """解析 #RGB / #RRGGBB / #RRGGBBAA / rgb(...) / rgba(...) -> (r, g, b, alpha)。"""
    if not isinstance(text, str):
        raise ValueError(f"颜色无效: {text!r}")
    s = text.strip()
    m = _HEX_RE.match(s)
    if m:
        h = m.group(1)
        if len(h) == 3:
            r, g, b = (int(ch * 2, 16) for ch in h)
            return r, g, b, 1.0
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        alpha = int(h[6:8], 16) / 255.0 if len(h) == 8 else 1.0
        return r, g, b, alpha
    m = _RGBA_RE.match(s)
    if m:
        body = m.group(1).strip()
        if body.endswith(","):
            raise ValueError(f"颜色无效: {text}")
        parts = [p for p in re.split(r"[\s,]+", body.replace("/", " ")) if p]
        if len(parts) not in (3, 4):
            raise ValueError(f"rgba() 需要 3 或 4 个通道: {text}")
        vals = []
        for idx, part in enumerate(parts[:3]):
            try:
                v = float(part[:-1]) / 100.0 * 255.0 if part.endswith("%") else float(part)
            except ValueError as exc:
                raise ValueError(f"颜色通道无效: {text}") from exc
            if not math.isfinite(v) or v < 0 or v > 255:
                raise ValueError(f"颜色通道须在 0–255: {text}")
            vals.append(js_round(v))
        alpha = 1.0
        if len(parts) == 4:
            p = parts[3]
            try:
                alpha = float(p[:-1]) / 100.0 if p.endswith("%") else float(p)
            except ValueError as exc:
                raise ValueError(f"alpha 通道无效: {text}") from exc
            if not math.isfinite(alpha) or alpha < 0 or alpha > 1:
                raise ValueError(f"alpha 须在 0–1: {text}")
        return vals[0], vals[1], vals[2], alpha
    raise ValueError(f"无法识别的颜色: {text}（支持 #RGB / #RRGGBB / #RRGGBBAA / rgba(...)）")


def _hex6(rgb) -> str:
    return "#%02X%02X%02X" % (
        max(0, min(255, int(js_round(rgb[0])))),
        max(0, min(255, int(js_round(rgb[1])))),
        max(0, min(255, int(js_round(rgb[2])))),
    )


def _hex8(rgb, alpha: float) -> str:
    return _hex6(rgb) + "%02X" % max(0, min(255, byte_from_unit(alpha)))


def _sample_hex(rgb, alpha: float) -> str:
    return _hex8(rgb, alpha) if alpha < 1.0 - 1e-9 else _hex6(rgb)


def _split_stop_tokens(spec: str):
    text = spec.strip()
    if not text:
        raise ValueError("--stops 不能为空")
    items, buf, depth = [], [], 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch in ",;\n" and depth == 0:
            token = "".join(buf).strip()
            if token:
                items.append(token)
            buf = []
        else:
            buf.append(ch)
    token = "".join(buf).strip()
    if token:
        items.append(token)
    if not items:
        raise ValueError("--stops 未包含有效颜色")
    return items


def _parse_position(text: str) -> float:
    t = text.strip()
    if not t:
        raise ValueError("色标位置不能为空")
    try:
        if t.endswith("%"):
            pos = float(t[:-1]) / 100.0
        else:
            pos = float(t)
    except ValueError as exc:
        raise ValueError(f"色标位置无效: {text}") from exc
    if not math.isfinite(pos) or pos < 0.0 or pos > 1.0:
        raise ValueError(f"色标位置须在 0–1 (或 0%–100%): {text}")
    return pos


def _parse_stop_token(token: str):
    color_text = token
    pos = None
    if "@" in token:
        color_text, pos_text = token.rsplit("@", 1)
        pos = _parse_position(pos_text)
    r, g, b, alpha = parse_color(color_text)
    return {"pos": pos, "rgb": [r, g, b], "alpha": alpha}


def _raw_stops_from_spec(spec):
    if isinstance(spec, str):
        return [_parse_stop_token(tok) for tok in _split_stop_tokens(spec)]
    if isinstance(spec, (list, tuple)):
        if not spec:
            raise ValueError("渐变至少需要一个颜色")
        items = []
        for item in spec:
            if isinstance(item, str):
                items.append(_parse_stop_token(item))
            elif isinstance(item, dict):
                if "rgb" in item and isinstance(item["rgb"], (list, tuple)) and len(item["rgb"]) >= 3:
                    rgb = [max(0, min(255, int(js_round(v)))) for v in item["rgb"][:3]]
                    alpha = float(item.get("alpha", 1.0))
                    if not math.isfinite(alpha) or alpha < 0 or alpha > 1:
                        raise ValueError(f"alpha 须在 0–1: {item}")
                    pos = item.get("pos", item.get("position"))
                    if pos is not None:
                        pos = _parse_position(f"{pos}%") if isinstance(pos, str) else float(pos)
                    items.append({"pos": pos, "rgb": rgb, "alpha": alpha})
                    continue
                color = item.get("color", item.get("hex", item.get("value")))
                if color is None:
                    raise ValueError(f"色标缺少 color/hex 字段: {item}")
                r, g, b, alpha = parse_color(str(color))
                if item.get("alpha") is not None:
                    alpha = float(item["alpha"])
                    if not math.isfinite(alpha) or alpha < 0 or alpha > 1:
                        raise ValueError(f"alpha 须在 0–1: {item}")
                pos = item.get("pos", item.get("position"))
                if pos is not None:
                    pos = _parse_position(f"{pos}%") if isinstance(pos, str) else float(pos)
                    if not math.isfinite(pos) or pos < 0 or pos > 1:
                        raise ValueError(f"色标位置须在 0–1: {pos}")
                items.append({"pos": pos, "rgb": [r, g, b], "alpha": alpha})
            elif isinstance(item, (list, tuple)) and len(item) >= 1:
                r, g, b, alpha = parse_color(str(item[0]))
                pos = None
                if len(item) >= 2 and item[1] is not None:
                    pos = float(item[1])
                if len(item) >= 3 and item[2] is not None:
                    alpha = float(item[2])
                items.append({"pos": pos, "rgb": [r, g, b], "alpha": alpha})
            else:
                raise ValueError(f"无法识别的色标项: {item!r}")
        return items
    raise ValueError("stops 须为字符串或列表")


def _fill_positions(stops):
    n = len(stops)
    if n == 0:
        raise ValueError("渐变至少需要一个颜色")
    positions = [s.get("pos") for s in stops]
    if n == 1:
        positions = [0.0]
    elif all(p is None for p in positions):
        positions = [i / (n - 1) for i in range(n)]
    else:
        for i, p in enumerate(positions):
            if p is not None:
                continue
            # 左侧最近显式锚点
            li = i - 1
            while li >= 0 and positions[li] is None:
                li -= 1
            ri = i + 1
            while ri < n and positions[ri] is None:
                ri += 1
            if li < 0 and ri >= n:
                positions[i] = i / (n - 1)
            elif li < 0:
                right_pos = positions[ri]
                positions[i] = right_pos * (i / ri) if ri > 0 else 0.0
            elif ri >= n:
                left_pos = positions[li]
                positions[i] = left_pos + (1.0 - left_pos) * ((i - li) / (n - 1 - li)) if (n - 1 - li) > 0 else left_pos
            else:
                left_pos, right_pos = positions[li], positions[ri]
                positions[i] = left_pos + (right_pos - left_pos) * ((i - li) / (ri - li))
    for i, p in enumerate(positions):
        if not _finite_num(p) or p < 0.0 or p > 1.0:
            raise ValueError(f"第 {i + 1} 个色标位置须在 0–1")
    return positions


def _normalize_stops_list(raw_stops):
    """排序 / 补齐 0 与 1 端点; 重复 pos 原样保留作为硬停靠。"""
    positions = _fill_positions(raw_stops)
    items = []
    for i, s in enumerate(raw_stops):
        rgb = [max(0, min(255, int(js_round(v)))) for v in s["rgb"]]
        alpha = clamp01(float(s.get("alpha", 1.0)))
        items.append({"pos": float(positions[i]), "rgb": rgb, "alpha": alpha})
    items.sort(key=lambda s: s["pos"])
    if items[0]["pos"] > 0.0:
        first = dict(items[0])
        first["pos"] = 0.0
        items.insert(0, first)
    if items[-1]["pos"] < 1.0:
        last = dict(items[-1])
        last["pos"] = 1.0
        items.append(last)
    for item in items:
        item["color"] = _sample_hex(item["rgb"], item["alpha"])
        item["hex"] = item["color"]
    return items


def parse_stops(spec, normalize: bool = True):
    """解析色标字符串/列表; 默认返回补齐端点并排序后的色标列表。"""
    raw = _raw_stops_from_spec(spec)
    return _normalize_stops_list(raw) if normalize else raw


# ---------------------------------------------------------------------------
# 色域映射(OKLCH local-MINDE 二分 + targetY 线性光重标定)
# ---------------------------------------------------------------------------

def _strict_in_gamut_unit(rgb: dict) -> bool:
    for k in ("r", "g", "b"):
        v = rgb.get(k, 0.0)
        if v is None or not math.isfinite(v) or v < 0.0 or v > 1.0:
            return False
    return True


def _is_in_gamut_tol(rgb: dict, tol: float = 1e-7) -> bool:
    for k in ("r", "g", "b"):
        v = rgb.get(k, 0.0)
        if v is None or not math.isfinite(v) or v < -tol or v > 1.0 + tol:
            return False
    return True


def _clamp_rgb_unit(color: dict) -> dict:
    return {
        "mode": "rgb",
        "r": clamp01(_ch(color, "r")),
        "g": clamp01(_ch(color, "g")),
        "b": clamp01(_ch(color, "b")),
    }


def _difference_hue_chroma(c1: dict, c2: dict) -> float:
    h1 = _hue_or_none(c1.get("h"))
    h2 = _hue_or_none(c2.get("h"))
    C1 = c1.get("c", 0.0) or 0.0
    C2 = c2.get("c", 0.0) or 0.0
    if h1 is None or h2 is None or not C1 or not C2:
        return 0.0
    r = mod360(h1)
    o = mod360(h2)
    n = math.sin((o - r + 360.0) / 2.0 * _DEG)
    return 2.0 * math.sqrt(C1 * C2) * n


def _delta_e_oklch(a: dict, b: dict) -> float:
    ca = to_oklch(a)
    cb = to_oklch(b)
    dl = _ch(ca, "l") - _ch(cb, "l")
    dc = _ch(ca, "c") - _ch(cb, "c")
    dh = _difference_hue_chroma(ca, cb)
    return math.sqrt(dl * dl + dc * dc + dh * dh)


def _local_minde_rgb(color: dict) -> dict:
    """OKLCH chroma 二分 local-MINDE 投影(等价 Culori toGamut('rgb','oklch'))。"""
    s = to_oklch(color)
    s["l"] = _ch(s, "l", 0.0)
    s["c"] = _ch(s, "c", 0.0)
    if s["l"] >= 1.0:
        return {"mode": "rgb", "r": 1.0, "g": 1.0, "b": 1.0}
    if s["l"] <= 0.0:
        return {"mode": "rgb", "r": 0.0, "g": 0.0, "b": 0.0}
    rgb_s = to_rgb_unit(s)
    if _strict_in_gamut_unit(rgb_s):
        return _clamp_rgb_unit(rgb_s)
    lo, hi = 0.0, s["c"]
    min_diff = (0.4 - 0.0) / 4000.0  # oklch 色域 c 范围 0..0.4, 与 Culori 同分辨率
    m_rgb = _clamp_rgb_unit(to_rgb_unit(s))
    while hi - lo > min_diff:
        s["c"] = (lo + hi) * 0.5
        rgb_s = to_rgb_unit(s)
        m_rgb = rgb_s if _strict_in_gamut_unit(rgb_s) else _clamp_rgb_unit(rgb_s)
        if _strict_in_gamut_unit(rgb_s) or _delta_e_oklch(s, m_rgb) <= 0.02:
            lo = s["c"]
        else:
            hi = s["c"]
    rgb_final = to_rgb_unit(s)
    if _strict_in_gamut_unit(rgb_final):
        return _clamp_rgb_unit(rgb_final)
    return _clamp_rgb_unit(m_rgb)


def gamut_map_srgb(color: dict, target_y: float | None = None):
    """将任意空间颜色映射进 sRGB [0,1]; 返回 (rgb_unit_dict, mapped_flag)。"""
    raw = to_rgb_unit(color)
    for k in ("r", "g", "b"):
        if not _finite_num(raw.get(k)):
            raise ValueError("颜色计算产生了无效结果")
    mapped = not _is_in_gamut_tol(raw)
    rgb = _local_minde_rgb(color) if mapped else raw
    out = {
        "mode": "rgb",
        "r": clamp01(_ch(rgb, "r")),
        "g": clamp01(_ch(rgb, "g")),
        "b": clamp01(_ch(rgb, "b")),
    }
    if target_y is not None:
        if not _finite_num(target_y) or target_y < 0.0 or target_y > 1.0:
            raise ValueError("目标相对亮度须在 0 到 1 之间")
        lin = [decode_srgb(out[k]) for k in ("r", "g", "b")]
        y = linear_y(lin)
        new_rgb = {}
        for idx, key in enumerate(("r", "g", "b")):
            if target_y <= y:
                value = lin[idx] * target_y / y if y > 0 else 0.0
            else:
                value = 1.0 - (1.0 - lin[idx]) * (1.0 - target_y) / (1.0 - y) if y < 1 else 1.0
            new_rgb[key] = encode_srgb(clamp01(value))
        out = {"mode": "rgb", **new_rgb}
    return out, mapped


def uniform_lightness_sample(color: dict, t: float, target_y: float) -> dict:
    """固定插值色相, 18 步二分求解空间亮度通道匹配 target_y(高饱和 HSV 额外 14 步降饱和)。"""
    mode = "oklch" if color.get("mode") == "rgb" else color.get("mode")
    base = to_oklch(color) if color.get("mode") == "rgb" else dict(color)
    chroma_key = "c" if mode in ("lch", "lchuv", "oklch") else "s"
    light_key = "v" if mode in ("hsv", "okhsv") else "l"
    max_lightness = 100.0 if mode in ("lch", "lchuv") else 1.0
    original_chroma = max(0.0, _ch(base, chroma_key, 0.0))

    def solve(chroma: float):
        cand = dict(base)
        cand[chroma_key] = chroma

        def luminance_of(c):
            try:
                val = linear_y(to_linear_rgb(c))
            except (ZeroDivisionError, ValueError, OverflowError):
                return None
            return val if _finite_num(val) else None

        cand[light_key] = 0.0
        low_y = luminance_of(cand)
        if low_y is None:
            low_y = 0.0
        cand[light_key] = max_lightness
        high_y = luminance_of(cand)
        if high_y is None:
            high_y = 1.0
        if target_y < low_y - 1e-8 or target_y > high_y + 1e-8:
            return None
        low, high = 0.0, max_lightness
        for _ in range(18):
            mid = (low + high) / 2.0
            cand[light_key] = mid
            y_val = luminance_of(cand)
            if y_val is None:
                y_val = 0.0
            if y_val < target_y:
                low = mid
            else:
                high = mid
        cand[light_key] = (low + high) / 2.0
        return cand

    best = None
    reduced = False
    if original_chroma > 1e-10 and 0.0 < target_y < 1.0:
        full = solve(original_chroma)
        if full is not None:
            best = full
        else:
            reduced = True
            low, high = 0.0, original_chroma
            for _ in range(14):
                mid = (low + high) / 2.0
                cand = solve(mid)
                if cand is not None:
                    low = mid
                    best = cand
                else:
                    high = mid
    gray = encode_srgb(target_y)
    if best is None:
        best = {"mode": "rgb", "r": gray, "g": gray, "b": gray}
    displayed, mapped = gamut_map_srgb(best, target_y=target_y)
    rgb = [byte_from_unit(displayed[k]) for k in ("r", "g", "b")]
    mapped_flag = bool(mapped or reduced)
    return {
        "rgb": rgb,
        "clipped": mapped_flag,
        "gamut_mapped": mapped_flag,
        "uniform_lightness": True,
    }


def display_sample(color: dict, t: float) -> dict:
    displayed, mapped = gamut_map_srgb(color)
    rgb = [byte_from_unit(displayed[k]) for k in ("r", "g", "b")]
    return {"rgb": rgb, "clipped": bool(mapped), "gamut_mapped": bool(mapped)}


def apply_easing(t: float, name: str) -> float:
    if name in ("none", "linear"):
        return t
    if name == "smoothstep":
        return t * t * (3.0 - 2.0 * t)
    if name == "smootherstep":
        return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)
    if name == "ease-in":
        return t * t
    if name == "ease-out":
        return 1.0 - (1.0 - t) ** 2
    raise ValueError(f"未知缓动曲线: {name}")


def _hue_path(first, second, route: str):
    missing_first = not _finite_num(first)
    missing_second = not _finite_num(second)
    if missing_first:
        start = 0.0 if missing_second or second is None else float(second)
    else:
        start = float(first)
    end = start if missing_second or second is None else float(second)
    if missing_first or missing_second:
        return start, 0.0
    delta = mod360(end - start)
    if route == "increasing":
        return start, delta
    if route == "decreasing":
        return start, 0.0 if delta == 0.0 else delta - 360.0
    # 精确 180° 平局确定性: 反向端点反走另一侧
    if delta > 180.0 or (delta == 180.0 and end - start < 0.0):
        delta -= 360.0
    if route == "long":
        delta = delta - 360.0 if delta > 0.0 else delta + 360.0
    return start, delta


def _convert_stop_coords(stop: dict, space: str) -> dict:
    r, g, b = stop["rgb"]
    color = {"mode": "rgb", "r": r / 255.0, "g": g / 255.0, "b": b / 255.0}
    if space == "srgb":
        return {"mode": "rgb", "r": r / 255.0, "g": g / 255.0, "b": b / 255.0}
    if space == "lch":
        coords = rgb_unit_to_lch(color)
    elif space == "oklch":
        coords = rgb_unit_to_oklch(color)
    elif space == "lchuv":
        coords = rgb_unit_to_lchuv(color)
    elif space == "hsl":
        coords = rgb_unit_to_hsl(color)
    elif space == "hsv":
        coords = rgb_unit_to_hsv(color)
    elif space == "okhsl":
        coords = rgb_unit_to_okhsl(color)
    elif space == "okhsv":
        coords = rgb_unit_to_okhsv(color)
    else:
        raise ValueError(f"尚不支持颜色算法: {space}")
    if r == g == b:
        coords.pop("h", None)
        if "c" in coords:
            coords["c"] = 0.0
        if "s" in coords:
            coords["s"] = 0.0
    coords["mode"] = space
    return coords


class GradientSampler:
    """确定性感知渐变采样器; 精确用户色标绕过映射与统一亮度求解。"""

    def __init__(self, stops, space: str = "oklch", route: str = "short",
                 easing: str = "none", uniform_lightness: bool = True):
        if space not in SPACES:
            raise ValueError(f"尚不支持颜色算法: {space}（可选 {', '.join(SPACES)}）")
        if route not in ROUTES:
            raise ValueError(f"未知颜色路线: {route}（可选 {', '.join(ROUTES)}）")
        if easing not in EASINGS:
            raise ValueError(f"未知过渡节奏: {easing}（可选 {', '.join(EASINGS)}）")
        self.space = space
        self.route = route
        self.easing = easing
        self.uniform_lightness = bool(uniform_lightness)
        if isinstance(stops, str):
            parsed = parse_stops(stops)
        elif isinstance(stops, (list, tuple)):
            # 允许传入已规范化(含 pos)或原始 spec
            parsed = _normalize_stops_list(_raw_stops_from_spec(stops))
        else:
            raise ValueError("stops 须为字符串或列表")
        self.stops = parsed
        colors = [_convert_stop_coords(stop, space) for stop in parsed]
        self.segments = []
        for idx in range(len(parsed) - 1):
            s0, s1 = parsed[idx], parsed[idx + 1]
            c0, c1 = colors[idx], colors[idx + 1]
            hue = _hue_path(c0.get("h"), c1.get("h"), route)
            light_a = lightness_from_y(relative_luminance_rgb(s0["rgb"])) if self.uniform_lightness else 0.0
            light_b = lightness_from_y(relative_luminance_rgb(s1["rgb"])) if self.uniform_lightness else 0.0
            self.segments.append({
                "first": s0,
                "second": s1,
                "a": c0,
                "b": c1,
                "hue": hue,
                "lightness_a": light_a,
                "lightness_b": light_b,
            })

    @staticmethod
    def _exact(stop: dict, t: float) -> dict:
        rgb = [int(v) for v in stop["rgb"]]
        alpha = clamp01(float(stop.get("alpha", 1.0)))
        return {
            "t": t,
            "rgb": rgb,
            "alpha": alpha,
            "clipped": False,
            "gamut_mapped": False,
            "exact": True,
        }

    def sample(self, t: float) -> dict:
        if not _finite_num(t):
            raise ValueError("采样位置必须是有效数字")
        t = clamp01(float(t))
        stops = self.stops
        left = 0
        for idx in range(1, len(stops)):
            if stops[idx]["pos"] <= t:
                left = idx
        if stops[left]["pos"] == t or left == len(stops) - 1:
            return self._exact(stops[left], t)
        seg = self.segments[left]
        if seg["first"]["rgb"] == seg["second"]["rgb"] and seg["first"]["alpha"] == seg["second"]["alpha"]:
            return self._exact(seg["first"], t)
        span = seg["second"]["pos"] - seg["first"]["pos"]
        local = (t - seg["first"]["pos"]) / span if span else 1.0
        local = apply_easing(clamp01(local), self.easing)

        if self.space == "srgb":
            result = {"mode": "rgb"}
            for key in ("r", "g", "b"):
                result[key] = lerp(seg["a"].get(key, 0.0) or 0.0, seg["b"].get(key, 0.0) or 0.0, local)
        else:
            result = {"mode": self.space}
            for key in CHANNELS[self.space]:
                result[key] = lerp(seg["a"].get(key, 0.0) or 0.0, seg["b"].get(key, 0.0) or 0.0, local)
            start_h, delta_h = seg["hue"]
            result["h"] = mod360(start_h + delta_h * local)

        alpha = lerp(seg["first"]["alpha"], seg["second"]["alpha"], local)
        if self.uniform_lightness:
            target_l = lerp(seg["lightness_a"], seg["lightness_b"], local)
            target_y = y_from_lightness(target_l)
            disp = uniform_lightness_sample(result, t, target_y)
        else:
            disp = display_sample(result, t)
        return {
            "t": t,
            "rgb": disp["rgb"],
            "alpha": clamp01(alpha),
            "clipped": disp.get("clipped", False),
            "gamut_mapped": disp.get("gamut_mapped", False),
            "uniform_lightness": bool(disp.get("uniform_lightness")),
            "exact": False,
        }


def _enrich_sample(sample: dict) -> dict:
    rgb = [int(v) for v in sample["rgb"]]
    alpha = clamp01(float(sample.get("alpha", 1.0)))
    y = relative_luminance_rgb(rgb)
    lstar = lightness_from_y(y)
    gray_byte = byte_from_unit(encode_srgb(y))
    gray_hex = _hex6([gray_byte, gray_byte, gray_byte])
    t = float(sample["t"])
    out = {
        "pos": t,
        "t": t,
        "hex": _sample_hex(rgb, alpha),
        "hex6": _hex6(rgb),
        "hex8": _hex8(rgb, alpha),
        "rgb": rgb,
        "alpha": round(alpha, 6),
        "y": round(y, 6),
        "lstar": round(lstar, 4),
        "gray_hex": gray_hex,
        "clipped": bool(sample.get("clipped", False)),
        "gamut_mapped": bool(sample.get("gamut_mapped", False)),
    }
    if sample.get("uniform_lightness"):
        out["uniform_lightness"] = True
    if sample.get("exact"):
        out["exact"] = True
    return out


def sample_gradient(stops, space: str = "oklch", route: str = "short",
                    easing: str = "none", uniform_lightness: bool = True,
                    count: int = 65):
    if not isinstance(count, int) or isinstance(count, bool) or count < 2 or count > 16385:
        raise ValueError("采样数量须为 2–16385 之间的整数")
    sampler = GradientSampler(
        stops, space=space, route=route, easing=easing, uniform_lightness=uniform_lightness
    )
    return [_enrich_sample(sampler.sample(i / (count - 1))) for i in range(count)]


# ---------------------------------------------------------------------------
# 自动配对 WCAG 文本 tokens
# ---------------------------------------------------------------------------

def _blend_rgb(a, b, t: float):
    return [
        js_round(clamp(a[i] + (b[i] - a[i]) * t, 0, 255)) for i in range(3)
    ]


def _ink_stats(ink_rgb, sample_rgbs):
    ratios = [wcag_contrast(ink_rgb, rgb) for rgb in sample_rgbs]
    return min(ratios), sum(ratios) / len(ratios)


def _adjust_for_contrast(base_rgb, sample_rgbs, target: float):
    """调整 OKLCH 亮度以满足最差背景对比度目标; 返回 (rgb, min_contrast, avg_contrast, target)。"""
    base_min, base_avg = _ink_stats(base_rgb, sample_rgbs)
    if base_min >= target:
        return list(base_rgb), base_min, base_avg, target
    base_oklch = rgb_unit_to_oklch({"mode": "rgb",
                                    "r": base_rgb[0] / 255.0,
                                    "g": base_rgb[1] / 255.0,
                                    "b": base_rgb[2] / 255.0})
    l0 = clamp01(_ch(base_oklch, "l", 0.5))
    c0 = max(0.0, _ch(base_oklch, "c", 0.0))
    h0 = base_oklch.get("h")
    if h0 is None:
        h0 = 0.0

    def rgb_at(L):
        col = oklch_to_rgb_unit({"mode": "oklch", "l": L, "c": max(0.0, c0 * 0.85), "h": h0})
        return [byte_from_unit(col[k]) for k in ("r", "g", "b")]

    candidates = []
    # 向暗端搜索最高 L 满足目标
    lo, hi = 0.0, l0
    if _ink_stats(rgb_at(0.0), sample_rgbs)[0] >= target:
        best = 0.0
        for _ in range(22):
            mid = (lo + hi) / 2.0
            if _ink_stats(rgb_at(mid), sample_rgbs)[0] >= target:
                lo = mid
                best = mid
            else:
                hi = mid
        candidates.append((abs(best - l0), rgb_at(best)))
    # 向亮端搜索最低 L 满足目标
    lo, hi = l0, 1.0
    if _ink_stats(rgb_at(1.0), sample_rgbs)[0] >= target:
        best = 1.0
        for _ in range(22):
            mid = (lo + hi) / 2.0
            if _ink_stats(rgb_at(mid), sample_rgbs)[0] >= target:
                hi = mid
                best = mid
            else:
                lo = mid
        candidates.append((abs(best - l0), rgb_at(best)))
    if candidates:
        candidates.sort(key=lambda x: x[0])
        chosen = candidates[0][1]
        mn, av = _ink_stats(chosen, sample_rgbs)
        return chosen, mn, av, target
    # 目标不可达: 在两端黑/白中取更高最差对比
    black = [0, 0, 0]
    white = [255, 255, 255]
    black_stats = _ink_stats(black, sample_rgbs)
    white_stats = _ink_stats(white, sample_rgbs)
    if black_stats[0] >= white_stats[0]:
        return black, black_stats[0], black_stats[1], target
    return white, white_stats[0], white_stats[1], target


def paired_text_tokens(samples) -> dict:
    """针对渐变采样停止点计算平均/最差 WCAG 对比度, 输出 --c-ink / --c-muted / --c-accent。"""
    if not samples:
        raise ValueError("至少需要一个采样点用于对比度计算")
    rgb_list = [[int(s["rgb"][0]), int(s["rgb"][1]), int(s["rgb"][2])] for s in samples]
    avg_rgb = [
        js_round(sum(rgb[c] for rgb in rgb_list) / len(rgb_list)) for c in range(3)
    ]
    candidates = [
        ([0x14, 0x11, 0x0F], "dark"),
        ([0xFB, 0xF8, 0xF2], "light"),
    ]
    scored = []
    for rgb, tone in candidates:
        mn, av = _ink_stats(rgb, rgb_list)
        scored.append((mn, av, rgb, tone))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    ink_min, ink_avg, ink_rgb, ink_tone = scored[0]
    # 若柔和墨色未达 4.5, 尝试纯黑/纯白最大化对比度
    if ink_min < 4.5:
        for rgb, tone in (([0, 0, 0], "dark"), ([255, 255, 255], "light")):
            mn, av = _ink_stats(rgb, rgb_list)
            if mn > ink_min:
                ink_min, ink_avg, ink_rgb, ink_tone = mn, av, rgb, tone
    ink_hex = _hex6(ink_rgb)

    # muted: 向平均背景色混合, 保持最差对比度 >= 4.5(若可达)
    muted_rgb = list(ink_rgb)
    if ink_min >= 4.5:
        lo, hi = 0.0, 0.75
        best_rgb = list(ink_rgb)
        best_stats = (ink_min, ink_avg)
        for _ in range(18):
            mid = (lo + hi) / 2.0
            cand = _blend_rgb(ink_rgb, avg_rgb, mid)
            mn, av = _ink_stats(cand, rgb_list)
            if mn >= 4.5:
                lo = mid
                best_rgb, best_stats = cand, (mn, av)
            else:
                hi = mid
        muted_rgb = best_rgb
    muted_min, muted_avg = _ink_stats(muted_rgb, rgb_list)
    if muted_min < 4.5 and ink_min >= 4.5:
        muted_rgb = list(ink_rgb)
        muted_min, muted_avg = _ink_stats(muted_rgb, rgb_list)
    muted_hex = _hex6(muted_rgb)

    # accent: 取渐变中彩度最高的采样色, 调整亮度满足对比度目标
    best_chroma = -1.0
    accent_base = rgb_list[len(rgb_list) // 2]
    for rgb in rgb_list:
        col = rgb_unit_to_oklch({"mode": "rgb", "r": rgb[0] / 255.0, "g": rgb[1] / 255.0, "b": rgb[2] / 255.0})
        cc = _ch(col, "c", 0.0)
        if cc > best_chroma:
            best_chroma = cc
            accent_base = rgb
    accent_rgb, accent_min, accent_avg, accent_target = _adjust_for_contrast(accent_base, rgb_list, 4.5)
    if accent_min < 4.5:
        # 尝试 3:1(大字号/UI 组件 AA 级)
        alt_rgb, alt_min, alt_avg, alt_target = _adjust_for_contrast(accent_base, rgb_list, 3.0)
        if alt_min > accent_min:
            accent_rgb, accent_min, accent_avg = alt_rgb, alt_min, alt_avg
            accent_target = alt_target
    accent_hex = _hex6(accent_rgb)

    dark_stats = _ink_stats([0x14, 0x11, 0x0F], rgb_list)
    light_stats = _ink_stats([0xFB, 0xF8, 0xF2], rgb_list)
    contrast = {
        "ink": {
            "min": round(ink_min, 2),
            "avg": round(ink_avg, 2),
            "tone": ink_tone,
            "wcag_aa": ink_min >= 4.5,
            "wcag_aaa": ink_min >= 7.0,
        },
        "dark_ink": {"hex": "#14110F", "min": round(dark_stats[0], 2), "avg": round(dark_stats[1], 2)},
        "light_ink": {"hex": "#FBF8F2", "min": round(light_stats[0], 2), "avg": round(light_stats[1], 2)},
        "muted": {"min": round(muted_min, 2), "avg": round(muted_avg, 2), "wcag_aa": muted_min >= 4.5},
        "accent": {
            "min": round(accent_min, 2),
            "avg": round(accent_avg, 2),
            "target": accent_target,
            "wcag_aa": accent_min >= 4.5,
        },
        "average_bg": _hex6(avg_rgb),
        "min_contrast": round(ink_min, 2),
    }
    tokens = {"--c-ink": ink_hex, "--c-muted": muted_hex, "--c-accent": accent_hex}
    token_css = (
        ":root {\n"
        f"  --c-ink: {ink_hex};\n"
        f"  --c-muted: {muted_hex};\n"
        f"  --c-accent: {accent_hex};\n"
        "}"
    )
    return {
        "tokens": tokens,
        "token_css": token_css,
        "min_contrast": round(ink_min, 2),
        "contrast": contrast,
    }


# ---------------------------------------------------------------------------
# 几何 / 烘焙色标 / CSS / SVG / PNG
# ---------------------------------------------------------------------------

def gradient_geometry(width: int, height: int, shape: str = "linear",
                      angle: float = 90.0, cx: float = 0.5, cy: float = 0.5) -> dict:
    angle = mod360(float(angle))
    dx = math.sin(angle * _DEG)
    dy = -math.cos(angle * _DEG)
    length = abs(width * dx) + abs(height * dy)
    return {
        "shape": shape,
        "angle": angle,
        "cx": cx,
        "cy": cy,
        "dx": dx,
        "dy": dy,
        "length": length,
        "x1": width / 2.0 - dx * length / 2.0,
        "y1": height / 2.0 - dy * length / 2.0,
        "x2": width / 2.0 + dx * length / 2.0,
        "y2": height / 2.0 + dy * length / 2.0,
        "center_x": cx * width,
        "center_y": cy * height,
        "radius_x": max(cx, 1.0 - cx) * width * math.sqrt(2.0),
        "radius_y": max(cy, 1.0 - cy) * height * math.sqrt(2.0),
    }


def _css_stop_text(sample: dict) -> str:
    alpha = float(sample.get("alpha", 1.0))
    if alpha < 1.0 - 1e-9:
        rgb = sample["rgb"]
        color = f"rgba({int(rgb[0])}, {int(rgb[1])}, {int(rgb[2])}, {format_num(round(alpha, 4))})"
    else:
        color = sample["hex6"]
    return f"{color} {format_num(sample['t'] * 100.0)}%"


def _mesh_colors(stops):
    """从 stops 提取用于 mesh 的 (rgb, alpha) 去重列表与基底色。"""
    colors = []
    for stop in stops:
        rgb = [int(v) for v in stop["rgb"]]
        alpha = float(stop.get("alpha", 1.0))
        if not colors or colors[-1][0] != rgb or colors[-1][1] != alpha:
            colors.append((rgb, alpha))
    if not colors:
        colors = [([0, 0, 0], 1.0)]
    # 最多 6 个 blob
    if len(colors) > 6:
        colors = colors[:6]
    return colors


_MESH_SLOTS = (
    (0.16, 0.22, 0.52, 1.00),
    (0.84, 0.20, 0.50, 0.95),
    (0.50, 0.82, 0.56, 1.00),
    (0.14, 0.80, 0.48, 0.85),
    (0.84, 0.76, 0.48, 0.85),
    (0.50, 0.44, 0.44, 0.80),
)


def _mesh_layout(n: int):
    if n <= 1:
        return [(0.50, 0.50, 0.62, 1.0)]
    if n == 2:
        return [(0.18, 0.26, 0.55, 1.0), (0.82, 0.76, 0.58, 1.0)]
    if n == 3:
        return [(0.17, 0.22, 0.50, 1.0), (0.84, 0.22, 0.50, 0.95), (0.52, 0.82, 0.56, 1.0)]
    return list(_MESH_SLOTS[:n])


def _mesh_specs(stops):
    colors = _mesh_colors(stops)
    layout = _mesh_layout(len(colors))
    ambient = colors[-1]
    blobs = []
    for i, (rgb, alpha) in enumerate(colors):
        cx, cy, sigma, amp = layout[i % len(layout)]
        blobs.append({
            "rgb": rgb, "alpha": alpha,
            "cx": cx, "cy": cy, "sigma": sigma, "amplitude": amp,
        })
    return {
        "ambient": {"rgb": ambient[0], "alpha": ambient[1]},
        "ambient_weight": 0.22,
        "blobs": blobs,
    }


def _mesh_css(stops) -> str:
    spec = _mesh_specs(stops)
    layers = []
    for blob in spec["blobs"]:
        r, g, b = blob["rgb"]
        cx, cy = blob["cx"] * 100.0, blob["cy"] * 100.0
        a = max(blob["alpha"], 0.78)
        layers.append(
            f"radial-gradient(circle at {format_num(cx)}% {format_num(cy)}% in srgb, "
            f"rgba({r}, {g}, {b}, {format_num(round(a, 3))}) 0%, "
            f"rgba({r}, {g}, {b}, 0) 62%)"
        )
    brgb = spec["ambient"]["rgb"]
    balpha = spec["ambient"]["alpha"]
    base = _sample_hex(brgb, balpha)
    return ", ".join(layers + [base])


def build_css(samples, shape: str = "linear", angle: float = 90.0,
              cx: float = 0.5, cy: float = 0.5, stops=None) -> dict:
    """返回 {"background": 渐变值, "css": 可直接粘贴的完整 CSS 块}。"""
    if shape == "mesh":
        background = _mesh_css(stops if stops is not None else [])
    else:
        stops_text = ", ".join(_css_stop_text(s) for s in samples)
        position = f"{format_num(clamp01(cx) * 100.0)}% {format_num(clamp01(cy) * 100.0)}%"
        if shape == "radial":
            background = f"radial-gradient(ellipse farthest-corner at {position} in srgb, {stops_text})"
        elif shape == "conic":
            background = f"conic-gradient(from {format_num(mod360(angle))}deg at {position} in srgb, {stops_text})"
        else:
            background = f"linear-gradient({format_num(mod360(angle))}deg in srgb, {stops_text})"
    tokens = paired_text_tokens(samples)
    css = (
        tokens["token_css"]
        + "\n.bg-gradient {\n"
        + f"  background: {background};\n"
        + "}"
    )
    return {"background": background, "css": css, "tokens": tokens["tokens"]}


def build_svg(samples, geom: dict, width: int, height: int,
              png_bytes: bytes | None = None) -> str:
    shape = geom["shape"]
    header = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
    )
    title = "<title>artboard 感知渐变引擎</title>"
    if shape in ("conic", "mesh"):
        if png_bytes is None:
            png_bytes = render_png_bytes(samples, shape, geom, width, height,
                                         dither=geom.get("_dither", True),
                                         mesh_stops=geom.get("_mesh_stops"))
        b64 = base64.b64encode(png_bytes).decode("ascii")
        note = (
            f"锥形渐变以 {width}×{height} 像素 PNG 内嵌，非矢量渐变。"
            if shape == "conic"
            else f"Mesh 渐变以 {width}×{height} 像素 PNG 内嵌，非矢量渐变。"
        )
        return (
            f"{header}{title}<metadata>{note}</metadata>"
            f'<image width="{width}" height="{height}" href="data:image/png;base64,{b64}"/></svg>'
        )
    stops = []
    for s in samples:
        alpha = float(s.get("alpha", 1.0))
        opacity = ""
        if alpha < 1.0 - 1e-9:
            opacity = f' stop-opacity="{format_num(round(alpha, 4))}"'
        stops.append(
            f'<stop offset="{format_num(s["t"] * 100.0)}%" stop-color="{s["hex6"]}"{opacity}/>'
        )
    stops_text = "".join(stops)
    if shape == "radial":
        grad = (
            '<radialGradient id="gradient" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="1" '
            f'gradientTransform="translate({format_num(geom["center_x"])} {format_num(geom["center_y"])}) '
            f'scale({format_num(geom["radius_x"])} {format_num(geom["radius_y"])})" '
            f'color-interpolation="sRGB">{stops_text}</radialGradient>'
        )
    else:
        grad = (
            '<linearGradient id="gradient" gradientUnits="userSpaceOnUse" '
            f'x1="{format_num(geom["x1"])}" y1="{format_num(geom["y1"])}" '
            f'x2="{format_num(geom["x2"])}" y2="{format_num(geom["y2"])}" '
            f'color-interpolation="sRGB">{stops_text}</linearGradient>'
        )
    return (
        f"{header}{title}<defs>{grad}</defs>"
        f'<rect width="{width}" height="{height}" fill="url(#gradient)"/></svg>'
    )


def _validate_size(width, height):
    if not isinstance(width, int) or isinstance(width, bool) or not isinstance(height, int) or isinstance(height, bool):
        raise ValueError("图片尺寸须为整数")
    if width < 1 or height < 1 or width > 8192 or height > 8192 or width * height > 16_777_216:
        raise ValueError("图片尺寸须为 1–8192 像素，且总像素不能超过 1677 万")


def _bayer_thresholds():
    import numpy as np
    m = np.array([[0, 2], [3, 1]], dtype=np.int32)
    size = 2
    while size < 8:
        new = np.zeros((size * 2, size * 2), dtype=np.int32)
        new[:size, :size] = m * 4
        new[:size, size:] = m * 4 + 2
        new[size:, :size] = m * 4 + 3
        new[size:, size:] = m * 4 + 1
        m = new
        size *= 2
    return (m.astype(np.float32) + 0.5) / 64.0


def _encode_srgb_np(arr):
    import numpy as np
    t = np.abs(arr)
    sign = np.where(arr < 0, -1.0, 1.0)
    enc = np.where(t > 0.0031308,
                   sign * (1.055 * np.power(np.maximum(t, 0.0), 1.0 / 2.4) - 0.055),
                   arr * 12.92)
    return enc


def _render_mesh_png_bytes(stops, width: int, height: int, dither: bool = True) -> bytes:
    import numpy as np
    from PIL import Image

    spec = _mesh_specs(stops)
    # 颜色 -> OKLab
    def rgb_to_oklab_np(rgb):
        lin = np.array([decode_srgb(rgb[i] / 255.0) for i in range(3)], dtype=np.float64)
        l = 0.412221469470763 * lin[0] + 0.5363325372617348 * lin[1] + 0.0514459932675022 * lin[2]
        m = 0.2119034958178252 * lin[0] + 0.6806995506452344 * lin[1] + 0.1073969535369406 * lin[2]
        s = 0.0883024591900564 * lin[0] + 0.2817188391361215 * lin[1] + 0.6299787016738222 * lin[2]
        l_, m_, s_ = np.cbrt(l), np.cbrt(m), np.cbrt(s)
        return (
            0.210454268309314 * l_ + 0.7936177747023054 * m_ - 0.0040720430116193 * s_,
            1.9779985324311684 * l_ - 2.42859224204858 * m_ + 0.450593709617411 * s_,
            0.0259040424655478 * l_ + 0.7827717124575296 * m_ - 0.8086757549230774 * s_,
        )

    u = (np.arange(width, dtype=np.float32) + 0.5) / width
    v = (np.arange(height, dtype=np.float32) + 0.5) / height
    uu = u[None, :]
    vv = v[:, None]

    ambient_rgb = spec["ambient"]["rgb"]
    ambient_alpha = spec["ambient"]["alpha"]
    amb_l, amb_a, amb_b = rgb_to_oklab_np(ambient_rgb)
    aw = float(spec["ambient_weight"])
    total = np.full((height, width), aw, dtype=np.float32)
    acc_l = np.full((height, width), aw * amb_l, dtype=np.float32)
    acc_a = np.full((height, width), aw * amb_a, dtype=np.float32)
    acc_b = np.full((height, width), aw * amb_b, dtype=np.float32)
    acc_alpha = np.full((height, width), aw * ambient_alpha, dtype=np.float32)

    for blob in spec["blobs"]:
        bl, ba, bb = rgb_to_oklab_np(blob["rgb"])
        dx = uu - blob["cx"]
        dy = vv - blob["cy"]
        sigma = blob["sigma"]
        wgt = blob["amplitude"] * np.exp(-(dx * dx + dy * dy) / (2.0 * sigma * sigma)).astype(np.float32)
        total += wgt
        acc_l += wgt * float(bl)
        acc_a += wgt * float(ba)
        acc_b += wgt * float(bb)
        acc_alpha += wgt * float(blob["alpha"])

    L = acc_l / total
    A = acc_a / total
    B = acc_b / total
    alpha_arr = np.clip(acc_alpha / total, 0.0, 1.0)

    # 向量化 OKLab -> 线性 sRGB, 再对越界像素做色度二分压缩(保 L/h)
    def to_lin(Lv, av, bv):
        l_ = np.power(Lv + 0.3963377773761749 * av + 0.2158037573099136 * bv, 3)
        m_ = np.power(Lv - 0.1055613458156586 * av - 0.0638541728258133 * bv, 3)
        s_ = np.power(Lv - 0.0894841775298119 * av - 1.2914855480194092 * bv, 3)
        rr = 4.076741636075957 * l_ - 3.3077115392580616 * m_ + 0.2309699031821044 * s_
        gg = -1.2684379732850317 * l_ + 2.6097573492876887 * m_ - 0.3413193760026573 * s_
        bb = -0.0041960761386756 * l_ - 0.7034186179359362 * m_ + 1.7076146940746117 * s_
        return rr, gg, bb

    lo = np.zeros((height, width), dtype=np.float32)
    hi = np.ones((height, width), dtype=np.float32)
    for _ in range(12):
        mid = (lo + hi) * 0.5
        rr, gg, bb = to_lin(L, A * mid, B * mid)
        ok = (rr >= 0) & (rr <= 1) & (gg >= 0) & (gg <= 1) & (bb >= 0) & (bb <= 1)
        lo = np.where(ok, mid, lo)
        hi = np.where(ok, hi, mid)
    rr, gg, bb = to_lin(L, A * lo, B * lo)
    lin_rgb = np.stack([np.clip(rr, 0, 1), np.clip(gg, 0, 1), np.clip(bb, 0, 1)], axis=-1)
    rgb_float = np.clip(_encode_srgb_np(lin_rgb), 0, 1) * 255.0
    tile = _tile_bayer(height, width, dither)
    if dither:
        out_rgb = np.clip(np.floor(rgb_float + tile[:, :, None]), 0, 255).astype(np.uint8)
    else:
        out_rgb = np.clip(np.floor(rgb_float + 0.5), 0, 255).astype(np.uint8)
    has_alpha = any(float(s.get("alpha", 1.0)) < 1.0 - 1e-9 for s in stops)
    if has_alpha:
        a8 = np.clip(np.floor(alpha_arr * 255.0 + 0.5), 0, 255).astype(np.uint8)
        img = Image.fromarray(np.dstack([out_rgb, a8]), "RGBA")
    else:
        img = Image.fromarray(out_rgb, "RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _tile_bayer(height: int, width: int, dither: bool):
    import numpy as np
    if not dither:
        return np.zeros((height, width), dtype=np.float32)
    b8 = _bayer_thresholds()
    reps_y = (height + 7) // 8
    reps_x = (width + 7) // 8
    return np.tile(b8, (reps_y, reps_x))[:height, :width]


def render_png_bytes(samples, shape: str, geom: dict, width: int, height: int,
                     dither: bool = True, mesh_stops=None) -> bytes:
    """按参考像素中心几何渲染 PNG; 密集 sRGB 色标 LUT + 可选 Bayer 抖动。"""
    _validate_size(width, height)
    if shape == "mesh":
        if mesh_stops is None:
            raise ValueError("mesh PNG 渲染需要 mesh_stops")
        return _render_mesh_png_bytes(mesh_stops, width, height, dither=dither)
    import numpy as np
    from PIL import Image

    if not samples:
        raise ValueError("缺少烘焙色标")
    ts = np.array([float(s["t"]) for s in samples], dtype=np.float64)
    rgb_vals = np.array([[float(s["rgb"][0]), float(s["rgb"][1]), float(s["rgb"][2])] for s in samples],
                        dtype=np.float64)
    alpha_vals = np.array([float(s.get("alpha", 1.0)) for s in samples], dtype=np.float64)
    lut_n = 65536
    grid = np.linspace(0.0, 1.0, lut_n)
    lut_rgb = np.empty((lut_n, 3), dtype=np.float32)
    for c in range(3):
        lut_rgb[:, c] = np.interp(grid, ts, rgb_vals[:, c]).astype(np.float32)
    lut_a = np.interp(grid, ts, alpha_vals).astype(np.float32)

    ys = (np.arange(height, dtype=np.float32) + 0.5)[:, None]
    xs = (np.arange(width, dtype=np.float32) + 0.5)[None, :]
    if shape == "radial":
        rx = (xs - geom["center_x"]) / geom["radius_x"]
        ry = (ys - geom["center_y"]) / geom["radius_y"]
        t = np.sqrt(rx * rx + ry * ry)
    elif shape == "conic":
        rotation = np.degrees(np.arctan2(xs - geom["center_x"], -(ys - geom["center_y"]))) - geom["angle"]
        t = np.mod(rotation, 360.0) / 360.0
    else:
        t = 0.5 + ((xs - width / 2.0) * geom["dx"] + (ys - height / 2.0) * geom["dy"]) / geom["length"]
    t = np.clip(t, 0.0, 1.0).astype(np.float32)
    idx = np.floor(t * (lut_n - 1) + 0.5).astype(np.int32)
    np.clip(idx, 0, lut_n - 1, out=idx)
    rgb_float = lut_rgb[idx]
    alpha_float = lut_a[idx]
    tile = _tile_bayer(height, width, dither)
    if dither:
        out_rgb = np.clip(np.floor(rgb_float + tile[:, :, None]), 0, 255).astype(np.uint8)
    else:
        out_rgb = np.clip(np.floor(rgb_float + 0.5), 0, 255).astype(np.uint8)
    has_alpha = any(float(s.get("alpha", 1.0)) < 1.0 - 1e-9 for s in samples)
    if has_alpha:
        a8 = np.clip(np.floor(alpha_float * 255.0 + 0.5), 0, 255).astype(np.uint8)
        img = Image.fromarray(np.dstack([out_rgb, a8]), "RGBA")
    else:
        img = Image.fromarray(out_rgb, "RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 内置预设: G01–G24(感知升级) + M01–M04(木东经典)
# ---------------------------------------------------------------------------

_G_ROWS = [
    ("G01", "晨雾杏仁", "暖调纸感", "小红书 干货 手账 轻食 品牌 暖白",
     ["#FDF9F3", "#F6EDE1", "#EFE3D3"], "linear", 160),
    ("G02", "宣纸日光", "暖调纸感", "新中式 节气 文化 书单 宣纸 暖底",
     ["#F8F4EB", "#F1E9DA"], "linear", 180),
    ("G03", "奶油青提", "暖调纸感", "健康 轻食 春日 清新 小红书 抹茶 绿",
     ["#F8FAF4", "#EDF3E9"], "linear", 155),
    ("G04", "玫瑰盐雾", "暖调纸感", "美妆 护肤 女性 香氛 温柔 粉",
     ["#FDF7F8", "#F6EAEB"], "linear", 165),
    ("G05", "天青汝窑", "东方雅色", "国风 茶空间 宋代 节气 东方 青",
     ["#F1F6F4", "#DFEBE7", "#D3E3DE"], "linear", 165),
    ("G06", "远山黛雾", "东方雅色", "国风 深度 演讲 人文 思辨 灰蓝",
     ["#F2F5F7", "#E1E8EC", "#CFDCE2"], "linear", 180),
    ("G07", "松烟墨金", "东方雅色", "国风 年礼 白酒 周年庆 黑金 暗底 书法",
     ["#171412", "#1F1A16", "#12100E"], "linear", 150),
    ("G08", "故宫宫墙", "东方雅色", "国风 春节 国庆 喜报 节庆 大促 红金",
     ["#8F1F1B", "#6E1412", "#470B0B"], "linear", 155),
    ("G09", "曜石冷银", "深色发布", "科技 发布会 硬件 AI 极客 深色 KV",
     ["#0D1016", "#131822", "#090B0F"], "linear", 160),
    ("G10", "暗夜琥珀", "深色发布", "电影 展演 音乐节 深夜 餐饮 暗调 暖光",
     ["#120F0E", "#1C1512", "#0C0A09"], "linear", 165),
    ("G11", "深海松石", "深色发布", "金融 峰会 出海 国际 论坛 播客 深青",
     ["#09171B", "#0F272E", "#071215"], "linear", 155),
    ("G12", "碳素焦糖", "深色发布", "咖啡 男装 杂志 播客 深棕 复古",
     ["#191310", "#241A15", "#120D0B"], "linear", 170),
    ("G13", "落日柑橘", "年轻撞色", "夏日 饮品 派对 潮玩 活力 招募 橙红",
     ["#FF7B39", "#F2523D", "#D13347"], "linear", 145),
    ("G14", "克莱因日光", "年轻撞色", "设计展 演讲 会议 联名 通知 蓝",
     ["#1E4CF5", "#1539C9", "#0D258F"], "linear", 155),
    ("G15", "赤陶热浪", "年轻撞色", "烘焙 秋季 市集 大促 暖红 陶土",
     ["#D15E3A", "#B8452A", "#8E2D1E"], "linear", 150),
    ("G16", "电光青柠", "年轻撞色", "运动 健身 潮牌 快闪 Z世代 酸绿",
     ["#E2F76C", "#CBEF5B", "#B0E268"], "linear", 155),
    ("G17", "瑞士冷纸", "国际商务", "瑞士 国际 英文 学术 报告 B2B 白皮书 冷灰",
     ["#F6F7F9", "#ECEFF3"], "linear", 180),
    ("G18", "冰川微光", "国际商务", "科技 白皮书 医疗 效率 英文 浅蓝",
     ["#F5FAFF", "#E7F2FA"], "linear", 160),
    ("G19", "雾霾牛仔蓝", "国际商务", "长文 职场 干货 播客 男装 深蓝",
     ["#273D59", "#1D2E45", "#152234"], "linear", 155),
    ("G20", "铂金灰雾", "国际商务", "工业 建筑 极简 参数 灰",
     ["#EAECEF", "#DADEE3"], "linear", 180),
    ("G21", "粉橘晨曦极光", "极光流体", "小红书 喜报 播客 心理 成长 粉橘 极光",
     ["#FFD6BE", "#F8BBD0", "#FFE8B6", "#FFF7F2"], "mesh", 135),
    ("G22", "翡翠暖金流光", "极光流体", "沙龙 年度 复盘 东方 科技 绿金 暗底",
     ["#0D201C", "#1E6A5C", "#E5BA64", "#091614"], "mesh", 135),
    ("G23", "丝绸酒红暗光", "极光流体", "奢品 红酒 音乐会 晚宴 圣诞 酒红",
     ["#2B0D14", "#B44846", "#5A1420", "#1B070C"], "mesh", 135),
    ("G24", "微光棱镜白", "极光流体", "AI 工具 发布 设计大会 创意 浅底 棱镜",
     ["#FFD4B8", "#B8E8E0", "#FAE4B2", "#FAFBFD"], "mesh", 135),
]

_M_ROWS = [
    ("M01", "紫黄夕阳", "粉紫路过粉橙，温柔一点", ["#9383CA", "#F6E9BF"], "lch", "short"),
    ("M02", "蓝橙时刻", "冷与暖，也能慢慢连接", ["#3FB8F5", "#FF7A2F"], "oklch", "short"),
    ("M03", "粉紫微光", "轻一点的梦幻配色", ["#F7B5CD", "#8E7AD8"], "oklch", "short"),
    ("M04", "青柠清晨", "从清透蓝绿到柔和浅黄", ["#42BDB2", "#F4EDAF"], "lch", "short"),
]


def _build_presets():
    presets = []
    for pid, name, series, tags, stops, shape, angle in _G_ROWS:
        presets.append({
            "id": pid,
            "name": name,
            "series": series,
            "tags": tags.split(),
            "note": f"{series} · 感知引擎预设",
            "stops": stops,
            "space": "oklch",
            "route": "short",
            "easing": "none",
            "uniform_lightness": True,
            "shape": shape,
            "angle": angle,
            "cx": 0.5,
            "cy": 0.5,
            "source": "design_kit",
        })
    for pid, name, note, stops, space, route in _M_ROWS:
        presets.append({
            "id": pid,
            "name": name,
            "series": "木东经典",
            "tags": ["mudong", "木东", "渐变实验室", "经典", name],
            "note": note,
            "stops": stops,
            "space": space,
            "route": route,
            "easing": "none",
            "uniform_lightness": True,
            "shape": "linear",
            "angle": 135,
            "cx": 0.5,
            "cy": 0.5,
            "source": "mudong-gradient",
        })
    return presets


PRESETS = _build_presets()
PRESET_BY_ID = {p["id"]: p for p in PRESETS}


# V2.4 Commercial Material & Atmospheric Shaders (separate from G01-G24/M01-M04 PRESETS)
MATERIAL_SHADERS = [
    {
        "id": "iridescent_foil",
        "name": "全息虹彩箔",
        "note": "6站同向OKLCH高明度全息扫光，零互补灰带，适用于镭射边框/全息糖果字",
        "stops": ["#FF9CE3", "#C79CFF", "#8AA8FF", "#69E6FF", "#8CFFD9", "#B6FFE0"],
        "space": "oklch",
        "route": "short",
        "easing": "none",
        "uniform_lightness": False,
        "shape": "linear",
        "angle": 135,
    },
    {
        "id": "chrome_horizon",
        "name": "Y2K金属地平线铬",
        "note": "48.5%->51.5%锐利地平线明暗断层反射，真镀铬高光+暗部地面反光+底部回光",
        "stops": ["#2A6BFF@0", "#D8F0FF@0.44", "#FFFFFF@0.485", "#1B2A7A@0.515", "#5145D8@0.78", "#9D7BFF@1"],
        "space": "srgb",
        "route": "short",
        "easing": "none",
        "uniform_lightness": False,
        "shape": "linear",
        "angle": 180,
    },
    {
        "id": "candy_gloss",
        "name": "糖果果冻亮釉",
        "note": "顶部奶白高光过渡至高饱和莓果中段，适合二次元/甜品贴纸字面",
        "stops": ["#FFF8FA@0", "#FFB3C9@0.32", "#FF6E99@0.72", "#D93860@1"],
        "space": "oklch",
        "route": "short",
        "easing": "none",
        "uniform_lightness": False,
        "shape": "linear",
        "angle": 180,
    },
    {
        "id": "nocturnal_twilight",
        "name": "暗夜星场承托",
        "note": "15-32%低明度低饱和梅紫->靛蓝->深岩青，专为托起全息发光主视觉设计",
        "stops": ["#5A4368@0", "#2B3046@0.52", "#162A35@1"],
        "space": "oklch",
        "route": "short",
        "easing": "smoothstep",
        "uniform_lightness": True,
        "shape": "linear",
        "angle": 155,
    },
    {
        "id": "pastel_veil",
        "name": "日光奶油柔雾",
        "note": "88-97%高明度通透柔光基底，配暖可可棕字色避免纯黑生硬感",
        "stops": ["#FFFDF9@0", "#FFF3F5@0.5", "#EAF7FD@1"],
        "space": "oklch",
        "route": "short",
        "easing": "smoothstep",
        "uniform_lightness": True,
        "shape": "linear",
        "angle": 140,
    },
    {
        "id": "peach_mint_pop",
        "name": "蜜桃青柠潮流双铬",
        "note": "粉->纯白中脊->电光青三段波普气刷，避开跨互补脏灰带",
        "stops": ["#FF6E9D@0", "#FFB8D0@0.30", "#FFFFFF@0.50", "#9CF0F5@0.72", "#3BC8D6@1"],
        "space": "oklch",
        "route": "short",
        "easing": "none",
        "uniform_lightness": False,
        "shape": "linear",
        "angle": 165,
    },
    {
        "id": "sunset_halftone",
        "name": "复古日落半调",
        "note": "暖蜜金->珊瑚朱->焦糖陶红，适合复古70s/海报大字与半调点阵",
        "stops": ["#FFE46B@0", "#FF8C42@0.48", "#D13B2F@1"],
        "space": "oklch",
        "route": "short",
        "easing": "none",
        "uniform_lightness": False,
        "shape": "linear",
        "angle": 175,
    },
    {
        "id": "warm_charcoal_stage",
        "name": "暖炭浓缩展台",
        "note": "暖可可深炭展台取代死黑，专为透明亚克力立牌与白色刀模反光设计",
        "stops": ["#382E2C@0", "#2E2625@0.55", "#211A19@1"],
        "space": "oklch",
        "route": "short",
        "easing": "smoothstep",
        "uniform_lightness": True,
        "shape": "radial",
        "angle": 180,
    },
    {
        "id": "gem_prism_holo",
        "name": "幻彩欧泊极光晶",
        "note": "V2.5.1 零白雾高彩度欧泊极光：薄荷青→电光冰蓝→长春花紫→兰花粉→玫粉（绝无白雾发灰）",
        "stops": ["#72FFD8@0", "#38E4FF@0.26", "#859BFF@0.56", "#EE8CEB@0.82", "#FF94D2@1"],
        "space": "oklch",
        "route": "short",
        "easing": "none",
        "uniform_lightness": False,
        "shape": "linear",
        "angle": 125,
    },
    {
        "id": "gem_ruby_cherry",
        "name": "熔融红宝石液态晶",
        "note": "V2.5.1 零白雾液态红宝石：亮玫瑰顶光→高饱和品红→深红宝石壁→底部亮粉焦散反光",
        "stops": ["#FF98C6@0", "#FF2478@0.28", "#B8084C@0.62", "#FF3D8E@0.88", "#FFC8E4@1"],
        "space": "oklch",
        "route": "short",
        "easing": "none",
        "uniform_lightness": False,
        "shape": "linear",
        "angle": 175,
    },
    {
        "id": "gem_aqua_sapphire",
        "name": "切割海蓝宝石钻",
        "note": "V2.5.1 锐利地平线切面蓝宝石：冰青→天蓝→47.5%纯白切面→50%深钴蓝折返→电光紫蓝→冰青",
        "stops": ["#B8F4FF@0", "#52C8FF@0.24", "#FFFFFF@0.475", "#1E36C4@0.50", "#5A4EF4@0.74", "#70F2FF@1"],
        "space": "oklch",
        "route": "short",
        "easing": "none",
        "uniform_lightness": False,
        "shape": "linear",
        "angle": 180,
    },
    {
        "id": "gem_peach_opal",
        "name": "蜜桃欧泊双色棱晶",
        "note": "V2.5.1 高彩度蜜桃欧泊：樱花粉→热玫粉→电光冰青→香槟暖金透光（零白雾零灰带）",
        "stops": ["#FFA8DE@0", "#FF4892@0.32", "#5CE6F8@0.72", "#FFE896@1"],
        "space": "oklch",
        "route": "short",
        "easing": "none",
        "uniform_lightness": False,
        "shape": "linear",
        "angle": 135,
    },
    {
        "id": "gem_honey_citrine",
        "name": "琥珀蜜糖黄晶",
        "note": "V2.5.1 高饱和焦糖琉璃黄晶：香槟金→蜂蜜琥珀→焦糖赤橙→莓红折返→柠檬晶底光",
        "stops": ["#FFF0A8@0", "#FFC442@0.24", "#F07818@0.56", "#E84858@0.82", "#FFF4B8@1"],
        "space": "oklch",
        "route": "short",
        "easing": "none",
        "uniform_lightness": False,
        "shape": "linear",
        "angle": 168,
    },
    {
        "id": "gem_amethyst_star",
        "name": "星光紫水晶极光",
        "note": "V2.5.1 零白雾星光紫水晶：电光兰花粉→紫晶核→冰蓝→薄荷星光焦散",
        "stops": ["#E2A4FF@0", "#845EFF@0.34", "#40D8FF@0.72", "#B8FFF2@1"],
        "space": "oklch",
        "route": "short",
        "easing": "none",
        "uniform_lightness": False,
        "shape": "linear",
        "angle": 135,
    },
]
SHADER_BY_ID = {s["id"]: s for s in MATERIAL_SHADERS}


def get_shader(shader_id: str) -> dict:
    key = str(shader_id).strip().lower().replace("-", "_")
    if key not in SHADER_BY_ID:
        raise ValueError(f"未知材质着色器: {shader_id}（可选: {', '.join(sorted(SHADER_BY_ID))}）")
    return dict(SHADER_BY_ID[key])


def list_shaders():
    return [dict(s) for s in MATERIAL_SHADERS]


def get_preset(preset_id: str) -> dict:
    key = str(preset_id).strip().upper()
    if key not in PRESET_BY_ID:
        raise ValueError(f"未知预设: {preset_id}（可用 presets 子命令查看）")
    return dict(PRESET_BY_ID[key])


def list_presets():
    return [dict(p) for p in PRESETS]


# ---------------------------------------------------------------------------
# 生成与导出编排
# ---------------------------------------------------------------------------

def _resolve_samples_count(samples, fmt, shape):
    if samples is not None:
        if not isinstance(samples, int) or isinstance(samples, bool) or samples < 2 or samples > 4096:
            raise ValueError("--samples 须为 2–4096 之间的整数")
        return samples
    if fmt == "css":
        return 64
    if fmt in ("png", "all"):
        return 257
    return 65


def _write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def generate_artifact(stops=None, preset=None, space=None, route=None, easing="none",
                      uniform_lightness=True, shape=None, angle=None, cx=0.5, cy=0.5,
                      width=1920, height=1080, samples=None, fmt="json", dither=True,
                      out=None, format=None, fade_edge=False, shader=None):
    """生成感知渐变全套产物; 返回可 JSON 序列化的 dict, PNG 文件按需写出。"""
    if format is not None:
        fmt = format
    fmt = str(fmt).lower()
    if fmt not in ("css", "svg", "png", "json", "all"):
        raise ValueError(f"未知导出格式: {fmt}（可选 css / svg / png / json / all）")
    preset_data = get_shader(shader) if shader else (get_preset(preset) if preset else None)
    if shader and uniform_lightness is True and "uniform_lightness" in preset_data:
        uniform_lightness = bool(preset_data["uniform_lightness"])
    if stops is None and preset_data is not None:
        stops = preset_data["stops"]
    if stops is None:
        raise ValueError("generate 需要 --stops、--preset 或 --shader")
    space = (space or (preset_data and preset_data.get("space")) or "oklch").lower()
    route = (route or (preset_data and preset_data.get("route")) or "short").lower()
    easing = (easing or "none").lower()
    if space not in SPACES:
        raise ValueError(f"尚不支持颜色算法: {space}（可选 {', '.join(SPACES)}）")
    if route not in ROUTES:
        raise ValueError(f"未知颜色路线: {route}（可选 {', '.join(ROUTES)}）")
    if easing not in EASINGS:
        raise ValueError(f"未知过渡节奏: {easing}（可选 {', '.join(EASINGS)}）")
    shape = (shape or (preset_data and preset_data.get("shape")) or "linear").lower()
    if shape not in SHAPES:
        raise ValueError(f"未知渐变形状: {shape}（可选 {', '.join(SHAPES)}）")
    if angle is None:
        angle = preset_data.get("angle", 90.0) if preset_data else 90.0
    angle = mod360(float(angle))
    cx = clamp01(float(cx if cx is not None else 0.5))
    cy = clamp01(float(cy if cy is not None else 0.5))
    if not isinstance(width, int) or not isinstance(height, int):
        raise ValueError("宽高须为整数")
    _validate_size(width, height)
    uniform_lightness = True if uniform_lightness is None else bool(uniform_lightness)
    parsed = parse_stops(stops)
    sample_count = _resolve_samples_count(samples, fmt, shape)
    dense = sample_gradient(parsed, space=space, route=route, easing=easing,
                            uniform_lightness=uniform_lightness, count=sample_count)
    if fade_edge:
        if shape != "radial":
            raise ValueError("--fade-edge 仅用于 --shape radial")
        # 边缘羽化：径向渐变最靠近矩形边的中点在 r≈0.707；在 r=0.65 之前
        # 用 smoothstep 把 alpha 平滑压到 0，避免深色星空底出现硬矩形接缝。
        for s in dense:
            r = float(s.get("t", s.get("pos", 0.0)))
            u = clamp((0.65 - r) / 0.30, 0.0, 1.0)
            fade = u * u * (3.0 - 2.0 * u)
            a_new = clamp01(float(s.get("alpha", 1.0)) * fade)
            s["alpha"] = round(a_new, 6)
            s["hex"] = _sample_hex(s["rgb"], a_new)
            s["hex8"] = _hex8(s["rgb"], a_new)
    geom = gradient_geometry(width, height, shape, angle, cx, cy)
    geom["width"] = width
    geom["height"] = height
    geom["_dither"] = bool(dither)
    geom["_mesh_stops"] = parsed
    css_data = build_css(dense, shape, angle, cx, cy, stops=parsed)
    tokens_data = paired_text_tokens(dense)

    png_bytes = None
    if fmt in ("png", "all"):
        png_bytes = render_png_bytes(dense, shape, geom, width, height, dither=bool(dither),
                                     mesh_stops=parsed)
    svg_text = None
    if fmt in ("svg", "all", "json"):
        if shape in ("conic", "mesh") and png_bytes is None:
            png_bytes_for_svg = render_png_bytes(dense, shape, geom, width, height,
                                                 dither=bool(dither), mesh_stops=parsed)
            svg_text = build_svg(dense, geom, width, height, png_bytes=png_bytes_for_svg)
        else:
            svg_text = build_svg(dense, geom, width, height, png_bytes=png_bytes)

    stop_list = [
        {
            "pos": round(float(s["pos"]), 6),
            "color": s.get("color", _sample_hex(s["rgb"], s["alpha"])),
            "rgb": list(s["rgb"]),
            "alpha": round(float(s["alpha"]), 6),
        }
        for s in parsed
    ]
    geom_out = {k: (round(v, 6) if isinstance(v, float) else v)
                for k, v in geom.items() if not k.startswith("_")}
    result = {
        "ok": True,
        "cmd": "generate",
        "version": VERSION,
        "params": {
            "space": space,
            "route": route,
            "easing": easing,
            "uniform_lightness": uniform_lightness,
            "shape": shape,
            "angle": round(angle, 6),
            "cx": cx,
            "cy": cy,
            "width": width,
            "height": height,
            "samples": sample_count,
            "format": fmt,
            "dither": bool(dither),
            "fade_edge": bool(fade_edge),
        },
        "preset": preset_data["id"] if preset_data else None,
        "stops": stop_list,
        "baked_count": sample_count,
        "samples": dense,
        "background": css_data["background"],
        "css": css_data["css"],
        "tokens": tokens_data["tokens"],
        "token_css": tokens_data["token_css"],
        "contrast": tokens_data["contrast"],
        "min_contrast": tokens_data["min_contrast"],
        "geometry": geom_out,
    }
    if svg_text is not None:
        result["svg"] = svg_text

    files = {}
    if fmt == "all":
        if png_bytes is None:
            png_bytes = render_png_bytes(dense, shape, geom, width, height, dither=bool(dither),
                                         mesh_stops=parsed)
        if out:
            raw = str(out)
            out_path = Path(raw)
            if raw.endswith(("/", "\\")) or out_path.is_dir():
                base = out_path / "gradient"
            else:
                base = out_path
                if base.suffix.lower() in (".css", ".svg", ".png", ".json"):
                    base = base.with_suffix("")
            css_path = Path(str(base) + ".css")
            svg_path = Path(str(base) + ".svg")
            png_path = Path(str(base) + ".png")
            _write_text(css_path, css_data["css"])
            _write_text(svg_path, svg_text)
            png_path.parent.mkdir(parents=True, exist_ok=True)
            png_path.write_bytes(png_bytes)
            files = {"css": str(css_path), "svg": str(svg_path), "png": str(png_path)}
            result["out"] = str(base)
            result["files"] = files
        else:
            result["png_base64"] = base64.b64encode(png_bytes).decode("ascii")
    elif out:
        raw = str(out)
        out_path = Path(raw)
        if raw.endswith(("/", "\\")) or out_path.is_dir():
            ext = "json" if fmt == "json" else fmt
            out_path = out_path / f"gradient.{ext}"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "png":
            if png_bytes is None:
                png_bytes = render_png_bytes(dense, shape, geom, width, height, dither=bool(dither),
                                             mesh_stops=parsed)
            out_path.write_bytes(png_bytes)
        elif fmt == "svg":
            _write_text(out_path, svg_text)
        elif fmt == "css":
            _write_text(out_path, css_data["css"])
        else:
            payload = dict(result)
            payload["out"] = str(out_path)
            out_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        result["out"] = str(out_path)

    if png_bytes is not None and (fmt in ("png", "json") or (fmt == "all" and not out)):
        result["png_base64"] = base64.b64encode(png_bytes).decode("ascii")
    return result


# ---------------------------------------------------------------------------
# 图片渐变提取(缩略图 + 横向/纵向切片中位数 + 尖峰清理 + 双轴评分)
# ---------------------------------------------------------------------------

_EXTRACT_MAX_SIDE = 192
_RGB_DISTANCE = math.sqrt(3.0) * 255.0


def _load_rgba_image(path):
    from PIL import Image
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"图片不存在: {path}")
    try:
        img = Image.open(p)
        img = img.convert("RGBA")
    except Exception as exc:
        raise ValueError(f"无法读取图片 {path}: {exc}") from exc
    import numpy as np
    arr = np.asarray(img, dtype=np.uint8).copy()
    if arr.ndim != 3 or arr.shape[2] < 4:
        raise ValueError("图片像素数据格式无效")
    return arr, int(img.width), int(img.height)


def _median(values):
    vals = sorted(float(v) for v in values)
    n = len(vals)
    if n == 0:
        return 0.0
    mid = n // 2
    return vals[mid] if n % 2 else (vals[mid - 1] + vals[mid]) / 2.0


def _parse_region(region, width, height):
    if region is None:
        return {"x": 0, "y": 0, "width": width, "height": height}
    if isinstance(region, str):
        parts = [p for p in re.split(r"[\s,]+", region.strip()) if p]
        if len(parts) != 4:
            raise ValueError("--region 须为 x,y,width,height")
        vals = [float(p) for p in parts]
    elif isinstance(region, (list, tuple)) and len(region) == 4:
        vals = [float(v) for v in region]
    elif isinstance(region, dict):
        try:
            vals = [float(region[k]) for k in ("x", "y", "width", "height")]
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("取色区域须包含有效的 x、y、width、height") from exc
    else:
        raise ValueError("取色区域须包含有效的 x、y、width、height")
    if not all(math.isfinite(v) for v in vals) or vals[2] <= 0 or vals[3] <= 0:
        raise ValueError("取色区域须包含有效的 x、y、width、height 像素坐标")
    x0 = max(0, math.floor(vals[0]))
    y0 = max(0, math.floor(vals[1]))
    right = min(width, math.ceil(vals[0] + vals[2]))
    bottom = min(height, math.ceil(vals[1] + vals[3]))
    if right <= x0 or bottom <= y0:
        raise ValueError("取色区域没有落在图片内")
    return {"x": x0, "y": y0, "width": right - x0, "height": bottom - y0}


def _extract_profile(pixels, direction):
    import numpy as np
    horizontal = direction == "horizontal"
    length = pixels.shape[1] if horizontal else pixels.shape[0]
    # 切片数组: shape (length, depth, 3)
    slices = pixels.transpose(1, 0, 2) if horizontal else pixels
    profile = np.empty((length, 3), dtype=np.float64)
    spread_sum = 0.0
    for pos in range(length):
        sl = slices[pos]
        rep = np.median(sl, axis=0)
        profile[pos] = rep
        distances = np.linalg.norm(sl - rep[None, :], axis=1)
        spread_sum += float(np.median(distances)) / _RGB_DISTANCE
    cleaned = profile.copy()
    for i in range(1, length - 1):
        prev = profile[i - 1]
        nxt = profile[i + 1]
        expected = (prev + nxt) / 2.0
        if (np.linalg.norm(prev - nxt) < 0.06 * _RGB_DISTANCE and
                np.linalg.norm(profile[i] - expected) > 0.12 * _RGB_DISTANCE):
            cleaned[i] = expected
    variation = 0.0
    curvature = 0.0
    for i in range(1, length):
        variation += float(np.linalg.norm(cleaned[i] - cleaned[i - 1]))
    for i in range(1, length - 1):
        second = cleaned[i + 1] - 2.0 * cleaned[i] + cleaned[i - 1]
        curvature += max(0.0, float(np.linalg.norm(second)) - 3.5)
    minima = cleaned.min(axis=0)
    maxima = cleaned.max(axis=0)
    rg_range = float(np.linalg.norm(maxima - minima)) / _RGB_DISTANCE
    spread = spread_sum / length
    consistency = math.exp(-10.0 * spread)
    smoothness = math.exp(-3.0 * curvature / (variation + (length - 1) * 6.0 + 1.0))
    score = rg_range * (0.15 + 0.85 * consistency) * (0.2 + 0.8 * smoothness)
    return {
        "direction": direction,
        "profile": cleaned,
        "range": rg_range,
        "spread": spread,
        "consistency": consistency,
        "smoothness": smoothness,
        "score": score,
    }


def _read_profile(profile, position: float):
    index = clamp01(position) * (len(profile) - 1)
    left = int(math.floor(index))
    right = min(len(profile) - 1, int(math.ceil(index)))
    t = index - left
    return [float(profile[left][c] + (profile[right][c] - profile[left][c]) * t) for c in range(3)]


def extract_gradient_from_array(arr, count: int = 5, direction: str = "auto", region=None):
    import numpy as np
    if not isinstance(arr, np.ndarray) or arr.ndim != 3 or arr.shape[2] < 4:
        raise ValueError("图片须提供完整的 RGBA 像素数据")
    height, width = int(arr.shape[0]), int(arr.shape[1])
    if width < 1 or height < 1:
        raise ValueError("图片宽度和高度必须是正整数")
    if not isinstance(count, int) or isinstance(count, bool) or count < 3 or count > 12:
        raise ValueError("取色数量须为 3–12 之间的整数")
    if direction not in ("auto", "horizontal", "vertical"):
        raise ValueError("读取方向须为自动、横向或纵向")
    reg = _parse_region(region, width, height)
    rw, rh = reg["width"], reg["height"]
    scale = min(1.0, _EXTRACT_MAX_SIDE / max(rw, rh))
    tw = max(1, js_round(rw * scale))
    th = max(1, js_round(rh * scale))
    if tw == 1:
        sx = [reg["x"] + (rw - 1) // 2]
    else:
        sx = [reg["x"] + js_round(i / (tw - 1) * (rw - 1)) for i in range(tw)]
    if th == 1:
        sy = [reg["y"] + (rh - 1) // 2]
    else:
        sy = [reg["y"] + js_round(j / (th - 1) * (rh - 1)) for j in range(th)]
    crop = arr[sy][:, sx].astype(np.float64)
    alpha = crop[:, :, 3] / 255.0
    pixels = crop[:, :, :3] * alpha[:, :, None] + 255.0 * (1.0 - alpha[:, :, None])
    horizontal = _extract_profile(pixels, "horizontal")
    vertical = _extract_profile(pixels, "vertical")
    if direction == "horizontal":
        selected, other = horizontal, vertical
    elif direction == "vertical":
        selected, other = vertical, horizontal
    else:
        selected, other = (vertical, horizontal) if vertical["score"] > horizontal["score"] else (horizontal, vertical)
    solid = selected["range"] < 0.012 and selected["spread"] < 0.012
    confidence = 1.0 if solid else clamp01(0.05 + 0.95 * selected["consistency"] * selected["smoothness"])
    if direction == "auto" and not solid:
        dominance = selected["score"] / max(1e-12, selected["score"] + other["score"])
        confidence *= 0.65 + 0.35 * dominance
    confidence = round(confidence, 3)
    stops = []
    for index in range(count):
        pos = index / (count - 1)
        rgb = _read_profile(selected["profile"], pos)
        color = _hex6(rgb)
        stops.append({"pos": pos, "color": color, "hex": color})
    reading = "从左到右" if selected["direction"] == "horizontal" else "从上到下"
    if solid:
        description = "这片区域的颜色比较接近，已读取为近似单色渐变。可以继续修改颜色。"
    elif confidence < 0.65:
        description = (
            f"图片中的颜色变化比较复杂，已{reading}读取 {count} 个位置的候选配色。"
            "建议换个方向或手动调整色标。"
        )
    else:
        description = (
            f"已{reading}读取 {count} 个位置的候选配色。小面积前景已尽量忽略，仍可手动调整色标。"
        )
    return {
        "stops": stops,
        "direction": selected["direction"],
        "confidence": confidence,
        "description": description,
        "solid": solid,
        "scores": {
            "horizontal": round(horizontal["score"], 6),
            "vertical": round(vertical["score"], 6),
        },
    }


def extract_gradient(in_path, count: int = 5, direction: str = "auto", region=None,
                     space: str = "oklch", out_css=None):
    if not in_path:
        raise ValueError("extract 需要 --in 图片路径")
    space = (space or "oklch").lower()
    if space not in SPACES:
        raise ValueError(f"尚不支持颜色算法: {space}（可选 {', '.join(SPACES)}）")
    arr, width, height = _load_rgba_image(in_path)
    extracted = extract_gradient_from_array(arr, count=count, direction=direction, region=region)
    palette = [s["color"] for s in extracted["stops"]]
    dense = sample_gradient(palette, space=space, route="short", easing="none",
                            uniform_lightness=False, count=64)
    angle = 90.0 if extracted["direction"] == "horizontal" else 180.0
    css_data = build_css(dense, shape="linear", angle=angle, cx=0.5, cy=0.5)
    css_text = css_data["css"].replace(".bg-gradient", ".bg-extracted")
    result = {
        "ok": True,
        "cmd": "extract",
        "version": VERSION,
        "source": str(in_path),
        "width": width,
        "height": height,
        "count": count,
        "stops_count": count,
        "space": space,
        "direction": extracted["direction"],
        "angle": 90.0 if extracted["direction"] == "horizontal" else 180.0,
        "confidence": extracted["confidence"],
        "description": extracted["description"],
        "solid": extracted["solid"],
        "scores": extracted["scores"],
        "stops": extracted["stops"],
        "background": css_data["background"],
        "css": css_text,
    }
    if out_css:
        css_path = Path(out_css)
        _write_text(css_path, css_text + "\n")
        result["out_css"] = str(css_path)
    return result


# ---------------------------------------------------------------------------
# 图片重着色(skycolor 保亮度染色 / tonal 灰度映射)
# ---------------------------------------------------------------------------

_RECOLOR_CACHE = {}


def _recolor_tables():
    if _RECOLOR_CACHE:
        return _RECOLOR_CACHE
    import numpy as np
    decode_lut = np.array([decode_srgb(i / 255.0) for i in range(256)], dtype=np.float64)
    enc_idx = np.arange(65536, dtype=np.float64) / 65535.0
    enc_vals = np.where(
        enc_idx <= 0.0031308,
        12.92 * enc_idx,
        1.055 * np.power(np.maximum(enc_idx, 0.0), 1.0 / 2.4) - 0.055,
    )
    encode_lut = np.clip(np.floor(255.0 * enc_vals + 0.5), 0, 255).astype(np.uint8)
    boundaries = np.array(
        [decode_srgb((i + 0.5 - 1e-9) / 255.0) for i in range(255)], dtype=np.float64
    )
    _RECOLOR_CACHE.update({
        "decode": decode_lut,
        "encode": encode_lut,
        "boundaries": boundaries,
    })
    return _RECOLOR_CACHE


def _recolor_gray_bytes(y, tables):
    import numpy as np
    idx = np.clip(np.floor(np.clip(y, 0.0, 1.0) * 65535.0 + 0.5).astype(np.int32), 0, 65535)
    g0 = tables["encode"][idx].astype(np.int32)
    gb = tables["boundaries"]
    low_idx = np.clip(g0 - 1, 0, 254)
    high_idx = np.clip(g0, 0, 254)
    low = (g0 > 0) & (y < gb[low_idx])
    high = (g0 < 255) & (y >= gb[high_idx])
    return np.where(low, g0 - 1, np.where(high, g0 + 1, g0)).astype(np.int32)


def _recolor_encode(mixed, tables):
    import numpy as np
    idx = np.clip(np.floor(np.clip(mixed, 0.0, 1.0) * 65535.0 + 0.5).astype(np.int32), 0, 65535)
    return tables["encode"][idx]


def _palette_lut(parsed_stops, size: int = 512):
    import numpy as np
    table = np.zeros((size, 3), dtype=np.float64)
    index = 0
    n = len(parsed_stops)
    for step in range(size):
        position = step / (size - 1)
        while index < n - 2 and parsed_stops[index + 1]["pos"] <= position:
            index += 1
        first = parsed_stops[index]
        second = parsed_stops[min(index + 1, n - 1)]
        if second["pos"] == first["pos"]:
            amount = 1.0
        else:
            amount = clamp01((position - first["pos"]) / (second["pos"] - first["pos"]))
        row = []
        for c in range(3):
            encoded = (first["rgb"][c] + (second["rgb"][c] - first["rgb"][c]) * amount) / 255.0
            row.append(decode_srgb(encoded))
        y = linear_y(row)
        for c in range(3):
            table[step, c] = row[c] / y - 1.0 if y > 1e-7 else 0.0
    return table


def _tonal_lut(parsed_stops):
    import numpy as np
    rgb_table = np.zeros((256, 3), dtype=np.uint8)
    lin_table = np.zeros((256, 3), dtype=np.float64)
    index = 0
    n = len(parsed_stops)
    for gray in range(256):
        t = gray / 255.0
        while index < n - 2 and parsed_stops[index + 1]["pos"] <= t:
            index += 1
        first = parsed_stops[index]
        second = parsed_stops[min(index + 1, n - 1)]
        if first["pos"] == second["pos"]:
            factor = 1.0
        else:
            factor = clamp01((t - first["pos"]) / (second["pos"] - first["pos"]))
        for c in range(3):
            value = max(0, min(255, int(js_round(first["rgb"][c] + (second["rgb"][c] - first["rgb"][c]) * factor))))
            rgb_table[gray, c] = value
            lin_table[gray, c] = decode_srgb(value / 255.0)
    return rgb_table, lin_table


def _read_lut_row(table, t: float):
    size = len(table)
    position = clamp01(t) * (size - 1)
    first = int(math.floor(position))
    second = min(size - 1, first + 1)
    amount = position - first
    return [float(table[first][c] + (table[second][c] - table[first][c]) * amount) for c in range(3)]


def _scope_row_weights(height: int, scope: str, feather: float):
    import numpy as np
    positions = np.zeros(height, dtype=np.float64) if height == 1 else np.arange(height, dtype=np.float64) / (height - 1)
    if scope != "top":
        return np.ones(height, dtype=np.float64)
    if feather <= 0.0:
        return np.where(positions < 1.0, 1.0, 0.0)
    start = max(0.0, 1.0 - feather)
    t = np.clip((positions - start) / (1.0 - start), 0.0, 1.0)
    smooth = t * t * (3.0 - 2.0 * t)
    return 1.0 - smooth


def recolor_rgba(arr, stops, mode: str = "skycolor", scope: str = "full",
                 strength: float = 0.85, feather: float = 0.45):
    import numpy as np
    if not isinstance(arr, np.ndarray) or arr.ndim != 3 or arr.shape[2] < 4:
        raise ValueError("图片须提供完整的 RGBA 像素数据")
    if arr.shape[0] < 1 or arr.shape[1] < 1:
        raise ValueError("图片宽度和高度必须是正整数")
    mode_raw = str(mode or "skycolor").lower()
    aliases = {"skycolor-top": ("skycolor", "top"), "map": ("tonal", "full"),
               "topmap": ("tonal", "top"), "tonal": ("tonal", None)}
    if mode_raw == "skycolor":
        mode_norm = "skycolor"
    elif mode_raw in aliases:
        mode_norm, implied_scope = aliases[mode_raw]
        if implied_scope and str(scope or "full").lower() == "full":
            scope = implied_scope
    else:
        raise ValueError("图片试色方式须为 skycolor 或 tonal")
    scope = str(scope or "full").lower()
    if scope not in ("full", "top"):
        raise ValueError("试色范围须为 full 或 top")
    try:
        strength = float(strength)
        feather = float(feather)
    except (TypeError, ValueError) as exc:
        raise ValueError("试色强度与羽化须为有效数字") from exc
    if not math.isfinite(strength) or strength < 0.0 or strength > 1.0:
        raise ValueError("试色强度须在 0–1 之间")
    if not math.isfinite(feather) or feather < 0.0 or feather > 1.0:
        raise ValueError("羽化须在 0–1 之间")
    parsed = parse_stops(stops)
    height, width = int(arr.shape[0]), int(arr.shape[1])
    source = arr[:, :, :4].astype(np.uint8)
    out = source.copy()
    if strength == 0.0:
        return out
    tables = _recolor_tables()
    decode = tables["decode"]
    original_rgb = source[:, :, :3]
    lin_rgb = decode[original_rgb]
    y_map = 0.2126 * lin_rgb[:, :, 0] + 0.7152 * lin_rgb[:, :, 1] + 0.0722 * lin_rgb[:, :, 2]
    weights = _scope_row_weights(height, scope, feather)
    amount_rows = np.clip(strength * weights, 0.0, 1.0)

    if mode_norm == "skycolor":
        table = _palette_lut(parsed)
        ramp_end = 1.0 - feather if scope == "top" and feather > 0.0 else 1.0
        positions = np.zeros(height, dtype=np.float64) if height == 1 else np.arange(height, dtype=np.float64) / (height - 1)
        for row in range(height):
            amount = float(amount_rows[row])
            if amount <= 0.0:
                continue
            pos = positions[row]
            t_col = pos / ramp_end if scope == "top" and ramp_end > 0 else pos
            colour = _read_lut_row(table, t_col)
            y_row = y_map[row]
            lin_row = lin_rgb[row]
            chroma = np.ones(width, dtype=np.float64)
            for c in range(3):
                delta = y_row * colour[c]
                pos_delta = delta > 0.0
                neg_delta = delta < 0.0
                if np.any(pos_delta):
                    ratio = (1.0 - y_row[pos_delta]) / delta[pos_delta]
                    chroma[pos_delta] = np.minimum(chroma[pos_delta], ratio)
                if np.any(neg_delta):
                    ratio = y_row[neg_delta] / (-delta[neg_delta])
                    chroma[neg_delta] = np.minimum(chroma[neg_delta], ratio)
            tinted = y_row[:, None] + y_row[:, None] * np.array(colour)[None, :] * chroma[:, None]
            mixed = lin_row + (tinted - lin_row) * amount
            out[row, :, :3] = _recolor_encode(mixed, tables)
        return out

    rgb_table, lin_table = _tonal_lut(parsed)
    gray_map = _recolor_gray_bytes(y_map, tables)
    for row in range(height):
        amount = float(amount_rows[row])
        if amount <= 0.0:
            continue
        gray_row = gray_map[row]
        lin_row = lin_rgb[row]
        mapped_rgb = rgb_table[gray_row]
        if amount >= 1.0 - 1e-12:
            out[row, :, :3] = mapped_rgb
        else:
            mapped_lin = lin_table[gray_row]
            mixed = lin_row + (mapped_lin - lin_row) * amount
            out[row, :, :3] = _recolor_encode(mixed, tables)
    return out


def recolor_image(in_path, stops, mode: str = "skycolor", scope: str = "full",
                  strength: float = 0.85, feather: float = 0.45, out_path=None):
    if not in_path:
        raise ValueError("recolor 需要 --in 图片路径")
    if stops is None:
        raise ValueError("recolor 需要 --stops 渐变颜色")
    arr, width, height = _load_rgba_image(in_path)
    out_arr = recolor_rgba(arr, stops, mode=mode, scope=scope, strength=strength, feather=feather)
    result = {
        "ok": True,
        "cmd": "recolor",
        "version": VERSION,
        "source": str(in_path),
        "width": width,
        "height": height,
        "pixels": width * height,
        "mode": mode,
        "scope": scope,
        "strength": float(strength),
        "feather": float(feather),
        "stops": [
            {"pos": round(float(s["pos"]), 6), "color": s.get("color", _hex6(s["rgb"])), "hex": s.get("color", _hex6(s["rgb"]))}
            for s in parse_stops(stops)
        ],
    }
    # 统计输出相对源的线性亮度偏移(供 skycolor 保亮度验证)
    import numpy as np
    from PIL import Image
    tables = _recolor_tables()
    decode = tables["decode"]
    src_lin = decode[arr[:, :, :3]]
    out_lin = decode[out_arr[:, :, :3]]
    src_y = 0.2126 * src_lin[:, :, 0] + 0.7152 * src_lin[:, :, 1] + 0.0722 * src_lin[:, :, 2]
    out_y = 0.2126 * out_lin[:, :, 0] + 0.7152 * out_lin[:, :, 1] + 0.0722 * out_lin[:, :, 2]
    delta = np.abs(out_y - src_y)
    result["luminance_delta"] = {
        "mean": round(float(delta.mean()), 6),
        "max": round(float(delta.max()), 6),
    }
    if out_path:
        out_pth = Path(out_path)
        out_pth.parent.mkdir(parents=True, exist_ok=True)
        img = Image.fromarray(out_arr, "RGBA")
        img.save(out_pth, format="PNG")
        result["out"] = str(out_pth)
        result["bytes"] = out_pth.stat().st_size
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

class CliError(Exception):
    def __init__(self, message: str, code: str = "INVALID_ARGUMENT"):
        super().__init__(message)
        self.code = code


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise CliError(f"参数错误: {message}", code="CLI_ERROR")


def _add_common_space_args(p):
    p.add_argument("--space", choices=SPACES, default=None)
    p.add_argument("--route", choices=ROUTES, default=None)
    p.add_argument("--easing", choices=EASINGS, default="none")
    p.add_argument("--uniform-lightness", dest="uniform_lightness", action="store_true")
    p.add_argument("--no-uniform-lightness", dest="uniform_lightness", action="store_false")
    p.set_defaults(uniform_lightness=True)


_HELP_EPILOG = (
    "示例:\n"
    "  # #RRGGBBAA@pos 透明色标（线性淡出）\n"
    "  python scripts/gradient_engine.py generate --stops \"#0D1016FF@0,#0D101600@0.62,#FF5D8FCC@1\" "
    "--shape linear --format css --out fade.css\n"
    "  # 径向边缘羽化：在 r<=0.65 处 alpha 归零，深色星空底无矩形硬边\n"
    "  python scripts/gradient_engine.py generate --stops \"#0D1016FF@0,#0D1016FF@0.85\" "
    "--shape radial --fade-edge --format png --width 1080 --height 1080 --out stars.png\n"
)


def build_parser():
    parser = _ArgumentParser(
        prog="gradient_engine.py", description="Artboard 感知渐变引擎",
        epilog=_HELP_EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command")

    pg = sub.add_parser(
        "generate", help="生成感知渐变并导出 CSS / SVG / PNG / JSON",
        epilog=_HELP_EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    pg.add_argument("--stops", default=None, help="色标, 如 '#9383CA,#F6E9BF' 或 'color@0.5'")
    pg.add_argument("--preset", default=None, help="预设 ID, 如 G01 / M01")
    pg.add_argument("--shader", default=None, help="商业材质着色器 ID, 如 iridescent_foil / chrome_horizon")
    _add_common_space_args(pg)
    pg.add_argument("--shape", choices=SHAPES, default=None)
    pg.add_argument("--angle", type=float, default=None)
    pg.add_argument("--cx", type=float, default=0.5)
    pg.add_argument("--cy", type=float, default=0.5)
    pg.add_argument("--samples", type=int, default=None)
    pg.add_argument("--format", dest="fmt", choices=("css", "svg", "png", "json", "all"), default="json")
    pg.add_argument("--width", type=int, default=1920)
    pg.add_argument("--height", type=int, default=1080)
    pg.add_argument("--fade-edge", dest="fade_edge", action="store_true",
                    help="radial 专用：在 r<=0.65 处把 alpha 平滑压到 0，消除矩形硬边")
    pg.add_argument("--dither", dest="dither", action="store_true")
    pg.add_argument("--no-dither", dest="dither", action="store_false")
    pg.set_defaults(dither=True)
    pg.add_argument("--out", default=None)
    pg.set_defaults(func=_cmd_generate)

    ps = sub.add_parser("sample", help="输出 N 个采样色标与亮度/灰阶信息")
    ps.add_argument("--stops", default=None)
    _add_common_space_args(ps)
    ps.add_argument("--samples", "--count", dest="samples", type=int, default=8)
    ps.set_defaults(func=_cmd_sample)

    pe = sub.add_parser("extract", help="从图片提取候选渐变色标")
    pe.add_argument("--in", dest="in_path", default=None)
    pe.add_argument("--stops-count", "--count", dest="stops_count", type=int, default=5)
    pe.add_argument("--space", choices=SPACES, default="oklch")
    pe.add_argument("--direction", choices=("auto", "horizontal", "vertical"), default="auto")
    pe.add_argument("--region", default=None)
    pe.add_argument("--out-css", dest="out_css", default=None)
    pe.add_argument("--out", default=None)
    pe.set_defaults(func=_cmd_extract)

    pr = sub.add_parser("recolor", help="用渐变对图片重着色")
    pr.add_argument("--in", dest="in_path", default=None)
    pr.add_argument("--stops", default=None)
    pr.add_argument("--mode", choices=("skycolor", "tonal"), default="skycolor")
    pr.add_argument("--scope", choices=("full", "top"), default="full")
    pr.add_argument("--strength", type=float, default=0.85)
    pr.add_argument("--feather", type=float, default=0.45)
    pr.add_argument("--out", default=None)
    pr.set_defaults(func=_cmd_recolor)

    pp = sub.add_parser("presets", help="列出内置预设 G01–G24 / M01–M04")
    pp.set_defaults(func=_cmd_presets)
    psh = sub.add_parser("shaders", help="列出 V2.4 商业材质/氛围渐变着色器")
    psh.set_defaults(func=_cmd_shaders)
    return parser


def _cmd_generate(args):
    return generate_artifact(
        stops=args.stops, preset=args.preset, space=args.space, route=args.route,
        easing=args.easing, uniform_lightness=args.uniform_lightness, shape=args.shape,
        angle=args.angle, cx=args.cx, cy=args.cy, width=args.width, height=args.height,
        samples=args.samples, fmt=args.fmt, dither=args.dither, out=args.out,
        fade_edge=bool(getattr(args, "fade_edge", False)),
        shader=getattr(args, "shader", None),
    )


def _cmd_sample(args):
    if not args.stops:
        raise ValueError("sample 需要 --stops")
    count = args.samples
    if not isinstance(count, int) or isinstance(count, bool) or count < 2 or count > 16385:
        raise ValueError("采样数量须为 2–16385 之间的整数")
    parsed = parse_stops(args.stops)
    samples = sample_gradient(
        parsed, space=args.space or "oklch", route=args.route or "short",
        easing=args.easing, uniform_lightness=args.uniform_lightness, count=count,
    )
    return {
        "ok": True,
        "cmd": "sample",
        "version": VERSION,
        "space": args.space or "oklch",
        "route": args.route or "short",
        "easing": args.easing,
        "uniform_lightness": bool(args.uniform_lightness),
        "count": len(samples),
        "stops": samples,
    }


def _cmd_extract(args):
    out_css = args.out_css or args.out
    result = extract_gradient(
        args.in_path, count=args.stops_count, direction=args.direction, region=args.region,
        space=args.space, out_css=out_css,
    )
    if args.out_css and args.out and str(args.out_css) != str(args.out):
        css_path = Path(args.out)
        _write_text(css_path, result["css"] + "\n")
        result["out"] = str(css_path)
    return result


def _cmd_recolor(args):
    if not args.out:
        raise ValueError("recolor 需要 --out 输出 PNG 路径")
    return recolor_image(
        args.in_path, args.stops, mode=args.mode, scope=args.scope,
        strength=args.strength, feather=args.feather, out_path=args.out,
    )


def _cmd_presets(args):
    items = list_presets()
    return {
        "ok": True,
        "cmd": "presets",
        "version": VERSION,
        "count": len(items),
        "items": items,
    }


def _cmd_shaders(args):
    items = list_shaders()
    return {
        "ok": True,
        "cmd": "shaders",
        "version": VERSION,
        "count": len(items),
        "items": items,
    }


def _emit(obj):
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    data = (text + "\n").encode("utf-8")
    try:
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    except AttributeError:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()


def main(argv=None):
    parser = build_parser()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    cmd_name = raw_argv[0] if raw_argv and raw_argv[0] in ("generate", "sample", "extract", "recolor", "presets", "shaders") else None
    try:
        args = parser.parse_args(argv)
        cmd_name = getattr(args, "command", None)
        if not getattr(args, "func", None):
            raise CliError("请指定子命令: generate | sample | extract | recolor | presets | shaders", code="MISSING_COMMAND")
        result = args.func(args)
        _emit(result)
        return 0
    except CliError as exc:
        _emit({"ok": False, "cmd": cmd_name, "error": exc.code, "message": str(exc)})
        return 1
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        if code == 0:
            return 0
        _emit({"ok": False, "cmd": cmd_name, "error": "CLI_ERROR", "message": "参数解析失败"})
        return 1
    except FileNotFoundError as exc:
        _emit({"ok": False, "cmd": cmd_name, "error": "FILE_NOT_FOUND", "message": str(exc)})
        return 1
    except Exception as exc:  # noqa: BLE001 - CLI 错误必须保持单行 JSON 合同
        _emit({
            "ok": False,
            "cmd": cmd_name,
            "error": "INVALID_ARGUMENT" if isinstance(exc, ValueError) else "ENGINE_ERROR",
            "message": str(exc),
            "type": type(exc).__name__,
        })
        return 1


generate = generate_artifact
extract_image_gradient = extract_gradient_from_array

if __name__ == "__main__":
    sys.exit(main())

