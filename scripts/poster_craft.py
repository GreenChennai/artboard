# -*- coding: utf-8 -*-
"""Theme-agnostic tactile poster & collectible merch craft engine.

Generates five reusable, theme-neutral poster and collectible craft assets
for any user palette, copy, dimensions, and transparent artwork PNG:

  python scripts/poster_craft.py backdrop --mode dark_charcoal --out bg.png
  python scripts/poster_craft.py shell    --frame-style solid --out shell.svg
  python scripts/poster_craft.py merch    --kind acrylic_standee --in art.png --out standee.png
  python scripts/poster_craft.py card     --kind social_card --out card.svg
  python scripts/poster_craft.py ornament --kind sparkles --out deco.svg

Every invocation emits a single-line JSON envelope on stdout.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import os
import random
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as _xml_escape

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Color, XML, Geometry & CLI Helpers
# ---------------------------------------------------------------------------

BACKDROP_PRESETS: dict[str, dict[str, object]] = {
    "dark_charcoal": {
        "stops": ["#362D2B", "#2E2625", "#211A19"],
        "geometry": "radial",
        "dark": True,
        "default_pattern_color": "#FFFFFF",
    },
    "nocturnal_holo": {
        "stops": ["#5A4368", "#2B3046", "#162A35"],
        "geometry": "aurora",
        "dark": True,
        "default_pattern_color": "#CBE8FF",
    },
    "pastel_veil": {
        "stops": ["#FFFDF9", "#FFF2F5", "#EBF7FD"],
        "geometry": "veil",
        "dark": False,
        "default_pattern_color": "#C9B3C4",
    },
    "pop_diagonal": {
        "stops": ["#FFEBF0", "#FFF8F9", "#E2FAFC"],
        "geometry": "diagonal",
        "dark": False,
        "default_pattern_color": "#D69EB2",
    },
}

FONT_STACK = "system-ui, -apple-system, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"


def parse_hex(color: str) -> tuple[int, int, int, int]:
    """Parse #RGB, #RGBA, #RRGGBB, or #RRGGBBAA into (r, g, b, a) ints."""
    if not isinstance(color, str):
        raise ValueError(f"Expected hex color string, got {type(color).__name__}")
    raw = color.strip()
    if not raw:
        raise ValueError("Empty hex color string")
    c = raw.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    elif len(c) == 4:
        c = "".join(ch * 2 for ch in c)
    if len(c) == 6:
        try:
            return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), 255
        except ValueError as exc:
            raise ValueError(f"Invalid hex color: {color!r}") from exc
    if len(c) == 8:
        try:
            return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), int(c[6:8], 16)
        except ValueError as exc:
            raise ValueError(f"Invalid hex color: {color!r}") from exc
    raise ValueError(f"Invalid hex color: {color!r}")


def normalize_hex(color: str) -> str:
    """Validate and return canonical #RRGGBB (or #RRGGBBAA if alpha < 255)."""
    r, g, b, a = parse_hex(color)
    if a == 255:
        return f"#{r:02X}{g:02X}{b:02X}"
    return f"#{r:02X}{g:02X}{b:02X}{a:02X}"


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(round(v)))) for v in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def mix_rgb(
    c1: tuple[int, int, int], c2: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, float(t)))
    return (
        int(round(c1[0] * (1.0 - t) + c2[0] * t)),
        int(round(c1[1] * (1.0 - t) + c2[1] * t)),
        int(round(c1[2] * (1.0 - t) + c2[2] * t)),
    )


def lighten_hex(color: str, amount: float) -> str:
    r, g, b, _ = parse_hex(color)
    return rgb_to_hex(mix_rgb((r, g, b), (255, 255, 255), amount))


def darken_hex(color: str, amount: float) -> str:
    r, g, b, _ = parse_hex(color)
    return rgb_to_hex(mix_rgb((r, g, b), (18, 16, 26), amount))


