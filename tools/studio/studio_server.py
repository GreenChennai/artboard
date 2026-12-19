#!/usr/bin/env python3
"""Artboard Studio — 统一独立工作台后端服务（V2.3.0）。

单进程纯 Python 标准库 HTTP + SSE 服务，统一承载：
  1. 项目制成品画廊（Miora 式排布：外层仅展示成品图，点进项目查看排布成品 + 收纳素材/工程）
  2. 轻编辑审阅台（iframe + Moveable + 图层顺序管理 + 乐观锁写回 + Undo + quick_render）
  3. Agent 可视化批注（点标 Pin / 框选 Box / 元素位移目标 Move Target，持久化 review/annotations.json）
  4. 3D 材质台（完整挂载 /api/manifest、/api/save-preset、/presets、/demo、/vendor，支持谷子+海报+包装全品类载体）
  5. 动画审片台（统一挂载审片元数据与意见能力，无需独立启动）
  6. 微信公众号一键复制桥（手机端宽度实时预览 + 富文本一键复制直贴公众号后台）
  7. Artboard 设置与全链路连通中心（_config.py 全部 18 项配置 + MCP/Agent/浏览器扩展/原生托盘状态）
  8. 原生剪贴板 CF_HDROP 导出（一键复制真实文件对象，Ctrl+V 直发微信/企业微信/QQ/文件夹）
"""
from __future__ import annotations

import argparse
import collections
import ctypes
import datetime
import json
import mimetypes
import os
import queue
import re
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
    clean = urllib.parse.unquote(rel).lstrip("/\\")
    parts = [p for p in clean.replace("\\", "/").split("/") if p]
    if any(p == ".." for p in parts):
        return None
    try:
        raw_target = base / clean
        target = raw_target.resolve()
        allowed = [
            base.resolve(),
            (REPO_ROOT / "fonts").resolve(),
            (REPO_ROOT / "vendor").resolve(),
            (Path.home() / ".artboard").resolve(),
            DEFAULT_STUDIO_WORKSPACE.resolve(),
        ]
        if any(target == a or a in target.parents for a in allowed):
            return target
        # Allow font files linked via project-local junctions (e.g. .workbuddy/skills/artboard/fonts)
        if target.is_file() and target.suffix.lower() in {".ttf", ".otf", ".woff", ".woff2"} and "fonts" in [p.lower() for p in parts]:
            return target
    except Exception:
        pass
    return None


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


