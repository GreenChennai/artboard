#!/usr/bin/env python3
"""Artboard V2.3.1 TITLE-CRAFT-R12 verification suite.

R12 remedies the four user-reviewed defects of R11:
 1. Chromatic hue-break ramp (`data-face-chroma-break="tri-hue"`): warm top
    break -> saturated mid -> cool reflection, >=25 deg real hue travel with
    luminous Lab L (never gray/dirty), for every style and custom theme.
 2. Commercial linked rich compositions for the 5 vector styles: props sit on
    first/last-letter shoulders & frame corners (no mid-title chopping), 0 clip,
    0 missing glyphs, 0 duplicate ids, 0 open strokes.
 3. Pixel rich background rebuilt as 100% integer-grid flat bitmap ornaments
    (crown top emblem, side wings, hearts + cross stars, gilded corner brackets
    + dash frame, restrained 3-colour stardust); giant pixel heart, Cel-Vector
    props, halftone circles and the crude isolation matte are all removed.
 4. Pixel glyph craft: 1-2 cell slit & 1-3 cell pinhole cleanup, solid connected
    dark outline_base, 4-connected cross 1px pixel-perfect outline (no L-corner
    jaggies), rounded Euclidean r=2.2 white sticker (single pathops union),
    8x8 Bayer tri-hue dither face, seamless subtitle.
"""
from __future__ import annotations

import math
import re
import subprocess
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
    ("pixel_bitmap", "pixel_arcade", "星灵派对", "COSMIC POP · STAR SPIRIT"),
]
CASES_BY_STYLE = {c[0]: c for c in TITLE_CASES}
VECTOR_STYLES = [c[0] for c in TITLE_CASES if c[0] != "pixel_bitmap"]
PCCS_THEMES = ["pccs_cherry_tea", "pccs_peach_mint", "pccs_astral_violet", "pccs_sky_ribbon"]
STYLE_INFO = [
    ("sticker_script", "樱桃茶会", "Dear Rose", "CHERRY TEA PARTY", "花间来信 · LOWER MAIL"),
    ("bubble_candy", "星杖魔法", "Star Rush", "STAR RUSH · MAGIC WAND", "星杖魔法 · SWEET SPARK"),
    ("block_checker", "双星夜航", "Twin Orbit", "TWIN ORBIT · NIGHT VOYAGE", "双星夜航 · GARDEN TEA"),
    ("chrome_sport", "晴空结绳", "Sky Ribbon", "SKY RIBBON · AIRY BLUE", "晴空结绳 · CHROME LOVE"),
    ("retro_extrude", "花间来信", "Slow Bloom", "SLOW BLOOM · AUTUMN MAIL", "花间来信 · 秋日限定"),
    ("pixel_bitmap", "星灵派对", "Cosmic Pop", "COSMIC POP · STAR SPIRIT", "星灵派对 · PIXEL HEART"),
]

_GEN_CACHE: dict = {}


def _gen(style, tier="rich", mode="material", theme="", text="", sub="",
         w=W, h=H, uid="", seed=7, palette_overrides=None):
    case = CASES_BY_STYLE[style]
    theme = theme or case[1]
    text = text or case[2]
    sub = sub or case[3]
    uid = uid or f"r12_{style}_{tier}_{mode}_{theme}_{text[:3]}_{w}x{h}"
    key = (style, tier, mode, theme, text, sub, w, h, uid, seed,
           tuple(sorted((palette_overrides or {}).items())))
    if key not in _GEN_CACHE:
        import title_forge as tf
        kwargs = dict(text=text, subtitle=sub, style=style, theme=theme, mode=mode,
                      width=w, height=h, uid=uid, seed=seed)
        if palette_overrides:
            kwargs["palette_overrides"] = palette_overrides
        if tier != "clean":
            kwargs["bg_tier"] = tier
        _GEN_CACHE[key] = tf.generate_title_art(**kwargs)
    return _GEN_CACHE[key]


def _tag(el):
    return el.tag.split("}")[-1]


def _by_part(root, part):
    return [el for el in root.iter() if el.get("data-bg-part") == part]


def _by_hero_sub(root, sub):
    return [el for el in root.iter() if el.get("data-hero-sub") == sub]


def _by_pixel_part(root, part):
    return [el for el in root.iter() if el.get("data-pixel-part") == part]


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


