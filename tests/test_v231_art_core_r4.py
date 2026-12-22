#!/usr/bin/env python3
"""Artboard V2.3.1 ART-CORE-R4 verification suite.

Covers:
  - title_forge v5: counter-preserving embolden (holes >= 90% retained, only
    thin script emboldened 0.024-0.028em), ink-targeted word spacing 0.18-0.28em,
    seamless pixel_bitmap (closing repair, unified clipPath, stepped gradient,
    cell + 0.6 overlap, 2-col word gap)
  - vector_ornaments v5 + title decorations: SVG four iron laws static audit
    (zero exposed open strokes, multi-level feGaussianBlur, clip-bounded volume,
    gradient-only small decorations)
  - design-system doc R4 sections
"""
from __future__ import annotations

import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

WORD_SPACE = {
    "sticker_script": 0.22, "bubble_candy": 0.24, "chrome_sport": 0.22,
    "block_checker": 0.24, "retro_extrude": 0.24,
}

TITLE_EN = [
    ("sticker_script", "pccs_cherry_tea", "Dear Rose"),
    ("bubble_candy", "pccs_peach_mint", "Star Rush"),
    ("block_checker", "pccs_cherry_tea", "Twin Orbit"),
    ("chrome_sport", "pccs_sky_ribbon", "Sky Ribbon"),
    ("retro_extrude", "retro_america", "Slow Bloom"),
]


def _tag(el) -> str:
    return el.tag.split("}")[-1]


def _audit_svg(svg: str) -> dict:
    """Static audit: exposed open strokes, clipPaths, blur levels, flat deco."""
    root = ET.fromstring(svg)
    report = {"open": [], "clips": 0, "blurs": [], "flat_deco": [], "deco": 0}
    for m in re.finditer(r'feGaussianBlur[^>]*stdDeviation="([0-9.]+)"', svg):
        report["blurs"].append(float(m.group(1)))

    def walk(el, hidden=False):
        t = _tag(el)
        if t in ("defs", "clipPath", "mask", "filter"):
            hidden = True
        if t == "clipPath":
            report["clips"] += 1
        if not hidden:
            fill = el.get("fill") or ""
            stroke = el.get("stroke") or ""
            if t == "path":
                d = (el.get("d") or "").strip()
                if stroke and stroke != "none" and d and not d.rstrip().lower().endswith("z"):
                    report["open"].append(("path", el.get("data-part") or d[:48]))
            if t in ("line", "polyline"):
                report["open"].append((t, el.get("stroke")))
            if el.get("data-deco"):
                report["deco"] += 1
                if not fill.startswith("url("):
                    report["flat_deco"].append((el.get("data-deco"), fill))
        for c in list(el):
            walk(c, hidden)

    walk(root)
    return report


