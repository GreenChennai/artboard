# -*- coding: utf-8 -*-
"""Artboard V2.4 Stylized Title Engine V9 (commercial agency typography & material compiler).

Designed to eliminate all 10 systemic defects audited against commercial ACG/editorial lettering:
1. Case-hygiene gate: never renders ALL-CAPS connected cursive script (auto Title Case).
2. 10 structurally distinct archetypes (zero pink/mint sticker monoculture):
   holo_jelly, chrome_sport, sticker_script, bubble_candy, pop_cutout,
   retro_extrude, block_checker, calligraphic_neon, pixel_bitmap, cross_stitch.
3. Zero clashing painterly raster clipart: 100% style-native procedural vector ornaments
   (Z-interleaved orbital swooshes, vertex flares, comic ticks, dashed stitches, pixel/cross-stitch).
4. True per-glyph choreography: alternating tilt, baseline bounce, hero scale hierarchy,
   optical negative-kerning overlap, and per-glyph Z-order cast shadows.
5. Authentic material shaders: 6-stop horizon-break Y2K chrome, 6-stop monotonic OKLCH holo,
   geometry-conforming curved jelly specular crescents (pathops erode - translate),
   negative-eroded sign-painter inner inline, 45° hatched 3D extrusion, halftone dot-gradient block,
   zero-sticker 2-pass Gaussian calligraphic neon bloom, Bayer 4x4 grid-locked pixel art,
   and openwork x-stitch embroidery with cloud-welded contour + offset block shadow.
6. Contrasting bilingual/secondary lockup: pill badge / editorial tracked / arched micro
   (never clones the hero sticker stack onto subtitles).
7. Smart 2-line asymmetric lockup for long CJK/wide phrases, word-space integrity gate,
   and stroke-density compensation for sparse glyphs (e.g. '一墨').
"""
from __future__ import annotations

import html
import math
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import acg_color as ac
import _gem_shader as gs

ROOT_DIR = Path(__file__).resolve().parent.parent
FONTS_DIR = ROOT_DIR / "fonts"

# ---------------------------------------------------------------------------
# Archetype definitions & local OFL font stacks
# ---------------------------------------------------------------------------

V9_STYLES = (
    "holo_jelly",
    "chrome_sport",
    "sticker_script",
    "bubble_candy",
    "pop_cutout",
    "retro_extrude",
    "block_checker",
    "calligraphic_neon",
    "pixel_bitmap",
    "cross_stitch",
)

CURSIVE_SLUGS = {
    "english-pacifico",
    "english-lobster",
    "english-great-vibes",
    "english-miss-fajardose",
    "english-shantell",
    "english-trochut",
}

STYLE_FONT_STACKS: Dict[str, List[Tuple[str, Optional[Dict[str, float]]]]] = {
    "holo_jelly": [
        ("english-pacifico", None),
        ("english-cherry-bomb-one", None),
        ("zcool-kuaile", None),
        ("zcool-qingke-huangyou", None),
    ],
    "chrome_sport": [
        ("english-syne", {"wght": 800}),
        ("english-roboto-flex", {"wght": 900, "slnt": -10, "wdth": 100}),
        ("smiley-sans", None),
        ("alimama-shuheiti", None),
        ("source-han-sans", {"wght": 900}),
    ],
    "sticker_script": [
        ("english-pacifico", None),
        ("english-lobster", None),
        ("zcool-kuaile", None),
        ("taobao-maicai", None),
        ("ma-shan-zheng", None),
    ],
    "bubble_candy": [
        ("english-cherry-bomb-one", None),
        ("english-baloo-2", {"wght": 800}),
        ("zcool-kuaile", None),
        ("zcool-qingke-huangyou", None),
    ],
    "pop_cutout": [
        ("english-bungee", None),
        ("english-luckiest-guy", None),
        ("douyin-sans", None),
        ("alimama-shuheiti", None),
        ("zcool-qingke-huangyou", None),
    ],
    "retro_extrude": [
        ("english-lobster", None),
        ("english-bungee", None),
        ("alimama-dongfangdakai", None),
        ("source-han-serif", {"wght": 900}),
    ],
    "block_checker": [
        ("english-bungee", None),
        ("english-sigmar", None),
        ("alimama-shuheiti", None),
        ("zcool-qingke-huangyou", None),
    ],
    "calligraphic_neon": [
        ("english-great-vibes", None),
        ("english-playfair-display", {"wght": 700}),
        ("source-han-serif", {"wght": 700}),
        ("lxgw-wenkai", None),
    ],
    "pixel_bitmap": [
        ("english-press-start-2p", None),
        ("alimama-shuheiti", None),
        ("zcool-kuaile", None),
    ],
    "cross_stitch": [
        ("english-pacifico", None),
        ("english-lobster", None),
        ("zcool-kuaile", None),
        ("taobao-maicai", None),
    ],
}

STYLE_DEFAULT_SUBTITLE: Dict[str, str] = {
    "holo_jelly": "pill",
    "chrome_sport": "editorial",
    "sticker_script": "pill",
    "bubble_candy": "pill",
    "pop_cutout": "pill",
    "retro_extrude": "editorial",
    "block_checker": "pill",
    "calligraphic_neon": "editorial",
    "pixel_bitmap": "pill",
    "cross_stitch": "pill",
}

STYLE_DEFAULT_MODES: Dict[str, str] = {
    "holo_jelly": "nocturnal_holo",
    "chrome_sport": "nocturnal_holo",
    "sticker_script": "sweet_editorial",
    "bubble_candy": "sweet_editorial",
    "pop_cutout": "pop_rock",
    "retro_extrude": "sweet_editorial",
    "block_checker": "pop_rock",
    "calligraphic_neon": "nocturnal_holo",
    "pixel_bitmap": "pop_rock",
    "cross_stitch": "airy_craft",
}

_FONT_FILE_CACHE: Dict[Tuple[str, str], dict] = {}


# ---------------------------------------------------------------------------
# Font discovery & pathops glyph extraction
# ---------------------------------------------------------------------------

def _find_font_file(slug: str) -> Optional[Path]:
    s = str(slug or "").strip()
    if not s:
        return None
    p = Path(s)
    if p.is_file() and p.suffix.lower() in (".ttf", ".otf", ".ttc"):
        return p
    d = FONTS_DIR / s
    if d.is_dir():
        cands = sorted(
            [f for f in d.iterdir() if f.is_file() and f.suffix.lower() in (".ttf", ".otf")],
            key=lambda x: ("italic" in x.name.lower(), x.name.lower()),
        )
        if cands:
            return cands[0]
    for sub in FONTS_DIR.iterdir():
        if sub.is_dir() and sub.name.lower() == s.lower():
            cands = sorted([f for f in sub.iterdir() if f.is_file() and f.suffix.lower() in (".ttf", ".otf")])
            if cands:
                return cands[0]
    return None


def _load_font_handle(slug: str, axes: Optional[Dict[str, float]] = None) -> Optional[dict]:
    path = _find_font_file(slug)
    if path is None:
        return None
    ax_key = ",".join(f"{k}={v}" for k, v in sorted((axes or {}).items()))
    ckey = (str(path.resolve()), ax_key)
    if ckey in _FONT_FILE_CACHE:
        return _FONT_FILE_CACHE[ckey]
    from fontTools.ttLib import TTFont
    tt = TTFont(str(path))
    if axes and "fvar" in tt:
        try:
            from fontTools.varLib.instancer import instantiateVariableFont
            tt = instantiateVariableFont(tt, axes, inplace=False)
        except Exception:
            pass
    cmap = tt.getBestCmap() or {}
    gs = tt.getGlyphSet()
    upm = float(tt["head"].unitsPerEm or 1000)
    h = {
        "slug": slug,
        "path": path,
        "tt": tt,
        "cmap": cmap,
        "gs": gs,
        "upm": upm,
        "is_cursive": slug.lower() in CURSIVE_SLUGS,
        "glyphs": {},
    }
    _FONT_FILE_CACHE[ckey] = h
    return h


def _resolve_handles(style: str, font_slug: str = "", font_cjk_slug: str = "") -> List[dict]:
    """Return lazy font specs (only loaded on demand when a glyph needs them)."""
    stack = list(STYLE_FONT_STACKS.get(style, STYLE_FONT_STACKS["sticker_script"]))
    if font_slug:
        stack.insert(0, (font_slug, None))
    if font_cjk_slug:
        stack.insert(1 if font_slug else 0, (font_cjk_slug, None))
    # Static fast fallbacks first; heavy CJK VF only if nothing else has the glyph
    stack.extend([
        ("zcool-kuaile", None),
        ("alimama-shuheiti", None),
        ("english-baloo-2", {"wght": 700}),
        ("source-han-sans", None),
    ])
    specs: List[dict] = []
    seen = set()
    for slug, axes in stack:
        key = (slug, str(axes))
        if key in seen:
            continue
        seen.add(key)
        p = _find_font_file(slug)
        if p is not None:
            specs.append({
                "slug": slug,
                "axes": axes,
                "path": p,
                "is_cursive": slug.lower() in CURSIVE_SLUGS,
                "_handle": None,
            })
    return specs


def _ensure_loaded(spec: dict) -> Optional[dict]:
    if spec.get("_handle") is None:
        spec["_handle"] = _load_font_handle(spec["slug"], spec.get("axes"))
    return spec["_handle"]


def _pathops_to_d(path) -> str:
    from fontTools.pens.svgPathPen import SVGPathPen
    pen = SVGPathPen(None, ntos=lambda v: f"{v:.2f}")
    path.draw(pen)
    return pen.getCommands()


def _extract_glyph_v9(handle: dict, ch: str) -> Optional[dict]:
    if ch in handle["glyphs"]:
        return handle["glyphs"][ch]
    gname = handle["cmap"].get(ord(ch))
    if gname is None:
        handle["glyphs"][ch] = None
        return None
    import pathops
    from fontTools.pens.basePen import BasePen
    from fontTools.pens.boundsPen import BoundsPen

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
    g = gs[gname]
    pen = _POPen(gs)
    g.draw(pen)
    raw = pen.path.transform(1.0 / upm, 0, 0, -1.0 / upm, 0, 0)
    clean = pathops.Path()
    try:
        pathops.union([raw], clean.getPen())
    except Exception:
        clean = raw
    bp = BoundsPen(gs)
    g.draw(bp)
    b = bp.bounds
    adv = float(g.width) / upm
    bbox = (b[0] / upm, -b[3] / upm, b[2] / upm, -b[1] / upm) if b else (0.0, -0.72, adv, 0.0)
    bw = max(1e-4, bbox[2] - bbox[0])
    bh = max(1e-4, bbox[3] - bbox[1])
    gl = {
        "ch": ch,
        "path": clean,
        "d": _pathops_to_d(clean),
        "adv": adv,
        "bbox": bbox,
        "aspect_hw": bh / bw,
        "font": handle["slug"],
        "is_cursive": handle["is_cursive"],
    }
    handle["glyphs"][ch] = gl
    return gl


def _pick_glyph(ch: str, handles: List[dict]) -> Optional[dict]:
    is_cjk = ord(ch) >= 0x2E80
    # Prefer CJK-native font for CJK chars, Latin display font for Latin chars
    if is_cjk:
        for spec in handles:
            if not spec["slug"].startswith("english-"):
                h = _ensure_loaded(spec)
                if h is not None:
                    gl = _extract_glyph_v9(h, ch)
                    if gl is not None and gl["d"]:
                        return gl
    for spec in handles:
        h = _ensure_loaded(spec)
        if h is not None:
            gl = _extract_glyph_v9(h, ch)
            if gl is not None and gl["d"]:
                return gl
    return None


# ---------------------------------------------------------------------------
# Case hygiene, smart line-breaking & per-glyph choreography
# ---------------------------------------------------------------------------

def _is_cjk_char(ch: str) -> bool:
    cp = ord(ch)
    return (0x2E80 <= cp <= 0x9FFF) or (0x3040 <= cp <= 0x30FF) or (0xAC00 <= cp <= 0xD7AF)


def _normalize_case_for_cursive(text: str, handles: List[dict], lock_case: bool = False) -> Tuple[str, bool]:
    """Never allow ALL-CAPS connected cursive script (fixes MIDNIGHT defect)."""
    primary_latin = next((h for h in handles if h["slug"].startswith("english-")), handles[0] if handles else None)
    if not primary_latin or not primary_latin.get("is_cursive") or lock_case:
        return text, False
    # Check Latin segments >= 3 letters that are all uppercase
    changed = False

    def _fix_word(m):
        nonlocal changed
        w = m.group(0)
        if len(w) >= 3 and w.isupper():
            changed = True
            return w[0].upper() + w[1:].lower()
        return w

    fixed = re.sub(r"[A-Za-zÀ-ÖØ-öø-ÿ]{3,}", _fix_word, text)
    return fixed, changed


_CONNECTOR_WORDS = {
    "no", "the", "of", "and", "&", "in", "to", "a", "an", "at", "my",
    "la", "le", "de", "by", "for", "on", "with", "之", "的", "与", "·",
}


