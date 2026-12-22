#!/usr/bin/env python3
"""Artboard V2.3.1 E1 / REV-R3 审片台完整工作台回归测试。

覆盖：
1. 源码契约 + node --check（原 151KB review.js 唯一主工作台，废除 rv-generic 简易壳）；
2. 真实 MP4（FFmpeg 隔离生成 A/B/VFR）：#rv-left/#rv-right/#rv-viewport/原时间轴/#rv-sublayer/
   原字幕编辑器/原意见面板全部真实挂载；SRT 导入/新建 → 字幕实时叠加 → 编辑 Ctrl+Z 撤销 →
   保存重开持久；VFR PTS 逐帧（含键盘 Ctrl+→）；A→B 切换后 FFmpeg trim 严格输出 B 片
   （FFprobe + 首末帧像素）；点/区间意见绑定 project_id + media_id + revision；
3. 通用 SEEK(t) HTML（docs/samples/v22/scene）跑在完整原工作台：逐帧/字幕/意见/裁切拒绝；
4. 纯静态项目零 404 与友好空态；真实 SHOWCASE bloom.mp4（竖屏 24fps）；
5. ?embed=1 1440×900：#rv-topbar 隐藏、无冗余顶/底提示条、#rv-viewport 高度占比 ≥ 70%、
   亮暗主题 postMessage 校验 origin+request_seq 且不重载不丢时间/字幕草稿。
"""
from __future__ import annotations

import contextlib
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
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None

STATION = ROOT / "tools" / "review-station"
REVIEW_SERVER = STATION / "review_server.py"
JS_FILES = [STATION / "review.js", STATION / "review_modes.js", STATION / "review_adapter.js"]
BLOOM_PROJECT = Path(r"D:/Github/_v231_runs/run-20261219-v231/SHOWCASE_FINAL/6-秋日手冲")
SCENE_SAMPLE = ROOT / "docs/samples/v22/scene"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get_json(url: str, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8")), r.status


def post_json(url: str, payload: dict, timeout=30):
    req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8")), r.status
    except urllib.error.HTTPError as exc:
        return json.loads(exc.read().decode("utf-8") or "{}"), exc.code


@contextlib.contextmanager
def review_server(root: Path, work: Path | None = None):
    port = free_port()
    cmd = [sys.executable, str(REVIEW_SERVER), "--root", str(root), "--port", str(port), "--no-open"]
    if work is not None:
        cmd += ["--work-dir", str(work)]
    proc = subprocess.Popen(cmd, cwd=str(root), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"))
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(300):
            if proc.poll() is not None:
                raise RuntimeError(f"review server exited early rc={proc.returncode}: {cmd}")
            try:
                with urllib.request.urlopen(base + "/review_server.py?action=ping", timeout=1) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.1)
        else:
            raise RuntimeError("review server did not become ready")
        yield base, port
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def chromium_path() -> str:
    from _runtime import discover
    return discover().get("chromium", {}).get("path", "")


def ffmpeg_info() -> dict:
    from _runtime import discover
    return discover().get("ffmpeg", {}) or {}


def ffprobe_exe() -> str:
    info = ffmpeg_info()
    ff = info.get("path", "")
    if ff:
        cand = os.path.join(os.path.dirname(ff), "ffprobe.exe" if os.name == "nt" else "ffprobe")
        if os.path.isfile(cand):
            return cand
    return shutil.which("ffprobe") or ""


def node_exe() -> str:
    for cand in (shutil.which("node"), shutil.which("node.exe"), r"D:/Github/SDKLib/nodejs/node.exe",
                 r"D:/Github/SDKLib/nodejs/node"):
        if cand and os.path.isfile(cand):
            return cand
    return ""


def make_color_video(ff: str, out: Path, color: str, dur: float, fps: int = 25,
                     size: str = "320x180", audio_freq: int = 440) -> None:
    r = subprocess.run(
        [ff, "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s={size}:r={fps}:d={dur}",
         "-f", "lavfi", "-i", f"sine=frequency={audio_freq}:sample_rate=44100:duration={dur}",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "64k", "-shortest", "-movflags", "+faststart", str(out)],
        capture_output=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {r.stderr.decode('utf-8', 'replace')[-500:]}")


def make_vfr_video(ff: str, out: Path, work: Path) -> None:
    """30 帧变帧率：前 10 帧 0.04s，中 10 帧 0.08s，后 10 帧 0.05s（PTS 在 0.40s 跳变）。"""
    frames = work / "_vfr_frames"
    frames.mkdir(parents=True, exist_ok=True)
    lines = []
    for i, d in enumerate([0.04] * 10 + [0.08] * 10 + [0.05] * 10):
        png = frames / f"f{i:03d}.png"
        if Image is not None:
            from PIL import ImageDraw
            im = Image.new("RGB", (160, 90), (40 + i * 5, 80, 140))
            dr = ImageDraw.Draw(im)
            dr.rectangle((0, 0, 159, 89), outline=(255, 255, 255), width=2)
            dr.text((8, 8), f"VFR {i:02d} {d:.2f}s", fill=(255, 255, 255))
            im.save(png)
        else:
            subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i",
                            f"color=c=0x28508c:s=160x90:d=0.04", "-frames:v", "1", str(png)],
                           capture_output=True, check=True)
        lines.append(f"file '{png.as_posix()}'")
        lines.append(f"duration {d}")
    lines.append(f"file '{(frames / 'f029.png').as_posix()}'")
    concat = work / "_vfr_concat.txt"
    concat.write_text("\n".join(lines) + "\n", encoding="utf-8")
    r = subprocess.run([ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat),
                        "-fps_mode", "vfr", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                        str(out)], capture_output=True, timeout=180)
    shutil.rmtree(frames, ignore_errors=True)
    concat.unlink(missing_ok=True)
    if r.returncode != 0:
        raise RuntimeError(f"vfr ffmpeg failed: {r.stderr.decode('utf-8', 'replace')[-500:]}")


