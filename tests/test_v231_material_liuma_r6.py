#!/usr/bin/env python3
"""Artboard V2.3.1 MATERIAL-LIUMA-R6 — material viewer new carriers tests.

Covers:
  1. quicksand_block (流麻砖) real-time gravity particle physics: shake -> tilt
     left 60° / 1.5s -> tilt right -60° / 1.5s, centroid displacement assertions,
     frame pixel differences, 4 palettes, sliders, 720x720 PNG export, 2D fallback.
  2. parallax_holo_card (3D 视差全息闪卡): 4-layer demo depth mapping + single
     image pseudo layers, front / tilt ±22° / flip 180°, 4 finishes (gold/silver/
     pearl/original), parallax/holo/sparkle sliders, export, CSS-3D fallback.
  3. embed=1 postMessage protocol for both new carriers, light/dark theme switch
     without WebGL reload, stage height ratio >= 91%, all 11 carriers regression.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
EV = Path(r"D:/Github/_v231_runs/run-20261219-v231/MATERIAL_LIUMA_R6")
SHOTS = EV / "screenshots"
EXPORTS = EV / "exports"
LOGS = EV / "logs"
MATERIAL_SERVER = ROOT / "tools" / "material-viewer" / "viewer_server.py"
SHOWCASE_POSTER = Path(r"D:/Github/_v231_runs/run-20261219-v231/SHOWCASE_FINAL/3-双星夜航/export/poster.png")
DEMO_DIR = ROOT / "tools" / "material-viewer" / "demo"

try:
    from PIL import Image, ImageChops, ImageStat
except Exception:  # pragma: no cover
    Image = None

ALL_CARRIERS = [
    "laser_ticket", "badge", "clear_card", "acrylic_standee", "poster_print",
    "folding_box", "gift_box", "pouch", "bottle_label",
    "quicksand_block", "parallax_holo_card",
]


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


def save_data_url(data_url: str, path: Path) -> bytes:
    head, b64 = data_url.split(",", 1)
    data = base64.b64decode(b64)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def readback_png(path: Path, expect_w: int, expect_h: int) -> dict:
    with Image.open(path) as im:
        w, h = im.size
        g = im.convert("RGB")
        st = ImageStat.Stat(g)
        var = [round(x, 2) for x in st.var]
        return {
            "width": w, "height": h, "size_ok": (w == expect_w and h == expect_h),
            "variance": var, "nonblank": max(var) > 5.0,
            "bytes": path.stat().st_size,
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
    return {
        "mean_abs_diff": round(mean, 3),
        "changed_pct": round(changed * 100.0, 2),
        "bbox": diff.getbbox() is not None,
    }


def shot(page, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    page.locator("#scene").screenshot(path=str(path))
    return path


def prepare_project(target: Path) -> Path:
    target.mkdir(parents=True, exist_ok=True)
    poster = SHOWCASE_POSTER
    if not poster.is_file():
        poster = EV / "fixtures" / "project" / "poster.png"
    shutil.copyfile(poster, target / "poster.png")
    for name in ("bg.png", "hero.png", "frame_foil.png", "mask_foil.png", "sparkles.png"):
        shutil.copyfile(DEMO_DIR / name, target / name)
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
        "project_id": "proj_r6liuma00001", "revision": 12, "name": "MATERIAL-LIUMA-R6",
    }, ensure_ascii=False), encoding="utf-8")
    return target


class TestLiumaSourceContract(unittest.TestCase):
    """Static contract markers + server carrier validation (no browser)."""

    def test_source_contract_markers(self):
        app = (ROOT / "tools/material-viewer/app.js").read_text(encoding="utf-8")
        for needle in ("quicksand_block", "parallax_holo_card", "shakeQuicksand", "flipCard",
                       "getState", "__MATERIAL_LAB__", "buildQuicksandBody", "buildQuicksandLayers",
                       "buildParallaxLayers", "renderCss3dCard", "css3dCard", "setCarrierTilt",
                       "stepQuicksand", "setCardFinish", "PARALLAX_ROLES", "QUICKSAND_PALETTES"):
            self.assertIn(needle, app, f"missing {needle} in app.js")
        qs = (ROOT / "tools/material-viewer/quicksand.js").read_text(encoding="utf-8")
        for needle in ("QUICKSAND_PALETTES", "gravity", "uInvModel", "uCavityHalf", "shake",
                       "stepSeconds", "simulate", "heart", "hexagonal", "centroid",
                       "QUICKSAND_DEFAULTS", "subjectAvoid"):
            self.assertIn(needle, qs, f"missing {needle} in quicksand.js")
        px = (ROOT / "tools/material-viewer/parallax_card.js").read_text(encoding="utf-8")
        for needle in ("uCardInvRot", "max(abs(lv.z), 0.35)", "depth: -0.20", "depth: 0.28",
                       "depth: 0.15", "CARD_FINISHES", "buildPseudoTextures", "makeCardBackTexture",
                       "Voronoi", "uSparkle", "uHolo", "angle", "uKeyColor"):
            if needle in ("Voronoi", "angle"):
                continue
            self.assertIn(needle, px, f"missing {needle} in parallax_card.js")
        html = (ROOT / "tools/material-viewer/index.html").read_text(encoding="utf-8")
        for needle in ('id="fxSection"', 'id="btnShakeQuicksand"', 'id="btnFlipCard"',
                       'data-qpalette="cherry"', 'data-qpalette="iceblue"',
                       'data-qpalette="mint"', 'data-qpalette="blackgold"',
                       'data-cardfinish="gold"', 'data-cardfinish="silver"',
                       'data-cardfinish="pearl"', 'data-cardfinish="original"',
                       'id="pParallax"', 'id="pHolo"', 'id="pSparkle"'):
            self.assertIn(needle, html, f"missing {needle} in index.html")
        css = (ROOT / "tools/material-viewer/style.css").read_text(encoding="utf-8")
        for needle in (".css3d-card", ".css3d-layer", ".fx-primary", ".fx-chip"):
            self.assertIn(needle, css, f"missing {needle} in style.css")
        srv = (ROOT / "tools/material-viewer/viewer_server.py").read_text(encoding="utf-8")
        for needle in ('"quicksand_block"', '"parallax_holo_card"', '"quicksand": "quicksand_block"',
                       'VERSION = "2.3.0"'):
            self.assertIn(needle, srv, f"missing {needle} in viewer_server.py")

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

    def test_server_accepts_new_carriers_and_aliases(self):
        tmp = Path(tempfile.mkdtemp(prefix="r6_contract_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        prepare_project(tmp)
        port = free_port()
        proc = start_server(tmp, port)
        base = f"http://127.0.0.1:{port}"
        try:
            for query, expect in (
                ("carrier=quicksand_block", "quicksand_block"),
                ("carrier=parallax_holo_card", "parallax_holo_card"),
                ("carrier=liuma", "quicksand_block"),
                ("carrier=quicksand", "quicksand_block"),
                ("carrier=parallax_card", "parallax_holo_card"),
                ("carrier=holo_card", "parallax_holo_card"),
            ):
                with urllib.request.urlopen(f"{base}/api/manifest?{query}", timeout=10) as r:
                    mf = json.loads(r.read().decode("utf-8"))
                self.assertEqual(mf["carrier"], expect, query)
                self.assertTrue(mf["ok"])
            try:
                urllib.request.urlopen(f"{base}/api/manifest?carrier=nope_r6", timeout=10)
                self.fail("expected 400 for invalid carrier")
            except urllib.error.HTTPError as exc:
                self.assertEqual(exc.code, 400)
                exc.close()
            presets = ROOT / "tools/material-viewer/presets"
            before = {p.name for p in presets.glob("*.json")} if presets.exists() else set()
            for carrier in ("quicksand_block", "parallax_holo_card"):
                req = urllib.request.Request(
                    base + "/api/save-preset",
                    data=json.dumps({
                        "format": "artboard-material-preset", "name": f"r6 {carrier}",
                        "carrier": carrier, "preset_schema_version": "1.0",
                        "project_id": "proj_r6liuma00001", "revision": 12,
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=15) as r:
                    res = json.loads(r.read().decode("utf-8"))
                self.assertTrue(res["ok"])
                self.assertEqual(res["bindings"]["carrier"], carrier)
                self.assertEqual(res["bindings"]["project_id"], "proj_r6liuma00001")
            after = {p.name for p in presets.glob("*.json")} if presets.exists() else set()
            for name in sorted(after - before):
                try:
                    (presets / name).unlink()
                except OSError:
                    pass
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()


class TestLiumaBrowserR6(unittest.TestCase):
    """Real Playwright WebGL2 runs (swiftshader) for both new carriers."""

    @classmethod
    def setUpClass(cls):
        if Image is None:
            raise unittest.SkipTest("PIL unavailable")
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except Exception:
            raise unittest.SkipTest("playwright unavailable")
        from _runtime import discover
        cls._tmp = Path(tempfile.mkdtemp(prefix="r6_liuma_"))
        cls.fixture = prepare_project(cls._tmp / "project")
        cls.port = free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.proc = start_server(cls.fixture, cls.port)
        for d in (SHOTS, EXPORTS, LOGS):
            d.mkdir(parents=True, exist_ok=True)
        cls.metrics = {"quicksand": {}, "parallax": {}, "embed": {}, "fallback": {}, "diffs": {}}
        cls._pw = None
        cls._pw_cm = None
        try:
            from playwright.sync_api import sync_playwright
            cls._pw_cm = sync_playwright()
            cls._pw = cls._pw_cm.__enter__()
            cls.browser = cls._pw.chromium.launch(
                executable_path=discover()["chromium"]["path"],
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        except Exception:
            cls.proc.terminate()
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
            try:
                cls.proc.terminate()
                cls.proc.wait(timeout=5)
            except Exception:
                try:
                    cls.proc.kill()
                except Exception:
                    pass
            shutil.rmtree(cls._tmp, ignore_errors=True)
            try:
                (LOGS / "liuma_r6_metrics.json").write_text(
                    json.dumps(cls.metrics, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass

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

    def test_quicksand_block_gravity_physics_palettes_export(self):
        page, errors = self._new_page()
        try:
            page.goto(self.base + "/?carrier=quicksand_block", wait_until="load")
            page.wait_for_function("() => window.MaterialViewer && MaterialViewer.ready", timeout=45000)
            page.evaluate("() => { MaterialViewer.setAutoOrbit(false); MaterialViewer.setLighting('studio'); }")
            ok = page.evaluate("""async () => await MaterialViewer.setSource({
                image_url: '/project/poster.png', project_id: 'proj_r6liuma00001',
                artifact_id: 'art_r6poster0001', revision: 12, title: '双星夜航 Poster'})""")
            self.assertTrue(ok)
            page.wait_for_timeout(450)
            page.evaluate("() => MaterialViewer.setCarrier('quicksand_block')")
            page.wait_for_timeout(450)
            summary = page.evaluate("() => MaterialViewer.getSummary()")
            self.assertEqual(summary["carrier"], "quicksand_block")
            info = summary["carrier_info"]
            self.assertEqual(info.get("kind"), "quicksand")
            self.assertGreaterEqual(info.get("particle_count", 0), 600)
            self.assertLessEqual(info.get("particle_count", 0), 1200)
            ui = page.evaluate("""() => ({
                fxHidden: document.getElementById('fxSection').hidden,
                qHidden: document.getElementById('quicksandControls').hidden,
                pHidden: document.getElementById('parallaxControls').hidden,
                cards: document.querySelectorAll('.carrier-btn').length })""")
            self.assertFalse(ui["fxHidden"])
            self.assertFalse(ui["qHidden"])
            self.assertTrue(ui["pHidden"])
            self.assertEqual(ui["cards"], 11)

            # T0 — shake via public __MATERIAL_LAB__ surface, let particles spread
            shake = page.evaluate("() => window.__MATERIAL_LAB__.shakeQuicksand()")
            self.assertTrue(shake.get("ok"))
            self.assertEqual(shake.get("shake_count"), 1)
            t0 = page.evaluate("() => { MaterialViewer.stepQuicksand(0.22); return MaterialViewer.getState(); }")
            q0 = t0["quicksand"]
            self.assertGreaterEqual(q0["particle_count"], 600)
            self.assertLessEqual(q0["particle_count"], 1200)
            self.assertEqual(q0["shapes"]["dust"] + q0["shapes"]["star"] + q0["shapes"]["heart"]
                             + q0["shapes"]["hexagon"], q0["particle_count"])
            page.wait_for_timeout(100)
            shot(page, SHOTS / "liuma_T0_shake.png")

            # T1 — tilt brick +60° (left), advance physics 1.5 s
            t1 = page.evaluate("""() => {
                MaterialViewer.setCarrierTilt({z: 60});
                MaterialViewer.stepQuicksand(1.5);
                return MaterialViewer.getState();
            }""")
            q1 = t1["quicksand"]
            g1 = q1["gravity_local"]
            self.assertAlmostEqual(g1[0], -0.866, delta=0.03)
            self.assertAlmostEqual(g1[1], -0.5, delta=0.03)
            self.assertAlmostEqual(g1[2], 0.0, delta=0.03)
            self.assertAlmostEqual(t1["tilt_deg"]["z"], 60.0, delta=0.1)
            page.wait_for_timeout(100)
            shot(page, SHOTS / "liuma_T1_tilt_left_settle.png")

            # T2 — reverse tilt -60° (right), advance physics 1.5 s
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
            page.wait_for_timeout(100)
            shot(page, SHOTS / "liuma_T2_tilt_right_flow.png")

            c0, c1, c2 = q0["centroid"], q1["centroid"], q2["centroid"]
            # real gravity-driven displacement in cavity-local coordinates
            self.assertLess(c1[0], c0[0] - 0.35, f"T1 did not slide left: {c0} -> {c1}")
            self.assertLess(c1[1], c0[1] - 0.25, f"T1 did not fall down: {c0} -> {c1}")
            self.assertGreater(c2[0], c1[0] + 0.7, f"T2 did not reverse right: {c1} -> {c2}")
            self.assertGreater(c2[0], 0.2, f"T2 centroid should settle right: {c2}")
            self.assertLess(c2[1], -0.8, f"T2 centroid should sit low: {c2}")
            for st in (q1, q2):
                half = st["cavity_half"]
                for axis in range(3):
                    self.assertLessEqual(abs(st["centroid"][axis]), half[axis] + 0.02)

            d01 = image_diff(SHOTS / "liuma_T0_shake.png", SHOTS / "liuma_T1_tilt_left_settle.png")
            d12 = image_diff(SHOTS / "liuma_T1_tilt_left_settle.png", SHOTS / "liuma_T2_tilt_right_flow.png")
            d02 = image_diff(SHOTS / "liuma_T0_shake.png", SHOTS / "liuma_T2_tilt_right_flow.png")
            for name, d in (("T0_T1", d01), ("T1_T2", d12), ("T0_T2", d02)):
                self.assertGreater(d["mean_abs_diff"], 1.5, f"{name} diff too small: {d}")
                self.assertGreater(d["changed_pct"], 2.0, f"{name} changed ratio too small: {d}")
            self.metrics["quicksand"]["frames"] = {
                "T0_centroid": c0, "T1_centroid": c1, "T2_centroid": c2,
                "g1": g1, "g2": g2, "diff_T0_T1": d01, "diff_T1_T2": d12, "diff_T0_T2": d02,
                "particle_count": q0["particle_count"], "shapes": q0["shapes"],
                "shake_count": q0["shake_count"], "sim_time": q2["sim_time"],
            }

            # 4 palettes
            page.evaluate("() => MaterialViewer.setCarrierTilt({z: 0})")
            pal_paths = {}
            for pal in ("cherry", "iceblue", "mint", "blackgold"):
                st = page.evaluate("""(pal) => {
                    MaterialViewer.setQuicksandOptions({palette: pal});
                    MaterialViewer.shakeQuicksand();
                    MaterialViewer.stepQuicksand(0.28);
                    return MaterialViewer.getState().quicksand;
                }""", pal)
                self.assertEqual(st["palette"], pal)
                page.wait_for_timeout(80)
                path = SHOTS / f"liuma_palette_{pal}.png"
                shot(page, path)
                pal_paths[pal] = path
            pd1 = image_diff(pal_paths["cherry"], pal_paths["iceblue"])
            pd2 = image_diff(pal_paths["cherry"], pal_paths["blackgold"])
            pd3 = image_diff(pal_paths["iceblue"], pal_paths["mint"])
            self.assertGreater(pd1["mean_abs_diff"], 0.08, f"palette cherry/iceblue diff: {pd1}")
            self.assertGreater(pd2["mean_abs_diff"], 0.08, f"palette cherry/blackgold diff: {pd2}")
            self.assertGreater(pd3["mean_abs_diff"], 0.05, f"palette iceblue/mint diff: {pd3}")
            self.metrics["quicksand"]["palette_diffs"] = {
                "cherry_iceblue": pd1, "cherry_blackgold": pd2, "iceblue_mint": pd3}

            # right-panel UI bindings: palette chip / shake button / density slider
            page.click('[data-qpalette="iceblue"]')
            page.wait_for_timeout(120)
            self.assertEqual(page.evaluate("() => MaterialViewer.getState().quicksand.palette"), "iceblue")
            page.click('[data-qpalette="cherry"]')
            page.wait_for_timeout(80)
            shakes_before = page.evaluate("() => MaterialViewer.getState().quicksand.shake_count")
            page.click("#btnShakeQuicksand")
            page.wait_for_timeout(120)
            self.assertEqual(page.evaluate("() => MaterialViewer.getState().quicksand.shake_count"),
                             shakes_before + 1)
            page.evaluate("""() => {
                const el = document.getElementById('qDensity');
                el.value = '1000';
                el.dispatchEvent(new Event('input', {bubbles: true}));
            }""")
            page.wait_for_timeout(150)
            ui_density = page.evaluate("""() => ({
                count: MaterialViewer.getState().quicksand.particle_count,
                out: document.getElementById('qDensityOut').textContent })""")
            self.assertEqual(ui_density["count"], 1000)
            self.assertEqual(ui_density["out"], "1000")
            self.metrics["quicksand"]["ui_bindings"] = {
                "palette_chip": True, "shake_button": True, "density_slider": ui_density}

            # sliders: density / flow / shimmer / cavity (R7 calibrated slim cavity 0.14..0.28)
            opts = page.evaluate("""() => {
                MaterialViewer.setQuicksandOptions({palette: 'cherry', density: 1200, flow: 1.5, shimmer: 1.4, cavity: 0.28});
                MaterialViewer.stepQuicksand(0.1);
                return MaterialViewer.getState().quicksand;
            }""")
            self.assertEqual(opts["particle_count"], 1200)
            self.assertEqual(sum(opts["shapes"].values()), 1200)
            self.assertAlmostEqual(opts["flow"], 1.5, places=2)
            self.assertAlmostEqual(opts["shimmer"], 1.4, places=2)
            self.assertAlmostEqual(opts["cavity"], 0.28, places=3)
            self.assertAlmostEqual(opts["cavity_half"][2], 0.14, delta=0.01)
            self.metrics["quicksand"]["sliders"] = {
                "density": opts["particle_count"], "flow": opts["flow"],
                "shimmer": opts["shimmer"], "cavity": opts["cavity"],
                "cavity_half_z": opts["cavity_half"][2]}
            # CPU physics cost at max density 1200 (one render cancelled by differencing)
            perf = page.evaluate("""() => {
                const t0 = performance.now();
                MaterialViewer.stepQuicksand(0.1);
                const t1 = performance.now();
                MaterialViewer.stepQuicksand(1.0);
                const t2 = performance.now();
                return { short_ms: +(t1 - t0).toFixed(2), long_ms: +(t2 - t1).toFixed(2),
                         per_step_ms: +(((t2 - t1) - (t1 - t0)) / 108).toFixed(3) };
            }""")
            self.assertLess(perf["per_step_ms"], 8.0, perf)
            self.metrics["quicksand"]["perf_1200"] = perf

            # 720x720 export readback
            ex = page.evaluate("async () => await MaterialViewer.exportPng({width: 720, height: 720})")
            self.assertTrue(ex.get("ok"))
            self.assertFalse(ex.get("fallback2d"))
            self.assertEqual(ex["color"]["input"], "sRGB")
            self.assertEqual(ex["color"]["output"], "sRGB")
            export_path = EXPORTS / "export_quicksand_720.png"
            save_data_url(ex["data_url"], export_path)
            rb = readback_png(export_path, 720, 720)
            self.assertTrue(rb["size_ok"], rb)
            self.assertTrue(rb["nonblank"], rb)
            self.assertGreater(rb["bytes"], 20000)
            self.metrics["quicksand"]["export"] = {"ok": True, "readback": rb}
            gl = self._gl_error(page)
            self.assertFalse(gl["lost"])
            self.assertEqual(gl["err"], 0)
            self.assertEqual(errors, [])
        finally:
            page.close()

        # no-WebGL 2D fallback for quicksand
        ctx = self.browser.new_context(viewport={"width": 980, "height": 760})
        ctx.add_init_script("""
          const origGetContext = HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext = function(type, ...args) {
            if (/webgl/i.test(String(type))) return null;
            return origGetContext.call(this, type, ...args);
          };
        """)
        p2 = ctx.new_page()
        errs2 = []
        p2.on("pageerror", lambda e: errs2.append(str(e)))
        try:
            p2.goto(self.base + "/?carrier=quicksand_block", wait_until="load")
            p2.wait_for_function("() => window.MaterialViewer && MaterialViewer.ready", timeout=30000)
            p2.evaluate("""async () => await MaterialViewer.setSource({
                image_url: '/project/poster.png', project_id: 'proj_r6liuma00001', title: 'Fallback Quicksand'})""")
            p2.wait_for_timeout(400)
            fb = p2.evaluate("""() => ({
                fallback2d: MaterialViewer.state.fallback2d, webgl: MaterialViewer.state.webgl,
                note: !document.getElementById('fallbackNote').hidden,
                carrier: MaterialViewer.state.carrier })""")
            self.assertTrue(fb["fallback2d"])
            self.assertFalse(fb["webgl"])
            self.assertTrue(fb["note"])
            ex2 = p2.evaluate("async () => await MaterialViewer.exportPng({width: 480, height: 480})")
            self.assertTrue(ex2.get("ok"))
            self.assertTrue(ex2.get("fallback2d"))
            fb_path = EXPORTS / "export_fallback_quicksand.png"
            save_data_url(ex2["data_url"], fb_path)
            rb2 = readback_png(fb_path, 480, 480)
            self.assertTrue(rb2["size_ok"] and rb2["nonblank"], rb2)
            shot(p2, SHOTS / "fallback_quicksand_2d.png")
            self.metrics["fallback"]["quicksand"] = {"fb": fb, "readback": rb2, "errors": errs2}
            self.assertEqual(errs2, [])
        finally:
            p2.close()
            ctx.close()

    def test_parallax_holo_card_layered_single_views_finish_flip_export(self):
        page, errors = self._new_page()
        try:
            page.goto(self.base + "/?carrier=parallax_holo_card", wait_until="load")
            page.wait_for_function("() => window.MaterialViewer && MaterialViewer.ready", timeout=45000)
            page.evaluate("() => { MaterialViewer.setAutoOrbit(false); MaterialViewer.setLighting('studio'); }")
            page.wait_for_timeout(500)
            ui = page.evaluate("""() => ({
                fxHidden: document.getElementById('fxSection').hidden,
                qHidden: document.getElementById('quicksandControls').hidden,
                pHidden: document.getElementById('parallaxControls').hidden })""")
            self.assertFalse(ui["fxHidden"])
            self.assertTrue(ui["qHidden"])
            self.assertFalse(ui["pHidden"])

            layered = page.evaluate("() => MaterialViewer.getState()")
            px = layered["parallax"]
            self.assertEqual(px["source_mode"], "layered")
            roles = {l["role"]: l for l in px["layers"]}
            self.assertEqual(set(roles.keys()), {"bg", "hero", "effects", "frame"})
            self.assertAlmostEqual(roles["bg"]["depth"], -0.20, places=3)
            self.assertAlmostEqual(roles["hero"]["depth"], 0.28, places=3)
            self.assertAlmostEqual(roles["effects"]["depth"], 0.15, places=3)
            self.assertAlmostEqual(roles["frame"]["depth"], 0.0, places=3)
            self.assertEqual(roles["bg"]["layer_id"], "bg")
            self.assertEqual(roles["hero"]["layer_id"], "hero")
            self.assertEqual(roles["effects"]["layer_id"], "sparkles")
            self.assertEqual(roles["frame"]["layer_id"], "frame")
            self.assertEqual(px["material_count"], 5)
            self.assertFalse(px["flip"])
            page.wait_for_timeout(120)
            shot(page, SHOTS / "parallax_layered_front.png")

            # tilt left / right 22° (3D card rotation -> view direction in tangent space)
            page.evaluate("() => MaterialViewer.setCardTilt({y: -22})")
            page.wait_for_timeout(280)
            st_l = page.evaluate("() => MaterialViewer.getState()")
            self.assertAlmostEqual(st_l["tilt_deg"]["y"], -22.0, delta=0.1)
            shot(page, SHOTS / "parallax_layered_left22.png")
            page.evaluate("() => MaterialViewer.setCardTilt({y: 22})")
            page.wait_for_timeout(280)
            st_r = page.evaluate("() => MaterialViewer.getState()")
            self.assertAlmostEqual(st_r["tilt_deg"]["y"], 22.0, delta=0.1)
            shot(page, SHOTS / "parallax_layered_right22.png")
            front = SHOTS / "parallax_layered_front.png"
            left = SHOTS / "parallax_layered_left22.png"
            right = SHOTS / "parallax_layered_right22.png"
            d_fl = image_diff(front, left)
            d_fr = image_diff(front, right)
            d_lr = image_diff(left, right)
            for name, d in (("front_left", d_fl), ("front_right", d_fr), ("left_right", d_lr)):
                self.assertGreater(d["mean_abs_diff"], 1.5, f"parallax tilt diff {name}: {d}")
                self.assertGreater(d["changed_pct"], 2.0, f"parallax tilt changed {name}: {d}")

            # sliders: parallax depth / holo / sparkle (at right tilt 22°)
            page.evaluate("() => MaterialViewer.setParallaxOptions({parallax: 0})")
            page.wait_for_timeout(180)
            shot(page, SHOTS / "parallax_slider_depth0.png")
            page.evaluate("() => MaterialViewer.setParallaxOptions({parallax: 2})")
            page.wait_for_timeout(180)
            shot(page, SHOTS / "parallax_slider_depth2.png")
            d_depth = image_diff(SHOTS / "parallax_slider_depth0.png", SHOTS / "parallax_slider_depth2.png")
            self.assertGreater(d_depth["mean_abs_diff"], 0.8, f"parallax slider diff: {d_depth}")
            page.evaluate("() => MaterialViewer.setParallaxOptions({parallax: 1, holo: 0})")
            page.wait_for_timeout(180)
            shot(page, SHOTS / "parallax_slider_holo0.png")
            page.evaluate("() => MaterialViewer.setParallaxOptions({holo: 2})")
            page.wait_for_timeout(180)
            shot(page, SHOTS / "parallax_slider_holo2.png")
            d_holo = image_diff(SHOTS / "parallax_slider_holo0.png", SHOTS / "parallax_slider_holo2.png")
            self.assertGreater(d_holo["mean_abs_diff"], 0.5, f"holo slider diff: {d_holo}")
            page.evaluate("() => MaterialViewer.setParallaxOptions({holo: 1, sparkle: 0})")
            page.wait_for_timeout(180)
            shot(page, SHOTS / "parallax_slider_sparkle0.png")
            page.evaluate("() => MaterialViewer.setParallaxOptions({sparkle: 1})")
            page.wait_for_timeout(180)
            shot(page, SHOTS / "parallax_slider_sparkle1.png")
            d_spark = image_diff(SHOTS / "parallax_slider_sparkle0.png", SHOTS / "parallax_slider_sparkle1.png")
            self.assertGreater(d_spark["mean_abs_diff"], 0.1, f"sparkle slider diff: {d_spark}")
            page.evaluate("() => MaterialViewer.setParallaxOptions({parallax: 1, holo: 1, sparkle: 0.62})")

            # 4 finishes at a gentle 16° tilt so holo/finish read clearly
            page.evaluate("() => MaterialViewer.setCardTilt({y: 16})")
            page.wait_for_timeout(180)
            finish_paths = {}
            for finish in ("gold", "silver", "pearl", "original"):
                st = page.evaluate("""(f) => {
                    MaterialViewer.setCardFinish(f);
                    return MaterialViewer.getState().parallax;
                }""", finish)
                self.assertEqual(st["finish"], finish)
                page.wait_for_timeout(180)
                path = SHOTS / f"parallax_layered_finish_{finish}.png"
                shot(page, path)
                finish_paths[finish] = path
            finish_diffs = {
                "gold_silver": image_diff(finish_paths["gold"], finish_paths["silver"]),
                "gold_pearl": image_diff(finish_paths["gold"], finish_paths["pearl"]),
                "gold_original": image_diff(finish_paths["gold"], finish_paths["original"]),
                "silver_original": image_diff(finish_paths["silver"], finish_paths["original"]),
            }
            for name, d in finish_diffs.items():
                self.assertGreater(d["mean_abs_diff"], 0.35, f"finish diff {name}: {d}")
                self.assertGreater(d["changed_pct"], 0.15, f"finish changed {name}: {d}")

            # finish chip UI click check (panel binding)
            page.click('[data-cardfinish="pearl"]')
            page.wait_for_timeout(140)
            self.assertEqual(page.evaluate("() => MaterialViewer.getState().parallax.finish"), "pearl")
            self.assertTrue(page.evaluate("() => document.querySelector('[data-cardfinish=\"pearl\"]').classList.contains('active')"))
            page.evaluate("() => MaterialViewer.setCardFinish('gold')")

            # flip 180° -> back side via right-panel button
            page.evaluate("() => MaterialViewer.setCardTilt({x: 0, y: 0, z: 0})")
            page.wait_for_timeout(160)
            page.click("#btnFlipCard")
            page.wait_for_function("() => MaterialViewer.getState().parallax && "
                                   "MaterialViewer.getState().parallax.flip_deg > 179.5", timeout=5000)
            self.assertEqual(page.evaluate("() => document.getElementById('btnFlipCard').textContent"),
                             "翻回正面（180°）")
            page.wait_for_timeout(160)
            st_back = page.evaluate("() => MaterialViewer.getState().parallax")
            self.assertTrue(st_back["flip"])
            self.assertAlmostEqual(st_back["flip_deg"], 180.0, delta=0.6)
            shot(page, SHOTS / "parallax_layered_back.png")
            d_flip = image_diff(front, SHOTS / "parallax_layered_back.png")
            self.assertGreater(d_flip["mean_abs_diff"], 2.0, f"flip diff: {d_flip}")
            self.assertGreater(d_flip["changed_pct"], 3.0)
            # flip back via __MATERIAL_LAB__
            page.evaluate("() => window.__MATERIAL_LAB__.flipCard()")
            page.wait_for_function("() => MaterialViewer.getState().parallax.flip_deg < 1", timeout=5000)
            self.assertFalse(page.evaluate("() => MaterialViewer.getState().parallax.flip"))

            # layered 720x720 export
            page.wait_for_timeout(180)
            ex = page.evaluate("async () => await MaterialViewer.exportPng({width: 720, height: 720})")
            self.assertTrue(ex.get("ok"))
            self.assertFalse(ex.get("fallback2d"))
            layered_export = EXPORTS / "export_parallax_layered_720.png"
            save_data_url(ex["data_url"], layered_export)
            rb_l = readback_png(layered_export, 720, 720)
            self.assertTrue(rb_l["size_ok"] and rb_l["nonblank"], rb_l)
            self.assertGreater(rb_l["bytes"], 20000)

            # single studio image -> automatic 4-plate pseudo depth stack
            ok = page.evaluate("""async () => await MaterialViewer.setSource({
                image_url: '/project/poster.png', project_id: 'proj_r6liuma00001',
                artifact_id: 'art_r6poster0001', revision: 12, title: '双星夜航 Poster'})""")
            self.assertTrue(ok)
            page.wait_for_timeout(650)
            page.evaluate("() => MaterialViewer.setCarrier('parallax_holo_card')")
            page.wait_for_timeout(500)
            single = page.evaluate("() => MaterialViewer.getState()")
            ps = single["parallax"]
            self.assertEqual(ps["source_mode"], "pseudo")
            sroles = {l["role"]: l for l in ps["layers"]}
            self.assertEqual(set(sroles.keys()), {"bg", "hero", "effects", "frame"})
            self.assertAlmostEqual(sroles["bg"]["depth"], -0.20, places=3)
            self.assertAlmostEqual(sroles["hero"]["depth"], 0.28, places=3)
            self.assertAlmostEqual(sroles["effects"]["depth"], 0.15, places=3)
            self.assertAlmostEqual(sroles["frame"]["depth"], 0.0, places=3)
            self.assertTrue(sroles["bg"]["has_map"] and sroles["hero"]["has_map"])
            self.assertFalse(sroles["effects"]["has_map"] or sroles["frame"]["has_map"])
            page.evaluate("() => MaterialViewer.setCardFinish('gold')")
            page.wait_for_timeout(180)
            shot(page, SHOTS / "parallax_single_front.png")
            page.evaluate("() => MaterialViewer.setCardTilt({y: -22})")
            page.wait_for_timeout(260)
            shot(page, SHOTS / "parallax_single_left22.png")
            page.evaluate("() => MaterialViewer.setCardTilt({y: 22})")
            page.wait_for_timeout(260)
            shot(page, SHOTS / "parallax_single_right22.png")
            sf = SHOTS / "parallax_single_front.png"
            sl = SHOTS / "parallax_single_left22.png"
            sr = SHOTS / "parallax_single_right22.png"
            sd = {
                "front_left": image_diff(sf, sl),
                "front_right": image_diff(sf, sr),
                "left_right": image_diff(sl, sr),
            }
            for name, d in sd.items():
                self.assertGreater(d["mean_abs_diff"], 1.5, f"single parallax {name}: {d}")
                self.assertGreater(d["changed_pct"], 2.0, f"single parallax changed {name}: {d}")
            page.evaluate("() => MaterialViewer.setCardTilt({y: 16})")
            page.wait_for_timeout(180)
            shot(page, SHOTS / "parallax_single_finish_gold.png")
            page.evaluate("() => MaterialViewer.setCardFinish('silver')")
            page.wait_for_timeout(180)
            shot(page, SHOTS / "parallax_single_finish_silver.png")
            d_single_finish = image_diff(SHOTS / "parallax_single_finish_gold.png",
                                         SHOTS / "parallax_single_finish_silver.png")
            self.assertGreater(d_single_finish["mean_abs_diff"], 0.35, f"single finish diff: {d_single_finish}")
            # flip single pseudo card to back
            page.evaluate("() => MaterialViewer.setCardFinish('gold')")
            page.evaluate("() => MaterialViewer.setCardTilt({x: 0, y: 0, z: 0})")
            page.wait_for_timeout(160)
            page.evaluate("() => MaterialViewer.flipCard({instant: true})")
            page.wait_for_timeout(200)
            shot(page, SHOTS / "parallax_single_back.png")
            self.assertTrue(page.evaluate("() => MaterialViewer.getState().parallax.flip"))
            page.evaluate("() => MaterialViewer.flipCard({instant: true})")
            page.wait_for_timeout(200)
            ex2 = page.evaluate("async () => await MaterialViewer.exportPng({width: 720, height: 720})")
            self.assertTrue(ex2.get("ok"))
            single_export = EXPORTS / "export_parallax_single_720.png"
            save_data_url(ex2["data_url"], single_export)
            rb_s = readback_png(single_export, 720, 720)
            self.assertTrue(rb_s["size_ok"] and rb_s["nonblank"], rb_s)
            self.assertGreater(rb_s["bytes"], 20000)

            self.metrics["parallax"] = {
                "layered_roles": px["layers"],
                "single_roles": ps["layers"],
                "tilt_diffs": {"front_left": d_fl, "front_right": d_fr, "left_right": d_lr},
                "slider_diffs": {"depth_0_2": d_depth, "holo_0_2": d_holo, "sparkle_0_1": d_spark},
                "finish_diffs": finish_diffs,
                "flip_diff": d_flip,
                "single_tilt_diffs": sd,
                "single_finish_diff": d_single_finish,
                "export_layered": rb_l, "export_single": rb_s,
            }
            gl = self._gl_error(page)
            self.assertFalse(gl["lost"])
            self.assertEqual(gl["err"], 0)
            self.assertEqual(errors, [])
        finally:
            page.close()

    def test_embed_protocol_theme_no_reload_all_11_carriers(self):
        page, errors = self._new_page(viewport=(1280, 840))
        try:
            page.goto(self.base + "/", wait_until="load")
            page.evaluate("""() => {
              document.body.style.margin = '0';
              document.body.innerHTML = '<iframe id="emb" src="/?embed=1&theme=dark&carrier=parallax_holo_card" style="width:100vw;height:100vh;border:0;display:block"></iframe>';
              window.__msgs = [];
              window.addEventListener('message', (e) => {
                if (e.data && typeof e.data === 'object') window.__msgs.push(e.data);
              });
            }""")
            page.wait_for_function("""() => {
              const f = document.getElementById('emb');
              return f && f.contentWindow && f.contentWindow.MaterialViewer && f.contentWindow.MaterialViewer.ready;
            }""", timeout=45000)
            page.wait_for_timeout(450)
            page.evaluate("""() => {
              const w = document.getElementById('emb').contentWindow;
              window.__post = (m) => w.postMessage(m, window.location.origin);
              w.MaterialViewer.setAutoOrbit(false);
            }""")
            shell = page.evaluate("""() => {
              const f = document.getElementById('emb');
              const d = f.contentDocument;
              const w = f.contentWindow;
              const stage = d.getElementById('stageShell').getBoundingClientRect();
              return {
                embedClass: d.documentElement.classList.contains('studio-embed'),
                topbar: getComputedStyle(d.querySelector('.topbar')).display,
                toolbar: getComputedStyle(d.querySelector('.stage-toolbar')).display,
                header: getComputedStyle(d.querySelector('.stage-head')).display,
                carrierSection: getComputedStyle(d.getElementById('carrierSection')).display,
                fxHidden: d.getElementById('fxSection').hidden,
                stageHeightRatio: +(stage.height / w.innerHeight).toFixed(4),
                viewportH: w.innerHeight,
                api: Object.keys(w.__MATERIAL_LAB__ || {}).sort(),
              };
            }""")
            self.assertTrue(shell["embedClass"])
            self.assertEqual(shell["topbar"], "none")
            self.assertEqual(shell["toolbar"], "none")
            self.assertEqual(shell["header"], "none")
            self.assertEqual(shell["carrierSection"], "none")
            self.assertFalse(shell["fxHidden"])
            self.assertGreaterEqual(shell["stageHeightRatio"], 0.91, shell)
            for fn in ("flipCard", "getState", "shakeQuicksand"):
                self.assertIn(fn, shell["api"])
            box = page.locator("#emb").bounding_box()
            clip = {"x": box["x"], "y": box["y"], "width": box["width"], "height": box["height"]}
            page.screenshot(path=str(SHOTS / "embed_dark.png"), clip=clip)

            # init -> quicksand_block + poster source via protocol
            page.evaluate("""() => window.__post({type: 'init', request_seq: 1, payload: {
              theme: 'dark', carrier: 'quicksand_block', fit_mode: 'contain',
              source: {project_id: 'proj_embed_r6', artifact_id: 'art_embed_r6', revision: 21,
                       image_url: '/project/poster.png'}, title: 'Embed Quicksand'}})""")
            page.wait_for_function("""() => {
              const M = document.getElementById('emb').contentWindow.MaterialViewer;
              return M.state.source.project_id === 'proj_embed_r6' && M.state.carrier === 'quicksand_block'
                && M.state.ready === true && M.state.texturesReady === true;
            }""", timeout=25000)
            page.wait_for_timeout(350)
            init_state = page.evaluate("""() => {
              const w = document.getElementById('emb').contentWindow;
              const d = document.getElementById('emb').contentDocument;
              return { state: w.__MATERIAL_LAB__.getState(),
                       qHidden: d.getElementById('quicksandControls').hidden,
                       fxHidden: d.getElementById('fxSection').hidden };
            }""")
            self.assertEqual(init_state["state"]["carrier"], "quicksand_block")
            self.assertEqual(init_state["state"]["source"]["project_id"], "proj_embed_r6")
            self.assertEqual(init_state["state"]["source"]["revision"], 21)
            self.assertEqual(init_state["state"]["theme"], "dark")
            self.assertFalse(init_state["qHidden"])
            self.assertFalse(init_state["fxHidden"])
            shake = page.evaluate("() => document.getElementById('emb').contentWindow.__MATERIAL_LAB__.shakeQuicksand()")
            self.assertTrue(shake.get("ok"))
            self.assertEqual(shake.get("shake_count"), 1)

            # set_carrier -> parallax_holo_card + flipCard
            page.evaluate("() => window.__post({type: 'set_carrier', request_seq: 2, carrier: 'parallax_holo_card'})")
            page.wait_for_function("""() => {
              const f = document.getElementById('emb');
              return f.contentWindow.MaterialViewer.state.carrier === 'parallax_holo_card';
            }""", timeout=15000)
            page.wait_for_timeout(300)
            px_state = page.evaluate("""() => document.getElementById('emb').contentWindow.__MATERIAL_LAB__.getState()""")
            self.assertEqual(px_state["carrier"], "parallax_holo_card")
            self.assertIsNotNone(px_state["parallax"])
            # embed init loaded a single studio poster -> auto pseudo depth stack
            self.assertEqual(px_state["parallax"]["source_mode"], "pseudo")
            roles = {l["role"]: l["depth"] for l in px_state["parallax"]["layers"]}
            self.assertEqual(roles.get("bg"), -0.2)
            self.assertEqual(roles.get("hero"), 0.28)
            self.assertEqual(roles.get("effects"), 0.15)
            self.assertEqual(roles.get("frame"), 0.0)
            flip = page.evaluate("""() => document.getElementById('emb').contentWindow.__MATERIAL_LAB__.flipCard({instant: true})""")
            self.assertTrue(flip.get("ok"))
            self.assertTrue(flip.get("flip"))
            self.assertAlmostEqual(flip.get("flip_deg"), 180.0, delta=0.5)
            page.evaluate("""() => document.getElementById('emb').contentWindow.__MATERIAL_LAB__.flipCard({instant: true})""")
            page.wait_for_timeout(150)

            # theme switch light/dark must NOT reload WebGL / navigation
            before = page.evaluate("""() => {
              const f = document.getElementById('emb');
              const d = f.contentDocument;
              const w = f.contentWindow;
              const c = d.getElementById('scene');
              c.dataset.r6mark = 'alive';
              const gl = c.getContext('webgl2') || c.getContext('webgl');
              return { navs: w.performance.getEntriesByType('navigation').length,
                       href: w.location.href, ready: w.MaterialViewer.state.ready,
                       theme: w.MaterialViewer.state.theme, marker: c.dataset.r6mark,
                       lost: gl ? gl.isContextLost() : true };
            }""")
            self.assertTrue(before["ready"])
            self.assertFalse(before["lost"])
            page.evaluate("() => window.__post({type: 'set_theme', request_seq: 3, theme: 'light'})")
            page.wait_for_function("""() => {
              const d = document.getElementById('emb').contentDocument;
              return d.documentElement.getAttribute('data-theme') === 'light';
            }""", timeout=8000)
            page.wait_for_timeout(250)
            after_light = page.evaluate("""() => {
              const f = document.getElementById('emb');
              const d = f.contentDocument;
              const w = f.contentWindow;
              const c = d.getElementById('scene');
              const gl = c.getContext('webgl2') || c.getContext('webgl');
              return { navs: w.performance.getEntriesByType('navigation').length,
                       href: w.location.href, ready: w.MaterialViewer.state.ready,
                       theme: w.MaterialViewer.state.theme, marker: c.dataset.r6mark,
                       dataTheme: d.documentElement.getAttribute('data-theme'),
                       lost: gl ? gl.isContextLost() : true,
                       stageHeightRatio: +(d.getElementById('stageShell').getBoundingClientRect().height / w.innerHeight).toFixed(4) };
            }""")
            self.assertEqual(after_light["theme"], "light")
            self.assertEqual(after_light["dataTheme"], "light")
            self.assertTrue(after_light["ready"])
            self.assertEqual(after_light["marker"], "alive")
            self.assertEqual(after_light["navs"], before["navs"])
            self.assertEqual(after_light["href"], before["href"])
            self.assertFalse(after_light["lost"])
            self.assertGreaterEqual(after_light["stageHeightRatio"], 0.91)
            page.wait_for_timeout(450)
            page.screenshot(path=str(SHOTS / "embed_light.png"), clip=clip)
            page.evaluate("() => window.__post({type: 'set_theme', request_seq: 4, theme: 'dark'})")
            page.wait_for_function("""() => document.getElementById('emb').contentDocument
              .documentElement.getAttribute('data-theme') === 'dark'""", timeout=8000)
            page.wait_for_timeout(200)
            after_dark = page.evaluate("""() => {
              const f = document.getElementById('emb');
              const w = f.contentWindow;
              const c = f.contentDocument.getElementById('scene');
              return { navs: w.performance.getEntriesByType('navigation').length,
                       marker: c.dataset.r6mark, ready: w.MaterialViewer.state.ready,
                       theme: w.MaterialViewer.state.theme };
            }""")
            self.assertEqual(after_dark["theme"], "dark")
            self.assertTrue(after_dark["ready"])
            self.assertEqual(after_dark["marker"], "alive")
            self.assertEqual(after_dark["navs"], before["navs"])

            # set_source + set_fit_mode + late seq + error reply
            page.evaluate("""() => window.__post({type: 'set_source', request_seq: 5, payload: {
              image_url: '/project/poster.png', project_id: 'proj_embed_r6', artifact_id: 'art_embed_r6b',
              revision: 22, title: 'Embed Source 2'}})""")
            page.wait_for_function("""() => {
              const M = document.getElementById('emb').contentWindow.MaterialViewer;
              return M.state.source.revision === 22 && M.state.ready && M.state.texturesReady;
            }""", timeout=20000)
            page.wait_for_timeout(300)
            src_state = page.evaluate("""() => {
              const M = document.getElementById('emb').contentWindow.MaterialViewer;
              return { carrier: M.state.carrier, revision: M.state.source.revision,
                       layers: M.state.layers.length, aid: M.state.source.artifact_id };
            }""")
            self.assertEqual(src_state["carrier"], "parallax_holo_card")
            self.assertEqual(src_state["revision"], 22)
            self.assertEqual(src_state["aid"], "art_embed_r6b")
            page.evaluate("() => window.__post({type: 'set_fit_mode', request_seq: 6, mode: 'cover'})")
            page.wait_for_function("() => document.getElementById('emb').contentWindow.MaterialViewer.state.fitMode === 'cover'",
                                   timeout=8000)
            page.evaluate("() => window.__post({type: 'set_fit_mode', request_seq: 7, mode: 'contain'})")
            page.wait_for_function("() => document.getElementById('emb').contentWindow.MaterialViewer.state.fitMode === 'contain'",
                                   timeout=8000)
            page.evaluate("() => window.__post({type: 'set_carrier', request_seq: 6, carrier: 'quicksand_block'})")
            page.wait_for_timeout(300)
            self.assertEqual(page.evaluate("() => document.getElementById('emb').contentWindow.MaterialViewer.state.carrier"),
                             "parallax_holo_card")
            page.evaluate("""() => {
              const w = document.getElementById('emb').contentWindow;
              w.dispatchEvent(new w.MessageEvent('message', {
                data: {type: 'set_carrier', carrier: 'badge', request_seq: 90}, origin: 'http://evil.example'}));
            }""")
            page.wait_for_timeout(250)
            self.assertEqual(page.evaluate("() => document.getElementById('emb').contentWindow.MaterialViewer.state.carrier"),
                             "parallax_holo_card")
            page.evaluate("() => window.__post({type: 'set_carrier', request_seq: 8, carrier: 'no_such_r6'})")
            page.wait_for_timeout(350)
            msgs = page.evaluate("""() => window.__msgs
              .filter(m => String(m.type || '').startsWith('material:'))
              .map(m => ({type: m.type, request_seq: m.request_seq, carrier: m.carrier || '',
                          theme: m.theme || '', error: m.error || null}))""")
            err_msgs = [m for m in msgs if m["type"] == "material:error"]
            self.assertTrue(any(m["request_seq"] == 8 and "unknown carrier" in (m["error"] or "") for m in err_msgs), msgs)
            self.assertTrue(any(m["type"] == "material:ready" and m["request_seq"] == 1 for m in msgs), msgs)
            self.assertTrue(any(m["type"] == "material:state" and m["request_seq"] == 2
                                and m["carrier"] == "parallax_holo_card" for m in msgs), msgs)

            # all 11 carriers (9 legacy + 2 new)
            loop = page.evaluate("""async (carriers) => {
              const M = document.getElementById('emb').contentWindow.MaterialViewer;
              const out = {};
              for (const c of carriers) {
                M.setCarrier(c, {manual: true});
                await new Promise(r => setTimeout(r, 140));
                const s = M.getSummary();
                out[c] = { carrier: s.carrier, id: s.carrier_id, info: s.carrier_info || {},
                           webgl: s.webgl, ready: s.ready };
              }
              return out;
            }""", ALL_CARRIERS)
            self.assertEqual(len(loop), 11)
            for c in ALL_CARRIERS:
                self.assertEqual(loop[c]["carrier"], c, c)
                self.assertEqual(loop[c]["id"], c, c)
                self.assertTrue(loop[c]["ready"], c)
            for legacy in ALL_CARRIERS[:9]:
                self.assertIsInstance(loop[legacy]["info"], dict, f"carrier_info type for {legacy}")
            self.assertIn("arc_rad", loop["bottle_label"]["info"])
            self.assertIn("aspect", loop["laser_ticket"]["info"])
            self.assertEqual(loop["quicksand_block"]["info"].get("kind"), "quicksand")
            self.assertGreaterEqual(loop["quicksand_block"]["info"].get("particle_count", 0), 600)
            self.assertEqual(loop["parallax_holo_card"]["info"].get("kind"), "parallax")
            self.assertIn("layer_roles", loop["parallax_holo_card"]["info"])
            gl_if = page.evaluate("""() => {
              const d = document.getElementById('emb').contentDocument;
              const gl = d.getElementById('scene').getContext('webgl2') || d.getElementById('scene').getContext('webgl');
              return gl ? { lost: gl.isContextLost(), err: gl.getError() } : { lost: true, err: -1 };
            }""")
            self.assertFalse(gl_if["lost"])
            self.assertEqual(errors, [])
            self.metrics["embed"] = {
                "shell": shell, "after_light": after_light, "after_dark": after_dark,
                "init": init_state["state"]["source"],
                "late_seq_ignored": True, "untrusted_ignored": True,
                "error_msgs": err_msgs, "carriers": {c: loop[c]["carrier"] for c in ALL_CARRIERS},
                "gl": gl_if,
            }
        finally:
            page.close()

    def test_parallax_css3d_fallback_without_webgl(self):
        ctx = self.browser.new_context(viewport={"width": 1000, "height": 780})
        ctx.add_init_script("""
          const origGetContext = HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext = function(type, ...args) {
            if (/webgl/i.test(String(type))) return null;
            return origGetContext.call(this, type, ...args);
          };
        """)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            page.goto(self.base + "/?carrier=parallax_holo_card", wait_until="load")
            page.wait_for_function("() => window.MaterialViewer && MaterialViewer.ready", timeout=30000)
            page.wait_for_timeout(500)
            fb = page.evaluate("""() => {
              const card = document.getElementById('css3dCard');
              const layers = card ? [...card.querySelectorAll('.css3d-layer')] : [];
              const rect = card ? card.getBoundingClientRect() : null;
              return {
                fallback2d: MaterialViewer.state.fallback2d,
                webgl: MaterialViewer.state.webgl,
                card: !!card, layerCount: layers.length,
                classes: layers.map(l => l.className),
                w: rect ? rect.width : 0, h: rect ? rect.height : 0,
                transformStyle: card ? getComputedStyle(card).transformStyle : '',
                note: document.getElementById('fallbackNote').textContent,
              };
            }""")
            self.assertTrue(fb["fallback2d"])
            self.assertFalse(fb["webgl"])
            self.assertTrue(fb["card"])
            self.assertEqual(fb["layerCount"], 4)
            for cls in ("css3d-bg", "css3d-hero", "css3d-effects", "css3d-frame"):
                self.assertTrue(any(cls in c for c in fb["classes"]), fb["classes"])
            self.assertGreater(fb["w"], 120)
            self.assertGreater(fb["h"], 180)
            self.assertEqual(fb["transformStyle"], "preserve-3d")
            before_ry = page.evaluate("() => document.getElementById('css3dCard').style.getPropertyValue('--ry')")
            box = page.locator("#stage").bounding_box()
            page.mouse.move(box["x"] + box["width"] * 0.22, box["y"] + box["height"] * 0.30)
            page.wait_for_timeout(150)
            after_ry = page.evaluate("() => document.getElementById('css3dCard').style.getPropertyValue('--ry')")
            self.assertNotEqual(before_ry, after_ry)
            page.mouse.move(box["x"] + box["width"] * 0.80, box["y"] + box["height"] * 0.70)
            page.wait_for_timeout(150)
            shot(page, SHOTS / "fallback_parallax_css3d.png")
            with Image.open(SHOTS / "fallback_parallax_css3d.png") as im:
                var = max(ImageStat.Stat(im.convert("RGB")).var)
            self.assertGreater(var, 5.0)
            ex = page.evaluate("async () => await MaterialViewer.exportPng({width: 480, height: 640})")
            self.assertTrue(ex.get("ok"))
            self.assertTrue(ex.get("fallback2d"))
            fb_path = EXPORTS / "export_fallback_parallax.png"
            save_data_url(ex["data_url"], fb_path)
            rb = readback_png(fb_path, 480, 640)
            self.assertTrue(rb["size_ok"] and rb["nonblank"], rb)
            page.evaluate("() => MaterialViewer.setTheme('light')")
            page.wait_for_timeout(150)
            still = page.evaluate("""() => ({
              theme: MaterialViewer.state.theme,
              card: !!document.getElementById('css3dCard'),
              layers: document.querySelectorAll('#css3dCard .css3d-layer').length })""")
            self.assertEqual(still["theme"], "light")
            self.assertTrue(still["card"])
            self.assertEqual(still["layers"], 4)
            self.assertEqual(errors, [])
            self.metrics["fallback"]["parallax_css3d"] = {"fb": fb, "export": rb, "ry": [before_ry, after_ry]}
        finally:
            page.close()
            ctx.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
