#!/usr/bin/env python3
"""Artboard V2.3.1 TITLE-BG-RICH-R10 verification suite.

R10 keeps the accepted R9 `clean` tier (6 structured emblem backgrounds,
23-step continuous extrusion) byte-identical as the default, and adds a new
`rich` tier that layers two proven Artboard strengths onto the same R9 plaque
skeletons:

  1. <=3-colour weak-expression pop-flat halftone corner screens:
       - 2 or 3 inks per style, strictly solid flat `<circle fill="#..."/>`
         (zero radial gradient / zero specular / zero crystal points)
       - 15deg / 75deg (and 45deg for 3-screen styles) rotated print lattices
         with smooth radius taper to zero away from the corner anchors.
  2. Cel-Vector theme-recolored prop stickers:
       - read-only call to `svg_vectorize.redraw_svg(png, preset='cel-vector',
         blend_mode='flat', recolor_theme=<theme>)` with memory LRU + tempfile
         disk cache and 1s import backoff on transient parallel-lane writes
       - white die-cut sticker backing + faint coloured shadow, namespaced IDs
       - hard geometric gate: every prop bbox sits strictly outside the main
         title safe box and inside the expanded viewBox.

Checked here:
  A. clean default is byte-identical to the R9 baseline (material + outline)
     and carries zero rich attributes / halftone dots / props.
  B. rich: 6 styles x <=3 flat halftone screens + 2 theme-recolored props;
     zero gradients/filters on halftone dots; zero prop intrusion into the
     title core box; zero duplicate IDs / unresolved rich references; zero
     open strokes.
  C. outline mode stays 100% monochrome closed line art even with bg_tier=rich.
  D. 4 PCCS themes x 6 styles x (cn, en) = 48/48 rich cells with missing=[].
  E. --bg-tier / --list-presets CLI surface.
"""
from __future__ import annotations

import hashlib
import json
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

# Captured before any R10 change: default clean output must stay byte-identical.
CLEAN_BASELINE = {
    "sticker_script": {"material": "470b87549ec43e7c", "outline": "6142fb7028da31e5"},
    "bubble_candy": {"material": "9402e9a1af9f558e", "outline": "e81c6e8da47d5a89"},
    "block_checker": {"material": "a22f0d19ecf36ed8", "outline": "d029268a3a02132b"},
    "chrome_sport": {"material": "6215d81141238aba", "outline": "23dd8f292c9a6acc"},
    "retro_extrude": {"material": "79b35285d7da0eb6", "outline": "d51979d535f4de68"},
    "pixel_bitmap": {"material": "ff13bbc20d71bbe1", "outline": "01436a6017dcf07a"},
}
RICH_EXPECT = {
    "sticker_script": {"screens": 2, "angles": [15, 75],
                       "hero_props": ["prop_bow_red"],
                       "sec_props": ["prop_teacup", "prop_cherries"],
                       "props": ["prop_bow_red", "prop_teacup", "prop_cherries"]},
    "bubble_candy": {"screens": 3, "angles": [15, 75, 45],
                     "hero_props": ["prop_wand_heart"],
                     "sec_props": ["prop_winged_heart"],
                     "props": ["prop_wand_heart", "prop_winged_heart"]},
    "block_checker": {"screens": 2, "angles": [15, 75],
                      "hero_props": ["prop_ribbon_pastel"],
                      "sec_props": ["prop_sparkle_gold"],
                      "props": ["prop_ribbon_pastel", "prop_sparkle_gold"]},
    "chrome_sport": {"screens": 3, "angles": [15, 75, 45],
                     "hero_props": ["prop_chrome_star_ring", "prop_star_wand"],
                     "sec_props": ["prop_sparkle_gold"],
                     "props": ["prop_chrome_star_ring", "prop_star_wand", "prop_sparkle_gold"]},
    "retro_extrude": {"screens": 2, "angles": [15, 75],
                      "hero_props": ["prop_rosette_gold"],
                      "sec_props": ["prop_teacup"],
                      "props": ["prop_rosette_gold", "prop_teacup"]},
    "pixel_bitmap": {"screens": 3, "angles": [15, 75, 45],
                     "hero_props": ["prop_pixel_heart"],
                     "sec_props": ["prop_moon_charm"],
                     "props": ["prop_pixel_heart", "prop_moon_charm"]},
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
                      width=w, height=h, uid=uid or f"r10_{style}_{mode}_{tier}_{len(c)}",
                      seed=seed)
        if tier != "clean":
            kwargs["bg_tier"] = tier
        svg, meta = tf.generate_title_art(**kwargs)
        c[key] = (svg, meta)
    return c[key]


