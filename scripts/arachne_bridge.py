# -*- coding: utf-8 -*-
"""Arachne 3D 进程外 CLI 桥接器（Artboard ACL-1.0 / Arachne GPL-3.0-only）。

协议边界：
- 本文件为纯 Python 独立编写，不复制、不链接、不导入任何 Arachne 源码；
- 与 Arachne 的交互仅限 subprocess 进程外调用本机 `arachne` 可执行文件；
- 未安装 Arachne 时绝不阻断 Artboard：退出码 2 + error=ARACHNE_NOT_INSTALLED，
  并提示降级到 scripts/three_studio.py / tools/material-viewer / references/depth-3d.md。

子命令：
  probe    探测本机 arachne 可执行文件、来源与版本；缺失返回 ok:true, available:false, fallback:true
  run      arachne studio run --spec ... --out-dir ... --brief -> pngs/exrs/arcd/revision
  material arachne material set ... --set k=v [--if-revision N] [--out png]
  compare  arachne view --compare-materials ...

全部子命令支持 --schema / --example / --brief。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import _cli_contract as contract  # noqa: E402

FALLBACK_TOOLS = ["scripts/three_studio.py", "tools/material-viewer", "references/depth-3d.md"]
FALLBACK_HINT = (
    "Arachne 未安装：可降级使用 scripts/three_studio.py（离线 Three.js 3D）、"
    "tools/material-viewer（Web 3D 分层材质预览）或 references/depth-3d.md（分层材质方法）；"
    "安装后设置 ARTBOARD_ARACHNE_CLI / ARACHNE_BIN，或放置 artboard-tools/arachne.exe、"
    "arachne/target/release/arachne.exe。"
)

SCHEMA = {
    "name": "arachne_bridge.py",
    "description": "Arachne 3D 原生 Rust CLI 进程外桥接器（纯子进程调用，无源码拷贝）",
    "protocol": {
        "artboard_license": "ACL-1.0",
        "arachne_license": "GPL-3.0-only",
        "boundary": "进程外 CLI 子进程调用；严禁复制/链接/导入 Arachne 源码",
    },
    "flags": ["--schema", "--example", "--brief"],
    "subcommands": {
        "probe": {
            "usage": "probe [--brief]",
            "output": {"ok": "bool", "available": "bool", "path": "str", "source": "str",
                       "version": "str", "fallback": "bool", "fallbackTools": "list[str]"},
        },
        "route": {
            "usage": "route --task <desc> [--needs-path-trace] [--needs-uv-paint] [--needs-modeling] [--needs-multi-slot] [--needs-cad-export] [--brief]",
            "output": {"ok": "bool", "engine": "three_studio|arachne", "reason": "str",
                       "arachneAvailable": "bool", "installCmd": "str", "fallbackEngine": "str"},
        },
        "inspect": {
            "usage": "inspect --project <id_or_arcd> [--layer <name>] [--timeout 60] [--dry-run] [--brief]",
            "output": {"ok": "bool", "revision": "int|null", "slots": "list", "layers": "list", "receipt": "dict|null"},
        },
        "preview": {
            "usage": "preview --project <id_or_arcd> [--all-slots] [--channel all|color|roughness|metallic|normal] [--size 512] --output <dir> [--timeout 120] [--dry-run] [--brief]",
            "output": {"ok": "bool", "output": "str", "pngs": "list", "receipt": "dict|null"},
        },
        "run": {
            "usage": "run --spec <json_or_file> [--out-dir assets/3d] [--timeout 180] [--dry-run] [--brief]",
            "args": {"--spec": "JSON 字符串或 JSON 文件路径（必填）", "--out-dir": "输出目录，默认 assets/3d",
                     "--timeout": "子进程超时秒数，默认 180", "--dry-run": "只打印计划命令不执行",
                     "--brief": "紧凑 JSON 输出，并透传 --brief 给 arachne studio run"},
            "output": {"pngs": "list", "exrs": "list", "arcd": "str", "revision": "int|null"},
            "exit_codes": {"0": "成功", "2": "ARACHNE_NOT_INSTALLED 或参数错误", "其他": "透传 arachne 退出码"},
        },
        "material": {
            "usage": "material --project <.arcd> --target <part> --set k=v [--set ...] [--if-revision N] [--out <png>] [--dry-run] [--brief]",
            "args": {"--project": "arcd 工程路径", "--target": "目标部件", "--set": "可重复的 k=v",
                     "--if-revision": "乐观锁修订号", "--out": "可选 PNG 输出", "--dry-run": "仅打印命令",
                     "--brief": "紧凑输出并透传 --brief 给 arachne material set"},
            "output": {"revision": "int|null", "pngs": "list", "out": "str|null"},
            "exit_codes": {"0": "成功", "2": "ARACHNE_NOT_INSTALLED 或参数错误", "4": "REVISION_CONFLICT"},
        },
        "compare": {
            "usage": "compare --project <.arcd> --variants <str> [--out <png>] [--dry-run] [--brief]",
            "args": {"--project": "arcd 工程路径", "--variants": "变体串", "--out": "可选 PNG 输出",
                     "--dry-run": "仅打印命令", "--brief": "紧凑输出并透传 --brief 给 arachne view"},
            "output": {"pngs": "list", "out": "str|null", "revision": "int|null"},
            "exit_codes": {"0": "成功", "2": "ARACHNE_NOT_INSTALLED 或参数错误", "其他": "透传 arachne 退出码"},
        },
    },
    "not_installed": {"exit_code": 2, "error": "ARACHNE_NOT_INSTALLED", "fallback": True,
                      "fallbackTools": FALLBACK_TOOLS},
}

EXAMPLE = {
    "command": "python scripts/arachne_bridge.py probe",
    "examples": [
        "python scripts/arachne_bridge.py probe --brief",
        "python scripts/arachne_bridge.py run --spec '{\"object\":\"card\",\"material\":\"holo\"}' --out-dir assets/3d --brief",
        "python scripts/arachne_bridge.py run --spec assets/3d/spec.json --timeout 180",
        "python scripts/arachne_bridge.py material --project assets/3d/card.arcd --target front --set foil=gold --if-revision 3 --out assets/3d/front.png",
        "python scripts/arachne_bridge.py compare --project assets/3d/card.arcd --variants holo,foil,matte --out assets/3d/compare.png",
    ],
    "not_installed_example": {"ok": False, "error": "ARACHNE_NOT_INSTALLED", "fallback": True,
                              "exit_code": 2},
}


def _discover():
    try:
        from _runtime import discover
        entry = discover().get("arachne_cli") or {}
    except Exception:
        entry = {}
    return {"path": entry.get("path") or "", "source": entry.get("source") or "auto",
            "available": bool(entry.get("available"))}


def _probe_version(path: str) -> str:
    if not path:
        return ""
    try:
        r = subprocess.run([path, "--version"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=5)
        if r.returncode == 0:
            out = (r.stdout or r.stderr or "").strip().splitlines()
            return out[0].strip()[:120] if out else ""
    except Exception:
        pass
    return ""


def cmd_probe() -> int:
    d = _discover()
    available = d["available"]
    version = _probe_version(d["path"]) if available else ""
    data = {
        "ok": True,
        "cmd": "probe",
        "available": available,
        "path": d["path"],
        "source": d["source"],
        "version": version,
        "fallback": not available,
        "fallbackTools": FALLBACK_TOOLS,
        "hint": "Arachne CLI 已就绪" if available else FALLBACK_HINT,
    }
    contract.emit_json(data)
    return 0


def _not_installed(cmd: str) -> int:
    contract.emit_json({
        "ok": False, "cmd": cmd, "error": "ARACHNE_NOT_INSTALLED",
        "available": False, "fallback": True,
        "fallbackTools": FALLBACK_TOOLS, "hint": FALLBACK_HINT,
    })
    return 2


def _run_cli(command: list[str], timeout: int):
    try:
        r = subprocess.run(command, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        return r.returncode, r.stdout or "", r.stderr or "", None
    except subprocess.TimeoutExpired as exc:
        return (124,
                (exc.stdout or "") if isinstance(exc.stdout, str) else "",
                (exc.stderr or "") if isinstance(exc.stderr, str) else "",
                "TIMEOUT")
    except FileNotFoundError:
        return 2, "", "", "ARACHNE_NOT_INSTALLED"
    except OSError as exc:
        return 2, "", str(exc), "ARACHNE_EXEC_ERROR"


def _parse_receipt(stdout: str) -> dict:
    s = (stdout or "").strip()
    if not s:
        return {}
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
        return {"data": obj}
    except ValueError:
        pass
    for line in reversed(s.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    return obj
            except ValueError:
                continue
    return {}


def _pick(receipt: dict, *names, default=None):
    for n in names:
        if isinstance(receipt, dict) and n in receipt and receipt[n] is not None:
            return receipt[n]
    if isinstance(receipt, dict):
        for sub in ("data", "result", "receipt", "output"):
            inner = receipt.get(sub)
            if isinstance(inner, dict):
                for n in names:
                    if n in inner and inner[n] is not None:
                        return inner[n]
    return default


def _receipt_error(receipt: dict) -> str:
    if not isinstance(receipt, dict):
        return ""
    err = receipt.get("error")
    if isinstance(err, str):
        return err
    if isinstance(err, dict):
        return str(err.get("code") or err.get("error") or err.get("message") or "")
    code = receipt.get("code")
    if isinstance(code, str) and receipt.get("ok") is False:
        return code
    for sub in ("data", "result", "receipt"):
        inner = receipt.get(sub)
        if isinstance(inner, dict):
            e = _receipt_error(inner)
            if e:
                return e
    return ""


def _tail(text: str, limit: int = 400) -> str:
    text = (text or "").strip()
    return text[-limit:] if len(text) > limit else text


def _command_error(cmd: str, rc: int, receipt: dict, stdout: str, stderr: str, extra: dict | None = None):
    data = {"ok": False, "cmd": cmd, "error": _receipt_error(receipt) or "ARACHNE_CLI_ERROR",
            "returncode": rc, "stderr": _tail(stderr), "stdout": _tail(stdout),
            "receipt": receipt or None}
    if extra:
        data.update(extra)
    contract.emit_json(data)
    return rc


def _spec_payload(spec: str, tmp_holder: list):
    """把 --spec 的 JSON 字符串或文件路径解析为可传给 arachne 的文件路径。"""
    if os.path.isfile(spec):
        return os.path.abspath(spec), None
    try:
        parsed = json.loads(spec)
    except ValueError:
        return None, {"ok": False, "cmd": "run", "error": "BAD_SPEC",
                      "hint": "--spec 需为合法 JSON 字符串或存在的 JSON 文件路径"}
    if not isinstance(parsed, (dict, list)):
        return None, {"ok": False, "cmd": "run", "error": "BAD_SPEC",
                      "hint": "--spec JSON 顶层须为对象或数组"}
    fd, path = tempfile.mkstemp(prefix="arachne_spec_", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(parsed, f, ensure_ascii=False)
    tmp_holder.append(path)
    return path, None


def cmd_run(args, brief_flag: bool) -> int:
    d = _discover()
    if not d["available"]:
        return _not_installed("run")
    tmp_holder: list[str] = []
    try:
        spec_path, err = _spec_payload(args.spec, tmp_holder)
        if err:
            contract.emit_json(err)
            return 2
        out_dir = args.out_dir
        command = [d["path"], "studio", "run", "--spec", spec_path, "--out-dir", out_dir, "--brief"]
        if args.dry_run:
            contract.emit_json({"ok": True, "cmd": "run", "dryRun": True, "installed": True,
                                "available": True, "command": command, "outDir": out_dir,
                                "timeout": args.timeout})
            return 0
        os.makedirs(out_dir, exist_ok=True)
        rc, stdout, stderr, exc = _run_cli(command, args.timeout)
        receipt = _parse_receipt(stdout)
        if exc == "TIMEOUT":
            contract.emit_json({"ok": False, "cmd": "run", "error": "ARACHNE_TIMEOUT",
                                "timeout": args.timeout, "stderr": _tail(stderr)})
            return 124
        if exc == "ARACHNE_NOT_INSTALLED":
            return _not_installed("run")
        if rc != 0:
            return _command_error("run", rc, receipt, stdout, stderr)
        err_code = _receipt_error(receipt)
        if err_code:
            return _command_error("run", 1, receipt, stdout, stderr)
        pngs = _pick(receipt, "pngs", "png", "images", default=[])
        exrs = _pick(receipt, "exrs", "exr", default=[])
        arcd = _pick(receipt, "arcd", "project", default="")
        revision = _pick(receipt, "revision", "rev", default=None)
        if not isinstance(pngs, list):
            pngs = [pngs] if pngs else []
        if not isinstance(exrs, list):
            exrs = [exrs] if exrs else []
        contract.emit_json({"ok": True, "cmd": "run", "returncode": 0, "available": True,
                            "pngs": pngs, "exrs": exrs, "arcd": arcd, "revision": revision,
                            "outDir": out_dir, "receipt": receipt or None})
        return 0
    finally:
        for p in tmp_holder:
            try:
                os.unlink(p)
            except OSError:
                pass


def cmd_material(args, brief_flag: bool) -> int:
    d = _discover()
    if not d["available"]:
        return _not_installed("material")
    sets = list(args.set or [])
    if not sets:
        contract.emit_json({"ok": False, "cmd": "material", "error": "USAGE",
                            "hint": "至少提供一个 --set k=v（可重复）"})
        return 2
    for kv in sets:
        k, sep, _v = kv.partition("=")
        if not sep or not k.strip():
            contract.emit_json({"ok": False, "cmd": "material", "error": "BAD_SET",
                                "detail": kv, "hint": "--set 需要 k=v 形式"})
            return 2
    command = [d["path"], "material", "set", "--project", args.project, "--target", args.target]
    for kv in sets:
        command.extend(["--set", kv])
    if args.if_revision is not None:
        command.extend(["--if-revision", str(args.if_revision)])
    if args.out:
        command.extend(["--out", args.out])
    if brief_flag:
        command.append("--brief")
    if args.dry_run:
        contract.emit_json({"ok": True, "cmd": "material", "dryRun": True, "installed": True,
                            "available": True, "command": command,
                            "ifRevision": args.if_revision})
        return 0
    rc, stdout, stderr, exc = _run_cli(command, args.timeout)
    receipt = _parse_receipt(stdout)
    if exc == "TIMEOUT":
        contract.emit_json({"ok": False, "cmd": "material", "error": "ARACHNE_TIMEOUT",
                            "timeout": args.timeout, "stderr": _tail(stderr)})
        return 124
    if exc == "ARACHNE_NOT_INSTALLED":
        return _not_installed("material")
    err_code = _receipt_error(receipt)
    if rc == 4 or err_code == "REVISION_CONFLICT":
        actual = _pick(receipt, "actual", "current_revision", "currentRevision", "revision", default=None)
        contract.emit_json({"ok": False, "cmd": "material", "error": "REVISION_CONFLICT",
                            "expected": args.if_revision, "actual": actual,
                            "returncode": rc, "receipt": receipt or None,
                            "stderr": _tail(stderr)})
        return 4
    if rc != 0:
        return _command_error("material", rc, receipt, stdout, stderr)
    if err_code:
        return _command_error("material", 1, receipt, stdout, stderr)
    revision = _pick(receipt, "revision", "rev", default=None)
    pngs = _pick(receipt, "pngs", "png", "images", default=[])
    out = _pick(receipt, "out", "output", "png", default=args.out)
    if not isinstance(pngs, list):
        pngs = [pngs] if pngs else []
    contract.emit_json({"ok": True, "cmd": "material", "returncode": 0, "available": True,
                        "revision": revision, "pngs": pngs, "out": out,
                        "target": args.target, "sets": sets, "receipt": receipt or None})
    return 0


def cmd_compare(args, brief_flag: bool) -> int:
    d = _discover()
    if not d["available"]:
        return _not_installed("compare")
    command = [d["path"], "view", "--compare-materials",
               "--project", args.project, "--variants", args.variants]
    if args.out:
        command.extend(["--out", args.out])
    if brief_flag:
        command.append("--brief")
    if args.dry_run:
        contract.emit_json({"ok": True, "cmd": "compare", "dryRun": True, "installed": True,
                            "available": True, "command": command,
                            "variants": args.variants})
        return 0
    rc, stdout, stderr, exc = _run_cli(command, args.timeout)
    receipt = _parse_receipt(stdout)
    if exc == "TIMEOUT":
        contract.emit_json({"ok": False, "cmd": "compare", "error": "ARACHNE_TIMEOUT",
                            "timeout": args.timeout, "stderr": _tail(stderr)})
        return 124
    if exc == "ARACHNE_NOT_INSTALLED":
        return _not_installed("compare")
    if rc != 0:
        return _command_error("compare", rc, receipt, stdout, stderr)
    if _receipt_error(receipt):
        return _command_error("compare", 1, receipt, stdout, stderr)
    pngs = _pick(receipt, "pngs", "png", "images", default=[])
    out = _pick(receipt, "out", "output", "png", default=args.out)
    revision = _pick(receipt, "revision", "rev", default=None)
    if not isinstance(pngs, list):
        pngs = [pngs] if pngs else []
    contract.emit_json({"ok": True, "cmd": "compare", "returncode": 0, "available": True,
                        "pngs": pngs, "out": out, "revision": revision,
                        "variants": args.variants, "receipt": receipt or None})
    return 0


ARACHNE_ESCALATION_KEYWORDS = (
    "路径追踪", "path trace", "path-trace", "pathtrace", "oidn", "降噪",
    "udim", "uv 展开", "uv展开", "uv unwrap", "uv 打包",
    "pbr 涂装", "表面涂装", "分层涂装", "曲面贴花", "decal",
    "多材质槽", "multi-slot", "多纹理集", "arcd", ".arcd",
    "网格建模", "mesh modeling", "step", "iges", "工业建模", "cad",
    "多材质对比", "compare-materials",
)


def cmd_route(args) -> int:
    d = _discover()
    task = str(args.task or "").strip()
    low = task.lower()
    reasons: list[str] = []
    if args.needs_path_trace:
        reasons.append("需要原生路径追踪 / OIDN 降噪")
    if args.needs_uv_paint:
        reasons.append("需要 UV / UDIM 分层 PBR 表面涂装或曲面贴花")
    if args.needs_modeling:
        reasons.append("需要原生 3D 网格建模")
    if args.needs_multi_slot:
        reasons.append("需要多材质槽 / .arcd 可编辑工程协作")
    if args.needs_cad_export:
        reasons.append("需要 STEP / IGES 工程格式导出")
    if not reasons and task:
        matched = [kw for kw in ARACHNE_ESCALATION_KEYWORDS if kw in low]
        if matched:
            reasons.append(f"命中高阶 3D 需求特征（{', '.join(matched[:3])}）")

    needs_arachne = bool(reasons)
    if not needs_arachne:
        contract.emit_json({
            "ok": True,
            "cmd": "route",
            "engine": "three_studio",
            "reason": "常规 3D 渲染/材质预览/视频同轨默认优先使用 Artboard 内置离线 Three.js（three_studio.py）",
            "arachneAvailable": d["available"],
            "fallbackEngine": "three_studio",
            "installCmd": "python scripts/setup_arachne.py",
        })
        return 0

    if d["available"]:
        contract.emit_json({
            "ok": True,
            "cmd": "route",
            "engine": "arachne",
            "reason": "；".join(reasons) + "（超出内置 Three.js 实时光栅能力，优先升级 Arachne 3D CLI）",
            "arachneAvailable": True,
            "path": d["path"],
            "fallbackEngine": "three_studio",
            "installCmd": "python scripts/setup_arachne.py",
        })
        return 0

    contract.emit_json({
        "ok": True,
        "cmd": "route",
        "engine": "three_studio",
        "preferredEngine": "arachne",
        "reason": "；".join(reasons) + "（建议升级 Arachne 3D CLI，但本机尚未安装；已自动降级回 three_studio.py）",
        "arachneAvailable": False,
        "fallback": True,
        "fallbackEngine": "three_studio",
        "installCmd": "python scripts/setup_arachne.py",
        "hint": "可在 Artboard Studio「设置 → 环境与路径」点击「Arachne 3D CLI 一键下载」，或运行 python scripts/setup_arachne.py",
    })
    return 0


def cmd_inspect(args, brief_flag: bool) -> int:
    d = _discover()
    if not d["available"]:
        return _not_installed("inspect")
    command = [d["path"], "material", "inspect", "--project", args.project, "--json"]
    if args.layer:
        command.extend(["--layer", args.layer])
    if brief_flag:
        command.append("--brief")
    if args.dry_run:
        contract.emit_json({"ok": True, "cmd": "inspect", "dryRun": True, "installed": True,
                            "available": True, "command": command})
        return 0
    rc, stdout, stderr, exc = _run_cli(command, args.timeout)
    receipt = _parse_receipt(stdout)
    if exc == "TIMEOUT":
        contract.emit_json({"ok": False, "cmd": "inspect", "error": "ARACHNE_TIMEOUT",
                            "timeout": args.timeout, "stderr": _tail(stderr)})
        return 124
    if exc == "ARACHNE_NOT_INSTALLED":
        return _not_installed("inspect")
    if rc != 0:
        return _command_error("inspect", rc, receipt, stdout, stderr)
    if _receipt_error(receipt):
        return _command_error("inspect", 1, receipt, stdout, stderr)
    contract.emit_json({
        "ok": True,
        "cmd": "inspect",
        "returncode": 0,
        "available": True,
        "revision": _pick(receipt, "revision", "rev", default=None),
        "slots": _pick(receipt, "slots", "material_slots", default=[]),
        "layers": _pick(receipt, "layers", default=[]),
        "receipt": receipt or None,
    })
    return 0


def cmd_preview(args, brief_flag: bool) -> int:
    d = _discover()
    if not d["available"]:
        return _not_installed("preview")
    command = [d["path"], "material", "preview", "--project", args.project]
    if args.all_slots:
        command.append("--all-slots")
    if args.channel:
        command.extend(["--channel", args.channel])
    if args.size:
        command.extend(["--size", str(args.size)])
    if args.output:
        command.extend(["--output", args.output])
    if brief_flag:
        command.append("--brief")
    if args.dry_run:
        contract.emit_json({"ok": True, "cmd": "preview", "dryRun": True, "installed": True,
                            "available": True, "command": command, "output": args.output})
        return 0
    rc, stdout, stderr, exc = _run_cli(command, args.timeout)
    receipt = _parse_receipt(stdout)
    if exc == "TIMEOUT":
        contract.emit_json({"ok": False, "cmd": "preview", "error": "ARACHNE_TIMEOUT",
                            "timeout": args.timeout, "stderr": _tail(stderr)})
        return 124
    if exc == "ARACHNE_NOT_INSTALLED":
        return _not_installed("preview")
    if rc != 0:
        return _command_error("preview", rc, receipt, stdout, stderr)
    if _receipt_error(receipt):
        return _command_error("preview", 1, receipt, stdout, stderr)
    pngs = _pick(receipt, "pngs", "png", "images", "files", default=[])
    if not isinstance(pngs, list):
        pngs = [pngs] if pngs else []
    contract.emit_json({
        "ok": True,
        "cmd": "preview",
        "returncode": 0,
        "available": True,
        "output": args.output,
        "pngs": pngs,
        "receipt": receipt or None,
    })
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="arachne_bridge.py",
        description="Arachne 3D 进程外 CLI 桥接（纯子进程调用；缺失可优雅降级）")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("probe", help="探测本机 arachne 可执行文件/来源/版本")
    sp.add_argument("--brief", action="store_true", help="紧凑 JSON 输出")
    sroute = sub.add_parser("route", help="判定 3D 路由：默认 three_studio，特殊需求升级 arachne")
    sroute.add_argument("--task", default="", help="3D 需求描述")
    sroute.add_argument("--needs-path-trace", action="store_true", help="需要路径追踪 / OIDN 降噪")
    sroute.add_argument("--needs-uv-paint", action="store_true", help="需要 UV/UDIM 分层 PBR 涂装或贴花")
    sroute.add_argument("--needs-modeling", action="store_true", help="需要原生网格建模")
    sroute.add_argument("--needs-multi-slot", action="store_true", help="需要多材质槽 / .arcd 人机协同工程")
    sroute.add_argument("--needs-cad-export", action="store_true", help="需要 STEP/IGES 导出")
    sroute.add_argument("--brief", action="store_true", help="紧凑 JSON 输出")
    si = sub.add_parser("inspect", help="arachne material inspect 封装（读取图层可编辑性与最新 revision）")
    si.add_argument("--project", required=True, help=".arcd 工程路径或工程 ID")
    si.add_argument("--layer", default="", help="可选图层名称")
    si.add_argument("--timeout", type=int, default=60, help="超时秒数（默认 60）")
    si.add_argument("--dry-run", action="store_true", help="只打印计划命令")
    si.add_argument("--brief", action="store_true", help="紧凑输出")
    spv = sub.add_parser("preview", help="arachne material preview 封装（导出多槽/多通道预览图）")
    spv.add_argument("--project", required=True, help=".arcd 工程路径或工程 ID")
    spv.add_argument("--all-slots", action="store_true", help="导出全部材质槽")
    spv.add_argument("--channel", default="all", help="通道：all/color/roughness/metallic/normal")
    spv.add_argument("--size", type=int, default=512, help="预览图尺寸（默认 512）")
    spv.add_argument("--output", required=True, help="输出目录或前缀")
    spv.add_argument("--timeout", type=int, default=120, help="超时秒数（默认 120）")
    spv.add_argument("--dry-run", action="store_true", help="只打印计划命令")
    spv.add_argument("--brief", action="store_true", help="紧凑输出")
    sr = sub.add_parser("run", help="arachne studio run 封装")
    sr.add_argument("--spec", required=True, help="JSON 字符串或 JSON 文件路径")
    sr.add_argument("--out-dir", default="assets/3d", help="输出目录（默认 assets/3d）")
    sr.add_argument("--timeout", type=int, default=180, help="超时秒数（默认 180）")
    sr.add_argument("--dry-run", action="store_true", help="只打印计划命令")
    sr.add_argument("--brief", action="store_true", help="紧凑输出")
    sm = sub.add_parser("material", help="arachne material set 封装")
    sm.add_argument("--project", required=True, help=".arcd 工程路径")
    sm.add_argument("--target", required=True, help="目标部件")
    sm.add_argument("--set", action="append", default=[], metavar="k=v", help="可重复的材质键值")
    sm.add_argument("--if-revision", type=int, default=None, dest="if_revision", help="乐观锁修订号")
    sm.add_argument("--out", default="", help="可选 PNG 输出")
    sm.add_argument("--timeout", type=int, default=180, help="超时秒数")
    sm.add_argument("--dry-run", action="store_true", help="只打印计划命令")
    sm.add_argument("--brief", action="store_true", help="紧凑输出")
    sc = sub.add_parser("compare", help="arachne view --compare-materials 封装")
    sc.add_argument("--project", required=True, help=".arcd 工程路径")
    sc.add_argument("--variants", required=True, help="变体串")
    sc.add_argument("--out", default="", help="可选 PNG 输出")
    sc.add_argument("--timeout", type=int, default=180, help="超时秒数")
    sc.add_argument("--dry-run", action="store_true", help="只打印计划命令")
    sc.add_argument("--brief", action="store_true", help="紧凑输出")
    return p


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    raw = list(sys.argv[1:] if argv is None else argv)
    handled, rest, flags = contract.prehandle_argv(
        raw, script="arachne_bridge.py", schema=SCHEMA, example=EXAMPLE)
    if handled is not None:
        return handled
    brief_flag = bool(flags.get("brief"))
    contract.set_brief(brief_flag)
    parser = build_parser()
    args = parser.parse_args(rest)
    if args.cmd == "probe":
        return cmd_probe()
    if args.cmd == "route":
        return cmd_route(args)
    if args.cmd == "inspect":
        return cmd_inspect(args, brief_flag)
    if args.cmd == "preview":
        return cmd_preview(args, brief_flag)
    if args.cmd == "run":
        return cmd_run(args, brief_flag)
    if args.cmd == "material":
        return cmd_material(args, brief_flag)
    if args.cmd == "compare":
        return cmd_compare(args, brief_flag)
    return 2


if __name__ == "__main__":
    sys.exit(main())
