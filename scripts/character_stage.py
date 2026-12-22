# -*- coding: utf-8 -*-
"""角色破框截断、边缘逆光、多画风变体与宝石画框舞台引擎（V2.5）。

将平贴立绘升级为商业级立体角色舞台：
- rim_light: 定向色相边缘逆光（Rim Light）+ 柔影/贴纸白边，彻底消除平贴感
- popout: 四层景深破框截断舞台（容器框 → 垫后巨字 → 框内截断下摆 → 破框头手+逆光）
- variants: 从单一主立绘零 AI 衍生 4 种异质画风辅图（圆框特写/漫格半调眼神条/波普剪影/双色小图）
- gem_frame: 五层光学宝石多棱面水晶画框（对接 _gem_shader.py 6 大宝石预设）
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _cli_contract import add_contract_args, maybe_handle_contract, prehandle_argv  # noqa: E402
from _gem_shader import GEM_PRESETS, derive_gem_tokens  # noqa: E402


# ── Color Utilities ──────────────────────────────────────────────────────────

def _hex_to_rgb(hx: str, default: Tuple[int, int, int] = (240, 101, 132)) -> Tuple[int, int, int]:
    s = (hx or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return default
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return default


def _rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, int(rgb[0]))),
        max(0, min(255, int(rgb[1]))),
        max(0, min(255, int(rgb[2]))),
    )


def _lerp_rgb(a: Tuple[int, int, int], b: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = max(0.0, min(1.0, float(t)))
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def _parse_palette(palette: Optional[Any]) -> List[str]:
    if palette is None:
        return ["#F06584", "#69E6FF", "#FFE694", "#342238"]
    if isinstance(palette, str):
        parts = [p.strip() for p in palette.split(",") if p.strip()]
        return parts if parts else ["#F06584", "#69E6FF", "#FFE694", "#342238"]
    if isinstance(palette, (list, tuple)):
        parts = [str(p).strip() for p in palette if str(p).strip()]
        return parts if parts else ["#F06584", "#69E6FF", "#FFE694", "#342238"]
    return ["#F06584", "#69E6FF", "#FFE694", "#342238"]


def _load_rgba(src: Any) -> Image.Image:
    if isinstance(src, Image.Image):
        return src.convert("RGBA")
    return Image.open(str(src)).convert("RGBA")


def _alpha_bbox(im: Image.Image, thresh: int = 16) -> Tuple[int, int, int, int]:
    arr = np.array(im.getchannel("A"))
    ys, xs = np.where(arr >= thresh)
    if len(xs) == 0:
        return (0, 0, im.width, im.height)
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def _resolve_display_font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        SKILL_ROOT / "fonts" / "english-bungee" / "Bungee-Regular.ttf",
        SKILL_ROOT / "fonts" / "english-roboto-flex" / "RobotoFlex-VF.ttf",
        SKILL_ROOT / "fonts" / "english-luckiest-guy" / "LuckiestGuy-Regular.ttf",
        SKILL_ROOT / "fonts" / "english-rozha-one" / "RozhaOne-Regular.ttf",
        SKILL_ROOT / "fonts" / "english-eb-garamond" / "EBGaramond-VF.ttf",
        Path("C:/Windows/Fonts/impact.ttf"),
        Path("C:/Windows/Fonts/ariblk.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf"),
    ]
    for fp in candidates:
        if fp.exists():
            try:
                return ImageFont.truetype(str(fp), max(12, int(size)))
            except Exception:
                continue
    return ImageFont.load_default(size=max(12, int(size)))


def _draw_sparkle_4pt(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    fill: Tuple[int, int, int, int],
    inner_ratio: float = 0.22,
) -> None:
    ir = r * inner_ratio
    pts = [
        (cx, cy - r),
        (cx + ir, cy - ir),
        (cx + r, cy),
        (cx + ir, cy + ir),
        (cx, cy + r),
        (cx - ir, cy + ir),
        (cx - r, cy),
        (cx - ir, cy - ir),
    ]
    draw.polygon(pts, fill=fill)


# ── 1. Directional Rim Lighting & Sticker Die-Cut ────────────────────────────

def add_rim_light(
    src: Any,
    rim_color: str = "#FFF0F6",
    glow_color: str = "#FF85B3",
    shadow_color: str = "#2A1B3D",
    strength: float = 0.88,
    angle_deg: float = -45.0,
    rim_width: int = 12,
    sticker_border: int = 0,
    sticker_color: str = "#FFFFFF",
    shadow_offset: Tuple[int, int] = (10, 14),
    shadow_blur: int = 18,
    shadow_opacity: float = 0.36,
) -> Image.Image:
    """Apply directional Fresnel rim lighting, optional die-cut sticker rim, and chromatic shadow."""
    im = _load_rgba(src)
    pad = max(24, int(sticker_border) + int(shadow_blur) * 2 + max(abs(shadow_offset[0]), abs(shadow_offset[1])) + 8)
    W, H = im.width + pad * 2, im.height + pad * 2
    padded = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    padded.paste(im, (pad, pad))

    arr = np.array(padded, dtype=np.float32)
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]
    a_norm = np.clip(alpha / 255.0, 0.0, 1.0)

    # Distance from silhouette boundary (inside foreground)
    fg_bin = (alpha >= 24).astype(np.uint8)
    dist_in = cv2.distanceTransform(fg_bin, cv2.DIST_L2, 5)

    # Silhouette inward normals via Sobel on smoothed alpha
    a_smooth = cv2.GaussianBlur(a_norm, (0, 0), max(2.0, rim_width * 0.35))
    gx = cv2.Sobel(a_smooth, cv2.CV_32F, 1, 0, ksize=5)
    gy = cv2.Sobel(a_smooth, cv2.CV_32F, 0, 1, ksize=5)
    mag = np.sqrt(gx * gx + gy * gy) + 1e-6
    nx, ny = gx / mag, gy / mag  # points INWARD toward opaque center

    # Light direction vector (pointing FROM light toward subject)
    rad = math.radians(angle_deg)
    lx, ly = math.cos(rad), math.sin(rad)
    # Lit edges have inward normal aligned with light travel direction
    dir_weight = np.clip((nx * lx + ny * ly) * 0.72 + 0.42, 0.0, 1.0)

    # Core crisp inner rim + soft inner bloom
    rw = max(2.0, float(rim_width))
    rim_core = np.clip(1.0 - dist_in / rw, 0.0, 1.0) ** 1.45
    rim_soft = np.clip(1.0 - dist_in / (rw * 2.6), 0.0, 1.0) ** 2.1

    rim_rgb = np.array(_hex_to_rgb(rim_color, (255, 240, 246)), dtype=np.float32)
    glow_rgb = np.array(_hex_to_rgb(glow_color, (255, 133, 179)), dtype=np.float32)
    st = max(0.0, min(1.5, float(strength)))

    core_mask = (rim_core * dir_weight * a_norm * min(1.0, st))[:, :, None]
    soft_mask = (rim_soft * (0.55 * dir_weight + 0.45) * a_norm * min(1.0, st * 0.62))[:, :, None]

    # Screen blend soft colored bloom, then crisp luminous rim highlight
    out_rgb = 255.0 - (255.0 - rgb) * (1.0 - soft_mask * (glow_rgb / 255.0))
    out_rgb = out_rgb * (1.0 - core_mask * 0.85) + rim_rgb * (core_mask * 0.85)
    out_rgb = np.clip(out_rgb, 0.0, 255.0)
    lit_char = Image.fromarray(np.dstack([out_rgb, alpha]).astype(np.uint8), mode="RGBA")

    # Compose base canvas: chromatic shadow -> outer luminous halo -> optional sticker border -> lit char
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    # Chromatic drop shadow
    if shadow_opacity > 0.01:
        sh_rgb = _hex_to_rgb(shadow_color, (42, 27, 61))
        sh_a = (a_norm * 255.0 * max(0.0, min(1.0, shadow_opacity))).astype(np.uint8)
        sh_im = Image.new("RGBA", (W, H), sh_rgb + (0,))
        sh_im.putalpha(Image.fromarray(sh_a, mode="L").filter(ImageFilter.GaussianBlur(max(1, int(shadow_blur)))))
        canvas.alpha_composite(sh_im, dest=(int(shadow_offset[0]), int(shadow_offset[1])))

    # Subtle outer colored aura glow around lit silhouette
    if st > 0.05:
        g_rgb = _hex_to_rgb(glow_color, (255, 133, 179))
        aura_a = (a_norm * 255.0 * min(0.55, 0.34 * st)).astype(np.uint8)
        aura_im = Image.new("RGBA", (W, H), g_rgb + (0,))
        aura_im.putalpha(Image.fromarray(aura_a, mode="L").filter(ImageFilter.GaussianBlur(max(4, int(rim_width * 0.9)))))
        canvas.alpha_composite(aura_im)

    # Optional crisp die-cut sticker border
    if int(sticker_border) > 0:
        sb = int(sticker_border)
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (sb * 2 + 1, sb * 2 + 1))
        dil = cv2.dilate((alpha >= 24).astype(np.uint8) * 255, k)
        dil = cv2.GaussianBlur(dil, (3, 3), 0.7)
        st_rgb = _hex_to_rgb(sticker_color, (255, 255, 255))
        st_im = Image.new("RGBA", (W, H), st_rgb + (0,))
        st_im.putalpha(Image.fromarray(dil, mode="L"))
        canvas.alpha_composite(st_im)

    canvas.alpha_composite(lit_char)

    # Trim excess transparent margin down to 8px pad
    x0, y0, x1, y1 = _alpha_bbox(canvas, thresh=4)
    x0 = max(0, x0 - 8)
    y0 = max(0, y0 - 8)
    x1 = min(W, x1 + 8)
    y1 = min(H, y1 + 8)
    return canvas.crop((x0, y0, x1, y1))


# ── 2. Crystalline Gemstone Gradient Surface Helper ──────────────────────────

def _make_gem_surface(
    width: int,
    height: int,
    gem_preset: str = "gem_prism_holo",
    custom_colors: Optional[Sequence[str]] = None,
) -> Image.Image:
    """Synthesize a 5-layer optical crystalline gemstone surface (RGBA)."""
    if custom_colors and len(custom_colors) >= 1 and gem_preset not in GEM_PRESETS:
        tok = derive_gem_tokens(
            primary=str(custom_colors[0]),
            secondary=str(custom_colors[1]) if len(custom_colors) > 1 else "",
            accent=str(custom_colors[2]) if len(custom_colors) > 2 else "",
        )
    elif gem_preset in GEM_PRESETS:
        tok = derive_gem_tokens(primary="", preset=gem_preset)
    else:
        tok = derive_gem_tokens(primary="#FF6F95", preset="gem_prism_holo")

    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    u = xx / max(1.0, float(width - 1))
    v = yy / max(1.0, float(height - 1))

    # Layer 1: High-Chroma 2D Multi-Lobe Prismatic Field (ZERO milky screen whitewash!)
    c_top = np.array(_hex_to_rgb(tok["upper"]), dtype=np.float32)
    c_mid1 = np.array(_hex_to_rgb(tok["core"]), dtype=np.float32)
    c_mid2 = np.array(_hex_to_rgb(tok["lower"]), dtype=np.float32)
    c_bot = np.array(_hex_to_rgb(tok["caustic"]), dtype=np.float32)
    c_lobe_a = np.array(_hex_to_rgb(tok["prism_a"]), dtype=np.float32)
    c_lobe_b = np.array(_hex_to_rgb(tok["prism_c"]), dtype=np.float32)

    # Diagonal 4-stop vivid jewel interpolation
    diag = np.clip(0.35 * u + 0.65 * v, 0.0, 1.0)
    base = np.zeros((height, width, 3), dtype=np.float32)
    t1 = np.clip(diag / 0.34, 0.0, 1.0)[:, :, None]
    t2 = np.clip((diag - 0.34) / 0.34, 0.0, 1.0)[:, :, None]
    t3 = np.clip((diag - 0.68) / 0.32, 0.0, 1.0)[:, :, None]
    m1 = (diag < 0.34)[:, :, None]
    m2 = ((diag >= 0.34) & (diag < 0.68))[:, :, None]
    m3 = (diag >= 0.68)[:, :, None]
    base = np.where(m1, c_top * (1.0 - t1) + c_mid1 * t1, base)
    base = np.where(m2, c_mid1 * (1.0 - t2) + c_mid2 * t2, base)
    base = np.where(m3, c_mid2 * (1.0 - t3) + c_bot * t3, base)

    # Normal-blend 2D radial color pools (electric mint/rose bottom-left + vivid prism top-right, zero whitewash!)
    lobe1 = (np.exp(-(((u - 0.16) / 0.44) ** 2 + ((v - 0.80) / 0.38) ** 2)) * 0.56)[:, :, None]
    lobe2 = (np.exp(-(((u - 0.84) / 0.42) ** 2 + ((v - 0.20) / 0.36) ** 2)) * 0.54)[:, :, None]
    base = base * (1.0 - lobe1) + c_lobe_a * lobe1
    base = base * (1.0 - lobe2) + c_lobe_b * lobe2

    # Layer 2: Crisp Chromatic Edge Depth (Beer-Lambert saturation along outer 8% rim, never muddy)
    edge_d = np.minimum(np.minimum(u, 1.0 - u), np.minimum(v, 1.0 - v))
    fresnel = np.clip(1.0 - edge_d / 0.09, 0.0, 1.0) ** 2.0
    c_fresnel = np.array(_hex_to_rgb(tok["fresnel"]), dtype=np.float32)
    base = base * (1.0 - fresnel[:, :, None] * 0.26) + c_fresnel * (fresnel[:, :, None] * 0.26)

    # Layer 3: Razor-Sharp ZERO-BLUR 38-deg Cut-Crystal Facet Shards + Bright Lower Caustic Rim
    diag_f = u * 0.78 + v * 0.62
    shard1 = ((diag_f > 0.42) & (diag_f < 0.50)).astype(np.float32) * 0.26
    shard2 = ((diag_f > 0.72) & (diag_f < 0.76)).astype(np.float32) * 0.18
    # Thin bright internal glass rim at top-left (zero blur!)
    rim_tl = ((u < 0.025) | (v < 0.020)).astype(np.float32) * 0.52
    # Bright luminous caustic rim along lower 10% edge
    caustic_rim = (np.exp(-(((u - 0.54) / 0.44) ** 2 + ((v - 0.92) / 0.09) ** 2)) * 0.42)
    c_caustic = np.array(_hex_to_rgb(tok["caustic"]), dtype=np.float32)
    base = base * (1.0 - caustic_rim[:, :, None]) + c_caustic * caustic_rim[:, :, None]
    spec = np.clip(shard1 + shard2 + rim_tl, 0.0, 0.62)[:, :, None]
    base = base * (1.0 - spec) + 255.0 * spec

    arr_u8 = np.clip(base, 0, 255).astype(np.uint8)
    rgba = np.dstack([arr_u8, np.full((height, width), 255, dtype=np.uint8)])
    im = Image.fromarray(rgba, mode="RGBA")

    # Layer 5: Tiny internal diamond glints & specular dewdrop dots
    draw = ImageDraw.Draw(im, "RGBA")
    min_dim = min(width, height)
    _draw_sparkle_4pt(draw, width * 0.18, height * 0.16, max(7, min_dim * 0.036), (255, 255, 255, 235))
    _draw_sparkle_4pt(draw, width * 0.82, height * 0.78, max(6, min_dim * 0.028), (255, 255, 255, 210))
    _draw_sparkle_4pt(draw, width * 0.76, height * 0.24, max(4, min_dim * 0.018), (255, 255, 255, 185))
    r_dot = max(3, int(min_dim * 0.011))
    draw.ellipse(
        (int(width * 0.11 - r_dot), int(height * 0.11 - r_dot), int(width * 0.11 + r_dot), int(height * 0.11 + r_dot)),
        fill=(255, 255, 255, 230),
    )
    return im


def _build_shape_mask(
    width: int,
    height: int,
    box: Tuple[int, int, int, int],
    shape: str = "ticket",
) -> Image.Image:
    """Create crisp anti-aliased 2x supersampled mask for container shapes."""
    ss = 2
    W, H = width * ss, height * ss
    x0, y0, x1, y1 = [v * ss for v in box]
    bw, bh = x1 - x0, y1 - y0
    mask = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(mask)
    r = max(16, int(min(bw, bh) * 0.085))

    if shape == "ticket":
        draw.rounded_rectangle((x0, y0, x1, y1), radius=r, fill=255)
        nr = max(20, int(min(bw, bh) * 0.075))
        cy = (y0 + y1) // 2
        draw.ellipse((x0 - nr, cy - nr, x0 + nr, cy + nr), fill=0)
        draw.ellipse((x1 - nr, cy - nr, x1 + nr, cy + nr), fill=0)
    elif shape == "arch":
        rad = bw // 2
        draw.pieslice((x0, y0, x1, y0 + bw), 180, 360, fill=255)
        draw.rectangle((x0, y0 + rad, x1, y1 - r), fill=255)
        draw.rounded_rectangle((x0, y0 + rad, x1, y1), radius=r, fill=255)
    elif shape == "scallop":
        inset = max(14, int(min(bw, bh) * 0.04))
        draw.rounded_rectangle((x0 + inset, y0 + inset, x1 - inset, y1 - inset), radius=r, fill=255)
        step = max(28, int(min(bw, bh) * 0.11))
        sr = int(step * 0.56)
        for px in range(x0 + inset, x1 - inset + 1, step):
            draw.ellipse((px - sr, y0 + inset - sr, px + sr, y0 + inset + sr), fill=255)
            draw.ellipse((px - sr, y1 - inset - sr, px + sr, y1 - inset + sr), fill=255)
        for py in range(y0 + inset, y1 - inset + 1, step):
            draw.ellipse((x0 + inset - sr, py - sr, x0 + inset + sr, py + sr), fill=255)
            draw.ellipse((x1 - inset - sr, py - sr, x1 - inset + sr, py + sr), fill=255)
    else:  # card / gem_panel
        draw.rounded_rectangle((x0, y0, x1, y1), radius=r, fill=255)

    return mask.resize((width, height), Image.Resampling.LANCZOS)


# ── 3. Four-Layer Pop-Out Character Truncation Stage ─────────────────────────

def render_popout_stage(
    src: Any,
    width: int = 760,
    height: int = 980,
    frame_style: str = "ticket",
    bg_text: str = "",
    palette: Optional[Any] = None,
    gem_preset: str = "gem_prism_holo",
    pop_top: float = 0.22,
    pop_side: float = 0.06,
    frame_pad: int = 44,
    char_scale: float = 1.18,
    char_offset_y: float = 0.04,
    rim_strength: float = 0.85,
    rim_color: str = "#FFF7FB",
    glow_color: Optional[str] = None,
    crop_mode: str = "full",
    angle_deg: float = 0.0,
) -> Image.Image:
    """Render a 4-layer pop-out character stage with clean lower truncation & top/side breakout."""
    pal = _parse_palette(palette)
    c_pri = _hex_to_rgb(pal[0], (240, 101, 132))
    c_sec = _hex_to_rgb(pal[1] if len(pal) > 1 else "#69E6FF", (105, 230, 255))
    c_acc = _hex_to_rgb(pal[2] if len(pal) > 2 else "#FFE694", (255, 230, 148))
    c_ink = _hex_to_rgb(pal[3] if len(pal) > 3 else "#2D1E3E", (45, 30, 62))

    # Container frame box inside canvas (leaves room at top for dramatic pop-out!)
    top_margin = max(frame_pad, int(height * max(0.08, min(0.36, pop_top))))
    side_margin = max(frame_pad, int(width * max(0.04, min(0.18, pop_side))))
    bot_margin = max(24, int(frame_pad * 0.72))
    box = (side_margin, top_margin, width - side_margin, height - bot_margin)
    bw, bh = box[2] - box[0], box[3] - box[1]

    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shape_mask = _build_shape_mask(width, height, box, shape=frame_style)

    # Hard chromatic offset shadow under container frame
    sh = Image.new("RGBA", (width, height), c_ink + (0,))
    sh.putalpha(shape_mask.point(lambda p: int(p * 0.34)))
    canvas.alpha_composite(sh, dest=(10, 14))

    # Layer 1: Crystalline gemstone container fill
    gem_fill = _make_gem_surface(width, height, gem_preset=gem_preset, custom_colors=pal[:3] if len(pal) >= 3 else None)
    # Add diagonal halftone dot weave in bottom-right of container for tactile editorial density
    ht = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    hdraw = ImageDraw.Draw(ht, "RGBA")
    step = max(12, int(min(bw, bh) * 0.022))
    for y in range(box[1] + bh // 3, box[3], step):
        for x in range(box[0], box[2], step):
            u = (x - box[0]) / max(1.0, float(bw))
            v = (y - box[1]) / max(1.0, float(bh))
            d_val = (u * 0.5 + v * 0.75) - 0.45
            if d_val > 0.02:
                dr = min(step * 0.36, d_val * step * 0.48)
                hdraw.ellipse((x - dr, y - dr, x + dr, y + dr), fill=(255, 255, 255, 58))
    gem_fill.alpha_composite(ht)

    frame_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    frame_layer.paste(gem_fill, (0, 0), shape_mask)

    # Crisp double outer & inner filigree border on container
    mask_np = np.array(shape_mask)
    k_outer = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    k_inner = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))
    er1 = cv2.erode(mask_np, k_outer)
    er2 = cv2.erode(mask_np, k_inner)
    border_outer = np.clip(mask_np.astype(np.int16) - er1.astype(np.int16), 0, 255).astype(np.uint8)
    border_inner = np.clip(er1.astype(np.int16) - er2.astype(np.int16), 0, 255).astype(np.uint8)
    bo_im = Image.new("RGBA", (width, height), (255, 255, 255, 0))
    bo_im.putalpha(Image.fromarray(border_outer, mode="L"))
    bi_im = Image.new("RGBA", (width, height), c_ink + (0,))
    bi_im.putalpha(Image.fromarray((border_inner * 0.28).astype(np.uint8), mode="L"))
    frame_layer.alpha_composite(bo_im)
    frame_layer.alpha_composite(bi_im)

    # Ticket tear line or decorative corner ticks
    fdraw = ImageDraw.Draw(frame_layer, "RGBA")
    if frame_style == "ticket":
        cy = (box[1] + box[3]) // 2
        for dx in range(box[0] + 34, box[2] - 34, 18):
            fdraw.line([(dx, cy), (dx + 8, cy)], fill=(255, 255, 255, 165), width=2)
    else:
        for cx, cy in [(box[0] + 24, box[1] + 24), (box[2] - 24, box[1] + 24), (box[0] + 24, box[3] - 24), (box[2] - 24, box[3] - 24)]:
            _draw_sparkle_4pt(fdraw, cx, cy, 9, (255, 255, 255, 210))

    canvas.alpha_composite(frame_layer)

    # Layer 2: Giant behind-character display word (interlocked inside frame!)
    if bg_text and bg_text.strip():
        txt = bg_text.strip().upper()
        txt_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        tdraw = ImageDraw.Draw(txt_layer, "RGBA")
        # Fit text boldly across ~88% of container width
        fs = int(bw * 0.42)
        font = _resolve_display_font(fs)
        tb = tdraw.textbbox((0, 0), txt, font=font)
        tw, th = max(1, tb[2] - tb[0]), max(1, tb[3] - tb[1])
        scale_fit = (bw * 0.88) / tw
        fs = max(28, min(int(bh * 0.46), int(fs * scale_fit)))
        font = _resolve_display_font(fs)
        tb = tdraw.textbbox((0, 0), txt, font=font)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        tx = box[0] + (bw - tw) // 2 - tb[0]
        ty = box[1] + int(bh * 0.08) - tb[1]
        # Translucent luminous ghost + crisp shadow
        tdraw.text((tx + 5, ty + 7), txt, font=font, fill=c_ink + (74,))
        tdraw.text((tx, ty), txt, font=font, fill=(255, 255, 255, 232))
        clipped_txt = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        clipped_txt.paste(txt_layer, (0, 0), shape_mask)
        canvas.alpha_composite(clipped_txt)

    # Layer 3 & 4: Prepare character (crop tight -> rim light -> scale generously -> split clip/popout)
    raw = _load_rgba(src)
    cx0, cy0, cx1, cy1 = _alpha_bbox(raw, thresh=14)
    cropped = raw.crop((cx0, cy0, cx1, cy1))

    # Apply directional rim light before placing
    if rim_strength > 0.02:
        cropped = add_rim_light(
            cropped,
            rim_color=rim_color or "#FFF7FB",
            glow_color=glow_color or _rgb_to_hex(c_sec),
            shadow_color=_rgb_to_hex(c_ink),
            strength=rim_strength,
            angle_deg=-40.0,
            rim_width=11,
            shadow_opacity=0.28,
            shadow_offset=(6, 10),
            shadow_blur=12,
        )

    # Scale so character fills & overflows frame top naturally;
    # crop_mode="thigh" / "waist" enables bold magazine-cover zoom + clean bottom/side truncation!
    cm = (crop_mode or "full").strip().lower()
    eff_scale = float(char_scale)
    if cm == "thigh":
        eff_scale = max(eff_scale, 1.44)
    elif cm == "waist":
        eff_scale = max(eff_scale, 1.72)

    target_h = int(bh * max(0.85, eff_scale))
    ratio = target_h / max(1, cropped.height)
    target_w = int(cropped.width * ratio)
    # In full-body mode keep figure inside 96% canvas width; in thigh/waist mode allow generous zoom & clean side clip!
    max_w_frac = 0.96 if cm == "full" else 1.38
    if target_w > int(width * max_w_frac):
        ratio = (width * max_w_frac) / max(1, cropped.width)
        target_w = int(cropped.width * ratio)
        target_h = int(cropped.height * ratio)

    char_resized = cropped.resize((max(1, target_w), max(1, target_h)), Image.Resampling.LANCZOS)
    char_canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    px = (width - target_w) // 2
    # Place head cleanly in the top pop-out zone above box[1]
    pop_lift = 0.16 if cm == "full" else 0.11
    py = max(4, int(box[1] - target_h * pop_lift + bh * char_offset_y))
    # Paste via centered crop if target_w > width (PIL alpha_composite requires non-negative dest)
    src_x0 = max(0, -px)
    src_y0 = max(0, -py)
    dst_x0 = max(0, px)
    dst_y0 = max(0, py)
    vis_w = min(target_w - src_x0, width - dst_x0)
    vis_h = min(target_h - src_y0, height - dst_y0)
    if vis_w > 0 and vis_h > 0:
        char_canvas.alpha_composite(
            char_resized.crop((src_x0, src_y0, src_x0 + vis_w, src_y0 + vis_h)),
            dest=(dst_x0, dst_y0),
        )

    # Split mask: below split_y -> STRICTLY clipped to container shape_mask (clean waist/thigh truncation!)
    #             above split_y -> UNCLIPPED (dramatic pop-out head/ears/wand breakout!)
    split_frac = 0.42 if cm == "full" else 0.34
    split_y = box[1] + int(bh * split_frac)
    yy = np.arange(height, dtype=np.float32)[:, None]
    # Smooth 12px transition band around split_y so upper breakout blends invisibly into clipped body
    t_below = np.clip((yy - (split_y - 6.0)) / 12.0, 0.0, 1.0)
    shape_f = (np.array(shape_mask, dtype=np.float32) / 255.0)
    combined_gate = (1.0 - t_below) * 1.0 + t_below * shape_f

    ch_arr = np.array(char_canvas, dtype=np.float32)
    ch_arr[:, :, 3] = ch_arr[:, :, 3] * combined_gate
    staged_char = Image.fromarray(np.clip(ch_arr, 0, 255).astype(np.uint8), mode="RGBA")
    canvas.alpha_composite(staged_char)

    # Foreground crisp corner sparkles overlapping pop-out boundary for depth unification
    top_draw = ImageDraw.Draw(canvas, "RGBA")
    _draw_sparkle_4pt(top_draw, box[0] + 14, box[1] - 6, 15, (255, 255, 255, 240))
    _draw_sparkle_4pt(top_draw, box[2] - 10, box[1] + 22, 11, c_acc + (235,))

    if abs(angle_deg) > 0.1:
        canvas = canvas.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True)
    return canvas


# ── 4. Multi-Style Companion Variants Engine ─────────────────────────────────

def _make_chibi_bust(im: Image.Image, pal: List[str], size: int = 360) -> Image.Image:
    """Circular pearl-rimmed face/bust close-up medallion derived from hero art."""
    x0, y0, x1, y1 = _alpha_bbox(im, thresh=16)
    bw, bh = max(1, x1 - x0), max(1, y1 - y0)
    # Focus tightly on upper-center head/bust region (top 0%..52% height, center 76% width)
    cx = (x0 + x1) // 2
    crop_h = int(bh * 0.50)
    crop_w = max(crop_h, int(bw * 0.72))
    rx0 = max(0, cx - crop_w // 2)
    ry0 = max(0, y0 - int(bh * 0.02))
    rx1 = min(im.width, rx0 + crop_w)
    ry1 = min(im.height, ry0 + crop_h)
    bust = im.crop((rx0, ry0, rx1, ry1))

    # Vibrant crystalline jewel circle background
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bg = _make_gem_surface(size, size, gem_preset="gem_prism_holo", custom_colors=pal[:3])
    circle_mask = Image.new("L", (size, size), 0)
    cd = ImageDraw.Draw(circle_mask)
    pad = 16
    cd.ellipse((pad, pad, size - pad, size - pad), fill=255)
    canvas.paste(bg, (0, 0), circle_mask)

    # Fit bust inside circle
    scale = (size - pad * 2) / max(1, min(bust.width, bust.height)) * 1.06
    nw, nh = max(1, int(bust.width * scale)), max(1, int(bust.height * scale))
    b_res = bust.resize((nw, nh), Image.Resampling.LANCZOS)
    b_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    b_layer.alpha_composite(b_res, dest=((size - nw) // 2, pad + 6))
    clipped = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    clipped.paste(b_layer, (0, 0), circle_mask)
    canvas.alpha_composite(clipped)

    # Glossy crescent highlight + double pearl/ink ring
    draw = ImageDraw.Draw(canvas, "RGBA")
    c_ink = _hex_to_rgb(pal[3] if len(pal) > 3 else "#2D1E3E")
    draw.ellipse((pad, pad, size - pad, size - pad), outline=(255, 255, 255, 245), width=8)
    draw.ellipse((pad + 9, pad + 9, size - pad - 9, size - pad - 9), outline=c_ink + (90,), width=2)
    draw.arc((pad + 18, pad + 18, size - pad - 18, size - pad - 18), 205, 310, fill=(255, 255, 255, 195), width=5)
    _draw_sparkle_4pt(draw, size * 0.80, size * 0.22, 12, (255, 255, 255, 240))
    return canvas


def _make_macro_eye_strip(im: Image.Image, pal: List[str], width: int = 560, height: int = 168) -> Image.Image:
    """High-contrast manga screentone halftone eye/expression editorial strip."""
    x0, y0, x1, y1 = _alpha_bbox(im, thresh=16)
    bw, bh = max(1, x1 - x0), max(1, y1 - y0)
    # Detect actual head crown (skip tall cat-ears/hat tips where row coverage is sparse)
    a_np = np.array(im.getchannel("A"))[y0:y1, x0:x1]
    row_cov = (a_np >= 24).sum(axis=1)
    max_cov = max(1, int(row_cov.max()))
    dense_rows = np.where(row_cov >= max(16, int(max_cov * 0.22)))[0]
    head_top = y0 + (int(dense_rows[0]) if len(dense_rows) else 0)
    # Eye band sits ~7%..26% below actual head crown
    ey0 = head_top + int(bh * 0.06)
    ey1 = head_top + int(bh * 0.25)
    # Center horizontally on the head's opaque mass (not wide skirt/arms!)
    head_slice = a_np[max(0, ey0 - y0):max(1, ey1 - y0), :]
    col_cov = (head_slice >= 24).sum(axis=0)
    h_cols = np.where(col_cov > 0)[0]
    if len(h_cols) > 16:
        hx0, hx1 = x0 + int(h_cols.min()), x0 + int(h_cols.max()) + 1
        hpad = max(8, int((hx1 - hx0) * 0.10))
        ex0, ex1 = max(x0, hx0 + hpad), min(x1, hx1 - hpad)
    else:
        ex0, ex1 = x0 + int(bw * 0.18), x1 - int(bw * 0.18)
    if ex1 <= ex0 + 16 or ey1 <= ey0 + 16:
        ex0, ey0, ex1, ey1 = x0, y0, x1, y0 + max(32, bh // 3)
    band = im.crop((ex0, ey0, ex1, ey1))

    # Composite onto soft pastel paper before halftone conversion
    c_pri = _hex_to_rgb(pal[0], (240, 101, 132))
    c_acc = _hex_to_rgb(pal[2] if len(pal) > 2 else "#FFE694", (255, 230, 148))
    c_ink = _hex_to_rgb(pal[3] if len(pal) > 3 else "#2D1E3E", (45, 30, 62))
    bg_tint = _lerp_rgb((255, 252, 250), c_acc, 0.22)

    inner_w, inner_h = width - 24, height - 24
    # Cover-fit band into inner strip
    sc = max(inner_w / max(1, band.width), inner_h / max(1, band.height))
    nw, nh = max(1, int(band.width * sc)), max(1, int(band.height * sc))
    b_res = band.resize((nw, nh), Image.Resampling.LANCZOS)
    flat = Image.new("RGB", (inner_w, inner_h), bg_tint)
    ox, oy = (inner_w - nw) // 2, (inner_h - nh) // 2
    flat.paste(b_res.convert("RGB"), (ox, oy), b_res.getchannel("A"))

    # Manga contrast boost + chromatic duotone screentone dots
    gray = np.array(flat.convert("L"), dtype=np.float32) / 255.0
    gray = np.clip((gray - 0.5) * 1.45 + 0.52, 0.0, 1.0)

    # Diagonal halftone dot grid
    yy, xx = np.mgrid[0:inner_h, 0:inner_w].astype(np.float32)
    cell = 5.5
    u = ((xx * 0.707 + yy * 0.707) % cell) / cell - 0.5
    v = ((-xx * 0.707 + yy * 0.707) % cell) / cell - 0.5
    dist = np.sqrt(u * u + v * v)
    dot_r = np.sqrt(np.clip(1.0 - gray, 0.0, 1.0)) * 0.62
    is_dot = (dist < dot_r).astype(np.float32)

    # Blend crisp linework (very dark pixels) + screentone dots in chromatic ink/primary
    line_mask = (gray < 0.26).astype(np.float32)
    tone = np.clip(is_dot * 0.62 + line_mask * 0.90, 0.0, 1.0)[:, :, None]

    paper_rgb = np.array(bg_tint, dtype=np.float32)
    mid_rgb = np.array(_lerp_rgb(c_pri, c_ink, 0.55), dtype=np.float32)
    ink_rgb = np.array(c_ink, dtype=np.float32)

    out_rgb = paper_rgb * (1.0 - tone) + mid_rgb * (tone * (1.0 - line_mask[:, :, None])) + ink_rgb * (tone * line_mask[:, :, None])
    strip_im = Image.fromarray(np.clip(out_rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")

    # Frame in crisp editorial manga panel with white outer margin & hard chromatic ink border
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rounded_rectangle((6, 6, width - 2, height - 2), radius=12, fill=c_ink + (110,))
    draw.rounded_rectangle((2, 2, width - 6, height - 6), radius=12, fill=(255, 255, 255, 250))
    canvas.paste(strip_im, (12, 12))
    draw.rectangle((12, 12, width - 12, height - 12), outline=c_ink + (230,), width=3)
    _draw_sparkle_4pt(draw, width - 24, 24, 10, c_pri + (245,))
    return canvas


def _make_silhouette_pop(im: Image.Image, pal: List[str], size: int = 420) -> Image.Image:
    """Chromatic pop-art halftone silhouette with hard offset shadow & white contour."""
    x0, y0, x1, y1 = _alpha_bbox(im, thresh=18)
    cropped = im.crop((x0, y0, x1, y1))
    sc = (size - 56) / max(1, max(cropped.width, cropped.height))
    nw, nh = max(1, int(cropped.width * sc)), max(1, int(cropped.height * sc))
    res = cropped.resize((nw, nh), Image.Resampling.LANCZOS)

    c_pri = _hex_to_rgb(pal[0], (240, 101, 132))
    c_sec = _hex_to_rgb(pal[1] if len(pal) > 1 else "#69E6FF", (105, 230, 255))
    c_ink = _hex_to_rgb(pal[3] if len(pal) > 3 else "#2D1E3E", (45, 30, 62))

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ox, oy = (size - nw) // 2, (size - nh) // 2
    a_ch = res.getchannel("A")

    # Offset pop shadow in secondary hue
    sh = Image.new("RGBA", (nw, nh), c_sec + (0,))
    sh.putalpha(a_ch.point(lambda p: int(p * 0.85)))
    canvas.alpha_composite(sh, dest=(ox + 12, oy + 12))

    # White die-cut rim
    a_np = np.array(a_ch)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    rim_a = cv2.dilate((a_np >= 24).astype(np.uint8) * 255, k)
    rim_im = Image.new("RGBA", (nw, nh), (255, 255, 255, 0))
    rim_im.putalpha(Image.fromarray(rim_a, mode="L"))
    canvas.alpha_composite(rim_im, dest=(ox, oy))

    # Primary chromatic silhouette filled with subtle polka dots
    sil = Image.new("RGBA", (nw, nh), c_pri + (255,))
    sdraw = ImageDraw.Draw(sil, "RGBA")
    for y in range(6, nh, 14):
        for x in range(6, nw, 14):
            sdraw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=c_ink + (48,))
    sil_masked = Image.new("RGBA", (nw, nh), (0, 0, 0, 0))
    sil_masked.paste(sil, (0, 0), a_ch)
    canvas.alpha_composite(sil_masked, dest=(ox, oy))
    return canvas


def _make_duotone_vignette(im: Image.Image, pal: List[str], size: int = 380) -> Image.Image:
    """Luminous gemstone duotone portrait vignette for coasters/stamps/badges."""
    x0, y0, x1, y1 = _alpha_bbox(im, thresh=16)
    bw, bh = max(1, x1 - x0), max(1, y1 - y0)
    # Upper 65% composition crop
    crop_h = int(bh * 0.65)
    cropped = im.crop((x0, y0, x1, min(im.height, y0 + crop_h)))

    c_pri = _hex_to_rgb(pal[0], (240, 101, 132))
    c_acc = _hex_to_rgb(pal[2] if len(pal) > 2 else "#FFE694", (255, 230, 148))
    c_ink = _hex_to_rgb(pal[3] if len(pal) > 3 else "#2D1E3E", (45, 30, 62))

    # Duotone map luminance -> dark chromatic ink -> vivid primary -> luminous warm highlight
    rgb_np = np.array(cropped.convert("RGB"), dtype=np.float32)
    lum = (0.299 * rgb_np[:, :, 0] + 0.587 * rgb_np[:, :, 1] + 0.114 * rgb_np[:, :, 2]) / 255.0
    lum = np.clip((lum - 0.5) * 1.25 + 0.52, 0.0, 1.0)

    c0 = np.array(c_ink, dtype=np.float32)
    c1 = np.array(c_pri, dtype=np.float32)
    c2 = np.array(_lerp_rgb((255, 250, 245), c_acc, 0.45), dtype=np.float32)

    low_t = np.clip(lum / 0.5, 0.0, 1.0)[:, :, None]
    hi_t = np.clip((lum - 0.5) / 0.5, 0.0, 1.0)[:, :, None]
    duo = np.where((lum < 0.5)[:, :, None], c0 * (1.0 - low_t) + c1 * low_t, c1 * (1.0 - hi_t) + c2 * hi_t)
    duo_im = Image.fromarray(np.dstack([np.clip(duo, 0, 255).astype(np.uint8), np.array(cropped.getchannel("A"))]), mode="RGBA")

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bg = _make_gem_surface(size, size, gem_preset="gem_peach_opal", custom_colors=pal[:3])
    mask = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mask)
    pad = 14
    md.rounded_rectangle((pad, pad, size - pad, size - pad), radius=int(size * 0.24), fill=255)
    canvas.paste(bg, (0, 0), mask)

    sc = (size - pad * 2) / max(1, min(duo_im.width, duo_im.height)) * 1.02
    nw, nh = max(1, int(duo_im.width * sc)), max(1, int(duo_im.height * sc))
    d_res = duo_im.resize((nw, nh), Image.Resampling.LANCZOS)
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    layer.alpha_composite(d_res, dest=((size - nw) // 2, pad + 4))
    clipped = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    clipped.paste(layer, (0, 0), mask)
    canvas.alpha_composite(clipped)

    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rounded_rectangle((pad, pad, size - pad, size - pad), radius=int(size * 0.24), outline=(255, 255, 255, 245), width=7)
    draw.rounded_rectangle((pad + 10, pad + 10, size - pad - 10, size - pad - 10), radius=int(size * 0.20), outline=c_ink + (90,), width=2)
    return canvas


def generate_character_variants(
    src: Any,
    out_dir: str,
    palette: Optional[Any] = None,
    kinds: Sequence[str] = ("chibi_bust", "macro_eye_strip", "silhouette_pop", "duotone_vignette"),
) -> Dict[str, str]:
    """Generate multi-style graphic companion variants from one hero illustration."""
    im = _load_rgba(src)
    pal = _parse_palette(palette)
    os.makedirs(out_dir, exist_ok=True)
    builders = {
        "chibi_bust": lambda: _make_chibi_bust(im, pal),
        "macro_eye_strip": lambda: _make_macro_eye_strip(im, pal),
        "silhouette_pop": lambda: _make_silhouette_pop(im, pal),
        "duotone_vignette": lambda: _make_duotone_vignette(im, pal),
    }
    outputs: Dict[str, str] = {}
    for k in kinds:
        k_clean = k.strip()
        if k_clean not in builders:
            continue
        out_path = os.path.join(out_dir, f"{k_clean}.png")
        builders[k_clean]().save(out_path)
        outputs[k_clean] = out_path
    return outputs


# ── 5. Crystalline Gemstone Bevel Frame ──────────────────────────────────────

def render_gem_frame(
    width: int = 720,
    height: int = 960,
    gem_preset: str = "gem_prism_holo",
    border_px: int = 26,
    radius: int = 34,
    src: Optional[Any] = None,
    palette: Optional[Any] = None,
    corner_glints: bool = True,
) -> Image.Image:
    """Render a multi-faceted luminous crystalline gemstone bevel frame (optional artwork inside)."""
    pal = _parse_palette(palette) if palette else None
    bw = max(8, int(border_px))
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    # Outer crystalline surface clipped to rounded outer rect
    gem = _make_gem_surface(width, height, gem_preset=gem_preset, custom_colors=pal[:3] if pal and len(pal) >= 3 else None)

    outer_mask = Image.new("L", (width, height), 0)
    od = ImageDraw.Draw(outer_mask)
    od.rounded_rectangle((6, 6, width - 6, height - 6), radius=radius, fill=255)

    inner_mask = Image.new("L", (width, height), 0)
    idraw = ImageDraw.Draw(inner_mask)
    ir = max(8, radius - bw // 2)
    idraw.rounded_rectangle((6 + bw, 6 + bw, width - 6 - bw, height - 6 - bw), radius=ir, fill=255)

    ring_mask = ImageChops.subtract(outer_mask, inner_mask)

    # Mitered 3D crystal bevel shading on the ring (top bright specular, bottom caustic bounce, sides tinted)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    d_top = yy - 6.0
    d_bot = (height - 6.0) - yy
    d_left = xx - 6.0
    d_right = (width - 6.0) - xx
    min_d = np.minimum(np.minimum(d_top, d_bot), np.minimum(d_left, d_right))
    gem_np = np.array(gem, dtype=np.float32)

    is_top = (d_top == min_d)[:, :, None]
    is_bot = (d_bot == min_d)[:, :, None]
    is_right = (d_right == min_d)[:, :, None]

    # Top facet catches pure specular light; bottom catches luminous caustic glow; right catches deep Fresnel
    gem_np[:, :, :3] = np.where(is_top, gem_np[:, :, :3] * 0.72 + 255.0 * 0.28, gem_np[:, :, :3])
    gem_np[:, :, :3] = np.where(is_bot, gem_np[:, :, :3] * 0.80 + 255.0 * 0.20, gem_np[:, :, :3])
    gem_np[:, :, :3] = np.where(is_right, gem_np[:, :, :3] * 0.86, gem_np[:, :, :3])
    bevel_gem = Image.fromarray(np.clip(gem_np, 0, 255).astype(np.uint8), mode="RGBA")

    # Optional center artwork clipped cleanly inside inner window
    if src is not None:
        art = _load_rgba(src)
        iw, ih = width - 12 - bw * 2, height - 12 - bw * 2
        sc = max(iw / max(1, art.width), ih / max(1, art.height))
        nw, nh = max(1, int(art.width * sc)), max(1, int(art.height * sc))
        ares = art.resize((nw, nh), Image.Resampling.LANCZOS)
        alayer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        alayer.alpha_composite(ares, dest=((width - nw) // 2, (height - nh) // 2))
        canvas.paste(alayer, (0, 0), inner_mask)

    # Composite crystalline bevel frame ring
    ring_im = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ring_im.paste(bevel_gem, (0, 0), ring_mask)
    canvas.alpha_composite(ring_im)

    # Crisp glass hairline highlights along outer & inner crystal bevel edges
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rounded_rectangle((6, 6, width - 6, height - 6), radius=radius, outline=(255, 255, 255, 235), width=3)
    draw.rounded_rectangle((6 + bw, 6 + bw, width - 6 - bw, height - 6 - bw), radius=ir, outline=(255, 255, 255, 220), width=3)
    draw.rounded_rectangle((6 + bw // 2, 6 + bw // 2, width - 6 - bw // 2, height - 6 - bw // 2), radius=max(8, radius - bw // 4), outline=(255, 255, 255, 115), width=1)

    if corner_glints:
        g_off = 6 + bw // 2
        _draw_sparkle_4pt(draw, g_off + 12, g_off + 12, max(12, bw * 0.72), (255, 255, 255, 248))
        _draw_sparkle_4pt(draw, width - g_off - 12, height - g_off - 12, max(11, bw * 0.62), (255, 255, 255, 238))
        _draw_sparkle_4pt(draw, width - g_off - 12, g_off + 12, max(8, bw * 0.44), (255, 255, 255, 210))
        _draw_sparkle_4pt(draw, g_off + 12, height - g_off - 12, max(8, bw * 0.44), (255, 255, 255, 210))

    return canvas


# ── CLI Entrypoint ───────────────────────────────────────────────────────────

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="character_stage.py",
        description="Artboard V2.5 Character-Interlock, Rim-Light, Multi-Style Variants & Gemstone Frame Engine",
    )
    add_contract_args(p)
    sub = p.add_subparsers(dest="cmd", required=True)

    p_rim = sub.add_parser("rim_light", help="Add directional Fresnel rim lighting + chromatic shadow / sticker rim")
    p_rim.add_argument("--in", dest="inp", required=True, help="Input transparent RGBA PNG")
    p_rim.add_argument("--out", required=True, help="Output RGBA PNG path")
    p_rim.add_argument("--rim-color", default="#FFF0F6")
    p_rim.add_argument("--glow-color", default="#FF85B3")
    p_rim.add_argument("--shadow-color", default="#2A1B3D")
    p_rim.add_argument("--strength", type=float, default=0.88)
    p_rim.add_argument("--angle", type=float, default=-45.0)
    p_rim.add_argument("--rim-width", type=int, default=12)
    p_rim.add_argument("--sticker-border", type=int, default=0)
    p_rim.add_argument("--sticker-color", default="#FFFFFF")

    p_pop = sub.add_parser("popout", help="Render 4-layer truncated pop-out character stage with behind-char text")
    p_pop.add_argument("--in", dest="inp", required=True, help="Input transparent RGBA PNG")
    p_pop.add_argument("--out", required=True, help="Output RGBA PNG path")
    p_pop.add_argument("--width", type=int, default=760)
    p_pop.add_argument("--height", type=int, default=980)
    p_pop.add_argument("--frame-style", choices=["ticket", "card", "scallop", "arch", "gem_panel"], default="ticket")
    p_pop.add_argument("--bg-text", default="")
    p_pop.add_argument("--palette", default="#F06584,#69E6FF,#FFE694,#2D1E3E")
    p_pop.add_argument("--gem-preset", choices=sorted(GEM_PRESETS.keys()), default="gem_prism_holo")
    p_pop.add_argument("--pop-top", type=float, default=0.22)
    p_pop.add_argument("--char-scale", type=float, default=1.18)
    p_pop.add_argument("--crop-mode", choices=["full", "thigh", "waist"], default="full")
    p_pop.add_argument("--rim-color", default="#FFF7FB")
    p_pop.add_argument("--glow-color", default=None)
    p_pop.add_argument("--angle", type=float, default=0.0)

    p_var = sub.add_parser("variants", help="Derive multi-style graphic companion variants from hero art")
    p_var.add_argument("--in", dest="inp", required=True, help="Input transparent RGBA PNG")
    p_var.add_argument("--out-dir", required=True, help="Directory to write variant PNGs")
    p_var.add_argument("--palette", default="#F06584,#69E6FF,#FFE694,#2D1E3E")
    p_var.add_argument("--kinds", default="chibi_bust,macro_eye_strip,silhouette_pop,duotone_vignette")

    p_gem = sub.add_parser("gem_frame", help="Render crystalline multi-faceted gemstone bevel frame")
    p_gem.add_argument("--in", dest="inp", default=None, help="Optional artwork to place inside frame")
    p_gem.add_argument("--out", required=True, help="Output RGBA PNG path")
    p_gem.add_argument("--width", type=int, default=720)
    p_gem.add_argument("--height", type=int, default=960)
    p_gem.add_argument("--gem-preset", choices=sorted(GEM_PRESETS.keys()), default="gem_prism_holo")
    p_gem.add_argument("--border-px", type=int, default=26)
    p_gem.add_argument("--radius", type=int, default=34)
    p_gem.add_argument("--palette", default=None)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    schema_payload = {
        "script": "character_stage.py",
        "subcommands": ["rim_light", "popout", "variants", "gem_frame"],
        "gem_presets": sorted(GEM_PRESETS.keys()),
    }
    example_cmd = 'python scripts/character_stage.py popout --in hero.png --out stage.png --frame-style ticket --bg-text RAY'
    handled, rest_argv, _ = prehandle_argv(raw_argv, script="character_stage.py", schema=schema_payload, example=example_cmd)
    if handled is not None:
        return int(handled)

    parser = _build_parser()
    args = parser.parse_args(rest_argv)
    if maybe_handle_contract(args, script="character_stage.py", schema=schema_payload, example=example_cmd):
        return 0

    if args.cmd == "rim_light":
        out_im = add_rim_light(
            args.inp,
            rim_color=args.rim_color,
            glow_color=args.glow_color,
            shadow_color=args.shadow_color,
            strength=args.strength,
            angle_deg=args.angle,
            rim_width=args.rim_width,
            sticker_border=args.sticker_border,
            sticker_color=args.sticker_color,
        )
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        out_im.save(args.out)
        print(json.dumps({"ok": True, "cmd": "rim_light", "out": args.out, "size": list(out_im.size)}, ensure_ascii=False))
        return 0

    if args.cmd == "popout":
        out_im = render_popout_stage(
            args.inp,
            width=args.width,
            height=args.height,
            frame_style=args.frame_style,
            bg_text=args.bg_text,
            palette=args.palette,
            gem_preset=args.gem_preset,
            pop_top=args.pop_top,
            char_scale=args.char_scale,
            crop_mode=args.crop_mode,
            rim_color=args.rim_color,
            glow_color=args.glow_color,
            angle_deg=args.angle,
        )
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        out_im.save(args.out)
        print(json.dumps({"ok": True, "cmd": "popout", "out": args.out, "size": list(out_im.size), "frame_style": args.frame_style}, ensure_ascii=False))
        return 0

    if args.cmd == "variants":
        kinds = [k.strip() for k in args.kinds.split(",") if k.strip()]
        outs = generate_character_variants(args.inp, args.out_dir, palette=args.palette, kinds=kinds)
        print(json.dumps({"ok": True, "cmd": "variants", "out_dir": args.out_dir, "files": outs}, ensure_ascii=False))
        return 0

    if args.cmd == "gem_frame":
        out_im = render_gem_frame(
            width=args.width,
            height=args.height,
            gem_preset=args.gem_preset,
            border_px=args.border_px,
            radius=args.radius,
            src=args.inp,
            palette=args.palette,
        )
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        out_im.save(args.out)
        print(json.dumps({"ok": True, "cmd": "gem_frame", "out": args.out, "size": list(out_im.size), "gem_preset": args.gem_preset}, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
