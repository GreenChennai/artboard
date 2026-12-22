# -*- coding: utf-8 -*-
"""V2.2.9 收官测试：审美激发入口 / context_engine 双轨 / LittleCMS 色域 /
typo_shaper / material_assets / Artboard Studio 端到端活服务。
"""
from __future__ import annotations

import http.client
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

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
PRODUCT_VERSION = json.loads((ROOT / 'tools/studio/frontend/package.json').read_text(encoding='utf-8'))['version']
STUDIO_SERVER = ROOT / "tools" / "studio" / "studio_server.py"

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def run_py(script: str, *args, env: dict | None = None, timeout: int = 120) -> subprocess.CompletedProcess:
    merged = dict(os.environ)
    merged["PYTHONIOENCODING"] = "utf-8"
    merged["PYTHONUTF8"] = "1"
    if env:
        merged.update(env)
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *[str(a) for a in args]],
        capture_output=True, text=True, encoding="utf-8", env=merged, cwd=str(ROOT), timeout=timeout)


def json_out(proc: subprocess.CompletedProcess) -> dict:
    lines = [ln for ln in (proc.stdout or "").strip().splitlines() if ln.strip()]
    assert lines, f"no stdout JSON; stderr={proc.stderr[:500]!r}"
    return json.loads(lines[-1])


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _req_json(url: str, method: str = "GET", body: dict | None = None, timeout: float = 8.0):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with OPENER.open(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return resp.status, json.loads(raw)


def _req_text(url: str, timeout: float = 8.0):
    with OPENER.open(url, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", errors="replace")


# --------------------------------------------------------------------------- #
# 1. SKILL.md v2.2.9 完整性（不设 65 行硬限）
# --------------------------------------------------------------------------- #
class TestSkillV229(unittest.TestCase):
    def test_skill_v229_completeness(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(PRODUCT_VERSION, skill)
        self.assertIn(f'\nversion: {PRODUCT_VERSION}\n', skill)
        self.assertIn("导演创意火花", skill)
        self.assertTrue("惊艳度追问" in skill or "惊艳度自检" in skill or "Wow-Factor" in skill,
                        "SKILL.md 缺少惊艳度追问 / Wow-Factor Gate")
        self.assertIn("studio_server.py", skill)
        # V2.2.9 入口不再受人为 65 行硬限约束：不得在本测试中出现 65 行上限断言；
        # 同时确认当前入口已扩展至超过旧上限（仅作为扩展事实，不设新上限）。
        lines = skill.splitlines()
        self.assertGreater(len(lines), 65, "V2.2.9 SKILL.md 应已解除旧 65 行人为压缩")


# --------------------------------------------------------------------------- #
# 2. context_engine compile 双轨注入
# --------------------------------------------------------------------------- #
class TestContextEngineV229(unittest.TestCase):
    def _compile(self, *args):
        r = run_py("context_engine.py", "compile", "--json", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d.get("ok"), d)
        prompt = d.get("prompt") or ""
        self.assertTrue(prompt, "compiled prompt 为空")
        self.assertIn("导演创意火花", prompt, "未注入导演创意火花")
        self.assertTrue(any(k in prompt for k in ("惊艳度追问", "惊艳度自检", "Wow-Factor")),
                        "未注入惊艳度追问 / Wow-Factor Gate")
        self.assertIn("studio_server.py", prompt, "未注入 Studio 提示")
        self.assertIn(f'V{PRODUCT_VERSION}', prompt)
        return d

    def test_fast_and_deep_dual_track(self):
        fast = self._compile("--mode", "fast", "--brief", "2026 夏夜海边电子音乐节主视觉海报",
                             "--format", "poster", "--size", "1242x1660", "--style", "music-digital-art")
        self.assertEqual(fast["track"], "fast")
        self.assertEqual(fast["mode"], "compile")

        deep = self._compile("--mode", "deep", "--brief", "纯 SVG 笔触复刻蒙娜丽莎油画",
                             "--format", "svg_painting", "--size", "1200x1600")
        self.assertEqual(deep["track"], "deep")
        self.assertTrue(deep.get("deep_handbooks"), "deep 轨应输出深度分册清单")
        self.assertIn("references/svg-brushstroke-painting.md", deep["deep_handbooks"])


# --------------------------------------------------------------------------- #
# 3. check_gamut.py LittleCMS --soft-proof / --gamut-mask / --schema
# --------------------------------------------------------------------------- #
class TestCheckGamutV229(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix="artboard_v229_gamut_"))
        self.addCleanup(shutil.rmtree, self.td, ignore_errors=True)

    def test_littlecms_soft_proof_and_gamut_mask(self):
        import numpy as np
        from PIL import Image, ImageCms

        arr = np.zeros((60, 90, 3), dtype=np.uint8)
        arr[:30, :45] = [255, 0, 0]
        arr[:30, 45:] = [255, 255, 0]
        arr[30:, :45] = [0, 255, 0]
        arr[30:, 45:] = [0, 0, 255]
        img_path = self.td / "rgb.png"
        Image.fromarray(arr, "RGB").save(img_path)

        # 用 Pillow 生成真实 sRGB ICC 文件（LittleCMS 可加载）
        icc_path = self.td / "srgb.icc"
        icc_path.write_bytes(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())

        mask_path = self.td / "gamut_mask.png"
        r = run_py("check_gamut.py", img_path, "--icc-profile", icc_path, "--soft-proof",
                   "--gamut-mask", mask_path, "--print-check", "--brief")
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
        d = json_out(r)
        self.assertTrue(d["ok"])
        self.assertEqual(d["mode"], "RGB")
        self.assertEqual((d["width"], d["height"]), (90, 60))
        # 外部 ICC 信息由 ImageCms 读取
        self.assertTrue(d["icc_profile"]["valid"])
        self.assertTrue(d["icc_profile"]["name"])
        self.assertTrue(d["icc_profile"]["color_space"])
        # LittleCMS 软打样统计
        sp = d["soft_proof"]
        self.assertTrue(sp["enabled"])
        self.assertIn("littlecms", sp["engine"].lower())
        self.assertEqual(sp["proof_profile"]["name"], d["icc_profile"]["name"])
        for key in ("mean_delta", "max_delta", "mean_delta_rgb", "max_delta_rgb",
                    "pixels_changed_pct", "total_pixels"):
            self.assertIn(key, sp)
        self.assertEqual(sp["total_pixels"], 90 * 60)
        self.assertGreaterEqual(sp["mean_delta_e"], 0.0)
        # 热力图导出
        gm = d["gamut_mask"]
        self.assertTrue(mask_path.is_file())
        self.assertEqual((gm["width"], gm["height"]), (90, 60))
        self.assertGreater(gm["warning_pixels"], 0)
        with Image.open(mask_path) as heat:
            self.assertEqual(heat.format, "PNG")
            self.assertEqual(heat.size, (90, 60))
            self.assertEqual(heat.mode, "RGB")
        # --print-check 保持 V2.2.8 行为
        self.assertIn("print_check", d)
        self.assertGreater(d["print_check"]["risk_ratio_pct"], 0)

    def test_schema(self):
        r = run_py("check_gamut.py", "--schema")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["ok"])
        self.assertEqual(d["kind"], "schema")
        self.assertEqual(d["script"], "check_gamut.py")
        schema = d["schema"]
        self.assertIn("--soft-proof", schema["args"])
        self.assertIn("--gamut-mask", schema["args"])
        self.assertIn("--icc-profile", schema["args"])

    def test_missing_and_bad_icc_error(self):
        from PIL import Image
        p = self.td / "x.png"
        Image.new("RGB", (8, 8), (100, 100, 100)).save(p)
        r = run_py("check_gamut.py", p, "--icc-profile", self.td / "missing.icc")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json_out(r)["error"], "ICC_PROFILE_NOT_FOUND")
        bad = self.td / "bad.icc"
        bad.write_bytes(b"not-an-icc-profile")
        r2 = run_py("check_gamut.py", p, "--icc-profile", bad)
        self.assertEqual(r2.returncode, 1)
        self.assertEqual(json_out(r2)["error"], "BAD_ICC_PROFILE")