def _rects_intersect(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _inside_box(inner, outer, tol=0.05):
    return (inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol and
            inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol)


def _viewbox_box(root):
    vb = [float(v) for v in (root.get("viewBox") or "").replace(",", " ").split()]
    return (vb[0], vb[1], vb[0] + vb[2], vb[1] + vb[3])


def _ancestors(root):
    parent = {}
    for el in root.iter():
        for ch in el:
            parent[ch] = el
    return parent


def _ancestor_layers(el, parent):
    out = []
    cur = parent.get(el)
    while cur is not None:
        if cur.get("data-layer"):
            out.append(cur.get("data-layer"))
        cur = parent.get(cur)
    return out


def _circular_hue_span(colors):
    import acg_color as ac
    hues = []
    for c in colors:
        m = ac.color_metrics(c)
        if m["chroma"] >= 14.0:
            hues.append(float(m["hue"]))
    # also include Lab for brightness gate
    if len(hues) < 2:
        return 0.0
    hues.sort()
    gaps = [(hues[(i + 1) % len(hues)] - hues[i]) % 360.0 for i in range(len(hues))]
    return 360.0 - max(gaps)


def _gradient_colors(svg, gid):
    m = re.search(r'<linearGradient id="%s"[^>]*>(.*?)</linearGradient>' % re.escape(gid), svg, re.S)
    if not m:
        return []
    return re.findall(r'stop-color="(#[0-9A-Fa-f]{6})"', m.group(1))


def _radial_colors(svg, prefix):
    out = []
    for m in re.finditer(r'<radialGradient id="%s[^"]*"[^>]*>(.*?)</radialGradient>' % re.escape(prefix), svg, re.S):
        out += re.findall(r'stop-color="(#[0-9A-Fa-f]{6})"', m.group(1))
    return out


class TestChromaHueBreakR12(unittest.TestCase):
    """1. Tri-hue chromatic break ramp for every style + custom themes."""

    def _check_break(self, svg, uid, label):
        import acg_color as ac
        self.assertIn('data-face-chroma-break="tri-hue"', svg, f"{label}: missing tri-hue marker")
        spans_attr = re.findall(r'data-chroma-hue-span="([0-9.]+)"', svg)
        self.assertTrue(spans_attr, f"{label}: missing data-chroma-hue-span")
        self.assertGreaterEqual(max(float(s) for s in spans_attr), 25.0, label)
        self.assertIn('data-chroma-warm="#', svg)
        self.assertIn('data-chroma-cool="#', svg)
        self.assertIn('data-chroma-family="', svg)
        base = _gradient_colors(svg, f"{uid}_base")
        self.assertGreaterEqual(len(base), 8, f"{label}: too few stops")
        blobs = _radial_colors(svg, f"{uid}_m")
        gloss = _gradient_colors(svg, f"{uid}_chroma_end")
        cols = base + blobs + gloss
        ls = [float(ac.srgb_to_lab(c)[0]) for c in cols]
        cs = [float(ac.color_metrics(c)["chroma"]) for c in cols]
        self.assertGreaterEqual(min(ls), 69.0, f"{label}: dirty/dark stop {min(ls)}")
        # saturated colour stops are never diluted to gray
        sat = [(c, cs[i]) for i, c in enumerate(cols) if cs[i] >= 14.0]
        self.assertGreaterEqual(len(sat), 6, f"{label}: not enough chromatic stops")
        self.assertGreaterEqual(_circular_hue_span(cols), 25.0, f"{label}: hue span < 25")
        return base, blobs

    def test_all_six_styles_have_wide_luminous_tri_hue_break(self):
        import acg_color as ac
        expect = {
            "sticker_script": ("cherry", [(15, 75)], [(295, 350)]),
            "block_checker": ("cherry", [(15, 75)], [(295, 350)]),
            "bubble_candy": ("mint", [(95, 170)], [(230, 270)]),
            "chrome_sport": ("sky", [(165, 205)], [(270, 315)]),
            "retro_extrude": ("retro", [(70, 105)], [(325, 360)]),
            "pixel_bitmap": ("starry", [(-5, 40)], [(205, 235)]),
        }
        for style, theme, text, sub in TITLE_CASES:
            with self.subTest(style=style):
                uid = f"r12chr_{style}"
                svg, meta = _gen(style, "rich", "material", theme=theme, text=text, sub=sub, uid=uid)
                fam, first_ranges, last_ranges = expect[style]
                m_fam = re.search(r'data-chroma-family="([a-z]+)"', svg)
                self.assertIsNotNone(m_fam)
                self.assertEqual(m_fam.group(1), fam, style)
                if style == "pixel_bitmap":
                    cols = _gradient_colors(svg, f"{uid}_pix_band")
                    self.assertGreaterEqual(len(cols), 8)
                    blobs = []
                else:
                    cols, blobs = self._check_break(svg, uid, style)
                hues = [ac.color_metrics(c)["hue"] for c in cols]

                def _hue_in(h, ranges):
                    return (any(lo <= h <= hi for lo, hi in ranges) or
                            any(lo <= h - 360.0 <= hi for lo, hi in ranges))
                top_hues = hues[:3]
                low_hues = hues[-3:]
                self.assertTrue(any(_hue_in(h, first_ranges) for h in top_hues),
                                f"{style}: warm top hues {top_hues} not warm break")
                self.assertTrue(any(_hue_in(h, last_ranges) for h in low_hues),
                                f"{style}: cool low hues {low_hues} not cool break")
                if style == "retro_extrude":
                    bh = [ac.color_metrics(c)["hue"] for c in blobs]
                    self.assertTrue(any(185.0 <= h <= 215.0 for h in bh),
                                    f"retro: missing turquoise reflection blob {bh}")
                if style == "pixel_bitmap":
                    fl = re.search(r'<g id="%s_layer_fill"[^>]*>' % re.escape(uid), svg)
                    self.assertIsNotNone(fl)
                    self.assertIn('data-face-chroma-break="tri-hue"', fl.group(0))
                else:
                    # the mesh group itself carries the marker & span
                    mg = re.search(r'<g clip-path="url\(#[^)]+\)" data-layer="mesh_gradient"[^>]*>', svg)
                    self.assertIsNotNone(mg, f"{style}: mesh_gradient group missing")
                    self.assertIn('data-face-chroma-break="tri-hue"', mg.group(0))

    def test_pixel_face_ramp_uses_bayer_and_tri_hue(self):
        svg, meta = _gen("pixel_bitmap", "rich", "material", uid="r12chrpx")
        self.assertIn('data-face-chroma-break="tri-hue"', svg)
        self.assertIn('data-pixel-dither="bayer-8x8"', svg)
        self.assertIn('data-chroma-family="starry"', svg)
        g = re.search(r'<linearGradient id="r12chrpx_pix_band"[^>]*>(.*?)</linearGradient>', svg, re.S)
        self.assertIsNotNone(g)
        cols = re.findall(r'stop-color="(#[0-9A-Fa-f]{6})"', g.group(1))
        self.assertEqual(len(cols), 9)
        import acg_color as ac
        self.assertGreaterEqual(min(ac.srgb_to_lab(c)[0] for c in cols), 70.0)
        self.assertGreaterEqual(_circular_hue_span(cols), 25.0)
        self.assertIn('data-face-chroma-break="tri-hue"', re.search(
            r'<g id="r12chrpx_layer_fill"[^>]*>', svg).group(0))

    def test_arbitrary_custom_themes_auto_get_tri_hue_break(self):
        overrides_list = [
            ("custom_violet", {"primary": "#8C6BFF", "secondary": "#FFE1F0", "accent": "#FF7BC8",
                               "highlight": "#FFFFFF", "shadow": "#4D37A8", "deep": "#362A7C",
                               "bg": "#1B1640", "mid": "#B79CFF"}),
            ("custom_green", {"primary": "#3FC98A", "secondary": "#FFF0C2", "accent": "#FFB84D",
                              "highlight": "#FFFFFF", "shadow": "#1E7E57", "deep": "#14543C",
                              "bg": "#FFFDF6", "leaf": "#57D9AE", "mid": "#7BE3B0"}),
        ]
        for label, ov in overrides_list:
            with self.subTest(theme=label):
                uid = f"r12cust_{label}"
                svg, meta = _gen("sticker_script", "rich", "material",
                                 theme="pccs_cherry_tea", text="樱桃茶会",
                                 sub="CHERRY TEA PARTY", uid=uid,
                                 palette_overrides=ov)
                self.assertEqual(meta["missing"], [])
                cols, _blobs = self._check_break(svg, uid, label)
                import acg_color as ac
                self.assertGreaterEqual(_circular_hue_span(cols), 25.0)
                self.assertGreaterEqual(min(float(ac.color_metrics(c)["chroma"]) for c in cols), 14.0)
def _pixel_masks_for_title(text, grid_h, w=W, h=H):
    import title_forge as tf
    handles = tf._style_handles("pixel_bitmap", tf.DEFAULT_FONT_FAMILY, "", "")
    gap = 2
    filled = {}
    cursor = 0
    vi = 0
    missing = []
    for ch in text:
        if ch.isspace():
            cursor += 2
            continue
        picked = None
        for hnd in handles:
            if ord(ch) not in hnd["cmap"]:
                continue
            try:
                cells, cols, rows = tf._pixel_grid(ch, hnd["path"], grid_h, threshold=150)
            except Exception:
                continue
            if cells:
                picked = (ch, cells, cols)
                break
        if picked is None:
            missing.append(ch)
            continue
        ch, cells, cols = picked
        for c, r in cells:
            filled[(cursor + c, r)] = vi
        cursor += cols + gap
        vi += 1
    total_cols = max(1, cursor - gap)
    cell = max(3.0, min(w * 0.80 / max(total_cols, 1), h * 0.48 / grid_h))
    ox = (w - total_cols * cell) / 2.0
    oy = h * 0.44 - (grid_h * cell) / 2.0
    base = set(filled.keys())
    solid, holes = tf._pixel_solid_holes(base, total_cols, grid_h)
    outline_base = tf._pixel_cross_dilate(solid, 1)
    ring = outline_base - solid
    ext1 = {(c + 1, r + 1) for c, r in solid}
    ext2 = {(c + 2, r + 3) for c, r in solid}
    occ = outline_base | ext1 | ext2
    sticker = tf._pixel_euclid_dilate(occ, 2.2)
    return {"base": base, "solid": solid, "holes": holes, "outline_base": outline_base,
            "ring": ring, "sticker": sticker, "total_cols": total_cols,
            "cell": cell, "ox": ox, "oy": oy, "missing": missing}


class TestPixelGlyphCraftR12(unittest.TestCase):
    """4. Pixel glyphs: 0 tiny holes/slits, cross outline, euclid sticker."""

    def test_cleanup_closes_narrow_slits_and_tiny_holes_only(self):
        import title_forge as tf
        handles = tf._style_handles("pixel_bitmap", tf.DEFAULT_FONT_FAMILY, "", "")
        grid_h = 40
        for ch in "星灵派对樱":
            for hnd in handles:
                if ord(ch) not in hnd["cmap"]:
                    continue
                cells, cols, rows = tf._pixel_grid(ch, hnd["path"], grid_h, threshold=150)
                comps = tf._pixel_hole_components(cells, cols, rows)
                self.assertTrue(all(len(comp) > 3 for comp in comps),
                                f"{ch}: tiny pinhole left {[len(c) for c in comps]}")
                slits = 0
                for r in range(rows):
                    xs = sorted(c for c, rr in cells if rr == r)
                    slits += sum(1 for a, b in zip(xs, xs[1:]) if 1 < b - a <= 3)
                for c in range(cols):
                    ys = sorted(rr for cc, rr in cells if cc == c)
                    slits += sum(1 for a, b in zip(ys, ys[1:]) if 1 < b - a <= 3)
                self.assertEqual(slits, 0, f"{ch}: narrow slit left in grid")
                for c, r in cells:
                    self.assertTrue(any((c + dc, r + dr) in cells
                                        for dc in (-1, 0, 1) for dr in (-1, 0, 1)
                                        if dc or dr), f"{ch}: isolated speck at {c},{r}")
                if ch == "星":
                    self.assertTrue(any(len(comp) >= 10 for comp in comps),
                                    "星: large readable counter was swallowed")
                if ch == "派":
                    self.assertTrue(len(cells) > 650)
                break
        for ch in "OP":
            for hnd in handles:
                if ord(ch) not in hnd["cmap"]:
                    continue
                cells, cols, rows = tf._pixel_grid(ch, hnd["path"], 34, threshold=150)
                comps = tf._pixel_hole_components(cells, cols, rows)
                self.assertTrue(any(len(comp) >= 20 for comp in comps),
                                f"{ch}: real Latin counter must stay open")
                self.assertTrue(all(len(comp) > 3 for comp in comps))
                break

    def test_cleanup_synthetic_slit_pinhole_and_counter(self):
        import title_forge as tf
        # outer frame + divider + a small 2x2 enclosed pinhole
        cells = set()
        for c in range(1, 15):
            cells.add((c, 1)); cells.add((c, 13))
        for r in range(1, 14):
            cells.add((1, r)); cells.add((15, r)); cells.add((8, r))
        for c in range(3, 6):
            cells.add((c, 4)); cells.add((c, 8))
        for r in range(4, 9):
            cells.add((3, r)); cells.add((5, r))
        out = tf._pixel_clean_cells(cells, 17, 15)
        # isolated 3-cell interior pinhole (col 4, rows 5..7) must be filled
        self.assertIn((4, 5), out)
        self.assertIn((4, 6), out)
        self.assertIn((4, 7), out)
        # large right-hand counter (cols 9..14, rows 2..12) stays open
        self.assertNotIn((11, 5), out)
        comps = tf._pixel_hole_components(out, 17, 15)
        self.assertTrue(all(len(c) > 3 or len(c) == 0 for c in comps))
        # synthetic 1-2 cell slit between runs is closed
        slit_cells = {(c, 5) for c in range(0, 4)} | {(c, 5) for c in range(6, 10)}
        out2 = tf._pixel_clean_cells(slit_cells, 12, 10)
        self.assertTrue({(4, 5), (5, 5)} <= out2)
        # large 4-cell gap is NOT bridged
        gap_cells = {(c, 5) for c in range(0, 3)} | {(c, 5) for c in range(8, 12)}
        out3 = tf._pixel_clean_cells(gap_cells, 12, 10)
        self.assertFalse((5, 5) in out3 and (6, 5) in out3)

    def test_cross_outline_kernel_is_four_connected_pixel_perfect(self):
        import title_forge as tf
        base = {(0, 0)}
        ring = tf._pixel_cross_dilate(base, 1) - base
        self.assertEqual(ring, {(1, 0), (-1, 0), (0, 1), (0, -1)})
        self.assertNotIn((1, 1), ring, "diagonal square-dilation corner is a jaggy")
        diag = {(0, 0), (1, 1)}
        solid = set(diag)
        ring2 = tf._pixel_cross_dilate(solid, 1) - solid
        for c, r in ring2:
            self.assertTrue(any((c + dc, r + dr) in solid
                                for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1))),
                            f"ring cell {(c, r)} is not 4-adjacent to the solid")
        # euclid r=2.2 rounds the square corners
        eu = tf._pixel_euclid_dilate({(0, 0)}, 2.2)
        self.assertEqual(len(eu), 13)
        for corner in ((2, 2), (-2, 2), (2, -2), (-2, -2), (2, 1), (1, 2)):
            self.assertNotIn(corner, eu, "euclid kernel kept a square corner spike")
        self.assertIn((2, 0), eu); self.assertIn((1, 1), eu)
        self.assertGreater(len(eu), 1)

    def test_pixel_svg_layers_masks_and_no_matte(self):
        import title_forge as tf
        uid = "r12pxglyph"
        svg, meta = _gen("pixel_bitmap", "rich", "material", uid=uid)
        root = ET.fromstring(svg)
        self.assertNotIn("isolation-matte", svg)
        self.assertNotIn('data-sticker="seamless-morph-union"', svg)
        masks = _pixel_masks_for_title("星灵派对", 40)
        self.assertEqual(masks["missing"], [])
        ob = next(el for el in root.iter() if el.get("data-layer") == "outline_base")
        self.assertEqual(ob.get("data-outline-base"), "solid-connected")
        self.assertEqual(int(ob.get("data-outline-filled-holes")), len(masks["holes"]))
        self.assertGreater(len(masks["holes"]), 0)
        dark = ob.get("data-outline-base-color")
        self.assertIsNotNone(dark)
        self.assertLess(float(tf._lab_l(dark)), 55.0, "outline base must be dark")
        ob_path = next(n for n in ob.iter() if _tag(n) == "path")
        self.assertEqual(ob_path.get("fill"), dark)
        self.assertTrue((ob_path.get("d") or "").rstrip().lower().endswith("z"))
        ol = next(el for el in root.iter() if el.get("data-layer") == "outline")
        self.assertEqual(ol.get("data-outline-kernel"), "cross-4")
        self.assertEqual(ol.get("data-outline-radius"), "1")
        self.assertEqual(ol.get("data-outline-pixel-perfect"), "true")
        self.assertEqual(int(ol.get("data-outline-cells")), len(masks["ring"]))
        ol_rects = [n for n in ol.iter() if _tag(n) == "rect"]
        self.assertTrue(ol_rects)
        self.assertEqual({r.get("fill") for r in ol_rects}, {dark})
        for c, r in masks["ring"]:
            self.assertTrue(any((c + dc, r + dr) in masks["solid"]
                                for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1))))
        for hc in masks["holes"]:
            self.assertIn(hc, masks["solid"], "hole cell missing from dark outline_base")
        st = next(el for el in root.iter() if el.get("data-layer") == "sticker")
        self.assertEqual(st.get("data-sticker"), "euclid-rounded-union")
        self.assertEqual(st.get("data-kernel"), "euclid-r2.2")
        self.assertEqual(int(st.get("data-sticker-cells")), len(masks["sticker"]))
        st_paths = [n for n in st.iter() if _tag(n) == "path"]
        self.assertEqual(len(st_paths), 1, "white sticker must be ONE pathops union path")
        self.assertEqual(st_paths[0].get("fill").upper(), "#FFFFFF")
        self.assertTrue((st_paths[0].get("d") or "").rstrip().lower().endswith("z"))
        self.assertIn('data-pixel-dither="bayer-8x8"', svg)
        fillg = next(el for el in root.iter() if el.get("data-layer") == "fill")
        self.assertEqual(fillg.get("data-face-chroma-break"), "tri-hue")
        self.assertEqual(int(fillg.get("data-pixel-holes")), len(masks["holes"]))
        self.assertIn('data-layer="subtitle"', svg)
        self.assertIn('data-subtitle-glyphs="pure-white-pixel"', svg)
        self.assertEqual(meta["missing"], [])

    def test_clean_pixel_also_gets_new_glyph_craft_without_rich_bg(self):
        uid = "r12pxclean"
        svg, meta = _gen("pixel_bitmap", "clean", "material", uid=uid)
        root = ET.fromstring(svg)
        self.assertEqual(meta["bg_tier"], "clean")
        self.assertNotIn("isolation-matte", svg)
        self.assertIn('data-layer="outline_base"', svg)
        self.assertIn('data-outline-kernel="cross-4"', svg)
        self.assertIn('data-sticker="euclid-rounded-union"', svg)
        self.assertNotIn('data-bg-part="pixel-rich-decor"', svg)
        self.assertNotIn('data-bg-tier="rich"', svg)
        self.assertIn('data-pixel-dither="bayer-8x8"', svg)
        self.assertIn('data-face-chroma-break="tri-hue"', svg)