def _split_lines_smart(text: str, layout: str, style: str = "") -> Tuple[List[str], bool]:
    """Break titles into sculpted asymmetric 2-line mini-poster lockups."""
    clean = " ".join(text.strip().split())
    if "\n" in text:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        return lines[:2], len(lines) > 1
    words = clean.split(" ")
    cjk_count = sum(1 for c in clean if _is_cjk_char(c))
    eff_units = sum(1.0 if _is_cjk_char(c) else (0.58 if c != " " else 0.35) for c in clean)

    is_mini = (layout == "mini_poster") or (
        layout == "auto"
        and style in ("holo_jelly", "sticker_script", "bubble_candy", "calligraphic_neon", "cross_stitch")
        and (len(words) >= 2 or cjk_count >= 5)
    )
    want_two = is_mini or (layout == "two_line") or (
        layout in ("auto", "standard", "staggered", "bilingual_hero")
        and (cjk_count >= 6 or eff_units >= 8.2)
    )
    if not want_two:
        return [clean], False

    if len(words) >= 2:
        # Mini-poster smart connector split: e.g. 'Yuki no Sei' -> ['Yuki', 'no Sei'], 'Elysia The Blue Ribbon' -> ['Elysia', 'The Blue Ribbon']
        if len(words) == 2:
            return [words[0], words[1]], True
        if len(words) == 3 and words[1].lower() in _CONNECTOR_WORDS:
            return [words[0], f"{words[1]} {words[2]}"], True
        best_i = 1
        best_diff = 1e9
        for i in range(1, len(words)):
            l1 = " ".join(words[:i])
            diff = abs(len(l1) / max(1, len(clean)) - 0.44)
            if diff < best_diff:
                best_diff = diff
                best_i = i
        return [" ".join(words[:best_i]), " ".join(words[best_i:])], True

    # Pure CJK string: sculpted 2-line split (e.g. 2+3, 2+4, 4+5)
    n = len(clean)
    if n <= 3:
        return [clean], False
    cut = max(2, min(n - 2, int(round(n * 0.44))))
    if n == 5:
        cut = 2
    elif n == 6:
        cut = 2 if clean[:2] in ("夏夜", "冬日", "春日", "秋夜", "星穹", "午夜", "白昼") else 3
    elif n == 8:
        cut = 4
    elif n == 9:
        cut = 4
    return [clean[:cut], clean[cut:]], True


def _build_affine_path(gl_path, px: float, py: float, fs: float, sx: float, sy: float,
                       rot_deg: float, skew_deg: float, cx_em: float, cy_em: float):
    """Apply exact 2D affine matrix to a pathops.Path in canvas pixel coordinates."""
    import pathops
    # Build matrix: T(px,py) * R(rot) * SkewX(skew) * S(fs*sx, fs*sy) * T(-cx_em, -cy_em)
    rad = math.radians(rot_deg)
    cr, sr = math.cos(rad), math.sin(rad)
    sk = math.tan(math.radians(skew_deg))
    a0, b0 = fs * sx, 0.0
    c0, d0 = fs * sy * sk, fs * sy
    # Multiply by R(rot): [[cr, -sr], [sr, cr]]
    a = cr * a0 - sr * b0
    b = sr * a0 + cr * b0
    c = cr * c0 - sr * d0
    d = sr * c0 + cr * d0
    # Translation: px + a*(-cx_em) + c*(-cy_em), py + b*(-cx_em) + d*(-cy_em)
    tx = px - a * cx_em - c * cy_em
    ty = py - b * cx_em - d * cy_em
    # pathops.Path.transform takes (scaleX, skewY, skewX, scaleY, transX, transY)
    # Wait: verify pathops transform order: (a, b, c, d, tx, ty) where x' = a*x + c*y + tx, y' = b*x + d*y + ty
    # Actually pathops uses FontTools order: (xx, xy, yx, yy, dx, dy) -> x'=xx*x + yx*y + dx, y'=xy*x + yy*y + dy
    return gl_path.transform(a, b, c, d, tx, ty)


def _choreograph_glyph(style: str, idx: int, line_len: int, ch: str, gl: dict,
                       rng: random.Random, is_cursive_run: bool) -> Dict[str, float]:
    """Per-glyph tilt, baseline bounce, scale contrast, and sparse-glyph compensation."""
    rot = 0.0
    dy = 0.0
    sx = 1.0
    sy = 1.0
    skew = 0.0
    sparse_boost = False

    # Stroke-density / aspect compensation for ultra-flat CJK glyphs like '一', '二', '三'
    if _is_cjk_char(ch) and gl["aspect_hw"] < 0.46:
        sparse_boost = True

    if style == "bubble_candy":
        rot = ((-9.5, 8.2, -6.4, 9.0)[idx % 4] + rng.uniform(-1.5, 1.5))
        dy = (-0.075, 0.055, -0.045, 0.060)[idx % 4]
        sc = (1.14 if idx == 0 else (0.96, 1.05, 0.98, 1.08)[idx % 4])
        sx, sy = sc, sc * 1.03
    elif style == "pop_cutout":
        rot = ((-11.5, 9.8, -8.0, 12.2, -6.5)[idx % 5] + rng.uniform(-1.8, 1.8))
        dy = (-0.095, 0.072, -0.055, 0.085, -0.035)[idx % 5]
        sc = 1.18 if idx == 0 else (0.92, 1.08, 0.96, 1.12, 1.0)[idx % 5]
        sx, sy = sc, sc
    elif style in ("sticker_script", "holo_jelly"):
        damp = 0.28 if is_cursive_run else 1.0
        wave = -0.055 * math.sin(math.pi * (idx + 0.5) / max(1, line_len))
        rot = ((-5.5, 4.2, -3.5, 5.0)[idx % 4] + rng.uniform(-0.9, 0.9)) * damp
        dy = wave + ((-0.04, 0.035, -0.025, 0.03)[idx % 4]) * damp
        sc = (1.12 if idx == 0 else (0.98, 1.03, 0.97, 1.04)[idx % 4])
        sc = 1.0 + (sc - 1.0) * (0.45 if is_cursive_run else 1.0)
        sx, sy = sc, sc * 1.02
    elif style == "chrome_sport":
        rise = -0.065 * ((idx + 0.5) / max(1, line_len) - 0.5)
        rot = -1.6
        dy = rise
        skew = -10.5
        sx, sy = 1.05, 1.24
    elif style == "retro_extrude":
        arch = -0.048 * math.sin(math.pi * (idx + 0.5) / max(1, line_len))
        rot = (-2.6 if idx % 2 == 0 else 2.2) * (0.35 if is_cursive_run else 1.0)
        dy = arch + (-0.018 if idx % 2 == 0 else 0.018)
        sx, sy = (1.10 if idx == 0 else 1.0), 1.06
    elif style == "block_checker":
        rot = (-3.2 if idx % 2 == 0 else 2.8)
        dy = (-0.055 if idx % 2 == 0 else 0.035)
        sx, sy = (1.08 if idx == 0 else 1.0), (1.06 if idx % 2 == 0 else 0.98)
    elif style == "calligraphic_neon":
        rot = 0.0
        dy = -0.02 * math.sin(math.pi * (idx + 0.5) / max(1, line_len))
        sc = 1.24 if idx == 0 else 1.0
        sx, sy = sc, sc

    if sparse_boost:
        # Preserve authentic calligraphic brush taper (NEVER vertically bloat '一' into a sausage!)
        rot = -4.5
        sx *= 0.92
        sy *= 0.94
        dy -= 0.06

    return {
        "rot": rot,
        "dy_fs": dy,
        "sx": sx,
        "sy": sy,
        "skew": skew,
        "sparse_boost": sparse_boost,
    }


def _layout_glyphs_v9(
    text: str,
    style: str,
    width: int,
    height: int,
    handles: List[dict],
    layout: str,
    rng: random.Random,
) -> Tuple[List[dict], List[str], float, Tuple[float, float, float, float], bool, bool]:
    """Lay out glyphs across 1 or 2 asymmetric interlocking mini-poster tiers with hero-glyph scaling."""
    lines, two_line = _split_lines_smart(text, layout, style=style)
    missing: List[str] = []
    mini_mode = (layout == "mini_poster") or (
        layout == "auto" and style in ("holo_jelly", "sticker_script", "bubble_candy", "calligraphic_neon", "cross_stitch")
    )

    # Tighter optical packing for Kawaii/Pop/Sticker so glyphs physically interlock
    track_map = {
        "bubble_candy": 0.89,
        "pop_cutout": 0.91,
        "sticker_script": 0.88,
        "holo_jelly": 0.90,
        "chrome_sport": 0.94,
        "retro_extrude": 0.93,
        "block_checker": 0.94,
        "calligraphic_neon": 0.97,
    }
    base_track = track_map.get(style, 0.93)
    word_space_em = 0.34  # Explicit word-space integrity guarantee

    # Measure each line in em units first
    line_records = []
    for li, ln in enumerate(lines):
        # Asymmetric tier hierarchy: top tier 0.88x, bottom anchor tier 1.12x
        line_scale = (0.88 if li == 0 else 1.12) if two_line else 1.0
        # Identify connector word spans so 'no', 'the', 'of', '&' shrink into interlocking pockets!
        words_ln = ln.split(" ")
        word_is_conn = [w.lower() in _CONNECTOR_WORDS and len(words_ln) >= 2 for w in words_ln]
        x_em = 0.0
        glyphs_in_line = []
        non_space_chars = [c for c in ln if c != " "]
        ns_idx = 0
        for ci, ch in enumerate(ln):
            if ch == " ":
                x_em += word_space_em * line_scale
                continue
            gl = _pick_glyph(ch, handles)
            if gl is None:
                missing.append(ch)
                x_em += 0.55 * line_scale
                continue
            w_idx = ln[:ci].count(" ")
            is_conn = bool(mini_mode and w_idx < len(word_is_conn) and word_is_conn[w_idx])
            is_cursive_run = bool(gl["is_cursive"]) and (not _is_cjk_char(ch))
            pose = _choreograph_glyph(style, ns_idx, len(non_space_chars), ch, gl, rng, is_cursive_run)

            # V10 Mini-Poster Hero-Glyph Scale Hierarchy & Musical Rhythm!
            if mini_mode:
                if is_conn:
                    pose["sx"] *= 0.62
                    pose["sy"] *= 0.62
                    pose["dy_fs"] -= 0.14
                    pose["rot"] = -8.0
                elif ns_idx == 0:
                    # Dramatic hero initial scaling (1.52x Tier 1, 1.34x Tier 2) — title becomes a mini-poster!
                    hero_mul = 1.52 if li == 0 else 1.34
                    pose["sx"] *= hero_mul
                    pose["sy"] *= hero_mul
                    pose["rot"] = (-9.0 if li == 0 else -5.5) * (0.55 if is_cursive_run else 1.0)
                    pose["dy_fs"] -= 0.05
                elif not is_cursive_run:
                    # Expressive alternating musical scale wave on body glyphs
                    rhythm = (0.94, 1.08, 0.92, 1.12, 0.96)[ns_idx % 5]
                    pose["sx"] *= rhythm
                    pose["sy"] *= rhythm
                elif ch.isupper():
                    pose["sx"] *= 1.24
                    pose["sy"] *= 1.24

            bb = gl["bbox"]
            cx_em = 0.5 * (bb[0] + bb[2])
            cy_em = 0.5 * (bb[1] + bb[3])
            if is_cursive_run:
                adv = gl["adv"]
                step = adv * pose["sx"] * line_scale
                px_em = x_em + cx_em * pose["sx"] * line_scale
            else:
                adv = max(gl["adv"], (bb[2] - bb[0]) * 0.94)
                step = adv * base_track * pose["sx"] * line_scale
                px_em = x_em + step * 0.5
            glyphs_in_line.append({
                "ch": ch,
                "gl": gl,
                "pose": pose,
                "line": li,
                "line_scale": line_scale,
                "px_em": px_em,
                "cx_em": cx_em,
                "cy_em": cy_em,
                "word_idx": w_idx,
                "char_idx": ns_idx,
                "is_connector": is_conn,
            })
            x_em += step
            ns_idx += 1
        line_records.append({"width_em": max(0.5, x_em), "glyphs": glyphs_in_line, "scale": line_scale})

    max_line_w_em = max(r["width_em"] for r in line_records)
    total_h_em = (1.76 if two_line else 1.12)

    avail_w = width * 0.80
    avail_h = height * (0.68 if two_line else 0.58)
    fs = min(avail_w / max(0.8, max_line_w_em), avail_h / total_h_em)
    fs = max(36.0, min(fs, height * 0.62))

    # Build final transformed pathops items with clean kissing mini-poster row interlocking
    items: List[dict] = []
    cy_center = height * (0.45 if two_line else 0.47)
    row_half = fs * (0.49 if mini_mode else 0.46)
    line_ys = [cy_center - row_half, cy_center + row_half] if two_line else [cy_center]
    # Asymmetric diagonal cascade for 2-line mini-poster silhouette
    line_dx = ([-width * 0.052, width * 0.048] if (two_line and mini_mode) else ([-width * 0.035, width * 0.030] if two_line else [0.0]))

    idx_global = 0
    for li, rec in enumerate(line_records):
        lw_px = rec["width_em"] * fs
        start_x = (width - lw_px) * 0.5 + line_dx[li]
        base_y = line_ys[li]
        for ginfo in rec["glyphs"]:
            g_fs = fs * ginfo["line_scale"]
            pose = dict(ginfo["pose"])
            px = start_x + ginfo["px_em"] * fs
            py = base_y + pose["dy_fs"] * g_fs
            items.append({
                "index": idx_global,
                "ch": ginfo["ch"],
                "line": li,
                "word_idx": ginfo["word_idx"],
                "font": ginfo["gl"]["font"],
                "gl": ginfo["gl"],
                "px": px,
                "py": py,
                "fs": g_fs,
                "cx_em": ginfo["cx_em"],
                "cy_em": ginfo["cy_em"],
                "pose": pose,
                "sparse_boost": bool(pose.get("sparse_boost")),
            })
            idx_global += 1

    # Apply optional envelope wave or circular arch warp on centers & rotations
    if layout in ("arched", "envelope_wave") and len(items) >= 2:
        xs = [it["px"] for it in items]
        x0, x1 = min(xs), max(xs)
        span = max(1.0, x1 - x0)
        cx_all = 0.5 * (x0 + x1)
        for it in items:
            u = (it["px"] - cx_all) / (span * 0.5)  # -1..1
            if layout == "arched":
                arc_h = fs * 0.22
                it["py"] += arc_h * (u * u - 0.35)
                it["pose"]["rot"] += u * 14.0
            else:  # envelope_wave (OPEN*AIR groovy wave)
                it["py"] += fs * 0.12 * math.sin(u * math.pi * 0.95) - fs * 0.10 * (1.0 - u * u)
                it["pose"]["sy"] *= (1.0 + 0.14 * (1.0 - abs(u)))
                it["pose"]["rot"] += 6.0 * math.cos(u * math.pi * 0.85)

    # Realize exact transformed pathops Paths & bounding boxes
    for it in items:
        p = _build_affine_path(
            it["gl"]["path"],
            it["px"], it["py"], it["fs"],
            it["pose"]["sx"], it["pose"]["sy"],
            it["pose"]["rot"], it["pose"]["skew"],
            it["cx_em"], it["cy_em"],
        )
        it["popath"] = p
        it["d"] = _pathops_to_d(p)
        b = p.bounds
        it["bbox"] = (float(b[0]), float(b[1]), float(b[2]), float(b[3])) if b else (
            it["px"] - it["fs"] * 0.4, it["py"] - it["fs"] * 0.4,
            it["px"] + it["fs"] * 0.4, it["py"] + it["fs"] * 0.4,
        )

    if items:
        bx0 = min(it["bbox"][0] for it in items)
        by0 = min(it["bbox"][1] for it in items)
        bx1 = max(it["bbox"][2] for it in items)
        by1 = max(it["bbox"][3] for it in items)
        bounds = (bx0, by0, bx1, by1)
    else:
        bounds = (width * 0.15, height * 0.25, width * 0.85, height * 0.75)

    # Measure word-space integrity
    word_space_ok = True
    for i in range(len(items) - 1):
        a, b = items[i], items[i + 1]
        if a["line"] == b["line"] and a["word_idx"] != b["word_idx"]:
            gap = b["bbox"][0] - a["bbox"][2]
            if gap < fs * 0.14:
                word_space_ok = False

    return items, missing, fs, bounds, two_line, word_space_ok


