#!/usr/bin/env python3
"""
Artboard V2.3.0 — Vector Ornaments Generator (二次元装饰矢量元件生成器)
Pure-SVG decorative elements & frames for ACG merch, tickets, badges & posters.

V2.3.1 R2 architecture:
  - legacy 6 kinds kept compatible: holo_mesh / hud_frame / sparkle_cluster /
    checker_ribbon / ticket_diecut / diamond_crest
  - flowing_ribbon   : Frenet normal-offset constant-width satin ribbon with
    fold-face shading layers (front highlight / back dark fold / soft shadow)
  - lace_scallop_frame: multi-layer scalloped lace (outer wave scallops + eyelet
    cut-outs via mask + inner gold stitch + corner sparkle rosettes) / stamp / sticker
  - gingham_checker_stage: gingham / checker / dots / perspective_grid + fade mask
  - motif_cluster    : assembles real designer SVG assets from assets/ornaments/
    (open-source MIT + project 2K props auto-vectorized with vtracer + math
    primitives) with theme recolor, protect_rects avoidance and data-ab-id anchors
  - print_process_layers: cutline / white_ink / spot_uv schematic layers
"""

from __future__ import annotations

import argparse
import html
import json
import math
import random
from pathlib import Path
from typing import Dict, List, Optional

SVG_NS = "http" + "://www.w3.org/2000/svg"
ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets" / "ornaments"

THEME_PRESETS: Dict[str, Dict[str, str]] = {
    "gemini_aurora": {
        "bg": "#0F1429",
        "primary": "#4E86F5",
        "secondary": "#9B72CB",
        "accent": "#F06AA8",
        "highlight": "#EAF2FF",
        "line": "#B8CEFF",
    },
    "cyber_aqua": {
        "bg": "#071426",
        "primary": "#00E5FF",
        "secondary": "#3D5AFE",
        "accent": "#FF4081",
        "highlight": "#E0FAFF",
        "line": "#7FEFFF",
    },
    "sakura_pop": {
        "bg": "#FFF6FA",
        "primary": "#FF6B9D",
        "secondary": "#FFC15E",
        "accent": "#7A5AF8",
        "highlight": "#FFFFFF",
        "line": "#D94884",
    },
    "obsidian_gold": {
        "bg": "#111116",
        "primary": "#F0C869",
        "secondary": "#9E7830",
        "accent": "#F9F1DC",
        "highlight": "#FFF8E7",
        "line": "#D9B45B",
    },
    "matcha_acid": {
        "bg": "#0D1A14",
        "primary": "#B8F331",
        "secondary": "#1AD69D",
        "accent": "#FF4FA3",
        "highlight": "#F4FFE0",
        "line": "#99E85B",
    },
    # ---- V2.3.1 主题色槽（与 title_forge 对齐）----
    "cherry_tea": {
        "bg": "#FFF4F1", "primary": "#FF5C86", "secondary": "#FFC2D1", "accent": "#D81E4B",
        "highlight": "#FFF8EC", "ink": "#5A1230", "stroke": "#FFFFFF", "shadow": "#9E1B47",
        "deep": "#7E1638", "cream": "#FFF1D6", "leaf": "#4E9F5B", "mid": "#FF8FA8", "line": "#D81E4B",
    },
    "astral_night": {
        "bg": "#14143A", "primary": "#8C86FF", "secondary": "#6FE7E0", "accent": "#FF7AD9",
        "highlight": "#F2F0FF", "ink": "#1B1440", "stroke": "#FFFFFF", "shadow": "#2B1F6B",
        "deep": "#221755", "cream": "#E9E6FF", "leaf": "#69E0D0", "mid": "#5C5AE0", "line": "#8C86FF",
    },
    "citrus_pop": {
        "bg": "#FFFBE6", "primary": "#B6E82E", "secondary": "#FFB23E", "accent": "#00C2A8",
        "highlight": "#FFFFFF", "ink": "#17423A", "stroke": "#FFFFFF", "shadow": "#1E7A56",
        "deep": "#17614A", "cream": "#FFF6CC", "leaf": "#7BC93C", "mid": "#FFD23F", "line": "#00C2A8",
    },
    "candy_pop": {
        "bg": "#FFF5FB", "primary": "#FF9CD4", "secondary": "#A9D8FF", "accent": "#B58BFF",
        "highlight": "#FFFFFF", "ink": "#4A2568", "stroke": "#FFFFFF", "shadow": "#7B3FA8",
        "deep": "#5E2D86", "cream": "#FFF0F8", "leaf": "#9BE7C4", "mid": "#FFC2E8", "line": "#B58BFF",
    },
    "garden_checker": {
        "bg": "#FFF8F0", "primary": "#E8324F", "secondary": "#FF8FA3", "accent": "#2F7D4F",
        "highlight": "#FFFDF6", "ink": "#4A1420", "stroke": "#FFFFFF", "shadow": "#8E1B32",
        "deep": "#6E1325", "cream": "#FFF3DC", "leaf": "#3E9B63", "mid": "#FF5C72", "line": "#E8324F",
    },
    "y2k_chrome": {
        "bg": "#F3F7FF", "primary": "#7BDFFF", "secondary": "#4FC3FF", "accent": "#FF5BD0",
        "highlight": "#FFFFFF", "ink": "#12143A", "stroke": "#FFFFFF", "shadow": "#2A2C74",
        "deep": "#1A1C52", "cream": "#FFFFFF", "leaf": "#36E0D0", "mid": "#A78BFF", "line": "#4FC3FF",
    },
    "retro_america": {
        "bg": "#FFF4DC", "primary": "#F2542D", "secondary": "#FFC145", "accent": "#1F6F78",
        "highlight": "#FFF9EC", "ink": "#3B1A12", "stroke": "#FFF7E8", "shadow": "#7A2A17",
        "deep": "#5C1D10", "cream": "#FFEFC9", "leaf": "#2E8B6B", "mid": "#E8431F", "line": "#F2542D",
    },
    "pixel_arcade": {
        "bg": "#1A1230", "primary": "#FF5AA8", "secondary": "#4AD7FF", "accent": "#FFE066",
        "highlight": "#FFFFFF", "ink": "#241640", "stroke": "#FFFFFF", "shadow": "#120B24",
        "deep": "#0E0820", "cream": "#FFF3B0", "leaf": "#7CFF9E", "mid": "#B66BFF", "line": "#FF5AA8",
    },
}


try:  # V4: unified PCCS color system (adds pccs_* themes + refreshes ACG palettes)
    import acg_color as _acg_color  # type: ignore
    for _tk, _tv in _acg_color.all_theme_palettes().items():
        THEME_PRESETS.setdefault(_tk, {})
        THEME_PRESETS[_tk].update(_tv)
except Exception:  # pragma: no cover
    _acg_color = None


def resolve_palette(theme: str, overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    base = dict(THEME_PRESETS.get(theme, THEME_PRESETS["gemini_aurora"]))
    if overrides:
        for k, v in overrides.items():
            if v:
                base[k] = v
    return base


def _star4(cx: float, cy: float, r: float) -> str:
    ri = r * 0.22
    return (
        f"M {cx:.1f} {cy - r:.1f} "
        f"Q {cx + ri:.1f} {cy - ri:.1f} {cx + r:.1f} {cy:.1f} "
        f"Q {cx + ri:.1f} {cy + ri:.1f} {cx:.1f} {cy + r:.1f} "
        f"Q {cx - ri:.1f} {cy + ri:.1f} {cx - r:.1f} {cy:.1f} "
        f"Q {cx - ri:.1f} {cy - ri:.1f} {cx:.1f} {cy - r:.1f} Z"
    )


# ---------------------------------------------------------------------------
# V5 iron law 1 helpers — closed tapered shapes (zero-width tips, no blunt ends)
# ---------------------------------------------------------------------------
def _cubic_pt(p0, p1, p2, p3, t: float) -> tuple:
    u = 1.0 - t
    return (u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
            u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1])


def _tapered_band_d(p0, p1, p2, p3, max_half: float, samples: int = 24,
                    power: float = 0.72) -> str:
    """Closed ribbon band along a cubic bezier: half-width tapers to 0px at both tips."""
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


def _spindle_d(x0: float, y0: float, x1: float, y1: float, half_w: float) -> str:
    """Closed spindle (0px tips) along a segment — replaces blunt open lines."""
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * half_w, dx / ln * half_w
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    return (f"M{x0:.2f},{y0:.2f} Q{mx + nx:.2f},{my + ny:.2f} {x1:.2f},{y1:.2f} "
            f"Q{mx - nx:.2f},{my - ny:.2f} {x0:.2f},{y0:.2f} Z")


def _poly_stripe_d(pts: List[tuple], half_w: float, taper: bool = True) -> str:
    """Closed tapered band along a polyline (used for silk ridges / fold crests)."""
    if len(pts) < 2:
        return ""
    left, right = [], []
    n = len(pts)
    for i, (x, y) in enumerate(pts):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, n - 1)]
        tx, ty = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / ln, tx / ln
        t = i / max(n - 1, 1)
        hw = half_w * ((math.sin(math.pi * t) ** 0.7) if taper else 1.0)
        left.append((x + nx * hw, y + ny * hw))
        right.append((x - nx * hw, y - ny * hw))
    p = left + right[::-1]
    return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in p) + " Z"


def build_holo_mesh(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "") -> str:
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<defs>'
        f'<radialGradient id="{uid}_o1" cx="22%" cy="24%" r="58%">'
        f'<stop offset="0%" stop-color="{palette["primary"]}" stop-opacity="0.88"/>'
        f'<stop offset="100%" stop-color="{palette["primary"]}" stop-opacity="0"/>'
        f'</radialGradient>'
        f'<radialGradient id="{uid}_o2" cx="82%" cy="28%" r="55%">'
        f'<stop offset="0%" stop-color="{palette["accent"]}" stop-opacity="0.82"/>'
        f'<stop offset="100%" stop-color="{palette["accent"]}" stop-opacity="0"/>'
        f'</radialGradient>'
        f'<radialGradient id="{uid}_o3" cx="54%" cy="84%" r="60%">'
        f'<stop offset="0%" stop-color="{palette["secondary"]}" stop-opacity="0.84"/>'
        f'<stop offset="100%" stop-color="{palette["secondary"]}" stop-opacity="0"/>'
        f'</radialGradient>'
        f'<pattern id="{uid}_dots" width="22" height="22" patternUnits="userSpaceOnUse">'
        f'<circle cx="2" cy="2" r="1.1" fill="{palette["highlight"]}" opacity="0.22"/>'
        f'</pattern>'
        f'</defs>'
        f'<rect width="{width}" height="{height}" fill="{palette["bg"]}"/>'
        f'<rect width="{width}" height="{height}" fill="url(#{uid}_o1)"/>'
        f'<rect width="{width}" height="{height}" fill="url(#{uid}_o2)"/>'
        f'<rect width="{width}" height="{height}" fill="url(#{uid}_o3)"/>'
        f'<rect width="{width}" height="{height}" fill="url(#{uid}_dots)"/>'
        f'</svg>'
    )


def build_hud_frame(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "SPEC // 0230") -> str:
    pad = 22
    arm = 36
    bars: List[str] = []
    bx = width - pad - 116
    by = height - pad - 24
    pattern = [2, 4, 1, 3, 2, 1, 5, 2, 3, 1, 2, 4, 1, 2, 3, 2]
    cursor = bx
    for idx, bw in enumerate(pattern):
        if idx % 2 == 0:
            bars.append(f'<rect x="{cursor:.1f}" y="{by:.1f}" width="{bw * 2:.1f}" height="18" fill="{palette["line"]}" opacity="0.82"/>')
        cursor += bw * 2 + 2
    ticks = []
    for i in range(0, 11):
        tx = pad + 56 + i * 16
        th = 10 if i % 5 == 0 else 5
        ticks.append(f'<line x1="{tx}" y1="{pad}" x2="{tx}" y2="{pad + th}" stroke="{palette["line"]}" stroke-width="1.4" opacity="0.72"/>')
    esc = html.escape(label or "SPEC // 0230")
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<g fill="none" stroke="{palette["line"]}" stroke-width="2.2" opacity="0.88">'
        f'<path d="M {pad} {pad + arm} L {pad} {pad} L {pad + arm} {pad}"/>'
        f'<path d="M {width - pad - arm} {pad} L {width - pad} {pad} L {width - pad} {pad + arm}"/>'
        f'<path d="M {pad} {height - pad - arm} L {pad} {height - pad} L {pad + arm} {height - pad}"/>'
        f'<path d="M {width - pad - arm} {height - pad} L {width - pad} {height - pad} L {width - pad} {height - pad - arm}"/>'
        f'<rect x="{pad + 10}" y="{pad + 10}" width="{width - (pad + 10) * 2}" height="{height - (pad + 10) * 2}" '
        f'stroke="{palette["primary"]}" stroke-width="1" stroke-dasharray="8 6" opacity="0.5"/>'
        f'</g>'
        f'<g>{"".join(ticks)}</g>'
        f'<text x="{pad + 16}" y="{height - pad - 10}" font-family="Consolas, monospace" font-size="12" '
        f'font-weight="700" letter-spacing="2.5" fill="{palette["highlight"]}" opacity="0.88">{esc}</text>'
        f'<g>{"".join(bars)}</g>'
        f'</svg>'
    )


def build_sparkle_cluster(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "") -> str:
    cx, cy = width * 0.5, height * 0.5
    r = min(width, height) * 0.34
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<defs>'
        f'<filter id="{uid}_sp_glow" x="-100%" y="-100%" width="300%" height="300%">'
        f'<feGaussianBlur stdDeviation="3.4"/></filter>'
        f'<radialGradient id="{uid}_sp_star" cx="38%" cy="32%" r="76%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.46" stop-color="{palette["highlight"]}"/>'
        f'<stop offset="1" stop-color="{palette["primary"]}"/></radialGradient>'
        f'<radialGradient id="{uid}_sp_accent" cx="38%" cy="32%" r="76%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.46" stop-color="{palette["accent"]}"/>'
        f'<stop offset="1" stop-color="{palette["secondary"]}"/></radialGradient>'
        f'<radialGradient id="{uid}_sp_pearl" cx="34%" cy="28%" r="78%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.42" stop-color="{palette["highlight"]}"/>'
        f'<stop offset="0.80" stop-color="{palette["secondary"]}"/><stop offset="1" stop-color="{palette["primary"]}"/>'
        f'</radialGradient></defs>'
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r * 1.15:.1f}" ry="{r * 0.48:.1f}" '
        f'transform="rotate(-22 {cx:.1f} {cy:.1f})" fill="none" stroke="{palette["line"]}" '
        f'stroke-width="2" stroke-dasharray="8 5" opacity="0.78"/>'
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r * 0.92:.1f}" ry="{r * 0.36:.1f}" '
        f'transform="rotate(28 {cx:.1f} {cy:.1f})" fill="none" stroke="{palette["accent"]}" '
        f'stroke-width="1.6" opacity="0.72"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.62:.1f}" fill="{palette["primary"]}" '
        f'opacity="0.42" filter="url(#{uid}_sp_glow)"/>'
        f'<path d="{_star4(cx, cy, r * 0.55)}" fill="url(#{uid}_sp_star)" '
        f'stroke="{_darken_same_hue(palette["primary"], 0.22)}" stroke-width="0.75" stroke-opacity="0.45" data-deco="star"/>'
        f'<path d="{_star4(cx - r * 0.72, cy - r * 0.42, r * 0.24)}" fill="url(#{uid}_sp_accent)" '
        f'stroke="{_darken_same_hue(palette["accent"], 0.22)}" stroke-width="0.7" stroke-opacity="0.45" data-deco="star"/>'
        f'<path d="{_star4(cx + r * 0.76, cy + r * 0.36, r * 0.28)}" fill="url(#{uid}_sp_accent)" '
        f'stroke="{_darken_same_hue(palette["accent"], 0.22)}" stroke-width="0.7" stroke-opacity="0.45" data-deco="star"/>'
        f'<circle cx="{cx - r * 0.14:.1f}" cy="{cy - r * 0.16:.1f}" r="{max(2.0, r * 0.07):.1f}" '
        f'fill="#FFFFFF" data-crystal="true"/>'
        f'<circle cx="{cx + r * 0.62:.1f}" cy="{cy - r * 0.52:.1f}" r="7" fill="{palette["secondary"]}" '
        f'opacity="0.45" filter="url(#{uid}_sp_glow)"/>'
        f'<circle cx="{cx + r * 0.62:.1f}" cy="{cy - r * 0.52:.1f}" r="5" fill="url(#{uid}_sp_pearl)" '
        f'stroke="{_darken_same_hue(palette["primary"], 0.22)}" stroke-width="0.65" stroke-opacity="0.45" data-deco="pearl"/>'
        f'<circle cx="{cx + r * 0.62 - 1.5:.1f}" cy="{cy - r * 0.52 - 1.6:.1f}" r="1.7" fill="#FFFFFF" data-crystal="true"/>'
        f'<circle cx="{cx - r * 0.58:.1f}" cy="{cy + r * 0.54:.1f}" r="6" fill="{palette["accent"]}" '
        f'opacity="0.40" filter="url(#{uid}_sp_glow)"/>'
        f'<circle cx="{cx - r * 0.58:.1f}" cy="{cy + r * 0.54:.1f}" r="4" fill="url(#{uid}_sp_pearl)" '
        f'stroke="{_darken_same_hue(palette["primary"], 0.22)}" stroke-width="0.6" stroke-opacity="0.45" data-deco="pearl"/>'
        f'<circle cx="{cx - r * 0.58 - 1.2:.1f}" cy="{cy + r * 0.54 - 1.3:.1f}" r="1.4" fill="#FFFFFF" data-crystal="true"/>'
        f'</svg>'
    )


def build_checker_ribbon(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "LIMITED EDITION") -> str:
    sq = max(12, min(20, height // 3))
    cells: List[str] = []
    cols = int(width / sq) + 2
    for row in range(2):
        for col in range(cols):
            if (row + col) % 2 == 0:
                cells.append(f'<rect x="{col * sq}" y="{row * sq}" width="{sq}" height="{sq}" fill="{palette["primary"]}" opacity="0.9"/>')
            else:
                cells.append(f'<rect x="{col * sq}" y="{row * sq}" width="{sq}" height="{sq}" fill="{palette["highlight"]}" opacity="0.92"/>')
    esc = html.escape(label or "LIMITED EDITION")
    bar_y = sq * 2
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<g>{"".join(cells)}</g>'
        f'<rect x="0" y="{bar_y}" width="{width}" height="{max(22, height - bar_y)}" fill="{palette["bg"]}"/>'
        f'<line x1="0" y1="{bar_y}" x2="{width}" y2="{bar_y}" stroke="{palette["accent"]}" stroke-width="3"/>'
        f'<text x="{width * 0.5:.1f}" y="{bar_y + max(16, (height - bar_y) * 0.65):.1f}" text-anchor="middle" '
        f'font-family="Montserrat, Arial, sans-serif" font-size="13" font-weight="800" letter-spacing="6" '
        f'fill="{palette["highlight"]}">{esc}  ✦  {esc}</text>'
        f'</svg>'
    )


def build_ticket_diecut(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "NO. 0230") -> str:
    notch_r = min(width, height) * 0.055
    stub_x = width * 0.76
    esc = html.escape(label or "NO. 0230")
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<defs>'
        f'<linearGradient id="{uid}_tborder" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0%" stop-color="{palette["primary"]}"/>'
        f'<stop offset="50%" stop-color="{palette["highlight"]}"/>'
        f'<stop offset="100%" stop-color="{palette["accent"]}"/>'
        f'</linearGradient>'
        f'</defs>'
        f'<path d="M 18 12 H {stub_x - notch_r:.1f} A {notch_r:.1f} {notch_r:.1f} 0 0 0 {stub_x + notch_r:.1f} 12 '
        f'H {width - 18} Q {width - 12} 12 {width - 12} 18 V {height - 18} Q {width - 12} {height - 12} {width - 18} {height - 12} '
        f'H {stub_x + notch_r:.1f} A {notch_r:.1f} {notch_r:.1f} 0 0 0 {stub_x - notch_r:.1f} {height - 12} '
        f'H 18 Q 12 {height - 12} 12 {height - 18} V 18 Q 12 12 18 12 Z" '
        f'fill="none" stroke="url(#{uid}_tborder)" stroke-width="3.2"/>'
        f'<line x1="{stub_x:.1f}" y1="{12 + notch_r + 6:.1f}" x2="{stub_x:.1f}" y2="{height - 12 - notch_r - 6:.1f}" '
        f'stroke="{palette["line"]}" stroke-width="2" stroke-dasharray="7 7" opacity="0.8"/>'
        f'<text x="{stub_x + (width - stub_x) * 0.5:.1f}" y="{height - 26:.1f}" text-anchor="middle" '
        f'font-family="Consolas, monospace" font-size="13" font-weight="700" letter-spacing="2" '
        f'fill="{palette["highlight"]}">{esc}</text>'
        f'</svg>'
    )


def build_diamond_crest(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "") -> str:
    cx, cy = width * 0.5, height * 0.5
    r = min(width, height) * 0.38
    pts_outer = f"{cx:.1f},{cy - r:.1f} {cx + r:.1f},{cy:.1f} {cx:.1f},{cy + r:.1f} {cx - r:.1f},{cy:.1f}"
    r2 = r * 0.72
    pts_inner = f"{cx:.1f},{cy - r2:.1f} {cx + r2:.1f},{cy:.1f} {cx:.1f},{cy + r2:.1f} {cx - r2:.1f},{cy:.1f}"
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
        f'<defs>'
        f'<filter id="{uid}_dc_glow" x="-100%" y="-100%" width="300%" height="300%">'
        f'<feGaussianBlur stdDeviation="3.2"/></filter>'
        f'<radialGradient id="{uid}_dc_outer" cx="38%" cy="30%" r="78%">'
        f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.55"/>'
        f'<stop offset="0.46" stop-color="{palette["primary"]}" stop-opacity="0.38"/>'
        f'<stop offset="1" stop-color="{palette["accent"]}" stop-opacity="0.5"/></radialGradient>'
        f'<radialGradient id="{uid}_dc_inner" cx="38%" cy="30%" r="78%">'
        f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.65"/>'
        f'<stop offset="0.50" stop-color="{palette["highlight"]}" stop-opacity="0.40"/>'
        f'<stop offset="1" stop-color="{palette["secondary"]}" stop-opacity="0.5"/></radialGradient>'
        f'<radialGradient id="{uid}_dc_star" cx="38%" cy="32%" r="76%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.46" stop-color="{palette["highlight"]}"/>'
        f'<stop offset="1" stop-color="{palette["accent"]}"/></radialGradient>'
        f'<radialGradient id="{uid}_dc_pearl" cx="34%" cy="28%" r="78%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.42" stop-color="{palette["highlight"]}"/>'
        f'<stop offset="0.80" stop-color="{palette["secondary"]}"/><stop offset="1" stop-color="{palette["primary"]}"/>'
        f'</radialGradient></defs>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.96:.1f}" fill="none" stroke="{palette["line"]}" stroke-width="1.5" stroke-dasharray="4 5" opacity="0.7"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.62:.1f}" fill="{palette["primary"]}" opacity="0.38" '
        f'filter="url(#{uid}_dc_glow)"/>'
        f'<polygon points="{pts_outer}" fill="url(#{uid}_dc_outer)" '
        f'stroke="{_darken_same_hue(palette["primary"], 0.22)}" stroke-width="0.8" stroke-opacity="0.45" data-deco="diamond"/>'
        f'<polygon points="{pts_inner}" fill="url(#{uid}_dc_inner)" '
        f'stroke="{_darken_same_hue(palette["secondary"], 0.22)}" stroke-width="0.75" stroke-opacity="0.45" data-deco="diamond"/>'
        f'<path d="{_star4(cx, cy, r * 0.42)}" fill="url(#{uid}_dc_star)" '
        f'stroke="{_darken_same_hue(palette["accent"], 0.22)}" stroke-width="0.7" stroke-opacity="0.45" data-deco="star"/>'
        f'<circle cx="{cx - r * 0.10:.1f}" cy="{cy - r * 0.12:.1f}" r="{max(2.0, r * 0.055):.1f}" '
        f'fill="#FFFFFF" data-crystal="true"/>'
        f'<circle cx="{cx + r * 0.50:.1f}" cy="{cy - r * 0.42:.1f}" r="7" fill="{palette["accent"]}" '
        f'opacity="0.4" filter="url(#{uid}_dc_glow)"/>'
        f'<circle cx="{cx + r * 0.50:.1f}" cy="{cy - r * 0.42:.1f}" r="4.5" fill="url(#{uid}_dc_pearl)" '
        f'stroke="{_darken_same_hue(palette["primary"], 0.22)}" stroke-width="0.65" stroke-opacity="0.45" data-deco="pearl"/>'
        f'<circle cx="{cx + r * 0.50 - 1.2:.1f}" cy="{cy - r * 0.42 - 1.4:.1f}" r="1.5" fill="#FFFFFF" data-crystal="true"/>'
        f'</svg>'
    )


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


def _darken_same_hue(c: str, amount: float = 0.22) -> str:
    """V6 small-deco stroke law: same-hue RGB darken only (never cross-hue frames)."""
    k = max(0.0, 1.0 - float(amount))
    r, g, b = _hex_rgb(c)
    return "#%02X%02X%02X" % (round(r * k), round(g * k), round(b * k))


mix_mid = _mix_hex


def _ext_palette(theme: str, overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    p = dict(resolve_palette(theme, overrides))
    p.setdefault("shadow", _mix_hex(p.get("bg", "#111111"), "#000000", 0.35))
    p.setdefault("deep", p["shadow"])
    p.setdefault("ink", _mix_hex(p.get("bg", "#111111"), "#000000", 0.72))
    p.setdefault("cream", p.get("highlight", "#FFFFFF"))
    p.setdefault("leaf", p.get("secondary", "#22AA66"))
    p.setdefault("mid", p.get("primary", "#FF6B9D"))
    p.setdefault("stroke", p.get("highlight", "#FFFFFF"))
    if overrides:
        for k, v in overrides.items():
            if v:
                p[k] = v
    return p


# ---------------------------------------------------------------------------
# V7 — perfect-freehand (MIT, steveruizok) pressure-variable stroke, pure Python
# ---------------------------------------------------------------------------
# Pipeline: streamline raw points -> simulate/accept pressure -> start/end
# taper -> radius = size * easing(0.5 - thinning * (0.5 - pressure)) -> left /
# right offset outline with tangent-smooth normals + round caps -> smoothed
# closed SVG path (Q .. T .. Z, same construction as getSvgPathFromStroke).

def _pf_easing(t: float) -> float:
    t = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - t) ** 2.0


def _pf_resample(points: List[tuple], per_seg: int = 16) -> List[tuple]:
    if len(points) < 2:
        return list(points)
    return [(x, y) for x, y, _t in _catmull_rom(points, per_seg)]


