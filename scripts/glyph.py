"""artboard 字形轮廓导出(fontTools;stdout 单行 JSON)。

  glyph.py extract --font <path_or_slug> --text <文字> [--size 200] [--split-contours] [--out out.svg]

每字一个 <g data-char data-index>;--split-contours 时每个闭合轮廓单独一个 <path>,便于拆笔画/局部上色/描边动画。
slug 解析为 fonts/<slug>/ 下第一个 .ttf/.otf。
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def emit(o: dict) -> None:
    print(json.dumps(o, ensure_ascii=False))


def resolve(font: str) -> str | None:
    if os.path.isfile(font):
        return font
    for ext in ("ttf", "otf", "TTF", "OTF"):
        hit = sorted(glob.glob(os.path.join(ROOT, "fonts", font, f"*.{ext}")))
        if hit:
            return hit[0]
    return None


def _split(d: str) -> list[str]:
    parts, cur = [], []
    for tok in d.replace("M", "\0M").split("\0"):
        if tok.strip():
            parts.append(tok.strip())
    return parts or ([d] if d else [])


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8")
        except Exception: pass
    p = argparse.ArgumentParser(description="artboard 字形轮廓导出")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("--font", required=True); e.add_argument("--text", required=True)
    e.add_argument("--size", type=float, default=200); e.add_argument("--split-contours", action="store_true")
    e.add_argument("--out", default="glyph.svg")
    a = p.parse_args()
    try:
        from fontTools.ttLib import TTFont
        from fontTools.pens.svgPathPen import SVGPathPen
        from fontTools.pens.transformPen import TransformPen
        from fontTools.pens.boundsPen import BoundsPen
    except ImportError:
        emit({"ok": False, "error": "NO_FONTTOOLS", "hint": "pip install fonttools"}); return 1
    path = resolve(a.font)
    if not path:
        emit({"ok": False, "error": "FONT_NOT_FOUND", "font": a.font, "hint": "传字体文件路径或 fonts/ 下的 slug;缺失时 fetch_font.py <slug>"}); return 1
    f = TTFont(path, fontNumber=0)  # same first face as Pillow for .ttc inputs
    upm = f["head"].unitsPerEm; cmap = f.getBestCmap() or {}; gs = f.getGlyphSet()
    hhea = f["hhea"]; scale = a.size / upm; asc = hhea.ascent
    x, groups, glyphs, missing = 0.0, [], [], []
    left = top = right = 0.0
    bottom = (asc - hhea.descent) * scale
    for i, ch in enumerate(a.text):
        gname = cmap.get(ord(ch))
        if gname is None:
            missing.append(ch); continue
        g = gs[gname]
        sp = SVGPathPen(gs)
        g.draw(TransformPen(sp, (scale, 0, 0, -scale, x, asc * scale)))
        d = sp.getCommands()
        bp = BoundsPen(gs); g.draw(bp)
        b = bp.bounds
        if b:
            # Advance and line metrics do not bound accents or italic overhangs.
            left = min(left, x + b[0] * scale)
            right = max(right, x + b[2] * scale)
            top = min(top, (asc - b[3]) * scale)
            bottom = max(bottom, (asc - b[1]) * scale)
        elif not ch.isspace():
            missing.append(ch)
        paths = _split(d) if a.split_contours else [d]
        inner = "".join(f'<path d="{pp}"/>' for pp in paths if pp)
        groups.append(f'<g data-char="{ch}" data-index="{i}">{inner}</g>')
        glyphs.append({"char": ch, "index": i, "glyph": gname, "advance": round(g.width * scale, 2), "x": round(x, 2),
                       "contours": len(paths), "bbox": [round(v * scale, 2) for v in b] if b else None})
        x += g.width * scale
    x, H = max(right, x) - left, bottom - top
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="diagram" width="{x:.0f}" height="{H:.0f}" '
           f'viewBox="{left:g} {top:g} {x} {H}" fill="currentColor">' + "".join(groups) + "</svg>\n")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    open(a.out, "w", encoding="utf-8").write(svg)
    emit({"ok": not missing and bool(glyphs), "cmd": "extract", "font": path, "units_per_em": upm, "size": a.size,
          "width": round(x, 2), "height": round(H, 2), "glyphs": glyphs, "missing": missing, "out": a.out,
          "hint": "字体缺这些字(如 alimama-agile 无汉字),换中文字体" if missing else ""})
    return 0


if __name__ == "__main__":
    sys.exit(main())
