#!/usr/bin/env python3
"""Artboard V2.3.1 — SVG Vectorize & Sticker Pipeline (vtracer + skia-pathops + recolor).

R8 Cel-Vector redraw: converts clean AI cel-vector PNG props / sheets (transparent or
pure-white background) into crisp, limited-palette pure-SVG vector assets:
CIELAB K-Means quantization -> white-background flood-fill + halo decontamination ->
vtracer/OmniSVG high-fidelity spline fit -> semantic color slots -> Acg PCCS recolor,
plus pixel-level QA (IoU / CIELAB delta / path & color count / edge halo) and a
redraw -> QA -> auto-tune loop. Legacy vectorize/split-sheet/recolor/wrap-sticker/
auto-ingest commands remain fully supported.

CLI:
  python scripts/svg_vectorize.py redraw --input orig.png --output out.svg \
      --preset cel-vector --colors 12 --clean-bg auto --recolor-theme pccs_cherry_tea
  python scripts/svg_vectorize.py redraw-auto --input orig.png --output out.svg \
      --preset cel-vector --auto-tune  # or subcommand redraw-auto; 1-2 QA tuning rounds
  python scripts/svg_vectorize.py qa --svg out.svg --reference clean.png --out qa.json
  python scripts/svg_vectorize.py recolor --input out.svg --output recolored.svg --theme pccs_sky_ribbon
  python scripts/svg_vectorize.py vectorize --input prop.png --output prop.svg
  python scripts/svg_vectorize.py split-sheet --sheet sheet.png --out-dir assets/ornaments \
      --names cherry_pair,ribbon_tail --theme cherry_tea
  python scripts/svg_vectorize.py wrap-sticker --input prop.svg --output sticker.svg --border 18 \
      --process cutline,white_ink,spot_uv
  python scripts/svg_vectorize.py auto-ingest --watch-dir <dir> --out-dir assets/ornaments
"""
from __future__ import annotations

import argparse
import colorsys
import hashlib
import html
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SVG_NS = "http" + "://www.w3.org/2000/svg"
ROOT = Path(__file__).resolve().parent.parent

THEME_PALETTES: Dict[str, Dict[str, str]] = {
    "cherry_tea": {"bg": "#FFF4F1", "primary": "#FF5C86", "secondary": "#FFC2D1", "accent": "#D81E4B",
                   "highlight": "#FFF8EC", "ink": "#5A1230", "shadow": "#9E1B47", "deep": "#7E1638",
                   "cream": "#FFF1D6", "leaf": "#4E9F5B", "mid": "#FF8FA8", "line": "#D81E4B"},
    "astral_night": {"bg": "#14143A", "primary": "#8C86FF", "secondary": "#6FE7E0", "accent": "#FF7AD9",
                     "highlight": "#F2F0FF", "ink": "#1B1440", "shadow": "#2B1F6B", "deep": "#221755",
                     "cream": "#E9E6FF", "leaf": "#69E0D0", "mid": "#5C5AE0", "line": "#8C86FF"},
    "citrus_pop": {"bg": "#FFFBE6", "primary": "#B6E82E", "secondary": "#FFB23E", "accent": "#00C2A8",
                   "highlight": "#FFFFFF", "ink": "#17423A", "shadow": "#1E7A56", "deep": "#17614A",
                   "cream": "#FFF6CC", "leaf": "#7BC93C", "mid": "#FFD23F", "line": "#00C2A8"},
    "candy_pop": {"bg": "#FFF5FB", "primary": "#FF9CD4", "secondary": "#A9D8FF", "accent": "#B58BFF",
                  "highlight": "#FFFFFF", "ink": "#4A2568", "shadow": "#7B3FA8", "deep": "#5E2D86",
                  "cream": "#FFF0F8", "leaf": "#9BE7C4", "mid": "#FFC2E8", "line": "#B58BFF"},
    "garden_checker": {"bg": "#FFF8F0", "primary": "#E8324F", "secondary": "#FF8FA3", "accent": "#2F7D4F",
                       "highlight": "#FFFDF6", "ink": "#4A1420", "shadow": "#8E1B32", "deep": "#6E1325",
                       "cream": "#FFF3DC", "leaf": "#3E9B63", "mid": "#FF5C72", "line": "#E8324F"},
    "y2k_chrome": {"bg": "#F3F7FF", "primary": "#7BDFFF", "secondary": "#4FC3FF", "accent": "#FF5BD0",
                   "highlight": "#FFFFFF", "ink": "#12143A", "shadow": "#2A2C74", "deep": "#1A1C52",
                   "cream": "#FFFFFF", "leaf": "#36E0D0", "mid": "#A78BFF", "line": "#4FC3FF"},
    "retro_america": {"bg": "#FFF4DC", "primary": "#F2542D", "secondary": "#FFC145", "accent": "#1F6F78",
                      "highlight": "#FFF9EC", "ink": "#3B1A12", "shadow": "#7A2A17", "deep": "#5C1D10",
                      "cream": "#FFEFC9", "leaf": "#2E8B6B", "mid": "#E8431F", "line": "#F2542D"},
    "pixel_arcade": {"bg": "#1A1230", "primary": "#FF5AA8", "secondary": "#4AD7FF", "accent": "#FFE066",
                     "highlight": "#FFFFFF", "ink": "#241640", "shadow": "#120B24", "deep": "#0E0820",
                     "cream": "#FFF3B0", "leaf": "#7CFF9E", "mid": "#B66BFF", "line": "#FF5AA8"},
    "gemini_aurora": {"bg": "#0F1429", "primary": "#4E86F5", "secondary": "#9B72CB", "accent": "#F06AA8",
                      "highlight": "#EAF2FF", "ink": "#161B33", "shadow": "#242D5C", "deep": "#1A2148",
                      "cream": "#F2EEFF", "leaf": "#5BD6A6", "mid": "#7A7CF0", "line": "#B8CEFF"},
    "sakura_pop": {"bg": "#FFF6FA", "primary": "#FF6B9D", "secondary": "#FFC15E", "accent": "#7A5AF8",
                   "highlight": "#FFFFFF", "ink": "#2B193D", "shadow": "#8E2458", "deep": "#6A1B43",
                   "cream": "#FFF1D6", "leaf": "#4E9F5B", "mid": "#FF8FA8", "line": "#D94884"},
    "cyber_aqua": {"bg": "#071426", "primary": "#00E5FF", "secondary": "#3D5AFE", "accent": "#FF4081",
                   "highlight": "#E0FAFF", "ink": "#0B132B", "shadow": "#0A2463", "deep": "#081B47",
                   "cream": "#E6FCFF", "leaf": "#36E0D0", "mid": "#5BB8FF", "line": "#7FEFFF"},
    "obsidian_gold": {"bg": "#111116", "primary": "#F0C869", "secondary": "#9E7830", "accent": "#F9F1DC",
                      "highlight": "#FFF8E7", "ink": "#141418", "shadow": "#09090C", "deep": "#1D1B18",
                      "cream": "#FFF3D6", "leaf": "#8A9A5B", "mid": "#D9B45B", "line": "#D9B45B"},
    "matcha_acid": {"bg": "#0D1A14", "primary": "#B8F331", "secondary": "#1AD69D", "accent": "#FF4FA3",
                    "highlight": "#F4FFE0", "ink": "#12211A", "shadow": "#0B1410", "deep": "#08100D",
                    "cream": "#F0FFD6", "leaf": "#5BD38F", "mid": "#8CE368", "line": "#99E85B"},
}

# 统一接入 acg_color.py 的 PCCS 权威色盘（4 套）与全部商业主题/别名。
# 旧主题保留原始键名与色值，避免破坏 V2.3.1 之前的 recolor 行为。
THEME_ALIASES: Dict[str, str] = {}
_ACG_PALETTES: Dict[str, Dict[str, str]] = {}
try:
    import acg_color as _acg_color  # type: ignore

    for _key, _pal in _acg_color.ALL_TITLE_PALETTES.items():
        _ACG_PALETTES[_key] = {k: v for k, v in _pal.items() if isinstance(v, str) and k != "_theme"}
        THEME_PALETTES.setdefault(_key, dict(_ACG_PALETTES[_key]))
    for _alias, _target in _acg_color.TITLE_THEME_ALIASES.items():
        if _alias not in THEME_PALETTES:
            THEME_ALIASES[_alias] = _target
        if _target in _ACG_PALETTES:
            THEME_PALETTES.setdefault(_target, dict(_ACG_PALETTES[_target]))
except Exception:  # pragma: no cover - acg_color 属于同仓权威模块，失败时保留内置主题
    _acg_color = None  # type: ignore

PCCS_THEME_KEYS: List[str] = [
    "pccs_cherry_tea", "pccs_peach_mint", "pccs_astral_violet", "pccs_sky_ribbon",
]

SLOT_NAMES: Tuple[str, ...] = ("highlight", "primary", "secondary", "accent", "shadow", "line")
SLOT_PALETTE_KEYS: Dict[str, Tuple[str, ...]] = {
    "highlight": ("highlight", "cream", "face_top", "bg"),
    "primary": ("primary", "face_vivid", "mid", "accent"),
    "secondary": ("secondary", "face_low", "mid", "leaf"),
    "accent": ("accent", "gold", "face_accent", "leaf"),
    "shadow": ("shadow", "deep", "face_mid", "mid"),
    "line": ("outline", "line", "ink", "deep", "shadow"),
}

REDRAW_PRESETS: Dict[str, Dict[str, Any]] = {
    "cel-vector": {
        "colors": 12, "speckle": 16, "length_threshold": 4.0,
        "corner_threshold": 60, "splice_threshold": 45,
        "note": "赛璐璐矢量风：10–12 平涂色块 + 干净 spline 曲线（默认 12 色）",
    },
    "flat-icon": {
        "colors": 8, "speckle": 18, "length_threshold": 5.5,
        "corner_threshold": 72, "splice_threshold": 50,
        "note": "扁平图标：6–8 色 + 更硬朗拐角与更少碎路径（默认 8 色）",
    },
    "line-art": {
        "colors": 5, "speckle": 6, "length_threshold": 3.0,
        "corner_threshold": 48, "splice_threshold": 40,
        "note": "线稿 / 轻色块：保留细线与小细节（默认 5 色）",
    },
}

QA_DEFAULTS: Dict[str, float] = {
    "min_iou": 0.94,
    "max_mean_lab_delta": 12.0,
    "max_paths": 160,
    "max_color_count": 24,
    "max_edge_halo_ratio": 0.08,
}


def resolve_theme_palette(theme: str) -> Optional[Dict[str, str]]:
    """Resolve legacy / PCCS themes through acg_color's authoritative aliases."""
    name = str(theme or "").strip()
    if not name:
        return None
    key = THEME_ALIASES.get(name, name)
    if key in THEME_PALETTES:
        return THEME_PALETTES[key]
    if _acg_color is not None:
        try:
            canonical = _acg_color.canonical_theme(name)
            if canonical in _acg_color.ALL_TITLE_PALETTES:
                return dict(_acg_color.ALL_TITLE_PALETTES[canonical])
        except Exception:
            pass
    return None


# ---------------------------------------------------------------------------
# Color helpers
# ---------------------------------------------------------------------------
def _hex_rgb(c: str) -> tuple:
    s = str(c).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return (128, 128, 128)
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return (128, 128, 128)


def _rgb_hex(r: int, g: int, b: int) -> str:
    return "#%02X%02X%02X" % (max(0, min(255, round(r))), max(0, min(255, round(g))), max(0, min(255, round(b))))


def _mix_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, float(t)))
    r1, g1, b1 = _hex_rgb(c1)
    r2, g2, b2 = _hex_rgb(c2)
    return _rgb_hex(r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t)


def _hue_shift(c: str, deg: float) -> str:
    r, g, b = [v / 255.0 for v in _hex_rgb(c)]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    rr, gg, bb = colorsys.hls_to_rgb((h + deg / 360.0) % 1.0, l, s)
    return _rgb_hex(rr * 255, gg * 255, bb * 255)