class TestPixelRichDecorR12(unittest.TestCase):
    """3. Pixel rich bg: 100% integer-grid flat ornaments, no heart/matte."""

    def test_pixel_rich_decor_integer_grid_flat_rects_only(self):
        uid = "r12pxrich"
        svg, meta = _gen("pixel_bitmap", "rich", "material", uid=uid)
        root = ET.fromstring(svg)
        self.assertEqual(root.get("data-pixel-rich"), "true")
        self.assertEqual(root.get("data-bg-hero"), "false")
        self.assertEqual(meta["bg_halftone_screens"], 0)
        self.assertEqual(meta["bg_props"], [])
        self.assertIsNone(meta.get("bg_hero"))
        self.assertTrue(meta.get("pixel_rich"))
        self.assertEqual(meta["bg_pixel_grid"], "154x40")
        self.assertAlmostEqual(float(meta["bg_pixel_step"]), 5.4026, places=3)
        self.assertEqual(meta["bg_pixel_origin"], "104.00,98.75")
        decor = _by_part(root, "pixel-rich-decor")
        self.assertEqual(len(decor), 1)
        d = decor[0]
        self.assertEqual(d.get("shape-rendering"), "crispEdges")
        self.assertEqual(d.get("data-pixel-rich-version"), "r12")
        step = float(d.get("data-pixel-step"))
        ox, oy = [float(v) for v in d.get("data-pixel-origin").split(",")]
        self.assertEqual(d.get("data-pixel-grid"), meta["bg_pixel_grid"])
        self.assertAlmostEqual(step, float(meta["bg_pixel_step"]), places=5)
        tags = {}
        bad = []
        nrect = 0
        for el in d.iter():
            t = _tag(el)
            tags[t] = tags.get(t, 0) + 1
            if t != "rect":
                continue
            nrect += 1
            x, y = float(el.get("x")), float(el.get("y"))
            w, h = float(el.get("width")), float(el.get("height"))
            for val in (x, y):
                origin = ox if val == x else oy
                k = (val - origin) / step
                if abs(k - round(k)) > 0.02:
                    bad.append((el.get("fill"), val, k))
            for val in (w, h):
                k = val / step
                if abs(k - round(k)) > 0.02:
                    bad.append(("size", val, k))
            self.assertGreaterEqual(x, -0.05)
            self.assertGreaterEqual(y, -0.05)
            self.assertLessEqual(x + w, W + 0.05)
            self.assertLessEqual(y + h, H + 0.05)
        self.assertEqual(set(tags), {"g", "rect"}, "decor must only hold <g>/<rect>")
        self.assertGreaterEqual(nrect, 150)
        self.assertEqual(bad, [], f"off-grid pixel decor rects: {bad[:6]}")

    def test_pixel_rich_parts_symmetry_and_stardust_restraint(self):
        svg, meta = _gen("pixel_bitmap", "rich", "material", uid="r12pxrich")
        root = ET.fromstring(svg)
        d = _by_part(root, "pixel-rich-decor")[0]
        step = float(d.get("data-pixel-step"))
        ox, oy = [float(v) for v in d.get("data-pixel-origin").split(",")]
        cols = int(d.get("data-pixel-grid").split("x")[0])
        cx_grid = ox + cols * step / 2.0
        parts = {g.get("data-pixel-part") for g in d if g.get("data-pixel-part")}
        self.assertEqual(parts, {"corner-bracket", "inner-frame", "crown",
                                 "wing-left", "wing-right", "heart-left",
                                 "heart-right", "star-sparkles", "stardust"})
        def bbox_of(part):
            g = _by_pixel_part(root, part)[0]
            rs = [n for n in g if _tag(n) == "rect"]
            x0 = min(float(n.get("x")) for n in rs)
            y0 = min(float(n.get("y")) for n in rs)
            x1 = max(float(n.get("x")) + float(n.get("width")) for n in rs)
            y1 = max(float(n.get("y")) + float(n.get("height")) for n in rs)
            return x0, y0, x1, y1
        for lp, rp in (("wing-left", "wing-right"), ("heart-left", "heart-right")):
            lb, rb = bbox_of(lp), bbox_of(rp)
            self.assertAlmostEqual(lb[0] + rb[2], 2 * cx_grid, delta=2.0, msg=lp)
            self.assertAlmostEqual(lb[1], rb[1], delta=0.05, msg=lp)
            self.assertAlmostEqual(lb[2] - lb[0], rb[2] - rb[0], delta=0.05)
            lg, rg = _by_pixel_part(root, lp)[0], _by_pixel_part(root, rp)[0]
            self.assertEqual(len(list(lg)), len(list(rg)), f"{lp} mirrors {rp}")
            self.assertEqual({n.get("fill") for n in lg}, {n.get("fill") for n in rg})
        cb = bbox_of("crown")
        self.assertAlmostEqual((cb[0] + cb[2]) / 2.0, W / 2.0, delta=0.012 * W)
        self.assertLess(cb[3], 0.24 * H)
        sd = _by_pixel_part(root, "stardust")[0]
        sd_rects = [n for n in sd if _tag(n) == "rect"]
        self.assertGreater(len(sd_rects), 8)
        self.assertLessEqual(len({n.get("fill") for n in sd_rects}), 3)
        for n in sd_rects:
            self.assertLessEqual(float(n.get("opacity") or 1.0), 0.55)
        self.assertEqual(sd.get("data-stardust-colors"), "3")

    def test_pixel_rich_has_no_heart_props_matte_or_halftone(self):
        svg, meta = _gen("pixel_bitmap", "rich", "material", uid="r12pxrich")
        root = ET.fromstring(svg)
        for banned in ("pixel-heart-halo", "prop_pixel_heart", "prop_moon_charm",
                       'data-bg-part="hero-motif"', 'data-bg-part="hero-prop"',
                       'data-bg-part="rich-prop"', "halftone-field", "isolation-matte",
                       "cel-vector", "data-prop-id", "data-hero-bbox", "prop_"):
            self.assertNotIn(banned, svg, f"pixel rich must not contain {banned}")
        self.assertEqual(_by_part(root, "hero-motif"), [])
        self.assertEqual(_by_part(root, "rich-prop"), [])
        self.assertEqual(_by_part(root, "halftone-field"), [])
        decor = _by_part(root, "pixel-rich-decor")[0]
        self.assertEqual({_tag(n) for n in decor.iter()}, {"g", "rect"})
        self.assertEqual([n for n in decor.iter() if _tag(n) == "circle"], [])
        self.assertIn('data-bg="pixel_stage"', svg)
        self.assertIn('data-bg-scene="arcade-rpg-window"', svg)
        bg = next(el for el in root.iter() if el.get("data-layer") == "bg")
        bg_xml = ET.tostring(bg, encoding="unicode")
        for banned in ("url(", "<filter", "Gradient", "<image", "<text", "<pattern", "<mask"):
            self.assertNotIn(banned, bg_xml, f"pixel rich bg not flat: {banned}")
        self.assertIn('data-bg-pixel-grid="154x40"', svg)
        self.assertIn('data-pixel-rich="true"', svg)
