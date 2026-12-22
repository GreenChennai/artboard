# -*- coding: utf-8 -*-
"""R15 unit tests: strict evidence semantics, 3-control calibration, per-glyph/counter collision,
multi-candidate zero-overlap solver, strict SVG path closure, and true frameless floating mode."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import _evidence_schema as es
import _collision_layout as cl
import title_forge as tf


class TestEvidenceSchemaR15(unittest.TestCase):
    def test_unknown_and_not_applicable_cannot_hold_numeric_value(self):
        m_unk = es.make_metric(None, "unknown", unit="px", reason="missing_annotation")
        self.assertIsNone(m_unk["value"])
        self.assertEqual(m_unk["kind"], "unknown")
        m_na = es.make_metric(None, "not_applicable", unit="px", reason="no_character")
        self.assertIsNone(m_na["value"])
        self.assertEqual(m_na["kind"], "not_applicable")
        with self.assertRaises(ValueError):
            es.make_metric(0, "unknown", unit="px")
        with self.assertRaises(ValueError):
            es.make_metric(0, "not_applicable", unit="px")

    def test_unreviewed_blind_review_defaults(self):
        br = es.make_unreviewed_blind_review()
        self.assertEqual(br["status"], "not_reviewed")
        self.assertEqual(br["kind"], "human_review")
        self.assertIsNone(br["score"])
        self.assertIsNone(br["reviewer"])

    def test_strict_svg_closed_path_inspection(self):
        svg_open = (
            '<svg xmlns="http://www.w3.org/2000/svg" data-composition="floating">'
            '<g data-layer="fg">'
            '<path id="p1" d="M 0 0 L 10 10 L 20 0" fill="#ff0000"/>'
            '<path id="p2" d="M 0 0 L 10 10 Z"/>'
            '</g></svg>'
        )
        res = es.inspect_svg_closed_paths(svg_open)
        self.assertEqual(res["fg_open_subpaths"], 1)
        self.assertEqual(res["fg_open_total"], 1)
        # Missing color-space attribute must return None + unknown, NEVER silent oklch fallback!
        self.assertIsNone(res["color_space_attr"])
        self.assertEqual(res["color_space_kind"], "unknown")
        self.assertEqual(res["composition_attr"], "floating")


class TestThreeControlCalibrationAndPerGlyphR15(unittest.TestCase):
    def _make_hollow_glyph(self, H=200, W=400, x0=60, x1=160, y0=50, y1=150):
        m = np.zeros((H, W), dtype=bool)
        m[y0:y1, x0:x1] = True
        # Carve an enclosed counter (字腔) inside the glyph
        m[y0 + 25:y1 - 25, x0 + 25:x1 - 25] = False
        return m

    def test_three_control_face_protection_calibration(self):
        """R14 Audit Section 5 Gate 2: verify positive occlusion, annotated 0px, unknown, and N/A."""
        H, W = 200, 400
        g1 = self._make_hollow_glyph(H, W, 60, 160, 50, 150)
        g2 = self._make_hollow_glyph(H, W, 220, 320, 50, 150)
        title_face = g1 | g2

        prop_over_face = np.zeros((H, W), dtype=bool)
        prop_over_face[10:60, 330:380] = True
        face_box = [(335, 15, 390, 70)]

        # Control 1: Known positive occlusion -> positive px, measured
        m_pos = cl.measure_final_composite_masks(
            title_face,
            [{"id": "p_occ", "mask": prop_over_face}],
            glyph_masks=[{"index": 0, "char": "口", "mask": g1}, {"index": 1, "char": "日", "mask": g2}],
            face_avoid_boxes=face_box,
            has_character=True,
            has_face_annotation=True,
        )
        self.assertEqual(m_pos["face_protection_overlap_px"]["kind"], "measured")
        self.assertGreater(m_pos["face_protection_overlap_px"]["value"], 0)
        self.assertEqual(m_pos["core_overlap_ratio"]["kind"], "proxy_test")
        self.assertIn("proxy_limitation", m_pos["core_overlap_ratio"])

        # Control 2: Valid annotation with zero intersection -> 0 px, measured
        prop_safe = np.zeros((H, W), dtype=bool)
        prop_safe[140:180, 10:50] = True
        m_zero = cl.measure_final_composite_masks(
            title_face,
            [{"id": "p_safe", "mask": prop_safe}],
            face_avoid_boxes=face_box,
            has_character=True,
            has_face_annotation=True,
        )
        self.assertEqual(m_zero["face_protection_overlap_px"]["kind"], "measured")
        self.assertEqual(m_zero["face_protection_overlap_px"]["value"], 0)

        # Control 3: Missing face annotation -> None, unknown (NEVER 0!)
        m_unk = cl.measure_final_composite_masks(
            title_face,
            [{"id": "p_safe", "mask": prop_safe}],
            has_character=True,
            has_face_annotation=False,
        )
        self.assertEqual(m_unk["face_protection_overlap_px"]["kind"], "unknown")
        self.assertIsNone(m_unk["face_protection_overlap_px"]["value"])

        # Control 4: No character in frame -> None, not_applicable
        m_na = cl.measure_final_composite_masks(
            title_face,
            [{"id": "p_safe", "mask": prop_safe}],
            has_character=False,
            has_face_annotation=False,
        )
        self.assertEqual(m_na["face_protection_overlap_px"]["kind"], "not_applicable")
        self.assertIsNone(m_na["face_protection_overlap_px"]["value"])

    def test_counter_and_per_glyph_worst_detection(self):
        H, W = 200, 400
        g1 = self._make_hollow_glyph(H, W, 60, 160, 50, 150)
        g2 = self._make_hollow_glyph(H, W, 220, 320, 50, 150)
        title_face = g1 | g2
        # Plug g1's counter completely
        plug = np.zeros((H, W), dtype=bool)
        plug[70:130, 80:140] = True
        m = cl.measure_final_composite_masks(
            title_face,
            [{"id": "plug", "mask": plug}],
            glyph_masks=[{"index": 0, "char": "口", "mask": g1}, {"index": 1, "char": "日", "mask": g2}],
            has_character=False,
        )
        self.assertGreater(m["counter_overlap_ratio"]["value"], 0.40)
        self.assertEqual(m["worst_glyph_overlap_ratio"]["glyph_char"], "口")
        self.assertGreater(m["worst_glyph_overlap_ratio"]["value"], 0.10)

    def test_multi_candidate_solver_allows_zero_props_and_explains_choice(self):
        H, W = 260, 620
        host = np.zeros((H, W), dtype=bool)
        host[80:180, 120:500] = True
        prop = np.zeros((70, 70), dtype=bool)
        prop[5:65, 5:65] = True
        res = cl.solve_fg_placement_candidates(
            host,
            [
                {"id": "p1", "mask": prop, "target_w": 70.0, "anchor": "tl"},
                {"id": "p2", "mask": prop, "target_w": 70.0, "anchor": "br"},
            ],
            has_character=False,
            prefer_clean=True,
        )
        self.assertEqual(res["selected_candidate_id"], "zero_props")
        self.assertEqual(len(res["selected"]["placements"]), 0)
        self.assertGreaterEqual(len(res["candidates"]), 4)
        self.assertEqual(res["face_overlap_status"], "not_applicable")


class TestTitleForgeFloatingAndMetadataR15(unittest.TestCase):
    def test_floating_composition_is_preserved_and_frameless(self):
        svg, meta = tf.generate_title_art(
            "SKY RIBBON",
            style="sticker_script",
            layout="standard",
            composition="floating",
            bg_tier="clean",
            fg_props="none",
            width=860,
            height=300,
            seed=42,
        )
        self.assertEqual(meta["composition"], "floating")
        self.assertIn('data-composition="floating"', svg)
        self.assertNotIn('data-layer="bg"', svg)
        self.assertNotIn('data-fg-part="interleave-prop"', svg)
        self.assertGreater(len(meta["glyph_geometries"]), 5)
        self.assertEqual(meta["color_space"], "oklch-luminous-pastel")
        svg_audit = es.inspect_svg_closed_paths(svg)
        self.assertEqual(svg_audit["fg_open_total"], 0)
        self.assertFalse(svg_audit["dangling_bev_ref"])

    def test_script_aware_pose_dampens_cursive_rotation(self):
        import random
        p_normal = tf._style_pose("sticker_script", 0, 8, "A", random.Random(1), font_name="english-baloo-2")
        p_cursive = tf._style_pose("sticker_script", 0, 8, "A", random.Random(1), font_name="english-pacifico")
        self.assertLess(abs(p_cursive["rot"]), abs(p_normal["rot"]) * 0.5)


if __name__ == "__main__":
    unittest.main()
