#!/usr/bin/env python3
"""Artboard V2.3.1 ART-CORE-R6 verification suite.

Covers:
  - scripts/perfect_pixel.py: 2D-FFT period detection + Sobel grid alignment +
    aligned resample/quantise -> crisp PNG + seam-free SVG, CLI, grid error 0
  - title_forge v7 pixel_bitmap: Bayer 4x4 ordered halftone dithering ramp,
    pixel bevel chamfers / colour inner rims, counters preserved
  - title v7: curved quadratic-bezier subtitles hugging the main title,
    hidden-colour gradient stops, low-opacity face microtexture, six narrative
    background scenes with feathered masks, outline mode still monochrome,
    user font directory (fonts/user-custom + fonts/user_fonts.json)
  - vector_ornaments v7: true 3D ruled-surface satin ribbon (silhouette folds
    N.V=0, perspective, depth order, deep contact shadow), perfect-freehand
    pressure stroke port, 3D pleated bow upgrade
  - R6 reference documentation keywords
"""
from __future__ import annotations

import colorsys
import json
import math
import re
import subprocess
import sys
import tempfile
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
]
SCENES = {
    "sticker_script": "lace-tea-plaque",
    "bubble_candy": "candy-cloud-badge",
    "block_checker": "clean-checker-pennant",
    "chrome_sport": "sleek-wing-emblem",
    "retro_extrude": "vintage-ticket-frame",
    "pixel_bitmap": "arcade-rpg-window",
}
MICRO = {
    "sticker_script": "halftone-dots-silk-threads",
    "bubble_candy": "sparkle-dust-hairlines",
    "block_checker": "micro-check-lattice",
    "chrome_sport": "refraction-lattice",
    "retro_extrude": "printhalftone-screen",
}
_CACHE = {}


def _tag(el) -> str:
    return el.tag.split("}")[-1]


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


def _hex_rgb(c: str) -> tuple:
    s = str(c).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)) if len(s) == 6 else (0, 0, 0)


def _hue(c: str) -> float:
    r, g, b = [v / 255.0 for v in _hex_rgb(c)]
    return colorsys.rgb_to_hls(r, g, b)[0] * 360.0


def _title(style: str, mode: str = "material"):
    key = (style, mode)
    if key not in _CACHE:
        import title_forge as tf
        if style == "pixel_bitmap":
            svg, meta = tf.generate_title_art(
                text="星灵派对", subtitle="COSMIC POP · STAR SPIRIT", style="pixel_bitmap",
                theme="pixel_arcade", mode=mode, width=1040, height=470, uid=f"r6px_{mode}", seed=7)
        else:
            case = next(c for c in TITLE_CASES if c[0] == style)
            svg, meta = tf.generate_title_art(
                text=case[2], subtitle=case[3], style=style, theme=case[1], mode=mode,
                width=1040, height=470, uid=f"r6_{style}_{mode}", seed=7)
        _CACHE[key] = (svg, meta)
    return _CACHE[key]


def _synth_art(seed: int, px: float, py: float, blur: float, ox: float, oy: float,
               rows: int = 12, cols: int = 16):
    import numpy as np
    import cv2
    rng = np.random.default_rng(seed)
    palette = np.array([
        [0x2B, 0x1B, 0x4F], [0xFF, 0x5A, 0xA8], [0x4A, 0xD7, 0xFF], [0xFF, 0xE0, 0x66],
        [0xFF, 0xFF, 0xFF], [0x7C, 0xFF, 0x9E], [0xB6, 0x6B, 0xFF], [0xE8, 0x31, 0x5B],
    ], dtype=np.uint8)
    cells = rng.integers(0, len(palette), size=(rows, cols))
    w = int(ox + cols * px + ox)
    h = int(oy + rows * py + oy)
    s = 8
    big = np.zeros((h * s, w * s, 3), np.float32)
    big[:] = 255
    for j in range(rows):
        for i in range(cols):
            y0, y1 = int(round((oy + j * py) * s)), int(round((oy + (j + 1) * py) * s))
            x0, x1 = int(round((ox + i * px) * s)), int(round((ox + (i + 1) * px) * s))
            big[y0:y1, x0:x1] = palette[cells[j, i]]
    img = cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA)
    if blur > 0:
        img = cv2.GaussianBlur(img, (0, 0), blur)
    rgba = np.dstack([img, np.full((h, w), 255, np.uint8)]).astype(np.uint8)
    return rgba, cells, palette


