"""artboard 设计台账:记录每稿视觉指纹,防止连续出稿撞脸(stdout 单行 JSON)。

子命令:
  record  <html_or_png> [--project <name>] [--ledger <path>]  记录指纹(主色 OKLCH / 字体 / 版式标签 / 原型)
  check   <html_or_png> [--ledger <path>]                     与最近 3 条比对:主色相差 <18° 且同字体/同原型 → 警告
  compare <file1> <file2> [...]                               多稿两两比对相似度
  trace   --project P --tool T --category C [--gate G] [--passed] [--duration-ms N] [--revision N] [--step N] [--note ...] [--trace-file PATH]
          追加一行 SET 执行轨迹 JSONL（category: gate_failure_rework / aesthetic_refinement / initial_build / export）
  trace-summary [--trace-file PATH] [--project P] [--brief]
          统计总步数、返工/审美精修次数与占比、总耗时/平均耗时、各 gate 失败次数

默认台账:.artboard/ledger.json；默认轨迹:.artboard/trace.jsonl（建议加入 .gitignore,不入库）。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import os
import re
import sys

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import _cli_contract as contract

LEDGER_SCHEMA = {
    "name": "design_ledger.py",
    "description": "artboard 设计台账：record / check / compare 指纹与撞脸检测 + SET 执行轨迹 trace / trace-summary",
    "usage": "design_ledger.py record|check|compare ... | trace --project P --tool T --category C ... | trace-summary [--trace-file PATH]",
    "args": {"cmd": "record|check|compare|trace|trace-summary", "path": "待登记/检查图片",
             "--project": "项目名/工程路径", "--ledger": "台账 JSON 路径（默认 .artboard/ledger.json）",
             "--trace-file": "轨迹 JSONL 路径（默认 .artboard/trace.jsonl）"},
    "trace_fields": ["ts", "project", "revision", "step", "tool", "category", "gate", "passed", "duration_ms", "note"],
    "trace_categories": ["gate_failure_rework", "aesthetic_refinement", "initial_build", "export"],
    "trace_args": {"--category": "四类之一", "--gate": "门禁名", "--passed": "true/false（可省略值）",
                   "--duration-ms": "耗时毫秒", "--revision": "修订号", "--step": "步号（缺省自动递增）",
                   "--note": "备注"},
    "trace_summary_output": {"total_steps": "int", "categories": "dict[category->{count,pct}]",
                             "total_duration_ms": "number", "avg_duration_ms": "number",
                             "gate_failures": "dict[gate->count]"},
    "flags": ["--schema", "--example", "--brief"],
    "output": {"ok": "bool", "cmd": "str", "fingerprint": "object", "warnings": "list"},
}
LEDGER_EXAMPLE = {
    "commands": [
        "python scripts/design_ledger.py record export/poster.png --project spring_campaign",
        "python scripts/design_ledger.py check export/poster_v2.png",
        "python scripts/design_ledger.py compare export/a.png export/b.png",
        "python scripts/design_ledger.py trace --project spring --revision 1 --step 2 --tool check_overflow.py --category gate_failure_rework --gate overflow --passed false --duration-ms 820 --note '标题溢出，重排'",
        "python scripts/design_ledger.py trace --project spring --tool quick_render.py --category aesthetic_refinement --passed true --duration-ms 1400",
        "python scripts/design_ledger.py trace-summary --trace-file .artboard/trace.jsonl",
        "python scripts/design_ledger.py trace-summary --brief",
        "python scripts/design_ledger.py --schema",
    ],
    "trace_categories": ["gate_failure_rework", "aesthetic_refinement", "initial_build", "export"],
}

TRACE_CATEGORIES = ("gate_failure_rework", "aesthetic_refinement", "initial_build", "export")

DEFAULT_LEDGER = os.path.join(".artboard", "ledger.json")
DEFAULT_TRACE = os.path.join(".artboard", "trace.jsonl")
HEX_RE = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")


def emit(o: dict) -> None:
    contract.emit_json(o)


def _flag(v) -> bool:
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    s = str(v).strip().lower()
    if s in ("1", "true", "yes", "on", "y", "pass", "passed"):
        return True
    if s in ("0", "false", "no", "off", "n", "", "fail", "failed"):
        return False
    return bool(s)


def _load_trace(path: str) -> list[dict]:
    rows: list[dict] = []
    if not os.path.isfile(path):
        return rows
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict):
                rows.append(obj)
    return rows


def _trace_summary(rows: list[dict]) -> dict:
    total = len(rows)
    cats = {c: 0 for c in TRACE_CATEGORIES}
    gates: dict[str, int] = {}
    total_ms = 0.0
    ok_count = 0
    for r in rows:
        cat = str(r.get("category") or "")
        if cat:
            cats[cat] = cats.get(cat, 0) + 1
        try:
            total_ms += float(r.get("duration_ms") or 0)
        except (TypeError, ValueError):
            pass
        passed = r.get("passed")
        passed_bool = passed is True or (isinstance(passed, str) and passed.strip().lower() in ("1", "true", "yes"))
        if passed_bool:
            ok_count += 1
        if not passed_bool:
            gate = str(r.get("gate") or "")
            key = gate if gate else "(ungated)"
            gates[key] = gates.get(key, 0) + 1
    categories = {}
    for k, n in cats.items():
        categories[k] = {"count": n, "pct": round(100.0 * n / total, 2) if total else 0.0}
    avg = round(total_ms / total, 2) if total else 0.0
    gfr = categories.get("gate_failure_rework", {})
    aref = categories.get("aesthetic_refinement", {})
    return {
        "ok": True, "cmd": "trace-summary", "total": total, "total_steps": total, "steps": total,
        "categories": categories,
        "gate_failure_rework": gfr, "gate_failure_rework_count": gfr.get("count", 0),
        "gate_failure_rework_pct": gfr.get("pct", 0.0),
        "aesthetic_refinement": aref, "aesthetic_refinement_count": aref.get("count", 0),
        "aesthetic_refinement_pct": aref.get("pct", 0.0),
        "total_duration_ms": round(total_ms, 2), "total_duration": round(total_ms, 2),
        "avg_duration_ms": avg, "average_duration_ms": avg,
        "passed_steps": ok_count, "failed_steps": total - ok_count,
        "gate_failures": gates, "gate_failure_counts": gates,
    }


def _hex_rgb(h: str):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def oklch(rgb):
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    r, g, b = lin
    l_ = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m_ = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s_ = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(v) ** (1 / 3), v) for v in (l_, m_, s_))
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    A = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    B = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return round(L, 3), round(math.hypot(A, B), 3), round(math.degrees(math.atan2(B, A)) % 360, 1)


def _palette_png(path: str) -> list[str]:
    from PIL import Image
    im = Image.open(path).convert("RGB")
    im.thumbnail((200, 200))
    q = im.quantize(colors=6)
    pal = q.getpalette()[:18]
    counts = sorted(q.getcolors(), reverse=True)
    return ["#%02X%02X%02X" % tuple(pal[i * 3:i * 3 + 3]) for _, i in counts[:6]]


def _palette_html(src: str) -> list[str]:
    seen: dict[str, int] = {}
    for m in HEX_RE.finditer(src):
        h = "#" + (m.group(1) if len(m.group(1)) == 6 else "".join(c * 2 for c in m.group(1))).upper()
        seen[h] = seen.get(h, 0) + 1
    return [h for h, _ in sorted(seen.items(), key=lambda kv: -kv[1])[:6]]


def _tags(src: str) -> list[str]:
    t = []
    if re.search(r"display\s*:\s*grid", src): t.append("grid")
    if re.search(r"writing-mode\s*:\s*vertical", src): t.append("vertical")
    if re.search(r"(linear|radial|conic)-gradient", src): t.append("gradient")
    if re.search(r"<img\b", src, re.I): t.append("photo")
    if re.search(r"border-radius\s*:\s*(1[6-9]|[2-9]\d)px", src): t.append("rounded-card")
    if re.search(r"text-align\s*:\s*center", src): t.append("centered")
    return t


def _archetype(fp: dict) -> str:
    L = fp["bg_oklch"][0] if fp.get("bg_oklch") else 0.9
    fonts = " ".join(fp["fonts"]).lower()
    serif = any(k in fonts for k in ("serif", "song", "宋", "garamond", "明"))
    if L < 0.3:
        return "dark-tech"
    if "rounded-card" in fp["tags"] and "grid" in fp["tags"]:
        return "bento-card"
    if serif and fp["bg_oklch"] and 40 <= fp["bg_oklch"][2] <= 100:
        return "warm-cream-serif"
    if "grid" in fp["tags"]:
        return "editorial-grid"
    return "generic"


def fingerprint(path: str) -> dict:
    if path.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        pal, fonts, tags = _palette_png(path), [], []
    else:
        src = open(path, encoding="utf-8", errors="replace").read()
        pal = _palette_html(src)
        fonts = sorted({f.strip().strip("'\"") for m in re.finditer(r"font-family\s*:\s*([^;}]+)", src)
                        for f in m.group(1).split(",")[:1]})
        tags = _tags(src)
    lch = [oklch(_hex_rgb(h)) for h in pal]
    chroma = [c for c in lch if c[1] >= 0.04]
    fp = {"file": os.path.abspath(path), "palette": pal, "fonts": fonts, "tags": tags,
          "bg_oklch": list(lch[0]) if lch else None,
          "accent_hue": chroma[0][2] if chroma else None}
    fp["archetype"] = _archetype(fp)
    return fp


def _hue_d(a, b):
    if a is None or b is None:
        return None
    d = abs(a - b)
    return round(min(d, 360 - d), 1)


def similarity(a: dict, b: dict) -> dict:
    dh = _hue_d(a["accent_hue"], b["accent_hue"])
    same_font = bool(set(a["fonts"]) & set(b["fonts"]))
    same_arch = a["archetype"] == b["archetype"] and a["archetype"] != "generic"
    tag_j = (len(set(a["tags"]) & set(b["tags"])) / len(set(a["tags"]) | set(b["tags"]))) if (a["tags"] or b["tags"]) else 0
    score = (0.4 if dh is not None and dh < 18 else 0) + (0.25 if same_font else 0) + (0.2 if same_arch else 0) + 0.15 * tag_j
    return {"hue_delta": dh, "same_font": same_font, "same_archetype": same_arch,
            "tag_overlap": round(tag_j, 2), "score": round(score, 2),
            "too_similar": bool(dh is not None and dh < 18 and (same_font or same_arch))}


def _load(ledger: str) -> list:
    if os.path.isfile(ledger):
        return json.load(open(ledger, encoding="utf-8"))
    return []


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8")
        except Exception: pass
    p = argparse.ArgumentParser(description="artboard 设计台账:record / check / compare / trace / trace-summary")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record"); r.add_argument("path"); r.add_argument("--project", default=""); r.add_argument("--ledger", default=DEFAULT_LEDGER)
    c = sub.add_parser("check"); c.add_argument("path"); c.add_argument("--ledger", default=DEFAULT_LEDGER)
    m = sub.add_parser("compare"); m.add_argument("paths", nargs="+")
    t = sub.add_parser("trace", help="追加一行 SET 执行轨迹 JSONL")
    t.add_argument("--project", default="", help="工程名或工程目录")
    t.add_argument("--revision", type=int, default=None, help="修订号（缺省尝试读取工程 project.json，否则 0）")
    t.add_argument("--step", type=int, default=None, help="步号（缺省按已有轨迹自动递增）")
    t.add_argument("--tool", default="", help="工具/脚本名")
    t.add_argument("--category", default="initial_build",
                   help="gate_failure_rework | aesthetic_refinement | initial_build | export")
    t.add_argument("--gate", default="", help="门禁/检查项名")
    t.add_argument("--passed", nargs="?", const="true", default=None, help="是否通过：--passed / --passed true|false")
    t.add_argument("--failed", action="store_true", help="等价于 --passed false")
    t.add_argument("--duration-ms", "--duration", dest="duration_ms", type=float, default=0.0,
                   help="耗时毫秒")
    t.add_argument("--note", default="", help="备注")
    t.add_argument("--trace-file", default=DEFAULT_TRACE, help="轨迹 JSONL 路径（默认 .artboard/trace.jsonl）")
    ts = sub.add_parser("trace-summary", help="统计 SET 轨迹")
    ts.add_argument("--trace-file", default=DEFAULT_TRACE, help="轨迹 JSONL 路径（默认 .artboard/trace.jsonl）")
    ts.add_argument("--project", default="", help="可选：只统计该项目")
    handled, argv, _flags = contract.prehandle_argv(
        list(sys.argv[1:]), script="design_ledger.py", schema=LEDGER_SCHEMA, example=LEDGER_EXAMPLE)
    if handled is not None:
        return handled
    a = p.parse_args(argv)

    if a.cmd == "trace":
        path = a.trace_file
        rows = _load_trace(path)
        proj = a.project or ""
        revision = a.revision
        if revision is None:
            revision = 0
            if proj and os.path.isdir(proj):
                pj_path = os.path.join(proj, "project.json")
                if os.path.isfile(pj_path):
                    try:
                        pj = json.load(open(pj_path, encoding="utf-8-sig"))
                        if isinstance(pj, dict):
                            revision = max(0, int(pj.get("revision") or 0))
                    except (OSError, ValueError, TypeError):
                        revision = 0
        if a.step is None:
            deps = [x for x in rows if not proj or str(x.get("project") or "") == proj]
            step = len(deps) + 1
        else:
            step = int(a.step)
        category = str(a.category or "").strip()
        if category not in TRACE_CATEGORIES:
            emit({"ok": False, "error": "BAD_CATEGORY", "detail": category,
                  "hint": f"category 须为 {', '.join(TRACE_CATEGORIES)}"})
            return 1
        passed = False
        if a.passed is not None:
            passed = _flag(a.passed)
        if a.failed:
            passed = False
        entry = {
            "ts": _dt.datetime.now().isoformat(timespec="seconds"),
            "project": proj,
            "revision": int(revision),
            "step": step,
            "tool": str(a.tool or ""),
            "category": category,
            "gate": str(a.gate or ""),
            "passed": bool(passed),
            "duration_ms": round(float(a.duration_ms or 0), 2),
            "note": str(a.note or ""),
        }
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as exc:
            emit({"ok": False, "error": "WRITE_FAILED", "path": path, "detail": str(exc)})
            return 1
        emit({"ok": True, "cmd": "trace", "trace_file": path, "file": path,
              "entries": len(rows) + 1, "entry": entry})
        return 0

    if a.cmd == "trace-summary":
        rows = _load_trace(a.trace_file)
        if a.project:
            rows = [x for x in rows if str(x.get("project") or "") == a.project]
        summary = _trace_summary(rows)
        summary["trace_file"] = a.trace_file
        summary["file"] = a.trace_file
        if a.project:
            summary["project"] = a.project
        emit(summary)
        return 0

    paths = a.paths if a.cmd == "compare" else [a.path]
    for x in paths:
        if not os.path.isfile(x):
            emit({"ok": False, "error": "NOT_FOUND", "path": x}); return 1
    if a.cmd == "compare":
        if len(paths) < 2:
            emit({"ok": False, "error": "NEED_2_FILES"}); return 1
        fps = [fingerprint(x) for x in paths]
        pairs = [{"a": os.path.basename(fps[i]["file"]), "b": os.path.basename(fps[j]["file"]), **similarity(fps[i], fps[j])}
                 for i in range(len(fps)) for j in range(i + 1, len(fps))]
        emit({"ok": not any(x["too_similar"] for x in pairs), "cmd": "compare", "pairs": pairs}); return 0
    fp = fingerprint(a.path)
    led = _load(a.ledger)
    if a.cmd == "record":
        fp.update(project=a.project, ts=_dt.datetime.now().isoformat(timespec="seconds"))
        led.append(fp)
        os.makedirs(os.path.dirname(os.path.abspath(a.ledger)), exist_ok=True)
        json.dump(led, open(a.ledger, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        emit({"ok": True, "cmd": "record", "ledger": a.ledger, "entries": len(led), "fingerprint": fp}); return 0
    recent = [e for e in led if e["file"] != fp["file"]][-3:]
    hits = [{"against": os.path.basename(e["file"]), **similarity(fp, e)} for e in recent]
    warn = [h for h in hits if h["too_similar"]]
    emit({"ok": not warn, "cmd": "check", "fingerprint": fp, "compared": hits, "warnings": warn,
          "hint": "与近稿撞脸:换主色相(≥18°)、换字体或换版式原型" if warn else ""})
    return 0


if __name__ == "__main__":
    sys.exit(main())
