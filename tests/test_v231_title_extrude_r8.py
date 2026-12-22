#!/usr/bin/env python3
"""Artboard V2.3.1 TITLE-EXTRUDE-R8 verification suite.

Upstream ART-CORE-R7: title_v8_showcase.jpg showed the default `smooth` 3D
extrusion looking flat (only the top face and bottom base were visible; the
thickness between them was swallowed / unshaded). Two root bugs in
scripts/title_forge.py are locked down here:

  Bug 1 (thickness swallowed by the foreground outline):
    `_smooth_extrusion_solid` swept the RAW glyph union while the outline
    layer strokes the same silhouette by 2*rl, so whenever ex/ey <= rl the
    entire 3D wall hid behind the outline (`chrome_sport` visible thickness
    fell to ~10%). R8 first expands the base by the outline half-width
    (`_pathops_union_stroke(base, 2.0*rl)` -> `outer_base`) and sweeps that,
    giving `smooth` the exact same visible (ex, ey) wall volume as `stepped`.

  Bug 2 (flat, wrongly-anchored gradient):
    the wall gradient ran from (cx, cy) to (cx+ex, cy+ey) around the word
    centre, clamping the top half to one colour and the bottom half to
    another with no outer contour. R8 spans the gradient across the full word
    height, adds a deep far-side bevel band (solid minus outer_base shifted
    0.52*(ex,ey)) and a thin deep outline rim clipped inside the solid.

Core hard assertion (pixel-level, renderer-truthful):
  for all 5 vector styles, the exposed 3D thickness pixel area outside the
  foreground outline in `smooth` mode must be 85%-115% of `stepped` mode,
  measured by hiding only the extrude layers in headless Chromium and
  diffing the rendered pixels; `chrome_sport` and `sticker_script` must show
  a large, non-zero thickness area (the R7 defect measured 2,752 px / 15,569
  px at 2x against 27,906 / 37,668 stepped = 9.9% / 41.3%).
"""
from __future__ import annotations

import glob
import io
import os
import random
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

W, H = 1040, 470
TITLE_CASES = [
    ("sticker_script", "pccs_cherry_tea", "樱桃茶会", "CHERRY TEA PARTY"),
    ("bubble_candy", "pccs_peach_mint", "星杖魔法", "STAR RUSH · MAGIC WAND"),
    ("block_checker", "pccs_cherry_tea", "双星夜航", "TWIN ORBIT · NIGHT VOYAGE"),
    ("chrome_sport", "pccs_sky_ribbon", "晴空结绳", "SKY RIBBON · AIRY BLUE"),
    ("retro_extrude", "retro_america", "花间来信", "SLOW BLOOM · AUTUMN MAIL"),
]
# R8 extrusion offsets (em) required by the TITLE-EXTRUDE-R8 dispatch.
EXPECT_EXY = {
    "sticker_script": (0.028, 0.068),
    "bubble_candy": (0.044, 0.076),
    "block_checker": (0.048, 0.066),
    "chrome_sport": (0.032, 0.054),
    "retro_extrude": (0.064, 0.148),
}
_CACHE: dict = {}
_MEASURE_CACHE: dict = {}


def _title(style: str, mode: str = "smooth"):
    key = (style, mode)
    if key not in _CACHE:
        import title_forge as tf
        case = next(c for c in TITLE_CASES if c[0] == style)
        svg, meta = tf.generate_title_art(
            text=case[2], subtitle=case[3], style=style, theme=case[1], mode="material",
            width=W, height=H, uid=f"r8_{style}_{mode}", seed=7, extrude_mode=mode)
        _CACHE[key] = (svg, meta)
    return _CACHE[key]


def _layout(style: str):
    """Reconstruct the exact (items, fs, bounds) used by generate_title_art."""
    import title_forge as tf
    _title(style, "smooth")          # warm the font / glyph caches first
    case = next(c for c in TITLE_CASES if c[0] == style)
    rng = random.Random(7)
    handles = tf._style_handles(style, tf.DEFAULT_FONT_FAMILY, "", "")
    items, missing, fs, bounds = tf._layout_title(case[2], style, W, H, rng, handles, emblem=True)
    assert not missing, (style, missing)
    p = tf._style_palette(case[1])
    return tf, items, fs, bounds, p