def freehand_stroke(points, size: float = 12.0, thinning: float = 0.65,
                    smoothing: float = 0.5, streamline: float = 0.35,
                    pressures=None, taper=(0.0, 0.0),
                    simulate_pressure: bool = True) -> List[tuple]:
    """Pure-Python port of perfect-freehand's stroke outline model (MIT)."""
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) < 2:
        return []
    if streamline > 0.0:
        k = 1.0 - min(1.0, float(streamline))
        st = [pts[0]]
        for q in pts[1:]:
            prev = st[-1]
            st.append((prev[0] + (q[0] - prev[0]) * k, prev[1] + (q[1] - prev[1]) * k))
        pts = st
    dense = _pf_resample(pts, 16)
    n = len(dense)
    if n < 2:
        return []
    dist = [0.0]
    for i in range(1, n):
        dist.append(dist[-1] + math.hypot(dense[i][0] - dense[i - 1][0],
                                          dense[i][1] - dense[i - 1][1]))
    total = dist[-1] or 1.0
    us = [d / total for d in dist]
    if pressures is not None and len(pressures) >= 2:
        m = len(pressures)
        if m == n:
            prs = [max(0.0, min(1.0, float(v))) for v in pressures]
        else:
            prs = []
            for u in us:
                f = u * (m - 1)
                i0 = int(math.floor(f))
                fr = f - i0
                i1 = min(m - 1, i0 + 1)
                prs.append(max(0.0, min(1.0, float(pressures[i0]) * (1 - fr) + float(pressures[i1]) * fr)))
    elif simulate_pressure:
        prs = [0.55]
        for i in range(1, n):
            seg = math.hypot(dense[i][0] - dense[i - 1][0], dense[i][1] - dense[i - 1][1])
            vel = seg / max(size * 0.35, 1e-6)
            target = max(0.0, min(1.0, 1.0 - 0.62 * min(1.0, vel)))
            prs.append(prs[-1] + (target - prs[-1]) * 0.45)
    else:
        prs = [1.0] * n
    ts, te = float(taper[0]), float(taper[1])
    taper_f = [1.0] * n
    if ts > 0.0 or te > 0.0:
        for i, u in enumerate(us):
            f = 1.0
            if ts > 0.0 and u < ts:
                f *= _pf_easing(u / ts)
            if te > 0.0 and u > 1.0 - te:
                f *= _pf_easing((1.0 - u) / te)
            taper_f[i] = max(0.0, min(1.0, f))

    def radius(p: float) -> float:
        return 0.5 * size * _pf_easing(0.5 - thinning * (0.5 - p))

    tang = []
    for i in range(n):
        a = dense[max(0, i - 1)]
        b = dense[min(n - 1, i + 1)]
        tx, ty = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(tx, ty) or 1.0
        tang.append((tx / ln, ty / ln))
    # tangent smoothing (perfect-freehand's corner smoothing): blend neighbours
    sm = max(0.0, min(0.9, float(smoothing)))
    for _ in range(2 if sm > 0.0 else 0):
        new_t = []
        for i in range(n):
            a = tang[max(0, i - 1)]
            b = tang[min(n - 1, i + 1)]
            tx = tang[i][0] * (1.0 - 0.42 * sm) + (a[0] + b[0]) * 0.21 * sm
            ty = tang[i][1] * (1.0 - 0.42 * sm) + (a[1] + b[1]) * 0.21 * sm
            ln = math.hypot(tx, ty) or 1.0
            new_t.append((tx / ln, ty / ln))
        tang = new_t
    normals = [(-ty, tx) for tx, ty in tang]
    left, right = [], []
    for i in range(n):
        nx, ny = normals[i]
        r = radius(prs[i]) * taper_f[i]
        left.append((dense[i][0] + nx * r, dense[i][1] + ny * r))
        right.append((dense[i][0] - nx * r, dense[i][1] - ny * r))
    out = list(left)
    # end cap (left -> +tangent -> right)
    r_e = radius(prs[-1]) * taper_f[-1]
    nx, ny = normals[-1]
    tx, ty = tang[-1]
    for k in (1, 2, 3):
        a = math.pi * k / 4.0
        out.append((dense[-1][0] + r_e * (math.cos(a) * nx + math.sin(a) * tx),
                    dense[-1][1] + r_e * (math.cos(a) * ny + math.sin(a) * ty)))
    out.extend(reversed(right))
    # start cap (right -> -tangent -> left)
    r_s = radius(prs[0]) * taper_f[0]
    nx, ny = normals[0]
    tx, ty = tang[0]
    for k in (1, 2, 3):
        a = math.pi * k / 4.0
        out.append((dense[0][0] + r_s * (-math.cos(a) * nx - math.sin(a) * tx),
                    dense[0][1] + r_s * (-math.cos(a) * ny - math.sin(a) * ty)))
    return out


def outline_to_path_d(pts: List[tuple], precision: int = 2) -> str:
    """perfect-freehand getSvgPathFromStroke equivalent: Q .. T .. Z closed path."""
    pts = [(float(x), float(y)) for x, y in pts]
    n = len(pts)
    if n < 4:
        return ""

    def avg(a, b):
        return ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5)

    a, b, c = pts[0], pts[1], pts[2]
    m = avg(b, c)
    parts = [f"M{a[0]:.{precision}f},{a[1]:.{precision}f} "
             f"Q{b[0]:.{precision}f},{b[1]:.{precision}f} {m[0]:.{precision}f},{m[1]:.{precision}f} T"]
    for i in range(2, n - 1):
        mm = avg(pts[i], pts[i + 1])
        parts.append(f"{mm[0]:.{precision}f},{mm[1]:.{precision}f}")
    return " ".join(parts) + " Z"


def freehand_svg_path(points, **kwargs) -> str:
    """Stroke a polyline with pressure-variable width -> closed smoothed SVG path d."""
    outline = freehand_stroke(points, **kwargs)
    return outline_to_path_d(outline)


def _catmull_rom(pts: List[tuple], per_seg: int = 44) -> List[tuple]:
    """Returns dense samples (x, y, t) where t is normalized arc length."""
    P = [pts[0]] + list(pts) + [pts[-1]]
    n = max(len(pts) - 1, 1)
    raw = []
    for i in range(n):
        p0, p1, p2, p3 = P[i], P[i + 1], P[i + 2], P[i + 3]
        for k in range(per_seg):
            u = k / per_seg
            u2, u3 = u * u, u * u * u
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * u + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * u2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * u3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * u + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * u2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * u3)
            raw.append((x, y))
    raw.append((pts[-1][0], pts[-1][1]))
    dist = [0.0]
    for i in range(1, len(raw)):
        dist.append(dist[-1] + math.hypot(raw[i][0] - raw[i - 1][0], raw[i][1] - raw[i - 1][1]))
    total = dist[-1] or 1.0
    return [(x, y, d / total) for (x, y), d in zip(raw, dist)]


def _frenet_frames(samples: List[tuple]) -> List[Dict[str, float]]:
    """Frenet tangent+normal frames along arc-length samples."""
    n = len(samples)
    out = []
    for i in range(n):
        a = samples[max(i - 1, 0)]
        b = samples[min(i + 1, n - 1)]
        tx, ty = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(tx, ty) or 1.0
        tx, ty = tx / ln, ty / ln
        out.append({"x": samples[i][0], "y": samples[i][1], "t": samples[i][2],
                    "tx": tx, "ty": ty, "nx": -ty, "ny": tx})
    return out


def _ribbon_half_width(f_or_t, hw: float) -> float:
    """V6 satin width with per-frame 3D perspective scale + twist foreshortening.

    Frames carry `wscale` (computed by `_assign_width_profile` in
    `build_flowing_ribbon`): 0.28-0.42 at twist stations, ~1.0-1.1 mid-span,
    with a gentle perspective growth toward the closer (right) end. Ends also
    taper smoothly to 0.64 so the swallowtail fishtail reads light and airy
    while stays inside the 28-42% pinch envelope.
    """
    if isinstance(f_or_t, dict):
        t = float(f_or_t.get("t", 0.0))
        ws = float(f_or_t.get("wscale", 1.0))
    else:
        t = float(f_or_t)
        ws = 1.0
    ramp = max(0.0, min(1.0, t / 0.07, (1.0 - t) / 0.07))
    end = 0.64 + 0.36 * (ramp * ramp * (3 - 2 * ramp))
    return hw * ws * end


def _ribbon_edges(frames: List[Dict[str, float]], hw: float) -> tuple:
    left, right = [], []
    for f in frames:
        h = _ribbon_half_width(f, hw)
        left.append((f["x"] + f["nx"] * h, f["y"] + f["ny"] * h))
        right.append((f["x"] - f["nx"] * h, f["y"] - f["ny"] * h))
    return left, right


def _ribbon_band_d(frames: List[Dict[str, float]], hw: float, notch_start: bool = True,
                   notch_end: bool = True) -> str:
    left, right = _ribbon_edges(frames, hw)
    if len(left) < 2:
        return ""
    d = [f"M{left[0][0]:.2f} {left[0][1]:.2f}"]
    d += [f"L{x:.2f} {y:.2f}" for x, y in left[1:]]
    if notch_end:
        f1 = frames[-1]
        nh = _ribbon_half_width(f1["t"], hw) * 0.95
        ncx, ncy = f1["x"] - f1["tx"] * nh, f1["y"] - f1["ty"] * nh
        d.append(f"L{ncx:.2f} {ncy:.2f}")
    d += [f"L{x:.2f} {y:.2f}" for x, y in reversed(right)]
    if notch_start:
        f0 = frames[0]
        nh = _ribbon_half_width(f0["t"], hw) * 0.95
        ncx, ncy = f0["x"] + f0["tx"] * nh, f0["y"] + f0["ty"] * nh
        d.append(f"L{ncx:.2f} {ncy:.2f}")
    d.append("Z")
    return "".join(d)


def _ribbon_stripe_d(frames: List[Dict[str, float]], hw: float, offset: float, width_frac: float) -> str:
    """Longitudinal satin stripe between normal offsets [offset-width/2, offset+width/2]."""
    a_pts, b_pts = [], []
    for f in frames:
        h = _ribbon_half_width(f, hw)
        o1 = h * (offset - width_frac / 2.0)
        o2 = h * (offset + width_frac / 2.0)
        a_pts.append((f["x"] + f["nx"] * o1, f["y"] + f["ny"] * o1))
        b_pts.append((f["x"] + f["nx"] * o2, f["y"] + f["ny"] * o2))
    if len(a_pts) < 2:
        return ""
    d = [f"M{a_pts[0][0]:.2f} {a_pts[0][1]:.2f}"]
    d += [f"L{x:.2f} {y:.2f}" for x, y in a_pts[1:]]
    d += [f"L{x:.2f} {y:.2f}" for x, y in reversed(b_pts)]
    d.append("Z")
    return "".join(d)


def _ribbon_tapered_stripe_d(frames: List[Dict[str, float]], hw: float, offset: float,
                             width_frac: float) -> str:
    """Longitudinal satin stripe whose width tapers to 0px at both segment ends."""
    if len(frames) < 2:
        return ""
    a_pts, b_pts = [], []
    n = len(frames)
    for i, f in enumerate(frames):
        h = _ribbon_half_width(f, hw)
        u = i / max(n - 1, 1)
        taper = math.sin(math.pi * u) ** 0.62
        o1 = h * (offset - width_frac / 2.0 * taper)
        o2 = h * (offset + width_frac / 2.0 * taper)
        a_pts.append((f["x"] + f["nx"] * o1, f["y"] + f["ny"] * o1))
        b_pts.append((f["x"] + f["nx"] * o2, f["y"] + f["ny"] * o2))
    d = [f"M{a_pts[0][0]:.2f} {a_pts[0][1]:.2f}"]
    d += [f"L{x:.2f} {y:.2f}" for x, y in a_pts[1:]]
    d += [f"L{x:.2f} {y:.2f}" for x, y in reversed(b_pts)]
    d.append("Z")
    return "".join(d)


def _ribbon_fold_taper_d(frames: List[Dict[str, float]], hw: float, tf: float,
                         half_t: float, slant: float, width_scale: float = 1.0) -> str:
    """Closed tapered cross-band centred on a fold station (no blunt ends)."""
    left, right = [], []
    steps = 10
    for i in range(steps + 1):
        u = i / steps
        t = tf - half_t + 2.0 * half_t * u
        f = _frame_at_t(frames, max(0.0, min(1.0, t)))
        h = _ribbon_half_width(f, hw) * (math.sin(math.pi * u) ** 0.66) * width_scale
        ox = f["tx"] * slant * (u - 0.5) * 0.7
        oy = f["ty"] * slant * (u - 0.5) * 0.7
        left.append((f["x"] + ox + f["nx"] * h, f["y"] + oy + f["ny"] * h))
        right.append((f["x"] + ox - f["nx"] * h, f["y"] + oy - f["ny"] * h))
    pts = left + right[::-1]
    return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z"


def _frame_at_t(frames: List[Dict[str, float]], t: float) -> Dict[str, float]:
    if t <= frames[0]["t"]:
        return dict(frames[0])
    if t >= frames[-1]["t"]:
        return dict(frames[-1])
    lo, hi = 0, len(frames) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if frames[mid]["t"] <= t:
            lo = mid
        else:
            hi = mid
    a, b = frames[lo], frames[hi]
    u = (t - a["t"]) / max(b["t"] - a["t"], 1e-9)
    out = {}
    for k in ("x", "y", "tx", "ty"):
        out[k] = a[k] + (b[k] - a[k]) * u
    out["wscale"] = a.get("wscale", 1.0) + (b.get("wscale", 1.0) - a.get("wscale", 1.0)) * u
    ln = math.hypot(out["tx"], out["ty"]) or 1.0
    out["tx"] /= ln; out["ty"] /= ln
    out["nx"] = -out["ty"]; out["ny"] = out["tx"]
    out["t"] = t
    return out


def _ribbon_wscale_at(t: float, twists: List[float]) -> float:
    """V6 3D ribbon width factor: perspective growth * twist foreshortening.

    Between two boundaries (0 / twist stations / 1) the projected half-width
    pinches to 0.34 at twist stations (28-42% after perspective) and swells
    back to 1.0 mid-span; perspective grows 0.80 -> 1.10 toward the near end.
    """
    t = max(0.0, min(1.0, float(t)))
    persp = 0.80 + 0.30 * t
    bounds = [0.0] + [x for x in sorted(twists) if 0.04 < x < 0.96] + [1.0]
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        if a <= t <= b:
            u = (t - a) / max(b - a, 1e-9)
            wa = 0.34 if i > 0 else 0.62
            wb = 0.34 if i < len(bounds) - 2 else 0.62
            edge = wa * (1.0 - u) + wb * u
            mid = math.sin(math.pi * u) ** 0.55
            return persp * (edge + (1.0 - edge) * mid)
    return persp


def _assign_width_profile(frames: List[Dict[str, float]], twists: List[float]) -> None:
    for f in frames:
        f["wscale"] = _ribbon_wscale_at(f["t"], twists)


def _ribbon_fold_polygon(frames: List[Dict[str, float]], hw: float, t0: float, t1: float, slant: float) -> tuple:
    """Slanted fold-face quad across the ribbon: left(t0..t1) -> right(t1+slant..t0+slant)."""
    la, lb = _frame_at_t(frames, t0), _frame_at_t(frames, t1)
    ra, rb = _frame_at_t(frames, t0 + slant), _frame_at_t(frames, t1 + slant)

    def pt(f, sign):
        h = _ribbon_half_width(f, hw)
        return (f["x"] + sign * f["nx"] * h, f["y"] + sign * f["ny"] * h)

    pts = [pt(la, 1), pt(lb, 1), pt(rb, -1), pt(ra, -1)]
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in pts), pt(la, 1), pt(ra, -1)


def _bow_svg(cx: float, cy: float, size: float, angle: float, p: Dict[str, str], uid: str = "bow") -> str:
    """V5 cinematic pleated satin bow (SVG four iron laws).

    Z-order: ambient shadow -> forked tails (clip-bounded airbrush volume) ->
    back inner loops -> front loops (clip-bounded soft folds + one crisp silk
    ridge) -> knot contact shadow -> plump moulded knot covering every root ->
    gradient pearl/star brooch. Zero exposed open strokes, zero floating corner
    triangles; every highlight/shade sits inside its own <clipPath>.
    """
    p = _ext_palette("cherry_tea", p)
    s = size / 180.0
    hi = p.get("highlight", "#FFFFFF")
    out = p.get("outline", p.get("deep", "#9E2452"))
    pr, acc = p["primary"], p["accent"]
    mid = p.get("mid", mix_mid(pr, hi, 0.35))
    sec = p.get("secondary", mix_mid(pr, hi, 0.72))
    deep = p.get("deep", out)
    shadow = p.get("shadow", deep)
    glow = p.get("glow", hi)

    tail_l = ("M104,96 C88,118 68,140 44,162 L72,158 L84,174 "
              "C98,146 112,120 124,102 Z")
    tail_r = ("M136,96 C152,118 172,140 196,162 L168,158 L156,174 "
              "C142,146 128,120 116,102 Z")
    inner_l = "M112,86 C94,54 56,36 32,50 C48,60 74,72 102,94 Z"
    inner_r = "M128,86 C146,54 184,36 208,50 C192,60 166,72 138,94 Z"
    loop_l = ("M112,88 C92,58 60,24 32,32 C4,40 0,78 26,98 "
              "C50,116 86,106 116,98 Z")
    loop_r = ("M128,88 C148,58 180,24 208,32 C236,40 240,78 214,98 "
              "C190,116 154,106 124,98 Z")

    def mk_blur(fid, std, x="-40%", y="-60%", w="180%", h="220%"):
        return (f'<filter id="{uid}_{fid}" x="{x}" y="{y}" width="{w}" height="{h}">'
                f'<feGaussianBlur stdDeviation="{std:.1f}"/></filter>')

    defs = (
        '<defs>'
        f'<linearGradient id="{uid}_lg" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="{mix_mid(pr, hi, 0.48)}"/><stop offset="0.45" stop-color="{pr}"/>'
        f'<stop offset="1" stop-color="{mix_mid(acc, deep, 0.35)}"/></linearGradient>'
        f'<linearGradient id="{uid}_loop" x1="0%" y1="0%" x2="62%" y2="100%">'
        f'<stop offset="0" stop-color="{mix_mid(pr, hi, 0.68)}"/><stop offset="0.34" stop-color="{pr}"/>'
        f'<stop offset="0.72" stop-color="{mix_mid(pr, acc, 0.45)}"/>'
        f'<stop offset="1" stop-color="{mix_mid(acc, deep, 0.30)}"/></linearGradient>'
        f'<linearGradient id="{uid}_inner" x1="0%" y1="100%" x2="100%" y2="0%">'
        f'<stop offset="0" stop-color="{deep}"/><stop offset="0.48" stop-color="{mix_mid(acc, deep, 0.30)}"/>'
        f'<stop offset="1" stop-color="{mix_mid(pr, acc, 0.38)}"/></linearGradient>'
        f'<linearGradient id="{uid}_knot" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="{hi}"/><stop offset="0.22" stop-color="{mix_mid(pr, hi, 0.42)}"/>'
        f'<stop offset="0.58" stop-color="{pr}"/><stop offset="0.84" stop-color="{acc}"/>'
        f'<stop offset="1" stop-color="{deep}"/></linearGradient>'
        f'<linearGradient id="{uid}_sheen" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.95"/>'
        f'<stop offset="0.45" stop-color="{mix_mid(hi, pr, 0.30)}" stop-opacity="0.55"/>'
        f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0.06"/></linearGradient>'
        f'<linearGradient id="{uid}_fold" x1="0%" y1="0%" x2="0%" y2="100%">'
        f'<stop offset="0" stop-color="{mix_mid(acc, deep, 0.35)}" stop-opacity="0"/>'
        f'<stop offset="0.5" stop-color="{deep}" stop-opacity="0.85"/>'
        f'<stop offset="1" stop-color="{mix_mid(deep, shadow, 0.4)}" stop-opacity="0.55"/></linearGradient>'
        f'<radialGradient id="{uid}_pearl" cx="34%" cy="28%" r="78%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.42" stop-color="{hi}"/>'
        f'<stop offset="0.80" stop-color="{sec}"/><stop offset="1" stop-color="{acc}"/></radialGradient>'
        f'<radialGradient id="{uid}_star" cx="38%" cy="32%" r="76%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.44" stop-color="{mix_mid(hi, sec, 0.45)}"/>'
        f'<stop offset="1" stop-color="{acc}"/></radialGradient>'
        f'<linearGradient id="{uid}_backface" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="{mix_mid(acc, deep, 0.30)}"/><stop offset="0.55" stop-color="{deep}"/>'
        f'<stop offset="1" stop-color="{mix_mid(shadow, deep, 0.45)}"/></linearGradient>'
        f'<linearGradient id="{uid}_rimlight" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.92"/>'
        f'<stop offset="0.5" stop-color="{mix_mid(hi, sec, 0.4)}" stop-opacity="0.42"/>'
        f'<stop offset="1" stop-color="{hi}" stop-opacity="0.0"/></linearGradient>'
        + mk_blur("b_blur3", 3.2)
        + mk_blur("b_blur4", 4.2)
        + mk_blur("b_blur5", 5.2)
        + mk_blur("b_blur8", 7.8)
        + mk_blur("b_env", 6.8, "-30%", "-50%", "160%", "200%")
        + mk_blur("b_glow", 3.6, "-120%", "-120%", "340%", "340%")
        + f'<clipPath id="{uid}_tail_l_clip"><path d="{tail_l}"/></clipPath>'
        + f'<clipPath id="{uid}_tail_r_clip"><path d="{tail_r}"/></clipPath>'
        + f'<clipPath id="{uid}_inner_l_clip"><path d="{inner_l}"/></clipPath>'
        + f'<clipPath id="{uid}_inner_r_clip"><path d="{inner_r}"/></clipPath>'
        + f'<clipPath id="{uid}_loop_l_clip"><path d="{loop_l}"/></clipPath>'
        + f'<clipPath id="{uid}_loop_r_clip"><path d="{loop_r}"/></clipPath>'
        + f'<clipPath id="{uid}_knot_clip"><rect x="99" y="63" width="42" height="50" rx="17"/></clipPath>'
        + '</defs>'
    )

    # ---- left-side raw interiors (right side reuses via mirror + right clipPath) ----
    tail_raw = (
        f'<path d="{tail_l}" fill="url(#{uid}_lg)"/>'
        f'<ellipse cx="84" cy="140" rx="22" ry="34" transform="rotate(34 84 140)" '
        f'fill="{deep}" opacity="0.42" filter="url(#{uid}_b_blur5)"/>'
        f'<ellipse cx="62" cy="132" rx="11" ry="27" transform="rotate(40 62 132)" '
        f'fill="#FFFFFF" opacity="0.32" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((112,102),(96,122),(74,142),(54,158), 8.5, 20)}" '
        f'fill="url(#{uid}_sheen)" opacity="0.40" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((106,98),(90,118),(68,140),(48,158), 2.4, 24)}" '
        f'fill="url(#{uid}_sheen)" opacity="0.95"/>'
        f'<path d="M50,160 L72,158 L84,174 C77,165 67,158 58,155 Z" '
        f'fill="{mix_mid(deep, acc, 0.35)}" opacity="0.62" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((116,102),(104,120),(92,140),(84,160), 3.4, 18)}" '
        f'fill="{deep}" opacity="0.42" filter="url(#{uid}_b_blur3)"/>'
        f'<ellipse cx="74" cy="112" rx="14" ry="10" fill="{deep}" opacity="0.36" '
        f'filter="url(#{uid}_b_blur3)"/>'
        # V7 3D tail turn-over: the tail tip curls over and exposes the deep back face
        f'<path d="M47,160 C60,146 78,143 93,151 C83,157 74,162 84,174 C71,171 57,167 47,160 Z" '
        f'fill="url(#{uid}_backface)" opacity="0.92" data-part-inner="tail-flip"/>'
        f'<ellipse cx="70" cy="160" rx="17" ry="6" transform="rotate(24 70 160)" '
        f'fill="{shadow}" opacity="0.45" filter="url(#{uid}_b_blur4)"/>'
        f'<path d="{_tapered_band_d((50,158),(63,148),(78,146),(91,151), 2.3, 16)}" '
        f'fill="url(#{uid}_sheen)" opacity="0.78"/>'
        f'<path d="{_tapered_band_d((58,168),(66,161),(74,158),(82,160), 1.4, 14)}" '
        f'fill="{hi}" opacity="0.55"/>'
    )
    inner_raw = (
        f'<path d="{inner_l}" fill="url(#{uid}_inner)"/>'
        f'<ellipse cx="64" cy="66" rx="30" ry="15" transform="rotate(-26 64 66)" '
        f'fill="{deep}" opacity="0.55" filter="url(#{uid}_b_blur5)"/>'
        f'<path d="{_tapered_band_d((110,88),(86,58),(58,42),(36,50), 6.0, 18)}" '
        f'fill="{deep}" opacity="0.42" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((106,84),(84,58),(60,44),(40,48), 2.0, 18)}" '
        f'fill="url(#{uid}_sheen)" opacity="0.52"/>'
        f'<ellipse cx="96" cy="86" rx="14" ry="8" fill="{deep}" opacity="0.50" '
        f'filter="url(#{uid}_b_blur3)"/>'
        f'<ellipse cx="44" cy="50" rx="18" ry="9" transform="rotate(-24 44 50)" '
        f'fill="{hi}" opacity="0.34" filter="url(#{uid}_b_blur4)"/>'
    )
    loop_raw = (
        f'<path d="{loop_l}" fill="url(#{uid}_loop)"/>'
        f'<ellipse cx="60" cy="88" rx="44" ry="24" transform="rotate(-18 60 88)" '
        f'fill="{deep}" opacity="0.38" filter="url(#{uid}_b_blur8)"/>'
        f'<path d="M116,98 C88,112 46,108 22,90 C40,114 86,120 116,100 Z" '
        f'fill="{deep}" opacity="0.50" filter="url(#{uid}_b_blur5)"/>'
        # V7 translucent outer-edge backlight: light bleeds through the thin silk rim
        f'<ellipse cx="30" cy="44" rx="17" ry="27" transform="rotate(-22 30 44)" '
        f'fill="{hi}" opacity="0.42" filter="url(#{uid}_b_blur5)"/>'
        f'<path d="{_tapered_band_d((34,34),(19,54),(21,82),(42,96), 5.0, 22)}" '
        f'fill="url(#{uid}_rimlight)" opacity="0.62" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((36,32),(22,48),(20,70),(32,88), 1.7, 22)}" '
        f'fill="url(#{uid}_rimlight)" opacity="0.82"/>'
        f'<path d="{_tapered_band_d((110,78),(92,52),(64,32),(38,32), 11.0, 22)}" '
        f'fill="url(#{uid}_sheen)" opacity="0.55" filter="url(#{uid}_b_blur5)"/>'
        f'<path d="{_tapered_band_d((110,78),(92,52),(64,32),(38,32), 5.0, 22)}" '
        f'fill="url(#{uid}_sheen)" opacity="0.50" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((108,76),(90,50),(63,30),(38,32), 2.1, 24)}" '
        f'fill="url(#{uid}_sheen)" opacity="0.92"/>'
        f'<path d="{_tapered_band_d((112,88),(86,72),(62,60),(38,64), 4.6, 20)}" '
        f'fill="{deep}" opacity="0.36" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((112,92),(88,88),(66,86),(48,92), 4.2, 20)}" '
        f'fill="{deep}" opacity="0.32" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((112,95),(92,100),(74,104),(56,108), 4.0, 18)}" '
        f'fill="{deep}" opacity="0.30" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((104,82),(84,62),(64,48),(46,46), 2.6, 20)}" '
        f'fill="{mix_mid(pr, acc, 0.55)}" opacity="0.30" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((106,94),(88,96),(70,98),(54,102), 2.4, 18)}" '
        f'fill="{mix_mid(deep, shadow, 0.4)}" opacity="0.34" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((108,84),(86,78),(64,74),(44,78), 1.3, 20)}" '
        f'fill="#FFFFFF" opacity="0.42"/>'
        f'<ellipse cx="102" cy="92" rx="18" ry="10" fill="{deep}" opacity="0.45" '
        f'filter="url(#{uid}_b_blur3)"/>'
    )

    def _pair(part, raw, clip_l, clip_r, d_l, d_r, ow=2.4, op=0.9):
        left = (f'<g data-part="{part}" data-side="l">'
                f'<g clip-path="url(#{uid}_{clip_l})">{raw}</g>'
                f'<path d="{d_l}" fill="none" stroke="{out}" stroke-width="{ow}" '
                f'stroke-linejoin="round" opacity="{op}"/></g>')
        right = (f'<g data-part="{part}" data-side="r">'
                 f'<g clip-path="url(#{uid}_{clip_r})">'
                 f'<g transform="translate(240,0) scale(-1,1)">{raw}</g></g>'
                 f'<path d="{d_r}" fill="none" stroke="{out}" stroke-width="{ow}" '
                 f'stroke-linejoin="round" opacity="{op}"/></g>')
        return left + right

    ambient = (
        f'<g data-part="bow_shadow">'
        f'<ellipse cx="120" cy="142" rx="98" ry="18" fill="{shadow}" opacity="0.30" '
        f'filter="url(#{uid}_b_blur8)"/>'
        f'<ellipse cx="120" cy="124" rx="70" ry="26" fill="{glow}" opacity="0.22" '
        f'filter="url(#{uid}_b_env)"/></g>'
    )
    contact = (
        f'<g data-part="bow_contact_shadow">'
        f'<ellipse cx="120" cy="97" rx="42" ry="22" fill="{deep}" opacity="0.42" '
        f'filter="url(#{uid}_b_blur5)"/>'
        f'<ellipse cx="99" cy="92" rx="15" ry="19" fill="{shadow}" opacity="0.36" '
        f'filter="url(#{uid}_b_blur3)"/>'
        f'<ellipse cx="141" cy="92" rx="15" ry="19" fill="{shadow}" opacity="0.36" '
        f'filter="url(#{uid}_b_blur3)"/></g>'
    )
    knot_raw = (
        f'<rect x="99" y="63" width="42" height="50" rx="17" fill="url(#{uid}_knot)"/>'
        f'<ellipse cx="120" cy="111" rx="22" ry="10" fill="{deep}" opacity="0.42" '
        f'filter="url(#{uid}_b_blur5)"/>'
        f'<path d="{_tapered_band_d((112,65),(104,78),(106,98),(114,112), 3.4, 16)}" '
        f'fill="{deep}" opacity="0.42" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((128,65),(136,78),(134,98),(126,112), 3.4, 16)}" '
        f'fill="{deep}" opacity="0.40" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((101,88),(112,80),(128,80),(139,88), 4.0, 18)}" '
        f'fill="url(#{uid}_sheen)" opacity="0.55" filter="url(#{uid}_b_blur3)"/>'
        f'<path d="{_tapered_band_d((102,86),(113,79),(127,79),(138,86), 1.4, 18)}" '
        f'fill="#FFFFFF" opacity="0.78"/>'
        f'<ellipse cx="113" cy="72" rx="11" ry="5" transform="rotate(-24 113 72)" '
        f'fill="#FFFFFF" opacity="0.62" filter="url(#{uid}_b_blur3)"/>'
        # V7 moulded-knot 3D bottom bounce light (coloured, never grey)
        f'<path d="{_tapered_band_d((104,108),(113,113),(127,113),(136,108), 2.6, 16)}" '
        f'fill="{glow}" opacity="0.42" filter="url(#{uid}_b_blur3)"/>'
        f'<ellipse cx="130" cy="92" rx="5" ry="13" transform="rotate(14 130 92)" '
        f'fill="{hi}" opacity="0.34" filter="url(#{uid}_b_blur4)"/>'
    )
    knot = (
        f'<g data-part="bow_knot">'
        f'<g clip-path="url(#{uid}_knot_clip)">{knot_raw}</g>'
        f'<rect x="99" y="63" width="42" height="50" rx="17" fill="none" stroke="{out}" '
        f'stroke-width="2.6" stroke-linejoin="round" opacity="0.92"/></g>'
    )
    pearls = "".join(
        f'<circle cx="{px}" cy="{py}" r="{r + 0.5}" fill="{deep}" opacity="0.28" '
        f'filter="url(#{uid}_b_glow)"/>'
        f'<circle cx="{px}" cy="{py}" r="{r}" fill="url(#{uid}_pearl)" '
        f'stroke="{_darken_same_hue(acc, 0.22)}" stroke-width="0.6" stroke-opacity="0.45" data-deco="pearl"/>'
        f'<circle cx="{px - r * 0.32:.1f}" cy="{py - r * 0.34:.1f}" r="{r * 0.36:.1f}" '
        f'fill="#FFFFFF" data-crystal="true"/>'
        for px, py, r in ((108, 104, 3.6), (120, 107, 4.0), (132, 104, 3.4))
    )
    brooch = (
        f'<g data-part="bow_brooch">'
        f'<circle cx="120" cy="86" r="15" fill="{glow}" opacity="0.55" filter="url(#{uid}_b_glow)"/>'
        f'<path d="{_star4(120, 86, 10.5)}" fill="url(#{uid}_star)" '
        f'stroke="{_darken_same_hue(acc, 0.22)}" stroke-width="0.8" stroke-opacity="0.45" data-deco="star"/>'
        f'<path d="{_star4(120, 86, 4.4)}" fill="{hi}" opacity="0.8"/>'
        f'<circle cx="116.5" cy="82.5" r="1.7" fill="#FFFFFF" data-crystal="true"/>'
        f'<path d="{_tapered_band_d((104,102),(113,107),(127,107),(136,102), 1.6, 14)}" '
        f'fill="url(#{uid}_sheen)" opacity="0.8"/>'
        + pearls + '</g>'
    )
    sparkles = (
        f'<g data-part="bow_sparkles">'
        f'<circle cx="213" cy="28" r="13" fill="{glow}" opacity="0.45" filter="url(#{uid}_b_glow)"/>'
        f'<path d="{_star4(213, 28, 9.5)}" fill="url(#{uid}_star)" '
        f'stroke="{_darken_same_hue(acc, 0.22)}" stroke-width="0.8" stroke-opacity="0.45" data-deco="star"/>'
        f'<circle cx="210" cy="25" r="1.6" fill="#FFFFFF" data-crystal="true"/>'
        f'<circle cx="28" cy="30" r="11" fill="{glow}" opacity="0.40" filter="url(#{uid}_b_glow)"/>'
        f'<path d="{_star4(28, 30, 7)}" fill="url(#{uid}_star)" '
        f'stroke="{_darken_same_hue(acc, 0.22)}" stroke-width="0.75" stroke-opacity="0.45" data-deco="star"/>'
        f'<circle cx="26" cy="28" r="1.3" fill="#FFFFFF" data-crystal="true"/></g>'
    )
    inner = (
        ambient
        + _pair("bow_tail", tail_raw, "tail_l_clip", "tail_r_clip", tail_l, tail_r, 2.4, 0.9)
        + _pair("bow_inner_loop", inner_raw, "inner_l_clip", "inner_r_clip", inner_l, inner_r, 1.8, 0.8)
        + _pair("bow_loop", loop_raw, "loop_l_clip", "loop_r_clip", loop_l, loop_r, 2.6, 0.92)
        + contact + knot + brooch + sparkles
    )
    return (f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({angle:.1f}) scale({s:.4f}) '
            f'translate(-120,-90)" data-part="bow" data-bow-style="pleated-double-loop-satin" '
            f'data-bow-craft="v5-iron-laws" data-bow-engine="v7-3d-perspective-pleats">'
            f'{defs}{inner}</g>')