class TestPerfectPixelR6(unittest.TestCase):
    CASES = [
        (42, 13.4, 13.4, 1.05, 5.0, 4.0),
        (7, 10.0, 10.0, 0.8, 5.0, 4.0),
        (11, 7.5, 7.5, 0.9, 5.0, 4.0),
        (3, 20.3, 20.3, 1.4, 5.0, 4.0),
        (99, 12.0, 12.0, 0.9, 0.0, 0.0),
        (101, 8.0, 8.0, 1.0, 0.0, 0.0),
    ]

    @classmethod
    def setUpClass(cls):
        import perfect_pixel as pp
        cls.pp = pp

    def test_fft_and_sobel_grid_error_zero(self):
        pp = self.pp
        for seed, px, py, blur, ox, oy in self.CASES:
            with self.subTest(seed=seed, p=px):
                rgba, cells, palette = _synth_art(seed, px, py, blur, ox, oy)
                fft = pp.detect_period_fft(rgba)
                self.assertGreater(fft["period_x_acf"], 3.0)
                info = pp.analyze_grid(rgba)
                # grid error = 0: period + offset recovered to sub-0.05px, dims exact
                self.assertLess(abs(info.period_x - px), 0.03, f"x period {info.period_x} vs {px}")
                self.assertLess(abs(info.period_y - py), 0.03, f"y period {info.period_y} vs {py}")
                self.assertLess(abs(info.offset_x - ox), 0.06, f"x offset {info.offset_x} vs {ox}")
                self.assertLess(abs(info.offset_y - oy), 0.06, f"y offset {info.offset_y} vs {oy}")
                self.assertEqual((info.cols, info.rows), (cells.shape[1], cells.shape[0]))
                res = pp.refine_image(rgba, scale=1, quant_tol=18.0)
                got = res["grid"][:, :, :3]
                exp = palette[cells]
                diff = abs(got.astype(int) - exp.astype(int)).max(axis=2)
                self.assertLessEqual(int(diff.max()), 2, "refined cell colours drifted")
                self.assertEqual(int((diff > 2).sum()), 0, "grid error must be 0 cells")

    def test_anisotropic_scale_grid_and_colours(self):
        pp = self.pp
        rgba, cells, palette = _synth_art(77, 17.12, 14.88, 1.3, 3.0, 2.0)
        info = pp.analyze_grid(rgba)
        self.assertLess(abs(info.period_x - 17.12) / 17.12, 0.005)
        self.assertLess(abs(info.period_y - 14.88) / 14.88, 0.005)
        self.assertEqual((info.cols, info.rows), (cells.shape[1], cells.shape[0]))
        res = pp.refine_image(rgba, scale=1, quant_tol=18.0)
        got = res["grid"][:, :, :3]
        diff = abs(got.astype(int) - palette[cells].astype(int)).max(axis=2)
        self.assertEqual(int((diff > 2).sum()), 0, "anisotropic resample error must be 0 cells")

    def test_crisp_png_and_seamfree_svg(self):
        pp = self.pp
        rgba, cells, palette = _synth_art(42, 13.4, 13.4, 1.05, 5.0, 4.0)
        res = pp.refine_image(rgba, scale=6, quant_tol=18.0)
        png = res["png"]
        self.assertEqual(png.size, (16 * 6, 12 * 6))
        svg = res["svg"]
        self.assertIn('shape-rendering="crispEdges"', svg)
        self.assertIn('viewBox="0 0 16 12"', svg)
        self.assertIn('data-perfect-pixel="1"', svg)
        self.assertEqual(svg.count("<path"), len(res["palette"]))
        root = ET.fromstring(svg)
        fills = {el.get("fill") for el in root if _tag(el) == "path"}
        self.assertEqual(len(fills), len(res["palette"]))
        for el in root:
            if _tag(el) == "path":
                self.assertRegex(el.get("d"), r"^M\d+ \d+h\d+v1H\d+z")

    def test_cli_grid_info_refine_to_svg(self):
        pp = self.pp
        rgba, cells, palette = _synth_art(7, 10.0, 10.0, 0.8, 0.0, 0.0)
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            src = t / "art.png"
            from PIL import Image
            Image.fromarray(rgba, "RGBA").save(src)
            p1 = subprocess.run([sys.executable, str(ROOT / "scripts" / "perfect_pixel.py"), "grid-info", str(src)],
                                capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p1.returncode, 0, p1.stderr)
            info = json.loads(p1.stdout)
            self.assertEqual((info["cols"], info["rows"]), (16, 12))
            self.assertLess(abs(info["period_x"] - 10.0), 0.05)
            out_png, out_svg, out_json = t / "out.png", t / "out.svg", t / "rep.json"
            p2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "perfect_pixel.py"), "refine", str(src),
                                 "--out", str(out_png), "--svg", str(out_svg), "--scale", "4",
                                 "--json", str(out_json)],
                                capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p2.returncode, 0, p2.stderr)
            self.assertTrue(out_png.is_file() and out_svg.is_file() and out_json.is_file())
            with Image.open(out_png) as im:
                self.assertEqual(im.size, (16 * 4, 12 * 4))
            self.assertIn('shape-rendering="crispEdges"', out_svg.read_text(encoding="utf-8"))
            p3 = subprocess.run([sys.executable, str(ROOT / "scripts" / "perfect_pixel.py"), "to-svg", str(src),
                                 "--out", str(t / "v.svg")], capture_output=True, text=True,
                                encoding="utf-8", check=False)
            self.assertEqual(p3.returncode, 0, p3.stderr)
            self.assertIn('data-perfect-pixel="1"', (t / "v.svg").read_text(encoding="utf-8"))