def _detect_canvas_size(root: Path) -> tuple[int, int]:
    st = _read_json(root / "artboard_state.json", {})
    if isinstance(st, dict) and st.get("w") and st.get("h"):
        return int(st["w"]), int(st["h"])
    pj = _read_json(root / "project.json", {})
    if isinstance(pj, dict):
        if pj.get("width") and pj.get("height"):
            return int(pj["width"]), int(pj["height"])
    html_p = root / "src" / "index.html"
    if html_p.is_file():
        txt = html_p.read_text(encoding="utf-8", errors="ignore")
        mw = re.search(r"width\s*:\s*(\d{3,4})px", txt)
        mh = re.search(r"height\s*:\s*(\d{3,4})px", txt)
        if mw and mh:
            return int(mw.group(1)), int(mh.group(1))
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
    """Scan one project directory and cleanly separate finals, assets, and engineering files."""
    if not proj_dir.is_dir():
        return None
    if proj_dir.name.lower() in IGNORE_DIR_NAMES or proj_dir.name.startswith("."):
        return None
    if proj_dir.name in ASSET_DIR_NAMES:
        return None

    finals: list[dict[str, Any]] = []
    assets: list[dict[str, Any]] = []
    engineering: list[dict[str, Any]] = []
    videos: list[dict[str, Any]] = []
    has_index_html = (proj_dir / "src" / "index.html").is_file()
    has_layers_json = (proj_dir / "layers.json").is_file()
    has_gzh_html = False
    latest_mtime = int(proj_dir.stat().st_mtime)

    def make_entry(p: Path, role: str) -> dict[str, Any]:
        nonlocal latest_mtime
        st = p.stat()
        mt = int(st.st_mtime)
        if mt > latest_mtime:
            latest_mtime = mt
        rel_to_mount = p.resolve().relative_to(base_for_mount.resolve()).as_posix()
        rel_in_proj = p.resolve().relative_to(proj_dir.resolve()).as_posix()
        return {
            "id": f"{scope}:{rel_to_mount}",
            "name": p.name,
            "rel_path": rel_in_proj,
            "abs_path": str(p.resolve()),
            "url": f"/{mount_prefix}/{urllib.parse.quote(rel_to_mount)}",
            "role": role,
            "size_bytes": st.st_size,
            "mtime": mt,
            "ext": p.suffix.lower().lstrip("."),
        }

    for p in proj_dir.rglob("*"):
        if not p.is_file():
            continue
        rel_parts = [part.lower() for part in p.relative_to(proj_dir).parts]
        if any(part in IGNORE_DIR_NAMES or part.startswith(".") for part in rel_parts):
            continue
        ext = p.suffix.lower()
        top_dir = rel_parts[0] if len(rel_parts) > 1 else ""

        if ext in VIDEO_EXTS:
            videos.append(make_entry(p, "video"))
            continue

        if ext in IMAGE_EXTS:
            if top_dir in FINAL_DIR_NAMES:
                finals.append(make_entry(p, "final"))
            elif top_dir in ASSET_DIR_NAMES or any(d in ASSET_DIR_NAMES for d in rel_parts[:-1]):
                assets.append(make_entry(p, "asset"))
            elif len(rel_parts) == 1:
                low = p.stem.lower()
                if any(k in low for k in ("raw", "ref", "asset", "mask", "cutout", "bg_", "thumb")):
                    assets.append(make_entry(p, "asset"))
                else:
                    finals.append(make_entry(p, "final"))
            else:
                assets.append(make_entry(p, "asset"))
            continue

        if ext in ENG_EXTS:
            if ext in (".html", ".htm") and ("gzh" in p.stem.lower() or "article" in p.stem.lower() or "wechat" in p.stem.lower()):
                has_gzh_html = True
            engineering.append(make_entry(p, "engineering"))

    finals.sort(key=lambda x: -x["mtime"])
    assets.sort(key=lambda x: -x["mtime"])
    engineering.sort(key=lambda x: x["rel_path"])

    if not finals and not assets and not engineering and not videos:
        return None

    cover = finals[0] if finals else None
    pj = _read_json(proj_dir / "project.json", {})
    title = (pj.get("title") or pj.get("name") or proj_dir.name) if isinstance(pj, dict) else proj_dir.name

    return {
        "id": f"{scope}:{proj_dir.name}",
        "name": title,
        "dir_name": proj_dir.name,
        "scope": scope,
        "root_path": str(proj_dir.resolve()),
        "cover": cover,
        "final_count": len(finals),
        "asset_count": len(assets),
        "engineering_count": len(engineering),
        "video_count": len(videos),
        "has_index_html": has_index_html,
        "has_layers_json": has_layers_json,
        "has_gzh_html": has_gzh_html or has_index_html,
        "mtime": latest_mtime,
        "finals": finals,
        "assets": assets,
        "engineering": engineering,
        "videos": videos,
    }


