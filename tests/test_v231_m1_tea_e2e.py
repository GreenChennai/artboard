#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Artboard V2.3.1 / M1-TEA 轻量自动化回归入口。

复用 M1-TEA 冻结模板（templates/case1_rev0 + case2_isolation_guard）在临时目录重放首套贯通链路：
  画廊识别 -> box 批注 -> scripts/patch.py apply 精准修图 -> quick_render 机检 -> reconcile/resolve
  -> /api/patch/apply +36px -> /api/patch/undo 线性 rev3 -> 微调 rev4 -> 重启 Studio 核验
  -> 3D 材质台 (laser_ticket / badge / acrylic_standee) -> Kiln K1 导出 PNG(2×)+PDF -> 托盘 /show-drag 交付
  -> 并发项目 B 隔离核对（逐字节）

定位: 默认读取 D:\\Github\\_v231_runs\\run-20261219-v231\\M1_TEA（可用 ARTBOARD_M1_TEA_ROOT 覆盖）；
模板或依赖不存在时自动 skip，不触碰 8890/8891/8892 与用户工作区。
运行: PYTHONDONTWRITEBYTECODE=1 python -B -X utf8 -m unittest discover -s tests -p 'test_v231_m1_tea_e2e.py' -v
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import io
import json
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
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
M1_ROOT = Path(os.environ.get("ARTBOARD_M1_TEA_ROOT", r"D:\Github\_v231_runs\run-20261219-v231\M1_TEA"))
TEMPLATES = M1_ROOT / "templates"
KILN = Path(r"D:\Github\Kiln\target\release\kiln-cli.exe")
FFMPEG_BIN = Path(r"D:\Github\SDKLib\ffmpeg\ffmpeg-9.0.2-essentials_build\bin")
TRAY_CANDIDATE = REPO / "tools" / "studio-tray" / "artboard-studio-tray-candidate.exe"
STUDIO_SERVER = REPO / "tools" / "studio" / "studio_server.py"
TICKET_REL = "export/case1_cherry_tea_ticket_2x.png"
BADGE_REL = "export/case1_cherry_tea_badge_2x.png"
STANDEE_REL = "export/case1_cherry_tea_standee_2x.png"
PDF_REL = "export/case1_cherry_tea_ticket.pdf"
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def _snapshot(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): _sha_file(p) for p in sorted(root.rglob("*")) if p.is_file()}


def _free_port() -> int:
    while True:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        if port > 1024 and port not in (8890, 8891, 8892):
            return port


def _http(method: str, url: str, payload=None, timeout=20.0):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, (json.loads(raw) if raw else None)
        except Exception:
            return exc.code, {"raw": raw}


def _http_bytes(url: str, timeout=20.0):
    try:
        with _OPENER.open(urllib.request.Request(url, method="GET"), timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def _cli_json(text: str):
    raw = (text or "").strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        pass
    for line in reversed(raw.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except Exception:
                continue
    return None


def _derive_artifact_id(pid: str, rel: str) -> str:
    return "art_" + hashlib.sha256(f"{pid}:{rel.replace(chr(92), '/').strip().lower()}".encode("utf-8")).hexdigest()[:12]


def _analyze(path_or_bytes) -> dict:
    from PIL import Image
    src = path_or_bytes if isinstance(path_or_bytes, Path) else io.BytesIO(path_or_bytes)
    im = Image.open(src).convert("RGB")
    small = im.resize((160, 100), Image.Resampling.BILINEAR)
    px = list(small.get_flattened_data()) if hasattr(small, "get_flattened_data") else list(small.getdata())
    n = len(px)
    mean = sum(r + g + b for r, g, b in px) / (3.0 * n)
    var = sum(((r + g + b) / 3.0 - mean) ** 2 for r, g, b in px) / n
    uniq = len(set(px))
    return {"size": list(im.size), "mean": round(mean, 2), "std": round(var ** 0.5, 2), "unique": uniq,
            "non_black": mean > 20 and var ** 0.5 > 6, "non_solid": uniq > 120}


def _launch_kwargs() -> dict:
    exe = ""
    try:
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        from _runtime import tool  # type: ignore
        exe = tool("chromium") or ""
    except Exception:
        pass
    kw = {"headless": True, "args": ["--disable-gpu-sandbox", "--font-render-hinting=none",
                                      "--enable-font-antialiasing", "--disable-lcd-text"]}
    if exe and os.path.isfile(exe):
        kw["executable_path"] = exe
    else:
        kw["channel"] = exe or "msedge"
    return kw


def _measure(url: str, js: str) -> dict:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**_launch_kwargs())
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 720})
            page.goto(url, wait_until="networkidle", timeout=30000)
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            page.wait_for_timeout(150)
            return page.evaluate(js)
        finally:
            browser.close()


