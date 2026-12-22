# -*- coding: utf-8 -*-
"""Artboard 修订补丁引擎：乐观锁 + data-ab-id 语义锚点原位替换 + 线性历史与确定性回滚。

核心约定（V2.3.1 统一内核，CLI 与 Studio 共用）：
- `<project>/project.json` 维护整数 `revision`（缺失按 0）；每次成功写入递增 1。
- 写入前在 `<project>/.artboard/checkpoints/rev_NNNN.json` 落盘快照（含 HTML 原文与
  project.json），随后写 WAL（写恢复日志）→ 同目录原子替换 HTML/project.json。
- 写请求按目标 `(project, entry_html)` 同时加线程锁与文件锁；校验 `base_revision`
  与 `source_digest`（当前 HTML 的 SHA-256）。失败/冲突分离：
  * 修订号或摘要不匹配 → `REVISION_CONFLICT` / `SOURCE_DIGEST_CONFLICT`（退出码 4，
    HTTP 409），绝不覆盖原文件；
  * 修订读取失败 → 直接报错停止写入，绝不回落为 0。
- 幂等键 `operation_id`：同一请求重复提交返回原回执，不重复递增修订。
- 撤销（Undo）生成新的递增修订号，保持线性不可篡改历史；旧历史先复制到临时副本
  校验可读性，无法识别时保留只读备份、绝不破坏原稿与旧历史。
- 启动调用 `recover_project()` 恢复遗留 WAL（回滚到前像）并归档，未知 WAL/历史只做只读备份。
- `--replace-id <id> --html|--html-file|--text` 精准锚点补丁；`--set-token` CSS 变量；
  另支持受控整文档 HTML 操作（`ops: [{"op": "write_html", "html": "..."}]`）。
- 支持 `--schema` / `--example` / `--brief`。
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import hashlib
import html as _html
import json
import os
import re
import shutil
import stat as _stat
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import _cli_contract as contract  # noqa: E402

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_CONFLICT = 4

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input",
             "link", "meta", "param", "source", "track", "wbr"}
TOKEN_RE = re.compile(
    r'<!--.*?-->'
    r'|<(?P<close>/)?(?P<tag>[A-Za-z][A-Za-z0-9:_-]*)(?P<attrs>(?:[^"\'>]|"[^"]*"|\'[^\']*\')*)>',
    re.S,
)
ATTR_RE = re.compile(r'data-ab-id\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s<>`]+))', re.I)
CSS_VAR_DEF_RE = re.compile(r'(--[A-Za-z0-9_-]+)\s*:\s*([^;{}]+?)\s*;')
STYLE_OPEN_RE = re.compile(r'<style\b[^>]*>', re.I)

PATCH_SCHEMA = {
    "name": "patch.py",
    "description": "修订乐观锁 + data-ab-id 语义锚点原位替换 + checkpoint 确定性回滚",
    "subcommands": {
        "status": {
            "usage": "status --project <dir> [--brief]",
            "output": {"ok": "bool", "revision": "int", "htmlPath": "str", "anchors": "list[{id,tag,line}]",
                       "anchorIds": "list[str]", "tokens": "dict[str,str]", "snapshotCount": "int",
                       "snapshots": "list[str]"},
        },
        "apply": {
            "usage": "apply --project <dir> [--html-path <rel>] [--if-revision N] "
                     "[--replace-id <id> (--html <snippet> | --html-file <path> | --text <str>)] "
                     "[--set-token <name>=<value> ...] [--reason gate_failure_rework|aesthetic_refinement] "
                     "[--notify-review <url>] [--brief]",
            "flags": {
                "--project": "工程目录（含 project.json / HTML）",
                "--html-path": "相对工程目录的 HTML 路径（默认自动探测 src/index.html）",
                "--if-revision": "乐观锁：与当前 revision 不一致则退出码 4",
                "--replace-id": "data-ab-id 锚点 id",
                "--html": "替换整个锚点标签的 HTML 片段",
                "--html-file": "从文件读取替换 HTML 片段",
                "--text": "仅替换锚点标签内部文本（保留外层标签，自动转义）",
                "--set-token": "CSS custom property 赋值 name=value，可重复",
                "--reason": "gate_failure_rework | aesthetic_refinement",
                "--notify-review": "审片台事件通知 URL（失败不阻断）",
                "--brief": "紧凑 JSON 输出",
            },
            "output": {"ok": "bool", "revision": "int", "previousRevision": "int", "checkpoint": "str",
                       "replaced": "object|null", "tokensApplied": "list", "notify": "object",
                       "source_digest": "str", "operation_id": "str"},
        },
        "undo": {
            "usage": "undo --project <dir> [--steps 1] [--if-revision N] [--notify-review <url>] [--brief]",
            "output": {"ok": "bool", "revision": "int", "previousRevision": "int", "steps": "int",
                       "restoredFrom": "str", "restoredRevision": "int", "htmlPath": "str",
                       "source_digest": "str", "notify": "object"},
        },
    },
    "checkpoints": "<project>/.artboard/checkpoints/rev_NNNN.json",
    "wal": "<project>/.artboard/wal/<tx>.json",
    "operations": "<project>/.artboard/operations/<sha256(operation_id)>.json",
    "kernel_ops": [
        {"op": "replace_anchor", "anchor_id": "hero", "mode": "text|html", "value": "..."},
        {"op": "set_token", "name": "primary", "value": "#2563eb"},
        {"op": "write_html", "html": "<!doctype html>..."},
    ],
    "conflict": {"exit_code": 4, "body": {"ok": False, "error": "REVISION_CONFLICT",
                                           "expected": "int", "actual": "int", "conflict": True,
                                           "current_revision": "int", "current_digest": "sha256"}},
    "exit_codes": {"0": "成功", "2": "参数/路径/锚点/令牌错误或缺少检查点", "4": "REVISION_CONFLICT"},
    "flags": ["--schema", "--example", "--brief"],
}

PATCH_EXAMPLE = {
    "commands": [
        "python scripts/patch.py status --project ./my_project",
        "python scripts/patch.py apply --project ./my_project --if-revision 0 --replace-id hero "
        "--html '<h1 data-ab-id=\"hero\">春季新品发布</h1>' --reason aesthetic_refinement",
        "python scripts/patch.py apply --project ./my_project --set-token primary=#2563eb",
        "python scripts/patch.py apply --project ./my_project --replace-id price --text '¥99' --if-revision 1",
        "python scripts/patch.py undo --project ./my_project --steps 1 --if-revision 2",
        "python scripts/patch.py --schema",
    ],
    "conflict_response": {"ok": False, "error": "REVISION_CONFLICT", "expected": 1, "actual": 2,
                          "conflict": True, "current_revision": 2, "current_digest": "<sha256>"},
    "notes": "apply 前自动落盘 rev_{current}.json；成功后 revision+1；undo 生成新的递增修订号并恢复目标历史内容。",
}


class PatchError(Exception):
    def __init__(self, code: str, detail: str = "", hint: str = "", exit_code: int = EXIT_USAGE):
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.hint = hint
        self.exit_code = exit_code


class PatchConflict(PatchError):
    """乐观锁/摘要/幂等键冲突：携带结构化 409 负载。"""

    def __init__(self, code: str, payload: dict):
        super().__init__(code, str(payload.get("detail") or ""), str(payload.get("hint") or ""), EXIT_CONFLICT)
        self.payload = payload


CHECKPOINT_FORMAT_V1 = "artboard.patch.checkpoint.v1"
CHECKPOINT_FORMAT_V2 = "artboard.patch.checkpoint.v2"
WAL_FORMAT = "artboard.patch.wal.v1"
HISTORY_FORMAT = "artboard.patch.history.v1"
ACCEPTED_CHECKPOINT_FORMATS = {CHECKPOINT_FORMAT_V1, CHECKPOINT_FORMAT_V2}

_LOCKS_GUARD = threading.Lock()
_TARGET_LOCKS: dict[str, threading.RLock] = {}
MAX_HTML_BYTES = 8 * 1024 * 1024


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def _norm_target_key(project: Path, rel: str = "") -> str:
    try:
        base = os.path.realpath(str(project))
    except OSError:
        base = os.path.abspath(str(project))
    return os.path.normcase(base) + "|" + (rel or "").replace("\\", "/").strip().lower()


def _get_thread_lock(key: str) -> threading.RLock:
    with _LOCKS_GUARD:
        lock = _TARGET_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _TARGET_LOCKS[key] = lock
        return lock


@contextlib.contextmanager
def _file_lock(lock_path: Path, timeout: float = 20.0):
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
                        raise PatchError("LOCK_TIMEOUT", f"无法获取文件锁: {lock_path.name}")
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
                        raise PatchError("LOCK_TIMEOUT", f"无法获取文件锁: {lock_path.name}")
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
def target_lock(project: Path, rel: str = "", *, timeout: float = 20.0):
    """按 (project, entry_html) 加线程锁 + 进程间文件锁。"""
    key = _norm_target_key(project, rel)
    tlock = _get_thread_lock(key)
    with tlock:
        lock_name = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24] + ".lock"
        lock_path = Path(project) / ".artboard" / "locks" / lock_name
        with _file_lock(lock_path, timeout=timeout):
            yield



def _emit_error(cmd: str, err: PatchError):
    contract.emit_json({"ok": False, "cmd": cmd, "error": err.code,
                        "detail": err.detail, "hint": err.hint})
    return err.exit_code


def _read_json(path: Path, default):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise PatchError("BAD_JSON", f"{path.name}: {exc}", "修正 JSON 后重试")


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".patch_", suffix=".tmp", dir=str(path.parent))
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


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".patch_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _write_project_json(project: Path, data: dict) -> None:
    path = project / "project.json"
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    _atomic_write_text(path, text)


def _project_dir(raw: str) -> Path:
    p = Path(str(raw)).expanduser().resolve()
    if not p.is_dir():
        raise PatchError("PROJECT_NOT_FOUND", str(p), "--project 需为存在的工作目录")
    return p


def _current_revision_strict(pj: dict) -> int:
    """严格读取 revision：缺失按 0；类型/取值非法时抛错，绝不回落为 0。"""
    if not isinstance(pj, dict):
        raise PatchError("BAD_JSON", "project.json 顶层须为对象")
    if "revision" not in pj or pj.get("revision") is None:
        return 0
    rev = pj.get("revision")
    if isinstance(rev, bool):
        raise PatchError("BAD_REVISION", f"project.json revision 非法: {rev!r}")
    if isinstance(rev, int):
        if rev < 0:
            raise PatchError("BAD_REVISION", f"project.json revision 不能为负: {rev}")
        return rev
    if isinstance(rev, str) and rev.strip().isdigit():
        return int(rev.strip())
    raise PatchError("BAD_REVISION", f"project.json revision 非法: {rev!r}")


def _current_revision(pj: dict) -> int:
    return _current_revision_strict(pj)


def read_project_meta(project: Path) -> dict:
    """严格读取 project.json；损坏 JSON 抛 PatchError(BAD_JSON) 而非静默当作空对象。"""
    path = project / "project.json"
    if not path.is_file():
        return {}
    try:
        raw = path.read_text(encoding="utf-8-sig")
        data = json.loads(raw)
    except (OSError, ValueError, UnicodeError) as exc:
        raise PatchError("BAD_JSON", f"project.json: {exc}", "修正 project.json 后重试")
    if not isinstance(data, dict):
        raise PatchError("BAD_JSON", "project.json 顶层须为对象")
    return data


def _read_html_strict(project: Path, pj: dict, html_path: str = "") -> tuple[Path, str, str, bytes, str]:
    """严格读取 HTML：返回 (abs_path, rel_path, text, raw_bytes, sha256)。"""
    resolved, rel = _resolve_html(project, pj, html_path or "")
    try:
        raw = resolved.read_bytes()
    except OSError as exc:
        raise PatchError("HTML_READ_FAILED", f"{rel}: {exc}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PatchError("HTML_DECODE_FAILED", f"{rel}: {exc}")
    return resolved, rel, text, raw, sha256_bytes(raw)


def _checkpoint_dir(project: Path) -> Path:
    return project / ".artboard" / "checkpoints"


def _wal_dir(project: Path) -> Path:
    return project / ".artboard" / "wal"


def _ops_dir(project: Path) -> Path:
    return project / ".artboard" / "operations"


def _history_path(project: Path) -> Path:
    return project / ".artboard" / "history.jsonl"


def _backup_root(project: Path) -> Path:
    return project / ".artboard" / "backups"


def _readonly_backup(project: Path, source: Path, label: str) -> Path:
    """把无法识别的历史/WAL 复制到只读备份目录；绝不修改或删除原件。"""
    dest_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", label)[:80] or "backup"
    dest = _backup_root(project) / dest_name
    if dest.exists():
        return dest
    dest.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        for current, _dirs, files in os.walk(source):
            for fn in files:
                src_file = Path(current) / fn
                rel = src_file.relative_to(source)
                dst = dest / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst)
                try:
                    os.chmod(dst, _stat.S_IREAD)
                except OSError:
                    pass
    elif source.is_file():
        dst = dest / source.name
        shutil.copy2(source, dst)
        try:
            os.chmod(dst, _stat.S_IREAD)
        except OSError:
            pass
    return dest


def _append_history(project: Path, entry: dict) -> None:
    path = _history_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n"
    with open(path, "a", encoding="utf-8", newline="") as f:
        f.write(line)


def _read_history_entries(project: Path, limit: int = 200) -> list[dict]:
    path = _history_path(project)
    if not path.is_file():
        return []
    out: list[dict] = []
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict):
                out.append(item)
    except OSError:
        return []
    return out[-limit:]


def _receipt_path(project: Path, operation_id: str) -> Path:
    key = hashlib.sha256(operation_id.encode("utf-8")).hexdigest()[:40]
    return _ops_dir(project) / f"{key}.json"


def _save_receipt(project: Path, operation_id: str, receipt: dict) -> None:
    if not operation_id:
        return
    path = _receipt_path(project, operation_id)
    payload = dict(receipt)
    payload["operation_id"] = operation_id
    payload["request_hash"] = receipt.get("request_hash", "")
    _atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def _load_receipt(project: Path, operation_id: str) -> dict | None:
    if not operation_id:
        return None
    path = _receipt_path(project, operation_id)
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise PatchError("BAD_RECEIPT", path.name, "幂等回执损坏，拒绝重复写入")
    if not isinstance(raw, dict):
        raise PatchError("BAD_RECEIPT", path.name, "幂等回执格式非法")
    return raw


def _request_hash(payload: dict) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _snapshot_filename(revision: int) -> str:
    return f"rev_{revision:04d}.json"


def _snapshot_path(project: Path, revision: int) -> Path:
    return _checkpoint_dir(project) / _snapshot_filename(revision)


def _validate_snapshot_payload(snap: Any, project: Path) -> dict:
    if not isinstance(snap, dict):
        raise PatchError("HISTORY_UNREADABLE", "快照顶层不是对象")
    fmt = snap.get("format")
    if fmt not in ACCEPTED_CHECKPOINT_FORMATS:
        raise PatchError("HISTORY_UNREADABLE", f"无法识别的历史格式: {fmt!r}")
    content = snap.get("htmlContent")
    if not isinstance(content, str):
        raise PatchError("HISTORY_UNREADABLE", "快照缺少可读 htmlContent")
    rel = snap.get("htmlPath")
    if not isinstance(rel, str) or not rel.strip():
        raise PatchError("HISTORY_UNREADABLE", "快照缺少 htmlPath")
    hp = (project / rel).resolve()
    try:
        hp.relative_to(project.resolve())
    except ValueError:
        raise PatchError("HISTORY_UNREADABLE", "快照 htmlPath 越界")
    pj = snap.get("projectJson")
    if pj is not None and not isinstance(pj, dict):
        raise PatchError("HISTORY_UNREADABLE", "快照 projectJson 非对象")
    return snap


def _read_snapshot_on_copy(project: Path, cp_path: Path) -> dict:
    """先把检查点复制到临时副本并校验可读性，再返回解析结果（不修改原文件）。"""
    try:
        raw_bytes = cp_path.read_bytes()
    except OSError as exc:
        raise PatchError("HISTORY_UNREADABLE", f"{cp_path.name}: {exc}")
    with tempfile.TemporaryDirectory(prefix="artboard_hist_copy_") as td:
        copy_path = Path(td) / cp_path.name
        copy_path.write_bytes(raw_bytes)
        try:
            text = copy_path.read_text(encoding="utf-8-sig")
            snap = json.loads(text)
        except (OSError, ValueError, UnicodeError) as exc:
            raise PatchError("HISTORY_UNREADABLE", f"{cp_path.name}: {exc}")
    return _validate_snapshot_payload(snap, project)


def _save_checkpoint(project: Path, revision: int, html_content: str, html_path: str,
                     pj: dict, *, reason: str = "", source_digest: str = "") -> Path:
    cp_dir = _checkpoint_dir(project)
    cp_dir.mkdir(parents=True, exist_ok=True)
    cp_path = _snapshot_path(project, revision)
    snapshot = {
        "format": CHECKPOINT_FORMAT_V2,
        "revision": revision,
        "createdAt": _now_iso(),
        "reason": reason or "",
        "htmlPath": html_path,
        "htmlContent": html_content,
        "sourceDigest": source_digest or sha256_text(html_content),
        "projectJson": pj,
    }
    if cp_path.is_file():
        try:
            existing = json.loads(cp_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            existing = None
        if isinstance(existing, dict) and existing.get("htmlContent") != html_content:
            # 不覆盖不同内容的既有历史：先只读备份原快照
            ts = time.strftime("%Y%m%dT%H%M%S")
            _readonly_backup(project, cp_path, f"checkpoint_rev_{revision:04d}_{ts}")
    _atomic_write_text(cp_path, json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
    return cp_path


def _load_legacy_history_snapshot(project: Path, target_revision: int) -> dict | None:
    """尝试读取 Studio 旧格式 `.artboard_checkpoints/rev_NNNN.html`；先副本校验。"""
    legacy_dir = project / ".artboard_checkpoints"
    if not legacy_dir.is_dir():
        return None
    # 旧目录含无法识别文件时：保留只读备份并拒绝继续，绝不破坏旧历史
    unknown: list[Path] = []
    for p in legacy_dir.iterdir():
        if p.is_file() and not re.fullmatch(r"rev_\d{4}\.html", p.name):
            unknown.append(p)
    if unknown:
        ts = time.strftime("%Y%m%dT%H%M%S")
        _readonly_backup(project, legacy_dir, f"unrecognized_legacy_history_{ts}")
        raise PatchError(
            "LEGACY_HISTORY_UNRECOGNIZED",
            f"旧历史目录含无法识别文件: {', '.join(p.name for p in unknown[:5])}",
            "已保留只读备份，原稿与旧历史未被修改",
        )
    target_file = legacy_dir / f"rev_{target_revision:04d}.html"
    if not target_file.is_file():
        return None
    try:
        raw_bytes = target_file.read_bytes()
    except OSError as exc:
        raise PatchError("HISTORY_UNREADABLE", f"{target_file.name}: {exc}")
    with tempfile.TemporaryDirectory(prefix="artboard_legacy_copy_") as td:
        cp = Path(td) / target_file.name
        cp.write_bytes(raw_bytes)
        try:
            content = cp.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            ts = time.strftime("%Y%m%dT%H%M%S")
            _readonly_backup(project, legacy_dir, f"unrecognized_legacy_history_{ts}")
            raise PatchError("LEGACY_HISTORY_UNRECOGNIZED", f"{target_file.name}: {exc}",
                             "已保留只读备份，原稿与旧历史未被修改")
    return {"htmlContent": content, "htmlPath": "", "projectJson": None, "format": "legacy.html"}


def load_history_snapshot(project: Path, target_revision: int, fallback_html_path: str) -> dict:
    cp_path = _snapshot_path(project, target_revision)
    if cp_path.is_file():
        try:
            snap = _read_snapshot_on_copy(project, cp_path)
        except PatchError:
            ts = time.strftime("%Y%m%dT%H%M%S")
            _readonly_backup(project, _checkpoint_dir(project), f"unrecognized_history_{ts}")
            raise
        return {
            "htmlContent": snap.get("htmlContent", ""),
            "htmlPath": snap.get("htmlPath") or fallback_html_path,
            "projectJson": snap.get("projectJson") if isinstance(snap.get("projectJson"), dict) else None,
            "format": snap.get("format"),
            "source": cp_path.relative_to(project).as_posix(),
        }
    legacy = _load_legacy_history_snapshot(project, target_revision)
    if legacy is not None:
        legacy["htmlPath"] = fallback_html_path
        legacy["source"] = f".artboard_checkpoints/rev_{target_revision:04d}.html"
        return legacy
    raise PatchError("NO_CHECKPOINT", f"目标修订 rev {target_revision} 无可用历史快照",
                     "仅能撤销到存在快照的修订")


def _write_wal(project: Path, wal: dict) -> Path:
    wal_dir = _wal_dir(project)
    wal_dir.mkdir(parents=True, exist_ok=True)
    tx = wal.get("tx_id") or f"wal_{time.time_ns()}"
    path = wal_dir / f"{tx}.json"
    _atomic_write_text(path, json.dumps(wal, ensure_ascii=False, indent=2) + "\n")
    return path


def _finish_wal(project: Path, wal_path: Path) -> None:
    try:
        if wal_path.exists():
            done_dir = _wal_dir(project) / "done"
            done_dir.mkdir(parents=True, exist_ok=True)
            target = done_dir / wal_path.name
            if target.exists():
                target.unlink()
            os.replace(wal_path, target)
    except OSError:
        try:
            wal_path.unlink()
        except OSError:
            pass


def _commit_files(project: Path, html_abs: Path, rel: str, new_text: str, pj: dict,
                  original_text: str, old_pj: dict, *, tx_id: str, operation_id: str = "",
                  project_id: str = "", kind: str = "apply") -> None:
    """写 WAL → 原子替换 HTML 与 project.json；失败时尝试回滚前像。"""
    before_digest = sha256_text(original_text)
    new_digest = sha256_text(new_text)
    wal = {
        "format": WAL_FORMAT,
        "tx_id": tx_id,
        "kind": kind,
        "operation_id": operation_id,
        "project_id": project_id,
        "created_at": _now_iso(),
        "html_path": rel,
        "before": {
            "htmlContent": original_text,
            "htmlDigest": before_digest,
            "projectJson": old_pj,
            "revision": _current_revision_strict(old_pj),
        },
        "after": {
            "htmlDigest": new_digest,
            "revision": _current_revision_strict(pj),
        },
    }
    wal_path = _write_wal(project, wal)
    try:
        _atomic_write_bytes(html_abs, new_text.encode("utf-8"))
        _write_project_json(project, pj)
    except Exception as exc:  # noqa: BLE001
        # 尽力回滚前像，避免半写入状态
        try:
            _atomic_write_bytes(html_abs, original_text.encode("utf-8"))
            _write_project_json(project, old_pj)
            _finish_wal(project, wal_path)
        except Exception:
            pass  # 留给启动 recover_project 基于 WAL 恢复
        raise PatchError("WRITE_FAILED", f"{type(exc).__name__}: {exc}")
    _finish_wal(project, wal_path)


def get_state(project: Path | str, entry_html: str = "") -> dict:
    """统一状态读取：revision / entry_html / source_digest / 锚点 / 历史。失败抛错不回落 0。"""
    proj = _project_dir(str(project))
    pj = read_project_meta(proj)
    revision = _current_revision_strict(pj)
    rel = ""
    digest = ""
    text = ""
    anchors: list[dict] = []
    tokens: dict[str, str] = {}
    try:
        _hp, rel, text, _raw, digest = _read_html_strict(proj, pj, entry_html or "")
        anchors = _scan_anchors(text)
        tokens = _scan_tokens(text)
    except PatchError as exc:
        if exc.code != "NO_HTML":
            raise
    cp_dir = _checkpoint_dir(proj)
    snapshots = []
    if cp_dir.is_dir():
        snapshots = sorted(p.name for p in cp_dir.glob("rev_*.json"))
    history = _read_history_entries(proj)
    return {
        "ok": True,
        "cmd": "status",
        "project": str(proj),
        "project_name": proj.name,
        "revision": revision,
        "htmlPath": rel,
        "entry_html": rel,
        "source_digest": digest,
        "digest": digest,
        "anchors": anchors,
        "anchorIds": [a["id"] for a in anchors],
        "tokens": tokens,
        "snapshotCount": len(snapshots),
        "snapshots": snapshots,
        "checkpoints": snapshots,
        "history": history,
        "checkpointDir": str(cp_dir),
        "has_index_html": bool(rel),
    }



def _resolve_html(project: Path, pj: dict, html_path: str = "") -> tuple[Path, str]:
    candidates: list[Path] = []
    if html_path:
        hp = Path(html_path)
        candidates.append(hp if hp.is_absolute() else project / hp)
    else:
        for key in ("html_path", "source", "entry"):
            val = pj.get(key)
            if isinstance(val, str) and val.strip():
                hp = Path(val)
                if not hp.is_absolute():
                    hp = project / hp
                if hp.is_file() and hp.suffix.lower() in (".html", ".htm"):
                    candidates.append(hp)
                    break
        candidates.extend([project / "src" / "index.html", project / "index.html"])
        for sub in (project / "src", project):
            if sub.is_dir():
                for f in sorted(sub.glob("*.html")):
                    candidates.append(f)
    chosen = next((c for c in candidates if c.is_file()), None)
    if chosen is None:
        raise PatchError("NO_HTML", html_path or "src/index.html",
                         "指定 --html-path 或先创建 src/index.html")
    resolved = chosen.resolve()
    root = project.resolve()
    try:
        rel = resolved.relative_to(root).as_posix()
    except ValueError:
        raise PatchError("BAD_HTML_PATH", str(resolved), "HTML 必须位于工程目录内")
    return resolved, rel


def _find_anchor(text: str, anchor_id: str):
    """定位 data-ab-id 锚点元素（含嵌套同名标签配对）。返回元素跨度信息或 None。"""
    target = None
    for m in TOKEN_RE.finditer(text):
        if m.group("tag") is None or m.group("close"):
            continue
        for am in ATTR_RE.finditer(m.group("attrs") or ""):
            val = next((g for g in am.groups() if g is not None), "")
            if val == anchor_id:
                target = m
                break
        if target:
            break
    if target is None:
        return None
    tag = target.group("tag")
    tag_l = tag.lower()
    attrs = target.group("attrs") or ""
    open_start, open_end = target.start(), target.end()
    self_closing = attrs.rstrip().endswith("/") or tag_l in VOID_TAGS
    info = {
        "id": anchor_id, "tag": tag, "start": open_start, "end": open_end,
        "open_end": open_end, "open_raw": text[open_start:open_end],
        "close_start": open_end, "close_end": open_end, "close_raw": "",
        "self_closing": self_closing,
    }
    if self_closing:
        return info
    depth = 1
    for m in TOKEN_RE.finditer(text, open_end):
        if m.group("tag") is None:  # comment
            continue
        if m.group("tag").lower() != tag_l:
            continue
        a = m.group("attrs") or ""
        if m.group("close"):
            depth -= 1
            if depth == 0:
                info["close_start"] = m.start()
                info["close_end"] = m.end()
                info["end"] = m.end()
                info["close_raw"] = text[m.start():m.end()]
                return info
        else:
            if a.rstrip().endswith("/") or tag_l in VOID_TAGS:
                continue
            depth += 1
    raise PatchError("ANCHOR_UNCLOSED", f'data-ab-id="{anchor_id}" 缺少闭合标签',
                     "检查 HTML 结构或锚点 id")


def _parse_tokens(raw_tokens: list[str]) -> list[tuple[str, str]]:
    parsed = []
    for kv in raw_tokens or []:
        name, sep, value = kv.partition("=")
        name = name.strip()
        if name.startswith("--"):
            name = name[2:]
        if not sep or not name:
            raise PatchError("BAD_TOKEN", kv, "--set-token 需为 name=value 形式")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise PatchError("BAD_TOKEN", kv, "CSS 变量名仅允许字母/数字/下划线/连字符")
        parsed.append((name, value.strip()))
    return parsed


def _apply_token(text: str, name: str, value: str) -> tuple[str, str]:
    var = "--" + name
    pat = re.compile(r"(?P<name>" + re.escape(var) + r")(?P<sep>\s*:\s*)(?P<val>[^;{}]*?)(?P<semi>\s*;)")

    def repl(m):
        return f"{m.group('name')}{m.group('sep')}{value}{m.group('semi')}"

    if pat.search(text):
        hits = len(pat.findall(text))
        return pat.sub(repl, text), f"replaced:{hits}"

    # 未找到定义：优先插入首个 :root 规则，否则注入到首个 <style>，再否则新建 <style>。
    mroot = re.search(r":root\b[^{}]*\{", text, re.I)
    if mroot:
        pos = mroot.end()
        text = text[:pos] + f"\n  {var}: {value};" + text[pos:]
        return text, "inserted:root"
    mstyle = STYLE_OPEN_RE.search(text)
    if mstyle:
        pos = mstyle.end()
        text = text[:pos] + f"\n:root {{ {var}: {value}; }}\n" + text[pos:]
        return text, "inserted:style"
    style_block = f"<style>:root {{ {var}: {value}; }}</style>\n"
    mhead = re.search(r"</head\s*>", text, re.I)
    if mhead:
        pos = mhead.start()
        text = text[:pos] + style_block + text[pos:]
    else:
        text = style_block + text
    return text, "inserted:new_style"


def _notify(url: str, payload: dict, timeout: float = 2.0) -> dict:
    if not url:
        return {"attempted": False}
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return {"attempted": False, "ok": False, "error": "BAD_NOTIFY_URL"}
    # 审阅台标准事件端点：POST /api/agent-event（仅给基址时自动补全路径）
    if parsed.path in ("", "/"):
        parsed = parsed._replace(path="/api/agent-event")
        url = urllib.parse.urlunparse(parsed)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return {"attempted": True, "ok": 200 <= resp.status < 300, "status": resp.status}
    except Exception as exc:  # noqa: BLE001 - 通知失败绝不阻断本地写入
        return {"attempted": True, "ok": False, "error": type(exc).__name__}


def _checkpoint_path(project: Path, revision: int) -> Path:
    return _snapshot_path(project, revision)


def _list_checkpoints(project: Path) -> list[Path]:
    cp_dir = _checkpoint_dir(project)
    if not cp_dir.is_dir():
        return []
    return sorted(cp_dir.glob("rev_*.json"))


def _conflict_payload(cmd: str, project: Path, rel: str, expected_rev, current_rev: int,
                      current_digest: str, *, code: str = "REVISION_CONFLICT",
                      project_id: str = "", expected_digest: str = "",
                      detail: str = "", hint: str = "") -> dict:
    payload = {
        "ok": False,
        "cmd": cmd,
        "error": code,
        "conflict": True,
        "expected_revision": expected_rev,
        "expected": expected_rev,
        "actual": current_rev,
        "current_revision": current_rev,
        "current_digest": current_digest,
        "current_source_digest": current_digest,
        "revision": current_rev,
        "project": str(project),
        "project_id": project_id,
        "entry_html": rel,
        "htmlPath": rel,
        "conflict_message": detail or "源稿已被其他保存或外部修改，请保留本地草稿后对比重新应用",
        "hint": hint or "重新读取最新 revision 与 source_digest 后再提交；本地草稿未被覆盖",
        "draft_preserved": True,
    }
    if expected_digest:
        payload["expected_digest"] = expected_digest
    return payload


def _raise_conflict(*args, **kwargs):
    payload = _conflict_payload(*args, **kwargs)
    raise PatchConflict(str(payload.get("error") or "REVISION_CONFLICT"), payload)


# ---------------------------------------------------------------- status ----

def _scan_anchors(text: str) -> list[dict]:
    out = []
    for m in TOKEN_RE.finditer(text):
        if m.group("tag") is None or m.group("close"):
            continue
        attrs = m.group("attrs") or ""
        for am in ATTR_RE.finditer(attrs):
            val = next((g for g in am.groups() if g is not None), "")
            out.append({"id": val, "tag": m.group("tag"),
                        "line": text[:m.start()].count("\n") + 1})
    return out


def _scan_tokens(text: str) -> dict:
    tokens = {}
    for m in CSS_VAR_DEF_RE.finditer(text):
        tokens[m.group(1)] = m.group(2).strip()
    return tokens


def cmd_status(args) -> int:
    project = _project_dir(args.project)
    st = get_state(project, getattr(args, "html_path", "") or "")
    st["project"] = str(project)
    st["checkpointDir"] = str(_checkpoint_dir(project))
    contract.emit_json(st)
    return EXIT_OK


# ------------------------------------------------------------ kernel ops ----

def normalize_ops(ops: list | tuple) -> list[dict]:
    """把写请求 ops 规范化为内核操作列表；非法/空操作直接拒绝。"""
    if not isinstance(ops, (list, tuple)) or len(ops) == 0:
        raise PatchError("EMPTY_OPS", "至少提供 1 个操作", "ops 不能为空数组")
    out: list[dict] = []
    for raw in ops:
        if not isinstance(raw, dict):
            raise PatchError("BAD_OP", f"操作必须为对象: {raw!r}")
        op = str(raw.get("op") or raw.get("type") or "").strip()
        if op in ("replace_anchor", "replace_anchor_html", "replace_anchor_text",
                  "replace_text", "replace_html", "replace_id"):
            anchor_id = raw.get("anchor_id") or raw.get("replace_id") or raw.get("ab_id") or raw.get("id")
            if not isinstance(anchor_id, str) or not anchor_id.strip():
                raise PatchError("BAD_OP", "replace_anchor 缺少 anchor_id")
            mode = raw.get("mode")
            if op == "replace_text" or (mode in (None, "") and "text" in raw and "html" not in raw and "value" not in raw):
                mode = "text"
            if op == "replace_anchor_text":
                mode = "text"
            if op == "replace_html" or op == "replace_anchor_html":
                # replace_html + anchor_id 视作锚点 HTML 替换；无 anchor_id 则按整文档处理
                mode = "html" if op == "replace_anchor_html" else (raw.get("mode") or "html")
            if mode is None:
                mode = "html"
            if mode not in ("text", "html"):
                raise PatchError("BAD_OP", f"不支持的 replace 模式: {mode!r}")
            if "value" in raw and raw.get("value") is not None:
                value = raw.get("value")
            elif mode == "text":
                value = raw.get("text")
            else:
                value = raw.get("html")
            if op == "replace_id" and value is None:
                value = raw.get("text") if raw.get("text") is not None else raw.get("html")
                mode = "text" if raw.get("text") is not None else "html"
            if not isinstance(value, str):
                raise PatchError("BAD_OP", f"replace_anchor 操作缺少 {mode} 内容")
            out.append({"op": "replace_anchor", "anchor_id": anchor_id.strip(),
                        "mode": mode, "value": value})
        elif op == "set_token":
            name = raw.get("name") or raw.get("token")
            if not isinstance(name, str) or not name.strip():
                raise PatchError("BAD_OP", "set_token 缺少 name")
            name = name.strip()
            if name.startswith("--"):
                name = name[2:]
            if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
                raise PatchError("BAD_TOKEN", name, "CSS 变量名仅允许字母/数字/下划线/连字符")
            value = raw.get("value")
            if value is None:
                raise PatchError("BAD_OP", "set_token 缺少 value")
            out.append({"op": "set_token", "name": name, "value": str(value).strip()})
        elif op in ("write_html", "full_html", "replace_document", "write_document"):
            html_val = raw.get("html")
            if html_val is None:
                html_val = raw.get("value")
            if not isinstance(html_val, str) or not html_val.strip():
                raise PatchError("BAD_OP", "write_html 需要非空 html 字符串")
            if len(html_val.encode("utf-8")) > MAX_HTML_BYTES:
                raise PatchError("HTML_TOO_LARGE", f"HTML 超过 {MAX_HTML_BYTES} 字节上限")
            out.append({"op": "write_html", "html": html_val})
        else:
            raise PatchError("BAD_OP", f"不支持的 op: {op!r}",
                             "仅支持 replace_anchor / set_token / write_html")
    return out


def _apply_ops_to_text(text: str, ops: list[dict]) -> tuple[str, dict | None, list[dict], list[dict]]:
    replaced: dict | None = None
    tokens_applied: list[dict] = []
    ops_applied: list[dict] = []
    for op in ops:
        kind = op["op"]
        if kind == "write_html":
            new_text = op["html"]
            replaced = {"id": "", "mode": "write_html", "tag": "",
                        "oldLength": len(text), "newLength": len(new_text)}
            ops_applied.append({"op": "write_html", "bytesBefore": len(text.encode("utf-8")),
                                "bytesAfter": len(new_text.encode("utf-8"))})
            text = new_text
        elif kind == "replace_anchor":
            anchor_id = op["anchor_id"]
            info = _find_anchor(text, anchor_id)
            if info is None:
                raise PatchError("ANCHOR_NOT_FOUND", f'data-ab-id="{anchor_id}" 未找到',
                                 "运行 status 查看可用 anchorIds")
            mode = op["mode"]
            if mode == "html":
                snippet = op["value"]
                old_len = info["end"] - info["start"]
                text = text[:info["start"]] + snippet + text[info["end"]:]
                replaced = {"id": anchor_id, "mode": "html", "tag": info["tag"],
                            "oldLength": old_len, "newLength": len(snippet)}
            else:
                if info["self_closing"]:
                    raise PatchError("VOID_ANCHOR_TEXT",
                                     f'data-ab-id="{anchor_id}" 是自闭合/空元素，无法用 text 替换内文',
                                     "改用 html 模式提供完整标签")
                escaped = _html.escape(op["value"], quote=False)
                old_len = info["end"] - info["start"]
                text = text[:info["open_end"]] + escaped + text[info["close_start"]:]
                replaced = {"id": anchor_id, "mode": "text", "tag": info["tag"],
                            "oldLength": old_len,
                            "newLength": len(text[info["open_end"]:]) - 0}
                replaced["newLength"] = len(escaped)
            ops_applied.append({"op": "replace_anchor", "anchor_id": anchor_id, "mode": mode,
                                "oldLength": replaced["oldLength"], "newLength": replaced["newLength"]})
        elif kind == "set_token":
            text, action = _apply_token(text, op["name"], op["value"])
            tokens_applied.append({"name": op["name"], "value": op["value"], "action": action})
            ops_applied.append({"op": "set_token", "name": op["name"], "action": action})
    return text, replaced, tokens_applied, ops_applied


def _notify_payload(project: Path, cmd: str, revision: int, replaced: dict | None,
                    tokens_applied: list[dict], reason: str, summary: str = "",
                    extra: str = "") -> dict:
    diff_parts = []
    if replaced and replaced.get("id"):
        diff_parts.append(f"replace-id={replaced.get('id')}({replaced.get('mode')})")
    elif replaced and replaced.get("mode") == "write_html":
        diff_parts.append("write_html")
    if tokens_applied:
        diff_parts.append("tokens=" + ",".join(f"{t['name']}:{t['value']}" for t in tokens_applied))
    if reason:
        diff_parts.append(f"reason={reason}")
    if summary:
        text = summary
    elif cmd == "undo":
        text = extra or f"撤销修订 → rev {revision}"
    elif replaced and replaced.get("id"):
        text = f"应用修订 rev {revision}：锚点 {replaced['id']} 已更新"
    elif tokens_applied:
        text = "应用修订 rev %d：%d 个 CSS token 已更新" % (revision, len(tokens_applied))
    else:
        text = f"应用修订 rev {revision}"
    return {
        "project": str(project),
        "target_id": (replaced or {}).get("id", "") or "",
        "action": cmd if cmd in ("apply", "undo") else "apply",
        "revision": revision,
        "summary": text,
        "diff_summary": "; ".join(diff_parts) or ("undo" if cmd == "undo" else "patch applied"),
    }


# ----------------------------------------------------------------- apply ----

def apply_ops(
    project: Path | str,
    *,
    ops: list | tuple,
    entry_html: str = "",
    base_revision: int | None = None,
    source_digest: str | None = None,
    operation_id: str = "",
    project_id: str = "",
    reason: str = "",
    summary: str = "",
    notify_url: str = "",
    timeout: float = 2.0,
    strict_digest: bool = False,
) -> dict:
    """统一写内核（CLI 与 Studio 共用）：锁 → 校验 → 前像 → WAL → 原子替换 → 新修订。"""
    proj = _project_dir(str(project))
    op_id = str(operation_id or "").strip()
    norm_ops = normalize_ops(ops)
    html_hint = str(entry_html or "").strip().replace("\\", "/")
    # 预解析入口取得稳定锁名；真正的严格读取在锁内重新执行
    pre_pj = read_project_meta(proj)
    _abs0, rel0 = _resolve_html(proj, pre_pj, html_hint)
    digest_expected = str(source_digest).strip().lower() if source_digest is not None else ""
    if strict_digest and not digest_expected:
        raise PatchError("MISSING_SOURCE_DIGEST", "写请求必须携带 source_digest (SHA-256)")
    req_sig = _request_hash({
        "kind": "apply", "project_id": str(project_id or ""), "entry_html": rel0,
        "base_revision": base_revision, "source_digest": digest_expected,
        "ops": norm_ops, "reason": reason or "", "summary": summary or "",
    })
    with target_lock(proj, rel0):
        if op_id:
            prev = _load_receipt(proj, op_id)
            if prev is not None:
                if prev.get("request_hash") and prev.get("request_hash") != req_sig:
                    payload = _conflict_payload(
                        "apply", proj, rel0, base_revision, int(prev.get("revision") or 0), "",
                        code="OPERATION_ID_CONFLICT", project_id=str(project_id or ""),
                        detail="相同 operation_id 被用于不同的写请求，已拒绝", hint="更换 operation_id")
                    raise PatchConflict("OPERATION_ID_CONFLICT", payload)
                replay = dict(prev)
                replay["ok"] = True
                replay["replayed"] = True
                replay["idempotent_replay"] = True
                replay["replay_operation_id"] = op_id
                return replay
        pj = read_project_meta(proj)
        current = _current_revision_strict(pj)
        html_abs, rel, original, raw, current_digest = _read_html_strict(proj, pj, rel0)
        if base_revision is not None:
            try:
                base_rev_int = int(base_revision)
            except (TypeError, ValueError):
                raise PatchError("BAD_REVISION", f"base_revision 非法: {base_revision!r}")
            if base_rev_int != current:
                _raise_conflict("apply", proj, rel, base_rev_int, current, current_digest,
                                code="REVISION_CONFLICT", project_id=str(project_id or ""))
        if digest_expected:
            if digest_expected != current_digest:
                _raise_conflict("apply", proj, rel, base_revision if base_revision is not None else current,
                                current, current_digest, code="SOURCE_DIGEST_CONFLICT",
                                project_id=str(project_id or ""), expected_digest=digest_expected)
        elif strict_digest:
            raise PatchError("MISSING_SOURCE_DIGEST", "写请求必须携带 source_digest (SHA-256)")
        text, replaced, tokens_applied, ops_applied = _apply_ops_to_text(original, norm_ops)
        if text == original:
            raise PatchError("NO_CHANGE", "补丁前后内容一致，未写入", "检查替换内容或 token 值")
        new_bytes = text.encode("utf-8")
        if len(new_bytes) > MAX_HTML_BYTES:
            raise PatchError("HTML_TOO_LARGE", f"写入后 HTML 超过 {MAX_HTML_BYTES} 字节上限")
        new_revision = current + 1
        pj_new = dict(pj)
        pj_new["revision"] = new_revision
        cp_path = _save_checkpoint(proj, current, original, rel, pj,
                                   reason=reason, source_digest=current_digest)
        tx_id = f"tx_apply_{time.time_ns()}"
        _commit_files(proj, html_abs, rel, text, pj_new, original, pj,
                      tx_id=tx_id, operation_id=op_id, project_id=str(project_id or ""),
                      kind="apply")
        new_digest = sha256_text(text)
        _append_history(proj, {
            "format": HISTORY_FORMAT, "kind": "apply",
            "revision": new_revision, "previous_revision": current,
            "restored_revision": None, "operation_id": op_id,
            "project_id": str(project_id or ""), "entry_html": rel,
            "source_digest": new_digest, "previous_digest": current_digest,
            "bytes": len(new_bytes), "reason": reason or "", "summary": summary or "",
            "created_at": _now_iso(),
        })
        payload = {
            "ok": True, "cmd": "apply", "project": str(proj),
            "project_id": str(project_id or ""),
            "revision": new_revision, "previousRevision": current,
            "htmlPath": rel, "entry_html": rel,
            "source_digest": new_digest, "previous_digest": current_digest,
            "checkpoint": cp_path.relative_to(proj).as_posix(),
            "replaced": replaced, "tokensApplied": tokens_applied,
            "ops_applied": ops_applied, "reason": reason or "",
            "summary": summary or "",
            "bytesBefore": len(original.encode("utf-8")),
            "bytesAfter": len(new_bytes),
            "operation_id": op_id, "saved": True, "request_hash": req_sig,
        }
        if notify_url:
            payload["notify"] = _notify(
                notify_url,
                _notify_payload(proj, "apply", new_revision, replaced, tokens_applied, reason, summary),
                timeout=timeout,
            )
        else:
            payload["notify"] = {"attempted": False}
        if op_id:
            _save_receipt(proj, op_id, payload)
        return payload

def cmd_apply(args) -> int:
    project = _project_dir(args.project)
    tokens = _parse_tokens(args.set_token)
    replace_id = (args.replace_id or "").strip()
    replace_mode = None
    for mode in ("html", "html_file", "text"):
        if getattr(args, mode) is not None:
            if replace_mode:
                raise PatchError("USAGE", "只能指定 --html / --html-file / --text 之一")
            replace_mode = mode
    if replace_id and not replace_mode:
        raise PatchError("USAGE", "--replace-id 需要搭配 --html / --html-file / --text")
    if replace_mode and not replace_id:
        raise PatchError("USAGE", "--html / --html-file / --text 需要搭配 --replace-id")
    if not replace_id and not tokens:
        raise PatchError("NOTHING_TO_APPLY", "至少提供 --replace-id（含替换内容）或 --set-token",
                         "例如 --replace-id hero --text '新标题' 或 --set-token primary=#2563eb")
    if args.reason and args.reason not in ("gate_failure_rework", "aesthetic_refinement"):
        raise PatchError("BAD_REASON", args.reason,
                         "--reason 仅支持 gate_failure_rework | aesthetic_refinement")

    ops: list[dict] = []
    if replace_id:
        if replace_mode in ("html", "html_file"):
            if replace_mode == "html":
                snippet = args.html
                if snippet is None:
                    raise PatchError("USAGE", "--html 需要 HTML 片段字符串")
            else:
                src = Path(args.html_file).expanduser()
                if not src.is_absolute():
                    src = project / src
                if not src.is_file():
                    raise PatchError("SNIPPET_NOT_FOUND", str(src),
                                     "--html-file 指向存在的 HTML 片段文件")
                snippet = src.read_text(encoding="utf-8-sig")
            ops.append({"op": "replace_anchor", "anchor_id": replace_id,
                        "mode": "html", "value": snippet})
        else:
            if args.text is None:
                raise PatchError("USAGE", "--text 需要文本字符串")
            ops.append({"op": "replace_anchor", "anchor_id": replace_id,
                        "mode": "text", "value": args.text})
    for name, value in tokens:
        ops.append({"op": "set_token", "name": name, "value": value})

    try:
        payload = apply_ops(
            project,
            ops=ops,
            entry_html=getattr(args, "html_path", "") or "",
            base_revision=args.if_revision,
            source_digest=None,
            operation_id="",
            reason=args.reason or "",
            notify_url=args.notify_review or "",
            timeout=getattr(args, "timeout", 2.0),
            strict_digest=False,
        )
    except PatchConflict as exc:
        contract.emit_json(exc.payload)
        return EXIT_CONFLICT
    contract.emit_json(payload)
    return EXIT_OK


# ------------------------------------------------------------------ undo ----

def undo_history(
    project: Path | str,
    *,
    steps: int = 1,
    entry_html: str = "",
    base_revision: int | None = None,
    source_digest: str | None = None,
    operation_id: str = "",
    project_id: str = "",
    notify_url: str = "",
    timeout: float = 2.0,
    strict_digest: bool = False,
) -> dict:
    """统一撤销内核：生成新的递增修订号，内容恢复到历史快照（线性不可篡改历史）。"""
    proj = _project_dir(str(project))
    try:
        steps_int = int(steps)
    except (TypeError, ValueError):
        raise PatchError("BAD_STEPS", str(steps), "--steps 必须为正整数")
    if steps_int < 1:
        raise PatchError("BAD_STEPS", str(steps), "--steps 必须为正整数")
    op_id = str(operation_id or "").strip()
    html_hint = str(entry_html or "").strip().replace("\\", "/")
    pre_pj = read_project_meta(proj)
    _abs0, rel0 = _resolve_html(proj, pre_pj, html_hint)
    digest_expected = str(source_digest).strip().lower() if source_digest is not None else ""
    if strict_digest and not digest_expected:
        raise PatchError("MISSING_SOURCE_DIGEST", "撤销请求必须携带 source_digest (SHA-256)")
    req_sig = _request_hash({
        "kind": "undo", "project_id": str(project_id or ""), "entry_html": rel0,
        "base_revision": base_revision, "source_digest": digest_expected,
        "steps": steps_int,
    })
    with target_lock(proj, rel0):
        if op_id:
            prev = _load_receipt(proj, op_id)
            if prev is not None:
                if prev.get("request_hash") and prev.get("request_hash") != req_sig:
                    payload = _conflict_payload(
                        "undo", proj, rel0, base_revision, int(prev.get("revision") or 0), "",
                        code="OPERATION_ID_CONFLICT", project_id=str(project_id or ""),
                        detail="相同 operation_id 被用于不同的撤销请求", hint="更换 operation_id")
                    raise PatchConflict("OPERATION_ID_CONFLICT", payload)
                replay = dict(prev)
                replay["ok"] = True
                replay["replayed"] = True
                replay["idempotent_replay"] = True
                replay["replay_operation_id"] = op_id
                return replay
        pj = read_project_meta(proj)
        current = _current_revision_strict(pj)
        html_abs, rel, original, raw, current_digest = _read_html_strict(proj, pj, rel0)
        if base_revision is not None:
            try:
                base_rev_int = int(base_revision)
            except (TypeError, ValueError):
                raise PatchError("BAD_REVISION", f"base_revision 非法: {base_revision!r}")
            if base_rev_int != current:
                _raise_conflict("undo", proj, rel, base_rev_int, current, current_digest,
                                code="REVISION_CONFLICT", project_id=str(project_id or ""))
        if digest_expected:
            if digest_expected != current_digest:
                _raise_conflict("undo", proj, rel,
                                base_revision if base_revision is not None else current,
                                current, current_digest, code="SOURCE_DIGEST_CONFLICT",
                                project_id=str(project_id or ""), expected_digest=digest_expected)
        elif strict_digest:
            raise PatchError("MISSING_SOURCE_DIGEST", "撤销请求必须携带 source_digest (SHA-256)")

        target_content_rev = current - steps_int
        if target_content_rev < 0:
            raise PatchError("NO_CHECKPOINT", f"当前 revision={current}，无法回滚 {steps_int} 步",
                             "减少 --steps 或检查 revision")
        snap = load_history_snapshot(proj, target_content_rev, rel)
        restored_text = snap["htmlContent"]
        if not isinstance(restored_text, str):
            raise PatchError("HISTORY_UNREADABLE", str(snap.get("source") or ""),
                             "历史快照内容不可读；原稿未被修改")
        new_revision = current + 1
        pj_new = dict(pj)
        pj_new["revision"] = new_revision
        # 当前状态落盘为快照 rev_{current}，供线性历史继续撤销；随后写新修订
        cp_path = _save_checkpoint(proj, current, original, rel, pj,
                                   reason="undo", source_digest=current_digest)
        tx_id = f"tx_undo_{time.time_ns()}"
        _commit_files(proj, html_abs, rel, restored_text, pj_new, original, pj,
                      tx_id=tx_id, operation_id=op_id, project_id=str(project_id or ""),
                      kind="undo")
        new_digest = sha256_text(restored_text)
        _append_history(proj, {
            "format": HISTORY_FORMAT, "kind": "undo",
            "revision": new_revision, "previous_revision": current,
            "restored_revision": target_content_rev,
            "restored_from": snap.get("source") or "",
            "operation_id": op_id, "project_id": str(project_id or ""),
            "entry_html": rel, "source_digest": new_digest,
            "previous_digest": current_digest,
            "bytes": len(restored_text.encode("utf-8")),
            "reason": "undo",
            "summary": f"撤销 {steps_int} 步：rev {current} → rev {new_revision}（内容恢复到 rev {target_content_rev}）",
            "created_at": _now_iso(),
        })
        payload = {
            "ok": True, "cmd": "undo", "project": str(proj),
            "project_id": str(project_id or ""),
            "revision": new_revision, "previousRevision": current,
            "steps": steps_int, "restoredRevision": target_content_rev,
            "htmlPath": rel, "entry_html": rel,
            "restoredFrom": snap.get("source") or "",
            "source_digest": new_digest, "previous_digest": current_digest,
            "checkpoint": cp_path.relative_to(proj).as_posix(),
            "operation_id": op_id, "saved": True, "request_hash": req_sig,
            "bytesBefore": len(original.encode("utf-8")),
            "bytesAfter": len(restored_text.encode("utf-8")),
        }
        if notify_url:
            summary = f"撤销 {steps_int} 步：rev {current} → rev {new_revision}（内容恢复到 rev {target_content_rev}）"
            payload["notify"] = _notify(
                notify_url,
                {
                    "project": str(proj), "target_id": "", "action": "undo",
                    "revision": new_revision, "summary": summary,
                    "diff_summary": f"restoredFrom={payload['restoredFrom']}; html={rel}",
                },
                timeout=timeout,
            )
        else:
            payload["notify"] = {"attempted": False}
        if op_id:
            _save_receipt(proj, op_id, payload)
        return payload


def cmd_undo(args) -> int:
    project = _project_dir(args.project)
    try:
        payload = undo_history(
            project,
            steps=int(args.steps),
            base_revision=args.if_revision,
            notify_url=args.notify_review or "",
            timeout=getattr(args, "timeout", 2.0),
            strict_digest=False,
        )
    except PatchConflict as exc:
        contract.emit_json(exc.payload)
        return EXIT_CONFLICT
    contract.emit_json(payload)
    return EXIT_OK


# -------------------------------------------------------------- recovery ----

def _wal_validate(project: Path, path: Path) -> dict:
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, UnicodeError) as exc:
        raise PatchError("UNRECOGNIZED_WAL", f"{path.name}: {exc}")
    if not isinstance(raw, dict) or raw.get("format") != WAL_FORMAT:
        raise PatchError("UNRECOGNIZED_WAL", f"{path.name}: 未知格式")
    before = raw.get("before")
    if not isinstance(before, dict) or not isinstance(before.get("htmlContent"), str):
        raise PatchError("UNRECOGNIZED_WAL", f"{path.name}: 缺少前像 htmlContent")
    rel = raw.get("html_path")
    if not isinstance(rel, str) or not rel.strip():
        raise PatchError("UNRECOGNIZED_WAL", f"{path.name}: 缺少 html_path")
    hp = (project / rel).resolve()
    try:
        hp.relative_to(project.resolve())
    except ValueError:
        raise PatchError("UNRECOGNIZED_WAL", f"{path.name}: html_path 越界")
    pj_before = before.get("projectJson")
    if not isinstance(pj_before, dict):
        raise PatchError("UNRECOGNIZED_WAL", f"{path.name}: 缺少前像 projectJson")
    return raw


def recover_project(project: Path | str) -> dict:
    """启动恢复：处理遗留 WAL 回滚前像；无法识别的 WAL/旧历史保留只读备份。"""
    proj = Path(str(project)).resolve()
    result: dict = {"ok": True, "recovered": [], "warnings": [], "backups": [],
                    "unrecognized_history": False}
    if not proj.is_dir():
        result["ok"] = False
        result["error"] = "PROJECT_NOT_FOUND"
        return result
    has_wal = _wal_dir(proj).is_dir()
    has_cp = _checkpoint_dir(proj).is_dir()
    has_legacy = (proj / ".artboard_checkpoints").is_dir()
    if not (has_wal or has_cp or has_legacy):
        return result
    with target_lock(proj, "*"):
        if has_wal:
            for path in sorted(_wal_dir(proj).glob("*.json")):
                try:
                    wal = _wal_validate(proj, path)
                except PatchError as exc:
                    dest = _readonly_backup(proj, path, f"unrecognized_wal_{path.stem}")
                    result["warnings"].append({
                        "code": "UNRECOGNIZED_WAL", "wal": path.name,
                        "message": exc.detail or exc.code,
                        "backup": str(dest),
                    })
                    if str(dest) not in result["backups"]:
                        result["backups"].append(str(dest))
                    continue
                before = wal["before"]
                rel = str(wal["html_path"]).replace("\\", "/")
                html_abs = (proj / rel).resolve()
                html_abs.parent.mkdir(parents=True, exist_ok=True)
                _atomic_write_bytes(html_abs, before["htmlContent"].encode("utf-8"))
                _write_project_json(proj, before["projectJson"])
                done_dir = _wal_dir(proj) / "done"
                done_dir.mkdir(parents=True, exist_ok=True)
                archived = done_dir / path.name
                try:
                    if archived.exists():
                        archived.unlink()
                    os.replace(path, archived)
                except OSError:
                    pass
                result["recovered"].append({
                    "wal": path.name,
                    "kind": wal.get("kind") or "",
                    "html_path": rel,
                    "restored_revision": before.get("revision"),
                    "restored_digest": before.get("htmlDigest") or sha256_text(before["htmlContent"]),
                })
        if has_cp:
            bad_cp = False
            for cp_path in sorted(_checkpoint_dir(proj).glob("rev_*.json")):
                try:
                    _read_snapshot_on_copy(proj, cp_path)
                except PatchError as exc:
                    bad_cp = True
                    result["warnings"].append({
                        "code": "UNRECOGNIZED_HISTORY", "file": cp_path.name,
                        "message": exc.detail or exc.code,
                    })
            if bad_cp:
                dest = _readonly_backup(proj, _checkpoint_dir(proj), "unrecognized_history")
                result["unrecognized_history"] = True
                if str(dest) not in result["backups"]:
                    result["backups"].append(str(dest))
        if has_legacy:
            legacy_dir = proj / ".artboard_checkpoints"
            bad_legacy = False
            try:
                entries = list(legacy_dir.iterdir())
            except OSError:
                entries = []
            for p in entries:
                if p.is_file() and not re.fullmatch(r"rev_\d{4}\.html", p.name):
                    bad_legacy = True
                    break
                if p.is_dir():
                    bad_legacy = True
                    break
            if bad_legacy:
                result["unrecognized_history"] = True
                result["warnings"].append({
                    "code": "UNRECOGNIZED_LEGACY_HISTORY",
                    "message": "旧历史目录含无法识别的文件/子目录；已保留只读备份，原稿未被修改",
                })
                dest = _readonly_backup(proj, legacy_dir, "unrecognized_legacy_history")
                if str(dest) not in result["backups"]:
                    result["backups"].append(str(dest))
    return result


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="patch.py", description="artboard 修订补丁引擎（乐观锁/锚点替换/回滚）")
    sub = p.add_subparsers(dest="cmd", required=True)

    st = sub.add_parser("status", help="查看 revision / data-ab-id 锚点 / CSS 变量 / 快照数")
    st.add_argument("--project", required=True, help="工程目录")
    st.add_argument("--html-path", default="", help="相对工程目录的 HTML 路径（可选）")

    ap = sub.add_parser("apply", help="应用锚点替换 / CSS token 修订（乐观锁 + checkpoint）")
    ap.add_argument("--project", required=True, help="工程目录")
    ap.add_argument("--html-path", default="", help="相对工程目录的 HTML 路径（默认 src/index.html）")
    ap.add_argument("--if-revision", dest="if_revision", type=int, default=None,
                    help="乐观锁：与当前 revision 不一致则退出码 4")
    ap.add_argument("--replace-id", dest="replace_id", default="", help="data-ab-id 锚点 id")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--html", default=None, help="替换整个锚点标签的 HTML 片段")
    g.add_argument("--html-file", dest="html_file", default=None, help="从文件读取 HTML 片段")
    g.add_argument("--text", default=None, help="仅替换锚点标签内部文本（保留外层标签并转义）")
    ap.add_argument("--set-token", dest="set_token", action="append", default=[], metavar="NAME=VALUE",
                    help="CSS custom property 赋值，可重复（name 可带或不带 --）")
    ap.add_argument("--reason", default="", help="gate_failure_rework | aesthetic_refinement")
    ap.add_argument("--notify-review", dest="notify_review", default="", help="审片台事件通知 URL")
    ap.add_argument("--timeout", type=float, default=2.0, help="通知短超时秒数（默认 2s）")

    un = sub.add_parser("undo", help="按 checkpoint 确定性回滚")
    un.add_argument("--project", required=True, help="工程目录")
    un.add_argument("--steps", type=int, default=1, help="回滚步数（默认 1）")
    un.add_argument("--if-revision", dest="if_revision", type=int, default=None,
                    help="乐观锁：与当前 revision 不一致则退出码 4")
    un.add_argument("--notify-review", dest="notify_review", default="", help="审片台事件通知 URL")
    un.add_argument("--timeout", type=float, default=2.0, help="通知短超时秒数（默认 2s）")
    return p


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    raw = list(sys.argv[1:] if argv is None else argv)
    handled, rest, flags = contract.prehandle_argv(
        raw, script="patch.py", schema=PATCH_SCHEMA, example=PATCH_EXAMPLE)
    if handled is not None:
        return handled
    contract.set_brief(bool(flags.get("brief")))
    parser = build_parser()
    args = parser.parse_args(rest)
    try:
        if args.cmd == "status":
            return cmd_status(args)
        if args.cmd == "apply":
            return cmd_apply(args)
        if args.cmd == "undo":
            return cmd_undo(args)
        raise PatchError("USAGE", args.cmd or "", "使用 status / apply / undo")
    except PatchConflict as exc:
        contract.emit_json(exc.payload)
        return EXIT_CONFLICT
    except PatchError as exc:
        data = {"ok": False, "cmd": args.cmd, "error": exc.code,
                "detail": exc.detail, "hint": exc.hint}
        contract.emit_json(data)
        return exc.exit_code


if __name__ == "__main__":
    sys.exit(main())
