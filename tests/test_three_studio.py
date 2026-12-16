"""tests/test_three_studio.py — Phase 2 真 3D 渲染管线验收测试(Artboard v2.2.3)。

覆盖:
- vendor/three/ 离线资产、MIT 许可与零 CDN URL
- three_studio.py list 目录 JSON 契约(8 预设 / 6 灯光 / 8 材质 / 5 机位)
- 真实 WebGL 渲染像素验收(glass-ring / text-3d / wireframe-vortex)
- 确定性时间轴(--time 0.0 vs 1.5 不同;0.5 两次逐像素一致)
- embed 离线 HTML 片段、vendor/three 引用、window.__seek(t) 与 artboard-clock 集成
- 非法 preset 的单行 JSON 失败契约(退出码 1)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
STUDIO = SCRIPTS / "three_studio.py"
VENDOR = ROOT / "vendor" / "three"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import three_studio as studio  # noqa: E402

EXPECTED_PRESETS = {
    "text-3d", "glass-ring", "chrome-blob", "clay-shapes",
    "wireframe-vortex", "podium-stage", "crystal-prism", "piano-stage",
}
EXPECTED_LIGHTING = {
    "studio-soft", "cyber-neon", "warm-sunset", "dark-rim", "clay-pastel", "volumetric-stage",
}
EXPECTED_MATERIALS = {
    "chrome", "gold", "glass", "frosted-glass", "clay", "neon", "wireframe", "matte",
}
EXPECTED_CAMERAS = {"hero", "front", "iso", "low-angle", "top-down"}

URL_RE = re.compile(r"https?://[A-Za-z0-9._~:/?#@!$&'*+,;=%-]+")
BANNED_CDN_RE = re.compile(
    r"(?:unpkg|jsdelivr|cdnjs|googleapis|gstatic|skypack|esm\.sh|jsr\.io|cdn\.|cdn-|/npm/|@latest)",
    re.IGNORECASE,
)
# three.js 内部 createElementNS 使用的 XML 命名空间常量,不是网络地址
ALLOWED_URLS = {"http://www.w3.org/1999/xhtml"}


def run_cli(*args: str, timeout: int = 240):
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return subprocess.run(
        [sys.executable, str(STUDIO), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=timeout,
    )


def parse_single_line_json(testcase: unittest.TestCase, proc: subprocess.CompletedProcess):
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    testcase.assertEqual(
        len(lines), 1,
        f"stdout 应为单行 JSON, 实际: {proc.stdout!r} stderr={proc.stderr!r}",
    )
    return json.loads(lines[0])


class VendorOfflineTests(unittest.TestCase):
    def test_vendor_tree_exists_and_license(self):
        self.assertTrue(VENDOR.is_dir(), f"缺少离线引擎目录: {VENDOR}")
        required = [
            "three.min.js",
            "runtime.js",
            "three.module.min.js",
            "GLTFLoader.js",
            "RoomEnvironment.js",
            "RoundedBoxGeometry.js",
            "BufferGeometryUtils.js",
            "LICENSES/three-LICENSE",
        ]
        for rel in required:
            p = VENDOR / rel
            self.assertTrue(p.is_file(), f"缺少 vendor/three 文件: {rel}")
            self.assertGreater(p.stat().st_size, 0, f"空文件: {rel}")

        lic = (VENDOR / "LICENSES" / "three-LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", lic)
        self.assertIn("three.js authors", lic)
        self.assertGreater((VENDOR / "three.min.js").stat().st_size, 100_000)
        self.assertGreater((VENDOR / "runtime.js").stat().st_size, 10_000)

        clock = ROOT / "assets" / "vendor" / "artboard-clock.js"
        self.assertTrue(clock.is_file(), "缺少 artboard-clock.js(embed 需要)")
        self.assertGreater(clock.stat().st_size, 1000)

    def test_vendor_js_has_zero_cdn_urls(self):
        js_files = sorted(VENDOR.rglob("*.js"))
        names = {p.relative_to(VENDOR).as_posix() for p in js_files}
        self.assertIn("three.min.js", names)
        self.assertIn("runtime.js", names)
        self.assertGreaterEqual(len(js_files), 6)
        for p in js_files:
            text = p.read_text(encoding="utf-8", errors="replace")
            urls = URL_RE.findall(text)
            disallowed = [u for u in urls if u not in ALLOWED_URLS]
            self.assertEqual(
                disallowed, [],
                f"{p.relative_to(VENDOR).as_posix()} 含外部 URL: {disallowed[:5]}",
            )
            banned = BANNED_CDN_RE.findall(text)
            self.assertEqual(
                banned, [],
                f"{p.relative_to(VENDOR).as_posix()} 含 CDN 引用: {banned[:5]}",
            )

    def test_runtime_exposes_local_seek_and_scene_contract(self):
        runtime = (VENDOR / "runtime.js").read_text(encoding="utf-8")
        self.assertIn("W.__seek = function", runtime)
        self.assertIn("W.__SEEK__ = W.__seek", runtime)
        self.assertIn("W.__abThreeReady = true", runtime)
        self.assertIn("__abThreeError", runtime)
        self.assertIn("onRender", runtime)
        # 渲染阶段必须挂载仅本地/内嵌协议放行的路由防护
        studio_src = STUDIO.read_text(encoding="utf-8")
        self.assertIn('page.route("**/*", _local_only)', studio_src)
        self.assertIn("_is_local_request_url(route.request.url, port)", studio_src)
        self.assertIn("route.abort()", studio_src)


class LocalRequestGuardTests(unittest.TestCase):
    def test_only_loopback_port_and_inline_schemes_allowed(self):
        port = 51234
        allow = [
            f"http://127.0.0.1:{port}/vendor/three/runtime.js",
            f"http://127.0.0.1:{port}/work/three/tmp/render.html",
            "data:image/png;base64,AAAA",
            f"blob:http://127.0.0.1:{port}/abc",
        ]
        deny = [
            f"https://127.0.0.1:{port}/x.js",
            f"http://127.0.0.1:{port + 1}/x.js",
            f"http://localhost:{port}/x.js",
            f"http://127.0.0.1.evil.test:{port}/x.js",
            f"http://user:pass@127.0.0.1:{port}/x.js",
            f"http://user@127.0.0.1:{port}/x.js",
            "http://127.0.0.1:abc/x.js",
            "https://unpkg.com/three@0.187.0/build/three.min.js",
            "file:///C:/Windows/win.ini",
            "javascript:alert(1)",
            "blobx:http://127.0.0.1:51234/x",
            "datax:text/plain,hi",
        ]
        for url in allow:
            self.assertTrue(studio._is_local_request_url(url, port), url)
        for url in deny:
            self.assertFalse(studio._is_local_request_url(url, port), url)


class ListCommandTests(unittest.TestCase):
    def test_list_json_has_full_catalog(self):
        proc = run_cli("list", timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = parse_single_line_json(self, proc)
        self.assertIs(data["ok"], True)
        self.assertEqual(data["three"], "0.187.0")
        self.assertEqual(data["license"], "MIT")
        self.assertEqual(data["vendor"], "vendor/three")

        presets = data["presets"]
        self.assertEqual(len(presets), 8)
        ids = [p["id"] for p in presets]
        self.assertEqual(set(ids), EXPECTED_PRESETS)
        self.assertEqual(len(set(ids)), 8)
        for p in presets:
            for key in ("id", "label", "summary", "defaultLighting", "defaultMaterial",
                        "defaultColors", "params"):
                self.assertIn(key, p, f"预设缺字段 {key}: {p}")
            self.assertIn(p["defaultLighting"], EXPECTED_LIGHTING, p)
            if p["defaultMaterial"] is not None:
                self.assertIn(p["defaultMaterial"], EXPECTED_MATERIALS, p)
            self.assertIsInstance(p["defaultColors"], list)
            self.assertIsInstance(p["params"], list)
        text3d = next(p for p in presets if p["id"] == "text-3d")
        self.assertEqual(set(text3d["params"]), {"text", "font", "weight", "bevel", "depth"})

        lighting = data["lighting"]
        self.assertEqual(len(lighting), 6)
        self.assertEqual({x["id"] for x in lighting}, EXPECTED_LIGHTING)
        for x in lighting:
            self.assertTrue(x["label"] and x["summary"])

        materials = data["materials"]
        self.assertEqual(len(materials), 8)
        self.assertEqual({x["id"] for x in materials}, EXPECTED_MATERIALS)
        for x in materials:
            self.assertTrue(x["label"] and x["summary"])

        cameras = data["cameras"]
        self.assertEqual(len(cameras), 5)
        self.assertEqual({x["id"] for x in cameras}, EXPECTED_CAMERAS)
        for x in cameras:
            for key in ("azim", "elev", "dist"):
                self.assertIsInstance(x[key], (int, float))


class WebGLRenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmpdir = Path(self.tmp.name)

    def _render(self, name: str, *args: str, timeout: int = 240):
        out = self.tmpdir / name
        proc = run_cli("render", *args, "--out", str(out), timeout=timeout)
        self.assertEqual(
            proc.returncode, 0,
            f"render 失败 rc={proc.returncode}\nstdout={proc.stdout}\nstderr={proc.stderr}",
        )
        data = parse_single_line_json(self, proc)
        self.assertIs(data.get("ok"), True, data)
        self.assertEqual(data.get("three"), "0.187.0")
        self.assertEqual(Path(data["out"]).resolve(), out.resolve())
        self.assertTrue(out.is_file(), f"未生成 PNG: {out}")
        return data, out

    def _load_rgba(self, path: Path):
        raw = path.read_bytes()
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n", f"非法 PNG 签名: {path}")
        with Image.open(path) as im:
            self.assertEqual(im.format, "PNG")
            self.assertEqual(im.mode, "RGBA")
            size = im.size
            arr = np.array(im, dtype=np.uint8, copy=True)
        self.assertEqual(arr.ndim, 3)
        self.assertEqual(arr.shape[2], 4)
        return arr, size

    def test_glass_ring_transparent_rgba_and_rich_pixels(self):
        data, out = self._render(
            "glass_ring.png",
            "--preset", "glass-ring", "--transparent", "--lighting", "cyber-neon",
            "--width", "480", "--height", "480", "--scale", "1",
        )
        self.assertEqual(data["preset"], "glass-ring")
        self.assertEqual(data["lighting"], "cyber-neon")
        self.assertIs(data["transparent"], True)
        self.assertEqual(data["width"], 480)
        self.assertEqual(data["height"], 480)
        self.assertEqual(data["scale"], 1.0)

        arr, size = self._load_rgba(out)
        self.assertEqual(size, (480, 480))
        alpha = arr[:, :, 3]
        transparent_frac = float((alpha == 0).mean())
        self.assertGreaterEqual(transparent_frac, 0.15, "透明底占比不足 15%")

        opaque = arr[alpha > 200]
        opaque_frac = opaque.shape[0] / float(480 * 480)
        self.assertGreaterEqual(opaque_frac, 0.08, "可见不透明 3D 像素不足 8%")
        rgb = opaque[:, :3].astype(np.float64)
        self.assertGreater(float(rgb.std()), 12.0, "不透明像素 RGB 方差不足")
        for c, name in enumerate("RGB"):
            self.assertGreater(float(rgb[:, c].std()), 12.0, f"{name} 通道方差不足: {rgb[:, c].std():.2f}")
        self.assertGreaterEqual(
            len(np.unique(opaque[:, :3], axis=0)), 500,
            "3D 主体颜色层次过少,疑似空白或单色",
        )

    def test_text_3d_gold_real_shading(self):
        data, out = self._render(
            "text_3d.png",
            "--preset", "text-3d", "--text", "声波", "--material", "gold",
            "--lighting", "dark-rim", "--transparent",
            "--width", "640", "--height", "360", "--scale", "1",
        )
        self.assertEqual(data["preset"], "text-3d")
        self.assertEqual(data["material"], "gold")
        self.assertEqual(data["lighting"], "dark-rim")
        self.assertEqual(data["text"], "声波")
        self.assertIs(data["transparent"], True)
        self.assertTrue(data.get("font"), "text-3d 应报告实际使用的字体")
        self.assertEqual(data["width"], 640)
        self.assertEqual(data["height"], 360)

        arr, size = self._load_rgba(out)
        self.assertEqual(size, (640, 360))
        alpha = arr[:, :, 3]
        self.assertGreaterEqual(float((alpha == 0).mean()), 0.20, "字外透明底占比不足")
        opaque = arr[alpha > 200]
        self.assertGreaterEqual(
            opaque.shape[0] / float(640 * 360), 0.03,
            "3D 字主体不透明像素不足 3%",
        )
        rgb = opaque[:, :3].astype(np.float64)
        self.assertGreater(float(rgb.std()), 8.0, "金色 3D 字缺少真实明暗层次")
        for c, name in enumerate("RGB"):
            self.assertGreater(float(rgb[:, c].std()), 5.0, f"{name} 通道缺少明暗: {rgb[:, c].std():.2f}")
        value_range = int(opaque[:, :3].max()) - int(opaque[:, :3].min())
        self.assertGreaterEqual(value_range, 120, "字面明暗动态范围不足,疑似平涂")
        self.assertGreaterEqual(
            len(np.unique(opaque[:, :3], axis=0)), 100,
            "3D 字颜色种类过少,疑似未着色",
        )

    def test_wireframe_vortex_non_blank(self):
        data, out = self._render(
            "wireframe.png",
            "--preset", "wireframe-vortex", "--lighting", "cyber-neon",
            "--width", "480", "--height", "480", "--scale", "1",
        )
        self.assertEqual(data["preset"], "wireframe-vortex")
        self.assertEqual(data["lighting"], "cyber-neon")
        self.assertIs(data["transparent"], True, "未传 --bg 时默认透明底")
        self.assertEqual(data["width"], 480)
        self.assertEqual(data["height"], 480)

        arr, size = self._load_rgba(out)
        self.assertEqual(size, (480, 480))
        alpha = arr[:, :, 3]
        self.assertGreaterEqual(float((alpha > 0).mean()), 0.20, "线框场景接近空白")
        visible = arr[alpha > 32]
        self.assertGreaterEqual(
            visible.shape[0] / float(480 * 480), 0.03,
            "可见线框像素不足 3%",
        )
        rgb_vis = visible[:, :3].astype(np.float64)
        self.assertGreater(float(rgb_vis.std()), 10.0, "线框场景方差不足")
        bright = (arr[:, :, :3].max(axis=2) >= 180) & (alpha > 32)
        self.assertGreaterEqual(float(bright.mean()), 0.01, "高亮线框占比不足")
        self.assertGreaterEqual(
            len(np.unique(arr[:, :, :3].reshape(-1, 3), axis=0)), 50,
            "线框渲染颜色过少,疑似空白",
        )


class DeterminismTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmpdir = Path(self.tmp.name)

    def _render_time(self, name: str, t: float):
        out = self.tmpdir / name
        proc = run_cli(
            "render", "--preset", "wireframe-vortex", "--lighting", "cyber-neon",
            "--width", "320", "--height", "320", "--scale", "1",
            "--time", str(t), "--out", str(out),
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = parse_single_line_json(self, proc)
        self.assertIs(data["ok"], True, data)
        self.assertAlmostEqual(float(data["time"]), float(t), places=3)
        self.assertTrue(out.is_file())
        raw = out.read_bytes()
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        with Image.open(out) as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.size, (320, 320))
            arr = np.array(im, dtype=np.uint8, copy=True)
        return arr

    def test_time_frames_differ_and_repeat_pixel_identical(self):
        a0 = self._render_time("t0.png", 0.0)
        a15 = self._render_time("t15.png", 1.5)
        a05a = self._render_time("t05_a.png", 0.5)
        a05b = self._render_time("t05_b.png", 0.5)

        self.assertFalse(np.array_equal(a0, a15), "t=0.0 与 t=1.5 动画帧不应相同")
        diff = np.abs(a0.astype(np.int16) - a15.astype(np.int16))
        self.assertGreater(float(diff.mean()), 1.0, "两时间点差异过小,疑似未随时间变化")
        self.assertGreater(float(np.any(a0 != a15, axis=2).mean()), 0.05, "变化像素占比过低")
        self.assertTrue(np.array_equal(a05a, a05b), "同一 --time 0.5 两次渲染应逐像素一致")
        for label, arr in (("t=0.0", a0), ("t=1.5", a15), ("t=0.5", a05a)):
            self.assertGreaterEqual(float((arr[:, :, 3] > 0).mean()), 0.05, f"{label} 近似空白")


class EmbedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmpdir = Path(self.tmp.name)

    def test_embed_offline_html_snippet_and_page_seek(self):
        project = self.tmpdir / "proj_embed"
        proc = run_cli(
            "embed", "--preset", "text-3d", "--text", "声波", "--material", "gold",
            "--lighting", "dark-rim", "--transparent",
            "--width", "480", "--height", "240", "--scale", "1",
            "--project", str(project), "--name", "three_demo.html", "--dur", "4",
            timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = parse_single_line_json(self, proc)
        self.assertIs(data["ok"], True, data)
        self.assertEqual(data["mode"], "preset")
        self.assertEqual(data["preset"], "text-3d")
        self.assertEqual(data["dur"], 4.0)
        self.assertEqual(data["width"], 480)
        self.assertEqual(data["height"], 240)
        self.assertIs(data["transparent"], True)
        self.assertEqual(data["rel"], "src/three_demo.html")

        snippet = data["snippet"]
        for needle in (
            "<canvas", "./vendor/artboard-clock.js",
            "./vendor/three/three.min.js", "./vendor/three/runtime.js",
            "window.ABTHREE_CONFIG", "window.DUR = 4",
        ):
            self.assertIn(needle, snippet)
        self.assertNotIn("http://", snippet)
        self.assertNotIn("https://", snippet)
        self.assertIn("window.__seek(t)", data["seek"])
        self.assertIn("window.__SEEK__(t)", data["seek"])
        self.assertIn("window.__ab.seek(t)", data["seek"])

        html_path = project / "src" / "three_demo.html"
        self.assertTrue(html_path.is_file(), f"embed 未写出 HTML: {html_path}")
        self.assertEqual(Path(data["html"]).resolve(), html_path.resolve())
        self.assertEqual(Path(data["clock"]).resolve(), (project / "src" / "vendor" / "artboard-clock.js").resolve())

        self.assertEqual(
            (project / "src" / "vendor" / "artboard-clock.js").read_bytes(),
            (ROOT / "assets" / "vendor" / "artboard-clock.js").read_bytes(),
        )
        for rel in ("three.min.js", "runtime.js", "LICENSES/three-LICENSE"):
            copied = project / "src" / "vendor" / "three" / rel
            self.assertTrue(copied.is_file(), f"embed 未复制 vendor/three/{rel}")
            self.assertEqual(copied.read_bytes(), (VENDOR / rel).read_bytes())

        html_text = html_path.read_text(encoding="utf-8")
        for needle in (
            "./vendor/three/three.min.js", "./vendor/three/runtime.js",
            "./vendor/artboard-clock.js", "window.DUR = 4",
        ):
            self.assertIn(needle, html_text)
        self.assertNotIn("http://", html_text)
        self.assertNotIn("https://", html_text)
        self.assertIn("__seek", html_text)

        # 真浏览器从 file:// 离线打开:验证 window.__seek 与确定性时钟可用
        requests = []
        with sync_playwright() as pw:
            browser = studio._launch_browser(pw, studio.WEBGL_ARGS)
            try:
                page = browser.new_page(viewport={"width": 480, "height": 240})
                page.on("request", lambda req: requests.append(req.url))
                page.goto(html_path.as_uri(), wait_until="load", timeout=60000)
                page.wait_for_function(
                    "() => window.__abThreeReady === true || !!window.__abThreeError",
                    timeout=120000,
                )
                self.assertEqual(page.evaluate("() => window.__abThreeError || ''"), "")
                self.assertTrue(page.evaluate(
                    "() => typeof window.__seek === 'function'"
                    " && typeof window.__SEEK__ === 'function'"
                    " && typeof window.__ab?.seek === 'function'"
                ))
                t = page.evaluate("() => window.__seek(0.75)")
                self.assertAlmostEqual(float(t), 0.75, places=3)
                self.assertEqual(
                    page.evaluate("() => document.getElementById('ab-three-canvas').dataset.threeTime"),
                    "0.75",
                )
                external = [u for u in requests if u.startswith(("http://", "https://"))]
                self.assertEqual(external, [], f"离线嵌入页不应发起外部请求: {external[:5]}")
            finally:
                browser.close()


class JsonFailContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmpdir = Path(self.tmp.name)

    def _assert_fail(self, proc: subprocess.CompletedProcess, code: str):
        self.assertEqual(
            proc.returncode, 1,
            f"失败应返回退出码 1, 实际 {proc.returncode}: stdout={proc.stdout!r} stderr={proc.stderr!r}",
        )
        stdout = proc.stdout.strip()
        self.assertTrue(stdout.startswith("{") and stdout.endswith("}"), f"stdout 需为 JSON: {stdout!r}")
        data = parse_single_line_json(self, proc)
        self.assertIs(data["ok"], False)
        self.assertEqual(data["error"], code)
        self.assertTrue(data.get("message"))
        return data

    def test_invalid_preset_single_line_json_fail(self):
        out = self.tmpdir / "should_not_exist.png"
        proc = run_cli("render", "--preset", "not-a-real-preset", "--out", str(out), timeout=60)
        data = self._assert_fail(proc, "UNKNOWN_PRESET")
        self.assertIn("available", data)
        self.assertEqual(set(data["available"]), EXPECTED_PRESETS)
        self.assertFalse(out.exists(), "失败时不得写出 PNG")

    def test_other_bad_args_fail_closed(self):
        out = self.tmpdir / "never.png"
        self._assert_fail(run_cli("render", "--preset", "glass-ring", timeout=60), "BAD_ARGS")
        d = self._assert_fail(
            run_cli("render", "--preset", "glass-ring", "--lighting", "no-such-light",
                    "--out", str(out), timeout=60),
            "UNKNOWN_LIGHTING",
        )
        self.assertEqual(set(d["available"]), EXPECTED_LIGHTING)
        d = self._assert_fail(
            run_cli("render", "--preset", "glass-ring", "--material", "no-such-material",
                    "--out", str(out), timeout=60),
            "UNKNOWN_MATERIAL",
        )
        self.assertEqual(set(d["available"]), EXPECTED_MATERIALS)
        self._assert_fail(
            run_cli("render", "--preset", "glass-ring", "--model", str(self.tmpdir / "x.glb"),
                    "--out", str(out), timeout=60),
            "CONFLICTING_SOURCE",
        )
        self._assert_fail(
            run_cli("render", "--preset", "glass-ring", "--width", "5",
                    "--out", str(out), timeout=60),
            "BAD_SIZE",
        )
        self._assert_fail(run_cli(timeout=60), "BAD_ARGS")
        self.assertFalse(out.exists(), "失败时不得写出 PNG")


if __name__ == "__main__":
    unittest.main()
