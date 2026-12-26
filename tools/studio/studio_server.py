#!/usr/bin/env python3
"""Artboard Studio — 统一独立工作台后端服务（V2.3.0）。

单进程纯 Python 标准库 HTTP + SSE 服务，统一承载：
  1. 项目制成品画廊（Miora 式排布：外层仅展示成品图，点进项目查看排布成品 + 收纳素材/工程）
  2. 轻编辑审阅台（iframe + Moveable + 图层顺序管理 + 乐观锁写回 + Undo + quick_render）
  3. Agent 可视化批注（点标 Pin / 框选 Box / 元素位移目标 Move Target，持久化 review/annotations.json）
  4. 3D 材质台（完整挂载 /api/manifest、/api/save-preset、/presets、/demo、/vendor，支持谷子+海报+包装全品类载体）
  5. 动画审片台（统一挂载审片元数据与意见能力，无需独立启动）
  6. 微信公众号一键复制桥（手机端宽度实时预览 + 富文本一键复制直贴公众号后台）
  7. Artboard 设置与全链路连通中心（_config.py 全部 25 项配置：18 项既有 + 7 项可选 OmniSVG AI 矢量引擎 + MCP/Agent/浏览器扩展/原生托盘状态）
  8. 原生剪贴板 CF_HDROP 导出（一键复制真实文件对象，Ctrl+V 直发微信/企业微信/QQ/文件夹）
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import http.client
import io
import uuid
import collections
import ctypes
import datetime
import json
import mimetypes
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

STUDIO_DIR = Path(__file__).resolve().parent
DIST_DIR = STUDIO_DIR / "dist"
REPO_ROOT = STUDIO_DIR.parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
MAT_VIEWER_DIR = REPO_ROOT / "tools" / "material-viewer"
REVIEW_STATION_DIR = REPO_ROOT / "tools" / "review-station"
ASSET_BRIDGE_DIR = REPO_ROOT / "tools" / "asset-bridge"
TRAY_DIR = REPO_ROOT / "tools" / "studio-tray"
VENDOR_DIR = REPO_ROOT / "vendor"
DEFAULT_ARCHIVE = Path("D:/Github/_research/artboard_showcase_archive")
DEFAULT_STUDIO_WORKSPACE = Path("C:/Users/Administrator/artboard-studio")
LOOPBACK = "127.0.0.1"
TRAY_PORT = 8891

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

if str(STUDIO_DIR) not in sys.path:
    sys.path.insert(0, str(STUDIO_DIR))
import _artifact_registry as registry
import _config as cfg_mod  # noqa: E402
import _runtime as runtime_mod  # noqa: E402
import studio_scan as scan_mod  # noqa: E402
import annotations as ann_mod  # noqa: E402
import patch as patch_mod  # noqa: E402

PRODUCT_VERSION = scan_mod.PRODUCT_VERSION
API_PROTOCOL = scan_mod.API_PROTOCOL
TRAY_PROTOCOL = scan_mod.TRAY_PROTOCOL

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}
ENG_EXTS = {".html", ".htm", ".json", ".svg", ".css", ".js", ".py", ".md"}
ASSET_DIR_NAMES = {"assets", "asset", "img", "imgs", "images", "image", "素材", "raw", "refs", "ref", "work", "tmp", "temp", "cutout", "cutouts"}
FINAL_DIR_NAMES = {"export", "exports", "output", "outputs", "final", "finals", "dist", "deliverables", "成品"}
IGNORE_DIR_NAMES = {".git", ".artboard_checkpoints", "node_modules", "__pycache__", ".venv", "venv"}

MIME_EXTRA = {
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".ttc": "font/collection",
    ".webp": "image/webp",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
}


def _local_url(port: int, path: str = "/") -> str:
    return "http" + "://" + f"{LOOPBACK}:{port}{path}"


class SSEBroker:
    def __init__(self, maxlen: int = 30) -> None:
        self._lock = threading.Lock()
        self._subs: set[queue.Queue[dict[str, Any]]] = set()
        self._history: collections.deque[dict[str, Any]] = collections.deque(maxlen=maxlen)

    def subscribe(self) -> tuple[queue.Queue[dict[str, Any]], list[dict[str, Any]]]:
        q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=64)
        with self._lock:
            self._subs.add(q)
            hist = list(self._history)
        return q, hist

    def unsubscribe(self, q: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subs.discard(q)

    def publish(self, event: dict[str, Any]) -> dict[str, Any]:
        ev = dict(event)
        ev.setdefault("ts", datetime.datetime.now(datetime.timezone.utc).isoformat())
        with self._lock:
            self._history.append(ev)
            subs = list(self._subs)
        for q in subs:
            try:
                q.put_nowait(ev)
            except queue.Full:
                pass
        return ev


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.{time.time_ns()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def _guess_mime(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in MIME_EXTRA:
        return MIME_EXTRA[ext]
    mt, _ = mimetypes.guess_type(str(path))
    return mt or "application/octet-stream"


def _safe_under(base: Path, rel: str) -> Path | None:
    """严格 base 边界 + 受信只读字体/vendor 根白名单；穿越或非受信目录返回 None(403)。"""
    return scan_mod.safe_under(base, rel)


def _delete_path_safe(target: Path) -> str:
    """优先将文件或目录移入 Windows 回收站，不可用时回退为直接删除。"""
    import shutil
    import stat

    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class SHFILEOPSTRUCTW(ctypes.Structure):
                _fields_ = [
                    ("hwnd", wintypes.HWND),
                    ("wFunc", wintypes.UINT),
                    ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_uint16),
                    ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p),
                    ("lpszProgressTitle", wintypes.LPCWSTR),
                ]

            op = SHFILEOPSTRUCTW()
            op.hwnd = None
            op.wFunc = 3  # FO_DELETE
            op.pFrom = str(target) + "\0\0"
            op.pTo = None
            # FOF_SILENT(0x04) | FOF_NOCONFIRMATION(0x10) | FOF_ALLOWUNDO(0x40) | FOF_NOERRORUI(0x0400)
            op.fFlags = 0x0454
            rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
            if rc == 0 and not op.fAnyOperationsAborted and not target.exists():
                return "recycle_bin"
        except Exception:
            pass

    def _on_rm_error(func, path, _exc_info):
        try:
            os.chmod(path, stat.S_IWRITE)
            func(path)
        except Exception:
            raise

    if target.is_dir():
        shutil.rmtree(target, onerror=_on_rm_error)
    elif target.exists():
        os.chmod(target, stat.S_IWRITE)
        target.unlink()
    return "permanent"


def _run_py_json(script_name: str, args: list[str], cwd: Path, timeout: int = 90) -> tuple[int, dict[str, Any]]:
    script = SCRIPTS_DIR / script_name
    if not script.is_file():
        return 1, {"ok": False, "error": f"SCRIPT_NOT_FOUND: {script_name}"}
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(
            [sys.executable, str(script), *args],
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return 124, {"ok": False, "error": f"TIMEOUT: {script_name}"}
    out = (proc.stdout or "").strip()
    data: dict[str, Any] = {}
    if out:
        for line in reversed(out.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    data = json.loads(line)
                    break
                except Exception:
                    pass
        if not data:
            try:
                data = json.loads(out)
            except Exception:
                data = {"ok": proc.returncode == 0, "raw_stdout": out[-1200:]}
    else:
        data = {"ok": proc.returncode == 0}
    if proc.stderr and not data.get("ok"):
        data.setdefault("stderr", proc.stderr[-800:])
    data.setdefault("returncode", proc.returncode)
    return proc.returncode, data


def _detect_canvas_size(root: Path, html_p: Path | None = None) -> tuple[int, int]:
    target = html_p if (html_p is not None and html_p.is_file()) else (root / "src" / "index.html")
    if target.is_file():
        txt = target.read_text(encoding="utf-8", errors="ignore")
        mw = re.search(r"width\s*:\s*(\d{3,4})px", txt)
        mh = re.search(r"height\s*:\s*(\d{3,4})px", txt)
        if mw and mh:
            return int(mw.group(1)), int(mh.group(1))
        mvb = re.search(r'viewBox\s*=\s*["\']\s*0\s+0\s+(\d{2,4})\s+(\d{2,4})', txt)
        if mvb:
            return int(mvb.group(1)), int(mvb.group(2))
    st = _read_json(root / "artboard_state.json", {})
    if isinstance(st, dict) and st.get("w") and st.get("h"):
        return int(st["w"]), int(st["h"])
    pj = _read_json(root / "project.json", {})
    if isinstance(pj, dict):
        if pj.get("width") and pj.get("height"):
            return int(pj["width"]), int(pj["height"])
    return 1080, 1440


def _copy_file_to_windows_clipboard(file_path: Path) -> tuple[bool, str]:
    """Write real file handle (CF_HDROP) onto the Windows clipboard via Win32 ctypes."""
    if os.name != "nt":
        return False, "CF_HDROP 剪贴板仅支持 Windows"
    if not file_path.is_file():
        return False, f"文件不存在：{file_path}"
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        CF_HDROP = 15
        GMEM_MOVEABLE = 0x0002
        GMEM_ZEROINIT = 0x0040

        path_str = str(file_path.resolve()) + "\0\0"
        path_bytes = path_str.encode("utf-16-le")
        header = struct.pack("<IiiII", 20, 0, 0, 0, 1)
        payload = header + path_bytes

        kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        user32.OpenClipboard.argtypes = [ctypes.c_void_p]
        user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        user32.SetClipboardData.restype = ctypes.c_void_p

        hglobal = kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, len(payload))
        if not hglobal:
            return False, "GlobalAlloc 失败"
        ptr = kernel32.GlobalLock(hglobal)
        if not ptr:
            return False, "GlobalLock 失败"
        ctypes.memmove(ptr, payload, len(payload))
        kernel32.GlobalUnlock(hglobal)

        opened = False
        for _ in range(5):
            if user32.OpenClipboard(None):
                opened = True
                break
            time.sleep(0.03)
        if not opened:
            return False, "无法打开系统剪贴板"
        try:
            user32.EmptyClipboard()
            res = user32.SetClipboardData(CF_HDROP, hglobal)
            if not res:
                return False, "SetClipboardData(CF_HDROP) 失败"
        finally:
            user32.CloseClipboard()
        return True, str(file_path.resolve())
    except Exception as exc:
        return False, str(exc)


def _classify_project_dir(proj_dir: Path, mount_prefix: str, base_for_mount: Path, scope: str) -> dict[str, Any] | None:
    """Backward-compatible wrapper：委托给 studio_scan 剪枝扫描实现。"""
    return scan_mod.classify_project_dir(proj_dir, mount_prefix, base_for_mount, scope)


def _scan_projects(root: Path, workspace_dir: Path | None, archive_dir: Path | None) -> list[dict[str, Any]]:
    """Backward-compatible wrapper：返回工程列表（结构化字段见 scan_mod.scan_workspace）。"""
    return scan_mod.scan_workspace(root, workspace_dir, archive_dir)["projects"]


def _load_material_manifest(root: Path, query: dict[str, list[str]]) -> dict[str, Any]:
    """Build a valid 3D Material Lab manifest for /api/manifest."""
    req_image = (query.get("image") or [""])[0].strip()
    req_carrier = (query.get("carrier") or [""])[0].strip()
    req_title = (query.get("title") or [""])[0].strip()

    if req_image:
        return {
            "ok": True,
            "version": 1,
            "title": req_title or Path(urllib.parse.unquote(req_image)).stem,
            "carrier": req_carrier or "poster_print",
            "background": "#0b0d13",
            "layers": [
                {
                    "id": "artwork-main",
                    "index": 0,
                    "name": "Primary Artwork",
                    "nameZh": "主画面印刷层",
                    "url": req_image,
                    "thumb": req_image,
                    "z": 0.0,
                    "material": "matte-paper",
                    "opacity": 1.0,
                    "strength": 0.65,
                    "metalness": 0.12,
                    "scale": 1.0,
                    "relief": 0.28,
                    "visible": True,
                    "metal": "champagne",
                    "processOptions": {},
                    "mask": None,
                }
            ],
        }

    if (root / "layers.json").is_file():
        try:
            if str(MAT_VIEWER_DIR) not in sys.path:
                sys.path.insert(0, str(MAT_VIEWER_DIR))
            import viewer_server as mv  # type: ignore
            data, base, source = mv._load_raw(str(root / "layers.json"))
            norm = mv._normalize(data, base, source)
            norm["ok"] = True
            return norm
        except Exception:
            pass

    for sub in ("export", "output"):
        d = root / sub
        if d.is_dir():
            imgs = sorted(
                [p for p in d.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS],
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if imgs:
                rel = imgs[0].resolve().relative_to(root.resolve()).as_posix()
                url = f"/project/{urllib.parse.quote(rel)}"
                return _load_material_manifest(root, {"image": [url], "carrier": [req_carrier or "poster_print"], "title": [root.name]})

    demo_dir = MAT_VIEWER_DIR / "demo"
    demo_json = demo_dir / "layers.json"
    if not demo_json.is_file():
        gen_script = MAT_VIEWER_DIR / "gen_demo_layers.py"
        if gen_script.is_file():
            subprocess.run([sys.executable, str(gen_script)], cwd=str(MAT_VIEWER_DIR), capture_output=True, timeout=30)
    if demo_json.is_file():
        try:
            raw = _read_json(demo_json, {})
            out_layers = []
            raw_list = raw.get("layers") or []
            for idx, item in enumerate(raw_list):
                fname = item.get("file") or item.get("path") or ""
                if not fname:
                    continue
                url = f"/demo/{urllib.parse.quote(fname)}"
                out_layers.append({
                    "id": str(item.get("id") or f"layer-{idx}"),
                    "index": idx,
                    "name": str(item.get("name") or f"Layer {idx + 1}"),
                    "nameZh": str(item.get("nameZh") or item.get("name_zh") or ""),
                    "url": url,
                    "thumb": url,
                    "z": float(item.get("z", idx / max(1, len(raw_list) - 1))),
                    "material": str(item.get("material") or "matte-paper"),
                    "opacity": float(item.get("opacity", 1.0)),
                    "strength": float(item.get("strength", 0.7)),
                    "metalness": float(item.get("metalness", 0.5)),
                    "scale": float(item.get("scale", 1.0)),
                    "relief": float(item.get("relief", 0.3)),
                    "visible": bool(item.get("visible", True)),
                    "metal": str(item.get("metal") or "champagne"),
                    "processOptions": item.get("processOptions") or {},
                    "mask": f"/demo/{urllib.parse.quote(item['mask'])}" if item.get("mask") else None,
                })
            if out_layers:
                return {
                    "ok": True,
                    "version": raw.get("version", 1),
                    "title": str(raw.get("title") or "Artboard 3D 材质演示"),
                    "carrier": req_carrier or str(raw.get("carrier") or "ticket"),
                    "background": str(raw.get("background") or "#060814"),
                    "layers": out_layers,
                }
        except Exception as exc:
            return {"ok": False, "error": f"DEMO_LOAD_ERROR: {exc}"}

    return {"ok": False, "error": "NO_MATERIAL_LAYERS_AVAILABLE"}


def _probe_http_json(url: str, timeout: float = 0.45) -> dict[str, Any] | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        pass
    return None


def _start_embedded_review_server(root: Path, preferred_port: int = 8892) -> tuple[Any, int, Any, str]:
    """Start tools/review-station/review_server.py in-process on a daemon thread.

    Returns (review_module, actual_port, server, error); ready must be proven by a real ping.
    """
    if not (REVIEW_STATION_DIR / "review_server.py").is_file():
        return None, 0, None, "REVIEW_SERVER_SCRIPT_NOT_FOUND"
    try:
        if str(REVIEW_STATION_DIR) not in sys.path:
            sys.path.insert(0, str(REVIEW_STATION_DIR))
        import socketserver
        import review_server as rv  # type: ignore

        rv.set_paths(str(root.resolve()), "", "", "", 30, root.name)
        os.makedirs(rv.WORK, exist_ok=True)

        class _RVServer(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True
            request_queue_size = 128

        srv = None
        ports = (preferred_port, 0) if preferred_port else (0,)
        last_err = ""
        for p in ports:
            try:
                srv = _RVServer((LOOPBACK, p), rv.Handler)
                break
            except OSError as exc:
                last_err = str(exc)
                continue
        if srv is None:
            return None, 0, None, f"REVIEW_BIND_FAILED: {last_err}"
        actual_port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True, name="artboard-review-station")
        t.start()
        ping_url = f"http://{LOOPBACK}:{actual_port}/review_server.py?action=ping"
        ok = False
        for _ in range(10):
            probe = _probe_http_json(ping_url, timeout=0.4)
            if probe and probe.get("ok") and probe.get("pong"):
                ok = True
                break
            time.sleep(0.05)
        if not ok:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
            return None, 0, None, "REVIEW_PING_FAILED"
        return rv, actual_port, srv, ""
    except Exception as exc:  # noqa: BLE001
        return None, 0, None, f"REVIEW_START_FAILED: {type(exc).__name__}: {exc}"


class StudioState:
    def __init__(
        self,
        root: Path,
        workspace_dir: Path | None,
        archive_dir: Path | None,
        port: int = 8890,
        *,
        index_path: str | Path | None = None,
        thumb_cache_dir: str | Path | None = None,
        review_port: int = 8892,
        review_enabled: bool = True,
    ) -> None:
        _apply_config_env_override()
        self.root = root.resolve()
        self.workspace_dir = workspace_dir.resolve() if (workspace_dir and workspace_dir.is_dir()) else None
        self.extra_workspaces: list[Path] = _load_extra_workspaces()
        self.archive_dir = archive_dir.resolve() if (archive_dir and archive_dir.is_dir()) else None
        self.port = port
        self.tray_port = TRAY_PORT
        self.shutdown_token = ""
        self.drag_token = ""
        self.broker = SSEBroker()
        self.lock = threading.Lock()
        self.scan_lock = threading.Lock()
        self.index = scan_mod.StudioIndex(index_path)
        self.thumb_cache_dir = Path(thumb_cache_dir) if thumb_cache_dir else scan_mod.default_thumb_cache_dir()
        self.project_roots: dict[str, Path] = {}
        self.recent_errors: list[dict[str, Any]] = []
        self._recent_errors_lock = threading.Lock()
        self._recovered_roots: set[str] = set()
        self.recovery_reports: list[dict[str, Any]] = []
        self._recovery_lock = threading.Lock()
        self.tool_install_jobs: dict[str, dict[str, Any]] = {}
        self._install_lock = threading.Lock()
        self.tool_caps: dict[str, Any] = scan_mod.probe_tools()
        ffmpeg = self.tool_caps.get("ffmpeg", {})
        if ffmpeg.get("ready"):
            try:
                probe = subprocess.run([ffmpeg["path"], "-version"], capture_output=True, timeout=4,
                                       encoding="utf-8", errors="replace", check=True)
                match = re.match(r"ffmpeg version (\S+)", probe.stdout)
                if not match:
                    raise ValueError("invalid ffmpeg response")
                ffmpeg["version"] = match.group(1)
            except (OSError, subprocess.SubprocessError, ValueError):
                ffmpeg.update(ready=False, error="VERSION_PROBE_FAILED")
        self.build_id = scan_mod.compute_build_id(REPO_ROOT)
        if review_enabled:
            self.review_mod, self.review_port, self.review_server, self.review_error = _start_embedded_review_server(
                self.root, preferred_port=review_port
            )
        else:
            self.review_mod, self.review_port, self.review_server = None, 0, None
            self.review_error = "REVIEW_STATION_DISABLED"
        self.review_ready = bool(self.review_port and self.review_mod is not None and not self.review_error)
        # 启动恢复：处理遗留 WAL / 无法识别的旧历史（保留只读备份）
        self.ensure_recovered(self.root)

    def ensure_recovered(self, root: Path) -> dict[str, Any]:
        try:
            key = scan_mod.norm_case(root)
        except Exception:
            key = str(root)
        with self._recovery_lock:
            if key in self._recovered_roots:
                return {}
            self._recovered_roots.add(key)
        try:
            rep = patch_mod.recover_project(root)
        except Exception as exc:  # noqa: BLE001
            rep = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            self.record_error("recovery", "RECOVERY_FAILED", rep["error"])
        with self._recovery_lock:
            self.recovery_reports.append({"root": str(root), **rep})
            if len(self.recovery_reports) > 30:
                del self.recovery_reports[:-30]
        for w in rep.get("warnings") or []:
            try:
                self.record_error("recovery", str(w.get("code") or "RECOVERY_WARNING"),
                                  json.dumps(w, ensure_ascii=False))
            except Exception:
                pass
        return rep

    def record_error(self, scope: str, code: str, message: str) -> dict[str, Any]:
        ev = {
            "scope": scope,
            "code": code,
            "message": str(message)[:600],
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        with self._recent_errors_lock:
            self.recent_errors.append(ev)
            if len(self.recent_errors) > 30:
                del self.recent_errors[:-30]
        return ev

    def recent_errors_snapshot(self) -> list[dict[str, Any]]:
        with self._recent_errors_lock:
            return [dict(e) for e in self.recent_errors[-20:]]

    def scan_workspace(self) -> dict[str, Any]:
        with self.scan_lock:
            result = scan_mod.scan_workspace(
                self.root, self.workspace_dir, self.archive_dir,
                extra_workspaces=self.extra_workspaces, index=self.index,
            )
        roots: dict[str, Path] = {}
        for proj in result.get("projects") or []:
            pid = proj.get("project_id")
            rp = proj.get("root_path")
            if pid and rp:
                roots[str(pid)] = Path(rp)
                try:
                    entries = registry.list_artifacts(rp, include_untrusted=True)
                except registry.RegistryError:
                    self.record_error("registry", "REGISTRY_INVALID", str(pid))
                    continue
                by_rel = {e.get("rel_path"): e for e in entries if e.get("project_id") == pid}
                for art in proj.get("artifacts", []):
                    entry = by_rel.get(art["rel_path"])
                    if entry:
                        for key in ("artifact_id", "source_revision", "render_revision", "sha256",
                                    "verification_status", "role", "purpose", "entry_html"):
                            if key in entry:
                                art[key] = entry[key]
        self.project_roots.update(roots)
        for err in result.get("errors") or []:
            self.record_error(str(err.get("scope") or "workspace"), str(err.get("code") or "SCAN_DIR_ERROR"), str(err.get("message") or ""))
        return result

    def resolve_project_root(self, project_id: str) -> Path | None:
        pid = str(project_id or "").strip()
        if not pid:
            return None
        root = self.project_roots.get(pid)
        if root is not None and root.is_dir():
            self.ensure_recovered(root)
            return root
        self.scan_workspace()
        root = self.project_roots.get(pid)
        if root is not None and root.is_dir():
            self.ensure_recovered(root)
            return root
        ent = self.index.get(pid)
        if ent:
            cp = str(ent.get("canonical_path") or "")
            if cp and os.path.isdir(cp):
                self.project_roots[pid] = Path(cp)
                self.ensure_recovered(Path(cp))
                return Path(cp)
        return None

    def sync_review_root(self, new_root: Path) -> None:
        if self.review_mod is not None:
            try:
                self.review_mod.set_paths(str(new_root.resolve()), "", "", "", 30, new_root.name)
                os.makedirs(self.review_mod.WORK, exist_ok=True)
            except Exception:
                pass

    @property
    def review_station_url(self) -> str:
        if self.review_port and self.review_ready:
            return f"http://{LOOPBACK}:{self.review_port}/__rv/review.html"
        return ""

    @property
    def notes_path(self) -> Path:
        return self.root / "review" / "审片意见.json"

    @property
    def annotations_path(self) -> Path:
        return self.root / "review" / "annotations.json"

    @property
    def html_path(self) -> Path:
        sel = str(getattr(self, "active_html_rel", "") or "").strip().replace("\\", "/")
        if sel:
            cand = _safe_under(self.root, sel)
            if cand and cand.is_file():
                return cand
        default_p = self.root / "src" / "index.html"
        if default_p.is_file():
            return default_p
        found = scan_mod.discover_editable_htmls(self.root)
        if found:
            cand = _safe_under(self.root, found[0]["rel_path"])
            if cand and cand.is_file():
                return cand
        return default_p

    def resolve_local_url(self, url_path: str) -> Path | None:
        clean = urllib.parse.urlparse(url_path).path
        if clean.startswith("/project/"):
            return _safe_under(self.root, clean[len("/project/"):])
        if clean.startswith("/workspace/") and self.workspace_dir:
            return _safe_under(self.workspace_dir, clean[len("/workspace/"):])
        if clean.startswith("/workspace-extra/"):
            rest = clean[len("/workspace-extra/"):]
            idx_str, _, sub = rest.partition("/")
            if idx_str.isdigit() and sub:
                idx = int(idx_str)
                if 0 <= idx < len(self.extra_workspaces):
                    return _safe_under(self.extra_workspaces[idx], sub)
        if clean.startswith("/archive/") and self.archive_dir:
            return _safe_under(self.archive_dir, clean[len("/archive/"):])
        return None


def _approve_artifact(state: StudioState, body: dict[str, Any]) -> tuple[dict, int]:
    """一键校验并登记成品文件（写入/更新 artifacts.json 与 project.json 的 project_id）。"""
    pid = str(body.get("project_id") or "").strip()
    url = str(body.get("url") or "").strip()
    rel_path = str(body.get("rel_path") or "").strip()
    projects = state.scan_workspace()["projects"]
    project = next((p for p in projects if p["project_id"] == pid), None) if pid else None
    target: Path | None = None
    if url and url.startswith("/") and not url.startswith("//"):
        target = state.resolve_local_url(url)
    if project and target is None and rel_path:
        cand = (Path(project["root_path"]).resolve() / rel_path).resolve()
        if cand.is_file():
            target = cand
    if not project and target and target.is_file():
        for p in projects:
            rp = Path(p["root_path"]).resolve()
            try:
                target.resolve().relative_to(rp)
                project = p
                pid = p["project_id"]
                break
            except ValueError:
                continue
    if not project or not target or not target.is_file():
        return {"ok": False, "error": "FILE_NOT_FOUND", "detail": "未找到可登记的目标文件"}, 404
    root = Path(project["root_path"]).resolve()
    try:
        target.resolve().relative_to(root)
    except ValueError:
        return {"ok": False, "error": "OUTSIDE_PROJECT", "detail": "文件不在当前项目目录内"}, 403
    meta = patch_mod.read_project_meta(root)
    rev = int(meta.get("revision", 0) or 0)
    if not registry.has_own_project_id(root):
        meta_path = root / "project.json"
        meta_obj = dict(meta) if isinstance(meta, dict) else {}
        meta_obj["project_id"] = registry.project_id_for(root)
        meta_obj.setdefault("revision", rev)
        _atomic_write_json(meta_path, meta_obj)
    entry = registry.upsert_artifact(
        root,
        target,
        role="final",
        purpose="hero",
        verification_status="approved",
        source_revision=rev,
        render_revision=rev,
        registry_path=str(root / registry.REGISTRY_FILENAME),
    )
    return {"ok": True, "artifact": entry}, 200


def _hdr_storage_dir() -> Path:
    d = Path.home() / ".artboard" / "hdr_skyboxes"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _list_material_hdrs() -> dict[str, Any]:
    base = _hdr_storage_dir()
    items: list[dict[str, Any]] = []
    for p in sorted(base.iterdir(), key=lambda x: x.stat().st_mtime if x.is_file() else 0, reverse=True):
        if not p.is_file() or p.suffix.lower() not in (".hdr", ".pic"):
            continue
        st = p.stat()
        items.append({
            "id": p.name,
            "name": p.stem,
            "filename": p.name,
            "size_bytes": st.st_size,
            "mtime": int(st.st_mtime),
            "url": f"/api/material/hdrs/{urllib.parse.quote(p.name)}",
        })
    return {"ok": True, "dir": str(base), "items": items}


def _save_material_hdr(filename: str, raw: bytes) -> tuple[dict[str, Any], int]:
    if not raw or len(raw) > 80 * 1024 * 1024:
        return {"ok": False, "error": "INVALID_SIZE", "detail": "HDR 文件为空或超过 80MB"}, 400
    head = raw[:32]
    if not (head.startswith(b"#?RADIANCE") or head.startswith(b"#?RGBE")):
        return {"ok": False, "error": "INVALID_HDR", "detail": "文件头不是标准 Radiance HDR (.hdr) 格式"}, 400
    safe_name = re.sub(r"[^\w\-.\u4e00-\u9fff]+", "_", Path(filename or "skybox.hdr").name).strip("_")
    if not safe_name.lower().endswith((".hdr", ".pic")):
        safe_name = Path(safe_name).stem + ".hdr"
    base = _hdr_storage_dir()
    dest = (base / safe_name).resolve()
    if dest.parent != base.resolve():
        return {"ok": False, "error": "INVALID_FILENAME"}, 400
    dest.write_bytes(raw)
    st = dest.stat()
    return {
        "ok": True,
        "item": {
            "id": dest.name,
            "name": dest.stem,
            "filename": dest.name,
            "size_bytes": st.st_size,
            "mtime": int(st.st_mtime),
            "url": f"/api/material/hdrs/{urllib.parse.quote(dest.name)}",
        },
    }, 200


def _delete_material_hdr(filename: str) -> tuple[dict[str, Any], int]:
    name = urllib.parse.unquote(str(filename or "")).strip()
    if not name or "/" in name or "\\" in name or ".." in name:
        return {"ok": False, "error": "INVALID_FILENAME"}, 400
    base = _hdr_storage_dir()
    target = (base / name).resolve()
    if target.parent != base.resolve() or not target.is_file():
        return {"ok": False, "error": "NOT_FOUND"}, 404
    target.unlink()
    return {"ok": True, "deleted": name}, 200


def _tray_drag(state: StudioState, body: dict[str, Any]) -> tuple[dict, int]:
    if not state.drag_token:
        return {"ok": False, "error": "TRAY_NOT_OWNER"}, 503
    url = str(body.get("url") or "")
    pid = body.get("project_id")
    aid = body.get("artifact_id")
    rev = body.get("revision")
    auto_approve = bool(body.get("auto_approve"))
    if not url.startswith("/") or url.startswith("//"):
        return {"ok": False, "error": "INVALID_IDENTITY"}, 400
    target = state.resolve_local_url(url)
    project = next((p for p in state.scan_workspace()["projects"] if p["project_id"] == pid), None) if pid else None
    if not project or not target or not target.is_file():
        return {"ok": False, "error": "FILE_NOT_FOUND"}, 404
    root = Path(project["root_path"]).resolve()
    meta = patch_mod.read_project_meta(root)
    entry = None
    if aid:
        try:
            entry = registry.get_artifact(aid, project_dir=root)
        except registry.RegistryError:
            return {"ok": False, "error": "REGISTRY_INVALID"}, 409
        if entry is None and not (root / registry.REGISTRY_FILENAME).exists():
            entry = next((e for e in scan_mod._artifact_meta_map(meta).values() if e.get("artifact_id") == aid), None)
    needs_approve = (
        not entry
        or not registry.is_trusted_entry(entry)
        or entry.get("project_id") != pid
        or scan_mod.resolve_project_rel(root, entry.get("rel_path", ""))[0] != target
        or entry.get("render_revision") != meta.get("revision", 0)
        or entry.get("source_revision") != meta.get("revision", 0)
        or entry.get("format") != registry.format_of(target)
    )
    if needs_approve and auto_approve:
        appr, status = _approve_artifact(state, {"project_id": pid, "url": url})
        if status != 200 or not appr.get("ok"):
            return appr, status
        entry = appr["artifact"]
        aid = entry["artifact_id"]
        rev = entry["render_revision"]
        meta = patch_mod.read_project_meta(root)
    elif (not pid or not aid or type(rev) is not int or needs_approve
            or entry.get("render_revision") != rev or entry.get("source_revision") != rev
            or meta.get("revision", 0) != rev
            or entry.get("format") != str(body.get("format") or "").upper()):
        return {"ok": False, "error": "ARTIFACT_MISMATCH"}, 409
    digest = hashlib.sha256()
    with target.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != entry.get("sha256"):
        if auto_approve:
            appr, status = _approve_artifact(state, {"project_id": pid, "url": url})
            if status != 200 or not appr.get("ok"):
                return appr, status
            entry = appr["artifact"]
            aid = entry["artifact_id"]
            rev = entry["render_revision"]
        else:
            return {"ok": False, "error": "ARTIFACT_CHANGED"}, 409
    identity = dict(file_path=str(target), project_id=pid, artifact_id=aid, revision=rev, format=entry["format"])
    conn = http.client.HTTPConnection(LOOPBACK, state.tray_port, timeout=3)
    try:
        nonce = uuid.uuid4().hex
        conn.request("GET", "/health", headers={"X-Studio-Nonce": nonce})
        health = conn.getresponse()
        health.read(1024 * 1024)
        proof = hmac.digest(state.drag_token.encode(), f"{nonce}:{os.getpid()}:{state.port}".encode(), "sha256")
        if (health.status != 200 or health.will_close or not hmac.compare_digest(
                health.getheader("X-Tray-Proof", "").encode(), proof.hex().encode())):
            return {"ok": False, "error": "TRAY_NOT_OWNER"}, 503
        conn.request("POST", "/show-drag", json.dumps(dict(identity, copy_to_clipboard=False)),
                     {"Content-Type": "application/json", "Authorization": "Bearer " + state.drag_token})
        resp = conn.getresponse()
        data = json.loads(resp.read(1024 * 1024))
        if (resp.status == 200 and isinstance(data, dict) and data.get("ok") is True
                and data.get("window_shown") is True and data.get("receipt_id")
                and isinstance(data.get("identity"), dict)
                and all(data["identity"].get(k) == v for k, v in identity.items())):
            return data, 200
        return {"ok": False, "error": "TRAY_REJECTED"}, 502
    except (OSError, ValueError, http.client.HTTPException):
        return {"ok": False, "error": "TRAY_UNAVAILABLE"}, 503
    finally:
        conn.close()


def build_handshake(state: StudioState) -> dict[str, Any]:
    """契约第 3 节标准化握手：真实报告版本/构建/协议/实际工作区/能力/最近错误。"""
    runtime_info = state.tool_caps.get("runtime") or {}
    studio_dir_disc = runtime_info.get("studio_dir") or {}
    discovered_ws = str(studio_dir_disc.get("path") or "") if isinstance(studio_dir_disc, dict) else ""
    actual_ws = str(state.workspace_dir) if state.workspace_dir else ""
    aligned = False
    if actual_ws and discovered_ws:
        try:
            aligned = scan_mod.norm_case(os.path.realpath(actual_ws)) == scan_mod.norm_case(os.path.realpath(discovered_ws))
        except OSError:
            aligned = False
    review_ready = bool(state.review_ready and state.review_port)
    return {
        "product_version": PRODUCT_VERSION,
        "build_id": state.build_id,
        "api_protocol": API_PROTOCOL,
        "tray_protocol": TRAY_PROTOCOL,
        "pid": os.getpid(),
        "workspace_path": actual_ws,
        "capabilities": {
            "studio": {"ready": True, "port": state.port},
            "material_viewer": {"ready": (MAT_VIEWER_DIR / "index.html").is_file()},
            "review_station": {
                "ready": review_ready,
                "port": int(state.review_port or 0),
                "url": f"http://{LOOPBACK}:{state.review_port}/__rv/review.html" if review_ready else "",
                "error": "" if review_ready else (state.review_error or "REVIEW_NOT_READY"),
            },
            "kiln": dict(state.tool_caps.get("kiln") or {}),
            "ffmpeg": dict(state.tool_caps.get("ffmpeg") or {}),
            "omnisvg": _omnisvg_capability(),
        },
        "recent_errors": state.recent_errors_snapshot(),
        "workspace_alignment": {
            "actual": actual_ws,
            "discovered_studio_dir": discovered_ws,
            "aligned": aligned,
        },
    }


SETTINGS_BASELINE = "0.16.0"
SETTINGS_PATH_KEYS = ("studio_dir", "kiln_cli_exe", "ffmpeg", "chromium", "arachne_cli")
SETTINGS_META: dict[str, tuple[str, str, str, str]] = {
    "studio_dir": ("主工作区目录", "paths", "text", "默认存放设计项目的根目录"),
    "extra_workspaces": ("附加工作区目录", "paths", "dir_list", "额外扫描的设计项目文件夹，可添加多个"),
    "kiln_cli_exe": ("Kiln 引擎路径", "paths", "text", "Kiln CLI 可执行文件；保存前实时校验 SemVer 与 0.16.0 基线"),
    "ffmpeg": ("FFmpeg 路径", "paths", "text", "FFmpeg 可执行文件；同时检查同目录 FFprobe"),
    "chromium": ("浏览器路径", "paths", "text", "Edge / Chrome / Chromium 可执行文件（留空自动探测）"),
    "arachne_cli": ("Arachne 3D CLI", "paths", "text", "Arachne 矢量 / 3D 辅助工具路径"),
    "vision_mode": ("视觉检查模式", "vision", "select", "auto / local"),
    "vqa_path": ("VQA 模型路径", "vision", "text", "本地视觉问答模型路径"),
    "ocr_path": ("OCR 模型路径", "vision", "text", "本地文字识别模型路径"),
    "proxy_enabled": ("启用网络代理", "network", "bool", "仅在下载海外字体/素材需要代理时开启"),
    "proxy": ("代理地址", "network", "secret", "例如 127.0.0.1:7890"),
    "mcp_enabled": ("启用 MCP 服务", "integration", "bool", "允许外部 Agent 通过 MCP 协议调用 Artboard"),
    "bridge_port": ("浏览器扩展端口", "integration", "number", "asset-bridge 本地监听端口（0 为自动）"),
    "bridge_token_ttl": ("扩展令牌有效期(秒)", "integration", "number", "默认 900 秒"),
    "pexels_key": ("Pexels API Key", "assets", "secret", "免版权图库检索密钥"),
    "pixabay_key": ("Pixabay API Key", "assets", "secret", "免版权图库检索密钥"),
    "huaban_cookie": ("花瓣 Cookie", "assets", "secret", "可选，用于检索参考灵感"),
    "iconfont_cookie": ("Iconfont Cookie", "assets", "secret", "可选，用于矢量图标检索"),
    "pinterest_cookie": ("Pinterest Cookie", "assets", "secret", "可选，用于海外参考图检索"),
    "omnisvg_enabled": ("启用 OmniSVG 引擎", "vector_ai", "bool", "开启后矢量绘制优先调用 OmniSVG，未就绪或关闭时自动回退至 Artboard 原生引擎"),
    "omnisvg_mode": ("运行模式", "vector_ai", "select", "local（本地 GPU 推理）/ endpoint（远端推理端点）"),
    "omnisvg_repo_dir": ("OmniSVG 仓库目录", "vector_ai", "text", "本地 OmniSVG 仓库目录（须包含 inference.py）"),
    "omnisvg_weight_path": ("模型权重目录", "vector_ai", "text", "OmniSVG1.1_4B / 8B 权重目录（非空且含模型配置文件）"),
    "omnisvg_python": ("Python 解释器", "vector_ai", "text", "OmniSVG 独立 Python / Conda 解释器路径（如 python.exe）"),
    "omnisvg_model_size": ("模型规格", "vector_ai", "select", "OmniSVG1.1-4B（~17GB VRAM）/ OmniSVG1.1-8B（~26GB VRAM）"),
    "omnisvg_endpoint": ("远端推理端点", "vector_ai", "text", "http:// 或 https:// 推理 / Gradio JSON API 地址"),
}
VECTOR_AI_FIELDS = tuple(cfg_mod.OMNISVG_FIELDS)
_VECTOR_AI_SELECT_OPTIONS = {
    "omnisvg_mode": ["local", "endpoint"],
    "omnisvg_model_size": ["4B", "8B"],
}
_UI_KIND = {"text": "text", "dir": "text", "dir_list": "dir_list", "file": "text", "mode": "select",
            "omnisvg_mode": "select", "omnisvg_size": "select", "url": "text",
            "bool": "bool", "int": "number", "secret": "secret"}
_OMNISVG_STATUS_MESSAGES = {
    "disabled": "默认关闭",
    "ready": "就绪可用",
    "needs_config": "需配置路径",
    "fallback": "自动回退原生引擎",
}


def _apply_config_env_override() -> None:
    """把 ARTBOARD_CONFIG_PATH 同步给共享 _config（隔离测试绝不读写正式 config.json）。"""
    override = os.environ.get("ARTBOARD_CONFIG_PATH", "").strip()
    if override:
        try:
            cfg_mod.CONFIG_PATH = str(Path(override).expanduser().resolve())
        except OSError:
            cfg_mod.CONFIG_PATH = override


def _effective_config_path(config_path: str | Path | None = None) -> Path:
    if config_path:
        return Path(config_path).expanduser().resolve()
    override = os.environ.get("ARTBOARD_CONFIG_PATH", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return Path(cfg_mod.CONFIG_PATH).expanduser().resolve()


def _env_override(key: str) -> str:
    env_name = cfg_mod.ENV_MAP.get(key, "")
    if not env_name:
        return ""
    value = os.environ.get(env_name)
    return "" if value is None else str(value)


def _is_configured_raw(raw: dict[str, Any], key: str) -> bool:
    if key not in raw:
        return False
    value = raw.get(key)
    return value is not None and value != ""


def _build_schema_entry(key: str, raw: dict[str, Any], runtime: dict[str, Any]) -> dict[str, Any]:
    label, group, ui_kind, hint = SETTINGS_META[key]
    field_kind = cfg_mod.FIELDS[key][1]
    is_secret = field_kind == "secret"
    value = ""
    if not is_secret:
        value = raw.get(key, cfg_mod.DEFAULTS.get(key, ""))
        if value is None:
            value = ""
    rt = runtime.get(key) or {}
    has_value = bool(rt.get("has_value")) if is_secret else bool(str(value) not in ("", "None"))
    entry = {
        "key": key,
        "label": label,
        "group": group,
        "kind": ui_kind,
        "field_type": field_kind,
        "hint": hint,
        "value": "" if is_secret else value,
        "has_value": has_value,
        "configured": has_value,
        "source": rt.get("source", "missing"),
        "available": bool(rt.get("available")),
        "runtime": rt,
    }
    if is_secret:
        entry["env_override"] = bool(rt.get("env_override"))
    if key in _VECTOR_AI_SELECT_OPTIONS:
        entry["options"] = list(_VECTOR_AI_SELECT_OPTIONS[key])
    return entry


def _omnisvg_probe_safe(check_endpoint: bool = False) -> dict[str, Any]:
    """只读探测 OmniSVG；异常时返回保守的回退描述，绝不阻断设置页。"""
    try:
        probe = runtime_mod.probe_omnisvg(check_endpoint=check_endpoint)
        if isinstance(probe, dict):
            return probe
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False, "enabled": False, "mode": "local", "available": False, "ready": False,
            "status": "fallback", "ready_reason": f"探测失败：{type(exc).__name__}: {exc}",
            "fallback": "artboard_native", "model_size": "4B",
            "repo_dir": "", "weight_path": "", "python": "", "endpoint": "",
            "hardware_hint": "OmniSVG 探测异常，自动回退 Artboard 原生矢量管线",
        }
    return {"ok": False, "enabled": False, "mode": "local", "available": False, "ready": False,
            "status": "fallback", "ready_reason": "探测返回无效", "fallback": "artboard_native",
            "model_size": "4B", "repo_dir": "", "weight_path": "", "python": "", "endpoint": "",
            "hardware_hint": "OmniSVG 探测异常，自动回退 Artboard 原生矢量管线"}


def _omnisvg_capability() -> dict[str, Any]:
    """握手摘要项：capabilities.omnisvg。"""
    probe = _omnisvg_probe_safe(check_endpoint=False)
    available = bool(probe.get("available"))
    status = str(probe.get("status") or ("ready" if available else "disabled"))
    return {
        "ready": available,
        "enabled": bool(probe.get("enabled")),
        "available": available,
        "mode": str(probe.get("mode") or "local"),
        "status": status,
        "status_label": _OMNISVG_STATUS_MESSAGES.get(status, status),
        "ready_reason": str(probe.get("ready_reason") or ""),
        "model_size": str(probe.get("model_size") or "4B"),
        "fallback": "artboard_native",
        "hardware_hint": str(probe.get("hardware_hint") or ""),
        "error": "" if available else (str(probe.get("ready_reason") or "") if probe.get("enabled") else ""),
    }


def _get_config_payload(config_path: str | Path | None = None, *, probe: bool = True) -> dict[str, Any]:
    try:
        path = _effective_config_path(config_path)
        raw = cfg_mod.read_config(str(path))
        if not isinstance(raw, dict):
            raise ValueError("配置根节点必须为对象")
        runtime = _build_settings_runtime(path, raw, probe=probe)
        values: dict[str, Any] = {}
        for key, (_, kind) in cfg_mod.FIELDS.items():
            if kind == "secret":
                values[key] = ""
            else:
                val = raw.get(key, cfg_mod.DEFAULTS.get(key, ""))
                values[key] = "" if val is None else val
        # 既有 18 项保持原 schema 结构（R6 契约），7 项 OmniSVG 以独立 vector_ai 分组暴露。
        schema = [_build_schema_entry(key, raw, runtime) for key in cfg_mod.FIELDS
                  if key not in VECTOR_AI_FIELDS]
        vector_fields = [_build_schema_entry(key, raw, runtime) for key in VECTOR_AI_FIELDS]
        omnisvg_probe = _omnisvg_probe_safe()
        return {
            "ok": True,
            "config_path": str(path),
            "values": values,
            "schema": schema,
            "runtime": runtime,
            "baseline": SETTINGS_BASELINE,
            "omnisvg": omnisvg_probe,
            "vector_ai": {
                "group": "vector_ai",
                "title": "AI 矢量引擎 · OmniSVG（可选）",
                "fields": vector_fields,
                "runtime": {key: runtime.get(key, {}) for key in VECTOR_AI_FIELDS},
                "omnisvg": omnisvg_probe,
            },
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "values": {}, "schema": [], "runtime": {}}


def _save_config_payload(updates: dict[str, Any] | None, clear_keys: Any = None,
                         config_path: str | Path | None = None) -> dict[str, Any]:
    try:
        path = _effective_config_path(config_path)
        updates = updates if isinstance(updates, dict) else {}
        if updates.keys() - cfg_mod.FIELDS.keys():
            return {"ok": False, "error": "INVALID_CONFIG_FIELDS"}
        clear_list: list[str] = []
        if clear_keys is not None:
            if not isinstance(clear_keys, list):
                return {"ok": False, "error": "INVALID_CLEAR_KEYS"}
            for key in clear_keys:
                if not isinstance(key, str) or key not in cfg_mod.FIELDS:
                    return {"ok": False, "error": "INVALID_CLEAR_KEYS"}
                if cfg_mod.FIELDS[key][1] != "secret":
                    return {"ok": False, "error": "ONLY_SECRETS_CAN_BE_CLEARED", "key": key}
                clear_list.append(key)
        if not updates and not clear_list:
            return {"ok": False, "error": "EMPTY_CONFIG_UPDATE"}
        changes = cfg_mod.parse_updates(json.dumps(updates, ensure_ascii=False, allow_nan=False)) if updates else {}
        for key in clear_list:
            changes[key] = ""
        if changes:
            cfg_mod.write_config(changes, str(path))
        _apply_config_env_override()
        _clear_probe_caches()
        res = _get_config_payload(path)
        res["saved"] = len(changes)
        res["cleared"] = sorted(set(clear_list))
        return res
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


_PROBE_CACHE_LOCK = threading.Lock()
_PROBE_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def _clear_probe_caches() -> None:
    with _PROBE_CACHE_LOCK:
        _PROBE_CACHE.clear()
    try:
        runtime_mod.clear_probe_cache()
    except Exception:
        pass


def _tool_probe(path: str, args: list[str], timeout: float = 8.0) -> tuple[int, str]:
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        proc = subprocess.run([path, *args], capture_output=True, timeout=timeout,
                              creationflags=creationflags)
        out = (proc.stdout or b"").decode("utf-8", errors="replace").strip()
        err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
        return proc.returncode, (out or err)
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    except OSError as exc:
        return 127, str(exc)


def _probe_kiln_summary(path: str) -> dict[str, Any]:
    rc, text = _tool_probe(path, ["--version"], 8.0)
    semver = runtime_mod.extract_semver(text) if rc == 0 else None
    version = str(semver) if semver else ""
    meets = bool(semver and semver.core >= runtime_mod.BASELINE)
    return {
        "probe_kind": "kiln",
        "version": version,
        "version_raw": text[:240],
        "version_ok": bool(semver),
        "is_prerelease": bool(semver and semver.is_prerelease),
        "meets_baseline": meets,
        "baseline_met": meets,
        "below_baseline": bool(semver and not meets),
        "baseline": SETTINGS_BASELINE,
        "error": "" if semver else ("KILN_PROBE_TIMEOUT" if rc == 124 else "VERSION_PROBE_FAILED"),
    }


def _probe_ffmpeg_summary(path: str) -> dict[str, Any]:
    rc, text = _tool_probe(path, ["-version"], 8.0)
    m = re.search(r"ffmpeg\s+version\s+(\S+)", text, re.I)
    version = m.group(1) if (rc == 0 and m) else ""
    ffprobe_name = "ffprobe.exe" if os.name == "nt" else "ffprobe"
    ffprobe_path = os.path.join(os.path.dirname(path), ffprobe_name)
    ffprobe_exists = os.path.isfile(ffprobe_path)
    ffprobe_version = ""
    ffprobe_rc = 127
    if ffprobe_exists:
        ffprobe_rc, ffprobe_text = _tool_probe(ffprobe_path, ["-version"], 6.0)
        pm = re.search(r"ffprobe\s+version\s+(\S+)", ffprobe_text, re.I)
        if ffprobe_rc == 0 and pm:
            ffprobe_version = pm.group(1)
    return {
        "probe_kind": "ffmpeg",
        "version": version or text.splitlines()[0][:120] if text else "",
        "version_ok": bool(version),
        "version_raw": text[:240],
        "ffprobe_path": ffprobe_path if ffprobe_exists else "",
        "ffprobe_exists": ffprobe_exists,
        "ffprobe_valid": bool(ffprobe_exists and ffprobe_rc == 0),
        "ffprobe_version": ffprobe_version,
        "ffprobe_ok": bool(ffprobe_exists and ffprobe_rc == 0),
        "error": "" if version else ("FFMPEG_PROBE_TIMEOUT" if rc == 124 else "VERSION_PROBE_FAILED"),
    }


def _probe_arachne_summary(path: str) -> dict[str, Any]:
    rc, text = _tool_probe(path, ["--version"], 6.0)
    semver = runtime_mod.extract_semver(text) if rc == 0 else None
    return {
        "probe_kind": "arachne",
        "version": str(semver) if semver else (text.splitlines()[0][:120] if (rc == 0 and text) else ""),
        "version_ok": bool(semver or rc == 0),
        "version_raw": text[:240],
        "error": "",
    }


def _base_path_probe(key: str, kind: str, abs_path: str, source: str) -> dict[str, Any]:
    return {
        "ok": True, "valid": False, "exists": False, "is_file": False, "is_dir": False,
        "path": abs_path, "key": key or "", "kind": kind, "source": source,
        "probe_kind": "dir" if kind == "dir" else "file", "version": "", "error": "NOT_FOUND",
    }


def _probe_path_value(key: str, raw_path: str, kind: str = "file", source: str = "input") -> dict[str, Any]:
    raw_path = str(raw_path or "").strip().strip('"')
    if raw_path:
        raw_path = os.path.expandvars(os.path.expanduser(raw_path))
    abs_path = os.path.abspath(raw_path) if raw_path else ""
    result = _base_path_probe(key, kind, abs_path, source)
    if not abs_path:
        result["error"] = "MISSING_PATH"
        return result
    try:
        exists = os.path.exists(abs_path)
    except OSError:
        exists = False
    if not exists:
        return result
    result["exists"] = True
    if kind == "dir":
        is_dir = os.path.isdir(abs_path)
        result.update(is_dir=is_dir, is_file=os.path.isfile(abs_path),
                      valid=is_dir, error="" if is_dir else "NOT_A_DIRECTORY")
        if is_dir and key == "omnisvg_repo_dir":
            inference = os.path.join(abs_path, "inference.py")
            has_inf = os.path.isfile(inference)
            result.update(inference_py_exists=has_inf, inference_py_path=inference if has_inf else "",
                          valid=bool(has_inf), error="" if has_inf else "INFERENCE_PY_MISSING")
        elif is_dir and key == "omnisvg_weight_path":
            try:
                names = sorted(os.listdir(abs_path))
            except OSError:
                names = []
            files = [n for n in names if os.path.isfile(os.path.join(abs_path, n))]
            model_files = [n for n in files if _is_omnisvg_model_artifact(n)]
            result.update(non_empty=bool(names), entry_count=len(names),
                          has_model_config=bool(model_files), model_files=model_files[:8])
            if not names:
                result.update(valid=False, error="WEIGHT_DIR_EMPTY")
            elif not model_files:
                result.update(valid=False, error="MODEL_CONFIG_NOT_FOUND")
            else:
                result.update(valid=True, error="")
        return result
    is_file = os.path.isfile(abs_path)
    result.update(is_file=is_file, is_dir=os.path.isdir(abs_path))
    if not is_file:
        result["error"] = "NOT_A_FILE"
        return result
    low = os.path.basename(abs_path).lower()
    if key == "omnisvg_python":
        if os.name == "nt":
            executable = os.path.splitext(low)[1] in (".exe", ".bat", ".cmd", ".com")
        else:
            executable = os.access(abs_path, os.X_OK)
        result.update(probe_kind="python", executable=bool(executable),
                      valid=bool(executable), error="" if executable else "NOT_EXECUTABLE")
        return result
    if key == "kiln_cli_exe" or (key not in SETTINGS_PATH_KEYS and "kiln" in low):
        probe_kind = "kiln"
    elif key == "ffmpeg" or low in ("ffmpeg.exe", "ffmpeg"):
        probe_kind = "ffmpeg"
    elif key == "chromium" or any(tag in low for tag in ("chrome", "chromium", "msedge", "brave")):
        probe_kind = "browser"
    elif key == "arachne_cli" or "arachne" in low:
        probe_kind = "arachne"
    else:
        probe_kind = "file"
    try:
        st = os.stat(abs_path)
        sig_extra: Any = None
        if probe_kind == "ffmpeg":
            fp = os.path.join(os.path.dirname(abs_path), "ffprobe.exe" if os.name == "nt" else "ffprobe")
            try:
                fst = os.stat(fp)
                sig_extra = (fst.st_mtime_ns, fst.st_size)
            except OSError:
                sig_extra = None
        cache_key = (key, kind, probe_kind, scan_mod.norm_case(abs_path),
                     st.st_mtime_ns, st.st_size, sig_extra)
        with _PROBE_CACHE_LOCK:
            cached = _PROBE_CACHE.get(cache_key)
        if cached is not None:
            return dict(cached)
    except OSError:
        cache_key = None
    result["probe_kind"] = probe_kind
    if probe_kind == "kiln":
        info = _probe_kiln_summary(abs_path)
        result.update(info)
        result["valid"] = bool(info.get("version_ok"))
    elif probe_kind == "ffmpeg":
        info = _probe_ffmpeg_summary(abs_path)
        result.update(info)
        result["valid"] = bool(info.get("version_ok"))
    elif probe_kind == "browser":
        guess = next((name for name, tag in (("Edge", "msedge"), ("Chrome", "chrome"),
                                             ("Chromium", "chromium"), ("Brave", "brave")) if tag in low), "Browser")
        result.update(version="", browser=guess, valid=True, error="")
    elif probe_kind == "arachne":
        info = _probe_arachne_summary(abs_path)
        result.update(info)
        result["valid"] = True
    else:
        result.update(valid=True, error="")
    if cache_key is not None:
        with _PROBE_CACHE_LOCK:
            _PROBE_CACHE[cache_key] = dict(result)
    return result


def _probe_normalized_path(key: str, path: str, field_kind: str, source: str) -> dict[str, Any]:
    kind = "dir" if field_kind == "dir" else "file"
    return _probe_path_value(key, path, kind, source=source)


_OMNISVG_WEIGHT_CONFIG_NAMES = {"config.json", "model_index.json", "generation_config.json"}
_OMNISVG_WEIGHT_EXTS = (".safetensors", ".bin", ".pt", ".pth", ".gguf", ".onnx")


def _is_omnisvg_model_artifact(name: str) -> bool:
    low = name.lower()
    return low in _OMNISVG_WEIGHT_CONFIG_NAMES or low.endswith(_OMNISVG_WEIGHT_EXTS)


def _build_settings_runtime(config_path: Path, raw: dict[str, Any], *, probe: bool = True) -> dict[str, Any]:
    try:
        discovered = runtime_mod.discover(raw)
    except Exception:  # noqa: BLE001
        discovered = {}
    runtime: dict[str, Any] = {}
    for key, (_, field_kind) in cfg_mod.FIELDS.items():
        env_val = _env_override(key)
        if field_kind in ("file", "dir"):
            entry = discovered.get(key) if isinstance(discovered.get(key), dict) else {}
            eff_path = str(entry.get("path") or "")
            src = str(entry.get("source") or "auto")
            if not eff_path and src == "auto":
                src = "missing"
            available = bool(entry.get("available")) and bool(eff_path)
            if probe:
                pr = _probe_normalized_path(key, eff_path, field_kind, src) if eff_path else _base_path_probe(
                    key, "dir" if field_kind == "dir" else "file", "", src)
            else:
                pr = _base_path_probe(key, "dir" if field_kind == "dir" else "file", eff_path, src)
            pr.update(
                source=src,
                available=available,
                env_override=bool(env_val),
                configured=_is_configured_raw(raw, key),
                missing=not available,
                value=eff_path,
                path=eff_path,
            )
            runtime[key] = pr
            continue
        configured = _is_configured_raw(raw, key)
        if env_val != "":
            src, eff_val = "env", env_val
        elif configured:
            src, eff_val = "config", raw.get(key)
        else:
            src, eff_val = ("missing" if field_kind == "secret" else "auto"), cfg_mod.DEFAULTS.get(key, "")
        has_value = bool(str(eff_val)) if isinstance(eff_val, str) else bool(eff_val)
        item: dict[str, Any] = {
            "source": src, "available": has_value, "has_value": has_value,
            "configured": configured, "env_override": bool(env_val != ""),
        }
        if field_kind == "secret":
            item["missing"] = not has_value
        else:
            item["value"] = eff_val
            item["missing"] = False
        runtime[key] = item
    return runtime


def _detect_kiln_candidates(first: str) -> list[str]:
    cands: list[str] = []
    def add(value: str | Path | None) -> None:
        if not value:
            return
        p = str(value)
        if p and all(scan_mod.norm_case(p) != scan_mod.norm_case(x) for x in cands):
            cands.append(p)
    add(first)
    parent = REPO_ROOT.parent
    for p in (
        parent / "Kiln" / "target" / "release" / "kiln-cli.exe",
        parent / "VellumBench" / "target" / "release" / "kiln-cli.exe",
        parent / "Kiln" / "dist" / "Kiln-noGUI-CLI.exe",
        parent / "VellumBench" / "dist" / "Kiln-noGUI-CLI.exe",
        parent / "artboard-tools" / "Kiln-noGUI-CLI.exe",
    ):
        if p.is_file():
            add(p)
    return cands


def _detect_settings_payload() -> dict[str, Any]:
    _clear_probe_caches()
    try:
        discovered = runtime_mod.discover({})
    except Exception:  # noqa: BLE001
        discovered = {}
    detected: dict[str, Any] = {}
    recommended: dict[str, str] = {}
    versions: dict[str, str] = {}
    for key in SETTINGS_PATH_KEYS:
        entry = discovered.get(key) if isinstance(discovered.get(key), dict) else {}
        path = str(entry.get("path") or "")
        src = str(entry.get("source") or "auto")
        if not path and src == "auto":
            src = "missing"
        field_kind = cfg_mod.FIELDS[key][1]
        pr = _probe_normalized_path(key, path, field_kind, src) if path else _base_path_probe(
            key, "dir" if field_kind == "dir" else "file", "", src)
        # 自动检测 Kiln 时在多个候选构建间优选：达到 0.16.0 基线且 SemVer 最高者优先。
        if key == "kiln_cli_exe" and src != "env":
            best = pr
            best_semver = runtime_mod.extract_semver(str(pr.get("version") or "")) if pr.get("valid") else None
            for cand in _detect_kiln_candidates(path):
                cp = _probe_normalized_path(key, cand, field_kind, "auto")
                if not cp.get("valid"):
                    continue
                sv = runtime_mod.extract_semver(str(cp.get("version") or ""))
                if sv is None:
                    continue
                best_sv = best_semver
                choose = False
                if not best.get("valid") or best_sv is None:
                    choose = True
                elif cp.get("meets_baseline") and not best.get("meets_baseline"):
                    choose = True
                elif bool(cp.get("meets_baseline")) == bool(best.get("meets_baseline")) and sv > best_sv:
                    choose = True
                if choose:
                    best, best_semver, pr = cp, sv, cp
            pr.update(source="auto", recommended=str(pr.get("path") or ""))
            pr["available"] = bool(pr.get("valid"))
        else:
            pr.update(source=src, recommended=path,
                      available=bool(entry.get("available")) and bool(path))
        detected[key] = pr
        recommended[key] = str(pr.get("path") or pr.get("recommended") or "")
        versions[key] = str(pr.get("version") or "")
    return {
        "ok": True,
        "detected": detected,
        "recommended": recommended,
        "versions": versions,
        "baseline": SETTINGS_BASELINE,
    }


def _validate_path_payload(body: dict[str, Any]) -> tuple[dict[str, Any], int]:
    key = str(body.get("key") or "").strip()
    raw_path = str(body.get("path") if body.get("path") is not None else body.get("value") or "").strip().strip('"')
    if key:
        if key not in cfg_mod.FIELDS:
            return {"ok": False, "error": "INVALID_CONFIG_FIELDS", "valid": False}, 400
        field_kind = cfg_mod.FIELDS[key][1]
        if field_kind not in ("file", "dir"):
            return {"ok": False, "error": "NOT_A_PATH_FIELD", "valid": False}, 400
        kind = field_kind
    else:
        kind = str(body.get("kind") or "file").strip().lower()
        if kind in ("directory", "folder"):
            kind = "dir"
        if kind not in ("file", "dir"):
            return {"ok": False, "error": "INVALID_PATH_KIND", "valid": False}, 400
    if not raw_path:
        return {"ok": False, "error": "MISSING_PATH", "valid": False}, 400
    if "\x00" in raw_path or "\n" in raw_path or "\r" in raw_path:
        return {"ok": False, "error": "INVALID_PATH", "valid": False}, 400
    expanded = os.path.expandvars(os.path.expanduser(raw_path))
    if not os.path.isabs(expanded):
        return {"ok": False, "error": "PATH_NOT_ABSOLUTE", "valid": False, "path": expanded}, 400
    result = _probe_path_value(key, expanded, kind, source="input")
    result["ok"] = True
    result["field_type"] = kind
    if key:
        result["label"] = SETTINGS_META[key][0]
    return result, 200


def _paste_settings_payload(body: dict[str, Any]) -> tuple[dict[str, Any], int]:
    text = body.get("text") if isinstance(body.get("text"), str) else body.get("content")
    if not isinstance(text, str) or not text.strip():
        return {"ok": False, "error": "MISSING_TEXT", "detail": "请粘贴 JSON 或 key=value 配置文本"}, 400
    try:
        updates = cfg_mod.parse_updates(text)
    except (ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": "INVALID_CONFIG_TEXT", "detail": str(exc)}, 400
    path = _effective_config_path()
    try:
        raw = cfg_mod.read_config(str(path))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": "CONFIG_READ_FAILED", "detail": str(exc)}, 400
    preview: list[dict[str, Any]] = []
    secret_keys: list[str] = []
    safe_updates: dict[str, Any] = {}
    for key, value in updates.items():
        label, group, _, _ = SETTINGS_META[key]
        kind = cfg_mod.FIELDS[key][1]
        is_secret = kind == "secret"
        if is_secret:
            secret_keys.append(key)
            has_existing = bool(_env_override(key) or raw.get(key))
            preview.append({
                "key": key, "label": label, "group": group, "is_secret": True,
                "current": "已配置（不回显）" if has_existing else "未配置",
                "next": "将写入新值（不回显）" if value else "保持原值",
                "has_value": bool(value), "will_change": bool(value),
            })
            safe_updates[key] = ""
        else:
            current = raw.get(key, cfg_mod.DEFAULTS.get(key, ""))
            preview.append({
                "key": key, "label": label, "group": group, "is_secret": False,
                "current": current, "next": value,
                "has_value": bool(str(value) not in ("", "None")),
                "will_change": current != value,
            })
            safe_updates[key] = value
    apply_now = bool(body.get("apply"))
    if apply_now:
        try:
            if updates:
                cfg_mod.write_config(updates, str(path))
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": "CONFIG_WRITE_FAILED", "detail": str(exc)}, 400
        _apply_config_env_override()
        _clear_probe_caches()
        payload = _get_config_payload(path)
        payload.update(applied=True, applied_keys=list(updates.keys()), preview=preview)
        return payload, 200 if payload.get("ok") else 400
    return {
        "ok": True, "applied": False, "config_path": str(path),
        "preview": preview, "updates": safe_updates,
        "secret_keys": secret_keys, "count": len(updates),
    }, 200


_BROWSE_SCRIPT = r"""
import json, sys
try:
    import tkinter as tk
    from tkinter import filedialog
    kind, title, filters_raw = sys.argv[1], sys.argv[2], sys.argv[3]
    filters = json.loads(filters_raw)
    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes('-topmost', True)
    except Exception:
        pass
    root.update()
    if kind == 'dir':
        picked = filedialog.askdirectory(title=title, mustexist=True)
    else:
        picked = filedialog.askopenfilename(title=title, filetypes=[tuple(x) for x in filters])
    print(json.dumps({'ok': True, 'cancelled': not bool(picked), 'path': picked or ''}, ensure_ascii=False))
