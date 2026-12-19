#!/usr/bin/env python3
"""Artboard Agent Visual Annotations CLI (V2.3.0).

Reads, lists, adds, and resolves structured visual annotations created in
Artboard Studio (point pins, region boxes, and element move-target arrows)
stored in `<project>/review/annotations.json`.

Usage:
  python scripts/annotations.py list --root <project> [--status open|resolved|all]
  python scripts/annotations.py resolve --root <project> --id <ann_id> [--note "..."]
  python scripts/annotations.py summary --root <project>
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def annotations_path(root: Path) -> Path:
    return root.resolve() / "review" / "annotations.json"


def load_annotations(root: Path) -> list[dict[str, Any]]:
    p = annotations_path(root)
    if not p.is_file():
        # Fallback to legacy review/审片意见.json
        legacy = root.resolve() / "review" / "审片意见.json"
        if legacy.is_file():
            try:
                raw = json.loads(legacy.read_text(encoding="utf-8-sig"))
                if isinstance(raw, list):
                    return raw
                if isinstance(raw, dict) and isinstance(raw.get("notes"), list):
                    return raw["notes"]
            except Exception:
                return []
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict):
            return list(raw.get("annotations") or raw.get("notes") or [])
    except Exception:
        return []
    return []


def save_annotations(root: Path, items: list[dict[str, Any]]) -> Path:
    p = annotations_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": "2.3.0",
        "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "annotations": items,
    }
    tmp = p.with_suffix(f".{os.getpid()}.{time.time_ns()}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    # Mirror to legacy review/审片意见.json for backward compatibility
    legacy = root.resolve() / "review" / "审片意见.json"
    legacy_tmp = legacy.with_suffix(f".{os.getpid()}.{time.time_ns()}.tmp")
    legacy_tmp.write_text(
        json.dumps({"version": "2.3.0", "notes": items}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(legacy_tmp, legacy)
    return p


def format_for_agent(items: list[dict[str, Any]]) -> str:
    if not items:
        return "当前项目无待处理可视化批注。"
    lines = [f"共 {len(items)} 条可视化批注："]
    for idx, it in enumerate(items, 1):
        kind = it.get("kind", "pin")
        status = it.get("status", "open")
        target = it.get("selector") or it.get("target_id") or it.get("image") or "canvas"
        text = (it.get("text") or "").strip()
        if kind == "move":
            fb = it.get("from_box") or {}
            tb = it.get("to_box") or {}
            dx = it.get("dx", round((tb.get("x", 0) - fb.get("x", 0)), 1))
            dy = it.get("dy", round((tb.get("y", 0) - fb.get("y", 0)), 1))
            loc = f"位移 ({fb.get('x', 0)}%, {fb.get('y', 0)}%) -> ({tb.get('x', 0)}%, {tb.get('y', 0)}%) [dx={dx}%, dy={dy}%]"
        elif kind == "box":
            b = it.get("box") or {}
            loc = f"框选 x={b.get('x', 0)}% y={b.get('y', 0)}% w={b.get('w', 0)}% h={b.get('h', 0)}%"
        else:
            b = it.get("box") or {}
            loc = f"点标 ({it.get('x', b.get('x', 0))}%, {it.get('y', b.get('y', 0))}%)"
        lines.append(f"{idx}. [{status}][{kind}] id={it.get('id')} target={target} | {loc} | 要求：{text}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Artboard Studio Agent 可视化批注命令行工具")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="列出可视化批注（JSON）")
    p_list.add_argument("--root", default=".", help="项目根目录")
    p_list.add_argument("--status", default="open", choices=["open", "resolved", "all"])

    p_sum = sub.add_parser("summary", help="输出面向 Agent 的人类可读批注摘要")
    p_sum.add_argument("--root", default=".", help="项目根目录")
    p_sum.add_argument("--status", default="open", choices=["open", "resolved", "all"])

    p_res = sub.add_parser("resolve", help="标记某条批注为已解决")
    p_res.add_argument("--root", default=".", help="项目根目录")
    p_res.add_argument("--id", required=True, help="批注 ID")
    p_res.add_argument("--note", default="", help="解决说明")

    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    items = load_annotations(root)

    if args.cmd in ("list", "summary"):
        filtered = items if args.status == "all" else [i for i in items if i.get("status", "open") == args.status]
        if args.cmd == "summary":
            print(format_for_agent(filtered))
        else:
            print(json.dumps({"ok": True, "count": len(filtered), "annotations": filtered}, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "resolve":
        found = False
        for it in items:
            if it.get("id") == args.id:
                it["status"] = "resolved"
                it["resolved_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                if args.note:
                    it["resolution_note"] = args.note
                found = True
                break
        if not found:
            print(json.dumps({"ok": False, "error": f"ANNOTATION_NOT_FOUND: {args.id}"}, ensure_ascii=False))
            return 1
        save_annotations(root, items)
        print(json.dumps({"ok": True, "id": args.id, "status": "resolved"}, ensure_ascii=False))
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