def _chrome_path() -> str:
    for cand in (os.environ.get("R8_CHROME", ""),
                 r"C:/Users/Administrator/AppData/Local/ms-playwright/chromium-1255/chrome-win64/chrome.exe"):
        if cand and Path(cand).exists():
            return cand
    hits = glob.glob(os.path.expanduser(
        r"~/AppData/Local/ms-playwright/chromium-*/chrome-win64/chrome.exe"))
    if hits:
        return sorted(hits)[-1]
    raise FileNotFoundError("headless Chromium (playwright) not found")


def _audit_open_strokes(svg: str) -> list:
    root = ET.fromstring(svg)
    rep = []

    def tag(el):
        return el.tag.split("}")[-1]

    def walk(el, hidden=False):
        t = tag(el)
        if t in ("defs", "clipPath", "mask", "filter"):
            hidden = True
        if not hidden:
            stroke = el.get("stroke") or ""
            if t == "path":
                d = (el.get("d") or "").strip()
                if stroke and stroke != "none" and d and not d.rstrip().lower().endswith("z"):
                    rep.append(d[:48])
            if t in ("line", "polyline"):
                rep.append(t)
        for c in list(el):
            walk(c, hidden)

    walk(root)
    return rep


class TestExtrudeConfigGeometry(unittest.TestCase):
    """Bug 1 geometry: outline-matched expansion + shared (ex, ey) volume."""

    def test_cfg_offsets_match_r8_spec(self):
        import title_forge as tf
        for style, (ex_em, ey_em) in EXPECT_EXY.items():
            with self.subTest(style=style):
                case = next(c for c in TITLE_CASES if c[0] == style)
                p = tf._style_palette(case[1])
                cfg = tf._v4_cfg(style, p, 200.0)
                self.assertAlmostEqual(cfg["ex"] / 200.0, ex_em, places=4)
                self.assertAlmostEqual(cfg["ey"] / 200.0, ey_em, places=4)
                # visible wall must not be smaller than the outline half-width
                self.assertGreaterEqual(cfg["ex"], cfg["rl"], style)
                self.assertGreater(cfg["ey"], cfg["rl"], style)

    def test_outline_matched_expansion_restores_sweep_volume(self):
        import pathops
        for style in EXPECT_EXY:
            with self.subTest(style=style):
                tf, items, fs, _bounds, p = _layout(style)
                cfg = tf._v4_cfg(style, p, fs)
                ex, ey, rl, steps = cfg["ex"], cfg["ey"], cfg["rl"], cfg["steps"]
                full = tf._smooth_extrusion_solid(items, ex, ey, fs, rl=rl)
                legacy = tf._smooth_extrusion_solid(items, ex, ey, fs, rl=0.0)
                self.assertIsNotNone(full)
                self.assertIsNotNone(legacy)
                outer = full["outer_path"]
                vis_full = float(full["path"].area) - float(
                    pathops.op(full["path"], outer, pathops.PathOp.INTERSECTION).area)
                # legacy behaviour: sweep of the un-expanded base, outline eats rl
                legacy_vis = float(legacy["path"].area) - float(
                    pathops.op(legacy["path"], outer, pathops.PathOp.INTERSECTION).area)
                # stepped reference: union of translated stroked silhouettes
                copies = []
                for s in range(steps, 0, -1):
                    t = s / float(steps)
                    q = pathops.Path()
                    outer.draw(q.getPen())
                    copies.append(q.transform(1.0, 0.0, 0.0, 1.0, ex * t, ey * t))
                su = pathops.Path()
                pathops.union(copies, su.getPen())
                stepped_vis = float(su.area) - float(
                    pathops.op(su, outer, pathops.PathOp.INTERSECTION).area)
                # R8 smooth == stepped within 2% on vector area, all 5 styles
                ratio = vis_full / stepped_vis
                self.assertGreaterEqual(ratio, 0.98, f"{style}: {ratio:.3f}")
                self.assertLessEqual(ratio, 1.02, f"{style}: {ratio:.3f}")
                # legacy sweep visually loses thickness vs the fixed one
                self.assertLess(legacy_vis, vis_full * 0.85, style)
                if style == "chrome_sport":
                    # the exact R7 defect: old ex=0.020em / ey=0.028em with
                    # rl=0.028em -> the outline swallowed ~96% of the wall.
                    r7 = tf._smooth_extrusion_solid(items, 0.020 * fs, 0.028 * fs, fs, rl=0.0)
                    r7_vis = float(r7["path"].area) - float(
                        pathops.op(r7["path"], outer, pathops.PathOp.INTERSECTION).area)
                    self.assertLess(r7_vis, vis_full * 0.10, style)
                # far-side bevel band exists and is a real subset band
                self.assertTrue(full.get("far_d"))
                self.assertGreater(full["far_area"], 0.0)
                self.assertLess(full["far_area"], float(full["path"].area))

    def test_font_size_sanity(self):
        for style in EXPECT_EXY:
            svg, meta = _title(style, "smooth")
            self.assertEqual(meta["missing"], [])
            self.assertGreater(meta["font_size"], 100.0)
            self.assertEqual(meta["extrude_mode"], "smooth")


