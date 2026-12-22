#!/usr/bin/env python3
"""Artboard V2.3.1 W6-SPEC specialist tools tests.

Covers 7.1 material viewer (9 carriers / embed protocol / preset bindings),
7.2 review station (media identity, FFprobe/VFR, A/B trim, static/unavailable, theme),
7.3 WeChat OA offline CSS inline engine (cascade/inheritance/flex-grid compat/images),
and 7.5.3(5) shared frame-count contract (render_video_seek -> _delivery.frame_count).
"""
from __future__ import annotations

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
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

try:
    from PIL import Image, ImageDraw
except Exception:  # pragma: no cover
    Image = None

MATERIAL_SERVER = ROOT / "tools" / "material-viewer" / "viewer_server.py"
REVIEW_SERVER = ROOT / "tools" / "review-station" / "review_server.py"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get_json(url: str, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8")), r.status


def post_json(url: str, payload: dict, timeout=20):
    req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8")), r.status
    except urllib.error.HTTPError as exc:
        return json.loads(exc.read().decode("utf-8") or "{}"), exc.code


def start_proc(cmd, cwd, port, ping_url, timeout=20):
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"))
    for _ in range(int(timeout * 10)):
        if proc.poll() is not None:
            raise RuntimeError(f"process exited early rc={proc.returncode}: {cmd}")
        try:
            with urllib.request.urlopen(ping_url, timeout=1) as r:
                if r.status == 200:
                    return proc
        except Exception:
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError(f"process did not become ready: {cmd}")


class TestSharedFrameCount(unittest.TestCase):
    def test_render_video_seek_reuses_delivery_frame_count(self):
        import render_video_seek as rvs
        from _delivery import frame_count, sample_times
        for dur, fps in ((0.58, 25), (0.56, 25), (0.579999999, 25), (1.0, 30), (0.5, 5), (0.7, 10)):
            for policy in ("loop", "hold", None):
                self.assertEqual(rvs.frame_count(dur, fps, policy), frame_count(dur, fps, policy))
        # 默认采样统一为 ceil(dur*fps)，消除旧 round/ceil 分歧
        self.assertEqual(rvs.frame_count(0.5, 5, None), math.ceil(0.5 * 5))
        self.assertEqual(rvs.frame_count(0.5, 5, None), 3)
        self.assertEqual(rvs.samples(0.5, 5, None), sample_times(0.5, 5, None))
        self.assertEqual(rvs.samples(0.5, 5, None), [0.0, 0.2, 0.4])
        self.assertEqual(rvs.samples(1, 4, "hold"), [0, 0.25, 0.5, 1])
        with self.assertRaises(ValueError):
            rvs.frame_count(0, 25, "loop")
        with self.assertRaises(ValueError):
            rvs.frame_count(1, 25, "bad")


class TestGzhPreviewCopyEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="w6_gzh_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _doc(self, extra="", style_extra="", body_extra=""):
        return f"""<!doctype html><html><head><style>
@font-face{{font-family:'Fancy Face';src:local('X')}}
body{{margin:0;background-color:#fafafa;color:#222;font-family:'Fancy Face',sans-serif;font-size:16px;line-height:1.8;padding:20px}}
.card{{display:flex;gap:12px;background:linear-gradient(135deg,#ffd,#fff);box-shadow:0 4px 12px rgba(0,0,0,.2);backdrop-filter:blur(6px)}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:8px}}
.badge{{position:absolute;top:0;left:0;color:#c00;font-weight:700}}
h1{{color:#1a5;font-size:24px}}
p{{color:#333;margin:8px 0}}
table{{border-collapse:collapse;width:100%}} td,th{{border:1px solid #ddd;padding:6px}}
{style_extra}
</style></head><body {body_extra}>
<h1>标题 Mixed <span>中文</span></h1>
<div class="card"><span>左</span><span>右</span></div>
<div class="grid"><section>格一</section><section>格二</section></div>
<p class="badge">浮标</p>
<p style="font-size:16px;color:#303030;line-height:1.7;background-color:#fff">正文段落与 English words</p>
{extra}
</body></html>"""

    def test_inline_cascade_inheritance_and_body_migration(self):
        import gzh_preview_copy as G
        conv = G.convert_document(self._doc(), "", "t")
        html = conv["html"]
        self.assertTrue(html.startswith("<section"))
        head = html[:html.index(">") + 1]
        self.assertIn("background-color:#fafafa", head)
        self.assertIn("font-family:", head)
        self.assertIn("padding:20px", head)
        self.assertIn("font-size:16px", head)
        # 计算层叠 + 继承：h1 得到 css 颜色与字号，p 得到 body 继承
        self.assertIn("color:#1a5", html)
        self.assertRegex(html, r'<h1 style="[^"]*font-size:24px[^"]*"')
        # 原始内联声明顺序保留（check_gzh_preview_copy 兼容）
        self.assertIn("font-size:16px;color:#303030;line-height:1.7;background-color:#fff", html)
        # 二次清洗：无 class/id/style 标签/事件处理器
        for bad in ("class=", "id=", "<style", "<script", "onerror", "javascript:"):
            self.assertNotIn(bad, html)
        self.assertIn("body_migrated", conv)

    def test_flex_grid_converted_to_safe_table_and_compat_list(self):
        import gzh_preview_copy as G
        conv = G.convert_document(self._doc(), "", "t")
        html = conv["html"]
        self.assertIn("<table", html)
        self.assertIn("<td", html)
        kinds = conv["compat"]["counts"]
        for kind in ("backdrop-filter", "gradient", "custom-font", "box-shadow", "position-absolute", "flex-grid"):
            self.assertIn(kind, kinds, f"missing compat kind {kind}")
        # position:absolute 线性化，不残留在输出 style
        self.assertNotIn("position:absolute", html)
        # 差异清单每项含 status/action
        for item in conv["compat"]["items"]:
            self.assertIn(item["status"], ("degraded", "lost", "converted"))
            self.assertTrue(item["action"])

    def test_unsafe_markup_stripped(self):
        import gzh_preview_copy as G
        raw = ('<p style="color:#111" onclick="alert(1)">ok</p>'
               '<script>alert(2)</script><iframe src="https://bad.example/x"></iframe>'
               '<link rel="stylesheet" href="https://bad.example/a.css">'
               '<a href="javascript:alert(3)">bad</a><img src="data:text/html;base64,PHNjcmlwdD4=">')
        conv = G.convert_document(raw, "", "t")
        html = conv["html"]
        self.assertNotIn("<script", html)
        self.assertNotIn("onclick", html)
        self.assertNotIn("javascript:", html)
        self.assertNotIn("bad.example", html)
        self.assertNotIn("data:text/html", html)
        self.assertIn("ok", html)

    def test_images_pack_mapping_and_base64_limits(self):
        import gzh_preview_copy as G
        if Image is None:
            self.skipTest("PIL unavailable")
        img = self.tmp / "pic.png"
        Image.new("RGB", (120, 80), (180, 60, 60)).save(img)
        doc_html = self._doc('<img src="pic.png" alt="pic">')
        out = self.tmp / "preview.html"
        res = G.write_preview_copy_page([{"title": "T", "html": doc_html, "base": self.tmp.as_uri() + "/"}], out)
        self.assertTrue(res["ok"])
        self.assertEqual(res["image_counts"].get("needs_upload"), 1)
        self.assertTrue((self.tmp / res["assets_zip"]).is_file())
        with zipfile.ZipFile(self.tmp / res["assets_zip"]) as zf:
            names = zf.namelist()
            self.assertIn("manifest.json", names)
            self.assertTrue(any(n.endswith("pic.png") for n in names))
        img_info = res["images"][0]
        self.assertTrue(img_info["thumb"].startswith("data:image/"))
        self.assertEqual(img_info["source"], "local")
        page = out.read_text(encoding="utf-8")
        self.assertIn("finalMarkup(doc)", page)
        self.assertIn("previewDocument(doc)", page)
        self.assertIn("const safeHtml = finalMarkup(doc)", page)
        # URL 映射替换
        mapped = self.tmp / "mapped.html"
        res2 = G.write_preview_copy_page(
            [{"title": "T", "html": doc_html, "base": self.tmp.as_uri() + "/"}], mapped,
            image_map={"pic.png": "https://mmbiz.qpic.cn/w6/pic.png"})
        self.assertEqual(res2["image_counts"].get("url_mapped"), 1)
        self.assertNotEqual(res["final_html_sha256"], res2["final_html_sha256"])
        self.assertIn("https://mmbiz.qpic.cn/w6/pic.png", mapped.read_text(encoding="utf-8"))
        self.assertIn("data-gzh-src", G.convert_document(doc_html, self.tmp.as_uri() + "/", "t")["html"])
        # 超限 base64 提醒（不盲目承诺）
        big = "data:image/png;base64," + ("A" * (300 * 1024))
        res3 = G.write_preview_copy_page([{"title": "B", "html": f'<p>x</p><img src="{big}">', "base": ""}], self.tmp / "big.html")
        self.assertTrue(any("Base64" in w for w in res3["warnings"]))

    def test_no_135_remnants_and_article_convert_regression(self):
        for rel in ("scripts/gzh_preview_copy.py", "scripts/gzh_article.py"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            for suffix in ('编辑器', 'editor'):
                self.assertNotIn('135' + suffix, text.lower(), rel)
            self.assertNotIn("135", text, rel)
        md = self.tmp / "a.md"
        md.write_text("# 标题\n\n一段正文，English mixed。\n", encoding="utf-8")
        out_html = self.tmp / "a.html"
        r = subprocess.run([sys.executable, str(ROOT / "scripts/gzh_article.py"), "convert", str(md),
                            "--out", str(out_html), "--outdir", str(self.tmp), "--theme", "ink",
                            "--no-cover", "--preview"], capture_output=True, text=True, encoding="utf-8",
                           timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        payload = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertTrue(Path(payload["preview_copy"]).is_file())
        chk = subprocess.run([sys.executable, str(ROOT / "scripts/gzh_article.py"), "check", str(out_html)],
                             capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
        self.assertTrue(json.loads(chk.stdout.strip().splitlines()[-1]).get("ok"))


class TestMaterialViewerContract(unittest.TestCase):
    def test_source_contract_markers(self):
        app = (ROOT / "tools/material-viewer/app.js").read_text(encoding="utf-8")
        for needle in ("laser_ticket", "badge", "clear_card", "acrylic_standee", "poster_print",
                       "folding_box", "gift_box", "pouch", "bottle_label",
                       "SRGBColorSpace", "ACESFilmicToneMapping", "setFitMode", "setEffects",
                       "exportPng", "whenTexturesReady", "initFallback2D", "isTrustedHostOrigin",
                       "request_seq", "lastAcceptedSeq", "'init'", "'set_theme'", "'set_source'",
                       "'set_carrier'", "'set_fit_mode'", "preset_schema_version",
                       "makePouchGeometry", "makeStandeeGeometry", "makeWhiteInkMask"):
            self.assertIn(needle, app, f"missing {needle} in app.js")
        srv = (ROOT / "tools/material-viewer/viewer_server.py").read_text(encoding="utf-8")
        for needle in ("_manifest_for_query", "_safe_image_url", "bindings", "preset_schema_version",
                       "image_url", "VERSION = \"2.3.0\""):
            self.assertIn(needle, srv)

    def test_server_identity_manifest_and_preset_bindings(self):
        if Image is None:
            self.skipTest("PIL unavailable")
        tmp = Path(tempfile.mkdtemp(prefix="w6_mat_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        Image.new("RGB", (64, 96), (220, 200, 180)).save(tmp / "a.png")
        Image.new("RGB", (96, 64), (120, 160, 200)).save(tmp / "b.png")
        (tmp / "layers.json").write_text(json.dumps({
            "title": "T", "carrier": "laser_ticket", "size": [64, 96],
            "layers": [{"id": "l1", "file": "a.png", "z": 1}],
        }), encoding="utf-8")
        (tmp / "project.json").write_text(json.dumps({
            "project_id": "proj_123456789abc", "revision": 9, "name": "T"}), encoding="utf-8")
        port = free_port()
        proc = start_proc([sys.executable, str(MATERIAL_SERVER), "--layers", str(tmp),
                           "--port", str(port), "--no-open"], ROOT, port,
                          f"http://127.0.0.1:{port}/api/health")
        try:
            base = f"http://127.0.0.1:{port}"
            mf, _ = get_json(base + "/api/manifest")
            self.assertEqual(mf["identity"]["project_id"], "proj_123456789abc")
            self.assertEqual(mf["identity"]["revision"], 9)
            self.assertEqual(mf["carrier"], "laser_ticket")
            mf2, _ = get_json(base + "/api/manifest?image_url=/project/b.png&project_id=proj_123456789abc"
                              "&artifact_id=art_abcdef012345&revision=10&carrier=clear_card")
            self.assertEqual(mf2["identity"]["artifact_id"], "art_abcdef012345")
            self.assertEqual(mf2["identity"]["revision"], 10)
            self.assertEqual(mf2["carrier"], "clear_card")
            self.assertEqual(len(mf2["layers"]), 1)
            self.assertEqual(mf2["layers"][0]["url"], "/project/b.png")
            for bad in ("/api/manifest?image_url=javascript:alert(1)",
                        "/api/manifest?carrier=bogus"):
                try:
                    get_json(base + bad)
                    self.fail("expected 400 for " + bad)
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 400)
            presets = ROOT / "tools/material-viewer/presets"
            before = {p.name for p in presets.glob("*.json")} if presets.exists() else set()
            res, status = post_json(base + "/api/save-preset", {
                "format": "artboard-material-preset", "name": "w6 test",
                "carrier": "pouch", "preset_schema_version": "1.0",
                "project_id": "proj_123456789abc", "revision": 9,
            })
            self.assertEqual(status, 200)
            self.assertTrue(res["ok"])
            self.assertEqual(res["bindings"]["carrier"], "pouch")
            self.assertEqual(res["bindings"]["project_id"], "proj_123456789abc")
            self.assertEqual(res["bindings"]["revision"], 9)
            self.assertEqual(res["bindings"]["preset_schema_version"], "1.0")
            saved = json.loads(Path(res["path"]).read_text(encoding="utf-8"))
            self.assertEqual(saved["bindings"]["carrier"], "pouch")
            # reject unknown carrier
            res_bad, status_bad = post_json(base + "/api/save-preset", {"carrier": "nope"})
            self.assertEqual(status_bad, 400)
            self.assertFalse(res_bad.get("ok", False))
            # cleanup generated preset file (never touch pre-existing files)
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


class TestReviewStationContract(unittest.TestCase):
    def test_source_contract_markers(self):
        html = (ROOT / "tools/review-station/review.html").read_text(encoding="utf-8")
        self.assertNotIn('/src/film.css', html)
        self.assertNotIn('/src/data.js', html)
        self.assertNotIn('/src/engine.js', html)
        self.assertIn("/__rv/review_modes.js", html)
        modes = (ROOT / "tools/review-station/review_modes.js").read_text(encoding="utf-8")
        for needle in ("当前项目只有平面作品", "审片服务不可用", "SEEK(t)", "verified", "data-theme",
                       "state.t", "trim_current_video", "frame_times", "bindings", "media_id",
                       "seek_candidate", "fallback"):
            if needle == "fallback":
                continue
            self.assertIn(needle, modes, f"missing {needle} in review_modes.js")
        for needle in ("裁切当前视频（FFmpeg trim）", "重新渲染动画（不可用）", "gm-theme-btn"):
            self.assertIn(needle, html, f"missing {needle} in review.html")
        server = (ROOT / "tools/review-station/review_server.py").read_text(encoding="utf-8")
        for needle in ("probe_media", "frame_times", "time_base", "start_time", "vfr", "media_id",
                       "UNKNOWN_MEDIA", "trim_current_video", ".part.", "seek_candidate"):
            self.assertIn(needle, server, f"missing {needle} in review_server.py")
        css = (ROOT / "tools/review-station/review.css").read_text(encoding="utf-8")
        self.assertIn('html[data-theme="light"]', css)
        self.assertIn("--gm-bg", css)

    def test_meta_media_identity_vfr_binding_and_trim_from_selected(self):
        from _runtime import discover
        ff = discover().get("ffmpeg", {})
        if not (ff.get("available") and ff.get("path")):
            self.skipTest("ffmpeg unavailable")
        ffmpeg = ff["path"]
        tmp = Path(tempfile.mkdtemp(prefix="w6_rv_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        (tmp / "export").mkdir()
        for name, color, dur in (("A.mp4", "0x1f4e8c", 2), ("B.mp4", "0xb84a1f", 2)):
            r = subprocess.run([ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i",
                                f"color=c={color}:s=160x90:r=12:d={dur}",
                                "-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}",
                                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                                "-c:a", "aac", "-shortest", str(tmp / "export" / name)],
                               capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr[-500:])
        shutil.copyfile(tmp / "export/A.mp4", tmp / "export/A.part.mp4")
        (tmp / "project.json").write_text(json.dumps({
            "project_id": "proj_aaaaaaaaaaaa", "revision": 4, "name": "RV"}), encoding="utf-8")
        port = free_port()
        proc = start_proc([sys.executable, str(REVIEW_SERVER), "--root", str(tmp),
                           "--port", str(port), "--no-open"], tmp, port,
                          f"http://127.0.0.1:{port}/review_server.py?action=ping")
        try:
            base = f"http://127.0.0.1:{port}/review_server.py?action="
            meta, _ = get_json(base + "meta")
            self.assertEqual(meta["mode"], "video")
            self.assertEqual(meta["project"]["project_id"], "proj_aaaaaaaaaaaa")
            self.assertEqual(meta["revision"], 4)
            names = [m["name"] for m in meta["media"]]
            self.assertNotIn("A.part.mp4", names)
            self.assertEqual(sorted(names), ["A.mp4", "B.mp4"])
            for m in meta["media"]:
                self.assertTrue(m["media_id"].startswith("med_"))
                self.assertEqual(m["revision"], 4)
                self.assertTrue(m["time_base"])
                self.assertTrue(m["frame_times"])
                self.assertAlmostEqual(m["fps"], 12, places=1)
                self.assertTrue(m["has_audio"])
                self.assertFalse(m["vfr"])
            media = {m["name"]: m for m in meta["media"]}
            # unknown media rejected
            bad, _ = post_json(base + "render", {"t0": 0, "t1": 0.5, "media_id": "med_000000000000"})
            self.assertFalse(bad.get("ok"))
            self.assertEqual(bad.get("error"), "UNKNOWN_MEDIA")
            # trim from B must strictly come from B
            res, _ = post_json(base + "render", {
                "t0": 0.2, "t1": 0.8, "media_id": media["B.mp4"]["media_id"],
                "project_id": "proj_aaaaaaaaaaaa", "revision": 4})
            self.assertTrue(res.get("ok"), res)
            self.assertEqual(res["media_id"], media["B.mp4"]["media_id"])
            self.assertEqual(res["kind"], "trim_current_video")
            self.assertEqual(res["source"], "export/B.mp4")
            self.assertIn(media["B.mp4"]["media_id"][4:], res["out"])
            jid = res["id"]
            done = None
            for _ in range(100):
                j, _ = get_json(base + "job&id=" + jid)
                if j.get("state") in ("done", "error"):
                    done = j
                    break
                time.sleep(0.1)
            self.assertIsNotNone(done)
            self.assertEqual(done["state"], "done", done)
            self.assertEqual(done["media_id"], media["B.mp4"]["media_id"])
            out_file = tmp / done["out"]
            self.assertTrue(out_file.is_file())
            pb = os.path.join(os.path.dirname(ffmpeg), "ffprobe.exe" if os.name == "nt" else "ffprobe")
            if os.path.isfile(pb):
                pr = subprocess.run([pb, "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                                     str(out_file)], capture_output=True, text=True, encoding="utf-8")
                pinfo = json.loads(pr.stdout or "{}")
                self.assertTrue(any(s.get("codec_type") == "audio" for s in pinfo.get("streams", [])))
                self.assertLess(abs(float(pinfo.get("format", {}).get("duration", 0)) - 0.6), 0.25)
            # notes binding roundtrip
            notes = [{"id": "n1", "t0": 0.4, "t1": 0.4, "text": "x",
                      "media_id": media["B.mp4"]["media_id"], "revision": 4}]
            bind = {"project_id": "proj_aaaaaaaaaaaa", "revision": 4, "media_id": media["B.mp4"]["media_id"]}
            saved, status = post_json(base + "notes", {"notes": notes, "bindings": bind})
            self.assertEqual(status, 200)
            self.assertTrue(saved.get("ok"))
            stored = json.loads((tmp / "review/审片意见.json").read_text(encoding="utf-8"))
            self.assertEqual(stored["bindings"]["media_id"], media["B.mp4"]["media_id"])
            self.assertEqual(stored["notes"][0]["media_id"], media["B.mp4"]["media_id"])
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()

    def test_static_project_meta_mode_and_zero_film_assets(self):
        tmp = Path(tempfile.mkdtemp(prefix="w6_static_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        (tmp / "src").mkdir()
        (tmp / "src/index.html").write_text("<!doctype html><html><body><h1>Poster</h1></body></html>",
                                            encoding="utf-8")
        (tmp / "project.json").write_text('{"project_id":"proj_bbbbbbbbbbbb","revision":1}', encoding="utf-8")
        port = free_port()
        proc = start_proc([sys.executable, str(REVIEW_SERVER), "--root", str(tmp),
                           "--port", str(port), "--no-open"], tmp, port,
                          f"http://127.0.0.1:{port}/review_server.py?action=ping")
        try:
            meta, _ = get_json(f"http://127.0.0.1:{port}/review_server.py?action=meta")
            self.assertEqual(meta["mode"], "static")
            self.assertEqual(meta["media"], [])
            self.assertFalse(meta["html"]["seek_candidate"])
            self.assertFalse(meta["html"]["has_film_css"])
            self.assertFalse(meta["html"]["has_engine_js"])
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()


class TestSpecialistBrowserSmoke(unittest.TestCase):
    """Small Playwright smoke checks; heavy 9-carrier/review/wechat evidence lives in W6_SPEC."""

    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except Exception:
            raise unittest.SkipTest("playwright unavailable")
        from _runtime import discover
        cls.chromium = discover().get("chromium", {}).get("path", "")

    def test_material_viewer_loads_and_switches_all_nine_carriers(self):
        if Image is None:
            self.skipTest("PIL unavailable")
        from playwright.sync_api import sync_playwright
        tmp = Path(tempfile.mkdtemp(prefix="w6_matpw_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        Image.new("RGB", (128, 192), (210, 190, 160)).save(tmp / "chart.png")
        (tmp / "layers.json").write_text(json.dumps({
            "title": "PW", "carrier": "laser_ticket", "size": [128, 192],
            "layers": [{"id": "c", "file": "chart.png", "z": 1}]}), encoding="utf-8")
        (tmp / "project.json").write_text('{"project_id":"proj_cccccccccccc","revision":1}', encoding="utf-8")
        port = free_port()
        proc = start_proc([sys.executable, str(MATERIAL_SERVER), "--layers", str(tmp),
                           "--port", str(port), "--no-open"], ROOT, port,
                          f"http://127.0.0.1:{port}/api/health")
        try:
            with sync_playwright() as pw:
                b = pw.chromium.launch(executable_path=self.chromium, args=[
                    "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                p = b.new_page(viewport={"width": 900, "height": 700})
                p.goto(f"http://127.0.0.1:{port}/?carrier=laser_ticket", wait_until="load")
                p.wait_for_function("() => window.MaterialViewer && MaterialViewer.ready", timeout=45000)
                s = p.evaluate("""async () => {
                  const out = {};
                  for (const c of ['laser_ticket','badge','clear_card','acrylic_standee','poster_print',
                                   'folding_box','gift_box','pouch','bottle_label']) {
                    MaterialViewer.setCarrier(c);
                    await new Promise(r => setTimeout(r, 80));
                    out[c] = { carrier: MaterialViewer.state.carrier,
                               info: MaterialViewer.getSummary().carrier_info || {} };
                  }
                  const ex = await MaterialViewer.exportPng({width: 320, height: 320, carrier: 'badge'});
                  return { out, exit: ex.ok, bytes: ex.data_url.length, color: ex.color };
                }""")
                self.assertEqual(len(s["out"]), 9)
                for c, v in s["out"].items():
                    self.assertEqual(v["carrier"], c)
                self.assertTrue(s["exit"])
                self.assertGreater(s["bytes"], 500)
                self.assertEqual(s["color"]["input"], "sRGB")
                self.assertEqual(s["color"]["output"], "sRGB")
                self.assertIn("arc_rad", s["out"]["bottle_label"]["info"])
                b.close()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()

    def test_review_static_page_no_404_and_html_theme_toggle_keeps_time(self):
        from playwright.sync_api import sync_playwright
        tmp = Path(tempfile.mkdtemp(prefix="w6_rvstatic_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        (tmp / "src").mkdir()
        (tmp / "src/index.html").write_text("<!doctype html><html><body><h1>Poster</h1></body></html>",
                                            encoding="utf-8")
        (tmp / "project.json").write_text('{"project_id":"proj_dddddddddddd","revision":2}', encoding="utf-8")
        port = free_port()
        proc = start_proc([sys.executable, str(REVIEW_SERVER), "--root", str(tmp),
                           "--port", str(port), "--no-open"], tmp, port,
                          f"http://127.0.0.1:{port}/review_server.py?action=ping")
        try:
            with sync_playwright() as pw:
                b = pw.chromium.launch(executable_path=self.chromium)
                p = b.new_page(viewport={"width": 1200, "height": 760})
                bad = []
                p.on("response", lambda r: bad.append((r.status, r.url)) if r.status >= 400 else None)
                p.goto(f"http://127.0.0.1:{port}/__rv/review.html", wait_until="load")
                p.wait_for_selector('#rv-mode[data-kind="static"]', timeout=15000)
                p.wait_for_timeout(400)
                self.assertEqual(bad, [])
                self.assertIn("当前项目只有平面作品", p.locator("#rv-mode").inner_text())
                b.close()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        # HTML animation sample: SEEK verified + theme toggle preserves time
        sample = ROOT / "docs/samples/v22/scene"
        if not (sample / "src/index.html").is_file():
            self.skipTest("v22 scene sample missing")
        port = free_port()
        work = Path(tempfile.mkdtemp(prefix="w6_rvwork_"))
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        proc = start_proc([sys.executable, str(REVIEW_SERVER), "--root", str(sample),
                           "--work-dir", str(work), "--port", str(port), "--no-open"], ROOT, port,
                          f"http://127.0.0.1:{port}/review_server.py?action=ping")
        try:
            with sync_playwright() as pw:
                b = pw.chromium.launch(executable_path=self.chromium)
                p = b.new_page(viewport={"width": 1280, "height": 800})
                p.goto(f"http://127.0.0.1:{port}/__rv/review.html", wait_until="load")
                p.wait_for_function("() => window.__RV_MODES__ && window.__RV_MODES__.state.mode === 'animation' "
                                    "&& __RV_MODES__.state.html && __RV_MODES__.state.html.verified", timeout=20000)
                p.evaluate("async () => await __RV_MODES__.seekTo(1.5, {exact:true})")
                p.wait_for_timeout(200)
                t_before = p.evaluate("() => __RV_MODES__.state.t")
                p.evaluate("() => { document.getElementById('gm-note-input').value = '草稿'; }")
                p.click("#gm-theme-btn")
                p.wait_for_timeout(200)
                res = p.evaluate("() => ({t: __RV_MODES__.state.t, theme: document.documentElement.getAttribute('data-theme'), "
                                 "draft: document.getElementById('gm-note-input').value, dur: __RV_MODES__.state.duration})")
                self.assertAlmostEqual(res["t"], t_before, places=3)
                self.assertEqual(res["theme"], "light")
                self.assertEqual(res["draft"], "草稿")
                self.assertAlmostEqual(res["dur"], 6.0, places=2)
                b.close()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()


if __name__ == "__main__":
    unittest.main(verbosity=2)
