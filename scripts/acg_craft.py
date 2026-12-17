"""二次元二创海报与谷子周边图像处理工具箱（抠图 / 双层贴纸描边 / 残影 / 装饰 SVG / 镭射与专色分版 / 邮票刀模 / 新艺术星盘 / 吧唧3D拱面 / 1-bit抖动）。

用法:
  python scripts/acg_craft.py cutout        --in raw.webp --out hero.png [--split-islands stars_dir]
  python scripts/acg_craft.py sticker       --in hero.png --out sticker.png --inner-color "#8b90e0" --inner-px 6 --outer-color "#ffffff" --outer-px 13
  python scripts/acg_craft.py svg           --kind sunburst|halftone|sparkles|badge-ring --out deco.svg
  python scripts/acg_craft.py holo          --kind prism|glitter|broken-glass --out holo.png
  python scripts/acg_craft.py spot-plates   --hero hero.png --width 2100 --height 700 --white-out white.png --foil-out foil.png
  python scripts/acg_craft.py ticket-die    --kind stamp|concave|scallop --width 1400 --height 560 --out die.svg
  python scripts/acg_craft.py nouveau-frame --kind tarot-compass|arch-card|badge-back --width 1000 --height 1400 --out frame.svg
  python scripts/acg_craft.py badge-mockup  --in art.png --out badge3d.png [--glitter 0.35]
  python scripts/acg_craft.py dither-fx     --in art.png --kind bayer1bit|halftone|crt-slice --out fx.png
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

    if args.kind == "broken-glass":
        # Procedural Voronoi broken-glass holographic facets (碎玻璃/方碎镭射底纹)
        n_pts = max(40, int(w * h / 6500))
        px = rng.uniform(0, w, size=n_pts)
        py = rng.uniform(0, h, size=n_pts)
        # Downsampled Voronoi grid then upscaled cleanly with nearest-neighbor crisp facets
        sw, sh = max(120, w // 4), max(80, h // 4)
        syy, sxx = np.mgrid[0:sh, 0:sw].astype(np.float32)
        sxx_s = sxx * (w / sw)
        syy_s = syy * (h / sh)
        best_d = np.full((sh, sw), 1e18, dtype=np.float32)
        best_i = np.zeros((sh, sw), dtype=np.int32)
        for idx in range(n_pts):
            d2 = (sxx_s - px[idx]) ** 2 + (syy_s - py[idx]) ** 2
            m = d2 < best_d
            best_d[m] = d2[m]
            best_i[m] = idx
        hues = rng.uniform(0, 2 * math.pi, size=n_pts)
        alphas = rng.uniform(45, 185, size=n_pts)
        ph = hues[best_i] + (sxx / sw) * 2.2
        r = np.clip((0.55 + 0.45 * np.sin(ph)) * 255, 0, 255).astype(np.uint8)
        g = np.clip((0.55 + 0.45 * np.sin(ph + 2.09)) * 255, 0, 255).astype(np.uint8)
        b = np.clip((0.55 + 0.45 * np.sin(ph + 4.18)) * 255, 0, 255).astype(np.uint8)
        a = alphas[best_i].astype(np.uint8)
        small = Image.fromarray(np.stack([r, g, b, a], axis=-1), "RGBA")
        out_im = small.resize((w, h), Image.Resampling.NEAREST)
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        out_im.save(args.out)
        return emit({"ok": True, "cmd": "holo", "kind": "broken-glass", "out": args.out})

    phase = (nx * 1.45 + ny * 0.85) * 2.0 * math.pi
    r = np.clip((0.55 + 0.45 * np.sin(phase + 0.0)) * 255, 0, 255)
    g = np.clip((0.55 + 0.45 * np.sin(phase + 2.1)) * 255, 0, 255)
    b = np.clip((0.55 + 0.45 * np.sin(phase + 4.2)) * 255, 0, 255)
    band = np.clip((np.sin((nx * 2.6 - ny * 1.2) * math.pi) ** 2) * 165, 0, 180)
    arr = np.stack([r, g, b, band], axis=-1).astype(np.uint8)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    Image.fromarray(arr, "RGBA").save(args.out)
    return emit({"ok": True, "cmd": "holo", "kind": "prism", "out": args.out})


def cmd_spot_plates(args) -> int:
    """基于真实透明立绘 Alpha 通道生成印前白墨黑版与局部烫金/逆向UV红版（人物 100% 镂空防糊脸）。"""
    if not os.path.isfile(args.hero):
        return emit({"ok": False, "error": "HERO_NOT_FOUND", "path": args.hero}, 2)
    w, h = int(args.width), int(args.height)
    hero = Image.open(args.hero).convert("RGBA")
    if args.hero_box:
        bx, by, bw, bh = [int(x) for x in args.hero_box.split(",")]
    else:
        scale = min((w * 0.82) / max(1, hero.width), (h * 0.92) / max(1, hero.height))
        bw, bh = int(hero.width * scale), int(hero.height * scale)
        bx, by = (w - bw) // 2, h - bh
    hero_resized = hero.resize((max(1, bw), max(1, bh)), Image.Resampling.LANCZOS)
    hero_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hero_layer.paste(hero_resized, (bx, by), hero_resized)
    hero_alpha = np.array(hero_layer.split()[3], dtype=np.uint8) > 32

    # 1. White ink plate (K100 black where hero sits so silver/holo card stays opaque under skin)
    white_plate = np.full((h, w, 3), 255, dtype=np.uint8)
    if args.keepout_px > 0:
        dil_im = _dilate_alpha(Image.fromarray(hero_alpha.astype(np.uint8) * 255, "L"), int(args.keepout_px))
        hero_keep = np.array(dil_im, dtype=np.uint8) > 80
    else:
        hero_keep = hero_alpha
    white_plate[hero_alpha] = (18, 18, 18)

    # 2. Foil / Reverse-UV spot red plate (#D62828 on deco/border, strictly knocked out over hero)
    foil_plate = np.full((h, w, 3), 255, dtype=np.uint8)
    if args.deco_mask and os.path.isfile(args.deco_mask):
        dm = Image.open(args.deco_mask).convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)
        deco_bool = np.array(dm.split()[3], dtype=np.uint8) > 40
    else:
        # Default refined diagonal pinstripe + ornate double border mask
        yy, xx = np.mgrid[0:h, 0:w]
        pad = max(14, int(min(w, h) * 0.04))
        border_outer = (
            ((xx >= pad) & (xx <= pad + 4)) | ((xx >= w - pad - 4) & (xx <= w - pad))
            | ((yy >= pad) & (yy <= pad + 4)) | ((yy >= h - pad - 4) & (yy <= h - pad))
        ) & (xx >= pad) & (xx <= w - pad) & (yy >= pad) & (yy <= h - pad)
        pad2 = pad + 10
        border_inner = (
            ((xx >= pad2) & (xx <= pad2 + 2)) | ((xx >= w - pad2 - 2) & (xx <= w - pad2))
            | ((yy >= pad2) & (yy <= pad2 + 2)) | ((yy >= h - pad2 - 2) & (yy <= h - pad2))
        ) & (xx >= pad2) & (xx <= w - pad2) & (yy >= pad2) & (yy <= h - pad2)
        stripes = (((xx + yy) % 24) < 3) & (xx > pad2 + 6) & (xx < w - pad2 - 6) & (yy > pad2 + 6) & (yy < h - pad2 - 6)
        deco_bool = border_outer | border_inner | stripes
    foil_bool = deco_bool & (~hero_keep)
    foil_plate[foil_bool] = (214, 40, 40)

    os.makedirs(os.path.dirname(os.path.abspath(args.white_out)), exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.foil_out)), exist_ok=True)
    Image.fromarray(white_plate, "RGB").save(args.white_out)
    Image.fromarray(foil_plate, "RGB").save(args.foil_out)
    return emit({
        "ok": True,
        "cmd": "spot-plates",
        "white_out": args.white_out,
        "foil_out": args.foil_out,
        "hero_coverage_pct": round(float(hero_alpha.mean()) * 100, 2),
        "foil_coverage_pct": round(float(foil_bool.mean()) * 100, 2),
        "hero_foil_overlap_px": int((foil_bool & hero_alpha).sum()),
    })


def cmd_ticket_die(args) -> int:
    """生成镭射票/异形票根 SVG 刀模轮廓（邮票锯齿+半圆撕裂豁口 / 欧式内凹双线框 / 竖版波浪票根）。"""
    w, h = int(args.width), int(args.height)
    c_stroke = args.stroke
    c_fill = args.fill
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">']
    if args.kind == "stamp":
        # Stamp perforated short edges + top/bottom semicircular tear notches at split ratio
        split_x = w * args.split
        nr = max(14.0, min(w, h) * 0.045)
        r_tooth = max(6.0, h / 28.0)
        pitch = r_tooth * 2.55
        n_teeth = max(4, int((h - 2 * r_tooth * 2.4) / pitch))
        margin_y = (h - (n_teeth - 1) * pitch) / 2.0
        d = [f"M 0 0 L {split_x - nr:.1f} 0 A {nr:.1f} {nr:.1f} 0 0 0 {split_x + nr:.1f} 0 L {w} 0"]
        # Right scalloped edge
        for i in range(n_teeth):
            cy = margin_y + i * pitch
            d.append(f"L {w} {cy - r_tooth:.1f} A {r_tooth:.1f} {r_tooth:.1f} 0 0 0 {w} {cy + r_tooth:.1f}")
        d.append(f"L {w} {h} L {split_x + nr:.1f} {h} A {nr:.1f} {nr:.1f} 0 0 0 {split_x - nr:.1f} {h} L 0 {h}")
        # Left scalloped edge (bottom to top)
        for i in range(n_teeth - 1, -1, -1):
            cy = margin_y + i * pitch
            d.append(f"L 0 {cy + r_tooth:.1f} A {r_tooth:.1f} {r_tooth:.1f} 0 0 0 0 {cy - r_tooth:.1f}")
        d.append("Z")
        parts.append(f'<path d="{" ".join(d)}" fill="{c_fill}" stroke="{c_stroke}" stroke-width="2.5"/>')
        parts.append(
            f'<line x1="{split_x:.1f}" y1="{nr + 8:.1f}" x2="{split_x:.1f}" y2="{h - nr - 8:.1f}" '
            f'stroke="{c_stroke}" stroke-width="2" stroke-dasharray="7 7" opacity="0.72"/>'
        )
    elif args.kind == "concave":
        # European ornate concave-corner double thin frame + 4-point diamond stars
        m = max(12.0, min(w, h) * 0.032)
        cr = max(18.0, min(w, h) * 0.065)
        for inset, sw, op in ((m, 2.2, 0.92), (m + 9, 1.1, 0.68)):
            x0, y0, x1, y1 = inset, inset, w - inset, h - inset
            r = max(8.0, cr - (inset - m) * 0.35)
            path_d = (
                f"M {x0 + r:.1f} {y0:.1f} L {x1 - r:.1f} {y0:.1f} "
                f"A {r:.1f} {r:.1f} 0 0 0 {x1:.1f} {y0 + r:.1f} L {x1:.1f} {y1 - r:.1f} "
                f"A {r:.1f} {r:.1f} 0 0 0 {x1 - r:.1f} {y1:.1f} L {x0 + r:.1f} {y1:.1f} "
                f"A {r:.1f} {r:.1f} 0 0 0 {x0:.1f} {y1 - r:.1f} L {x0:.1f} {y0 + r:.1f} "
                f"A {r:.1f} {r:.1f} 0 0 0 {x0 + r:.1f} {y0:.1f} Z"
            )
            parts.append(f'<path d="{path_d}" fill="{c_fill if inset == m else "none"}" stroke="{c_stroke}" stroke-width="{sw}" opacity="{op}"/>')
        for sx, sy in ((m + cr * 0.35, m + cr * 0.35), (w - m - cr * 0.35, m + cr * 0.35),
                       (m + cr * 0.35, h - m - cr * 0.35), (w - m - cr * 0.35, h - m - cr * 0.35)):
            s = cr * 0.24
            parts.append(
                f'<path d="M {sx:.1f} {sy - s:.1f} Q {sx:.1f} {sy:.1f} {sx + s:.1f} {sy:.1f} '
                f'Q {sx:.1f} {sy:.1f} {sx:.1f} {sy + s:.1f} Q {sx:.1f} {sy:.1f} {sx - s:.1f} {sy:.1f} Z" fill="{c_stroke}"/>'
            )
    else:
        # Vertical ticket with diagonal wavy tear divider near bottom
        split_y = h * args.split
        nr = max(14.0, w * 0.045)
        parts.append(
            f'<path d="M 12 0 L {w - 12} 0 Q {w} 0 {w} 12 L {w} {split_y - nr:.1f} '
            f'A {nr:.1f} {nr:.1f} 0 0 0 {w} {split_y + nr:.1f} L {w} {h - 12} '
            f'Q {w} {h} {w - 12} {h} L 12 {h} Q 0 {h} 0 {h - 12} L 0 {split_y + nr:.1f} '
            f'A {nr:.1f} {nr:.1f} 0 0 0 0 {split_y - nr:.1f} L 0 12 Q 0 0 12 0 Z" '
            f'fill="{c_fill}" stroke="{c_stroke}" stroke-width="2.2"/>'
        )
        wave = [f"M {nr + 6:.1f} {split_y:.1f}"]
        step = max(14.0, (w - 2 * nr - 12) / 14.0)
        x = nr + 6.0
        toggle = 1
        while x + step <= w - nr - 6.0:
            wave.append(f"Q {x + step * 0.5:.1f} {split_y + toggle * 6.0:.1f} {x + step:.1f} {split_y:.1f}")
            x += step
            toggle = -toggle
        parts.append(f'<path d="{" ".join(wave)}" fill="none" stroke="{c_stroke}" stroke-width="1.8" opacity="0.78"/>')
    parts.append("</svg>")
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    return emit({"ok": True, "cmd": "ticket-die", "kind": args.kind, "out": args.out})


def cmd_nouveau_frame(args) -> int:
    """程序化生成新艺术星月卷草/八芒星十二月相塔罗星盘/外方内圆吧唧背卡矢量 SVG。"""
    w, h = int(args.width), int(args.height)
    cx, cy = w / 2.0, h / 2.0
    bg = args.bg
    gold = args.accent
    sub = args.sub_accent
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">']
    parts.append(
        f'<defs><pattern id="diag45" width="16" height="16" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<line x1="0" y1="0" x2="0" y2="16" stroke="{gold}" stroke-width="1.2" opacity="0.14"/></pattern></defs>'
    )
    if bg != "none":
        parts.append(f'<rect width="{w}" height="{h}" fill="{bg}"/>')
        parts.append(f'<rect width="{w}" height="{h}" fill="url(#diag45)"/>')

    # Double ornate outer border with concave corners
    m = min(w, h) * 0.042
    cr = min(w, h) * 0.055
    for inset, sw, op in ((m, 2.2, 0.92), (m + 10, 1.1, 0.65)):
        x0, y0, x1, y1 = inset, inset, w - inset, h - inset
        r = max(10.0, cr - (inset - m) * 0.35)
        d = (
            f"M {x0 + r:.1f} {y0:.1f} L {x1 - r:.1f} {y0:.1f} A {r:.1f} {r:.1f} 0 0 0 {x1:.1f} {y0 + r:.1f} "
            f"L {x1:.1f} {y1 - r:.1f} A {r:.1f} {r:.1f} 0 0 0 {x1 - r:.1f} {y1:.1f} "
            f"L {x0 + r:.1f} {y1:.1f} A {r:.1f} {r:.1f} 0 0 0 {x0:.1f} {y1 - r:.1f} "
            f"L {x0:.1f} {y0 + r:.1f} A {r:.1f} {r:.1f} 0 0 0 {x0 + r:.1f} {y0:.1f} Z"
        )
        parts.append(f'<path d="{d}" fill="none" stroke="{gold}" stroke-width="{sw}" opacity="{op}"/>')

    def star4(x: float, y: float, s: float, col: str, op: float = 0.95) -> str:
        return (
            f'<path d="M {x:.1f} {y - s:.1f} Q {x:.1f} {y:.1f} {x + s:.1f} {y:.1f} '
            f'Q {x:.1f} {y:.1f} {x:.1f} {y + s:.1f} Q {x:.1f} {y:.1f} {x - s:.1f} {y:.1f} Z" '
            f'fill="{col}" opacity="{op}"/>'
        )

    if args.kind == "tarot-compass":
        R = min(w, h) * 0.33
        # Concentric astrolabe rings + radial degree ticks
        for frac, sw, dash, op in ((1.0, 2.0, "", 0.88), (0.92, 1.0, "4 5", 0.65),
                                   (0.76, 1.5, "", 0.8), (0.52, 1.2, "2 6", 0.65), (0.28, 1.6, "", 0.88)):
            da = f' stroke-dasharray="{dash}"' if dash else ""
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{R * frac:.1f}" fill="none" stroke="{gold}" stroke-width="{sw}"{da} opacity="{op}"/>')
        # 24 delicate radiating rays
        for k in range(24):
            a = 2 * math.pi * k / 24.0
            r0 = R * (0.28 if k % 2 == 0 else 0.76)
            r1 = R * (1.06 if k % 3 == 0 else 0.92)
            parts.append(
                f'<line x1="{cx + r0 * math.cos(a):.1f}" y1="{cy + r0 * math.sin(a):.1f}" '
                f'x2="{cx + r1 * math.cos(a):.1f}" y2="{cy + r1 * math.sin(a):.1f}" '
                f'stroke="{gold}" stroke-width="{1.3 if k % 3 == 0 else 0.7}" opacity="0.55"/>'
            )
        # Central 8-point compass star (4 major + 4 minor)
        pts_major = []
        for k in range(16):
            a = math.pi * k / 8.0 - math.pi / 2.0
            rr = R * (0.72 if k % 4 == 0 else (0.48 if k % 2 == 0 else 0.14))
            pts_major.append(f"{cx + rr * math.cos(a):.1f},{cy + rr * math.sin(a):.1f}")
        parts.append(f'<polygon points="{" ".join(pts_major)}" fill="none" stroke="{gold}" stroke-width="2.0"/>')
        parts.append(star4(cx, cy, R * 0.22, gold, 0.92))
        parts.append(star4(cx, cy, R * 0.10, sub, 0.95))
        # 12 moon phases around outer ring
        mr = R * 0.068
        for k in range(12):
            a = 2 * math.pi * k / 12.0 - math.pi / 2.0
            mx, my = cx + R * 0.84 * math.cos(a), cy + R * 0.84 * math.sin(a)
            parts.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="{mr:.1f}" fill="{gold if k % 3 == 0 else "none"}" stroke="{gold}" stroke-width="1.3"/>')
            if k % 3 != 0:
                dx = mr * (0.45 if k < 6 else -0.45)
                parts.append(f'<circle cx="{mx + dx:.1f}" cy="{my:.1f}" r="{mr * 0.82:.1f}" fill="{bg if bg != "none" else "#1A2652"}"/>')
        # Top & bottom symmetric crescent moons + laurel arcs
        for sign in (-1, 1):
            my = cy + sign * (h * 0.385)
            parts.append(f'<circle cx="{cx:.1f}" cy="{my:.1f}" r="{R * 0.15:.1f}" fill="{gold}" opacity="0.9"/>')
            parts.append(f'<circle cx="{cx:.1f}" cy="{my - sign * R * 0.05:.1f}" r="{R * 0.13:.1f}" fill="{bg if bg != "none" else "#1A2652"}"/>')
            parts.append(star4(cx, my - sign * R * 0.09, R * 0.065, sub, 0.95))
            # Symmetrical vine curls
            for sx in (-1, 1):
                parts.append(
                    f'<path d="M {cx + sx * R * 0.22:.1f} {my:.1f} C {cx + sx * R * 0.65:.1f} {my - sign * R * 0.14:.1f} '
                    f'{cx + sx * R * 0.95:.1f} {my + sign * R * 0.12:.1f} {cx + sx * R * 1.12:.1f} {my - sign * R * 0.22:.1f}" '
                    f'fill="none" stroke="{gold}" stroke-width="1.8" opacity="0.82"/>'
                )
    elif args.kind == "badge-back":
        # Square backing card tailored around a centered circular badge cutout
        R = min(w, h) * 0.35
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{R * 1.12:.1f}" fill="none" stroke="{gold}" stroke-width="1.8" opacity="0.85"/>')
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{R * 1.18:.1f}" fill="none" stroke="{gold}" stroke-width="1.0" stroke-dasharray="5 6" opacity="0.65"/>')
        # Corner symmetric Art Nouveau arches & stars
        for sx in (-1, 1):
            for sy in (-1, 1):
                px = cx + sx * (w * 0.37)
                py = cy + sy * (h * 0.37)
                parts.append(star4(px, py, min(w, h) * 0.032, gold, 0.92))
                parts.append(
                    f'<path d="M {cx + sx * R * 0.92:.1f} {cy + sy * R * 0.52:.1f} '
                    f'Q {cx + sx * w * 0.42:.1f} {cy + sy * h * 0.22:.1f} {px:.1f} {py - sy * 22:.1f}" '
                    f'fill="none" stroke="{gold}" stroke-width="1.8" opacity="0.82"/>'
                )
                parts.append(
                    f'<path d="M {cx + sx * R * 0.52:.1f} {cy + sy * R * 0.92:.1f} '
                    f'Q {cx + sx * w * 0.22:.1f} {cy + sy * h * 0.42:.1f} {px - sx * 22:.1f} {py:.1f}" '
                    f'fill="none" stroke="{sub}" stroke-width="1.3" opacity="0.72"/>'
                )
        for ang_deg in range(0, 360, 30):
            a = math.radians(ang_deg)
            sx_p, sy_p = cx + R * 1.15 * math.cos(a), cy + R * 1.15 * math.sin(a)
            parts.append(star4(sx_p, sy_p, 8.0 if ang_deg % 90 == 0 else 4.2, gold if ang_deg % 60 == 0 else sub, 0.88))
    else:
        # Art Nouveau arched window frame for polaroids / shikishi / postcards
        aw, ah = w * 0.78, h * 0.64
        ax0, ay0 = (w - aw) / 2.0, h * 0.09
        r_arch = aw / 2.0
        arch_d = (
            f"M {ax0:.1f} {ay0 + ah:.1f} L {ax0:.1f} {ay0 + r_arch:.1f} "
            f"A {r_arch:.1f} {r_arch:.1f} 0 0 1 {ax0 + aw:.1f} {ay0 + r_arch:.1f} "
            f"L {ax0 + aw:.1f} {ay0 + ah:.1f} Z"
        )
        parts.append(f'<path d="{arch_d}" fill="none" stroke="{gold}" stroke-width="2.4"/>')
        parts.append(star4(cx, ay0 - 14, 14, gold, 0.95))
        for sx in (-1, 1):
            parts.append(star4(cx + sx * (aw * 0.45), ay0 + ah + 28, 11, sub, 0.88))

    parts.append("</svg>")
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    return emit({"ok": True, "cmd": "nouveau-frame", "kind": args.kind, "out": args.out})


def cmd_badge_mockup(args) -> int:
    """将平面圆形吧唧稿件渲染为带 3D 球面高光弧、金属卷边暗影、银葱双闪星点与落地柔影的实体 Mockup。"""
    if not os.path.isfile(args.inp):
        return emit({"ok": False, "error": "INPUT_NOT_FOUND", "path": args.inp}, 2)
    size = int(args.size)
    pad = int(size * 0.14)
    cw = size + pad * 2
    src = Image.open(args.inp).convert("RGBA")
    # Center square crop
    side = min(src.width, src.height)
    left = (src.width - side) // 2
    top = (src.height - side) // 2
    sq = src.crop((left, top, left + side, top + side)).resize((size, size), Image.Resampling.LANCZOS)
    arr = np.array(sq, dtype=np.float32)

    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    nx = (xx - size * 0.5) / (size * 0.5)
    ny = (yy - size * 0.5) / (size * 0.5)
    rr = np.sqrt(nx * nx + ny * ny)
    inside = rr <= 1.0
    nz = np.sqrt(np.clip(1.0 - rr * rr, 0.0, 1.0))

    # 1. Subtle spherical dome shading + outer metal crimp rim darkening
    rim_shade = np.clip(1.0 - np.power(np.clip(rr, 0.0, 1.0), 5.0) * 0.38, 0.58, 1.0)
    # 2. Top-left soft studio window highlight arc
    lx, ly, lz = -0.52, -0.58, 0.63
    ndotl = np.clip(nx * lx + ny * ly + nz * lz, 0.0, 1.0)
    spec_broad = np.power(ndotl, 7.0) * 0.24
    # Crisp curved window reflection band near upper-left
    arc_mask = np.exp(-((rr - 0.80) / 0.10) ** 2) * np.clip((-nx * 0.72 - ny * 0.69), 0.0, 1.0) ** 2.2 * 0.34
    # Subtle bottom-right bounce rim
    bounce = np.exp(-((rr - 0.90) / 0.06) ** 2) * np.clip((nx * 0.68 + ny * 0.73), 0.0, 1.0) ** 2.0 * 0.20
    # Fine anisotropic radial brushed sheen
    ang = np.arctan2(ny, nx)
    brushed = (np.sin(ang * 2.0 + 0.6) ** 2) * 0.06 * (1.0 - 0.3 * rr)

    # 3. Double-glitter silver micro-flakes
    glitter_amt = float(args.glitter)
    glitter = np.zeros((size, size, 3), dtype=np.float32)
    if glitter_amt > 0:
        rng = np.random.default_rng(int(args.seed))
        n_flakes = int(size * size * 0.0045 * glitter_amt)
        fx = rng.integers(2, size - 2, size=n_flakes)
        fy = rng.integers(2, size - 2, size=n_flakes)
        f_cols = np.array([[255, 255, 255], [210, 238, 255], [255, 236, 196], [225, 212, 255]], dtype=np.float32)
        c_idx = rng.integers(0, len(f_cols), size=n_flakes)
        f_int = rng.uniform(0.35, 1.0, size=n_flakes) * glitter_amt
        for i in range(n_flakes):
            if inside[fy[i], fx[i]]:
                col = f_cols[c_idx[i]] * f_int[i]
                glitter[fy[i] - 1:fy[i] + 2, fx[i] - 1:fx[i] + 2] = np.maximum(
                    glitter[fy[i] - 1:fy[i] + 2, fx[i] - 1:fx[i] + 2], col * 0.55
                )
                glitter[fy[i], fx[i]] = np.maximum(glitter[fy[i], fx[i]], col)

    rgb = arr[:, :, :3] * rim_shade[:, :, None]
    rgb = rgb + (spec_broad + arc_mask + bounce + brushed)[:, :, None] * 255.0 + glitter
    rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    # Smooth anti-aliased circular edge
    aa_alpha = np.clip((1.0 - rr) * (size * 0.45), 0.0, 1.0)
    alpha = (aa_alpha * 255.0).astype(np.uint8)
    badge_im = Image.fromarray(np.dstack([rgb, alpha]), "RGBA")

    # Compose onto padded canvas with realistic soft grounded drop shadow
    canvas = Image.new("RGBA", (cw, cw), (0, 0, 0, 0))
    sh_mask = Image.new("L", (cw, cw), 0)
    sh_draw = ImageDraw.Draw(sh_mask)
    off_x, off_y = int(size * 0.025), int(size * 0.042)
    sh_draw.ellipse((pad + off_x, pad + off_y, pad + size + off_x, pad + size + off_y), fill=145)
    sh_mask = sh_mask.filter(ImageFilter.GaussianBlur(radius=max(6, size * 0.038)))
    sh_layer = Image.new("RGBA", (cw, cw), (10, 14, 32, 255))
    sh_layer.putalpha(sh_mask)
    canvas = Image.alpha_composite(canvas, sh_layer)
    canvas.paste(badge_im, (pad, pad), badge_im)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    canvas.save(args.out)
    return emit({"ok": True, "cmd": "badge-mockup", "out": args.out, "size": [cw, cw]})


def cmd_dither_fx(args) -> int:
    """生成 1-bit Bayer 有序抖动 / 粗半调网点 / CRT 扫描线+赛博切片滤镜图。"""
    if not os.path.isfile(args.inp):
        return emit({"ok": False, "error": "INPUT_NOT_FOUND", "path": args.inp}, 2)
    im = Image.open(args.inp).convert("RGBA")
    w, h = im.size
    fg = parse_hex(args.fg)[:3]
    bg = parse_hex(args.bg)[:3]

    if args.kind == "bayer1bit":
        # 4x4 Bayer ordered dithering at optional pixel scale
        scale = max(1, int(args.pixel_size))
        sw, sh = max(1, w // scale), max(1, h // scale)
        gray = np.array(im.convert("L").resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
        bayer4 = (np.array([
            [0, 8, 2, 10],
            [12, 4, 14, 6],
            [3, 11, 1, 9],
            [15, 7, 13, 5],
        ], dtype=np.float32) + 0.5) / 16.0
        tiled = np.tile(bayer4, (sh // 4 + 1, sw // 4 + 1))[:sh, :sw]
        bits = gray > tiled
        out_small = np.zeros((sh, sw, 4), dtype=np.uint8)
        out_small[bits, :3] = fg
        out_small[~bits, :3] = bg
        alpha_small = np.array(im.split()[3].resize((sw, sh), Image.Resampling.NEAREST), dtype=np.uint8)
        out_small[:, :, 3] = alpha_small
        out_im = Image.fromarray(out_small, "RGBA").resize((w, h), Image.Resampling.NEAREST)
    elif args.kind == "halftone":
        cell = max(4, int(args.pixel_size))
        gray = np.array(im.convert("L"), dtype=np.float32) / 255.0
        out_im = Image.new("RGBA", (w, h), (*bg, 255))
        draw = ImageDraw.Draw(out_im)
        for y in range(0, h, cell):
            for x in range(0, w, cell):
                patch = gray[y:min(h, y + cell), x:min(w, x + cell)]
                lum = float(patch.mean())
                r = (1.0 - lum) * (cell * 0.54)
                if r > 0.6:
                    cx, cy = x + cell * 0.5, y + cell * 0.5
                    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*fg, 255))
    else:
        # CRT scanlines + subtle chromatic RGB offset + cyber glitch horizontal slices
        arr = np.array(im.convert("RGB"), dtype=np.uint8)
        out = arr.copy()
        shift = max(2, int(args.pixel_size))
        out[:, shift:, 0] = arr[:, :-shift, 0]
        out[:, :-shift, 2] = arr[:, shift:, 2]
        # Scanlines
        out[::3, :, :] = (out[::3, :, :].astype(np.float32) * 0.72).astype(np.uint8)
        rng = np.random.default_rng(int(args.seed))
        for _ in range(7):
            y0 = int(rng.integers(0, max(1, h - 24)))
            bh = int(rng.integers(6, 26))
            dx = int(rng.integers(-28, 29))
            out[y0:y0 + bh] = np.roll(out[y0:y0 + bh], dx, axis=1)
        out_im = Image.fromarray(out, "RGB")

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    out_im.save(args.out)
    return emit({"ok": True, "cmd": "dither-fx", "kind": args.kind, "out": args.out, "size": list(out_im.size)})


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

    p_h = sub.add_parser("holo", help="生成镭射虹彩、碎玻璃全息与双闪银葱细闪透明贴图")
    p_h.add_argument("--kind", choices=["prism", "glitter", "broken-glass"], required=True)
    p_h.add_argument("--out", required=True)
    p_h.add_argument("--width", type=int, default=1200)
    p_h.add_argument("--height", type=int, default=800)
    p_h.add_argument("--seed", type=int, default=42)

    p_sp = sub.add_parser("spot-plates", help="基于角色透明 Alpha 生成印前白墨黑版与局部烫金/逆向UV红版")
    p_sp.add_argument("--hero", required=True)
    p_sp.add_argument("--width", type=int, default=2100)
    p_sp.add_argument("--height", type=int, default=700)
    p_sp.add_argument("--hero-box", default="", help="x,y,w,h 人物落位坐标（留空居中）")
    p_sp.add_argument("--deco-mask", default="", help="可选装饰透明 PNG 蒙版")
    p_sp.add_argument("--keepout-px", type=int, default=4)
    p_sp.add_argument("--white-out", required=True)
    p_sp.add_argument("--foil-out", required=True)

    p_td = sub.add_parser("ticket-die", help="生成邮票齿孔/欧式内凹框/波浪撕口票根刀模 SVG")
    p_td.add_argument("--kind", choices=["stamp", "concave", "scallop"], required=True)
    p_td.add_argument("--width", type=int, default=1400)
    p_td.add_argument("--height", type=int, default=560)
    p_td.add_argument("--split", type=float, default=0.72)
    p_td.add_argument("--stroke", default="#d4a753")
    p_td.add_argument("--fill", default="none")
    p_td.add_argument("--out", required=True)

    p_nf = sub.add_parser("nouveau-frame", help="生成新艺术星月卷草/八芒星十二月相塔罗星盘/吧唧背卡 SVG")
    p_nf.add_argument("--kind", choices=["tarot-compass", "badge-back", "arch-card"], required=True)
    p_nf.add_argument("--width", type=int, default=1000)
    p_nf.add_argument("--height", type=int, default=1400)
    p_nf.add_argument("--bg", default="#1A2652")
    p_nf.add_argument("--accent", default="#DFBD75")
    p_nf.add_argument("--sub-accent", default="#A6C5DF")
    p_nf.add_argument("--out", required=True)

    p_bm = sub.add_parser("badge-mockup", help="将平面吧唧渲染为 3D 球面高光+双闪银葱+落地柔影实物图")
    p_bm.add_argument("--in", dest="inp", required=True)
    p_bm.add_argument("--out", required=True)
    p_bm.add_argument("--size", type=int, default=900)
    p_bm.add_argument("--glitter", type=float, default=0.35)
    p_bm.add_argument("--seed", type=int, default=17)

    p_df = sub.add_parser("dither-fx", help="生成 1-bit Bayer 抖动/半调网点/CRT 赛博切片特效")
    p_df.add_argument("--in", dest="inp", required=True)
    p_df.add_argument("--kind", choices=["bayer1bit", "halftone", "crt-slice"], required=True)
    p_df.add_argument("--pixel-size", type=int, default=3)
    p_df.add_argument("--fg", default="#F5F5F5")
    p_df.add_argument("--bg", default="#2B2B2B")
    p_df.add_argument("--seed", type=int, default=9)
    p_df.add_argument("--out", required=True)

    args = ap.parse_args()
    if args.cmd == "cutout":
        return cmd_cutout(args)
    if args.cmd == "sticker":
        return cmd_sticker(args)
    if args.cmd == "svg":
        return cmd_svg(args)
    if args.cmd == "holo":
        return cmd_holo(args)
    if args.cmd == "spot-plates":
        return cmd_spot_plates(args)
    if args.cmd == "ticket-die":
        return cmd_ticket_die(args)
    if args.cmd == "nouveau-frame":
        return cmd_nouveau_frame(args)
    if args.cmd == "badge-mockup":
        return cmd_badge_mockup(args)
    return cmd_dither_fx(args)


if __name__ == "__main__":
    sys.exit(main())
