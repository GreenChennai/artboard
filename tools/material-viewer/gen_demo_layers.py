#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the built-in 4-layer holographic ticket demo for Material Viewer.

The demo is intentionally self-contained: running this file with no arguments
writes ``bg.png``, ``hero.png``, ``frame_foil.png``, ``mask_foil.png``,
``sparkles.png`` and ``layers.json`` next to it.  The viewer server calls this
script automatically when the demo folder is incomplete.

Only PIL + numpy are required.  ``scripts/acg_craft.py`` (if present) is used for
the optional white-background character cutout; a vector celestial silhouette is
drawn when the source artwork is unavailable.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent.parent
DEFAULT_HERO = Path(r"D:\Github\readme\gemini\gemini.webp")

W, H = 640, 1920                 # 1:3 ticket artwork
SS = 2                           # supersampling for crisp line art
GOLD = (226, 194, 117)
GOLD_LIGHT = (247, 226, 171)
GOLD_DEEP = (166, 126, 63)
ICE = (169, 229, 255)
ROSE = (226, 154, 208)
INDIGO = (15, 21, 54)
FONT_DIR = Path(r"C:\Windows\Fonts")


def rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONT_DIR / name
    if path.exists():
        return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def spaced_text(draw: ImageDraw.ImageDraw, xy, text: str, fnt, fill,
                spacing: float = 4.0, anchor: str = "mm") -> None:
    """Draw letter-spaced text.  xy is the visual centre for anchor='mm'."""
    widths = [draw.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + spacing * max(0, len(text) - 1)
    x, y = xy
    if anchor == "mm":
        x -= total / 2.0
    elif anchor == "rm":
        x -= total
    for ch, cw in zip(text, widths):
        draw.text((x, y), ch, font=fnt, fill=fill, anchor="lm")
        x += cw + spacing


def cubic(points, steps=48):
    """Sample a cubic Bézier polyline from four control points."""
    p0, p1, p2, p3 = points
    out = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt ** 3) * p0[0] + 3 * (mt ** 2) * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0]
        y = (mt ** 3) * p0[1] + 3 * (mt ** 2) * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]
        out.append((x, y))
    return out


def draw_star(draw: ImageDraw.ImageDraw, cx, cy, radius, color, waist=0.18, width=2):
    """Four-point sparkle with concave waist."""
    r = float(radius)
    w = max(0.01, waist)
    p = []
    for i in range(8):
        ang = -math.pi / 2 + i * math.pi / 4
        rr = r if i % 2 == 0 else r * w
        p.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr))
    # Curved star using quadratic-looking polygon with extra inner points.
    draw.polygon(p, fill=color)
    if width > 0:
        draw.line((cx - r, cy, cx + r, cy), fill=color, width=max(1, int(width)))
        draw.line((cx, cy - r, cx, cy + r), fill=color, width=max(1, int(width)))


def draw_diamond(draw, cx, cy, r, color):
    draw.polygon([(cx, cy - r), (cx + r * .62, cy), (cx, cy + r), (cx - r * .62, cy)], fill=color)


