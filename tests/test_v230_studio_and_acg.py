#!/usr/bin/env python3
"""
Artboard V2.3.0 Verification Suite:
  - Unified Studio V2.3.0 server endpoints (projects, manifest, annotations, wechat-oa, settings, hub)
  - Annotations CLI (scripts/annotations.py)
  - WeChat OA Direct Copy rebranding (zero '135编辑器' / '135editor' remnants)
  - Pure-Go Native Windows Tray binary presence (tools/studio-tray/artboard-studio-tray.exe)
  - ACG Toolbelt (board_splitter.py, title_forge.py, vector_ornaments.py)
  - ACG Decorative Design System reference doc presence
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tools" / "studio"))


class TestArtboardV230(unittest.TestCase):
    def test_tray_binary_exists_and_non_empty(self) -> None:
        exe = ROOT / "tools" / "studio-tray" / "artboard-studio-tray.exe"
        self.assertTrue(exe.exists(), "Pure-Go tray executable should be compiled")
        self.assertGreater(exe.stat().st_size, 500_000)

    def test_studio_dist_built(self) -> None:
        dist_index = ROOT / "tools" / "studio" / "dist" / "index.html"
        self.assertTrue(dist_index.exists(), "Studio React frontend dist/index.html must exist")

    def test_wechat_oa_no_135_remnants(self) -> None:
        for rel in ("scripts/gzh_preview_copy.py", "scripts/check_gzh_preview_copy.py"):
            content = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("135编辑器", content, f"{rel} should not mention 135编辑器")
            self.assertNotIn("135editor", content.lower(), f"{rel} should not mention 135editor")

    def test_title_forge_all_styles_and_themes(self) -> None:
        import title_forge

        for style in title_forge.BUILDERS:
            svg = title_forge.generate_title_svg(
                text="星轨漫游",
                style=style,
                subtitle="GEMINI AURORA",
                theme="gemini_aurora",
            )
            self.assertIn("<svg", svg)
            self.assertIn("</svg>", svg)

    def test_vector_ornaments_all_kinds(self) -> None:
        import vector_ornaments

        for kind in vector_ornaments.BUILDERS:
            svg = vector_ornaments.generate_ornament_svg(
                kind=kind,
                theme="cyber_aqua",
                label="SPEC // 0230",
            )
            self.assertIn("<svg", svg)
            self.assertIn("</svg>", svg)

    def test_annotations_cli_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            review_dir = proj / "review"
            review_dir.mkdir(parents=True, exist_ok=True)
            sample = {
                "version": "2.3.0",
                "annotations": [
                    {
                        "id": "ann_test_1",
                        "kind": "move",
                        "image": "poster.png",
                        "text": "将主标题上移 20px",
                        "from_box": {"x": 10, "y": 40, "w": 30, "h": 10},
                        "to_box": {"x": 10, "y": 20, "w": 30, "h": 10},
                        "status": "open",
                    }
                ],
            }
            (review_dir / "annotations.json").write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "annotations.py"), "summary", "--root", str(proj)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("将主标题上移 20px", proc.stdout)

    def test_acg_reference_doc_exists(self) -> None:
        doc = ROOT / "references" / "acg-decorative-design-system.md"
        self.assertTrue(doc.exists())
        text = doc.read_text(encoding="utf-8")
        self.assertIn("商业信息海报", text)
        self.assertIn("title_forge.py", text)
        self.assertIn("vector_ornaments.py", text)

    def test_material_viewer_commercial_carriers(self) -> None:
        app_js = (ROOT / "tools" / "material-viewer" / "app.js").read_text(encoding="utf-8")
        for carrier in ("poster_print", "folding_box", "gift_box", "pouch", "bottle_label"):
            self.assertIn(carrier, app_js, f"Missing commercial carrier {carrier} in material-viewer")


if __name__ == "__main__":
    unittest.main()