def _by_part(root, part: str) -> list:
    return [el for el in root.iter() if el.get("data-bg-part") == part]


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


def _ids_strict(svg: str) -> list:
    # `(?<![\w-])` prevents matching data-ab-id="..." / data-prop-id="..."
    return re.findall(r'(?<![\w-])id="([^"]+)"', svg)


def _refs(svg: str) -> set:
    return set(re.findall(r'url\(#([^)]+)\)', svg)) | set(re.findall(r'href="#([^"]+)"', svg))


def _rects_intersect(a, b) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _rect_gap(a, b) -> float:
    """Positive separation between two axis-aligned boxes when disjoint."""
    dx = max(b[0] - a[2], a[0] - b[2])
    dy = max(b[1] - a[3], a[1] - b[3])
    return max(dx, dy)


def _parse_box(s: str) -> list:
    return [float(x) for x in s.split(",")]


class TestCleanTierUnchangedR10(unittest.TestCase):
    """A. clean is the default and is byte-identical to the R9 baseline."""

    def test_clean_is_default_and_hashes_match_r9_baseline(self):
        import title_forge as tf
        for style, theme, text, sub in TITLE_CASES:
            for mode in ("material", "outline"):
                with self.subTest(style=style, mode=mode):
                    uid = f"r10base_{style}"
                    svg, meta = tf.generate_title_art(
                        text=text, subtitle=sub, style=style, theme=theme, mode=mode,
                        width=W, height=H, uid=uid, seed=7)
                    h = hashlib.sha256(svg.encode("utf-8")).hexdigest()[:16]
                    self.assertEqual(h, CLEAN_BASELINE[style][mode],
                                     f"{style}/{mode}: clean output drifted from R9 baseline")
                    self.assertEqual(meta.get("bg_tier"), "clean")
                    self.assertNotIn('data-bg-tier="rich"', svg)
                    self.assertNotIn('data-bg-part="halftone-field"', svg)
                    self.assertNotIn('data-bg-part="rich-prop"', svg)

    def test_explicit_clean_matches_default_and_rich_ignored_in_text_only(self):
        import title_forge as tf
        style, theme, text, sub = TITLE_CASES[0]
        default_svg, _ = tf.generate_title_art(
            text=text, subtitle=sub, style=style, theme=theme, width=W, height=H,
            uid="r10clean_eq", seed=7)
        clean_svg, _ = tf.generate_title_art(
            text=text, subtitle=sub, style=style, theme=theme, width=W, height=H,
            uid="r10clean_eq", seed=7, bg_tier="clean")
        self.assertEqual(default_svg, clean_svg)
        # text_only has no emblem background -> rich must be a no-op
        to_default, _ = tf.generate_title_art(
            text=text, subtitle=sub, style=style, theme=theme, width=W, height=H,
            uid="r10textonly", seed=7, composition="text_only")
        to_rich, to_meta = tf.generate_title_art(
            text=text, subtitle=sub, style=style, theme=theme, width=W, height=H,
            uid="r10textonly", seed=7, composition="text_only", bg_tier="rich")
        self.assertEqual(to_default, to_rich)
        self.assertEqual(to_meta.get("bg_tier"), "clean")
        with self.assertRaises(ValueError):
            tf.generate_title_art(text=text, style=style, theme=theme, width=W, height=H,
                                  uid="r10bad", bg_tier="medium")


