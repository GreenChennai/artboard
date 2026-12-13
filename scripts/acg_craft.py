"""二次元二创海报与谷子周边图像处理工具箱（抠图 / 双层贴纸描边 / 残影 / 装饰 SVG / 镭射与专色版）。

用法:
  python scripts/acg_craft.py cutout  --in raw.webp --out hero.png [--split-islands stars_dir]
  python scripts/acg_craft.py sticker --in hero.png --out sticker.png --inner-color "#8b90e0" --inner-px 6 --outer-color "#ffffff" --outer-px 13
  python scripts/acg_craft.py svg     --kind sunburst|halftone|sparkles|badge-ring --out deco.svg
  python scripts/acg_craft.py holo    --kind prism|glitter --out holo.png
"""

import argparse
from collections import deque
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter


def emit(payload: dict, code: int = 0) -> int:
    print(json.dumps(payload, ensure_ascii=False))
    return code


def parse_hex(color: str) -> tuple[int, int, int, int]:
    c = color.strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) == 6:
        return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), 255
    if len(c) == 8:
        return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), int(c[6:8], 16)
    raise ValueError(f"invalid hex color: {color}")


def _connected_components_bool(mask: np.ndarray) -> tuple[np.ndarray, list[dict]]:
    """纯 NumPy/BFS 4-邻域连通域标记（零 scipy/cv2 依赖）。"""
    h, w = mask.shape
    labels = np.zeros((h, w), dtype=np.int32)
    comps: list[dict] = []
    cur = 0
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if labels[y0, x0] != 0:
            continue
        cur += 1
        q = deque([(y0, x0)])
        labels[y0, x0] = cur
        min_x = max_x = x0
        min_y = max_y = y0
        area = 0
        touches_border = False
        while q:
            y, x = q.popleft()
            area += 1
            if x < min_x:
                min_x = x
            if x > max_x:
                max_x = x
            if y < min_y:
                min_y = y
            if y > max_y:
                max_y = y
            if x == 0 or y == 0 or x == w - 1 or y == h - 1:
                touches_border = True
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and labels[ny, nx] == 0:
                    labels[ny, nx] = cur
                    q.append((ny, nx))
        comps.append({
            "id": cur, "area": area, "bbox": [min_x, min_y, max_x + 1, max_y + 1],
            "touches_border": touches_border,
        })
    return labels, comps