def ffprobe_json(path: Path) -> dict:
    pb = ffprobe_exe()
    r = subprocess.run([pb, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    return json.loads(r.stdout or "{}")


def frame_mean_rgb(ff: str, video: Path, t: float, png: Path) -> tuple[float, float, float]:
    subprocess.run([ff, "-y", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(video),
                    "-frames:v", "1", str(png)], capture_output=True, timeout=60, check=True)
    im = Image.open(png).convert("RGB")
    px = list(im.getdata())
    n = max(1, len(px))
    return tuple(sum(p[i] for p in px) / n for i in range(3))


def make_media_fixture(work: Path, ff: str) -> None:
    (work / "export").mkdir(parents=True, exist_ok=True)
    make_color_video(ff, work / "export" / "A.mp4", "0x1f4e8c", 4, 25, "320x180", 440)
    make_color_video(ff, work / "export" / "B.mp4", "0xb84a1f", 5, 25, "320x180", 660)
    make_vfr_video(ff, work / "export" / "VFR.mp4", work)
    (work / "project.json").write_text(json.dumps(
        {"project_id": "proj_0a1b2c3d4e5f", "revision": 5, "name": "R3 Full Station"}), encoding="utf-8")


def wait_workbench(page, kind: str = "any", media: str = "", timeout: int = 25000):
    cond = ("() => window.__RV_MODES__ && window.__RV_MODES__.state.ready && window.__rv && "
            "window.__RV_SRC__ && window.__RV_SRC__.kind() !== 'none'")
    if kind == "video":
        cond = ("() => window.__RV_MODES__ && "
                "window.__RV_MODES__.state.ready && window.__rv && window.__RV_SRC__ && "
                "window.__RV_SRC__.kind() === 'video' && document.getElementById('rv-video') && "
                "document.getElementById('rv-video').readyState >= 1" +
                (f" && window.__RV_MODES__.state.selectedMediaId === '{media}'" if media else ""))
    elif kind == "html":
        cond = ("() => window.__RV_MODES__ && window.__RV_MODES__.state.ready && window.__rv && "
                "window.__RV_SRC__ && window.__RV_SRC__.kind() === 'html' && "
                "__RV_MODES__.state.html && __RV_MODES__.state.html.verified")
    page.wait_for_function(cond, timeout=timeout)


def attach_guards(page):
    errors, bad = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append("console:" + m.text) if m.type == "error" else None)
    page.on("response", lambda r: bad.append((r.status, r.url)) if r.status >= 400 else None)
    return errors, bad


def find_frame(page, part: str = "review.html"):
    for _ in range(200):
        for fr in page.frames:
            if part in (fr.url or ""):
                return fr
        time.sleep(0.1)
    raise AssertionError("iframe frame not found: " + part)


class TestR3SourceContract(unittest.TestCase):
    def test_source_contract_and_no_generic_shell(self):
        html = (STATION / "review.html").read_text(encoding="utf-8")
        modes = (STATION / "review_modes.js").read_text(encoding="utf-8")
        adapter = (STATION / "review_adapter.js").read_text(encoding="utf-8")
        css = (STATION / "review.css").read_text(encoding="utf-8")
        for bad in ("/src/film.css", "/src/data.js", "/src/engine.js", 'id="rv-generic"'):
            self.assertNotIn(bad, html)
        for idn in ("rv-left", "rv-right", "rv-viewport", "rv-transport", "rv-bar", "rv-subbar",
                    "rv-sublayer", "sb-list", "sb-new", "mk-list", "gm-note-input",
                    "gm-clip-run", "gm-clip-t0", "gm-clip-t1", "gm-theme-btn", "rv-source-select",
                    "rv-frame", "rv-video", "rv-help"):
            self.assertIn(f'id="{idn}"', html, f"review.html missing {idn}")
        for needle in ("/__rv/review_modes.js", "裁切当前视频（FFmpeg trim）", "重新渲染动画（不可用）", "gm-theme-btn"):
            self.assertIn(needle, html)
        for needle in ("当前项目只有平面作品", "审片服务不可用", "SEEK(t)", "verified", "data-theme",
                       "state.t", "trim_current_video", "frame_times", "bindings", "media_id",
                       "seek_candidate", "review_adapter.js", "/__rv/review.js", "isTrustedOrigin",
                       "request_seq", "lastAcceptedSeq", "studio:setTheme"):
            self.assertIn(needle, modes, f"review_modes.js missing {needle}")
        for needle in ("__ab.seek", "SEEK", "frameTimes", "stepFrame", "seekExact", "bindings",
                       "retime", "rv-video", "rv-frame", "VFR", "clockTime", "setPlaying"):
            self.assertIn(needle, adapter, f"review_adapter.js missing {needle}")
        for needle in ("html.rv-embed #rv-topbar", "display: none !important",
                       'html[data-theme="light"]', "--gm-bg", "#rv-right-head", ".rv-src-el",
                       "#rv-viewport", "scrollbar-color"):
            self.assertIn(needle, css, f"review.css missing {needle}")
        # 原 151KB 工作台的原控件仍在
        for idn in ("sb-toggle", "sb-save", "sb-undo", "sb-file", "sb-filein", "mk-point",
                    "mk-range", "sel-fps", "sel-speed", "zm-in", "zm-out", "zm-fit",
                    "btn-prev", "btn-next", "btn-play", "btn-full", "btn-help",
                    "rv-bar-marks", "rv-bar-ranges", "rv-pan"):
            self.assertIn(f'id="{idn}"', html, f"original workbench control missing: {idn}")

    def test_node_check_all_modified_js(self):
        node = node_exe()
        if not node:
            self.skipTest("node not available")
        for f in JS_FILES:
            r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=60)
            self.assertEqual(r.returncode, 0, f"node --check failed for {f}: {r.stderr}")


