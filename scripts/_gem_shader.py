# -*- coding: utf-8 -*-
"""Artboard V2.5.1 — True Cut-Crystal & Liquid-Gemstone Optical Shader Engine.

Replaces milky screen-washed enamel with physically inspired, ZERO-BLUR cut-crystal
and liquid-glass gemstone optics across 5 optical modes:
1. opal_aurora  — Yuki no Sei / Shugo Chara translucent opal crystal (2D multi-lobe
   mint→aqua→periwinkle→orchid field + crisp #FFFFFF inner glass rim + 0-blur bevels)
2. liquid_ruby  — RE-Nailed It / digital molten blown-glass ruby (high-chroma Beer-Lambert
   walls + glowing eroded core + 0-blur liquid crescent + thin lower-right caustic rim)
3. prism_facet  — FLARE / Spark! cut sapphire diamond (per-glyph hard horizon break
   47.5% #FFF -> 50% deep cobalt + sharp 38° facet shards + dual-side 0-blur bevels)
4. crystal_candy — Kulo Bear / Fluttery Heart dreamy high-chroma pastel prism glass
5. cloisonne    — Obsidian-sapphire / celadon jade enamel with gilded hairline inner bevel
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import acg_color as ac


# 7 Authoritative High-Chroma Crystalline Gemstone Optical Profiles (Zero Whitewash!)
GEM_PRESETS: Dict[str, Dict[str, Any]] = {
    "gem_prism_holo": {
        "name": "幻彩欧泊极光晶 (Opal Aurora Crystal)",
        "mode": "opal_aurora",
        "crown": "#E8FFF9",
        "upper": "#72FFD8",
        "core": "#38E4FF",
        "lower": "#859BFF",
        "caustic": "#D0FFF6",
        "fresnel": "#5264E8",
        "prism_a": "#68FFD0",
        "prism_b": "#3CE4FF",
        "prism_c": "#FF7EDB",
        "extrude_top": "#7C88FF",
        "extrude_bot": "#5A4CE0",
        "outline": "#382882",
        "glow": "#78F0FF",
    },
    "gem_ruby_cherry": {
        "name": "熔融红宝石液态晶 (Liquid Ruby Gel)",
        "mode": "liquid_ruby",
        "crown": "#FF98C6",
        "upper": "#FF569A",
        "core": "#E81064",
        "lower": "#9E063E",
        "caustic": "#FFC8E4",
        "fresnel": "#78042C",
        "prism_a": "#FF70B0",
        "prism_b": "#FF2478",
        "prism_c": "#FFB8DC",
        "extrude_top": "#C41252",
        "extrude_bot": "#6B0628",
        "outline": "#4E0524",
        "glow": "#FF2A85",
    },
    "gem_aqua_sapphire": {
        "name": "切割海蓝宝石钻 (Cut Sapphire Diamond)",
        "mode": "prism_facet",
        "crown": "#D2F8FF",
        "upper": "#56CCFF",
        "core": "#1E38C8",
        "lower": "#5E52F5",
        "caustic": "#76F4FF",
        "fresnel": "#141F7A",
        "prism_a": "#4CE8FF",
        "prism_b": "#7C8CFF",
        "prism_c": "#A8F6FF",
        "extrude_top": "#246CE6",
        "extrude_bot": "#142478",
        "outline": "#141D68",
        "glow": "#4E82FF",
    },
    "gem_peach_opal": {
        "name": "蜜桃欧泊双色棱晶 (Peach Mint Opal)",
        "mode": "crystal_candy",
        "crown": "#FFE4F4",
        "upper": "#FF8CC8",
        "core": "#FF4892",
        "lower": "#5CE6F8",
        "caustic": "#C8FFF8",
        "fresnel": "#8C2268",
        "prism_a": "#FF72B4",
        "prism_b": "#FFE88E",
        "prism_c": "#4AE8F6",
        "extrude_top": "#5645C4",
        "extrude_bot": "#312282",
        "outline": "#38247A",
        "glow": "#5CE6F8",
    },
    "gem_honey_citrine": {
        "name": "琥珀蜜糖黄晶 (Amber Honey Citrine)",
        "mode": "liquid_ruby",
        "crown": "#FFF0A8",
        "upper": "#FFC442",
        "core": "#F07818",
        "lower": "#E84858",
        "caustic": "#FFF4B8",
        "fresnel": "#9C340C",
        "prism_a": "#FFD454",
        "prism_b": "#FF7C38",
        "prism_c": "#76EEFF",
        "extrude_top": "#C44E14",
        "extrude_bot": "#70280A",
        "outline": "#541E08",
        "glow": "#FFB838",
    },
    "gem_amethyst_star": {
        "name": "星光紫水晶极光 (Starlight Amethyst)",
        "mode": "opal_aurora",
        "crown": "#F4E4FF",
        "upper": "#E2A4FF",
        "core": "#845EFF",
        "lower": "#40D8FF",
        "caustic": "#B8FFF2",
        "fresnel": "#4622A8",
        "prism_a": "#F294FF",
        "prism_b": "#7C92FF",
        "prism_c": "#6CFCE6",
        "extrude_top": "#5A38CC",
        "extrude_bot": "#2B187E",
        "outline": "#221462",
        "glow": "#9C7EFF",
    },
    "gem_obsidian_jade": {
        "name": "松烟墨蓝翡翠珐琅 (Obsidian-Jade Cloisonne)",
        "mode": "cloisonne",
        "crown": "#8EF0FF",
        "upper": "#3672DC",
        "core": "#121E52",
        "lower": "#2658B0",
        "caustic": "#6CF4E6",
        "fresnel": "#0A1032",
        "prism_a": "#68E4FF",
        "prism_b": "#2C5ED0",
        "prism_c": "#72FCE8",
        "extrude_top": "#1E3C8C",
        "extrude_bot": "#0D1844",
        "outline": "#0B1338",
        "glow": "#64E8E0",
        "gold_rim": "#FFE28A",
    },
}


def derive_gem_tokens(
    primary: str,
    secondary: str = "",
    accent: str = "",
    preset: str = "",
    mode: str = "",
) -> Dict[str, str]:
    """Derive a high-chroma cut-crystal / liquid-gemstone token dict from ANY 1-3 seed colors."""
    if preset and preset in GEM_PRESETS:
        tok = {k: str(v) for k, v in GEM_PRESETS[preset].items() if k != "name"}
        if mode:
            tok["mode"] = mode
        return tok

    p_hex = ac.normalize_hex(primary or "#FF3E84")
    pL, pC, pH = ac.hex_to_oklch(p_hex)
    if secondary:
        sL, sC, sH = ac.hex_to_oklch(ac.normalize_hex(secondary))
    else:
        sH = (pH - 46.0) % 360.0
        sL, sC = 0.78, max(0.15, pC)
    if accent:
        aL, aC, aH = ac.hex_to_oklch(ac.normalize_hex(accent))
    else:
        aH = (pH - 122.0) % 360.0
        aL, aC = 0.86, 0.15

    # Detect obsidian/cool deep ink palettes automatically for cloisonne mode
    is_deep_cool = (pL < 0.56 and 185.0 <= pH <= 285.0)
    eff_mode = mode or ("cloisonne" if is_deep_cool else "liquid_ruby")

    # Peak vivid sRGB jewel chroma (NO washed-out white stops!)
    jewel_C = max(0.17, min(0.26, pC * 1.25))
    crown = ac.oklch_to_hex(0.88, min(0.14, jewel_C * 0.65), (pH + 10.0) % 360.0)
    upper = ac.oklch_to_hex(0.74, min(0.22, jewel_C * 0.96), (pH + 4.0) % 360.0)
    core = ac.oklch_to_hex(0.56 if eff_mode != "opal_aurora" else 0.72, jewel_C, pH)
    lower = ac.oklch_to_hex(0.46 if eff_mode == "liquid_ruby" else 0.72, min(0.22, max(0.15, sC * 1.1)), sH)
    caustic = ac.oklch_to_hex(0.88, min(0.14, max(0.11, aC)), aH)
    fresnel = ac.oklch_to_hex(0.36, min(0.20, jewel_C * 0.95), (pH + 16.0) % 360.0)
    extrude_top = ac.oklch_to_hex(0.46, min(0.19, jewel_C * 0.92), (pH + 20.0) % 360.0)
    extrude_bot = ac.oklch_to_hex(0.28, min(0.15, jewel_C * 0.80), (pH + 28.0) % 360.0)
    outline = ac.oklch_to_hex(0.23, min(0.13, jewel_C * 0.72), (pH + 22.0) % 360.0)

    return {
        "mode": eff_mode,
        "crown": crown,
        "upper": upper,
        "core": core,
        "lower": lower,
        "caustic": caustic,
        "fresnel": fresnel,
        "prism_a": ac.oklch_to_hex(0.80, min(0.18, jewel_C * 0.86), pH),
        "prism_b": ac.oklch_to_hex(0.76, min(0.18, jewel_C * 0.88), sH),
        "prism_c": ac.oklch_to_hex(0.84, min(0.16, jewel_C * 0.80), aH),
        "extrude_top": extrude_top,
        "extrude_bot": extrude_bot,
        "outline": outline,
        "glow": ac.oklch_to_hex(0.72, min(0.22, jewel_C), pH),
        "gold_rim": "#FFE28A",
    }


def build_gem_svg_defs(
    uid: str,
    bbox: Tuple[float, float, float, float],
    gem: Dict[str, str],
    phase_dx: float = 0.0,
) -> List[str]:
    """Emit word-wide 2D multi-lobe crystalline color field + iridescent halo & facet defs (ZERO screen whitewash!)."""
    x0, y0, x1, y1 = bbox
    w = max(1.0, x1 - x0)
    h = max(1.0, y1 - y0)
    mode = gem.get("mode", "opal_aurora")
    defs: List[str] = []

    # 1. Word-wide high-chroma base gradient (diagonal 125deg for opal_aurora/crystal_candy; vertical jewel depth otherwise)
    if mode in ("opal_aurora", "crystal_candy"):
        defs.append(
            f'<linearGradient id="{uid}_gem_vert" gradientUnits="userSpaceOnUse" '
            f'x1="{x0:.1f}" y1="{y1:.1f}" x2="{x1:.1f}" y2="{y0:.1f}">'
            f'<stop offset="0.00" stop-color="{gem["prism_a"]}"/>'
            f'<stop offset="0.28" stop-color="{gem["core"]}"/>'
            f'<stop offset="0.58" stop-color="{gem["lower"]}"/>'
            f'<stop offset="0.82" stop-color="{gem["prism_c"]}"/>'
            f'<stop offset="1.00" stop-color="{gem["upper"]}"/>'
            f'</linearGradient>'
        )
    else:
        defs.append(
            f'<linearGradient id="{uid}_gem_vert" gradientUnits="userSpaceOnUse" '
            f'x1="{x0:.1f}" y1="{y0:.1f}" x2="{x0:.1f}" y2="{y1:.1f}">'
            f'<stop offset="0.00" stop-color="{gem["upper"]}"/>'
            f'<stop offset="0.30" stop-color="{gem["core"]}"/>'
            f'<stop offset="0.68" stop-color="{gem["lower"]}"/>'
            f'<stop offset="0.90" stop-color="{gem["upper"]}"/>'
            f'<stop offset="1.00" stop-color="{gem["caustic"]}"/>'
            f'</linearGradient>'
        )

    # 2. 2D Multi-Lobe Color Pools (NORMAL blend — shifts hue smoothly across X+Y without milky screen wash!)
    defs.append(
        f'<radialGradient id="{uid}_gem_lobe_a" gradientUnits="userSpaceOnUse" '
        f'cx="{x0 + w * 0.18:.1f}" cy="{y0 + h * 0.78:.1f}" r="{max(w * 0.56, h * 0.68):.1f}">'
        f'<stop offset="0.00" stop-color="{gem["prism_a"]}" stop-opacity="0.72"/>'
        f'<stop offset="0.55" stop-color="{gem["prism_b"]}" stop-opacity="0.32"/>'
        f'<stop offset="1.00" stop-color="{gem["prism_a"]}" stop-opacity="0.0"/>'
        f'</radialGradient>'
    )
    defs.append(
        f'<radialGradient id="{uid}_gem_lobe_b" gradientUnits="userSpaceOnUse" '
        f'cx="{x0 + w * 0.84:.1f}" cy="{y0 + h * 0.22:.1f}" r="{max(w * 0.54, h * 0.64):.1f}">'
        f'<stop offset="0.00" stop-color="{gem["prism_c"]}" stop-opacity="0.74"/>'
        f'<stop offset="0.55" stop-color="{gem["lower"]}" stop-opacity="0.28"/>'
        f'<stop offset="1.00" stop-color="{gem["prism_c"]}" stop-opacity="0.0"/>'
        f'</radialGradient>'
    )

    # 3. Iridescent Translucent Sticker Halo Gradient (for Yuki no Sei / Opal Aurora backing!)
    defs.append(
        f'<linearGradient id="{uid}_gem_halo_grad" gradientUnits="userSpaceOnUse" '
        f'x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}">'
        f'<stop offset="0.00" stop-color="#76F0FF"/>'
        f'<stop offset="0.30" stop-color="#7E8CFF"/>'
        f'<stop offset="0.65" stop-color="#C880FF"/>'
        f'<stop offset="1.00" stop-color="#FF90DC"/>'
        f'</linearGradient>'
    )

    # 4. Crisp 38-deg Cut-Crystal Facet Sheen (ZERO blur, razor-sharp edges!)
    defs.append(
        f'<linearGradient id="{uid}_gem_sheen" gradientUnits="userSpaceOnUse" '
        f'x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}">'
        f'<stop offset="0.00" stop-color="#FFFFFF" stop-opacity="0.0"/>'
        f'<stop offset="0.295" stop-color="#FFFFFF" stop-opacity="0.0"/>'
        f'<stop offset="0.300" stop-color="#FFFFFF" stop-opacity="0.36"/>'
        f'<stop offset="0.355" stop-color="#FFFFFF" stop-opacity="0.32"/>'
        f'<stop offset="0.360" stop-color="#FFFFFF" stop-opacity="0.0"/>'
        f'<stop offset="0.635" stop-color="#FFFFFF" stop-opacity="0.0"/>'
        f'<stop offset="0.640" stop-color="#FFFFFF" stop-opacity="0.24"/>'
        f'<stop offset="0.675" stop-color="#FFFFFF" stop-opacity="0.22"/>'
        f'<stop offset="0.680" stop-color="#FFFFFF" stop-opacity="0.0"/>'
        f'<stop offset="1.00" stop-color="#FFFFFF" stop-opacity="0.0"/>'
        f'</linearGradient>'
    )

    # 5. Subtle Beer-Lambert Core Glow Blur (used ONLY on eroded inner core of liquid_ruby, never on outer rim!)
    defs.append(
        f'<filter id="{uid}_gem_core_blur" x="-15%" y="-15%" width="130%" height="130%">'
        f'<feGaussianBlur stdDeviation="{max(1.0, min(2.8, h * 0.012)):.2f}"/></filter>'
    )
    # 6. Luminous Chromatic Outer Bloom (for deep jewel / sapphire crystal contours)
    defs.append(
        f'<filter id="{uid}_gem_outer_glow" x="-25%" y="-25%" width="150%" height="150%">'
        f'<feDropShadow dx="0" dy="0" stdDeviation="{max(3.0, min(8.0, h * 0.025)):.1f}" '
        f'flood-color="{gem.get("glow", gem["prism_b"])}" flood-opacity="0.68"/></filter>'
    )
    return defs


def build_per_glyph_face_grad(
    uid: str,
    idx: int,
    bbox: Tuple[float, float, float, float],
    gem: Dict[str, str],
) -> Tuple[str, str]:
    """Build a crisp per-glyph local vertical/horizon gemstone gradient (gy0->gy1) so every line has full depth!"""
    gx0, gy0, gx1, gy1 = bbox
    mode = gem.get("mode", "liquid_ruby")
    gid = f"{uid}_gface_{idx}"
    if mode == "prism_facet":
        # True FLARE / Spark! hard-horizon cut-sapphire crystal cliff (47.5% #FFF -> 50.0% deep cobalt!)
        grad = (
            f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" '
            f'x1="{gx0:.1f}" y1="{gy0:.1f}" x2="{gx0:.1f}" y2="{gy1:.1f}">'
            f'<stop offset="0.00" stop-color="#C4F6FF"/>'
            f'<stop offset="0.22" stop-color="#52C8FF"/>'
            f'<stop offset="0.475" stop-color="#FFFFFF"/>'
            f'<stop offset="0.500" stop-color="#1E36C4"/>'
            f'<stop offset="0.72" stop-color="#5A4EF4"/>'
            f'<stop offset="0.90" stop-color="#9A7CFF"/>'
            f'<stop offset="1.00" stop-color="#70F2FF"/>'
            f'</linearGradient>'
        )
    elif mode == "cloisonne":
        # Obsidian-sapphire pine-soot core + electric celadon-aqua caustic bounce!
        grad = (
            f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" '
            f'x1="{gx0:.1f}" y1="{gy0:.1f}" x2="{gx0:.1f}" y2="{gy1:.1f}">'
            f'<stop offset="0.00" stop-color="{gem["crown"]}"/>'
            f'<stop offset="0.20" stop-color="{gem["upper"]}"/>'
            f'<stop offset="0.54" stop-color="{gem["core"]}"/>'
            f'<stop offset="0.82" stop-color="{gem["lower"]}"/>'
            f'<stop offset="1.00" stop-color="{gem["caustic"]}"/>'
            f'</linearGradient>'
        )
    elif mode == "liquid_ruby":
        # Molten high-chroma blown-glass jewel (ZERO white wash at 0% or 100%!)
        grad = (
            f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" '
            f'x1="{gx0:.1f}" y1="{gy0:.1f}" x2="{gx0:.1f}" y2="{gy1:.1f}">'
            f'<stop offset="0.00" stop-color="{gem["crown"]}"/>'
            f'<stop offset="0.24" stop-color="{gem["upper"]}"/>'
            f'<stop offset="0.56" stop-color="{gem["core"]}"/>'
            f'<stop offset="0.84" stop-color="{gem["lower"]}"/>'
            f'<stop offset="1.00" stop-color="{gem["caustic"]}"/>'
            f'</linearGradient>'
        )
    elif mode == "crystal_candy":
        # High-chroma diagonal pastel prism glass (Kulo Bear / Rose Arbor caliber)
        grad = (
            f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" '
            f'x1="{gx0:.1f}" y1="{gy0:.1f}" x2="{gx1:.1f}" y2="{gy1:.1f}">'
            f'<stop offset="0.00" stop-color="{gem["upper"]}"/>'
            f'<stop offset="0.38" stop-color="{gem["core"]}"/>'
            f'<stop offset="0.74" stop-color="{gem["lower"]}"/>'
            f'<stop offset="1.00" stop-color="{gem["caustic"]}"/>'
            f'</linearGradient>'
        )
    else:  # opal_aurora -> word-wide 2D gradient + local radial lobes
        return "", f"url(#{uid}_gem_vert)"
    return grad, f"url(#{gid})"


def render_gem_glyph_overlay(
    uid: str,
    idx: int,
    glyph_d: str,
    bbox: Tuple[float, float, float, float],
    gem: Dict[str, str],
    fs: float,
    crescent_top_d: Optional[str] = None,
    crescent_bot_d: Optional[str] = None,
    eroded_core_d: Optional[str] = None,
    sparkle_fn=None,
    dense_glyph: bool = False,
) -> Tuple[List[str], str]:
    """Render ZERO-BLUR cut-crystal & liquid-gemstone bevels, facets, and refraction clipped inside a glyph."""
    x0, y0, x1, y1 = bbox
    gw, gh = max(1.0, x1 - x0), max(1.0, y1 - y0)
    mode = gem.get("mode", "opal_aurora")
    clip_id = f"{uid}_gclip_{idx}"
    top_clip_id = f"{uid}_gtclip_{idx}"
    bot_clip_id = f"{uid}_gbclip_{idx}"

    defs = [
        f'<clipPath id="{clip_id}"><path d="{glyph_d}"/></clipPath>',
        f'<clipPath id="{top_clip_id}"><rect x="{x0 - 4:.1f}" y="{y0 - 4:.1f}" width="{gw + 8:.1f}" height="{gh * 0.56:.1f}"/></clipPath>',
        f'<clipPath id="{bot_clip_id}"><rect x="{x0 - 4:.1f}" y="{y0 + gh * 0.48:.1f}" width="{gw + 8:.1f}" height="{gh * 0.56:.1f}"/></clipPath>',
    ]
    parts: List[str] = [f'<g clip-path="url(#{clip_id})">']

    if mode == "opal_aurora":
        # 2D Multi-Lobe Iridescent Color Pools (normal blend — vibrant mint bottom-left + orchid top-right!)
        parts.append(
            f'<rect x="{x0 - 4:.1f}" y="{y0 - 4:.1f}" width="{gw + 8:.1f}" height="{gh + 8:.1f}" fill="url(#{uid}_gem_lobe_a)"/>'
            f'<rect x="{x0 - 4:.1f}" y="{y0 - 4:.1f}" width="{gw + 8:.1f}" height="{gh + 8:.1f}" fill="url(#{uid}_gem_lobe_b)"/>'
        )
        # Subtle pearlescent luminous heart strictly inside eroded stroke center (keeps outer rims electric chroma!)
        if eroded_core_d and not dense_glyph:
            parts.append(
                f'<path d="{eroded_core_d}" fill="#F6FEFF" opacity="0.34" filter="url(#{uid}_gem_core_blur)"/>'
            )
        # Crisp ZERO-BLUR lower-right chromatic depth bevel
        if crescent_bot_d:
            parts.append(
                f'<path d="{crescent_bot_d}" fill="{gem["fresnel"]}" opacity="0.28" clip-path="url(#{bot_clip_id})"/>'
            )
        # Razor-sharp ZERO-BLUR white inner glass rim contour (the Yuki no Sei translucent quartz hallmark!)
        rim_w = max(2.0, fs * (0.022 if dense_glyph else 0.032))
        parts.append(
            f'<path d="{glyph_d}" fill="none" stroke="#FFFFFF" stroke-width="{rim_w:.2f}" '
            f'stroke-linejoin="round" opacity="0.90"/>'
        )
        # Crisp 0-blur top-left liquid specular ribbon
        if crescent_top_d:
            parts.append(
                f'<path d="{crescent_top_d}" fill="#FFFFFF" opacity="0.88" clip-path="url(#{top_clip_id})"/>'
            )
        # Razor-sharp 38-deg crystal shard flash
        parts.append(
            f'<rect x="{x0 - 4:.1f}" y="{y0 - 4:.1f}" width="{gw + 8:.1f}" height="{gh + 8:.1f}" '
            f'fill="url(#{uid}_gem_sheen)" opacity="0.65"/>'
        )

    elif mode == "prism_facet":
        # FLARE / Spark! Cut Sapphire Diamond: crisp 38-deg polygonal crystal facet shards (ZERO blur!)
        fx_mid = x0 + gw * 0.42
        parts.append(
            f'<polygon points="{fx_mid - gw*0.18:.1f},{y0 - 4:.1f} {fx_mid + gw*0.04:.1f},{y0 - 4:.1f} '
            f'{fx_mid - gw*0.32:.1f},{y1 + 4:.1f} {fx_mid - gw*0.48:.1f},{y1 + 4:.1f}" '
            f'fill="#FFFFFF" opacity="0.34"/>'
            f'<polygon points="{fx_mid + gw*0.18:.1f},{y0 - 4:.1f} {fx_mid + gw*0.34:.1f},{y0 - 4:.1f} '
            f'{fx_mid + gw*0.02:.1f},{y1 + 4:.1f} {fx_mid - gw*0.12:.1f},{y1 + 4:.1f}" '
            f'fill="#4AE8FF" opacity="0.26"/>'
        )
        # Dual-side 0-blur pathops cut-crystal bevels (+white upper-left, -cobalt lower-right)
        if crescent_top_d:
            parts.append(f'<path d="{crescent_top_d}" fill="#FFFFFF" opacity="0.94" clip-path="url(#{top_clip_id})"/>')
        if crescent_bot_d:
            parts.append(f'<path d="{crescent_bot_d}" fill="#121D7A" opacity="0.62" clip-path="url(#{bot_clip_id})"/>')
        # Crisp thin cyan-white inner crystal rim
        parts.append(
            f'<path d="{glyph_d}" fill="none" stroke="#B8F6FF" stroke-width="{max(1.6, fs * 0.020):.2f}" opacity="0.72"/>'
        )

    elif mode == "liquid_ruby":
        # Beer-Lambert optical glass: hot translucent glowing inner core inside deep saturated jewel walls!
        if eroded_core_d and not dense_glyph:
            parts.append(
                f'<path d="{eroded_core_d}" fill="{gem["upper"]}" opacity="0.54" filter="url(#{uid}_gem_core_blur)"/>'
            )
        # Crisp 38-deg cut-glass specular band (ZERO blur)
        parts.append(
            f'<rect x="{x0 - 4:.1f}" y="{y0 - 4:.1f}" width="{gw + 8:.1f}" height="{gh + 8:.1f}" '
            f'fill="url(#{uid}_gem_sheen)" opacity="0.72"/>'
        )
        # ZERO-BLUR upper-left curved liquid-glass ribbon
        if crescent_top_d:
            parts.append(f'<path d="{crescent_top_d}" fill="#FFFFFF" opacity="0.94" clip-path="url(#{top_clip_id})"/>')
        # ZERO-BLUR razor-thin bright lower-right internal caustic reflection rim (the #1 glass refraction cue!)
        if crescent_bot_d:
            parts.append(f'<path d="{crescent_bot_d}" fill="{gem["caustic"]}" opacity="0.88" clip-path="url(#{bot_clip_id})"/>')

    elif mode == "cloisonne":
        # Obsidian-Sapphire / Celadon Jade Cloisonne: crisp brushed-gold inner hairline + zero-blur liquid glass!
        gold_c = gem.get("gold_rim", "#FFE28A")
        parts.append(
            f'<rect x="{x0 - 4:.1f}" y="{y0 - 4:.1f}" width="{gw + 8:.1f}" height="{gh + 8:.1f}" '
            f'fill="url(#{uid}_gem_sheen)" opacity="0.62"/>'
        )
        if eroded_core_d:
            parts.append(
                f'<path d="{eroded_core_d}" fill="none" stroke="{gold_c}" '
                f'stroke-width="{max(1.3, fs * (0.013 if dense_glyph else 0.018)):.2f}" '
                f'stroke-linejoin="round" opacity="0.88"/>'
            )
        if crescent_top_d:
            parts.append(f'<path d="{crescent_top_d}" fill="#FFFFFF" opacity="0.86" clip-path="url(#{top_clip_id})"/>')
        if crescent_bot_d:
            parts.append(f'<path d="{crescent_bot_d}" fill="{gem["caustic"]}" opacity="0.86" clip-path="url(#{bot_clip_id})"/>')

    else:  # crystal_candy (Kulo Bear / Rose Arbor dreamy high-chroma glass)
        if crescent_top_d:
            parts.append(f'<path d="{crescent_top_d}" fill="#FFFFFF" opacity="0.92" clip-path="url(#{top_clip_id})"/>')
        if crescent_bot_d:
            parts.append(f'<path d="{crescent_bot_d}" fill="{gem["fresnel"]}" opacity="0.28" clip-path="url(#{bot_clip_id})"/>')
        parts.append(
            f'<path d="{glyph_d}" fill="none" stroke="#FFFFFF" stroke-width="{max(1.8, fs * 0.022):.2f}" opacity="0.82"/>'
        )
        parts.append(
            f'<rect x="{x0 - 4:.1f}" y="{y0 - 4:.1f}" width="{gw + 8:.1f}" height="{gh + 8:.1f}" '
            f'fill="url(#{uid}_gem_sheen)" opacity="0.58"/>'
        )

    # Tiny crisp internal diamond glint (only on sufficiently large strokes, zero robotic stamped dots!)
    if sparkle_fn is not None and not dense_glyph and min(gw, gh) >= fs * 0.38:
        parts.append(
            f'<path d="{sparkle_fn(x0 + gw * 0.68, y0 + gh * 0.30, max(4.0, fs * 0.058), 0.16)}" fill="#FFFFFF" opacity="0.90"/>'
        )

    parts.append("</g>")
    return defs, "".join(parts)


def gem_css_layers(preset_or_hex: str, angle: float = 135.0) -> Dict[str, Any]:
    """Generate a high-chroma, zero-milkiness cut-crystal CSS background stack for containers/borders."""
    gem = derive_gem_tokens(preset_or_hex, preset=preset_or_hex if preset_or_hex in GEM_PRESETS else "")
    css_bg = (
        f"linear-gradient(128deg, transparent 29%, rgba(255,255,255,0.34) 30%, rgba(255,255,255,0.28) 35%, transparent 36%, "
        f"transparent 63%, rgba(255,255,255,0.22) 64%, rgba(255,255,255,0.18) 67%, transparent 68%), "
        f"radial-gradient(ellipse 68% 58% at 18% 82%, {gem['prism_a']}B8 0%, transparent 65%), "
        f"radial-gradient(ellipse 64% 56% at 84% 20%, {gem['prism_c']}B8 0%, transparent 65%), "
        f"linear-gradient({angle:.0f}deg, {gem['upper']} 0%, {gem['core']} 46%, {gem['lower']} 82%, {gem['caustic']} 100%)"
    )
    return {
        "tokens": gem,
        "css_background": css_bg,
        "css_inner_shadow": f"inset 0 2px 3px rgba(255,255,255,0.92), inset 0 -3px 6px {gem['caustic']}CC, inset 0 0 0 2px rgba(255,255,255,0.65)",
    }