def cmd_cutout(args) -> int:
    if not os.path.isfile(args.inp):
        return emit({"ok": False, "error": "INPUT_NOT_FOUND", "path": args.inp}, 2)
    im = Image.open(args.inp).convert("RGBA")
    arr = np.array(im, dtype=np.uint8)
    h, w, _ = arr.shape
    rgb = arr[:, :, :3].astype(np.int16)

    corners = np.array([rgb[2, 2], rgb[2, w - 3], rgb[h - 3, 2], rgb[h - 3, w - 3]])
    bg_ref = np.median(corners, axis=0)
    dist = np.max(np.abs(rgb - bg_ref), axis=2)
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    luma = rgb.min(axis=2)

    bg_cand = (dist <= args.tol) & (sat <= args.sat_tol)
    labels, comps = _connected_components_bool(bg_cand)

    bg_mask = np.zeros((h, w), dtype=bool)
    for c in comps:
        if c["touches_border"]:
            bg_mask |= (labels == c["id"])

    if args.clear_holes:
        hole_cand = (dist <= min(args.tol, 7)) & (sat <= 4) & (luma >= 248) & (~bg_mask)
        h_labels, h_comps = _connected_components_bool(hole_cand)
        dark_line = rgb.mean(axis=2) < 175
        for c in h_comps:
            if c["area"] < 12:
                continue
            x0, y0, x1, y1 = c["bbox"]
            px0, py0 = max(0, x0 - 2), max(0, y0 - 2)
            px1, py1 = min(w, x1 + 2), min(h, y1 + 2)
            sub = (h_labels[py0:py1, px0:px1] == c["id"])
            dil = np.zeros_like(sub)
            dil[1:, :] |= sub[:-1, :]
            dil[:-1, :] |= sub[1:, :]
            dil[:, 1:] |= sub[:, :-1]
            dil[:, :-1] |= sub[:, 1:]
            ring = dil & (~sub)
            ring_cnt = int(ring.sum())
            if ring_cnt == 0:
                continue
            dark_ratio = float((ring & dark_line[py0:py1, px0:px1]).sum()) / ring_cnt
            if dark_ratio >= 0.38 or (c["area"] >= 180 and dark_ratio >= 0.25):
                bg_mask[py0:py1, px0:px1] |= sub

    fg_mask = ~bg_mask
    alpha = np.where(fg_mask, 255, 0).astype(np.uint8)
    dil_bg = np.zeros_like(bg_mask)
    dil_bg[1:, :] |= bg_mask[:-1, :]
    dil_bg[:-1, :] |= bg_mask[1:, :]
    dil_bg[:, 1:] |= bg_mask[:, :-1]
    dil_bg[:, :-1] |= bg_mask[:, 1:]
    edge = fg_mask & dil_bg
    edge_dist = np.clip((dist.astype(np.float32) - 4.0) / 36.0, 0.0, 1.0)
    alpha = np.where(edge & (dist < 40), (edge_dist * 255).astype(np.uint8), alpha)

    islands_saved = []
    if args.split_islands:
        os.makedirs(args.split_islands, exist_ok=True)
        fg_labels, fg_comps = _connected_components_bool(alpha > 20)
        if fg_comps:
            main_id = max(fg_comps, key=lambda c: c["area"])["id"]
            for idx, c in enumerate(sorted(fg_comps, key=lambda x: -x["area"])):
                if c["id"] == main_id or c["area"] < 60:
                    continue
                x0, y0, x1, y1 = c["bbox"]
                pad = 6
                px0, py0 = max(0, x0 - pad), max(0, y0 - pad)
                px1, py1 = min(w, x1 + pad), min(h, y1 + pad)
                sub_arr = arr[py0:py1, px0:px1].copy()
                sub_a = np.where(fg_labels[py0:py1, px0:px1] == c["id"], alpha[py0:py1, px0:px1], 0)
                sub_arr[:, :, 3] = sub_a
                ipath = os.path.join(args.split_islands, f"island_{idx}.png")
                Image.fromarray(sub_arr, "RGBA").save(ipath)
                islands_saved.append({"path": ipath, "bbox": c["bbox"], "area": c["area"]})
                if args.remove_islands:
                    alpha = np.where(fg_labels == c["id"], 0, alpha)

    out_arr = arr.copy()
    out_arr[:, :, 3] = alpha
    out_im = Image.fromarray(out_arr, "RGBA")
    if args.trim:
        bbox = out_im.getbbox()
        if bbox:
            out_im = out_im.crop(bbox)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    out_im.save(args.out)
    return emit({
        "ok": True, "cmd": "cutout", "out": args.out,
        "size": list(out_im.size), "islands": islands_saved,
    })


def _dilate_alpha(alpha_im: Image.Image, radius: int) -> Image.Image:
    if radius <= 0:
        return alpha_im
    a = np.array(alpha_im, dtype=np.uint8) > 120
    h, w = a.shape
    pad = radius + 2
    padded = np.pad(a, pad, mode="constant", constant_values=False)
    out = np.zeros_like(padded)
    step = 1 if radius <= 10 else 2
    for dy in range(-radius, radius + 1, step):
        max_dx = int(math.sqrt(radius * radius - dy * dy))
        for dx in range(-max_dx, max_dx + 1, step):
            out[pad + dy:pad + dy + h, pad + dx:pad + dx + w] |= a
    res = Image.fromarray((out[pad:pad + h, pad:pad + w].astype(np.uint8) * 255), "L")
    return res.filter(ImageFilter.GaussianBlur(radius=0.8))


