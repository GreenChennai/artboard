#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Artboard V2.3.1 / S1 回归套件：Studio 启动握手、项目扫描隔离、稳定身份、封面与缩略图缓存。

覆盖：
  - 真实 Windows Directory Junction（指向受信字体/vendor 目录）、破损联接、权限受阻目录；
  - 根图 / 纯视频 / 无成品 / 重复 project_id / 仅 `_sheet.jpg` 调试联系表工程；
  - 隔离 HTTP 服务（临时端口 + 临时索引 + 临时缩略图目录）实测 /api/health、/api/info、
    /api/projects、/api/thumb（二次命中缓存）、联接字体静态读取正例、路径穿越 403 反例；
  - 真实 C:\\Users\\Administrator\\artboard-studio 只读离线扫描对比（C 盘零修改）并输出
    workspace_truth_verification.json。
"""
from __future__ import annotations

import contextlib
import ctypes
import datetime
import hashlib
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
import urllib.parse
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
STUDIO_SERVER = ROOT / "tools" / "studio" / "studio_server.py"
STUDIO_SCAN = ROOT / "tools" / "studio" / "studio_scan.py"
EVIDENCE_DIR = ROOT.parent / "_v231_runs" / "run-20261219-v231" / "S1"
REAL_WORKSPACE = Path(r"C:\Users\Administrator\artboard-studio")

sys.path.insert(0, str(ROOT / "tools" / "studio"))
import studio_scan as ss  # noqa: E402

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def req_json(base: str, path: str, method: str = "GET", body: dict | None = None, timeout: float = 12.0):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with OPENER.open(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                return exc.code, json.loads(raw)
            except Exception:
                return exc.code, {"raw": raw}
        finally:
            exc.close()


def req_bytes(base: str, path: str, timeout: float = 12.0):
    req = urllib.request.Request(base + path)
    try:
        with OPENER.open(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, dict(exc.headers.items()), exc.read()
        finally:
            exc.close()


def req_raw_port(port: int, raw_path: str, timeout: float = 8.0):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("GET", raw_path, headers={"Host": f"127.0.0.1:{port}"})
        resp = conn.getresponse()
        body = resp.read()
        headers = {k: v for k, v in resp.getheaders()}
        return resp.status, headers, body
    finally:
        conn.close()


def make_png(path: Path, size: tuple[int, int] = (64, 48), color=(40, 90, 160)) -> None:
    from PIL import Image
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, format="PNG")


def make_jpg(path: Path, size: tuple[int, int] = (64, 48), color=(150, 60, 40)) -> None:
    from PIL import Image
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, format="JPEG")


def create_junction(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    import _winapi  # type: ignore
    _winapi.CreateJunction(str(target), str(link))


def remove_tree(path: Path) -> None:
    """安全清理含 junction 的临时目录：先拆 junction，不触碰目标。"""
    if not path.exists() and not path.is_dir():
        return
    for current, dirnames, filenames in os.walk(path, topdown=True, followlinks=False):
        for d in list(dirnames):
            full = os.path.join(current, d)
            if ss.is_link_path(full):
                try:
                    os.rmdir(full)
                except OSError:
                    try:
                        os.unlink(full)
                    except OSError:
                        pass
                dirnames.remove(d)
        for fn in filenames:
            full = os.path.join(current, fn)
            if ss.is_link_path(full):
                try:
                    os.unlink(full)
                except OSError:
                    pass
    shutil.rmtree(path, ignore_errors=True)


@contextlib.contextmanager
def lock_directory(path: Path):
    """用独占句柄（share mode 0）占用目录，制造真实 PermissionError（WinError 32）。"""
    if os.name != "nt":
        yield False
        return
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = k32.CreateFileW(str(path), 0x80000000, 0, None, 3, 0x02000000, None)
    try:
        yield bool(handle and handle != wintypes.HANDLE(-1).value)
    finally:
        if handle and handle != wintypes.HANDLE(-1).value:
            k32.CloseHandle(handle)


def set_mtime(path: Path, offset_secs: int) -> None:
    base = int(time.time()) - 86400
    os.utime(path, (base + offset_secs, base + offset_secs))


def wait_ready(base: str, proc: subprocess.Popen, timeout: float = 20.0) -> dict:
    deadline = time.time() + timeout
    last_err = ""
    while time.time() < deadline:
        if proc.poll() is not None:
            raise AssertionError(f"Studio server 提前退出 rc={proc.returncode}")
        try:
            st, health = req_json(base, "/api/health", timeout=1.5)
            if st == 200 and health.get("ok"):
                return health
        except Exception as exc:  # noqa: BLE001
            last_err = f"{type(exc).__name__}: {exc}"
        time.sleep(0.15)
    raise AssertionError(f"Studio server 未在 {timeout}s 内就绪: {last_err}")


def stop_proc(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
    except Exception:  # noqa: BLE001
        pass


def build_fixture(base: Path) -> dict:
    """构造完整隔离夹具（junction / 破损联接 / 受信字体 / 各类项目 / 重复 ID）。"""
    skills_root = base / "skills" / "artboard"
    fonts_dir = skills_root / "fonts"
    vendor_dir = skills_root / "assets" / "vendor"
    (fonts_dir / "demo-font").mkdir(parents=True)
    (fonts_dir / "demo-font" / "Demo.ttf").write_bytes(b"FAKEFONT-DATA-V231")
    vendor_dir.mkdir(parents=True)
    (vendor_dir / "demo.js").write_bytes(b"window.__ARTBOARD_VENDOR__ = true;\n")
    untrusted = base / "untrusted"
    untrusted.mkdir(parents=True)
    (untrusted / "secret.txt").write_text("OUTSIDE-SECRET", encoding="utf-8")

    ws = base / "ws"
    ws.mkdir()

    # 1) junction 字体工程 + 破损联接 + 权限受阻子目录 + 非受信联接
    p_font = ws / "proj_font"
    (p_font / "src").mkdir(parents=True)
    (p_font / "export").mkdir()
    (p_font / "assets").mkdir()
    (p_font / "project.json").write_text(json.dumps({
        "title": "Junction Font Project", "width": 640, "height": 480,
    }, ensure_ascii=False), encoding="utf-8")
    (p_font / "src" / "index.html").write_text(
        "<!doctype html><html><body><h1>junction font</h1></body></html>", encoding="utf-8")
    create_junction(p_font / "src" / "fonts", fonts_dir)
    create_junction(p_font / "src" / "vendor", vendor_dir)
    create_junction(p_font / "src" / "outside", untrusted)
    broken_target = base / "_gone_target"
    broken_target.mkdir()
    create_junction(p_font / "src" / "broken", broken_target)
    os.rmdir(broken_target)  # 目标消失 -> 破损联接
    locked = p_font / "src" / "locked"
    locked.mkdir()
    (locked / "note.md").write_text("will be inaccessible while locked", encoding="utf-8")
    make_png(p_font / "export" / "hero.png", (64, 48))
    make_png(p_font / "assets" / "raw_sketch.png", (32, 32))

    # 2) 根图项目（顶层图片）
    p_root = ws / "proj_rootimg"
    p_root.mkdir()
    (p_root / "project.json").write_text(json.dumps({"title": "Root Image Project"}), encoding="utf-8")
    make_png(p_root / "poster.png", (80, 120))

    # 3) 纯视频项目
    p_video = ws / "proj_video"
    (p_video / "export").mkdir(parents=True)
    (p_video / "project.json").write_text(json.dumps({"title": "Pure Video Project"}), encoding="utf-8")
    (p_video / "export" / "demo.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 64)

    # 4) 无成品项目
    p_noart = ws / "proj_noart"
    (p_noart / "src").mkdir(parents=True)
    (p_noart / "project.json").write_text(json.dumps({"title": "No Artifact Project"}), encoding="utf-8")
    (p_noart / "src" / "index.html").write_text("<!doctype html><html><body>empty</body></html>", encoding="utf-8")

    # 5) 重复 project_id（复制工程）
    dup_id = "proj_aaaaaaaaaaaa"
    p_dup_a = ws / "proj_dup_a"
    p_dup_b = ws / "proj_dup_b"
    for name, p in (("a", p_dup_a), ("b", p_dup_b)):
        (p / "export").mkdir(parents=True)
        (p / "project.json").write_text(json.dumps({
            "title": f"Dup {name.upper()}", "project_id": dup_id,
        }), encoding="utf-8")
        make_png(p / "export" / f"dup_{name}.png", (48, 48))
    # 确保 proj_dup_a 先被发现（mtime 更新）
    set_mtime(p_dup_a / "export" / "dup_a.png", 200)
    set_mtime(p_dup_b / "export" / "dup_b.png", 100)
    now = time.time() + 500
    os.utime(p_dup_a, (now, now))
    old = now - 300
    os.utime(p_dup_b, (old, old))

    # 6) 仅含调试/联系表 `_sheet.jpg` 项目
    p_sheet = ws / "proj_sheet"
    (p_sheet / "export").mkdir(parents=True)
    (p_sheet / "project.json").write_text(json.dumps({"title": "Sheet Only Project"}), encoding="utf-8")
    make_jpg(p_sheet / "export" / "_sheet.jpg", (100, 100))
    make_png(p_sheet / "export" / "debug_e2e_frame_1.png", (100, 100))

    # 7) 封面优先级：approved hero > quality_pass > 旧工程候选
    p_cov = ws / "proj_cover_priority"
    (p_cov / "export").mkdir(parents=True)
    (p_cov / "project.json").write_text(json.dumps({
        "title": "Cover Priority Project",
        "artifacts": {
            "export/hero_approved.png": {"purpose": "hero", "verification_status": "approved", "role": "final"},
            "export/quality.png": {"purpose": "derived", "verification_status": "quality_pass", "role": "final"},
        },
    }), encoding="utf-8")
    make_png(p_cov / "export" / "hero_approved.png", (90, 90))
    make_png(p_cov / "export" / "quality.png", (70, 70))
    make_png(p_cov / "export" / "legacy_newer.png", (60, 60))
    set_mtime(p_cov / "export" / "legacy_newer.png", 900)
    set_mtime(p_cov / "export" / "hero_approved.png", 100)
    set_mtime(p_cov / "export" / "quality.png", 200)

    # 8) 仅 quality_pass 可信导出 + 旧工程候选
    p_qual = ws / "proj_quality"
    (p_qual / "export").mkdir(parents=True)
    (p_qual / "project.json").write_text(json.dumps({
        "title": "Quality Project",
        "artifacts": {
            "export/quality.png": {"purpose": "derived", "verification_status": "quality_pass"},
        },
    }), encoding="utf-8")
    make_png(p_qual / "export" / "quality.png", (70, 70))
    make_png(p_qual / "export" / "legacy_newer.png", (60, 60))
    set_mtime(p_qual / "export" / "legacy_newer.png", 900)
    set_mtime(p_qual / "export" / "quality.png", 200)

    # 9) 忽略目录 / 隐藏目录
    (ws / "素材").mkdir()
    (ws / "素材" / "list.xlsx").write_bytes(b"PK\x03\x04fake-xlsx")
    (ws / ".hidden").mkdir()
    (ws / ".hidden" / "secret.txt").write_text("hidden", encoding="utf-8")

    active = base / "active"
    (active / "src").mkdir(parents=True)
    (active / "export").mkdir()
    (active / "project.json").write_text(json.dumps({
        "title": "Active Project", "width": 320, "height": 200,
        "project_id": "proj_a1b2c3d4e5f6",
    }), encoding="utf-8")
    (active / "src" / "index.html").write_text(
        '<!doctype html><html><body><div style="width:320px;height:200px">active</div></body></html>',
        encoding="utf-8")
    make_png(active / "export" / "act.png", (40, 25))
    create_junction(active / "src" / "fonts", fonts_dir)

    archive = base / "archive"
    p_arch = archive / "proj_arch"
    (p_arch / "export").mkdir(parents=True)
    (p_arch / "project.json").write_text(json.dumps({"title": "Archive Project"}), encoding="utf-8")
    make_png(p_arch / "export" / "arch.png", (50, 50))

    return {
        "base": base,
        "skills_root": skills_root,
        "fonts_dir": fonts_dir,
        "vendor_dir": vendor_dir,
        "untrusted": untrusted,
        "ws": ws,
        "active": active,
        "archive": archive,
        "locked_dir": locked,
        "dup_id": dup_id,
        "index_path": base / "studio_index" / "index.json",
        "thumb_cache": base / "studio_thumbs",
        "junction_links": [
            p_font / "src" / "fonts", p_font / "src" / "vendor",
            p_font / "src" / "outside", p_font / "src" / "broken",
            active / "src" / "fonts",
        ],
    }


class TestS1StudioHTTP(unittest.TestCase):
    """真实隔离 HTTP 服务实测（临时端口 + 临时索引 + 临时缩略图目录）。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = Path(tempfile.mkdtemp(prefix="artboard_s1_http_"))
        cls.fx = build_fixture(cls.tmp)
        cls.port = free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        env = dict(os.environ)
        env.update({
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "ARTBOARD_STUDIO_TRUSTED_ROOTS": str(cls.fx["skills_root"]),
        })
        cls.proc = subprocess.Popen(
            [
                sys.executable, "-B", str(STUDIO_SERVER),
                "--root", str(cls.fx["active"]),
                "--workspace", str(cls.fx["ws"]),
                "--archive", str(cls.fx["archive"]),
                "--port", str(cls.port),
                "--review-port", "0",
                "--index-path", str(cls.fx["index_path"]),
                "--thumb-cache", str(cls.fx["thumb_cache"]),
                "--no-open",
            ],
            cwd=str(cls.fx["active"]),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
            creationflags=CREATE_NO_WINDOW,
        )
        try:
            cls.health = wait_ready(cls.base, cls.proc)
        except Exception:
            stop_proc(cls.proc)
            remove_tree(cls.tmp)
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        stop_proc(cls.proc)
        remove_tree(cls.tmp)

    def _projects(self) -> dict:
        st, data = req_json(self.base, "/api/projects")
        self.assertEqual(st, 200, data)
        self.assertTrue(data.get("ok"), data)
        return data

    def _find(self, data: dict, dir_name: str) -> dict:
        for p in data["projects"]:
            if p["dir_name"] == dir_name:
                return p
        self.fail(f"project {dir_name} not found in scan result")

    def test_health_handshake(self) -> None:
        st, health = req_json(self.base, "/api/health")
        self.assertEqual(st, 200)
        for key in ("ok", "service", "version", "root"):
            self.assertIn(key, health, f"/api/health missing legacy field {key}")
        self.assertTrue(health["ok"])
        self.assertEqual(health["service"], "artboard-studio")
        self.assertEqual(health["version"], "2.3.0")
        self.assertEqual(Path(health["root"]).resolve(), self.fx["active"].resolve())

        hs = health.get("handshake")
        self.assertIsInstance(hs, dict)
        self.assertEqual(hs["product_version"], "2.3.0")
        self.assertTrue(isinstance(hs["build_id"], str) and 6 <= len(hs["build_id"]) <= 64, hs["build_id"])
        self.assertEqual(hs["api_protocol"], "studio-v2")
        self.assertEqual(hs["tray_protocol"], "tray-v2")
        self.assertEqual(hs["pid"], self.proc.pid)
        self.assertEqual(os.path.normcase(hs["workspace_path"]), os.path.normcase(str(self.fx["ws"].resolve())))

        caps = hs["capabilities"]
        self.assertTrue(caps["studio"]["ready"])
        self.assertEqual(caps["studio"]["port"], self.port)
        self.assertIn("ready", caps["material_viewer"])
        rs = caps["review_station"]
        self.assertIn("ready", rs)
        self.assertIn("port", rs)
        self.assertIn("url", rs)
        self.assertIn("error", rs)
        if rs["ready"]:
            self.assertGreater(rs["port"], 0)
            self.assertTrue(rs["url"].startswith(f"http://127.0.0.1:{rs['port']}/__rv/"))
            self.assertEqual(rs["error"], "")
            # 真实 ping 审片服务，自证 ready 不虚报
            with OPENER.open(f"http://127.0.0.1:{rs['port']}/review_server.py?action=ping", timeout=2.0) as r:
                pong = json.loads(r.read().decode("utf-8"))
            self.assertTrue(pong.get("ok") and pong.get("pong"))
        else:
            self.assertTrue(rs["error"])
        for key in ("ready", "version", "path", "source", "sha256"):
            self.assertIn(key, caps["kiln"])
        for key in ("ready", "path", "source"):
            self.assertIn(key, caps["ffmpeg"])
        self.assertIsInstance(hs["recent_errors"], list)
        align = hs["workspace_alignment"]
        self.assertEqual(os.path.normcase(align["actual"]), os.path.normcase(str(self.fx["ws"].resolve())))
        self.assertIn("discovered_studio_dir", align)
        self.assertIsInstance(align["aligned"], bool)

    def test_info_handshake_and_compat(self) -> None:
        st, info = req_json(self.base, "/api/info")
        self.assertEqual(st, 200)
        self.assertTrue(info["ok"])
        self.assertEqual(info["version"], "2.3.0")
        self.assertEqual(Path(info["root"]).resolve(), self.fx["active"].resolve())
        self.assertEqual(info["project_name"], "active")
        self.assertEqual(info["project_id"], "proj_a1b2c3d4e5f6")
        self.assertTrue(info["has_index_html"])
        self.assertEqual(info["index_url"], "/project/src/index.html")
        self.assertEqual(info["canvas"], {"width": 320, "height": 200})
        self.assertIsInstance(info["revision"], int)
        self.assertIsInstance(info["checkpoints"], list)
        self.assertTrue(info["has_workspace"])
        self.assertEqual(os.path.normcase(info["workspace_path"]), os.path.normcase(str(self.fx["ws"].resolve())))
        self.assertTrue(info["has_archive"])
        self.assertEqual(os.path.normcase(info["archive_path"]), os.path.normcase(str(self.fx["archive"].resolve())))
        self.assertIn("has_material_viewer", info)
        self.assertIn("has_review_station", info)
        self.assertIn("review_station_url", info)
        self.assertIn("review_station_port", info)
        self.assertIn("ledger_entries", info)
        self.assertIsInstance(info.get("handshake"), dict)
        self.assertEqual(info["handshake"]["product_version"], "2.3.0")
        self.assertEqual(info["handshake"]["api_protocol"], "studio-v2")
        self.assertEqual(info["handshake"]["pid"], self.proc.pid)
        self.assertEqual(info["review_station_port"], info["handshake"]["capabilities"]["review_station"]["port"])
        self.assertEqual(
            info["handshake"]["capabilities"]["review_station"]["ready"],
            info["review_station_port"] > 0,
        )

    def test_projects_structured_and_pruned(self) -> None:
        data = self._projects()
        self.assertEqual(data["workspace_state"], "ok")
        self.assertEqual(data["errors"], [])
        self.assertEqual(data["count"], len(data["projects"]))
        ids = [p["project_id"] for p in data["projects"]]
        self.assertEqual(len(ids), len(set(ids)), f"project_id 应唯一: {ids}")
        for pid in ids:
            self.assertRegex(pid, r"^proj_[0-9a-f]{12}$")
        # active 工程
        active = self._find(data, "active")
        self.assertEqual(active["scope"], "active")
        self.assertEqual(active["project_id"], "proj_a1b2c3d4e5f6")
        self.assertEqual(active["cover"]["rel_path"], "export/act.png")
        self.assertEqual(active["cover_status"], "legacy_unverified")
        self.assertIn("JUNCTION_SKIPPED", {w["code"] for w in active["warnings"]})

        # junction 字体工程：扫描成功、跳过联接并记 warnings、无越界文件
        font = self._find(data, "proj_font")
        self.assertGreaterEqual(font["final_count"], 1)
        self.assertEqual(font["cover"]["rel_path"], "export/hero.png")
        self.assertEqual(font["cover_status"], "legacy_unverified")
        codes = {w["code"] for w in font["warnings"]}
        self.assertIn("JUNCTION_SKIPPED", codes)
        self.assertIn("BROKEN_LINK", codes)
        for w in font["warnings"]:
            for key in ("scope", "dir_name", "code", "message"):
                self.assertIn(key, w)
        all_entries = font["finals"] + font["assets"] + font["engineering"] + font["videos"]
        for ent in all_entries:
            self.assertNotIn(".cc-switch", ent["rel_path"])
            self.assertNotIn("Demo.ttf", ent["name"])
            self.assertTrue(Path(ent["abs_path"]).exists())

        # 根图项目
        rootimg = self._find(data, "proj_rootimg")
        self.assertEqual(rootimg["cover"]["rel_path"], "poster.png")
        self.assertEqual(rootimg["cover_status"], "legacy_unverified")
        self.assertEqual(rootimg["final_count"], 1)

        # 纯视频项目
        video = self._find(data, "proj_video")
        self.assertEqual(video["video_count"], 1)
        self.assertEqual(video["final_count"], 0)
        self.assertIsNone(video["cover"])
        self.assertEqual(video["cover_status"], "none")
        self.assertEqual(video["videos"][0]["rel_path"], "export/demo.mp4")

        # 无成品项目
        noart = self._find(data, "proj_noart")
        self.assertTrue(noart["has_index_html"])
        self.assertEqual(noart["final_count"], 0)
        self.assertIsNone(noart["cover"])
        self.assertEqual(noart["cover_status"], "none")

        # 仅调试/联系表 `_sheet.jpg` 项目 -> 无可靠封面
        sheet = self._find(data, "proj_sheet")
        self.assertIsNone(sheet["cover"])
        self.assertEqual(sheet["cover_status"], "none")
        self.assertGreaterEqual(sheet["final_count"], 1)

        # 重复 project_id：先发现者保留声明 ID，后者派生运行态 ID + 警告
        dup_a = self._find(data, "proj_dup_a")
        dup_b = self._find(data, "proj_dup_b")
        self.assertEqual(dup_a["project_id"], self.fx["dup_id"])
        self.assertNotEqual(dup_b["project_id"], self.fx["dup_id"])
        self.assertRegex(dup_b["project_id"], r"^proj_[0-9a-f]{12}$")
        self.assertEqual(dup_b["identity_source"], "duplicate_derived")
        dup_warn = [w for w in dup_b["warnings"] if w["code"] == "DUPLICATE_PROJECT_ID"]
        self.assertTrue(dup_warn, dup_b["warnings"])
        self.assertTrue(any(w["code"] == "DUPLICATE_PROJECT_ID" for w in data["warnings"]))

        # 忽略目录
        ignored_map = {i["dir_name"]: i["reason"] for i in data["ignored"]}
        self.assertEqual(ignored_map.get("素材"), "NO_RECOGNIZED_PROJECT_FILES")
        self.assertIn(".hidden", ignored_map)

        # archive 工程
        arch = self._find(data, "proj_arch")
        self.assertEqual(arch["scope"], "archive")
        self.assertEqual(arch["cover"]["rel_path"], "export/arch.png")

        # artifact 字段契约与尺寸解析
        required = {
            "artifact_id", "project_id", "name", "rel_path", "role", "purpose",
            "entry_html", "source_revision", "render_revision", "format", "width",
            "height", "size_bytes", "mtime", "sha256", "verification_status", "media_id",
        }
        for proj in data["projects"]:
            for art in proj["artifacts"]:
                self.assertTrue(required.issubset(art.keys()), required - set(art.keys()))
                self.assertRegex(art["artifact_id"], r"^art_[0-9a-f]{12}$")
                self.assertEqual(art["project_id"], proj["project_id"])
        hero = [a for a in font["artifacts"] if a["rel_path"] == "export/hero.png"][0]
        self.assertEqual(hero["format"], "PNG")
        self.assertEqual((hero["width"], hero["height"]), (64, 48))
        self.assertEqual(hero["verification_status"], "legacy_unverified")
        self.assertEqual(hero["entry_html"], "src/index.html")
        vid_art = [a for a in video["artifacts"] if a["rel_path"] == "export/demo.mp4"][0]
        self.assertEqual(vid_art["format"], "MP4")
        self.assertEqual(vid_art["role"], "video")

        # 顶层 warnings 聚合含联接记录
        top_codes = {w["code"] for w in data["warnings"]}
        self.assertIn("JUNCTION_SKIPPED", top_codes)
        self.assertIn("BROKEN_LINK", top_codes)

    def test_projects_permission_denied_warning(self) -> None:
        with lock_directory(self.fx["locked_dir"]) as locked:
            if not locked:
                self.skipTest("无法取得目录独占句柄")
            data = self._projects()
        self.assertEqual(data["workspace_state"], "ok", "单目录权限异常不得拖垮整体")
        font = self._find(data, "proj_font")
        perm = [w for w in font["warnings"] if w["code"] == "PERMISSION_DENIED"]
        self.assertTrue(perm, f"应记录 PERMISSION_DENIED 警告: {font['warnings']}")
        self.assertIn("locked", perm[0]["message"])
        self.assertEqual(data["errors"], [])
        # 解锁后恢复正常，不再出现权限警告
        data2 = self._projects()
        font2 = self._find(data2, "proj_font")
        self.assertFalse([w for w in font2["warnings"] if w["code"] == "PERMISSION_DENIED"])

    def test_cover_priority_and_user_cover(self) -> None:
        data = self._projects()
        cov = self._find(data, "proj_cover_priority")
        self.assertEqual(cov["cover"]["rel_path"], "export/hero_approved.png")
        self.assertEqual(cov["cover_status"], "approved_hero")
        arts = {a["rel_path"]: a for a in cov["artifacts"]}
        self.assertEqual(arts["export/hero_approved.png"]["verification_status"], "approved")
        self.assertEqual(arts["export/hero_approved.png"]["purpose"], "hero")
        self.assertEqual(arts["export/quality.png"]["verification_status"], "quality_pass")
        self.assertEqual(cov["cover_artifact_id"], arts["export/hero_approved.png"]["artifact_id"])

        qual = self._find(data, "proj_quality")
        self.assertEqual(qual["cover"]["rel_path"], "export/quality.png")
        self.assertEqual(qual["cover_status"], "trusted_export")

        # 用户指定封面覆盖所有优先级
        st, res = req_json(self.base, "/api/projects/cover", method="POST", body={
            "project_id": cov["project_id"], "rel_path": "export/legacy_newer.png",
        })
        self.assertEqual(st, 200, res)
        self.assertTrue(res["ok"])
        self._wait_cover(cov["project_id"], "export/legacy_newer.png", "user_selected")
        # 清除用户封面 -> 回到 approved hero
        st, res = req_json(self.base, "/api/projects/cover", method="POST", body={
            "project_id": cov["project_id"], "rel_path": "",
        })
        self.assertEqual(st, 200, res)
        self._wait_cover(cov["project_id"], "export/hero_approved.png", "approved_hero")
        # 非法路径被拒绝
        st, res = req_json(self.base, "/api/projects/cover", method="POST", body={
            "project_id": cov["project_id"], "rel_path": "../../untrusted/secret.txt",
        })
        self.assertEqual(st, 403, res)

    def _wait_cover(self, project_id: str, rel_path: str, status: str) -> None:
        data = self._projects()
        proj = [p for p in data["projects"] if p["project_id"] == project_id][0]
        self.assertEqual(proj["cover"]["rel_path"], rel_path)
        self.assertEqual(proj["cover_status"], status)

    def test_thumb_cache_hit_and_errors(self) -> None:
        import io
        from PIL import Image

        data = self._projects()
        font = self._find(data, "proj_font")
        pid = font["project_id"]
        cache_dir = self.fx["thumb_cache"]
        if cache_dir.exists():
            shutil.rmtree(cache_dir, ignore_errors=True)
        q = urllib.parse.urlencode({"project_id": pid, "rel": "export/hero.png", "w": "32"})
        st, headers, body1 = req_bytes(self.base, f"/api/thumb?{q}")
        self.assertEqual(st, 200, body1[:200])
        self.assertEqual(headers.get("Content-Type"), "image/jpeg")
        self.assertEqual(headers.get("X-Thumb-Cache"), "miss")
        key1 = headers.get("X-Thumb-Key")
        self.assertRegex(key1 or "", r"^[0-9a-f]{64}$")
        self.assertTrue(body1.startswith(b"\xff\xd8"))
        with Image.open(io.BytesIO(body1)) as im:
            self.assertEqual(im.format, "JPEG")
            self.assertEqual(im.size, (32, 24))
        cache_files = [p for p in cache_dir.iterdir() if p.is_file()]
        self.assertEqual(len(cache_files), 1, cache_files)
        mtime_ns = cache_files[0].stat().st_mtime_ns
        size_bytes = cache_files[0].stat().st_size

        # 二次请求命中缓存，不重新解码/不改写缓存文件
        st2, headers2, body2 = req_bytes(self.base, f"/api/thumb?{q}")
        self.assertEqual(st2, 200)
        self.assertEqual(headers2.get("X-Thumb-Cache"), "hit")
        self.assertEqual(headers2.get("X-Thumb-Key"), key1)
        self.assertEqual(body2, body1)
        self.assertEqual(cache_files[0].stat().st_mtime_ns, mtime_ns)
        self.assertEqual(cache_files[0].stat().st_size, size_bytes)
        self.assertEqual(len([p for p in cache_dir.iterdir() if p.is_file()]), 1)

        # 源文件 mtime 指纹变化 -> 新缓存 key，重新生成
        src = self.fx["ws"] / "proj_font" / "export" / "hero.png"
        stt = src.stat()
        os.utime(src, ns=(stt.st_atime_ns + 10**9, stt.st_mtime_ns + 10**9))
        st3, headers3, _ = req_bytes(self.base, f"/api/thumb?{q}")
        self.assertEqual(st3, 200)
        self.assertEqual(headers3.get("X-Thumb-Cache"), "miss")
        self.assertNotEqual(headers3.get("X-Thumb-Key"), key1)
        self.assertEqual(len([p for p in cache_dir.iterdir() if p.is_file()]), 2)

        # 错误态
        st, err = req_json(self.base, "/api/thumb?project_id=proj_000000000000&rel=export/hero.png")
        self.assertEqual(st, 404)
        self.assertEqual(err.get("error"), "PROJECT_NOT_FOUND")
        q_trav = urllib.parse.urlencode({"project_id": pid, "rel": "../proj_rootimg/poster.png"})
        st, err = req_json(self.base, f"/api/thumb?{q_trav}")
        self.assertEqual(st, 403)
        self.assertEqual(err.get("error"), "PATH_NOT_ALLOWED")
        q_missing = urllib.parse.urlencode({"project_id": pid, "rel": "export/nope.png"})
        st, err = req_json(self.base, f"/api/thumb?{q_missing}")
        self.assertEqual(st, 404)
        self.assertEqual(err.get("error"), "FILE_NOT_FOUND")
        q_html = urllib.parse.urlencode({"project_id": pid, "rel": "src/index.html"})
        st, err = req_json(self.base, f"/api/thumb?{q_html}")
        self.assertEqual(st, 415)
        self.assertEqual(err.get("error"), "UNSUPPORTED_FORMAT")

    def test_trusted_static_junction_and_traversal(self) -> None:
        # 正例：受信字体联接只读访问
        st, headers, body = req_bytes(self.base, "/workspace/proj_font/src/fonts/demo-font/Demo.ttf")
        self.assertEqual(st, 200)
        self.assertEqual(body, b"FAKEFONT-DATA-V231")
        self.assertIn("font", headers.get("Content-Type", "").lower())
        # 正例：受信 vendor 脚本联接
        st, headers, body = req_bytes(self.base, "/workspace/proj_font/src/vendor/demo.js")
        self.assertEqual(st, 200)
        self.assertIn(b"__ARTBOARD_VENDOR__", body)
        # 正例：普通工程内文件与 active root 文件
        st, _, body = req_bytes(self.base, "/workspace/proj_rootimg/poster.png")
        self.assertEqual(st, 200)
        self.assertTrue(body.startswith(b"\x89PNG"))
        st, _, body = req_bytes(self.base, "/project/export/act.png")
        self.assertEqual(st, 200)
        # 反例：联接指向非受信外部目录 -> 403
        st, _, _ = req_bytes(self.base, "/workspace/proj_font/src/outside/secret.txt")
        self.assertEqual(st, 403)
        # 反例：路径穿越（原始请求行，避免客户端规范化）
        for raw in (
            "/workspace/proj_font/../proj_rootimg/poster.png",
            "/workspace/proj_rootimg/%2e%2e/proj_font/export/hero.png",
            "/workspace/proj_rootimg/..%2fproj_font%2fexport%2fhero.png",
            "/project/../ws/proj_rootimg/poster.png",
            "/workspace/proj_font/src/outside/..%2f..%2funtrusted/secret.txt",
        ):
            st, _, _ = req_raw_port(self.port, raw)
            self.assertEqual(st, 403, f"traversal should be 403: {raw}")

    def test_gallery_compat(self) -> None:
        st, gal = req_json(self.base, "/api/gallery")
        self.assertEqual(st, 200)
        self.assertTrue(gal["ok"])
        self.assertEqual(gal["workspace_state"], "ok")
        self.assertGreaterEqual(gal["count"], 10)
        self.assertGreaterEqual(len(gal["items"]), 10)
        urls = {it["url"] for it in gal["items"]}
        self.assertIn("/project/export/act.png", urls)
        self.assertIn("/workspace/proj_font/export/hero.png", urls)


