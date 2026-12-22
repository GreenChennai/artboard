#!/usr/bin/env python3
"""Artboard V2.3.1 VECTOR-PARADIGM-R8 verification suite.

Covers:
  - svg_vectorize.py R8: clean background (transparent + white flood-fill + de-halo),
    CIELAB K-Means quantization, semantic color slots, PCCS recolor, QA metrics,
    redraw / redraw-auto closed loop, fallback engine, CLI JSON contracts.
  - halftone_craft.py: 5 preset artists, 2/3 rotated screens (15/75/45), continuous
    radius modulation, pop vs glossy, 4 PCCS themes, from-image transparent/white bg,
    pure <circle> SVG, optional PNG, CLI --schema/--example/--brief.
  - R8 methodology docs + registry/docs script index entry.
"""
from __future__ import annotations

import json
import os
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
VALID_SLOTS = {"highlight", "primary", "secondary", "accent", "shadow", "line"}


def _make_cel_rgba(size=(420, 320), transparent=False, white_bg=False):
    """Synthetic clean cel-vector prop: primary/pink body + gold accent + dark outline + highlight."""
    w, h = size
    if transparent:
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
    else:
        bg = (255, 255, 255, 255) if white_bg else (250, 250, 250, 255)
        im = Image.new("RGBA", (w, h), bg)
        dr = ImageDraw.Draw(im)
    # main body (avoid exact PCCS token colors so recolor swap is obvious)
    dr.ellipse((42, 42, 252, 268), fill=(232, 82, 118, 255), outline=(118, 28, 52, 255), width=6)
    dr.ellipse((78, 78, 170, 170), fill=(246, 158, 180, 255))
    dr.ellipse((102, 102, 148, 160), fill=(255, 250, 244, 255), outline=(242, 222, 214, 255), width=2)
    # gold accent star-ish polygon (different hue, smaller area)
    dr.polygon([(330, 62), (364, 148), (420 - 16, 160), (372, 214), (382, 286), (330, 242),
                (278, 286), (288, 214), (240, 160), (296, 148)], fill=(217, 164, 65, 255),
               outline=(128, 82, 28, 255))
    dr.ellipse((310, 130, 350, 190), fill=(251, 226, 158, 255))
    # isolated 2x2 speck (must be removed by isolated speckle cleanup)
    dr.rectangle((10, 10, 11, 11), fill=(40, 20, 20, 255))
    return im


def _white_composite_rgba(im: Image.Image) -> Image.Image:
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im.convert("RGBA"))
    return bg


