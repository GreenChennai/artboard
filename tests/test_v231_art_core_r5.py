#!/usr/bin/env python3
"""Artboard V2.3.1 ART-CORE-R5 verification suite.

Covers:
  - title_forge v6 pixel_bitmap: ink-box sampling, grid_h 24/30, threshold 150,
    no closing / no pinhole fill, real counters (O/P/星/日) preserved, outer-only
    under-layer rings, inner pixel highlight blocks
  - restrained foreground: visible occluder & round LIMITED badge removed
    (zero-visual compat groups), default stamp="" renders nothing, opt-in
    --stamp draws a micro diamond stamp, sparkles anchored to real glyph bbox
  - vectorised integrated subtitles (glyph paths per style, no UI pill boxes,
    empty subtitle emits nothing)
  - flowing_ribbon v6: perspective width, twist pinch ratio 28-42%, two face
    flips (front -> back -> front), no slash folds, layer compat
  - self-hue small-decoration strokes (<=0.8px, opacity <=0.55, same-hue darken)
  - motif_cluster three depth layers + shared top-left 135deg light
  - R5 reference docs incl. pin-badge anti-eccentricity printing red line
"""
from __future__ import annotations

import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

TITLE_CASES = [
    ("sticker_script", "pccs_cherry_tea", "樱桃茶会", "CHERRY TEA PARTY"),
    ("bubble_candy", "pccs_peach_mint", "星杖魔法", "STAR RUSH · MAGIC WAND"),
    ("block_checker", "pccs_cherry_tea", "双星夜航", "TWIN ORBIT · NIGHT VOYAGE"),
    ("chrome_sport", "pccs_sky_ribbon", "晴空结绳", "SKY RIBBON · AIRY BLUE"),
    ("retro_extrude", "retro_america", "花间来信", "SLOW BLOOM · AUTUMN MAIL"),
    ("pixel_bitmap", "pixel_arcade", "星灵派对", "COSMIC POP · STAR SPIRIT"),
]


def _tag(el) -> str:
    return el.tag.split("}")[-1]


def _hex_rgb(c: str) -> tuple:
    s = str(c).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)) if len(s) == 6 else (0, 0, 0)


def _audit_svg(svg: str) -> dict:
    root = ET.fromstring(svg)
    rep = {"open": [], "clips": 0, "blurs": [], "flat_deco": [], "deco": 0}
    for m in re.finditer(r'feGaussianBlur[^>]*stdDeviation="([0-9.]+)"', svg):
        rep["blurs"].append(float(m.group(1)))

    def walk(el, hidden=False):
        t = _tag(el)
        if t in ("defs", "clipPath", "mask", "filter"):
            hidden = True
        if t == "clipPath":
            rep["clips"] += 1
        if not hidden:
            fill = el.get("fill") or ""
            stroke = el.get("stroke") or ""
            if t == "path":
                d = (el.get("d") or "").strip()
                if stroke and stroke != "none" and d and not d.rstrip().lower().endswith("z"):
                    rep["open"].append(("path", el.get("data-part") or d[:48]))
            if t in ("line", "polyline"):
                rep["open"].append((t, el.get("stroke")))
            if el.get("data-deco"):
                rep["deco"] += 1
                if not fill.startswith("url("):
                    rep["flat_deco"].append((el.get("data-deco"), fill))
        for c in list(el):
            walk(c, hidden)

    walk(root)
    return rep


