#!/usr/bin/env python3
"""Artboard Studio V2.3.2 —— 剪枝扫描、稳定项目身份、成品注册、封面选择与缩略图缓存。

遵循 `artifact_identity_v1.md`：
  - 扫描使用 os.walk(topdown=True, followlinks=False)，进入目录前剪枝隐藏目录、
    IGNORE_DIR_NAMES、Windows Directory Junction / Symlink / 循环链接；
  - 单文件/单目录错误只记入 warnings / errors，绝不拖垮整个 /api/projects；
  - 旧工程不写回原目录，project_id / canonical_path / fingerprint 持久化在 Studio 本地索引；
  - 成品字段与契约第 2 节对齐；封面按 用户指定 > approved hero > 可信导出 > 旧工程候选 > none；
  - 缩略图按 (mtime_ns, size_bytes) 指纹缓存到 Studio 本地缓存目录。
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

PRODUCT_VERSION = "2.3.2"
API_PROTOCOL = "studio-v2"
TRAY_PROTOCOL = "tray-v2"

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}
ENG_EXTS = {".html", ".htm", ".json", ".svg", ".css", ".js", ".py", ".md"}
ASSET_DIR_NAMES = {
    "assets", "asset", "img", "imgs", "images", "image", "素材", "raw", "refs",
    "ref", "work", "tmp", "temp", "cutout", "cutouts",
}
FINAL_DIR_NAMES = {
    "export", "exports", "output", "outputs", "final", "finals", "dist",
    "deliverables", "成品",
}
IGNORE_DIR_NAMES = {
    ".git", ".artboard_checkpoints", "node_modules", "__pycache__", ".venv",
    "venv", ".pytest_cache", ".mypy_cache", ".cache",
}

PROJECT_ID_RE = re.compile(r"^proj_[0-9a-f]{12}$")
ARTIFACT_ID_RE = re.compile(r"^art_[0-9a-f]{12}$")
COVER_EXCLUDE_RE = re.compile(
    r"(raw|ref|asset|mask|cutout|bg_|thumb|_sheet|contact|debug|e2e_|frame_|\.unverified)",
    re.IGNORECASE,
)

ROLES = ("final", "preview", "unverified", "asset", "video", "article", "engineering")
PURPOSES = ("hero", "derived", "cover", "article", "video", "board_contact", "unknown")
VERIFICATION_STATUSES = (
    "approved", "quality_pass", "rendered", "unverified", "rejected",
    "awaiting_asset", "legacy_unverified",
)
TRUSTED_STATUSES = ("approved", "quality_pass")
FORMATS = ("PNG", "JPG", "GIF", "MP4", "SVG", "AI", "PDF", "EPS", "PPTX", "HTML", "OTHER")

_EXT_FORMAT = {
    ".png": "PNG", ".jpg": "JPG", ".jpeg": "JPG", ".gif": "GIF", ".mp4": "MP4",
    ".svg": "SVG", ".ai": "AI", ".pdf": "PDF", ".eps": "EPS", ".pptx": "PPTX",
    ".html": "HTML", ".htm": "HTML",
}

ENV_INDEX = "ARTBOARD_STUDIO_INDEX"
ENV_THUMB_CACHE = "ARTBOARD_STUDIO_THUMB_CACHE"
ENV_TRUSTED_ROOTS = "ARTBOARD_STUDIO_TRUSTED_ROOTS"
ENV_BUILD_ID = "ARTBOARD_BUILD_ID"
ENV_DATA_DIR = "ARTBOARD_STUDIO_DATA"

_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


# ── 基础路径 / 链接工具 ─────────────────────────────────────────────
def norm_case(path: str | Path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def canonical_project_path(path: str | Path) -> str:
    """规范化工程路径（不跟随工程内部联接，仅解析工程目录自身）。"""
    try:
        return os.path.normcase(os.path.realpath(os.path.abspath(str(path))))
    except OSError:
        return norm_case(path)


def is_link_path(path: str | Path) -> bool:
    """判断 Windows Directory Junction / Symlink / 其他 reparse point。"""
    p = str(path)
    try:
        if os.path.islink(p):
            return True
    except OSError:
        pass
    isj = getattr(os.path, "isjunction", None)
    if isj is not None:
        try:
            if isj(p):
                return True
        except OSError:
            pass
    else:  # 旧 Python 回退：FILE_ATTRIBUTE_REPARSE_POINT
        try:
            st = os.lstat(p)
            if getattr(st, "st_file_attributes", 0) & _FILE_ATTRIBUTE_REPARSE_POINT:
                return True
        except OSError:
            pass
    return False


def derive_project_id(canonical_path: str) -> str:
    return "proj_" + hashlib.sha256(canonical_path.encode("utf-8")).hexdigest()[:12]


def derive_artifact_id(project_id: str, rel_path: str) -> str:
    norm = str(rel_path).replace("\\", "/").strip().lower()
    return "art_" + hashlib.sha256(f"{project_id}:{norm}".encode("utf-8")).hexdigest()[:12]


def is_valid_project_id(value: Any) -> bool:
    return isinstance(value, str) and bool(PROJECT_ID_RE.match(value))


def default_data_dir() -> Path:
    override = os.environ.get(ENV_DATA_DIR, "").strip()
    if override:
        return Path(override)
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        return Path(local) / "ArtboardStudio"
    return Path.home() / ".artboard"


def default_index_path() -> Path:
    override = os.environ.get(ENV_INDEX, "").strip()
    if override:
        return Path(override)
    return default_data_dir() / "index.json"


def default_thumb_cache_dir() -> Path:
    override = os.environ.get(ENV_THUMB_CACHE, "").strip()
    if override:
        return Path(override)
    return default_data_dir() / "thumbs"


def _is_under_path(target: str | Path, base: str | Path) -> bool:
    try:
        t = os.path.normcase(os.path.abspath(str(target)))
        b = os.path.normcase(os.path.abspath(str(base)))
        return os.path.commonpath([t, b]) == b
    except (ValueError, OSError):
        return False


# ── 受信只读资源根白名单（字体 / vendor 脚本） ─────────────────────
def trusted_asset_roots() -> list[Path]:
    roots: list[Path] = []

    def add(p: str | Path) -> None:
        try:
            rp = Path(p).resolve()
        except OSError:
            rp = Path(p)
        if rp not in roots and rp.is_dir():
            roots.append(rp)

    repo = Path(__file__).resolve().parents[2]
    for p in (repo / "fonts", repo / "vendor", repo / "assets" / "vendor"):
        add(p)
    home = Path.home()
    for skill in (".cc-switch", ".claude", ".workbuddy"):
        base = home / skill / "skills" / "artboard"
        add(base / "fonts")
        add(base / "assets" / "vendor")
    add(home / ".artboard" / "fonts")
    add(home / ".artboard" / "vendor")
    env_roots = os.environ.get(ENV_TRUSTED_ROOTS, "")
    for raw in env_roots.split(os.pathsep):
        raw = raw.strip()
        if not raw:
            continue
        add(raw)
        add(Path(raw) / "fonts")
        add(Path(raw) / "assets" / "vendor")
    return roots


def normalize_rel(rel: str | None) -> str | None:
    """URL 相对路径解码与穿越校验；含 .. / 绝对路径 / 盘符 / 空字节返回 None。"""
    if rel is None:
        return None
    try:
        text = urllib.parse.unquote(str(rel))
    except Exception:
        return None
    if "\x00" in text:
        return None
    text = text.replace("\\", "/")
    if text.startswith("/"):
        return None
    if len(text) >= 2 and text[1] == ":":
        return None
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if not parts:
        return None
    if any(p == ".." for p in parts):
        return None
    if any(":" in p for p in parts):
        return None
    return "/".join(parts)


def safe_under(base: Path, rel: str) -> Path | None:
    """解析 base 下相对路径；允许 base 本身或受信只读字体/vendor 根（联接白名单）。"""
    norm = normalize_rel(rel)
    if norm is None:
        return None
    try:
        base_real = Path(base).resolve()
        target = base_real.joinpath(*norm.split("/")).resolve()
    except Exception:
        return None
    allowed = [base_real] + trusted_asset_roots()
    for root in allowed:
        if target == root or root in target.parents:
            return target
    return None


def resolve_project_rel(root: Path, rel: str) -> tuple[Path | None, str]:
    """严格限制在工程根内的文件解析（用于 /api/thumb 等）。"""
    norm = normalize_rel(rel)
    if norm is None:
        return None, "PATH_NOT_ALLOWED"
    try:
        root_real = os.path.realpath(str(root))
        target = Path(os.path.realpath(os.path.join(root_real, *norm.split("/"))))
    except Exception:
        return None, "PATH_NOT_ALLOWED"
    if not _is_under_path(target, root_real) or norm_case(target) == norm_case(root_real):
        return None, "PATH_NOT_ALLOWED"
    if not target.is_file():
        return None, "FILE_NOT_FOUND"
    return target, ""


def read_project_meta(proj_dir: Path) -> dict[str, Any]:
    """只读解析 project.json；损坏或缺失返回 {}。"""
    pj_path = proj_dir / "project.json"
    if not pj_path.is_file():
        return {}
    try:
        raw = pj_path.read_text(encoding="utf-8-sig")
        data = json.loads(raw)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def compute_dir_fingerprint(proj_dir: Path) -> str:
    """基于目录结构与非联接常规文件（相对路径 + 大小）的稳定指纹。"""
    proj_dir = Path(proj_dir)
    dirs: list[str] = []
    files: list[list[Any]] = []

    def _ignore(_err: OSError) -> None:
        return None

    try:
        for current, dirnames, filenames in os.walk(
            proj_dir, topdown=True, followlinks=False, onerror=_ignore
        ):
            kept: list[str] = []
            for d in sorted(dirnames):
                full = os.path.join(current, d)
                low = d.lower()
                if low in IGNORE_DIR_NAMES or d.startswith(".") or is_link_path(full):
                    continue
                kept.append(d)
            dirnames[:] = kept
            rel_cur = os.path.relpath(current, proj_dir).replace("\\", "/")
            prefix = "" if rel_cur in (".", "") else rel_cur + "/"
            for d in kept:
                dirs.append(prefix + d)
            for fn in sorted(filenames):
                full = os.path.join(current, fn)
                if is_link_path(full):
                    continue
                try:
                    st = os.stat(full)
                except OSError:
                    continue
                files.append([prefix + fn, int(st.st_size)])
    except OSError:
        pass
    payload = json.dumps({"dirs": sorted(dirs), "files": files}, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class StudioIndex:
    """Studio 本地项目索引（默认用户数据目录，支持 --index-path / 环境变量覆盖）。"""

    SCHEMA_VERSION = 1

    def __init__(self, path: str | Path | None = None, read_only: bool = False) -> None:
        self.path = Path(path) if path else default_index_path()
        self.read_only = bool(read_only)
        self._lock = threading.RLock()
        self._data = self._load()

    def _load(self) -> dict[str, Any]:
        try:
            if self.path.is_file():
                raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
                if isinstance(raw, dict) and isinstance(raw.get("projects"), dict):
                    raw.setdefault("version", self.SCHEMA_VERSION)
                    return raw
        except Exception:
            pass
        return {"version": self.SCHEMA_VERSION, "projects": {}}

    def _save(self) -> None:
        if self.read_only:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(f"{self.path.name}.{os.getpid()}.{time.time_ns()}.tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, self.path)
        except Exception:
            pass

    def entries(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return dict(self._data.get("projects") or {})

    def get(self, project_id: str) -> dict[str, Any] | None:
        with self._lock:
            ent = (self._data.get("projects") or {}).get(project_id)
            return dict(ent) if isinstance(ent, dict) else None

    def find_by_canonical(self, canonical_path: str) -> tuple[str, dict[str, Any]] | None:
        with self._lock:
            for pid, ent in (self._data.get("projects") or {}).items():
                if isinstance(ent, dict) and ent.get("canonical_path") == canonical_path:
                    return pid, dict(ent)
        return None

    def user_cover_rel(self, project_id: str) -> str:
        ent = self.get(project_id) or {}
        value = ent.get("user_cover_rel_path")
        return value if isinstance(value, str) else ""

    def set_user_cover(self, project_id: str, rel_path: str) -> None:
        with self._lock:
            projects = self._data.setdefault("projects", {})
            ent = projects.get(project_id)
            if not isinstance(ent, dict):
                ent = {"project_id": project_id, "canonical_path": "", "dir_name": "", "fingerprint": ""}
                projects[project_id] = ent
            rel = str(rel_path or "").replace("\\", "/").lstrip("/")
            if rel:
                ent["user_cover_rel_path"] = rel
            else:
                ent.pop("user_cover_rel_path", None)
            self._save()

    def resolve_identity(
        self, proj_dir: Path, fingerprint: str, declared_id: str | None
    ) -> tuple[str, str, bool]:
        """返回 (project_id, identity_source, changed)。旧工程绝不写回原目录。"""
        canonical = canonical_project_path(proj_dir)
        dir_name = proj_dir.name
        with self._lock:
            projects = self._data.setdefault("projects", {})
            existing = self.find_by_canonical(canonical)
            existing_id = existing[0] if existing else None
            changed = False

            if is_valid_project_id(declared_id):
                pid = str(declared_id)
                old = projects.get(pid)
                new_entry = {
                    "project_id": pid,
                    "canonical_path": canonical,
                    "dir_name": dir_name,
                    "fingerprint": fingerprint,
                    "identity_source": "project_json",
                }
                if isinstance(old, dict) and old.get("user_cover_rel_path"):
                    new_entry["user_cover_rel_path"] = old["user_cover_rel_path"]
                if not isinstance(old, dict) or any(old.get(k) != v for k, v in new_entry.items()):
                    projects[pid] = new_entry
                    changed = True
                if existing_id and existing_id != pid:
                    stale = projects.get(existing_id)
                    if isinstance(stale, dict) and stale.get("canonical_path") == canonical:
                        del projects[existing_id]
                        changed = True
                if changed:
                    self._save()
                return pid, "project_json", changed

            if existing_id and isinstance(existing[1], dict):
                ent = projects[existing_id]
                if isinstance(ent, dict):
                    dirty = False
                    for key, val in (("dir_name", dir_name), ("fingerprint", fingerprint)):
                        if ent.get(key) != val:
                            ent[key] = val
                            dirty = True
                    if dirty:
                        self._save()
                return existing_id, "index", False

            # 移动重连：旧路径已不存在且指纹一致时沿用原身份
            for pid, ent in list(projects.items()):
                if not isinstance(ent, dict) or not is_valid_project_id(pid):
                    continue
                old_path = ent.get("canonical_path") or ""
                if (
                    old_path
                    and not os.path.exists(old_path)
                    and ent.get("fingerprint")
                    and ent.get("fingerprint") == fingerprint
                ):
                    ent["moved_from"] = old_path
                    ent["canonical_path"] = canonical
                    ent["dir_name"] = dir_name
                    ent["identity_source"] = "relocated"
                    self._save()
                    return pid, "relocated", True

            pid = derive_project_id(canonical)
            projects[pid] = {
                "project_id": pid,
                "canonical_path": canonical,
                "dir_name": dir_name,
                "fingerprint": fingerprint,
                "identity_source": "derived_path",
            }
            self._save()
            return pid, "derived_path", True


def lookup_project_id_for_dir(proj_dir: Path, index: StudioIndex | None = None) -> str:
    """不落盘的 project_id 快速查询（用于 /api/info 等）。"""
    pj = read_project_meta(proj_dir)
    declared = pj.get("project_id")
    if is_valid_project_id(declared):
        return str(declared)
    canonical = canonical_project_path(proj_dir)
    if index is not None:
        found = index.find_by_canonical(canonical)
        if found:
            return found[0]
    return derive_project_id(canonical)


# ── 图片头解析 / 成品登记 / 封面选择 ───────────────────────────────
def format_of(path: str | Path) -> str:
    return _EXT_FORMAT.get(Path(str(path)).suffix.lower(), "OTHER")


def image_dimensions(path: Path) -> tuple[int, int] | None:
    """只读文件头解析 PNG/JPEG/GIF/SVG 尺寸；失败返回 None。"""
    try:
        ext = path.suffix.lower()
        if ext == ".svg":
            text = path.read_text(encoding="utf-8", errors="ignore")[:6000]
            m = re.search(r"viewBox\s*=\s*['\"]\s*[-\d.]+\s+[-\d.]+\s+([\d.]+)\s+([\d.]+)", text, re.I)
            if m:
                return int(float(m.group(1))), int(float(m.group(2)))
            mw = re.search(r"\bwidth\s*=\s*['\"]\s*([\d.]+)", text, re.I)
            mh = re.search(r"\bheight\s*=\s*['\"]\s*([\d.]+)", text, re.I)
            if mw and mh:
                return int(float(mw.group(1))), int(float(mh.group(1)))
            return None
        with open(path, "rb") as f:
            data = f.read(65536)
        if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
            w = int.from_bytes(data[16:20], "big")
            h = int.from_bytes(data[20:24], "big")
            return w, h
        if len(data) >= 10 and data[:6] in (b"GIF87a", b"GIF89a"):
            return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
        if len(data) >= 4 and data[:2] == b"\xff\xd8":
            i = 2
            n = len(data)
            while i + 9 < n:
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                seg_len = int.from_bytes(data[i + 2:i + 4], "big")
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h = int.from_bytes(data[i + 5:i + 7], "big")
                    w = int.from_bytes(data[i + 7:i + 9], "big")
                    return w, h
                if seg_len < 2:
                    break
                i += 2 + seg_len
        if len(data) >= 30 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            chunk = data[12:16]
            if chunk == b"VP8X":
                w = 1 + int.from_bytes(data[24:27], "little")
                h = 1 + int.from_bytes(data[27:30], "little")
                return w, h
            if chunk == b"VP8 " and len(data) >= 30:
                w = int.from_bytes(data[26:28], "little") & 0x3FFF
                h = int.from_bytes(data[28:30], "little") & 0x3FFF
                if w and h:
                    return w, h
            if chunk == b"VP8L" and len(data) >= 25:
                b = int.from_bytes(data[21:25], "little")
                w = (b & 0x3FFF) + 1
                h = ((b >> 14) & 0x3FFF) + 1
                return w, h
    except Exception:
        return None
    return None


def _artifact_meta_map(pj: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """解析 project.json 中的成品元信息（dict 或 list，键为 rel_path 或文件名）。"""
    out: dict[str, dict[str, Any]] = {}
    raw = pj.get("artifacts") if isinstance(pj, dict) else None
    if isinstance(raw, dict):
        for key, val in raw.items():
            if isinstance(val, dict):
                out[str(key).replace("\\", "/").lstrip("./")] = val
    elif isinstance(raw, list):
        for val in raw:
            if isinstance(val, dict) and val.get("rel_path"):
                out[str(val["rel_path"]).replace("\\", "/").lstrip("./")] = val
    return out


def _meta_for_rel(meta_map: dict[str, dict[str, Any]], rel_path: str) -> dict[str, Any]:
    if rel_path in meta_map:
        return meta_map[rel_path]
    name = rel_path.rsplit("/", 1)[-1]
    if name in meta_map:
        return meta_map[name]
    return {}


def _infer_purpose(rel_path: str, role: str) -> str:
    if role == "video":
        return "video"
    low = rel_path.lower()
    stem = low.rsplit("/", 1)[-1]
    if re.search(r"(^|[_\-.])(sheet|contact|contact[-_]?sheet)([_\-.]|$)|联系表", stem):
        return "board_contact"
    if "cover" in stem or "封面" in stem:
        return "cover"
    if "hero" in stem or "kv" in re.split(r"[^a-z0-9]+", stem) or "主视觉" in stem:
        return "hero"
    if role == "asset":
        return "unknown"
    return "unknown"


def build_artifacts(
    project_id: str,
    proj_dir: Path,
    finals: list[dict[str, Any]],
    assets: list[dict[str, Any]],
    videos: list[dict[str, Any]],
    pj: dict[str, Any],
) -> list[dict[str, Any]]:
    """按契约第 2 节登记成品字段（不含工程 html/json 流水）。"""
    meta_map = _artifact_meta_map(pj)
    entry_html = "src/index.html" if (proj_dir / "src" / "index.html").is_file() else ""
    rev = int(pj.get("revision") or 0) if isinstance(pj, dict) else 0
    artifacts: list[dict[str, Any]] = []

    def add(entry: dict[str, Any], role_default: str) -> None:
        rel = str(entry.get("rel_path") or "")
        meta = _meta_for_rel(meta_map, rel)
        fmt = format_of(rel)
        width = height = None
        if fmt in ("PNG", "JPG", "GIF", "SVG") or entry.get("ext") in ("webp",):
            dims = image_dimensions(proj_dir.joinpath(*rel.split("/")))
            if dims:
                width, height = dims
        verification = meta.get("verification_status")
        if verification not in VERIFICATION_STATUSES:
            if ".unverified" in rel.lower():
                verification = "unverified"
            else:
                verification = "legacy_unverified"
        role = meta.get("role") if meta.get("role") in ROLES else role_default
        if verification in ("unverified", "rejected") and role_default == "final":
            role = "unverified"
        purpose = meta.get("purpose") if meta.get("purpose") in PURPOSES else _infer_purpose(rel, role_default)
        artifacts.append({
            "artifact_id": str(meta.get("artifact_id") or derive_artifact_id(project_id, rel)),
            "project_id": project_id,
            "name": entry.get("name") or rel.rsplit("/", 1)[-1],
            "rel_path": rel,
            "role": role,
            "purpose": purpose,
            "entry_html": str(meta.get("entry_html") or entry_html),
            "source_revision": int(meta.get("source_revision", rev) if meta.get("source_revision") is not None else rev),
            "render_revision": int(meta.get("render_revision", rev) if meta.get("render_revision") is not None else rev),
            "format": fmt,
            "width": width,
            "height": height,
            "size_bytes": int(entry.get("size_bytes") or 0),
            "mtime": int(entry.get("mtime") or 0),
            "sha256": str(meta.get("sha256") or ""),
            "verification_status": verification,
            "media_id": str(meta.get("media_id") or ""),
        })

    for item in finals:
        add(item, "final")
    for item in assets:
        add(item, "asset")
    for item in videos:
        add(item, "video")
    return artifacts


def _is_cover_image(entry: dict[str, Any]) -> bool:
    return str(entry.get("ext") or "").lower() in ("png", "jpg", "jpeg", "webp", "gif", "svg")


def select_cover(
    finals: list[dict[str, Any]],
    assets: list[dict[str, Any]],
    artifacts: list[dict[str, Any]],
    user_cover_rel: str = "",
) -> dict[str, Any]:
    """封面优先级：用户指定 > approved hero > 可信导出 > 旧工程候选 > none。"""
    all_entries = {e["rel_path"]: e for e in [*finals, *assets] if _is_cover_image(e)}
    art_by_rel = {a["rel_path"]: a for a in artifacts if a.get("format") in ("PNG", "JPG", "GIF", "SVG") or a.get("rel_path", "").lower().endswith(".webp")}

    def result(entry: dict[str, Any] | None, status: str) -> dict[str, Any]:
        if entry is None:
            return {"cover": None, "cover_status": "none", "cover_artifact_id": "", "cover_reason": ""}
        art = art_by_rel.get(entry["rel_path"])
        return {
            "cover": entry,
            "cover_status": status,
            "cover_artifact_id": art["artifact_id"] if art else "",
            "cover_reason": entry["rel_path"],
        }

    # 1. 用户显式指定
    if user_cover_rel:
        norm = str(user_cover_rel).replace("\\", "/").lstrip("/")
        if norm in all_entries:
            return result(all_entries[norm], "user_selected")

    def _sort_key(art: dict[str, Any]) -> tuple[Any, ...]:
        entry = all_entries.get(art["rel_path"], {})
        status_rank = 0 if art.get("verification_status") == "approved" else 1
        purpose_rank = 0 if art.get("purpose") == "hero" else 1
        return (status_rank, purpose_rank, -int(entry.get("mtime") or art.get("mtime") or 0), art["rel_path"])

    # 2. approved + hero
    approved_hero = [
        a for a in artifacts
        if a["rel_path"] in all_entries
        and a.get("verification_status") == "approved"
        and a.get("purpose") == "hero"
    ]
    if approved_hero:
        approved_hero.sort(key=_sort_key)
        return result(all_entries[approved_hero[0]["rel_path"]], "approved_hero")

    # 3. 可信导出 (approved / quality_pass)
    trusted = [
        a for a in artifacts
        if a["rel_path"] in all_entries
        and a.get("verification_status") in TRUSTED_STATUSES
    ]
    if trusted:
        trusted.sort(key=_sort_key)
        return result(all_entries[trusted[0]["rel_path"]], "trusted_export")

    # 4. 旧工程候选（排除 raw/ref/asset/mask/cutout/bg_/thumb/_sheet/contact/debug/e2e_/frame_/.unverified）
    legacy = [e for e in finals if _is_cover_image(e) and not COVER_EXCLUDE_RE.search(e["rel_path"])]
    if legacy:
        legacy.sort(key=lambda e: (-int(e.get("mtime") or 0), e["rel_path"]))
        return result(legacy[0], "legacy_unverified")

    return result(None, "none")


# ── 单工程剪枝扫描 ─────────────────────────────────────────────────
def classify_project_dir(
    proj_dir: Path,
    mount_prefix: str,
    base_for_mount: Path,
    scope: str,
    *,
    project_id: str = "",
    user_cover_rel: str = "",
    fingerprint: str = "",
    identity_source: str = "",
    pj_meta: dict[str, Any] | None = None,
    errors_out: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """剪枝遍历单工程目录；绝不调用 rglob，绝不对内部路径 resolve().relative_to()。"""
    proj_dir = Path(os.path.abspath(str(proj_dir)))
    base_for_mount = Path(os.path.abspath(str(base_for_mount)))
    if not proj_dir.is_dir():
        return None
    if proj_dir.name.lower() in IGNORE_DIR_NAMES or proj_dir.name.startswith("."):
        return None
    if proj_dir.name in ASSET_DIR_NAMES:
        return None

    warnings: list[dict[str, Any]] = []
    errors_local: list[dict[str, Any]] = []
    errors_sink = errors_out if errors_out is not None else errors_local

    def warn(code: str, message: str) -> None:
        warnings.append({"scope": scope, "dir_name": proj_dir.name, "code": code, "message": message})

    def add_error(message: str) -> None:
        errors_sink.append({
            "scope": scope, "dir_name": proj_dir.name,
            "code": "SCAN_DIR_ERROR", "message": message,
        })

    finals: list[dict[str, Any]] = []
    assets: list[dict[str, Any]] = []
    engineering: list[dict[str, Any]] = []
    videos: list[dict[str, Any]] = []
    html_files = discover_editable_htmls(proj_dir)
    has_index_html = len(html_files) > 0
    has_layers_json = (proj_dir / "layers.json").is_file()
    has_gzh_html = False
    try:
        latest_mtime = int(proj_dir.stat().st_mtime)
    except OSError:
        latest_mtime = 0
    proj_canonical = canonical_project_path(proj_dir)
    visited_real: set[str] = {proj_canonical}

    def make_entry(rel_posix: str, st: os.stat_result, role: str) -> dict[str, Any]:
        nonlocal latest_mtime
        mt = int(st.st_mtime)
        if mt > latest_mtime:
            latest_mtime = mt
        try:
            rel_to_mount = os.path.relpath(os.path.join(str(proj_dir), *rel_posix.split("/")), str(base_for_mount)).replace("\\", "/")
        except ValueError:
            rel_to_mount = f"{proj_dir.name}/{rel_posix}"
        if rel_to_mount.startswith("./"):
            rel_to_mount = rel_to_mount[2:]
        name = rel_posix.rsplit("/", 1)[-1]
        return {
            "id": f"{scope}:{rel_to_mount}",
            "name": name,
            "rel_path": rel_posix,
            "abs_path": os.path.normpath(os.path.join(str(proj_dir), *rel_posix.split("/"))),
            "url": f"/{mount_prefix}/{urllib.parse.quote(rel_to_mount)}",
            "role": role,
            "size_bytes": int(st.st_size),
            "mtime": mt,
            "ext": Path(name).suffix.lower().lstrip("."),
        }

    def onerror(err: OSError) -> None:
        fn = getattr(err, "filename", None) or ""
        try:
            rel = os.path.relpath(str(fn), str(proj_dir)).replace("\\", "/") if fn else "."
        except ValueError:
            rel = str(fn)
        if isinstance(err, PermissionError):
            warn("PERMISSION_DENIED", f"无法读取目录/文件 {rel}: {err}")
        else:
            add_error(f"遍历目录失败 {rel}: {type(err).__name__}: {err}")

    try:
        walker = os.walk(proj_dir, topdown=True, followlinks=False, onerror=onerror)
        for current, dirnames, filenames in walker:
            kept: list[str] = []
            for d in sorted(dirnames):
                full = os.path.join(current, d)
                rel_dir = os.path.relpath(full, proj_dir).replace("\\", "/")
                low = d.lower()
                if low in IGNORE_DIR_NAMES or d.startswith("."):
                    continue
                if is_link_path(full):
                    try:
                        link_target = os.readlink(full)
                    except OSError:
                        link_target = ""
                    if not os.path.exists(full):
                        warn("BROKEN_LINK", f"跳过失效联接目录 {rel_dir} -> {link_target}")
                    else:
                        try:
                            rp = canonical_project_path(full)
                        except OSError:
                            rp = ""
                        if rp in visited_real:
                            warn("JUNCTION_SKIPPED", f"跳过循环联接目录 {rel_dir} -> {link_target}")
                        else:
                            warn("JUNCTION_SKIPPED", f"跳过外部联接目录 {rel_dir} -> {link_target}")
                    continue
                try:
                    rp = canonical_project_path(full)
                except OSError:
                    rp = ""
                if rp and rp in visited_real:
                    warn("JUNCTION_SKIPPED", f"跳过循环目录 {rel_dir}")
                    continue
                if rp:
                    visited_real.add(rp)
                kept.append(d)
            dirnames[:] = kept

            for fn in sorted(filenames):
                full = os.path.join(current, fn)
                rel_posix = os.path.relpath(full, proj_dir).replace("\\", "/")
                rel_parts = [part.lower() for part in rel_posix.split("/")]
                if any(part in IGNORE_DIR_NAMES or part.startswith(".") for part in rel_parts):
                    continue
                if is_link_path(full):
                    try:
                        link_target = os.readlink(full)
                    except OSError:
                        link_target = ""
                    if not os.path.exists(full):
                        warn("BROKEN_LINK", f"跳过失效联接文件 {rel_posix} -> {link_target}")
                    else:
                        warn("JUNCTION_SKIPPED", f"跳过联接文件 {rel_posix} -> {link_target}")
                    continue
                try:
                    st = os.stat(full)
                except PermissionError as exc:
                    warn("PERMISSION_DENIED", f"无法读取文件 {rel_posix}: {exc}")
                    continue
                except OSError as exc:
                    if not os.path.exists(full):
                        warn("BROKEN_LINK", f"文件已失效 {rel_posix}: {exc}")
                    else:
                        add_error(f"读取文件失败 {rel_posix}: {type(exc).__name__}: {exc}")
                    continue
                ext = os.path.splitext(fn)[1].lower()
                top_dir = rel_parts[0] if len(rel_parts) > 1 else ""
                try:
                    if ext in VIDEO_EXTS:
                        videos.append(make_entry(rel_posix, st, "video"))
                        continue
                    if ext in IMAGE_EXTS:
                        if top_dir in FINAL_DIR_NAMES:
                            finals.append(make_entry(rel_posix, st, "final"))
                        elif top_dir in ASSET_DIR_NAMES or any(d in ASSET_DIR_NAMES for d in rel_parts[:-1]):
                            assets.append(make_entry(rel_posix, st, "asset"))
                        elif len(rel_parts) == 1:
                            low = Path(fn).stem.lower()
                            if any(k in low for k in ("raw", "ref", "asset", "mask", "cutout", "bg_", "thumb")):
                                assets.append(make_entry(rel_posix, st, "asset"))
                            else:
                                finals.append(make_entry(rel_posix, st, "final"))
                        else:
                            assets.append(make_entry(rel_posix, st, "asset"))
                        continue
                    if ext in ENG_EXTS:
                        if ext in (".html", ".htm") and (
                            "gzh" in Path(fn).stem.lower()
                            or "article" in Path(fn).stem.lower()
                            or "wechat" in Path(fn).stem.lower()
                        ):
                            has_gzh_html = True
                        engineering.append(make_entry(rel_posix, st, "engineering"))
                except OSError as exc:
                    warn("PERMISSION_DENIED", f"无法处理文件 {rel_posix}: {exc}")
    except Exception as exc:  # noqa: BLE001 — 兜底：单项目失败仅记入 errors
        add_error(f"扫描异常: {type(exc).__name__}: {exc}")

    finals.sort(key=lambda x: (-x["mtime"], x["rel_path"]))
    assets.sort(key=lambda x: (-x["mtime"], x["rel_path"]))
    engineering.sort(key=lambda x: x["rel_path"])
    videos.sort(key=lambda x: (-x["mtime"], x["rel_path"]))

    if not finals and not assets and not engineering and not videos:
        return None

    pj = pj_meta if isinstance(pj_meta, dict) else read_project_meta(proj_dir)
    title = (pj.get("title") or pj.get("name") or proj_dir.name) if isinstance(pj, dict) else proj_dir.name
    pid = project_id or derive_project_id(canonical_project_path(proj_dir))
    artifacts = build_artifacts(pid, proj_dir, finals, assets, videos, pj)
    cover_info = select_cover(finals, assets, artifacts, user_cover_rel=user_cover_rel)

    return {
        "id": f"{scope}:{proj_dir.name}",
        "project_id": pid,
        "identity_source": identity_source,
        "name": title,
        "dir_name": proj_dir.name,
        "scope": scope,
        "root_path": os.path.realpath(str(proj_dir)),
        "canonical_path": canonical_project_path(proj_dir),
        "fingerprint": fingerprint or compute_dir_fingerprint(proj_dir),
        "cover": cover_info["cover"],
        "cover_status": cover_info["cover_status"],
        "cover_artifact_id": cover_info["cover_artifact_id"],
        "cover_reason": cover_info["cover_reason"],
        "final_count": len(finals),
        "asset_count": len(assets),
        "engineering_count": len(engineering),
        "video_count": len(videos),
        "has_index_html": has_index_html,
        "html_files": html_files,
        "has_layers_json": has_layers_json,
        "has_gzh_html": has_gzh_html or has_index_html,
        "mtime": latest_mtime,
        "finals": finals,
        "assets": assets,
        "engineering": engineering,
        "videos": videos,
        "artifacts": artifacts,
        "warnings": warnings,
    }


_HTML_SKIP_DIRS = {
    "node_modules", "dist", ".git", "__pycache__", "review", "exports",
    "output", "out", "backups", "_archive", "wechat", "gzh", ".artboard",
}


def discover_editable_htmls(proj_dir: Path, max_depth: int = 3) -> list[dict[str, Any]]:
    """Discover all editable HTML engineering files in a project (multi-file compatible)."""
    found: list[dict[str, Any]] = []
    if not proj_dir.is_dir():
        return found
    base_depth = len(proj_dir.parts)
    for dirpath, dirnames, filenames in os.walk(proj_dir):
        cur = Path(dirpath)
        depth = len(cur.parts) - base_depth
        dirnames[:] = [d for d in sorted(dirnames) if d.lower() not in _HTML_SKIP_DIRS and not d.startswith(".")]
        if depth >= max_depth:
            dirnames[:] = []
        for fn in sorted(filenames):
            low = fn.lower()
            if not low.endswith((".html", ".htm")):
                continue
            if any(tok in low for tok in ("gzh", "wechat", "review.html", "viewer.html")):
                continue
            full = cur / fn
            try:
                rel = full.relative_to(proj_dir).as_posix()
                size = int(full.stat().st_size)
            except OSError:
                continue
            found.append({
                "rel_path": rel,
                "name": fn,
                "url": f"/project/{urllib.parse.quote(rel)}",
                "size_bytes": size,
            })

    def _rank(item: dict[str, Any]) -> tuple[int, str]:
        rel = item["rel_path"].lower()
        if rel == "src/index.html":
            return (0, rel)
        if rel == "index.html":
            return (1, rel)
        if rel.startswith("src/"):
            return (2, rel)
        return (3, rel)

    found.sort(key=_rank)
    return found


# ── 工作区结构化扫描 ───────────────────────────────────────────────
def _dir_mtime(path: Path) -> float:
    try:
        return float(path.stat().st_mtime)
    except OSError:
        return 0.0


def scan_workspace(
    root: Path | str | None,
    workspace_dir: Path | str | None = None,
    archive_dir: Path | str | None = None,
    *,
    extra_workspaces: list[Path | str] | None = None,
    index: StudioIndex | None = None,
) -> dict[str, Any]:
    """扫描 active root + workspace + archive，返回契约第 4 节结构。绝不因单目录异常中断。"""
    idx = index if index is not None else StudioIndex(read_only=True)
    warnings: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    ignored: list[dict[str, Any]] = []
    projects: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    seen_ids: set[str] = set()
    root_unreadable = False

    root_path = Path(os.path.abspath(str(root))) if root else None
    if root_path is None:
        root_unreadable = True
        errors.append({
            "scope": "workspace", "dir_name": "", "code": "ROOT_UNREADABLE",
            "message": "未提供活动工程根目录",
        })
    else:
        try:
            if not root_path.is_dir():
                raise FileNotFoundError(f"不是目录或不存在: {root_path}")
            os.listdir(root_path)
        except OSError as exc:
            root_unreadable = True
            errors.append({
                "scope": "workspace", "dir_name": root_path.name, "code": "ROOT_UNREADABLE",
                "message": f"活动工程根目录不可读 {root_path}: {type(exc).__name__}: {exc}",
            })

    def process_dir(
        proj_dir: Path,
        mount_prefix: str,
        base_for_mount: Path,
        scope: str,
        *,
        record_ignored: bool = True,
    ) -> dict[str, Any] | None:
        name_low = proj_dir.name.lower()
        if name_low in IGNORE_DIR_NAMES or proj_dir.name.startswith(".") or proj_dir.name in ASSET_DIR_NAMES:
            if record_ignored:
                ignored.append({
                    "scope": "workspace", "dir_name": proj_dir.name,
                    "reason": "NO_RECOGNIZED_PROJECT_FILES",
                })
            return None
        canonical = canonical_project_path(proj_dir)
        if canonical in seen_paths:
            return None
        seen_paths.add(canonical)
        pj = read_project_meta(proj_dir)
        fingerprint = compute_dir_fingerprint(proj_dir)
        declared_raw = pj.get("project_id")
        declared = str(declared_raw) if is_valid_project_id(declared_raw) else None
        dup_warning: dict[str, Any] | None = None
        dup = False
        if declared and declared in seen_ids:
            dup = True
        if not dup:
            project_id, identity_source, _changed = idx.resolve_identity(proj_dir, fingerprint, declared)
            if project_id in seen_ids:
                dup = True
        if dup:
            salt = 0
            project_id = derive_project_id(canonical)
            while project_id in seen_ids or project_id == declared:
                salt += 1
                project_id = "proj_" + hashlib.sha256(f"{canonical}#dup{salt}".encode("utf-8")).hexdigest()[:12]
            identity_source = "duplicate_derived"
            dup_warning = {
                "scope": scope, "dir_name": proj_dir.name, "code": "DUPLICATE_PROJECT_ID",
                "message": (
                    f"工程声明 project_id={declared} 已被先发现的工程占用；"
                    f"本目录临时使用派生运行态 ID {project_id}，请另建身份"
                ),
            }
        seen_ids.add(project_id)
        project = classify_project_dir(
            proj_dir, mount_prefix, base_for_mount, scope,
            project_id=project_id,
            user_cover_rel="" if dup else idx.user_cover_rel(project_id),
            fingerprint=fingerprint,
            identity_source=identity_source,
            pj_meta=pj,
            errors_out=errors,
        )
        if project is None:
            if record_ignored:
                ignored.append({
                    "scope": "workspace", "dir_name": proj_dir.name,
                    "reason": "NO_RECOGNIZED_PROJECT_FILES",
                })
            return None
        if dup_warning:
            project["warnings"].insert(0, dup_warning)
        projects.append(project)
        return project

    # 1) active root
    if not root_unreadable and root_path is not None:
        try:
            looks_like_project = (
                (root_path / "src" / "index.html").is_file()
                or (root_path / "export").is_dir()
                or (root_path / "project.json").is_file()
            )
        except OSError:
            looks_like_project = False
        if looks_like_project:
            try:
                process_dir(root_path, "project", root_path, "active", record_ignored=False)
            except Exception as exc:  # noqa: BLE001
                errors.append({
                    "scope": "active", "dir_name": root_path.name, "code": "SCAN_DIR_ERROR",
                    "message": f"{type(exc).__name__}: {exc}",
                })

    # 2) workspace / archive 子目录
    def scan_children(base: Path | str | None, mount_prefix: str, scope_name: str) -> None:
        if not base:
            return
        base_path = Path(os.path.abspath(str(base)))
        if not base_path.is_dir():
            return
        try:
            names = os.listdir(base_path)
        except OSError as exc:
            errors.append({
                "scope": "workspace", "dir_name": base_path.name, "code": "SCAN_DIR_ERROR",
                "message": f"无法读取目录 {base_path}: {type(exc).__name__}: {exc}",
            })
            return
        children: list[Path] = []
        for name in names:
            full = base_path / name
            link = is_link_path(full)
            try:
                isdir = full.is_dir()
            except OSError:
                isdir = False
            if isdir or link:
                children.append(full)
        children.sort(key=lambda c: (-_dir_mtime(c), c.name))
        for full in children:
            name = full.name
            if is_link_path(full):
                try:
                    link_target = os.readlink(full)
                except OSError:
                    link_target = ""
                if not os.path.exists(full):
                    warnings.append({
                        "scope": "workspace", "dir_name": name, "code": "BROKEN_LINK",
                        "message": f"跳过失效联接 {name} -> {link_target}",
                    })
                else:
                    warnings.append({
                        "scope": "workspace", "dir_name": name, "code": "JUNCTION_SKIPPED",
                        "message": f"跳过{('工作区' if scope_name == 'workspace' else '归档')}联接目录 {name} -> {link_target}",
                    })
                continue
            low = name.lower()
            if low in IGNORE_DIR_NAMES or name.startswith("."):
                ignored.append({
                    "scope": "workspace", "dir_name": name,
                    "reason": "HIDDEN_DIR" if name.startswith(".") else "IGNORED_DIR_NAME",
                })
                continue
            if name in ASSET_DIR_NAMES:
                ignored.append({"scope": "workspace", "dir_name": name, "reason": "NO_RECOGNIZED_PROJECT_FILES"})
                continue
            try:
                process_dir(full, mount_prefix, base_path, scope_name)
            except Exception as exc:  # noqa: BLE001 — 单目录失败不拖垮整个扫描
                errors.append({
                    "scope": "workspace", "dir_name": name, "code": "SCAN_DIR_ERROR",
                    "message": f"{type(exc).__name__}: {exc}",
                })

    scan_children(workspace_dir, "workspace", "workspace")
    for idx_ew, ew in enumerate(extra_workspaces or []):
        scan_children(ew, f"workspace-extra/{idx_ew}", "workspace")
    scan_children(archive_dir, "archive", "archive")

    projects.sort(key=lambda x: (
        0 if x["scope"] == "active" else (1 if x["final_count"] > 0 else 2),
        -x["mtime"],
    ))
    all_warnings = list(warnings)
    for proj in projects:
        for w in proj.get("warnings") or []:
            all_warnings.append(w)

    if root_unreadable:
        state = "root_unreadable"
    elif errors:
        state = "partial_error"
    elif not projects:
        state = "empty"
    else:
        state = "ok"

    return {
        "ok": True,
        "workspace_state": state,
        "count": len(projects),
        "active_root": str(root_path) if root_path else "",
        "projects": projects,
        "warnings": all_warnings,
        "errors": errors,
        "ignored": ignored,
    }


def scan_projects_simple(
    root: Path | str | None,
    workspace_dir: Path | str | None = None,
    archive_dir: Path | str | None = None,
    *,
    index: StudioIndex | None = None,
) -> list[dict[str, Any]]:
    return scan_workspace(root, workspace_dir, archive_dir, index=index)["projects"]


# ── 增量缩略图缓存 ─────────────────────────────────────────────────
THUMB_STATS = {"decodes": 0, "cache_hits": 0}
_THUMB_LOCK = threading.Lock()


def thumbnail_cache_key(
    project_id: str, rel_path: str, width: int, mtime_ns: int, size_bytes: int
) -> str:
    raw = f"{project_id}\x1f{rel_path}\x1f{width}\x1f{mtime_ns}\x1f{size_bytes}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_or_build_thumbnail(
    src_path: Path,
    project_id: str,
    rel_path: str,
    width: int,
    cache_dir: Path,
) -> dict[str, Any]:
    """按 (project_id, rel, w, mtime_ns, size_bytes) 指纹缓存 JPEG 缩略图。

    命中缓存时直接返回，不打开/解码源图。返回 dict：
      cache: "hit" | "miss" | "error"; path: 缓存文件；key: 指纹；size_bytes。
    """
    try:
        st = src_path.stat()
    except OSError as exc:
        return {"cache": "error", "error": f"THUMB_SOURCE_UNREADABLE: {exc}", "key": ""}
    key = thumbnail_cache_key(project_id, rel_path, width, st.st_mtime_ns, st.st_size)
    cache_path = Path(cache_dir) / f"{key}.jpg"
    with _THUMB_LOCK:
        try:
            if cache_path.is_file() and cache_path.stat().st_size > 0:
                THUMB_STATS["cache_hits"] += 1
                return {
                    "cache": "hit", "path": cache_path, "key": key,
                    "size_bytes": cache_path.stat().st_size,
                }
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            from PIL import Image, ImageOps  # type: ignore

            THUMB_STATS["decodes"] += 1
            with Image.open(src_path) as im:
                im.load()
                im = ImageOps.exif_transpose(im)
                mode = im.mode
                if mode in ("RGBA", "LA") or (mode == "P" and "transparency" in im.info):
                    rgba = im.convert("RGBA")
                    bg = Image.new("RGB", rgba.size, (255, 255, 255))
                    bg.paste(rgba, mask=rgba.split()[-1])
                    out_im = bg
                else:
                    out_im = im.convert("RGB")
                out_im.thumbnail((width, width), Image.Resampling.LANCZOS)
                tmp = cache_path.with_name(f"{cache_path.name}.{os.getpid()}.{time.time_ns()}.tmp")
                try:
                    out_im.save(tmp, format="JPEG", quality=82, optimize=True)
                    os.replace(tmp, cache_path)
                finally:
                    if tmp.exists():
                        try:
                            tmp.unlink()
                        except OSError:
                            pass
            return {
                "cache": "miss", "path": cache_path, "key": key,
                "size_bytes": cache_path.stat().st_size,
            }
        except Exception as exc:  # noqa: BLE001
            return {"cache": "error", "error": f"THUMB_FAILED: {type(exc).__name__}: {exc}", "key": key}


# ── 握手辅助：构建标识 / 工具能力探测 ──────────────────────────────
_BUILD_ID_CACHE: str | None = None
_TOOL_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_TOOL_CACHE_LOCK = threading.Lock()


def compute_build_id(repo_root: Path | str | None = None) -> str:
    global _BUILD_ID_CACHE
    if _BUILD_ID_CACHE:
        return _BUILD_ID_CACHE
    env = os.environ.get(ENV_BUILD_ID, "").strip()
    if env:
        _BUILD_ID_CACHE = env
        return env
    root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=4, creationflags=creationflags,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            _BUILD_ID_CACHE = proc.stdout.strip()[:12]
            return _BUILD_ID_CACHE
    except Exception:
        pass
    digest = hashlib.sha256()
    for name in ("studio_server.py", "studio_scan.py"):
        p = Path(__file__).resolve().parent / name
        try:
            digest.update(p.read_bytes())
        except OSError:
            pass
    _BUILD_ID_CACHE = digest.hexdigest()[:12]
    return _BUILD_ID_CACHE


def _sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return ""


def _probe_kiln_light(path: str) -> dict[str, Any]:
    """轻量 Kiln 探测（--version + sha256），不执行耗时的 selfcheck。"""
    if not path:
        return {"version": "", "sha256": ""}
    try:
        st = os.stat(path)
        key = ("kiln", os.path.normcase(os.path.abspath(path)), st.st_mtime_ns, st.st_size)
    except OSError:
        return {"version": "", "sha256": ""}
    with _TOOL_CACHE_LOCK:
        cached = _TOOL_CACHE.get(key)
        if cached is not None:
            return dict(cached)
    version = ""
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        proc = subprocess.run(
            [path, "--version"], capture_output=True, timeout=5, creationflags=creationflags,
        )
        text = (proc.stdout or b"").decode("utf-8", errors="replace").strip()
        if not text:
            text = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
        m = re.search(r"(\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?)", text)
        if proc.returncode == 0 and m:
            version = m.group(1)
    except Exception:
        version = ""
    result = {"version": version, "sha256": _sha256_file(path)}
    with _TOOL_CACHE_LOCK:
        _TOOL_CACHE[key] = dict(result)
    return result


def probe_tools() -> dict[str, Any]:
    """只读探测 Kiln / FFmpeg / Studio 工作区发现结果，供握手使用。"""
    out: dict[str, Any] = {
        "kiln": {
            "ready": False, "version": "", "path": "", "source": "auto",
            "sha256": "", "error": "NOT_FOUND",
        },
        "ffmpeg": {"ready": False, "path": "", "source": "auto", "error": "NOT_FOUND"},
        "runtime": {},
    }
    try:
        scripts_dir = str(Path(__file__).resolve().parents[2] / "scripts")
        import sys as _sys
        if scripts_dir not in _sys.path:
            _sys.path.insert(0, scripts_dir)
        import _runtime as rt  # type: ignore
        disc = rt.discover()
    except Exception as exc:  # noqa: BLE001
        out["kiln"]["error"] = f"DISCOVER_FAILED: {exc}"
        out["ffmpeg"]["error"] = f"DISCOVER_FAILED: {exc}"
        return out
    out["runtime"] = {
        "studio_dir": disc.get("studio_dir") or {},
        "kiln_cli_exe": disc.get("kiln_cli_exe") or {},
        "ffmpeg": disc.get("ffmpeg") or {},
    }
    kiln_disc = disc.get("kiln_cli_exe") or {}
    kiln_path = str(kiln_disc.get("path") or "")
    kiln_ready = bool(kiln_disc.get("available") and kiln_path and os.path.isfile(kiln_path))
    if kiln_ready:
        info = _probe_kiln_light(kiln_path)
        out["kiln"] = {
            "ready": True,
            "version": info.get("version", ""),
            "path": kiln_path,
            "source": str(kiln_disc.get("source") or "auto"),
            "sha256": info.get("sha256", ""),
            "error": "" if info.get("version") else "VERSION_PROBE_FAILED",
        }
    else:
        out["kiln"].update({
            "path": kiln_path,
            "source": str(kiln_disc.get("source") or "auto"),
            "error": "NOT_FOUND" if not kiln_path else "UNAVAILABLE",
        })
    ff_disc = disc.get("ffmpeg") or {}
    ff_path = str(ff_disc.get("path") or "")
    ff_ready = bool(ff_disc.get("available") and ff_path and os.path.isfile(ff_path))
    out["ffmpeg"] = {
        "ready": ff_ready,
        "path": ff_path,
        "source": str(ff_disc.get("source") or "auto"),
        "error": "" if ff_ready else ("NOT_FOUND" if not ff_path else "UNAVAILABLE"),
    }
    return out
