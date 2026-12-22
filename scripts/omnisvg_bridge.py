# -*- coding: utf-8 -*-
"""OmniSVG 可选高配矢量引擎桥接（本地 GPU / 远端端点；未启用或失败时回退 Artboard 原生矢量管线）。

子命令：
  probe     只读探测开关、路径、Python、GPU 提示与远端 URL 格式（绝不下载/加载权重）
  route     按任务类型返回优先引擎决策（omnisvg | artboard_native + 回退原因）
  generate  调用 OmniSVG 生成 SVG（local 子进程 / endpoint HTTP），安全清洗后原子写入 --out

全部子命令支持 --schema / --example / --brief，stdout 仅输出单行 JSON。
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import _cli_contract as contract  # noqa: E402
import _config as c  # noqa: E402
import _runtime as runtime  # noqa: E402

FALLBACK_ENGINE = "artboard_native"
NATIVE_PIPELINE = ["agent", "references/vector-drawing.md", "scripts/vector_ornaments.py", "scripts/svg_painter.py"]
ROUTE_TASKS = ("icon", "ornament", "illustration", "text_to_svg", "image_to_svg")
GENERATE_TASKS = ("text-to-svg", "image-to-svg")
SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
DEFAULT_VIEWBOX = "0 0 1024 1024"
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
_SVG_RE = re.compile(r"<svg\b[\s\S]*?</svg\s*>", re.IGNORECASE)
_DANGEROUS_URL_PREFIXES = ("javascript:", "vbscript:", "data:text/html")

SCHEMA = {
    "name": "omnisvg_bridge.py",
    "description": "OmniSVG 可选高配矢量引擎桥接（默认关闭；未启用/未就绪/失败自动回退 Artboard 原生矢量管线）",
    "flags": ["--schema", "--example", "--brief"],
    "subcommands": {
        "probe": {
            "usage": "probe [--check-endpoint] [--brief]",
            "args": {"--check-endpoint": "仅 endpoint 模式：做一次短超时 HTTP 可达性检查（设置页「检测状态」用）"},
            "output": {"ok": "bool", "enabled": "bool", "mode": "local|endpoint", "available": "bool",
                       "status": "disabled|ready|needs_config|fallback", "ready_reason": "str",
                       "fallback": "artboard_native", "model_size": "4B|8B", "repo_dir": "str",
                       "weight_path": "str", "python": "str", "endpoint": "str",
                       "hardware_hint": "str"},
        },
        "route": {
            "usage": "route --task icon|ornament|illustration|text_to_svg|image_to_svg [--brief]",
            "output": {"ok": "bool", "task": "str", "engine": "omnisvg|artboard_native",
                       "fallback": "artboard_native", "reason": "str"},
        },
        "generate": {
            "usage": "generate --task text-to-svg|image-to-svg (--prompt <text> | --image <path>) --out <svg> "
                     "[--num-candidates N] [--timeout S] [--strict-omnisvg] [--brief]",
            "args": {"--task": "text-to-svg 或 image-to-svg", "--prompt": "text-to-svg 提示词",
                     "--image": "image-to-svg 输入图片路径", "--out": "输出 SVG 路径（原子写入）",
                     "--num-candidates": "候选数量 1..16（默认 1）", "--timeout": "推理超时秒数（默认 300）",
                     "--strict-omnisvg": "未就绪/失败时返回错误码 2 而非自动回退"},
            "output": {"ok": "bool", "used_engine": "omnisvg|fallback_required", "fallback": "artboard_native",
                       "out": "str", "path_count": "int", "stats": "object", "sanitized": "object"},
            "exit_codes": {"0": "成功（或非严格模式返回 fallback_required）", "2": "参数错误 / --strict-omnisvg 失败"},
        },
    },
    "security": {"svg_cleanup": "XML 验真 + 根节点必为 <svg> + 剥离 <script> 与 on* 事件属性 + 危险 URL 清理 + "
                                "补齐 xmlns/viewBox；绝不自动下载权重、绝不加载模型权重"},
}

EXAMPLE = {
    "command": "python scripts/omnisvg_bridge.py probe",
    "examples": [
        "python scripts/omnisvg_bridge.py probe --brief",
        "python scripts/omnisvg_bridge.py route --task illustration --brief",
        "python scripts/omnisvg_bridge.py generate --task text-to-svg --prompt \"lantern festival icon\" --out assets/icon.svg --num-candidates 2",
        "python scripts/omnisvg_bridge.py generate --task image-to-svg --image refs/sketch.png --out assets/vector.svg --timeout 600",
        "python scripts/omnisvg_bridge.py generate --task text-to-svg --prompt \"badge\" --out assets/badge.svg --strict-omnisvg",
    ],
    "fallback_example": {"ok": True, "used_engine": "fallback_required", "fallback": "artboard_native",
                         "reason": "未启用（默认关闭）：矢量绘制走 Artboard 原生 Agent + 知识库 + SVG 工具"},
    "strict_not_ready_example": {"ok": False, "error": "OMNISVG_NOT_READY", "fallback": "artboard_native",
                                 "exit_code": 2},
}


class OmniSvgError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code = code
        self.detail = detail or code


def _emit(data: dict) -> None:
    contract.emit_json(data)


def _tail(text: str, limit: int = 400) -> str:
    text = (text or "").strip()
    return text[-limit:] if len(text) > limit else text


def _local_name(tag) -> str:
    if not isinstance(tag, str):
        return ""
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    if ":" in tag:
        return tag.rsplit(":", 1)[1]
    return tag


def _parse_len(value):
    if value is None:
        return None
    m = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(?:px)?\s*$", str(value))
    if not m:
        return None
    try:
        num = float(m.group(1))
    except ValueError:
        return None
    if num <= 0:
        return None
    return int(num) if num.is_integer() else round(num, 3)


def _clean_tree(element: ET.Element, info: dict) -> None:
    for child in list(element):
        if _local_name(child.tag).lower() == "script":
            element.remove(child)
            info["scripts_removed"] += 1
            continue
        _clean_tree(child, info)
    for name in list(element.attrib):
        local = _local_name(name)
        low = local.lower()
        if low.startswith("on"):
            del element.attrib[name]
            info["handlers_removed"] += 1
            continue
        compact = re.sub(r"\s+", "", str(element.attrib.get(name) or "")).lower()
        if low in ("href", "src", "action", "formaction", "poster") and compact.startswith(_DANGEROUS_URL_PREFIXES):
            del element.attrib[name]
            info["unsafe_urls_removed"] += 1
            continue
        if low == "style" and ("javascript:" in compact or "expression(" in compact or "behavior:" in compact):
            del element.attrib[name]
            info["unsafe_urls_removed"] += 1


def sanitize_svg(raw_text: str) -> tuple:
    """校验 XML/<svg> 根、清洗危险内容、补齐 xmlns/viewBox，返回 (svg_text, stats, clean_info)。"""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise OmniSvgError("SVG_NOT_FOUND", "输出为空或未包含 SVG 文本")
    match = _SVG_RE.search(raw_text)
    if not match:
        raise OmniSvgError("SVG_NOT_FOUND", "输出中未找到 <svg>...</svg>")
    text = re.sub(r"<!DOCTYPE[^>]*>", "", match.group(0), flags=re.IGNORECASE)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise OmniSvgError("INVALID_SVG_XML", f"SVG XML 解析失败: {exc}")
    if _local_name(root.tag).lower() != "svg":
        raise OmniSvgError("INVALID_SVG_ROOT", f"XML 根元素不是 <svg>: {root.tag}")
    info = {"scripts_removed": 0, "handlers_removed": 0, "unsafe_urls_removed": 0,
            "xmlns_added": False, "viewbox_added": False, "default_viewbox": False}
    _clean_tree(root, info)
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", XLINK_NS)
    if root.tag == "svg" and not root.attrib.get("xmlns"):
        root.set("xmlns", SVG_NS)
        info["xmlns_added"] = True
    if not (root.attrib.get("viewBox") or root.attrib.get("viewbox")):
        width = _parse_len(root.attrib.get("width"))
        height = _parse_len(root.attrib.get("height"))
        if width and height:
            view_box = f"0 0 {width} {height}"
        else:
            view_box = DEFAULT_VIEWBOX
            info["default_viewbox"] = True
        root.set("viewBox", view_box)
        info["viewbox_added"] = True
    elif "viewBox" not in root.attrib:
        root.attrib["viewBox"] = root.attrib.pop("viewbox")
    serialized = ET.tostring(root, encoding="unicode")
    head = serialized.split(">", 1)[0]
    if "xmlns=" not in head:
        serialized = serialized.replace("<svg", f'<svg xmlns="{SVG_NS}"', 1)
        info["xmlns_added"] = True
    svg_text = '<?xml version="1.0" encoding="UTF-8"?>\n' + serialized + "\n"
    try:
        verify = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        raise OmniSvgError("INVALID_SVG_XML", f"清洗后 XML 校验失败: {exc}")
    if _local_name(verify.tag).lower() != "svg":
        raise OmniSvgError("INVALID_SVG_ROOT", "清洗后根元素不是 <svg>")
    counts: dict = {}
    for el in verify.iter():
        if not isinstance(el.tag, str):
            continue
        name = _local_name(el.tag).lower()
        counts[name] = counts.get(name, 0) + 1
    stats = {
        "path_count": counts.get("path", 0),
        "shape_count": sum(counts.get(k, 0) for k in ("path", "rect", "circle", "ellipse", "line", "polyline", "polygon")),
        "element_count": sum(counts.values()),
        "group_count": counts.get("g", 0),
        "viewBox": str(verify.attrib.get("viewBox") or ""),
        "width": str(verify.attrib.get("width") or ""),
        "height": str(verify.attrib.get("height") or ""),
        "bytes": len(svg_text.encode("utf-8")),
    }
    return svg_text, stats, info


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def cmd_probe(args) -> int:
    data = runtime.probe_omnisvg(check_endpoint=bool(getattr(args, "check_endpoint", False)))
    data["cmd"] = "probe"
    _emit(data)
    return 0


def cmd_route(args) -> int:
    task = str(args.task or "").strip()
    if task not in ROUTE_TASKS:
        _emit({"ok": False, "cmd": "route", "error": "BAD_TASK", "task": task,
               "hint": f"--task 需为 {' / '.join(ROUTE_TASKS)} 之一"})
        return 2
    probe = runtime.probe_omnisvg(check_endpoint=False)
    available = bool(probe.get("available"))
    engine = "omnisvg" if available else FALLBACK_ENGINE
    if available:
        reason = f"OmniSVG 已启用且探测就绪（{probe.get('mode')} 模式），矢量绘制优先调用 OmniSVG"
        recommended = ('python scripts/omnisvg_bridge.py generate --task text-to-svg --prompt "..." --out <svg_path>')
    else:
        reason = str(probe.get("ready_reason") or "OmniSVG 未就绪，回退 Artboard 原生矢量管线")
        recommended = "原生 Agent + 知识库 + scripts/vector_ornaments.py 确定性 SVG 工具"
    _emit({
        "ok": True,
        "cmd": "route",
        "task": task,
        "engine": engine,
        "selected_engine": engine,
        "fallback": FALLBACK_ENGINE,
        "fallback_reason": "" if available else reason,
        "reason": reason,
        "enabled": bool(probe.get("enabled")),
        "available": available,
        "status": probe.get("status"),
        "mode": probe.get("mode"),
        "model_size": probe.get("model_size"),
        "native_pipeline": NATIVE_PIPELINE,
        "recommended_cli": recommended,
    })
    return 0


def _run_local(probe: dict, task: str, prompt: str, image_path: str, num_candidates: int, timeout: float) -> tuple:
    repo_dir = str(probe.get("repo_dir") or "")
    weight_path = str(probe.get("weight_path") or "")
    python_path = str(probe.get("python") or "")
    model_size = str(probe.get("model_size") or "4B")
    inference = os.path.join(repo_dir, "inference.py")
    if not python_path or not os.path.isfile(python_path):
        raise OmniSvgError("OMNISVG_PYTHON_MISSING", "OmniSVG Python 解释器不可用")
    if not os.path.isfile(inference):
        raise OmniSvgError("OMNISVG_INFERENCE_MISSING", "OmniSVG 仓库缺少 inference.py")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    with tempfile.TemporaryDirectory(prefix="omnisvg_gen_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        if task == "text-to-svg":
            tmp_input = tmp_root / "input.txt"
            tmp_input.write_text((prompt or "").strip() + "\n", encoding="utf-8")
        else:
            suffix = Path(image_path).suffix.lower() or ".png"
            tmp_input = tmp_root / ("input" + suffix)
            shutil.copy2(image_path, tmp_input)
        tmp_out = tmp_root / "out"
        tmp_out.mkdir(parents=True, exist_ok=True)
        command = [
            python_path, inference, "--task", task, "--input", str(tmp_input),
            "--output", str(tmp_out), "--model-size", model_size,
            "--weight-path", weight_path, "--num-candidates", str(num_candidates),
        ]
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        try:
            proc = subprocess.run(
                command, cwd=repo_dir, env=env, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=timeout, creationflags=creationflags,
            )
        except subprocess.TimeoutExpired:
            raise OmniSvgError("OMNISVG_TIMEOUT", f"本地推理超过 {timeout:g} 秒未完成")
        except OSError as exc:
            raise OmniSvgError("OMNISVG_LOCAL_EXEC_FAILED", f"无法启动本地推理：{exc}")
        if proc.returncode != 0:
            detail = _tail(proc.stderr) or _tail(proc.stdout) or f"exit {proc.returncode}"
            raise OmniSvgError("OMNISVG_LOCAL_FAILED", f"推理进程退出码 {proc.returncode}：{detail}")
        candidates = sorted(
            (p for p in tmp_out.rglob("*.svg") if p.is_file()),
            key=lambda p: (-p.stat().st_size, str(p)),
        )
        if not candidates:
            raise OmniSvgError("OMNISVG_NO_OUTPUT", "推理进程未在输出目录生成任何 .svg")
        best = candidates[0]
        try:
            raw = best.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise OmniSvgError("OMNISVG_READ_FAILED", f"读取候选 SVG 失败：{exc}")
        return raw, {
            "candidates_found": len(candidates),
            "candidates": [p.name for p in candidates[:8]],
            "best_candidate": best.name,
            "best_bytes": best.stat().st_size,
        }


def _collect_svg_strings(obj, bucket: list) -> None:
    if isinstance(obj, str):
        bucket.extend(m.group(0) for m in _SVG_RE.finditer(obj))
    elif isinstance(obj, dict):
        for value in obj.values():
            _collect_svg_strings(value, bucket)
    elif isinstance(obj, (list, tuple)):
        for value in obj:
            _collect_svg_strings(value, bucket)


def _direct_opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _http_open_error(exc, what: str):
    if isinstance(exc, urllib.error.HTTPError):
        try:
            body = exc.read(64 * 1024)
        finally:
            exc.close()
        return OmniSvgError(f"OMNISVG_{what}_HTTP_ERROR",
                            f"端点返回 HTTP {exc.code}: {_tail(body.decode('utf-8', errors='replace'), 200)}")
    if isinstance(exc, TimeoutError) or "timed out" in str(exc).lower():
        return OmniSvgError("OMNISVG_TIMEOUT", f"端点请求超时：{exc}")
    return OmniSvgError(f"OMNISVG_{what}_FAILED", f"端点请求失败：{type(exc).__name__}: {exc}")


def _endpoint_post(endpoint: str, payload: dict, timeout: float) -> tuple:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(endpoint, data=data, method="POST", headers={
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream, text/plain, */*",
        "User-Agent": "Artboard-Studio-OmniSVGBridge/2.3.1",
    })
    try:
        with _direct_opener().open(req, timeout=timeout) as resp:
            return resp.read(16 * 1024 * 1024), str(resp.headers.get("Content-Type") or "")
    except Exception as exc:  # noqa: BLE001
        raise _http_open_error(exc, "ENDPOINT")


def _endpoint_get_text(url: str, timeout: float) -> str:
    req = urllib.request.Request(url, method="GET", headers={
        "Accept": "application/json, text/event-stream, text/plain, */*",
        "User-Agent": "Artboard-Studio-OmniSVGBridge/2.3.1",
    })
    try:
        with _direct_opener().open(req, timeout=timeout) as resp:
            return resp.read(16 * 1024 * 1024).decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        raise _http_open_error(exc, "ENDPOINT")


def _run_endpoint(probe: dict, task: str, prompt: str, image_path: str, num_candidates: int, timeout: float) -> tuple:
    endpoint = str(probe.get("endpoint") or "").strip()
    if not c.valid_http_url(endpoint):
        raise OmniSvgError("OMNISVG_ENDPOINT_INVALID", "远端端点需为 http:// 或 https:// URL")
    payload = {"task": task, "prompt": prompt or "", "num_candidates": int(num_candidates),
               "model_size": str(probe.get("model_size") or "4B")}
    if task == "image-to-svg":
        raw_bytes = Path(image_path).read_bytes()
        if len(raw_bytes) > 64 * 1024 * 1024:
            raise OmniSvgError("OMNISVG_IMAGE_TOO_LARGE", "输入图片超过 64MB 上限")
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        payload.update(image_base64=b64, image_name=Path(image_path).name)
        payload["data"] = [b64]
    else:
        payload["data"] = [prompt or ""]
    body, _ctype = _endpoint_post(endpoint, payload, timeout)
    text = body.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    blobs: list = []
    if isinstance(parsed, dict) and parsed.get("event_id"):
        sse_text = _endpoint_get_text(endpoint.rstrip("/") + "/" + str(parsed["event_id"]), min(timeout, 60.0))
        docs = []
        for line in sse_text.splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            try:
                docs.append(json.loads(chunk))
            except ValueError:
                docs.append(chunk)
        _collect_svg_strings(docs, blobs)
    if isinstance(parsed, (dict, list)):
        _collect_svg_strings(parsed, blobs)
    if not blobs:
        blobs.extend(m.group(0) for m in _SVG_RE.finditer(text))
    if not blobs:
        raise OmniSvgError("OMNISVG_NO_SVG", "远端响应中未找到 <svg> 内容")
    raw = max(blobs, key=len)
    return raw, {"candidates_found": len(blobs), "endpoint": endpoint}


def cmd_generate(args) -> int:
    task = str(args.task or "").strip()
    out_path = Path(os.path.abspath(os.path.expanduser(str(args.out or ""))))
    try:
        num_candidates = max(1, min(int(args.num_candidates), 16))
        timeout = max(1.0, min(float(args.timeout), 3600.0))
    except (TypeError, ValueError):
        _emit({"ok": False, "cmd": "generate", "error": "BAD_ARGS",
               "detail": "--num-candidates 与 --timeout 需为数字"})
        return 2

    def fail_or_fallback(code: str, detail: str, stage: str) -> int:
        if args.strict_omnisvg:
            _emit({"ok": False, "cmd": "generate", "error": code, "detail": detail, "task": task,
                   "stage": stage, "strict_omnisvg": True, "used_engine": "none",
                   "fallback": FALLBACK_ENGINE, "fallback_available": True, "out": str(out_path)})
            return 2
        _emit({"ok": True, "cmd": "generate", "used_engine": "fallback_required", "fallback": FALLBACK_ENGINE,
               "fallback_available": True, "task": task, "reason": detail, "error": code, "detail": detail,
               "stage": stage, "strict_omnisvg": False, "out": str(out_path)})
        return 0

    if task not in GENERATE_TASKS:
        _emit({"ok": False, "cmd": "generate", "error": "BAD_TASK", "task": task,
               "hint": "--task 需为 text-to-svg 或 image-to-svg"})
        return 2
    if not str(args.out or "").strip():
        _emit({"ok": False, "cmd": "generate", "error": "BAD_ARGS", "detail": "缺少 --out <svg_path>"})
        return 2
    image_path = ""
    if task == "text-to-svg":
        if not str(args.prompt or "").strip():
            _emit({"ok": False, "cmd": "generate", "error": "BAD_ARGS",
                   "detail": "text-to-svg 需要非空 --prompt", "hint": '例如 --prompt "lantern icon"'})
            return 2
    else:
        if not str(args.image or "").strip():
            _emit({"ok": False, "cmd": "generate", "error": "BAD_ARGS",
                   "detail": "image-to-svg 需要 --image <path>"})
            return 2
        image_path = os.path.abspath(os.path.expanduser(str(args.image).strip()))
        if not os.path.isfile(image_path):
            _emit({"ok": False, "cmd": "generate", "error": "IMAGE_NOT_FOUND", "detail": image_path})
            return 2
        if Path(image_path).suffix.lower() not in IMAGE_SUFFIXES:
            _emit({"ok": False, "cmd": "generate", "error": "BAD_IMAGE",
                   "detail": f"仅支持 {' / '.join(IMAGE_SUFFIXES)} 输入图片", "path": image_path})
            return 2
    probe = runtime.probe_omnisvg(check_endpoint=False)
    if not probe.get("available"):
        return fail_or_fallback("OMNISVG_NOT_READY", str(probe.get("ready_reason") or "OmniSVG 未就绪"), "probe")
    try:
        if probe.get("mode") == "endpoint":
            raw, meta = _run_endpoint(probe, task, args.prompt, image_path, num_candidates, timeout)
        else:
            raw, meta = _run_local(probe, task, args.prompt, image_path, num_candidates, timeout)
        svg_text, stats, clean = sanitize_svg(raw)
        _atomic_write_text(out_path, svg_text)
    except OmniSvgError as exc:
        return fail_or_fallback(exc.code, exc.detail, "runtime")
    except Exception as exc:  # noqa: BLE001
        return fail_or_fallback("OMNISVG_UNEXPECTED", f"{type(exc).__name__}: {exc}", "runtime")
    result = {
        "ok": True, "cmd": "generate", "used_engine": "omnisvg", "engine": "omnisvg",
        "mode": probe.get("mode"), "model_size": probe.get("model_size"), "task": task,
        "out": str(out_path), "path_count": stats["path_count"], "stats": stats, "sanitized": clean,
        "num_candidates_requested": num_candidates, "fallback": FALLBACK_ENGINE, "fallback_available": True,
        "strict_omnisvg": bool(args.strict_omnisvg),
    }
    result.update(meta)
    _emit(result)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="omnisvg_bridge.py",
        description="OmniSVG 可选高配矢量引擎桥接（默认关闭；未就绪或失败自动回退 Artboard 原生矢量管线）",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("probe", help="只读探测开关/路径/GPU 提示/远端 URL 格式")
    sp.add_argument("--check-endpoint", action="store_true", dest="check_endpoint",
                    help="仅 endpoint 模式：做一次短超时 HTTP 可达性检查")
    sp.add_argument("--brief", action="store_true", help="紧凑 JSON 输出")
    sr = sub.add_parser("route", help="按任务类型返回优先引擎决策")
    sr.add_argument("--task", required=True, help="icon / ornament / illustration / text_to_svg / image_to_svg")
    sr.add_argument("--brief", action="store_true", help="紧凑 JSON 输出")
    sg = sub.add_parser("generate", help="调用 OmniSVG 生成 SVG（local 子进程 / endpoint HTTP）")
    sg.add_argument("--task", required=True, help="text-to-svg 或 image-to-svg")
    sg.add_argument("--prompt", default="", help="text-to-svg 提示词")
    sg.add_argument("--image", default="", help="image-to-svg 输入图片路径")
    sg.add_argument("--out", required=True, help="输出 SVG 路径（原子写入）")
    sg.add_argument("--num-candidates", type=int, default=1, dest="num_candidates", help="候选数量 1..16")
    sg.add_argument("--timeout", type=float, default=300.0, help="推理超时秒数（默认 300）")
    sg.add_argument("--strict-omnisvg", action="store_true", dest="strict_omnisvg",
                    help="未就绪/失败时返回错误码 2，不自动回退")
    sg.add_argument("--brief", action="store_true", help="紧凑 JSON 输出")
    return parser


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    raw = list(sys.argv[1:] if argv is None else argv)
    handled, rest, flags = contract.prehandle_argv(
        raw, script="omnisvg_bridge.py", schema=SCHEMA, example=EXAMPLE)
    if handled is not None:
        return handled
    contract.set_brief(bool(flags.get("brief")))
    args = build_parser().parse_args(rest)
    if args.cmd == "probe":
        return cmd_probe(args)
    if args.cmd == "route":
        return cmd_route(args)
    if args.cmd == "generate":
        return cmd_generate(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())

