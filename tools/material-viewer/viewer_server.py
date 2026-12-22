#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Material Viewer local server — Python standard library only.

Routes
    /                       index.html (Studio Workbench)
    /static/*               this folder
    /vendor/three/*         <repo>/vendor/three/*
    /demo/*                 generated built-in layered demo
    /project/*              --layers external project directory
    /presets/*              saved material/lighting presets
    /api/manifest           normalized layer manifest
    /api/save-preset        POST current viewer state -> presets/*.json
    /api/health             tiny liveness probe

Usage
    python tools/material-viewer/viewer_server.py
    python tools/material-viewer/viewer_server.py --port 8765 --no-open
    python tools/material-viewer/viewer_server.py --layers D:/my-shop/laser-ticket
    python tools/material-viewer/viewer_server.py --layers D:/my-shop/layers.json
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import mimetypes
import os
import re
import socketserver
import subprocess
import sys
import threading
import traceback
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent.parent
VENDOR = SKILL / "vendor" / "three"
DEMO = HERE / "demo"
PRESETS = HERE / "presets"
GENERATOR = HERE / "gen_demo_layers.py"

VERSION = "2.3.0"
PRESET_SCHEMA_VERSION = "1.0"
CARRIER_IDS = {
    "laser_ticket", "badge", "clear_card", "acrylic_standee",
    "poster_print", "folding_box", "gift_box", "pouch", "bottle_label",
    "quicksand_block", "parallax_holo_card",
}
CARRIER_ALIASES = {
    "ticket": "laser_ticket", "poster": "clear_card", "acrylic": "acrylic_standee",
    "quicksand": "quicksand_block", "liuma": "quicksand_block",
    "parallax_card": "parallax_holo_card", "holo_card": "parallax_holo_card",
}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif"}
MAX_BODY = 12 * 1024 * 1024
DEMO_FILES = ["bg.png", "hero.png", "frame_foil.png", "mask_foil.png",
              "sparkles.png", "layers.json"]

PROJECT_DIR: Path | None = None
MANIFEST: dict = {}
LOAD_NOTES: list[str] = []


class ConfigError(RuntimeError):
    pass


def _read_image_size(path: Path) -> list[int] | None:
    """Cheap PNG/JPEG/WebP header probe (no third-party imports)."""
    try:
        with path.open("rb") as f:
            head = f.read(32)
            if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
                import struct
                return list(struct.unpack(">II", head[16:24]))
            if head[:2] == b"\xff\xd8":
                f.seek(2)
                while True:
                    marker = f.read(2)
                    if len(marker) < 2:
                        break
                    if marker[0] != 0xFF:
                        continue
                    code = marker[1]
                    if code in (0xD8, 0xD9):
                        continue
                    seg = f.read(2)
                    if len(seg) < 2:
                        break
                    seglen = int.from_bytes(seg, "big")
                    if code in (0xC0, 0xC1, 0xC2):
                        f.read(1)
                        h, w = int.from_bytes(f.read(2), "big"), int.from_bytes(f.read(2), "big")
                        return [w, h]
                    f.seek(max(0, seglen - 2), 1)
            if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                if head[12:16] == b"VP8X":
                    w = 1 + int.from_bytes(head[24:27], "little")
                    h = 1 + int.from_bytes(head[27:30], "little")
                    return [w, h]
    except (OSError, ValueError):
        pass
    return None


def ensure_demo() -> None:
    """Generate the demo on first launch; never prevent the server from booting."""
    missing = [n for n in DEMO_FILES if not (DEMO / n).is_file()]
    if not missing:
        return
    print(f"[viewer] demo assets missing ({', '.join(missing)}), generating…", flush=True)
    try:
        subprocess.run([sys.executable, str(GENERATOR)], cwd=str(HERE), check=True,
                       timeout=300)
    except Exception as exc:  # noqa: BLE001
        print(f"[viewer] demo generation failed: {exc}", file=sys.stderr, flush=True)


def _safe_relative(raw: str, base: Path) -> tuple[Path, str]:
    p = Path(str(raw)).expanduser()
    if not p.is_absolute():
        p = base / p
    p = p.resolve()
    try:
        rel = p.relative_to(base.resolve())
    except ValueError as exc:
        raise ConfigError(f"layer path escapes project directory: {raw}") from exc
    if not p.is_file():
        raise ConfigError(f"layer file not found: {raw}")
    if p.suffix.lower() not in IMAGE_EXT:
        raise ConfigError(f"unsupported image type: {raw}")
    return p, rel.as_posix()


def _url_for(rel: str, mount: str) -> str:
    return mount + "/" + urllib.parse.quote(rel, safe="/")


def _load_raw(layers_arg: str | None) -> tuple[dict, Path | None, str]:
    global PROJECT_DIR

    if not layers_arg:
        ensure_demo()
        path = DEMO / "layers.json"
        if not path.is_file():
            raise ConfigError("demo/layers.json missing and could not be generated")
        PROJECT_DIR = None
        return json.loads(path.read_text(encoding="utf-8")), DEMO, "demo"

    p = Path(layers_arg).expanduser()
    if not p.is_absolute():
        p = (Path.cwd() / p)
    p = p.resolve()
    if p.is_dir():
        manifest_path = p / "layers.json"
        if manifest_path.is_file():
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            PROJECT_DIR = p
            return data, p, "project"
        # Directory without a manifest: stack every image by filename.
        files = sorted([x for x in p.iterdir()
                        if x.is_file() and x.suffix.lower() in IMAGE_EXT],
                       key=lambda x: x.name.lower())
        if not files:
            raise ConfigError(f"no layers.json and no images in {p}")
        layers = []
        for i, f in enumerate(files):
            stem = f.stem
            lower = stem.lower()
            z = 0.0 if any(k in lower for k in ("bg", "back", "base")) else float(i)
            layers.append({
                "id": re.sub(r"\W+", "-", stem.lower()).strip("-") or f"layer-{i}",
                "name": stem.replace("-", " ").replace("_", " ").title(),
                "file": f.name, "z": z, "material": "matte-paper",
            })
        PROJECT_DIR = p
        return {"version": 1, "title": p.name, "carrier": "ticket",
                "size": None, "layers": layers}, p, "project"

    if p.is_file():
        if p.suffix.lower() != ".json":
            raise ConfigError("--layers must be a directory or layers.json")
        PROJECT_DIR = p.parent
        return json.loads(p.read_text(encoding="utf-8")), p.parent, "project"
    raise ConfigError(f"--layers path not found: {layers_arg}")


def _normalize(data: dict, base: Path, source: str) -> dict:
    raw_layers = data.get("layers") or data.get("items")
    if not isinstance(raw_layers, list) or not raw_layers:
        raise ConfigError("manifest has no non-empty 'layers' array")

    mount = "/demo" if source == "demo" else "/project"
    out_layers = []
    for idx, item in enumerate(raw_layers):
        if not isinstance(item, dict):
            raise ConfigError(f"layer #{idx} is not an object")
        raw_file = item.get("file") or item.get("path") or item.get("src")
        if not raw_file:
            raise ConfigError(f"layer #{idx} has no file/path/src")
        try:
            path, rel = _safe_relative(str(raw_file), base)
        except ConfigError as exc:
            if source == "demo":
                raise
            LOAD_NOTES.append(str(exc))
            continue
        size = _read_image_size(path)
        layer = {
            "id": str(item.get("id") or f"layer-{idx}"),
            "index": idx,
            "name": str(item.get("name") or path.stem.replace("_", " ").title()),
            "nameZh": str(item.get("nameZh") or item.get("name_zh") or ""),
            "url": _url_for(rel, mount),
            "thumb": _url_for(rel, mount),
            "z": float(item.get("z", idx / max(1, len(raw_layers) - 1))),
            "material": str(item.get("material") or item.get("process") or "matte-paper"),
            "opacity": float(item.get("opacity", 1.0)),
            "strength": float(item.get("strength", 0.7)),
            "metalness": float(item.get("metalness", 0.5)),
            "scale": float(item.get("scale", 1.0)),
            "relief": float(item.get("relief", 0.3)),
            "visible": bool(item.get("visible", True)),
            "metal": str(item.get("metal") or "champagne"),
            "processOptions": item.get("processOptions") or {},
            "mask": None,
            "size": size,
        }
        mask_raw = item.get("mask")
        if mask_raw:
            try:
                _, mask_rel = _safe_relative(str(mask_raw), base)
                layer["mask"] = _url_for(mask_rel, mount)
            except ConfigError as exc:
                LOAD_NOTES.append(str(exc))
        out_layers.append(layer)

    if not out_layers:
        raise ConfigError("no readable layers in manifest")

    size = data.get("size")
    if not size:
        size = out_layers[0].get("size")
    aspect = None
    if isinstance(size, (list, tuple)) and len(size) == 2 and size[1]:
        aspect = float(size[0]) / float(size[1])
    else:
        aspect = None

    identity = _project_identity(base if source == "project" else None, data)
    faces = {}
    raw_faces = data.get("faces")
    if isinstance(raw_faces, dict):
        for face, raw_file in raw_faces.items():
            if not raw_file:
                continue
            try:
                _, face_rel = _safe_relative(str(raw_file), base)
                faces[str(face)] = _url_for(face_rel, mount)
            except ConfigError as exc:
                LOAD_NOTES.append(str(exc))

    return {
        "version": data.get("version", 1),
        "title": str(data.get("title") or ("Astral Voyage · Midnight Atelier"
                                           if source == "demo" else base.name)),
        "carrier": str(data.get("carrier") or "laser_ticket"),
        "background": str(data.get("background") or "#060814"),
        "size": list(size) if isinstance(size, (list, tuple)) else None,
        "aspect": aspect,
        "source": source,
        "projectDir": str(base) if source == "project" else None,
        "identity": identity,
        "project_id": identity["project_id"],
        "revision": identity["revision"],
        "faces": faces,
        "layers": out_layers,
        "notes": list(LOAD_NOTES),
        "viewerVersion": VERSION,
        "preset_schema_version": PRESET_SCHEMA_VERSION,
    }


def _project_identity(base: Path | None, data: dict) -> dict:
    """工程身份：优先 project.json 的 project_id/revision，其次 manifest 字段。"""
    pid = ""
    rev = data.get("revision", data.get("source_revision", 0))
    if base is not None:
        meta = base / "project.json"
        if meta.is_file():
            try:
                info = json.loads(meta.read_text(encoding="utf-8-sig"))
                if isinstance(info, dict):
                    pid = str(info.get("project_id") or "")
                    rev = info.get("revision", info.get("source_revision", rev))
            except (OSError, ValueError):
                pass
    pid = str(data.get("project_id") or pid or "")
    try:
        rev = int(rev or 0)
    except (TypeError, ValueError):
        rev = 0
    return {"project_id": pid, "artifact_id": str(data.get("artifact_id") or ""), "revision": rev}


def _safe_image_url(raw: str) -> bool:
    value = str(raw or "").strip()
    if not value or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value):
        return False
    low = value.lower()
    if low.startswith(("https://", "http://")):
        return True
    if low.startswith("data:image/"):
        return bool(re.match(r"^data:image/(?:png|jpe?g|gif|webp|avif|bmp);base64,", value, re.I))
    if value.startswith(("/project/", "/demo/", "/static/")):
        return ".." not in value
    return False


def load_manifest(layers_arg: str | None) -> dict:
    data, base, source = _load_raw(layers_arg)
    manifest = _normalize(data, base, source)
    print(f"[viewer] loaded {len(manifest['layers'])} layers from {manifest['source']}"
          f"{' · ' + manifest['projectDir'] if manifest['projectDir'] else ''}", flush=True)
    for note in manifest["notes"]:
        print(f"[viewer] note: {note}", file=sys.stderr, flush=True)
    return manifest


# ──────────────────────────────────────────────────────────────────────────────
# HTTP handler
# ──────────────────────────────────────────────────────────────────────────────
_MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".avif": "image/avif",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}


def _secure_path(root: Path, rel: str) -> Path | None:
    try:
        rel = urllib.parse.unquote(rel).replace("\\", "/")
        p = (root / rel.lstrip("/")).resolve()
        p.relative_to(root.resolve())
        return p if p.is_file() else None
    except (ValueError, OSError):
        return None


class Handler(BaseHTTPRequestHandler):
    server_version = f"MaterialViewer/{VERSION}"
    protocol_version = "HTTP/1.1"

    # quiet, but keep real failures visible
    def log_message(self, fmt, *args):  # noqa: A003
        if args and str(args[0]).startswith(("4", "5")):
            sys.stderr.write("[viewer] %s - %s\n" % (self.address_string(), fmt % args))

    def _headers(self, status=200, ctype="text/plain; charset=utf-8",
                 length=0, cache="no-cache", extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()

    def _send_bytes(self, data: bytes, ctype: str, status=200, cache="no-cache"):
        self._headers(status, ctype, len(data), cache)
        if self.command != "HEAD":
            self.wfile.write(data)

    def _send_json(self, obj, status=200):
        payload = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
        self._send_bytes(payload, "application/json; charset=utf-8", status)

    def _send_file(self, path: Path, cache="no-cache"):
        try:
            data = path.read_bytes()
        except OSError:
            self._send_json({"ok": False, "error": "read failed"}, 500)
            return
        ctype = _MIME.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] \
            or "application/octet-stream"
        self._send_bytes(data, ctype, 200, cache)

    def _not_found(self, path: str):
        if path.endswith((".map", ".ico")):
            self._headers(204, "text/plain", 0)
            return
        self._send_json({"ok": False, "error": "not found", "path": path}, 404)

    def _manifest_for_query(self, query: str):
        """支持 set_source 显式身份与 image_url 的 manifest（D3 嵌入协议）。"""
        qs = urllib.parse.parse_qs(query)
        first = lambda key: (qs.get(key) or [""])[0].strip()  # noqa: E731
        out = json.loads(json.dumps(MANIFEST))
        carrier = first("carrier")
        if carrier:
            carrier = CARRIER_ALIASES.get(carrier, carrier)
            if carrier not in CARRIER_IDS:
                self._send_json({"ok": False, "error": "unknown carrier", "carrier": carrier}, 400)
                return None
            out["carrier"] = carrier
        identity = dict(out.get("identity") or {})
        if first("project_id"):
            identity["project_id"] = first("project_id")
        if first("artifact_id"):
            identity["artifact_id"] = first("artifact_id")
        if first("revision") != "":
            try:
                identity["revision"] = int(first("revision"))
            except ValueError:
                self._send_json({"ok": False, "error": "bad revision"}, 400)
                return None
        out["identity"] = identity
        out["project_id"] = identity.get("project_id", "")
        out["revision"] = identity.get("revision", 0)
        image_url = first("image_url") or first("image")
        if image_url:
            if not _safe_image_url(image_url):
                self._send_json({"ok": False, "error": "invalid image_url"}, 400)
                return None
            title = first("title") or "Material Source"
            name = os.path.basename(urllib.parse.urlsplit(image_url).path) or "source"
            out["layers"] = [{
                "id": "source-image", "index": 0,
                "name": os.path.splitext(name)[0].replace("-", " ").replace("_", " ").title() or "Source",
                "nameZh": "", "url": image_url, "thumb": image_url,
                "z": 1.0, "material": "natural", "opacity": 1.0, "strength": 0.7,
                "metalness": 0.5, "scale": 1.0, "relief": 0.3, "visible": True,
                "metal": "champagne", "processOptions": {}, "mask": None, "size": None,
            }]
            out["source"] = "source"
            out["source_image"] = image_url
            out["title"] = title
            out["size"] = None
            out["aspect"] = None
            out["faces"] = {}
        elif first("title"):
            out["title"] = first("title")
        out["preset_schema_version"] = PRESET_SCHEMA_VERSION
        out["ok"] = True
        return out

    def do_HEAD(self):  # noqa: N802
        self.do_GET(head_only=True)

    def do_GET(self, head_only=False):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        try:
            if path in ("/", "/index.html"):
                self._send_file(HERE / "index.html")
                return
            if path == "/favicon.ico":
                self._headers(204, "text/plain", 0)
                return
            if path == "/api/manifest":
                obj = self._manifest_for_query(parsed.query)
                if obj is None:
                    return
                self._send_json(obj)
                return
            if path == "/api/health":
                self._send_json({"ok": True, "version": VERSION,
                                 "layers": len(MANIFEST.get("layers", [])),
                                 "preset_schema_version": PRESET_SCHEMA_VERSION,
                                 "identity": MANIFEST.get("identity", {})})
                return
            if path.startswith("/static/"):
                p = _secure_path(HERE, path[len("/static/"):])
                if p is None:
                    return self._not_found(path)
                self._send_file(p)
                return
            if path.startswith("/vendor/three/"):
                p = _secure_path(VENDOR, path[len("/vendor/three/"):])
                if p is None:
                    return self._not_found(path)
                self._send_file(p, cache="public, max-age=3600")
                return
            if path.startswith("/demo/"):
                p = _secure_path(DEMO, path[len("/demo/"):])
                if p is None:
                    return self._not_found(path)
                self._send_file(p)
                return
            if path.startswith("/project/"):
                if PROJECT_DIR is None:
                    return self._not_found(path)
                p = _secure_path(PROJECT_DIR, path[len("/project/"):])
                if p is None:
                    return self._not_found(path)
                self._send_file(p)
                return
            if path.startswith("/presets/"):
                p = _secure_path(PRESETS, path[len("/presets/"):])
                if p is None:
                    return self._not_found(path)
                self._send_file(p)
                return
            self._not_found(path)
        except BrokenPipeError:
            pass
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            try:
                self._send_json({"ok": False, "error": "internal error"}, 500)
            except Exception:  # noqa: BLE001
                pass

    def do_POST(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path != "/api/save-preset":
            self._send_json({"ok": False, "error": "not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY:
                self._send_json({"ok": False, "error": "invalid body size"}, 413)
                return
            raw = self.rfile.read(length)
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("preset must be a JSON object")
            carrier = CARRIER_ALIASES.get(str(payload.get("carrier") or ""), str(payload.get("carrier") or ""))
            if carrier not in CARRIER_IDS:
                raise ValueError(f"unknown carrier: {payload.get('carrier')}")
            payload["carrier"] = carrier
            identity = MANIFEST.get("identity") or {}
            schema_version = str(payload.get("preset_schema_version") or PRESET_SCHEMA_VERSION)
            bindings = {
                "project_id": str(payload.get("project_id") or identity.get("project_id") or ""),
                "artifact_id": str(payload.get("artifact_id") or identity.get("artifact_id") or ""),
                "revision": payload.get("revision", identity.get("revision", 0)),
                "carrier": carrier,
                "preset_schema_version": schema_version,
            }
            payload["project_id"] = bindings["project_id"]
            payload["artifact_id"] = bindings["artifact_id"]
            payload["revision"] = bindings["revision"]
            payload["preset_schema_version"] = schema_version
            payload["bindings"] = bindings

            PRESETS.mkdir(parents=True, exist_ok=True)
            stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            base = str(payload.get("name") or payload.get("title") or "preset")
            slug = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", base, flags=re.UNICODE).strip("-")[:48]
            slug = slug or "preset"
            filename = f"preset-{stamp}-{slug}.json"
            target = PRESETS / filename
            n = 2
            while target.exists():
                filename = f"preset-{stamp}-{slug}-{n}.json"
                target = PRESETS / filename
                n += 1
            payload["_savedAt"] = _dt.datetime.now().astimezone().isoformat(timespec="seconds")
            payload["_source"] = MANIFEST.get("source")
            payload["_viewerVersion"] = VERSION
            target.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                              encoding="utf-8")
            rel = target.relative_to(HERE).as_posix()
            print(f"[viewer] preset saved: {target}", flush=True)
            self._send_json({"ok": True, "path": str(target),
                             "rel": rel, "url": "/static/" + rel,
                             "bytes": target.stat().st_size,
                             "bindings": bindings})
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json({"ok": False, "error": str(exc)}, 400)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            self._send_json({"ok": False, "error": "internal error"}, 500)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> int:
    global MANIFEST, LOAD_NOTES
    ap = argparse.ArgumentParser(
        description="Artboard V2.2.7 · 3D layered material viewer (offline)")
    ap.add_argument("--port", type=int, default=0,
                    help="listen port; 0 = auto-select a free port (default: 0)")
    ap.add_argument("--layers", default=None,
                    help="external project directory or layers.json")
    ap.add_argument("--open", dest="open_browser", action="store_true", default=False,
                    help="open the system browser after start")
    ap.add_argument("--no-open", dest="open_browser", action="store_false",
                    help="do not open a browser (default)")
    ap.add_argument("--host", default="127.0.0.1", help="bind address (default: 127.0.0.1)")
    args = ap.parse_args()

    try:
        MANIFEST = load_manifest(args.layers)
    except Exception as exc:  # noqa: BLE001
        print(f"[viewer] cannot load layers: {exc}", file=sys.stderr)
        return 2

    server = None
    port = max(0, int(args.port))
    try:
        server = Server((args.host, port), Handler)
    except OSError as exc:
        if port == 0:
            print(f"[viewer] cannot bind: {exc}", file=sys.stderr)
            return 1
        print(f"[viewer] port {port} unavailable ({exc}); choosing a free port…",
              file=sys.stderr, flush=True)
        server = Server((args.host, 0), Handler)

    host, real_port = server.server_address[:2]
    url = f"http://{host}:{real_port}/"
    print(f"[viewer] Artboard Material Viewer {VERSION}", flush=True)
    print(f"[viewer] source: {MANIFEST.get('source')} · "
          f"{len(MANIFEST.get('layers', []))} layers", flush=True)
    print(f"[viewer] serving: {url}", flush=True)
    if args.open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\n[viewer] stopped", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