# --------------------------------------------------------------------------- #
# 4. typo_shaper.py features / measure / balance / --schema
# --------------------------------------------------------------------------- #
class TestTypoShaperV229(unittest.TestCase):
    VARIABLE = ROOT / "fonts" / "english-roboto-flex" / "RobotoFlex-VF.ttf"
    STATIC = ROOT / "fonts" / "alimama-dongfangdakai" / "AlimamaDongFangDaKai-Regular.ttf"
    ZH = ROOT / "fonts" / "source-han-sans" / "NotoSansSC-VF.ttf"

    def test_features_static_and_variable(self):
        self.assertTrue(self.VARIABLE.is_file())
        r = run_py("typo_shaper.py", "features", "--font", self.VARIABLE)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["ok"]); self.assertEqual(d["subcommand"], "features")
        self.assertTrue(d["variable"]); self.assertTrue(d["has_wght_axis"])
        self.assertFalse(d["single_weight"])
        tags = [a["tag"] for a in d["axes"]]
        self.assertIn("wght", tags); self.assertIn("wdth", tags)
        self.assertIn("wght", d["axes_map"])
        self.assertGreaterEqual(d["units_per_em"], 256)
        self.assertEqual(d["weight_class"], 400)
        self.assertEqual(d["weight_name"], "Regular")
        self.assertIsInstance(d["features"], list)
        for k in ("kern", "liga", "tnum", "palt"):
            self.assertIn(k, d["feature_support"])
        self.assertIn("kern", d["features"])

        r2 = run_py("typo_shaper.py", "features", "--font", self.STATIC)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        s = json_out(r2)
        self.assertTrue(s["single_weight"]); self.assertTrue(s["is_single_weight"])
        self.assertFalse(s["variable"]); self.assertFalse(s["has_wght_axis"])
        self.assertIn("family", s); self.assertIn("subfamily", s)

    def test_measure_width_ratio_overflow_and_suggestions(self):
        r = run_py("typo_shaper.py", "measure", "--font", self.ZH, "--text", "春季新品发布会",
                   "--size", "120", "--max-width", "500")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["ok"]); self.assertEqual(d["subcommand"], "measure")
        self.assertEqual(d["size_px"], 120.0)
        # 7 个 CJK 字符在 1000 upem 字体中应约为 7×120=840px
        self.assertGreater(d["width_px"], 500)
        self.assertEqual(d["cjk_count"], 7); self.assertEqual(d["latin_count"], 0)
        self.assertEqual(d["cjk_ratio"], 1.0); self.assertEqual(d["latin_ratio"], 0.0)
        self.assertTrue(d["overflows"]); self.assertTrue(d["exceeds_max_width"])
        self.assertFalse(d["fits"])
        self.assertGreater(d["overflow_px"], 0)
        self.assertGreater(len(d["suggested_lines"]), 1)
        self.assertLess(d["suggested_font_size"], 120.0)
        self.assertEqual(d["suggested_line_count"], len(d["suggested_lines"]))
        for ln in d["suggested_lines"]:
            self.assertTrue(ln)

        # 英文与不超宽
        r2 = run_py("typo_shaper.py", "measure", "--font", self.VARIABLE, "--text", "Hello World",
                    "--size", "64", "--max-width", "2000")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        e = json_out(r2)
        self.assertFalse(e["overflows"]); self.assertTrue(e["fits"])
        self.assertEqual(e["latin_count"], 10); self.assertEqual(e["latin_ratio"], 1.0)
        self.assertEqual(e["overflow_px"], 0.0)
        self.assertEqual(e["suggested_lines"], ["Hello World"])

    def test_balance_and_orphan_risk(self):
        r = run_py("typo_shaper.py", "balance", "--text", "春季新品\n发布会\n邀",
                   "--font", self.ZH, "--size", "120")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["ok"]); self.assertEqual(d["subcommand"], "balance")
        self.assertEqual(d["line_count"], 3)
        self.assertEqual(len(d["line_widths_px"]), 3)
        self.assertTrue(d["orphan_risk"])
        self.assertEqual(d["orphan_risk_level"], "high")
        self.assertEqual(d["last_line_visible_chars"], 1)
        self.assertFalse(d["balanced"])
        self.assertLess(d["balance_score"], 100)
        self.assertTrue(d["orphan_risk_reasons"])
        self.assertTrue(d["suggestions"])

        r2 = run_py("typo_shaper.py", "balance", "--text", "春季新品发布会\n邀你共赴未来之约",
                    "--font", self.ZH, "--size", "100")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        d2 = json_out(r2)
        self.assertFalse(d2["orphan_risk"])
        self.assertEqual(d2["orphan_risk_level"], "none")

    def test_schema_and_errors(self):
        r = run_py("typo_shaper.py", "--schema")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["ok"]); self.assertEqual(d["kind"], "schema")
        self.assertEqual(d["script"], "typo_shaper.py")
        self.assertIn("features", d["schema"]["subcommands"])
        self.assertIn("measure", d["schema"]["subcommands"])
        self.assertIn("balance", d["schema"]["subcommands"])
        r2 = run_py("typo_shaper.py", "features", "--font", ROOT / "no_such_font.ttf")
        self.assertEqual(r2.returncode, 1)
        self.assertEqual(json_out(r2)["error"], "FONT_NOT_FOUND")