def _scan_projects(root: Path, workspace_dir: Path | None, archive_dir: Path | None) -> list[dict[str, Any]]:
    projects: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    def add_proj(p_dict: dict[str, Any] | None) -> None:
        if not p_dict:
            return
        rp = os.path.normcase(p_dict["root_path"])
        if rp in seen_paths:
            return
        seen_paths.add(rp)
        projects.append(p_dict)

    if root.is_dir() and ((root / "src" / "index.html").is_file() or (root / "export").is_dir() or (root / "project.json").is_file()):
        add_proj(_classify_project_dir(root, "project", root, "active"))

    if workspace_dir and workspace_dir.is_dir():
        for child in sorted(workspace_dir.iterdir(), key=lambda x: x.stat().st_mtime if x.exists() else 0, reverse=True):
            if child.is_dir():
                add_proj(_classify_project_dir(child, "workspace", workspace_dir, "workspace"))

    if archive_dir and archive_dir.is_dir():
        for child in sorted(archive_dir.iterdir(), key=lambda x: x.stat().st_mtime if x.exists() else 0, reverse=True):
            if child.is_dir():
                add_proj(_classify_project_dir(child, "archive", archive_dir, "archive"))

    projects.sort(key=lambda x: (0 if x["scope"] == "active" else (1 if x["final_count"] > 0 else 2), -x["mtime"]))
    return projects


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


def _start_embedded_review_server(root: Path, preferred_port: int = 8892) -> tuple[Any, int, Any]:
    """Start tools/review-station/review_server.py in-process on a daemon thread so Studio mounts the full native Review Station."""
    if not (REVIEW_STATION_DIR / "review_server.py").is_file():
        return None, 0, None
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
        for p in (preferred_port, 0):
            try:
                srv = _RVServer((LOOPBACK, p), rv.Handler)
                break
            except OSError:
                continue
        if srv is None:
            return None, 0, None
        actual_port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True, name="artboard-review-station")
        t.start()
        return rv, actual_port, srv
    except Exception:
        return None, 0, None


class StudioState:
    def __init__(self, root: Path, workspace_dir: Path | None, archive_dir: Path | None, port: int = 8890) -> None:
        self.root = root.resolve()
        self.workspace_dir = workspace_dir.resolve() if (workspace_dir and workspace_dir.is_dir()) else None
        self.archive_dir = archive_dir.resolve() if (archive_dir and archive_dir.is_dir()) else None
        self.port = port
        self.broker = SSEBroker()
        self.lock = threading.Lock()
        self.review_mod, self.review_port, self.review_server = _start_embedded_review_server(self.root)

    def sync_review_root(self, new_root: Path) -> None:
        if self.review_mod is not None:
            try:
                self.review_mod.set_paths(str(new_root.resolve()), "", "", "", 30, new_root.name)
                os.makedirs(self.review_mod.WORK, exist_ok=True)
            except Exception:
                pass

    @property
    def review_station_url(self) -> str:
        if self.review_port:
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
        return self.root / "src" / "index.html"

    def resolve_local_url(self, url_path: str) -> Path | None:
        clean = urllib.parse.urlparse(url_path).path
        if clean.startswith("/project/"):
            return _safe_under(self.root, clean[len("/project/"):])
        if clean.startswith("/workspace/") and self.workspace_dir:
            return _safe_under(self.workspace_dir, clean[len("/workspace/"):])
        if clean.startswith("/archive/") and self.archive_dir:
            return _safe_under(self.archive_dir, clean[len("/archive/"):])
        return None