class TestTitleForgeV5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import title_forge
        cls.tf = title_forge

    def test_embolden_config_only_thin_script(self):
        emb = self.tf.STYLE_EMBOSS
        self.assertGreaterEqual(emb["sticker_script"], 0.024)
        self.assertLessEqual(emb["sticker_script"], 0.028)
        for st in ("bubble_candy", "block_checker", "chrome_sport", "retro_extrude", "pixel_bitmap"):
            self.assertGreaterEqual(emb[st], 0.0)
            self.assertLessEqual(emb[st], 0.006, st)
        self.assertNotIn("0.042", str(emb))

    def test_counter_preserving_hole_retention(self):
        tf = self.tf
        tf._BOOLEAN_MODE = "auto"
        samples = [("ma-shan-zheng", "星日口樱桃茶双星夜航"),
                   ("english-pacifico", "DearRose"),
                   ("english-luckiest-guy", "TwinOrbit"),
                   ("english-roboto-flex", "SkyRibbon"),
                   ("english-ranchers", "SlowBloom"),
                   ("english-baloo-2", "StarRush")]
        checked = 0
        for slug, chars in samples:
            h = tf._get_font(slug)
            for ch in chars:
                gl = tf._extract_glyph(h, ch)
                if gl is None or not gl.get("hole_contours"):
                    continue
                fat = tf._style_glyph(gl, h, ch, "sticker_script")
                self.assertAlmostEqual(fat.get("embolden_outer_em", 0.0), 0.026, places=4)
                self.assertEqual(fat.get("hole_area_orig"), gl.get("hole_area_orig"))
                ratio = fat.get("hole_retention", 0.0)
                self.assertGreaterEqual(ratio, 0.90, f"{slug}/{ch} hole retention {ratio}")
                self.assertGreater(fat["bbox"][2] - fat["bbox"][0], 0.0)
                checked += 1
        self.assertGreaterEqual(checked, 8, "expected >=8 counter glyphs across fonts")

    def test_hole_intersection_near_zero(self):
        """Emboldened result must not overlap the original counter regions."""
        tf = self.tf
        tf._BOOLEAN_MODE = "auto"
        import pathops
        h = tf._get_font("english-pacifico")
        for ch in ("R", "a", "e", "o"):
            gl = tf._extract_glyph(h, ch)
            fat = tf._style_glyph(gl, h, ch, "sticker_script")
            self.assertGreater(gl.get("hole_area_orig", 0.0), 0.0, ch)
            self.assertGreaterEqual(fat.get("hole_retention", 0.0), 0.99, ch)
            outers, holes = tf._split_outer_hole(gl["_popath_clean"])
            hp = tf._pathops_union_list(holes)
            inter = pathops.op(hp, fat["_popath_clean"], pathops.PathOp.INTERSECTION)
            keep = 1.0 - (float(inter.area) / float(hp.area))
            self.assertGreaterEqual(keep, 0.95, "%s hole keep %s" % (ch, keep))

    def test_word_spacing_tightened_and_measured(self):
        tf = self.tf
        self.assertGreaterEqual(tf.STYLE_WORD_SPACE_V4_REF["sticker_script"], 0.40)
        for style, theme, text in TITLE_EN:
            with self.subTest(style=style):
                svg, meta = tf.generate_title_art(
                    text=text, subtitle="V5 SPEC", style=style, theme=theme, mode="material",
                    width=1040, height=470, uid=f"r4w_{style}", seed=7)
                self.assertEqual(meta["missing"], [])
                target = WORD_SPACE[style]
                self.assertAlmostEqual(meta["word_space_em"], target, places=3)
                self.assertGreaterEqual(target, 0.20)
                self.assertLessEqual(target, 0.26)
                gaps = meta["word_gaps"]
                self.assertEqual(len(gaps), 1, gaps)
                ink = gaps[0]["ink_em"]
                self.assertIsNotNone(ink)
                self.assertGreaterEqual(ink, 0.18, f"{style} ink gap {ink}")
                self.assertLessEqual(ink, 0.28, f"{style} ink gap {ink}")
                self.assertAlmostEqual(ink, target, delta=0.02)
                old = tf.STYLE_WORD_SPACE_V4_REF[style]
                self.assertLess(target, old * 0.65, f"{style} not significantly tightened")

    def test_pixel_repair_and_seamless_structure(self):
        tf = self.tf
        broken = {(2, 2), (3, 3), (5, 5)}  # diagonal crack + isolated speck
        fixed = tf._repair_pixel_cells(broken, 12)
        self.assertIn((2, 2), fixed)
        self.assertIn((3, 3), fixed)
        self.assertTrue(((2, 3) in fixed) or ((3, 2) in fixed),
                        "diagonal 1px crack must gain a 4-connected bridge")
        # bridge makes the pair 4-connected
        frontier = {(2, 2)}
        seen = {(2, 2)}
        while frontier:
            cc, rr = frontier.pop()
            for nb in ((cc + 1, rr), (cc - 1, rr), (cc, rr + 1), (cc, rr - 1)):
                if nb in fixed and nb not in seen:
                    seen.add(nb); frontier.add(nb)
        self.assertIn((3, 3), seen, "diagonal cells should be 4-connected after repair")
        self.assertEqual(len(fixed & {(5, 5)}), 0, "isolated single-pixel speck should be dropped")
        svg, meta = tf.generate_title_art(
            text="Cosmic Pop", subtitle="STAR SPIRIT", style="pixel_bitmap", theme="pixel_arcade",
            mode="material", width=1040, height=470, uid="r4px", seed=7)
        self.assertEqual(meta["missing"], [])
        self.assertIn('data-pixel="seamless"', svg)
        self.assertIn('id="r4px_pixel_clip"', svg)
        self.assertIn('gradientUnits="userSpaceOnUse"', svg)
        self.assertIn('data-highlight="pixel-top-blocks"', svg)
        self.assertIn('fill="url(#r4px_pix_band)"', svg)
        self.assertIn("cell + 0.6", (ROOT / "scripts" / "title_forge.py").read_text(encoding="utf-8"))
        self.assertIn('"space": True, "cols": 2', (ROOT / "scripts" / "title_forge.py").read_text(encoding="utf-8"))
        # no exposed open strokes in pixel emblem either
        self.assertEqual(_audit_svg(svg)["open"], [])

    def test_title_badge_no_open_strokes_and_gradient_sparkles(self):
        tf = self.tf
        cases = [
            ("sticker_script", "pccs_cherry_tea", "樱桃茶会", "CHERRY TEA PARTY"),
            ("bubble_candy", "pccs_peach_mint", "星杖魔法", "STAR RUSH"),
            ("block_checker", "pccs_cherry_tea", "双星夜航", "TWIN ORBIT"),
            ("chrome_sport", "pccs_sky_ribbon", "晴空结绳", "SKY RIBBON"),
            ("retro_extrude", "retro_america", "花间来信", "SLOW BLOOM"),
            ("pixel_bitmap", "pixel_arcade", "星灵派对", "COSMIC POP"),
        ]
        for style, theme, text, sub in cases:
            for mode in ("material", "outline"):
                with self.subTest(style=style, mode=mode):
                    svg, meta = tf.generate_title_art(
                        text=text, subtitle=sub, style=style, theme=theme, mode=mode,
                        width=1040, height=470, uid=f"r4a_{style}_{mode}", seed=7)
                    self.assertEqual(meta["missing"], [])
                    rep = _audit_svg(svg)
                    self.assertEqual(rep["open"], [], f"{style}/{mode} exposed open strokes")
                    if mode == "material":
                        self.assertEqual(rep["flat_deco"], [], f"{style} flat deco")
                        self.assertIn('data-layer="fill"', svg)
                        # silk inner ribbon is now a closed taper band, not an open stroke
                        self.assertNotRegex(svg, r'data-layer-part="inner_ribbon"[^>]*fill="none"')