def relative_luma(rgb: tuple[int, int, int]) -> float:
    return (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255.0


def xml_escape(text: str) -> str:
    return _xml_escape(text or "", {'"': "&quot;", "'": "&apos;"})


def _ensure_parent_dir(path: str) -> str:
    if not path or not str(path).strip():
        raise ValueError("Output path --out must be a non-empty file path")
    abs_path = os.path.abspath(path)
    parent = os.path.dirname(abs_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return abs_path


def _validate_positive_dim(name: str, value: int | float, min_val: float = 16.0) -> None:
    if value < min_val:
        raise ValueError(f"{name} must be >= {min_val}, got {value}")


def _sparkle_4pt_path(cx: float, cy: float, r: float, ry: float | None = None) -> str:
    """Concave 4-point sparkle path centered at (cx, cy)."""
    rx = float(r)
    ry_val = float(r if ry is None else ry)
    return (
        f"M {cx:.2f},{cy - ry_val:.2f} "
        f"Q {cx:.2f},{cy:.2f} {cx + rx:.2f},{cy:.2f} "
        f"Q {cx:.2f},{cy:.2f} {cx:.2f},{cy + ry_val:.2f} "
        f"Q {cx:.2f},{cy:.2f} {cx - rx:.2f},{cy:.2f} "
        f"Q {cx:.2f},{cy:.2f} {cx:.2f},{cy - ry_val:.2f} Z"
    )


def _heart_path(cx: float, cy: float, size: float) -> str:
    """Crisp symmetric heart path centered around (cx, cy)."""
    s = float(size)
    top_y = cy - 0.18 * s
    bot_y = cy + 0.56 * s
    return (
        f"M {cx:.2f},{bot_y:.2f} "
        f"C {cx - 0.72 * s:.2f},{cy + 0.14 * s:.2f} "
        f"{cx - 0.78 * s:.2f},{cy - 0.58 * s:.2f} "
        f"{cx - 0.28 * s:.2f},{cy - 0.58 * s:.2f} "
        f"C {cx - 0.08 * s:.2f},{cy - 0.58 * s:.2f} "
        f"{cx:.2f},{top_y - 0.16 * s:.2f} "
        f"{cx:.2f},{top_y:.2f} "
        f"C {cx:.2f},{top_y - 0.16 * s:.2f} "
        f"{cx + 0.08 * s:.2f},{cy - 0.58 * s:.2f} "
        f"{cx + 0.28 * s:.2f},{cy - 0.58 * s:.2f} "
        f"C {cx + 0.78 * s:.2f},{cy - 0.58 * s:.2f} "
        f"{cx + 0.72 * s:.2f},{cy + 0.14 * s:.2f} "
        f"{cx:.2f},{bot_y:.2f} Z"
    )


def _write_verified_svg(svg_text: str, out_path: str) -> str:
    """Verify XML well-formedness and write SVG to disk."""
    ET.fromstring(svg_text)
    abs_out = _ensure_parent_dir(out_path)
    with open(abs_out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(svg_text)
    return abs_out


def _embed_image_data_uri(image_path: str) -> tuple[str, int, int]:
    """Read local image file and return (data_uri, w, h) with zero external URLs."""
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"Image file not found: {image_path}")
    with Image.open(image_path) as im:
        w, h = im.size
        buf = io.BytesIO()
        im.convert("RGBA").save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}", w, h


def emit_json(payload: dict, code: int = 0) -> int:
    print(json.dumps(payload, ensure_ascii=False))
    return code


class JsonArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that emits single-line JSON errors on parse failures."""

    def error(self, message: str) -> None:  # type: ignore[override]
        emit_json(
            {
                "ok": False,
                "error": message,
                "hint": f"Run `{self.prog} --help` to inspect required flags and valid choices.",
            },
            code=2,
        )
        raise SystemExit(2)


# ---------------------------------------------------------------------------
# Subcommand 1: backdrop — Multi-plane Z0 atmospheric canvas PNG generator
# ---------------------------------------------------------------------------

def _parse_stops(stops_str: str, fallback: list[str]) -> list[tuple[int, int, int]]:
    if not stops_str or not stops_str.strip():
        return [parse_hex(c)[:3] for c in fallback]
    tokens = [tok.strip() for tok in stops_str.split(",") if tok.strip()]
    if not tokens:
        raise ValueError("--stops provided but no valid hex stops found")
    parsed = [parse_hex(tok)[:3] for tok in tokens]
    if len(parsed) == 1:
        c = parsed[0]
        parsed = [mix_rgb(c, (255, 255, 255), 0.08), c, mix_rgb(c, (0, 0, 0), 0.12)]
    return parsed


def _parse_halftone_corners(spec: str) -> list[tuple[str, tuple[int, int, int]]]:
    if not spec or not spec.strip():
        return []
    valid = {"tl", "tr", "bl", "br"}
    result: list[tuple[str, tuple[int, int, int]]] = []
    for raw in spec.split(","):
        item = raw.strip()
        if not item:
            continue
        if ":" not in item:
            raise ValueError(
                f"Invalid --halftone-corners item {item!r}; expected corner:#hex (e.g. tl:#F7A8BE)"
            )
        corner, color_str = item.split(":", 1)
        corner_l = corner.strip().lower()
        if corner_l not in valid:
            raise ValueError(
                f"Unknown halftone corner {corner_l!r}; expected one of tl, tr, bl, br"
            )
        rgb = parse_hex(color_str.strip())[:3]
        result.append((corner_l, rgb))
    return result


def _interpolate_stops(t: np.ndarray, stops: list[tuple[int, int, int]]) -> np.ndarray:
    """Vectorized multi-stop RGB gradient interpolation over t in [0, 1]."""
    n = len(stops)
    t_clamped = np.clip(t, 0.0, 1.0).astype(np.float32)
    arr = np.array(stops, dtype=np.float32)  # (n, 3)
    if n == 2:
        return arr[0] * (1.0 - t_clamped[..., None]) + arr[1] * t_clamped[..., None]
    scaled = t_clamped * (n - 1)
    idx0 = np.minimum(np.floor(scaled).astype(np.int32), n - 2)
    frac = (scaled - idx0).astype(np.float32)
    # Smoothstep within segment for velvet transitions
    frac = frac * frac * (3.0 - 2.0 * frac)
    c0 = arr[idx0]
    c1 = arr[idx0 + 1]
    return c0 * (1.0 - frac[..., None]) + c1 * frac[..., None]


def _apply_backdrop_pattern(
    canvas: np.ndarray,
    pattern: str,
    pattern_rgb: tuple[int, int, int],
) -> None:
    """In-place subtle geometric pattern (gingham / argyle / grid) at 6-12% opacity."""
    if pattern == "none":
        return
    h, w, _ = canvas.shape
    p_col = np.array(pattern_rgb, dtype=np.float32)
    yy = np.arange(h, dtype=np.int32)[:, None]
    xx = np.arange(w, dtype=np.int32)[None, :]

    if pattern == "gingham":
        period = max(24, min(w, h) // 20)
        half = period // 2
        h_band = ((yy % period) < half).astype(np.float32)
        v_band = ((xx % period) < half).astype(np.float32)
        alpha = np.clip(h_band * 0.055 + v_band * 0.055, 0.0, 0.12)
        canvas[:] = canvas * (1.0 - alpha[..., None]) + p_col * alpha[..., None]
    elif pattern == "argyle":
        period = max(36, min(w, h) // 14)
        u = (xx + yy) % period
        v = (xx - yy) % period
        diamond = (((u < period // 2) ^ (v < period // 2))).astype(np.float32) * 0.065
        line_u = ((u < 2) | (u == period // 2)).astype(np.float32)
        line_v = ((v < 2) | (v == period // 2)).astype(np.float32)
        stitch = np.maximum(line_u, line_v) * 0.095
        alpha = np.clip(np.maximum(diamond, stitch), 0.0, 0.12)
        canvas[:] = canvas * (1.0 - alpha[..., None]) + p_col * alpha[..., None]
    elif pattern == "grid":
        period = max(28, min(w, h) // 18)
        line_w = 1 if min(w, h) < 700 else 2
        gx = (xx % period) < line_w
        gy = (yy % period) < line_w
        grid_mask = (gx | gy).astype(np.float32) * 0.085
        # Subtle cross emphasis every 4th intersection
        major_x = (xx % (period * 4)) < line_w
        major_y = (yy % (period * 4)) < line_w
        major = (major_x & major_y).astype(np.float32) * 0.035
        alpha = np.clip(grid_mask + major, 0.0, 0.12)
        canvas[:] = canvas * (1.0 - alpha[..., None]) + p_col * alpha[..., None]
    else:
        raise ValueError(f"Unsupported backdrop pattern: {pattern!r}")


def _apply_ghost_art(
    canvas: np.ndarray, art_path: str, art_opacity: float
) -> None:
    """Composite a soft-vignetted, low-opacity full-bleed ghost echo of artwork."""
    if not os.path.isfile(art_path):
        raise FileNotFoundError(f"Backdrop --art file not found: {art_path}")
    h, w, _ = canvas.shape
    with Image.open(art_path) as raw:
        im = raw.convert("RGBA")
    aw, ah = im.size
    if aw <= 0 or ah <= 0:
        raise ValueError(f"Invalid artwork dimensions in {art_path}")
    scale = max(w / aw, h / ah) * 1.06
    nw, nh = max(w, int(round(aw * scale))), max(h, int(round(ah * scale)))
    resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - w) // 2
    top = (nh - h) // 2
    cropped = resized.crop((left, top, left + w, top + h))
    blur_r = max(1.2, min(w, h) * 0.0022)
    cropped = cropped.filter(ImageFilter.GaussianBlur(radius=blur_r))

    arr = np.array(cropped, dtype=np.float32)
    art_rgb = arr[..., :3]
    art_a = arr[..., 3] / 255.0

    # Smooth elliptical soft vignette so ghost echo melts into canvas edges
    yn = (np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None])
    xn = (np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :])
    r2 = (xn / 0.96) ** 2 + (yn / 0.96) ** 2
    vignette = np.clip(1.0 - np.clip((r2 - 0.20) / 0.85, 0.0, 1.0), 0.0, 1.0)
    vignette = vignette * vignette * (3.0 - 2.0 * vignette)

    eff_a = np.clip(art_a * vignette * float(art_opacity), 0.0, 1.0)
    canvas[:] = canvas * (1.0 - eff_a[..., None]) + art_rgb * eff_a[..., None]


def _apply_halftone_corners(
    canvas: np.ndarray,
    corners: list[tuple[str, tuple[int, int, int]]],
) -> None:
    """Progressive-radius anti-aliased rotated halftone dot-matrix corner fades."""
    h, w, _ = canvas.shape
    pitch = max(10.0, min(w, h) * 0.0145)
    r_max = pitch * 0.36
    falloff = max(48.0, w * 0.38)
    angle_map = {"tl": 28.0, "tr": 26.0, "bl": 30.0, "br": 28.0}
    origin_map = {
        "tl": (0.0, 0.0),
        "tr": (float(w - 1), 0.0),
        "bl": (0.0, float(h - 1)),
        "br": (float(w - 1), float(h - 1)),
    }

    for corner, rgb in corners:
        ox, oy = origin_map[corner]
        theta = math.radians(angle_map[corner])
        ct, st = math.cos(theta), math.sin(theta)

        # Restrict compute to corner bounding box [ox ± falloff, oy ± falloff]
        x0 = max(0, int(math.floor(ox - falloff - pitch)))
        x1 = min(w, int(math.ceil(ox + falloff + pitch)))
        y0 = max(0, int(math.floor(oy - falloff - pitch)))
        y1 = min(h, int(math.ceil(oy + falloff + pitch)))
        if x1 <= x0 or y1 <= y0:
            continue

        xs = np.arange(x0, x1, dtype=np.float32)[None, :] - ox
        ys = np.arange(y0, y1, dtype=np.float32)[:, None] - oy

        # Rotate into halftone screen lattice
        u = xs * ct + ys * st
        v = -xs * st + ys * ct

        cu = np.round(u / pitch) * pitch
        cv_coord = np.round(v / pitch) * pitch

        du = u - cu
        dv = v - cv_coord
        d_cell = np.hypot(du, dv)

        # Evaluate falloff at snapped cell center so every dot is a crisp true circle
        dist_corner = np.hypot(cu, cv_coord)
        decay = np.clip(1.0 - dist_corner / falloff, 0.0, 1.0)
        dot_r = r_max * np.power(decay, 1.25)

        # Anti-aliased coverage (refined print-grade translucency so headers stay 100% legible)
        cov = np.clip((dot_r - d_cell) / 1.15 + 0.5, 0.0, 1.0)
        cov = np.where(dot_r > 0.65, cov, 0.0) * 0.68

        col = np.array(rgb, dtype=np.float32)
        roi = canvas[y0:y1, x0:x1]
        canvas[y0:y1, x0:x1] = roi * (1.0 - cov[..., None]) + col * cov[..., None]


def _apply_speedlines(
    canvas: np.ndarray,
    is_dark: bool,
    stops: list[tuple[int, int, int]],
    seed: int,
) -> None:
    """Crisp 36-deg diagonal tapered luminous meteor streaks (——— • • •) + 4-pt star dust."""
    h, w, _ = canvas.shape
    rng = random.Random(seed + 1337)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")

    angle = math.radians(36.0)
    dx, dy = math.cos(angle), math.sin(angle)
    nx, ny = -dy, dx

    if is_dark:
        palette = [
            (255, 255, 255),
            mix_rgb(stops[0], (255, 255, 255), 0.72),
            mix_rgb(stops[-1], (200, 245, 255), 0.70),
        ]
    else:
        palette = [
            (255, 255, 255),
            mix_rgb(stops[0], (255, 255, 255), 0.35),
            mix_rgb(stops[-1], (255, 255, 255), 0.35),
        ]

    # Render 14-18 tapered meteor streaks with 3-4 trailing dots
    n_streaks = 16
    for i in range(n_streaks):
        # Place streaks gracefully around upper/outer zones
        cx = rng.uniform(0.05 * w, 0.92 * w)
        cy = rng.uniform(0.04 * h, 0.90 * h)
        length = rng.uniform(0.11 * w, 0.27 * w)
        half_w = rng.uniform(1.4, 3.2) * max(0.7, min(w, h) / 1080.0)
        col = palette[i % len(palette)]
        alpha_main = int(rng.uniform(135, 215) if is_dark else rng.uniform(155, 230))

        # Tapered needle polygon: sharp tail -> slightly wider bright head
        x_tail = cx - dx * length
        y_tail = cy - dy * length
        x_mid = cx - dx * (length * 0.14)
        y_mid = cy - dy * (length * 0.14)
        x_tip = cx + dx * (half_w * 2.2)
        y_tip = cy + dy * (half_w * 2.2)

        poly = [
            (x_tail, y_tail),
            (x_mid + nx * half_w, y_mid + ny * half_w),
            (x_tip, y_tip),
            (x_mid - nx * half_w, y_mid - ny * half_w),
        ]
        draw.polygon(poly, fill=(col[0], col[1], col[2], alpha_main))

        # 3-4 trailing dots aligned along exact 36-deg axis behind/ahead
        n_dots = rng.choice([3, 4])
        gap = max(6.0, half_w * 4.4)
        for j in range(1, n_dots + 1):
            dist_j = gap * j + (j - 1) * half_w * 1.4
            px = x_tip + dx * dist_j
            py = y_tip + dy * dist_j
            r_dot = max(1.1, half_w * (1.05 - 0.18 * j))
            a_dot = max(55, int(alpha_main * (1.0 - 0.17 * j)))
            draw.ellipse(
                (px - r_dot, py - r_dot, px + r_dot, py + r_dot),
                fill=(col[0], col[1], col[2], a_dot),
            )

    # Subtle crisp 4-point concave star dust
    n_stars = 26
    scale = max(0.65, min(w, h) / 1080.0)
    for i in range(n_stars):
        sx = rng.uniform(0.04 * w, 0.96 * w)
        sy = rng.uniform(0.04 * h, 0.96 * h)
        r_star = rng.uniform(4.5, 13.5) * scale
        col = palette[i % len(palette)]
        a_star = int(rng.uniform(130, 225))
        # Build concave 4-point diamond polygon (8 vertices)
        k = 0.24
        pts = [
            (sx, sy - r_star),
            (sx + r_star * k, sy - r_star * k),
            (sx + r_star, sy),
            (sx + r_star * k, sy + r_star * k),
            (sx, sy + r_star),
            (sx - r_star * k, sy + r_star * k),
            (sx - r_star, sy),
            (sx - r_star * k, sy - r_star * k),
        ]
        draw.polygon(pts, fill=(col[0], col[1], col[2], a_star))

    # Slight soft bloom blend + crisp original overlay
    ov_arr = np.array(overlay, dtype=np.float32)
    ov_a = (ov_arr[..., 3] / 255.0)[..., None]
    canvas[:] = canvas * (1.0 - ov_a) + ov_arr[..., :3] * ov_a


def render_backdrop(
    *,
    width: int = 1080,
    height: int = 1440,
    mode: str = "dark_charcoal",
    stops: str = "",
    art: str = "",
    art_opacity: float = 0.16,
    halftone_corners: str = "",
    speedlines: bool = False,
    pattern: str = "none",
    pattern_color: str = "",
    grain: float = 0.03,
    bokeh: bool = False,
    seed: int = 7,
    out: str,
) -> dict:
    """Render multi-plane Z0 atmospheric backdrop PNG."""
    _validate_positive_dim("width", width)
    _validate_positive_dim("height", height)
    if mode not in BACKDROP_PRESETS:
        raise ValueError(
            f"Unknown backdrop mode {mode!r}; expected one of {sorted(BACKDROP_PRESETS)}"
        )
    if not (0.0 <= art_opacity <= 1.0):
        raise ValueError(f"--art-opacity must be in [0.0, 1.0], got {art_opacity}")
    if not (0.0 <= grain <= 0.5):
        raise ValueError(f"--grain must be in [0.0, 0.5], got {grain}")
    if pattern not in {"none", "gingham", "argyle", "grid"}:
        raise ValueError(f"Unknown pattern {pattern!r}")

    preset = BACKDROP_PRESETS[mode]
    parsed_stops = _parse_stops(stops, preset["stops"])  # type: ignore[arg-type]
    parsed_corners = _parse_halftone_corners(halftone_corners)
    if pattern_color and pattern_color.strip():
        pat_rgb = parse_hex(pattern_color)[:3]
    else:
        pat_rgb = parse_hex(str(preset["default_pattern_color"]))[:3]

    # Normalized coordinate grids
    u = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]

    geom = str(preset["geometry"])
    if geom == "radial":
        # Warm studio elliptical vignette centered slightly above midpoint
        dx = (u - 0.50) * 1.12
        dy = (v - 0.42) * 0.96
        t = np.clip(np.hypot(dx, dy) / 0.88, 0.0, 1.0)
    elif geom == "aurora":
        # Nocturnal twilight diagonal flow + subtle radial glow
        diag = 0.55 * u + 0.65 * v - 0.10
        glow = 0.14 * np.exp(-(((u - 0.25) / 0.45) ** 2 + ((v - 0.22) / 0.40) ** 2))
        t = np.clip(diag - glow, 0.0, 1.0)
    elif geom == "veil":
        # Sunlit high-key pastel veil (soft top-left warmth to airy bottom-right sky)
        t = np.clip(0.32 * u + 0.78 * v - 0.05, 0.0, 1.0)
    else:
        # pop_diagonal: crisp 135-deg blush -> pearl -> cyan
        t = np.clip(0.54 * u + 0.54 * v - 0.04, 0.0, 1.0)

    canvas = _interpolate_stops(t, parsed_stops)  # float32 (H, W, 3)

    # Secondary subtle holographic aura lift for nocturnal_holo
    if mode == "nocturnal_holo":
        aura = np.exp(-(((u - 0.78) / 0.42) ** 2 + ((v - 0.28) / 0.36) ** 2))
        aura_col = np.array(mix_rgb(parsed_stops[0], (140, 220, 255), 0.45), dtype=np.float32)
        canvas = canvas * (1.0 - 0.16 * aura[..., None]) + aura_col * (0.16 * aura[..., None])

    # Layer 2: Subtle geometric pattern
    _apply_backdrop_pattern(canvas, pattern, pat_rgb)

    # Layer 3: Ghost artwork echo
    if art and art.strip():
        _apply_ghost_art(canvas, art.strip(), art_opacity)

    # Layer 4: Progressive-radius halftone corner fades
    if parsed_corners:
        _apply_halftone_corners(canvas, parsed_corners)

    # Layer 5: Diagonal luminous meteor speedlines + 4-pt star dust
    avg_luma = float(np.mean(canvas) / 255.0)
    if speedlines:
        _apply_speedlines(canvas, is_dark=(avg_luma < 0.48), stops=parsed_stops, seed=seed)

    # Layer 5B (V2.5): Crystalline gemstone bokeh orbs & diagonal prism light shafts (kills flat voids!)
    if bokeh:
        rng_b = np.random.default_rng(seed + 911)
        is_dk = avg_luma < 0.48
        # Soft diagonal 45-deg prism caustic light shafts
        shaft_u = 0.62 * u + 0.38 * v
        shaft = (
            np.exp(-((shaft_u - 0.30) / 0.055) ** 2) * 0.55
            + np.exp(-((shaft_u - 0.72) / 0.045) ** 2) * 0.42
        )
        shaft_col = np.array((255.0, 255.0, 255.0) if is_dk else mix_rgb(parsed_stops[-1], (255, 255, 255), 0.75), dtype=np.float32)
        shaft_alpha = (0.11 if is_dk else 0.22) * shaft[..., None]
        canvas = canvas * (1.0 - shaft_alpha) + shaft_col * shaft_alpha
        # Translucent luminous bokeh crystal orbs
        for oi in range(11):
            bx = float(rng_b.uniform(0.06, 0.94))
            by = float(rng_b.uniform(0.08, 0.92))
            br = float(rng_b.uniform(0.035, 0.115))
            dist2 = ((u - bx) * (width / max(1.0, height))) ** 2 + (v - by) ** 2
            orb = np.exp(-dist2 / (br * br))
            ring = np.exp(-((np.sqrt(dist2) - br * 0.78) / max(0.004, br * 0.09)) ** 2)
            col_i = np.array(mix_rgb(parsed_stops[oi % len(parsed_stops)], (255, 255, 255), 0.65), dtype=np.float32)
            a_orb = (0.14 if is_dk else 0.20) * orb[..., None] + (0.16 if is_dk else 0.14) * ring[..., None]
            canvas = canvas * (1.0 - np.clip(a_orb, 0.0, 0.45)) + col_i * np.clip(a_orb, 0.0, 0.45)

    # Layer 6: Anti-banding triangular dither + monochrome film grain
    rng = np.random.default_rng(seed)
    dither = (
        rng.random((height, width), dtype=np.float32)
        - rng.random((height, width), dtype=np.float32)
    ) * 0.75
    if grain > 0.0:
        noise = rng.normal(0.0, grain * 145.0, size=(height, width)).astype(np.float32)
        canvas += (noise + dither)[..., None]
    else:
        canvas += dither[..., None]

    out_u8 = np.clip(np.rint(canvas), 0, 255).astype(np.uint8)
    abs_out = _ensure_parent_dir(out)
    Image.fromarray(out_u8, mode="RGB").save(abs_out, format="PNG")

    return {
        "ok": True,
        "subcommand": "backdrop",
        "out": abs_out,
        "width": width,
        "height": height,
        "mode": mode,
        "pattern": pattern,
        "halftone_corners": [c for c, _ in parsed_corners],
        "speedlines": bool(speedlines),
        "has_art_echo": bool(art and art.strip()),
    }


# ---------------------------------------------------------------------------
# Subcommand 2: shell — Studio showcase perimeter frame & header/footer SVG
# ---------------------------------------------------------------------------

def _chevron_row_svg(
    x_start: float,
    y_center: float,
    count: int,
    size: float,
    step: float,
    direction: int,
    color: str,
) -> list[str]:
    """Generate crisp vector chevrons (direction=+1 for ▸, -1 for ◂)."""
    elems: list[str] = []
    half_h = size * 0.56
    for i in range(count):
        cx = x_start + i * step
        if direction > 0:
            pts = (
                f"{cx - size * 0.45:.2f},{y_center - half_h:.2f} "
                f"{cx + size * 0.55:.2f},{y_center:.2f} "
                f"{cx - size * 0.45:.2f},{y_center + half_h:.2f}"
            )
        else:
            pts = (
                f"{cx + size * 0.45:.2f},{y_center - half_h:.2f} "
                f"{cx - size * 0.55:.2f},{y_center:.2f} "
                f"{cx + size * 0.45:.2f},{y_center + half_h:.2f}"
            )
        elems.append(f'<polygon points="{pts}" fill="{color}" opacity="0.88"/>')
    return elems


def _scallop_ribbon_path(
    x0: float,
    x1: float,
    y_outer: float,
    y_inner: float,
    r: float,
    facing_down: bool,
) -> tuple[str, str]:
    """Return (filled_ribbon_path, dashed_stitch_path) with continuous semicircular scallops."""
    span = max(r * 2.0, x1 - x0)
    n_arcs = max(4, int(round(span / (2.0 * r))))
    r_adj = span / (2.0 * n_arcs)
    sweep = 1 if facing_down else 0

    # Fill path: outer edge -> inner scalloped edge -> close
    fill_cmds = [f"M {x0:.2f},{y_outer:.2f}", f"L {x1:.2f},{y_outer:.2f}", f"L {x1:.2f},{y_inner:.2f}"]
    # Trace right-to-left along inner edge
    if facing_down:
        # Right to left with downward bulging semicircles => sweep=1
        cur_x = x1
        for _ in range(n_arcs):
            nxt_x = cur_x - 2.0 * r_adj
            fill_cmds.append(f"A {r_adj:.2f},{r_adj:.2f} 0 0,1 {nxt_x:.2f},{y_inner:.2f}")
            cur_x = nxt_x
    else:
        # Right to left with upward bulging semicircles => sweep=0
        cur_x = x1
        for _ in range(n_arcs):
            nxt_x = cur_x - 2.0 * r_adj
            fill_cmds.append(f"A {r_adj:.2f},{r_adj:.2f} 0 0,0 {nxt_x:.2f},{y_inner:.2f}")
            cur_x = nxt_x
    fill_cmds.append("Z")

    # Running-stitch path slightly inset toward outer edge
    stitch_y = y_inner - (r_adj * 0.38 if facing_down else -r_adj * 0.38)
    stitch_path = f"M {x0 + 6:.2f},{stitch_y:.2f} L {x1 - 6:.2f},{stitch_y:.2f}"
    return " ".join(fill_cmds), stitch_path


def render_shell(
    *,
    width: int = 1080,
    height: int = 1440,
    frame_style: str = "solid",
    border_color: str = "#F07B8E",
    border_stops: str = "#FF9CE3,#A69EFF,#69E6FF,#8CFFD9",
    border_width: float = 22.0,
    ink_color: str = "#FFFFFF",
    bar_color: str = "#FFFFFF",
    left_brand: str = "",
    center_title: str = "",
    center_sub: str = "",
    right_mark: str = "",
    footer_text: str = "",
    out: str,
) -> dict:
    """Render transparent-center studio showcase perimeter frame & header/footer SVG."""
    _validate_positive_dim("width", width)
    _validate_positive_dim("height", height)
    if border_width <= 0 or border_width >= min(width, height) * 0.35:
        raise ValueError(f"--border-width must be > 0 and < 35% of min dim, got {border_width}")
    if frame_style not in {"solid", "iridescent_foil", "scallop_lace", "double_line"}:
        raise ValueError(f"Unknown --frame-style {frame_style!r}")

    b_col = normalize_hex(border_color)
    ink = normalize_hex(ink_color)
    bar = normalize_hex(bar_color)
    foil_tokens = [tok.strip() for tok in border_stops.split(",") if tok.strip()]
    if not foil_tokens:
        raise ValueError("--border-stops must contain at least one hex color")
    foil_hexes = [normalize_hex(tok) for tok in foil_tokens]
    if len(foil_hexes) == 1:
        foil_hexes = [foil_hexes[0], lighten_hex(foil_hexes[0], 0.35)]

    w, h = float(width), float(height)
    bw = float(border_width)
    half_bw = bw / 2.0

    has_header = any(s.strip() for s in (left_brand, center_title, center_sub, right_mark))
    has_footer = bool(footer_text.strip())

    defs: list[str] = []
    body: list[str] = []

    # --- Frame geometry ---
    top_ribbon_h = 0.0
    bot_ribbon_h = 0.0

    if frame_style == "solid":
        body.append(
            f'<rect x="{half_bw:.2f}" y="{half_bw:.2f}" '
            f'width="{w - bw:.2f}" height="{h - bw:.2f}" '
            f'fill="none" stroke="{b_col}" stroke-width="{bw:.2f}"/>'
        )
        inset = bw + 9.0
        body.append(
            f'<rect x="{inset:.2f}" y="{inset:.2f}" '
            f'width="{w - 2 * inset:.2f}" height="{h - 2 * inset:.2f}" '
            f'fill="none" stroke="{ink}" stroke-width="1.25" opacity="0.48"/>'
        )
        # Subtle editorial corner L-ticks (placed outside masthead text lane)
        t_len = max(12.0, min(w, h) * 0.016)
        c_in = inset + 5.0
        for cx, cy, sx, sy in (
            (c_in, c_in, 1, 1),
            (w - c_in, c_in, -1, 1),
            (c_in, h - c_in, 1, -1),
            (w - c_in, h - c_in, -1, -1),
        ):
            body.append(
                f'<path d="M {cx + sx * t_len:.2f},{cy:.2f} L {cx:.2f},{cy:.2f} '
                f'L {cx:.2f},{cy + sy * t_len:.2f}" fill="none" '
                f'stroke="{ink}" stroke-width="1.3" opacity="0.45"/>'
            )

    elif frame_style == "iridescent_foil":
        stops_svg = []
        n_s = len(foil_hexes)
        for idx, hx in enumerate(foil_hexes):
            pct = 100.0 * idx / max(1, n_s - 1)
            stops_svg.append(f'<stop offset="{pct:.1f}%" stop-color="{hx}"/>')
        defs.append(
            '<linearGradient id="foilGrad" x1="0%" y1="0%" x2="100%" y2="100%">'
            + "".join(stops_svg)
            + "</linearGradient>"
        )
        defs.append(
            '<linearGradient id="foilSheen" x1="100%" y1="0%" x2="0%" y2="100%">'
            '<stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.55"/>'
            '<stop offset="32%" stop-color="#FFFFFF" stop-opacity="0.0"/>'
            '<stop offset="52%" stop-color="#FFFFFF" stop-opacity="0.45"/>'
            '<stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.05"/>'
            "</linearGradient>"
        )
        body.append(
            f'<rect x="{half_bw:.2f}" y="{half_bw:.2f}" '
            f'width="{w - bw:.2f}" height="{h - bw:.2f}" '
            f'fill="none" stroke="url(#foilGrad)" stroke-width="{bw:.2f}"/>'
        )
        body.append(
            f'<rect x="{half_bw:.2f}" y="{half_bw:.2f}" '
            f'width="{w - bw:.2f}" height="{h - bw:.2f}" '
            f'fill="none" stroke="url(#foilSheen)" stroke-width="{bw * 0.85:.2f}"/>'
        )
        inset = bw + 8.0
        body.append(
            f'<rect x="{inset:.2f}" y="{inset:.2f}" '
            f'width="{w - 2 * inset:.2f}" height="{h - 2 * inset:.2f}" '
            f'fill="none" stroke="url(#foilGrad)" stroke-width="1.6" opacity="0.78"/>'
        )
        # Corner foil 4-point sparkles
        sr = max(7.0, bw * 0.42)
        for cx, cy in (
            (inset, inset),
            (w - inset, inset),
            (inset, h - inset),
            (w - inset, h - inset),
        ):
            body.append(
                f'<path d="{_sparkle_4pt_path(cx, cy, sr)}" fill="url(#foilGrad)" opacity="0.92"/>'
            )

    elif frame_style == "scallop_lace":
        top_ribbon_h = max(62.0 if has_header else 30.0, bw * (2.8 if has_header else 1.35))
        bot_ribbon_h = max(50.0 if has_footer else 30.0, bw * (2.3 if has_footer else 1.35))
        scallop_r = max(10.0, min(18.0, bw * 0.68))

        # Top scalloped ribbon
        top_fill, top_stitch = _scallop_ribbon_path(
            bw, w - bw, bw, bw + top_ribbon_h, scallop_r, facing_down=True
        )
        body.append(f'<path d="{top_fill}" fill="{bar}"/>')
        body.append(
            f'<path d="{top_stitch}" fill="none" stroke="{b_col}" '
            f'stroke-width="1.8" stroke-dasharray="6 5" stroke-linecap="round" opacity="0.82"/>'
        )

        # Bottom scalloped ribbon
        bot_fill, bot_stitch = _scallop_ribbon_path(
            bw, w - bw, h - bw, h - bw - bot_ribbon_h, scallop_r, facing_down=False
        )
        body.append(f'<path d="{bot_fill}" fill="{bar}"/>')
        body.append(
            f'<path d="{bot_stitch}" fill="none" stroke="{b_col}" '
            f'stroke-width="1.8" stroke-dasharray="6 5" stroke-linecap="round" opacity="0.82"/>'
        )

        # Solid outer perimeter frame + inner running-stitch border
        body.append(
            f'<rect x="{half_bw:.2f}" y="{half_bw:.2f}" '
            f'width="{w - bw:.2f}" height="{h - bw:.2f}" '
            f'fill="none" stroke="{b_col}" stroke-width="{bw:.2f}"/>'
        )
        body.append(
            f'<rect x="{bw * 0.5:.2f}" y="{bw * 0.5:.2f}" '
            f'width="{w - bw:.2f}" height="{h - bw:.2f}" '
            f'fill="none" stroke="{bar}" stroke-width="1.6" '
            f'stroke-dasharray="7 6" stroke-linecap="round" opacity="0.85"/>'
        )

    elif frame_style == "double_line":
        outer_sw = max(3.0, bw * 0.34)
        inner_sw = max(1.5, bw * 0.14)
        outer_off = max(12.0, bw * 0.72)
        inner_off = outer_off + max(11.0, bw * 0.55)
        body.append(
            f'<rect x="{outer_off:.2f}" y="{outer_off:.2f}" '
            f'width="{w - 2 * outer_off:.2f}" height="{h - 2 * outer_off:.2f}" '
            f'fill="none" stroke="{b_col}" stroke-width="{outer_sw:.2f}"/>'
        )
        body.append(
            f'<rect x="{inner_off:.2f}" y="{inner_off:.2f}" '
            f'width="{w - 2 * inner_off:.2f}" height="{h - 2 * inner_off:.2f}" '
            f'fill="none" stroke="{b_col}" stroke-width="{inner_sw:.2f}" opacity="0.85"/>'
        )
        # Corner 4-point diamond rosettes
        rosette_r = max(9.0, bw * 0.50)
        mid_off = (outer_off + inner_off) * 0.5
        for cx, cy in (
            (mid_off, mid_off),
            (w - mid_off, mid_off),
            (mid_off, h - mid_off),
            (w - mid_off, h - mid_off),
        ):
            d_pts = (
                f"{cx:.2f},{cy - rosette_r:.2f} "
                f"{cx + rosette_r:.2f},{cy:.2f} "
                f"{cx:.2f},{cy + rosette_r:.2f} "
                f"{cx - rosette_r:.2f},{cy:.2f}"
            )
            body.append(
                f'<polygon points="{d_pts}" fill="{bar}" stroke="{b_col}" stroke-width="1.8"/>'
            )
            body.append(
                f'<path d="{_sparkle_4pt_path(cx, cy, rosette_r * 0.68)}" fill="{b_col}"/>'
            )

    # --- Optional 3-column Architectural Masthead ---
    if has_header:
        scale_f = max(0.62, min(w / 1080.0, 1.35))
        pad_x = bw + max(28.0, w * 0.036)
        if frame_style == "scallop_lace":
            y_mid = bw + top_ribbon_h * 0.48
            # Choose readable text ink: if ink matches bar color closely, fallback to border_color
            bar_luma = relative_luma(parse_hex(bar)[:3])
            ink_luma = relative_luma(parse_hex(ink)[:3])
            head_ink = b_col if abs(bar_luma - ink_luma) < 0.16 else ink
        else:
            y_mid = bw + max(42.0, 48.0 * scale_f)
            head_ink = ink

        body.append('<g id="shell-masthead">')
        side_fs = 15.0 * scale_f
        title_fs = 24.0 * scale_f
        sub_fs = 12.5 * scale_f

        if left_brand.strip():
            body.append(
                f'<text x="{pad_x + 12.0 * scale_f:.2f}" y="{y_mid + side_fs * 0.35:.2f}" '
                f'font-family="Georgia, EB Garamond, serif" font-style="italic" font-size="{side_fs * 1.12:.1f}" '
                f'font-weight="700" letter-spacing="1.4" fill="{head_ink}" '
                f'text-anchor="start">{xml_escape(left_brand.strip())}</text>'
            )

        if right_mark.strip():
            body.append(
                f'<text x="{w - pad_x - 12.0 * scale_f:.2f}" y="{y_mid + side_fs * 0.35:.2f}" '
                f'font-family="Georgia, EB Garamond, serif" font-style="italic" font-size="{side_fs * 1.08:.1f}" '
                f'font-weight="700" letter-spacing="1.4" fill="{head_ink}" '
                f'text-anchor="end">{xml_escape(right_mark.strip())}</text>'
            )

        has_ct = bool(center_title.strip())
        has_cs = bool(center_sub.strip())
        if has_ct and has_cs:
            body.append(
                f'<text x="{w * 0.5:.2f}" y="{y_mid - 6.0 * scale_f:.2f}" '
                f'font-family="{FONT_STACK}" font-size="{title_fs:.1f}" '
                f'font-weight="800" letter-spacing="3.2" fill="{head_ink}" '
                f'text-anchor="middle">{xml_escape(center_title.strip())}</text>'
            )
            rule_half = min(w * 0.22, max(60.0, len(center_title.strip()) * title_fs * 0.34))
            body.append(
                f'<line x1="{w * 0.5 - rule_half:.2f}" y1="{y_mid + 3.0 * scale_f:.2f}" '
                f'x2="{w * 0.5 + rule_half:.2f}" y2="{y_mid + 3.0 * scale_f:.2f}" '
                f'stroke="{head_ink}" stroke-width="1.2" opacity="0.65"/>'
            )
            body.append(
                f'<text x="{w * 0.5:.2f}" y="{y_mid + 19.0 * scale_f:.2f}" '
                f'font-family="{FONT_STACK}" font-size="{sub_fs:.1f}" '
                f'font-weight="600" letter-spacing="2.6" fill="{head_ink}" opacity="0.88" '
                f'text-anchor="middle">{xml_escape(center_sub.strip())}</text>'
            )
        elif has_ct:
            body.append(
                f'<text x="{w * 0.5:.2f}" y="{y_mid + title_fs * 0.34:.2f}" '
                f'font-family="{FONT_STACK}" font-size="{title_fs:.1f}" '
                f'font-weight="800" letter-spacing="3.2" fill="{head_ink}" '
                f'text-anchor="middle">{xml_escape(center_title.strip())}</text>'
            )
        elif has_cs:
            body.append(
                f'<text x="{w * 0.5:.2f}" y="{y_mid + sub_fs * 0.35:.2f}" '
                f'font-family="{FONT_STACK}" font-size="{sub_fs:.1f}" '
                f'font-weight="600" letter-spacing="2.6" fill="{head_ink}" '
                f'text-anchor="middle">{xml_escape(center_sub.strip())}</text>'
            )
        body.append("</g>")

    # --- Optional Chevron-Bracketed Footer ---
    if has_footer:
        scale_f = max(0.62, min(w / 1080.0, 1.35))
        if frame_style == "scallop_lace":
            y_foot = h - bw - bot_ribbon_h * 0.46
            bar_luma = relative_luma(parse_hex(bar)[:3])
            ink_luma = relative_luma(parse_hex(ink)[:3])
            foot_ink = b_col if abs(bar_luma - ink_luma) < 0.16 else ink
        else:
            y_foot = h - bw - max(30.0, 36.0 * scale_f)
            foot_ink = ink

        ft = footer_text.strip()
        foot_fs = 14.0 * scale_f
        foot_track = 2.6 * scale_f
        # Include full letter-spacing + CJK width so chevrons NEVER touch footer text!
        char_units = sum(1.12 if ord(c) >= 0x2E80 else 0.72 for c in ft)
        est_text_w = max(90.0, char_units * foot_fs + max(0, len(ft) - 1) * foot_track)
        chev_count = 6
        chev_sz = 7.4 * scale_f
        chev_step = 10.0 * scale_f
        chev_span = chev_count * chev_step
        gap = 28.0 * scale_f

        body.append('<g id="shell-footer">')
        body.append(
            f'<text x="{w * 0.5:.2f}" y="{y_foot + foot_fs * 0.34:.2f}" '
            f'font-family="{FONT_STACK}" font-size="{foot_fs:.1f}" '
            f'font-weight="700" letter-spacing="{foot_track:.1f}" fill="{foot_ink}" '
            f'text-anchor="middle">{xml_escape(ft)}</text>'
        )
        left_end = w * 0.5 - est_text_w * 0.5 - gap
        left_start = max(bw + 26.0, left_end - chev_span)
        right_start = w * 0.5 + est_text_w * 0.5 + gap
        if left_end - left_start > chev_step * 2:
            actual_n = min(chev_count, int((left_end - left_start) / chev_step))
            body.extend(
                _chevron_row_svg(
                    left_end - actual_n * chev_step,
                    y_foot,
                    actual_n,
                    chev_sz,
                    chev_step,
                    direction=1,
                    color=foot_ink,
                )
            )
            body.extend(
                _chevron_row_svg(
                    right_start,
                    y_foot,
                    actual_n,
                    chev_sz,
                    chev_step,
                    direction=-1,
                    color=foot_ink,
                )
            )
            # Flanking micro 4-point stars
            star_r = 6.2 * scale_f
            body.append(
                f'<path d="{_sparkle_4pt_path(left_end - actual_n * chev_step - 14.0 * scale_f, y_foot, star_r)}" '
                f'fill="{foot_ink}" opacity="0.9"/>'
            )
            body.append(
                f'<path d="{_sparkle_4pt_path(right_start + actual_n * chev_step + 6.0 * scale_f, y_foot, star_r)}" '
                f'fill="{foot_ink}" opacity="0.9"/>'
            )
        body.append("</g>")

    defs_block = f"<defs>{''.join(defs)}</defs>" if defs else ""
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        f"{defs_block}{''.join(body)}</svg>"
    )
    abs_out = _write_verified_svg(svg, out)

    return {
        "ok": True,
        "subcommand": "shell",
        "out": abs_out,
        "width": width,
        "height": height,
        "frame_style": frame_style,
        "has_header": has_header,
        "has_footer": has_footer,
    }


# ---------------------------------------------------------------------------
# Subcommand 3: merch — Physical collectible mockup PNG renderer
# ---------------------------------------------------------------------------

def _load_trimmed_rgba(in_path: str) -> Image.Image:
    if not os.path.isfile(in_path):
        raise FileNotFoundError(f"Input artwork PNG not found: {in_path}")
    with Image.open(in_path) as raw:
        im = raw.convert("RGBA")
    arr = np.array(im, dtype=np.uint8)
    ys, xs = np.nonzero(arr[..., 3] > 12)
    if ys.size == 0:
        raise ValueError(f"Input image {in_path!r} has no visible non-transparent pixels")
    x0 = max(0, int(xs.min()) - 2)
    y0 = max(0, int(ys.min()) - 2)
    x1 = min(arr.shape[1], int(xs.max()) + 3)
    y1 = min(arr.shape[0], int(ys.max()) + 3)
    return im.crop((x0, y0, x1, y1))


def _fit_rgba_box(
    im: Image.Image, max_w: int, max_h: int
) -> Image.Image:
    aw, ah = im.size
    scale = min(max_w / max(1, aw), max_h / max(1, ah))
    nw = max(1, int(round(aw * scale)))
    nh = max(1, int(round(ah * scale)))
    return im.resize((nw, nh), Image.Resampling.LANCZOS)


def _alpha_over(dst: np.ndarray, src: np.ndarray) -> np.ndarray:
    """Porter-Duff source-over on float32 RGBA arrays in [0, 1]."""
    sa = src[..., 3:4]
    da = dst[..., 3:4]
    out_a = sa + da * (1.0 - sa)
    safe_a = np.maximum(out_a, 1e-6)
    out_rgb = (src[..., :3] * sa + dst[..., :3] * da * (1.0 - sa)) / safe_a
    return np.concatenate([np.where(out_a > 1e-6, out_rgb, 0.0), out_a], axis=-1)


def _rgba_u8_to_f(im: Image.Image) -> np.ndarray:
    return np.array(im, dtype=np.float32) / 255.0


def _rgba_f_to_pil(arr: np.ndarray) -> Image.Image:
    u8 = np.clip(np.rint(arr * 255.0), 0, 255).astype(np.uint8)
    return Image.fromarray(u8, mode="RGBA")


def _make_merch_backing(
    size: int,
    primary: tuple[int, int, int],
    secondary: tuple[int, int, int],
    accent: tuple[int, int, int],
    pattern: str,
    seed: int = 11,
) -> np.ndarray:
    """Return float32 RGB backing array (size, size, 3) in [0, 1]."""
    yy = np.arange(size, dtype=np.float32)[:, None]
    xx = np.arange(size, dtype=np.float32)[None, :]
    p_f = np.array(primary, dtype=np.float32) / 255.0
    s_f = np.array(secondary, dtype=np.float32) / 255.0
    a_f = np.array(accent, dtype=np.float32) / 255.0

    # Gentle radial gradient base from bright secondary to richer secondary/primary
    dist = np.hypot((xx - size * 0.5) / (size * 0.55), (yy - size * 0.45) / (size * 0.55))
    rad = np.clip(dist, 0.0, 1.0)[..., None]
    light_s = s_f * 0.78 + 0.22
    base = light_s * (1.0 - 0.35 * rad) + s_f * (0.35 * rad)

    if pattern == "solid":
        return np.clip(base * 0.88 + p_f * 0.12 * rad, 0.0, 1.0)

    if pattern == "gingham":
        period = max(22, size // 18)
        half = period // 2
        hb = ((yy.astype(np.int32) % period) < half).astype(np.float32)
        vb = ((xx.astype(np.int32) % period) < half).astype(np.float32)
        w1 = np.clip(hb * 0.24 + vb * 0.24, 0.0, 0.52)[..., None]
        return np.clip(base * (1.0 - w1) + p_f * w1, 0.0, 1.0)

    if pattern == "stripe":
        period = max(24, size // 16)
        diag = (xx + yy).astype(np.int32) % period
        band = (diag < period // 2).astype(np.float32)[..., None]
        pin = ((diag >= period // 2) & (diag < period // 2 + max(2, period // 12))).astype(np.float32)[..., None]
        out = base * (1.0 - 0.32 * band) + p_f * (0.32 * band)
        out = out * (1.0 - 0.40 * pin) + a_f * (0.40 * pin)
        return np.clip(out, 0.0, 1.0)

    if pattern == "glitter":
        rng = np.random.default_rng(seed)
        grad_t = np.clip(0.55 * (xx / size) + 0.45 * (yy / size), 0.0, 1.0)[..., None]
        bg = p_f * 0.52 * (1.0 - grad_t) + s_f * 0.55 * grad_t + a_f * 0.14
        # Deterministic iridescent glitter flecks
        cell = max(6, size // 120)
        gh, gw = (size + cell - 1) // cell, (size + cell - 1) // cell
        sparkles = (rng.random((gh, gw)) > 0.84).astype(np.float32)
        intens = rng.uniform(0.45, 1.0, size=(gh, gw)).astype(np.float32) * sparkles
        intens_up = cv2.resize(intens, (size, size), interpolation=cv2.INTER_NEAREST)
        tint_sel = rng.integers(0, 3, size=(gh, gw))
        tint_up = cv2.resize(tint_sel.astype(np.uint8), (size, size), interpolation=cv2.INTER_NEAREST)
        glit_col = np.where(
            tint_up[..., None] == 0,
            np.array([1.0, 1.0, 1.0], dtype=np.float32),
            np.where(tint_up[..., None] == 1, a_f, light_s),
        )
        out = bg * (1.0 - intens_up[..., None] * 0.85) + glit_col * (intens_up[..., None] * 0.85)
        return np.clip(out, 0.0, 1.0)

    raise ValueError(f"Unsupported merch pattern: {pattern!r}")


def _diagonal_glare_layer(
    size: int, clip_mask: np.ndarray, strength: float = 0.38
) -> np.ndarray:
    """Crisp 45-degree specular glass glare band clipped to clip_mask (float32 RGBA)."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    u = xx / size
    v = yy / size
    # 45-degree diagonal coordinate s = (u + v) / sqrt(2)
    s = (u + v) * 0.70710678
    # Broad glossy specular band + razor-thin crisp secondary catchlight ribbon
    band1 = np.clip(1.0 - np.abs(s - 0.54) / 0.085, 0.0, 1.0)
    band1 = np.power(band1, 0.55) * 0.78
    band2 = np.clip(1.0 - np.abs(s - 0.69) / 0.024, 0.0, 1.0) * 0.52
    # Gentle top-left studio softbox falloff
    falloff = np.clip(1.18 - 0.55 * v, 0.35, 1.0)
    glare_a = np.clip((band1 + band2) * falloff * strength, 0.0, 0.78) * clip_mask
    rgb = np.ones((size, size, 3), dtype=np.float32)
    return np.concatenate([rgb, glare_a[..., None]], axis=-1)


def _make_shadow_layer(
    mask_f: np.ndarray,
    dx: int,
    dy: int,
    blur_px: float,
    opacity: float = 0.34,
    rgb: tuple[float, float, float] = (0.10, 0.08, 0.14),
) -> np.ndarray:
    """Create soft ambient drop shadow float32 RGBA from mask_f in [0, 1]."""
    h, w = mask_f.shape
    shifted = np.zeros((h, w), dtype=np.float32)
    src_y0 = max(0, -dy)
    src_y1 = min(h, h - dy)
    src_x0 = max(0, -dx)
    src_x1 = min(w, w - dx)
    dst_y0 = max(0, dy)
    dst_y1 = dst_y0 + (src_y1 - src_y0)
    dst_x0 = max(0, dx)
    dst_x1 = dst_x0 + (src_x1 - src_x0)
    if src_y1 > src_y0 and src_x1 > src_x0:
        shifted[dst_y0:dst_y1, dst_x0:dst_x1] = mask_f[src_y0:src_y1, src_x0:src_x1]
    k = max(3, int(round(blur_px)) * 2 + 1)
    blurred = cv2.GaussianBlur(shifted, (k, k), sigmaX=max(1.0, blur_px * 0.45))
    sh_a = np.clip(blurred * opacity, 0.0, 1.0)
    col = np.zeros((h, w, 3), dtype=np.float32)
    col[..., 0] = rgb[0]
    col[..., 1] = rgb[1]
    col[..., 2] = rgb[2]
    return np.concatenate([col, sh_a[..., None]], axis=-1)


def _rounded_star_sdf(size: int, outer_r: float, inner_r: float, round_px: float) -> np.ndarray:
    """Signed distance field (positive inside, negative outside) for a rounded 5-point star."""
    cx, cy = size * 0.5, size * 0.515
    pts: list[tuple[float, float]] = []
    for i in range(10):
        ang = -math.pi * 0.5 + i * (math.pi / 5.0)
        r = outer_r if i % 2 == 0 else inner_r
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    mask_im = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask_im).polygon(pts, fill=255)
    raw = (np.array(mask_im, dtype=np.uint8) > 127).astype(np.uint8)
    # Round corners symmetrically using signed distance offset (shrink by round_px then expand)
    d_in = cv2.distanceTransform(raw, cv2.DIST_L2, 5)
    core = (d_in >= round_px).astype(np.uint8)
    d_out_core = cv2.distanceTransform(1 - core, cv2.DIST_L2, 5)
    # SDF > 0 inside rounded star, < 0 outside
    sdf = round_px - d_out_core
    # Smooth inside distance too for concentric border accuracy
    rounded_bin = (sdf >= 0.0).astype(np.uint8)
    d_inside = cv2.distanceTransform(rounded_bin, cv2.DIST_L2, 5)
    d_outside = cv2.distanceTransform(1 - rounded_bin, cv2.DIST_L2, 5)
    return d_inside - d_outside