# ──────────────────────────────────────────────────────────────────────────────
# Layer 1 — midnight star-atlas background
# ──────────────────────────────────────────────────────────────────────────────
def make_background(rng: random.Random) -> Image.Image:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx, ny = xx / W, yy / H

    # Polished midnight gradient: near-black navy top, indigo heart, blue-violet base.
    stops = np.array([
        [0.00, 4, 7, 20],
        [0.18, 9, 13, 38],
        [0.46, 20, 27, 70],
        [0.68, 28, 34, 86],
        [0.86, 10, 14, 38],
        [1.00, 3, 4, 13],
    ], dtype=np.float32)
    t = ny
    base = np.zeros((H, W, 3), dtype=np.float32)
    for i in range(len(stops) - 1):
        a, b = stops[i], stops[i + 1]
        m = (t >= a[0]) & (t <= b[0])
        k = np.clip((t[m] - a[0]) / max(1e-5, b[0] - a[0]), 0, 1)
        k = k * k * (3 - 2 * k)
        for c in range(3):
            base[:, :, c][m] = a[c + 1] * (1 - k) + b[c + 1] * k

    # Nebula glows (screen blend, deterministic).
    glows = [
        (0.52, 0.33, 0.42, (85, 63, 172), 0.58),
        (0.18, 0.60, 0.30, (54, 106, 188), 0.42),
        (0.86, 0.72, 0.34, (108, 67, 141), 0.35),
        (0.50, 0.93, 0.28, (150, 103, 50), 0.22),
        (0.50, 0.06, 0.26, (60, 96, 156), 0.28),
    ]
    for cx, cy, sig, col, strength in glows:
        d2 = ((nx - cx) ** 2 + (ny - cy) ** 2) / (sig ** 2)
        g = np.exp(-d2 * 2.15) * strength
        for c in range(3):
            base[:, :, c] += g * col[c]

    # Diagonal aurora silk bands.
    ang = math.radians(-24)
    u = xx * math.cos(ang) + yy * math.sin(ang)
    bands = (np.sin(u / 37.0) * 0.5 + 0.5) ** 3
    bands *= np.exp(-((nx - 0.5) ** 2) / 0.28) * 8.0
    base[:, :, 0] += bands * 0.55
    base[:, :, 1] += bands * 1.00
    base[:, :, 2] += bands * 1.50

    # Extremely fine film grain keeps large gradients from banding.
    grain = np.random.default_rng(7).normal(0, 2.2, (H, W, 1))
    base = base + grain

    # Soft vignette.
    vig = np.clip(1.0 - (((nx - .5) * 1.32) ** 2 + ((ny - .48) * .94) ** 2) * 1.05, 0.30, 1.0)
    base *= vig[:, :, None]
    arr = np.clip(base, 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, "RGB").convert("RGBA")

    d = ImageDraw.Draw(im, "RGBA")

    # Art-deco orbit rings behind the character.
    cx, cy = 320, 940
    for r, a, sw in [(300, 30, 1), (316, 18, 1), (248, 16, 1), (188, 12, 1)]:
        d.ellipse((cx - r, cy - r * 1.0, cx + r, cy + r * 1.0),
                  outline=(212, 182, 112, a), width=sw)
    for r in (214, 236, 260, 284):
        d.arc((cx - r, cy - r, cx + r, cy + r), 208, 332, fill=(224, 196, 132, 24), width=1)

    # Faint concentric sunburst lines from the heart.
    for k in range(24):
        a = math.radians(k * 15 + 7)
        x1, y1 = cx + math.cos(a) * 178, cy + math.sin(a) * 178
        x2, y2 = cx + math.cos(a) * 330, cy + math.sin(a) * 330
        d.line((x1, y1, x2, y2), fill=(210, 186, 128, 12), width=1)

    # Diagonal pinstripe texture near lower half — special stock feel.
    for i in range(-H, W + H, 26):
        d.line((i, H * 0.70, i + H * 0.30, H), fill=(180, 198, 235, 6), width=1)

    # Scattered stars.
    for _ in range(330):
        x = rng.uniform(10, W - 10)
        y = rng.uniform(10, H - 10)
        r = rng.choice([0.5, 0.7, 0.9, 1.1, 1.4, 1.8])
        a = rng.randint(25, 145)
        col = rng.choice([(255, 255, 255, a), (190, 224, 255, a), (245, 219, 172, a)])
        d.ellipse((x - r, y - r, x + r, y + r), fill=col)

    # Fine rules only — the foil layer owns the eyebrow typography.
    d.line((96, 136, 264, 136), fill=(216, 189, 127, 74), width=1)
    d.line((376, 136, 544, 136), fill=(216, 189, 127, 74), width=1)
    draw_star(d, 320, 136, 5, (230, 201, 137, 120), waist=.20, width=0)

    # Giant ghost numeral.
    f_num = font("georgiab.ttf", 420)
    d.text((336, 1500), "01", font=f_num, fill=(180, 196, 238, 9), anchor="mm")

    # Edge darkening, again after drawing.
    grad = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(grad)
    for inset in range(0, 52, 2):
        gd.rectangle((inset, inset, W - inset, H - inset), outline=255 - int(255 * inset / 54), width=2)
    grad = grad.filter(ImageFilter.GaussianBlur(20))
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shade.putalpha(ImageChops.invert(grad).point(lambda p: int(p * 0.30)))
    im.alpha_composite(shade)
    return im.convert("RGB").convert("RGBA")


