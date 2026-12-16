"""tests/test_gradient_engine.py — Phase 1 感知渐变引擎验收测试(Artboard v2.2.3)。

覆盖:木东实验室三组奇偶校验、中性灰保护、均匀感知亮度单调性、多格式导出
(CSS/SVG/PNG/alpha/WCAG tokens)、图片提取与重着色往返、design_kit 向后兼容、
以及单行 JSON 失败契约。
"""

from __future__ import annotations

import base64
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
ENGINE = SCRIPTS / "gradient_engine.py"
DESIGN_KIT = SCRIPTS / "design_kit.py"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import gradient_engine as ge  # noqa: E402

from PIL import Image  # noqa: E402
import numpy as np  # noqa: E402


def run_cli(script: Path, *args: str, timeout: int = 120):
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=timeout,
    )


def parse_single_line_json(testcase: unittest.TestCase, proc: subprocess.CompletedProcess):
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    testcase.assertEqual(len(lines), 1, f"stdout 应为单行 JSON, 实际: {proc.stdout!r} stderr={proc.stderr!r}")
    return json.loads(lines[0])


def hex_to_rgb(value: str):
    s = value.lstrip("#")
    return [int(s[i:i + 2], 16) for i in (0, 2, 4)]


def rgb_channel_diff(a: str, b: str) -> int:
    ra, rb = hex_to_rgb(a), hex_to_rgb(b)
    return max(abs(ra[i] - rb[i]) for i in range(3))


def decode_linear(v: np.ndarray) -> np.ndarray:
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def image_linear_luminance(img: Image.Image) -> np.ndarray:
    arr = np.asarray(img.convert("RGB"), dtype=np.float64) / 255.0
    lin = decode_linear(arr)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


class ParityTests(unittest.TestCase):
    def assert_sequence(self, space: str, route: str, expected: list[str]):
        samples = ge.sample_gradient(
            "#9383CA,#F6E9BF", space=space, route=route,
            easing="none", uniform_lightness=True, count=8,
        )
        got = [s["hex6"] for s in samples]
        self.assertEqual(len(got), 8)
        self.assertEqual(got[0], "#9383CA")
        self.assertEqual(got[-1], "#F6E9BF")
        self.assertEqual(got[0], expected[0], "0% 端点必须零误差")
        self.assertEqual(got[-1], expected[-1], "100% 端点必须零误差")
        for i, (g, e) in enumerate(zip(got, expected)):
            diff = rgb_channel_diff(g, e)
            self.assertLessEqual(diff, 3, f"{space}/{route} stop {i}: got {g}, expected {e}")
            if 0 < i < 7:
                self.assertLessEqual(diff, 1, f"{space}/{route} 中间停靠 {i}: got {g}, expected {e}")

    def test_mudong_lch_short_uniform_parity(self):
        self.assert_sequence(
            "lch", "short",
            ["#9383CA", "#BB88C5", "#D891BC", "#EC9EB3", "#F6AFAC", "#FAC2AB", "#F9D6B1", "#F6E9BF"],
        )

    def test_mudong_lch_long_uniform_parity(self):
        self.assert_sequence(
            "lch", "long",
            ["#9383CA", "#729BDA", "#5AB0D9", "#5EC2CE", "#7DD0BE", "#A6DAB3", "#D0E2B3", "#F6E9BF"],
        )

    def test_mudong_oklch_long_uniform_parity(self):
        self.assert_sequence(
            "oklch", "long",
            ["#9383CA", "#7D99D8", "#6AAED7", "#6BC0CD", "#85CFBF", "#ABD9B4", "#D3E1B3", "#F6E9BF"],
        )

    def test_all_spaces_generate_valid_endpoints(self):
        for space in ge.SPACES:
            samples = ge.sample_gradient("#D15E3A,#273D59", space=space, route="short", count=5)
            self.assertEqual(samples[0]["hex6"], "#D15E3A", space)
            self.assertEqual(samples[-1]["hex6"], "#273D59", space)
            for s in samples:
                self.assertTrue(all(0 <= c <= 255 for c in s["rgb"]))

    def test_easing_curves_and_hard_stops(self):
        self.assertEqual(ge.apply_easing(0.25, "none"), 0.25)
        self.assertAlmostEqual(ge.apply_easing(0.5, "smoothstep"), 0.5)
        self.assertAlmostEqual(ge.apply_easing(0.5, "smootherstep"), 0.5)
        self.assertAlmostEqual(ge.apply_easing(0.5, "ease-in"), 0.25)
        self.assertAlmostEqual(ge.apply_easing(0.5, "ease-out"), 0.75)
        sampler = ge.GradientSampler(
            "#FF0000@0%,#FF0000@50%,#0000FF@50%,#0000FF@100%", space="srgb",
            uniform_lightness=False,
        )
        self.assertEqual(sampler.sample(0.49)["rgb"], [255, 0, 0])
        self.assertEqual(sampler.sample(0.50)["rgb"], [0, 0, 255])
        self.assertTrue(sampler.sample(0.50)["exact"])