def _audit_deco_strokes(svg: str) -> list:
    """Every data-deco element: stroke-width <= 0.8, opacity <= 0.55, and if it
    has a stroke it must be a same-hue ~0.70-0.88 RGB scale of a fill gradient stop."""
    root = ET.fromstring(svg)
    grads = {}
    for el in root.iter():
        if _tag(el) in ("linearGradient", "radialGradient") and el.get("id"):
            cols = [st.get("stop-color") for st in el
                    if _tag(st) == "stop" and st.get("stop-color")]
            grads[el.get("id")] = cols
    bad = []
    for el in root.iter():
        if not el.get("data-deco"):
            continue
        stroke = el.get("stroke") or ""
        if not stroke or stroke == "none":
            continue
        try:
            sw = float(el.get("stroke-width") or 1.0)
        except ValueError:
            sw = 99.0
        sop = el.get("stroke-opacity")
        if sop is not None:
            try:
                op = float(sop)
            except ValueError:
                op = 1.0
        else:
            op = float(el.get("opacity") or 1.0)
        if sw > 0.8001:
            bad.append(("width", el.get("data-deco"), sw))
        if op > 0.5501:
            bad.append(("opacity", el.get("data-deco"), op))
        if not re.match(r"^#[0-9A-Fa-f]{6}$", stroke):
            bad.append(("nonhex", stroke))
            continue
        fill = el.get("fill") or ""
        stops = grads.get(fill[5:-1], []) if fill.startswith("url(#") else []
        if not stops:
            continue
        sr, sg, sb = _hex_rgb(stroke)

        def _match(c: str) -> bool:
            r, g, b = _hex_rgb(c)
            ratios = []
            for a, v in ((r, sr), (g, sg), (b, sb)):
                if a >= 12:
                    ratios.append(v / a)
            if not ratios:
                return False
            return (max(ratios) - min(ratios) <= 0.06) and (0.68 <= sum(ratios) / len(ratios) <= 0.88)

        if not any(_match(c) for c in stops):
            bad.append(("hue_mismatch", el.get("data-deco"), stroke, stops))
    return bad


def _subtitle_group(svg: str):
    root = ET.fromstring(svg)
    for el in root.iter():
        if el.get("data-layer") == "subtitle":
            return el
    return None


class TestPixelClarityV6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import title_forge
        cls.tf = title_forge

    def test_pixel_grid_params_and_no_hole_fill(self):
        src = (ROOT / "scripts" / "title_forge.py").read_text(encoding="utf-8")
        self.assertIn("threshold: int = 150", src)
        self.assertNotIn("px[c, r] >= 88", src)
        tf = self.tf
        ring = {(c, r) for c in range(5) for r in range(5)} - {(2, 2), (2, 3)}
        repaired = tf._repair_pixel_cells(ring, 10)
        self.assertNotIn((2, 2), repaired, "2-cell counter must NOT be filled")
        self.assertNotIn((2, 3), repaired, "2-cell counter must NOT be filled")
        fixed = tf._repair_pixel_cells({(2, 2), (3, 3), (5, 5)}, 12)
        self.assertTrue(((2, 3) in fixed) or ((3, 2) in fixed), "diagonal bridge still works")
        self.assertEqual(len(fixed & {(5, 5)}), 0, "isolated speck dropped")

    def test_pixel_samples_preserve_counters(self):
        tf = self.tf
        for slug, ch, gh in (("english-luckiest-guy", "O", 24), ("english-luckiest-guy", "P", 24),
                             ("english-luckiest-guy", "D", 24), ("zcool-kuaile", "星", 30),
                             ("zcool-kuaile", "日", 30), ("zcool-kuaile", "田", 30)):
            with self.subTest(font=slug, ch=ch):
                h = tf._get_font(slug)
                cells, cols, rows = tf._pixel_grid(ch, h["path"], gh)
                self.assertGreaterEqual(len(cells), 80, f"{ch} too sparse")
                solid, holes = tf._pixel_solid_holes(cells, cols, rows)
                self.assertGreaterEqual(len(holes), 1, f"{slug}/{ch} counter was lost")
                self.assertTrue(holes < solid)

    def test_pixel_titles_high_clarity_and_svg_fields(self):
        tf = self.tf
        svg, meta = tf.generate_title_art(
            text="Cosmic Pop", subtitle="星灵派对 · PIXEL HEART", style="pixel_bitmap",
            theme="pixel_arcade", mode="material", width=1040, height=470, uid="r5px_en", seed=7)
        self.assertEqual(meta["missing"], [])
        self.assertGreaterEqual(meta["pixel_grid_h"], 24)
        self.assertEqual(meta["pixel_threshold"], 150)
        self.assertIn(f'data-pixel-grid-h="{meta["pixel_grid_h"]}"', svg)
        self.assertIn('data-pixel-threshold="150"', svg)
        m = re.search(r'data-pixel-holes="(\d+)"', svg)
        self.assertIsNotNone(m, "pixel fill must report real counter cells")
        self.assertGreater(int(m.group(1)), 20)
        self.assertIn('data-highlight="pixel-inner-blocks"', svg)
        self.assertIn('data-highlight="pixel-top-blocks"', svg)
        self.assertIn('data-pixel-solid="outer-only"', svg)
        self.assertEqual(_audit_svg(svg)["open"], [])
        svg_cn, meta_cn = tf.generate_title_art(
            text="星灵派对", subtitle="COSMIC POP · STAR SPIRIT", style="pixel_bitmap",
            theme="pixel_arcade", mode="material", width=1040, height=470, uid="r5px_cn", seed=7)
        self.assertEqual(meta_cn["missing"], [])
        self.assertGreaterEqual(meta_cn["pixel_grid_h"], 30)
        self.assertIn(f'data-pixel-grid-h="{meta_cn["pixel_grid_h"]}"', svg_cn)
        m_cn = re.search(r'data-pixel-holes="(\d+)"', svg_cn)
        self.assertIsNotNone(m_cn)
        self.assertGreater(int(m_cn.group(1)), 20)
        self.assertEqual(_audit_svg(svg_cn)["open"], [])


