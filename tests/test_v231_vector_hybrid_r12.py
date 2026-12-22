#!/usr/bin/env python3
"""Artboard V2.3.1 VECTOR-HYBRID-R12 verification suite.

Covers the dual-track R12 refinement:
  - `scripts/_vector_artist.py` (artist): dual-threshold hysteresis line linking + micro-bridge
    gap closing + sub-pixel Gaussian -> corner-preserving Taubin (4 rounds) -> Philip Schneider
    cubic Bezier smooth line rebuild (0 jagged steps, far fewer fragments); hard-facet barrier
    (gradient ridge OR high cross-boundary dE straight polygonal crease) blocking RAG merges;
    35-degree corner locks + exact L facet edges; adaptive 45-75 facet budget; star_wand dE < 9.8.
  - `scripts/svg_vectorize.py` (gradient): soft-area micro-speckle cleanup (area < 22px2 and
    ring dE < 14, never line / highlight / hard-facet gradient), zero feGaussianBlur, IoU >= 0.994.
  - R11/R10/R9/R8 compatibility + docs sync in references/vector-drawing.md &
    references/acg-decorative-design-system.md.
"""
from __future__ import annotations

import json
import re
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

PROPS = [
    ("prop_bow_red", 12),
    ("prop_ribbon_pastel", 12),
    ("prop_wand_heart", 12),
    ("prop_teacup", 12),
    ("prop_star_wand", 14),
]
PCCS_THEMES = ["pccs_cherry_tea", "pccs_peach_mint", "pccs_astral_violet", "pccs_sky_ribbon"]


def _sharpness_200(svg_text: str, width: int, height: int, sv) -> float:
    import cv2
    img = sv.rasterize_svg(svg_text, width, height, scale=2)
    a = np.asarray(img.convert("RGBA"), dtype=np.float32)
    alpha = a[..., 3] / 255.0
    rgb = a[..., :3] * alpha[..., None] + 240.0 * (1.0 - alpha[..., None])
    gray = (rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114).astype(np.float32)
    fg = (a[..., 3] >= 128).astype(np.uint8)
    fg_er = cv2.erode(fg, np.ones((9, 9), np.uint8)) > 0
    if int(fg_er.sum()) < 20:
        fg_er = fg > 0
    lap = cv2.Laplacian(gray, cv2.CV_32F, ksize=3)
    return float(lap[fg_er].var())


def _line_path_ds(svg_text: str):
    m = re.search(r'<g\b[^>]*data-blend-role="crisp-line-top"[^>]*>(.*?)</g>', svg_text, flags=re.S)
    if not m:
        return []
    return re.findall(r'<path\b[^>]*?\bd="([^"]*)"', m.group(1))