class TestR3VideoWorkbench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ff = ffmpeg_info()
        if not ff.get("available") or not ff.get("path"):
            raise unittest.SkipTest("ffmpeg unavailable")
        cls.ff = ff["path"]
        cls.fixture = Path(tempfile.mkdtemp(prefix="r3_media_fixture_"))
        make_media_fixture(cls.fixture, cls.ff)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.fixture, ignore_errors=True)

    def _new_root(self) -> Path:
        tmp = Path(tempfile.mkdtemp(prefix="r3_video_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        shutil.copytree(self.fixture, tmp, dirs_exist_ok=True)
        return tmp

    def test_mp4_full_workbench_subtitles_undo_save_reopen(self):
        from playwright.sync_api import sync_playwright
        tmp = self._new_root()
        with review_server(tmp) as (base, _port):
            meta, _ = get_json(base + "/review_server.py?action=meta")
            self.assertEqual(meta["mode"], "video")
            media = {m["name"]: m for m in meta["media"]}
            b_id = media["B.mp4"]["media_id"]
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=chromium_path())
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors, bad = attach_guards(page)
                page.goto(f"{base}/__rv/review.html?media_id={b_id}", wait_until="load")
                wait_workbench(page, "video", b_id)
                page.wait_for_timeout(250)
                mount = page.evaluate("""() => {
                  const vis = id => { const e = document.getElementById(id); if (!e) return null;
                    const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
                    return {w:r.width, h:r.height, display:cs.display, hidden:e.hidden}; };
                  return {
                    left: vis('rv-left'), right: vis('rv-right'), viewport: vis('rv-viewport'),
                    transport: vis('rv-transport'), bar: vis('rv-bar'), subbar: vis('rv-subbar'),
                    video: vis('rv-video'), frame: vis('rv-frame'), sublayer: vis('rv-sublayer'),
                    sbList: !!document.getElementById('sb-list'), mkList: !!document.getElementById('mk-list'),
                    undoBtn: !!document.getElementById('sb-undo'), generic: !!document.getElementById('rv-generic'),
                    gmVideo: !!document.getElementById('gm-video'),
                    pickDisplay: getComputedStyle(document.getElementById('btn-pick')).display,
                    tabOn: document.querySelector('.rv-tab.rv-on').dataset.tab,
                    selectHidden: document.getElementById('rv-source-select').hidden,
                    options: Array.from(document.getElementById('rv-source-select').options).map(o => o.textContent),
                    videoSrc: document.getElementById('rv-video').getAttribute('src'),
                    modeChip: document.getElementById('gm-mode-chip').textContent,
                    alignChip: document.getElementById('gm-align-chip').textContent,
                    idChip: document.getElementById('gm-identity-chip').textContent,
                  };
                }""")
                self.assertEqual(mount["left"]["display"], "flex")
                self.assertEqual(mount["right"]["display"], "flex")
                self.assertGreater(mount["left"]["w"], 400)
                self.assertGreater(mount["viewport"]["h"], 300)
                self.assertGreater(mount["transport"]["h"], 40)
                self.assertGreater(mount["bar"]["h"], 10)
                self.assertGreater(mount["subbar"]["h"], 8)
                self.assertGreater(mount["sublayer"]["w"], 100)
                self.assertTrue(mount["sbList"] and mount["mkList"] and mount["undoBtn"])
                self.assertFalse(mount["generic"], "rv-generic 简易壳必须已废除")
                self.assertFalse(mount["gmVideo"], "gm-video 简易壳必须已废除")
                self.assertFalse(mount["video"]["hidden"])
                self.assertTrue(mount["frame"]["hidden"])
                self.assertNotEqual(mount["video"]["display"], "none")
                self.assertEqual(mount["pickDisplay"], "none", "纯视频源下 DOM 元素拾取按钮必须隐藏")
                self.assertEqual(mount["tabOn"], "tab-sub")
                self.assertFalse(mount["selectHidden"])
                joined = " | ".join(mount["options"])
                for name in ("A.mp4", "B.mp4", "VFR.mp4"):
                    self.assertIn(name, joined)
                self.assertTrue(mount["videoSrc"].endswith("/export/B.mp4"))
                self.assertIn("视频", mount["modeChip"])
                self.assertIn("B.mp4", mount["alignChip"])
                self.assertIn("25fps", mount["alignChip"])
                self.assertIn("proj_0a1b2c3d4e5f", mount["idChip"])
                self.assertIn("rev 5", mount["idChip"])
                self.assertIn(b_id, mount["idChip"])

                # ── SRT 导入 → #rv-sublayer 实时显示 → 新建 → 编辑 Ctrl+Z 撤销 ──
                srt = tmp / "r3_subs.srt"
                srt.write_text("1\n00:00:00,300 --> 00:00:01,200\nHello R3 Subtitle\n\n"
                               "2\n00:00:01,500 --> 00:00:02,200\n第二句字幕\n", encoding="utf-8")
                page.set_input_files("#sb-filein", str(srt))
                page.wait_for_function("() => window.__rv && __rv.subs.lines.length === 2 && "
                                       "__rv.subs.cur.indexOf('local:') === 0", timeout=8000)
                page.evaluate("async () => { await __RV_MODES__.seekTo(0.5, {exact: true}); }")
                page.wait_for_timeout(180)
                over = page.evaluate("""() => ({txt: document.getElementById('rv-sublayer').innerText,
                  line: !!document.querySelector('#rv-sublayer .sb-line'),
                  z: getComputedStyle(document.getElementById('rv-sublayer')).zIndex,
                  vz: getComputedStyle(document.getElementById('rv-video')).zIndex})""")
                self.assertIn("Hello R3 Subtitle", over["txt"])
                self.assertTrue(over["line"])
                self.assertGreater(int(over["z"]), int(over["vz"]))
                page.click("#sb-new")
                page.wait_for_function("() => __rv.subs.lines.length === 3", timeout=5000)
                new_line = page.evaluate("() => __rv.subs.lines.map(l => [l.t, l.s]).filter(x => x[1] === '新字幕')[0]")
                self.assertIsNotNone(new_line)
                self.assertAlmostEqual(new_line[0], 0.5, places=2)
                page.evaluate("async () => { await __RV_MODES__.seekTo(1.25, {exact: true}); }")
                page.wait_for_timeout(150)
                self.assertIn("新字幕", page.evaluate("() => document.getElementById('rv-sublayer').innerText"))

                page.locator("#sb-list .rn").first.click()
                page.wait_for_timeout(120)
                page.keyboard.press("End")
                page.keyboard.type(" X")
                page.wait_for_timeout(150)
                self.assertEqual(page.evaluate("() => __rv.subs.lines[0].s"), "Hello R3 Subtitle X")
                page.keyboard.press("Control+z")
                page.wait_for_timeout(200)
                self.assertEqual(page.evaluate("() => __rv.subs.lines[0].s"), "Hello R3 Subtitle",
                                 "Ctrl+Z 必须撤销字幕文本编辑")

                # ── 保存 → 落盘含 bindings → 重开持久 ──
                page.click("#sb-save")
                page.wait_for_function("() => document.getElementById('sb-dirty').textContent.indexOf('已保存') >= 0",
                                       timeout=8000)
                page.wait_for_timeout(350)
                subs_json = json.loads((tmp / "review/字幕轨.json").read_text(encoding="utf-8"))
                self.assertEqual(subs_json["bindings"]["project_id"], "proj_0a1b2c3d4e5f")
                self.assertEqual(subs_json["bindings"]["media_id"], b_id)
                self.assertEqual(subs_json["bindings"]["revision"], 5)
                self.assertEqual(subs_json["media_id"], b_id)
                self.assertEqual(len(subs_json["lines"]), 3)
                self.assertEqual(subs_json["lines"][0]["s"], "Hello R3 Subtitle")
                exported = list((tmp / "review/字幕导出").glob("*.srt"))
                self.assertTrue(exported, "保存字幕必须写出 SRT")
                self.assertIn("Hello R3 Subtitle", exported[0].read_text(encoding="utf-8"))

                page.reload(wait_until="load")
                wait_workbench(page, "video", b_id)
                page.wait_for_function("() => window.__rv && __rv.subs.lines.length === 3", timeout=8000)
                page.wait_for_timeout(200)
                reopened = page.evaluate("() => ({lines: __rv.subs.lines.map(l => [l.t, l.e, l.s]), "
                                         "rows: document.querySelectorAll('#sb-list .rv-item').length, "
                                         "sel: __RV_MODES__.state.selectedMediaId})")
                self.assertEqual(reopened["sel"], b_id)
                self.assertEqual(reopened["rows"], 3)
                self.assertEqual(reopened["lines"][0][2], "Hello R3 Subtitle")
                page.evaluate("async () => { await __RV_MODES__.seekTo(0.5, {exact: true}); }")
                page.wait_for_timeout(150)
                self.assertIn("Hello R3 Subtitle", page.evaluate("() => document.getElementById('rv-sublayer').innerText"))
                self.assertEqual(errors, [])
                self.assertEqual(bad, [])
                browser.close()

    def test_video_vfr_pts_frame_step_and_keyboard(self):
        from playwright.sync_api import sync_playwright
        tmp = self._new_root()
        with review_server(tmp) as (base, _port):
            meta, _ = get_json(base + "/review_server.py?action=meta")
            media = {m["name"]: m for m in meta["media"]}
            vfr = media["VFR.mp4"]
            self.assertTrue(vfr["vfr"])
            self.assertGreaterEqual(len(vfr["frame_times"]), 25)
            self.assertAlmostEqual(vfr["fps"], 18.02, delta=0.3)
            vfr_id, b_id = vfr["media_id"], media["B.mp4"]["media_id"]
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=chromium_path())
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors, bad = attach_guards(page)
                page.goto(f"{base}/__rv/review.html?media_id={vfr_id}", wait_until="load")
                wait_workbench(page, "video", vfr_id)
                res = page.evaluate("""async () => {
                  await __RV_MODES__.seekTo(0.36, {exact: true});
                  const t0 = __RV_MODES__.state.t;
                  await __RV_MODES__.stepFrame(1); const t1 = __RV_MODES__.state.t;
                  await __RV_MODES__.stepFrame(1); const t2 = __RV_MODES__.state.t;
                  await __RV_MODES__.stepFrame(1); const t3 = __RV_MODES__.state.t;
                  return {t0, t1, t2, t3, fps: __RV_MODES__.state.fps,
                          finfo: document.getElementById('t-frame').textContent,
                          align: document.getElementById('gm-align-chip').textContent,
                          videoT: document.getElementById('rv-video').currentTime};
                }""")
                self.assertAlmostEqual(res["t0"], 0.36, places=3)
                self.assertAlmostEqual(res["t1"], 0.40, places=3)
                self.assertAlmostEqual(res["t2"], 0.48, places=3)
                self.assertAlmostEqual(res["t3"], 0.56, places=3)
                self.assertIn("VFR(PTS)", res["finfo"])
                self.assertIn("VFR", res["align"])
                self.assertAlmostEqual(res["fps"], 18.0, delta=0.5)
                # 键盘 Ctrl+→ 同样按 PTS 步进（0.56 → 0.64）
                page.keyboard.press("Control+ArrowRight")
                page.wait_for_function("() => __RV_MODES__.state.t > 0.6", timeout=5000)
                self.assertAlmostEqual(page.evaluate("() => __RV_MODES__.state.t"), 0.64, places=3)

                # 25fps CFR：按钮逐帧 0.24 → 0.28 → 0.24
                page.select_option("#rv-source-select", "video|" + b_id)
                wait_workbench(page, "video", b_id)
                page.evaluate("async () => { await __RV_MODES__.seekTo(0.24, {exact: true}); }")
                page.click("#btn-next")
                page.wait_for_timeout(160)
                self.assertAlmostEqual(page.evaluate("() => __RV_MODES__.state.t"), 0.28, places=3)
                self.assertIn("25fps", page.inner_text("#t-frame"))
                page.click("#btn-prev")
                page.wait_for_timeout(160)
                self.assertAlmostEqual(page.evaluate("() => __RV_MODES__.state.t"), 0.24, places=3)
                self.assertEqual(errors, [])
                self.assertEqual(bad, [])
                browser.close()

    def test_video_comments_binding_and_ab_trim_outputs_b(self):
        from playwright.sync_api import sync_playwright
        tmp = self._new_root()
        with review_server(tmp) as (base, _port):
            meta, _ = get_json(base + "/review_server.py?action=meta")
            media = {m["name"]: m for m in meta["media"]}
            a_id, b_id = media["A.mp4"]["media_id"], media["B.mp4"]["media_id"]
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=chromium_path())
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors, bad = attach_guards(page)
                page.goto(f"{base}/__rv/review.html?media_id={b_id}", wait_until="load")
                wait_workbench(page, "video", b_id)
                page.click('[data-tab="tab-marks"]')
                page.evaluate("async () => { await __RV_MODES__.seekTo(1.0, {exact: true}); }")
                page.click("#mk-point")
                page.wait_for_function("() => document.getElementById('mk-file').textContent.indexOf('已存 1 条') >= 0", timeout=8000)
                page.evaluate("async () => { await __RV_MODES__.seekTo(1.4, {exact: true}); }")
                page.click("#mk-range")
                page.evaluate("async () => { await __RV_MODES__.seekTo(2.0, {exact: true}); }")
                page.click("#mk-range")
                page.wait_for_function("() => document.getElementById('mk-file').textContent.indexOf('已存 2 条') >= 0", timeout=8000)
                page.fill("#gm-note-input", "建议调整这一段的字幕位置")
                page.click("#gm-note-add")
                page.wait_for_function("() => document.getElementById('mk-file').textContent.indexOf('已存 3 条') >= 0", timeout=8000)
                doc = json.loads((tmp / "review/审片意见.json").read_text(encoding="utf-8"))
                self.assertEqual(doc["bindings"], {"project_id": "proj_0a1b2c3d4e5f", "media_id": b_id,
                                                   "revision": 5, "source": "video"})
                notes = doc["notes"]
                self.assertEqual(len(notes), 3)
                for n in notes:
                    self.assertEqual(n["project_id"], "proj_0a1b2c3d4e5f")
                    self.assertEqual(n["revision"], 5)
                    self.assertEqual(n["media_id"], b_id)
                ranges = [n for n in notes if n["t1"] > n["t0"] + 0.05]
                self.assertTrue(ranges)
                self.assertAlmostEqual(ranges[0]["t0"], 1.4, places=2)
                self.assertAlmostEqual(ranges[0]["t1"], 2.0, places=2)
                self.assertTrue(any("建议调整" in n["note"] for n in notes))

                # 切到 A：新意见绑定跟随当前选中媒体 A
                page.select_option("#rv-source-select", "video|" + a_id)
                wait_workbench(page, "video", a_id)
                page.wait_for_timeout(150)
                page.evaluate("async () => { await __RV_MODES__.seekTo(0.5, {exact: true}); }")
                page.click("#mk-point")
                page.wait_for_function("() => document.getElementById('mk-file').textContent.indexOf('已存 4 条') >= 0", timeout=8000)
                doc2 = json.loads((tmp / "review/审片意见.json").read_text(encoding="utf-8"))
                self.assertEqual(doc2["bindings"]["media_id"], a_id)
                self.assertEqual(doc2["notes"][-1]["media_id"], a_id)

                # 切回 B → FFmpeg trim 严格输出 B 片
                page.select_option("#rv-source-select", "video|" + b_id)
                wait_workbench(page, "video", b_id)
                page.wait_for_timeout(200)
                page.click('[data-tab="tab-tools"]')
                render_bodies = []
                page.on("request", lambda r: render_bodies.append(r.post_data)
                        if r.method == "POST" and "action=render" in r.url else None)
                page.fill("#gm-clip-t0", "0.2")
                page.fill("#gm-clip-t1", "0.8")
                page.click("#gm-clip-run")
                page.wait_for_function("() => window.__RV_MODES__.state.lastClip && "
                                       "__RV_MODES__.state.lastClip.state === 'done'", timeout=45000)
                clip = page.evaluate("() => __RV_MODES__.state.lastClip")
                self.assertEqual(clip["media_id"], b_id)
                self.assertTrue(render_bodies)
                body = json.loads(render_bodies[-1])
                self.assertEqual(body["media_id"], b_id)
                self.assertEqual(body["kind"], "trim_current_video")
                self.assertEqual(body["project_id"], "proj_0a1b2c3d4e5f")
                self.assertEqual(body["revision"], 5)
                out_file = tmp / clip["out"]
                self.assertTrue(out_file.is_file())
                self.assertIn(b_id[4:], clip["out"])
                status_txt = page.inner_text("#gm-clip-status")
                self.assertIn("FFmpeg trim", status_txt)
                self.assertIn(b_id, status_txt)
                pinfo = ffprobe_json(out_file)
                self.assertLess(abs(float(pinfo["format"]["duration"]) - 0.6), 0.25)
                streams = pinfo.get("streams", [])
                vstreams = [s for s in streams if s.get("codec_type") == "video"]
                self.assertTrue(vstreams)
                self.assertEqual(int(vstreams[0]["width"]), 320)
                self.assertEqual(int(vstreams[0]["height"]), 180)
                self.assertTrue(any(s.get("codec_type") == "audio" for s in streams))
                if Image is not None:
                    dur = float(pinfo["format"]["duration"])
                    rgb_first = frame_mean_rgb(self.ff, out_file, 0.0, tmp / "_trim_first.png")
                    rgb_last = frame_mean_rgb(self.ff, out_file, max(0.0, dur - 0.08), tmp / "_trim_last.png")
                    for rgb in (rgb_first, rgb_last):
                        self.assertGreater(rgb[0], 130, f"expected orange B clip, got {rgb}")
                        self.assertGreater(rgb[0], rgb[2] + 50, f"expected orange B clip, got {rgb}")
                        self.assertGreater(rgb[1], 40, rgb)
                        self.assertLess(rgb[2], 110, rgb)
                self.assertEqual(errors, [])
                self.assertEqual(bad, [])
                browser.close()

    def test_original_timeline_zoom_shortcuts_and_fullscreen(self):
        from playwright.sync_api import sync_playwright
        tmp = self._new_root()
        with review_server(tmp) as (base, _port):
            meta, _ = get_json(base + "/review_server.py?action=meta")
            b_id = {m["name"]: m for m in meta["media"]}["B.mp4"]["media_id"]
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=chromium_path())
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors, bad = attach_guards(page)
                page.goto(f"{base}/__rv/review.html?media_id={b_id}", wait_until="load")
                wait_workbench(page, "video", b_id)
                page.wait_for_timeout(200)
                # 可缩放/平移时间轴（原 VIEW / Zoom / Pan 逻辑）
                self.assertEqual(page.inner_text("#rv-zoom-v").strip(), "全片")
                page.click("#zm-in")
                page.wait_for_timeout(150)
                self.assertNotEqual(page.inner_text("#rv-zoom-v").strip(), "全片")
                thumb = page.evaluate("""() => ({w: document.getElementById('rv-pan-thumb').getBoundingClientRect().width,
                  bw: document.getElementById('rv-pan').getBoundingClientRect().width})""")
                self.assertLess(thumb["w"], thumb["bw"] - 20)
                page.click("#zm-fit")
                page.wait_for_timeout(150)
                self.assertEqual(page.inner_text("#rv-zoom-v").strip(), "全片")
                # 全套快捷键：/ 打开帮助弹层，Esc 关闭
                self.assertTrue(page.evaluate("() => document.getElementById('rv-help').hidden"))
                page.keyboard.press("/")
                page.wait_for_timeout(120)
                self.assertFalse(page.evaluate("() => document.getElementById('rv-help').hidden"))
                page.keyboard.press("Escape")
                page.wait_for_timeout(120)
                self.assertTrue(page.evaluate("() => document.getElementById('rv-help').hidden"))
                # 字幕轨开关快捷键 B：折叠为精悍一行 / 展开
                page.keyboard.press("b")
                page.wait_for_timeout(120)
                st = page.evaluate("""() => ({txt: document.getElementById('sb-toggle').textContent,
                  offs: document.getElementById('rv-subbar').classList.contains('rv-offs')})""")
                self.assertEqual(st["txt"], "开启字幕")
                self.assertTrue(st["offs"])
                page.keyboard.press("b")
                page.wait_for_timeout(120)
                self.assertEqual(page.inner_text("#sb-toggle"), "关闭字幕")
                # 仅画面全屏（原 toggleFull）
                page.click("#btn-full")
                page.wait_for_timeout(350)
                fs = page.evaluate("""() => ({id: document.fullscreenElement && document.fullscreenElement.id,
                  fsClass: document.getElementById('rv-viewport').classList.contains('rv-fs')})""")
                self.assertEqual(fs["id"], "rv-viewport", f"fullscreen failed: {fs}")
                self.assertTrue(fs["fsClass"])
                page.evaluate("() => document.exitFullscreen && document.fullscreenElement && document.exitFullscreen()")
                page.wait_for_timeout(250)
                self.assertEqual(errors, [])
                self.assertEqual(bad, [])
                browser.close()