def _scallop_tile_sdf(size: int) -> np.ndarray:
    """Signed distance field (positive inside) for a wavy scalloped rounded-square tile."""
    mask_im = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask_im)
    pad = size * 0.165
    x0, y0, x1, y1 = pad, pad, size - pad, size - pad
    draw.rounded_rectangle((x0, y0, x1, y1), radius=size * 0.06, fill=255)

    # Scallop lobes around all 4 edges
    n_lobes = 7
    span = x1 - x0
    step = span / n_lobes
    r_lobe = step * 0.54
    for i in range(n_lobes + 1):
        t = x0 + i * step
        # Top & bottom edges
        draw.ellipse((t - r_lobe, y0 - r_lobe * 0.82, t + r_lobe, y0 + r_lobe * 0.82), fill=255)
        draw.ellipse((t - r_lobe, y1 - r_lobe * 0.82, t + r_lobe, y1 + r_lobe * 0.82), fill=255)
        # Left & right edges
        draw.ellipse((x0 - r_lobe * 0.82, t - r_lobe, x0 + r_lobe * 0.82, t + r_lobe), fill=255)
        draw.ellipse((x1 - r_lobe * 0.82, t - r_lobe, x1 + r_lobe * 0.82, t + r_lobe), fill=255)

    bin_mask = (np.array(mask_im, dtype=np.uint8) > 127).astype(np.uint8)
    d_in = cv2.distanceTransform(bin_mask, cv2.DIST_L2, 5)
    d_out = cv2.distanceTransform(1 - bin_mask, cv2.DIST_L2, 5)
    return d_in - d_out


