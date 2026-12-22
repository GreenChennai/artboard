#!/usr/bin/env python3
"""Artboard Agent Visual Annotations CLI & shared protocol (V2.3.1).

统一批注存储与版本校验（Studio 与 CLI 共用）：
  - 存储：`<project>/review/annotations.json`
    {"version": "2.3.0", "table_version": N, "updated_at": "...", "annotations": [...]}
  - 每条批注字段：
    id / annotation_id, project_id, artifact_id, render_revision,
    image_width, image_height, kind (pin|box|move),
    归一化坐标（0..1）：点 point=[x,y]、框 box=[x,y,w,h]、位移 move=[from_x,from_y,to_x,to_y]，
    可选 element_id (data-ab-id), note/text, status (open|resolved|needs_review),
    resolution_note / resolution_meta / before / after。
  - 按 annotation_id 增/改/删与切换 resolved；整表替换必须携带 base_version，
    旧版本页面用旧 base_version 写入返回 409，绝不覆盖 Agent 已解决条目。
  - 显式空数组允许清空（由调用方确认字段存在）；缺字段不视作清空。
  - 作品 render_revision 更新时，旧修订未解决批注自动标记 needs_review。

CLI:
  python scripts/annotations.py list --root <project> [--status open|resolved|needs_review|all]
  python scripts/annotations.py summary --root <project> [--status ...]
  python scripts/annotations.py resolve --root <project> --id <ann_id> [--note "..."]
      [--before <before>] [--after <after>] [--resolution-meta '<json>']
  python scripts/annotations.py reconcile --root <project> --artifact-id <id> --render-revision N
  python scripts/annotations.py list --project-id proj_xxxxxxxxxxxx [--index-path <index.json>]
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

STORE_VERSION = "2.3.0"
ANNOTATION_KINDS = ("pin", "box", "move")
ANNOTATION_STATUSES = ("open", "resolved", "needs_review")
LEGACY_KIND_MAP = {"point": "pin", "pin": "pin", "box": "box", "region": "box",
                   "move": "move", "move_target": "move"}
LEGACY_STATUS_MAP = {"closed": "resolved", "done": "resolved", "pending": "open"}

_LOCKS_GUARD = threading.Lock()
_ROOT_LOCKS: dict[str, threading.RLock] = {}


class AnnotationError(Exception):
    def __init__(self, code: str, detail: str = "", hint: str = "", http_status: int = 400):
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.hint = hint
        self.http_status = http_status


class AnnotationConflict(AnnotationError):
    def __init__(self, payload: dict, http_status: int = 409):
        super().__init__(str(payload.get("error") or "ANNOTATION_VERSION_CONFLICT"),
                         detail=str(payload.get("detail") or ""), http_status=http_status)
        self.payload = payload


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def annotations_path(root: Path) -> Path:
    return Path(root).resolve() / "review" / "annotations.json"


def _legacy_notes_path(root: Path) -> Path:
    return Path(root).resolve() / "review" / "审片意见.json"


def _root_key(root: Path) -> str:
    try:
        return os.path.normcase(os.path.realpath(str(root)))
    except OSError:
        return os.path.normcase(os.path.abspath(str(root)))


def _get_thread_lock(key: str) -> threading.RLock:
    with _LOCKS_GUARD:
        lock = _ROOT_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _ROOT_LOCKS[key] = lock
        return lock


@contextlib.contextmanager
def _file_lock(lock_path: Path, timeout: float = 15.0):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, "a+b")
    locked = False
    deadline = time.time() + timeout
    try:
        if os.name == "nt":
            import msvcrt  # type: ignore
            while True:
                try:
                    fh.seek(0)
                    fh.write(b"\0")
                    fh.flush()
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                except OSError:
                    if time.time() >= deadline:
                        raise AnnotationError("LOCK_TIMEOUT", f"无法获取批注文件锁: {lock_path.name}", http_status=500)
                    time.sleep(0.02)
        else:
            import fcntl  # type: ignore
            while True:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
                except OSError:
                    if time.time() >= deadline:
                        raise AnnotationError("LOCK_TIMEOUT", f"无法获取批注文件锁: {lock_path.name}", http_status=500)
                    time.sleep(0.02)
        yield
    finally:
        if locked:
            try:
                if os.name == "nt":
                    import msvcrt  # type: ignore
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl  # type: ignore
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
        try:
            fh.close()
        except Exception:
            pass


@contextlib.contextmanager
def store_lock(root: Path, *, for_write: bool = True):
    key = _root_key(root)
    tlock = _get_thread_lock(key)
    with tlock:
        if not for_write:
            yield
            return
        lock_name = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24] + ".lock"
        lock_path = Path(root).resolve() / "review" / ".annotations.lock"
        with _file_lock(lock_path):
            yield


# ── 存储读写 ────────────────────────────────────────────────────────
def _read_store_raw(root: Path) -> dict[str, Any]:
    p = annotations_path(root)
    if not p.is_file():
        legacy = _legacy_notes_path(root)
        if legacy.is_file():
            try:
                raw = json.loads(legacy.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError, UnicodeError) as exc:
                raise AnnotationError("BAD_ANNOTATIONS_STORE", f"{legacy.name}: {exc}", http_status=500)
            items = raw if isinstance(raw, list) else (raw.get("notes") if isinstance(raw, dict) else None)
            if not isinstance(items, list):
                items = []
            return {"version": STORE_VERSION, "table_version": 0, "updated_at": "", "annotations": items}
        return {"version": STORE_VERSION, "table_version": 0, "updated_at": "", "annotations": []}
    try:
        raw = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, UnicodeError) as exc:
        raise AnnotationError("BAD_ANNOTATIONS_STORE", f"annotations.json 损坏: {exc}", http_status=500)
    if isinstance(raw, list):
        return {"version": STORE_VERSION, "table_version": 0, "updated_at": "", "annotations": raw}
    if isinstance(raw, dict):
        items = raw.get("annotations")
        if not isinstance(items, list):
            notes = raw.get("notes")
            items = notes if isinstance(notes, list) else []
        tv = raw.get("table_version")
        if isinstance(tv, bool) or not isinstance(tv, int) or tv < 0:
            if isinstance(raw.get("version"), int) and not isinstance(raw.get("version"), bool):
                tv = int(raw["version"])
            else:
                tv = 0
        return {
            "version": STORE_VERSION,
            "table_version": int(tv),
            "updated_at": str(raw.get("updated_at") or ""),
            "annotations": items,
        }
    raise AnnotationError("BAD_ANNOTATIONS_STORE", "annotations.json 顶层须为对象或数组", http_status=500)


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".ann_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _save_store(root: Path, items: list[dict[str, Any]], table_version: int) -> dict[str, Any]:
    p = annotations_path(root)
    payload = {
        "version": STORE_VERSION,
        "table_version": int(table_version),
        "updated_at": _now_iso(),
        "annotations": items,
    }
    _atomic_write_text(p, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    try:
        legacy = _legacy_notes_path(root)
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy_payload = {
            "version": STORE_VERSION,
            "table_version": int(table_version),
            "updated_at": payload["updated_at"],
            "notes": items,
        }
        _atomic_write_text(legacy, json.dumps(legacy_payload, ensure_ascii=False, indent=2) + "\n")
    except Exception:
        pass
    return payload


# ── 批注规范化 ──────────────────────────────────────────────────────
def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _to_float(v: Any, field: str) -> float:
    if not _is_number(v):
        try:
            return float(str(v).strip())
        except (TypeError, ValueError):
            raise AnnotationError("BAD_COORDS", f"{field} 必须是数字: {v!r}")
    return float(v)


def _norm_coords(values: list[Any], expected: int, field: str) -> list[float]:
    if not isinstance(values, (list, tuple)) or len(values) != expected:
        raise AnnotationError("BAD_COORDS", f"{field} 需要 {expected} 个归一化坐标")
    vals = [_to_float(v, field) for v in values]
    if any(abs(v) > 1.0 for v in vals):
        # 兼容旧 UI 的百分比坐标（0..100）→ 归一化 0..1
        vals = [v / 100.0 for v in vals]
    return [round(max(0.0, min(1.0, v)), 6) for v in vals]


def _box_to_frac(raw_box: Any, field: str) -> list[float]:
    if isinstance(raw_box, (list, tuple)):
        return _norm_coords(list(raw_box), 4, field)
    if isinstance(raw_box, dict):
        return _norm_coords([raw_box.get("x", 0), raw_box.get("y", 0),
                             raw_box.get("w", 0), raw_box.get("h", 0)], 4, field)
    raise AnnotationError("BAD_COORDS", f"{field} 需要 [x,y,w,h] 或 {x,y,w,h} 对象")


def _extract_coords(raw: dict[str, Any], kind: str, existing: dict[str, Any] | None,
                    strict: bool) -> dict[str, Any]:
    ex_kind = (existing or {}).get("kind")
    reuse = existing if (existing and ex_kind == kind) else None
    if kind == "pin":
        if "point" in raw:
            point = _norm_coords(raw.get("point"), 2, "point")
        elif "x" in raw or "y" in raw:
            point = _norm_coords([raw.get("x", 0), raw.get("y", 0)], 2, "point")
        elif reuse and isinstance(reuse.get("point"), list):
            point = [float(v) for v in reuse["point"][:2]]
        elif strict:
            raise AnnotationError("BAD_COORDS", "pin 批注缺少归一化坐标 point=[x,y] 或 x/y")
        else:
            point = [0.0, 0.0]
        return {"point": point, "coords": point}
    if kind == "box":
        if "box" in raw and raw.get("box") is not None:
            box = _box_to_frac(raw.get("box"), "box")
        elif all(k in raw for k in ("x", "y", "w", "h")):
            box = _norm_coords([raw.get("x"), raw.get("y"), raw.get("w"), raw.get("h")], 4, "box")
        elif reuse and isinstance(reuse.get("box"), list):
            box = [float(v) for v in reuse["box"][:4]]
        elif strict:
            raise AnnotationError("BAD_COORDS", "box 批注缺少归一化坐标 box=[x,y,w,h]")
        else:
            box = [0.0, 0.0, 0.0, 0.0]
        return {"box": box, "coords": box}
    # move
    if "move" in raw and raw.get("move") is not None:
        mv = _norm_coords(raw.get("move"), 4, "move")
    elif "from_point" in raw or "to_point" in raw:
        fp = raw.get("from_point") or [0, 0]
        tp = raw.get("to_point") or [0, 0]
        fp_n = _norm_coords(fp, 2, "from_point")
        tp_n = _norm_coords(tp, 2, "to_point")
        mv = [fp_n[0], fp_n[1], tp_n[0], tp_n[1]]
    elif "from_box" in raw and raw.get("from_box") is not None:
        fb = _box_to_frac(raw.get("from_box"), "from_box")
        fcx, fcy = fb[0] + fb[2] / 2.0, fb[1] + fb[3] / 2.0
        if "to_box" in raw and raw.get("to_box") is not None:
            tb = _box_to_frac(raw.get("to_box"), "to_box")
            tcx, tcy = tb[0] + tb[2] / 2.0, tb[1] + tb[3] / 2.0
        elif "dx" in raw or "dy" in raw:
            dx = _to_float(raw.get("dx", 0), "dx")
            dy = _to_float(raw.get("dy", 0), "dy")
            if abs(dx) > 1 or abs(dy) > 1:
                dx, dy = dx / 100.0, dy / 100.0
            tcx, tcy = fcx + dx, fcy + dy
        else:
            tcx, tcy = fcx, fcy
        mv = _norm_coords([fcx, fcy, tcx, tcy], 4, "move")
    elif reuse and isinstance(reuse.get("move"), list):
        mv = [float(v) for v in reuse["move"][:4]]
    elif strict:
        raise AnnotationError("BAD_COORDS", "move 批注缺少归一化锚点 move=[from_x,from_y,to_x,to_y]")
    else:
        mv = [0.0, 0.0, 0.0, 0.0]
    return {"move": mv, "from_point": [mv[0], mv[1]], "to_point": [mv[2], mv[3]],
            "coords": mv}


_COORD_KEYS = {"point", "box", "move", "from_point", "to_point", "from_box", "to_box",
               "coords", "x", "y", "w", "h", "dx", "dy"}


def normalize_annotation(
    raw: dict[str, Any],
    *,
    project_id: str = "",
    default_render_revision: int | None = None,
    existing: dict[str, Any] | None = None,
    strict: bool = True,
    now: str | None = None,
) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise AnnotationError("BAD_ANNOTATION", "批注必须为对象")
    result: dict[str, Any] = dict(existing or {})
    for k, v in raw.items():
        if k not in ("resolved", "toggle_resolved", "annotation_id", "kind", "type", "status"):
            result[k] = v

    raw_id = raw.get("id") or raw.get("annotation_id")
    ann_id = str(raw_id) if raw_id not in (None, "") else str(result.get("id") or "")
    if not ann_id:
        ann_id = f"ann_{time.time_ns()}"
    result["id"] = ann_id
    result["annotation_id"] = ann_id

    kind_raw = raw.get("kind") or raw.get("type") or result.get("kind") or "pin"
    kind = LEGACY_KIND_MAP.get(str(kind_raw).strip().lower())
    if kind is None:
        raise AnnotationError("BAD_KIND", f"不支持的批注类型: {kind_raw!r}（仅 pin|box|move）")
    result["kind"] = kind
    coord = _extract_coords(raw, kind, existing, strict)
    result.update(coord)

    # 清除旧 kind 冲突的坐标键（保留通用 coords）
    if kind == "pin":
        for k in ("box", "move", "from_point", "to_point"):
            result.pop(k, None)
    elif kind == "box":
        for k in ("point", "move", "from_point", "to_point"):
            result.pop(k, None)
    else:
        for k in ("point", "box"):
            result.pop(k, None)
    result["coords"] = coord["coords"]
    result["coordinate_space"] = "normalized_0_1"

    if raw.get("project_id") not in (None, ""):
        result["project_id"] = str(raw.get("project_id"))
    elif project_id:
        result["project_id"] = str(project_id)
    else:
        result["project_id"] = str(result.get("project_id") or "")

    if "artifact_id" in raw:
        result["artifact_id"] = str(raw.get("artifact_id") or "")
    else:
        result["artifact_id"] = str(result.get("artifact_id") or "")

    if "render_revision" in raw:
        rr = raw.get("render_revision")
        if rr is None or rr == "":
            result["render_revision"] = None
        else:
            try:
                result["render_revision"] = int(rr)
            except (TypeError, ValueError):
                raise AnnotationError("BAD_RENDER_REVISION", f"render_revision 非法: {rr!r}")
    elif result.get("render_revision") is None and default_render_revision is not None:
        result["render_revision"] = int(default_render_revision)
    elif result.get("render_revision") is not None:
        try:
            result["render_revision"] = int(result["render_revision"])
        except (TypeError, ValueError):
            result["render_revision"] = None
    else:
        result["render_revision"] = None

    for dim_key in ("image_width", "image_height"):
        if dim_key in raw:
            val = raw.get(dim_key)
            if val is None or val == "":
                result[dim_key] = None
            else:
                try:
                    result[dim_key] = int(val)
                except (TypeError, ValueError):
                    raise AnnotationError("BAD_IMAGE_SIZE", f"{dim_key} 非法: {val!r}")
        elif result.get(dim_key) is not None:
            try:
                result[dim_key] = int(result[dim_key])
            except (TypeError, ValueError):
                result[dim_key] = None

    if "element_id" in raw:
        result["element_id"] = str(raw.get("element_id") or "")
    elif "target_id" in raw and result.get("element_id") in (None, ""):
        result["element_id"] = str(raw.get("target_id") or "")
    else:
        result["element_id"] = str(result.get("element_id") or "")
    if "target_id" in raw or "element_id" in raw:
        result["target_id"] = str(raw.get("target_id") or result.get("element_id") or "")
    else:
        result["target_id"] = str(result.get("target_id") or result.get("element_id") or "")

    if "note" in raw:
        note = raw.get("note")
        result["note"] = str(note) if note is not None else ""
    elif "text" in raw:
        note = raw.get("text")
        result["note"] = str(note) if note is not None else ""
    else:
        result["note"] = str(result.get("note") if result.get("note") is not None
                             else (result.get("text") or ""))
    result["text"] = result["note"]

    status_raw = raw.get("status")
    if status_raw is None and "resolved" in raw:
        status_raw = "resolved" if raw.get("resolved") else "open"
    if status_raw is None and raw.get("toggle_resolved"):
        prev_status = str(result.get("status") or "open")
        status_raw = "open" if prev_status == "resolved" else "resolved"
    status = str(status_raw if status_raw is not None else (result.get("status") or "open")).strip().lower()
    status = LEGACY_STATUS_MAP.get(status, status)
    if status not in ANNOTATION_STATUSES:
        raise AnnotationError("BAD_STATUS", f"不支持的批注状态: {status!r}（open|resolved|needs_review）")
    result["status"] = status

    ts_now = now or _now_iso()
    result.setdefault("created_at", raw.get("created_at") or ts_now)
    if existing is not None:
        result["updated_at"] = ts_now
    else:
        result["updated_at"] = raw.get("updated_at") or ts_now
    if status == "resolved":
        result["resolved_at"] = raw.get("resolved_at") or result.get("resolved_at") or ts_now
        if raw.get("resolution_note") is not None:
            result["resolution_note"] = str(raw.get("resolution_note") or "")
        elif result.get("resolution_note") is None:
            result["resolution_note"] = ""
        meta = dict(result.get("resolution_meta") or {}) if isinstance(result.get("resolution_meta"), dict) else {}
        if raw.get("resolution_meta") is not None:
            if isinstance(raw.get("resolution_meta"), dict):
                meta.update(raw.get("resolution_meta"))
        if "before" in raw:
            result["before"] = raw.get("before")
            meta["before"] = raw.get("before")
        if "after" in raw:
            result["after"] = raw.get("after")
            meta["after"] = raw.get("after")
        if meta:
            result["resolution_meta"] = meta
    else:
        if raw.get("resolution_note") is not None:
            result["resolution_note"] = str(raw.get("resolution_note") or "")
        if isinstance(raw.get("resolution_meta"), dict):
            result["resolution_meta"] = dict(raw.get("resolution_meta"))
        if "before" in raw:
            result["before"] = raw.get("before")
        if "after" in raw:
            result["after"] = raw.get("after")

    for drop_key in ("resolved", "toggle_resolved"):
        result.pop(drop_key, None)
    return result


def _normalize_items(items: list[Any], *, project_id: str = "", strict: bool = False) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        out.append(normalize_annotation(raw, project_id=project_id, strict=strict))
    return out


# ── 读取（共享） ────────────────────────────────────────────────────
def load_store(root: Path | str, *, project_id: str = "") -> dict[str, Any]:
    root_p = Path(root).resolve()
    with store_lock(root_p, for_write=False):
        raw = _read_store_raw(root_p)
    items = _normalize_items(list(raw.get("annotations") or []), project_id=project_id, strict=False)
    tv = int(raw.get("table_version") or 0)
    return {
        "ok": True,
        "version": STORE_VERSION,
        "base_version": tv,
        "table_version": tv,
        "updated_at": raw.get("updated_at") or "",
        "count": len(items),
        "annotations": items,
    }


def load_annotations(root: Path | str) -> list[dict[str, Any]]:
    """向后兼容：返回规范化批注列表。"""
    return list(load_store(root)["annotations"])


def save_annotations(root: Path | str, items: list[dict[str, Any]]) -> Path:
    """向后兼容整表保存（CLI/旧代码）：版本号自增，写前规范化。"""
    root_p = Path(root).resolve()
    with store_lock(root_p, for_write=True):
        store = _read_store_raw(root_p)
        tv = int(store.get("table_version") or 0) + 1
        norm = _normalize_items(list(items), strict=False)
        _save_store(root_p, norm, tv)
    return annotations_path(root_p)


# ── 原子变更（共享，Studio REST 与 CLI 共用） ───────────────────────
def _find_index(items: list[dict[str, Any]], annotation_id: str) -> int:
    aid = str(annotation_id or "").strip()
    for idx, it in enumerate(items):
        if str(it.get("id") or "") == aid or str(it.get("annotation_id") or "") == aid:
            return idx
    return -1


def _result_payload(items: list[dict[str, Any]], tv: int, **extra: Any) -> dict[str, Any]:
    out = {
        "ok": True,
        "count": len(items),
        "base_version": tv,
        "table_version": tv,
        "version": STORE_VERSION,
        "annotations": items,
        "notes": items,
    }
    out.update(extra)
    return out


def upsert_annotation(
    root: Path | str,
    annotation: dict[str, Any],
    *,
    project_id: str = "",
    default_render_revision: int | None = None,
) -> dict[str, Any]:
    root_p = Path(root).resolve()
    if not isinstance(annotation, dict):
        raise AnnotationError("BAD_ANNOTATION", "批注必须为对象")
    with store_lock(root_p, for_write=True):
        store = _read_store_raw(root_p)
        raw_items = list(store.get("annotations") or [])
        items = _normalize_items(raw_items, project_id=project_id, strict=False)
        aid = str(annotation.get("id") or annotation.get("annotation_id") or "").strip()
        idx = _find_index(items, aid) if aid else -1
        if idx >= 0:
            existing = items[idx]
            merged_raw = dict(annotation)
            merged_raw.setdefault("id", existing["id"])
            if "kind" not in merged_raw:
                merged_raw["kind"] = existing.get("kind")
            updated = normalize_annotation(
                merged_raw, project_id=project_id or existing.get("project_id") or "",
                default_render_revision=default_render_revision, existing=existing, strict=False,
            )
            # 仅当请求包含坐标字段时严格校验坐标（normalize 已复用 existing）
            items[idx] = updated
            target = updated
        else:
            norm_raw = dict(annotation)
            if aid:
                norm_raw["id"] = aid
            target = normalize_annotation(
                norm_raw, project_id=project_id,
                default_render_revision=default_render_revision, existing=None, strict=True,
            )
            items.append(target)
        tv = int(store.get("table_version") or 0) + 1
        _save_store(root_p, items, tv)
    return _result_payload(items, tv, annotation=target, base_version=tv, table_version=tv)


def patch_annotation(
    root: Path | str,
    annotation_id: str,
    updates: dict[str, Any],
    *,
    project_id: str = "",
) -> dict[str, Any]:
    root_p = Path(root).resolve()
    if not isinstance(updates, dict):
        raise AnnotationError("BAD_ANNOTATION", "更新内容必须为对象")
    with store_lock(root_p, for_write=True):
        store = _read_store_raw(root_p)
        items = _normalize_items(list(store.get("annotations") or []), project_id=project_id, strict=False)
        idx = _find_index(items, annotation_id)
        if idx < 0:
            raise AnnotationError("ANNOTATION_NOT_FOUND", f"未找到批注: {annotation_id}", http_status=404)
        existing = items[idx]
        merged = dict(existing)
        merged.update(updates)
        merged["id"] = existing["id"]
        # 切换 resolved 便捷语义
        if "status" not in updates:
            if "resolved" in updates:
                merged["status"] = "resolved" if updates.get("resolved") else "open"
            elif updates.get("toggle_resolved"):
                merged["status"] = "open" if existing.get("status") == "resolved" else "resolved"
        updated = normalize_annotation(
            merged, project_id=project_id or existing.get("project_id") or "",
            existing=existing, strict=False,
        )
        items[idx] = updated
        tv = int(store.get("table_version") or 0) + 1
        _save_store(root_p, items, tv)
    return _result_payload(items, tv, annotation=updated, base_version=tv, table_version=tv)


def delete_annotation(root: Path | str, annotation_id: str, *, project_id: str = "") -> dict[str, Any]:
    root_p = Path(root).resolve()
    with store_lock(root_p, for_write=True):
        store = _read_store_raw(root_p)
        items = _normalize_items(list(store.get("annotations") or []), project_id=project_id, strict=False)
        idx = _find_index(items, annotation_id)
        if idx < 0:
            raise AnnotationError("ANNOTATION_NOT_FOUND", f"未找到批注: {annotation_id}", http_status=404)
        removed = items.pop(idx)
        tv = int(store.get("table_version") or 0) + 1
        _save_store(root_p, items, tv)
    return _result_payload(items, tv, deleted=removed, deleted_id=str(removed.get("id") or annotation_id))


def resolve_annotation(
    root: Path | str,
    annotation_id: str,
    *,
    resolution_note: str = "",
    resolution_meta: dict[str, Any] | None = None,
    before: Any = None,
    after: Any = None,
    project_id: str = "",
) -> dict[str, Any]:
    updates: dict[str, Any] = {"status": "resolved"}
    if resolution_note:
        updates["resolution_note"] = resolution_note
    if resolution_meta is not None:
        updates["resolution_meta"] = resolution_meta
    if before is not None:
        updates["before"] = before
    if after is not None:
        updates["after"] = after
    return patch_annotation(root, annotation_id, updates, project_id=project_id)


def replace_annotations(
    root: Path | str,
    items: list[Any],
    *,
    base_version: Any = None,
    clear_all: bool = False,
    project_id: str = "",
) -> dict[str, Any]:
    """旧整表 POST /api/annotations：必须带正确 base_version，显式空数组才允许清空。"""
    if not isinstance(items, list):
        raise AnnotationError("BAD_ANNOTATIONS", "annotations 必须为数组")
    root_p = Path(root).resolve()
    with store_lock(root_p, for_write=True):
        store = _read_store_raw(root_p)
        current_tv = int(store.get("table_version") or 0)
        cur_items = _normalize_items(list(store.get("annotations") or []), project_id=project_id, strict=False)
        if base_version is None or base_version == "":
            if items:
                payload = {
                    "ok": False,
                    "error": "ANNOTATION_VERSION_REQUIRED",
                    "conflict": True,
                    "base_version": None,
                    "current_version": current_tv,
                    "table_version": current_tv,
                    "count": len(cur_items),
                    "annotations": cur_items,
                    "notes": cur_items,
                    "detail": "整表保存必须携带 base_version，防止覆盖 Agent 已解决的条目",
                }
                raise AnnotationConflict(payload)
            # 显式空数组清空（annotations: [] / clear_all）允许直接清空
            bv = None
        elif isinstance(base_version, bool):
            raise AnnotationError("BAD_VERSION", "base_version 必须为整数")
        else:
            try:
                bv = int(base_version)
            except (TypeError, ValueError):
                raise AnnotationError("BAD_VERSION", f"base_version 非法: {base_version!r}")
        if bv is not None and bv != current_tv:
            payload = {
                "ok": False,
                "error": "ANNOTATION_VERSION_CONFLICT",
                "conflict": True,
                "base_version": bv,
                "current_version": current_tv,
                "table_version": current_tv,
                "revision": current_tv,
                "count": len(cur_items),
                "annotations": cur_items,
                "notes": cur_items,
                "detail": "批注表已被更新（可能由 Agent/CLI 标记为已解决），请刷新后重试",
            }
            raise AnnotationConflict(payload)
        norm = _normalize_items(items, project_id=project_id, strict=False)
        tv = current_tv + 1
        _save_store(root_p, norm, tv)
    return _result_payload(norm, tv, cleared=bool(clear_all and not norm))


def mark_stale_annotations(
    root: Path | str,
    new_render_revision: int,
    *,
    artifact_id: str = "",
    project_id: str = "",
) -> dict[str, Any]:
    """作品 render_revision 更新（换稿）后，旧修订未解决批注自动标记 needs_review。"""
    root_p = Path(root).resolve()
    try:
        new_rr = int(new_render_revision)
    except (TypeError, ValueError):
        raise AnnotationError("BAD_RENDER_REVISION", f"render_revision 非法: {new_render_revision!r}")
    art = str(artifact_id or "").strip()
    changed = 0
    with store_lock(root_p, for_write=True):
        store = _read_store_raw(root_p)
        items = _normalize_items(list(store.get("annotations") or []), project_id=project_id, strict=False)
        now = _now_iso()
        for it in items:
            if it.get("status") != "open":
                continue
            if art:
                it_art = str(it.get("artifact_id") or "")
                if it_art != art:
                    continue
            rr = it.get("render_revision")
            if rr is None:
                continue
            try:
                rr_int = int(rr)
            except (TypeError, ValueError):
                continue
            if rr_int == new_rr:
                continue
            it["status"] = "needs_review"
            it["previous_status"] = "open"
            it["needs_review_at"] = now
            it["needs_review_reason"] = "render_revision_changed"
            it["stale_render_revision"] = rr_int
            it["latest_render_revision"] = new_rr
            it["updated_at"] = now
            changed += 1
        tv = int(store.get("table_version") or 0)
        if changed:
            tv += 1
            _save_store(root_p, items, tv)
    return _result_payload(items, tv, changed=changed, render_revision=new_rr,
                           artifact_id=art, base_version=tv, table_version=tv)


# ── 面向 Agent 的文本摘要 ───────────────────────────────────────────
def _pct(v: Any) -> float:
    try:
        return round(float(v) * 100.0, 1)
    except (TypeError, ValueError):
        return 0.0


def format_for_agent(items: list[dict[str, Any]]) -> str:
    if not items:
        return "当前项目无待处理可视化批注。"
    lines = [f"共 {len(items)} 条可视化批注："]
    for idx, it in enumerate(items, 1):
        kind = it.get("kind", "pin")
        status = it.get("status", "open")
        target = (it.get("image") or it.get("artifact_id") or it.get("element_id")
                  or it.get("target_id") or "canvas")
        note = str(it.get("note") if it.get("note") is not None else (it.get("text") or "")).strip()
        elem = it.get("element_id") or ""
        if kind == "move":
            mv = it.get("move") or [0, 0, 0, 0]
            try:
                fx, fy, tx, ty = [float(v) for v in mv[:4]]
            except (TypeError, ValueError):
                fx = fy = tx = ty = 0.0
            loc = (f"位移 ({_pct(fx)}%, {_pct(fy)}%) -> ({_pct(tx)}%, {_pct(ty)}%) "
                   f"[dx={_pct(tx - fx)}%, dy={_pct(ty - fy)}%]")
        elif kind == "box":
            b = it.get("box") or [0, 0, 0, 0]
            try:
                bx, by, bw, bh = [float(v) for v in b[:4]]
            except (TypeError, ValueError):
                bx = by = bw = bh = 0.0
            loc = f"框选 x={_pct(bx)}% y={_pct(by)}% w={_pct(bw)}% h={_pct(bh)}%"
        else:
            p = it.get("point") or [0, 0]
            try:
                px, py = float(p[0]), float(p[1])
            except (TypeError, ValueError, IndexError):
                px = py = 0.0
            loc = f"点标 ({_pct(px)}%, {_pct(py)}%)"
        meta_bits = []
        if it.get("image"):
            meta_bits.append(f"image={it.get('image')}")
        if it.get("artifact_id"):
            meta_bits.append(f"artifact={it.get('artifact_id')}")
        if it.get("render_revision") is not None:
            meta_bits.append(f"rev={it.get('render_revision')}")
        if elem:
            meta_bits.append(f"element={elem}")
        if it.get("resolution_note"):
            meta_bits.append(f"resolution={it.get('resolution_note')}")
        meta_str = (" | " + " ".join(meta_bits)) if meta_bits else ""
        lines.append(f"{idx}. [{status}][{kind}] id={it.get('id')} target={target} | {loc} | 要求：{note}{meta_str}")
    return "\n".join(lines)


# ── CLI ─────────────────────────────────────────────────────────────
def _resolve_cli_root(args: argparse.Namespace) -> Path:
    project_id = str(getattr(args, "project_id", "") or "").strip()
    explicit = getattr(args, "project", "") or getattr(args, "root", "") or ""
    explicit_given = bool(explicit and explicit != ".")
    if project_id:
        if explicit_given:
            cand = Path(explicit).expanduser().resolve()
            if cand.is_dir():
                try:
                    repo = Path(__file__).resolve().parents[1]
                    studio_dir = repo / "tools" / "studio"
                    if str(studio_dir) not in sys.path:
                        sys.path.insert(0, str(studio_dir))
                    import studio_scan as ss  # type: ignore
                    idx_path = getattr(args, "index_path", "") or None
                    idx = ss.StudioIndex(idx_path, read_only=True) if idx_path else ss.StudioIndex(read_only=True)
                    if ss.lookup_project_id_for_dir(cand, idx) == project_id:
                        return cand
                    ent = idx.get(project_id)
                    if ent and ent.get("canonical_path"):
                        cp = Path(str(ent["canonical_path"]))
                        if cp.is_dir():
                            return cp.resolve()
                except Exception:
                    return cand
        try:
            repo = Path(__file__).resolve().parents[1]
            studio_dir = repo / "tools" / "studio"
            if str(studio_dir) not in sys.path:
                sys.path.insert(0, str(studio_dir))
            import studio_scan as ss  # type: ignore
            idx_path = getattr(args, "index_path", "") or None
            idx = ss.StudioIndex(idx_path, read_only=True) if idx_path else ss.StudioIndex(read_only=True)
            ent = idx.get(project_id)
            if ent and ent.get("canonical_path"):
                cp = Path(str(ent["canonical_path"]))
                if cp.is_dir():
                    return cp.resolve()
        except Exception:
            pass
        raise AnnotationError("PROJECT_NOT_FOUND", f"无法通过 project_id={project_id} 定位项目目录",
                              "使用 --root/--project 指定路径，或提供 --index-path", http_status=404)
    return Path(explicit or ".").expanduser().resolve()


def _add_project_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--root", default=".", help="项目根目录（兼容旧参数）")
    p.add_argument("--project", default="", help="项目根目录（--root 别名）")
    p.add_argument("--project-id", default="", help="通过 Studio 本地索引中的 project_id 定位项目")
    p.add_argument("--index-path", default="", help="Studio 本地索引文件路径（默认环境 ARTBOARD_STUDIO_INDEX 或用户目录）")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Artboard Studio Agent 可视化批注命令行工具（V2.3.1）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="列出可视化批注（JSON）")
    _add_project_args(p_list)
    p_list.add_argument("--status", default="open",
                        choices=["open", "resolved", "needs_review", "all"])

    p_sum = sub.add_parser("summary", help="输出面向 Agent 的人类可读批注摘要")
    _add_project_args(p_sum)
    p_sum.add_argument("--status", default="open",
                       choices=["open", "resolved", "needs_review", "all"])

    p_res = sub.add_parser("resolve", help="标记某条批注为已解决（附解决说明与前后对照元数据）")
    _add_project_args(p_res)
    p_res.add_argument("--id", "--annotation-id", dest="id", required=True, help="批注 ID")
    p_res.add_argument("--note", "--resolution-note", dest="note", default="", help="解决说明")
    p_res.add_argument("--before", default=None, help="修改前对照元数据（路径/描述）")
    p_res.add_argument("--after", default=None, help="修改后对照元数据（路径/描述）")
    p_res.add_argument("--resolution-meta", dest="resolution_meta", default="",
                       help="额外 JSON 元数据")

    p_del = sub.add_parser("delete", help="按 ID 删除批注")
    _add_project_args(p_del)
    p_del.add_argument("--id", "--annotation-id", dest="id", required=True, help="批注 ID")

    p_rec = sub.add_parser("reconcile", help="换稿后标记旧修订未解决批注为 needs_review")
    _add_project_args(p_rec)
    p_rec.add_argument("--artifact-id", dest="artifact_id", default="", help="成品 artifact_id")
    p_rec.add_argument("--render-revision", dest="render_revision", type=int, required=True,
                       help="新的作品 render_revision")

    args = ap.parse_args(argv)
    try:
        root = _resolve_cli_root(args)
        project_id = str(getattr(args, "project_id", "") or "")
        if args.cmd in ("list", "summary"):
            store = load_store(root, project_id=project_id)
            items = store["annotations"]
            if args.status != "all":
                items = [i for i in items if i.get("status", "open") == args.status]
            if args.cmd == "summary":
                print(format_for_agent(items))
            else:
                print(json.dumps({
                    "ok": True, "count": len(items),
                    "base_version": store["base_version"],
                    "table_version": store["table_version"],
                    "version": store["version"],
                    "updated_at": store["updated_at"],
                    "annotations": items,
                }, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "resolve":
            meta = None
            if args.resolution_meta:
                try:
                    meta = json.loads(args.resolution_meta)
                except ValueError as exc:
                    raise AnnotationError("BAD_META", f"--resolution-meta 不是合法 JSON: {exc}")
                if not isinstance(meta, dict):
                    raise AnnotationError("BAD_META", "--resolution-meta 需为 JSON 对象")
            res = resolve_annotation(
                root, args.id,
                resolution_note=args.note or "",
                resolution_meta=meta,
                before=args.before,
                after=args.after,
                project_id=project_id,
            )
            print(json.dumps({
                "ok": True, "id": res["annotation"]["id"], "status": res["annotation"]["status"],
                "base_version": res["base_version"], "table_version": res["table_version"],
                "annotation": res["annotation"], "count": res["count"],
            }, ensure_ascii=False))
            return 0
        if args.cmd == "delete":
            res = delete_annotation(root, args.id, project_id=project_id)
            print(json.dumps({
                "ok": True, "deleted_id": res["deleted_id"],
                "base_version": res["base_version"], "table_version": res["table_version"],
                "count": res["count"],
            }, ensure_ascii=False))
            return 0
        if args.cmd == "reconcile":
            res = mark_stale_annotations(root, args.render_revision,
                                         artifact_id=args.artifact_id, project_id=project_id)
            print(json.dumps({
                "ok": True, "changed": res["changed"],
                "render_revision": res["render_revision"],
                "base_version": res["base_version"], "table_version": res["table_version"],
                "annotations": res["annotations"],
            }, ensure_ascii=False))
            return 0
    except AnnotationConflict as exc:
        print(json.dumps(exc.payload, ensure_ascii=False))
        return 2
    except AnnotationError as exc:
        print(json.dumps({"ok": False, "error": exc.code, "detail": exc.detail,
                          "hint": exc.hint}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