class TestSVGFourIronLawsV5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import vector_ornaments
        cls.vo = vector_ornaments

    def test_silk_bow_four_laws(self):
        for theme in ("pccs_cherry_tea", "pccs_astral_violet"):
            with self.subTest(theme=theme):
                svg = self.vo.generate_ornament_svg(
                    "silk_bow_svg", theme, width=900, height=620, uid="r4b",
                    variant="pleated", label="GEMINI ATELIER")
                rep = _audit_svg(svg)
                self.assertEqual(rep["open"], [], "exposed open stroke in silk bow")
                self.assertNotRegex(svg, r"<line[\s>/]")
                self.assertGreaterEqual(rep["clips"], 7)
                self.assertGreaterEqual(svg.count("<linearGradient"), 4)
                self.assertIn("url(#r4b_silkbow_knot)", svg)
                self.assertIn('data-bow-style="pleated-double-loop-satin"', svg)
                self.assertIn('data-bow-craft="v5-iron-laws"', svg)
                self.assertEqual(rep["flat_deco"], [], "flat decoration in silk bow")
                self.assertGreaterEqual(rep["deco"], 6)
                # iron law 2: 3-8px blur range with multiple discrete levels
                in_range = [b for b in rep["blurs"] if 3.0 <= b <= 8.0]
                self.assertGreaterEqual(len(set(round(b, 1) for b in in_range)), 3)
                self.assertTrue(all(3.0 <= b <= 8.0 for b in rep["blurs"]), rep["blurs"])
                # iron law 3: v4 floating corner triangles removed + Z hierarchy
                self.assertNotIn("M64,146 L70,162 L82,155 Z", svg)
                self.assertNotIn("L70,162", svg)
                self.assertNotIn("L170,162", svg)
                order = ["bow_shadow", "bow_tail", "bow_inner_loop", "bow_loop",
                         "bow_contact_shadow", "bow_knot", "bow_brooch"]
                pos = [svg.find('data-part="%s"' % p) for p in order]
                self.assertTrue(all(p >= 0 for p in pos), pos)
                self.assertEqual(pos, sorted(pos), "Z order wrong: %s" % pos)
                # every tail/loop sits inside a dedicated clipPath
                self.assertIn('clip-path="url(#r4b_silkbow_tail_l_clip)"', svg)
                self.assertIn('clip-path="url(#r4b_silkbow_loop_l_clip)"', svg)
                self.assertIn('clip-path="url(#r4b_silkbow_knot_clip)"', svg)

    def test_flowing_ribbon_four_laws(self):
        svg = self.vo.generate_ornament_svg("flowing_ribbon", "pccs_cherry_tea",
                                            width=960, height=500, uid="r4r", layer="both")
        rep = _audit_svg(svg)
        self.assertEqual(rep["open"], [], "exposed open stroke in ribbon")
        self.assertGreaterEqual(rep["clips"], 3)
        for token in ('filter="url(#r4r_rs_shadow)"', 'filter="url(#r4r_rs_soft)"',
                      'data-ribbon-style="frenet-normal-offset"', 'data-ribbon-face="back"',
                      'data-ribbon-face="front"', 'data-part="bow"'):
            self.assertIn(token, svg)
        self.assertNotIn("stroke-linecap", svg)
        self.assertNotIn('stroke-dasharray="7', svg)
        self.assertGreaterEqual(len([b for b in rep["blurs"] if 3.0 <= b <= 8.0]), 4)
        self.assertEqual(rep["flat_deco"], [], "flat decoration in ribbon")

    def test_star_orbit_ring_three_layer_bloom(self):
        dual = self.vo.generate_ornament_svg("star_orbit_ring", "pccs_astral_violet",
                                             width=960, height=540, uid="r4o",
                                             variant="dual", label="TWIN ORBIT")
        single = self.vo.generate_ornament_svg("star_orbit_ring", "pccs_sky_ribbon",
                                               width=960, height=540, uid="r4s",
                                               variant="single", label="LUCKY STAR")
        for name, svg in (("dual", dual), ("single", single)):
            with self.subTest(variant=name):
                rep = _audit_svg(svg)
                self.assertEqual(rep["open"], [], "exposed open stroke in orbit ring")
                self.assertGreaterEqual(rep["clips"], 1, "orbit ring needs clipPath")
                self.assertGreaterEqual(len(rep["blurs"]), 3)
                self.assertTrue(any(8.0 <= b <= 14.0 for b in rep["blurs"]), rep["blurs"])
                self.assertTrue(any(2.5 <= b <= 4.0 for b in rep["blurs"]), rep["blurs"])
                self.assertNotIn("stroke-dasharray", svg, "ring must not use broken dashes")
                self.assertGreaterEqual(svg.count('data-star="'), 6)
                self.assertIn('data-orbit-style="dual-track-glow-sparkle-cluster"', svg)
                self.assertEqual(rep["flat_deco"], [], "flat deco in orbit ring")
                self.assertGreaterEqual(rep["deco"], 8)
        self.assertIn('data-track="1"', dual)
        self.assertIn('data-track="2"', dual)
        self.assertNotIn('data-track="2"', single)
        self.assertIn("r4o_glow", dual)

    def test_lace_and_small_decor_gradients(self):
        for variant, theme in (("lace", "pccs_cherry_tea"), ("stamp", "pccs_peach_mint")):
            svg = self.vo.generate_ornament_svg("lace_scallop_frame", theme, width=960, height=520,
                                                uid="r4l", variant=variant)
            rep = _audit_svg(svg)
            self.assertEqual(rep["open"], [])
            self.assertEqual(rep["flat_deco"], [], "%s flat decoration" % variant)
            self.assertIn("<mask", svg)
            self.assertIn("stroke-dasharray", svg)
            self.assertIn("feGaussianBlur", svg)
            if variant == "lace":
                self.assertIn('data-lace-style="scallop-eyelet-stitch-rosette"', svg)
                self.assertIn("r4l_lace_inner_picot", svg)
                for i in range(4):
                    self.assertIn('data-ab-id="r4l_rosette_%d"' % i, svg)
                self.assertIn('fill="url(#r4l_lace_bandgrad)"', svg)
                self.assertGreaterEqual(rep["deco"], 12)
        for kind, kw in (("sparkle_cluster", {}), ("diamond_crest", {}),
                         ("halftone_fade", {"variant": "stars", "density": 0.7})):
            svg = self.vo.generate_ornament_svg(kind, "pccs_astral_violet", width=900, height=500,
                                                uid="r4d", **kw)
            rep = _audit_svg(svg)
            self.assertEqual(rep["open"], [], kind)
            self.assertEqual(rep["flat_deco"], [], kind)
            self.assertGreaterEqual(rep["deco"], 1, kind)


class TestReferenceDocsR4(unittest.TestCase):
    def test_doc_four_iron_laws_and_title_v5_spec(self):
        doc = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        for needle in ("R4 权威口径", "四铁律", "铁律一", "铁律二", "铁律三", "铁律四",
                       "feGaussianBlur", "stdDeviation=8–14", "stdDeviation=2.5–4",
                       "Counter-Preserving", "pathops.op", "PathOp.DIFFERENCE",
                       "_split_outer_hole", "0.026em", "0.024–0.028em", "0.042em",
                       "word_space", "0.22", "0.24", "0.18, 0.28",
                       "_repair_pixel_cells", "cell + 0.6", "space cols: 2",
                       "gradientUnits", "data-deco", "bow_knot", "bow_inner_loop",
                       "ART_CORE_R4", "title_v5_showcase.jpg", "svg_craft_v5_showcase.jpg"):
            self.assertIn(needle, doc, "design system R4 missing %s" % needle)


if __name__ == "__main__":
    unittest.main()