# ---------------------------------------------------------------------------
# Pathops morphological helpers (union, stroke, erode, specular crescent, 3D sweep)
# ---------------------------------------------------------------------------

def _po_safe(path):
    """Ensure a pathops.Path contains zero CONIC verbs before draw/boolean ops."""
    if path is None:
        return path
    try:
        path.convertConicsToQuads()
    except Exception:
        pass
    return path


def _po_union(paths):
    import pathops
    valid = [_po_safe(p) for p in paths if p is not None and len(p) > 0]
    if not valid:
        return pathops.Path()
    if len(valid) == 1:
        out = pathops.Path()
        valid[0].draw(out.getPen())
        return out
    out = pathops.Path()
    pathops.union(valid, out.getPen())
    return _po_safe(out)


def _po_dilate(path, radius_px: float):
    """Exact rounded morphological dilation via pathops.stroke + union."""
    import pathops
    if path is None or len(path) == 0 or radius_px <= 0.05:
        return path
    p_safe = _po_safe(path)
    stroked = pathops.Path()
    p_safe.draw(stroked.getPen())
    stroked.stroke(
        width=2.0 * float(radius_px),
        cap=pathops.LineCap.ROUND_CAP,
        join=pathops.LineJoin.ROUND_JOIN,
        miter_limit=2.0,
    )
    _po_safe(stroked)
    out = pathops.Path()
    pathops.union([p_safe, stroked], out.getPen())
    return _po_safe(out)


def _po_erode(path, radius_px: float):
    """Exact morphological erosion: path - stroke(path, 2*r)."""
    import pathops
    if path is None or len(path) == 0 or radius_px <= 0.05:
        return path
    p_safe = _po_safe(path)
    border = pathops.Path()
    p_safe.draw(border.getPen())
    border.stroke(
        width=2.0 * float(radius_px),
        cap=pathops.LineCap.ROUND_CAP,
        join=pathops.LineJoin.ROUND_JOIN,
        miter_limit=2.0,
    )
    _po_safe(border)
    out = pathops.Path()
    pathops.difference([p_safe], [border], out.getPen())
    return _po_safe(out)


def _po_specular_crescent(path, inset_px: float, shift_x: float, shift_y: float):
    """Compute geometry-conforming top-left glossy jelly highlight crescent."""
    import pathops
    try:
        inner = _po_erode(path, inset_px)
        if inner is None or len(inner) == 0:
            return None
        shifted = _po_safe(inner.transform(1.0, 0.0, 0.0, 1.0, shift_x, shift_y))
        cres = pathops.Path()
        pathops.difference([inner], [shifted], cres.getPen())
        _po_safe(cres)
        return cres if len(cres) > 0 else None
    except Exception:
        return None


def _po_sweep_extrude(path, dx: float, dy: float, steps: int = 8):
    """Build a crisp solid 3D directional extrusion silhouette by unioning translated copies."""
    p_safe = _po_safe(path)
    copies = [p_safe.transform(1.0, 0.0, 0.0, 1.0, dx * (k / float(steps)), dy * (k / float(steps)))
              for k in range(steps + 1)]
    return _po_union(copies)


def _build_tapered_swash_path(
    p0: Tuple[float, float], p1: Tuple[float, float],
    p2: Tuple[float, float], p3: Tuple[float, float],
    w_max: float, w_tip: float = 1.6, steps: int = 24,
):
    """Build a variable-width tapered calligraphic Bezier flourish as a closed pathops.Path."""
    import pathops
    pts: List[Tuple[float, float]] = []
    for k in range(steps + 1):
        t = k / float(steps)
        mt = 1.0 - t
        x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    left_pts: List[Tuple[float, float]] = []
    right_pts: List[Tuple[float, float]] = []
    for k, (x, y) in enumerate(pts):
        t = k / float(steps)
        if k == 0:
            dx, dy = pts[1][0] - x, pts[1][1] - y
        elif k == steps:
            dx, dy = x - pts[k - 1][0], y - pts[k - 1][1]
        else:
            dx, dy = pts[k + 1][0] - pts[k - 1][0], pts[k + 1][1] - pts[k - 1][1]
        mag = max(1e-5, math.hypot(dx, dy))
        nx, ny = -dy / mag, dx / mag
        hw = w_tip + (w_max - w_tip) * (math.sin(math.pi * t) ** 0.78)
        left_pts.append((x + nx * hw, y + ny * hw))
        right_pts.append((x - nx * hw, y - ny * hw))
    poly = left_pts + list(reversed(right_pts))
    po = pathops.Path()
    if poly:
        po.moveTo(*poly[0])
        for pt in poly[1:]:
            po.lineTo(*pt)
        po.close()
    return _po_safe(po)


def _extract_tittle_star_swaps(items: List[dict], fs: float) -> List[Tuple[float, float, float]]:
    """Detect small top dots on 'i'/'j' and replace them with crisp crystal star glints."""
    import pathops
    swaps: List[Tuple[float, float, float]] = []
    for it in items:
        if it["ch"] not in ("i", "j") or it.get("popath") is None:
            continue
        contours = list(it["popath"].contours)
        if len(contours) < 2:
            continue
        gx0, gy0, gx1, gy1 = it["bbox"]
        gh = max(1.0, gy1 - gy0)
        dot_idx = None
        for ci, c in enumerate(contours):
            cb = c.bounds
            if not cb:
                continue
            ch_c = cb[3] - cb[1]
            cy_c = 0.5 * (cb[1] + cb[3])
            if ch_c < gh * 0.30 and cy_c < gy0 + gh * 0.38:
                dot_idx = ci
                swaps.append((0.5 * (cb[0] + cb[2]), cy_c, max(7.0, ch_c * 0.85)))
                break
        if dot_idx is not None:
            kept = [c for ci, c in enumerate(contours) if ci != dot_idx]
            new_p = pathops.Path()
            for c in kept:
                c.draw(new_p.getPen())
            it["popath"] = _po_safe(new_p)
            it["d"] = _pathops_to_d(it["popath"])
    return swaps


def _find_top_convex_vertices(items: List[dict], max_count: int = 3) -> List[Tuple[float, float]]:
    """Find crisp high-salience outer vertices for pinpoint chrome/neon 4-point star flares."""
    cands: List[Tuple[float, float, float]] = []
    for idx, it in enumerate(items):
        x0, y0, x1, y1 = it["bbox"]
        # Top-left shoulder, top-right corner, bottom-right exit
        if idx == 0:
            cands.append((10.0, x0 + (x1 - x0) * 0.14, y0 + (y1 - y0) * 0.12))
        if idx == len(items) - 1:
            cands.append((9.5, x1 - (x1 - x0) * 0.10, y0 + (y1 - y0) * 0.16))
            cands.append((7.5, x1 - (x1 - x0) * 0.08, y1 - (y1 - y0) * 0.18))
        if idx == len(items) // 2:
            cands.append((8.5, 0.5 * (x0 + x1), y0 + (y1 - y0) * 0.06))
    cands.sort(key=lambda t: -t[0])
    chosen: List[Tuple[float, float]] = []
    for _, x, y in cands:
        if all(math.hypot(x - ox, y - oy) > 55.0 for ox, oy in chosen):
            chosen.append((x, y))
        if len(chosen) >= max_count:
            break
    return chosen


# ---------------------------------------------------------------------------
# Procedural style-native SVG primitives (zero raster clipart!)
# ---------------------------------------------------------------------------

def _sparkle4_path(cx: float, cy: float, r: float, ratio: float = 0.22) -> str:
    """Crisp 4-point concave commercial diamond flare."""
    ir = r * ratio
    return (
        f"M {cx:.1f},{cy - r:.1f} "
        f"Q {cx + ir * 0.25:.1f},{cy - ir * 0.25:.1f} {cx + r:.1f},{cy:.1f} "
        f"Q {cx + ir * 0.25:.1f},{cy + ir * 0.25:.1f} {cx:.1f},{cy + r:.1f} "
        f"Q {cx - ir * 0.25:.1f},{cy + ir * 0.25:.1f} {cx - r:.1f},{cy:.1f} "
        f"Q {cx - ir * 0.25:.1f},{cy - ir * 0.25:.1f} {cx:.1f},{cy - r:.1f} Z"
    )


def _heart_path(cx: float, cy: float, s: float) -> str:
    return (
        f"M {cx:.1f},{cy + s * 0.85:.1f} "
        f"C {cx - s * 1.15:.1f},{cy + s * 0.15:.1f} {cx - s * 1.10:.1f},{cy - s * 0.85:.1f} {cx:.1f},{cy - s * 0.25:.1f} "
        f"C {cx + s * 1.10:.1f},{cy - s * 0.85:.1f} {cx + s * 1.15:.1f},{cy + s * 0.15:.1f} {cx:.1f},{cy + s * 0.85:.1f} Z"
    )


def _orbital_swoosh_layers(
    bounds: Tuple[float, float, float, float],
    fs: float,
    uid: str,
    grad_id: str,
    stroke_col: str,
    tilt_deg: float = -12.0,
) -> Tuple[str, str]:
    """Split a tilted elliptical ribbon into back_arc (behind text) & front_arc (in front)."""
    x0, y0, x1, y1 = bounds
    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)
    rx = max(fs * 1.35, (x1 - x0) * 0.62)
    ry = max(fs * 0.34, (y1 - y0) * 0.40)
    sw = max(4.5, fs * 0.065)
    # Upper arc goes behind glyphs, lower sweep crosses subtly across lower edge
    back_d = f"M {cx - rx:.1f},{cy:.1f} A {rx:.1f},{ry:.1f} 0 0 1 {cx + rx:.1f},{cy:.1f}"
    front_d = f"M {cx + rx:.1f},{cy:.1f} A {rx:.1f},{ry:.1f} 0 0 1 {cx - rx:.1f},{cy:.1f}"
    tf = f'transform="rotate({tilt_deg:.1f} {cx:.1f} {cy:.1f})"'
    back_svg = (
        f'<g id="{uid}_swoosh_back" {tf} opacity="0.88">'
        f'<path d="{back_d}" fill="none" stroke="{stroke_col}" stroke-width="{sw + 4.0:.1f}" stroke-linecap="round"/>'
        f'<path d="{back_d}" fill="none" stroke="url(#{grad_id})" stroke-width="{sw:.1f}" stroke-linecap="round"/>'
        f'</g>'
    )
    front_svg = (
        f'<g id="{uid}_swoosh_front" {tf} opacity="0.92">'
        f'<path d="{front_d}" fill="none" stroke="{stroke_col}" stroke-width="{sw + 3.5:.1f}" stroke-linecap="round" stroke-dasharray="{rx * 0.62:.1f} {rx * 3.0:.1f}" stroke-dashoffset="{-rx * 0.12:.1f}"/>'
        f'<path d="{front_d}" fill="none" stroke="url(#{grad_id})" stroke-width="{sw * 0.85:.1f}" stroke-linecap="round" stroke-dasharray="{rx * 0.60:.1f} {rx * 3.0:.1f}" stroke-dashoffset="{-rx * 0.13:.1f}"/>'
        f'</g>'
    )
    return back_svg, front_svg