def extract_colors(svg: str, include_stops: bool = True) -> List[str]:
    """Returns hex colors used in fill/stroke (and gradient stop-color) attributes, most frequent first.

    `<mask>` structural luminance fills (white/black) are ignored so mask geometry is never treated
    as artwork colour nor recoloured.
    """
    counts: Dict[str, int] = {}
    clean = re.sub(r'<mask\b[^>]*>.*?</mask>', '', svg, flags=re.S)
    pat = r'(?:fill|stroke|stop-color)="#([0-9A-Fa-f]{6})"' if include_stops else r'(?:fill|stroke)="#([0-9A-Fa-f]{6})"'
    for m in re.finditer(pat, clean):
        key = "#" + m.group(1).upper()
        counts[key] = counts.get(key, 0) + 1
    return [c for c, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def extract_layer_colors(svg: str) -> List[str]:
    """Unique base/layer colors (ignoring tonal gradient stop colours and mask fills) for accounting."""
    counts: Dict[str, int] = {}
    clean = re.sub(r'<mask\b[^>]*>.*?</mask>', '', svg, flags=re.S)
    for m in re.finditer(r'(?:fill|stroke)="#([0-9A-Fa-f]{6})"', clean):
        key = "#" + m.group(1).upper()
        counts[key] = counts.get(key, 0) + 1
    for m in re.finditer(r'data-color-(?:value|base)="#([0-9A-Fa-f]{6})"', clean):
        key = "#" + m.group(1).upper()
        counts[key] = counts.get(key, 0) + 1
    return [c for c, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def _hex_lab(c: str) -> Tuple[float, float, float]:
    if _acg_color is not None:
        return _acg_color.srgb_to_lab(c)
    r, g, b = _hex_rgb(c)
    return (0.299 * r + 0.587 * g + 0.114 * b, 0.0, 0.0)


def _slot_base_color(slot: str, palette: Dict[str, str]) -> str:
    for key in SLOT_PALETTE_KEYS.get(slot, ()):
        val = palette.get(key)
        if val:
            return str(val).upper()
    return str(palette.get("primary", "#FF5C86")).upper()


def _nearest_theme_color(src: str, palette: Dict[str, str]) -> str:
    """Map a source color into a theme palette while preserving luminance shading.

    R8: no residual source hue is blended back (categorical lossless theme mapping);
    tone variation is derived only from theme tokens + highlight/deep.
    """
    r, g, b = [v / 255.0 for v in _hex_rgb(src)]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if l > 0.86 and s < 0.42:
        return _mix_hex(palette.get("highlight", "#FFFFFF"), palette.get("cream", "#FFFFFF"), 0.20).upper()
    if l < 0.24:
        return _mix_hex(palette.get("outline", palette.get("line", palette.get("ink", "#181428"))),
                        palette.get("ink", "#181428"), 0.40).upper()
    cand_keys = ["primary", "secondary", "accent", "mid", "leaf", "gold", "cream", "deep", "shadow"]
    best_key, best_score = "primary", -1e9
    for key in cand_keys:
        col = palette.get(key)
        if not col:
            continue
        ch, cl, cs = colorsys.rgb_to_hls(*[v / 255.0 for v in _hex_rgb(col)])
        dh = abs(ch - h)
        dh = min(dh, 1.0 - dh)
        score = -dh * 3.2 - abs(cl - l) * 0.8 + (cs if key not in ("cream",) else 0.0) * 0.25
        if score > best_score:
            best_score, best_key = score, key
    target = palette.get(best_key, palette.get("primary", "#FF5C86")).upper()
    _, tl, _ = colorsys.rgb_to_hls(*[v / 255.0 for v in _hex_rgb(target)])
    if l > tl:
        target = _mix_hex(target, palette.get("highlight", "#FFFFFF"), min(0.72, (l - tl) / max(1 - tl, 0.05) * 0.70))
    else:
        target = _mix_hex(target, palette.get("deep", palette.get("shadow", "#000000")),
                          min(0.72, (tl - l) / max(tl, 0.05) * 0.70))
    return target.upper()


def _slot_tone_map(cols: Sequence[str], slot: str, palette: Dict[str, str]) -> Dict[str, str]:
    """Map an ordered list of colours of one semantic slot into theme tokens + tonal mixes."""
    cols = list(dict.fromkeys(c.upper() for c in cols if c))
    if not cols:
        return {}
    out: Dict[str, str] = {}
    base = _slot_base_color(slot, palette)
    labs = {c: _hex_lab(c) for c in cols}
    mean_l = sum(labs[c][0] for c in cols) / len(cols)
    anchor = min(cols, key=lambda c: (abs(labs[c][0] - mean_l), -cols.index(c)))
    anchor_l = labs[anchor][0]
    hi = _mix_hex(base, str(palette.get("highlight", "#FFFFFF")).upper(), 0.55 if slot != "highlight" else 0.0)
    lo_key = "ink" if slot == "line" else ("deep" if slot == "shadow" else "deep")
    lo = _mix_hex(base, str(palette.get(lo_key, palette.get("shadow", "#000000"))).upper(), 0.55)
    for c in cols:
        l = labs[c][0]
        if c == anchor:
            out[c] = base
        elif l > anchor_l:
            t = max(0.0, min(0.55, (l - anchor_l) / max(100.0 - anchor_l, 1.0) * 0.75))
            out[c] = _mix_hex(base, hi, t).upper()
        else:
            t = max(0.0, min(0.55, (anchor_l - l) / max(anchor_l, 1.0) * 0.75))
            out[c] = _mix_hex(base, lo, t).upper()
    return out


def _iter_smooth_gradient_tags(svg: str):
    """Yield every slot-tagged gradient definition (linear or radial) with its base colour.

    R9 emitted `<linearGradient>` only; R10 gradient mode additionally emits `<radialGradient>`
    alpha-ramp/source gradients, so both element kinds share the same slot-aware recolor path.
    """
    for m in re.finditer(r'<(?:linear|radial)Gradient\b([^>]*)>', svg, flags=re.S):
        tag = m.group(0)
        sm = re.search(r'data-color-slot="([a-z]+)"', tag)
        bm = re.search(r'data-color-base="#([0-9A-Fa-f]{6})"', tag)
        if sm and sm.group(1) in SLOT_NAMES and bm:
            yield m, sm.group(1), "#" + bm.group(1).upper()


def _gradient_stop_target(base_orig: str, stop_orig: str, tone: str, base_target: str,
                          slot: str, palette: Dict[str, str], strength: float = 1.0) -> str:
    """Map a gradient stop to a theme tone based on semantic slot + relative luminance offset."""
    Ls = _hex_lab(stop_orig)[0]
    Lb = _hex_lab(base_orig)[0]
    if tone == "mid" or abs(Ls - Lb) < 0.8:
        new = base_target
    elif Ls > Lb:
        t = max(0.0, min(0.62, (Ls - Lb) / max(100.0 - Lb, 1.0) * 0.80))
        new = _mix_hex(base_target, str(palette.get("highlight", "#FFFFFF")).upper(), t)
    else:
        lo_key = "ink" if slot == "line" else "deep"
        t = max(0.0, min(0.62, (Lb - Ls) / max(Lb, 1.0) * 0.80))
        new = _mix_hex(base_target, str(palette.get(lo_key, palette.get("shadow", "#000000"))).upper(), t)
    if strength < 1.0:
        new = _mix_hex(stop_orig, new, strength)
    return new.upper()


def _slot_aware_recolor_map(svg: str, palette: Dict[str, str]) -> Dict[str, str]:
    """Use semantic `data-color-slot` groups to map each color layer exactly into a theme.

    R9: in addition to flat `<path fill>` layers, also maps the base colours of
    `<linearGradient data-color-slot data-color-base>` definitions and their stop offsets,
    so smooth Cel-Vector gradient stops follow the exact same slot-aware lossless remap.
    """
    out: Dict[str, str] = {}
    groups = re.findall(r'<g\b[^>]*data-color-slot="([a-z]+)"[^>]*>(.*?)</g>', svg, flags=re.S)
    # Also support per-element data-color-slot annotations.
    for m in re.finditer(r'<(?:path|rect|circle|ellipse|polygon|polyline)\b[^>]*data-color-slot="([a-z]+)"[^>]*>', svg, flags=re.S):
        groups.append((m.group(1), m.group(0)))
    seen_slot: set = set()
    for slot, body in groups:
        if slot not in SLOT_NAMES:
            continue
        cols = extract_colors(body)
        if not cols:
            continue
        key = (slot, tuple(sorted(cols)))
        if key in seen_slot:
            continue
        seen_slot.add(key)
        out.update(_slot_tone_map(cols, slot, palette))
    # Smooth cel-vector gradients: collect base colours per slot and map them with the same anchor rule.
    grad_bases: Dict[str, List[str]] = {}
    grad_tags = list(_iter_smooth_gradient_tags(svg))
    for _m, slot, base_hex in grad_tags:
        grad_bases.setdefault(slot, []).append(base_hex)
    grad_base_map: Dict[str, str] = {}
    for slot, cols in grad_bases.items():
        m = _slot_tone_map(cols, slot, palette)
        grad_base_map.update(m)
        for c, v in m.items():
            out[c] = v
    # Stop colours are also recorded in the returned map (per-gradient fixed-point tone mapping).
    for gm in re.finditer(r'<(?:linear|radial)Gradient\b[^>]*>.*?</(?:linear|radial)Gradient>', svg, flags=re.S):
        block = gm.group(0)
        sm = re.search(r'data-color-slot="([a-z]+)"', block)
        bm = re.search(r'data-color-base="#([0-9A-Fa-f]{6})"', block)
        if not (sm and bm and sm.group(1) in SLOT_NAMES):
            continue
        slot = sm.group(1)
        base_hex = "#" + bm.group(1).upper()
        target_base = grad_base_map.get(base_hex) or out.get(base_hex) or _nearest_theme_color(base_hex, palette)
        for stm in re.finditer(r'<stop\b[^>]*?/>', block):
            tag = stm.group(0)
            cm = re.search(r'stop-color="#([0-9A-Fa-f]{6})"', tag)
            if not cm:
                continue
            tm = re.search(r'data-stop-tone="([a-z-]+)"', tag)
            tone = tm.group(1) if tm else "mid"
            stop_hex = "#" + cm.group(1).upper()
            out.setdefault(stop_hex, _gradient_stop_target(base_hex, stop_hex, tone, target_base, slot, palette))
    return out


def _recolor_smooth_gradients(svg: str, palette: Dict[str, str], cmap: Dict[str, str], strength: float = 1.0) -> str:
    """Rewrite every fitted `<linearGradient>` block with slot-aware theme stops + tonal offsets."""
    def block_repl(m: re.Match) -> str:
        block = m.group(0)
        sm = re.search(r'data-color-slot="([a-z]+)"', block)
        bm = re.search(r'data-color-base="#([0-9A-Fa-f]{6})"', block)
        if not (sm and bm and sm.group(1) in SLOT_NAMES):
            return block
        slot = sm.group(1)
        base_hex = "#" + bm.group(1).upper()
        target_base = cmap.get(base_hex) or _nearest_theme_color(base_hex, palette)
        new_block = re.sub(r'(data-color-base=")#([0-9A-Fa-f]{6})(")',
                           lambda mm: f'{mm.group(1)}{target_base}{mm.group(3)}', block, count=1)

        def stop_repl(sm2: re.Match) -> str:
            tag = sm2.group(0)
            cm = re.search(r'stop-color="#([0-9A-Fa-f]{6})"', tag)
            if not cm:
                return tag
            tm = re.search(r'data-stop-tone="([a-z-]+)"', tag)
            tone = tm.group(1) if tm else "mid"
            stop_hex = "#" + cm.group(1).upper()
            target = _gradient_stop_target(base_hex, stop_hex, tone, target_base, slot, palette, strength=strength)
            return re.sub(r'(stop-color=")#([0-9A-Fa-f]{6})(")',
                          lambda mm: f'{mm.group(1)}{target}{mm.group(3)}', tag, count=1)

        return re.sub(r'<stop\b[^>]*?/>', stop_repl, new_block)

    return re.sub(r'<(?:linear|radial)Gradient\b[^>]*>.*?</(?:linear|radial)Gradient>', block_repl, svg, flags=re.S)


def build_recolor_map(svg: str, palette: Optional[Dict[str, str]] = None, mapping: Optional[Dict[str, str]] = None,
                      hue_rotate: float = 0.0) -> Dict[str, str]:
    out: Dict[str, str] = {}
    src_colors = extract_colors(svg)
    slot_map: Dict[str, str] = {}
    if palette and any(palette.get(k) for k in ("primary", "accent", "highlight")):
        slot_map = _slot_aware_recolor_map(svg, palette)
    for c in src_colors:
        if mapping and (c.upper() in {k.upper() for k in mapping}):
            hit = next(v for k, v in mapping.items() if k.upper() == c.upper())
            out[c] = hit.upper()
        elif palette and any(palette.get(k) for k in ("primary", "accent", "highlight")):
            out[c] = slot_map.get(c, _nearest_theme_color(c, palette)).upper()
        elif hue_rotate:
            out[c] = _hue_shift(c, hue_rotate).upper()
    return out


def recolor_svg(svg: str, palette: Optional[Dict[str, str]] = None, mapping: Optional[Dict[str, str]] = None,
                theme: str = "", hue_rotate: float = 0.0, strength: float = 1.0) -> str:
    """Recolor all hex fill/stroke attributes + smooth Cel-Vector gradient stops. Returns new SVG text."""
    pal = dict(palette) if palette else resolve_theme_palette(theme)
    cmap = build_recolor_map(svg, pal, mapping, hue_rotate)
    if not cmap and not (pal and ("<linearGradient" in svg or "<radialGradient" in svg)):
        return svg
    if strength < 1.0:
        cmap = {k: _mix_hex(k, v, strength) for k, v in cmap.items()}

    out = svg
    mask_split = re.compile(r'(<mask\b[^>]*>.*?</mask>)', flags=re.S)
    parts = mask_split.split(out)
    new_parts: List[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:  # a <mask> block: keep structural luminance white/black untouched
            new_parts.append(part)
            continue
        seg = part
        if pal and ("<linearGradient" in seg or "<radialGradient" in seg):
            seg = _recolor_smooth_gradients(seg, pal, cmap, strength=strength)

        def repl(m: re.Match) -> str:
            attr, hx = m.group(1), ("#" + m.group(2).upper())
            new = cmap.get(hx)
            return f'{attr}="{new}"' if new else m.group(0)

        seg = re.sub(r'(fill|stroke)="#([0-9A-Fa-f]{6})"', repl, seg)
        new_parts.append(seg)
    out = "".join(new_parts)
    if theme:
        out = _set_root_attrs(out, {"data-recolor-theme": str(theme)})
    return out


# ---------------------------------------------------------------------------
# vtracer vectorization
# ---------------------------------------------------------------------------
def _vtracer_module():
    try:
        import vtracer  # type: ignore
        return vtracer
    except Exception as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(f"vtracer is required for vectorization: {exc}") from exc


def default_config(**overrides):
    vt = _vtracer_module()
    params = dict(mode="spline", hierarchical="stacked", filter_speckle=6, color_precision=4,
                  layer_difference=20, corner_threshold=60, length_threshold=4.0,
                  max_iterations=10, splice_threshold=45, path_precision=2, optimize=1)
    params.update({k: v for k, v in overrides.items() if v is not None})
    try:
        return vt.Config(**params)
    except TypeError:
        # older bindings expose keyword-only Config via convert_file(..., **params)
        return params


def _normalize_vtracer_svg(svg: str) -> str:
    """Ensure vtracer root has viewBox + vectorizer provenance attrs."""
    m = re.search(r'<svg\b([^>]*)>', svg)
    if not m:
        return svg
    attrs = m.group(1)
    wm = re.search(r'\bwidth="([0-9.]+)"', attrs)
    hm = re.search(r'\bheight="([0-9.]+)"', attrs)
    extra = ' data-vectorizer="vtracer"'
    if "viewBox=" not in attrs and wm and hm:
        extra += f' viewBox="0 0 {wm.group(1)} {hm.group(1)}"'
    new_open = f'<svg{attrs}{extra}>'
    return svg[:m.start()] + new_open + svg[m.end():]


def _run_vtracer(input_path: Path, output_path: Path, config) -> str:
    vt = _vtracer_module()
    try:
        vt.convert_file(str(input_path), str(output_path), config)
    except TypeError:
        cfg = config if hasattr(config, "mode") else None
        if cfg is None:
            cfg = vt.Config(**config)
        vt.convert_file(str(input_path), str(output_path), cfg)
    return Path(output_path).read_text(encoding="utf-8")


def vectorize_image(input_path: str | Path, output_path: Optional[str | Path] = None, *,
                    config=None, palette: Optional[Dict[str, str]] = None, theme: str = "",
                    mapping: Optional[Dict[str, str]] = None, hue_rotate: float = 0.0,
                    upscale: int = 1) -> Dict[str, Any]:
    """Vectorize one transparent PNG into smooth spline SVG (vtracer)."""
    src = Path(input_path)
    if not src.is_file():
        raise FileNotFoundError(f"input image not found: {src}")
    tmp_png = None
    work_src = src
    if upscale and int(upscale) > 1:
        from PIL import Image
        im = Image.open(src).convert("RGBA")
        im = im.resize((im.width * int(upscale), im.height * int(upscale)), Image.Resampling.NEAREST)
        tmp_png = Path(tempfile.mktemp(suffix="_up.png"))
        im.save(tmp_png)
        work_src = tmp_png
    tmp_svg = Path(tempfile.mktemp(suffix=".svg"))
    try:
        cfg = config if config is not None else default_config()
        raw = _run_vtracer(work_src, tmp_svg, cfg)
    finally:
        if tmp_png and tmp_png.exists():
            tmp_png.unlink()
        if tmp_svg.exists():
            tmp_svg.unlink()
    raw = _normalize_vtracer_svg(raw)
    raw = raw.replace("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n", "").replace(
        "<!-- Generator: visioncortex VTracer 1.0.0 -->\n", "")
    raw = raw.strip()
    cmap = build_recolor_map(raw, palette or (THEME_PALETTES.get(theme) if theme else None), mapping, hue_rotate)
    out_svg = recolor_svg(raw, palette=palette, mapping=mapping, theme=theme, hue_rotate=hue_rotate) if cmap else raw
    if output_path:
        op = Path(output_path)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(out_svg, encoding="utf-8")
    return {
        "ok": True, "input": str(src), "output": str(output_path) if output_path else "",
        "svg": out_svg, "bytes": len(out_svg.encode("utf-8")),
        "paths": out_svg.count("<path"), "colors": extract_colors(out_svg),
        "mapping": cmap, "upscale": int(upscale),
    }


def _alpha_components(rgba, min_area: int = 200, merge_radius: int = 0) -> List[Dict[str, Any]]:
    """Split a transparent RGBA sheet into alpha components (reading order).
    merge_radius > 0 dilates the mask first to group detached sparkles/accessories
    belonging to the same prop (e.g. 2K 3x3 prop sheets) before taking tight bboxes."""
    import numpy as np
    arr = np.asarray(rgba.convert("RGBA"))
    alpha = arr[:, :, 3]
    raw_mask = alpha > 16
    mask = raw_mask.astype(np.uint8)
    comps: List[Dict[str, Any]] = []
    try:
        import cv2  # type: ignore
        if merge_radius and merge_radius > 0:
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * merge_radius + 1, 2 * merge_radius + 1))
            work = cv2.dilate(mask, k)
            n, labels, _stats, _cents = cv2.connectedComponentsWithStats(work, 8)
            for i in range(1, n):
                sel = (labels == i) & raw_mask
                area = int(sel.sum())
                if area < min_area:
                    continue
                ys, xs = np.where(sel)
                x = int(xs.min()); y = int(ys.min())
                w = int(xs.max() - x + 1); h = int(ys.max() - y + 1)
                comps.append({"x": x, "y": y, "w": w, "h": h, "area": area,
                              "cx": float(xs.mean()), "cy": float(ys.mean())})
        else:
            n, labels, stats, cents = cv2.connectedComponentsWithStats(mask, 8)
            for i in range(1, n):
                x = int(stats[i, cv2.CC_STAT_LEFT]); y = int(stats[i, cv2.CC_STAT_TOP])
                w = int(stats[i, cv2.CC_STAT_WIDTH]); h = int(stats[i, cv2.CC_STAT_HEIGHT])
                area = int(stats[i, cv2.CC_STAT_AREA])
                if area < min_area:
                    continue
                comps.append({"x": x, "y": y, "w": w, "h": h, "area": area,
                              "cx": float(cents[i][0]), "cy": float(cents[i][1])})
    except Exception:
        # pure-numpy fallback: single bounding box
        ys, xs = np.where(mask > 0)
        if len(xs) >= min_area:
            comps.append({"x": int(xs.min()), "y": int(ys.min()), "w": int(xs.max() - xs.min() + 1),
                          "h": int(ys.max() - ys.min() + 1), "area": int(len(xs)),
                          "cx": float(xs.mean()), "cy": float(ys.mean())})
    if not comps:
        return []
    # reading order: bucket rows by median height
    med_h = sorted(c["h"] for c in comps)[len(comps) // 2]
    row_tol = max(med_h * 0.6, 8.0)
    comps.sort(key=lambda c: (round(c["cy"] / row_tol), c["cx"]))
    return comps


def split_sheet(sheet_path: str | Path, out_dir: str | Path, *, prefix: str = "prop",
                names: Optional[List[str]] = None, min_area: int = 200, pad: int = 2,
                merge_radius: int = 0, upscale: int = 1, config=None, theme: str = "",
                palette: Optional[Dict[str, str]] = None, mapping: Optional[Dict[str, str]] = None,
                hue_rotate: float = 0.0, vectorize: bool = True, alpha_threshold: int = 176) -> Dict[str, Any]:
    """Split a transparent prop sheet (alpha components / merged cells) -> PNG + vtracer SVG assets.
    alpha_threshold > 0 removes semi-transparent halo/shadow fringes (alpha < th -> 0, kept -> 255)
    so vtracer never traces gray anti-alias halos as speckled opaque shapes."""
    import numpy as np
    from PIL import Image
    sheet = Image.open(sheet_path).convert("RGBA")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    comps = _alpha_components(sheet, min_area=min_area, merge_radius=merge_radius)
    entries: List[Dict[str, Any]] = []
    for i, c in enumerate(comps):
        x0 = max(0, c["x"] - pad); y0 = max(0, c["y"] - pad)
        x1 = min(sheet.width, c["x"] + c["w"] + pad); y1 = min(sheet.height, c["y"] + c["h"] + pad)
        crop = sheet.crop((x0, y0, x1, y1))
        if alpha_threshold and alpha_threshold > 0:
            arr = np.array(crop)
            al = arr[:, :, 3]
            arr[:, :, 3] = np.where(al >= int(alpha_threshold), 255, 0)
            crop = Image.fromarray(arr, "RGBA")
            ys, xs = np.where(arr[:, :, 3] > 0)
            if len(xs):
                crop = crop.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
        slug = names[i].strip().lower() if names and i < len(names) and names[i].strip() else ""
        if not slug:
            letters = ""
            k = i
            while True:
                letters = chr(ord("a") + k % 26) + letters
                k = k // 26 - 1
                if k < 0:
                    break
            slug = f"{prefix}_{letters}"
        slug = re.sub(r"[^a-z0-9_]+", "_", slug)
        png_path = out / f"{slug}.png"
        crop.save(png_path)
        entry: Dict[str, Any] = {
            "id": slug, "png": png_path.name, "svg": "", "width": crop.width, "height": crop.height,
            "bbox": [x0, y0, x1 - x0, y1 - y0], "area": c["area"], "colors": [], "paths": 0,
        }
        if vectorize:
            svg_path = out / f"{slug}.svg"
            res = vectorize_image(png_path, svg_path, config=config, palette=palette, theme=theme,
                                  mapping=mapping, hue_rotate=hue_rotate, upscale=upscale)
            entry.update({"svg": svg_path.name, "colors": res["colors"], "paths": res["paths"],
                          "mapping": res["mapping"]})
        entries.append(entry)
    summary = {"ok": True, "sheet": str(sheet_path), "out_dir": str(out), "count": len(entries),
               "entries": entries}
    manifest = out / "vector_manifest.json"
    manifest.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def auto_ingest(watch_dirs: List[str | Path], out_dir: str | Path, *, prefix: str = "vtracer",
                min_area: int = 300, upscale: int = 1, theme: str = "", config=None,
                names: Optional[List[str]] = None, merge_radius: Optional[int] = None,
                sheet_names: Optional[Dict[str, List[str]]] = None) -> Dict[str, Any]:
    """Auto-check ornament sheet folders; if prop sheets exist, split + vectorize them.
    merge_radius=None auto-groups detached sparks/accessories (min_side // 64) for big sheets."""
    exts = {".png", ".webp", ".jpg", ".jpeg"}
    found: List[Path] = []
    for d in watch_dirs:
        p = Path(d)
        if p.is_dir():
            for f in sorted(p.iterdir()):
                if f.is_file() and f.suffix.lower() in exts:
                    found.append(f)
    results: List[Dict[str, Any]] = []
    from PIL import Image
    for f in found:
        try:
            im = Image.open(f).convert("RGBA")
        except Exception:
            continue
        mr = int(merge_radius) if merge_radius is not None else max(2, min(im.size) // 64)
        comps = _alpha_components(im, min_area=min_area, merge_radius=mr)
        stem = re.sub(r"[^a-z0-9_]+", "_", f.stem.lower()) or prefix
        use_names = None
        if sheet_names and f.stem in sheet_names:
            use_names = sheet_names[f.stem]
        elif sheet_names:
            for key, val in sheet_names.items():
                if key.lower() == f.stem.lower():
                    use_names = val
                    break
        if names and not use_names:
            use_names = names
        if len(comps) >= 2:
            r = split_sheet(f, out_dir, prefix=stem if prefix == "vtracer" else prefix,
                            min_area=min_area, merge_radius=mr, upscale=upscale,
                            theme=theme, config=config, names=use_names)
            results.append({"file": str(f), "mode": "split_sheet", "merge_radius": mr,
                            "count": r["count"], "entries": r["entries"]})
        else:
            out = Path(out_dir)
            out.mkdir(parents=True, exist_ok=True)
            png_path = out / f"{stem}.png"
            im.save(png_path)
            svg_path = out / f"{stem}.svg"
            r = vectorize_image(png_path, svg_path, config=config, theme=theme, upscale=upscale)
            results.append({"file": str(f), "mode": "single", "merge_radius": mr, "count": 1, "entries": [{
                "id": stem, "png": png_path.name, "svg": svg_path.name, "width": im.width,
                "height": im.height, "colors": r["colors"], "paths": r["paths"]}]})
    return {"ok": True, "watched": [str(d) for d in watch_dirs], "found": len(found),
            "ingested": len(results), "results": results}


def _svg_viewbox(svg: str) -> tuple:
    m = re.search(r'viewBox="\s*([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)\s*"', svg)
    if m:
        return tuple(float(x) for x in m.groups())
    wm = re.search(r'\bwidth="([0-9.]+)"', svg)
    hm = re.search(r'\bheight="([0-9.]+)"', svg)
    w = float(wm.group(1)) if wm else 100.0
    h = float(hm.group(1)) if hm else 100.0
    return (0.0, 0.0, w, h)


def _svg_inner(svg: str) -> str:
    m = re.search(r'<svg\b[^>]*>', svg)
    end = svg.rfind("</svg>")
    if not m or end == -1:
        return svg
    inner = svg[m.end():end]
    return re.sub(r'<title>.*?</title>', '', inner, flags=re.S)


def process_overlays(inner: str, vb: tuple, uid: str, border: float = 18.0) -> Dict[str, str]:
    """Build schematic cutline / white_ink / spot_uv layers over an SVG silhouette."""
    x, y, w, h = vb
    m = max(8.0, border * 1.4)
    box = f'x="{x - m:.2f}" y="{y - m:.2f}" width="{w + 2 * m:.2f}" height="{h + 2 * m:.2f}"'
    defs = []
    groups: Dict[str, str] = {}
    # cutline ring = dilate(alpha, border+5) minus alpha
    defs.append(
        f'<filter id="{uid}_pf_cut" x="-25%" y="-25%" width="150%" height="150%" '
        f'color-interpolation-filters="sRGB">'
        f'<feMorphology in="SourceAlpha" operator="dilate" radius="{border + 5:.2f}" result="d"/>'
        f'<feComposite in="d" in2="SourceAlpha" operator="out" result="ring"/>'
        f'<feFlood flood-color="#E6007A" flood-opacity="0.92" result="col"/>'
        f'<feComposite in="col" in2="ring" operator="in"/></filter>')
    groups["cutline"] = (f'<g data-process="cutline" data-process-kind="schematic" filter="url(#{uid}_pf_cut)">'
                         f'{inner}</g>')
    # dilated white silhouette mask (used by white_ink + spot_uv)
    defs.append(
        f'<filter id="{uid}_pf_dil" x="-25%" y="-25%" width="150%" height="150%" '
        f'color-interpolation-filters="sRGB">'
        f'<feMorphology in="SourceAlpha" operator="dilate" radius="{border:.2f}" result="d"/>'
        f'<feFlood flood-color="#FFFFFF" result="w"/>'
        f'<feComposite in="w" in2="d" operator="in"/></filter>')
    defs.append(f'<mask id="{uid}_pf_mask" maskUnits="userSpaceOnUse" {box}>'
                f'<rect {box} fill="#000000"/>'
                f'<g filter="url(#{uid}_pf_dil)">{inner}</g></mask>')
    defs.append(f'<pattern id="{uid}_pf_hatch" width="10" height="10" patternUnits="userSpaceOnUse" '
                f'patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="10" stroke="#9BB8FF" '
                f'stroke-width="3" opacity="0.62"/></pattern>')
    groups["white_ink"] = (
        f'<g data-process="white_ink" data-process-kind="schematic" mask="url(#{uid}_pf_mask)">'
        f'<rect {box} fill="url(#{uid}_pf_hatch)" opacity="0.70"/></g>')
    # spot uv: glossy circles & streaks clipped by silhouette mask
    spots = []
    cx0, cy0 = x + w * 0.5, y + h * 0.5
    for i in range(5):
        sx = x + w * (0.18 + 0.17 * i)
        sy = y + h * (0.30 + 0.20 * (i % 2))
        r = max(5.0, min(w, h) * 0.075)
        spots.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{r:.1f}" fill="#FFF6A8" opacity="0.85" '
                     f'stroke="#F2C200" stroke-width="1.6"/>'
                     f'<circle cx="{sx - r * 0.30:.1f}" cy="{sy - r * 0.34:.1f}" r="{r * 0.28:.1f}" '
                     f'fill="#FFFFFF" opacity="0.95"/>')
    groups["spot_uv"] = (f'<g data-process="spot_uv" data-process-kind="schematic" mask="url(#{uid}_pf_mask)">'
                         f'{"".join(spots)}</g>')
    return {"defs": "".join(defs), "groups": groups}


def wrap_sticker(svg_or_path: str | Path, output_path: Optional[str | Path] = None, *,
                 border: float = 18.0, shadow: bool = True, processes: Optional[List[str]] = None,
                 uid: str = "stk", padding: Optional[float] = None) -> Dict[str, Any]:
    """Wrap a vector asset with a die-cut white sticker border, shadow and schematic process layers."""
    src = Path(svg_or_path) if isinstance(svg_or_path, (str, Path)) and Path(svg_or_path).is_file() else None
    svg = Path(svg_or_path).read_text(encoding="utf-8") if src else str(svg_or_path)
    inner = _svg_inner(svg)
    x, y, w, h = _svg_viewbox(svg)
    pad = float(padding) if padding is not None else border * 1.65
    vx, vy, vw, vh = x - pad, y - pad, w + pad * 2, h + pad * 2
    defs = []
    defs.append(
        f'<filter id="{uid}_sticker" x="-22%" y="-22%" width="144%" height="144%" '
        f'color-interpolation-filters="sRGB">'
        f'<feMorphology in="SourceAlpha" operator="dilate" radius="{border:.2f}" result="dil"/>'
        f'<feFlood flood-color="#FFFFFF" result="white"/>'
        f'<feComposite in="white" in2="dil" operator="in" result="outline"/>'
        + (
            f'<feGaussianBlur in="dil" stdDeviation="{max(1.0, border * 0.36):.2f}" result="sh_b"/>'
            f'<feOffset in="sh_b" dx="{border * 0.16:.2f}" dy="{border * 0.28:.2f}" result="sh_o"/>'
            f'<feFlood flood-color="#1A1020" flood-opacity="0.30" result="sh_c"/>'
            f'<feComposite in="sh_c" in2="sh_o" operator="in" result="shadow"/>'
            f'<feMerge><feMergeNode in="shadow"/><feMergeNode in="outline"/><feMergeNode in="SourceGraphic"/></feMerge>'
            if shadow else
            f'<feMerge><feMergeNode in="outline"/><feMergeNode in="SourceGraphic"/></feMerge>'
        ) + '</filter>')
    proc_svg = ""
    procs = [p.strip() for p in (processes or []) if p.strip() in ("cutline", "white_ink", "spot_uv")]
    if procs:
        ov = process_overlays(inner, (vx, vy, vw, vh), uid, border)
        defs.append(ov["defs"])
        proc_svg = "".join(ov["groups"][p] for p in procs)
    out_svg = (
        f'<svg xmlns="{SVG_NS}" viewBox="{vx:.2f} {vy:.2f} {vw:.2f} {vh:.2f}" '
        f'width="{vw:.0f}" height="{vh:.0f}" data-kind="ornament" data-asset="sticker" '
        f'data-sticker-border="{border:.1f}" data-processes="{",".join(procs)}">'
        f'<defs>{"".join(defs)}</defs>'
        f'<g data-sticker-wrap="1" filter="url(#{uid}_sticker)">{inner}</g>'
        f'{proc_svg}</svg>')
    if output_path:
        op = Path(output_path)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(out_svg, encoding="utf-8")
    return {"ok": True, "svg": out_svg, "bytes": len(out_svg.encode("utf-8")),
            "viewBox": [vx, vy, vw, vh], "processes": procs}


# ===========================================================================
# R8 — Cel-Vector redraw / semantic slots / visual QA / auto-tune loop
# ===========================================================================
def _set_root_attrs(svg: str, attrs: Dict[str, Any]) -> str:
    m = re.search(r'<svg\b([^>]*)>', svg, flags=re.S)
    if not m:
        return svg
    attr_str = m.group(1)
    for k, v in attrs.items():
        if v is None:
            continue
        val = str(v).replace("&", "&amp;").replace('"', "&quot;")
        pat = re.compile(r'\b' + re.escape(k) + r'="[^"]*"')
        if pat.search(attr_str):
            attr_str = pat.sub(f'{k}="{val}"', attr_str)
        else:
            attr_str += f' {k}="{val}"'
    return svg[:m.start()] + f'<svg{attr_str}>' + svg[m.end():]


def _ensure_svg_viewbox(svg: str) -> str:
    m = re.search(r'<svg\b([^>]*)>', svg, flags=re.S)
    if not m:
        return svg
    attrs = m.group(1)
    if "viewBox=" in attrs:
        return svg
    wm = re.search(r'\bwidth="([0-9.]+)(?:px)?"', attrs)
    hm = re.search(r'\bheight="([0-9.]+)(?:px)?"', attrs)
    if wm and hm:
        attrs2 = attrs + f' viewBox="0 0 {wm.group(1)} {hm.group(1)}"'
        return svg[:m.start()] + f'<svg{attrs2}>' + svg[m.end():]
    return _set_root_attrs(svg, {"viewBox": "0 0 1024 1024"})


def _dilate_mask(mask, k: int = 3):
    import cv2
    import numpy as np
    return cv2.dilate(mask.astype(np.uint8), np.ones((int(k), int(k)), np.uint8), iterations=1).astype(bool)


def _propagate_nearest_rgb(rgb, known, targets, steps: int = 8):
    """Propagate nearest known RGB outward by 8-neighbour dilation (no muddy averaging)."""
    import numpy as np
    out = rgb.copy()
    known = known.copy()
    targets = targets & ~known
    h, w = known.shape
    for _ in range(int(steps)):
        if not (targets & ~known).any():
            break
        progress = False
        for dy, dx in ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            sk = np.zeros_like(known)
            so = np.zeros_like(out)
            ys = slice(max(dy, 0), min(h, h + dy))
            xs = slice(max(dx, 0), min(w, w + dx))
            yt = slice(max(-dy, 0), min(h, h - dy))
            xt = slice(max(-dx, 0), min(w, w - dx))
            sk[ys, xs] = known[yt, xt]
            so[ys, xs] = out[yt, xt]
            upd = targets & ~known & sk
            if upd.any():
                out[upd] = so[upd]
                known[upd] = True
                progress = True
        if not progress:
            break
    return out


def clean_background_rgba(im, clean_bg: str = "auto") -> Tuple[Any, Dict[str, Any]]:
    """Clean transparent / white-background input into a crisp binary-alpha RGBA array.

    `auto`: transparent input -> alpha path; opaque + white corners -> flood-fill white
    background removal from image borders + anti-aliased whitish fringe decontamination.
    White highlights enclosed inside the subject are preserved (border-connected only).
    """
    import numpy as np
    from PIL import Image

    rgba = np.asarray(im.convert("RGBA")).copy()
    h, w = rgba.shape[:2]
    alpha = rgba[..., 3]
    rgb = rgba[..., :3].copy()
    transparent_frac = float((alpha < 250).mean())
    mode_requested = str(clean_bg or "auto").lower()
    if mode_requested not in ("auto", "white", "alpha"):
        mode_requested = "auto"
    stats: Dict[str, Any] = {
        "requested_mode": mode_requested, "mode": "alpha",
        "transparent_input": transparent_frac > 0.01,
        "bg_removed_px": 0, "halo_removed_px": 0, "dehalo_recolored_px": 0,
    }
    mode = mode_requested
    if mode_requested == "auto":
        if transparent_frac > 0.01:
            mode = "alpha"
        else:
            border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]], axis=0)
            mn_b = border.min(axis=1).astype(np.int16)
            ch_b = border.max(axis=1).astype(np.int16) - mn_b
            near_white = float(((mn_b >= 228) & (ch_b <= 30)).mean())
            stats["border_near_white_ratio"] = round(near_white, 4)
            mode = "white" if near_white >= 0.45 else "alpha"
    if mode == "white":
        if transparent_frac > 0.01:
            a = (alpha.astype(np.float32) / 255.0)[..., None]
            rgb = np.clip(rgb.astype(np.float32) * a + 255.0 * (1.0 - a), 0, 255).round().astype(np.uint8)
        mn = rgb.min(axis=2).astype(np.int16)
        chroma = rgb.max(axis=2).astype(np.int16) - mn
        distw = np.sqrt(np.sum((255.0 - rgb.astype(np.float32)) ** 2, axis=2))
        cand = ((mn >= 232) & (chroma <= 24)) | (distw <= 34.0)
        import cv2
        n, lab = cv2.connectedComponents(cand.astype(np.uint8), connectivity=4)
        border_labels = set(np.unique(np.concatenate([lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]]).tolist()))
        border_labels.discard(0)
        bg = np.isin(lab, list(border_labels)) if border_labels else np.zeros((h, w), dtype=bool)
        fg = ~bg
        if int(fg.sum()) < 16:
            # Blank / mis-detected background: return transparent, do not crash.
            out = np.zeros_like(rgba)
            stats.update(mode="white", bg_removed_px=int(h * w), foreground_px=0)
            return out, stats
        # Pixels in the anti-alias band that are still almost pure white become background.
        band0 = fg & _dilate_mask(bg, 5)
        strongly_white = band0 & (mn >= 236) & (chroma <= 22)
        bg |= strongly_white
        fg = ~bg
        stats["halo_removed_px"] = int(strongly_white.sum())
        # Decontaminate remaining whitish fringe pixels from the subject interior.
        band = fg & _dilate_mask(bg, 7)
        whitish = band & (((mn >= 194) & (chroma <= 54)) | (distw <= 84.0))
        interior = fg & ~band
        if int(interior.sum()) < 32:
            interior = fg & ~_dilate_mask(bg, 3)
        if whitish.any() and interior.any():
            propagated = _propagate_nearest_rgb(rgb, interior, whitish | band, steps=10)
            rgb[whitish] = propagated[whitish]
            stats["dehalo_recolored_px"] = int(whitish.sum())
        out = np.zeros_like(rgba)
        out[..., :3][fg] = rgb[fg]
        out[..., 3][fg] = 255
        stats.update(mode="white", bg_removed_px=int(bg.sum()), foreground_px=int(fg.sum()))
        return out, stats
    # alpha path (transparent PNG, or opaque image with unknown background)
    out = rgba.copy()
    if transparent_frac > 0.01:
        fg = alpha >= 128
        out[..., 3] = np.where(fg, 255, 0).astype(np.uint8)
        out[..., :3][~fg] = 0
        stats.update(mode="alpha", bg_removed_px=int((~fg).sum()), foreground_px=int(fg.sum()))
    else:
        out[..., 3] = 255
        stats.update(mode="alpha", bg_removed_px=0, foreground_px=int(h * w))
    return out, stats