# --------------------------------------------------------------------------- #
# 5. material_assets.py list / 6 预设 / seed 确定性 / --schema
# --------------------------------------------------------------------------- #
class TestMaterialAssetsV229(unittest.TestCase):
    PRESETS = ("fine-paper", "linen-weave", "brushed-foil-normal",
               "film-grain", "glass-caustics", "holo-diffraction")

    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix="artboard_v229_mat_"))
        self.addCleanup(shutil.rmtree, self.td, ignore_errors=True)

    def test_list_all_six(self):
        r = run_py("material_assets.py", "list")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["ok"])
        self.assertEqual(d["count"], 6)
        self.assertEqual(tuple(d["names"]), self.PRESETS)
        self.assertEqual(set(d["preset_map"]), set(self.PRESETS))
        self.assertEqual([p["name"] for p in d["presets"]], list(self.PRESETS))

    def test_generate_all_six_and_seed_determinism(self):
        from PIL import Image
        import numpy as np

        outputs = []
        for preset in self.PRESETS:
            with self.subTest(preset=preset):
                p1 = self.td / f"{preset}_s7_a.png"
                p2 = self.td / f"{preset}_s7_b.png"
                p3 = self.td / f"{preset}_s8.png"
                r1 = run_py("material_assets.py", "generate", "--preset", preset,
                            "--width", "240", "--height", "180", "--out", p1,
                            "--seed", "7", "--intensity", "0.6", "--brief")
                self.assertEqual(r1.returncode, 0, (r1.stdout, r1.stderr))
                d = json_out(r1)
                self.assertTrue(d["ok"]); self.assertEqual(d["preset"], preset)
                self.assertEqual((d["width"], d["height"]), (240, 180))
                self.assertEqual(d["format"], "PNG")
                self.assertTrue(p1.is_file())
                with Image.open(p1) as im:
                    self.assertEqual(im.format, "PNG")
                    self.assertEqual(im.mode, "RGB")
                    self.assertEqual(im.size, (240, 180))
                    arr = np.asarray(im, dtype=np.float32)
                self.assertGreater(d["bytes"], 1000)
                self.assertGreater(float(arr.std()), 2.0, f"{preset} 纹理过于平坦")
                # 同 seed 同参数逐字节确定性
                r2 = run_py("material_assets.py", "generate", "--preset", preset,
                            "--width", "240", "--height", "180", "--out", p2,
                            "--seed", "7", "--intensity", "0.6")
                self.assertEqual(r2.returncode, 0, r2.stderr)
                self.assertEqual(p1.read_bytes(), p2.read_bytes(), f"{preset} 同 seed 应逐字节一致")
                # 不同 seed 应产生不同纹理
                r3 = run_py("material_assets.py", "generate", "--preset", preset,
                            "--width", "240", "--height", "180", "--out", p3, "--seed", "8")
                self.assertEqual(r3.returncode, 0, r3.stderr)
                self.assertNotEqual(p1.read_bytes(), p3.read_bytes())
                outputs.append(p1.read_bytes())
        self.assertEqual(len(set(outputs)), len(self.PRESETS), "6 个预设应互不相同")

    def test_schema_and_errors(self):
        r = run_py("material_assets.py", "--schema")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["ok"]); self.assertEqual(d["kind"], "schema")
        self.assertEqual(d["script"], "material_assets.py")
        self.assertIn("list", d["schema"]["subcommands"])
        self.assertIn("generate", d["schema"]["subcommands"])
        self.assertEqual(d["schema"]["subcommands"]["generate"]["presets"], list(self.PRESETS))
        r2 = run_py("material_assets.py", "generate", "--preset", "no-such-preset",
                    "--out", self.td / "x.png")
        self.assertEqual(r2.returncode, 1)
        self.assertEqual(json_out(r2)["error"], "UNKNOWN_PRESET")