class TestS1HandshakeReviewNotReady(unittest.TestCase):
    def test_review_station_never_falsely_ready(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="artboard_s1_noreview_"))
        proc = None
        try:
            proj = tmp / "proj"
            (proj / "src").mkdir(parents=True)
            (proj / "export").mkdir()
            (proj / "project.json").write_text(json.dumps({"title": "No Review"}), encoding="utf-8")
            (proj / "src" / "index.html").write_text("<!doctype html><html><body>x</body></html>", encoding="utf-8")
            make_png(proj / "export" / "a.png")
            port = free_port()
            base = f"http://127.0.0.1:{port}"
            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
                       ARTBOARD_BUILD_ID="testbuild123")
            proc = subprocess.Popen(
                [
                    sys.executable, "-B", str(STUDIO_SERVER),
                    "--root", str(proj), "--port", str(port), "--review-port", "0",
                    "--no-review-station", "--archive", str(tmp / "no_archive"),
                    "--index-path", str(tmp / "index.json"),
                    "--thumb-cache", str(tmp / "thumbs"), "--no-open",
                ],
                cwd=str(proj), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env=env, creationflags=CREATE_NO_WINDOW,
            )
            wait_ready(base, proc)
            st, health = req_json(base, "/api/health")
            self.assertEqual(st, 200)
            hs = health["handshake"]
            self.assertEqual(hs["build_id"], "testbuild123")
            rs = hs["capabilities"]["review_station"]
            self.assertIs(rs["ready"], False)
            self.assertEqual(rs["port"], 0)
            self.assertEqual(rs["url"], "")
            self.assertTrue(rs["error"])
            st, info = req_json(base, "/api/info")
            self.assertEqual(st, 200)
            self.assertEqual(info["review_station_port"], 0)
            self.assertEqual(info["review_station_url"], "")
            self.assertIs(info["handshake"]["capabilities"]["review_station"]["ready"], False)
        finally:
            stop_proc(proc)
            remove_tree(tmp)


