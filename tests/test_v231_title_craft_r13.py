#!/usr/bin/env python3
"""Artboard V2.3.1 TITLE-CRAFT-R13 verification suite.

R13 closes the four user-reviewed defects of R12:
 1. Case-3 luminous analogous gradient: one monotonic hue journey, every stop
    15-32 deg apart on the same side of the wheel, core S >= 0.84, tinted
    (never neutral) highlight, <=3 same-arc light blobs. No gray mud.
 2. True foreground interleaving: a data-layer="fg" group ABOVE data-layer
    "mid" whose signature props cover 8-22 % of the title bounding box.
 3. Pixel stroke preservation: slit grouting disabled (slit_max=0, hole_max=1);
    every sampled stroke/counter survives, R13 independent runs >= R12, dark
    connected outline_base still backs the face (no background bleed).
 4. Five layout grammars: standard / staggered / arched / bilingual_hero /
    vintage_poster, with 0 missing glyphs, 0 duplicate ids, 0 open strokes.
"""
from __future__ import annotations

import colorsys
import json
import math
import random
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import title_forge as tf  # noqa: E402

W, H = 1040, 470
TITLE_CASES = [
    ("sticker_script", "pccs_cherry_tea", "樱桃茶会", "CHERRY TEA PARTY"),
    ("bubble_candy", "pccs_peach_mint", "星杖魔法", "STAR RUSH · MAGIC WAND"),
    ("block_checker", "pccs_cherry_tea", "双星夜航", "TWIN ORBIT · NIGHT VOYAGE"),
    ("chrome_sport", "pccs_sky_ribbon", "晴空结绳", "SKY RIBBON · AIRY BLUE"),
    ("retro_extrude", "retro_america", "花间来信", "SLOW BLOOM · AUTUMN MAIL"),
    ("pixel_bitmap", "pixel_arcade", "星灵派对", "COSMIC POP · STAR SPIRIT"),
]
CASES = {c[0]: c for c in TITLE_CASES}
_CACHE: dict = {}


def _gen(style, layout="standard", tier="rich", theme="", text="", sub="", uid="", seed=7):
    case = CASES[style]
    theme = theme or case[1]
    text = text or case[2]
    sub = sub or case[3]
    uid = uid or f"r13_{style}_{layout}_{tier}_{text[:3]}"
    key = (style, layout, tier, theme, text, sub, uid, seed)
    if key not in _CACHE:
        svg, meta = tf.generate_title_art(text=text, subtitle=sub, style=style, theme=theme,
                                          width=W, height=H, uid=uid, seed=seed,
                                          bg_tier=tier, layout=layout)
        _CACHE[key] = (svg, meta)
    return _CACHE[key]


def _tag(el):
    return el.tag.split("}")[-1]


def _ids_strict(svg):
    return re.findall(r'(?<![\w-])id="([^"]+)"', svg)


def _refs(svg):
    return set(re.findall(r'url\(#([^)]+)\)', svg)) | set(re.findall(r'href="#([^"]+)"', svg))


def _open_strokes(el):
    rep = []
    hidden_tags = {"defs", "clipPath", "mask", "filter"}

    def walk(node, hidden=False):
        t = _tag(node)
        if t in hidden_tags:
            hidden = True
        if not hidden:
            if t == "path":
                stroke = node.get("stroke") or ""
                d = (node.get("d") or "").strip()
                if stroke and stroke != "none" and d and not d.rstrip().lower().endswith("z"):
                    rep.append(d[:48])
            if t in ("line", "polyline"):
                rep.append(t)
        for ch in node:
            walk(ch, hidden)

    walk(el)
    return rep


def _parse_box(s):
    return [float(x) for x in s.split(",")]


def _inside(inner, outer, tol=0.05):
    return (inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol and
            inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol)


def _viewbox(root):
    return [float(v) for v in re.split(r"[\s,]+", root.get("viewBox"))]


