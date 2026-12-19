#!/usr/bin/env python3
"""
Artboard V2.3.0 — Vector Ornaments Generator (二次元装饰矢量元件生成器)
Generates reusable pure-SVG decorative elements & frames for ACG merch, tickets,
badges, shikishi, and stylized posters with swappable color tokens:
  - holo_mesh        : multi-orb iridescent holographic gradient mesh backdrop
  - hud_frame        : sci-fi / cyber corner brackets, tick marks, crosshair & serial barcode
  - sparkle_cluster  : layered 4-point stars, rings, and orbit arcs
  - checker_ribbon   : diagonal racing/pop checkerboard + stripe tape accent
  - ticket_diecut    : collectible laser-ticket frame with semicircular notches & perforation
  - diamond_crest    : ornamental geometric crest / rosette for badges & shikishi corners
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
from typing import Dict, List, Optional

SVG_NS = "http" + "://www.w3.org/2000/svg"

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
}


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
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r * 1.15:.1f}" ry="{r * 0.48:.1f}" '
        f'transform="rotate(-22 {cx:.1f} {cy:.1f})" fill="none" stroke="{palette["line"]}" '
        f'stroke-width="2" stroke-dasharray="8 5" opacity="0.78"/>'
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r * 0.92:.1f}" ry="{r * 0.36:.1f}" '
        f'transform="rotate(28 {cx:.1f} {cy:.1f})" fill="none" stroke="{palette["accent"]}" '
        f'stroke-width="1.6" opacity="0.72"/>'
        f'<path d="{_star4(cx, cy, r * 0.55)}" fill="{palette["highlight"]}" stroke="{palette["primary"]}" stroke-width="2"/>'
        f'<path d="{_star4(cx - r * 0.72, cy - r * 0.42, r * 0.24)}" fill="{palette["accent"]}"/>'
        f'<path d="{_star4(cx + r * 0.76, cy + r * 0.36, r * 0.28)}" fill="{palette["primary"]}"/>'
        f'<circle cx="{cx + r * 0.62:.1f}" cy="{cy - r * 0.52:.1f}" r="5" fill="{palette["secondary"]}"/>'
        f'<circle cx="{cx - r * 0.58:.1f}" cy="{cy + r * 0.54:.1f}" r="4" fill="{palette["highlight"]}"/>'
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
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.96:.1f}" fill="none" stroke="{palette["line"]}" stroke-width="1.5" stroke-dasharray="4 5" opacity="0.7"/>'
        f'<polygon points="{pts_outer}" fill="none" stroke="{palette["primary"]}" stroke-width="2.6"/>'
        f'<polygon points="{pts_inner}" fill="none" stroke="{palette["accent"]}" stroke-width="1.8"/>'
        f'<path d="{_star4(cx, cy, r * 0.42)}" fill="{palette["highlight"]}"/>'
        f'</svg>'
    )


BUILDERS = {
    "holo_mesh": build_holo_mesh,
    "hud_frame": build_hud_frame,
    "sparkle_cluster": build_sparkle_cluster,
    "checker_ribbon": build_checker_ribbon,
    "ticket_diecut": build_ticket_diecut,
    "diamond_crest": build_diamond_crest,
}


def generate_ornament_svg(
    kind: str = "hud_frame",
    theme: str = "gemini_aurora",
    palette_overrides: Optional[Dict[str, str]] = None,
    width: int = 800,
    height: int = 400,
    uid: str = "orn",
    label: str = "",
) -> str:
    palette = resolve_palette(theme, palette_overrides)
    builder = BUILDERS.get(kind, build_hud_frame)
    return builder(palette, width, height, uid, label)


def main() -> int:
    parser = argparse.ArgumentParser(description="Artboard V2.3.0 ACG Vector Ornaments Generator")
    parser.add_argument("--kind", default="hud_frame", choices=sorted(BUILDERS.keys()))
    parser.add_argument("--theme", default="gemini_aurora", choices=sorted(THEME_PRESETS.keys()))
    parser.add_argument("--primary", default="")
    parser.add_argument("--secondary", default="")
    parser.add_argument("--accent", default="")
    parser.add_argument("--width", type=int, default=800)
    parser.add_argument("--height", type=int, default=400)
    parser.add_argument("--label", default="")
    parser.add_argument("--uid", default="orn")
    parser.add_argument("--out", default="")
    parser.add_argument("--list-presets", action="store_true")
    args = parser.parse_args()

    if args.list_presets:
        print(json.dumps({"kinds": sorted(BUILDERS.keys()), "themes": THEME_PRESETS}, ensure_ascii=False, indent=2))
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
    )
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(svg, encoding="utf-8")
        print(json.dumps({"ok": True, "path": str(out_path), "bytes": len(svg)}, ensure_ascii=False))
    else:
        print(svg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