class TestRestrainedForegroundV6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import title_forge
        cls.tf = title_forge

    def test_default_has_no_visible_occluder_or_limited_ball(self):
        tf = self.tf
        for style, theme, text, sub in TITLE_CASES:
            for mode in ("material", "outline"):
                with self.subTest(style=style, mode=mode):
                    svg, meta = tf.generate_title_art(
                        text=text, subtitle=sub, style=style, theme=theme, mode=mode,
                        width=1040, height=470, uid=f"r5fg_{style}_{mode}", seed=7)
                    self.assertEqual(meta["missing"], [])
                    self.assertEqual(meta.get("stamp", ""), "")
                    self.assertIn('data-occluder="removed"', svg)
                    self.assertIn('data-v6="removed"', svg)
                    self.assertRegex(svg, r'<g[^>]*data-layer-part="occluder"[^>]*></g>')
                    self.assertRegex(svg, r'<g[^>]*data-layer-part="badge"[^>]*data-v6="removed"[^>]*></g>')
                    self.assertNotIn(">LIMITED<", svg)
                    self.assertNotRegex(svg, r"<text[^>]*>[^<]*LIMITED")
                    self.assertNotRegex(svg, r'data-deco="star"[^>]*stroke-width="(1\.[5-9]|[2-9])')
                    if mode == "material":
                        rep = _audit_svg(svg)
                        self.assertEqual(rep["open"], [])
                        self.assertEqual(rep["flat_deco"], [])
                        self.assertEqual(_audit_deco_strokes(svg), [], style)

    def test_micro_stamp_opt_in(self):
        tf = self.tf
        svg, meta = tf.generate_title_art(
            text="樱桃茶会", subtitle="CHERRY TEA PARTY", style="sticker_script",
            theme="pccs_cherry_tea", width=1040, height=470, uid="r5stamp", seed=7,
            stamp="LIMITED")
        self.assertEqual(meta.get("stamp"), "LIMITED")
        self.assertIn('data-v6="micro-stamp"', svg)
        self.assertIn('data-stamp="LIMITED"', svg)
        self.assertIn('<text x=', svg)
        self.assertRegex(svg, r'<text[^>]*>LIMITED</text>')
        self.assertNotRegex(svg, r'<circle[^>]*r="(4[0-9]|5[0-9]|6[0-9])')
        self.assertNotIn('data-layer-part="badge" data-v6="removed"', svg)
        rep = _audit_svg(svg)
        self.assertEqual(rep["open"], [])
        self.assertEqual(rep["flat_deco"], [])


