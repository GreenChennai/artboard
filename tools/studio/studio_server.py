#!/usr/bin/env python3
"""Artboard Studio — 统一独立 Web 前端服务端（V2.2.9）。

单进程纯 Python 标准库 HTTP + SSE 服务，统一承载：
  1. 成品画廊（Miora 风格瀑布流、AB 对比灯箱、框选批注落盘 review/审片意见.json）
  2. 轻编辑审阅台（实时 iframe + moveable DOM 微调、乐观锁写回 patch.py、SSE 实时跟随、Keep/Undo、quick_render 重渲）
  3. 3D 材质工作台（内嵌离线 Three.js r187 material-viewer 与 Arachne CLI 探测）

用法：
  python tools/studio/studio_server.py --root <项目目录> [--archive <画廊目录>] [--port 8890] [--open]
"""
from __future__ import annotations

import argparse
import collections
import datetime
import json
import mimetypes
import os
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

STUDIO_DIR = Path(__file__).resolve().parent
DIST_DIR = STUDIO_DIR / "dist"
REPO_ROOT = STUDIO_DIR.parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
MAT_VIEWER_DIR = REPO_ROOT / "tools" / "material-viewer"
VENDOR_DIR = REPO_ROOT / "vendor"
DEFAULT_ARCHIVE = Path("D:/Github/_research/artboard_showcase_archive")

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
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
}


class SSEBroker:
    def __init__(self, maxlen: int = 25) -> None:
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
    try:
        target = (base / clean).resolve()
        base_res = base.resolve()
        if target == base_res or base_res in target.parents:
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


def _scan_gallery(root: Path, archive_dir: Path | None, limit: int = 160) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_file(p: Path, scope: str, mount_prefix: str, base: Path, tag: str) -> None:
        if p.suffix.lower() not in IMAGE_EXTS:
            return
        try:
            rel = p.resolve().relative_to(base.resolve()).as_posix()
        except Exception:
            return
        key = f"{scope}:{rel}"
        if key in seen:
            return
        seen.add(key)
        stat = p.stat()
        items.append({
            "id": key,
            "name": p.name,
            "rel_path": rel,
            "scope": scope,
            "tag": tag,
            "url": f"/{mount_prefix}/{urllib.parse.quote(rel)}",
            "size_bytes": stat.st_size,
            "mtime": int(stat.st_mtime),
            "ext": p.suffix.lower().lstrip("."),
        })

    # 1. Scan current project outputs first
    if root.is_dir():
        for sub, tag in (("export", "final"), ("output", "final"), ("", "project"), ("work", "process")):
            d = root / sub if sub else root
            if not d.is_dir():
                continue
            iterable = d.iterdir() if not sub else d.rglob("*")
            for p in iterable:
                if p.is_file() and not any(part.startswith(".") or part == "node_modules" for part in p.parts):
                    add_file(p, "project", "project", root, tag)

    # 2. Scan archive manifest if available
    if archive_dir and archive_dir.is_dir():
        manifest = _read_json(archive_dir / "manifest.json", None)
        if isinstance(manifest, dict) and isinstance(manifest.get("items"), list):
            for entry in manifest["items"]:
                if len(items) >= limit:
                    break
                rel = entry.get("rel_path") or entry.get("path") or ""
                if not rel:
                    continue
                p = archive_dir / rel
                if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
                    key = f"archive:{rel}"
                    if key in seen:
                        continue
                    seen.add(key)
                    items.append({
                        "id": key,
                        "name": p.name,
                        "rel_path": rel,
                        "scope": "archive",
                        "tag": entry.get("category") or entry.get("group") or "archive",
                        "url": f"/archive/{urllib.parse.quote(rel.replace(os.sep, '/'))}",
                        "size_bytes": int(entry.get("size_bytes") or p.stat().st_size),
                        "mtime": int(p.stat().st_mtime),
                        "ext": p.suffix.lower().lstrip("."),
                    })
        else:
            for p in sorted(archive_dir.rglob("*"), key=lambda x: x.stat().st_mtime if x.is_file() else 0, reverse=True):
                if len(items) >= limit:
                    break
                if p.is_file():
                    add_file(p, "archive", "archive", archive_dir, "archive")

    items.sort(key=lambda x: (0 if x["scope"] == "project" else 1, -x["mtime"]))
    return items[:limit]