FOLD_STATIONS = (0.24, 0.58, 0.82)


def _ribbon_defs(p: Dict[str, str], w: int, h: int, uid: str, hw: float, segments: list) -> str:
    m = min(w, h)
    defs = [
        f'<filter id="{uid}_rs_shadow" x="-14%" y="-40%" width="128%" height="180%">'
        f'<feGaussianBlur stdDeviation="{max(3.0, m * 0.020):.2f}"/></filter>',
        f'<filter id="{uid}_rs_soft" x="-8%" y="-24%" width="116%" height="148%">'
        f'<feGaussianBlur stdDeviation="{max(3.2, hw * 0.18):.2f}"/></filter>',
        f'<filter id="{uid}_rs_blur3" x="-12%" y="-30%" width="124%" height="160%">'
        f'<feGaussianBlur stdDeviation="3.2"/></filter>',
        f'<filter id="{uid}_rs_blur5" x="-14%" y="-34%" width="128%" height="168%">'
        f'<feGaussianBlur stdDeviation="5.4"/></filter>',
        f'<filter id="{uid}_rs_blur8" x="-16%" y="-40%" width="132%" height="180%">'
        f'<feGaussianBlur stdDeviation="7.6"/></filter>',
    ]
    for seg in segments:
        key = seg["key"]
        face = seg["face"]
        frames = seg["frames"]
        if not frames:
            continue
        band = _ribbon_band_d(frames, hw, notch_start=seg.get("notch_start", False),
                              notch_end=seg.get("notch_end", False))
        defs.append(f'<clipPath id="{uid}_{key}_clip"><path d="{band}"/></clipPath>')
        if face == "back":
            # V6 saturated silk reverse face: deeper & richer than front, never muddy
            stops = [
                (0, _mix_hex(p["primary"], p["highlight"], 0.20)),
                (0.26, _mix_hex(p["primary"], p["accent"], 0.42)),
                (0.52, _mix_hex(p["accent"], p["primary"], 0.24)),
                (0.78, _mix_hex(p["accent"], p["shadow"], 0.26)),
                (1, _mix_hex(p["accent"], p["deep"], 0.34)),
            ]
        else:
            stops = [
                (0, _mix_hex(p["primary"], p["highlight"], 0.70)),
                (0.18, p["highlight"]),
                (0.40, _mix_hex(p["primary"], p["highlight"], 0.30)),
                (0.62, p["primary"]),
                (0.82, _mix_hex(p["accent"], p["highlight"], 0.34)),
                (1, _mix_hex(p["accent"], p["primary"], 0.40)),
            ]
        f0, f1 = frames[0], frames[-1]
        defs.append(
            f'<linearGradient id="{uid}_{key}_fill" gradientUnits="userSpaceOnUse" '
            f'x1="{f0["x"]:.2f}" y1="{f0["y"]:.2f}" x2="{f1["x"]:.2f}" y2="{f1["y"]:.2f}">'
            + "".join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in stops)
            + '</linearGradient>')
        defs.append(
            f'<linearGradient id="{uid}_{key}_sheen" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.94"/>'
            f'<stop offset="0.44" stop-color="{p["highlight"]}" stop-opacity="0.42"/>'
            f'<stop offset="1" stop-color="{p.get("glow", p.get("highlight", "#FFFFFF"))}" '
            f'stop-opacity="0.06"/></linearGradient>')
        defs.append(
            f'<linearGradient id="{uid}_{key}_twist" x1="0%" y1="0%" x2="100%" y2="0%">'
            f'<stop offset="0" stop-color="{p["deep"]}" stop-opacity="0.78"/>'
            f'<stop offset="0.48" stop-color="{p["shadow"]}" stop-opacity="0.36"/>'
            f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0.44"/></linearGradient>')
    return "".join(defs)


def _ribbon_segment_svg(p: Dict[str, str], w: int, h: int, uid: str, seg: dict,
                        hw: float) -> str:
    """V6 3D silk segment: perspective width, twist pinch shading, clip-bounded sheen."""
    frames = seg["frames"]
    if len(frames) < 2:
        return ""
    key = seg["key"]
    face = seg["face"]
    back = face == "back"
    band = _ribbon_band_d(frames, hw, notch_start=seg.get("notch_start", False),
                          notch_end=seg.get("notch_end", False))
    t0, t1 = frames[0]["t"], frames[-1]["t"]
    inner = [f'<path d="{band}" fill="url(#{uid}_{key}_fill)"/>']
    # 1) broad coloured volume shade along the underside (airbrushed, never gray)
    shade_d = _ribbon_stripe_d(frames, hw, -0.66, 0.40)
    inner.append(f'<g filter="url(#{uid}_rs_blur5)" opacity="{0.46 if back else 0.30:.2f}">'
                 f'<path d="{shade_d}" fill="{p["deep"]}"/></g>')
    shade2 = _ribbon_stripe_d(frames, hw, 0.70, 0.34)
    inner.append(f'<g filter="url(#{uid}_rs_blur3)" opacity="{0.26 if back else 0.18:.2f}">'
                 f'<path d="{shade2}" fill="{p["shadow"]}"/></g>')
    # 2) soft liquid sheen plane + crisp tapered silk ridge (clip-bounded)
    silk_d = _ribbon_tapered_stripe_d(frames, hw, 0.06, 0.58)
    hi_d = _ribbon_tapered_stripe_d(frames, hw, 0.36, 0.20)
    hi2_d = _ribbon_tapered_stripe_d(frames, hw, 0.42, 0.085)
    glow_d = _ribbon_tapered_stripe_d(frames, hw, -0.28, 0.10)
    inner.append(f'<g filter="url(#{uid}_rs_soft)" opacity="{0.28 if back else 0.54:.2f}">'
                 f'<path d="{silk_d}" fill="url(#{uid}_{key}_sheen)"/></g>')
    inner.append(f'<path d="{hi_d}" fill="url(#{uid}_{key}_sheen)" '
                 f'opacity="{0.26 if back else 0.78:.2f}"/>')
    inner.append(f'<path d="{hi2_d}" fill="#FFFFFF" opacity="{0.24 if back else 0.94:.2f}"/>')
    inner.append(f'<path d="{glow_d}" fill="{p.get("glow", p["highlight"])}" '
                 f'opacity="{0.18 if back else 0.42:.2f}"/>')
    # 3) V6 twist volume is carried by silhouette foreshortening + face flip
    #    (no oval fold blobs / no white slash bars inside the silk field)
    # 4) coloured contact shadow + soft aura (never gray); closed band shapes only
    shadow = (f'<g filter="url(#{uid}_rs_shadow)">'
              f'<path d="{band}" transform="translate({min(w, h) * 0.022:.2f},{min(w, h) * 0.050:.2f})" '
              f'fill="{p["shadow"]}" opacity="{0.26 if back else 0.30:.2f}"/>'
              f'<path d="{band}" transform="translate({-min(w, h) * 0.010:.2f},{min(w, h) * 0.014:.2f})" '
              f'fill="{p.get("glow", p["highlight"])}" opacity="0.22"/></g>')
    edge = p.get("outline", p["deep"])
    body = (f'<g clip-path="url(#{uid}_{key}_clip)" data-ribbon-face="{face}" '
            f'data-ribbon-span="{key}" data-ribbon-3d="true">' + "".join(inner) + '</g>'
            f'<path d="{band}" fill="none" stroke="{edge}" stroke-width="{max(1.4, hw * 0.075):.2f}" '
            f'opacity="{0.48 if back else 0.62:.2f}" stroke-linejoin="round"/>'
            f'<path d="{band}" fill="none" stroke="#FFFFFF" stroke-width="{max(0.9, hw * 0.030):.2f}" '
            f'opacity="{0.14 if back else 0.40:.2f}" stroke-linejoin="round"/>')
    return shadow + body


def _build_flowing_ribbon_v6_legacy(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "",
                                    controls: Optional[List[tuple]] = None, layer: str = "both",
                                    split_t: float = 0.42, bow_t: float = 0.16, seed: int = 7) -> str:
    """V6 3D silk ribbon: asymmetric S curve, perspective width, two twist flips.

    Face spans: back0 [0..split_t] -> front1 [split_t..t2] -> back2 [t2..1].
    Each twist station pinches projected width to ~0.28-0.42 with a deep
    saturated reverse-face flip, then the silk widens back to ~1.0-1.1 with
    perspective growth toward the near end. No white slash fake folds.
    """
    p = dict(palette)
    p.setdefault("highlight", p.get("cream", "#FFFFFF"))
    p.setdefault("deep", p.get("shadow", p.get("ink", _mix_hex(p.get("primary", "#FF5C86"), "#000000", 0.5))))
    p.setdefault("shadow", p.get("ink", _mix_hex(p.get("primary", "#FF5C86"), "#000000", 0.6)))
    p.setdefault("cream", p.get("highlight", "#FFFFFF"))
    p.setdefault("ink", p.get("bg", "#331122"))
    p.setdefault("leaf", p.get("secondary", "#4E9F5B"))
    p.setdefault("secondary", p.get("primary", "#FF8FA8"))
    pts = controls
    if not pts or len(pts) < 2:
        # V6 asymmetric large-S flow: dense left crest, long airy right sweep
        norm = [(0.030, 0.760), (0.200, 0.470), (0.360, 0.290), (0.520, 0.420),
                (0.680, 0.650), (0.840, 0.600), (0.975, 0.300)]
        pts = [(x * width, y * height) for x, y in norm]
    else:
        pts = [(float(x), float(y)) for x, y in pts]
        if all(0.0 <= x <= 1.5 and 0.0 <= y <= 1.5 for x, y in pts) and \
                max(max(x for x, _ in pts), max(y for _, y in pts)) <= 1.0:
            pts = [(x * width, y * height) for x, y in pts]
    split_t = min(max(float(split_t), 0.08), 0.92)
    t2 = split_t + 0.30
    if t2 > 0.94:
        t2 = min(0.96, split_t + 0.08)
    twists = [round(split_t, 4), round(t2, 4)]
    samples = _catmull_rom(pts, 44)
    frames = _frenet_frames(samples)
    _assign_width_profile(frames, twists)
    hw = min(width, height) * 0.066
    i1 = next((i for i, f in enumerate(frames) if f["t"] >= split_t), len(frames) // 2)
    i1 = max(2, min(len(frames) - 4, i1))
    i2 = next((i for i, f in enumerate(frames) if f["t"] >= t2), len(frames) - 2)
    i2 = max(i1 + 2, min(len(frames) - 2, i2))
    span_back0 = frames[:i1 + 1]
    span_front1 = frames[i1:i2 + 1]
    span_back2 = frames[i2:]
    bow_frame = _frame_at_t(frames, min(max(float(bow_t), 0.02), 0.98))
    bow_angle = math.degrees(math.atan2(bow_frame["ty"], bow_frame["tx"]))
    bow_size = min(width, height) * 0.25
    bow = _bow_svg(bow_frame["x"], bow_frame["y"], bow_size, bow_angle, p, uid=f"{uid}_bow")
    back_bow = bow if bow_t <= split_t else ""
    front_bow = bow if split_t < bow_t <= t2 else ""
    end_bow = bow if bow_t > t2 else ""
    lay = str(layer).lower()
    # Visual side sequence is bright front -> deep back (twist) -> bright front,
    # while Z-layer membership (`layer`: back/front) stays tied to the character
    # occlusion order (back_layer behind subject, front_layer in front).
    all_segments = [
        {"key": "front0", "face": "front", "layer": "back", "frames": span_back0,
         "notch_start": True, "notch_end": False, "twist_start": False, "twist_end": True,
         "bow": back_bow},
        {"key": "back1", "face": "back", "layer": "front", "frames": span_front1,
         "notch_start": False, "notch_end": False, "twist_start": True, "twist_end": True,
         "bow": front_bow},
        {"key": "front2", "face": "front", "layer": "back", "frames": span_back2,
         "notch_start": False, "notch_end": True, "twist_start": True, "twist_end": False,
         "bow": end_bow},
    ]
    segments = [s for s in all_segments if lay in ("both", s["layer"])]

    def _seg_html(seg: dict) -> str:
        return _ribbon_segment_svg(p, width, height, uid, seg, hw) + seg.get("bow", "")

    defs_svg = _ribbon_defs(p, width, height, uid, hw, segments)
    back_children = "".join(_seg_html(s) for s in segments if s["layer"] == "back")
    front_children = "".join(_seg_html(s) for s in segments if s["layer"] == "front")
    if lay == "back":
        body = f'<g id="{uid}_back_layer" data-layer="back_layer">{back_children}</g>'
    elif lay == "front":
        body = (f'<g id="{uid}_front_layer" data-layer="front_layer" data-occlusion="front">'
                f'{front_children}</g>')
    else:
        body = (f'<g id="{uid}_back_layer" data-layer="back_layer">{back_children}</g>'
                f'<!-- character/subject group can be inserted between back_layer and front_layer -->'
                f'<g id="{uid}_front_layer" data-layer="front_layer" data-occlusion="front">'
                f'{front_children}</g>')
    ctrl_attr = ";".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'data-kind="ornament" data-ornament="flowing_ribbon" data-layer="{html.escape(lay, quote=True)}" '
        f'data-ribbon-style="frenet-normal-offset" data-ribbon-craft="v6-3d-twist-perspective" '
        f'data-twist-stations="{twists[0]:.3f};{twists[1]:.3f}" '
        f'data-width-profile="perspective-0.80-1.10_twist-pinch-0.34" data-face-flips="2" '
        f'data-fold-stations="{";".join(f"{t:.2f}" for t in FOLD_STATIONS)}" '
        f'data-split-t="{split_t:.3f}" data-bow-t="{bow_t:.3f}" '
        f'data-controls="{html.escape(ctrl_attr, quote=True)}" data-seed="{seed}" '
        f'data-label="{html.escape(label, quote=True)}">'
        f'<title>Flowing Ribbon (V6 3D silk twist)</title>'
        f'<defs>{defs_svg}</defs>'
        f'{body}</svg>'
    )

# ---------------------------------------------------------------------------
# V7 — True 3D ruled-surface satin ribbon
# ---------------------------------------------------------------------------
# P(u,v) = C(u) + v * w0 * B(u),   v in [-1, 1]
#   C(u) = (x(u), y(u), z(u))   smooth 3D spline, z sweeps toward the camera
#   B(u) = cos(theta) A(u) + sin(theta) C2(u)   width vector rotating around T
#   N(u) = B(u) x T(u);  silhouette fold where N(u).V = 0 (ribbon edge-on)
#   perspective: s(u) = D / (D - z(u));  front when N.V > 0, back otherwise.
# The projected half-width vector is w0 * s(u) * taper(u) * (B.x, B.y), so the
# ribbon naturally widens with depth, thins to a knife edge at each fold and
# flips face without any artificial pinch or colour jump.

def _lerp_frame(fa: dict, fb: dict, a: float) -> dict:
    out = {}
    for k in ("t", "px", "py", "hx", "hy", "z", "k", "facing"):
        out[k] = fa[k] + (fb[k] - fa[k]) * a
    out["facing"] = 0.0
    return out


def _ribbon3d_geometry(pts: List[tuple], width: int, height: int, split_t: float,
                       t2: float, hw3: float) -> dict:
    samples = _catmull_rom(pts, 36)
    n = len(samples)
    cx, cy = width * 0.5, height * 0.5
    z_amp, cam_d = 0.36, 2.15
    roll_w = 0.095
    f1, f2 = float(split_t), float(t2)

    def smooth(a: float) -> float:
        a = max(0.0, min(1.0, a))
        return a * a * (3.0 - 2.0 * a)

    def theta_at(u: float) -> float:
        s1 = smooth((u - (f1 - roll_w)) / (2.0 * roll_w))
        s2 = smooth((u - (f2 - roll_w)) / (2.0 * roll_w))
        th = -14.0 + 360.0 * (0.5 * s1 + 0.5 * s2) + 12.0 * math.sin(2.0 * math.pi * u + 0.7)
        return math.radians(th)

    def z_at(u: float) -> float:
        return -z_amp + 2.0 * z_amp * (max(0.0, math.sin(math.pi * max(0.0, min(1.0, u)))) ** 0.9)

    chain = [(x, y, z_at(t)) for x, y, t in samples]
    frames: List[dict] = []
    for i, (u_x, u_y, t) in enumerate(samples):
        a = chain[max(0, i - 2)]
        b = chain[min(n - 1, i + 2)]
        tx, ty, tz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        ln = math.sqrt(tx * tx + ty * ty + tz * tz) or 1.0
        T = (tx / ln, ty / ln, tz / ln)
        # A = normalize(T x Zhat): horizontal vector perpendicular to the tangent
        ax, ay, az = T[1], -T[0], 0.0
        al = math.sqrt(ax * ax + ay * ay + az * az) or 1.0
        A = (ax / al, ay / al, az / al)
        # C2 = T x A (points roughly along +Z... orthonormal to T and A)
        c2x = T[1] * A[2] - T[2] * A[1]
        c2y = T[2] * A[0] - T[0] * A[2]
        c2z = T[0] * A[1] - T[1] * A[0]
        th = theta_at(t)
        ct, st = math.cos(th), math.sin(th)
        B = (ct * A[0] + st * c2x, ct * A[1] + st * c2y, ct * A[2] + st * c2z)
        # N = B x T ; N_z = facing (+ when front face looks at the viewer)
        nx = B[1] * T[2] - B[2] * T[1]
        ny = B[2] * T[0] - B[0] * T[2]
        nz = B[0] * T[1] - B[1] * T[0]
        z = chain[i][2]
        k = cam_d / (cam_d - z)
        taper = 0.80 + 0.20 * smooth(min(t, 1.0 - t) / 0.085)
        frames.append({
            "t": t, "px": cx + (u_x - cx) * k, "py": cy + (u_y - cy) * k,
            "hx": hw3 * taper * k * B[0], "hy": hw3 * taper * k * B[1],
            "z": z, "k": k, "facing": nz, "theta": th, "taper": taper,
            "nx": nx, "ny": ny,
        })
    folds = []
    for i in range(n - 1):
        fa, fb = frames[i]["facing"], frames[i + 1]["facing"]
        if fa == 0.0:
            continue
        if fa * fb < 0.0:
            a = fa / (fa - fb)
            t0 = frames[i]["t"] + (frames[i + 1]["t"] - frames[i]["t"]) * a
            folds.append({"i": i, "a": max(0.0, min(1.0, a)), "t": t0})
    return {"frames": frames, "folds": folds, "D": cam_d, "z_amp": z_amp, "hw3": hw3}


def _ribbon3d_spans(frames: List[dict], folds: List[dict]) -> List[dict]:
    idxs = [0] + [f["i"] for f in folds] + [len(frames) - 1]
    spans: List[dict] = []
    for si in range(len(idxs) - 1):
        i0, i1 = idxs[si], idxs[si + 1]
        if si == 0:
            start_fr = dict(frames[0])
            start_flag = True
        else:
            start_fr = _lerp_frame(frames[i0], frames[i0 + 1], folds[si - 1]["a"])
            start_flag = False
        if si == len(idxs) - 2:
            end_fr = dict(frames[-1])
            end_flag = True
        else:
            end_fr = _lerp_frame(frames[i1], frames[i1 + 1], folds[si]["a"])
            end_flag = False
        mid = [f for f in frames[i0 + 1:i1 + 1]
               if start_fr["t"] + 1e-6 < f["t"] < end_fr["t"] - 1e-6]
        sp_frames = [start_fr] + mid + [end_fr]
        if len(sp_frames) < 2:
            continue
        mean_facing = sum(f["facing"] for f in sp_frames) / len(sp_frames)
        mean_z = sum(f["z"] for f in sp_frames) / len(sp_frames)
        spans.append({"frames": sp_frames, "mean_facing": mean_facing, "mean_z": mean_z,
                      "start_flag": start_flag, "end_flag": end_flag})
    for i, sp in enumerate(spans):
        if sp["mean_facing"] >= 0.0:
            sp["face"] = "front"
            sp["layer"] = "back"
        else:
            sp["face"] = "back"
            sp["layer"] = "front"
        sp["key"] = f"{sp['face']}{i}"
    return spans


def _ribbon3d_band_d(sp_frames: List[dict], v0: float = -1.0, v1: float = 1.0,
                     notch_start: bool = False, notch_end: bool = False,
                     notch_k: float = 0.86) -> str:
    fr = sp_frames
    if len(fr) < 2:
        return ""
    a_pts = [(f["px"] + v1 * f["hx"], f["py"] + v1 * f["hy"]) for f in fr]
    b_pts = [(f["px"] + v0 * f["hx"], f["py"] + v0 * f["hy"]) for f in fr]
    d = [f"M{a_pts[0][0]:.2f} {a_pts[0][1]:.2f}"]
    d += [f"L{x:.2f} {y:.2f}" for x, y in a_pts[1:]]
    if notch_end:
        f, fp = fr[-1], fr[-2]
        tx, ty = f["px"] - fp["px"], f["py"] - fp["py"]
        ln = math.hypot(tx, ty) or 1.0
        hw_e = math.hypot(f["hx"], f["hy"])
        d.append(f"L{f['px'] - tx / ln * hw_e * notch_k:.2f} {f['py'] - ty / ln * hw_e * notch_k:.2f}")
    d += [f"L{x:.2f} {y:.2f}" for x, y in reversed(b_pts)]
    if notch_start:
        f, fn = fr[0], fr[1]
        tx, ty = fn["px"] - f["px"], fn["py"] - f["py"]
        ln = math.hypot(tx, ty) or 1.0
        hw_s = math.hypot(f["hx"], f["hy"])
        d.append(f"L{f['px'] + tx / ln * hw_s * notch_k:.2f} {f['py'] + ty / ln * hw_s * notch_k:.2f}")
    d.append("Z")
    return "".join(d)


def _ribbon3d_offset_pts(sp_frames: List[dict], v_fn) -> List[tuple]:
    pts = []
    m = max(1, len(sp_frames) - 1)
    for i, f in enumerate(sp_frames):
        u = i / m
        v = v_fn(u) if callable(v_fn) else v_fn
        pts.append((f["px"] + v * f["hx"], f["py"] + v * f["hy"]))
    return pts


def _ribbon3d_defs(p: Dict[str, str], w: int, h: int, uid: str, hw: float, spans: list) -> str:
    m = min(w, h)
    defs = [
        f'<filter id="{uid}_rs_shadow" x="-14%" y="-40%" width="128%" height="180%">'
        f'<feGaussianBlur stdDeviation="{max(3.0, m * 0.020):.2f}"/></filter>',
        f'<filter id="{uid}_rs_soft" x="-8%" y="-24%" width="116%" height="148%">'
        f'<feGaussianBlur stdDeviation="{max(3.2, hw * 0.18):.2f}"/></filter>',
        f'<filter id="{uid}_rs_blur3" x="-12%" y="-30%" width="124%" height="160%">'
        f'<feGaussianBlur stdDeviation="3.2"/></filter>',
        f'<filter id="{uid}_rs_blur5" x="-14%" y="-34%" width="128%" height="168%">'
        f'<feGaussianBlur stdDeviation="5.4"/></filter>',
        f'<filter id="{uid}_rs_blur8" x="-16%" y="-40%" width="132%" height="180%">'
        f'<feGaussianBlur stdDeviation="7.6"/></filter>',
    ]
    fold_tone = _mix_hex(p["accent"], p["deep"], 0.30)
    hi = p["highlight"]
    for seg in spans:
        fr = seg["frames"]
        key, face = seg["key"], seg["face"]
        band = _ribbon3d_band_d(fr, -1.0, 1.0, notch_start=seg["start_flag"], notch_end=seg["end_flag"])
        defs.append(f'<clipPath id="{uid}_{key}_clip"><path d="{band}"/></clipPath>')
        f0, f1 = fr[0], fr[-1]
        if face == "back":
            stops = [
                (0.0, fold_tone),
                (0.12, _mix_hex(p["accent"], p["shadow"], 0.28)),
                (0.36, _mix_hex(p["accent"], p["primary"], 0.18)),
                (0.56, _mix_hex(p["accent"], p["primary"], 0.42)),
                (0.78, _mix_hex(p["accent"], p["primary"], 0.20)),
                (0.90, _mix_hex(p["accent"], p["shadow"], 0.30)),
                (1.0, fold_tone),
            ]
        else:
            stops = [
                (0.0, fold_tone),
                (0.10, _mix_hex(p["primary"], hi, 0.34)),
                (0.30, _mix_hex(p["primary"], hi, 0.62)),
                (0.48, _mix_hex(p["primary"], hi, 0.30)),
                (0.66, p["primary"]),
                (0.82, _mix_hex(p["accent"], p["primary"], 0.30)),
                (0.92, _mix_hex(p["primary"], hi, 0.24)),
                (1.0, fold_tone),
            ]
        defs.append(
            f'<linearGradient id="{uid}_{key}_fill" gradientUnits="userSpaceOnUse" '
            f'x1="{f0["px"]:.2f}" y1="{f0["py"]:.2f}" x2="{f1["px"]:.2f}" y2="{f1["py"]:.2f}">'
            + "".join(f'<stop offset="{o:.3f}" stop-color="{c}"/>' for o, c in stops)
            + '</linearGradient>')
        defs.append(
            f'<linearGradient id="{uid}_{key}_sheen" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.94"/>'
            f'<stop offset="0.44" stop-color="{p["highlight"]}" stop-opacity="0.42"/>'
            f'<stop offset="1" stop-color="{p.get("glow", p["highlight"])}" stop-opacity="0.06"/></linearGradient>')
    return "".join(defs)


def _ribbon3d_span_svg(p: Dict[str, str], w: int, h: int, uid: str, seg: dict, hw: float) -> str:
    fr = seg["frames"]
    if len(fr) < 2:
        return ""
    key, face = seg["key"], seg["face"]
    back = face == "back"
    band = _ribbon3d_band_d(fr, -1.0, 1.0, notch_start=seg["start_flag"], notch_end=seg["end_flag"])
    inner = [f'<path d="{band}" fill="url(#{uid}_{key}_fill)"/>']
    # 1) coloured underside volume shade along the -v edge (follows the 3D twist)
    shade_d = _ribbon3d_band_d(fr, -1.0, -0.30)
    inner.append(f'<g filter="url(#{uid}_rs_blur5)" opacity="{0.44 if back else 0.30:.2f}">'
                 f'<path d="{shade_d}" fill="{p["deep"]}"/></g>')
    core_d = _ribbon3d_band_d(fr, -0.20, 0.16)
    inner.append(f'<g filter="url(#{uid}_rs_blur3)" opacity="{0.34 if back else 0.20:.2f}">'
                 f'<path d="{core_d}" fill="{p["shadow"]}"/></g>')
    # 2) broad satin sheen plane on the +v half
    sheen_d = _ribbon3d_band_d(fr, 0.14, 0.66)
    inner.append(f'<g filter="url(#{uid}_rs_soft)" opacity="{0.30 if back else 0.56:.2f}">'
                 f'<path d="{sheen_d}" fill="url(#{uid}_{key}_sheen)"/></g>')
    # 3) pressure-varied specular ridge (perfect-freehand pressure stroke)
    ridge_pts = _ribbon3d_offset_pts(
        fr, lambda u: (0.18 if back else 0.34) + 0.10 * math.sin(math.pi * u * 1.25 + 0.4))
    n_rp = len(ridge_pts)
    prs = [max(0.05, math.sin(math.pi * i / max(1, n_rp - 1)) ** 0.55) for i in range(n_rp)]
    ridge = freehand_stroke(ridge_pts, size=max(2.0, hw * (0.20 if back else 0.42)),
                            thinning=0.78, smoothing=0.55, streamline=0.3,
                            pressures=prs, taper=(0.10, 0.16))
    ridge_d = outline_to_path_d(ridge)
    if ridge_d:
        inner.append(f'<path d="{ridge_d}" fill="#FFFFFF" opacity="{0.22 if back else 0.82:.2f}" '
                     f'data-freehand="v7-pressure-ridge"/>')
    glow_pts = _ribbon3d_offset_pts(fr, lambda u: -0.36 + 0.08 * math.sin(2.4 * math.pi * u))
    glow_r = freehand_stroke(glow_pts, size=max(1.6, hw * 0.18), thinning=0.6, smoothing=0.5,
                             pressures=prs, taper=(0.12, 0.20))
    glow_d = outline_to_path_d(glow_r)
    if glow_d:
        inner.append(f'<path d="{glow_d}" fill="{p.get("glow", p["highlight"])}" '
                     f'opacity="{0.16 if back else 0.40:.2f}"/>')
    shadow = (f'<g filter="url(#{uid}_rs_shadow)">'
              f'<path d="{band}" transform="translate({min(w, h) * 0.020:.2f},{min(w, h) * 0.042:.2f})" '
              f'fill="{p["shadow"]}" opacity="{0.24 if back else 0.28:.2f}"/>'
              f'<path d="{band}" transform="translate({-min(w, h) * 0.010:.2f},{min(w, h) * 0.012:.2f})" '
              f'fill="{p.get("glow", p["highlight"])}" opacity="0.22"/></g>')
    edge = p.get("outline", p["deep"])
    body = (f'<g clip-path="url(#{uid}_{key}_clip)" data-ribbon-face="{face}" '
            f'data-ribbon-span="{key}" data-ribbon-3d="true" data-depth-z="{seg["mean_z"]:.3f}">'
            + "".join(inner) + '</g>'
            f'<path d="{band}" fill="none" stroke="{edge}" stroke-width="{max(1.4, hw * 0.070):.2f}" '
            f'opacity="{0.44 if back else 0.58:.2f}" stroke-linejoin="round"/>'
            f'<path d="{band}" fill="none" stroke="#FFFFFF" stroke-width="{max(0.9, hw * 0.028):.2f}" '
            f'opacity="{0.12 if back else 0.38:.2f}" stroke-linejoin="round"/>')
    return shadow + body


# ---------------------------------------------------------------------------
# V8 — Graceful S-Fold / Hairpin satin ribbon (no X pinch!)
# ---------------------------------------------------------------------------
# A broad continuous ribbon sweeps along a plan-view S path. At each hairpin
# apex the band keeps its full rounded width (>= 0.76 hw) and turns smoothly;
# the near foreground span is layered over the far spans with contact shadow.
# Face: front(bright) -> back(deep saturated) -> front(bright); fold caps
# blend the turn; companions (pearl chains / 4-point stars / petals) frame it.

def _ribbon8_arc(cx: float, cy: float, rx: float, ry: float, a0: float, a1: float,
                 n: int) -> List[tuple]:
    out = []
    for i in range(n):
        a = math.radians(a0 + (a1 - a0) * i / max(1, n - 1))
        out.append((round(cx + rx * math.cos(a), 4), round(cy + ry * math.sin(a), 4)))
    return out


_S_FOLD_PTS = (
    [(0.035, 0.36), (0.12, 0.22), (0.26, 0.17), (0.43, 0.16), (0.58, 0.20), (0.72, 0.245)]
    + _ribbon8_arc(0.82, 0.43, 0.115, 0.165, -90, 90, 7)
    + [(0.72, 0.612), (0.58, 0.622), (0.44, 0.62), (0.30, 0.595), (0.20, 0.555)]
    + _ribbon8_arc(0.16, 0.67, 0.10, 0.148, 240, 90, 6)
    + [(0.30, 0.84), (0.46, 0.855), (0.63, 0.83), (0.80, 0.80), (0.965, 0.70)]
)
_SWEEP_LOOP_PTS = (
    [(0.045, 0.52), (0.065, 0.35), (0.15, 0.21), (0.31, 0.14), (0.50, 0.115), (0.68, 0.135), (0.79, 0.18)]
    + _ribbon8_arc(0.86, 0.36, 0.085, 0.17, -90, 90, 7)
    + [(0.76, 0.57), (0.60, 0.625), (0.44, 0.66), (0.29, 0.65), (0.19, 0.62)]
    + _ribbon8_arc(0.15, 0.71, 0.09, 0.155, 240, 90, 6)
    + [(0.30, 0.90), (0.50, 0.90), (0.72, 0.86), (0.955, 0.75)]
)
RIBBON8_POSES: Dict[str, List[tuple]] = {
    "s_fold": _S_FOLD_PTS,
    "sweeping_loop": _SWEEP_LOOP_PTS,
    "cascade_loop": [(round(min(0.985, x + 0.01), 4), round(1.0 - y, 4)) for x, y in _S_FOLD_PTS],
}
RIBBON8_VARIANTS = ["s_fold", "sweeping_loop", "cascade_loop"]


def _ribbon8_smooth(a: float) -> float:
    a = max(0.0, min(1.0, a))
    return a * a * (3.0 - 2.0 * a)


def _ribbon8_geometry(pts: List[tuple], width: int, height: int, split_t: float, hw: float) -> dict:
    samples = _catmull_rom(pts, 24)
    base = _frenet_frames(samples)
    n = len(base)
    cx = sum(f["x"] for f in base) / n
    cy = sum(f["y"] for f in base) / n

    def _near_idx(tt: float) -> int:
        return min(range(n), key=lambda i: abs(base[i]["t"] - tt))

    def _refine_fold(target_t: float, lo_t: float, hi_t: float) -> int:
        lo, hi = max(2, int(lo_t * n)), min(n - 3, int(hi_t * n))
        if hi <= lo:
            return _near_idx(target_t)
        span = max(5, n // 26)
        best, best_turn = _near_idx(target_t), -1.0
        for i in range(lo, hi + 1):
            a, b = base[max(0, i - span)], base[min(n - 1, i + span)]
            dot = max(-1.0, min(1.0, a["tx"] * b["tx"] + a["ty"] * b["ty"]))
            turn = math.acos(dot)
            if turn > best_turn:
                best_turn, best = turn, i
        return best

    st = max(0.20, min(0.58, float(split_t)))
    t2_target = min(0.88, st + 0.30)
    i1 = _refine_fold(st, max(0.05, st - 0.17), min(0.60, st + 0.17))
    i2 = _refine_fold(t2_target, max((t2_target - 0.17), st + 0.14), min(0.95, t2_target + 0.17))
    if i2 <= i1 + 4:
        i2 = min(n - 2, i1 + max(4, n // 6))
    t1, t2 = base[i1]["t"], base[i2]["t"]
    mid_t = (t1 + t2) * 0.5
    frames: List[dict] = []
    for f in base:
        t = f["t"]
        tail = _ribbon8_smooth(min(t / 0.060, (1.0 - t) / 0.060))
        wf = (0.76 + 0.24 * tail) * (1.0 + 0.065 * math.sin(math.pi * t))
        wf *= 1.0 + 0.12 * math.exp(-((t - mid_t) / 0.105) ** 2)
        h = hw * wf
        z = 0.36 * (max(0.0, math.sin(math.pi * t)) ** 0.9 - 0.35) + \
            0.22 * math.exp(-((t - mid_t) / 0.15) ** 2)
        k = 1.0 + 0.16 * math.exp(-((t - mid_t) / 0.18) ** 2)
        frames.append({
            "px": f["x"], "py": f["y"], "tx": f["tx"], "ty": f["ty"],
            "nx": f["nx"], "ny": f["ny"], "t": t,
            "hx": f["nx"] * h, "hy": f["ny"] * h, "w": h,
            "z": z, "k": k, "facing": 1.0,
        })
    ws = [f["w"] / hw for f in frames]
    fold_w = [frames[i1]["w"] / hw, frames[i2]["w"] / hw]
    return {"frames": frames, "i1": i1, "i2": i2, "fold_t": [t1, t2], "hw": hw,
            "centroid": (cx, cy), "width_ratio_min": min(ws), "width_ratio_max": max(ws),
            "fold_width_ratio": fold_w, "min_fold_width_ratio": min(fold_w)}


def _ribbon8_frame_at_t(frames: List[dict], tt: float) -> dict:
    return min(frames, key=lambda f: abs(f["t"] - tt))


def _ribbon8_thin(pts: List[tuple], max_n: int = 44) -> List[tuple]:
    n = len(pts)
    if n <= max_n:
        return pts
    return [pts[int(round(i * (n - 1) / (max_n - 1)))] for i in range(max_n)]


def _ribbon8_outward(frame: dict, centroid: tuple, dist: float) -> tuple:
    dot = frame["nx"] * (frame["px"] - centroid[0]) + frame["ny"] * (frame["py"] - centroid[1])
    sgn = 1.0 if dot >= 0.0 else -1.0
    return (frame["px"] + frame["nx"] * dist * sgn, frame["py"] + frame["ny"] * dist * sgn)


def _ribbon8_heart_path(cx: float, cy: float, s: float, rot: float = 0.0) -> str:
    d = ("M 0,0.36 C -0.56,-0.08 -0.96,-0.54 -0.62,-0.94 "
         "C -0.32,-1.24 0,-0.92 0,-0.62 C 0,-0.92 0.32,-1.24 0.62,-0.94 "
         "C 0.96,-0.54 0.56,-0.08 0,0.36 Z")
    return f'<path d="{d}" transform="translate({cx:.2f},{cy:.2f}) rotate({rot:.1f}) scale({s:.2f})"/>'


def _ribbon8_span_stops(p: Dict[str, str], face: str, fold_start: bool, fold_end: bool) -> list:
    fold_tone = _mix_hex(p["accent"], p["primary"], 0.34)
    if face == "front":
        tail_tone = _mix_hex(p["primary"], p["accent"], 0.36)
        c0 = fold_tone if fold_start else tail_tone
        c1 = fold_tone if fold_end else tail_tone
        return [
            (0.00, c0), (0.10, _mix_hex(p["primary"], p["highlight"], 0.58)),
            (0.30, p["highlight"]), (0.48, _mix_hex(p["primary"], p["highlight"], 0.36)),
            (0.66, p["primary"]), (0.82, _mix_hex(p["primary"], p["accent"], 0.34)),
            (0.93, _mix_hex(p["accent"], p["primary"], 0.36)), (1.00, c1),
        ]
    deep_tone = _mix_hex(p["accent"], p["deep"], 0.48)
    return [
        (0.00, fold_tone), (0.12, deep_tone),
        (0.32, _mix_hex(p["accent"], p["primary"], 0.32)), (0.52, p["accent"]),
        (0.68, _mix_hex(p["primary"], p["accent"], 0.34)), (0.84, deep_tone),
        (0.94, _mix_hex(p["accent"], p["deep"], 0.26)), (1.00, fold_tone),
    ]


def _ribbon8_defs(p: Dict[str, str], width: int, height: int, uid: str, hw: float,
                  segments: List[dict], geom: dict) -> str:
    defs = [
        f'<filter id="{uid}_rs_shadow" x="-14%" y="-44%" width="128%" height="188%">'
        f'<feGaussianBlur stdDeviation="5.8"/></filter>',
        f'<filter id="{uid}_rs_soft" x="-10%" y="-26%" width="120%" height="152%">'
        f'<feGaussianBlur stdDeviation="{max(3.4, min(6.4, hw * 0.12)):.2f}"/></filter>',
        f'<filter id="{uid}_rs_blur3" x="-12%" y="-30%" width="124%" height="160%">'
        f'<feGaussianBlur stdDeviation="3.2"/></filter>',
        f'<filter id="{uid}_rs_blur5" x="-14%" y="-34%" width="128%" height="168%">'
        f'<feGaussianBlur stdDeviation="5.4"/></filter>',
        f'<filter id="{uid}_rs_blur8" x="-16%" y="-40%" width="132%" height="180%">'
        f'<feGaussianBlur stdDeviation="7.6"/></filter>',
        f'<filter id="{uid}_r8_petal_soft" x="-50%" y="-50%" width="200%" height="200%">'
        f'<feGaussianBlur stdDeviation="2.3"/></filter>',
        f'<radialGradient id="{uid}_r8_pearl" cx="34%" cy="30%" r="72%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.42" stop-color="{p["highlight"]}"/>'
        f'<stop offset="0.80" stop-color="{p["secondary"]}"/><stop offset="1" stop-color="{p["primary"]}"/>'
        f'</radialGradient>',
        f'<linearGradient id="{uid}_r8_starA" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.42" stop-color="{p["highlight"]}"/>'
        f'<stop offset="0.78" stop-color="{p["secondary"]}"/><stop offset="1" stop-color="{p["primary"]}"/>'
        f'</linearGradient>',
        f'<linearGradient id="{uid}_r8_starB" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.40" stop-color="{p["secondary"]}"/>'
        f'<stop offset="0.76" stop-color="{p["primary"]}"/><stop offset="1" stop-color="{p["accent"]}"/>'
        f'</linearGradient>',
        f'<linearGradient id="{uid}_r8_petal" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.38" stop-color="{p["highlight"]}"/>'
        f'<stop offset="0.74" stop-color="{p["secondary"]}"/><stop offset="1" stop-color="{p["primary"]}"/>'
        f'</linearGradient>',
        f'<radialGradient id="{uid}_r8_glow" cx="50%" cy="50%" r="50%">'
        f'<stop offset="0" stop-color="{p["highlight"]}" stop-opacity="0.76"/>'
        f'<stop offset="0.45" stop-color="{p["secondary"]}" stop-opacity="0.34"/>'
        f'<stop offset="1" stop-color="{p["primary"]}" stop-opacity="0"/></radialGradient>',
    ]
    fold_tone = _mix_hex(p["accent"], p["primary"], 0.34)
    for seg in segments:
        fr, key, face = seg["frames"], seg["key"], seg["face"]
        band = _ribbon3d_band_d(fr, -1.0, 1.0, notch_start=seg["notch_start"], notch_end=seg["notch_end"])
        defs.append(f'<clipPath id="{uid}_{key}_clip"><path d="{band}"/></clipPath>')
        f0, f1 = fr[0], fr[-1]
        stops = _ribbon8_span_stops(p, face, seg.get("fold_start", False), seg.get("fold_end", False))
        defs.append(
            f'<linearGradient id="{uid}_{key}_fill" gradientUnits="userSpaceOnUse" '
            f'x1="{f0["px"]:.2f}" y1="{f0["py"]:.2f}" x2="{f1["px"]:.2f}" y2="{f1["py"]:.2f}">'
            + "".join(f'<stop offset="{o:.3f}" stop-color="{c}"/>' for o, c in stops)
            + '</linearGradient>')
        defs.append(
            f'<linearGradient id="{uid}_{key}_sheen" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.90"/>'
            f'<stop offset="0.46" stop-color="{p["highlight"]}" stop-opacity="0.44"/>'
            f'<stop offset="1" stop-color="{p.get("glow", p["highlight"])}" stop-opacity="0.08"/>'
            f'</linearGradient>')
        # fade inner shading to zero at fold cross-sections (no seam lines)
        fstops = []
        if seg.get("fold_start", False):
            fstops += [(0.0, 0.0), (0.11, 1.0)]
        else:
            fstops += [(0.0, 1.0)]
        if seg.get("fold_end", False):
            fstops += [(0.89, 1.0), (1.0, 0.0)]
        else:
            fstops += [(1.0, 1.0)]
        defs.append(
            f'<linearGradient id="{uid}_{key}_fade" gradientUnits="userSpaceOnUse" '
            f'x1="{f0["px"]:.2f}" y1="{f0["py"]:.2f}" x2="{f1["px"]:.2f}" y2="{f1["py"]:.2f}">'
            + "".join(f'<stop offset="{o:.2f}" stop-color="#FFFFFF" stop-opacity="{op:.2f}"/>'
                      for o, op in fstops) + '</linearGradient>')
        defs.append(
            f'<mask id="{uid}_{key}_fademask" maskUnits="userSpaceOnUse" x="0" y="0" '
            f'width="{width}" height="{height}"><rect x="0" y="0" width="{width}" height="{height}" '
            f'fill="url(#{uid}_{key}_fade)"/></mask>')
    # fold-cap gradients + clips (one per hairpin apex)
    frames = geom["frames"]
    n = len(frames)
    front_hi = _mix_hex(p["primary"], p["highlight"], 0.56)
    front_mid = _mix_hex(p["primary"], p["highlight"], 0.30)
    back_deep = _mix_hex(p["accent"], p["deep"], 0.36)
    back_mid = _mix_hex(p["accent"], p["primary"], 0.34)
    for k, idx in enumerate((geom["i1"], geom["i2"])):
        lo, hi = max(0, idx - 30), min(n - 1, idx + 30)
        sl = frames[lo:hi + 1]
        if len(sl) < 2:
            continue
        band = _ribbon3d_band_d(sl, -1.0, 1.0)
        defs.append(f'<clipPath id="{uid}_fold{k}_clip"><path d="{band}"/></clipPath>')
        fa, fb = sl[0], sl[-1]
        if k == 0:
            fstops_c = [(0.0, front_hi), (0.28, front_mid), (0.50, fold_tone),
                        (0.72, back_mid), (1.0, back_deep)]
        else:
            fstops_c = [(0.0, back_deep), (0.28, back_mid), (0.50, fold_tone),
                        (0.72, front_mid), (1.0, front_hi)]
        defs.append(
            f'<linearGradient id="{uid}_fold{k}_fill" gradientUnits="userSpaceOnUse" '
            f'x1="{fa["px"]:.2f}" y1="{fa["py"]:.2f}" x2="{fb["px"]:.2f}" y2="{fb["py"]:.2f}">'
            + "".join(f'<stop offset="{o:.2f}" stop-color="{cc}"/>' for o, cc in fstops_c)
            + '</linearGradient>')
        defs.append(
            f'<linearGradient id="{uid}_fold{k}_fade" gradientUnits="userSpaceOnUse" '
            f'x1="{fa["px"]:.2f}" y1="{fa["py"]:.2f}" x2="{fb["px"]:.2f}" y2="{fb["py"]:.2f}">'
            f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0"/>'
            f'<stop offset="0.34" stop-color="#FFFFFF" stop-opacity="1"/>'
            f'<stop offset="0.66" stop-color="#FFFFFF" stop-opacity="1"/>'
            f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient>')
        defs.append(
            f'<mask id="{uid}_fold{k}_fademask" maskUnits="userSpaceOnUse" x="0" y="0" '
            f'width="{width}" height="{height}"><rect x="0" y="0" width="{width}" height="{height}" '
            f'fill="url(#{uid}_fold{k}_fade)"/></mask>')
    return "".join(defs)


def _ribbon8_span_svg(p: Dict[str, str], width: int, height: int, uid: str, seg: dict, hw: float) -> str:
    fr = seg["frames"]
    if len(fr) < 2:
        return ""
    key, face = seg["key"], seg["face"]
    back = face == "back"
    band = _ribbon3d_band_d(fr, -1.0, 1.0, notch_start=seg["notch_start"], notch_end=seg["notch_end"])
    edge = p.get("outline", p["deep"])
    inner = [f'<path d="{band}" fill="url(#{uid}_{key}_fill)"/>']
    # 1) deep side volume along the lower edge (soft, clipped)
    shade_d = _ribbon3d_band_d(fr, -1.0, -0.34)
    inner.append(f'<g filter="url(#{uid}_rs_blur8)" opacity="{0.44 if back else 0.26:.2f}">'
                 f'<path d="{shade_d}" fill="{p["deep"]}"/></g>')
    core_d = _ribbon3d_band_d(fr, -0.20, 0.04)
    inner.append(f'<g filter="url(#{uid}_rs_blur3)" opacity="{0.30 if back else 0.16:.2f}">'
                 f'<path d="{core_d}" fill="{p["shadow"]}"/></g>')
    # 2) broad satin sheen plane on the lit half
    sheen_d = _ribbon3d_band_d(fr, 0.12, 0.68)
    inner.append(f'<g filter="url(#{uid}_rs_soft)" opacity="{0.46 if back else 0.58:.2f}">'
                 f'<path d="{sheen_d}" fill="url(#{uid}_{key}_sheen)"/></g>')
    # 3) very soft rim-light band along the lit edge
    rim_d = _ribbon3d_band_d(fr, 0.82, 0.96)
    inner.append(f'<g filter="url(#{uid}_rs_blur3)" opacity="{0.26 if back else 0.46:.2f}">'
                 f'<path d="{rim_d}" fill="#FFFFFF"/></g>')
    # 4) freehand pressure ridge following the sweep
    ridge_pts = _ribbon8_thin(_ribbon3d_offset_pts(
        fr, lambda u: (0.18 if back else 0.30) + 0.07 * math.sin(math.pi * u * 1.15 + 0.35)), 46)
    nr = len(ridge_pts)
    prs = [max(0.06, math.sin(math.pi * i / max(1, nr - 1)) ** 0.52) for i in range(nr)]
    ridge = freehand_stroke(ridge_pts, size=max(2.2, hw * (0.15 if back else 0.21)),
                            thinning=0.82, smoothing=0.56, streamline=0.3,
                            pressures=prs, taper=(0.10, 0.16))
    ridge_d = outline_to_path_d(ridge)
    if ridge_d:
        inner.append(f'<path d="{ridge_d}" fill="#FFFFFF" opacity="{0.56 if back else 0.86:.2f}" '
                     f'data-freehand="v8-pressure-ridge"/>')
    # 5) fine secondary glow thread (lower lit half)
    gl_pts = _ribbon8_thin(_ribbon3d_offset_pts(fr, lambda u: -0.30 + 0.06 * math.sin(2.2 * math.pi * u + 0.5)), 34)
    gl = freehand_stroke(gl_pts, size=max(1.6, hw * 0.10), thinning=0.68, smoothing=0.52,
                         pressures=prs, taper=(0.14, 0.22))
    gl_d = outline_to_path_d(gl)
    if gl_d:
        inner.append(f'<path d="{gl_d}" fill="{p.get("glow", p["highlight"])}" '
                     f'opacity="{0.18 if back else 0.34:.2f}"/>')
    m = min(width, height)
    shadow = (f'<g filter="url(#{uid}_rs_shadow)">'
              f'<path d="{band}" transform="translate({m * 0.016:.2f},{m * 0.038:.2f})" '
              f'fill="{p["shadow"]}" opacity="{0.26 if back else 0.28:.2f}"/>'
              f'<path d="{band}" transform="translate({-m * 0.008:.2f},{m * 0.010:.2f})" '
              f'fill="{p.get("glow", p["highlight"])}" opacity="0.20"/></g>')
    # edge definition as thin closed edge ribbons (no cross-section stroke line
    # at the fold seams, so hairpins read as one continuous satin surface)
    e_top = _ribbon3d_band_d(fr, 0.93, 1.0)
    e_bot = _ribbon3d_band_d(fr, -1.0, -0.94)
    inner.append(f'<path d="{e_top}" fill="{edge}" opacity="{0.46 if back else 0.58:.2f}"/>')
    inner.append(f'<path d="{e_bot}" fill="{edge}" opacity="{0.36 if back else 0.42:.2f}"/>')
    if len(inner) > 1:
        inner = [inner[0], f'<g mask="url(#{uid}_{key}_fademask)">' + "".join(inner[1:]) + '</g>']
    body = (f'<g clip-path="url(#{uid}_{key}_clip)" data-ribbon-face="{face}" '
            f'data-ribbon-span="{key}" data-ribbon-3d="true" data-depth-z="{seg["mean_z"]:.3f}" '
            f'data-span-kind="{seg.get("kind", "sweep")}">' + "".join(inner) + '</g>')
    return shadow + body


def _ribbon8_fold_cap_svg(p: Dict[str, str], uid: str, frames: List[dict], idx: int, k: int,
                          hw: float, next_face: str) -> str:
    n = len(frames)
    lo, hi = max(0, idx - 30), min(n - 1, idx + 30)
    sl = frames[lo:hi + 1]
    if len(sl) < 2:
        return ""
    band = _ribbon3d_band_d(sl, -1.0, 1.0)
    bridge = (
        f'<g clip-path="url(#{uid}_fold{k}_clip)"><g mask="url(#{uid}_fold{k}_fademask)">'
        f'<path d="{band}" fill="url(#{uid}_fold{k}_fill)"/>'
        f'</g></g>')
    return (f'<g data-fold-cap="1" data-fold-index="{k}" '
            f'data-fold-kind="rounded-hairpin" data-next-face="{next_face}">'
            + bridge + '</g>')


def _ribbon8_companions(p: Dict[str, str], width: int, height: int, uid: str, geom: dict) -> tuple:
    """Companion micro-elements following the ribbon flow: fading pearl chains,
    gradient 4-point sparkles, soft petals/hearts and tiny crystal glints."""
    frames = geom["frames"]
    n = len(frames)
    i1, i2 = geom["i1"], geom["i2"]
    hw = geom["hw"]
    cent = geom["centroid"]
    back, front = [], []
    edge = p.get("outline", p["deep"])

    def _clamp(px: float, py: float, pad: float) -> tuple:
        return (max(pad, min(width - pad, px)), max(pad, min(height - pad, py)))

    # 1) fading pearl chains hugging each hairpin's outer sweep
    for k, idx in enumerate((i1, i2)):
        lo, hi = max(0, idx - 18), min(n - 1, idx + 18)
        for j in range(8):
            fi = int(round(lo + (hi - lo) * j / 7.0))
            fr = frames[fi]
            u = j / 7.0
            rr = hw * (0.125 * (1.0 - u) ** 0.72 + 0.045)
            px, py = _ribbon8_outward(fr, cent, hw * (1.46 + 0.08 * math.sin(math.pi * u)))
            px, py = _clamp(px, py, rr + 5.0)
            op = 0.94 - 0.70 * u
            back.append(
                f'<g data-companion="pearl-chain" data-chain="{k}" opacity="{op:.2f}">'
                f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{rr:.2f}" fill="url(#{uid}_r8_pearl)" '
                f'stroke="{p["primary"]}" stroke-width="0.9" stroke-opacity="0.62"/>'
                f'<circle cx="{px - rr * 0.30:.2f}" cy="{py - rr * 0.34:.2f}" r="{rr * 0.29:.2f}" '
                f'fill="#FFFFFF"/></g>')
    # 2) same-hue gradient 4-point sparkles at fold apexes / tails
    star_specs = []
    for k, idx in enumerate((i1, i2)):
        fr = frames[idx]
        sr = hw * (0.62 if k == 0 else 0.52)
        sx, sy = _ribbon8_outward(fr, cent, hw * (1.48 if k == 0 else 1.42))
        sx, sy = _clamp(sx, sy, sr * 1.45 + 6.0)
        star_specs.append((sx, sy, sr, "r8_starA" if k == 0 else "r8_starB"))
    for tt, sz, gid in ((0.105, 0.38, "r8_starB"), (0.895, 0.34, "r8_starA")):
        fr = _ribbon8_frame_at_t(frames, tt)
        sr = hw * sz
        sx, sy = _ribbon8_outward(fr, cent, hw * 1.45)
        sx, sy = _clamp(sx, sy, sr * 1.45 + 6.0)
        star_specs.append((sx, sy, sr, gid))
    for sx, sy, sr, gid in star_specs:
        back.append(
            f'<g data-companion="sparkle" data-sparkle-grad="{gid}">'
            f'<circle cx="{sx:.2f}" cy="{sy:.2f}" r="{sr * 1.85:.2f}" fill="url(#{uid}_r8_glow)" '
            f'filter="url(#{uid}_rs_soft)" opacity="0.72"/>'
            f'<path d="{_star4(sx, sy, sr)}" fill="url(#{uid}_{gid})" data-deco="star" '
            f'opacity="0.98"/></g>')
    # 3) soft-focus petals/hearts drifting in the concave arcs
    petal_specs = [
        (0.155, 1.68, 0.36, -24, 0.80, "heart", "back"),
        (0.285, 1.56, 0.29, 18, 0.70, "heart", "back"),
        (0.545, 1.68, 0.31, 32, 0.66, "heart", "front"),
        (0.705, 1.58, 0.33, -16, 0.74, "heart", "back"),
        (0.845, 1.62, 0.28, 22, 0.72, "heart", "front"),
        (0.945, 1.48, 0.24, -28, 0.76, "heart", "back"),
    ]
    for tt, dist, sz, rot, op, _kind, lay in petal_specs:
        fr = _ribbon8_frame_at_t(frames, tt)
        px, py = _ribbon8_outward(fr, cent, hw * dist)
        px, py = _clamp(px, py, hw * sz * 1.5 + 8.0)
        html = (f'<g data-companion="petal" data-petal-kind="heart" opacity="{op:.2f}" '
                f'fill="url(#{uid}_r8_petal)" filter="url(#{uid}_r8_petal_soft)">'
                f'{_ribbon8_heart_path(px, py, hw * sz, rot)}</g>')
        (back if lay == "back" else front).append(html)
    # 4) tiny crystal glints along the same flow line
    for i, tt in enumerate((0.075, 0.215, 0.36, 0.50, 0.62, 0.78, 0.92)):
        fr = _ribbon8_frame_at_t(frames, tt)
        gx, gy = _ribbon8_outward(fr, cent, hw * (1.25 + 0.08 * (i % 3)))
        gx, gy = _clamp(gx, gy, 8.0)
        back.append(f'<g data-companion="glint"><circle cx="{gx:.2f}" cy="{gy:.2f}" '
                    f'r="{max(1.6, hw * 0.065):.2f}" fill="#FFFFFF" stroke="{edge}" '
                    f'stroke-width="0.8" stroke-opacity="0.35"/></g>')
    return "".join(back), "".join(front)


def build_flowing_ribbon(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "",
                         controls: Optional[List[tuple]] = None, layer: str = "both",
                         split_t: float = 0.42, bow_t: float = 0.16, seed: int = 7,
                         variant: str = "s_fold") -> str:
    """V8 graceful S-fold / hairpin satin ribbon (rounded turns, no X pinch)."""
    p = dict(palette)
    p.setdefault("highlight", p.get("cream", "#FFFFFF"))
    p.setdefault("deep", p.get("shadow", p.get("ink", _mix_hex(p.get("primary", "#FF5C86"), "#000000", 0.5))))
    p.setdefault("shadow", p.get("ink", _mix_hex(p.get("primary", "#FF5C86"), "#000000", 0.6)))
    p.setdefault("cream", p.get("highlight", "#FFFFFF"))
    p.setdefault("ink", p.get("bg", "#331122"))
    p.setdefault("leaf", p.get("secondary", "#4E9F5B"))
    p.setdefault("secondary", p.get("primary", "#FF8FA8"))
    lay = str(layer).lower()
    if lay not in ("back", "front", "both"):
        lay = "both"
    pose_key = variant if variant in RIBBON8_POSES else "s_fold"
    pts = controls
    if not pts or len(pts) < 2:
        pts = [(x * width, y * height) for x, y in RIBBON8_POSES[pose_key]]
    else:
        pts = [(float(x), float(y)) for x, y in pts]
        if all(0.0 <= x <= 1.5 and 0.0 <= y <= 1.5 for x, y in pts) and \
                max(max(x for x, _ in pts), max(y for _, y in pts)) <= 1.0:
            pts = [(x * width, y * height) for x, y in pts]
        pose_key = "custom"
    split_req = min(max(float(split_t), 0.18), 0.62)
    hw8 = min(width, height) * 0.066
    geom = _ribbon8_geometry(pts, width, height, split_req, hw8)
    frames = geom["frames"]
    i1, i2 = geom["i1"], geom["i2"]
    t1, t2 = geom["fold_t"]

    def _mk(key: str, fr: list, face: str, layr: str, ns: bool, ne: bool,
            fs_: bool, fe_: bool, kind: str) -> dict:
        return {"key": key, "frames": fr, "face": face, "layer": layr,
                "notch_start": ns, "notch_end": ne, "fold_start": fs_, "fold_end": fe_,
                "mean_z": sum(x["z"] for x in fr) / max(1, len(fr)), "kind": kind}

    spans = [
        _mk("front0", frames[:i1 + 1], "front", "back", True, False, False, True, "far-sweep"),
        _mk("back1", frames[i1:i2 + 1], "back", "front", False, False, True, True, "foreground-return"),
        _mk("front2", frames[i2:], "front", "back", False, True, True, False, "near-sweep"),
    ]
    segments = [s for s in spans if lay in ("both", s["layer"])]
    defs_svg = _ribbon8_defs(p, width, height, uid, hw8, spans, geom)
    comp_back, comp_front = _ribbon8_companions(p, width, height, uid, geom)
    # bow attached along the flow
    bow_t_c = min(max(float(bow_t), 0.02), 0.98)
    bf = _ribbon8_frame_at_t(frames, bow_t_c)
    bp = _ribbon8_frame_at_t(frames, max(0.0, bow_t_c - 0.025))
    bn = _ribbon8_frame_at_t(frames, min(1.0, bow_t_c + 0.025))
    bow_angle = math.degrees(math.atan2(bn["py"] - bp["py"], bn["px"] - bp["px"]))
    bow_size = min(width, height) * 0.235
    bow = _bow_svg(bf["px"], bf["py"], bow_size, bow_angle, p, uid=f"{uid}_bow")
    bow_span_key = None
    for s in spans:
        if s["frames"][0]["t"] <= bow_t_c <= s["frames"][-1]["t"]:
            bow_span_key = s["key"]
            break
    back_children = comp_back + "".join(_ribbon8_span_svg(p, width, height, uid, s, hw8)
                                         for s in segments if s["layer"] == "back")
    cast = []
    for s in segments:
        if s["layer"] != "front":
            continue
        bd = _ribbon3d_band_d(s["frames"], -1.0, 1.0, notch_start=s["notch_start"], notch_end=s["notch_end"])
        cast.append(
            f'<g filter="url(#{uid}_rs_shadow)">'
            f'<path d="{bd}" transform="translate({min(width, height) * 0.008:.2f},'
            f'{min(width, height) * 0.036:.2f})" fill="{p["shadow"]}" opacity="0.44"/>'
            f'<path d="{bd}" transform="translate({-min(width, height) * 0.006:.2f},'
            f'{min(width, height) * 0.012:.2f})" fill="{p.get("glow", p["highlight"])}" opacity="0.18"/></g>')
    fold_caps = (_ribbon8_fold_cap_svg(p, uid, frames, i1, 0, hw8, "back") +
                 _ribbon8_fold_cap_svg(p, uid, frames, i2, 1, hw8, "front"))
    front_children = ("".join(cast)
                      + "".join(_ribbon8_span_svg(p, width, height, uid, s, hw8)
                                for s in segments if s["layer"] == "front")
                      + fold_caps + comp_front)
    bow_layer = next((s["layer"] for s in spans if s["key"] == bow_span_key), None)
    if bow_layer == "back" and any(s["layer"] == "back" for s in segments):
        back_children += bow
    elif bow_layer == "front" and any(s["layer"] == "front" for s in segments):
        front_children += bow
    elif segments:
        if segments[-1]["layer"] == "back":
            back_children += bow
        else:
            front_children += bow
    else:
        back_children += bow
    if lay == "back":
        body = f'<g id="{uid}_back_layer" data-layer="back_layer">{back_children}</g>'
    elif lay == "front":
        body = (f'<g id="{uid}_front_layer" data-layer="front_layer" data-occlusion="front">'
                f'{front_children}</g>')
    else:
        body = (f'<g id="{uid}_back_layer" data-layer="back_layer">{back_children}</g>'
                f'<!-- character/subject group can be inserted between back_layer and front_layer -->'
                f'<g id="{uid}_front_layer" data-layer="front_layer" data-occlusion="front">'
                f'{front_children}</g>')
    ctrl_attr = ";".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    depth_order = ";".join(f"{s['key']}:{s['mean_z']:.2f}"
                           for s in sorted(spans, key=lambda q: q["mean_z"], reverse=True))
    zs = [f["z"] for f in frames]
    fw = geom["fold_width_ratio"]
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'data-kind="ornament" data-ornament="flowing_ribbon" data-layer="{html.escape(lay, quote=True)}" '
        f'data-ribbon-style="frenet-normal-offset" data-ribbon-craft="v6-3d-twist-perspective" '
        f'data-ribbon-engine="v8-graceful-s-fold-hairpin" data-ribbon-variant="{html.escape(pose_key, quote=True)}" '
        f'data-ribbon-craft-v8="sweep-s-fold-hairpin-ribbon" data-no-pinch="true" '
        f'data-hairpin-stations="{t1:.3f};{t2:.3f}" data-fold-stations="0.24;0.58;0.82" '
        f'data-fold-width-ratio="{fw[0]:.3f};{fw[1]:.3f}" '
        f'data-min-fold-width-ratio="{geom["min_fold_width_ratio"]:.3f}" '
        f'data-width-profile="perspective-0.80-1.10_twist-pinch-0.34" '
        f'data-width-profile-v8="broad-{geom["width_ratio_min"]:.2f}-{geom["width_ratio_max"]:.2f}_'
        f'fold-min-{geom["min_fold_width_ratio"]:.2f}" data-face-flips="2" '
        f'data-perspective="f=1.00;d=2.15;z-amp=0.36;z-range={min(zs):.2f}..{max(zs):.2f}" '
        f'data-depth-order="{depth_order}" data-freehand="v8-pressure-ridge" '
        f'data-companions="pearl-chain;sparkle;petal;glint" '
        f'data-split-t="{split_req:.3f}" data-bow-t="{bow_t:.3f}" '
        f'data-controls="{html.escape(ctrl_attr, quote=True)}" data-seed="{seed}" '
        f'data-label="{html.escape(label, quote=True)}">'
        f'<title>Flowing Ribbon (V8 graceful S-fold hairpin satin + companions)</title>'
        f'<defs>{defs_svg}</defs>'
        f'{body}</svg>'
    )


def freehand_streamer(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "",
                      variant: str = "", seed: int = 7) -> str:
    """V7 perfect-freehand showcase: pressure-variable luminous streamers + star heads."""
    p = dict(palette)
    p.setdefault("highlight", p.get("cream", "#FFFFFF"))
    p.setdefault("deep", p.get("shadow", p.get("ink", "#5A1230")))
    h1, h2 = _mix_hex(p["primary"], p.get("highlight", "#FFFFFF"), 0.45), _mix_hex(p["accent"], "#FFFFFF", 0.4)
    defs = [
        f'<filter id="{uid}_fs_glow" x="-30%" y="-60%" width="160%" height="220%">'
        f'<feGaussianBlur stdDeviation="6.4"/></filter>',
        f'<filter id="{uid}_fs_soft" x="-30%" y="-60%" width="160%" height="220%">'
        f'<feGaussianBlur stdDeviation="3.2"/></filter>',
    ]
    w, h = float(width), float(height)
    paths = [
        ([(w * 0.06, h * 0.66), (w * 0.24, h * 0.34), (w * 0.46, h * 0.44), (w * 0.62, h * 0.24),
          (w * 0.84, h * 0.30), (w * 0.95, h * 0.46)], h * 0.085, p["primary"], h1, "primary"),
        ([(w * 0.08, h * 0.80), (w * 0.28, h * 0.62), (w * 0.50, h * 0.74), (w * 0.72, h * 0.56),
          (w * 0.92, h * 0.64)], h * 0.060, p["accent"], h2, "accent"),
        ([(w * 0.14, h * 0.30), (w * 0.34, h * 0.52), (w * 0.56, h * 0.34), (w * 0.78, h * 0.50),
          (w * 0.90, h * 0.40)], h * 0.044, p.get("leaf", p["secondary"]), p["highlight"], "leaf"),
    ]
    body = []
    for i, (pts, sz, col, col2, nm) in enumerate(paths):
        d = freehand_svg_path(pts, size=sz, thinning=0.80, smoothing=0.6, streamline=0.3,
                              taper=(0.22, 0.42))
        defs.append(
            f'<linearGradient id="{uid}_fs_fill{i}" gradientUnits="userSpaceOnUse" '
            f'x1="{pts[0][0]:.1f}" y1="{pts[0][1]:.1f}" x2="{pts[-1][0]:.1f}" y2="{pts[-1][1]:.1f}">'
            f'<stop offset="0" stop-color="{col}" stop-opacity="0.15"/>'
            f'<stop offset="0.28" stop-color="{col}" stop-opacity="0.95"/>'
            f'<stop offset="0.62" stop-color="{col2}" stop-opacity="0.92"/>'
            f'<stop offset="1" stop-color="{col2}" stop-opacity="0.10"/></linearGradient>')
        if d:
            body.append(f'<g data-streamer="{nm}" data-freehand="v7-perfect-freehand">'
                        f'<path d="{d}" fill="{col}" opacity="0.45" filter="url(#{uid}_fs_glow)"/>'
                        f'<path d="{d}" fill="url(#{uid}_fs_fill{i})"/>'
                        f'<path d="{d}" fill="#FFFFFF" opacity="0.16"/></g>')
        # head sparkle
        hx, hy = pts[0] if i % 2 == 0 else pts[-1]
        body.append(f'<path d="{_star4(hx + (h * 0.04 if i % 2 == 0 else -h * 0.04), hy, h * 0.045)}" '
                    f'fill="url(#{uid}_fs_fill{i})" opacity="0.95"/>')
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'data-kind="ornament" data-ornament="freehand_streamer" data-craft="v7-perfect-freehand" '
        f'data-seed="{seed}" data-label="{html.escape(label, quote=True)}">'
        f'<title>Freehand Streamer (perfect-freehand pressure)</title>'
        f'<defs>{"".join(defs)}</defs><g data-ab-id="{uid}_streamers">{"".join(body)}</g></svg>'
    )


def build_silk_bow_svg(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "",
                       variant: str = "pleated", seed: int = 7) -> str:
    """Standalone symmetrical pleated satin bow linked to the PCCS palette."""
    p = _ext_palette("pccs_cherry_tea", palette)
    p.update({k: v for k, v in palette.items() if isinstance(v, str) and v})
    p.setdefault("glow", p.get("highlight", "#FFFFFF"))
    p.setdefault("outline", p.get("line", p.get("deep", p.get("accent", "#E83A62"))))
    size = min(width * 0.76, height * 0.94)
    cx, cy = width * 0.5, height * (0.48 if not label else 0.45)
    rng = random.Random(seed)
    extras = []
    accents = [p.get("gold", "#F4C56B"), p.get("highlight", "#FFFFFF"), p.get("accent", "#E8315B"),
               p.get("secondary", "#FFD6E1"), p.get("glow", "#FFFFFF")]
    ex_defs = [
        f'<filter id="{uid}_ex_glow" x="-120%" y="-120%" width="340%" height="340%">'
        f'<feGaussianBlur stdDeviation="3.0"/></filter>',
        f'<radialGradient id="{uid}_ex_pearl" cx="34%" cy="28%" r="78%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.42" stop-color="{p.get("highlight", "#FFFFFF")}"/>'
        f'<stop offset="0.80" stop-color="{p.get("secondary", "#FFD6E1")}"/>'
        f'<stop offset="1" stop-color="{p.get("accent", "#E8315B")}"/></radialGradient>',
    ]
    for _gi, _gc in enumerate(accents):
        ex_defs.append(
            f'<radialGradient id="{uid}_ex_star{_gi}" cx="38%" cy="32%" r="76%">'
            f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.46" stop-color="{_gc}"/>'
            f'<stop offset="1" stop-color="{p.get("accent", "#E8315B")}"/></radialGradient>')
    for i in range(8):
        ang = 2.0 * math.pi * (i / 8.0) + 0.18
        rx, ry = width * (0.33 + 0.04 * (i % 2)), height * (0.32 + 0.03 * (i % 3))
        sx, sy = cx + math.cos(ang) * rx, cy + math.sin(ang) * ry * 0.82
        if i % 3 == 0:
            r = max(4.0, size * (0.035 + 0.008 * (i % 2)))
            gc = accents[i % len(accents)]
            extras.append(
                f'<g data-deco-group="sparkle">'
                f'<circle cx="{sx + 1.0:.1f}" cy="{sy + 1.4:.1f}" r="{r * 0.86:.1f}" fill="{gc}" '
                f'opacity="0.42" filter="url(#{uid}_ex_glow)"/>'
                f'<path d="{_star4(sx, sy, r)}" fill="url(#{uid}_ex_star{i % len(accents)})" '
                f'stroke="{_darken_same_hue(gc, 0.22)}" stroke-width="0.75" stroke-opacity="0.45" '
                f'opacity="0.95" data-deco="star"/>'
                f'<circle cx="{sx - r * 0.22:.1f}" cy="{sy - r * 0.24:.1f}" r="{max(1.1, r * 0.15):.1f}" '
                f'fill="#FFFFFF" data-crystal="true"/></g>')
        else:
            r = max(2.6, size * (0.017 + rng.uniform(0.0, 0.008)))
            pc = p.get("secondary", "#FFD6E1")
            extras.append(
                f'<g data-deco-group="sparkle">'
                f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{r * 1.25:.1f}" fill="{p.get("primary", pc)}" '
                f'opacity="0.34" filter="url(#{uid}_ex_glow)"/>'
                f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{r:.1f}" fill="url(#{uid}_ex_pearl)" '
                f'stroke="{_darken_same_hue(p.get("accent", pc), 0.22)}" stroke-width="0.65" '
                f'stroke-opacity="0.45" opacity="0.92" data-deco="pearl"/>'
                f'<circle cx="{sx - r * 0.3:.1f}" cy="{sy - r * 0.32:.1f}" r="{r * 0.32:.1f}" '
                f'fill="#FFFFFF" opacity="0.90" data-crystal="true"/></g>')
    label_svg = ""
    if label:
        ly = height * 0.90
        fam = "'Noto Sans SC','Microsoft YaHei',Arial,sans-serif"
        label_svg = (f'<rect x="{width * 0.5 - min(width * 0.30, 220):.1f}" y="{ly - height * 0.055:.1f}" '
                     f'width="{min(width * 0.60, 440):.1f}" height="{height * 0.095:.1f}" '
                     f'rx="{height * 0.048:.1f}" fill="{p.get("cream", "#FFFFFF")}" '
                     f'stroke="{p.get("accent", "#E8315B")}" stroke-width="2.2"/>'
                     f'<text x="{width * 0.5:.1f}" y="{ly + height * 0.012:.1f}" text-anchor="middle" '
                     f'font-family="{fam}" font-size="{max(13.0, min(22.0, height * 0.055)):.1f}" '
                     f'font-weight="700" letter-spacing="2.4" fill="{p.get("ink", "#7A2146")}">'
                     f'{html.escape(label)}</text>')
    v = str(variant or "pleated").strip().lower()
    if v in ("small", "mini", "compact"):
        v = "mini"
    else:
        v = "pleated"
    glow_col = p.get("glow", "#FFFFFF")
    glow_defs = (f'<defs><radialGradient id="{uid}_glowrad" cx="50%" cy="50%" r="55%">'
                 f'<stop offset="0" stop-color="{glow_col}" stop-opacity="0.58"/>'
                 f'<stop offset="0.55" stop-color="{glow_col}" stop-opacity="0.20"/>'
                 f'<stop offset="1" stop-color="{glow_col}" stop-opacity="0"/></radialGradient>'
                 + "".join(ex_defs) + '</defs>')
    body = (f'{glow_defs}<g data-ab-id="{uid}_bow_glow"><ellipse cx="{cx:.1f}" cy="{cy:.1f}" '
            f'rx="{size * 0.64:.1f}" ry="{size * 0.44:.1f}" fill="url(#{uid}_glowrad)"/></g>'
            f'<g data-ab-id="{uid}_bow_accents">{"".join(extras)}</g>'
            f'{_bow_svg(cx, cy, size, 0.0, p, uid=f"{uid}_silkbow")}{label_svg}')
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'data-kind="ornament" data-ornament="silk_bow_svg" data-variant="{v}" data-seed="{seed}" '
        f'data-bow-style="pleated-double-loop-satin" data-stitch="silk-highlight-plain">'
        f'<title>Silk Bow SVG (pleated satin)</title>{body}</svg>'
    )


def _rounded_rect_samples(x0: float, y0: float, x1: float, y1: float, r: float, step: float = 6.0) -> List[tuple]:
    """Sample a rounded-rect perimeter clockwise with outward normals -> [(x,y,nx,ny,u)]."""
    r = max(0.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    segs: List[tuple] = []  # (kind/params)

    def line(a, b, n):
        ln = math.hypot(b[0] - a[0], b[1] - a[1])
        cnt = max(1, int(round(ln / step)))
        for k in range(cnt):
            u = k / cnt
            segs.append((a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, n[0], n[1]))

    def arc(cx, cy, ang0, ang1):
        ln = abs(ang1 - ang0) * r
        cnt = max(1, int(round(ln / step)))
        for k in range(cnt):
            a = ang0 + (ang1 - ang0) * k / cnt
            nx, ny = math.cos(a), math.sin(a)
            segs.append((cx + nx * r, cy + ny * r, nx, ny))

    line((x0 + r, y0), (x1 - r, y0), (0, -1))
    arc(x1 - r, y0 + r, -math.pi / 2, 0)
    line((x1, y0 + r), (x1, y1 - r), (1, 0))
    arc(x1 - r, y1 - r, 0, math.pi / 2)
    line((x1 - r, y1), (x0 + r, y1), (0, 1))
    arc(x0 + r, y1 - r, math.pi / 2, math.pi)
    line((x0, y1 - r), (x0, y0 + r), (-1, 0))
    arc(x0 + r, y0 + r, math.pi, math.pi * 1.5)
    dist = [0.0]
    for i in range(1, len(segs)):
        dist.append(dist[-1] + math.hypot(segs[i][0] - segs[i - 1][0], segs[i][1] - segs[i - 1][1]))
    total = dist[-1] + math.hypot(segs[0][0] - segs[-1][0], segs[0][1] - segs[-1][1])
    total = total or 1.0
    return [(s[0], s[1], s[2], s[3], d / total) for s, d in zip(segs, dist)]


def _closed_poly(pts: List[tuple]) -> str:
    if not pts:
        return ""
    return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z"


def _lace_rosette(cx: float, cy: float, r: float, p: Dict[str, str], uid: str, idx: int) -> str:
    """V5 gradient lace rosette: soft glow + gradient petals/core/pearl + crystal dot."""
    petals = []
    for k in range(8):
        ang = 360.0 * k / 8.0
        petals.append(
            f'<ellipse cx="{cx:.1f}" cy="{cy - r * 0.56:.1f}" rx="{r * 0.25:.1f}" ry="{r * 0.48:.1f}" '
            f'transform="rotate({ang:.1f} {cx:.1f} {cy:.1f})" fill="url(#{uid}_petal)" '
            f'stroke="{_darken_same_hue(p["primary"], 0.22)}" stroke-width="0.7" stroke-opacity="0.45" '
            f'opacity="0.96" data-deco="petal"/>')
    return (f'<g data-ab-id="{uid}_rosette_{idx}">'
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 1.26:.1f}" fill="{p["accent"]}" opacity="0.38" '
            f'filter="url(#{uid}_lace_glow)"/>'
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 1.08:.1f}" fill="url(#{uid}_rosette_rim)" '
            f'stroke="{_darken_same_hue(p["secondary"], 0.22)}" stroke-width="0.75" stroke-opacity="0.45" '
            f'data-deco="rosette-core"/>'
            + "".join(petals) +
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.36:.1f}" fill="url(#{uid}_core)" '
            f'stroke="{_darken_same_hue(p["accent"], 0.22)}" stroke-width="0.65" stroke-opacity="0.45" '
            f'data-deco="pearl"/>'
            f'<circle cx="{cx - r * 0.11:.1f}" cy="{cy - r * 0.13:.1f}" r="{max(1.0, r * 0.12):.1f}" '
            f'fill="#FFFFFF" data-crystal="true"/>'
            f'<path d="{_star4(cx, cy, r * 0.44)}" fill="url(#{uid}_star)" opacity="0.94" '
            f'data-deco="star"/></g>')


def build_lace_scallop_frame(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "",
                             variant: str = "lace", seed: int = 7) -> str:
    p = dict(palette)
    p.setdefault("cream", p.get("highlight", "#FFF8F0"))
    p.setdefault("deep", p.get("shadow", p.get("ink", "#8E1B32")))
    p.setdefault("shadow", p.get("ink", "#5A1230"))
    p.setdefault("ink", p.get("bg", "#4A1420"))
    v = str(variant or label or "lace").strip().lower()
    if v in ("stamp", "ticket", "postage"):
        v = "stamp"
    elif v in ("sticker", "white", "white_border"):
        v = "sticker"
    else:
        v = "lace"
    m = min(width, height) * 0.065
    x0, y0, x1, y1 = m, m, width - m, height - m
    bw = min(width, height) * 0.082
    defs: List[str] = []
    layers: List[str] = []
    # V5 iron law 4: shared gradient + soft glow defs for lace deco
    defs.extend([
        f'<filter id="{uid}_lace_glow" x="-90%" y="-90%" width="280%" height="280%">'
        f'<feGaussianBlur stdDeviation="3.2"/></filter>',
        f'<linearGradient id="{uid}_lace_bandgrad" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.42" stop-color="{p["cream"]}"/>'
        f'<stop offset="1" stop-color="{p["secondary"]}"/></linearGradient>',
        f'<radialGradient id="{uid}_petal" cx="40%" cy="26%" r="80%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.46" stop-color="{p["secondary"]}"/>'
        f'<stop offset="1" stop-color="{p["primary"]}"/></radialGradient>',
        f'<radialGradient id="{uid}_core" cx="36%" cy="30%" r="76%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.44" stop-color="{p["highlight"]}"/>'
        f'<stop offset="0.80" stop-color="{p["primary"]}"/><stop offset="1" stop-color="{p["accent"]}"/>'
        f'</radialGradient>',
        f'<radialGradient id="{uid}_star" cx="38%" cy="32%" r="76%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.46" stop-color="{p["highlight"]}"/>'
        f'<stop offset="1" stop-color="{p["accent"]}"/></radialGradient>',
        f'<radialGradient id="{uid}_pearl" cx="34%" cy="28%" r="78%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.42" stop-color="{p["highlight"]}"/>'
        f'<stop offset="0.80" stop-color="{p["secondary"]}"/><stop offset="1" stop-color="{p["accent"]}"/>'
        f'</radialGradient>',
        f'<linearGradient id="{uid}_rosette_rim" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="{p["cream"]}"/><stop offset="0.55" stop-color="{p["highlight"]}"/>'
        f'<stop offset="1" stop-color="{p["secondary"]}"/></linearGradient>',
    ])
    if v == "lace":
        r = bw * 1.05
        step = max(4.5, min(width, height) * 0.008)
        base = _rounded_rect_samples(x0, y0, x1, y1, r, step)
        perim = sum(math.hypot(base[i][0] - base[i - 1][0], base[i][1] - base[i - 1][1]) for i in range(len(base)))
        bump = bw * 0.62
        n_scallops = max(8, int(round(perim / (bump * 3.3))))
        outer = [(bx + nx * (bump * abs(math.sin(math.pi * u * n_scallops)) ** 0.85 + bw * 0.05),
                  by + ny * (bump * abs(math.sin(math.pi * u * n_scallops)) ** 0.85 + bw * 0.05))
                 for bx, by, nx, ny, u in base]
        inner = [(bx - nx * bw, by - ny * bw) for bx, by, nx, ny, u in base]
        outer_d = _closed_poly(outer)
        inner_d = _closed_poly(list(reversed(inner)))
        band_d = outer_d + inner_d
        # eyelet holes on the band midline (real transparency via mask)
        eyelets = []
        hole_r = bw * 0.165
        every = max(2, int(round(bump * 2.15 / step)))
        for i in range(0, len(base), every):
            bx, by, nx, ny, u = base[i]
            ex, ey = bx - nx * bw * 0.48, by - ny * bw * 0.48
            eyelets.append(f'<circle cx="{ex:.2f}" cy="{ey:.2f}" r="{hole_r:.2f}"/>')
        # small picot beads on each scallop tip
        beads = []
        for k in range(n_scallops):
            target = (k + 0.5) / n_scallops
            q = min(base, key=lambda s: abs((s[4] + 0.5) % 1.0 - (target % 1.0)) if False else abs(s[4] - target))
            bx, by, nx, ny, u = min(base, key=lambda s: abs(s[4] - target))
            beads.append(f'<circle cx="{bx + nx * (bump * 1.06 + bw * 0.05):.2f}" '
                         f'cy="{by + ny * (bump * 1.06 + bw * 0.05):.2f}" r="{bw * 0.13:.2f}" '
                         f'fill="{p["accent"]}" opacity="0.34" filter="url(#{uid}_lace_glow)"/>'
                         f'<circle cx="{bx + nx * (bump * 1.06 + bw * 0.05):.2f}" '
                         f'cy="{by + ny * (bump * 1.06 + bw * 0.05):.2f}" r="{bw * 0.085:.2f}" '
                         f'fill="url(#{uid}_pearl)" stroke="{_darken_same_hue(p["accent"], 0.22)}" '
                         f'stroke-width="0.65" stroke-opacity="0.45" opacity="0.95" data-deco="pearl"/>'
                         f'<circle cx="{bx + nx * (bump * 1.06 + bw * 0.05) - bw * 0.026:.2f}" '
                         f'cy="{by + ny * (bump * 1.06 + bw * 0.05) - bw * 0.030:.2f}" '
                         f'r="{max(0.8, bw * 0.026):.2f}" fill="#FFFFFF" data-crystal="true"/>')
        defs.append(f'<mask id="{uid}_mask" maskUnits="userSpaceOnUse" x="0" y="0" width="{width}" height="{height}">'
                    f'<rect x="0" y="0" width="{width}" height="{height}" fill="#000000"/>'
                    f'<path d="{band_d}" fill-rule="evenodd" fill="#FFFFFF"/>'
                    + "".join(eyelets + [e.replace("<circle ", '<circle fill="#000000" ') for e in eyelets]) +
                    f'</mask>')
        layers.append(f'<g data-ab-id="{uid}_lace_shadow" transform="translate(0,{max(2.0, bw * 0.10):.1f})" opacity="0.18">'
                      f'<path d="{band_d}" fill-rule="evenodd" fill="{p["shadow"]}"/></g>')
        layers.append(f'<g data-ab-id="{uid}_lace_band" mask="url(#{uid}_mask)">'
                      f'<rect x="0" y="0" width="{width}" height="{height}" fill="url(#{uid}_lace_bandgrad)"/></g>')
        # fine edge definition on scalloped outer contour + eyelet rims
        layers.append(f'<g data-ab-id="{uid}_lace_eyelet" fill="none">'
                      f'<path d="{outer_d}" fill="none" stroke="{p["primary"]}" stroke-width="{max(1.2, bw * 0.045):.2f}" opacity="0.85"/>'
                      + "".join(f'<circle cx="{e.split(chr(34))[1]}" cy="{e.split(chr(34))[3]}" r="{hole_r + max(1.0, bw * 0.03):.2f}" '
                                f'stroke="{p["accent"]}" stroke-width="1" opacity="0.5"/>' for e in eyelets)
                      + "".join(beads) + '</g>')
        inset = bw * 1.34
        layers.append(f'<g data-ab-id="{uid}_lace_inner" fill="none">'
                      f'<rect x="{x0 + inset:.1f}" y="{y0 + inset:.1f}" width="{x1 - x0 - inset * 2:.1f}" '
                      f'height="{y1 - y0 - inset * 2:.1f}" rx="{r * 0.55:.1f}" '
                      f'stroke="{p["accent"]}" stroke-width="{max(1.4, bw * 0.05):.2f}" opacity="0.55"/>'
                      f'<rect x="{x0 + inset + max(3.0, bw * 0.10):.1f}" y="{y0 + inset + max(3.0, bw * 0.10):.1f}" '
                      f'width="{x1 - x0 - (inset + max(3.0, bw * 0.10)) * 2:.1f}" '
                      f'height="{y1 - y0 - (inset + max(3.0, bw * 0.10)) * 2:.1f}" rx="{r * 0.45:.1f}" '
                      f'stroke="{p["accent"]}" stroke-width="{max(1.2, bw * 0.036):.2f}" stroke-dasharray="3 7"/>'
                      f'</g>')
        # second inner scallop picot ring (delicate laser-cut lace layer)
        inset2 = inset + bw * 0.38
        base2 = _rounded_rect_samples(x0 + inset2, y0 + inset2, x1 - inset2, y1 - inset2, r * 0.5, step)
        perim2 = sum(math.hypot(base2[i][0] - base2[i - 1][0], base2[i][1] - base2[i - 1][1])
                     for i in range(len(base2)))
        n2 = max(10, int(round(perim2 / max(bw * 1.55, 8.0))))
        bump2 = bw * 0.19
        wav2 = [(bx + nx * bump2 * (0.5 + 0.5 * math.cos(2 * math.pi * u * n2)),
                 by + ny * bump2 * (0.5 + 0.5 * math.cos(2 * math.pi * u * n2)))
                for bx, by, nx, ny, u in base2]
        layers.append(f'<g data-ab-id="{uid}_lace_inner_picot" fill="none">'
                      f'<path d="{_closed_poly(wav2)}" stroke="{p["primary"]}" '
                      f'stroke-width="{max(1.0, bw * 0.030):.2f}" opacity="0.58"/>'
                      + "".join(
                          f'<circle cx="{bang[0]:.2f}" cy="{bang[1]:.2f}" r="{max(1.0, bw * 0.045):.2f}" '
                          f'fill="url(#{uid}_pearl)" stroke="{_darken_same_hue(p["accent"], 0.22)}" '
                          f'stroke-width="0.6" stroke-opacity="0.45" opacity="0.86" data-deco="pearl"/>'
                          for _, bang in zip(range(0, len(wav2), max(1, len(wav2) // max(n2 * 3, 12))),
                                             wav2[::max(1, len(wav2) // max(n2 * 3, 12))]))
                      + '</g>')
        rr = bw * 0.46
        cins = inset + rr * 0.9
        rosettes = [_lace_rosette(x0 + cins, y0 + cins, rr, p, uid, 0),
                    _lace_rosette(x1 - cins, y0 + cins, rr, p, uid, 1),
                    _lace_rosette(x0 + cins, y1 - cins, rr, p, uid, 2),
                    _lace_rosette(x1 - cins, y1 - cins, rr, p, uid, 3)]
        layers.append(f'<g data-ab-id="{uid}_lace_rosettes">{"".join(rosettes)}</g>')
    elif v == "stamp":
        bite = bw * 0.46
        step = bite * 2.15
        defs.append(f'<mask id="{uid}_stamp_mask"><rect width="{width}" height="{height}" fill="#FFFFFF"/>')
        for k in range(int(width / step) + 2):
            xx = k * step
            for yy in (y0, y1):
                defs[-1] += f'<circle cx="{xx:.1f}" cy="{yy:.1f}" r="{bite:.1f}" fill="#000000"/>'
        for k in range(int(height / step) + 2):
            yy = k * step
            for xx in (x0, x1):
                defs[-1] += f'<circle cx="{xx:.1f}" cy="{yy:.1f}" r="{bite:.1f}" fill="#000000"/>'
        defs[-1] += "</mask>"
        layers.append(f'<g data-ab-id="{uid}_stamp_shadow" transform="translate(0,4)" opacity="0.16">'
                      f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" rx="3" fill="{p["shadow"]}"/></g>')
        layers.append(f'<g data-ab-id="{uid}_stamp_band" mask="url(#{uid}_stamp_mask)">'
                      f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" rx="3" fill="{p["cream"]}"/>'
                      f'<rect x="{x0 + bw * 0.35:.1f}" y="{y0 + bw * 0.35:.1f}" width="{x1 - x0 - bw * 0.7:.1f}" '
                      f'height="{y1 - y0 - bw * 0.7:.1f}" rx="2" fill="none" stroke="{p["primary"]}" stroke-width="{bw * 0.5:.1f}"/></g>')
        layers.append(f'<g data-ab-id="{uid}_stamp_inner" fill="none">'
                      f'<rect x="{x0 + bw * 1.05:.1f}" y="{y0 + bw * 1.05:.1f}" width="{x1 - x0 - bw * 2.1:.1f}" '
                      f'height="{y1 - y0 - bw * 2.1:.1f}" rx="{bw * 0.2:.1f}" '
                      f'stroke="{p["accent"]}" stroke-width="1.8" stroke-dasharray="6 5" opacity="0.8"/>'
                      f'<rect x="{x0 + bw * 1.34:.1f}" y="{y0 + bw * 1.34:.1f}" width="{x1 - x0 - bw * 2.68:.1f}" '
                      f'height="{y1 - y0 - bw * 2.68:.1f}" rx="{bw * 0.14:.1f}" '
                      f'stroke="{p["primary"]}" stroke-width="1.0" opacity="0.42"/>'
                      + "".join(
                          f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{bw * 0.36:.1f}" fill="{p["accent"]}" '
                          f'opacity="0.36" filter="url(#{uid}_lace_glow)"/>'
                          f'<path d="{_star4(px, py, bw * 0.26)}" fill="url(#{uid}_star)" '
                          f'stroke="{_darken_same_hue(p["accent"], 0.22)}" stroke-width="0.7" '
                          f'stroke-opacity="0.45" data-deco="star"/>'
                          f'<circle cx="{px - bw * 0.06:.1f}" cy="{py - bw * 0.07:.1f}" r="{bw * 0.045:.1f}" '
                          f'fill="#FFFFFF" data-crystal="true"/>'
                          for px, py in ((x0 + bw * 1.5, y0 + bw * 1.5), (x1 - bw * 1.5, y0 + bw * 1.5),
                                         (x0 + bw * 1.5, y1 - bw * 1.5), (x1 - bw * 1.5, y1 - bw * 1.5)))
                      + '</g>')
    else:  # sticker white border
        rr = min(width, height) * 0.085
        inner_w = bw * 0.72
        layers.append(f'<g data-ab-id="{uid}_sticker_shadow" transform="translate(6,9)" opacity="0.22">'
                      f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" '
                      f'rx="{rr:.1f}" fill="none" stroke="{p["shadow"]}" stroke-width="{bw + 4:.1f}"/></g>')
        layers.append(f'<g data-ab-id="{uid}_sticker_white">'
                      f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" '
                      f'rx="{rr:.1f}" fill="none" stroke="#FFFFFF" stroke-width="{bw:.1f}"/>'
                      f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" '
                      f'rx="{rr:.1f}" fill="none" stroke="{p["highlight"]}" stroke-width="{bw * 0.14:.1f}" opacity="0.9"/></g>')
        layers.append(f'<g data-ab-id="{uid}_sticker_inner" fill="none">'
                      f'<rect x="{x0 + inner_w:.1f}" y="{y0 + inner_w:.1f}" width="{x1 - x0 - inner_w * 2:.1f}" '
                      f'height="{y1 - y0 - inner_w * 2:.1f}" rx="{rr * 0.72:.1f}" '
                      f'stroke="{p["accent"]}" stroke-width="2" stroke-dasharray="7 6" opacity="0.7"/></g>')
    label_svg = ""
    if label:
        fam = "'Noto Sans SC','Microsoft YaHei',Arial,sans-serif"
        label_svg = (f'<text x="{width / 2:.1f}" y="{height / 2 + 6:.1f}" text-anchor="middle" '
                     f'font-family="{fam}" font-size="{min(18.0, height * 0.05):.1f}" font-weight="700" '
                     f'letter-spacing="3" fill="{p.get("line", p["accent"])}" opacity="0.9">{html.escape(label)}</text>')
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'data-kind="ornament" data-ornament="lace_scallop_frame" data-variant="{v}" data-seed="{seed}" '
        f'data-lace-style="scallop-eyelet-stitch-rosette">'
        f'<title>Lace Scallop Frame ({v})</title><defs>{"".join(defs)}</defs>{"".join(layers)}{label_svg}</svg>'
    )


def build_gingham_checker_stage(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "",
                                variant: str = "gingham", seed: int = 7) -> str:
    """V4 woven gingham / twill / checker / perspective stage with smooth blurred fade mask."""
    p = _ext_palette("pccs_cherry_tea", palette)
    p.update({k: v for k, v in palette.items() if isinstance(v, str) and v})
    p.setdefault("cream", p.get("highlight", "#FFF8F0"))
    p.setdefault("mid", p.get("primary", "#FF6B9D"))
    v = str(variant or label or "gingham").strip().lower()
    if v in ("checker", "checkerboard", "棋盘"):
        v = "checker"
    elif v in ("dots", "polka", "圆点"):
        v = "dots"
    elif v in ("perspective_grid", "perspective", "grid", "透视"):
        v = "perspective_grid"
    elif v in ("perspective_checker", "perspective-checker", "checker_perspective", "透视棋盘"):
        v = "perspective_checker"
    elif v in ("twill", "twill_gingham", "diagonal_twill", "斜纹"):
        v = "twill"
    else:
        v = "gingham"
    defs: List[str] = []
    unit = min(width, height) * 0.055
    defs.append(f'<clipPath id="{uid}_stage_clip"><rect x="0" y="0" width="{width}" height="{height}" '
                f'rx="{unit:.1f}"/></clipPath>')
    # Smooth edge fade via blurred mask (no hard cut at stage borders)
    blur_r = max(6.0, min(width, height) * 0.035)
    defs.append(f'<filter id="{uid}_mask_blur" x="-20%" y="-20%" width="140%" height="140%">'
                f'<feGaussianBlur stdDeviation="{blur_r:.2f}"/></filter>')

    def _mask(x1="0%", y1="0%", x2="0%", y2="100%", p0=0.10, p1=0.86):
        defs.append(f'<linearGradient id="{uid}_fade" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">'
                    f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0"/>'
                    f'<stop offset="0.20" stop-color="#FFFFFF" stop-opacity="1"/>'
                    f'<stop offset="0.80" stop-color="#FFFFFF" stop-opacity="1"/>'
                    f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient>')
        inset = blur_r * 2.2
        defs.append(f'<mask id="{uid}_mask"><rect x="{inset:.1f}" y="{inset:.1f}" '
                    f'width="{max(1.0, width - inset * 2):.1f}" height="{max(1.0, height - inset * 2):.1f}" '
                    f'fill="url(#{uid}_fade)" filter="url(#{uid}_mask_blur)"/></mask>')
        return f"{uid}_mask"

    if v == "gingham":
        cell = max(14.0, min(width, height) * 0.070)
        defs.append(
            f'<pattern id="{uid}_pat" width="{cell * 2:.2f}" height="{cell * 2:.2f}" patternUnits="userSpaceOnUse">'
            f'<rect width="{cell * 2:.2f}" height="{cell * 2:.2f}" fill="{p["cream"]}"/>'
            f'<rect x="0" y="0" width="{cell:.2f}" height="{cell * 2:.2f}" fill="{p["primary"]}" opacity="0.42"/>'
            f'<rect x="0" y="0" width="{cell * 2:.2f}" height="{cell:.2f}" fill="{p["primary"]}" opacity="0.42"/>'
            # fine woven pinstripe highlight
            f'<rect x="{cell * 0.46:.2f}" y="0" width="{max(1.0, cell * 0.055):.2f}" height="{cell * 2:.2f}" '
            f'fill="#FFFFFF" opacity="0.48"/>'
            f'<rect x="0" y="{cell * 0.46:.2f}" width="{cell * 2:.2f}" height="{max(1.0, cell * 0.055):.2f}" '
            f'fill="#FFFFFF" opacity="0.42"/></pattern>')
        inner = f'<rect width="{width}" height="{height}" fill="url(#{uid}_pat)"/>'
        mask_id = _mask(p0=0.08)
        fade_attr = "north-south-soft"
    elif v == "twill":
        cell = max(12.0, min(width, height) * 0.055)
        defs.append(
            f'<pattern id="{uid}_pat" width="{cell:.2f}" height="{cell:.2f}" patternUnits="userSpaceOnUse" '
            f'patternTransform="rotate(35)">'
            f'<rect width="{cell:.2f}" height="{cell:.2f}" fill="{p["cream"]}"/>'
            f'<rect x="0" y="0" width="{cell * 0.34:.2f}" height="{cell:.2f}" fill="{p["primary"]}" opacity="0.62"/>'
            f'<rect x="{cell * 0.52:.2f}" y="0" width="{cell * 0.14:.2f}" height="{cell:.2f}" '
            f'fill="{p.get("secondary", p["cream"])}" opacity="0.82"/>'
            f'<rect x="{cell * 0.78:.2f}" y="0" width="{max(0.8, cell * 0.04):.2f}" height="{cell:.2f}" '
            f'fill="#FFFFFF" opacity="0.58"/></pattern>')
        inner = f'<rect width="{width}" height="{height}" fill="url(#{uid}_pat)"/>'
        mask_id = _mask(x1="0%", y1="0%", x2="100%", y2="100%", p0=0.06)
        fade_attr = "diagonal-soft-fade"
    elif v == "checker":
        cell = max(16.0, min(width, height) * 0.080)
        defs.append(
            f'<pattern id="{uid}_pat" width="{cell * 2:.2f}" height="{cell * 2:.2f}" patternUnits="userSpaceOnUse">'
            f'<rect width="{cell * 2:.2f}" height="{cell * 2:.2f}" fill="{p["cream"]}"/>'
            f'<rect x="0" y="0" width="{cell:.2f}" height="{cell:.2f}" fill="{p["primary"]}" opacity="0.88"/>'
            f'<rect x="{cell:.2f}" y="{cell:.2f}" width="{cell:.2f}" height="{cell:.2f}" fill="{p["primary"]}" opacity="0.88"/>'
            f'<rect x="{cell:.2f}" y="0" width="{cell:.2f}" height="{cell:.2f}" '
            f'fill="{p.get("secondary", p["cream"])}" opacity="0.86"/>'
            f'<rect x="0" y="{cell:.2f}" width="{cell:.2f}" height="{cell:.2f}" '
            f'fill="{p.get("secondary", p["cream"])}" opacity="0.86"/>'
            f'<circle cx="{cell:.2f}" cy="{cell:.2f}" r="{cell * 0.10:.2f}" fill="{p.get("accent", p["primary"])}" '
            f'opacity="0.55"/></pattern>')
        inner = f'<rect width="{width}" height="{height}" fill="url(#{uid}_pat)"/>'
        mask_id = _mask(p0=0.06)
        fade_attr = "north-south-soft"
    elif v == "dots":
        cell = max(20.0, min(width, height) * 0.095)
        defs.append(
            f'<pattern id="{uid}_pat" width="{cell:.2f}" height="{cell:.2f}" patternUnits="userSpaceOnUse">'
            f'<rect width="{cell:.2f}" height="{cell:.2f}" fill="{p["cream"]}"/>'
            f'<circle cx="{cell * 0.32:.2f}" cy="{cell * 0.32:.2f}" r="{cell * 0.18:.2f}" fill="{p["primary"]}" opacity="0.94"/>'
            f'<circle cx="{cell * 0.32:.2f}" cy="{cell * 0.32:.2f}" r="{cell * 0.075:.2f}" fill="#FFFFFF" opacity="0.55"/>'
            f'<circle cx="{cell * 0.78:.2f}" cy="{cell * 0.74:.2f}" r="{cell * 0.10:.2f}" '
            f'fill="{p.get("secondary", p["primary"])}" opacity="0.95"/>'
            f'<circle cx="{cell * 0.74:.2f}" cy="{cell * 0.12:.2f}" r="{cell * 0.04:.2f}" '
            f'fill="{p.get("accent", p["primary"])}" opacity="0.8"/></pattern>')
        inner = f'<rect width="{width}" height="{height}" fill="url(#{uid}_pat)"/>'
        mask_id = _mask(p0=0.07)
        fade_attr = "north-south-soft"
    elif v == "perspective_checker":
        cell = max(16.0, min(width, height) * 0.070)
        defs.append(
            f'<pattern id="{uid}_pat" width="{cell * 2:.2f}" height="{cell * 2:.2f}" patternUnits="userSpaceOnUse">'
            f'<rect width="{cell * 2:.2f}" height="{cell * 2:.2f}" fill="{p["cream"]}"/>'
            f'<rect x="0" y="0" width="{cell:.2f}" height="{cell:.2f}" fill="{p["primary"]}" opacity="0.78"/>'
            f'<rect x="{cell:.2f}" y="{cell:.2f}" width="{cell:.2f}" height="{cell:.2f}" fill="{p["primary"]}" opacity="0.78"/>'
            f'<rect x="{cell:.2f}" y="0" width="{cell:.2f}" height="{cell:.2f}" '
            f'fill="{p.get("secondary", p["cream"])}" opacity="0.82"/>'
            f'<rect x="0" y="{cell:.2f}" width="{cell:.2f}" height="{cell:.2f}" '
            f'fill="{p.get("secondary", p["cream"])}" opacity="0.82"/></pattern>')
        defs.append(f'<linearGradient id="{uid}_fade" x1="0%" y1="0%" x2="0%" y2="100%">'
                    f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0"/>'
                    f'<stop offset="0.26" stop-color="#FFFFFF" stop-opacity="0.24"/>'
                    f'<stop offset="0.64" stop-color="#FFFFFF" stop-opacity="1"/>'
                    f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0.92"/></linearGradient>')
        defs.append(f'<mask id="{uid}_mask"><rect x="{-blur_r * 2:.1f}" y="{-blur_r * 2:.1f}" '
                    f'width="{width + blur_r * 4:.1f}" height="{height + blur_r * 4:.1f}" '
                    f'fill="url(#{uid}_fade)" filter="url(#{uid}_mask_blur)"/></mask>')
        inner = (f'<g transform="translate({width * 0.5:.1f},{height * 0.62:.1f}) scale(1.0,0.50) skewX(-26) '
                 f'rotate(-6) translate({-width * 0.75:.1f},{-height * 0.9:.1f})">'
                 f'<rect x="{-width * 0.3:.1f}" y="{-height * 0.2:.1f}" width="{width * 2.1:.1f}" height="{height * 2.2:.1f}" '
                 f'fill="url(#{uid}_pat)"/></g>'
                 f'<line x1="0" y1="{height * 0.30:.1f}" x2="{width}" y2="{height * 0.30:.1f}" '
                 f'stroke="{p["highlight"]}" stroke-width="2.4" opacity="0.72"/>')
        mask_id = f"{uid}_mask"
        fade_attr = "perspective-top-soft-fade"
    else:  # perspective_grid
        cell = max(18.0, min(width, height) * 0.085)
        defs.append(
            f'<pattern id="{uid}_pat" width="{cell * 2:.2f}" height="{cell * 2:.2f}" patternUnits="userSpaceOnUse">'
            f'<rect width="{cell * 2:.2f}" height="{cell * 2:.2f}" fill="{p["cream"]}"/>'
            f'<rect x="0" y="0" width="{cell:.2f}" height="{cell:.2f}" fill="{p["primary"]}" opacity="0.85"/>'
            f'<rect x="{cell:.2f}" y="{cell:.2f}" width="{cell:.2f}" height="{cell:.2f}" fill="{p["primary"]}" opacity="0.85"/>'
            f'<line x1="0" y1="{cell:.2f}" x2="{cell * 2:.2f}" y2="{cell:.2f}" stroke="#FFFFFF" '
            f'stroke-width="{max(1.0, cell * 0.055):.2f}" opacity="0.46"/></pattern>')
        defs.append(f'<linearGradient id="{uid}_fade" x1="0%" y1="0%" x2="0%" y2="100%">'
                    f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0"/>'
                    f'<stop offset="0.34" stop-color="#FFFFFF" stop-opacity="0.15"/>'
                    f'<stop offset="0.72" stop-color="#FFFFFF" stop-opacity="1"/>'
                    f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0.92"/></linearGradient>')
        defs.append(f'<mask id="{uid}_mask"><rect x="{-blur_r * 2:.1f}" y="{-blur_r * 2:.1f}" '
                    f'width="{width + blur_r * 4:.1f}" height="{height + blur_r * 4:.1f}" '
                    f'fill="url(#{uid}_fade)" filter="url(#{uid}_mask_blur)"/></mask>')
        inner = (f'<g transform="translate({width * 0.5:.1f},{height * 0.62:.1f}) scale(1.0,0.52) skewX(-26) '
                 f'rotate(-6) translate({-width * 0.75:.1f},{-height * 0.9:.1f})">'
                 f'<rect x="{-width * 0.3:.1f}" y="{-height * 0.2:.1f}" width="{width * 2.1:.1f}" height="{height * 2.2:.1f}" '
                 f'fill="url(#{uid}_pat)"/></g>'
                 f'<line x1="0" y1="{height * 0.30:.1f}" x2="{width}" y2="{height * 0.30:.1f}" '
                 f'stroke="{p["highlight"]}" stroke-width="2" opacity="0.5"/>')
        mask_id = f"{uid}_mask"
        fade_attr = "perspective-top-fade"
    body = (f'<g clip-path="url(#{uid}_stage_clip)"><g data-ab-id="{uid}_pattern" mask="url(#{mask_id})">'
            f'{inner}</g>'
            f'<rect x="1.5" y="1.5" width="{max(0, width - 3):.1f}" height="{max(0, height - 3):.1f}" '
            f'rx="{max(0.0, unit - 1.5):.1f}" fill="none" stroke="{p.get("highlight", "#FFFFFF")}" '
            f'stroke-width="2.0" opacity="0.55"/></g>')
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'data-kind="ornament" data-ornament="gingham_checker_stage" data-variant="{v}" '
        f'data-fade="{fade_attr}" data-mask-blur="{blur_r:.1f}" data-seed="{seed}">'
        f'<title>Gingham Checker Stage ({v})</title>'
        f'<defs>{"".join(defs)}</defs>{body}</svg>'
    )


def build_halftone_fade(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "",
                        variant: str = "dots", seed: int = 7, density: float = 0.5, angle: float = 24.0) -> str:
    """V4 adjustable-density/angle halftone dots + star scatter field with smooth radial fade."""
    p = _ext_palette("pccs_peach_mint", palette)
    p.update({k: v for k, v in palette.items() if isinstance(v, str) and v})
    dens = max(0.05, min(1.0, float(density)))
    ang = float(angle)
    vraw = str(variant or "dots").strip().lower()
    if vraw in ("stars", "star", "sparkle", "星点"):
        v = "stars"
    elif vraw in ("mixed", "stars_and_dots", "dot_star", "星点半调"):
        v = "mixed"
    else:
        v = "dots"
    cell = max(7.0, min(width, height) * 0.042 / (0.50 + 0.50 * dens))
    defs: List[str] = []
    defs.append(
        f'<radialGradient id="{uid}_fade" cx="42%" cy="38%" r="68%">'
        f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="1"/>'
        f'<stop offset="0.46" stop-color="#FFFFFF" stop-opacity="0.86"/>'
        f'<stop offset="0.76" stop-color="#FFFFFF" stop-opacity="0.30"/>'
        f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></radialGradient>')
    defs.append(f'<filter id="{uid}_field_blur" x="-12%" y="-12%" width="124%" height="124%">'
                f'<feGaussianBlur stdDeviation="{max(1.5, min(width, height) * 0.008):.2f}"/></filter>')
    defs.append(f'<mask id="{uid}_mask" maskUnits="userSpaceOnUse" x="0" y="0" width="{width}" height="{height}">'
                f'<rect x="{-cell:.1f}" y="{-cell:.1f}" width="{width + cell * 2:.1f}" '
                f'height="{height + cell * 2:.1f}" fill="url(#{uid}_fade)" '
                f'filter="url(#{uid}_field_blur)"/></mask>')
    dots_svg = ""
    if v in ("dots", "mixed"):
        r_big = cell * (0.20 + 0.14 * dens)
        r_small = cell * (0.065 + 0.045 * dens)
        defs.append(
            f'<pattern id="{uid}_pat" width="{cell:.2f}" height="{cell:.2f}" patternUnits="userSpaceOnUse" '
            f'patternTransform="rotate({ang:.1f})">'
            f'<circle cx="{cell * 0.34:.2f}" cy="{cell * 0.34:.2f}" r="{r_big:.2f}" fill="{p["primary"]}" opacity="0.88"/>'
            f'<circle cx="{cell * 0.34:.2f}" cy="{cell * 0.34:.2f}" r="{r_big * 0.36:.2f}" fill="#FFFFFF" opacity="0.56"/>'
            f'<circle cx="{cell * 0.82:.2f}" cy="{cell * 0.80:.2f}" r="{r_small:.2f}" '
            f'fill="{p.get("secondary", p["primary"])}" opacity="0.92"/>'
            f'<circle cx="{cell * 0.78:.2f}" cy="{cell * 0.10:.2f}" r="{r_small * 0.72:.2f}" '
            f'fill="{p.get("accent", p["primary"])}" opacity="0.72"/></pattern>')
        dots_svg = (f'<g data-ab-id="{uid}_halftone_dots" mask="url(#{uid}_mask)">'
                    f'<rect width="{width}" height="{height}" fill="url(#{uid}_pat)"/></g>')
    stars_svg = ""
    if v in ("stars", "mixed"):
        rng = random.Random(seed + 31)
        fx, fy = width * 0.42, height * 0.38
        n = int(14 + 26 * dens)
        parts = []
        colors = [p["highlight"], p.get("gold", "#FFD585"), p.get("secondary", "#FFD9E3"),
                  p.get("glow", "#FFFFFF"), p["accent"]]
        strokes = [p.get("outline", p["primary"]), p["primary"], p.get("outline", p["accent"]),
                   p["accent"], p["primary"]]
        defs.append(f'<filter id="{uid}_hf_glow" x="-140%" y="-140%" width="380%" height="380%">'
                    f'<feGaussianBlur stdDeviation="3.0"/></filter>')
        for _si, _col in enumerate(colors):
            defs.append(
                f'<radialGradient id="{uid}_hf_star{_si}" cx="38%" cy="32%" r="76%">'
                f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.46" stop-color="{_col}"/>'
                f'<stop offset="1" stop-color="{p["accent"]}"/></radialGradient>')
        for i in range(n):
            theta = rng.uniform(0.0, 2.0 * math.pi)
            rr = math.sqrt(rng.uniform(0.0, 1.0))
            sx = fx + math.cos(theta) * rr * width * 0.46
            sy = fy + math.sin(theta) * rr * height * 0.43
            if sx < 3 or sy < 3 or sx > width - 3 or sy > height - 3:
                continue
            falloff = max(0.18, 1.0 - rr * 0.72)
            sr = max(2.6, min(width, height) * (0.040 + 0.040 * dens) * falloff * rng.uniform(0.55, 1.0))
            col = colors[i % len(colors)]
            # gradient `_hf_star*` stops: white -> col -> accent; white maps to accent stop
            stk = _darken_same_hue(col if col != "#FFFFFF" else p.get("accent", p["primary"]), 0.22)
            gid = f"{uid}_hf_star{i % len(colors)}"
            parts.append(f'<g data-deco-group="sparkle">'
                         f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr * 1.32:.2f}" fill="{col}" '
                         f'opacity="0.42" filter="url(#{uid}_hf_glow)"/>'
                         f'<path d="{_star4(sx + sr * 0.14, sy + sr * 0.20, sr)}" '
                         f'fill="{p.get("shadow", p["primary"])}" opacity="0.20"/>'
                         f'<path d="{_star4(sx, sy, sr)}" fill="url(#{gid})" stroke="{stk}" '
                         f'stroke-width="{min(0.8, max(0.5, sr * 0.04)):.2f}" stroke-opacity="0.45" '
                         f'stroke-linejoin="round" data-deco="star"/>'
                         f'<circle cx="{sx - sr * 0.20:.2f}" cy="{sy - sr * 0.22:.2f}" '
                         f'r="{max(0.9, sr * 0.16):.2f}" fill="#FFFFFF" opacity="0.92" '
                         f'data-crystal="true"/></g>')
            if i % 4 == 0:
                tx, ty = sx + rng.uniform(-sr * 2.4, sr * 2.4), sy + rng.uniform(-sr * 2.0, sr * 2.0)
                parts.append(f'<path d="{_star4(tx, ty, max(2.0, sr * 0.30))}" fill="url(#{gid})" '
                             f'opacity="0.78" stroke="{stk}" stroke-width="0.55" stroke-opacity="0.45" '
                             f'data-deco="star"/>')
        stars_svg = f'<g data-ab-id="{uid}_star_scatter" mask="url(#{uid}_mask)">{"".join(parts)}</g>'
    label_svg = ""
    if label:
        fam = "'Noto Sans SC','Microsoft YaHei',Arial,sans-serif"
        label_svg = (f'<text x="{width - 18:.1f}" y="{height - 14:.1f}" text-anchor="end" font-family="{fam}" '
                     f'font-size="{max(11.0, min(16.0, height * 0.040)):.1f}" font-weight="700" '
                     f'letter-spacing="1.5" fill="{p.get("line", p["accent"])}" opacity="0.82">'
                     f'{html.escape(label)}</text>')
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'data-kind="ornament" data-ornament="halftone_fade" data-variant="{v}" '
        f'data-density="{dens:.2f}" data-angle="{ang:.1f}" data-cell="{cell:.2f}" '
        f'data-fade="radial-fade" data-seed="{seed}">'
        f'<title>Halftone Fade Field ({v})</title><defs>{"".join(defs)}</defs>'
        f'{dots_svg}{stars_svg}{label_svg}</svg>'
    )


def build_star_orbit_ring(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "",
                          variant: str = "dual", seed: int = 7) -> str:
    """V5 three-layer optical star-orbit rings + gradient sparkle cluster.

    Each ring: wide coloured bloom (feGaussianBlur 8-14) -> tight saturated halo
    (2.5-4) -> thin fading white core gradient. No dashed broken arcs, no open
    strokes; small stars/beads use multi-stop gradients + soft glow + crystal dots.
    """
    p = _ext_palette("pccs_astral_violet", palette)
    p.update({k: v for k, v in palette.items() if isinstance(v, str) and v})
    cx, cy = width * 0.5, height * 0.48
    m = min(width, height)
    v = "single" if str(variant).strip().lower() in ("single", "one", "solo") else "dual"
    tracks = [(width * 0.39, height * 0.20, -17.0, max(4.2, m * 0.034), f"{uid}_t1", f"{uid}_core1", p["primary"])]
    if v == "dual":
        tracks.append((width * 0.34, height * 0.31, 24.0, max(3.2, m * 0.024), f"{uid}_t2", f"{uid}_core2",
                       p["accent"]))
    wide_std = max(8.0, min(14.0, m * 0.024))
    mid_std = max(2.5, min(4.0, m * 0.0075))
    soft_std = max(2.5, min(4.0, m * 0.0060))
    defs = [
        f'<filter id="{uid}_glow_wide" x="-26%" y="-40%" width="152%" height="180%">'
        f'<feGaussianBlur stdDeviation="{wide_std:.2f}"/></filter>',
        f'<filter id="{uid}_glow_mid" x="-18%" y="-30%" width="136%" height="160%">'
        f'<feGaussianBlur stdDeviation="{mid_std:.2f}"/></filter>',
        f'<filter id="{uid}_glow_soft" x="-160%" y="-160%" width="420%" height="420%">'
        f'<feGaussianBlur stdDeviation="{soft_std:.2f}"/></filter>',
        f'<radialGradient id="{uid}_nebula" cx="50%" cy="50%" r="60%">'
        f'<stop offset="0" stop-color="{p.get("glow", "#FFFFFF")}" stop-opacity="0.46"/>'
        f'<stop offset="0.46" stop-color="{p["primary"]}" stop-opacity="0.26"/>'
        f'<stop offset="1" stop-color="{p["accent"]}" stop-opacity="0"/></radialGradient>',
        f'<linearGradient id="{uid}_t1" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.22" stop-color="{p["primary"]}"/>'
        f'<stop offset="0.48" stop-color="{p.get("secondary", p["primary"])}"/>'
        f'<stop offset="0.72" stop-color="#FFFFFF"/><stop offset="1" stop-color="{p["accent"]}"/></linearGradient>',
        f'<linearGradient id="{uid}_t2" x1="100%" y1="0%" x2="0%" y2="100%">'
        f'<stop offset="0" stop-color="{p.get("glow", "#FFFFFF")}"/><stop offset="0.28" stop-color="{p["accent"]}"/>'
        f'<stop offset="0.55" stop-color="#FFFFFF"/><stop offset="0.82" stop-color="{p["primary"]}"/>'
        f'<stop offset="1" stop-color="{p.get("secondary", p["accent"])}"/></linearGradient>',
        f'<linearGradient id="{uid}_core1" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.18"/>'
        f'<stop offset="0.22" stop-color="#FFFFFF" stop-opacity="1"/>'
        f'<stop offset="0.52" stop-color="#FFFFFF" stop-opacity="0.14"/>'
        f'<stop offset="0.78" stop-color="#FFFFFF" stop-opacity="0.96"/>'
        f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0.16"/></linearGradient>',
        f'<linearGradient id="{uid}_core2" x1="100%" y1="0%" x2="0%" y2="100%">'
        f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.92"/>'
        f'<stop offset="0.34" stop-color="#FFFFFF" stop-opacity="0.12"/>'
        f'<stop offset="0.66" stop-color="#FFFFFF" stop-opacity="0.82"/>'
        f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0.10"/></linearGradient>',
        f'<radialGradient id="{uid}_bead" cx="34%" cy="28%" r="76%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.42" stop-color="{p["secondary"]}"/>'
        f'<stop offset="1" stop-color="{p["primary"]}"/></radialGradient>',
        f'<radialGradient id="{uid}_gold" cx="34%" cy="28%" r="76%">'
        f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="0.46" stop-color="{p.get("gold", "#FFDD8E")}"/>'
        f'<stop offset="1" stop-color="{p["accent"]}"/></radialGradient>',
    ]
    star_pairs = [
        ("#FFFFFF", p.get("secondary", "#79EFE7")),
        ("#FFFFFF", p.get("gold", "#FFDD8E")),
        ("#FFFFFF", p["accent"]),
        (p.get("highlight", "#FFFFFF"), p["primary"]),
        (p.get("highlight", "#FFFFFF"), p.get("leaf", p["primary"])),
    ]
    for i, (c0, c1) in enumerate(star_pairs):
        defs.append(
            f'<radialGradient id="{uid}_star{i}" cx="38%" cy="32%" r="74%">'
            f'<stop offset="0" stop-color="{c0}"/><stop offset="0.44" stop-color="{c1}"/>'
            f'<stop offset="1" stop-color="{p["accent"] if i % 2 else p["primary"]}"/></radialGradient>')
    defs.append(f'<clipPath id="{uid}_stage_clip"><rect x="0" y="0" width="{width}" height="{height}" '
                f'rx="{max(12.0, m * 0.075):.1f}"/></clipPath>')

    layers: List[str] = []
    # ---- Layer 1: wide coloured bloom (soft light bleed on backdrop) ----
    bloom_parts = [
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{m * 0.46:.1f}" ry="{m * 0.36:.1f}" '
        f'fill="url(#{uid}_nebula)" filter="url(#{uid}_glow_wide)" opacity="0.88"/>']
    for rx, ry, ang, sw, gid, cgid, col in tracks:
        bloom_parts.append(
            f'<g transform="rotate({ang:.1f} {cx:.1f} {cy:.1f})">'
            f'<ellipse cx="{cx:.1f}" cy="{cy + m * 0.014:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="none" '
            f'stroke="{col}" stroke-width="{sw * 4.2:.1f}" opacity="0.55" '
            f'filter="url(#{uid}_glow_wide)"/>'
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="none" '
            f'stroke="{p.get("secondary", col)}" stroke-width="{sw * 2.6:.1f}" opacity="0.30" '
            f'filter="url(#{uid}_glow_wide)"/></g>')
    layers.append(f'<g data-ab-id="{uid}_orbit_glow" clip-path="url(#{uid}_stage_clip)">'
                  + "".join(bloom_parts) + '</g>')

    # ---- Layer 2+3: tight halo + thin fading white core + gradient beads ----
    ring_parts: List[str] = []
    for idx, (rx, ry, ang, sw, gid, cgid, col) in enumerate(tracks):
        ring_parts.append(
            f'<g transform="rotate({ang:.1f} {cx:.1f} {cy:.1f})" data-track="{idx + 1}">'
            # tight saturated halo (mid gaussian)
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="none" '
            f'stroke="url(#{gid})" stroke-width="{sw * 1.85:.1f}" opacity="0.82" '
            f'filter="url(#{uid}_glow_mid)"/>'
            # main coloured ring
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="none" '
            f'stroke="url(#{gid})" stroke-width="{sw:.1f}" opacity="0.96"/>'
            # lower coloured reflection (closed ellipse, gradient stroke — no dashes)
            f'<ellipse cx="{cx:.1f}" cy="{cy + sw * 0.24:.1f}" rx="{rx * 0.997:.1f}" ry="{ry * 0.975:.1f}" '
            f'fill="none" stroke="{col}" stroke-width="{max(1.1, sw * 0.16):.1f}" opacity="0.55"/>'
            # thin bright white core with fading gradient
            f'<ellipse cx="{cx:.1f}" cy="{cy - sw * 0.16:.1f}" rx="{rx * 0.996:.1f}" ry="{ry * 0.972:.1f}" '
            f'fill="none" stroke="url(#{cgid})" stroke-width="{max(1.5, sw * 0.30):.1f}"/>'
            f'<ellipse cx="{cx:.1f}" cy="{cy - sw * 0.18:.1f}" rx="{rx * 0.996:.1f}" ry="{ry * 0.972:.1f}" '
            f'fill="none" stroke="#FFFFFF" stroke-width="{max(0.9, sw * 0.10):.1f}" opacity="0.78" '
            f'filter="url(#{uid}_glow_soft)"/>'
            f'</g>')
        ar = math.radians(ang)
        beads = 6 if idx == 0 else 4
        for k in range(beads):
            th = 2.0 * math.pi * (k / beads + (0.08 if idx == 0 else 0.19))
            ex, ey = math.cos(th) * rx, math.sin(th) * ry
            bx = cx + ex * math.cos(ar) - ey * math.sin(ar)
            by = cy + ex * math.sin(ar) + ey * math.cos(ar)
            br = max(3.2, sw * (0.72 if k % 2 == 0 else 0.48))
            grad = f"{uid}_bead" if k % 2 == 0 else f"{uid}_gold"
            bead_main = p.get("secondary", p["primary"]) if k % 2 == 0 else p.get("gold", "#FFDD8E")
            ring_parts.append(
                f'<g data-bead="{idx + 1}-{k + 1}">'
                f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{br * 1.8:.1f}" fill="{col}" '
                f'opacity="0.46" filter="url(#{uid}_glow_soft)"/>'
                f'<circle cx="{bx + 1.6:.1f}" cy="{by + 2.1:.1f}" r="{br:.1f}" '
                f'fill="{p.get("shadow", p["primary"])}" opacity="0.24"/>'
                f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{br:.1f}" fill="url(#{grad})" '
                f'stroke="{_darken_same_hue(bead_main, 0.22)}" stroke-width="0.7" stroke-opacity="0.45" '
                f'data-deco="pearl"/>'
                f'<circle cx="{bx - br * 0.30:.1f}" cy="{by - br * 0.32:.1f}" r="{max(1.0, br * 0.30):.1f}" '
                f'fill="#FFFFFF" opacity="0.92" data-crystal="true"/></g>')
    layers.append(f'<g data-ab-id="{uid}_orbit_tracks">{"".join(ring_parts)}</g>')

    # ---- gradient sparkle cluster ----
    rng = random.Random(seed + 13)
    anchors = [
        (cx - width * 0.285, cy - height * 0.175, m * 0.070),
        (cx + width * 0.300, cy - height * 0.095, m * 0.054),
        (cx + width * 0.245, cy + height * 0.205, m * 0.046),
        (cx - width * 0.155, cy + height * 0.235, m * 0.038),
        (cx + width * 0.035, cy - height * 0.290, m * 0.040),
        (cx - width * 0.065, cy + height * 0.030, m * 0.030),
        (cx + width * 0.410, cy + height * 0.030, m * 0.028),
    ]
    star_mains = [p.get("secondary", p["primary"]), p.get("gold", "#FFDD8E"),
                  p.get("accent", p["primary"]), p["primary"], p.get("leaf", p["primary"])]
    stars = []
    for i, (sx0, sy0, sr0) in enumerate(anchors):
        sx, sy = sx0 + rng.uniform(-4, 4), sy0 + rng.uniform(-4, 4)
        sr = max(3.5, sr0)
        star_main = star_mains[i % len(star_mains)]
        stk = _darken_same_hue(star_main, 0.22)
        gid = f"{uid}_star{i % len(star_pairs)}"
        stars.append(
            f'<g data-star="{i + 1}">'
            f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr * 1.25:.1f}" fill="{star_main}" opacity="0.46" '
            f'filter="url(#{uid}_glow_soft)"/>'
            f'<path d="{_star4(sx + sr * 0.14, sy + sr * 0.20, sr)}" fill="{p.get("shadow", p["primary"])}" '
            f'opacity="0.22"/>'
            f'<path d="{_star4(sx, sy, sr)}" fill="url(#{gid})" stroke="{stk}" '
            f'stroke-width="{min(0.8, max(0.5, sr * 0.035)):.2f}" stroke-opacity="0.45" '
            f'stroke-linejoin="round" data-deco="star"/>'
            f'<path d="{_star4(sx, sy, sr * 0.44)}" fill="#FFFFFF" opacity="0.62"/>'
            f'<circle cx="{sx - sr * 0.30:.1f}" cy="{sy - sr * 0.32:.1f}" r="{max(1.1, sr * 0.13):.1f}" '
            f'fill="#FFFFFF" data-crystal="true"/></g>')
        if i < 4:
            tx, ty = sx + rng.uniform(-sr * 1.8, sr * 1.8), sy + rng.uniform(-sr * 1.6, sr * 1.6)
            tr = max(2.2, sr * 0.30)
            stars.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="{tr * 1.5:.1f}" fill="{star_main}" '
                         f'opacity="0.40" filter="url(#{uid}_glow_soft)"/>'
                         f'<path d="{_star4(tx, ty, tr)}" fill="url(#{gid})" opacity="0.86" '
                         f'stroke="{stk}" stroke-width="0.55" stroke-opacity="0.45" data-deco="star"/>')
    layers.append(f'<g data-ab-id="{uid}_star_cluster">{"".join(stars)}</g>')
    label_svg = ""
    if label:
        fam = "'Noto Sans SC','Microsoft YaHei',Arial,sans-serif"
        bw, bh = min(width * 0.50, 310), max(24.0, m * 0.085)
        label_svg = (f'<g data-ab-id="{uid}_orbit_label"><rect x="{cx - bw / 2:.1f}" y="{cy - bh / 2:.1f}" '
                     f'width="{bw:.1f}" height="{bh:.1f}" rx="{bh / 2:.1f}" fill="{p.get("cream", "#FFFFFF")}" '
                     f'stroke="{p.get("accent", p["primary"])}" stroke-width="2.0"/>'
                     f'<text x="{cx:.1f}" y="{cy + bh * 0.13:.1f}" text-anchor="middle" font-family="{fam}" '
                     f'font-size="{max(11.0, min(18.0, bh * 0.48)):.1f}" font-weight="700" letter-spacing="2.2" '
                     f'fill="{p.get("ink", "#5A1230")}">{html.escape(label)}</text></g>')
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'data-kind="ornament" data-ornament="star_orbit_ring" data-variant="{v}" '
        f'data-orbit-style="dual-track-glow-sparkle-cluster" data-orbit-craft="v5-three-layer-bloom" '
        f'data-seed="{seed}">'
        f'<title>Star Orbit Ring (dual-track glow)</title><defs>{"".join(defs)}</defs>'
        f'{"".join(layers)}{label_svg}</svg>'
    )

def _norm_rects(protect_rects) -> List[tuple]:
    out = []
    for r in protect_rects or []:
        try:
            if isinstance(r, dict):
                out.append((float(r.get("x", 0)), float(r.get("y", 0)),
                            float(r.get("w", r.get("width", 0))), float(r.get("h", r.get("height", 0)))))
            elif isinstance(r, (list, tuple)) and len(r) == 4:
                out.append(tuple(float(v) for v in r))
        except (TypeError, ValueError):
            continue
    return out


def _aabb_overlap(a: tuple, b: tuple, margin: float = 0.0) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + margin <= bx or bx + bw + margin <= ax or
                ay + ah + margin <= by or by + bh + margin <= ay)


# ---------------------------------------------------------------------------
# Asset library (assets/ornaments/catalog.json) — designer props, MIT SVGs,
# vtracer cuts and mathematical primitives (no hand-drawn cartoon placeholders)
# ---------------------------------------------------------------------------
_CATALOG_CACHE: Optional[dict] = None
_ASSET_CACHE: Dict[tuple, tuple] = {}


def _load_catalog() -> dict:
    global _CATALOG_CACHE
    if _CATALOG_CACHE is None:
        path = ASSETS_DIR / "catalog.json"
        if path.is_file():
            try:
                _CATALOG_CACHE = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                _CATALOG_CACHE = {"assets": []}
        else:
            _CATALOG_CACHE = {"assets": []}
    return _CATALOG_CACHE


def _svg_parts(svg: str) -> tuple:
    import re
    m = re.search(r"<svg\b[^>]*>", svg)
    vb = re.search(r'viewBox="\s*([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)\s*"', svg)
    if vb:
        vw, vh = float(vb.group(3)), float(vb.group(4))
    else:
        wm = re.search(r'\bwidth="([0-9.]+)"', svg)
        hm = re.search(r'\bheight="([0-9.]+)"', svg)
        vw = float(wm.group(1)) if wm else 100.0
        vh = float(hm.group(1)) if hm else 100.0
    end = svg.rfind("</svg>")
    if not m or end == -1:
        return svg, vw, vh
    inner = svg[m.end():end]
    inner = re.sub(r"<title>.*?</title>", "", inner, flags=re.S)
    return inner, vw, vh


def _recolor_asset_inner(inner: str, palette: Dict[str, str], entry: dict) -> str:
    mode = entry.get("recolor", "token")
    if mode == "palette":
        try:
            import svg_vectorize as _sv
            return _sv.recolor_svg(inner, palette=palette)
        except Exception:
            return inner
    tokens = {
        "__PRIMARY__": palette.get("primary", "#FF5C86"),
        "__SECONDARY__": palette.get("secondary", "#FFC2D1"),
        "__ACCENT__": palette.get("accent", "#D81E4B"),
        "__HIGHLIGHT__": palette.get("highlight", "#FFF8EC"),
        "__CREAM__": palette.get("cream", palette.get("highlight", "#FFF1D6")),
        "__LEAF__": palette.get("leaf", palette.get("secondary", "#4E9F5B")),
        "__DEEP__": palette.get("deep", palette.get("shadow", "#7E1638")),
        "__INK__": palette.get("ink", "#5A1230"),
    }
    for k, v in tokens.items():
        if k in inner:
            inner = inner.replace(k, v)
    if "currentColor" in inner:
        tint = palette.get(entry.get("tint", "primary")) or palette.get("primary", "#FF5C86")
        inner = inner.replace("currentColor", tint)
    return inner


def _namespace_ids(fragment: str, prefix: str) -> str:
    import re
    ids = re.findall(r'\bid="([^"]+)"', fragment)
    for old in sorted(set(ids), key=len, reverse=True):
        new = f"{prefix}_{old}"
        fragment = fragment.replace(f'id="{old}"', f'id="{new}"')
        fragment = fragment.replace(f'href="#{old}"', f'href="#{new}"')
        fragment = fragment.replace(f'xlink:href="#{old}"', f'xlink:href="#{new}"')
        fragment = fragment.replace(f"url(#{old})", f"url(#{new})")
    return fragment


def _load_svg_asset(entry: dict, palette: Dict[str, str]) -> Optional[tuple]:
    import re
    path = ASSETS_DIR / entry.get("file", "")
    if not path.is_file():
        return None
    sig = tuple(sorted((k, str(v)) for k, v in palette.items()))
    key = (entry.get("id", path.name), sig)
    if key in _ASSET_CACHE:
        return _ASSET_CACHE[key]
    svg = path.read_text(encoding="utf-8")
    inner, vw, vh = _svg_parts(svg)
    # namespace internal defs ids once with asset id so multiple embeds never collide
    inner = _namespace_ids(inner, re.sub(r"[^a-z0-9]+", "_", entry.get("id", "asset").lower()))
    inner = _recolor_asset_inner(inner, palette, entry)
    out = (inner, vw, vh, entry.get("origin", "library"))
    _ASSET_CACHE[key] = out
    return out


def _builtin_fallback_asset(kind: str, uid: str) -> tuple:
    p = {"primary": "__PRIMARY__", "highlight": "__HIGHLIGHT__", "accent": "__ACCENT__", "secondary": "__SECONDARY__"}
    inner = (f'<defs><linearGradient id="{uid}_g" x1="0%" y1="0%" x2="100%" y2="100%">'
             f'<stop offset="0" stop-color="__HIGHLIGHT__"/><stop offset="0.55" stop-color="__PRIMARY__"/>'
             f'<stop offset="1" stop-color="__ACCENT__"/></linearGradient></defs>'
             f'<path d="{_star4(50, 50, 40)}" fill="url(#{uid}_g)" stroke="__PRIMARY__" stroke-width="2.2"/>'
             f'<circle cx="50" cy="50" r="10" fill="__HIGHLIGHT__" opacity="0.9"/>')
    return inner, 100.0, 100.0, "builtin"


def _asset_pool(variant: str) -> List[dict]:
    tag = {"cherry_tea": "cherry_tea", "astral": "astral", "astral_night": "astral",
           "citrus": "citrus", "citrus_pop": "citrus"}.get(variant, variant)
    cat = _load_catalog()
    assets = []
    for a in cat.get("assets", []):
        if a.get("category") in ("frame", "border"):
            continue
        tags = a.get("tags", [])
        if tag not in tags:
            continue
        f = ASSETS_DIR / a.get("file", "")
        if not f.is_file():
            continue
        assets.append(a)
    prio = {"prop": 0, "star": 1, "bow": 1, "ring": 1, "lace": 1, "sparkle": 1, "botanical": 1,
            "garland": 2, "icon": 2, "crest": 2, "divider": 3}
    assets.sort(key=lambda a: (prio.get(a.get("category", ""), 2),
                               0 if a.get("origin") == "original" else 1,
                               a.get("id", "")))
    return assets


def build_motif_cluster(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "",
                        variant: str = "cherry_tea", seed: int = 7,
                        protect_rects=None, count: int = 10) -> str:
    """V6 three-depth air-perspective motif cluster with shared top-left light.

    Depth layers: background (smaller, soft focus, lower contrast) ->
    midground (crisp) -> foreground (largest, crisp + coloured contact shadow
    falling to bottom-right consistent with a 135deg top-left key light).
    """
    p = dict(palette)
    p.setdefault("cream", p.get("highlight", "#FFF8F0"))
    p.setdefault("deep", p.get("shadow", p.get("ink", "#8E1B32")))
    p.setdefault("shadow", p.get("ink", "#5A1230"))
    p.setdefault("ink", p.get("bg", "#4A1420"))
    p.setdefault("highlight", "#FFFFFF")
    p.setdefault("leaf", p.get("secondary", "#4E9F5B"))
    v = str(variant or label or "cherry_tea").strip().lower()
    if v in ("astral", "astral_night", "night", "star", "space", "星夜"):
        v = "astral"
    elif v in ("citrus", "citrus_pop", "lemon", "lime", "soda", "青柠"):
        v = "citrus"
    else:
        v = "cherry_tea"
    protects = _norm_rects(protect_rects)
    rng = random.Random(seed)
    pool = _asset_pool(v)
    n_target = max(1, int(count))
    px_per_unit = min(width, height) * 0.070 / 50.0
    cols = max(3, min(6, int(round(width / max(height * 0.55, 1.0))) + 2))
    rows = 3
    cells = [(c, r) for r in range(rows) for c in range(cols)]
    placed, used_boxes = [], []
    skipped = 0
    ki = 0

    def _depth_for(cat: str, idx: int) -> str:
        if idx % 4 == 3:
            return "background"
        if idx == 0 or (cat == "prop" and idx % 2 == 0):
            return "foreground"
        return "midground"

    for idx in range(n_target):
        done = False
        for attempt in range(48):
            cell = cells[(idx * 3 + attempt) % len(cells)] if attempt < len(cells) else cells[rng.randrange(len(cells))]
            if pool:
                asset = pool[ki % len(pool)]
                loaded = _load_svg_asset(asset, p)
                if loaded is None:
                    ki += 1
                    continue
                kind = asset["id"]
                inner, vw, vh, origin = loaded
                cat = asset.get("category", "")
                prefix = f"{uid}_m{idx + 1:02d}"
                inner = _namespace_ids(inner, prefix)
            else:
                kinds = ["sparkle_star", "star_burst", "orbit_halo", "sparkle_ring"]
                kind = kinds[ki % len(kinds)]
                inner, vw, vh, origin = _builtin_fallback_asset(kind, f"{uid}_m{idx + 1:02d}")
                inner = _recolor_asset_inner(inner, p, {"recolor": "token"})
                cat = "icon"
            depth = _depth_for(cat, idx)
            base = px_per_unit * rng.uniform(0.68, 1.10)
            size_mul = 1.05 if cat == "prop" else (0.92 if cat in ("icon", "garland", "botanical") else 1.0)
            size_mul *= {"foreground": 1.14, "midground": 0.98, "background": 0.80}[depth]
            s = base * 135.0 * size_mul / max(vw, vh, 1.0)
            rot = rng.uniform(-18.0, 18.0) * (0.45 if cat in ("garland", "divider") else 1.0)
            if depth == "background":
                rot *= 0.6
            cell_w = width / cols
            cell_h = height / rows
            cx = (cell[0] + rng.uniform(0.18, 0.82)) * cell_w
            cy = (cell[1] + rng.uniform(0.20, 0.80)) * cell_h
            rad = math.radians(rot)
            cabs, sabs = abs(math.cos(rad)), abs(math.sin(rad))
            hw, hh = vw * 0.5 * s, vh * 0.5 * s
            bw = (hw * cabs + hh * sabs) * 2.0
            bh = (hw * sabs + hh * cabs) * 2.0
            bx, by = cx - bw / 2.0, cy - bh / 2.0
            bbox = (bx, by, bw, bh)
            if bx < 4 or by < 4 or bx + bw > width - 4 or by + bh > height - 4:
                continue
            if any(_aabb_overlap(bbox, pr, 3.0) for pr in protects):
                continue
            if any(_aabb_overlap(bbox, ub, 2.0) for ub in used_boxes):
                continue
            placed.append((idx + 1, kind, cx, cy, rot, s, bbox, inner, vw, vh, origin, cat, depth))
            used_boxes.append(bbox)
            ki += 1
            done = True
            break
        if not done:
            skipped += 1
    layer_groups: Dict[str, List[str]] = {"background": [], "midground": [], "foreground": []}
    for num, kind, cx, cy, rot, s, bbox, inner, vw, vh, origin, cat, depth in placed:
        bid = f"{uid}_motif_{num:02d}_{kind}"
        xform = (f'transform="translate({cx:.1f},{cy:.1f}) rotate({rot:.1f}) scale({s:.4f}) '
                 f'translate({-vw / 2:.2f},{-vh / 2:.2f})"')
        if depth == "background":
            body = (f'<g filter="url(#{uid}_depth_soft)" opacity="0.80">'
                    f'<g {xform}>{inner}</g></g>')
        elif depth == "foreground":
            # shared 135deg top-left key light -> coloured contact shadow to bottom-right
            shadow = (f'<ellipse cx="{cx + bbox[2] * 0.10:.1f}" cy="{cy + bbox[3] * 0.40:.1f}" '
                      f'rx="{bbox[2] * 0.42:.1f}" ry="{max(4.0, bbox[3] * 0.12):.1f}" '
                      f'fill="{p["shadow"]}" opacity="0.28" filter="url(#{uid}_depth_shadow)"/>')
            body = shadow + f'<g {xform}>{inner}</g>'
        else:
            body = f'<g {xform}>{inner}</g>'
        layer_groups[depth].append(
            f'<g data-ab-id="{bid}" data-motif="{kind}" '
            f'data-bbox="{bbox[0]:.1f},{bbox[1]:.1f},{bbox[2]:.1f},{bbox[3]:.1f}" '
            f'data-depth="{depth}" '
            f'data-origin="{origin}" data-category="{cat}" data-light="top-left-135deg">{body}</g>')
    prot_attr = ";".join(f"{r[0]:.1f},{r[1]:.1f},{r[2]:.1f},{r[3]:.1f}" for r in protects)
    defs = (
        f'<defs>'
        f'<radialGradient id="{uid}_mc_light" cx="10%" cy="6%" r="86%">'
        f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.55"/>'
        f'<stop offset="0.42" stop-color="#FFFFFF" stop-opacity="0.12"/>'
        f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="{uid}_mc_shade" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0" stop-color="{p["deep"]}" stop-opacity="0"/>'
        f'<stop offset="0.55" stop-color="{p["deep"]}" stop-opacity="0"/>'
        f'<stop offset="1" stop-color="{p["deep"]}" stop-opacity="0.28"/></linearGradient>'
        f'<filter id="{uid}_depth_soft" x="-40%" y="-40%" width="180%" height="180%">'
        f'<feGaussianBlur stdDeviation="1.6"/></filter>'
        f'<filter id="{uid}_depth_shadow" x="-60%" y="-120%" width="220%" height="340%">'
        f'<feGaussianBlur stdDeviation="4.2"/></filter>'
        f'</defs>')
    bg_g = (f'<g data-depth-layer="background" data-ab-id="{uid}_depth_bg">'
            f'{"".join(layer_groups["background"])}</g>')
    mid_g = (f'<g data-depth-layer="midground" data-ab-id="{uid}_depth_mid">'
             f'{"".join(layer_groups["midground"])}</g>')
    fg_g = (f'<g data-depth-layer="foreground" data-ab-id="{uid}_depth_fg">'
            f'{"".join(layer_groups["foreground"])}</g>')
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'data-kind="ornament" data-ornament="motif_cluster" data-variant="{v}" data-seed="{seed}" '
        f'data-count="{n_target}" data-placed="{len(placed)}" data-skipped="{skipped}" '
        f'data-craft="v6-air-perspective" data-light-direction="top-left-135deg" '
        f'data-depth-layers="background,midground,foreground" '
        f'data-asset-library="assets/ornaments/catalog.json" '
        f'data-protected="{html.escape(prot_attr, quote=True)}">'
        f'<title>Motif Cluster ({v})</title>{defs}'
        f'<rect width="{width}" height="{height}" fill="url(#{uid}_mc_light)" '
        f'data-ab-id="{uid}_ambient_light"/>'
        f'<g data-ab-id="{uid}_motifs" data-light="top-left-135deg" data-depth-layers="3">'
        f'{bg_g}{mid_g}{fg_g}</g>'
        f'<rect width="{width}" height="{height}" fill="url(#{uid}_mc_shade)" opacity="0.55" '
        f'data-ab-id="{uid}_global_shade"/></svg>'
    )


def _process_overlay_groups(p: Dict[str, str], width: int, height: int, uid: str) -> List[str]:
    """Schematic process overlays (not vendor specs)."""
    out = []
    cut = (f'<g data-process="cutline" data-process-kind="schematic">'
           f'<rect x="10" y="10" width="{width - 20}" height="{height - 20}" rx="14" fill="none" '
           f'stroke="#E6007A" stroke-width="2" stroke-dasharray="10 7"/>'
           f'<path d="M 10 36 V 10 H 36 M {width - 36} 10 H {width - 10} V 36 '
           f'M 10 {height - 36} V {height - 10} H 36 M {width - 36} {height - 10} H {width - 10} V {height - 36}" '
           f'fill="none" stroke="#E6007A" stroke-width="3"/>'
           f'<text x="20" y="{height - 18}" font-family="Consolas,monospace" font-size="10" '
           f'fill="#E6007A" letter-spacing="1.5">CUTLINE · 刀线示意</text></g>')
    pat = (f'<pattern id="{uid}_wi" width="9" height="9" patternUnits="userSpaceOnUse" '
           f'patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="9" stroke="#9BB8FF" '
           f'stroke-width="3" opacity="0.55"/></pattern>')
    white = (f'<defs>{pat}</defs><g data-process="white_ink" data-process-kind="schematic">'
             f'<rect x="18" y="18" width="{width - 36}" height="{height - 36}" rx="10" fill="url(#{uid}_wi)"/>'
             f'<rect x="18" y="18" width="{width - 36}" height="{height - 36}" rx="10" fill="none" '
             f'stroke="#5B7BD5" stroke-width="1.6" stroke-dasharray="4 5"/>'
             f'<text x="28" y="{height - 30}" font-family="Consolas,monospace" font-size="10" '
             f'fill="#5B7BD5" letter-spacing="1.5">WHITE INK · 白墨示意</text></g>')
    spots = []
    for i in range(5):
        cx = width * (0.16 + 0.17 * i)
        cy = height * (0.32 + 0.22 * (i % 2))
        r = min(width, height) * 0.028
        spots.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="#FFF6A8" opacity="0.55" '
                     f'stroke="#F2C200" stroke-width="1.6"/>'
                     f'<circle cx="{cx - r * 0.3:.1f}" cy="{cy - r * 0.35:.1f}" r="{r * 0.28:.1f}" fill="#FFFFFF" opacity="0.9"/>')
    uv = (f'<g data-process="spot_uv" data-process-kind="schematic">{"".join(spots)}'
          f'<text x="28" y="{height - 42}" font-family="Consolas,monospace" font-size="10" '
          f'fill="#C59A00" letter-spacing="1.5">SPOT UV · 局部光油示意</text></g>')
    out.extend([cut, white, uv])
    return out


def build_print_process_layers(palette: Dict[str, str], width: int, height: int, uid: str, label: str = "",
                                variant: str = "", seed: int = 7) -> str:
    """Standalone schematic sheet: three process layers on an editable die-cut silhouette."""
    p = _ext_palette("cherry_tea", palette)
    p.update({k: v for k, v in palette.items() if v})
    m = min(width, height)
    paths, marks = [], []
    pad = 24
    rx = m * 0.10
    sw, sh = width * 0.56, height * 0.48
    x0, y0 = (width - sw) / 2.0, (height - sh) / 2.0 - height * 0.04

    def sil(x, y, w, h, r):
        return (f"M {x + r:.1f},{y:.1f} H {x + w - r:.1f} A {r:.1f},{r:.1f} 0 0 1 {x + w:.1f},{y + r:.1f} "
                f"V {y + h - r:.1f} A {r:.1f},{r:.1f} 0 0 1 {x + w - r:.1f},{y + h:.1f} "
                f"H {x + r:.1f} A {r:.1f},{r:.1f} 0 0 1 {x:.1f},{y + h - r:.1f} "
                f"V {y + r:.1f} A {r:.1f},{r:.1f} 0 0 1 {x + r:.1f},{y:.1f} Z")

    base_d = sil(x0, y0, sw, sh, rx)
    cut_d = sil(x0 - 10, y0 - 10, sw + 20, sh + 20, rx + 10)
    defs = [f'<pattern id="{uid}_wi" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<line x1="0" y1="0" x2="0" y2="10" stroke="#9BB8FF" stroke-width="3" opacity="0.6"/></pattern>',
            f'<linearGradient id="{uid}_base" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0" stop-color="{p["cream"]}"/><stop offset="1" stop-color="{p["secondary"]}"/></linearGradient>']
    layers = []
    layers.append(f'<g data-ab-id="{uid}_silhouette"><path d="{base_d}" fill="url(#{uid}_base)" opacity="0.9" '
                  f'stroke="{p["primary"]}" stroke-width="3"/></g>')
    layers.append(f'<g data-process="white_ink" data-process-kind="schematic" data-ab-id="{uid}_white_ink">'
                  f'<path d="{base_d}" fill="url(#{uid}_wi)" opacity="0.75"/>'
                  f'<path d="{base_d}" fill="none" stroke="#5B7BD5" stroke-width="1.6" stroke-dasharray="4 5"/></g>')
    spots = []
    for i in range(4):
        cx = x0 + sw * (0.18 + 0.22 * i)
        cy = y0 + sh * (0.30 + 0.18 * (i % 2))
        r = m * 0.045
        spots.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="#FFF6A8" opacity="0.7" '
                     f'stroke="#F2C200" stroke-width="2"/>'
                     f'<circle cx="{cx - r * 0.3:.1f}" cy="{cy - r * 0.35:.1f}" r="{r * 0.30:.1f}" fill="#FFFFFF" opacity="0.95"/>')
    layers.append(f'<g data-process="spot_uv" data-process-kind="schematic" data-ab-id="{uid}_spot_uv">{"".join(spots)}</g>')
    layers.append(f'<g data-process="cutline" data-process-kind="schematic" data-ab-id="{uid}_cutline">'
                  f'<path d="{cut_d}" fill="none" stroke="#E6007A" stroke-width="2.2" stroke-dasharray="12 8"/>'
                  f'<path d="M 8 26 V 8 H 26 M {width - 26} 8 H {width - 8} V 26 '
                  f'M 8 {height - 26} V {height - 8} H 26 M {width - 26} {height - 8} H {width - 8} V {height - 26}" '
                  f'fill="none" stroke="#E6007A" stroke-width="3"/></g>')
    fam = "Consolas,'Courier New',monospace"
    legend = (f'<g data-ab-id="{uid}_legend" font-family="{fam}" fill="#3A2A3A">'
              f'<text x="{pad}" y="{height - 30}" font-size="12" font-weight="700" letter-spacing="1.5">'
              f'PRINT PROCESS LAYERS · 印刷工艺示意层</text>'
              f'<text x="{pad}" y="{height - 13}" font-size="10.5" fill="#7A5A6A">'
              f'SCHEMATIC ONLY · 刀线/白墨/局部光油为示意，尺寸与工艺以供应商规范为准</text>'
              f'<g transform="translate({width - 360},{height - 46})" font-size="10.5">'
              f'<line x1="0" y1="-3" x2="26" y2="-3" stroke="#E6007A" stroke-width="2" stroke-dasharray="6 4"/>'
              f'<text x="32" y="0" fill="#E6007A">CUTLINE 刀线</text>'
              f'<rect x="124" y="-10" width="20" height="12" fill="url(#{uid}_wi)" stroke="#5B7BD5" stroke-width="1"/>'
              f'<text x="150" y="0" fill="#5B7BD5">WHITE INK 白墨</text>'
              f'<circle cx="260" cy="-4" r="6" fill="#FFF6A8" stroke="#F2C200" stroke-width="1.6"/>'
              f'<text x="272" y="0" fill="#C59A00">SPOT UV 光油</text></g></g>')
    return (
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'data-kind="ornament" data-ornament="print_process_layers" data-seed="{seed}">'
        f'<title>Print Process Layers (schematic)</title><defs>{"".join(defs)}</defs>{"".join(layers)}{legend}</svg>'
    )


OLD_BUILDERS = {
    "holo_mesh": build_holo_mesh,
    "hud_frame": build_hud_frame,
    "sparkle_cluster": build_sparkle_cluster,
    "checker_ribbon": build_checker_ribbon,
    "ticket_diecut": build_ticket_diecut,
    "diamond_crest": build_diamond_crest,
}
V2_KINDS = ["flowing_ribbon", "lace_scallop_frame", "gingham_checker_stage", "motif_cluster",
            "print_process_layers", "silk_bow_svg", "halftone_fade", "star_orbit_ring",
            "freehand_streamer"]
BUILDERS = dict(OLD_BUILDERS)
for _k in V2_KINDS:
    BUILDERS[_k] = None


def generate_ornament_svg(
    kind: str = "hud_frame",
    theme: str = "gemini_aurora",
    palette_overrides: Optional[Dict[str, str]] = None,
    width: int = 800,
    height: int = 400,
    uid: str = "orn",
    label: str = "",
    seed: int = 7,
    protect_rects=None,
    variant: str = "",
    controls=None,
    layer: str = "both",
    process_layers=None,
    count: int = 10,
    split_t: float = 0.42,
    bow_t: float = 0.16,
    density: float = 0.5,
    angle: float = 24.0,
) -> str:
    palette = resolve_palette(theme, palette_overrides)
    ext = _ext_palette(theme, palette_overrides)
    if kind in OLD_BUILDERS:
        svg = OLD_BUILDERS[kind](palette, width, height, uid, label)
    elif kind == "flowing_ribbon":
        svg = build_flowing_ribbon(ext, width, height, uid, label, controls=controls, layer=layer,
                                   split_t=split_t, bow_t=bow_t, seed=seed, variant=variant)
    elif kind == "lace_scallop_frame":
        svg = build_lace_scallop_frame(ext, width, height, uid, label, variant=variant, seed=seed)
    elif kind == "gingham_checker_stage":
        svg = build_gingham_checker_stage(ext, width, height, uid, label, variant=variant, seed=seed)
    elif kind == "motif_cluster":
        svg = build_motif_cluster(ext, width, height, uid, label, variant=variant, seed=seed,
                                  protect_rects=protect_rects, count=count)
    elif kind == "print_process_layers":
        svg = build_print_process_layers(ext, width, height, uid, label, variant=variant, seed=seed)
    elif kind == "silk_bow_svg":
        svg = build_silk_bow_svg(ext, width, height, uid, label, variant=variant, seed=seed)
    elif kind == "halftone_fade":
        svg = build_halftone_fade(ext, width, height, uid, label, variant=variant, seed=seed,
                                  density=density, angle=angle)
    elif kind == "star_orbit_ring":
        svg = build_star_orbit_ring(ext, width, height, uid, label, variant=variant, seed=seed)
    elif kind == "freehand_streamer":
        svg = freehand_streamer(ext, width, height, uid, label, variant=variant, seed=seed)
    else:
        svg = build_hud_frame(palette, width, height, uid, label)
    if process_layers and kind != "print_process_layers":
        procs = [x.strip() for x in (process_layers if isinstance(process_layers, (list, tuple))
                                     else str(process_layers).split(","))
                 if x.strip() in ("cutline", "white_ink", "spot_uv")]
        if procs:
            groups = _process_overlay_groups(ext, width, height, uid)
            filtered = [g for g in groups if any(f'data-process="{pr}"' in g for pr in procs)]
            overlay = (f'<g data-ab-id="{uid}_process_layers" data-schematic="true" '
                       f'data-processes="{",".join(procs)}">' + "".join(filtered) + "</g>")
            idx = svg.rfind("</svg>")
            if idx != -1:
                svg = svg[:idx] + overlay + svg[idx:]
    return svg


def _parse_rects_cli(text: str) -> list:
    text = (text or "").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            data = json.loads(text)
            return _norm_rects(data)
        except Exception:
            return []
    out = []
    for chunk in text.split(";"):
        parts = [p.strip() for p in chunk.split(",")]
        if len(parts) == 4:
            try:
                out.append(tuple(float(v) for v in parts))
            except ValueError:
                pass
    return out


def _parse_controls_cli(text: str) -> list:
    text = (text or "").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            data = json.loads(text)
            return [(float(p[0]), float(p[1])) for p in data if len(p) >= 2]
        except Exception:
            return []
    out = []
    for chunk in text.split(";"):
        parts = [p.strip() for p in chunk.split(",")]
        if len(parts) >= 2:
            try:
                out.append((float(parts[0]), float(parts[1])))
            except ValueError:
                pass
    return out


def main() -> int:
    try:
        import sys
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="Artboard V2.3.0 ACG Vector Ornaments Generator (v3 R2 ornaments)")
    parser.add_argument("--kind", default="hud_frame", choices=sorted(BUILDERS.keys()))
    parser.add_argument("--theme", default="gemini_aurora", choices=sorted(THEME_PRESETS.keys()))
    parser.add_argument("--primary", default="")
    parser.add_argument("--secondary", default="")
    parser.add_argument("--accent", default="")
    parser.add_argument("--width", type=int, default=800)
    parser.add_argument("--height", type=int, default=400)
    parser.add_argument("--label", default="")
    parser.add_argument("--uid", default="orn")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--variant", default="",
                        help="lace|stamp|sticker / gingham|checker|dots|perspective_grid / cherry_tea|astral|citrus")
    parser.add_argument("--protect", default="", help="protect rects: 'x,y,w,h;x,y,w,h' or JSON array")
    parser.add_argument("--controls", default="", help="ribbon control points: 'x,y;x,y;...' or JSON")
    parser.add_argument("--layer", default="both", choices=["back", "front", "both"], help="flowing_ribbon occlusion layer")
    parser.add_argument("--process", default="", help="append process layers: cutline,white_ink,spot_uv")
    parser.add_argument("--count", type=int, default=10, help="motif_cluster target motif count")
    parser.add_argument("--split-t", type=float, default=0.42)
    parser.add_argument("--bow-t", type=float, default=0.16)
    parser.add_argument("--density", type=float, default=0.5, help="halftone_fade dot density 0.05..1.0")
    parser.add_argument("--angle", type=float, default=24.0, help="halftone_fade pattern angle degrees")
    parser.add_argument("--out", default="")
    parser.add_argument("--list-presets", action="store_true")
    args = parser.parse_args()

    if args.list_presets:
        cat = _load_catalog()
        print(json.dumps({"kinds": sorted(BUILDERS.keys()), "legacy_kinds": sorted(OLD_BUILDERS.keys()),
                          "v2_kinds": V2_KINDS, "themes": THEME_PRESETS,
                          "ornament_assets": len(cat.get("assets", [])),
                          "ribbon_style": "frenet-normal-offset",
                          "ribbon_engine": "v8-graceful-s-fold-hairpin",
                          "ribbon_variants": RIBBON8_VARIANTS,
                          "ribbon_companions": ["pearl-chain", "sparkle", "petal", "glint"],
                          "lace_style": "scallop-eyelet-stitch-rosette",
                          "variants": {
                              "flowing_ribbon": RIBBON8_VARIANTS,
                              "lace_scallop_frame": ["lace", "stamp", "sticker"],
                              "gingham_checker_stage": ["gingham", "twill", "checker", "dots",
                                                        "perspective_grid", "perspective_checker"],
                              "halftone_fade": ["dots", "stars", "mixed"],
                              "silk_bow_svg": ["pleated", "mini"],
                              "star_orbit_ring": ["dual", "single"],
                              "motif_cluster": ["cherry_tea", "astral", "citrus"],
                          },
                          "pccs_themes": sorted(k for k in THEME_PRESETS if k.startswith("pccs_")),
                          "png_prop_boundary": "complex illustrations/props = native 2K PNG; structural ornaments = pure SVG"},
                         ensure_ascii=False, indent=2))
        return 0

    overrides = {"primary": args.primary, "secondary": args.secondary, "accent": args.accent}
    svg = generate_ornament_svg(
        kind=args.kind,
        theme=args.theme,
        palette_overrides=overrides,
        width=args.width,
        height=args.height,
        uid=args.uid,
        label=args.label,
        seed=args.seed,
        protect_rects=_parse_rects_cli(args.protect),
        variant=args.variant,
        controls=_parse_controls_cli(args.controls),
        layer=args.layer,
        process_layers=args.process,
        count=args.count,
        split_t=args.split_t,
        bow_t=args.bow_t,
        density=args.density,
        angle=args.angle,
    )
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(svg, encoding="utf-8")
        print(json.dumps({"ok": True, "path": str(out_path), "bytes": len(svg), "kind": args.kind,
                          "variant": args.variant, "layer": args.layer}, ensure_ascii=False))
    else:
        print(svg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
