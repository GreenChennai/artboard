#!/usr/bin/env python3
"""
Artboard V2.3.0 — Title Forge (风格化标题矢量生成器)
Generates high-craft SVG stylized titles for ACG merch, posters, and editorial covers:
  - staggered_kinetic : rhythmic baseline/scale/rotation stagger with outline echo
  - arc_ribbon        : curved arc text with metallic/holographic gradient & sparkle nodes
  - split_slice       : diagonal sliced display typography with chromatic offset
  - chrome_bevel      : multi-stop specular gradient + crisp hard-shadow + outer stroke
  - vertical_jp_stack : vertical CJK / bilingual rubi-style display stack with badge frame

All styles are 100% pure SVG vector with swappable theme tokens so agents can
reuse the same visual grammar across any color scheme or theme.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import os
import re
import tempfile
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Dict, List, Optional

SVG_NS = "http" + "://www.w3.org/2000/svg"

THEME_PRESETS: Dict[str, Dict[str, str]] = {
    "gemini_aurora": {
        "primary": "#4E86F5",
        "secondary": "#9B72CB",
        "accent": "#F06AA8",
        "highlight": "#E8F1FF",
        "ink": "#161B33",
        "stroke": "#FFFFFF",
        "shadow": "#242D5C",
    },
    "cyber_aqua": {
        "primary": "#00E5FF",
        "secondary": "#2979FF",
        "accent": "#FF3D8B",
        "highlight": "#E6FCFF",
        "ink": "#0B132B",
        "stroke": "#FFFFFF",
        "shadow": "#0A2463",
    },
    "sakura_pop": {
        "primary": "#FF6B9D",
        "secondary": "#FFC15E",
        "accent": "#7A5AF8",
        "highlight": "#FFF4F8",
        "ink": "#2B193D",
        "stroke": "#FFFFFF",
        "shadow": "#8E2458",
    },
    "obsidian_gold": {
        "primary": "#F5D06F",
        "secondary": "#C59234",
        "accent": "#F8F3E6",
        "highlight": "#FFF9E8",
        "ink": "#141418",
        "stroke": "#1B1B22",
        "shadow": "#09090C",
    },
    "matcha_acid": {
        "primary": "#B8F331",
        "secondary": "#20D39A",
        "accent": "#FF4FA3",
        "highlight": "#F5FFE0",
        "ink": "#12211A",
        "stroke": "#12211A",
        "shadow": "#0B1410",
    },
    # ---- V2.3.1 新增主题色槽（供 5 大新风格与换主题迁移验证使用）----
    "cherry_tea": {
        "bg": "#FFF4F1", "primary": "#FF5C86", "secondary": "#FFC2D1", "accent": "#D81E4B",
        "highlight": "#FFF8EC", "ink": "#5A1230", "stroke": "#FFFFFF", "shadow": "#9E1B47",
        "deep": "#7E1638", "cream": "#FFF1D6", "leaf": "#4E9F5B", "mid": "#FF8FA8",
    },
    "astral_night": {
        "bg": "#14143A", "primary": "#8C86FF", "secondary": "#6FE7E0", "accent": "#FF7AD9",
        "highlight": "#F2F0FF", "ink": "#1B1440", "stroke": "#FFFFFF", "shadow": "#2B1F6B",
        "deep": "#221755", "cream": "#E9E6FF", "leaf": "#69E0D0", "mid": "#5C5AE0",
    },
    "citrus_pop": {
        "bg": "#FFFBE6", "primary": "#B6E82E", "secondary": "#FFB23E", "accent": "#00C2A8",
        "highlight": "#FFFFFF", "ink": "#17423A", "stroke": "#FFFFFF", "shadow": "#1E7A56",
        "deep": "#17614A", "cream": "#FFF6CC", "leaf": "#7BC93C", "mid": "#FFD23F",
    },
    "candy_pop": {
        "bg": "#FFF5FB", "primary": "#FF9CD4", "secondary": "#A9D8FF", "accent": "#B58BFF",
        "highlight": "#FFFFFF", "ink": "#4A2568", "stroke": "#FFFFFF", "shadow": "#7B3FA8",
        "deep": "#5E2D86", "cream": "#FFF0F8", "leaf": "#9BE7C4", "mid": "#FFC2E8",
    },
    "garden_checker": {
        "bg": "#FFF8F0", "primary": "#E8324F", "secondary": "#FF8FA3", "accent": "#2F7D4F",
        "highlight": "#FFFDF6", "ink": "#4A1420", "stroke": "#FFFFFF", "shadow": "#8E1B32",
        "deep": "#6E1325", "cream": "#FFF3DC", "leaf": "#3E9B63", "mid": "#FF5C72",
    },
    "y2k_chrome": {
        "bg": "#F3F7FF", "primary": "#7BDFFF", "secondary": "#4FC3FF", "accent": "#FF5BD0",
        "highlight": "#FFFFFF", "ink": "#12143A", "stroke": "#FFFFFF", "shadow": "#2A2C74",
        "deep": "#1A1C52", "cream": "#FFFFFF", "leaf": "#36E0D0", "mid": "#A78BFF",
    },
    "retro_america": {
        "bg": "#FFF4DC", "primary": "#F2542D", "secondary": "#FFC145", "accent": "#1F6F78",
        "highlight": "#FFF9EC", "ink": "#3B1A12", "stroke": "#FFF7E8", "shadow": "#7A2A17",
        "deep": "#5C1D10", "cream": "#FFEFC9", "leaf": "#2E8B6B", "mid": "#E8431F",
    },
    "pixel_arcade": {
        "bg": "#1A1230", "primary": "#FF5AA8", "secondary": "#4AD7FF", "accent": "#FFE066",
        "highlight": "#FFFFFF", "ink": "#241640", "stroke": "#FFFFFF", "shadow": "#120B24",
        "deep": "#0E0820", "cream": "#FFF3B0", "leaf": "#7CFF9E", "mid": "#B66BFF",
    },
}


try:  # V4: share the authoritative PCCS color system across title + ornaments
    import acg_color as _acg_color  # type: ignore
    THEME_PRESETS.update({k: dict(v) for k, v in _acg_color.all_theme_palettes().items()})
except Exception:  # pragma: no cover - keep legacy themes usable in isolation
    _acg_color = None


def resolve_palette(theme: str, overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    if _acg_color is not None and str(theme) in THEME_PRESETS and (
            theme in _acg_color.ALL_TITLE_PALETTES or theme in _acg_color.TITLE_THEME_ALIASES):
        base = dict(_acg_color.resolve_palette(theme))
        base.pop("_theme", None)
    else:
        base = dict(THEME_PRESETS.get(theme, THEME_PRESETS["gemini_aurora"]))
    if overrides:
        for k, v in overrides.items():
            if v:
                base[k] = v
    return base


def _sparkle_path(cx: float, cy: float, r: float) -> str:
    ri = r * 0.24
    return (
        f"M {cx:.1f} {cy - r:.1f} "
        f"Q {cx + ri:.1f} {cy - ri:.1f} {cx + r:.1f} {cy:.1f} "
        f"Q {cx + ri:.1f} {cy + ri:.1f} {cx:.1f} {cy + r:.1f} "
        f"Q {cx - ri:.1f} {cy + ri:.1f} {cx - r:.1f} {cy:.1f} "
        f"Q {cx - ri:.1f} {cy - ri:.1f} {cx:.1f} {cy - r:.1f} Z"
    )


def build_staggered_kinetic(
    text: str,
    subtitle: str,
    palette: Dict[str, str],
    width: int,
    height: int,
    font_family: str,
    uid: str,
) -> str:
    chars = list(text)
    n = max(len(chars), 1)
    font_size = min(int(width / max(n * 0.82, 3.2)), int(height * 0.46))
    step = (width * 0.80) / max(n, 1)
    start_x = width * 0.10 + step * 0.5
    base_y = height * 0.54

    layers_shadow: List[str] = []
    layers_stroke: List[str] = []
    layers_fill: List[str] = []
    sparkles: List[str] = []

    for i, ch in enumerate(chars):
        if ch.isspace():
            continue
        phase = i % 4
        dy = (-0.11 if phase == 0 else 0.07 if phase == 1 else -0.05 if phase == 2 else 0.10) * font_size
        rot = -6.5 if phase == 0 else 4.2 if phase == 1 else -3.0 if phase == 2 else 5.5
        scale = 1.08 if i == 0 or i == n - 1 else (0.94 if phase == 1 else 1.02)
        cx = start_x + i * step
        cy = base_y + dy
        esc = html.escape(ch)
        tf = f"translate({cx:.1f},{cy:.1f}) rotate({rot:.1f}) scale({scale:.2f})"
        layers_shadow.append(
            f'<text transform="{tf}" x="7" y="9" text-anchor="middle" '
            f'font-family="{font_family}" font-size="{font_size}" font-weight="900" '
            f'fill="{palette["shadow"]}" opacity="0.88">{esc}</text>'
        )
        layers_stroke.append(
            f'<text transform="{tf}" x="0" y="0" text-anchor="middle" '
            f'font-family="{font_family}" font-size="{font_size}" font-weight="900" '
            f'fill="none" stroke="{palette["stroke"]}" stroke-width="{max(8, font_size * 0.15):.1f}" '
            f'stroke-linejoin="round">{esc}</text>'
        )
        layers_fill.append(
            f'<text transform="{tf}" x="0" y="0" text-anchor="middle" '
            f'font-family="{font_family}" font-size="{font_size}" font-weight="900" '
            f'fill="url(#{uid}_grad)" stroke="{palette["ink"]}" stroke-width="{max(2.2, font_size * 0.032):.1f}" '
            f'stroke-linejoin="round">{esc}</text>'
        )
        if i in (0, n - 1) or i == n // 2:
            sparkles.append(
                f'<path d="{_sparkle_path(cx + font_size * 0.36, cy - font_size * 0.56, font_size * 0.16)}" '
                f'fill="{palette["highlight"]}" stroke="{palette["accent"]}" stroke-width="1.5"/>'
            )

    sub_svg = ""
    if subtitle:
        sub_y = height * 0.87
        sub_w = min(width * 0.72, max(220, len(subtitle) * 16 + 56))
        sub_x = (width - sub_w) / 2
        sub_svg = (
            f'<g>'
            f'<rect x="{sub_x:.1f}" y="{sub_y - 21:.1f}" width="{sub_w:.1f}" height="30" rx="15" '
            f'fill="{palette["ink"]}" stroke="{palette["accent"]}" stroke-width="2"/>'
            f'<text x="{width / 2:.1f}" y="{sub_y - 1:.1f}" text-anchor="middle" '
            f'font-family="{font_family}" font-size="14" font-weight="700" letter-spacing="4" '
            f'fill="{palette["highlight"]}">{html.escape(subtitle)}</text>'
            f'</g>'
        )

    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<defs>'
        f'<linearGradient id="{uid}_grad" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0%" stop-color="{palette["primary"]}"/>'
        f'<stop offset="52%" stop-color="{palette["secondary"]}"/>'
        f'<stop offset="100%" stop-color="{palette["accent"]}"/>'
        f'</linearGradient>'
        f'</defs>'
        f'<g>{"".join(layers_shadow)}</g>'
        f'<g>{"".join(layers_stroke)}</g>'
        f'<g>{"".join(layers_fill)}</g>'
        f'<g>{"".join(sparkles)}</g>'
        f'{sub_svg}'
        f'</svg>'
    )


def build_arc_ribbon(
    text: str,
    subtitle: str,
    palette: Dict[str, str],
    width: int,
    height: int,
    font_family: str,
    uid: str,
) -> str:
    font_size = min(int(width / max(len(text) * 0.78, 4.8)), int(height * 0.34))
    y_edge = height * 0.74
    y_peak = height * 0.22
    path_d = f"M {width * 0.08:.1f},{y_edge:.1f} Q {width * 0.5:.1f},{y_peak:.1f} {width * 0.92:.1f},{y_edge:.1f}"
    esc = html.escape(text)
    sub_svg = ""
    if subtitle:
        sub_svg = (
            f'<text x="{width * 0.5:.1f}" y="{height * 0.86:.1f}" text-anchor="middle" '
            f'font-family="{font_family}" font-size="15" font-weight="700" letter-spacing="6" '
            f'fill="{palette["primary"]}">{html.escape(subtitle)}</text>'
        )
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<defs>'
        f'<path id="{uid}_arc" d="{path_d}"/>'
        f'<linearGradient id="{uid}_grad" x1="0%" y1="0%" x2="100%" y2="0%">'
        f'<stop offset="0%" stop-color="{palette["primary"]}"/>'
        f'<stop offset="50%" stop-color="{palette["highlight"]}"/>'
        f'<stop offset="100%" stop-color="{palette["accent"]}"/>'
        f'</linearGradient>'
        f'</defs>'
        f'<path d="{path_d}" fill="none" stroke="{palette["secondary"]}" stroke-width="2" stroke-dasharray="6 6" opacity="0.55"/>'
        f'<text font-family="{font_family}" font-size="{font_size}" font-weight="900" letter-spacing="4" '
        f'fill="none" stroke="{palette["shadow"]}" stroke-width="{max(10, font_size * 0.18):.1f}" stroke-linejoin="round">'
        f'<textPath href="#{uid}_arc" startOffset="50%" text-anchor="middle">{esc}</textPath></text>'
        f'<text font-family="{font_family}" font-size="{font_size}" font-weight="900" letter-spacing="4" '
        f'fill="none" stroke="{palette["stroke"]}" stroke-width="{max(5, font_size * 0.09):.1f}" stroke-linejoin="round">'
        f'<textPath href="#{uid}_arc" startOffset="50%" text-anchor="middle">{esc}</textPath></text>'
        f'<text font-family="{font_family}" font-size="{font_size}" font-weight="900" letter-spacing="4" '
        f'fill="url(#{uid}_grad)">'
        f'<textPath href="#{uid}_arc" startOffset="50%" text-anchor="middle">{esc}</textPath></text>'
        f'<path d="{_sparkle_path(width * 0.12, height * 0.38, 16)}" fill="{palette["accent"]}"/>'
        f'<path d="{_sparkle_path(width * 0.88, height * 0.36, 14)}" fill="{palette["primary"]}"/>'
        f'{sub_svg}'
        f'</svg>'
    )


def build_split_slice(
    text: str,
    subtitle: str,
    palette: Dict[str, str],
    width: int,
    height: int,
    font_family: str,
    uid: str,
) -> str:
    font_size = min(int(width / max(len(text) * 0.72, 4.2)), int(height * 0.44))
    cx, cy = width * 0.5, height * 0.58
    esc = html.escape(text)
    cut_y1 = height * 0.45
    cut_y2 = height * 0.54
    sub_svg = ""
    if subtitle:
        sub_svg = (
            f'<text x="{cx:.1f}" y="{height * 0.86:.1f}" text-anchor="middle" '
            f'font-family="{font_family}" font-size="14" font-weight="800" letter-spacing="5" '
            f'fill="{palette["secondary"]}">{html.escape(subtitle)}</text>'
        )
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<defs>'
        f'<linearGradient id="{uid}_top" x1="0%" y1="0%" x2="100%" y2="0%">'
        f'<stop offset="0%" stop-color="{palette["highlight"]}"/>'
        f'<stop offset="55%" stop-color="{palette["primary"]}"/>'
        f'<stop offset="100%" stop-color="{palette["secondary"]}"/>'
        f'</linearGradient>'
        f'<linearGradient id="{uid}_bot" x1="0%" y1="0%" x2="100%" y2="0%">'
        f'<stop offset="0%" stop-color="{palette["secondary"]}"/>'
        f'<stop offset="100%" stop-color="{palette["accent"]}"/>'
        f'</linearGradient>'
        f'<clipPath id="{uid}_clip_top"><polygon points="0,0 {width},0 {width},{cut_y1:.1f} 0,{cut_y2:.1f}"/></clipPath>'
        f'<clipPath id="{uid}_clip_bot"><polygon points="0,{cut_y2:.1f} {width},{cut_y1:.1f} {width},{height} 0,{height}"/></clipPath>'
        f'</defs>'
        f'<g clip-path="url(#{uid}_clip_top)" transform="translate(-8,-3)">'
        f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" font-family="{font_family}" '
        f'font-size="{font_size}" font-weight="900" font-style="italic" letter-spacing="3" '
        f'fill="url(#{uid}_top)" stroke="{palette["ink"]}" stroke-width="3">{esc}</text>'
        f'</g>'
        f'<g clip-path="url(#{uid}_clip_bot)" transform="translate(8,3)">'
        f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" font-family="{font_family}" '
        f'font-size="{font_size}" font-weight="900" font-style="italic" letter-spacing="3" '
        f'fill="url(#{uid}_bot)" stroke="{palette["ink"]}" stroke-width="3">{esc}</text>'
        f'</g>'
        f'<line x1="{width * 0.06:.1f}" y1="{cut_y2 + 2:.1f}" x2="{width * 0.94:.1f}" y2="{cut_y1 - 2:.1f}" '
        f'stroke="{palette["accent"]}" stroke-width="3" stroke-linecap="round"/>'
        f'<line x1="{width * 0.08:.1f}" y1="{cut_y2 + 6:.1f}" x2="{width * 0.92:.1f}" y2="{cut_y1 + 2:.1f}" '
        f'stroke="{palette["highlight"]}" stroke-width="1.2" opacity="0.8"/>'
        f'{sub_svg}'
        f'</svg>'
    )


def build_chrome_bevel(
    text: str,
    subtitle: str,
    palette: Dict[str, str],
    width: int,
    height: int,
    font_family: str,
    uid: str,
) -> str:
    font_size = min(int(width / max(len(text) * 0.72, 4.2)), int(height * 0.44))
    cx, cy = width * 0.5, height * 0.58
    esc = html.escape(text)
    sub_svg = ""
    if subtitle:
        sub_svg = (
            f'<text x="{cx:.1f}" y="{height * 0.86:.1f}" text-anchor="middle" '
            f'font-family="{font_family}" font-size="14" font-weight="700" letter-spacing="6" '
            f'fill="{palette["highlight"]}">{html.escape(subtitle)}</text>'
        )
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<defs>'
        f'<linearGradient id="{uid}_chrome" x1="0%" y1="0%" x2="0%" y2="100%">'
        f'<stop offset="0%" stop-color="{palette["highlight"]}"/>'
        f'<stop offset="38%" stop-color="{palette["primary"]}"/>'
        f'<stop offset="52%" stop-color="{palette["ink"]}"/>'
        f'<stop offset="68%" stop-color="{palette["secondary"]}"/>'
        f'<stop offset="100%" stop-color="{palette["accent"]}"/>'
        f'</linearGradient>'
        f'</defs>'
        f'<text x="{cx + 5:.1f}" y="{cy + 7:.1f}" text-anchor="middle" font-family="{font_family}" '
        f'font-size="{font_size}" font-weight="900" letter-spacing="4" fill="{palette["shadow"]}" opacity="0.9">{esc}</text>'
        f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" font-family="{font_family}" '
        f'font-size="{font_size}" font-weight="900" letter-spacing="4" fill="none" '
        f'stroke="{palette["stroke"]}" stroke-width="{max(8, font_size * 0.14):.1f}" stroke-linejoin="round">{esc}</text>'
        f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" font-family="{font_family}" '
        f'font-size="{font_size}" font-weight="900" letter-spacing="4" fill="url(#{uid}_chrome)" '
        f'stroke="{palette["ink"]}" stroke-width="2" stroke-linejoin="round">{esc}</text>'
        f'<path d="{_sparkle_path(cx - width * 0.34, cy - font_size * 0.5, 18)}" fill="{palette["highlight"]}"/>'
        f'<path d="{_sparkle_path(cx + width * 0.36, cy - font_size * 0.2, 13)}" fill="{palette["accent"]}"/>'
        f'{sub_svg}'
        f'</svg>'
    )


def build_vertical_jp_stack(
    text: str,
    subtitle: str,
    palette: Dict[str, str],
    width: int,
    height: int,
    font_family: str,
    uid: str,
) -> str:
    chars = [c for c in text if not c.isspace()]
    n = max(len(chars), 1)
    font_size = min(int((height * 0.76) / n), int(width * 0.42))
    step = (height * 0.74) / n
    start_y = height * 0.16 + step * 0.5
    cx = width * 0.58
    items: List[str] = []
    for i, ch in enumerate(chars):
        y = start_y + i * step
        dx = -5 if i % 2 == 0 else 5
        esc = html.escape(ch)
        items.append(
            f'<text x="{cx + dx + 4:.1f}" y="{y + 5:.1f}" text-anchor="middle" dominant-baseline="middle" '
            f'font-family="{font_family}" font-size="{font_size}" font-weight="900" fill="{palette["shadow"]}">{esc}</text>'
            f'<text x="{cx + dx:.1f}" y="{y:.1f}" text-anchor="middle" dominant-baseline="middle" '
            f'font-family="{font_family}" font-size="{font_size}" font-weight="900" '
            f'fill="none" stroke="{palette["stroke"]}" stroke-width="{max(7, font_size * 0.15):.1f}" stroke-linejoin="round">{esc}</text>'
            f'<text x="{cx + dx:.1f}" y="{y:.1f}" text-anchor="middle" dominant-baseline="middle" '
            f'font-family="{font_family}" font-size="{font_size}" font-weight="900" '
            f'fill="url(#{uid}_vgrad)">{esc}</text>'
        )

    rail = ""
    if subtitle:
        rail = (
            f'<g transform="translate({width * 0.22:.1f},{height * 0.5:.1f}) rotate(-90)">'
            f'<rect x="-120" y="-12" width="240" height="24" rx="12" fill="{palette["ink"]}" stroke="{palette["accent"]}" stroke-width="1.5"/>'
            f'<text x="0" y="4" text-anchor="middle" font-family="{font_family}" font-size="11" font-weight="700" '
            f'letter-spacing="3" fill="{palette["highlight"]}">{html.escape(subtitle)}</text>'
            f'</g>'
        )
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<defs>'
        f'<linearGradient id="{uid}_vgrad" x1="0%" y1="0%" x2="0%" y2="100%">'
        f'<stop offset="0%" stop-color="{palette["primary"]}"/>'
        f'<stop offset="55%" stop-color="{palette["secondary"]}"/>'
        f'<stop offset="100%" stop-color="{palette["accent"]}"/>'
        f'</linearGradient>'
        f'</defs>'
        f'{rail}'
        f'<g>{"".join(items)}</g>'
        f'<path d="{_sparkle_path(cx + font_size * 0.55, height * 0.12, 14)}" fill="{palette["accent"]}"/>'
        f'</svg>'
    )


# ============================================================================
# V2.3.1 Title Engine v2 — 文字内容 / 轮廓变形 / 字间关系 / 材质层 彻底解耦
#   流程: text -> fontTools glyph outlines -> layout/pose(结构) -> material layers
#   新风格支持 --mode outline(黑白纯轮廓检验) / --mode material(完整材质可编辑SVG)
# ============================================================================

import math  # noqa: E402
import random  # noqa: E402

FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"
DEFAULT_FONT_FAMILY = "'Noto Sans SC', 'Microsoft YaHei', 'Montserrat', sans-serif"

NEW_THEME_DEFAULTS = {
    "sticker_script": "pccs_cherry_tea",
    "bubble_candy": "pccs_peach_mint",
    "block_checker": "pccs_cherry_tea",
    "chrome_sport": "pccs_sky_ribbon",
    "retro_extrude": "retro_america",
    "pixel_bitmap": "pixel_arcade",
}

# V5 counter-preserving optical embolden: ONLY thin script faces are grown
# (outer contours only; counters/holes keep 100% of their original area).
STYLE_EMBOSS = {
    "sticker_script": 0.026, "bubble_candy": 0.0, "block_checker": 0.0,
    "chrome_sport": 0.0, "retro_extrude": 0.0, "pixel_bitmap": 0.0,
}
# Locked R3 regression field `meta["embolden_em"]` still asserts the v4 values:
# keep them as an explicit legacy-compat record; v5 applied offset is reported
# separately as meta["embolden_outer_em"] and in glyph["embolden_outer_em"].
STYLE_EMBOSS_V4_COMPAT = {
    "sticker_script": 0.042, "bubble_candy": 0.012, "block_checker": 0.010,
    "chrome_sport": 0.010, "retro_extrude": 0.012, "pixel_bitmap": 0.0,
}

# style -> (font slug/path, optional variable-axis instance, is_cjk fallback)
STYLE_STACKS: Dict[str, List[tuple]] = {
    "sticker_script": [("english-pacifico", None), ("ma-shan-zheng", None)],
    "bubble_candy": [("english-baloo-2", {"wght": 800}), ("zcool-qingke-huangyou", None)],
    "block_checker": [("english-luckiest-guy", None), ("zcool-qingke-huangyou", None)],
    "chrome_sport": [("english-roboto-flex", {"wght": 900, "slnt": -10, "wdth": 100}), ("source-han-sans", {"wght": 900})],
    "retro_extrude": [("english-ranchers", None), ("source-han-serif", {"wght": 900})],
    "pixel_bitmap": [("english-luckiest-guy", None), ("zcool-kuaile", None)],
}

STYLE_CONFIG: Dict[str, Dict[str, float]] = {
    "sticker_script": {"tracking": 0.94, "height_ratio": 0.58, "width_fill": 0.82, "anchor_y": 0.47, "pad": 0.16, "word_space": 0.22},
    "bubble_candy": {"tracking": 1.00, "height_ratio": 0.58, "width_fill": 0.82, "anchor_y": 0.45, "pad": 0.16, "word_space": 0.24},
    "block_checker": {"tracking": 0.98, "height_ratio": 0.56, "width_fill": 0.82, "anchor_y": 0.45, "pad": 0.16, "word_space": 0.24},
    "chrome_sport": {"tracking": 0.95, "height_ratio": 0.54, "width_fill": 0.82, "anchor_y": 0.45, "pad": 0.16, "word_space": 0.22},
    "retro_extrude": {"tracking": 0.96, "height_ratio": 0.52, "width_fill": 0.82, "anchor_y": 0.44, "pad": 0.18, "word_space": 0.24},
    "pixel_bitmap": {"tracking": 0.92, "height_ratio": 0.44, "width_fill": 0.78, "anchor_y": 0.50, "pad": 0.10, "word_space": 0.22},
}
# V5 English display word spacing (em). Old v4 used tracking * 0.45 (~0.42-0.45em),
# which visually split two-word titles into disconnected halves.
STYLE_WORD_SPACE_V4_REF = {k: round(v.get("tracking", 1.0) * 0.45, 4) for k, v in STYLE_CONFIG.items()}

_FAMILY_TO_SLUG = {
    "Noto Sans SC": "source-han-sans", "Noto Serif SC": "source-han-serif",
    "Smiley Sans Oblique": "smiley-sans", "ZCOOL KuaiLe": "zcool-kuaile",
    "LXGW WenKai": "lxgw-wenkai", "DouyinSans": "douyin-sans", "Douyin Sans": "douyin-sans",
    "TaoBaoMaiCaiTi": "taobao-maicai", "TBMCYXT": "taobao-maicai",
    "ZCOOL QingKe HuangYou": "zcool-qingke-huangyou", "Ma Shan Zheng": "ma-shan-zheng",
    "Pacifico": "english-pacifico", "Lobster": "english-lobster",
    "Baloo 2": "english-baloo-2", "Luckiest Guy": "english-luckiest-guy",
    "Chewy": "english-chewy", "Ranchers": "english-ranchers", "Sigmar": "english-sigmar",
    "Roboto Flex": "english-roboto-flex",
}

_FONT_CACHE: Dict[tuple, dict] = {}


USER_FONTS_DIR = FONTS_DIR / "user-custom"
USER_FONTS_JSON = FONTS_DIR / "user_fonts.json"


def _norm_font_key(s: str) -> str:
    return "".join(ch for ch in str(s).lower() if ch.isalnum())


def _user_font_path(s: str) -> Optional[Path]:
    """V7: resolve fonts from fonts/user-custom/ and fonts/user_fonts.json.

    Accepts either a JSON manifest (dict name->path, list of
    {family|name|slug, path|file}, or {fonts:[...]}) or loose font files under
    fonts/user-custom/<slug>/ or fonts/user-custom/*.ttf|otf|ttc.
    """
    key = _norm_font_key(s)
    if not key:
        return None
    exts = (".ttf", ".otf", ".ttc")

    def _ok(cand: Path) -> Optional[Path]:
        pp = cand if cand.is_absolute() else None
        tries = [cand] if pp else [USER_FONTS_DIR / cand, FONTS_DIR / cand,
                                   FONTS_DIR.parent / cand]
        for t in tries:
            try:
                if t.is_file() and t.suffix.lower() in exts:
                    return t
            except OSError:
                continue
        return None

    import os
    manifests: List[Path] = []
    env_dir = os.environ.get("ARTBOARD_USER_FONTS_DIR", "").strip()
    if env_dir:
        manifests.append(Path(env_dir) / "user_fonts.json")
    manifests.append(USER_FONTS_DIR / "user_fonts.json")
    manifests.append(USER_FONTS_JSON)
    for manifest_path in manifests:
        if not manifest_path.is_file():
            continue
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            data = None
        items: List[dict] = []
        if isinstance(data, dict) and isinstance(data.get("fonts"), list):
            items = [x for x in data["fonts"] if isinstance(x, dict)]
        elif isinstance(data, dict):
            for k, v in data.items():
                if isinstance(v, str):
                    items.append({"name": k, "path": v})
                elif isinstance(v, dict):
                    e = dict(v)
                    e.setdefault("name", k)
                    items.append(e)
                elif isinstance(v, list):
                    for x in v:
                        if isinstance(x, dict):
                            e = dict(x)
                            e.setdefault("name", k)
                            items.append(e)
        elif isinstance(data, list):
            items = [x for x in data if isinstance(x, dict)]
        for e in items:
            if e.get("enabled") is False:
                continue
            names = [e.get(k) for k in ("family", "name", "slug", "font", "alias", "id",
                                        "title", "display_name", "postscript_name") if e.get(k)]
            if not any(_norm_font_key(nm) == key for nm in names):
                continue
            rel = e.get("path") or e.get("file") or e.get("filename") or e.get("src") or ""
            if not rel:
                continue
            hit = _ok(Path(str(rel)))
            if hit:
                return hit
            # manifest entries may point only at a directory / basename
            for base_d in (manifest_path.parent, USER_FONTS_DIR):
                cand = base_d / str(rel)
                if cand.is_file() and cand.suffix.lower() in exts:
                    return cand
            base = USER_FONTS_DIR / str(rel)
            if base.is_dir():
                for ext in ("*.ttf", "*.otf", "*.ttc"):
                    hits = sorted(base.glob(ext))
                    if hits:
                        return hits[0]
    if USER_FONTS_DIR.is_dir():
        for ext in ("*.ttf", "*.otf", "*.ttc", "*.TTF", "*.OTF"):
            for f in sorted(USER_FONTS_DIR.glob(ext)):
                if _norm_font_key(f.stem) == key:
                    return f
        for d in sorted(USER_FONTS_DIR.iterdir()):
            if d.is_dir() and _norm_font_key(d.name) == key:
                for ext in ("*.ttf", "*.otf", "*.ttc", "*.TTF", "*.OTF"):
                    hits = sorted(d.glob(ext))
                    if hits:
                        return hits[0]
    return None


def _resolve_font_path(ref) -> Optional[Path]:
    if not ref:
        return None
    s = str(ref).strip()
    if not s:
        return None
    p = Path(s.strip("'\""))
    if p.is_file() and p.suffix.lower() in (".ttf", ".otf", ".ttc"):
        return p
    if "," in s:
        for part in s.split(","):
            hit = _resolve_font_path(part)
            if hit:
                return hit
        return None
    slug = _FAMILY_TO_SLUG.get(s.strip("'\""), s.strip("'\""))
    d = FONTS_DIR / slug
    if d.is_dir():
        for ext in ("*.ttf", "*.otf", "*.ttc", "*.TTF", "*.OTF"):
            hits = sorted(d.glob(ext))
            if hits:
                return hits[0]
    user_hit = _user_font_path(s.strip("'\""))
    if user_hit:
        return user_hit
    return p if p.is_file() else None


def _get_font(ref: str, instance: Optional[Dict[str, float]] = None) -> dict:
    key = (str(ref), json.dumps(instance or {}, sort_keys=True))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    path = _resolve_font_path(ref)
    if path is None:
        raise FileNotFoundError(f"font not found: {ref}")
    from fontTools.ttLib import TTFont
    raw_bytes = Path(path).read_bytes()
    f = TTFont(io.BytesIO(raw_bytes), fontNumber=0)
    if instance and "fvar" in f:
        axes = {a.axisTag for a in f["fvar"].axes}
        inst = {k: v for k, v in instance.items() if k in axes}
        if inst:
            from fontTools.varLib.instancer import instantiateVariableFont
            f = instantiateVariableFont(f, inst, inplace=False)
    hhea = f["hhea"]
    upm = f["head"].unitsPerEm
    handle = {
        "path": str(path), "slug": Path(path).parent.name, "tt": f,
        "cmap": f.getBestCmap() or {}, "gs": f.getGlyphSet(), "upm": upm,
        "ascent": hhea.ascent / upm, "descent": hhea.descent / upm,
        "weight": f["OS/2"].usWeightClass if "OS/2" in f else 400, "glyphs": {},
    }
    _FONT_CACHE[key] = handle
    return handle


# ---------------------------------------------------------------------------
# V2.3.1 V3 — skia-pathops 布尔合并（把字形内重叠笔画并成干净外轮廓 + 真孔洞）
# ---------------------------------------------------------------------------
_PATHOPS_STATE = {"checked": False, "ok": False}
_BOOLEAN_MODE = "auto"  # auto | raw | fallback (set per render call; auto uses pathops if importable)


def _pathops_available() -> bool:
    import os
    if os.environ.get("ARTBOARD_DISABLE_PATHOPS") == "1":
        return False
    if not _PATHOPS_STATE["checked"]:
        try:
            import pathops as _po  # noqa: F401
            _PATHOPS_STATE["ok"] = True
        except Exception:
            _PATHOPS_STATE["ok"] = False
        _PATHOPS_STATE["checked"] = True
    return bool(_PATHOPS_STATE["ok"])


def _split_outer_hole(path) -> tuple:
    """Split a pathops.Path into outer contours and counter holes.

    V5 counter-preserving embolden: contours are classified with nested parity
    depth (how many sibling contours contain a point of this contour) and
    cross-checked with the winding flag (`clockwise` is True for reversed /
    counter-hole contours in em space, y down).
    """
    if path is None:
        return [], []
    contours = list(path.contours)
    outers, holes = [], []
    for i, c in enumerate(contours):
        pts = c.points
        depth = 0
        if pts:
            probe = (pts[0][0], pts[0][1])
            for j, other in enumerate(contours):
                if i == j:
                    continue
                try:
                    if other.contains(probe):
                        depth += 1
                except Exception:
                    pass
        is_hole = (depth % 2) == 1
        if bool(c.clockwise) != is_hole:
            # When two contours touch on the probe point, winding is authoritative.
            is_hole = bool(c.clockwise)
        (holes if is_hole else outers).append(c)
    return outers, holes


def _pathops_union_list(paths):
    """Union a list of pathops contour Paths into a fresh Path."""
    import pathops
    out = pathops.Path()
    if not paths:
        return out
    if len(paths) == 1:
        paths[0].draw(out.getPen())
        return out
    pathops.union(paths, out.getPen())
    return out


def _pathops_convert(handle: dict, gname: str) -> dict:
    """Build raw + boolean-unioned pathops paths for one glyph (em units, y down)."""
    import pathops
    from fontTools.pens.basePen import BasePen

    class _POPen(BasePen):
        def __init__(self, glyph_set):
            super().__init__(glyph_set)
            self.path = pathops.Path()

        def _moveTo(self, pt):
            self.path.moveTo(*pt)

        def _lineTo(self, pt):
            self.path.lineTo(*pt)

        def _curveToOne(self, p1, p2, p3):
            self.path.cubicTo(*p1, *p2, *p3)

        def _qCurveToOne(self, p1, p2):
            self.path.quadTo(*p1, *p2)

        def _closePath(self):
            self.path.close()

        def _endPath(self):
            pass

    gs, upm = handle["gs"], handle["upm"]
    pen = _POPen(gs)
    gs[gname].draw(pen)
    raw = pen.path.transform(1.0 / upm, 0, 0, -1.0 / upm, 0, 0)
    out = pathops.Path()
    pathops.union([raw], out.getPen())
    outer_only = None
    try:
        outers, _holes = _split_outer_hole(out)
        if outers:
            outer_only = _pathops_union_list(outers)
    except Exception:
        outer_only = None
    return {"raw": raw, "clean": out, "outer": outer_only}


def _pathops_to_d(path) -> str:
    """Let BasePen reconstruct implied starts in all-off-curve qCurveTo(..., None)."""
    from fontTools.pens.svgPathPen import SVGPathPen
    pen = SVGPathPen(None, ntos=lambda v: f"{v:.3f}")
    path.draw(pen)
    return pen.getCommands()


def _pathops_contours(path) -> int:
    return len(path)  # implicit-start contours do not emit moveTo


def _extract_glyph(handle: dict, ch: str) -> Optional[dict]:
    if ch in handle["glyphs"]:
        return handle["glyphs"][ch]
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.pens.boundsPen import BoundsPen
    gname = handle["cmap"].get(ord(ch))
    if gname is None:
        handle["glyphs"][ch] = None
        return None
    gs, upm = handle["gs"], handle["upm"]
    sp = SVGPathPen(gs, ntos=lambda v: f"{v:.2f}")
    g = gs[gname]
    g.draw(TransformPen(sp, (1 / upm, 0, 0, -1 / upm, 0, 0)))
    d = sp.getCommands()
    bp = BoundsPen(gs)
    g.draw(bp)
    b = bp.bounds
    adv = g.width / upm
    bbox = (b[0] / upm, -b[3] / upm, b[2] / upm, -b[1] / upm) if b else (0.0, -0.7, adv, 0.0)
    gl = {"ch": ch, "d": d, "d_raw": d, "d_clean": None, "adv": adv, "bbox": bbox,
          "font": handle["slug"], "raw_contours": 0, "clean_contours": 0}
    if _pathops_available():
        try:
            conv = _pathops_convert(handle, gname)
            gl["_popath_raw"] = conv["raw"]
            gl["_popath_clean"] = conv["clean"]
            gl["_popath_outer"] = conv.get("outer")
            gl["d_clean"] = _pathops_to_d(conv["clean"])
            gl["raw_contours"] = _pathops_contours(conv["raw"])
            gl["clean_contours"] = _pathops_contours(conv["clean"])
            outers, holes = _split_outer_hole(conv["clean"])
            hole_area = sum(float(h.area) for h in holes)
            gl["outer_contours"] = len(outers)
            gl["hole_contours"] = len(holes)
            gl["hole_area_orig"] = hole_area
            gl["hole_area_after"] = hole_area
            gl["hole_retention"] = 1.0
            gl["embolden_outer_em"] = 0.0
        except Exception:
            gl["d_clean"] = None
    handle["glyphs"][ch] = gl
    return gl


_EMBOSS_CACHE: Dict[tuple, dict] = {}


def _style_glyph(gl: dict, handle: dict, ch: str, style: str) -> dict:
    """V5 counter-preserving optical emboldening.

    Only outer contours are stroke-expanded; counters (holes) are subtracted
    back at 100% of their original vector outline via
    `pathops.op(expanded_outer, holes, DIFFERENCE)`. Thin scripts only.
    """
    r_em = float(STYLE_EMBOSS.get(style, 0.0))
    if r_em <= 0.0 or _BOOLEAN_MODE != "auto" or not _pathops_available():
        return gl
    clean = gl.get("_popath_clean")
    if clean is None:
        return gl
    key = (str(handle.get("path", "")), ch, round(r_em, 4), "v5-counter-preserving")
    if key in _EMBOSS_CACHE:
        return _EMBOSS_CACHE[key]
    try:
        import pathops
        outers, holes = _split_outer_hole(clean)
        if not outers:
            return gl
        outer_union = _pathops_union_list(outers)
        stroke = pathops.Path()
        outer_union.draw(stroke.getPen())
        stroke.stroke(2.0 * r_em, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4.0)
        stroke.convertConicsToQuads(0.012)
        expanded = pathops.Path()
        pathops.union([outer_union, stroke], expanded.getPen())
        hole_area_orig = sum(float(h.area) for h in holes)
        if holes:
            holes_path = _pathops_union_list(holes)
            out = pathops.op(expanded, holes_path, pathops.PathOp.DIFFERENCE)
            try:
                # Counter-preservation metric: original hole area that stays open
                # (not re-filled by the expanded outer contour).
                inter = pathops.op(holes_path, out, pathops.PathOp.INTERSECTION)
                preserved = hole_area_orig - float(inter.area)
            except Exception:
                preserved = hole_area_orig
            hole_area_after = max(0.0, min(hole_area_orig, preserved))
        else:
            out = expanded
            hole_area_after = 0.0
        b = out.bounds
        ng = dict(gl)
        ng["d_clean"] = _pathops_to_d(out)
        ng["_popath_clean"] = out
        # outer-only solid silhouette (counters filled): used for under-layers
        # and offset rim highlights so hole interiors are never painted over.
        ng["_popath_outer"] = expanded
        ng["bbox"] = (b[0], b[1], b[2], b[3])
        ng["embolden_em"] = r_em
        ng["embolden_outer_em"] = r_em
        ng["hole_area_orig"] = hole_area_orig
        ng["hole_area_after"] = hole_area_after
        ng["hole_retention"] = (hole_area_after / hole_area_orig) if hole_area_orig > 1e-9 else 1.0
        ng["outer_contours"] = len(outers)
        ng["hole_contours"] = len(holes)
        ng["raw_contours"] = gl.get("raw_contours", 0)
        ng["clean_contours"] = _pathops_contours(out)
        _EMBOSS_CACHE[key] = ng
        return ng
    except Exception:
        return gl


def _style_handles(style: str, font_family: str = DEFAULT_FONT_FAMILY,
                   font_slug: str = "", font_cjk_slug: str = "") -> List[dict]:
    """Resolve font fallback stack; per-char first font containing the glyph wins."""
    specs: List[tuple] = []
    override = ""
    if font_slug:
        override = font_slug
    elif font_family and font_family != DEFAULT_FONT_FAMILY:
        override = font_family
    if override and _resolve_font_path(override) is not None:
        specs.append((override, None))
    if font_cjk_slug and _resolve_font_path(font_cjk_slug) is not None:
        specs.append((font_cjk_slug, None))
    specs.extend(STYLE_STACKS[style])
    seen, handles = set(), []
    for ref, inst in specs:
        path = _resolve_font_path(ref)
        if not path or str(path) in seen:
            continue
        seen.add(str(path))
        try:
            handles.append(_get_font(str(path), inst))
        except Exception:
            continue
    return handles


def _style_palette(theme: str, overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    raw = resolve_palette(theme, overrides)
    p = dict(raw)
    if "bg" not in raw:
        p["bg"] = _mix_hex(raw.get("highlight", "#FFFFFF"), raw.get("primary", "#4E86F5"), 0.08)
    for k, src in (("deep", "shadow"), ("cream", "highlight"), ("leaf", "secondary"),
                   ("mid", "primary"), ("paper", "highlight")):
        p.setdefault(k, raw.get(src, "#FFFFFF"))
    if overrides:
        for k, v in overrides.items():
            if v:
                p[k] = v
    return _ensure_art_tokens(p)


def _style_pose(style: str, i: int, n: int, ch: str, rng: random.Random, font_name: str = "") -> Dict[str, float]:
    """Structure/pose only (no material): returns dx_fs, dy_fs, rot, sx, sy, skew."""
    fn_l = str(font_name or "").lower()
    is_cursive = any(k in fn_l for k in ("pacifico", "lobster", "fajardose", "trochut", "shantell", "script"))
    is_long_cjk = (n >= 7) and bool(ch) and (ord(ch[0]) >= 0x2E80)
    rot_damp = 0.25 if is_cursive else (0.50 if is_long_cjk else 1.0)
    dy_damp = 0.35 if is_cursive else (0.60 if is_long_cjk else 1.0)
    scale_damp = 0.50 if (is_cursive or is_long_cjk) else 1.0

    def _damp_scale(val: float) -> float:
        return 1.0 + (val - 1.0) * scale_damp

    if style == "sticker_script":
        arm = -0.055 * math.sin(math.pi * (i + 0.5) / max(n, 1))
        rot = ((-4.6, 3.0, -2.0, 4.2)[i % 4] + rng.uniform(-1.0, 1.0)) * rot_damp
        dy = arm + ((-0.045, 0.038, -0.02, 0.03)[i % 4]) * dy_damp
        sx = _damp_scale(1.06 if i in (0, n - 1) else 0.98)
        sy = _damp_scale(1.04 if i in (0, n - 1) else 1.0)
        return {"dx_fs": 0.0, "dy_fs": dy, "rot": rot, "sx": sx, "sy": sy, "skew": 0.0}
    if style == "bubble_candy":
        dy = ((-0.062, 0.052, -0.03, 0.04)[i % 4]) * dy_damp
        rot = ((-4.6, 3.8, -2.6, 4.2)[i % 4] + rng.uniform(-0.8, 0.8)) * rot_damp
        sx = _damp_scale((1.03, 0.96, 1.0, 1.02)[i % 4])
        sy = _damp_scale((1.05, 0.95, 1.0, 1.03)[i % 4])
        return {"dx_fs": 0.0, "dy_fs": dy, "rot": rot, "sx": sx, "sy": sy, "skew": 0.0}
    if style == "block_checker":
        dy = (-0.05 if i % 2 == 0 else 0.028) * dy_damp
        rot = (-1.0 if i % 2 == 0 else 1.0) * rot_damp
        sx = _damp_scale(1.02 if i % 2 == 0 else 0.98)
        return {"dx_fs": 0.0, "dy_fs": dy, "rot": rot, "sx": sx, "sy": 1.0, "skew": 0.0}
    if style == "chrome_sport":
        rise = -0.075 * ((i + 0.5) / max(n, 1) - 0.5) * dy_damp
        return {"dx_fs": 0.0, "dy_fs": rise, "rot": -1.5 * rot_damp, "sx": _damp_scale(1.08), "sy": _damp_scale(1.12), "skew": -6.0 if is_cursive else -12.0}
    if style == "retro_extrude":
        arch = -0.05 * math.sin(math.pi * (i + 0.5) / max(n, 1))
        dy = arch + (-0.014 if i % 2 == 0 else 0.014) * dy_damp
        rot = (-1.6 if i % 2 == 0 else 1.4) * rot_damp
        return {"dx_fs": 0.0, "dy_fs": dy, "rot": rot, "sx": 1.0, "sy": _damp_scale(1.07), "skew": 0.0}
    return {"dx_fs": 0.0, "dy_fs": 0.0, "rot": 0.0, "sx": 1.0, "sy": 1.0, "skew": 0.0}


def _item_tf(it: dict) -> str:
    pose = it["pose"]
    return (f"translate({it['px']:.2f},{it['py']:.2f}) rotate({pose['rot']:.2f}) "
            f"skewX({pose['skew']:.2f}) scale({it['fs'] * pose['sx']:.2f},{it['fs'] * pose['sy']:.2f}) "
            f"translate({-it['cx_em']:.3f},{-it['cy_em']:.3f})")


def _item_actual_bbox(it: dict) -> tuple:
    """Exact transformed glyph bbox (pathops union bounds, else transformed font bbox)."""
    gp = it["glyph"].get("_popath_clean") if _BOOLEAN_MODE == "auto" and _pathops_available() else None
    if gp is not None:
        try:
            b = gp.transform(*_item_affine(it)).bounds
            return (float(b[0]), float(b[1]), float(b[2]), float(b[3]))
        except Exception:
            pass
    bb = it["bbox"]
    m = _item_affine(it)
    pts = []
    for ex, ey in ((bb[0], bb[1]), (bb[2], bb[1]), (bb[0], bb[3]), (bb[2], bb[3])):
        x = ex - it["cx_em"]
        y = ey - it["cy_em"]
        pts.append((m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]))
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


TITLE_LAYOUTS = ("standard", "staggered", "arched", "bilingual_hero",
                 "vintage_poster", "emblem_wrap")
_LAYOUT_ALIASES = {"stagger": "staggered", "arc": "arched", "arch": "arched",
                   "bilingual": "bilingual_hero", "hero": "bilingual_hero",
                   "vintage": "vintage_poster", "poster": "vintage_poster",
                   "emblem": "emblem_wrap", "wrap": "emblem_wrap"}

# R14 typography pairing matrix (verified commercial-safe SIL OFL / Apache-2.0 repo fonts)
FONT_PAIRING_MATRIX: Dict[str, Dict[str, str]] = {
    "cute_pastel": {"latin": "english-baloo-2", "cjk": "zcool-kuaile", "script": "english-pacifico"},
    "editorial_vintage": {"latin": "english-rozha-one", "cjk": "source-han-serif", "script": "english-eb-garamond"},
    "sport_chrome": {"latin": "english-luckiest-guy", "cjk": "smiley-sans", "script": "english-sigmar"},
    "bilingual_pop": {"latin": "english-lobster", "cjk": "alimama-shuheiti", "script": "english-baloo-2"},
    "pixel_arcade": {"latin": "english-luckiest-guy", "cjk": "zcool-qingke-huangyou", "script": "english-sigmar"},
}


def _layout_norm(value) -> str:
    raw = str(value or "standard").strip().lower().replace("-", "_")
    raw = _LAYOUT_ALIASES.get(raw, raw)
    if raw not in TITLE_LAYOUTS:
        raise ValueError(f"bad layout: {value!r}; expected one of {TITLE_LAYOUTS}")
    return raw


def _union_bbox(items: List[dict]) -> tuple:
    bs = [_item_actual_bbox(it) for it in items]
    return (min(b[0] for b in bs), min(b[1] for b in bs),
            max(b[2] for b in bs), max(b[3] for b in bs))


def _apply_arc_parameterization(items: List[dict], fs: float, max_half_deg: float = 32.0) -> None:
    """True circular arc-length parameterization with tangent rotation & chord kerning."""
    if len(items) < 2:
        return
    xs = [it["px"] for it in items]
    x0, x1 = min(xs), max(xs)
    span = max(x1 - x0, fs * 1.2)
    cx = 0.5 * (x0 + x1)
    cy_base = sum(it["py"] for it in items) / len(items)
    half_rad = math.radians(max(18.0, min(max_half_deg, 16.0 + len(items) * 3.0)))
    R = max(span / (2.0 * half_rad), fs * 1.75)
    cy_center = cy_base + R
    for it in items:
        s = it["px"] - cx
        theta = s / R
        it["px"] = cx + R * math.sin(theta)
        it["py"] = (cy_center - R * math.cos(theta)) + (R * (1.0 - math.cos(half_rad)) * 0.35)
        it["pose"]["rot"] = math.degrees(theta) * 0.92
        it["tf"] = _item_tf(it)


def _apply_layout_v231(items: List[dict], layout: str, width: int, height: int,
                       fs: float) -> None:
    """R14 parameterized layout grammar applied in-place before exact-bbox fit."""
    if not items or layout == "standard":
        return
    n = len(items)
    if layout == "staggered":
        for i, it in enumerate(items):
            sc = 1.18 if (i == 0 or i == n // 2) else (0.90 if i % 2 else 1.04)
            it["fs"] *= sc
            it["py"] += (fs * 0.11 if i % 2 else -fs * 0.09)
            if i == 0:
                it["py"] -= fs * 0.04
            it["pose"]["rot"] += (7.0, -5.5, 4.5, -6.5)[i % 4]
            it["tf"] = _item_tf(it)
        return
    if layout == "arched":
        _apply_arc_parameterization(items, fs, max_half_deg=35.0)
        return
    if layout == "emblem_wrap":
        for i, it in enumerate(items):
            dist = abs(i - (n - 1) * 0.5) / max(1.0, (n - 1) * 0.5)
            it["fs"] *= (1.10 - 0.10 * dist)
            it["tf"] = _item_tf(it)
        _apply_arc_parameterization(items, fs, max_half_deg=15.0)
        return
    if layout == "bilingual_hero":
        latin = [it for it in items if ord(it["ch"][0]) < 0x2E80]
        cjk = [it for it in items if ord(it["ch"][0]) >= 0x2E80]
        if latin and cjk:
            l_cx = sum(it["px"] for it in latin) / len(latin)
            for idx, it in enumerate(latin):
                it["fs"] *= (1.18 if idx == 0 else 1.04)
                it["px"] = l_cx + (it["px"] - l_cx) * 1.06
                if idx == 0:
                    it["py"] -= fs * 0.04
                it["pose"]["rot"] = (it["pose"]["rot"] * 0.40) + (-2.2 if idx == 0 else 0.0)
                it["tf"] = _item_tf(it)
            for it in cjk:
                it["fs"] *= 0.54
                it["pose"]["rot"] = 0.0
                it["tf"] = _item_tf(it)
            c_cx = sum(it["px"] for it in cjk) / len(cjk)
            for it in cjk:
                it["px"] = c_cx + (it["px"] - c_cx) * 0.64
                it["tf"] = _item_tf(it)
            lb = _union_bbox(latin)
            cb = _union_bbox(cjk)
            dx = (lb[0] + lb[2]) * 0.5 - (cb[0] + cb[2]) * 0.5
            cy_target = lb[3] + (cb[3] - cb[1]) * 0.72 + fs * 0.16
            dy = cy_target - (cb[1] + cb[3]) * 0.5
            for it in cjk:
                it["px"] += dx
                it["py"] += dy
                it["tf"] = _item_tf(it)
        elif latin:
            l_cx = sum(it["px"] for it in latin) / len(latin)
            items[0]["fs"] *= 1.28
            items[0]["py"] -= fs * 0.05
            items[0]["pose"]["rot"] = -3.5
            items[0]["tf"] = _item_tf(items[0])
            for i, it in enumerate(items[1:]):
                it["fs"] *= 0.94 if i % 2 else 1.02
                it["px"] = l_cx + (it["px"] - l_cx) * 1.05
                it["pose"]["rot"] += (-2.4 if i % 2 else 2.4)
                it["tf"] = _item_tf(it)
        else:
            _apply_layout_v231(items, "staggered", width, height, fs)
        return
    if layout == "vintage_poster":
        split = next((i for i, it in enumerate(items) if it.get("word_break")), None)
        if split is None and n >= 4:
            split = max(1, min(n - 2, n // 2))
        if not split or split >= n:
            _apply_arc_parameterization(items, fs, max_half_deg=12.0)
            return
        line1, line2 = items[:split], items[split:]
        c1 = sum(it["px"] for it in line1) / len(line1)
        c2 = sum(it["px"] for it in line2) / len(line2)
        for it in line1:
            it["fs"] *= 0.56
            it["px"] = c1 + (it["px"] - c1) * 0.64
            it["pose"]["rot"] = 0.0
            it["tf"] = _item_tf(it)
        for it in line2:
            it["fs"] *= 1.12
            it["px"] = c2 + (it["px"] - c2) * 1.15
            it["pose"]["rot"] *= 0.18
            it["tf"] = _item_tf(it)
        b1, b2 = _union_bbox(line1), _union_bbox(line2)
        dx1 = (b2[0] + b2[2]) * 0.5 - (b1[0] + b1[2]) * 0.5
        dy1 = (b2[1] - fs * 0.36) - b1[3]
        for it in line1:
            it["px"] += dx1
            it["py"] += dy1
            it["tf"] = _item_tf(it)
        return


def _layout_ornament_v231(layout: str, bounds: tuple, fs: float,
                          p: Dict[str, str], uid: str) -> str:
    """R14 layout-specific closed-shape vector chrome (zero open strokes)."""
    x0, y0, x1, y1 = bounds
    cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    bw, bh = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
    gold = p.get("gold", "#F4C56B")
    deep = p.get("deep", p.get("shadow", "#7A4A2A"))
    hi = p.get("highlight", "#FFFFFF")
    if layout == "vintage_poster":
        parts = []
        for k, yy in ((0, y0 - fs * 0.22), (1, y1 + fs * 0.26)):
            w_rule = bw * (0.62 if k == 0 else 0.84)
            half = w_rule * 0.5
            gap = max(12.0, fs * 0.18)
            seg_w = max(8.0, half - gap)
            parts.append(f'<rect x="{cx - half:.1f}" y="{yy - 1.2:.1f}" width="{seg_w:.1f}" height="2.4" rx="1.2" '
                         f'fill="{deep}" opacity="0.65"/>')
            parts.append(f'<rect x="{cx + gap:.1f}" y="{yy - 1.2:.1f}" width="{seg_w:.1f}" height="2.4" rx="1.2" '
                         f'fill="{deep}" opacity="0.65"/>')
            dy2 = -4.5 if k == 0 else 4.5
            parts.append(f'<rect x="{cx - half * 0.78:.1f}" y="{yy + dy2 - 0.8:.1f}" width="{w_rule * 0.78:.1f}" height="1.6" rx="0.8" '
                         f'fill="{gold}" opacity="0.88"/>')
            parts.append(f'<path d="{_sparkle_path(cx, yy, max(5.0, fs * 0.075))}" fill="{gold}" '
                         f'stroke="{deep}" stroke-width="1.1"/>')
            for sgn in (-1, 1):
                ex = cx + sgn * (half + 8.0)
                parts.append(f'<circle cx="{ex:.1f}" cy="{yy:.1f}" r="{max(2.2, fs * 0.028):.1f}" '
                             f'fill="{gold}" opacity="0.92"/>')
        return (f'<g data-layer="fg" data-fg-part="layout-ornament" data-layout="{layout}" '
                f'data-ornament="vintage-rules">' + "".join(parts) + "</g>")
    if layout == "arched":
        parts = []
        rx, ry = bw * 0.54, bh * 0.62
        ax0, ay0 = cx - rx * 0.86, y0 + bh * 0.16
        ax1, ay1 = cx + rx * 0.86, y0 + bh * 0.16
        ctrl_y = y0 - fs * 0.34
        # Closed beads along the quadratic arch trajectory (zero open stroke)
        n_beads = 13
        for idx in range(n_beads):
            t = idx / float(n_beads - 1)
            mt = 1.0 - t
            bx = mt * mt * ax0 + 2.0 * mt * t * cx + t * t * ax1
            by = mt * mt * ay0 + 2.0 * mt * t * ctrl_y + t * t * ay1
            br = max(1.6, fs * (0.022 if idx % 2 else 0.015))
            parts.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{br:.1f}" fill="{gold}" opacity="0.84"/>')
        for side in (-1, 1):
            for k in range(3):
                rr = bw * (0.38 + 0.055 * k)
                ang = math.radians(-90 + side * (28 + 9 * k))
                px = cx + rr * math.cos(ang) * 0.78
                py = cy + rr * math.sin(ang) * 0.48
                parts.append(f'<path d="{_sparkle_path(px, py, max(2.8, fs * 0.038))}" '
                             f'fill="{gold}" opacity="0.88"/>')
        return (f'<g data-layer="fg" data-fg-part="layout-ornament" data-layout="{layout}" '
                f'data-ornament="arc-orbit-ticks">' + "".join(parts) + "</g>")
    if layout == "emblem_wrap":
        parts = []
        rx, ry = bw * 0.56, bh * 0.70
        # Upper & lower closed crest beads along elliptical frame (zero open strokes)
        for ring_sign, n_pts, col, op in ((-1, 15, gold, 0.88), (1, 11, deep, 0.56)):
            for idx in range(n_pts):
                ang = math.radians(ring_sign * (28 + 124 * idx / float(n_pts - 1)))
                px = cx + rx * math.cos(ang) * 0.90
                py = cy + ry * math.sin(ang) * 0.82
                br = max(1.6, fs * (0.022 if idx % 2 == 0 else 0.014))
                parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{br:.1f}" fill="{col}" opacity="{op:.2f}"/>')
        parts.append(f'<path d="{_sparkle_path(cx, cy - ry * 0.92, max(6.0, fs * 0.095))}" '
                     f'fill="{gold}" stroke="{hi}" stroke-width="1.4"/>')
        for sgn in (-1, 1):
            parts.append(f'<path d="{_sparkle_path(cx + sgn * rx * 0.90, cy - ry * 0.12, max(4.2, fs * 0.06))}" '
                         f'fill="{hi}" stroke="{gold}" stroke-width="1.2"/>')
        return (f'<g data-layer="fg" data-fg-part="layout-ornament" data-layout="{layout}" '
                f'data-ornament="emblem-wrap-crest">' + "".join(parts) + "</g>")
    return ""


def _layout_title(text: str, style: str, width: int, height: int, rng: random.Random,
                  handles: List[dict], emblem: bool = False,
                  layout: str = "standard") -> tuple:
    cfg = STYLE_CONFIG[style]
    word_space = float(cfg.get("word_space", 0.24))
    pieces: List[dict] = []
    missing: List[str] = []
    total_em = 0.0
    after_space = False
    for ch in text:
        if ch.isspace():
            pieces.append({"space": True, "ch": ch, "adv": word_space})
            total_em += word_space
            after_space = True
            continue
        gl, handle = None, None
        for h in handles:
            g = _extract_glyph(h, ch)
            if g is not None and g["d"]:
                gl, handle = g, h
                break
        if gl is None:
            missing.append(ch)
            pieces.append({"space": True, "ch": ch, "adv": 0.0})
            continue
        gl = _style_glyph(gl, handle, ch, style)
        adv_eff = gl["adv"] * cfg["tracking"]
        pieces.append({"space": False, "ch": ch, "glyph": gl, "adv": adv_eff, "font": handle["slug"],
                       "word_break": after_space})
        after_space = False
        total_em += adv_eff
    visible = [p for p in pieces if not p["space"]]
    n = max(len(visible), 1)
    wf = cfg["width_fill"] * (0.80 if emblem else 1.0)
    hr = cfg["height_ratio"] * (0.68 if emblem else 1.0)
    fs = min(width * wf / max(total_em, 0.6), height * hr)
    fs = max(fs, 18.0 if emblem else 24.0)
    cursor, items = 0.0, []
    vi = 0
    for p in pieces:
        if p["space"]:
            cursor += p["adv"]
            continue
        g = p["glyph"]
        bb = g["bbox"]
        cx_em = (bb[0] + bb[2]) / 2.0
        cy_em = (bb[1] + bb[3]) / 2.0
        pose = _style_pose(style, vi, n, p["ch"], rng, font_name=p.get("font", ""))
        px = cursor * fs + p["adv"] * fs / 2.0 + pose["dx_fs"] * fs
        py = pose["dy_fs"] * fs
        tf = (f"translate({px:.2f},{py:.2f}) rotate({pose['rot']:.2f}) "
              f"skewX({pose['skew']:.2f}) scale({fs * pose['sx']:.2f},{fs * pose['sy']:.2f}) "
              f"translate({-cx_em:.3f},{-cy_em:.3f})")
        items.append({"ch": p["ch"], "glyph": g, "tf": tf, "px": px, "py": py,
                      "fs": fs, "index": vi, "font": p["font"],
                      "bbox": bb, "cx_em": cx_em, "cy_em": cy_em, "pose": pose,
                      "adv_em": p["adv"], "word_break": bool(p.get("word_break", False)),
                      "word_target_em": word_space})
        cursor += p["adv"]
        vi += 1
    if not items:
        return [], missing, fs, (0.0, 0.0, float(width), float(height))

    # V5 word-spacing calibration: make the *inked* gap across whitespace equal
    # to STYLE_CONFIG[style]["word_space"] em (0.22-0.24em). v4 relied on ink
    # bbox centring inside advance cells, which made displayed word gaps drift
    # (too wide for rounded faces, overlapping for italic/script faces).
    for _pass in range(2):
        changed = False
        for i, it in enumerate(items):
            if i == 0 or not it.get("word_break"):
                continue
            prev = items[i - 1]
            gap_px = _item_actual_bbox(it)[0] - _item_actual_bbox(prev)[2]
            delta = word_space * float(it["fs"]) - gap_px
            if abs(delta) > 0.05:
                for j in range(i, len(items)):
                    items[j]["px"] += delta
                    items[j]["tf"] = _item_tf(items[j])
                changed = True
        if not changed:
            break

    def _bounds_now() -> tuple:
        bs = [_item_actual_bbox(it) for it in items]
        return (min(b[0] for b in bs), min(b[1] for b in bs),
                max(b[2] for b in bs), max(b[3] for b in bs))

    # R13 layout grammar runs BEFORE the fit so every exotic pose is re-fitted
    # to the emblem safe area (no overflow, no clipped giant initials).
    _apply_layout_v231(items, layout, width, height, fs)

    # V4 exact-bbox auto fit: use real transformed outline bounds (incl. optical emboldening).
    b = _bounds_now()
    bw, bh = max(b[2] - b[0], 1.0), max(b[3] - b[1], 1.0)
    target_w = width * (0.72 if emblem else 0.84)
    target_h = height * (0.46 if emblem else 0.72)
    factor = max(0.45, min(1.20, min(target_w / bw, target_h / bh)))
    if abs(factor - 1.0) > 0.002:
        cx0, cy0 = (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0
        for it in items:
            it["px"] = cx0 + (it["px"] - cx0) * factor
            it["py"] = cy0 + (it["py"] - cy0) * factor
            it["fs"] = it["fs"] * factor
            it["tf"] = _item_tf(it)
        fs *= factor
    b = _bounds_now()
    anchor_y = cfg["anchor_y"] - (0.045 if emblem else 0.0)
    dx = width / 2.0 - (b[0] + b[2]) / 2.0
    dy = height * anchor_y - (b[1] + b[3]) / 2.0
    for it in items:
        it["px"] += dx
        it["py"] += dy
        it["tf"] = _item_tf(it)
    bounds = (b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy)
    return items, missing, fs, bounds


def _measure_word_gaps(items: List[dict]) -> List[dict]:
    """V5 word-spacing audit: real inked gap (em) + layout advance gap (em)."""
    gaps: List[dict] = []
    for i, it in enumerate(items):
        if i == 0 or not it.get("word_break"):
            continue
        prev = items[i - 1]
        fs = max(float(it.get("fs", 0.0)), 1.0)
        layout_em = ((it["px"] - prev["px"]) / fs
                     - (float(prev.get("adv_em", 0.0)) + float(it.get("adv_em", 0.0))) / 2.0)
        try:
            ink_em = (_item_actual_bbox(it)[0] - _item_actual_bbox(prev)[2]) / fs
        except Exception:
            ink_em = None
        gaps.append({"from": prev["ch"], "to": it["ch"],
                     "ink_em": round(ink_em, 4) if ink_em is not None else None,
                     "layout_em": round(layout_em, 4),
                     "target_em": round(float(it.get("word_target_em", 0.0)), 4)})
    return gaps


def _hex_rgb(c: str) -> tuple:
    s = str(c).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return (0, 0, 0)
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return (0, 0, 0)


def _mix_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, float(t)))
    r1, g1, b1 = _hex_rgb(c1)
    r2, g2, b2 = _hex_rgb(c2)
    return "#%02X%02X%02X" % (round(r1 + (r2 - r1) * t), round(g1 + (g2 - g1) * t), round(b1 + (b2 - b1) * t))


def _lab_to_hex(l: float, a: float, b: float) -> str:
    """CIELAB (D65) -> sRGB hex (inverse of acg_color.srgb_to_lab)."""
    fy = (l + 16.0) / 116.0
    fx = fy + a / 500.0
    fz = fy - b / 200.0

    def finv(t: float) -> float:
        return t ** 3 if t > 6.0 / 29.0 else 3.0 * (6.0 / 29.0) ** 2 * (t - 4.0 / 29.0)

    x = 0.95047 * finv(fx)
    y = 1.00000 * finv(fy)
    z = 1.08883 * finv(fz)

    def lin(u: float) -> float:
        u = max(0.0, min(1.0, u))
        return 12.92 * u if u <= 0.0031308 else 1.055 * (u ** (1.0 / 2.4)) - 0.055

    r = lin(3.2404542 * x - 1.5371385 * y - 0.4985314 * z)
    g = lin(-0.9692660 * x + 1.8760108 * y + 0.0415560 * z)
    bb = lin(0.0556434 * x - 0.2040259 * y + 1.0572252 * z)
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(bb * 255))


def _mix_lab(c1: str, c2: str, t: float) -> str:
    """Perceptual CIELAB mix (falls back to sRGB when acg_color is unavailable)."""
    t = max(0.0, min(1.0, float(t)))
    if _acg_color is not None:
        try:
            l1, a1, b1 = _acg_color.srgb_to_lab(_hex_rgb(c1))
            l2, a2, b2 = _acg_color.srgb_to_lab(_hex_rgb(c2))
            return _lab_to_hex(l1 + (l2 - l1) * t, a1 + (a2 - a1) * t, b1 + (b2 - b1) * t)
        except Exception:
            pass
    return _mix_hex(c1, c2, t)


def _darken_same_hue(c: str, amount: float = 0.20) -> str:
    """V6 deco stroke law: darken by scaling RGB (keeps hue/sat, no cross-hue frame)."""
    k = max(0.0, 1.0 - float(amount))
    r, g, b = _hex_rgb(c)
    return "#%02X%02X%02X" % (round(r * k), round(g * k), round(b * k))


def _relative_luminance(c: str) -> float:
    def _lin(v: float) -> float:
        v = v / 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = _hex_rgb(c)
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def _wcag_contrast(c1: str, c2: str) -> float:
    l1, l2 = _relative_luminance(c1), _relative_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _linear_gradient(gid: str, stops: list, x1: str = "0%", y1: str = "0%",
                     x2: str = "0%", y2: str = "100%") -> str:
    body = []
    for st in stops:
        off, col = st[0], st[1]
        op = f' stop-opacity="{st[2]}"' if len(st) > 2 and st[2] is not None else ""
        body.append(f'<stop offset="{off}" stop-color="{col}"{op}/>')
    return (f'<linearGradient id="{gid}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">'
            + "".join(body) + "</linearGradient>")


def _radial_gradient(gid: str, stops: list, cx: str = "35%", cy: str = "28%", r: str = "85%") -> str:
    body = []
    for st in stops:
        off, col = st[0], st[1]
        op = f' stop-opacity="{st[2]}"' if len(st) > 2 and st[2] is not None else ""
        body.append(f'<stop offset="{off}" stop-color="{col}"{op}/>')
    return f'<radialGradient id="{gid}" cx="{cx}" cy="{cy}" r="{r}">' + "".join(body) + "</radialGradient>"


def _pattern_stripe(pid: str, bg: str, fg: str, period: float, angle: float = 45.0, ratio: float = 0.5) -> str:
    return (f'<pattern id="{pid}" width="{period:.2f}" height="{period:.2f}" patternUnits="userSpaceOnUse" '
            f'patternTransform="rotate({angle:.1f})">'
            f'<rect width="{period:.2f}" height="{period:.2f}" fill="{bg}"/>'
            f'<rect x="0" y="0" width="{period * ratio:.2f}" height="{period:.2f}" fill="{fg}"/></pattern>')


def _pattern_checker(pid: str, c1: str, c2: str, cell: float) -> str:
    return (f'<pattern id="{pid}" width="{cell * 2:.2f}" height="{cell * 2:.2f}" patternUnits="userSpaceOnUse">'
            f'<rect width="{cell * 2:.2f}" height="{cell * 2:.2f}" fill="{c1}"/>'
            f'<rect x="0" y="0" width="{cell:.2f}" height="{cell:.2f}" fill="{c2}"/>'
            f'<rect x="{cell:.2f}" y="{cell:.2f}" width="{cell:.2f}" height="{cell:.2f}" fill="{c2}"/></pattern>')


def _item_path_d(it: dict) -> tuple:
    """Returns (path_d, is_boolean_clean) honoring the active boolean mode."""
    gl = it["glyph"]
    if _BOOLEAN_MODE == "auto" and gl.get("d_clean"):
        return gl["d_clean"], True
    return (gl.get("d_raw") or gl["d"]), False


def _clip_def(cid: str, items: List[dict], dx: float = 0.0, dy: float = 0.0) -> str:
    out = []
    for it in items:
        tf = it["tf"] if not (dx or dy) else f"translate({dx:.2f},{dy:.2f}) " + it["tf"]
        d, _ = _item_path_d(it)
        out.append(f'<path d="{d}" transform="{tf}"/>')
    return f'<clipPath id="{cid}">' + "".join(out) + "</clipPath>"


def _glyph_paths(items: List[dict], fill: Optional[str] = None, stroke: Optional[str] = None,
                 sw_em: float = 0.0, opacity: Optional[float] = None, extra: str = "") -> str:
    attrs = []
    if fill is not None:
        attrs.append(f'fill="{fill}"')
    if stroke is not None:
        attrs.append(f'stroke="{stroke}" stroke-width="{sw_em:.4f}" stroke-linejoin="round" stroke-linecap="round"')
    if opacity is not None:
        attrs.append(f'opacity="{opacity:.3f}"')
    if extra:
        attrs.append(extra)
    a = " ".join(attrs)
    out = []
    for it in items:
        ch = html.escape(it["ch"], quote=True)
        d, clean = _item_path_d(it)
        if (not clean) and _BOOLEAN_MODE != "raw" and stroke is not None and fill is not None \
                and fill != "none" and fill != stroke:
            # 零依赖回退：先铺底描边层，再用填充盖住内部交错线（fill 的 nonzero 已合拢重叠笔画）
            out.append(f'<path d="{d}" transform="{it["tf"]}" fill="none" stroke="{stroke}" '
                       f'stroke-width="{sw_em:.4f}" stroke-linejoin="round" stroke-linecap="round"'
                       + (f' opacity="{opacity:.3f}"' if opacity is not None else "") + "/>")
            out.append(f'<path d="{d}" transform="{it["tf"]}" fill="{fill}" '
                       + (f'opacity="{opacity:.3f}" ' if opacity is not None else "")
                       + f'data-char="{ch}" data-index="{it["index"]}" data-boolean="fallback-split" {extra}/>')
        else:
            out.append(f'<path d="{d}" transform="{it["tf"]}" {a} data-char="{ch}" '
                       f'data-index="{it["index"]}" data-boolean="{"pathops" if clean else "raw"}"/>')
    return "".join(out)


def _gloss_drops(items: List[dict], fs: float, opacity: float = 0.62) -> str:
    out = []
    for it in items:
        bb = it["bbox"]
        sx_px = fs * it["pose"]["sx"]
        sy_px = fs * it["pose"]["sy"]
        hx = it["px"] + (bb[0] - it["cx_em"]) * sx_px + (bb[2] - bb[0]) * sx_px * 0.30
        hy = it["py"] + (bb[1] - it["cy_em"]) * sy_px + (bb[3] - bb[1]) * sy_px * 0.24
        rx = max(3.0, (bb[2] - bb[0]) * sx_px * 0.17)
        ry = max(2.0, rx * 0.42)
        out.append(f'<ellipse cx="{hx:.1f}" cy="{hy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" '
                   f'transform="rotate(-28 {hx:.1f} {hy:.1f})" fill="#FFFFFF" opacity="{opacity:.2f}"/>')
    return "".join(out)


def _split_layer(inner: str, uid: str, w: int, h: int, y_mid: float, slant: float,
                 shift_top: float, shift_bot: float, defs: List[str]) -> str:
    idt, idb = f"{uid}_cut_top", f"{uid}_cut_bot"
    defs.append(f'<clipPath id="{idt}"><polygon points="0,0 {w},0 {w},{y_mid + slant:.1f} 0,{y_mid - slant:.1f}"/></clipPath>')
    defs.append(f'<clipPath id="{idb}"><polygon points="0,{y_mid - slant:.1f} {w},{y_mid + slant:.1f} {w},{h} 0,{h}"/></clipPath>')
    return (f'<g clip-path="url(#{idt})"><g transform="translate({shift_top:.2f},0)">{inner}</g></g>'
            f'<g clip-path="url(#{idb})"><g transform="translate({shift_bot:.2f},0)">{inner}</g></g>')


def _text_w_est(s: str, fs: float) -> float:
    w = 0.0
    for ch in s:
        w += fs * ((0.98 if ord(ch) > 0x2E80 else (0.34 if ch == " " else 0.62)) + 0.18)
    return w


_SUBTITLE_SPECS = {
    "sticker_script": [("english-pacifico", None), ("zcool-kuaile", None)],
    "bubble_candy": [("english-baloo-2", {"wght": 800}), ("zcool-kuaile", None)],
    "block_checker": [("english-luckiest-guy", None), ("zcool-qingke-huangyou", None)],
    "chrome_sport": [("english-roboto-flex", {"wght": 900, "slnt": -10, "wdth": 100}),
                     ("source-han-sans", {"wght": 900})],
    "retro_extrude": [("english-ranchers", None), ("source-han-serif", {"wght": 900})],
}


def _subtitle_run(text: str, style: str, tracking: float = 0.06) -> tuple:
    """V6: vectorise subtitle into display-font glyph paths (em coords, baseline 0)."""
    handles = []
    for slug, inst in _SUBTITLE_SPECS.get(style, [("source-han-sans", {"wght": 800})]):
        try:
            handles.append(_get_font(slug, inst))
        except Exception:
            continue
    fallback = None
    entries, x = [], 0.0
    for ch in text:
        if ch.isspace():
            x += 0.30
            continue
        picked = None
        for hnd in handles:
            if ord(ch) in hnd["cmap"]:
                g = _extract_glyph(hnd, ch)
                if g and g.get("d"):
                    picked = g
                    break
        if picked is None:
            if fallback is None:
                try:
                    fallback = _get_font("source-han-sans", {"wght": 800})
                except Exception:
                    fallback = False
            if fallback and ord(ch) in fallback["cmap"]:
                picked = _extract_glyph(fallback, ch)
        if picked is None or not picked.get("d"):
            continue
        d = picked["d"]
        if not d.rstrip().lower().endswith("z"):
            d = d + " Z"
        adv = float(picked.get("adv", 0.6))
        entries.append({"ch": ch, "d": d, "x": x, "adv": adv,
                        "bbox": picked.get("bbox", (0.0, -0.7, adv, 0.0))})
        x += adv + tracking
    total = max(0.0, x - tracking) if entries else 0.0
    return entries, total


def _sub_paths(entries, attrs: str, char_tf=None) -> str:
    out = []
    for i, e in enumerate(entries):
        tf = char_tf(i, e) if char_tf else f"translate({e['x']:.4f},0)"
        out.append(f'<path d="{e["d"]}" transform="{tf}" {attrs}/>')
    return "".join(out)


def _sub_notch_pts(cx: float, cy: float, bw: float, bh: float, notch: float) -> str:
    return (f"{cx - bw / 2:.1f},{cy - bh / 2:.1f} {cx + bw / 2:.1f},{cy - bh / 2:.1f} "
            f"{cx + bw / 2 - notch:.1f},{cy:.1f} {cx + bw / 2:.1f},{cy + bh / 2:.1f} "
            f"{cx - bw / 2:.1f},{cy + bh / 2:.1f} {cx - bw / 2 + notch:.1f},{cy:.1f}")


def _sub_star_svg(x: float, y: float, r: float, fill_url: str, glow: str, stroke: str,
                  uid: str) -> str:
    """V6 sparkle: self-hue only (thin same-hue stroke <=0.8px, low opacity) + soft glow."""
    return (
        f'<g data-deco-group="subtitle-sparkle">'
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * 1.25:.1f}" fill="{glow}" opacity="0.42" '
        f'filter="url(#{uid}_sub_soft)"/>'
        f'<path d="{_sparkle_path(x, y, r)}" fill="{fill_url}" stroke="{stroke}" '
        f'stroke-width="{min(0.8, max(0.45, r * 0.045)):.2f}" opacity="0.50" data-deco="star"/>'
        f'<circle cx="{x - r * 0.22:.1f}" cy="{y - r * 0.24:.1f}" r="{max(1.0, r * 0.14):.1f}" '
        f'fill="#FFFFFF" data-crystal="true"/></g>')


def _subtitle_svg(subtitle: str, p: Dict[str, str], w: int, h: int, style: str, uid: str,
                  y_frac: float = 0.875, bounds: Optional[tuple] = None) -> str:
    """V7 style-integrated subtitle: vector display glyphs, zero UI pill boxes.

    V7 upgrades: (1) vertical gap to the main title is tightened (bounds[3] +
    0.42 fs) so the subtitle hugs the main lettering; (2) sticker_script /
    bubble_candy / chrome_sport lay glyphs along a quadratic Bezier arc that
    follows the main word's lower contour, each glyph translated to the curve
    point and rotated to the local tangent (light curve / gentle tilt).
    """
    if not subtitle or style == "pixel_bitmap":
        return ""
    p = _ensure_art_tokens(p)
    style = style if style in _SUBTITLE_SPECS else "bubble_candy"
    tracking = {"sticker_script": 0.055, "bubble_candy": 0.06, "block_checker": 0.05,
                "chrome_sport": 0.075, "retro_extrude": 0.055}.get(style, 0.06)
    entries, total_em = _subtitle_run(subtitle, style, tracking)
    if not entries or total_em <= 0:
        return ""
    fs = min(max(h * 0.070, 16.0), 38.0)
    max_w = w * 0.74
    if total_em * fs > max_w:
        fs = max(11.0, max_w / total_em)
    run_w = total_em * fs
    cx = w / 2.0
    if bounds:
        # V7 tight breathing gap under the main title: glyph styles hug with
        # 0.80 fs (halo-inclusive), banded styles keep 0.94 fs clear of the band
        _tight = 0.94 if style in ("block_checker", "retro_extrude") else 0.80
        center_y = min(max(bounds[3] + fs * _tight, h * 0.72), h * 0.855)
    else:
        center_y = h * min(max(y_frac, 0.72), 0.87)
    baseline = center_y + fs * 0.34
    sub_soft = (f'<filter id="{uid}_sub_soft" x="-40%" y="-90%" width="180%" height="280%">'
                f'<feGaussianBlur stdDeviation="3.2"/></filter>')
    ctx = {"p": p, "w": w, "h": h, "uid": uid, "style": style, "fs": fs,
           "entries": entries, "total_em": total_em, "cx": cx, "center_y": center_y,
           "baseline": baseline, "run_w": run_w, "sub_soft": sub_soft,
           "curve": None, "char_tf": None}
    # V7 curved attachment: quadratic Bezier arc hugging the main title contour
    _curve_specs = {
        "sticker_script": dict(bow=0.150, left=-0.105, right=-0.060, wobble=0.0, skew=0.0),
        "bubble_candy": dict(bow=0.100, left=-0.050, right=-0.025, wobble=2.2, skew=0.0),
        "chrome_sport": dict(bow=0.095, left=0.100, right=-0.170, wobble=0.0, skew=-12.0),
    }
    if style in _curve_specs:
        _cs = _curve_specs[style]
        ax0, ax1 = cx - run_w / 2.0, cx + run_w / 2.0
        ay0 = center_y + _cs["left"] * fs
        ay1 = center_y + _cs["right"] * fs
        cy_ctrl = 2.0 * (center_y + _cs["bow"] * fs) - 0.5 * (ay0 + ay1)
        cx_ctrl = cx + (0.05 * run_w if style == "chrome_sport" else 0.0)

        def _bez(u: float):
            u = max(0.0, min(1.0, u))
            bx = (1 - u) ** 2 * ax0 + 2 * (1 - u) * u * cx_ctrl + u * u * ax1
            by = (1 - u) ** 2 * ay0 + 2 * (1 - u) * u * cy_ctrl + u * u * ay1
            bdx = 2 * (1 - u) * (cx_ctrl - ax0) + 2 * u * (ax1 - cx_ctrl)
            bdy = 2 * (1 - u) * (cy_ctrl - ay0) + 2 * u * (ay1 - cy_ctrl)
            return bx, by, math.degrees(math.atan2(bdy, bdx))

        def _char_tf(i: int, e: dict) -> str:
            u = (e["x"] + e["adv"] * 0.5) / max(total_em, 1e-6)
            gx, gy, ang = _bez(u)
            if _cs["wobble"]:
                ang += _cs["wobble"] * math.cos(i * 0.92 + 0.5)
            skew = f" skewX({_cs['skew']:.0f})" if _cs["skew"] else ""
            return (f"translate({gx:.2f},{gy:.2f}) rotate({ang:.2f}) scale({fs:.3f}){skew} "
                    f"translate({-e['adv'] * 0.5:.4f},0.25)")

        e0 = _bez(0.0)
        e1 = _bez(1.0)
        ctx["char_tf"] = _char_tf
        ctx["curve"] = {"mode": "quadratic-bezier", "bow_fs": _cs["bow"], "skew": _cs["skew"],
                        "end_left": (e0[0], e0[1], e0[2]), "end_right": (e1[0], e1[1], e1[2])}
    if style == "sticker_script":
        inner = _sub_script_body(ctx)
    elif style == "bubble_candy":
        inner = _sub_bubble_body(ctx)
    elif style == "block_checker":
        inner = _sub_block_body(ctx)
    elif style == "retro_extrude":
        inner = _sub_retro_body(ctx)
    else:
        inner = _sub_chrome_body(ctx)
    label = html.escape(subtitle, quote=True)
    curve = ctx.get("curve")
    if curve:
        curve_attr = (f' data-subtitle-version="v7" data-subtitle-curve="quadratic-bezier" '
                      f'data-curve-bow="{curve["bow_fs"]:.3f}" data-subtitle-layout="arc"')
    else:
        curve_attr = ' data-subtitle-version="v7" data-subtitle-curve="none" data-subtitle-layout="band"'
    return (f'<g data-layer="subtitle" data-subtitle="{label}" '
            f'data-subtitle-style="{style}-v6" data-subtitle-vector="glyph-paths"{curve_attr}>'
            f'{inner}</g>')


def _sub_script_body(ctx) -> str:
    p, uid, fs = ctx["p"], ctx["uid"], ctx["fs"]
    entries, total_em, cx, run_w = ctx["entries"], ctx["total_em"], ctx["cx"], ctx["run_w"]
    center_y = ctx["center_y"]
    ctf = ctx["char_tf"]
    curve = ctx.get("curve") or {}
    defs = [
        ctx["sub_soft"],
        _linear_gradient(f"{uid}_sub_fill", [(0, "#FFFFFF"), (0.26, p["highlight"]), (0.60, p["primary"]),
                                              (0.86, p["face_accent"]), (1, p["accent"])]),
        _radial_gradient(f"{uid}_sub_star0", [(0, "#FFFFFF"), (0.45, p["highlight"]), (1, p["primary"])],
                         cx="38%", cy="32%", r="76%"),
        _radial_gradient(f"{uid}_sub_star1", [(0, "#FFFFFF"), (0.45, p["accent"]), (1, p["primary"])],
                         cx="38%", cy="32%", r="76%"),
    ]
    halo, line = 0.30, 0.105
    shadow = (f'<g filter="url(#{uid}_sub_soft)" opacity="0.28" '
              f'transform="translate({fs * 0.065:.2f},{fs * 0.095:.2f})">'
              + _sub_paths(entries, f'fill="{p["shadow"]}" stroke="{p["shadow"]}" '
                                    f'stroke-width="{2 * (halo + line + 0.04):.3f}" stroke-linejoin="round"', ctf)
              + '</g>')
    body = (
        _sub_paths(entries, f'fill="#FFFFFF" stroke="#FFFFFF" '
                            f'stroke-width="{2 * (halo + line):.3f}" stroke-linejoin="round"', ctf)
        + _sub_paths(entries, f'fill="{p["accent"]}" stroke="{p["accent"]}" '
                              f'stroke-width="{2 * line:.3f}" stroke-linejoin="round"', ctf)
        + _sub_paths(entries, f'fill="url(#{uid}_sub_fill)"', ctf)
        + _sub_paths(entries, 'fill="none" stroke="#FFFFFF" stroke-width="0.030" '
                              'stroke-linejoin="round" opacity="0.55"', ctf)
    )
    ends = []
    el = curve.get("end_left") or (cx - run_w * 0.5, center_y + fs * 0.06, 0.0)
    er = curve.get("end_right") or (cx + run_w * 0.5, center_y + fs * 0.06, 0.0)
    for sgn, ep in ((-1, el), (1, er)):
        x_out = cx + sgn * (run_w * 0.5 + fs * 0.66)
        x_in = cx + sgn * (run_w * 0.5 + fs * 0.12)
        y_mid = ep[1] + fs * 0.03
        d = _spindle_line_d(x_out, y_mid - fs * 0.015, x_in, y_mid + fs * 0.015,
                            max(1.4, fs * 0.036))
        ends.append(f'<path d="{d}" fill="{p["accent"]}" opacity="0.72"/>')
        r = fs * (0.17 if sgn < 0 else 0.14)
        base_c = p["primary"] if sgn < 0 else p["accent"]
        ends.append(_sub_star_svg(x_out, y_mid - r * 0.42, r,
                                  f"url(#{uid}_sub_star{0 if sgn < 0 else 1})",
                                  base_c, _darken_same_hue(base_c, 0.20), uid))
    return "".join(defs) + shadow + body + "".join(ends)


def _sub_bubble_body(ctx) -> str:
    p, uid, fs = ctx["p"], ctx["uid"], ctx["fs"]
    entries, total_em, cx, run_w = ctx["entries"], ctx["total_em"], ctx["cx"], ctx["run_w"]
    center_y = ctx["center_y"]
    ctf = ctx["char_tf"]
    curve = ctx.get("curve") or {}
    defs = [
        ctx["sub_soft"],
        _linear_gradient(f"{uid}_sub_fill", [(0, "#FFFFFF"), (0.28, p["cream"]), (0.62, p["primary"]),
                                              (1, p["secondary"])]),
        _radial_gradient(f"{uid}_sub_star0", [(0, "#FFFFFF"), (0.45, p["highlight"]), (1, p["primary"])],
                         cx="38%", cy="32%", r="76%"),
        _radial_gradient(f"{uid}_sub_star1", [(0, "#FFFFFF"), (0.45, p["secondary"]), (1, p["accent"])],
                         cx="38%", cy="32%", r="76%"),
        _radial_gradient(f"{uid}_sub_pearl", [(0, "#FFFFFF"), (0.40, p["highlight"]),
                                              (0.80, p["secondary"]), (1, p["accent"])],
                         cx="34%", cy="28%", r="80%"),
    ]
    halo, line = 0.32, 0.11
    shadow = (f'<g filter="url(#{uid}_sub_soft)" opacity="0.30" '
              f'transform="translate({fs * 0.070:.2f},{fs * 0.105:.2f})">'
              + _sub_paths(entries, f'fill="{p["deep"]}" stroke="{p["deep"]}" '
                                    f'stroke-width="{2 * (halo + line + 0.04):.3f}" stroke-linejoin="round"', ctf)
              + '</g>')
    body = (
        _sub_paths(entries, f'fill="#FFFFFF" stroke="#FFFFFF" '
                            f'stroke-width="{2 * (halo + line):.3f}" stroke-linejoin="round"', ctf)
        + _sub_paths(entries, f'fill="{p["primary"]}" stroke="{p["primary"]}" '
                              f'stroke-width="{2 * line:.3f}" stroke-linejoin="round"', ctf)
        + _sub_paths(entries, f'fill="url(#{uid}_sub_fill)"', ctf)
        + _sub_paths(entries, 'fill="none" stroke="#FFFFFF" stroke-width="0.038" '
                              'stroke-linejoin="round" opacity="0.62"', ctf)
    )
    ends = []
    el = curve.get("end_left") or (cx - run_w * 0.5, center_y + fs * 0.05, 0.0)
    er = curve.get("end_right") or (cx + run_w * 0.5, center_y + fs * 0.05, 0.0)
    for sgn, ep in ((-1, el), (1, er)):
        x_out = cx + sgn * (run_w * 0.5 + fs * 0.72)
        x_in = cx + sgn * (run_w * 0.5 + fs * 0.12)
        y_mid = ep[1] + fs * 0.02
        d = _spindle_line_d(x_out, y_mid - fs * 0.015, x_in, y_mid + fs * 0.015,
                            max(1.4, fs * 0.040))
        ends.append(f'<path d="{d}" fill="{p["primary"]}" opacity="0.66"/>')
        pr = fs * (0.13 if sgn < 0 else 0.10)
        px = x_out + sgn * pr * 0.15
        ends.append(
            f'<circle cx="{px:.1f}" cy="{y_mid - fs * 0.20:.1f}" r="{pr * 1.5:.1f}" '
            f'fill="{p["primary"]}" opacity="0.34" filter="url(#{uid}_sub_soft)"/>'
            f'<circle cx="{px:.1f}" cy="{y_mid - fs * 0.20:.1f}" r="{pr:.1f}" '
            f'fill="url(#{uid}_sub_pearl)" stroke="{_darken_same_hue(p["secondary"], 0.20)}" '
            f'stroke-width="0.6" stroke-opacity="0.45" data-deco="pearl"/>'
            f'<circle cx="{px - pr * 0.30:.1f}" cy="{y_mid - fs * 0.20 - pr * 0.30:.1f}" '
            f'r="{max(1.0, pr * 0.32):.1f}" fill="#FFFFFF" data-crystal="true"/>')
        star_col = p["accent"] if sgn < 0 else p["primary"]
        ends.append(_sub_star_svg(x_out + sgn * fs * 0.06, y_mid + fs * 0.20, fs * 0.11,
                                  f"url(#{uid}_sub_star{1 if sgn < 0 else 0})",
                                  star_col, _darken_same_hue(star_col, 0.22), uid))
    return "".join(defs) + shadow + body + "".join(ends)


def _decor_sparkles(rng: random.Random, p: Dict[str, str], w: int, h: int,
                    bounds: tuple, n: int = 5, uid: str = "deco") -> str:
    """V5 iron law 4: multi-stop radial gradient + coloured soft glow + white crystal dot."""
    x0, y0, x1, y1 = bounds
    pairs = [
        (p.get("highlight", "#FFFFFF"), p.get("accent", "#FF6B9D"), p.get("accent", "#FF6B9D")),
        (p.get("cream", "#FFF1D6"), p.get("primary", "#4E86F5"), p.get("primary", "#4E86F5")),
        ("#FFFFFF", p.get("secondary", "#FFC2D1"), p.get("primary", "#4E86F5")),
        (p.get("highlight", "#FFFFFF"), p.get("leaf", "#4E9F5B"), p.get("leaf", "#4E9F5B")),
    ]
    defs = [f'<filter id="{uid}_spglow" x="-80%" y="-80%" width="260%" height="260%">'
            f'<feGaussianBlur stdDeviation="2.6"/></filter>']
    for i, (c0, c1, c2) in enumerate(pairs):
        defs.append(_radial_gradient(f"{uid}_sp{i}", [(0, c0), (0.46, c1), (1, c2)],
                                     cx="40%", cy="36%", r="72%"))
    out = [f'<defs>{"".join(defs)}</defs>']
    for i in range(n):
        side = i % 4
        if side == 0:
            sx, sy = x0 + rng.uniform(-0.10, 0.06) * (x1 - x0), y0 + rng.uniform(0.02, 0.35) * (y1 - y0)
        elif side == 1:
            sx, sy = x1 + rng.uniform(-0.04, 0.12) * (x1 - x0), y0 + rng.uniform(0.10, 0.50) * (y1 - y0)
        elif side == 2:
            sx, sy = x0 + rng.uniform(0.10, 0.32) * (x1 - x0), y0 - rng.uniform(0.05, 0.20) * (y1 - y0)
        else:
            sx, sy = x0 + rng.uniform(0.62, 0.92) * (x1 - x0), y0 - rng.uniform(0.02, 0.16) * (y1 - y0)
        sx = min(max(sx, w * 0.04), w * 0.96)
        sy = min(max(sy, h * 0.06), h * 0.74)
        r = rng.uniform(0.028, 0.065) * (y1 - y0)
        _c0, c1, c2 = pairs[i % len(pairs)]
        op = 0.95 if i % 2 == 0 else 0.78
        out.append(
            f'<g opacity="{op:.2f}" data-deco-group="sparkle">'
            f'<path d="{_sparkle_path(sx, sy, r * 1.12)}" fill="{c2}" opacity="0.55" '
            f'filter="url(#{uid}_spglow)"/>'
            f'<path d="{_sparkle_path(sx, sy, r)}" fill="url(#{uid}_sp{i % len(pairs)})" '
            f'stroke="{_darken_same_hue(c2, 0.22)}" stroke-width="{min(0.8, max(0.45, r * 0.03)):.2f}" '
            f'stroke-opacity="0.45" data-deco="star"/>'
            f'<circle cx="{sx - r * 0.20:.1f}" cy="{sy - r * 0.22:.1f}" r="{max(1.1, r * 0.17):.2f}" '
            f'fill="#FFFFFF" data-crystal="true"/></g>')
    return "".join(out)


def _sub_star_defs(uid: str, p: Dict[str, str]) -> list:
    return [
        _radial_gradient(f"{uid}_sub_star0", [(0, "#FFFFFF"), (0.45, p["highlight"]), (1, p["primary"])],
                         cx="38%", cy="32%", r="76%"),
        _radial_gradient(f"{uid}_sub_star1", [(0, "#FFFFFF"), (0.45, p["accent"]), (1, p["primary"])],
                         cx="38%", cy="32%", r="76%"),
    ]


def _sub_block_body(ctx) -> str:
    p, uid, fs = ctx["p"], ctx["uid"], ctx["fs"]
    entries, cx, center_y, run_w = ctx["entries"], ctx["cx"], ctx["center_y"], ctx["run_w"]
    bw = min(ctx["w"] * 0.90, run_w + fs * 1.9)
    bh = fs * 1.62
    cy = center_y + fs * 0.02
    notch = bh * 0.38
    defs = [
        ctx["sub_soft"],
        _linear_gradient(f"{uid}_sub_band", [(0, p["accent"]), (0.46, p["primary"]), (1, p["accent"])],
                         x1="0%", y1="0%", x2="100%", y2="100%"),
        _pattern_checker(f"{uid}_sub_check", p["cream"], p["primary"], max(5.0, fs * 0.26)),
        f'<clipPath id="{uid}_sub_bandclip"><polygon points="{_sub_notch_pts(cx, cy, bw, bh, notch)}"/></clipPath>',
    ] + _sub_star_defs(uid, p)
    parts = []
    for k, col in ((2, p["shadow"]), (1, p["deep"])):
        parts.append(f'<polygon points="{_sub_notch_pts(cx + fs * 0.055 * k, cy + fs * 0.075 * k, bw, bh, notch)}" '
                     f'fill="{col}"/>')
    parts.append(f'<polygon points="{_sub_notch_pts(cx, cy, bw, bh, notch)}" fill="url(#{uid}_sub_band)" '
                 f'stroke="{p["ink"]}" stroke-width="{max(2.0, fs * 0.085):.2f}" stroke-linejoin="round"/>')
    cap_w = fs * 0.78
    parts.append(f'<g clip-path="url(#{uid}_sub_bandclip)" opacity="0.92">'
                 f'<rect x="{cx - bw / 2:.1f}" y="{cy - bh / 2:.1f}" width="{cap_w:.1f}" height="{bh:.1f}" '
                 f'fill="url(#{uid}_sub_check)"/>'
                 f'<rect x="{cx + bw / 2 - cap_w:.1f}" y="{cy - bh / 2:.1f}" width="{cap_w:.1f}" '
                 f'height="{bh:.1f}" fill="url(#{uid}_sub_check)"/></g>')
    parts.append(f'<polygon points="{_sub_notch_pts(cx, cy, bw - fs * 0.30, bh - fs * 0.24, notch * 0.72)}" '
                 f'fill="none" stroke="{p["cream"]}" stroke-width="1.6" opacity="0.55"/>')
    baseline = cy + fs * 0.31
    inner_tf = f"translate({cx - run_w / 2:.2f},{baseline:.2f}) scale({fs:.3f})"
    parts.append(f'<g transform="{inner_tf}">'
                 f'<g transform="translate(0.055,0.075)">'
                 + _sub_paths(entries, f'fill="{p["ink"]}" stroke="{p["ink"]}" '
                                       f'stroke-width="0.085" stroke-linejoin="round"')
                 + '</g>'
                 + _sub_paths(entries, f'fill="{p["cream"]}" stroke="{p["ink"]}" '
                                       f'stroke-width="0.040" stroke-linejoin="round"')
                 + '</g>')
    for sgn, gid_i in ((-1, 0), (1, 1)):
        sx = cx + sgn * (bw * 0.5 + fs * 0.16)
        col = p["highlight"] if sgn < 0 else p["accent"]
        parts.append(_sub_star_svg(sx, cy - bh * 0.34, fs * 0.14,
                                   f"url(#{uid}_sub_star{gid_i})", col,
                                   _darken_same_hue(col, 0.22), uid))
    return "".join(defs) + "".join(parts)


def _sub_retro_body(ctx) -> str:
    p, uid, fs = ctx["p"], ctx["uid"], ctx["fs"]
    entries, cx, center_y, run_w = ctx["entries"], ctx["cx"], ctx["center_y"], ctx["run_w"]
    bw = min(ctx["w"] * 0.90, run_w + fs * 1.90)
    bh = fs * 1.58
    cy = center_y + fs * 0.02
    notch = bh * 0.36
    defs = [
        ctx["sub_soft"],
        _linear_gradient(f"{uid}_sub_band", [(0, p["highlight"]), (0.45, p["cream"]), (1, p["secondary"])]),
        _linear_gradient(f"{uid}_sub_inkfill", [(0, p["primary"]), (0.55, p["face_vivid"]), (1, p["accent"])]),
        f'<clipPath id="{uid}_sub_bandclip"><polygon points="{_sub_notch_pts(cx, cy, bw, bh, notch)}"/></clipPath>',
    ] + _sub_star_defs(uid, p)
    parts = []
    for t, col in ((1.0, p["deep"]), (0.72, p["accent"]), (0.44, p["primary"]), (0.20, p["secondary"])):
        parts.append(f'<polygon points="{_sub_notch_pts(cx + fs * 0.10 * t, cy + fs * 0.19 * t, bw, bh, notch)}" '
                     f'fill="{col}"/>')
    parts.append(f'<polygon points="{_sub_notch_pts(cx, cy, bw, bh, notch)}" fill="url(#{uid}_sub_band)" '
                 f'stroke="{p["ink"]}" stroke-width="{max(2.2, fs * 0.085):.2f}" stroke-linejoin="round"/>')
    cap_w = fs * 0.46
    parts.append(f'<g clip-path="url(#{uid}_sub_bandclip)">'
                 f'<rect x="{cx - bw / 2:.1f}" y="{cy - bh / 2:.1f}" width="{cap_w:.1f}" height="{bh:.1f}" '
                 f'fill="{p["primary"]}"/>'
                 f'<rect x="{cx + bw / 2 - cap_w:.1f}" y="{cy - bh / 2:.1f}" width="{cap_w:.1f}" '
                 f'height="{bh:.1f}" fill="{p["accent"]}"/>'
                 f'<rect x="{cx - bw / 2 + cap_w:.1f}" y="{cy - bh / 2:.1f}" width="{max(1.5, fs * 0.045):.1f}" '
                 f'height="{bh:.1f}" fill="{p["ink"]}" opacity="0.55"/>'
                 f'<rect x="{cx + bw / 2 - cap_w - max(1.5, fs * 0.045):.1f}" y="{cy - bh / 2:.1f}" '
                 f'width="{max(1.5, fs * 0.045):.1f}" height="{bh:.1f}" fill="{p["ink"]}" opacity="0.55"/></g>')
    baseline = cy + fs * 0.31
    inner_tf = f"translate({cx - run_w / 2:.2f},{baseline:.2f}) scale({fs:.3f})"
    parts.append(f'<g transform="{inner_tf}">'
                 f'<g transform="translate(0.050,0.070)">'
                 + _sub_paths(entries, f'fill="{p["ink"]}" stroke="{p["ink"]}" '
                                       f'stroke-width="0.080" stroke-linejoin="round"')
                 + '</g>'
                 + _sub_paths(entries, f'fill="url(#{uid}_sub_inkfill)" stroke="{p["ink"]}" '
                                       f'stroke-width="0.042" stroke-linejoin="round"')
                 + _sub_paths(entries, f'fill="none" stroke="{p["cream"]}" stroke-width="0.020" '
                                       f'stroke-linejoin="round" opacity="0.55"')
                 + '</g>')
    for sgn, gid_i in ((-1, 0), (1, 1)):
        sx = cx + sgn * (bw * 0.5 + fs * 0.16)
        col = p["primary"] if sgn < 0 else p["accent"]
        parts.append(_sub_star_svg(sx, cy - bh * 0.36, fs * 0.14,
                                   f"url(#{uid}_sub_star{gid_i})", col,
                                   _darken_same_hue(col, 0.22), uid))
    return "".join(defs) + "".join(parts)


def _sub_chrome_body(ctx) -> str:
    p, uid, fs = ctx["p"], ctx["uid"], ctx["fs"]
    entries, cx, center_y, run_w = ctx["entries"], ctx["cx"], ctx["center_y"], ctx["run_w"]
    ctf = ctx["char_tf"]
    curve = ctx.get("curve") or {}
    defs = [
        ctx["sub_soft"],
        f'<filter id="{uid}_sub_glow" x="-30%" y="-80%" width="160%" height="260%">'
        f'<feGaussianBlur stdDeviation="3.8"/></filter>',
        _linear_gradient(f"{uid}_sub_fill", [
            (0, "#FFFFFF"), (0.14, p["glow"]), (0.30, p["secondary"]), (0.44, p["ink"]),
            (0.50, p["deep"]), (0.555, "#FFFFFF"), (0.66, p["accent"]), (0.82, p["primary"]),
            (1, p["deep"])]),
    ] + _sub_star_defs(uid, p)
    glow = (f'<g filter="url(#{uid}_sub_glow)" opacity="0.55">'
            + _sub_paths(entries, f'fill="{p["secondary"]}" stroke="{p["secondary"]}" '
                                  f'stroke-width="0.18" stroke-linejoin="round"', ctf)
            + '</g>')
    body = (
        _sub_paths(entries, f'fill="{p["ink"]}" stroke="{p["ink"]}" '
                            f'stroke-width="0.105" stroke-linejoin="round"', ctf)
        + _sub_paths(entries, f'fill="url(#{uid}_sub_fill)" stroke="{p["glow"]}" '
                              f'stroke-width="0.012" stroke-linejoin="round"', ctf)
        + _sub_paths(entries, 'fill="none" stroke="#FFFFFF" stroke-width="0.028" '
                              'stroke-linejoin="round" opacity="0.62"', ctf)
    )
    ends = []
    el = curve.get("end_left") or (cx - run_w * 0.5, center_y - fs * 0.02, 0.0)
    er = curve.get("end_right") or (cx + run_w * 0.5, center_y - fs * 0.02, 0.0)
    for sgn, col, gid_i, ep in ((-1, p["primary"], 0, el), (1, p["accent"], 1, er)):
        x_out = cx + sgn * (run_w * 0.5 + fs * 0.72)
        x_in = cx + sgn * (run_w * 0.5 + fs * 0.12)
        y_mid = ep[1] - fs * 0.01
        d = _spindle_line_d(x_out, y_mid - fs * 0.06, x_in, y_mid + fs * 0.06,
                            max(1.6, fs * 0.040))
        ends.append(f'<path d="{d}" fill="{col}" opacity="0.78"/>')
        ends.append(_sub_star_svg(x_out - sgn * fs * 0.10, y_mid - fs * 0.18, fs * 0.15,
                                  f"url(#{uid}_sub_star{gid_i})", col,
                                  _darken_same_hue(col, 0.22), uid))
    return "".join(defs) + glow + body + "".join(ends)


def _pixel_subtitle_svg(subtitle: str, p: Dict[str, str], w: int, h: int, uid: str,
                        handles: list, y_frac: float = 0.815) -> str:
    """V8 high-contrast pixel subtitle: solid deep pixel bar + 2px bright border +
    pure-white pixel glyphs (WCAG >= 8:1), clearly isolated from the main title."""
    if not subtitle:
        return ""
    p = _ensure_art_tokens(p)
    cjk = any(ord(ch) > 0x2E80 for ch in subtitle)
    grid_h = 12 if cjk else 10
    gap = 1
    grid_handles = list(handles)
    try:
        fb = _get_font("source-han-sans", {"wght": 800})
        if fb not in grid_handles:
            grid_handles.append(fb)
    except Exception:
        pass
    grids = []
    for ch in subtitle:
        if ch.isspace():
            grids.append({"space": True, "cols": 2})
            continue
        picked = None
        for hnd in grid_handles:
            if ord(ch) not in hnd["cmap"]:
                continue
            try:
                cells, cols, rows = _pixel_grid(ch, hnd["path"], grid_h)
            except Exception:
                continue
            if cells:
                picked = {"space": False, "cells": cells, "cols": cols, "rows": rows}
                break
        if picked:
            grids.append(picked)
    if not grids:
        return ""
    total_cols = max(1, sum((g["cols"] if g.get("space") else g["cols"] + gap) for g in grids) - gap)
    # keep room for the dark bar + border inside the canvas
    cell = max(1.45, min(w * 0.66 / max(total_cols, 1), h * 0.105 / grid_h))
    ox = (w - total_cols * cell) / 2.0
    oy = h * y_frac - grid_h * cell / 2.0
    ov = 0.30
    filled = set()
    cursor = 0
    for g in grids:
        if g.get("space"):
            cursor += g["cols"]
            continue
        for c, r in g["cells"]:
            filled.add((cursor + c, r))
        cursor += g["cols"] + gap
    pid = []
    for c0, c1, r in _merge_pixel_runs(sorted(filled)):
        x0 = ox + c0 * cell - ov / 2.0
        y0 = oy + r * cell - ov / 2.0
        x1 = ox + (c1 + 1) * cell + ov / 2.0
        y1 = oy + (r + 1) * cell + ov / 2.0
        pid.append(f"M{x0:.2f},{y0:.2f} H{x1:.2f} V{y1:.2f} H{x0:.2f} Z")
    sil_d = "".join(pid)
    pad_x = max(10.0, cell * 2.4)
    pad_y = max(5.5, cell * 1.35)
    bx = ox - pad_x
    by = oy - pad_y
    bw = total_cols * cell + 2.0 * pad_x
    bh = grid_h * cell + 2.0 * pad_y
    text_col = "#FFFFFF"
    bar_fill = _mix_hex(p.get("deep", "#1B1235"), p.get("ink", "#241640"), 0.30)
    if _wcag_contrast(text_col, bar_fill) < 8.0:
        bar_fill = "#130C24"
    bar_edge = p.get("highlight", "#FFFFFF")
    if _wcag_contrast(bar_edge, bar_fill) < 3.0:
        bar_edge = p.get("secondary", "#FFFFFF")
    contrast = _wcag_contrast(text_col, bar_fill)
    # pixel-notched corners: crisp stepped silhouette, no rounded pill box
    notch = max(2.0, min(4.0, cell * 0.65))
    corners = ""
    for cx_, cy_ in ((bx, by), (bx + bw - notch, by), (bx, by + bh - notch), (bx + bw - notch, by + bh - notch)):
        corners += (f'<rect x="{cx_:.2f}" y="{cy_:.2f}" width="{notch:.2f}" height="{notch:.2f}" '
                    f'fill="{bar_fill}"/>')
    ends = []
    for sgn in (-1, 1):
        ex = (bx - cell * 1.6) if sgn < 0 else (bx + bw + cell * 0.55)
        ey = oy + grid_h * cell * (0.42 if sgn < 0 else 0.58)
        for dc, dr, col in ((0, -1, p["secondary"]), (1, 0, p["accent"]),
                            (0, 0, p["highlight"]), (-1, 0, p["accent"]), (0, 1, p["secondary"])):
            ends.append(f'<rect x="{ex + dc * cell * 0.85 - cell * 0.40:.2f}" '
                        f'y="{ey + dr * cell * 0.85 - cell * 0.40:.2f}" '
                        f'width="{cell * 0.80:.2f}" height="{cell * 0.80:.2f}" fill="{col}"/>')
    label = html.escape(subtitle, quote=True)
    return (
        f'<g data-layer="subtitle" data-subtitle="{label}" data-subtitle-style="pixel_bitmap-v6" '
        f'data-subtitle-vector="pixel-grid" data-subtitle-version="v8" '
        f'data-subtitle-bar="solid" data-subtitle-contrast="{contrast:.2f}" '
        f'data-subtitle-bar-color="{bar_fill}" data-subtitle-text-color="{text_col}">'
        f'<rect data-subtitle-bar="solid" x="{bx:.2f}" y="{by:.2f}" width="{bw:.2f}" height="{bh:.2f}" '
        f'fill="{bar_fill}" stroke="{bar_edge}" stroke-width="2"/>'
        f'<rect x="{bx + 4:.2f}" y="{by + 4:.2f}" width="{max(1.0, bw - 8):.2f}" height="1.6" '
        f'fill="{bar_edge}" opacity="0.35"/>'
        f'<path d="{sil_d}" fill="{text_col}" data-subtitle-glyphs="pure-white-pixel"/>'
        f'{corners}{"".join(ends)}</g>')


def _open_svg(w: int, h: int, uid: str, style: str, mode: str, text: str,
              missing: List[str], fonts: str, extra: str = "") -> str:
    miss = html.escape(",".join(missing or []), quote=True)
    return (f'<svg xmlns="{SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'data-kind="title" data-style="{style}" data-mode="{mode}" '
            f'data-text="{html.escape(text, quote=True)}" data-uid="{uid}" data-editable="paths" '
            f'data-fonts="{html.escape(fonts, quote=True)}" data-missing="{miss}"{extra}>'
            f'<title>{html.escape(text)}</title>')


def _wrap_svg(w: int, h: int, uid: str, style: str, mode: str, text: str, missing: List[str],
              defs: List[str], layers: List[str], items: List[dict], extra: str = "") -> str:
    fonts = ",".join(sorted({it.get("font", "") for it in items if it.get("font")}))
    defs_svg = f'<defs>{"".join(defs)}</defs>' if defs else ""
    return _open_svg(w, h, uid, style, mode, text, missing, fonts, extra) + defs_svg + "".join(layers) + "</svg>"


def _cherry(cx: float, cy: float, s: float, p: Dict[str, str]) -> str:
    """Two cherries with closed tapered spindle stems (V5 iron law 1) + gradient fruit."""
    stem1 = _tapered_bezier_band_d((0.0, 0.0), (-2.0, -18.0), (-10.0, -30.0), (-22.0, -38.0), 2.4, samples=14)
    stem2 = _tapered_bezier_band_d((14.0, 0.0), (12.0, -16.0), (6.0, -28.0), (-2.0, -36.0), 2.4, samples=14)
    return (f'<g transform="translate({cx:.1f},{cy:.1f}) scale({s:.2f})">'
            f'<path d="{stem1}" fill="{p["deep"]}"/>'
            f'<path d="{stem2}" fill="{p["deep"]}"/>'
            f'<path d="M -22 -38 C -10 -46 4 -42 10 -32 C -2 -24 -16 -26 -22 -38 Z" fill="{p["leaf"]}"/>'
            f'<circle cx="-2" cy="2" r="15" fill="{p["accent"]}"/>'
            f'<circle cx="16" cy="4" r="13" fill="{p["primary"]}"/>'
            f'<ellipse cx="-7" cy="-4" rx="4.5" ry="2.6" fill="#FFFFFF" opacity="0.75"/>'
            f'<ellipse cx="11" cy="-2" rx="3.8" ry="2.2" fill="#FFFFFF" opacity="0.7"/></g>')


def _render_sticker_script(items, subtitle, p, w, h, uid, fs, mode, rng, bounds, text, missing):
    if mode == "outline":
        sw = max(2.4, fs * 0.040) / fs
        body = (f'<g data-layer="glyph_outline">{_glyph_paths(items, fill="#FFFFFF", stroke="#111111", sw_em=sw)}</g>')
        return _wrap_svg(w, h, uid, "sticker_script", "outline", text, missing, [], [body], items)
    x0, y0, x1, y1 = bounds
    r_white, r_line = fs * 0.095, fs * 0.024
    defs = [
        _linear_gradient(f"{uid}_fill", [(0, "#FFFFFF"), (0.32, p["highlight"]), (0.72, p["primary"]), (1, p["accent"])]),
        _linear_gradient(f"{uid}_swash", [(0, p["primary"]), (0.55, p["accent"]), (1, p["deep"])], x1="0%", y1="0%", x2="100%", y2="0%"),
        _radial_gradient(f"{uid}_gloss", [(0, "#FFFFFF", 0.95), (0.55, "#FFFFFF", 0.35), (1, "#FFFFFF", 0.0)]),
        _clip_def(f"{uid}_clip", items),
    ]
    layers = []
    shadow_sw = 2 * (r_white + r_line + fs * 0.02) / fs
    layers.append(f'<g id="{uid}_layer_shadow" data-layer="shadow" transform="translate({fs * 0.045:.2f},{fs * 0.06:.2f})" opacity="0.30">'
                  f'{_glyph_paths(items, fill=p["shadow"], stroke=p["shadow"], sw_em=shadow_sw)}</g>')
    layers.append(f'<g id="{uid}_layer_sticker" data-layer="sticker">'
                  f'{_glyph_paths(items, fill="#FFFFFF", stroke="#FFFFFF", sw_em=2 * (r_white + r_line) / fs)}'
                  f'{_glyph_paths(items, fill=p["accent"], stroke=p["accent"], sw_em=2 * r_line / fs)}</g>')
    layers.append(f'<g id="{uid}_layer_fill" data-layer="fill">{_glyph_paths(items, fill=f"url(#{uid}_fill)")}</g>')
    gloss_band = (f'<ellipse cx="{x0 + (x1 - x0) * 0.34:.1f}" cy="{y0 + (y1 - y0) * 0.22:.1f}" '
                  f'rx="{(x1 - x0) * 0.30:.1f}" ry="{(y1 - y0) * 0.16:.1f}" '
                  f'transform="rotate(-10 {x0 + (x1 - x0) * 0.34:.1f} {y0 + (y1 - y0) * 0.22:.1f})" fill="url(#{uid}_gloss)"/>')
    rim_sw = 2 * (fs * 0.032) / fs
    layers.append(f'<g id="{uid}_layer_highlight" data-layer="highlight" clip-path="url(#{uid}_clip)">'
                  f'{gloss_band}{_gloss_drops(items, fs, 0.55)}'
                  f'{_glyph_paths(items, fill="none", stroke="#FFFFFF", sw_em=rim_sw, opacity=0.50)}</g>')
    swash_y = min(h * 0.795, y1 + fs * 0.20)
    sw = (f'<g id="{uid}_layer_swash" data-layer="accent" fill="none" stroke-linecap="round">'
          f'<path d="M {x0 - fs * 0.05:.1f},{swash_y - fs * 0.04:.1f} C {x0 + (x1 - x0) * 0.28:.1f},{swash_y + fs * 0.20:.1f} '
          f'{x0 + (x1 - x0) * 0.62:.1f},{swash_y - fs * 0.16:.1f} {x1 + fs * 0.08:.1f},{swash_y + fs * 0.02:.1f}" '
          f'stroke="url(#{uid}_swash)" stroke-width="{fs * 0.060:.1f}"/>'
          f'<path d="M {x0 + fs * 0.06:.1f},{swash_y - fs * 0.075:.1f} C {x0 + (x1 - x0) * 0.32:.1f},{swash_y + fs * 0.11:.1f} '
          f'{x0 + (x1 - x0) * 0.60:.1f},{swash_y - fs * 0.20:.1f} {x1 - fs * 0.05:.1f},{swash_y - fs * 0.045:.1f}" '
          f'stroke="#FFFFFF" stroke-width="{fs * 0.016:.1f}" opacity="0.55"/></g>')
    layers.append(sw)
    cherry_s = fs / 125.0
    accents = f'<g id="{uid}_layer_accents" data-layer="accent">' + _decor_sparkles(rng, p, w, h, bounds, 5)
    accents += _cherry(x0 + fs * 0.02, swash_y + fs * 0.20, cherry_s, p)
    accents += _cherry(x1 - fs * 0.04, swash_y - fs * 0.02, cherry_s * 0.85, p) + "</g>"
    layers.append(accents)
    layers.append(_subtitle_svg(subtitle, p, w, h, "sticker_script", uid))
    return _wrap_svg(w, h, uid, "sticker_script", "material", text, missing, defs, layers, items)


def _render_bubble_candy(items, subtitle, p, w, h, uid, fs, mode, rng, bounds, text, missing):
    r_inf = fs * 0.022
    if mode == "outline":
        sw_out = 2 * (r_inf + fs * 0.018) / fs
        sw_in = 2 * r_inf / fs
        body = (f'<g data-layer="glyph_outline">'
                f'{_glyph_paths(items, fill="#111111", stroke="#111111", sw_em=sw_out)}'
                f'{_glyph_paths(items, fill="#FFFFFF", stroke="#FFFFFF", sw_em=sw_in)}</g>')
        return _wrap_svg(w, h, uid, "bubble_candy", "outline", text, missing, [], [body], items)
    x0, y0, x1, y1 = bounds
    defs = [
        _linear_gradient(f"{uid}_fill", [(0, "#FFFFFF"), (0.22, p["cream"]), (0.55, p["primary"]), (1, p["secondary"])]),
        _linear_gradient(f"{uid}_rim", [(0, "#FFFFFF", 0.95), (1, "#FFFFFF", 0.1)]),
        _radial_gradient(f"{uid}_gloss", [(0, "#FFFFFF", 0.95), (0.6, "#FFFFFF", 0.25), (1, "#FFFFFF", 0.0)]),
        _clip_def(f"{uid}_clip", items),
    ]
    layers = []
    # 1 soft shadow
    layers.append(f'<g id="{uid}_layer_shadow" data-layer="shadow" transform="translate({fs * 0.055:.2f},{fs * 0.075:.2f})" opacity="0.26">'
                  f'{_glyph_paths(items, fill=p["shadow"], stroke=p["shadow"], sw_em=2 * (r_inf + fs * 0.05) / fs)}</g>')
    # 2 white die-cut sticker border
    layers.append(f'<g id="{uid}_layer_sticker" data-layer="sticker">'
                  f'{_glyph_paths(items, fill="#FFFFFF", stroke="#FFFFFF", sw_em=2 * (r_inf + fs * 0.040) / fs)}</g>')
    # 3 3D extrusion steps
    steps, ex, ey = 9, fs * 0.042, fs * 0.060
    ext = []
    for s in range(steps, 0, -1):
        t = s / steps
        col = _mix_hex(p["shadow"], p["deep"], t)
        ext.append(f'<g transform="translate({ex * t:.2f},{ey * t:.2f})">'
                   f'{_glyph_paths(items, fill=col, stroke=col, sw_em=2 * r_inf / fs)}</g>')
    layers.append(f'<g id="{uid}_layer_extrude" data-layer="extrude">{"".join(ext)}</g>')
    # 4 ink outline around front face
    layers.append(f'<g id="{uid}_layer_outline" data-layer="outline">'
                  f'{_glyph_paths(items, fill=p["ink"], stroke=p["ink"], sw_em=2 * (r_inf + fs * 0.016) / fs)}</g>')
    # 5 puffy gradient fill
    layers.append(f'<g id="{uid}_layer_fill" data-layer="fill">'
                  f'{_glyph_paths(items, fill=f"url(#{uid}_fill)", stroke=p["mid"], sw_em=2 * r_inf / fs)}</g>')
    # Wait: stroke on fill must match fill gradient; use gradient stroke too
    layers[-1] = (f'<g id="{uid}_layer_fill" data-layer="fill">'
                  f'{_glyph_paths(items, fill=f"url(#{uid}_fill)", stroke=f"url(#{uid}_fill)", sw_em=2 * r_inf / fs)}</g>')
    # 6 candy gloss + inner rim, clipped to glyph bodies
    drops = _gloss_drops(items, fs * 1.06, 0.78)
    band = (f'<ellipse cx="{x0 + (x1 - x0) * 0.30:.1f}" cy="{y0 + (y1 - y0) * 0.24:.1f}" '
            f'rx="{(x1 - x0) * 0.22:.1f}" ry="{(y1 - y0) * 0.10:.1f}" '
            f'transform="rotate(-18 {x0 + (x1 - x0) * 0.30:.1f} {y0 + (y1 - y0) * 0.24:.1f})" fill="url(#{uid}_gloss)"/>')
    rim_sw = 2 * (fs * 0.030) / fs
    layers.append(f'<g id="{uid}_layer_highlight" data-layer="highlight" clip-path="url(#{uid}_clip)">'
                  f'{band}{drops}'
                  f'{_glyph_paths(items, fill="none", stroke="#FFFFFF", sw_em=rim_sw, opacity=0.55)}</g>')
    # 7 sparkles + subtitle
    layers.append(f'<g id="{uid}_layer_accents" data-layer="accent">{_decor_sparkles(rng, p, w, h, bounds, 4)}</g>')
    layers.append(_subtitle_svg(subtitle, p, w, h, "bubble_candy", uid))
    return _wrap_svg(w, h, uid, "bubble_candy", "material", text, missing, defs, layers, items)


def _render_block_checker(items, subtitle, p, w, h, uid, fs, mode, rng, bounds, text, missing):
    x0, y0, x1, y1 = bounds
    y_mid = (y0 + y1) / 2.0
    slant = (y1 - y0) * 0.055
    shift_top, shift_bot = -fs * 0.022, fs * 0.022
    if mode == "outline":
        defs = []
        sw = max(2.4, fs * 0.036) / fs
        inner = f'<g data-layer="glyph_outline">{_glyph_paths(items, fill="#FFFFFF", stroke="#111111", sw_em=sw)}</g>'
        body = _split_layer(inner, uid, w, h, y_mid, slant, shift_top, shift_bot, defs)
        return _wrap_svg(w, h, uid, "block_checker", "outline", text, missing, defs, [body], items)
    defs = [
        _pattern_stripe(f"{uid}_pat_stripe", p["cream"], p["primary"], fs * 0.26, 45.0, 0.45),
        _pattern_checker(f"{uid}_pat_checker", p["cream"], p["secondary"], fs * 0.105),
        _clip_def(f"{uid}_clip", items),
    ]
    for it in items:
        defs.append(_clip_def(f"{uid}_gc{it['index']}", [it]))
    layers = []
    # 1 chunky block offset
    steps = 3
    blocks = []
    for s in range(steps, 0, -1):
        t = s / steps
        col = _mix_hex(p["deep"], p["shadow"], t)
        blocks.append(f'<g transform="translate({fs * 0.020 * s:.2f},{fs * 0.024 * s:.2f})">'
                      f'{_glyph_paths(items, fill=col, stroke=col, sw_em=2 * (fs * 0.012) / fs)}</g>')
    layers.append(f'<g id="{uid}_layer_shadow" data-layer="shadow">'
                  + _split_layer("".join(blocks), uid, w, h, y_mid, slant, shift_top, shift_bot, defs) + "</g>")
    # 2 outline
    outline_inner = _glyph_paths(items, fill=p["ink"], stroke=p["ink"], sw_em=2 * (fs * 0.022) / fs)
    layers.append(f'<g id="{uid}_layer_outline" data-layer="outline">'
                  + _split_layer(outline_inner, uid, w, h, y_mid, slant, shift_top, shift_bot, defs) + "</g>")
    # 3 base fill + alternating stripe/checker fills
    pattern_parts = [f'<g data-layer="pattern_fill">']
    for it in items:
        pat = f"{uid}_pat_stripe" if it["index"] % 2 == 0 else f"{uid}_pat_checker"
        pattern_parts.append(f'<g clip-path="url(#{uid}_gc{it["index"]})">'
                             f'<rect x="0" y="0" width="{w}" height="{h}" fill="url(#{pat})"/></g>')
    pattern_parts.append("</g>")
    fill_inner = (f'<g data-layer="base_fill">{_glyph_paths(items, fill=p["cream"])}</g>' + "".join(pattern_parts) +
                  f'<g data-layer="rim" clip-path="url(#{uid}_clip)">'
                  f'{_glyph_paths(items, fill="none", stroke="#FFFFFF", sw_em=2 * (fs * 0.026) / fs, opacity=0.65)}</g>')
    layers.append(f'<g id="{uid}_layer_fill" data-layer="fill">'
                  + _split_layer(fill_inner, uid, w, h, y_mid, slant, shift_top, shift_bot, defs) + "</g>")
    layers.append(f'<g id="{uid}_layer_accents" data-layer="accent">{_decor_sparkles(rng, p, w, h, bounds, 4)}</g>')
    layers.append(_subtitle_svg(subtitle, p, w, h, "block_checker", uid))
    return _wrap_svg(w, h, uid, "block_checker", "material", text, missing, defs, layers, items)


def _render_chrome_sport(items, subtitle, p, w, h, uid, fs, mode, rng, bounds, text, missing):
    if mode == "outline":
        sw = max(2.4, fs * 0.032) / fs
        body = f'<g data-layer="glyph_outline">{_glyph_paths(items, fill="#FFFFFF", stroke="#111111", sw_em=sw)}</g>'
        return _wrap_svg(w, h, uid, "chrome_sport", "outline", text, missing, [], [body], items)
    x0, y0, x1, y1 = bounds
    defs = [
        _linear_gradient(f"{uid}_fill", [
            (0, "#FFFFFF"), (0.10, "#E8FBFF"), (0.26, p["secondary"]), (0.42, p["ink"]),
            (0.50, p["deep"]), (0.56, "#FFFFFF"), (0.66, p["accent"]), (0.82, p["primary"]), (1, p["deep"]),
        ]),
        _linear_gradient(f"{uid}_band", [(0, "#FFFFFF", 0.0), (0.35, "#FFFFFF", 0.0), (0.52, "#FFFFFF", 0.85),
                                          (0.66, "#FFFFFF", 0.65), (0.80, "#FFFFFF", 0.0)], x1="0%", y1="0%", x2="100%", y2="0%"),
        _clip_def(f"{uid}_clip", items),
    ]
    layers = []
    # speed streaks behind
    streaks = []
    for i, (yy, ww, col, op) in enumerate([(y0 + (y1 - y0) * 0.18, 0.28, p["secondary"], 0.55),
                                            (y0 + (y1 - y0) * 0.52, 0.20, p["accent"], 0.45),
                                            (y0 + (y1 - y0) * 0.84, 0.32, p["primary"], 0.50)]):
        lx = x0 - fs * (0.18 + 0.1 * i)
        rx = x1 + fs * (0.14 + 0.10 * i)
        streaks.append(f'<path d="M {lx:.1f},{yy:.1f} L {rx:.1f},{yy - fs * 0.10:.1f}" '
                       f'stroke="{col}" stroke-width="{fs * 0.035:.1f}" stroke-linecap="round" opacity="{op}"/>')
        streaks.append(f'<path d="M {lx + fs * 0.12:.1f},{yy + fs * 0.065:.1f} L {rx - fs * 0.16:.1f},{yy - fs * 0.035:.1f}" '
                       f'stroke="#FFFFFF" stroke-width="{fs * 0.012:.1f}" stroke-linecap="round" opacity="0.62"/>')
    layers.append(f'<g id="{uid}_layer_speed" data-layer="accent">{"".join(streaks)}</g>')
    # extrusion
    steps, ex, ey = 8, fs * 0.014, fs * 0.020
    ext = []
    for s in range(steps, 0, -1):
        t = s / steps
        col = _mix_hex(p["deep"], p["ink"], t * 0.75)
        ext.append(f'<g transform="translate({ex * s:.2f},{ey * s:.2f})">'
                   f'{_glyph_paths(items, fill=col, stroke=col, sw_em=2 * (fs * 0.010) / fs)}</g>')
    layers.append(f'<g id="{uid}_layer_extrude" data-layer="extrude">{"".join(ext)}</g>')
    # dark outline + chrome fill
    layers.append(f'<g id="{uid}_layer_outline" data-layer="outline">'
                  f'{_glyph_paths(items, fill=p["ink"], stroke=p["ink"], sw_em=2 * (fs * 0.028) / fs)}</g>')
    layers.append(f'<g id="{uid}_layer_fill" data-layer="fill">{_glyph_paths(items, fill=f"url(#{uid}_fill)")}</g>')
    # clipped bands + rim
    band_rect = (f'<g transform="rotate(-16 {w / 2:.1f} {h / 2:.1f})">'
                 f'<rect x="{-w:.1f}" y="{y0 - fs * 0.02:.1f}" width="{w * 3:.1f}" height="{(y1 - y0) * 0.52:.1f}" '
                 f'fill="url(#{uid}_band)" opacity="0.85"/>'
                 f'<rect x="{-w:.1f}" y="{y0 + (y1 - y0) * 0.72:.1f}" width="{w * 3:.1f}" height="{(y1 - y0) * 0.15:.1f}" '
                 f'fill="#FFFFFF" opacity="0.38"/></g>')
    layers.append(f'<g id="{uid}_layer_highlight" data-layer="highlight" clip-path="url(#{uid}_clip)">'
                  f'{band_rect}{_gloss_drops(items, fs * 1.05, 0.55)}'
                  f'{_glyph_paths(items, fill="none", stroke="#FFFFFF", sw_em=2 * (fs * 0.024) / fs, opacity=0.60)}</g>')
    layers.append(f'<g id="{uid}_layer_accents" data-layer="accent">{_decor_sparkles(rng, p, w, h, bounds, 6)}</g>')
    layers.append(_subtitle_svg(subtitle, p, w, h, "chrome_sport", uid))
    return _wrap_svg(w, h, uid, "chrome_sport", "material", text, missing, defs, layers, items)


def _render_retro_extrude(items, subtitle, p, w, h, uid, fs, mode, rng, bounds, text, missing):
    if mode == "outline":
        defs = []
        sw = max(2.4, fs * 0.036) / fs
        echoes = []
        for t in (0.34, 0.67, 1.0):
            echoes.append(f'<g transform="translate({fs * 0.055 * t:.2f},{fs * 0.14 * t:.2f})" opacity="{0.55 if t < 1 else 0.8:.2f}">'
                          f'{_glyph_paths(items, fill="none", stroke="#111111", sw_em=max(1.2, fs * 0.010 * (1.1 - t * 0.5)) / fs)}</g>')
        body = (f'<g data-layer="extrude_echo">{"".join(echoes)}</g>'
                f'<g data-layer="glyph_outline">{_glyph_paths(items, fill="#FFFFFF", stroke="#111111", sw_em=sw)}</g>')
        return _wrap_svg(w, h, uid, "retro_extrude", "outline", text, missing, defs, [body], items)
    x0, y0, x1, y1 = bounds
    defs = [
        _linear_gradient(f"{uid}_fill", [(0, p["highlight"]), (0.34, p["secondary"]), (0.70, p["primary"]), (1, p["mid"])]),
        _clip_def(f"{uid}_clip", items),
        (f'<pattern id="{uid}_soft" width="{max(4.0, fs * 0.075):.2f}" height="{max(4.0, fs * 0.075):.2f}" '
         f'patternUnits="userSpaceOnUse"><rect x="0" y="0" width="{max(4.0, fs * 0.075):.2f}" height="{max(2.0, fs * 0.018):.2f}" '
         f'fill="#FFFFFF" opacity="0.55"/></pattern>'),
    ]
    layers = []
    steps = 12
    ext = []
    for s in range(steps, 0, -1):
        t = s / steps
        col = _mix_hex(p["deep"], p["shadow"], 0.5 + 0.5 * math.sin(s * 1.4) * 0.35) if False else (
            p["shadow"] if s % 2 == 0 else _mix_hex(p["deep"], p["shadow"], 0.45))
        ext.append(f'<g transform="translate({fs * 0.058 * t:.2f},{fs * 0.145 * t:.2f})">'
                   f'{_glyph_paths(items, fill=col, stroke=col, sw_em=2 * (fs * 0.010) / fs)}</g>')
    layers.append(f'<g id="{uid}_layer_extrude" data-layer="extrude">{"".join(ext)}</g>')
    layers.append(f'<g id="{uid}_layer_sticker" data-layer="sticker">'
                  f'{_glyph_paths(items, fill=p["cream"], stroke=p["cream"], sw_em=2 * (fs * 0.048) / fs)}</g>')
    layers.append(f'<g id="{uid}_layer_outline" data-layer="outline">'
                  f'{_glyph_paths(items, fill=p["ink"], stroke=p["ink"], sw_em=2 * (fs * 0.022) / fs)}</g>')
    layers.append(f'<g id="{uid}_layer_fill" data-layer="fill">{_glyph_paths(items, fill=f"url(#{uid}_fill)")}</g>')
    layers.append(f'<g id="{uid}_layer_highlight" data-layer="highlight" clip-path="url(#{uid}_clip)">'
                  f'<rect x="0" y="0" width="{w}" height="{h}" fill="url(#{uid}_soft)" opacity="0.30"/>'
                  f'{_gloss_drops(items, fs * 1.04, 0.42)}'
                  f'{_glyph_paths(items, fill="none", stroke=p["cream"], sw_em=2 * (fs * 0.028) / fs, opacity=0.65)}</g>')
    layers.append(f'<g id="{uid}_layer_accents" data-layer="accent">{_decor_sparkles(rng, p, w, h, bounds, 5)}</g>')
    layers.append(_subtitle_svg(subtitle, p, w, h, "retro_extrude", uid))
    return _wrap_svg(w, h, uid, "retro_extrude", "material", text, missing, defs, layers, items)


def _repair_pixel_cells(cells: set, grid_h: int) -> set:
    """V6 minimal pixel-cell cleanup: NO morphological closing, NO pinhole fill.

    V5's erode8(dilate8) closing + <=2-cell pinhole fill fattened thin strokes
    and swallowed counters (O / S / M / CJK inner whites became solid blobs).
    V6 keeps sampled cells untouched and only:
      1. bridges a diagonal-only 1px crack with ONE 4-connected cell (picked by
         local density) so strokes stay 4-connected without bloat;
      2. drops fully isolated single-pixel specks (zero 8-neighbours).
    """
    cells = {(int(c), int(r)) for c, r in cells if 0 <= int(r) < grid_h}
    if not cells:
        return set(cells)
    cols = max(c for c, _ in cells) + 1
    bridges = set()
    for c, r in list(cells):
        for dc, dr in ((1, 1), (1, -1)):
            if (c + dc, r + dr) not in cells:
                continue
            cand1, cand2 = (c + dc, r), (c, r + dr)
            if cand1 in cells or cand2 in cells or cand1 in bridges or cand2 in bridges:
                continue

            def _density(pt):
                cc, rr = pt
                return sum(1 for d1 in (-1, 0, 1) for d2 in (-1, 0, 1)
                           if (d1 or d2) and (cc + d1, rr + d2) in cells)

            bridges.add(cand1 if _density(cand1) >= _density(cand2) else cand2)
    repaired = {(c, r) for c, r in (cells | bridges) if 0 <= r < grid_h and 0 <= c < cols}
    return {p for p in repaired
            if any((p[0] + dc, p[1] + dr) in repaired
                   for dc in (-1, 0, 1) for dr in (-1, 0, 1) if dc or dr)}


def _pixel_grid(ch: str, font_path: str, grid_h: int = 24, threshold: int = 150) -> tuple:
    """V6 high-clarity pixel sampling: 24 rows Latin / 30 rows CJK, threshold 150/255.

    V6 crops the raster to the font's reference ink box (cap-height/descender
    for Latin, ideograph box for CJK) BEFORE resampling, so all grid rows are
    glyph pixels instead of wasting 30-50% on ascent/descent padding. Threshold
    150 preserves every stroke gap and counter (O hollow, S bends, M center V,
    inner whites of 日/口/田) while 1px seams are handled by cell overlap.
    """
    from PIL import Image, ImageDraw, ImageFont
    em_px = 300
    if Path(font_path).suffix.lower() == '.ttc':
        if __package__:
            from .glyph_art import pil_font
        else:
            from glyph_art import pil_font
        font = pil_font(str(font_path), em_px, ch)
    else:
        font = ImageFont.truetype(str(font_path), em_px)
    cjk = ord(ch) > 0x2E80
    refs = ("国", "口", "星") if cjk else ("H", "O", "M")
    if not cjk:
        refs = refs + ("p", "g", "y", "j")
    top = bottom = None
    for ref in refs:
        try:
            bb = font.getbbox(ref)
        except Exception:
            bb = None
        if bb and bb[3] > bb[1]:
            top = bb[1] if top is None else min(top, bb[1])
            bottom = bb[3] if bottom is None else max(bottom, bb[3])
    if top is None or bottom is None or bottom - top < 8:
        _l, top, _r, bottom = font.getbbox(ch)
    adv = font.getlength(ch)
    left, _t, right, _b = font.getbbox(ch)
    if _t < top:
        top = _t
    if _b > bottom:
        bottom = _b
    x0 = min(0, left)
    w_px = max(8, int(round(adv)), right) - x0
    box_h = max(8, int(round(bottom - top)))
    img = Image.new("L", (w_px, box_h), 0)
    ImageDraw.Draw(img).text((-x0, -int(round(top))), ch, font=font, fill=255)
    cols = max(2, int(round(w_px / em_px * grid_h)))
    small = img.resize((cols, grid_h), Image.Resampling.BOX)
    px = small.load()
    cells = {(c, r) for r in range(grid_h) for c in range(cols) if px[c, r] >= threshold}
    cells = _pixel_clean_cells(cells, cols, grid_h)
    return cells, cols, grid_h


def _pixel_solid_holes(cells: set, total_cols: int, grid_h: int) -> tuple:
    """Flood-fill from outside: enclosed empty cells are real counters (holes)."""
    from collections import deque
    blocked = set(cells)
    W, H = total_cols + 2, grid_h + 2
    seen = set()
    dq = deque()
    for x in range(W):
        for y in (0, H - 1):
            if (x, y) not in blocked and (x, y) not in seen:
                seen.add((x, y)); dq.append((x, y))
    for y in range(H):
        for x in (0, W - 1):
            if (x, y) not in blocked and (x, y) not in seen:
                seen.add((x, y)); dq.append((x, y))
    while dq:
        x, y = dq.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < W and 0 <= ny < H and (nx, ny) not in blocked and (nx, ny) not in seen:
                seen.add((nx, ny)); dq.append((nx, ny))
    holes = {(x - 1, y - 1) for y in range(1, H - 1) for x in range(1, W - 1)
             if (x, y) not in blocked and (x, y) not in seen}
    return blocked | holes, holes


def _merge_pixel_runs(cells: list) -> list:
    """cells: list of (col,row) -> merged horizontal runs [(c0,c1,row)]."""
    by_row: Dict[int, List[int]] = {}
    for c, r in cells:
        by_row.setdefault(r, []).append(c)
    runs = []
    for rrr, cols in sorted(by_row.items()):
        cols = sorted(cols)
        start = prev = cols[0]
        for c in cols[1:]:
            if c == prev + 1:
                prev = c
            else:
                runs.append((start, prev, rrr))
                start = prev = c
        runs.append((start, prev, rrr))
    return runs


def _pixel_hole_components(cells: set, total_cols: int, grid_h: int) -> list:
    """Enclosed empty space split into 4-connected components (real counters)."""
    from collections import deque
    blocked = set(cells)
    W, H = total_cols + 2, grid_h + 2
    seen = set()
    dq = deque()
    for x in range(W):
        for y in (0, H - 1):
            if (x, y) not in blocked and (x, y) not in seen:
                seen.add((x, y)); dq.append((x, y))
    for y in range(H):
        for x in (0, W - 1):
            if (x, y) not in blocked and (x, y) not in seen:
                seen.add((x, y)); dq.append((x, y))
    while dq:
        x, y = dq.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < W and 0 <= ny < H and (nx, ny) not in blocked and (nx, ny) not in seen:
                seen.add((nx, ny)); dq.append((nx, ny))
    left = {(x - 1, y - 1) for y in range(1, H - 1) for x in range(1, W - 1)
            if (x, y) not in blocked and (x, y) not in seen}
    comps = []
    while left:
        s = left.pop(); comp = [s]; q = [s]
        while q:
            x, y = q.pop()
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if (nx, ny) in left:
                    left.discard((nx, ny)); comp.append((nx, ny)); q.append((nx, ny))
        comps.append(comp)
    return comps


def _pixel_clean_cells(cells: set, cols: int, grid_h: int,
                       slit_max: int = 0, hole_max: int = 1) -> set:
    """R13 stroke-preserving cleanup: NEVER grout horizontal/vertical gaps.

    R12 filled every 2-3 cell inter-stroke slit (`slit_max=2`) with solid face
    colour, welding separate strokes together and erasing legitimate negative
    space (星/灵/派/对 lost strokes and counters). R13 keeps `slit_max=0`
    (no slit filling at all) and only removes isolated 1-cell pinholes plus
    fully isolated specks. Diagonal-only 1px cracks are still bridged by
    `_repair_pixel_cells` so strokes stay 4-connected, and the dark solid
    `outline_base` under the face keeps any open gap clean (no background
    bleed) without eating a single stroke.
    """
    cells = {(int(c), int(r)) for c, r in cells if 0 <= int(r) < grid_h and 0 <= int(c) < cols}
    if not cells:
        return set()
    out = set(cells)
    for _ in range(4):
        before = len(out)
        if slit_max > 0:
            for r in range(grid_h):
                xs = sorted(c for c, rr in out if rr == r)
                for a, b in zip(xs, xs[1:]):
                    if 1 < b - a <= slit_max + 1:
                        out.update((c, r) for c in range(a + 1, b))
            for c in range(cols):
                ys = sorted(rr for cc, rr in out if cc == c)
                for a, b in zip(ys, ys[1:]):
                    if 1 < b - a <= slit_max + 1:
                        out.update((c, r) for r in range(a + 1, b))
        for comp in _pixel_hole_components(out, cols, grid_h):
            if len(comp) <= hole_max:
                out.update(comp)
        if len(out) == before:
            break
    return _repair_pixel_cells(out, grid_h)


def _pixel_cross_dilate(cells: set, radius: int = 1) -> set:
    """4-connected cross dilation kernel {(0,0),(+-1,0),(0,+-1)}: the
    pixel-perfect 1px outline never creates L-shaped double-pixel corners."""
    out = set(cells)
    frontier = set(cells)
    for _ in range(max(0, int(radius))):
        nxt = set()
        for c, r in frontier:
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                pt = (c + dc, r + dr)
                if pt not in out:
                    out.add(pt); nxt.add(pt)
        frontier = nxt
    return out


def _pixel_euclid_dilate(cells: set, radius: float = 2.2) -> set:
    """Rounded Euclidean dilation kernel dc^2+dr^2 <= r^2 (radius 2.2 cuts the
    four protruding right-angle corner spikes of a square 5x5 dilation)."""
    rr = int(math.floor(radius))
    offs = [(dc, dr) for dc in range(-rr, rr + 1) for dr in range(-rr, rr + 1)
            if dc * dc + dr * dr <= radius * radius + 1e-9]
    out = set()
    for c, r in cells:
        for dc, dr in offs:
            out.add((c + dc, r + dr))
    return out


def _pixel_outline_dark(p: Dict[str, str]) -> str:
    """Unified dark pixel-outline colour (deep tone mixed toward ink)."""
    deep = p.get("deep", p.get("shadow", "#322677"))
    ink = p.get("ink", p.get("bg", "#140F30"))
    col = _mix_hex(deep, ink, 0.28)
    try:
        if _lab_l(col) > 46.0:
            col = _mix_hex(col, "#120B2E", 0.42)
    except Exception:
        pass
    return col


def _pixel_chroma_anchors(p: Dict[str, str]) -> list:
    """R13: the pixel face walks the same luminous analogous 8-stop arc; the
    former white-mixed `hi` cap is replaced by the hue-tinted `ice` tint."""
    tok = _chroma_tokens("pixel_bitmap", p)
    return [
        (0.00, tok["warm"]), (0.12, tok["warm2"]), (0.28, tok["upper"]),
        (0.44, tok["mid"]), (0.60, tok["mid2"]), (0.74, tok["lower"]),
        (0.88, tok["cool"]), (1.00, tok["cool2"]),
    ]


def _render_pixel_bitmap(text, subtitle, p, w, h, uid, mode, rng, font_family, font_slug, font_cjk_slug,
                         composition="text_only", emblem_defs=None, emblem_bg="", emblem_fg="", extra="",
                         pixel_grid: int = 0):
    handles = _style_handles("pixel_bitmap", font_family, font_slug, font_cjk_slug)
    if not handles:
        raise RuntimeError("NO_USABLE_FONT")
    emblem = composition == "emblem"
    base_defs = list(emblem_defs or [])
    cjk_text = any(ord(ch) > 0x2E80 for ch in text)
    grid_h = int(pixel_grid) if int(pixel_grid or 0) > 0 else (40 if cjk_text else 34)
    grid_h = max(12, min(80, grid_h))
    gap = 2
    ov = 0.6  # V6 sub-pixel seam overlap (cell + 0.6) for every pixel rectangle
    grids, missing = [], []
    vi = 0
    for ch in text:
        if ch.isspace():
            # V6 compact word gap: 2 pixel columns (was 3 + gap)
            grids.append({"space": True, "cols": 2})
            continue
        picked = None
        for hnd in handles:
            if ord(ch) not in hnd["cmap"]:
                continue
            try:
                cells, cols, rows = _pixel_grid(ch, hnd["path"], grid_h, threshold=150)
            except Exception:
                continue
            if cells:
                picked = {"space": False, "ch": ch, "cells": cells, "cols": cols, "rows": rows,
                          "font": hnd["slug"], "index": vi}
                break
        if picked is None:
            missing.append(ch)
            continue
        grids.append(picked)
        vi += 1
    if vi == 0:
        return _wrap_svg(w, h, uid, "pixel_bitmap", mode, text, missing, base_defs, [], [], extra=extra)
    total_cols = max(1, sum((g["cols"] if g.get("space") else g["cols"] + gap) for g in grids) - gap)
    if emblem:
        cell = max(3.0, min(w * 0.80 / max(total_cols, 1), h * 0.48 / grid_h))
        ox = (w - total_cols * cell) / 2.0
        oy = h * 0.44 - (grid_h * cell) / 2.0
    else:
        cell = max(3.0, min(w * 0.88 / max(total_cols, 1), h * 0.60 / grid_h))
        ox = (w - total_cols * cell) / 2.0
        oy = h * 0.485 - (grid_h * cell) / 2.0
    filled: Dict[tuple, tuple] = {}
    cursor = 0
    for g in grids:
        if g.get("space"):
            cursor += g["cols"]
            continue
        for c, r in g["cells"]:
            filled[(cursor + c, r)] = (g["index"], g["ch"])
        cursor += g["cols"] + gap

    def rect(col: float, row: float, color: str, extra: str = "") -> str:
        return (f'<rect x="{ox + col * cell - ov / 2.0:.2f}" y="{oy + row * cell - ov / 2.0:.2f}" '
                f'width="{cell + ov:.2f}" height="{cell + ov:.2f}" fill="{color}"{extra}/>')

    fonts = sorted({g["font"] for g in grids if not g.get("space")})
    synth = [{"font": f} for f in fonts]
    content_rect = (ox - 4 * cell, oy - 4 * cell,
                    ox + (total_cols + 4) * cell, oy + (grid_h + 4) * cell)

    def _finish(svg_str: str) -> str:
        return _apply_safe_viewbox(svg_str, w, h, content_rect, 0.08)

    if mode == "outline":
        rects = []
        cur = 0
        for g in grids:
            if g.get("space"):
                cur += g["cols"]
                continue
            attrs = f' data-char="{html.escape(g["ch"], quote=True)}" data-index="{g["index"]}"'
            for c0, c1, r in _merge_pixel_runs(sorted(g["cells"])):
                rects.append(
                    f'<rect x="{ox + (cur + c0) * cell - ov / 2.0:.2f}" y="{oy + r * cell - ov / 2.0:.2f}" '
                    f'width="{(c1 - c0 + 1) * cell + ov:.2f}" height="{cell + ov:.2f}" '
                    f'fill="#111111"{attrs}/>')
            cur += g["cols"] + gap
        body = f'<g data-layer="pixel_outline">{"".join(rects)}</g>'
        if emblem:
            layers = [emblem_bg, f'<g data-layer="mid" data-composition-part="midground">{body}</g>', emblem_fg]
            return _finish(_wrap_svg(w, h, uid, "pixel_bitmap", "outline", text, missing, base_defs, layers, synth, extra=extra))
        return _finish(_wrap_svg(w, h, uid, "pixel_bitmap", "outline", text, missing, base_defs, [body], synth, extra=extra))

    def _runs_svg(cells_set, color: str, opacity: Optional[float] = None) -> str:
        if not cells_set:
            return ""
        op = f' opacity="{opacity:.3f}"' if opacity is not None else ""
        out = []
        for c0, c1, r in _merge_pixel_runs(sorted(cells_set)):
            if c0 == c1:
                out.append(rect(c0, r, color, op))
            else:
                out.append(f'<rect x="{ox + c0 * cell - ov / 2.0:.2f}" y="{oy + r * cell - ov / 2.0:.2f}" '
                           f'width="{(c1 - c0 + 1) * cell + ov:.2f}" height="{cell + ov:.2f}" '
                           f'fill="{color}"{op}/>')
        return "".join(out)

    def _pix_sil_d(cells_set) -> str:
        """Single seamless pixel silhouette path (row runs, cell + 0.6 overlap)."""
        parts = []
        for c0, c1, r in _merge_pixel_runs(sorted(cells_set)):
            x0 = ox + c0 * cell - ov / 2.0
            y0 = oy + r * cell - ov / 2.0
            x1 = ox + (c1 + 1) * cell + ov / 2.0
            y1 = oy + (r + 1) * cell + ov / 2.0
            parts.append(f"M{x0:.2f},{y0:.2f} H{x1:.2f} V{y1:.2f} H{x0:.2f} Z")
        return "".join(parts)

    def _dilate(cells_set, radius: int) -> set:
        out = set()
        for c, r in cells_set:
            for dc in range(-radius, radius + 1):
                for dr in range(-radius, radius + 1):
                    out.add((c + dc, r + dr))
        return out

    def _erode(cells_set, radius: int) -> set:
        out = set()
        for c, r in cells_set:
            ok = True
            for dc in range(-radius, radius + 1):
                for dr in range(-radius, radius + 1):
                    if (c + dc, r + dr) not in cells_set:
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                out.add((c, r))
        return out

    def _close(cells_set, radius: int) -> set:
        return _erode(_dilate(cells_set, radius), radius)

    def _cells_union_path(cells_set) -> str:
        """Union every expanded pixel rect into ONE seamless closed vector path."""
        if not cells_set:
            return ""
        if _pathops_available():
            try:
                import pathops
                rects = []
                for c0, c1, rr in _merge_pixel_runs(sorted(cells_set)):
                    xa = ox + c0 * cell
                    ya = oy + rr * cell
                    xb = ox + (c1 + 1) * cell
                    yb = oy + (rr + 1) * cell
                    rp = pathops.Path()
                    rp.moveTo(xa, ya)
                    rp.lineTo(xb, ya)
                    rp.lineTo(xb, yb)
                    rp.lineTo(xa, yb)
                    rp.close()
                    rects.append(rp)
                merged = pathops.Path()
                pathops.union(rects, merged.getPen())
                d_union = _pathops_to_d(merged)
                if d_union:
                    return d_union
            except Exception:
                pass
        return _pix_sil_d(cells_set)

    base_set = set(filled.keys())
    p = _ensure_art_tokens(p)
    # R12: open counters stay readable on the face; under-layers use a solid
    # connected dark outline base. No isolation matte, no square dilation.
    solid_set, hole_set = _pixel_solid_holes(base_set, total_cols, grid_h)
    outline_base = _pixel_cross_dilate(solid_set, 1)   # 4-connected, +1 cell
    outline_ring = outline_base - solid_set
    ext1 = {(c + 1, r + 1) for c, r in solid_set}
    ext2 = {(c + 2, r + 3) for c, r in solid_set}
    ext_vis1 = ext1 - outline_base
    ext_vis2 = ext2 - outline_base - ext1
    occ = outline_base | ext1 | ext2
    sticker_cells = _pixel_euclid_dilate(occ, 2.2)
    shadow_set = {(c + 4, r + 5) for c, r in outline_base} - sticker_cells
    dark_col = _pixel_outline_dark(p)
    layers = []
    # 1) soft colored pixel shadow (saturated offset, never gray)
    layers.append(f'<g data-layer="shadow" opacity="0.34">{_runs_svg(shadow_set, p["shadow"])}</g>')
    # 2) white die-cut silhouette: rounded Euclidean kernel r=2.2 + single union
    sticker_d = _cells_union_path(sticker_cells)
    layers.append(
        f'<g data-layer="sticker" data-sticker="euclid-rounded-union" data-kernel="euclid-r2.2" '
        f'data-sticker-cells="{len(sticker_cells)}"><path d="{sticker_d}" fill="#FFFFFF" '
        f'data-sticker-path="single-union"/></g>')
    # 3) vibrant pixel extrusion (outside the dark silhouette only)
    layers.append(
        f'<g data-layer="extrude" data-extrude-kernel="euclid-r2.2-step">'
        f'{_runs_svg(ext_vis2, p["extrude"])}{_runs_svg(ext_vis1, p["extrude_deep"])}</g>')
    # 4a) solid connected dark outline base (fills every counter / inner gap)
    layers.append(
        f'<g data-layer="outline_base" data-outline-base="solid-connected" '
        f'data-outline-base-color="{dark_col}" data-outline-filled-holes="{len(hole_set)}">'
        f'<path d="{_cells_union_path(solid_set)}" fill="{dark_col}"/></g>')
    # 4b) pixel-perfect 1px dark outline: 4-connected cross dilation, no L-corners
    layers.append(
        f'<g data-layer="outline" data-outline-kernel="cross-4" data-outline-radius="1" '
        f'data-outline-pixel-perfect="true" data-outline-cells="{len(outline_ring)}">'
        f'{_runs_svg(outline_ring, dark_col)}</g>')
    # 5) seamless pixel face: whole-glyph clip + Bayer 8x8 tri-hue chroma ramp
    per_char: Dict[int, list] = {}
    for (c, r), (idx, ch) in filled.items():
        per_char.setdefault(idx, []).append((c, r))
    chars_meta = {g["index"]: g["ch"] for g in grids if not g.get("space")}
    gx0, gy0 = ox - ov / 2.0, oy - ov / 2.0
    gw, gh = total_cols * cell + ov, grid_h * cell + ov
    BAYER8 = (
        (0, 32, 8, 40, 2, 34, 10, 42), (48, 16, 56, 24, 50, 18, 58, 26),
        (12, 44, 4, 36, 14, 46, 6, 38), (60, 28, 52, 20, 62, 30, 54, 22),
        (3, 35, 11, 43, 1, 33, 9, 41), (51, 19, 59, 27, 49, 17, 57, 25),
        (15, 47, 7, 39, 13, 45, 5, 37), (63, 31, 55, 23, 61, 29, 53, 21),
    )
    anchors = _pixel_chroma_anchors(p)
    pix_tok = _chroma_tokens("pixel_bitmap", p)
    pix_span = _chroma_hue_span([c for _o, c in anchors])

    # R13: use the 8 HSV-computed analogous anchors verbatim (no sRGB midpoint
    # compression, which shrank real hue steps below 15 deg and dulled them).
    ramp = [c for _o, c in anchors]
    band_stops = [(round(k / float(len(ramp) - 1), 4), c) for k, c in enumerate(ramp)]
    base_defs.append(
        f'<linearGradient id="{uid}_pix_band" gradientUnits="userSpaceOnUse" '
        f'x1="0" y1="{gy0:.2f}" x2="0" y2="{gy0 + gh:.2f}">'
        + "".join(f'<stop offset="{o:.4f}" stop-color="{c}"/>' for o, c in band_stops)
        + '</linearGradient>')
    base_defs.append(f'<clipPath id="{uid}_pixel_clip"><path d="{_pix_sil_d(base_set)}"/></clipPath>')
    for idx, cells in per_char.items():
        base_defs.append(f'<clipPath id="{uid}_pclip_{idx}"><path d="{_pix_sil_d(set(cells))}"/></clipPath>')
    body = []
    for idx in sorted(per_char):
        ch = html.escape(chars_meta.get(idx, ""), quote=True)
        cs = sorted(per_char[idx])
        cmin = min(c for c, _ in cs)
        cspan = max(1, max(c for c, _ in cs) - cmin)
        by_col: Dict[str, list] = {}
        for c, r in cs:
            ty = r / max(1, grid_h - 1)
            tx = (c - cmin) / cspan
            t = max(0.0, min(1.0, 0.84 * ty + 0.16 * tx))
            pos = t * (len(ramp) - 1)
            i0 = min(len(ramp) - 2, int(math.floor(pos)))
            frac = pos - i0
            thr = (BAYER8[r & 7][c & 7] + 0.5) / 64.0
            col = ramp[i0 + 1] if frac > thr else ramp[i0]
            by_col.setdefault(col, []).append((c, r))
        dparts = []
        for col, cl in sorted(by_col.items()):
            seg = []
            for c0, c1, rrr in _merge_pixel_runs(sorted(cl)):
                xx = ox + c0 * cell - ov / 2.0
                yy = oy + rrr * cell - ov / 2.0
                ww = (c1 - c0 + 1) * cell + ov
                seg.append(f"M{xx:.2f},{yy:.2f}h{ww:.2f}v{cell + ov:.2f}h{-ww:.2f}z")
            dparts.append(f'<path d="{"".join(seg)}" fill="{col}"/>')
        body.append(
            f'<g data-char="{ch}" data-index="{idx}" data-pixel="seamless">'
            f'<g clip-path="url(#{uid}_pclip_{idx})">'
            f'<rect x="{gx0:.2f}" y="{gy0:.2f}" width="{gw:.2f}" height="{gh:.2f}" '
            f'fill="url(#{uid}_pix_band)"/>'
            f'<g data-highlight="pixel-dither" data-dither="bayer-8x8">{"".join(dparts)}</g>'
            f'</g></g>')
    layers.append(f'<g id="{uid}_layer_fill" data-layer="fill" data-pixel-holes="{len(hole_set)}" '
                  f'data-pixel-solid="outer-only" data-pixel-dither="bayer-8x8" '
                  f'data-pixel-ramp="{len(ramp)}" data-pixel-strokes="complete" '
                  f'data-pixel-slit-fill="0" data-face-chroma-break="case3-luminous-analogous" '
                  f'data-chroma-family="{pix_tok["family"]}" data-chroma-hue-span="{pix_span:.1f}" '
                  f'data-chroma-step-min="{pix_tok["hue_step_min"]}" '
                  f'data-chroma-step-max="{pix_tok["hue_step_max"]}" '
                  f'data-chroma-core-sat-min="{pix_tok["core_sat_min"]}" '
                  f'data-chroma-highlight-sat="{pix_tok["highlight_sat"]}" '
                  f'data-chroma-highlight-val="{pix_tok["highlight_val"]}" '
                  f'data-chroma-warm="{pix_tok["warm"]}" data-chroma-mid="{pix_tok["mid"]}" '
                  f'data-chroma-cool="{pix_tok["cool"]}">{"".join(body)}</g>')
    # V7 crisp pixel bevel: 1-cell diagonal highlight chamfers on top-left
    # convex corners, top/left light strips, bottom/right coloured inner shade
    # rims (crisp coloured pixel outline feel) and crystal glints — all clipped.
    hi_blocks, inner_blocks, glints = [], [], []
    deep_rim = p.get("extrude_deep", p["accent"])
    for c, r in sorted(base_set):
        x = ox + c * cell
        y = oy + r * cell
        top_edge = (c, r - 1) not in base_set
        bot_edge = (c, r + 1) not in base_set
        left_edge = (c - 1, r) not in base_set
        right_edge = (c + 1, r) not in base_set
        if top_edge:
            if r <= int(grid_h * 0.58):
                hi_blocks.append(
                    f'<rect x="{x + cell * 0.05:.2f}" y="{y + cell * 0.05:.2f}" '
                    f'width="{max(1.2, cell * 0.88):.2f}" height="{max(1.0, cell * 0.20):.2f}" '
                    f'fill="#FFFFFF" opacity="0.56"/>')
            if left_edge:
                # 45-degree pixel chamfer wedge on top-left convex corners
                hi_blocks.append(
                    f'<path d="M{x:.2f},{y:.2f} L{x + cell * 0.50:.2f},{y:.2f} '
                    f'L{x:.2f},{y + cell * 0.50:.2f} Z" fill="#FFFFFF" opacity="0.74"/>')
        if left_edge and not top_edge and r < grid_h * 0.64:
            hi_blocks.append(
                f'<rect x="{x + cell * 0.05:.2f}" y="{y + cell * 0.12:.2f}" '
                f'width="{max(1.0, cell * 0.12):.2f}" height="{max(1.2, cell * 0.70):.2f}" '
                f'fill="#FFFFFF" opacity="0.26"/>')
        if bot_edge:
            inner_blocks.append(
                f'<rect x="{x - ov / 2.0:.2f}" y="{y + cell * 0.72:.2f}" '
                f'width="{cell + ov:.2f}" height="{max(1.2, cell * 0.28 + ov / 2.0):.2f}" '
                f'fill="{deep_rim}" opacity="0.36"/>')
        if right_edge:
            inner_blocks.append(
                f'<rect x="{x + cell * 0.74:.2f}" y="{y - ov / 2.0:.2f}" '
                f'width="{max(1.2, cell * 0.26 + ov / 2.0):.2f}" height="{cell + ov:.2f}" '
                f'fill="{deep_rim}" opacity="0.22"/>')
        if top_edge and left_edge and r < grid_h * 0.30:
            glints.append(
                f'<rect x="{x + cell * 0.58:.2f}" y="{y + cell * 0.62:.2f}" '
                f'width="{max(1.0, cell * 0.24):.2f}" height="{max(1.0, cell * 0.16):.2f}" '
                f'fill="#FFFFFF" opacity="0.80"/>')
    layers.append(
        f'<g id="{uid}_layer_highlight" data-layer="highlight" clip-path="url(#{uid}_pixel_clip)">'
        f'<g data-highlight="pixel-inner-blocks">{"".join(inner_blocks)}</g>'
        f'<g data-highlight="pixel-top-blocks">{"".join(hi_blocks)}</g>'
        f'<g data-highlight="pixel-glints">{"".join(glints)}</g></g>')
    # 6) pixel sparkles
    acc = []
    for _ in range(4):
        pc = rng.randint(0, max(1, total_cols - 3))
        pr = rng.randint(0, 3)
        for dc, dr in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            acc.append(rect(pc + dc, pr + dr, p["gold"] if rng.random() > 0.3 else p["secondary"]))
    layers.append(f'<g id="{uid}_layer_accents" data-layer="accent">{"".join(acc)}</g>')
    sub = _pixel_subtitle_svg(subtitle, p, w, h, uid, handles, 0.815 if emblem else 0.875)
    if sub:
        layers.append(sub)
    if emblem:
        layers = [emblem_bg, f'<g data-layer="mid" data-composition-part="midground">{"".join(layers)}</g>', emblem_fg]
    return _finish(_wrap_svg(w, h, uid, "pixel_bitmap", "material", text, missing, base_defs, layers, synth, extra=extra))


# ============================================================================
# V2.3.1 V3 — Boolean-Clean Glyphs · Multi-Zone Mesh · Distance-Field Bevel
#             · Three-Layer Emblem Composition (background / midground / foreground)
# ============================================================================
import colorsys  # noqa: E402


def _hue_shift_hex(c: str, deg: float, sat_mul: float = 1.0, light_add: float = 0.0) -> str:
    r, g, b = [v / 255.0 for v in _hex_rgb(c)]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    h = (h + deg / 360.0) % 1.0
    s = max(0.0, min(1.0, s * sat_mul))
    l = max(0.0, min(1.0, l + light_add))
    rr, gg, bb = colorsys.hls_to_rgb(h, l, s)
    return "#%02X%02X%02X" % (round(rr * 255), round(gg * 255), round(bb * 255))


def _hidden_pair(p: Dict[str, str]) -> tuple:
    """V7 'hidden colour' pair for face gradients & dither ramps.

    Rotates the palette's own primary/accent/secondary hues toward luminous
    neighbouring hues so faces never look flat up close:
      cherry pink  -> peach gold + rose violet
      mint candy   -> sky ice blue + tender lemon
      astral violet-> ice cyan + sakura pink
      retro warm   -> sky blue + warm gold
      pixel pink   -> ice cyan + lilac (from yellow accent)
    Returns (h1, h2), both guarded to stay luminous (Lab L >= 70).
    """
    pr = p.get("primary", "#FF6F95")
    ac = p.get("accent", "#E8315B")
    sec = p.get("secondary", "#FFD6E1")
    try:
        hp = _hue_deg(pr)
        ha = _hue_deg(ac)
        hs = _hue_deg(sec)
    except Exception:
        return (_mix_hex(pr, "#FFD46F", 0.45), _mix_hex(ac, "#C58BFF", 0.45))
    if 35 <= ha <= 72 and (hp >= 300 or hp <= 20):
        h1 = _hue_shift_hex(ac, 140.0, sat_mul=1.0, light_add=0.02)   # ice cyan
        h2 = _hue_shift_hex(pr, -32.0, sat_mul=1.0, light_add=0.10)   # lilac / violet
    elif 130 <= ha <= 195 and (hp >= 310 or hp <= 40):
        h1 = _hue_shift_hex(ac, 24.0, sat_mul=1.05, light_add=0.04)   # sky ice blue
        h2 = sec if 34 <= hs <= 75 else _hue_shift_hex(pr, 68.0, sat_mul=1.04, light_add=0.08)
    elif 228 <= hp <= 285:
        h1 = _hue_shift_hex(sec, 8.0, sat_mul=1.05, light_add=0.02)   # ice cyan
        h2 = _hue_shift_hex(ac, -6.0, sat_mul=1.0, light_add=0.04)    # sakura pink
    elif 165 <= hp <= 215:
        h1 = _hue_shift_hex(pr, -34.0, sat_mul=1.05, light_add=0.03)  # mint / ice
        h2 = _hue_shift_hex(ac, 42.0, sat_mul=1.0, light_add=0.05)    # peach gold
    else:
        h1 = _hue_shift_hex(pr, 38.0, sat_mul=1.03, light_add=0.05)   # peach gold
        h2 = _hue_shift_hex(ac, -44.0, sat_mul=0.95, light_add=0.09)  # rose violet
    hi = p.get("highlight", "#FFFFFF")
    out = []
    for c in (h1, h2):
        try:
            if _acg_color is not None:
                lum = float(_acg_color.srgb_to_lab(_hex_rgb(c))[0])
                if lum < 70.0:
                    c = _mix_hex(c, hi, min(0.55, (70.0 - lum) / 70.0 + 0.15))
        except Exception:
            pass
        out.append(c)
    return out[0], out[1]


def _hue_deg(c: str) -> float:
    r, g, b = [v / 255.0 for v in _hex_rgb(c)]
    h, _l, _s = colorsys.rgb_to_hls(r, g, b)
    return h * 360.0


def _mat_mul(m: tuple, n: tuple) -> tuple:
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + c * B, b * A + d * B, a * C + c * D, b * C + d * D,
            a * E + c * F + e, b * E + d * F + f)


def _item_affine(it: dict) -> tuple:
    import math as _m
    px, py = float(it["px"]), float(it["py"])
    pose, fs = it["pose"], float(it["fs"])
    rad = _m.radians(float(pose["rot"]))
    cs, sn = _m.cos(rad), _m.sin(rad)
    tx = float(pose.get("skew", 0.0))
    kx = _m.tan(_m.radians(tx)) if abs(tx) > 1e-6 else 0.0
    m = (1, 0, 0, 1, px, py)
    m = _mat_mul(m, (cs, sn, -sn, cs, 0, 0))
    m = _mat_mul(m, (1, 0, kx, 1, 0, 0))
    m = _mat_mul(m, (fs * float(pose["sx"]), 0, 0, fs * float(pose["sy"]), 0, 0))
    m = _mat_mul(m, (1, 0, 0, 1, -float(it["cx_em"]), -float(it["cy_em"])))
    return m


def _union_silhouette(items: List[dict]) -> Optional[str]:
    """Union of all glyphs in canvas coords -> single clean die-cut silhouette path."""
    if _BOOLEAN_MODE != "auto" or not _pathops_available():
        return None
    try:
        import pathops
        paths = []
        for it in items:
            gp = it["glyph"].get("_popath_clean")
            if not gp:
                # A partial union would silently drop this glyph from every silhouette layer.
                return None
            paths.append(gp.transform(*_item_affine(it)))
        if not paths:
            return None
        out = pathops.Path()
        pathops.union(paths, out.getPen())
        return _pathops_to_d(out) or None
    except Exception:
        return None


def _outer_silhouette(items: List[dict]) -> Optional[str]:
    """Union of outer-only contours (counters filled) in canvas coords.

    V5: used for under-fill layers (shadow/sticker/extrude/outline) and for
    rim highlights so counter holes keep their full original aperture and are
    never invaded by coloured strokes or white rims.
    """
    if _BOOLEAN_MODE != "auto" or not _pathops_available():
        return None
    try:
        import pathops
        paths = []
        for it in items:
            gp = it["glyph"].get("_popath_outer")
            if not gp:
                return None
            paths.append(gp.transform(*_item_affine(it)))
        if not paths:
            return None
        out = pathops.Path()
        pathops.union(paths, out.getPen())
        return _pathops_to_d(out) or None
    except Exception:
        return None


def _silhouette_svg(sil: Optional[str], items: List[dict], fill: str, stroke: Optional[str] = None,
                    sw_px: float = 0.0, dx: float = 0.0, dy: float = 0.0,
                    opacity: Optional[float] = None, extra: str = "", fs: float = 0.0) -> str:
    """Whole-word silhouette layer. `sw_px` is canvas pixels (applied once to union path)."""
    attrs = [f'fill="{fill}"']
    if stroke is not None:
        attrs.append(f'stroke="{stroke}" stroke-width="{sw_px:.3f}" stroke-linejoin="round" stroke-linecap="round"')
    if opacity is not None:
        attrs.append(f'opacity="{opacity:.3f}"')
    if extra:
        attrs.append(extra)
    a = " ".join(attrs)
    if sil:
        return f'<path d="{sil}" transform="translate({dx:.2f},{dy:.2f})" {a} data-silhouette="union"/>'
    sw_em = (sw_px / fs) if fs else sw_px
    g = _glyph_paths(items, fill=fill, stroke=stroke, sw_em=sw_em, opacity=opacity, extra=extra)
    return f'<g transform="translate({dx:.2f},{dy:.2f})">{g}</g>' if (dx or dy) else g


def _expand_bounds(bounds: tuple, w: int, h: int, margin: float = 0.10) -> tuple:
    x0, y0, x1, y1 = bounds
    dw, dh = x1 - x0, y1 - y0
    return (max(-w * 0.10, x0 - dw * margin), max(-h * 0.10, y0 - dh * margin),
            min(w * 1.10, x1 + dw * margin), min(h * 1.10, y1 + dh * margin))


def _ensure_art_tokens(p: Dict[str, str]) -> Dict[str, str]:
    """Derive luminous face/shadow tokens for legacy themes (new themes carry them)."""
    hi = p.get("highlight", "#FFFFFF")
    pr = p.get("primary", "#FF7FA5")
    sec = p.get("secondary", "#FFD6E1")
    acc = p.get("accent", "#E83A62")
    deep = p.get("deep", p.get("shadow", "#A92B58"))
    p.setdefault("face_top", _mix_hex(hi, pr, 0.06))
    p.setdefault("face_mid", _mix_hex(pr, hi, 0.30))
    p.setdefault("face_vivid", _mix_hex(pr, acc, 0.16))
    p.setdefault("face_low", _mix_hex(sec, hi, 0.42))
    p.setdefault("face_accent", _mix_hex(acc, pr, 0.40))
    p.setdefault("face_band", "#FFFFFF")
    p.setdefault("outline", p.get("line") or _mix_hex(acc, deep, 0.15))
    p.setdefault("extrude", _mix_hex(pr, acc, 0.65))
    p.setdefault("extrude_deep", _mix_hex(acc, deep, 0.55))
    p.setdefault("glow", _mix_hex(hi, sec, 0.35))
    p.setdefault("gold", _mix_hex(sec, "#FFD46F", 0.55))
    return p


def _lab_l(c: str) -> float:
    try:
        if _acg_color is not None:
            return float(_acg_color.srgb_to_lab(c)[0])
    except Exception:
        pass
    r, g, b = [v / 255.0 for v in _hex_rgb(c)]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _lift_to_l(c: str, target_l: float = 74.0, toward: str = "#FFFFFF") -> str:
    """Minimal white-mix lift so a break colour stays luminous (Lab L target)."""
    if _lab_l(c) >= target_l:
        return c
    lo, hi = 0.0, 0.82
    for _ in range(14):
        mid = (lo + hi) / 2.0
        if _lab_l(_mix_hex(c, toward, mid)) >= target_l:
            hi = mid
        else:
            lo = mid
    return _mix_hex(c, toward, hi)


def _hsl_break_hex(base: str, dh: float, sat: Optional[float] = None,
                   l: float = 0.72, target_l: float = 74.0) -> str:
    """R12 hue-break colour: rotate HSL hue by dh degrees, keep saturation
    chromatic (never diluted to white) and lift only to a luminous Lab L."""
    r, g, b = [v / 255.0 for v in _hex_rgb(base)]
    h, l0, s0 = colorsys.rgb_to_hls(r, g, b)
    h = (h + dh / 360.0) % 1.0
    s = max(0.0, min(1.0, sat if sat is not None else s0))
    rr, gg, bb = colorsys.hls_to_rgb(h, max(0.0, min(1.0, l)), s)
    col = "#%02X%02X%02X" % (round(rr * 255), round(gg * 255), round(bb * 255))
    return _lift_to_l(col, target_l)


def _hsv_hex(h_deg: float, s: float, v: float) -> str:
    """HSV -> hex without any white-mixing step (keeps chroma alive)."""
    h = (float(h_deg) % 360.0) / 360.0
    r, g, b = colorsys.hsv_to_rgb(h, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def _hsv_of(c: str) -> tuple:
    r, g, b = [x / 255.0 for x in _hex_rgb(c)]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    return h * 360.0, s, v


def _hue_step(a: float, b: float) -> float:
    """Signed shortest hue step a -> b in (-180, 180]."""
    return ((float(b) - float(a) + 180.0) % 360.0) - 180.0


# ---------------------------------------------------------------------------
# R14 OKLCH Luminous Pastel-Vivid Color Engine (Bjorn Ottosson OKLab)
# ---------------------------------------------------------------------------
def _srgb_lin(u: float) -> float:
    return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4


def _lin_srgb(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return 12.92 * u if u <= 0.0031308 else 1.055 * (u ** (1.0 / 2.4)) - 0.055


def _oklab_to_lin_rgb(L: float, a: float, b: float) -> tuple:
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ * l_ * l_, m_ * m_ * m_, s_ * s_ * s_
    r = +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    bl = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return r, g, bl


def _oklch_to_hex(L: float, C: float, H_deg: float) -> str:
    """Convert OKLCH to sRGB hex with smooth constant-(L, H) chroma gamut clip."""
    L = max(0.0, min(1.0, float(L)))
    C = max(0.0, float(C))
    rad = math.radians(float(H_deg) % 360.0)
    ca, sa = math.cos(rad), math.sin(rad)
    r, g, b = _oklab_to_lin_rgb(L, C * ca, C * sa)
    if not (-1e-4 <= r <= 1.0001 and -1e-4 <= g <= 1.0001 and -1e-4 <= b <= 1.0001):
        lo, hi = 0.0, C
        for _ in range(14):
            mid = 0.5 * (lo + hi)
            tr, tg, tb = _oklab_to_lin_rgb(L, mid * ca, mid * sa)
            if 0.0 <= tr <= 1.0 and 0.0 <= tg <= 1.0 and 0.0 <= tb <= 1.0:
                lo = mid
            else:
                hi = mid
        r, g, b = _oklab_to_lin_rgb(L, lo * ca, lo * sa)
    sr = round(_lin_srgb(r) * 255)
    sg = round(_lin_srgb(g) * 255)
    sb = round(_lin_srgb(b) * 255)
    return "#%02X%02X%02X" % (sr, sg, sb)


def _hex_to_oklch(c: str) -> tuple:
    r, g, b = [_srgb_lin(v / 255.0) for v in _hex_rgb(c)]
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = l ** (1.0 / 3.0), m ** (1.0 / 3.0), s ** (1.0 / 3.0)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b_ = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    C = math.hypot(a, b_)
    H = math.degrees(math.atan2(b_, a)) % 360.0
    return L, C, H


# R14 OKLCH Luminous Pastel-Vivid Envelopes (aligned with Case-3 measured DNA:
# #E5A8EF -> #B296E0 -> #7679BD -> #61ACDD -> #92F0DC -> #AAFDCC).
_CHROMA_OKLCH_PATHS: Dict[str, Dict[str, list]] = {
    "cherry": {
        "hues": [42, 31, 20, 9, 358, 347, 336, 324],
        "Ls":   [0.92, 0.87, 0.82, 0.78, 0.76, 0.79, 0.85, 0.90],
        "Cs":   [0.068, 0.102, 0.128, 0.145, 0.148, 0.136, 0.118, 0.095],
    },
    "sky": {
        "hues": [176, 190, 204, 218, 232, 246, 260, 274],
        "Ls":   [0.93, 0.89, 0.85, 0.82, 0.81, 0.84, 0.88, 0.92],
        "Cs":   [0.068, 0.086, 0.094, 0.096, 0.094, 0.090, 0.086, 0.080],
    },
    "mint": {
        "hues": [118, 130, 142, 154, 166, 178, 190, 204],
        "Ls":   [0.92, 0.87, 0.83, 0.79, 0.78, 0.81, 0.86, 0.91],
        "Cs":   [0.066, 0.098, 0.122, 0.138, 0.140, 0.128, 0.112, 0.092],
    },
    "retro": {
        "hues": [80, 68, 56, 44, 32, 20, 8, 356],
        "Ls":   [0.92, 0.87, 0.82, 0.78, 0.76, 0.79, 0.84, 0.89],
        "Cs":   [0.072, 0.105, 0.130, 0.144, 0.146, 0.136, 0.118, 0.096],
    },
    "starry": {
        "hues": [320, 298, 276, 254, 232, 210, 188, 166],
        "Ls":   [0.91, 0.85, 0.80, 0.79, 0.81, 0.85, 0.90, 0.93],
        "Cs":   [0.088, 0.094, 0.092, 0.088, 0.088, 0.092, 0.094, 0.088],
    },
    "auto": {
        "hues": [42, 31, 20, 9, 358, 347, 336, 324],
        "Ls":   [0.92, 0.87, 0.82, 0.78, 0.76, 0.79, 0.85, 0.90],
        "Cs":   [0.068, 0.102, 0.128, 0.145, 0.148, 0.136, 0.118, 0.095],
    },
}

_CHROMA_CASE3_PATHS = _CHROMA_OKLCH_PATHS
_CHROMA_ANCHOR_IDX = {"cherry": 4, "sky": 3, "mint": 4, "retro": 4,
                      "starry": 0, "auto": 4}


def _family_anchor_hue(family: str, p: Dict[str, str]) -> float:
    """Theme OKLCH hue that the family path should (softly) align to."""
    def h(k: str) -> float:
        return _hex_to_oklch(p.get(k) or "#FFFFFF")[2]
    pr, ac = h("primary"), h("accent")
    if family == "mint":
        if 115.0 <= ac <= 215.0:
            return ac
        lf = h("leaf")
        if 115.0 <= lf <= 215.0:
            return lf
        return pr
    if family == "sky":
        for c in (pr, ac, h("secondary")):
            if 185.0 <= c <= 265.0:
                return c
        return pr
    return pr


def _case3_path_tokens(family: str, anchor_hue: Optional[float] = None) -> list:
    """Build the 8 canonical R14 OKLCH pastel-vivid stop colours for a chroma family."""
    spec = _CHROMA_OKLCH_PATHS.get(family) or _CHROMA_OKLCH_PATHS["auto"]
    hues = list(spec["hues"])
    if anchor_hue is not None and family != "starry":
        idx = _CHROMA_ANCHOR_IDX.get(family, 4)
        delta = _hue_step(hues[idx], float(anchor_hue) % 360.0)
        if abs(delta) > 45.0:
            hues = [(h + delta) % 360.0 for h in hues]
    cols = []
    for L, C, h in zip(spec["Ls"], spec["Cs"], hues):
        cols.append(_oklch_to_hex(L, C, h))
    return cols


def _chroma_hue_span(colors) -> float:
    """Circular hue span (deg) covered by saturated colours (chroma >= 14)."""
    hues: List[float] = []
    for c in colors:
        try:
            if _acg_color is not None:
                m = _acg_color.color_metrics(c)
                if float(m["chroma"]) >= 14.0:
                    hues.append(float(m["hue"]))
            else:
                r, g, b = [v / 255.0 for v in _hex_rgb(c)]
                h, s, v = colorsys.rgb_to_hsv(r, g, b)
                if s * v >= 0.18:
                    hues.append(h * 360.0)
        except Exception:
            continue
    if len(hues) < 2:
        return 0.0
    hues.sort()
    gaps = [(hues[(i + 1) % len(hues)] - hues[i]) % 360.0 for i in range(len(hues))]
    return 360.0 - max(gaps)


def _chroma_family(style: str, p: Dict[str, str]) -> str:
    pr = p.get("primary", "#FF6F95")
    ac = p.get("accent", "#E8315B")
    sec = p.get("secondary", "#FFD6E1")
    bg = p.get("bg", "#FFFFFF")
    try:
        hp, ha, hs = _hue_deg(pr), _hue_deg(ac), _hue_deg(sec)
    except Exception:
        return "auto"
    try:
        dark_bg = _relative_luminance(bg) < 0.22
    except Exception:
        dark_bg = False
    if dark_bg or 228.0 <= hp <= 306.0:
        return "starry"
    if ((hp >= 300.0 or hp <= 10.0) and 130.0 <= ha <= 200.0
            and (hs >= 300.0 or hs <= 15.0) and _lab_l(pr) >= 62.0):
        return "mint"      # light pink + teal accent (pccs_peach_mint family)
    if 185.0 <= hp <= 228.0:
        return "sky"
    if 85.0 <= hp <= 185.0:
        return "mint"
    if 8.0 <= hp <= 85.0:
        return "retro"
    if hp >= 300.0 or hp <= 10.0:
        return "cherry"
    return "auto"


def _chroma_tokens(style: str, p: Dict[str, str]) -> Dict[str, str]:
    """R13 case-3 luminous analogous chroma tokens.

    ONE monotonic hue journey per family (16-18 deg per stop, never across the
    sRGB gray line): hue-tinted luminous highlight -> vivid upper -> saturated
    core -> clear adjacent-hue bottom reflection. No white-mixing lift is used,
    so the core keeps HSV S >= 0.84 and every stop stays chromatic.
    """
    p = _ensure_art_tokens(p)
    fam = _chroma_family(style, p)
    pr = p.get("primary", "#FF6F95")
    gold = p.get("gold", "#F4C56B")
    cream = p.get("cream", "#FEF9F1")
    path = _case3_path_tokens(fam, _family_anchor_hue(fam, p))
    warm, warm2, upper, mid, mid2, lower, cool, cool2 = path
    # Ice = pale tint of the path's cool end (S 0.22, V 1.0), never neutral white.
    ice = _hsv_hex(_hsv_of(cool2)[0], 0.22, 1.0)
    glint = gold if fam in ("cherry", "mint", "retro") else ice
    tok = {"family": fam, "warm": warm, "warm2": warm2, "upper": upper,
           "mid": mid, "mid2": mid2, "lower": lower, "cool": cool,
           "cool2": cool2, "ice": ice, "glint": glint, "gold": gold, "cream": cream}
    hues = [_hsv_of(c)[0] for c in path]
    steps = [abs(_hue_step(a, b)) for a, b in zip(hues, hues[1:])]
    sats = [_hsv_of(c)[1] for c in path]
    vals = [_hsv_of(c)[2] for c in path]
    span = _chroma_hue_span(path)
    tok["hue_span"] = f"{span:.1f}"
    tok["hue_step_max"] = f"{max(steps):.1f}"
    tok["hue_step_min"] = f"{min(steps):.1f}"
    tok["core_sat_min"] = f"{min(sats[3], sats[4], sats[5]):.3f}"
    tok["core_val_min"] = f"{min(vals[3], vals[4], vals[5]):.3f}"
    tok["highlight_sat"] = f"{sats[0]:.3f}"
    tok["highlight_val"] = f"{vals[0]:.3f}"
    return tok


def _mesh_base_stops(style: str, p: Dict[str, str]) -> list:
    """R13: 8 HSV-computed stops along ONE analogous hue journey.

    Offset 0 is the hue-tinted luminous highlight (S 0.32-0.40, V >= 0.99);
    the core (0.34-0.62) is vivid S >= 0.86; the bottom stop is a clear
    adjacent-hue reflection (S 0.68-0.72), never a white or gray cap.
    """
    p = _ensure_art_tokens(p)
    tok = _chroma_tokens(style, p)
    # Chrome's specular band lives in the separate _vchrome overlay; the face
    # base itself stays a strictly monotonic analogous journey for every style.
    return [(0.00, tok["warm"]), (0.12, tok["warm2"]), (0.26, tok["upper"]),
            (0.40, tok["mid"]), (0.54, tok["mid2"]), (0.68, tok["lower"]),
            (0.84, tok["cool"]), (1.00, tok["cool2"])]


def _mesh_spec(style: str, p: Dict[str, str]) -> list:
    """R13 clean light-stage: 2-3 SAME-ARC luminous blobs only.

    The R12 complementary/cream blobs (opacity 0.34-0.66) alpha-blended into
    dirty pink-gray; R13 keeps a translucent warm top-left halo, a same-family
    cool bottom-right reflection, and (when useful) one pale tinted stage
    light. Nothing crosses to the opposite side of the colour wheel.
    """
    p = _ensure_art_tokens(p)
    tok = _chroma_tokens(style, p)
    warm, cool2, ice = tok["warm"], tok["cool2"], tok["ice"]
    blobs = [
        (0.16, 0.12, 0.52, -24, warm, 0.30),
        (0.84, 0.84, 0.50, 18, cool2, 0.26),
    ]
    if style in ("chrome_sport", "retro_extrude", "pixel_bitmap"):
        blobs.append((0.82, 0.16, 0.30, 12, ice, 0.18))
    return blobs


FACE_TEXTURES = ("auto", "clean", "lattice", "silk", "sparkle")


def _face_texture_norm(value, style: str = "") -> str:
    raw = str(value or "auto").strip().lower()
    if raw not in FACE_TEXTURES:
        raw = "auto"
    if raw == "auto":
        if style == "block_checker":
            return "lattice"
        if style == "chrome_sport":
            return "silk"
        return "clean"
    return raw


def _face_micro_pattern(style: str, p: Dict[str, str], uid: str, bounds: tuple,
                        fs: float, face_texture: str = "auto") -> tuple:
    """R14 purified face micro-texture: zero colored speckle/measles noise."""
    x0, y0, x1, y1 = bounds
    dw, dh = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
    _tok = _chroma_tokens(style, p)
    h1 = _tok["warm"]
    hi = "#FFFFFF"
    s = max(6.0, (fs or dh * 0.5) * 0.085)
    cx0, cy0 = x0 + dw * 0.5, y0 + dh * 0.5
    tex = _face_texture_norm(face_texture, style)
    defs: List[str] = []
    if tex == "lattice":
        c = s * 0.92
        defs.append(
            f'<pattern id="{uid}_micro_pat" width="{c * 2:.2f}" height="{c * 2:.2f}" '
            f'patternUnits="userSpaceOnUse" patternTransform="rotate(-4.2 {cx0:.2f} {cy0:.2f})">'
            f'<rect x="0" y="0" width="{c:.2f}" height="{c * 2:.2f}" fill="{h1}" opacity="0.48"/>'
            f'<rect x="0" y="0" width="{c * 2:.2f}" height="{c:.2f}" fill="{h1}" opacity="0.48"/>'
            f'<rect x="{c:.2f}" y="{c:.2f}" width="{c:.2f}" height="{c:.2f}" fill="none" '
            f'stroke="{hi}" stroke-width="{max(0.7, c * 0.08):.2f}" opacity="0.65"/></pattern>')
        kind, op = "micro-check-lattice", 0.10
    elif tex == "silk":
        defs.append(
            f'<pattern id="{uid}_micro_pat" width="{s:.2f}" height="{s * 0.65:.2f}" '
            f'patternUnits="userSpaceOnUse" patternTransform="rotate(-18 {cx0:.2f} {cy0:.2f})">'
            f'<rect x="0" y="0" width="{s:.2f}" height="{max(0.7, s * 0.07):.2f}" fill="{hi}" opacity="0.82"/>'
            f'<rect x="{s * 0.28:.2f}" y="{s * 0.32:.2f}" width="{s * 0.44:.2f}" '
            f'height="{max(0.55, s * 0.045):.2f}" fill="{h1}" opacity="0.55"/></pattern>')
        kind, op = "refraction-silk", 0.11
    elif tex == "sparkle":
        sp = s * 2.4
        defs.append(
            f'<pattern id="{uid}_micro_pat" width="{sp:.2f}" height="{sp:.2f}" '
            f'patternUnits="userSpaceOnUse" patternTransform="rotate(-18 {cx0:.2f} {cy0:.2f})">'
            f'<path d="{_sparkle_path(sp * 0.35, sp * 0.35, s * 0.18)}" fill="{hi}" opacity="0.9"/>'
            f'<path d="{_sparkle_path(sp * 0.80, sp * 0.78, s * 0.11)}" fill="{hi}" opacity="0.7"/></pattern>')
        kind, op = "pure-sparkle-glint", 0.12
    else:
        sp = s * 2.2
        defs.append(
            f'<pattern id="{uid}_micro_pat" width="{sp:.2f}" height="{sp:.2f}" '
            f'patternUnits="userSpaceOnUse" patternTransform="rotate(-22 {cx0:.2f} {cy0:.2f})">'
            f'<rect x="0" y="0" width="{sp:.2f}" height="{max(0.6, s * 0.06):.2f}" '
            f'fill="{hi}" opacity="0.42"/></pattern>')
        kind, op = "clean-glass-sheen", 0.07
    overlay = (f'<g data-layer="face-microtexture" data-micro-pattern="{kind}" '
               f'data-face-texture="{tex}" data-micro-opacity="{op:.2f}" opacity="{op:.2f}">'
               f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{dw:.1f}" height="{dh:.1f}" '
               f'fill="url(#{uid}_micro_pat)"/></g>')
    return defs, overlay


def _mesh_defs_overlay(uid: str, bounds: tuple, items: List[dict], p: Dict[str, str], style: str,
                       clip_id: str, fs: float = 0.0, face_texture: str = "auto") -> tuple:
    x0, y0, x1, y1 = _expand_bounds(bounds, 4000, 4000, 0.12)
    dw, dh = x1 - x0, y1 - y0
    tok = _chroma_tokens(style, p)
    base_stops = _mesh_base_stops(style, p)
    blobs = _mesh_spec(style, p)
    span = _chroma_hue_span([c for _o, c in base_stops] + [b[4] for b in blobs])
    defs = [_linear_gradient(f"{uid}_base", base_stops, x1="0%", y1="0%", x2="100%", y2="100%")]
    for i, (fx, fy, fr, rot, col, op) in enumerate(blobs):
        cx, cy = x0 + dw * fx, y0 + dh * fy
        r = max(dw, dh) * fr
        gid = f"{uid}_m{i + 1}"
        defs.append(
            f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" cx="{cx:.2f}" cy="{cy:.2f}" r="{r:.2f}" '
            f'gradientTransform="rotate({rot} {cx:.2f} {cy:.2f})">'
            f'<stop offset="0%" stop-color="{col}" stop-opacity="{op:.2f}"/>'
            f'<stop offset="48%" stop-color="{col}" stop-opacity="{op * 0.48:.2f}"/>'
            f'<stop offset="100%" stop-color="{col}" stop-opacity="0"/></radialGradient>')
    # R13 case-3 luminous gloss: same-arc halo only, no complementary wash.
    defs.append(_linear_gradient(f"{uid}_chroma_end", [
        (0.00, tok["warm"], 0.30), (0.20, tok["warm2"], 0.10), (0.40, tok["warm"], 0.0),
        (0.55, tok["ice"], 0.24), (0.66, tok["ice"], 0.0),
        (0.84, tok["lower"], 0.10), (0.94, tok["cool2"], 0.28)],
        x1="8%", y1="0%", x2="92%", y2="100%"))
    parts = [f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{dw:.1f}" height="{dh:.1f}" fill="url(#{uid}_base)"/>']
    if style == "chrome_sport":
        # second dimension: high-key chrome banding travels across every stroke's height
        defs.append(_linear_gradient(f"{uid}_vchrome", [
            (0, tok["warm"]), (0.10, tok["warm2"]), (0.22, tok["upper"]), (0.32, tok["mid"]),
            (0.42, tok["mid2"]), (0.50, tok["ice"]), (0.58, tok["mid2"]),
            (0.66, tok["lower"]), (0.78, tok["cool"]), (0.90, tok["cool2"]), (1, tok["ice"])],
            x1="0%", y1="0%", x2="0%", y2="100%"))
        for it in items:
            d, _clean = _item_path_d(it)
            parts.append(f'<path d="{d}" transform="{it["tf"]}" fill="url(#{uid}_vchrome)" opacity="0.60"/>')
    blob_op = 0.50 if style == "chrome_sport" else 1.0
    for i, (fx, fy, fr, rot, col, op) in enumerate(blobs):
        if blob_op != 1.0:
            parts.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{dw:.1f}" height="{dh:.1f}" '
                         f'fill="url(#{uid}_m{i + 1})" opacity="{blob_op:.2f}"/>')
        else:
            parts.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{dw:.1f}" height="{dh:.1f}" '
                         f'fill="url(#{uid}_m{i + 1})"/>')
    parts.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{dw:.1f}" height="{dh:.1f}" '
                 f'fill="url(#{uid}_chroma_end)" data-face-chroma-break="case3-luminous-analogous" '
                 f'data-chroma-family="{tok["family"]}" data-chroma-hue-span="{span:.1f}" '
                 f'data-chroma-step-min="{tok["hue_step_min"]}" data-chroma-step-max="{tok["hue_step_max"]}" '
                 f'data-chroma-core-sat-min="{tok["core_sat_min"]}" '
                 f'data-chroma-highlight-sat="{tok["highlight_sat"]}" '
                 f'data-chroma-highlight-val="{tok["highlight_val"]}" '
                 f'data-chroma-warm="{tok["warm"]}" data-chroma-mid="{tok["mid"]}" '
                 f'data-chroma-cool="{tok["cool"]}"/>')
    # per-character hue drift across the warm/cool break pair
    tint_hues = [0.0, 18.0, -16.0, 30.0, -26.0, 12.0]
    for it in items:
        d, _clean = _item_path_d(it)
        idx = int(it.get("index", 0))
        base_tint = tok["warm"] if idx % 2 == 0 else tok["cool"]
        tint = _hue_shift_hex(base_tint, tint_hues[idx % len(tint_hues)])
        ch = html.escape(it["ch"], quote=True)
        parts.append(f'<path d="{d}" transform="{it["tf"]}" fill="{tint}" opacity="{0.06 + 0.015 * (idx % 3):.3f}" '
                     f'data-char="{ch}" data-index="{idx}"/>')
    overlay = (f'<g clip-path="url(#{clip_id})" data-layer="mesh_gradient" '
               f'data-color-space="oklch-luminous-pastel" '
               f'data-face-chroma-break="case3-luminous-analogous" data-chroma-family="{tok["family"]}" '
               f'data-chroma-hue-span="{span:.1f}" data-chroma-step-min="{tok["hue_step_min"]}" '
               f'data-chroma-step-max="{tok["hue_step_max"]}" '
               f'data-chroma-core-sat-min="{tok["core_sat_min"]}" '
               f'data-chroma-highlight-sat="{tok["highlight_sat"]}" '
               f'data-chroma-highlight-val="{tok["highlight_val"]}" data-chroma-warm="{tok["warm"]}" '
               f'data-chroma-mid="{tok["mid"]}" data-chroma-cool="{tok["cool"]}">'
               + "".join(parts) + "</g>")
    micro_defs, micro_svg = _face_micro_pattern(style, p, uid, (x0, y0, x1, y1), fs, face_texture=face_texture)
    micro_wrap = f'<g clip-path="url(#{clip_id})">{micro_svg}</g>'
    return defs, overlay, micro_defs, micro_wrap


def _bevel_filter(uid: str, fs: float, bounds: tuple, kind: str = "candy", seed: int = 7) -> str:
    """V4 high-key additive gloss filter: never multiplies/darkens the face.

    feDiffuseLighting is thresholded into a pure highlight mask, then added with k2=1
    (preserve SourceGraphic) + k3>0.  No k1/k2=0 multiplicative darkening exists.
    """
    x0, y0, x1, y1 = bounds
    dw, dh = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
    presets = {
        "chrome": dict(blur=0.014, surf=0.034, spec_c=0.95, spec_e=42.0, erode=0.010,
                       disp=0.016, frac=(0.32, 0.10), light="#FFFFFF", s_amt=2.0, add_diff=0.05, add_spec=0.12),
        "script": dict(blur=0.011, surf=0.020, spec_c=0.34, spec_e=26.0, erode=0.011,
                       disp=0.008, frac=(0.30, 0.12), light="#FFFFFF", s_amt=1.5, add_diff=0.16, add_spec=0.34),
        "candy": dict(blur=0.016, surf=0.028, spec_c=0.52, spec_e=20.0, erode=0.011,
                      disp=0.010, frac=(0.30, 0.14), light="#FFFFFF", s_amt=1.7, add_diff=0.20, add_spec=0.46),
        "paper": dict(blur=0.015, surf=0.022, spec_c=0.40, spec_e=12.0, erode=0.010,
                      disp=0.008, frac=(0.32, 0.14), light="#FFFFFF", s_amt=1.5, add_diff=0.16, add_spec=0.36),
        "flat": dict(blur=0.014, surf=0.018, spec_c=0.30, spec_e=10.0, erode=0.008,
                     disp=0.006, frac=(0.32, 0.14), light="#FFFFFF", s_amt=1.4, add_diff=0.14, add_spec=0.30),
    }
    c = presets.get(kind, presets["candy"])
    blur = max(0.6, fs * c["blur"])
    surf = max(0.8, fs * c["surf"])
    erode = max(0.5, fs * c["erode"])
    disp = max(0.5, fs * c["disp"])
    lx = x0 + dw * c["frac"][0]
    ly = y0 + dh * c["frac"][1]
    lz = max(40.0, fs * 0.55)
    s = c["s_amt"]
    off = -0.42 * (s - 1)
    return (
        f'<filter id="{uid}_df" data-df-kind="{kind}" data-lighting="additive-highlight-only" '
        f'x="-12%" y="-24%" width="124%" height="148%" color-interpolation-filters="sRGB">'
        f'<feGaussianBlur in="SourceAlpha" stdDeviation="{blur:.2f}" result="df_blur"/>'
        f'<feDiffuseLighting in="df_blur" surfaceScale="{surf:.2f}" diffuseConstant="1.0" '
        f'lighting-color="#FFFFFF" result="df_diff"><feDistantLight azimuth="225" elevation="58"/></feDiffuseLighting>'
        f'<feColorMatrix in="df_diff" type="matrix" '
        f'values="0.90 0 0 0 -0.42  0.90 0 0 0 -0.42  0.90 0 0 0 -0.42  0 0 0 0 1" result="df_diff_hi"/>'
        f'<feSpecularLighting in="df_blur" surfaceScale="{surf:.2f}" specularConstant="{c["spec_c"]:.2f}" '
        f'specularExponent="{c["spec_e"]:.1f}" lighting-color="{c["light"]}" result="df_spec">'
        f'<fePointLight x="{lx:.1f}" y="{ly:.1f}" z="{lz:.1f}"/></feSpecularLighting>'
        f'<feColorMatrix in="df_spec" type="matrix" '
        f'values="{s:.2f} 0 0 0 {off:.2f}  {s:.2f} 0 0 0 {off:.2f}  {s:.2f} 0 0 0 {off:.2f}  0 0 0 1 0" '
        f'result="df_spec_cm"/>'
        f'<feComponentTransfer in="df_spec_cm" result="df_spec_s">'
        f'<feFuncR type="table" tableValues="0 0.05 0.16 0.40 0.76 1"/>'
        f'<feFuncG type="table" tableValues="0 0.05 0.16 0.40 0.76 1"/>'
        f'<feFuncB type="table" tableValues="0 0.05 0.16 0.40 0.76 1"/>'
        f'<feFuncA type="linear" slope="1"/>'
        f'</feComponentTransfer>'
        f'<feMorphology in="SourceAlpha" operator="erode" radius="{erode:.2f}" result="df_erode"/>'
        f'<feComposite in="df_spec_s" in2="df_erode" operator="in" result="df_ridge"/>'
        f'<feTurbulence type="fractalNoise" baseFrequency="0.018" numOctaves="1" seed="{seed}" result="df_noise"/>'
        f'<feDisplacementMap in="df_ridge" in2="df_noise" scale="{disp:.2f}" '
        f'xChannelSelector="R" yChannelSelector="G" result="df_ridge_d"/>'
        f'<feComposite in="SourceGraphic" in2="df_diff_hi" operator="arithmetic" '
        f'k1="0" k2="1" k3="{c["add_diff"]:.2f}" k4="0" result="df_lit"/>'
        f'<feComposite in="df_lit" in2="df_ridge_d" operator="arithmetic" '
        f'k1="0" k2="1" k3="{c["add_spec"]:.2f}" k4="0" result="df_sum"/>'
        f'<feComposite in="df_sum" in2="SourceAlpha" operator="in" result="df_out"/>'
        f'</filter>'
    )


def _smooth_closed_path(pts: List[tuple], tension: float = 0.5) -> str:
    n = len(pts)
    if n < 3:
        return ""
    d = [f"M{pts[0][0]:.2f} {pts[0][1]:.2f}"]
    for i in range(n):
        p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) * tension / 3.0, p1[1] + (p2[1] - p0[1]) * tension / 3.0)
        c2 = (p2[0] - (p3[0] - p1[0]) * tension / 3.0, p2[1] - (p3[1] - p1[1]) * tension / 3.0)
        d.append(f"C{c1[0]:.2f} {c1[1]:.2f} {c2[0]:.2f} {c2[1]:.2f} {p2[0]:.2f} {p2[1]:.2f}")
    d.append("Z")
    return "".join(d)


def _spindle_line_d(x0: float, y0: float, x1: float, y1: float, w: float) -> str:
    """Closed spindle (0px tapered tips) along a straight segment — never a blunt line."""
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * w, dx / ln * w
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    return (f"M{x0:.2f},{y0:.2f} Q{mx + nx:.2f},{my + ny:.2f} {x1:.2f},{y1:.2f} "
            f"Q{mx - nx:.2f},{my - ny:.2f} {x0:.2f},{y0:.2f} Z")


def _cubic_pt(p0, p1, p2, p3, t: float) -> tuple:
    u = 1.0 - t
    return (u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
            u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1])


def _tapered_bezier_band_d(p0, p1, p2, p3, max_half: float, samples: int = 24,
                           power: float = 0.72) -> str:
    """Closed ribbon band along cubic bezier whose half-width tapers to 0 at both tips."""
    left, right = [], []
    for i in range(samples + 1):
        t = i / samples
        x, y = _cubic_pt(p0, p1, p2, p3, t)
        u = 1.0 - t
        dx = 3 * u * u * (p1[0] - p0[0]) + 6 * u * t * (p2[0] - p1[0]) + 3 * t * t * (p3[0] - p2[0])
        dy = 3 * u * u * (p1[1] - p0[1]) + 6 * u * t * (p2[1] - p1[1]) + 3 * t * t * (p3[1] - p2[1])
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        hw = max_half * (math.sin(math.pi * t) ** power)
        left.append((x + nx * hw, y + ny * hw))
        right.append((x - nx * hw, y - ny * hw))
    pts = left + right[::-1]
    return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z"


def _tapered_arc_d(cx: float, cy: float, r: float, a0: float, a1: float, thick: float,
                   samples: int = 18, power: float = 0.7) -> str:
    """Closed tapered crescent along a circular arc (0px tips, used for specular rims)."""
    left, right = [], []
    for i in range(samples + 1):
        t = i / samples
        a = a0 + (a1 - a0) * t
        hw = thick * (math.sin(math.pi * t) ** power)
        ca, sa = math.cos(a), math.sin(a)
        left.append((cx + ca * (r + hw), cy + sa * (r + hw)))
        right.append((cx + ca * (r - hw), cy + sa * (r - hw)))
    pts = left + right[::-1]
    return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z"


def _bezier_dashes_d(p0, p1, p2, p3, n_dashes: int, half_w: float, duty: float = 0.56,
                     samples: int = 8) -> str:
    """Compound path of closed tapered spindle dashes along a cubic bezier."""
    out = []
    step = 1.0 / max(n_dashes, 1)
    for k in range(n_dashes):
        t0 = k * step
        t1 = t0 + step * duty
        da, db = [], []
        for i in range(samples + 1):
            t = t0 + (t1 - t0) * i / samples
            x, y = _cubic_pt(p0, p1, p2, p3, t)
            u = 1.0 - t
            dx = 3 * u * u * (p1[0] - p0[0]) + 6 * u * t * (p2[0] - p1[0]) + 3 * t * t * (p3[0] - p2[0])
            dy = 3 * u * u * (p1[1] - p0[1]) + 6 * u * t * (p2[1] - p1[1]) + 3 * t * t * (p3[1] - p2[1])
            ln = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / ln, dx / ln
            hw = half_w * (math.sin(math.pi * i / samples) ** 0.65)
            da.append((x + nx * hw, y + ny * hw))
            db.append((x - nx * hw, y - ny * hw))
        pts = da + db[::-1]
        out.append("M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z")
    return " ".join(out)


def _bg_sticker(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    defs: List[str] = []
    x0, x1 = w * 0.035, w * 0.965
    yL, bh, arch = h * 0.285, h * 0.40, h * 0.095
    d = (f"M{x0:.1f},{yL:.1f} C{x0 + 0.26 * w:.1f},{yL - arch * 1.65:.1f} "
         f"{x0 + 0.74 * w:.1f},{yL - arch * 1.65:.1f} {x1:.1f},{yL:.1f} "
         f"L{x1 - 0.028 * w:.1f},{yL + bh * 0.52:.1f} L{x1:.1f},{yL + bh:.1f} "
         f"C{x0 + 0.74 * w:.1f},{yL + bh - arch * 1.45:.1f} {x0 + 0.26 * w:.1f},{yL + bh - arch * 1.45:.1f} "
         f"{x0:.1f},{yL + bh:.1f} L{x0 + 0.028 * w:.1f},{yL + bh * 0.52:.1f} Z")
    hi = (f"M{x0 + 0.05 * w:.1f},{yL + bh * 0.20:.1f} C{x0 + 0.30 * w:.1f},{yL + bh * 0.20 - arch * 1.45:.1f} "
          f"{x0 + 0.70 * w:.1f},{yL + bh * 0.20 - arch * 1.45:.1f} {x1 - 0.05 * w:.1f},{yL + bh * 0.20:.1f} "
          f"C{x0 + 0.70 * w:.1f},{yL + bh * 0.20 - arch * 1.45 + bh * 0.075:.1f} "
          f"{x0 + 0.30 * w:.1f},{yL + bh * 0.20 - arch * 1.45 + bh * 0.075:.1f} "
          f"{x0 + 0.05 * w:.1f},{yL + bh * 0.20 + bh * 0.075:.1f} Z")
    # V5 iron law 1: stitches are closed tapered spindle dashes (no open dashed stroke)
    st_p0 = (x0 + 0.06 * w, yL + bh * 0.84)
    st_c1 = (x0 + 0.30 * w, yL + bh * 0.84 - arch * 1.40)
    st_c2 = (x0 + 0.70 * w, yL + bh * 0.84 - arch * 1.40)
    st_p1 = (x1 - 0.06 * w, yL + bh * 0.84)
    stitch_d = _bezier_dashes_d(st_p0, st_c1, st_c2, st_p1, 18, max(1.15, h * 0.0032), 0.56)
    if outline:
        svg = (f'<g data-layer="bg" data-bg="ribbon" data-ab-id="{uid}_bg_ribbon">'
               f'<path d="{d}" fill="#FFFFFF" stroke="#111111" stroke-width="3"/>'
               f'<path d="{stitch_d}" fill="#111111"/>'
               f'</g>')
        return defs, svg
    defs.append(_linear_gradient(f"{uid}_bg_rib", [(0, "#FFFDF8"), (0.42, p["highlight"]),
                                                   (0.78, p["cream"]), (1, p["secondary"])],
                                 x1="0%", y1="0%", x2="100%", y2="100%"))
    defs.append(f'<filter id="{uid}_bg_soft" x="-10%" y="-20%" width="120%" height="150%">'
                f'<feGaussianBlur stdDeviation="{max(3.0, h * 0.012):.1f}"/></filter>')
    defs.append(_radial_gradient(f"{uid}_bg_pearl", [(0, "#FFFFFF"), (0.44, p["highlight"]),
                                                     (0.82, p["secondary"]), (1, p["accent"])],
                                 cx="34%", cy="28%", r="78%"))
    pearls = []
    for k in range(4):
        px = x0 + 0.035 * w + k * h * 0.075
        py = yL + bh * 0.52 + (arch * 0.55 if k < 2 else 0)
        pearls.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{h * 0.024:.1f}" fill="{p["shadow"]}" '
                      f'opacity="0.22" filter="url(#{uid}_bg_soft)"/>'
                      f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{h * 0.024:.1f}" fill="url(#{uid}_bg_pearl)" '
                      f'stroke="{_darken_same_hue(p["accent"], 0.22)}" stroke-width="0.7" '
                      f'stroke-opacity="0.45" data-deco="pearl"/>'
                      f'<circle cx="{px - h * 0.007:.1f}" cy="{py - h * 0.008:.1f}" r="{h * 0.008:.1f}" '
                      f'fill="#FFFFFF" opacity="0.92" data-crystal="true"/>')
    svg = (f'<g data-layer="bg" data-bg="ribbon" data-ab-id="{uid}_bg_ribbon">'
           f'<path d="{d}" transform="translate(0,{h * 0.022:.1f})" fill="{p["shadow"]}" opacity="0.18" '
           f'filter="url(#{uid}_bg_soft)"/>'
           f'<path d="{d}" fill="url(#{uid}_bg_rib)"/>'
           f'<path d="{d}" fill="none" stroke="{p["accent"]}" stroke-width="{max(2.0, h * 0.006):.1f}" opacity="0.75"/>'
           f'<path d="{hi}" fill="#FFFFFF" opacity="0.42"/>'
           f'<path d="{stitch_d}" fill="#FFFFFF" opacity="0.82"/>'
           f'{"".join(pearls)}'
           f'</g>')
    return defs, svg


def _bg_bubble(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    defs: List[str] = []
    cx, cy = w * 0.5, h * 0.47
    rx, ry = w * 0.43, h * 0.33
    pts = []
    n = 26
    for i in range(n):
        a = 2 * math.pi * i / n
        lump = 1.0 + 0.075 * math.sin(a * 6 + 0.6) + 0.035 * math.cos(a * 3 + 0.2)
        pts.append((cx + math.cos(a) * rx * lump, cy + math.sin(a) * ry * lump))
    cloud = _smooth_closed_path(pts, 0.55)
    inner_pts = [(cx + (x - cx) * 0.88, cy + (y - cy) * 0.84) for x, y in pts]
    inner_d = _smooth_closed_path(inner_pts, 0.55)
    if outline:
        svg = (f'<g data-layer="bg" data-bg="cloud" data-ab-id="{uid}_bg_cloud">'
               f'<path d="{cloud}" fill="#FFFFFF" stroke="#111111" stroke-width="3"/>'
               f'<path d="{inner_d}" fill="none" stroke="#111111" stroke-width="2" stroke-dasharray="6 6"/>'
               f'</g>')
        return defs, svg
    defs.append(_linear_gradient(f"{uid}_bg_cloud", [(0, "#FFFFFF"), (0.52, p["cream"]), (1, p["secondary"])],
                                 x1="0%", y1="0%", x2="0%", y2="100%"))
    defs.append(f'<filter id="{uid}_bg_soft" x="-12%" y="-18%" width="124%" height="140%">'
                f'<feGaussianBlur stdDeviation="{max(4.0, h * 0.018):.1f}"/></filter>')
    dots = []
    drng = random.Random(77)
    for i in range(7):
        ang = drng.uniform(0, 2 * math.pi)
        rr = drng.uniform(0.96, 1.08)
        dx = cx + math.cos(ang) * rx * rr
        dy = cy + math.sin(ang) * ry * rr
        col = [p["primary"], p["accent"], p["leaf"], p["secondary"]][i % 4]
        rr2 = h * drng.uniform(0.018, 0.032)
        dots.append(f'<circle cx="{dx:.1f}" cy="{dy:.1f}" r="{rr2:.1f}" fill="{col}" opacity="0.72"/>'
                    f'<circle cx="{dx - rr2 * 0.3:.1f}" cy="{dy - rr2 * 0.32:.1f}" r="{rr2 * 0.32:.1f}" '
                    f'fill="#FFFFFF" opacity="0.85"/>')
    svg = (f'<g data-layer="bg" data-bg="cloud" data-ab-id="{uid}_bg_cloud">'
           f'<path d="{cloud}" transform="translate(0,{h * 0.025:.1f})" fill="{p["shadow"]}" opacity="0.16" '
           f'filter="url(#{uid}_bg_soft)"/>'
           f'<path d="{cloud}" fill="url(#{uid}_bg_cloud)" stroke="{p["primary"]}" '
           f'stroke-width="{max(3.0, h * 0.012):.1f}" stroke-linejoin="round"/>'
           f'<path d="{inner_d}" fill="none" stroke="{p["accent"]}" stroke-width="{max(1.8, h * 0.005):.1f}" '
           f'stroke-dasharray="9 8" opacity="0.62"/>'
           f'{"".join(dots)}</g>')
    return defs, svg


def _bg_block(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    defs: List[str] = []
    x0, y0, bw, bh = w * 0.05, h * 0.14, w * 0.90, h * 0.72
    rot = -4.2
    if outline:
        svg = (f'<g data-layer="bg" data-bg="ticket_strip" data-ab-id="{uid}_bg_strip" '
               f'transform="rotate({rot} {w / 2:.1f} {h / 2:.1f})">'
               f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="12" '
               f'fill="#FFFFFF" stroke="#111111" stroke-width="3"/>'
               f'<rect x="{x0 + 12:.1f}" y="{y0 + 12:.1f}" width="{bw - 24:.1f}" height="{bh - 24:.1f}" rx="8" '
               f'fill="none" stroke="#111111" stroke-width="2" stroke-dasharray="8 6"/>'
               f'</g>')
        return defs, svg
    cell = max(14.0, h * 0.075)
    defs.append(f'<pattern id="{uid}_bg_gingham" width="{cell * 2:.2f}" height="{cell * 2:.2f}" '
                f'patternUnits="userSpaceOnUse" patternTransform="rotate({rot} {w / 2:.1f} {h / 2:.1f})">'
                f'<rect width="{cell * 2:.2f}" height="{cell * 2:.2f}" fill="{p["cream"]}"/>'
                f'<rect x="0" y="0" width="{cell:.2f}" height="{cell * 2:.2f}" fill="{p["primary"]}" opacity="0.42"/>'
                f'<rect x="0" y="0" width="{cell * 2:.2f}" height="{cell:.2f}" fill="{p["primary"]}" opacity="0.42"/>'
                f'</pattern>')
    cell2 = max(9.0, h * 0.032)
    defs.append(f'<pattern id="{uid}_bg_halftone" width="{cell2:.2f}" height="{cell2:.2f}" '
                f'patternUnits="userSpaceOnUse" patternTransform="rotate(24)">'
                f'<circle cx="{cell2 * 0.5:.2f}" cy="{cell2 * 0.5:.2f}" r="{cell2 * 0.24:.2f}" '
                f'fill="{p["accent"]}" opacity="0.36"/></pattern>')
    defs.append(f'<linearGradient id="{uid}_bg_hfade" x1="0%" y1="0%" x2="0%" y2="100%">'
                f'<stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>'
                f'<stop offset="55%" stop-color="#FFFFFF" stop-opacity="1"/>'
                f'<stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient>')
    defs.append(f'<mask id="{uid}_bg_hmask"><rect x="0" y="0" width="{w}" height="{h}" '
                f'fill="url(#{uid}_bg_hfade)"/></mask>')
    defs.append(f'<filter id="{uid}_bg_soft" x="-10%" y="-20%" width="120%" height="150%">'
                f'<feGaussianBlur stdDeviation="{max(4.0, h * 0.014):.1f}"/></filter>')
    svg = (f'<g data-layer="bg" data-bg="ticket_strip" data-ab-id="{uid}_bg_strip" '
           f'transform="rotate({rot} {w / 2:.1f} {h / 2:.1f})">'
           f'<rect x="{x0 + 4:.1f}" y="{y0 + 7:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="14" '
           f'fill="{p["shadow"]}" opacity="0.18" filter="url(#{uid}_bg_soft)"/>'
           f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="14" '
           f'fill="url(#{uid}_bg_gingham)"/>'
           f'<g mask="url(#{uid}_bg_hmask)"><rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" '
           f'height="{bh:.1f}" fill="url(#{uid}_bg_halftone)"/></g>'
           f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="14" '
           f'fill="none" stroke="{p["ink"]}" stroke-width="{max(2.4, h * 0.008):.1f}"/>'
           f'<rect x="{x0 + 11:.1f}" y="{y0 + 11:.1f}" width="{bw - 22:.1f}" height="{bh - 22:.1f}" rx="9" '
           f'fill="none" stroke="{p["accent"]}" stroke-width="{max(1.6, h * 0.0045):.1f}" stroke-dasharray="9 7"/>'
           f'</g>')
    return defs, svg


def _bg_chrome(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    defs: List[str] = []
    cx, cy = w * 0.5, h * 0.44
    r1x, r1y, r1a = w * 0.435, h * 0.155, -15.0
    r2x, r2y, r2a = w * 0.40, h * 0.125, 22.0
    if outline:
        rays = "".join(
            f'<path d="{_spindle_line_d(x1, y1, x2, y2, 1.4)}" fill="#111111" opacity="0.8"/>'
            for x1, y1, x2, y2 in [(w * 0.02, h * 0.24, w * 0.30, h * 0.36),
                                   (w * 0.98, h * 0.58, w * 0.70, h * 0.47),
                                   (w * 0.04, h * 0.68, w * 0.28, h * 0.58),
                                   (w * 0.96, h * 0.26, w * 0.72, h * 0.36)])
        svg = (f'<g data-layer="bg" data-bg="orbit_rays" data-ab-id="{uid}_bg_orbit">'
               f'<g fill="none" stroke="#111111" stroke-width="3">'
               f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r1x:.1f}" ry="{r1y:.1f}" '
               f'transform="rotate({r1a} {cx:.1f} {cy:.1f})"/>'
               f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r2x:.1f}" ry="{r2y:.1f}" '
               f'transform="rotate({r2a} {cx:.1f} {cy:.1f})"/></g>{rays}'
               f'<path d="{_sparkle_path(w * 0.16, h * 0.30, h * 0.085)}" fill="#FFFFFF" stroke="#111111" stroke-width="2"/>'
               f'</g>')
        return defs, svg
    defs.append(_linear_gradient(f"{uid}_bg_ring", [(0, "#FFFFFF"), (0.18, p["primary"]), (0.38, p["deep"]),
                                                    (0.55, p["secondary"]), (0.72, "#FFFFFF"), (0.88, p["accent"]),
                                                    (1, p["deep"])], x1="0%", y1="0%", x2="100%", y2="100%"))
    defs.append(_linear_gradient(f"{uid}_bg_ray", [(0, p["secondary"]), (0.55, p["primary"]), (1, p["accent"])],
                                 x1="0%", y1="0%", x2="100%", y2="0%"))
    defs.append(_radial_gradient(f"{uid}_bg_pearl", [(0, "#FFFFFF"), (0.45, p["highlight"]),
                                                     (0.82, p["secondary"]), (1, p["primary"])],
                                 cx="34%", cy="28%", r="78%"))
    defs.append(_radial_gradient(f"{uid}_bg_star_a", [(0, "#FFFFFF"), (0.44, p["highlight"]),
                                                      (1, p["primary"])], cx="38%", cy="30%", r="80%"))
    defs.append(_radial_gradient(f"{uid}_bg_star_b", [(0, "#FFFFFF"), (0.42, p["secondary"]),
                                                      (1, p["accent"])], cx="38%", cy="30%", r="80%"))
    defs.append(f'<filter id="{uid}_bg_soft" x="-10%" y="-40%" width="120%" height="180%">'
                f'<feGaussianBlur stdDeviation="{max(3.0, h * 0.012):.1f}"/></filter>')
    rng = random.Random(41)
    rays = []
    for sx, sy, ex, ey, ww in [(w * -0.02, h * 0.22, w * 0.30, h * 0.36, h * 0.045),
                               (w * -0.02, h * 0.70, w * 0.26, h * 0.58, h * 0.030),
                               (w * 1.02, h * 0.58, w * 0.72, h * 0.47, h * 0.040),
                               (w * 1.02, h * 0.24, w * 0.74, h * 0.36, h * 0.028)]:
        nx, ny = -(ey - sy), (ex - sx)
        ln = (nx * nx + ny * ny) ** 0.5 or 1.0
        nx, ny = nx / ln * ww, ny / ln * ww
        rays.append(f'<path d="M{sx:.1f},{sy:.1f} L{ex:.1f},{ey:.1f} L{ex + nx:.1f},{ey + ny:.1f} '
                    f'L{sx + nx:.1f},{sy + ny:.1f} Z" fill="url(#{uid}_bg_ray)" opacity="0.42"/>')
        rays.append(f'<path d="{_spindle_line_d(sx + nx * 0.5, sy + ny * 0.5, ex + nx * 0.5, ey + ny * 0.5, 1.3)}" '
                    f'fill="#FFFFFF" opacity="0.72"/>')
    ring_svgs = []
    for rx, ry, ang, sw_k, dots in [(r1x, r1y, r1a, 0.050, True), (r2x, r2y, r2a, 0.032, False)]:
        sw = max(4.0, h * sw_k)
        ring_svgs.append(
            f'<g transform="rotate({ang} {cx:.1f} {cy:.1f})">'
            f'<ellipse cx="{cx:.1f}" cy="{cy + h * 0.015:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="none" '
            f'stroke="{p["shadow"]}" stroke-width="{sw:.1f}" opacity="0.20" filter="url(#{uid}_bg_soft)"/>'
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="none" '
            f'stroke="url(#{uid}_bg_ring)" stroke-width="{sw:.1f}"/>'
            f'<ellipse cx="{cx:.1f}" cy="{cy - sw * 0.20:.1f}" rx="{rx * 0.992:.1f}" ry="{ry * 0.96:.1f}" '
            f'fill="none" stroke="#FFFFFF" stroke-width="{max(1.4, sw * 0.16):.1f}" opacity="0.86"/>'
            f'<ellipse cx="{cx:.1f}" cy="{cy + sw * 0.26:.1f}" rx="{rx * 0.995:.1f}" ry="{ry * 0.96:.1f}" '
            f'fill="none" stroke="{p["accent"]}" stroke-width="{max(1.2, sw * 0.12):.1f}" opacity="0.55"/>')
        if dots:
            for k in range(7):
                a = 2 * math.pi * (k / 7.0 + 0.08)
                dx = cx + math.cos(a) * rx
                dy = cy + math.sin(a) * ry
                rr = h * (0.016 if k % 2 else 0.022)
                ring_svgs.append(f'<circle cx="{dx:.1f}" cy="{dy:.1f}" r="{rr:.1f}" '
                                 f'fill="url(#{uid}_bg_pearl)" stroke="{_darken_same_hue(p["secondary"], 0.22)}" '
                                 f'stroke-width="0.7" stroke-opacity="0.45" data-deco="pearl"/>'
                                 f'<circle cx="{dx - rr * 0.3:.1f}" cy="{dy - rr * 0.32:.1f}" r="{rr * 0.32:.1f}" '
                                 f'fill="#FFFFFF" data-crystal="true"/>')
        ring_svgs.append('</g>')
    stars = (f'<path d="{_sparkle_path(w * 0.20, h * 0.31, h * 0.085)}" fill="url(#{uid}_bg_star_a)" '
             f'stroke="{_darken_same_hue(p["primary"], 0.22)}" stroke-width="0.8" stroke-opacity="0.45" '
             f'data-deco="star"/>'
             f'<path d="{_sparkle_path(w * 0.82, h * 0.55, h * 0.070)}" fill="url(#{uid}_bg_star_b)" '
             f'stroke="{_darken_same_hue(p["accent"], 0.22)}" stroke-width="0.8" stroke-opacity="0.45"/>'
             f'<path d="{_sparkle_path(w * 0.66, h * 0.16, h * 0.042)}" fill="url(#{uid}_bg_star_a)" data-deco="star"/>')
    svg = (f'<g data-layer="bg" data-bg="orbit_rays" data-ab-id="{uid}_bg_orbit">'
           f'{"".join(rays)}{"".join(ring_svgs)}{stars}</g>')
    return defs, svg


def _bg_retro(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    defs: List[str] = []
    cx, cy = w * 0.5, h * 0.43
    R = max(w, h) * 1.15
    x0, y0, bw, bh = w * 0.045, h * 0.085, w * 0.91, h * 0.78
    if outline:
        rays = []
        for i in range(14):
            a = 2 * math.pi * i / 14 + 0.11
            rays.append(f'<path d="{_spindle_line_d(cx, cy, cx + math.cos(a) * R, cy + math.sin(a) * R, 1.7)}" '
                        f'fill="#111111" opacity="0.55"/>')
        svg = (f'<g data-layer="bg" data-bg="sunburst" data-ab-id="{uid}_bg_sunburst">'
               f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="16" '
               f'fill="#FFFFFF" stroke="#111111" stroke-width="3"/>'
               f'<clipPath id="{uid}_bg_clip"><rect x="{x0 + 3:.1f}" y="{y0 + 3:.1f}" '
               f'width="{bw - 6:.1f}" height="{bh - 6:.1f}" rx="14"/></clipPath>'
               f'<g clip-path="url(#{uid}_bg_clip)">{"".join(rays)}</g></g>')
        return defs, svg
    defs.append(f'<clipPath id="{uid}_bg_clip"><rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" '
                f'height="{bh:.1f}" rx="16"/></clipPath>')
    defs.append(_radial_gradient(f"{uid}_bg_sun", [(0, "#FFFFFF", 0.95), (0.5, p["cream"], 0.55),
                                                   (1, p["secondary"], 0.2)], cx="50%", cy="46%", r="62%"))
    defs.append(f'<filter id="{uid}_bg_soft" x="-8%" y="-14%" width="116%" height="130%">'
                f'<feGaussianBlur stdDeviation="{max(4.0, h * 0.015):.1f}"/></filter>')
    wedges = []
    n_w = 20
    for i in range(n_w):
        a0 = 2 * math.pi * i / n_w + 0.10
        a1 = a0 + 2 * math.pi / n_w * 0.5
        col = p["secondary"] if i % 2 == 0 else p["cream"]
        wedges.append(f'<path d="M{cx:.1f},{cy:.1f} L{cx + math.cos(a0) * R:.1f},{cy + math.sin(a0) * R:.1f} '
                      f'L{cx + math.cos(a1) * R:.1f},{cy + math.sin(a1) * R:.1f} Z" fill="{col}" '
                      f'opacity="{0.62 if i % 2 == 0 else 0.78:.2f}"/>')
    svg = (f'<g data-layer="bg" data-bg="sunburst" data-ab-id="{uid}_bg_sunburst">'
           f'<rect x="{x0:.1f}" y="{y0 + 6:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="16" '
           f'fill="{p["deep"]}" opacity="0.22" filter="url(#{uid}_bg_soft)"/>'
           f'<g clip-path="url(#{uid}_bg_clip)">'
           f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{p["highlight"]}"/>'
           f'{"".join(wedges)}'
           f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="url(#{uid}_bg_sun)"/>'
           f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{bh * 0.355:.1f}" fill="none" stroke="{p["primary"]}" '
           f'stroke-width="2.4" stroke-dasharray="10 8" opacity="0.55"/>'
           f'</g>'
           f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="16" fill="none" '
           f'stroke="{p["ink"]}" stroke-width="{max(2.6, h * 0.009):.1f}"/>'
           f'<rect x="{x0 + 11:.1f}" y="{y0 + 11:.1f}" width="{bw - 22:.1f}" height="{bh - 22:.1f}" rx="9" '
           f'fill="none" stroke="{p["accent"]}" stroke-width="2" stroke-dasharray="10 8" opacity="0.7"/>'
           f'</g>')
    return defs, svg


def _bg_pixel(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    defs: List[str] = []
    x0, y0, bw, bh = w * 0.04, h * 0.08, w * 0.92, h * 0.80
    cell = max(10.0, h * 0.055)
    cols = int(bw / cell)
    blocks = []
    # stepped pixel checker bands (top-left & bottom-right) + sparse dust
    for r in range(2):
        for c in range(cols):
            if (c // 2 + r) % 3 == 0:
                col = p["primary"] if (c + r) % 2 == 0 else p["accent"]
                blocks.append((x0 + c * cell, y0 + r * cell * 0.72, cell * 0.86, cell * 0.72, col, 0.34))
    for r in range(2):
        for c in range(cols):
            if (c // 2 + r) % 4 == 1:
                col = p["secondary"] if (c + r) % 2 == 0 else p["primary"]
                blocks.append((x0 + c * cell, y0 + bh - (r + 1) * cell * 0.72, cell * 0.86, cell * 0.72, col, 0.30))
    for k in range(6):
        bx = x0 + (k * 7 % max(cols - 1, 1)) * cell
        by = y0 + bh * (0.28 + 0.1 * (k % 4))
        blocks.append((bx, by, cell * 0.6, cell * 0.6, p["leaf"] if k % 2 else p["accent"], 0.22))
    if outline:
        rects = [f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw2:.1f}" height="{bh2:.1f}" '
                 f'fill="#FFFFFF" stroke="#111111" stroke-width="1.4"/>' for bx, by, bw2, bh2, _c, _o in blocks[:26]]
        svg = (f'<g data-layer="bg" data-bg="pixel_stage" data-ab-id="{uid}_bg_pixel">'
               f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="none" '
               f'stroke="#111111" stroke-width="3"/>{"".join(rects)}</g>')
        return defs, svg
    defs.append(_linear_gradient(f"{uid}_bg_px", [(0, p["bg"]), (0.55, _mix_hex(p["bg"], p["primary"], 0.14)),
                                                  (1, _mix_hex(p["bg"], p["accent"], 0.18))],
                                 x1="0%", y1="0%", x2="100%", y2="100%"))
    rects = [f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw2:.1f}" height="{bh2:.1f}" fill="{col}" opacity="{op:.2f}"/>'
             for bx, by, bw2, bh2, col, op in blocks]
    svg = (f'<g data-layer="bg" data-bg="pixel_stage" data-ab-id="{uid}_bg_pixel">'
           f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="4" fill="url(#{uid}_bg_px)" '
           f'stroke="{p["deep"]}" stroke-width="3"/>'
           f'<g clip-path="url(#{uid}_bg_pxclip)">{"".join(rects)}</g>'
           f'<rect x="{x0 + 8:.1f}" y="{y0 + 8:.1f}" width="{bw - 16:.1f}" height="{bh - 16:.1f}" fill="none" '
           f'stroke="{p["secondary"]}" stroke-width="1.6" stroke-dasharray="4 5" opacity="0.6"/></g>')
    defs.append(f'<clipPath id="{uid}_bg_pxclip"><rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" '
                f'height="{bh:.1f}" rx="4"/></clipPath>')
    return defs, svg


def _bg_r9_diamond(cx: float, cy: float, rx: float, ry: float) -> str:
    return (f"M {cx:.1f} {cy - ry:.1f} L {cx + rx:.1f} {cy:.1f} "
            f"L {cx:.1f} {cy + ry:.1f} L {cx - rx:.1f} {cy:.1f} Z")


def _bg_r9_cloud_path(x0: float, y0: float, x1: float, y1: float, r_corner: float,
                      n_top: int, n_bot: int, n_side: int, depth: float) -> str:
    """Closed symmetric scalloped cloud badge outline (soft quadratic lobes)."""
    def edge(p0, p1, n, push_x, push_y):
        segs = []
        for i in range(n):
            ax = p0[0] + (p1[0] - p0[0]) * i / n
            ay = p0[1] + (p1[1] - p0[1]) * i / n
            bx = p0[0] + (p1[0] - p0[0]) * (i + 1) / n
            by = p0[1] + (p1[1] - p0[1]) * (i + 1) / n
            mx = (ax + bx) * 0.5 + push_x
            my = (ay + by) * 0.5 + push_y
            segs.append(f"Q {mx:.1f} {my:.1f} {bx:.1f} {by:.1f}")
        return " ".join(segs)

    rc = r_corner
    d = [f"M {x0 + rc:.1f} {y0:.1f}"]
    d.append(edge((x0 + rc, y0), (x1 - rc, y0), n_top, 0.0, -2.0 * depth))
    d.append(f"Q {x1:.1f} {y0:.1f} {x1:.1f} {y0 + rc:.1f}")
    d.append(edge((x1, y0 + rc), (x1, y1 - rc), n_side, 2.0 * depth, 0.0))
    d.append(f"Q {x1:.1f} {y1:.1f} {x1 - rc:.1f} {y1:.1f}")
    d.append(edge((x1 - rc, y1), (x0 + rc, y1), n_bot, 0.0, 2.0 * depth))
    d.append(f"Q {x0:.1f} {y1:.1f} {x0:.1f} {y1 - rc:.1f}")
    d.append(edge((x0, y1 - rc), (x0, y0 + rc), n_side, -2.0 * depth, 0.0))
    d.append(f"Q {x0:.1f} {y0:.1f} {x0 + rc:.1f} {y0:.1f} Z")
    return " ".join(d)


def _bg_r9_ticket_path(x0: float, y0: float, x1: float, y1: float, rc: float) -> str:
    """Closed ticket/matchbox silhouette with four concave rounded corner bites."""
    return (f"M {x0 + rc:.1f} {y0:.1f} L {x1 - rc:.1f} {y0:.1f} "
            f"A {rc:.1f} {rc:.1f} 0 0 0 {x1:.1f} {y0 + rc:.1f} "
            f"L {x1:.1f} {y1 - rc:.1f} "
            f"A {rc:.1f} {rc:.1f} 0 0 0 {x1 - rc:.1f} {y1:.1f} "
            f"L {x0 + rc:.1f} {y1:.1f} "
            f"A {rc:.1f} {rc:.1f} 0 0 0 {x0:.1f} {y1 - rc:.1f} "
            f"L {x0:.1f} {y0 + rc:.1f} "
            f"A {rc:.1f} {rc:.1f} 0 0 0 {x0 + rc:.1f} {y0:.1f} Z")


def _bg_r9_swallowtail_path(x0: float, y0: float, x1: float, y1: float, notch: float) -> str:
    ym = (y0 + y1) * 0.5
    return (f"M {x0:.1f} {y0:.1f} L {x1:.1f} {y0:.1f} L {x1 - notch:.1f} {ym:.1f} "
            f"L {x1:.1f} {y1:.1f} L {x0:.1f} {y1:.1f} L {x0 + notch:.1f} {ym:.1f} Z")


def _bg_r9_chamfer_path(x0: float, y0: float, x1: float, y1: float, c: float) -> str:
    return (f"M {x0 + c:.1f} {y0:.1f} L {x1 - c:.1f} {y0:.1f} L {x1:.1f} {y0 + c:.1f} "
            f"L {x1:.1f} {y1 - c:.1f} L {x1 - c:.1f} {y1:.1f} L {x0 + c:.1f} {y1:.1f} "
            f"L {x0:.1f} {y1 - c:.1f} L {x0:.1f} {y0 + c:.1f} Z")


def _bg_r9_stepped_rect_path(x0: float, y0: float, x1: float, y1: float, s: float, n: int = 3) -> str:
    """Closed rectangle with crisp pixel-staircase chamfered corners."""
    pts = [(x0 + n * s, y0), (x1 - n * s, y0)]
    for i in range(n):
        x = x1 - (n - 1 - i) * s
        pts.append((x, y0 + i * s))
        pts.append((x, y0 + (i + 1) * s))
    for i in range(n):
        y = y1 - (n - 1 - i) * s
        pts.append((x1 - i * s, y))
        pts.append((x1 - (i + 1) * s, y))
    for i in range(n):
        pts.append((x0 + (n - 1 - i) * s, y1 - i * s))
        pts.append((x0 + (n - 1 - i) * s, y1 - (i + 1) * s))
    for i in range(n):
        y = y0 + (n - 1 - i) * s
        pts.append((x0 + i * s, y))
        pts.append((x0 + (i + 1) * s, y))
    out = []
    for pt in pts:
        if not out or abs(out[-1][0] - pt[0]) > 1e-6 or abs(out[-1][1] - pt[1]) > 1e-6:
            out.append(pt)
    return "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in out) + " Z"


def _bg_r9_leaf_sprig(x: float, y: float, rot: float, s: float,
                      p: Dict[str, str], edge: str, outline: bool) -> str:
    """Tiny symmetric double-leaf knot (left/right crest flourish)."""
    lens = "M 0 0 Q 15 -11 30 0 Q 15 11 0 0 Z"
    stem = "M 0 -1.3 L 16 -1.3 L 16 1.3 L 0 1.3 Z"
    c1 = p["leaf"] if not outline else "#FFFFFF"
    c2 = _mix_hex(p["leaf"], p["primary"], 0.38) if not outline else "#FFFFFF"
    st = edge if not outline else "#111111"
    fg = p["highlight"] if not outline else "#FFFFFF"
    ac = p["accent"] if not outline else "#111111"
    return (f'<g data-bg-part="leaf-knot" transform="translate({x:.1f},{y:.1f}) rotate({rot:.1f}) scale({s:.2f})">'
            f'<path d="{stem}" fill="{st}"/>'
            f'<g transform="rotate(-30)"><path d="{lens}" fill="{c1}" stroke="{st}" '
            f'stroke-width="1.3" stroke-linejoin="round"/></g>'
            f'<g transform="rotate(30)"><path d="{lens}" fill="{c2}" stroke="{st}" '
            f'stroke-width="1.3" stroke-linejoin="round"/></g>'
            f'<circle cx="0" cy="0" r="4.6" fill="{fg}" stroke="{st}" stroke-width="1.4"/>'
            f'<circle cx="0" cy="0" r="1.8" fill="{ac}"/></g>')


def _bg_sticker_v7(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    """R9 茶会蕾丝铭牌 (`lace-tea-plaque`): 清透奶油扇贝蕾丝铭牌 + 极淡维希暗格
    + 同色系双线内框 + 左右对称双叶结。零散球、零弧线。"""
    defs: List[str] = []
    x0, y0, ww, hh = w * 0.075, h * 0.075, w * 0.85, h * 0.80
    rx = h * 0.105
    edge = _darken_same_hue(p["primary"], 0.32)
    if outline:
        sc = []
        sr = min(h * 0.019, ww / 15.0 * 0.30)
        for k in range(15):
            sx = x0 + k * ww / 14.0
            for sy in (y0 - 5, y0 + hh + 5):
                sc.append(f'<circle data-bg-part="lace-trim" cx="{sx:.1f}" cy="{sy:.1f}" r="{sr:.1f}" '
                          f'fill="#FFFFFF" stroke="#111111" stroke-width="1.6"/>')
        for k in range(1, 8):
            sy = y0 + k * hh / 8.0
            for sx in (x0 - 4, x0 + ww + 4):
                sc.append(f'<circle data-bg-part="lace-trim" cx="{sx:.1f}" cy="{sy:.1f}" r="{sr * 0.88:.1f}" '
                          f'fill="#FFFFFF" stroke="#111111" stroke-width="1.6"/>')
        svg = (f'<g data-layer="bg" data-bg="tea_plaque" data-ab-id="{uid}_bg_plaque" '
               f'data-bg-scene="lace-tea-plaque" data-bg-solid="true" data-bg-outline="mono">'
               f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{ww:.1f}" height="{hh:.1f}" rx="{rx:.1f}" '
               f'fill="#FFFFFF" stroke="#111111" stroke-width="3"/>'
               f'<rect x="{x0 + 12:.1f}" y="{y0 + 12:.1f}" width="{ww - 24:.1f}" height="{hh - 24:.1f}" '
               f'rx="{rx - 9:.1f}" fill="none" stroke="#111111" stroke-width="2"/>'
               f'<rect x="{x0 + 18:.1f}" y="{y0 + 18:.1f}" width="{ww - 36:.1f}" height="{hh - 36:.1f}" '
               f'rx="{rx - 13:.1f}" fill="none" stroke="#111111" stroke-width="1.4" stroke-dasharray="6 5"/>'
               f'{"".join(sc)}'
               f'{_bg_r9_leaf_sprig(x0 + 4, y0 + hh * 0.50, 180, h / 470.0, p, edge, True)}'
               f'{_bg_r9_leaf_sprig(x0 + ww - 4, y0 + hh * 0.50, 0, h / 470.0, p, edge, True)}'
               f'</g>')
        return defs, svg
    cell = max(12.0, h * 0.048)
    defs.append(
        f'<pattern id="{uid}_bg_vichy" width="{cell * 2:.2f}" height="{cell * 2:.2f}" '
        f'patternUnits="userSpaceOnUse" patternTransform="rotate(-2 {w * 0.5:.1f} {h * 0.47:.1f})">'
        f'<rect width="{cell * 2:.2f}" height="{cell * 2:.2f}" fill="#FFF8F2"/>'
        f'<rect x="0" y="0" width="{cell:.2f}" height="{cell * 2:.2f}" fill="{p["primary"]}" opacity="0.10"/>'
        f'<rect x="0" y="0" width="{cell * 2:.2f}" height="{cell:.2f}" fill="{p["primary"]}" opacity="0.10"/>'
        f'<rect x="{cell:.2f}" y="{cell:.2f}" width="{cell:.2f}" height="{cell:.2f}" '
        f'fill="{p["secondary"]}" opacity="0.22"/></pattern>')
    defs.append(_linear_gradient(f"{uid}_bg_plaque",
                                 [(0, "#FFFFFF"), (0.45, "#FFFBF6"), (1, _mix_hex(p["primary"], "#FFF6EE", 0.10))],
                                 x1="0%", y1="0%", x2="100%", y2="100%"))
    defs.append(f'<clipPath id="{uid}_bg_plaqueclip"><rect x="{x0:.1f}" y="{y0:.1f}" '
                f'width="{ww:.1f}" height="{hh:.1f}" rx="{rx:.1f}"/></clipPath>')
    body: List[str] = []
    body.append(f'<rect x="{x0 + 5:.1f}" y="{y0 + 7:.1f}" width="{ww:.1f}" height="{hh:.1f}" '
                f'rx="{rx:.1f}" fill="{p["shadow"]}" opacity="0.18"/>')
    body.append(f'<rect x="{x0 - 6:.1f}" y="{y0 - 6:.1f}" width="{ww + 12:.1f}" height="{hh + 12:.1f}" '
                f'rx="{rx + 5:.1f}" fill="#FFFFFF" stroke="{edge}" stroke-width="2.2"/>')
    body.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{ww:.1f}" height="{hh:.1f}" '
                f'rx="{rx:.1f}" fill="url(#{uid}_bg_plaque)"/>')
    body.append(f'<g clip-path="url(#{uid}_bg_plaqueclip)">'
                f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{ww:.1f}" height="{hh:.1f}" '
                f'fill="url(#{uid}_bg_vichy)"/></g>')
    body.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{ww:.1f}" height="{hh:.1f}" rx="{rx:.1f}" '
                f'fill="none" stroke="{edge}" stroke-width="2.8"/>')
    body.append(f'<rect x="{x0 + 12:.1f}" y="{y0 + 12:.1f}" width="{ww - 24:.1f}" height="{hh - 24:.1f}" '
                f'rx="{rx - 9:.1f}" fill="none" stroke="{p["primary"]}" stroke-width="2.0" opacity="0.88"/>')
    body.append(f'<rect x="{x0 + 18:.1f}" y="{y0 + 18:.1f}" width="{ww - 36:.1f}" height="{hh - 36:.1f}" '
                f'rx="{rx - 13:.1f}" fill="none" stroke="{p["accent"]}" stroke-width="2.2" '
                f'stroke-linecap="round" stroke-dasharray="0.1 9" opacity="0.72"/>')
    sr = min(h * 0.019, ww / 15.0 * 0.30)
    for k in range(15):
        sx = x0 + k * ww / 14.0
        for sy in (y0 - 5, y0 + hh + 5):
            body.append(f'<g data-bg-part="lace-trim">'
                        f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr:.1f}" fill="#FFFFFF" '
                        f'stroke="{edge}" stroke-width="1.4"/>'
                        f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr * 0.36:.1f}" fill="{p["secondary"]}" '
                        f'stroke="{p["primary"]}" stroke-width="0.8"/></g>')
    for k in range(1, 8):
        sy = y0 + k * hh / 8.0
        for sx in (x0 - 4, x0 + ww + 4):
            body.append(f'<g data-bg-part="lace-trim">'
                        f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr * 0.88:.1f}" fill="#FFFFFF" '
                        f'stroke="{edge}" stroke-width="1.4"/>'
                        f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr * 0.32:.1f}" fill="{p["secondary"]}" '
                        f'stroke="{p["primary"]}" stroke-width="0.8"/></g>')
    body.append(_bg_r9_leaf_sprig(x0 + 4, y0 + hh * 0.50, 180, h / 470.0, p, edge, False))
    body.append(_bg_r9_leaf_sprig(x0 + ww - 4, y0 + hh * 0.50, 0, h / 470.0, p, edge, False))
    svg = (f'<g data-layer="bg" data-bg="tea_plaque" data-ab-id="{uid}_bg_plaque" '
           f'data-bg-scene="lace-tea-plaque" data-bg-solid="true">' + "".join(body) + '</g>')
    return defs, svg


def _bg_bubble_v7(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    """R9 云朵糖果贴纸徽章 (`candy-cloud-badge`): 对称双层云朵花边底卡 + 清透
    柔白→淡彩渐变 + 双层糖果描边 + 左右翼尖 2 枚四角星徽。零椭圆、零斜柱、零杂球。"""
    defs: List[str] = []
    x0, y0, x1, y1 = w * 0.065, h * 0.070, w * 0.935, h * 0.855
    rc = h * 0.105
    cy = (y0 + y1) * 0.5
    edge = _darken_same_hue(p["primary"], 0.30)
    outer = _bg_r9_cloud_path(x0 - 7, y0 - 7, x1 + 7, y1 + 7, rc + 6, 4, 4, 1, h * 0.048)
    main = _bg_r9_cloud_path(x0, y0, x1, y1, rc, 4, 4, 1, h * 0.042)
    inner1 = _bg_r9_cloud_path(x0 + 13, y0 + 13, x1 - 13, y1 - 13, rc - 8, 4, 4, 1, h * 0.036)
    star_r = h * 0.058
    sx_l, sx_r = x0 + 2, x1 - 2
    if outline:
        svg = (f'<g data-layer="bg" data-bg="candy_badge" data-ab-id="{uid}_bg_badge" '
               f'data-bg-scene="candy-cloud-badge" data-bg-solid="true" data-bg-outline="mono">'
               f'<path d="{main}" fill="#FFFFFF" stroke="#111111" stroke-width="3" stroke-linejoin="round"/>'
               f'<path d="{inner1}" fill="none" stroke="#111111" stroke-width="2" stroke-linejoin="round"/>'
               f'<path d="{_sparkle_path(sx_l, cy, star_r)}" fill="#FFFFFF" stroke="#111111" stroke-width="2"/>'
               f'<path d="{_sparkle_path(sx_r, cy, star_r)}" fill="#FFFFFF" stroke="#111111" stroke-width="2"/>'
               f'</g>')
        return defs, svg
    defs.append(_linear_gradient(f"{uid}_bg_cloud",
                                 [(0, "#FFFFFF"), (0.36, p["cream"]),
                                  (0.68, _mix_hex(p["secondary"], "#FFFFFF", 0.52)),
                                  (1, _mix_hex(p["primary"], "#FFFFFF", 0.72))],
                                 x1="0%", y1="0%", x2="100%", y2="100%"))
    defs.append(_radial_gradient(f"{uid}_bg_star",
                                 [(0, "#FFFFFF"), (0.34, p["highlight"]), (0.66, p["secondary"]),
                                  (1, p["accent"])], cx="38%", cy="32%", r="78%"))
    body: List[str] = []
    body.append(f'<g data-bg-part="cloud-badge">'
                f'<path d="{outer}" fill="{p["shadow"]}" opacity="0.16" transform="translate(5,7)"/>'
                f'<path d="{outer}" fill="#FFFFFF"/>'
                f'<path d="{main}" fill="url(#{uid}_bg_cloud)" stroke="{edge}" stroke-width="2.8" '
                f'stroke-linejoin="round"/>'
                f'<path d="{inner1}" fill="none" stroke="{p["primary"]}" stroke-width="2.0" '
                f'opacity="0.88" stroke-linejoin="round"/></g>')
    for sx in (sx_l, sx_r):
        body.append(f'<g data-bg-part="wing-star">'
                    f'<path d="{_sparkle_path(sx, cy, star_r * 1.1)}" fill="{p["primary"]}" '
                    f'opacity="0.30"/>'
                    f'<path d="{_sparkle_path(sx, cy, star_r)}" fill="url(#{uid}_bg_star)" '
                    f'stroke="{edge}" stroke-width="1.5" stroke-linejoin="round"/>'
                    f'<path d="{_sparkle_path(sx, cy, star_r * 0.44)}" fill="#FFFFFF" opacity="0.88"/></g>')
    svg = (f'<g data-layer="bg" data-bg="candy_badge" data-ab-id="{uid}_bg_badge" '
           f'data-bg-scene="candy-cloud-badge" data-bg-solid="true">' + "".join(body) + '</g>')
    return defs, svg


def _bg_chrome_v7(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    """R9 未来星轨双翼徽框 (`sleek-wing-emblem`): 切角净面金属牌 + 左右对称
    锐利三尖流线翼 + 2 枚精准四角星钻锚点。零乱飘线/散点/浑浊大框。"""
    defs: List[str] = []
    x0, y0, x1, y1 = w * 0.100, h * 0.070, w * 0.900, h * 0.860
    c = h * 0.075
    cy = (y0 + y1) * 0.5
    dark = _relative_luminance(p.get("bg", "#FFFFFF")) < 0.35
    edge = _mix_hex(p["primary"], p["secondary"], 0.45) if dark else _darken_same_hue(p["primary"], 0.38)
    plate_d = _bg_r9_chamfer_path(x0, y0, x1, y1, c)
    plate_in = _bg_r9_chamfer_path(x0 + 12, y0 + 12, x1 - 12, y1 - 12, max(8.0, c - 7))
    wing_rel = [(-12, -40), (58, -54), (28, -20), (86, -16), (32, 6), (58, 34), (-12, 40)]
    wing_r = [x for x in [(x1 + dx, cy + dy) for dx, dy in wing_rel]]
    wing_l = [(w - px, py) for px, py in wing_r]
    wr_d = "M " + " L ".join(f"{px:.1f} {py:.1f}" for px, py in wing_r) + " Z"
    wl_d = "M " + " L ".join(f"{px:.1f} {py:.1f}" for px, py in wing_l) + " Z"
    star_r = h * 0.050
    star_pts = [(x1 + 64, cy - 16), (w - (x1 + 64), cy - 16)]
    if outline:
        svg = (f'<g data-layer="bg" data-bg="wing_emblem" data-ab-id="{uid}_bg_emblem" '
               f'data-bg-scene="sleek-wing-emblem" data-bg-solid="true" data-bg-outline="mono">'
               f'<path d="{plate_d}" fill="#FFFFFF" stroke="#111111" stroke-width="3" stroke-linejoin="round"/>'
               f'<path d="{plate_in}" fill="none" stroke="#111111" stroke-width="1.8" stroke-linejoin="round"/>'
               f'<path d="{wr_d}" fill="#FFFFFF" stroke="#111111" stroke-width="2.4" stroke-linejoin="round"/>'
               f'<path d="{wl_d}" fill="#FFFFFF" stroke="#111111" stroke-width="2.4" stroke-linejoin="round"/>'
               f'<path d="{_sparkle_path(star_pts[0][0], star_pts[0][1], star_r)}" fill="#FFFFFF" '
               f'stroke="#111111" stroke-width="2"/>'
               f'<path d="{_sparkle_path(star_pts[1][0], star_pts[1][1], star_r)}" fill="#FFFFFF" '
               f'stroke="#111111" stroke-width="2"/></g>')
        return defs, svg
    if dark:
        plate_stops = [(0, _mix_hex(p["deep"], "#0B0924", 0.35)), (0.5, p["deep"]),
                       (1, _mix_hex(p["primary"], p["deep"], 0.45))]
        wing_stops = [(0, p["deep"]), (0.52, p["primary"]), (1, p["secondary"])]
        sheen_op = 0.10
    else:
        plate_stops = [(0, "#FFFFFF"), (0.42, "#EDF7FF"),
                       (0.78, _mix_hex(p["primary"], "#FFFFFF", 0.55)),
                       (1, _mix_hex(p["primary"], p["secondary"], 0.35))]
        wing_stops = [(0, p["deep"]), (0.50, p["primary"]), (1, p["accent"])]
        sheen_op = 0.16
    defs.append(_linear_gradient(f"{uid}_bg_plate", plate_stops, x1="0%", y1="0%", x2="100%", y2="100%"))
    defs.append(_linear_gradient(f"{uid}_bg_wing_r",
                                 [(0, wing_stops[0][1]), (0.55, wing_stops[1][1]), (1, wing_stops[2][1])],
                                 x1="0%", y1="0%", x2="100%", y2="0%"))
    defs.append(_linear_gradient(f"{uid}_bg_wing_l",
                                 [(0, wing_stops[2][1]), (0.45, wing_stops[1][1]), (1, wing_stops[0][1])],
                                 x1="0%", y1="0%", x2="100%", y2="0%"))
    defs.append(_radial_gradient(f"{uid}_bg_wingstar",
                                 [(0, "#FFFFFF"), (0.36, p["highlight"]),
                                  (0.70, p["secondary"] if not dark else p["primary"]), (1, p["accent"])],
                                 cx="40%", cy="34%", r="76%"))
    ww, hh = x1 - x0, y1 - y0
    defs.append(f'<clipPath id="{uid}_bg_plateclip"><path d="{plate_d}"/></clipPath>')
    body: List[str] = []
    body.append(f'<path d="{plate_d}" fill="{p["shadow"]}" opacity="0.24" transform="translate(5,8)"/>')
    body.append(f'<g data-bg-part="wing-frame">'
                f'<path d="{plate_d}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="14" stroke-linejoin="round"/>'
                f'<path d="{wr_d}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="12" stroke-linejoin="round"/>'
                f'<path d="{wl_d}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="12" stroke-linejoin="round"/></g>')
    body.append(f'<path d="{plate_d}" fill="url(#{uid}_bg_plate)" stroke="{edge}" stroke-width="2.8" '
                f'stroke-linejoin="round"/>')
    body.append(f'<g clip-path="url(#{uid}_bg_plateclip)">'
                f'<path d="M {x0 + ww * 0.10:.1f} {y0 - 12:.1f} L {x0 + ww * 0.22:.1f} {y0 - 12:.1f} '
                f'L {x0 + ww * 0.02:.1f} {y1 + 12:.1f} L {x0 - ww * 0.10:.1f} {y1 + 12:.1f} Z" '
                f'fill="#FFFFFF" opacity="{sheen_op:.2f}"/>'
                f'<path d="M {x0 + ww * 0.27:.1f} {y0 - 12:.1f} L {x0 + ww * 0.305:.1f} {y0 - 12:.1f} '
                f'L {x0 + ww * 0.105:.1f} {y1 + 12:.1f} L {x0 + ww * 0.07:.1f} {y1 + 12:.1f} Z" '
                f'fill="#FFFFFF" opacity="{sheen_op * 0.7:.2f}"/></g>')
    body.append(f'<path d="{plate_in}" fill="none" stroke="{p["primary"] if not dark else p["secondary"]}" '
                f'stroke-width="1.3" opacity="0.62" stroke-linejoin="round"/>')
    body.append(f'<path d="{wr_d}" fill="url(#{uid}_bg_wing_r)" stroke="{edge}" stroke-width="2.2" '
                f'stroke-linejoin="round"/>')
    body.append(f'<path d="{wl_d}" fill="url(#{uid}_bg_wing_l)" stroke="{edge}" stroke-width="2.2" '
                f'stroke-linejoin="round"/>')
    for sx, sy in star_pts:
        body.append(f'<g data-bg-part="wing-star">'
                    f'<path d="{_sparkle_path(sx, sy, star_r)}" fill="url(#{uid}_bg_wingstar)" '
                    f'stroke="{edge}" stroke-width="1.4" stroke-linejoin="round"/>'
                    f'<path d="{_sparkle_path(sx, sy, star_r * 0.42)}" fill="#FFFFFF" opacity="0.90"/></g>')
    svg = (f'<g data-layer="bg" data-bg="wing_emblem" data-ab-id="{uid}_bg_emblem" '
           f'data-bg-scene="sleek-wing-emblem" data-bg-solid="true">' + "".join(body) + '</g>')
    return defs, svg


def _bg_block_v7(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    """R9 规整斜切格子丝带标 (`clean-checker-pennant`): −2.5° 微倾燕尾绶带牌
    + 左右对称燕尾切口 + 低对比格纹底 + 双线内框 + 对称四角星。无锥形色块。"""
    defs: List[str] = []
    x0, y0, x1, y1 = w * 0.045, h * 0.115, w * 0.955, h * 0.795
    rot, cxm, cym = -2.5, w * 0.5, h * 0.47
    notch = min(w * 0.044, (y1 - y0) * 0.16)
    edge = _darken_same_hue(p["primary"], 0.30)
    outer_d = _bg_r9_swallowtail_path(x0 - 7, y0 - 7, x1 + 7, y1 + 7, notch)
    main_d = _bg_r9_swallowtail_path(x0, y0, x1, y1, notch)
    in1_d = _bg_r9_swallowtail_path(x0 + 10, y0 + 10, x1 - 10, y1 - 10, notch - 10)
    in2_d = _bg_r9_swallowtail_path(x0 + 16, y0 + 16, x1 - 16, y1 - 16, notch - 16)
    ym = (y0 + y1) * 0.5
    star_r = h * 0.040
    star_pts = [(x0 + notch * 0.5 + 8, ym), (x1 - notch * 0.5 - 8, ym)]
    if outline:
        svg = (f'<g data-layer="bg" data-bg="checker_pennant" data-ab-id="{uid}_bg_pennant" '
               f'data-bg-scene="clean-checker-pennant" data-bg-solid="true" data-bg-outline="mono">'
               f'<g transform="rotate({rot} {cxm:.1f} {cym:.1f})">'
               f'<path d="{outer_d}" fill="#FFFFFF" stroke="#111111" stroke-width="2.2" stroke-linejoin="round"/>'
               f'<path d="{main_d}" fill="#FFFFFF" stroke="#111111" stroke-width="3" stroke-linejoin="round"/>'
               f'<path d="{in1_d}" fill="none" stroke="#111111" stroke-width="1.8" stroke-linejoin="round"/>'
               f'<path d="{in2_d}" fill="none" stroke="#111111" stroke-width="1.2" stroke-dasharray="7 5" '
               f'stroke-linejoin="round"/>'
               f'<path d="{_sparkle_path(star_pts[0][0], star_pts[0][1], star_r)}" fill="#FFFFFF" '
               f'stroke="#111111" stroke-width="1.8"/>'
               f'<path d="{_sparkle_path(star_pts[1][0], star_pts[1][1], star_r)}" fill="#FFFFFF" '
               f'stroke="#111111" stroke-width="1.8"/></g></g>')
        return defs, svg
    cell = max(14.0, h * 0.050)
    defs.append(
        f'<pattern id="{uid}_bg_gingham" width="{cell * 2:.2f}" height="{cell * 2:.2f}" '
        f'patternUnits="userSpaceOnUse">'
        f'<rect width="{cell * 2:.2f}" height="{cell * 2:.2f}" fill="{p["cream"]}"/>'
        f'<rect x="0" y="0" width="{cell:.2f}" height="{cell * 2:.2f}" fill="{p["primary"]}" opacity="0.16"/>'
        f'<rect x="0" y="0" width="{cell * 2:.2f}" height="{cell:.2f}" fill="{p["primary"]}" opacity="0.16"/>'
        f'<rect x="{cell:.2f}" y="{cell:.2f}" width="{cell:.2f}" height="{cell:.2f}" '
        f'fill="{p["secondary"]}" opacity="0.26"/></pattern>')
    defs.append(_radial_gradient(f"{uid}_bg_pennant_star",
                                 [(0, "#FFFFFF"), (0.40, p["highlight"]), (0.72, p["secondary"]),
                                  (1, p["accent"])], cx="38%", cy="32%", r="78%"))
    body: List[str] = []
    body.append(f'<g data-bg-part="pennant" transform="rotate({rot} {cxm:.1f} {cym:.1f})">')
    body.append(f'<path d="{outer_d}" fill="{p["shadow"]}" opacity="0.18" transform="translate(5,8)"/>')
    body.append(f'<path d="{outer_d}" fill="#FFFFFF" stroke="{edge}" stroke-width="2.2" stroke-linejoin="round"/>')
    body.append(f'<path d="{main_d}" fill="url(#{uid}_bg_gingham)" stroke="{edge}" stroke-width="3.2" '
                f'stroke-linejoin="round"/>')
    body.append(f'<path d="{in1_d}" fill="none" stroke="{edge}" stroke-width="1.8" opacity="0.86" '
                f'stroke-linejoin="round"/>')
    body.append(f'<path d="{in2_d}" fill="none" stroke="{p["accent"]}" stroke-width="1.15" '
                f'stroke-dasharray="7 5" opacity="0.80" stroke-linejoin="round"/>')
    for sx, sy in star_pts:
        body.append(f'<g data-bg-part="pennant-star">'
                    f'<path d="{_sparkle_path(sx, sy, star_r)}" fill="url(#{uid}_bg_pennant_star)" '
                    f'stroke="{edge}" stroke-width="1.4" stroke-linejoin="round"/>'
                    f'<path d="{_sparkle_path(sx, sy, star_r * 0.42)}" fill="#FFFFFF" opacity="0.9"/></g>')
    body.append('</g>')
    svg = (f'<g data-layer="bg" data-bg="checker_pennant" data-ab-id="{uid}_bg_pennant" '
           f'data-bg-scene="clean-checker-pennant" data-bg-solid="true">' + "".join(body) + '</g>')
    return defs, svg


def _bg_retro_v7(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    """R9 复古影院票券框 (`vintage-ticket-frame`): 温暖奶油凹角票根铭牌
    + 双细框线 + 左右对称短横线/小菱形印刷饰符。删除放射条纹与齿孔堆。"""
    defs: List[str] = []
    x0, y0, x1, y1 = w * 0.055, h * 0.085, w * 0.945, h * 0.865
    rc = h * 0.062
    edge = _darken_same_hue(p["primary"], 0.34)
    cy = (y0 + y1) * 0.5
    outer_d = _bg_r9_ticket_path(x0 - 6, y0 - 6, x1 + 6, y1 + 6, rc + 4)
    main_d = _bg_r9_ticket_path(x0, y0, x1, y1, rc)
    in1_d = _bg_r9_ticket_path(x0 + 11, y0 + 11, x1 - 11, y1 - 11, rc - 4)
    in2_d = _bg_r9_ticket_path(x0 + 17, y0 + 17, x1 - 17, y1 - 17, rc - 2)
    orn_cxs = (x0 + 40, x1 - 40)

    def _ornament(cx: float, stroke_only: bool) -> str:
        if stroke_only:
            ln = (f'<rect x="{cx - 12:.1f}" y="{cy - 13:.1f}" width="24" height="2.4" rx="1.2" '
                  f'fill="#FFFFFF" stroke="#111111" stroke-width="1.2"/>'
                  f'<rect x="{cx - 12:.1f}" y="{cy + 10:.1f}" width="24" height="2.4" rx="1.2" '
                  f'fill="#FFFFFF" stroke="#111111" stroke-width="1.2"/>'
                  f'<path d="{_bg_r9_diamond(cx, cy, 6.5, 5.5)}" fill="#FFFFFF" stroke="#111111" stroke-width="1.8"/>')
        else:
            ln = (f'<rect x="{cx - 12:.1f}" y="{cy - 13:.1f}" width="24" height="2.4" rx="1.2" fill="{edge}"/>'
                  f'<rect x="{cx - 12:.1f}" y="{cy + 10:.1f}" width="24" height="2.4" rx="1.2" fill="{edge}"/>'
                  f'<path d="{_bg_r9_diamond(cx, cy, 6.5, 5.5)}" fill="{p["accent"]}" stroke="{edge}" '
                  f'stroke-width="1.3"/>'
                  f'<path d="{_bg_r9_diamond(cx, cy, 2.7, 2.3)}" fill="{p["highlight"]}"/>')
        return f'<g data-bg-part="ticket-ornament">{ln}</g>'

    if outline:
        svg = (f'<g data-layer="bg" data-bg="film_ticket" data-ab-id="{uid}_bg_ticket" '
               f'data-bg-scene="vintage-ticket-frame" data-bg-solid="true" data-bg-outline="mono">'
               f'<path d="{outer_d}" fill="#FFFFFF" stroke="#111111" stroke-width="2.2" stroke-linejoin="round"/>'
               f'<path d="{main_d}" fill="#FFFFFF" stroke="#111111" stroke-width="3" stroke-linejoin="round"/>'
               f'<path d="{in1_d}" fill="none" stroke="#111111" stroke-width="2" stroke-linejoin="round"/>'
               f'<path d="{in2_d}" fill="none" stroke="#111111" stroke-width="1.2" stroke-dasharray="8 6" '
               f'stroke-linejoin="round"/>'
               f'{_ornament(orn_cxs[0], True)}{_ornament(orn_cxs[1], True)}</g>')
        return defs, svg
    defs.append(_linear_gradient(f"{uid}_bg_ticket",
                                 [(0, "#FFFDF4"), (0.46, p["cream"]),
                                  (1, _mix_hex(p["cream"], p["secondary"], 0.34))],
                                 x1="0%", y1="0%", x2="100%", y2="100%"))
    body: List[str] = []
    body.append(f'<path d="{outer_d}" fill="{p["deep"]}" opacity="0.18" transform="translate(5,8)"/>')
    body.append(f'<path d="{outer_d}" fill="#FFFFFF" stroke="{edge}" stroke-width="2.2" stroke-linejoin="round"/>')
    body.append(f'<path d="{main_d}" fill="url(#{uid}_bg_ticket)" stroke="{edge}" stroke-width="3.0" '
                f'stroke-linejoin="round"/>')
    body.append(f'<path d="{in1_d}" fill="none" stroke="{edge}" stroke-width="2.0" opacity="0.88" '
                f'stroke-linejoin="round"/>')
    body.append(f'<path d="{in2_d}" fill="none" stroke="{p["accent"]}" stroke-width="1.2" '
                f'stroke-dasharray="8 6" opacity="0.82" stroke-linejoin="round"/>')
    body.append(_ornament(orn_cxs[0], False))
    body.append(_ornament(orn_cxs[1], False))
    svg = (f'<g data-layer="bg" data-bg="film_ticket" data-ab-id="{uid}_bg_ticket" '
           f'data-bg-scene="vintage-ticket-frame" data-bg-solid="true">' + "".join(body) + '</g>')
    return defs, svg


def _bg_pixel_v7(p: Dict[str, str], w: int, h: int, uid: str, outline: bool) -> tuple:
    """R9 复古 RPG 像素对话窗 (`arcade-rpg-window`): 纯净深色阶梯倒角标题窗
    + 像素级阶梯双框线 + 四角对称像素菱形铆钉。删除乱穿斜条/星空/流星。"""
    defs: List[str] = []
    x0, y0, x1, y1 = w * 0.048, h * 0.072, w * 0.952, h * 0.862
    pu = max(6.0, round(h * 0.024))
    dx0, dy0, dx1, dy1 = x0 + 2 * pu, y0 + 2 * pu, x1 - 2 * pu, y1 - 2 * pu
    plate_d = _bg_r9_stepped_rect_path(x0, y0, x1, y1, pu, 3)
    inner_d = _bg_r9_stepped_rect_path(dx0, dy0, dx1, dy1, pu, 2)
    cs = pu * 0.48
    inset = 3 * pu
    rivet_centers = [(dx0 + inset, dy0 + inset), (dx1 - inset, dy0 + inset),
                     (dx0 + inset, dy1 - inset), (dx1 - inset, dy1 - inset)]

    # 5-row pixel diamond (1-3-5-3-1 cells); each row is centred on its own
    # half-width so the rivet stays crisp and symmetric at every corner.
    def _rivet_fixed(cx: float, cy: float) -> str:
        cells = []
        for r in range(5):
            half = 2 - abs(r - 2)
            for cidx in range(-half, half + 1):
                if outline:
                    fill = "#111111"
                else:
                    fill = p["accent"] if (r == 2 and cidx == 0) else p["highlight"]
                cells.append(f'<rect x="{cx + cidx * cs - cs * 0.5:.2f}" '
                             f'y="{cy + (r - 2) * cs - cs * 0.5:.2f}" '
                             f'width="{cs + 0.25:.2f}" height="{cs + 0.25:.2f}" '
                             f'fill="{fill}"/>')
        return f'<g data-bg-part="pixel-rivet">{"".join(cells)}</g>'

    if outline:
        svg = (f'<g data-layer="bg" data-bg="pixel_stage" data-ab-id="{uid}_bg_pixel" '
               f'data-bg-scene="arcade-rpg-window" data-bg-solid="true" data-bg-outline="mono">'
               f'<path d="{plate_d}" fill="#FFFFFF" stroke="#111111" stroke-width="3" stroke-linejoin="miter"/>'
               f'<path d="{inner_d}" fill="none" stroke="#111111" stroke-width="2.4" stroke-linejoin="miter"/>'
               + "".join(_rivet_fixed(cx, cy) for cx, cy in rivet_centers) +
               '</g>')
        return defs, svg
    plate_fill = _mix_hex(p.get("deep", "#322677"), "#0D0926", 0.32)
    shadow_d = _bg_r9_stepped_rect_path(x0 + 6, y0 + 8, x1 + 6, y1 + 8, pu, 3)
    body: List[str] = []
    body.append(f'<g data-bg-part="pixel-window">')
    body.append(f'<path d="{shadow_d}" fill="#080516" opacity="0.50"/>')
    body.append(f'<path d="{plate_d}" fill="{plate_fill}" stroke="{p["highlight"]}" '
                f'stroke-width="3.0" stroke-linejoin="miter"/>')
    body.append(f'<path d="{inner_d}" fill="none" stroke="{p["secondary"]}" stroke-width="2.2" '
                f'stroke-linejoin="miter"/>')
    body.append('</g>')
    body.append("".join(_rivet_fixed(cx, cy) for cx, cy in rivet_centers))
    svg = (f'<g data-layer="bg" data-bg="pixel_stage" data-ab-id="{uid}_bg_pixel" '
           f'data-bg-scene="arcade-rpg-window" data-bg-solid="true" '
           f'data-pixel-step="{pu:.1f}">' + "".join(body) + '</g>')
    return defs, svg


# ============================================================================
# V2.3.1 R10 — BACKGROUND TIER: clean (R9) | rich (pop-flat halftone + Cel-Vector props)
# ============================================================================
BG_TIERS = ("clean", "rich")
DEFAULT_BG_TIER = "clean"
_RICH_PROP_DIR = Path(__file__).resolve().parent.parent / "assets" / "ornaments"
_RICH_PROP_MEM_CACHE: "OrderedDict[tuple, dict]" = OrderedDict()
_RICH_PROP_CACHE_MAX = 64
_RICH_PROP_LOCK = threading.Lock()
_RICH_BACKING_CACHE: Dict[str, dict] = {}
_RICH_SV_MODULE = None
_RICH_REDRAW_IMPORT_BACKOFF_S = 1.0

# R11 hero composition reference canvas (uniformly scaled into any w x h).
HERO_REF_W = 1040.0
HERO_REF_H = 470.0

# R11: the single decisive Hero Theme Centerpiece per style. Every hero is a
# composite of a huge theme-recolored Cel-Vector prop + a large signature
# vector structure, seated behind the main title inside data-layer="bg".
# `pos` is in the 1040x470 reference space; `size` is the target backing
# width/height in reference px.
RICH_STYLE_HERO: Dict[str, Dict] = {
    # R12 commercial linkage: asymmetric golden balance, props seated on the
    # first/last-letter shoulders or frame corners (never chopped mid-title).
    "sticker_script": {
        "vector": "lace-crown-medallion",
        "props": [{"prop": "prop_bow_red", "pos": (138.0, 148.0), "rot": -14.0,
                   "target": "w", "size": 265.0}],
    },
    "bubble_candy": {
        "vector": "dual-wing-star-ring",
        "props": [{"prop": "prop_wand_heart", "pos": (136.0, 212.0), "rot": 3.0,
                   "target": "h", "size": 386.0, "flip_x": True}],
    },
    "block_checker": {
        "vector": "twin-orbit-badge",
        "props": [{"prop": "prop_ribbon_pastel", "pos": (104.0, 102.0), "rot": -12.0,
                   "target": "w", "size": 200.0}],
        "orbit_rot": -10.0,
    },
    "chrome_sport": {
        "vector": "streamline-metal-wings",
        "props": [{"prop": "prop_chrome_star_ring", "pos": (520.0, 224.0), "rot": 0.0,
                   "target": "w", "size": 320.0},
                  {"prop": "prop_star_wand", "pos": (880.0, 118.0), "rot": 8.0,
                   "target": "h", "size": 246.0}],
    },
    "retro_extrude": {
        "vector": "sunburst-rosette-tails",
        "props": [{"prop": "prop_rosette_gold", "pos": (52.0, 200.0), "rot": 0.0,
                   "target": "h", "size": 210.0}],
    },
    "pixel_bitmap": {
        "vector": "pixel-royal-emblem",
        "props": [],
    },
}

# R12 secondary accent props: restrained corner echoes, still strictly inside
# data-layer="bg" (under the title layer). Pixel style uses 100% integer-grid
# bitmap ornaments instead of Cel-Vector props.
RICH_STYLE_PROPS: Dict[str, List[Dict]] = {
    "sticker_script": [
        {"prop": "prop_teacup", "anchor": "br-teacup", "pos": (872.0, 348.0),
         "target": "w", "size": 178.0, "rot": 6.0},
        {"prop": "prop_cherries", "anchor": "br-cherries", "pos": (956.0, 400.0),
         "target": "w", "size": 78.0, "rot": 8.0},
    ],
    "bubble_candy": [
        {"prop": "prop_winged_heart", "anchor": "tr-wing", "pos": (896.0, 96.0),
         "target": "w", "size": 186.0, "rot": 8.0},
    ],
    "block_checker": [
        {"prop": "prop_sparkle_gold", "anchor": "br-sparkle", "pos": (926.0, 356.0),
         "target": "w", "size": 118.0, "rot": 8.0},
    ],
    "chrome_sport": [
        {"prop": "prop_sparkle_gold", "anchor": "bl-sparkle", "pos": (130.0, 384.0),
         "target": "w", "size": 104.0, "rot": -8.0},
    ],
    "retro_extrude": [
        {"prop": "prop_teacup", "anchor": "br-teacup", "pos": (882.0, 336.0),
         "target": "w", "size": 150.0, "rot": 5.0},
    ],
    "pixel_bitmap": [],
}
RICH_STYLE_HALFTONE_SCREENS: Dict[str, int] = {
    "sticker_script": 2, "bubble_candy": 3, "block_checker": 2,
    "chrome_sport": 3, "retro_extrude": 2, "pixel_bitmap": 0,
}
RICH_STYLE_SCREEN_ANGLES: Dict[str, List[int]] = {
    "sticker_script": [15, 75], "bubble_candy": [15, 75, 45],
    "block_checker": [15, 75], "chrome_sport": [15, 75, 45],
    "retro_extrude": [15, 75], "pixel_bitmap": [],
}


def _bg_tier_norm(value) -> str:
    raw = str(value if value is not None else "clean").strip().lower()
    if raw in ("", "clean"):
        return "clean"
    if raw == "rich":
        return "rich"
    raise ValueError(f"bad bg_tier: {value!r}; expected 'clean' or 'rich'")


def _canonical_theme_key(theme: str) -> str:
    t = str(theme or "").strip()
    if not t:
        return "pccs_cherry_tea"
    if _acg_color is not None:
        try:
            return str(_acg_color.canonical_theme(t) or t)
        except Exception:
            pass
    return t


def _rich_chaikin(pts: List[tuple], iters: int = 1, closed: bool = True) -> List[tuple]:
    for _ in range(iters):
        out: List[tuple] = []
        n = len(pts)
        if n < 2:
            return pts
        rng = range(n) if closed else range(n - 1)
        for i in rng:
            p0, p1 = pts[i], pts[(i + 1) % n]
            out.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
            out.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
        pts = out
    return pts


def _rich_prop_backing(prop_id: str, vb: tuple) -> dict:
    """White die-cut sticker backing extracted from the source PNG alpha (cv2),
    with a clean rounded-rect fallback. Purely read-only on the asset folder."""
    if prop_id in _RICH_BACKING_CACHE:
        return _RICH_BACKING_CACHE[prop_id]
    vx, vy, vw, vh = vb
    png = _RICH_PROP_DIR / f"{prop_id}.png"
    res = None
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore
        from PIL import Image  # type: ignore
        im = Image.open(png).convert("RGBA")
        arr = np.asarray(im)
        ih, iw = arr.shape[:2]
        alpha = arr[..., 3]
        mask = (alpha >= 40).astype(np.uint8) * 255
        k = max(2, int(round(min(iw, ih) * 0.035)))
        pad = k + 2
        padded = np.zeros((ih + 2 * pad, iw + 2 * pad), np.uint8)
        padded[pad:pad + ih, pad:pad + iw] = mask
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1))
        dil = cv2.dilate(padded, kernel)
        cnts, _ = cv2.findContours(dil, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        sx, sy = vw / float(iw), vh / float(ih)
        dparts: List[str] = []
        minx = miny = 1e18
        maxx = maxy = -1e18
        kept = 0
        for c in cnts:
            if cv2.contourArea(c) < 40:
                continue
            ap = cv2.approxPolyDP(c, 1.4, True)
            pts = [((float(pt[0][0]) - pad) * sx + vx, (float(pt[0][1]) - pad) * sy + vy)
                   for pt in ap]
            if len(pts) < 3:
                continue
            sm = _rich_chaikin(pts, 1)
            if len(sm) < 3:
                continue
            for x, y in sm:
                if x < minx:
                    minx = x
                if x > maxx:
                    maxx = x
                if y < miny:
                    miny = y
                if y > maxy:
                    maxy = y
            dparts.append("M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in sm) + " Z")
            kept += 1
        if dparts:
            res = {"d": " ".join(dparts), "bbox": (minx, miny, maxx, maxy),
                   "source": "alpha-diecut", "contours": kept}
    except Exception:
        res = None
    if res is None:
        r = min(vw, vh) * 0.14
        x0, y0, x1, y1 = vx + vw * 0.02, vy + vh * 0.02, vx + vw * 0.98, vy + vh * 0.98
        d = (f"M {x0 + r:.1f} {y0:.1f} L {x1 - r:.1f} {y0:.1f} Q {x1:.1f} {y0:.1f} {x1:.1f} {y0 + r:.1f} "
             f"L {x1:.1f} {y1 - r:.1f} Q {x1:.1f} {y1:.1f} {x1 - r:.1f} {y1:.1f} "
             f"L {x0 + r:.1f} {y1:.1f} Q {x0:.1f} {y1:.1f} {x0:.1f} {y1 - r:.1f} "
             f"L {x0:.1f} {y0 + r:.1f} Q {x0:.1f} {y0:.1f} {x0 + r:.1f} {y0:.1f} Z")
        res = {"d": d, "bbox": (x0, y0, x1, y1), "source": "rounded-fallback", "contours": 1}
    _RICH_BACKING_CACHE[prop_id] = res
    return res


def _rich_load_svg_vectorize():
    """Read-only import of the stable svg_vectorize.redraw_svg interface.
    A parallel lane owns that file, so transient mid-write import failures
    back off 1s and retry."""
    global _RICH_SV_MODULE
    if _RICH_SV_MODULE is not None:
        return _RICH_SV_MODULE
    last_err = None
    for attempt in range(3):
        try:
            import svg_vectorize as _sv  # type: ignore
            _RICH_SV_MODULE = _sv
            return _sv
        except Exception as exc:
            last_err = exc
            if attempt < 2:
                time.sleep(_RICH_REDRAW_IMPORT_BACKOFF_S)
    raise RuntimeError(f"svg_vectorize import failed after retries: {last_err}")


def _rich_prop_cache_file(prop_id: str, theme_key: str, png: Path) -> Path:
    st = png.stat()
    # Include svg_vectorize.py mtime/size so a parallel-lane upgrade of the
    # redraw engine never serves stale cached prop SVGs.
    sv_path = Path(__file__).resolve().parent / "svg_vectorize.py"
    sv_sig = "none"
    try:
        sv_st = sv_path.stat()
        sv_sig = f"{sv_st.st_size}:{sv_st.st_mtime_ns}"
    except OSError:
        pass
    sig = (f"v2|{prop_id}|{st.st_size}|{st.st_mtime_ns}|{sv_sig}|"
           f"cel-vector|flat|{theme_key}")
    key = hashlib.sha1(sig.encode("utf-8")).hexdigest()[:16]
    return (Path(tempfile.gettempdir()) / "artboard_title_bg_rich_r10_cache" /
            f"{prop_id}__{theme_key}__{key}.svg")


def _rich_parse_prop_svg(svg_text: str) -> dict:
    m = re.search(r"<svg\b[^>]*>", svg_text)
    root_tag = m.group(0) if m else ""
    vb = None
    mv = re.search(r'viewBox="\s*([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)\s*"', root_tag)
    if mv:
        vb = tuple(float(mv.group(i)) for i in range(1, 5))
    else:
        mw = re.search(r'\bwidth="([0-9.]+)', root_tag)
        mh = re.search(r'\bheight="([0-9.]+)', root_tag)
        if mw and mh:
            vb = (0.0, 0.0, float(mw.group(1)), float(mh.group(1)))
    if vb is None:
        raise ValueError("rich prop svg missing viewBox")
    start = m.end() if m else 0
    end = svg_text.rfind("</svg>")
    inner = svg_text[start:end].strip() if end != -1 else svg_text
    m_eng = re.search(r'data-redraw-engine="([^"]+)"', root_tag)
    m_cc = re.search(r'data-color-count="(\d+)"', root_tag)
    return {"inner": inner, "vb": vb, "engine": m_eng.group(1) if m_eng else "",
            "paths": len(re.findall(r"<path\b", inner)),
            "color_count": int(m_cc.group(1)) if m_cc else 0}


def _rich_prop_vector(prop_id: str, theme_key: str) -> dict:
    """Theme-recolored Cel-Vector prop via svg_vectorize.redraw_svg (read-only),
    with in-memory LRU + tempfile disk cache for speed."""
    png = _RICH_PROP_DIR / f"{prop_id}.png"
    if not png.is_file():
        raise FileNotFoundError(f"rich prop PNG not found: {png}")
    st = png.stat()
    mem_key = (prop_id, theme_key, st.st_size, st.st_mtime_ns)
    with _RICH_PROP_LOCK:
        hit = _RICH_PROP_MEM_CACHE.get(mem_key)
        if hit is not None:
            _RICH_PROP_MEM_CACHE.move_to_end(mem_key)
            return hit
    cache_file = _rich_prop_cache_file(prop_id, theme_key, png)
    svg_text = None
    if cache_file.is_file():
        try:
            svg_text = cache_file.read_text(encoding="utf-8")
        except OSError:
            svg_text = None
    engine = ""
    if svg_text is None:
        sv = _rich_load_svg_vectorize()
        with tempfile.TemporaryDirectory(prefix="ab_title_rich_") as td:
            out_path = Path(td) / f"{prop_id}.svg"
            res = None
            last_err = None
            for attempt in range(2):
                try:
                    res = sv.redraw_svg(png, out_path, preset="cel-vector",
                                        blend_mode="flat", recolor_theme=theme_key)
                    break
                except Exception as exc:
                    last_err = exc
                    if attempt == 0:
                        time.sleep(_RICH_REDRAW_IMPORT_BACKOFF_S)
            if res is None or not out_path.is_file():
                raise RuntimeError(f"redraw_svg failed for {prop_id}/{theme_key}: {last_err}")
            svg_text = out_path.read_text(encoding="utf-8")
            engine = str(res.get("engine_used", "") or "")
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            tmp_file = cache_file.with_name(
                cache_file.name + f".{os.getpid()}.{threading.get_ident()}.tmp")
            tmp_file.write_text(svg_text, encoding="utf-8")
            os.replace(tmp_file, cache_file)
        except OSError:
            pass
    parsed = _rich_parse_prop_svg(svg_text)
    entry = {"prop_id": prop_id, "theme": theme_key, "inner": parsed["inner"],
             "vb": parsed["vb"], "engine": engine or parsed["engine"],
             "paths": parsed["paths"], "color_count": parsed["color_count"]}
    with _RICH_PROP_LOCK:
        _RICH_PROP_MEM_CACHE[mem_key] = entry
        _RICH_PROP_MEM_CACHE.move_to_end(mem_key)
        while len(_RICH_PROP_MEM_CACHE) > _RICH_PROP_CACHE_MAX:
            _RICH_PROP_MEM_CACHE.popitem(last=False)
    return entry


def _rich_namespace_svg(inner: str, ns_prefix: str) -> tuple:
    """Prefix every id in an embedded prop SVG and rewrite its references so
    clipPath/gradient/id collisions with the host title SVG are impossible."""
    ids = re.findall(r'\bid="([^"]+)"', inner)
    if not ids:
        return inner, 0
    mapping = {old: f"{ns_prefix}_{old}" for old in sorted(set(ids))}
    out = re.sub(r'(\bid=")([^"]+)(")',
                 lambda m: m.group(1) + mapping.get(m.group(2), m.group(2)) + m.group(3), inner)
    out = re.sub(r'(url\(#)([^)\s]+)(\))',
                 lambda m: m.group(1) + mapping.get(m.group(2), m.group(2)) + m.group(3), out)
    out = re.sub(r'((?:xlink:)?href="#)([^"]+)(")',
                 lambda m: m.group(1) + mapping.get(m.group(2), m.group(2)) + m.group(3), out)
    return out, len(mapping)


def _rich_frame_geom(style: str, w: int, h: int) -> dict:
    if style == "sticker_script":
        x0, y0, ww, hh = w * 0.075, h * 0.075, w * 0.85, h * 0.80
        rx = h * 0.105
        return {"x0": x0, "y0": y0, "x1": x0 + ww, "y1": y0 + hh, "ww": ww, "hh": hh,
                "rx": rx, "cx": w * 0.5, "cy": y0 + hh * 0.5}
    if style == "bubble_candy":
        x0, y0, x1, y1 = w * 0.065, h * 0.070, w * 0.935, h * 0.855
        return {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "rc": h * 0.105,
                "cx": (x0 + x1) * 0.5, "cy": (y0 + y1) * 0.5}
    if style == "block_checker":
        x0, y0, x1, y1 = w * 0.045, h * 0.115, w * 0.955, h * 0.795
        notch = min(w * 0.044, (y1 - y0) * 0.16)
        return {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "notch": notch,
                "rot": -2.5, "cx": w * 0.5, "cy": h * 0.47}
    if style == "chrome_sport":
        x0, y0, x1, y1 = w * 0.100, h * 0.070, w * 0.900, h * 0.860
        return {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "c": h * 0.075,
                "cx": (x0 + x1) * 0.5, "cy": (y0 + y1) * 0.5}
    if style == "retro_extrude":
        x0, y0, x1, y1 = w * 0.055, h * 0.085, w * 0.945, h * 0.865
        return {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "rc": h * 0.062,
                "cx": (x0 + x1) * 0.5, "cy": (y0 + y1) * 0.5}
    x0, y0, x1, y1 = w * 0.048, h * 0.072, w * 0.952, h * 0.862
    pu = max(6.0, float(round(h * 0.024)))
    return {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "pu": pu,
            "cx": (x0 + x1) * 0.5, "cy": (y0 + y1) * 0.5}


def _rich_anchor_center(style: str, anchor: str, g: dict, w: int, h: int) -> tuple:
    x0, y0, x1, y1 = g["x0"], g["y0"], g["x1"], g["y1"]
    if style == "sticker_script":
        return {"tl": (x0 + 20.0, y0 + 14.0), "tr": (x1 - 20.0, y0 + 14.0),
                "bl": (x0 + 20.0, y1 - 14.0), "br": (x1 - 20.0, y1 - 14.0)}[anchor]
    if style == "bubble_candy":
        return {"bl-wing": (x0 + 44.0, y1 - 70.0), "tr-wing": (x1 - 48.0, y0 + 112.0),
                "tl-wing": (x0 + 48.0, y0 + 112.0), "br-wing": (x1 - 44.0, y1 - 70.0)}[anchor]
    if style == "block_checker":
        return {"tl": (x0 + 50.0, y0 + 22.0), "tr": (x1 - 50.0, y0 + 22.0),
                "bl": (x0 + 50.0, y1 - 22.0), "br": (x1 - 48.0, y1 - 18.0)}[anchor]
    if style == "chrome_sport":
        cy = g["cy"]
        return {"left-wing": (x0 - 42.0, cy), "right-wing": (x1 + 42.0, cy),
                "tl": (x0 + 26.0, y0 + 26.0), "br": (x1 - 26.0, y1 - 26.0)}[anchor]
    if style == "retro_extrude":
        return {"bl": (x0 + 64.0, y1 - 30.0), "br": (x1 - 64.0, y1 - 30.0),
                "tl": (x0 + 52.0, y0 + 22.0), "tr": (x1 - 52.0, y0 + 22.0)}[anchor]
    return {"tl": (x0 + 32.0, y0 + 10.0), "tr": (x1 - 32.0, y0 + 10.0),
            "bl": (x0 + 32.0, y1 - 14.0), "br": (x1 - 32.0, y1 - 14.0)}[anchor]


def _rich_rect_intersects(a: tuple, b: tuple) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _rich_place_outside(cx: float, cy: float, hw: float, hh: float,
                        core: tuple, view_rect: Optional[tuple] = None,
                        gap: float = 1.5, vm: float = 1.0) -> Optional[tuple]:
    """Hard geometric gate: nudge a prop box (rotated extents hw/hh) until it
    is strictly outside the main-title safe box AND stays inside the expanded
    viewBox. Returns None when no candidate fits at this scale."""
    def _inside(box: tuple) -> bool:
        if view_rect is None:
            return True
        vx, vy, vw, vh = view_rect
        return (box[0] >= vx + vm and box[1] >= vy + vm and
                box[2] <= vx + vw - vm and box[3] <= vy + vh - vm)

    def _ok(ncx: float, ncy: float):
        nb = (ncx - hw, ncy - hh, ncx + hw, ncy + hh)
        if not _rich_rect_intersects(nb, core) and _inside(nb):
            return nb
        return None

    cands: List[tuple] = []
    nb = _ok(cx, cy)
    if nb is not None:
        cands.append((cx, cy))
    for ncx, ncy in (
        (core[0] - gap - hw, cy), (core[2] + gap + hw, cy),
        (cx, core[1] - gap - hh), (cx, core[3] + gap + hh),
        (core[0] - gap - hw, core[1] - gap - hh),
        (core[2] + gap + hw, core[1] - gap - hh),
        (core[0] - gap - hw, core[3] + gap + hh),
        (core[2] + gap + hw, core[3] + gap + hh),
    ):
        if _ok(ncx, ncy) is not None:
            cands.append((ncx, ncy))
    if not cands:
        return None
    ncx, ncy = min(cands, key=lambda c: (abs(c[0] - cx) + abs(c[1] - cy),
                                         abs(c[0] - cx), abs(c[1] - cy)))
    nb = _ok(ncx, ncy)
    if nb is None:
        raise RuntimeError(f"RICH_PROP_INTRUDES_TITLE: center={(ncx, ncy)} core={core}")
    return ncx, ncy, nb


def _rich_prop_element(style: str, g: dict, spec: dict, idx: int, p: Dict[str, str],
                       w: int, h: int, uid: str, core: tuple, theme_key: str,
                       view_rect: Optional[tuple] = None) -> tuple:
    prop_id = spec["prop"]
    anchor = spec.get("anchor", "tl")
    vec = _rich_prop_vector(prop_id, theme_key)
    vx, vy, vw, vh = vec["vb"]
    back = _rich_prop_backing(prop_id, vec["vb"])
    max_w, max_h = spec.get("box", (96.0, 96.0))
    s = min(float(max_w) / max(vw, 1.0), float(max_h) / max(vh, 1.0))
    cx, cy = _rich_anchor_center(style, anchor, g, w, h)
    rot = float(spec.get("rot", 0.0))
    vcx, vcy = vx + vw / 2.0, vy + vh / 2.0
    bx0, by0, bx1, by1 = back["bbox"]
    corners = [(bx0 - vcx, by0 - vcy), (bx1 - vcx, by0 - vcy),
               (bx1 - vcx, by1 - vcy), (bx0 - vcx, by1 - vcy)]
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    rxs = [x * ca - y * sa for x, y in corners]
    rys = [x * sa + y * ca for x, y in corners]
    ext_x = max(abs(v) for v in rxs) + 1.0 / max(s, 1e-6)
    ext_y = max(abs(v) for v in rys) + 1.0 / max(s, 1e-6)
    placed = None
    bbox = None
    for shrink in (1.0, 0.94, 0.88, 0.82, 0.76, 0.70, 0.64, 0.58):
        s_try = s * shrink
        res = _rich_place_outside(cx, cy, ext_x * s_try, ext_y * s_try, core,
                                  view_rect=view_rect)
        if res is not None:
            cx, cy, bbox = res
            s = s_try
            placed = True
            break
    if placed is None or bbox is None:
        raise RuntimeError(f"RICH_PROP_PLACEMENT_FAILED: {prop_id} core={core}")
    ns = f"{uid}_bg_richprop{idx}"
    inner_ns, nids = _rich_namespace_svg(vec["inner"], ns)
    edge = _darken_same_hue(p["primary"], 0.28)
    shadow_col = p.get("shadow", p.get("deep", p["primary"]))
    tf = (f"translate({cx:.2f},{cy:.2f}) rotate({rot:.2f}) scale({s:.5f}) "
          f"translate({-vcx:.2f},{-vcy:.2f})")
    shadow = (f'<g data-prop-part="shadow"><path d="{back["d"]}" fill="{shadow_col}" '
              f'opacity="0.18" transform="translate({2.6 / s:.2f},{3.8 / s:.2f})"/></g>')
    backing = (f'<g data-prop-part="sticker-backing"><path d="{back["d"]}" fill="#FFFFFF" '
               f'stroke="{edge}" stroke-width="{1.5 / s:.2f}" stroke-opacity="0.88" '
               f'stroke-linejoin="round"/></g>')
    cel = (f'<g data-prop-part="cel-vector" data-prop-recolor-theme="{theme_key}" '
           f'data-prop-engine="{vec["engine"]}" data-prop-paths="{vec["paths"]}" '
           f'data-prop-namespace="{ns}" data-prop-namespaced-ids="{nids}">'
           f'{inner_ns}</g>')
    out = (f'<g data-bg-part="rich-prop" data-prop-id="{prop_id}" data-prop-anchor="{anchor}" '
           f'data-prop-theme="{theme_key}" data-prop-safe="outside-title-core" '
           f'data-prop-bbox="{bbox[0]:.1f},{bbox[1]:.1f},{bbox[2]:.1f},{bbox[3]:.1f}" '
           f'data-prop-scale="{s:.4f}" data-prop-backing="{back["source"]}" '
           f'transform="{tf}">{shadow}{backing}{cel}</g>')
    meta = {"prop": prop_id, "anchor": anchor, "bbox": [round(v, 1) for v in bbox],
            "theme": theme_key, "scale": round(s, 4), "paths": vec["paths"],
            "namespace": ns, "namespaced_ids": nids, "backing": back["source"]}
    return out, meta


def _rich_field(cx: float, cy: float, radius: float, spacing: float, r_max: float,
                r_min: float = 0.85, shift: tuple = (0.0, 0.0), r_quant: float = 0.0) -> dict:
    return {"cx": cx, "cy": cy, "radius": radius, "spacing": spacing,
            "r_max": r_max, "r_min": r_min, "shift": shift, "r_quant": r_quant}


def _rich_halftone_dots(fld: dict, angle: float, ink: str, opacity: float,
                        clip_box: Optional[tuple] = None) -> str:
    """One flat halftone screen: solid <circle> dots on a rotated print lattice
    (15deg/45deg/75deg), radius tapering smoothly to zero away from its corner
    anchor. Pure flat fill, zero gradient/filter/specular."""
    cx, cy = fld["cx"], fld["cy"]
    radius = float(fld["radius"])
    spacing = float(fld["spacing"])
    r_max = float(fld["r_max"])
    r_min = float(fld.get("r_min", 0.85))
    ox, oy = fld.get("shift", (0.0, 0.0))
    r_quant = float(fld.get("r_quant", 0.0) or 0.0)
    a = math.radians(angle)
    ux, uy = math.cos(a), math.sin(a)
    vx, vy = -uy, ux
    corners = ((cx - radius, cy - radius), (cx + radius, cy - radius),
               (cx + radius, cy + radius), (cx - radius, cy + radius))
    us = [x * ux + y * uy for x, y in corners]
    vs = [x * vx + y * vy for x, y in corners]
    i0, i1 = math.floor(min(us) / spacing) - 1, math.ceil(max(us) / spacing) + 1
    j0, j1 = math.floor(min(vs) / spacing) - 1, math.ceil(max(vs) / spacing) + 1
    out: List[str] = []
    for i in range(i0, i1 + 1):
        for j in range(j0, j1 + 1):
            x = i * spacing * ux + j * spacing * vx + ox
            y = i * spacing * uy + j * spacing * vy + oy
            if clip_box is not None and not (
                    clip_box[0] - 2.0 <= x <= clip_box[2] + 2.0 and
                    clip_box[1] - 2.0 <= y <= clip_box[3] + 2.0):
                continue
            d = math.hypot(x - cx, y - cy)
            if d >= radius:
                continue
            t = d / radius
            r = r_max * ((1.0 - t) ** 1.32)
            if r_quant > 0.0:
                if r < r_quant * 0.72:
                    continue
                r = max(r_quant, round(r / r_quant) * r_quant)
            else:
                if r < r_min:
                    continue
                r = round(r, 2)
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.2f}" '
                       f'fill="{ink}" opacity="{opacity:.2f}"/>')
    return "".join(out)


def _rich_screen_group(sc: dict, clip_box: Optional[tuple] = None) -> str:
    body = "".join(_rich_halftone_dots(f, sc["angle"], sc["ink"], sc["opacity"], clip_box)
                   for f in sc["fields"])
    if not body:
        return ""
    n = body.count("<circle ")
    return (f'<g data-bg-part="halftone-screen" data-screen-angle="{sc["angle"]}" '
            f'data-ink="{sc["ink"]}" data-opacity="{sc["opacity"]:.2f}" '
            f'data-dot-count="{n}">{body}</g>')


def _rich_rgb_dist(c1: str, c2: str) -> float:
    a, b = _hex_rgb(c1), _hex_rgb(c2)
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def _rich_ensure_inks(inks: List[str], p: Dict[str, str]) -> List[str]:
    out: List[str] = []
    fallbacks = [p.get("deep", "#2B193D"), p.get("ink", "#2B193D"),
                 p.get("shadow", "#8E2458"), p.get("primary", "#FF6F95"), "#FFFFFF"]
    for c in inks:
        cand = c
        guard = 0
        while out and any(_rich_rgb_dist(cand, o) < 26.0 for o in out) and guard < len(fallbacks) * 2:
            cand = _mix_hex(cand, fallbacks[guard % len(fallbacks)], 0.22)
            guard += 1
        out.append(cand)
    return out


# ============================================================================
# V2.3.1 R11 — HERO THEME CENTERPIECE (decisive mega motif behind the title)
# ============================================================================
def _rich_ref_map(w: int, h: int) -> tuple:
    """Map the 1040x470 hero reference canvas into any (w, h) output,
    preserving aspect and centering the composition."""
    k = min(float(w) / HERO_REF_W, float(h) / HERO_REF_H)
    tx = float(w) * 0.5 - HERO_REF_W * 0.5 * k
    ty = float(h) * 0.5 - HERO_REF_H * 0.5 * k
    return k, tx, ty


def _hero_star_path(cx: float, cy: float, r: float, inner: float = 0.30,
                    points: int = 4, rot_deg: float = -90.0) -> str:
    pts = []
    for i in range(points * 2):
        ang = math.radians(rot_deg + i * 180.0 / points)
        rad = r if i % 2 == 0 else r * inner
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    return "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts) + " Z"


def _hero_arc_band(cx: float, cy: float, rx: float, ry: float, hw: float,
                   a0: float = -168.0, a1: float = -12.0, samples: int = 28) -> str:
    """Closed annular satin band along an upper elliptical arc (never an open stroke)."""
    outer, inner = [], []
    for i in range(samples + 1):
        ang = math.radians(a0 + (a1 - a0) * i / samples)
        outer.append((cx + (rx + hw) * math.cos(ang), cy + (ry + hw) * math.sin(ang)))
        inner.append((cx + (rx - hw) * math.cos(ang), cy + (ry - hw) * math.sin(ang)))
    pts = outer + inner[::-1]
    return "M " + " L ".join(f"{x:.2f} {y:.2f}" for x, y in pts) + " Z"


def _hero_ribbon_tail(sx: float, sy: float, ex: float, ey: float,
                      width: float, notch: float) -> tuple:
    """Symmetric swallowtail ribbon tail with a cream centre stripe."""
    dx, dy = ex - sx, ey - sy
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    hw = width / 2.0
    sl = (sx + nx * hw, sy + ny * hw)
    sr = (sx - nx * hw, sy - ny * hw)
    el = (ex + nx * hw, ey + ny * hw)
    er = (ex - nx * hw, ey - ny * hw)
    npt = (ex - ux * notch, ey - uy * notch)
    d = (f"M {sl[0]:.1f} {sl[1]:.1f} L {el[0]:.1f} {el[1]:.1f} "
         f"L {npt[0]:.1f} {npt[1]:.1f} L {er[0]:.1f} {er[1]:.1f} "
         f"L {sr[0]:.1f} {sr[1]:.1f} Z")
    sw = max(4.0, width * 0.16)
    st0 = (sx + nx * sw, sy + ny * sw)
    st1 = (sx - nx * sw, sy - ny * sw)
    et0 = (npt[0] + nx * sw * 0.55, npt[1] + ny * sw * 0.55)
    et1 = (npt[0] - nx * sw * 0.55, npt[1] - ny * sw * 0.55)
    stripe = (f"M {st0[0]:.1f} {st0[1]:.1f} L {et0[0]:.1f} {et0[1]:.1f} "
              f"L {et1[0]:.1f} {et1[1]:.1f} L {st1[0]:.1f} {st1[1]:.1f} Z")
    xs = [sl[0], sr[0], el[0], er[0], npt[0]]
    ys = [sl[1], sr[1], el[1], er[1], npt[1]]
    return d, stripe, (min(xs), min(ys), max(xs), max(ys))


def _rich_prop_sticker(prop_id: str, theme_key: str, p: Dict[str, str],
                       cx: float, cy: float, rot: float, s: float, eff_scale: float,
                       ns_prefix: str, edge_w: float = 1.5, shadow_op: float = 0.18,
                       attrs: str = "", flip_x: bool = False) -> tuple:
    """Render one theme-recolored Cel-Vector prop sticker with white die-cut
    backing + faint colour shadow in the parent coordinate space (canvas px).
    s = parent units per prop unit; eff_scale = final canvas px per prop unit.
    flip_x mirrors the prop horizontally (e.g. wand head upper-left)."""
    vec = _rich_prop_vector(prop_id, theme_key)
    vx, vy, vw, vh = vec["vb"]
    back = _rich_prop_backing(prop_id, vec["vb"])
    vcx, vcy = vx + vw / 2.0, vy + vh / 2.0
    bx0, by0, bx1, by1 = back["bbox"]
    corners = [(bx0 - vcx, by0 - vcy), (bx1 - vcx, by0 - vcy),
               (bx1 - vcx, by1 - vcy), (bx0 - vcx, by1 - vcy)]
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    sx_sign = -s if flip_x else s
    xs = [cx + (x * sx_sign * ca - y * s * sa) for x, y in corners]
    ys = [cy + (x * sx_sign * sa + y * s * ca) for x, y in corners]
    pad = 5.0
    bbox = (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)
    inner_ns, nids = _rich_namespace_svg(vec["inner"], ns_prefix)
    edge = _darken_same_hue(p["primary"], 0.28)
    shadow_col = p.get("shadow", p.get("deep", p["primary"]))
    scale_tf = f"scale({sx_sign:.5f},{s:.5f})" if flip_x else f"scale({s:.5f})"
    tf = (f"translate({cx:.2f},{cy:.2f}) rotate({rot:.2f}) {scale_tf} "
          f"translate({-vcx:.2f},{-vcy:.2f})")
    e = max(eff_scale, 1e-6)
    shadow = (f'<g data-prop-part="shadow"><path d="{back["d"]}" fill="{shadow_col}" '
              f'opacity="{shadow_op:.2f}" transform="translate({2.8 / e:.3f},{4.2 / e:.3f})"/></g>')
    backing = (f'<g data-prop-part="sticker-backing"><path d="{back["d"]}" fill="#FFFFFF" '
               f'stroke="{edge}" stroke-width="{edge_w / e:.3f}" stroke-opacity="0.88" '
               f'stroke-linejoin="round"/></g>')
    cel = (f'<g data-prop-part="cel-vector" data-prop-recolor-theme="{theme_key}" '
           f'data-prop-engine="{vec["engine"]}" data-prop-paths="{vec["paths"]}" '
           f'data-prop-namespace="{ns_prefix}" data-prop-namespaced-ids="{nids}">'
           f'{inner_ns}</g>')
    out = (f'<g {attrs} data-prop-id="{prop_id}" data-prop-theme="{theme_key}" '
           f'data-prop-bbox="{bbox[0]:.1f},{bbox[1]:.1f},{bbox[2]:.1f},{bbox[3]:.1f}" '
           f'data-prop-scale="{s:.5f}" data-prop-backing="{back["source"]}" '
           f'transform="{tf}">{shadow}{backing}{cel}</g>')
    meta = {"prop": prop_id, "theme": theme_key, "bbox": [round(v, 1) for v in bbox],
            "scale": round(s, 5), "paths": vec["paths"], "namespace": ns_prefix,
            "namespaced_ids": nids, "backing": back["source"]}
    return out, bbox, meta


def _hero_vec_sticker_script(p: Dict[str, str]) -> tuple:
    """Cherry tea party: a low, light symmetrical lace arch with a small gold
    crown at the apex — top-centre of the plaque, gently cupping the title."""
    cx, cy = 520.0, 152.0
    edge = _darken_same_hue(p["primary"], 0.30)
    rx, ry = 204.0, 88.0
    parts = ['<g data-hero-sub="lace-medallion">']
    for i in range(20):
        ang = math.radians(-166.0 + i * (152.0 / 19.0))
        px = cx + rx * math.cos(ang)
        py = cy + ry * math.sin(ang)
        pr = 12.5
        parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{pr:.1f}" fill="#FFFFFF" '
                     f'stroke="{edge}" stroke-width="2.4"/>')
        parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{pr * 0.42:.1f}" '
                     f'fill="{p["secondary"]}" opacity="0.90"/>')
    parts.append(f'<path d="{_hero_arc_band(cx, cy, rx, ry, 9.5)}" fill="#FFFFFF"/>')
    parts.append(f'<path d="{_hero_arc_band(cx, cy, rx, ry, 3.8)}" fill="{p["primary"]}"/>')
    parts.append(f'<path d="{_hero_arc_band(cx, cy, rx, ry, 1.1)}" fill="{p["gold"]}"/>')
    for i in range(14):
        ang = math.radians(-160.0 + i * (140.0 / 13.0))
        dxp = cx + (rx + 2.0) * math.cos(ang)
        dyp = cy + (ry + 2.0) * math.sin(ang)
        parts.append(f'<circle cx="{dxp:.1f}" cy="{dyp:.1f}" r="2.0" fill="{p["gold"]}"/>')
    for dx, dy, rj in ((-58.0, -38.0, 6.0), (0.0, -50.0, 8.2), (58.0, -38.0, 6.0)):
        parts.append(f'<circle cx="{cx + dx:.1f}" cy="{cy + dy:.1f}" r="{rj:.1f}" fill="#FFFFFF" '
                     f'stroke="{edge}" stroke-width="1.6"/>')
        parts.append(f'<circle cx="{cx + dx:.1f}" cy="{cy + dy:.1f}" r="{rj * 0.46:.1f}" fill="{p["gold"]}"/>')
    apex_y = cy - ry
    cw, ch = 34.0, 16.0
    crown_d = (f"M {cx - cw:.1f} {apex_y - 4:.1f} L {cx - cw - 3:.1f} {apex_y - ch - 12:.1f} "
               f"L {cx - cw * 0.45:.1f} {apex_y - ch + 2:.1f} L {cx:.1f} {apex_y - ch - 20:.1f} "
               f"L {cx + cw * 0.45:.1f} {apex_y - ch + 2:.1f} L {cx + cw + 3:.1f} {apex_y - ch - 12:.1f} "
               f"L {cx + cw:.1f} {apex_y - 4:.1f} Z")
    parts.append(f'<g data-hero-sub="crown">'
                 f'<path d="{crown_d}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="11" stroke-linejoin="round"/>'
                 f'<path d="{crown_d}" fill="{p["gold"]}" stroke="{edge}" stroke-width="2.2" stroke-linejoin="round"/>'
                 f'<circle cx="{cx - cw * 0.45:.1f}" cy="{apex_y - ch + 2:.1f}" r="3.8" fill="{p["accent"]}" stroke="#FFFFFF" stroke-width="1.1"/>'
                 f'<circle cx="{cx + cw * 0.45:.1f}" cy="{apex_y - ch + 2:.1f}" r="3.8" fill="{p["accent"]}" stroke="#FFFFFF" stroke-width="1.1"/>'
                 f'<circle cx="{cx:.1f}" cy="{apex_y - ch - 16:.1f}" r="4.6" fill="{p["primary"]}" stroke="#FFFFFF" stroke-width="1.4"/></g>')
    parts.append('</g>')
    bbox = (cx - rx - 12.5 - 2.5, apex_y - ch - 22.0 - 4.0,
            cx + rx + 12.5 + 2.5, cy + 14.0)
    return "".join(parts), bbox


def _hero_vec_bubble_candy(p: Dict[str, str]) -> tuple:
    """Magical girl: tilted star-orbit ring wrapping the cloud badge plus two
    compact feathered wing swooshes flanking the title."""
    cx, cy = 520.0, 205.0
    edge = _darken_same_hue(p["primary"], 0.30)
    rot = -10.0
    rx, ry = 372.0, 168.0
    irx, iry = 342.0, 140.0
    blades = [
        ("M 676 200 C 760 158 846 140 924 148 C 860 170 796 194 702 224 Z",
         _mix_hex(p["primary"], "#FFFFFF", 0.42)),
        ("M 690 212 C 780 192 862 190 926 204 C 862 216 790 228 698 240 Z",
         p["primary"]),
        ("M 682 236 C 764 244 842 262 914 292 C 842 290 764 280 674 258 Z",
         p["leaf"]),
    ]
    under = "".join(f'<path d="{d}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="14" '
                    f'stroke-linejoin="round"/>' for d, _ in blades)
    colored = "".join(f'<path d="{d}" fill="{c}" stroke="{edge}" stroke-width="2.4" '
                      f'stroke-linejoin="round"/>' for d, c in blades)
    wing = f'<g>{under}{colored}</g>'
    orb = (f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="#FFFFFF" stroke-width="17"/>'
           f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="{p["primary"]}" stroke-width="4.8"/>'
           f'<ellipse cx="{cx}" cy="{cy}" rx="{irx}" ry="{iry}" fill="none" stroke="{p["leaf"]}" '
           f'stroke-width="3.0" stroke-dasharray="13 10" stroke-linecap="round"/>')
    nodes = []
    for i in range(8):
        ang = math.radians(i * 45.0 + 20.0)
        nx = cx + irx * math.cos(ang)
        ny = cy + iry * math.sin(ang)
        nodes.append(f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="4.6" fill="{p["gold"]}" '
                     f'stroke="{edge}" stroke-width="1.2"/>')
    for ang_deg, rr in ((-10, 15), (80, 12), (170, 15), (260, 12)):
        ang = math.radians(ang_deg)
        stx = cx + rx * math.cos(ang)
        sty = cy + ry * math.sin(ang)
        sd = _hero_star_path(stx, sty, rr, 0.26)
        nodes.append(f'<path d="{sd}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="7" stroke-linejoin="round"/>'
                     f'<path d="{sd}" fill="{p["highlight"]}" stroke="{p["primary"]}" stroke-width="1.8" stroke-linejoin="round"/>')
    magic = (f'<g data-hero-sub="magic-ring" data-orbit-rot="{rot:.1f}" '
             f'transform="rotate({rot:.1f} {cx:.1f} {cy:.1f})">{orb}{"".join(nodes)}</g>')
    parts = (
        '<g data-hero-sub="star-ring">'
        f'<g data-hero-sub="wing-right">{wing}</g>'
        f'<g data-hero-sub="wing-left" transform="translate({HERO_REF_W:.0f},0) scale(-1,1)">{wing}</g>'
        f'{magic}</g>')
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    ehw = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2) + 10.0
    ehh = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2) + 10.0
    x0 = min(cx - ehw, HERO_REF_W - 926.0 - 9.0)
    x1 = max(cx + ehw, 926.0 + 9.0)
    y0 = min(cy - ehh, 140.0 - 8.0)
    y1 = max(cy + ehh, 292.0 + 8.0)
    return parts, (x0, y0, x1, y1)


def _hero_vec_block_checker(p: Dict[str, str]) -> tuple:
    """Twin-star night voyage: elegant -10deg double orbit hugging the
    swallowtail pennant, twin stars at lower-left / upper-right."""
    cx, cy = 520.0, 218.0
    rot = -10.0
    edge = _darken_same_hue(p["primary"], 0.30)
    rx, ry = 336.0, 150.0
    irx, iry = 290.0, 118.0
    star_r = 60.0
    parts = [f'<g data-hero-sub="twin-orbit" data-orbit-rot="{rot:.1f}" '
             f'data-orbit-rx="{rx:.0f}" data-orbit-ry="{ry:.0f}" '
             f'transform="rotate({rot:.1f} {cx:.1f} {cy:.1f})">']
    parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="#FFFFFF" stroke-width="16"/>')
    parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{irx}" ry="{iry}" fill="none" stroke="#FFFFFF" stroke-width="11"/>')
    parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="{p["primary"]}" stroke-width="4.8"/>')
    parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{irx}" ry="{iry}" fill="none" stroke="{p["gold"]}" '
                 f'stroke-width="3.0" stroke-dasharray="14 10" stroke-linecap="round"/>')
    for i in range(8):
        ang = math.radians(i * 45.0 + 12.0)
        bx = cx + irx * math.cos(ang)
        by = cy + iry * math.sin(ang)
        parts.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="4.4" fill="{p["secondary"]}" '
                     f'stroke="{edge}" stroke-width="1.2"/>')
    for sx in (cx - rx, cx + rx):
        sd = _hero_star_path(sx, cy, star_r * 1.04, 0.30)
        sd_in = _hero_star_path(sx, cy, star_r * 0.48, 0.32)
        parts.append(f'<g data-hero-sub="twin-star">'
                     f'<path d="{sd}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="15" stroke-linejoin="round"/>'
                     f'<path d="{sd}" fill="{p["gold"]}" stroke="{edge}" stroke-width="2.6" stroke-linejoin="round"/>'
                     f'<path d="{sd}" transform="rotate(180 {sx:.1f} {cy:.1f})" fill="{p["highlight"]}" opacity="0.55"/>'
                     f'<path d="{sd_in}" fill="{p["highlight"]}"/>'
                     f'<circle cx="{sx:.1f}" cy="{cy:.1f}" r="{star_r * 0.20:.1f}" fill="{p["primary"]}" stroke="{edge}" stroke-width="1.4"/></g>')
    parts.append('</g>')
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    ehw = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2) + 8.5
    ehh = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2) + 8.5
    sr = star_r * 1.04 + 8.5
    xs = [cx - ehw, cx + ehw]
    ys = [cy - ehh, cy + ehh]
    for sx in (cx - rx, cx + rx):
        dx = sx - cx
        px = cx + dx * ca
        py = cy + dx * sa
        xs += [px - sr, px + sr]
        ys += [py - sr, py + sr]
    return "".join(parts), (min(xs), min(ys), max(xs), max(ys))


def _hero_vec_chrome_sport(p: Dict[str, str]) -> tuple:
    """Sky ribbon: compact chrome halo (r=196) + streamlined metal wings whose
    tips align with the title's first/last letter outer edges."""
    edge = _darken_same_hue(p["primary"], 0.32)
    blades = [
        ("M 668 196 C 756 158 846 136 926 144 C 862 168 798 192 696 222 Z",
         _mix_hex(p["primary"], "#FFFFFF", 0.42)),
        ("M 680 208 C 774 190 866 188 932 202 C 864 216 786 228 688 240 Z",
         p["primary"]),
        ("M 670 234 C 760 242 846 262 922 294 C 844 292 758 280 660 258 Z",
         p["deep"]),
    ]
    under = "".join(f'<path d="{d}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="16" '
                    f'stroke-linejoin="round"/>' for d, _ in blades)
    colored = "".join(f'<path d="{d}" fill="{c}" stroke="{edge}" stroke-width="2.6" '
                      f'stroke-linejoin="round"/>' for d, c in blades)
    streaks = (
        '<path d="M 716 200 C 786 172 846 152 902 146 C 850 162 788 184 726 208 Z" fill="#FFFFFF" opacity="0.55"/>'
        '<path d="M 724 220 C 790 208 850 202 908 202 C 850 212 790 220 728 230 Z" fill="#FFFFFF" opacity="0.50"/>'
        '<path d="M 712 248 C 774 252 834 264 888 280 C 830 272 772 264 714 256 Z" fill="#FFFFFF" opacity="0.30"/>'
    )
    wing = f'<g>{under}{colored}{streaks}</g>'
    hcx, hcy, hr = 520.0, 220.0, 196.0
    halo = (f'<circle cx="{hcx}" cy="{hcy}" r="{hr}" fill="none" stroke="#FFFFFF" stroke-width="24"/>'
            f'<circle cx="{hcx}" cy="{hcy}" r="{hr}" fill="none" stroke="{p["primary"]}" stroke-width="7.5"/>'
            f'<circle cx="{hcx}" cy="{hcy}" r="{hr - 4.5}" fill="none" stroke="{edge}" '
            f'stroke-width="2.0" opacity="0.85"/>'
            f'<circle cx="{hcx}" cy="{hcy}" r="{hr - 24}" fill="none" stroke="{p["accent"]}" '
            f'stroke-width="3.0" stroke-dasharray="2 14" stroke-linecap="round"/>')
    nodes = []
    for ang_deg in (-90, 0, 90, 180):
        ang = math.radians(ang_deg)
        sx = hcx + hr * math.cos(ang)
        sy = hcy + hr * math.sin(ang)
        sd = _hero_star_path(sx, sy, 17.0, 0.28)
        nodes.append(f'<path d="{sd}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="9" stroke-linejoin="round"/>'
                     f'<path d="{sd}" fill="{p["gold"]}" stroke="{edge}" stroke-width="2.0" stroke-linejoin="round"/>'
                     f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="3.6" fill="{p["accent"]}"/>')
    ex, ey, er = 142.0, 380.0, 18.0
    nodes.append(f'<g data-hero-sub="echo-star-ring">'
                 f'<circle cx="{ex}" cy="{ey}" r="{er}" fill="none" stroke="#FFFFFF" stroke-width="8"/>'
                 f'<circle cx="{ex}" cy="{ey}" r="{er}" fill="none" stroke="{p["primary"]}" stroke-width="2.6"/>'
                 f'<path d="{_hero_star_path(ex, ey, 12.0, 0.28)}" fill="{p["gold"]}" stroke="{edge}" stroke-width="1.4" stroke-linejoin="round"/></g>')
    parts = ('<g data-hero-sub="metal-wings">'
             f'<g data-hero-sub="wing-right">{wing}</g>'
             f'<g data-hero-sub="wing-left" transform="translate({HERO_REF_W:.0f},0) scale(-1,1)">{wing}</g>'
             f'<g data-hero-sub="chrome-halo-ring">{halo}{"".join(nodes)}</g>'
             '</g>')
    bbox = (min(HERO_REF_W - 932.0 - 8.0, hcx - hr - 12.0, ex - er - 4.0),
            min(144.0 - 8.0, hcy - hr - 12.0),
            max(932.0 + 8.0, hcx + hr + 12.0),
            max(294.0 + 8.0, hcy + hr + 12.0, ey + er + 4.0))
    return parts, bbox


def _hero_vec_retro_extrude(p: Dict[str, str]) -> tuple:
    """Slow bloom: compact vintage sunburst + two short swallowtail ribbons
    hanging from the rosette wax-seal at the ticket's left arc notch."""
    cx, cy = 52.0, 200.0
    parts = ['<g data-hero-sub="sunburst-rays">']
    n_rays = 16
    r0, r1 = 74.0, 118.0
    half = math.radians(7.0)
    for i in range(n_rays):
        ang = math.radians(i * 360.0 / n_rays - 90.0)
        a0, a1 = ang - half, ang + half
        x0a, y0a = cx + r0 * math.cos(a0), cy + r0 * math.sin(a0)
        x0b, y0b = cx + r0 * math.cos(a1), cy + r0 * math.sin(a1)
        x1b, y1b = cx + r1 * math.cos(a1), cy + r1 * math.sin(a1)
        x1a, y1a = cx + r1 * math.cos(a0), cy + r1 * math.sin(a0)
        ray_d = (f"M {x0a:.1f} {y0a:.1f} L {x1a:.1f} {y1a:.1f} "
                 f"L {x1b:.1f} {y1b:.1f} L {x0b:.1f} {y0b:.1f} Z")
        col = p["gold"] if i % 2 == 0 else _mix_hex(p["primary"], "#FFFFFF", 0.42)
        parts.append(f'<path d="{ray_d}" fill="{col}" stroke="#FFFFFF" stroke-width="2.4" stroke-linejoin="round"/>')
    parts.append('</g>')
    parts.append('<g data-hero-sub="ribbon-tails">')
    tails = [(cx - 16.0, cy + 76.0, cx - 48.0, cy + 166.0, 46.0, 20.0),
             (cx + 14.0, cy + 76.0, cx + 4.0, cy + 158.0, 44.0, 18.0)]
    tx0 = ty0 = 1e9
    tx1 = ty1 = -1e9
    for sx, sy, ex, ey, wd, nt in tails:
        d, stripe, bb = _hero_ribbon_tail(sx, sy, ex, ey, wd, nt)
        tx0 = min(tx0, bb[0] - 8.0); ty0 = min(ty0, bb[1] - 8.0)
        tx1 = max(tx1, bb[2] + 8.0); ty1 = max(ty1, bb[3] + 8.0)
        parts.append(f'<path d="{d}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="12" stroke-linejoin="round"/>')
        parts.append(f'<path d="{d}" fill="{p["primary"]}" stroke="{p["deep"]}" stroke-width="2.4" stroke-linejoin="round"/>')
        parts.append(f'<path d="{stripe}" fill="{p["cream"]}" opacity="0.92"/>')
    parts.append('</g>')
    x0 = min(cx - r1 - 4.0, tx0)
    y0 = min(cy - r1 - 4.0, ty0)
    x1 = max(cx + r1 + 4.0, tx1)
    y1 = max(cy + r1 + 4.0, ty1)
    return "".join(parts), (x0, y0, x1, y1)


def _pixel_layout_metrics(text: str, handles: list, w: int, h: int,
                          grid_h: int, emblem: bool = True) -> dict:
    """Exact integer-grid metrics of the pixel title renderer, so R12 rich
    bitmap ornaments share the title's own pixel grid (step = cell)."""
    gap = 2
    total_cols = 0
    for ch in text:
        if ch.isspace():
            total_cols += 2
            continue
        picked = None
        for hnd in handles:
            if ord(ch) not in hnd["cmap"]:
                continue
            try:
                cells, cols, rows = _pixel_grid(ch, hnd["path"], grid_h, threshold=150)
            except Exception:
                continue
            if cells:
                picked = cols
                break
        if picked is None:
            continue
        total_cols += picked + gap
    total_cols = max(1, total_cols - gap)
    if emblem:
        cell = max(3.0, min(w * 0.80 / max(total_cols, 1), h * 0.48 / grid_h))
        ox = (w - total_cols * cell) / 2.0
        oy = h * 0.44 - (grid_h * cell) / 2.0
    else:
        cell = max(3.0, min(w * 0.88 / max(total_cols, 1), h * 0.60 / grid_h))
        ox = (w - total_cols * cell) / 2.0
        oy = h * 0.485 - (grid_h * cell) / 2.0
    return {"cell": float(cell), "ox": float(ox), "oy": float(oy),
            "total_cols": int(total_cols), "grid_h": int(grid_h), "emblem": bool(emblem)}


def _hero_vector_struct(style: str, p: Dict[str, str]) -> tuple:
    fn = {
        "sticker_script": _hero_vec_sticker_script,
        "bubble_candy": _hero_vec_bubble_candy,
        "block_checker": _hero_vec_block_checker,
        "chrome_sport": _hero_vec_chrome_sport,
        "retro_extrude": _hero_vec_retro_extrude,
    }.get(style)
    if fn is None:
        return "", None
    return fn(p)


def _expand_viewbox_for_hero(svg: str, w: int, h: int, pad: float = 10.0) -> str:
    """R11: expand the root viewBox so the hero motif + accent props are 100%
    inside the viewport (never cropped), preserving the canvas aspect ratio.
    No-op when the SVG has no hero motif (clean tier stays byte-identical)."""
    if 'data-bg-part="hero-motif"' not in svg:
        return svg
    boxes = []
    m = re.search(r'data-hero-bbox="([^"]+)"', svg)
    if m:
        try:
            boxes.append([float(v) for v in m.group(1).split(",")])
        except ValueError:
            pass
    for mm in re.finditer(r'data-prop-bbox="([^"]+)"', svg):
        try:
            boxes.append([float(v) for v in mm.group(1).split(",")])
        except ValueError:
            pass
    if not boxes:
        return svg
    tm = re.search(r"<svg\b[^>]*>", svg)
    if not tm:
        return svg
    tag = tm.group(0)
    vm = re.search(r'viewBox="\s*([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)\s*"', tag)
    if not vm:
        return svg
    vx, vy, vw, vh = (float(vm.group(i)) for i in range(1, 5))
    x0, y0, x1, y1 = vx, vy, vx + vw, vy + vh
    need_x0 = min(b[0] for b in boxes) - pad
    need_y0 = min(b[1] for b in boxes) - pad
    need_x1 = max(b[2] for b in boxes) + pad
    need_y1 = max(b[3] for b in boxes) + pad
    nx0, ny0 = min(x0, need_x0), min(y0, need_y0)
    nx1, ny1 = max(x1, need_x1), max(y1, need_y1)
    ar = float(w) / max(float(h), 1.0)
    cur = (nx1 - nx0) / max(ny1 - ny0, 1e-6)
    if cur < ar:
        add = ((ny1 - ny0) * ar - (nx1 - nx0)) / 2.0
        nx0 -= add
        nx1 += add
    elif cur > ar:
        add = ((nx1 - nx0) / ar - (ny1 - ny0)) / 2.0
        ny0 -= add
        ny1 += add
    grew = nx0 < x0 - 1e-6 or ny0 < y0 - 1e-6 or nx1 > x1 + 1e-6 or ny1 > y1 + 1e-6
    new_tag = re.sub(r'viewBox="[^"]*"',
                     f'viewBox="{nx0:.2f} {ny0:.2f} {nx1 - nx0:.2f} {ny1 - ny0:.2f}"', tag)
    if grew and "data-viewbox-hero-expanded" not in new_tag:
        new_tag = (new_tag[:-1] +
                   f' data-viewbox-hero-expanded="true" data-viewbox-hero-pad="{int(round(pad))}">')
    return svg[:tm.start()] + new_tag + svg[tm.end():]


def _pixel_rect_runs(cells: set, ox: float, oy: float, cell: float, fill: str,
                     opacity: Optional[float] = None) -> str:
    """Render cell sets as integer-grid horizontal rect runs (one <rect> per run)."""
    if not cells:
        return ""
    op = f' opacity="{opacity:.2f}"' if opacity is not None else ""
    out = []
    for c0, c1, r in _merge_pixel_runs(sorted(cells)):
        out.append(f'<rect x="{ox + c0 * cell:.2f}" y="{oy + r * cell:.2f}" '
                   f'width="{(c1 - c0 + 1) * cell:.2f}" height="{cell:.2f}" '
                   f'fill="{fill}"{op}/>')
    return "".join(out)


def _pixel_pat_cells(pattern: list, c0: int, r0: int) -> dict:
    out: Dict[str, set] = {}
    for ri, line in enumerate(pattern):
        for ci, ch in enumerate(line):
            if ch != ".":
                out.setdefault(ch, set()).add((c0 + ci, r0 + ri))
    return out


def _pixel_rich_decor(p: Dict[str, str], w: int, h: int, uid: str, g: dict,
                      metrics: Optional[dict], theme_key: str,
                      title_rect: Optional[tuple]) -> tuple:
    """R12 pixel-style rich tier: 100% integer pixel-grid ornaments sharing the
    title's own cell step (crown top emblem, side wings, hearts + cross stars,
    gilded corner brackets / inner dash frame, restrained corner stardust).
    Zero Cel-Vector props, zero giant heart, zero halftone circles, zero matte."""
    p = _ensure_art_tokens(p)
    if not metrics:
        return "", {}
    cell = float(metrics["cell"]); ox = float(metrics["ox"]); oy = float(metrics["oy"])
    cols = int(metrics["total_cols"]); rows = int(metrics["grid_h"])
    cc = cols // 2
    gold = p.get("gold", "#FFE775"); sec = p.get("secondary", "#7FE5FF")
    pri = p.get("primary", "#FF79BC"); hi = p.get("highlight", "#FFFFFF")
    deep_gold = _mix_hex(gold, p.get("accent", "#FFE775"), 0.38)

    def runs(cells, fill, opacity=None):
        return _pixel_rect_runs(cells, ox, oy, cell, fill, opacity)

    parts = []
    pu = float(g.get("pu", 11.0))
    c_in0 = int(round((g["x0"] + 2 * pu - ox) / cell))
    r_in0 = int(round((g["y0"] + 2 * pu - oy) / cell))
    c_in1 = int(round((g["x1"] - 2 * pu - ox) / cell))
    r_in1 = int(round((g["y1"] - 2 * pu - oy) / cell))
    bracket, corners = set(), set()
    for cx0, sx in ((c_in0, 1), (c_in1, -1)):
        for ry0, sy in ((r_in0, 1), (r_in1, -1)):
            corners.add((cx0, ry0))
            for k in range(4):
                bracket.add((cx0 + sx * k, ry0))
                bracket.add((cx0, ry0 + sy * k))
    parts.append(f'<g data-pixel-part="corner-bracket">{runs(bracket, gold)}{runs(corners, hi)}</g>')
    dash_top, dash_bot = set(), set()
    for c in range(c_in0 + 5, c_in1 - 4):
        if abs(c - cc) > 7 and (c - c_in0) % 5 in (0, 1, 2):
            dash_top.add((c, r_in0))
    for c in range(c_in0 + 4, c_in1 - 3):
        if abs(c - cc) > 30 and (c - c_in0) % 6 in (0, 1, 2, 3):
            dash_bot.add((c, r_in1))
    parts.append(f'<g data-pixel-part="inner-frame">{runs(dash_top, gold)}{runs(dash_bot, sec)}</g>')
    ccells = _pixel_pat_cells(["..#..#..#", ".#######.", "#########", "##o###o##",
                               "#########", "#########", "sssssssss"], cc - 4, -9)
    parts.append(f'<g data-pixel-part="crown" data-pixel-grid-cell="{cell:.5f}">'
                 f'{runs(ccells.get("#", set()), gold)}{runs(ccells.get("o", set()), pri)}'
                 f'{runs(ccells.get("s", set()), deep_gold)}'
                 f'{runs({(cc, -9), (cc - 4, -8), (cc + 4, -8)}, hi)}</g>')
    wc = _pixel_pat_cells(["##......", "####....", ".#####..", "..######",
                           "...#####", "..####..", ".##....."], 0, 0).get("#", set())
    lw = {(c - 9, 8 + r) for c, r in wc}
    rw = {(cols + 1 + (7 - c), 8 + r) for c, r in wc}
    whi = {(0, 0), (1, 0), (0, 1), (1, 1)}
    wgd = {(6, 2), (7, 2), (6, 3), (7, 3), (6, 4), (7, 4)}
    parts.append(f'<g data-pixel-part="wing-left">{runs(lw, sec)}'
                 f'{runs({(c - 9, 8 + r) for c, r in whi}, hi)}'
                 f'{runs({(c - 9, 8 + r) for c, r in wgd}, gold)}</g>')
    parts.append(f'<g data-pixel-part="wing-right">{runs(rw, sec)}'
                 f'{runs({(cols + 1 + (7 - c), 8 + r) for c, r in whi}, hi)}'
                 f'{runs({(cols + 1 + (7 - c), 8 + r) for c, r in wgd}, gold)}</g>')
    hc = _pixel_pat_cells([".##.##.", "#######", "#######", ".#####.", "..###.."], 0, 0).get("#", set())
    lh = {(6 + c, 41 + r) for c, r in hc}
    rh = {(cols - 7 - c, 41 + r) for c, r in hc}
    parts.append(f'<g data-pixel-part="heart-left">{runs(lh, pri)}'
                 f'{runs({(7, 42), (8, 42), (7, 43)}, hi)}</g>')
    parts.append(f'<g data-pixel-part="heart-right">{runs(rh, pri)}'
                 f'{runs({(cols - 8, 42), (cols - 9, 42), (cols - 8, 43)}, hi)}</g>')
    sc = _pixel_pat_cells(["..#..", "..#..", "#####", "..#..", "..#.."], 0, 0).get("#", set())
    nc = _pixel_pat_cells(["#.#", ".#.", "#.#"], 0, 0).get("#", set())
    stars = ({(17 + c, 41 + r) for c, r in sc} | {(cols - 21 + c, 41 + r) for c, r in sc}
             | {(cc - 16 + c, -7 + r) for c, r in nc} | {(cc + 14 + c, -7 + r) for c, r in nc})
    centers = {(19, 43), (cols - 19, 43), (cc - 15, -6), (cc + 15, -6)}
    parts.append(f'<g data-pixel-part="star-sparkles">{runs(stars, gold)}{runs(centers, hi)}</g>')
    dust = []
    zones = [(c_in0 + 8, cc - 22, -8, -4), (cc + 16, c_in1 - 8, -8, -4),
             (23, 38, 41, 45), (cols - 38, cols - 23, 41, 45)]
    seed = 0x5EED1234
    for zi, (x0, x1, y0, y1) in enumerate(zones):
        count = 0
        while count < 9:
            seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
            if (seed >> 16) % 100 >= 22:
                continue
            c = x0 + ((seed >> 8) % max(1, x1 - x0 + 1))
            r = y0 + (seed % max(1, y1 - y0 + 1))
            if (c, r) in bracket or (c, r) in dash_top or (c, r) in dash_bot:
                continue
            dust.append((c, r, zi, count)); count += 1
    dust_colors = (gold, sec, pri)
    dust_parts = []
    for di, (col, op) in enumerate(((gold, 0.48), (sec, 0.42), (pri, 0.34))):
        cells = {(c, r) for c, r, zi, cnt in dust if (zi + cnt) % 3 == di}
        dust_parts.append(runs(cells, col, op))
    parts.append(f'<g data-pixel-part="stardust" data-stardust-colors="3">{"".join(dust_parts)}</g>')
    html = (f'<g data-bg-part="pixel-rich-decor" data-pixel-rich="true" '
            f'data-pixel-grid="{cols}x{rows}" data-pixel-step="{cell:.5f}" '
            f'data-pixel-origin="{ox:.2f},{oy:.2f}" data-pixel-rich-version="r12" '
            f'shape-rendering="crispEdges">' + "".join(parts) + '</g>')
    core = tuple(float(v) for v in title_rect) if title_rect else (
        ox, oy, ox + cols * cell, oy + rows * cell)
    meta = {
        "pixel_rich": True, "pixel_grid_attr": f"{cols}x{rows}",
        "pixel_step": round(cell, 5), "pixel_origin_attr": f"{ox:.2f},{oy:.2f}",
        "screens": 0, "screen_angles": [], "inks": [],
        "props": [], "props_attr": "", "prop_bboxes": {}, "prop_meta": [],
        "hero": None, "hero_bbox_attr": "", "hero_coverage_h": 0.0,
        "hero_coverage_w": 0.0, "hero_props_attr": "", "halftone_dots": 0,
        "core_bbox": [round(v, 1) for v in core],
        "core_bbox_attr": f"{core[0]:.1f},{core[1]:.1f},{core[2]:.1f},{core[3]:.1f}",
        "theme_key": theme_key,
    }
    return html, meta


def _bg_rich_decorate(style: str, p: Dict[str, str], w: int, h: int, uid: str,
                      title_rect: Optional[tuple], theme_key: str,
                      view_rect: Optional[tuple] = None,
                      pixel_metrics: Optional[dict] = None) -> tuple:
    """Build the R12 rich augmentation: <=3 pop-flat halftone corner screens
    (clipped to the R9 emblem interior) + a linked commercial hero composition
    (asymmetric prop anchor + signature vector structure, behind the title in
    data-layer="bg") + restrained secondary accent props. Pixel style uses a
    100% integer-grid bitmap ornament system instead (no halftone / props)."""
    if title_rect is None:
        title_rect = (w * 0.18, h * 0.18, w * 0.82, h * 0.82)
    core = tuple(float(v) for v in title_rect)
    g = _rich_frame_geom(style, w, h)
    if style == "pixel_bitmap":
        decor_html, meta = _pixel_rich_decor(p, w, h, uid, g, pixel_metrics, theme_key, core)
        return [], decor_html, meta
    defs: List[str] = []
    clip_id = f"{uid}_bg_rich_ht_clip"
    clip_def = ""
    clip_transform = ""
    gold = p.get("gold", p.get("secondary", p["primary"]))
    screens: List[dict] = []

    if style == "sticker_script":
        x0, y0, x1, y1 = g["x0"], g["y0"], g["x1"], g["y1"]
        ins = 15.0
        clip_def = (f'<rect x="{x0 + ins:.1f}" y="{y0 + ins:.1f}" '
                    f'width="{x1 - x0 - 2 * ins:.1f}" height="{y1 - y0 - 2 * ins:.1f}" '
                    f'rx="{max(8.0, g["rx"] - 12.0):.1f}"/>')
        ax, ay = x0 + 27.0, y0 + 27.0
        R = min(155.0, max(96.0, min(w, h) * 0.33))
        inks = _rich_ensure_inks([_mix_hex(p["primary"], "#FFFFFF", 0.34),
                                  _mix_hex(gold, "#FFFFFF", 0.24)], p)
        screens = [
            {"angle": 15, "ink": inks[0], "opacity": 0.78, "fields": [
                _rich_field(ax, ay, R, 15.5, 5.8),
                _rich_field(x1 - 27.0, y1 - 27.0, R, 15.5, 5.8)]},
            {"angle": 75, "ink": inks[1], "opacity": 0.80, "fields": [
                _rich_field(x1 - 27.0, ay, R * 0.94, 15.5, 5.4),
                _rich_field(ax, y1 - 27.0, R * 0.94, 15.5, 5.4)]},
        ]
    elif style == "bubble_candy":
        x0, y0, x1, y1 = g["x0"], g["y0"], g["x1"], g["y1"]
        ins = 18.0
        cloud_clip_d = _bg_r9_cloud_path(x0 + ins, y0 + ins, x1 - ins, y1 - ins,
                                         max(16.0, g["rc"] - 12.0), 4, 4, 1, h * 0.030)
        clip_def = f'<path d="{cloud_clip_d}"/>'
        p_tl = (x0 + 68.0, y0 + 58.0)
        p_tr = (x1 - 68.0, y0 + 58.0)
        p_bl = (x0 + 68.0, y1 - 62.0)
        p_br = (x1 - 68.0, y1 - 62.0)
        R = min(140.0, max(92.0, h * 0.28))
        inks = _rich_ensure_inks([
            _mix_hex(p["primary"], "#FFFFFF", 0.30),
            _mix_hex(p["leaf"], "#FFFFFF", 0.26),
            _mix_hex(p["cream"], gold, 0.45)], p)
        screens = [
            {"angle": 15, "ink": inks[0], "opacity": 0.74,
             "fields": [_rich_field(*p_tl, R, 15.0, 5.5), _rich_field(*p_br, R, 15.0, 5.5)]},
            {"angle": 75, "ink": inks[1], "opacity": 0.72,
             "fields": [_rich_field(*p_tr, R * 0.96, 15.0, 5.3),
                        _rich_field(*p_bl, R * 0.96, 15.0, 5.3)]},
            {"angle": 45, "ink": inks[2], "opacity": 0.86,
             "fields": [_rich_field(*p_tl, R * 0.78, 17.5, 4.4, shift=(2.4, 1.8)),
                        _rich_field(*p_br, R * 0.78, 17.5, 4.4, shift=(2.4, 1.8))]},
        ]
    elif style == "block_checker":
        x0, y0, x1, y1 = g["x0"], g["y0"], g["x1"], g["y1"]
        notch = g["notch"]
        ins = 15.0
        cxm, cym, rot = g["cx"], g["cy"], g["rot"]
        clip_transform = f'transform="rotate({rot} {cxm:.1f} {cym:.1f})"'
        sw_clip_d = _bg_r9_swallowtail_path(x0 + ins, y0 + ins, x1 - ins, y1 - ins,
                                            max(10.0, notch - ins))
        clip_def = f'<path d="{sw_clip_d}" {clip_transform}/>'
        ym = (y0 + y1) * 0.5
        ax = x0 + notch * 0.35 + 12.0
        bx = x1 - notch * 0.35 - 12.0
        R = max(64.0, min(140.0, min(core[0] - ax - 4.0, bx - core[2] - 4.0)))
        inks = _rich_ensure_inks([
            _mix_hex(p["accent"], "#FFFFFF", 0.34),
            _mix_hex(gold, "#FFFFFF", 0.24)], p)
        screens = [
            {"angle": 15, "ink": inks[0], "opacity": 0.78, "fields": [
                _rich_field(ax, ym, R, 11.5, 6.2),
                _rich_field(bx, ym, R, 11.5, 6.2)]},
            {"angle": 75, "ink": inks[1], "opacity": 0.80, "fields": [
                _rich_field(ax, ym, R, 11.5, 6.0, shift=(3.0, 1.8)),
                _rich_field(bx, ym, R, 11.5, 6.0, shift=(3.0, 1.8))]},
        ]
    elif style == "chrome_sport":
        x0, y0, x1, y1 = g["x0"], g["y0"], g["x1"], g["y1"]
        ins = 18.0
        ch_clip_d = _bg_r9_chamfer_path(x0 + ins, y0 + ins, x1 - ins, y1 - ins,
                                        max(10.0, g["c"] - 9.0))
        clip_def = f'<path d="{ch_clip_d}"/>'
        p_tl = (x0 + ins + 24.0, y0 + ins + 24.0)
        p_tr = (x1 - ins - 24.0, y0 + ins + 24.0)
        p_bl = (x0 + ins + 24.0, y1 - ins - 24.0)
        p_br = (x1 - ins - 24.0, y1 - ins - 24.0)
        R = min(132.0, max(90.0, h * 0.26))
        violet_src = _hue_shift_hex(p["primary"], 70.0, 0.92, 0.02)
        inks = _rich_ensure_inks([
            _mix_hex(p["primary"], "#FFFFFF", 0.10),
            _mix_hex(violet_src, p["accent"], 0.28),
            _mix_hex("#FFFFFF", p["primary"], 0.16)], p)
        screens = [
            {"angle": 15, "ink": inks[0], "opacity": 0.70,
             "fields": [_rich_field(*p_tl, R, 15.0, 5.4), _rich_field(*p_br, R, 15.0, 5.4)]},
            {"angle": 75, "ink": inks[1], "opacity": 0.72,
             "fields": [_rich_field(*p_tr, R * 0.94, 15.0, 5.2),
                        _rich_field(*p_bl, R * 0.94, 15.0, 5.2)]},
            {"angle": 45, "ink": inks[2], "opacity": 0.82,
             "fields": [_rich_field(*p_tl, R * 0.80, 16.5, 4.5, shift=(2.2, -1.6)),
                        _rich_field(*p_br, R * 0.80, 16.5, 4.5, shift=(2.2, -1.6))]},
        ]
    elif style == "retro_extrude":
        x0, y0, x1, y1 = g["x0"], g["y0"], g["x1"], g["y1"]
        ins = 16.0
        tk_clip_d = _bg_r9_ticket_path(x0 + ins, y0 + ins, x1 - ins, y1 - ins,
                                       max(10.0, g["rc"] - 4.0))
        clip_def = f'<path d="{tk_clip_d}"/>'
        p_tl = (x0 + 44.0, y0 + 46.0)
        p_tr = (x1 - 44.0, y0 + 46.0)
        p_bl = (x0 + 44.0, y1 - 46.0)
        p_br = (x1 - 44.0, y1 - 46.0)
        R = min(145.0, max(100.0, h * 0.30))
        inks = _rich_ensure_inks([
            _mix_hex(p["primary"], "#FFFFFF", 0.28),
            _mix_hex(p["accent"], "#FFFFFF", 0.24)], p)
        screens = [
            {"angle": 15, "ink": inks[0], "opacity": 0.74,
             "fields": [_rich_field(*p_tl, R, 15.0, 5.6), _rich_field(*p_br, R, 15.0, 5.6)]},
            {"angle": 75, "ink": inks[1], "opacity": 0.76,
             "fields": [_rich_field(*p_tr, R * 0.94, 15.0, 5.3),
                        _rich_field(*p_bl, R * 0.94, 15.0, 5.3)]},
        ]
    else:  # pixel_bitmap
        x0, y0, x1, y1 = g["x0"], g["y0"], g["x1"], g["y1"]
        pu = g["pu"]
        ins = pu * 1.6
        px_clip_d = _bg_r9_stepped_rect_path(x0 + ins, y0 + ins, x1 - ins, y1 - ins, pu, 2)
        clip_def = f'<path d="{px_clip_d}"/>'
        p_tl = (x0 + 44.0, y0 + 44.0)
        p_tr = (x1 - 44.0, y0 + 44.0)
        p_bl = (x0 + 44.0, y1 - 44.0)
        p_br = (x1 - 44.0, y1 - 44.0)
        R = min(120.0, max(80.0, h * 0.24))
        rq = max(1.25, round(h * 0.0032 * 2.0) / 2.0)
        inks = _rich_ensure_inks([
            _mix_hex(p["primary"], "#FFFFFF", 0.22),
            _mix_hex(p["secondary"], "#FFFFFF", 0.18),
            _mix_hex(p["accent"], "#FFFFFF", 0.16)], p)
        screens = [
            {"angle": 15, "ink": inks[0], "opacity": 0.74,
             "fields": [_rich_field(*p_tl, R, 13.0, 7.5, r_quant=rq),
                        _rich_field(*p_br, R, 13.0, 7.5, r_quant=rq)]},
            {"angle": 75, "ink": inks[1], "opacity": 0.74,
             "fields": [_rich_field(*p_tr, R * 0.94, 13.0, 7.5, r_quant=rq),
                        _rich_field(*p_bl, R * 0.94, 13.0, 7.5, r_quant=rq)]},
            {"angle": 45, "ink": inks[2], "opacity": 0.80,
             "fields": [_rich_field(*p_tl, R * 0.78, 15.0, 7.5, shift=(2.0, 2.0), r_quant=rq),
                        _rich_field(*p_tr, R * 0.78, 15.0, 7.5, shift=(2.0, 2.0), r_quant=rq)]},
        ]

    defs.append(f'<clipPath id="{clip_id}">{clip_def}</clipPath>')
    clip_box = (g["x0"], g["y0"], g["x1"], g["y1"])
    screen_html = "".join(_rich_screen_group(sc, clip_box=clip_box) for sc in screens)
    dot_count = screen_html.count("<circle ")
    tf_attr = f' {clip_transform}' if clip_transform else ""
    halftone_html = (
        f'<g data-bg-part="halftone-field" data-bg-halftone="pop-flat" '
        f'data-halftone-mode="pop-flat-dots" data-bg-halftone-screens="{len(screens)}" '
        f'data-halftone-dots="{dot_count}" clip-path="url(#{clip_id})">'
        f'<g data-bg-part="halftone-screens"{tf_attr}>{screen_html}</g></g>')
    # ---- R11 Hero Theme Centerpiece (seated behind the title, inside bg) ----
    k, tx, ty = _rich_ref_map(w, h)
    hero_spec = RICH_STYLE_HERO.get(style, {"vector": "", "props": []})
    vec_html_ref, vec_bbox_ref = _hero_vector_struct(style, p)
    hero_parts: List[str] = []
    if vec_html_ref:
        hero_parts.append(
            f'<g data-hero-part="{hero_spec.get("vector", "structure")}" '
            f'data-hero-layer-role="back-structure" '
            f'transform="translate({tx:.2f},{ty:.2f}) scale({k:.5f})">{vec_html_ref}</g>')
    hero_canvas_boxes: List[tuple] = []
    if vec_bbox_ref is not None:
        vb0, vb1, vb2, vb3 = vec_bbox_ref
        hero_canvas_boxes.append((tx + vb0 * k, ty + vb1 * k, tx + vb2 * k, ty + vb3 * k))
    hero_props_meta: List[dict] = []
    hero_props_attr: List[str] = []
    for idx, spec in enumerate(hero_spec.get("props", [])):
        prop_id = spec["prop"]
        vec = _rich_prop_vector(prop_id, theme_key)
        back = _rich_prop_backing(prop_id, vec["vb"])
        bx0, by0, bx1, by1 = back["bbox"]
        bw, bh = bx1 - bx0, by1 - by0
        target_ref = float(spec["size"])
        s_canvas = (target_ref * k) / (bw if spec.get("target", "w") == "w" else bh)
        cx_c = tx + float(spec["pos"][0]) * k
        cy_c = ty + float(spec["pos"][1]) * k
        rot = float(spec.get("rot", 0.0))
        ns = f"{uid}_bg_heroprop{idx}"
        attrs = (f'data-bg-part="hero-prop" data-hero-prop="{prop_id}" '
                 f'data-hero-prop-role="hero" '
                 f'data-hero-prop-target="{spec.get("target", "w")}:{target_ref:.0f}"')
        ph, pbbox, pm = _rich_prop_sticker(
            prop_id, theme_key, p, cx_c, cy_c, rot, s_canvas, s_canvas,
            ns, edge_w=2.2, shadow_op=0.20, attrs=attrs,
            flip_x=bool(spec.get("flip_x", False)))
        hero_parts.append(ph)
        hero_canvas_boxes.append(pbbox)
        pm.update({"role": "hero", "anchor": "hero",
                   "target": spec.get("target", "w"), "target_size_ref": target_ref,
                   "size_w": round(pbbox[2] - pbbox[0], 1),
                   "size_h": round(pbbox[3] - pbbox[1], 1), "rot": rot,
                   "flip_x": bool(spec.get("flip_x", False))})
        hero_props_meta.append(pm)
        hero_props_attr.append(f"{prop_id}@hero")

    hx0 = min(b[0] for b in hero_canvas_boxes)
    hy0 = min(b[1] for b in hero_canvas_boxes)
    hx1 = max(b[2] for b in hero_canvas_boxes)
    hy1 = max(b[3] for b in hero_canvas_boxes)
    hcov_h = (hy1 - hy0) / float(h)
    hcov_w = (hx1 - hx0) / float(w)
    breaks: List[str] = []
    if hy0 < g["y0"] - 2.0:
        breaks.append("top")
    if hy1 > g["y1"] + 2.0:
        breaks.append("bottom")
    if hx0 < g["x0"] - 2.0:
        breaks.append("left")
    if hx1 > g["x1"] + 2.0:
        breaks.append("right")
    hero_bbox_attr = f"{hx0:.1f},{hy0:.1f},{hx1:.1f},{hy1:.1f}"
    hero_props_attr = ",".join(hero_props_attr)
    hero_html = (
        f'<g data-bg-part="hero-motif" data-hero-style="{style}" '
        f'data-hero-vector="{hero_spec.get("vector", "")}" '
        f'data-hero-theme="{theme_key}" data-hero-bbox="{hero_bbox_attr}" '
        f'data-hero-coverage-h="{hcov_h:.4f}" data-hero-coverage-w="{hcov_w:.4f}" '
        f'data-hero-breaks-frame="{",".join(breaks)}" '
        f'data-hero-layer="bg-behind-title" data-hero-under-title="true" '
        f'data-hero-props="{html.escape(hero_props_attr, quote=True)}">'
        + "".join(hero_parts) + '</g>')

    # ---- secondary accent props (corner echoes, still under the title layer) ----
    props_html: List[str] = []
    props_meta: List[dict] = []
    secondary_attr_parts: List[str] = []
    for idx, spec in enumerate(RICH_STYLE_PROPS.get(style, [])):
        prop_id = spec["prop"]
        anchor = spec.get("anchor", "accent")
        vec = _rich_prop_vector(prop_id, theme_key)
        back = _rich_prop_backing(prop_id, vec["vb"])
        bx0, by0, bx1, by1 = back["bbox"]
        bw, bh = bx1 - bx0, by1 - by0
        target_ref = float(spec["size"])
        s_canvas = (target_ref * k) / (bw if spec.get("target", "w") == "w" else bh)
        cx_c = tx + float(spec["pos"][0]) * k
        cy_c = ty + float(spec["pos"][1]) * k
        rot = float(spec.get("rot", 0.0))
        ns = f"{uid}_bg_richprop{idx}"
        attrs = (f'data-bg-part="rich-prop" data-prop-anchor="{anchor}" '
                 f'data-prop-role="secondary" data-prop-safe="background-under-title-layer"')
        ph, pbbox, pm = _rich_prop_sticker(
            prop_id, theme_key, p, cx_c, cy_c, rot, s_canvas, s_canvas,
            ns, edge_w=1.8, shadow_op=0.18, attrs=attrs)
        props_html.append(ph)
        props_meta.append(pm)
        secondary_attr_parts.append(f"{prop_id}@{anchor}")
    props_wrap = (f'<g data-bg-part="rich-props" data-prop-count="{len(props_meta)}" '
                  f'data-prop-recolor="cel-vector-flat">' + "".join(props_html) + '</g>')
    all_props_attr = ",".join(([hero_props_attr] if hero_props_attr else []) + secondary_attr_parts)
    meta = {
        "screens": len(screens),
        "screen_angles": [int(sc["angle"]) for sc in screens],
        "inks": [sc["ink"] for sc in screens],
        "props": [pm["prop"] for pm in hero_props_meta] + [pm["prop"] for pm in props_meta],
        "props_attr": all_props_attr,
        "prop_bboxes": {pm["prop"]: pm["bbox"] for pm in props_meta},
        "prop_meta": props_meta,
        "hero": {
            "style": style,
            "vector": hero_spec.get("vector", ""),
            "bbox": [round(v, 1) for v in (hx0, hy0, hx1, hy1)],
            "bbox_attr": hero_bbox_attr,
            "coverage_h": round(hcov_h, 4),
            "coverage_w": round(hcov_w, 4),
            "breaks_frame": breaks,
            "props_attr": hero_props_attr,
            "props": hero_props_meta,
            "prop_bboxes": {pm["prop"]: pm["bbox"] for pm in hero_props_meta},
            "ref_scale": round(k, 5),
            "ref_offset": [round(tx, 2), round(ty, 2)],
        },
        "hero_bbox_attr": hero_bbox_attr,
        "hero_coverage_h": round(hcov_h, 4),
        "hero_coverage_w": round(hcov_w, 4),
        "hero_props_attr": hero_props_attr,
        "core_bbox": [round(v, 1) for v in core],
        "core_bbox_attr": f"{core[0]:.1f},{core[1]:.1f},{core[2]:.1f},{core[3]:.1f}",
        "halftone_dots": dot_count,
        "theme_key": theme_key,
    }
    return defs, halftone_html + hero_html + props_wrap, meta


_BG_V7_FN = {"sticker_script": _bg_sticker_v7, "bubble_candy": _bg_bubble_v7,
             "block_checker": _bg_block_v7, "chrome_sport": _bg_chrome_v7,
             "retro_extrude": _bg_retro_v7, "pixel_bitmap": _bg_pixel_v7}


def _bg_layer_v3_with_meta(style: str, p: Dict[str, str], w: int, h: int, uid: str,
                           outline: bool, bg_tier: str = "clean",
                           title_rect: Optional[tuple] = None, theme_key: str = "",
                           view_rect: Optional[tuple] = None,
                           pixel_metrics: Optional[dict] = None) -> tuple:
    fn = _BG_V7_FN.get(style)
    if fn is None:
        return [], "", {}
    defs, svg = fn(p, w, h, uid, outline)
    tier = _bg_tier_norm(bg_tier)
    if tier != "rich" or outline:
        return defs, svg, {}
    extra_defs, extra_html, meta = _bg_rich_decorate(
        style, p, w, h, uid, title_rect, theme_key, view_rect=view_rect,
        pixel_metrics=pixel_metrics)
    if not extra_html:
        return defs, svg, {}
    tag_end = svg.find(">")
    if tag_end < 0 or not svg.rstrip().endswith("</g>"):
        return defs, svg, {}
    open_tag = svg[:tag_end]
    if 'data-bg-tier=' not in open_tag:
        open_tag += (f' data-bg-tier="rich" data-bg-halftone-screens="{meta["screens"]}" '
                     f'data-bg-props="{html.escape(meta["props_attr"], quote=True)}"')
        if meta.get("hero"):
            open_tag += (f' data-bg-hero="true" '
                         f'data-bg-hero-props="{html.escape(meta["hero_props_attr"], quote=True)}" '
                         f'data-bg-hero-bbox="{meta["hero_bbox_attr"]}" '
                         f'data-bg-hero-coverage-h="{meta["hero_coverage_h"]:.3f}"')
        elif meta.get("pixel_rich"):
            open_tag += (f' data-bg-hero="false" data-pixel-rich="true" '
                         f'data-bg-pixel-grid="{meta["pixel_grid_attr"]}" '
                         f'data-bg-pixel-step="{meta["pixel_step"]:.5f}" '
                         f'data-bg-pixel-origin="{meta["pixel_origin_attr"]}"')
    tail = svg[tag_end:svg.rfind("</g>")]
    svg_rich = open_tag + tail + extra_html + "</g>"
    return defs + extra_defs, svg_rich, meta


def _bg_layer_v3(style: str, p: Dict[str, str], w: int, h: int, uid: str, outline: bool,
                 bg_tier: str = "clean", title_rect: Optional[tuple] = None,
                 theme_key: str = "", view_rect: Optional[tuple] = None,
                 pixel_metrics: Optional[dict] = None) -> tuple:
    # V7/R9 structured emblem backgrounds; rich tier augments per style
    # (R12: linked commercial composition; pixel: integer-grid bitmap ornaments).
    defs, svg, _meta = _bg_layer_v3_with_meta(
        style, p, w, h, uid, outline, bg_tier=bg_tier, title_rect=title_rect,
        theme_key=theme_key, view_rect=view_rect, pixel_metrics=pixel_metrics)
    return defs, svg


def _quad_band_path(p0: tuple, pc: tuple, p1: tuple, w_mid: float, w_end: float, samples: int = 22) -> str:
    """Constant-width (tapered ends) satin band along a quadratic curve, via normal offset."""
    left, right = [], []
    for i in range(samples + 1):
        t = i / samples
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * pc[0] + t * t * p1[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * pc[1] + t * t * p1[1]
        tx = 2 * (1 - t) * (pc[0] - p0[0]) + 2 * t * (p1[0] - pc[0])
        ty = 2 * (1 - t) * (pc[1] - p0[1]) + 2 * t * (p1[1] - pc[1])
        ln = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / ln, tx / ln
        hw = w_mid * (0.35 + 0.65 * math.sin(math.pi * t) ** 0.5) * (w_end / max(w_mid, 0.01) + (1 - w_end / max(w_mid, 0.01)) * math.sin(math.pi * t) ** 0.4)
        left.append((x + nx * hw, y + ny * hw))
        right.append((x - nx * hw, y - ny * hw))
    pts = left + right[::-1]
    return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z"


def _fg_layer_v3(style: str, p: Dict[str, str], w: int, h: int, uid: str, bounds: tuple, fs: float,
                 rng: random.Random, subtitle: str, outline: bool, items: List[dict],
                 stamp: str = "") -> tuple:
    """V6 restrained foreground: outline-anchored sparkles + optional micro stamp only.

    V5's fg_occluder (ribbons / tape / pill / cubes clipping glyph strokes) and
    the universal round LIMITED ball are removed. Zero-visual compat groups keep
    legacy structural tokens for locked tests (data-v6="removed"). Default
    stamp="" renders no stamp at all; an explicit --stamp draws a small diamond
    micro-seal sharing the title material (never a cheap round ball).
    """
    defs: List[str] = []
    x0, y0, x1, y1 = bounds
    dw, dh = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
    parts: List[str] = []
    star_specs = [
        (p["highlight"], p["secondary"], p["accent"]),
        (p["cream"], p["primary"], p["primary"]),
        (p["secondary"], p["primary"], p["accent"]),
        ("#FFFFFF", p["highlight"], p["primary"]),
        (p["highlight"], p["accent"], p["leaf"]),
    ]
    if not outline:
        defs.append(f'<filter id="{uid}_fg_glow" x="-90%" y="-90%" width="280%" height="280%">'
                    f'<feGaussianBlur stdDeviation="3.2"/></filter>')
        defs.append(f'<filter id="{uid}_fg_glow_soft" x="-60%" y="-60%" width="220%" height="220%">'
                    f'<feGaussianBlur stdDeviation="4.4"/></filter>')
        for i, (c0, c1, c2) in enumerate(star_specs):
            defs.append(_radial_gradient(f"{uid}_fg_star{i}", [(0, c0), (0.44, c1), (1, c2)],
                                         cx="38%", cy="32%", r="76%"))
        if stamp:
            defs.append(_linear_gradient(f"{uid}_fg_stampfill",
                                         [(0, p["highlight"]), (0.45, p["primary"]), (1, p["accent"])],
                                         x1="0%", y1="0%", x2="100%", y2="100%"))

    # --- 1) sparkles anchored to real glyph outer-contour highlight peaks ---
    bbs = []
    for it in items or []:
        try:
            bb = _item_actual_bbox(it)
            if bb and bb[2] > bb[0] and bb[3] > bb[1]:
                bbs.append(bb)
        except Exception:
            continue
    if bbs:
        b0, bN = bbs[0], bbs[-1]
        w0, h0 = b0[2] - b0[0], b0[3] - b0[1]
        wN, hN = bN[2] - bN[0], bN[3] - bN[1]
        star_pts = [
            (b0[0] + w0 * 0.04, b0[1] + h0 * 0.06, fs * 0.185),
            (bN[2] - wN * 0.05, bN[1] + hN * 0.03, fs * 0.140),
            (x1 + dw * 0.015, b0[1] + h0 * 0.48, fs * 0.105),
            (b0[0] - dw * 0.008, b0[3] - h0 * 0.05, fs * 0.085),
            (x0 + dw * 0.44, y0 - dh * 0.015, fs * 0.070),
        ]
    else:
        star_pts = [
            (x0 - dw * 0.03, y0 + dh * 0.10, fs * 0.19),
            (x0 + dw * 0.84, y0 - dh * 0.08, fs * 0.14),
            (x0 - dw * 0.01, y0 + dh * 0.82, fs * 0.09),
            (x1 + dw * 0.015, y1 - dh * 0.16, fs * 0.16),
            (x0 + dw * 0.30, y0 - dh * 0.10, fs * 0.07),
        ]
    sp = []
    for i, (sx0, sy0, sr) in enumerate(star_pts):
        sx = sx0 + rng.uniform(-0.006, 0.006) * dw
        sy = sy0 + rng.uniform(-0.008, 0.008) * dh
        if outline:
            sp.append(f'<path d="{_sparkle_path(sx, sy, sr)}" fill="#FFFFFF" stroke="#111111" '
                      f'stroke-width="2"/>')
            continue
        c2 = star_specs[i % 5][2]
        gid = f"{uid}_fg_star{i % 5}"
        stk = _darken_same_hue(c2, 0.22)
        sp.append(
            f'<g data-deco-group="sparkle">'
            f'<path d="{_sparkle_path(sx, sy, sr * 1.12)}" fill="{c2}" opacity="0.46" '
            f'filter="url(#{uid}_fg_glow)"/>'
            f'<path d="{_sparkle_path(sx + 2, sy + 3, sr)}" fill="{p["shadow"]}" opacity="0.14"/>'
            f'<path d="{_sparkle_path(sx, sy, sr)}" fill="url(#{gid})" stroke="{stk}" '
            f'stroke-width="{min(0.8, max(0.45, sr * 0.03)):.2f}" stroke-opacity="0.45" data-deco="star"/>'
            f'<path d="{_sparkle_path(sx, sy, sr * 0.42)}" fill="#FFFFFF" opacity="0.72"/>'
            f'<circle cx="{sx - sr * 0.24:.1f}" cy="{sy - sr * 0.26:.1f}" r="{max(1.4, sr * 0.12):.1f}" '
            f'fill="#FFFFFF" data-crystal="true"/></g>')
    parts.append(f'<g data-ab-id="{uid}_fg_sparkles" data-layer-part="sparkles">{"".join(sp)}</g>')

    # --- 2) V6: occluders removed (zero visual elements; legacy token kept for locked tests) ---
    parts.append(f'<g data-ab-id="{uid}_fg_occluder" data-layer-part="occluder" '
                 f'data-v6="removed" data-empty="true"></g>')

    # --- 3) optional micro diamond stamp (explicit --stamp only; default = none) ---
    if not stamp:
        seal = (f'<g data-ab-id="{uid}_fg_badge" data-layer-part="badge" data-v6="removed" '
                f'data-stamp-opt-in="LIMITED"></g>')
    else:
        lab = html.escape(str(stamp))
        r = min(max(fs * 0.24, 14.0), 54.0)
        bx, by = w - w * 0.075, h * 0.17
        pts = (f"{bx:.1f},{by - r:.1f} {bx + r:.1f},{by:.1f} "
               f"{bx:.1f},{by + r:.1f} {bx - r:.1f},{by:.1f}")
        if outline:
            seal = (f'<g data-ab-id="{uid}_fg_badge" data-layer-part="badge" data-v6="micro-stamp" '
                    f'transform="rotate(8 {bx:.1f} {by:.1f})">'
                    f'<polygon points="{pts}" fill="#FFFFFF" stroke="#111111" stroke-width="2.4"/>'
                    f'<path d="{_sparkle_path(bx, by, r * 0.48)}" fill="#111111"/></g>')
        else:
            seal = (
                f'<g data-ab-id="{uid}_fg_badge" data-layer-part="badge" data-v6="micro-stamp" '
                f'transform="rotate(8 {bx:.1f} {by:.1f})">'
                f'<polygon points="{bx + 2:.1f},{by - r + 3:.1f} {bx + r + 2:.1f},{by + 3:.1f} '
                f'{bx + 2:.1f},{by + r + 3:.1f} {bx - r + 2:.1f},{by + 3:.1f}" '
                f'fill="{p["shadow"]}" opacity="0.26"/>'
                f'<polygon points="{pts}" fill="url(#{uid}_fg_stampfill)" stroke="#FFFFFF" '
                f'stroke-width="2.2"/>'
                f'<polygon points="{bx:.1f},{by - r * 0.74:.1f} {bx + r * 0.74:.1f},{by:.1f} '
                f'{bx:.1f},{by + r * 0.74:.1f} {bx - r * 0.74:.1f},{by:.1f}" fill="none" '
                f'stroke="{p["highlight"]}" stroke-width="1.2" opacity="0.65"/>'
                f'<path d="{_sparkle_path(bx, by - r * 0.04, r * 0.44)}" fill="#FFFFFF" opacity="0.82"/>'
                f'<circle cx="{bx - r * 0.14:.1f}" cy="{by - r * 0.16:.1f}" r="{max(1.2, r * 0.08):.1f}" '
                f'fill="#FFFFFF" data-crystal="true"/>'
                f'<text x="{bx:.1f}" y="{by + r + max(9.0, r * 0.42):.1f}" text-anchor="middle" '
                f'font-family="Montserrat,Arial,sans-serif" font-size="{max(8.0, r * 0.34):.1f}" '
                f'font-weight="800" letter-spacing="{max(0.8, r * 0.07):.1f}" '
                f'fill="{p["deep"]}">{lab}</text></g>')
    parts.append(seal)
    svg = (f'<g data-layer="fg" data-composition-part="foreground" data-ab-id="{uid}_fg" '
           f'data-fg-style="v6-sparkle-anchored" data-occluder="removed" '
           f'data-stamp="{html.escape(str(stamp), quote=True)}">'
           + "".join(parts) + "</g>")
    return defs, svg


# R13 foreground interleaving: signature props sit ABOVE the title layer
# (data-layer="fg" after data-layer="mid") and cover 8-22 % of the title
# bounding box. Each spec: corner tl/tr/bl/br/left/right, target overlap ratio
# of the title bbox, prop shoulder size as a fraction of the bbox dimension.
R13_FG_INTERLEAVE: Dict[str, List[Dict]] = {
    "sticker_script": [
        {"prop": "prop_bow_red", "corner": "tl", "ratio": 0.105, "size": 0.46,
         "axis": "w", "rot": -10.0},
        {"prop": "prop_cherries", "corner": "br", "ratio": 0.052, "size": 0.26,
         "axis": "w", "rot": 8.0},
    ],
    "bubble_candy": [
        {"prop": "prop_wand_heart", "corner": "left", "ratio": 0.105, "size": 0.52,
         "axis": "h", "rot": -8.0, "flip_x": True},
        {"prop": "prop_winged_heart", "corner": "tr", "ratio": 0.055, "size": 0.30,
         "axis": "w", "rot": 8.0},
    ],
    "block_checker": [
        {"prop": "prop_ribbon_pastel", "corner": "tl", "ratio": 0.095, "size": 0.42,
         "axis": "w", "rot": -12.0},
        {"prop": "prop_sparkle_gold", "corner": "tr", "ratio": 0.048, "size": 0.24,
         "axis": "w", "rot": 10.0},
    ],
    "chrome_sport": [
        {"prop": "prop_star_wand", "corner": "tr", "ratio": 0.105, "size": 0.50,
         "axis": "h", "rot": 10.0},
        {"prop": "prop_sparkle_gold", "corner": "bl", "ratio": 0.050, "size": 0.24,
         "axis": "w", "rot": -8.0},
    ],
    "retro_extrude": [
        {"prop": "prop_rosette_gold", "corner": "left", "ratio": 0.112, "size": 0.46,
         "axis": "h", "rot": 0.0},
        {"prop": "prop_teacup", "corner": "br", "ratio": 0.052, "size": 0.32,
         "axis": "w", "rot": 6.0},
    ],
}


def _rect_inter_area(a: tuple, b: tuple) -> float:
    iw = min(a[2], b[2]) - max(a[0], b[0])
    ih = min(a[3], b[3]) - max(a[1], b[1])
    return iw * ih if iw > 0 and ih > 0 else 0.0


def _r13_union_overlap(boxes: List[tuple], title: tuple) -> float:
    """Union area of prop-bbox / title-bbox intersections (exact for <=3)."""
    parts = [_rect_inter_area(b, title) for b in boxes]
    total = sum(parts)
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            total -= _rect_inter_area(boxes[i], boxes[j])
    return max(0.0, total)


def _fg_interleave_v231(style: str, p: Dict[str, str], w: int, h: int, uid: str,
                        bounds: tuple, fs: float, theme_key: str,
                        items: Optional[List[dict]] = None,
                        compact: bool = False) -> tuple:
    """Build the R14 alpha-SDF collision-aware foreground layer for vector rich styles."""
    specs = R13_FG_INTERLEAVE.get(style)
    if not specs:
        return "", {}
    tx0, ty0, tx1, ty1 = bounds
    title = (tx0, ty0, tx1, ty1)
    tw, th = max(tx1 - tx0, 1.0), max(ty1 - ty0, 1.0)
    t_area = tw * th
    cx, cy = (tx0 + tx1) * 0.5, (ty0 + ty1) * 0.5
    size_cap_w = tw * (0.24 if compact else 0.34)
    size_cap_h = th * (0.88 if compact else 1.18)

    # Attempt R14 real-alpha SDF collision solver via _collision_layout
    solved_pos: Dict[int, dict] = {}
    real_ov_total = None
    core_ov_total = None
    collision_engine = "aabb-fallback"
    try:
        if __package__:
            from . import _collision_layout as _cl
        else:
            import _collision_layout as _cl
        import numpy as _np
        scale = 0.5
        polys: List[List[tuple]] = []
        if items:
            for it in items:
                g = it.get("glyph", {})
                pop = g.get("_popath_clean")
                if pop is not None:
                    a, b, c_m, d_m, e_m, f_m = _item_affine(it)
                    for ring in _flatten_pathops_path(pop, max(0.015, 1.5 / max(it["fs"], 1.0))):
                        polys.append([(a * x + c_m * y + e_m, b * x + d_m * y + f_m) for x, y in ring])
                else:
                    gx0, gy0, gx1, gy1 = _item_actual_bbox(it)
                    polys.append([(gx0, gy0), (gx1, gy0), (gx1, gy1), (gx0, gy1)])
        if not polys:
            polys = [[(tx0, ty0), (tx1, ty0), (tx1, ty1), (tx0, ty1)]]
        host_mask = _cl.rasterize_polygons_mask(polys, w, h, scale=scale)
        cl_specs = []
        for i, spec in enumerate(specs):
            vec = _rich_prop_vector(spec["prop"], theme_key)
            back = _rich_prop_backing(spec["prop"], vec["vb"])
            bx0, by0, bx1, by1 = back["bbox"]
            bw, bh = max(bx1 - bx0, 1.0), max(by1 - by0, 1.0)
            prop_w = min(float(spec["size"]) * (tw if spec.get("axis", "w") == "w" else th), size_cap_w, size_cap_h * (bw / bh))
            png_p = _RICH_PROP_DIR / f"{spec['prop']}.png"
            if png_p.is_file():
                pmask = _cl.mask_from_alpha(png_p)
            else:
                pmask = _np.ones((max(8, int(bh)), max(8, int(bw))), dtype=bool)
            cl_specs.append({
                "id": spec["prop"],
                "mask": pmask,
                "target_w": prop_w * scale,
                "rot": float(spec.get("rot", 0.0)),
                "flip_x": bool(spec.get("flip_x", False)),
                "anchor": spec.get("corner", "tl"),
                "target_ratio": max(0.048, min(0.095, float(spec.get("ratio", 0.07)) * 1.18)),
            })
        cl_res = _cl.solve_fg_placement(
            host_mask, cl_specs,
            target_total_overlap=(0.09, 0.18),
            max_core_overlap=0.065,
            core_erode_frac=0.30,
            edge_dilate_px=5,
        )
        for i, pl in enumerate(cl_res["placements"]):
            solved_pos[i] = {
                "cx": pl["cx"] / scale,
                "cy": pl["cy"] / scale,
                "anchor": pl["anchor"],
                "real_ov": pl["real_overlap_ratio"],
                "core_ov": pl["core_overlap_ratio"],
            }
        real_ov_total = float(cl_res["union_overlap_ratio"])
        core_ov_total = float(cl_res["core_overlap_ratio"])
        collision_engine = "alpha-sdf-r14"
    except Exception:
        solved_pos = {}

    parts: List[str] = []
    boxes: List[tuple] = []
    metas: List[dict] = []
    for i, spec in enumerate(specs):
        vec = _rich_prop_vector(spec["prop"], theme_key)
        back = _rich_prop_backing(spec["prop"], vec["vb"])
        bx0, by0, bx1, by1 = back["bbox"]
        bw, bh = max(bx1 - bx0, 1.0), max(by1 - by0, 1.0)
        prop_w = min(float(spec["size"]) * (tw if spec.get("axis", "w") == "w" else th), size_cap_w, size_cap_h * (bw / bh))
        s = prop_w / bw
        rot = float(spec.get("rot", 0.0))
        corner = spec.get("corner", "tl")
        if i in solved_pos:
            ccx, ccy = solved_pos[i]["cx"], solved_pos[i]["cy"]
            corner = solved_pos[i]["anchor"]
        else:
            ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            hx = (bw * abs(ca) + bh * abs(sa)) * s * 0.5 + 5.0
            hy = (bw * abs(sa) + bh * abs(ca)) * s * 0.5 + 5.0
            A = float(spec["ratio"]) * t_area
            rho = 1.15
            wov = min(math.sqrt(max(A, 1.0) * rho), tw * 0.52, hx * 1.7)
            hov = min(A / max(wov, 1e-6), th * 0.52, hy * 1.7)
            if corner == "tl":
                ccx, ccy = tx0 + wov - hx, ty0 + hov - hy
            elif corner == "tr":
                ccx, ccy = tx1 - wov + hx, ty0 + hov - hy
            elif corner == "bl":
                ccx, ccy = tx0 + wov - hx, ty1 - hov + hy
            elif corner == "br":
                ccx, ccy = tx1 - wov + hx, ty1 - hov + hy
            elif corner == "left":
                wov = min(wov, tw * 0.34)
                hov = min(A / max(wov, 1e-6), th * 0.60)
                ccx, ccy = tx0 + wov - hx, cy
            else:
                wov = min(wov, tw * 0.34)
                hov = min(A / max(wov, 1e-6), th * 0.60)
                ccx, ccy = tx1 - wov + hx, cy
        ns = f"{uid}_fgprop{i}"
        attrs = (f'data-fg-part="interleave-prop" data-fg-prop="{spec["prop"]}" '
                 f'data-fg-anchor="{corner}" data-fg-role="foreground-above-title"')
        ph, pbbox, pm = _rich_prop_sticker(
            spec["prop"], theme_key, p, ccx, ccy, rot, s, s, ns,
            edge_w=2.6, shadow_op=0.24, attrs=attrs,
            flip_x=bool(spec.get("flip_x", False)))
        parts.append(ph)
        boxes.append(pbbox)
        ov = _rect_inter_area(pbbox, title) / t_area
        pm.update({"anchor": corner, "overlap": round(ov, 4)})
        if i in solved_pos:
            pm["real_overlap"] = solved_pos[i]["real_ov"]
            pm["core_overlap"] = solved_pos[i]["core_ov"]
        metas.append(pm)
    total_ov = _r13_union_overlap(boxes, title) / t_area
    eff_ov = real_ov_total if real_ov_total is not None else total_ov
    props_attr = ",".join(f'{m["prop"]}@{m["anchor"]}' for m in metas)
    extra_cl = (f' data-fg-collision-engine="{collision_engine}"'
                + (f' data-fg-real-overlap-ratio="{real_ov_total:.4f}" data-fg-core-overlap-ratio="{core_ov_total:.4f}"' if real_ov_total is not None else ''))
    group_html = (f'<g data-layer="fg" data-composition-part="foreground" '
                  f'data-fg-mode="foreground-interleave" '
                  f'data-fg-layer-order="above-title-mid" '
                  f'data-fg-overlap-ratio="{eff_ov:.4f}" '
                  f'data-fg-overlap-min="0.08" data-fg-overlap-max="0.22"'
                  f'{extra_cl} '
                  f'data-fg-props="{html.escape(props_attr, quote=True)}">'
                  + "".join(parts) + "</g>")
    meta = {"fg_mode": "foreground-interleave", "fg_overlap_ratio": round(eff_ov, 4),
            "fg_collision_engine": collision_engine,
            "fg_real_overlap_ratio": round(real_ov_total, 4) if real_ov_total is not None else None,
            "fg_core_overlap_ratio": round(core_ov_total, 4) if core_ov_total is not None else None,
            "fg_props": props_attr, "fg_bboxes": [m["bbox"] for m in metas],
            "fg_prop_meta": metas}
    return group_html, meta


_PX_CROWN_SPANS = {
    0: [(1, 3), (7, 9), (13, 15), (19, 21), (25, 27)],
    1: [(1, 4), (7, 10), (13, 16), (19, 22), (25, 28)],
    2: [(1, 5), (6, 11), (12, 17), (18, 23), (24, 28)],
}
_PX_CROWN_W, _PX_CROWN_H = 30, 17
_PX_STAR_W = 14


def _px_silhouette_cells(spans: Dict[int, list], w: int, h: int) -> set:
    cells = set()
    for r in range(h):
        if r in spans:
            for a, b in spans[r]:
                cells.update((c, r) for c in range(a, b + 1))
        else:
            cells.update((c, r) for c in range(1, w - 1))
    return cells


def _px_boundary(cells: set) -> set:
    return {(c, r) for c, r in cells
            if any((c + dc, r + dr) not in cells
                   for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)))}


def _px_group_runs(cells: set, x0: float, y0: float, cell: float, fill: str,
                   extra: str = "") -> str:
    out = []
    for c0, c1, r in _merge_pixel_runs(sorted(cells)):
        out.append(f'<rect x="{x0 + c0 * cell:.2f}" y="{y0 + r * cell:.2f}" '
                   f'width="{(c1 - c0 + 1) * cell:.2f}" height="{cell:.2f}" '
                   f'fill="{fill}"{extra}/>')
    return "".join(out)


def _fg_pixel_interleave_v231(p: Dict[str, str], uid: str, title_rect: tuple,
                              cell: float) -> tuple:
    """R13 integer-grid pixel crown (first char top) + pixel star (last char top).

    Every rect sits on exact multiples of the title's own pixel cell; the
    ornaments are hollow boundary-only silhouettes with a 1-cell dark rim and
    a white pixel sticker, so no glyph stroke is ever covered by a solid slab.
    """
    tx0, ty0, tx1, ty1 = title_rect
    tw, th = max(tx1 - tx0, 1.0), max(ty1 - ty0, 1.0)
    tok = _chroma_tokens("pixel_bitmap", p)
    dark = _pixel_outline_dark(p)
    shapes = []
    crown_full = _px_silhouette_cells(_PX_CROWN_SPANS, _PX_CROWN_W, _PX_CROWN_H)
    crown_ring = _px_boundary(crown_full)
    star_full = {(c, r) for r in range(_PX_STAR_W) for c in range(_PX_STAR_W)
                 if abs(c - 6.5) + abs(r - 6.5) <= 6.6}
    star_ring = _px_boundary(star_full)
    shapes.append((crown_ring, _PX_CROWN_W, _PX_CROWN_H, tx0 + cell, ty0 - 3 * cell,
                   tok["warm2"], tok["mid2"], "pixel-crown"))
    shapes.append((star_ring, _PX_STAR_W, _PX_STAR_W, tx1 - 18 * cell, ty0 - 2 * cell,
                   tok["cool"], tok["ice"], "pixel-star"))
    parts: List[str] = []
    boxes: List[tuple] = []
    names: List[str] = []
    for cells, sw, sh, ox, oy, c0, c1, part in shapes:
        rim = _pixel_cross_dilate(cells, 2)
        sticker = _pixel_cross_dilate(cells, 1)
        bx0, by0 = ox - 2 * cell, oy - 2 * cell
        bx1, by1 = ox + (sw + 2) * cell, oy + (sh + 2) * cell
        boxes.append((bx0, by0, bx1, by1))
        names.append(part)
        gid = f"{uid}_{part}_grad"
        parts.append(
            f'<g data-fg-part="{part}" data-fg-pixel-grid="true" '
            f'data-fg-role="foreground-above-title" '
            f'data-fg-prop="{part}" data-fg-bbox="{bx0:.1f},{by0:.1f},{bx1:.1f},{by1:.1f}">'
            f'<defs><linearGradient id="{gid}" gradientUnits="userSpaceOnUse" '
            f'x1="{ox:.2f}" y1="{oy:.2f}" x2="{ox + sw * cell:.2f}" y2="{oy + sh * cell:.2f}">'
            f'<stop offset="0" stop-color="{c0}"/><stop offset="1" stop-color="{c1}"/>'
            f'</linearGradient></defs>'
            f'<g data-fg-part="pixel-shadow" opacity="0.28" transform="translate({2 * cell:.2f},{3 * cell:.2f})">'
            f'{_px_group_runs(rim, ox, oy, cell, p["shadow"])}</g>'
            f'<g data-fg-part="pixel-rim">{_px_group_runs(rim, ox, oy, cell, dark)}</g>'
            f'<g data-fg-part="pixel-sticker">{_px_group_runs(sticker, ox, oy, cell, "#FFFFFF")}</g>'
            f'<g data-fg-part="pixel-fill">{_px_group_runs(cells, ox, oy, cell, f"url(#{gid})")}</g></g>')
    total = _r13_union_overlap(boxes, (tx0, ty0, tx1, ty1)) / (tw * th)
    group = (f'<g data-layer="fg" data-composition-part="foreground" '
             f'data-fg-mode="pixel-foreground-interleave" '
             f'data-fg-layer-order="above-title-mid" '
             f'data-fg-overlap-ratio="{total:.4f}" '
             f'data-fg-overlap-min="0.08" data-fg-overlap-max="0.22" '
             f'data-fg-props="{",".join(names)}" data-fg-integer-grid="true">'
             + "".join(parts) + "</g>")
    return group, {"fg_mode": "pixel-foreground-interleave",
                   "fg_overlap_ratio": round(total, 4),
                   "fg_props": ",".join(names),
                   "fg_bboxes": [[round(v, 1) for v in b] for b in boxes]}


def _boolean_label(items: List[dict]) -> str:
    if _BOOLEAN_MODE == "raw":
        return "raw"
    if _BOOLEAN_MODE == "fallback":
        return "fallback-split"
    if any(it["glyph"].get("d_clean") for it in items) and _pathops_available():
        return "pathops"
    return "fallback-split"


def _render_v3_outline(style: str, items: List[dict], subtitle: str, p: Dict[str, str], w: int, h: int,
                       uid: str, fs: float, rng: random.Random, bounds: tuple, text: str,
                       missing: List[str], composition: str, seed: int = 7,
                       layout: str = "standard") -> str:
    x0, y0, x1, y1 = bounds
    defs: List[str] = []
    defs_bg, bg = _bg_layer_v3(style, p, w, h, uid, True) if composition == "emblem" else ([], "")
    defs_fg, fg = ([], "")
    if composition == "emblem":
        defs_fg, fg = _fg_layer_v3(style, p, w, h, uid, bounds, fs, random.Random(seed * 31 + 11),
                                   subtitle, True, items)
    defs.extend(defs_bg + defs_fg)
    mid: List[str] = []
    if style == "sticker_script":
        sw = max(2.4, fs * 0.040) / fs
        mid.append(f'<g data-layer="glyph_outline">{_glyph_paths(items, fill="#FFFFFF", stroke="#111111", sw_em=sw)}</g>')
    elif style == "bubble_candy":
        sw_out = 2 * (fs * 0.022 + fs * 0.018) / fs
        sw_in = 2 * (fs * 0.022) / fs
        mid.append(f'<g data-layer="glyph_outline">'
                   f'{_glyph_paths(items, fill="#111111", stroke="#111111", sw_em=sw_out)}'
                   f'{_glyph_paths(items, fill="#FFFFFF", stroke="#FFFFFF", sw_em=sw_in)}</g>')
    elif style == "block_checker":
        y_mid = (y0 + y1) / 2.0
        slant = (y1 - y0) * 0.055
        sw = max(2.4, fs * 0.036) / fs
        inner = f'<g data-layer="glyph_outline">{_glyph_paths(items, fill="#FFFFFF", stroke="#111111", sw_em=sw)}</g>'
        mid.append(_split_layer(inner, uid, w, h, y_mid, slant, -fs * 0.022, fs * 0.022, defs))
    elif style == "chrome_sport":
        sw = max(2.4, fs * 0.032) / fs
        mid.append(f'<g data-layer="glyph_outline">{_glyph_paths(items, fill="#FFFFFF", stroke="#111111", sw_em=sw)}</g>')
    elif style == "retro_extrude":
        echoes = []
        for t in (0.34, 0.67, 1.0):
            echoes.append(f'<g transform="translate({fs * 0.055 * t:.2f},{fs * 0.14 * t:.2f})" '
                          f'opacity="{0.55 if t < 1 else 0.8:.2f}">'
                          f'{_glyph_paths(items, fill="none", stroke="#111111", sw_em=max(1.2, fs * 0.010 * (1.1 - t * 0.5)) / fs)}</g>')
        mid.append(f'<g data-layer="extrude_echo">{"".join(echoes)}</g>'
                   f'<g data-layer="glyph_outline">{_glyph_paths(items, fill="#FFFFFF", stroke="#111111", sw_em=max(2.4, fs * 0.036) / fs)}</g>')
    layers: List[str] = []
    if composition == "emblem" and bg:
        layers.append(bg)
    layers.append(f'<g data-layer="mid" data-composition-part="midground">{"".join(mid)}</g>')
    if composition == "emblem" and fg:
        layers.append(fg)
    extra = (f' data-composition="{composition}" data-boolean="{_boolean_label(items)}" '
             f'data-layout="{layout}" data-layout-engine="r13" '
             f'data-layers="{"bg,mid,fg" if composition == "emblem" else "mid"}"')
    return _wrap_svg(w, h, uid, style, "outline", text, missing, defs, layers, items, extra)


# === V4 LUMINOUS SIX-LAYER PIPELINE ===


def _fill_clip_svg(uid: str, items: List[dict], sil: Optional[str]) -> str:
    cid = f"{uid}_clip"
    if sil:
        return f'<clipPath id="{cid}"><path d="{sil}"/></clipPath>'
    return _clip_def(cid, items)


def _v4_cfg(style: str, p: Dict[str, str], fs: float) -> dict:
    base = dict(rw=0.098, rl=0.028, steps=7, ex=0.032, ey=0.052, sdx=0.038, sdy=0.062,
                blur=0.032, kind="candy", line=p["outline"], near=p["extrude"], far=p["extrude_deep"])
    spec = {
        # R8: extrusion offsets are sized so the visible 3D wall (ex, ey) stays
        # clearly readable outside the foreground outline (half-width rl=0.028-0.032em).
        "sticker_script": dict(rw=0.110, rl=0.028, steps=6, ex=0.028, ey=0.068, sdx=0.034,
                               sdy=0.062, blur=0.032, kind="script"),
        "bubble_candy": dict(rw=0.100, rl=0.032, steps=9, ex=0.044, ey=0.076, sdx=0.045,
                             sdy=0.075, blur=0.034, kind="candy"),
        "block_checker": dict(rw=0.088, rl=0.030, steps=7, ex=0.048, ey=0.066, sdx=0.038,
                              sdy=0.058, blur=0.030, kind="flat"),
        "chrome_sport": dict(rw=0.080, rl=0.028, steps=8, ex=0.032, ey=0.054, sdx=0.030,
                             sdy=0.042, blur=0.028, kind="chrome"),
        "retro_extrude": dict(rw=0.105, rl=0.028, steps=12, ex=0.064, ey=0.148, sdx=0.045,
                              sdy=0.085, blur=0.032, kind="paper"),
    }.get(style, {})
    base.update(spec)
    px_keys = ("rw", "rl", "ex", "ey", "sdx", "sdy", "blur")
    cfg = {k: (fs * v if k in px_keys else v) for k, v in base.items()}
    cfg["line"] = p["outline"]
    cfg["near"] = p["extrude"]
    cfg["far"] = p["extrude_deep"]
    return cfg


def _v4_highlight(style: str, items: List[dict], sil: Optional[str], p: Dict[str, str],
                  uid: str, fs: float, bounds: tuple, sil_outer: Optional[str] = None) -> str:
    x0, y0, x1, y1 = bounds
    dw, dh = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
    midx, midy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    parts: List[str] = []
    if style == "chrome_sport":
        parts.append(
            f'<g transform="rotate(-16 {midx:.1f} {midy:.1f})">'
            f'<rect x="{x0 - dw * 1.2:.1f}" y="{y0 + dh * 0.02:.1f}" width="{dw * 3.4:.1f}" '
            f'height="{dh * 0.40:.1f}" fill="url(#{uid}_gloss_band)" opacity="0.28"/>'
            f'<rect x="{x0 - dw * 1.2:.1f}" y="{y0 + dh * 0.66:.1f}" width="{dw * 3.4:.1f}" '
            f'height="{dh * 0.10:.1f}" fill="#FFFFFF" opacity="0.28"/></g>')
    elif style == "retro_extrude":
        parts.append(f'<rect x="{x0 - dw * 0.2:.1f}" y="{y0 - dh * 0.2:.1f}" width="{dw * 1.4:.1f}" '
                     f'height="{dh * 1.4:.1f}" fill="url(#{uid}_v4_stripe)" opacity="0.20"/>')
    else:
        gx, gy = x0 + dw * 0.30, y0 + dh * 0.23
        parts.append(f'<ellipse cx="{gx:.1f}" cy="{gy:.1f}" rx="{dw * 0.23:.1f}" ry="{dh * 0.07:.1f}" '
                     f'transform="rotate(-10 {gx:.1f} {gy:.1f})" fill="url(#{uid}_gloss)" opacity="0.82"/>')
    # V5 iron law 1: closed tapered silk ribbon band (0px tips, never an open round-cap stroke)
    ry0 = y0 + dh * (0.58 if style == "retro_extrude" else 0.67)
    rib_d = _tapered_bezier_band_d(
        (x0 - dw * 0.08, ry0 + dh * 0.10),
        (x0 + dw * 0.28, ry0 - dh * 0.16),
        (x0 + dw * 0.68, ry0 + dh * 0.20),
        (x1 + dw * 0.08, ry0 - dh * 0.04),
        max(1.5, fs * 0.052), samples=26)
    parts.append(
        f'<path d="{rib_d}" fill="url(#{uid}_inner_ribbon)" opacity="0.72" '
        f'data-layer-part="inner_ribbon"/>')
    parts.append(_gloss_drops(items, fs * 1.04, 0.30))
    rim_sil = sil_outer or sil
    if rim_sil:
        # V5: outer-only rim (counters never stroke-painted) + extra-fine offset crescent
        parts.append(
            f'<path d="{rim_sil}" transform="translate({fs * 0.008:.2f},{fs * 0.022:.2f})" fill="none" '
            f'stroke="#FFFFFF" stroke-width="{fs * 0.018:.2f}" stroke-linejoin="round" opacity="0.62" '
            f'filter="url(#{uid}_v4_rimsoft)" data-silhouette="union-outer" data-layer-part="union-rim"/>'
            f'<path d="{rim_sil}" transform="translate({-fs * 0.006:.2f},{-fs * 0.016:.2f})" fill="none" '
            f'stroke="{p["face_accent"]}" stroke-width="{fs * 0.022:.2f}" stroke-linejoin="round" '
            f'opacity="0.26" data-silhouette="union-outer" data-layer-part="union-rim"/>')
    return f'<g id="{uid}_layer_highlight" data-layer="highlight" clip-path="url(#{uid}_clip)">{"".join(parts)}</g>'


def _flatten_pathops_path(path, tol: float) -> List[List[tuple]]:
    """Flatten a pathops.Path into closed polygon rings (max deviation <= tol px)."""
    rings: List[List[tuple]] = []
    cur: List[tuple] = []
    last = (0.0, 0.0)

    def _quad(p0, p1, p2, depth=0):
        dx, dy = p2[0] - p0[0], p2[1] - p0[1]
        ln = math.hypot(dx, dy)
        if ln > 1e-9:
            dev = abs((p1[0] - p0[0]) * dy - (p1[1] - p0[1]) * dx) / ln
        else:
            dev = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if dev <= tol or depth >= 10:
            cur.append((p2[0], p2[1]))
            return
        a = ((p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5)
        b = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5)
        m = ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5)
        _quad(p0, a, m, depth + 1)
        _quad(m, b, p2, depth + 1)

    def _cubic(p0, p1, p2, p3, depth=0):
        dx, dy = p3[0] - p0[0], p3[1] - p0[1]
        ln = math.hypot(dx, dy) or 1e-9
        d1 = abs((p1[0] - p0[0]) * dy - (p1[1] - p0[1]) * dx) / ln
        d2 = abs((p2[0] - p0[0]) * dy - (p2[1] - p0[1]) * dx) / ln
        if max(d1, d2) <= tol or depth >= 10:
            cur.append((p3[0], p3[1]))
            return
        a = ((p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5)
        b = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5)
        c = ((p2[0] + p3[0]) * 0.5, (p2[1] + p3[1]) * 0.5)
        d = ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5)
        e = ((b[0] + c[0]) * 0.5, (b[1] + c[1]) * 0.5)
        m = ((d[0] + e[0]) * 0.5, (d[1] + e[1]) * 0.5)
        _cubic(p0, a, d, m, depth + 1)
        _cubic(m, e, c, p3, depth + 1)

    for verb, args in path.segments:
        if verb == "moveTo":
            if len(cur) >= 3:
                rings.append(cur)
            pt = (float(args[0][0]), float(args[0][1]))
            cur = [pt]
            last = pt
        elif verb == "lineTo":
            pt = (float(args[0][0]), float(args[0][1]))
            cur.append(pt)
            last = pt
        elif verb == "curveTo":
            c1, c2, p3 = args[0], args[1], args[2]
            _cubic(last, (float(c1[0]), float(c1[1])), (float(c2[0]), float(c2[1])),
                   (float(p3[0]), float(p3[1])))
            last = (float(p3[0]), float(p3[1]))
        elif verb == "qCurveTo":
            pts = [(float(p[0]), float(p[1])) for p in args]
            if not pts:
                continue
            if len(pts) == 1:
                cur.append(pts[0])
                last = pts[0]
                continue
            ctrls, end = pts[:-1], pts[-1]
            if len(ctrls) == 1:
                _quad(last, ctrls[0], end)
            else:
                for j, ctrl in enumerate(ctrls):
                    if j < len(ctrls) - 1:
                        nxt = ctrls[j + 1]
                        on = ((ctrl[0] + nxt[0]) * 0.5, (ctrl[1] + nxt[1]) * 0.5)
                        _quad(last, ctrl, on)
                        last = on
                    else:
                        _quad(last, ctrl, end)
            last = end
        elif verb in ("closePath", "endPath"):
            if len(cur) >= 3:
                if math.hypot(cur[0][0] - cur[-1][0], cur[0][1] - cur[-1][1]) < 1e-6:
                    cur.pop()
                if len(cur) >= 3:
                    rings.append(cur)
            cur = []
    if len(cur) >= 3:
        if math.hypot(cur[0][0] - cur[-1][0], cur[0][1] - cur[-1][1]) < 1e-6:
            cur.pop()
        if len(cur) >= 3:
            rings.append(cur)
    return rings


_SMOOTH_EXTRUDE_TOL_EM = 0.0028


def _pathops_union_stroke(path, width: float, quad_tol: float = 0.01):
    """Return pathops union of a filled path with its round stroke (hull helper)."""
    import pathops
    sp = pathops.Path()
    path.draw(sp.getPen())
    sp.stroke(width, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4.0)
    sp.convertConicsToQuads(quad_tol)
    out = pathops.Path()
    pathops.union([path, sp], out.getPen())
    return out


def _sweep_union_solid(outer, ex: float, ey: float, tol_px: float):
    """Sweep-union `outer` (pathops.Path in canvas px) along (ex, ey) -> ONE solid.

    The swept volume is the continuous sweep {b + t*(ex,ey) : b in outer,
    t in [0,1]}. It is built as a dense union of silhouette translates (the
    discrete stepped stack taken to its continuous limit: residual scallop
    far below tol_px), which skia-pathops unions reliably. The earlier wall
    quad union was flaky: handing hundreds of mixed-contour wall quads to
    pathops.union() silently dropped whole wall regions (measured on
    retro_extrude: 137265 px2 returned vs 145900 px2 true sweep), which made
    the "smooth" 3D body look thinner than stepped. Boundary rings are still
    flattened at <= tol_px so the reported wall-edge count matches the
    swept outline. Returns (solid_path, wall_edges, rings, samples).
    """
    import pathops
    rings = _flatten_pathops_path(outer, tol_px)
    wall_edges = sum(len(r) for r in rings)
    samples = max(12, min(36, int(round(max(abs(ex), abs(ey)) / max(0.5, tol_px * 2.0)))))
    copies = []
    for s in range(samples + 1):
        t = s / float(samples)
        cp = pathops.Path()
        outer.draw(cp.getPen())
        if s:
            cp = cp.transform(1.0, 0.0, 0.0, 1.0, ex * t, ey * t)
        copies.append(cp)
    solid = pathops.Path()
    pathops.union(copies, solid.getPen())
    return solid, wall_edges, len(rings), samples


def _smooth_extrusion_solid(items: List[dict], ex: float, ey: float, fs: float,
                            rl: float = 0.0, tol_em: float = _SMOOTH_EXTRUDE_TOL_EM):
    """True vector sweep-union extrusion with outline-matched thickness (R8).

    R7 defect: the sweep ran on the raw glyph union while the foreground
    outline layer strokes the same silhouette by 2*rl, so the outline ate the
    whole (ex, ey) thickness whenever ex/ey <= rl. R8 first expands `base` by
    the exact outline half-width (`_pathops_union_stroke(base, 2*rl)` ->
    `outer_base`, whose outer edge coincides with the outline layer's outer
    edge) and sweeps `outer_base`; the visible wall therefore equals the full
    (ex, ey) offset, identical in volume to `stepped`.

    Returns a dict with:
      - path/d: the single sweep-union solid (fills the whole 3D volume)
      - outer_path/outer_d: expanded outline-matched base
      - far_d/far_area: legacy R8 bevel-band metadata (kept for unit-level
        regression; R9 renders a continuous 23-slice CIELAB depth ramp instead
        of a hard two-step far band)
      - grad/bounds: vertical gradient span over the full word height
    """
    if _BOOLEAN_MODE != "auto" or not _pathops_available():
        return None
    try:
        import pathops
        paths = []
        for it in items:
            gp = it["glyph"].get("_popath_outer") or it["glyph"].get("_popath_clean")
            if not gp:
                return None
            paths.append(gp.transform(*_item_affine(it)))
        if not paths:
            return None
        base = pathops.Path()
        pathops.union(paths, base.getPen())
        tol_px = min(1.4, max(0.08, float(fs) * float(tol_em)))
        # R8: expand by the foreground outline half-width before sweeping so
        # the solid's near face coincides with the outline's outer edge.
        outer_base = (_pathops_union_stroke(base, 2.0 * float(rl),
                                            quad_tol=max(0.02, min(0.12, tol_px * 0.15)))
                      if rl > 0 else base)
        solid, nwalls, nrings, nsamples = _sweep_union_solid(outer_base, ex, ey, tol_px)
        d = _pathops_to_d(solid)
        if not d:
            return None
        outer_d = _pathops_to_d(outer_base)
        far_d, far_area = "", 0.0
        try:
            shift = pathops.Path()
            outer_base.draw(shift.getPen())
            shift = shift.transform(1.0, 0.0, 0.0, 1.0, ex * 0.52, ey * 0.52)
            far = pathops.op(solid, shift, pathops.PathOp.DIFFERENCE)
            far_d = _pathops_to_d(far)
            far_area = float(far.area)
        except Exception:
            far_d, far_area = "", 0.0
        bb = solid.bounds
        left, top, right, bottom = float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])
        cx = (left + right) * 0.5
        return {"path": solid, "d": d, "outer_path": outer_base, "outer_d": outer_d,
                "far_d": far_d, "far_area": far_area, "outline_rl": float(rl),
                "tol_em": float(tol_em), "tol_px": tol_px,
                "wall_quads": nwalls, "rings": nrings, "samples": nsamples,
                "contours": _pathops_contours(solid), "area": float(solid.area),
                "bounds": (left, top, right, bottom),
                "grad": (cx, top, cx, bottom)}
    except Exception:
        return None


def _render_v3_material(style: str, items: List[dict], subtitle: str, p: Dict[str, str], w: int, h: int,
                        uid: str, fs: float, rng: random.Random, bounds: tuple, text: str,
                        missing: List[str], composition: str, seed: int = 7, stamp: str = "",
                        extrude_mode: str = "smooth", bg_tier: str = "clean",
                        theme_key: str = "", layout: str = "standard",
                        face_texture: str = "auto", fg_props: str = "auto") -> str:
    """V4 luminous high-key 6-layer renderer (union outer layers, no darkening filter).

    V8: extrude_mode='smooth' (default) builds ONE skia-pathops sweep-union solid
    with a soft colour gradient; 'stepped' keeps the classic multi-offset stack.
    R10: bg_tier='rich' augments the R9 emblem with pop-flat halftone screens +
    theme-recolored Cel-Vector props (material mode only; clean is unchanged).
    """
    p = _ensure_art_tokens(p)
    x0, y0, x1, y1 = bounds
    dw, dh = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
    emblem = composition == "emblem"
    extrude_mode = "stepped" if str(extrude_mode).lower().startswith("step") else "smooth"
    defs: List[str] = []
    bg = fg = ""
    bg_meta: Dict = {}
    if emblem:
        if bg_tier == "rich":
            pad = max(12.0, float(fs) * 0.16)
            title_core = (bounds[0] - pad, bounds[1] - pad, bounds[2] + pad, bounds[3] + pad)
            view_rect = _safe_viewbox_rect(w, h, _title_content_bbox(style, bounds, fs), 0.08)
        else:
            title_core = None
            view_rect = None
        db, bg, bg_meta = _bg_layer_v3_with_meta(
            style, p, w, h, uid, False, bg_tier=bg_tier, title_rect=title_core,
            theme_key=theme_key, view_rect=view_rect)
        defs.extend(db)
        df, fg = _fg_layer_v3(style, p, w, h, uid, bounds, fs, random.Random(seed * 31 + 7),
                              subtitle, False, items, stamp=stamp)
        defs.extend(df)
    sil = _union_silhouette(items)
    sil_outer = _outer_silhouette(items) or sil
    cfg = _v4_cfg(style, p, fs)
    rw, rl = cfg["rw"], cfg["rl"]
    if composition == "floating" and bg_tier == "clean":
        rw = rw * 0.65
    ex, ey = cfg["ex"], cfg["ey"]
    defs.append(f'<filter id="{uid}_v4_soft" x="-18%" y="-25%" width="136%" height="150%" '
                f'color-interpolation-filters="sRGB"><feGaussianBlur stdDeviation="{cfg["blur"]:.2f}"/></filter>')
    defs.append(f'<filter id="{uid}_v4_rimsoft" x="-5%" y="-5%" width="110%" height="110%" '
                f'color-interpolation-filters="sRGB"><feGaussianBlur stdDeviation="{max(0.6, fs * 0.007):.2f}"/></filter>')
    defs.append(_linear_gradient(f"{uid}_gloss_band", [
        (0, "#FFFFFF", 0.0), (0.38, "#FFFFFF", 0.0), (0.52, "#FFFFFF", 0.56),
        (0.62, "#FFFFFF", 0.32), (0.78, "#FFFFFF", 0.0)], x1="0%", y1="0%", x2="100%", y2="0%"))
    defs.append(_radial_gradient(f"{uid}_gloss", [(0, "#FFFFFF", 0.62), (0.55, "#FFFFFF", 0.22),
                                                  (1, "#FFFFFF", 0.0)], cx="35%", cy="25%", r="85%"))
    defs.append(_linear_gradient(f"{uid}_inner_ribbon", [
        (0, "#FFFFFF", 0.0), (0.24, p["face_accent"], 0.30), (0.50, "#FFFFFF", 0.34),
        (0.76, p["glow"], 0.28), (1, "#FFFFFF", 0.0)], x1="0%", y1="0%", x2="100%", y2="0%"))
    defs.append(f'<pattern id="{uid}_v4_stripe" width="{max(4.0, fs * 0.075):.2f}" '
                f'height="{max(4.0, fs * 0.075):.2f}" patternUnits="userSpaceOnUse">'
                f'<rect width="{max(4.0, fs * 0.075):.2f}" height="{max(2.0, fs * 0.016):.2f}" '
                f'fill="#FFFFFF"/></pattern>')
    defs.append(_fill_clip_svg(uid, items, sil))
    mesh_defs, mesh_overlay, micro_defs, micro_wrap = _mesh_defs_overlay(
        uid, bounds, items, p, style, f"{uid}_clip", fs=fs, face_texture=face_texture)
    defs.extend(mesh_defs)
    defs.extend(micro_defs)
    defs.append(_bevel_filter(f"{uid}_bev", fs, bounds, cfg["kind"], seed=seed * 3 + 5))

    mid: List[str] = []
    # 1) soft high-saturation coloured diffusion shadow (no black/gray)
    # V5: all under-fill layers use the outer-only union so counters stay open
    # and are backed by outline colour instead of being invaded by strokes.
    base_sil = sil_outer or sil
    shadow_d = _silhouette_svg(base_sil, items, p["shadow"], p["shadow"],
                               sw_px=2 * (rw + rl + fs * 0.028), dx=cfg["sdx"], dy=cfg["sdy"], fs=fs)
    glow_d = _silhouette_svg(base_sil, items, p["glow"], p["glow"],
                             sw_px=2 * (rw + rl), dx=-cfg["sdx"] * 0.40, dy=cfg["sdy"] * 0.16, fs=fs)
    mid.append(f'<g id="{uid}_layer_shadow" data-layer="shadow">'
               f'<g filter="url(#{uid}_v4_soft)" opacity="0.46">{shadow_d}</g>'
               f'<g filter="url(#{uid}_v4_soft)" opacity="0.24">{glow_d}</g></g>')
    # 2/3) sticker die-cut hull + 3D extrusion: smooth sweep-union OR classic stepped
    smooth = (_smooth_extrusion_solid(items, ex, ey, fs, rl=rl)
              if (extrude_mode == "smooth" and base_sil) else None)
    if smooth is not None:
        gx, s_top, s_bottom = smooth["grad"][0], smooth["bounds"][1], smooth["bounds"][3]
        near_tone, far_tone = cfg["near"], cfg["far"]
        near_lit = _mix_lab(near_tone, "#FFFFFF", 0.24)
        wall_mid = _mix_lab(near_tone, far_tone, 0.58)
        far_deep = _mix_lab(far_tone, "#000000", 0.24)
        # R8 Bug2 fix: the wall gradient spans the FULL word height (solid top ->
        # solid bottom) instead of a few px around the word centre, so every
        # letter gets a real bright-top -> deep-bottom 3D wall colour ramp.
        defs.append(
            f'<linearGradient id="{uid}_extrude_smooth" gradientUnits="userSpaceOnUse" '
            f'x1="{gx:.2f}" y1="{s_top:.2f}" x2="{gx:.2f}" y2="{s_bottom:.2f}">'
            f'<stop offset="0" stop-color="{near_lit}"/>'
            f'<stop offset="0.38" stop-color="{near_tone}"/>'
            f'<stop offset="0.72" stop-color="{wall_mid}"/>'
            f'<stop offset="1" stop-color="{far_tone}"/></linearGradient>')

        # R9: continuous silky depth ramp (replaces R8's hard 0.52 far_d step).
        # N=22 intervals -> 23 equal-depth translates sampled along (ex, ey),
        # interpolated in CIELAB from the deep far base up to the bright near
        # face.  Drawn far->near inside _ext_clip, then softened by a restrained
        # Gaussian blur locked inside the razor-sharp sweep-union silhouette.
        ramp_anchors = [(0.00, near_lit), (0.24, near_tone), (0.52, wall_mid),
                        (0.80, far_tone), (1.00, far_deep)]

        def _ramp_color(t: float) -> str:
            t = max(0.0, min(1.0, float(t)))
            for j in range(len(ramp_anchors) - 1):
                t0, c0 = ramp_anchors[j]
                t1, c1 = ramp_anchors[j + 1]
                if t <= t1 or j == len(ramp_anchors) - 2:
                    u = (t - t0) / max(1e-9, t1 - t0)
                    return _mix_lab(c0, c1, max(0.0, min(1.0, u)))
            return ramp_anchors[-1][1]

        ramp_steps = 22
        ramp_slices = []
        for k in range(ramp_steps, -1, -1):  # far t=1.0 first, near t=0.0 last
            t = k / float(ramp_steps)
            ramp_slices.append((t, _ramp_color(t), ex * t, ey * t))
        soft_blur = max(1.0, math.hypot(ex, ey) * 0.14)
        defs.append(
            f'<filter id="{uid}_ext_blur" x="-6%" y="-8%" width="112%" height="116%" '
            f'color-interpolation-filters="sRGB">'
            f'<feGaussianBlur stdDeviation="{soft_blur:.2f}"/></filter>')
        # Compact shared sources for the 23+23 slices (keeps SVG small) + two
        # clipPaths with the exact sweep-union silhouette: `_ext_clip` locks the
        # wall shading inside the smooth outer contour; `_extrude_solid_clip`
        # keeps the inner seam rim inside the same silhouette.
        clip_ext_id = f"{uid}_ext_clip"
        clip_solid_id = f"{uid}_extrude_solid_clip"
        defs.append(f'<path id="{uid}_ext_solid_src" d="{smooth["d"]}"/>')
        defs.append(f'<path id="{uid}_ext_outer_src" d="{smooth["outer_d"]}"/>')
        defs.append(f'<clipPath id="{clip_ext_id}"><path d="{smooth["d"]}"/></clipPath>')
        defs.append(f'<clipPath id="{clip_solid_id}"><path d="{smooth["d"]}"/></clipPath>')

        hull_d = None
        try:
            # R8: the solid already carries the rl outline expansion -> the white
            # die-cut hull only adds its own rw sticker margin.
            hull_p = _pathops_union_stroke(smooth["path"], 2.0 * rw)
            hull_d = _pathops_to_d(hull_p)
        except Exception:
            hull_d = None
        if hull_d:
            hull_html = (f'<path d="{hull_d}" fill="#FFFFFF" data-silhouette="sweep-union" '
                         f'data-sticker="smooth-one-path"/>')
        else:
            hull_html = "".join(_silhouette_svg(base_sil, items, "#FFFFFF", "#FFFFFF",
                                                sw_px=2 * (rw + rl), dx=ex * t, dy=ey * t, fs=fs)
                                for t in (1.0, 0.66, 0.33, 0.0))
        mid.append(f'<g id="{uid}_layer_sticker" data-layer="sticker" '
                   f'data-extrude-mode="smooth">{hull_html}</g>')
        rim_sw = max(1.8, fs * 0.014)
        # R9 wall stack (all clipped to the razor-sharp solid silhouette):
        #   1. opaque full-height gradient base (guarantees 100% edge opacity)
        #   2. crisp far->near slice stack (exact local depth colour at the edge)
        #   3. same stack under a restrained Gaussian blur (silky interior; its
        #      soft alpha fringe blends into the identical crisp ramp underneath)
        #   4. inner seam rim line, softened to 0.72 so it frames without shouting
        crisp_slices: List[str] = []
        soft_slices: List[str] = []
        for idx, (t, col, dx, dy) in enumerate(ramp_slices):
            tf_attr = f'transform="translate({dx:.3f},{dy:.3f})"'
            crisp_slices.append(
                f'<use href="#{uid}_ext_outer_src" {tf_attr} fill="{col}" '
                f'clip-path="url(#{clip_ext_id})" data-extrude-slice="crisp" '
                f'data-slice-index="{idx}" data-depth-t="{t:.3f}"/>')
            soft_slices.append(
                f'<use href="#{uid}_ext_outer_src" {tf_attr} fill="{col}" '
                f'filter="url(#{uid}_ext_blur)" clip-path="url(#{clip_ext_id})" '
                f'data-extrude-slice="soft" data-slice-index="{idx}" data-depth-t="{t:.3f}"/>')
        ext_html = (
            f'<use href="#{uid}_ext_solid_src" fill="url(#{uid}_extrude_smooth)" '
            f'clip-path="url(#{clip_ext_id})" data-extrude-base="full-height-gradient"/>'
            + "".join(crisp_slices) + "".join(soft_slices) +
            f'<path d="{smooth["d"]}" fill="none" stroke="{cfg["line"]}" '
            f'stroke-width="{rim_sw:.2f}" stroke-linejoin="round" stroke-opacity="0.72" '
            f'clip-path="url(#{clip_solid_id})" '
            f'data-extrude-solid="single-path" data-extrude-rim="inner" '
            f'data-extrude-rim-width="{rim_sw:.2f}" data-extrude-rim-opacity="0.72" '
            f'data-wall-quads="{smooth["wall_quads"]}" '
            f'data-union-contours="{smooth["contours"]}"/>')
        mid.append(
            f'<g id="{uid}_layer_extrude" data-layer="extrude" data-extrude-mode="smooth" '
            f'data-extrude-engine="sweep-union" data-extrude-tolerance-em="{smooth["tol_em"]:.4f}" '
            f'data-extrude-tolerance-px="{smooth["tol_px"]:.3f}" data-flat-rings="{smooth["rings"]}" '
            f'data-extrude-area="{smooth["area"]:.1f}" data-extrude-outline-rl="{smooth["outline_rl"]:.2f}" '
            f'data-extrude-sweep-samples="{smooth["samples"]}" '
            f'data-extrude-shading="continuous-cielab-ramp" data-extrude-ramp-steps="{ramp_steps}" '
            f'data-extrude-slice-count="{len(ramp_slices)}" data-extrude-soft-blur="{soft_blur:.2f}" '
            f'data-extrude-far-band="removed">'
            f'<g clip-path="url(#{clip_solid_id})" data-extrude-wall-clip="{clip_ext_id}">'
            f'{ext_html}</g></g>')
    else:
        if extrude_mode == "smooth" and base_sil:
            # pathops unavailable under boolean=raw/fallback: transparent fallback to stepped
            extrude_mode = "stepped"
        hull = "".join(_silhouette_svg(base_sil, items, "#FFFFFF", "#FFFFFF", sw_px=2 * (rw + rl),
                                       dx=ex * t, dy=ey * t, fs=fs) for t in (1.0, 0.66, 0.33, 0.0))
        mid.append(f'<g id="{uid}_layer_sticker" data-layer="sticker" '
                   f'data-extrude-mode="stepped">{hull}</g>')
        ext = []
        for s in range(cfg["steps"], 0, -1):
            t = s / cfg["steps"]
            col = _mix_hex(cfg["far"], cfg["near"], min(1.0, 0.15 + 0.85 * (1.0 - t)))
            if s % 4 == 0:
                col = _mix_hex(cfg["near"], "#FFFFFF", 0.18)
            ext.append(_silhouette_svg(base_sil, items, col, col, sw_px=2 * rl, dx=ex * t, dy=ey * t, fs=fs))
        mid.append(f'<g id="{uid}_layer_extrude" data-layer="extrude" data-extrude-mode="stepped" '
                   f'data-extrude-engine="multi-offset" data-extrude-steps="{cfg["steps"]}">'
                   f'{"".join(ext)}</g>')
    # 4) sharp saturated theme outline (whole-word union)
    mid.append(f'<g id="{uid}_layer_outline" data-layer="outline">'
               f'{_silhouette_svg(base_sil, items, cfg["line"], cfg["line"], sw_px=2 * rl, fs=fs)}</g>')
    # 5) luminous multi-zone face fill + inner ribbon + crystal crescent highlights
    if style == "block_checker":
        defs.append(_pattern_stripe(f"{uid}_pat_stripe", p["cream"],
                                    _mix_hex(p["primary"], p["highlight"], 0.10), fs * 0.26, 45.0, 0.46))
        defs.append(_pattern_checker(f"{uid}_pat_checker", p["cream"],
                                     _mix_hex(p["secondary"], p["highlight"], 0.25), fs * 0.105))
        pats = ['<g data-layer="pattern_fill">']
        for it in items:
            defs.append(_clip_def(f"{uid}_gc{it['index']}", [it]))
            pat = f"{uid}_pat_stripe" if it["index"] % 2 == 0 else f"{uid}_pat_checker"
            pats.append(f'<g clip-path="url(#{uid}_gc{it["index"]})">'
                        f'<rect x="0" y="0" width="{w}" height="{h}" fill="url(#{pat})"/></g>')
        pats.append("</g>")
        fill_inner = (f'<g data-layer="base_fill">{_glyph_paths(items, fill=p["cream"])}</g>'
                      + "".join(pats) + f'<g opacity="0.36">{mesh_overlay}</g>' + micro_wrap)
        mid.append(f'<g id="{uid}_layer_fill" data-layer="fill" filter="url(#{uid}_bev_df)">{fill_inner}</g>')
    else:
        mid.append(f'<g id="{uid}_layer_fill" data-layer="fill" filter="url(#{uid}_bev_df)">{mesh_overlay}{micro_wrap}</g>')
    mid.append(_v4_highlight(style, items, sil, p, uid, fs, bounds, sil_outer=sil_outer))
    sub_svg = _subtitle_svg(subtitle, p, w, h, style, uid, 0.815 if emblem else 0.875, bounds=bounds)
    if sub_svg:
        mid.append(sub_svg)
    fg_i_html, fg_i_meta = "", {}
    floating = composition == "floating"
    allow_fg = str(fg_props or "auto").strip().lower() != "none"
    if allow_fg and ((emblem and bg_meta) or (floating and bg_tier == "rich")):
        fg_i_html, fg_i_meta = _fg_interleave_v231(
            style, p, w, h, uid, bounds, fs, theme_key, items=items,
            compact=floating)
    layers: List[str] = []
    if emblem and bg:
        layers.append(bg)
    layers.append(f'<g data-layer="mid" data-composition-part="midground">{"".join(mid)}</g>')
    if emblem and fg:
        layers.append(fg)
    if fg_i_html:
        layers.append(fg_i_html)
    emit_chrome = emblem or (floating and bg_tier == "rich" and allow_fg)
    layout_chrome = _layout_ornament_v231(layout, bounds, fs, p, uid) if emit_chrome else ""
    if layout_chrome:
        layers.append(layout_chrome)
    layer_tags = ["bg"] if (emblem and bg) else []
    layer_tags.append("mid")
    if (emblem and fg) or fg_i_html or layout_chrome:
        layer_tags.append("fg")
    fg_mode_tag = "none" if not allow_fg else "auto"
    extra = (f' data-composition="{composition}" data-boolean="{_boolean_label(items)}" '
             f'data-v4="luminous-layers" data-v6="restrained-fg" data-extrude-mode="{extrude_mode}" '
             f'data-layout="{layout}" data-layout-engine="r15" '
             f'data-fg-props-mode="{fg_mode_tag}" '
             f'data-layers="{",".join(layer_tags)}"')
    if bg_meta:
        extra += (f' data-bg-tier="rich" data-bg-halftone-screens="{bg_meta["screens"]}" '
                  f'data-bg-props="{html.escape(bg_meta["props_attr"], quote=True)}" '
                  f'data-title-core-bbox="{bg_meta["core_bbox_attr"]}" '
                  f'data-bg-hero="true" '
                  f'data-bg-hero-props="{html.escape(bg_meta["hero_props_attr"], quote=True)}" '
                  f'data-bg-hero-bbox="{bg_meta["hero_bbox_attr"]}" '
                  f'data-bg-hero-coverage-h="{bg_meta["hero_coverage_h"]:.3f}"')
    if fg_i_meta:
        extra += (f' data-fg-interleave="true" data-fg-layer-above-mid="true" '
                  f'data-fg-mode="{fg_i_meta["fg_mode"]}" '
                  f'data-fg-overlap-ratio="{fg_i_meta["fg_overlap_ratio"]:.4f}" '
                  f'data-fg-overlap-min="0.08" data-fg-overlap-max="0.22" '
                  f'data-fg-props="{html.escape(fg_i_meta["fg_props"], quote=True)}"')
    return _wrap_svg(w, h, uid, style, "material", text, missing, defs, layers, items, extra)


# === V3_NEXT ===

NEW_RENDERERS = {
    "sticker_script": _render_sticker_script,
    "bubble_candy": _render_bubble_candy,
    "block_checker": _render_block_checker,
    "chrome_sport": _render_chrome_sport,
    "retro_extrude": _render_retro_extrude,
}


def _safe_viewbox_rect(w: int, h: int, content_bounds: Optional[tuple], pad_frac: float = 0.08) -> tuple:
    """Expand viewBox to enclose canvas + real glyph extents + decoration pad (>=6% each side)."""
    cb = content_bounds or (0.0, 0.0, float(w), float(h))
    x0 = min(0.0, float(cb[0]))
    y0 = min(0.0, float(cb[1]))
    x1 = max(float(w), float(cb[2]))
    y1 = max(float(h), float(cb[3]))
    dx = max((x1 - x0) * pad_frac, 12.0)
    dy = max((y1 - y0) * pad_frac, 12.0)
    x0 -= dx; x1 += dx; y0 -= dy; y1 += dy
    ar = float(w) / max(float(h), 1.0)
    cur = (x1 - x0) / max(y1 - y0, 1e-6)
    if cur < ar:
        add = ((y1 - y0) * ar - (x1 - x0)) / 2.0
        x0 -= add; x1 += add
    elif cur > ar:
        add = ((x1 - x0) / ar - (y1 - y0)) / 2.0
        y0 -= add; y1 += add
    return (x0, y0, x1 - x0, y1 - y0)


def _apply_safe_viewbox(svg: str, w: int, h: int, content_bounds: Optional[tuple],
                        pad_frac: float = 0.08) -> str:
    import re
    x, y, vw, vh = _safe_viewbox_rect(w, h, content_bounds, pad_frac)
    m = re.search(r"<svg\b[^>]*>", svg)
    if not m:
        return svg
    tag = re.sub(r'viewBox="[^"]*"', f'viewBox="{x:.2f} {y:.2f} {vw:.2f} {vh:.2f}"', m.group(0))
    if "data-viewbox-expanded" not in tag:
        attrs = (f' data-viewbox-expanded="true" data-safe-pad="{int(round(pad_frac * 100))}" '
                 f'data-canvas="{w}x{h}"')
        if content_bounds is not None:
            cb = ",".join(f"{v:.1f}" for v in content_bounds)
            attrs += f' data-content-bbox="{cb}"'
        tag = tag[:-1] + attrs + ">"
    return svg[:m.start()] + tag + svg[m.end():]


def _title_content_bbox(style: str, bounds: tuple, fs: float) -> tuple:
    ext = {"sticker_script": 0.36, "bubble_candy": 0.36, "block_checker": 0.35,
           "chrome_sport": 0.30, "retro_extrude": 0.47}.get(style, 0.34) * fs
    return (bounds[0] - ext, bounds[1] - ext, bounds[2] + ext, bounds[3] + ext)


def _parse_viewbox(svg: str) -> List[float]:
    import re
    m = re.search(r'viewBox="\s*([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)\s*"', svg)
    return [float(m.group(i)) for i in range(1, 5)] if m else []


def generate_title_art(
    text: str,
    style: str = "staggered_kinetic",
    subtitle: str = "",
    theme: str = "",
    palette_overrides: Optional[Dict[str, str]] = None,
    width: int = 860,
    height: int = 240,
    font_family: str = DEFAULT_FONT_FAMILY,
    uid: str = "tf",
    mode: str = "material",
    seed: int = 7,
    font_slug: str = "",
    font_cjk_slug: str = "",
    composition: str = "emblem",
    boolean: str = "auto",
    stamp: str = "",
    extrude_mode: str = "smooth",
    pixel_grid: int = 0,
    bg_tier: str = "clean",
    layout: str = "standard",
    face_texture: str = "auto",
    fg_props: str = "auto",
    engine: str = "auto",
    subtitle_style: str = "auto",
    per_glyph_colors: Optional[bool] = None,
    extrude_style: str = "auto",
    outer_border: str = "auto",
    lock_case: bool = False,
) -> tuple:
    """Returns (svg, meta). V3 styles support mode='outline'|'material',
    composition='emblem'|'floating'|'text_only', boolean='auto'|'raw'|'fallback'.
    R15: composition='floating' renders frameless typography (zero emblem plaque);
    fg_props='none' omits foreground interleaving props for zero-overlap layouts.
    V2.4 (V9): engine='v9' or V9-native styles (holo_jelly, calligraphic_neon,
    pop_cutout, cross_stitch) dispatch to scripts/_title_v9.generate_title_v9."""
    eng_n = str(engine or "auto").strip().lower()
    v9_only_styles = ("holo_jelly", "calligraphic_neon", "pop_cutout", "cross_stitch")
    if eng_n == "v9" or style in v9_only_styles or str(layout or "").strip().lower() in ("auto", "two_line", "envelope_wave", "mini_poster"):
        import _title_v9 as tv9
        return tv9.generate_title_v9(
            text=text,
            style=style,
            subtitle=subtitle,
            theme=theme,
            palette_overrides=palette_overrides,
            width=width,
            height=height,
            uid=uid,
            seed=seed,
            font_slug=font_slug,
            font_cjk_slug=font_cjk_slug,
            layout="auto" if layout == "standard" and eng_n == "v9" else layout,
            subtitle_style=subtitle_style,
            per_glyph_colors=per_glyph_colors,
            extrude_style=extrude_style,
            outer_border=outer_border,
            lock_case=lock_case,
            fg_props="none" if str(fg_props or "").strip().lower() == "none" else "vector",
        )
    global _BOOLEAN_MODE
    mode_n = "outline" if str(mode).lower().startswith("out") else "material"
    extrude_n = "stepped" if str(extrude_mode or "").lower().startswith("step") else "smooth"
    tier = _bg_tier_norm(bg_tier)
    layout_n = _layout_norm(layout)
    prev_bool = _BOOLEAN_MODE
    b = str(boolean or "auto").lower()
    _BOOLEAN_MODE = "raw" if b == "raw" else ("fallback" if b.startswith("fall") or b == "none" else "auto")
    try:
        if style not in NEW_THEME_DEFAULTS:
            palette = resolve_palette(theme or "gemini_aurora", palette_overrides)
            builder = BUILDERS.get(style, build_staggered_kinetic)
            svg = builder(text, subtitle, palette, width, height, font_family, uid)
            return svg, {"style": style, "mode": "material", "engine": "legacy", "missing": [],
                         "fonts": [], "seed": seed, "bg_tier": "clean",
                         "layout": "standard", "layout_requested": layout_n}
        comp_raw = str(composition or "emblem").strip().lower()
        if comp_raw.startswith("text"):
            comp = "text_only"
        elif comp_raw.startswith("float"):
            comp = "floating"
        else:
            comp = "emblem"
        theme_use = theme or NEW_THEME_DEFAULTS[style]
        p = _style_palette(theme_use, palette_overrides)
        theme_key = _canonical_theme_key(theme_use)
        rng = random.Random(seed)
        if style == "pixel_bitmap":
            pb_bounds = (width * 0.08, height * 0.20, width * 0.92, height * 0.74)
            pdefs: List[str] = []
            pbg = pfg = ""
            pbg_meta: Dict = {}
            tier_eff = tier if (comp == "emblem" and mode_n == "material") else "clean"
            cjk_title = any(ord(ch) > 0x2E80 for ch in text)
            px_grid_h = int(pixel_grid) if int(pixel_grid or 0) > 0 else (40 if cjk_title else 34)
            px_grid_h = max(12, min(80, px_grid_h))
            px_metrics = None
            px_fg_meta: Dict = {}
            if comp == "emblem":
                if tier_eff == "rich":
                    px_core = (width * 0.10 - 6.0, height * 0.20 - 6.0,
                               width * 0.90 + 6.0, height * 0.68 + 6.0)
                    px_handles = _style_handles("pixel_bitmap", font_family, font_slug, font_cjk_slug)
                    if px_handles:
                        px_metrics = _pixel_layout_metrics(text, px_handles, width, height,
                                                           px_grid_h, emblem=True)
                else:
                    px_core = None
                db, pbg, pbg_meta = _bg_layer_v3_with_meta(
                    "pixel_bitmap", p, width, height, uid, mode_n == "outline",
                    bg_tier=tier_eff, title_rect=px_core, theme_key=theme_key,
                    pixel_metrics=px_metrics)
                df, pfg = _fg_layer_v3("pixel_bitmap", p, width, height, uid, pb_bounds, min(width, height) * 0.16,
                                       random.Random(seed * 31 + 7), subtitle, mode_n == "outline", [],
                                       stamp=stamp)
                if px_metrics:
                    pcell = float(px_metrics["cell"])
                    ptx0 = float(px_metrics["ox"])
                    pty0 = float(px_metrics["oy"])
                    ptrect = (ptx0, pty0,
                              ptx0 + px_metrics["total_cols"] * pcell,
                              pty0 + px_metrics["grid_h"] * pcell)
                    px_fg_html, px_fg_meta = _fg_pixel_interleave_v231(
                        p, uid, ptrect, pcell)
                    pfg = pfg + px_fg_html
                pdefs = db + df
            psvg_extra = (f' data-composition="{comp}" data-boolean="pixel-grid" '
                          f'data-v4="luminous-layers" data-v6="high-clarity-pixel" '
                          f'data-v8="hi-res-pixel-v8" data-extrude-mode="pixel-stepped" '
                          f'data-pixel-grid-h="{px_grid_h}" data-pixel-threshold="150" '
                          f'data-layout="standard" data-layout-requested="{layout_n}" '
                          f'data-layout-engine="r13" '
                          f'data-layers="{"bg,mid,fg" if comp == "emblem" else "mid"}"')
            if pbg_meta:
                psvg_extra += (f' data-bg-tier="rich" data-bg-halftone-screens="{pbg_meta["screens"]}" '
                               f'data-bg-props="{html.escape(pbg_meta["props_attr"], quote=True)}" '
                               f'data-title-core-bbox="{pbg_meta["core_bbox_attr"]}" '
                               f'data-bg-hero="false" data-pixel-rich="true" '
                               f'data-bg-pixel-grid="{pbg_meta["pixel_grid_attr"]}" '
                               f'data-bg-pixel-step="{pbg_meta["pixel_step"]:.5f}" '
                               f'data-bg-pixel-origin="{pbg_meta["pixel_origin_attr"]}"')
            if px_fg_meta:
                psvg_extra += (f' data-fg-interleave="true" data-fg-layer-above-mid="true" '
                               f'data-fg-mode="{px_fg_meta["fg_mode"]}" '
                               f'data-fg-overlap-ratio="{px_fg_meta["fg_overlap_ratio"]:.4f}" '
                               f'data-fg-overlap-min="0.08" data-fg-overlap-max="0.22" '
                               f'data-fg-props="{html.escape(px_fg_meta["fg_props"], quote=True)}"')
            svg = _render_pixel_bitmap(text, subtitle, p, width, height, uid, mode_n, rng,
                                       font_family, font_slug, font_cjk_slug,
                                       composition=comp, emblem_defs=pdefs, emblem_bg=pbg,
                                       emblem_fg=pfg, extra=psvg_extra, pixel_grid=px_grid_h)
            svg = _expand_viewbox_for_hero(svg, width, height)
            missing = [m for m in _parse_missing(svg)]
            pmeta = {"style": style, "mode": mode_n, "engine": "pixel_v4", "theme": theme_use,
                     "composition": comp, "boolean": "pixel-grid", "missing": missing,
                     "fonts": _parse_attr_csv(svg, "data-fonts"), "seed": seed,
                     "embolden_em": 0.0, "embolden_outer_em": 0.0,
                     "embolden_mode": "counter-preserving-v5", "engine_version": "v8",
                     "extrude_mode": "pixel-stepped",
                     "pixel_grid_h": px_grid_h, "pixel_threshold": 150, "stamp": stamp,
                     "pixel_dither": "bayer-8x8", "pixel_ramp": 9,
                     "viewBox": _parse_viewbox(svg), "safe_pad": 0.08,
                     "layout": "standard", "layout_requested": layout_n,
                     "bg_tier": "rich" if pbg_meta else "clean"}
            if pbg_meta:
                pmeta.update({"bg_halftone_screens": pbg_meta["screens"],
                              "bg_screen_angles": pbg_meta["screen_angles"],
                              "bg_props": pbg_meta["props"],
                              "bg_prop_bboxes": pbg_meta["prop_bboxes"],
                              "title_core_bbox": pbg_meta["core_bbox"],
                              "bg_halftone_dots": pbg_meta["halftone_dots"],
                              "bg_hero": None, "bg_hero_bbox": [], "bg_hero_coverage_h": 0.0,
                              "bg_hero_coverage_w": 0.0, "bg_hero_props": [],
                              "bg_hero_prop_bboxes": {},
                              "pixel_rich": True,
                              "bg_pixel_grid": pbg_meta["pixel_grid_attr"],
                              "bg_pixel_step": pbg_meta["pixel_step"],
                              "bg_pixel_origin": pbg_meta["pixel_origin_attr"]})
            if px_fg_meta:
                pmeta.update({"fg_mode": px_fg_meta["fg_mode"],
                              "fg_overlap_ratio": px_fg_meta["fg_overlap_ratio"],
                              "fg_props": px_fg_meta["fg_props"].split(","),
                              "fg_bboxes": px_fg_meta["fg_bboxes"]})
            return svg, pmeta
        handles = _style_handles(style, font_family, font_slug, font_cjk_slug)
        if not handles:
            raise RuntimeError("NO_USABLE_FONT")
        items, missing, fs, bounds = _layout_title(text, style, width, height, rng, handles,
                                                   emblem=(comp == "emblem"), layout=layout_n)
        tier_eff = tier if (comp in ("emblem", "floating") and mode_n == "material") else "clean"
        if mode_n == "outline":
            svg = _render_v3_outline(style, items, subtitle, p, width, height, uid, fs, rng, bounds,
                                     text, missing, comp, seed, layout=layout_n)
        else:
            svg = _render_v3_material(style, items, subtitle, p, width, height, uid, fs, rng, bounds,
                                      text, missing, comp, seed, stamp=stamp, extrude_mode=extrude_n,
                                      bg_tier=tier_eff, theme_key=theme_key, layout=layout_n,
                                      face_texture=face_texture, fg_props=fg_props)
        content_bbox = _title_content_bbox(style, bounds, fs)
        svg = _apply_safe_viewbox(svg, width, height, content_bbox, 0.08)
        svg = _expand_viewbox_for_hero(svg, width, height)
        word_gaps = _measure_word_gaps(items)
        hole_orig = sum(float(it["glyph"].get("hole_area_orig", 0.0)) for it in items)
        hole_after = sum(float(it["glyph"].get("hole_area_after", 0.0)) for it in items)
        em = re.search(r'data-extrude-mode="([^"]+)"', svg)
        em_eff = em.group(1) if em else extrude_n
        rich_actual = 'data-bg-tier="rich"' in svg
        meta = {"style": style, "mode": mode_n, "engine": "outline_v4", "engine_version": "v8", "theme": theme_use,
                "composition": comp, "boolean": _boolean_label(items),
                "missing": missing, "fonts": sorted({it["font"] for it in items}),
                "font_size": round(fs, 1), "items": len(items), "seed": seed, "stamp": stamp,
                "extrude_mode": em_eff, "bg_tier": "rich" if rich_actual else "clean",
                # locked R3 regression field (v4 compat value); v5 applied offset below
                "embolden_em": STYLE_EMBOSS_V4_COMPAT.get(style, 0.0),
                "embolden_outer_em": STYLE_EMBOSS.get(style, 0.0),
                "embolden_mode": "counter-preserving-v5",
                "word_space_em": float(STYLE_CONFIG.get(style, {}).get("word_space", 0.24)),
                "word_gaps": word_gaps,
                "hole_area_orig_em2": round(hole_orig, 6),
                "hole_area_after_em2": round(hole_after, 6),
                "hole_retention": {it["ch"]: round(float(it["glyph"].get("hole_retention", 1.0)), 4)
                                   for it in items},
                "title_bbox": [round(v, 2) for v in bounds],
                "layout": layout_n,
                "content_bbox": [round(v, 2) for v in content_bbox],
                "viewBox": _parse_viewbox(svg), "safe_pad": 0.08,
                "color_space": (re.search(r'data-color-space="([^"]+)"', svg).group(1)
                                if re.search(r'data-color-space="([^"]+)"', svg) else None),
                "fg_props_mode": "none" if str(fg_props or "auto").strip().lower() == "none" else "auto",
                "glyph_geometries": [{
                    "index": int(it["index"]),
                    "char": it["ch"],
                    "font": it["font"],
                    "bbox": [round(v, 2) for v in _item_actual_bbox(it)],
                    "transform": it["tf"],
                    "path_d": it["glyph"].get("d", ""),
                } for it in items],
                "raw_contours": {it["ch"]: it["glyph"].get("raw_contours", 0) for it in items},
                "clean_contours": {it["ch"]: it["glyph"].get("clean_contours", 0) for it in items}}
        if rich_actual:
            m_screens = re.search(r'data-bg-halftone-screens="(\d+)"', svg)
            m_props = re.search(r'data-bg-props="([^"]*)"', svg)
            m_core = re.search(r'data-title-core-bbox="([^"]*)"', svg)
            m_dots = re.search(r'data-halftone-dots="(\d+)"', svg)
            m_hero_box = re.search(r'data-bg-hero-bbox="([^"]*)"', svg)
            m_hero_cov = re.search(r'data-bg-hero-coverage-h="([^"]*)"', svg)
            m_hero_props = re.search(r'data-bg-hero-props="([^"]*)"', svg)
            m_fg_ratio = re.search(r'data-fg-overlap-ratio="([0-9.]+)"', svg)
            m_fg_props = re.search(r'data-fg-props="([^"]*)"', svg)
            props_ids = [p.split("@")[0] for p in (m_props.group(1).split(",") if m_props and m_props.group(1) else [])]
            prop_box_meta: Dict[str, List[float]] = {}
            for mm in re.finditer(r'data-bg-part="rich-prop"[^>]*data-prop-id="([^"]+)"[^>]*data-prop-bbox="([^"]+)"', svg):
                prop_box_meta[mm.group(1)] = [float(x) for x in mm.group(2).split(",")]
            hero_box_meta: Dict[str, List[float]] = {}
            for mm in re.finditer(r'data-hero-prop="([^"]+)"[^>]*data-prop-bbox="([^"]+)"', svg):
                hero_box_meta[mm.group(1)] = [float(x) for x in mm.group(2).split(",")]
            hero_ids = [p.split("@")[0] for p in (m_hero_props.group(1).split(",") if m_hero_props and m_hero_props.group(1) else [])]
            meta.update({
                "bg_halftone_screens": int(m_screens.group(1)) if m_screens else 0,
                "bg_props": props_ids,
                "bg_props_attr": m_props.group(1) if m_props else "",
                "bg_prop_bboxes": prop_box_meta,
                "title_core_bbox": [float(x) for x in m_core.group(1).split(",")] if m_core else [],
                "bg_halftone_dots": int(m_dots.group(1)) if m_dots else 0,
                "bg_hero_bbox": [float(x) for x in m_hero_box.group(1).split(",")] if m_hero_box else [],
                "bg_hero_coverage_h": float(m_hero_cov.group(1)) if m_hero_cov else 0.0,
                "bg_hero_props": hero_ids,
                "bg_hero_prop_bboxes": hero_box_meta,
                "fg_mode": "foreground-interleave",
                "fg_overlap_ratio": float(m_fg_ratio.group(1)) if m_fg_ratio else 0.0,
                "fg_props": [p.split("@")[0] for p in m_fg_props.group(1).split(",")]
                            if m_fg_props and m_fg_props.group(1) else [],
            })
        return svg, meta
    finally:
        _BOOLEAN_MODE = prev_bool


def _parse_missing(svg: str) -> List[str]:
    import re
    m = re.search(r'data-missing="([^"]*)"', svg)
    return [x for x in (m.group(1).split(",") if m and m.group(1) else []) if x]


def _parse_attr_csv(svg: str, attr: str) -> List[str]:
    import re
    m = re.search(attr + r'="([^"]*)"', svg)
    return [x for x in (m.group(1).split(",") if m and m.group(1) else []) if x]


def _new_style_proxy(*args, **kwargs):
    """Placeholder value in BUILDERS for V2 styles (dispatched by generate_title_art)."""
    raise NotImplementedError("V2 styles are built through generate_title_svg / generate_title_art")


OLD_BUILDERS = {
    "staggered_kinetic": build_staggered_kinetic,
    "arc_ribbon": build_arc_ribbon,
    "split_slice": build_split_slice,
    "chrome_bevel": build_chrome_bevel,
    "vertical_jp_stack": build_vertical_jp_stack,
}
BUILDERS = dict(OLD_BUILDERS)
for _sid in NEW_THEME_DEFAULTS:
    BUILDERS[_sid] = _new_style_proxy
V9_NEW_STYLES = ("holo_jelly", "calligraphic_neon", "pop_cutout", "cross_stitch")
for _sid in V9_NEW_STYLES:
    BUILDERS[_sid] = _new_style_proxy


def generate_title_svg(
    text: str,
    style: str = "staggered_kinetic",
    subtitle: str = "",
    theme: str = "",
    palette_overrides: Optional[Dict[str, str]] = None,
    width: int = 860,
    height: int = 240,
    font_family: str = DEFAULT_FONT_FAMILY,
    uid: str = "tf",
    mode: str = "material",
    seed: int = 7,
    font_slug: str = "",
    font_cjk_slug: str = "",
    composition: str = "emblem",
    boolean: str = "auto",
    stamp: str = "",
    extrude_mode: str = "smooth",
    pixel_grid: int = 0,
    bg_tier: str = "clean",
    layout: str = "standard",
    face_texture: str = "auto",
) -> str:
    svg, _meta = generate_title_art(
        text=text, style=style, subtitle=subtitle, theme=theme,
        palette_overrides=palette_overrides, width=width, height=height,
        font_family=font_family, uid=uid, mode=mode, seed=seed,
        font_slug=font_slug, font_cjk_slug=font_cjk_slug,
        composition=composition, boolean=boolean, stamp=stamp,
        extrude_mode=extrude_mode, pixel_grid=pixel_grid, bg_tier=bg_tier,
        layout=layout, face_texture=face_texture,
    )
    return svg


def main() -> int:
    try:
        import sys as _sys
        _sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="Artboard V2.3.0 Stylized Title SVG Forge (outline + material decoupled)")
    parser.add_argument("--text", default="", help="Main display title text")
    parser.add_argument("--subtitle", default="", help="Optional secondary badge/rubi text")
    parser.add_argument("--style", default="staggered_kinetic", choices=sorted(BUILDERS.keys()))
    parser.add_argument("--theme", default="", choices=[""] + sorted(THEME_PRESETS.keys()),
                        help="Theme preset; empty = style default (legacy styles fall back to gemini_aurora)")
    parser.add_argument("--primary", default="", help="Override primary hex color")
    parser.add_argument("--secondary", default="", help="Override secondary hex color")
    parser.add_argument("--accent", default="", help="Override accent hex color")
    parser.add_argument("--width", type=int, default=860)
    parser.add_argument("--height", type=int, default=240)
    parser.add_argument("--font", default=DEFAULT_FONT_FAMILY,
                        help="Font slug/path override (e.g. ma-shan-zheng) or legacy CSS family string")
    parser.add_argument("--font-cjk", default="", help="Optional CJK fallback font slug/path")
    parser.add_argument("--uid", default="tf")
    parser.add_argument("--mode", default="material", choices=["material", "outline"],
                        help="V2 styles: material (full editable SVG) or outline (B/W glyph structure check)")
    parser.add_argument("--composition", default="emblem", choices=["emblem", "floating", "text_only"],
                        help="V3/V9 styles: emblem | floating (frameless) | text_only")
    parser.add_argument("--fg-props", default="auto", choices=["auto", "none", "vector"],
                        help="Foreground interleaving props mode: auto | none | vector")
    parser.add_argument("--engine", default="auto", choices=["auto", "v9", "v8"],
                        help="Title engine version: auto (v9 for new styles/layouts) | v9 | v8")
    parser.add_argument("--subtitle-style", default="auto", choices=["auto", "pill", "editorial"],
                        help="V9 contrasting subtitle style (never clones hero sticker)")
    parser.add_argument("--extrude-style", default="auto", choices=["auto", "solid", "hatched", "none"],
                        help="V9 3D extrusion treatment: auto | solid | hatched | none")
    parser.add_argument("--outer-border", default="auto",
                        choices=["auto", "sticker", "double_counter", "cream_sticker", "dashed_sticker", "none"],
                        help="V9 unified outer die-cut contour treatment")
    parser.add_argument("--lock-case", action="store_true",
                        help="V9: keep ALL-CAPS input instead of auto Title-Case normalization on cursives")
    parser.add_argument("--boolean", default="auto", choices=["auto", "raw", "fallback"],
                        help="Glyph contour boolean union: auto (pathops if installed) / raw / fallback split-stroke")
    parser.add_argument("--stamp", default="",
                        help="V6 optional micro diamond stamp text (default empty = no stamp rendered)")
    parser.add_argument("--extrude-mode", default="smooth", choices=["smooth", "stepped"],
                        help="V8 3D extrusion: smooth = true vector sweep-union (default), stepped = classic multi-offset stack")
    parser.add_argument("--pixel-grid", type=int, default=0,
                        help="V8 pixel_bitmap grid rows override (default: 34 EN / 40 CJK)")
    parser.add_argument("--bg-tier", default="clean", choices=["clean", "rich"],
                        help="V2.3.1 R11 background tier: clean = R9 minimal emblem (default); "
                             "rich = decisive hero theme centerpiece behind the title + "
                             "pop-flat halftone screens + theme-recolored Cel-Vector props")
    parser.add_argument("--layout", default="standard",
                        choices=list(TITLE_LAYOUTS) + ["auto", "two_line", "envelope_wave", "mini_poster"],
                        help="Layout grammar: standard | staggered | arched | bilingual_hero | "
                             "vintage_poster | emblem_wrap | auto | two_line | envelope_wave | mini_poster")
    parser.add_argument("--face-texture", default="auto", choices=list(FACE_TEXTURES),
                        help="R14 face micro-texture: auto | clean | lattice | silk | sparkle")
    parser.add_argument("--seed", type=int, default=7, help="Deterministic layout/decoration seed")
    parser.add_argument("--out", default="", help="Output SVG file path (stdout if omitted)")
    parser.add_argument("--list-presets", action="store_true", help="Print JSON presets and exit")
    args = parser.parse_args()

    if args.list_presets:
        print(json.dumps({
            "styles": sorted(BUILDERS.keys()),
            "legacy_styles": sorted(OLD_BUILDERS.keys()),
            "v2_styles": sorted(NEW_THEME_DEFAULTS.keys()),
            "v9_styles": ["holo_jelly", "chrome_sport", "sticker_script", "bubble_candy",
                          "pop_cutout", "retro_extrude", "block_checker", "calligraphic_neon",
                          "pixel_bitmap", "cross_stitch"],
            "modes": ["material", "outline"],
            "compositions": ["emblem", "floating", "text_only"],
            "boolean_modes": ["auto", "raw", "fallback"],
            "extrude_modes": ["smooth", "stepped"],
            "default_extrude_mode": "smooth",
            "bg_tiers": list(BG_TIERS),
            "default_bg_tier": DEFAULT_BG_TIER,
            "rich_bg_hero": {k: {"vector": v["vector"],
                                 "props": [p["prop"] for p in v["props"]]}
                             for k, v in RICH_STYLE_HERO.items()},
            "rich_bg_hero_props": {k: [p["prop"] for p in v["props"]]
                                   for k, v in RICH_STYLE_HERO.items()},
            "rich_bg_props": {k: [p["prop"] for p in v] for k, v in RICH_STYLE_PROPS.items()},
            "rich_bg_halftone_screens": dict(RICH_STYLE_HALFTONE_SCREENS),
            "rich_bg_screen_angles": {k: list(v) for k, v in RICH_STYLE_SCREEN_ANGLES.items()},
            "pixel_grid_defaults": {"en": 34, "cjk": 40},
            "pixel_dither": "bayer-8x8",
            "layouts": list(TITLE_LAYOUTS),
            "default_layout": "standard",
            "layout_pixel_fallback": "standard",
            "pathops_available": _pathops_available(),
            "style_fonts": {k: [s[0] for s in v] for k, v in STYLE_STACKS.items()},
            "themes": THEME_PRESETS,
        }, ensure_ascii=False, indent=2))
        return 0
    if not args.text:
        parser.error("--text is required unless --list-presets is set")

    overrides = {"primary": args.primary, "secondary": args.secondary, "accent": args.accent}
    svg, meta = generate_title_art(
        text=args.text, style=args.style, subtitle=args.subtitle, theme=args.theme,
        palette_overrides=overrides, width=args.width, height=args.height,
        font_family=args.font, uid=args.uid, mode=args.mode, seed=args.seed,
        font_slug=args.font if args.font != DEFAULT_FONT_FAMILY else "",
        composition=args.composition, boolean=args.boolean,
        font_cjk_slug=args.font_cjk, stamp=args.stamp,
        extrude_mode=args.extrude_mode, pixel_grid=args.pixel_grid,
        bg_tier=args.bg_tier, layout=args.layout, face_texture=args.face_texture,
        fg_props=args.fg_props, engine=args.engine, subtitle_style=args.subtitle_style,
        extrude_style=args.extrude_style, outer_border=args.outer_border,
        lock_case=bool(args.lock_case),
    )
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(svg, encoding="utf-8")
        res = {"ok": True, "path": str(out_path), "bytes": len(svg)}
        res.update(meta)
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(svg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
