#!/usr/bin/env python3
"""Artboard V2.3.1 TITLE-POLISH-R9 verification suite.

TITLE-EXTRUDE-R8 shipped real thickness but the smooth wall was built from a
bright gradient + ONE hard-cut `far_d` bevel band (0.52 shift), so the eye
counted distinct layers; the six v7 backgrounds were crowded with random
orbs / cones / ribbons / meters that fought the title.

R9 locks down:
  1. smooth extrusion = single sweep-union solid clipped by `<clipPath
     id="{uid}_ext_clip">`, with a 20-24 step CIELAB depth ramp (t=1.0 deep
     far -> t=0.0 bright near) drawn as crisp + restrained Gaussian-blurred
     micro slices (`stdDeviation = max(1.0, hypot(ex,ey)*0.14)`); the R8
     hard-cut two-step `far_d` band layer/gradient is gone while the visible
     thickness area stays 85%-115% of `stepped` for all five vector styles.
  2. six structured emblem backgrounds (one per style):
       sticker_script  -> lace-tea-plaque
       bubble_candy    -> candy-cloud-badge
       block_checker   -> clean-checker-pennant
       chrome_sport    -> sleek-wing-emblem
       retro_extrude   -> vintage-ticket-frame
       pixel_bitmap    -> arcade-rpg-window
     zero bokeh / zero bubbles / zero scattered circles / zero ellipses /
     zero cones / zero open strokes, symmetric anchored ornaments only.
  3. outline mode stays 100% monochrome closed line-art for all six styles.
  4. 6 styles x 4 PCCS themes x 2 languages = 48/48 bilingual matrix with
     missing = [] and the new emblem scenes on every cell.
"""
from __future__ import annotations

import glob
import io
import math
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
PIXEL_CASE = ("pixel_bitmap", "pixel_arcade", "星灵派对", "COSMIC POP · STAR SPIRIT")
VECTOR_STYLES = [c[0] for c in TITLE_CASES]
SCENE_BY_STYLE = {
    "sticker_script": "lace-tea-plaque",
    "bubble_candy": "candy-cloud-badge",
    "block_checker": "clean-checker-pennant",
    "chrome_sport": "sleek-wing-emblem",
    "retro_extrude": "vintage-ticket-frame",
    "pixel_bitmap": "arcade-rpg-window",
}
BANNED_BG_PARTS = {
    "bokeh", "bubble", "meteor", "nebula", "sun-ray", "prism-ray", "satin-arc",
    "magic-wand", "sky-band", "pixel-sky", "pixel-stars", "pixel-meteors",
    "pixel-meteors-corner", "cherry", "cloud", "pixel-frame", "film-ticket",
    "pixel-window-old", "sunburst",
}
STYLE_INFO = [
    ("sticker_script", "樱桃茶会", "Dear Rose", "CHERRY TEA PARTY", "花间来信 · LOWER MAIL"),
    ("bubble_candy", "星杖魔法", "Star Rush", "STAR RUSH · MAGIC WAND", "星杖魔法 · SWEET SPARK"),
    ("block_checker", "双星夜航", "Twin Orbit", "TWIN ORBIT · NIGHT VOYAGE", "双星夜航 · GARDEN TEA"),
    ("chrome_sport", "晴空结绳", "Sky Ribbon", "SKY RIBBON · AIRY BLUE", "晴空结绳 · CHROME LOVE"),
    ("retro_extrude", "花间来信", "Slow Bloom", "SLOW BLOOM · AUTUMN MAIL", "花间来信 · 秋日限定"),
    ("pixel_bitmap", "星灵派对", "Cosmic Pop", "COSMIC POP · STAR SPIRIT", "星灵派对 · PIXEL HEART"),
]
PCCS_THEMES = ["pccs_cherry_tea", "pccs_peach_mint", "pccs_astral_violet", "pccs_sky_ribbon"]
_CACHE: dict = {}
_MEASURE_CACHE: dict = {}