class TestSubtitleV6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import title_forge
        cls.tf = title_forge

    def test_subtitle_vector_and_no_pill_box(self):
        tf = self.tf
        for style, theme, text, sub in TITLE_CASES:
            with self.subTest(style=style):
                svg, meta = tf.generate_title_art(
                    text=text, subtitle=sub, style=style, theme=theme, mode="material",
                    width=1040, height=470, uid=f"r5sub_{style}", seed=7)
                grp = _subtitle_group(svg)
                self.assertIsNotNone(grp, f"{style} missing subtitle group")
                self.assertEqual(grp.get("data-subtitle"), sub)
                self.assertEqual(grp.get("data-subtitle-style"), f"{style}-v6")
                want = "pixel-grid" if style == "pixel_bitmap" else "glyph-paths"
                self.assertEqual(grp.get("data-subtitle-vector"), want)
                tags = [_tag(c) for c in grp.iter()]
                rx_rects = [c for c in grp.iter() if _tag(c) == "rect" and c.get("rx")]
                if style in ("sticker_script", "bubble_candy", "chrome_sport"):
                    self.assertNotIn("rect", tags, f"{style} subtitle must not use a box")
                elif style == "pixel_bitmap":
                    self.assertEqual(rx_rects, [], "pixel subtitle must be frameless (no rx box)")
                else:
                    self.assertIn("polygon", tags)
                    self.assertEqual(rx_rects, [], f"{style} subtitle must not use a pill rect")
                if want == "glyph-paths":
                    paths = [c for c in grp.iter() if _tag(c) == "path"]
                    self.assertGreaterEqual(len(paths), 5, f"{style} subtitle not vector glyphs")
                    self.assertTrue(all((p.get("d") or "").strip().lower().endswith("z") for p in paths))

    def test_empty_subtitle_compact(self):
        tf = self.tf
        svg, _ = tf.generate_title_art(
            text="樱桃茶会", subtitle="", style="sticker_script", theme="pccs_cherry_tea",
            width=1040, height=470, uid="r5empty", seed=7)
        self.assertNotIn('data-layer="subtitle"', svg)
        svg2, _ = tf.generate_title_art(
            text="星灵派对", subtitle="", style="pixel_bitmap", theme="pixel_arcade",
            width=1040, height=470, uid="r5empty2", seed=7)
        self.assertNotIn('data-layer="subtitle"', svg2)