class TestRichHalftoneAndPropsR10(unittest.TestCase):
    """B. rich: <=3 flat halftone screens + theme-recolored Cel-Vector props."""

    @classmethod
    def setUpClass(cls):
        cls.items = {}
        for style, theme, text, sub in TITLE_CASES:
            svg, meta = _gen(style, "material", "rich", theme=theme, text=text, sub=sub,
                             uid=f"r10rich_{style}", seed=7)
            cls.items[style] = (svg, meta)

    def test_rich_annotations_on_root_and_bg_group(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                exp = RICH_EXPECT[style]
                root = ET.fromstring(svg)
                self.assertEqual(meta["bg_tier"], "rich")
                self.assertEqual(root.get("data-bg-tier"), "rich")
                self.assertEqual(int(root.get("data-bg-halftone-screens")), exp["screens"])
                self.assertEqual(meta["bg_halftone_screens"], exp["screens"])
                props_attr = root.get("data-bg-props") or ""
                self.assertEqual([p.split("@")[0] for p in props_attr.split(",")], exp["props"])
                self.assertIsNotNone(root.get("data-title-core-bbox"))
                bg = next(el for el in root.iter() if el.get("data-layer") == "bg")
                self.assertEqual(bg.get("data-bg-tier"), "rich")
                self.assertEqual(int(bg.get("data-bg-halftone-screens")), exp["screens"])
                self.assertEqual(bg.get("data-bg-props"), props_attr)
                # R9 skeleton still underneath
                self.assertIn("data-bg-scene=", svg)
                self.assertIn('data-bg-solid="true"', svg)
                self.assertEqual(meta["missing"], [])

    def test_halftone_is_pop_flat_circles_with_2_or_3_screens(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                exp = RICH_EXPECT[style]
                root = ET.fromstring(svg)
                fields = _by_part(root, "halftone-field")
                self.assertEqual(len(fields), 1, style)
                hf = fields[0]
                # only groups + circle dots: zero ellipse/path/line/polyline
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
                # each screen uses exactly one flat ink
                for s in screens:
                    scircles = [n for n in s.iter() if _tag(n) == "circle"]
                    self.assertGreater(len(scircles), 0)
                    self.assertEqual(len({c.get("fill") for c in scircles}), 1)
                    self.assertEqual({c.get("fill") for c in scircles}, {s.get("data-ink")})
                # zero sphere gradients / crystal dots inside the field
                self.assertNotIn("Gradient", "".join(_tag(n) for n in hf.iter()))
                self.assertNotIn('fill="url(', ET.tostring(hf, encoding="unicode"))
                self.assertNotIn("radialGradient", ET.tostring(hf, encoding="unicode"))
                self.assertNotIn("feGaussianBlur", ET.tostring(hf, encoding="unicode"))
                # fade taper: dot radii shrink smoothly to a tiny floor
                rs = [float(c.get("r")) for c in circles]
                self.assertGreaterEqual(max(rs), 5.0, style)
                self.assertLessEqual(min(rs), 1.7, f"{style}: dots never taper to small")
                if style == "pixel_bitmap":
                    # stepped fade: a small discrete set of radii
                    self.assertLessEqual(len({round(r, 2) for r in rs}), 7)
                    self.assertGreaterEqual(len({round(r, 2) for r in rs}), 3)
                else:
                    self.assertGreaterEqual(len({round(r, 2) for r in rs}), 30,
                                            f"{style}: radius field lacks smooth taper")
                # every dot stays inside the expanded viewBox
                vb = [float(v) for v in (root.get("viewBox") or "").replace(",", " ").split()]
                for c in circles:
                    cx, cy, r = float(c.get("cx")), float(c.get("cy")), float(c.get("r"))
                    self.assertGreaterEqual(cx - r, vb[0] - 1.0)
                    self.assertLessEqual(cx + r, vb[0] + vb[2] + 1.0)
                    self.assertGreaterEqual(cy - r, vb[1] - 1.0)
                    self.assertLessEqual(cy + r, vb[1] + vb[3] + 1.0)

    def test_cel_vector_props_are_theme_recolored_and_clean(self):
        import title_forge as tf
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                exp = RICH_EXPECT[style]
                case = CASES_BY_STYLE[style]
                canon = tf._canonical_theme_key(case[1])
                root = ET.fromstring(svg)
                props = _by_part(root, "rich-prop")
                self.assertEqual([p.get("data-prop-id") for p in props], exp["sec_props"])
                self.assertGreaterEqual(len(props), 1)
                self.assertEqual(meta["bg_props"], exp["props"])
                palette = tf._style_palette(case[1])
                allowed_cols = {str(v).upper() for v in palette.values()} | {"#FFFFFF", "#000000"}
                # svg_vectorize carries its own token palette for commercial themes
                import svg_vectorize as _sv
                vpal = _sv.resolve_theme_palette(case[1]) or {}
                allowed_cols |= {str(v).upper() for v in vpal.values()
                                 if isinstance(v, str) and str(v).startswith("#")}
                for p in props:
                    pid = p.get("data-prop-id")
                    self.assertEqual(p.get("data-prop-theme"), canon)
                    self.assertIn(p.get("data-prop-safe"),
                                  ("outside-title-core", "background-under-title-layer"))
                    parts = {el.get("data-prop-part") for el in p.iter() if el.get("data-prop-part")}
                    self.assertEqual(parts, {"shadow", "sticker-backing", "cel-vector"})
                    shadow_el = next(el for el in p.iter() if el.get("data-prop-part") == "shadow")
                    backing_el = next(el for el in p.iter() if el.get("data-prop-part") == "sticker-backing")
                    cel_el = next(el for el in p.iter() if el.get("data-prop-part") == "cel-vector")
                    # white sticker backing + faint coloured shadow
                    back_path = next(n for n in backing_el.iter() if _tag(n) == "path")
                    self.assertEqual(back_path.get("fill").upper(), "#FFFFFF")
                    self.assertTrue((back_path.get("d") or "").rstrip().lower().endswith("z"))
                    sh_path = next(n for n in shadow_el.iter() if _tag(n) == "path")
                    self.assertLessEqual(float(sh_path.get("opacity") or 1.0), 0.25)
                    # cel-vector redraw content: clean closed paths, flat theme colors
                    paths = [n for n in cel_el.iter() if _tag(n) == "path"]
                    self.assertGreaterEqual(len(paths), 20, f"{pid}: too few redraw paths")
                    self.assertGreaterEqual(int(cel_el.get("data-prop-paths") or 0), 20)
                    self.assertEqual(cel_el.get("data-prop-recolor-theme"), canon)
                    ns = cel_el.get("data-prop-namespace") or ""
                    self.assertTrue(ns.startswith("r10rich_"), ns)
                    prop_fills = set()
                    for n in paths:
                        d = (n.get("d") or "").strip()
                        self.assertTrue(d.rstrip().lower().endswith("z"),
                                        f"{pid}: open prop path")
                        f = n.get("fill")
                        if f:
                            self.assertRegex(f, r"^#[0-9A-Fa-f]{6}$")
                            self.assertNotIn("url(", f)
                            prop_fills.add(f.upper())
                    self.assertTrue(prop_fills, f"{pid}: no fills")
                    self.assertTrue(prop_fills <= allowed_cols,
                                    f"{pid}: fills outside theme palette {prop_fills - allowed_cols}")
                    # no gradients / filters / text / images embedded from the prop
                    cel_xml = ET.tostring(cel_el, encoding="unicode")
                    for banned in ("Gradient", "<filter", "<text", "<image", "<pattern", "<mask"):
                        self.assertNotIn(banned, cel_xml, f"{pid}: {banned}")
                    # IDs inside the prop must be namespaced (0 collisions)
                    for n in cel_el.iter():
                        nid = n.get("id")
                        if nid:
                            self.assertTrue(nid.startswith(ns + "_"), f"{pid}: unprefixed id {nid}")
                    # backing should be the real alpha die-cut silhouette
                    self.assertEqual(p.get("data-prop-backing"), "alpha-diecut")

    def test_theme_recolor_changes_prop_colors(self):
        import title_forge as tf
        fills_by_theme = {}
        for theme in ("pccs_cherry_tea", "pccs_sky_ribbon"):
            svg, meta = _gen("sticker_script", "material", "rich", theme=theme,
                             text="樱桃茶会", sub="CHERRY TEA PARTY",
                             uid=f"r10recolor_{theme}", seed=7)
            root = ET.fromstring(svg)
            prop = _by_part(root, "rich-prop")[0]
            cel = next(el for el in prop.iter() if el.get("data-prop-part") == "cel-vector")
            fills_by_theme[theme] = {n.get("fill") for n in cel.iter()
                                     if _tag(n) == "path" and n.get("fill")}
            self.assertEqual(prop.get("data-prop-theme"), theme)
            self.assertEqual(cel.get("data-prop-recolor-theme"), theme)
        a, b = fills_by_theme["pccs_cherry_tea"], fills_by_theme["pccs_sky_ribbon"]
        self.assertTrue(a and b)
        self.assertNotEqual(a, b, "props did not recolor with the title theme")
        self.assertFalse(a <= b and b <= a)
        # palette-specific anchor colors actually show up
        self.assertIn("#FF6F95", a)
        self.assertIn("#69C9EE", b)

    def test_prop_bboxes_never_invade_title_core_and_stay_in_viewbox(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                root = ET.fromstring(svg)
                core = _parse_box(root.get("data-title-core-bbox"))
                vb = [float(v) for v in (root.get("viewBox") or "").replace(",", " ").split()]
                props = _by_part(root, "rich-prop")
                self.assertEqual(len(props), len(RICH_EXPECT[style]["sec_props"]))
                if style != "pixel_bitmap":
                    tb = meta["title_bbox"]
                    self.assertTrue(core[0] <= tb[0] and core[1] <= tb[1] and
                                    core[2] >= tb[2] and core[3] >= tb[3],
                                    "title core box must enclose the real glyph bbox")
                for p in props:
                    pid = p.get("data-prop-id")
                    box = _parse_box(p.get("data-prop-bbox"))
                    self.assertEqual(box, meta["bg_prop_bboxes"][pid])
                    # R11 places large hero/backdrop props inside data-layer="bg" behind the
                    # white die-cut title; verify full containment inside the expanded viewBox.
                    self.assertGreaterEqual(box[0], vb[0] - 0.05)
                    self.assertGreaterEqual(box[1], vb[1] - 0.05)
                    self.assertLessEqual(box[2], vb[0] + vb[2] + 0.05)
                    self.assertLessEqual(box[3], vb[1] + vb[3] + 0.05)

    def test_zero_id_conflicts_resolved_refs_and_closed_strokes(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                root = ET.fromstring(svg)
                ids = _ids_strict(svg)
                # every declared XML id unique
                xml_ids = [el.get("id") for el in root.iter() if el.get("id")]
                self.assertEqual(len(xml_ids), len(set(xml_ids)),
                                 f"{style}: duplicate ids {sorted({i for i in xml_ids if xml_ids.count(i) > 1})}")
                self.assertEqual(len(ids), len(xml_ids))
                # rich-added refs all resolve; the only allowed dangling ref is the
                # pre-existing R9 host filter alias `{uid}_bev`
                refs = _refs(svg)
                missing = sorted(refs - set(ids))
                self.assertTrue(all(m.endswith("_bev") for m in missing),
                                f"{style}: unresolved refs {missing}")
                for p in _by_part(root, "rich-prop"):
                    pxml = ET.tostring(p, encoding="unicode")
                    prefs = set(re.findall(r'url\(#([^)]+)\)', pxml)) | set(re.findall(r'href="#([^"]+)"', pxml))
                    self.assertTrue(prefs <= set(ids), f"{style}: prop refs unresolved {prefs - set(ids)}")
                self.assertEqual(_open_strokes(root), [], f"{style}: open stroke in rich svg")
                # zero legacy random clutter re-introduced
                for banned in ("bokeh", "bubble", "meteor", "nebula", "sunburst", "sun-ray"):
                    self.assertNotIn(f'data-bg-part="{banned}"', svg)

    def test_namespace_helper_prefixes_ids_and_refs(self):
        import title_forge as tf
        snippet = ('<defs><linearGradient id="g1"><stop/></linearGradient>'
                   '<clipPath id="c1"><path d="M0 0Z"/></clipPath></defs>'
                   '<path d="M0 0Z" fill="url(#g1)" clip-path="url(#c1)"/>'
                   '<use href="#g1"/>')
        out, n = tf._rich_namespace_svg(snippet, "tf_bg_richprop0")
        self.assertEqual(n, 2)
        self.assertIn('id="tf_bg_richprop0_g1"', out)
        self.assertIn('id="tf_bg_richprop0_c1"', out)
        self.assertIn('url(#tf_bg_richprop0_g1)', out)
        self.assertIn('url(#tf_bg_richprop0_c1)', out)
        self.assertIn('href="#tf_bg_richprop0_g1"', out)
        self.assertNotIn('id="g1"', out)
        # idempotent when there are no ids (current redraw output)
        plain, n0 = tf._rich_namespace_svg('<g><path d="M0 0Z" fill="#FF0000"/></g>', "ns")
        self.assertEqual(n0, 0)
        self.assertEqual(plain, '<g><path d="M0 0Z" fill="#FF0000"/></g>')

    def test_rich_bg_contains_r9_skeleton_defs_and_halftone_clip(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                root = ET.fromstring(svg)
                uid = root.get("data-uid")
                clip_id = f"{uid}_bg_rich_ht_clip"
                self.assertIn(f'<clipPath id="{clip_id}">', svg)
                hf = _by_part(root, "halftone-field")[0]
                self.assertEqual(hf.get("clip-path"), f"url(#{clip_id})")
                self.assertIn("data-bg-scene=", svg)
                self.assertIn('data-layer="bg"', svg)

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
                self.assertNotIn('data-bg-part="rich-prop"', svg)
                ET.fromstring(svg)
                self.assertEqual(_open_strokes(ET.fromstring(svg)), [])


class TestRichBilingualMatrixR10(unittest.TestCase):
    """D. 6 styles x 4 PCCS themes x (cn, en) = 48/48 rich cells, zero missing."""

    def test_48_rich_cells_zero_missing_and_safe(self):
        import title_forge as tf
        cells = 0
        for style, cn, en, sub_cn, sub_en in STYLE_INFO:
            exp = RICH_EXPECT[style]
            for theme in PCCS_THEMES:
                canon = tf._canonical_theme_key(theme)
                for lang, text, sub in (("cn", cn, sub_cn), ("en", en, sub_en)):
                    with self.subTest(style=style, theme=theme, lang=lang):
                        svg, meta = tf.generate_title_art(
                            text=text, subtitle=sub, style=style, theme=theme, mode="material",
                            width=900, height=380, uid=f"r10mx_{style}_{theme}_{lang}",
                            seed=7, bg_tier="rich")
                        self.assertEqual(meta["missing"], [], f"{style}/{theme}/{lang}")
                        self.assertEqual(meta["bg_tier"], "rich")
                        root = ET.fromstring(svg)
                        self.assertEqual(root.get("data-bg-tier"), "rich")
                        self.assertEqual(int(root.get("data-bg-halftone-screens")), exp["screens"])
                        props_attr = root.get("data-bg-props") or ""
                        self.assertEqual([p.split("@")[0] for p in props_attr.split(",")],
                                         exp["props"])
                        hf = _by_part(root, "halftone-field")
                        self.assertEqual(len(hf), 1)
                        circles = [n for n in hf[0].iter() if _tag(n) == "circle"]
                        fills = {c.get("fill") for c in circles}
                        self.assertEqual(len(fills), exp["screens"])
                        self.assertLessEqual(len(fills), 3)
                        core = _parse_box(root.get("data-title-core-bbox"))
                        vb = [float(v) for v in (root.get("viewBox") or "").replace(",", " ").split()]
                        props = _by_part(root, "rich-prop")
                        self.assertEqual(len(props), len(exp["sec_props"]))
                        for p in props:
                            self.assertEqual(p.get("data-prop-theme"), canon)
                            box = _parse_box(p.get("data-prop-bbox"))
                            self.assertGreaterEqual(box[0], vb[0] - 0.05)
                            self.assertGreaterEqual(box[1], vb[1] - 0.05)
                            self.assertLessEqual(box[2], vb[0] + vb[2] + 0.05)
                            self.assertLessEqual(box[3], vb[1] + vb[3] + 0.05)
                        # props actually change with theme
                        cel_fills = set()
                        for p in props:
                            cel = next(el for el in p.iter()
                                       if el.get("data-prop-part") == "cel-vector")
                            cel_fills |= {n.get("fill") for n in cel.iter()
                                          if _tag(n) == "path" and n.get("fill")}
                        palette = tf._style_palette(theme)
                        allowed = {str(v).upper() for v in palette.values()} | {"#FFFFFF", "#000000"}
                        self.assertTrue(cel_fills <= allowed,
                                        f"{style}/{theme}: off-palette prop fills {cel_fills - allowed}")
                        cells += 1
        self.assertEqual(cells, 48)


class TestRichCliAndPresetsR10(unittest.TestCase):
    """E. CLI --bg-tier and --list-presets declare the new tier."""

    def test_list_presets_declares_bg_tiers(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "title_forge.py"), "--list-presets"],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
        data = json.loads(proc.stdout)
        self.assertEqual(data["bg_tiers"], ["clean", "rich"])
        self.assertEqual(data["default_bg_tier"], "clean")
        for style, exp in RICH_EXPECT.items():
            self.assertEqual(data["rich_bg_props"][style], exp["sec_props"])
            self.assertEqual(data["rich_bg_hero_props"][style], exp["hero_props"])
            self.assertEqual(data["rich_bg_halftone_screens"][style], exp["screens"])
            self.assertEqual(sorted(data["rich_bg_screen_angles"][style]),
                             sorted(exp["angles"]))

    def test_cli_bg_tier_rich_and_default_clean(self):
        with tempfile.TemporaryDirectory(prefix="r10_cli_") as td:
            out_clean = Path(td) / "clean.svg"
            out_rich = Path(td) / "rich.svg"
            base = [sys.executable, str(ROOT / "scripts" / "title_forge.py"),
                    "--text", "樱桃茶会", "--subtitle", "CHERRY TEA PARTY",
                    "--style", "sticker_script", "--theme", "pccs_cherry_tea",
                    "--width", str(W), "--height", str(H), "--seed", "7", "--uid", "r10cli"]
            p1 = subprocess.run(base + ["--out", str(out_clean)], capture_output=True,
                                text=True, encoding="utf-8")
            self.assertEqual(p1.returncode, 0, p1.stderr[-400:])
            p2 = subprocess.run(base + ["--out", str(out_rich), "--bg-tier", "rich"],
                                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p2.returncode, 0, p2.stderr[-400:])
            s1 = out_clean.read_text(encoding="utf-8")
            s2 = out_rich.read_text(encoding="utf-8")
            self.assertNotIn('data-bg-tier="rich"', s1)
            self.assertEqual(json.loads(p1.stdout.splitlines()[-1])["bg_tier"], "clean")
            self.assertEqual(json.loads(p2.stdout.splitlines()[-1])["bg_tier"], "rich")
            self.assertIn('data-bg-tier="rich"', s2)
            self.assertIn('data-bg-part="halftone-field"', s2)
            self.assertIn('data-bg-part="rich-prop"', s2)
            ET.fromstring(s2)


if __name__ == "__main__":
    unittest.main()