def _glyph_bboxes(style, text, w=W, h=H, seed=7):
    import random as _r
    import title_forge as tf
    handles = tf._style_handles(style, tf.DEFAULT_FONT_FAMILY, "", "")
    items, missing, fs, bounds = tf._layout_title(text, style, w, h, _r.Random(seed),
                                                  handles, emblem=True)
    return [tf._item_actual_bbox(it) for it in items], bounds, fs


def _prop_head_canvas_bbox(prop_id, theme, spec, head_rows):
    """Canvas bbox of a prop's top `head_rows` native RGBA rows (real alpha)."""
    import math as _m
    import numpy as np
    from PIL import Image
    import title_forge as tf
    vec = tf._rich_prop_vector(prop_id, theme)
    back = tf._rich_prop_backing(prop_id, vec["vb"])
    bx0, by0, bx1, by1 = back["bbox"]
    bw, bh = bx1 - bx0, by1 - by0
    axis = spec.get("target", "w")
    k, tx, ty = tf._rich_ref_map(W, H)
    s_canvas = (float(spec["size"]) * k) / (bw if axis == "w" else bh)
    vx, vy, vw, vh = vec["vb"]
    vcx, vcy = vx + vw / 2.0, vy + vh / 2.0
    cx, cy = tx + float(spec["pos"][0]) * k, ty + float(spec["pos"][1]) * k
    rot = float(spec.get("rot", 0.0))
    flip = bool(spec.get("flip_x", False))
    ca, sa = _m.cos(_m.radians(rot)), _m.sin(_m.radians(rot))
    img = Image.open(ROOT / "assets" / "ornaments" / f"{prop_id}.png").convert("RGBA")
    a = np.asarray(img)[:, :, 3]
    rows = min(head_rows, a.shape[0])
    pts = []
    for y in range(0, rows, 2):
        xr = np.where(a[y, :] > 40)[0]
        if len(xr):
            for x in (int(xr.min()), int(xr.max())):
                dx = (x - vcx) * (-s_canvas if flip else s_canvas)
                dy = (y - vcy) * s_canvas
                pts.append((cx + dx * ca - dy * sa, cy + dx * sa + dy * ca))
    xs = [pt[0] for pt in pts]
    ys = [pt[1] for pt in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _area(box):
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def _overlap_frac(inner, other):
    ow = max(0.0, min(inner[2], other[2]) - max(inner[0], other[0]))
    oh = max(0.0, min(inner[3], other[3]) - max(inner[1], other[1]))
    return (ow * oh) / max(_area(inner), 1e-6)


def _prop_rot(g_el):
    m = re.search(r"rotate\(([-0-9.]+)", g_el.get("transform") or "")
    return float(m.group(1)) if m else 0.0


class TestVectorRichCompositionR12(unittest.TestCase):
    """2. Five vector styles: linked commercial compositions, zero defects."""

    @classmethod
    def setUpClass(cls):
        cls.items = {}
        for style in VECTOR_STYLES:
            case = CASES_BY_STYLE[style]
            uid = f"r12vec_{style}"
            svg, meta = _gen(style, "rich", "material", theme=case[1], text=case[2],
                             sub=case[3], uid=uid)
            cls.items[style] = (svg, meta, uid)

    def test_common_integrity_no_clip_no_missing_no_dup_no_open(self):
        import title_forge as tf
        for style, (svg, meta, uid) in self.items.items():
            with self.subTest(style=style):
                root = ET.fromstring(svg)
                self.assertEqual(meta["missing"], [], style)
                self.assertEqual(meta["bg_tier"], "rich")
                self.assertEqual(root.get("data-bg-tier"), "rich")
                self.assertEqual(root.get("data-bg-hero"), "true")
                self.assertEqual(len(_by_part(root, "hero-motif")), 1)
                self.assertEqual(len(_by_part(root, "halftone-field")), 1)
                hero = _by_part(root, "hero-motif")[0]
                hb = _parse_box(hero.get("data-hero-bbox"))
                vb = _viewbox_box(root)
                self.assertTrue(_inside_box(hb, vb), f"{style}: hero clipped by viewBox")
                self.assertTrue(_inside_box((0.0, 0.0, float(W), float(H)), vb))
                vbw, vbh = vb[2] - vb[0], vb[3] - vb[1]
                self.assertAlmostEqual(vbw / vbh, W / float(H), delta=0.03)
                self.assertGreaterEqual((hb[3] - hb[1]) / float(H), 0.52, style)
                self.assertGreaterEqual(len(hero.get("data-hero-breaks-frame").split(",")), 1)
                parent = _ancestors(root)
                self.assertEqual(_ancestor_layers(hero, parent)[:1], ["bg"])
                i_bg = svg.find('data-layer="bg"')
                i_hero = svg.find('data-bg-part="hero-motif"')
                i_mid = svg.find('data-layer="mid"')
                self.assertTrue(0 <= i_bg < i_hero < i_mid, style)
                props = _by_part(root, "hero-prop") + _by_part(root, "rich-prop")
                self.assertGreaterEqual(len(props), 2)
                for p in props:
                    pb = _parse_box(p.get("data-prop-bbox"))
                    self.assertTrue(_inside_box(pb, vb), f"{style}: prop outside viewBox")
                    self.assertEqual(_ancestor_layers(p, parent)[:1], ["bg"])
                    self.assertEqual(p.get("data-prop-backing"), "alpha-diecut")
                    cel = next((el for el in p.iter()
                                if el.get("data-prop-part") == "cel-vector"), None)
                    self.assertIsNotNone(cel, f"{style}: prop missing cel-vector")
                    self.assertGreaterEqual(int(cel.get("data-prop-paths") or 0), 20)
                    paths = [n for n in cel.iter() if _tag(n) == "path"]
                    self.assertTrue(all((n.get("d") or "").strip().rstrip().lower().endswith("z")
                                        for n in paths), f"{style}: open prop path")
                    fills = {n.get("fill") for n in paths if n.get("fill")}
                    self.assertTrue(all(re.match(r"^#[0-9A-Fa-f]{6}$", f) for f in fills))
                ids = _ids_strict(svg)
                xml_ids = [el.get("id") for el in root.iter() if el.get("id")]
                self.assertEqual(len(xml_ids), len(set(xml_ids)), f"{style}: duplicate ids")
                self.assertEqual(len(ids), len(xml_ids))
                missing_refs = sorted(_refs(svg) - set(ids))
                self.assertTrue(all(m.endswith("_bev") for m in missing_refs),
                                f"{style}: unresolved refs {missing_refs}")
                self.assertEqual(_open_strokes(root), [], f"{style}: open stroke")
                bg = next(el for el in root.iter() if el.get("data-layer") == "bg")
                bg_xml = ET.tostring(bg, encoding="unicode")
                for banned in ("<image", "<text", "<mask"):
                    self.assertNotIn(banned, bg_xml, style)
                # screens per style
                screens = _by_part(root, "halftone-screen")
                exp = {"sticker_script": 2, "bubble_candy": 3, "block_checker": 2,
                       "chrome_sport": 3, "retro_extrude": 2}[style]
                self.assertEqual(len(screens), exp, style)
                # theme recolor link
                case = CASES_BY_STYLE[style]
                canon = tf._canonical_theme_key(case[1])
                for p in props:
                    self.assertEqual(p.get("data-prop-theme"), canon)

    def test_sticker_script_left_shoulder_bow_and_low_lace_arch(self):
        import title_forge as tf
        svg, meta, _uid = self.items["sticker_script"]
        root = ET.fromstring(svg)
        hero_prop = _by_part(root, "hero-prop")[0]
        self.assertEqual(hero_prop.get("data-hero-prop"), "prop_bow_red")
        self.assertAlmostEqual(_prop_rot(hero_prop), -14.0, delta=0.1)
        bb = _parse_box(hero_prop.get("data-prop-bbox"))
        self.assertLess((bb[0] + bb[2]) / 2.0, 0.28 * W, "bow must anchor upper-left shoulder")
        self.assertLess((bb[1] + bb[3]) / 2.0, 0.38 * H)
        g = tf._rich_frame_geom("sticker_script", W, H)
        self.assertLess(bb[0], g["x0"], "bow must break frame left")
        self.assertLess(bb[1], g["y0"], "bow must break frame top")
        first_bb = _glyph_bboxes("sticker_script", "樱桃茶会")[0][0]
        ov = _overlap_frac(bb, first_bb)
        self.assertGreater(ov, 0.01, "bow should tuck onto the first-letter shoulder")
        self.assertLess(ov, 0.6, "bow must not be swallowed by the title")
        # low symmetrical lace arch + crown at top-centre
        lace = _by_hero_sub(root, "lace-medallion")[0]
        circles = lace.findall(".//{http://www.w3.org/2000/svg}circle")
        self.assertGreaterEqual(len(circles), 20)
        cxs = [float(c.get("cx")) for c in circles]
        cys = [float(c.get("cy")) for c in circles]
        arch_w, arch_h = max(cxs) - min(cxs), max(cys) - min(cys)
        self.assertGreater(arch_w / max(arch_h, 1.0), 2.0, "lace arch must be low & wide")
        self.assertLess(min(cys), meta["title_core_bbox"][1], "lace arch peeks above title")
        self.assertAlmostEqual((min(cxs) + max(cxs)) / 2.0, W / 2.0, delta=3.0)
        crown = _by_hero_sub(root, "crown")[0]
        self.assertGreater(len(list(crown)), 2)
        # bottom-right teacup + cherries softly close the S-flow
        secs = {p.get("data-prop-id"): _parse_box(p.get("data-prop-bbox"))
                for p in _by_part(root, "rich-prop")}
        tc = secs["prop_teacup"]
        self.assertGreater((tc[0] + tc[2]) / 2.0, 0.72 * W)
        self.assertGreater((tc[1] + tc[3]) / 2.0, 0.6 * H)
        self.assertLess(tc[2] - tc[0], 205.0)
        ch = secs["prop_cherries"]
        self.assertGreater((ch[0] + ch[2]) / 2.0, 0.85 * W)
        self.assertGreater((ch[1] + ch[3]) / 2.0, 0.75 * H)

    def test_bubble_candy_wand_head_fully_visible_and_orbit(self):
        import title_forge as tf
        svg, meta, _uid = self.items["bubble_candy"]
        root = ET.fromstring(svg)
        hero_prop = _by_part(root, "hero-prop")[0]
        self.assertEqual(hero_prop.get("data-hero-prop"), "prop_wand_heart")
        spec = tf.RICH_STYLE_HERO["bubble_candy"]["props"][0]
        head = _prop_head_canvas_bbox("prop_wand_heart", "pccs_peach_mint", spec, 300)
        first_bb = _glyph_bboxes("bubble_candy", "星杖魔法")[0][0]
        self.assertLess(_overlap_frac(head, first_bb), 0.10,
                        f"wand head occluded by title: {head} vs {first_bb}")
        self.assertGreaterEqual(1.0 - _overlap_frac(head, first_bb), 0.90)
        self.assertLess((head[0] + head[2]) / 2.0, 0.25 * W)
        self.assertLess((head[1] + head[3]) / 2.0, 0.55 * H)
        vb = _viewbox_box(root)
        self.assertTrue(_inside_box(head, vb))
        pb = _parse_box(hero_prop.get("data-prop-bbox"))
        self.assertGreater(pb[3], 0.78 * H, "wand handle must sweep into lower-left badge")
        ring = _by_hero_sub(root, "magic-ring")[0]
        self.assertEqual(ring.get("data-orbit-rot"), "-10.0")
        self.assertIn("rotate(-10.0", ring.get("transform") or "")
        ells = ring.findall(".//{http://www.w3.org/2000/svg}ellipse")
        self.assertEqual(len(ells), 3)
        self.assertEqual({round(float(e.get("rx")), 1) for e in ells}, {372.0, 342.0})
        wl = _by_hero_sub(root, "wing-left")[0]
        wr = _by_hero_sub(root, "wing-right")[0]
        self.assertEqual(wl.get("transform"), "translate(1040,0) scale(-1,1)")
        self.assertEqual(len(list(wl.iter())), len(list(wr.iter())))
        secs = {p.get("data-prop-id"): _parse_box(p.get("data-prop-bbox"))
                for p in _by_part(root, "rich-prop")}
        wh = secs["prop_winged_heart"]
        self.assertGreater((wh[0] + wh[2]) / 2.0, 0.8 * W)
        self.assertLess((wh[1] + wh[3]) / 2.0, 0.3 * H)
    def test_block_checker_tilted_orbit_twin_stars_and_ribbon(self):
        import math as _m
        svg, meta, _uid = self.items["block_checker"]
        root = ET.fromstring(svg)
        orb = _by_hero_sub(root, "twin-orbit")[0]
        self.assertEqual(orb.get("data-orbit-rot"), "-10.0")
        self.assertTrue((orb.get("transform") or "").startswith("rotate(-10.0"))
        ells = orb.findall("{http://www.w3.org/2000/svg}ellipse")
        self.assertEqual(len(ells), 4)
        self.assertEqual({round(float(e.get("rx")), 1) for e in ells}, {336.0, 290.0})
        stars = _by_hero_sub(root, "twin-star")
        self.assertEqual(len(stars), 2)
        centers = []
        for st in stars:
            circ = next(c for c in st.iter() if _tag(c) == "circle")
            lx, ly = float(circ.get("cx")), float(circ.get("cy"))
            ang = _m.radians(-10.0)
            gx = 520.0 + (lx - 520.0) * _m.cos(ang) - (ly - 218.0) * _m.sin(ang)
            gy = 218.0 + (lx - 520.0) * _m.sin(ang) + (ly - 218.0) * _m.cos(ang)
            centers.append((gx, gy))
        centers.sort()
        left, right = centers
        self.assertLess(left[0], 520.0); self.assertGreater(left[1], 218.0,
                                                           "left star must sit lower-left")
        self.assertGreater(right[0], 520.0); self.assertLess(right[1], 218.0,
                                                            "right star must sit upper-right")
        hb = _parse_box(_by_part(root, "hero-motif")[0].get("data-hero-bbox"))
        self.assertGreaterEqual((hb[2] - hb[0]) / float(W), 0.76)
        ribbon = [p for p in _by_part(root, "hero-prop")
                  if p.get("data-hero-prop") == "prop_ribbon_pastel"][0]
        rb = _parse_box(ribbon.get("data-prop-bbox"))
        self.assertLess((rb[0] + rb[2]) / 2.0, 0.25 * W)
        self.assertLess((rb[1] + rb[3]) / 2.0, 0.35 * H)
        sp = [p for p in _by_part(root, "rich-prop")
              if p.get("data-prop-id") == "prop_sparkle_gold"][0]
        sb = _parse_box(sp.get("data-prop-bbox"))
        self.assertGreater((sb[0] + sb[2]) / 2.0, 0.8 * W)
        self.assertGreater((sb[1] + sb[3]) / 2.0, 0.6 * H)

    def test_chrome_sport_compact_halo_wings_and_visible_star_head(self):
        import title_forge as tf
        svg, meta, _uid = self.items["chrome_sport"]
        root = ET.fromstring(svg)
        halo = _by_hero_sub(root, "chrome-halo-ring")[0]
        rs = {round(float(c.get("r")), 1) for c in halo.iter()
              if _tag(c) == "circle" and c.get("r")}
        self.assertIn(196.0, rs)
        wr = _by_hero_sub(root, "wing-right")[0]
        wl = _by_hero_sub(root, "wing-left")[0]
        self.assertEqual(wl.get("transform"), "translate(1040,0) scale(-1,1)")
        xs = []
        for p in wr.iter():
            if _tag(p) == "path":
                nums = [float(v) for v in re.findall(r"-?[0-9]+(?:\.[0-9]+)?", p.get("d") or "")]
                xs += nums[0::2]
        self.assertGreater(max(xs), 880.0)
        self.assertLessEqual(max(xs), 945.0, "wings must not explode past the title span")
        self.assertLess(min(xs), 700.0)
        self.assertTrue(_by_hero_sub(root, "echo-star-ring"), "lower-left star-ring echo missing")
        hb = _parse_box(_by_part(root, "hero-motif")[0].get("data-hero-bbox"))
        self.assertGreaterEqual(hb[0], -60.0)
        self.assertLessEqual(hb[2], 1060.0)
        self.assertGreaterEqual(hb[1], -45.0)
        self.assertLessEqual(hb[3], 485.0)
        wand = [p for p in _by_part(root, "hero-prop")
                if p.get("data-hero-prop") == "prop_star_wand"][0]
        spec = [s for s in tf.RICH_STYLE_HERO["chrome_sport"]["props"]
                if s["prop"] == "prop_star_wand"][0]
        head = _prop_head_canvas_bbox("prop_star_wand", "pccs_sky_ribbon", spec, 145)
        last_bb = _glyph_bboxes("chrome_sport", "晴空结绳")[0][-1]
        self.assertLess(_overlap_frac(head, last_bb), 0.05,
                        f"star wand head overlaps last letter: {head} vs {last_bb}")
        self.assertTrue(_inside_box(head, (0.0, 0.0, float(W), float(H))),
                        f"star wand crystal crown outside canvas: {head}")
        wb = _parse_box(wand.get("data-prop-bbox"))
        self.assertGreater((wb[0] + wb[2]) / 2.0, 0.78 * W)
        sp = [p for p in _by_part(root, "rich-prop")
              if p.get("data-prop-id") == "prop_sparkle_gold"][0]
        sb = _parse_box(sp.get("data-prop-bbox"))
        self.assertLess((sb[0] + sb[2]) / 2.0, 0.25 * W)
        self.assertGreater((sb[1] + sb[3]) / 2.0, 0.65 * H)

    def test_retro_extrude_rosette_wax_seal_and_teacup(self):
        svg, meta, _uid = self.items["retro_extrude"]
        root = ET.fromstring(svg)
        hero_prop = _by_part(root, "hero-prop")[0]
        self.assertEqual(hero_prop.get("data-hero-prop"), "prop_rosette_gold")
        bb = _parse_box(hero_prop.get("data-prop-bbox"))
        self.assertLess((bb[0] + bb[2]) / 2.0, 0.10 * W)
        core = meta["title_core_bbox"]
        overlap_w = max(0.0, min(bb[2], core[2]) - max(bb[0], core[0]))
        visible = 1.0 - overlap_w / max(bb[2] - bb[0], 1e-6)
        self.assertGreaterEqual(visible, 0.80,
                                f"rosette wax seal visible only {visible:.2f}")
        rays = _by_hero_sub(root, "sunburst-rays")[0]
        self.assertEqual(len([n for n in rays.iter() if _tag(n) == "path"]), 16)
        tails = _by_hero_sub(root, "ribbon-tails")[0]
        tpaths = [n for n in tails.iter() if _tag(n) == "path"]
        self.assertEqual(len(tpaths), 6, "two swallowtail tails x (under, fill, stripe)")
        ys, xs = [], []
        for p in tpaths:
            nums = [float(v) for v in re.findall(r"-?[0-9]+(?:\.[0-9]+)?", p.get("d") or "")]
            xs += nums[0::2]; ys += nums[1::2]
        rosette_cy = (bb[1] + bb[3]) / 2.0
        self.assertGreater(max(ys), rosette_cy + 100.0, "ribbon tails must hang below rosette")
        self.assertGreater(max(ys), 0.72 * H)
        self.assertLess(max(xs), 0.25 * W, "tails stay in the lower-left corner")
        secs = {p.get("data-prop-id"): _parse_box(p.get("data-prop-bbox"))
                for p in _by_part(root, "rich-prop")}
        tc = secs["prop_teacup"]
        self.assertGreater((tc[0] + tc[2]) / 2.0, 0.8 * W)
        self.assertGreater((tc[1] + tc[3]) / 2.0, 0.64 * H)
        self.assertLess(tc[2] - tc[0], 0.18 * W, "retro teacup must stay small & clear")
        screens = _by_part(root, "halftone-screen")
        self.assertEqual(len(screens), 2)
        inks = {s.get("data-ink") for s in screens}
        self.assertEqual(len(inks), 2)
class TestBilingualMatrixR12(unittest.TestCase):
    """5. 6 styles x 4 PCCS themes x (cn, en) = 48/48 rich cells pass."""

    def test_48_rich_cells_tri_hue_composition_zero_missing(self):
        import title_forge as tf
        cells = 0
        for style, cn, en, sub_cn, sub_en in STYLE_INFO:
            for theme in PCCS_THEMES:
                canon = tf._canonical_theme_key(theme)
                for lang, text, sub in (("cn", cn, sub_cn), ("en", en, sub_en)):
                    with self.subTest(style=style, theme=theme, lang=lang):
                        uid = f"r12mx_{style}_{theme}_{lang}"
                        svg, meta = _gen(style, "rich", "material", theme=theme, text=text,
                                         sub=sub, w=900, h=380, uid=uid)
                        self.assertEqual(meta["missing"], [], f"{style}/{theme}/{lang}")
                        self.assertEqual(meta["bg_tier"], "rich")
                        root = ET.fromstring(svg)
                        self.assertEqual(root.get("data-bg-tier"), "rich")
                        self.assertIn('data-face-chroma-break="tri-hue"', svg)
                        spans = [float(x) for x in re.findall(r'data-chroma-hue-span="([0-9.]+)"', svg)]
                        self.assertTrue(spans and max(spans) >= 25.0, f"{style}/{theme}: span")
                        ids = _ids_strict(svg)
                        xml_ids = [el.get("id") for el in root.iter() if el.get("id")]
                        self.assertEqual(len(xml_ids), len(set(xml_ids)), f"{style}/{theme}: dup ids")
                        self.assertEqual(len(ids), len(xml_ids))
                        missing_refs = sorted(_refs(svg) - set(ids))
                        self.assertTrue(all(m.endswith("_bev") for m in missing_refs),
                                        f"{style}/{theme}: unresolved {missing_refs}")
                        self.assertEqual(_open_strokes(root), [], f"{style}/{theme}: open stroke")
                        vb = _viewbox_box(root)
                        self.assertTrue(_inside_box((0.0, 0.0, 900.0, 380.0), vb))
                        if style == "pixel_bitmap":
                            self.assertNotIn("isolation-matte", svg)
                            self.assertNotIn('data-bg-part="hero-motif"', svg)
                            decor = _by_part(root, "pixel-rich-decor")
                            self.assertEqual(len(decor), 1)
                            self.assertEqual({_tag(n) for n in decor[0].iter()}, {"g", "rect"})
                            self.assertIsNone(meta.get("bg_hero"))
                            self.assertEqual(meta["bg_halftone_screens"], 0)
                            step = float(decor[0].get("data-pixel-step"))
                            ox, oy = [float(v) for v in decor[0].get("data-pixel-origin").split(",")]
                            for n in decor[0].iter():
                                if _tag(n) != "rect":
                                    continue
                                x, y = float(n.get("x")), float(n.get("y"))
                                w, h = float(n.get("width")), float(n.get("height"))
                                self.assertLess(abs((x - ox) / step - round((x - ox) / step)), 0.02)
                                self.assertLess(abs((y - oy) / step - round((y - oy) / step)), 0.02)
                                self.assertLess(abs(w / step - round(w / step)), 0.02)
                                self.assertLess(abs(h / step - round(h / step)), 0.02)
                                self.assertGreaterEqual(x, -0.05); self.assertGreaterEqual(y, -0.05)
                                self.assertLessEqual(x + w, 900.05); self.assertLessEqual(y + h, 380.05)
                        else:
                            heroes = _by_part(root, "hero-motif")
                            self.assertEqual(len(heroes), 1)
                            hb = _parse_box(heroes[0].get("data-hero-bbox"))
                            self.assertTrue(_inside_box(hb, vb), f"{style}/{theme}/{lang}: hero clip")
                            self.assertGreaterEqual((hb[3] - hb[1]) / 380.0, 0.52)
                            props = _by_part(root, "hero-prop") + _by_part(root, "rich-prop")
                            self.assertGreaterEqual(len(props), 2)
                            for p in props:
                                self.assertEqual(p.get("data-prop-theme"), canon)
                                pb = _parse_box(p.get("data-prop-bbox"))
                                self.assertTrue(_inside_box(pb, vb), f"{style}/{theme}: prop clip")
                        cells += 1
        self.assertEqual(cells, 48)

    def test_clean_tier_is_simple_frame_and_outline_ignores_rich(self):
        for style, theme, text, sub in TITLE_CASES:
            with self.subTest(style=style):
                svg, meta = _gen(style, "clean", "material", theme=theme, text=text,
                                 sub=sub, uid=f"r12clean_{style}")
                self.assertEqual(meta["bg_tier"], "clean")
                for banned in ('data-bg-tier="rich"', 'data-bg-part="hero-motif"',
                               'data-bg-part="pixel-rich-decor"',
                               'data-bg-part="rich-prop"', 'data-bg-part="halftone-field"',
                               "isolation-matte"):
                    self.assertNotIn(banned, svg, f"{style}: clean bg must stay simple")
                self.assertEqual(meta["missing"], [])
                self.assertIn('data-face-chroma-break="tri-hue"', svg)
        svg, meta = _gen("pixel_bitmap", "clean", "outline", uid="r12outline_px")
        for banned in ("Gradient", "<pattern", "<filter", "<text", "isolation-matte"):
            self.assertNotIn(banned, svg)
        colors = set(re.findall(r'(?:fill|stroke)="(#[0-9A-Fa-f]{3,6})"', svg))
        self.assertTrue(colors <= {"#FFFFFF", "#111111"}, f"outline colors {colors}")
        self.assertEqual(_open_strokes(ET.fromstring(svg)), [])


class TestPresetsAndCliR12(unittest.TestCase):
    """6. CLI preset contract declares the new R12 compositions."""

    def test_list_presets_declares_r12_rich_contract(self):
        import json
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "title_forge.py"), "--list-presets"],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
        data = json.loads(proc.stdout)
        self.assertEqual(data["bg_tiers"], ["clean", "rich"])
        hero = data["rich_bg_hero"]
        self.assertEqual(hero["pixel_bitmap"]["vector"], "pixel-royal-emblem")
        self.assertEqual(data["rich_bg_hero_props"]["pixel_bitmap"], [])
        self.assertEqual(data["rich_bg_props"]["pixel_bitmap"], [])
        self.assertEqual(data["rich_bg_halftone_screens"]["pixel_bitmap"], 0)
        self.assertEqual(data["rich_bg_screen_angles"]["pixel_bitmap"], [])
        self.assertEqual(data["rich_bg_hero_props"]["sticker_script"], ["prop_bow_red"])
        self.assertEqual(data["rich_bg_hero_props"]["bubble_candy"], ["prop_wand_heart"])
        self.assertEqual(data["rich_bg_hero_props"]["block_checker"], ["prop_ribbon_pastel"])
        self.assertEqual(data["rich_bg_hero_props"]["chrome_sport"],
                         ["prop_chrome_star_ring", "prop_star_wand"])
        self.assertEqual(data["rich_bg_hero_props"]["retro_extrude"], ["prop_rosette_gold"])


if __name__ == "__main__":
    unittest.main()