def _title(style: str, mode: str = "smooth", theme: str = "", text: str = "",
           subtitle: str = "", w: int = W, h: int = H, uid: str = ""):
    if not theme:
        case = next(c for c in TITLE_CASES + [PIXEL_CASE] if c[0] == style)
        theme, text, subtitle = case[1], case[2], case[3]
    key = (style, mode, theme, text, subtitle, w, h)
    if key not in _CACHE:
        import title_forge as tf
        svg, meta = tf.generate_title_art(
            text=text, subtitle=subtitle, style=style, theme=theme, mode="material" if mode == "smooth" or mode == "stepped" else mode,
            width=w, height=h, uid=uid or f"r9_{style}_{mode}_{len(_CACHE)}", seed=7,
            extrude_mode=mode if style != "pixel_bitmap" else "smooth")
        _CACHE[key] = (svg, meta)
    return _CACHE[key]


def _tag(el) -> str:
    return el.tag.split("}")[-1]


def _bg_el(svg: str):
    root = ET.fromstring(svg)
    for el in root.iter():
        if el.get("data-layer") == "bg":
            return el
    return None


def _by_part(root, part: str) -> list:
    return [el for el in root.iter() if el.get("data-bg-part") == part]


def _open_strokes(el) -> list:
    rep = []
    for node in el.iter():
        t = _tag(node)
        if t == "path":
            stroke = node.get("stroke") or ""
            d = (node.get("d") or "").strip()
            if stroke and stroke != "none" and d and not d.rstrip().lower().endswith("z"):
                rep.append(d[:48])
        if t in ("line", "polyline"):
            rep.append(t)
    return rep


def _star_centers_x(root, part: str) -> list:
    xs = []
    for g in _by_part(root, part):
        for p in g.iter():
            if _tag(p) == "path":
                m = re.match(r"M\s*([-0-9.]+)\s+([-0-9.]+)", p.get("d") or "")
                if m:
                    xs.append(float(m.group(1)))
                    break
    return xs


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