class TestArtistR12(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import svg_vectorize
        cls.sv = svg_vectorize
        cls.tmp = tempfile.TemporaryDirectory(prefix="r12_hybrid_test_")
        cls.t = Path(cls.tmp.name)
        cls.cache = {}
        for name, colors in PROPS:
            src = ROOT / "assets" / "ornaments" / f"{name}.png"
            with Image.open(src) as im:
                w, h = im.size
            a_svg = cls.t / f"{name}_artist.svg"
            g_svg = cls.t / f"{name}_gradient.svg"
            s_svg = cls.t / f"{name}_soft.svg"
            r_art = cls.sv.redraw_svg(src, a_svg, preset="cel-vector", colors=colors,
                                      engine="vtracer", blend_mode="artist")
            r_grad = cls.sv.redraw_svg(src, g_svg, preset="cel-vector", colors=colors,
                                       engine="vtracer", blend_mode="gradient")
            r_soft = cls.sv.redraw_svg(src, s_svg, preset="cel-vector", colors=colors,
                                       engine="vtracer", blend_mode="soft")
            qa_a = cls.sv.qa_svg(a_svg, src, colors_hint=colors, speckle_hint=16, clean_bg="auto")
            qa_g = cls.sv.qa_svg(g_svg, src, colors_hint=colors, speckle_hint=16, clean_bg="auto")
            cls.cache[name] = {
                "src": src, "w": w, "h": h, "colors": colors,
                "res_artist": r_art, "res_gradient": r_grad, "res_soft": r_soft,
                "qa_artist": qa_a, "qa_gradient": qa_g,
                "text_artist": a_svg.read_text(encoding="utf-8"),
                "text_gradient": g_svg.read_text(encoding="utf-8"),
                "sharp_artist": _sharpness_200(a_svg.read_text(encoding="utf-8"), w, h, cls.sv),
                "sharp_soft": _sharpness_200(s_svg.read_text(encoding="utf-8"), w, h, cls.sv),
            }

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_r12_artist_line_smooth_and_hard_facet_attrs(self):
        for name in ("prop_wand_heart", "prop_star_wand", "prop_bow_red"):
            with self.subTest(prop=name):
                c = self.cache[name]
                text = c["text_artist"]
                art = c["res_artist"]["artist"]
                self.assertEqual(art["version"], "r11-antitrace-structure-gradient-shared-topology")
                self.assertIn('data-artist-revision="r12-hybrid-facet-line"', text)
                self.assertIn('data-line-smooth="subpixel-gauss-taubin-schneider"', text)
                self.assertIn('data-hard-facet-corner-deg="35"', text)
                self.assertEqual(art["hard_facet_corner_deg"], 35.0)
                self.assertEqual(len(re.findall(r"<feGaussianBlur\b", text)), 0)
                self.assertEqual(len(re.findall(r"<filter\b", text)), 0)
                self.assertEqual(art["blur_filters"], 0)
                self.assertEqual(art["speckle_facets"], 0)
                # hysteresis line components worker stats
                ls = art["line_stats"]
                self.assertGreater(ls["hyst_px"], 0)
                self.assertGreater(ls["bridged_px"], ls["line_px_r11"] - 1)
                self.assertEqual(art["line_components"], ls["line_components"])
                self.assertEqual(art["line_fragments_r11"], ls["line_fragments_r11"])
                self.assertLess(art["line_components"], art["line_fragments_r11"])
                self.assertEqual(len(re.findall(r'data-line-tone-group="', text)), art["line_paths"])
                self.assertEqual(len(re.findall(r'data-blend-role="crisp-line"', text)), art["line_paths"])
                # smooth line rebuild: 2x gauss -> Taubin(4) -> Schneider C curves only
                self.assertEqual(art["line_smooth_method"], "subpixel-gauss-taubin-schneider")
                self.assertEqual(art["line_meta"]["line_taubin_rounds"], 4)
                self.assertEqual(art["line_meta"]["line_smooth_sigma"], 0.85)
                self.assertEqual(art["line_meta"]["line_bezier_tolerance"], 0.55)
                self.assertGreater(art["line_curve_segments"], 50)
                line_ds = _line_path_ds(text)
                self.assertEqual(len(line_ds), art["line_paths"])
                for d in line_ds:
                    cmds = set(re.findall(r"[A-Za-z]", d))
                    self.assertTrue(cmds <= {"M", "C", "Z"}, cmds)
                    self.assertIn("C", cmds)
                self.assertGreaterEqual(art["line_meta"]["line_contours"], 1)
                # hard facet barrier + L edges + 35deg corner lock
                self.assertEqual(art["hard_facet_corner_deg"], 35.0)
                self.assertGreater(art["hard_facet_edges"], 0)
                self.assertGreater(art["hard_facet_chains"], 0)
                self.assertIn("data-hard-facet-edges=", text)
                self.assertIn("data-hard-facet-line-segments=", text)
                self.assertIn("data-facet-budget=", text)
                self.assertEqual(len(re.findall(r'data-blend-role="artist-facet"', text)), art["facet_count"])
                self.assertEqual(len(re.findall(r'data-blend-role="artist-facet-overlay"', text)),
                                 art["facet_count"])
                # shared topology curves now include exact L facet-edge segments
                self.assertGreater(art["hard_facet_line_segments"], 0)
                self.assertGreater(art["hard_facet_line_cmds"], 0)
                self.assertRegex(text, r'd="[^"]*\bL\d')

    def test_hysteresis_bridges_broken_line_units(self):
        import _vector_artist as va
        h, w = 64, 96
        fg = np.zeros((h, w), dtype=bool)
        fg[12:52, 8:88] = True
        L = np.full((h, w), 80.0, dtype=np.float32)
        L_bg = np.full((h, w), 84.0, dtype=np.float32)
        # 3px thick dark stroke with an intentional 2px gap + one isolated dark dot
        L[28:31, 18:44] = 26.0
        L[28:31, 46:72] = 26.0
        L_bg[24:35, 14:76] = 84.0
        L[16:18, 16:18] = 26.0
        L_bg[14:20, 14:20] = 84.0
        res = va._detect_line_mask(fg, L, L_bg)
        line = res["line"]
        st = res["stats"]
        self.assertTrue(line[28:31, 44].any() or line[28:31, 45].any(), "2px gap not bridged")
        import cv2
        n_before, _ = cv2.connectedComponents(
            va._legacy_line_mask(fg, L, L_bg).astype(np.uint8), 8)
        n_after, _ = cv2.connectedComponents(line.astype(np.uint8), 8)
        self.assertTrue(st["bridged_px"] >= st["line_px_r11"])
        self.assertGreaterEqual(st["line_components"], 1)
        self.assertLessEqual(n_after, n_before + 1)
        # zero-blur smooth rebuild on a simple mask: pure C-curve closed subpath
        d, meta = va._vectorize_line_mask(line)
        self.assertTrue(d)
        self.assertTrue(set(re.findall(r"[A-Za-z]", d)) <= {"M", "C", "Z"})
        self.assertGreater(meta["line_curve_segments"], 3)

    def test_five_props_r12_gates_and_budget(self):
        ratios = []
        budgets = {}
        for name, _colors in PROPS:
            with self.subTest(prop=name):
                c = self.cache[name]
                art = c["res_artist"]["artist"]
                qa = c["qa_artist"]
                self.assertEqual(c["res_artist"]["blend_mode"], "artist")
                self.assertEqual(art["speckle_facets"], 0)
                fb = art["facet_budget"]
                self.assertEqual(fb["min"], 45)
                self.assertEqual(fb["max"], 75)
                self.assertEqual(fb["base"], 55)
                self.assertGreaterEqual(art["facet_count"], 45)
                self.assertLessEqual(art["facet_count"], 75)
                self.assertEqual(art["facet_count"], fb["effective"])
                budgets[name] = art["facet_count"]
                self.assertGreaterEqual(art["min_facet_area"], art["min_area_rule"] - 1e-6)
                self.assertGreater(art["bezier_segments"], 50)
                self.assertLess(art["bezier_segments"], 2600)
                self.assertGreaterEqual(art["line_paths"], 1)
                self.assertGreater(art["hard_facet_edges"], 0)
                # QA gates
                self.assertGreaterEqual(qa["iou"], 0.985, qa)
                self.assertLessEqual(qa["mean_lab_delta"], 12.0, qa)
                self.assertLessEqual(qa["edge_halo_ratio"], 0.02, qa)
                self.assertTrue(qa["pass"], qa["issues"])
                self.assertLessEqual(qa["path_count"], 160)
                self.assertLessEqual(qa["color_count"], 24)
                # line fragments clearly reduced vs R11 single-threshold rule
                self.assertLess(art["line_components"], art["line_fragments_r11"])
                # sharpness 200% still clearly above R9 soft
                ratio = c["sharp_artist"] / max(c["sharp_soft"], 1e-6)
                ratios.append(ratio)
                self.assertGreater(ratio, 1.25, f"{name}: sharpness ratio {ratio:.2f}")
        # gem / multi-facet props earn the adaptive quota; soft props stay at base 55
        self.assertGreater(budgets["prop_star_wand"], 55)
        self.assertGreater(budgets["prop_wand_heart"], 55)
        self.assertLessEqual(budgets["prop_bow_red"], 55)
        self.assertLessEqual(budgets["prop_ribbon_pastel"], 55)
        self.assertGreater(sum(ratios) / len(ratios), 1.6, ratios)

    def test_star_wand_delta_e_below_9_8_and_gem_facets(self):
        c = self.cache["prop_star_wand"]
        art = c["res_artist"]["artist"]
        qa = c["qa_artist"]
        self.assertLess(qa["mean_lab_delta"], 9.8, qa["mean_lab_delta"])
        self.assertGreater(art["facet_count"], 55)
        self.assertGreaterEqual(art["hard_facet_edges"], 20)
        self.assertGreater(art["hard_facet_line_segments"], 50)
        self.assertEqual(c["res_artist"]["artist"]["facet_budget"]["hidden_poly_facets"] > 1, True)
        heart = self.cache["prop_wand_heart"]
        self.assertGreater(heart["res_artist"]["artist"]["facet_count"], 55)
        self.assertLess(heart["qa_artist"]["mean_lab_delta"], 10.0)
        self.assertGreater(heart["res_artist"]["artist"]["hard_facet_edges"], 20)

    def test_r12_recolor_still_lossless(self):
        text = self.cache["prop_star_wand"]["text_artist"]
        base_paths = len(re.findall(r"<path\b", text))
        base_lin = len(re.findall(r"<linearGradient\b", text))
        base_rad = len(re.findall(r"<radialGradient\b", text))
        base_stops = re.findall(r"<stop\b[^>]*?/>", text)
        base_op = [(re.search(r'stop-opacity="([0-9.]+)"', s).group(1) if "stop-opacity=" in s else None)
                   for s in base_stops]
        self.assertTrue(any(x is not None for x in base_op))
        self.assertIn("0.72", base_op)
        outs = []
        for theme in PCCS_THEMES:
            rec = self.sv.recolor_svg(text, theme=theme)
            outs.append(rec)
            self.assertIn(f'data-recolor-theme="{theme}"', rec)
            self.assertEqual(len(re.findall(r"<path\b", rec)), base_paths)
            self.assertEqual(len(re.findall(r"<linearGradient\b", rec)), base_lin)
            self.assertEqual(len(re.findall(r"<radialGradient\b", rec)), base_rad)
            rec_stops = re.findall(r"<stop\b[^>]*?/>", rec)
            self.assertEqual(len(rec_stops), len(base_stops))
            rec_op = [(re.search(r'stop-opacity="([0-9.]+)"', s).group(1) if "stop-opacity=" in s else None)
                      for s in rec_stops]
            self.assertEqual(rec_op, base_op)
        self.assertEqual(len(set(outs)), 4)

    def test_r12_gradient_micro_speckle_real_props(self):
        for name, _colors in PROPS:
            with self.subTest(prop=name):
                c = self.cache[name]
                g = c["res_gradient"]["gradient"]
                qa = c["qa_gradient"]
                text = c["text_gradient"]
                self.assertEqual(c["res_gradient"]["blend_mode"], "gradient")
                self.assertEqual(len(re.findall(r"<feGaussianBlur\b", text)), 0)
                self.assertEqual(len(re.findall(r"<filter\b", text)), 0)
                self.assertIn('data-gradient-version="r10-zero-blur-cross-boundary-alpha-ramp"', text)
                self.assertIn('data-gradient-revision="r12-soft-micro-speckle-cleanup"', text)
                self.assertIn("data-micro-speckle-rule=", text)
                self.assertIn("data-micro-speckle-absorbed=", text)
                ms = g["micro_speckle"]
                self.assertEqual(ms["rule"]["max_area_px"], 22)
                self.assertEqual(ms["rule"]["max_delta_e"], 14.0)
                self.assertEqual(ms["absorbed"], len(ms["absorbed_meta"]))
                self.assertGreaterEqual(ms["absorbed"], 0)
                for m in ms["absorbed_meta"]:
                    self.assertLess(m["area"], 22)
                    self.assertLess(m["delta_e"], 14.0)
                    self.assertNotIn(m["slot"], ("line", "highlight"))
                self.assertTrue(qa["pass"], qa["issues"])
                self.assertGreaterEqual(qa["iou"], 0.994, qa)
                self.assertLessEqual(qa["edge_halo_ratio"], 0.02, qa)
                self.assertLessEqual(qa["path_count"], 160)
        star = self.cache["prop_star_wand"]["res_gradient"]["gradient"]["micro_speckle"]
        self.assertGreaterEqual(star["absorbed"], 1)
        self.assertGreaterEqual(star["protected_hard_facet"], 1)

    def test_micro_speckle_unit_absorption_and_protection(self):
        import svg_vectorize as sv
        w, h = 96, 64
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        rgba[8:56, 8:88] = [216, 160, 160, 255]
        labels = np.full((h, w), -1, dtype=np.int32)
        labels[8:56, 8:88] = 0
        # near speck (soft, dE < 14) -> must be absorbed
        rgba[20:24, 20:24] = [208, 168, 160, 255]
        labels[20:24, 20:24] = 1
        # far-colour speck (dE >> 14) -> kept
        rgba[20:24, 40:44] = [48, 96, 240, 255]
        labels[20:24, 40:44] = 2
        # highlight speck -> always protected
        rgba[20:24, 60:64] = [240, 224, 224, 255]
        labels[20:24, 60:64] = 3
        # dark hard-facet bar + near speck next to it (high local gradient) -> hard protected
        rgba[36:52, 24:30] = [40, 30, 46, 255]
        labels[36:52, 24:30] = 4
        rgba[40:43, 32:35] = [209, 169, 159, 255]
        labels[40:43, 32:35] = 5
        palette = [
            {"hex": "#D8A0A0", "slot": "primary"},
            {"hex": "#D0A8A0", "slot": "secondary"},
            {"hex": "#3060F0", "slot": "accent"},
            {"hex": "#F0E0E0", "slot": "highlight"},
            {"hex": "#281E2E", "slot": "line"},
            {"hex": "#D1A99F", "slot": "secondary"},
        ]
        svg_flat = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="64" viewBox="0 0 96 64">'
            '<g data-color-slot="primary"><path fill="#D8A0A0" d="M8 8 L88 8 L88 56 L8 56 Z"/></g>'
            '<g data-color-slot="secondary">'
            '<path fill="#D0A8A0" d="M20 20 L24 20 L24 24 L20 24 Z"/>'
            '<path fill="#D1A99F" d="M32 40 L35 40 L35 43 L32 43 Z"/></g>'
            '<g data-color-slot="accent"><path fill="#3060F0" d="M40 20 L44 20 L44 24 L40 24 Z"/></g>'
            '<g data-color-slot="highlight"><path fill="#F0E0E0" d="M60 20 L64 20 L64 24 L60 24 Z"/></g>'
            '<g data-color-slot="line"><path fill="#281E2E" d="M24 36 L30 36 L30 52 L24 52 Z"/></g>'
            '</svg>'
        )
        cleaned = Image.fromarray(rgba, "RGBA")
        out, stats = sv._gradientify_cel_svg(svg_flat, cleaned, rgba, palette, labels,
                                             input_name="unit_speck", seed=7)
        ms = stats["micro_speckle"]
        absorbed_colors = [m["color"] for m in ms["absorbed_meta"]]
        self.assertIn("#D0A8A0", absorbed_colors)
        self.assertNotIn("#3060F0", absorbed_colors)
        self.assertNotIn("#F0E0E0", absorbed_colors)
        self.assertGreaterEqual(ms["protected_highlight"], 1)
        self.assertGreaterEqual(ms["protected_hard_facet"], 1)
        self.assertNotIn("#D1A99F", absorbed_colors)
        self.assertEqual(len(re.findall(r"<feGaussianBlur\b", out)), 0)
        self.assertIn('data-micro-speckle-absorbed="%d"' % ms["absorbed"], out)
        # absorbed near speck no longer owns a fill path; kept colours remain
        self.assertNotIn('data-color-base="#D0A8A0"', out)
        self.assertIn('data-color-base="#3060F0"', out)
        self.assertIn('data-color-base="#F0E0E0"', out)