class TestSmoothExtrudeStructure(unittest.TestCase):
    """SVG structure: one solid path, full-height gradients, far bevel, rim."""

    def test_single_solid_path_and_rim_clip(self):
        for style in EXPECT_EXY:
            with self.subTest(style=style):
                svg, meta = _title(style, "smooth")
                self.assertEqual(meta["extrude_mode"], "smooth")
                self.assertEqual(_audit_open_strokes(svg), [])
                ET.fromstring(svg)  # well-formed XML
                start = svg.find('data-layer="extrude" data-extrude-mode="smooth"')
                self.assertGreater(start, 0, style)
                layer = svg[start:]
                layer = layer[:layer.find("</g>")]
                self.assertEqual(layer.count("<path"), 1, style)
                self.assertIn('data-extrude-solid="single-path"', layer)
                self.assertIn('data-extrude-rim="inner"', layer)
                self.assertIn('stroke-linejoin="round"', layer)
                rim_w = float(re.search(r'data-extrude-rim-width="([0-9.]+)"', layer).group(1))
                fs = meta["font_size"]
                self.assertAlmostEqual(rim_w, max(1.8, fs * 0.014), delta=0.02)
                # rim stroke colour = theme outline line colour
                self.assertRegex(layer, r'stroke="#[0-9A-Fa-f]{6}"')
                # the rim is clipped inside the solid silhouette
                clip_id = re.search(r'clip-path="url\(#([^)]+)\)"', layer).group(1)
                self.assertTrue(clip_id.endswith("_extrude_solid_clip"))
                clip_defs = re.search(
                    rf'<clipPath id="{re.escape(clip_id)}"><path d="([^"]+)"/></clipPath>', svg)
                self.assertIsNotNone(clip_defs, "solid clipPath missing")
                solid_d = re.search(r'<path d="([^"]+)"[^>]*data-extrude-solid="single-path"', layer).group(1)
                self.assertEqual(clip_defs.group(1), solid_d, "clip silhouette must equal the solid")
                # R8 hull: solid already carries the rl expansion; sticker adds rw
                self.assertIn('data-sticker="smooth-one-path"', svg)
                hull = re.search(r'<path d="([^"]+)" fill="#FFFFFF" data-silhouette="sweep-union" '
                                 r'data-sticker="smooth-one-path"', svg)
                self.assertIsNotNone(hull)
                self.assertNotEqual(hull.group(1), solid_d)
                # sweep metrics kept for R7 compatibility
                self.assertGreaterEqual(int(re.search(r'data-wall-quads="(\d+)"', layer).group(1)), 100)
                self.assertGreater(int(re.search(r'data-flat-rings="(\d+)"', layer).group(1)), 5)
                self.assertGreater(float(re.search(r'data-extrude-area="([0-9.]+)"', layer).group(1)), 0.0)
                self.assertIn('data-extrude-outline-rl=', layer)
                self.assertIn('data-extrude-sweep-samples=', layer)

    def test_wall_gradient_spans_full_word_height(self):
        for style in EXPECT_EXY:
            with self.subTest(style=style):
                svg, meta = _title(style, "smooth")
                fs = meta["font_size"]
                m = re.search(
                    r'<linearGradient id="[^"]+_extrude_smooth" gradientUnits="userSpaceOnUse" '
                    r'x1="([0-9.\-]+)" y1="([0-9.\-]+)" x2="([0-9.\-]+)" y2="([0-9.\-]+)">(.*?)</linearGradient>',
                    svg, re.S)
                self.assertIsNotNone(m, f"{style}: smooth wall gradient missing")
                x1, y1, x2, y2 = (float(m.group(i)) for i in range(1, 5))
                # vertical gradient covering the whole word height (R7 bug: span
                # was only (ex, ey) ~ 5-10 px around the centre)
                self.assertAlmostEqual(x1, x2, delta=0.01)
                self.assertGreater(y2 - y1, fs * 0.8, f"{style}: gradient span too short")
                stops = re.findall(r'<stop offset="([0-9.]+)" stop-color="(#[0-9A-Fa-f]{6})"', m.group(5))
                self.assertGreaterEqual(len(stops), 4)
                self.assertNotEqual(stops[0][1], stops[-1][1], "wall gradient must ramp colour")
                # R9 replaced hard 2-step far_d bevel with 20+ continuous clipped depth slices
                self.assertIn('data-extrude-shading="continuous-cielab-ramp"', svg)
                self.assertIn("_ext_clip", svg)

    def test_stepped_mode_keeps_classic_stack_with_new_volume(self):
        import title_forge as tf
        for style in EXPECT_EXY:
            with self.subTest(style=style):
                svg, meta = _title(style, "stepped")
                self.assertEqual(meta["extrude_mode"], "stepped")
                self.assertIn('data-extrude-engine="multi-offset"', svg)
                self.assertNotIn('data-extrude-solid="single-path"', svg)
                case = next(c for c in TITLE_CASES if c[0] == style)
                p = tf._style_palette(case[1])
                fs = meta["font_size"]
                cfg = tf._v4_cfg(style, p, fs)
                start = svg.find('data-layer="extrude" data-extrude-mode="stepped"')
                layer = svg[start:]
                layer = layer[:layer.find("</g>")]
                steps = int(re.search(r'data-extrude-steps="(\d+)"', layer).group(1))
                self.assertEqual(steps, cfg["steps"])
                self.assertGreaterEqual(layer.count("<path"), 5)
                offsets = [(float(a), float(b)) for a, b in
                           re.findall(r'transform="translate\(([0-9.\-]+),([0-9.\-]+)\)"', layer)]
                self.assertGreaterEqual(len(offsets), steps)
                far = max(offsets, key=lambda v: v[1])
                self.assertAlmostEqual(far[0], cfg["ex"], delta=0.05)
                self.assertAlmostEqual(far[1], cfg["ey"], delta=0.05)

    def test_r7_invariants_untouched(self):
        src = (ROOT / "scripts" / "title_forge.py").read_text(encoding="utf-8")
        self.assertNotIn("def _bg_mask_radial", src)
        self.assertNotIn("_bg_mask_radial(", src)
        for style in EXPECT_EXY:
            with self.subTest(style=style):
                svg, meta = _title(style, "smooth")
                self.assertEqual(meta["missing"], [])
                self.assertIn('data-bg-solid="true"', svg)
                self.assertNotIn("<mask", svg)
                self.assertIn('data-layer="fill"', svg)
                self.assertIn('data-layer="highlight"', svg)
                self.assertIn('data-layer="face-microtexture"', svg)
                self.assertIn('data-layer="outline"', svg)