def _get_config_payload() -> dict[str, Any]:
    try:
        import _config  # type: ignore
        cfg = _config.load()
        schema = []
        meta = {
            "studio_dir": ("工作区目录", "paths", "text", "默认存放全部设计项目的根目录"),
            "kiln_cli_exe": ("Kiln CLI 路径", "paths", "text", "动效/视频渲染器可执行文件路径"),
            "ffmpeg": ("FFmpeg 路径", "paths", "text", "音视频合成工具路径"),
            "chromium": ("Chromium 路径", "paths", "text", "无头浏览器截图路径（留空自动探测）"),
            "arachne_cli": ("Arachne CLI 路径", "paths", "text", "Arachne 矢量/排版辅助工具路径"),
            "vision_mode": ("视觉检查模式", "vision", "select", "auto / local / off"),
            "vqa_path": ("VQA 模型路径", "vision", "text", "本地视觉问答模型路径"),
            "ocr_path": ("OCR 模型路径", "vision", "text", "本地文字识别模型路径"),
            "proxy_enabled": ("启用网络代理", "network", "bool", "仅在下载海外字体/素材需要代理时开启"),
            "proxy": ("代理地址", "network", "text", "例如 127.0.0.1:7890"),
            "mcp_enabled": ("启用 MCP 服务", "integration", "bool", "允许外部 Agent 通过 MCP 协议调用 Artboard"),
            "bridge_port": ("浏览器扩展端口", "integration", "number", "asset-bridge 本地监听端口（0 为自动）"),
            "bridge_token_ttl": ("扩展令牌有效期(秒)", "integration", "number", "默认 900 秒"),
            "pexels_key": ("Pexels API Key", "assets", "secret", "免版权图库检索密钥"),
            "pixabay_key": ("Pixabay API Key", "assets", "secret", "免版权图库检索密钥"),
            "huaban_cookie": ("花瓣 Cookie", "assets", "secret", "可选，用于检索参考灵感"),
            "iconfont_cookie": ("Iconfont Cookie", "assets", "secret", "可选，用于矢量图标检索"),
            "pinterest_cookie": ("Pinterest Cookie", "assets", "secret", "可选，用于海外参考图检索"),
        }
        for key, (label, group, kind, hint) in meta.items():
            schema.append({
                "key": key,
                "label": label,
                "group": group,
                "kind": kind,
                "hint": hint,
                "value": cfg.get(key, _config.DEFAULTS.get(key, "")),
            })
        return {"ok": True, "config_path": str(_config.CONFIG_PATH), "values": cfg, "schema": schema}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "values": {}, "schema": []}


def _save_config_payload(updates: dict[str, Any]) -> dict[str, Any]:
    try:
        import _config  # type: ignore
        cur = _config.load()
        for k, v in updates.items():
            if k in _config.DEFAULTS:
                default_val = _config.DEFAULTS[k]
                if isinstance(default_val, bool):
                    cur[k] = bool(v)
                elif isinstance(default_val, int):
                    cur[k] = int(v or 0)
                else:
                    cur[k] = str(v) if v is not None else ""
        _config.save(cur)
        return {"ok": True, "values": cur}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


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