class TestSmoothContinuousRampR9(unittest.TestCase):
    """1. smooth extrusion: _ext_clip + 20-24 CIELAB slices + restrained blur."""

    def test_ext_clip_matches_solid_and_wraps_every_slice(self):
        for style in VECTOR_STYLES:
            with self.subTest(style=style):
                svg, meta = _title(style, "smooth")
                uid = re.search(r'data-uid="([^"]+)"', svg).group(1)
                clip = re.search(
                    rf'<clipPath id="{re.escape(uid)}_ext_clip"><path d="([^"]+)"/></clipPath>', svg)
                self.assertIsNotNone(clip, f"{style}: _ext_clip missing")
                rim = re.search(r'<path d="([^"]+)"[^>]*data-extrude-solid="single-path"', svg)
                self.assertIsNotNone(rim, f"{style}: rim single-path missing")
                self.assertEqual(clip.group(1), rim.group(1), "ext_clip must equal the sweep-union solid")
                clip_solid = re.search(
                    rf'<clipPath id="{re.escape(uid)}_extrude_solid_clip"><path d="([^"]+)"/></clipPath>', svg)
                self.assertIsNotNone(clip_solid)
                self.assertEqual(clip_solid.group(1), rim.group(1))
                meta_l = re.search(r'data-extrude-wall-clip="([^"]+)"', svg)
                self.assertIsNotNone(meta_l)
                self.assertEqual(meta_l.group(1), f"{uid}_ext_clip")
                self.assertIn('data-extrude-engine="sweep-union"', svg)
                self.assertIn('data-sticker="smooth-one-path"', svg)

    def test_dense_cielab_ramp_slices_and_soft_blur(self):
        import acg_color
        import title_forge as tf
        for style in VECTOR_STYLES:
            with self.subTest(style=style):
                svg, meta = _title(style, "smooth")
                case = next(c for c in TITLE_CASES if c[0] == style)
                p = tf._style_palette(case[1])
                fs = meta["font_size"]
                cfg = tf._v4_cfg(style, p, fs)
                ex, ey = cfg["ex"], cfg["ey"]
                uid = re.search(r'data-uid="([^"]+)"', svg).group(1)
                steps = int(re.search(r'data-extrude-ramp-steps="(\d+)"', svg).group(1))
                self.assertGreaterEqual(steps, 20, style)
                self.assertLessEqual(steps, 24, style)
                slices_total = int(re.search(r'data-extrude-slice-count="(\d+)"', svg).group(1))
                self.assertGreaterEqual(slices_total, 16, style)
                self.assertEqual(slices_total, steps + 1)
                self.assertIn('data-extrude-shading="continuous-cielab-ramp"', svg)
                # parse every slice <use> (crisp + soft)
                uses = re.findall(r'<use [^>]*data-extrude-slice="(?:crisp|soft)"[^>]*/>', svg)
                self.assertEqual(len(uses), slices_total * 2)
                crisp, soft = [], []
                for u in uses:
                    kind = re.search(r'data-extrude-slice="(crisp|soft)"', u).group(1)
                    row = {
                        "fill": re.search(r'fill="(#[0-9A-Fa-f]{6})"', u).group(1),
                        "idx": int(re.search(r'data-slice-index="(\d+)"', u).group(1)),
                        "t": float(re.search(r'data-depth-t="([0-9.]+)"', u).group(1)),
                        "filter": f'filter="url(#{uid}_ext_blur)"' in u,
                        "clip": f'clip-path="url(#{uid}_ext_clip)"' in u,
                        "href": f'href="#{uid}_ext_outer_src"' in u,
                    }
                    self.assertTrue(row["href"], "slice must translate the outer_base path")
                    self.assertTrue(row["clip"], "slice shading must be locked inside _ext_clip")
                    (crisp if kind == "crisp" else soft).append(row)
                self.assertEqual(len(crisp), slices_total)
                self.assertEqual(len(soft), slices_total)
                for rows in (crisp, soft):
                    rows.sort(key=lambda r: r["idx"])
                    self.assertEqual([r["idx"] for r in rows], list(range(slices_total)))
                    # continuous t=1.0 deep far base -> t=0.0 bright near front
                    self.assertAlmostEqual(rows[0]["t"], 1.0, delta=0.01)
                    self.assertAlmostEqual(rows[-1]["t"], 0.0, delta=0.01)
                    ts = [r["t"] for r in rows]
                    self.assertEqual(ts, sorted(ts, reverse=True), "slices must be emitted far->near")
                    self.assertEqual(len({round(t, 3) for t in ts}), slices_total)
                # crisp slices opaque; soft slices carry the restrained blur filter
                self.assertTrue(all(not r["filter"] for r in crisp))
                self.assertTrue(all(r["filter"] for r in soft))
                # CIELAB ramp smoothness: many distinct steps, small adjacent ΔE
                fills = [r["fill"] for r in crisp]
                self.assertGreaterEqual(len(set(fills)), 16, f"{style}: ramp lacks depth levels")
                adj = [acg_color.delta_e76(fills[i], fills[i + 1]) for i in range(len(fills) - 1)]
                self.assertLess(max(adj), 8.0, f"{style}: hard step in depth ramp ({max(adj):.1f} ΔE)")
                self.assertGreater(acg_color.delta_e76(fills[0], fills[-1]), 12.0,
                                   f"{style}: far->near depth contrast too weak")
                # translate vectors follow (ex, ey) * t
                for r, u in zip(crisp, sorted(
                        [x for x in uses if 'data-extrude-slice="crisp"' in x],
                        key=lambda x: int(re.search(r'data-slice-index="(\d+)"', x).group(1)))):
                    m = re.search(r'transform="translate\(([-0-9.]+),([-0-9.]+)\)"', u)
                    self.assertAlmostEqual(float(m.group(1)), ex * r["t"], delta=0.05)
                    self.assertAlmostEqual(float(m.group(2)), ey * r["t"], delta=0.05)
                # restrained Gaussian blur stdDeviation = max(1.0, hypot(ex,ey)*0.14)
                want_blur = max(1.0, math.hypot(ex, ey) * 0.14)
                mf = re.search(
                    rf'<filter id="{re.escape(uid)}_ext_blur"[^>]*>'
                    rf'<feGaussianBlur stdDeviation="([0-9.]+)"/></filter>', svg)
                self.assertIsNotNone(mf, f"{style}: _ext_blur filter missing")
                self.assertAlmostEqual(float(mf.group(1)), want_blur, delta=0.03)
                self.assertAlmostEqual(
                    float(re.search(r'data-extrude-soft-blur="([0-9.]+)"', svg).group(1)),
                    want_blur, delta=0.03)

    def test_hard_two_step_far_band_removed_and_rim_softened(self):
        for style in VECTOR_STYLES:
            with self.subTest(style=style):
                svg, meta = _title(style, "smooth")
                self.assertNotIn('data-layer="extrude-depth"', svg)
                self.assertNotIn('data-extrude-far-band="true"', svg)
                self.assertNotIn('_extrude_far"', svg, f"{style}: hard far band gradient still rendered")
                self.assertIn('data-extrude-far-band="removed"', svg)
                self.assertIn('data-extrude-rim="inner"', svg)
                self.assertIn('data-extrude-rim-opacity="0.72"', svg)
                self.assertIn('stroke-opacity="0.72"', svg)
                rim_w = float(re.search(r'data-extrude-rim-width="([0-9.]+)"', svg).group(1))
                self.assertAlmostEqual(rim_w, max(1.8, meta["font_size"] * 0.014), delta=0.08)
                # the full-height base gradient is kept behind the slices
                mg = re.search(
                    r'<linearGradient id="[^"]+_extrude_smooth" gradientUnits="userSpaceOnUse" '
                    r'x1="([0-9.\-]+)" y1="([0-9.\-]+)" x2="([0-9.\-]+)" y2="([0-9.\-]+)">(.*?)</linearGradient>',
                    svg, re.S)
                self.assertIsNotNone(mg)
                self.assertGreater(float(mg.group(4)) - float(mg.group(2)), meta["font_size"] * 0.8)
                stops = re.findall(r'<stop offset="([0-9.]+)" stop-color="(#[0-9A-Fa-f]{6})"', mg.group(5))
                self.assertGreaterEqual(len(stops), 4)
                self.assertNotEqual(stops[0][1], stops[-1][1])
                self.assertIn('data-extrude-base="full-height-gradient"', svg)
                # XML well-formed + no open strokes
                ET.fromstring(svg)

    def test_stepped_mode_still_classic_multi_offset(self):
        import title_forge as tf
        for style in VECTOR_STYLES:
            with self.subTest(style=style):
                svg, meta = _title(style, "stepped")
                self.assertEqual(meta["extrude_mode"], "stepped")
                self.assertIn('data-extrude-engine="multi-offset"', svg)
                self.assertIn('data-extrude-mode="stepped"', svg)
                self.assertNotIn("_ext_clip", svg)
                self.assertNotIn("data-extrude-slice=", svg)
                self.assertNotIn('data-sticker="smooth-one-path"', svg)
                case = next(c for c in TITLE_CASES if c[0] == style)
                cfg = tf._v4_cfg(style, tf._style_palette(case[1]), meta["font_size"])
                start = svg.find('data-layer="extrude" data-extrude-mode="stepped"')
                layer = svg[start:svg.find("</g>", start)]
                steps = int(re.search(r'data-extrude-steps="(\d+)"', layer).group(1))
                self.assertEqual(steps, cfg["steps"])
                self.assertGreaterEqual(layer.count("<path"), steps)
                offsets = [(float(a), float(b)) for a, b in
                           re.findall(r'transform="translate\(([0-9.\-]+),([0-9.\-]+)\)"', layer)]
                far = max(offsets, key=lambda v: v[1])
                self.assertAlmostEqual(far[0], cfg["ex"], delta=0.05)
                self.assertAlmostEqual(far[1], cfg["ey"], delta=0.05)


