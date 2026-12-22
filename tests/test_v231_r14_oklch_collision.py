# -*- coding: utf-8 -*-
"""R14 unit tests: OKLCH luminous pastel engine, alpha-SDF collision layout, face-texture, emblem_wrap."""
from __future__ import annotations
import sys
import unittest
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import title_forge as tf
import _collision_layout as cl


class TestOklchAndFaceTextureR14(unittest.TestCase):
    def test_oklch_roundtrip_and_gamut_clip(self):
        for hx in ("#E5A8EF", "#92F0DC", "#E47285", "#79CEE8", "#453C54"):
            L, C, h = tf._hex_to_oklch(hx)
            rt = tf._oklch_to_hex(L, C, h)
            r0, g0, b0 = int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16)
            r1, g1, b1 = int(rt[1:3], 16), int(rt[3:5], 16), int(rt[5:7], 16)
            self.assertLessEqual(max(abs(r0 - r1), abs(g0 - g1), abs(b0 - b1)), 2, hx)
        # Extreme chroma must clip cleanly to valid hex
        clipped = tf._oklch_to_hex(0.84, 0.45, 320.0)
        self.assertRegex(clipped, r"^#[0-9A-F]{6}$")

    def test_no_dangling_bev_and_face_textures(self):
        for ftex in ("auto", "clean", "lattice", "silk", "sparkle"):
            svg, _ = tf.generate_title_art("星辉甜点", style="block_checker", face_texture=ftex, width=860, height=300)
            self.assertNotIn("_bev)", svg)
            self.assertIn('data-color-space="oklch-luminous-pastel"', svg)

    def test_emblem_wrap_and_font_pairing_matrix(self):
        self.assertIn("emblem_wrap", tf.TITLE_LAYOUTS)
        self.assertTrue(hasattr(tf, "FONT_PAIRING_MATRIX"))
        self.assertGreaterEqual(len(tf.FONT_PAIRING_MATRIX), 4)
        svg, _ = tf.generate_title_art("ROYAL CLUB", style="sticker_script", layout="emblem_wrap", bg_tier="rich")
        self.assertIn('data-layout="emblem_wrap"', svg)
        self.assertNotIn("<line ", svg)


class TestAlphaSdfCollisionR14(unittest.TestCase):
    def test_solve_fg_placement_and_face_avoidance(self):
        H, W = 300, 700
        host = np.zeros((H, W), dtype=bool)
        host[90:210, 140:560] = True
        prop = np.zeros((80, 80), dtype=bool)
        yy, xx = np.ogrid[:80, :80]
        prop[(xx - 40) ** 2 + (yy - 40) ** 2 <= 34 ** 2] = True
        face_boxes = [(430, 10, 680, 170)]
        res = cl.solve_fg_placement(
            host,
            [
                {"id": "p1", "mask": prop, "target_w": 90.0, "rot": -12.0, "anchor": "tl", "target_ratio": 0.055},
                {"id": "p2", "mask": prop, "target_w": 90.0, "rot": 10.0, "anchor": "tr", "target_ratio": 0.055},
            ],
            face_avoid_boxes=face_boxes,
        )
        self.assertEqual(res["face_overlap_px"], 0)
        self.assertGreaterEqual(res["union_overlap_ratio"], 0.04)
        self.assertLessEqual(res["union_overlap_ratio"], 0.22)
        self.assertLessEqual(res["core_overlap_ratio"], 0.08)
        dbg_img = cl.render_collision_debug(res, face_avoid_boxes=face_boxes)
        self.assertEqual(dbg_img.size, (W, H))

    def test_floating_composition_no_banner_and_prop_separation(self):
        # composition="floating" must omit rectangular banner plaques while keeping floating title + props
        svg, _ = tf.generate_title_art(
            "GOLDEN GLOW",
            style="retro_extrude",
            layout="vintage_poster",
            composition="floating",
            width=960,
            height=340,
        )
        self.assertIn('data-layout="vintage_poster"', svg)
        self.assertNotIn("banner-plaque", svg)
        # Bilingual hero must separate CJK subtitle cleanly below Latin
        svg_bi, _ = tf.generate_title_art(
            "STARRY NIGHT 星夜",
            style="chrome_sport",
            layout="bilingual_hero",
            composition="floating",
            width=960,
            height=320,
        )
        self.assertIn('data-layout="bilingual_hero"', svg_bi)
        # Inter-prop centroid separation: two props must not stack onto the same corner
        H, W = 300, 700
        host = np.zeros((H, W), dtype=bool)
        host[90:210, 140:560] = True
        prop = np.zeros((70, 70), dtype=bool)
        yy, xx = np.ogrid[:70, :70]
        prop[(xx - 35) ** 2 + (yy - 35) ** 2 <= 28 ** 2] = True
        res = cl.solve_fg_placement(
            host,
            [
                {"id": "a", "mask": prop, "target_w": 75.0, "rot": -10.0, "anchor": "tl", "target_ratio": 0.05},
                {"id": "b", "mask": prop, "target_w": 75.0, "rot": 10.0, "anchor": "bl", "target_ratio": 0.05},
            ],
        )
        p0, p1 = res["placements"][0], res["placements"][1]
        dist = float(np.hypot(p0["cx"] - p1["cx"], p0["cy"] - p1["cy"]))
        self.assertGreater(dist, 75.0, f"Props stacked too close: dist={dist:.1f}")


if __name__ == "__main__":
    unittest.main()
