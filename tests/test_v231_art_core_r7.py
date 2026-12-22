#!/usr/bin/env python3
"""Artboard V2.3.1 ART-CORE-R7 verification suite.

Covers the four R7 art-core upgrades:
  - title_forge v8 backgrounds: `_bg_mask_radial` is gone, all six narrative
    scenes render as solid full-opacity cards (`data-bg-solid="true"`), zero
    masks, outline stays monochrome line-art with zero open strokes
  - title_forge v8 3D extrusion: default `--extrude-mode smooth` builds one
    true skia-pathops sweep-union solid path (tolerance <= 0.004em, wall quads
    unioned), `--extrude-mode stepped` keeps the classic multi-offset stack
  - pixel_bitmap v8: 34-row EN / 40-row CJK grids, Bayer 8x8 ordered dither
    with a 9-step ramp, morphological-close seamless white sticker union path,
    WCAG >= 8:1 solid deep pixel subtitle with pure-white glyphs
  - vector_ornaments v8 flowing ribbon: graceful rounded hairpin S-fold
    (no X pinch, fold width >= 0.76 hw, broad width profile), air perspective
    (d=2.15, z-amp=0.36), rounded fold caps, companion pearl chains / sparkles /
    petals / glints, custom controls + layer split + 4 PCCS themes
  - R7 reference documentation keywords
"""
from __future__ import annotations

import json
import re
import subprocess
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
SCENES = {
    "sticker_script": "lace-tea-plaque",
    "bubble_candy": "candy-cloud-badge",
    "block_checker": "clean-checker-pennant",
    "chrome_sport": "sleek-wing-emblem",
    "retro_extrude": "vintage-ticket-frame",
    "pixel_bitmap": "arcade-rpg-window",
}
_CACHE = {}


def _tag(el) -> str:
    return el.tag.split("}")[-1]


def _audit_svg(svg: str) -> dict:
    root = ET.fromstring(svg)
    rep = {"open": [], "clips": 0, "blurs": [], "flat_deco": [], "deco": 0}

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
                    rep["open"].append(("path", d[:48]))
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


def _title(style: str, mode: str = "material", **kw):
    key = (style, mode, tuple(sorted(kw.items())))
    if key not in _CACHE:
        import title_forge as tf
        case = next(c for c in TITLE_CASES if c[0] == style)
        svg, meta = tf.generate_title_art(
            text=case[2], subtitle=case[3], style=style, theme=case[1], mode=mode,
            width=1040, height=470, uid=f"r7_{style}_{mode}", seed=7, **kw)
        _CACHE[key] = (svg, meta)
    return _CACHE[key]


def _ribbon(theme: str = "pccs_cherry_tea", variant: str = "s_fold", **kw):
    import vector_ornaments as vo
    uid = kw.pop("uid", f"r7rib_{theme}_{variant}")
    return vo.generate_ornament_svg("flowing_ribbon", theme, width=960, height=500,
                                    uid=uid, variant=variant, **kw)


class TestSolidNarrativeBackgroundsV8(unittest.TestCase):
    def test_no_global_bg_mask_radial_function(self):
        src = (ROOT / "scripts" / "title_forge.py").read_text(encoding="utf-8")
        self.assertNotIn("def _bg_mask_radial", src)
        self.assertNotIn("_bg_mask_radial(", src)
        self.assertIn("data-bg-solid", src)

    def test_six_scenes_are_solid_no_feather_mask(self):
        for style, scene in SCENES.items():
            with self.subTest(style=style):
                svg, meta = _title(style)
                self.assertEqual(meta["missing"], [])
                self.assertIn(f'data-bg-scene="{scene}"', svg)
                self.assertIn('data-layer="bg"', svg)
                self.assertIn('data-bg-solid="true"', svg)
                self.assertNotIn("<mask", svg, f"{style} still has a feathered mask")
                self.assertNotRegex(svg, r'mask="url\(#[^"]+_bg_[a-z]+_mask\)"')
                self.assertNotIn("_bg_soft", svg)
                self.assertEqual(_audit_svg(svg)["open"], [])

    def test_narrative_subjects_survive(self):
        # R9 structured emblem plaques (zero stray bokeh/bubbles/ellipses)
        sticker = _title("sticker_script")[0]
        self.assertEqual(sticker.count('data-bg-part="bokeh"'), 0)
        self.assertIn("_bg_vichy", sticker)
        bubble = _title("bubble_candy")[0]
        self.assertEqual(bubble.count('data-bg-part="bubble"'), 0)
        self.assertIn('data-bg-scene="candy-cloud-badge"', bubble)
        block = _title("block_checker")[0]
        self.assertIn("_bg_gingham", block)
        chrome = _title("chrome_sport")[0]
        self.assertIn('data-bg-scene="sleek-wing-emblem"', chrome)
        retro = _title("retro_extrude")[0]
        self.assertIn("_bg_ticket", retro)
        pixel = _title("pixel_bitmap")[0]
        self.assertIn('data-bg-scene="arcade-rpg-window"', pixel)

    def test_outline_stays_monochrome_and_closed(self):
        for style in SCENES:
            with self.subTest(style=style):
                svg, meta = _title(style, "outline")
                self.assertEqual(meta["mode"], "outline")
                for banned in ("Gradient", "<pattern", "<filter", "<text"):
                    self.assertNotIn(banned, svg, f"{style} outline contains {banned}")
                colors = set(re.findall(r'(?:fill|stroke)="(#[0-9A-Fa-f]{3,6})"', svg))
                self.assertTrue(colors <= {"#FFFFFF", "#111111"}, f"{style}: {colors}")
                self.assertIn('data-layer="bg"', svg)
                self.assertEqual(_audit_svg(svg)["open"], [])


