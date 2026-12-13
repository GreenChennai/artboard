"""artboard 长图/H5 分屏精修切片(PIL + numpy;HTML 需 Playwright;stdout 单行 JSON)。

用法:
  polish_slice.py <html_or_png> [--viewport-h 1200] [--width 1080] [--out <dir>] [--log <polish-log.md>]

把整页切成每屏一张 PNG,逐屏精修;相邻屏相似度 >93% 标为「重复屏」(信息没推进,该删或合并)。
--log 追加一节:屏号 → 问题 → 修复(待填)。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

DUP = 0.93


def emit(o: dict) -> None:
    print(json.dumps(o, ensure_ascii=False))


def _shoot(html: str, width: int, out_png: str) -> str | None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "NO_PLAYWRIGHT"
    with sync_playwright() as pw:
        try:
            b = pw.chromium.launch(channel="msedge")
        except Exception:
            b = pw.chromium.launch()
        pg = b.new_page(viewport={"width": width, "height": 800})
        pg.goto("file:///" + os.path.abspath(html).replace("\\", "/"))
        pg.wait_for_timeout(300)
        pg.screenshot(path=out_png, full_page=True)
        b.close()
    return None


def _sim(a, b) -> float:
    import numpy as np
    x = np.asarray(a.convert("L").resize((96, 96)), dtype=float)
    y = np.asarray(b.convert("L").resize((96, 96)), dtype=float)
    return round(1 - float(np.abs(x - y).mean()) / 255, 4)


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8")
        except Exception: pass
    p = argparse.ArgumentParser(description="artboard 分屏精修切片")
    p.add_argument("src"); p.add_argument("--viewport-h", type=int, default=1200)
    p.add_argument("--width", type=int, default=1080); p.add_argument("--out", default="")
    p.add_argument("--log", default="")
    a = p.parse_args()
    if not os.path.isfile(a.src):
        emit({"ok": False, "error": "NOT_FOUND", "path": a.src}); return 1
    if a.viewport_h < 100:
        emit({"ok": False, "error": "BAD_VIEWPORT", "hint": "--viewport-h ≥ 100"}); return 1
    try:
        from PIL import Image
        import numpy  # noqa: F401
    except ImportError:
        emit({"ok": False, "error": "NO_DEPS", "hint": "pip install pillow numpy"}); return 1
    stem = os.path.splitext(os.path.basename(a.src))[0]
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.src)), f"{stem}_slices")
    os.makedirs(out, exist_ok=True)
    png = a.src
    if a.src.lower().endswith((".html", ".htm")):
        png = os.path.join(out, "_full.png")
        err = _shoot(a.src, a.width, png)
        if err:
            emit({"ok": False, "error": err, "hint": "pip install playwright 或直接传整页 PNG"}); return 1
    im = Image.open(png).convert("RGB")
    W, H = im.size
    slices, prev = [], None
    for i, y in enumerate(range(0, H, a.viewport_h), 1):
        tile = im.crop((0, y, W, min(H, y + a.viewport_h)))
        f = os.path.join(out, f"slice_{i:02d}.png"); tile.save(f)
        sim = _sim(prev, tile) if prev is not None and tile.height >= a.viewport_h * 0.5 else None
        slices.append({"index": i, "file": f, "y": y, "h": tile.height,
                       "sim_prev": sim, "duplicate": bool(sim is not None and sim > DUP)})
        prev = tile
    dups = [s["index"] for s in slices if s["duplicate"]]
    if a.log:
        lines = [f"\n## {stem} · {_dt.datetime.now():%Y-%m-%d %H:%M} · {len(slices)} 屏\n",
                 "| 屏 | 问题 | 修复 |", "|---|---|---|"]
        for s in slices:
            lines.append(f"| {s['index']:02d} | {'与上屏相似 ' + str(s['sim_prev']) + ',信息未推进' if s['duplicate'] else ''} | |")
        with open(a.log, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    emit({"ok": not dups, "cmd": "polish_slice", "source": a.src, "size": [W, H], "viewport_h": a.viewport_h,
          "count": len(slices), "duplicates": dups, "slices": slices, "out": out, "log": a.log or None,
          "hint": "重复屏:删掉或与上一屏合并" if dups else ""})
    return 0


if __name__ == "__main__":
    sys.exit(main())