def _render_acrylic_standee(
    art: Image.Image,
    size: int,
    primary: tuple[int, int, int],
    secondary: tuple[int, int, int],
    accent: tuple[int, int, int],
) -> Image.Image:
    s = size
    scale = s / 960.0
    # Heroic 80% scale so standee character commands visual weight cleanly
    fitted = _fit_rgba_box(art, int(s * 0.78), int(s * 0.80))
    fw, fh = fitted.size

    # Position standee artwork so bottom plugs cleanly into translucent baseplate slot
    slot_y = int(round(s * 0.875))
    art_x = (s - fw) // 2
    art_y = max(int(round(s * 0.04)), slot_y - fh)

    art_canvas = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    art_canvas.paste(fitted, (art_x, art_y), fitted)
    art_f = _rgba_u8_to_f(art_canvas)

    # Smooth die-cut acrylic flange via cv2.distanceTransform
    fg = (art_f[..., 3] > 0.08).astype(np.uint8)
    k_close = max(5, int(round(12 * scale)) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_close, k_close))
    fg_closed = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, kernel)
    dist = cv2.distanceTransform(1 - fg_closed, cv2.DIST_L2, 5)

    flange_px = max(7.0, 16.5 * scale)
    white_rim_px = max(3.0, 6.2 * scale)

    acrylic_mask = np.clip((flange_px - dist) / 1.35 + 0.5, 0.0, 1.0)
    white_rim_mask = np.clip((white_rim_px - dist) / 1.15 + 0.5, 0.0, 1.0)
    chamfer_mask = np.clip(1.0 - np.abs(dist - (flange_px - 1.5 * scale)) / (1.8 * scale), 0.0, 1.0)

    # --- Sleek luminous translucent 3D oval/pill acrylic baseplate (NEVER opaque concrete grey!) ---
    base_h = max(34, int(round(58 * scale)))
    base_w = min(s * 0.68, max(s * 0.42, fw * 1.04))
    bevel_h = max(5, int(round(7.5 * scale)))
    cx = s * 0.5
    base_top_y = int(round(slot_y - base_h * 0.40))
    base_bot_y = int(round(min(s * 0.965, base_top_y + base_h)))
    bx0, bx1 = cx - base_w * 0.5, cx + base_w * 0.5

    # Soft tinted drop shadow underneath baseplate (light pastel-tinted shadow, not dark muddy grey)
    base_mask_im = Image.new("L", (s, s), 0)
    ImageDraw.Draw(base_mask_im).ellipse((bx0, base_top_y, bx1, base_bot_y), fill=255)
    base_mask_f = np.array(base_mask_im, dtype=np.float32) / 255.0

    out = np.zeros((s, s, 4), dtype=np.float32)
    out = _alpha_over(
        out,
        _make_shadow_layer(base_mask_f, dx=0, dy=int(round(9 * scale)), blur_px=16 * scale, opacity=0.20),
    )
    out = _alpha_over(
        out,
        _make_shadow_layer(
            acrylic_mask,
            dx=int(round(6 * scale)),
            dy=int(round(10 * scale)),
            blur_px=16 * scale,
            opacity=0.16,
        ),
    )

    # Lower 3D clear-acrylic refractive rim (shifted down by bevel_h, vivid bright pastel refraction!)
    rim_im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    rim_draw = ImageDraw.Draw(rim_im, "RGBA")
    refract_col = mix_rgb(primary, (255, 255, 255), 0.18)
    rim_draw.ellipse((bx0, base_top_y + bevel_h, bx1, base_bot_y + bevel_h), fill=(refract_col[0], refract_col[1], refract_col[2], 195))
    out = _alpha_over(out, _rgba_u8_to_f(rim_im))

    # Top frosted-glass translucent acrylic plate surface
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    by_t = np.clip((yy - base_top_y) / max(1.0, base_bot_y - base_top_y), 0.0, 1.0)
    p_f = np.array(primary, dtype=np.float32) / 255.0
    s_f = np.array(secondary, dtype=np.float32) / 255.0
    white_f = np.array([1.0, 1.0, 1.0], dtype=np.float32)
    cool_acr = np.array([225.0, 240.0, 252.0], dtype=np.float32) / 255.0
    # Bright pearlescent frosted glass surface (high-key, luminous, transparent feel)
    base_rgb = white_f * (0.68 - 0.14 * by_t[..., None]) + s_f * (0.24 + 0.08 * by_t[..., None]) + p_f * (0.08 + 0.06 * by_t[..., None])
    # Subtle 45-deg specular sheen across top of oval base
    sheen_u = ((xx - bx0) / max(1.0, base_w) + (yy - base_top_y) / max(1.0, base_h)) * 0.5
    sheen_band = np.exp(-((sheen_u - 0.42) / 0.10) ** 2)[..., None]
    base_rgb = np.clip(base_rgb + white_f * 0.25 * sheen_band, 0.0, 1.0)
    base_a = base_mask_f * (0.66 + 0.16 * (1.0 - by_t))
    out = _alpha_over(out, np.concatenate([base_rgb, base_a[..., None]], axis=-1))

    # Crisp pure-white inner glass highlight rim + subtle acrylic insertion slot
    bev_im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    bev_draw = ImageDraw.Draw(bev_im, "RGBA")
    bev_draw.ellipse((bx0, base_top_y, bx1, base_bot_y), outline=(255, 255, 255, 235), width=max(2, int(round(2.6 * scale))))
    bev_draw.ellipse(
        (bx0 + 6 * scale, base_top_y + 4 * scale, bx1 - 6 * scale, base_bot_y - 4 * scale),
        outline=(refract_col[0], refract_col[1], refract_col[2], 120),
        width=max(1, int(round(1.4 * scale))),
    )
    slot_half = min(base_w * 0.30, fw * 0.30)
    bev_draw.rounded_rectangle(
        (cx - slot_half, slot_y - 2.5 * scale, cx + slot_half, slot_y + 3.5 * scale),
        radius=max(2, int(round(2.5 * scale))),
        fill=(refract_col[0], refract_col[1], refract_col[2], 115),
        outline=(255, 255, 255, 215),
        width=max(1, int(round(1.5 * scale))),
    )
    out = _alpha_over(out, _rgba_u8_to_f(bev_im))

    # Standee 3D acrylic thickness edge (+3px, +4px)
    thick_dx = max(2, int(round(3.5 * scale)))
    thick_dy = max(2, int(round(4.5 * scale)))
    thick_m = np.zeros_like(acrylic_mask)
    thick_m[thick_dy:, thick_dx:] = acrylic_mask[:-thick_dy, :-thick_dx]
    edge_col = np.array(mix_rgb(accent, (150, 182, 212), 0.5), dtype=np.float32) / 255.0
    thick_layer = np.concatenate(
        [np.broadcast_to(edge_col, (s, s, 3)).copy(), (thick_m * 0.44)[..., None]], axis=-1
    )
    out = _alpha_over(out, thick_layer)

    # Translucent cool acrylic flange body rgba(225,240,252,0.34)
    flange_layer = np.concatenate(
        [np.broadcast_to(cool_acr, (s, s, 3)).copy(), (acrylic_mask * 0.34)[..., None]], axis=-1
    )
    out = _alpha_over(out, flange_layer)

    # Crisp outer acrylic bevel highlight
    chamfer_layer = np.concatenate(
        [np.ones((s, s, 3), dtype=np.float32), (chamfer_mask * 0.78)[..., None]], axis=-1
    )
    out = _alpha_over(out, chamfer_layer)

    # Pure-white inner die-cut backing rim
    white_layer = np.concatenate(
        [np.ones((s, s, 3), dtype=np.float32), white_rim_mask[..., None]], axis=-1
    )
    out = _alpha_over(out, white_layer)

    # Crisp subject artwork
    out = _alpha_over(out, art_f)

    # 45-degree translucent white specular glass glare band across standee
    out = _alpha_over(out, _diagonal_glare_layer(s, acrylic_mask, strength=0.38))

    return _rgba_f_to_pil(out)


def _render_star_badge(
    art: Image.Image,
    size: int,
    primary: tuple[int, int, int],
    secondary: tuple[int, int, int],
    accent: tuple[int, int, int],
    pattern: str,
) -> Image.Image:
    s = size
    scale = s / 960.0
    sdf = _rounded_star_sdf(s, outer_r=s * 0.445, inner_r=s * 0.245, round_px=26.0 * scale)

    outer_m = np.clip(sdf / 1.35 + 0.5, 0.0, 1.0)
    ring1_m = np.clip((sdf - 20.0 * scale) / 1.25 + 0.5, 0.0, 1.0)
    sep_m = np.clip((sdf - 30.0 * scale) / 1.25 + 0.5, 0.0, 1.0)
    ring2_m = np.clip((sdf - 35.0 * scale) / 1.25 + 0.5, 0.0, 1.0)
    inner_m = np.clip((sdf - 44.0 * scale) / 1.25 + 0.5, 0.0, 1.0)

    out = _make_shadow_layer(
        outer_m, dx=int(round(8 * scale)), dy=int(round(14 * scale)), blur_px=24 * scale, opacity=0.36
    )

    # Thick pure-white die-cut outer border
    out = _alpha_over(
        out, np.concatenate([np.ones((s, s, 3), dtype=np.float32), outer_m[..., None]], axis=-1)
    )
    # Concentric double-border: primary -> crisp white hairline -> secondary
    p_f = np.array(primary, dtype=np.float32) / 255.0
    s_f = np.array(secondary, dtype=np.float32) / 255.0
    out = _alpha_over(
        out,
        np.concatenate([np.broadcast_to(p_f, (s, s, 3)).copy(), ring1_m[..., None]], axis=-1),
    )
    out = _alpha_over(
        out,
        np.concatenate([np.ones((s, s, 3), dtype=np.float32), sep_m[..., None]], axis=-1),
    )
    out = _alpha_over(
        out,
        np.concatenate([np.broadcast_to(s_f, (s, s, 3)).copy(), ring2_m[..., None]], axis=-1),
    )

    # Patterned backing inside inner star
    backing = _make_merch_backing(s, primary, secondary, accent, pattern)
    out = _alpha_over(out, np.concatenate([backing, inner_m[..., None]], axis=-1))

    # Fit subject artwork preserving top/face inside upper-center star belly
    fitted = _fit_rgba_box(art, int(s * 0.56), int(s * 0.56))
    fw, fh = fitted.size
    ax = (s - fw) // 2
    ay = int(round(s * 0.245 + max(0.0, (s * 0.52 - fh) * 0.35)))
    art_c = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    art_c.paste(fitted, (ax, ay), fitted)
    art_f = _rgba_u8_to_f(art_c)
    art_f[..., 3] *= inner_m
    out = _alpha_over(out, art_f)

    # Domed rim bevel shading + 45-degree glossy dome specular sweep
    rim_shade = np.clip((18.0 * scale - sdf) / (18.0 * scale), 0.0, 1.0) * outer_m
    shade_layer = np.concatenate(
        [np.zeros((s, s, 3), dtype=np.float32), (rim_shade * 0.14)[..., None]], axis=-1
    )
    out = _alpha_over(out, shade_layer)
    out = _alpha_over(out, _diagonal_glare_layer(s, ring1_m, strength=0.40))

    return _rgba_f_to_pil(out)


def _render_round_badge(
    art: Image.Image,
    size: int,
    primary: tuple[int, int, int],
    secondary: tuple[int, int, int],
    accent: tuple[int, int, int],
    pattern: str,
) -> Image.Image:
    s = size
    scale = s / 960.0
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    cx, cy = s * 0.5, s * 0.5
    r_dist = np.hypot(xx - cx, yy - cy)
    R = s * 0.415

    outer_m = np.clip((R - r_dist) / 1.3 + 0.5, 0.0, 1.0)
    border_m = np.clip((R - 14.0 * scale - r_dist) / 1.2 + 0.5, 0.0, 1.0)
    sec_m = np.clip((R - 24.0 * scale - r_dist) / 1.2 + 0.5, 0.0, 1.0)
    inner_m = np.clip((R - 30.0 * scale - r_dist) / 1.2 + 0.5, 0.0, 1.0)

    out = _make_shadow_layer(
        outer_m, dx=int(round(9 * scale)), dy=int(round(15 * scale)), blur_px=24 * scale, opacity=0.38
    )
    # White outer rim + colored border rings
    out = _alpha_over(
        out, np.concatenate([np.ones((s, s, 3), dtype=np.float32), outer_m[..., None]], axis=-1)
    )
    p_f = np.array(primary, dtype=np.float32) / 255.0
    s_f = np.array(secondary, dtype=np.float32) / 255.0
    out = _alpha_over(
        out, np.concatenate([np.broadcast_to(p_f, (s, s, 3)).copy(), border_m[..., None]], axis=-1)
    )
    out = _alpha_over(
        out, np.concatenate([np.broadcast_to(s_f, (s, s, 3)).copy(), sec_m[..., None]], axis=-1)
    )

    backing = _make_merch_backing(s, primary, secondary, accent, pattern)
    out = _alpha_over(out, np.concatenate([backing, inner_m[..., None]], axis=-1))

    # Centered subject artwork cleanly clipped to inner circle
    fitted = _fit_rgba_box(art, int(s * 0.68), int(s * 0.68))
    fw, fh = fitted.size
    ax = (s - fw) // 2
    ay = int(round(cy - fh * 0.46))
    art_c = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    art_c.paste(fitted, (ax, ay), fitted)
    art_f = _rgba_u8_to_f(art_c)
    art_f[..., 3] *= inner_m
    out = _alpha_over(out, art_f)

    # Spherical dome metallic edge bevel & top-left crescent catchlight
    rn = np.clip(r_dist / R, 0.0, 1.0)
    edge_darken = np.power(np.clip((rn - 0.72) / 0.28, 0.0, 1.0), 1.8) * 0.28 * outer_m
    out = _alpha_over(
        out, np.concatenate([np.zeros((s, s, 3), dtype=np.float32), edge_darken[..., None]], axis=-1)
    )
    # Top-left soft curved glossy highlight
    hl_dist = np.hypot((xx - (cx - R * 0.28)) / (R * 0.56), (yy - (cy - R * 0.34)) / (R * 0.42))
    crescent = np.clip(1.0 - hl_dist, 0.0, 1.0) ** 2 * 0.26 * outer_m
    out = _alpha_over(
        out, np.concatenate([np.ones((s, s, 3), dtype=np.float32), crescent[..., None]], axis=-1)
    )
    # 45-degree metallic/glossy dome sheen
    out = _alpha_over(out, _diagonal_glare_layer(s, outer_m, strength=0.42))

    return _rgba_f_to_pil(out)


def _render_scallop_tile(
    art: Image.Image,
    size: int,
    primary: tuple[int, int, int],
    secondary: tuple[int, int, int],
    accent: tuple[int, int, int],
    pattern: str,
) -> Image.Image:
    s = size
    scale = s / 960.0
    sdf = _scallop_tile_sdf(s)

    outer_m = np.clip(sdf / 1.3 + 0.5, 0.0, 1.0)
    inner_m = np.clip((sdf - 22.0 * scale) / 1.2 + 0.5, 0.0, 1.0)

    out = _make_shadow_layer(
        outer_m, dx=int(round(7 * scale)), dy=int(round(13 * scale)), blur_px=22 * scale, opacity=0.34
    )
    # Thick pure-white die-cut border
    out = _alpha_over(
        out, np.concatenate([np.ones((s, s, 3), dtype=np.float32), outer_m[..., None]], axis=-1)
    )
    # Patterned backing
    backing = _make_merch_backing(s, primary, secondary, accent, pattern)
    out = _alpha_over(out, np.concatenate([backing, inner_m[..., None]], axis=-1))

    # Crisp dashed inner stitch line following inner rounded rectangle
    stitch_im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(stitch_im, "RGBA")
    pad = int(round(s * 0.205))
    dash_len = max(8, int(round(14 * scale)))
    gap_len = max(6, int(round(10 * scale)))
    sw = max(2, int(round(3.5 * scale)))
    st_col = (primary[0], primary[1], primary[2], 220)
    # Draw crisp dashed rectangle perimeter
    for x in range(pad, s - pad, dash_len + gap_len):
        x2 = min(s - pad, x + dash_len)
        draw.line((x, pad, x2, pad), fill=st_col, width=sw)
        draw.line((x, s - pad, x2, s - pad), fill=st_col, width=sw)
    for y in range(pad, s - pad, dash_len + gap_len):
        y2 = min(s - pad, y + dash_len)
        draw.line((pad, y, pad, y2), fill=st_col, width=sw)
        draw.line((s - pad, y, s - pad, y2), fill=st_col, width=sw)
    out = _alpha_over(out, _rgba_u8_to_f(stitch_im))

    # Centered artwork with subtle crisp white inner sticker halo
    fitted = _fit_rgba_box(art, int(s * 0.54), int(s * 0.54))
    fw, fh = fitted.size
    ax = (s - fw) // 2
    ay = (s - fh) // 2
    art_c = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    art_c.paste(fitted, (ax, ay), fitted)
    art_f = _rgba_u8_to_f(art_c)
    out = _alpha_over(
        out,
        _make_shadow_layer(
            art_f[..., 3], dx=int(round(3 * scale)), dy=int(round(6 * scale)), blur_px=8 * scale, opacity=0.22
        ),
    )
    out = _alpha_over(out, art_f)

    # Glossy diagonal laminate highlight
    out = _alpha_over(out, _diagonal_glare_layer(s, outer_m, strength=0.32))

    return _rgba_f_to_pil(out)


def _render_acrylic_charm(
    art: Image.Image,
    size: int,
    primary: tuple[int, int, int],
    secondary: tuple[int, int, int],
    accent: tuple[int, int, int],
    pattern: str,
) -> Image.Image:
    s = size
    scale = s / 960.0
    fitted = _fit_rgba_box(art, int(s * 0.64), int(s * 0.64))
    fw, fh = fitted.size
    ax = (s - fw) // 2
    ay = int(round(s * 0.255 + max(0.0, (s * 0.66 - fh) * 0.42)))

    art_c = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    art_c.paste(fitted, (ax, ay), fitted)
    art_f = _rgba_u8_to_f(art_c)

    # Find top-center of artwork for punch-hole eyelet lug
    ys, xs = np.nonzero(art_f[..., 3] > 0.1)
    top_y = int(ys.min())
    top_band_xs = xs[ys <= top_y + max(8, int(24 * scale))]
    lug_cx = int(round(float(np.median(top_band_xs)))) if top_band_xs.size else s // 2
    lug_cy = max(int(round(s * 0.195)), top_y - int(round(12 * scale)))

    fg = (art_f[..., 3] > 0.08).astype(np.uint8)
    # Union eyelet lug tab onto fg mask so acrylic flange wraps around it smoothly
    lug_im = Image.fromarray(fg * 255, mode="L")
    lug_draw = ImageDraw.Draw(lug_im)
    lug_r = int(round(28 * scale))
    lug_draw.ellipse((lug_cx - lug_r, lug_cy - lug_r, lug_cx + lug_r, lug_cy + lug_r), fill=255)
    # Bridge neck from lug down into subject top
    lug_draw.rectangle(
        (lug_cx - int(round(18 * scale)), lug_cy, lug_cx + int(round(18 * scale)), top_y + int(round(18 * scale))),
        fill=255,
    )
    fg_union = (np.array(lug_im, dtype=np.uint8) > 127).astype(np.uint8)

    k_close = max(5, int(round(12 * scale)) | 1)
    fg_closed = cv2.morphologyEx(
        fg_union, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_close, k_close))
    )
    dist = cv2.distanceTransform(1 - fg_closed, cv2.DIST_L2, 5)

    flange_px = max(8.0, 22.0 * scale)
    rim_px = max(4.0, 9.0 * scale)

    # Punch circular eyelet hole through acrylic lug
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    hole_dist = np.hypot(xx - lug_cx, yy - lug_cy)
    hole_r = max(6.0, 15.0 * scale)
    not_hole = np.clip((hole_dist - hole_r) / 1.2 + 0.5, 0.0, 1.0)

    acrylic_mask = np.clip((flange_px - dist) / 1.3 + 0.5, 0.0, 1.0) * not_hole
    backing_mask = np.clip((flange_px - 5.0 * scale - dist) / 1.2 + 0.5, 0.0, 1.0) * not_hole
    art_dist = cv2.distanceTransform(1 - fg, cv2.DIST_L2, 5)
    white_rim_mask = np.clip((rim_px - art_dist) / 1.2 + 0.5, 0.0, 1.0) * not_hole

    # Hardware: metallic star lobster-clasp + iridescent jump-ring at top
    hw_im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    hw_draw = ImageDraw.Draw(hw_im, "RGBA")
    metal_hi = mix_rgb(accent, (255, 252, 240), 0.58)
    metal_mid = mix_rgb(accent, (195, 198, 215), 0.45)
    metal_dark = mix_rgb(accent, (95, 102, 128), 0.62)

    # Star clasp centered above lug
    clasp_cy = max(int(round(s * 0.088)), lug_cy - int(round(92 * scale)))
    clasp_outer = 44.0 * scale
    clasp_inner = 21.0 * scale
    star_pts = []
    for i in range(10):
        ang = -math.pi * 0.5 + i * (math.pi / 5.0)
        r = clasp_outer if i % 2 == 0 else clasp_inner
        star_pts.append((lug_cx + math.cos(ang) * r, clasp_cy + math.sin(ang) * r))
    hw_draw.polygon(star_pts, fill=(metal_mid[0], metal_mid[1], metal_mid[2], 255))
    # Hollow star interior for clasp ring silhouette
    star_hole_pts = []
    for i in range(10):
        ang = -math.pi * 0.5 + i * (math.pi / 5.0)
        r = (clasp_outer - 11.0 * scale) if i % 2 == 0 else (clasp_inner - 6.0 * scale)
        star_hole_pts.append((lug_cx + math.cos(ang) * max(4.0, r), clasp_cy + math.sin(ang) * max(4.0, r)))
    hw_draw.polygon(star_hole_pts, fill=(0, 0, 0, 0))
    hw_draw.line(star_pts + [star_pts[0]], fill=(metal_hi[0], metal_hi[1], metal_hi[2], 255), width=max(2, int(round(3 * scale))))

    # Jump-ring connecting star clasp down through eyelet hole
    jr_top = clasp_cy + int(round(clasp_inner * 0.72))
    jr_bot = lug_cy + int(round(hole_r * 0.35))
    jr_w = max(7, int(round(13 * scale)))
    hw_draw.ellipse(
        (lug_cx - jr_w, jr_top, lug_cx + jr_w, jr_bot),
        outline=(metal_dark[0], metal_dark[1], metal_dark[2], 255),
        width=max(4, int(round(8 * scale))),
    )
    hw_draw.ellipse(
        (lug_cx - jr_w + 1, jr_top + 1, lug_cx + jr_w - 1, jr_bot - 1),
        outline=(metal_hi[0], metal_hi[1], metal_hi[2], 235),
        width=max(2, int(round(3.5 * scale))),
    )
    hw_f = _rgba_u8_to_f(hw_im)

    # Composite layers
    union_shadow = np.maximum(acrylic_mask, hw_f[..., 3])
    out = _make_shadow_layer(
        union_shadow,
        dx=int(round(8 * scale)),
        dy=int(round(14 * scale)),
        blur_px=20 * scale,
        opacity=0.35,
    )
    # 3D acrylic depth edge
    tdx, tdy = max(2, int(round(4 * scale))), max(3, int(round(5 * scale)))
    thick_m = np.zeros_like(acrylic_mask)
    thick_m[tdy:, tdx:] = acrylic_mask[:-tdy, :-tdx]
    edge_col = np.array(mix_rgb(primary, (110, 128, 165), 0.55), dtype=np.float32) / 255.0
    out = _alpha_over(
        out, np.concatenate([np.broadcast_to(edge_col, (s, s, 3)).copy(), (thick_m * 0.55)[..., None]], axis=-1)
    )

    # Outer clear acrylic body
    cool_acr = np.array([228.0, 240.0, 252.0], dtype=np.float32) / 255.0
    out = _alpha_over(
        out, np.concatenate([np.broadcast_to(cool_acr, (s, s, 3)).copy(), (acrylic_mask * 0.42)[..., None]], axis=-1)
    )

    # Glitter-flecked dark/tinted backing inside charm
    dark_p = mix_rgb(primary, (26, 22, 42), 0.52)
    glitter_bg = _make_merch_backing(
        s, dark_p, mix_rgb(secondary, dark_p, 0.45), accent, "glitter" if pattern == "glitter" else pattern
    )
    # Always add fine iridescent glitter flecks for tactile charm shimmer
    glitter_extra = _make_merch_backing(s, dark_p, secondary, accent, "glitter", seed=29)
    charm_bg = np.clip(glitter_bg * 0.55 + glitter_extra * 0.45, 0.0, 1.0)
    out = _alpha_over(out, np.concatenate([charm_bg, (backing_mask * 0.88)[..., None]], axis=-1))

    # Crisp white inner die-cut rim around subject
    out = _alpha_over(
        out, np.concatenate([np.ones((s, s, 3), dtype=np.float32), white_rim_mask[..., None]], axis=-1)
    )

    # Subject artwork
    out = _alpha_over(out, art_f)

    # 45-degree specular glass sheen
    out = _alpha_over(out, _diagonal_glare_layer(s, acrylic_mask, strength=0.42))

    # Eyelet ring highlight + metallic clasp/jump-ring on top
    hole_rim = np.clip(1.0 - np.abs(hole_dist - hole_r) / (2.0 * scale), 0.0, 1.0) * 0.82
    out = _alpha_over(
        out, np.concatenate([np.ones((s, s, 3), dtype=np.float32), hole_rim[..., None]], axis=-1)
    )
    out = _alpha_over(out, hw_f)

    return _rgba_f_to_pil(out)