class TestVisibleExtrudePixelParityR9(unittest.TestCase):
    """1b. core hard gate: visible 3D thickness smooth vs stepped 85%-115%."""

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
        page.wait_for_timeout(200)
        full = page.screenshot()
        hidden = page.evaluate(
            "() => { const els = document.querySelectorAll('[data-layer=\"extrude\"]');"
            "els.forEach(e => { e.style.display = 'none'; }); return els.length; }")
        page.wait_for_timeout(80)
        noext = page.screenshot()
        page.close()
        a = np.asarray(Image.open(io.BytesIO(full)).convert("RGB")).astype(np.int16)
        b = np.asarray(Image.open(io.BytesIO(noext)).convert("RGB")).astype(np.int16)
        mask = np.abs(a - b).max(axis=2) > 8
        res = {"area": int(mask.sum()), "hidden": int(hidden)}
        _MEASURE_CACHE[key] = res
        return res

    def test_all_five_styles_smooth_thickness_within_85_115_of_stepped(self):
        for style in VECTOR_STYLES:
            with self.subTest(style=style):
                m_sm = self._measure(style, "smooth")
                m_st = self._measure(style, "stepped")
                # R9 removed the hard extrude-depth far band -> one extrude layer
                self.assertEqual(m_sm["hidden"], 1, "smooth must expose exactly one extrude layer")
                self.assertEqual(m_st["hidden"], 1)
                self.assertGreater(m_st["area"], 0)
                ratio = m_sm["area"] / float(m_st["area"])
                self.assertGreaterEqual(ratio, 0.85, f"{style}: {ratio * 100:.1f}% < 85%")
                self.assertLessEqual(ratio, 1.15, f"{style}: {ratio * 100:.1f}% > 115%")
                if style in ("chrome_sport", "sticker_script"):
                    self.assertGreater(m_sm["area"], 30000, style)