class TestVisibleExtrudePixelParity(unittest.TestCase):
    """Core R8 hard gate: pixel-level exposed thickness area smooth vs stepped.

    Method: render at 2x device scale in headless Chromium on the theme bg;
    screenshot once fully, then hide ONLY `data-layer="extrude"` and
    `data-layer="extrude-depth"` via DOM style and screenshot again. Pixels
    whose RGB changed (max channel delta > 8) are the 3D thickness actually
    visible outside the foreground outline/face stack.
    """

    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True, executable_path=_chrome_path())

    @classmethod
    def tearDownClass(cls):
        try:
            cls.browser.close()
        finally:
            cls.pw.stop()

    @classmethod
    def _measure(cls, style: str, mode: str) -> dict:
        key = (style, mode)
        if key in _MEASURE_CACHE:
            return _MEASURE_CACHE[key]
        import numpy as np
        from PIL import Image
        import title_forge as tf
        svg, _meta = _title(style, mode)
        case = next(c for c in TITLE_CASES if c[0] == style)
        bg = tf._style_palette(case[1]).get("bg", "#FFFFFF")
        page = cls.browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
        page.set_content(
            f'<!doctype html><html><head><meta charset="utf-8"><style>'
            f'html,body{{margin:0;padding:0;background:{bg}}}'
            f'svg{{display:block;width:{W}px;height:{H}px}}</style></head>'
            f'<body>{svg}</body></html>', wait_until="load")
        page.wait_for_timeout(140)
        full = page.screenshot()
        hidden = page.evaluate(
            "() => { const els = document.querySelectorAll("
            "'[data-layer=\"extrude\"],[data-layer=\"extrude-depth\"]');"
            "els.forEach(e => { e.style.display = 'none'; }); return els.length; }")
        page.wait_for_timeout(60)
        noext = page.screenshot()
        page.close()
        a = np.asarray(Image.open(io.BytesIO(full)).convert("RGB")).astype(np.int16)
        b = np.asarray(Image.open(io.BytesIO(noext)).convert("RGB")).astype(np.int16)
        mask = np.abs(a - b).max(axis=2) > 8
        res = {"area": int(mask.sum()), "hidden": int(hidden),
               "shape": [int(a.shape[0]), int(a.shape[1])]}
        _MEASURE_CACHE[key] = res
        return res

    def test_all_five_styles_smooth_thickness_within_85_115_of_stepped(self):
        for style in EXPECT_EXY:
            with self.subTest(style=style):
                m_sm = self._measure(style, "smooth")
                m_st = self._measure(style, "stepped")
                self.assertIn(m_sm["hidden"], (1, 2), "smooth must expose unified extrude layer")
                self.assertEqual(m_st["hidden"], 1)
                self.assertGreater(m_st["area"], 0)
                ratio = m_sm["area"] / float(m_st["area"])
                self.assertGreaterEqual(
                    ratio, 0.85,
                    f"{style}: smooth visible thickness {m_sm['area']}px is only "
                    f"{ratio*100:.1f}% of stepped {m_st['area']}px (< 85%)")
                self.assertLessEqual(
                    ratio, 1.15,
                    f"{style}: smooth visible thickness {m_sm['area']}px is "
                    f"{ratio*100:.1f}% of stepped {m_st['area']}px (> 115%)")

    def test_chrome_sport_and_sticker_script_thickness_not_swallowed(self):
        # R7 defect: chrome_sport measured 2,752 px (9.9% of stepped), sticker
        # 15,569 px (41.3%). After R8 both must show a large exposed wall.
        floors = {"chrome_sport": 30000, "sticker_script": 30000}
        for style, floor in floors.items():
            with self.subTest(style=style):
                m_sm = self._measure(style, "smooth")
                m_st = self._measure(style, "stepped")
                self.assertGreater(m_sm["area"], floor, style)
                self.assertGreater(m_sm["area"], 0.85 * m_st["area"], style)


if __name__ == "__main__":
    unittest.main()
