"""Tests for V2.2.4 dynamic context_engine.py, hot-swap diff patching, and compliance removal."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "scripts" / "context_engine.py"


def run_engine(*args: str) -> tuple[int, str, str]:
    r = subprocess.run(
        [sys.executable, str(ENGINE), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )
    return r.returncode, r.stdout, r.stderr


class TestContextEngineV224(unittest.TestCase):
    def test_compliance_assets_removed(self) -> None:
        self.assertFalse((ROOT / "scripts" / "check_compliance.py").exists())
        self.assertFalse((ROOT / "data" / "registries" / "compliance-rules.json").exists())
        self.assertFalse((ROOT / "references" / "compliance" / "ad-law-advisory.md").exists())
        self.assertTrue((ROOT / "references" / "platform-print-specs.md").exists())
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("check_compliance", skill)
        self.assertNotIn("广告法", skill)
        self.assertIn("context_engine.py", skill)

    def test_compile_and_copy_fonts(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            state_path = Path(d) / "state.json"
            font_dir = Path(d) / "fonts"
            rc, out, err = run_engine(
                "compile",
                "--brief", "2026独立音乐与数字艺术节主视觉海报",
                "--format", "poster",
                "--size", "1080x1440",
                "--style", "先锋音乐暗场",
                "--assets", "photo,logo,qr",
                "--copy-fonts", str(font_dir),
                "--state", str(state_path),
                "--json",
            )
            self.assertEqual(rc, 0, err)
            data = json.loads(out)
            self.assertTrue(data["ok"])
            self.assertEqual(data["format"], "poster")
            self.assertEqual(data["size"], "1080x1440")
            self.assertEqual(data["style_profile"], "music-digital-art")
            self.assertIn("qr", data["tools"])
            self.assertGreaterEqual(len(data["copied_fonts"]), 2)
            for fp in data["copied_fonts"]:
                self.assertTrue(Path(fp).exists())
            self.assertLess(data["estimated_tokens"], 2200)
            self.assertTrue(state_path.exists())

    def test_hot_swap_patch_saves_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            state_path = Path(d) / "state.json"
            rc1, _, err1 = run_engine(
                "compile",
                "--brief", "科技新品发布会海报",
                "--format", "poster",
                "--size", "1080x1440",
                "--style", "科技简约风",
                "--assets", "photo,qr",
                "--state", str(state_path),
                "--json",
            )
            self.assertEqual(rc1, 0, err1)

            # Full style + format switch: tech minimal poster -> steampunk retro gzh_long
            rc2, out2, err2 = run_engine(
                "patch",
                "--state", str(state_path),
                "--style", "蒸汽朋克复古风",
                "--format", "gzh_long",
                "--json",
            )
            self.assertEqual(rc2, 0, err2)
            p = json.loads(out2)
            self.assertTrue(p["ok"])
            self.assertEqual(p["turn"], 2)
            self.assertEqual(p["format"], "gzh_long")
            self.assertEqual(p["size"], "640x2400")
            self.assertEqual(p["style_profile"], "steampunk-retro")
            self.assertIn("style", p["changed_fields"])
            self.assertIn("format", p["changed_fields"])
            self.assertGreater(p["saved_pct"], 20.0)
            self.assertIn("[REVOKE", p["prompt"])
            self.assertIn("[INJECT", p["prompt"])
            self.assertIn("--width 640 --height 2400", p["prompt"])

            # Single-dimension patch (mood only) should save even more (>60%)
            rc3, out3, err3 = run_engine(
                "patch",
                "--state", str(state_path),
                "--mood", "神秘暗黑",
                "--json",
            )
            self.assertEqual(rc3, 0, err3)
            p3 = json.loads(out3)
            self.assertEqual(p3["changed_fields"], ["mood"])
            self.assertGreater(p3["saved_pct"], 50.0)


if __name__ == "__main__":
    unittest.main()
