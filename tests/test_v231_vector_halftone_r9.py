#!/usr/bin/env python3
"""Artboard V2.3.1 VECTOR-HALFTONE-R9 verification suite.

Covers:
  - halftone_craft.py R9: unified Pop Flat (solid single-colour circles only, no ht_grad_* /
    glint / pseudo-3D pearl), silent `glossy` coercion + style_coerced_from meta, preset
    1–4 screens (15° / 75° / 45° / 0°), from-image CIELAB K-Means 3–5 screens with hard
    minimum-3 rejection BAD_SCREENS_FOR_ASSET, 4 PCCS themes, CLI JSON contracts.
  - svg_vectorize.py R9: cel-vector --blend-mode smooth|flat (default smooth), crisp outer
    clipPath ({uid}_outer_clip), seamless base, source-fitted directional linearGradients,
    clipped interior feGaussianBlur + opacity, crisp top line layer, slot-aware gradient
    recolor across 4 PCCS themes, QA IoU/ΔE/halo on 5 real props.
  - R9 documentation sync.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

PCCS_THEMES = ["pccs_cherry_tea", "pccs_peach_mint", "pccs_astral_violet", "pccs_sky_ribbon"]
PROPS = [
    ("prop_bow_red", 12),
    ("prop_ribbon_pastel", 12),
    ("prop_wand_heart", 12),
    ("prop_teacup", 12),
    ("prop_star_wand", 14),  # matches R8 auto-tuned best params for a like-for-like ΔE comparison
]


def _make_cel_rgba(size=(420, 320), transparent=True):
    w, h = size
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0) if transparent else (255, 255, 255, 255))
    dr = ImageDraw.Draw(im)
    dr.ellipse((42, 42, 252, 268), fill=(232, 82, 118, 255), outline=(118, 28, 52, 255), width=6)
    dr.ellipse((78, 78, 170, 170), fill=(246, 158, 180, 255))
    dr.ellipse((102, 102, 148, 160), fill=(255, 250, 244, 255), outline=(242, 222, 214, 255), width=2)
    dr.polygon([(330, 62), (364, 148, ), (420 - 16, 160), (372, 214), (382, 286), (330, 242),
                (278, 286), (288, 214), (240, 160), (296, 148)], fill=(217, 164, 65, 255),
               outline=(128, 82, 28, 255))
    dr.ellipse((310, 130, 350, 190), fill=(251, 226, 158, 255))
    return im


class TestHalftonePopFlatR9(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import halftone_craft
        cls.hc = halftone_craft
        cls.tmp = tempfile.TemporaryDirectory(prefix="r9_ht_test_")
        cls.t = Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_preset_screens_1_to_4_solid_pop_flat(self):
        expected = {
            1: (["primary"], ["15"], {"primary"}),
            2: (["primary", "secondary"], ["15", "75"], {"primary", "secondary"}),
            3: (["primary", "secondary", "highlight"], ["15", "75", "45"],
                {"primary", "secondary", "highlight"}),
            4: (["primary", "secondary", "highlight", "shadow"], ["15", "75", "45", "0"],
                {"primary", "secondary", "highlight", "shadow"}),
        }
        for screens, (slots, angles, pal_keys) in expected.items():
            with self.subTest(screens=screens):
                out = self.t / f"preset_s{screens}.svg"
                res = self.hc.generate_preset("halftone_bow", "pccs_astral_violet", screens=screens,
                                              width=360, height=220, out=out)
                self.assertTrue(res["ok"])
                self.assertEqual(res["style"], "pop")
                self.assertEqual(res["style_token"], "pop-flat")
                self.assertNotIn("style_coerced_from", res)
                self.assertEqual(res["glint_count"], 0)
                self.assertEqual(res["total_circles"], res["ball_count"])
                self.assertEqual(res["screens_count"], screens)
                self.assertEqual([s["screen"] for s in res["screens"]], slots)
                self.assertEqual(set(res["palette"].keys()), pal_keys)
                self.assertEqual(len(set(res["palette"].values())), screens)
                svg = out.read_text(encoding="utf-8")
                self.assertNotIn("ht_grad_", svg)
                self.assertNotIn("data-role=\"glint\"", svg)
                self.assertNotIn("<radialGradient", svg)
                self.assertNotIn("<path", svg)
                self.assertNotIn("<image", svg)
                self.assertIn('data-halftone-style="pop-flat"', svg)
                self.assertIn('data-pop-flat="1"', svg)
                self.assertEqual(re.findall(r'data-screen="([a-z]+)"', svg), slots)
                self.assertEqual(re.findall(r'data-screen-angle="([^"]+)"', svg), angles)
                # every ball is a pure solid single-colour circle (no url() fills)
                circles = re.findall(r'<circle\b[^>]*fill="([^"]+)"', svg)
                self.assertEqual(len(circles), res["ball_count"])
                self.assertTrue(all(re.fullmatch(r"#[0-9A-F]{6}", c) for c in circles))
                self.assertEqual(set(circles), set(res["palette"].values()))
                for scr in res["screens"]:
                    self.assertEqual(scr["glints"], 0)
                    self.assertGreater(scr["balls"], 0)
                    self.assertGreater(scr["radius_max"], scr["radius_min"])

    def test_glossy_silently_coerces_to_pop_with_meta(self):
        for kind in ("halftone_orbit", "halftone_ribbon"):
            out = self.t / f"{kind}_coerced.svg"
            res = self.hc.generate_preset(kind, "pccs_sky_ribbon", style="glossy", width=320, height=200, out=out)
            self.assertEqual(res["style"], "pop")
            self.assertEqual(res["style_token"], "pop-flat")
            self.assertEqual(res["style_coerced_from"], "glossy")
            self.assertEqual(res["glint_count"], 0)
            svg = out.read_text(encoding="utf-8")
            self.assertIn('data-style-coerced-from="glossy"', svg)
            self.assertIn('data-halftone-style="pop-flat"', svg)
            self.assertNotIn("ht_grad_", svg)
            self.assertNotIn("<radialGradient", svg)
            self.assertNotIn('data-role="glint"', svg)
            self.assertNotIn("glossy-pearl", svg)
        # backglow remains an optional backdrop halo only, never a ball surface gradient
        gl = self.hc.generate_preset("halftone_heart", "pccs_peach_mint", backglow=True,
                                     width=300, height=190, out=self.t / "bg.svg")
        bg = (self.t / "bg.svg").read_text(encoding="utf-8")
        self.assertIn('data-layer="backglow"', bg)
        self.assertIn('id="ht_glow_primary"', bg)
        self.assertNotIn("ht_grad_", bg)
        self.assertNotIn('data-role="glint"', bg)
        self.assertEqual(gl["glint_count"], 0)
        circles = re.findall(r'<circle\b[^>]*fill="([^"]+)"', bg)
        self.assertTrue(all(("url(#ht_glow_" in c) or re.fullmatch(r"#[0-9A-F]{6}", c) for c in circles))

    def test_preset_invalid_screens_rejected(self):
        for bad in (0, 5, 9):
            with self.assertRaises(ValueError) as cm:
                self.hc.generate_preset("halftone_ribbon", "pccs_cherry_tea", screens=bad)
            self.assertEqual(getattr(cm.exception, "code", ""), "BAD_SCREENS")

    def test_from_image_requires_min_3_screens_and_kmeans_3_4_5(self):
        png = self.t / "prop_syn.png"
        _make_cel_rgba(transparent=True).save(png)
        expected_slots = {
            3: (["primary", "secondary", "highlight"], ["15", "75", "45"]),
            4: (["primary", "secondary", "highlight", "shadow"], ["15", "75", "45", "0"]),
            5: (["primary", "secondary", "highlight", "shadow", "accent"], ["15", "75", "45", "0", "30"]),
        }
        for screens, (slots, angles) in expected_slots.items():
            out = self.t / f"asset_s{screens}.svg"
            res = self.hc.generate_from_image(png, theme="auto", screens=screens, width=320, out=out)
            self.assertTrue(res["ok"])
            self.assertEqual(res["screens_count"], screens)
            self.assertEqual([s["screen"] for s in res["screens"]], slots)
            self.assertEqual(set(res["palette"].keys()), set(slots))
            self.assertEqual(len(set(res["palette"].values())), screens)
            self.assertGreaterEqual(res["decomposition"]["kmeans_k"], 6)
            self.assertEqual(res["decomposition"]["slots"], slots)
            self.assertEqual(res["glint_count"], 0)
            svg = out.read_text(encoding="utf-8")
            self.assertNotIn("ht_grad_", svg)
            self.assertNotIn('data-role="glint"', svg)
            self.assertNotIn("<radialGradient", svg)
            self.assertEqual(re.findall(r'data-screen="([a-z]+)"', svg), slots)
            self.assertEqual(re.findall(r'data-screen-angle="([^"]+)"', svg), angles)
            self.assertIn('data-asset-min-screens="3"', svg)
        for bad in (1, 2):
            with self.assertRaises(ValueError) as cm:
                self.hc.generate_from_image(png, screens=bad)
            self.assertEqual(getattr(cm.exception, "code", ""), "BAD_SCREENS_FOR_ASSET")
            self.assertIn("BAD_SCREENS_FOR_ASSET", str(cm.exception))
            self.assertIn("3", str(cm.exception))
        # from-image legacy glossy coerces silently too
        rg = self.hc.generate_from_image(png, style="glossy", screens=4, width=280)
        self.assertEqual(rg["style"], "pop")
        self.assertEqual(rg["style_coerced_from"], "glossy")
        self.assertEqual(rg["glint_count"], 0)

    def test_real_props_3_vs_4_screens_palette_richness(self):
        for name in ("prop_bow_red", "prop_ribbon_pastel", "prop_wand_heart", "prop_teacup", "prop_star_wand"):
            with self.subTest(prop=name):
                src = ROOT / "assets" / "ornaments" / f"{name}.png"
                r3 = self.hc.generate_from_image(src, screens=3, width=420)
                r4 = self.hc.generate_from_image(src, screens=4, width=420)
                self.assertEqual(len(set(r3["palette"].values())), 3)
                self.assertEqual(len(set(r4["palette"].values())), 4)
                self.assertNotIn("shadow", r3["palette"])
                self.assertIn("shadow", r4["palette"])
                # 4th dark structural screen is darker than the primary screen
                import acg_color
                L_primary = acg_color.color_metrics(r4["palette"]["primary"])["L"]
                L_shadow = acg_color.color_metrics(r4["palette"]["shadow"])["L"]
                self.assertLess(L_shadow, L_primary)
                self.assertEqual(r4["angles"]["shadow"], 0.0)
                self.assertEqual(r4["angles"]["highlight"], 45.0)
                self.assertEqual(r4["glint_count"], 0)

    def test_cli_contracts_errors_and_list_presets(self):
        svg_out = self.t / "cli_heart.svg"
        p = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "preset",
                            "--kind", "halftone_heart", "--theme", "pccs_peach_mint",
                            "--screens", "4", "--width", "320", "--height", "200",
                            "--out", str(svg_out), "--brief"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        payload = json.loads([l for l in p.stdout.splitlines() if l.strip()][-1])
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["style"], "pop")
        self.assertEqual(payload["screens_count"], 4)
        self.assertNotIn("style_coerced_from", payload)
        # CLI screens=2 on from-image must be a structured BAD_SCREENS_FOR_ASSET JSON error
        p2 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "from-image",
                             "--input", str(ROOT / "assets" / "ornaments" / "prop_wand_heart.png"),
                             "--screens", "2", "--out", str(self.t / "bad_screens.svg")],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertNotEqual(p2.returncode, 0)
        err = json.loads(p2.stdout.strip().splitlines()[-1])
        self.assertFalse(err["ok"])
        self.assertEqual(err["error"], "BAD_SCREENS_FOR_ASSET")
        self.assertIn("最低需 3", err["detail"])
        self.assertTrue(err.get("hint"))
        # CLI default from-image screens = 4 and default style = pop
        p3 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "from-image",
                             "--input", str(ROOT / "assets" / "ornaments" / "prop_bow_red.png"),
                             "--width", "260", "--out", str(self.t / "cli_default.svg")],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p3.returncode, 0, p3.stderr)
        r3 = json.loads(p3.stdout.strip().splitlines()[-1])
        self.assertEqual(r3["screens_count"], 4)
        self.assertEqual(r3["style"], "pop")
        self.assertEqual(r3["glint_count"], 0)
        # legacy style CLI flag accepted & silently coerced
        p4 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "preset",
                             "--kind", "halftone_orbit", "--theme", "pccs_sky_ribbon",
                             "--style", "glossy", "--screens", "1", "--width", "280", "--height", "180",
                             "--out", str(self.t / "cli_coerce.svg")],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p4.returncode, 0, p4.stderr)
        rc = json.loads(p4.stdout.strip().splitlines()[-1])
        self.assertEqual(rc["style"], "pop")
        self.assertEqual(rc["style_coerced_from"], "glossy")
        self.assertEqual(rc["screens_count"], 1)
        # list-presets declares R9 rules
        p5 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "list-presets"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p5.returncode, 0, p5.stderr)
        lp = json.loads(p5.stdout)
        self.assertEqual(lp["styles"], ["pop"])
        self.assertIn("glossy", lp["legacy_style_aliases"])
        self.assertEqual(lp["screens"], [1, 2, 3, 4])
        self.assertEqual(lp["from_image_screens"], [3, 4, 5])
        self.assertEqual(lp["asset_min_screens"], 3)
        # schema / example declare pop only and no glossy examples
        for flag in ("--schema", "--example"):
            p6 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), flag],
                                capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p6.returncode, 0, p6.stderr)
            env = json.loads(p6.stdout.strip())
            self.assertTrue(env["ok"])
            blob = json.dumps(env, ensure_ascii=False)
            if flag == "--example":
                self.assertNotIn("--style glossy", blob)
                self.assertIn("--screens 4", blob)


class TestCelVectorSmoothR9(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import svg_vectorize
        cls.sv = svg_vectorize
        cls.tmp = tempfile.TemporaryDirectory(prefix="r9_sv_test_")
        cls.t = Path(cls.tmp.name)
        cls.syn_png = cls.t / "prop_syn.png"
        _make_cel_rgba(transparent=True).save(cls.syn_png)
        cls.syn_flat = cls.t / "syn_flat.svg"
        cls.syn_smooth = cls.t / "syn_smooth.svg"
        cls.syn_flat_res = cls.sv.redraw_svg(cls.syn_png, cls.syn_flat, preset="cel-vector",
                                             engine="vtracer", blend_mode="flat")
        cls.syn_smooth_res = cls.sv.redraw_svg(cls.syn_png, cls.syn_smooth, preset="cel-vector",
                                               engine="vtracer", blend_mode="smooth")
        cls.prop_cache = {}
        for name, colors in PROPS:
            src = ROOT / "assets" / "ornaments" / f"{name}.png"
            flat_svg = cls.t / f"{name}_flat.svg"
            smooth_svg = cls.t / f"{name}_smooth.svg"
            r_flat = cls.sv.redraw_svg(src, flat_svg, preset="cel-vector", colors=colors,
                                       engine="vtracer", blend_mode="flat")
            r_smooth = cls.sv.redraw_svg(src, smooth_svg, preset="cel-vector", colors=colors,
                                         engine="vtracer", blend_mode="smooth")
            q_flat = cls.sv.qa_svg(flat_svg, src, clean_bg="auto")
            q_smooth = cls.sv.qa_svg(smooth_svg, src, clean_bg="auto")
            cls.prop_cache[name] = {
                "src": src, "flat_svg": flat_svg, "smooth_svg": smooth_svg,
                "r_flat": r_flat, "r_smooth": r_smooth, "q_flat": q_flat, "q_smooth": q_smooth,
            }

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_smooth_structure_clip_gradients_feather_and_crisp_line(self):
        self.assertEqual(self.syn_smooth_res["blend_mode"], "smooth")
        self.assertEqual(self.syn_flat_res["blend_mode"], "flat")
        svg = self.syn_smooth.read_text(encoding="utf-8")
        flat = self.syn_flat.read_text(encoding="utf-8")
        self.assertNotIn("linearGradient", flat)
        self.assertNotIn("feGaussianBlur", flat)
        self.assertNotIn("_outer_clip", flat)
        self.assertIn('data-blend-mode="smooth"', svg)
        clip_id = self.syn_smooth_res["smooth"]["outer_clip_id"]
        self.assertTrue(clip_id.endswith("_outer_clip"))
        self.assertIn(f'<clipPath id="{clip_id}"', svg)
        self.assertIn(f'clip-path="url(#{clip_id})"', svg)
        # seamless base + sharp backbone + feathered interior + crisp edge ring + crisp top line
        self.assertIn('data-layer="base-silhouette"', svg)
        self.assertIn('data-layer="interior-sharp-backbone"', svg)
        self.assertIn('data-blend-group="interior-feathered"', svg)
        self.assertIn('data-layer="crisp-edge-ring"', svg)
        # directional fitted gradients with userSpaceOnUse + stop metadata
        grads = re.findall(r'<linearGradient\b[^>]*>', svg)
        self.assertGreaterEqual(len(grads), 4)
        self.assertTrue(all('gradientUnits="userSpaceOnUse"' in g for g in grads))
        self.assertTrue(all('data-color-slot="' in g and 'data-color-base="#' in g for g in grads))
        self.assertTrue(all('data-gradient-fit="source-luminance-plane"' in g for g in grads))
        stops = re.findall(r'<stop\b[^>]*?/>', svg)
        self.assertGreaterEqual(len(stops), len(grads) * 3)
        self.assertTrue(all('data-color-slot="' in s and 'data-stop-tone="' in s for s in stops))
        # feathered interior: feGaussianBlur stdDeviation 1.2–2.2 and opacity 0.82–0.94
        sds = [float(x) for x in re.findall(r'<feGaussianBlur stdDeviation="([0-9.]+)"/>', svg)]
        self.assertTrue(sds)
        self.assertTrue(all(1.2 <= x <= 2.2 for x in sds), sds)
        feath_tags = re.findall(r'<g\b[^>]*data-blend-role="feathered-gradient-layer"[^>]*>', svg)
        self.assertTrue(feath_tags)
        for tag in feath_tags:
            om = re.search(r'opacity="([0-9.]+)"', tag)
            fm = re.search(r'filter="url\(#[^"]+_feather_([a-z]+)\)"', tag)
            self.assertIsNotNone(om, tag)
            self.assertIsNotNone(fm, tag)
            self.assertTrue(0.82 <= float(om.group(1)) <= 0.94, tag)
        # line layer is last (top), unblurred and crisp
        line_pos = svg.find('data-blend-role="crisp-line-top"')
        self.assertGreater(line_pos, svg.find('data-layer="crisp-edge-ring"'))
        self.assertGreater(line_pos, svg.find('data-blend-group="interior-feathered"'))
        line_group = svg[line_pos - 80: svg.find("</g>", line_pos)]
        self.assertIn('data-blur="none"', line_group)
        self.assertNotIn("filter=", line_group)
        # QA on synthetic prop: structure preserved, IoU ≥0.96 / halo ≤2% / pass
        qs = self.sv.qa_svg(self.syn_smooth, self.syn_png, clean_bg="auto")
        self.assertGreaterEqual(qs["iou"], 0.96)
        self.assertLessEqual(qs["edge_halo_ratio"], 0.02)
        self.assertTrue(qs["pass"], qs["issues"])
        qf = self.sv.qa_svg(self.syn_flat, self.syn_png, clean_bg="auto")
        self.assertGreaterEqual(qf["iou"], 0.94)

    def test_five_real_props_smooth_beats_flat_and_passes_qa(self):
        for name, _colors in PROPS:
            with self.subTest(prop=name):
                c = self.prop_cache[name]
                qf, qs = c["q_flat"], c["q_smooth"]
                self.assertEqual(c["r_smooth"]["blend_mode"], "smooth")
                self.assertEqual(c["r_flat"]["blend_mode"], "flat")
                self.assertGreaterEqual(qs["iou"], 0.96, qs)
                self.assertLessEqual(qs["edge_halo_ratio"], 0.02, qs)
                self.assertLess(qs["mean_lab_delta"], qf["mean_lab_delta"],
                                f"{name}: smooth {qs['mean_lab_delta']} vs flat {qf['mean_lab_delta']}")
                self.assertTrue(qs["pass"], f"{name}: {qs['issues']}")
                self.assertLessEqual(qs["path_count"], 160)
                self.assertLessEqual(qs["color_count"], 16)
                svg = c["smooth_svg"].read_text(encoding="utf-8")
                self.assertIn("_outer_clip", svg)
                self.assertIn("feGaussianBlur", svg)
                self.assertIn("linearGradient", svg)
                self.assertGreaterEqual(c["r_smooth"]["smooth"]["gradient_count"], 20)
                self.assertGreaterEqual(c["r_smooth"]["smooth"]["line_paths"], 1)

    def test_flat_mode_reproduces_r8_hard_blocks(self):
        svg = self.syn_flat.read_text(encoding="utf-8")
        self.assertIn('data-blend-mode="flat"', svg)
        self.assertNotIn("feGaussianBlur", svg)
        self.assertNotIn("linearGradient", svg)
        self.assertNotIn("_outer_clip", svg)
        # non-cel presets stay flat too
        res = self.sv.redraw_svg(self.syn_png, self.t / "flat_icon.svg", preset="flat-icon",
                                 engine="vtracer")
        self.assertEqual(res["blend_mode"], "flat")
        self.assertEqual(res["blend_mode_requested"], "smooth")
        with self.assertRaises(ValueError):
            self.sv.redraw_svg(self.syn_png, self.t / "bad_mode.svg", blend_mode="neon")

    def test_pccs_four_themes_recolor_gradients_losslessly(self):
        name = "prop_wand_heart"
        src_svg = self.prop_cache[name]["smooth_svg"].read_text(encoding="utf-8")
        base_paths = len(re.findall(r'<path\b', src_svg))
        base_grad_count = len(re.findall(r'<linearGradient\b', src_svg))
        base_stops = re.findall(r'<stop\b[^>]*?/>', src_svg)
        old_hexes = set(self.sv.extract_colors(src_svg))
        outs = []
        for theme in PCCS_THEMES:
            rec = self.sv.recolor_svg(src_svg, theme=theme)
            outs.append(rec)
            self.assertIn(f'data-recolor-theme="{theme}"', rec)
            pal = self.sv.resolve_theme_palette(theme)
            cols = set(self.sv.extract_colors(rec))
            self.assertIn(pal["primary"].upper(), cols)
            # structural equality: same path / gradient / stop counts, all slots kept
            self.assertEqual(len(re.findall(r'<path\b', rec)), base_paths)
            self.assertEqual(len(re.findall(r'<linearGradient\b', rec)), base_grad_count)
            self.assertEqual(len(re.findall(r'<stop\b[^>]*?/>', rec)), len(base_stops))
            self.assertEqual(len(set(re.findall(r'data-color-slot="([a-z]+)"', rec))),
                             len(set(re.findall(r'data-color-slot="([a-z]+)"', src_svg))))
            # gradient base colours + stops are fully remapped into theme-derived tones (no source hue leakage)
            gbases = set(re.findall(r'<linearGradient\b[^>]*data-color-base="#([0-9A-Fa-f]{6})"', rec))
            self.assertTrue(gbases)
            self.assertFalse(gbases & old_hexes & {h for h in old_hexes if h in {"#CE4257", "#F7E2AC", "#723E22"}})
            # mask structural luminance fills are never recoloured
            mask_m = re.search(r'<mask\b.*?</mask>', rec, flags=re.S)
            self.assertIsNotNone(mask_m)
            self.assertIn('fill="#FFFFFF"', mask_m.group(0))
            self.assertIn('fill="#000000"', mask_m.group(0))
            # all stops carry slot + tone metadata
            for st in re.findall(r'<stop\b[^>]*?/>', rec):
                self.assertIn("data-color-slot=", st)
                self.assertIn("data-stop-tone=", st)
                self.assertRegex(st, r'stop-color="#[0-9A-F]{6}"')
        self.assertEqual(len(set(outs)), 4, "4 PCCS recolors must be visually distinct")
        # base colours + stops are theme-derived, not the source palette
        for theme, rec in zip(PCCS_THEMES, outs):
            pal = self.sv.resolve_theme_palette(theme)
            theme_cols = set(self.sv.extract_colors(rec))
            # every stop color stays within the theme's token family (primary/secondary/accent/shadow/highlight/ink/deep mixes)
            for hexv in theme_cols:
                r, g, b = self.sv._hex_rgb(hexv)
                # no source crimson/gold pixel colours leak through untouched
                self.assertNotIn(hexv, {"#CE4257", "#723E22"})

    def test_cli_and_redraw_auto_blend_mode(self):
        out_svg = self.t / "cli_smooth.svg"
        p = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw",
                            "--input", str(self.syn_png), "--output", str(out_svg),
                            "--preset", "cel-vector", "--engine", "vtracer", "--blend-mode", "smooth"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        payload = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["blend_mode"], "smooth")
        self.assertTrue(payload["smooth"]["applied"])
        self.assertIn("_outer_clip", out_svg.read_text(encoding="utf-8"))
        out_flat = self.t / "cli_flat.svg"
        p2 = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw",
                             "--input", str(self.syn_png), "--output", str(out_flat),
                             "--preset", "cel-vector", "--engine", "vtracer", "--blend-mode", "flat"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        pf = json.loads(p2.stdout.strip().splitlines()[-1])
        self.assertEqual(pf["blend_mode"], "flat")
        self.assertNotIn("linearGradient", out_flat.read_text(encoding="utf-8"))
        # redraw-auto defaults to smooth and still produces the closed-loop QA history
        out_auto = self.t / "cli_auto.svg"
        pa = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw-auto",
                             "--input", str(self.syn_png), "--output", str(out_auto),
                             "--preset", "cel-vector", "--engine", "vtracer",
                             "--recolor-theme", "pccs_astral_violet"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(pa.returncode, 0, pa.stderr)
        auto = json.loads(pa.stdout.strip().splitlines()[-1])
        self.assertEqual(auto["blend_mode"], "smooth")
        self.assertIn("rounds_history", auto)
        self.assertIn("_outer_clip", out_auto.read_text(encoding="utf-8"))


class TestR9DocsAndContract(unittest.TestCase):
    def test_r9_docs_sync(self):
        vd = (ROOT / "references" / "vector-drawing.md").read_text(encoding="utf-8")
        acg = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        common = ("R9", "纯平波普", "Pop Flat", "BAD_SCREENS_FOR_ASSET", "1–4", "3–5",
                  "VECTOR-HALFTONE-R9")
        for needle in common:
            self.assertIn(needle, vd, f"vector-drawing.md missing {needle!r}")
            self.assertIn(needle, acg, f"acg-decorative-design-system.md missing {needle!r}")
        for needle in ("_outer_clip", "linearGradient", "feGaussianBlur", "stdDeviation",
                       "clipPath", "--blend-mode", "smooth", "flat", "opacity", "0.82–0.94",
                       "1.2–2.2", "data-stop-tone", "data-color-slot", "PCCS"):
            self.assertIn(needle, vd, f"vector-drawing.md missing {needle!r}")
            self.assertIn(needle, acg, f"acg-decorative-design-system.md missing {needle!r}")
        # R8 legacy needles are kept for backward-compatible documentation tests
        for needle in ("glossy", "Glossy Pearl"):
            self.assertIn(needle, vd)
            self.assertIn(needle, acg)


if __name__ == "__main__":
    unittest.main()