def render_merch(
    *,
    kind: str = "acrylic_standee",
    inp: str,
    primary: str = "#FF6F95",
    secondary: str = "#FFD6E1",
    accent: str = "#9ED8F5",
    pattern: str = "gingham",
    size: int = 960,
    out: str,
) -> dict:
    """Render physical collectible merch mockup PNG from any transparent artwork PNG."""
    _validate_positive_dim("size", size, min_val=64.0)
    valid_kinds = {"acrylic_standee", "star_badge", "round_badge", "scallop_tile", "acrylic_charm"}
    if kind not in valid_kinds:
        raise ValueError(f"Unknown merch --kind {kind!r}; expected one of {sorted(valid_kinds)}")
    if pattern not in {"gingham", "stripe", "glitter", "solid"}:
        raise ValueError(f"Unknown merch --pattern {pattern!r}")

    p_rgb = parse_hex(primary)[:3]
    s_rgb = parse_hex(secondary)[:3]
    a_rgb = parse_hex(accent)[:3]
    art = _load_trimmed_rgba(inp)

    if kind == "acrylic_standee":
        result_im = _render_acrylic_standee(art, size, p_rgb, s_rgb, a_rgb)
    elif kind == "star_badge":
        result_im = _render_star_badge(art, size, p_rgb, s_rgb, a_rgb, pattern)
    elif kind == "round_badge":
        result_im = _render_round_badge(art, size, p_rgb, s_rgb, a_rgb, pattern)
    elif kind == "scallop_tile":
        result_im = _render_scallop_tile(art, size, p_rgb, s_rgb, a_rgb, pattern)
    else:
        result_im = _render_acrylic_charm(art, size, p_rgb, s_rgb, a_rgb, pattern)

    abs_out = _ensure_parent_dir(out)
    result_im.save(abs_out, format="PNG")

    return {
        "ok": True,
        "subcommand": "merch",
        "kind": kind,
        "out": abs_out,
        "width": size,
        "height": size,
        "pattern": pattern,
        "input_trimmed_size": list(art.size),
    }


# ---------------------------------------------------------------------------
# Subcommand 4: card — Parameterized SVG collectible UI/print card containers
# ---------------------------------------------------------------------------