class StudioState:
    def __init__(self, root: Path, archive_dir: Path | None) -> None:
        self.root = root.resolve()
        self.archive_dir = archive_dir.resolve() if (archive_dir and archive_dir.is_dir()) else None
        self.broker = SSEBroker()
        self.lock = threading.Lock()

    @property
    def notes_path(self) -> Path:
        return self.root / "review" / "审片意见.json"

    @property
    def html_path(self) -> Path:
        return self.root / "src" / "index.html"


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
            raw = self.rfile.read(min(length, 4 * 1024 * 1024))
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
                self.wfile.write(f"event: hello\ndata: {json.dumps({'ok': True, 'root': str(state.root)}, ensure_ascii=False)}\n\n".encode("utf-8"))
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

            if path == "/api/health":
                self._send_json({"ok": True, "service": "artboard-studio", "version": "2.2.9"})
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
                    "version": "2.2.9",
                    "root": str(state.root),
                    "project_name": state.root.name,
                    "has_index_html": state.html_path.is_file(),
                    "index_url": "/project/src/index.html" if state.html_path.is_file() else None,
                    "canvas": {"width": w, "height": h},
                    "revision": patch_st.get("revision", 0),
                    "checkpoints": patch_st.get("checkpoints", []),
                    "has_archive": state.archive_dir is not None,
                    "archive_path": str(state.archive_dir) if state.archive_dir else None,
                    "has_material_viewer": (MAT_VIEWER_DIR / "index.html").is_file(),
                    "ledger_entries": len(ledger.get("entries") or []) if isinstance(ledger, dict) else 0,
                })
                return

            if path == "/api/gallery":
                qs = urllib.parse.parse_qs(parsed.query)
                limit = int((qs.get("limit") or ["160"])[0])
                items = _scan_gallery(state.root, state.archive_dir, limit=min(limit, 400))
                self._send_json({"ok": True, "count": len(items), "items": items})
                return

            if path == "/api/notes":
                notes = _read_json(state.notes_path, {"notes": []})
                if isinstance(notes, list):
                    notes = {"notes": notes}
                self._send_json({"ok": True, "notes": notes.get("notes", [])})
                return

            if path == "/api/patch/status":
                rc, res = _run_py_json("patch.py", ["status", "--root", str(state.root)], state.root, timeout=15)
                self._send_json(res, 200 if rc == 0 else 400)
                return

            if path == "/api/arachne/probe":
                rc, res = _run_py_json("arachne_bridge.py", ["probe"], state.root, timeout=15)
                self._send_json(res, 200)
                return

            # Project static files
            if path.startswith("/project/"):
                target = _safe_under(state.root, path[len("/project/"):])
                if target:
                    self._send_file(target)
                    return
                self._send_json({"ok": False, "error": "FORBIDDEN"}, 403)
                return

            # Archive static files
            if path.startswith("/archive/") and state.archive_dir:
                target = _safe_under(state.archive_dir, path[len("/archive/"):])
                if target:
                    self._send_file(target)
                    return
                self._send_json({"ok": False, "error": "FORBIDDEN"}, 403)
                return

            # Embedded 3D Material Viewer & offline Three.js vendor
            if path == "/material-viewer" or path == "/material-viewer/":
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
            if path.startswith("/vendor/"):
                target = _safe_under(VENDOR_DIR, path[len("/vendor/"):])
                if target:
                    self._send_file(target)
                    return
                self._send_json({"ok": False, "error": "NOT_FOUND"}, 404)
                return

            # Studio built frontend (dist/)
            if path == "/" or path == "":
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

            if path == "/api/notes":
                with state.lock:
                    cur = _read_json(state.notes_path, {"notes": []})
                    if isinstance(cur, list):
                        cur = {"notes": cur}
                    notes = cur.get("notes") or []
                    if "replace_all" in body and isinstance(body.get("notes"), list):
                        notes = body["notes"]
                    else:
                        note = {
                            "id": body.get("id") or f"n_{time.time_ns()}",
                            "image": body.get("image") or "",
                            "target_id": body.get("target_id") or "",
                            "box": body.get("box"),
                            "text": (body.get("text") or "").strip(),
                            "kind": body.get("kind") or "annotation",
                            "status": body.get("status") or "open",
                            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        }
                        notes.append(note)
                    _atomic_write_json(state.notes_path, {"version": "2.2.9", "notes": notes})
                state.broker.publish({"type": "notes_updated", "count": len(notes)})
                self._send_json({"ok": True, "count": len(notes), "notes": notes})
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

                # Mode A: Semantic data-ab-id patch via scripts/patch.py (optimistic lock + checkpoint)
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

                # Mode B: Direct full DOM micro-edit writeback (with automatic checkpoint for Undo!)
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
                        "summary": body.get("summary") or "画布微调已写回源码",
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
    p = argparse.ArgumentParser(description="Artboard Studio 统一独立前端服务（V2.2.9）")
    p.add_argument("--root", default=".", help="Artboard 项目根目录（包含 src/index.html 或 export/）")
    p.add_argument("--archive", default="", help="可选成品画廊归档目录（默认自动探测 artboard_showcase_archive）")
    p.add_argument("--host", default="127.0.0.1", help="监听地址")
    p.add_argument("--port", type=int, default=8890, help="监听端口（0 为自动分配）")
    p.add_argument("--open", dest="open_browser", action="store_true", help="启动后自动打开浏览器")
    p.add_argument("--no-open", dest="open_browser", action="store_false", help="不自动打开浏览器")
    p.set_defaults(open_browser=False)
    args = p.parse_args(argv)

    root = Path(args.root).resolve()
    archive = Path(args.archive).resolve() if args.archive else (DEFAULT_ARCHIVE if DEFAULT_ARCHIVE.is_dir() else None)
    state = StudioState(root=root, archive_dir=archive)

    server = ThreadingHTTPServer((args.host, args.port), make_handler(state))
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}/"
    print(json.dumps({
        "ok": True,
        "service": "artboard-studio",
        "version": "2.2.9",
        "url": url,
        "root": str(root),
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