def cmd_sticker(args) -> int:
    if not os.path.isfile(args.inp):
        return emit({"ok": False, "error": "INPUT_NOT_FOUND", "path": args.inp}, 2)
    hero = Image.open(args.inp).convert("RGBA")
    inner_r = int(args.inner_px)
    outer_r = int(args.outer_px)
    sx, sy = int(args.shadow_dx), int(args.shadow_dy)
    pad = max(outer_r + 8, abs(sx) + outer_r + 12, abs(sy) + outer_r + 12)

    cw, ch = hero.width + pad * 2, hero.height + pad * 2
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    padded_hero = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    padded_hero.paste(hero, (pad, pad))
    base_alpha = padded_hero.split()[3]

    outer_mask = _dilate_alpha(base_alpha, outer_r) if outer_r > 0 else base_alpha
    inner_mask = _dilate_alpha(base_alpha, inner_r) if inner_r > 0 else base_alpha

    if args.shadow_color:
        sc = parse_hex(args.shadow_color)
        sh_layer = Image.new("RGBA", (cw, ch), sc)
        sh_mask = ImageChops.offset(outer_mask, sx, sy)
        if args.halftone_shadow:
            yy, xx = np.mgrid[0:ch, 0:cw]
            period = 8
            dx_g = (xx % period) - period / 2.0
            dy_g = (yy % period) - period / 2.0
            dots = ((dx_g * dx_g + dy_g * dy_g) <= 7.5).astype(np.uint8) * 255
            sh_arr = np.minimum(np.array(sh_mask), dots)
            sh_mask = Image.fromarray(sh_arr, "L")
        sh_layer.putalpha(sh_mask.point(lambda p: int(p * sc[3] / 255)))
        canvas = Image.alpha_composite(canvas, sh_layer)

    if outer_r > 0 and args.outer_color:
        oc = parse_hex(args.outer_color)
        ol = Image.new("RGBA", (cw, ch), oc)
        ol.putalpha(outer_mask)
        canvas = Image.alpha_composite(canvas, ol)

    if inner_r > 0 and args.inner_color:
        ic = parse_hex(args.inner_color)
        il = Image.new("RGBA", (cw, ch), ic)
        il.putalpha(inner_mask)
        canvas = Image.alpha_composite(canvas, il)

    canvas = Image.alpha_composite(canvas, padded_hero)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    canvas.save(args.out)

    if args.echo_out:
        ec = parse_hex(args.echo_color)
        gray = hero.convert("L")
        g_arr = np.array(gray, dtype=np.float32) / 255.0
        a_arr = np.array(hero.split()[3], dtype=np.float32)
        out_echo = np.zeros((hero.height, hero.width, 4), dtype=np.uint8)
        for ch_i in range(3):
            out_echo[:, :, ch_i] = np.clip(ec[ch_i] * (0.45 + 0.55 * g_arr) + 255.0 * (0.35 * g_arr), 0, 255).astype(np.uint8)
        out_echo[:, :, 3] = np.clip(a_arr * args.echo_opacity, 0, 255).astype(np.uint8)
        os.makedirs(os.path.dirname(os.path.abspath(args.echo_out)), exist_ok=True)
        Image.fromarray(out_echo, "RGBA").save(args.echo_out)

    return emit({"ok": True, "cmd": "sticker", "out": args.out, "size": list(canvas.size)})