@unittest.skipUnless((TEMPLATES / "case1_rev0" / "src" / "index.html").is_file()
                     and (TEMPLATES / "case2_isolation_guard" / "src" / "index.html").is_file()
                     and STUDIO_SERVER.is_file(),
                     "M1-TEA 冻结模板不存在（ARTBOARD_M1_TEA_ROOT 未指向 run M1_TEA 目录）")
class TestV231M1TeaE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="artboard_m1_tea_"))
        cls.ws = cls.tmp / "workspace"
        cls.A = cls.ws / "case1-cherry-tea-party"
        cls.B = cls.ws / "case2-isolation-guard"
        shutil.copytree(TEMPLATES / "case1_rev0", cls.A)
        shutil.copytree(TEMPLATES / "case2_isolation_guard", cls.B)
        for d in (cls.A / "review", cls.B / "review"):
            d.mkdir(parents=True, exist_ok=True)
        cls.pid_a = json.loads((cls.A / "project.json").read_text(encoding="utf-8"))["project_id"]
        cls.pid_b = json.loads((cls.B / "project.json").read_text(encoding="utf-8"))["project_id"]
        cls.env = os.environ.copy()
        cls.env["PYTHONDONTWRITEBYTECODE"] = "1"
        cls.env["ARTBOARD_STUDIO_INDEX"] = str(cls.tmp / "studio_index.json")
        cls.env["ARTBOARD_STUDIO_THUMB_CACHE"] = str(cls.tmp / "thumb_cache")
        cls.env["ARTBOARD_STUDIO_DATA"] = str(cls.tmp / "studio_data")
        for k in ("ARTBOARD_KILN_CLI", "ARTBOARD_ARTIFACT_REGISTRY", "ARTBOARD_ALLOW_PRERELEASE_KILN"):
            cls.env.pop(k, None)
        cls.port = _free_port()
        cls.studio = f"http://127.0.0.1:{cls.port}"
        cls.proc = None
        cls._start_studio()

    @classmethod
    def _start_studio(cls):
        cls._log_fh = open(cls.tmp / f"studio_{time.time_ns()}.log", "wb")
        cls.proc = subprocess.Popen(
            [sys.executable, "-B", "-X", "utf8", str(STUDIO_SERVER), "--workspace", str(cls.ws),
             "--root", str(cls.A), "--port", str(cls.port), "--no-open", "--no-review-station",
             "--index-path", str(cls.tmp / "studio_index.json"),
             "--thumb-cache", str(cls.tmp / "thumb_cache")],
            cwd=str(REPO), env=cls.env, stdout=cls._log_fh, stderr=subprocess.STDOUT)
        deadline = time.time() + 30
        while time.time() < deadline:
            if cls.proc.poll() is not None:
                raise RuntimeError("Studio 子进程提前退出")
            try:
                code, body = _http("GET", cls.studio + "/api/health", timeout=1.0)
                if code == 200 and isinstance(body, dict) and body.get("ok"):
                    return
            except Exception:
                pass
            time.sleep(0.2)
        raise RuntimeError("Studio 启动超时")

    @classmethod
    def _stop_studio(cls):
        if cls.proc is not None and cls.proc.poll() is None:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait(timeout=5)
        cls.proc = None
        fh = getattr(cls, "_log_fh", None)
        if fh is not None:
            try:
                fh.close()
            except Exception:
                pass
            cls._log_fh = None

    @classmethod
    def tearDownClass(cls):
        cls._stop_studio()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _run(self, script: str, args, env_extra=None, timeout=300):
        e = self.env.copy()
        if env_extra:
            e.update(env_extra)
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / script)] + [str(a) for a in args],
                           cwd=str(REPO), env=e, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return p.returncode, _cli_json(p.stdout), p.stderr[-400:]

    def _quick_render(self, html: Path, out: Path, w: int, h: int, scale: int):
        return self._run("quick_render.py", ["--source", str(html), "--output", str(out),
                                             "--width", str(w), "--height", str(h), "--scale", str(scale)])

    # ------------------------------------------------------------------ static
    def test_01_templates_and_frozen_artifacts(self):
        html0 = (self.A / "src" / "index.html").read_text(encoding="utf-8")
        anchors = re.findall(r'data-ab-id="([^"]+)"', html0)
        for a in ("hero-char", "hero-title", "sub-title", "ribbon-front", "ribbon-back", "lace-frame",
                  "ticket-stub", "motif-cluster", "star-occluder"):
            self.assertIn(a, anchors)
        for f in ("badge.html", "standee.html", "board.html"):
            self.assertTrue((self.A / "src" / f).is_file(), f)
        from PIL import Image
        cdir = self.A / "src" / "assets" / "char"
        with Image.open(cdir / "case1_cherry_tea.png") as im:
            self.assertEqual((im.size, im.mode), ((1752, 2336), "RGBA"))
            self.assertEqual(im.getpixel((0, 0))[3], 0)
        self.assertRegex(self.pid_a, r"^proj_[0-9a-f]{12}$")
        self.assertRegex(self.pid_b, r"^proj_[0-9a-f]{12}$")
        for f in ("english-pacifico/OFL.txt", "english-baloo-2/OFL.txt", "english-luckiest-guy/LICENSE.txt",
                  "zcool-qingke-huangyou/OFL.txt", "ma-shan-zheng/OFL.txt"):
            self.assertTrue((self.A / "src" / "assets" / "fonts" / f).is_file(), f)
        frozen = M1_ROOT / "evidence" / "gen_assets_frozen_sha256.json"
        if frozen.is_file():
            data = json.loads(frozen.read_text(encoding="utf-8"))
            for name in ("title_cn.svg", "title_en.svg", "title_block.svg"):
                want = data.get("src/assets/gen/" + name, {}).get("sha256")
                if want:
                    self.assertEqual(_sha_file(self.A / "src" / "assets" / "gen" / name), want, name)
        for rel in (TICKET_REL, BADGE_REL, STANDEE_REL, "export/case1_cherry_tea_board.png"):
            self.assertTrue((self.A / rel).is_file(), rel)

    # ------------------------------------------------------------------ e2e
    def test_02_condensed_full_pipeline(self):
        A, B = self.A, self.B
        pid_a, pid_b = self.pid_a, self.pid_b
        from PIL import Image
        # --- 1. gallery / cover ---
        code, proj = _http("GET", self.studio + "/api/projects", timeout=40)
        self.assertEqual(code, 200)
        self.assertEqual(proj.get("workspace_state"), "ok")
        self.assertEqual(proj.get("errors"), [])
        pa = next(p for p in proj["projects"] if p.get("project_id") == pid_a)
        self.assertEqual(pa.get("cover_status"), "approved_hero")
        cover = pa.get("cover") or {}
        self.assertEqual(cover.get("rel_path"), TICKET_REL)
        cc, cbytes = _http_bytes(self.studio + cover["url"])
        self.assertEqual(cc, 200)
        self.assertEqual(hashlib.sha256(cbytes).hexdigest(), _sha_file(A / TICKET_REL))
        self.assertEqual(list(Image.open(io.BytesIO(cbytes)).size), [3200, 1440])

        # --- 2. annotation -> CLI patch -> render -> reconcile -> resolve ---
        code, st = _http("GET", self.studio + f"/api/patch/status?project_id={pid_a}&entry_html=src/index.html")
        self.assertEqual((code, st.get("revision")), (200, 0))
        ws_src = self.studio + f"/workspace/{A.name}/src/index.html"
        m = _measure(ws_src, """() => {
            const r = e => { const n = document.querySelector(e); if (!n) return null; const b = n.getBoundingClientRect();
                return {x: b.x, y: b.y, w: b.width, h: b.height, right: b.right, bottom: b.bottom}; };
            const s = r('[data-ab-id="star-occluder"]'), sub = r('[data-ab-id="sub-title"]');
            const overlap = (s && sub) ? Math.max(0, Math.min(s.right, sub.right) - Math.max(s.x, sub.x)) *
                Math.max(0, Math.min(s.bottom, sub.bottom) - Math.max(s.y, sub.y)) : 0;
            return {w: innerWidth, h: innerHeight, star: s, overlap: overlap}; }""")
        self.assertGreater(m["overlap"], 1500)
        box = [round(m["star"]["x"] / m["w"], 6), round(m["star"]["y"] / m["h"], 6),
               round(m["star"]["w"] / m["w"], 6), round(m["star"]["h"] / m["h"], 6)]
        art_ticket = _derive_artifact_id(pid_a, TICKET_REL)
        ann = {"project_id": pid_a, "annotation": {
            "id": "ann_m1_star_occluder", "project_id": pid_a, "artifact_id": art_ticket, "image": TICKET_REL,
            "kind": "box", "box": box, "coordinate_space": "normalized_0_1", "render_revision": 0,
            "image_width": 3200, "image_height": 1440, "element_id": "star-occluder", "status": "open",
            "note": "star-occluder 遮住副标题；仅修横票 src/index.html 移除星星。"}}
        code, up = _http("POST", self.studio + "/api/annotations/upsert", ann)
        self.assertEqual(code, 200)
        self.assertEqual((up.get("annotation") or {}).get("box"), box)
        idx_path = self.tmp / "studio_index.json"
        rc, lst, err = self._run("annotations.py", ["list", "--project-id", pid_a, "--index-path", idx_path, "--status", "open"])
        self.assertEqual(rc, 0, err)
        self.assertTrue(any(a.get("id") == "ann_m1_star_occluder" for a in (lst or {}).get("annotations", [])))
        before = {n: _sha_file(A / "src" / n) for n in ("badge.html", "standee.html", "board.html")}
        rc, apj, err = self._run("patch.py", ["apply", "--project", A, "--html-path", "src/index.html",
                                              "--if-revision", "0", "--replace-id", "star-occluder", "--html", "",
                                              "--reason", "gate_failure_rework"])
        self.assertEqual(rc, 0, err)
        self.assertEqual((apj.get("revision"), (apj.get("replaced") or {}).get("id")), (1, "star-occluder"))
        self.assertNotIn('data-ab-id="star-occluder"', (A / "src" / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(before, {n: _sha_file(A / "src" / n) for n in before})
        rc, qr, err = self._quick_render(A / "src" / "index.html", A / TICKET_REL, 1600, 720, 2)
        self.assertEqual(rc, 0, err)
        self.assertTrue(qr.get("quality_pass"))
        self.assertEqual(qr.get("overflow_count"), 0)
        self.assertEqual(qr.get("decoded", {}).get("size"), [3200, 1440])
        self.assertEqual((qr.get("broken_images"), qr.get("faux_bold_alerts"), qr.get("failed_fonts"), qr.get("physics_alerts")),
                         ([], [], [], []))
        code, rec = _http("POST", self.studio + "/api/annotations/reconcile",
                          {"project_id": pid_a, "artifact_id": art_ticket, "render_revision": 1})
        self.assertEqual((code, rec.get("changed")), (200, 1))
        rc, lst2, _ = self._run("annotations.py", ["list", "--project-id", pid_a, "--index-path", idx_path, "--status", "needs_review"])
        self.assertEqual(rc, 0)
        self.assertTrue(any(a.get("id") == "ann_m1_star_occluder" and a.get("status") == "needs_review"
                            for a in (lst2 or {}).get("annotations", [])))
        rc, rs, err = self._run("annotations.py", ["resolve", "--project-id", pid_a, "--index-path", idx_path,
                                                    "--id", "ann_m1_star_occluder", "--note", "已移除 star-occluder 并重渲染",
                                                    "--before", "ticket_rev0", "--after", "ticket_rev1",
                                                    "--resolution-meta", json.dumps({"revision": 1, "badge_unchanged": True})])
        self.assertEqual(rc, 0, err)
        self.assertEqual((rs.get("annotation") or {}).get("status"), "resolved")

        # --- 3. light edit -> undo -> micro -> restart ---
        code, st = _http("GET", self.studio + f"/api/patch/status?project_id={pid_a}&entry_html=src/index.html")
        d1 = st["source_digest"]
        html1 = (A / "src" / "index.html").read_bytes()
        title_js = """() => {
            const el = document.querySelector('[data-ab-id="hero-title"]'); const r = el.getBoundingClientRect();
            const cs = getComputedStyle(el); const sub = document.querySelector('[data-ab-id="sub-title"]');
            return {rect: {x: r.x, y: r.y, w: r.width, h: r.height}, shift: cs.getPropertyValue('--title-shift').trim(),
                    stubTilt: getComputedStyle(document.documentElement).getPropertyValue('--stub-tilt').trim(),
                    stars: document.querySelectorAll('[data-ab-id="star-occluder"]').length,
                    subText: sub ? sub.innerText : ''}; }"""
        m1 = _measure(ws_src, title_js)
        src1 = html1.decode("utf-8")
        mo = re.search(r'<div class="hero-title" data-ab-id="hero-title">.*?</div>', src1, flags=re.S)
        self.assertIsNotNone(mo)
        new_tag = mo.group(0).replace('<div class="hero-title" data-ab-id="hero-title">',
                                      '<div class="hero-title" data-ab-id="hero-title" style="--title-shift:36px">', 1)
        code, a2 = _http("POST", self.studio + "/api/patch/apply", {
            "project_id": pid_a, "entry_html": "src/index.html", "base_revision": 1, "source_digest": d1,
            "operation_id": "op_m1_title_shift_36", "reason": "aesthetic_refinement",
            "summary": "hero-title +36px",
            "ops": [{"op": "replace_anchor", "anchor_id": "hero-title", "mode": "html", "value": new_tag}]})
        self.assertEqual((code, a2.get("saved"), a2.get("revision"), a2.get("previousRevision")), (200, True, 2, 1))
        d2 = a2["source_digest"]
        m2 = _measure(ws_src, title_js)
        self.assertAlmostEqual(m2["rect"]["x"] - m1["rect"]["x"], 35.9, delta=1.5)
        self.assertEqual(m2["shift"], "36px")
        code, u3 = _http("POST", self.studio + "/api/patch/undo", {
            "project_id": pid_a, "entry_html": "src/index.html", "base_revision": 2, "source_digest": d2,
            "operation_id": "op_m1_undo_title_shift", "steps": 1})
        self.assertEqual((code, u3.get("revision"), u3.get("restoredRevision"), u3.get("source_digest")), (200, 3, 1, d1))
        self.assertEqual((A / "src" / "index.html").read_bytes(), html1)
        m3 = _measure(ws_src, title_js)
        self.assertLess(abs(m3["rect"]["x"] - m1["rect"]["x"]), 0.02)
        code, a4 = _http("POST", self.studio + "/api/patch/apply", {
            "project_id": pid_a, "entry_html": "src/index.html", "base_revision": 3, "source_digest": d1,
            "operation_id": "op_m1_micro_stub_tilt", "reason": "aesthetic_refinement",
            "summary": "stub-tilt -3deg -> -1.2deg",
            "ops": [{"op": "set_token", "name": "stub-tilt", "value": "-1.2deg"}]})
        self.assertEqual((code, a4.get("revision"), a4.get("previousRevision")), (200, 4, 3))
        d4 = a4["source_digest"]
        m4 = _measure(ws_src, title_js)
        self.assertLess(abs(m4["rect"]["x"] - m1["rect"]["x"]), 0.02)
        self.assertEqual(m4["stubTilt"], "-1.2deg")
        self.assertEqual(m4["stars"], 0)
        rc, qr4, err = self._quick_render(A / "src" / "index.html", A / TICKET_REL, 1600, 720, 2)
        self.assertEqual(rc, 0, err)
        self.assertTrue(qr4.get("quality_pass"))
        # restart Studio
        old_pid = self.proc.pid
        type(self)._stop_studio()
        time.sleep(0.5)
        type(self)._start_studio()
        self.assertNotEqual(self.proc.pid, old_pid)
        code, st2 = _http("GET", self.studio + f"/api/patch/status?project_id={pid_a}&entry_html=src/index.html")
        self.assertEqual((code, st2.get("revision"), st2.get("source_digest")), (200, 4, d4))
        hc, hbytes = _http_bytes(self.studio + f"/workspace/{A.name}/src/index.html")
        pc, pbytes = _http_bytes(self.studio + f"/workspace/{A.name}/{TICKET_REL}")
        self.assertEqual((hc, hashlib.sha256(hbytes).hexdigest()), (200, d4))
        self.assertEqual((pc, hashlib.sha256(pbytes).hexdigest()), (200, _sha_file(A / TICKET_REL)))
        m5 = _measure(ws_src, title_js)
        self.assertLess(abs(m5["rect"]["x"] - m4["rect"]["x"]), 0.02)
        self.assertIn("CUP OF TEA", m5["subText"])
        # pixel: rev1 vs rev4 diff only in stub region
        from PIL import ImageChops
        r1 = Image.open(M1_ROOT / "evidence" / "e2e" / "ticket_rev1_2x.png").convert("RGB")
        r4 = Image.open(M1_ROOT / "evidence" / "e2e" / "ticket_final_2x.png").convert("RGB")
        if r1.size == r4.size:
            bb = ImageChops.difference(r1, r4).convert("L").point(lambda v: 255 if v > 12 else 0).getbbox()
            if bb:
                self.assertGreaterEqual(bb[1], 1050)
                self.assertLessEqual(bb[3], 1440)

        # --- 4. material viewer (WebGL/Canvas non-black) ---
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(**_launch_kwargs())
            try:
                for carrier, rel in (("laser_ticket", TICKET_REL), ("badge", BADGE_REL), ("acrylic_standee", STANDEE_REL)):
                    page = browser.new_page(viewport={"width": 1440, "height": 900})
                    q = urllib.parse.urlencode({"carrier": carrier, "image": f"/workspace/{A.name}/{rel}", "title": "M1"})
                    page.goto(f"{self.studio}/material-viewer/?{q}", wait_until="networkidle", timeout=45000)
                    page.wait_for_function(
                        "() => window.__MATERIAL_VIEWER_READY__ === true && window.MaterialViewer && window.MaterialViewer.ready",
                        timeout=45000)
                    page.evaluate("() => { try { MaterialViewer.setAutoOrbit(false); MaterialViewer.setSweep(false); } catch(e) {} }")
                    page.wait_for_timeout(900)
                    summary = page.evaluate("() => window.MaterialViewer.getSummary()")
                    data_url = page.evaluate("() => window.MaterialViewer.snapshotDataUrl()")
                    stats = _analyze(base64.b64decode(data_url.split(",", 1)[1]))
                    self.assertEqual(summary.get("carrier"), carrier)
                    self.assertTrue(stats["non_black"] and stats["non_solid"], f"{carrier}: {stats}")
                    page.close()
            finally:
                browser.close()

        # --- 5. Kiln K1 export + tray delivery ---
        kiln_env = {}
        if KILN.is_file():
            kiln_env["ARTBOARD_KILN_CLI"] = str(KILN)
            if FFMPEG_BIN.is_dir():
                kiln_env["PATH"] = str(FFMPEG_BIN) + os.pathsep + os.environ.get("PATH", "")
            rc, kp, err = self._run("export.py", ["--source", A / "src" / "index.html", "--output", A / TICKET_REL,
                                                   "--format", "PNG", "--width", "1600", "--height", "720", "--scale", "2",
                                                   "--approved", "--purpose", "hero"], env_extra=kiln_env, timeout=360)
            self.assertEqual(rc, 0, err[-300:])
            self.assertTrue(kp.get("ok") and kp.get("pass") and kp.get("verification_status") == "approved", kp.get("blocking"))
            with Image.open(A / TICKET_REL) as im:
                self.assertEqual(im.size, (3200, 1440))
            rc, kd, err = self._run("export.py", ["--source", A / "src" / "index.html", "--output", A / PDF_REL,
                                                   "--format", "PDF", "--width", "1600", "--height", "720",
                                                   "--purpose", "derived"], env_extra=kiln_env, timeout=360)
            self.assertEqual(rc, 0, err[-300:])
            self.assertTrue(kd.get("ok") and kd.get("pass") and kd.get("verification_status") == "quality_pass"
                            and kd.get("degraded") is False and kd.get("pages") == 1, kd.get("blocking"))
            self.assertTrue((A / PDF_REL).is_file())
        if TRAY_CANDIDATE.is_file():
            tray_port = _free_port()
            studio_port = _free_port()
            while studio_port == tray_port:
                studio_port = _free_port()
            env2 = self.env.copy()
            tray_fh = open(self.tmp / "tray.log", "wb")
            proc = subprocess.Popen([str(TRAY_CANDIDATE), "--tray-port", str(tray_port), "--studio-port", str(studio_port),
                                     "--workspace", str(self.ws), "--repo-root", str(REPO),
                                     "--shutdown-grace-ms", "3000", "--start-timeout-ms", "25000",
                                     "--studio-no-review-station"], cwd=str(REPO), env=env2,
                                    stdout=tray_fh, stderr=subprocess.STDOUT)
            tray_base = f"http://127.0.0.1:{tray_port}"
            try:
                health = None
                deadline = time.time() + 40
                while time.time() < deadline and proc.poll() is None:
                    try:
                        code, body = _http("GET", tray_base + "/health", timeout=1.0)
                        if code == 200 and isinstance(body, dict) and body.get("studio_online"):
                            health = body
                            break
                    except Exception:
                        pass
                    time.sleep(0.25)
                self.assertIsNotNone(health, "托盘候选未就绪")
                reg = json.loads((A / "artifacts.json").read_text(encoding="utf-8"))
                art = next(a for a in reg["artifacts"] if a.get("rel_path") == TICKET_REL)
                mod = None
                try:
                    spec = importlib.util.spec_from_file_location("m1_driver_mod", M1_ROOT / "run_m1_tea_e2e.py")
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)  # type: ignore
                except Exception:
                    mod = None
                backup = mod.save_clipboard_state() if mod else None
                try:
                    payload = {"file_path": str(A / TICKET_REL), "project_id": pid_a, "artifact_id": art["artifact_id"],
                               "revision": int(art.get("render_revision", 1)), "format": "PNG",
                               "title": "樱桃茶会 · 全息镭射票", "copy_to_clipboard": True}
                    code, show = _http("POST", tray_base + "/show-drag", payload, timeout=30)
                    self.assertEqual(code, 200)
                    self.assertTrue(show.get("ok") and show.get("status") == "clipboard_copied")
                    self.assertTrue((show.get("clipboard") or {}).get("verified"))
                    rcpt_code, rcpt = _http("GET", tray_base + "/receipt", timeout=5)
                    self.assertEqual((rcpt_code, rcpt.get("status")), (200, "clipboard_copied"))
                    self.assertEqual((rcpt.get("identity") or {}).get("artifact_id"), art["artifact_id"])
                    self.assertEqual((rcpt.get("file") or {}).get("sha256"), _sha_file(A / TICKET_REL))
                    if mod:
                        paths = mod.read_clipboard_hdrop()
                        self.assertEqual(paths, [str((A / TICKET_REL).resolve())])
                        delivered = self.tmp / "delivered" / (A / TICKET_REL).name
                        delivered.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(Path(paths[0]), delivered)
                        self.assertEqual(_sha_file(delivered), _sha_file(A / TICKET_REL))
                        self.assertEqual(delivered.read_bytes(), (A / TICKET_REL).read_bytes())
                finally:
                    if mod and backup is not None:
                        mod.restore_clipboard_state(backup)
            finally:
                try:
                    _http("POST", tray_base + "/shutdown", timeout=20)
                except Exception:
                    pass
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
                try:
                    tray_fh.close()
                except Exception:
                    pass
                self.assertFalse(self.proc2_alive(tray_port))
        # --- 6. isolation with project B ---
        b_before = _snapshot(B)
        a_before = _snapshot(A)
        code, sel = _http("POST", self.studio + "/api/projects/select", {"project_id": pid_b})
        self.assertEqual(code, 200)
        code, info = _http("GET", self.studio + "/api/info")
        self.assertEqual(info.get("project_id"), pid_b)
        code, upb = _http("POST", self.studio + "/api/annotations/upsert", {"project_id": pid_b, "annotation": {
            "id": "ann_b_isolation_client2", "project_id": pid_b,
            "artifact_id": _derive_artifact_id(pid_b, "export/guard_notice.png"), "image": "export/guard_notice.png",
            "kind": "pin", "point": [0.5, 0.5], "note": "PROJECT-B-ONLY", "render_revision": 0,
            "image_width": 800, "image_height": 600, "status": "open"}})
        self.assertEqual(code, 200)
        code, sb = _http("GET", self.studio + f"/api/patch/status?project_id={pid_b}&entry_html=src/index.html")
        code, pb = _http("POST", self.studio + "/api/patch/apply", {
            "project_id": pid_b, "entry_html": "src/index.html", "base_revision": 0,
            "source_digest": sb["source_digest"], "operation_id": "op_b_guard_note_client2",
            "ops": [{"op": "replace_anchor", "anchor_id": "b-marker", "mode": "text", "value": "ISOLATION-GUARD-MARKER-B-ONLY · B-EDITED-BY-CLIENT-2"}],
            "render": False})
        self.assertEqual((code, pb.get("revision")), (200, 1))
        a_after = _snapshot(A)
        self.assertEqual(a_after, a_before, "项目 B 写入不得改动项目 A 任何文件")
        b_after = _snapshot(B)
        self.assertNotEqual(b_after, b_before)
        self.assertIn("B-EDITED-BY-CLIENT-2", (B / "src" / "index.html").read_text(encoding="utf-8"))
        for name in ("badge.html", "standee.html"):
            self.assertEqual(_sha_file(A / "src" / name), a_before[f"src/{name}"])
        self.assertEqual(json.loads((A / "project.json").read_text(encoding="utf-8")).get("revision"), 4)
        self.assertEqual(json.loads((B / "project.json").read_text(encoding="utf-8")).get("revision"), 1)
        a_ann = json.loads((A / "review" / "annotations.json").read_text(encoding="utf-8"))
        b_ann = json.loads((B / "review" / "annotations.json").read_text(encoding="utf-8"))
        self.assertEqual([x.get("id") for x in a_ann.get("annotations", [])], ["ann_m1_star_occluder"])
        self.assertEqual([x.get("id") for x in b_ann.get("annotations", [])], ["ann_b_isolation_client2"])

    @staticmethod
    def proc2_alive(port: int) -> bool:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.35)
        try:
            return s.connect_ex(("127.0.0.1", port)) == 0
        finally:
            s.close()


if __name__ == "__main__":
    unittest.main()