def _comic_ticks_svg(bounds: Tuple[float, float, float, float], fs: float, primary: str, accent: str, ink: str) -> str:
    """City-Pop / Pop-Cutout dynamic outer motion ticks (//, =, lightning bolt)."""
    x0, y0, x1, y1 = bounds
    pad = fs * 0.16
    parts = ['<g data-ornament="comic-ticks">']
    # Top-left triple slash ticks
    lx, ly = x0 - pad * 0.45, y0 + fs * 0.08
    for k in range(3):
        ang = math.radians(-145 + k * 24)
        r0, r1 = fs * 0.08, fs * 0.24
        parts.append(
            f'<line x1="{lx + math.cos(ang)*r0:.1f}" y1="{ly + math.sin(ang)*r0:.1f}" '
            f'x2="{lx + math.cos(ang)*r1:.1f}" y2="{ly + math.sin(ang)*r1:.1f}" '
            f'stroke="{ink}" stroke-width="{max(4.5, fs*0.045):.1f}" stroke-linecap="round"/>'
            f'<line x1="{lx + math.cos(ang)*r0:.1f}" y1="{ly + math.sin(ang)*r0:.1f}" '
            f'x2="{lx + math.cos(ang)*r1:.1f}" y2="{ly + math.sin(ang)*r1:.1f}" '
            f'stroke="{accent}" stroke-width="{max(2.4, fs*0.024):.1f}" stroke-linecap="round"/>'
        )
    # Bottom-right crisp mini lightning bolt
    bx, by = x1 + pad * 0.15, y1 - fs * 0.15
    s = fs * 0.15
    bolt = (
        f"M {bx + s*0.3:.1f},{by - s:.1f} L {bx - s*0.45:.1f},{by + s*0.05:.1f} "
        f"L {bx + s*0.08:.1f},{by + s*0.05:.1f} L {bx - s*0.35:.1f},{by + s:.1f} "
        f"L {bx + s*0.55:.1f},{by - s*0.12:.1f} L {bx + s*0.02:.1f},{by - s*0.12:.1f} Z"
    )
    parts.append(f'<path d="{bolt}" fill="{accent}" stroke="{ink}" stroke-width="{max(2.4, fs*0.022):.1f}" stroke-linejoin="round"/>')
    parts.append(f'<path d="{_sparkle4_path(x1 + pad*0.35, y0 + fs*0.12, fs*0.14)}" fill="{primary}" stroke="#FFFFFF" stroke-width="2.2"/>')
    parts.append("</g>")
    return "".join(parts)


def _subtitle_contrasting_svg(
    subtitle: str,
    subtitle_style: str,
    bounds: Tuple[float, float, float, float],
    width: int,
    fs: float,
    p: Dict[str, str],
    uid: str,
    sparse_pockets: List[Tuple[float, float]],
) -> str:
    """Render contrasting subtitle (pill badge / clean editorial / arched micro). NEVER clones hero sticker!"""
    sub = (subtitle or "").strip()
    if not sub:
        return ""
    x0, y0, x1, y1 = bounds
    cx = 0.5 * (x0 + x1)
    sub_fs = max(16.0, min(28.0, fs * 0.22))
    esc_sub = html.escape(sub)
    # Estimate text width cleanly (CJK ~ 1.05em, Latin ~ 0.62em)
    est_w = sum(1.06 if _is_cjk_char(c) else 0.66 for c in sub) * sub_fs

    if subtitle_style == "editorial":
        ty = y1 + sub_fs * 2.15 + fs * 0.08
        col = p.get("ink", "#FFFFFF")
        return (
            f'<g id="{uid}_subtitle" data-subtitle-style="editorial">'
            f'<line x1="{cx - est_w*0.56 - 26:.1f}" y1="{ty - sub_fs*0.32:.1f}" '
            f'x2="{cx - est_w*0.56 - 8:.1f}" y2="{ty - sub_fs*0.32:.1f}" stroke="{col}" stroke-width="1.5" opacity="0.65"/>'
            f'<text x="{cx:.1f}" y="{ty:.1f}" text-anchor="middle" '
            f'font-family="Roboto Flex, MiSans, Noto Sans SC, sans-serif" font-weight="600" '
            f'font-size="{sub_fs:.1f}" letter-spacing="{max(2.0, sub_fs*0.18):.1f}" fill="{col}">{esc_sub}</text>'
            f'<line x1="{cx + est_w*0.56 + 8:.1f}" y1="{ty - sub_fs*0.32:.1f}" '
            f'x2="{cx + est_w*0.56 + 26:.1f}" y2="{ty - sub_fs*0.32:.1f}" stroke="{col}" stroke-width="1.5" opacity="0.65"/>'
            f'</g>'
        )

    if subtitle_style == "pixel_pill":
        pill_h = sub_fs * 1.85
        pill_w = est_w + sub_fs * 3.4
        px = cx
        py = y1 + pill_h * 0.90 + fs * 0.08
        pill_bg = p.get("outline", "#2C1844")
        dot_col = p.get("gold", "#FFE27A")
        return (
            f'<g id="{uid}_subtitle" data-subtitle-style="pixel_pill" shape-rendering="crispEdges">'
            f'<rect x="{px - pill_w*0.5 + 4:.1f}" y="{py - pill_h*0.5 + 4:.1f}" width="{pill_w:.1f}" height="{pill_h:.1f}" fill="{p.get("extrude", "#5A389A")}"/>'
            f'<rect x="{px - pill_w*0.5:.1f}" y="{py - pill_h*0.5:.1f}" width="{pill_w:.1f}" height="{pill_h:.1f}" fill="{pill_bg}" stroke="#FFFFFF" stroke-width="3"/>'
            f'<rect x="{px - pill_w*0.5 + 12:.1f}" y="{py - 3:.1f}" width="6" height="6" fill="{dot_col}"/>'
            f'<rect x="{px + pill_w*0.5 - 18:.1f}" y="{py - 3:.1f}" width="6" height="6" fill="{dot_col}"/>'
            f'<text x="{px:.1f}" y="{py + sub_fs*0.34:.1f}" text-anchor="middle" '
            f'font-family="Press Start 2P, MiSans, monospace" font-weight="700" '
            f'font-size="{max(13.0, sub_fs*0.80):.1f}" letter-spacing="1.6" fill="#FFFFFF">{esc_sub}</text>'
            f'</g>'
        )

    # Default: high-contrast solid pill badge ('• SUBTITLE •') nestled cleanly below or in sparse pocket
    pill_h = sub_fs * 1.85
    pill_w = est_w + sub_fs * 3.6
    if sparse_pockets and pill_w < (x1 - x0) * 0.55:
        px, py = sparse_pockets[0]
        px = max(pill_w * 0.5 + 18, min(width - pill_w * 0.5 - 18, px))
    else:
        px = cx
        py = y1 + pill_h * 0.85 + fs * 0.08

    pill_bg = p.get("outline", p.get("deep", "#3A2248"))
    # Ensure white text inside pill has crisp WCAG >= 4.5:1
    pill_fg = "#FFFFFF"
    if ac.wcag_contrast("#FFFFFF", pill_bg) < 4.2:
        pill_bg = p.get("deep", "#2B1E38")
    dot_col = p.get("accent", "#FFE27A")
    return (
        f'<g id="{uid}_subtitle" data-subtitle-style="pill">'
        f'<rect x="{px - pill_w*0.5 + 3:.1f}" y="{py - pill_h*0.5 + 3:.1f}" '
        f'width="{pill_w:.1f}" height="{pill_h:.1f}" rx="{pill_h*0.5:.1f}" fill="{p.get("shadow", "#1A1228")}" opacity="0.32"/>'
        f'<rect x="{px - pill_w*0.5:.1f}" y="{py - pill_h*0.5:.1f}" '
        f'width="{pill_w:.1f}" height="{pill_h:.1f}" rx="{pill_h*0.5:.1f}" '
        f'fill="{pill_bg}" stroke="#FFFFFF" stroke-width="2.6"/>'
        f'<circle cx="{px - pill_w*0.5 + sub_fs*0.72:.1f}" cy="{py:.1f}" r="{max(2.6, sub_fs*0.14):.1f}" fill="{dot_col}"/>'
        f'<circle cx="{px + pill_w*0.5 - sub_fs*0.72:.1f}" cy="{py:.1f}" r="{max(2.6, sub_fs*0.14):.1f}" fill="{dot_col}"/>'
        f'<text x="{px:.1f}" y="{py + sub_fs*0.35:.1f}" text-anchor="middle" '
        f'font-family="MiSans, Roboto Flex, Noto Sans SC, sans-serif" font-weight="700" '
        f'font-size="{sub_fs:.1f}" letter-spacing="{max(1.2, sub_fs*0.09):.1f}" fill="{pill_fg}">{esc_sub}</text>'
        f'</g>'
    )


# ---------------------------------------------------------------------------
# Specialized Grid Renderers: 100% Grid-Locked Pixel Art & Cross-Stitch
# ---------------------------------------------------------------------------

_BAYER_4X4 = np.array([
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
], dtype=np.float32) / 16.0


