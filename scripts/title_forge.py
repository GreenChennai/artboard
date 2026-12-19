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
import html
import json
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
}


def resolve_palette(theme: str, overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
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


BUILDERS = {
    "staggered_kinetic": build_staggered_kinetic,
    "arc_ribbon": build_arc_ribbon,
    "split_slice": build_split_slice,
    "chrome_bevel": build_chrome_bevel,
    "vertical_jp_stack": build_vertical_jp_stack,
}


def generate_title_svg(
    text: str,
    style: str = "staggered_kinetic",
    subtitle: str = "",
    theme: str = "gemini_aurora",
    palette_overrides: Optional[Dict[str, str]] = None,
    width: int = 860,
    height: int = 240,
    font_family: str = "'Noto Sans SC', 'Microsoft YaHei', 'Montserrat', sans-serif",
    uid: str = "tf",
) -> str:
    palette = resolve_palette(theme, palette_overrides)
    builder = BUILDERS.get(style, build_staggered_kinetic)
    return builder(text, subtitle, palette, width, height, font_family, uid)


def main() -> int:
    parser = argparse.ArgumentParser(description="Artboard V2.3.0 Stylized Title SVG Forge")
    parser.add_argument("--text", default="", help="Main display title text")
    parser.add_argument("--subtitle", default="", help="Optional secondary badge/rubi text")
    parser.add_argument("--style", default="staggered_kinetic", choices=sorted(BUILDERS.keys()))
    parser.add_argument("--theme", default="gemini_aurora", choices=sorted(THEME_PRESETS.keys()))
    parser.add_argument("--primary", default="", help="Override primary hex color")
    parser.add_argument("--secondary", default="", help="Override secondary hex color")
    parser.add_argument("--accent", default="", help="Override accent hex color")
    parser.add_argument("--width", type=int, default=860)
    parser.add_argument("--height", type=int, default=240)
    parser.add_argument("--font", default="'Noto Sans SC', 'Microsoft YaHei', 'Montserrat', sans-serif")
    parser.add_argument("--uid", default="tf")
    parser.add_argument("--out", default="", help="Output SVG file path (stdout if omitted)")
    parser.add_argument("--list-presets", action="store_true", help="Print JSON presets and exit")
    args = parser.parse_args()

    if args.list_presets:
        print(json.dumps({"styles": sorted(BUILDERS.keys()), "themes": THEME_PRESETS}, ensure_ascii=False, indent=2))
        return 0
    if not args.text:
        parser.error("--text is required unless --list-presets is set")

    overrides = {"primary": args.primary, "secondary": args.secondary, "accent": args.accent}
    svg = generate_title_svg(
        text=args.text,
        style=args.style,
        subtitle=args.subtitle,
        theme=args.theme,
        palette_overrides=overrides,
        width=args.width,
        height=args.height,
        font_family=args.font,
        uid=args.uid,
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
