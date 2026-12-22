#!/usr/bin/env python3
"""Artboard V2.3.1 VECTOR-ANTITRACE-R11 verification suite.

Covers `scripts/_vector_artist.py` + `scripts/svg_vectorize.py --blend-mode artist`:
  - edge-preserving smoothing, independent vector line-art separation + cv2.inpaint base
    extension, edge-blocked watershed oversegmentation, zero-speckle absorb, gradient-residual
    RAG merge into 18-55 structure facets, shared-topology planar graph, locked junctions &
    >52deg corners, Taubin (lambda=0.48 / mu=-0.50, 5 rounds), Philip Schneider cubic Bezier,
    two-layer 10-stop 2D linear/radial gradients, residual pure-vector alpha-fade sub-faces
    (stop-opacity 0.72 -> 0.0), zero feGaussianBlur, single outer clipPath + crisp rim/line,
    IoU >= 0.985 / deltaE / halo <= 2% / 5/5 QA PASS, PCCS 4-theme lossless recolor.
  - compatibility: flat / soft (alias smooth, default) / gradient untouched.
  - R11 docs sync in references/vector-drawing.md & acg-decorative-design-system.md.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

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
    ("prop_star_wand", 14),
]


def _make_synthetic_prop(size=(320, 260)):
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    cx, cy, rx, ry = 118.0, 132.0, 86.0, 94.0
    d = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
    body = d <= 1.0
    t = np.clip(d, 0.0, 1.0)[..., None]
    light = np.array([252.0, 186.0, 202.0], dtype=np.float32)
    deep = np.array([184.0, 48.0, 82.0], dtype=np.float32)
    rgb = light * (1.0 - t) + deep * t
    rgba[body, :3] = np.clip(rgb[body], 0, 255).astype(np.uint8)
    rgba[body, 3] = 255
    ring = body & (d >= 0.93)
    rgba[ring, :3] = np.array([96, 22, 44], dtype=np.uint8)
    hd = np.sqrt((xx - 92.0) ** 2 + (yy - 96.0) ** 2)
    hl = (hd <= 36.0) & body & ~ring
    ht = np.clip(hd / 36.0, 0.0, 1.0)[..., None]
    hc = np.array([255.0, 250.0, 240.0], dtype=np.float32) * (1.0 - ht) + \
        np.array([246.0, 150.0, 176.0], dtype=np.float32) * ht
    rgba[hl, :3] = np.clip(hc[hl], 0, 255).astype(np.uint8)
    star = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(star)
    pts = []
    scx, scy, R, r = 238, 150, 64, 30
    for i in range(10):
        ang = -np.pi / 2 + i * np.pi / 5
        rr = R if i % 2 == 0 else r
        pts.append((scx + rr * np.cos(ang), scy + rr * np.sin(ang)))
    dr.polygon(pts, fill=255)
    sm = np.asarray(star) > 0
    ty = np.clip((yy - (scy - R)) / (2 * R), 0.0, 1.0)[..., None]
    grgb = np.array([254.0, 232.0, 168.0], dtype=np.float32) * (1.0 - ty) + \
        np.array([188.0, 118.0, 34.0], dtype=np.float32) * ty
    rgba[sm, :3] = np.clip(grgb[sm], 0, 255).astype(np.uint8)
    rgba[sm, 3] = 255
    er = np.asarray(Image.fromarray((sm * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(5))) > 0
    edge = sm & ~er
    rgba[edge, :3] = np.array([122, 72, 22], dtype=np.uint8)
    glow = (np.sqrt((xx - scx) ** 2 + (yy - scy) ** 2) <= 14) & sm
    rgba[glow, :3] = np.array([255, 249, 230], dtype=np.uint8)
    return Image.fromarray(rgba, "RGBA")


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


class TestArtistR11(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import svg_vectorize
        cls.sv = svg_vectorize
        cls.tmp = tempfile.TemporaryDirectory(prefix="r11_artist_test_")
        cls.t = Path(cls.tmp.name)
        cls.syn_png = cls.t / "prop_syn.png"
        _make_synthetic_prop().save(cls.syn_png)
        cls.syn_svg = cls.t / "syn_artist.svg"
        cls.syn_res = cls.sv.redraw_svg(cls.syn_png, cls.syn_svg, preset="cel-vector",
                                        colors=10, engine="vtracer", blend_mode="artist")
        cls.syn_qa = cls.sv.qa_svg(cls.syn_svg, cls.syn_png, clean_bg="auto")
        cls.syn_text = cls.syn_svg.read_text(encoding="utf-8")
        cls.prop_cache = {}
        for name, colors in PROPS:
            src = ROOT / "assets" / "ornaments" / f"{name}.png"
            with Image.open(src) as im:
                w, h = im.size
            a_svg = cls.t / f"{name}_artist.svg"
            s_svg = cls.t / f"{name}_soft.svg"
            r_art = cls.sv.redraw_svg(src, a_svg, preset="cel-vector", colors=colors,
                                      engine="vtracer", blend_mode="artist")
            r_soft = cls.sv.redraw_svg(src, s_svg, preset="cel-vector", colors=colors,
                                       engine="vtracer", blend_mode="soft")
            qa = cls.sv.qa_svg(a_svg, src, clean_bg="auto")
            text = a_svg.read_text(encoding="utf-8")
            soft_text = s_svg.read_text(encoding="utf-8")
            cls.prop_cache[name] = {
                "src": src, "w": w, "h": h, "colors": colors,
                "svg": a_svg, "soft_svg": s_svg, "res": r_art, "res_soft": r_soft,
                "qa": qa, "text": text, "soft_text": soft_text,
                "sharp_artist": _sharpness_200(text, w, h, cls.sv),
                "sharp_soft": _sharpness_200(soft_text, w, h, cls.sv),
            }

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_structure_zero_blur_shared_topology(self):
        res, text, qa = self.syn_res, self.syn_text, self.syn_qa
        self.assertEqual(res["blend_mode"], "artist")
        self.assertEqual(res["blend_mode_requested"], "artist")
        art = res["artist"]
        self.assertTrue(art["applied"])
        self.assertEqual(len(re.findall(r"<feGaussianBlur\b", text)), 0)
        self.assertEqual(len(re.findall(r"<filter\b", text)), 0)
        self.assertEqual(art["blur_filters"], 0)
        self.assertEqual(art["feGaussianBlur_count"], 0)
        self.assertIn('data-blend-mode="artist"', text)
        self.assertIn('data-vectorizer="artboard-vector-artist-r11"', text)
        self.assertIn('data-artist-version="r11-antitrace-structure-gradient-shared-topology"', text)
        self.assertIn('data-blur-filter-count="0"', text)
        self.assertIn('data-line-blurred="0"', text)
        self.assertIn('data-shared-topology="1"', text)
        self.assertIn('data-facet-gradient-layers="2"', text)
        self.assertIn(f'data-taubin-rounds="{art["taubin_rounds"]}"', text)
        self.assertIn('data-bezier-tolerance="1.6"', text)
        self.assertGreaterEqual(art["taubin_rounds"], 4)
        self.assertLessEqual(art["taubin_rounds"], 6)
        self.assertAlmostEqual(art["taubin"]["lambda"], 0.48, places=5)
        self.assertAlmostEqual(art["taubin"]["mu"], -0.50, places=5)
        self.assertAlmostEqual(art["bezier_tolerance"], 1.6, places=5)
        self.assertGreater(art["shared_chains"], 0)
        self.assertGreater(art["shared_edges"], 0)
        self.assertGreater(art["junctions"], 0)
        # facets: R12 adaptive 18-75 range (55 base + hard-facet quota); zero speckles
        self.assertEqual(art["speckle_facets"], 0)
        self.assertGreaterEqual(art["facet_count"], 3)
        self.assertLessEqual(art["facet_count"], 75)
        self.assertGreaterEqual(art["min_facet_area"], art["min_area_rule"] - 1e-6)
        self.assertEqual(len(re.findall(r'data-blend-role="artist-facet"', text)), art["facet_count"])
        self.assertEqual(len(re.findall(r'data-blend-role="artist-facet-overlay"', text)), art["facet_count"])
        # single outer clip + seamless base + crisp line slot + crisp rim strokes
        clip_id = art["outer_clip_id"]
        self.assertTrue(clip_id.endswith("_outer_clip"))
        self.assertIn(f'<clipPath id="{clip_id}"', text)
        self.assertIn('data-layer="base-silhouette"', text)
        line_pos = text.find('data-blend-role="crisp-line-top"')
        self.assertGreater(line_pos, 0)
        self.assertIn('data-color-slot="line"', text)
        self.assertIn('data-blend-role="artist-rim-stroke"', text)
        self.assertEqual(len(re.findall(r'<feGaussianBlur\b', text)), 0)
        self.assertNotIn("filter=", text)
        # two-layer 10-stop gradients per facet (linear/radial), every stop tagged
        grads = re.findall(r'<(?:linear|radial)Gradient\b[^>]*data-gradient-fit="artist-plane-(?:linear|radial)"[^>]*>.*?</(?:linear|radial)Gradient>', text, flags=re.S)
        self.assertEqual(len(grads), art["facet_count"] * 2)
        self.assertEqual(art["layer2_alpha"], 0.5)
        for blk in grads:
            self.assertIn('data-stop-count="10"', blk)
            self.assertIn('data-gradient-layer="', blk)
            self.assertIn('data-color-slot="', blk)
            self.assertIn('data-color-base="#', blk)
            stops = re.findall(r"<stop\b[^>]*?/>", blk)
            self.assertEqual(len(stops), 10, blk[:160])
            for st in stops:
                self.assertIn("data-color-slot=", st)
                self.assertIn("data-stop-tone=", st)
                self.assertRegex(st, r'stop-color="#[0-9A-F]{6}"')
        # layer-2 stops carry the 0.5 blend opacity
        g2 = [b for b in grads if 'data-gradient-layer="2"' in b]
        self.assertEqual(len(g2), art["facet_count"])
        for blk in g2:
            for st in re.findall(r"<stop\b[^>]*?/>", blk):
                self.assertIn('stop-opacity="0.5"', st)
        # residual pure-vector alpha-fade sub-faces (0.72 -> 0.0)
        alpha_defs = re.findall(r'<(?:linear|radial)Gradient\b[^>]*data-gradient-fit="artist-alpha-ramp"[^>]*>.*?</(?:linear|radial)Gradient>', text, flags=re.S)
        self.assertEqual(len(alpha_defs), art["alpha_ramp_paths"])
        ops_seen = set()
        for blk in alpha_defs:
            self.assertIn('data-alpha-stops="0.72-0.60-0.45-0.29-0.14-0"', blk)
            stops = re.findall(r"<stop\b[^>]*?/>", blk)
            self.assertEqual(len(stops), 6)
            for st in stops:
                self.assertIn("data-color-slot=", st)
                self.assertIn("data-stop-tone=", st)
            opl = [float(re.search(r'stop-opacity="([0-9.]+)"', s).group(1)) for s in stops]
            self.assertEqual(opl, [0.72, 0.6, 0.45, 0.29, 0.14, 0.0])
            ops_seen.add(tuple(opl))
        self.assertEqual(ops_seen, {(0.72, 0.6, 0.45, 0.29, 0.14, 0.0)})
        self.assertEqual(len(re.findall(r'data-blend-role="artist-alpha-subface"', text)), art["alpha_ramp_paths"])
        for tag in re.findall(r'<path\b[^>]*data-blend-role="artist-alpha-subface"[^>]*>', text):
            self.assertIn('data-feather-method="vector-alpha-ramp"', tag)
            self.assertIn('data-blur="none"', tag)
        # synthetic QA: crisp silhouette, zero/ultra-low halo, pass
        self.assertGreaterEqual(qa["iou"], 0.980)
        self.assertLessEqual(qa["edge_halo_ratio"], 0.02)
        self.assertTrue(qa["pass"], qa["issues"])
        self.assertLessEqual(qa["path_count"], 160)

    def test_five_real_props_artist_gates(self):
        ratios = []
        radial_total = 0
        linear_total = 0
        alpha_kinds = set()
        for name, _colors in PROPS:
            with self.subTest(prop=name):
                c = self.prop_cache[name]
                art = c["res"]["artist"]
                text = c["text"]
                qa = c["qa"]
                self.assertEqual(c["res"]["blend_mode"], "artist")
                self.assertTrue(art["applied"])
                self.assertEqual(len(re.findall(r"<feGaussianBlur\b", text)), 0)
                self.assertEqual(len(re.findall(r"<filter\b", text)), 0)
                self.assertEqual(art["blur_filters"], 0)
                self.assertIn('data-blend-mode="artist"', text)
                # facets R12 adaptive 18-75 (55 base + hard-facet quota) + ZERO speckle facets
                self.assertGreaterEqual(art["facet_count"], 18, art["facet_count"])
                self.assertLessEqual(art["facet_count"], 75, art["facet_count"])
                self.assertEqual(art["speckle_facets"], 0)
                self.assertGreaterEqual(art["min_facet_area"], art["min_area_rule"] - 1e-6)
                self.assertEqual(len(re.findall(r'data-blend-role="artist-facet"', text)), art["facet_count"])
                self.assertEqual(len(re.findall(r'data-blend-role="artist-facet-overlay"', text)), art["facet_count"])
                self.assertEqual(len(re.findall(r'data-blend-role="artist-alpha-subface"', text)), art["alpha_ramp_paths"])
                self.assertGreaterEqual(art["shared_chains"], 10)
                self.assertGreaterEqual(art["junctions"], 3)
                self.assertGreater(art["locked_corners"], 0)
                # shared-topology plus Schneider cubic fitting: far fewer curve nodes than R10
                self.assertGreater(art["bezier_segments"], 50)
                self.assertLess(art["bezier_segments"], 2600, f"{name}: bezier_segments={art['bezier_segments']}")
                self.assertLess(art["bezier_control_points"], 7800)
                # two-layer gradients + residual alpha subfaces
                self.assertGreaterEqual(art["gradient_count"], art["facet_count"] * 2)
                self.assertGreaterEqual(art["linear_gradients"] + art["radial_gradients"], art["facet_count"] * 2)
                linear_total += art["linear_gradients"]
                radial_total += art["radial_gradients"]
                for sf in art["subfaces"]:
                    alpha_kinds.add(sf["kind"])
                    self.assertEqual(sf["opacities"], [0.72, 0.6, 0.45, 0.29, 0.14, 0.0])
                self.assertGreaterEqual(art["line_paths"], 1)
                self.assertIn('data-blend-role="artist-rim-stroke"', text)
                # QA gates: IoU >= 0.985, deltaE excellent, halo <= 2%, 5/5 PASS
                self.assertGreaterEqual(qa["iou"], 0.985, qa)
                self.assertLessEqual(qa["mean_lab_delta"], 12.0, qa)
                self.assertLessEqual(qa["edge_halo_ratio"], 0.02, qa)
                self.assertTrue(qa["pass"], qa["issues"])
                self.assertLessEqual(qa["path_count"], 160)
                self.assertLessEqual(qa["color_count"], 24)
                # 200% sharpness far above R9 soft blur
                ratio = c["sharp_artist"] / max(c["sharp_soft"], 1e-6)
                ratios.append(ratio)
                self.assertGreater(ratio, 1.25, f"{name}: sharpness ratio {ratio:.2f}")
        self.assertGreater(radial_total, 0)
        self.assertGreater(linear_total, 0)
        self.assertTrue(alpha_kinds <= {"linear", "radial"})
        self.assertGreater(sum(ratios) / len(ratios), 1.6, ratios)

    def test_artist_recolor_preserves_stop_opacity_and_structure(self):
        name = "prop_star_wand"
        src_svg = self.prop_cache[name]["text"]
        base_paths = len(re.findall(r"<path\b", src_svg))
        base_lin = len(re.findall(r"<linearGradient\b", src_svg))
        base_rad = len(re.findall(r"<radialGradient\b", src_svg))
        base_stops = re.findall(r"<stop\b[^>]*?/>", src_svg)
        base_op = [(re.search(r'stop-opacity="([0-9.]+)"', s).group(1) if "stop-opacity=" in s else None) for s in base_stops]
        self.assertTrue(any(x is not None for x in base_op))
        self.assertIn("0.72", base_op)
        self.assertIn("0", base_op)
        base_offsets = [re.search(r'offset="([0-9.]+)%"', s).group(1) for s in base_stops]
        outs = []
        for theme in PCCS_THEMES:
            t0 = time.perf_counter()
            rec = self.sv.recolor_svg(src_svg, theme=theme)
            elapsed = time.perf_counter() - t0
            self.assertLess(elapsed, 1.0, f"PCCS recolor too slow: {elapsed:.2f}s")
            outs.append(rec)
            self.assertIn(f'data-recolor-theme="{theme}"', rec)
            pal = self.sv.resolve_theme_palette(theme)
            cols = set(self.sv.extract_colors(rec))
            self.assertIn(pal["primary"].upper(), cols)
            self.assertIn('data-blend-mode="artist"', rec)
            self.assertEqual(len(re.findall(r"<path\b", rec)), base_paths)
            self.assertEqual(len(re.findall(r"<linearGradient\b", rec)), base_lin)
            self.assertEqual(len(re.findall(r"<radialGradient\b", rec)), base_rad)
            rec_stops = re.findall(r"<stop\b[^>]*?/>", rec)
            self.assertEqual(len(rec_stops), len(base_stops))
            rec_op = [(re.search(r'stop-opacity="([0-9.]+)"', s).group(1) if "stop-opacity=" in s else None) for s in rec_stops]
            self.assertEqual(rec_op, base_op)
            rec_offsets = [re.search(r'offset="([0-9.]+)%"', s).group(1) for s in rec_stops]
            self.assertEqual(rec_offsets, base_offsets)
            for st in rec_stops:
                self.assertIn("data-color-slot=", st)
                self.assertIn("data-stop-tone=", st)
                self.assertRegex(st, r'stop-color="#[0-9A-F]{6}"')
            gbases = set(re.findall(r'<(?:linear|radial)Gradient\b[^>]*data-color-base="#([0-9A-Fa-f]{6})"', rec))
            self.assertTrue(gbases)
            self.assertFalse(gbases & {"F7E2AC", "CE4257"})
            self.assertRegex(rec, r'<radialGradient\b[^>]*>.*?stop-opacity=.*?</radialGradient>')
            self.assertRegex(rec, r'<linearGradient\b[^>]*data-alpha-stops="0.72-0\.60-0\.45-0\.29-0\.14-0"')
        self.assertEqual(len(set(outs)), 4, "4 PCCS recolors must be visually distinct")

    def test_compat_flat_soft_smooth_default_and_invalid(self):
        c = self.prop_cache["prop_bow_red"]
        soft_smooth = self.t / "bow_smooth.svg"
        r_smooth = self.sv.redraw_svg(c["src"], soft_smooth, preset="cel-vector", colors=12,
                                      engine="vtracer", blend_mode="smooth")
        self.assertEqual(r_smooth["blend_mode"], "smooth")
        self.assertEqual(c["res_soft"]["blend_mode"], "soft")
        s_soft = c["soft_text"]
        s_smooth = soft_smooth.read_text(encoding="utf-8")
        self.assertIn('data-blend-mode="soft"', s_soft)
        self.assertIn('data-blend-mode-alias-of="smooth"', s_soft)
        self.assertIn('data-blend-mode="smooth"', s_smooth)
        self.assertNotIn("alias-of", s_smooth)
        self.assertIn("feGaussianBlur", s_soft)
        self.assertIn("feGaussianBlur", s_smooth)
        self.assertEqual(len(re.findall(r"<feGaussianBlur\b", s_soft)), len(re.findall(r"<feGaussianBlur\b", s_smooth)))
        self.assertEqual(len(re.findall(r"<linearGradient\b", s_soft)), len(re.findall(r"<linearGradient\b", s_smooth)))
        self.assertEqual(len(re.findall(r"<path\b", s_soft)), len(re.findall(r"<path\b", s_smooth)))
        self.assertTrue(c["res_soft"]["smooth"].get("applied"))
        flat_svg = self.t / "bow_flat.svg"
        r_flat = self.sv.redraw_svg(c["src"], flat_svg, preset="cel-vector", colors=12,
                                    engine="vtracer", blend_mode="flat")
        flat = flat_svg.read_text(encoding="utf-8")
        self.assertEqual(r_flat["blend_mode"], "flat")
        self.assertIn('data-blend-mode="flat"', flat)
        self.assertNotIn("linearGradient", flat)
        self.assertNotIn("_outer_clip", flat)
        self.assertNotIn("artist-facet", flat)
        # non-cel presets stay flat regardless of requested blend mode
        res = self.sv.redraw_svg(self.syn_png, self.t / "flat_icon.svg", preset="flat-icon",
                                 colors=8, engine="vtracer", blend_mode="artist")
        self.assertEqual(res["blend_mode"], "flat")
        self.assertEqual(res["blend_mode_requested"], "artist")
        # default blend mode remains smooth (zero breakage)
        res_def = self.sv.redraw_svg(self.syn_png, self.t / "syn_default.svg", preset="cel-vector",
                                     colors=10, engine="vtracer")
        self.assertEqual(res_def["blend_mode"], "smooth")
        # invalid mode rejected
        with self.assertRaises(ValueError) as cm:
            self.sv.redraw_svg(self.syn_png, self.t / "bad_mode.svg", blend_mode="neon")
        self.assertIn("BAD_BLEND_MODE", str(cm.exception))
        self.assertEqual(self.sv._normalize_blend_mode("artist"), ("artist", "artist"))
        self.assertEqual(self.sv._normalize_blend_mode("soft"), ("smooth", "soft"))
        self.assertEqual(self.sv._normalize_blend_mode("smooth"), ("smooth", "smooth"))
        self.assertEqual(self.sv._normalize_blend_mode("gradient"), ("gradient", "gradient"))
        self.assertEqual(self.sv._normalize_blend_mode("flat"), ("flat", "flat"))

    def test_cli_artist_and_redraw_auto(self):
        out_svg = self.t / "cli_artist.svg"
        p = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw",
                            "--input", str(self.syn_png), "--output", str(out_svg),
                            "--preset", "cel-vector", "--colors", "10", "--engine", "vtracer",
                            "--blend-mode", "artist"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        payload = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["blend_mode"], "artist")
        self.assertTrue(payload["artist"]["applied"])
        self.assertEqual(payload["artist"]["blur_filters"], 0)
        self.assertEqual(payload["artist"]["speckle_facets"], 0)
        self.assertGreaterEqual(payload["artist"]["facet_count"], 3)
        self.assertLessEqual(payload["artist"]["facet_count"], 75)
        text = out_svg.read_text(encoding="utf-8")
        self.assertIn('data-blend-mode="artist"', text)
        self.assertIn("_outer_clip", text)
        self.assertIn("data-shared-topology=\"1\"", text)
        self.assertEqual(len(re.findall(r"<feGaussianBlur\b", text)), 0)
        # redraw-auto closed loop in artist mode + PCCS recolor
        out_auto = self.t / "cli_auto_artist.svg"
        pa = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw-auto",
                             "--input", str(self.syn_png), "--output", str(out_auto),
                             "--preset", "cel-vector", "--colors", "10", "--engine", "vtracer",
                             "--blend-mode", "artist", "--recolor-theme", "pccs_astral_violet"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(pa.returncode, 0, pa.stderr)
        auto = json.loads(pa.stdout.strip().splitlines()[-1])
        self.assertEqual(auto["blend_mode"], "artist")
        self.assertIn("rounds_history", auto)
        auto_text = out_auto.read_text(encoding="utf-8")
        self.assertIn('data-recolor-theme="pccs_astral_violet"', auto_text)
        self.assertIn('data-blend-mode="artist"', auto_text)
        self.assertEqual(len(re.findall(r"<feGaussianBlur\b", auto_text)), 0)
        # CLI help advertises the artist tier alongside flat/soft/gradient
        ph = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw", "--help"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(ph.returncode, 0, ph.stderr)
        for needle in ("--blend-mode", "flat", "soft", "gradient", "artist"):
            self.assertIn(needle, ph.stdout)


class TestR11DocsAndContract(unittest.TestCase):
    def test_r11_docs_sync(self):
        vd = (ROOT / "references" / "vector-drawing.md").read_text(encoding="utf-8")
        acg = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        common = (
            "R11", "VECTOR-ANTITRACE-R11", "--blend-mode artist", "flat", "soft", "gradient", "artist",
            "GitHub", "vtracer", "potrace", "ImageTracer", "Primitive", "Diffusion Curves", "Gradient Mesh",
            "SIGGRAPH 2023", "RAG", "Philip Schneider", "Taubin", "pyrMeanShiftFiltering", "cv2.inpaint",
            "shared", "18–55", "0 杂点", "0.72", "stop-opacity", "data-blend-mode=\"artist\"",
            "data-stop-tone", "data-color-slot", "PCCS", "IoU", "0.985",
            "vector_antitrace_artist_r11.jpg", "test_v231_vector_antitrace_r11",
        )
        for needle in common:
            self.assertIn(needle, vd, f"vector-drawing.md missing {needle!r}")
            self.assertIn(needle, acg, f"acg-decorative-design-system.md missing {needle!r}")
        # R10/R9 needles retained
        for needle in ("R10", "三档过渡决策表", "cross-boundary", "alpha-ramp", "R9", "纯平波普",
                       "VECTOR-GRADIENT-R10", "VECTOR-HALFTONE-R9"):
            self.assertIn(needle, vd, f"vector-drawing.md lost {needle!r}")
            self.assertIn(needle, acg, f"acg-decorative-design-system.md lost {needle!r}")

    def test_artist_module_exists_and_contract(self):
        mod = ROOT / "scripts" / "_vector_artist.py"
        self.assertTrue(mod.is_file())
        src = mod.read_text(encoding="utf-8")
        for needle in ("pyrMeanShiftFiltering", "bilateralFilter", "INPAINT_TELEA", "watershed",
                       "approxPolyDP", "TAUBIN_LAMBDA = 0.48", "TAUBIN_MU = -0.50",
                       "BEZIER_TOLERANCE = 1.6", "artistify_cel", "_rag_merge", "_fit_chain",
                       "_silhouette_clip_d", "ALPHA_SUBFACE_OPACITIES"):
            self.assertIn(needle, src, f"_vector_artist.py missing {needle!r}")


if __name__ == "__main__":
    unittest.main()

