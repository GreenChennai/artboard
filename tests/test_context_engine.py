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

    def test_v227_dual_track_routing(self) -> None:
        # 1. Fast track recommended for simple commercial poster
        rc_f, out_f, err_f = run_engine(
            "route",
            "--brief", "咖啡店夏日新品海报",
            "--format", "poster",
            "--style", "现代商业海报",
            "--mode", "fast",
            "--json",
        )
        self.assertEqual(rc_f, 0, err_f)
        df = json.loads(out_f)
        self.assertTrue(df["ok"])
        self.assertEqual(df["recommended_track"], "fast")

        # 2. Deep track auto-detected for ACG laser ticket & pure SVG painting
        rc_a, out_a, err_a = run_engine(
            "route",
            "--brief", "第五人格同人 70x210mm 双面逆向银镭射票",
            "--format", "acg_merch",
            "--style", "二次元同人",
            "--json",
        )
        self.assertEqual(rc_a, 0, err_a)
        da = json.loads(out_a)
        self.assertEqual(da["recommended_track"], "deep")
        hb_paths = [h["path"] for h in da["handbooks"]]
        self.assertIn("references/formats/acg-merch.md", hb_paths)
        self.assertIn("references/styles/acg-doujin.md", hb_paths)

        # 3. Compile --mode deep emits handbook reading list
        rc_d, out_d, err_d = run_engine(
            "compile",
            "--mode", "deep",
            "--brief", "纯 SVG 笔触复刻蒙娜丽莎油画",
            "--format", "svg_painting",
            "--json",
        )
        self.assertEqual(rc_d, 0, err_d)
        dd = json.loads(out_d)
        self.assertEqual(dd["track"], "deep")
        self.assertIn("references/svg-brushstroke-painting.md", dd["deep_handbooks"])
        self.assertIn("深度分册路由", dd["prompt"])


if __name__ == "__main__":
    unittest.main()