class TestSvgVectorizeR8(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import svg_vectorize
        cls.sv = svg_vectorize
        cls.tmp = tempfile.TemporaryDirectory(prefix="r8_sv_test_")
        cls.t = Path(cls.tmp.name)
        cls.transparent_png = cls.t / "prop_transparent.png"
        _make_cel_rgba(transparent=True).save(cls.transparent_png)
        cls.white_png = cls.t / "prop_white.png"
        _white_composite_rgba(_make_cel_rgba(transparent=True)).save(cls.white_png)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_clean_background_white_floodfill_preserves_inner_highlight_and_drops_specks(self):
        im = Image.open(self.white_png).convert("RGBA")
        cleaned, stats = self.sv.clean_background_rgba(im, "auto")
        self.assertEqual(stats["mode"], "white")
        self.assertGreater(stats["bg_removed_px"], 50_000)
        # interior enclosed white-ish highlight must remain opaque
        self.assertEqual(int(cleaned[130, 125, 3]), 255)
        # outer corners must be transparent
        self.assertEqual(int(cleaned[2, 2, 3]), 0)
        self.assertEqual(int(cleaned[-3, -3, 3]), 0)
        cleaned2, removed_px, removed_n = self.sv._remove_isolated_specks(cleaned, max_area=6)
        self.assertGreaterEqual(removed_px, 3)
        self.assertGreaterEqual(removed_n, 1)
        self.assertEqual(int(cleaned2[10, 10, 3]), 0)
        # transparent PNG auto uses alpha path without destructive white keying
        c_alpha, s_alpha = self.sv.clean_background_rgba(_make_cel_rgba(transparent=True), "auto")
        self.assertEqual(s_alpha["mode"], "alpha")
        self.assertEqual(int(c_alpha[130, 125, 3]), 255)
        self.assertEqual(int(c_alpha[2, 2, 3]), 0)

    def test_cielab_kmeans_quantization_clean_blocks(self):
        # noisy continuous gradient must collapse to <= N flat colors
        rng = np.random.default_rng(3)
        yy, xx = np.mgrid[0:120, 0:160]
        arr = np.zeros((120, 160, 4), dtype=np.uint8)
        arr[..., 0] = (40 + 180 * xx / 159 + rng.integers(-8, 9, (120, 160))).clip(0, 255)
        arr[..., 1] = (60 + 140 * yy / 119 + rng.integers(-8, 9, (120, 160))).clip(0, 255)
        arr[..., 2] = (210 - 100 * xx / 159).clip(0, 255)
        arr[..., 3] = 255
        q, palette = self.sv.quantize_cielab(arr, colors=8, seed=5)
        fg = q[..., 3] > 0
        unique = np.unique(q[fg][:, :3], axis=0)
        self.assertLessEqual(len(unique), 8)
        self.assertGreaterEqual(len(palette), 4)
        for e in palette:
            self.assertIn(e["slot"], VALID_SLOTS)
            self.assertIn("hex", e)
        # deterministic with same seed
        q2, p2 = self.sv.quantize_cielab(arr, colors=8, seed=5)
        self.assertEqual([e["hex"] for e in palette], [e["hex"] for e in p2])

    def test_redraw_white_bg_semantic_slots_and_qa(self):
        out_svg = self.t / "redraw_white.svg"
        clean_png = self.t / "redraw_white_clean.png"
        res = self.sv.redraw_svg(self.white_png, out_svg, preset="cel-vector", colors=10,
                                 clean_bg="auto", engine="auto", save_preprocessed=clean_png)
        self.assertTrue(res["ok"])
        self.assertEqual(res["clean_bg"], "white")
        self.assertEqual(res["engine_used"], "vtracer")
        self.assertTrue(res.get("fallback_reason"))
        self.assertLessEqual(res["color_count"], 10)
        self.assertLessEqual(res["paths"], 160)
        svg = out_svg.read_text(encoding="utf-8")
        self.assertIn('data-semantic-slots="1"', svg)
        self.assertIn('data-color-slot-scheme="highlight,primary,secondary,accent,shadow,line"', svg)
        self.assertIn('<g data-color-slot="primary"', svg)
        used_slots = set(re.findall(r'<g data-color-slot="([a-z]+)"', svg))
        self.assertTrue(used_slots <= VALID_SLOTS)
        self.assertGreaterEqual(len(used_slots), 3)
        self.assertIn('data-vectorizer="vtracer-cel-redraw"', svg)
        # QA against the saved preprocessed reference
        qa = self.sv.qa_svg(out_svg, clean_png, colors_hint=10, speckle_hint=16, clean_bg="auto")
        for key in ("iou", "mean_lab_delta", "path_count", "color_count", "edge_halo_ratio", "pass", "suggestions"):
            self.assertIn(key, qa)
        self.assertGreaterEqual(qa["iou"], 0.94)
        self.assertLessEqual(qa["mean_lab_delta"], 12.0)
        self.assertLessEqual(qa["path_count"], 160)
        self.assertLessEqual(qa["edge_halo_ratio"], 0.08)
        self.assertTrue(qa["pass"], qa)
        self.assertEqual(qa["issues"], [])

    def test_redraw_presets_and_pccs_recolor(self):
        base_svg = self.t / "redraw_transparent.svg"
        res = self.sv.redraw_svg(self.transparent_png, base_svg, preset="flat-icon",
                                 clean_bg="auto", engine="vtracer")
        self.assertEqual(res["params"]["preset"], "flat-icon")
        self.assertLessEqual(res["color_count"], 8)
        svg0 = base_svg.read_text(encoding="utf-8")
        self.assertIn('data-redraw-preset="flat-icon"', svg0)
        palette = self.sv.resolve_theme_palette("pccs_cherry_tea")
        self.assertEqual(palette["primary"], "#FF6F95")
        for t in PCCS_THEMES:
            pal = self.sv.resolve_theme_palette(t)
            self.assertIsNotNone(pal, t)
            out = self.sv.recolor_svg(svg0, theme=t)
            self.assertIn(f'data-recolor-theme="{t}"', out)
            cols = set(self.sv.extract_colors(out))
            self.assertGreaterEqual(len(cols), 3)
            # theme's primary token must be represented; old main body color must be fully replaced
            self.assertIn(pal["primary"].upper(), cols)
            self.assertNotIn("#E85276", cols)
            self.assertNotIn("#D9A441", cols)
            # shape/paths/slots preserved — recolor is lossless structural mapping
            self.assertEqual(out.count("<path"), svg0.count("<path"))
            self.assertEqual(len(set(re.findall(r'data-color-slot="([a-z]+)"', out))),
                             len(set(re.findall(r'data-color-slot="([a-z]+)"', svg0))))
        self.assertEqual(len({self.sv.recolor_svg(svg0, theme=t) for t in PCCS_THEMES}), 4)
        # line-art preset works and keeps small palette
        res_line = self.sv.redraw_svg(self.transparent_png, self.t / "line.svg", preset="line-art", engine="vtracer")
        self.assertLessEqual(res_line["color_count"], 5)
        self.assertEqual(res_line["engine_used"], "vtracer")
        # list-themes provides pccs keys
        self.assertTrue(set(PCCS_THEMES) <= set(self.sv.THEME_PALETTES))

    def test_redraw_auto_closed_loop_keeps_best_and_theme(self):
        out_svg = self.t / "auto.svg"
        qa_out = self.t / "auto_qa.json"
        # Force initial QA failure via tight path threshold, so auto-tune must run ≥1 tuning round.
        res = self.sv.redraw_auto(self.white_png, out_svg, preset="cel-vector", max_rounds=2,
                                  thresholds={"max_paths": 2, "min_iou": 0.5}, qa_out=qa_out,
                                  recolor_theme="pccs_astral_violet")
        self.assertTrue(res["ok"])
        self.assertTrue(res["auto_tune"])
        self.assertIn("rounds_history", res)
        self.assertGreaterEqual(len(res["rounds_history"]), 2)
        self.assertLessEqual(len(res["rounds_history"]), 3)
        self.assertGreaterEqual(res["rounds"], len(res["rounds_history"]))
        self.assertIn("qa", res)
        for key in ("iou", "mean_lab_delta", "path_count", "color_count", "edge_halo_ratio", "pass"):
            self.assertIn(key, res["qa"])
        scores = [tuple(h["score"]) for h in res["rounds_history"]]
        best_round = res["rounds_history"][scores.index(max(scores))]["round"]
        self.assertEqual(res["best_round"], best_round)
        self.assertTrue(qa_out.is_file())
        self.assertTrue(out_svg.is_file())
        svg = out_svg.read_text(encoding="utf-8")
        self.assertIn('data-redraw-auto="1"', svg)
        self.assertIn('data-recolor-theme="pccs_astral_violet"', svg)
        self.assertIn("#A798FF", set(self.sv.extract_colors(svg)))
        # If first round had too many paths, tuned speckle should increase in later round
        if res["rounds_history"][0]["qa"]["path_count"] > 2 and len(res["rounds_history"]) >= 2:
            self.assertGreater(res["rounds_history"][1]["params"]["speckle"],
                               res["rounds_history"][0]["params"]["speckle"])

    def test_cli_redraw_qa_recolor_and_error_json(self):
        out_svg = self.t / "cli_redraw.svg"
        clean_png = self.t / "cli_clean.png"
        p = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw",
                            "--input", str(self.white_png), "--output", str(out_svg),
                            "--preset", "cel-vector", "--colors", "10", "--engine", "vtracer",
                            "--save-preprocessed", str(clean_png)],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        payload = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["engine_used"], "vtracer")
        qa_json = self.t / "cli_qa.json"
        p2 = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "qa",
                             "--svg", str(out_svg), "--reference", str(clean_png),
                             "--out", str(qa_json), "--colors", "10", "--speckle", "16"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        qa = json.loads(p2.stdout.strip().splitlines()[-1])
        self.assertTrue(qa["ok"])
        self.assertGreaterEqual(qa["iou"], 0.94)
        self.assertTrue(qa_json.is_file())
        recol = self.t / "cli_recolor.svg"
        p3 = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "recolor",
                             "--input", str(out_svg), "--output", str(recol), "--theme", "pccs_sky_ribbon"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p3.returncode, 0, p3.stderr)
        r3 = json.loads(p3.stdout.strip().splitlines()[-1])
        self.assertIn("#69C9EE", r3["colors"])
        p4 = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw",
                             "--input", str(self.t / "missing.png"), "--output", str(self.t / "x.svg")],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertNotEqual(p4.returncode, 0)
        err = json.loads(p4.stdout.strip().splitlines()[-1])
        self.assertFalse(err["ok"])