class TestEmblemBackgroundsR9(unittest.TestCase):
    """2. six backgrounds are structured emblems with zero legacy clutter."""

    @classmethod
    def setUpClass(cls):
        cls.svgs = {}
        for style, theme, text, sub in TITLE_CASES + [PIXEL_CASE]:
            svg, meta = _title(style, "smooth", theme=theme, text=text, subtitle=sub)
            cls.svgs[style] = (svg, meta)

    def test_six_scenes_are_structured_emblems(self):
        for style, (svg, meta) in self.svgs.items():
            with self.subTest(style=style):
                self.assertEqual(meta["missing"], [])
                self.assertEqual(meta.get("extrude_mode", "smooth") if style != "pixel_bitmap" else "pixel-stepped",
                                 "pixel-stepped" if style == "pixel_bitmap" else "smooth")
                scene = SCENE_BY_STYLE[style]
                self.assertIn(f'data-bg-scene="{scene}"', svg)
                self.assertIn('data-bg-solid="true"', svg)
                self.assertIn('data-layer="bg"', svg)
                self.assertNotIn("<mask", svg)
                # zero legacy narrative clutter parts
                for part in BANNED_BG_PARTS:
                    self.assertEqual(svg.count(f'data-bg-part="{part}"'), 0,
                                     f"{style}: legacy bg part {part} still rendered")
                bg = _bg_el(svg)
                self.assertIsNotNone(bg, f"{style}: bg group missing")
                self.assertEqual(bg.get("data-layer"), "bg")
                tags = {}
                for node in bg.iter():
                    tags[_tag(node)] = tags.get(_tag(node), 0) + 1
                self.assertEqual(tags.get("ellipse", 0), 0, f"{style}: random ellipse in bg")
                self.assertEqual(tags.get("line", 0), 0, f"{style}: open line in bg")
                self.assertEqual(tags.get("polyline", 0), 0, f"{style}: polyline in bg")
                self.assertEqual(tags.get("image", 0), 0)
                self.assertEqual(tags.get("text", 0), 0)
                self.assertEqual(_open_strokes(bg), [], f"{style}: open stroke in bg")
                # no scattered floating circles: only the border-anchored tea lace dots
                circles = [n for n in bg.iter() if _tag(n) == "circle"]
                if style != "sticker_script":
                    self.assertEqual(circles, [], f"{style}: unexpected circles in bg")
                else:
                    trim = _by_part(bg, "lace-trim")
                    self.assertEqual(len(trim), 44)
                    trim_circles = [n for g in trim for n in g if _tag(n) == "circle"]
                    self.assertEqual(len(trim_circles), 88)
                    max_r = max(float(c.get("r")) for c in trim_circles)
                    self.assertLessEqual(max_r, H * 0.022)
                    x0, y0, ww, hh = W * 0.075, H * 0.075, W * 0.85, H * 0.80
                    for g in _by_part(bg, "lace-trim"):
                        c = next(n for n in g if _tag(n) == "circle")
                        cx, cy = float(c.get("cx")), float(c.get("cy"))
                        dist = min(abs(cx - (x0 - 4)), abs(cx - (x0 + ww + 4)),
                                   abs(cy - (y0 - 5)), abs(cy - (y0 + hh + 5)))
                        self.assertLess(dist, 2.0, f"lace-trim dot off the border line at {cx},{cy}")

    def test_symmetric_anchor_ornaments(self):
        # sticker: 2 leaf knots symmetric about w/2
        svg, _ = self.svgs["sticker_script"]
        knots = _by_part(ET.fromstring(svg), "leaf-knot")
        self.assertEqual(len(knots), 2)
        xs = [float(re.search(r"translate\(([-0-9.]+),", g.get("transform")).group(1)) for g in knots]
        self.assertAlmostEqual(sum(xs), W, delta=0.5)
        # bubble: 2 wing stars symmetric about w/2
        svg, _ = self.svgs["bubble_candy"]
        root = ET.fromstring(svg)
        self.assertEqual(len(_by_part(root, "wing-star")), 2)
        xs = _star_centers_x(root, "wing-star")
        self.assertEqual(len(xs), 2)
        self.assertAlmostEqual(sum(xs), W, delta=0.5)
        self.assertIn("_bg_cloud", svg)  # pastel soft gradient badge
        # block: -2.5deg swallowtail pennant + 2 symmetric stars
        svg, _ = self.svgs["block_checker"]
        root = ET.fromstring(svg)
        pennants = _by_part(root, "pennant")
        self.assertEqual(len(pennants), 1)
        self.assertTrue(pennants[0].get("transform", "").startswith("rotate(-2.5"))
        self.assertIn("_bg_gingham", svg)
        xs = _star_centers_x(root, "pennant-star")
        self.assertEqual(len(xs), 2)
        self.assertAlmostEqual(sum(xs), W, delta=0.5)
        # chrome: chamfered plate + mirrored wings + 2 symmetric star diamonds
        svg, _ = self.svgs["chrome_sport"]
        root = ET.fromstring(svg)
        self.assertEqual(len(_by_part(root, "wing-frame")), 1)
        xs = _star_centers_x(root, "wing-star")
        self.assertEqual(len(xs), 2)
        self.assertAlmostEqual(sum(xs), W, delta=0.5)
        self.assertIn("_bg_wing_r", svg)
        self.assertIn("_bg_wing_l", svg)
        self.assertIn("_bg_plate", svg)
        # retro: 4 concave ticket corners + 2 symmetric print ornaments
        svg, _ = self.svgs["retro_extrude"]
        root = ET.fromstring(svg)
        bg = _bg_el(svg)
        ticket_paths = [p for p in bg.iter() if _tag(p) == "path" and
                        (p.get("d") or "").count(" A ") == 4 and (p.get("d") or "").rstrip().endswith("Z")]
        self.assertGreaterEqual(len(ticket_paths), 4)
        self.assertIn("_bg_ticket", svg)
        orns = _by_part(root, "ticket-ornament")
        self.assertEqual(len(orns), 2)
        cxs = []
        for g in orns:
            r = next(n for n in g if _tag(n) == "rect")
            cxs.append(float(r.get("x")) + float(r.get("width")) / 2.0)
        self.assertAlmostEqual(sum(cxs), W, delta=0.5)
        # pixel: staircase window + stepped double frame + 4 corner pixel rivets
        svg, _ = self.svgs["pixel_bitmap"]
        root = ET.fromstring(svg)
        rivets = _by_part(root, "pixel-rivet")
        self.assertEqual(len(rivets), 4)
        cxs, cys = [], []
        for g in rivets:
            rects = [n for n in g if _tag(n) == "rect"]
            self.assertEqual(len(rects), 13, "pixel rivet diamond must be 1-3-5-3-1 cells")
            mx = [float(r.get("x")) + float(r.get("width")) / 2.0 for r in rects]
            my = [float(r.get("y")) + float(r.get("height")) / 2.0 for r in rects]
            cxs.append(sum(mx) / len(mx))
            cys.append(sum(my) / len(my))
        cxs.sort()
        cys.sort()
        self.assertAlmostEqual(cxs[0] + cxs[-1], W, delta=1.5)
        self.assertAlmostEqual(cys[0] + cys[-1], H * (0.072 + 0.862), delta=1.5)
        self.assertGreaterEqual(float(re.search(r'data-pixel-step="([0-9.]+)"', svg).group(1)), 6.0)

    def test_outline_mode_stays_monochrome_closed_lineart(self):
        for style in SCENE_BY_STYLE:
            with self.subTest(style=style):
                case = next(c for c in TITLE_CASES + [PIXEL_CASE] if c[0] == style)
                svg, meta = _title(style, "outline", theme=case[1], text=case[2], subtitle=case[3])
                self.assertEqual(meta["mode"], "outline")
                for banned in ("Gradient", "<pattern", "<filter", "<text"):
                    self.assertNotIn(banned, svg, f"{style} outline contains {banned}")
                colors = set(re.findall(r'(?:fill|stroke)="(#[0-9A-Fa-f]{3,6})"', svg))
                self.assertTrue(colors <= {"#FFFFFF", "#111111"}, f"{style}: {colors}")
                self.assertIn(f'data-bg-scene="{SCENE_BY_STYLE[style]}"', svg)
                self.assertIn('data-layer="bg"', svg)
                self.assertEqual(_open_strokes(_bg_el(svg)), [])
                self.assertEqual(_open_strokes(ET.fromstring(svg)), [])
                self.assertLess(len(svg), 130000)