# --------------------------------------------------------------------------- #
# 6. tools/studio/studio_server.py 端到端活服务测试
# --------------------------------------------------------------------------- #
class TestStudioServerV229(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix="artboard_v229_studio_"))
        self.addCleanup(shutil.rmtree, self.td, ignore_errors=True)
        self.proj = self.td
        (self.proj / "src").mkdir()
        (self.proj / "output").mkdir()

    def _start(self, html: str):
        (self.proj / "src" / "index.html").write_text(html, encoding="utf-8")
        from PIL import Image
        Image.new("RGB", (200, 260), (30, 40, 60)).save(self.proj / "output" / "poster_v1.png")
        port = free_port()
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        proc = subprocess.Popen(
            [sys.executable, str(STUDIO_SERVER), "--root", str(self.proj),
             "--port", str(port), "--no-open", "--no-review-station", "--archive", "",
             "--workspace", str(self.td), "--index-path", str(self.td / ".index.json"),
             "--thumb-cache", str(self.td / ".thumbs")],
            cwd=str(self.proj), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        self.addCleanup(self._stop, proc)
        return proc, f"http://127.0.0.1:{port}"

    @staticmethod
    def _stop(proc):
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass

    def _wait_ready(self, proc, base):
        for _ in range(80):
            try:
                st, h = _req_json(f"{base}/api/health", timeout=1.5)
                if st == 200 and h.get("ok"):
                    return
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.15)
        self.fail(f"Studio server 未在超时内启动（returncode={proc.poll()}）")

    def test_live_endpoints_e2e(self):
        html = ('<!doctype html>\n<html><body>\n'
                '<div class="poster" style="width:800px;height:1000px;position:relative;">\n'
                '  <h1 id="title" style="position:absolute;left:40px;top:40px;font-size:48px;">HELLO STUDIO</h1>\n'
                '</div>\n</body></html>')
        proc, base = self._start(html)
        self._wait_ready(proc, base)

        # `/` 返回前端 HTML
        st, idx = _req_text(f"{base}/")
        self.assertEqual(st, 200)
        self.assertIn("Artboard Studio", idx)

        # /api/health
        st, health = _req_json(f"{base}/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(health["ok"]); self.assertEqual(health["service"], "artboard-studio")
        self.assertEqual(health["version"], PRODUCT_VERSION)

        # /api/info
        st, info = _req_json(f"{base}/api/info")
        self.assertEqual(st, 200)
        self.assertTrue(info["ok"]); self.assertEqual(info["version"], PRODUCT_VERSION)
        self.assertEqual(Path(info["root"]).resolve(), self.proj.resolve())
        self.assertTrue(info["has_index_html"])

        # /api/gallery
        st, gal = _req_json(f"{base}/api/gallery")
        self.assertEqual(st, 200)
        self.assertTrue(gal["ok"]); self.assertGreaterEqual(gal["count"], 1)
        self.assertGreaterEqual(len(gal["items"]), 1)

        # /api/notes POST 原子写入 review/审片意见.json
        note = {"image": "output/poster_v1.png", "x": 0.1, "y": 0.2,
                "w": 0.3, "h": 0.15, "text": "主标题可以再放大一点", "kind": "box", "box": [0.1, 0.2, 0.3, 0.15]}
        st, saved = _req_json(f"{base}/api/notes", method="POST", body=note)
        self.assertEqual(st, 200)
        self.assertTrue(saved["ok"]); self.assertEqual(saved["count"], 1)
        notes_file = self.proj / "review" / "审片意见.json"
        self.assertTrue(notes_file.is_file(), "未写入 review/审片意见.json")
        saved_disk = json.loads(notes_file.read_text(encoding="utf-8"))
        self.assertEqual(saved_disk.get("version"), PRODUCT_VERSION)
        self.assertEqual(len(saved_disk.get("notes") or []), 1)
        self.assertEqual(saved_disk["notes"][0]["text"], "主标题可以再放大一点")
        # 读回
        st, got = _req_json(f"{base}/api/notes")
        self.assertEqual(st, 200); self.assertEqual(len(got["notes"]), 1)

        # /api/patch/apply Mode B full_html 写回 src/index.html
        def identity(operation):
            status, state = _req_json(f"{base}/api/patch/status")
            self.assertEqual(status, 200)
            return dict(project_id=state["project_id"], entry_html=state["entry_html"],
                        source_digest=state["source_digest"], base_revision=state["revision"],
                        operation_id=operation)

        updated_html = html.replace("HELLO STUDIO", "ARTBOARD V2.3.0")
        st, applied = _req_json(f"{base}/api/patch/apply", method="POST",
                                body={**identity("test-studio-apply"), "full_html": updated_html, "summary": "Mode B e2e title tweak"})
        self.assertEqual(st, 200)
        self.assertTrue(applied["ok"]); self.assertEqual(applied["revision"], 1)
        html_path = self.proj / "src" / "index.html"
        self.assertEqual(html_path.read_text(encoding="utf-8"), updated_html)
        pj = json.loads((self.proj / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(pj["revision"], 1)
        self.assertEqual(len(list((self.proj / ".artboard/checkpoints").glob("rev_*.json"))), 1)

        # /api/patch/undo 确定性还原
        st, undone = _req_json(f"{base}/api/patch/undo", method="POST", body=identity("test-studio-undo"))
        self.assertEqual(st, 200)
        self.assertTrue(undone["ok"]); self.assertEqual(undone["revision"], 2)
        self.assertEqual(undone["restoredRevision"], 0)
        self.assertEqual(html_path.read_text(encoding="utf-8"), html)
        pj2 = json.loads((self.proj / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(pj2["revision"], 2)
        self.assertEqual(len(list((self.proj / ".artboard/checkpoints").glob("rev_*.json"))), 2)
        self.assertEqual(pj2.get("checkpoints") or [], [])

        # /material-viewer/ 返回 200 HTML
        st, mv = _req_text(f"{base}/material-viewer/")
        self.assertEqual(st, 200)
        self.assertIn("<html", mv.lower())


if __name__ == "__main__":
    unittest.main()