class TestR3HtmlSeekWorkbench(unittest.TestCase):
    def test_generic_seek_html_runs_on_full_workbench(self):
        if not (SCENE_SAMPLE / "src/index.html").is_file():
            self.skipTest("docs/samples/v22/scene missing")
        from playwright.sync_api import sync_playwright
        work = Path(tempfile.mkdtemp(prefix="r3_scene_work_"))
        self.addCleanup(shutil.rmtree, work, True)
        with review_server(SCENE_SAMPLE, work=work) as (base, _port):
            meta, _ = get_json(base + "/review_server.py?action=meta")
            pid = meta["project"]["project_id"]
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=chromium_path())
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors, bad = attach_guards(page)
                page.goto(base + "/__rv/review.html", wait_until="load")
                wait_workbench(page, "html")
                page.wait_for_timeout(300)
                st = page.evaluate("""() => {
                  const vis = id => { const e = document.getElementById(id); const r = e.getBoundingClientRect();
                    const cs = getComputedStyle(e); return {w:r.width, h:r.height, display:cs.display, hidden:e.hidden}; };
                  const f = document.getElementById('rv-frame');
                  return {
                    mode: __RV_MODES__.state.mode, html: __RV_MODES__.state.html,
                    left: vis('rv-left'), right: vis('rv-right'), viewport: vis('rv-viewport'),
                    frame: vis('rv-frame'), video: vis('rv-video'),
                    frameStyle: f.getAttribute('style') || '',
                    scaler: {w: document.getElementById('rv-scaler').style.width,
                             h: document.getElementById('rv-scaler').style.height},
                    sbList: !!document.getElementById('sb-list'), mkList: !!document.getElementById('mk-list'),
                    pickDisplay: getComputedStyle(document.getElementById('btn-pick')).display,
                    tabOn: document.querySelector('.rv-tab.rv-on').dataset.tab,
                    modeChip: document.getElementById('gm-mode-chip').textContent,
                    alignChip: document.getElementById('gm-align-chip').textContent,
                    idChip: document.getElementById('gm-identity-chip').textContent,
                  };
                }""")
                self.assertEqual(st["mode"], "animation")
                self.assertTrue(st["html"]["verified"])
                self.assertIn(st["html"]["kind"], ("__ab.seek", "SEEK", "seek"))
                self.assertEqual(st["left"]["display"], "flex")
                self.assertEqual(st["right"]["display"], "flex")
                self.assertFalse(st["frame"]["hidden"])
                self.assertTrue(st["video"]["hidden"])
                self.assertIn("scale(3)", st["frameStyle"])
                self.assertEqual(st["scaler"]["w"], "1920px")
                self.assertEqual(st["scaler"]["h"], "1080px")
                self.assertTrue(st["sbList"] and st["mkList"])
                self.assertEqual(st["pickDisplay"], "none")
                self.assertEqual(st["tabOn"], "tab-sub")
                self.assertIn("动效", st["modeChip"])
                self.assertIn("HTML", st["alignChip"])
                self.assertIn("html:", st["idChip"])

                # 逐帧 + iframe 内 __ab.seek 实际时间
                r = page.evaluate("""async () => {
                  await __RV_MODES__.seekTo(1.0, {exact: true});
                  const t0 = __RV_MODES__.state.t;
                  await __RV_MODES__.stepFrame(1); const t1 = __RV_MODES__.state.t;
                  await __RV_MODES__.stepFrame(1); const t2 = __RV_MODES__.state.t;
                  return {t0, t1, t2, finfo: document.getElementById('t-frame').textContent};
                }""")
                self.assertAlmostEqual(r["t0"], 1.0, places=3)
                self.assertAlmostEqual(r["t1"], 1.0 + 1 / 15, places=3)
                self.assertAlmostEqual(r["t2"], 1.0 + 2 / 15, places=3)
                self.assertIn("15fps", r["finfo"])
                frame = find_frame(page, "src/index.html")
                self.assertAlmostEqual(frame.evaluate("() => window.__ab ? window.__ab.t : -1"), 1.0 + 2 / 15, places=2)

                # 字幕：新建 + 编辑 + 实时叠加在 iframe 之上 + 保存绑定 html 源
                page.click("#sb-new")
                page.wait_for_function("() => window.__rv && __rv.subs.lines.length === 1", timeout=5000)
                page.locator("#sb-list .rn").first.click()
                page.wait_for_timeout(100)
                page.keyboard.press("Control+a")
                page.keyboard.type("片头字幕")
                page.wait_for_timeout(150)
                self.assertIn("片头字幕", page.evaluate("() => document.getElementById('rv-sublayer').innerText"))
                zs = page.evaluate("""() => ({s: parseInt(getComputedStyle(document.getElementById('rv-sublayer')).zIndex, 10),
                  f: parseInt(getComputedStyle(document.getElementById('rv-frame')).zIndex, 10)})""")
                self.assertGreater(zs["s"], zs["f"])
                page.click("#sb-save")
                page.wait_for_function("() => document.getElementById('sb-dirty').textContent.indexOf('已保存') >= 0",
                                       timeout=8000)
                page.wait_for_timeout(300)
                subs_json = json.loads((work / "字幕轨.json").read_text(encoding="utf-8"))
                self.assertEqual(subs_json["bindings"]["project_id"], pid)
                self.assertEqual(subs_json["bindings"]["media_id"], "html:src/index.html")
                self.assertEqual(subs_json["bindings"]["source"], "html")
                self.assertIn("片头字幕", json.dumps(subs_json["lines"], ensure_ascii=False))

                # 意见：点 + 区间，绑定 html 源
                page.click('[data-tab="tab-marks"]')
                page.evaluate("async () => { await __RV_MODES__.seekTo(1.0, {exact: true}); }")
                page.click("#mk-point")
                page.wait_for_function("() => document.getElementById('mk-file').textContent.indexOf('已存 1 条') >= 0", timeout=8000)
                page.evaluate("async () => { await __RV_MODES__.seekTo(1.2, {exact: true}); }")
                page.click("#mk-range")
                page.evaluate("async () => { await __RV_MODES__.seekTo(1.5, {exact: true}); }")
                page.click("#mk-range")
                page.wait_for_function("() => document.getElementById('mk-file').textContent.indexOf('已存 2 条') >= 0", timeout=8000)
                ndoc = json.loads((work / "审片意见.json").read_text(encoding="utf-8"))
                self.assertEqual(ndoc["bindings"]["project_id"], pid)
                self.assertEqual(ndoc["bindings"]["media_id"], "html:src/index.html")
                self.assertEqual(ndoc["bindings"]["source"], "html")
                self.assertEqual(len(ndoc["notes"]), 2)
                for n in ndoc["notes"]:
                    self.assertEqual(n["media_id"], "html:src/index.html")
                    self.assertEqual(n["source"], "html")
                self.assertTrue(any(n["t1"] > n["t0"] + 0.05 for n in ndoc["notes"]))

                # 非视频源裁切被拒绝
                res = page.evaluate("async () => await __RV_MODES__.trimCurrent(0, 1)")
                self.assertFalse(res.get("ok"))
                self.assertEqual(res.get("error"), "NOT_VIDEO_SOURCE")
                self.assertIn("当前源不是视频", page.inner_text("#gm-clip-status"))

                # 主题按钮：不重载、保留时间与草稿
                page.fill("#gm-note-input", "草稿R3")
                t_before = page.evaluate("() => __RV_MODES__.state.t")
                page.click("#gm-theme-btn")
                page.wait_for_timeout(200)
                th = page.evaluate("() => ({theme: document.documentElement.getAttribute('data-theme'), "
                                   "t: __RV_MODES__.state.t, draft: document.getElementById('gm-note-input').value})")
                self.assertEqual(th["theme"], "light")
                self.assertAlmostEqual(th["t"], t_before, places=3)
                self.assertEqual(th["draft"], "草稿R3")
                self.assertEqual(errors, [])
                self.assertEqual(bad, [])
                browser.close()


