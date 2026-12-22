"""Artboard 成品与交付登记表（共享契约 artifact_identity_v1 第 2 节）。

单条记录字段严格对齐 `artifact_identity_v1.md` 第 2 节:
  artifact_id, project_id, name, rel_path, role, purpose, entry_html,
  source_revision, render_revision, format, width, height, size_bytes,
  mtime, sha256, verification_status, media_id

设计约束:
  - 只读查询: load_registry / list_artifacts / get_artifact。
  - 安全写入: 仅当 (a) 显式指定登记路径（参数或 ARTBOARD_ARTIFACT_REGISTRY 环境变量）
    或 (b) 工程为已在 project.json 记录合法 `project_id` 的新工程时，才原子写入；
    旧工程（无 project_id）目录绝不自动写入任何文件，避免污染无权旧目录。
  - 主交付清单默认过滤 unverified / rejected / rendered / legacy_unverified 等
    不可信状态，也排除路径/文件名带 `.unverified` 的隔离产物。
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

SCHEMA = "artifact_identity_v1"
ENV_REGISTRY = "ARTBOARD_ARTIFACT_REGISTRY"
REGISTRY_FILENAME = "artifacts.json"

PROJECT_ID_RE = re.compile(r"^proj_[0-9a-f]{12}$")
ARTIFACT_ID_RE = re.compile(r"^art_[0-9a-f]{12}$")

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


class RegistryError(ValueError):
    """登记表损坏或字段非法。"""


class RegistryWriteRefused(PermissionError):
    """目标为无 project_id 的旧工程且未显式指定登记路径（只读保护）。"""


def format_of(path):
    suffix = Path(str(path)).suffix.lower()
    return _EXT_FORMAT.get(suffix, "OTHER")


def _norm_path(path):
    return os.path.normcase(os.path.abspath(os.path.expanduser(str(path))))


def project_id_for(project_dir):
    """优先使用 project.json 里的合法 project_id；否则按规范化路径派生稳定 ID。"""
    root = Path(project_dir).resolve()
    meta = root / "project.json"
    if meta.is_file():
        try:
            data = json.loads(meta.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict):
            value = data.get("project_id")
            if isinstance(value, str) and PROJECT_ID_RE.match(value):
                return value
    key = os.path.normcase(str(root))
    return "proj_" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def has_own_project_id(project_dir):
    meta = Path(project_dir).resolve() / "project.json"
    if not meta.is_file():
        return False
    try:
        data = json.loads(meta.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    value = data.get("project_id") if isinstance(data, dict) else None
    return isinstance(value, str) and bool(PROJECT_ID_RE.match(value))


def artifact_id_for(project_id, rel_path):
    normalized = str(rel_path).replace("\\", "/").strip().lower()
    digest = hashlib.sha256(f"{project_id}:{normalized}".encode("utf-8")).hexdigest()
    return "art_" + digest[:12]


def _explicit_path(value):
    if not value:
        return ""
    text = os.path.abspath(os.path.expanduser(str(value)))
    if os.path.isdir(text) or text.endswith(("/", "\\")):
        return os.path.join(text, REGISTRY_FILENAME)
    return text


def registry_path_for(project_dir=None, explicit=None):
    """解析登记表路径：显式参数 > 环境变量 > 新工程默认（仅含 project_id 的新工程）。"""
    if explicit:
        return _explicit_path(explicit)
    env_path = os.environ.get(ENV_REGISTRY, "")
    if str(env_path).strip():
        return _explicit_path(env_path.strip())
    if project_dir and has_own_project_id(project_dir):
        return os.path.join(str(Path(project_dir).resolve()), REGISTRY_FILENAME)
    return ""


def is_writable(project_dir=None, explicit=None):
    return bool(registry_path_for(project_dir, explicit))


def _empty_registry(project_id=""):
    return {"schema": SCHEMA, "project_id": project_id, "artifacts": []}


def load_registry(path):
    """只读加载登记表；不存在返回空表，损坏抛 RegistryError。"""
    if not path:
        return _empty_registry()
    target = Path(path)
    if not target.is_file():
        return _empty_registry()
    try:
        data = json.loads(target.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise RegistryError(f"REGISTRY_INVALID:{exc}") from exc
    if not isinstance(data, dict):
        raise RegistryError("REGISTRY_INVALID:root")
    artifacts = data.get("artifacts")
    if artifacts is None:
        artifacts = []
    if not isinstance(artifacts, list):
        raise RegistryError("REGISTRY_INVALID:artifacts")
    data["artifacts"] = [item for item in artifacts if isinstance(item, dict)]
    data.setdefault("schema", SCHEMA)
    data.setdefault("project_id", "")
    return data


def _atomic_write(path, data):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_name = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", dir=str(target.parent), encoding="utf-8", delete=False,
        ) as stream:
            tmp_name = stream.name
            json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            try:
                os.fsync(stream.fileno())
            except OSError:
                pass
        os.replace(tmp_name, str(target))
        tmp_name = None
    finally:
        if tmp_name and os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def is_trusted_entry(entry):
    if not isinstance(entry, dict):
        return False
    if entry.get("verification_status") not in TRUSTED_STATUSES:
        return False
    if entry.get("role") in ("unverified", "preview", "asset", "engineering"):
        return False
    for field in ("rel_path", "name"):
        if ".unverified" in str(entry.get(field) or "").lower():
            return False
    return True


def list_artifacts(project_dir=None, *, registry_path=None, include_untrusted=False, role=None):
    """只读查询成品列表；默认仅返回可信主交付清单。"""
    path = registry_path_for(project_dir, registry_path)
    if not path or not os.path.isfile(path):
        return []
    data = load_registry(path)
    items = []
    for entry in data.get("artifacts", []):
        if not include_untrusted and not is_trusted_entry(entry):
            continue
        if role and entry.get("role") != role:
            continue
        items.append(dict(entry))
    items.sort(key=lambda item: (str(item.get("role") or ""), str(item.get("rel_path") or "")))
    return items


def trusted_artifacts(project_dir=None, *, registry_path=None):
    return list_artifacts(project_dir, registry_path=registry_path, include_untrusted=False)


def get_artifact(artifact_id, *, project_dir=None, registry_path=None):
    path = registry_path_for(project_dir, registry_path)
    if not path or not os.path.isfile(path):
        return None
    for entry in load_registry(path).get("artifacts", []):
        if entry.get("artifact_id") == artifact_id:
            return dict(entry)
    return None


def _probe_dimensions(path, fmt):
    target = str(path)
    try:
        if fmt in ("PNG", "JPG", "GIF"):
            from PIL import Image
            with Image.open(target) as image:
                width, height = image.size
            return int(width), int(height)
        if fmt in ("PDF", "AI"):
            import pypdfium2 as pdfium
            with pdfium.PdfDocument(target) as doc:
                width, height = doc[0].get_size()
            return int(round(width)), int(round(height))
        if fmt == "MP4":
            from _delivery import video_info
            info = video_info(target)
            return int(info.get("width") or 0), int(info.get("height") or 0)
    except Exception:  # noqa: BLE001 —— 尺寸探测失败不影响登记主流程
        pass
    return 0, 0


def _validate_entry(entry):
    for field, allowed in (("role", ROLES), ("purpose", PURPOSES),
                           ("verification_status", VERIFICATION_STATUSES),
                           ("format", FORMATS)):
        value = entry.get(field)
        if value not in allowed:
            raise ValueError(f"INVALID_{field.upper()}:{value!r}")
    if not isinstance(entry.get("artifact_id"), str) or not entry["artifact_id"]:
        raise ValueError("INVALID_ARTIFACT_ID")
    if not isinstance(entry.get("project_id"), str) or not entry["project_id"]:
        raise ValueError("INVALID_PROJECT_ID")
    return entry


def describe_artifact(project_dir, path, *, role=None, purpose="unknown",
                      verification_status="unverified", entry_html="src/index.html",
                      source_revision=0, render_revision=0, media_id="",
                      compute_sha256=True, width=None, height=None, fmt=None):
    """构造一条符合契约字段定义的成品记录（不写盘）。"""
    root = Path(project_dir).resolve()
    artifact = Path(path).resolve()
    if not artifact.is_file():
        raise FileNotFoundError(str(artifact))
    try:
        rel = os.path.relpath(str(artifact), str(root)).replace(os.sep, "/")
    except ValueError:
        rel = artifact.as_posix()
    fmt_value = (fmt or format_of(artifact)).upper()
    if fmt_value not in FORMATS:
        raise ValueError(f"INVALID_FORMAT:{fmt_value!r}")
    if verification_status not in VERIFICATION_STATUSES:
        raise ValueError(f"INVALID_VERIFICATION_STATUS:{verification_status!r}")
    if role is None:
        role = "unverified" if verification_status in ("unverified", "rejected") else "final"
    if role not in ROLES:
        raise ValueError(f"INVALID_ROLE:{role!r}")
    if purpose not in PURPOSES:
        raise ValueError(f"INVALID_PURPOSE:{purpose!r}")
    stat = artifact.stat()
    if width is None or height is None:
        probed_w, probed_h = _probe_dimensions(artifact, fmt_value)
        width = probed_w if width is None else width
        height = probed_h if height is None else height
    project_id = project_id_for(root)
    digest = ""
    if compute_sha256:
        hasher = hashlib.sha256()
        with open(artifact, "rb") as stream:
            for block in iter(lambda: stream.read(1 << 20), b""):
                hasher.update(block)
        digest = hasher.hexdigest()
    entry = {
        "artifact_id": artifact_id_for(project_id, rel),
        "project_id": project_id,
        "name": artifact.name,
        "rel_path": rel,
        "role": role,
        "purpose": purpose,
        "entry_html": entry_html,
        "source_revision": int(source_revision),
        "render_revision": int(render_revision),
        "format": fmt_value,
        "width": int(width),
        "height": int(height),
        "size_bytes": int(stat.st_size),
        "mtime": int(stat.st_mtime),
        "sha256": digest,
        "verification_status": verification_status,
        "media_id": str(media_id or ""),
    }
    return _validate_entry(entry)


def upsert_artifact(project_dir=None, path=None, entry=None, *, registry_path=None, **fields):
    """安全原子登记/更新单条成品记录；旧工程未显式指定路径时抛 RegistryWriteRefused。"""
    if entry is None:
        if not path:
            raise ValueError("path or entry required")
        entry = describe_artifact(project_dir, path, **fields)
    _validate_entry(entry)
    target = registry_path_for(project_dir, registry_path)
    if not target:
        raise RegistryWriteRefused("legacy project without project_id is read-only; pass explicit registry path")
    data = load_registry(target)
    data["schema"] = SCHEMA
    if not data.get("project_id"):
        data["project_id"] = entry.get("project_id") or (
            project_id_for(project_dir) if project_dir else "")
    artifacts = data.setdefault("artifacts", [])
    artifact_id = entry["artifact_id"]
    replaced = False
    for index, current in enumerate(artifacts):
        if current.get("artifact_id") == artifact_id:
            artifacts[index] = entry
            replaced = True
            break
    if not replaced:
        artifacts.append(entry)
    _atomic_write(target, data)
    return dict(entry)


def try_record_artifact(project_dir, artifact_path, *, role=None, purpose="unknown",
                        verification_status="unverified", registry_path=None,
                        entry_html="src/index.html", source_revision=0,
                        render_revision=0, media_id="", compute_sha256=True,
                        width=None, height=None, fmt=None):
    """脚本友好的尽力登记：永不因登记路径/IO 失败抛出，返回结构化结果。"""
    resolved = registry_path_for(project_dir, registry_path)
    if not resolved:
        return {"recorded": False, "reason": "legacy_project_readonly",
                "registry_path": "", "entry": None}
    try:
        entry = describe_artifact(
            project_dir, artifact_path, role=role, purpose=purpose,
            verification_status=verification_status, entry_html=entry_html,
            source_revision=source_revision, render_revision=render_revision,
            media_id=media_id, compute_sha256=compute_sha256,
            width=width, height=height, fmt=fmt,
        )
        upsert_artifact(project_dir=project_dir, entry=entry, registry_path=resolved)
        return {"recorded": True, "reason": "", "registry_path": resolved, "entry": entry}
    except (OSError, ValueError, RegistryError) as exc:
        return {"recorded": False, "reason": f"{type(exc).__name__}:{exc}",
                "registry_path": resolved, "entry": None}