def render_card(
    *,
    kind: str = "social_card",
    width: int = 460,
    height: int = 540,
    primary: str = "#FF7FA5",
    secondary: str = "#69E6FF",
    accent: str = "#FFE680",
    ink: str = "#4B3F8A",
    title: str = "COLLECTION",
    tag: str = "LIMITED",
    subtitle: str = "2026 EDITION",
    image: str = "",
    shadow_color: str = "#4B3F8A",
    out: str,
) -> dict:
    """Render parameterized collectible UI/print card container SVG."""
    _validate_positive_dim("width", width, min_val=120.0)
    _validate_positive_dim("height", height, min_val=100.0)
    if kind not in {"social_card", "laser_ticket", "cd_jewel"}:
        raise ValueError(f"Unknown card --kind {kind!r}")

    p = normalize_hex(primary)
    s = normalize_hex(secondary)
    a = normalize_hex(accent)
    ink_h = normalize_hex(ink)
    sh = normalize_hex(shadow_color)

    data_uri = None
    if image and image.strip():
        data_uri, _, _ = _embed_image_data_uri(image.strip())

    w, h = float(width), float(height)
    defs: list[str] = []
    body: list[str] = []

    if kind == "social_card":
        sx, sy = 8.0, 8.0
        cw, ch = w - sx - 6.0, h - sy - 6.0
        ox, oy = 3.0, 3.0
        rx = min(20.0, min(cw, ch) * 0.045)
        head_h = max(46.0, ch * 0.115)
        foot_h = max(78.0, ch * 0.19)
        pad = max(12.0, cw * 0.04)

        defs.append(
            f'<linearGradient id="hdrGrad" x1="0%" y1="0%" x2="100%" y2="0%">'
            f'<stop offset="0%" stop-color="{p}"/>'
            f'<stop offset="100%" stop-color="{lighten_hex(p, 0.22)}"/>'
            f"</linearGradient>"
        )
        defs.append(
            f'<clipPath id="cardClip"><rect x="{ox:.2f}" y="{oy:.2f}" '
            f'width="{cw:.2f}" height="{ch:.2f}" rx="{rx:.2f}"/></clipPath>'
        )

        # Crisp chromatic offset shadow
        body.append(
            f'<rect x="{ox + sx:.2f}" y="{oy + sy:.2f}" width="{cw:.2f}" height="{ch:.2f}" '
            f'rx="{rx:.2f}" fill="{sh}" opacity="0.88"/>'
        )
        # Card base
        body.append(
            f'<rect x="{ox:.2f}" y="{oy:.2f}" width="{cw:.2f}" height="{ch:.2f}" '
            f'rx="{rx:.2f}" fill="#FFFFFF" stroke="{ink_h}" stroke-width="2.5"/>'
        )
        # Colored top header bar clipped to top rounded corners
        body.append(
            f'<g clip-path="url(#cardClip)">'
            f'<rect x="{ox:.2f}" y="{oy:.2f}" width="{cw:.2f}" height="{head_h:.2f}" fill="url(#hdrGrad)"/>'
            f'<line x1="{ox:.2f}" y1="{oy + head_h:.2f}" x2="{ox + cw:.2f}" y2="{oy + head_h:.2f}" '
            f'stroke="{ink_h}" stroke-width="2"/>'
            f"</g>"
        )

        # Avatar dot + handle + tag/dots in header
        av_r = head_h * 0.28
        av_cx = ox + pad + av_r
        av_cy = oy + head_h * 0.5
        body.append(
            f'<circle cx="{av_cx:.2f}" cy="{av_cy:.2f}" r="{av_r:.2f}" '
            f'fill="{a}" stroke="#FFFFFF" stroke-width="2.2"/>'
        )
        body.append(
            f'<path d="{_sparkle_4pt_path(av_cx, av_cy, av_r * 0.56)}" fill="{ink_h}"/>'
        )
        hdr_fs = max(12.0, min(18.0, head_h * 0.30))
        body.append(
            f'<text x="{av_cx + av_r + 10:.2f}" y="{av_cy + hdr_fs * 0.35:.2f}" '
            f'font-family="{FONT_STACK}" font-size="{hdr_fs:.1f}" font-weight="800" '
            f'letter-spacing="1.1" fill="#FFFFFF">{xml_escape(title)}</text>'
        )
        # Right 3 UI dots
        dot_r = max(2.2, head_h * 0.055)
        for i in range(3):
            dx = ox + cw - pad - i * (dot_r * 3.4)
            body.append(f'<circle cx="{dx:.2f}" cy="{av_cy:.2f}" r="{dot_r:.2f}" fill="#FFFFFF" opacity="0.92"/>')

        # Rounded art window
        ax = ox + pad
        ay = oy + head_h + pad
        aw = cw - 2.0 * pad
        ah = max(48.0, ch - head_h - foot_h - 1.6 * pad)
        arx = min(12.0, min(aw, ah) * 0.04)
        defs.append(
            f'<clipPath id="artClip"><rect x="{ax:.2f}" y="{ay:.2f}" '
            f'width="{aw:.2f}" height="{ah:.2f}" rx="{arx:.2f}"/></clipPath>'
        )
        defs.append(
            f'<linearGradient id="slotBg" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0%" stop-color="{lighten_hex(p, 0.78)}"/>'
            f'<stop offset="50%" stop-color="#FFFFFF"/>'
            f'<stop offset="100%" stop-color="{lighten_hex(s, 0.72)}"/>'
            f"</linearGradient>"
        )
        body.append(
            f'<rect x="{ax:.2f}" y="{ay:.2f}" width="{aw:.2f}" height="{ah:.2f}" '
            f'rx="{arx:.2f}" fill="url(#slotBg)"/>'
        )
        if data_uri:
            body.append(
                f'<image href="{data_uri}" x="{ax:.2f}" y="{ay:.2f}" '
                f'width="{aw:.2f}" height="{ah:.2f}" preserveAspectRatio="xMidYMid slice" '
                f'clip-path="url(#artClip)"/>'
            )
        else:
            # Subtle geometric placeholder grid + center sparkle motif
            body.append('<g clip-path="url(#artClip)" opacity="0.55">')
            step = max(20.0, aw / 12.0)
            gx = ax + step
            while gx < ax + aw:
                body.append(f'<line x1="{gx:.1f}" y1="{ay:.1f}" x2="{gx:.1f}" y2="{ay + ah:.1f}" stroke="{p}" stroke-width="0.9" opacity="0.35"/>')
                gx += step
            gy = ay + step
            while gy < ay + ah:
                body.append(f'<line x1="{ax:.1f}" y1="{gy:.1f}" x2="{ax + aw:.1f}" y2="{gy:.1f}" stroke="{s}" stroke-width="0.9" opacity="0.35"/>')
                gy += step
            body.append(
                f'<path d="{_sparkle_4pt_path(ax + aw * 0.5, ay + ah * 0.5, min(aw, ah) * 0.14)}" '
                f'fill="{p}" opacity="0.72"/>'
            )
            body.append(
                f'<path d="{_sparkle_4pt_path(ax + aw * 0.66, ay + ah * 0.36, min(aw, ah) * 0.06)}" '
                f'fill="{s}" opacity="0.82"/>'
            )
            body.append("</g>")
        body.append(
            f'<rect x="{ax:.2f}" y="{ay:.2f}" width="{aw:.2f}" height="{ah:.2f}" '
            f'rx="{arx:.2f}" fill="none" stroke="{ink_h}" stroke-width="2"/>'
        )

        # Social action bar (active red heart, comment bubble, share plane, bookmark)
        act_y = ay + ah + max(20.0, foot_h * 0.28)
        icon_s = max(14.0, min(22.0, foot_h * 0.22))
        hx = ax + icon_s * 0.65
        body.append(f'<path d="{_heart_path(hx, act_y, icon_s * 1.05)}" fill="#FF3B5C" stroke="#C81E42" stroke-width="1.3"/>')
        body.append(f'<circle cx="{hx - icon_s * 0.24:.2f}" cy="{act_y - icon_s * 0.22:.2f}" r="{icon_s * 0.11:.2f}" fill="#FFFFFF" opacity="0.78"/>')

        # Comment speech bubble
        cx_ic = hx + icon_s * 2.0
        body.append(
            f'<path d="M {cx_ic - icon_s * 0.55:.2f},{act_y - icon_s * 0.35:.2f} '
            f'A {icon_s * 0.56:.2f},{icon_s * 0.48:.2f} 0 1,1 {cx_ic - icon_s * 0.15:.2f},{act_y + icon_s * 0.45:.2f} '
            f'L {cx_ic - icon_s * 0.58:.2f},{act_y + icon_s * 0.56:.2f} '
            f'L {cx_ic - icon_s * 0.44:.2f},{act_y + icon_s * 0.22:.2f} Z" '
            f'fill="none" stroke="{ink_h}" stroke-width="2.1" stroke-linejoin="round"/>'
        )

        # Share paper plane
        sx_ic = cx_ic + icon_s * 2.0
        body.append(
            f'<polygon points="{sx_ic - icon_s * 0.55:.2f},{act_y - icon_s * 0.35:.2f} '
            f'{sx_ic + icon_s * 0.60:.2f},{act_y - icon_s * 0.45:.2f} '
            f'{sx_ic + icon_s * 0.10:.2f},{act_y + icon_s * 0.55:.2f} '
            f'{sx_ic - icon_s * 0.08:.2f},{act_y + icon_s * 0.04:.2f}" '
            f'fill="none" stroke="{ink_h}" stroke-width="2.1" stroke-linejoin="round"/>'
        )

        # Bookmark ribbon on right
        bx_ic = ax + aw - icon_s * 0.55
        body.append(
            f'<polygon points="{bx_ic - icon_s * 0.42:.2f},{act_y - icon_s * 0.48:.2f} '
            f'{bx_ic + icon_s * 0.42:.2f},{act_y - icon_s * 0.48:.2f} '
            f'{bx_ic + icon_s * 0.42:.2f},{act_y + icon_s * 0.52:.2f} '
            f'{bx_ic:.2f},{act_y + icon_s * 0.20:.2f} '
            f'{bx_ic - icon_s * 0.42:.2f},{act_y + icon_s * 0.52:.2f}" '
            f'fill="{a}" stroke="{ink_h}" stroke-width="2" stroke-linejoin="round"/>'
        )

        # Tag pill + subtitle caption
        cap_y = act_y + max(24.0, foot_h * 0.38)
        sub_fs = max(11.5, min(15.5, cw * 0.032))
        if tag.strip():
            tag_txt = tag.strip()
            pill_w = max(56.0, len(tag_txt) * sub_fs * 0.72 + 18.0)
            pill_h = sub_fs * 1.55
            body.append(
                f'<rect x="{ax:.2f}" y="{cap_y - pill_h * 0.72:.2f}" width="{pill_w:.2f}" height="{pill_h:.2f}" '
                f'rx="{pill_h * 0.5:.2f}" fill="{lighten_hex(s, 0.55)}" stroke="{ink_h}" stroke-width="1.5"/>'
            )
            body.append(
                f'<text x="{ax + pill_w * 0.5:.2f}" y="{cap_y + sub_fs * 0.28:.2f}" '
                f'font-family="{FONT_STACK}" font-size="{sub_fs * 0.84:.1f}" font-weight="800" '
                f'letter-spacing="1.2" fill="{ink_h}" text-anchor="middle">{xml_escape(tag_txt)}</text>'
            )
            sub_x = ax + pill_w + 10.0
        else:
            sub_x = ax
        body.append(
            f'<text x="{sub_x:.2f}" y="{cap_y + sub_fs * 0.30:.2f}" '
            f'font-family="{FONT_STACK}" font-size="{sub_fs:.1f}" font-weight="600" '
            f'fill="{ink_h}" opacity="0.90">{xml_escape(subtitle)}</text>'
        )

    elif kind == "laser_ticket":
        sx, sy = 6.0, 6.0
        ox, oy = 3.0, 3.0
        tw, th = w - sx - 6.0, h - sy - 6.0
        notch_r = max(12.0, min(24.0, th * 0.10))
        mid_y = oy + th * 0.5
        stub_x = ox + tw * 0.76

        # Ticket silhouette with left & right semicircular tear notches
        def _ticket_path(dx: float = 0.0, dy: float = 0.0) -> str:
            x0, y0 = ox + dx, oy + dy
            x1, y1 = x0 + tw, y0 + th
            ym = y0 + th * 0.5
            r = 12.0
            return (
                f"M {x0 + r:.2f},{y0:.2f} "
                f"L {x1 - r:.2f},{y0:.2f} Q {x1:.2f},{y0:.2f} {x1:.2f},{y0 + r:.2f} "
                f"L {x1:.2f},{ym - notch_r:.2f} "
                f"A {notch_r:.2f},{notch_r:.2f} 0 0,0 {x1:.2f},{ym + notch_r:.2f} "
                f"L {x1:.2f},{y1 - r:.2f} Q {x1:.2f},{y1:.2f} {x1 - r:.2f},{y1:.2f} "
                f"L {x0 + r:.2f},{y1:.2f} Q {x0:.2f},{y1:.2f} {x0:.2f},{y1 - r:.2f} "
                f"L {x0:.2f},{ym + notch_r:.2f} "
                f"A {notch_r:.2f},{notch_r:.2f} 0 0,0 {x0:.2f},{ym - notch_r:.2f} "
                f"L {x0:.2f},{y0 + r:.2f} Q {x0:.2f},{y0:.2f} {x0 + r:.2f},{y0:.2f} Z"
            )

        defs.append(
            f'<linearGradient id="ticketHolo" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0%" stop-color="{lighten_hex(p, 0.72)}"/>'
            f'<stop offset="48%" stop-color="#FFFFFF"/>'
            f'<stop offset="78%" stop-color="{lighten_hex(s, 0.65)}"/>'
            f'<stop offset="100%" stop-color="{lighten_hex(a, 0.55)}"/>'
            f"</linearGradient>"
        )
        defs.append(f'<clipPath id="ticketClip"><path d="{_ticket_path()}"/></clipPath>')

        # Chromatic hard offset shadow (+6px, +6px)
        body.append(f'<path d="{_ticket_path(sx, sy)}" fill="{sh}"/>')
        # Ticket body
        body.append(
            f'<path d="{_ticket_path()}" fill="url(#ticketHolo)" stroke="{ink_h}" stroke-width="2.5"/>'
        )

        # Geometric 2-column checker edge-anchor strip along left edge
        checker_cell = max(10.0, min(18.0, th / 14.0))
        strip_w = checker_cell * 2.0
        body.append('<g clip-path="url(#ticketClip)">')
        n_rows = int(math.ceil(th / checker_cell))
        for r_idx in range(n_rows):
            for c_idx in range(2):
                cx_box = ox + c_idx * checker_cell
                cy_box = oy + r_idx * checker_cell
                fill_c = p if (r_idx + c_idx) % 2 == 0 else "#FFFFFF"
                body.append(
                    f'<rect x="{cx_box:.2f}" y="{cy_box:.2f}" width="{checker_cell + 0.5:.2f}" '
                    f'height="{checker_cell + 0.5:.2f}" fill="{fill_c}"/>'
                )
        body.append(
            f'<line x1="{ox + strip_w:.2f}" y1="{oy:.2f}" x2="{ox + strip_w:.2f}" y2="{oy + th:.2f}" '
            f'stroke="{ink_h}" stroke-width="1.8"/>'
        )
        # Subtle laser foil diagonal shimmer stripes
        for k in range(3):
            lx = ox + tw * (0.28 + 0.22 * k)
            body.append(
                f'<polygon points="{lx:.1f},{oy:.1f} {lx + 26:.1f},{oy:.1f} '
                f'{lx - 48:.1f},{oy + th:.1f} {lx - 74:.1f},{oy + th:.1f}" '
                f'fill="#FFFFFF" opacity="0.34"/>'
            )
        body.append("</g>")

        # Left art/vignette slot
        pad = max(12.0, min(tw, th) * 0.055)
        art_x = ox + strip_w + pad
        art_y = oy + pad
        art_w = max(60.0, min(tw * 0.34, th - 2.0 * pad))
        art_h = th - 2.0 * pad
        defs.append(
            f'<clipPath id="ticketArtClip"><rect x="{art_x:.2f}" y="{art_y:.2f}" '
            f'width="{art_w:.2f}" height="{art_h:.2f}" rx="10"/></clipPath>'
        )
        body.append(
            f'<rect x="{art_x:.2f}" y="{art_y:.2f}" width="{art_w:.2f}" height="{art_h:.2f}" '
            f'rx="10" fill="{lighten_hex(s, 0.72)}" stroke="{ink_h}" stroke-width="2"/>'
        )
        if data_uri:
            body.append(
                f'<image href="{data_uri}" x="{art_x:.2f}" y="{art_y:.2f}" '
                f'width="{art_w:.2f}" height="{art_h:.2f}" preserveAspectRatio="xMidYMid slice" '
                f'clip-path="url(#ticketArtClip)"/>'
            )
        else:
            acx, acy = art_x + art_w * 0.5, art_y + art_h * 0.5
            body.append(
                f'<circle cx="{acx:.2f}" cy="{acy:.2f}" r="{min(art_w, art_h) * 0.34:.2f}" '
                f'fill="{p}" opacity="0.22"/>'
            )
            body.append(
                f'<path d="{_sparkle_4pt_path(acx, acy, min(art_w, art_h) * 0.24)}" fill="{p}"/>'
            )
            body.append(
                f'<path d="{_sparkle_4pt_path(acx + art_w * 0.24, acy - art_h * 0.22, min(art_w, art_h) * 0.09)}" fill="{a}"/>'
            )

        # Info panel between art slot and dashed perforation stub
        info_x = art_x + art_w + pad * 1.15
        info_w = max(80.0, stub_x - info_x - pad)
        info_cx = info_x + info_w * 0.5

        # Dotted micro-pill tag (• TAG •) — auto-fitted inside info_w
        tag_label = f"• {tag.strip()} •" if tag.strip() else "• PASS •"
        tag_fs = max(8.5, min(13.5, th * 0.046, (info_w * 0.86) / max(6.0, len(tag_label) * 0.72)))
        pill_w = min(info_w * 0.94, max(72.0, len(tag_label) * tag_fs * 0.68 + 18.0))
        pill_h = tag_fs * 1.85
        pill_y = oy + pad + 4.0
        body.append(
            f'<rect x="{info_x:.2f}" y="{pill_y:.2f}" width="{pill_w:.2f}" height="{pill_h:.2f}" '
            f'rx="{pill_h * 0.5:.2f}" fill="{a}" stroke="{ink_h}" stroke-width="1.6" stroke-dasharray="4 3"/>'
        )
        body.append(
            f'<text x="{info_x + pill_w * 0.5:.2f}" y="{pill_y + pill_h * 0.67:.2f}" '
            f'font-family="{FONT_STACK}" font-size="{tag_fs:.1f}" font-weight="800" '
            f'letter-spacing="1.1" fill="{ink_h}" text-anchor="middle">{xml_escape(tag_label)}</text>'
        )

        # Title + decorative rule + subtitle (strict width budget so text NEVER touches stub perforation!)
        title_fs = max(13.0, min(30.0, th * 0.125, (info_w * 0.88) / max(4.0, len(title) * 0.86)))
        ty = mid_y + title_fs * 0.12
        body.append(
            f'<text x="{info_x:.2f}" y="{ty:.2f}" '
            f'font-family="{FONT_STACK}" font-size="{title_fs:.1f}" font-weight="900" '
            f'letter-spacing="1.0" fill="{ink_h}">{xml_escape(title)}</text>'
        )
        rule_y = ty + max(12.0, th * 0.06)
        body.append(
            f'<line x1="{info_x:.2f}" y1="{rule_y:.2f}" x2="{info_x + info_w * 0.86:.2f}" y2="{rule_y:.2f}" '
            f'stroke="{p}" stroke-width="2.2" stroke-linecap="round"/>'
        )
        sub_fs = max(9.5, min(15.5, th * 0.056, (info_w * 0.90) / max(5.0, len(subtitle) * 0.72)))
        body.append(
            f'<text x="{info_x:.2f}" y="{rule_y + sub_fs * 1.45:.2f}" '
            f'font-family="{FONT_STACK}" font-size="{sub_fs:.1f}" font-weight="700" '
            f'letter-spacing="1.1" fill="{ink_h}" opacity="0.86">{xml_escape(subtitle)}</text>'
        )

        # Dashed perforation divider + right stub barcode ticks
        body.append(
            f'<line x1="{stub_x:.2f}" y1="{oy + 10:.2f}" x2="{stub_x:.2f}" y2="{oy + th - 10:.2f}" '
            f'stroke="{ink_h}" stroke-width="1.8" stroke-dasharray="6 5" opacity="0.65"/>'
        )
        stub_cx = stub_x + (ox + tw - notch_r - stub_x) * 0.5
        bc_w = max(24.0, (ox + tw - notch_r - stub_x) * 0.62)
        bc_x = stub_cx - bc_w * 0.5
        bc_y = oy + pad + 10.0
        bc_h = max(36.0, th - 2.0 * pad - 20.0)
        bar_weights = [3, 1.5, 4, 1.5, 2.5, 1.5, 3.5, 2, 1.5, 4, 2, 3]
        cur_by = bc_y
        idx_b = 0
        while cur_by + 5.0 < bc_y + bc_h:
            bh = bar_weights[idx_b % len(bar_weights)]
            body.append(
                f'<rect x="{bc_x:.2f}" y="{cur_by:.2f}" width="{bc_w:.2f}" height="{bh:.2f}" '
                f'rx="1" fill="{ink_h}" opacity="0.78"/>'
            )
            cur_by += bh + 3.5
            idx_b += 1

    elif kind == "cd_jewel":
        sx, sy = 7.0, 7.0
        ox, oy = 3.0, 3.0
        cw, ch = w - sx - 6.0, h - sy - 6.0
        spine_w = max(36.0, cw * 0.125)
        rx = 10.0

        defs.append(
            f'<linearGradient id="caseGlass" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.78"/>'
            f'<stop offset="50%" stop-color="{lighten_hex(s, 0.74)}" stop-opacity="0.48"/>'
            f'<stop offset="100%" stop-color="{lighten_hex(p, 0.72)}" stop-opacity="0.62"/>'
            f"</linearGradient>"
        )
        defs.append(
            f'<linearGradient id="discHolo" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0%" stop-color="{p}"/>'
            f'<stop offset="28%" stop-color="{a}"/>'
            f'<stop offset="56%" stop-color="{s}"/>'
            f'<stop offset="82%" stop-color="{lighten_hex(p, 0.45)}"/>'
            f'<stop offset="100%" stop-color="{s}"/>'
            f"</linearGradient>"
        )
        defs.append(
            f'<linearGradient id="discSheen" x1="100%" y1="0%" x2="0%" y2="100%">'
            f'<stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.68"/>'
            f'<stop offset="35%" stop-color="#FFFFFF" stop-opacity="0.06"/>'
            f'<stop offset="55%" stop-color="#FFFFFF" stop-opacity="0.52"/>'
            f'<stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.08"/>'
            f"</linearGradient>"
        )
        defs.append(
            f'<clipPath id="caseClip"><rect x="{ox:.2f}" y="{oy:.2f}" '
            f'width="{cw:.2f}" height="{ch:.2f}" rx="{rx:.2f}"/></clipPath>'
        )

        # Drop/offset shadow
        body.append(
            f'<rect x="{ox + sx:.2f}" y="{oy + sy:.2f}" width="{cw:.2f}" height="{ch:.2f}" '
            f'rx="{rx:.2f}" fill="{sh}" opacity="0.45"/>'
        )
        # Translucent acrylic case with glowing secondary 2px bevel
        body.append(
            f'<rect x="{ox:.2f}" y="{oy:.2f}" width="{cw:.2f}" height="{ch:.2f}" '
            f'rx="{rx:.2f}" fill="url(#caseGlass)" stroke="{s}" stroke-width="2.5"/>'
        )
        body.append(
            f'<rect x="{ox + 3:.2f}" y="{oy + 3:.2f}" width="{cw - 6:.2f}" height="{ch - 6:.2f}" '
            f'rx="{rx - 2:.2f}" fill="none" stroke="#FFFFFF" stroke-width="1.2" opacity="0.82"/>'
        )

        # Colored left spine with crisp pixel/micro grip ticks
        body.append('<g clip-path="url(#caseClip)">')
        body.append(
            f'<rect x="{ox:.2f}" y="{oy:.2f}" width="{spine_w:.2f}" height="{ch:.2f}" fill="{p}"/>'
        )
        body.append(
            f'<line x1="{ox + spine_w:.2f}" y1="{oy:.2f}" x2="{ox + spine_w:.2f}" y2="{oy + ch:.2f}" '
            f'stroke="{ink_h}" stroke-width="1.8" opacity="0.65"/>'
        )
        tick_step = max(7.0, ch / 52.0)
        ty_cur = oy + 14.0
        while ty_cur < oy + ch - 14.0:
            body.append(
                f'<rect x="{ox + 6:.2f}" y="{ty_cur:.2f}" width="{spine_w * 0.24:.2f}" height="2.4" '
                f'rx="1" fill="#FFFFFF" opacity="0.72"/>'
            )
            ty_cur += tick_step
        if tag.strip():
            sp_cx = ox + spine_w * 0.66
            sp_cy = oy + ch * 0.5
            body.append(
                f'<text x="{sp_cx:.2f}" y="{sp_cy:.2f}" transform="rotate(-90 {sp_cx:.2f} {sp_cy:.2f})" '
                f'font-family="{FONT_STACK}" font-size="{max(10.0, spine_w * 0.26):.1f}" font-weight="800" '
                f'letter-spacing="3.2" fill="#FFFFFF" text-anchor="middle">{xml_escape(tag.strip())}</text>'
            )
        body.append("</g>")

        # Holographic grooved circular disc
        tray_x = ox + spine_w
        tray_w = cw - spine_w
        eq_h = max(46.0, ch * 0.14)
        disc_r = min(tray_w * 0.41, (ch - eq_h) * 0.43)
        dcx = tray_x + tray_w * 0.50
        dcy = oy + (ch - eq_h) * 0.50

        defs.append(
            f'<clipPath id="discClip"><circle cx="{dcx:.2f}" cy="{dcy:.2f}" r="{disc_r:.2f}"/></clipPath>'
        )
        body.append(
            f'<circle cx="{dcx + 3:.2f}" cy="{dcy + 5:.2f}" r="{disc_r:.2f}" fill="{sh}" opacity="0.22"/>'
        )
        body.append(
            f'<circle cx="{dcx:.2f}" cy="{dcy:.2f}" r="{disc_r:.2f}" fill="url(#discHolo)" stroke="{ink_h}" stroke-width="2"/>'
        )
        if data_uri:
            body.append(
                f'<image href="{data_uri}" x="{dcx - disc_r:.2f}" y="{dcy - disc_r:.2f}" '
                f'width="{disc_r * 2:.2f}" height="{disc_r * 2:.2f}" '
                f'preserveAspectRatio="xMidYMid slice" clip-path="url(#discClip)"/>'
            )
        # Translucent holo sheen + concentric audio grooves
        body.append(
            f'<circle cx="{dcx:.2f}" cy="{dcy:.2f}" r="{disc_r:.2f}" fill="url(#discSheen)" opacity="0.65"/>'
        )
        for frac in (0.90, 0.80, 0.69, 0.58, 0.46):
            body.append(
                f'<circle cx="{dcx:.2f}" cy="{dcy:.2f}" r="{disc_r * frac:.2f}" '
                f'fill="none" stroke="#FFFFFF" stroke-width="1.0" opacity="0.46"/>'
            )
        # Polycarbonate hub + spindle hole
        body.append(
            f'<circle cx="{dcx:.2f}" cy="{dcy:.2f}" r="{disc_r * 0.25:.2f}" '
            f'fill="#FFFFFF" fill-opacity="0.55" stroke="{ink_h}" stroke-width="1.6"/>'
        )
        body.append(
            f'<circle cx="{dcx:.2f}" cy="{dcy:.2f}" r="{disc_r * 0.11:.2f}" '
            f'fill="{lighten_hex(s, 0.85)}" stroke="{ink_h}" stroke-width="1.8"/>'
        )

        # Stylized diagonal tonearm pivoted from top-right gimbal
        px_g = ox + cw - max(28.0, tray_w * 0.11)
        py_g = oy + max(28.0, ch * 0.09)
        arm_mid_x = px_g - tray_w * 0.04
        arm_mid_y = dcy + disc_r * 0.18
        tip_x = dcx + disc_r * 0.56
        tip_y = dcy + disc_r * 0.44
        body.append(
            f'<circle cx="{px_g:.2f}" cy="{py_g:.2f}" r="{max(11.0, disc_r * 0.10):.2f}" '
            f'fill="#FFFFFF" stroke="{ink_h}" stroke-width="2.2"/>'
        )
        body.append(
            f'<circle cx="{px_g:.2f}" cy="{py_g:.2f}" r="{max(4.5, disc_r * 0.04):.2f}" fill="{p}"/>'
        )
        body.append(
            f'<polyline points="{px_g:.2f},{py_g:.2f} {arm_mid_x:.2f},{arm_mid_y:.2f} {tip_x:.2f},{tip_y:.2f}" '
            f'fill="none" stroke="{ink_h}" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        body.append(
            f'<polyline points="{px_g:.2f},{py_g:.2f} {arm_mid_x:.2f},{arm_mid_y:.2f} {tip_x:.2f},{tip_y:.2f}" '
            f'fill="none" stroke="#FFFFFF" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        # Stylus headshell
        body.append(
            f'<rect x="{tip_x - 10:.2f}" y="{tip_y - 5:.2f}" width="18" height="10" rx="3" '
            f'transform="rotate(34 {tip_x:.2f} {tip_y:.2f})" fill="{a}" stroke="{ink_h}" stroke-width="1.8"/>'
        )

        # Multi-color audio equalizer bars + title/subtitle along bottom
        eq_y_base = oy + ch - 12.0
        eq_x0 = tray_x + 16.0
        eq_span = tray_w - 32.0
        n_bars = 18
        bar_step = eq_span / n_bars
        bar_w = max(3.5, bar_step * 0.58)
        heights_frac = [0.35, 0.72, 0.54, 0.92, 0.65, 0.42, 0.84, 0.98, 0.62, 0.48, 0.88, 0.74, 0.38, 0.80, 0.58, 0.90, 0.50, 0.32]
        eq_cols = [p, s, a]
        max_bh = eq_h * 0.52
        for i in range(n_bars):
            bh = max(4.0, max_bh * heights_frac[i % len(heights_frac)])
            bx = eq_x0 + i * bar_step
            body.append(
                f'<rect x="{bx:.2f}" y="{eq_y_base - bh:.2f}" width="{bar_w:.2f}" height="{bh:.2f}" '
                f'rx="{bar_w * 0.45:.2f}" fill="{eq_cols[i % 3]}" opacity="0.90"/>'
            )
        meta_y = eq_y_base - max_bh - 8.0
        t_fs = max(11.5, min(16.0, tray_w * 0.042))
        body.append(
            f'<text x="{eq_x0:.2f}" y="{meta_y:.2f}" font-family="{FONT_STACK}" '
            f'font-size="{t_fs:.1f}" font-weight="800" letter-spacing="1.4" fill="{ink_h}">'
            f"{xml_escape(title)}</text>"
        )
        body.append(
            f'<text x="{eq_x0 + eq_span:.2f}" y="{meta_y:.2f}" font-family="{FONT_STACK}" '
            f'font-size="{t_fs * 0.82:.1f}" font-weight="600" letter-spacing="1.0" '
            f'fill="{ink_h}" opacity="0.82" text-anchor="end">{xml_escape(subtitle)}</text>'
        )

    defs_block = f"<defs>{''.join(defs)}</defs>" if defs else ""
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        f"{defs_block}{''.join(body)}</svg>"
    )
    abs_out = _write_verified_svg(svg, out)

    return {
        "ok": True,
        "subcommand": "card",
        "kind": kind,
        "out": abs_out,
        "width": width,
        "height": height,
        "embedded_image": bool(data_uri),
    }


# ---------------------------------------------------------------------------
# Subcommand 5: ornament — High-craft procedural SVG graphic primitives
# ---------------------------------------------------------------------------

def _cross_stitch_pixel(x: float, y: float, cell: float, color: str) -> str:
    """One authentic × cross-stitch on a uniform embroidery grid."""
    pad = cell * 0.16
    sw = max(1.4, cell * 0.21)
    x0, y0 = x + pad, y + pad
    x1, y1 = x + cell - pad, y + cell - pad
    return (
        f'<path d="M {x0:.2f},{y0:.2f} L {x1:.2f},{y1:.2f} M {x1:.2f},{y0:.2f} L {x0:.2f},{y1:.2f}" '
        f'fill="none" stroke="{color}" stroke-width="{sw:.2f}" stroke-linecap="round"/>'
    )


def _draw_stitch_grid(
    ox: float,
    oy: float,
    cell: float,
    bitmap: list[str],
    cmap: dict[str, str],
) -> list[str]:
    elems: list[str] = []
    for r, row in enumerate(bitmap):
        for c, ch in enumerate(row):
            if ch in cmap:
                elems.append(_cross_stitch_pixel(ox + c * cell, oy + r * cell, cell, cmap[ch]))
    return elems


def _ornament_cross_stitch(
    w: float, h: float, p: str, s: str, a: str, ink: str, rng: random.Random
) -> tuple[list[str], list[str]]:
    cell = max(7.0, min(14.0, min(w, h) / 22.0))
    body: list[str] = []

    heart_bmp = [
        ".SS.SS.",
        "SShSShS",
        "SSSSSSS",
        ".SSSSS.",
        "..SSS..",
        "...S...",
    ]
    bow_bmp = [
        "PP...PP",
        "PPP.PPP",
        ".PPAPP.",
        "PPP.PPP",
        "PP...PP",
        "..P.P..",
    ]
    berry_bmp = [
        "...II..",
        "..I..I.",
        ".SS.SS.",
        "ShSSShS",
        ".SS.SS.",
    ]
    blossom_bmp = [
        "..PP..",
        ".PPPP.",
        "PPAAPP",
        "PPAAPP",
        ".PPPP.",
        "..PP..",
    ]
    cmap = {"P": p, "S": s, "A": a, "I": ink, "h": lighten_hex(s, 0.55)}

    # Corner L-bracket sampler grids framing the canvas
    margin = cell * 1.2
    arm = 5
    for cx, cy, sx, sy in (
        (margin, margin, 1, 1),
        (w - margin - cell, margin, -1, 1),
        (margin, h - margin - cell, 1, -1),
        (w - margin - cell, h - margin - cell, -1, -1),
    ):
        for step in range(arm):
            col = ink if step % 2 == 0 else p
            body.append(_cross_stitch_pixel(cx + sx * step * cell, cy, cell, col))
            if step > 0:
                body.append(_cross_stitch_pixel(cx, cy + sy * step * cell, cell, col))

    # Distribute embroidery motifs evenly along horizontal showcase row
    motifs = [heart_bmp, bow_bmp, blossom_bmp, berry_bmp]
    rng.shuffle(motifs)
    n_m = len(motifs)
    usable_w = max(cell * 10, w - margin * 2.0 - cell * 6.0)
    for idx, bmp in enumerate(motifs):
        mw = len(bmp[0]) * cell
        mh = len(bmp) * cell
        mx = margin + cell * 3.0 + usable_w * ((idx + 0.5) / n_m) - mw * 0.5
        my = h * 0.5 - mh * 0.5 + (cell * 0.8 if idx % 2 == 0 else -cell * 0.8)
        my = max(margin + cell, min(h - margin - mh - cell, my))
        body.extend(_draw_stitch_grid(mx, my, cell, bmp, cmap))

    # Subtle running stitch underline connecting sampler
    y_line = h - margin - cell * 0.5
    body.append(
        f'<line x1="{margin + cell * 5.5:.2f}" y1="{y_line:.2f}" '
        f'x2="{w - margin - cell * 5.5:.2f}" y2="{y_line:.2f}" '
        f'stroke="{ink}" stroke-width="1.6" stroke-dasharray="5 5" stroke-linecap="round" opacity="0.65"/>'
    )
    return [], body