class TestR3StaticEmptyState(unittest.TestCase):
    def test_static_zero_404_and_friendly_empty_state(self):
        from playwright.sync_api import sync_playwright
        tmp = Path(tempfile.mkdtemp(prefix="r3_static_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "src").mkdir()
        (tmp / "src/index.html").write_text("<!doctype html><html><body><h1>Poster</h1></body></html>", encoding="utf-8")
        (tmp / "project.json").write_text('{"project_id":"proj_bbbbbbbbbbbb","revision":1,"name":"Static"}', encoding="utf-8")
        with review_server(tmp) as (base, _port):
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=chromium_path())
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors, bad = attach_guards(page)
                urls = []
                page.on("request", lambda r: urls.append(r.url))
                page.goto(base + "/__rv/review.html", wait_until="load")
                page.wait_for_selector('#rv-mode[data-kind="static"]', timeout=15000)
                page.wait_for_timeout(500)
                self.assertEqual(bad, [])
                self.assertEqual(errors, [])
                txt = page.inner_text("#rv-mode")
                self.assertIn("当前项目只有平面作品", txt)
                self.assertIn("零 404", txt)
                for bad_part in ("film.css", "engine.js", "data.js", "review.js", "review_adapter.js"):
                    self.assertFalse(any(bad_part in u for u in urls),
                                     f"static page must not request {bad_part}: {urls}")
                state = page.evaluate("""() => ({rv: !!window.__rv, src: !!window.__RV_SRC__,
                  left: getComputedStyle(document.getElementById('rv-left')).display,
                  right: getComputedStyle(document.getElementById('rv-right')).display,
                  cls: document.body.className})""")
                self.assertFalse(state["rv"])
                self.assertFalse(state["src"])
                self.assertEqual(state["left"], "none")
                self.assertEqual(state["right"], "none")
                self.assertNotIn("rv-workbench-mode", state["cls"])
                browser.close()


class TestR3BloomRealMp4(unittest.TestCase):
    def test_bloom_real_mp4_mixed_station_switches_to_vertical_video(self):
        bloom = BLOOM_PROJECT / "export" / "bloom.mp4"
        if not bloom.is_file():
            self.skipTest("bloom.mp4 showcase missing")
        from playwright.sync_api import sync_playwright
        work = Path(tempfile.mkdtemp(prefix="r3_bloom_work_"))
        self.addCleanup(shutil.rmtree, work, True)
        with review_server(BLOOM_PROJECT, work=work) as (base, _port):
            meta, _ = get_json(base + "/review_server.py?action=meta")
            media = {m["name"]: m for m in meta["media"]}
            m = media["bloom.mp4"]
            self.assertEqual((m["width"], m["height"]), (720, 960))
            self.assertAlmostEqual(m["fps"], 24.0, delta=0.1)
            self.assertTrue(m["frame_times"])
            self.assertEqual(meta["mode"], "mixed")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=chromium_path())
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors, bad = attach_guards(page)
                page.goto(f"{base}/__rv/review.html?media_id={m['media_id']}", wait_until="load")
                wait_workbench(page, "html")
                page.wait_for_timeout(300)
                init_src = page.evaluate("() => ({kind: __RV_SRC__.kind(), opts: Array.from(document.getElementById('rv-source-select').options).map(o => o.value)})")
                self.assertEqual(init_src["kind"], "html")
                self.assertTrue(any(v.startswith("video|") for v in init_src["opts"]))
                # 混合源通过右侧紧凑选择器切到 bloom.mp4
                page.select_option("#rv-source-select", "video|" + m["media_id"])
                wait_workbench(page, "video", m["media_id"])
                page.wait_for_timeout(250)
                info = page.evaluate("""() => ({scaler: document.getElementById('rv-scaler').style.cssText,
                  src: document.getElementById('rv-video').getAttribute('src'),
                  align: document.getElementById('gm-align-chip').textContent,
                  idc: document.getElementById('gm-identity-chip').textContent,
                  left: getComputedStyle(document.getElementById('rv-left')).display,
                  right: getComputedStyle(document.getElementById('rv-right')).display,
                  vh: document.getElementById('rv-video').getBoundingClientRect().height,
                  vw: document.getElementById('rv-video').getBoundingClientRect().width,
                  vp: document.getElementById('rv-viewport').getBoundingClientRect().height,
                  sb: !!document.getElementById('sb-list')})""")
                self.assertIn("width: 810px", info["scaler"])
                self.assertIn("height: 1080px", info["scaler"])
                self.assertTrue(info["src"].endswith("/export/bloom.mp4"))
                self.assertIn("bloom.mp4", info["align"])
                self.assertIn("24fps", info["align"])
                self.assertIn(m["media_id"], info["idc"])
                self.assertIn("proj_231000000005", info["idc"])
                self.assertEqual(info["left"], "flex")
                self.assertEqual(info["right"], "flex")
                self.assertTrue(info["sb"])
                self.assertAlmostEqual(info["vh"], info["vp"], delta=1.5)
                self.assertLess(abs(info["vw"] / info["vh"] - 0.75), 0.01)
                r = page.evaluate("""async () => {
                  await __RV_MODES__.seekTo(0.5, {exact: true});
                  const a = __RV_MODES__.state.t;
                  await __RV_MODES__.stepFrame(1); const b = __RV_MODES__.state.t;
                  return {a, b, finfo: document.getElementById('t-frame').textContent};
                }""")
                self.assertAlmostEqual(r["a"], 0.5, places=3)
                self.assertAlmostEqual(r["b"], 13 / 24, places=3)
                self.assertIn("24fps", r["finfo"])
                page.click("#sb-new")
                page.wait_for_function("() => window.__rv && __rv.subs.lines.length === 1", timeout=5000)
                page.wait_for_timeout(150)
                ov = page.evaluate("""() => ({txt: document.getElementById('rv-sublayer').innerText,
                  sl: document.querySelector('#rv-sublayer .sb-line').getBoundingClientRect(),
                  vp: document.getElementById('rv-viewport').getBoundingClientRect()})""")
                self.assertIn("新字幕", ov["txt"])
                self.assertGreater(ov["sl"]["bottom"], ov["vp"]["top"])
                self.assertLessEqual(ov["sl"]["bottom"], ov["vp"]["bottom"] + 1)
                self.assertEqual(errors, [])
                self.assertEqual(bad, [])
                browser.close()