class TestR12DocsAndContract(unittest.TestCase):
    def test_r12_docs_sync(self):
        vd = (ROOT / "references" / "vector-drawing.md").read_text(encoding="utf-8")
        acg = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        common = (
            "R12", "VECTOR-HYBRID-R12", "矢量重绘权威选用铁律", "综合首选", "棱角与宝石金属首选",
            "柔面布料", "丝带", "瓷器插画质感专精", "gradient", "artist", "flat", "soft",
            "hysteresis", "滞后连接", "hard_facet", "35°", "45–75", "9.68", "11.64",
            "微碎块", "22 px²", "ΔE < 14", "r12-hybrid-facet-line", "r12-soft-micro-speckle-cleanup",
            "vector_hybrid_r12_showcase.jpg", "test_v231_vector_hybrid_r12",
            "VECTOR_HYBRID_R12_report.md",
        )
        for needle in common:
            self.assertIn(needle, vd, f"vector-drawing.md missing {needle!r}")
            self.assertIn(needle, acg, f"acg-decorative-design-system.md missing {needle!r}")
        for needle in ("R11", "VECTOR-ANTITRACE-R11", "R10", "三档过渡决策表", "R9", "纯平波普",
                       "VECTOR-GRADIENT-R10", "VECTOR-HALFTONE-R9"):
            self.assertIn(needle, vd, f"vector-drawing.md lost {needle!r}")
            self.assertIn(needle, acg, f"acg-decorative-design-system.md lost {needle!r}")

    def test_r12_module_contract(self):
        va_src = (ROOT / "scripts" / "_vector_artist.py").read_text(encoding="utf-8")
        for needle in ("_detect_line_mask", "LINE_HYST_L_HI", "LINE_HYST_D_LO", "LINE_CLOSE_ITERS",
                       "hysteresis", "_vectorize_line_mask", "subpixel-gauss-taubin-schneider",
                       "LINE_TAUBIN_ROUNDS = 4", "LINE_BEZIER_TOLERANCE = 0.55",
                       "LINE_COLOR_GROUPS = 4", "LINE_INK_DARKEN = 0.80",
                       "_classify_hard_pairs", "_pair_boundary_stats", "_fit_hard_runs",
                       "hard_facet = True", "HARD_FACET_CORNER_DEG = 35.0",
                       "HARD_FACET_LINE_TOL = 0.55", "FACET_BUDGET_MIN = 45",
                       "FACET_BUDGET_MAX = 75", "FACET_DE_THR = 16.0",
                       "FACET_LINE_RMS_REL = 0.045", "ARTIST_REVISION = \"r12-hybrid-facet-line\"",
                       "_line_color_clusters"):
            self.assertIn(needle, va_src, f"_vector_artist.py missing {needle!r}")
        sv_src = (ROOT / "scripts" / "svg_vectorize.py").read_text(encoding="utf-8")
        for needle in ("MICRO_SPECKLE_MAX_AREA = 22", "MICRO_SPECKLE_MAX_DE = 14.0",
                       "MICRO_SPECKLE_HARD_GRAD_RATIO = 1.8", "micro_speckle",
                       "r12-soft-micro-speckle-cleanup", "area-lt-22px2-and-dE-lt-14-and-not-hard-facet"):
            self.assertIn(needle, sv_src, f"svg_vectorize.py missing {needle!r}")


if __name__ == "__main__":
    unittest.main()