def _remove_isolated_specks(rgba, max_area: int = 6) -> Tuple[Any, int, int]:
    """Remove isolated foreground components of 1–6 px without touching subject edges."""
    import cv2
    import numpy as np
    arr = rgba.copy()
    if max_area <= 0:
        return arr, 0, 0
    fg = arr[..., 3] >= 128
    n, labels, stats, _ = cv2.connectedComponentsWithStats(fg.astype(np.uint8), connectivity=8)
    removed_px = 0
    removed_n = 0
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if 0 < area <= int(max_area):
            arr[labels == i, 3] = 0
            removed_px += area
            removed_n += 1
    return arr, removed_px, removed_n


def _hex_metrics(hex_color: str) -> Dict[str, float]:
    L, a, b = _hex_lab(hex_color)
    return {"L": round(L, 2), "a": round(a, 2), "b": round(b, 2),
            "chroma": round(math.hypot(a, b), 2), "hue": round(math.degrees(math.atan2(b, a)) % 360.0, 1)}


def _hue_distance(h1: float, h2: float) -> float:
    d = abs(float(h1) - float(h2)) % 360.0
    return min(d, 360.0 - d)


def _assign_semantic_slots(palette: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Classify quantized colors into highlight/primary/secondary/accent/shadow/line."""
    if not palette:
        return palette
    for e in palette:
        m = _hex_metrics(e["hex"])
        e.update({"L": m["L"], "chroma": m["chroma"], "hue": m["hue"], "lab": [m["L"], m["a"], m["b"]]})
    primary_idx = max(
        range(len(palette)),
        key=lambda i: float(palette[i].get("area_px", 1)) * (0.35 + min(palette[i]["chroma"], 80.0) / 80.0),
    )
    p = palette[primary_idx]
    pL, pC, pH = p["L"], p["chroma"], p["hue"]
    slots: List[str] = [""] * len(palette)
    for i, e in enumerate(palette):
        L, C = e["L"], e["chroma"]
        if i == primary_idx:
            # The dominant chromatic anchor stays "primary" even for high-key pastel palettes.
            slots[i] = "primary"
        elif L <= 26.0 or (L <= 32.0 and C < 20.0):
            slots[i] = "line"
        elif L >= 84.0 or (L >= 77.0 and C < 18.0):
            slots[i] = "highlight"
        elif L < pL - 12.0:
            slots[i] = "shadow"
        elif _hue_distance(e["hue"], pH) >= 34.0 and C >= 20.0:
            slots[i] = "accent"
        elif L >= pL + 10.0 and C <= pC + 8.0:
            slots[i] = "secondary"
        elif L > pL + 4.0:
            slots[i] = "secondary"
        elif L < pL - 5.0:
            slots[i] = "shadow"
        else:
            slots[i] = "primary" if _hue_distance(e["hue"], pH) < 22.0 else "secondary"
    # Guarantee useful semantic coverage when the source has enough distinct tones.
    if "line" not in slots and len(palette) >= 3:
        darkest = min(range(len(palette)), key=lambda i: palette[i]["L"])
        if palette[darkest]["L"] <= 55.0:
            slots[darkest] = "line"
    if "shadow" not in slots and len(palette) >= 4:
        cands = [i for i in range(len(palette)) if slots[i] not in ("highlight", "line")]
        if cands:
            slots[min(cands, key=lambda i: palette[i]["L"])] = "shadow"
    if "secondary" not in slots and len(palette) >= 4:
        cands = [i for i in range(len(palette)) if slots[i] not in ("highlight", "line", "primary")]
        if cands:
            slots[min(cands, key=lambda i: abs(palette[i]["L"] - (pL + 12.0)))] = "secondary"
    for i, e in enumerate(palette):
        e["slot"] = slots[i] or "primary"
    return palette


def _nearest_center_chunks(points, centers):
    import numpy as np
    flat = points.reshape(-1, points.shape[-1]) if points.ndim > 2 else points
    out = np.empty(len(flat), dtype=np.int16)
    step = 80000
    for s in range(0, len(flat), step):
        chunk = flat[s:s + step]
        d2 = ((chunk[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        out[s:s + len(chunk)] = d2.argmin(axis=1)
    return out


def _lab_kmeans_centers(data, k: int, seed: int = 7, iterations: int = 24, sample_limit: int = 60000):
    import numpy as np
    rng = np.random.default_rng(int(seed))
    n = len(data)
    if n > sample_limit:
        sample = data[rng.choice(n, size=sample_limit, replace=False)]
    else:
        sample = data
    if len(sample) == 0:
        return np.zeros((0, 3), dtype=np.float64)
    k = max(1, min(int(k), len(np.unique(sample, axis=0)), len(sample)))
    centers = [sample[int(rng.integers(0, len(sample)))].astype(np.float64).copy()]
    min_d2 = np.full(len(sample), np.inf, dtype=np.float64)
    for _ in range(1, k):
        d2 = ((sample - centers[-1]) ** 2).sum(axis=1)
        min_d2 = np.minimum(min_d2, d2)
        total = float(min_d2.sum())
        if total <= 1e-9:
            centers.append(sample[int(rng.integers(0, len(sample)))].astype(np.float64).copy())
        else:
            idx = int(rng.choice(len(sample), p=min_d2 / total))
            centers.append(sample[idx].astype(np.float64).copy())
    centers = np.asarray(centers, dtype=np.float64)
    for _ in range(int(iterations)):
        labels = _nearest_center_chunks(sample, centers)
        new_centers = centers.copy()
        for j in range(len(centers)):
            sel = labels == j
            if sel.any():
                new_centers[j] = sample[sel].mean(axis=0)
            else:
                d2 = ((sample[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
                new_centers[j] = sample[int(d2.min(axis=1).argmax())]
        shift = float(np.linalg.norm(new_centers - centers, axis=1).max())
        centers = new_centers
        if shift < 0.05:
            break
    return centers


def quantize_cielab(rgba, colors: int = 12, seed: int = 7, return_labels: bool = False) -> Tuple[Any, List[Dict[str, Any]]]:
    """Perceptual CIELAB K-Means quantization -> crisp N-color cel blocks + crisp alpha."""
    import numpy as np
    from PIL import Image
    import acg_color

    arr = np.asarray(rgba, dtype=np.uint8).copy()
    h, w = arr.shape[:2]
    fg = arr[..., 3] >= 128
    if not fg.any():
        raise ValueError("EMPTY_FOREGROUND: no foreground pixels after background cleanup")
    rgb = arr[..., :3]
    fg_rgb = rgb[fg].reshape(-1, 3)
    lab_pixels = acg_color._lab_array(fg_rgb.astype(np.float64)).astype(np.float64)
    k = max(1, min(int(colors), 32))
    centers = _lab_kmeans_centers(lab_pixels, k, seed=seed)
    lab_img = acg_color._lab_array(rgb.astype(np.float64)).astype(np.float64)
    assign = _nearest_center_chunks(lab_img[fg].reshape(-1, 3), centers)
    labels = np.full((h, w), -1, dtype=np.int16)
    labels[fg] = assign
    # Mean sRGB per cluster, dedupe exact hex values.
    merged_labels: Dict[int, int] = {}
    palette: List[Dict[str, Any]] = []
    hex_to_idx: Dict[str, int] = {}
    for j in range(len(centers)):
        sel = labels == j
        area = int(sel.sum())
        if area == 0:
            continue
        mean_rgb = np.clip(np.round(rgb[sel].mean(axis=0)), 0, 255).astype(np.uint8)
        hexv = _rgb_hex(int(mean_rgb[0]), int(mean_rgb[1]), int(mean_rgb[2]))
        if hexv in hex_to_idx:
            idx = hex_to_idx[hexv]
            palette[idx]["area_px"] += area
            merged_labels[j] = idx
            continue
        idx = len(palette)
        hex_to_idx[hexv] = idx
        merged_labels[j] = idx
        palette.append({"hex": hexv, "rgb": [int(v) for v in mean_rgb], "area_px": area})
    # Relabel merged duplicates and compute ratio.
    new_labels = np.full_like(labels, -1)
    for j, idx in merged_labels.items():
        new_labels[labels == j] = idx
    labels = new_labels
    total_fg = max(1, int(fg.sum()))
    # Merge sub-0.2% stray clusters (anti-alias ghost colors) into their nearest clean block.
    if len(palette) > 2:
        changed = True
        guard = 0
        while changed and len(palette) > 2 and guard < 64:
            guard += 1
            changed = False
            areas = [e["area_px"] for e in palette]
            total = max(1, sum(areas))
            for i in sorted(range(len(palette)), key=lambda j: areas[j]):
                if areas[i] / total >= 0.002:
                    break
                lab_i = _hex_lab(palette[i]["hex"])
                candidates = [j for j in range(len(palette)) if j != i]
                near = min(candidates, key=lambda j: sum((_hex_lab(palette[j]["hex"])[q] - lab_i[q]) ** 2 for q in range(3)))
                labels[labels == i] = near
                palette[near]["area_px"] += palette[i]["area_px"]
                labels[labels > i] -= 1
                palette.pop(i)
                changed = True
                break
    for e in palette:
        e["ratio"] = round(e["area_px"] / total_fg, 5)
    _assign_semantic_slots(palette)
    q_rgb = np.zeros_like(rgb)
    q_alpha = np.zeros((h, w), dtype=np.uint8)
    for i, e in enumerate(palette):
        sel = labels == i
        q_rgb[sel] = np.asarray(e["rgb"], dtype=np.uint8)
        q_alpha[sel] = 255
    out = np.dstack([q_rgb, q_alpha])
    if return_labels:
        return out, palette, labels
    return out, palette


def _slot_for_color(hex_color: str, color_slots: Dict[str, str]) -> str:
    key = "#" + str(hex_color).strip().lstrip("#").upper()
    if key in color_slots:
        return color_slots[key]
    return "primary"


def _slots_from_svg_colors(colors: List[str]) -> Dict[str, str]:
    entries = [{"hex": c, "area_px": 100 + i} for i, c in enumerate(colors)]
    _assign_semantic_slots(entries)
    return {e["hex"]: e["slot"] for e in entries}


def _snap_svg_colors_to_palette(svg: str, palette_hexes: Sequence[str]) -> str:
    """Snap every path color to the nearest quantized cel palette color (CIELAB)."""
    if not palette_hexes:
        return svg
    pal = [("" + h.upper()) for h in palette_hexes]
    pal_lab = {c: _hex_lab(c) for c in pal}
    cache: Dict[str, str] = {}

    def nearest(hx: str) -> str:
        if hx in cache:
            return cache[hx]
        if hx in pal_lab:
            cache[hx] = hx
            return hx
        l0 = _hex_lab(hx)
        best = min(pal, key=lambda p: (l0[0] - pal_lab[p][0]) ** 2 + (l0[1] - pal_lab[p][1]) ** 2 + (l0[2] - pal_lab[p][2]) ** 2)
        cache[hx] = best
        return best

    def repl(m: re.Match) -> str:
        attr, hx = m.group(1), "#" + m.group(2).upper()
        return f'{attr}="{nearest(hx)}"'

    return re.sub(r'(fill|stroke)="#([0-9A-Fa-f]{6})"', repl, svg)


_SHAPE_RE = re.compile(r'<(path|rect|circle|ellipse|polygon|polyline)\b[^>]*?(?:/>|>[\s\S]*?</\1\s*>)', re.I)


def _add_shape_slot_attrs(tag: str, slot: str, hexv: str) -> str:
    gt = tag.find(">")
    if gt < 0:
        return tag
    open_tag, tail = tag[:gt + 1], tag[gt + 1:]
    if "data-color-slot=" in open_tag:
        return tag
    self_close = open_tag.rstrip().endswith("/>")
    end = "/>" if self_close else ">"
    core = open_tag[: open_tag.rfind(end)]
    return f'{core} data-color-slot="{slot}" data-color-value="{hexv}"{end}{tail}'


def annotate_semantic_slots(svg: str, color_slots: Optional[Dict[str, str]] = None,
                            group_by_slot: bool = True) -> str:
    """Tag color layers with data-color-slot (and optionally wrap paths in slot groups)."""
    if not color_slots:
        color_slots = _slots_from_svg_colors(extract_colors(svg))
    root = re.search(r'<svg\b([^>]*)>', svg, flags=re.S)
    end_idx = svg.rfind("</svg>")
    if not root or end_idx < 0:
        return svg
    inner = svg[root.end():end_idx]
    matches = list(_SHAPE_RE.finditer(inner))
    if not matches:
        return _ensure_svg_viewbox(svg)
    rest = _SHAPE_RE.sub("", inner)
    can_group = bool(group_by_slot and not rest.strip() and all(
        m.group(1).lower() == "path" for m in matches
    ))
    buckets: Dict[str, List[str]] = {}
    order: List[str] = []
    inplace_parts: List[str] = []
    cursor = 0
    for m in matches:
        tag = m.group(0)
        fm = re.search(r'fill="#([0-9A-Fa-f]{6})"', tag)
        if not fm:
            slot, hexv = "primary", "#000000"
        else:
            hexv = "#" + fm.group(1).upper()
            slot = _slot_for_color(hexv, color_slots)
        new_tag = _add_shape_slot_attrs(tag, slot, hexv)
        if can_group:
            if slot not in buckets:
                buckets[slot] = []
                order.append(slot)
            buckets[slot].append(new_tag)
        else:
            inplace_parts.append(inner[cursor:m.start()])
            inplace_parts.append(new_tag)
            cursor = m.end()
    if can_group:
        new_inner = "".join(
            f'<g data-color-slot="{slot}" data-color-layer="1">{"".join(buckets[slot])}</g>'
            for slot in order
        )
    else:
        inplace_parts.append(inner[cursor:])
        new_inner = "".join(inplace_parts)
    attrs = {
        "data-semantic-slots": "1",
        "data-color-slot-scheme": ",".join(SLOT_NAMES),
        "data-path-count": len(re.findall(r'<path\b', svg, flags=re.I)),
        "data-color-count": len(extract_colors(svg)),
    }
    out = svg[:root.end()] + new_inner + svg[end_idx:]
    out = _set_root_attrs(out, attrs)
    return _ensure_svg_viewbox(out)


def prune_tiny_paths(svg: str, min_numeric_span: float = 0.8) -> Tuple[str, int]:
    """Drop degenerate/tiny paths left by tracing (conservative numeric bbox guard)."""
    count = 0

    def repl(m: re.Match) -> str:
        nonlocal count
        tag = m.group(0)
        dm = re.search(r'\bd="([^"]*)"', tag)
        if not dm:
            return tag
        nums = [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?', dm.group(1))]
        if len(nums) < 4:
            count += 1
            return ""
        xs = nums[0::2]
        ys = nums[1::2]
        span = max(max(xs) - min(xs), max(ys) - min(ys))
        if span < float(min_numeric_span) and max(abs(v) for v in nums) < 6.0:
            count += 1
            return ""
        return tag

    out = re.sub(r'<path\b[^>]*?/>', repl, svg, flags=re.S)
    return out, count


def _find_browser_executable() -> str:
    env = os.environ.get("VB_BROWSER_PATH", "").strip()
    if env and os.path.isfile(env):
        return env
    candidates: List[str] = []
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import _paths  # type: ignore
        for fn in (getattr(_paths, "find_chrome", None), getattr(_paths, "find_edge", None)):
            if fn:
                try:
                    val = fn()
                    if val:
                        candidates.append(str(val))
                except Exception:
                    pass
    except Exception:
        pass
    candidates += [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        mp = Path(local) / "ms-playwright"
        if mp.is_dir():
            for pat in ("chromium-*/chrome-win64/chrome.exe", "chromium-*/chrome-win/chrome.exe"):
                candidates += [str(p) for p in sorted(mp.glob(pat), reverse=True)]
    for name in ("google-chrome", "chromium", "chromium-browser", "msedge"):
        w = shutil.which(name)
        if w:
            candidates.append(w)
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return ""


def rasterize_svg(svg_text: str, width: int, height: int, scale: int = 1):
    """Rasterize an SVG string via headless Chromium/Chrome/Edge to a transparent PIL image."""
    import base64
    from PIL import Image
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(f"PLAYWRIGHT_REQUIRED: {exc}") from exc
    clean = re.sub(r'<\?xml[^>]*\?>', '', svg_text or '', flags=re.I).strip()
    b64 = base64.b64encode(clean.encode("utf-8")).decode("ascii")
    html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
        "html,body{margin:0;padding:0;background:transparent;overflow:hidden}"
        f"#wrap{{display:block;width:{int(width)}px;height:{int(height)}px;line-height:0}}"
        f"#wrap img{{display:block;width:{int(width)}px;height:{int(height)}px}}"
        "</style></head><body><div id='wrap'>"
        f"<img id='pic' src='data:image/svg+xml;base64,{b64}'></div></body></html>"
    )
    exe = _find_browser_executable()
    launch_order: List[Optional[str]] = ([exe] if exe else []) + [None]
    last_err: Optional[Exception] = None
    png_bytes: Optional[bytes] = None
    with sync_playwright() as pw:
        for candidate in launch_order:
            try:
                kw: Dict[str, Any] = {"headless": True, "args": ["--no-sandbox", "--disable-gpu"]}
                if candidate:
                    kw["executable_path"] = candidate
                browser = pw.chromium.launch(**kw)
                try:
                    page = browser.new_page(viewport={"width": int(width), "height": int(height)},
                                            device_scale_factor=max(1, int(scale)))
                    page.set_content(html)
                    try:
                        page.wait_for_function("() => { const i=document.getElementById('pic'); return i && i.complete && i.naturalWidth>0; }", timeout=5000)
                    except Exception:
                        pass
                    page.wait_for_timeout(120)
                    png_bytes = page.locator("#wrap").screenshot(omit_background=True)
                finally:
                    browser.close()
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                continue
    if png_bytes is None:
        raise RuntimeError(f"SVG_RASTERIZE_FAILED: {last_err}")
    return Image.open(io.BytesIO(png_bytes)).convert("RGBA")


def _load_clean_reference(reference_path: str | Path, clean_bg: str = "auto"):
    from PIL import Image
    if not Path(reference_path).is_file():
        raise FileNotFoundError(f"reference image not found: {reference_path}")
    cleaned, _ = clean_background_rgba(Image.open(reference_path), clean_bg)
    return cleaned


def qa_svg(svg_or_path: str | Path, reference_path: str | Path, *,
           thresholds: Optional[Dict[str, float]] = None, colors_hint: Optional[int] = None,
           speckle_hint: Optional[int] = None, clean_bg: str = "auto",
           render_out: Optional[str | Path] = None) -> Dict[str, Any]:
    """Pixel-level QA: IoU, CIELAB mean delta, path/color count, edge halo + tuning advice."""
    import numpy as np
    import acg_color

    th: Dict[str, float] = dict(QA_DEFAULTS)
    if thresholds:
        for k, v in thresholds.items():
            if v is not None:
                th[k] = float(v)
    svg_is_path = isinstance(svg_or_path, (str, Path)) and Path(svg_or_path).is_file()
    svg_text = Path(svg_or_path).read_text(encoding="utf-8") if svg_is_path else str(svg_or_path)
    ref = _load_clean_reference(reference_path, clean_bg=clean_bg)
    ref_h, ref_w = ref.shape[:2]
    scale = min(1.0, 1400.0 / float(max(ref_w, ref_h)))
    rw = max(1, int(round(ref_w * scale)))
    rh = max(1, int(round(ref_h * scale)))
    if (rw, rh) != (ref_w, ref_h):
        from PIL import Image
        ref = np.asarray(Image.fromarray(ref, "RGBA").resize((rw, rh), Image.Resampling.LANCZOS))
    rendered_img = rasterize_svg(svg_text, rw, rh, scale=1)
    if render_out:
        rp = Path(render_out)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rendered_img.save(rp)
    rend = np.asarray(rendered_img, dtype=np.uint8).copy()
    if rend.shape[0] != rh or rend.shape[1] != rw:
        from PIL import Image
        rend = np.asarray(Image.fromarray(rend, "RGBA").resize((rw, rh), Image.Resampling.LANCZOS))
    ref_mask = ref[..., 3] >= 64
    svg_mask = rend[..., 3] >= 64
    inter = int((ref_mask & svg_mask).sum())
    union = int((ref_mask | svg_mask).sum())
    iou = float(inter / union) if union > 0 else 0.0
    common = ref_mask & svg_mask
    if common.any():
        lab_r = acg_color._lab_array(rend[..., :3][common].astype(np.float64))
        lab_t = acg_color._lab_array(ref[..., :3][common].astype(np.float64))
        mean_lab_delta = float(np.linalg.norm(lab_r - lab_t, axis=1).mean())
    else:
        mean_lab_delta = 100.0
    # Edge halo: opaque edge-band pixels that turn desaturated gray/white/dirty vs subject color.
    nearest_ref_rgb = _propagate_nearest_rgb(ref[..., :3].copy(), ref_mask, np.ones_like(ref_mask, dtype=bool), steps=8)
    inner_boundary = svg_mask & _dilate_mask(~svg_mask, 5)
    overshoot = svg_mask & ~_dilate_mask(ref_mask, 5)
    edge_band = (inner_boundary | overshoot) & (rend[..., 3] >= 160)
    edge_band_px = int(edge_band.sum())
    halo_px = 0
    if edge_band_px > 0:
        lab_r = acg_color._lab_array(rend[..., :3][edge_band].astype(np.float64))
        lab_t = acg_color._lab_array(nearest_ref_rgb[edge_band].astype(np.float64))
        cr = np.hypot(lab_r[:, 1], lab_r[:, 2])
        ct = np.hypot(lab_t[:, 1], lab_t[:, 2])
        de = np.linalg.norm(lab_r - lab_t, axis=1)
        dl = lab_r[:, 0] - lab_t[:, 0]
        halo = (ct > 24.0) & (cr < 18.0) & (((dl > 10.0) & (de > 20.0)) | (de > 26.0))
        halo_px = int(halo.sum())
    edge_halo_ratio = float(halo_px / edge_band_px) if edge_band_px > 0 else 0.0
    path_count = len(re.findall(r'<path\b', svg_text, flags=re.I))
    colors = extract_layer_colors(svg_text)
    color_count = len(colors)
    issues: List[str] = []
    suggestions: List[str] = []
    suggested_params: Dict[str, Any] = {}
    if iou < th["min_iou"]:
        issues.append("iou_low")
        new_speckle = max(2, int(speckle_hint if speckle_hint is not None else 16) - 4)
        suggested_params["speckle"] = new_speckle
        suggested_params["length_threshold"] = 3.0
        suggestions.append(
            f"轮廓重合度 iou={iou:.4f} < {th['min_iou']:.2f}：降低 --speckle（建议 {new_speckle}）或降低 length_threshold 以保留更完整的轮廓。"
        )
    if mean_lab_delta > th["max_mean_lab_delta"]:
        issues.append("color_delta_high")
        new_colors = min(16, int(colors_hint if colors_hint is not None else max(color_count, 8)) + 2)
        suggested_params["colors"] = new_colors
        suggestions.append(
            f"色彩平均色差 mean_lab_delta={mean_lab_delta:.2f} > {th['max_mean_lab_delta']:.1f}：提高 --colors（建议 {new_colors}）以保留更多中间色块。"
        )
    if path_count > th["max_paths"]:
        issues.append("paths_exceeded")
        new_speckle = min(48, int(speckle_hint if speckle_hint is not None else 16) + 6)
        suggested_params["speckle"] = new_speckle
        suggested_params["length_threshold"] = 5.5
        suggestions.append(
            f"碎路径过多 path_count={path_count} > {int(th['max_paths'])}：调高 --speckle（建议 {new_speckle}）或提高 length_threshold 合并细小色块。"
        )
    if color_count > th["max_color_count"]:
        issues.append("color_count_exceeded")
        new_colors = min(16, int(colors_hint if colors_hint is not None else max(color_count, 8)))
        suggested_params["colors"] = min(new_colors, int(th["max_color_count"]))
        suggestions.append(
            f"颜色层数 color_count={color_count} > {int(th['max_color_count'])}：降低 --colors 并提高 --speckle 去除碎色层。"
        )
    if edge_halo_ratio > th["max_edge_halo_ratio"]:
        issues.append("edge_halo_high")
        suggested_params["clean_bg"] = "white"
        suggestions.append(
            f"边缘脏灰/白晕比例 edge_halo_ratio={edge_halo_ratio:.4f} > {th['max_edge_halo_ratio']:.3f}：使用 --clean-bg white 并启用白晕去污染，检查输入是否含不透明白底。"
        )
    passed = not issues
    return {
        "ok": True, "svg": str(svg_or_path) if svg_is_path else "<inline>",
        "reference": str(reference_path),
        "render_size": [rw, rh], "qa_scale": round(scale, 4),
        "iou": round(iou, 6), "mean_lab_delta": round(mean_lab_delta, 4),
        "path_count": path_count, "color_count": color_count,
        "edge_halo_ratio": round(edge_halo_ratio, 6),
        "edge_band_pixels": edge_band_px, "halo_pixels": halo_px,
        "pass": bool(passed), "issues": issues,
        "suggestions": suggestions, "suggested_params": suggested_params,
        "thresholds": th,
        "metrics": {
            "silhouette_target_px": int(ref_mask.sum()), "silhouette_svg_px": int(svg_mask.sum()),
            "intersection_px": inter, "union_px": union,
            "colors": colors[:32],
            "render_out": str(render_out) if render_out else "",
        },
    }


def _parse_bool_flag(val: str) -> bool:
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def _param_list_from_suggestions(qa: Dict[str, Any], params: Dict[str, Any], th: Dict[str, float]) -> Dict[str, Any]:
    """Derive next-round redraw params from QA feedback (bounded, deterministic)."""
    p = dict(params)
    issues = set(qa.get("issues") or [])
    if "paths_exceeded" in issues:
        p["speckle"] = min(48, int(p.get("speckle", 16)) + 6)
        p["length_threshold"] = round(min(12.0, float(p.get("length_threshold", 4.0)) + 1.2), 2)
    if "color_delta_high" in issues or "color_count_exceeded" in issues:
        p["colors"] = min(16, int(p.get("colors", 10)) + 2)
    if "iou_low" in issues and "paths_exceeded" not in issues:
        p["speckle"] = max(2, int(p.get("speckle", 16)) - 4)
        p["length_threshold"] = round(max(1.5, float(p.get("length_threshold", 4.0)) - 1.0), 2)
        p["corner_threshold"] = max(25, int(p.get("corner_threshold", 60)) - 8)
    if "edge_halo_high" in issues:
        if str(p.get("clean_bg", "auto")) != "white":
            p["clean_bg"] = "white"
        else:
            p["speckle"] = min(48, int(p.get("speckle", 16)) + 4)
    # color_count_exceeded just needs fewer colors, not speckle; keep other feedback intact.
    return p


def _qa_score(qa: Dict[str, Any], th: Dict[str, float]) -> Tuple[int, float, int, float]:
    def ex(v: float, limit: float) -> float:
        return max(0.0, float(v) - float(limit))
    path_over = ex(qa.get("path_count", 0), th["max_paths"]) / max(1.0, th["max_paths"])
    delta_over = ex(qa.get("mean_lab_delta", 0.0), th["max_mean_lab_delta"]) / max(1.0, th["max_mean_lab_delta"])
    color_over = ex(qa.get("color_count", 0), th["max_color_count"]) / max(1.0, th["max_color_count"])
    halo_over = ex(qa.get("edge_halo_ratio", 0.0), th["max_edge_halo_ratio"])
    iou_short = ex(th["min_iou"], qa.get("iou", 0.0))
    quality = float(qa.get("iou", 0.0)) * 2.0 - iou_short * 4.0 - path_over * 0.8 - delta_over * 0.6 - color_over * 0.5 - halo_over * 2.0
    return (1 if qa.get("pass") else 0, round(quality, 6), -int(qa.get("path_count", 0)), -float(qa.get("mean_lab_delta", 0.0)))


def _omnisvg_probe() -> Tuple[bool, str]:
    try:
        bridge = str(ROOT / "scripts")
        if bridge not in sys.path:
            sys.path.insert(0, bridge)
        import _runtime  # type: ignore
        probe = _runtime.probe_omnisvg(check_endpoint=False)
        return bool(probe.get("available")), str(probe.get("ready_reason") or probe.get("status") or "")
    except Exception as exc:  # noqa: BLE001
        return False, f"probe failed: {type(exc).__name__}: {exc}"


def _delegate_omnisvg(image_path: Path, out_svg: Path, timeout: float = 180.0) -> Tuple[Optional[str], str]:
    bridge = ROOT / "scripts" / "omnisvg_bridge.py"
    if not bridge.is_file():
        return None, "omnisvg_bridge.py not found"
    cmd = [sys.executable, str(bridge), "generate", "--task", "image-to-svg",
           "--image", str(image_path), "--out", str(out_svg), "--timeout", str(timeout)]
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout + 30, env=env)
    except Exception as exc:  # noqa: BLE001
        return None, f"omnisvg delegate failed: {type(exc).__name__}: {exc}"
    payload: Dict[str, Any] = {}
    for line in reversed((proc.stdout or "").strip().splitlines()):
        try:
            payload = json.loads(line)
            break
        except Exception:
            continue
    if proc.returncode == 0 and payload.get("used_engine") == "omnisvg" and out_svg.is_file():
        return out_svg.read_text(encoding="utf-8", errors="replace"), ""
    detail = payload.get("reason") or payload.get("detail") or payload.get("error") or (proc.stderr or "")[-300:]
    return None, f"omnisvg bridge returned fallback/error (exit {proc.returncode}): {detail}"


# ===========================================================================
# R9 — Cel-Vector smooth blend: sharp outer clip + fitted directional gradients + interior feathering
# ===========================================================================
def _fmt_num(v: float) -> str:
    s = f"{float(v):.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _closed_catmull_path(pts, tension: float = 0.5) -> str:
    """Closed Catmull-Rom spline through contour points as cubic Bezier path data."""
    n = len(pts)
    if n < 3:
        return ""
    parts = [f"M{_fmt_num(pts[0][0])} {_fmt_num(pts[0][1])}"]
    k = tension / 3.0
    for i in range(n):
        p0 = pts[(i - 1) % n]
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        p3 = pts[(i + 2) % n]
        c1x = p1[0] + (p2[0] - p0[0]) * k
        c1y = p1[1] + (p2[1] - p0[1]) * k
        c2x = p2[0] - (p3[0] - p1[0]) * k
        c2y = p2[1] - (p3[1] - p1[1]) * k
        parts.append(f"C{_fmt_num(c1x)} {_fmt_num(c1y)} {_fmt_num(c2x)} {_fmt_num(c2y)} "
                     f"{_fmt_num(p2[0])} {_fmt_num(p2[1])}")
    parts.append("Z")
    return " ".join(parts)


def _silhouette_path_from_binary(mask, *, eps_scale: float = 1.0, min_area: float = 1.0) -> Tuple[str, int]:
    """Turn a binary foreground mask into smooth evenodd path data on the true pixel-union boundary.

    OpenCV contour points sit on pixel centres in index space; SVG pixel centres are at i+0.5.
    We shift by +0.5 and offset the contour 0.55px toward the transparent side along its vertex
    normals, so paths land on the true pixel-union boundary (no shaved outer line / no halo).
    R10 gradient mode reuses this helper for iso-contour/alpha-ramp masks with a wider eps and
    a contour area filter (defaults keep R9 output byte-identical).
    """
    import cv2
    import numpy as np
    mask = (np.asarray(mask) > 0).astype(np.uint8)
    h, w = mask.shape[:2]
    contours, _hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    eps = max(0.35, min(h, w) / 1500.0) * max(0.2, float(eps_scale))
    min_a = max(1.0, float(min_area))
    parts: List[str] = []
    for c in contours:
        if len(c) < 3 or cv2.contourArea(c) < min_a:
            continue
        approx = cv2.approxPolyDP(c, eps, True).reshape(-1, 2).astype(np.float32)
        if len(approx) < 3:
            continue
        pts = approx + 0.5
        n = len(pts)
        normals = np.zeros_like(pts)
        for i in range(n):
            prev = pts[(i - 1) % n]
            cur = pts[i]
            nxt = pts[(i + 1) % n]
            e1 = cur - prev
            e2 = nxt - cur
            n1 = np.array([e1[1], -e1[0]], dtype=np.float32)
            n2 = np.array([e2[1], -e2[0]], dtype=np.float32)
            l1 = float(np.linalg.norm(n1)); l2 = float(np.linalg.norm(n2))
            nn = (n1 / l1 if l1 > 1e-6 else 0.0) + (n2 / l2 if l2 > 1e-6 else 0.0)
            ln = float(np.linalg.norm(nn))
            if ln > 1e-6:
                normals[i] = nn / ln

        def _outside_score(sign: float) -> float:
            cand = pts + sign * normals
            ix = np.clip(np.round(cand[:, 0] - 0.5).astype(np.int32), 0, w - 1)
            iy = np.clip(np.round(cand[:, 1] - 0.5).astype(np.int32), 0, h - 1)
            inside_domain = (cand[:, 0] >= 0.0) & (cand[:, 0] <= w) & (cand[:, 1] >= 0.0) & (cand[:, 1] <= h)
            vals = mask[iy, ix]
            outside = (vals == 0) | (~inside_domain)
            return float(outside.mean())

        sign = 1.0 if _outside_score(1.0) >= _outside_score(-1.0) else -1.0
        pts = pts + sign * 0.55 * normals
        seg = _closed_catmull_path(pts)
        if seg:
            parts.append(seg)
    return " ".join(parts), len(parts)


def _outer_clip_path_from_mask(cleaned) -> Tuple[str, int]:
    """Fit the cleaned preprocessed alpha silhouette into one smooth evenodd path (outer + holes)."""
    import numpy as np
    return _silhouette_path_from_binary((np.asarray(cleaned)[..., 3] >= 128).astype(np.uint8))


def _tag_set_attr(tag: str, name: str, value: str) -> str:
    # Require a real whitespace boundary so `id` never collides with `data-gradient-id` / `data-color-slot`.
    pat = re.compile(r'(^|\s)' + re.escape(name) + r'="[^"]*"')
    if pat.search(tag):
        return pat.sub(lambda m: f'{m.group(1)}{name}="{value}"', tag, count=1)
    idx = tag.rfind("/>")
    if idx >= 0:
        return tag[:idx].rstrip() + f' {name}="{value}"/>'
    idx = tag.rfind(">")
    if idx < 0:
        return tag
    return tag[:idx] + f' {name}="{value}"' + tag[idx:]


_PATH_PAIR_RE = re.compile(r'(-?\d+(?:\.\d+)?)[,\s]+(-?\d+(?:\.\d+)?)')


def _path_bbox_from_d(d: str) -> Optional[Tuple[float, float, float, float]]:
    pairs = _PATH_PAIR_RE.findall(d or "")
    if not pairs:
        return None
    xs = [float(a) for a, _ in pairs]
    ys = [float(b) for _, b in pairs]
    return min(xs), min(ys), max(xs), max(ys)


_SMOOTH_FEATHER: Dict[str, Tuple[float, float]] = {
    # slot -> (feGaussianBlur stdDeviation, layer opacity) — restrained, inside 1.2–2.2 / 0.82–0.94.
    "primary": (1.2, 0.94),
    "secondary": (1.45, 0.92),
    "accent": (1.6, 0.90),
    "shadow": (1.8, 0.90),
    "highlight": (2.1, 0.92),
}


def _smoothify_cel_svg(svg_flat: str, cleaned, q_rgba, palette: List[Dict[str, Any]], labels,
                       *, input_name: str = "", seed: int = 7) -> Tuple[str, Dict[str, Any]]:
    """R9 cel-vector upgrade: keep the outer silhouette 100% crisp via one clipPath, replace
    every non-line flat fill with a source-fitted directional linearGradient, feather interior
    shading faces inside the clip, and keep `line` arts crisp on top."""
    import cv2
    import numpy as np
    import acg_color as _ac
    rm = re.search(r'<svg\b[^>]*>', svg_flat, flags=re.S)
    end = svg_flat.rfind("</svg>")
    if not rm or end < 0:
        return svg_flat, {"applied": False, "reason": "no_svg_root"}
    inner = svg_flat[rm.end():end]
    slot_groups: List[Tuple[str, List[str]]] = []
    for gm in re.finditer(r'<g\b[^>]*data-color-slot="([a-z]+)"[^>]*>(.*?)</g>', inner, flags=re.S):
        slot = gm.group(1)
        tags = re.findall(r'<path\b[^>]*?(?:/>|>\s*</path>)', gm.group(2), flags=re.S)
        if tags:
            slot_groups.append((slot, tags))
    if not slot_groups:
        return svg_flat, {"applied": False, "reason": "no_slot_groups"}
    cleaned = np.asarray(cleaned)
    h, w = cleaned.shape[:2]
    fg = cleaned[..., 3] >= 128
    if not fg.any():
        return svg_flat, {"applied": False, "reason": "empty_mask"}
    clip_d, clip_contours = _outer_clip_path_from_mask(cleaned)
    if not clip_d:
        return svg_flat, {"applied": False, "reason": "empty_clip"}
    digest = hashlib.sha1(f"{input_name}:{int(seed)}:{w}x{h}".encode("utf-8")).hexdigest()[:6]
    uid = f"cel_{digest}"
    clip_id = f"{uid}_outer_clip"

    pal_hex_to_idx: Dict[str, int] = {}
    pal_slot: Dict[str, str] = {}
    for i, e in enumerate(palette):
        hx = str(e.get("hex", "")).upper()
        if hx.startswith("#"):
            pal_hex_to_idx[hx] = i
            pal_slot[hx] = str(e.get("slot", "primary"))
    # Base silhouette colour: dominant primary-slot quantized colour.
    prim_entries = [e for e in palette if e.get("slot") == "primary"] or list(palette)
    base_entry = max(prim_entries, key=lambda e: float(e.get("area_px", 0))) if prim_entries else None
    base_hex = str(base_entry["hex"]).upper() if base_entry else "#FF6F95"

    # Source luminance gradient field (unquantized original cleaned RGBA).
    lab_flat = _ac._lab_array(cleaned[..., :3].reshape(-1, 3).astype(np.float64)).reshape(h, w, 3).astype(np.float32)
    L = lab_flat[..., 0]
    sig_l = max(1.4, min(h, w) / 240.0)
    L_s = cv2.GaussianBlur(L, (0, 0), sig_l)
    gx = cv2.Sobel(L_s, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(L_s, cv2.CV_32F, 0, 1, ksize=3)
    if fg.any():
        fg_x = float(gx[fg].mean())
        fg_y = float(gy[fg].mean())
        fgn = math.hypot(fg_x, fg_y)
        global_dir = (fg_x / fgn, fg_y / fgn) if fgn > 1e-5 else (-0.6, -0.8)
    else:
        global_dir = (-0.6, -0.8)
    src_rgb = cleaned[..., :3].astype(np.float32)

    label_cache: Dict[str, np.ndarray] = {}

    def color_mask(hexv: str) -> np.ndarray:
        key = hexv.upper()
        if key in label_cache:
            return label_cache[key]
        idx = pal_hex_to_idx.get(key)
        if idx is not None and labels is not None:
            m = (labels == idx) & fg
        else:
            r, g, b = _hex_rgb(key)
            m = (q_rgba[..., :3] == np.array([r, g, b], dtype=np.uint8)).all(axis=-1) & fg
        label_cache[key] = m
        return m

    grad_defs: List[str] = []
    path_defs: List[str] = []
    crisp_uses: List[str] = []
    nonline_groups: List[str] = []
    used_slots: List[str] = []
    feathered_slots: List[str] = []
    line_tags_all: List[str] = []
    smooth_paths = 0
    line_paths = 0
    gradient_meta: List[Dict[str, Any]] = []
    stop_offsets = [0, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100]
    stop_tones = ["light", "light-2", "light-1", "mid-light", "mid", "mid-deep", "deep-1", "deep-2", "deep"]

    for slot, tags in slot_groups:
        if slot == "line":
            for tag in tags:
                line_paths += 1
                line_tags_all.append(_tag_set_attr(tag, "data-blend-role", "crisp-line"))
            continue
        used_slots.append(slot)
        out_uses: List[str] = []
        for tag in tags:
            pid = f"{uid}_p{smooth_paths}"
            fm = re.search(r'fill="#([0-9A-Fa-f]{6})"', tag)
            gradient_made = False
            if fm:
                base_hex_p = "#" + fm.group(1).upper()
                full_mask = color_mask(base_hex_p)
                if int(full_mask.sum()) >= 1:
                    # Prefer the pixels inside this path's own bbox so each path gets a dedicated gradient.
                    sub = full_mask
                    dm = re.search(r'\bd="([^"]*)"', tag)
                    bbox = _path_bbox_from_d(dm.group(1)) if dm else None
                    if bbox is not None:
                        x0, y0, x1, y1 = bbox
                        pad = 2.5
                        bx0 = max(0, int(math.floor(x0 - pad)))
                        by0 = max(0, int(math.floor(y0 - pad)))
                        bx1 = min(w, int(math.ceil(x1 + pad)) + 1)
                        by1 = min(h, int(math.ceil(y1 + pad)) + 1)
                        if bx1 > bx0 and by1 > by0:
                            box_mask = np.zeros_like(full_mask)
                            box_mask[by0:by1, bx0:bx1] = full_mask[by0:by1, bx0:bx1]
                            if int(box_mask.sum()) >= max(12, int(0.12 * int(full_mask.sum()))):
                                sub = box_mask
                    ys, xs = np.nonzero(sub)
                    if len(xs) < 4:
                        ys, xs = np.nonzero(full_mask)
                    if len(xs) >= 4:
                        # Robust luminance-plane fit on interior pixels (avoids boundary-Sobel noise):
                        # L(x,y) ~= a*x + b*y + c -> gradient direction (a, b) toward brighter pixels.
                        use_mask = sub
                        er = cv2.erode(sub.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
                        if int(er.sum()) >= max(24, int(0.25 * int(sub.sum()))):
                            use_mask = er
                        ys2, xs2 = np.nonzero(use_mask)
                        if len(xs2) < 4:
                            ys2, xs2 = ys, xs
                        A = np.column_stack([
                            xs2.astype(np.float64), ys2.astype(np.float64),
                            np.ones(len(xs2), dtype=np.float64),
                        ])
                        Lv = L[ys2, xs2].astype(np.float64)
                        try:
                            coef, *_ = np.linalg.lstsq(A, Lv, rcond=None)
                            dx, dy = float(coef[0]), float(coef[1])
                            dn = math.hypot(dx, dy)
                        except Exception:
                            dx = dy = 0.0
                            dn = 0.0
                        if dn < 1e-5:
                            dx, dy = global_dir
                        else:
                            dx, dy = dx / dn, dy / dn
                        tvals = xs.astype(np.float32) * dx + ys.astype(np.float32) * dy
                        n_stops = len(stop_offsets)
                        edges = np.percentile(tvals, np.linspace(0, 100, n_stops + 1))
                        if float(edges[-1] - edges[0]) < 1e-3:
                            bin_idx = np.zeros(len(tvals), dtype=np.int32)
                        else:
                            bin_idx = np.digitize(tvals, edges[1:-1]).astype(np.int32)
                            bin_idx = np.clip(bin_idx, 0, n_stops - 1)
                        bin_colors: List[str] = []
                        for bi in range(n_stops):
                            bsel = bin_idx == bi
                            if not bsel.any():
                                bsel = np.abs(tvals - float(edges[bi])) <= max(1.0, float(edges[-1] - edges[0]) * 0.06)
                            if not bsel.any():
                                bin_colors.append(base_hex_p)
                                continue
                            rgb_mean = src_rgb[ys[bsel], xs[bsel]].mean(axis=0)
                            bin_colors.append(_rgb_hex(int(round(float(rgb_mean[0]))),
                                                      int(round(float(rgb_mean[1]))),
                                                      int(round(float(rgb_mean[2])))))
                        L_low_bin = _hex_lab(bin_colors[0])[0]
                        L_hi_bin = _hex_lab(bin_colors[-1])[0]
                        if L_low_bin <= L_hi_bin:
                            stops_cols = list(reversed(bin_colors))
                            start_t, end_t = float(tvals.max()), float(tvals.min())
                        else:
                            stops_cols = list(bin_colors)
                            start_t, end_t = float(tvals.min()), float(tvals.max())
                        if abs(start_t - end_t) < 1e-3:
                            start_t += 0.5
                            end_t -= 0.5
                        cx = float(xs.mean())
                        cy = float(ys.mean())
                        tc = cx * dx + cy * dy
                        x1 = cx + (start_t - tc) * dx
                        y1 = cy + (start_t - tc) * dy
                        x2 = cx + (end_t - tc) * dx
                        y2 = cy + (end_t - tc) * dy
                        gid = f"{uid}_g{len(grad_defs)}"
                        stops_xml = "".join(
                            f'<stop offset="{_fmt_num(stop_offsets[si])}%" stop-color="{stops_cols[si]}" '
                            f'data-color-slot="{slot}" data-stop-tone="{stop_tones[si]}"/>'
                            for si in range(n_stops)
                        )
                        grad_defs.append(
                            f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" '
                            f'x1="{_fmt_num(x1)}" y1="{_fmt_num(y1)}" x2="{_fmt_num(x2)}" y2="{_fmt_num(y2)}" '
                            f'data-color-slot="{slot}" data-color-base="{base_hex_p}" '
                            f'data-gradient-fit="source-luminance-plane" data-stop-count="{n_stops}" '
                            f'data-luma-bright="{L_hi_bin:.1f}" data-luma-dark="{L_low_bin:.1f}">{stops_xml}</linearGradient>'
                        )
                        nt = _tag_set_attr(tag, "fill", f"url(#{gid})")
                        nt = _tag_set_attr(nt, "data-color-base", base_hex_p)
                        nt = _tag_set_attr(nt, "data-gradient-id", gid)
                        nt = _tag_set_attr(nt, "data-blend-role", "directional-gradient-block")
                        gradient_made = True
                        gradient_meta.append({
                            "path_slot": slot, "base": base_hex_p,
                            "bright": stops_cols[0], "dark": stops_cols[-1],
                            "gradient_id": gid, "pixels": int(len(xs)),
                            "dir": [round(dx, 3), round(dy, 3)],
                        })
            if not gradient_made:
                nt = _tag_set_attr(tag, "data-blend-role", "flat-fallback-block")
            nt = _tag_set_attr(nt, "id", pid)
            path_defs.append(nt)
            out_uses.append(f'<use href="#{pid}"/>')
            crisp_uses.append(f'<use href="#{pid}"/>')
            smooth_paths += 1
        sd, op = _SMOOTH_FEATHER.get(slot, (1.4, 0.92))
        feathered_slots.append(slot)
        nonline_groups.append(
            f'<g data-color-slot="{slot}" data-color-layer="1" data-blend-role="feathered-gradient-layer" '
            f'clip-path="url(#{clip_id})" filter="url(#{uid}_feather_{slot})" opacity="{_fmt_num(op)}">'
            f'{"".join(out_uses)}</g>'
        )

    filter_defs: List[str] = []
    for slot in feathered_slots:
        sd, _op = _SMOOTH_FEATHER.get(slot, (1.4, 0.92))
        filter_defs.append(
            f'<filter id="{uid}_feather_{slot}" filterUnits="userSpaceOnUse" '
            f'x="-24" y="-24" width="{w + 48}" height="{h + 48}" color-interpolation-filters="sRGB">'
            f'<feGaussianBlur stdDeviation="{_fmt_num(sd)}"/></filter>'
        )
    # Crisp outer edge ring: keep a narrow boundary band (5px erosion radius) unfiltered & opaque so
    # the silhouette / fine rim colours stay razor sharp while only interior transitions are feathered.
    mask_u8 = (cleaned[..., 3] >= 128).astype(np.uint8)
    edge_k = max(3, int(round(min(h, w) / 120.0)))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * edge_k + 1, 2 * edge_k + 1))
    eroded = cv2.erode(mask_u8, kernel)
    inner_d, _inner_n = _silhouette_path_from_binary(eroded) if int(eroded.sum()) > 0 else ("", 0)
    ring_mask = (
        f'<mask id="{uid}_edge_ring" maskUnits="userSpaceOnUse" x="0" y="0" width="{w}" height="{h}">'
        f'<path d="{clip_d}" fill="#FFFFFF" fill-rule="evenodd"/>'
        + (f'<path d="{inner_d}" fill="#000000" fill-rule="evenodd"/>' if inner_d else "")
        + '</mask>'
    )
    defs_parts = [
        f'<clipPath id="{clip_id}" clipPathUnits="userSpaceOnUse">'
        f'<path d="{clip_d}" clip-rule="evenodd"/></clipPath>',
        ring_mask,
    ] + filter_defs + grad_defs + path_defs
    base_path = (
        f'<path d="{clip_d}" fill="{base_hex}" fill-rule="evenodd" '
        f'data-color-slot="primary" data-color-base="{base_hex}" data-layer-role="seamless-base"/>'
    )
    layers: List[str] = [
        f'<g data-layer="base-silhouette" data-color-slot="primary" clip-path="url(#{clip_id})">{base_path}</g>',
        # Sharp opaque backbone under the feathered layers: opacity blending then resolves against
        # the original interior colours (no washed-out / colour-shifted flat fills), while the
        # feathered overlay still softens every internal colour-block transition.
        f'<g data-layer="interior-sharp-backbone" data-blur="none" clip-path="url(#{clip_id})">'
        + "".join(crisp_uses) + "</g>",
        f'<g data-blend-group="interior-feathered" data-layer="interior" clip-path="url(#{clip_id})">'
        + "".join(nonline_groups) + "</g>",
        f'<g data-layer="crisp-edge-ring" data-edge-ring-px="{edge_k}" data-blur="none" '
        f'mask="url(#{uid}_edge_ring)" clip-path="url(#{clip_id})">{"".join(crisp_uses)}</g>',
    ]
    if line_tags_all:
        layers.append(
            f'<g data-color-slot="line" data-color-layer="1" data-blend-role="crisp-line-top" '
            f'data-blur="none" clip-path="url(#{clip_id})">{"".join(line_tags_all)}</g>'
        )
    open_tag = rm.group(0)
    out = (
        open_tag + f"<defs>{''.join(defs_parts)}</defs>" + "".join(layers) + "</svg>"
    )
    total_paths = len(re.findall(r'<path\b', out, flags=re.I))
    out = _set_root_attrs(out, {
        "data-blend-mode": "smooth",
        "data-outer-clip": clip_id,
        "data-clipped-interior": "1",
        "data-gradient-count": str(len(grad_defs)),
        "data-feather-stddev": "1.2-2.1",
        "data-feather-opacity": "0.90-0.94",
        "data-line-blurred": "0",
        "data-crisp-edge-ring-px": str(edge_k),
        "data-sharp-backbone": "1",
        "data-smooth-version": "r9-fitted-gradients-feather",
        "data-path-count": str(total_paths),
        "data-color-count": str(len(extract_layer_colors(out))),
    })
    stats = {
        "applied": True,
        "uid": uid,
        "outer_clip_id": clip_id,
        "clip_contours": clip_contours,
        "edge_ring_px": edge_k,
        "sharp_backbone": True,
        "base_color": base_hex,
        "gradient_count": len(grad_defs),
        "smooth_paths": smooth_paths,
        "line_paths": line_paths,
        "feathered_slots": feathered_slots,
        "feather": {s: {"stdDeviation": _SMOOTH_FEATHER.get(s, (1.4, 0.92))[0],
                        "opacity": _SMOOTH_FEATHER.get(s, (1.4, 0.92))[1]} for s in feathered_slots},
        "gradients": gradient_meta,
    }
    return out, stats


# ===========================================================================
# R10 — Cel-Vector gradient mode (zero feGaussianBlur):
#   M1: exact outer clipPath + seamless solid base + crisp top line art
#   M2: cross-boundary colour-match gradients (source-fitted interior + real neighbour colours
#       sampled 3–5 px outside each block boundary)
#   M3: pure-vector alpha-ramp feather edges (hard crease 0.96 → soft edge 0.52 → 0.18 → 0.0)
#       + nested zero-blur iso-contour bands (outer 0.20 → mid 0.42 → inner 0.78)
# ===========================================================================
_ALPHA_RAMP_OPACITIES: Tuple[float, float, float, float] = (0.96, 0.52, 0.18, 0.0)
_ISO_CONTOUR_OPACITIES: Tuple[float, float, float] = (0.20, 0.42, 0.78)
# R12 soft-area micro-speckle cleanup: absorb tiny isolated colour specks in soft areas into
# the surrounding big block (its 12-stop cross-boundary gradient carries the neighbourhood);
# NEVER touch line art, highlight specks or hard-facet / gem-facet detail (local ridge guard).
MICRO_SPECKLE_MAX_AREA = 22
MICRO_SPECKLE_MAX_DE = 14.0
MICRO_SPECKLE_HARD_GRAD_RATIO = 1.8
MICRO_SPECKLE_HARD_GRAD_MIN = 12.0


def _tone_from_luma(stop_hex: str, base_hex: str) -> str:
    """Classify a stop colour into the R9 `data-stop-tone` vocabulary by relative luminance."""
    Ls = _hex_lab(stop_hex)[0]
    Lb = _hex_lab(base_hex)[0]
    dl = Ls - Lb
    if abs(dl) < 1.2:
        return "mid"
    if dl > 0:
        t = dl / max(100.0 - Lb, 1.0)
        if t >= 0.5:
            return "light"
        if t >= 0.25:
            return "light-1"
        return "light-2"
    t = -dl / max(Lb, 1.0)
    if t >= 0.5:
        return "deep"
    if t >= 0.25:
        return "deep-1"
    return "deep-2"


def _hex_de(a: str, b: str) -> float:
    """CIELAB ΔE76 between two hex colours."""
    la = _hex_lab(a)
    lb = _hex_lab(b)
    return math.sqrt((la[0] - lb[0]) ** 2 + (la[1] - lb[1]) ** 2 + (la[2] - lb[2]) ** 2)


def _gradient_stop_xml(offset: float, color: str, slot: str, base_hex: str, *,
                       opacity: Optional[float] = None, role: str = "source-fit") -> str:
    tone = _tone_from_luma(color, base_hex)
    op = f' stop-opacity="{_fmt_num(opacity)}"' if opacity is not None else ""
    return (f'<stop offset="{_fmt_num(offset)}%" stop-color="{color}"{op} '
            f'data-color-slot="{slot}" data-stop-tone="{tone}" data-stop-role="{role}"/>')


def _luminance_plane_dir(sub, L, global_dir: Tuple[float, float]) -> Tuple[float, float]:
    """Least-squares luminance plane fit (CIELAB L*) over a block interior -> unit gradient dir."""
    import cv2
    import numpy as np
    er = cv2.erode(sub.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    use = er if int(er.sum()) >= max(24, int(0.25 * int(sub.sum()))) else sub
    ys, xs = np.nonzero(use)
    if len(xs) < 4:
        ys, xs = np.nonzero(sub)
    if len(xs) < 4:
        return global_dir
    A = np.column_stack([xs.astype(np.float64), ys.astype(np.float64), np.ones(len(xs), dtype=np.float64)])
    Lv = L[ys, xs].astype(np.float64)
    try:
        coef, *_ = np.linalg.lstsq(A, Lv, rcond=None)
        dx, dy = float(coef[0]), float(coef[1])
        dn = math.hypot(dx, dy)
    except Exception:
        dx = dy = dn = 0.0
    if dn < 1e-5:
        return global_dir
    return dx / dn, dy / dn


def _gradientify_cel_svg(svg_flat: str, cleaned, q_rgba, palette: List[Dict[str, Any]], labels,
                         *, input_name: str = "", seed: int = 7) -> Tuple[str, Dict[str, Any]]:
    """R10 cel-vector gradient mode — TRUE zero-blur vector colour/opacity transitions.

    Unlike R9 `smooth` (which softly blurs interior layers with feGaussianBlur), every edge in
    `gradient` mode is pure vector math: the output SVG contains ZERO `<filter>` / `<feGaussianBlur>`
    elements, so every contour stays razor sharp at 400% zoom while colour and opacity still
    transition smoothly across block boundaries.
    """
    import cv2
    import numpy as np
    import acg_color as _ac

    rm = re.search(r'<svg\b[^>]*>', svg_flat, flags=re.S)
    end = svg_flat.rfind("</svg>")
    if not rm or end < 0:
        return svg_flat, {"applied": False, "reason": "no_svg_root"}
    inner = svg_flat[rm.end():end]
    slot_groups: List[Tuple[str, List[str]]] = []
    for gm in re.finditer(r'<g\b[^>]*data-color-slot="([a-z]+)"[^>]*>(.*?)</g>', inner, flags=re.S):
        slot = gm.group(1)
        tags = re.findall(r'<path\b[^>]*?(?:/>|>\s*</path>)', gm.group(2), flags=re.S)
        if tags:
            slot_groups.append((slot, tags))
    if not slot_groups:
        return svg_flat, {"applied": False, "reason": "no_slot_groups"}
    cleaned = np.asarray(cleaned)
    h, w = cleaned.shape[:2]
    fg = cleaned[..., 3] >= 128
    if not fg.any():
        return svg_flat, {"applied": False, "reason": "empty_mask"}
    clip_d, clip_contours = _outer_clip_path_from_mask(cleaned)
    if not clip_d:
        return svg_flat, {"applied": False, "reason": "empty_clip"}
    digest = hashlib.sha1(f"{input_name}:{int(seed)}:{w}x{h}:gradient".encode("utf-8")).hexdigest()[:6]
    uid = f"celg_{digest}"
    clip_id = f"{uid}_outer_clip"

    pal_hex_to_idx: Dict[str, int] = {}
    for i, e in enumerate(palette):
        hx = str(e.get("hex", "")).upper()
        if hx.startswith("#"):
            pal_hex_to_idx[hx] = i
    prim_entries = [e for e in palette if e.get("slot") == "primary"] or list(palette)
    base_entry = max(prim_entries, key=lambda e: float(e.get("area_px", 0))) if prim_entries else None
    base_hex = str(base_entry["hex"]).upper() if base_entry else "#FF6F95"

    lab_flat = _ac._lab_array(cleaned[..., :3].reshape(-1, 3).astype(np.float64)).reshape(h, w, 3).astype(np.float32)
    L = lab_flat[..., 0]
    sig_l = max(1.4, min(h, w) / 240.0)
    L_s = cv2.GaussianBlur(L, (0, 0), sig_l)
    gx = cv2.Sobel(L_s, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(L_s, cv2.CV_32F, 0, 1, ksize=3)
    gmag = np.hypot(gx, gy)
    fg_x = float(gx[fg].mean())
    fg_y = float(gy[fg].mean())
    fgn = math.hypot(fg_x, fg_y)
    global_dir = (fg_x / fgn, fg_y / fgn) if fgn > 1e-5 else (-0.6, -0.8)
    global_g_med = float(np.median(gmag[fg])) if fg.any() else 1.0
    src_rgb = cleaned[..., :3].astype(np.float32)
    fg_area = int(fg.sum())
    edge_k = max(3, int(round(min(h, w) / 120.0)))
    fade_px = max(3, min(6, int(round(min(h, w) / 125.0))))

    label_cache: Dict[str, np.ndarray] = {}

    def color_mask(hexv: str) -> np.ndarray:
        key = hexv.upper()
        if key in label_cache:
            return label_cache[key]
        idx = pal_hex_to_idx.get(key)
        if idx is not None and labels is not None:
            m = (labels == idx) & fg
        else:
            r, g, b = _hex_rgb(key)
            m = (q_rgba[..., :3] == np.array([r, g, b], dtype=np.uint8)).all(axis=-1) & fg
        label_cache[key] = m
        return m

    grad_defs: List[str] = []
    path_defs: List[str] = []
    crisp_uses: List[str] = []
    slot_use_groups: List[Tuple[str, List[str]]] = []
    line_tags_all: List[str] = []
    gradient_records: List[Dict[str, Any]] = []
    gradient_meta: List[Dict[str, Any]] = []
    used_slots: List[str] = []
    smooth_paths = 0
    line_paths = 0
    micro_removed = 0
    micro_removed_px = 0
    micro_protected_hard = 0
    micro_protected_hl = 0
    micro_meta: List[Dict[str, Any]] = []
    stop_offsets = [0, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100]
    n_stops = len(stop_offsets)
    ring_ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * fade_px + 1, 2 * fade_px + 1))
    band_ker = np.ones((3, 3), np.uint8)
    zone_ker = np.ones((5, 5), np.uint8)

    for slot, tags in slot_groups:
        if slot == "line":
            for tag in tags:
                line_paths += 1
                line_tags_all.append(_tag_set_attr(tag, "data-blend-role", "crisp-line"))
            continue
        used_slots.append(slot)
        slot_uses: List[str] = []
        for tag in tags:
            pid = f"{uid}_p{smooth_paths}"
            fm = re.search(r'fill="#([0-9A-Fa-f]{6})"', tag)
            gradient_made = False
            rec: Optional[Dict[str, Any]] = None
            if fm:
                base_hex_p = "#" + fm.group(1).upper()
                full_mask = color_mask(base_hex_p)
                if int(full_mask.sum()) >= 1:
                    sub = full_mask
                    dm = re.search(r'\bd="([^"]*)"', tag)
                    bbox = _path_bbox_from_d(dm.group(1)) if dm else None
                    path_mask = full_mask
                    if bbox is not None:
                        x0, y0, x1, y1 = bbox
                        pad = 2.5
                        bx0 = max(0, int(math.floor(x0 - pad)))
                        by0 = max(0, int(math.floor(y0 - pad)))
                        bx1 = min(w, int(math.ceil(x1 + pad)) + 1)
                        by1 = min(h, int(math.ceil(y1 + pad)) + 1)
                        if bx1 > bx0 and by1 > by0:
                            box_mask = np.zeros_like(full_mask)
                            box_mask[by0:by1, bx0:bx1] = full_mask[by0:by1, bx0:bx1]
                            n_box = int(box_mask.sum())
                            if n_box >= 1:
                                path_mask = box_mask
                            if n_box >= max(12, int(0.12 * int(full_mask.sum()))):
                                sub = box_mask
                    # ---- R12 soft-area micro-speckle cleanup (before building its gradient)
                    path_area = int(path_mask.sum())
                    if path_area < MICRO_SPECKLE_MAX_AREA:
                        if slot == "highlight":
                            micro_protected_hl += 1
                        elif slot != "line":
                            dil_ring = cv2.dilate(path_mask.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
                            ring = dil_ring & ~path_mask & fg
                            if int(ring.sum()) >= 3:
                                ry, rx = np.nonzero(ring)
                                m_rgb = np.median(src_rgb[ry, rx], axis=0)
                                ring_hex = _rgb_hex(int(round(float(m_rgb[0]))),
                                                    int(round(float(m_rgb[1]))),
                                                    int(round(float(m_rgb[2]))))
                                d_speck = _hex_de(base_hex_p, ring_hex)
                                zone = cv2.dilate(path_mask.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
                                zy, zx = np.nonzero(zone)
                                zsel = fg[zy, zx]
                                zone_g = float(gmag[zy[zsel], zx[zsel]].mean()) if zsel.any() else 0.0
                                hard_zone = zone_g >= max(MICRO_SPECKLE_HARD_GRAD_MIN,
                                                          MICRO_SPECKLE_HARD_GRAD_RATIO * global_g_med)
                                if hard_zone:
                                    micro_protected_hard += 1
                                elif d_speck < MICRO_SPECKLE_MAX_DE:
                                    micro_removed += 1
                                    micro_removed_px += path_area
                                    micro_meta.append({
                                        "slot": slot, "color": base_hex_p, "ring": ring_hex,
                                        "delta_e": round(d_speck, 2), "area": path_area,
                                        "zone_g": round(zone_g, 2),
                                    })
                                    continue
                    ys, xs = np.nonzero(sub)
                    if len(xs) < 4:
                        sub = full_mask
                        ys, xs = np.nonzero(sub)
                    if len(xs) >= 4:
                        dx, dy = _luminance_plane_dir(sub, L, global_dir)
                        tvals = xs.astype(np.float32) * dx + ys.astype(np.float32) * dy
                        edges = np.percentile(tvals, np.linspace(0, 100, n_stops + 1))
                        if float(edges[-1] - edges[0]) < 1e-3:
                            bin_idx = np.zeros(len(tvals), dtype=np.int32)
                        else:
                            bin_idx = np.clip(np.digitize(tvals, edges[1:-1]).astype(np.int32), 0, n_stops - 1)
                        bin_colors: List[str] = []
                        for bi in range(n_stops):
                            bsel = bin_idx == bi
                            if not bsel.any():
                                bsel = np.abs(tvals - float(edges[bi])) <= max(1.0, float(edges[-1] - edges[0]) * 0.06)
                            if not bsel.any():
                                bin_colors.append(base_hex_p)
                                continue
                            rgb_mean = src_rgb[ys[bsel], xs[bsel]].mean(axis=0)
                            bin_colors.append(_rgb_hex(int(round(float(rgb_mean[0]))),
                                                      int(round(float(rgb_mean[1]))),
                                                      int(round(float(rgb_mean[2])))))
                        cx = float(xs.mean())
                        cy = float(ys.mean())
                        tc = cx * dx + cy * dy
                        # Hard-crease vs soft-transition side judgement from the continuous source gradient field.
                        band = sub & ~(cv2.erode(sub.astype(np.uint8), band_ker) > 0)
                        zone = cv2.dilate(band.astype(np.uint8), zone_ker) > 0
                        zy, zx = np.nonzero(zone)
                        tz = zx.astype(np.float32) * dx + zy.astype(np.float32) * dy
                        hi_sel = tz >= tc
                        lo_sel = ~hi_sel
                        g_hi = float(gmag[zy[hi_sel], zx[hi_sel]].mean()) if hi_sel.any() else 0.0
                        g_lo = float(gmag[zy[lo_sel], zx[lo_sel]].mean()) if lo_sel.any() else 0.0
                        hard_sign = 1 if g_hi >= g_lo else -1
                        soft_sign = -hard_sign
                        # M2: sample real source colours 2–4 px OUTSIDE the block boundary on the soft side
                        # (median of the outside ring, skipping the 1 px anti-aliased seam).
                        dil_inner = cv2.dilate(sub.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
                        ring = (cv2.dilate(sub.astype(np.uint8), ring_ker) > 0) & ~dil_inner & fg
                        ry_all, rx_all = np.nonzero(ring)
                        lo_cut = float(np.percentile(tvals, 25))
                        hi_cut = float(np.percentile(tvals, 75))

                        def _ring_sample(which: str) -> str:
                            if len(rx_all) == 0:
                                return ""
                            rt = rx_all.astype(np.float32) * dx + ry_all.astype(np.float32) * dy
                            sel = (rt <= lo_cut) if which == "lo" else (rt >= hi_cut)
                            if int(sel.sum()) < 6:
                                sel = (rt <= tc) if which == "lo" else (rt >= tc)
                            if int(sel.sum()) < 4:
                                return ""
                            m = np.median(src_rgb[ry_all[sel], rx_all[sel]], axis=0)
                            return _rgb_hex(int(round(float(m[0]))), int(round(float(m[1]))), int(round(float(m[2]))))

                        n_lo = _ring_sample("lo") or bin_colors[0]
                        n_hi = _ring_sample("hi") or bin_colors[-1]
                        n_soft = n_hi if soft_sign > 0 else n_lo
                        n_hard = n_lo if soft_sign > 0 else n_hi
                        # 12 stops: 9 source-fitted bin colours at the bin centres; the hard-crease end
                        # stays source-fit, the soft-transition end cross-matches the real neighbour colour
                        # inside a narrow ~3 px boundary band (2–4 px outside the block boundary).
                        t0, t1 = float(tvals.min()), float(tvals.max())
                        if abs(t1 - t0) < 1e-3:
                            t0 += 0.5
                            t1 -= 0.5
                        pop_pct = max(0.3, min(3.5, 100.0 * (fade_px * 0.45) / max(t1 - t0, 1e-3)))
                        bin_extreme = bin_colors[-1] if soft_sign > 0 else bin_colors[0]
                        d_soft = _hex_de(bin_extreme, n_soft)
                        if d_soft <= 4.0:
                            cb_w = 1.0
                        elif d_soft >= 10.0:
                            cb_w = 0.0
                        else:
                            cb_w = (10.0 - d_soft) / 6.0
                        n_soft_eff = _mix_hex(bin_extreme, n_soft, cb_w) if cb_w > 0.02 else bin_extreme
                        bin_offsets = [(i + 0.5) * 100.0 / n_stops for i in range(n_stops)]
                        if soft_sign > 0:
                            cut = 100.0 - pop_pct
                            stop_offsets_all = [0.0] + [min(o, cut - 0.01) for o in bin_offsets] + [cut, 100.0]
                            stop_cols = [bin_colors[0]] + list(bin_colors) + [bin_colors[-1], n_soft_eff]
                            cb_idx = len(stop_offsets_all) - 1
                        else:
                            cut = pop_pct
                            stop_offsets_all = [0.0, cut] + [max(o, cut + 0.01) for o in bin_offsets] + [100.0]
                            stop_cols = [n_soft_eff, bin_colors[0]] + list(bin_colors) + [bin_colors[-1]]
                            cb_idx = 0
                        n_all_stops = len(stop_offsets_all)
                        core_hex = bin_colors[n_stops // 2]
                        x1 = cx + (t0 - tc) * dx
                        y1 = cy + (t0 - tc) * dy
                        x2 = cx + (t1 - tc) * dx
                        y2 = cy + (t1 - tc) * dy
                        gid = f"{uid}_g{len(grad_defs)}"
                        stops_xml = "".join(
                            _gradient_stop_xml(stop_offsets_all[si], stop_cols[si], slot, base_hex_p,
                                               role=("cross-boundary" if (si == cb_idx and cb_w > 0.02) else "source-fit"))
                            for si in range(n_all_stops)
                        )
                        grad_defs.append(
                            f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" '
                            f'x1="{_fmt_num(x1)}" y1="{_fmt_num(y1)}" x2="{_fmt_num(x2)}" y2="{_fmt_num(y2)}" '
                            f'data-color-slot="{slot}" data-color-base="{base_hex_p}" '
                            f'data-gradient-fit="cross-boundary-color-match" data-stop-count="{n_all_stops}" '
                            f'data-source-stop-count="{n_stops}" '
                            f'data-neighbor-low="{n_lo}" data-neighbor-high="{n_hi}" '
                            f'data-neighbor-soft="{n_soft}" data-neighbor-hard="{n_hard}" '
                            f'data-cross-boundary-color="{n_soft_eff}" data-cross-boundary-weight="{_fmt_num(cb_w)}" '
                            f'data-soft-side="{"+" if soft_sign > 0 else "-"}" '
                            f'data-luma-bright="{_hex_lab(stop_cols[0])[0]:.1f}" data-luma-dark="{_hex_lab(stop_cols[-1])[0]:.1f}">'
                            f'{stops_xml}</linearGradient>'
                        )
                        nt = _tag_set_attr(tag, "fill", f"url(#{gid})")
                        nt = _tag_set_attr(nt, "data-color-base", base_hex_p)
                        nt = _tag_set_attr(nt, "data-gradient-id", gid)
                        nt = _tag_set_attr(nt, "data-blend-role", "cross-boundary-gradient-block")
                        gradient_made = True
                        gradient_meta.append({
                            "path_slot": slot, "base": base_hex_p, "core": core_hex,
                            "neighbor_low": n_lo, "neighbor_high": n_hi, "neighbor_soft": n_soft,
                            "cross_boundary_color": n_soft_eff, "cross_boundary_weight": round(cb_w, 3),
                            "neighbor_de": round(d_soft, 2),
                            "gradient_id": gid, "pixels": int(len(xs)),
                            "dir": [round(dx, 3), round(dy, 3)],
                        })
                        er1 = cv2.erode(sub.astype(np.uint8), band_ker) > 0
                        iy, ix = np.nonzero(er1 if int(er1.sum()) >= 16 else sub)
                        block_g = float(gmag[iy, ix].mean()) if len(ix) else 0.0
                        bx0i, by0i, bx1i, by1i = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
                        rec = {
                            "pid": pid, "slot": slot, "base": base_hex_p, "core": core_hex,
                            "tag": tag, "bin_colors": list(bin_colors), "t0": t0, "t1": t1,
                            "sub": sub, "area": int(sub.sum()), "cx": cx, "cy": cy,
                            "dir": (dx, dy), "hard_sign": hard_sign, "soft_sign": soft_sign,
                            "neighbor_low": n_lo, "neighbor_high": n_hi,
                            "neighbor_hard": n_hard,
                            "neighbor_soft": n_soft_eff,
                            "block_g": block_g, "g_hi": g_hi, "g_lo": g_lo,
                            "bw": max(1, bx1i - bx0i), "bh": max(1, by1i - by0i),
                            "mask_key": hashlib.md5(sub.tobytes()).hexdigest(),
                        }
                if not gradient_made:
                    nt = _tag_set_attr(tag, "data-blend-role", "flat-fallback-block")
            else:
                nt = _tag_set_attr(tag, "data-blend-role", "flat-fallback-block")
            nt = _tag_set_attr(nt, "id", pid)
            path_defs.append(nt)
            slot_uses.append(f'<use href="#{pid}"/>')
            crisp_uses.append(f'<use href="#{pid}"/>')
            smooth_paths += 1
            if rec is not None:
                gradient_records.append(rec)
        slot_use_groups.append((slot, slot_uses))

    # ---- path budget (QA max_paths=160): allocate to alpha ramps first, then iso-contour bands
    base_path_est = smooth_paths + line_paths + 4
    budget = max(0, 156 - base_path_est)
    iso_budget = min(6, max(0, (budget - 6) // 3 * 3)) if budget >= 12 else 0
    alpha_budget = max(0, min(10, budget - iso_budget))

    # ---- M3a: pure-vector alpha-ramp feather edges (opacity gradient inside the soft-side ramp;
    #      hard crease side holds stop-opacity 0.96, soft side ramps 0.52 -> 0.18 -> 0.0)
    alpha_grad_defs: List[str] = []
    alpha_paths: List[str] = []
    alpha_meta: List[Dict[str, Any]] = []
    soft_slope_thresh = max(6.0, 0.82 * global_g_med)
    alpha_cands: List[Tuple[int, int, str, Dict[str, Any]]] = []
    seen_masks: set = set()
    for rec in gradient_records:
        if rec["mask_key"] in seen_masks:
            continue
        is_hs = rec["slot"] in ("highlight", "shadow")
        soft_slope = rec["block_g"] <= soft_slope_thresh
        if (is_hs or soft_slope) and rec["area"] >= max(48, int(0.0015 * fg_area)):
            prio = 0 if is_hs else 1
            alpha_cands.append((prio, -rec["area"], rec["mask_key"], rec))
            seen_masks.add(rec["mask_key"])
    alpha_cands.sort(key=lambda c: (c[0], c[1]))

    def _is_compact_hl(rec: Dict[str, Any]) -> bool:
        aspect = max(rec["bw"], rec["bh"]) / max(1.0, float(min(rec["bw"], rec["bh"])))
        fill_ratio = rec["area"] / max(1.0, float(rec["bw"] * rec["bh"]))
        return rec["slot"] == "highlight" and aspect <= 1.85 and fill_ratio >= 0.38

    picked_alpha: List[Dict[str, Any]] = []
    picked_keys: set = set()

    def _take_alpha(pred, limit: int) -> None:
        took = 0
        for _p, _na, mk, rec in alpha_cands:
            if took >= limit or len(picked_alpha) >= alpha_budget:
                break
            if mk in picked_keys or not pred(rec):
                continue
            picked_alpha.append(rec)
            picked_keys.add(mk)
            took += 1

    _take_alpha(_is_compact_hl, min(3, alpha_budget))
    _take_alpha(lambda r: r["slot"] == "shadow", min(4, alpha_budget))
    _take_alpha(lambda r: True, alpha_budget)

    def _alpha_opacity_at(u: float) -> float:
        if u <= 0.52:
            return 0.96
        if u <= 0.76:
            return 0.96 + (0.52 - 0.96) * (u - 0.52) / 0.24
        if u <= 0.90:
            return 0.52 + (0.18 - 0.52) * (u - 0.76) / 0.14
        return 0.18 + (0.0 - 0.18) * (u - 0.90) / 0.10

    for rec in picked_alpha:
        sub = rec["sub"]
        tag_src = rec.get("tag", "")
        if not tag_src:
            continue
        dx, dy = rec["dir"]
        cx, cy = rec["cx"], rec["cy"]
        slot = rec["slot"]
        base_hex_p = rec["base"]
        core_hex = rec["core"]
        soft_hex = rec["neighbor_soft"]
        soft_sign = rec["soft_sign"]
        hard_sign = rec["hard_sign"]
        aspect = max(rec["bw"], rec["bh"]) / max(1.0, float(min(rec["bw"], rec["bh"])))
        fill_ratio = rec["area"] / max(1.0, float(rec["bw"] * rec["bh"]))
        use_radial = slot == "highlight" and aspect <= 1.85 and fill_ratio >= 0.38
        sy, sx = np.nonzero(sub)
        aid = f"{uid}_a{len(alpha_grad_defs)}"
        kind = ""
        if use_radial:
            rmax = float(np.sqrt(((sx - cx) ** 2 + (sy - cy) ** 2).max())) + 0.5
            stops_def = [(0.0, 0.96, core_hex, "alpha-core"), (50.0, 0.96, core_hex, "alpha-core"),
                         (66.0, 0.52, soft_hex, "alpha-ramp"), (84.0, 0.18, soft_hex, "alpha-ramp"),
                         (100.0, 0.0, soft_hex, "alpha-ramp")]
            stops_xml = "".join(
                _gradient_stop_xml(off, col, slot, base_hex_p, opacity=op, role=role)
                for off, op, col, role in stops_def
            )
            alpha_grad_defs.append(
                f'<radialGradient id="{aid}" gradientUnits="userSpaceOnUse" cx="{_fmt_num(cx)}" cy="{_fmt_num(cy)}" '
                f'r="{_fmt_num(rmax)}" data-color-slot="{slot}" data-color-base="{base_hex_p}" '
                f'data-gradient-fit="alpha-ramp-radial" data-alpha-stops="0.96-0.52-0.18-0" data-stop-count="5">'
                f'{stops_xml}</radialGradient>'
            )
            kind = "radial"
        else:
            t_proj = sx.astype(np.float32) * dx + sy.astype(np.float32) * dy
            t_hard = float(t_proj.min()) if hard_sign < 0 else float(t_proj.max())
            t_soft = float(t_proj.max()) if soft_sign > 0 else float(t_proj.min())
            span = t_soft - t_hard
            if abs(span) < 1.0:
                rmax = float(np.sqrt(((sx - cx) ** 2 + (sy - cy) ** 2).max())) + 0.5
                stops_def = [(0.0, 0.96, core_hex, "alpha-core"), (50.0, 0.96, core_hex, "alpha-core"),
                             (66.0, 0.52, soft_hex, "alpha-ramp"), (84.0, 0.18, soft_hex, "alpha-ramp"),
                             (100.0, 0.0, soft_hex, "alpha-ramp")]
                stops_xml = "".join(
                    _gradient_stop_xml(off, col, slot, base_hex_p, opacity=op, role=role)
                    for off, op, col, role in stops_def
                )
                alpha_grad_defs.append(
                    f'<radialGradient id="{aid}" gradientUnits="userSpaceOnUse" cx="{_fmt_num(cx)}" cy="{_fmt_num(cy)}" '
                    f'r="{_fmt_num(rmax)}" data-color-slot="{slot}" data-color-base="{base_hex_p}" '
                    f'data-gradient-fit="alpha-ramp-radial" data-alpha-stops="0.96-0.52-0.18-0" data-stop-count="5">'
                    f'{stops_xml}</radialGradient>'
                )
                kind = "radial"
            else:
                tc = cx * dx + cy * dy
                x1 = cx + (t_hard - tc) * dx
                y1 = cy + (t_hard - tc) * dy
                x2 = cx + (t_soft - tc) * dx
                y2 = cy + (t_soft - tc) * dy
                rc_t0 = rec["t0"]
                rc_t1 = rec["t1"]
                bin_cols_rec = rec["bin_colors"]
                nb = len(bin_cols_rec)
                centers = [((rc_t0 + (bi + 0.5) / nb * (rc_t1 - rc_t0)) - t_hard) / span for bi in range(nb)]
                if soft_sign > 0:
                    c_u = centers
                    c_cols = list(bin_cols_rec)
                else:
                    c_u = list(reversed(centers))
                    c_cols = list(reversed(bin_cols_rec))
                c_u = [max(0.0, min(1.0, float(u))) for u in c_u]

                def _col_at(u: float) -> str:
                    if u <= c_u[0]:
                        return c_cols[0]
                    if u >= c_u[-1]:
                        t = max(0.0, min(1.0, (u - c_u[-1]) / max(1e-3, 1.0 - c_u[-1])))
                        return _mix_hex(c_cols[-1], soft_hex, t)
                    for k in range(len(c_u) - 1):
                        if c_u[k] <= u <= c_u[k + 1]:
                            t = (u - c_u[k]) / max(1e-6, c_u[k + 1] - c_u[k])
                            return _mix_hex(c_cols[k], c_cols[k + 1], t)
                    return c_cols[-1]

                us_raw = sorted([0.0, 0.52, 0.76, 0.90, 1.0] + c_u)
                us: List[float] = []
                for u in us_raw:
                    if not us or u - us[-1] > 0.012:
                        us.append(u)
                if us[0] > 0.0:
                    us.insert(0, 0.0)
                us[-1] = 1.0
                stops_xml_parts: List[str] = []
                for u in us:
                    op_u = _alpha_opacity_at(u)
                    col_u = _col_at(u) if u < 1.0 else soft_hex
                    role_u = "alpha-core" if u <= 0.52 else "alpha-ramp"
                    stops_xml_parts.append(
                        _gradient_stop_xml(u * 100.0, col_u, slot, base_hex_p, opacity=op_u, role=role_u)
                    )
                stops_xml = "".join(stops_xml_parts)
                alpha_grad_defs.append(
                    f'<linearGradient id="{aid}" gradientUnits="userSpaceOnUse" x1="{_fmt_num(x1)}" y1="{_fmt_num(y1)}" '
                    f'x2="{_fmt_num(x2)}" y2="{_fmt_num(y2)}" data-color-slot="{slot}" data-color-base="{base_hex_p}" '
                    f'data-gradient-fit="alpha-ramp-linear" data-alpha-stops="0.96-0.52-0.18-0" '
                    f'data-stop-count="{len(us)}">'
                    f'{stops_xml}</linearGradient>'
                )
                kind = "linear"
        alpha_tag = _tag_set_attr(tag_src, "fill", f"url(#{aid})")
        alpha_tag = _tag_set_attr(alpha_tag, "clip-path", f"url(#{clip_id})")
        alpha_tag = _tag_set_attr(alpha_tag, "data-blend-role", "alpha-ramp-feather")
        alpha_tag = _tag_set_attr(alpha_tag, "data-feather-method", "vector-alpha-ramp")
        alpha_tag = _tag_set_attr(alpha_tag, "data-alpha-kind", kind)
        alpha_tag = _tag_set_attr(alpha_tag, "data-alpha-stops", "0.96-0.52-0.18-0")
        alpha_tag = _tag_set_attr(alpha_tag, "data-soft-side", "+" if soft_sign > 0 else "-")
        alpha_tag = _tag_set_attr(alpha_tag, "data-hard-side", "+" if hard_sign > 0 else "-")
        alpha_tag = _tag_set_attr(alpha_tag, "data-blur", "none")
        alpha_paths.append(alpha_tag)
        alpha_meta.append({
            "slot": slot, "base": base_hex_p, "gradient_id": aid, "kind": kind,
            "soft_side": "+" if soft_sign > 0 else "-", "fade_px": fade_px,
            "g_hi": round(rec["g_hi"], 2), "g_lo": round(rec["g_lo"], 2),
            "opacities": [0.96, 0.52, 0.18, 0.0], "area": rec["area"],
        })

    # ---- M3b: nested zero-blur iso-contour feather bands (opacity 0.20 -> 0.42 -> 0.78)
    iso_paths: List[str] = []
    iso_meta: List[Dict[str, Any]] = []
    if iso_budget >= 3 and gradient_records:
        iso_sig = max(1.2, min(h, w) / 300.0)
        L_iso = cv2.GaussianBlur(L, (0, 0), iso_sig)
        iso_cands: List[Tuple[float, str, Dict[str, Any], float, float, float]] = []
        seen_iso: set = set()
        for rec in gradient_records:
            if rec["mask_key"] in seen_iso:
                continue
            if rec["area"] < max(600, int(0.012 * fg_area)):
                continue
            ys_i, xs_i = np.nonzero(rec["sub"])
            lv = L_iso[ys_i, xs_i]
            p10, p50, p90 = [float(v) for v in np.percentile(lv, [10, 50, 90])]
            span = p90 - p10
            if span < 2.0:
                continue
            score = (span / (1.0 + rec["block_g"] / max(global_g_med, 1e-3))) * math.sqrt(float(rec["area"]))
            iso_cands.append((score, rec["mask_key"], rec, p10, p50, p90))
            seen_iso.add(rec["mask_key"])
        iso_cands.sort(key=lambda t: -t[0])
        max_iso_blocks = min(2, max(1, iso_budget // 3))
        for _score, _mk, rec, p10, p50, p90 in iso_cands[:max_iso_blocks]:
            if iso_budget < 3:
                break
            sub = rec["sub"]
            slot = rec["slot"]
            ys_i, xs_i = np.nonzero(sub)
            lv = L_iso[ys_i, xs_i]
            bright = (p90 - p50) >= (p50 - p10)
            if bright:
                thrs = [float(np.percentile(lv, q)) for q in (28, 54, 80)]
                raw_masks = [sub & (L_iso >= t) for t in thrs]
                sel = lv >= p90
            else:
                thrs = [float(np.percentile(lv, q)) for q in (72, 46, 20)]
                raw_masks = [sub & (L_iso <= t) for t in thrs]
                sel = lv <= p10
            if int(sel.sum()) < 4:
                continue
            cm = src_rgb[ys_i[sel], xs_i[sel]].mean(axis=0)
            fill_hex = _rgb_hex(int(round(float(cm[0]))), int(round(float(cm[1]))), int(round(float(cm[2]))))
            prev = sub
            prev_u8 = sub.astype(np.uint8)
            added = 0
            for lvl_i, (lvl_name, op, m) in enumerate(zip(("outer", "mid", "inner"), _ISO_CONTOUR_OPACITIES, raw_masks)):
                if added >= 3 or iso_budget <= 0:
                    break
                m_u8 = (m & prev).astype(np.uint8)
                m_u8 = cv2.morphologyEx(m_u8, cv2.MORPH_OPEN, band_ker)
                m_u8 = cv2.morphologyEx(m_u8, cv2.MORPH_CLOSE, band_ker)
                sm = (cv2.GaussianBlur(m_u8.astype(np.float32), (0, 0), max(0.8, min(h, w) / 420.0)) >= 0.5).astype(np.uint8)
                if lvl_i > 0:
                    sm = sm & prev_u8
                if int(sm.sum()) < max(24, int(0.025 * rec["area"])):
                    continue
                d, ncont = _silhouette_path_from_binary(sm, eps_scale=1.4, min_area=max(12.0, rec["area"] * 0.008))
                if not d or ncont == 0:
                    continue
                iso_paths.append(
                    f'<path d="{d}" fill="{fill_hex}" fill-rule="evenodd" opacity="{_fmt_num(op)}" '
                    f'clip-path="url(#{clip_id})" data-color-slot="{slot}" data-blend-role="iso-contour-band" '
                    f'data-contour-level="{lvl_name}" data-contour-opacity="{_fmt_num(op)}" '
                    f'data-contour-direction="{"light-glow" if bright else "deep-shade"}" '
                    f'data-feather-method="vector-iso-contour" data-blur="none"/>'
                )
                iso_budget -= 1
                added += 1
                prev = sm > 0
                prev_u8 = sm
            if added:
                iso_meta.append({
                    "slot": slot, "base": rec["base"], "levels": added, "fill": fill_hex,
                    "direction": "light-glow" if bright else "deep-shade",
                    "opacities": list(_ISO_CONTOUR_OPACITIES[:added]),
                    "luminance_span": round(float(p90 - p10), 2), "area": rec["area"],
                })

    # ---- crisp outer edge ring + crisp top line (same guarantee as R9)
    mask_u8 = (cleaned[..., 3] >= 128).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * edge_k + 1, 2 * edge_k + 1))
    eroded = cv2.erode(mask_u8, kernel)
    inner_d, _inner_n = _silhouette_path_from_binary(eroded) if int(eroded.sum()) > 0 else ("", 0)
    ring_mask = (
        f'<mask id="{uid}_edge_ring" maskUnits="userSpaceOnUse" x="0" y="0" width="{w}" height="{h}">'
        f'<path d="{clip_d}" fill="#FFFFFF" fill-rule="evenodd"/>'
        + (f'<path d="{inner_d}" fill="#000000" fill-rule="evenodd"/>' if inner_d else "")
        + '</mask>'
    )
    defs_parts = [
        f'<clipPath id="{clip_id}" clipPathUnits="userSpaceOnUse">'
        f'<path d="{clip_d}" clip-rule="evenodd"/></clipPath>',
        ring_mask,
    ] + grad_defs + alpha_grad_defs + path_defs
    base_path = (
        f'<path d="{clip_d}" fill="{base_hex}" fill-rule="evenodd" '
        f'data-color-slot="primary" data-color-base="{base_hex}" data-layer-role="seamless-base"/>'
    )
    backbone_inner = "".join(
        f'<g data-color-slot="{slot}" data-color-layer="1" data-blend-role="gradient-block-group">{"".join(uses)}</g>'
        for slot, uses in slot_use_groups if uses
    )
    layers: List[str] = [
        f'<g data-layer="base-silhouette" data-color-slot="primary" clip-path="url(#{clip_id})">{base_path}</g>',
        f'<g data-layer="cross-boundary-gradient-backbone" data-blur="none" data-feather-method="none" '
        f'clip-path="url(#{clip_id})">{backbone_inner}</g>',
    ]
    if alpha_paths:
        layers.append(
            f'<g data-blend-group="alpha-ramp-edges" data-layer="vector-feather-edges" '
            f'data-feather-method="vector-alpha-ramp" data-alpha-stops="0.96-0.52-0.18-0" '
            f'data-blur="none" clip-path="url(#{clip_id})">{"".join(alpha_paths)}</g>'
        )
    if iso_paths:
        layers.append(
            f'<g data-blend-group="iso-contour-bands" data-layer="iso-contour-feather" '
            f'data-feather-method="vector-iso-contour" data-contour-opacities="0.20-0.42-0.78" '
            f'data-blur="none" clip-path="url(#{clip_id})">{"".join(iso_paths)}</g>'
        )
    layers.append(
        f'<g data-layer="crisp-edge-ring" data-edge-ring-px="{edge_k}" data-blur="none" '
        f'mask="url(#{uid}_edge_ring)" clip-path="url(#{clip_id})">{"".join(crisp_uses)}</g>'
    )
    if line_tags_all:
        layers.append(
            f'<g data-color-slot="line" data-color-layer="1" data-blend-role="crisp-line-top" '
            f'data-blur="none" clip-path="url(#{clip_id})">{"".join(line_tags_all)}</g>'
        )
    open_tag = rm.group(0)
    out = open_tag + f"<defs>{''.join(defs_parts)}</defs>" + "".join(layers) + "</svg>"
    total_paths = len(re.findall(r'<path\b', out, flags=re.I))
    out = _set_root_attrs(out, {
        "data-blend-mode": "gradient",
        "data-outer-clip": clip_id,
        "data-clipped-interior": "1",
        "data-gradient-count": str(len(grad_defs)),
        "data-cross-boundary-gradients": str(len(grad_defs)),
        "data-alpha-ramp-gradients": str(len(alpha_grad_defs)),
        "data-alpha-ramp-paths": str(len(alpha_paths)),
        "data-iso-contour-bands": str(len(iso_paths)),
        "data-blur-filter-count": "0",
        "data-line-blurred": "0",
        "data-crisp-edge-ring-px": str(edge_k),
        "data-gradient-version": "r10-zero-blur-cross-boundary-alpha-ramp",
        "data-gradient-revision": "r12-soft-micro-speckle-cleanup",
        "data-micro-speckle-rule": "area-lt-22px2-and-dE-lt-14-and-not-hard-facet",
        "data-micro-speckle-absorbed": str(micro_removed),
        "data-micro-speckle-absorbed-px": str(micro_removed_px),
        "data-path-count": str(total_paths),
        "data-color-count": str(len(extract_layer_colors(out))),
    })
    stats: Dict[str, Any] = {
        "applied": True,
        "uid": uid,
        "outer_clip_id": clip_id,
        "clip_contours": clip_contours,
        "edge_ring_px": edge_k,
        "feather_px": fade_px,
        "base_color": base_hex,
        "gradient_count": len(grad_defs),
        "cross_boundary_gradients": len(grad_defs),
        "alpha_gradient_count": len(alpha_grad_defs),
        "alpha_ramp_paths": len(alpha_paths),
        "alpha_ramp": {"hard_opacity": 0.96, "soft_opacities": [0.52, 0.18, 0.0],
                       "kinds": sorted({m["kind"] for m in alpha_meta})},
        "iso_contour_bands": len(iso_paths),
        "iso_contour": {"opacities": list(_ISO_CONTOUR_OPACITIES), "blocks": iso_meta},
        "used_slots": used_slots,
        "smooth_paths": smooth_paths,
        "line_paths": line_paths,
        "blur_filters": 0,
        "feGaussianBlur_count": 0,
        "gradients": gradient_meta,
        "alpha_ramps": alpha_meta,
        "micro_speckle": {
            "rule": {"max_area_px": MICRO_SPECKLE_MAX_AREA,
                     "max_delta_e": MICRO_SPECKLE_MAX_DE,
                     "protect": "line+highlight+hard-facet-gradient",
                     "hard_grad_ratio": MICRO_SPECKLE_HARD_GRAD_RATIO},
            "absorbed": micro_removed, "absorbed_px": micro_removed_px,
            "protected_hard_facet": micro_protected_hard,
            "protected_highlight": micro_protected_hl,
            "absorbed_meta": micro_meta,
        },
    }
    return out, stats


def _redraw_preset_params(preset: str, colors: Optional[int], speckle: Optional[int],
                          length_threshold: Optional[float], corner_threshold: Optional[int]) -> Dict[str, Any]:
    if preset not in REDRAW_PRESETS:
        raise ValueError(f"unknown redraw preset: {preset}; choose from {list(REDRAW_PRESETS)}")
    base = dict(REDRAW_PRESETS[preset])
    if colors is not None:
        base["colors"] = int(colors)
    if speckle is not None:
        base["speckle"] = int(speckle)
    if length_threshold is not None:
        base["length_threshold"] = float(length_threshold)
    if corner_threshold is not None:
        base["corner_threshold"] = int(corner_threshold)
    base["colors"] = max(2, min(24, int(base["colors"])))
    base["speckle"] = max(0, min(64, int(base["speckle"])))
    base["preset"] = preset
    return base


def _normalize_blend_mode(blend_mode: str) -> Tuple[str, str]:
    """Normalize `--blend-mode` -> (engine_mode, reported_mode).

    R8-R11 backward compatible tiers: `flat` (R8 hard blocks), `soft` with legacy alias
    `smooth` (R9 feGaussianBlur soft-focus), `gradient` (R10 true zero-blur vector gradients),
    `artist` (R11 anti-trace structure-gradient + shared-topology cubic Bezier engine).
    """
    req = str(blend_mode or "smooth").strip().lower()
    if req not in ("smooth", "soft", "gradient", "flat", "artist"):
        raise ValueError(
            f"BAD_BLEND_MODE: --blend-mode 仅支持 smooth（soft 别名）/ soft / gradient / flat / artist，收到 {blend_mode!r}"
        )
    if req == "soft":
        return "smooth", "soft"
    return req, req


def _redraw_vectorize_quantized(cleaned: Any, palette: List[Dict[str, Any]], params: Dict[str, Any], *,
                                engine: str = "auto", seed: int = 7, recolor_theme: str = "",
                                apply_recolor: bool = True, keep_svg: bool = False,
                                blend_mode: str = "smooth", input_name: str = "") -> Dict[str, Any]:
    """Vectorize one cleaned RGBA under a parameter set; returns pre/post-recolor SVG + stats."""
    from PIL import Image
    q_rgba, q_palette, labels = quantize_cielab(cleaned, colors=int(params["colors"]), seed=seed,
                                                return_labels=True)
    engine_blend, reported_blend = _normalize_blend_mode(blend_mode)
    is_cel = params.get("preset", "cel-vector") == "cel-vector"
    effective_blend = engine_blend if is_cel else "flat"
    palette_hexes = [e["hex"] for e in q_palette]
    color_slots = {e["hex"]: e.get("slot", "primary") for e in q_palette}
    artist_stats: Dict[str, Any] = {}
    pruned = 0
    with tempfile.TemporaryDirectory(prefix="ab_redraw_") as td:
        tdir = Path(td)
        engine_used = "vtracer"
        fallback_reason = ""
        svg_raw = ""
        if effective_blend == "artist":
            import _vector_artist as _va
            svg_raw, artist_stats = _va.artistify_cel(
                cleaned, q_palette, input_name=input_name or str(params.get("preset", "")), seed=seed)
            engine_used = "artist"
        else:
            quant_png = tdir / "quant.png"
            Image.fromarray(q_rgba, "RGBA").save(quant_png)
            out_svg = tdir / "raw.svg"
            if engine in ("auto", "omnisvg"):
                ready, reason = _omnisvg_probe()
                if ready:
                    delegated, derr = _delegate_omnisvg(quant_png, out_svg)
                    if delegated is not None:
                        svg_raw = delegated
                        engine_used = "omnisvg"
                    else:
                        fallback_reason = derr
                else:
                    fallback_reason = f"omnisvg_not_ready: {reason}"
                if not svg_raw:
                    engine_used = "vtracer"
            if not svg_raw:
                cfg = default_config(
                    mode="spline", hierarchical="cutout", filter_speckle=int(params["speckle"]),
                    color_precision=8, layer_difference=1, max_colors=max(1, len(palette_hexes)),
                    corner_threshold=int(params["corner_threshold"]),
                    length_threshold=float(params["length_threshold"]), max_iterations=10,
                    splice_threshold=int(params.get("splice_threshold", 45)), path_precision=2, optimize=1,
                )
                svg_raw = _run_vtracer(quant_png, out_svg, cfg)
    if engine_used != "artist":
        svg_raw = re.sub(r'<\?xml[^>]*\?>', '', svg_raw or '', flags=re.I)
        svg_raw = re.sub(r'<!--\s*Generator:[\s\S]*?-->', '', svg_raw, flags=re.I).strip()
        svg_raw = _ensure_svg_viewbox(svg_raw)
    if engine_used == "vitracer":
        engine_used = "vtracer"
    if engine_used == "vtracer":
        svg_raw = _snap_svg_colors_to_palette(svg_raw, palette_hexes)
        svg_raw, pruned = prune_tiny_paths(svg_raw)
        # q_palette may contain unused colors after snap; derive from SVG actual colors for accurate slot map
        actual_colors = extract_colors(svg_raw)
        actual_slots = {c: color_slots.get(c, _slots_from_svg_colors(actual_colors).get(c, "primary")) for c in actual_colors}
        svg_raw = annotate_semantic_slots(svg_raw, actual_slots, group_by_slot=True)
    elif engine_used != "artist":
        actual_colors = extract_colors(svg_raw)
        svg_raw = annotate_semantic_slots(svg_raw, _slots_from_svg_colors(actual_colors), group_by_slot=False)
    vec_tag = ("artboard-vector-artist-r11" if engine_used == "artist"
               else (engine_used if engine_used == "omnisvg" else "vtracer-cel-redraw"))
    svg_raw = _set_root_attrs(svg_raw, {
        "data-vectorizer": vec_tag,
        "data-redraw-engine": engine_used, "data-redraw-preset": params.get("preset", "cel-vector"),
        "data-redraw-colors": int(params["colors"]), "data-redraw-speckle": int(params["speckle"]),
        "data-engine-requested": engine,
    })
    smooth_stats: Dict[str, Any] = {}
    gradient_stats: Dict[str, Any] = {}
    if effective_blend == "smooth":
        svg_raw, smooth_stats = _smoothify_cel_svg(
            svg_raw, cleaned, q_rgba, q_palette, labels,
            input_name=input_name or str(params.get("preset", "")), seed=seed,
        )
    elif effective_blend == "gradient":
        svg_raw, gradient_stats = _gradientify_cel_svg(
            svg_raw, cleaned, q_rgba, q_palette, labels,
            input_name=input_name or str(params.get("preset", "")), seed=seed,
        )
    blend_applied = bool(smooth_stats.get("applied") or gradient_stats.get("applied")
                         or artist_stats.get("applied"))
    if blend_applied:
        if effective_blend == "artist":
            svg_raw = _set_root_attrs(svg_raw, {"data-blend-mode": "artist"})
        elif effective_blend == "gradient":
            svg_raw = _set_root_attrs(svg_raw, {"data-blend-mode": "gradient"})
        elif reported_blend == "soft":
            svg_raw = _set_root_attrs(svg_raw, {"data-blend-mode": "soft", "data-blend-mode-alias-of": "smooth"})
        else:
            svg_raw = _set_root_attrs(svg_raw, {"data-blend-mode": "smooth"})
    else:
        svg_raw = _set_root_attrs(svg_raw, {"data-blend-mode": "flat"})
    svg_pre = svg_raw
    svg_final = svg_pre
    mapping: Dict[str, str] = {}
    if recolor_theme and apply_recolor:
        pal = resolve_theme_palette(recolor_theme)
        if pal is None:
            raise ValueError(f"unknown recolor theme: {recolor_theme}")
        mapping = build_recolor_map(svg_pre, pal)
        svg_final = recolor_svg(svg_pre, palette=pal, theme=recolor_theme)
    if recolor_theme and apply_recolor and mapping:
        colors_final = sorted(set(mapping.values()))
    else:
        colors_final = extract_layer_colors(svg_final)
    paths = len(re.findall(r'<path\b', svg_final, flags=re.I))
    # palette entries actually used after vector snap
    used_hex = set(extract_layer_colors(svg_pre))
    used_palette = [e for e in q_palette if e["hex"] in used_hex] or q_palette
    return {
        "svg_pre": svg_pre, "svg": svg_final, "mapping": mapping,
        "palette": used_palette, "palette_all": q_palette,
        "colors": colors_final, "color_count": len(colors_final),
        "paths": paths, "pruned_paths": pruned,
        "engine_used": engine_used, "fallback_reason": fallback_reason,
        "blend_mode": reported_blend if blend_applied else "flat",
        "smooth": smooth_stats,
        "gradient": gradient_stats,
        "artist": artist_stats,
        "bytes": len(svg_final.encode("utf-8")),
    }


def _redraw_single_impl(input_path: str | Path, output_path: Optional[str | Path], *,
                        preset: str = "cel-vector", colors: Optional[int] = None,
                        clean_bg: str = "auto", recolor_theme: str = "", engine: str = "auto",
                        speckle: Optional[int] = None, length_threshold: Optional[float] = None,
                        corner_threshold: Optional[int] = None, seed: int = 7,
                        save_preprocessed: Optional[str | Path] = None,
                        preprocessed_out: Any = None,
                        blend_mode: str = "smooth") -> Dict[str, Any]:
    """Run one redraw pass; returns result dict including private SVG/preprocess outputs."""
    from PIL import Image
    src = Path(input_path)
    if not src.is_file():
        raise FileNotFoundError(f"input image not found: {src}")
    _normalize_blend_mode(blend_mode)
    params = _redraw_preset_params(preset, colors, speckle, length_threshold, corner_threshold)
    cleaned, bg_stats = clean_background_rgba(Image.open(src), clean_bg)
    cleaned, speck_removed_px, speck_removed_n = _remove_isolated_specks(cleaned, max_area=min(6, max(1, params["speckle"] or 1)))
    if preprocessed_out is not None:
        Image.fromarray(cleaned, "RGBA").save(preprocessed_out)
    if save_preprocessed:
        sp = Path(save_preprocessed)
        sp.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(cleaned, "RGBA").save(sp)
    vec = _redraw_vectorize_quantized(
        cleaned, [], params, engine=engine, seed=seed,
        recolor_theme=recolor_theme, apply_recolor=True,
        blend_mode=blend_mode, input_name=src.name,
    )
    if output_path:
        op = Path(output_path)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(vec["svg"], encoding="utf-8")
    fg_px = int((cleaned[..., 3] >= 128).sum())
    bg_stats = dict(bg_stats)
    bg_stats.update({"isolated_speckle_removed_px": speck_removed_px, "isolated_speckle_components": speck_removed_n,
                     "foreground_px": fg_px})
    palette_public = [{"hex": e["hex"], "slot": e["slot"], "area_px": e["area_px"], "ratio": e["ratio"],
                       "L": e.get("L", 0), "chroma": e.get("chroma", 0), "hue": e.get("hue", 0)}
                      for e in vec["palette"]]
    slot_counts: Dict[str, int] = {}
    for e in palette_public:
        slot_counts[e["slot"]] = slot_counts.get(e["slot"], 0) + 1
    m = re.search(r'viewBox="\s*([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)\s*"', vec["svg"])
    vb = [float(x) for x in m.groups()] if m else []
    out = {
        "ok": True, "cmd": "redraw", "input": str(src), "output": str(output_path) if output_path else "",
        "preset": preset, "engine_requested": engine, "engine_used": vec["engine_used"],
        "fallback_reason": vec["fallback_reason"],
        "clean_bg": bg_stats.get("mode", clean_bg), "clean_bg_requested": clean_bg,
        "preprocess": bg_stats, "palette": palette_public,
        "semantic_slots": slot_counts, "colors": vec["colors"], "color_count": vec["color_count"],
        "paths": vec["paths"], "pruned_paths": vec["pruned_paths"], "bytes": vec["bytes"],
        "viewBox": vb, "recolor_theme": recolor_theme, "mapping": vec["mapping"],
        "preprocessed_png": str(save_preprocessed) if save_preprocessed else "",
        "params": {k: params[k] for k in ("colors", "speckle", "length_threshold", "corner_threshold", "preset")},
        "blend_mode": vec.get("blend_mode", "flat"),
        "blend_mode_requested": blend_mode,
        "smooth": vec.get("smooth", {}),
        "gradient": vec.get("gradient", {}),
        "artist": vec.get("artist", {}),
        "seed": int(seed),
    }
    out["_svg_pre"] = vec["svg_pre"]
    out["_svg_final"] = vec["svg"]
    out["_cleaned"] = cleaned
    return out


def redraw_svg(input_path: str | Path, output_path: Optional[str | Path] = None, *,
               preset: str = "cel-vector", colors: Optional[int] = None, clean_bg: str = "auto",
               recolor_theme: str = "", engine: str = "auto", speckle: Optional[int] = None,
               length_threshold: Optional[float] = None, corner_threshold: Optional[int] = None,
               seed: int = 7, save_preprocessed: Optional[str | Path] = None,
               blend_mode: str = "smooth") -> Dict[str, Any]:
    """Single-pass Cel-Vector redraw with semantic color slots and optional theme recolor."""
    res = _redraw_single_impl(input_path, output_path, preset=preset, colors=colors, clean_bg=clean_bg,
                              recolor_theme=recolor_theme, engine=engine, speckle=speckle,
                              length_threshold=length_threshold, corner_threshold=corner_threshold,
                              seed=seed, save_preprocessed=save_preprocessed, blend_mode=blend_mode)
    for k in ("_svg_pre", "_svg_final", "_cleaned"):
        res.pop(k, None)
    return res


def redraw_auto(input_path: str | Path, output_path: Optional[str | Path] = None, *,
                preset: str = "cel-vector", colors: Optional[int] = None, clean_bg: str = "auto",
                recolor_theme: str = "", engine: str = "auto", speckle: Optional[int] = None,
                length_threshold: Optional[float] = None, corner_threshold: Optional[int] = None,
                seed: int = 7, save_preprocessed: Optional[str | Path] = None,
                qa_out: Optional[str | Path] = None, max_rounds: int = 2,
                thresholds: Optional[Dict[str, float]] = None,
                blend_mode: str = "smooth") -> Dict[str, Any]:
    """Closed loop: redraw -> QA -> tune (1–2 rounds) -> keep best version."""
    import numpy as np
    from PIL import Image

    src = Path(input_path)
    if not src.is_file():
        raise FileNotFoundError(f"input image not found: {src}")
    _normalize_blend_mode(blend_mode)
    th = dict(QA_DEFAULTS)
    if thresholds:
        for k, v in thresholds.items():
            if v is not None:
                th[k] = float(v)
    params = _redraw_preset_params(preset, colors, speckle, length_threshold, corner_threshold)
    params["clean_bg"] = clean_bg
    history: List[Dict[str, Any]] = []
    best: Optional[Dict[str, Any]] = None
    best_score: Optional[Tuple[int, float, int, float]] = None
    best_params = dict(params)
    best_qa: Dict[str, Any] = {}
    cur_params = dict(params)
    executed = 0
    total_rounds = max(0, int(max_rounds))
    with tempfile.TemporaryDirectory(prefix="ab_redraw_auto_") as td:
        tdir = Path(td)
        for rnd in range(0, total_rounds + 1):
            cleaned_path = tdir / f"cleaned_r{rnd}.png"
            res = _redraw_single_impl(src, None, preset=preset, colors=int(cur_params["colors"]),
                                      clean_bg=str(cur_params.get("clean_bg", clean_bg)),
                                      recolor_theme="", engine=engine,
                                      speckle=int(cur_params["speckle"]),
                                      length_threshold=float(cur_params["length_threshold"]),
                                      corner_threshold=int(cur_params["corner_threshold"]),
                                      seed=seed, preprocessed_out=cleaned_path,
                                      blend_mode=blend_mode)
            svg_pre = res["_svg_pre"]
            svg_file = tdir / f"candidate_r{rnd}.svg"
            svg_file.write_text(svg_pre, encoding="utf-8")
            qa = qa_svg(svg_file, cleaned_path, thresholds=th, colors_hint=int(cur_params["colors"]),
                        speckle_hint=int(cur_params["speckle"]), clean_bg="auto",
                        render_out=None)
            executed += 1
            score = _qa_score(qa, th)
            rec = {"round": rnd, "params": {k: cur_params[k] for k in ("colors", "speckle", "length_threshold", "corner_threshold", "clean_bg")},
                   "qa": qa, "score": list(score)}
            history.append(rec)
            if best_score is None or score > best_score:
                best_score = score
                best = res
                best_params = dict(cur_params)
                best_qa = qa
            if qa.get("pass"):
                break
            nxt = _param_list_from_suggestions(qa, cur_params, th)
            if nxt == cur_params:
                break
            if rnd >= total_rounds:
                break
            cur_params = nxt
        assert best is not None
        cleaned_best = best["_cleaned"]
        cleaned_png = tdir / "best_cleaned.png"
        Image.fromarray(cleaned_best, "RGBA").save(cleaned_png)
        if save_preprocessed:
            sp = Path(save_preprocessed)
            sp.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(cleaned_best, "RGBA").save(sp)
        svg_final = best["_svg_pre"]
        mapping: Dict[str, str] = {}
        if recolor_theme:
            pal = resolve_theme_palette(recolor_theme)
            if pal is None:
                raise ValueError(f"unknown recolor theme: {recolor_theme}")
            mapping = build_recolor_map(svg_final, pal)
            svg_final = recolor_svg(svg_final, palette=pal, theme=recolor_theme)
        svg_final = _set_root_attrs(svg_final, {
            "data-redraw-auto": "1", "data-auto-rounds": executed,
            "data-redraw-colors": int(best_params["colors"]),
            "data-redraw-speckle": int(best_params["speckle"]),
        })
        if output_path:
            op = Path(output_path)
            op.parent.mkdir(parents=True, exist_ok=True)
            op.write_text(svg_final, encoding="utf-8")
        if qa_out:
            qp = Path(qa_out)
            qp.parent.mkdir(parents=True, exist_ok=True)
            qp.write_text(json.dumps(best_qa, ensure_ascii=False, indent=2), encoding="utf-8")
        final_colors = extract_colors(svg_final)
        palette_public = [{"hex": e["hex"], "slot": e["slot"], "area_px": e["area_px"], "ratio": e["ratio"],
                           "L": e.get("L", 0), "chroma": e.get("chroma", 0), "hue": e.get("hue", 0)}
                          for e in best["palette"]]
        slot_counts: Dict[str, int] = {}
        for e in palette_public:
            slot_counts[e["slot"]] = slot_counts.get(e["slot"], 0) + 1
        m = re.search(r'viewBox="\s*([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)[ ,]+([-0-9.]+)\s*"', svg_final)
        vb = [float(x) for x in m.groups()] if m else []
        bg_stats = dict(best["preprocess"])
        bg_stats.update({
            "isolated_speckle_removed_px": int(bg_stats.get("isolated_speckle_removed_px", 0)),
            "foreground_px": int((cleaned_best[..., 3] >= 128).sum()),
        })
        out = {
            "ok": True, "cmd": "redraw-auto", "input": str(src), "output": str(output_path) if output_path else "",
            "preset": preset, "engine_requested": engine, "engine_used": best["engine_used"],
            "fallback_reason": best["fallback_reason"],
            "clean_bg": best_params.get("clean_bg", clean_bg), "clean_bg_requested": clean_bg,
            "preprocess": bg_stats, "palette": palette_public, "semantic_slots": slot_counts,
            "colors": final_colors, "color_count": len(final_colors),
            "paths": len(re.findall(r'<path\b', svg_final, flags=re.I)),
            "pruned_paths": int(best.get("pruned_paths", 0)), "bytes": len(svg_final.encode("utf-8")),
            "viewBox": vb, "recolor_theme": recolor_theme, "mapping": mapping,
            "preprocessed_png": str(save_preprocessed) if save_preprocessed else "",
            "params": {k: best_params[k] for k in ("colors", "speckle", "length_threshold", "corner_threshold", "preset")},
            "blend_mode": best.get("blend_mode", "flat"),
            "blend_mode_requested": blend_mode,
            "smooth": best.get("smooth", {}),
            "gradient": best.get("gradient", {}),
            "artist": best.get("artist", {}),
            "seed": int(seed), "auto_tune": True, "rounds": executed,
            "rounds_history": history, "best_round": int(max(history, key=lambda r: tuple(r["score"]))["round"]) if history else 0,
            "qa": best_qa, "qa_out": str(qa_out) if qa_out else "",
            "thresholds": th,
        }
        return out


def _parse_list(text: str) -> List[str]:
    return [p.strip() for p in (text or "").split(",") if p.strip()]


def _parse_map(text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for chunk in (text or "").split(","):
        if "=" in chunk:
            a, b = chunk.split("=", 1)
            out[a.strip()] = b.strip()
    return out


def _add_redraw_args(p, *, include_auto: bool = False) -> None:
    p.add_argument("--input", required=True)
    p.add_argument("--output", "--out", dest="output", required=True)
    p.add_argument("--preset", choices=sorted(REDRAW_PRESETS.keys()), default="cel-vector")
    p.add_argument("--colors", type=int, default=None, help="量化色数：cel-vector 默认 12 / flat-icon 8 / line-art 5")
    p.add_argument("--clean-bg", choices=["auto", "white", "alpha"], default="auto")
    p.add_argument("--recolor-theme", "--theme", dest="recolor_theme", default="")
    p.add_argument("--engine", choices=["auto", "vtracer", "omnisvg"], default="auto")
    p.add_argument("--speckle", type=int, default=None)
    p.add_argument("--length-threshold", type=float, default=None)
    p.add_argument("--corner-threshold", type=int, default=None)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--blend-mode", choices=["smooth", "soft", "gradient", "flat", "artist"], default="smooth",
                   help="cel-vector 内部色块衔接三档：soft/smooth=R9 柔焦羽化（默认，兼容别名 smooth）；"
                        "gradient=R10 零模糊高清：跨界颜色渐变 + 透明度渐隐 + 等值轮廓带（0 feGaussianBlur）；flat=R8 硬切色块")
    p.add_argument("--save-preprocessed", default="")
    p.add_argument("--auto-tune", action="store_true", dest="auto_tune")
    p.add_argument("--qa-out", default="")
    p.add_argument("--max-rounds", type=int, default=2)
    p.add_argument("--min-iou", type=float, default=None)
    p.add_argument("--max-lat-delta", "--max-mean-lab-delta", dest="max_mean_lab_delta", type=float, default=None)
    p.add_argument("--max-paths", type=float, default=None)
    p.add_argument("--max-colors", type=float, default=None)
    p.add_argument("--max-halo", type=float, default=None)


def _thresholds_from_args(args) -> Dict[str, float]:
    raw = {
        "min_iou": getattr(args, "min_iou", None),
        "max_mean_lab_delta": getattr(args, "max_mean_lab_delta", None),
        "max_paths": getattr(args, "max_paths", None),
        "max_color_count": getattr(args, "max_colors", None),
        "max_edge_halo_ratio": getattr(args, "max_halo", None),
    }
    return {k: float(v) for k, v in raw.items() if v is not None}


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="Artboard V2.3.1 SVG Vectorize & Sticker Pipeline")
    sub = parser.add_subparsers(dest="cmd")

    p1 = sub.add_parser("vectorize", help="Vectorize one transparent PNG to SVG")
    p1.add_argument("--input", required=True)
    p1.add_argument("--output", default="")
    p1.add_argument("--theme", default="")
    p1.add_argument("--map", dest="mapping", default="", help="#SRC=#DST,...")
    p1.add_argument("--hue-rotate", type=float, default=0.0)
    p1.add_argument("--upscale", type=int, default=1)
    p1.add_argument("--speckle", type=int, default=4)

    p2 = sub.add_parser("split-sheet", help="Split transparent prop sheet into PNG + SVG assets")
    p2.add_argument("--sheet", required=True)
    p2.add_argument("--out-dir", required=True)
    p2.add_argument("--prefix", default="prop")
    p2.add_argument("--names", default="")
    p2.add_argument("--min-area", type=int, default=200)
    p2.add_argument("--upscale", type=int, default=1)
    p2.add_argument("--alpha-threshold", type=int, default=176)
    p2.add_argument("--theme", default="")
    p2.add_argument("--hue-rotate", type=float, default=0.0)
    p2.add_argument("--no-vector", action="store_true")

    p3 = sub.add_parser("recolor", help="Recolor an SVG to a theme palette")
    p3.add_argument("--input", required=True)
    p3.add_argument("--output", required=True)
    p3.add_argument("--theme", default="")
    p3.add_argument("--map", dest="mapping", default="", help="#SRC=#DST,...")
    p3.add_argument("--hue-rotate", type=float, default=0.0)
    p3.add_argument("--strength", type=float, default=1.0)

    p4 = sub.add_parser("wrap-sticker", help="Wrap SVG with white die-cut border/shadow + process layers")
    p4.add_argument("--input", required=True)
    p4.add_argument("--output", required=True)
    p4.add_argument("--border", type=float, default=18.0)
    p4.add_argument("--no-shadow", action="store_true")
    p4.add_argument("--process", default="", help="cutline,white_ink,spot_uv")
    p4.add_argument("--uid", default="stk")

    p5 = sub.add_parser("auto-ingest", help="Watch sheet folders; split/vectorize any prop sheets found")
    p5.add_argument("--watch-dir", action="append", required=True)
    p5.add_argument("--out-dir", required=True)
    p5.add_argument("--prefix", default="vtracer")
    p5.add_argument("--theme", default="")
    p5.add_argument("--min-area", type=int, default=300)
    p5.add_argument("--upscale", type=int, default=1)
    p5.add_argument("--names", default="")

    sub.add_parser("list-themes", help="List all legacy + PCCS/acg_color themes")

    p7 = sub.add_parser("redraw", help="Cel-Vector clean redraw (quantize + vtracer/OmniSVG + semantic slots)")
    _add_redraw_args(p7, include_auto=True)

    p8 = sub.add_parser("qa", help="Visual QA report: IoU / LAB delta / paths / colors / edge halo")
    p8.add_argument("--svg", required=True)
    p8.add_argument("--reference", "--ref", dest="reference", required=True)
    p8.add_argument("--out", default="")
    p8.add_argument("--colors", type=int, default=None)
    p8.add_argument("--speckle", type=int, default=None)
    p8.add_argument("--clean-bg", choices=["auto", "white", "alpha"], default="auto")
    p8.add_argument("--render-out", default="")
    p8.add_argument("--min-iou", type=float, default=None)
    p8.add_argument("--max-lat-delta", "--max-mean-lab-delta", dest="max_mean_lab_delta", type=float, default=None)
    p8.add_argument("--max-paths", type=float, default=None)
    p8.add_argument("--max-colors", type=float, default=None)
    p8.add_argument("--max-halo", type=float, default=None)

    p9 = sub.add_parser("redraw-auto", help="Closed loop redraw -> QA -> parameter auto-tune (1–2 rounds)")
    _add_redraw_args(p9)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "vectorize":
            res = vectorize_image(args.input, args.output or None, theme=args.theme,
                                  mapping=_parse_map(args.mapping) or None,
                                  hue_rotate=args.hue_rotate, upscale=args.upscale,
                                  config=default_config(filter_speckle=args.speckle))
            res.pop("svg", None)
        elif args.cmd == "split-sheet":
            res = split_sheet(args.sheet, args.out_dir, prefix=args.prefix, names=_parse_list(args.names),
                              min_area=args.min_area, upscale=args.upscale, theme=args.theme,
                              hue_rotate=args.hue_rotate, vectorize=not args.no_vector,
                              alpha_threshold=args.alpha_threshold)
            res.pop("results", None)
        elif args.cmd == "recolor":
            src = Path(args.input).read_text(encoding="utf-8")
            out = recolor_svg(src, theme=args.theme, mapping=_parse_map(args.mapping) or None,
                              hue_rotate=args.hue_rotate, strength=args.strength)
            Path(args.output).parent.mkdir(parents=True, exist_ok=True)
            Path(args.output).write_text(out, encoding="utf-8")
            cmap = build_recolor_map(src, resolve_theme_palette(args.theme) if args.theme else None,
                                     _parse_map(args.mapping) or None, args.hue_rotate)
            res = {"ok": True, "output": args.output, "colors": extract_colors(out), "mapping": cmap}
        elif args.cmd == "wrap-sticker":
            res = wrap_sticker(args.input, args.output, border=args.border, shadow=not args.no_shadow,
                               processes=_parse_list(args.process), uid=args.uid)
            res.pop("svg", None)
        elif args.cmd == "auto-ingest":
            res = auto_ingest(args.watch_dir, args.out_dir, prefix=args.prefix, min_area=args.min_area,
                              upscale=args.upscale, theme=args.theme, names=_parse_list(args.names) or None)
        elif args.cmd == "list-themes":
            res = {"ok": True, "themes": sorted(THEME_PALETTES.keys()),
                   "pccs_themes": [k for k in PCCS_THEME_KEYS if k in THEME_PALETTES],
                   "aliases": dict(THEME_ALIASES)}
        elif args.cmd in ("redraw", "redraw-auto"):
            common = dict(
                preset=args.preset, colors=args.colors, clean_bg=args.clean_bg,
                recolor_theme=args.recolor_theme, engine=args.engine, speckle=args.speckle,
                length_threshold=args.length_threshold, corner_threshold=args.corner_threshold,
                seed=args.seed, save_preprocessed=args.save_preprocessed or None,
                qa_out=args.qa_out or None, max_rounds=args.max_rounds,
                thresholds=_thresholds_from_args(args) or None,
                blend_mode=args.blend_mode,
            )
            if args.cmd == "redraw-auto" or getattr(args, "auto_tune", False):
                res = redraw_auto(args.input, args.output, **common)
            else:
                res = redraw_svg(args.input, args.output, preset=args.preset, colors=args.colors,
                                 clean_bg=args.clean_bg, recolor_theme=args.recolor_theme, engine=args.engine,
                                 speckle=args.speckle, length_threshold=args.length_threshold,
                                 corner_threshold=args.corner_threshold, seed=args.seed,
                                 save_preprocessed=args.save_preprocessed or None,
                                 blend_mode=args.blend_mode)
        elif args.cmd == "qa":
            res = qa_svg(args.svg, args.reference, thresholds=_thresholds_from_args(args) or None,
                         colors_hint=args.colors, speckle_hint=args.speckle, clean_bg=args.clean_bg,
                         render_out=args.render_out or None)
            if args.out:
                qp = Path(args.out)
                qp.parent.mkdir(parents=True, exist_ok=True)
                qp.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            parser.print_help()
            return 2
    except Exception as exc:  # noqa: BLE001
        if args.cmd in ("redraw", "redraw-auto", "qa"):
            print(json.dumps({"ok": False, "cmd": args.cmd, "error": type(exc).__name__, "detail": str(exc)},
                             ensure_ascii=False))
            return 1
        raise
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