# ──────────────────────────────────────────────────────────────────────────────
# Layer 2 — character cutout
# ──────────────────────────────────────────────────────────────────────────────
def cutout_hero(hero_path: Path) -> Image.Image | None:
    if not hero_path or not hero_path.is_file():
        return None
    cutter = SKILL / "scripts" / "acg_craft.py"
    tmp = Path(tempfile.mkdtemp(prefix="mv_hero_"))
    out = tmp / "hero_cut.png"
    try:
        if cutter.is_file():
            subprocess.run(
                [sys.executable, str(cutter), "cutout", "--in", str(hero_path),
                 "--out", str(out), "--tol", "28", "--sat-tol", "14"],
                check=True, capture_output=True, timeout=180,
            )
            if out.is_file():
                return Image.open(out).convert("RGBA")
        im = Image.open(hero_path).convert("RGBA")
        # Last-resort chroma clean-up for near-white studios.
        arr = np.array(im)
        near_white = (arr[:, :, :3].min(axis=2) > 242) & (arr[:, :, :3].ptp(axis=2) < 12)
        arr[near_white, 3] = 0
        return Image.fromarray(arr, "RGBA")
    except Exception as exc:  # noqa: BLE001 — demo must never hard fail
        print(f"[demo] hero cutout unavailable: {exc}", file=sys.stderr)
        return None
    finally:
        try:
            if out.is_file():
                out.unlink()
            tmp.rmdir()
        except OSError:
            pass