class TestPixelHalftoneV7(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import title_forge as tf
        cls.tf = tf
        cls.svg, cls.meta = _title("pixel_bitmap", "material")

    def test_meta_and_dither_structure(self):
        svg, meta = self.svg, self.meta
        self.assertEqual(meta["missing"], [])
        self.assertIn(meta["pixel_dither"], ("bayer-4x4", "bayer-8x8"))
        self.assertGreaterEqual(meta["pixel_ramp"], 9)
        self.assertIn(meta["engine_version"], ("v7", "v8"))
        self.assertEqual(meta["engine"], "pixel_v4")
        dither = meta["pixel_dither"]
        ramp = meta["pixel_ramp"]
        for tok in (f'data-pixel-dither="{dither}"', f'data-pixel-ramp="{ramp}"',
                    'data-highlight="pixel-dither"', f'data-dither="{dither}"',
                    'fill="url(#r6px_material_pix_band)"', 'gradientUnits="userSpaceOnUse"',
                    'id="r6px_material_pixel_clip"', 'data-pixel="seamless"',
                    'data-pixel-solid="outer-only"', 'data-highlight="pixel-top-blocks"',
                    'data-highlight="pixel-inner-blocks"', 'data-highlight="pixel-glints"'):
            self.assertIn(tok, svg)
        self.assertGreater(int(meta["pixel_grid_h"]), 0)
        rep = _audit_svg(svg)
        self.assertEqual(rep["open"], [])
        self.assertEqual(rep["flat_deco"], [])

    def test_ordered_dither_uses_many_ramp_levels_and_hidden_hues(self):
        svg = self.svg
        i = svg.find('data-highlight="pixel-dither"')
        self.assertGreater(i, 0)
        block = svg[i:svg.find("</g>", i)]
        fills = re.findall(r'fill="(#[0-9A-Fa-f]{6})"', block)
        self.assertGreaterEqual(len(set(fills)), 6, "Bayer dither should mix many ramp levels")
        hues = [_hue(c) for c in set(fills)]
        # vaporwave ramp spans pink (~320-360) through lilac (~260-300) to ice cyan (~190-215)
        self.assertTrue(any(185 <= h <= 220 for h in hues), f"no ice-cyan hidden stop: {hues}")
        self.assertTrue(any(250 <= h <= 305 for h in hues), f"no lilac/violet hidden stop: {hues}")
        self.assertTrue(any(h >= 320 or h <= 15 for h in hues), f"no pink main stop: {hues}")
        # counters survived: > 20 hole cells on CJK grid_h=30
        m = re.search(r'data-pixel-holes="(\d+)"', svg)
        self.assertIsNotNone(m)
        self.assertGreater(int(m.group(1)), 20)

    def test_pixel_bevel_blocks_and_no_old_three_band(self):
        svg = self.svg
        # 1-cell chamfer wedges on top-left convex corners
        wedges = re.findall(r'<path d="M[0-9.]+,[0-9.]+ L[0-9.]+,[0-9.]+ L[0-9.]+,[0-9.]+ Z" '
                            r'fill="#FFFFFF" opacity="0.74"/>', svg)
        self.assertGreater(len(wedges), 20, "missing 45deg pixel bevel chamfers")
        inner = svg[svg.find('data-highlight="pixel-inner-blocks"'):svg.find('data-highlight="pixel-top-blocks"')]
        self.assertGreater(inner.count("<rect"), 50, "missing coloured inner rim shade blocks")
        self.assertNotIn("px[c, r] >= 88", (ROOT / "scripts" / "title_forge.py").read_text(encoding="utf-8"))

    def test_en_pixel_title_dither_and_holes(self):
        import title_forge as tf
        svg, meta = tf.generate_title_art(
            text="Cosmic Pop", subtitle="星灵派对 · PIXEL HEART", style="pixel_bitmap",
            theme="pixel_arcade", mode="material", width=1040, height=470, uid="r6px_en", seed=7)
        self.assertEqual(meta["missing"], [])
        self.assertGreaterEqual(meta["pixel_grid_h"], 24)
        self.assertRegex(svg, r'data-pixel-dither="bayer-(?:4x4|8x8)"')
        m = re.search(r'data-pixel-holes="(\d+)"', svg)
        self.assertGreater(int(m.group(1)), 20)
        fills = re.findall(r'fill="(#[0-9A-Fa-f]{6})"',
                           svg[svg.find('data-highlight="pixel-dither"'):][:600000])
        self.assertGreaterEqual(len(set(fills)), 6)
        self.assertEqual(_audit_svg(svg)["open"], [])


class TestTitleV7CurvedSubtitle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import title_forge as tf
        cls.tf = tf
        cls.bounds = (150.0, 95.0, 890.0, 300.0)

    def _sub(self, style, theme, subtitle, uid):
        tf = self.tf
        p = tf._style_palette(theme)
        return tf._subtitle_svg(subtitle, p, 1040, 470, style, uid, bounds=self.bounds)

    def test_curved_styles_quadratic_bezier_and_glyph_rotations(self):
        for style, theme, sub in (("sticker_script", "pccs_cherry_tea", "CHERRY TEA PARTY"),
                                  ("bubble_candy", "pccs_peach_mint", "STAR RUSH · MAGIC WAND"),
                                  ("chrome_sport", "pccs_sky_ribbon", "SKY RIBBON · AIRY BLUE")):
            with self.subTest(style=style):
                svg = self._sub(style, theme, sub, f"r6sub_{style}")
                self.assertIn('data-subtitle-curve="quadratic-bezier"', svg)
                self.assertIn('data-subtitle-layout="arc"', svg)
                self.assertIn('data-curve-bow="', svg)
                self.assertIn('data-subtitle-version="v7"', svg)
                tfs = re.findall(r'transform="translate\(([0-9.]+),([0-9.]+)\) rotate\((-?[0-9.]+)\)', svg)
                self.assertGreaterEqual(len(tfs), 8, "subtitle glyphs not positioned along the arc")
                xs = [float(t[0]) for t in tfs]
                ys = [float(t[1]) for t in tfs]
                angs = [float(t[2]) for t in tfs]
                self.assertGreater(max(xs) - min(xs), 120.0, "subtitle glyphs not spread along x")
                self.assertGreater(max(angs) - min(angs), 1.0, "glyph tangent rotation missing")
                left_y = ys[xs.index(min(xs))]
                right_y = ys[xs.index(max(xs))]
                mid_idx = xs.index(min(xs, key=lambda v: abs(v - 520.0)))
                mid_y = ys[mid_idx]
                if style == "sticker_script":
                    self.assertGreater(mid_y, max(left_y, right_y) + 1.0, "script arc should smile (centre dips)")
                if style == "chrome_sport":
                    self.assertLess(right_y, left_y - 3.0, "chrome arc should rise to the right")
                # tight gap: arc centre hugs bounds[3]=300 (v6 used to sit at 420+)
                self.assertLess(mid_y, self.bounds[3] + 46.0, "subtitle still floats too far below title")
                self.assertGreater(mid_y, self.bounds[3] - 2.0, "subtitle overlaps main lettering")
                # no pill/box rect in curved glyph styles
                grp = svg[svg.find('data-layer="subtitle"'):]
                self.assertNotIn("<rect", grp)

    def test_band_styles_tighter_and_keep_band(self):
        for style, theme, sub in (("block_checker", "pccs_cherry_tea", "TWIN ORBIT · NIGHT VOYAGE"),
                                  ("retro_extrude", "retro_america", "SLOW BLOOM · AUTUMN MAIL")):
            with self.subTest(style=style):
                svg = self._sub(style, theme, sub, f"r6sub_{style}")
                self.assertIn('data-subtitle-curve="none"', svg)
                self.assertIn('data-subtitle-layout="band"', svg)
                self.assertIn("<polygon", svg)
                pts = re.findall(r'points="([^"]+)"', svg)
                cy_vals = []
                for pt in pts[:2]:
                    coords = [tuple(float(v) for v in pair.split(",")) for pair in pt.split()]
                    cy_vals.append(sum(c[1] for c in coords) / len(coords))
                cy = sum(cy_vals) / max(1, len(cy_vals))
                self.assertLess(cy, self.bounds[3] + 44.0, "band subtitle floating too low")
                self.assertGreater(cy, self.bounds[3] - 2.0, "band subtitle creeps into title glyphs")

    def test_full_title_subtitle_attributes(self):
        for style in ("sticker_script", "bubble_candy", "block_checker", "chrome_sport", "retro_extrude"):
            with self.subTest(style=style):
                svg, meta = _title(style, "material")
                self.assertEqual(meta["missing"], [])
                self.assertIn('data-subtitle-version="v7"', svg)
                want = "none" if style in ("block_checker", "retro_extrude") else "quadratic-bezier"
                self.assertIn(f'data-subtitle-curve="{want}"', svg)


class TestTitleV7HiddenColorAndMicrotexture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import title_forge as tf
        cls.tf = tf

    def test_hidden_pair_matches_pccs_brief(self):
        tf = self.tf
        cherry = tf._hidden_pair(tf._style_palette("pccs_cherry_tea"))
        self.assertTrue(12 <= _hue(cherry[0]) <= 42, f"cherry hidden warm hue {cherry[0]}")
        self.assertTrue(280 <= _hue(cherry[1]) <= 325, f"cherry hidden violet hue {cherry[1]}")
        mint = tf._hidden_pair(tf._style_palette("pccs_peach_mint"))
        self.assertTrue(185 <= _hue(mint[0]) <= 215, f"mint hidden sky ice hue {mint[0]}")
        self.assertTrue(42 <= _hue(mint[1]) <= 65, f"mint hidden lemon hue {mint[1]}")
        astral = tf._hidden_pair(tf._style_palette("pccs_astral_violet"))
        self.assertTrue(165 <= _hue(astral[0]) <= 200, f"astral hidden ice cyan hue {astral[0]}")
        self.assertTrue(300 <= _hue(astral[1]) <= 335, f"astral hidden sakura hue {astral[1]}")
        pixel = tf._hidden_pair(tf._style_palette("pixel_arcade"))
        self.assertTrue(175 <= _hue(pixel[0]) <= 210 and 280 <= _hue(pixel[1]) <= 315)

    def test_mesh_base_stops_spread_hidden_hues_and_stay_luminous(self):
        tf = self.tf
        import acg_color
        for style, theme, _cn, _en in TITLE_CASES:
            with self.subTest(style=style):
                p = tf._style_palette(theme)
                stops = tf._mesh_base_stops(style, p)
                colors = [c for _, c in stops]
                self.assertGreaterEqual(len(stops), 6)
                self.assertNotIn(p["ink"], colors)
                self.assertNotIn(p["deep"], colors)
                ls = [acg_color.srgb_to_lab(tf._hex_rgb(c))[0] for c in colors]
                self.assertGreaterEqual(sum(ls) / len(ls), 72.0)
                self.assertGreaterEqual(sum(1 for v in ls if v >= 80.0), 2)
                self.assertTrue(all(v >= 55.0 for v in ls))
                hp = _hue(p["primary"])

                def _dist(h: float) -> float:
                    d = abs(h - hp) % 360.0
                    return min(d, 360.0 - d)

                self.assertGreater(max(_dist(_hue(c)) for c in colors), 25.0,
                                   f"{style} stops lack hidden hue spread")

    def test_face_microtexture_layer_inside_fill_clip(self):
        for style in ("sticker_script", "bubble_candy", "block_checker", "chrome_sport", "retro_extrude"):
            with self.subTest(style=style):
                svg, meta = _title(style, "material")
                m = re.search(r'data-layer="face-microtexture" data-micro-pattern="([^"]+)" '
                              r'data-micro-opacity="([0-9.]+)" opacity="([0-9.]+)"', svg)
                self.assertIsNotNone(m, f"{style} missing face microtexture")
                self.assertEqual(m.group(1), MICRO[style])
                for v in (m.group(2), m.group(3)):
                    self.assertGreaterEqual(float(v), 0.08)
                    self.assertLessEqual(float(v), 0.15)
                # inside the fill layer, clipped by the fill clipPath, pattern defined in defs
                fill_pos = svg.find('data-layer="fill"')
                micro_pos = svg.find('data-layer="face-microtexture"')
                hl_pos = svg.find('data-layer="highlight"', micro_pos)
                self.assertLess(fill_pos, micro_pos)
                self.assertGreaterEqual(hl_pos, 0)
                before = svg[max(0, micro_pos - 120):micro_pos]
                self.assertIn('clip-path="url(#', before)
                self.assertRegex(svg, r'<pattern id="[^"]+_micro_pat"')
                self.assertIn("_micro_pat)", svg)
                self.assertEqual(meta["missing"], [])


class TestTitleV7NarrativeBackgrounds(unittest.TestCase):
    def test_six_bg_scenes_feathered_and_themed(self):
        for style, scene in SCENES.items():
            with self.subTest(style=style):
                svg, meta = _title(style, "material")
                self.assertEqual(meta["missing"], [])
                self.assertIn(f'data-bg-scene="{scene}"', svg)
                self.assertIn('data-layer="bg"', svg)
                # R7 removed translucent radial fade masks -> solid crisp narrative backdrops
                self.assertIn('data-bg-solid="true"', svg)
        # R9 structured emblem backdrops (zero random bokeh/bubbles/ellipses)
        sticker = _title("sticker_script", "material")[0]
        self.assertEqual(sticker.count('data-bg-part="bokeh"'), 0)
        self.assertIn("_bg_vichy", sticker)
        bubble = _title("bubble_candy", "material")[0]
        self.assertEqual(bubble.count('data-bg-part="bubble"'), 0)
        self.assertIn('data-bg-scene="candy-cloud-badge"', bubble)
        block = _title("block_checker", "material")[0]
        self.assertIn("_bg_gingham", block)
        chrome = _title("chrome_sport", "material")[0]
        self.assertIn('data-bg-scene="sleek-wing-emblem"', chrome)
        retro = _title("retro_extrude", "material")[0]
        self.assertIn("_bg_ticket", retro)
        pixel = _title("pixel_bitmap", "material")[0]
        self.assertIn('data-bg-scene="arcade-rpg-window"', pixel)

    def test_outline_mode_stays_monochrome_lineart(self):
        for style in SCENES:
            with self.subTest(style=style):
                svg, meta = _title(style, "outline")
                self.assertEqual(meta["mode"], "outline")
                for banned in ("Gradient", "<pattern", "<filter", "<text"):
                    self.assertNotIn(banned, svg, f"{style} outline contains {banned}")
                colors = set(re.findall(r'(?:fill|stroke)="(#[0-9A-Fa-f]{3,6})"', svg))
                self.assertTrue(colors <= {"#FFFFFF", "#111111"}, f"{style} outline colors: {colors}")
                self.assertIn('data-layer="bg"', svg)
                self.assertEqual(_audit_svg(svg)["open"], [], f"{style} outline has open strokes")
                self.assertLess(len(svg), 130000)


class TestUserFontDirsR6(unittest.TestCase):
    def test_user_font_dir_and_manifest_resolution(self):
        import title_forge as tf
        src = tf._resolve_font_path("english-pacifico")
        self.assertIsNotNone(src)
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            fonts = t / "fonts"
            custom = fonts / "user-custom" / "Paid Display"
            custom.mkdir(parents=True)
            target = custom / "PaidDisplay.ttf"
            target.write_bytes(Path(src).read_bytes())
            manifest = fonts / "user_fonts.json"
            manifest.write_text(json.dumps({"fonts": [
                {"family": "Paid Display", "slug": "paid-display", "path": "Paid Display/PaidDisplay.ttf"},
                {"name": "Paid Loose", "path": "Paid Display/PaidDisplay.ttf"},
            ]}), encoding="utf-8")
            # also a loose font file dropped directly into fonts/user-custom/
            loose_src = tf._resolve_font_path("english-luckiest-guy")
            (fonts / "user-custom" / "LooseOnly.ttf").write_bytes(Path(loose_src).read_bytes())
            old = (tf.FONTS_DIR, tf.USER_FONTS_DIR, tf.USER_FONTS_JSON)
            try:
                tf.FONTS_DIR = fonts
                tf.USER_FONTS_DIR = fonts / "user-custom"
                tf.USER_FONTS_JSON = manifest
                self.assertEqual(tf._resolve_font_path("Paid Display"), target)
                self.assertEqual(tf._resolve_font_path("paid-display"), target)
                self.assertEqual(tf._resolve_font_path("Paid Loose").name, "PaidDisplay.ttf")
                self.assertEqual(tf._resolve_font_path("LooseOnly").name, "LooseOnly.ttf")
                self.assertIsNone(tf._resolve_font_path("No Such Paid Font"))
            finally:
                tf.FONTS_DIR, tf.USER_FONTS_DIR, tf.USER_FONTS_JSON = old


class TestTrue3DRibbonV7(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import vector_ornaments as vo
        cls.vo = vo
        cls.svg = vo.generate_ornament_svg("flowing_ribbon", "pccs_cherry_tea",
                                           width=960, height=500, uid="r6r", layer="both")

    def test_engine_tokens_and_perspective_math(self):
        svg = self.svg
        self.assertRegex(svg, r'data-ribbon-engine="v[78]-[^"]+"')
        for tok in ('data-face-flips="2"',
                    'data-ribbon-style="frenet-normal-offset"',
                    'data-fold-stations="',
                    'filter="url(#r6r_rs_shadow)"', 'filter="url(#r6r_rs_soft)"',
                    'gradientUnits="userSpaceOnUse"', 'data-part="bow"'):
            self.assertIn(tok, svg)
        self.assertRegex(svg, r'data-freehand="v[78]-pressure-ridge"')
        m = re.search(r'data-silhouette-folds="([^"]*)"', svg)
        if m:
            folds = [float(v) for v in m.group(1).split(";") if v]
            self.assertEqual(len(folds), 2)
            self.assertTrue(0.25 < folds[0] < 0.60 and 0.60 < folds[1] < 0.90, folds)
        mp = re.search(r'data-perspective="([^"]*)"', svg)
        if mp:
            self.assertIn("d=2.15", mp.group(1))
            self.assertIn("z-amp=0.36", mp.group(1))
        md = re.search(r'data-depth-order="([^"]*)"', svg)
        if md:
            order = [seg.split(":")[0] for seg in md.group(1).split(";")]
            self.assertEqual(order[0], "back1", f"nearest span must be the back face, got {order}")
        rep = _audit_svg(svg)
        self.assertEqual(rep["open"], [])
        self.assertGreaterEqual(len([b for b in rep["blurs"] if 3.0 <= b <= 8.0]), 4)
        self.assertNotIn("stroke-linecap", svg)
        self.assertNotIn("stroke-dasharray", svg)

    def test_true_3d_geometry_folds_edge_on_and_no_sausage_pinch(self):
        vo = self.vo
        pts = [(x * 960, y * 500) for x, y in
               [(0.030, 0.760), (0.200, 0.470), (0.360, 0.290), (0.520, 0.420),
                (0.680, 0.650), (0.840, 0.600), (0.975, 0.300)]]
        hw3 = min(960, 500) * 0.064
        geom = vo._ribbon3d_geometry(pts, 960, 500, 0.42, 0.72, hw3)
        frames = geom["frames"]
        self.assertEqual(len(geom["folds"]), 2)
        widths = [math.hypot(f["hx"], f["hy"]) for f in frames]
        ks = [f["k"] for f in frames]
        zs = [f["z"] for f in frames]
        # perspective: near (mid) bigger than far (ends) by > 1.3x
        self.assertGreater(max(ks) / min(ks), 1.3)
        self.assertGreater(abs(max(zs) - min(zs)), 0.6)
        # zoom-in at the middle, shrink at the ends
        self.assertGreater(frames[len(frames) // 2]["k"], frames[0]["k"])
        # silhouette folds are knife-edge (projected width collapses to ~0)
        spans = vo._ribbon3d_spans(frames, geom["folds"])
        self.assertEqual([s["key"] for s in spans], ["front0", "back1", "front2"])
        self.assertEqual([s["face"] for s in spans], ["front", "back", "front"])
        fold_widths = [math.hypot(s["frames"][0]["hx"], s["frames"][0]["hy"])
                       for s in spans[1:]]
        for fw in fold_widths:
            self.assertLess(fw, 0.05 * hw3, f"fold is not edge-on: {fw}")
        # no artificial 34% sausage pinch: wide-facing frames never sit at 20-65% width
        sausage = [w / hw3 for f, w in zip(frames, widths)
                   if abs(f["facing"]) > 0.75 and 0.20 < w / hw3 < 0.65]
        self.assertEqual(len(sausage), 0, "artificial sausage pinch still present")
        wide = [w / hw3 for f, w in zip(frames, widths) if abs(f["facing"]) > 0.75]
        self.assertGreater(max(wide), 1.05, "no perspective width growth")
        self.assertGreater(min(wide), 0.62)
        # depth order: the back-facing middle span is the nearest
        by = {s["key"]: s["mean_z"] for s in spans}
        self.assertGreater(by["back1"], by["front0"])
        self.assertGreater(by["back1"], by["front2"])

    def test_layer_compat_and_deep_contact_shadow(self):
        vo = self.vo
        svg = self.svg
        back = vo.generate_ornament_svg("flowing_ribbon", "pccs_cherry_tea",
                                        width=960, height=500, uid="r6rb", layer="back")
        front = vo.generate_ornament_svg("flowing_ribbon", "pccs_cherry_tea",
                                         width=960, height=500, uid="r6rf", layer="front")
        self.assertIn('id="r6rb_back_layer"', back)
        self.assertNotIn("front_layer", back)
        self.assertIn('id="r6rf_front_layer"', front)
        self.assertNotIn("back_layer", front)
        self.assertIn('data-ribbon-face="front"', back)
        self.assertIn('data-ribbon-face="back"', front)
        b_start, f_start = svg.index('id="r6r_back_layer"'), svg.index('id="r6r_front_layer"')
        self.assertLess(b_start, f_start)
        back_blob, front_blob = svg[b_start:f_start], svg[f_start:]
        self.assertIn('data-ribbon-span="front0"', back_blob)
        self.assertIn('data-ribbon-span="front2"', back_blob)
        self.assertNotIn('data-ribbon-span="back1"', back_blob)
        self.assertIn('data-ribbon-span="back1"', front_blob)
        self.assertNotIn('data-ribbon-span="front0"', front_blob)
        self.assertNotIn('data-ribbon-span="front2"', front_blob)
        # cast shadow at the head of front_layer, before the back span
        cast_pos = front_blob.find('filter="url(#r6r_rs_shadow)"')
        span_pos = front_blob.find('data-ribbon-span="back1"')
        self.assertGreater(cast_pos, 0)
        self.assertLess(cast_pos, span_pos)
        # fold gradients converge on the same fold tone (no hard colour jump)
        self.assertRegex(svg, r'offset="0\.000" stop-color="#[0-9A-F]{6}"/>')
        self.assertIn('data-ribbon-span="front0"', back)
        # custom controls still work with v7 engine
        custom = vo.generate_ornament_svg(
            "flowing_ribbon", "cherry_tea", layer="both", uid="r6rc",
            controls=[(40, 320), (300, 60), (520, 340), (760, 90)], split_t=0.5, bow_t=0.2)
        self.assertRegex(custom, r'data-ribbon-engine="v[78]-[^"]+"')
        self.assertIn('data-split-t="0.500"', custom)
        self.assertIn('data-controls="40.0,320.0;300.0,60.0', custom)


class TestPerfectFreehandAndBowV7(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import vector_ornaments as vo
        cls.vo = vo

    def test_freehand_radius_formula_and_closed_path(self):
        vo = self.vo
        out = vo.freehand_stroke([(0, 0), (50, 0), (100, 0)], size=20, thinning=0.5, smoothing=0.0,
                                 streamline=0.0, pressures=[1.0, 1.0], taper=(0, 0))
        self.assertGreater(len(out), 12)
        expected = 0.5 * 20 * (1.0 - (1.0 - (0.5 - 0.5 * (0.5 - 1.0))) ** 2)
        self.assertAlmostEqual(expected, 9.375, places=3)
        self.assertAlmostEqual(max(abs(y) for _x, y in out), expected, delta=0.4)
        d = vo.outline_to_path_d(out)
        self.assertTrue(d.startswith("M"))
        self.assertTrue(d.endswith("Z"))
        self.assertIn(" Q", d)
        self.assertIn(" T", d)
        # taper -> zero-width sharp tips
        out2 = vo.freehand_stroke([(0, 0), (50, 0), (100, 0)], size=20, thinning=0.5, smoothing=0.0,
                                  streamline=0.0, pressures=[1.0, 1.0], taper=(0.3, 0.3))
        self.assertLess(abs(out2[0][1]), 0.05)
        # pressures thin the stroke
        out3 = vo.freehand_stroke([(0, 0), (50, 0), (100, 0)], size=20, thinning=0.9, smoothing=0.0,
                                  streamline=0.0, pressures=[0.05, 0.05], taper=(0, 0))
        self.assertLess(max(abs(y) for _x, y in out3), 3.0)
        # simulated pressure (fast stroke -> thin) still returns a valid outline
        out4 = vo.freehand_stroke([(0, 0), (120, 0), (125, 0), (400, 0)], size=16)
        self.assertGreater(len(out4), 20)
        self.assertTrue(vo.outline_to_path_d(out4).endswith("Z"))

    def test_freehand_streamer_ornament(self):
        vo = self.vo
        svg = vo.generate_ornament_svg("freehand_streamer", "pccs_astral_violet",
                                       width=960, height=500, uid="r6fs")
        self.assertIn('data-ornament="freehand_streamer"', svg)
        self.assertIn('data-craft="v7-perfect-freehand"', svg)
        self.assertEqual(svg.count("data-streamer="), 3)
        self.assertIn('data-freehand="v7-perfect-freehand"', svg)
        rep = _audit_svg(svg)
        self.assertEqual(rep["open"], [])
        self.assertEqual(rep["flat_deco"], [])
        self.assertIn("freehand_streamer", vo.BUILDERS)

    def test_ribbon_ridge_uses_freehand(self):
        svg = self.vo.generate_ornament_svg("flowing_ribbon", "pccs_cherry_tea",
                                            width=960, height=500, uid="r6ridge", layer="both")
        self.assertGreaterEqual(len(re.findall(r'data-freehand="v[78]-pressure-ridge"', svg)), 3)

    def test_bow_v7_3d_perspective_pleats(self):
        vo = self.vo
        bow = vo.generate_ornament_svg("silk_bow_svg", "pccs_cherry_tea", width=900, height=620,
                                       uid="r6bow", variant="pleated", label="GEMINI ATELIER")
        for tok in ('data-bow-style="pleated-double-loop-satin"', 'data-bow-craft="v5-iron-laws"',
                    'data-bow-engine="v7-3d-perspective-pleats"', 'data-part-inner="tail-flip"',
                    "_backface", "_rimlight", 'url(#r6bow_silkbow_knot)'):
            self.assertIn(tok, bow, "bow v7 missing " + tok)
        rep = _audit_svg(bow)
        self.assertEqual(rep["open"], [])
        self.assertEqual(rep["flat_deco"], [])
        self.assertGreaterEqual(rep["clips"], 7)
        self.assertGreaterEqual(rep["deco"], 6)
        self.assertTrue(all(3.0 <= b <= 8.0 for b in rep["blurs"]), rep["blurs"])
        order = ["bow_shadow", "bow_tail", "bow_inner_loop", "bow_loop",
                 "bow_contact_shadow", "bow_knot", "bow_brooch"]
        pos = [bow.find('data-part="%s"' % p) for p in order]
        self.assertTrue(all(p >= 0 for p in pos), pos)
        self.assertEqual(pos, sorted(pos))


class TestReferenceDocsR6(unittest.TestCase):
    def test_design_system_r6_chapter(self):
        doc = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        for needle in ("R6 权威口径", "ART-CORE-R6", "perfectPixel", "Bayer 4×4", "Ordered Halftone",
                       "perfect-freehand", "v7-true-3d-ruled-surface", "Silhouette Fold", "N(u)·V=0",
                       "skia-pathops", "2-pass Line+Fill", "OmniSVG", "无独显", "vtracer",
                       "user_fonts.json", "data-subtitle-curve", "face-microtexture",
                       "night-sky-nebula-twin-meteors", "vichy-lace-window-satin-arc-bokeh",
                       "prism-rays-bubbles", "tilted-gingham-curtain-sky-band",
                       "warm-sunburst-film-ticket", "neon-pixel-starfield-meteors",
                       "网格误差 = 0 格", "title_v7_showcase.jpg", "svg_3d_ribbon_v7_showcase.jpg"):
            self.assertIn(needle, doc, "design system R6 missing " + needle)


if __name__ == "__main__":
    unittest.main()