def _rasterize_grid_mask(text: str, handles: List[dict], grid_h: int, word_space_ratio: float = 0.52,
                         min_stroke_dilate: int = 0) -> Tuple[np.ndarray, List[Tuple[int, int, int, int]], bool]:
    """Rasterize arbitrary CJK/Latin text onto a crisp binary grid with guaranteed word spaces.
    Handles embedded-bitmap pixel fonts (like Fusion Pixel 12px) cleanly via native strike or vector fallback.
    """
    cjk_specs = [h for h in handles if not h["slug"].startswith("english-")] or handles
    lat_specs = [h for h in handles if h["slug"].startswith("english-")] or handles

    def _render_char_arr(ch: str) -> Optional[np.ndarray]:
        specs = cjk_specs if _is_cjk_char(ch) else lat_specs
        for sp in specs:
            sz = 12 if "fusion-pixel-12px" in sp["slug"] else (
                max(12, grid_h) if _is_cjk_char(ch) else max(12, int(round(grid_h * 0.88)))
            )
            try:
                fnt = ImageFont.truetype(str(sp["path"]), size=sz)
                bb = fnt.getbbox(ch)
                if not bb:
                    continue
                gw = max(1, bb[2] - bb[0] + 6)
                gh = max(1, sz + 14)
                im = Image.new("L", (gw, gh), 0)
                dr = ImageDraw.Draw(im)
                dr.text((-bb[0] + 3, 4), ch, fill=255, font=fnt)
                arr = np.asarray(im) >= 100
                if int(arr.sum()) < 4:
                    continue
                # Scale native 12px strike cleanly up to grid_h if needed
                if sz != grid_h and "fusion-pixel-12px" in sp["slug"] and grid_h > 14:
                    ys0, xs0 = np.where(arr)
                    sub0 = arr[ys0[0]:ys0[-1] + 1, xs0[0]:xs0[-1] + 1]
                    scale = max(1, int(round(grid_h / 12.0)))
                    sub = np.repeat(np.repeat(sub0, scale, axis=0), scale, axis=1)
                    return sub
                xs = np.where(arr.any(axis=0))[0]
                ys = np.where(arr.any(axis=1))[0]
                if xs.size == 0 or ys.size == 0:
                    continue
                return arr[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]
            except Exception:
                continue
        return None

    # Measure token-by-token so whitespace NEVER collapses
    glyph_imgs: List[Tuple[Optional[np.ndarray], int, int]] = []
    space_cols = max(5, int(round(grid_h * word_space_ratio)))
    word_idx = 0
    for ch in text:
        if ch == " ":
            glyph_imgs.append((None, space_cols, word_idx))
            word_idx += 1
            continue
        sub = _render_char_arr(ch)
        if sub is None:
            glyph_imgs.append((None, space_cols, word_idx))
            continue
        glyph_imgs.append((sub, sub.shape[1], word_idx))

    max_h = max([img.shape[0] for img, _, _ in glyph_imgs if img is not None] or [grid_h])
    gap_cols = max(2, int(round(grid_h * 0.11)))
    total_cols = sum(w + (gap_cols if img is not None else 0) for img, w, _ in glyph_imgs) + 8
    total_rows = max(grid_h, max_h) + 12
    mask = np.zeros((total_rows, max(12, total_cols)), dtype=bool)
    word_boxes: List[Tuple[int, int, int, int]] = []

    cx = 4
    cur_word = -1
    w_x0 = 4
    for img, w, widx in glyph_imgs:
        if img is None:
            if cur_word != -1 and cx > w_x0:
                word_boxes.append((w_x0, 0, cx, total_rows))
                cur_word = -1
            cx += w
            continue
        if cur_word != widx:
            cur_word = widx
            w_x0 = cx
        h_g, w_g = img.shape
        # Baseline-friendly vertical centering
        y0 = max(2, (total_rows - h_g) // 2)
        mask[y0:y0 + h_g, cx:cx + w_g] |= img
        cx += w_g + gap_cols
    if cur_word != -1 and cx > w_x0:
        word_boxes.append((w_x0, 0, cx, total_rows))

    if min_stroke_dilate > 0:
        mask = _dilate_grid(mask, min_stroke_dilate, circular=False)

    # Tight vertical trim with 4px pad
    ys = np.where(mask.any(axis=1))[0]
    xs = np.where(mask.any(axis=0))[0]
    if ys.size > 0 and xs.size > 0:
        y0 = max(0, int(ys[0]) - 3)
        y1 = min(mask.shape[0], int(ys[-1]) + 4)
        x0 = max(0, int(xs[0]) - 3)
        x1 = min(mask.shape[1], int(xs[-1]) + 4)
        mask = mask[y0:y1, x0:x1]
        word_boxes = [(max(0, bx0 - x0), 0, max(1, bx1 - x0), y1 - y0) for bx0, _, bx1, _ in word_boxes]
    word_space_ok = True
    for i in range(len(word_boxes) - 1):
        if (word_boxes[i + 1][0] - word_boxes[i][2]) < max(3, int(grid_h * 0.18)):
            word_space_ok = False
    return mask, word_boxes, word_space_ok


def _dilate_grid(mask: np.ndarray, r: int, circular: bool = True) -> np.ndarray:
    h, w = mask.shape
    out = np.zeros_like(mask)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if circular and (dx * dx + dy * dy > r * r + 0.5):
                continue
            src_y0 = max(0, -dy)
            src_y1 = min(h, h - dy)
            src_x0 = max(0, -dx)
            src_x1 = min(w, w - dx)
            if src_y0 < src_y1 and src_x0 < src_x1:
                out[src_y0 + dy:src_y1 + dy, src_x0 + dx:src_x1 + dx] |= mask[src_y0:src_y1, src_x0:src_x1]
    return out


def _render_pixel_bitmap_v9(
    text: str, subtitle: str, p: Dict[str, str], width: int, height: int,
    uid: str, handles: List[dict], subtitle_style: str, seed: int,
) -> Tuple[str, dict]:
    """True 100% grid-locked pixel art (Bayer 4x4 dither + stepped 3D pixel extrude + pixel stars)."""
    cjk = any(_is_cjk_char(c) for c in text)
    # 26px crisp logical grid for CJK preserves every Chinese stroke clearly (no blob merging!)
    grid_h = 26 if cjk else 14
    mask, word_boxes, word_space_ok = _rasterize_grid_mask(text, handles, grid_h=grid_h, word_space_ratio=0.58)
    gh, gw = mask.shape
    # Pad grid for stepped 3D extrude + dark outline + white sticker border
    pad = 5
    gm = np.zeros((gh + pad * 2, gw + pad * 2), dtype=bool)
    gm[pad:pad + gh, pad:pad + gw] = mask
    H, W = gm.shape

    # Stepped 3D extrusion mask (down-right 2 grid steps)
    ext = np.zeros_like(gm)
    for step in (1, 2):
        ext[step:, step:] |= gm[:-step, :-step]
    outline = _dilate_grid(gm | ext, 1, circular=False)
    white_border = _dilate_grid(outline, 2, circular=True)

    # Compute exact integer pixel cell size so edges stay razor-sharp and heroic
    cell = max(3, int(min((width * 0.88) / W, (height * 0.66) / H)))
    ox = (width - W * cell) * 0.5
    oy = (height - H * cell) * 0.44

    # 3-stop candy/sunset pixel ramp with Bayer 4x4 ordered dithering
    ramp = [p.get("face_top", "#FFF5D6"), p.get("face_mid", "#FF9BB8"), p.get("face_vivid", "#FF5E8E")]
    ext_col = p.get("extrude", "#D93A70")
    out_col = p.get("outline", "#3B1838")

    rects_white = []
    rects_out = []
    rects_ext = []
    rects_face: Dict[str, List[str]] = {c: [] for c in ramp}
    rects_spec = []

    ys_wb, xs_wb = np.where(white_border & (~outline))
    for y, x in zip(ys_wb.tolist(), xs_wb.tolist()):
        rects_white.append(f'<rect x="{ox + x*cell:.1f}" y="{oy + y*cell:.1f}" width="{cell+0.3:.1f}" height="{cell+0.3:.1f}"/>')

    ys_ol, xs_ol = np.where(outline & (~gm) & (~ext))
    for y, x in zip(ys_ol.tolist(), xs_ol.tolist()):
        rects_out.append(f'<rect x="{ox + x*cell:.1f}" y="{oy + y*cell:.1f}" width="{cell+0.3:.1f}" height="{cell+0.3:.1f}"/>')

    ys_ex, xs_ex = np.where(ext & (~gm))
    for y, x in zip(ys_ex.tolist(), xs_ex.tolist()):
        rects_ext.append(f'<rect x="{ox + x*cell:.1f}" y="{oy + y*cell:.1f}" width="{cell+0.3:.1f}" height="{cell+0.3:.1f}"/>')

    ys_f, xs_f = np.where(gm)
    y_min_f = int(ys_f.min()) if ys_f.size else 0
    y_span_f = max(1, (int(ys_f.max()) - y_min_f) if ys_f.size else 1)
    for y, x in zip(ys_f.tolist(), xs_f.tolist()):
        t = (y - y_min_f) / float(y_span_f) * (len(ramp) - 1)
        idx = int(math.floor(t))
        frac = t - idx
        if idx >= len(ramp) - 1:
            col = ramp[-1]
        else:
            col = ramp[idx + 1] if frac > _BAYER_4X4[y % 4, x % 4] else ramp[idx]
        rects_face[col].append(f'<rect x="{ox + x*cell:.1f}" y="{oy + y*cell:.1f}" width="{cell+0.3:.1f}" height="{cell+0.3:.1f}"/>')
        # 1px top-left white pixel specular highlight
        if y > 0 and x > 0 and (not gm[y - 1, x]) and gm[y, min(W - 1, x + 1)] and ((x + y) % 3 != 0):
            rects_spec.append(f'<rect x="{ox + x*cell:.1f}" y="{oy + y*cell:.1f}" width="{cell:.1f}" height="{cell:.1f}"/>')

    # Pixel-grid 8-bit heart & star accents aligned to the exact same cell grid
    def _px_sprite(grid_rows: List[str], gx: int, gy: int, fill: str) -> str:
        out_s = []
        for r_i, row in enumerate(grid_rows):
            for c_i, ch_p in enumerate(row):
                if ch_p == "#":
                    out_s.append(
                        f'<rect x="{ox + (gx+c_i)*cell:.1f}" y="{oy + (gy+r_i)*cell:.1f}" '
                        f'width="{cell+0.2:.1f}" height="{cell+0.2:.1f}" fill="{fill}"/>'
                    )
        return "".join(out_s)

    heart_spr = [".##.##.", "#######", "#######", ".#####.", "..###..", "...#..."]
    star_spr = ["...#...", "...#...", ".#####.", "...#...", "...#..."]
    accents = (
        '<g data-ornament="pixel-sprites">'
        + _px_sprite(star_spr, -2, 0, p.get("gold", "#FFE27A"))
        + _px_sprite(heart_spr, W - 5, -2, p.get("accent", "#FF6B9D"))
        + _px_sprite(star_spr, W - 2, H - 5, p.get("secondary", "#69E6FF"))
        + "</g>"
    )

    bounds = (ox, oy, ox + W * cell, oy + H * cell)
    sub_svg = _subtitle_contrasting_svg(subtitle, "pixel_pill", bounds, width, float(gh * cell), p, uid, [])
    face_groups = "".join(f'<g fill="{col}">{"".join(rs)}</g>' for col, rs in rects_face.items() if rs)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" shape-rendering="crispEdges" '
        f'data-engine="v9" data-style="pixel_bitmap" data-color-space="srgb">'
        f'<g id="{uid}_px_white" fill="#FFFFFF">{"".join(rects_white)}</g>'
        f'<g id="{uid}_px_outline" fill="{out_col}">{"".join(rects_out)}</g>'
        f'<g id="{uid}_px_extrude" fill="{ext_col}">{"".join(rects_ext)}</g>'
        f'<g id="{uid}_px_face">{face_groups}</g>'
        f'<g id="{uid}_px_spec" fill="#FFFFFF" opacity="0.88">{"".join(rects_spec)}</g>'
        f'{accents}{sub_svg}</svg>'
    )
    meta = {
        "engine": "v9",
        "style": "pixel_bitmap",
        "word_space_integrity": word_space_ok,
        "pixel_cell": cell,
        "grid_size": [W, H],
        "quality_gates": {
            "no_allcaps_cursive": True,
            "word_space_integrity": word_space_ok,
            "zero_raster_clipart": True,
        },
    }
    return svg, meta


def _render_cross_stitch_v9(
    text: str, subtitle: str, p: Dict[str, str], width: int, height: int,
    uid: str, handles: List[dict], subtitle_style: str,
) -> Tuple[str, dict]:
    """Crisp vector-clipped x-stitch embroidery lettering (100% legible for any EN/CJK text!)."""
    rng = random.Random(44)
    fixed_text, case_norm = _normalize_case_for_cursive(text, handles, lock_case=False)
    items, missing, fs, bounds, two_line, word_space_ok = _layout_glyphs_v9(
        fixed_text, "sticker_script", width, height, handles, "auto", rng
    )
    x0, y0, x1, y1 = bounds
    all_paths = [it["popath"] for it in items if it.get("popath") is not None]
    u_core = _po_union(all_paths)

    # Thick cloud-welded pure-white die-cut contour + vivid sky-blue 3D offset block shadow
    rw = max(10.0, fs * 0.105)
    u_cloud = _po_dilate(u_core, rw)
    cloud_d = _pathops_to_d(u_cloud)
    sh_dx, sh_dy = max(6.0, fs * 0.055), max(7.0, fs * 0.068)

    c_cyan = "#118EE8"
    c_coral = "#E84565"
    c_block = "#2BB2FA"
    cell = max(6.5, min(11.0, fs * 0.075))
    sw = max(1.6, cell * 0.27)
    ins = cell * 0.14

    def _x_pat(pid: str, col: str, tint: str) -> str:
        return (
            f'<pattern id="{pid}" width="{cell:.2f}" height="{cell:.2f}" patternUnits="userSpaceOnUse">'
            f'<rect width="{cell:.2f}" height="{cell:.2f}" fill="{tint}" opacity="0.24"/>'
            f'<path d="M{ins:.2f},{ins:.2f}L{cell-ins:.2f},{cell-ins:.2f}'
            f'M{cell-ins:.2f},{ins:.2f}L{ins:.2f},{cell-ins:.2f}" '
            f'stroke="{col}" stroke-width="{sw:.2f}" stroke-linecap="round"/>'
            f'</pattern>'
        )

    defs = [
        _x_pat(f"{uid}_xpat_a", c_cyan, "#BFEAFF"),
        _x_pat(f"{uid}_xpat_b", c_coral, "#FFD0DA"),
        f'<filter id="{uid}_cs_amb" x="-20%" y="-20%" width="140%" height="140%">'
        f'<feDropShadow dx="0" dy="5" stdDeviation="5" flood-color="#5A3B2E" flood-opacity="0.16"/></filter>',
    ]

    glyphs_svg = []
    for idx, it in enumerate(items):
        parity = (it["word_idx"] % 2) if any(it2["word_idx"] > 0 for it2 in items) else (idx % 2)
        pat_id = f"{uid}_xpat_b" if parity == 1 else f"{uid}_xpat_a"
        rim_col = c_coral if parity == 1 else c_cyan
        glyphs_svg.append(
            f'<path d="{it["d"]}" fill="url(#{pat_id})" stroke="{rim_col}" '
            f'stroke-width="{max(2.0, fs*0.022):.2f}" stroke-linejoin="round" stroke-dasharray="{max(3.5, cell*0.52):.1f} {max(2.0, cell*0.26):.1f}"/>'
        )

    # Matching crisp x-stitch hearts flanking outer pockets
    def _x_heart(hx: float, hy: float, col: str, sc: float) -> str:
        pts = [(1, 0), (3, 0), (0, 1), (1, 1), (2, 1), (3, 1), (4, 1), (1, 2), (2, 2), (3, 2), (2, 3)]
        ds = []
        for dx, dy in pts:
            ax, ay = hx + dx * sc + sc * 0.14, hy + dy * sc + sc * 0.14
            bx, by = hx + (dx + 1) * sc - sc * 0.14, hy + (dy + 1) * sc - sc * 0.14
            ds.append(f"M{ax:.1f},{ay:.1f}L{bx:.1f},{by:.1f}M{bx:.1f},{ay:.1f}L{ax:.1f},{by:.1f}")
        return f'<path d="{"".join(ds)}" fill="none" stroke="{col}" stroke-width="{max(1.6, sc*0.28):.2f}" stroke-linecap="round"/>'

    sub_svg = _subtitle_contrasting_svg(subtitle, subtitle_style, bounds, width, fs, p, uid, [])
    pad_x, pad_y = max(32.0, fs * 0.34), max(30.0, fs * 0.34)
    sub_extra = (fs * 0.50) if subtitle else 0.0
    vx0, vy0 = min(0.0, x0 - pad_x), min(0.0, y0 - pad_y)
    vx1, vy1 = max(float(width), x1 + pad_x), max(float(height), y1 + pad_y + sub_extra)

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="{vx0:.1f} {vy0:.1f} {vx1 - vx0:.1f} {vy1 - vy0:.1f}" '
        f'data-engine="v9" data-style="cross_stitch" data-color-space="srgb">'
        f'<defs>{"".join(defs)}</defs>'
        f'<g id="{uid}_cs_shadow" transform="translate({sh_dx:.1f},{sh_dy:.1f})" filter="url(#{uid}_cs_amb)">'
        f'<path d="{cloud_d}" fill="{c_block}"/></g>'
        f'<g id="{uid}_cs_cloud"><path d="{cloud_d}" fill="#FFFFFF" stroke="#5A3B2E" stroke-width="1.2" stroke-opacity="0.16"/></g>'
        f'<g id="{uid}_cs_glyphs">{"".join(glyphs_svg)}</g>'
        f'<g data-ornament="cross-stitch-hearts">'
        f'{_x_heart(x0 - cell*5.2, y0 + cell*0.4, c_coral, cell*0.95)}'
        f'{_x_heart(x1 + cell*1.2, y1 - cell*4.0, c_cyan, cell*0.95)}'
        f'</g>{sub_svg}</svg>'
    )
    meta = {
        "engine": "v9",
        "style": "cross_stitch",
        "text_rendered": fixed_text,
        "case_normalized": case_norm,
        "two_line": two_line,
        "fonts": sorted({it["font"] for it in items}),
        "missing": missing,
        "word_space_integrity": word_space_ok,
        "quality_gates": {
            "no_allcaps_cursive": True,
            "word_space_integrity": word_space_ok,
            "zero_raster_clipart": True,
        },
    }
    return svg, meta