class TestS1ScanIdentityUnit(unittest.TestCase):
    """in-process 单元测试：根不可读、跨根稳定身份、移动重连、重复 ID、缩略图解码计数。"""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="artboard_s1_unit_"))
        self.addCleanup(remove_tree, self.tmp)

    def _mk_project(self, path: Path, with_index: bool = True) -> None:
        path.mkdir(parents=True, exist_ok=True)
        (path / "project.json").write_text(json.dumps({"title": path.name}), encoding="utf-8")
        if with_index:
            (path / "src").mkdir(exist_ok=True)
            (path / "src" / "index.html").write_text("<!doctype html><html><body>x</body></html>", encoding="utf-8")
        (path / "export").mkdir(exist_ok=True)
        make_png(path / "export" / "a.png", (40, 30))

    def test_root_unreadable_structured(self) -> None:
        root = self.tmp / "locked_root"
        self._mk_project(root)
        index = ss.StudioIndex(self.tmp / "idx" / "index.json")
        with lock_directory(root) as locked:
            if not locked:
                self.skipTest("无法取得目录独占句柄")
            res = ss.scan_workspace(root, None, None, index=index)
        self.assertEqual(res["workspace_state"], "root_unreadable")
        self.assertTrue(res["ok"])
        self.assertTrue(res["errors"])
        self.assertEqual(res["errors"][0]["code"], "ROOT_UNREADABLE")
        self.assertIn("dir_name", res["errors"][0])
        self.assertIn("message", res["errors"][0])

    def test_empty_workspace_state(self) -> None:
        empty = self.tmp / "empty"
        empty.mkdir()
        res = ss.scan_workspace(empty, empty, None, index=ss.StudioIndex(self.tmp / "idx2.json"))
        self.assertEqual(res["workspace_state"], "empty")
        self.assertEqual(res["projects"], [])
        self.assertEqual(res["errors"], [])

    def test_identity_stable_across_active_workspace_archive_and_relocation(self) -> None:
        parent = self.tmp / "parent"
        proj = parent / "proj_old"
        self._mk_project(proj)
        (proj / "export" / "a.png").write_bytes(b"PNG-FAKE-BYTES" * 10)
        before_json = (proj / "project.json").read_text(encoding="utf-8")
        index = ss.StudioIndex(self.tmp / "idx" / "index.json")
        other = self.tmp / "other"
        other.mkdir()

        r1 = ss.scan_workspace(proj, None, None, index=index)
        id1 = r1["projects"][0]["project_id"]
        self.assertEqual(r1["projects"][0]["scope"], "active")
        self.assertEqual(r1["projects"][0]["identity_source"], "derived_path")

        r2 = ss.scan_workspace(other, parent, None, index=index)
        p2 = [p for p in r2["projects"] if p["dir_name"] == "proj_old"][0]
        self.assertEqual(p2["project_id"], id1)
        self.assertEqual(p2["scope"], "workspace")

        r3 = ss.scan_workspace(other, None, parent, index=index)
        p3 = [p for p in r3["projects"] if p["dir_name"] == "proj_old"][0]
        self.assertEqual(p3["project_id"], id1)
        self.assertEqual(p3["scope"], "archive")

        # 旧工程原目录绝不被写回 project_id
        self.assertEqual((proj / "project.json").read_text(encoding="utf-8"), before_json)
        self.assertNotIn("project_id", json.loads(before_json))

        # 索引持久化 project_id / canonical_path / fingerprint
        ent = index.get(id1)
        self.assertIsNotNone(ent)
        self.assertEqual(ent["canonical_path"], ss.canonical_project_path(proj))
        self.assertTrue(ent["fingerprint"])

        # 移动工程目录（旧路径不存在）-> 指纹辅助重连沿用原 project_id
        moved_parent = self.tmp / "moved_parent"
        moved_parent.mkdir()
        moved = moved_parent / "proj_old"
        os.rename(proj, moved)
        r4 = ss.scan_workspace(other, moved_parent, None, index=index)
        p4 = [p for p in r4["projects"] if p["dir_name"] == "proj_old"][0]
        self.assertEqual(p4["project_id"], id1)
        self.assertEqual(p4["identity_source"], "relocated")

    def test_declared_project_id_and_duplicate(self) -> None:
        ws = self.tmp / "ws"
        new_id = "proj_0123456789ab"
        a = ws / "copy_a"
        b = ws / "copy_b"
        for p in (a, b):
            self._mk_project(p)
            pj = {"title": p.name, "project_id": new_id}
            (p / "project.json").write_text(json.dumps(pj), encoding="utf-8")
        now = time.time() + 100
        os.utime(a, (now, now))
        os.utime(b, (now - 60, now - 60))
        index = ss.StudioIndex(self.tmp / "idx" / "index.json")
        res = ss.scan_workspace(self.tmp / "other_empty", ws, None, index=index)
        pa = [p for p in res["projects"] if p["dir_name"] == "copy_a"][0]
        pb = [p for p in res["projects"] if p["dir_name"] == "copy_b"][0]
        self.assertEqual(pa["project_id"], new_id)
        self.assertEqual(pa["identity_source"], "project_json")
        self.assertNotEqual(pb["project_id"], new_id)
        self.assertEqual(pb["identity_source"], "duplicate_derived")
        self.assertTrue(any(w["code"] == "DUPLICATE_PROJECT_ID" for w in pb["warnings"]))
        self.assertTrue(any(w["code"] == "DUPLICATE_PROJECT_ID" for w in res["warnings"]))
        # 再次扫描稳定：后者仍是派生 ID，不翻转
        res2 = ss.scan_workspace(self.tmp / "other_empty", ws, None, index=index)
        ids2 = {p["dir_name"]: p["project_id"] for p in res2["projects"]}
        self.assertEqual(ids2["copy_a"], new_id)
        self.assertEqual(ids2["copy_b"], pb["project_id"])

    def test_thumb_inprocess_no_redecode(self) -> None:
        src = self.tmp / "img.png"
        make_png(src, (80, 60))
        cache = self.tmp / "thumbs"
        before_decodes = ss.THUMB_STATS["decodes"]
        before_hits = ss.THUMB_STATS["cache_hits"]
        r1 = ss.get_or_build_thumbnail(src, "proj_0123456789ab", "export/img.png", 40, cache)
        self.assertEqual(r1["cache"], "miss")
        self.assertEqual(ss.THUMB_STATS["decodes"], before_decodes + 1)
        r2 = ss.get_or_build_thumbnail(src, "proj_0123456789ab", "export/img.png", 40, cache)
        self.assertEqual(r2["cache"], "hit")
        self.assertEqual(r2["key"], r1["key"])
        self.assertEqual(ss.THUMB_STATS["decodes"], before_decodes + 1, "命中缓存不得重新解码")
        self.assertEqual(ss.THUMB_STATS["cache_hits"], before_hits + 1)
        # 文件内容大小/mtime_ns 变化 -> 新 key
        stt = src.stat()
        os.utime(src, ns=(stt.st_atime_ns + 5 * 10**9, stt.st_mtime_ns + 5 * 10**9))
        r3 = ss.get_or_build_thumbnail(src, "proj_0123456789ab", "export/img.png", 40, cache)
        self.assertEqual(r3["cache"], "miss")
        self.assertNotEqual(r3["key"], r1["key"])
        self.assertEqual(ss.THUMB_STATS["decodes"], before_decodes + 2)