class NeutralGrayAndLightnessTests(unittest.TestCase):
    def test_neutral_gray_protection_monotonic_chroma_no_hue_jump(self):
        for space in ("oklch", "lch"):
            for uniform in (False, True):
                samples = ge.sample_gradient(
                    "#808080,#FF5500", space=space, route="short",
                    uniform_lightness=uniform, count=17,
                )
                chromas = []
                hues = []
                for s in samples:
                    rgb = [c / 255.0 for c in s["rgb"]]
                    col = {"mode": "rgb", "r": rgb[0], "g": rgb[1], "b": rgb[2]}
                    coords = ge.rgb_unit_to_oklch(col) if space == "oklch" else ge.rgb_unit_to_lch(col)
                    chromas.append(max(0.0, coords.get("c", 0.0)))
                    if coords.get("c", 0.0) > 1e-9:
                        hues.append(coords.get("h", 0.0))
                self.assertLess(chromas[0], 1e-9, f"{space}/{uniform} 起点灰色 chroma 应为 0")
                for i in range(len(chromas) - 1):
                    self.assertGreaterEqual(
                        chromas[i + 1] + 1e-9, chromas[i],
                        f"{space}/{uniform} chroma 应单调不减: {chromas}",
                    )
                self.assertGreater(chromas[-1], 0.1)
                # 单独检查连续色调 sample 的 hue 不应出现 180° 虚假跳转
                for i in range(7, len(samples)):
                    s = samples[i]
                    rgb = [c / 255.0 for c in s["rgb"]]
                    coords = ge.rgb_unit_to_oklch({"mode": "rgb", "r": rgb[0], "g": rgb[1], "b": rgb[2]}) if space == "oklch" else ge.rgb_unit_to_lch({"mode": "rgb", "r": rgb[0], "g": rgb[1], "b": rgb[2]})
                    h = coords.get("h")
                    self.assertIsNotNone(h)
                    # 目标橙色在 oklch≈38.8°, lch≈48.4°
                    target_h = 38.8 if space == "oklch" else 48.4
                    d = abs(((h - target_h + 180.0) % 360.0) - 180.0)
                    self.assertLess(d, 12.0, f"{space}/{uniform} 色相不应跳变: {h}")

    def test_uniform_lightness_strictly_monotonic_within_half_lstar(self):
        for stops, space in (
            ("#9383CA,#F6E9BF", "oklch"),
            ("#0D1016,#F6E9BF", "oklch"),
            ("#1E4CF5,#F6E9BF", "lch"),
        ):
            samples = ge.sample_gradient(
                stops, space=space, uniform_lightness=True, easing="none", count=25,
            )
            lstars = [s["lstar"] for s in samples]
            diffs = [lstars[i + 1] - lstars[i] for i in range(len(lstars) - 1)]
            direction = 1.0 if lstars[-1] >= lstars[0] else -1.0
            self.assertTrue(all(d * direction > 0 for d in diffs), f"{stops} L* 应严格单调: {lstars}")
            a, b = lstars[0], lstars[-1]
            for i, lstar in enumerate(lstars):
                expected = a + (b - a) * i / (len(lstars) - 1)
                self.assertLessEqual(abs(lstar - expected), 0.5, f"{stops} i={i} L*={lstar} expected≈{expected}")
                y = ge.y_from_lightness(lstar)
                self.assertAlmostEqual(ge.lightness_from_y(y), lstar, places=4)

    def test_gamut_map_target_y_and_clamp(self):
        out_of_gamut = {"mode": "oklch", "l": 0.62, "c": 0.42, "h": 30.0}
        mapped, flag = ge.gamut_map_srgb(out_of_gamut, target_y=0.25)
        self.assertTrue(flag)
        for k in ("r", "g", "b"):
            self.assertGreaterEqual(mapped[k], 0.0)
            self.assertLessEqual(mapped[k], 1.0)
        y = ge.relative_luminance_rgb([round(mapped[k] * 255) for k in ("r", "g", "b")])
        self.assertLess(abs(y - 0.25), 0.01)


class ExportFormatTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmpdir = Path(self.tmp.name)

    def test_css_export_in_srgb_and_tokens(self):
        res = ge.generate_artifact(
            stops="#FBF8F2,#EDF3E9", space="oklch", fmt="css", samples=33, width=640, height=360,
        )
        self.assertTrue(res["ok"])
        self.assertIn("in srgb", res["background"])
        self.assertTrue(res["background"].startswith("linear-gradient("))
        self.assertIn("in srgb", res["css"])
        self.assertIn("background: linear-gradient(", res["css"])
        self.assertIn(":root {", res["css"])
        for key in ("--c-ink", "--c-muted", "--c-accent"):
            self.assertRegex(res["tokens"][key], r"^#[0-9A-F]{6}$")
            self.assertIn(f"{key}: {res['tokens'][key]};", res["token_css"])
            self.assertIn(key, res["css"])
        self.assertGreaterEqual(res["contrast"]["ink"]["min"], 4.5)
        self.assertGreaterEqual(res["contrast"]["muted"]["min"], 4.5)
        self.assertGreaterEqual(res["contrast"]["accent"]["min"], 4.5)
        self.assertAlmostEqual(res["min_contrast"], res["contrast"]["ink"]["min"], places=2)
        # 真实重新计算最差 WCAG 对比度
        ink = hex_to_rgb(res["tokens"]["--c-ink"])
        ratios = [ge.wcag_contrast(ink, s["rgb"]) for s in res["samples"]]
        self.assertAlmostEqual(min(ratios), res["contrast"]["ink"]["min"], places=1)
        self.assertGreaterEqual(min(ratios), 4.5)

    def test_dark_gradient_tokens_and_radial_conic_css(self):
        dark = ge.generate_artifact(stops="#0D1016,#090B0F", fmt="css", samples=17)
        self.assertEqual(dark["contrast"]["ink"]["tone"], "light")
        self.assertGreaterEqual(dark["contrast"]["ink"]["min"], 4.5)
        radial = ge.generate_artifact(
            stops="#9383CA,#F6E9BF", shape="radial", cx=0.3, cy=0.4,
            fmt="css", samples=17,
        )
        self.assertIn("radial-gradient(ellipse farthest-corner at 30% 40% in srgb", radial["background"])
        conic = ge.generate_artifact(
            stops="#9383CA,#F6E9BF", shape="conic", angle=45, cx=0.5, cy=0.5,
            fmt="css", samples=17,
        )
        self.assertIn("conic-gradient(from 45deg at 50% 50% in srgb", conic["background"])
        mesh = ge.generate_artifact(
            stops="#FFD6BE,#F8BBD0,#FFE8B6,#FFF7F2", shape="mesh", fmt="css", samples=17,
        )
        self.assertIn("radial-gradient(circle at", mesh["background"])
        self.assertIn("in srgb", mesh["background"])
        self.assertGreaterEqual(mesh["background"].count("radial-gradient("), 3)

    def test_svg_native_linear_radial_and_embedded_conic_mesh(self):
        for shape, needle in (("linear", "<linearGradient"), ("radial", "<radialGradient")):
            res = ge.generate_artifact(
                stops="#9383CA,#F6E9BF", shape=shape, fmt="svg", width=160, height=90, samples=17,
            )
            svg = res["svg"]
            self.assertIn(needle, svg)
            self.assertIn('gradientUnits="userSpaceOnUse"', svg)
            self.assertIn('color-interpolation="sRGB"', svg)
            self.assertIn("<stop offset=", svg)
            self.assertIn('fill="url(#gradient)"', svg)
            self.assertNotIn("<image", svg)
            self.assertIn(f'width="160" height="90"', svg)
        for shape in ("conic", "mesh"):
            res = ge.generate_artifact(
                stops="#9383CA,#F6E9BF", shape=shape, fmt="svg", width=64, height=36, samples=17,
            )
            svg = res["svg"]
            self.assertIn("<image", svg)
            self.assertIn("data:image/png;base64,", svg)
            self.assertIn("<metadata>", svg)
            self.assertIn(f'width="64" height="36"', svg)

    def test_png_linear_radial_conic_mesh_real_nonblank_and_dither(self):
        for shape in ("linear", "radial", "conic", "mesh"):
            res = ge.generate_artifact(
                stops="#9383CA,#F6E9BF", shape=shape, fmt="png",
                width=72, height=44, samples=65, dither=True,
            )
            raw = base64.b64decode(res["png_base64"])
            self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n", shape)
            img = Image.open(io.BytesIO(raw))
            self.assertEqual(img.size, (72, 44), shape)
            self.assertEqual(img.mode, "RGB", shape)
            arr = np.asarray(img)
            self.assertGreater(int(arr.max()) - int(arr.min()), 30, f"{shape} 不应为空白图")
            self.assertGreaterEqual(len(np.unique(arr.reshape(-1, 3), axis=0)), 3, shape)
            # 导出文件路径
            out_path = self.tmpdir / f"grad_{shape}.png"
            res_file = ge.generate_artifact(
                stops="#9383CA,#F6E9BF", shape=shape, fmt="png",
                width=48, height=32, samples=33, dither=True, out=str(out_path),
            )
            self.assertEqual(res_file["out"], str(out_path))
            self.assertTrue(out_path.is_file())
            self.assertEqual(out_path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        dithered = ge.generate_artifact(
            stops="#9383CA,#F6E9BF", shape="linear", fmt="png",
            width=64, height=32, samples=6, dither=True,
        )
        plain = ge.generate_artifact(
            stops="#9383CA,#F6E9BF", shape="linear", fmt="png",
            width=64, height=32, samples=6, dither=False,
        )
        a = np.asarray(Image.open(io.BytesIO(base64.b64decode(dithered["png_base64"]))))
        b = np.asarray(Image.open(io.BytesIO(base64.b64decode(plain["png_base64"]))))
        self.assertFalse(np.array_equal(a, b), "Bayer 抖动应改变量化像素")
        self.assertLessEqual(float(np.abs(a.astype(float) - b.astype(float)).mean()), 2.0)

    def test_alpha_stops_css_svg_png(self):
        stops = "#0D1016FF,#0D101600"
        css_res = ge.generate_artifact(stops=stops, fmt="css", samples=33)
        self.assertIn("rgba(13, 16, 22,", css_res["background"])
        self.assertIn("rgba(13, 16, 22, 0) 100%", css_res["background"])
        svg_res = ge.generate_artifact(stops=stops, fmt="svg", width=96, height=48, samples=33)
        self.assertIn('stop-opacity="0"', svg_res["svg"])
        self.assertIn("stop-color=\"#0D1016\"", svg_res["svg"])
        png_res = ge.generate_artifact(stops=stops, fmt="png", width=64, height=36, samples=33)
        img = Image.open(io.BytesIO(base64.b64decode(png_res["png_base64"])))
        self.assertEqual(img.mode, "RGBA")
        alpha = np.asarray(img)[:, :, 3]
        self.assertGreaterEqual(int(alpha[0, 0]), 250)
        self.assertLessEqual(int(alpha[0, -1]), 5)
        self.assertLess(alpha[0, -1], alpha[0, 0])
        # alpha 插值平滑且单调下降
        row = alpha[0].astype(int)
        self.assertTrue(all(row[i] >= row[i + 1] for i in range(len(row) - 1)))

    def test_export_all_writes_three_files(self):
        base = self.tmpdir / "bundle"
        res = ge.generate_artifact(
            stops="#9383CA,#F6E9BF", shape="linear", fmt="all",
            width=96, height=64, samples=33, out=str(base),
        )
        self.assertTrue((self.tmpdir / "bundle.css").is_file())
        self.assertTrue((self.tmpdir / "bundle.svg").is_file())
        self.assertTrue((self.tmpdir / "bundle.png").is_file())
        self.assertEqual(set(res["files"]), {"css", "svg", "png"})
        self.assertIn("in srgb", (self.tmpdir / "bundle.css").read_text(encoding="utf-8"))

    def test_presets_count_and_mudong_ids(self):
        items = ge.list_presets()
        ids = [p["id"] for p in items]
        self.assertEqual(len(items), 28)
        for i in range(1, 25):
            self.assertIn(f"G{i:02d}", ids)
        for i in range(1, 5):
            self.assertIn(f"M{i:02d}", ids)
        proc = run_cli(ENGINE, "presets")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = parse_single_line_json(self, proc)
        self.assertTrue(data["ok"])
        self.assertEqual(data["count"], 28)


class ExtractAndRecolorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmpdir = Path(self.tmp.name)
        self.src = self.tmpdir / "synthetic_gradient.png"
        res = ge.generate_artifact(
            stops="#9383CA,#F6E9BF", space="srgb", uniform_lightness=False,
            shape="linear", angle=90, fmt="png", width=320, height=120,
            samples=257, dither=False, out=str(self.src),
        )
        self.assertEqual(res["out"], str(self.src))

    def test_extract_cli_matches_synthetic_gradient(self):
        proc = run_cli(ENGINE, "extract", "--in", str(self.src), "--stops-count", "5", "--space", "oklch")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = parse_single_line_json(self, proc)
        self.assertTrue(data["ok"])
        self.assertEqual(data["direction"], "horizontal")
        self.assertEqual(len(data["stops"]), 5)
        self.assertGreater(data["confidence"], 0.7)
        stops = data["stops"]
        self.assertEqual(stops[0]["pos"], 0.0)
        self.assertEqual(stops[-1]["pos"], 1.0)
        a, b = hex_to_rgb("#9383CA"), hex_to_rgb("#F6E9BF")
        for i, stop in enumerate(stops):
            t = i / 4.0
            expected = [round(a[c] + (b[c] - a[c]) * t) for c in range(3)]
            got = hex_to_rgb(stop["color"])
            for c in range(3):
                self.assertLessEqual(abs(got[c] - expected[c]), 3, f"stop {i}: {stop}")
        self.assertEqual(stops[0]["color"], "#9383CA")
        self.assertEqual(stops[-1]["color"], "#F6E9BF")
        self.assertIn("in srgb", data["css"])
        self.assertIn(".bg-extracted", data["css"])
        self.assertIn("linear-gradient(90deg in srgb", data["css"])

    def test_extract_vertical_and_out_css(self):
        img = Image.open(self.src).convert("RGB").transpose(Image.Transpose.TRANSPOSE)
        vsrc = self.tmpdir / "vertical.png"
        img.save(vsrc)
        css_path = self.tmpdir / "extracted.css"
        proc = run_cli(
            ENGINE, "extract", "--in", str(vsrc), "--stops-count", "5",
            "--space", "oklch", "--out-css", str(css_path),
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = parse_single_line_json(self, proc)
        self.assertEqual(data["direction"], "vertical")
        self.assertTrue(css_path.is_file())
        css_text = css_path.read_text(encoding="utf-8")
        self.assertIn("in srgb", css_text)
        self.assertIn("linear-gradient(180deg in srgb", data["css"])

    def test_recolor_skycolor_preserves_luminance(self):
        out_path = self.tmpdir / "sky.png"
        proc = run_cli(
            ENGINE, "recolor", "--in", str(self.src), "--stops", "#1E4CF5,#F6E9BF",
            "--mode", "skycolor", "--scope", "full", "--strength", "0.85",
            "--out", str(out_path),
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = parse_single_line_json(self, proc)
        self.assertTrue(data["ok"])
        self.assertTrue(out_path.is_file())
        src_img = Image.open(self.src)
        out_img = Image.open(out_path)
        self.assertEqual(src_img.size, out_img.size)
        y_src = image_linear_luminance(src_img)
        y_out = image_linear_luminance(out_img)
        mean_abs_diff = float(np.abs(y_out - y_src).mean())
        self.assertLessEqual(mean_abs_diff, 0.03, f"skycolor Y 平均偏差过大: {mean_abs_diff}")
        a = np.asarray(src_img.convert("RGB"), dtype=np.int16)
        b = np.asarray(out_img.convert("RGB"), dtype=np.int16)
        self.assertGreater(float(np.abs(a - b).mean()), 2.0, "skycolor 应实际改变颜色")
        self.assertIn("luminance_delta", data)

    def test_recolor_skycolor_with_texture_and_alpha(self):
        h, w = 48, 64
        rng = np.random.default_rng(1234)
        base = np.linspace(0.12, 0.82, h, dtype=np.float32)[:, None, None]
        noise = rng.normal(0.0, 0.06, size=(h, w, 1)).astype(np.float32)
        gray = np.clip((base + noise) * 255.0, 0, 255).astype(np.uint8)
        arr = np.dstack([gray, gray, gray, np.full_like(gray, 255)])
        arr[0, 0, 3] = 128  # 保留 alpha
        tex_path = self.tmpdir / "texture.png"
        Image.fromarray(arr, "RGBA").save(tex_path)
        out_path = self.tmpdir / "texture_sky.png"
        proc = run_cli(
            ENGINE, "recolor", "--in", str(tex_path), "--stops", "#FF7B39,#273D59",
            "--mode", "skycolor", "--scope", "full", "--strength", "0.8",
            "--out", str(out_path),
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = parse_single_line_json(self, proc)
        self.assertTrue(data["ok"])
        y_src = image_linear_luminance(Image.open(tex_path))
        y_out = image_linear_luminance(Image.open(out_path))
        self.assertLessEqual(float(np.abs(y_out - y_src).mean()), 0.03)
        out_img = Image.open(out_path)
        self.assertEqual(out_img.mode, "RGBA")
        self.assertEqual(int(np.asarray(out_img)[0, 0, 3]), 128)

    def test_recolor_tonal_exact_ramp_and_top_scope(self):
        gray = np.tile(np.arange(256, dtype=np.uint8), (8, 1))
        arr = np.dstack([gray, gray, gray, np.full_like(gray, 255)])
        ramp_path = self.tmpdir / "gray_ramp.png"
        Image.fromarray(arr, "RGBA").save(ramp_path)
        out_path = self.tmpdir / "tonal.png"
        proc = run_cli(
            ENGINE, "recolor", "--in", str(ramp_path), "--stops", "#1E4CF5,#F6E9BF",
            "--mode", "tonal", "--scope", "full", "--strength", "1.0",
            "--out", str(out_path),
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = parse_single_line_json(self, proc)
        self.assertTrue(data["ok"])
        out = np.asarray(Image.open(out_path).convert("RGB"))
        a, b = hex_to_rgb("#1E4CF5"), hex_to_rgb("#F6E9BF")
        for g in (0, 64, 128, 192, 255):
            t = g / 255.0
            expected = [int(math.floor(a[c] + (b[c] - a[c]) * t + 0.5)) for c in range(3)]
            got = [int(v) for v in out[0, g]]
            self.assertEqual(got, expected, f"gray={g}")

        # top scope: 顶部应用, 底部 row 保持原样
        stack = self.tmpdir / "stack.png"
        h2, w2 = 64, 16
        g2 = np.full((h2, w2, 3), 128, dtype=np.uint8)
        a2 = np.full((h2, w2, 4), 255, dtype=np.uint8)
        arr2 = np.dstack([g2, a2[:, :, 3:]])
        Image.fromarray(arr2, "RGBA").save(stack)
        out_top = self.tmpdir / "stack_top.png"
        proc = run_cli(
            ENGINE, "recolor", "--in", str(stack), "--stops", "#1E4CF5,#F6E9BF",
            "--mode", "tonal", "--scope", "top", "--strength", "1.0",
            "--feather", "0.45", "--out", str(out_top),
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        d2 = parse_single_line_json(self, proc)
        self.assertTrue(d2["ok"])
        top_arr = np.asarray(Image.open(out_top).convert("RGB"))
        self.assertTrue(np.all(top_arr[-1] == 128), "top 范围底部应保持原图")
        self.assertFalse(np.all(top_arr[0] == 128), "顶部应被重着色")


class DesignKitCompatibilityTests(unittest.TestCase):
    def test_design_kit_gradient_list_mood_and_g09_css(self):
        proc = run_cli(DESIGN_KIT, "gradient", "--list")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = parse_single_line_json(self, proc)
        self.assertTrue(data["ok"])
        self.assertEqual(data["cmd"], "gradient")
        self.assertGreaterEqual(data["count"], 28)
        ids = [row["id"] for row in data["items"]]
        self.assertIn("G01", ids)
        self.assertIn("G24", ids)
        self.assertIn("M01", ids)
        self.assertIn("M04", ids)
        for row in data["items"]:
            self.assertEqual(set(row.keys()), {"id", "name", "series", "tags"})

        proc = run_cli(DESIGN_KIT, "gradient", "--mood", "国风")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        mood = parse_single_line_json(self, proc)
        self.assertTrue(mood["ok"])
        self.assertEqual(mood["mood"], "国风")
        mood_ids = [row["id"] for row in mood["matches"]]
        self.assertIn("G05", mood_ids)
        self.assertNotIn("G09", mood_ids)

        proc = run_cli(DESIGN_KIT, "gradient", "G09", "--css")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        css = proc.stdout
        self.assertIn(":root {", css)
        self.assertIn("--c-ink: #F3F5F8;", css)
        self.assertIn("--c-muted: #8F98A6;", css)
        self.assertIn("--c-accent: #5CE1E6;", css)
        self.assertIn(".bg-g09 {", css)
        self.assertIn("background: radial-gradient(ellipse 65% 45% at 72% 18%", css)
        self.assertIn(".bg-grain::after", css)

        proc = run_cli(DESIGN_KIT, "gradient", "G09")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        g09 = parse_single_line_json(self, proc)
        self.assertTrue(g09["ok"])
        self.assertEqual(g09["id"], "G09")
        self.assertEqual(g09["ink"], "#F3F5F8")
        self.assertIn(".bg-g09", g09["css"])

    def test_design_kit_mudong_and_bake_passthrough(self):
        proc = run_cli(DESIGN_KIT, "gradient", "M01", "--css")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(".bg-m01 {", proc.stdout)
        self.assertIn("in srgb", proc.stdout)
        self.assertIn("--c-ink:", proc.stdout)

        proc = run_cli(DESIGN_KIT, "gradient", "M01")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        m01 = parse_single_line_json(self, proc)
        self.assertTrue(m01["ok"])
        self.assertEqual(m01["name"], "紫黄夕阳")
        self.assertEqual(m01["space"], "lch")
        self.assertEqual(m01["route"], "short")
        self.assertEqual(m01["stops"], ["#9383CA", "#F6E9BF"])

        proc = run_cli(
            DESIGN_KIT, "gradient", "--bake", "--stops", "#9383CA,#F6E9BF",
            "--space", "lch", "--route", "short", "--samples", "8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        baked = parse_single_line_json(self, proc)
        self.assertTrue(baked["ok"])
        self.assertEqual(baked["cmd"], "gradient")
        self.assertEqual(baked["engine"], "gradient_engine")
        got = [s["hex"] for s in baked["samples"]]
        expected = ["#9383CA", "#BB88C5", "#D891BC", "#EC9EB3", "#F6AFAC", "#FAC2AB", "#F9D6B1", "#F6E9BF"]
        for g, e in zip(got, expected):
            self.assertLessEqual(rgb_channel_diff(g, e), 1)
        self.assertTrue(any("--c-ink" in t for t in [str(baked.get("tokens"))]))

        proc = run_cli(
            DESIGN_KIT, "gradient", "--stops", "#9383CA,#F6E9BF",
            "--space", "oklch", "--route", "long", "--uniform-lightness", "--css",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("in srgb", proc.stdout)
        self.assertIn("linear-gradient(", proc.stdout)

    def test_design_kit_other_subcommands_still_work(self):
        for args in (("palette", "--list"), ("size", "--list")):
            proc = run_cli(DESIGN_KIT, *args)
            self.assertEqual(proc.returncode, 0, f"{args}: {proc.stderr}")
            data = parse_single_line_json(self, proc)
            self.assertTrue(data["ok"], args)


class JsonFailContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmpdir = Path(self.tmp.name)

    def assert_json_fail(self, proc: subprocess.CompletedProcess, cmd: str | None = None):
        self.assertNotEqual(proc.returncode, 0, f"应返回非零退出码: {proc.stdout!r}")
        data = parse_single_line_json(self, proc)
        self.assertIs(data["ok"], False)
        self.assertIn("error", data)
        self.assertTrue(data["error"])
        if cmd is not None:
            self.assertEqual(data.get("cmd"), cmd)
        return data

    def test_generate_invalid_stops(self):
        proc = run_cli(ENGINE, "generate", "--stops", "not-a-color")
        d = self.assert_json_fail(proc, "generate")
        self.assertIn("message", d)

    def test_generate_invalid_space_and_options(self):
        proc = run_cli(ENGINE, "generate", "--stops", "#000000,#FFFFFF", "--space", "bogus")
        self.assert_json_fail(proc, "generate")
        proc = run_cli(ENGINE, "generate", "--stops", "#000000,#FFFFFF", "--shape", "spiral")
        self.assert_json_fail(proc, "generate")
        proc = run_cli(ENGINE, "generate", "--stops", "#000000,#FFFFFF", "--width", "9000", "--height", "5")
        self.assert_json_fail(proc, "generate")

    def test_unknown_subcommand_and_no_args(self):
        self.assert_json_fail(run_cli(ENGINE, "does-not-exist"))
        self.assert_json_fail(run_cli(ENGINE))

    def test_extract_missing_image_and_bad_count(self):
        missing = self.tmpdir / "missing.png"
        proc = run_cli(ENGINE, "extract", "--in", str(missing), "--stops-count", "5")
        d = self.assert_json_fail(proc, "extract")
        self.assertEqual(d["error"], "FILE_NOT_FOUND")
        img_path = self.tmpdir / "tiny.png"
        Image.new("RGB", (8, 8), (120, 130, 140)).save(img_path)
        proc = run_cli(ENGINE, "extract", "--in", str(img_path), "--stops-count", "2")
        self.assert_json_fail(proc, "extract")
        proc = run_cli(ENGINE, "extract", "--in", str(img_path), "--stops-count", "99")
        self.assert_json_fail(proc, "extract")

    def test_recolor_invalid_args(self):
        img_path = self.tmpdir / "img.png"
        Image.new("RGB", (16, 16), (120, 130, 140)).save(img_path)
        proc = run_cli(
            ENGINE, "recolor", "--in", str(img_path), "--stops", "#000000,#FFFFFF",
            "--mode", "skycolor", "--strength", "1.5", "--out", str(self.tmpdir / "o.png"),
        )
        self.assert_json_fail(proc, "recolor")
        proc = run_cli(
            ENGINE, "recolor", "--in", str(img_path), "--stops", "#000000,#FFFFFF",
            "--mode", "skycolor",
        )
        self.assert_json_fail(proc, "recolor")
        proc = run_cli(
            ENGINE, "recolor", "--in", str(self.tmpdir / "nope.png"), "--stops", "#000000,#FFFFFF",
            "--mode", "skycolor", "--out", str(self.tmpdir / "o.png"),
        )
        self.assert_json_fail(proc, "recolor")


if __name__ == "__main__":
    unittest.main()