except Exception as exc:
    print(json.dumps({'ok': False, 'error': 'BROWSE_UNAVAILABLE', 'detail': str(exc)}, ensure_ascii=False))
"""


def _browse_settings_payload(body: dict[str, Any]) -> tuple[dict[str, Any], int]:
    if body.get("interactive") is not True:
        return {"ok": False, "error": "BROWSE_REQUIRES_INTERACTIVE", "cancelled": True,
                "detail": "文件选择器仅接受显式 interactive=true 的桌面交互请求"}, 400
    if os.name != "nt":
        return {"ok": False, "error": "BROWSE_UNSUPPORTED_PLATFORM", "cancelled": True}, 503
    if str(os.environ.get("ARTBOARD_DISABLE_BROWSE", "")).strip().lower() in ("1", "true", "yes", "on"):
        return {"ok": False, "error": "BROWSE_DISABLED", "cancelled": True}, 503
    kind = str(body.get("kind") or "file").strip().lower()
    if kind in ("directory", "folder"):
        kind = "dir"
    if kind not in ("file", "dir"):
        return {"ok": False, "error": "INVALID_PATH_KIND", "cancelled": True}, 400
    title = re.sub(r"[\r\n\x00]", " ", str(body.get("title") or ("选择目录" if kind == "dir" else "选择文件"))).strip()[:80]
    filters: list[list[str]] = []
    raw_filters = body.get("filters")
    if isinstance(raw_filters, list):
        for item in raw_filters[:12]:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                label = re.sub(r"[\r\n\x00]", " ", str(item[0])).strip()[:60]
                pattern = re.sub(r"[\r\n\x00]", " ", str(item[1])).strip()[:160]
                if label and pattern:
                    filters.append([label, pattern])
    if kind == "file" and not filters:
        filters = [["所有文件", "*.*"]]
    try:
        timeout = float(os.environ.get("ARTBOARD_BROWSE_TIMEOUT", "90"))
    except ValueError:
        timeout = 90.0
    timeout = max(5.0, min(timeout, 300.0))
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-c", _BROWSE_SCRIPT, kind, title, json.dumps(filters, ensure_ascii=False)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, creationflags=creationflags,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "BROWSE_TIMEOUT", "cancelled": True,
                "detail": f"文件选择器 {int(timeout)} 秒内未返回，已终止"}, 504
    except OSError as exc:
        return {"ok": False, "error": "BROWSE_UNAVAILABLE", "cancelled": True, "detail": str(exc)}, 503
    lines = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
    data: dict[str, Any] = {}
    if lines:
        try:
            data = json.loads(lines[-1])
        except ValueError:
            data = {}
    if not isinstance(data, dict) or data.get("ok") is not True:
        detail = str(data.get("detail") or (proc.stderr or "")[-300:] or "文件选择器不可用")
        return {"ok": False, "error": "BROWSE_UNAVAILABLE", "cancelled": True, "detail": detail}, 503
    if data.get("cancelled") or not data.get("path"):
        return {"ok": True, "cancelled": True, "path": ""}, 200
    return {"ok": True, "cancelled": False, "path": str(data.get("path") or "")}, 200


def _refresh_state_tool_caps(state: StudioState, config_path: str | Path | None = None) -> None:
    if config_path:
        override = os.environ.get("ARTBOARD_CONFIG_PATH", "").strip()
        if override:
            _apply_config_env_override()
    else:
        _apply_config_env_override()
    _clear_probe_caches()
    try:
        state.tool_caps = scan_mod.probe_tools()
    except Exception:  # noqa: BLE001
        pass


FONT_EXTS = {".ttf", ".otf", ".ttc", ".woff2"}
FONT_MAX_BYTES = 64 * 1024 * 1024
FONT_MIME = {".ttf": "font/ttf", ".otf": "font/otf", ".ttc": "font/collection", ".woff2": "font/woff2"}
FONT_ID_RE = re.compile(r"^(?:builtin|user)_[0-9a-f]{16}$")
_FONTS_LOCK = threading.RLock()
_FONT_META_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_FONT_META_CACHE_LOCK = threading.Lock()


class FontManagerError(Exception):
    def __init__(self, code: str, detail: str = "", status: int = 400) -> None:
        super().__init__(detail or code)
        self.code = code
        self.detail = detail or code
        self.status = status


def _user_fonts_dir() -> Path:
    override = os.environ.get("ARTBOARD_USER_FONTS_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (REPO_ROOT / "fonts" / "user-custom").resolve()


def _user_fonts_manifest_path() -> Path:
    return _user_fonts_dir() / "user_fonts.json"


def _read_user_fonts_manifest() -> dict[str, Any]:
    path = _user_fonts_manifest_path()
    if not path.is_file():
        return {"version": 1, "fonts": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:  # noqa: BLE001
        raise FontManagerError("USER_FONTS_MANIFEST_INVALID", f"user_fonts.json 无法解析: {exc}", 500) from exc
    if not isinstance(data, dict) or not isinstance(data.get("fonts"), list):
        raise FontManagerError("USER_FONTS_MANIFEST_INVALID", "user_fonts.json 结构无效", 500)
    data.setdefault("version", 1)
    return data


def _write_user_fonts_manifest(data: dict[str, Any]) -> None:
    path = _user_fonts_manifest_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_json(path, data)


def _font_name(name_tbl: Any, *name_ids: int) -> str:
    for nid in name_ids:
        try:
            value = name_tbl.getDebugName(nid)
        except Exception:  # noqa: BLE001
            value = None
        if value and str(value).strip():
            return str(value).strip()
    return ""


def _count_font_scripts(cmap: dict[int, Any]) -> tuple[int, int]:
    cjk = latin = 0
    for cp in cmap:
        if not isinstance(cp, int):
            continue
        if (0x3400 <= cp <= 0x4DBF or 0x4E00 <= cp <= 0x9FFF or 0xF900 <= cp <= 0xFAFF
                or 0x20000 <= cp <= 0x2FA1F or 0x30000 <= cp <= 0x323AF):
            cjk += 1
        if (0x0041 <= cp <= 0x005A or 0x0061 <= cp <= 0x007A
                or 0x00C0 <= cp <= 0x024F or 0x1E00 <= cp <= 0x1EFF):
            latin += 1
    return cjk, latin


def _inspect_font_source(font_source: Any, ext: str, *, strict: bool = False) -> dict[str, Any]:
    try:
        from fontTools.ttLib import TTFont  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise FontManagerError("FONTTOOLS_UNAVAILABLE", f"fontTools 不可用: {exc}", 500) from exc
    try:
        font = TTFont(font_source, fontNumber=0, lazy=not strict,
                      recalcBBoxes=False, recalcTimestamp=False)
    except Exception as exc:  # noqa: BLE001
        raise FontManagerError("INVALID_FONT_FILE", f"无法解析字体文件（非字体或已损坏）: {type(exc).__name__}: {exc}", 400) from exc
    try:
        if "name" not in font or "cmap" not in font:
            raise FontManagerError("INVALID_FONT_FILE", "字体缺少 name 或 cmap 表", 400)
        names = font["name"]
        family = _font_name(names, 16, 1, 4) or "Unknown"
        subfamily = _font_name(names, 17, 2) or "Regular"
        full_name = _font_name(names, 4) or (family if subfamily.lower() in ("regular", "normal") else f"{family} {subfamily}")
        try:
            weight = int(font["OS/2"].usWeightClass)
        except Exception:  # noqa: BLE001
            weight = 400
        axes: list[dict[str, Any]] = []
        is_variable = "fvar" in font
        if is_variable:
            try:
                for axis in font["fvar"].axes:
                    axes.append({
                        "tag": str(axis.axisTag),
                        "min": float(axis.minValue),
                        "default": float(axis.defaultValue),
                        "max": float(axis.maxValue),
                    })
            except Exception:  # noqa: BLE001
                axes = []
        try:
            cmap = font.getBestCmap() or {}
        except Exception as exc:  # noqa: BLE001
            raise FontManagerError("INVALID_FONT_FILE", f"cmap 解析失败: {exc}", 400) from exc
        if not cmap:
            raise FontManagerError("INVALID_FONT_FILE", "字体缺少可用的 Unicode 字符映射", 400)
        if strict:
            for tag in ("head", "hhea", "maxp"):
                if tag in font:
                    _ = font[tag]
            try:
                _ = font.getGlyphOrder()
            except Exception as exc:  # noqa: BLE001
                raise FontManagerError("INVALID_FONT_FILE", f"字形表损坏: {exc}", 400) from exc
        cjk_count, latin_count = _count_font_scripts(cmap)
        return {
            "family": family,
            "subfamily": subfamily,
            "full_name": full_name,
            "weight": weight,
            "is_variable": is_variable,
            "axes": axes,
            "cjk_count": cjk_count,
            "latin_count": latin_count,
            "format": ext.lower().lstrip("."),
        }
    except FontManagerError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise FontManagerError("INVALID_FONT_FILE", f"字体解析失败: {type(exc).__name__}: {exc}", 400) from exc
    finally:
        try:
            font.close()
        except Exception:  # noqa: BLE001
            pass


def _inspect_font_file(path: Path, *, strict: bool = False) -> dict[str, Any]:
    ext = path.suffix.lower()
    if ext not in FONT_EXTS:
        raise FontManagerError("UNSUPPORTED_FONT_FORMAT", f"不支持的字体格式: {ext or '(无扩展名)'}", 400)
    try:
        st = path.stat()
    except OSError as exc:
        raise FontManagerError("FONT_READ_FAILED", str(exc), 400) from exc
    if st.st_size > FONT_MAX_BYTES:
        raise FontManagerError("FONT_TOO_LARGE", f"字体超过 {FONT_MAX_BYTES // (1024 * 1024)}MB 上限", 413)
    if st.st_size <= 0:
        raise FontManagerError("INVALID_FONT_FILE", "字体文件为空", 400)
    key = (scan_mod.norm_case(path), st.st_mtime_ns, st.st_size, ext, strict)
    with _FONT_META_CACHE_LOCK:
        cached = _FONT_META_CACHE.get(key)
    if cached is not None:
        return dict(cached)
    meta = _inspect_font_source(str(path), ext, strict=strict)
    with _FONT_META_CACHE_LOCK:
        _FONT_META_CACHE[key] = dict(meta)
    return meta


def _inspect_font_bytes(data: bytes, ext: str) -> dict[str, Any]:
    if ext not in FONT_EXTS:
        raise FontManagerError("UNSUPPORTED_FONT_FORMAT", f"不支持的字体格式: {ext or '(无扩展名)'}", 400)
    if not data:
        raise FontManagerError("INVALID_FONT_FILE", "上传的字体文件为空", 400)
    if len(data) > FONT_MAX_BYTES:
        raise FontManagerError("FONT_TOO_LARGE", f"字体超过 {FONT_MAX_BYTES // (1024 * 1024)}MB 上限", 413)
    return _inspect_font_source(io.BytesIO(data), ext, strict=True)


def _safe_css_family(value: str) -> str:
    cleaned = re.sub(r"[\x00-\x1f\"'\\]", " ", str(value or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:80] or "Artboard Font"


def _weight_range(weight: int, axes: list[dict[str, Any]]) -> list[int]:
    for axis in axes or []:
        if axis.get("tag") == "wght":
            try:
                return [int(round(float(axis["min"]))), int(round(float(axis["max"])))]
            except Exception:  # noqa: BLE001
                break
    return [int(weight), int(weight)]


def _user_font_entry_path(entry: dict[str, Any]) -> Path | None:
    base = _user_fonts_dir()
    if entry.get("copied"):
        stored = str(entry.get("stored_file") or "")
        if not stored or Path(stored).name != stored or stored in (".", ".."):
            return None
        try:
            target = (base / stored).resolve()
            if target == base or base not in target.parents:
                return None
            return target
        except OSError:
            return None
    ref = str(entry.get("reference_path") or "")
    if not ref or not os.path.isabs(ref):
        return None
    try:
        return Path(ref).resolve()
    except OSError:
        return None


def _user_font_item(entry: dict[str, Any]) -> dict[str, Any]:
    fid = str(entry.get("id") or "")
    alias = str(entry.get("alias") or "").strip()
    family = str(entry.get("family") or "Unknown")
    subfamily = str(entry.get("subfamily") or "Regular")
    full_name = str(entry.get("full_name") or family)
    axes = list(entry.get("axes") or [])
    weight = int(entry.get("weight") or 400)
    target = _user_font_entry_path(entry)
    available = bool(target and target.is_file())
    css_family = _safe_css_family(alias or family)
    return {
        "id": fid,
        "name": alias or full_name or family,
        "family": family,
        "subfamily": subfamily,
        "full_name": full_name,
        "alias": alias,
        "weight": weight,
        "weight_range": _weight_range(weight, axes),
        "is_variable": bool(entry.get("is_variable")),
        "axes": axes,
        "cjk_count": int(entry.get("cjk_count") or 0),
        "latin_count": int(entry.get("latin_count") or 0),
        "format": str(entry.get("format") or ""),
        "size_bytes": int(entry.get("size_bytes") or 0),
        "source": "user",
        "license_label": str(entry.get("license_label") or "用户自购/本地私有"),
        "enabled": bool(entry.get("enabled", True)),
        "preview_url": f"/api/fonts/file/{urllib.parse.quote(fid)}",
        "css_family": css_family,
        "preview_family": f"ABP_{fid}",
        "notes": str(entry.get("notes") or ""),
        "filename": str(entry.get("filename") or ""),
        "sha256": str(entry.get("sha256") or ""),
        "copied": bool(entry.get("copied", True)),
        "available": available,
    }


def _builtin_font_license_map() -> dict[str, str]:
    data = _read_json(REPO_ROOT / "fonts" / "download.json", {})
    out: dict[str, str] = {}
    if isinstance(data, dict):
        for key, item in data.items():
            if str(key).startswith("_") or not isinstance(item, dict):
                continue
            lic = str(item.get("license") or "").strip()
            if lic:
                out[str(key).casefold()] = lic
    return out


def _walk_builtin_font_files() -> list[Path]:
    root = (REPO_ROOT / "fonts").resolve()
    user_dir = _user_fonts_dir()
    if not root.is_dir():
        return []
    result: list[Path] = []
    for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        cur = Path(current)
        keep: list[str] = []
        for name in sorted(dirnames):
            full = cur / name
            if name.startswith(".") or name == "user-custom":
                continue
            try:
                resolved = full.resolve()
            except OSError:
                continue
            if resolved == user_dir or user_dir in resolved.parents:
                continue
            keep.append(name)
        dirnames[:] = keep
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            p = cur / name
            if p.suffix.lower() in FONT_EXTS:
                result.append(p)
    return sorted(result, key=lambda p: p.relative_to(root).as_posix().lower())


def _builtin_font_id(path: Path, root: Path | None = None) -> str:
    base = root or (REPO_ROOT / "fonts").resolve()
    try:
        rel = path.resolve().relative_to(base).as_posix()
    except Exception:  # noqa: BLE001
        rel = path.name
    return "builtin_" + hashlib.sha1(rel.encode("utf-8")).hexdigest()[:16]


def _builtin_fonts_index() -> list[tuple[dict[str, Any], Path]]:
    root = (REPO_ROOT / "fonts").resolve()
    licenses = _builtin_font_license_map()
    out: list[tuple[dict[str, Any], Path]] = []
    for path in _walk_builtin_font_files():
        try:
            meta = _inspect_font_file(path, strict=False)
            st = path.stat()
        except (FontManagerError, OSError):
            continue
        rel = path.relative_to(root).as_posix()
        folder = rel.split("/", 1)[0] if "/" in rel else ""
        fid = _builtin_font_id(path, root)
        axes = list(meta.get("axes") or [])
        weight = int(meta.get("weight") or 400)
        family = str(meta.get("family") or "Unknown")
        item = {
            "id": fid,
            "name": str(meta.get("full_name") or family),
            "family": family,
            "subfamily": str(meta.get("subfamily") or "Regular"),
            "full_name": str(meta.get("full_name") or family),
            "alias": "",
            "weight": weight,
            "weight_range": _weight_range(weight, axes),
            "is_variable": bool(meta.get("is_variable")),
            "axes": axes,
            "cjk_count": int(meta.get("cjk_count") or 0),
            "latin_count": int(meta.get("latin_count") or 0),
            "format": str(meta.get("format") or path.suffix.lower().lstrip(".")),
            "size_bytes": int(st.st_size),
            "source": "builtin",
            "license_label": licenses.get(folder.casefold(), "开放许可（详见 fonts/README.md）"),
            "enabled": True,
            "preview_url": f"/api/fonts/file/{urllib.parse.quote(fid)}",
            "css_family": _safe_css_family(family),
            "preview_family": f"ABP_{fid}",
            "notes": f"fonts/{folder}" if folder else "fonts",
            "filename": path.name,
            "sha256": "",
            "copied": False,
            "available": True,
        }
        out.append((item, path))
    return out


def _list_fonts_payload() -> dict[str, Any]:
    manifest = _read_user_fonts_manifest()
    user_items = [_user_font_item(e) for e in manifest.get("fonts") or [] if isinstance(e, dict) and e.get("id")]
    user_items.sort(key=lambda item: str(item.get("id")), reverse=False)
    builtin_items = [item for item, _ in _builtin_fonts_index()]
    fonts = user_items + builtin_items
    return {
        "ok": True,
        "count": len(fonts),
        "fonts": fonts,
        "counts": {
            "total": len(fonts),
            "builtin": len(builtin_items),
            "user": len(user_items),
            "enabled": sum(1 for f in fonts if f.get("enabled")),
        },
        "user_fonts_dir": str(_user_fonts_dir()),
        "manifest_path": str(_user_fonts_manifest_path()),
    }


def _resolve_font_file(font_id: str) -> tuple[Path, str]:
    fid = urllib.parse.unquote(str(font_id or "")).strip()
    if not fid or "\x00" in fid or any(ch in fid for ch in ("/", "\\")) or ".." in fid:
        raise FontManagerError("PATH_NOT_ALLOWED", "非法的字体文件标识", 403)
    if not FONT_ID_RE.match(fid):
        raise FontManagerError("FONT_NOT_FOUND", "字体不存在", 404)
    if fid.startswith("builtin_"):
        root = (REPO_ROOT / "fonts").resolve()
        for path in _walk_builtin_font_files():
            if _builtin_font_id(path, root) == fid:
                target = path.resolve()
                if root not in target.parents or not target.is_file():
                    raise FontManagerError("FONT_NOT_FOUND", "字体不存在", 404)
                return target, FONT_MIME.get(target.suffix.lower(), "application/octet-stream")
        raise FontManagerError("FONT_NOT_FOUND", "字体不存在", 404)
    manifest = _read_user_fonts_manifest()
    for entry in manifest.get("fonts") or []:
        if isinstance(entry, dict) and entry.get("id") == fid:
            target = _user_font_entry_path(entry)
            if target is None:
                raise FontManagerError("PATH_NOT_ALLOWED", "字体路径越界", 403)
            if not target.is_file():
                raise FontManagerError("FONT_FILE_MISSING", "字体文件已不存在", 404)
            return target, FONT_MIME.get(target.suffix.lower(), "application/octet-stream")
    raise FontManagerError("FONT_NOT_FOUND", "字体不存在", 404)


def _clean_font_filename(filename: str, ext: str) -> str:
    base = Path(str(filename or "").replace("\\", "/")).name
    base = re.sub(r"[\x00-\x1f<>:\"/\\|?*]+", "_", base).strip(" .")
    base = base[:140] or f"paid-font{ext}"
    if not Path(base).suffix:
        base += ext
    return base


def _clean_text_field(value: Any, limit: int) -> str:
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\r\n]+", " ", str(value or ""))
    return text.strip()[:limit]


def _store_user_font(data: bytes, filename: str, ext: str, *, copy: bool = True,
                     copy_source: Path | None = None, alias: str = "", notes: str = "") -> tuple[dict[str, Any], bool]:
    if ext not in FONT_EXTS:
        raise FontManagerError("UNSUPPORTED_FONT_FORMAT", f"不支持的字体格式: {ext or '(无扩展名)'}", 400)
    if len(data) > FONT_MAX_BYTES:
        raise FontManagerError("FONT_TOO_LARGE", f"字体超过 {FONT_MAX_BYTES // (1024 * 1024)}MB 上限", 413)
    if not copy and copy_source is None:
        raise FontManagerError("MISSING_SOURCE_PATH", "仅引用模式需要本机绝对路径", 400)
    meta = _inspect_font_bytes(data, ext)
    sha = hashlib.sha256(data).hexdigest()
    fid = "user_" + sha[:16]
    base = _clean_font_filename(filename, ext)
    with _FONTS_LOCK:
        manifest = _read_user_fonts_manifest()
        entries = manifest.setdefault("fonts", [])
        for existing in entries:
            if isinstance(existing, dict) and existing.get("sha256") == sha:
                return _user_font_item(existing), True
        user_dir = _user_fonts_dir()
        user_dir.mkdir(parents=True, exist_ok=True)
        stored_file = ""
        reference_path = ""
        dest: Path | None = None
        if copy:
            stored_file = f"{fid}{ext}"
            dest = user_dir / stored_file
            tmp = dest.with_name(f"{dest.name}.{os.getpid()}.{time.time_ns()}.tmp")
            try:
                tmp.write_bytes(data)
                os.replace(tmp, dest)
            except OSError as exc:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
                raise FontManagerError("FONT_STORE_FAILED", f"字体写入私有库失败: {exc}", 500) from exc
        else:
            reference_path = str(copy_source.resolve()) if copy_source else ""
        entry = {
            "id": fid,
            "sha256": sha,
            "filename": base,
            "stored_file": stored_file,
            "reference_path": reference_path,
            "copied": bool(copy),
            "alias": _clean_text_field(alias, 80),
            "notes": _clean_text_field(notes, 500),
            "license_label": "用户自购/本地私有",
            "enabled": True,
            "added_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "size_bytes": len(data),
            **meta,
        }
        entries.append(entry)
        manifest["version"] = 1
        try:
            _write_user_fonts_manifest(manifest)
        except Exception:
            if dest is not None:
                try:
                    dest.unlink(missing_ok=True)
                except OSError:
                    pass
            raise
        return _user_font_item(entry), False


def _import_font_path_payload(body: dict[str, Any]) -> tuple[dict[str, Any], int]:
    raw_path = str(body.get("path") or "").strip().strip('"')
    if not raw_path:
        return {"ok": False, "error": "MISSING_PATH", "detail": "请填写本机字体的绝对路径"}, 400
    expanded = os.path.expandvars(os.path.expanduser(raw_path))
    if "\x00" in expanded or not os.path.isabs(expanded):
        return {"ok": False, "error": "PATH_NOT_ABSOLUTE", "detail": "仅支持本机绝对路径"}, 400
    src = Path(expanded).resolve()
    ext = src.suffix.lower()
    if ext not in FONT_EXTS:
        return {"ok": False, "error": "UNSUPPORTED_FONT_FORMAT", "detail": f"仅支持 .ttf / .otf / .woff2 / .ttc，收到 {ext or '(无)'}"}, 400
    if not src.is_file():
        return {"ok": False, "error": "FONT_FILE_NOT_FOUND", "detail": f"找不到字体文件: {src}"}, 400
    try:
        size = src.stat().st_size
    except OSError as exc:
        return {"ok": False, "error": "FONT_READ_FAILED", "detail": str(exc)}, 400
    if size > FONT_MAX_BYTES:
        return {"ok": False, "error": "FONT_TOO_LARGE", "detail": "字体超过 64MB 上限"}, 413
    copy_flag = True
    if isinstance(body.get("copy"), bool):
        copy_flag = bool(body["copy"])
    elif str(body.get("mode") or "").strip().lower() in ("reference", "ref", "link"):
        copy_flag = False
    try:
        data = src.read_bytes()
    except OSError as exc:
        return {"ok": False, "error": "FONT_READ_FAILED", "detail": str(exc)}, 400
    try:
        font, deduplicated = _store_user_font(
            data, src.name, ext, copy=copy_flag, copy_source=src,
            alias=str(body.get("alias") or ""), notes=str(body.get("notes") or ""),
        )
    except FontManagerError as exc:
        return {"ok": False, "error": exc.code, "detail": exc.detail}, exc.status
    return {"ok": True, "font": font, "deduplicated": deduplicated, "copy": copy_flag,
            "count": len(_read_user_fonts_manifest().get("fonts") or [])}, 200


def _parse_multipart_font(raw: bytes, content_type: str) -> tuple[bytes, str, dict[str, str]]:
    m = re.search(r"boundary=(?:\"([^\"]+)\"|([^;\s]+))", content_type or "", re.I)
    if not m:
        raise FontManagerError("INVALID_MULTIPART", "multipart/form-data 缺少 boundary", 400)
    boundary = (m.group(1) or m.group(2) or "").strip()
    if not boundary:
        raise FontManagerError("INVALID_MULTIPART", "multipart boundary 为空", 400)
    delimiter = b"--" + boundary.encode("latin-1", errors="ignore")
    file_bytes: bytes | None = None
    filename = ""
    fields: dict[str, str] = {}
    for chunk in raw.split(delimiter)[1:]:
        if chunk.startswith(b"--"):
            break
        if chunk.startswith(b"\r\n"):
            chunk = chunk[2:]
        elif chunk.startswith(b"\n"):
            chunk = chunk[1:]
        header_blob, sep, data = chunk.partition(b"\r\n\r\n")
        if not sep:
            header_blob, sep, data = chunk.partition(b"\n\n")
        if not sep:
            continue
        if data.endswith(b"\r\n"):
            data = data[:-2]
        elif data.endswith(b"\n"):
            data = data[:-1]
        headers = header_blob.decode("utf-8", errors="replace")
        name_m = re.search(r'\bname="([^"]*)"', headers)
        if not name_m:
            continue
        field_name = name_m.group(1)
        filename_m = re.search(r'\bfilename="([^"]*)"', headers)
        if filename_m is not None and file_bytes is None:
            dec_name = filename_m.group(1)
            if "filename*=utf-8''" in headers.lower():
                fn_m = re.search(r"filename\*=utf-8''([^;\r\n]+)", headers, re.I)
                if fn_m:
                    dec_name = urllib.parse.unquote(fn_m.group(1).strip().strip('"'))
            filename = dec_name or "font.ttf"
            file_bytes = data
        elif filename_m is None:
            fields[field_name] = data.decode("utf-8", errors="replace")
    if file_bytes is None:
        raise FontManagerError("MISSING_FONT_FILE", "multipart 请求中缺少字体文件字段（file）", 400)
    return file_bytes, filename, fields


def _decode_base64_font(body: dict[str, Any]) -> tuple[bytes, str]:
    filename = str(body.get("filename") or body.get("name") or "").strip()
    b64 = body.get("content_base64", body.get("data", body.get("content", body.get("base64"))))
    if not isinstance(b64, str) or not b64.strip():
        raise FontManagerError("MISSING_FONT_FILE", "缺少 base64 字体内容（content_base64 / data）", 400)
    text = b64.strip()
    if text.lower().startswith("data:") and "," in text:
        text = text.split(",", 1)[1]
    text = "".join(text.split())
    if not filename:
        filename = str(body.get("filename") or "font.ttf")
    ext = Path(filename).suffix.lower()
    if ext not in FONT_EXTS:
        raise FontManagerError("UNSUPPORTED_FONT_FORMAT", f"仅支持 .ttf / .otf / .woff2 / .ttc，收到 {ext or '(无)'}", 400)
    if len(text) > int(FONT_MAX_BYTES * 4 / 3) + 4096:
        raise FontManagerError("FONT_TOO_LARGE", "字体超过 64MB 上限", 413)
    text += "=" * ((4 - len(text) % 4) % 4)
    try:
        data = base64.b64decode(text, validate=True)
    except Exception as exc:  # noqa: BLE001
        raise FontManagerError("INVALID_BASE64", f"字体 base64 解码失败: {exc}", 400) from exc
    return data, filename


def _font_upload_payload(raw: bytes, content_type: str) -> tuple[dict[str, Any], int]:
    try:
        ctype = (content_type or "").lower()
        if ctype.startswith("multipart/form-data"):
            data, filename, fields = _parse_multipart_font(raw, content_type)
            alias, notes = fields.get("alias", ""), fields.get("notes", "")
        else:
            try:
                body = json.loads(raw.decode("utf-8")) if raw else {}
            except Exception as exc:  # noqa: BLE001
                raise FontManagerError("INVALID_JSON", f"上传请求 JSON 无法解析: {exc}", 400) from exc
            if not isinstance(body, dict):
                raise FontManagerError("INVALID_JSON", "上传请求 JSON 必须为对象", 400)
            data, filename = _decode_base64_font(body)
            alias, notes = str(body.get("alias") or ""), str(body.get("notes") or "")
        ext = Path(filename).suffix.lower()
        if ext not in FONT_EXTS:
            raise FontManagerError("UNSUPPORTED_FONT_FORMAT", f"仅支持 .ttf / .otf / .woff2 / .ttc，收到 {ext or '(无)'}", 400)
        font, deduplicated = _store_user_font(data, filename, ext, copy=True, alias=alias, notes=notes)
    except FontManagerError as exc:
        return {"ok": False, "error": exc.code, "detail": exc.detail}, exc.status
    return {"ok": True, "font": font, "deduplicated": deduplicated,
            "count": len(_read_user_fonts_manifest().get("fonts") or [])}, 200


def _patch_font_payload(font_id: str, body: dict[str, Any]) -> tuple[dict[str, Any], int]:
    fid = urllib.parse.unquote(str(font_id or "")).strip()
    if not fid or "\x00" in fid or any(ch in fid for ch in ("/", "\\")) or ".." in fid:
        return {"ok": False, "error": "PATH_NOT_ALLOWED"}, 403
    if fid.startswith("builtin_"):
        return {"ok": False, "error": "BUILTIN_FONT_READONLY", "detail": "内置开放许可字体不可修改"}, 403
    if not FONT_ID_RE.match(fid):
        return {"ok": False, "error": "FONT_NOT_FOUND"}, 404
    try:
        with _FONTS_LOCK:
            manifest = _read_user_fonts_manifest()
            entry = next((e for e in manifest.get("fonts") or [] if isinstance(e, dict) and e.get("id") == fid), None)
            if entry is None:
                return {"ok": False, "error": "FONT_NOT_FOUND"}, 404
            changed = False
            if "alias" in body:
                if not isinstance(body.get("alias"), str):
                    return {"ok": False, "error": "INVALID_ALIAS", "detail": "alias 必须为文本"}, 400
                entry["alias"] = _clean_text_field(body.get("alias"), 80)
                changed = True
            if "notes" in body:
                if not isinstance(body.get("notes"), str):
                    return {"ok": False, "error": "INVALID_NOTES", "detail": "notes 必须为文本"}, 400
                entry["notes"] = _clean_text_field(body.get("notes"), 500)
                changed = True
            if "enabled" in body:
                if not isinstance(body.get("enabled"), bool):
                    return {"ok": False, "error": "INVALID_ENABLED", "detail": "enabled 必须为布尔值"}, 400
                entry["enabled"] = body["enabled"]
                changed = True
            if not changed:
                return {"ok": False, "error": "EMPTY_UPDATE"}, 400
            _write_user_fonts_manifest(manifest)
            return {"ok": True, "font": _user_font_item(entry)}, 200
    except FontManagerError as exc:
        return {"ok": False, "error": exc.code, "detail": exc.detail}, exc.status


def _delete_font_payload(font_id: str) -> tuple[dict[str, Any], int]:
    fid = urllib.parse.unquote(str(font_id or "")).strip()
    if not fid or "\x00" in fid or any(ch in fid for ch in ("/", "\\")) or ".." in fid:
        return {"ok": False, "error": "PATH_NOT_ALLOWED"}, 403
    if fid.startswith("builtin_"):
        return {"ok": False, "error": "BUILTIN_FONT_DELETE_FORBIDDEN", "detail": "内置开放许可字体禁止删除（403）"}, 403
    if not FONT_ID_RE.match(fid):
        return {"ok": False, "error": "FONT_NOT_FOUND"}, 404
    try:
        with _FONTS_LOCK:
            manifest = _read_user_fonts_manifest()
            entries = manifest.get("fonts") or []
            entry = next((e for e in entries if isinstance(e, dict) and e.get("id") == fid), None)
            if entry is None:
                return {"ok": False, "error": "FONT_NOT_FOUND"}, 404
            deleted_file = False
            if entry.get("copied"):
                target = _user_font_entry_path(entry)
                if target is not None and target.is_file():
                    base = _user_fonts_dir()
                    if base in target.parents:
                        try:
                            target.unlink()
                            deleted_file = True
                        except OSError as exc:
                            return {"ok": False, "error": "FONT_DELETE_FAILED", "detail": str(exc)}, 500
            manifest["fonts"] = [e for e in entries if not (isinstance(e, dict) and e.get("id") == fid)]
            _write_user_fonts_manifest(manifest)
            return {"ok": True, "deleted": fid, "deleted_file": deleted_file,
                    "count": len(manifest["fonts"])}, 200
    except FontManagerError as exc:
        return {"ok": False, "error": exc.code, "detail": exc.detail}, exc.status


def _inspect_wechat_html(content: str, title_fallback: str = "未命名图文") -> dict[str, Any]:
    m = re.search(r"<title>(.*?)</title>", content, re.I | re.S)
    title = m.group(1).strip() if m else title_fallback
    srcs = re.findall(r"<img\b[^>]*\bsrc\s*=\s*['\"]([^'\"]+)['\"]", content, re.I)
    local_images: list[str] = []
    for s in srcs:
        sl = s.strip().lower()
        if not sl or sl.startswith(("http://", "https://", "data:")):
            continue
        local_images.append(s.strip())
    text_only = re.sub(r"<[^>]+>", "", re.sub(r"<(script|style)[^>]*>.*?</\1>", "", content, flags=re.I | re.S))
    char_count = len(re.sub(r"\s+", "", text_only))
    warnings: list[str] = []
    if local_images:
        warnings.append(f"检测到 {len(local_images)} 张本地/相对路径图片，预览已通过 base href 正常渲染；直接粘贴到公众号后台时，建议先将图片上传至公众号素材库或使用公网图床/内联 data URI。")
    return {
        "title": title,
        "img_count": len(srcs),
        "local_images": local_images[:20],
        "warnings": warnings,
        "char_count": char_count,
    }


def _load_extra_workspaces() -> list[Path]:
    out: list[Path] = []
    seen: set[str] = set()
    try:
        raw = cfg_mod.read_config().get("extra_workspaces") or []
    except Exception:
        raw = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, str) or not item.strip():
                continue
            try:
                p = Path(item.strip()).expanduser().resolve()
                if p.is_dir():
                    norm = os.path.normcase(str(p))
                    if norm not in seen:
                        seen.add(norm)
                        out.append(p)
            except OSError:
                continue
    return out


_WECHAT_NAME_RE = re.compile(r"(wechat|gzh|mp_|公众号|推文|wechat[_-]?oa|article)", re.I)
_FIXED_CANVAS_RE = re.compile(
    r"(width\s*:\s*(?:1080|1200|1242|1440|1920|2560|3840)px|data-artboard-canvas|reveal\.js|class=[\"'][^\"']*\bslide\b|class=[\"'][^\"']*\bposter\b)",
    re.I,
)
_WECHAT_MARKER_RE = re.compile(
    r"(mp\.weixin\.qq\.com|rich_media_content|id=[\"']js_content[\"']|data-artboard-type=[\"']wechat|data-wechat|max-width\s*:\s*677px|wx_fmt=)",
    re.I,
)


def _is_wechat_article_html(path: Path, content: str, info: dict[str, Any]) -> bool:
    """严格识别真正的公众号文稿，排除固定画布海报、PPT、工具前端页等非公众号 HTML。"""
    low_parts = [part.lower() for part in path.parts]
    if any(p in ("dist", "material-viewer", "review", "templates", "frontend") for p in low_parts):
        return False
    name_hit = bool(_WECHAT_NAME_RE.search(path.name) or _WECHAT_NAME_RE.search(path.parent.name))
    marker_hit = bool(_WECHAT_MARKER_RE.search(content))
    if name_hit or marker_hit:
        return True
    # 排除固定画布海报 / 幻灯片 / src/index.html 工程画布
    if path.name.lower() == "index.html" and path.parent.name.lower() == "src":
        return False
    if _FIXED_CANVAS_RE.search(content):
        return False
    # 无显式标记时，仅当存在典型长文排版结构（足够正文 + 段落/section 且无 script 交互页）才识别
    char_count = int(info.get("char_count") or 0)
    has_flow = bool(re.search(r"<(section|article|p)\b", content, re.I))
    has_script_app = bool(re.search(r"<script\b[^>]*\b(type=[\"']module|src=)", content, re.I))
    return char_count >= 160 and has_flow and not has_script_app


def _scan_wechat_articles(
    root: Path,
    workspace_dir: Path | None = None,
    extra_workspaces: list[Path] | None = None,
    include_all: bool = False,
) -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    seen_abs: set[str] = set()

    def scan_base(base: Path, mount_prefix: str, scope_label: str) -> None:
        if not base or not base.is_dir():
            return
        candidates = sorted(base.rglob("*.html"), key=lambda x: x.stat().st_mtime, reverse=True)
        for p in candidates:
            if len(articles) >= 40:
                return
            ap = os.path.normcase(str(p.resolve()))
            if ap in seen_abs:
                continue
            rel_parts = [part.lower() for part in p.relative_to(base).parts]
            if any(part in IGNORE_DIR_NAMES or part.startswith(".") for part in rel_parts):
                continue
            if p.name.endswith(".preview-copy.html"):
                continue
            seen_abs.add(ap)
            try:
                content = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            info = _inspect_wechat_html(content, p.stem)
            is_wechat = _is_wechat_article_html(p, content, info)
            if not include_all and not is_wechat:
                continue
            rel = p.relative_to(base).as_posix()
            parent_rel = p.parent.relative_to(base).as_posix()
            base_url = f"/{mount_prefix}/" if parent_rel in ("", ".") else f"/{mount_prefix}/{urllib.parse.quote(parent_rel)}/"
            proj_name = rel.split("/")[0] if (mount_prefix.startswith("workspace") and "/" in rel) else base.name
            articles.append({
                "id": f"{mount_prefix}:{rel}",
                "title": info["title"],
                "project_name": proj_name,
                "scope": scope_label,
                "rel_path": rel,
                "base_url": base_url,
                "is_wechat": is_wechat,
                "img_count": info["img_count"],
                "local_images": info["local_images"],
                "warnings": info["warnings"],
                "char_count": info["char_count"],
                "size_bytes": p.stat().st_size,
                "mtime": int(p.stat().st_mtime),
                "html": content,
            })

    scan_base(root, "project", "active")
    if workspace_dir and workspace_dir.is_dir():
        scan_base(workspace_dir, "workspace", "workspace")
    for idx_ew, ew in enumerate(extra_workspaces or []):
        if ew and ew.is_dir():
            scan_base(ew, f"workspace-extra/{idx_ew}", "workspace")
    return articles


def _render_wechat_long_image(html: str, base_url: str, width: int, port: int) -> bytes:
    """将超长公众号图文按安全断点分段截图并无损拼接为完整长图 PNG，突破浏览器单张截图高度上限。"""
    import io
    from PIL import Image
    from playwright.sync_api import sync_playwright

    width = max(320, min(900, int(width or 375)))
    dpr = 2
    max_slice_css_h = 4400  # 2x DPR = 8800px，远低于 Chromium 16384px 纹理上限
    base_tag = ""
    if base_url:
        full_base = base_url if base_url.startswith(("http://", "https://")) else f"http://{LOOPBACK}:{port}{base_url}"
        base_tag = f'<base href="{full_base}">'
    doc_html = (
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
        + base_tag
        + "<style>html,body{margin:0;padding:0;background:#fff;color:#18181b;"
        + "font-family:'PingFang SC','Microsoft YaHei UI',system-ui,sans-serif;"
        + "line-height:1.75;word-break:break-word;}img{max-width:100%!important;height:auto!important;display:block;}"
        + ".wx-export-wrap{padding:20px 16px 32px;box-sizing:border-box;width:100%;}</style></head>"
        + f"<body><div class='wx-export-wrap'>{html}</div></body></html>"
    )

    with sync_playwright() as p:
        launch_kwargs: dict[str, Any] = {"headless": True}
        browser_path = str(cfg_mod.cfg("chromium") or "").strip()
        if browser_path and Path(browser_path).is_file():
            launch_kwargs["executable_path"] = browser_path
        try:
            browser = p.chromium.launch(**launch_kwargs)
        except Exception:
            browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(viewport={"width": width, "height": 1200}, device_scale_factor=dpr)
            page = ctx.new_page()
            page.set_content(doc_html, wait_until="networkidle", timeout=30000)
            page.evaluate("""async () => {
                if (document.fonts && document.fonts.ready) { try { await document.fonts.ready; } catch {} }
                const imgs = Array.from(document.images || []);
                await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(r => {
                    img.onload = r; img.onerror = r; setTimeout(r, 4000);
                })));
            }""")
            # 计算安全断点列表（优先在块级元素边界切分，避免文字/图片被腰斩）
            breaks: list[int] = page.evaluate("""(maxSlice) => {
                const totalH = Math.max(100, Math.ceil(Math.max(
                    document.documentElement.scrollHeight,
                    document.body.scrollHeight
                )));
                if (totalH <= maxSlice) return [0, totalH];
                const els = Array.from(document.querySelectorAll('section, p, h1, h2, h3, h4, img, figure, blockquote, pre, table, ul, ol, hr, .wx-export-wrap > div'));
                const edges = new Set([0, totalH]);
                for (const el of els) {
                    const r = el.getBoundingClientRect();
                    if (r.height > 2) {
                        const top = Math.max(0, Math.floor(r.top + window.scrollY));
                        const bot = Math.min(totalH, Math.ceil(r.bottom + window.scrollY));
                        edges.add(top);
                        edges.add(bot);
                    }
                }
                const sorted = Array.from(edges).sort((a, b) => a - b);
                const cuts = [0];
                let cur = 0;
                while (cur < totalH) {
                    const target = cur + maxSlice;
                    if (target >= totalH) { cuts.push(totalH); break; }
                    let best = -1;
                    for (let i = sorted.length - 1; i >= 0; i--) {
                        const y = sorted[i];
                        if (y <= target && y > cur + Math.floor(maxSlice * 0.45)) {
                            best = y; break;
                        }
                    }
                    const nextY = best > cur ? best : target;
                    cuts.push(nextY);
                    cur = nextY;
                }
                return cuts;
            }""", max_slice_css_h)

            slices: list[Image.Image] = []
            for i in range(len(breaks) - 1):
                y0 = int(breaks[i])
                y1 = int(breaks[i + 1])
                sh = max(1, y1 - y0)
                page.set_viewport_size({"width": width, "height": min(sh, max_slice_css_h)})
                page.evaluate(f"window.scrollTo(0, {y0})")
                raw_png = page.screenshot(type="png", clip={"x": 0, "y": 0, "width": width, "height": sh})
                slices.append(Image.open(io.BytesIO(raw_png)).convert("RGBA"))
            ctx.close()
        finally:
            browser.close()

    if len(slices) == 1:
        buf = io.BytesIO()
        slices[0].save(buf, format="PNG", optimize=True)
        return buf.getvalue()
    out_w = max(im.width for im in slices)
    out_h = sum(im.height for im in slices)
    canvas = Image.new("RGBA", (out_w, out_h), (255, 255, 255, 255))
    offset_y = 0
    for im in slices:
        canvas.paste(im, (0, offset_y))
        offset_y += im.height
    buf = io.BytesIO()
    canvas.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _start_tool_install(state: StudioState, tool: str, force: bool = False) -> dict[str, Any]:
    tool_key = str(tool or "").strip().lower()
    script_map = {
        "kiln": "setup_kiln.py",
        "ffmpeg": "setup_ffmpeg.py",
        "arachne": "setup_arachne.py",
    }
    if tool_key not in script_map:
        return {"ok": False, "error": "UNSUPPORTED_TOOL", "detail": "仅支持 kiln、ffmpeg 或 arachne 一键下载更新"}
    script_name = script_map[tool_key]
    script_path = REPO_ROOT / "scripts" / script_name
    if not script_path.is_file():
        return {"ok": False, "error": "SCRIPT_MISSING", "detail": f"未找到安装脚本 {script_name}"}
    with state._install_lock:
        existing = state.tool_install_jobs.get(tool_key)
        if existing and existing.get("status") == "running":
            return {"ok": True, "job": dict(existing)}
        job = {
            "tool": tool_key,
            "status": "running",
            "started_at": int(time.time()),
            "finished_at": 0,
            "message": f"正在下载/更新 {tool_key.upper()}…",
            "log": [],
        }
        state.tool_install_jobs[tool_key] = job

    def runner() -> None:
        cmd = [sys.executable, str(script_path)]
        if force:
            cmd.append("--force")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        lines: list[str] = []
        try:
            proc = subprocess.Popen(
                cmd, cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", creationflags=creationflags,
            )
            assert proc.stdout is not None
            for line in proc.stdout:
                s = line.rstrip()
                if s:
                    lines.append(s)
                    if len(lines) > 80:
                        lines = lines[-80:]
                    with state._install_lock:
                        job["log"] = list(lines)
                        job["message"] = s[:140]
            rc = proc.wait(timeout=300)
            _clear_probe_caches()
            _refresh_state_tool_caps(state)
            with state._install_lock:
                job["finished_at"] = int(time.time())
                if rc == 0:
                    job["status"] = "ok"
                    job["message"] = f"{tool_key.upper()} 安装/更新完成"
                else:
                    job["status"] = "error"
                    job["message"] = (lines[-1] if lines else f"安装退出码 {rc}")[:180]
        except Exception as exc:  # noqa: BLE001
            with state._install_lock:
                job["finished_at"] = int(time.time())
                job["status"] = "error"
                job["message"] = f"执行异常: {type(exc).__name__}: {exc}"

    threading.Thread(target=runner, daemon=True).start()
    return {"ok": True, "job": dict(job)}


def _convert_material_recording(state: StudioState, webm_bytes: bytes, fmt: str, fps: int = 15) -> tuple[bytes, str, str]:
    import tempfile
    fmt = "gif" if str(fmt).lower() == "gif" else "mp4"
    ffmpeg_info = state.tool_caps.get("ffmpeg") or {}
    ff_path = str(ffmpeg_info.get("path") or cfg_mod.cfg("ffmpeg") or "").strip()
    if not ff_path or not Path(ff_path).is_file():
        _refresh_state_tool_caps(state)
        ff_path = str((state.tool_caps.get("ffmpeg") or {}).get("path") or "").strip()
    if not ff_path:
        raise RuntimeError("FFMPEG_MISSING")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    with tempfile.TemporaryDirectory(prefix="artboard-rec-") as td:
        in_path = Path(td) / "input.webm"
        out_path = Path(td) / f"output.{fmt}"
        in_path.write_bytes(webm_bytes)
        if fmt == "mp4":
            cmd = [
                ff_path, "-y", "-i", str(in_path),
                "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                str(out_path),
            ]
            mime = "video/mp4"
        else:
            fps_clamped = max(8, min(24, int(fps or 15)))
            vf = (
                f"fps={fps_clamped},scale=720:-1:flags=lanczos,"
                "split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];"
                "[s1][p]paletteuse=dither=bayer:bayer_scale=3"
            )
            cmd = [ff_path, "-y", "-i", str(in_path), "-vf", vf, str(out_path)]
            mime = "image/gif"
        proc = subprocess.run(cmd, capture_output=True, timeout=180, creationflags=creationflags)
        if proc.returncode != 0 or not out_path.is_file():
            err_txt = (proc.stderr or b"").decode("utf-8", errors="replace")[-300:]
            raise RuntimeError(f"FFMPEG_FAILED: {err_txt}")
        return out_path.read_bytes(), mime, fmt


def make_handler(state: StudioState):
    class StudioHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            pass

        def _send_json(self, payload: Any, status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path) -> None:
            if not path.is_file():
                self._send_json({"ok": False, "error": "NOT_FOUND"}, 404)
                return
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", _guess_mime(path))
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _send_bytes(self, data: bytes, content_type: str, headers: dict[str, str] | None = None) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (headers or {}).items():
                self.send_header(k, str(v))
            self.end_headers()
            self.wfile.write(data)

        def _handle_thumb(self, qs: dict[str, list[str]]) -> None:
            pid = (qs.get("project_id") or [""])[0].strip()
            rel = (qs.get("rel") or [""])[0]
            try:
                width = int((qs.get("w") or ["480"])[0])
            except ValueError:
                self._send_json({"ok": False, "error": "INVALID_WIDTH"}, 400)
                return
            width = max(16, min(width, 2048))
            if not pid:
                self._send_json({"ok": False, "error": "MISSING_PROJECT_ID"}, 400)
                return
            with state.lock:
                root = state.resolve_project_root(pid)
            if root is None:
                self._send_json({"ok": False, "error": "PROJECT_NOT_FOUND"}, 404)
                return
            target, err = scan_mod.resolve_project_rel(root, rel)
            if target is None:
                self._send_json({"ok": False, "error": err}, 403 if err == "PATH_NOT_ALLOWED" else 404)
                return
            if target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
                self._send_json({"ok": False, "error": "UNSUPPORTED_FORMAT"}, 415)
                return
            rel_norm = scan_mod.normalize_rel(rel) or ""
            res = scan_mod.get_or_build_thumbnail(target, pid, rel_norm, width, state.thumb_cache_dir)
            if res.get("cache") == "error":
                state.record_error("thumb", "THUMB_FAILED", str(res.get("error") or ""))
                self._send_json({"ok": False, "error": str(res.get("error") or "THUMB_FAILED")}, 500)
                return
            try:
                data = Path(res["path"]).read_bytes()
            except OSError as exc:
                self._send_json({"ok": False, "error": f"THUMB_READ_FAILED: {exc}"}, 500)
                return
            self._send_bytes(data, "image/jpeg", {
                "X-Thumb-Cache": str(res.get("cache") or ""),
                "X-Thumb-Key": str(res.get("key") or ""),
                "X-Thumb-Width": str(width),
            })

        def _read_body_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0:
                return {}
            raw = self.rfile.read(min(length, 8 * 1024 * 1024))
            try:
                val = json.loads(raw.decode("utf-8"))
                return val if isinstance(val, dict) else {}
            except Exception:
                return {}

        def _require_local_request(self) -> bool:
            host = self.headers.get("Host", "")
            origin = self.headers.get("Origin", "http://" + host)
            if (host not in (f"127.0.0.1:{state.port}", f"localhost:{state.port}")
                    or origin != "http://" + host
                    or self.client_address[0] != LOOPBACK):
                self._send_json({"ok": False, "error": "FORBIDDEN"}, 403)
                return False
            return True

        def _read_raw_body(self, max_bytes: int) -> bytes | None:
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                self._send_json({"ok": False, "error": "INVALID_CONTENT_LENGTH"}, 400)
                return None
            if length < 0 or length > max_bytes:
                self._send_json({"ok": False, "error": "PAYLOAD_TOO_LARGE",
                                 "detail": f"请求体超过上限 {max_bytes} 字节"}, 413)
                self.close_connection = True
                return None
            if length == 0:
                return b""
            data = self.rfile.read(length)
            if len(data) != length:
                self._send_json({"ok": False, "error": "INCOMPLETE_BODY"}, 400)
                self.close_connection = True
                return None
            return data

        def _send_stream_file(self, target: Path, content_type: str,
                              cache_control: str = "public, max-age=3600") -> None:
            try:
                st = target.stat()
            except OSError as exc:
                self._send_json({"ok": False, "error": f"FILE_READ_FAILED: {exc}"}, 404)
                return
            etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(st.st_size))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", cache_control)
            self.send_header("ETag", etag)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            with target.open("rb") as stream:
                for chunk in iter(lambda: stream.read(256 * 1024), b""):
                    self.wfile.write(chunk)

        def _handle_font_upload(self) -> None:
            ctype = self.headers.get("Content-Type", "")
            is_multipart = ctype.lower().startswith("multipart/form-data")
            cap = (FONT_MAX_BYTES + 4 * 1024 * 1024) if is_multipart else (96 * 1024 * 1024)
            raw = self._read_raw_body(cap)
            if raw is None:
                return
            payload, status = _font_upload_payload(raw, ctype)
            self._send_json(payload, status)

        def _resolve_target_root(self, pid: str, *, fallback_state_root: bool = True
                                 ) -> tuple[Path | None, str, int, dict[str, Any] | None]:
            """按显式 project_id 解析目标根；缺省时仅读/兼容路径可回落当前 active root。"""
            pid = str(pid or "").strip()
            if pid:
                with state.lock:
                    root = state.resolve_project_root(pid)
                if root is None:
                    return None, pid, 404, {"ok": False, "error": "PROJECT_NOT_FOUND", "project_id": pid}
                return root, pid, 200, None
            if fallback_state_root:
                root = state.root
                pid = scan_mod.lookup_project_id_for_dir(root, state.index)
                return root, pid, 200, None
            return None, "", 400, {"ok": False, "error": "MISSING_PROJECT_ID",
                                   "detail": "写请求必须携带显式 project_id"}

        def _publish_annotations(self, root: Path, pid: str, res: dict[str, Any], action: str) -> None:
            try:
                state.broker.publish({
                    "type": "notes_updated",
                    "action": action,
                    "project_id": pid,
                    "root": str(root),
                    "count": int(res.get("count") or len(res.get("annotations") or [])),
                    "base_version": res.get("base_version"),
                })
            except Exception:
                pass

        def _render_after_save(self, root: Path, rel_html: str, revision: int,
                               render_opts: Any, expected_digest: str = "") -> dict[str, Any]:
            """保存成功后按需渲染指定修订；失败只报告，不回滚/不丢源稿。"""
            opts = render_opts if isinstance(render_opts, dict) else {}
            w, h = _detect_canvas_size(root)
            try:
                w = int(opts.get("width") or w)
                h = int(opts.get("height") or h)
            except (TypeError, ValueError):
                w, h = _detect_canvas_size(root)
            scale = str(opts.get("scale") or 2)
            suffix = Path(str(opts.get("output") or "")).suffix.lower()
            if suffix not in {".jpg", ".jpeg", ".png"}:
                suffix = ".png"
            rel = f".artboard/renders/rev_{revision:04d}_{uuid.uuid4().hex}{suffix}"
            out_path = _safe_under(root, rel)
            if not out_path or out_path != root / rel:
                return {"rendered": False, "render_requested": True, "render_ok": False,
                        "render_error": "INVALID_PREVIEW_PATH", "status_message": "源稿已保存，预览未更新"}
            html_abs = root / rel_html
            if not html_abs.is_file():
                return {
                    "rendered": False, "render_requested": True, "render_ok": False,
                    "render_error": "INDEX_HTML_NOT_FOUND",
                    "status_message": "源稿已保存，成品未更新",
                }
            def _digest_now() -> str:
                try:
                    return patch_mod.sha256_bytes(html_abs.read_bytes())
                except OSError:
                    return ""
            if expected_digest and _digest_now() != expected_digest:
                return {
                    "rendered": False, "render_requested": True, "render_ok": False,
                    "render_error": "SOURCE_DIGEST_CHANGED_BEFORE_RENDER",
                    "status_message": "源稿已保存，成品未更新",
                }
            try:
                rc, res = _run_py_json(
                    "quick_render.py",
                    ["--source", str(html_abs), "--output", str(out_path),
                     "--width", str(w), "--height", str(h), "--scale", scale,
                     "--registry", str(out_path.with_suffix(".registry.json"))],
                    root, timeout=120,
                )
            except Exception as exc:  # noqa: BLE001
                rc, res = 1, {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            if expected_digest and _digest_now() != expected_digest:
                return {
                    "rendered": False, "render_requested": True, "render_ok": False,
                    "render_returncode": rc, "render_result": res,
                    "render_error": "SOURCE_DIGEST_CHANGED_DURING_RENDER",
                    "status_message": "源稿已保存，成品未更新",
                }
            ok = bool(
                rc == 0
                and res.get("ok") is True and res.get("quality_pass") is True
                and out_path.is_file()
                and out_path.stat().st_size > 0
            )
            if not ok:
                err = (res.get("error") or res.get("stderr") or res.get("raw_stdout")
                       or res.get("detail") or f"RENDER_FAILED(rc={rc})")
                return {
                    "rendered": False, "render_requested": True, "render_ok": False,
                    "render_returncode": rc, "render_error": str(err)[:1500],
                    "render_result": res,
                    "status_message": "源稿已保存，成品未更新",
                }
            rel_out = out_path.relative_to(root).as_posix()
            url = f"/project/{urllib.parse.quote(rel_out)}"
            for prefix, base in (("workspace", state.workspace_dir), ("archive", state.archive_dir)):
                if base and root.is_relative_to(base):
                    url = f"/{prefix}/{urllib.parse.quote(out_path.relative_to(base).as_posix())}"
                    break
            return {
                "rendered": True, "render_requested": True, "render_ok": True,
                "render_result": res, "render_revision": revision,
                "output_url": url,
                "output_path": rel_out,
                "status_message": f"源稿已保存，已生成修订 {revision} 预览，成品未更新",
            }

        def _annotation_error_response(self, exc: Exception) -> None:
            if isinstance(exc, ann_mod.AnnotationConflict):
                self._send_json(exc.payload, exc.http_status)
            else:
                ae = exc if isinstance(exc, ann_mod.AnnotationError) else None
                self._send_json({
                    "ok": False,
                    "error": ae.code if ae else type(exc).__name__,
                    "detail": ae.detail if ae else str(exc),
                    "hint": ae.hint if ae else "",
                }, ae.http_status if ae else 500)

        def _handle_annotations_post(self, body: dict[str, Any]) -> None:
            raw_pid = str(body.get("project_id") or body.get("target_project_id") or "").strip()
            root, pid, _, err = self._resolve_target_root(raw_pid, fallback_state_root=True)
            if err:
                self._send_json(err, _)
                return
            assert root is not None
            has_ann_field = "annotations" in body
            has_notes_field = "notes" in body
            replace_requested = bool(
                body.get("replace_all") or body.get("clear_all")
                or str(body.get("action") or "").lower() in ("replace_all", "replace", "clear", "clear_all")
            )
            try:
                if has_ann_field or (replace_requested and has_notes_field):
                    raw_list = body.get("annotations") if has_ann_field else body.get("notes")
                    if not isinstance(raw_list, list):
                        self._send_json({"ok": False, "error": "BAD_ANNOTATIONS",
                                         "detail": "annotations 必须为数组"}, 400)
                        return
                    base_ver = body.get("base_version")
                    if base_ver is None and "table_version" in body:
                        base_ver = body.get("table_version")
                    res = ann_mod.replace_annotations(
                        root, raw_list, base_version=base_ver,
                        clear_all=bool(body.get("clear_all") or body.get("replace_all")),
                        project_id=pid,
                    )
                    self._publish_annotations(root, pid, res, "replace")
                    out = dict(res)
                    out["project_id"] = pid
                    self._send_json(out, 200)
                    return
                if replace_requested and not has_ann_field and not has_notes_field:
                    self._send_json({
                        "ok": False, "error": "MISSING_ANNOTATIONS_FIELD",
                        "detail": "缺少 annotations 字段，拒绝清空批注",
                    }, 400)
                    return
                action = str(body.get("action") or "").lower()
                if action == "resolve" and body.get("id"):
                    meta = body.get("resolution_meta") if isinstance(body.get("resolution_meta"), dict) else None
                    res = ann_mod.resolve_annotation(
                        root, str(body.get("annotation_id") or body.get("id")),
                        resolution_note=str(body.get("resolution_note") or body.get("note") or ""),
                        resolution_meta=meta, before=body.get("before"), after=body.get("after"),
                        project_id=pid,
                    )
                    self._publish_annotations(root, pid, res, "resolve")
                    out = dict(res)
                    out["project_id"] = pid
                    self._send_json(out, 200)
                    return
                if action in ("delete", "remove") and body.get("id"):
                    res = ann_mod.delete_annotation(
                        root, str(body.get("annotation_id") or body.get("id")), project_id=pid)
                    self._publish_annotations(root, pid, res, "delete")
                    out = dict(res)
                    out["project_id"] = pid
                    self._send_json(out, 200)
                    return
                # 单条新增/更新（按 id upsert）
                raw = body.get("annotation") if isinstance(body.get("annotation"), dict) else {
                    k: v for k, v in body.items()
                    if k not in ("base_version", "table_version", "target_project_id", "replace_all", "clear_all")
                }
                default_rev = None
                try:
                    default_rev = patch_mod.get_state(root).get("revision")
                except Exception:
                    default_rev = None
                res = ann_mod.upsert_annotation(root, raw, project_id=pid,
                                                default_render_revision=default_rev)
            except (ann_mod.AnnotationError, ann_mod.AnnotationConflict) as exc:
                self._annotation_error_response(exc)
                return
            self._publish_annotations(root, pid, res, "upsert")
            out = dict(res)
            out["project_id"] = pid
            self._send_json(out, 200)

        def _handle_annotations_upsert(self, body: dict[str, Any]) -> None:
            raw_pid = str(body.get("project_id") or body.get("target_project_id") or "").strip()
            root, pid, _, err = self._resolve_target_root(raw_pid, fallback_state_root=True)
            if err:
                self._send_json(err, _)
                return
            assert root is not None
            raw = body.get("annotation") if isinstance(body.get("annotation"), dict) else {
                k: v for k, v in body.items()
                if k not in ("target_project_id", "base_version", "table_version", "action")
            }
            default_rev = None
            if "render_revision" not in raw or raw.get("render_revision") in (None, ""):
                try:
                    default_rev = patch_mod.get_state(root).get("revision")
                except Exception:
                    default_rev = None
            try:
                res = ann_mod.upsert_annotation(root, raw, project_id=pid,
                                                default_render_revision=default_rev)
            except (ann_mod.AnnotationError, ann_mod.AnnotationConflict) as exc:
                self._annotation_error_response(exc)
                return
            self._publish_annotations(root, pid, res, "upsert")
            out = dict(res)
            out["project_id"] = pid
            self._send_json(out, 200)

        def _handle_annotations_reconcile(self, body: dict[str, Any]) -> None:
            raw_pid = str(body.get("project_id") or body.get("target_project_id") or "").strip()
            root, pid, _, err = self._resolve_target_root(raw_pid, fallback_state_root=True)
            if err:
                self._send_json(err, _)
                return
            assert root is not None
            if body.get("render_revision") is None:
                self._send_json({"ok": False, "error": "MISSING_RENDER_REVISION"}, 400)
                return
            try:
                res = ann_mod.mark_stale_annotations(
                    root, body.get("render_revision"),
                    artifact_id=str(body.get("artifact_id") or ""), project_id=pid)
            except (ann_mod.AnnotationError, ann_mod.AnnotationConflict) as exc:
                self._annotation_error_response(exc)
                return
            self._publish_annotations(root, pid, res, "reconcile")
            out = dict(res)
            out["project_id"] = pid
            self._send_json(out, 200)

        def _handle_annotation_patch_or_delete(self, method: str, path: str,
                                               body: dict[str, Any], qs: dict[str, list[str]]) -> None:
            raw_id = path.rsplit("/", 1)[-1]
            ann_id = urllib.parse.unquote(raw_id).strip()
            if not ann_id:
                self._send_json({"ok": False, "error": "MISSING_ANNOTATION_ID"}, 400)
                return
            pid_raw = str(body.get("project_id") or (qs.get("project_id") or [""])[0]
                          or body.get("target_project_id") or "").strip()
            root, pid, _, err = self._resolve_target_root(pid_raw, fallback_state_root=True)
            if err:
                self._send_json(err, _)
                return
            assert root is not None
            try:
                if method == "DELETE":
                    res = ann_mod.delete_annotation(root, ann_id, project_id=pid)
                    self._publish_annotations(root, pid, res, "delete")
                else:
                    updates = {k: v for k, v in body.items()
                               if k not in ("project_id", "target_project_id", "base_version", "table_version")}
                    if not updates:
                        self._send_json({"ok": False, "error": "EMPTY_UPDATE"}, 400)
                        return
                    res = ann_mod.patch_annotation(root, ann_id, updates, project_id=pid)
                    self._publish_annotations(root, pid, res, "patch")
            except (ann_mod.AnnotationError, ann_mod.AnnotationConflict) as exc:
                self._annotation_error_response(exc)
                return
            out = dict(res)
            out["project_id"] = pid
            self._send_json(out, 200)

        def do_PATCH(self) -> None:
            try:
                self._do_patch()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            except Exception as exc:  # noqa: BLE001
                state.record_error("server", "INTERNAL_ERROR", f"PATCH {self.path}: {type(exc).__name__}: {exc}")
                try:
                    self._send_json({"ok": False, "error": "INTERNAL_ERROR",
                                     "detail": f"{type(exc).__name__}: {exc}"}, 500)
                except Exception:
                    pass

        def _do_patch(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            if path.startswith("/api/fonts/"):
                if not self._require_local_request():
                    return
                body = self._read_body_json()
                res, status = _patch_font_payload(path[len("/api/fonts/"):].strip("/"), body)
                self._send_json(res, status)
                return
            body = self._read_body_json()
            if path.startswith("/api/annotations/") and path not in ("/api/annotations/upsert", "/api/annotations/reconcile"):
                self._handle_annotation_patch_or_delete("PATCH", path, body, qs)
                return
            self._send_json({"ok": False, "error": "UNKNOWN_ENDPOINT"}, 404)

        def do_DELETE(self) -> None:
            try:
                self._do_delete()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            except Exception as exc:  # noqa: BLE001
                state.record_error("server", "INTERNAL_ERROR", f"DELETE {self.path}: {type(exc).__name__}: {exc}")
                try:
                    self._send_json({"ok": False, "error": "INTERNAL_ERROR",
                                     "detail": f"{type(exc).__name__}: {exc}"}, 500)
                except Exception:
                    pass

        def _do_delete(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            if path.startswith("/api/fonts/"):
                if not self._require_local_request():
                    return
                body = self._read_body_json()
                res, status = _delete_font_payload(path[len("/api/fonts/"):].strip("/"))
                self._send_json(res, status)
                return
            if path.startswith("/api/material/hdrs/"):
                if not self._require_local_request():
                    return
                res, status = _delete_material_hdr(path[len("/api/material/hdrs/"):].strip("/"))
                self._send_json(res, status)
                return
            body = self._read_body_json()
            if path.startswith("/api/annotations/") and path not in ("/api/annotations/upsert", "/api/annotations/reconcile"):
                self._handle_annotation_patch_or_delete("DELETE", path, body, qs)
                return
            self._send_json({"ok": False, "error": "UNKNOWN_ENDPOINT"}, 404)

        def _handle_sse(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            q, hist = state.broker.subscribe()
            try:
                self.wfile.write(f"event: hello\ndata: {json.dumps({'ok': True, 'root': str(state.root), 'version': '2.3.0'}, ensure_ascii=False)}\n\n".encode("utf-8"))
                for ev in hist[-10:]:
                    self.wfile.write(f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode("utf-8"))
                self.wfile.flush()
                while True:
                    try:
                        ev = q.get(timeout=15)
                        self.wfile.write(f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode("utf-8"))
                        self.wfile.flush()
                    except queue.Empty:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                state.broker.unsubscribe(q)

        def do_GET(self) -> None:
            try:
                self._do_get()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            except Exception as exc:  # noqa: BLE001 — 绝不返回空响应/断连
                state.record_error("server", "INTERNAL_ERROR", f"GET {self.path}: {type(exc).__name__}: {exc}")
                try:
                    self._send_json({"ok": False, "error": "INTERNAL_ERROR", "detail": f"{type(exc).__name__}: {exc}"}, 500)
                except Exception:
                    pass

        def _do_get(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path == "/api/health":
                self._send_json({
                    "ok": True,
                    "service": "artboard-studio",
                    "version": PRODUCT_VERSION,
                    "root": str(state.root),
                    "handshake": build_handshake(state),
                })
                return

            if path == "/api/material/hdrs":
                self._send_json(_list_material_hdrs())
                return

            if path.startswith("/api/material/hdrs/"):
                name = urllib.parse.unquote(path[len("/api/material/hdrs/"):].strip("/"))
                if not name or "/" in name or "\\" in name or ".." in name:
                    self._send_json({"ok": False, "error": "INVALID_FILENAME"}, 400)
                    return
                base = _hdr_storage_dir()
                target = (base / name).resolve()
                if target.parent != base.resolve() or not target.is_file():
                    self._send_json({"ok": False, "error": "NOT_FOUND"}, 404)
                    return
                self._send_bytes(target.read_bytes(), "application/octet-stream")
                return

            if path == "/api/events":
                self._handle_sse()
                return

            if path == "/api/info":
                html_files = scan_mod.discover_editable_htmls(state.root)
                active_html = state.html_path
                has_html = active_html.is_file()
                try:
                    active_rel = active_html.relative_to(state.root).as_posix() if has_html else ""
                except ValueError:
                    active_rel = ""
                w, h = _detect_canvas_size(state.root, active_html if has_html else None)
                patch_st: dict[str, Any] | None = None
                patch_err = ""
                try:
                    patch_st = patch_mod.get_state(state.root, active_rel) if has_html else None
                except Exception as exc:  # noqa: BLE001 — 读取失败不回落为 0
                    patch_err = f"{type(exc).__name__}: {exc}"
                    state.record_error("patch", "PATCH_STATE_READ_FAILED", patch_err)
                ledger = _read_json(state.root / "design_ledger.json", {})
                active_pid = scan_mod.lookup_project_id_for_dir(state.root, state.index)
                self._send_json({
                    "ok": True,
                    "version": PRODUCT_VERSION,
                    "root": str(state.root),
                    "project_name": state.root.name,
                    "project_id": active_pid,
                    "has_index_html": has_html,
                    "index_url": f"/project/{urllib.parse.quote(active_rel)}" if has_html else None,
                    "html_files": html_files,
                    "canvas": {"width": w, "height": h},
                    "revision": patch_st.get("revision") if patch_st else None,
                    "revision_error": patch_err,
                    "source_digest": (patch_st or {}).get("source_digest", ""),
                    "entry_html": (patch_st or {}).get("entry_html", active_rel) or active_rel,
                    "checkpoints": (patch_st or {}).get("snapshots", []),
                    "snapshots": (patch_st or {}).get("snapshots", []),
                    "history": (patch_st or {}).get("history", []),
                    "has_workspace": state.workspace_dir is not None,
                    "workspace_path": str(state.workspace_dir) if state.workspace_dir else None,
                    "has_archive": state.archive_dir is not None,
                    "archive_path": str(state.archive_dir) if state.archive_dir else None,
                    "has_material_viewer": (MAT_VIEWER_DIR / "index.html").is_file(),
                    "has_review_station": (REVIEW_STATION_DIR / "review.html").is_file(),
                    "review_station_url": state.review_station_url,
                    "review_station_port": state.review_port if state.review_ready else 0,
                    "ledger_entries": len(ledger.get("entries") or []) if isinstance(ledger, dict) else 0,
                    "handshake": build_handshake(state),
                })
                return

            if path == "/api/projects":
                scan = state.scan_workspace()
                self._send_json(scan)
                return

            if path == "/api/gallery":
                scan = state.scan_workspace()
                projects = scan["projects"]
                items = []
                for proj in projects:
                    for f in proj["finals"]:
                        items.append({
                            "id": f["id"],
                            "project_id": proj.get("project_id", ""),
                            "name": f["name"],
                            "rel_path": f["rel_path"],
                            "scope": proj["scope"],
                            "tag": proj["name"],
                            "url": f["url"],
                            "size_bytes": f["size_bytes"],
                            "mtime": f["mtime"],
                            "ext": f["ext"],
                        })
                self._send_json({
                    "ok": True,
                    "count": len(items),
                    "workspace_state": scan["workspace_state"],
                    "warnings": scan["warnings"],
                    "errors": scan["errors"],
                    "items": items[:200],
                })
                return

            if path == "/api/thumb":
                self._handle_thumb(qs)
                return

            if path in ("/api/annotations", "/api/notes"):
                pid_q = (qs.get("project_id") or [""])[0].strip()
                if pid_q:
                    with state.lock:
                        root = state.resolve_project_root(pid_q)
                    if root is None:
                        self._send_json({"ok": False, "error": "PROJECT_NOT_FOUND", "project_id": pid_q}, 404)
                        return
                    pid = pid_q
                else:
                    root = state.root
                    pid = scan_mod.lookup_project_id_for_dir(root, state.index)
                try:
                    store = ann_mod.load_store(root, project_id=pid)
                except ann_mod.AnnotationError as exc:
                    self._send_json({"ok": False, "error": exc.code, "detail": exc.detail}, exc.http_status)
                    return
                self._send_json({
                    "ok": True,
                    "project_id": pid,
                    "count": store["count"],
                    "base_version": store["base_version"],
                    "table_version": store["table_version"],
                    "version": store["version"],
                    "updated_at": store["updated_at"],
                    "annotations": store["annotations"],
                    "notes": store["annotations"],
                })
                return

            if path == "/api/manifest":
                payload = _load_material_manifest(state.root, qs)
                self._send_json(payload, 200 if payload.get("ok") else 404)
                return

            if path == "/api/wechat-oa/articles":
                inc_all = (qs.get("all") or [""])[0].strip().lower() in ("1", "true", "yes")
                articles = _scan_wechat_articles(
                    state.root, state.workspace_dir,
                    extra_workspaces=state.extra_workspaces, include_all=inc_all,
                )
                self._send_json({"ok": True, "count": len(articles), "articles": articles, "include_all": inc_all})
                return

            if path == "/api/settings/install-tool":
                tool_q = (qs.get("tool") or [""])[0].strip().lower()
                with state._install_lock:
                    if tool_q:
                        job = dict(state.tool_install_jobs.get(tool_q) or {"tool": tool_q, "status": "idle"})
                        self._send_json({"ok": True, "job": job})
                    else:
                        self._send_json({"ok": True, "jobs": {k: dict(v) for k, v in state.tool_install_jobs.items()}})
                return

            if path == "/api/review/status":
                videos = [p for p in state.root.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXTS and not any(part in IGNORE_DIR_NAMES for part in p.parts)]
                vids = [{
                    "name": v.name,
                    "rel_path": v.relative_to(state.root).as_posix(),
                    "url": f"/project/{urllib.parse.quote(v.relative_to(state.root).as_posix())}",
                    "size_bytes": v.stat().st_size,
                    "mtime": int(v.stat().st_mtime),
                } for v in sorted(videos, key=lambda x: -x.stat().st_mtime)]
                sub_files = [p.relative_to(state.root).as_posix() for p in state.root.rglob("*.srt") if p.is_file()]
                notes = _read_json(state.notes_path, {"notes": []})
                self._send_json({
                    "ok": True,
                    "project": state.root.name,
                    "root": str(state.root),
                    "review_station_url": state.review_station_url,
                    "review_station_port": state.review_port,
                    "videos": vids,
                    "subtitles": sub_files,
                    "notes_count": len(notes.get("notes", [])) if isinstance(notes, dict) else 0,
                })
                return

            if path == "/api/settings":
                self._send_json(_get_config_payload())
                return

            if path in ("/api/fonts", "/api/fonts/"):
                try:
                    self._send_json(_list_fonts_payload())
                except FontManagerError as exc:
                    self._send_json({"ok": False, "error": exc.code, "detail": exc.detail}, exc.status)
                except Exception as exc:  # noqa: BLE001
                    self._send_json({"ok": False, "error": "FONTS_LIST_FAILED", "detail": str(exc)}, 500)
                return

            if path.startswith("/api/fonts/file/"):
                try:
                    target, mime = _resolve_font_file(path[len("/api/fonts/file/"):])
                    self._send_stream_file(target, mime, "public, max-age=3600")
                except FontManagerError as exc:
                    self._send_json({"ok": False, "error": exc.code, "detail": exc.detail}, exc.status)
                return

            if path == "/api/hub/status":
                cfg_data = _get_config_payload().get("values", {})
                tray_health = _probe_http_json(_local_url(state.tray_port, "/health"), timeout=0.35)
                bridge_manifest = _read_json(ASSET_BRIDGE_DIR / "manifest.json", {})
                bridge_port = int(cfg_data.get("bridge_port") or 0)
                bridge_alive = _probe_http_json(_local_url(bridge_port, "/health"), timeout=0.35) if bridge_port > 0 else None
                _, arachne = _run_py_json("arachne_bridge.py", ["probe"], state.root, timeout=8)
                self._send_json({
                    "ok": True,
                    "studio": {"online": True, "version": "2.3.0", "port": state.port, "root": str(state.root)},
                    "tray": {
                        "online": bool(tray_health and tray_health.get("ok")),
                        "binary_exists": (TRAY_DIR / "artboard-studio-tray.exe").is_file(),
                        "binary_path": str(TRAY_DIR / "artboard-studio-tray.exe"),
                        "detail": tray_health or {},
                    },
                    "mcp": {
                        "enabled": bool(cfg_data.get("mcp_enabled")),
                        "script_exists": (REPO_ROOT / "artboard_mcp.py").is_file() or (SCRIPTS_DIR / "mcp_server.py").is_file(),
                    },
                    "browser_bridge": {
                        "extension_version": bridge_manifest.get("version", ""),
                        "extension_dir": str(ASSET_BRIDGE_DIR),
                        "port": bridge_port,
                        "online": bool(bridge_alive),
                    },
                    "arachne": arachne,
                })
                return

            if path == "/api/patch/status":
                pid_q = (qs.get("project_id") or [""])[0].strip()
                entry_q = (qs.get("entry_html") or qs.get("html_path") or [""])[0]
                if pid_q:
                    with state.lock:
                        root = state.resolve_project_root(pid_q)
                    if root is None:
                        self._send_json({"ok": False, "error": "PROJECT_NOT_FOUND", "project_id": pid_q}, 404)
                        return
                    pid = pid_q
                else:
                    root = state.root
                    pid = scan_mod.lookup_project_id_for_dir(root, state.index)
                try:
                    res = patch_mod.get_state(root, entry_q)
                except patch_mod.PatchError as exc:
                    code_map = {"BAD_JSON": 500, "BAD_REVISION": 500, "HTML_READ_FAILED": 500,
                                "HTML_DECODE_FAILED": 500, "PROJECT_NOT_FOUND": 404}
                    self._send_json({"ok": False, "error": exc.code, "detail": exc.detail,
                                     "hint": exc.hint}, code_map.get(exc.code, 400))
                    return
                res["project_id"] = pid
                self._send_json(res, 200)
                return

            if path == "/api/arachne/probe":
                rc, res = _run_py_json("arachne_bridge.py", ["probe"], state.root, timeout=15)
                self._send_json(res, 200)
                return

            if path.startswith("/project/"):
                target = _safe_under(state.root, path[len("/project/"):])
                if target:
                    self._send_file(target)
                    return
                self._send_json({"ok": False, "error": "FORBIDDEN"}, 403)
                return

            if path.startswith("/workspace/") and state.workspace_dir:
                target = _safe_under(state.workspace_dir, path[len("/workspace/"):])
                if target:
                    self._send_file(target)
                    return
                self._send_json({"ok": False, "error": "FORBIDDEN"}, 403)
                return

            if path.startswith("/workspace-extra/"):
                target = state.resolve_local_url(path)
                if target:
                    self._send_file(target)
                    return
                self._send_json({"ok": False, "error": "FORBIDDEN"}, 403)
                return

            if path.startswith("/archive/") and state.archive_dir:
                target = _safe_under(state.archive_dir, path[len("/archive/"):])
                if target:
                    self._send_file(target)
                    return
                self._send_json({"ok": False, "error": "FORBIDDEN"}, 403)
                return

            if path in ("/material-viewer", "/material-viewer/"):
                self._send_file(MAT_VIEWER_DIR / "index.html")
                return
            if path.startswith("/material-viewer/"):
                rel = path[len("/material-viewer/"):]
                if rel.startswith("static/"):
                    rel = rel[len("static/"):]
                target = _safe_under(MAT_VIEWER_DIR, rel)
                if target:
                    self._send_file(target)
                    return
                self._send_json({"ok": False, "error": "NOT_FOUND"}, 404)
                return
            if path.startswith("/static/"):
                target = _safe_under(MAT_VIEWER_DIR, path[len("/static/"):])
                if target and target.is_file():
                    self._send_file(target)
                    return
            if path.startswith("/demo/"):
                target = _safe_under(MAT_VIEWER_DIR / "demo", path[len("/demo/"):])
                if target and target.is_file():
                    self._send_file(target)
                    return
            if path.startswith("/presets/"):
                for base in (state.root / "presets", MAT_VIEWER_DIR / "presets"):
                    target = _safe_under(base, path[len("/presets/"):])
                    if target and target.is_file():
                        self._send_file(target)
                        return
            if path.startswith("/vendor/"):
                target = _safe_under(VENDOR_DIR, path[len("/vendor/"):])
                if target:
                    self._send_file(target)
                    return
                self._send_json({"ok": False, "error": "NOT_FOUND"}, 404)
                return

            if path in ("/", ""):
                self._send_file(DIST_DIR / "index.html")
                return
            target, _ = scan_mod.resolve_project_rel(DIST_DIR, path.removeprefix("/"))
            if path.startswith("/assets/") and not (target and target.is_file()):
                self._send_json({"ok": False, "error": "ASSET_NOT_FOUND"}, 404)
                return
            if target and target.is_file():
                self._send_file(target)
                return
            if (DIST_DIR / "index.html").is_file():
                self._send_file(DIST_DIR / "index.html")
                return
            self._send_json({"ok": False, "error": "DIST_NOT_BUILT"}, 404)

        def do_POST(self) -> None:
            try:
                self._do_post()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            except Exception as exc:  # noqa: BLE001
                state.record_error("server", "INTERNAL_ERROR", f"POST {self.path}: {type(exc).__name__}: {exc}")
                try:
                    self._send_json({"ok": False, "error": "INTERNAL_ERROR", "detail": f"{type(exc).__name__}: {exc}"}, 500)
                except Exception:
                    pass

        def _do_post(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if (path in ("/api/shutdown", "/api/settings", "/api/export/tray-drag", "/api/artifacts/approve")
                    or path.startswith("/api/settings/") or path.startswith("/api/fonts")
                    or path.startswith("/api/material/hdrs") or path.startswith("/api/omnisvg")):
                if not self._require_local_request():
                    return
            if path == "/api/fonts/upload":
                self._handle_font_upload()
                return
            if path == "/api/material/hdrs/upload":
                length = int(self.headers.get("Content-Length") or "0")
                if length <= 0 or length > 80 * 1024 * 1024:
                    self._send_json({"ok": False, "error": "INVALID_SIZE", "detail": "HDR 文件为空或超过 80MB"}, 400)
                    return
                raw_hdr = self.rfile.read(length)
                fname = urllib.parse.unquote(self.headers.get("X-Filename") or "skybox.hdr")
                res, status = _save_material_hdr(fname, raw_hdr)
                self._send_json(res, status)
                return
            if path == "/api/material/convert-recording":
                qs = urllib.parse.parse_qs(parsed.query)
                fmt = (qs.get("format") or ["mp4"])[0].strip().lower()
                fps_raw = (qs.get("fps") or ["15"])[0].strip()
                fps_val = int(fps_raw) if fps_raw.isdigit() else 15
                length = int(self.headers.get("Content-Length") or "0")
                if length <= 0 or length > 120 * 1024 * 1024:
                    self._send_json({"ok": False, "error": "INVALID_SIZE", "detail": "录屏数据为空或超过 120MB"}, 400)
                    return
                raw_webm = self.rfile.read(length)
                try:
                    out_bytes, mime, ext = _convert_material_recording(state, raw_webm, fmt, fps_val)
                    fname = f"artboard-3d-{int(time.time())}.{ext}"
                    self._send_bytes(out_bytes, mime, {"Content-Disposition": f'attachment; filename="{fname}"'})
                except RuntimeError as exc:
                    code = str(exc)
                    if code == "FFMPEG_MISSING":
                        self._send_json({"ok": False, "error": "FFMPEG_MISSING", "detail": "未检测到 FFmpeg，请前往「设置 → 环境与路径」一键下载 FFmpeg"}, 400)
                    else:
                        self._send_json({"ok": False, "error": "CONVERT_FAILED", "detail": code[:280]}, 500)
                return
            body = self._read_body_json()
            if path == "/api/shutdown":
                if not state.shutdown_token or not hmac.compare_digest(
                        self.headers.get("Authorization", "").encode(), ("Bearer " + state.shutdown_token).encode()):
                    self._send_json({"ok": False, "error": "NOT_OWNER"}, 403)
                    return
                self._send_json({"ok": True, "pid": os.getpid()})
                self.server.shutdown()
                return

            if path == "/api/projects/select":
                raw_root = str(body.get("root_path") or "").strip()
                project_id = str(body.get("project_id") or "").strip()
                candidate: Path | None = None
                if project_id:
                    with state.lock:
                        candidate = state.resolve_project_root(project_id)
                    if candidate is None:
                        self._send_json({"ok": False, "error": "PROJECT_NOT_FOUND"}, 404)
                        return
                elif raw_root:
                    candidate = Path(raw_root).resolve()
                else:
                    self._send_json({"ok": False, "error": "MISSING_ROOT_PATH"}, 400)
                    return
                allowed_bases = [b.resolve() for b in (state.root, state.workspace_dir, state.archive_dir, DEFAULT_STUDIO_WORKSPACE) if b and b.is_dir()]
                registered = {scan_mod.norm_case(p) for p in state.project_roots.values()}
                if not candidate.is_dir() or not (
                    any(candidate == b or b in candidate.parents for b in allowed_bases)
                    or scan_mod.norm_case(candidate) in registered
                ):
                    self._send_json({"ok": False, "error": "PROJECT_PATH_NOT_ALLOWED"}, 403)
                    return
                with state.lock:
                    state.root = candidate
                    state.active_html_rel = ""
                    state.sync_review_root(candidate)
                state.broker.publish({"type": "project_switched", "project": candidate.name, "root": str(candidate)})
                self._send_json({
                    "ok": True,
                    "root": str(candidate),
                    "project_name": candidate.name,
                    "project_id": scan_mod.lookup_project_id_for_dir(candidate, state.index),
                    "review_station_url": state.review_station_url,
                })
                return

            if path == "/api/studio/select_html":
                rel = str(body.get("entry_html") or "").strip().replace("\\", "/")
                if not rel:
                    self._send_json({"ok": False, "error": "MISSING_ENTRY_HTML"}, 400)
                    return
                target = _safe_under(state.root, rel)
                if not target or not target.is_file() or target.suffix.lower() not in (".html", ".htm"):
                    self._send_json({"ok": False, "error": "HTML_NOT_FOUND", "entry_html": rel}, 404)
                    return
                norm_rel = target.relative_to(state.root).as_posix()
                with state.lock:
                    state.active_html_rel = norm_rel
                w, h = _detect_canvas_size(state.root, target)
                state.broker.publish({"type": "html_switched", "entry_html": norm_rel})
                self._send_json({
                    "ok": True,
                    "entry_html": norm_rel,
                    "index_url": f"/project/{urllib.parse.quote(norm_rel)}",
                    "canvas": {"width": w, "height": h},
                })
                return

            if path == "/api/projects/cover":
                project_id = str(body.get("project_id") or "").strip()
                rel_path = str(body.get("rel_path") or "").strip()
                if not project_id:
                    self._send_json({"ok": False, "error": "MISSING_PROJECT_ID"}, 400)
                    return
                with state.lock:
                    root = state.resolve_project_root(project_id)
                if root is None:
                    self._send_json({"ok": False, "error": "PROJECT_NOT_FOUND"}, 404)
                    return
                if rel_path:
                    target, err = scan_mod.resolve_project_rel(root, rel_path)
                    if target is None:
                        self._send_json({"ok": False, "error": err}, 403 if err == "PATH_NOT_ALLOWED" else 404)
                        return
                    if target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"):
                        self._send_json({"ok": False, "error": "NOT_AN_IMAGE"}, 400)
                        return
                    rel_norm = scan_mod.normalize_rel(rel_path) or ""
                else:
                    rel_norm = ""
                state.index.set_user_cover(project_id, rel_norm)
                self._send_json({"ok": True, "project_id": project_id, "user_cover_rel_path": rel_norm})
                return

            if path == "/api/projects/delete":
                project_id = str(body.get("project_id") or "").strip()
                if not project_id:
                    self._send_json({"ok": False, "error": "MISSING_PROJECT_ID"}, 400)
                    return
                with state.lock:
                    root = state.resolve_project_root(project_id)
                if root is None or not root.is_dir():
                    self._send_json({"ok": False, "error": "PROJECT_NOT_FOUND"}, 404)
                    return
                resolved = root.resolve()
                allowed_bases = [
                    b.resolve()
                    for b in (state.workspace_dir, state.archive_dir, DEFAULT_STUDIO_WORKSPACE, *getattr(state, "extra_workspace_dirs", []))
                    if b and Path(b).is_dir()
                ]
                is_strict_child = any(resolved != b and b in resolved.parents for b in allowed_bases)
                if not is_strict_child:
                    self._send_json({"ok": False, "error": "DELETE_PATH_NOT_ALLOWED"}, 403)
                    return
                try:
                    mode = _delete_path_safe(resolved)
                except Exception as exc:
                    self._send_json({"ok": False, "error": "DELETE_FAILED", "detail": str(exc)}, 500)
                    return
                with state.lock:
                    state.project_roots.pop(project_id, None)
                    try:
                        cur_root = state.root.resolve()
                        if cur_root == resolved or resolved in cur_root.parents:
                            state.root = state.workspace_dir
                            state.active_html_rel = ""
                    except Exception:
                        pass
                state.broker.publish({"type": "project_deleted", "project_id": project_id, "name": resolved.name})
                self._send_json({"ok": True, "project_id": project_id, "name": resolved.name, "mode": mode})
                return

            if path == "/api/projects/delete_file":
                project_id = str(body.get("project_id") or "").strip()
                rel_path = str(body.get("rel_path") or "").strip()
                if not project_id or not rel_path:
                    self._send_json({"ok": False, "error": "MISSING_PARAMS"}, 400)
                    return
                with state.lock:
                    root = state.resolve_project_root(project_id)
                if root is None or not root.is_dir():
                    self._send_json({"ok": False, "error": "PROJECT_NOT_FOUND"}, 404)
                    return
                target, err = scan_mod.resolve_project_rel(root, rel_path)
                if target is None or not target.is_file():
                    self._send_json({"ok": False, "error": err or "FILE_NOT_FOUND"}, 403 if err == "PATH_NOT_ALLOWED" else 404)
                    return
                rel_norm = scan_mod.normalize_rel(rel_path) or rel_path.replace("\\", "/")
                try:
                    mode = _delete_path_safe(target.resolve())
                except Exception as exc:
                    self._send_json({"ok": False, "error": "DELETE_FAILED", "detail": str(exc)}, 500)
                    return
                # Clean up user cover if it referenced the deleted file
                try:
                    if state.index.get_user_cover(project_id) == rel_norm:
                        state.index.set_user_cover(project_id, "")
                except Exception:
                    pass
                state.broker.publish({"type": "file_deleted", "project_id": project_id, "rel_path": rel_norm})
                self._send_json({"ok": True, "project_id": project_id, "rel_path": rel_norm, "mode": mode})
                return

            if path == "/api/wechat-oa/inspect":
                raw_html = str(body.get("html") or "")
                title_fb = str(body.get("title") or "自定义图文")
                info = _inspect_wechat_html(raw_html, title_fb)
                self._send_json({"ok": True, **info})
                return

            if path == "/api/wechat-oa/export-long-image":
                raw_html = str(body.get("html") or "")
                base_url = str(body.get("base_url") or "")
                width = int(body.get("width") or 375)
                title_raw = re.sub(r"[\\/:*?\"<>|\s]+", "_", str(body.get("title") or "wechat-preview")).strip("_")[:48] or "wechat-preview"
                try:
                    png_bytes = _render_wechat_long_image(raw_html, base_url, width, state.port)
                    fname_ascii = f"wechat-preview-{width}px-{int(time.time())}.png"
                    fname_utf8 = urllib.parse.quote(f"{title_raw}-{width}px.png")
                    self._send_bytes(png_bytes, "image/png", {
                        "Content-Disposition": f"attachment; filename=\"{fname_ascii}\"; filename*=UTF-8''{fname_utf8}",
                    })
                except Exception as exc:  # noqa: BLE001
                    self._send_json({"ok": False, "error": "EXPORT_LONG_IMAGE_FAILED", "detail": f"{type(exc).__name__}: {exc}"}, 500)
                return

            if path == "/api/export/clipboard":
                raw_url = str(body.get("url") or "").strip()
                raw_abs = str(body.get("abs_path") or "").strip()
                target: Path | None = None
                if raw_url:
                    target = state.resolve_local_url(raw_url)
                elif raw_abs:
                    cand = Path(raw_abs).resolve()
                    allowed_bases = [b.resolve() for b in (state.root, state.workspace_dir, state.archive_dir) if b and b.is_dir()]
                    if cand.is_file() and any(b in cand.parents for b in allowed_bases):
                        target = cand
                if not target or not target.is_file():
                    self._send_json({"ok": False, "error": "FILE_NOT_FOUND"}, 404)
                    return
                ok, msg = _copy_file_to_windows_clipboard(target)
                self._send_json({"ok": ok, "path": msg if ok else "", "error": "" if ok else msg}, 200 if ok else 500)
                return

            if path == "/api/artifacts/approve":
                res, status = _approve_artifact(state, body)
                self._send_json(res, status)
                return

            if path == "/api/export/tray-drag":
                res, status = _tray_drag(state, body)
                self._send_json(res, status)
                return

            if path == "/api/save-preset":
                name = re.sub(r"[^\w\-.]+", "_", str(body.get("name") or f"preset_{int(time.time())}")).strip("_")
                out_dir = state.root / "presets"
                out_dir.mkdir(parents=True, exist_ok=True)
                out_file = out_dir / f"{name}.json"
                _atomic_write_json(out_file, body)
                self._send_json({"ok": True, "file": out_file.name, "url": f"/presets/{urllib.parse.quote(out_file.name)}"})
                return

            if path == "/api/settings":
                if isinstance(body.get("values"), dict):
                    values = body["values"]
                else:
                    values = {k: v for k, v in body.items() if k not in ("clear_keys", "preview")}
                res = _save_config_payload(values, body.get("clear_keys"))
                if res.get("ok"):
                    if "studio_dir" in values:
                        new_studio = str(
                            (res.get("runtime") or {}).get("studio_dir", {}).get("path")
                            or res.get("values", {}).get("studio_dir") or ""
                        ).strip()
                        if new_studio and Path(new_studio).is_dir():
                            state.workspace_dir = Path(new_studio).resolve()
                    if "extra_workspaces" in values:
                        state.extra_workspaces = _load_extra_workspaces()
                    _refresh_state_tool_caps(state)
                self._send_json(res, 200 if res.get("ok") else 400)
                return

            if path == "/api/settings/install-tool":
                res = _start_tool_install(state, str(body.get("tool") or ""), bool(body.get("force")))
                self._send_json(res, 200 if res.get("ok") else 400)
                return

            if path == "/api/settings/detect":
                self._send_json(_detect_settings_payload())
                return

            if path == "/api/settings/validate-path":
                res, status = _validate_path_payload(body)
                self._send_json(res, status)
                return

            if path == "/api/settings/paste":
                res, status = _paste_settings_payload(body)
                if res.get("applied"):
                    _refresh_state_tool_caps(state)
                self._send_json(res, status)
                return

            if path == "/api/settings/browse":
                res, status = _browse_settings_payload(body)
                self._send_json(res, status)
                return

            if path == "/api/omnisvg/probe":
                test_connection = body.get("test_connection")
                if test_connection is None:
                    test_connection = True
                probe = dict(_omnisvg_probe_safe(check_endpoint=bool(test_connection)))
                probe["cmd"] = "probe"
                probe["status_label"] = _OMNISVG_STATUS_MESSAGES.get(
                    str(probe.get("status") or ""), str(probe.get("status") or ""))
                probe["tested_connection"] = bool(test_connection)
                self._send_json(probe, 200)
                return

            if path == "/api/fonts/import-path":
                res, status = _import_font_path_payload(body)
                self._send_json(res, status)
                return

            if path == "/api/annotations/upsert":
                self._handle_annotations_upsert(body)
                return

            if path == "/api/annotations/reconcile":
                self._handle_annotations_reconcile(body)
                return

            if path in ("/api/annotations", "/api/notes"):
                self._handle_annotations_post(body)
                return

            if path == "/api/agent-event":
                ev = state.broker.publish({
                    "type": body.get("type") or "agent_edit",
                    "action": body.get("action") or "patch",
                    "target_id": body.get("target_id") or body.get("ab_id") or "",
                    "summary": body.get("summary") or body.get("message") or "Agent updated canvas",
                    "revision": body.get("revision"),
                })
                self._send_json({"ok": True, "event": ev})
                return

            if path == "/api/agent-action":
                decision = (body.get("action") or body.get("decision") or "").lower()
                if decision == "undo":
                    raw_pid = str(body.get("project_id") or "").strip()
                    root, pid, _, err = self._resolve_target_root(raw_pid, fallback_state_root=True)
                    if err:
                        self._send_json(err, _)
                        return
                    assert root is not None
                    try:
                        try:
                            steps = int(body.get("steps") or 1)
                        except (TypeError, ValueError):
                            raise patch_mod.PatchError("BAD_STEPS", str(body.get("steps")), "--steps 必须为正整数")
                        res = patch_mod.undo_history(
                            root, steps=steps,
                            entry_html=str(body.get("entry_html") or ""),
                            base_revision=body.get("base_revision"),
                            source_digest=body.get("source_digest"),
                            operation_id=str(body.get("operation_id") or ""),
                            project_id=pid,
                            strict_digest=bool(body.get("source_digest")),
                        )
                    except patch_mod.PatchConflict as exc:
                        state.broker.publish({"type": "agent_action", "action": "undo", "ok": False,
                                              "error": exc.code, "revision": exc.payload.get("current_revision")})
                        self._send_json(exc.payload, 409)
                        return
                    except patch_mod.PatchError as exc:
                        self._send_json({"ok": False, "error": exc.code, "detail": exc.detail,
                                         "hint": exc.hint}, 400)
                        return
                    state.broker.publish({"type": "agent_action", "action": "undo", "ok": True,
                                          "revision": res.get("revision")})
                    self._send_json(res, 200)
                    return
                state.broker.publish({"type": "agent_action", "action": "keep", "ok": True})
                self._send_json({"ok": True, "action": "keep"})
                return

            if path == "/api/patch/apply":
                missing: list[str] = []
                pid = str(body.get("project_id") or "").strip()
                if not pid:
                    missing.append("project_id")
                entry_html = str(body.get("entry_html") or "").strip().replace("\\", "/")
                if not entry_html:
                    missing.append("entry_html")
                base_rev = body.get("base_revision")
                if base_rev is None:
                    base_rev = body.get("if_revision")
                if base_rev is None:
                    missing.append("base_revision")
                source_digest = str(body.get("source_digest") or "").strip()
                if not source_digest:
                    missing.append("source_digest")
                op_id = str(body.get("operation_id") or "").strip()
                if not op_id:
                    missing.append("operation_id")
                if missing:
                    self._send_json({
                        "ok": False, "error": "MISSING_TARGET_IDENTITY",
                        "missing": missing,
                        "detail": "写请求必须绑定 project_id + entry_html + base_revision + source_digest + operation_id + ops",
                    }, 400)
                    return
                root, pid, _, err = self._resolve_target_root(pid, fallback_state_root=False)
                if err:
                    self._send_json(err, _)
                    return
                assert root is not None
                ops = body.get("ops")
                if not isinstance(ops, list) or not ops:
                    ops = []
                    ab_id = str(body.get("ab_id") or body.get("replace_id") or "").strip()
                    if ab_id and (body.get("html") is not None or body.get("text") is not None):
                        if body.get("text") is not None and body.get("html") is None:
                            ops.append({"op": "replace_anchor", "anchor_id": ab_id,
                                        "mode": "text", "value": str(body.get("text"))})
                        else:
                            ops.append({"op": "replace_anchor", "anchor_id": ab_id,
                                        "mode": "html", "value": str(body.get("html"))})
                    if isinstance(body.get("full_html"), str) and body.get("full_html").strip():
                        ops.append({"op": "write_html", "html": body.get("full_html")})
                if not ops:
                    self._send_json({"ok": False, "error": "EMPTY_OPS",
                                     "detail": "ops 不能为空"}, 400)
                    return
                try:
                    payload = patch_mod.apply_ops(
                        root,
                        ops=ops,
                        entry_html=entry_html,
                        base_revision=base_rev,
                        source_digest=source_digest,
                        operation_id=op_id,
                        project_id=pid,
                        reason=str(body.get("reason") or ""),
                        summary=str(body.get("summary") or ""),
                        strict_digest=True,
                    )
                except patch_mod.PatchConflict as exc:
                    self._send_json(exc.payload, 409)
                    return
                except patch_mod.PatchError as exc:
                    status = 500 if exc.code in (
                        "BAD_JSON", "BAD_REVISION", "HTML_READ_FAILED", "HTML_DECODE_FAILED",
                        "WRITE_FAILED", "LOCK_TIMEOUT", "BAD_RECEIPT", "HISTORY_UNREADABLE",
                    ) else 400
                    self._send_json({"ok": False, "error": exc.code, "detail": exc.detail,
                                     "hint": exc.hint}, status)
                    return
                payload["project_id"] = pid
                payload["saved"] = True
                render_req = body.get("render") if "render" in body else body.get("render_after_save")
                payload["render_requested"] = bool(render_req)
                payload["rendered"] = False
                if render_req:
                    rinfo = self._render_after_save(
                        root, str(payload.get("entry_html") or payload.get("htmlPath") or entry_html),
                        int(payload.get("revision") or 0), render_req,
                        expected_digest=str(payload.get("source_digest") or ""),
                    )
                    payload.update(rinfo)
                    if rinfo.get("rendered"):
                        try:
                            mark = ann_mod.mark_stale_annotations(
                                root, int(payload.get("revision") or 0),
                                artifact_id=str(body.get("artifact_id") or ""), project_id=pid)
                            payload["annotations_marked_needs_review"] = mark.get("changed", 0)
                        except Exception:
                            pass
                        state.broker.publish({
                            "type": "render_done", "project_id": pid,
                            "summary": f"已按修订 {payload.get('revision')} 重渲",
                            "output_url": payload.get("output_url", ""),
                            "revision": payload.get("revision"),
                        })
                else:
                    payload["status_message"] = "源稿已保存"
                state.broker.publish({
                    "type": "studio_patch", "project_id": pid,
                    "target_id": str((payload.get("replaced") or {}).get("id") or op_id),
                    "summary": str(body.get("summary") or f"修订 {payload.get('revision')} 已保存"),
                    "revision": payload.get("revision"),
                    "ok": True,
                })
                self._send_json(payload, 200)
                return

            if path == "/api/patch/undo":
                missing: list[str] = []
                pid = str(body.get("project_id") or "").strip()
                if not pid:
                    missing.append("project_id")
                entry_html = str(body.get("entry_html") or "").strip().replace("\\", "/")
                if not entry_html:
                    missing.append("entry_html")
                base_rev = body.get("base_revision")
                if base_rev is None:
                    base_rev = body.get("if_revision")
                if base_rev is None:
                    missing.append("base_revision")
                source_digest = str(body.get("source_digest") or "").strip()
                if not source_digest:
                    missing.append("source_digest")
                op_id = str(body.get("operation_id") or "").strip()
                if not op_id:
                    missing.append("operation_id")
                if missing:
                    self._send_json({
                        "ok": False, "error": "MISSING_TARGET_IDENTITY",
                        "missing": missing,
                        "detail": "撤销请求必须绑定 project_id + entry_html + base_revision + source_digest + operation_id",
                    }, 400)
                    return
                root, pid, _, err = self._resolve_target_root(pid, fallback_state_root=False)
                if err:
                    self._send_json(err, _)
                    return
                assert root is not None
                try:
                    res = patch_mod.undo_history(
                        root,
                        steps=int(body.get("steps") or 1),
                        entry_html=entry_html,
                        base_revision=base_rev,
                        source_digest=source_digest,
                        operation_id=op_id,
                        project_id=pid,
                        strict_digest=True,
                    )
                except patch_mod.PatchConflict as exc:
                    self._send_json(exc.payload, 409)
                    return
                except patch_mod.PatchError as exc:
                    status = 500 if exc.code in (
                        "BAD_JSON", "BAD_REVISION", "HTML_READ_FAILED", "HTML_DECODE_FAILED",
                        "WRITE_FAILED", "LOCK_TIMEOUT", "BAD_RECEIPT", "HISTORY_UNREADABLE",
                    ) else 400
                    self._send_json({"ok": False, "error": exc.code, "detail": exc.detail,
                                     "hint": exc.hint}, status)
                    return
                res["project_id"] = pid
                res["saved"] = True
                res["status_message"] = f"已撤销并保存为新修订 {res.get('revision')}"
                state.broker.publish({
                    "type": "studio_undo", "project_id": pid,
                    "summary": f"已撤销 {res.get('steps')} 步（新修订 {res.get('revision')}）",
                    "revision": res.get("revision"),
                })
                self._send_json(res, 200)
                return

            if path == "/api/render":
                raw_pid = str(body.get("project_id") or "").strip()
                root, pid, _, err = self._resolve_target_root(raw_pid, fallback_state_root=True)
                if err:
                    self._send_json(err, _)
                    return
                assert root is not None
                html_path = root / "src" / "index.html"
                if raw_pid and body.get("entry_html"):
                    try:
                        html_path = patch_mod._resolve_html(root, patch_mod.read_project_meta(root),
                                                            str(body.get("entry_html")))[0]
                    except patch_mod.PatchError as exc:
                        self._send_json({"ok": False, "error": exc.code, "detail": exc.detail}, 400)
                        return
                if not html_path.is_file():
                    self._send_json({"ok": False, "error": "INDEX_HTML_NOT_FOUND"}, 404)
                    return
                rel = html_path.relative_to(root).as_posix()
                current = patch_mod.get_state(root, rel)
                rev = current["revision"]
                res = self._render_after_save(root, rel, rev, body, current["source_digest"])
                res["ok"] = res["rendered"]
                if res["rendered"]:
                    try:
                        mark = ann_mod.mark_stale_annotations(
                            root, rev, artifact_id=str(body.get("artifact_id") or ""), project_id=pid)
                        res["annotations_marked_needs_review"] = mark.get("changed", 0)
                    except Exception:
                        pass
                    state.broker.publish({"type": "render_done", "project_id": pid,
                                          "summary": f"已生成修订 {rev} 预览",
                                          "output_url": res["output_url"]})
                self._send_json(res, 200 if res["ok"] else 500)
                return

            self._send_json({"ok": False, "error": "UNKNOWN_ENDPOINT"}, 404)

    return StudioHandler


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Artboard Studio 统一独立前端服务（V2.3.0）")
    p.add_argument("--root", default="", help="Artboard 项目根目录（留空则自动探测工作区最新项目）")
    p.add_argument("--workspace", default="", help="多项目工作区根目录（默认读取 config.json 的 studio_dir）")
    p.add_argument("--archive", default=None, help="可选成品画廊归档目录（传空字符串禁用）")
    p.add_argument("--tray-port", type=int, default=TRAY_PORT)
    p.add_argument("--host", default=LOOPBACK, help="监听地址")
    p.add_argument("--port", type=int, default=8890, help="监听端口（0 为自动分配）")
    p.add_argument("--index-path", default="", help="Studio 本地项目索引路径（默认用户数据目录，支持 ARTBOARD_STUDIO_INDEX）")
    p.add_argument("--thumb-cache", default="", help="缩略图缓存目录（默认用户数据目录，支持 ARTBOARD_STUDIO_THUMB_CACHE）")
    p.add_argument("--review-port", type=int, default=8892, help="内嵌审片服务优先端口（0 为随机空闲端口）")
    p.add_argument("--no-review-station", action="store_true", help="不启动内嵌审片服务（握手如实报告未就绪）")
    p.add_argument("--open", dest="open_browser", action="store_true", help="启动后自动打开浏览器")
    p.add_argument("--no-open", dest="open_browser", action="store_false", help="不自动打开浏览器")
    p.set_defaults(open_browser=False)
    args = p.parse_args(argv)
    _apply_config_env_override()

    cfg_studio_dir = ""
    try:
        if not args.workspace:
            cfg_studio_dir = (os.environ.get("ARTBOARD_STUDIO", "").strip()
                              or str(cfg_mod.read_config().get("studio_dir") or "").strip())
    except Exception:
        pass

    ws_cand = args.workspace or cfg_studio_dir or (str(DEFAULT_STUDIO_WORKSPACE) if DEFAULT_STUDIO_WORKSPACE.is_dir() else "")
    workspace_dir = Path(ws_cand).resolve() if (ws_cand and Path(ws_cand).is_dir()) else None

    if args.root:
        root = Path(args.root).resolve()
    elif workspace_dir:
        children = [c for c in workspace_dir.iterdir() if c.is_dir() and c.name not in ASSET_DIR_NAMES and not c.name.startswith(".")]
        children.sort(key=lambda x: x.stat().st_mtime, reverse=True)
        root = children[0] if children else workspace_dir
    else:
        root = Path.cwd().resolve()

    archive = DEFAULT_ARCHIVE if args.archive is None else (Path(args.archive).resolve() if args.archive else None)
    if archive and not archive.is_dir():
        archive = None
    token = os.environ.pop("ARTBOARD_STUDIO_SHUTDOWN_TOKEN", "")
    drag_token = os.environ.pop("ARTBOARD_STUDIO_DRAG_TOKEN", "")
    if not 0 < args.tray_port <= 65535:
        p.error("invalid tray port")
    state = StudioState(
        root=root,
        workspace_dir=workspace_dir,
        archive_dir=archive,
        port=args.port,
        index_path=args.index_path or None,
        thumb_cache_dir=args.thumb_cache or None,
        review_port=args.review_port,
        review_enabled=not args.no_review_station,
    )

    state.shutdown_token = token
    state.drag_token = drag_token
    state.tray_port = args.tray_port
    server = ThreadingHTTPServer((args.host, args.port), make_handler(state))
    actual_port = server.server_address[1]
    state.port = actual_port
    url = _local_url(actual_port, "/")
    print(json.dumps({
        "ok": True,
        "service": "artboard-studio",
        "version": PRODUCT_VERSION,
        "url": url,
        "root": str(root),
        "workspace": str(workspace_dir) if workspace_dir else None,
        "archive": str(archive) if archive else None,
        "dist_ready": (DIST_DIR / "index.html").is_file(),
        "build_id": state.build_id,
        "index_path": str(state.index.path),
        "thumb_cache": str(state.thumb_cache_dir),
        "review_station": {
            "ready": state.review_ready,
            "port": state.review_port,
            "error": state.review_error,
        },
    }, ensure_ascii=False), flush=True)

    if args.open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if state.review_server is not None:
            try:
                state.review_server.shutdown()
                state.review_server.server_close()
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
