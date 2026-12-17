# -*- coding: utf-8 -*-
"""Artboard 修订补丁引擎：乐观锁 + data-ab-id 语义锚点原位替换 + 单步/多步回滚。

核心约定：
- `<project>/project.json` 维护整数 `revision`（缺失按 0）；每次成功写入递增 1。
- 写入前在 `<project>/.artboard/checkpoints/rev_NNNN.json` 落盘轻量快照
  （含当时的 project.json 与 HTML 原文），因此回滚是确定性的。
- `--if-revision N` 与实际 revision 不一致时拒绝写入，退出码 4：
  {"ok": false, "error": "REVISION_CONFLICT", "expected": N, "actual": M}
- `--replace-id <id> --html|--html-file` 替换带 `data-ab-id="<id>"` 的完整标签；
  扫描同名标签配对（含同名嵌套），不使用脆弱单层正则截断。
- `--replace-id <id> --text <str>` 仅替换该锚点标签的内部文本（保留外层标签，文本做 HTML 转义）。
- `--set-token name=value` 原位替换 CSS custom property `--name: value;`；不存在时注入 `:root`。
- `--notify-review <url>` 短超时 POST 事件通知，失败不阻断本地写入。
- 支持 `--schema` / `--example` / `--brief`。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html as _html
import json
import os
import re
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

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
                       "replaced": "object|null", "tokensApplied": "list", "notify": "object"},
        },
        "undo": {
            "usage": "undo --project <dir> [--steps 1] [--if-revision N] [--notify-review <url>] [--brief]",
            "output": {"ok": "bool", "revision": "int", "previousRevision": "int", "steps": "int",
                       "restoredFrom": "str", "htmlPath": "str", "notify": "object"},
        },
    },
    "checkpoints": "<project>/.artboard/checkpoints/rev_NNNN.json",
    "conflict": {"exit_code": 4, "body": {"ok": False, "error": "REVISION_CONFLICT",
                                           "expected": "int", "actual": "int"}},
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
    "conflict_response": {"ok": False, "error": "REVISION_CONFLICT", "expected": 1, "actual": 2},
    "notes": "apply 前自动落盘 rev_{current}.json；成功后 revision+1；undo 恢复目标快照并将 revision 设为目标值。",
}


class PatchError(Exception):
    def __init__(self, code: str, detail: str = "", hint: str = "", exit_code: int = EXIT_USAGE):
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.hint = hint
        self.exit_code = exit_code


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


def _write_project_json(project: Path, data: dict) -> None:
    path = project / "project.json"
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    _atomic_write_text(path, text)


def _project_dir(raw: str) -> Path:
    p = Path(raw).expanduser().resolve()
    if not p.is_dir():
        raise PatchError("PROJECT_NOT_FOUND", str(p), "--project 需为存在的工作目录")
    return p


def _current_revision(pj: dict) -> int:
    rev = pj.get("revision", 0)
    if isinstance(rev, bool):
        return 0
    if isinstance(rev, int):
        return rev if rev >= 0 else 0
    try:
        return max(0, int(str(rev).strip()))
    except (TypeError, ValueError):
        return 0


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
    return project / ".artboard" / "checkpoints" / f"rev_{revision:04d}.json"


def _list_checkpoints(project: Path) -> list[Path]:
    cp_dir = project / ".artboard" / "checkpoints"
    if not cp_dir.is_dir():
        return []
    return sorted(cp_dir.glob("rev_*.json"))


def _conflict(cmd: str, project: Path, expected: int, actual: int):
    contract.emit_json({"ok": False, "cmd": cmd, "error": "REVISION_CONFLICT",
                        "expected": expected, "actual": actual,
                        "project": str(project), "revision": actual,
                        "hint": "重新运行 status 获取最新 revision 后再提交补丁"})
    return EXIT_CONFLICT


def _check_revision(project: Path, pj: dict, if_revision):
    current = _current_revision(pj)
    if if_revision is not None and int(if_revision) != current:
        return current, _conflict("apply", project, int(if_revision), current)
    return current, None


def _with_revision_conflict_for_undo(cmd, project, pj, if_revision):
    current = _current_revision(pj)
    if if_revision is not None and int(if_revision) != current:
        contract.emit_json({"ok": False, "cmd": cmd, "error": "REVISION_CONFLICT",
                            "expected": int(if_revision), "actual": current,
                            "project": str(project), "revision": current,
                            "hint": "重新运行 status 获取最新 revision 后再 undo"})
        return current, EXIT_CONFLICT
    return current, None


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
    pj = _read_json(project / "project.json", {})
    if not isinstance(pj, dict):
        raise PatchError("BAD_JSON", "project.json 顶层须为对象")
    revision = _current_revision(pj)
    try:
        html_file, rel = _resolve_html(project, pj, getattr(args, "html_path", "") or "")
        text = html_file.read_text(encoding="utf-8", errors="replace")
    except PatchError as exc:
        if exc.code == "NO_HTML":
            rel, text = "", ""
        else:
            raise
    anchors = _scan_anchors(text) if text else []
    tokens = _scan_tokens(text) if text else {}
    cps = [str(p.relative_to(project / ".artboard" / "checkpoints")).replace("\\", "/") for p in _list_checkpoints(project)]
    contract.emit_json({
        "ok": True, "cmd": "status", "project": str(project), "revision": revision,
        "htmlPath": rel, "anchors": anchors, "anchorIds": [a["id"] for a in anchors],
        "tokens": tokens, "snapshotCount": len(cps), "snapshots": cps,
        "checkpointDir": str(project / ".artboard" / "checkpoints"),
    })
    return EXIT_OK


# ----------------------------------------------------------------- apply ----

def cmd_apply(args) -> int:
    project = _project_dir(args.project)
    pj = _read_json(project / "project.json", {})
    if not isinstance(pj, dict):
        raise PatchError("BAD_JSON", "project.json 顶层须为对象")
    current = _current_revision(pj)
    if args.if_revision is not None and int(args.if_revision) != current:
        return _conflict("apply", project, int(args.if_revision), current)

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

    html_file, rel = _resolve_html(project, pj, args.html_path or "")
    original = html_file.read_text(encoding="utf-8")
    text = original

    # 预先取替换内容（--html-file 读文件；--text 转义）
    snippet = None
    if replace_mode == "html":
        snippet = args.html
        if snippet is None:
            raise PatchError("USAGE", "--html 需要 HTML 片段字符串")
    elif replace_mode == "html_file":
        src = Path(args.html_file).expanduser()
        if not src.is_absolute():
            src = project / src
        if not src.is_file():
            raise PatchError("SNIPPET_NOT_FOUND", str(src), "--html-file 指向存在的 HTML 片段文件")
        snippet = src.read_text(encoding="utf-8-sig")
    elif replace_mode == "text":
        snippet = None
        if args.text is None:
            raise PatchError("USAGE", "--text 需要文本字符串")

    replaced = None
    if replace_id:
        info = _find_anchor(text, replace_id)
        if info is None:
            raise PatchError("ANCHOR_NOT_FOUND", f'data-ab-id="{replace_id}" 未找到',
                             "运行 status 查看可用 anchorIds")
        if replace_mode in ("html", "html_file"):
            new_text = text[:info["start"]] + snippet + text[info["end"]:]
            replaced = {"id": replace_id, "mode": "html", "tag": info["tag"],
                        "oldLength": info["end"] - info["start"], "newLength": len(snippet)}
        else:
            if info["self_closing"]:
                raise PatchError("VOID_ANCHOR_TEXT", f'data-ab-id="{replace_id}" 是自闭合/空元素，无法用 --text 替换内文',
                                 "改用 --html 提供完整标签")
            escaped = _html.escape(args.text, quote=False)
            new_text = (text[:info["open_end"]] + escaped + text[info["close_start"]:])
            replaced = {"id": replace_id, "mode": "text", "tag": info["tag"],
                        "oldLength": info["end"] - info["start"], "newLength": len(new_text) - (info["end"] - info["start"])}
        text = new_text

    tokens_applied = []
    for name, value in tokens:
        text, action = _apply_token(text, name, value)
        tokens_applied.append({"name": name, "value": value, "action": action})

    if text == original:
        raise PatchError("NO_CHANGE", "补丁前后内容一致，未写入", "检查替换内容或 token 值")

    # 写入前 checkpoint 快照（保存当前 revision 状态）
    cp_dir = project / ".artboard" / "checkpoints"
    cp_dir.mkdir(parents=True, exist_ok=True)
    cp_path = _checkpoint_path(project, current)
    snapshot = {
        "format": "artboard.patch.checkpoint.v1",
        "revision": current,
        "createdAt": _dt.datetime.now().isoformat(timespec="seconds"),
        "reason": args.reason or "",
        "htmlPath": rel,
        "htmlContent": original,
        "projectJson": pj,
    }
    _atomic_write_text(cp_path, json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")

    # 写入 HTML，递增 revision 并写回 project.json
    _atomic_write_text(html_file, text)
    new_revision = current + 1
    pj_new = dict(pj)
    pj_new["revision"] = new_revision
    _write_project_json(project, pj_new)

    payload = {
        "ok": True, "cmd": "apply", "project": str(project), "revision": new_revision,
        "previousRevision": current, "htmlPath": rel,
        "checkpoint": cp_path.relative_to(project).as_posix(),
        "replaced": replaced, "tokensApplied": tokens_applied, "reason": args.reason or "",
        "bytesBefore": len(original.encode("utf-8")), "bytesAfter": len(text.encode("utf-8")),
    }
    if args.notify_review:
        diff_parts = []
        if replaced:
            diff_parts.append(f"replace-id={replace_id}({replaced.get('mode')})")
        if tokens_applied:
            diff_parts.append("tokens=" + ",".join(f"{t['name']}:{t['value']}" for t in tokens_applied))
        if args.reason:
            diff_parts.append(f"reason={args.reason}")
        if replace_id:
            summary = f"应用修订 rev {new_revision}：锚点 {replace_id} 已更新"
        elif tokens_applied:
            summary = "应用修订 rev %d：%d 个 CSS token 已更新" % (new_revision, len(tokens_applied))
        else:
            summary = f"应用修订 rev {new_revision}"
        # 与审阅台 POST /api/agent-event 字段结构一致（ts/event_id 由服务端补齐）
        notify_body = {
            "project": str(project),
            "target_id": replace_id or "",
            "action": "apply",
            "revision": new_revision,
            "summary": summary,
            "diff_summary": "; ".join(diff_parts) or "patch applied",
        }
        payload["notify"] = _notify(args.notify_review, notify_body,
                                    timeout=getattr(args, "timeout", 2.0))
    else:
        payload["notify"] = {"attempted": False}
    contract.emit_json(payload)
    return EXIT_OK


# ------------------------------------------------------------------ undo ----

def cmd_undo(args) -> int:
    project = _project_dir(args.project)
    pj = _read_json(project / "project.json", {})
    if not isinstance(pj, dict):
        raise PatchError("BAD_JSON", "project.json 顶层须为对象")
    current = _current_revision(pj)
    if args.if_revision is not None and int(args.if_revision) != current:
        return _conflict_undo(project, int(args.if_revision), current)
    steps = int(args.steps)
    if steps < 1:
        raise PatchError("BAD_STEPS", str(args.steps), "--steps 必须为正整数")
    target = current - steps
    if target < 0:
        raise PatchError("NO_CHECKPOINT", f"当前 revision={current}，无法回滚 {steps} 步",
                         "减少 --steps 或检查 revision")
    cp_path = _checkpoint_path(project, target)
    if not cp_path.is_file():
        raise PatchError("NO_CHECKPOINT", str(cp_path.relative_to(project).as_posix()),
                         "目标 revision 无快照；只能回滚到曾落盘检查点的版本")
    snap = _read_json(cp_path, None)
    if not isinstance(snap, dict) or "htmlContent" not in snap:
        raise PatchError("BAD_CHECKPOINT", cp_path.name, "检查点文件损坏")

    rel = snap.get("htmlPath") or ""
    if not rel:
        raise PatchError("BAD_CHECKPOINT", cp_path.name, "检查点缺少 htmlPath")
    html_path = (project / rel).resolve()
    try:
        html_path.relative_to(project.resolve())
    except ValueError:
        raise PatchError("BAD_CHECKPOINT", cp_path.name, "检查点 htmlPath 越界")

    _atomic_write_text(html_path, snap.get("htmlContent", ""))
    snap_pj = snap.get("projectJson")
    if not isinstance(snap_pj, dict):
        snap_pj = dict(pj)
    restored_pj = dict(snap_pj)
    restored_pj["revision"] = target
    _write_project_json(project, restored_pj)

    payload = {
        "ok": True, "cmd": "undo", "project": str(project),
        "revision": target, "previousRevision": current, "steps": steps,
        "htmlPath": rel, "restoredFrom": cp_path.relative_to(project).as_posix(),
    }
    if args.notify_review:
        # 与审阅台 POST /api/agent-event 字段结构一致（ts/event_id 由服务端补齐）
        notify_body = {
            "project": str(project),
            "target_id": "",
            "action": "undo",
            "revision": target,
            "summary": f"撤销 {steps} 步：rev {current} → {target}",
            "diff_summary": f"restoredFrom={payload['restoredFrom']}; html={rel}",
        }
        payload["notify"] = _notify(args.notify_review, notify_body,
                                    timeout=getattr(args, "timeout", 2.0))
    else:
        payload["notify"] = {"attempted": False}
    contract.emit_json(payload)
    return EXIT_OK


def _conflict_undo(project: Path, expected: int, actual: int) -> int:
    contract.emit_json({"ok": False, "cmd": "undo", "error": "REVISION_CONFLICT",
                        "expected": expected, "actual": actual,
                        "project": str(project), "revision": actual,
                        "hint": "重新运行 status 获取最新 revision 后再 undo"})
    return EXIT_CONFLICT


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
    except PatchError as exc:
        data = {"ok": False, "cmd": args.cmd, "error": exc.code,
                "detail": exc.detail, "hint": exc.hint}
        # 冲突响应在 helper 中已输出；此处只处理常规 PatchError
        contract.emit_json(data)
        return exc.exit_code


if __name__ == "__main__":
    sys.exit(main())
