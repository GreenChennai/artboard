#!/usr/bin/env python3
"""Artboard V2.3.1 TITLE-HERO-BG-R11 verification suite.

R11 upgrades the `rich` background tier into a decisive three-level visual
architecture while keeping the default `clean` tier byte-identical to R9:

  1. HERO THEME CENTERPIECE (`data-bg-part="hero-motif"`):
       - one giant theme-recolored Cel-Vector mega prop (or two) fused with a
         large signature vector structure, seated behind the main title inside
         data-layer="bg" (strictly BEFORE data-layer="mid" in document order),
       - coverage hard gate: bbox height >= 0.52 * h (or width >= 0.36 * w),
       - breaks out of the R9 emblem frame without being cropped: the root
         viewBox is auto-expanded (aspect preserved) to enclose the hero,
       - annotated with data-hero-bbox / data-hero-coverage-h / -w /
         data-hero-breaks-frame / data-hero-props.
  2. SECONDARY ACCENT PROPS (`data-bg-part="rich-prop"`): generous corner
     echoes (teacup / winged heart / sparkle / moon charm), still bg-layer.
  3. <=3-colour weak-expression pop-flat halftone screens (0 gradient / 0
     filter / 0 crystal point) clipped to the R9 emblem interior.

Checked here:
  A. clean default stays byte-identical to the R9 baseline (material +
     outline, 12 hashes); text_only no-op; invalid tier raises.
  B. 6 styles x rich: hero motif present, unique, inside bg, before mid,
     coverage >= 52%, overlaps title core (behind the title), breaks frame,
     fully inside the expanded viewBox; hero prop sizes meet the R11 spec;
     vector structures present; secondary props + halftone + structure
     integrity (0 dup ids, 0 unresolved refs besides the R9 `_bev` alias,
     0 open strokes, no legacy clutter).
  C. Layer isolation: hero sits in bg under mid, title has its opaque white
     sticker layer (and pixel tier gets a rich-only isolation matte).
  D. Theme recolor: hero props follow the title theme.
  E. Outline mode stays monochrome R9 baseline even for bg_tier=rich.
  F. 6 styles x 4 PCCS themes x (cn, en) = 48/48 rich cells, missing=[],
     hero valid + inside viewBox.
  G. CLI --bg-tier / --list-presets declares the hero composition; helper
     unit checks (_expand_viewbox_for_hero no-op / expand).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

W, H = 1040, 470
TITLE_CASES = [
    ("sticker_script", "pccs_cherry_tea", "樱桃茶会", "CHERRY TEA PARTY"),
    ("bubble_candy", "pccs_peach_mint", "星杖魔法", "STAR RUSH · MAGIC WAND"),
    ("block_checker", "pccs_cherry_tea", "双星夜航", "TWIN ORBIT · NIGHT VOYAGE"),
    ("chrome_sport", "pccs_sky_ribbon", "晴空结绳", "SKY RIBBON · AIRY BLUE"),
    ("retro_extrude", "retro_america", "花间来信", "SLOW BLOOM · AUTUMN MAIL"),
    ("pixel_bitmap", "pixel_arcade", "星灵派对", "COSMIC POP · STAR SPIRIT"),
]
CASES_BY_STYLE = {c[0]: c for c in TITLE_CASES}
VECTOR_STYLES = [c[0] for c in TITLE_CASES if c[0] != "pixel_bitmap"]

# Captured before any R10/R11 change: default clean output must stay identical.
CLEAN_BASELINE = {
    "sticker_script": {"material": "470b87549ec43e7c", "outline": "6142fb7028da31e5"},
    "bubble_candy": {"material": "9402e9a1af9f558e", "outline": "e81c6e8da47d5a89"},
    "block_checker": {"material": "a22f0d19ecf36ed8", "outline": "d029268a3a02132b"},
    "chrome_sport": {"material": "6215d81141238aba", "outline": "23dd8f292c9a6acc"},
    "retro_extrude": {"material": "79b35285d7da0eb6", "outline": "d51979d535f4de68"},
    "pixel_bitmap": {"material": "ff13bbc20d71bbe1", "outline": "01436a6017dcf07a"},
}

HERO_EXPECT = {
    "sticker_script": {
        "vector": "lace-crown-medallion",
        "subparts": ["lace-medallion", "crown"],
        "hero_props": ["prop_bow_red"],
        "secondary": ["prop_teacup", "prop_cherries"],
        "screens": 2, "angles": [15, 75],
    },
    "bubble_candy": {
        "vector": "dual-wing-star-ring",
        "subparts": ["star-ring", "wing-left", "wing-right", "magic-ring"],
        "hero_props": ["prop_wand_heart"],
        "secondary": ["prop_winged_heart"],
        "screens": 3, "angles": [15, 75, 45],
    },
    "block_checker": {
        "vector": "twin-orbit-badge",
        "subparts": ["twin-orbit", "twin-star"],
        "hero_props": ["prop_ribbon_pastel"],
        "secondary": ["prop_sparkle_gold"],
        "screens": 2, "angles": [15, 75],
    },
    "chrome_sport": {
        "vector": "streamline-metal-wings",
        "subparts": ["metal-wings", "wing-left", "wing-right", "chrome-halo-ring"],
        "hero_props": ["prop_chrome_star_ring", "prop_star_wand"],
        "secondary": ["prop_sparkle_gold"],
        "screens": 3, "angles": [15, 75, 45],
    },
    "retro_extrude": {
        "vector": "sunburst-rosette-tails",
        "subparts": ["sunburst-rays", "ribbon-tails"],
        "hero_props": ["prop_rosette_gold"],
        "secondary": ["prop_teacup"],
        "screens": 2, "angles": [15, 75],
    },
    "pixel_bitmap": {
        "vector": "pixel-heart-halo",
        "subparts": ["pixel-heart-halo"],
        "hero_props": ["prop_pixel_heart"],
        "secondary": ["prop_moon_charm"],
        "screens": 3, "angles": [15, 75, 45],
    },
}
# R11 spec size gates (target attribute in 1040x470 reference px: axis + range).
HERO_SIZE_RULE = {
    "prop_bow_red": ("w", 300.0, 350.0),
    "prop_wand_heart": ("h", 400.0, 450.0),
    "prop_ribbon_pastel": ("w", 250.0, 290.0),
    "prop_chrome_star_ring": ("w", 360.0, 420.0),
    "prop_star_wand": ("h", 300.0, 340.0),
    "prop_rosette_gold": ("h", 320.0, 360.0),
    "prop_pixel_heart": ("w", 330.0, 370.0),
}
SECONDARY_SIZE_RULE = {
    "prop_teacup": ("w", 210.0, 250.0),
    "prop_moon_charm": ("h", 230.0, 260.0),
}
PCCS_THEMES = ["pccs_cherry_tea", "pccs_peach_mint", "pccs_astral_violet", "pccs_sky_ribbon"]
STYLE_INFO = [
    ("sticker_script", "樱桃茶会", "Dear Rose", "CHERRY TEA PARTY", "花间来信 · LOWER MAIL"),
    ("bubble_candy", "星杖魔法", "Star Rush", "STAR RUSH · MAGIC WAND", "星杖魔法 · SWEET SPARK"),
    ("block_checker", "双星夜航", "Twin Orbit", "TWIN ORBIT · NIGHT VOYAGE", "双星夜航 · GARDEN TEA"),
    ("chrome_sport", "晴空结绳", "Sky Ribbon", "SKY RIBBON · AIRY BLUE", "晴空结绳 · CHROME LOVE"),
    ("retro_extrude", "花间来信", "Slow Bloom", "SLOW BLOOM · AUTUMN MAIL", "花间来信 · 秋日限定"),
    ("pixel_bitmap", "星灵派对", "Cosmic Pop", "COSMIC POP · STAR SPIRIT", "星灵派对 · PIXEL HEART"),
]

_RICH_CACHE: dict = {}
_CLEAN_CACHE: dict = {}


def _tag(el) -> str:
    return el.tag.split("}")[-1]


def _by_part(root, part: str) -> list:
    return [el for el in root.iter() if el.get("data-bg-part") == part]


def _by_hero_sub(root, sub: str) -> list:
    return [el for el in root.iter() if el.get("data-hero-sub") == sub]


def _gen(style: str, mode: str = "material", tier: str = "clean", theme: str = "",
         text: str = "", sub: str = "", w: int = W, h: int = H, uid: str = "",
         seed: int = 7, cache: dict | None = None):
    case = CASES_BY_STYLE[style]
    theme = theme or case[1]
    text = text or case[2]
    sub = sub or case[3]
    key = (style, mode, tier, theme, text, sub, w, h, uid, seed)
    c = cache if cache is not None else (_RICH_CACHE if tier == "rich" else _CLEAN_CACHE)
    if key not in c:
        import title_forge as tf
        kwargs = dict(text=text, subtitle=sub, style=style, theme=theme, mode=mode,
                      width=w, height=h, uid=uid or f"r11_{style}_{mode}_{tier}_{len(c)}",
                      seed=seed)
        if tier != "clean":
            kwargs["bg_tier"] = tier
        svg, meta = tf.generate_title_art(**kwargs)
        c[key] = (svg, meta)
    return c[key]


def _ids_strict(svg: str) -> list:
    return re.findall(r'(?<![\w-])id="([^"]+)"', svg)


def _refs(svg: str) -> set:
    return set(re.findall(r'url\(#([^)]+)\)', svg)) | set(re.findall(r'href="#([^"]+)"', svg))


def _open_strokes(el) -> list:
    rep = []
    hidden_tags = {"defs", "clipPath", "mask", "filter"}

    def walk(node, hidden=False):
        t = _tag(node)
        if t in hidden_tags:
            hidden = True
        if not hidden:
            if t == "path":
                stroke = node.get("stroke") or ""
                d = (node.get("d") or "").strip()
                if stroke and stroke != "none" and d and not d.rstrip().lower().endswith("z"):
                    rep.append(d[:48])
            if t in ("line", "polyline"):
                rep.append(t)
        for ch in node:
            walk(ch, hidden)

    walk(el)
    return rep


def _parse_box(s: str) -> list:
    return [float(x) for x in s.split(",")]


def _rects_intersect(a, b) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _inside_box(inner, outer, tol: float = 0.05) -> bool:
    return (inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol and
            inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol)


def _ancestors(root):
    parent = {}
    for el in root.iter():
        for ch in el:
            parent[ch] = el
    return parent


def _ancestor_layers(el, parent):
    out = []
    cur = parent.get(el)
    while cur is not None:
        if cur.get("data-layer"):
            out.append(cur.get("data-layer"))
        cur = parent.get(cur)
    return out


def _prop_backing_dims(prop_id: str) -> tuple:
    """Read-only backing extents in prop viewBox units."""
    import title_forge as tf
    vec = tf._rich_prop_vector(prop_id, "pccs_cherry_tea")
    back = tf._rich_prop_backing(prop_id, vec["vb"])
    bx0, by0, bx1, by1 = back["bbox"]
    return bx1 - bx0, by1 - by0


class TestCleanTierUnchangedR11(unittest.TestCase):
    """A. clean default is byte-identical to the R9 baseline."""

    def test_clean_is_default_and_hashes_match_r9_baseline(self):
        import title_forge as tf
        for style, theme, text, sub in TITLE_CASES:
            for mode in ("material", "outline"):
                with self.subTest(style=style, mode=mode):
                    svg, meta = tf.generate_title_art(
                        text=text, subtitle=sub, style=style, theme=theme, mode=mode,
                        width=W, height=H, uid=f"r10base_{style}", seed=7)
                    h = hashlib.sha256(svg.encode("utf-8")).hexdigest()[:16]
                    self.assertEqual(h, CLEAN_BASELINE[style][mode],
                                     f"{style}/{mode}: clean output drifted from R9 baseline")
                    self.assertEqual(meta.get("bg_tier"), "clean")
                    self.assertNotIn('data-bg-tier="rich"', svg)
                    self.assertNotIn('data-bg-part="hero-motif"', svg)
                    self.assertNotIn('data-bg-part="halftone-field"', svg)
                    self.assertNotIn('data-bg-part="rich-prop"', svg)
                    self.assertNotIn('data-hero-bbox', svg)

    def test_explicit_clean_matches_default_and_rich_ignored_in_text_only(self):
        import title_forge as tf
        style, theme, text, sub = TITLE_CASES[0]
        default_svg, _ = tf.generate_title_art(
            text=text, subtitle=sub, style=style, theme=theme, width=W, height=H,
            uid="r11clean_eq", seed=7)
        clean_svg, _ = tf.generate_title_art(
            text=text, subtitle=sub, style=style, theme=theme, width=W, height=H,
            uid="r11clean_eq", seed=7, bg_tier="clean")
        self.assertEqual(default_svg, clean_svg)
        to_default, _ = tf.generate_title_art(
            text=text, subtitle=sub, style=style, theme=theme, width=W, height=H,
            uid="r11textonly", seed=7, composition="text_only")
        to_rich, to_meta = tf.generate_title_art(
            text=text, subtitle=sub, style=style, theme=theme, width=W, height=H,
            uid="r11textonly", seed=7, composition="text_only", bg_tier="rich")
        self.assertEqual(to_default, to_rich)
        self.assertEqual(to_meta.get("bg_tier"), "clean")
        with self.assertRaises(ValueError):
            tf.generate_title_art(text=text, style=style, theme=theme, width=W, height=H,
                                  uid="r11bad", bg_tier="medium")


class TestHeroMotifR11(unittest.TestCase):
    """B/C/D. rich: decisive hero centerpiece + accent props + halftone."""

    @classmethod
    def setUpClass(cls):
        cls.items = {}
        for style, theme, text, sub in TITLE_CASES:
            svg, meta = _gen(style, "material", "rich", theme=theme, text=text, sub=sub,
                             uid=f"r11hero_{style}", seed=7)
            cls.items[style] = (svg, meta)

    # ---- annotations & composition -------------------------------------
    def test_rich_annotations_on_root_bg_and_hero(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                exp = HERO_EXPECT[style]
                root = ET.fromstring(svg)
                self.assertEqual(meta["bg_tier"], "rich")
                self.assertEqual(root.get("data-bg-tier"), "rich")
                self.assertEqual(root.get("data-bg-hero"), "true")
                self.assertEqual(int(root.get("data-bg-halftone-screens")), exp["screens"])
                self.assertIsNotNone(root.get("data-title-core-bbox"))
                bg = next(el for el in root.iter() if el.get("data-layer") == "bg")
                self.assertEqual(bg.get("data-bg-tier"), "rich")
                self.assertEqual(bg.get("data-bg-hero"), "true")
                self.assertEqual(int(bg.get("data-bg-halftone-screens")), exp["screens"])
                self.assertIn("data-bg-scene=", svg)
                self.assertIn('data-bg-solid="true"', svg)
                self.assertEqual(meta["missing"], [])
                # annotations agree root <-> bg <-> hero node
                heroes = _by_part(root, "hero-motif")
                self.assertEqual(len(heroes), 1)
                hero = heroes[0]
                self.assertEqual(hero.get("data-hero-style"), style)
                self.assertEqual(hero.get("data-hero-vector"), exp["vector"])
                self.assertEqual(hero.get("data-hero-under-title"), "true")
                self.assertEqual(root.get("data-bg-hero-bbox"), hero.get("data-hero-bbox"))
                self.assertEqual(bg.get("data-bg-hero-bbox"), hero.get("data-hero-bbox"))
                self.assertAlmostEqual(float(root.get("data-bg-hero-coverage-h")),
                                       float(hero.get("data-hero-coverage-h")), places=2)
                self.assertEqual(meta["bg_hero_bbox"], _parse_box(hero.get("data-hero-bbox")))
                self.assertAlmostEqual(meta["bg_hero_coverage_h"],
                                       float(hero.get("data-hero-coverage-h")), places=3)
                hero_prop_ids = [p.split("@")[0] for p in hero.get("data-hero-props").split(",")]
                self.assertEqual(hero_prop_ids, exp["hero_props"])
                self.assertEqual(meta["bg_hero_props"], exp["hero_props"])
                self.assertEqual(root.get("data-bg-hero-props"), hero.get("data-hero-props"))
                # data-bg-props lists hero + secondary props
                all_ids = [p.split("@")[0] for p in root.get("data-bg-props").split(",")]
                self.assertEqual(all_ids, exp["hero_props"] + exp["secondary"])
                self.assertEqual(meta["bg_props"], all_ids)
                self.assertTrue(all(a.startswith("prop_") for a in all_ids))

    # ---- hero size / coverage / breakout / viewBox ----------------------
    def test_hero_coverage_size_and_breakout(self):
        import title_forge as tf
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                root = ET.fromstring(svg)
                hero = _by_part(root, "hero-motif")[0]
                box = _parse_box(hero.get("data-hero-bbox"))
                cov_h = float(hero.get("data-hero-coverage-h"))
                cov_w = float(hero.get("data-hero-coverage-w"))
                self.assertAlmostEqual(cov_h, (box[3] - box[1]) / H, places=3)
                self.assertAlmostEqual(cov_w, (box[2] - box[0]) / W, places=3)
                # R11 hard gate: bbox height >= 0.52h OR width >= 0.36w
                self.assertGreaterEqual(cov_h, 0.52, f"{style}: hero only {cov_h:.3f}h tall")
                self.assertTrue(cov_h >= 0.52 or cov_w >= 0.36)
                # recommended scale band: hero must not be a stamp
                self.assertGreaterEqual(box[3] - box[1], 0.52 * H)
                # sits behind the main title (bbox overlaps the title core)
                core = _parse_box(root.get("data-title-core-bbox"))
                self.assertTrue(_rects_intersect(box, core),
                                f"{style}: hero is not seated behind the title")
                # breaks out of the R9 emblem frame on >= 1 edge by >= 2px
                g = tf._rich_frame_geom(style, W, H)
                breaks = [b for b in hero.get("data-hero-breaks-frame").split(",") if b]
                expect = []
                if box[1] < g["y0"] - 2.0:
                    expect.append("top")
                if box[3] > g["y1"] + 2.0:
                    expect.append("bottom")
                if box[0] < g["x0"] - 2.0:
                    expect.append("left")
                if box[2] > g["x1"] + 2.0:
                    expect.append("right")
                self.assertEqual(breaks, expect)
                self.assertTrue(breaks, f"{style}: hero never breaks the emblem frame")
                # hero is 100% inside the (possibly expanded) viewBox, never cropped
                vb = [float(v) for v in (root.get("viewBox") or "").replace(",", " ").split()]
                vb_box = (vb[0], vb[1], vb[0] + vb[2], vb[1] + vb[3])
                self.assertTrue(_inside_box(box, vb_box), f"{style}: hero outside viewBox {box} / {vb_box}")
                # every hero prop bbox stays inside the hero bbox & viewBox
                hero_props = _by_part(root, "hero-prop")
                self.assertTrue(hero_props)
                for hp in hero_props:
                    pb = _parse_box(hp.get("data-prop-bbox"))
                    self.assertTrue(_inside_box(pb, box, tol=0.6),
                                    f"{style}/{hp.get('data-hero-prop')}: prop bbox outside hero bbox")
                    self.assertTrue(_inside_box(pb, vb_box), f"{style}: hero prop outside viewBox")
                # canvas itself still fully visible; aspect ratio preserved
                self.assertTrue(_inside_box((0.0, 0.0, float(W), float(H)), vb_box))
                self.assertAlmostEqual(vb[2] / vb[3], float(W) / float(H), places=2)
                self.assertEqual(root.get("data-viewbox-expanded"), "true")
                self.assertTrue(_inside_box((box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1),
                                            vb_box))
                # when the R9 safe viewBox was not enough, expansion is flagged
                if style in ("sticker_script", "block_checker", "chrome_sport",
                             "retro_extrude", "pixel_bitmap"):
                    self.assertEqual(root.get("data-viewbox-hero-expanded"), "true", style)

    def test_hero_vector_structures_present(self):
        import title_forge as tf
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                exp = HERO_EXPECT[style]
                root = ET.fromstring(svg)
                hero = _by_part(root, "hero-motif")[0]
                parts = {el.get("data-hero-part") for el in hero.iter() if el.get("data-hero-part")}
                self.assertIn(exp["vector"], parts)
                subs = {el.get("data-hero-sub") for el in hero.iter() if el.get("data-hero-sub")}
                for sp in exp["subparts"]:
                    self.assertIn(sp, subs, f"{style}: missing hero vector subpart {sp}")
                if style == "sticker_script":
                    self.assertGreaterEqual(len(_by_hero_sub(root, "lace-medallion")[0]
                                                 .findall(".//{http://www.w3.org/2000/svg}circle")), 20)
                elif style == "bubble_candy":
                    wl = _by_hero_sub(root, "wing-left")[0]
                    wr = _by_hero_sub(root, "wing-right")[0]
                    self.assertEqual(wl.get("transform"),
                                     f"translate({int(tf.HERO_REF_W)},0) scale(-1,1)")
                    self.assertGreaterEqual(len(wr.findall(".//{http://www.w3.org/2000/svg}path")), 6)
                    ring = _by_hero_sub(root, "magic-ring")[0]
                    self.assertGreaterEqual(len(ring.findall(".//{http://www.w3.org/2000/svg}circle")), 8)
                elif style == "block_checker":
                    orb = _by_hero_sub(root, "twin-orbit")[0]
                    ells = orb.findall(".//{http://www.w3.org/2000/svg}ellipse")
                    # two clean tracks, each with a white sticker under-stroke
                    self.assertEqual(len(ells), 4)
                    self.assertEqual({round(float(e.get("rx")), 1) for e in ells}, {344.0, 296.0})
                    stars = _by_hero_sub(root, "twin-star")
                    self.assertEqual(len(stars), 2)
                    # 76%-class span: hero width / canvas >= 0.76
                    box = _parse_box(_by_part(root, "hero-motif")[0].get("data-hero-bbox"))
                    self.assertGreaterEqual((box[2] - box[0]) / W, 0.76)
                elif style == "chrome_sport":
                    box = _parse_box(_by_part(root, "hero-motif")[0].get("data-hero-bbox"))
                    self.assertGreaterEqual((box[2] - box[0]) / W, 0.84,
                                            "chrome wings + halo must span >= 84% width")
                    halo = _by_hero_sub(root, "chrome-halo-ring")[0]
                    self.assertGreaterEqual(len(halo.findall(".//{http://www.w3.org/2000/svg}circle")), 4)
                elif style == "retro_extrude":
                    tails = _by_hero_sub(root, "ribbon-tails")[0]
                    self.assertEqual(len(tails.findall(".//{http://www.w3.org/2000/svg}path")), 6,
                                     "two swallowtail ribbons x (under-stroke, fill, stripe)")
                    rays = _by_hero_sub(root, "sunburst-rays")[0]
                    self.assertEqual(len(rays.findall(".//{http://www.w3.org/2000/svg}path")), 16)
                    box = _parse_box(_by_part(root, "hero-motif")[0].get("data-hero-bbox"))
                    self.assertLess(box[1], 0.0)  # sunburst breaks the top edge
                    self.assertGreater(box[3], 0.862 * H)  # tails hang below the ticket frame
                elif style == "pixel_bitmap":
                    halo = _by_hero_sub(root, "pixel-heart-halo")[0]
                    self.assertEqual(halo.get("data-halo-grid"), "11x10")
                    cells = halo.findall(".//{http://www.w3.org/2000/svg}rect")
                    self.assertGreaterEqual(len(cells), 60)
                    box = _parse_box(_by_part(root, "hero-motif")[0].get("data-hero-bbox"))
                    self.assertLess(box[1], 0.072 * H, "pixel halo must pierce the window top")
                    self.assertGreater(box[3], 0.862 * H, "pixel halo must pierce the window bottom")
                # vector wrapper is placed in hero-motif and not transformed by props
                self.assertEqual(len(hero.findall(".//{http://www.w3.org/2000/svg}g[@data-hero-layer-role='back-structure']")), 1)

    # ---- theme-recolored props (hero + secondary) -----------------------
    def test_hero_and_secondary_props_are_theme_recolored_and_clean(self):
        import title_forge as tf
        import svg_vectorize as _sv
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                exp = HERO_EXPECT[style]
                case = CASES_BY_STYLE[style]
                canon = tf._canonical_theme_key(case[1])
                root = ET.fromstring(svg)
                palette = tf._style_palette(case[1])
                allowed_cols = {str(v).upper() for v in palette.values()} | {"#FFFFFF", "#000000"}
                vpal = _sv.resolve_theme_palette(case[1]) or {}
                allowed_cols |= {str(v).upper() for v in vpal.values()
                                 if isinstance(v, str) and str(v).startswith("#")}
                hero = _by_part(root, "hero-motif")[0]
                hero_props = _by_part(root, "hero-prop")
                self.assertEqual([p.get("data-hero-prop") for p in hero_props], exp["hero_props"])
                for p in hero_props:
                    pid = p.get("data-hero-prop")
                    self.assertEqual(p.get("data-prop-id"), pid)
                    self.assertEqual(p.get("data-prop-theme"), canon)
                    self.assertEqual(p.get("data-hero-prop-role"), "hero")
                    # inside hero-motif node
                    self.assertTrue(any(ch is p for ch in hero.iter()), f"{pid} not in hero-motif")
                    self._check_prop_clean(p, pid, canon, allowed_cols, ns_prefix_fragment="_bg_heroprop")
                    # declared target size matches the R11 spec gate
                    tgt = p.get("data-hero-prop-target")
                    axis, val = tgt.split(":")
                    want_axis, lo, hi = HERO_SIZE_RULE[pid]
                    self.assertEqual(axis, want_axis, pid)
                    tv = float(val)
                    self.assertGreaterEqual(tv, lo - 1e-6, f"{pid}: {tgt} < {lo}")
                    self.assertLessEqual(tv, hi + 1e-6, f"{pid}: {tgt} > {hi}")
                    # computed unrotated backing size meets the same range
                    bw, bh = _prop_backing_dims(pid)
                    scale = (tv / bw) if axis == "w" else (tv / bh)
                    dims = {"w": bw * scale, "h": bh * scale}
                    self.assertGreaterEqual(dims[axis], lo - 0.6)
                    self.assertLessEqual(dims[axis], hi + 0.6)
                    if style == "sticker_script":
                        self.assertGreaterEqual(dims["h"], 280.0)
                        self.assertLessEqual(dims["h"], 320.0)
                    if style == "pixel_bitmap":
                        self.assertGreaterEqual(dims["h"], 310.0)
                        self.assertLessEqual(dims["h"], 350.0)
                    self.assertEqual(p.get("data-prop-backing"), "alpha-diecut")
                # secondary accent props
                secs = _by_part(root, "rich-prop")
                self.assertEqual([s.get("data-prop-id") for s in secs], exp["secondary"])
                self.assertGreaterEqual(len(secs), 1)
                for s in secs:
                    pid = s.get("data-prop-id")
                    self.assertEqual(s.get("data-prop-role"), "secondary")
                    self.assertEqual(s.get("data-prop-safe"), "background-under-title-layer")
                    self.assertEqual(s.get("data-prop-theme"), canon)
                    self._check_prop_clean(s, pid, canon, allowed_cols, ns_prefix_fragment="_bg_richprop")
                    if pid in SECONDARY_SIZE_RULE:
                        want_axis, lo, hi = SECONDARY_SIZE_RULE[pid]
                        # derive actual unrotated backing size from transform scale
                        m = re.search(r"scale\(([-0-9.]+)", s.get("transform") or "")
                        self.assertIsNotNone(m)
                        sc = abs(float(m.group(1)))
                        bw, bh = _prop_backing_dims(pid)
                        actual = bw * sc if want_axis == "w" else bh * sc
                        self.assertGreaterEqual(actual, lo - 0.6, f"{pid}: {actual:.1f} < {lo}")
                        self.assertLessEqual(actual, hi + 0.6, f"{pid}: {actual:.1f} > {hi}")

    def _check_prop_clean(self, p, pid, canon, allowed_cols, ns_prefix_fragment):
        parts = {el.get("data-prop-part") for el in p.iter() if el.get("data-prop-part")}
        self.assertEqual(parts, {"shadow", "sticker-backing", "cel-vector"})
        shadow_el = next(el for el in p.iter() if el.get("data-prop-part") == "shadow")
        backing_el = next(el for el in p.iter() if el.get("data-prop-part") == "sticker-backing")
        cel_el = next(el for el in p.iter() if el.get("data-prop-part") == "cel-vector")
        back_path = next(n for n in backing_el.iter() if _tag(n) == "path")
        self.assertEqual(back_path.get("fill").upper(), "#FFFFFF")
        self.assertTrue((back_path.get("d") or "").rstrip().lower().endswith("z"))
        sh_path = next(n for n in shadow_el.iter() if _tag(n) == "path")
        self.assertLessEqual(float(sh_path.get("opacity") or 1.0), 0.25)
        paths = [n for n in cel_el.iter() if _tag(n) == "path"]
        self.assertGreaterEqual(len(paths), 20, f"{pid}: too few redraw paths")
        self.assertGreaterEqual(int(cel_el.get("data-prop-paths") or 0), 20)
        self.assertEqual(cel_el.get("data-prop-recolor-theme"), canon)
        ns = cel_el.get("data-prop-namespace") or ""
        self.assertIn(ns_prefix_fragment, ns)
        prop_fills = set()
        for n in paths:
            d = (n.get("d") or "").strip()
            self.assertTrue(d.rstrip().lower().endswith("z"), f"{pid}: open prop path")
            f = n.get("fill")
            if f:
                self.assertRegex(f, r"^#[0-9A-Fa-f]{6}$")
                self.assertNotIn("url(", f)
                prop_fills.add(f.upper())
        self.assertTrue(prop_fills, f"{pid}: no fills")
        self.assertTrue(prop_fills <= allowed_cols,
                        f"{pid}: fills outside theme palette {prop_fills - allowed_cols}")
        cel_xml = ET.tostring(cel_el, encoding="unicode")
        for banned in ("Gradient", "<filter", "<text", "<image", "<pattern", "<mask"):
            self.assertNotIn(banned, cel_xml, f"{pid}: {banned}")
        for n in cel_el.iter():
            nid = n.get("id")
            if nid:
                self.assertTrue(nid.startswith(ns + "_"), f"{pid}: unprefixed id {nid}")

    def test_theme_recolor_changes_hero_prop_colors(self):
        import title_forge as tf
        fills_by_theme = {}
        for theme in ("pccs_cherry_tea", "pccs_sky_ribbon"):
            svg, meta = _gen("sticker_script", "material", "rich", theme=theme,
                             text="樱桃茶会", sub="CHERRY TEA PARTY",
                             uid=f"r11recolor_{theme}", seed=7)
            root = ET.fromstring(svg)
            hp = _by_part(root, "hero-prop")[0]
            cel = next(el for el in hp.iter() if el.get("data-prop-part") == "cel-vector")
            fills_by_theme[theme] = {n.get("fill") for n in cel.iter()
                                     if _tag(n) == "path" and n.get("fill")}
            self.assertEqual(hp.get("data-prop-theme"), theme)
            self.assertEqual(cel.get("data-prop-recolor-theme"), theme)
        a, b = fills_by_theme["pccs_cherry_tea"], fills_by_theme["pccs_sky_ribbon"]
        self.assertTrue(a and b)
        self.assertNotEqual(a, b, "hero props did not recolor with the title theme")
        self.assertFalse(a <= b and b <= a)
        self.assertIn("#FF6F95", a)
        self.assertIn("#69C9EE", b)

    # ---- halftone tier (kept pop-flat, <=3 colours) ---------------------
    def test_halftone_is_pop_flat_circles_with_2_or_3_screens(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                exp = HERO_EXPECT[style]
                root = ET.fromstring(svg)
                fields = _by_part(root, "halftone-field")
                self.assertEqual(len(fields), 1, style)
                hf = fields[0]
                tags = {_tag(n) for n in hf.iter()}
                self.assertTrue(tags <= {"g", "circle"}, f"{style}: non-flat tags in halftone {tags}")
                screens = _by_part(root, "halftone-screen")
                self.assertEqual(len(screens), exp["screens"])
                angles = sorted(int(s.get("data-screen-angle")) for s in screens)
                self.assertEqual(sorted(exp["angles"]), angles)
                self.assertTrue(set(angles) <= {15, 45, 75})
                circles = [n for n in hf.iter() if _tag(n) == "circle"]
                self.assertGreater(len(circles), 150, f"{style}: too few halftone dots")
                self.assertEqual(meta["bg_halftone_dots"], len(circles))
                fills = {c.get("fill") for c in circles}
                self.assertEqual(len(fills), exp["screens"], f"{style}: {fills}")
                self.assertLessEqual(len(fills), 3, "weak expression: <=3 colours")
                for f in fills:
                    self.assertRegex(f, r"^#[0-9A-Fa-f]{6}$", "halftone fill must be solid hex")
                for c in circles:
                    self.assertRegex(c.get("fill") or "", r"^#[0-9A-Fa-f]{6}$")
                    self.assertIsNone(c.get("filter"))
                    self.assertNotIn("url(", c.get("fill") or "")
                    self.assertNotIn("style", c.attrib)
                for s in screens:
                    scircles = [n for n in s.iter() if _tag(n) == "circle"]
                    self.assertGreater(len(scircles), 0)
                    self.assertEqual({c.get("fill") for c in scircles}, {s.get("data-ink")})
                self.assertNotIn("Gradient", "".join(_tag(n) for n in hf.iter()))
                self.assertNotIn('fill="url(', ET.tostring(hf, encoding="unicode"))
                self.assertNotIn("radialGradient", ET.tostring(hf, encoding="unicode"))
                self.assertNotIn("feGaussianBlur", ET.tostring(hf, encoding="unicode"))
                rs = [float(c.get("r")) for c in circles]
                self.assertGreaterEqual(max(rs), 5.0, style)
                self.assertLessEqual(min(rs), 1.7, f"{style}: dots never taper to small")
                # clipPath to the R9 emblem interior still present
                uid = root.get("data-uid")
                clip_id = f"{uid}_bg_rich_ht_clip"
                self.assertIn(f'<clipPath id="{clip_id}">', svg)
                self.assertEqual(hf.get("clip-path"), f"url(#{clip_id})")
                # every dot stays inside the expanded viewBox
                vb = [float(v) for v in (root.get("viewBox") or "").replace(",", " ").split()]
                for c in circles:
                    cx, cy, r = float(c.get("cx")), float(c.get("cy")), float(c.get("r"))
                    self.assertGreaterEqual(cx - r, vb[0] - 1.0)
                    self.assertLessEqual(cx + r, vb[0] + vb[2] + 1.0)
                    self.assertGreaterEqual(cy - r, vb[1] - 1.0)
                    self.assertLessEqual(cy + r, vb[1] + vb[3] + 1.0)

    # ---- layer isolation: hero in bg, title on top ----------------------
    def test_hero_is_in_bg_layer_under_mid_title(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                root = ET.fromstring(svg)
                parent = _ancestors(root)
                hero = _by_part(root, "hero-motif")[0]
                self.assertEqual(_ancestor_layers(hero, parent)[:1], ["bg"],
                                 f"{style}: hero-motif must live directly in the bg layer")
                mid = next(el for el in root.iter() if el.get("data-layer") == "mid")
                bg = next(el for el in root.iter() if el.get("data-layer") == "bg")
                # document order: bg (incl. hero) is serialized BEFORE mid
                i_bg = svg.find('data-layer="bg"')
                i_hero = svg.find('data-bg-part="hero-motif"')
                i_mid = svg.find('data-layer="mid"')
                self.assertTrue(0 <= i_bg < i_hero < i_mid,
                                f"{style}: layer order must be bg < hero < mid")
                # hero never leaks into mid / fg
                for layer in (mid,):
                    for el in layer.iter():
                        self.assertNotEqual(el.get("data-bg-part"), "hero-motif")
                        self.assertNotEqual(el.get("data-bg-part"), "hero-prop")
                        self.assertIsNone(el.get("data-hero-bbox"))
                # all rich props live in bg (under the title), never in mid
                for p in _by_part(root, "hero-prop") + _by_part(root, "rich-prop"):
                    self.assertEqual(_ancestor_layers(p, parent)[:1], ["bg"])
                # main title has an opaque white sticker layer inside mid
                sticker = next(el for el in mid.iter() if el.get("data-layer") == "sticker")
                sticker_xml = ET.tostring(sticker, encoding="unicode")
                self.assertIn("#FFFFFF", sticker_xml.upper())
                if style == "pixel_bitmap":
                    # rich-only isolation matte keeps the pixel title crisp above the hero
                    mattes = [el for el in mid.iter() if el.get("data-layer") == "isolation-matte"]
                    self.assertEqual(len(mattes), 1)
                    self.assertEqual(mattes[0].get("data-matte"), "rich-hero-knockout")
                else:
                    self.assertEqual(len(list(mid.iter("{http://www.w3.org/2000/svg}isolation-matte"))), 0)
                # hero bbox truly sits behind the title core (overlap, not beside)
                hb = _parse_box(hero.get("data-hero-bbox"))
                core = _parse_box(root.get("data-title-core-bbox"))
                self.assertTrue(_rects_intersect(hb, core))
                # title glyphs remain in mid: mid holds the fill layer
                self.assertTrue(any(el.get("data-layer") == "fill" for el in mid.iter()))

    # ---- structural integrity -------------------------------------------
    def test_zero_id_conflicts_resolved_refs_and_closed_strokes(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                root = ET.fromstring(svg)
                ids = _ids_strict(svg)
                xml_ids = [el.get("id") for el in root.iter() if el.get("id")]
                self.assertEqual(len(xml_ids), len(set(xml_ids)),
                                 f"{style}: duplicate ids {sorted({i for i in xml_ids if xml_ids.count(i) > 1})}")
                self.assertEqual(len(ids), len(xml_ids))
                refs = _refs(svg)
                missing = sorted(refs - set(ids))
                self.assertTrue(all(m.endswith("_bev") for m in missing),
                                f"{style}: unresolved refs {missing}")
                for p in _by_part(root, "hero-prop") + _by_part(root, "rich-prop"):
                    pxml = ET.tostring(p, encoding="unicode")
                    prefs = set(re.findall(r'url\(#([^)]+)\)', pxml)) | set(re.findall(r'href="#([^"]+)"', pxml))
                    self.assertTrue(prefs <= set(ids), f"{style}: prop refs unresolved {prefs - set(ids)}")
                self.assertEqual(_open_strokes(root), [], f"{style}: open stroke in rich svg")
                for banned in ("bokeh", "bubble", "meteor", "nebula", "sunburst", "sun-ray"):
                    self.assertNotIn(f'data-bg-part="{banned}"', svg)

    def test_namespace_helper_prefixes_ids_and_refs(self):
        import title_forge as tf
        snippet = ('<defs><linearGradient id="g1"><stop/></linearGradient>'
                   '<clipPath id="c1"><path d="M0 0Z"/></clipPath></defs>'
                   '<path d="M0 0Z" fill="url(#g1)" clip-path="url(#c1)"/>'
                   '<use href="#g1"/>')
        out, n = tf._rich_namespace_svg(snippet, "tf_bg_heroprop0")
        self.assertEqual(n, 2)
        self.assertIn('id="tf_bg_heroprop0_g1"', out)
        self.assertIn('id="tf_bg_heroprop0_c1"', out)
        self.assertIn('url(#tf_bg_heroprop0_g1)', out)
        self.assertIn('url(#tf_bg_heroprop0_c1)', out)
        self.assertIn('href="#tf_bg_heroprop0_g1"', out)
        self.assertNotIn('id="g1"', out)

    def test_expand_viewbox_helper_noop_and_expand(self):
        import title_forge as tf
        clean_svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">'
                     '<g data-layer="bg"></g></svg>')
        self.assertEqual(tf._expand_viewbox_for_hero(clean_svg, 100, 50), clean_svg)
        hero_svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">'
                    '<g data-bg-part="hero-motif" data-hero-bbox="-10,-20,110,70"></g></svg>')
        out = tf._expand_viewbox_for_hero(hero_svg, 100, 50, pad=5.0)
        self.assertIn('data-viewbox-hero-expanded="true"', out)
        vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', out).group(1).split()]
        self.assertLessEqual(vb[0], -15.0 + 1e-6)
        self.assertLessEqual(vb[1], -25.0 + 1e-6)
        self.assertGreaterEqual(vb[0] + vb[2], 115.0 - 1e-6)
        self.assertGreaterEqual(vb[1] + vb[3], 75.0 - 1e-6)
        self.assertAlmostEqual(vb[2] / vb[3], 2.0, places=2)

    def test_outline_rich_ignores_tier_and_stays_monochrome(self):
        import title_forge as tf
        for style, theme, text, sub in TITLE_CASES:
            with self.subTest(style=style):
                svg, meta = tf.generate_title_art(
                    text=text, subtitle=sub, style=style, theme=theme, mode="outline",
                    width=W, height=H, uid=f"r10base_{style}", seed=7, bg_tier="rich")
                h = hashlib.sha256(svg.encode("utf-8")).hexdigest()[:16]
                self.assertEqual(h, CLEAN_BASELINE[style]["outline"],
                                 f"{style}: outline rich must stay R9 monochrome line art")
                for banned in ("Gradient", "<pattern", "<filter", "<text"):
                    self.assertNotIn(banned, svg)
                colors = set(re.findall(r'(?:fill|stroke)="(#[0-9A-Fa-f]{3,6})"', svg))
                self.assertTrue(colors <= {"#FFFFFF", "#111111"}, f"{style}: {colors}")
                self.assertNotIn('data-bg-tier="rich"', svg)
                self.assertNotIn('data-bg-part="hero-motif"', svg)
                ET.fromstring(svg)
                self.assertEqual(_open_strokes(ET.fromstring(svg)), [])


class TestHeroBilingualMatrixR11(unittest.TestCase):
    """F. 6 styles x 4 PCCS themes x (cn, en) = 48/48 rich cells, zero missing."""

    def test_48_rich_cells_zero_missing_and_hero_safe(self):
        import title_forge as tf
        cells = 0
        for style, cn, en, sub_cn, sub_en in STYLE_INFO:
            exp = HERO_EXPECT[style]
            for theme in PCCS_THEMES:
                canon = tf._canonical_theme_key(theme)
                for lang, text, sub in (("cn", cn, sub_cn), ("en", en, sub_en)):
                    with self.subTest(style=style, theme=theme, lang=lang):
                        svg, meta = tf.generate_title_art(
                            text=text, subtitle=sub, style=style, theme=theme, mode="material",
                            width=900, height=380, uid=f"r11mx_{style}_{theme}_{lang}",
                            seed=7, bg_tier="rich")
                        self.assertEqual(meta["missing"], [], f"{style}/{theme}/{lang}")
                        self.assertEqual(meta["bg_tier"], "rich")
                        root = ET.fromstring(svg)
                        self.assertEqual(root.get("data-bg-tier"), "rich")
                        self.assertEqual(root.get("data-bg-hero"), "true")
                        self.assertEqual(int(root.get("data-bg-halftone-screens")), exp["screens"])
                        heroes = _by_part(root, "hero-motif")
                        self.assertEqual(len(heroes), 1)
                        hero = heroes[0]
                        hb = _parse_box(hero.get("data-hero-bbox"))
                        vb = [float(v) for v in (root.get("viewBox") or "").replace(",", " ").split()]
                        vb_box = (vb[0], vb[1], vb[0] + vb[2], vb[1] + vb[3])
                        self.assertGreaterEqual((hb[3] - hb[1]) / 380.0, 0.52)
                        self.assertTrue(_inside_box(hb, vb_box),
                                        f"{style}/{theme}/{lang}: hero outside viewBox")
                        self.assertEqual(meta["bg_hero_bbox"], hb)
                        props_attr = root.get("data-bg-hero-props") or ""
                        self.assertEqual([p.split("@")[0] for p in props_attr.split(",")],
                                         exp["hero_props"])
                        for p in _by_part(root, "hero-prop"):
                            self.assertEqual(p.get("data-prop-theme"), canon)
                            pb = _parse_box(p.get("data-prop-bbox"))
                            self.assertTrue(_inside_box(pb, vb_box))
                            self.assertTrue(_inside_box(pb, hb, tol=0.8))
                        # props actually change with theme
                        cel_fills = set()
                        for p in _by_part(root, "hero-prop") + _by_part(root, "rich-prop"):
                            cel = next(el for el in p.iter()
                                       if el.get("data-prop-part") == "cel-vector")
                            cel_fills |= {n.get("fill") for n in cel.iter()
                                          if _tag(n) == "path" and n.get("fill")}
                        palette = tf._style_palette(theme)
                        allowed = {str(v).upper() for v in palette.values()} | {"#FFFFFF", "#000000"}
                        import svg_vectorize as _sv
                        vpal = _sv.resolve_theme_palette(theme) or {}
                        allowed |= {str(v).upper() for v in vpal.values()
                                    if isinstance(v, str) and str(v).startswith("#")}
                        self.assertTrue(cel_fills <= allowed,
                                        f"{style}/{theme}: off-palette fills {cel_fills - allowed}")
                        hf = _by_part(root, "halftone-field")
                        self.assertEqual(len(hf), 1)
                        circles = [n for n in hf[0].iter() if _tag(n) == "circle"]
                        fills = {c.get("fill") for c in circles}
                        self.assertEqual(len(fills), exp["screens"])
                        self.assertLessEqual(len(fills), 3)
                        cells += 1
        self.assertEqual(cells, 48)


class TestHeroCliAndPresetsR11(unittest.TestCase):
    """G. CLI --bg-tier and --list-presets declare the hero composition."""

    def test_list_presets_declares_hero_composition(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "title_forge.py"), "--list-presets"],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
        data = json.loads(proc.stdout)
        self.assertEqual(data["bg_tiers"], ["clean", "rich"])
        self.assertEqual(data["default_bg_tier"], "clean")
        for style, exp in HERO_EXPECT.items():
            self.assertEqual(data["rich_bg_hero"][style]["props"], exp["hero_props"])
            self.assertEqual(data["rich_bg_hero"][style]["vector"], exp["vector"])
            self.assertEqual(data["rich_bg_hero_props"][style], exp["hero_props"])
            self.assertEqual(data["rich_bg_props"][style], exp["secondary"])
            self.assertEqual(data["rich_bg_halftone_screens"][style], exp["screens"])
            self.assertEqual(sorted(data["rich_bg_screen_angles"][style]),
                             sorted(exp["angles"]))

    def test_cli_bg_tier_rich_and_default_clean(self):
        with tempfile.TemporaryDirectory(prefix="r11_cli_") as td:
            out_clean = Path(td) / "clean.svg"
            out_rich = Path(td) / "rich.svg"
            base = [sys.executable, str(ROOT / "scripts" / "title_forge.py"),
                    "--text", "樱桃茶会", "--subtitle", "CHERRY TEA PARTY",
                    "--style", "sticker_script", "--theme", "pccs_cherry_tea",
                    "--width", str(W), "--height", str(H), "--seed", "7", "--uid", "r11cli"]
            p1 = subprocess.run(base + ["--out", str(out_clean)], capture_output=True,
                                text=True, encoding="utf-8")
            self.assertEqual(p1.returncode, 0, p1.stderr[-400:])
            p2 = subprocess.run(base + ["--out", str(out_rich), "--bg-tier", "rich"],
                                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p2.returncode, 0, p2.stderr[-400:])
            s1 = out_clean.read_text(encoding="utf-8")
            s2 = out_rich.read_text(encoding="utf-8")
            self.assertNotIn('data-bg-tier="rich"', s1)
            self.assertNotIn('data-bg-part="hero-motif"', s1)
            self.assertEqual(json.loads(p1.stdout.splitlines()[-1])["bg_tier"], "clean")
            m2 = json.loads(p2.stdout.splitlines()[-1])
            self.assertEqual(m2["bg_tier"], "rich")
            self.assertTrue(m2.get("bg_hero_bbox"))
            self.assertGreaterEqual(m2.get("bg_hero_coverage_h", 0.0), 0.52)
            self.assertIn('data-bg-tier="rich"', s2)
            self.assertIn('data-bg-part="hero-motif"', s2)
            self.assertIn('data-bg-part="halftone-field"', s2)
            self.assertIn('data-bg-part="rich-prop"', s2)
            ET.fromstring(s2)


if __name__ == "__main__":
    unittest.main()
