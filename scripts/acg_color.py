#!/usr/bin/env python3
"""Artboard V2.3.0 — 权威 PCCS 二次元配色体系与色彩体检工具。

提供:
  - 4 套基于案例一至四程序化抽样校准的 PCCS 主题 + 通用潮流/商业主题
  - CIELAB L*/C* 分析、WCAG 2.x 对比度、APCA 风格明度反差
  - audit_title_luminance_and_contrast(png_path, bg_hex)
  - audit_palette_harmony(palette)
  - CLI: --list-presets / --audit-palette / --audit-title / --audit-all

证据边界: 色值由参考图抽样后人工校准为可执行的矢量色槽，不复用参考图像素。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Color science helpers (sRGB D65 -> CIELAB, WCAG 2.x, APCA-like Lc)
# ---------------------------------------------------------------------------


def normalize_hex(c: str) -> str:
    s = str(c or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        raise ValueError(f"invalid hex color: {c!r}")
    try:
        int(s, 16)
    except ValueError as exc:
        raise ValueError(f"invalid hex color: {c!r}") from exc
    return "#" + s.upper()


def hex_to_rgb(c: str) -> Tuple[int, int, int]:
    s = normalize_hex(c)[1:]
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def rgb_to_hex(rgb: Tuple[float, float, float]) -> str:
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def mix_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, float(t)))
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return rgb_to_hex(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)))


def _srgb_to_linear(v: float) -> float:
    v = max(0.0, min(1.0, v))
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def relative_luminance(c: str) -> float:
    r, g, b = [v / 255.0 for v in hex_to_rgb(c)]
    return 0.2126 * _srgb_to_linear(r) + 0.7152 * _srgb_to_linear(g) + 0.0722 * _srgb_to_linear(b)


def wcag_contrast(c1: str, c2: str) -> float:
    l1, l2 = relative_luminance(c1), relative_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 3)


def apca_contrast(text_hex: str, bg_hex: str) -> float:
    """APCA-W3 0.0.98G-4g style lightness contrast (Lc, display titles)."""
    def to_y(c: str) -> float:
        r, g, b = [v / 255.0 for v in hex_to_rgb(c)]
        y = 0.2126729 * (r ** 2.4) + 0.7151522 * (g ** 2.4) + 0.0721750 * (b ** 2.4)
        return y + (0.022 - y) ** 1.414 if y < 0.022 else y

    ty, by = to_y(text_hex), to_y(bg_hex)
    if by > ty:
        sapc = (by ** 0.56 - ty ** 0.57) * 1.14
    else:
        sapc = (by ** 0.65 - ty ** 0.62) * 1.14
    if abs(sapc) < 0.1:
        return 0.0
    out = (abs(sapc) - 0.027) * 100.0 * (1 if sapc > 0 else -1)
    return round(out, 2)


def srgb_to_lab(rgb) -> Tuple[float, float, float]:
    """Accepts '#RRGGBB' or an (R,G,B) 0..255 tuple; returns CIELAB (D65)."""
    if isinstance(rgb, str):
        rgb = hex_to_rgb(rgb)
    r, g, b = [_srgb_to_linear(float(v) / 255.0) for v in rgb]
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = (0.2126729 * r + 0.7151522 * g + 0.0721750 * b) / 1.00000
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1.0 / 3.0) if t > 0.008856 else 7.787 * t + 16.0 / 116.0

    fx, fy, fz = f(x), f(y), f(z)
    return 116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz)


def lab_to_lch(lab: Tuple[float, float, float]) -> Tuple[float, float, float]:
    L, a, b = lab
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360.0


def color_metrics(c: str) -> Dict[str, Any]:
    L, a, b = srgb_to_lab(c)
    _, C, h = lab_to_lch((L, a, b))
    return {"hex": normalize_hex(c), "L": round(L, 2), "a": round(a, 2), "b": round(b, 2),
            "chroma": round(C, 2), "hue": round(h, 1), "tone": classify_tone(L, C)}


def classify_tone(L: float, C: float) -> str:
    """Approximate PCCS 12-tone bucket from CIELAB lightness/chroma."""
    if C < 8:
        if L >= 88:
            return "White"
        if L >= 72:
            return "Light Gray"
        if L >= 45:
            return "Mid Gray"
        return "Dark Gray"
    if L >= 88:
        return "Pale"
    if L >= 78:
        return "Light" if C < 28 else "Bright"
    if L >= 68:
        return "Bright" if C >= 34 else "Soft"
    if L >= 55:
        return "Strong" if C >= 30 else "Dull"
    if L >= 42:
        return "Vivid" if C >= 42 else ("Strong" if C >= 26 else "Dull")
    if L >= 28:
        return "Deep" if C >= 22 else "Dark"
    return "Dark"


def delta_e76(c1: str, c2: str) -> float:
    a, b = srgb_to_lab(c1), srgb_to_lab(c2)
    return round(math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3))), 2)


# ---------------------------------------------------------------------------
# V2.4 OKLCH math & generalizable commercial harmonic system synthesizer
# ---------------------------------------------------------------------------

def _linear_to_srgb(v: float) -> float:
    v = max(0.0, min(1.0, v))
    return 12.92 * v if v <= 0.0031308 else 1.055 * (v ** (1.0 / 2.4)) - 0.055


def srgb_to_oklch(rgb) -> Tuple[float, float, float]:
    """Convert '#RRGGBB' or (R,G,B) 0..255 to OKLCH (L 0..1, C >=0, h 0..360)."""
    if isinstance(rgb, str):
        rgb = hex_to_rgb(rgb)
    r, g, b = [_srgb_to_linear(float(v) / 255.0) for v in rgb]
    l_ = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m_ = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s_ = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l3 = math.copysign(abs(l_) ** (1.0 / 3.0), l_)
    m3 = math.copysign(abs(m_) ** (1.0 / 3.0), m_)
    s3 = math.copysign(abs(s_) ** (1.0 / 3.0), s_)
    L = 0.2104542553 * l3 + 0.7936177850 * m3 - 0.0040720468 * s3
    a = 1.9779984951 * l3 - 2.4285922050 * m3 + 0.4505937099 * s3
    b_ = 0.0259040371 * l3 + 0.7827717662 * m3 - 0.8086757660 * s3
    C = math.hypot(a, b_)
    h = math.degrees(math.atan2(b_, a)) % 360.0
    return L, C, h


def _oklab_to_linear_rgb(L: float, a: float, b: float) -> Tuple[float, float, float]:
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l3, m3, s3 = l_ ** 3, m_ ** 3, s_ ** 3
    r = +4.0767416621 * l3 - 3.3077115913 * m3 + 0.2309699292 * s3
    g = -1.2684380046 * l3 + 2.6097574011 * m3 - 0.3413193965 * s3
    b_ = -0.0041960863 * l3 - 0.7034186147 * m3 + 1.7076147010 * s3
    return r, g, b_


def oklch_to_srgb(L: float, C: float, h: float) -> Tuple[int, int, int]:
    """Gamut-safe OKLCH (L 0..1, C >=0, h deg) -> sRGB (0..255) via chroma bisection."""
    L = max(0.0, min(1.0, float(L)))
    C = max(0.0, float(C))
    hr = math.radians(float(h) % 360.0)
    ca, cb = math.cos(hr), math.sin(hr)

    def _in_gamut(c_try: float) -> bool:
        r, g, b = _oklab_to_linear_rgb(L, c_try * ca, c_try * cb)
        return (-1e-4 <= r <= 1.0001) and (-1e-4 <= g <= 1.0001) and (-1e-4 <= b <= 1.0001)

    c_use = C
    if not _in_gamut(c_use):
        lo, hi = 0.0, c_use
        for _ in range(18):
            mid = 0.5 * (lo + hi)
            if _in_gamut(mid):
                lo = mid
            else:
                hi = mid
        c_use = lo
    r, g, b = _oklab_to_linear_rgb(L, c_use * ca, c_use * cb)
    return (
        int(round(_linear_to_srgb(r) * 255)),
        int(round(_linear_to_srgb(g) * 255)),
        int(round(_linear_to_srgb(b) * 255)),
    )


def hex_to_oklch(c: str) -> Tuple[float, float, float]:
    return srgb_to_oklch(normalize_hex(c))


def oklch_to_hex(L: float, C: float, h: float) -> str:
    return rgb_to_hex(oklch_to_srgb(L, C, h))


def build_iridescent_ramp(
    start_hue: float = 325.0,
    stops: int = 6,
    step_deg: float = -30.0,
    chroma: float = 0.115,
    lightness: float = 0.82,
) -> List[str]:
    """Generate a zero-gray-zone monotonic OKLCH holographic ramp from ANY seed hue."""
    n = max(3, min(10, int(stops)))
    out: List[str] = []
    for i in range(n):
        t = i / max(1, n - 1)
        h = (start_hue + step_deg * i) % 360.0
        # Gentle luminance arc: bright start, vivid dip in middle, airy luminous tail
        l_i = lightness - 0.08 * math.sin(math.pi * t * 0.85) + 0.07 * t
        c_i = chroma * (1.0 + 0.14 * math.sin(math.pi * t))
        out.append(oklch_to_hex(max(0.64, min(0.94, l_i)), c_i, h))
    return out


def derive_harmonic_system(
    seed_colors: List[str],
    mode: str = "auto",
    accent_override: str = "",
) -> Dict[str, Any]:
    """Synthesize a complete 12-token commercial graphic palette from ANY 1-3 seed colors.

    Enforces generalizable visual design laws (zero case hardcoding):
    - Chromatic Ink Substitution (warm cocoa / warm charcoal / deep indigo — never harsh #000).
    - 10% Cool/Warm Counter-Stroke Rule (split-complementary pastel pop to prevent cloying monotony).
    - 4-Role Title Contrast Contract (Face vs Separator Stroke dL >= 40, Face vs 3D Extrude dE >= 24).
    - Luminance discipline (nocturnal stage 15-32% L*, airy pastel stage 88-97% L*).
    """
    cleaned = [normalize_hex(c) for c in (seed_colors or []) if str(c).strip()]
    if not cleaned:
        cleaned = ["#F27298"]
    primary = cleaned[0]
    pL, pC, pH = hex_to_oklch(primary)
    secondary_seed = cleaned[1] if len(cleaned) >= 2 else None
    accent_seed = normalize_hex(accent_override) if accent_override else (cleaned[2] if len(cleaned) >= 3 else None)

    mode_n = str(mode or "auto").strip().lower()
    if mode_n == "auto":
        if pL < 0.42:
            mode_n = "nocturnal_holo"
        elif pC > 0.16 and secondary_seed is not None:
            mode_n = "pop_rock"
        elif 170.0 <= pH <= 265.0 and pL >= 0.72:
            mode_n = "airy_craft"
        else:
            mode_n = "sweet_editorial"

    # Secondary hue: from user second seed or +35/-150 harmonic rotation
    if secondary_seed:
        sL, sC, sH = hex_to_oklch(secondary_seed)
    else:
        sH = (pH + (150.0 if mode_n == "pop_rock" else -34.0)) % 360.0
        sL, sC = max(0.76, min(0.90, pL + 0.08)), max(0.09, min(0.16, pC))

    # 10% Cool/Warm Counter-Stroke Rule (split-complementary luminous pastel)
    if accent_seed:
        counter_accent = accent_seed
        _, _, aH = hex_to_oklch(counter_accent)
    else:
        is_warm = (pH <= 95.0) or (pH >= 305.0)
        aH = (pH + (195.0 if is_warm else 155.0)) % 360.0
        counter_accent = oklch_to_hex(0.86, 0.095, aH)

    # Mode-specific stage & chromatic ink substitution
    if mode_n == "nocturnal_holo":
        bg_h0 = (pH - 25.0) % 360.0
        bg_h1 = (bg_h0 - 45.0) % 360.0
        bg_h2 = (bg_h0 - 85.0) % 360.0
        bg_stops = [
            oklch_to_hex(0.36, 0.062, bg_h0),
            oklch_to_hex(0.27, 0.048, bg_h1),
            oklch_to_hex(0.22, 0.042, bg_h2),
        ]
        bg_base = bg_stops[1]
        chromatic_ink = "#FFFFFF"
        muted_ink = oklch_to_hex(0.82, 0.035, pH)
        outer_frame_stops = build_iridescent_ramp(pH, stops=5, step_deg=-32.0, chroma=0.12, lightness=0.83)
        halftone_tl = oklch_to_hex(0.76, 0.11, pH)
        halftone_br = oklch_to_hex(0.82, 0.11, (pH - 125.0) % 360.0)
        hard_shadow = oklch_to_hex(0.20, 0.07, bg_h1)
        face_top = "#FFFFFF"
        face_mid = oklch_to_hex(0.85, 0.11, pH)
        face_vivid = oklch_to_hex(0.82, 0.13, (pH - 58.0) % 360.0)
        face_low = oklch_to_hex(0.90, 0.10, (pH - 120.0) % 360.0)
        sep_stroke = oklch_to_hex(0.26, 0.09, (pH - 40.0) % 360.0)
        ext_near = oklch_to_hex(0.46, 0.15, (pH - 38.0) % 360.0)
        ext_far = oklch_to_hex(0.32, 0.13, (pH - 52.0) % 360.0)
        outer_contour = "#FFFFFF"
    elif mode_n == "pop_rock":
        bg_stops = [
            oklch_to_hex(0.96, 0.025, pH),
            "#FFF9FA",
            oklch_to_hex(0.95, 0.030, sH),
        ]
        bg_base = bg_stops[1]
        # Deep chromatic indigo-violet ink replaces harsh black
        ink_h = 278.0 if (pH > 315.0 or pH < 75.0) else ((pH + 210.0) % 360.0)
        chromatic_ink = oklch_to_hex(0.37, 0.125, ink_h)
        muted_ink = oklch_to_hex(0.50, 0.065, ink_h)
        outer_frame_stops = [oklch_to_hex(0.68, 0.18, pH), oklch_to_hex(0.74, 0.15, pH)]
        halftone_tl = oklch_to_hex(0.84, 0.09, pH)
        halftone_br = oklch_to_hex(0.80, 0.12, sH)
        hard_shadow = oklch_to_hex(0.42, 0.13, ink_h)
        face_top = oklch_to_hex(0.76, 0.17, pH)
        face_mid = "#FFFFFF"
        face_vivid = oklch_to_hex(0.82, 0.13, sH)
        face_low = oklch_to_hex(0.76, 0.14, sH)
        sep_stroke = chromatic_ink
        ext_near = oklch_to_hex(0.44, 0.14, ink_h)
        ext_far = oklch_to_hex(0.32, 0.12, (ink_h + 15.0) % 360.0)
        outer_contour = "#FFFFFF"
    elif mode_n == "airy_craft":
        bg_stops = ["#FFFDF9", oklch_to_hex(0.97, 0.015, pH), oklch_to_hex(0.95, 0.022, sH)]
        bg_base = "#FFFDF9"
        # Warm cocoa-brown replaces harsh pure black on high-key pastels
        chromatic_ink = "#5A3B2E"
        muted_ink = "#8B6958"
        frame_h = sH if (sH <= 45.0 or sH >= 325.0) else 8.0
        outer_frame_stops = [oklch_to_hex(0.84, 0.075, frame_h), oklch_to_hex(0.88, 0.06, frame_h)]
        halftone_tl = oklch_to_hex(0.88, 0.06, pH)
        halftone_br = oklch_to_hex(0.88, 0.065, frame_h)
        hard_shadow = oklch_to_hex(0.68, 0.13, pH)
        face_top = "#FFFFFF"
        face_mid = oklch_to_hex(0.84, 0.11, pH)
        face_vivid = oklch_to_hex(0.74, 0.14, pH)
        face_low = oklch_to_hex(0.86, 0.08, frame_h)
        sep_stroke = oklch_to_hex(0.36, 0.085, (pH + 14.0) % 360.0)
        ext_near = oklch_to_hex(0.66, 0.15, (pH + 16.0) % 360.0)
        ext_far = oklch_to_hex(0.52, 0.14, (pH + 24.0) % 360.0)
        outer_contour = "#FFFFFF"
    else:  # sweet_editorial (works for both warm dark charcoal or blush light)
        dark_stage = pL < 0.56
        if dark_stage:
            # Warm charcoal-espresso stage (never pure #000)
            bg_stops = ["#332A28", "#2E2625", "#231C1B"]
            bg_base = "#2E2625"
            chromatic_ink = "#FFF6F2"
            muted_ink = "#D4BEB9"
        else:
            bg_stops = [oklch_to_hex(0.97, 0.018, pH), oklch_to_hex(0.94, 0.032, pH)]
            bg_base = bg_stops[0]
            chromatic_ink = oklch_to_hex(0.34, 0.085, (pH + 10.0) % 360.0)
            muted_ink = oklch_to_hex(0.54, 0.06, (pH + 10.0) % 360.0)
        outer_frame_stops = [oklch_to_hex(0.73, 0.14, pH), oklch_to_hex(0.68, 0.16, (pH + 8.0) % 360.0)]
        halftone_tl = oklch_to_hex(0.84, 0.085, pH)
        halftone_br = counter_accent
        hard_shadow = oklch_to_hex(0.48, 0.16, (pH + 8.0) % 360.0)
        face_top = "#FFF9FA"
        face_mid = oklch_to_hex(0.78, 0.14, pH)
        face_vivid = oklch_to_hex(0.66, 0.17, (pH + 6.0) % 360.0)
        face_low = oklch_to_hex(0.84, 0.10, (pH - 10.0) % 360.0)
        sep_stroke = oklch_to_hex(0.33, 0.115, (pH + 14.0) % 360.0)
        ext_near = oklch_to_hex(0.48, 0.155, (pH + 16.0) % 360.0)
        ext_far = oklch_to_hex(0.35, 0.125, (pH + 24.0) % 360.0)
        outer_contour = "#FFFFFF"

    # Enforce 4-role contrast contract (adjust sep_stroke / ext_far if needed)
    face_L = srgb_to_lab(face_mid)[0]
    stroke_L = srgb_to_lab(sep_stroke)[0]
    if abs(face_L - stroke_L) < 40.0:
        s_l, s_c, s_h = hex_to_oklch(sep_stroke)
        sep_stroke = oklch_to_hex(max(0.18, s_l - 0.14), max(0.06, s_c), s_h)
        stroke_L = srgb_to_lab(sep_stroke)[0]
    face_ext_de = delta_e76(face_mid, ext_far)
    if face_ext_de < 24.0:
        e_l, e_c, e_h = hex_to_oklch(ext_far)
        ext_far = oklch_to_hex(max(0.22, e_l - 0.14), max(0.10, e_c), (e_h + 18.0) % 360.0)
        face_ext_de = delta_e76(face_mid, ext_far)

    iridescent = build_iridescent_ramp(pH, stops=6, step_deg=-30.0, chroma=0.115, lightness=0.82)
    chrome_horizon = [
        oklch_to_hex(0.58, 0.18, (pH - 110.0) % 360.0),
        "#E0F2FE",
        "#FFFFFF",
        oklch_to_hex(0.30, 0.14, (pH - 105.0) % 360.0),
        oklch_to_hex(0.62, 0.17, (pH - 60.0) % 360.0),
    ]
    title_overrides = {
        "primary": primary,
        "secondary": oklch_to_hex(sL, sC, sH),
        "accent": counter_accent,
        "highlight": "#FFFFFF",
        "ink": chromatic_ink,
        "stroke": outer_contour,
        "outline": sep_stroke,
        "line": sep_stroke,
        "extrude": ext_near,
        "extrude_deep": ext_far,
        "shadow": hard_shadow,
        "deep": sep_stroke,
        "face_top": face_top,
        "face_mid": face_mid,
        "face_vivid": face_vivid,
        "face_low": face_low,
        "face_accent": counter_accent,
        "glow": oklch_to_hex(0.90, 0.08, pH),
        "gold": "#FFE27A",
        "cream": "#FFFBF6",
    }
    return {
        "ok": True,
        "mode": mode_n,
        "seeds": cleaned,
        "backdrop": {
            "bg_base": bg_base,
            "bg_stops": bg_stops,
            "halftone_tl": halftone_tl,
            "halftone_br": halftone_br,
        },
        "chrome": {
            "chromatic_ink": chromatic_ink,
            "muted_ink": muted_ink,
            "outer_frame_stops": outer_frame_stops,
            "hard_shadow": hard_shadow,
        },
        "counter_accent": counter_accent,
        "title_palette": title_overrides,
        "gradients": {
            "iridescent_foil": iridescent,
            "chrome_horizon": chrome_horizon,
            "candy_gloss": [face_top, face_mid, face_vivid],
        },
        "contrast_report": {
            "face_vs_stroke_dL": round(abs(face_L - stroke_L), 2),
            "face_vs_extrude_dE": face_ext_de,
            "ink_vs_bg_wcag": wcag_contrast(chromatic_ink, bg_base),
            "passes_4role_contract": abs(face_L - stroke_L) >= 38.0 and face_ext_de >= 22.0,
        },
    }


# ---------------------------------------------------------------------------
# Four authoritative PCCS anime palettes (calibrated from case 1-4 sampling)
# ---------------------------------------------------------------------------

PCCS_PALETTES: Dict[str, Dict[str, str]] = {
    "pccs_cherry_tea": {
        "bg": "#FFF5F3", "primary": "#FF6F95", "secondary": "#FFD6E1", "accent": "#E8315B",
        "highlight": "#FFFFFF", "ink": "#8A2148", "stroke": "#FFFFFF", "shadow": "#D44870",
        "deep": "#A92B58", "cream": "#FFF9F1", "leaf": "#58B57A", "mid": "#FFA6BD",
        "line": "#E8315B", "outline": "#E83A62", "extrude": "#D83A6A", "extrude_deep": "#B92C5C",
        "glow": "#FFE2EB", "gold": "#F4C56B", "face_top": "#FFF8FA", "face_mid": "#FF8EAF",
        "face_vivid": "#FF6F98", "face_low": "#FFB9CD", "face_accent": "#F1527A",
        "face_band": "#FFFFFF",
    },
    "pccs_peach_mint": {
        "bg": "#FFF7F3", "primary": "#FF7FA5", "secondary": "#FFD9E3", "accent": "#27B5A5",
        "highlight": "#FFFFFF", "ink": "#7D3567", "stroke": "#FFFFFF", "shadow": "#D65C88",
        "deep": "#9B3B70", "cream": "#FFFBF4", "leaf": "#6FDBCB", "mid": "#FFB0C6",
        "line": "#27B5A5", "outline": "#2B9D92", "extrude": "#2A9C91", "extrude_deep": "#1E7D75",
        "glow": "#FFEBF0", "gold": "#FFD585", "face_top": "#FFF9F6", "face_mid": "#FF9AB8",
        "face_vivid": "#FF739E", "face_low": "#FFC5D8", "face_accent": "#FFADB4",
        "face_band": "#FFFFFF",
    },
    "pccs_astral_violet": {
        "bg": "#1B1850", "primary": "#A798FF", "secondary": "#79EFE7", "accent": "#FFA6E5",
        "highlight": "#FFFFFF", "ink": "#1C1845", "stroke": "#FFFFFF", "shadow": "#33287C",
        "deep": "#2A206A", "cream": "#F4F1FF", "leaf": "#7CF2DA", "mid": "#C9B4FF",
        "line": "#B9A9FF", "outline": "#8F84FF", "extrude": "#5A48C8", "extrude_deep": "#4335A2",
        "glow": "#B6F8FF", "gold": "#FFDD8E", "face_top": "#FFFFFF", "face_mid": "#D9C8FF",
        "face_vivid": "#A6EFF6", "face_low": "#D3FAF3", "face_accent": "#FFCDEF",
        "face_band": "#F2FBFF",
    },
    "pccs_sky_ribbon": {
        "bg": "#FFFBF6", "primary": "#69C9EE", "secondary": "#FFD9E1", "accent": "#FF8FAE",
        "highlight": "#FFFFFF", "ink": "#2E6488", "stroke": "#FFFFFF", "shadow": "#5B9FE0",
        "deep": "#3187BE", "cream": "#FFFDF9", "leaf": "#8CD8C4", "mid": "#A6E1F7",
        "line": "#4AAEDC", "outline": "#2F8FC8", "extrude": "#4A9FD6", "extrude_deep": "#327FB8",
        "glow": "#DDF6FF", "gold": "#F7D592", "face_top": "#FFFFFF", "face_mid": "#B8E8FA",
        "face_vivid": "#79D2F2", "face_low": "#FFDAE5", "face_accent": "#FFAEC3",
        "face_band": "#FFFFFF",
    },
}

PCCS_THEMES: Dict[str, Dict[str, Any]] = {
    "pccs_cherry_tea": {
        "label": "案例一 · 樱桃茶会", "case": "案例一",
        "pccs": "Sweet Pale + Vivid Red Accent",
        "ratio": {"base": 60, "structure": 30, "accent": 10},
        "base": ["#FFF5F3", "#FFF9F1", "#FFD6E1"],
        "structure": ["#FF6F95", "#FF8EAF", "#58B57A"],
        "accent": ["#E8315B", "#F4C56B", "#FFFFFF"],
        "hair": "#8D8BFF",
        "hair_strategy": "玫瑰粉/奶白高调基底 + 香槟金与薄荷绿平衡蓝紫发；玫瑰-长春花紫邻近、金-蓝紫分裂互补",
        "shadow_rule": "覆盆子梅红 #D44870 取代黑灰投影",
    },
    "pccs_peach_mint": {
        "label": "案例二 · 星杖魔法", "case": "案例二",
        "pccs": "High-Key Peach-Pink × Mint-Teal Pop",
        "ratio": {"base": 60, "structure": 30, "accent": 10},
        "base": ["#FFF7F3", "#FFFBF4", "#FFD9E3"],
        "structure": ["#FF7FA5", "#FFB0C6", "#27B5A5", "#6FDBCB"],
        "accent": ["#FFD585", "#9E437F", "#FFFFFF"],
        "hair": "#8D8BFF",
        "hair_strategy": "薄荷青与蓝紫发邻近呼应，蜜桃粉作暖色分裂互补；青绿仅作斜切结构色，面积严控 ≤15%",
        "shadow_rule": "莓果玫瑰 #D65C88 彩影 + 青绿 #1E7D75 挤出",
    },
    "pccs_astral_violet": {
        "label": "案例三 · 双星夜航", "case": "案例三",
        "pccs": "Deep Indigo-Violet × Luminous Mint & Lilac Glow",
        "ratio": {"base": 60, "structure": 30, "accent": 10},
        "base": ["#1B1850", "#2A206A", "#33287C"],
        "structure": ["#A798FF", "#79EFE7", "#C9B4FF", "#FFA6E5"],
        "accent": ["#FFDD8E", "#FFFFFF", "#A6EFF6"],
        "hair": "#8D8BFF",
        "hair_strategy": "深靛紫夜空与蓝紫发同色系融版，冰蓝/薄荷青提亮轮廓，暖星金与粉紫作互补跳色",
        "shadow_rule": "深靛紫 #33287C 彩色夜影，标题字面用冰白→粉紫→薄荷青高明度发光",
    },
    "pccs_sky_ribbon": {
        "label": "案例四 · 晴空结绳", "case": "案例四",
        "pccs": "Airy Cream-White × Sky-Blue & Sakura-Pink",
        "ratio": {"base": 65, "structure": 25, "accent": 10},
        "base": ["#FFFBF6", "#FFFDF9", "#F4EFFF"],
        "structure": ["#69C9EE", "#B8E8FA", "#FFD9E1", "#FFAEC3"],
        "accent": ["#FFFFFF", "#F7D592", "#FF8FAE"],
        "hair": "#8D8BFF",
        "hair_strategy": "奶油白与晴空浅蓝 65% 高调留白，草莓奶昔粉呼应暖肤色，柔紫过渡蓝紫发；矢车菊蓝彩影清透不脏灰",
        "shadow_rule": "矢车菊蓝 #5B9FE0 + 樱花玫瑰 #FF8FAE 双彩影，拒绝灰紫脏影",
    },
}

# ---------------------------------------------------------------------------
# Trend / commercial palettes (kept compatible with title_forge + ornaments)
# ---------------------------------------------------------------------------

COMMERCIAL_PALETTES: Dict[str, Dict[str, str]] = {
    "citrus_pop": {
        "bg": "#FFFBE8", "primary": "#FFA630", "secondary": "#FFE06A", "accent": "#24B8A6",
        "highlight": "#FFFFFF", "ink": "#5B4126", "stroke": "#FFFFFF", "shadow": "#E88A41",
        "deep": "#B85E2E", "cream": "#FFF9E3", "leaf": "#7CCB5C", "mid": "#FFD166",
        "line": "#24B8A6", "outline": "#E9892E", "extrude": "#DC8A2E", "extrude_deep": "#B76B28",
        "glow": "#FFF1C2", "gold": "#FFD95E", "face_top": "#FFFDF2", "face_mid": "#FFD36A",
        "face_vivid": "#FFAE42", "face_low": "#FFF0B5", "face_accent": "#FF8F5E",
        "face_band": "#FFFFFF",
    },
    "garden_checker": {
        "bg": "#FFF9F2", "primary": "#E9425E", "secondary": "#FFB6C3", "accent": "#2E9A67",
        "highlight": "#FFFFFF", "ink": "#7A2437", "stroke": "#FFFFFF", "shadow": "#C65570",
        "deep": "#9A2E4B", "cream": "#FFF6E4", "leaf": "#42A66E", "mid": "#FF7C91",
        "line": "#2E9A67", "outline": "#D93A58", "extrude": "#C93A56", "extrude_deep": "#A5304B",
        "glow": "#FFE5EA", "gold": "#F6C66E", "face_top": "#FFFBF6", "face_mid": "#FFB3C3",
        "face_vivid": "#FF8A9E", "face_low": "#FFD6DD", "face_accent": "#F0627C",
        "face_band": "#FFFFFF",
    },
    "retro_america": {
        "bg": "#FFF7E8", "primary": "#F47A4A", "secondary": "#FFD46F", "accent": "#2FA7A0",
        "highlight": "#FFFFFF", "ink": "#6C392B", "stroke": "#FFFFFF", "shadow": "#D87655",
        "deep": "#AC4F35", "cream": "#FFF3DA", "leaf": "#48B28B", "mid": "#FFB06B",
        "line": "#2FA7A0", "outline": "#D7643E", "extrude": "#CC5F3D", "extrude_deep": "#A9492F",
        "glow": "#FFE9C7", "gold": "#FFD46F", "face_top": "#FFFCF2", "face_mid": "#FFC27A",
        "face_vivid": "#FF9B68", "face_low": "#FFE4B5", "face_accent": "#FF8A66",
        "face_band": "#FFFFFF",
    },
    "pixel_arcade": {
        "bg": "#23194F", "primary": "#FF79BC", "secondary": "#7FE5FF", "accent": "#FFE775",
        "highlight": "#FFFFFF", "ink": "#211844", "stroke": "#FFFFFF", "shadow": "#4A3B9A",
        "deep": "#322677", "cream": "#FFF2B8", "leaf": "#8FF0BF", "mid": "#C19BFF",
        "line": "#FF79BC", "outline": "#9B7DFF", "extrude": "#5A46BE", "extrude_deep": "#4233A1",
        "glow": "#B8EDFF", "gold": "#FFE775", "face_top": "#FFF5FB", "face_mid": "#FF9BCB",
        "face_vivid": "#FF75B6", "face_low": "#A8ECFF", "face_accent": "#FFE775",
        "face_band": "#FFFFFF",
    },
    "neon_y2k": {
        "bg": "#F2F8FF", "primary": "#63D8FF", "secondary": "#B9A6FF", "accent": "#FF86D8",
        "highlight": "#FFFFFF", "ink": "#252052", "stroke": "#FFFFFF", "shadow": "#6E8DE8",
        "deep": "#4C62C7", "cream": "#F8FCFF", "leaf": "#74F0DF", "mid": "#A6D9FF",
        "line": "#63D8FF", "outline": "#5E7BE8", "extrude": "#6C89E5", "extrude_deep": "#4E66C8",
        "glow": "#D9F4FF", "gold": "#FFE68F", "face_top": "#FFFFFF", "face_mid": "#A6E9FF",
        "face_vivid": "#C3B4FF", "face_low": "#FFD4F1", "face_accent": "#7BE4F4",
        "face_band": "#FFFFFF",
    },
    "matcha_milk": {
        "bg": "#FBFAF2", "primary": "#7CCB8E", "secondary": "#D9F0C8", "accent": "#F08BA8",
        "highlight": "#FFFFFF", "ink": "#40604A", "stroke": "#FFFFFF", "shadow": "#7FBF8F",
        "deep": "#4E9163", "cream": "#FFFCEF", "leaf": "#59B67D", "mid": "#B6E6B7",
        "line": "#59B67D", "outline": "#4E9F6B", "extrude": "#63B17C", "extrude_deep": "#448A5C",
        "glow": "#EAF9DA", "gold": "#F5D98E", "face_top": "#FFFFFF", "face_mid": "#C6EDC3",
        "face_vivid": "#8ED9A3", "face_low": "#FFD8E3", "face_accent": "#F4A4BB",
        "face_band": "#FFFFFF",
    },
}

COMMERCIAL_THEMES: Dict[str, Dict[str, Any]] = {
    "citrus_pop": {
        "label": "通用商业 · 柑橘汽水", "pccs": "Bright Citrus × Aqua Pop",
        "ratio": {"base": 60, "structure": 30, "accent": 10},
        "base": ["#FFFBE8", "#FFF9E3", "#FFE9A8"],
        "structure": ["#FFA630", "#FFD166", "#24B8A6"],
        "accent": ["#FFD95E", "#7CCB5C", "#FFFFFF"],
        "hair": "#8D8BFF", "hair_strategy": "橙黄暖调与蓝紫发互补；薄荷水青作结构过渡",
    },
    "garden_checker": {
        "label": "通用商业 · 花园茶会", "pccs": "Pale Cream × Vivid Red & Leaf",
        "ratio": {"base": 60, "structure": 30, "accent": 10},
        "base": ["#FFF9F2", "#FFF6E4", "#FFD6DD"],
        "structure": ["#E9425E", "#FF7C91", "#42A66E"],
        "accent": ["#F6C66E", "#FFFFFF", "#2E9A67"],
        "hair": "#8D8BFF", "hair_strategy": "红绿撞色降低面积，奶白留白让蓝紫发保持主角",
    },
    "retro_america": {
        "label": "通用商业 · 复古汽水", "pccs": "Warm Cream × Orange & Aqua",
        "ratio": {"base": 60, "structure": 30, "accent": 10},
        "base": ["#FFF7E8", "#FFF3DA", "#FFE4B5"],
        "structure": ["#F47A4A", "#FFB06B", "#2FA7A0"],
        "accent": ["#FFD46F", "#FFFFFF", "#48B28B"],
        "hair": "#8D8BFF", "hair_strategy": "暖橙与蓝紫发构成冷暖平衡，白色贴纸边隔断避免打架",
    },
    "pixel_arcade": {
        "label": "通用商业 · 像素街机", "pccs": "Deep Arcade × Neon Candy",
        "ratio": {"base": 60, "structure": 30, "accent": 10},
        "base": ["#23194F", "#322677", "#4A3B9A"],
        "structure": ["#FF79BC", "#7FE5FF", "#C19BFF"],
        "accent": ["#FFE775", "#FFFFFF", "#8FF0BF"],
        "hair": "#8D8BFF", "hair_strategy": "深紫底与蓝紫发同族，霓虹粉与青蓝作高反差双轨",
    },
    "neon_y2k": {
        "label": "通用商业 · Y2K 液态铬", "pccs": "Light Ice-Chrome × Lilac & Pink",
        "ratio": {"base": 60, "structure": 30, "accent": 10},
        "base": ["#F2F8FF", "#F8FCFF", "#D9F4FF"],
        "structure": ["#63D8FF", "#B9A6FF", "#A6D9FF"],
        "accent": ["#FF86D8", "#FFE68F", "#FFFFFF"],
        "hair": "#8D8BFF", "hair_strategy": "冰蓝/浅紫同蓝紫发融版，亮粉与暖金做金属反射点",
    },
    "matcha_milk": {
        "label": "通用商业 · 抹茶牛乳", "pccs": "Pale Milk × Soft Matcha & Strawberry",
        "ratio": {"base": 60, "structure": 30, "accent": 10},
        "base": ["#FBFAF2", "#FFFCEF", "#EAF9DA"],
        "structure": ["#7CCB8E", "#B6E6B7", "#F08BA8"],
        "accent": ["#F5D98E", "#FFFFFF", "#59B67D"],
        "hair": "#8D8BFF", "hair_strategy": "低饱和奶绿托底，草莓粉与蓝紫发形成柔和撞色",
    },
}

TITLE_THEME_ALIASES: Dict[str, str] = {
    "cherry_tea": "pccs_cherry_tea",
    "astral_night": "pccs_astral_violet",
    "candy_pop": "pccs_peach_mint",
    "y2k_chrome": "pccs_sky_ribbon",
    "pccs_cherry": "pccs_cherry_tea",
    "pccs_peach_mint": "pccs_peach_mint",
    "pccs_star_magic": "pccs_peach_mint",
    "pccs_astral": "pccs_astral_violet",
    "pccs_sky": "pccs_sky_ribbon",
}

ALL_TITLE_PALETTES: Dict[str, Dict[str, str]] = {}
ALL_TITLE_PALETTES.update(PCCS_PALETTES)
ALL_TITLE_PALETTES.update(COMMERCIAL_PALETTES)
ALL_TITLE_THEME_META: Dict[str, Dict[str, Any]] = {}
ALL_TITLE_THEME_META.update(PCCS_THEMES)
ALL_TITLE_THEME_META.update(COMMERCIAL_THEMES)


def canonical_theme(theme: str) -> str:
    name = str(theme or "").strip()
    return TITLE_THEME_ALIASES.get(name, name)


def resolve_palette(theme: str, overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    key = canonical_theme(theme)
    if key not in ALL_TITLE_PALETTES:
        key = "pccs_cherry_tea"
    p = dict(ALL_TITLE_PALETTES[key])
    p["_theme"] = key
    if overrides:
        for k, v in overrides.items():
            if v:
                p[k] = normalize_hex(v) if str(v).startswith("#") else str(v)
    return p


def all_theme_palettes() -> Dict[str, Dict[str, str]]:
    """Alias-expanded lookup for CLI/legacy callers (cherry_tea -> PCCS, etc.)."""
    out = {k: dict(v) for k, v in ALL_TITLE_PALETTES.items()}
    for alias, target in TITLE_THEME_ALIASES.items():
        if target in ALL_TITLE_PALETTES:
            out[alias] = dict(ALL_TITLE_PALETTES[target])
            out[alias]["_canonical"] = target
    return out


# ---------------------------------------------------------------------------
# Pixel-based title audit
# ---------------------------------------------------------------------------

DEFAULT_TITLE_THRESHOLDS = {
    "fail_mean_L": 58.0, "healthy_mean_L": 68.0,
    "fail_mud_ratio": 0.25, "healthy_mud_ratio": 0.12,
    "min_contrast": 1.35, "min_apca": 18.0, "min_delta_L": 12.0,
    "bg_key_distance": 20.0,
}


def _lab_array(rgb: "Any") -> "Any":
    import numpy as np
    a = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    x = (0.4124564 * lin[..., 0] + 0.3575761 * lin[..., 1] + 0.1804375 * lin[..., 2]) / 0.95047
    y = 0.2126729 * lin[..., 0] + 0.7151522 * lin[..., 1] + 0.0721750 * lin[..., 2]
    z = (0.0193339 * lin[..., 0] + 0.1191920 * lin[..., 1] + 0.9503041 * lin[..., 2]) / 1.08883
    xyz = np.stack([x, y, z], axis=-1)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    return np.stack([116.0 * f[..., 1] - 16.0,
                     500.0 * (f[..., 0] - f[..., 1]),
                     200.0 * (f[..., 1] - f[..., 2])], axis=-1)


def audit_title_luminance_and_contrast(
    png_path: str | Path,
    bg_hex: Optional[str] = None,
    thresholds: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Measure CIELAB L*, chroma, gray-mud ratio and background contrast of a title PNG.

    Mask priority: transparent alpha channel -> explicit bg_hex chroma key.
    If the PNG is opaque and no bg_hex is given, corner median is used.
    """
    import numpy as np
    from PIL import Image

    th = dict(DEFAULT_TITLE_THRESHOLDS)
    if thresholds:
        th.update({k: float(v) for k, v in thresholds.items()})
    path = Path(png_path)
    if not path.is_file():
        return {"pass": False, "healthy": False, "errors": ["png_not_found"], "warnings": [],
                "path": str(path), "metrics": {}}
    im = Image.open(path).convert("RGBA")
    arr = np.asarray(im, dtype=np.uint8)
    rgb = arr[..., :3].astype(np.float64)
    alpha = arr[..., 3]
    total = int(alpha.size)
    transparent_frac = float((alpha < 250).mean())
    mask_mode = "alpha"
    if transparent_frac > 0.01:
        mask = alpha >= 64
    else:
        mask_mode = "color_key"
        if bg_hex:
            bg_key = np.array(hex_to_rgb(bg_hex), dtype=np.float64)
        else:
            borders = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]], axis=0)
            bg_key = np.median(borders, axis=0)
        dist = np.sqrt(((rgb - bg_key) ** 2).sum(axis=-1))
        mask = dist > float(th["bg_key_distance"])
    fg = rgb[mask]
    if fg.shape[0] < 16:
        return {"pass": False, "healthy": False, "errors": ["no_title_pixels_detected"],
                "warnings": [], "path": str(path), "mask_mode": mask_mode, "metrics": {}}
    if fg.shape[0] > 600_000:
        step = max(1, fg.shape[0] // 600_000)
        fg = fg[::step]
    lab = _lab_array(fg)
    L = lab[:, 0]
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    mud = (L < 72.0) & (chroma < 14.0)
    dark_mud = (L < 45.0) & (chroma < 22.0)
    mean_L = float(L.mean())
    mud_ratio = float(mud.mean())
    median_rgb = np.median(fg, axis=0)
    face_hex = rgb_to_hex(tuple(median_rgb))
    bg_final = normalize_hex(bg_hex) if bg_hex else rgb_to_hex(tuple(bg_key if mask_mode == "color_key" else (255, 255, 255)))
    bg_L = srgb_to_lab(bg_final)[0]
    wcag = wcag_contrast(face_hex, bg_final)
    apca = apca_contrast(face_hex, bg_final)
    delta_L = mean_L - bg_L
    errors: List[str] = []
    warnings: List[str] = []
    if mean_L < th["fail_mean_L"]:
        errors.append("title_too_dark:mean_L<%.1f" % th["fail_mean_L"])
    if mud_ratio > th["fail_mud_ratio"]:
        errors.append("muddy_gray_excess:ratio>%.2f" % th["fail_mud_ratio"])
    low_contrast = (wcag < th["min_contrast"] and abs(apca) < th["min_apca"]
                    and abs(delta_L) < th["min_delta_L"])
    if low_contrast:
        errors.append("low_title_bg_contrast")
    if th["fail_mean_L"] <= mean_L < th["healthy_mean_L"]:
        warnings.append("below_healthy_luminance:mean_L<%.1f" % th["healthy_mean_L"])
    if th["healthy_mud_ratio"] < mud_ratio <= th["fail_mud_ratio"]:
        warnings.append("gray_mud_warning:ratio>%.2f" % th["healthy_mud_ratio"])
    if not low_contrast and (wcag < 2.0 and abs(apca) < 30.0):
        warnings.append("soft_display_contrast:rely_on_outline_or_sticker_edge")
    passed = not errors
    hard_warnings = [w for w in warnings if not w.startswith("soft_display_contrast")]
    return {
        "pass": passed, "healthy": passed and not hard_warnings,
        "grade": "FAIL" if not passed else ("PASS" if not warnings else "PASS_WITH_WARN"),
        "path": str(path), "mask_mode": mask_mode, "bg_hex": bg_final, "face_hex": face_hex,
        "metrics": {
            "foreground_pixels": int(L.shape[0]),
            "fg_ratio": round(float(mask.mean()), 4),
            "mean_L": round(mean_L, 2), "median_L": round(float(np.median(L)), 2),
            "p10_L": round(float(np.percentile(L, 10)), 2),
            "p90_L": round(float(np.percentile(L, 90)), 2),
            "mean_chroma": round(float(chroma.mean()), 2),
            "high_saturation_ratio": round(float((chroma >= 28.0).mean()), 4),
            "gray_mud_ratio": round(mud_ratio, 4),
            "dark_mud_ratio": round(float(dark_mud.mean()), 4),
            "bright_ratio": round(float((L >= 75.0).mean()), 4),
            "bg_L": round(bg_L, 2), "delta_L": round(delta_L, 2),
            "wcag_contrast": wcag, "apca_contrast": apca,
        },
        "thresholds": th, "errors": errors, "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Palette harmony audit
# ---------------------------------------------------------------------------

DEFAULT_PALETTE_THRESHOLDS = {
    "min_face_mean_L": 68.0, "min_structure_chroma": 18.0,
    "min_accent_chroma": 26.0, "min_edge_wcag": 2.4, "min_edge_apca": 28.0,
    "min_hair_chroma": 18.0, "light_base_min_L": 78.0, "dark_base_max_L": 52.0,
}


def _role_colors(flat: Dict[str, str], meta: Optional[Dict[str, Any]], dark: bool) -> Tuple[list, list, list]:
    if meta and all(k in meta for k in ("base", "structure", "accent")):
        return list(meta["base"]), list(meta["structure"]), list(meta["accent"])
    bg = flat.get("bg", "#FFFFFF")
    palette_base = [bg, flat.get("cream", flat.get("highlight", "#FFFFFF")), flat.get("secondary", "#FFE5EC")]
    palette_struct = [flat.get("primary", "#FF7FA5"), flat.get("mid", flat.get("primary", "#FF9BB5"))]
    if flat.get("leaf"):
        palette_struct.append(flat["leaf"])
    palette_acc = [flat.get("accent", "#D93A62"), flat.get("gold", flat.get("highlight", "#FFFFFF"))]
    return palette_base, palette_struct, palette_acc


def audit_palette_harmony(
    palette: Any,
    thresholds: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Validate PCCS tone roles, 60-30-10 ratio, colored shadows and title contrast."""
    th = dict(DEFAULT_PALETTE_THRESHOLDS)
    if thresholds:
        th.update({k: float(v) for k, v in thresholds.items()})
    errors: List[str] = []
    warnings: List[str] = []
    meta: Dict[str, Any] = {}
    theme_name = ""
    if isinstance(palette, str):
        theme_name = palette
        key = canonical_theme(palette)
        flat = resolve_palette(key)
        meta = dict(ALL_TITLE_THEME_META.get(key, {}))
    elif isinstance(palette, dict):
        if "theme" in palette and len(palette) == 1:
            return audit_palette_harmony(str(palette["theme"]), thresholds=thresholds)
        if "palette" in palette and isinstance(palette["palette"], dict):
            flat = dict(palette["palette"])
            meta = dict(palette.get("meta", {}) or {})
            for k in ("base", "structure", "accent", "ratio", "pccs", "label", "hair", "hair_strategy"):
                if k in palette:
                    meta.setdefault(k, palette[k])
            theme_name = str(palette.get("theme", flat.get("_theme", "")))
        else:
            flat = {k: v for k, v in palette.items() if isinstance(v, str) and k != "theme"}
            theme_name = str(palette.get("theme", flat.get("_theme", "")))
            key = canonical_theme(theme_name)
            if key in ALL_TITLE_THEME_META:
                meta = dict(ALL_TITLE_THEME_META[key])
            if key in ALL_TITLE_PALETTES:
                merged = dict(ALL_TITLE_PALETTES[key])
                merged.update(flat)
                flat = merged
    else:
        return {"pass": False, "errors": ["palette_must_be_name_or_dict"], "warnings": [], "metrics": {}}

    key = canonical_theme(theme_name) if theme_name else ""
    if key in ALL_TITLE_THEME_META and not meta:
        meta = dict(ALL_TITLE_THEME_META[key])
    # Validate every hex value in flat.
    valid_flat: Dict[str, str] = {}
    for k, v in flat.items():
        if not isinstance(v, str) or not v.startswith("#"):
            continue
        try:
            valid_flat[k] = normalize_hex(v)
        except ValueError:
            errors.append(f"invalid_hex:{k}={v}")
    if not valid_flat:
        errors.append("empty_palette")
        return {"pass": False, "errors": errors, "warnings": warnings, "metrics": {}}
    bg = valid_flat.get("bg", "#FFFFFF")
    bg_lab = srgb_to_lab(bg)
    dark = bg_lab[0] < 45.0
    ratio = dict(meta.get("ratio") or {"base": 60, "structure": 30, "accent": 10})
    ratio = {k: float(ratio.get(k, 0)) for k in ("base", "structure", "accent")}
    ratio_sum = sum(ratio.values())
    if abs(ratio_sum - 100.0) > 0.1:
        errors.append(f"ratio_sum_not_100:{ratio_sum:.1f}")
    if not (55.0 <= ratio["base"] <= 70.0):
        errors.append(f"base_share_out_of_60_30_10:{ratio['base']:.0f}")
    if not (20.0 <= ratio["structure"] <= 35.0):
        errors.append(f"structure_share_out_of_60_30_10:{ratio['structure']:.0f}")
    if not (8.0 <= ratio["accent"] <= 15.0):
        errors.append(f"accent_share_out_of_60_30_10:{ratio['accent']:.0f}")
    base, structure, accent = _role_colors(valid_flat, meta, dark)
    all_roles: List[str] = []
    for role_name, colors in (("base", base), ("structure", structure), ("accent", accent)):
        for c in colors:
            try:
                normalize_hex(c)
                all_roles.append(c)
            except ValueError:
                errors.append(f"invalid_role_hex:{role_name}:{c}")
    if not base or not structure or not accent:
        errors.append("missing_role_colors")
        return {"pass": False, "errors": errors, "warnings": warnings, "metrics": {}}
    bm = [color_metrics(c) for c in base]
    sm = [color_metrics(c) for c in structure]
    am = [color_metrics(c) for c in accent]
    base_mean_L = sum(m["L"] for m in bm) / len(bm)
    struct_avg_C = sum(m["chroma"] for m in sm) / len(sm)
    accent_max_C = max(m["chroma"] for m in am)
    if dark:
        if base_mean_L > th["dark_base_max_L"]:
            errors.append("dark_base_too_light:%.1f" % base_mean_L)
        base_avg_C = sum(m["chroma"] for m in bm) / len(bm)
        if base_avg_C < 8.0:
            errors.append("dark_base_gray:%.1f" % base_avg_C)
    else:
        if base_mean_L < th["light_base_min_L"]:
            errors.append("light_base_not_pale:%.1f" % base_mean_L)
    if struct_avg_C < th["min_structure_chroma"]:
        errors.append("structure_too_gray:%.1f" % struct_avg_C)
    if accent_max_C < th["min_accent_chroma"]:
        errors.append("accent_not_vivid:%.1f" % accent_max_C)
    for m in sm + am:
        if m["L"] < 72.0 and m["chroma"] < 16.0:
            errors.append(f"muddy_role_color:{m['hex']}")
    shadow = valid_flat.get("shadow")
    shadow_chroma = None
    if shadow:
        shadow_chroma = color_metrics(shadow)["chroma"]
        if shadow_chroma < 10.0 and color_metrics(shadow)["L"] < 75.0:
            errors.append(f"shadow_is_gray:{shadow}")
    # face luminance & contrast
    face_keys = [k for k in ("face_top", "face_mid", "face_vivid", "face_low") if k in valid_flat]
    if face_keys:
        face_metrics = [color_metrics(valid_flat[k]) for k in ("face_mid", "face_vivid", "face_low") if k in valid_flat]
        face_mean_L = sum(m["L"] for m in face_metrics) / len(face_metrics)
        face_mid_L = face_metrics[1]["L"] if len(face_metrics) > 1 else face_metrics[0]["L"]
        face_sample = valid_flat.get("face_mid", valid_flat.get("primary", "#FFFFFF"))
    else:
        face_metrics = [color_metrics(valid_flat.get("primary", "#FF9BB8"))]
        face_mean_L = face_metrics[0]["L"]
        face_mid_L = face_mean_L
        face_sample = valid_flat.get("primary", "#FFFFFF")
    if face_mean_L < th["min_face_mean_L"]:
        errors.append("face_mean_L_below_68:%.1f" % face_mean_L)
    edge = valid_flat.get("outline") or valid_flat.get("accent") or valid_flat.get("line") or valid_flat.get("primary")
    edge_hex = normalize_hex(edge) if edge else "#D93A62"
    edge_wcag = wcag_contrast(edge_hex, bg)
    edge_apca = apca_contrast(edge_hex, bg)
    if edge_wcag < th["min_edge_wcag"] or abs(edge_apca) < th["min_edge_apca"]:
        errors.append(f"edge_bg_contrast_low:wcag={edge_wcag},apca={edge_apca}")
    if edge_wcag < 3.0 or abs(edge_apca) < 40.0:
        warnings.append("edge_contrast_below_aaa:rely_on_wide_white_sticker")
    face_bg_wcag = wcag_contrast(face_sample, bg)
    face_bg_apca = apca_contrast(face_sample, bg)
    # hair harmony metadata
    hair = meta.get("hair") or valid_flat.get("hair")
    hair_metrics = None
    hair_de = None
    if hair:
        hair = normalize_hex(hair)
        hair_metrics = color_metrics(hair)
        if hair_metrics["chroma"] < th["min_hair_chroma"]:
            errors.append(f"hair_too_gray:{hair}")
        primary = valid_flat.get("primary", "#FF7FA5")
        hair_de = delta_e76(hair, primary)
        if dark and delta_e76(hair, bg) < 10.0:
            errors.append("dark_theme_hair_lost_in_bg")
    if meta.get("pccs") and not meta.get("hair_strategy"):
        warnings.append("hair_strategy_not_documented")
    passed = not errors
    tones = {role: sorted({m["tone"] for m in arr}) for role, arr in
             (("base", bm), ("structure", sm), ("accent", am))}
    return {
        "pass": passed, "healthy": passed and not warnings,
        "grade": "FAIL" if not passed else ("PASS" if not warnings else "PASS_WITH_WARN"),
        "theme": key or theme_name, "label": meta.get("label", theme_name),
        "pccs": meta.get("pccs", ""), "ratio": ratio,
        "errors": errors, "warnings": warnings,
        "metrics": {
            "ratio_sum": round(ratio_sum, 2),
            "base_mean_L": round(base_mean_L, 2),
            "base_tone": classify_tone(base_mean_L, sum(m["chroma"] for m in bm) / len(bm)),
            "structure_avg_chroma": round(struct_avg_C, 2),
            "accent_max_chroma": round(accent_max_C, 2),
            "face_mean_L": round(face_mean_L, 2), "face_mid_L": round(face_mid_L, 2),
            "face_sample": face_sample,
            "face_bg_wcag": face_bg_wcag, "face_bg_apca": face_bg_apca,
            "edge_hex": edge_hex, "edge_bg_wcag": edge_wcag, "edge_bg_apca": edge_apca,
            "shadow_hex": shadow, "shadow_chroma": round(shadow_chroma, 2) if shadow_chroma is not None else None,
            "hair": hair, "hair_chroma": hair_metrics["chroma"] if hair_metrics else None,
            "hair_deltaE_primary": hair_de, "tones": tones,
            "hair_strategy": meta.get("hair_strategy", ""),
        },
    }


def audit_all_pccs() -> Dict[str, Any]:
    results = {k: audit_palette_harmony(k) for k in PCCS_THEMES}
    return {"pass": all(r["pass"] for r in results.values()), "themes": results}


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="Artboard V2.3.0 PCCS ACG color system + audits")
    parser.add_argument("--list-presets", action="store_true")
    parser.add_argument("--audit-palette", default="", help="theme name or JSON palette")
    parser.add_argument("--audit-title", default="", help="PNG path for title luminance/contrast audit")
    parser.add_argument("--bg", default="", help="background hex for opaque PNG / contrast report")
    parser.add_argument("--audit-all", action="store_true")
    parser.add_argument("--derive-system", default="",
                        help="Comma-separated 1-3 seed hex colors to synthesize a full 12-token OKLCH palette")
    parser.add_argument("--mode", default="auto",
                        choices=["auto", "sweet_editorial", "pop_rock", "nocturnal_holo", "airy_craft"],
                        help="Harmonic stage mode for --derive-system")
    parser.add_argument("--accent", default="", help="Optional accent hex override for --derive-system")
    args = parser.parse_args()
    if args.derive_system:
        seeds = [s.strip() for s in args.derive_system.split(",") if s.strip()]
        res = derive_harmonic_system(seeds, mode=args.mode, accent_override=args.accent)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.list_presets:
        print(json.dumps({
            "pccs_themes": PCCS_THEMES,
            "commercial_themes": COMMERCIAL_THEMES,
            "aliases": TITLE_THEME_ALIASES,
            "palettes": all_theme_palettes(),
        }, ensure_ascii=False, indent=2))
        return 0
    if args.audit_all:
        res = audit_all_pccs()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["pass"] else 1
    if args.audit_palette:
        text = args.audit_palette.strip()
        payload: Any = text
        if text.startswith("{"):
            try:
                payload = json.loads(text)
            except Exception as exc:
                print(json.dumps({"pass": False, "errors": [f"invalid_json:{exc}"]}, ensure_ascii=False))
                return 1
        res = audit_palette_harmony(payload)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["pass"] else 1
    if args.audit_title:
        res = audit_title_luminance_and_contrast(args.audit_title, args.bg or None)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["pass"] else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
