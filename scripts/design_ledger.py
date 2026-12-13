"""artboard 设计台账:记录每稿视觉指纹,防止连续出稿撞脸(stdout 单行 JSON)。

子命令:
  record  <html_or_png> [--project <name>] [--ledger <path>]  记录指纹(主色 OKLCH / 字体 / 版式标签 / 原型)
  check   <html_or_png> [--ledger <path>]                     与最近 3 条比对:主色相差 <18° 且同字体/同原型 → 警告
  compare <file1> <file2> [...]                               多稿两两比对相似度

默认台账:.artboard/ledger.json(建议加入 .gitignore,不入库)。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import os
import re
import sys

DEFAULT_LEDGER = os.path.join(".artboard", "ledger.json")
HEX_RE = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")


def emit(o: dict) -> None:
    print(json.dumps(o, ensure_ascii=False))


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
    p = argparse.ArgumentParser(description="artboard 设计台账:record / check / compare")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record"); r.add_argument("path"); r.add_argument("--project", default=""); r.add_argument("--ledger", default=DEFAULT_LEDGER)
    c = sub.add_parser("check"); c.add_argument("path"); c.add_argument("--ledger", default=DEFAULT_LEDGER)
    m = sub.add_parser("compare"); m.add_argument("paths", nargs="+")
    a = p.parse_args()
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