PARENT_PAGE = """<!doctype html><html><head><meta charset="utf-8"><link rel="icon" href="data:,">
<style>html,body{margin:0;height:100%;overflow:hidden}iframe{display:block;width:100vw;height:100vh;border:0}</style>
</head><body>
<iframe id="f" src="/__rv/review.html?embed=1&project=__PROJECT_ID__&theme=dark" referrerpolicy="origin"></iframe>
<script>
window.__msgs = [];
window.addEventListener('message', function (e) {
  if (e.data && typeof e.data === 'object' && e.data.type) window.__msgs.push(e.data);
});
window.sendTheme = function (theme, seq) {
  var w = document.getElementById('f').contentWindow;
  w.postMessage({type: 'studio:setTheme', theme: theme, request_seq: seq}, location.origin);
};
window.forge = function (theme, seq) {
  var f = document.getElementById('f');
  f.contentWindow.dispatchEvent(new MessageEvent('message', {
    data: {type: 'studio:setTheme', theme: theme, request_seq: seq},
    origin: 'http://evil.example', source: window
  }));
};
</script></body></html>"""


class TestR3EmbedCompactAndTheme(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ff = ffmpeg_info()
        if not ff.get("available") or not ff.get("path"):
            raise unittest.SkipTest("ffmpeg unavailable")
        cls.ff = ff["path"]
        cls.fixture = Path(tempfile.mkdtemp(prefix="r3_embed_fixture_"))
        make_media_fixture(cls.fixture, cls.ff)
        (cls.fixture / "parent.html").write_text(PARENT_PAGE.replace("__PROJECT_ID__", "proj_0a1b2c3d4e5f"), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.fixture, ignore_errors=True)

    def test_embed_1440x900_compact_height_theme_no_reload(self):
        from playwright.sync_api import sync_playwright
        tmp = Path(tempfile.mkdtemp(prefix="r3_embed_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        shutil.copytree(self.fixture, tmp, dirs_exist_ok=True)
        with review_server(tmp) as (base, _port):
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=chromium_path())
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors, bad = attach_guards(page)
                page.goto(base + "/parent.html", wait_until="load")
                fr = find_frame(page, "review.html?embed=1")
                fr.wait_for_function(
                    "() => window.__RV_MODES__ && window.__RV_MODES__.state.ready && window.__rv && "
                    "window.__RV_SRC__ && window.__RV_SRC__.kind() === 'video' && "
                    "document.getElementById('rv-video').readyState >= 1", timeout=25000)
                fr.wait_for_timeout(300)
                m = fr.evaluate("""() => {
                  const r = id => { const e = document.getElementById(id); const b = e.getBoundingClientRect();
                    const cs = getComputedStyle(e); return {h:b.height, w:b.width, top:b.top, bottom:b.bottom,
                    display:cs.display, hidden:e.hidden}; };
                  return {
                    topbar: getComputedStyle(document.getElementById('rv-topbar')).display,
                    viewport: r('rv-viewport'), transport: r('rv-transport'),
                    trow: document.querySelector('.rv-trow').getBoundingClientRect().height,
                    bar: r('rv-bar'), subbar: r('rv-subbar'), pan: r('rv-pan'),
                    left: r('rv-left'), right: r('rv-right'), winH: window.innerHeight, winW: window.innerWidth,
                    transChildren: Array.from(document.getElementById('rv-transport').children).map(e => e.id || e.className),
                    sbList: !!document.getElementById('sb-list'), mkList: !!document.getElementById('mk-list'),
                    sublayer: !!document.getElementById('rv-sublayer'), undo: !!document.getElementById('sb-undo'),
                    infobar: !!document.querySelector('.gm-infobar'), srcbar: !!document.querySelector('.gm-source-bar'),
                    themeBtn: getComputedStyle(document.getElementById('gm-theme-btn')).display,
                    theme: document.documentElement.getAttribute('data-theme'),
                    bodyCls: document.body.className,
                    rightHead: !!document.getElementById('rv-right-head'),
                    sourceSel: document.getElementById('rv-source-select').hidden,
                  };
                }""")
                self.assertEqual(m["topbar"], "none", "embed 必须隐藏 #rv-topbar 大标题行")
                self.assertEqual((m["winW"], m["winH"]), (1440, 900))
                ratio = m["viewport"]["h"] / m["winH"]
                self.assertGreaterEqual(ratio, 0.70, f"#rv-viewport height ratio {ratio:.3f} < 0.70")
                self.assertLessEqual(m["trow"], 36.5, "播放控制一行高度必须 ≤36px")
                self.assertLessEqual(m["transport"]["h"], 130)
                self.assertLessEqual(m["transport"]["bottom"], 900.5)
                self.assertGreater(m["viewport"]["h"], 600)
                self.assertTrue(m["sbList"] and m["mkList"] and m["sublayer"] and m["undo"])
                self.assertFalse(m["infobar"])
                self.assertFalse(m["srcbar"])
                self.assertEqual(m["themeBtn"], "none")
                self.assertTrue(m["rightHead"])
                self.assertEqual(m["left"]["display"], "flex")
                self.assertEqual(m["right"]["display"], "flex")
                self.assertEqual(m["transChildren"], ["rv-trow", "rv-bar", "rv-subbar", "rv-pan"])

                # 主题前：写入不重载 marker、时间、意见草稿、字幕编辑草稿
                fr.evaluate("async () => { window.__noReloadMarker = 424242; "
                            "await __RV_MODES__.seekTo(1.25, {exact: true}); "
                            "document.getElementById('gm-note-input').value = '草稿-未提交'; }")
                fr.click('[data-tab="tab-sub"]')
                fr.click("#sb-new")
                fr.wait_for_timeout(150)
                fr.locator("#sb-list .rn").first.click()
                page.keyboard.press("End")
                page.keyboard.type("Z")
                fr.wait_for_timeout(150)
                before = fr.evaluate("() => ({t: __RV_MODES__.state.t, text: __rv.subs.lines[0].s, "
                                     "draft: document.getElementById('gm-note-input').value, "
                                     "marker: window.__noReloadMarker})")
                self.assertEqual(before["draft"], "草稿-未提交")
                self.assertEqual(before["marker"], 424242)
                self.assertEqual(before["text"], "新字幕Z")

                page.evaluate("() => window.sendTheme('light', 1)")
                fr.wait_for_function("() => document.documentElement.getAttribute('data-theme') === 'light'", timeout=5000)
                fr.wait_for_timeout(200)
                after = fr.evaluate("""() => ({theme: document.documentElement.getAttribute('data-theme'),
                  t: __RV_MODES__.state.t, text: __rv.subs.lines[0].s,
                  draft: document.getElementById('gm-note-input').value,
                  marker: window.__noReloadMarker, ready: window.__RV_MODES__.state.ready})""")
                self.assertEqual(after["theme"], "light")
                self.assertAlmostEqual(after["t"], before["t"], places=3)
                self.assertEqual(after["text"], before["text"], "主题切换不能丢正在编辑的字幕")
                self.assertEqual(after["draft"], before["draft"], "主题切换不能丢审片草稿")
                self.assertEqual(after["marker"], 424242, "主题切换不能重载 iframe")
                self.assertTrue(after["ready"])
                msgs = page.evaluate("() => (window.__msgs || []).filter(x => x.type === 'review:state' && x.request_seq === 1)")
                self.assertTrue(msgs)
                self.assertEqual(msgs[-1]["theme"], "light")

                # 陈旧 request_seq 与伪造 origin 必须被忽略
                page.evaluate("() => window.sendTheme('dark', 1)")
                fr.wait_for_timeout(200)
                page.evaluate("() => window.forge('dark', 99)")
                fr.wait_for_timeout(200)
                kept = fr.evaluate("() => ({theme: document.documentElement.getAttribute('data-theme'), "
                                   "t: __RV_MODES__.state.t, text: __rv.subs.lines[0].s, marker: window.__noReloadMarker})")
                self.assertEqual(kept["theme"], "light")
                self.assertEqual(kept["marker"], 424242)
                self.assertAlmostEqual(kept["t"], before["t"], places=3)
                self.assertEqual(kept["text"], before["text"])

                # 新 request_seq=2 生效为暗色，仍不丢状态
                page.evaluate("() => window.sendTheme('dark', 2)")
                fr.wait_for_function("() => document.documentElement.getAttribute('data-theme') === 'dark'", timeout=5000)
                fr.wait_for_timeout(150)
                dark = fr.evaluate("() => ({theme: document.documentElement.getAttribute('data-theme'), "
                                   "t: __RV_MODES__.state.t, text: __rv.subs.lines[0].s, "
                                   "draft: document.getElementById('gm-note-input').value, marker: window.__noReloadMarker})")
                self.assertEqual(dark["theme"], "dark")
                self.assertEqual(dark["marker"], 424242)
                self.assertAlmostEqual(dark["t"], before["t"], places=3)
                self.assertEqual(dark["text"], before["text"])
                self.assertEqual(dark["draft"], before["draft"])

                # 亮色主题完整面板对比度 / 字号检查
                page.evaluate("() => window.sendTheme('light', 3)")
                fr.wait_for_function("() => document.documentElement.getAttribute('data-theme') === 'light'", timeout=5000)
                fr.wait_for_timeout(200)
                contrast = fr.evaluate("""() => {
                  function parse(c){ const m = /rgba?\\(([^)]+)\\)/.exec(c); if (!m) return null;
                    const p = m[1].split(',').map(x => parseFloat(x));
                    return {r:p[0], g:p[1], b:p[2], a: p.length > 3 ? p[3] : 1}; }
                  function lum(c){ const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
                    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); }
                  function effBg(el){ let e = el; while (e) { const bg = parse(getComputedStyle(e).backgroundColor);
                    if (bg && bg.a > 0.5) return bg; e = e.parentElement; } return {r:255, g:255, b:255, a:1}; }
                  function ratio(el){ const cs = getComputedStyle(el); const fg = parse(cs.color); const bg = effBg(el);
                    if (!fg) return null; const L1 = lum(fg), L2 = lum(bg);
                    return {ratio: +(((Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05))).toFixed(2),
                            fs: parseFloat(cs.fontSize), bgLum: +lum(bg).toFixed(3)}; }
                  const sels = {item: '.rv-item .rn', tab: '.rv-tab.rv-on', info: '#sb-info', label: '.rv-row label',
                    subitem: '#sb-list .rn', rightHead: '#rv-right-head .rv-chip', clip: '#gm-clip-status',
                    input: '#gm-note-input', tabItem: '#mk-list .rv-item'};
                  const out = {};
                  for (const k in sels) { const el = document.querySelector(sels[k]); out[k] = el ? ratio(el) : null; }
                  return out;
                }""")
                for k, v in contrast.items():
                    if not v:
                        continue
                    self.assertGreaterEqual(v["ratio"], 4.5, f"light-theme contrast < 4.5 on {k}: {v}")
                for k in ("item", "subitem", "label", "info", "clip", "input", "tabItem"):
                    if contrast.get(k):
                        self.assertGreaterEqual(contrast[k]["fs"], 13.0, f"{k} font-size < 13px: {contrast[k]}")
                self.assertGreater(contrast["item"]["bgLum"], 0.7, "亮色主题右栏必须是亮底")
                self.assertEqual(errors, [])
                self.assertEqual(bad, [])
                browser.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