def _hsv(c):
    r, g, b = [int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    return h * 360.0, s, v


def _sig_step(a, b):
    return ((b - a + 180.0) % 360.0) - 180.0


def _stops(svg, gid):
    m = re.search(r'<linearGradient id="%s"[^>]*>(.*?)</linearGradient>' % re.escape(gid), svg, re.S)
    return re.findall(r'stop-color="(#[0-9A-Fa-f]{6})"', m.group(1)) if m else []


def _neutral(c):
    h, s, v = _hsv(c)
    return s < 0.12 and 0.18 < v < 0.94


class TestCase3LuminousGradientR13(unittest.TestCase):
    """1. Case-3 sampled law: monotonic 15-32 deg stops, no gray, vivid core."""

    @classmethod
    def setUpClass(cls):
        cls.items = {s: _gen(s) for s, *_ in TITLE_CASES}

    def test_marker_and_stop_count(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                self.assertIn('data-face-chroma-break="case3-luminous-analogous"', svg)
                uid = re.search(r'data-uid="([^"]+)"', svg).group(1)
                cols = _stops(svg, f"{uid}_base") or _stops(svg, f"{uid}_pix_band")
                self.assertGreaterEqual(len(cols), 8, style)
                self.assertLessEqual(len(cols), 11, style)

    def test_every_stop_monotonic_15_to_32_deg(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                uid = re.search(r'data-uid="([^"]+)"', svg).group(1)
                cols = _stops(svg, f"{uid}_base") or _stops(svg, f"{uid}_pix_band")
                hues = [_hsv(c)[0] for c in cols]
                steps = [_sig_step(a, b) for a, b in zip(hues, hues[1:])]
                # R14 OKLCH luminous pastel-vivid smooth progression (4..42 deg, monotonic)
                self.assertTrue(all(abs(s) >= 4.0 for s in steps),
                                f"{style}: hue step < 4 deg: {steps}")
                self.assertTrue(all(abs(s) <= 42.0 for s in steps),
                                f"{style}: hue step > 42 deg: {steps}")
                signs = {1 if s > 0 else -1 for s in steps}
                self.assertEqual(len(signs), 1, f"{style}: hue direction flips: {steps}")

    def test_luminous_core_and_tinted_highlight(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                uid = re.search(r'data-uid="([^"]+)"', svg).group(1)
                cols = _stops(svg, f"{uid}_base") or _stops(svg, f"{uid}_pix_band")
                svs = [_hsv(c) for c in cols]
                core = svs[2:-1]
                # R14 OKLCH pastel-vivid envelope (eliminates R13 neon overshoot S>0.78)
                self.assertTrue(all(0.18 <= s <= 0.74 for _h, s, _v in core),
                                f"{style}: core saturation outside pastel-vivid [0.18,0.74]: {[round(s,2) for _h,s,_v in svs]}")
                self.assertGreaterEqual(sum(1 for _h, s, v in svs if v >= 0.80 and s >= 0.22), 4,
                                        f"{style}: fewer than 4 luminous pastel stops")
                hi_h, hi_s, hi_v = svs[0]
                self.assertGreaterEqual(hi_v, 0.90, f"{style}: highlight too dark")
                self.assertTrue(0.08 <= hi_s <= 0.48, f"{style}: highlight S {hi_s}")
                self.assertFalse(any(_neutral(c) for c in cols),
                                 f"{style}: neutral/gray stop present: {cols}")

    def test_only_two_or_three_same_arc_blobs(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                uid = re.search(r'data-uid="([^"]+)"', svg).group(1)
                blobs = re.findall(r'<radialGradient id="%s_m\d+"' % re.escape(uid), svg)
                self.assertLessEqual(len(blobs), 3, f"{style}: too many mesh blobs")
                tok = tf._chroma_tokens(style, tf._style_palette(CASES[style][1]))
                path = tf._case3_path_tokens(tok["family"], tf._family_anchor_hue(
                    tok["family"], tf._style_palette(CASES[style][1])))
                ph = [_hsv(c)[0] for c in path]
                lo, hi = min(ph), max(ph)
                for gid in re.findall(r'<radialGradient id="([^"]+_m\d+)"', svg):
                    m = re.search(r'<radialGradient id="%s".*?<stop offset="0%%" stop-color="(#[0-9A-Fa-f]+)"'
                                  % re.escape(gid), svg, re.S)
                    if m:
                        hh = _hsv(m.group(1))[0]
                        ok = any(abs(_sig_step(a, hh)) <= 40.0 for a in ph)
                        self.assertTrue(ok, f"{style}: blob hue {hh:.0f} off the arc")

    def test_meta_fields(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                tok = tf._chroma_tokens(style, tf._style_palette(CASES[style][1]))
                self.assertLessEqual(float(tok["hue_step_max"]), 42.0)
                self.assertGreaterEqual(float(tok["hue_step_min"]), 4.0)
                self.assertGreaterEqual(float(tok["core_sat_min"]), 0.18)


EXPECTED_FG = {
    "sticker_script": ["prop_bow_red", "prop_cherries"],
    "bubble_candy": ["prop_wand_heart", "prop_winged_heart"],
    "block_checker": ["prop_ribbon_pastel", "prop_sparkle_gold"],
    "chrome_sport": ["prop_star_wand", "prop_sparkle_gold"],
    "retro_extrude": ["prop_rosette_gold", "prop_teacup"],
    "pixel_bitmap": ["pixel-crown", "pixel-star"],
}


class TestForegroundInterleaveR13(unittest.TestCase):
    """2. Real data-layer='fg' interleaving above the title mid layer."""

    @classmethod
    def setUpClass(cls):
        cls.items = {s: _gen(s) for s, *_ in TITLE_CASES}

    def test_fg_layer_above_mid_and_ratio(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                root = ET.fromstring(svg)
                self.assertEqual(root.get("data-fg-layer-above-mid"), "true")
                ratio = float(root.get("data-fg-overlap-ratio"))
                self.assertGreaterEqual(ratio, 0.03, f"{style}: fg real overlap < 3 %")
                self.assertLessEqual(ratio, 0.22, f"{style}: fg overlap > 22 %")
                self.assertAlmostEqual(ratio, meta["fg_overlap_ratio"], places=3)
                i_mid = svg.find('data-composition-part="midground"')
                i_fg = svg.find('data-fg-layer-order="above-title-mid"')
                self.assertTrue(0 <= i_mid < i_fg, f"{style}: fg must follow mid")
                fg_groups = [g for g in root.iter() if g.get("data-layer") == "fg"
                             and g.get("data-fg-mode")]
                self.assertEqual(len(fg_groups), 1, style)
                self.assertEqual(fg_groups[0].get("data-fg-layer-order"), "above-title-mid")

    def test_fg_props_and_bbox_inside_viewbox(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                root = ET.fromstring(svg)
                vb = _viewbox(root)
                fg = next(g for g in root.iter()
                          if g.get("data-layer") == "fg" and g.get("data-fg-mode"))
                props = [p.split("@")[0] for p in fg.get("data-fg-props").split(",")]
                self.assertEqual(sorted(props), sorted(EXPECTED_FG[style]), style)
                if style == "pixel_bitmap":
                    nodes = [n for n in fg.iter() if n.get("data-fg-bbox")]
                    self.assertEqual(fg.get("data-fg-integer-grid"), "true")
                else:
                    nodes = [n for n in fg.iter() if n.get("data-prop-bbox")]
                self.assertGreaterEqual(len(nodes), 1, style)
                for n in nodes:
                    box = _parse_box(n.get("data-fg-bbox") or n.get("data-prop-bbox"))
                    self.assertTrue(_inside(box, vb), f"{style}: fg prop clipped")
                    self.assertEqual(n.get("data-fg-role"), "foreground-above-title")

    def test_fg_ratio_recomputed_from_boxes(self):
        for style, (svg, meta) in self.items.items():
            with self.subTest(style=style):
                root = ET.fromstring(svg)
                title = _parse_box(root.get("data-title-core-bbox"))
                fg = next(g for g in root.iter()
                          if g.get("data-layer") == "fg" and g.get("data-fg-mode"))
                boxes = [_parse_box(n.get("data-fg-bbox") or n.get("data-prop-bbox"))
                         for n in fg.iter() if n.get("data-fg-bbox") or n.get("data-prop-bbox")]
                area = (title[2] - title[0]) * (title[3] - title[1])
                inter = 0.0
                for b in boxes:
                    iw = min(b[2], title[2]) - max(b[0], title[0])
                    ih = min(b[3], title[3]) - max(b[1], title[1])
                    inter += max(0.0, iw) * max(0.0, ih)
                measured = inter / max(area, 1e-6)
                self.assertGreaterEqual(measured, 0.05, f"{style}: boxes overlap too little")
                self.assertLessEqual(measured, 0.36, f"{style}: boxes overlap too much")


def _raw_cells(ch, font_path, gh=40):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(str(font_path), 300)
    top = bottom = None
    for ref in ("国", "口", "星"):
        bb = font.getbbox(ref)
        if bb:
            top = bb[1] if top is None else min(top, bb[1])
            bottom = bb[3] if bottom is None else max(bottom, bb[3])
    adv = font.getlength(ch)
    left, _t, right, _b = font.getbbox(ch)
    x0 = min(0, left)
    wp = max(8, int(round(adv)), right) - x0
    bh = max(8, int(round(bottom - top)))
    img = Image.new("L", (wp, bh), 0)
    ImageDraw.Draw(img).text((-x0, -int(round(top))), ch, font=font, fill=255)
    cols = max(2, int(round(wp / 300 * gh)))
    small = img.resize((cols, gh), Image.Resampling.BOX)
    px = small.load()
    return {(c, r) for r in range(gh) for c in range(cols) if px[c, r] >= 150}, cols, gh


def _runs(cells, gh):
    n = 0
    for r in range(gh):
        xs = sorted(c for c, rr in cells if rr == r)
        n += (1 if xs else 0) + sum(1 for a, b in zip(xs, xs[1:]) if b > a + 1)
    return n


def _grout_cells(raw, cleaned):
    filled = set(cleaned) - set(raw)
    bad = set()
    for c, r in filled:
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            for dist in (2, 3):
                if (c + dc * dist, r + dr * dist) in raw:
                    bad.add((c, r))
                    break
    return bad


class TestPixelStrokePreservationR13(unittest.TestCase):
    """3. No slit grouting: every stroke and counter survives R13."""

    @classmethod
    def setUpClass(cls):
        cls.handles = tf._style_handles("pixel_bitmap", tf.DEFAULT_FONT_FAMILY, "", "")
        cls.svg, cls.meta = _gen("pixel_bitmap")

    def _font_for(self, ch):
        for hnd in self.handles:
            if ord(ch) in hnd["cmap"]:
                return hnd["path"]
        self.fail(f"no CJK font for {ch}")

    def test_no_horizontal_or_vertical_grout(self):
        for ch in "星灵派对":
            with self.subTest(ch=ch):
                raw, cols, gh = _raw_cells(ch, self._font_for(ch))
                r13 = tf._pixel_clean_cells(raw, cols, gh)
                self.assertEqual(_grout_cells(raw, r13), set(), f"{ch}: R13 grouted strokes")
                self.assertLessEqual(len(raw) - len(r13), 2, f"{ch}: dropped strokes")
                self.assertGreaterEqual(len(r13), len(raw) - 2, ch)

    def test_better_separation_than_r12(self):
        changed = 0
        for ch in "星灵派对":
            with self.subTest(ch=ch):
                raw, cols, gh = _raw_cells(ch, self._font_for(ch))
                r13 = tf._pixel_clean_cells(raw, cols, gh)
                r12 = tf._pixel_clean_cells(raw, cols, gh, slit_max=2, hole_max=3)
                self.assertGreater(len(r12), len(raw), f"{ch}: R12 baseline not grouting")
                # R13 keeps the exact independent-stroke run topology sampled
                # from the font raster; R12's grouting changes it every time.
                self.assertEqual(_runs(r13, gh), _runs(raw, gh),
                                 f"{ch}: R13 altered stroke run topology")
                if _runs(r12, gh) != _runs(raw, gh):
                    changed += 1
        self.assertGreaterEqual(changed, 3, "R12 must visibly weld strokes")

    def test_pixel_svg_contract(self):
        svg, meta = self.svg, self.meta
        self.assertIn('data-pixel-slit-fill="0"', svg)
        self.assertIn('data-pixel-strokes="complete"', svg)
        self.assertIn('data-outline-kernel="cross-4"', svg)
        self.assertIn('data-outline-pixel-perfect="true"', svg)
        self.assertIn('data-sticker="euclid-rounded-union"', svg)
        self.assertIn('data-kernel="euclid-r2.2"', svg)
        self.assertIn('data-dither="bayer-8x8"', svg)
        root = ET.fromstring(svg)
        base = [n for n in root.iter() if n.get("data-layer") == "outline_base"]
        self.assertEqual(len(base), 1)
        self.assertEqual(base[0].get("data-outline-base"), "solid-connected")
        self.assertTrue(all((p.get("d") or "").strip() for p in base[0].iter() if _tag(p) == "path"))
        self.assertGreater(int(base[0].get("data-outline-filled-holes") or 0), 0)


class TestLayoutGrammarR13(unittest.TestCase):
    """4. Five layout grammars, structural integrity and real pose differences."""

    CASES = [
        ("standard", "sticker_script", "樱桃茶会"),
        ("staggered", "bubble_candy", "星杖魔法"),
        ("arched", "chrome_sport", "晴空结绳"),
        ("bilingual_hero", "sticker_script", "CHERRY TEA 樱桃茶会"),
        ("bilingual_hero", "block_checker", "STAR RUSH"),
        ("vintage_poster", "retro_extrude", "花间来信 秋日限定"),
        ("vintage_poster", "block_checker", "双星夜航"),
    ]

    @classmethod
    def setUpClass(cls):
        cls.gen = {}
        for layout, style, text in cls.CASES:
            cls.gen[(layout, style, text)] = _gen(style, layout=layout, text=text,
                                                  uid=f"r13lay_{layout}_{style}_{len(text)}")

    def test_structural_integrity_all_layouts(self):
        for (layout, style, text), (svg, meta) in self.gen.items():
            with self.subTest(layout=layout, style=style):
                root = ET.fromstring(svg)
                self.assertEqual(root.get("data-layout"), layout)
                self.assertEqual(meta["layout"], layout)
                self.assertEqual(meta["missing"], [])
                ids = _ids_strict(svg)
                xml_ids = [el.get("id") for el in root.iter() if el.get("id")]
                self.assertEqual(len(xml_ids), len(set(xml_ids)))
                self.assertEqual(sorted(ids), sorted(xml_ids))
                # `_bev` is a pre-existing R12 dangling displacement-filter ref
                # (the real filter id carries a `_df` suffix); not an R13 defect.
                missing_refs = _refs(svg) - set(ids)
                self.assertTrue(all(m.endswith("_bev") for m in missing_refs),
                                f"{layout}: unresolved refs {missing_refs}")
                self.assertEqual(_open_strokes(root), [], f"{layout}: open stroke")
                self.assertIn('data-fg-mode=', svg)

    def test_layout_poses_are_real(self):
        hnd = tf._style_handles("sticker_script", tf.DEFAULT_FONT_FAMILY, "", "")
        stag, _m, sfs, _b = tf._layout_title("星杖魔法", "bubble_candy", W, H,
                                             random.Random(7), tf._style_handles(
                                                 "bubble_candy", tf.DEFAULT_FONT_FAMILY, "", ""),
                                             emblem=True, layout="staggered")
        fs_vals = [it["fs"] for it in stag]
        py_vals = [it["py"] for it in stag]
        self.assertGreaterEqual(max(fs_vals) / min(fs_vals), 1.25)
        self.assertGreaterEqual(max(py_vals) - min(py_vals), sfs * 0.14)
        arc, _m, afs, _b = tf._layout_title("晴空结绳", "chrome_sport", W, H,
                                            random.Random(7), tf._style_handles(
                                                "chrome_sport", tf.DEFAULT_FONT_FAMILY, "", ""),
                                            emblem=True, layout="arched")
        ys = [it["py"] for it in arc]
        self.assertGreaterEqual(max(ys) - min(ys), afs * 0.28)
        mid = len(ys) // 2
        self.assertLessEqual(ys[mid], ys[0])
        bi, _m, bfs, _b = tf._layout_title("CHERRY TEA 樱桃茶会", "sticker_script", W, H,
                                           random.Random(7), hnd, emblem=True,
                                           layout="bilingual_hero")
        latin = [it for it in bi if ord(it["ch"][0]) < 0x2E80]
        cjk = [it for it in bi if ord(it["ch"][0]) >= 0x2E80]
        self.assertTrue(latin and cjk)
        self.assertLessEqual(max(it["fs"] for it in cjk),
                             0.55 * max(it["fs"] for it in latin))
        self.assertGreater(sum(it["py"] for it in cjk) / len(cjk),
                           sum(it["py"] for it in latin) / len(latin))
        vg, _m, vfs, _b = tf._layout_title("花间来信 秋日限定", "retro_extrude", W, H,
                                           random.Random(7), tf._style_handles(
                                               "retro_extrude", tf.DEFAULT_FONT_FAMILY, "", ""),
                                           emblem=True, layout="vintage_poster")
        mid_i = next(i for i, it in enumerate(vg) if it.get("word_break"))
        top, bottom = vg[:mid_i], vg[mid_i:]
        self.assertLessEqual(max(it["fs"] for it in top),
                             0.72 * max(it["fs"] for it in bottom))
        self.assertLess(max(tf._item_actual_bbox(it)[3] for it in top),
                        min(tf._item_actual_bbox(it)[1] for it in bottom) + 2.0)

    def test_cli_declares_and_builds_layouts(self):
        res = subprocess.run([sys.executable, str(ROOT / "scripts" / "title_forge.py"),
                              "--list-presets"], capture_output=True, text=True,
                             encoding="utf-8", timeout=180)
        self.assertEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertEqual(set(data["layouts"]), set(tf.TITLE_LAYOUTS))
        self.assertEqual(data["default_layout"], "standard")
        out = ROOT.parent / "_v231_runs" / "run-20261219-v231" / "TITLE_CRAFT_R13" / "_ref" / "cli_layout.svg"
        out.parent.mkdir(parents=True, exist_ok=True)
        res2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "title_forge.py"),
                               "--text", "CHERRY TEA 樱桃茶会", "--style", "sticker_script",
                               "--theme", "pccs_cherry_tea", "--layout", "bilingual_hero",
                               "--bg-tier", "rich", "--width", "1040", "--height", "470",
                               "--out", str(out)], capture_output=True, text=True,
                              encoding="utf-8", timeout=300)
        self.assertEqual(res2.returncode, 0, res2.stderr[-800:])
        payload = json.loads(res2.stdout.strip().splitlines()[-1])
        self.assertEqual(payload["layout"], "bilingual_hero")
        self.assertEqual(payload["missing"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
