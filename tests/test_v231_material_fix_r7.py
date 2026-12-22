#!/usr/bin/env python3
"""Artboard V2.3.1 MATERIAL-FIX-R7 (D1/D2/D3) — material viewer precision fixes.

Covers the four R6 review complaints:
  1. Unified light/dark Studio theme for UI + 3D stage (no navy-black legacy),
     live set_theme switch without WebGL reload in embed protocol.
  2. HD 1440–2048px pseudo texture pipeline, max anisotropy, sRGB mipmapped
     filters, sharpness (Laplacian variance) significantly above R6, and HD
     supersampled PNG export.
  3. Real physical thickness calibration for 6 carriers + slim 0.14–0.28
     quicksand oil cavity while keeping gravity physics intact.
  4. Single-sided cards flip 180° to a pure matte-white paper back
     (MeshStandardMaterial 0xfbfbfb / roughness 0.94 / metalness 0 / env 0.15);
     custom back only attaches when a back layer/face is explicitly supplied.
"""
from __future__ import annotations

import base64
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
EV = Path(r"D:/Github/_v231_runs/run-20261219-v231/MATERIAL_FIX_R7")
SHOTS = EV / "screenshots"
EXPORTS = EV / "exports"
LOGS = EV / "logs"
SHOTS.mkdir(parents=True, exist_ok=True)
EXPORTS.mkdir(parents=True, exist_ok=True)
LOGS.mkdir(parents=True, exist_ok=True)
MATERIAL_SERVER = ROOT / "tools" / "material-viewer" / "viewer_server.py"
DEMO_DIR = ROOT / "tools" / "material-viewer" / "demo"
SHOWCASE_POSTER = Path(r"D:/Github/_v231_runs/run-20261219-v231/SHOWCASE_FINAL/3-双星夜航/export/poster.png")
R6_EV = Path(r"D:/Github/_v231_runs/run-20261219-v231/MATERIAL_LIUMA_R6")
R6_SHOT = R6_EV / "screenshots" / "parallax_single_front.png"
R6_EXPORT = R6_EV / "exports" / "export_parallax_single_720.png"

ALL_CARRIERS = [
    "laser_ticket", "badge", "clear_card", "acrylic_standee", "poster_print",
    "folding_box", "gift_box", "pouch", "bottle_label",
    "quicksand_block", "parallax_holo_card",
]
THICKNESS_LIMITS = {
    "parallax_holo_card": 0.022,
    "laser_ticket": 0.020,
    "clear_card": 0.020,
    "poster_print": 0.012,
    "acrylic_standee": 0.120,
    "quicksand_block": 0.500,
}
EXPECTED_DEPTH = {
    "parallax_holo_card": 0.016,
    "laser_ticket": 0.015,
    "clear_card": 0.016,
    "poster_print": 0.010,
    "acrylic_standee": 0.105,
    "quicksand_block": 0.46,
}
WHITE_SHOT_NAMES = (
    "parallax_single_back_r7_light.png", "parallax_single_back_r7_dark.png",
    "laser_ticket_back_r7.png", "poster_print_back_r7.png",
)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_http(url: str, timeout: float = 20.0) -> bool:
    for _ in range(int(timeout * 10)):
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.1)
    return False


def start_server(layers_dir: Path, port: int):
    proc = subprocess.Popen(
        [sys.executable, str(MATERIAL_SERVER), "--layers", str(layers_dir),
         "--port", str(port), "--no-open"],
        cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"),
    )
    if not wait_http(f"http://127.0.0.1:{port}/api/health"):
        proc.terminate()
        raise RuntimeError("material viewer server did not start")
    return proc