def _ornament_sparkles(
    w: float, h: float, p: str, s: str, a: str, ink: str, rng: random.Random
) -> tuple[list[str], list[str]]:
    defs = [
        f'<linearGradient id="iridSpark" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0%" stop-color="{p}"/>'
        f'<stop offset="50%" stop-color="{s}"/>'
        f'<stop offset="100%" stop-color="{a}"/>'
        f"</linearGradient>"
    ]
    body: list[str] = []
    # Refined commercial jewel scale (never giant 150px clipart snowflakes on 1080x1440!)
    scale = max(0.55, min(1.30, min(w, h) / 760.0))
    placed: list[tuple[float, float, float]] = []

    def _pick_spot(r: float, prefer_edge: bool = True) -> tuple[float, float]:
        pad = r + max(22.0, min(w, h) * 0.045)
        for _ in range(48):
            x = rng.uniform(pad, max(pad + 1.0, w - pad))
            y = rng.uniform(pad + h * 0.05, max(pad + h * 0.06, h - pad - h * 0.05))
            # Avoid center hero zone & header/footer chrome lanes so sparkles never obliterate faces/copy!
            in_center = (w * 0.18 < x < w * 0.82) and (h * 0.16 < y < h * 0.84)
            if prefer_edge and in_center:
                continue
            if all(math.hypot(x - px, y - py) > (r + pr) * 1.45 for px, py, pr in placed):
                placed.append((x, y, r))
                return x, y
        x = rng.uniform(pad, max(pad + 1.0, w - pad))
        y = rng.uniform(pad, max(pad + 1.0, h - pad))
        placed.append((x, y, r))
        return x, y

    # Delicate diagonal meteor streaks (——— • • •) confined to ambient edge zones
    ang = math.radians(-30.0)
    dx, dy = math.cos(ang), math.sin(ang)
    nx, ny = -dy, dx
    for i in range(3):
        mx = rng.uniform(w * 0.08, w * 0.22) if i % 2 == 0 else rng.uniform(w * 0.78, w * 0.92)
        my = rng.uniform(h * 0.18, h * 0.78)
        mlen = rng.uniform(42.0, 74.0) * scale
        mw = rng.uniform(1.4, 2.2) * scale
        col = [p, s, a, "#FFFFFF"][i % 4]
        x0, y0 = mx - dx * mlen, my - dy * mlen
        x_tip, y_tip = mx + dx * 5.0 * scale, my + dy * 5.0 * scale
        pts = (
            f"{x0:.2f},{y0:.2f} "
            f"{mx + nx * mw:.2f},{my + ny * mw:.2f} "
            f"{x_tip:.2f},{y_tip:.2f} "
            f"{mx - nx * mw:.2f},{my - ny * mw:.2f}"
        )
        body.append(f'<polygon points="{pts}" fill="{col}" opacity="0.78"/>')
        for j in range(1, 4):
            dot_x = x_tip + dx * (j * 8.0 * scale)
            dot_y = y_tip + dy * (j * 8.0 * scale)
            dot_r = max(1.0, mw * (1.0 - 0.22 * j))
            body.append(
                f'<circle cx="{dot_x:.2f}" cy="{dot_y:.2f}" r="{dot_r:.2f}" '
                f'fill="{col}" opacity="{0.82 - 0.18 * j:.2f}"/>'
            )

    # Tier 1: Refined 4-point concave diamond sparkles (max radius <= 26px at 1080px!)
    hero_cols = [a, p, s, "#FFFFFF"]
    for i in range(6):
        r = rng.uniform(11.0, 20.0) * scale
        cx, cy = _pick_spot(r, prefer_edge=True)
        col = hero_cols[i % len(hero_cols)]
        body.append(
            f'<path d="{_sparkle_4pt_path(cx, cy, r, r * 1.12)}" '
            f'fill="{col}" stroke="{ink}" stroke-width="0.8" stroke-opacity="0.22"/>'
        )
        body.append(
            f'<path d="{_sparkle_4pt_path(cx, cy, r * 0.42)}" fill="#FFFFFF" opacity="0.88"/>'
        )

    # Tier 2: Delicate hollow iridescent-outlined diamonds
    for _ in range(7):
        r = rng.uniform(6.5, 11.5) * scale
        cx, cy = _pick_spot(r, prefer_edge=True)
        body.append(
            f'<path d="{_sparkle_4pt_path(cx, cy, r)}" fill="none" '
            f'stroke="url(#iridSpark)" stroke-width="{1.5 * scale:.2f}" stroke-linejoin="round" opacity="0.82"/>'
        )

    # Tier 3: Pinpoint star dust
    dust_cols = [p, s, a, "#FFFFFF"]
    for i in range(26):
        cx = rng.uniform(28.0, max(29.0, w - 28.0))
        cy = rng.uniform(68.0, max(69.0, h - 68.0))
        dr = rng.uniform(1.2, 2.6) * scale
        col = dust_cols[i % len(dust_cols)]
        if i % 3 == 0:
            body.append(
                f'<path d="M {cx - dr * 2:.2f},{cy:.2f} L {cx + dr * 2:.2f},{cy:.2f} '
                f'M {cx:.2f},{cy - dr * 2:.2f} L {cx:.2f},{cy + dr * 2:.2f}" '
                f'stroke="{col}" stroke-width="1.2" stroke-linecap="round" opacity="0.85"/>'
            )
        else:
            body.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{dr:.2f}" fill="{col}" opacity="0.82"/>')

    return defs, body


def _ornament_scallop_lace(
    w: float, h: float, p: str, s: str, a: str, ink: str
) -> tuple[list[str], list[str]]:
    body: list[str] = []
    band_h = min(h * 0.42, max(36.0, h * 0.34))
    y_top = (h - band_h) * 0.42
    y_inner = y_top + band_h
    r_sc = max(12.0, min(26.0, band_h * 0.32))

    fill_d, stitch_d = _scallop_ribbon_path(8.0, w - 8.0, y_top, y_inner, r_sc, facing_down=True)
    # Soft drop contour in primary
    body.append(
        f'<path d="{fill_d}" fill="#FFFFFF" stroke="{p}" stroke-width="2.4" stroke-linejoin="round"/>'
    )
    # Top hem border
    body.append(
        f'<line x1="8.00" y1="{y_top + 7.0:.2f}" x2="{w - 8.0:.2f}" y2="{y_top + 7.0:.2f}" '
        f'stroke="{p}" stroke-width="1.6" stroke-dasharray="6 5" stroke-linecap="round" opacity="0.75"/>'
    )
    # Nested running-stitch dash line near scallop seam
    body.append(
        f'<path d="{stitch_d}" fill="none" stroke="{p}" stroke-width="1.8" '
        f'stroke-dasharray="7 5" stroke-linecap="round" opacity="0.82"/>'
    )

    # Scallop lobe eyelets + miniature heart-bead row (♥♥♥)
    span = max(r_sc * 2.0, w - 16.0)
    n_arcs = max(4, int(round(span / (2.0 * r_sc))))
    r_adj = span / (2.0 * n_arcs)
    heart_y = y_top + band_h * 0.50
    heart_sz = min(band_h * 0.32, r_adj * 0.78)
    for i in range(n_arcs):
        cx = 8.0 + (i + 0.5) * (2.0 * r_adj)
        # Eyelet dot inside each scallop lobe
        body.append(
            f'<circle cx="{cx:.2f}" cy="{y_inner + r_adj * 0.46:.2f}" '
            f'r="{max(2.2, r_adj * 0.16):.2f}" fill="{p}" opacity="0.55"/>'
        )
        # Alternating heart beads and tiny pearl dots
        h_col = s if i % 2 == 0 else a
        body.append(
            f'<path d="{_heart_path(cx, heart_y, heart_sz)}" fill="{h_col}" '
            f'stroke="{ink}" stroke-width="0.9" stroke-opacity="0.35"/>'
        )
        if i < n_arcs - 1:
            bx = cx + r_adj
            body.append(
                f'<circle cx="{bx:.2f}" cy="{heart_y:.2f}" r="{max(2.0, heart_sz * 0.16):.2f}" '
                f'fill="{p}" opacity="0.78"/>'
            )

    return [], body


def _ornament_orbital_swoosh(
    w: float, h: float, p: str, s: str, a: str, layer: str, rng: random.Random
) -> tuple[list[str], list[str]]:
    defs = [
        f'<linearGradient id="orbitGradBack" x1="0%" y1="0%" x2="100%" y2="0%">'
        f'<stop offset="0%" stop-color="{p}" stop-opacity="0.55"/>'
        f'<stop offset="50%" stop-color="{s}" stop-opacity="0.72"/>'
        f'<stop offset="100%" stop-color="{a}" stop-opacity="0.55"/>'
        f"</linearGradient>",
        f'<linearGradient id="orbitGradFront" x1="0%" y1="0%" x2="100%" y2="0%">'
        f'<stop offset="0%" stop-color="{p}"/>'
        f'<stop offset="48%" stop-color="{a}"/>'
        f'<stop offset="100%" stop-color="{s}"/>'
        f"</linearGradient>",
    ]
    cx, cy = w * 0.5, h * 0.5
    rx, ry = w * 0.43, h * 0.27
    tilt = math.radians(-16.0)
    ct, st = math.cos(tilt), math.sin(tilt)

    def _orbit_pt(theta: float, r_scale: float = 1.0) -> tuple[float, float]:
        ex = rx * r_scale * math.cos(theta)
        ey = ry * r_scale * math.sin(theta)
        return cx + ex * ct - ey * st, cy + ex * st + ey * ct

    def _ribbon_polygon(theta_start: float, theta_end: float, w_peak: float, steps: int = 48) -> str:
        outer_pts: list[str] = []
        inner_pts: list[str] = []
        for i in range(steps + 1):
            frac = i / steps
            th = theta_start + (theta_end - theta_start) * frac
            px, py = _orbit_pt(th)
            # Tangent & normal on tilted ellipse
            tx = -rx * math.sin(th) * ct - ry * math.cos(th) * st
            ty = -rx * math.sin(th) * st + ry * math.cos(th) * ct
            t_len = max(1e-5, math.hypot(tx, ty))
            nx, ny = -ty / t_len, tx / t_len
            # Smooth calligraphic taper: thin at ends, bold in center
            taper = math.sin(math.pi * frac) ** 0.72
            hw = w_peak * (0.14 + 0.86 * taper)
            outer_pts.append(f"{px + nx * hw:.2f},{py + ny * hw:.2f}")
            inner_pts.append(f"{px - nx * hw:.2f},{py - ny * hw:.2f}")
        inner_pts.reverse()
        return "M " + " L ".join(outer_pts + inner_pts) + " Z"

    def _wire_path(theta_start: float, theta_end: float, r_scale: float, steps: int = 44) -> str:
        pts = []
        for i in range(steps + 1):
            th = theta_start + (theta_end - theta_start) * (i / steps)
            px, py = _orbit_pt(th, r_scale=r_scale)
            pts.append(f"{px:.2f},{py:.2f}")
        return "M " + " L ".join(pts)

    body: list[str] = []
    peak_w = max(5.0, min(w, h) * 0.048)

    # Back half: theta in [pi, 2*pi] (upper/far arc behind subject)
    if layer in ("back", "both"):
        back_elems = [
            f'<path d="{_ribbon_polygon(math.pi, 2.0 * math.pi, peak_w * 0.58)}" fill="url(#orbitGradBack)"/>',
            f'<path d="{_wire_path(math.pi, 2.0 * math.pi, 1.07)}" fill="none" '
            f'stroke="{s}" stroke-width="1.6" stroke-dasharray="8 6" opacity="0.65"/>',
        ]
        for th in (math.pi * 1.18, math.pi * 1.52, math.pi * 1.84):
            sx, sy = _orbit_pt(th, r_scale=1.08)
            sr = rng.uniform(5.0, 9.5) * max(0.7, min(w, h) / 300.0)
            back_elems.append(f'<path d="{_sparkle_4pt_path(sx, sy, sr)}" fill="{a}" opacity="0.78"/>')
        body.append(f'<g id="orbital-back">{"".join(back_elems)}</g>')

    # Front half: theta in [0, pi] (lower/near arc sweeping in front of subject)
    if layer in ("front", "both"):
        front_elems = [
            f'<path d="{_ribbon_polygon(0.0, math.pi, peak_w)}" fill="url(#orbitGradFront)"/>',
            f'<path d="{_wire_path(0.02, math.pi - 0.02, 1.05)}" fill="none" '
            f'stroke="#FFFFFF" stroke-width="2.0" stroke-linecap="round" opacity="0.88"/>',
            f'<path d="{_wire_path(0.08, math.pi - 0.08, 0.92)}" fill="none" '
            f'stroke="{p}" stroke-width="1.5" stroke-linecap="round" opacity="0.75"/>',
        ]
        for idx, th in enumerate((0.26, 0.92, 1.72, 2.55, 2.90)):
            sx, sy = _orbit_pt(th, r_scale=1.06 if idx % 2 == 0 else 0.92)
            sr = rng.uniform(7.5, 15.0) * max(0.7, min(w, h) / 300.0)
            col = [a, "#FFFFFF", p, s][idx % 4]
            front_elems.append(f'<path d="{_sparkle_4pt_path(sx, sy, sr)}" fill="{col}"/>')
        body.append(f'<g id="orbital-front">{"".join(front_elems)}</g>')

    return defs, body


def _ornament_memphis_pop(
    w: float, h: float, p: str, s: str, a: str, ink: str, rng: random.Random
) -> tuple[list[str], list[str]]:
    body: list[str] = []
    scale = max(0.6, min(w, h) / 300.0)

    # 1. Stylized lightning bolts (accent fill + ink offset outline)
    for lx, ly, rot in ((w * 0.14, h * 0.30, -14), (w * 0.84, h * 0.32, 18)):
        bs = 32.0 * scale
        pts = [
            (lx - 0.10 * bs, ly - 0.95 * bs),
            (lx + 0.42 * bs, ly - 0.95 * bs),
            (lx + 0.04 * bs, ly - 0.10 * bs),
            (lx + 0.50 * bs, ly - 0.10 * bs),
            (lx - 0.32 * bs, ly + 0.98 * bs),
            (lx - 0.04 * bs, ly + 0.14 * bs),
            (lx - 0.48 * bs, ly + 0.14 * bs),
        ]
        p_str = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
        p_sh = " ".join(f"{x + 4 * scale:.2f},{y + 4 * scale:.2f}" for x, y in pts)
        body.append(f'<polygon points="{p_sh}" transform="rotate({rot} {lx:.1f} {ly:.1f})" fill="{ink}"/>')
        body.append(
            f'<polygon points="{p_str}" transform="rotate({rot} {lx:.1f} {ly:.1f})" '
            f'fill="{a}" stroke="{ink}" stroke-width="{2.2 * scale:.2f}" stroke-linejoin="round"/>'
        )

    # 2. Crisp rhythmic zigzags
    for zx, zy, zcol in ((w * 0.28, h * 0.22, p), (w * 0.62, h * 0.78, s)):
        step_x = 14.0 * scale
        amp_y = 11.0 * scale
        zpts = []
        for i in range(7):
            zpts.append(f"{zx + i * step_x:.2f},{zy + (amp_y if i % 2 else -amp_y):.2f}")
        body.append(
            f'<polyline points="{" ".join(zpts)}" fill="none" stroke="{zcol}" '
            f'stroke-width="{4.0 * scale:.2f}" stroke-linecap="round" stroke-linejoin="round"/>'
        )

    # 3. Archimedean spiral
    sp_cx, sp_cy = w * 0.50, h * 0.44
    sp_pts = []
    for i in range(52):
        th = i * 0.32
        rad = (1.6 + 1.45 * th) * scale
        sp_pts.append(f"{sp_cx + math.cos(th) * rad:.2f},{sp_cy + math.sin(th) * rad:.2f}")
    body.append(
        f'<path d="M {" L ".join(sp_pts)}" fill="none" stroke="{p}" '
        f'stroke-width="{3.0 * scale:.2f}" stroke-linecap="round"/>'
    )

    # 4. Diagonal //// hatch bursts
    for hx, hy, hcol in ((w * 0.12, h * 0.76, s), (w * 0.74, h * 0.18, p)):
        for k in range(5):
            x0 = hx + k * 11.0 * scale
            body.append(
                f'<line x1="{x0:.2f}" y1="{hy + 22 * scale:.2f}" '
                f'x2="{x0 + 13 * scale:.2f}" y2="{hy - 12 * scale:.2f}" '
                f'stroke="{hcol}" stroke-width="{3.6 * scale:.2f}" stroke-linecap="round"/>'
            )

    # 5. Paint ticks & radial burst
    bx, by = w * 0.34, h * 0.74
    for i in range(8):
        ang = i * (math.pi / 4.0) + rng.uniform(-0.08, 0.08)
        r0, r1 = 10.0 * scale, 24.0 * scale
        body.append(
            f'<line x1="{bx + math.cos(ang) * r0:.2f}" y1="{by + math.sin(ang) * r0:.2f}" '
            f'x2="{bx + math.cos(ang) * r1:.2f}" y2="{by + math.sin(ang) * r1:.2f}" '
            f'stroke="{ink}" stroke-width="{2.6 * scale:.2f}" stroke-linecap="round"/>'
        )

    # 6. Multi-color audio equalizer bars
    eq_x = w * 0.78
    eq_y = h * 0.84
    eq_cols = [p, s, a, p, s, a]
    eq_hs = [24, 48, 34, 58, 40, 26]
    bw = 9.0 * scale
    for i, bh_base in enumerate(eq_hs):
        bh = bh_base * scale
        body.append(
            f'<rect x="{eq_x + i * (bw + 4.5 * scale):.2f}" y="{eq_y - bh:.2f}" '
            f'width="{bw:.2f}" height="{bh:.2f}" rx="{bw * 0.42:.2f}" '
            f'fill="{eq_cols[i]}" stroke="{ink}" stroke-width="{1.4 * scale:.2f}"/>'
        )

    return [], body


def _is_light_hex(hx: str) -> bool:
    s = hx.lstrip("#")
    if len(s) != 6:
        return False
    r, g, b = int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0
    return (0.299 * r + 0.587 * g + 0.114 * b) > 0.58


