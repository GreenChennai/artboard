"""Tests for V2.2.7 scripts/svg_painter.py (paint / compose / verify)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "svg_painter.py"
LAYER_IDS = [
    "pass-0-underpainting",
    "pass-1-atmosphere",
    "pass-2-masses",
    "pass-3-sfumato",
    "pass-4-details",
]


def run_painter(*args: str) -> tuple[int, str, str]:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )
    return result.returncode, result.stdout, result.stderr


def last_json(stdout: str) -> dict:
    lines = [line for line in stdout.splitlines() if line.strip()]
    if not lines:
        raise AssertionError(f"stdout 为空，无法解析 JSON: {stdout!r}")
    return json.loads(lines[-1])


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def make_reference_image(path: Path) -> None:
    """生成一张有明确形体、明暗与材质分区的临时参考图。"""
    image = Image.new("RGB", (360, 480), (208, 188, 158))
    draw = ImageDraw.Draw(image)
    draw.ellipse((108, 112, 252, 306), fill=(154, 112, 78))       # 头部
    draw.ellipse((140, 176, 172, 198), fill=(70, 44, 30))         # 眼
    draw.ellipse((188, 176, 220, 198), fill=(70, 44, 30))
    draw.rectangle((76, 300, 284, 472), fill=(46, 66, 84))        # 衣身
    draw.ellipse((60, 38, 132, 110), fill=(234, 214, 168))        # 背景光源
    draw.polygon([(0, 470), (118, 350), (240, 470)], fill=(72, 90, 60))
    image.save(path)


class TestCompose(unittest.TestCase):
    def test_compose_generates_valid_five_layer_svg(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "still_life.svg"
            rc, stdout, stderr = run_painter(
                "compose", "--preset", "still-life", "--out", str(out),
                "--width", "320", "--height", "420", "--strokes", "700",
                "--jitter", "0.10", "--atmosphere", "0.20", "--seed", "7",
            )
            self.assertEqual(rc, 0, stderr or stdout)
            data = last_json(stdout)
            self.assertTrue(data["ok"], data)
            self.assertEqual(data["preset"], "still-life")
            self.assertEqual(data["strokes"], 700)
            self.assertEqual(sum(data["passes"].values()), 700)
            self.assertEqual(list(data["passes"]), LAYER_IDS)
            self.assertEqual(data["palette"], "auto")
            self.assertTrue(data["ground"].startswith("#"))
            self.assertTrue(out.is_file())

            raw = out.read_text(encoding="utf-8")
            root = ET.fromstring(raw)
            self.assertEqual(local(root.tag), "svg")
            self.assertNotIn("image", raw.lower().replace("image/", ""))
            groups = [el for el in list(root) if local(el.tag) == "g"]
            self.assertEqual([g.get("id") for g in groups], LAYER_IDS)
            paths = [el for el in root.iter() if local(el.tag) == "path"]
            self.assertEqual(len([p for p in paths if p.get("d")]), 700)

            rc_v, out_v, err_v = run_painter(
                "verify", str(out), "--min-strokes", "700")
            self.assertEqual(rc_v, 0, err_v or out_v)
            verified = last_json(out_v)
            self.assertTrue(verified["ok"], verified)
            self.assertEqual(verified["strokes"], 700)
            self.assertEqual(verified["layers"], 5)
            self.assertGreaterEqual(verified["unique_colors"], 24)

    def test_compose_rejects_unknown_preset(self) -> None:
        rc, _stdout, stderr = run_painter(
            "compose", "--preset", "not-a-preset", "--out", "unused.svg")
        self.assertEqual(rc, 2)
        self.assertIn("invalid choice", stderr)


class TestPaint(unittest.TestCase):
    def test_paint_from_temp_image_renders_six_hundred_plus_strokes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / "ref_study.png"
            out = Path(tmp) / "painted.svg"
            make_reference_image(ref)

            rc, stdout, stderr = run_painter(
                "paint", "--in", str(ref), "--out", str(out),
                "--width", "320", "--height", "420", "--strokes", "660",
                "--palette", "renaissance", "--jitter", "0.09",
                "--atmosphere", "0.30", "--seed", "11",
            )
            self.assertEqual(rc, 0, stderr or stdout)
            data = last_json(stdout)
            self.assertTrue(data["ok"], data)
            self.assertEqual(data["strokes"], 660)
            self.assertGreaterEqual(data["strokes"], 600)
            self.assertEqual(sum(data["passes"].values()), 660)
            self.assertEqual(list(data["passes"]), LAYER_IDS)
            self.assertEqual(data["palette"], "renaissance")
            self.assertEqual(data["palette_colors"], 46)
            self.assertGreater(data["bytes"], 0)
            self.assertTrue(out.is_file())

            raw = out.read_text(encoding="utf-8")
            root = ET.fromstring(raw)
            self.assertEqual(local(root.tag), "svg")
            self.assertIn("ref_study", "".join(
                el.text or "" for el in root.iter() if local(el.tag) == "title"))
            groups = [el for el in list(root) if local(el.tag) == "g"]
            self.assertEqual([g.get("id") for g in groups], LAYER_IDS)
            paths = [el for el in root.iter() if local(el.tag) == "path"]
            self.assertEqual(len([p for p in paths if p.get("d")]), 660)
            self.assertNotIn("<image", raw.lower())
            self.assertNotIn("base64", raw.lower())
            self.assertNotIn("data:image/", raw.lower())

            rc_v, out_v, err_v = run_painter(
                "verify", str(out), "--min-strokes", "600")
            self.assertEqual(rc_v, 0, err_v or out_v)
            verified = last_json(out_v)
            self.assertTrue(verified["ok"], verified)
            self.assertEqual(verified["strokes"], 660)
            self.assertEqual(verified["layer_ids"], LAYER_IDS)
            self.assertEqual(verified["issues"], [])

    def test_paint_is_deterministic_for_same_seed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / "ref.png"
            a = Path(tmp) / "a.svg"
            b = Path(tmp) / "b.svg"
            make_reference_image(ref)
            base = [
                "paint", "--in", str(ref), "--width", "240", "--height", "320",
                "--strokes", "600", "--palette", "ukiyoe",
                "--jitter", "0.05", "--atmosphere", "0.15", "--seed", "99",
            ]
            rc_a, out_a, err_a = run_painter(*base, "--out", str(a))
            rc_b, out_b, err_b = run_painter(*base, "--out", str(b))
            self.assertEqual(rc_a, 0, err_a or out_a)
            self.assertEqual(rc_b, 0, err_b or out_b)
            self.assertEqual(a.read_bytes(), b.read_bytes())


class TestVerifyInjectionRedLines(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        cls.base_svg = cls.tmp / "base.svg"
        rc, stdout, stderr = run_painter(
            "compose", "--preset", "landscape", "--out", str(cls.base_svg),
            "--width", "320", "--height", "420", "--strokes", "700",
            "--seed", "5",
        )
        if rc != 0:
            raise AssertionError(f"生成基准 SVG 失败: {stderr or stdout}")
        cls.base_raw = cls.base_svg.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def _inject_and_verify(self, name: str, fragment: str,
                           expected_code: str) -> None:
        self.assertIn("</svg>", self.base_raw)
        injected = self.tmp / f"injected_{name}.svg"
        injected.write_text(
            self.base_raw.replace("</svg>", fragment + "\n</svg>", 1),
            encoding="utf-8",
        )
        rc, stdout, stderr = run_painter("verify", str(injected))
        self.assertNotEqual(rc, 0, f"注入 {name} 后 verify 不应通过")
        data = last_json(stdout)
        self.assertFalse(data["ok"], data)
        self.assertEqual(data["error"], "VERIFY_FAILED")
        codes = {issue["code"] for issue in data["issues"]}
        self.assertIn(expected_code, codes, data)
        self.assertTrue(stderr == "" or stderr.strip())

    def test_verify_accepts_clean_baseline(self) -> None:
        rc, stdout, stderr = run_painter(
            "verify", str(self.base_svg), "--min-strokes", "700")
        self.assertEqual(rc, 0, stderr or stdout)
        data = last_json(stdout)
        self.assertTrue(data["ok"], data)
        self.assertEqual(data["issues"], [])

    def test_rejects_inline_raster_image(self) -> None:
        self._inject_and_verify(
            "raster",
            '<image href="raster.png" width="16" height="16"/>',
            "RASTER_IMAGE",
        )

    def test_rejects_data_image_base64(self) -> None:
        self._inject_and_verify(
            "data_image",
            '<path d="M1 1h2v2z" fill="url(data:image/png;base64,AAAA)"/>',
            "DATA_IMAGE",
        )

    def test_rejects_placeholder_comment(self) -> None:
        self._inject_and_verify(
            "todo",
            "<!-- TODO: replace with real brushwork -->",
            "PLACEHOLDER_TEXT",
        )

    def test_rejects_external_https_reference(self) -> None:
        self._inject_and_verify(
            "external",
            '<text x="8" y="16" font-size="12">https://example.com/a.png</text>',
            "EXTERNAL_REF",
        )


if __name__ == "__main__":
    unittest.main()