# ---------------------------------------------------------------------------
# Main V9 Vector Title Compiler (all 10 archetypes!)
# ---------------------------------------------------------------------------

def generate_title_v9(
    text: str,
    style: str = "holo_jelly",
    subtitle: str = "",
    theme: str = "",
    palette_overrides: Optional[Dict[str, str]] = None,
    width: int = 960,
    height: int = 380,
    uid: str = "tv9",
    seed: int = 7,
    font_slug: str = "",
    font_cjk_slug: str = "",
    layout: str = "auto",
    subtitle_style: str = "auto",
    per_glyph_colors: Optional[bool] = None,
    extrude_style: str = "auto",
    outer_border: str = "auto",
    lock_case: bool = False,
    fg_props: str = "vector",
) -> Tuple[str, dict]:
    """Generate a commercial-agency-grade V9 stylized SVG title + rich telemetry."""
    style_n = str(style or "holo_jelly").strip().lower()
    if style_n not in V9_STYLES:
        style_n = "sticker_script"
    rng = random.Random(int(seed))

    # Build palette via OKLCH harmonic synthesizer when theme/overrides provided
    seeds: List[str] = []
    if palette_overrides:
        for k in ("primary", "secondary", "accent"):
            if palette_overrides.get(k):
                seeds.append(str(palette_overrides[k]))
    if not seeds and theme:
        try:
            pal = ac.resolve_palette(theme)
            for k in ("primary", "secondary", "accent"):
                if pal.get(k):
                    seeds.append(pal[k])
        except Exception:
            pass
    if not seeds:
        default_seeds = {
            "holo_jelly": ["#FF9CE3", "#69E6FF", "#8CFFD9"],
            "chrome_sport": ["#2A6BFF", "#7B61FF", "#69E6FF"],
            "sticker_script": ["#F06584", "#FFD6E1", "#9ED8F5"],
            "bubble_candy": ["#FF6F95", "#69E6FF", "#FFE680"],
            "pop_cutout": ["#FF5A8A", "#3BC8D6", "#FFE95C"],
            "retro_extrude": ["#2BB8B0", "#FFE066", "#E85538"],
            "block_checker": ["#F08A38", "#D93B3B", "#FFE46B"],
            "calligraphic_neon": ["#FFFFFF", "#58A6FF", "#FF8CD2"],
            "pixel_bitmap": ["#FF75A8", "#FFE27A", "#6CE5FF"],
            "cross_stitch": ["#33B5FF", "#FF6B7A", "#FFE680"],
        }
        seeds = default_seeds.get(style_n, ["#FF6F95", "#69E6FF", "#FFE680"])

    harmonic = ac.derive_harmonic_system(seeds, mode=STYLE_DEFAULT_MODES.get(style_n, "auto"))
    p = dict(harmonic["title_palette"])
    if palette_overrides:
        for k, v in palette_overrides.items():
            if v:
                p[k] = ac.normalize_hex(v) if str(v).startswith("#") else v

    # Resolve contrast contract on custom overrides too
    face_L = ac.srgb_to_lab(p["face_mid"])[0]
    stroke_L = ac.srgb_to_lab(p["outline"])[0]
    if abs(face_L - stroke_L) < 38.0:
        sl, sc, sh = ac.hex_to_oklch(p["outline"])
        p["outline"] = ac.oklch_to_hex(max(0.18, sl - 0.16), max(0.08, sc), sh)
        stroke_L = ac.srgb_to_lab(p["outline"])[0]
    face_ext_de = ac.delta_e76(p["face_mid"], p["extrude_deep"])

    handles = _resolve_handles(style_n, font_slug, font_cjk_slug)
    if not handles:
        raise RuntimeError("NO_USABLE_FONT_V9")

    sub_style_eff = STYLE_DEFAULT_SUBTITLE.get(style_n, "pill") if subtitle_style == "auto" else subtitle_style

    # Delegate specialized grid-locked pixel & cross-stitch engines
    if style_n == "pixel_bitmap":
        return _render_pixel_bitmap_v9(text, subtitle, p, width, height, uid, handles, sub_style_eff, seed)
    if style_n == "cross_stitch":
        return _render_cross_stitch_v9(text, subtitle, p, width, height, uid, handles, sub_style_eff)

    # Pillar 1: Case-Hygiene Gate (never ALL-CAPS cursive)
    fixed_text, case_normalized = _normalize_case_for_cursive(text, handles, lock_case=lock_case)

    # Pillar 2: Smart Lockup Planner & Per-Glyph Choreography
    items, missing, fs, bounds, two_line, word_space_ok = _layout_glyphs_v9(
        fixed_text, style_n, width, height, handles, layout, rng
    )
    x0, y0, x1, y1 = bounds
    dw, dh = max(1.0, x1 - x0), max(1.0, y1 - y0)

    # Negative-space pockets above sparse glyphs ('一墨')
    sparse_pockets: List[Tuple[float, float]] = []
    for it in items:
        if it["sparse_boost"]:
            gx0, gy0, gx1, gy1 = it["bbox"]
            sparse_pockets.append((0.5 * (gx0 + gx1), gy0 - fs * 0.22))

    # Build unified core silhouette via pathops boolean union + V10 calligraphic swash flourishes!
    tittle_swaps = _extract_tittle_star_swaps(items, fs) if style_n in ("holo_jelly", "sticker_script", "bubble_candy", "calligraphic_neon") else []
    all_paths = [it["popath"] for it in items if it.get("popath") is not None]

    # V10 Connecting Calligraphic Under-Swash: ONE graceful tapered whip-tail for Latin script titles (never boxy double rails or CJK bars!)
    swash_paths = []
    has_latin_script = any((not _is_cjk_char(it["ch"])) and it["ch"].isalpha() for it in items)
    if fg_props != "none" and has_latin_script and style_n in ("holo_jelly", "sticker_script", "calligraphic_neon") and len(items) >= 3:
        last_b = items[-1]["bbox"]
        w_sw = max(2.8, fs * (0.032 if style_n == "calligraphic_neon" else 0.040))
        # Single graceful calligraphic S-tail springing from final glyph lower-right sweeping softly beneath lockup
        s_bot = _build_tapered_swash_path(
            (last_b[2] - (last_b[2] - last_b[0]) * 0.10, last_b[3] - fs * 0.04),
            (x1 + fs * 0.14, y1 + fs * 0.22),
            (x0 + dw * 0.42, y1 + fs * 0.12),
            (x0 + dw * 0.12, y1 + fs * 0.24),
            w_max=w_sw, w_tip=0.9,
        )
        swash_paths.append(s_bot)

    u_core = _po_union(all_paths + swash_paths)

    # V10.1 Cut-Crystal & Liquid-Gemstone Optical Mode Selection
    gem_preset_map = {
        "holo_jelly": "gem_prism_holo",
        "sticker_script": "",
        "bubble_candy": "",
        "pop_cutout": "",
        "chrome_sport": "gem_aqua_sapphire",
    }
    gem_mode_map = {
        "holo_jelly": "opal_aurora",
        "chrome_sport": "prism_facet",
        "sticker_script": "liquid_ruby",
        "bubble_candy": "crystal_candy",
    }
    use_gem_optics = style_n in ("holo_jelly", "sticker_script", "bubble_candy", "chrome_sport")
    # Auto-detect deep obsidian/cool sapphire palette on sticker_script -> cloisonne!
    pL_chk, _pC_chk, pH_chk = ac.hex_to_oklch(ac.normalize_hex(p["primary"]))
    eff_gem_mode = gem_mode_map.get(style_n, "liquid_ruby")
    eff_gem_preset = gem_preset_map.get(style_n, "") if not palette_overrides else ""
    if style_n == "sticker_script" and pL_chk < 0.62 and 185.0 <= pH_chk <= 285.0:
        eff_gem_mode = "cloisonne"
        if not palette_overrides:
            eff_gem_preset = "gem_obsidian_jade"
    gem_tok = gs.derive_gem_tokens(
        p["primary"], p["secondary"], p["accent"],
        preset=eff_gem_preset,
        mode=eff_gem_mode,
    )
    if eff_gem_mode == "cloisonne":
        gem_tok = {**gs.GEM_PRESETS["gem_obsidian_jade"], "mode": "cloisonne"}

    # Determine material configuration per archetype
    use_per_glyph = (
        per_glyph_colors if per_glyph_colors is not None
        else (style_n in ("bubble_candy", "pop_cutout"))
    )
    ext_kind = extrude_style if extrude_style != "auto" else {
        "holo_jelly": "solid",
        "chrome_sport": "solid",
        "sticker_script": "solid",
        "bubble_candy": "solid",
        "pop_cutout": "solid",
        "retro_extrude": "hatched",
        "block_checker": "solid",
        "calligraphic_neon": "none",
    }.get(style_n, "solid")
    border_kind = outer_border if outer_border != "auto" else {
        "calligraphic_neon": "none",
        "sticker_script": "double_counter",
        "holo_jelly": "sticker",
        "bubble_candy": "dashed_sticker",
        "pop_cutout": "sticker",
        "retro_extrude": "cream_sticker",
        "block_checker": "sticker",
        "chrome_sport": "none",
    }.get(style_n, "sticker")

    defs: List[str] = []
    layers_back: List[str] = []
    layers_mid: List[str] = []
    layers_front: List[str] = []

    # --- Gradient & Pattern Defs per Archetype ---
    holo_stops = harmonic["gradients"]["iridescent_foil"]
    holo_svg_stops = "".join(
        f'<stop offset="{i / max(1, len(holo_stops) - 1):.3f}" stop-color="{c}"/>'
        for i, c in enumerate(holo_stops)
    )
    defs.extend(gs.build_gem_svg_defs(uid, bounds, gem_tok))
    defs.append(
        f'<linearGradient id="{uid}_holo_grad" gradientUnits="userSpaceOnUse" '
        f'x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}">{holo_svg_stops}</linearGradient>'
    )
    # True 6-stop Metallic Horizon Reflection Chrome (FLARE caliber)
    defs.append(
        f'<linearGradient id="{uid}_chrome_grad" gradientUnits="userSpaceOnUse" '
        f'x1="{x0:.1f}" y1="{y0:.1f}" x2="{x0:.1f}" y2="{y1:.1f}">'
        f'<stop offset="0.00" stop-color="#2A6BFF"/>'
        f'<stop offset="0.34" stop-color="#B8E4FF"/>'
        f'<stop offset="0.485" stop-color="#FFFFFF"/>'
        f'<stop offset="0.515" stop-color="#192872"/>'
        f'<stop offset="0.76" stop-color="#5346DA"/>'
        f'<stop offset="1.00" stop-color="#A682FF"/>'
        f'</linearGradient>'
    )
    # Candy glossy vertical gradient
    defs.append(
        f'<linearGradient id="{uid}_candy_grad" gradientUnits="userSpaceOnUse" '
        f'x1="{x0:.1f}" y1="{y0:.1f}" x2="{x0:.1f}" y2="{y1:.1f}">'
        f'<stop offset="0.00" stop-color="{p["face_top"]}"/>'
        f'<stop offset="0.30" stop-color="{p["face_mid"]}"/>'
        f'<stop offset="0.75" stop-color="{p["face_vivid"]}"/>'
        f'<stop offset="1.00" stop-color="{p["extrude"]}"/>'
        f'</linearGradient>'
    )
    # Retro hatched 45-deg pattern for 3D extrusion (Wind Cafe caliber)
    hatch_step = max(5.0, fs * 0.065)
    defs.append(
        f'<pattern id="{uid}_hatch45" width="{hatch_step:.1f}" height="{hatch_step:.1f}" '
        f'patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<rect width="{hatch_step:.1f}" height="{hatch_step:.1f}" fill="{p.get("gold", "#FFE066")}"/>'
        f'<rect width="{hatch_step * 0.42:.1f}" height="{hatch_step:.1f}" fill="{p["extrude_deep"]}"/>'
        f'</pattern>'
    )
    # Per-glyph graphic patterns for block_checker (dots, diagonal cyan stripes, halftone gradient)
    dot_s = max(8.0, fs * 0.11)
    defs.append(
        f'<pattern id="{uid}_pat_dots" width="{dot_s:.1f}" height="{dot_s:.1f}" patternUnits="userSpaceOnUse">'
        f'<rect width="{dot_s:.1f}" height="{dot_s:.1f}" fill="{p["face_mid"]}"/>'
        f'<circle cx="{dot_s*0.5:.1f}" cy="{dot_s*0.5:.1f}" r="{dot_s*0.26:.1f}" fill="#FFFFFF" opacity="0.85"/>'
        f'</pattern>'
    )
    str_s = max(10.0, fs * 0.12)
    defs.append(
        f'<pattern id="{uid}_pat_stripes" width="{str_s:.1f}" height="{str_s:.1f}" '
        f'patternUnits="userSpaceOnUse" patternTransform="rotate(-35)">'
        f'<rect width="{str_s:.1f}" height="{str_s:.1f}" fill="{p["secondary"]}"/>'
        f'<rect width="{str_s*0.44:.1f}" height="{str_s:.1f}" fill="#FFFFFF" opacity="0.72"/>'
        f'</pattern>'
    )
    # Filters: ambient drop shadow, inter-glyph cast shadow, 2-pass calligraphic neon bloom
    defs.append(
        f'<filter id="{uid}_amb_shadow" x="-25%" y="-25%" width="150%" height="150%">'
        f'<feDropShadow dx="0" dy="{max(4.0, fs*0.05):.1f}" stdDeviation="{max(4.0, fs*0.045):.1f}" '
        f'flood-color="{p["shadow"]}" flood-opacity="0.34"/></filter>'
    )
    defs.append(
        f'<filter id="{uid}_glyph_cast" x="-20%" y="-20%" width="140%" height="140%">'
        f'<feDropShadow dx="{max(2.0, fs*0.022):.1f}" dy="{max(2.0, fs*0.024):.1f}" '
        f'stdDeviation="{max(1.5, fs*0.014):.1f}" flood-color="{p["outline"]}" flood-opacity="0.38"/></filter>'
    )
    defs.append(
        f'<filter id="{uid}_neon_bloom" x="-40%" y="-40%" width="180%" height="180%">'
        f'<feGaussianBlur in="SourceGraphic" stdDeviation="{max(2.6, fs*0.032):.1f}" result="b1"/>'
        f'<feGaussianBlur in="SourceGraphic" stdDeviation="{max(8.0, fs*0.092):.1f}" result="b2"/>'
        f'<feMerge><feMergeNode in="b2"/><feMergeNode in="b1"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
    )

    # --- Z-Interleaved Orbital Swoosh (holo_jelly front/back; chrome_sport strictly behind to keep text crisp!) ---
    if fg_props != "none" and style_n in ("holo_jelly", "chrome_sport"):
        sw_back, sw_front = _orbital_swoosh_layers(
            bounds, fs, uid, f"{uid}_holo_grad",
            "#FFFFFF" if style_n == "holo_jelly" else "#192872",
            tilt_deg=-11.0 if style_n == "holo_jelly" else -13.0,
        )
        layers_back.append(sw_back)
        if style_n == "holo_jelly":
            layers_front.append(sw_front)

    # --- CALLIGRAPHIC NEON: Zero chunky sticker border! Pure luminous editorial glow ---
    if style_n == "calligraphic_neon":
        neon_col = p.get("secondary", "#58A6FF")
        core_col = "#FFFFFF"
        core_d = _pathops_to_d(u_core)
        layers_mid.append(
            f'<g id="{uid}_neon_glow" filter="url(#{uid}_neon_bloom)">'
            f'<path d="{core_d}" fill="{neon_col}" stroke="{neon_col}" stroke-width="{max(2.0, fs*0.025):.1f}" opacity="0.85"/>'
            f'</g>'
        )
        layers_mid.append(f'<g id="{uid}_neon_core"><path d="{core_d}" fill="{core_col}"/></g>')
        # Pinpoint crisp 4-point concave flares at salient convex vertices
        for fx, fy in _find_top_convex_vertices(items, 3):
            layers_front.append(
                f'<path d="{_sparkle4_path(fx, fy, fs * 0.18, 0.16)}" fill="#FFFFFF" opacity="0.96"/>'
                f'<path d="{_sparkle4_path(fx, fy, fs * 0.09, 0.20)}" fill="{p.get("accent", "#FF8CD2")}" opacity="0.90"/>'
            )
    else:
        # --- Standard Multi-Pass Morphological Paint Stack ---
        rl = max(2.8, fs * 0.042)   # crisp dark separator stroke radius
        rw = max(6.5, fs * 0.088)   # unified outer white die-cut contour radius
        ex_dx = fs * (0.045 if style_n in ("retro_extrude", "pop_cutout") else 0.028)
        ex_dy = fs * (0.095 if style_n in ("retro_extrude", "bubble_candy") else 0.072)

        u_outlined = _po_dilate(u_core, rl)
        u_extrude = _po_sweep_extrude(u_outlined, ex_dx, ex_dy, steps=8) if ext_kind != "none" else u_outlined
        u_outer_white = _po_dilate(u_extrude, rw) if border_kind != "none" else None

        # 1) Outer die-cut contour (plus optional 10% cool counter-accent outer ring or dashed stitch)
        if u_outer_white is not None:
            outer_d = _pathops_to_d(u_outer_white)
            if border_kind == "double_counter":
                u_counter = _po_dilate(u_outer_white, max(3.5, fs * 0.036))
                layers_mid.append(
                    f'<g id="{uid}_counter_halo" filter="url(#{uid}_amb_shadow)">'
                    f'<path d="{_pathops_to_d(u_counter)}" fill="{p["accent"]}"/></g>'
                )
                layers_mid.append(f'<g id="{uid}_outer_sticker"><path d="{outer_d}" fill="#FFFFFF"/></g>')
            elif border_kind == "cream_sticker":
                layers_mid.append(
                    f'<g id="{uid}_outer_sticker" filter="url(#{uid}_amb_shadow)">'
                    f'<path d="{outer_d}" fill="{p.get("cream", "#FFF8EC")}" '
                    f'stroke="{p["outline"]}" stroke-width="1.6" stroke-opacity="0.35"/></g>'
                )
            elif border_kind == "dashed_sticker":
                layers_mid.append(
                    f'<g id="{uid}_outer_sticker" filter="url(#{uid}_amb_shadow)">'
                    f'<path d="{outer_d}" fill="#FFFFFF"/></g>'
                )
                u_dash = _po_dilate(u_outer_white, max(4.0, fs * 0.035))
                layers_mid.append(
                    f'<path d="{_pathops_to_d(u_dash)}" fill="none" stroke="{p["primary"]}" '
                    f'stroke-width="{max(2.0, fs*0.018):.1f}" stroke-dasharray="{max(6.0, fs*0.06):.1f} {max(5.0, fs*0.05):.1f}" '
                    f'stroke-linecap="round" opacity="0.82"/>'
                )
            else:
                if style_n == "holo_jelly":
                    # Yuki no Sei Opal Aurora translucent iridescent sticker halo + crisp white inner rim!
                    u_halo = _po_dilate(u_outer_white, max(4.2, fs * 0.044))
                    layers_mid.append(
                        f'<g id="{uid}_opal_halo" filter="url(#{uid}_amb_shadow)">'
                        f'<path d="{_pathops_to_d(u_halo)}" fill="url(#{uid}_gem_halo_grad)" '
                        f'stroke="{gem_tok["outline"]}" stroke-width="1.6" stroke-opacity="0.52"/></g>'
                    )
                    layers_mid.append(
                        f'<g id="{uid}_outer_sticker"><path d="{outer_d}" fill="#FFFFFF"/></g>'
                    )
                else:
                    # Standard crisp white die-cut sticker + subtle dark ambient shadow so it pops on ANY light/busy bg!
                    layers_mid.append(
                        f'<g id="{uid}_outer_sticker" filter="url(#{uid}_amb_shadow)">'
                        f'<path d="{outer_d}" fill="#FFFFFF" stroke="{p["outline"]}" stroke-width="1.2" stroke-opacity="0.22"/></g>'
                    )
        else:
            # Chrome sport: electric glow halo behind metal
            layers_mid.append(
                f'<g id="{uid}_chrome_aura" filter="url(#{uid}_neon_bloom)" opacity="0.72">'
                f'<path d="{_pathops_to_d(u_outlined)}" fill="#2A6BFF"/></g>'
            )

        # 2) Directional 3D Extrusion (solid gradient OR 45° vintage hatched)
        if ext_kind != "none":
            ext_d = _pathops_to_d(u_extrude)
            if ext_kind == "hatched":
                layers_mid.append(
                    f'<g id="{uid}_extrude_hatched">'
                    f'<path d="{ext_d}" fill="url(#{uid}_hatch45)" stroke="{p["outline"]}" stroke-width="{max(2.2, rl*0.65):.1f}" stroke-linejoin="round"/>'
                    f'</g>'
                )
            else:
                if style_n == "holo_jelly":
                    # Luminous translucent prism 3D side-wall (glowing crystal thickness, not opaque dark block!)
                    defs.append(
                        f'<linearGradient id="{uid}_ext_grad" gradientUnits="userSpaceOnUse" '
                        f'x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1 + ex_dy:.1f}">'
                        f'<stop offset="0.00" stop-color="#48E6FF"/>'
                        f'<stop offset="0.48" stop-color="#7D78FF"/>'
                        f'<stop offset="1.00" stop-color="#EB78EA"/></linearGradient>'
                    )
                else:
                    defs.append(
                        f'<linearGradient id="{uid}_ext_grad" gradientUnits="userSpaceOnUse" '
                        f'x1="{x0:.1f}" y1="{y0:.1f}" x2="{x0:.1f}" y2="{y1 + ex_dy:.1f}">'
                        f'<stop offset="0" stop-color="{p["extrude"]}"/>'
                        f'<stop offset="1" stop-color="{p["extrude_deep"]}"/></linearGradient>'
                    )
                layers_mid.append(
                    f'<g id="{uid}_extrude_solid">'
                    f'<path d="{ext_d}" fill="url(#{uid}_ext_grad)" stroke="{p["outline"]}" '
                    f'stroke-width="{max(1.8, rl*0.55):.1f}" stroke-linejoin="round"/></g>'
                )

        # 3) Sharp unified chromatic separator stroke (Opal Aurora uses translucent jewel rim, never muddy dark marker!)
        sep_col = gem_tok["extrude_top"] if style_n == "holo_jelly" else (gem_tok["outline"] if eff_gem_mode == "cloisonne" else p["outline"])
        layers_mid.append(
            f'<g id="{uid}_separator"><path d="{_pathops_to_d(u_outlined)}" fill="{sep_col}"/></g>'
        )

        # 4) Per-Glyph Z-Order Painting (Inter-glyph cast shadow + Material face + Curved specular / Inner inline)
        pop_palette = [
            p.get("primary", "#FF5A8A"),
            p.get("secondary", "#3BC8D6"),
            p.get("gold", "#FFE95C"),
            "#FFFFFF",
        ]
        candy_cycle = [
            (p["face_top"], p["face_mid"], p["face_vivid"]),
            ("#FFFFFF", p["secondary"], p.get("accent", "#69E6FF")),
            ("#FFFDF2", p.get("gold", "#FFE680"), p["face_mid"]),
        ]

        glyph_layers: List[str] = []
        # Render connecting calligraphic swashes with local per-swash gemstone depth (spun-glass ribbon!)
        if swash_paths:
            sw_stroke = "#FFFFFF" if style_n == "holo_jelly" else (gem_tok["outline"] if eff_gem_mode == "cloisonne" else p["outline"])
            for si, sp in enumerate(swash_paths):
                sd = _pathops_to_d(sp)
                sb = sp.bounds or bounds
                if use_gem_optics:
                    sg_def, sw_fill = gs.build_per_glyph_face_grad(uid, 900 + si, sb, gem_tok)
                    if sg_def:
                        defs.append(sg_def)
                else:
                    sw_fill = f"url(#{uid}_candy_grad)"
                glyph_layers.append(
                    f'<g data-swash="{si}"><path d="{sd}" fill="{sw_fill}" stroke="{sw_stroke}" '
                    f'stroke-width="{max(1.8, rl * (0.72 if style_n == "holo_jelly" else 0.95)):.2f}" stroke-linejoin="round" paint-order="stroke fill"/>'
                    f'<path d="{sd}" fill="url(#{uid}_gem_sheen)" opacity="0.78"/></g>'
                )

        for idx, it in enumerate(items):
            gp = it["popath"]
            gd = it["d"]
            gx0, gy0, gx1, gy1 = it["bbox"]
            # Detect dense complex CJK glyphs (like '墨') to attenuate stroke & preserve crisp internal counters!
            is_dense_cjk = _is_cjk_char(it["ch"]) and (len(gp) >= 5 or gd.count("M") >= 4)
            cast_attr = f' filter="url(#{uid}_glyph_cast)"' if idx > 0 else ""
            base_sw = max(2.2, rl * (0.72 if style_n == "holo_jelly" else 1.12))
            stroke_w = base_sw * (0.56 if is_dense_cjk else 1.0)
            glyph_outline = "#FFFFFF" if style_n == "holo_jelly" else (gem_tok["outline"] if eff_gem_mode == "cloisonne" else p["outline"])

            # Choose face fill by archetype (V10.1 Per-Glyph Cut-Crystal & Liquid-Gemstone Optics!)
            if style_n == "chrome_sport":
                g_def, face_fill = gs.build_per_glyph_face_grad(uid, idx, it["bbox"], gem_tok)
                if g_def:
                    defs.append(g_def)
            elif style_n == "holo_jelly":
                face_fill = f"url(#{uid}_gem_vert)"
            elif style_n == "pop_cutout":
                face_fill = pop_palette[idx % len(pop_palette)]
            elif style_n == "bubble_candy" and use_per_glyph:
                c0, c1, c2 = candy_cycle[idx % len(candy_cycle)]
                gid_i = f"{uid}_cg{idx}"
                defs.append(
                    f'<linearGradient id="{gid_i}" gradientUnits="userSpaceOnUse" '
                    f'x1="{gx0:.1f}" y1="{gy0:.1f}" x2="{gx1:.1f}" y2="{gy1:.1f}">'
                    f'<stop offset="0.00" stop-color="{c0}"/>'
                    f'<stop offset="0.38" stop-color="{c1}"/>'
                    f'<stop offset="0.76" stop-color="{c2}"/>'
                    f'<stop offset="1.00" stop-color="{gem_tok["caustic"]}"/></linearGradient>'
                )
                face_fill = f"url(#{gid_i})"
            elif style_n == "block_checker":
                if idx % 3 == 0:
                    face_fill = f"url(#{uid}_pat_dots)"
                elif idx % 3 == 1:
                    face_fill = f"url(#{uid}_pat_stripes)"
                else:
                    face_fill = f"url(#{uid}_candy_grad)"
            elif use_gem_optics:
                g_def, face_fill = gs.build_per_glyph_face_grad(uid, idx, it["bbox"], gem_tok)
                if g_def:
                    defs.append(g_def)
            else:
                face_fill = f"url(#{uid}_candy_grad)"

            # Paint glyph base + separator rim
            g_part = [f'<g data-glyph-idx="{idx}"{cast_attr}>']
            g_part.append(
                f'<path d="{gd}" fill="{face_fill}" stroke="{glyph_outline}" '
                f'stroke-width="{stroke_w:.2f}" stroke-linejoin="round" paint-order="stroke fill"/>'
            )

            # Clipped interior halftone dot texture on block_checker AND pop_cutout
            if (style_n == "block_checker" and idx % 3 == 2) or (style_n == "pop_cutout"):
                clip_id = f"{uid}_ht_clip{idx}"
                defs.append(f'<clipPath id="{clip_id}"><path d="{gd}"/></clipPath>')
                dots = []
                step_d = max(7.0, it["fs"] * (0.095 if style_n == "pop_cutout" else 0.085))
                rows_n = max(3, int((gy1 - gy0) / step_d))
                cols_n = max(3, int((gx1 - gx0) / step_d))
                for ry in range(rows_n + 1):
                    t_y = ry / max(1.0, rows_n)
                    rr = step_d * (0.08 + 0.28 * t_y)
                    for rx in range(cols_n + 1):
                        dots.append(
                            f'<circle cx="{gx0 + rx*step_d + (ry%2)*step_d*0.5:.1f}" '
                            f'cy="{gy0 + ry*step_d:.1f}" r="{rr:.1f}"/>'
                        )
                ht_op = "0.18" if style_n == "pop_cutout" else "0.34"
                g_part.append(f'<g clip-path="url(#{clip_id})" fill="{p["extrude_deep"]}" opacity="{ht_op}">{"".join(dots)}</g>')
                if style_n == "pop_cutout":
                    cres = _po_specular_crescent(gp, max(2.2, it["fs"] * 0.028), max(2.5, it["fs"] * 0.032), max(3.2, it["fs"] * 0.042))
                    if cres is not None:
                        g_part.append(f'<path d="{_pathops_to_d(cres)}" fill="#FFFFFF" opacity="0.68"/>')

            # V10.1 Zero-Blur Cut-Crystal & Liquid-Gemstone Optics (Beer-Lambert Core + Dual-Side Bevels + Facets!)
            if use_gem_optics:
                cres_top = _po_specular_crescent(gp, max(1.8, it["fs"] * 0.022), max(2.6, it["fs"] * 0.032), max(3.4, it["fs"] * 0.042))
                cres_bot = _po_specular_crescent(gp, max(1.6, it["fs"] * 0.018), -max(2.0, it["fs"] * 0.022), -max(3.0, it["fs"] * 0.036))
                er_r = max(2.2, it["fs"] * (0.028 if eff_gem_mode == "cloisonne" else 0.068))
                er_core = _po_erode(gp, er_r) if (eff_gem_mode in ("liquid_ruby", "opal_aurora", "cloisonne")) else None
                g_defs, g_html = gs.render_gem_glyph_overlay(
                    uid, idx, gd, it["bbox"], gem_tok, it["fs"],
                    crescent_top_d=_pathops_to_d(cres_top) if cres_top is not None else None,
                    crescent_bot_d=_pathops_to_d(cres_bot) if cres_bot is not None else None,
                    eroded_core_d=_pathops_to_d(er_core) if (er_core is not None and len(er_core) > 0) else None,
                    sparkle_fn=_sparkle4_path,
                    dense_glyph=is_dense_cjk,
                )
                defs.extend(g_defs)
                g_part.append(g_html)
            # Negative-eroded sign-painter crisp inner inline (retro_extrude)
            elif style_n == "retro_extrude":
                eroded = _po_erode(gp, max(2.5, it["fs"] * 0.034))
                if eroded is not None and len(eroded) > 0:
                    g_part.append(
                        f'<path d="{_pathops_to_d(eroded)}" fill="none" stroke="#FFFDF6" '
                        f'stroke-width="{max(1.6, it["fs"]*0.018):.2f}" opacity="0.86"/>'
                    )

            g_part.append("</g>")
            glyph_layers.append("".join(g_part))

        # Render i/j tittle star swaps directly in luminous crystal finish
        if tittle_swaps:
            t_parts = ['<g data-ornament="tittle-stars">']
            for tx, ty, tr in tittle_swaps:
                t_parts.append(
                    f'<path d="{_sparkle4_path(tx, ty, tr * 1.15, 0.22)}" fill="{gem_tok["caustic"]}" '
                    f'stroke="{p["outline"]}" stroke-width="2.0" stroke-linejoin="round"/>'
                    f'<path d="{_sparkle4_path(tx, ty, tr * 0.55, 0.20)}" fill="#FFFFFF"/>'
                )
            t_parts.append("</g>")
            glyph_layers.append("".join(t_parts))

        layers_mid.append(f'<g id="{uid}_glyphs">{"".join(glyph_layers)}</g>')

        # 5) Style-Native Procedural Accents (Zero Raster Clipart!)
        if fg_props != "none":
            if style_n == "chrome_sport":
                for fx, fy in _find_top_convex_vertices(items, 3):
                    layers_front.append(
                        f'<path d="{_sparkle4_path(fx, fy, fs * 0.22, 0.16)}" fill="#FFFFFF"/>'
                        f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="{max(2.5, fs*0.025):.1f}" fill="#FFFFFF"/>'
                    )
            elif style_n == "pop_cutout":
                layers_front.append(_comic_ticks_svg(bounds, fs, p["primary"], p.get("gold", "#FFE95C"), p["outline"]))
            elif style_n in ("holo_jelly", "sticker_script", "bubble_candy"):
                # 3-tier crisp 4-point sparkles + tiny palette heart outside glyph faces
                sp_parts = ['<g data-ornament="style-sparkles">']
                pts = [
                    (x0 - fs * 0.10, y0 + fs * 0.12, fs * 0.15, "#FFFFFF"),
                    (x1 + fs * 0.10, y0 + fs * 0.08, fs * 0.18, p.get("gold", "#FFE27A")),
                    (x1 + fs * 0.06, y1 - fs * 0.10, fs * 0.11, p["accent"]),
                ]
                if sparse_pockets:
                    px, py = sparse_pockets[0]
                    pts.append((px, py, fs * 0.16, p["accent"]))
                for sx, sy, sr, scol in pts:
                    sp_parts.append(
                        f'<path d="{_sparkle4_path(sx, sy, sr, 0.22)}" fill="{scol}" '
                        f'stroke="{p["outline"]}" stroke-width="{max(1.5, fs*0.015):.1f}" stroke-linejoin="round"/>'
                    )
                if eff_gem_mode == "cloisonne":
                    # Miniature cinnabar-vermilion seal chop (hanko) with traditional carved seal motif anchoring sparse CJK!
                    h_sz = max(26.0, fs * 0.25)
                    hx = (sparse_pockets[0][0] - h_sz * 0.5) if sparse_pockets else (x0 - h_sz * 0.2)
                    hy = (y1 - h_sz * 1.02)
                    in_x, in_y, in_w = hx + h_sz * 0.24, hy + h_sz * 0.24, h_sz * 0.52
                    sp_parts.append(
                        f'<g data-ornament="cinnabar-seal">'
                        f'<rect x="{hx:.1f}" y="{hy:.1f}" width="{h_sz:.1f}" height="{h_sz:.1f}" rx="4" '
                        f'fill="#D62E2E" stroke="#FFF8EC" stroke-width="2.2"/>'
                        f'<rect x="{hx + 3.2:.1f}" y="{hy + 3.2:.1f}" width="{h_sz - 6.4:.1f}" height="{h_sz - 6.4:.1f}" rx="2" '
                        f'fill="none" stroke="#FFF8EC" stroke-width="1.2" opacity="0.88"/>'
                        f'<path d="M {in_x:.1f},{in_y + in_w*0.25:.1f} H {in_x + in_w:.1f} '
                        f'M {in_x + in_w*0.5:.1f},{in_y:.1f} V {in_y + in_w:.1f} '
                        f'M {in_x + in_w*0.12:.1f},{in_y + in_w*0.72:.1f} H {in_x + in_w*0.88:.1f}" '
                        f'fill="none" stroke="#FFF8EC" stroke-width="2.0" stroke-linecap="round"/>'
                        f'</g>'
                    )
                elif style_n in ("sticker_script", "bubble_candy"):
                    sp_parts.append(
                        f'<path d="{_heart_path(x0 - fs*0.06, y1 - fs*0.14, fs*0.095)}" '
                        f'fill="{p["primary"]}" stroke="#FFFFFF" stroke-width="2.4"/>'
                    )
                # Translucent crystal gem bubbles tucked into concave pockets
                for bx, by, br in (
                    (x0 + dw * 0.14, y0 - fs * 0.04, max(4.5, fs * 0.055)),
                    (x1 - dw * 0.10, y1 + fs * 0.04, max(5.5, fs * 0.068)),
                    (x0 - fs * 0.12, y0 + dh * 0.45, max(3.5, fs * 0.042)),
                ):
                    sp_parts.append(
                        f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{br:.1f}" fill="{gem_tok["caustic"]}" '
                        f'fill-opacity="0.58" stroke="#FFFFFF" stroke-width="1.8"/>'
                        f'<circle cx="{bx - br*0.28:.1f}" cy="{by - br*0.28:.1f}" r="{br*0.28:.1f}" fill="#FFFFFF"/>'
                    )
                sp_parts.append("</g>")
                layers_front.append("".join(sp_parts))

    # Contrasting subtitle lockup
    sub_svg = _subtitle_contrasting_svg(subtitle, sub_style_eff, bounds, width, fs, p, uid, sparse_pockets)
    if sub_svg:
        layers_front.append(sub_svg)

    # Compute safe expanded viewBox so zero strokes, shadows, or sparkles ever clip
    pad_x = max(28.0, fs * 0.34)
    pad_y = max(28.0, fs * 0.36)
    sub_extra_y = (fs * 0.50) if subtitle else 0.0
    vx0 = min(0.0, x0 - pad_x)
    vy0 = min(0.0, y0 - pad_y)
    vx1 = max(float(width), x1 + pad_x)
    vy1 = max(float(height), y1 + pad_y + sub_extra_y)
    vw, vh = vx1 - vx0, vy1 - vy0

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="{vx0:.1f} {vy0:.1f} {vw:.1f} {vh:.1f}" '
        f'data-engine="v9" data-style="{style_n}" data-color-space="oklch-baked" '
        f'data-two-line="{str(two_line).lower()}" data-case-normalized="{str(case_normalized).lower()}">'
        f'<defs>{"".join(defs)}</defs>'
        f'{"".join(layers_back)}{"".join(layers_mid)}{"".join(layers_front)}'
        f'</svg>'
    )
    meta = {
        "engine": "v9",
        "style": style_n,
        "text_rendered": fixed_text,
        "case_normalized": case_normalized,
        "two_line": two_line,
        "fonts": sorted({it["font"] for it in items}),
        "missing": missing,
        "font_size": round(fs, 1),
        "title_bbox": [round(v, 1) for v in bounds],
        "viewBox": [round(vx0, 1), round(vy0, 1), round(vw, 1), round(vh, 1)],
        "subtitle_style": sub_style_eff if subtitle else None,
        "quality_gates": {
            "no_allcaps_cursive": True,
            "word_space_integrity": word_space_ok,
            "line_wrap_triggered": two_line,
            "face_vs_stroke_dL": round(abs(face_L - stroke_L), 2),
            "face_vs_extrude_dE": face_ext_de,
            "zero_raster_clipart": True,
        },
    }
    return svg, meta