def _ornament_stamp_seal(
    w: float, h: float, p: str, s: str, a: str, ink: str, text: str = ""
) -> tuple[list[str], list[str]]:
    """Circular/scalloped boutique editorial stamp seal with curved <textPath> typography."""
    cx, cy = w * 0.5, h * 0.5
    r_out = min(w, h) * 0.44
    r_mid = r_out * 0.80
    r_in = r_out * 0.54
    label = (text.strip() or "★ LIMITED EDITION · ARTBOARD STUDIO · 2026 ★")
    dark_mode = _is_light_hex(ink)
    # Build wavy scalloped perimeter path
    n_sc = 24
    pts = []
    for k in range(n_sc * 2):
        ang = (2.0 * math.pi * k) / (n_sc * 2)
        rr = r_out if k % 2 == 0 else r_out * 0.92
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    sc_d = f"M {pts[0][0]:.1f},{pts[0][1]:.1f} " + " ".join(
        f"Q {pts[i][0]:.1f},{pts[i][1]:.1f} {pts[(i + 1) % len(pts)][0]:.1f},{pts[(i + 1) % len(pts)][1]:.1f}"
        for i in range(1, len(pts), 2)
    ) + " Z"
    # Circular textPath around r_mid
    tp_r = (r_mid + r_in) * 0.51
    if dark_mode:
        g0, g1, g2 = darken_hex(p, 0.42), darken_hex(p, 0.16), darken_hex(a, 0.35)
        inner_fill = darken_hex(s, 0.48)
        ring_stroke = lighten_hex(p, 0.55)
        txt_col = "#FFFFFF"
    else:
        g0, g1, g2 = lighten_hex(p, 0.72), "#FFFFFF", lighten_hex(a, 0.65)
        inner_fill = lighten_hex(s, 0.78)
        ring_stroke = p
        txt_col = ink
    defs = [
        f'<linearGradient id="sealGrad" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0%" stop-color="{g0}"/>'
        f'<stop offset="50%" stop-color="{g1}"/>'
        f'<stop offset="100%" stop-color="{g2}"/></linearGradient>',
        f'<path id="sealTextArc" d="M {cx:.1f},{cy - tp_r:.1f} '
        f'A {tp_r:.1f},{tp_r:.1f} 0 1,1 {cx - 0.1:.1f},{cy - tp_r:.1f}"/>',
    ]
    fs = max(8.5, min(r_out * 0.135, (2.0 * math.pi * tp_r * 0.84) / max(12.0, len(label) * 0.85)))
    body = [
        f'<path d="{sc_d}" fill="url(#sealGrad)" stroke="{ring_stroke}" stroke-width="2.4"/>',
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_mid:.1f}" fill="none" stroke="{txt_col}" stroke-width="1.3" stroke-dasharray="4 3" opacity="0.72"/>',
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_in:.1f}" fill="{inner_fill}" stroke="{ring_stroke}" stroke-width="1.8"/>',
        f'<text font-family="{FONT_STACK}" font-size="{fs:.1f}" font-weight="700" letter-spacing="1.8" fill="{txt_col}">'
        f'<textPath href="#sealTextArc" startOffset="50%" text-anchor="middle">{xml_escape(label)}</textPath></text>',
        f'<path d="{_sparkle_4pt_path(cx, cy, r_in * 0.52)}" fill="{lighten_hex(p, 0.35) if dark_mode else p}" stroke="#FFFFFF" stroke-width="1.4"/>',
        f'<path d="{_sparkle_4pt_path(cx, cy, r_in * 0.24)}" fill="#FFFFFF"/>',
    ]
    return defs, body


def _ornament_rich_ribbon_bar(
    w: float, h: float, p: str, s: str, a: str, ink: str, text: str = ""
) -> tuple[list[str], list[str]]:
    """Ornate editorial micro-typography divider bar with palette gem swatches & barcode."""
    cy = h * 0.5
    label = (text.strip() or "SPECIAL ARCHIVE EDITION · GEMSTONE CRAFT SERIES")
    dark_mode = _is_light_hex(ink)
    bc_x0 = w - 76.0
    left_end = 98.0
    avail_w = max(80.0, (bc_x0 - 16.0) - (left_end + 12.0))
    # Auto-fit font size and tracking so label never overlaps swatches or barcode!
    base_fs = max(10.0, min(15.0, h * 0.24))
    est_w = len(label) * (base_fs * 0.62 + 1.8)
    scale_t = min(1.0, (avail_w * 0.90) / max(1.0, est_w))
    fs = max(8.5, base_fs * scale_t)
    track = max(0.8, 2.0 * scale_t)

    op_edge = "0.34" if dark_mode else "0.22"
    op_mid = "0.46" if dark_mode else "0.36"
    defs = [
        f'<linearGradient id="ribBarGrad" x1="0%" y1="0%" x2="100%" y2="0%">'
        f'<stop offset="0%" stop-color="{p}" stop-opacity="{op_edge}"/>'
        f'<stop offset="50%" stop-color="{s}" stop-opacity="{op_mid}"/>'
        f'<stop offset="100%" stop-color="{a}" stop-opacity="{op_edge}"/></linearGradient>',
    ]
    bars = []
    widths = [2, 1, 3, 1, 2, 2, 1, 3, 1, 2, 1, 2]
    bx = bc_x0
    for bi, bw_i in enumerate(widths):
        if bi % 2 == 0:
            bars.append(f'<rect x="{bx:.1f}" y="{cy - 8:.1f}" width="{bw_i * 1.6:.1f}" height="16" fill="{ink}" opacity="0.78"/>')
        bx += bw_i * 2.1
    swatches = []
    for si, scol in enumerate((p, s, a, "#FFFFFF")):
        sx = 24.0 + si * 17.0
        swatches.append(f'<circle cx="{sx:.1f}" cy="{cy:.1f}" r="5.2" fill="{scol}" stroke="{ink}" stroke-width="1.1" stroke-opacity="0.55"/>')
    cx_text = (left_end + bc_x0) * 0.5
    body = [
        f'<rect x="6" y="{cy - h * 0.34:.1f}" width="{w - 12:.1f}" height="{h * 0.68:.1f}" rx="{h * 0.34:.1f}" '
        f'fill="url(#ribBarGrad)" stroke="{lighten_hex(p, 0.38) if dark_mode else p}" stroke-width="1.5" stroke-opacity="0.72"/>',
        f'<path d="{_sparkle_4pt_path(left_end - 4, cy, 6.0)}" fill="{lighten_hex(p, 0.4) if dark_mode else p}"/>',
        f'<path d="{_sparkle_4pt_path(bc_x0 - 12, cy, 6.0)}" fill="{lighten_hex(a, 0.3) if dark_mode else a}"/>',
        "".join(swatches),
        f'<text x="{cx_text:.1f}" y="{cy + fs * 0.35:.1f}" text-anchor="middle" '
        f'font-family="{FONT_STACK}" font-size="{fs:.1f}" font-weight="700" letter-spacing="{track:.2f}" fill="{ink}">{xml_escape(label)}</text>',
        "".join(bars),
    ]
    return defs, body


def _ornament_ornate_frame(
    w: float, h: float, p: str, s: str, a: str, ink: str, text: str = ""
) -> tuple[list[str], list[str]]:
    """4-layer nested filigree showcase panel frame (theme-aware glass fill + gem border + inner stitch + tab)."""
    r_out = 26.0
    pad = 12.0
    label = (text.strip() or "SHOWCASE · ARCHIVE")
    dark_mode = _is_light_hex(ink)
    panel_fill = darken_hex(p, 0.76) if dark_mode else "#FFFFFF"
    panel_op = "0.24" if dark_mode else "0.72"
    tab_fill = darken_hex(p, 0.25) if dark_mode else ink
    tab_stroke = "#FFFFFF"
    defs = [
        f'<linearGradient id="ornFrameGrad" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0%" stop-color="{p}"/>'
        f'<stop offset="50%" stop-color="{s}"/>'
        f'<stop offset="100%" stop-color="{a}"/></linearGradient>',
    ]
    body = [
        f'<rect x="{pad + 5:.1f}" y="{pad + 6:.1f}" width="{w - 2 * pad - 6:.1f}" height="{h - 2 * pad - 6:.1f}" rx="{r_out:.1f}" fill="{darken_hex(p, 0.72) if dark_mode else ink}" opacity="0.18"/>',
        f'<rect x="{pad:.1f}" y="{pad:.1f}" width="{w - 2 * pad - 6:.1f}" height="{h - 2 * pad - 6:.1f}" rx="{r_out:.1f}" fill="{panel_fill}" fill-opacity="{panel_op}" stroke="url(#ornFrameGrad)" stroke-width="5.5"/>',
        f'<rect x="{pad + 12:.1f}" y="{pad + 12:.1f}" width="{w - 2 * pad - 30:.1f}" height="{h - 2 * pad - 30:.1f}" rx="{r_out - 8:.1f}" fill="none" stroke="{lighten_hex(p, 0.35) if dark_mode else p}" stroke-width="1.6" stroke-dasharray="6 5" opacity="0.78"/>',
    ]
    for rx, ry in ((pad + 12, pad + 12), (w - pad - 18, pad + 12), (pad + 12, h - pad - 18), (w - pad - 18, h - pad - 18)):
        body.append(f'<path d="{_sparkle_4pt_path(rx, ry, 7.5)}" fill="{lighten_hex(p, 0.35) if dark_mode else p}" stroke="#FFFFFF" stroke-width="1.2"/>')
    tab_w = min(w * 0.56, max(140.0, len(label) * 10.5 + 42.0))
    body.append(
        f'<rect x="{(w - tab_w) * 0.5:.1f}" y="{pad - 11:.1f}" width="{tab_w:.1f}" height="24" rx="12" fill="{tab_fill}" stroke="{tab_stroke}" stroke-width="2"/>'
        f'<text x="{w * 0.5:.1f}" y="{pad + 5:.1f}" text-anchor="middle" font-family="{FONT_STACK}" font-size="11.5" font-weight="700" letter-spacing="2.2" fill="#FFFFFF">{xml_escape(label)}</text>'
    )
    return defs, body


def render_ornament(
    *,
    kind: str = "sparkles",
    width: int = 600,
    height: int = 300,
    primary: str = "#33B5FF",
    secondary: str = "#FF6B7A",
    accent: str = "#FFE680",
    ink: str = "#5A3B2E",
    layer: str = "both",
    text: str = "",
    seed: int = 7,
    out: str,
) -> dict:
    """Render procedural SVG ornament primitive."""
    _validate_positive_dim("width", width, min_val=48.0)
    _validate_positive_dim("height", height, min_val=32.0)
    valid_kinds = {
        "cross_stitch", "sparkles", "scallop_lace", "orbital_swoosh", "memphis_pop",
        "stamp_seal", "rich_ribbon_bar", "ornate_frame",
    }
    if kind not in valid_kinds:
        raise ValueError(f"Unknown ornament --kind {kind!r}; expected one of {sorted(valid_kinds)}")
    if layer not in {"back", "front", "both"}:
        raise ValueError(f"Unknown --layer {layer!r}; expected back, front, or both")

    p = normalize_hex(primary)
    s = normalize_hex(secondary)
    a = normalize_hex(accent)
    ink_h = normalize_hex(ink)
    rng = random.Random(seed)
    w, h = float(width), float(height)

    if kind == "cross_stitch":
        defs, body = _ornament_cross_stitch(w, h, p, s, a, ink_h, rng)
    elif kind == "sparkles":
        defs, body = _ornament_sparkles(w, h, p, s, a, ink_h, rng)
    elif kind == "scallop_lace":
        defs, body = _ornament_scallop_lace(w, h, p, s, a, ink_h)
    elif kind == "orbital_swoosh":
        defs, body = _ornament_orbital_swoosh(w, h, p, s, a, layer, rng)
    elif kind == "stamp_seal":
        defs, body = _ornament_stamp_seal(w, h, p, s, a, ink_h, text=text)
    elif kind == "rich_ribbon_bar":
        defs, body = _ornament_rich_ribbon_bar(w, h, p, s, a, ink_h, text=text)
    elif kind == "ornate_frame":
        defs, body = _ornament_ornate_frame(w, h, p, s, a, ink_h, text=text)
    else:
        defs, body = _ornament_memphis_pop(w, h, p, s, a, ink_h, rng)

    defs_block = f"<defs>{''.join(defs)}</defs>" if defs else ""
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        f"{defs_block}{''.join(body)}</svg>"
    )
    abs_out = _write_verified_svg(svg, out)

    res = {
        "ok": True,
        "subcommand": "ornament",
        "format": "svg",
        "kind": kind,
        "layer": layer,
        "out": abs_out,
        "width": width,
        "height": height,
        "seed": seed,
    }
    if not str(abs_out).lower().endswith(".svg"):
        res["warning"] = "ornament outputs SVG XML; use a .svg extension for --out so HTML <img> renders it cleanly."
    return res


# ---------------------------------------------------------------------------
# CLI Argument Parser & Entrypoint
# ---------------------------------------------------------------------------

def build_parser() -> JsonArgumentParser:
    parser = JsonArgumentParser(
        prog="poster_craft.py",
        description="Theme-agnostic tactile poster & collectible merch craft engine.",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    # 1. backdrop
    p_bg = sub.add_parser("backdrop", help="Generate multi-plane Z0 atmospheric canvas PNG.")
    p_bg.add_argument("--width", type=int, default=1080)
    p_bg.add_argument("--height", type=int, default=1440)
    p_bg.add_argument(
        "--mode",
        choices=["dark_charcoal", "nocturnal_holo", "pastel_veil", "pop_diagonal"],
        default="dark_charcoal",
    )
    p_bg.add_argument("--stops", type=str, default="")
    p_bg.add_argument("--art", type=str, default="")
    p_bg.add_argument("--art-opacity", type=float, default=0.16)
    p_bg.add_argument("--halftone-corners", type=str, default="")
    p_bg.add_argument("--speedlines", action="store_true")
    p_bg.add_argument(
        "--pattern",
        choices=["none", "gingham", "argyle", "grid"],
        default="none",
    )
    p_bg.add_argument("--pattern-color", type=str, default="")
    p_bg.add_argument("--grain", type=float, default=0.03)
    p_bg.add_argument("--bokeh", action="store_true", help="Add crystalline bokeh light orbs and prism shafts")
    p_bg.add_argument("--seed", type=int, default=7)
    p_bg.add_argument("--out", required=True)

    # 2. shell
    p_sh = sub.add_parser("shell", help="Generate studio showcase perimeter frame & header/footer SVG.")
    p_sh.add_argument("--width", type=int, default=1080)
    p_sh.add_argument("--height", type=int, default=1440)
    p_sh.add_argument(
        "--frame-style",
        choices=["solid", "iridescent_foil", "scallop_lace", "double_line"],
        default="solid",
    )
    p_sh.add_argument("--border-color", type=str, default="#F07B8E")
    p_sh.add_argument("--border-stops", type=str, default="#FF9CE3,#A69EFF,#69E6FF,#8CFFD9")
    p_sh.add_argument("--border-width", type=float, default=22.0)
    p_sh.add_argument("--ink-color", type=str, default="#FFFFFF")
    p_sh.add_argument("--bar-color", type=str, default="#FFFFFF")
    p_sh.add_argument("--left-brand", type=str, default="")
    p_sh.add_argument("--center-title", type=str, default="")
    p_sh.add_argument("--center-sub", type=str, default="")
    p_sh.add_argument("--right-mark", type=str, default="")
    p_sh.add_argument("--footer-text", type=str, default="")
    p_sh.add_argument("--out", required=True)

    # 3. merch
    p_me = sub.add_parser("merch", help="Render physical collectible merch mockup PNG from artwork.")
    p_me.add_argument(
        "--kind",
        choices=["acrylic_standee", "star_badge", "round_badge", "scallop_tile", "acrylic_charm"],
        default="acrylic_standee",
    )
    p_me.add_argument("--in", dest="inp", required=True)
    p_me.add_argument("--primary", type=str, default="#FF6F95")
    p_me.add_argument("--secondary", type=str, default="#FFD6E1")
    p_me.add_argument("--accent", type=str, default="#9ED8F5")
    p_me.add_argument(
        "--pattern",
        choices=["gingham", "stripe", "glitter", "solid"],
        default="gingham",
    )
    p_me.add_argument("--size", type=int, default=960)
    p_me.add_argument("--out", required=True)

    # 4. card
    p_cd = sub.add_parser("card", help="Generate parameterized collectible UI/print card SVG.")
    p_cd.add_argument(
        "--kind",
        choices=["social_card", "laser_ticket", "cd_jewel"],
        default="social_card",
    )
    p_cd.add_argument("--width", type=int, default=460)
    p_cd.add_argument("--height", type=int, default=540)
    p_cd.add_argument("--primary", type=str, default="#FF7FA5")
    p_cd.add_argument("--secondary", type=str, default="#69E6FF")
    p_cd.add_argument("--accent", type=str, default="#FFE680")
    p_cd.add_argument("--ink", type=str, default="#4B3F8A")
    p_cd.add_argument("--title", type=str, default="COLLECTION")
    p_cd.add_argument("--tag", type=str, default="LIMITED")
    p_cd.add_argument("--subtitle", type=str, default="2026 EDITION")
    p_cd.add_argument("--image", type=str, default="")
    p_cd.add_argument("--shadow-color", type=str, default="#4B3F8A")
    p_cd.add_argument("--out", required=True)

    # 5. ornament
    p_or = sub.add_parser("ornament", help="Generate procedural SVG graphic ornament primitive.")
    p_or.add_argument(
        "--kind",
        choices=[
            "cross_stitch", "sparkles", "scallop_lace", "orbital_swoosh", "memphis_pop",
            "stamp_seal", "rich_ribbon_bar", "ornate_frame",
        ],
        default="sparkles",
    )
    p_or.add_argument("--width", type=int, default=600)
    p_or.add_argument("--height", type=int, default=300)
    p_or.add_argument("--primary", type=str, default="#33B5FF")
    p_or.add_argument("--secondary", type=str, default="#FF6B7A")
    p_or.add_argument("--accent", type=str, default="#FFE680")
    p_or.add_argument("--ink", type=str, default="#5A3B2E")
    p_or.add_argument("--layer", choices=["back", "front", "both"], default="both")
    p_or.add_argument("--text", type=str, default="", help="Optional copy for stamp_seal / rich_ribbon_bar / ornate_frame")
    p_or.add_argument("--seed", type=int, default=7)
    p_or.add_argument("--out", required=True)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.subcommand == "backdrop":
            res = render_backdrop(
                width=args.width,
                height=args.height,
                mode=args.mode,
                stops=args.stops,
                art=args.art,
                art_opacity=args.art_opacity,
                halftone_corners=args.halftone_corners,
                speedlines=args.speedlines,
                pattern=args.pattern,
                pattern_color=args.pattern_color,
                grain=args.grain,
                bokeh=bool(getattr(args, "bokeh", False)),
                seed=args.seed,
                out=args.out,
            )
        elif args.subcommand == "shell":
            res = render_shell(
                width=args.width,
                height=args.height,
                frame_style=args.frame_style,
                border_color=args.border_color,
                border_stops=args.border_stops,
                border_width=args.border_width,
                ink_color=args.ink_color,
                bar_color=args.bar_color,
                left_brand=args.left_brand,
                center_title=args.center_title,
                center_sub=args.center_sub,
                right_mark=args.right_mark,
                footer_text=args.footer_text,
                out=args.out,
            )
        elif args.subcommand == "merch":
            res = render_merch(
                kind=args.kind,
                inp=args.inp,
                primary=args.primary,
                secondary=args.secondary,
                accent=args.accent,
                pattern=args.pattern,
                size=args.size,
                out=args.out,
            )
        elif args.subcommand == "card":
            res = render_card(
                kind=args.kind,
                width=args.width,
                height=args.height,
                primary=args.primary,
                secondary=args.secondary,
                accent=args.accent,
                ink=args.ink,
                title=args.title,
                tag=args.tag,
                subtitle=args.subtitle,
                image=args.image,
                shadow_color=args.shadow_color,
                out=args.out,
            )
        elif args.subcommand == "ornament":
            res = render_ornament(
                kind=args.kind,
                width=args.width,
                height=args.height,
                primary=args.primary,
                secondary=args.secondary,
                accent=args.accent,
                ink=args.ink,
                layer=args.layer,
                text=getattr(args, "text", ""),
                seed=args.seed,
                out=args.out,
            )
        else:
            raise ValueError(f"Unsupported subcommand: {args.subcommand!r}")
        return emit_json(res, code=0)
    except (ValueError, FileNotFoundError, OSError) as exc:
        return emit_json(
            {
                "ok": False,
                "error": str(exc),
                "hint": f"Verify arguments for `{args.subcommand}` using `--help`.",
            },
            code=1,
        )


if __name__ == "__main__":
    raise SystemExit(main())
