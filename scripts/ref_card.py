"""artboard 参考卡:把参考图量成数,做完并排对回去(PIL + numpy;stdout 单行 JSON)。

子命令:
  measure <image_path>                                   色板(Hex+OKLCH+占比)、底色明暗、最大单色占比、彩色面积、上→下 10 段内容密度
  compare <ref_image> <output_image> [--out <board_png>]  并排对照卡 + 差值 JSON(色板距离 / 面积差 / 10 段密度差)

数字只回答「像不像」,不回答「好不好」。参考原图版权归原作者,参考卡不进交付物。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

BANDS = 10


def emit(o: dict) -> None:
    print(json.dumps(o, ensure_ascii=False))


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
    return [round(L, 3), round(math.hypot(A, B), 3), round(math.degrees(math.atan2(B, A)) % 360, 1)]


def _palette(im, n=8):
    small = im.copy(); small.thumbnail((240, 240))
    q = small.quantize(colors=n)
    pal = q.getpalette()
    total = small.width * small.height
    raw = [(cnt / total, tuple(pal[i * 3:i * 3 + 3])) for cnt, i in q.getcolors()]
    merged: list[list] = []
    for share, rgb in sorted(raw, reverse=True):
        for m in merged:
            if sum((a - b) ** 2 for a, b in zip(rgb, m[1])) ** 0.5 < 16:
                m[0] += share; break
        else:
            merged.append([share, rgb])
    out = []
    for share, rgb in sorted(merged, reverse=True)[:6]:
        out.append({"hex": "#%02X%02X%02X" % rgb, "oklch": oklch([c / 255 for c in rgb]), "share": round(share, 3)})
    return out


def _bands(im):
    import numpy as np
    g = np.asarray(im.convert("L").resize((120, 12 * BANDS)), dtype=float)
    edge = np.abs(np.diff(g, axis=1)).sum(axis=1)[:12 * BANDS] + np.r_[np.abs(np.diff(g, axis=0)).sum(axis=1), 0]
    seg = [float(edge[k * 12:(k + 1) * 12].sum()) for k in range(BANDS)]
    t = sum(seg) or 1.0
    return [round(s / t, 3) for s in seg]


def measure(path: str) -> dict:
    from PIL import Image
    im = Image.open(path).convert("RGB")
    pal = _palette(im)
    bgL = pal[0]["oklch"][0]
    return {"file": path, "size": list(im.size), "palette": pal,
            "background": "dark" if bgL < 0.35 else ("light" if bgL > 0.8 else "mid"),
            "largest_colour_share": pal[0]["share"],
            "colourful_share": round(sum(c["share"] for c in pal if c["oklch"][1] > 0.04), 3),
            "bands": _bands(im)}, im


def _pal_dist(a, b):
    def nearest(c, pool):
        return min(math.dist(c["oklch"][:1] + [c["oklch"][1] * math.cos(math.radians(c["oklch"][2])), c["oklch"][1] * math.sin(math.radians(c["oklch"][2]))],
                             p["oklch"][:1] + [p["oklch"][1] * math.cos(math.radians(p["oklch"][2])), p["oklch"][1] * math.sin(math.radians(p["oklch"][2]))]) for p in pool)
    return round(sum(c["share"] * nearest(c, b) for c in a) / (sum(c["share"] for c in a) or 1), 3)


def board(ref_im, out_im, r, o, path, h=900):
    from PIL import Image, ImageDraw
    a = ref_im.resize((max(1, round(ref_im.width * h / ref_im.height)), h))
    b = out_im.resize((max(1, round(out_im.width * h / out_im.height)), h))
    gap, strip = 24, 36
    cv = Image.new("RGB", (a.width + b.width + gap * 3, h + strip * 2 + gap * 4), "#ECECEA")
    d = ImageDraw.Draw(cv)
    for im, m, x in ((a, r, gap), (b, o, a.width + gap * 2)):
        cv.paste(im, (x, gap)); cx, y = x, h + gap * 2
        for c in m["palette"]:
            w = round(im.width * c["share"]); d.rectangle([cx, y, cx + w, y + strip], fill=c["hex"]); cx += w
        y += strip + gap; top = max(m["bands"]) or 1; bw = im.width / BANDS
        for k, v in enumerate(m["bands"]):
            hh = round(strip * v / top); d.rectangle([x + k * bw + 2, y + strip - hh, x + (k + 1) * bw - 2, y + strip], fill="#222222")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    cv.save(path)


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8")
        except Exception: pass
    p = argparse.ArgumentParser(description="artboard 参考卡:measure / compare")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure"); m.add_argument("image")
    c = sub.add_parser("compare"); c.add_argument("ref"); c.add_argument("output"); c.add_argument("--out", default="")
    a = p.parse_args()
    try:
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError:
        emit({"ok": False, "error": "NO_DEPS", "hint": "pip install pillow numpy"}); return 1
    for x in ([a.image] if a.cmd == "measure" else [a.ref, a.output]):
        if not os.path.isfile(x):
            emit({"ok": False, "error": "NOT_FOUND", "path": x}); return 1
    if a.cmd == "measure":
        res, _ = measure(a.image)
        emit({"ok": True, "cmd": "measure", **res}); return 0
    r, ri = measure(a.ref); o, oi = measure(a.output)
    gap = [round(y - x, 3) for x, y in zip(r["bands"], o["bands"])]
    worst = max(range(BANDS), key=lambda k: abs(gap[k]))
    diff = {"palette_distance": _pal_dist(r["palette"], o["palette"]),
            "largest_colour_share_gap": round(o["largest_colour_share"] - r["largest_colour_share"], 3),
            "colourful_share_gap": round(o["colourful_share"] - r["colourful_share"], 3),
            "same_background": r["background"] == o["background"],
            "band_gap": gap, "widest_band": worst + 1}
    if a.out:
        board(ri, oi, r, o, a.out)
    emit({"ok": True, "cmd": "compare", "ref": r, "output": o, "diff": diff, "board": a.out or None,
          "hint": "色板距离 <0.05 基本同一套色;想借的项差得远就改,没打算借的也像了是抄过头"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