class TestSmoothExtrusionV8(unittest.TestCase):
    def test_smooth_is_default_single_path_union(self):
        import title_forge as tf
        self.assertTrue(tf._pathops_available())
        svg, meta = _title("sticker_script")
        self.assertEqual(meta["extrude_mode"], "smooth")
        self.assertIn('data-extrude-mode="smooth"', svg)
        self.assertIn('data-extrude-engine="sweep-union"', svg)
        self.assertNotIn('data-extrude-engine="multi-offset"', svg)
        self.assertIn('data-extrude-solid="single-path"', svg)
        m = re.search(r'data-extrude-tolerance-em="([0-9.]+)"[^>]*data-flat-rings="(\d+)" '
                      r'data-extrude-area="([0-9.]+)"', svg)
        self.assertIsNotNone(m)
        self.assertLessEqual(float(m.group(1)), 0.004)
        self.assertGreater(int(m.group(2)), 5)
        self.assertGreater(float(m.group(3)), 0.0)
        # one solid <path> inside the extrude layer (not 6-12 stacked copies)
        layer = svg[svg.find('data-layer="extrude" data-extrude-mode="smooth"'):]
        layer = layer[:layer.find("</g>")]
        self.assertEqual(layer.count("<path"), 1)
        self.assertGreaterEqual(int(re.search(r'data-wall-quads="(\d+)"', layer).group(1)), 100)
        # smooth sticker hull is also a single sweep-union path
        self.assertIn('data-sticker="smooth-one-path"', svg)

    def test_stepped_mode_keeps_classic_multi_offset(self):
        svg, meta = _title("sticker_script", extrude_mode="stepped")
        self.assertEqual(meta["extrude_mode"], "stepped")
        self.assertIn('data-extrude-mode="stepped"', svg)
        self.assertIn('data-extrude-engine="multi-offset"', svg)
        self.assertRegex(svg, r'data-extrude-steps="\d+"')
        self.assertNotIn('data-extrude-solid="single-path"', svg)
        layer = svg[svg.find('data-layer="extrude" data-extrude-mode="stepped"'):]
        layer = layer[:layer.find("</g>")]
        self.assertGreaterEqual(layer.count("<path"), 5)

    def test_smooth_solid_metrics_and_style_coverage(self):
        import title_forge as tf
        for style, theme, text, sub in TITLE_CASES[:5]:
            with self.subTest(style=style):
                svg, meta = tf.generate_title_art(
                    text=text, subtitle=sub, style=style, theme=theme, width=1040, height=470,
                    uid=f"r7sm_{style}", seed=7)
                self.assertEqual(meta["extrude_mode"], "smooth")
                self.assertIn('data-extrude-engine="sweep-union"', svg)
                self.assertEqual(_audit_svg(svg)["open"], [])

    def test_list_presets_and_cli_stepped(self):
        p = subprocess.run([sys.executable, str(ROOT / "scripts" / "title_forge.py"), "--list-presets"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        presets = json.loads(p.stdout)
        self.assertEqual(presets["extrude_modes"], ["smooth", "stepped"])
        self.assertEqual(presets["default_extrude_mode"], "smooth")
        self.assertEqual(presets["pixel_grid_defaults"], {"en": 34, "cjk": 40})


class TestPixelHiResV8(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import title_forge as tf
        cls.tf = tf
        cls.svg_en, cls.meta_en = tf.generate_title_art(
            text="Cosmic Pop", subtitle="星灵派对 · PIXEL HEART", style="pixel_bitmap",
            theme="pixel_arcade", mode="material", width=1040, height=470, uid="r7px_en", seed=7)
        cls.svg_cn, cls.meta_cn = tf.generate_title_art(
            text="星灵派对", subtitle="COSMIC POP · STAR SPIRIT", style="pixel_bitmap",
            theme="pixel_arcade", mode="material", width=1040, height=470, uid="r7px_cn", seed=7)

    def test_grid_34_en_40_cjk_and_bayer8_meta(self):
        self.assertEqual(self.meta_en["missing"], [])
        self.assertEqual(self.meta_cn["missing"], [])
        self.assertEqual(self.meta_en["pixel_grid_h"], 34)
        self.assertEqual(self.meta_cn["pixel_grid_h"], 40)
        self.assertEqual(self.meta_en["pixel_dither"], "bayer-8x8")
        self.assertEqual(self.meta_en["pixel_ramp"], 9)
        self.assertEqual(self.meta_en["engine_version"], "v8")
        self.assertEqual(self.meta_en["extrude_mode"], "pixel-stepped")
        for svg, grid in ((self.svg_en, 34), (self.svg_cn, 40)):
            self.assertIn(f'data-pixel-grid-h="{grid}"', svg)
            self.assertIn('data-pixel-dither="bayer-8x8"', svg)
            self.assertIn('data-dither="bayer-8x8"', svg)
            self.assertIn('data-pixel-ramp="9"', svg)
            self.assertIn('data-pixel="seamless"', svg)
            self.assertEqual(_audit_svg(svg)["open"], [])

    def test_holes_preserved_and_dither_mixes_ramp(self):
        for svg in (self.svg_en, self.svg_cn):
            m = re.search(r'data-pixel-holes="(\d+)"', svg)
            self.assertIsNotNone(m)
            self.assertGreater(int(m.group(1)), 20)
        i = self.svg_cn.find('data-highlight="pixel-dither"')
        self.assertGreater(i, 0)
        block = self.svg_cn[i:self.svg_cn.find("</g>", i)]
        fills = re.findall(r'fill="(#[0-9A-Fa-f]{6})"', block)
        self.assertGreaterEqual(len(set(fills)), 6)
        # each quantised ramp colour is emitted as one merged run-path
        self.assertGreaterEqual(len(fills), 8)
        self.assertGreaterEqual(block.count("<path "), 8)

    def test_seamless_white_sticker_single_union_path(self):
        for svg in (self.svg_en, self.svg_cn):
            self.assertIn('data-layer="sticker" data-sticker="seamless-morph-union"', svg)
            self.assertIn('data-morph-close="1"', svg)
            self.assertIn('data-morph-dilate="2"', svg)
            i = svg.find('data-sticker="seamless-morph-union"')
            seg = svg[i:svg.find("</g>", i)]
            self.assertEqual(seg.count("<path"), 1)
            self.assertNotIn("<rect", seg, "sticker must be one continuous vector path, not per-cell rects")
            m = re.search(r'data-sticker-cells="(\d+)"', seg)
            self.assertIsNotNone(m)
            self.assertGreater(int(m.group(1)), 200)

    def test_high_contrast_solid_pixel_subtitle(self):
        for svg, sub in ((self.svg_en, "星灵派对 · PIXEL HEART"),
                         (self.svg_cn, "COSMIC POP · STAR SPIRIT")):
            m = re.search(r'data-subtitle-contrast="([0-9.]+)"', svg)
            self.assertIsNotNone(m, "pixel subtitle contrast attribute missing")
            self.assertGreaterEqual(float(m.group(1)), 8.0)
            self.assertIn('data-subtitle-bar="solid"', svg)
            self.assertIn('data-subtitle-version="v8"', svg)
            self.assertIn('data-subtitle-text-color="#FFFFFF"', svg)
            self.assertIn('data-subtitle-glyphs="pure-white-pixel"', svg)
            self.assertIn(f'data-subtitle="{sub}"', svg)

    def test_contrast_floor_holds_across_themes(self):
        tf = self.tf
        for theme in ("pixel_arcade", "pccs_cherry_tea", "pccs_astral_violet",
                      "pccs_peach_mint", "pccs_sky_ribbon", "garden_checker"):
            with self.subTest(theme=theme):
                svg, meta = tf.generate_title_art(
                    text="星灵派对", subtitle="COSMIC POP", style="pixel_bitmap", theme=theme,
                    width=1040, height=470, uid=f"r7pxc_{theme}", seed=7)
                self.assertEqual(meta["missing"], [])
                m = re.search(r'data-subtitle-contrast="([0-9.]+)"', svg)
                self.assertGreaterEqual(float(m.group(1)), 8.0, theme)

    def test_outline_mode_clean(self):
        for mode in ("outline",):
            svg, meta = _title("pixel_bitmap", mode)
            self.assertEqual(meta["missing"], [])
            self.assertEqual(_audit_svg(svg)["open"], [])
            for banned in ("Gradient", "<pattern", "<filter", "<text"):
                self.assertNotIn(banned, svg, f"pixel {mode} contains {banned}")


class TestGracefulRibbonV8(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import vector_ornaments as vo
        cls.vo = vo
        cls.svg = vo.generate_ornament_svg("flowing_ribbon", "pccs_cherry_tea",
                                           width=960, height=500, uid="r7r", layer="both")

    def test_engine_tokens_no_pinch_and_companions(self):
        svg = self.svg
        for tok in ('data-ribbon-engine="v8-graceful-s-fold-hairpin"',
                    'data-ribbon-craft-v8="sweep-s-fold-hairpin-ribbon"',
                    'data-no-pinch="true"',
                    'data-freehand="v8-pressure-ridge"',
                    'data-companions="pearl-chain;sparkle;petal;glint"',
                    'data-fold-kind="rounded-hairpin"'):
            self.assertIn(tok, svg)
        self.assertEqual(svg.count('data-fold-cap="1"'), 2)
        self.assertEqual(svg.count('data-companion="pearl-chain"'), 16)
        self.assertEqual(svg.count('data-companion="sparkle"'), 4)
        self.assertEqual(svg.count('data-companion="petal"'), 6)
        self.assertEqual(svg.count('data-companion="glint"'), 7)
        self.assertGreaterEqual(svg.count('data-freehand="v8-pressure-ridge"'), 3)
        self.assertIn('data-perspective="f=1.00;d=2.15;z-amp=0.36;', svg)
        self.assertRegex(svg, r'data-width-profile-v8="broad-[0-9.]+-[0-9.]+_fold-min-[0-9.]+"')
        rep = _audit_svg(svg)
        self.assertEqual(rep["open"], [])
        self.assertEqual(rep["flat_deco"], [])

    def test_geometry_broad_hairpins_no_x_pinch(self):
        vo = self.vo
        hw = min(960, 500) * 0.066
        for variant, pts in vo.RIBBON8_POSES.items():
            with self.subTest(variant=variant):
                geom = vo._ribbon8_geometry([(x * 960, y * 500) for x, y in pts], 960, 500, 0.42, hw)
                frames = geom["frames"]
                self.assertEqual(len(frames) > 100, True)
                # both hairpin stations sit in the expected middle zones
                t1, t2 = geom["fold_t"]
                self.assertTrue(0.25 < t1 < 0.46, (variant, t1))
                self.assertTrue(0.56 < t2 < 0.78, (variant, t2))
                # fold apexes keep (and even swell) full broad width -- no X pinch
                self.assertGreaterEqual(geom["min_fold_width_ratio"], 0.76, variant)
                self.assertGreaterEqual(min(geom["fold_width_ratio"]), 0.95, variant)
                # broad satin band: never collapses into a sausage knot
                self.assertGreaterEqual(geom["width_ratio_min"], 0.75, variant)
                self.assertGreater(geom["width_ratio_max"], 1.05, variant)
                narrow = [f["w"] / hw for f in frames if f["w"] / hw < 0.70]
                self.assertEqual(narrow, [], f"{variant} has a pinched frame")
                # air perspective: mid-span foreground swells wider than tails
                mid = frames[len(frames) // 2]
                self.assertGreater(mid["w"], frames[0]["w"])
                self.assertGreater(mid["k"], frames[0]["k"])
                self.assertGreater(mid["z"], frames[0]["z"])
                # flatten-facing hairpin frames remain fully broad (>= 0.76 hw)
                self.assertTrue(all(abs(f["facing"]) > 0.7 for f in frames))

    def test_multitheme_and_multipose_render(self):
        vo = self.vo
        for theme in ("pccs_cherry_tea", "pccs_peach_mint", "pccs_sky_ribbon", "pccs_astral_violet"):
            for variant in vo.RIBBON8_VARIANTS:
                with self.subTest(theme=theme, variant=variant):
                    svg = _ribbon(theme, variant, uid=f"r7_{theme}_{variant}")
                    self.assertIn('data-ribbon-engine="v8-graceful-s-fold-hairpin"', svg)
                    self.assertIn(f'data-ribbon-variant="{variant}"', svg)
                    self.assertEqual(_audit_svg(svg)["open"], [])

    def test_layer_split_and_custom_controls(self):
        vo = self.vo
        back = _ribbon(uid="r7rb", layer="back")
        front = _ribbon(uid="r7rf", layer="front")
        self.assertIn('id="r7rb_back_layer"', back)
        self.assertNotIn("front_layer", back)
        self.assertIn('id="r7rf_front_layer"', front)
        self.assertNotIn("back_layer", front)
        self.assertIn('data-ribbon-face="back"', front)
        self.assertIn('data-ribbon-face="front"', back)
        # both-layer order: far spans in back_layer, foreground return in front_layer
        svg = self.svg
        b0 = svg.index('id="r7r_back_layer"')
        f0 = svg.index('id="r7r_front_layer"')
        self.assertLess(b0, f0)
        back_blob, front_blob = svg[b0:f0], svg[f0:]
        self.assertIn('data-ribbon-span="front0"', back_blob)
        self.assertIn('data-ribbon-span="front2"', back_blob)
        self.assertIn('data-ribbon-span="back1"', front_blob)
        self.assertIn('data-span-kind="foreground-return"', front_blob)
        self.assertIn('data-fold-cap="1"', front_blob)
        custom = vo.generate_ornament_svg(
            "flowing_ribbon", "cherry_tea", width=960, height=500, uid="r7rc", layer="both",
            controls=[(40, 320), (300, 60), (520, 340), (760, 90)], split_t=0.5, bow_t=0.2)
        self.assertIn('data-ribbon-engine="v8-graceful-s-fold-hairpin"', custom)
        self.assertIn('data-ribbon-variant="custom"', custom)
        self.assertIn('data-controls="40.0,320.0;300.0,60.0', custom)
        self.assertIn('data-split-t="0.500"', custom)

    def test_synergy_companions_render_clean(self):
        vo = self.vo
        bow = vo.generate_ornament_svg("silk_bow_svg", "pccs_cherry_tea", width=900, height=620,
                                       uid="r7bow", variant="pleated")
        ring = vo.generate_ornament_svg("star_orbit_ring", "pccs_astral_violet", width=1040, height=560,
                                        uid="r7ring", variant="single")
        halftone = vo.generate_ornament_svg("halftone_fade", "pccs_cherry_tea", width=600, height=400,
                                            uid="r7ht", variant="stars")
        for nm, svg in (("bow", bow), ("ring", ring), ("halftone", halftone)):
            with self.subTest(item=nm):
                self.assertEqual(_audit_svg(svg)["open"], [])
        self.assertIn('data-bow-engine="v7-3d-perspective-pleats"', bow)
        self.assertIn('data-orbit-style="dual-track-glow-sparkle-cluster"', ring)

    def test_list_presets_exposes_v8_ribbon(self):
        p = subprocess.run([sys.executable, str(ROOT / "scripts" / "vector_ornaments.py"), "--list-presets"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        presets = json.loads(p.stdout)
        self.assertEqual(presets["ribbon_engine"], "v8-graceful-s-fold-hairpin")
        self.assertEqual(presets["ribbon_variants"], ["s_fold", "sweeping_loop", "cascade_loop"])
        self.assertEqual(presets["ribbon_companions"], ["pearl-chain", "sparkle", "petal", "glint"])


class TestR7ReferenceDocs(unittest.TestCase):
    def test_design_system_chapter_12(self):
        doc = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        for tok in ("## 12.", "ART-CORE-R7", "title_v8_showcase.jpg", "svg_ribbon_v8_showcase.jpg",
                    "_bg_mask_radial", "data-bg-solid", "sweep-union", "extrude-mode",
                    "34/40", "bayer-8x8", "WCAG", "rounded-hairpin",
                    "pearl-chain", "data-no-pinch"):
            self.assertIn(tok, doc, f"chapter 12 missing keyword: {tok}")


if __name__ == "__main__":
    unittest.main()