def stop_server(proc):
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def save_data_url(data_url: str, path: Path) -> bytes:
    _, b64 = data_url.split(",", 1)
    data = base64.b64decode(b64)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def srgb_to_lin(c: float) -> float:
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def region_stats(path: Path, box=None) -> dict:
    """Mean RGB / L* / saturation over a normalized (x0,y0,x1,y1) crop."""
    im = Image.open(path).convert("RGB")
    w, h = im.size
    if box is None:
        box = (0.86, 0.36, 0.96, 0.46)
    crop = im.crop((int(w * box[0]), int(h * box[1]), int(w * box[2]), int(h * box[3])))
    st = ImageStat.Stat(crop)
    r, g, b = st.mean
    Y = 0.2126 * srgb_to_lin(r) + 0.7152 * srgb_to_lin(g) + 0.0722 * srgb_to_lin(b)
    L = 116 * (Y ** (1 / 3)) - 16 if Y > 0.008856 else 903.3 * Y
    mx, mn = max(r, g, b), min(r, g, b)
    sat = 0.0 if mx <= 0 else (mx - mn) / mx
    px = im.getpixel((w // 2, h // 2))
    return {
        "rgb": [round(r, 2), round(g, 2), round(b, 2)],
        "L_star": round(L, 2),
        "abs_B_minus_R": round(abs(b - r), 2),
        "saturation": round(sat, 4),
        "center_rgb": list(px),
        "size": [w, h],
    }


def image_diff(path_a: Path, path_b: Path) -> dict:
    a = Image.open(path_a).convert("RGB")
    b = Image.open(path_b).convert("RGB")
    if a.size != b.size:
        b = b.resize(a.size)
    diff = ImageChops.difference(a, b)
    st = ImageStat.Stat(diff)
    mean = sum(st.mean) / 3.0
    g = diff.convert("L")
    hist = g.histogram()
    total = sum(hist) or 1
    changed = sum(hist[12:]) / total
    return {"mean_abs_diff": round(mean, 3), "changed_pct": round(changed * 100.0, 2),
            "bbox": diff.getbbox() is not None}


def lap_var_gray(arr: np.ndarray) -> float:
    a = arr.astype(np.float32)
    lap = a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:] - 4.0 * a[1:-1, 1:-1]
    return float(lap.var())


def lap_var_image(path: Path, box=None) -> float:
    im = Image.open(path).convert("L")
    w, h = im.size
    if box is None:
        box = (0.28, 0.14, 0.72, 0.86)
    crop = im.crop((int(w * box[0]), int(h * box[1]), int(w * box[2]), int(h * box[3])))
    return round(lap_var_gray(np.asarray(crop)), 2)


def readback_png(path: Path, expect_w=None, expect_h=None) -> dict:
    with Image.open(path) as im:
        w, h = im.size
        g = im.convert("RGB")
        st = ImageStat.Stat(g)
        var = [round(x, 2) for x in st.var]
        return {
            "width": w, "height": h, "bytes": path.stat().st_size,
            "size_ok": (expect_w is None or (w == expect_w and h == expect_h)),
            "variance": var, "nonblank": max(var) > 5.0,
        }


def prepare_project(target: Path) -> Path:
    """4-layer demo project + 2K poster + explicit back.png for custom-back tests."""
    target.mkdir(parents=True, exist_ok=True)
    poster = SHOWCASE_POSTER if SHOWCASE_POSTER.is_file() else DEMO_DIR / "hero.png"
    shutil.copyfile(poster, target / "poster.png")
    for name in ("bg.png", "hero.png", "frame_foil.png", "mask_foil.png", "sparkles.png"):
        shutil.copyfile(DEMO_DIR / name, target / name)
    Image.new("RGB", (640, 960), (236, 64, 188)).save(target / "back.png")
    layers = [
        {"id": "bg", "name": "Midnight Atlas", "nameZh": "午夜星图底纹", "file": "bg.png",
         "z": 0.0, "material": "matte-paper", "opacity": 1.0, "strength": 0.3,
         "metalness": 0.1, "scale": 1.0, "relief": 0.1, "mask": None},
        {"id": "hero", "name": "Astral Envoy", "nameZh": "星界使者立绘", "file": "hero.png",
         "z": 0.34, "material": "shimmer", "opacity": 1.0, "strength": 0.46,
         "metalness": 0.05, "scale": 1.0, "relief": 0.18, "mask": None},
        {"id": "frame", "name": "Champagne Filigree", "nameZh": "香槟金新艺术花框",
         "file": "frame_foil.png", "z": 0.7, "material": "gold-foil", "opacity": 1.0,
         "strength": 0.82, "metalness": 0.96, "scale": 1.0, "relief": 0.55,
         "mask": "mask_foil.png", "metal": "champagne"},
        {"id": "sparkles", "name": "Star Dust", "nameZh": "星尘双闪装饰", "file": "sparkles.png",
         "z": 1.0, "material": "star-glitter", "opacity": 1.0, "strength": 0.86,
         "metalness": 0.3, "scale": 1.0, "relief": 0.12, "mask": None, "metal": "silver"},
    ]
    (target / "layers.json").write_text(json.dumps({
        "version": 1, "title": "Astral Voyage · Midnight Atelier",
        "carrier": "parallax_holo_card", "size": [640, 1920], "aspect": 0.333333,
        "background": "#060814", "layers": layers,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (target / "project.json").write_text(json.dumps({
        "project_id": "proj_r7fix000001", "revision": 31, "name": "MATERIAL-FIX-R7",
    }, ensure_ascii=False), encoding="utf-8")
    return target


def prepare_custom_back_project(target: Path) -> Path:
    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SHOWCASE_POSTER, target / "poster.png")
    Image.new("RGB", (628, 924), (16, 36, 196)).save(target / "back.png")
    (target / "layers.json").write_text(json.dumps({
        "version": 1, "title": "Custom Back Project", "carrier": "parallax_holo_card",
        "size": [2000, 2720], "layers": [
            {"id": "front", "name": "Poster Front", "file": "poster.png", "z": 0.0, "material": "natural"},
            {"id": "back", "name": "Back", "file": "back.png", "z": 0.0, "face": "back", "material": "natural"},
        ],
    }, ensure_ascii=False), encoding="utf-8")
    (target / "project.json").write_text('{"project_id":"proj_r7customback","revision":2}', encoding="utf-8")
    return target
class TestMaterialFixR7Source(unittest.TestCase):
    """Static contract markers for D1/D2/D3 precision fixes (no browser)."""

    def test_source_contract_markers_r7(self):
        app = (ROOT / "tools/material-viewer/app.js").read_text(encoding="utf-8")
        px = (ROOT / "tools/material-viewer/parallax_card.js").read_text(encoding="utf-8")
        qs = (ROOT / "tools/material-viewer/quicksand.js").read_text(encoding="utf-8")
        css = (ROOT / "tools/material-viewer/style.css").read_text(encoding="utf-8")
        html = (ROOT / "tools/material-viewer/index.html").read_text(encoding="utf-8")

        # 1. unified Studio theme tokens + live stage palette + flat flip UI
        for needle in ("STAGE_PALETTES", "#ECEEF2", "#E0E2E6", "#17171B", "#111114",
                       "#8FAEFF", "#3B6CF6", "isSingleSidedFlatCarrier", "btnFlipFlat",
                       "isExplicitBackLayer", "SingleSidedPaperBack"):
            self.assertIn(needle, app, f"app.js missing {needle}")
        for needle in ("--bg: #F7F7F8", "--surface: #FFFFFF", "--surface-2: #F1F1F3",
                       "--border: rgba(0, 0, 0, 0.10)", "--text: #141416", "--muted: #5A5A64",
                       "--accent: #3B6CF6", "--gemini: linear-gradient(135deg, #3B6CF6 0%, #8B5CF6 55%, #EC4899 100%)",
                       "--bg: #151517", "--surface: #1E1E22", "--surface-2: #26262B",
                       "--border: rgba(255, 255, 255, 0.12)", "--text: #F4F4F6",
                       "--muted: #A2A2AD", "--accent: #8FAEFF", "--stage-bg: #ECEEF2"):
            self.assertIn(needle, css, f"style.css missing token {needle}")
        for forbidden in ("#090d1a", "#0a0e1d", "#07080b", "#e2c275", "#cfeaff",
                          'html.studio-embed[data-theme="light"]'):
            self.assertNotIn(forbidden, css, f"style.css still contains legacy {forbidden}")
        self.assertIn('data-theme="dark"', html)
        self.assertIn('content="light dark"', html)
        self.assertIn('min="0.14" max="0.28"', html)
        self.assertIn('id="btnFlipFlat"', html)
        self.assertIn('id="flatFlipControls"', html)

        # 2. HD texture pipeline / max anisotropy / supersampled export
        for needle in ("setParallaxMaxAnisotropy", "renderer.capabilities.getMaxAnisotropy()",
                       "renderer.setPixelRatio(ss)", "supersample", "texture_info",
                       "back_info", "renderer_info"):
            self.assertIn(needle, app, f"app.js missing R7 marker {needle}")
        self.assertNotIn("Math.min(8,", app, "anisotropy must not be capped at 8")
        self.assertIn("PSEUDO_TEXTURE_MIN_SIDE = 1440", px)
        self.assertIn("PSEUDO_TEXTURE_MAX_SIDE = 2048", px)
        for needle in ("setParallaxMaxAnisotropy", "THREE.LinearMipmapLinearFilter",
                       "THREE.LinearFilter", "THREE.SRGBColorSpace", "ctx.clip()"):
            self.assertIn(needle, px, f"parallax_card.js missing {needle}")
        self.assertNotIn("blur(13px)", px, "hero plate must not be feathered/blurred")
        self.assertNotIn("#0a0e1d", px, "fake rainbow back colors must be gone")
        pseudo_block = px.split("export function buildPseudoTextures", 1)[1].split(
            "export function makeCardBackTexture", 1)[0]
        self.assertNotIn("768", pseudo_block, "pseudo texture canvas must not be 768px")
        self.assertIn("#fbfbfb", px)

        # 3. physical thickness + quicksand slim cavity
        for needle in ("ratio: 0.68, height: 4.28, depth: 0.016",   # parallax_holo_card
                       "ratio: 1 / 3, height: 4.62, depth: 0.015",   # laser_ticket
                       "ratio: 2 / 3, height: 4.38, depth: 0.016",   # clear_card
                       "ratio: 2 / 3, height: 4.72, depth: 0.010",   # poster_print
                       "ratio: 2 / 3, height: 4.24, depth: 0.105",   # acrylic_standee
                       "ratio: 0.74, height: 3.85, depth: 0.46"):    # quicksand_block
            self.assertIn(needle, app, f"app.js thickness marker missing: {needle}")
        for forbidden in ("depth: 0.048", "depth: 0.045", "depth: 0.18",
                          "depth: 0.022", "depth: 1.06", "depth: 0.07"):
            self.assertNotIn(forbidden, app, f"app.js still has old depth {forbidden}")
        for needle in ("QUICKSAND_CAVITY_MIN = 0.14", "QUICKSAND_CAVITY_MAX = 0.28",
                       "cavity: 0.22", "depth || 0.46"):
            self.assertIn(needle, qs, f"quicksand.js missing {needle}")
        for forbidden in ("0.24, 0.62", "1.06"):
            self.assertNotIn(forbidden, qs, f"quicksand.js still has old cavity {forbidden}")

        # 4. pure matte-white paper back material (exact R7 parameters)
        for needle in ("color: 0xfbfbfb, roughness: 0.94, metalness: 0.0, envMapIntensity: 0.15",
                       "ParallaxCardBack:", "customBackTex", "plain-paper"):
            self.assertIn(needle, app, f"app.js missing white-back marker {needle}")
        self.assertNotIn("createParallaxMaterial({ map: backTex", app,
                         "back must not use holographic parallax shader")
        self.assertNotIn("HOLOGRAPHIC PARALLAX CARD", px)

    def test_js_syntax_with_node(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node unavailable")
        js_files = sorted((ROOT / "tools/material-viewer").glob("*.js"))
        self.assertGreaterEqual(len(js_files), 4)
        for js in js_files:
            r = subprocess.run([node, "--input-type=module", "--check"],
                               input=js.read_text(encoding="utf-8"), capture_output=True,
                               text=True, encoding="utf-8", timeout=30)
            self.assertEqual(r.returncode, 0, f"{js.name}: {r.stderr}")
class TestMaterialFixR7Browser(unittest.TestCase):
    """Real Playwright WebGL2 runs (SwiftShader) for D1/D2/D3."""

    @classmethod
    def setUpClass(cls):
        if Image is None:
            raise unittest.SkipTest("PIL unavailable")
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except Exception:
            raise unittest.SkipTest("playwright unavailable")
        from _runtime import discover
        cls._tmp = Path(tempfile.mkdtemp(prefix="r7_fix_"))
        cls.fixture = prepare_project(cls._tmp / "project")
        cls.port = free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.proc = start_server(cls.fixture, cls.port)
        cls.metrics = {
            "run": "run-20261219-v231/MATERIAL-FIX-R7/attempt-1",
            "product_version": "2.3.0",
            "source": {"poster": str(SHOWCASE_POSTER), "fixture_layers": 4},
            "assertions": {},
            "theme": {}, "textures": {"sharpness": {}}, "thickness": {},
            "white_back": {}, "physics": {},
        }
        cls._pw_cm = None
        cls._pw = None
        try:
            from playwright.sync_api import sync_playwright
            cls._pw_cm = sync_playwright()
            cls._pw = cls._pw_cm.__enter__()
            cls.browser = cls._pw.chromium.launch(
                executable_path=discover()["chromium"]["path"],
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        except Exception:
            stop_server(cls.proc)
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "browser", None):
                cls.browser.close()
        finally:
            if cls._pw_cm is not None:
                try:
                    cls._pw_cm.__exit__(None, None, None)
                except Exception:
                    pass
            stop_server(cls.proc)
            shutil.rmtree(cls._tmp, ignore_errors=True)
            try:
                cls._write_metrics()
            except Exception as exc:  # pragma: no cover
                print("metrics write failed:", exc, file=sys.stderr)

    @classmethod
    def _write_metrics(cls):
        (EV / "metrics.json").write_text(
            json.dumps(cls.metrics, ensure_ascii=False, indent=2), encoding="utf-8")
        (LOGS / "r7_metrics.json").write_text(
            json.dumps(cls.metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    def _record(self, name, data):
        self.metrics["assertions"][name] = data
        self.__class__._write_metrics()

    def _new_page(self, viewport=(1080, 900)):
        page = self.browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
        errors = []
        page.on("pageerror", lambda e: errors.append("PAGEERROR: " + str(e)))
        return page, errors

    def _gl_error(self, page):
        return page.evaluate("""() => {
            const c = document.getElementById('scene');
            const gl = c ? (c.getContext('webgl2') || c.getContext('webgl')) : null;
            return gl ? { lost: gl.isContextLost(), err: gl.getError() } : { lost: true, err: -1 };
        }""")

    def _shot(self, page, name, selector="#scene"):
        path = SHOTS / name
        path.parent.mkdir(parents=True, exist_ok=True)
        page.locator(selector).screenshot(path=str(path))
        return path

    def _sanity(self, page):
        gl = self._gl_error(page)
        self.assertFalse(gl["lost"])
        self.assertEqual(gl["err"], 0)

    def _load_single_parallax(self, page, theme="light"):
        page.evaluate("() => { MaterialViewer.setAutoOrbit(false); MaterialViewer.setLighting('studio'); }")
        ok = page.evaluate("""async () => await MaterialViewer.setSource({
            image_url: '/project/poster.png', project_id: 'proj_r7fix000001',
            artifact_id: 'art_r7poster0001', revision: 31, title: '双星夜航 Poster'})""")
        self.assertTrue(ok)
        page.wait_for_function("() => MaterialViewer.ready && MaterialViewer.state.texturesReady",
                               timeout=30000)
        page.wait_for_timeout(450)
        page.evaluate("(t) => { MaterialViewer.setTheme(t); MaterialViewer.setCarrier('parallax_holo_card'); }", theme)
        page.wait_for_timeout(350)
        page.evaluate("() => { MaterialViewer.setCardTilt({x:0,y:0,z:0}); MaterialViewer.setCardFinish('gold'); }")
        page.wait_for_timeout(350)
    def _theme_probe(self, page):
        return page.evaluate("""() => {
            const cs = getComputedStyle(document.documentElement);
            const pick = (n) => cs.getPropertyValue(n).trim();
            const bg = (sel) => {
                const el = document.querySelector(sel);
                return el ? getComputedStyle(el).backgroundColor : null;
            };
            const fg = (sel) => {
                const el = document.querySelector(sel);
                return el ? getComputedStyle(el).color : null;
            };
            return {
                theme: document.documentElement.getAttribute('data-theme'),
                state_theme: MaterialViewer.state.theme,
                vars: {
                    bg: pick('--bg'), surface: pick('--surface'), surface_2: pick('--surface-2'),
                    border: pick('--border'), text: pick('--text'), muted: pick('--muted'),
                    accent: pick('--accent'), gemini: pick('--gemini'),
                },
                body_bg: bg('body'),
                panel_bg: bg('.panel'),
                status_pill_bg: bg('.status-pill'),
                fx_primary_bg: bg('.fx-primary'),
                panel_title_color: fg('.panel-head h2'),
                muted_color: fg('.brand-kicker'),
            };
        }""")

    def test_01_unified_theme_tokens_and_live_light_dark_stage(self):
        page, errors = self._new_page(viewport=(1080, 900))
        try:
            page.goto(self.base + "/?carrier=parallax_holo_card&theme=light", wait_until="load")
            page.wait_for_function("() => window.MaterialViewer && MaterialViewer.ready", timeout=60000)
            page.evaluate("() => { MaterialViewer.setAutoOrbit(false); MaterialViewer.setLighting('studio'); }")
            page.wait_for_timeout(500)

            light = self._theme_probe(page)
            self.assertEqual(light["theme"], "light")
            self.assertEqual(light["state_theme"], "light")
            self.assertEqual(light["body_bg"], "rgb(247, 247, 248)")
            self.assertEqual(light["panel_bg"], "rgb(255, 255, 255)")
            self.assertEqual(light["status_pill_bg"], "rgb(241, 241, 243)")
            self.assertEqual(light["fx_primary_bg"], "rgb(59, 108, 246)")
            self.assertEqual(light["panel_title_color"], "rgb(20, 20, 22)")
            self.assertEqual(light["muted_color"], "rgb(90, 90, 100)")
            self.assertIn("#3b6cf6", light["vars"]["gemini"].lower())
            light_png = self._shot(page, "theme_light_stage.png", "#stage")
            lstat = region_stats(light_png)
            self.assertGreaterEqual(lstat["L_star"], 88.0, f"light stage too dark: {lstat}")
            self.assertGreater(min(lstat["rgb"]), 210, lstat)
            self._record("light_stage_L_ge_88", {"passed": True, **lstat})

            page.evaluate("() => MaterialViewer.setTheme('dark')")
            page.wait_for_timeout(550)
            dark = self._theme_probe(page)
            self.assertEqual(dark["theme"], "dark")
            self.assertEqual(dark["state_theme"], "dark")
            self.assertEqual(dark["body_bg"], "rgb(21, 21, 23)")
            self.assertEqual(dark["panel_bg"], "rgb(30, 30, 34)")
            self.assertEqual(dark["status_pill_bg"], "rgb(38, 38, 43)")
            self.assertEqual(dark["fx_primary_bg"], "rgb(143, 174, 255)")
            self.assertEqual(dark["panel_title_color"], "rgb(244, 244, 246)")
            self.assertEqual(dark["muted_color"], "rgb(162, 162, 173)")
            dark_png = self._shot(page, "theme_dark_stage.png", "#stage")
            dstat = region_stats(dark_png)
            self.assertLessEqual(dstat["abs_B_minus_R"], 6.0, f"dark stage has blue cast: {dstat}")
            self.assertLess(dstat["L_star"], 30.0, dstat)
            self._record("dark_stage_neutral_abs_B_minus_R_le_6", {"passed": True, **dstat})

            page.evaluate("() => MaterialViewer.setTheme('light')")
            page.wait_for_timeout(350)
            self.assertEqual(self._theme_probe(page)["theme"], "light")
            self.metrics["theme"].update({
                "standalone": {"light": light, "dark": dark},
                "light_stage": lstat, "dark_stage": dstat,
                "expected_tokens": {
                    "light": {"bg": "#F7F7F8", "surface": "#FFFFFF", "surface_2": "#F1F1F3",
                              "border": "rgba(0,0,0,0.10)", "text": "#141416", "muted": "#5A5A64",
                              "accent": "#3B6CF6"},
                    "dark": {"bg": "#151517", "surface": "#1E1E22", "surface_2": "#26262B",
                             "border": "rgba(255,255,255,0.12)", "text": "#F4F4F6", "muted": "#A2A2AD",
                             "accent": "#8FAEFF"},
                },
            })
            self._sanity(page)
            self.assertEqual(errors, [])
        finally:
            page.close()

    def test_02_parallax_hd_sharpness_whiteback_export_and_tilt(self):
        page, errors = self._new_page(viewport=(1080, 900))
        try:
            page.goto(self.base + "/?carrier=parallax_holo_card&theme=light", wait_until="load")
            page.wait_for_function("() => window.MaterialViewer && MaterialViewer.ready", timeout=60000)
            page.evaluate("() => { MaterialViewer.setAutoOrbit(false); MaterialViewer.setLighting('studio'); }")
            page.wait_for_timeout(500)

            # layered project regression: tilt + plain-paper back
            page.evaluate("() => MaterialViewer.setCardTilt({x:0,y:0,z:0})")
            page.wait_for_timeout(220)
            layered = page.evaluate("() => MaterialViewer.getSummary()")
            self.assertEqual(layered["carrier"], "parallax_holo_card")
            self.assertEqual(layered["carrier_info"].get("source_mode"), "layered")
            self.assertEqual(layered["carrier_info"].get("back_mode"), "plain-paper")
            self.assertEqual(layered["fx"]["parallax"]["material_count"], 5)
            lf = self._shot(page, "parallax_layered_front_r7.png")
            page.evaluate("() => MaterialViewer.setCardTilt({y:-22})")
            page.wait_for_timeout(280)
            ll = self._shot(page, "parallax_layered_left22_r7.png")
            page.evaluate("() => MaterialViewer.setCardTilt({y:22})")
            page.wait_for_timeout(280)
            lr = self._shot(page, "parallax_layered_right22_r7.png")
            d_lf = image_diff(lf, ll)
            d_fr = image_diff(lf, lr)
            d_lr = image_diff(ll, lr)
            for name, d in (("front_left", d_lf), ("front_right", d_fr), ("left_right", d_lr)):
                self.assertGreater(d["mean_abs_diff"], 1.5, f"layered tilt {name}: {d}")
                self.assertGreater(d["changed_pct"], 2.0, f"layered tilt {name}: {d}")
            self._record("layered_parallax_tilt_preserved",
                         {"passed": True, "front_left": d_lf, "front_right": d_fr, "left_right": d_lr})

            # single studio poster -> 4 pseudo depth plates (HD)
            self._load_single_parallax(page, "light")
            summ = page.evaluate("() => MaterialViewer.getSummary()")
            info = summ["carrier_info"]
            self.assertEqual(info.get("source_mode"), "pseudo")
            self.assertEqual(info.get("depth"), 0.016)
            self.assertLessEqual(info.get("depth"), THICKNESS_LIMITS["parallax_holo_card"])
            self.assertEqual(info.get("back_mode"), "plain-paper")
            self.assertEqual(info.get("texture_size"), [1440, 2048])
            tex_info = info.get("texture_info") or {}
            self.assertGreaterEqual(tex_info.get("max_anisotropy", 0), 1)
            self.assertEqual(tex_info.get("anisotropy"), tex_info.get("max_anisotropy"),
                             f"texture anisotropy not at GPU max: {tex_info}")
            self.assertEqual(tex_info.get("color_space"), "srgb")
            self.assertEqual(tex_info.get("min_filter"), "LinearMipmapLinearFilter")
            self.assertEqual(tex_info.get("mag_filter"), "LinearFilter")
            back_info = info.get("back_info") or {}
            self.assertEqual(back_info.get("mode"), "plain-paper")
            self.assertEqual(back_info.get("type"), "MeshStandardMaterial")
            self.assertAlmostEqual(back_info.get("roughness"), 0.94, places=3)
            self.assertAlmostEqual(back_info.get("metalness"), 0.0, places=3)
            self.assertAlmostEqual(back_info.get("envMapIntensity"), 0.15, places=3)
            self.assertFalse(back_info.get("has_map"))
            self.assertFalse(back_info.get("has_holo"))
            roles = {l["role"]: l for l in summ["fx"]["parallax"]["layers"]}
            self.assertEqual(set(roles), {"bg", "hero", "effects", "frame"})
            self.assertAlmostEqual(roles["bg"]["depth"], -0.20, places=3)
            self.assertAlmostEqual(roles["hero"]["depth"], 0.28, places=3)
            self.assertAlmostEqual(roles["effects"]["depth"], 0.15, places=3)
            self.assertAlmostEqual(roles["frame"]["depth"], 0.0, places=3)
            self.assertEqual(summ["fx"]["parallax"]["material_count"], 5)
            self.assertEqual(summ["fx"]["parallax"]["back_mode"], "plain-paper")
            ren = summ.get("renderer_info") or {}
            self.assertEqual(ren.get("pixel_ratio"), 1.0)
            self.assertEqual(ren.get("max_anisotropy"), tex_info.get("max_anisotropy"))

            front_light = self._shot(page, "parallax_single_front_r7_light.png")
            self._shot(page, "stage_light_parallax.png", "#stage")
            light_region = region_stats(SHOTS / "stage_light_parallax.png")
            self.assertGreaterEqual(light_region["L_star"], 88.0, light_region)

            # tilt ±22° keeps shader parallax alive with tight z spacing
            page.evaluate("() => MaterialViewer.setCardTilt({y:-22})")
            page.wait_for_timeout(280)
            left = self._shot(page, "parallax_single_left22_r7.png")
            page.evaluate("() => MaterialViewer.setCardTilt({y:22})")
            page.wait_for_timeout(280)
            right = self._shot(page, "parallax_single_right22_r7.png")
            page.evaluate("() => MaterialViewer.setCardTilt({x:0,y:0,z:0})")
            page.wait_for_timeout(240)
            p_fl = image_diff(front_light, left)
            p_fr = image_diff(front_light, right)
            p_lr = image_diff(left, right)
            for name, d in (("front_left", p_fl), ("front_right", p_fr), ("left_right", p_lr)):
                self.assertGreater(d["mean_abs_diff"], 1.5, f"pseudo tilt {name}: {d}")
                self.assertGreater(d["changed_pct"], 2.0, f"pseudo tilt {name}: {d}")
            self._record("pseudo_parallax_tilt_preserved",
                         {"passed": True, "front_left": p_fl, "front_right": p_fr, "left_right": p_lr})

            # flip 180° in light theme -> pure matte-white paper back
            page.evaluate("() => MaterialViewer.flipCard({instant:true})")
            page.wait_for_timeout(320)
            flip_state = page.evaluate("() => MaterialViewer.getState()")
            self.assertTrue(flip_state["flip"]["flip"])
            self.assertAlmostEqual(flip_state["flip"]["flip_deg"], 180.0, delta=0.5)
            back_light = self._shot(page, "parallax_single_back_r7_light.png")
            back_light_stats = region_stats(back_light, box=(0.42, 0.42, 0.58, 0.58))
            self.assertGreaterEqual(min(back_light_stats["rgb"]), 225.0, back_light_stats)
            self.assertLess(back_light_stats["saturation"], 0.05, back_light_stats)
            self.assertGreaterEqual(min(back_light_stats["center_rgb"]), 225, back_light_stats)
            d_flip = image_diff(front_light, back_light)
            self.assertGreater(d_flip["mean_abs_diff"], 2.0, d_flip)
            self.assertGreater(d_flip["changed_pct"], 3.0, d_flip)
            self._record("parallax_white_back_light", {"passed": True, **back_light_stats})

            # dark theme live switch + dark back
            page.evaluate("() => MaterialViewer.setTheme('dark')")
            page.wait_for_timeout(450)
            dark_front = self._shot(page, "parallax_single_front_r7_dark.png")
            self._shot(page, "stage_dark_parallax.png", "#stage")
            dark_region = region_stats(SHOTS / "stage_dark_parallax.png")
            self.assertLessEqual(dark_region["abs_B_minus_R"], 6.0, dark_region)
            back_dark = self._shot(page, "parallax_single_back_r7_dark.png")
            back_dark_stats = region_stats(back_dark, box=(0.42, 0.42, 0.58, 0.58))
            self.assertGreaterEqual(min(back_dark_stats["rgb"]), 225.0, back_dark_stats)
            self.assertLess(back_dark_stats["saturation"], 0.05, back_dark_stats)
            self.assertGreaterEqual(min(back_dark_stats["center_rgb"]), 225, back_dark_stats)
            self._record("parallax_white_back_dark", {"passed": True, **back_dark_stats})
            page.evaluate("() => { MaterialViewer.flipCard({instant:true}); MaterialViewer.setTheme('light'); }")
            page.wait_for_timeout(400)

            # HD export: 720 (exact size, 2x supersampled) + default 1600×1600
            ex720 = page.evaluate("async () => await MaterialViewer.exportPng({width: 720, height: 720})")
            self.assertTrue(ex720.get("ok"))
            self.assertEqual((ex720.get("width"), ex720.get("height")), (720, 720))
            self.assertEqual(ex720.get("pixel_ratio"), 2)
            self.assertEqual(ex720.get("color", {}).get("output"), "sRGB")
            p720 = EXPORTS / "export_parallax_r7_720.png"
            save_data_url(ex720["data_url"], p720)
            rb720 = readback_png(p720, 720, 720)
            self.assertTrue(rb720["size_ok"] and rb720["nonblank"], rb720)
            self.assertGreater(rb720["bytes"], 20000)
            exdef = page.evaluate("async () => await MaterialViewer.exportPng()")
            self.assertTrue(exdef.get("ok"))
            self.assertEqual((exdef.get("width"), exdef.get("height")), (1600, 1600))
            self.assertEqual(exdef.get("pixel_ratio"), 2)
            pdef = EXPORTS / "export_parallax_r7_default.png"
            save_data_url(exdef["data_url"], pdef)
            rbdef = readback_png(pdef, 1600, 1600)
            self.assertTrue(rbdef["size_ok"] and rbdef["nonblank"], rbdef)
            self.assertGreater(rbdef["bytes"], 100000)
            self._record("hd_export_720_and_default", {"passed": True, "720": rb720, "default": rbdef})

            # sharpness: R6 768px plate upscaled to 2K display vs R7 1440×2048 downscaled
            src = Image.open(SHOWCASE_POSTER).convert("RGB")
            if src.width < 1440:
                src = src.resize((1440, round(1440 * src.height / src.width)), Image.Resampling.BICUBIC)
            aspect = 0.6762174940898347
            r6_tex = src.resize((768, round(768 / aspect)), Image.Resampling.BILINEAR)
            # R7 hero uses cover-crop into (1440, 2048)
            scale = max(1440 / src.width, 2048 / src.height)
            dw, dh = round(src.width * scale), round(src.height * scale)
            r7_cover = src.resize((dw, dh), Image.Resampling.BILINEAR)
            left_px = (dw - 1440) // 2
            top_px = (dh - 2048) // 2
            r7_tex = r7_cover.crop((left_px, top_px, left_px + 1440, top_px + 2048))
            disp = (950, 1350)
            r6_disp = r6_tex.resize(disp, Image.Resampling.BILINEAR)
            r7_disp = r7_tex.resize(disp, Image.Resampling.LANCZOS)
            db = (int(disp[0] * 0.12), int(disp[1] * 0.06), int(disp[0] * 0.88), int(disp[1] * 0.94))
            v6 = lap_var_gray(np.asarray(r6_disp.convert("L").crop(db)))
            v7 = lap_var_gray(np.asarray(r7_disp.convert("L").crop(db)))
            ratio = v7 / max(v6, 1e-9)
            self.assertGreater(ratio, 1.5, f"R7 texture sharpness not significantly higher: {v6:.1f} -> {v7:.1f}")
            r7_shot_var = lap_var_image(front_light)
            sharp = {
                "display_card_px": list(disp),
                "r6_texture_px": [768, round(768 / aspect)],
                "r7_texture_px": [1440, 2048],
                "r6_display_laplacian_var": round(v6, 2),
                "r7_display_laplacian_var": round(v7, 2),
                "display_ratio": round(ratio, 3),
                "r7_screenshot_laplacian_var": r7_shot_var,
                "method": "same source poster -> R6 768px plate upscaled to 950x1350 display vs R7 1440x2048 plate downscaled with Lanczos; Laplacian variance on central card ROI",
            }
            self.metrics["textures"].update({
                "pseudo_resolution": info.get("texture_size"),
                "texture_info": tex_info,
                "renderer_info": ren,
                "anisotropy_enabled": tex_info.get("anisotropy") == tex_info.get("max_anisotropy"),
                "export_720": rb720, "export_default": rbdef,
                "sharpness": {**self.metrics["textures"].get("sharpness", {}), **sharp},
            })
            self.metrics["thickness"]["parallax_holo_card"] = {
                "depth": info.get("depth"), "limit": THICKNESS_LIMITS["parallax_holo_card"], "pass": True}
            self.metrics["white_back"].update({
                "parallax_single_light": {"back_mode": info.get("back_mode"), "back_info": back_info,
                                          "stats": back_light_stats, "flip_deg": flip_state["flip"]["flip_deg"]},
                "parallax_single_dark": {"back_mode": info.get("back_mode"), "stats": back_dark_stats},
                "parallax_flip_diff": d_flip,
            })
            self.metrics["physics"]["parallax_layered_tilt"] = {
                "front_left": d_lf, "front_right": d_fr, "left_right": d_lr}
            self.metrics["physics"]["parallax_single_tilt"] = {
                "front_left": p_fl, "front_right": p_fr, "left_right": p_lr}
            self._sanity(page)
            self.assertEqual(errors, [])
        finally:
            page.close()
    def test_03_thickness_quicksand_gravity_and_single_sided_white_backs(self):
        page, errors = self._new_page(viewport=(1080, 900))
        try:
            page.goto(self.base + "/?carrier=parallax_holo_card&theme=light", wait_until="load")
            page.wait_for_function("() => window.MaterialViewer && MaterialViewer.ready", timeout=60000)
            page.evaluate("() => { MaterialViewer.setAutoOrbit(false); MaterialViewer.setLighting('studio'); }")
            page.wait_for_timeout(450)

            # physical thickness sweep
            sweep = page.evaluate("""async (carriers) => {
                const out = {};
                for (const c of carriers) {
                    MaterialViewer.setCarrier(c, {manual: true});
                    await new Promise(r => setTimeout(r, 160));
                    const s = MaterialViewer.getSummary();
                    out[c] = { carrier: s.carrier, depth: s.carrier_info ? s.carrier_info.depth : null,
                               info: s.carrier_info || {} };
                }
                return out;
            }""", ALL_CARRIERS)
            self.assertEqual(len(sweep), 11)
            thickness_metrics = {}
            for carrier, limit in THICKNESS_LIMITS.items():
                d = sweep[carrier]["depth"]
                self.assertIsNotNone(d, f"missing depth for {carrier}")
                self.assertAlmostEqual(d, EXPECTED_DEPTH[carrier], places=4, msg=carrier)
                self.assertLessEqual(d, limit, f"{carrier} still too thick: {d} > {limit}")
                thickness_metrics[carrier] = {
                    "depth": d, "limit": limit, "expected": EXPECTED_DEPTH[carrier],
                    "height_ratio_pct": round((d / (sweep[carrier]["info"].get("height") or 1)) * 100, 2)
                    if sweep[carrier]["info"].get("height") else None,
                    "pass": True,
                }
            for carrier in ALL_CARRIERS:
                self.assertEqual(sweep[carrier]["carrier"], carrier)
            self.metrics["thickness"].update(thickness_metrics)
            self._record("thickness_limits", {"passed": True, "values": {k: v["depth"] for k, v in thickness_metrics.items()}})

            # quicksand block slim cavity + gravity physics preserved (single 2K poster, like R6)
            self._load_single_parallax(page, "light")
            page.wait_for_timeout(350)
            page.evaluate("() => MaterialViewer.setCarrier('quicksand_block', {manual: true})")
            page.wait_for_timeout(500)
            qsumm = page.evaluate("() => MaterialViewer.getSummary()")
            qinfo = qsumm["carrier_info"]
            self.assertEqual(qinfo.get("kind"), "quicksand")
            self.assertEqual(qinfo.get("depth"), 0.46)
            self.assertLessEqual(qinfo.get("cavity_half", [0, 0, 1])[2], 0.141)
            self.assertAlmostEqual(qinfo.get("cavity"), 0.22, places=2)
            self.assertGreaterEqual(qinfo.get("particle_count", 0), 600)
            self.assertLessEqual(qinfo.get("particle_count", 0), 1200)
            ui = page.evaluate("""() => {
                const el = document.getElementById('qCavity');
                const fx = document.getElementById('fxSection');
                const qc = document.getElementById('quicksandControls');
                const pc = document.getElementById('parallaxControls');
                const ff = document.getElementById('flatFlipControls');
                return { min: el.min, max: el.max, step: el.step, value: el.value,
                         out: document.getElementById('qCavityOut').textContent,
                         fxHidden: fx.hidden, qHidden: qc.hidden,
                         pHidden: pc.hidden, flatHidden: ff.hidden };
            }""")
            self.assertEqual((ui["min"], ui["max"]), ("0.14", "0.28"), ui)
            self.assertFalse(ui["fxHidden"])
            self.assertFalse(ui["qHidden"])
            self.assertTrue(ui["pHidden"])
            self.assertTrue(ui["flatHidden"])
            hi = page.evaluate("() => { MaterialViewer.setQuicksandOptions({cavity: 0.56}); return MaterialViewer.getState().quicksand; }")
            self.assertAlmostEqual(hi["cavity"], 0.28, places=3)
            self.assertAlmostEqual(hi["cavity_half"][2], 0.14, delta=0.011)
            lo = page.evaluate("() => { MaterialViewer.setQuicksandOptions({cavity: 0.05}); return MaterialViewer.getState().quicksand; }")
            self.assertAlmostEqual(lo["cavity"], 0.14, places=3)
            self.assertAlmostEqual(lo["cavity_half"][2], 0.07, delta=0.011)
            page.evaluate("() => { MaterialViewer.setQuicksandOptions({cavity: 0.22}); MaterialViewer.setCarrierTilt({x:0,y:0,z:0}); }")
            page.wait_for_timeout(250)

            shake = page.evaluate("() => window.__MATERIAL_LAB__.shakeQuicksand()")
            self.assertTrue(shake.get("ok"))
            self.assertEqual(shake.get("shake_count"), 1)
            t0 = page.evaluate("() => { MaterialViewer.stepQuicksand(0.25); return MaterialViewer.getState(); }")
            q0 = t0["quicksand"]
            page.wait_for_timeout(120)
            self._shot(page, "liuma_T0_r7.png", "#stage")
            t1 = page.evaluate("""() => {
                MaterialViewer.setCarrierTilt({z: 60});
                MaterialViewer.stepQuicksand(1.5);
                return MaterialViewer.getState();
            }""")
            q1 = t1["quicksand"]
            g1 = q1["gravity_local"]
            self.assertAlmostEqual(g1[0], -0.866, delta=0.03)
            self.assertAlmostEqual(g1[1], -0.5, delta=0.03)
            self.assertAlmostEqual(t1["tilt_deg"]["z"], 60.0, delta=0.1)
            page.wait_for_timeout(120)
            self._shot(page, "liuma_T1_r7.png", "#stage")
            t2 = page.evaluate("""() => {
                MaterialViewer.setCarrierTilt({z: -60});
                MaterialViewer.stepQuicksand(1.5);
                return MaterialViewer.getState();
            }""")
            q2 = t2["quicksand"]
            g2 = q2["gravity_local"]
            self.assertAlmostEqual(g2[0], 0.866, delta=0.03)
            self.assertAlmostEqual(g2[1], -0.5, delta=0.03)
            self.assertAlmostEqual(t2["tilt_deg"]["z"], -60.0, delta=0.1)
            page.wait_for_timeout(120)
            self._shot(page, "liuma_T2_r7.png", "#stage")

            c0, c1, c2 = q0["centroid"], q1["centroid"], q2["centroid"]
            self.assertLess(c1[0], c0[0] - 0.30, f"T1 did not slide left: {c0} -> {c1}")
            self.assertLess(c1[1], c0[1] - 0.20, f"T1 did not fall down: {c0} -> {c1}")
            self.assertGreater(c2[0], c1[0] + 0.6, f"T2 did not reverse right: {c1} -> {c2}")
            self.assertGreater(c2[0], 0.2, f"T2 centroid should settle right: {c2}")
            self.assertLess(c2[1], -0.8, f"T2 centroid should sit low: {c2}")
            for st in (q1, q2):
                half = st["cavity_half"]
                for axis in range(3):
                    self.assertLessEqual(abs(st["centroid"][axis]), half[axis] + 0.02)
            d01 = image_diff(SHOTS / "liuma_T0_r7.png", SHOTS / "liuma_T1_r7.png")
            d12 = image_diff(SHOTS / "liuma_T1_r7.png", SHOTS / "liuma_T2_r7.png")
            d02 = image_diff(SHOTS / "liuma_T0_r7.png", SHOTS / "liuma_T2_r7.png")
            for name, d in (("T0_T1", d01), ("T1_T2", d12), ("T0_T2", d02)):
                self.assertGreater(d["mean_abs_diff"], 1.5, f"{name}: {d}")
                self.assertGreater(d["changed_pct"], 2.0, f"{name}: {d}")
            self.metrics["physics"]["quicksand"] = {
                "depth": qinfo.get("depth"),
                "cavity_default": qinfo.get("cavity"),
                "cavity_half_default": qinfo.get("cavity_half"),
                "cavity_clamp_high": {"cavity": hi["cavity"], "half_z": hi["cavity_half"][2]},
                "cavity_clamp_low": {"cavity": lo["cavity"], "half_z": lo["cavity_half"][2]},
                "T0_centroid": c0, "T1_centroid": c1, "T2_centroid": c2,
                "g1": g1, "g2": g2, "diff_T0_T1": d01, "diff_T1_T2": d12, "diff_T0_T2": d02,
                "particle_count": q0["particle_count"], "shapes": q0["shapes"],
                "shake_count": q0["shake_count"], "sim_time": q2["sim_time"],
            }
            self._record("quicksand_gravity_physics_preserved",
                         {"passed": True, "T0": c0, "T1": c1, "T2": c2})

            # flat single-sided carriers: laser ticket + print poster flip to white paper back
            flats = {}
            for carrier, shot_name in (("laser_ticket", "laser_ticket_back_r7.png"),
                                       ("poster_print", "poster_print_back_r7.png")):
                page.evaluate("(c) => MaterialViewer.setCarrier(c, {manual: true})", carrier)
                page.wait_for_timeout(420)
                before = page.evaluate("() => MaterialViewer.getState()")
                self.assertFalse(before["flip"]["flip"], carrier)
                page.evaluate("() => MaterialViewer.flipCard({instant: true})")
                page.wait_for_timeout(320)
                st = page.evaluate("() => MaterialViewer.getState()")
                self.assertTrue(st["flip"]["flip"], carrier)
                self.assertAlmostEqual(st["flip"]["flip_deg"], 180.0, delta=0.5)
                shot_path = self._shot(page, shot_name, "#stage")
                stats = region_stats(shot_path, box=(0.43, 0.43, 0.57, 0.57))
                self.assertGreaterEqual(min(stats["rgb"]), 225.0, f"{carrier} back not white: {stats}")
                self.assertLess(stats["saturation"], 0.05, f"{carrier} back has color cast: {stats}")
                self.assertGreaterEqual(min(stats["center_rgb"]), 225, stats)
                flats[carrier] = stats
                self._record(f"{carrier}_white_back", {"passed": True, **stats})
            self.metrics["white_back"]["laser_ticket"] = flats["laser_ticket"]
            self.metrics["white_back"]["poster_print"] = flats["poster_print"]
            self._sanity(page)
            self.assertEqual(errors, [])
        finally:
            page.close()

    def test_04_embed_theme_live_switch_no_webgl_reload(self):
        page, errors = self._new_page(viewport=(1280, 840))
        try:
            page.goto(self.base + "/", wait_until="load")
            page.evaluate("""() => {
              document.body.style.margin = '0';
              document.body.innerHTML = '<iframe id="emb" src="/?embed=1&theme=light&carrier=parallax_holo_card" style="width:100vw;height:100vh;border:0;display:block"></iframe>';
            }""")
            page.wait_for_function("""() => {
              const f = document.getElementById('emb');
              return f && f.contentWindow && f.contentWindow.MaterialViewer && f.contentWindow.MaterialViewer.ready;
            }""", timeout=60000)
            page.wait_for_timeout(450)
            page.evaluate("""() => {
              const w = document.getElementById('emb').contentWindow;
              w.MaterialViewer.setAutoOrbit(false);
              w.MaterialViewer.setLighting('studio');
              const d = w.document;
              d.getElementById('scene').dataset.r7mark = 'alive';
            }""")
            page.evaluate("""() => {
              const f = document.getElementById('emb');
              const d = f.contentDocument;
              window.__post = (m) => f.contentWindow.postMessage(m, window.location.origin);
            }""")
            box = page.locator("#emb").bounding_box()
            clip = {"x": box["x"], "y": box["y"], "width": box["width"], "height": box["height"]}
            page.wait_for_timeout(300)
            light_png = SHOTS / "embed_light_r7.png"
            page.screenshot(path=str(light_png), clip=clip)
            # stage pixel region (right edge of stage, away from card/panel)
            lstat = region_stats(light_png, box=(0.63, 0.34, 0.68, 0.45))
            self.assertGreaterEqual(lstat["L_star"], 88.0, f"embed light stage too dark: {lstat}")
            iframe_light = page.evaluate("""() => {
              const f = document.getElementById('emb');
              const w = f.contentWindow, d = f.contentDocument;
              const cs = getComputedStyle(d.documentElement);
              const pick = (n) => cs.getPropertyValue(n).trim();
              const bg = (sel) => getComputedStyle(d.querySelector(sel)).backgroundColor;
              const stage = d.getElementById('stageShell').getBoundingClientRect();
              const gl = d.getElementById('scene').getContext('webgl2') || d.getElementById('scene').getContext('webgl');
              return {
                theme: w.MaterialViewer.state.theme, dataTheme: d.documentElement.getAttribute('data-theme'),
                embedClass: d.documentElement.classList.contains('studio-embed'),
                vars: { bg: pick('--bg'), surface: pick('--surface'), accent: pick('--accent') },
                bodyBg: bg('body'), panelBg: bg('.panel'), fxPrimaryBg: bg('.fx-primary'),
                stageHeightRatio: +(stage.height / w.innerHeight).toFixed(4),
                navs: w.performance.getEntriesByType('navigation').length,
                href: w.location.href, marker: d.getElementById('scene').dataset.r7mark,
                lost: gl ? gl.isContextLost() : true,
              };
            }""")
            self.assertTrue(iframe_light["embedClass"])
            self.assertEqual(iframe_light["theme"], "light")
            self.assertEqual(iframe_light["dataTheme"], "light")
            self.assertGreaterEqual(iframe_light["stageHeightRatio"], 0.91, iframe_light)
            self.assertEqual(iframe_light["bodyBg"], "rgb(247, 247, 248)")
            self.assertEqual(iframe_light["panelBg"], "rgb(255, 255, 255)")
            self.assertEqual(iframe_light["fxPrimaryBg"], "rgb(59, 108, 246)")
            self.assertFalse(iframe_light["lost"])
            self.assertEqual(iframe_light["marker"], "alive")

            page.evaluate("() => window.__post({type: 'set_theme', request_seq: 1, theme: 'dark'})")
            page.wait_for_function("""() => document.getElementById('emb').contentDocument
                .documentElement.getAttribute('data-theme') === 'dark'""", timeout=8000)
            page.wait_for_timeout(500)
            dark_png = SHOTS / "embed_dark_r7.png"
            page.screenshot(path=str(dark_png), clip=clip)
            dstat = region_stats(dark_png, box=(0.63, 0.34, 0.68, 0.45))
            self.assertLessEqual(dstat["abs_B_minus_R"], 6.0, f"embed dark stage blue cast: {dstat}")
            iframe_dark = page.evaluate("""() => {
              const f = document.getElementById('emb');
              const w = f.contentWindow, d = f.contentDocument;
              const bg = (sel) => getComputedStyle(d.querySelector(sel)).backgroundColor;
              const gl = d.getElementById('scene').getContext('webgl2') || d.getElementById('scene').getContext('webgl');
              return {
                theme: w.MaterialViewer.state.theme, dataTheme: d.documentElement.getAttribute('data-theme'),
                vars: { bg: getComputedStyle(d.documentElement).getPropertyValue('--bg').trim(),
                        surface: getComputedStyle(d.documentElement).getPropertyValue('--surface').trim(),
                        accent: getComputedStyle(d.documentElement).getPropertyValue('--accent').trim() },
                bodyBg: bg('body'), panelBg: bg('.panel'), fxPrimaryBg: bg('.fx-primary'),
                navs: w.performance.getEntriesByType('navigation').length,
                href: w.location.href, marker: d.getElementById('scene').dataset.r7mark,
                lost: gl ? gl.isContextLost() : true,
                stageHeightRatio: +(d.getElementById('stageShell').getBoundingClientRect().height / w.innerHeight).toFixed(4),
              };
            }""")
            self.assertEqual(iframe_dark["theme"], "dark")
            self.assertEqual(iframe_dark["bodyBg"], "rgb(21, 21, 23)")
            self.assertEqual(iframe_dark["panelBg"], "rgb(30, 30, 34)")
            self.assertEqual(iframe_dark["fxPrimaryBg"], "rgb(143, 174, 255)")
            self.assertFalse(iframe_dark["lost"])
            self.assertEqual(iframe_dark["marker"], "alive")
            self.assertEqual(iframe_dark["navs"], iframe_light["navs"])
            self.assertEqual(iframe_dark["href"], iframe_light["href"])
            self.assertGreaterEqual(iframe_dark["stageHeightRatio"], 0.91, iframe_dark)

            page.evaluate("() => window.__post({type: 'set_theme', request_seq: 2, theme: 'light'})")
            page.wait_for_function("""() => document.getElementById('emb').contentDocument
                .documentElement.getAttribute('data-theme') === 'light'""", timeout=8000)
            page.wait_for_timeout(350)
            back_light = page.evaluate("""() => {
              const f = document.getElementById('emb');
              const w = f.contentWindow, d = f.contentDocument;
              return { theme: w.MaterialViewer.state.theme,
                       bodyBg: getComputedStyle(d.body).backgroundColor,
                       marker: d.getElementById('scene').dataset.r7mark,
                       navs: w.performance.getEntriesByType('navigation').length,
                       stageHeightRatio: +(d.getElementById('stageShell').getBoundingClientRect().height / w.innerHeight).toFixed(4) };
            }""")
            self.assertEqual(back_light["theme"], "light")
            self.assertEqual(back_light["bodyBg"], "rgb(247, 247, 248)")
            self.assertEqual(back_light["marker"], "alive")
            self.assertEqual(back_light["navs"], iframe_light["navs"])
            self.metrics["theme"]["embed"] = {
                "light": iframe_light, "light_stage_pixels": lstat,
                "dark": iframe_dark, "dark_stage_pixels": dstat,
                "back_to_light": back_light,
                "no_reload": iframe_dark["navs"] == iframe_light["navs"] and iframe_dark["marker"] == "alive",
            }
            self.metrics["theme"]["dark_stage"] = self.metrics["theme"].get("dark_stage") or dstat
            self.metrics["theme"]["light_stage"] = self.metrics["theme"].get("light_stage") or lstat
            self._record("embed_theme_live_no_reload", {
                "passed": True, "navs": iframe_dark["navs"], "marker": iframe_dark["marker"],
                "light_L": lstat["L_star"], "dark_abs_B_minus_R": dstat["abs_B_minus_R"]})
            errors_js = errors
            self.assertEqual(errors_js, [])
        finally:
            page.close()

    def test_05_custom_back_only_when_explicit_back_layer_provided(self):
        tmp = Path(tempfile.mkdtemp(prefix="r7_customback_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        proj = prepare_custom_back_project(tmp / "project")
        port = free_port()
        proc = start_server(proj, port)
        base = f"http://127.0.0.1:{port}"
        page, errors = self._new_page(viewport=(1080, 900))
        try:
            page.goto(base + "/?carrier=parallax_holo_card&theme=light", wait_until="load")
            page.wait_for_function("() => window.MaterialViewer && MaterialViewer.ready", timeout=60000)
            page.evaluate("() => { MaterialViewer.setAutoOrbit(false); MaterialViewer.setLighting('studio'); }")
            page.wait_for_timeout(500)
            summ = page.evaluate("() => MaterialViewer.getSummary()")
            info = summ["carrier_info"]
            self.assertEqual(info.get("back_mode"), "custom", info.get("back_info"))
            self.assertTrue(info.get("back_info", {}).get("has_map"))
            self.assertEqual(info.get("back_info", {}).get("mode"), "custom")
            page.evaluate("() => MaterialViewer.flipCard({instant: true})")
            page.wait_for_timeout(320)
            shot_path = self._shot(page, "custom_back_r7.png", "#stage")
            stats = region_stats(shot_path, box=(0.43, 0.43, 0.57, 0.57))
            cr, cg, cb = stats["center_rgb"]
            self.assertGreater(max(cr, cg, cb) - min(cr, cg, cb), 25,
                               f"custom back image not attached: {stats}")
            self.assertGreater(stats["saturation"], 0.10, f"custom back image washed out: {stats}")
            self.metrics["white_back"]["custom_back"] = {
                "back_mode": info.get("back_mode"), "back_info": info.get("back_info"),
                "stats": stats, "note": "explicit back layer (face=back/id=back) attaches user image",
            }
            self._record("custom_back_attached_when_explicit", {"passed": True, **stats})
            self._sanity(page)
            self.assertEqual(errors, [])
        finally:
            page.close()
            stop_server(proc)


if __name__ == "__main__":
    unittest.main(verbosity=2)