def fallback_hero() -> Image.Image:
    """Elegant celestial sorceress silhouette for machines without the source art."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im, "RGBA")
    cx, top = 320, 590
    # Hair / cloak silhouette.
    cloak = [(cx, top + 80)]
    cloak += cubic([(cx - 70, top + 40), (cx - 250, top + 220), (cx - 220, top + 640), (cx - 160, top + 1050)])
    cloak += cubic([(cx - 150, top + 1220), (cx - 250, top + 1290), (cx - 260, top + 1390), (cx - 210, top + 1450)])
    cloak += [(cx + 200, top + 1430)]
    cloak += cubic([(cx + 240, top + 1330), (cx + 190, top + 1200), (cx + 160, top + 1070), (cx + 150, top + 820)])
    cloak += cubic([(cx + 220, top + 450), (cx + 230, top + 200), (cx + 70, top + 60), (cx, top + 60)])
    d.polygon(cloak, fill=(41, 35, 88, 245))
    for k in range(18):
        a = math.radians(k * 20)
        x1 = cx + math.cos(a) * 80
        y1 = top + 300 + math.sin(a) * 150
        x2 = cx + math.cos(a) * 320
        y2 = top + 700 + math.sin(a) * 500
        d.line((x1, y1, x2, y2), fill=(105, 82, 184, 60), width=5)
    # Head + crescent crown.
    d.ellipse((cx - 54, top + 5, cx + 54, top + 113), fill=(239, 213, 201, 255))
    d.pieslice((cx - 62, top - 8, cx + 62, top + 116), 182, 358, fill=(48, 40, 97, 255))
    d.arc((cx - 46, top - 38, cx + 46, top + 50), 200, 340, fill=GOLD + (255,), width=3)
    draw_star(d, cx, top - 48, 24, GOLD_LIGHT + (255,), .22, 1)
    # Star charm at chest.
    draw_star(d, cx, top + 470, 34, ICE + (255,), .24, 2)
    return im


def make_hero(hero_path: Path, rng: random.Random) -> Image.Image:
    src = cutout_hero(hero_path)
    if src is None:
        return fallback_hero()
    bbox = src.getbbox()
    if bbox:
        src = src.crop(bbox)
    target_w = 626
    scale = target_w / max(1, src.width)
    sw, sh = int(src.width * scale), int(src.height * scale)
    if sh > 1210:
        scale = 1210 / src.height
        sw, sh = int(src.width * scale), int(src.height * scale)
    src = src.resize((max(1, sw), max(1, sh)), Image.Resampling.LANCZOS)

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    # Coloured aura around the alpha, giving the hero a genuine backlit rim.
    alpha = src.getchannel("A")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gx, gy = (W - sw) // 2, 1700 - sh
    tint = Image.new("RGBA", src.size, (109, 83, 208, 0))
    tint.putalpha(alpha.point(lambda p: int(p * 0.55)))
    glow.paste(tint, (gx, gy), tint)
    glow = glow.filter(ImageFilter.GaussianBlur(34))
    layer.alpha_composite(glow)

    # Contact / drop shadow.
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    a = alpha.filter(ImageFilter.GaussianBlur(12)).point(lambda p: int(p * 0.62))
    s = Image.new("RGBA", src.size, (4, 4, 16, 255))
    s.putalpha(a)
    shadow.paste(s, (gx + 14, gy + 20), s)
    layer.alpha_composite(shadow)

    layer.alpha_composite(src, (gx, gy))

    # A few tiny orbiting charms reinforce the die-cut layer.
    d = ImageDraw.Draw(layer, "RGBA")
    for x, y, r, c in [
        (72, 760, 12, ICE), (578, 640, 9, ROSE), (92, 1460, 8, GOLD_LIGHT),
        (556, 1510, 10, ICE), (460, 440, 6, GOLD_LIGHT),
    ]:
        draw_star(d, x, y, r, c + (170,), .22, 0)
    return layer


# ──────────────────────────────────────────────────────────────────────────────
# Layer 3 — champagne-gold Art Nouveau frame, title and cartouche
# ──────────────────────────────────────────────────────────────────────────────
def make_frame(rng: random.Random) -> tuple[Image.Image, Image.Image]:
    S = SS
    im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im, "RGBA")

    def sc(v):
        return int(round(v * S))

    def line(pts, col, width=2):
        d.line([(sc(x), sc(y)) for x, y in pts], fill=col, width=max(1, int(width * S)),
               joint="curve")

    def star4(cx, cy, r, col, waist=.20, width=1):
        draw_star(d, cx * S, cy * S, r * S, col, waist, width * S)

    gold_a = (GOLD[0], GOLD[1], GOLD[2], 255)
    gold_soft = (GOLD_LIGHT[0], GOLD_LIGHT[1], GOLD_LIGHT[2], 205)
    gold_dim = (GOLD_DEEP[0], GOLD_DEEP[1], GOLD_DEEP[2], 175)

    # Outer double frame with softly concave corners.
    for inset, width, col in ((28, 2.2, gold_a), (38, 0.9, gold_dim)):
        m = inset
        cr = 24
        pts = [
            (m + cr, m), (W - m - cr, m),
        ]
        d.arc((sc(W - m - cr * 2), sc(m), sc(W - m), sc(m + cr * 2)), 270, 360,
              fill=col, width=max(1, sc(width)))
        pts = [(m, m + cr), (m, H - m - cr)]
        d.arc((sc(m), sc(m), sc(m + cr * 2), sc(m + cr * 2)), 180, 270,
              fill=col, width=max(1, sc(width)))
        d.arc((sc(m), sc(H - m - cr * 2), sc(m + cr * 2), sc(H - m)), 90, 180,
              fill=col, width=max(1, sc(width)))
        d.arc((sc(W - m - cr * 2), sc(H - m - cr * 2), sc(W - m), sc(H - m)), 0, 90,
              fill=col, width=max(1, sc(width)))
        line([(m + cr, m), (W - m - cr, m)], col, width)
        line([(m + cr, H - m), (W - m - cr, H - m)], col, width)
        line([(m, m + cr), (m, H - m - cr)], col, width)
        line([(W - m, m + cr), (W - m, H - m - cr)], col, width)

    # Inner hairline.
    line([(53, 53), (W - 53, 53)], (214, 180, 112, 92), 0.8)
    line([(53, H - 53), (W - 53, H - 53)], (214, 180, 112, 92), 0.8)
    line([(53, 53), (53, H - 53)], (214, 180, 112, 92), 0.8)
    line([(W - 53, 53), (W - 53, H - 53)], (214, 180, 112, 92), 0.8)

    # Corner filigree: mirrored S-curls + diamond nodes.
    def corner(cx, cy, sx, sy):
        for off, alpha in ((0, 255), (9, 150)):
            col = (226, 194, 117, alpha)
            pts = [(cx, cy + sy * 70), (cx + sx * 10, cy), (cx + sx * 68, cy), (cx + sx * 54, cy + sy * 46)]
            line(pts, col, 1.9 if off == 0 else 1.0)
            pts2 = []
            for p in cubic([(cx + sx * 30, cy + sy * 20), (cx + sx * 98, cy + sy * 15),
                            (cx + sx * 94, cy + sy * 92), (cx + sx * 28, cy + sy * 104)]):
                pts2.append((p[0] + sx * off * .3, p[1] + sy * off * .3))
            line(pts2, col, 1.4 if off == 0 else .8)
        draw_diamond(d, cx * S, cy * S, 8 * S, gold_a)
        star4(cx + sx * 26, cy + sy * 26, 4.5, gold_soft, .20, 0)

    for cx, cy, sx, sy in [(74, 74, 1, 1), (W - 74, 74, -1, 1),
                           (74, H - 74, 1, -1), (W - 74, H - 74, -1, -1)]:
        corner(cx, cy, sx, sy)

    # Crown arch over the title.
    for r, col, w in ((36, gold_a, 1.8), (46, gold_dim, .8)):
        d.arc((sc(320 - r), sc(90 - r), sc(320 + r), sc(90 + r)), 200, 340, fill=col,
              width=max(1, sc(w)))
    star4(320, 34, 15, gold_soft, .25, 0)
    draw_diamond(d, 320 * S, 46 * S, 5 * S, gold_a)
    for sx in (-1, 1):
        line([(320 + sx * 60, 74), (320 + sx * 76, 64), (320 + sx * 92, 74)],
             (220, 188, 120, 140), 1.0)
        star4(320 + sx * 104, 70, 4, gold_dim, .2, 0)

    f_eye = font("georgia.ttf", 15 * S)
    spaced_text(d, (320 * S, 142 * S), "MIDNIGHT ATELIER", f_eye, gold_soft, spacing=5.2 * S)

    f_title = font("georgiab.ttf", 102 * S)
    d.text((320 * S, 250 * S), "ASTRAL", font=f_title, fill=gold_a, anchor="mm")
    f_voy = font("georgia.ttf", 30 * S)
    spaced_text(d, (320 * S, 334 * S), "V O Y A G E", f_voy, (240, 218, 163, 245), spacing=5.0 * S)
    line([(186, 378), (282, 378)], (220, 188, 120, 170), 1.2)
    line([(358, 378), (454, 378)], (220, 188, 120, 170), 1.2)
    star4(320, 378, 10, gold_soft, .22, 0)
    f_meta = font("georgia.ttf", 11 * S)
    spaced_text(d, (320 * S, 410 * S), "N° 0007   ·   FIRST CLASS   ·   NON-TRANSFERABLE",
                f_meta, (231, 211, 164, 185), spacing=2.8 * S)

    # Side vine flourishes, drawn behind/around the portrait.
    for sx in (-1, 1):
        base_x = 320 + sx * 250
        for k, (y0, y1) in enumerate([(610, 1080), (1120, 1540)]):
            pts = []
            for p in cubic([(base_x, y0), (base_x + sx * 46, y0 + 110),
                            (base_x - sx * 34, y1 - 140), (base_x + sx * 10, y1)]):
                pts.append(p)
            line(pts, (218, 185, 115, 130), 1.1)
            # leaves / jewels along vine
            for tt in (0.22, 0.48, 0.74):
                idx = int(tt * (len(pts) - 1))
                px, py = pts[idx]
                draw_diamond(d, px * S, py * S, (3.2 if k == 0 else 4.0) * S,
                             (235, 208, 146, 170))
        # shoulder curls
        line(cubic([(320 + sx * 150, 560), (320 + sx * 240, 520),
                    (320 + sx * 268, 630), (320 + sx * 220, 670)]),
             (226, 194, 117, 190), 1.5)

    # Bottom cartouche.
    cy = 1760
    d.arc((sc(160), sc(cy - 66), sc(480), sc(cy + 66)), 0, 360, fill=(226, 194, 117, 220),
          width=max(1, sc(1.8)))
    d.arc((sc(172), sc(cy - 54), sc(468), sc(cy + 54)), 0, 360, fill=(226, 194, 117, 90),
          width=max(1, sc(0.8)))
    star4(160, cy, 9, gold_soft, .22, 0)
    star4(480, cy, 9, gold_soft, .22, 0)
    f_admit = font("georgiab.ttf", 34 * S)
    spaced_text(d, (320 * S, (cy - 16) * S), "ADMIT ONE", f_admit, gold_a, spacing=3.4 * S)
    f_serial = font("georgia.ttf", 12 * S)
    spaced_text(d, (320 * S, (cy + 30) * S), "ASTRAL VOYAGE  ·  № 0007  ·  MIDNIGHT SERIES",
                f_serial, (233, 215, 172, 200), spacing=1.8 * S)

    # Barcode-style rhythm lines.
    x = 236
    rr = random.Random(17)
    while x < 404:
        wbar = rr.choice([1, 2, 3])
        d.rectangle((sc(x), sc(1838), sc(x + wbar), sc(1858)),
                    fill=(233, 215, 172, rr.randint(105, 185)))
        x += wbar + rr.choice([2, 3, 4])
    f_tiny = font("georgia.ttf", 9 * S)
    spaced_text(d, (320 * S, 1878 * S), "GOLD FOIL  ·  LASER HOLOGRAM  ·  MICRO GLITTER",
                f_tiny, (222, 203, 164, 150), spacing=2.1 * S)

    # Hanging ornament between portrait and cartouche.
    line([(320, 1628), (320, 1668)], (225, 194, 126, 180), 1.2)
    star4(320, 1680, 12, gold_soft, .22, 0)
    for sx in (-1, 1):
        line([(320 + sx * 18, 1668), (320 + sx * 34, 1648)], (220, 188, 120, 140), .9)

    im = im.resize((W, H), Image.Resampling.LANCZOS)
    # Foil mask: white where the gold layer exists, lightly feathered for a rich emboss.
    alpha = im.getchannel("A")
    mask = alpha.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.1))
    mask = mask.point(lambda p: 255 if p > 26 else 0)
    mask_rgb = Image.merge("RGB", (mask, mask, mask))
    return im, mask_rgb


# ──────────────────────────────────────────────────────────────────────────────
# Layer 4 — glitter / constellation overlay
# ──────────────────────────────────────────────────────────────────────────────
def make_sparkles(rng: random.Random) -> Image.Image:
    S = 2
    im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    glow = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im, "RGBA")
    gd = ImageDraw.Draw(glow, "RGBA")
    palette = [
        (255, 250, 235), (168, 228, 255), (235, 183, 238),
        (247, 220, 158), (207, 198, 255),
    ]
    # Bokeh dust.
    for _ in range(90):
        x, y = rng.uniform(30, W - 30), rng.uniform(30, H - 30)
        r = rng.uniform(0.6, 2.4)
        col = rng.choice(palette)
        a = rng.randint(30, 125)
        gd.ellipse(((x - r * 2) * S, (y - r * 2) * S, (x + r * 2) * S, (y + r * 2) * S),
                   fill=col + (a // 3,))
        d.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), fill=col + (a,))

    # Constellation path, delicate.
    pts = [(58, 470), (118, 388), (205, 430), (260, 318), (352, 350), (424, 262),
           (510, 300), (574, 214)]
    for i in range(len(pts) - 1):
        d.line((pts[i][0] * S, pts[i][1] * S, pts[i + 1][0] * S, pts[i + 1][1] * S),
               fill=(208, 218, 255, 55), width=max(1, S))
    for x, y in pts:
        draw_star(d, x * S, y * S, 4.2 * S, (226, 236, 255, 175), .18, 0)

    # Large four-point stars, clustered around the portrait edges.
    spots = [
        (72, 760, 17), (572, 642, 14), (104, 1490, 11), (548, 1530, 15),
        (452, 430, 10), (188, 520, 8), (526, 1110, 9), (122, 1120, 7),
        (466, 988, 6), (600, 900, 7), (40, 970, 6), (330, 1780, 5),
    ]
    for x, y, r in spots:
        col = rng.choice(palette)
        gd.ellipse(((x - r * 1.8) * S, (y - r * 1.8) * S, (x + r * 1.8) * S, (y + r * 1.8) * S),
                   fill=col + (38,))
        draw_star(d, x * S, y * S, r * S, col + (210,), .18, 0)
        draw_star(d, x * S, y * S, r * 2.5 * S, col + (32,), .10, 0)

    # Fine micro glitter.
    for _ in range(420):
        x, y = rng.uniform(45, W - 45), rng.uniform(45, H - 45)
        rr = rng.choice([0.5, 0.7, 0.9, 1.1])
        col = rng.choice(palette)
        d.ellipse(((x - rr) * S, (y - rr) * S, (x + rr) * S, (y + rr) * S),
                  fill=col + (rng.randint(80, 220),))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(5 * S)))
    return im.resize((W, H), Image.Resampling.LANCZOS)


def build(out_dir: Path, hero_path: Path, seed: int = 7) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    print("[demo] background…", flush=True)
    bg = make_background(rng)
    print("[demo] character…", flush=True)
    hero = make_hero(hero_path, rng)
    print("[demo] gold frame + foil mask…", flush=True)
    frame, mask = make_frame(rng)
    print("[demo] sparkles…", flush=True)
    sparkles = make_sparkles(rng)

    bg.save(out_dir / "bg.png", optimize=True)
    hero.save(out_dir / "hero.png", optimize=True)
    frame.save(out_dir / "frame_foil.png", optimize=True)
    mask.save(out_dir / "mask_foil.png", optimize=True)
    sparkles.save(out_dir / "sparkles.png", optimize=True)

    manifest = {
        "version": 1,
        "title": "Astral Voyage · Midnight Atelier",
        "carrier": "ticket",
        "size": [W, H],
        "aspect": round(W / H, 6),
        "background": "#060814",
        "layers": [
            {
                "id": "bg", "name": "Midnight Atlas", "nameZh": "午夜星图底纹",
                "file": "bg.png", "z": 0.0, "material": "natural",
                "opacity": 1.0, "strength": 0.20, "metalness": 0.02,
                "scale": 1.0, "relief": 0.10, "mask": None,
                "thumb": "bg.png",
            },
            {
                "id": "hero", "name": "Astral Envoy", "nameZh": "星界使者立绘",
                "file": "hero.png", "z": 0.34, "material": "shimmer",
                "opacity": 1.0, "strength": 0.46, "metalness": 0.05,
                "scale": 1.0, "relief": 0.18, "mask": None,
                "thumb": "hero.png",
            },
            {
                "id": "frame", "name": "Champagne Filigree", "nameZh": "香槟金新艺术花框",
                "file": "frame_foil.png", "z": 0.70, "material": "gold-foil",
                "opacity": 1.0, "strength": 0.82, "metalness": 0.96,
                "scale": 1.0, "relief": 0.55, "mask": "mask_foil.png",
                "metal": "champagne", "processOptions": {"holoPattern": "rainbow"},
                "thumb": "frame_foil.png",
            },
            {
                "id": "sparkles", "name": "Star Dust", "nameZh": "星尘双闪装饰",
                "file": "sparkles.png", "z": 1.0, "material": "star-glitter",
                "opacity": 1.0, "strength": 0.86, "metalness": 0.30,
                "scale": 1.0, "relief": 0.12, "mask": None,
                "metal": "silver", "thumb": "sparkles.png",
            },
        ],
    }
    (out_dir / "layers.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[demo] wrote 5 layers + layers.json → {out_dir}", flush=True)
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate the built-in layered ticket demo")
    ap.add_argument("--out", default=str(HERE / "demo"), help="output directory")
    ap.add_argument("--hero", default=str(DEFAULT_HERO), help="source character artwork")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--force", action="store_true", help="regenerate even if files exist")
    args = ap.parse_args()

    out = Path(args.out).resolve()
    required = ["bg.png", "hero.png", "frame_foil.png", "mask_foil.png",
                "sparkles.png", "layers.json"]
    if not args.force and all((out / n).is_file() for n in required):
        print(f"[demo] assets already complete: {out}")
        return 0
    build(out, Path(args.hero), args.seed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
