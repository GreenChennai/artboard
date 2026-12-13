"""artboard 素材拆件:AI 图集/贴纸板 → 逐件透明 PNG(PIL + numpy,不依赖 rembg;stdout 单行 JSON)。

  extract_parts.py <image> [--bg-color auto|green|white|black|#RRGGBB] [--tol 40]
                   [--min-area 400] [--pad 8] [--outline 0] [--outline-color #ffffff] [--out parts]

输出 parts/part_01.png …、parts/index.json(id/file/bbox/center/area)、parts/debug_numbered.png。
绿幕用 d = g - max(r, b) 去溢色;连通域按从上到下、从左到右排序。
"""
from __future__ import annotations

import argparse
import json
import os
import sys


def emit(o: dict) -> None:
    print(json.dumps(o, ensure_ascii=False))


def _hex(s: str):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def _bg_rgb(arr, mode: str):
    import numpy as np
    if mode == "green": return (0, 255, 0)
    if mode == "white": return (255, 255, 255)
    if mode == "black": return (0, 0, 0)
    if mode.startswith("#") and len(mode) == 7: return _hex(mode)
    h, w = arr.shape[:2]
    edge = np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]])[:, :3]
    vals, counts = np.unique((edge // 8) * 8, axis=0, return_counts=True)
    return tuple(int(v) for v in vals[counts.argmax()])


def _label(mask):
    """4 邻域连通域(纯 numpy + 栈,无 scipy)。"""
    import numpy as np
    h, w = mask.shape
    lab = np.zeros((h, w), dtype=np.int32)
    n = 0
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys, xs):
        if lab[y0, x0]:
            continue
        n += 1
        stack = [(y0, x0)]; lab[y0, x0] = n
        while stack:
            y, x = stack.pop()
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                yy, xx = y + dy, x + dx
                if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not lab[yy, xx]:
                    lab[yy, xx] = n; stack.append((yy, xx))
    return lab, n


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8")
        except Exception: pass
    p = argparse.ArgumentParser(description="artboard AI 图集拆件")
    p.add_argument("image"); p.add_argument("--bg-color", default="auto"); p.add_argument("--tol", type=float, default=40)
    p.add_argument("--min-area", type=int, default=400); p.add_argument("--pad", type=int, default=8)
    p.add_argument("--outline", type=int, default=0); p.add_argument("--outline-color", default="#ffffff")
    p.add_argument("--out", default="parts")
    a = p.parse_args()
    if not os.path.isfile(a.image):
        emit({"ok": False, "error": "NOT_FOUND", "path": a.image}); return 1
    try:
        import numpy as np
        from PIL import Image, ImageDraw, ImageFilter
    except ImportError:
        emit({"ok": False, "error": "NO_DEPS", "hint": "pip install pillow numpy"}); return 1
    im = Image.open(a.image).convert("RGBA")
    arr = np.asarray(im).astype(np.int16)
    bg = _bg_rgb(arr, a.bg_color.lower())
    rgb = arr[..., :3]
    # 绿色优势判定:auto 模式下边缘色经 (edge//8)*8 量化,纯绿 #00FF00 会变成 (0,248,0),
    # 精确比较 == (0,255,0) 永远不触发;改为按通道优势识别绿幕。
    is_green = bg[1] >= 180 and bg[1] - max(bg[0], bg[2]) >= 80
    if is_green:
        d = rgb[..., 1] - np.maximum(rgb[..., 0], rgb[..., 2])
        fg = d < a.tol
        spill = (d > 0) & fg
        rgb = rgb.copy(); rgb[..., 1] = np.where(spill, np.maximum(rgb[..., 0], rgb[..., 2]), rgb[..., 1])
    else:
        fg = np.sqrt(((rgb - np.array(bg)) ** 2).sum(-1)) > a.tol
    fg &= arr[..., 3] > 16
    small = Image.fromarray((fg * 255).astype("uint8")).resize((max(1, im.width // 4), max(1, im.height // 4)), Image.NEAREST)
    lab_s, n = _label(np.asarray(small) > 0)
    lab = np.asarray(Image.fromarray(lab_s.astype(np.int32)).resize(im.size, Image.NEAREST))
    os.makedirs(a.out, exist_ok=True)
    clean = np.dstack([rgb.clip(0, 255), np.where(fg, arr[..., 3], 0)]).astype("uint8")
    comps = []
    for k in range(1, n + 1):
        m = (lab == k) & fg
        area = int(m.sum())
        if area < a.min_area:
            continue
        ys, xs = np.nonzero(m)
        comps.append((int(ys.min()), int(xs.min()), int(ys.max()), int(xs.max()), area, m))
    comps.sort(key=lambda c: (c[0] // 64, c[1]))
    dbg = im.convert("RGB"); dd = ImageDraw.Draw(dbg)
    index = []
    for i, (y0, x0, y1, x1, area, m) in enumerate(comps, 1):
        part = clean.copy(); part[..., 3] = np.where(m, part[..., 3], 0)
        y0p, x0p = max(0, y0 - a.pad), max(0, x0 - a.pad)
        y1p, x1p = min(im.height, y1 + a.pad + 1), min(im.width, x1 + a.pad + 1)
        tile = Image.fromarray(part[y0p:y1p, x0p:x1p])
        if a.outline > 0:
            alpha = tile.split()[3].filter(ImageFilter.MaxFilter(a.outline * 2 + 1))
            base = Image.new("RGBA", tile.size, _hex(a.outline_color) + (0,)); base.putalpha(alpha)
            tile = Image.alpha_composite(base, tile)
        f = os.path.join(a.out, f"part_{i:02d}.png"); tile.save(f)
        index.append({"id": i, "file": f, "bbox": [x0, y0, x1, y1], "center": [(x0 + x1) // 2, (y0 + y1) // 2], "area": area})
        dd.rectangle([x0, y0, x1, y1], outline="#FF3B30", width=3); dd.text((x0 + 4, y0 + 4), str(i), fill="#FF3B30")
    dbg_path = os.path.join(a.out, "debug_numbered.png"); dbg.save(dbg_path)
    json.dump(index, open(os.path.join(a.out, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    emit({"ok": bool(index), "cmd": "extract_parts", "bg": "#%02X%02X%02X" % bg, "count": len(index),
          "parts": index, "debug": dbg_path, "index": os.path.join(a.out, "index.json"),
          "hint": "" if index else "未分离出部件:调 --tol / --bg-color / --min-area"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
