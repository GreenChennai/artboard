#!/usr/bin/env python3
"""Artboard V2.3.1 ART-CORE-R3 verification suite.

Covers:
  - 4 authoritative PCCS palettes + harmony/contrast audits + aliases
  - title_forge v4: no multiplicative darkening, optical emboldening,
    whole-word union outer layers, 0 glyph strokes above fill, 6-layer
    commercial stack, dynamic safe viewBox (0 crop), high-key face stops
  - vector_ornaments v4: upgraded ribbon/gingham/lace + silk_bow_svg,
    halftone_fade, star_orbit_ring, unified PCCS theme linkage
  - reference docs: acg-color-system.md + R3 SVG/PNG boundary
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

PCCS_KEYS = ["pccs_cherry_tea", "pccs_peach_mint", "pccs_astral_violet", "pccs_sky_ribbon"]

TITLE_CASES = [
    ("sticker_script", "pccs_cherry_tea", "樱桃茶会", "Dear Rose", "CHERRY TEA PARTY"),
    ("bubble_candy", "pccs_peach_mint", "星杖魔法", "Star Rush", "STAR RUSH · MAGIC WAND"),
    ("block_checker", "pccs_cherry_tea", "双星夜航", "Twin Orbit", "TWIN ORBIT · NIGHT VOYAGE"),
    ("chrome_sport", "pccs_sky_ribbon", "晴空结绳", "Sky Ribbon", "SKY RIBBON · AIRY BLUE"),
    ("retro_extrude", "retro_america", "花间来信", "Slow Bloom", "SLOW BLOOM · AUTUMN MAIL"),
    ("pixel_bitmap", "pixel_arcade", "星灵派对", "Cosmic Pop", "COSMIC POP · STAR SPIRIT"),
]

V4_LAYERS = ("shadow", "sticker", "extrude", "outline", "fill", "highlight")


def _glyph_strokes_after_fill(svg: str) -> int:
    pos = svg.find('data-layer="fill"')
    if pos < 0:
        return 999
    n = 0
    for tag in re.findall(r"<path\b[^>]*>", svg[pos:]):
        if "data-char=" in tag and re.search(r'\bstroke="(?!none)[^"]+"', tag):
            n += 1
    return n


class TestACGColorSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import acg_color
        cls.ac = acg_color

    def test_four_pccs_palettes_pass_harmony(self):
        for key in PCCS_KEYS:
            with self.subTest(theme=key):
                self.assertIn(key, self.ac.PCCS_PALETTES)
                self.assertIn(key, self.ac.PCCS_THEMES)
                res = self.ac.audit_palette_harmony(key)
                self.assertTrue(res["pass"], f"{key}: {res['errors']}")
                self.assertTrue(res["healthy"], f"{key}: {res['warnings']}")
                m = res["metrics"]
                self.assertGreaterEqual(m["face_mean_L"], 68.0)
                self.assertEqual(m["ratio_sum"], 100.0)
                self.assertGreaterEqual(m["structure_avg_chroma"], 18.0)
                self.assertGreaterEqual(m["accent_max_chroma"], 26.0)
                self.assertGreaterEqual(m["edge_bg_wcag"], 2.4)
                self.assertGreaterEqual(abs(m["edge_bg_apca"]), 28.0)
                self.assertGreaterEqual(m["hair_chroma"], 18.0)
                self.assertTrue(m["hair_strategy"])

    def test_palette_audit_rejects_gray_dirty_palette(self):
        bad = {
            "bg": "#FFFFFF", "primary": "#777777", "secondary": "#999999", "accent": "#888888",
            "highlight": "#EEEEEE", "shadow": "#444444", "outline": "#666666",
            "face_top": "#888888", "face_mid": "#777777", "face_vivid": "#666666", "face_low": "#999999",
        }
        res = self.ac.audit_palette_harmony(bad)
        self.assertFalse(res["pass"])
        joined = " ".join(res["errors"])
        self.assertIn("structure_too_gray", joined)
        self.assertIn("shadow_is_gray", joined)

    def test_aliases_and_commercial_palettes_present(self):
        for alias, target in (("cherry_tea", "pccs_cherry_tea"), ("astral_night", "pccs_astral_violet"),
                              ("candy_pop", "pccs_peach_mint"), ("y2k_chrome", "pccs_sky_ribbon")):
            self.assertEqual(self.ac.resolve_palette(alias)["face_mid"],
                             self.ac.resolve_palette(target)["face_mid"])
        self.assertGreaterEqual(len(self.ac.COMMERCIAL_PALETTES), 4)
        for key in ("citrus_pop", "garden_checker", "retro_america", "pixel_arcade", "neon_y2k", "matcha_milk"):
            res = self.ac.audit_palette_harmony(key)
            self.assertTrue(res["pass"], f"{key}: {res['errors']}")

    def test_title_pixel_audit_pass_and_fail(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            bright = Path(tmp) / "bright.png"
            im = Image.new("RGBA", (240, 120), (0, 0, 0, 0))
            for y in range(20, 100):
                for x in range(20, 220):
                    im.putpixel((x, y), (255, 158, 186, 255))
            im.save(bright)
            ok = self.ac.audit_title_luminance_and_contrast(bright, "#FFF7F3")
            self.assertTrue(ok["pass"], ok)
            self.assertTrue(ok["healthy"], ok)
            self.assertGreaterEqual(ok["metrics"]["mean_L"], 68.0)
            self.assertLessEqual(ok["metrics"]["gray_mud_ratio"], 0.12)

            muddy = Path(tmp) / "muddy.png"
            im2 = Image.new("RGBA", (240, 120), (0, 0, 0, 0))
            for y in range(20, 100):
                for x in range(20, 220):
                    im2.putpixel((x, y), (118, 114, 114, 255))
            im2.save(muddy)
            bad = self.ac.audit_title_luminance_and_contrast(muddy, "#FFF7F3")
            self.assertFalse(bad["pass"])
            self.assertLess(bad["metrics"]["mean_L"], 58.0)
            self.assertGreater(bad["metrics"]["gray_mud_ratio"], 0.25)
            self.assertTrue(any(e.startswith("title_too_dark") for e in bad["errors"]))

    def test_cli_list_and_audit_all(self):
        p = subprocess.run([sys.executable, str(ROOT / "scripts" / "acg_color.py"), "--audit-all"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        payload = json.loads(p.stdout)
        self.assertTrue(payload["pass"])
        self.assertEqual(set(payload["themes"].keys()), set(PCCS_KEYS))
        p2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "acg_color.py"), "--list-presets"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        presets = json.loads(p2.stdout)
        for key in PCCS_KEYS:
            self.assertIn(key, presets["pccs_themes"])


class TestTitleForgeV4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import acg_color
        import title_forge
        cls.tf = title_forge
        cls.ac = acg_color

    def test_source_has_no_multiplicative_darkening(self):
        src = (ROOT / "scripts" / "title_forge.py").read_text(encoding="utf-8")
        self.assertNotIn("_render_v3_material_legacy", src)
        self.assertIsNone(re.search(r'feDiffuseLighting[\s\S]{0,600}?k2="0"\s+k3="0"\s+k4="0"', src))
        self.assertIn("additive-highlight-only", src)

    def test_all_styles_bilingual_six_layers_and_safe_viewbox(self):
        for style, theme, cn, en, sub in TITLE_CASES:
            for lang, text, subtitle in (("cn", cn, sub), ("en", en, cn)):
                with self.subTest(style=style, lang=lang, text=text):
                    svg, meta = self.tf.generate_title_art(
                        text=text, subtitle=subtitle, style=style, theme=theme,
                        mode="material", width=1040, height=470, uid=f"r3_{style}_{lang}", seed=7)
                    self.assertEqual(meta["missing"], [], f"{style}/{lang} missing glyphs")
                    self.assertEqual(meta["engine"] if style != "pixel_bitmap" else "pixel_v4",
                                     "outline_v4" if style != "pixel_bitmap" else "pixel_v4")
                    self.assertIn('data-v4="luminous-layers"', svg)
                    for layer in V4_LAYERS:
                        self.assertIn(f'data-layer="{layer}"', svg, f"{style} missing {layer}")
                    self.assertEqual(_glyph_strokes_after_fill(svg), 0,
                                     f"{style}/{lang} has glyph stroke above fill")
                    self.assertIsNone(re.search(r'k1="[1-9][^"]*" k2="0" k3="0" k4="0"', svg),
                                      f"{style} still contains multiply darkening")
                    if style != "pixel_bitmap":
                        self.assertIn('data-layer="mesh_gradient"', svg)
                    self.assertIn('data-viewbox-expanded="true"', svg)
                    self.assertIn('data-safe-pad="8"', svg)
                    vb = meta["viewBox"]
                    self.assertEqual(len(vb), 4)
                    self.assertGreaterEqual(vb[2], 1040 * 1.10,
                                            f"{style}/{lang} viewBox not expanded: {vb}")
                    self.assertGreaterEqual(vb[3], 470 * 1.10)
                    self.assertLessEqual(vb[0], 0.0)
                    self.assertLessEqual(vb[1], 0.0)
                    self.assertGreaterEqual(vb[0] + vb[2], 1040.0)
                    self.assertGreaterEqual(vb[1] + vb[3], 470.0)
                    if style != "pixel_bitmap":
                        self.assertEqual(meta["boolean"], "pathops")
                        self.assertIn('data-silhouette="union"', svg)
                        self.assertIn('data-lighting="additive-highlight-only"', svg)
                        self.assertGreater(meta["embolden_em"], 0.0)
                        self.assertLessEqual(meta["embolden_em"], 0.045)
                    if style == "sticker_script":
                        self.assertGreaterEqual(meta["embolden_em"], 0.025)
                        self.assertLessEqual(meta["embolden_em"], 0.045)

    def test_face_stops_are_luminous_not_ink_or_deep(self):
        for style, theme, _cn, _en, _sub in TITLE_CASES:
            if style == "pixel_bitmap":
                continue
            p = self.tf._style_palette(theme)
            stops = self.tf._mesh_base_stops(style, p)
            colors = [c for _, c in stops]
            self.assertGreaterEqual(len(stops), 3)
            self.assertNotIn(p["ink"], colors)
            self.assertNotIn(p["deep"], colors)
            ls = [self.ac.srgb_to_lab(c)[0] for c in colors]
            self.assertGreaterEqual(sum(ls) / len(ls), 72.0, f"{style} face stops too dark: {list(zip(stops, ls))}")
            self.assertGreaterEqual(sum(1 for v in ls if v >= 80.0), 2)
            self.assertTrue(all(v >= 55.0 for v in ls), f"{style} dark stop: {ls}")

    def test_optical_emboldening_clean_union_changes_geometry(self):
        svg, meta = self.tf.generate_title_art(
            text="星杖魔法", style="sticker_script", theme="pccs_cherry_tea",
            mode="outline", width=900, height=360, uid="emb_test", composition="text_only")
        self.assertAlmostEqual(meta["embolden_em"], 0.042, places=4)
        self.assertIn('data-mode="outline"', svg)
        self.assertIn('data-boolean="pathops"', svg)
        # raw font outline vs emboldened path union should differ in bounds
        h = self.tf._get_font("ma-shan-zheng")
        gl = self.tf._extract_glyph(h, "星")
        fat = self.tf._style_glyph(gl, h, "星", "sticker_script")
        b0, b1 = gl["bbox"], fat["bbox"]
        self.assertLess(b1[2] - b1[0], (b0[2] - b0[0]) * 1.35)
        self.assertGreater(b1[2] - b1[0], (b0[2] - b0[0]) * 1.03)
        self.assertNotEqual(gl["d_clean"], fat["d_clean"])
        self.assertEqual(self.tf._boolean_label([{"glyph": fat}]), "pathops")

    def test_theme_swap_and_fallback_still_work(self):
        svgs = []
        for txt, th in (("樱桃茶会", "pccs_cherry_tea"), ("双星夜航", "pccs_astral_violet"),
                        ("晴空结绳", "pccs_sky_ribbon")):
            svg, m = self.tf.generate_title_art(text=txt, style="bubble_candy", theme=th,
                                                mode="material", width=900, height=400, uid=f"sw_{th}")
            self.assertEqual(m["missing"], [])
            self.assertIn(f'data-text="{txt}"', svg)
            svgs.append(svg)
        self.assertEqual(len(set(svgs)), 3)
        fb, fm = self.tf.generate_title_art(text="樱桃茶会", style="chrome_sport", theme="pccs_sky_ribbon",
                                            mode="material", width=900, height=400, uid="fb4", boolean="fallback")
        self.assertEqual(fm["boolean"], "fallback-split")
        self.assertIn('data-viewbox-expanded="true"', fb)
        self.assertEqual(_glyph_strokes_after_fill(fb), 0)


class TestVectorOrnamentsV4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import vector_ornaments
        cls.vo = vector_ornaments

    def test_new_kinds_registered_and_cli_presets(self):
        for k in ("silk_bow_svg", "halftone_fade", "star_orbit_ring"):
            self.assertIn(k, self.vo.BUILDERS)
            self.assertIn(k, self.vo.V2_KINDS)
        p = subprocess.run([sys.executable, str(ROOT / "scripts" / "vector_ornaments.py"), "--list-presets"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        presets = json.loads(p.stdout)
        for k in ("silk_bow_svg", "halftone_fade", "star_orbit_ring"):
            self.assertIn(k, presets["kinds"])
        self.assertIn("pccs_cherry_tea", presets["pccs_themes"])
        self.assertIn("twill", presets["variants"]["gingham_checker_stage"])
        self.assertIn("perspective_checker", presets["variants"]["gingham_checker_stage"])
        self.assertEqual(set(presets["variants"]["halftone_fade"]), {"dots", "stars", "mixed"})

    def test_silk_bow_and_ribbon_v4(self):
        bow = self.vo.generate_ornament_svg("silk_bow_svg", "pccs_cherry_tea", width=700, height=460,
                                            uid="sb", label="GEMINI ATELIER", variant="pleated")
        self.assertIn('data-ornament="silk_bow_svg"', bow)
        self.assertIn('data-bow-style="pleated-double-loop-satin"', bow)
        self.assertIn('data-part="bow"', bow)
        self.assertIn("GEMINI ATELIER", bow)
        self.assertGreaterEqual(bow.count("<linearGradient"), 4)
        self.assertIn("url(#sb_silkbow_knot)", bow)
        self.assertIn("C", bow)
        bow2 = self.vo.generate_ornament_svg("silk_bow_svg", "pccs_astral_violet", width=700, height=460,
                                             uid="sb2", variant="mini")
        self.assertIn('data-variant="mini"', bow2)
        self.assertNotEqual(bow.replace("sb_", "x_").replace("sb\"", "x\""),
                            bow2.replace("sb2_", "x_").replace("sb2\"", "x\""))
        rb = self.vo.generate_ornament_svg("flowing_ribbon", "pccs_cherry_tea",
                                           width=900, height=460, uid="rb4", layer="both")
        self.assertIn('data-ribbon-style="frenet-normal-offset"', rb)
        self.assertIn('data-ribbon-face="back"', rb)
        self.assertIn('data-ribbon-face="front"', rb)
        self.assertIn('filter="url(#rb4_rs_shadow)"', rb)
        self.assertIn('filter="url(#rb4_rs_soft)"', rb)
        self.assertIn('data-part="bow"', rb)
        rb2 = self.vo.generate_ornament_svg("flowing_ribbon", "pccs_astral_violet",
                                            width=900, height=460, uid="rb4", layer="both")
        self.assertNotEqual(rb, rb2)

    def test_gingham_upgrade_variants_and_soft_fade(self):
        outs = {}
        for v in ("gingham", "twill", "checker", "dots", "perspective_grid", "perspective_checker"):
            svg = self.vo.generate_ornament_svg("gingham_checker_stage", "pccs_peach_mint",
                                                width=800, height=420, uid=f"g4_{v}", variant=v)
            self.assertIn(f'data-variant="{v}"', svg)
            self.assertIn("<pattern", svg)
            self.assertIn("<mask", svg)
            self.assertIn("data-fade=", svg)
            self.assertIn("_mask_blur", svg)
            outs[v] = svg
        self.assertEqual(len(set(outs.values())), 6)
        self.assertIn("rotate(35)", outs["twill"])
        self.assertIn("skewX(-26)", outs["perspective_checker"])
        self.assertIn("skewX(-26)", outs["perspective_grid"])
        self.assertIn("soft", re.search(r'data-fade="([^"]+)"', outs["gingham"]).group(1))

    def test_halftone_fade_density_angle_and_variants(self):
        dots = self.vo.generate_ornament_svg("halftone_fade", "pccs_peach_mint", width=900, height=460,
                                             uid="hf", variant="dots", density=0.5, angle=24)
        dense = self.vo.generate_ornament_svg("halftone_fade", "pccs_peach_mint", width=900, height=460,
                                              uid="hf", variant="dots", density=0.9, angle=24)
        angled = self.vo.generate_ornament_svg("halftone_fade", "pccs_peach_mint", width=900, height=460,
                                               uid="hf", variant="dots", density=0.5, angle=38)
        stars = self.vo.generate_ornament_svg("halftone_fade", "pccs_astral_violet", width=900, height=460,
                                              uid="hfs", variant="stars", density=0.7, angle=30)
        mixed = self.vo.generate_ornament_svg("halftone_fade", "pccs_astral_violet", width=900, height=460,
                                              uid="hfm", variant="mixed", density=0.7, angle=30)
        self.assertNotEqual(dots, dense)
        self.assertNotEqual(dots, angled)
        self.assertNotEqual(stars, mixed)
        self.assertIn('data-density="0.50"', dots)
        self.assertIn('data-angle="24.0"', dots)
        self.assertIn("rotate(24.0)", dots)
        self.assertIn("rotate(38.0)", angled)
        self.assertIn("<pattern", dots)
        self.assertIn("<mask", dots)
        self.assertNotIn("<pattern", stars)
        self.assertIn("<mask", stars)
        self.assertIn('data-ab-id="hfs_star_scatter"', stars)
        self.assertIn("<pattern", mixed)
        self.assertIn('data-ab-id="hfm_star_scatter"', mixed)
        self.assertIn('data-fade="radial-fade"', dots)

    def test_star_orbit_ring_and_lace_v4(self):
        dual = self.vo.generate_ornament_svg("star_orbit_ring", "pccs_astral_violet",
                                             width=900, height=460, uid="so", variant="dual", label="TWIN ORBIT")
        single = self.vo.generate_ornament_svg("star_orbit_ring", "pccs_peach_mint",
                                               width=900, height=460, uid="so", variant="single")
        self.assertIn('data-orbit-style="dual-track-glow-sparkle-cluster"', dual)
        self.assertIn('data-track="1"', dual)
        self.assertIn('data-track="2"', dual)
        self.assertNotIn('data-track="2"', single)
        self.assertGreaterEqual(dual.count('data-star="'), 6)
        self.assertIn("so_glow", dual)
        self.assertIn("TWIN ORBIT", dual)
        self.assertNotEqual(dual, single)
        lace = self.vo.generate_ornament_svg("lace_scallop_frame", "pccs_cherry_tea",
                                             width=900, height=460, uid="lz4", variant="lace")
        self.assertIn('data-lace-style="scallop-eyelet-stitch-rosette"', lace)
        self.assertIn('data-ab-id="lz4_lace_inner_picot"', lace)
        self.assertIn("<mask", lace)
        self.assertIn("stroke-dasharray", lace)
        stamp = self.vo.generate_ornament_svg("lace_scallop_frame", "pccs_peach_mint",
                                              width=900, height=460, uid="st4", variant="stamp")
        self.assertIn("<mask", stamp)
        self.assertIn('data-variant="stamp"', stamp)

    def test_cli_new_ornaments(self):
        with tempfile.TemporaryDirectory() as tmp:
            out1 = Path(tmp) / "bow.svg"
            p = subprocess.run([sys.executable, str(ROOT / "scripts" / "vector_ornaments.py"),
                                "--kind", "silk_bow_svg", "--theme", "pccs_cherry_tea",
                                "--variant", "pleated", "--label", "ATELIER", "--out", str(out1)],
                               capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(p.stdout.strip().splitlines()[-1])["kind"], "silk_bow_svg")
            self.assertIn('data-ornament="silk_bow_svg"', out1.read_text(encoding="utf-8"))
            out2 = Path(tmp) / "half.svg"
            p2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "vector_ornaments.py"),
                                 "--kind", "halftone_fade", "--theme", "pccs_astral_violet",
                                 "--variant", "mixed", "--density", "0.8", "--angle", "33",
                                 "--out", str(out2)], capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p2.returncode, 0, p2.stderr)
            txt = out2.read_text(encoding="utf-8")
            self.assertIn('data-density="0.80"', txt)
            self.assertIn('data-angle="33.0"', txt)


class TestReferenceDocsR3(unittest.TestCase):
    def test_acg_color_system_doc(self):
        doc = (ROOT / "references" / "acg-color-system.md").read_text(encoding="utf-8")
        for needle in ("PCCS", "60-30-10", "彩影替黑灰", "APCA", "WCAG", "PALE", "Vivid",
                       "pccs_cherry_tea", "pccs_peach_mint", "pccs_astral_violet", "pccs_sky_ribbon",
                       "audit_title_luminance_and_contrast", "audit_palette_harmony",
                       "不进入", "hair_strategy", "原生 2K 透明 PNG", "vtracer", "严禁",
                       "8D8BFF", "D44870", "FFA6E5"):
            self.assertIn(needle if needle != "PALE" else "Pale", doc, f"acg-color-system missing {needle}")

    def test_design_system_r3_sections(self):
        doc = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        for needle in ("R3", "0 邻字边框穿插", "动态安全 viewBox", "加法高光滤镜",
                       "additive-highlight-only", "0.042em", "原生 2K 透明 PNG", "严禁拿 `vtracer`",
                       "silk_bow_svg", "halftone_fade", "star_orbit_ring", "twill",
                       "perspective_checker", "gingham_checker_stage", "lace_scallop_frame",
                       "acg-color-system.md"):
            self.assertIn(needle, doc, f"design system R3 missing {needle}")


if __name__ == "__main__":
    unittest.main()