class TestHalftoneCraftR8(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import halftone_craft
        import acg_color
        cls.hc = halftone_craft
        cls.acg = acg_color
        cls.tmp = tempfile.TemporaryDirectory(prefix="r8_ht_test_")
        cls.t = Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_presets_pure_circle_angles_and_radius_modulation(self):
        for kind in self.hc.PRESET_KINDS:
            with self.subTest(kind=kind):
                out = self.t / f"{kind}.svg"
                res = self.hc.generate_preset(kind=kind, theme="pccs_astral_violet", style="pop",
                                              width=420, height=260, out=out)
                self.assertTrue(res["ok"])
                svg = out.read_text(encoding="utf-8")
                self.assertGreater(res["ball_count"], 80)
                self.assertEqual(svg.count("<circle"), res["total_circles"])
                self.assertEqual(res["total_circles"], res["ball_count"])
                self.assertEqual(res["glint_count"], 0)
                self.assertNotIn("<path", svg)
                self.assertNotIn("<image", svg)
                self.assertNotIn("<rect", svg)
                self.assertIn('data-halftone-craft="multi-tone-halftone-balls"', svg)
                self.assertIn('data-halftone-style="pop-flat"', svg)
                self.assertIn('data-screen-angles="15,75,45"', svg)
                self.assertEqual(re.findall(r'<g data-screen="([a-z]+)"', svg),
                                 ["primary", "secondary", "highlight"])
                self.assertEqual(re.findall(r'data-screen-angle="([^"]+)"', svg), ["15", "75", "45"])
                self.assertEqual(res["palette"], {"primary": "#A798FF", "secondary": "#79EFE7", "highlight": "#FFA6E5"})
                self.assertNotIn("<radialGradient", svg)
                self.assertNotIn('data-role="glint"', svg)
                for scr in res["screens"]:
                    self.assertGreaterEqual(scr["balls"], 1)
                    self.assertGreater(scr["radius_max"], scr["radius_min"])

    def test_pop_vs_glossy_and_backglow(self):
        pop = self.hc.generate_preset("halftone_orbit", "pccs_sky_ribbon", style="pop",
                                      width=360, height=220, out=self.t / "pop.svg")
        sp = Path(pop["out"]).read_text(encoding="utf-8")
        self.assertNotIn("<radialGradient", sp)
        self.assertNotIn('data-role="glint"', sp)
        self.assertEqual(pop["glint_count"], 0)
        self.assertIn('fill="#69C9EE"', sp)
        self.assertIn('data-halftone-style="pop-flat"', sp)
        # R9: legacy style="glossy" silently coerces to pop-flat, optional backglow still supported
        gl = self.hc.generate_preset("halftone_orbit", "pccs_sky_ribbon", style="glossy", backglow=True,
                                     width=360, height=220, out=self.t / "glossy_bg.svg")
        sg = Path(gl["out"]).read_text(encoding="utf-8")
        self.assertEqual(gl["style"], "pop")
        self.assertEqual(gl.get("style_coerced_from"), "glossy")
        self.assertIn("<radialGradient", sg)
        self.assertIn('data-layer="backglow"', sg)
        self.assertIn('id="ht_glow_primary"', sg)
        self.assertEqual(gl["glint_count"], 0)
        self.assertEqual(sg.count("<circle"), gl["total_circles"] + 3)  # +3 backglow circles

    def test_screens_two_and_theme_swaps(self):
        r2 = self.hc.generate_preset("halftone_bow", "pccs_cherry_tea", screens=2, style="pop",
                                     width=340, height=220)
        self.assertEqual(r2["screens_count"], 2)
        self.assertEqual([s["screen"] for s in r2["screens"]], ["primary", "secondary"])
        outs = []
        for t, expected in (
            ("pccs_cherry_tea", {"primary": "#FF6F95", "secondary": "#F4C56B", "highlight": "#FFFFFF"}),
            ("pccs_peach_mint", {"primary": "#FF7FA5", "secondary": "#27B5A5", "highlight": "#FFFFFF"}),
            ("pccs_astral_violet", {"primary": "#A798FF", "secondary": "#79EFE7", "highlight": "#FFA6E5"}),
            ("pccs_sky_ribbon", {"primary": "#69C9EE", "secondary": "#FF8FAE", "highlight": "#FFFFFF"}),
        ):
            r = self.hc.generate_preset("halftone_ribbon", t, style="glossy", width=300, height=180)
            self.assertEqual(r["palette"], expected)
            self.assertEqual(r["theme"], t)
            self.assertEqual(r["screens_count"], 3)
            outs.append(tuple(s["balls"] for s in r["screens"]))
            svg = self.hc._build_svg  # keep module imported sanity
            self.assertTrue(callable(svg))
        self.assertEqual(len(set(outs)), 1, "theme swap must keep structure/counts identical")
        # custom angles respected
        rc = self.hc.generate_preset("halftone_heart", "pccs_peach_mint", style="pop", width=300, height=200,
                                     angles={"primary": 12.0, "secondary": 72.0, "highlight": 42.0},
                                     out=self.t / "angles.svg")
        sa = Path(rc["out"]).read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'data-screen-angle="([^"]+)"', sa), ["12", "72", "42"])
        self.assertEqual(rc["angles"], {"primary": 12.0, "secondary": 72.0, "highlight": 42.0})

    def test_from_image_transparent_white_theme_swap_and_two_colors(self):
        # synthetic multi-hue prop: pink body + gold accent + white highlight
        transparent = _make_cel_rgba((420, 320), transparent=True)
        png_t = self.t / "prop_t.png"
        png_w = self.t / "prop_w.png"
        transparent.save(png_t)
        _white_composite_rgba(transparent).save(png_w)
        ra = self.hc.generate_from_image(png_t, theme="auto", style="pop", screens=3, width=320,
                                         out=self.t / "from_t.svg")
        self.assertTrue(ra["ok"])
        self.assertEqual(ra["screens_count"], 3)
        self.assertEqual([s["screen"] for s in ra["screens"]], ["primary", "secondary", "highlight"])
        for s in ra["screens"]:
            self.assertGreater(s["balls"], 0)
            self.assertEqual(s["angle"], {"primary": 15.0, "secondary": 75.0, "highlight": 45.0}[s["screen"]])
        self.assertEqual(ra["palette"]["primary"], ra["palette"]["primary"].upper())
        self.assertEqual(len(set(ra["palette"].values())), 3)
        svg = Path(ra["out"]).read_text(encoding="utf-8")
        self.assertNotIn("<image", svg)
        self.assertNotIn("<path", svg)
        self.assertIn('data-source-image="prop_t.png"', svg)
        # white background auto-clean
        rw = self.hc.generate_from_image(png_w, theme="auto", style="glossy", screens=3, width=320,
                                         clean_bg="auto", out=self.t / "from_w.svg")
        self.assertEqual(rw["bg_clean"]["mode"], "white")
        self.assertGreater(rw["bg_clean"]["bg_removed_px"], 30_000)
        self.assertEqual(len(rw["palette"]), 3)
        # theme substitution keeps source partition structure and swaps all 3 screen colors
        rt = self.hc.generate_from_image(png_t, theme="pccs_sky_ribbon", style="pop", screens=3, width=320,
                                         out=self.t / "from_sky.svg")
        self.assertEqual(rt["palette"], {"primary": "#69C9EE", "secondary": "#FF8FAE", "highlight": "#FFFFFF"})
        self.assertEqual([s["balls"] for s in rt["screens"]], [s["balls"] for s in ra["screens"]])
        st = Path(rt["out"]).read_text(encoding="utf-8")
        self.assertIn('data-color="#69C9EE"', st)
        self.assertIn('data-color="#FF8FAE"', st)
        self.assertIn('data-theme="pccs_sky_ribbon"', st)
        # R9 asset floor: from-image requires >= 3 screens (<3 raises BAD_SCREENS_FOR_ASSET)
        with self.assertRaises(ValueError) as ctx:
            self.hc.generate_from_image(png_t, theme="pccs_astral_violet", style="pop", screens=2,
                                        width=260, out=self.t / "from2.svg")
        self.assertIn("BAD_SCREENS_FOR_ASSET", str(ctx.exception))
        # 4-screen asset mode
        r4 = self.hc.generate_from_image(png_t, theme="pccs_astral_violet", style="pop", screens=4,
                                         width=260, out=self.t / "from4.svg")
        self.assertEqual(r4["screens_count"], 4)
        self.assertTrue(all(s["balls"] > 0 for s in r4["screens"]))
        s4 = Path(r4["out"]).read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r'<g data-screen="', s4)), 4)

    def test_optional_png_and_cli_contract(self):
        svg_out = self.t / "cli_star.svg"
        png_out = self.t / "cli_star.png"
        p = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "preset",
                            "--kind", "halftone_star_burst", "--theme", "pccs_peach_mint",
                            "--style", "glossy", "--width", "300", "--height", "200",
                            "--out", str(svg_out), "--png", str(png_out), "--png-scale", "1", "--brief"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        lines = [ln for ln in p.stdout.strip().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, p.stdout)
        payload = json.loads(lines[0])
        self.assertTrue(payload["ok"])
        self.assertTrue(svg_out.is_file())
        self.assertTrue(png_out.is_file())
        im = Image.open(png_out).convert("RGBA")
        self.assertEqual(im.size, (300, 200))
        arr = np.asarray(im)
        self.assertEqual(int(arr[0, 0, 3]), 0)  # transparent canvas corner
        self.assertGreater(int((arr[..., 3] > 128).sum()), 100)
        # --schema / --example envelopes
        for flag, kind in (("--schema", "schema"), ("--example", "example")):
            p2 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), flag],
                                capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p2.returncode, 0, p2.stderr)
            env = json.loads(p2.stdout.strip())
            self.assertTrue(env["ok"])
            self.assertEqual(env["kind"], kind)
            self.assertEqual(env["script"], "halftone_craft.py")
        p3 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "list-presets"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p3.returncode, 0, p3.stderr)
        lp = json.loads(p3.stdout)
        self.assertTrue(set(self.hc.PRESET_KINDS) <= set(lp["presets"]))
        self.assertTrue(set(PCCS_THEMES) <= set(lp["pccs_themes"]))
        # invalid theme returns JSON error + nonzero
        p4 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "preset",
                             "--kind", "halftone_heart", "--theme", "no_such_theme",
                             "--out", str(self.t / "bad.svg")],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertNotEqual(p4.returncode, 0)
        err = json.loads(p4.stdout.strip().splitlines()[-1])
        self.assertFalse(err["ok"])
        self.assertIn("UNKNOWN_THEME", err["detail"])