def snapshot_workspace_readonly(root: Path) -> dict:
    """不跟随 junction 的真实工作区快照：rel -> [size, mtime_ns, sha256]。"""
    files: dict[str, list] = {}
    dirs: dict[str, bool] = {}
    for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        kept = []
        for d in sorted(dirnames):
            full = os.path.join(current, d)
            rel = os.path.relpath(full, root).replace("\\", "/")
            link = ss.is_link_path(full)
            dirs[rel] = link
            if link:
                continue
            kept.append(d)
        dirnames[:] = kept
        for fn in sorted(filenames):
            full = os.path.join(current, fn)
            rel = os.path.relpath(full, root).replace("\\", "/")
            try:
                st = os.stat(full)
                h = hashlib.sha256()
                with open(full, "rb") as f:
                    for chunk in iter(lambda: f.read(1 << 20), b""):
                        h.update(chunk)
                files[rel] = [int(st.st_size), int(st.st_mtime_ns), h.hexdigest()]
            except OSError as exc:
                files[rel] = ["ERROR", str(exc)]
    digest = hashlib.sha256(json.dumps(files, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    dir_digest = hashlib.sha256(json.dumps(dirs, sort_keys=True).encode("utf-8")).hexdigest()
    return {
        "files": files,
        "dirs": dirs,
        "file_count": len(files),
        "total_bytes": sum(v[0] for v in files.values() if isinstance(v[0], int)),
        "dir_count": len(dirs),
        "digest": digest,
        "dir_digest": dir_digest,
    }


class TestS1RealWorkspaceReadOnly(unittest.TestCase):
    """对真实 C:\\Users\\Administrator\\artboard-studio 做只读离线扫描并输出真值证据。"""

    def test_real_workspace_readonly_truth(self) -> None:
        if not REAL_WORKSPACE.is_dir():
            self.skipTest("真实工作区不存在")
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        truth_path = EVIDENCE_DIR / "workspace_truth_verification.json"
        index_path = EVIDENCE_DIR / "_real_workspace_index.json"
        if index_path.exists():
            index_path.unlink()

        before = snapshot_workspace_readonly(REAL_WORKSPACE)
        index = ss.StudioIndex(index_path)
        t0 = time.time()
        result = ss.scan_workspace(REAL_WORKSPACE / "demo-test", REAL_WORKSPACE, None, index=index)
        elapsed_ms = int((time.time() - t0) * 1000)
        after = snapshot_workspace_readonly(REAL_WORKSPACE)

        diffs = {
            "added": sorted(set(after["files"]) - set(before["files"])),
            "removed": sorted(set(before["files"]) - set(after["files"])),
            "changed": sorted(
                rel for rel in set(before["files"]) & set(after["files"])
                if before["files"][rel] != after["files"][rel]
            ),
        }
        unchanged = (
            before["digest"] == after["digest"]
            and before["dir_digest"] == after["dir_digest"]
            and not diffs["added"] and not diffs["removed"] and not diffs["changed"]
        )

        projects_by_dir = {p["dir_name"]: p for p in result["projects"]}
        ignored_by_dir = {i["dir_name"]: i["reason"] for i in result["ignored"]}
        top_level_dirs: list[dict] = []
        for entry in sorted(REAL_WORKSPACE.iterdir(), key=lambda e: e.name):
            if not entry.is_dir():
                top_level_dirs.append({
                    "name": entry.name, "kind": "file", "classification": "non_directory",
                })
                continue
            link = ss.is_link_path(entry)
            if link:
                top_level_dirs.append({
                    "name": entry.name, "kind": "dir", "classification": "skipped_link",
                })
                continue
            proj = projects_by_dir.get(entry.name)
            if proj is not None:
                top_level_dirs.append({
                    "name": entry.name,
                    "kind": "dir",
                    "classification": "project",
                    "scope": proj["scope"],
                    "project_id": proj["project_id"],
                    "identity_source": proj.get("identity_source", ""),
                    "title": proj["name"],
                    "final_count": proj["final_count"],
                    "asset_count": proj["asset_count"],
                    "engineering_count": proj["engineering_count"],
                    "video_count": proj["video_count"],
                    "cover": {
                        "rel_path": proj["cover"]["rel_path"] if proj.get("cover") else None,
                        "url": proj["cover"]["url"] if proj.get("cover") else None,
                    },
                    "cover_status": proj["cover_status"],
                    "ignored_reason": None,
                    "warnings": [
                        {"code": w["code"], "message": w["message"]} for w in proj["warnings"]
                    ],
                })
            else:
                top_level_dirs.append({
                    "name": entry.name,
                    "kind": "dir",
                    "classification": "ignored",
                    "ignored_reason": ignored_by_dir.get(entry.name, "UNKNOWN"),
                    "warnings": [],
                })

        warning_codes: dict[str, int] = {}
        for w in result["warnings"]:
            warning_codes[w["code"]] = warning_codes.get(w["code"], 0) + 1

        truth = {
            "schema": "artboard_workspace_truth_verification/v1",
            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "run_id": "run-20261219-v231",
            "task_id": "S1",
            "mode": "read_only_offline_scan",
            "workspace_root": str(REAL_WORKSPACE),
            "active_root": str(REAL_WORKSPACE / "demo-test"),
            "index_path": str(index_path),
            "scan_elapsed_ms": elapsed_ms,
            "workspace_state": result["workspace_state"],
            "totals": {
                "projects": len(result["projects"]),
                "ignored": len(result["ignored"]),
                "warnings": len(result["warnings"]),
                "errors": len(result["errors"]),
                "warning_codes": warning_codes,
                "top_level_dirs": sum(1 for t in top_level_dirs if t["kind"] == "dir"),
            },
            "top_level_dirs": top_level_dirs,
            "projects": [
                {
                    "project_id": p["project_id"],
                    "dir_name": p["dir_name"],
                    "scope": p["scope"],
                    "name": p["name"],
                    "root_path": p["root_path"],
                    "canonical_path": p["canonical_path"],
                    "fingerprint": p["fingerprint"],
                    "identity_source": p.get("identity_source", ""),
                    "final_count": p["final_count"],
                    "asset_count": p["asset_count"],
                    "engineering_count": p["engineering_count"],
                    "video_count": p["video_count"],
                    "cover": {
                        "rel_path": p["cover"]["rel_path"] if p.get("cover") else None,
                        "name": p["cover"]["name"] if p.get("cover") else None,
                        "url": p["cover"]["url"] if p.get("cover") else None,
                    },
                    "cover_status": p["cover_status"],
                    "cover_artifact_id": p["cover_artifact_id"],
                    "warnings": p["warnings"],
                    "artifact_count": len(p["artifacts"]),
                    "finals": [e["rel_path"] for e in p["finals"]],
                }
                for p in result["projects"]
            ],
            "ignored": result["ignored"],
            "errors": result["errors"],
            "warnings": result["warnings"],
            "snapshot_verification": {
                "unchanged": unchanged,
                "file_count_before": before["file_count"],
                "file_count_after": after["file_count"],
                "total_bytes_before": before["total_bytes"],
                "total_bytes_after": after["total_bytes"],
                "dir_count_before": before["dir_count"],
                "dir_count_after": after["dir_count"],
                "digest_before": before["digest"],
                "digest_after": after["digest"],
                "dir_digest_before": before["dir_digest"],
                "dir_digest_after": after["dir_digest"],
                "diffs": diffs,
            },
        }
        truth_path.write_text(json.dumps(truth, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # 断言真实工作区扫描真值与零写入
        self.assertTrue(unchanged, f"扫描前后原目录发生变化: {diffs}")
        self.assertTrue(truth_path.is_file())
        self.assertEqual(result["workspace_state"], "ok")
        self.assertEqual(result["errors"], [])
        self.assertEqual(len(result["projects"]), 9, [p["dir_name"] for p in result["projects"]])
        self.assertEqual(ignored_by_dir.get("素材"), "NO_RECOGNIZED_PROJECT_FILES")
        self.assertIn("demo-test", projects_by_dir)
        demo = projects_by_dir["demo-test"]
        self.assertEqual(demo["scope"], "active")
        self.assertIsNone(demo["cover"])
        self.assertEqual(demo["cover_status"], "none")
        # 含联接的 8 个目录（demo-test + 7 个 workspace 工程）应成功扫描并记录 JUNCTION_SKIPPED
        for name in projects_by_dir:
            p = projects_by_dir[name]
            has_links = name != "v230-gemini-acg-showcase"
            if has_links:
                self.assertTrue(any(w["code"] == "JUNCTION_SKIPPED" for w in p["warnings"]), name)
            for coll in (p["finals"], p["assets"], p["engineering"], p["videos"]):
                for ent in coll:
                    self.assertNotIn(".cc-switch", ent["rel_path"])
                    self.assertNotIn("INTRO.md", ent["rel_path"])
        self.assertEqual(warning_codes.get("JUNCTION_SKIPPED", 0), 16)
        self.assertEqual(warning_codes.get("BROKEN_LINK", 0), 0)
        self.assertEqual(warning_codes.get("PERMISSION_DENIED", 0), 0)
        showcase = projects_by_dir["v230-gemini-acg-showcase"]
        self.assertEqual(showcase["cover"]["rel_path"], "export/case5_title_specimen_2x.png")
        self.assertEqual(showcase["cover_status"], "legacy_unverified")
        for p in result["projects"]:
            if p.get("cover"):
                self.assertIsNone(ss.COVER_EXCLUDE_RE.search(p["cover"]["rel_path"]), p["cover"]["rel_path"])
        dir_levels = [t for t in top_level_dirs if t["kind"] == "dir"]
        self.assertEqual(len(dir_levels), 10)