def _scan_wechat_articles(root: Path, workspace_dir: Path | None = None) -> list[dict[str, Any]]:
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
            rel = p.relative_to(base).as_posix()
            parent_rel = p.parent.relative_to(base).as_posix()
            base_url = f"/{mount_prefix}/" if parent_rel in ("", ".") else f"/{mount_prefix}/{urllib.parse.quote(parent_rel)}/"
            info = _inspect_wechat_html(content, p.stem)
            proj_name = rel.split("/")[0] if (mount_prefix == "workspace" and "/" in rel) else base.name
            articles.append({
                "id": f"{mount_prefix}:{rel}",
                "title": info["title"],
                "project_name": proj_name,
                "scope": scope_label,
                "rel_path": rel,
                "base_url": base_url,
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
    return articles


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
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path == "/api/health":
                self._send_json({"ok": True, "service": "artboard-studio", "version": "2.3.0", "root": str(state.root)})
                return

            if path == "/api/events":
                self._handle_sse()
                return

            if path == "/api/info":
                w, h = _detect_canvas_size(state.root)
                _, patch_st = _run_py_json("patch.py", ["status", "--root", str(state.root)], state.root, timeout=15)
                ledger = _read_json(state.root / "design_ledger.json", {})
                self._send_json({
                    "ok": True,
                    "version": "2.3.0",
                    "root": str(state.root),
                    "project_name": state.root.name,
                    "has_index_html": state.html_path.is_file(),
                    "index_url": "/project/src/index.html" if state.html_path.is_file() else None,
                    "canvas": {"width": w, "height": h},
                    "revision": patch_st.get("revision", 0),
                    "checkpoints": patch_st.get("checkpoints", []),
                    "has_workspace": state.workspace_dir is not None,
                    "workspace_path": str(state.workspace_dir) if state.workspace_dir else None,
                    "has_archive": state.archive_dir is not None,
                    "archive_path": str(state.archive_dir) if state.archive_dir else None,
                    "has_material_viewer": (MAT_VIEWER_DIR / "index.html").is_file(),
                    "has_review_station": (REVIEW_STATION_DIR / "review.html").is_file(),
                    "review_station_url": state.review_station_url,
                    "review_station_port": state.review_port,
                    "ledger_entries": len(ledger.get("entries") or []) if isinstance(ledger, dict) else 0,
                })
                return

            if path == "/api/projects":
                projects = _scan_projects(state.root, state.workspace_dir, state.archive_dir)
                self._send_json({"ok": True, "count": len(projects), "active_root": str(state.root), "projects": projects})
                return

            if path == "/api/gallery":
                projects = _scan_projects(state.root, state.workspace_dir, state.archive_dir)
                items = []
                for proj in projects:
                    for f in proj["finals"]:
                        items.append({
                            "id": f["id"],
                            "name": f["name"],
                            "rel_path": f["rel_path"],
                            "scope": proj["scope"],
                            "tag": proj["name"],
                            "url": f["url"],
                            "size_bytes": f["size_bytes"],
                            "mtime": f["mtime"],
                            "ext": f["ext"],
                        })
                self._send_json({"ok": True, "count": len(items), "items": items[:200]})
                return

            if path in ("/api/annotations", "/api/notes"):
                import annotations as ann_mod  # type: ignore
                items = ann_mod.load_annotations(state.root)
                self._send_json({"ok": True, "count": len(items), "annotations": items, "notes": items})
                return

            if path == "/api/manifest":
                payload = _load_material_manifest(state.root, qs)
                self._send_json(payload, 200 if payload.get("ok") else 404)
                return

            if path == "/api/wechat-oa/articles":
                articles = _scan_wechat_articles(state.root, state.workspace_dir)
                self._send_json({"ok": True, "count": len(articles), "articles": articles})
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

            if path == "/api/hub/status":
                cfg_data = _get_config_payload().get("values", {})
                tray_health = _probe_http_json(_local_url(TRAY_PORT, "/health"), timeout=0.35)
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
                rc, res = _run_py_json("patch.py", ["status", "--root", str(state.root)], state.root, timeout=15)
                self._send_json(res, 200 if rc == 0 else 400)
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
            target = _safe_under(DIST_DIR, path)
            if target and target.is_file():
                self._send_file(target)
                return
            if (DIST_DIR / "index.html").is_file():
                self._send_file(DIST_DIR / "index.html")
                return
            self._send_json({"ok": False, "error": "DIST_NOT_BUILT"}, 404)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            body = self._read_body_json()

            if path == "/api/projects/select":
                raw_root = str(body.get("root_path") or "").strip()
                if not raw_root:
                    self._send_json({"ok": False, "error": "MISSING_ROOT_PATH"}, 400)
                    return
                candidate = Path(raw_root).resolve()
                allowed_bases = [b.resolve() for b in (state.root, state.workspace_dir, state.archive_dir, DEFAULT_STUDIO_WORKSPACE) if b and b.is_dir()]
                if not candidate.is_dir() or not any(candidate == b or b in candidate.parents for b in allowed_bases):
                    self._send_json({"ok": False, "error": "PROJECT_PATH_NOT_ALLOWED"}, 403)
                    return
                with state.lock:
                    state.root = candidate
                    state.sync_review_root(candidate)
                state.broker.publish({"type": "project_switched", "project": candidate.name, "root": str(candidate)})
                self._send_json({"ok": True, "root": str(candidate), "project_name": candidate.name, "review_station_url": state.review_station_url})
                return

            if path == "/api/wechat-oa/inspect":
                raw_html = str(body.get("html") or "")
                title_fb = str(body.get("title") or "自定义图文")
                info = _inspect_wechat_html(raw_html, title_fb)
                self._send_json({"ok": True, **info})
                return

            if path == "/api/export/clipboard":
                raw_url = str(body.get("url") or "").strip()
                raw_abs = str(body.get("abs_path") or "").strip()
                target: Path | None = None
                if raw_url:
                    target = state.resolve_local_url(raw_url)
                elif raw_abs:
                    cand = Path(raw_abs).resolve()
                    allowed_bases = [b.resolve() for b in (state.root, state.workspace_dir, state.archive_dir, DEFAULT_STUDIO_WORKSPACE) if b and b.is_dir()]
                    if cand.is_file() and any(b in cand.parents for b in allowed_bases):
                        target = cand
                if not target or not target.is_file():
                    self._send_json({"ok": False, "error": "FILE_NOT_FOUND"}, 404)
                    return
                ok, msg = _copy_file_to_windows_clipboard(target)
                self._send_json({"ok": ok, "path": msg if ok else "", "error": "" if ok else msg}, 200 if ok else 500)
                return

            if path == "/api/export/tray-drag":
                raw_url = str(body.get("url") or "").strip()
                target = state.resolve_local_url(raw_url) if raw_url else None
                if not target or not target.is_file():
                    self._send_json({"ok": False, "error": "FILE_NOT_FOUND"}, 404)
                    return
                try:
                    req = urllib.request.Request(
                        _local_url(TRAY_PORT, "/show-drag"),
                        data=json.dumps({"path": str(target.resolve()), "name": target.name}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=1.0) as resp:
                        self._send_json({"ok": resp.status == 200, "path": str(target.resolve())})
                        return
                except Exception:
                    ok, msg = _copy_file_to_windows_clipboard(target)
                    self._send_json({"ok": ok, "fallback": "clipboard_cf_hdrop", "path": str(target.resolve()), "message": "原生托盘助手未运行，已自动写入系统剪贴板，可直接 Ctrl+V 发到微信/企微/QQ"})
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
                res = _save_config_payload(body.get("values") if isinstance(body.get("values"), dict) else body)
                if res.get("ok"):
                    new_studio = str(res["values"].get("studio_dir") or "").strip()
                    if new_studio and Path(new_studio).is_dir():
                        state.workspace_dir = Path(new_studio).resolve()
                self._send_json(res, 200 if res.get("ok") else 400)
                return

            if path in ("/api/annotations", "/api/notes"):
                import annotations as ann_mod  # type: ignore
                with state.lock:
                    items = ann_mod.load_annotations(state.root)
                    if "replace_all" in body and isinstance(body.get("annotations") or body.get("notes"), list):
                        items = list(body.get("annotations") or body.get("notes") or [])
                    elif body.get("action") == "resolve" and body.get("id"):
                        for it in items:
                            if it.get("id") == body["id"]:
                                it["status"] = "resolved"
                                it["resolved_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                    else:
                        note: dict[str, Any] = {
                            "id": body.get("id") or f"ann_{time.time_ns()}",
                            "kind": body.get("kind") or "pin",
                            "image": body.get("image") or "",
                            "target_id": body.get("target_id") or "",
                            "selector": body.get("selector") or "",
                            "x": body.get("x"),
                            "y": body.get("y"),
                            "box": body.get("box"),
                            "from_box": body.get("from_box"),
                            "to_box": body.get("to_box"),
                            "dx": body.get("dx"),
                            "dy": body.get("dy"),
                            "text": (body.get("text") or "").strip(),
                            "status": body.get("status") or "open",
                            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        }
                        items.append(note)
                    ann_mod.save_annotations(state.root, items)
                state.broker.publish({"type": "notes_updated", "count": len(items)})
                self._send_json({"ok": True, "count": len(items), "annotations": items, "notes": items})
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
                    steps = str(int(body.get("steps") or 1))
                    rc, res = _run_py_json("patch.py", ["undo", "--root", str(state.root), "--steps", steps], state.root)
                    state.broker.publish({"type": "agent_action", "action": "undo", "ok": rc == 0, "revision": res.get("revision")})
                    self._send_json(res, 200 if rc == 0 else 400)
                    return
                state.broker.publish({"type": "agent_action", "action": "keep", "ok": True})
                self._send_json({"ok": True, "action": "keep"})
                return

            if path == "/api/patch/apply":
                ab_id = (body.get("ab_id") or body.get("replace_id") or "").strip()
                html_snippet = body.get("html")
                text_val = body.get("text")
                full_html = body.get("full_html")
                if_rev = body.get("if_revision")

                if ab_id and (html_snippet is not None or text_val is not None):
                    args = ["apply", "--root", str(state.root), "--replace-id", ab_id]
                    if if_rev is not None:
                        args.extend(["--if-revision", str(if_rev)])
                    if text_val is not None and html_snippet is None:
                        args.extend(["--text", str(text_val)])
                    else:
                        args.extend(["--html", str(html_snippet)])
                    rc, res = _run_py_json("patch.py", args, state.root)
                    if rc == 0:
                        state.broker.publish({
                            "type": "studio_patch",
                            "target_id": ab_id,
                            "summary": f"微调元素 {ab_id}",
                            "revision": res.get("revision"),
                        })
                    self._send_json(res, 200 if rc == 0 else (409 if rc == 4 else 400))
                    return

                if isinstance(full_html, str) and full_html.strip() and state.html_path.is_file():
                    with state.lock:
                        ckpt_dir = state.root / ".artboard_checkpoints"
                        ckpt_dir.mkdir(parents=True, exist_ok=True)
                        pj_path = state.root / "project.json"
                        pj = _read_json(pj_path, {"revision": 0, "checkpoints": []})
                        rev = int(pj.get("revision") or 0)
                        if if_rev is not None and int(if_rev) != rev:
                            self._send_json({"ok": False, "error": "REVISION_CONFLICT", "expected": if_rev, "actual": rev}, 409)
                            return
                        prev = state.html_path.read_text(encoding="utf-8")
                        ckpt_name = f"rev_{rev:04d}.html"
                        (ckpt_dir / ckpt_name).write_text(prev, encoding="utf-8")
                        tmp_html = state.html_path.with_suffix(".html.tmp")
                        tmp_html.write_text(full_html, encoding="utf-8")
                        os.replace(tmp_html, state.html_path)
                        pj["revision"] = rev + 1
                        ckpts = list(pj.get("checkpoints") or [])
                        ckpts.append({"revision": rev, "file": ckpt_name, "note": body.get("summary") or "studio micro-edit"})
                        pj["checkpoints"] = ckpts[-30:]
                        _atomic_write_json(pj_path, pj)
                    state.broker.publish({
                        "type": "studio_patch",
                        "target_id": ab_id or "dom",
                        "summary": body.get("summary") or "画布/图层微调已写回源码",
                        "revision": rev + 1,
                    })
                    self._send_json({"ok": True, "revision": rev + 1})
                    return

                self._send_json({"ok": False, "error": "INVALID_PATCH_PAYLOAD"}, 400)
                return

            if path == "/api/patch/undo":
                steps = max(1, int(body.get("steps") or 1))
                pj_path = state.root / "project.json"
                ckpt_dir = state.root / ".artboard_checkpoints"
                with state.lock:
                    pj = _read_json(pj_path, {})
                    ckpts = list(pj.get("checkpoints") or [])
                    if ckpts and ckpt_dir.is_dir():
                        target = None
                        for _ in range(min(steps, len(ckpts))):
                            target = ckpts.pop()
                        ckpt_file = ckpt_dir / str(target.get("file") or "") if isinstance(target, dict) else None
                        if ckpt_file and ckpt_file.is_file() and state.html_path.is_file():
                            restored = ckpt_file.read_text(encoding="utf-8")
                            tmp_html = state.html_path.with_suffix(".html.tmp")
                            tmp_html.write_text(restored, encoding="utf-8")
                            os.replace(tmp_html, state.html_path)
                            new_rev = int(target.get("revision") or max(0, int(pj.get("revision") or 1) - 1))
                            pj["revision"] = new_rev
                            pj["checkpoints"] = ckpts
                            _atomic_write_json(pj_path, pj)
                            state.broker.publish({"type": "studio_undo", "summary": f"已撤销 {steps} 步", "revision": new_rev})
                            self._send_json({"ok": True, "revision": new_rev, "restored_from": ckpt_file.name}, 200)
                            return
                rc, res = _run_py_json("patch.py", ["undo", "--root", str(state.root), "--steps", str(steps)], state.root)
                if rc == 0:
                    state.broker.publish({"type": "studio_undo", "summary": f"已撤销 {steps} 步", "revision": res.get("revision")})
                self._send_json(res, 200 if rc == 0 else 400)
                return

            if path == "/api/render":
                if not state.html_path.is_file():
                    self._send_json({"ok": False, "error": "INDEX_HTML_NOT_FOUND"}, 404)
                    return
                w, h = _detect_canvas_size(state.root)
                w = int(body.get("width") or w)
                h = int(body.get("height") or h)
                scale = str(body.get("scale") or 2)
                out_dir = state.root / "export"
                out_dir.mkdir(parents=True, exist_ok=True)
                out_name = body.get("output") or f"studio_render_{int(time.time())}.png"
                out_path = out_dir / Path(out_name).name
                rc, res = _run_py_json(
                    "quick_render.py",
                    ["--source", str(state.html_path), "--output", str(out_path), "--width", str(w), "--height", str(h), "--scale", scale],
                    state.root,
                    timeout=120,
                )
                if rc == 0:
                    rel = out_path.relative_to(state.root).as_posix()
                    res["output_url"] = f"/project/{urllib.parse.quote(rel)}"
                    state.broker.publish({"type": "render_done", "summary": f"已重渲 {out_path.name}", "output_url": res["output_url"]})
                self._send_json(res, 200 if rc == 0 else 500)
                return

            self._send_json({"ok": False, "error": "UNKNOWN_ENDPOINT"}, 404)

    return StudioHandler


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Artboard Studio 统一独立前端服务（V2.3.0）")
    p.add_argument("--root", default="", help="Artboard 项目根目录（留空则自动探测工作区最新项目）")
    p.add_argument("--workspace", default="", help="多项目工作区根目录（默认读取 config.json 的 studio_dir）")
    p.add_argument("--archive", default="", help="可选成品画廊归档目录")
    p.add_argument("--host", default=LOOPBACK, help="监听地址")
    p.add_argument("--port", type=int, default=8890, help="监听端口（0 为自动分配）")
    p.add_argument("--open", dest="open_browser", action="store_true", help="启动后自动打开浏览器")
    p.add_argument("--no-open", dest="open_browser", action="store_false", help="不自动打开浏览器")
    p.set_defaults(open_browser=False)
    args = p.parse_args(argv)

    cfg_studio_dir = ""
    try:
        import _config  # type: ignore
        cfg_studio_dir = str(_config.load().get("studio_dir") or "").strip()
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

    archive = Path(args.archive).resolve() if args.archive else (DEFAULT_ARCHIVE if DEFAULT_ARCHIVE.is_dir() else None)
    state = StudioState(root=root, workspace_dir=workspace_dir, archive_dir=archive, port=args.port)

    server = ThreadingHTTPServer((args.host, args.port), make_handler(state))
    actual_port = server.server_address[1]
    state.port = actual_port
    url = _local_url(actual_port, "/")
    print(json.dumps({
        "ok": True,
        "service": "artboard-studio",
        "version": "2.3.0",
        "url": url,
        "root": str(root),
        "workspace": str(workspace_dir) if workspace_dir else None,
        "archive": str(archive) if archive else None,
        "dist_ready": (DIST_DIR / "index.html").is_file(),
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