class TestRibbonV6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import vector_ornaments
        cls.vo = vector_ornaments

    def test_width_profile_perspective_and_twist_pinch(self):
        vo = self.vo
        twists = [0.42, 0.72]
        w_at = lambda t: vo._ribbon_wscale_at(t, twists)
        max_w = max(w_at(k / 400.0) for k in range(401))
        twist_vals = [w_at(t) for t in twists]
        ratios = [v / max_w for v in twist_vals]
        for r in ratios:
            self.assertGreaterEqual(r, 0.28, f"twist pinch ratio {r} too wide")
            self.assertLessEqual(r, 0.42, f"twist pinch ratio {r} too narrow")
        self.assertGreater(max_w, 1.04, "perspective must grow toward near end")
        self.assertGreater(w_at(0.57), w_at(0.27), "mid-span width grows with perspective")
        self.assertLess(w_at(0.42), 0.42)
        self.assertGreater(w_at(0.57), 0.85)
        self.assertLess(w_at(0.72), 0.45)

    def test_ribbon_structure_faces_audit(self):
        vo = self.vo
        svg = vo.generate_ornament_svg("flowing_ribbon", "pccs_cherry_tea",
                                       width=960, height=500, uid="r5r", layer="both")
        rep = _audit_svg(svg)
        self.assertEqual(rep["open"], [])
        self.assertGreaterEqual(rep["clips"], 5)
        for token in ('data-ribbon-style="frenet-normal-offset"',
                      'data-ribbon-craft="v6-3d-twist-perspective"',
                      'data-face-flips="2"', 'data-width-profile="perspective-0.80-1.10_twist-pinch-0.34"',
                      'data-ribbon-face="front"', 'data-ribbon-face="back"',
                      'data-ribbon-span="front0"', 'data-ribbon-span="back1"',
                      'data-ribbon-span="front2"',
                      'filter="url(#r5r_rs_shadow)"', 'filter="url(#r5r_rs_soft)"',
                      'data-part="bow"', "gradientUnits=\"userSpaceOnUse\""):
            self.assertIn(token, svg, "ribbon missing " + token)
        self.assertNotIn("stroke-linecap", svg)
        self.assertNotIn("stroke-dasharray", svg)
        self.assertEqual(rep["flat_deco"], [])
        self.assertGreaterEqual(len([b for b in rep["blurs"] if 3.0 <= b <= 8.0]), 4)
        # layer compat: back-only / front-only isolates
        back = vo.generate_ornament_svg("flowing_ribbon", "pccs_cherry_tea",
                                        width=960, height=500, uid="r5rb", layer="back")
        front = vo.generate_ornament_svg("flowing_ribbon", "pccs_cherry_tea",
                                         width=960, height=500, uid="r5rf", layer="front")
        self.assertIn('id="r5rb_back_layer"', back)
        self.assertNotIn("front_layer", back)
        self.assertIn('id="r5rf_front_layer"', front)
        self.assertNotIn("back_layer", front)
        self.assertIn('data-ribbon-face="front"', back)
        self.assertIn('data-ribbon-face="back"', front)
        # both: back_layer (front0 + front2) before front_layer (back1) in DOM
        b_start, f_start = svg.index('id="r5r_back_layer"'), svg.index('id="r5r_front_layer"')
        self.assertLess(b_start, f_start)
        back_blob, front_blob = svg[b_start:f_start], svg[f_start:]
        self.assertIn('data-ribbon-span="front0"', back_blob)
        self.assertIn('data-ribbon-span="front2"', back_blob)
        self.assertNotIn('data-ribbon-span="back1"', back_blob)
        self.assertIn('data-ribbon-span="back1"', front_blob)
        self.assertNotIn('data-ribbon-span="front0"', front_blob)
        self.assertNotIn('data-ribbon-span="front2"', front_blob)
        self.assertLess(svg.index('data-ribbon-span="front0"'), svg.index('data-ribbon-span="front2"'))
        self.assertLess(back.index('data-ribbon-span="front0"'), back.index('data-ribbon-span="front2"'))


