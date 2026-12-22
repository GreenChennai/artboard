# -*- coding: utf-8 -*-
"""V2.4 V9 Stylized Title Engine + OKLCH Harmonic System + Gradient Shader unit tests."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import acg_color as ac
import gradient_engine as ge
import title_forge as tf
import _title_v9 as tv9


class TestV24ColorAndGradientShaders(unittest.TestCase):
    def test_derive_harmonic_system_modes_and_contrast(self):
        for mode, seeds in (
            ("sweet_editorial", ["#F06584", "#FFD6E1"]),
            ("pop_rock", ["#FF5A8A", "#3BC8D6"]),
            ("nocturnal_holo", ["#A69EFF", "#69E6FF"]),
            ("airy_craft", ["#58C4F0", "#FF8FA0"]),
        ):
            res = ac.derive_harmonic_system(seeds, mode=mode)
            self.assertTrue(res["ok"])
            self.assertEqual(res["mode"], mode)
            # Never pure harsh #000000 chromatic ink
            self.assertNotEqual(res["chrome"]["chromatic_ink"].upper(), "#000000")
            self.assertTrue(res["contrast_report"]["passes_4role_contract"], (mode, res["contrast_report"]))
            self.assertEqual(len(res["gradients"]["iridescent_foil"]), 6)

    def test_gradient_engine_material_shaders(self):
        shaders = ge.list_shaders()
        self.assertGreaterEqual(len(shaders), 8)
        for sid in ("iridescent_foil", "chrome_horizon", "candy_gloss", "nocturnal_twilight", "pastel_veil"):
            art = ge.generate_artifact(shader=sid, fmt="css")
            self.assertTrue(art["ok"])
            self.assertIn("gradient(", art["css"])
        # Ensure original 28 presets contract is preserved
        self.assertEqual(len(ge.list_presets()), 28)


class TestV24TitleV9(unittest.TestCase):
    def test_all_10_archetypes_valid_svg_and_no_external_urls(self):
        samples = [
            ("holo_jelly", "Yuki no Sei", "HOLOGRAPHIC EDITION"),
            ("chrome_sport", "FLARE 2099", "CYBER STAGE"),
            ("sticker_script", "MIDNIGHT", "午夜茶话"),
            ("bubble_candy", "蜜糖可颂猫", "CROISSANT CAFE"),
            ("pop_cutout", "NEON BEAT", "STREET IDOL"),
            ("retro_extrude", "Wind Cafe", "COFFEE HOUSE"),
            ("block_checker", "LIVING", "WELCOME"),
            ("calligraphic_neon", "Electronic Butterfly", "机械心脏"),
            ("pixel_bitmap", "CYBER NEKO 2099", "ARCADE"),
            ("cross_stitch", "Lily Letter", "BOTANICAL"),
        ]
        for style, text, sub in samples:
            svg, meta = tf.generate_title_art(text, style=style, subtitle=sub, engine="v9", width=960, height=380)
            root = ET.fromstring(svg)
            self.assertEqual(root.attrib.get("data-engine"), "v9", style)
            self.assertEqual(root.attrib.get("data-style"), style)
            svg_no_ns = svg.replace("http://www.w3.org/2000/svg", "")
            self.assertNotIn("http://", svg_no_ns)
            self.assertNotIn("https://", svg_no_ns)
            self.assertTrue(meta["quality_gates"]["zero_raster_clipart"])

    def test_case_hygiene_no_allcaps_cursive(self):
        svg, meta = tf.generate_title_art("MIDNIGHT", style="sticker_script", engine="v9")
        self.assertEqual(meta["text_rendered"], "Midnight")
        self.assertTrue(meta["case_normalized"])
        self.assertIn('data-case-normalized="true"', svg)

    def test_long_cjk_smart_two_line_lockup(self):
        svg, meta = tf.generate_title_art("星穹铁道银河列车终", style="chrome_sport", engine="v9")
        self.assertTrue(meta["two_line"])
        self.assertIn('data-two-line="true"', svg)

    def test_pixel_word_space_preserved(self):
        svg, meta = tf.generate_title_art("CYBER NEKO 2099", style="pixel_bitmap", engine="v9")
        self.assertTrue(meta["word_space_integrity"])
        self.assertIn('shape-rendering="crispEdges"', svg)

    def test_calligraphic_neon_has_no_sticker_border(self):
        svg, _meta = tf.generate_title_art("Magnetic", style="calligraphic_neon", engine="v9")
        self.assertNotIn("_outer_sticker", svg)
        self.assertIn("_neon_bloom", svg)

    def test_cli_new_v9_flags(self):
        p = subprocess.run(
            [sys.executable, str(SCRIPTS / "title_forge.py"),
             "--text", "深海月光水母", "--style", "holo_jelly",
             "--subtitle", "ABYSSAL JELLY", "--composition", "floating", "--fg-props", "vector"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        ET.fromstring(p.stdout)


if __name__ == "__main__":
    unittest.main()