class TestR8DocsAndRegistry(unittest.TestCase):
    def test_methodology_docs_cover_four_routes_and_prompts(self):
        vd = (ROOT / "references" / "vector-drawing.md").read_text(encoding="utf-8")
        acg = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        for needle in ("四路", "决策矩阵", "OmniSVG", "Cel-Vector", "svg_vectorize.py", "redraw",
                       "--auto-tune", "halftone_craft.py", "pccs_cherry_tea", "pccs_peach_mint",
                       "pccs_astral_violet", "pccs_sky_ribbon", "halftone_ribbon", "halftone_bow",
                       "halftone_star_burst", "halftone_orbit", "halftone_heart", "from-image",
                       "data-color-slot", "edge_halo_ratio", "mean_lab_delta", "15°", "75°", "45°",
                       "pop", "glossy", "clean cel-vector", "纯白背景", "8–12", "qa"):
            self.assertIn(needle, vd, f"vector-drawing.md missing {needle!r}")
        self.assertIn("## 13. R8 权威口径", acg)
        for needle in ("四路矢量", "决策矩阵", "Cel-Vector", "svg_vectorize.py", "redraw-auto",
                       "halftone_craft.py", "halftone_ribbon", "halftone_bow", "halftone_star_burst",
                       "halftone_orbit", "halftone_heart", "from-image", "pccs_cherry_tea",
                       "pccs_peach_mint", "pccs_astral_violet", "pccs_sky_ribbon", "15°", "75°",
                       "45°", "Pop Flat", "Glossy Pearl", "data-color-slot", "qa", "VECTOR_PARADIGM_R8"):
            self.assertIn(needle, acg, f"acg decorative doc missing {needle!r}")

    def test_registry_and_scripts_doc_registered(self):
        reg = json.loads((ROOT / "scripts" / "registry.json").read_text(encoding="utf-8"))
        names = {e["name"]: e for e in reg["scripts"]}
        self.assertIn("halftone_craft.py", names)
        self.assertFalse(names["halftone_craft.py"]["internal"])
        self.assertIn("references/vector-drawing.md", names["halftone_craft.py"]["used_by"])
        self.assertIn("docs/scripts.md", names["halftone_craft.py"]["used_by"])
        self.assertIn("svg_vectorize.py", names)
        docs = (ROOT / "docs" / "scripts.md").read_text(encoding="utf-8")
        self.assertIn("| halftone_craft.py |", docs)
        self.assertIn("| svg_vectorize.py |", docs)


if __name__ == "__main__":
    unittest.main()