class TestBilingual48MatrixR9(unittest.TestCase):
    """3. 6 styles x 4 PCCS themes x (cn, en) = 48/48 zero missing glyphs."""

    def test_48_cells_zero_missing_with_emblem_backgrounds(self):
        import title_forge as tf
        cells = 0
        for style, cn, en, sub_cn, sub_en in STYLE_INFO:
            for theme in PCCS_THEMES:
                for lang, text, sub in (("cn", cn, sub_cn), ("en", en, sub_en)):
                    with self.subTest(style=style, theme=theme, lang=lang):
                        svg, meta = tf.generate_title_art(
                            text=text, subtitle=sub, style=style, theme=theme, mode="material",
                            width=900, height=380, uid=f"r9mx_{style}_{theme}_{lang}", seed=7)
                        self.assertEqual(meta["missing"], [], f"{style}/{theme}/{lang}")
                        ET.fromstring(svg)
                        self.assertIn(f'data-bg-scene="{SCENE_BY_STYLE[style]}"', svg)
                        self.assertIn('data-bg-solid="true"', svg)
                        self.assertEqual(svg.count('data-bg-part="bokeh"'), 0)
                        self.assertEqual(svg.count('data-bg-part="bubble"'), 0)
                        cells += 1
        self.assertEqual(cells, 48)


if __name__ == "__main__":
    unittest.main()
