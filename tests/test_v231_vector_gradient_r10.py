#!/usr/bin/env python3
"""Artboard V2.3.1 VECTOR-GRADIENT-R10 verification suite.

Covers:
  - svg_vectorize.py R10: Cel-Vector three-way blend modes `flat` / `soft` (legacy alias `smooth`,
    default kept `smooth`) / `gradient` — TRUE zero-blur vector colour & opacity transitions:
    outer clipPath `_outer_clip` + seamless base + crisp top line, cross-boundary color-match
    linearGradients (data-color-slot / data-stop-tone on every stop), pure-vector alpha-ramp
    feather gradients (0.96 -> 0.52 -> 0.18 -> 0.0, linear + radial), nested zero-blur
    iso-contour bands (0.20 -> 0.42 -> 0.78), 0 feGaussianBlur / 0 <filter>, 200% Laplacian
    sharpness >> R9 soft, IoU >= 0.990, mean Lab delta better than flat, edge halo <= 2%,
    5/5 QA PASS on real props, PCCS 4-theme recolor preserving stop-opacity + radial gradients.
  - halftone_craft.py R10: `--role secondary|hero|auto` expressiveness law (<=3 screens weak
    secondary-subtle without 0° shadow / >=4 screens strong hero-strong with 0° shadow layer),
    ROLE_SCREENS_MISMATCH structured errors, data-halftone-role output, R9 pop-flat bottom lines.
  - R10 documentation sync in references/vector-drawing.md & acg-decorative-design-system.md.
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


def _make_soft_cel_rgba(size=(420, 320)):
    """Synthetic prop with HARD dark cel outline + SOFT continuous gradient shading.

    Designed to exercise both hard-crease preservation and all three R10 gradient mechanisms
    (cross-boundary color match, alpha-ramp feather edges, iso-contour luminance bands).
    """
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rgba = np.zeros((h, w, 4), dtype=np.uint8)

    # --- big soft-shaded body ellipse (light -> deep crimson radial gradient) + hard outline
    cx, cy, rx, ry = 150.0, 160.0, 108.0, 116.0
    d = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
    body = d <= 1.0
    t = np.clip(d, 0.0, 1.0)[..., None]
    light = np.array([250.0, 164.0, 184.0], dtype=np.float32)
    deep = np.array([178.0, 42.0, 76.0], dtype=np.float32)
    rgb = light * (1.0 - t) + deep * t
    rgba[body, :3] = np.clip(rgb[body], 0, 255).astype(np.uint8)
    rgba[body, 3] = 255
    # hard crease outline ring (last ~6px of radius)
    ring = body & (d >= 0.945)
    rgba[ring, :3] = np.array([112, 24, 50], dtype=np.uint8)
    # soft specular highlight blob (white -> transparent pink radial)
    hx, hy, hr = 110.0, 106.0, 46.0
    hd = np.sqrt((xx - hx) ** 2 + (yy - hy) ** 2)
    hl = (hd <= hr) & body & ~ring
    ht = np.clip(hd / hr, 0.0, 1.0)[..., None]
    hc = np.array([255.0, 250.0, 244.0], dtype=np.float32) * (1.0 - ht) + np.array([246.0, 150.0, 176.0], dtype=np.float32) * ht
    rgba[hl, :3] = np.clip(hc[hl], 0, 255).astype(np.uint8)

    # --- gold star polygon with vertical soft gradient + outline
    star = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(star)
    pts = []
    scx, scy, R, r = 322, 168, 86, 40
    for i in range(10):
        ang = -np.pi / 2 + i * np.pi / 5
        rr = R if i % 2 == 0 else r
        pts.append((scx + rr * np.cos(ang), scy + rr * np.sin(ang)))
    dr.polygon(pts, fill=255)
    sm = np.asarray(star) > 0
    ty = np.clip((yy - (scy - R)) / (2 * R), 0.0, 1.0)[..., None]
    gold_hi = np.array([254.0, 232.0, 168.0], dtype=np.float32)
    gold_lo = np.array([188.0, 118.0, 34.0], dtype=np.float32)
    grgb = gold_hi * (1.0 - ty) + gold_lo * ty
    rgba[sm, :3] = np.clip(grgb[sm], 0, 255).astype(np.uint8)
    rgba[sm, 3] = 255
    edge = sm & ~(np.asarray(Image.fromarray((sm * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(5))) > 0)
    rgba[edge, :3] = np.array([124, 74, 22], dtype=np.uint8)
    glow = (np.sqrt((xx - scx) ** 2 + (yy - scy) ** 2) <= 18) & sm
    rgba[glow, :3] = np.array([255, 249, 230], dtype=np.uint8)
    return Image.fromarray(rgba, "RGBA")


def _sharpness_200(svg_text: str, width: int, height: int, sv) -> float:
    """200% rasterised high-frequency sharpness: variance of the 3x3 Laplacian over eroded fg."""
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


class TestCelVectorGradientR10(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import svg_vectorize
        cls.sv = svg_vectorize
        cls.tmp = tempfile.TemporaryDirectory(prefix="r10_sv_test_")
        cls.t = Path(cls.tmp.name)
        cls.syn_png = cls.t / "prop_soft_syn.png"
        _make_soft_cel_rgba().save(cls.syn_png)
        cls.syn_flat = cls.t / "syn_flat.svg"
        cls.syn_grad = cls.t / "syn_gradient.svg"
        cls.syn_flat_res = cls.sv.redraw_svg(cls.syn_png, cls.syn_flat, preset="cel-vector",
                                             engine="vtracer", blend_mode="flat")
        cls.syn_grad_res = cls.sv.redraw_svg(cls.syn_png, cls.syn_grad, preset="cel-vector",
                                             engine="vtracer", blend_mode="gradient")
        cls.prop_cache = {}
        with Image.open(cls.syn_png) as im:
            cls.syn_size = im.size
        for name, colors in PROPS:
            src = ROOT / "assets" / "ornaments" / f"{name}.png"
            with Image.open(src) as im:
                w, h = im.size
            g_svg = cls.t / f"{name}_gradient.svg"
            s_svg = cls.t / f"{name}_soft.svg"
            f_svg = cls.t / f"{name}_flat.svg"
            r_grad = cls.sv.redraw_svg(src, g_svg, preset="cel-vector", colors=colors,
                                       engine="vtracer", blend_mode="gradient")
            r_soft = cls.sv.redraw_svg(src, s_svg, preset="cel-vector", colors=colors,
                                       engine="vtracer", blend_mode="soft")
            r_flat = cls.sv.redraw_svg(src, f_svg, preset="cel-vector", colors=colors,
                                       engine="vtracer", blend_mode="flat")
            q_grad = cls.sv.qa_svg(g_svg, src, clean_bg="auto")
            q_flat = cls.sv.qa_svg(f_svg, src, clean_bg="auto")
            grad_text = g_svg.read_text(encoding="utf-8")
            soft_text = s_svg.read_text(encoding="utf-8")
            cls.prop_cache[name] = {
                "src": src, "w": w, "h": h, "colors": colors,
                "grad_svg": g_svg, "soft_svg": s_svg, "flat_svg": f_svg,
                "r_grad": r_grad, "r_soft": r_soft, "r_flat": r_flat,
                "q_grad": q_grad, "q_flat": q_flat,
                "grad_text": grad_text, "soft_text": soft_text,
                "sharp_grad": _sharpness_200(grad_text, w, h, cls.sv),
                "sharp_soft": _sharpness_200(soft_text, w, h, cls.sv),
            }

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    # ------------------------------------------------------------------ structure
    def test_gradient_structure_zero_blur_three_mechanisms(self):
        self.assertEqual(self.syn_grad_res["blend_mode"], "gradient")
        self.assertEqual(self.syn_grad_res["blend_mode_requested"], "gradient")
        svg = self.syn_grad.read_text(encoding="utf-8")
        flat = self.syn_flat.read_text(encoding="utf-8")
        # flat stays R8 hard blocks
        self.assertNotIn("feGaussianBlur", flat)
        self.assertNotIn("linearGradient", flat)
        self.assertNotIn("_outer_clip", flat)

        # M0: strictly zero blur filters of any kind
        self.assertEqual(len(re.findall(r"<feGaussianBlur\b", svg)), 0)
        self.assertEqual(len(re.findall(r"<filter\b", svg)), 0)
        self.assertNotIn("feGaussianBlur", svg)
        self.assertIn('data-blend-mode="gradient"', svg)
        self.assertIn('data-blur-filter-count="0"', svg)
        self.assertIn('data-gradient-version="r10-zero-blur-cross-boundary-alpha-ramp"', svg)

        # M1: outer clip + seamless base + crisp edge ring + crisp top line
        gs = self.syn_grad_res["gradient"]
        clip_id = gs["outer_clip_id"]
        self.assertTrue(clip_id.endswith("_outer_clip"))
        self.assertIn(f'<clipPath id="{clip_id}"', svg)
        self.assertIn(f'clip-path="url(#{clip_id})"', svg)
        self.assertIn('data-layer="base-silhouette"', svg)
        self.assertIn('data-layer="cross-boundary-gradient-backbone"', svg)
        self.assertIn('data-layer="crisp-edge-ring"', svg)
        line_pos = svg.find('data-blend-role="crisp-line-top"')
        self.assertGreater(line_pos, 0)
        self.assertGreater(line_pos, svg.find('data-blend-role="iso-contour-band"') if 'data-blend-role="iso-contour-band"' in svg else 0)
        self.assertGreater(line_pos, svg.find('data-layer="crisp-edge-ring"'))
        line_group = svg[line_pos - 120: svg.find("</g>", line_pos)]
        self.assertIn('data-blur="none"', line_group)
        self.assertNotIn("filter=", line_group)

        # M2: cross-boundary color-match gradients
        grad_tags = re.findall(r'<linearGradient\b[^>]*data-gradient-fit="cross-boundary-color-match"[^>]*>', svg)
        self.assertEqual(len(grad_tags), gs["cross_boundary_gradients"])
        self.assertGreaterEqual(len(grad_tags), 4)
        for tag in grad_tags:
            self.assertIn('gradientUnits="userSpaceOnUse"', tag)
            self.assertIn('data-color-slot="', tag)
            self.assertIn('data-color-base="#', tag)
            self.assertIn('data-neighbor-soft="#', tag)
            self.assertIn('data-cross-boundary-weight="', tag)
            self.assertIn('data-stop-count="12"', tag)
        grad_blocks = re.findall(r'<linearGradient\b[^>]*data-gradient-fit="cross-boundary-color-match"[^>]*>.*?</linearGradient>', svg, flags=re.S)
        self.assertTrue(grad_blocks)
        cross_stops = 0
        for blk in grad_blocks:
            stops = re.findall(r"<stop\b[^>]*?/>", blk)
            self.assertEqual(len(stops), 12)
            offs = []
            for st in stops:
                self.assertIn("data-color-slot=", st)
                self.assertIn("data-stop-tone=", st)
                self.assertRegex(st, r'stop-color="#[0-9A-F]{6}"')
                self.assertRegex(st, r'data-stop-role="(?:cross-boundary|source-fit)"')
                offs.append(float(re.search(r'offset="([0-9.]+)%"', st).group(1)))
                if 'data-stop-role="cross-boundary"' in st:
                    cross_stops += 1
            self.assertEqual(offs, sorted(offs), f"non-monotonic stops: {offs}")
        self.assertGreaterEqual(cross_stops, 1)

        # M3a: pure-vector alpha-ramp feather gradients (linear and/or radial)
        alpha_tags = re.findall(r'<(?:linear|radial)Gradient\b[^>]*data-gradient-fit="alpha-ramp-(?:linear|radial)"[^>]*>', svg)
        self.assertGreaterEqual(len(alpha_tags), 1)
        self.assertEqual(len(re.findall(r'data-blend-role="alpha-ramp-feather"', svg)), gs["alpha_ramp_paths"])
        self.assertGreaterEqual(gs["alpha_ramp_paths"], 1)
        for tag in alpha_tags:
            self.assertIn('gradientUnits="userSpaceOnUse"', tag)
            self.assertIn('data-alpha-stops="0.96-0.52-0.18-0"', tag)
            self.assertIn('data-color-slot="', tag)
        alpha_blocks = re.findall(r'<(?:linear|radial)Gradient\b[^>]*data-gradient-fit="alpha-ramp-(?:linear|radial)"[^>]*>.*?</(?:linear|radial)Gradient>', svg, flags=re.S)
        ops_seen = set()
        for blk in alpha_blocks:
            stops = re.findall(r"<stop\b[^>]*?/>", blk)
            self.assertTrue(all("data-color-slot=" in s and "data-stop-tone=" in s for s in stops))
            oplist = [float(re.search(r'stop-opacity="([0-9.]+)"', s).group(1)) for s in stops if "stop-opacity=" in s]
            self.assertTrue(oplist)
            self.assertLessEqual(oplist, [0.96] * len(oplist))
            ops_seen |= set(oplist)
        self.assertIn(0.96, ops_seen)
        self.assertIn(0.52, ops_seen)
        self.assertIn(0.18, ops_seen)
        self.assertIn(0.0, ops_seen)
        for tag in re.findall(r'<path\b[^>]*data-blend-role="alpha-ramp-feather"[^>]*>', svg):
            self.assertIn('data-feather-method="vector-alpha-ramp"', tag)
            self.assertIn('data-blur="none"', tag)
            self.assertRegex(tag, r'data-soft-side="[+-]"')
            self.assertIn('data-alpha-stops="0.96-0.52-0.18-0"', tag)

        # M3b: nested zero-blur iso-contour bands (outer 0.20 -> mid 0.42 -> inner 0.78)
        iso_tags = re.findall(r'<path\b[^>]*data-blend-role="iso-contour-band"[^>]*>', svg)
        self.assertEqual(len(iso_tags), gs["iso_contour_bands"])
        self.assertGreaterEqual(len(iso_tags), 1)
        levels = set()
        iso_ops = set()
        for tag in iso_tags:
            self.assertIn('data-feather-method="vector-iso-contour"', tag)
            self.assertIn('data-blur="none"', tag)
            self.assertIn('data-contour-level="', tag)
            levels.add(re.search(r'data-contour-level="([a-z]+)"', tag).group(1))
            iso_ops.add(float(re.search(r'opacity="([0-9.]+)"', tag).group(1)))
            self.assertRegex(tag, r'fill="#[0-9A-F]{6}"')
        self.assertEqual(iso_ops, {0.2, 0.42, 0.78})
        self.assertEqual(levels, {"outer", "mid", "inner"})
        self.assertIn('data-blend-group="iso-contour-bands"', svg)
        self.assertIn('data-blend-group="alpha-ramp-edges"', svg)

        # synthetic QA: structure preserved, zero halo, pass
        qs = self.sv.qa_svg(self.syn_grad, self.syn_png, clean_bg="auto")
        self.assertGreaterEqual(qs["iou"], 0.990)
        self.assertLessEqual(qs["edge_halo_ratio"], 0.02)
        self.assertTrue(qs["pass"], qs["issues"])
        self.assertLessEqual(qs["path_count"], 160)

    def test_five_real_props_zero_blur_sharpness_iou_delta_halo_pass(self):
        ratios = []
        kinds_all = set()
        for name, _colors in PROPS:
            with self.subTest(prop=name):
                c = self.prop_cache[name]
                g = c["r_grad"]["gradient"]
                text = c["grad_text"]
                qg, qf = c["q_grad"], c["q_flat"]
                # zero blur guarantee
                self.assertEqual(c["r_grad"]["blend_mode"], "gradient")
                self.assertEqual(len(re.findall(r"<feGaussianBlur\b", text)), 0)
                self.assertEqual(len(re.findall(r"<filter\b", text)), 0)
                self.assertEqual(g["blur_filters"], 0)
                self.assertEqual(g["feGaussianBlur_count"], 0)
                self.assertIn('data-blur-filter-count="0"', text)
                # mechanisms all active
                self.assertGreaterEqual(g["gradient_count"], 20)
                self.assertGreaterEqual(g["alpha_ramp_paths"], 3)
                self.assertGreaterEqual(g["iso_contour_bands"], 1)
                self.assertGreaterEqual(g["line_paths"], 1)
                self.assertIn("_outer_clip", text)
                self.assertIn("data-gradient-fit=\"cross-boundary-color-match\"", text)
                self.assertIn('data-stop-role="cross-boundary"', text)
                self.assertIn('data-gradient-fit="alpha-ramp-', text)
                self.assertIn('data-blend-role="iso-contour-band"', text)
                kinds_all |= set((g.get("alpha_ramp") or {}).get("kinds") or [])
                # 200% high-frequency sharpness significantly better than R9 soft (reject low-res blur)
                ratio = c["sharp_grad"] / max(c["sharp_soft"], 1e-6)
                ratios.append(ratio)
                self.assertGreater(ratio, 1.25,
                                   f"{name}: gradient sharpness {c['sharp_grad']:.1f} vs soft {c['sharp_soft']:.1f}")
                # RA10 quantitative gates
                self.assertGreaterEqual(qg["iou"], 0.990, qg)
                self.assertLess(qg["mean_lab_delta"], qf["mean_lab_delta"],
                                f"{name}: gradient delta {qg['mean_lab_delta']} vs flat {qf['mean_lab_delta']}")
                self.assertLessEqual(qg["edge_halo_ratio"], 0.02, qg)
                self.assertTrue(qg["pass"], f"{name}: {qg['issues']}")
                self.assertLessEqual(qg["path_count"], 160)
                self.assertLessEqual(qg["color_count"], 24)
        # both linear and radial alpha-ramp kinds exercised across the 5 real props
        self.assertTrue({"linear", "radial"} <= kinds_all, kinds_all)
        self.assertGreater(sum(ratios) / len(ratios), 1.8, ratios)

    def test_gradient_recolor_preserves_stop_opacity_and_structure(self):
        name = "prop_wand_heart"
        src_svg = self.prop_cache[name]["grad_text"]
        self.assertIn("<radialGradient", src_svg)
        self.assertIn("<linearGradient", src_svg)
        base_paths = len(re.findall(r"<path\b", src_svg))
        base_lin = len(re.findall(r"<linearGradient\b", src_svg))
        base_rad = len(re.findall(r"<radialGradient\b", src_svg))
        base_stops = re.findall(r"<stop\b[^>]*?/>", src_svg)
        base_op = [(re.search(r'stop-opacity="([0-9.]+)"', s).group(1) if "stop-opacity=" in s else None) for s in base_stops]
        self.assertTrue(any(x is not None for x in base_op))
        base_offsets = [re.search(r'offset="([0-9.]+)%"', s).group(1) for s in base_stops]
        old_hexes = set(self.sv.extract_colors(src_svg))
        outs = []
        for theme in PCCS_THEMES:
            rec = self.sv.recolor_svg(src_svg, theme=theme)
            outs.append(rec)
            self.assertIn(f'data-recolor-theme="{theme}"', rec)
            pal = self.sv.resolve_theme_palette(theme)
            cols = set(self.sv.extract_colors(rec))
            self.assertIn(pal["primary"].upper(), cols)
            # structural equality: same path / gradient / stop counts and slot set
            self.assertEqual(len(re.findall(r"<path\b", rec)), base_paths)
            self.assertEqual(len(re.findall(r"<linearGradient\b", rec)), base_lin)
            self.assertEqual(len(re.findall(r"<radialGradient\b", rec)), base_rad)
            rec_stops = re.findall(r"<stop\b[^>]*?/>", rec)
            self.assertEqual(len(rec_stops), len(base_stops))
            # stop-opacity fade curves preserved exactly (only stop-color remapped)
            rec_op = [(re.search(r'stop-opacity="([0-9.]+)"', s).group(1) if "stop-opacity=" in s else None) for s in rec_stops]
            self.assertEqual(rec_op, base_op)
            rec_offsets = [re.search(r'offset="([0-9.]+)%"', s).group(1) for s in rec_stops]
            self.assertEqual(rec_offsets, base_offsets)
            # all stops keep slot + tone metadata and a theme-derived colour
            for st in rec_stops:
                self.assertIn("data-color-slot=", st)
                self.assertIn("data-stop-tone=", st)
                self.assertRegex(st, r'stop-color="#[0-9A-F]{6}"')
            # gradient bases remapped out of the source palette
            gbases = set(re.findall(r'<(?:linear|radial)Gradient\b[^>]*data-color-base="#([0-9A-Fa-f]{6})"', rec))
            self.assertTrue(gbases)
            self.assertFalse(gbases & {"CE4257", "723E22", "F7E2AC"})
            # both gradient kinds survive and are remapped
            self.assertTrue(re.search(r'<radialGradient\b[^>]*>.*?</radialGradient>', rec, flags=re.S))
            self.assertRegex(rec, r'<radialGradient\b[^>]*>.*?stop-opacity=.*?</radialGradient>')
            # mask structural luminance fills are never recoloured
            mask_m = re.search(r"<mask\b.*?</mask>", rec, flags=re.S)
            self.assertIsNotNone(mask_m)
            self.assertIn('fill="#FFFFFF"', mask_m.group(0))
            self.assertIn('fill="#000000"', mask_m.group(0))
            # no source-stop colour leakage: recoloured stops are a disjoint set from source stops
            rec_stop_cols = {re.search(r'stop-color="(#[0-9A-F]{6})"', s).group(1) for s in rec_stops}
            src_stop_cols = {re.search(r'stop-color="(#[0-9A-F]{6})"', s).group(1) for s in base_stops}
            self.assertFalse(rec_stop_cols & (src_stop_cols & {"#CE4257", "#723E22"}))
        self.assertEqual(len(set(outs)), 4, "4 PCCS recolors must be visually distinct")

    def test_soft_alias_smooth_default_flat_and_invalid(self):
        # soft == canonical new name for R9 soft-focus; smooth stays byte-compatible with R9
        soft_svg = self.t / "syn_soft.svg"
        smooth_svg = self.t / "syn_smooth.svg"
        r_soft = self.sv.redraw_svg(self.syn_png, soft_svg, preset="cel-vector", engine="vtracer", blend_mode="soft")
        r_smooth = self.sv.redraw_svg(self.syn_png, smooth_svg, preset="cel-vector", engine="vtracer", blend_mode="smooth")
        self.assertEqual(r_soft["blend_mode"], "soft")
        self.assertEqual(r_soft["blend_mode_requested"], "soft")
        self.assertEqual(r_smooth["blend_mode"], "smooth")
        s_soft = soft_svg.read_text(encoding="utf-8")
        s_smooth = smooth_svg.read_text(encoding="utf-8")
        self.assertIn('data-blend-mode="soft"', s_soft)
        self.assertIn('data-blend-mode-alias-of="smooth"', s_soft)
        self.assertIn('data-blend-mode="smooth"', s_smooth)
        self.assertNotIn("alias-of", s_smooth)
        # both are the R9 feGaussianBlur soft-focus pipeline (blur present)
        self.assertIn("feGaussianBlur", s_soft)
        self.assertIn("feGaussianBlur", s_smooth)
        self.assertEqual(len(re.findall(r"<feGaussianBlur\b", s_soft)), len(re.findall(r"<feGaussianBlur\b", s_smooth)))
        self.assertEqual(len(re.findall(r"<linearGradient\b", s_soft)), len(re.findall(r"<linearGradient\b", s_smooth)))
        self.assertEqual(len(re.findall(r"<path\b", s_soft)), len(re.findall(r"<path\b", s_smooth)))
        self.assertTrue(r_soft["smooth"].get("applied"))
        self.assertEqual(r_soft.get("gradient", {}), {})
        # flat reproduces R8 hard blocks
        flat = self.syn_flat.read_text(encoding="utf-8")
        self.assertIn('data-blend-mode="flat"', flat)
        self.assertNotIn("linearGradient", flat)
        self.assertNotIn("_outer_clip", flat)
        # non-cel presets stay flat regardless of requested blend mode
        res = self.sv.redraw_svg(self.syn_png, self.t / "flat_icon.svg", preset="flat-icon", engine="vtracer")
        self.assertEqual(res["blend_mode"], "flat")
        self.assertEqual(res["blend_mode_requested"], "smooth")
        # invalid blend mode rejected
        with self.assertRaises(ValueError) as cm:
            self.sv.redraw_svg(self.syn_png, self.t / "bad_mode.svg", blend_mode="neon")
        self.assertIn("BAD_BLEND_MODE", str(cm.exception))

    def test_cli_gradient_soft_and_redraw_auto(self):
        out_svg = self.t / "cli_gradient.svg"
        p = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw",
                            "--input", str(self.syn_png), "--output", str(out_svg),
                            "--preset", "cel-vector", "--engine", "vtracer", "--blend-mode", "gradient"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        payload = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["blend_mode"], "gradient")
        self.assertTrue(payload["gradient"]["applied"])
        self.assertEqual(payload["gradient"]["blur_filters"], 0)
        text = out_svg.read_text(encoding="utf-8")
        self.assertIn('data-blend-mode="gradient"', text)
        self.assertIn("_outer_clip", text)
        self.assertEqual(len(re.findall(r"<feGaussianBlur\b", text)), 0)
        # soft alias via CLI
        out_soft = self.t / "cli_soft.svg"
        p2 = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw",
                             "--input", str(self.syn_png), "--output", str(out_soft),
                             "--preset", "cel-vector", "--engine", "vtracer", "--blend-mode", "soft"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        pl2 = json.loads(p2.stdout.strip().splitlines()[-1])
        self.assertEqual(pl2["blend_mode"], "soft")
        self.assertTrue(pl2["smooth"]["applied"])
        self.assertIn("feGaussianBlur", out_soft.read_text(encoding="utf-8"))
        # redraw-auto closed loop in gradient mode + PCCS recolor
        out_auto = self.t / "cli_auto_gradient.svg"
        pa = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw-auto",
                             "--input", str(self.syn_png), "--output", str(out_auto),
                             "--preset", "cel-vector", "--engine", "vtracer", "--blend-mode", "gradient",
                             "--recolor-theme", "pccs_astral_violet"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(pa.returncode, 0, pa.stderr)
        auto = json.loads(pa.stdout.strip().splitlines()[-1])
        self.assertEqual(auto["blend_mode"], "gradient")
        self.assertIn("rounds_history", auto)
        auto_text = out_auto.read_text(encoding="utf-8")
        self.assertIn('data-recolor-theme="pccs_astral_violet"', auto_text)
        self.assertIn('data-blend-mode="gradient"', auto_text)
        self.assertEqual(len(re.findall(r"<feGaussianBlur\b", auto_text)), 0)


class TestHalftoneRoleR10(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import halftone_craft
        cls.hc = halftone_craft
        cls.tmp = tempfile.TemporaryDirectory(prefix="r10_ht_test_")
        cls.t = Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_preset_role_secondary_hero_auto(self):
        # auto default (3 screens) -> weak secondary-subtle, no 0° shadow layer
        out_auto = self.t / "preset_auto3.svg"
        r = self.hc.generate_preset("halftone_ribbon", "pccs_cherry_tea", width=420, height=280, out=out_auto)
        self.assertEqual(r["screens_count"], 3)
        self.assertEqual(r["role"], "secondary")
        self.assertEqual(r["role_requested"], "auto")
        self.assertEqual(r["role_token"], "secondary-subtle")
        self.assertEqual(r["expressive_tier"], "weak")
        self.assertFalse(r["shadow_layer_active"])
        self.assertNotIn("shadow", r["palette"])
        self.assertNotIn("0", [str(a) for a in r["angles"].values()])
        svg = out_auto.read_text(encoding="utf-8")
        self.assertIn('data-halftone-role="secondary-subtle"', svg)
        self.assertIn('data-halftone-role-requested="auto"', svg)
        # R9 bottom line: pure solid pop-flat circles, zero glint / radial / gradient
        self.assertNotIn("ht_grad_", svg)
        self.assertNotIn("<radialGradient", svg)
        self.assertEqual(r["glint_count"], 0)
        circles = re.findall(r'<circle\b[^>]*fill="([^"]+)"', svg)
        self.assertTrue(all(re.fullmatch(r"#[0-9A-F]{6}", c) for c in circles))
        # auto 4 screens -> strong hero-strong with 0° dark shadow structural screen
        out_auto4 = self.t / "preset_auto4.svg"
        r4 = self.hc.generate_preset("halftone_ribbon", "pccs_cherry_tea", width=420, height=280,
                                     screens=4, out=out_auto4)
        self.assertEqual(r4["screens_count"], 4)
        self.assertEqual(r4["role"], "hero")
        self.assertEqual(r4["role_token"], "hero-strong")
        self.assertEqual(r4["expressive_tier"], "strong")
        self.assertTrue(r4["shadow_layer_active"])
        self.assertIn("shadow", r4["palette"])
        self.assertEqual(r4["angles"]["shadow"], 0.0)
        self.assertIn('data-halftone-role="hero-strong"', out_auto4.read_text(encoding="utf-8"))
        # explicit --role secondary locks screens <= 3 (default 3, 1/2 allowed)
        out_s = self.t / "preset_sec.svg"
        rs = self.hc.generate_preset("halftone_bow", "pccs_astral_violet", role="secondary",
                                     width=360, height=240, out=out_s)
        self.assertEqual(rs["screens_count"], 3)
        self.assertEqual(rs["role"], "secondary")
        self.assertEqual(rs["role_requested"], "secondary")
        self.assertEqual(rs["role_token"], "secondary-subtle")
        self.assertFalse(rs["shadow_layer_active"])
        self.assertNotIn("shadow", rs["palette"])
        self.assertIn('data-halftone-role="secondary-subtle"', out_s.read_text(encoding="utf-8"))
        rs2 = self.hc.generate_preset("halftone_bow", "pccs_astral_violet", role="secondary",
                                      screens=2, width=360, height=240)
        self.assertEqual(rs2["screens_count"], 2)
        self.assertEqual(rs2["role_token"], "secondary-subtle")
        self.assertNotIn("shadow", rs2["palette"])
        # explicit --role hero locks screens >= 4 (default 4, activates 0° shadow)
        out_h = self.t / "preset_hero.svg"
        rh = self.hc.generate_preset("halftone_bow", "pccs_astral_violet", role="hero",
                                     width=400, height=260, out=out_h, png=None)
        self.assertEqual(rh["screens_count"], 4)
        self.assertEqual(rh["role"], "hero")
        self.assertEqual(rh["role_token"], "hero-strong")
        self.assertTrue(rh["shadow_layer_active"])
        self.assertIn("shadow", rh["palette"])
        self.assertEqual(rh["angles"]["shadow"], 0.0)
        self.assertIn('data-halftone-role="hero-strong"', out_h.read_text(encoding="utf-8"))
        # explicit conflicts -> structured ROLE_SCREENS_MISMATCH
        for kw in (dict(role="secondary", screens=4), dict(role="hero", screens=2), dict(role="hero", screens=3)):
            with self.subTest(conflict=kw):
                with self.assertRaises(ValueError) as cm:
                    self.hc.generate_preset("halftone_bow", "pccs_cherry_tea", **kw)
                self.assertEqual(getattr(cm.exception, "code", ""), "ROLE_SCREENS_MISMATCH")
                self.assertTrue(getattr(cm.exception, "hint", ""))
        with self.assertRaises(ValueError) as cm:
            self.hc.generate_preset("halftone_bow", "pccs_cherry_tea", role="decor")
        self.assertEqual(getattr(cm.exception, "code", ""), "UNKNOWN_ROLE")
        # R9 bottom lines: BAD_SCREENS / glossy coercion intact
        with self.assertRaises(ValueError) as cm:
            self.hc.generate_preset("halftone_ribbon", "pccs_cherry_tea", screens=5)
        self.assertEqual(getattr(cm.exception, "code", ""), "BAD_SCREENS")
        rg = self.hc.generate_preset("halftone_orbit", "pccs_sky_ribbon", style="glossy",
                                     width=320, height=200)
        self.assertEqual(rg["style"], "pop")
        self.assertEqual(rg["style_coerced_from"], "glossy")
        self.assertEqual(rg["glint_count"], 0)

    def test_from_image_role_secondary_hero_auto(self):
        src = ROOT / "assets" / "ornaments" / "prop_bow_red.png"
        # default auto = 4 screens -> hero-strong with 0° shadow structural layer
        r_auto = self.hc.generate_from_image(src, width=360)
        self.assertEqual(r_auto["screens_count"], 4)
        self.assertEqual(r_auto["role"], "hero")
        self.assertEqual(r_auto["role_requested"], "auto")
        self.assertEqual(r_auto["role_token"], "hero-strong")
        self.assertTrue(r_auto["shadow_layer_active"])
        self.assertIn("shadow", r_auto["palette"])
        self.assertEqual(r_auto["angles"]["shadow"], 0.0)
        # role secondary -> auto 3 screens, never activates 0° dark shadow layer
        out_s = self.t / "fi_secondary.svg"
        rs = self.hc.generate_from_image(src, width=360, role="secondary", out=out_s)
        self.assertEqual(rs["screens_count"], 3)
        self.assertEqual(rs["role"], "secondary")
        self.assertEqual(rs["role_token"], "secondary-subtle")
        self.assertEqual(rs["expressive_tier"], "weak")
        self.assertFalse(rs["shadow_layer_active"])
        self.assertNotIn("shadow", rs["palette"])
        self.assertEqual(list(rs["angles"].keys()), ["primary", "secondary", "highlight"])
        self.assertEqual(rs["angles"]["highlight"], 45.0)
        self.assertEqual(rs["glint_count"], 0)
        svg_s = out_s.read_text(encoding="utf-8")
        self.assertIn('data-halftone-role="secondary-subtle"', svg_s)
        self.assertIn('data-halftone-role-requested="secondary"', svg_s)
        self.assertNotIn('data-screen="shadow"', svg_s)
        self.assertNotIn("<radialGradient", svg_s)
        circles = re.findall(r'<circle\b[^>]*fill="([^"]+)"', svg_s)
        self.assertTrue(circles)
        self.assertTrue(all(re.fullmatch(r"#[0-9A-F]{6}", c) for c in circles))
        # role hero -> auto 4 screens incl. shadow 0°; 5 screens also allowed
        out_h = self.t / "fi_hero.svg"
        rh = self.hc.generate_from_image(src, width=360, role="hero", out=out_h)
        self.assertEqual(rh["screens_count"], 4)
        self.assertEqual(rh["role_token"], "hero-strong")
        self.assertEqual(rh["expressive_tier"], "strong")
        self.assertTrue(rh["shadow_layer_active"])
        self.assertIn("shadow", rh["palette"])
        self.assertEqual(rh["angles"]["shadow"], 0.0)
        svg_h = out_h.read_text(encoding="utf-8")
        self.assertIn('data-halftone-role="hero-strong"', svg_h)
        self.assertIn('data-screen="shadow"', svg_h)
        self.assertIn('data-screen-angle="0"', svg_h)
        rh5 = self.hc.generate_from_image(src, width=360, role="hero", screens=5)
        self.assertEqual(rh5["screens_count"], 5)
        self.assertEqual(rh5["role_token"], "hero-strong")
        self.assertEqual(rh5["angles"]["accent"], 30.0)
        # conflict combos -> ROLE_SCREENS_MISMATCH
        for kw in (dict(role="secondary", screens=4), dict(role="hero", screens=3), dict(role="hero", screens=2)):
            with self.subTest(conflict=kw):
                with self.assertRaises(ValueError) as cm:
                    self.hc.generate_from_image(src, width=320, **kw)
                self.assertEqual(getattr(cm.exception, "code", ""), "ROLE_SCREENS_MISMATCH")
                self.assertTrue(getattr(cm.exception, "hint", ""))
        # R9 bottom line: asset < 3 screens still rejected with BAD_SCREENS_FOR_ASSET
        with self.assertRaises(ValueError) as cm:
            self.hc.generate_from_image(src, screens=2)
        self.assertEqual(getattr(cm.exception, "code", ""), "BAD_SCREENS_FOR_ASSET")
        with self.assertRaises(ValueError) as cm:
            self.hc.generate_from_image(src, role="secondary", screens=2)
        self.assertEqual(getattr(cm.exception, "code", ""), "BAD_SCREENS_FOR_ASSET")

    def test_cli_role_contracts_and_list_presets(self):
        p = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "preset",
                            "--kind", "halftone_heart", "--theme", "pccs_peach_mint",
                            "--role", "hero", "--width", "320", "--height", "200",
                            "--out", str(self.t / "cli_hero.svg"), "--brief"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        payload = json.loads([ln for ln in p.stdout.splitlines() if ln.strip()][-1])
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["role"], "hero")
        self.assertEqual(payload["role_token"], "hero-strong")
        self.assertEqual(payload["screens_count"], 4)
        self.assertTrue(payload["shadow_layer_active"])
        self.assertEqual(payload["style"], "pop")
        self.assertEqual(payload["glint_count"], 0)
        # CLI secondary default screens <= 3
        p2 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "preset",
                             "--kind", "halftone_orbit", "--theme", "pccs_sky_ribbon",
                             "--role", "secondary", "--width", "300", "--height", "180",
                             "--out", str(self.t / "cli_secondary.svg")],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        r2 = json.loads(p2.stdout.strip().splitlines()[-1])
        self.assertEqual(r2["role_token"], "secondary-subtle")
        self.assertLessEqual(r2["screens_count"], 3)
        self.assertFalse(r2["shadow_layer_active"])
        # CLI mismatch -> structured ROLE_SCREENS_MISMATCH JSON
        p3 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "from-image",
                             "--input", str(ROOT / "assets" / "ornaments" / "prop_bow_red.png"),
                             "--role", "secondary", "--screens", "4",
                             "--out", str(self.t / "cli_bad.svg")],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertNotEqual(p3.returncode, 0)
        err = json.loads(p3.stdout.strip().splitlines()[-1])
        self.assertFalse(err["ok"])
        self.assertEqual(err["error"], "ROLE_SCREENS_MISMATCH")
        self.assertTrue(err.get("hint"))
        # CLI from-image --role secondary automatically uses 3 screens
        p4 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "from-image",
                             "--input", str(ROOT / "assets" / "ornaments" / "prop_bow_red.png"),
                             "--role", "secondary", "--width", "300",
                             "--out", str(self.t / "cli_fi_sec.svg")],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p4.returncode, 0, p4.stderr)
        r4 = json.loads(p4.stdout.strip().splitlines()[-1])
        self.assertEqual(r4["screens_count"], 3)
        self.assertEqual(r4["role_token"], "secondary-subtle")
        self.assertNotIn("shadow", r4["palette"])
        # list-presets declares R10 roles + keeps R9 contract
        p5 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), "list-presets"],
                            capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p5.returncode, 0, p5.stderr)
        lp = json.loads(p5.stdout)
        self.assertEqual(lp["roles"], ["secondary", "hero"])
        self.assertEqual(lp["role_tokens"], {"secondary": "secondary-subtle", "hero": "hero-strong"})
        self.assertEqual(lp["role_rules"]["secondary"]["max_screens"], 3)
        self.assertEqual(lp["role_rules"]["hero"]["min_screens"], 4)
        self.assertEqual(lp["styles"], ["pop"])
        self.assertIn("glossy", lp["legacy_style_aliases"])
        self.assertEqual(lp["screens"], [1, 2, 3, 4])
        self.assertEqual(lp["from_image_screens"], [3, 4, 5])
        self.assertEqual(lp["asset_min_screens"], 3)
        # schema / example declare --role & ROLE_SCREENS_MISMATCH, no glossy examples
        for flag in ("--schema", "--example"):
            p6 = subprocess.run([sys.executable, str(SCRIPTS / "halftone_craft.py"), flag],
                                capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p6.returncode, 0, p6.stderr)
            env = json.loads(p6.stdout.strip())
            self.assertTrue(env["ok"])
            blob = json.dumps(env, ensure_ascii=False)
            if flag == "--schema":
                self.assertIn("--role", blob)
                self.assertIn("ROLE_SCREENS_MISMATCH", blob)
                self.assertIn("UNKNOWN_ROLE", blob)
                self.assertIn("secondary-subtle", blob)
                self.assertIn("hero-strong", blob)
            if flag == "--example":
                self.assertNotIn("--style glossy", blob)
                self.assertIn("--screens 4", blob)
                self.assertIn("--role hero", blob)
                self.assertIn("--role secondary", blob)


class TestR10DocsAndContract(unittest.TestCase):
    def test_r10_docs_sync(self):
        vd = (ROOT / "references" / "vector-drawing.md").read_text(encoding="utf-8")
        acg = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        common = (
            "R10", "VECTOR-GRADIENT-R10", "三档过渡决策表", "flat", "soft", "gradient", "smooth",
            "feGaussianBlur", "cross-boundary", "alpha-ramp", "iso-contour",
            "0.96", "0.52", "0.18", "0.20", "0.42", "0.78",
            "data-stop-tone", "data-color-slot", "data-blur-filter-count", "radialGradient",
            "stop-opacity", "PCCS", "Diffusion Curves", "Gradient Mesh",
            "ROLE_SCREENS_MISMATCH", "UNKNOWN_ROLE", "secondary-subtle", "hero-strong",
            "secondary", "hero", "0°", "BAD_SCREENS_FOR_ASSET",
            "cel_vector_true_gradient_r10.jpg", "VECTOR_GRADIENT_R10",
            "test_v231_vector_gradient_r10",
        )
        for needle in common:
            self.assertIn(needle, vd, f"vector-drawing.md missing {needle!r}")
            self.assertIn(needle, acg, f"acg-decorative-design-system.md missing {needle!r}")
        # R9 needles retained for the R9 docs contract
        for needle in ("R9", "纯平波普", "Pop Flat", "1–4", "3–5", "VECTOR-HALFTONE-R9",
                       "_outer_clip", "linearGradient", "stdDeviation", "clipPath", "--blend-mode",
                       "opacity", "glossy", "Glossy Pearl"):
            self.assertIn(needle, vd, f"vector-drawing.md lost R9 needle {needle!r}")
            self.assertIn(needle, acg, f"acg-decorative-design-system.md lost R9 needle {needle!r}")

    def test_script_schema_and_help_contracts(self):
        import svg_vectorize
        # blend-mode normalization contract
        self.assertEqual(svg_vectorize._normalize_blend_mode("smooth"), ("smooth", "smooth"))
        self.assertEqual(svg_vectorize._normalize_blend_mode("soft"), ("smooth", "soft"))
        self.assertEqual(svg_vectorize._normalize_blend_mode("gradient"), ("gradient", "gradient"))
        self.assertEqual(svg_vectorize._normalize_blend_mode("flat"), ("flat", "flat"))
        with self.assertRaises(ValueError):
            svg_vectorize._normalize_blend_mode("glow")
        # CLI help advertises all three tiers
        p = subprocess.run([sys.executable, str(SCRIPTS / "svg_vectorize.py"), "redraw", "--help"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        for needle in ("--blend-mode", "soft", "gradient", "flat"):
            self.assertIn(needle, p.stdout)


if __name__ == "__main__":
    unittest.main()