def cmd_svg(args) -> int:
    w, h = args.width, args.height
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">']
    if args.kind == "sunburst":
        cx, cy = w * args.cx, h * args.cy
        r = math.hypot(w, h) * 1.25
        rays = max(8, args.rays)
        parts.append(f'<rect width="{w}" height="{h}" fill="{args.c1}"/>')
        for i in range(0, rays, 2):
            a0 = 2 * math.pi * i / rays
            a1 = 2 * math.pi * (i + 1) / rays
            x1, y1 = cx + r * math.cos(a0), cy + r * math.sin(a0)
            x2, y2 = cx + r * math.cos(a1), cy + r * math.sin(a1)
            parts.append(f'<polygon points="{cx:.1f},{cy:.1f} {x1:.1f},{y1:.1f} {x2:.1f},{y2:.1f}" fill="{args.c2}"/>')
    elif args.kind == "halftone":
        centers = [(w * 0.16, h * 0.78, w * 0.34), (w * 0.52, h * 0.88, w * 0.32), (w * 0.86, h * 0.24, w * 0.30)]
        step = max(10, int(w / 52))
        parts.append(f'<g fill="{args.c1}" opacity="0.72">')
        for y in range(step // 2, h, step):
            for x in range(step // 2, w, step):
                strength = 0.0
                for cx, cy, rad in centers:
                    d = math.hypot(x - cx, y - cy) / rad
                    if d < 1.0:
                        strength = max(strength, (1.0 - d) ** 1.25)
                if strength > 0.08:
                    rr = strength * (step * 0.44)
                    parts.append(f'<circle cx="{x}" cy="{y}" r="{rr:.2f}"/>')
        parts.append("</g>")
    elif args.kind == "sparkles":
        rng = np.random.default_rng(args.seed)
        parts.append("<g>")
        for _ in range(args.count):
            px = float(rng.uniform(w * 0.06, w * 0.94))
            py = float(rng.uniform(h * 0.06, h * 0.94))
            if math.hypot((px - w * 0.5) / (w * 0.5), (py - h * 0.48) / (h * 0.5)) < args.exclude_r:
                continue
            s = float(rng.uniform(w * 0.014, w * 0.042))
            col = args.c1 if rng.random() > 0.42 else args.c2
            d = (f"M {px:.1f} {py - s:.1f} Q {px:.1f} {py:.1f} {px + s:.1f} {py:.1f} "
                 f"Q {px:.1f} {py:.1f} {px:.1f} {py + s:.1f} Q {px:.1f} {py:.1f} {px - s:.1f} {py:.1f} "
                 f"Q {px:.1f} {py:.1f} {px:.1f} {py - s:.1f} Z")
            parts.append(f'<path d="{d}" fill="{col}" stroke="#ffffff" stroke-width="2" paint-order="stroke fill"/>')
        parts.append("</g>")
    elif args.kind == "badge-ring":
        cx, cy = w / 2.0, h / 2.0
        r = min(w, h) * 0.46
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" stroke="{args.c1}" stroke-width="4" stroke-dasharray="14 8"/>')
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.93:.1f}" fill="none" stroke="#ffffff" stroke-width="2.5" opacity="0.85"/>')
        for k in range(12):
            ang = 2 * math.pi * k / 12.0
            sx, sy = cx + r * math.cos(ang), cy + r * math.sin(ang)
            ss = 10 if k % 3 == 0 else 5
            d = f"M {sx:.1f} {sy - ss:.1f} Q {sx:.1f} {sy:.1f} {sx + ss:.1f} {sy:.1f} Q {sx:.1f} {sy:.1f} {sx:.1f} {sy + ss:.1f} Q {sx:.1f} {sy:.1f} {sx - ss:.1f} {sy:.1f} Z"
            parts.append(f'<path d="{d}" fill="{args.c2}" stroke="#ffffff" stroke-width="2" paint-order="stroke fill"/>')
    parts.append("</svg>")
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    return emit({"ok": True, "cmd": "svg", "kind": args.kind, "out": args.out})


def cmd_holo(args) -> int:
    w, h = args.width, args.height
    rng = np.random.default_rng(args.seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx, ny = xx / max(w, 1), yy / max(h, 1)

    if args.kind == "glitter":
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        palette = [(255, 255, 255), (140, 238, 255), (255, 165, 238), (255, 232, 148), (186, 174, 255)]
        for _ in range(int(w * h / 420)):
            x = int(rng.integers(0, w))
            y = int(rng.integers(0, h))
            r = int(rng.choice([1, 1, 2, 2, 3]))
            col = palette[int(rng.integers(0, len(palette)))]
            al = int(rng.integers(90, 235))
            draw.ellipse((x - r, y - r, x + r, y + r), fill=(*col, al))
        for _ in range(28):
            x = int(rng.integers(20, max(21, w - 20)))
            y = int(rng.integers(20, max(21, h - 20)))
            arm = int(rng.integers(6, 16))
            col = palette[int(rng.integers(0, len(palette)))]
            draw.line((x - arm, y, x + arm, y), fill=(*col, 220), width=2)
            draw.line((x, y - arm, x, y + arm), fill=(*col, 220), width=2)
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        canvas.save(args.out)
        return emit({"ok": True, "cmd": "holo", "kind": "glitter", "out": args.out})

    phase = (nx * 1.45 + ny * 0.85) * 2.0 * math.pi
    r = np.clip((0.55 + 0.45 * np.sin(phase + 0.0)) * 255, 0, 255)
    g = np.clip((0.55 + 0.45 * np.sin(phase + 2.1)) * 255, 0, 255)
    b = np.clip((0.55 + 0.45 * np.sin(phase + 4.2)) * 255, 0, 255)
    band = np.clip((np.sin((nx * 2.6 - ny * 1.2) * math.pi) ** 2) * 165, 0, 180)
    arr = np.stack([r, g, b, band], axis=-1).astype(np.uint8)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    Image.fromarray(arr, "RGBA").save(args.out)
    return emit({"ok": True, "cmd": "holo", "kind": "prism", "out": args.out})


def main() -> int:
    ap = argparse.ArgumentParser(description="二次元二创海报与谷子周边图像处理工具箱")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_cut = sub.add_parser("cutout", help="白底动漫立绘智能抠图（保护白衣白袜、清理内部白洞、拆分浮空星光）")
    p_cut.add_argument("--in", dest="inp", required=True)
    p_cut.add_argument("--out", required=True)
    p_cut.add_argument("--tol", type=int, default=16)
    p_cut.add_argument("--sat-tol", type=int, default=14)
    p_cut.add_argument("--no-clear-holes", dest="clear_holes", action="store_false", default=True)
    p_cut.add_argument("--split-islands", default="")
    p_cut.add_argument("--remove-islands", action="store_true")
    p_cut.add_argument("--trim", action="store_true")

    p_st = sub.add_parser("sticker", help="施加双层模切贴纸边、彩色/网点投影与单色残影")
    p_st.add_argument("--in", dest="inp", required=True)
    p_st.add_argument("--out", required=True)
    p_st.add_argument("--inner-color", default="#8b90e0")
    p_st.add_argument("--inner-px", type=int, default=6)
    p_st.add_argument("--outer-color", default="#ffffff")
    p_st.add_argument("--outer-px", type=int, default=13)
    p_st.add_argument("--shadow-color", default="")
    p_st.add_argument("--shadow-dx", type=int, default=14)
    p_st.add_argument("--shadow-dy", type=int, default=14)
    p_st.add_argument("--halftone-shadow", action="store_true")
    p_st.add_argument("--echo-out", default="")
    p_st.add_argument("--echo-color", default="#9f88cd")
    p_st.add_argument("--echo-opacity", type=float, default=0.35)

    p_svg = sub.add_parser("svg", help="生成二次元放射光芒/径向网点/四角星/吧唧星环 SVG")
    p_svg.add_argument("--kind", choices=["sunburst", "halftone", "sparkles", "badge-ring"], required=True)
    p_svg.add_argument("--out", required=True)
    p_svg.add_argument("--width", type=int, default=1000)
    p_svg.add_argument("--height", type=int, default=1000)
    p_svg.add_argument("--cx", type=float, default=0.5)
    p_svg.add_argument("--cy", type=float, default=0.66)
    p_svg.add_argument("--rays", type=int, default=28)
    p_svg.add_argument("--c1", default="#92b6ff")
    p_svg.add_argument("--c2", default="#b8cbff")
    p_svg.add_argument("--count", type=int, default=32)
    p_svg.add_argument("--exclude-r", type=float, default=0.48)
    p_svg.add_argument("--seed", type=int, default=7)

    p_h = sub.add_parser("holo", help="生成镭射虹彩与双闪银葱细闪透明贴图")
    p_h.add_argument("--kind", choices=["prism", "glitter"], required=True)
    p_h.add_argument("--out", required=True)
    p_h.add_argument("--width", type=int, default=1200)
    p_h.add_argument("--height", type=int, default=800)
    p_h.add_argument("--seed", type=int, default=42)

    args = ap.parse_args()
    if args.cmd == "cutout":
        return cmd_cutout(args)
    if args.cmd == "sticker":
        return cmd_sticker(args)
    if args.cmd == "svg":
        return cmd_svg(args)
    return cmd_holo(args)


if __name__ == "__main__":
    sys.exit(main())