class TestDecoStrokesAndClusterV6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import title_forge
        import vector_ornaments
        cls.tf = title_forge
        cls.vo = vector_ornaments

    def test_same_hue_darken_helper(self):
        vo = self.vo
        for c in ("#FF6B9D", "#79D2F2", "#FFD585", "#B8E8A0", "#E8315B"):
            d = vo._darken_same_hue(c, 0.22)
            r0, g0, b0 = _hex_rgb(c)
            r1, g1, b1 = _hex_rgb(d)
            for a, b in ((r0, r1), (g0, g1), (b0, b1)):
                if a >= 12:
                    self.assertAlmostEqual(b / a, 0.78, delta=0.03)

    def test_no_cross_hue_deco_strokes_in_ornaments(self):
        vo = self.vo
        cases = [
            ("silk_bow_svg", "pccs_cherry_tea", dict(width=900, height=620, variant="pleated", label="ATELIER")),
            ("silk_bow_svg", "pccs_astral_violet", dict(width=900, height=620, variant="pleated")),
            ("star_orbit_ring", "pccs_astral_violet", dict(width=960, height=540, variant="dual", label="TWIN")),
            ("star_orbit_ring", "pccs_sky_ribbon", dict(width=960, height=540, variant="single")),
            ("lace_scallop_frame", "pccs_cherry_tea", dict(width=960, height=520, variant="lace")),
            ("lace_scallop_frame", "pccs_peach_mint", dict(width=960, height=520, variant="stamp")),
            ("sparkle_cluster", "pccs_peach_mint", dict(width=900, height=500)),
            ("diamond_crest", "pccs_astral_violet", dict(width=900, height=500)),
            ("halftone_fade", "pccs_astral_violet", dict(width=900, height=500, variant="stars", density=0.7)),
            ("flowing_ribbon", "pccs_cherry_tea", dict(width=960, height=500, layer="both")),
        ]
        for kind, theme, kw in cases:
            with self.subTest(kind=kind, theme=theme):
                svg = vo.generate_ornament_svg(kind, theme, uid=f"r5d_{kind}", **kw)
                self.assertEqual(_audit_deco_strokes(svg), [], f"{kind}/{theme} deco stroke violation")
                rep = _audit_svg(svg)
                self.assertEqual(rep["open"], [], kind)
                self.assertEqual(rep["flat_deco"], [], kind)

    def test_no_cross_hue_deco_strokes_in_titles(self):
        tf = self.tf
        for style, theme, text, sub in TITLE_CASES:
            with self.subTest(style=style):
                svg, _ = tf.generate_title_art(
                    text=text, subtitle=sub, style=style, theme=theme, mode="material",
                    width=1040, height=470, uid=f"r5dt_{style}", seed=7)
                self.assertEqual(_audit_deco_strokes(svg), [], f"{style} title deco stroke")

    def test_motif_cluster_three_depth_layers(self):
        vo = self.vo
        svg = vo.generate_ornament_svg("motif_cluster", "pccs_cherry_tea", width=960, height=520,
                                       variant="cherry_tea", seed=11, count=10, uid="r5mc")
        self.assertIn('data-ornament="motif_cluster"', svg)
        self.assertIn('data-craft="v6-air-perspective"', svg)
        self.assertIn('data-light-direction="top-left-135deg"', svg)
        self.assertIn('data-depth-layers="background,midground,foreground"', svg)
        for depth in ("background", "midground", "foreground"):
            self.assertIn(f'data-depth="{depth}"', svg, depth)
            self.assertIn(f'data-depth-layer="{depth}"', svg, depth)
        self.assertLess(svg.index('data-depth-layer="background"'), svg.index('data-depth-layer="midground"'))
        self.assertLess(svg.index('data-depth-layer="midground"'), svg.index('data-depth-layer="foreground"'))
        self.assertIn("_depth_soft", svg)
        self.assertIn('filter="url(#r5mc_depth_shadow)"', svg)
        self.assertIn('data-ab-id="r5mc_ambient_light"', svg)
        self.assertIn('data-ab-id="r5mc_global_shade"', svg)
        # background motif carries soft-focus wrapper, foreground carries contact shadow
        bg_block = svg[svg.index('data-depth-layer="background"'):svg.index('data-depth-layer="midground"')]
        fg_block = svg[svg.index('data-depth-layer="foreground"'):]
        self.assertIn('filter="url(#r5mc_depth_soft)"', bg_block)
        self.assertIn('filter="url(#r5mc_depth_shadow)"', fg_block)
        self.assertIn('opacity="0.80"', bg_block)


class TestReferenceDocsR5(unittest.TestCase):
    def test_design_system_r5_sections(self):
        doc = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        for needle in ("R5 权威口径", "ART-CORE-R5", "HIGH-CLARITY", "grid_h=24", "grid_h=30",
                       "threshold=150", "fg_occluder", "micro-stamp", "data-subtitle-vector",
                       "v6-3d-twist-perspective", "28%–42%", "同色相微深 18%–25%",
                       "top-left-135deg", "data-depth", "马口铁吧唧", "防偏心",
                       "±1.5–2.5mm", "3–5mm 出血", "同心圆", "满出血无边界氛围底",
                       "破框", "非对称", "title_v6_showcase.jpg", "svg_craft_v6_showcase.jpg",
                       "_darken_same_hue", "cell + 0.6"):
            self.assertIn(needle, doc, "design system R5 missing %s" % needle)

    def test_color_system_print_redline(self):
        doc = (ROOT / "references" / "acg-color-system.md").read_text(encoding="utf-8")
        for needle in ("ART-CORE-R5", "马口铁吧唧", "防偏心", "±1.5–2.5mm", "3–5mm 出血",
                       "同心圆", "满出血无边界氛围底", "破框", "非对称", "出血",
                       "_darken_same_hue", "同色相微深 18%–25%"):
            self.assertIn(needle, doc, "acg-color-system R5 missing %s" % needle)


if __name__ == "__main__":
    unittest.main()
