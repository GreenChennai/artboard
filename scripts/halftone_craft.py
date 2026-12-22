#!/usr/bin/env python3
"""Artboard V2.3.1 — 多色纯平波普半调小球构成引擎（Halftone Craft R10）.

全引擎统一「纯平波普球（Pop Flat）」：每个小球都是纯单色实心 <circle fill="#RRGGBB"/>，
绝不输出径向球体渐变 / 晶透高光晶点 / 伪 3D 珠光感。用错位印刷网角的纯平圆点构成飘逸丝带、
蝴蝶结、星芒、双轨星环、爱心（普通造型支持 1–4 屏），或把任意透明/白底 PNG 道具分解成
3–5 色 CIELAB K-Means 半调球网屏（素材类硬性最低 3 屏）。纯离线 numpy + PIL + 纯矢量 SVG；
可选透明高清 PNG；联动 acg_color.py 4 套 PCCS 权威色盘。

R10 半调强弱表现力分层（`--role secondary|hero`，默认 `auto`）：
  ≤3 屏 = 弱表现（无 0° 深色阴影结构层）→ `secondary-subtle`，适合标题底纹/背景氛围/次要装饰；
  ≥4 屏 = 强表现（含 0° 深色阴影结构层，体积感跃升）→ `hero-strong`，适合主要/主次要道具与视觉焦点。

用法:
  python scripts/halftone_craft.py preset --kind halftone_ribbon --theme pccs_cherry_tea \\
      --screens 3 --out ribbon.svg [--png ribbon.png]
  python scripts/halftone_craft.py preset --kind halftone_bow --theme pccs_astral_violet \\
      --role hero --out bow_hero.svg
  python scripts/halftone_craft.py from-image --input assets/ornaments/prop_bow_red.png \\
      --theme auto --screens 4 --out bow_halftone.svg
  python scripts/halftone_craft.py from-image --input assets/ornaments/prop_bow_red.png \\
      --role secondary --out bow_bg.svg
  python scripts/halftone_craft.py list-presets
"""
from __future__ import annotations

import argparse
import colorsys
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
ROOT = Path(__file__).resolve().parent.parent

import _cli_contract as contract  # noqa: E402
import acg_color  # noqa: E402

ENGINE_VERSION = "v2.3.1-r10"
PRESET_KINDS = ("halftone_ribbon", "halftone_bow", "halftone_star_burst",
                "halftone_orbit", "halftone_heart")
# R9: unified Pop Flat — every ball is a pure solid <circle fill="#RRGGBB"/>.
SCREEN_ANGLES: Dict[str, float] = {
    "primary": 15.0, "secondary": 75.0, "highlight": 45.0,
    "shadow": 0.0, "accent": 30.0,
}
DEFAULT_ANGLES = SCREEN_ANGLES
SCREEN_ORDER = ("primary", "secondary", "highlight", "shadow", "accent")
SCREEN_ORDERS = {
    1: ("primary",),
    2: ("primary", "secondary"),
    3: ("primary", "secondary", "highlight"),
    4: ("primary", "secondary", "highlight", "shadow"),
    5: ("primary", "secondary", "highlight", "shadow", "accent"),
}
PRESET_SCREENS = (1, 2, 3, 4)
ASSET_SCREENS = (3, 4, 5)
ASSET_MIN_SCREENS = 3
STYLE_POP = "pop"
STYLE_TOKEN_POP = "pop-flat"
LEGACY_STYLE_ALIASES = {"glossy": "pop"}

# R10 — colour-tier expressiveness law:
#   screens <= 3 (no 0° dark shadow structural screen) -> weak / secondary-subtle (backdrops, ambience)
#   screens >= 4 (+ 0° shadow layer, instant 3-D volume) -> strong / hero-strong (main props, focal points)
ROLE_AUTO = "auto"
ROLE_SECONDARY = "secondary"
ROLE_HERO = "hero"
ROLE_CHOICES = (ROLE_AUTO, ROLE_SECONDARY, ROLE_HERO)
ROLE_TOKENS = {ROLE_SECONDARY: "secondary-subtle", ROLE_HERO: "hero-strong"}
ROLE_TIERS = {ROLE_SECONDARY: "weak", ROLE_HERO: "strong"}
ROLE_MAX_SECONDARY_SCREENS = 3
ROLE_MIN_HERO_SCREENS = 4
ROLE_DEFAULT_SCREENS = {ROLE_SECONDARY: 3, ROLE_HERO: 4}

# RGB channel separation for the 4 authoritative PCCS themes (explicitly documented in the dispatch:
# cherry red + peach gold / mint teal + peach pink / astral violet + ice cyan + sakura pink /
# sky blue + strawberry pink).
PCCS_SCREEN_ROLES: Dict[str, Dict[str, str]] = {
    "pccs_cherry_tea": {"primary": "primary", "secondary": "gold", "highlight": "highlight",
                        "shadow": "shadow", "accent": "accent"},
    "pccs_peach_mint": {"primary": "primary", "secondary": "accent", "highlight": "highlight",
                        "shadow": "shadow", "accent": "gold"},
    "pccs_astral_violet": {"primary": "primary", "secondary": "secondary", "highlight": "accent",
                           "shadow": "shadow", "accent": "gold"},
    "pccs_sky_ribbon": {"primary": "primary", "secondary": "accent", "highlight": "highlight",
                        "shadow": "shadow", "accent": "gold"},
}
GENERIC_SCREEN_ROLES: Dict[str, str] = {"primary": "primary", "secondary": "accent", "highlight": "highlight",
                                        "shadow": "shadow", "accent": "gold"}


class HalftoneError(ValueError):
    """Structured error carrying a machine-readable code + optional hint."""

    def __init__(self, code: str, detail: str = "", hint: str = ""):
        self.code = str(code)
        self.hint = str(hint or "")
        text = f"{self.code}: {detail}" if detail else self.code
        super().__init__(text)


def _screen_slots(screens: int) -> Tuple[str, ...]:
    return SCREEN_ORDERS.get(int(screens), ())


def _normalize_style(style: Optional[str]) -> Tuple[str, str]:
    """R9: only Pop Flat is rendered; legacy `glossy` silently coerces to `pop`."""
    req = str(style or STYLE_POP).strip().lower()
    if req in ("pop", "pop-flat"):
        return STYLE_POP, ""
    if req == "glossy":
        return STYLE_POP, "glossy"
    raise HalftoneError("UNKNOWN_STYLE", f"style 必须为 pop（兼容别名 glossy 将自动降为纯平波普），收到 {style!r}")


def _normalize_role(role: Optional[str]) -> str:
    """R10: normalize `--role` to auto | secondary | hero."""
    req = str(role or ROLE_AUTO).strip().lower()
    if req in ("", ROLE_AUTO):
        return ROLE_AUTO
    if req in (ROLE_SECONDARY, ROLE_HERO):
        return req
    raise HalftoneError("UNKNOWN_ROLE", f"--role 仅支持 auto | secondary | hero，收到 {role!r}",
                        hint="secondary=弱表现（screens ≤ 3，无 0° 阴影层）；hero=强表现（screens ≥ 4，含 0° 阴影结构层）")


def _resolve_role_screens(role: str, screens: Optional[int], *, default_screens: int,
                          sec_range: str = "1|2|3", hero_range: str = "4") -> Tuple[int, str, str]:
    """Apply the R10 role screen lock and return (screens, effective_role, role_token)."""
    req = _normalize_role(role)
    if screens is None:
        screens = ROLE_DEFAULT_SCREENS[req] if req in ROLE_DEFAULT_SCREENS else int(default_screens)
    try:
        screens = int(screens)
    except (TypeError, ValueError):
        raise HalftoneError("BAD_SCREENS", f"无效的 --screens {screens!r}")
    if req == ROLE_SECONDARY and screens > ROLE_MAX_SECONDARY_SCREENS:
        raise HalftoneError(
            "ROLE_SCREENS_MISMATCH",
            f"--role secondary（弱表现·次要/背景元素）锁定 screens ≤ {ROLE_MAX_SECONDARY_SCREENS}，"
            f"绝不激活 0° 深色阴影结构层；收到 --screens {screens}",
            hint=f"请改用 --screens {sec_range}，或切换 --role hero 使用 --screens {hero_range} 强表现",
        )
    if req == ROLE_HERO and screens < ROLE_MIN_HERO_SCREENS:
        raise HalftoneError(
            "ROLE_SCREENS_MISMATCH",
            f"--role hero（强表现·主次要/主要物体）锁定 screens ≥ {ROLE_MIN_HERO_SCREENS}"
            f"（必须含 0° 深色阴影结构层）；收到 --screens {screens}",
            hint=f"请改用 --screens {hero_range}，或切换 --role secondary 使用 --screens {sec_range} 弱表现",
        )
    effective = req if req != ROLE_AUTO else (ROLE_SECONDARY if screens <= ROLE_MAX_SECONDARY_SCREENS else ROLE_HERO)
    return screens, effective, ROLE_TOKENS[effective]


def _role_result_fields(role_req: str, effective_role: str, role_token: str, active_slots: Sequence[str]) -> Dict[str, Any]:
    return {
        "role": effective_role,
        "role_requested": role_req,
        "role_token": role_token,
        "expressive_tier": ROLE_TIERS[effective_role],
        "shadow_layer_active": "shadow" in set(active_slots),
    }


SCHEMA = {
    "name": "halftone_craft.py",
    "version": ENGINE_VERSION,
    "description": "纯平波普半调小球构成引擎（Pop Flat）：纯单色实心圆点构成丝带/蝴蝶结/星芒/星环/爱心或转化任意 PNG 道具，输出纯 <circle> SVG + 可选透明 PNG。R10 新增 --role secondary|hero 半调强弱表现力分层（≤3 屏弱表现无阴影层 / ≥4 屏强表现含 0° 阴影结构层）。",
    "flags": ["--schema", "--example", "--brief"],
    "subcommands": {
        "preset": {
            "usage": "preset --kind <halftone_ribbon|halftone_bow|halftone_star_burst|halftone_orbit|halftone_heart> "
                     "--theme <pccs_theme|theme> [--style pop] [--role auto|secondary|hero] --out <svg> [--png <png>] "
                     "[--width 1000] [--height 600] [--screens 1|2|3|4] [--pitch N] [--backglow] [--seed N]",
            "args": {
                "--kind": "内置艺术造型", "--theme": "acg_color 主题（4 套 PCCS 或商业主题）",
                "--style": "唯一渲染形态 pop=纯平波普实心球（图标 pop-flat；旧别名 glossy 静默降级为 pop 并在 meta 记 style_coerced_from）",
                "--role": "R10 表现力档位：auto（默认，按 screens 自动判定）| secondary（弱表现，锁定 screens ≤3，无 0° 阴影层，输出 data-halftone-role=secondary-subtle）| hero（强表现，锁定 screens ≥4，含 0° 阴影结构层，输出 data-halftone-role=hero-strong）；冲突组合返回 ROLE_SCREENS_MISMATCH，未知值返回 UNKNOWN_ROLE",
                "--screens": "普通造型支持 1|2|3|4 套错位网角（1 色 15° / 2 色 15+75° / 3 色 15+75+45° / 4 色 15+75+45+0°，默认 3；--role hero 默认 4）",
                "--width/--height": "画布尺寸",
                "--pitch": "网屏点距 px（省略则按画布自动计算）",
                "--angle-primary/--angle-secondary/--angle-highlight/--angle-shadow/--angle-accent": "印刷网角，默认 15/75/45/0/30",
                "--backglow": "可选柔光底晕（背景光晕，非球体渐变）", "--png-scale": "PNG 超采样倍率（默认 2）",
            },
            "output": {"ok": "bool", "out": "str", "png": "str", "width": "int", "height": "int",
                       "style": "str", "style_token": "pop-flat", "style_coerced_from": "str(optional)",
                       "theme": "str", "ball_count": "int", "total_circles": "int", "glint_count": "0",
                       "role": "secondary|hero", "role_requested": "auto|secondary|hero",
                       "role_token": "secondary-subtle|hero-strong", "expressive_tier": "weak|strong",
                       "shadow_layer_active": "bool", "screens": "list", "palette": "object", "bytes": "int"},
        },
        "from-image": {
            "usage": "from-image --input <png> --out <svg> [--png <png>] [--theme auto|pccs_*] "
                     "[--style pop] [--role auto|secondary|hero] [--screens 3|4|5] [--width 860] [--height 0] [--pitch N]",
            "args": {"--input": "透明 PNG 或白底图", "--clean-bg": "auto|white|alpha",
                     "--theme": "auto=CIELAB K-Means 从图像提取真实色彩与明暗层次；或指定 acg_color 主题",
                     "--role": "R10 表现力档位：auto（默认）| secondary（锁定 screens ≤3，默认 3 色，无 0° 阴影层，data-halftone-role=secondary-subtle）| hero（锁定 screens ≥4，默认 4 色含 0° 阴影结构层，data-halftone-role=hero-strong）；冲突组合返回 ROLE_SCREENS_MISMATCH，未知值返回 UNKNOWN_ROLE",
                     "--screens": "素材类硬性最低 3 色网屏，支持 3|4|5（默认 4；<3 返回 BAD_SCREENS_FOR_ASSET；--role secondary 仅 3，--role hero 为 4|5）"},
            "output": {"ok": "bool", "out": "str", "ball_count": "int", "role": "secondary|hero",
                       "role_token": "secondary-subtle|hero-strong", "shadow_layer_active": "bool",
                       "screens": "list", "palette": "object"},
        },
        "list-presets": {"usage": "list-presets", "output": {"presets": "list", "pccs_themes": "list", "roles": "list"}},
    },
    "design": {
        "screen_angles_deg": dict(SCREEN_ANGLES),
        "radius_mapping": "r = pitch * (r_min_ratio + (r_max_ratio - r_min_ratio) * coverage^gamma)",
        "styles": [STYLE_POP],
        "legacy_style_aliases": dict(LEGACY_STYLE_ALIASES),
        "asset_min_screens": ASSET_MIN_SCREENS,
        "roles": list(ROLE_TOKENS.keys()),
        "role_tokens": dict(ROLE_TOKENS),
        "role_rules": {
            "secondary": {"max_screens": ROLE_MAX_SECONDARY_SCREENS, "tier": "weak", "token": ROLE_TOKENS[ROLE_SECONDARY],
                          "use": "弱表现：无 0° 深色阴影结构层，清透轻盈，适合背景底纹 / 次要氛围点缀"},
            "hero": {"min_screens": ROLE_MIN_HERO_SCREENS, "tier": "strong", "token": ROLE_TOKENS[ROLE_HERO],
                     "use": "强表现：含 0° 深色阴影结构层，体积感与对比度跃升，适合主要/主次要道具与视觉焦点"},
        },
        "vector_only": "SVG 仅由纯单色实心 <circle> 与可选背景柔光 <defs> 构成，绝不使用球体径向渐变、晶点或位图/路径描摹",
    },
}

EXAMPLE = {
    "command": "python scripts/halftone_craft.py preset --kind halftone_ribbon --theme pccs_cherry_tea --screens 3 --out ribbon.svg",
    "examples": [
        "python scripts/halftone_craft.py preset --kind halftone_bow --theme pccs_astral_violet --screens 4 --out bow.svg --png bow.png",
        "python scripts/halftone_craft.py preset --kind halftone_bow --theme pccs_astral_violet --role hero --out bow_hero.svg",
        "python scripts/halftone_craft.py preset --kind halftone_orbit --theme pccs_sky_ribbon --screens 2 --out orbit.svg",
        "python scripts/halftone_craft.py preset --kind halftone_ribbon --theme pccs_peach_mint --screens 1 --out ribbon_mono.svg",
        "python scripts/halftone_craft.py preset --kind halftone_ribbon --theme pccs_peach_mint --role secondary --out ribbon_bg.svg",
        "python scripts/halftone_craft.py from-image --input assets/ornaments/prop_bow_red.png --theme auto --screens 4 --out bow_halftone.svg",
        "python scripts/halftone_craft.py from-image --input assets/ornaments/prop_bow_red.png --role secondary --out bow_bg.svg",
        "python scripts/halftone_craft.py list-presets",
    ],
}


# ---------------------------------------------------------------------------
# Color / geometry helpers
# ---------------------------------------------------------------------------
def _hex_rgb(c: str) -> Tuple[int, int, int]:
    try:
        return acg_color.hex_to_rgb(c)
    except Exception:
        return (128, 128, 128)


def _rgb_hex(rgb: Sequence[float]) -> str:
    return acg_color.rgb_to_hex((float(rgb[0]), float(rgb[1]), float(rgb[2])))


def _mix(c1: str, c2: str, t: float) -> str:
    return acg_color.mix_hex(c1, c2, t)


def _darken_same_hue(c: str, amount: float = 0.22) -> str:
    r, g, b = [v / 255.0 for v in _hex_rgb(c)]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    l2 = max(0.0, min(1.0, l * (1.0 - float(amount))))
    rr, gg, bb = colorsys.hls_to_rgb(h, l2, min(1.0, s * 1.03))
    return _rgb_hex((rr * 255.0, gg * 255.0, bb * 255.0))


def _hue_shift(c: str, deg: float) -> str:
    r, g, b = [v / 255.0 for v in _hex_rgb(c)]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    rr, gg, bb = colorsys.hls_to_rgb((h + float(deg) / 360.0) % 1.0, l, min(1.0, max(s, 0.35)))
    return _rgb_hex((rr * 255.0, gg * 255.0, bb * 255.0))


def _smoothstep(e0: float, e1: float, x):
    if abs(e1 - e0) < 1e-12:
        return (np.asarray(x) >= e1).astype(np.float32)
    t = np.clip((np.asarray(x, dtype=np.float32) - e0) / (e1 - e0), 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def _theme_screen_colors(theme: str, screens: int = 3) -> Tuple[Dict[str, str], Dict[str, Any]]:
    name = str(theme or "pccs_cherry_tea").strip()
    canonical = acg_color.canonical_theme(name)
    if canonical not in acg_color.ALL_TITLE_PALETTES:
        raise HalftoneError("UNKNOWN_THEME", f"{theme!r} 不在 acg_color 权威色盘内")
    pal = acg_color.resolve_palette(canonical)
    roles = PCCS_SCREEN_ROLES.get(canonical, GENERIC_SCREEN_ROLES)
    allc: Dict[str, str] = {}
    for slot in SCREEN_ORDER:
        token = roles.get(slot, slot)
        val = pal.get(token) or pal.get("primary") or "#FF6F95"
        allc[slot] = acg_color.normalize_hex(val)
    # Preserve the exact R8 three-channel values for the first three screens.
    if allc["secondary"] == allc["primary"]:
        allc["secondary"] = acg_color.normalize_hex(pal.get("secondary", _hue_shift(allc["primary"], 55.0)))
    if allc["highlight"] == allc["primary"] or allc["highlight"] == allc["secondary"]:
        cand = acg_color.normalize_hex(pal.get("highlight", "#FFFFFF"))
        if cand in (allc["primary"], allc["secondary"]):
            cand = _mix("#FFFFFF", allc["primary"], 0.12)
        allc["highlight"] = cand
    # Fourth (shadow 0°) and fifth (accent 30°) must stay visually distinct from earlier screens.
    def _too_close(c: str, others: Sequence[str], min_de: float = 12.0) -> bool:
        if c in others:
            return True
        for o in others:
            try:
                if acg_color.delta_e76(c, o) < min_de:
                    return True
            except Exception:
                pass
        return False

    if _too_close(allc["shadow"], [allc["primary"], allc["secondary"], allc["highlight"]], 12.0):
        deep_tok = "ink" if canonical == "pccs_cherry_tea" else "deep"
        cand = _mix(allc["primary"], acg_color.normalize_hex(pal.get(deep_tok, pal.get("deep", "#2A206A"))), 0.62)
        allc["shadow"] = acg_color.normalize_hex(cand)
        if _too_close(allc["shadow"], [allc["primary"], allc["secondary"], allc["highlight"]], 10.0):
            allc["shadow"] = _darken_same_hue(allc["primary"], 0.45)
    if _too_close(allc["accent"], [allc["primary"], allc["secondary"], allc["highlight"], allc["shadow"]], 10.0):
        cand = ""
        for tok in ("gold", "leaf", "mid", "outline", "deep"):
            v = pal.get(tok)
            if v:
                vv = acg_color.normalize_hex(v)
                if not _too_close(vv, [allc["primary"], allc["secondary"], allc["highlight"], allc["shadow"]], 10.0):
                    cand = vv
                    break
        if not cand:
            cand = _mix(_hue_shift(allc["primary"], 104.0), "#FFFFFF", 0.12)
        allc["accent"] = acg_color.normalize_hex(cand)
    active = _screen_slots(screens)
    if not active:
        raise HalftoneError("BAD_SCREENS", f"不支持的网屏数 {screens}")
    out = {slot: allc[slot] for slot in active}
    meta = {
        "requested": name, "canonical": canonical,
        "label": acg_color.ALL_TITLE_THEME_META.get(canonical, {}).get("label", canonical),
        "pccs": acg_color.ALL_TITLE_THEME_META.get(canonical, {}).get("pccs", ""),
        "tokens": {slot: roles.get(slot, slot) for slot in active},
    }
    return out, meta


def _derive_source_colors(rgba: np.ndarray, screens: int = 4) -> Tuple[Dict[str, str], Dict[str, Any]]:
    """R9: CIELAB K-Means source decomposition into 3–5 real color/tonal screen channels.

    Clusters the unquantized prop pixels in CIELAB (deterministic K-Means++), then selects:
      primary   = dominant chromatic anchor
      secondary = strongly represented contrasting-hue cluster
      highlight = brightest real source cluster (light side / wings / porcelain)
      shadow    = darkest real structural cluster (outline / deep folds)
      accent    = remaining chromatic cluster (fifth screen)
    Only the slots required by `screens` are returned (3: P/S/H, 4: +shadow, 5: +accent).
    """
    fg = rgba[..., 3] >= 64
    if not fg.any():
        raise HalftoneError("EMPTY_FOREGROUND", "输入图像无可分析的前景像素")
    rgb = rgba[..., :3][fg].reshape(-1, 3).astype(np.float64)
    if len(rgb) > 24000:
        rng = np.random.default_rng(11)
        rgb = rgb[rng.choice(len(rgb), size=24000, replace=False)]
    lab = acg_color._lab_array(rgb)
    n_unique = len(np.unique(np.round(rgb, 1), axis=0))
    k = min(8, max(6, int(screens) + 2), max(2, n_unique))
    # deterministic mini K-Means in CIELAB via shared helper
    import svg_vectorize as _sv  # type: ignore
    centers = _sv._lab_kmeans_centers(lab, k, seed=11, iterations=22, sample_limit=24000)
    assign = _sv._nearest_center_chunks(lab, centers)
    entries: List[Dict[str, Any]] = []
    hex_index: Dict[str, int] = {}
    for j in range(len(centers)):
        sel = assign == j
        area = int(sel.sum())
        if area == 0:
            continue
        mean_rgb = np.clip(np.round(rgb[sel].mean(axis=0)), 0, 255).astype(np.uint8)
        hx = _rgb_hex(mean_rgb)
        if hx in hex_index:
            entries[hex_index[hx]]["area"] += area
            continue
        m = acg_color.color_metrics(hx)
        hex_index[hx] = len(entries)
        entries.append({"idx": int(j), "hex": hx, "area": area, "ratio": area / max(1, len(assign)),
                        "L": m["L"], "C": m["chroma"], "hue": m["hue"]})
    if not entries:
        raise HalftoneError("EMPTY_PALETTE", "无法提取主色")
    for e in entries:
        e["ratio"] = e["area"] / max(1, sum(x["area"] for x in entries))

    def hdist(a: float, b: float) -> float:
        d = abs(a - b) % 360.0
        return min(d, 360.0 - d)

    def _safe_de(a: str, b: str) -> float:
        try:
            return float(acg_color.delta_e76(a, b))
        except Exception:
            return 100.0

    primary = max(entries, key=lambda e: e["area"] * (0.45 + min(e["C"], 80.0) / 80.0))
    primary_n = acg_color.normalize_hex(primary["hex"])

    # Secondary: strongly represented cluster with a different hue; otherwise complementary shift.
    sec_cands = [e for e in entries if e is not primary and e["ratio"] >= 0.015 and
                 hdist(e["hue"], primary["hue"]) >= 26.0 and e["L"] < 90.0]
    if sec_cands:
        secondary = max(sec_cands, key=lambda e: e["area"] * (0.5 + min(e["C"], 70.0) / 70.0))
        secondary_hex = secondary["hex"]
        secondary_src = "source-cluster"
    else:
        secondary_hex = _mix(_hue_shift(primary["hex"], 52.0), "#FFFFFF", 0.10)
        secondary_src = "derived-hue-shift"
    if hdist(acg_color.color_metrics(secondary_hex)["hue"], primary["hue"]) < 18.0 or _safe_de(secondary_hex, primary_n) < 12.0:
        secondary_hex = _mix(_hue_shift(primary["hex"], 58.0), "#FFFFFF", 0.10)
        secondary_src = "derived-hue-shift"
    secondary_n = acg_color.normalize_hex(secondary_hex)

    # Third channel (highlight): brightest real cluster, else luminous tint.
    light_cands = sorted([e for e in entries if e is not primary and e is not secondary and e["ratio"] >= 0.006],
                         key=lambda e: (-e["L"], -e["area"]))
    highlight = ""
    highlight_src = "derived-tint"
    for e in light_cands:
        if e["L"] > 62.0 and _safe_de(e["hex"], primary_n) >= 12.0 and _safe_de(e["hex"], secondary_n) >= 12.0:
            highlight = acg_color.normalize_hex(e["hex"])
            highlight_src = "source-light-cluster"
            break
    if not highlight:
        highlight = acg_color.normalize_hex(_mix(primary_n, "#FFFFFF", 0.72))
    if _safe_de(highlight, primary_n) < 16.0 and _safe_de(highlight, secondary_n) < 16.0:
        highlight = acg_color.normalize_hex(_mix(highlight, "#FFFFFF", 0.42))
        highlight_src = "derived-luminous-highlight"

    # Fourth channel (shadow): darkest real structural cluster, else deep same-hue shade.
    taken = {primary_n, secondary_n, highlight}
    dark_cands = sorted([e for e in entries if e is not primary and e is not secondary and e["ratio"] >= 0.006],
                        key=lambda e: (e["L"], -e["area"]))
    shadow = ""
    shadow_src = "derived-deep-shade"
    for e in dark_cands:
        hx = acg_color.normalize_hex(e["hex"])
        if e["L"] < 58.0 and min(_safe_de(hx, t) for t in taken) >= 12.0:
            shadow = hx
            shadow_src = "source-dark-cluster"
            break
    if not shadow:
        cand = _mix(primary_n, _darken_same_hue(primary_n, 0.62), 0.55)
        shadow = acg_color.normalize_hex(cand)
        if min(_safe_de(shadow, t) for t in taken) < 10.0:
            shadow = acg_color.normalize_hex(_darken_same_hue(primary_n, 0.46))

    # Fifth channel (accent): best remaining chromatic cluster, else derived distinct hue.
    taken4 = taken | {shadow}
    accent = ""
    accent_src = "derived-accent"
    rem = [e for e in entries if e is not primary and e is not secondary and e["ratio"] >= 0.004]
    rem = [e for e in rem if min(_safe_de(acg_color.normalize_hex(e["hex"]), t) for t in taken4) >= 12.0]
    if rem:
        accent_e = max(rem, key=lambda e: e["area"] * (0.4 + min(e["C"], 70.0) / 70.0))
        accent = acg_color.normalize_hex(accent_e["hex"])
        accent_src = "source-accent-cluster"
    else:
        accent = acg_color.normalize_hex(_mix(_hue_shift(primary_n, 104.0), "#FFFFFF", 0.15))
        if min(_safe_de(accent, t) for t in taken4) < 10.0:
            accent = acg_color.normalize_hex(_hue_shift(primary_n, 128.0))

    all_colors = {"primary": primary_n, "secondary": secondary_n, "highlight": highlight,
                  "shadow": shadow, "accent": accent}
    all_tokens = {"primary": "source-primary", "secondary": secondary_src,
                  "highlight": highlight_src, "shadow": shadow_src, "accent": accent_src}
    active = _screen_slots(screens)
    colors = {slot: all_colors[slot] for slot in active}
    meta = {
        "requested": "auto", "canonical": "auto", "label": "Auto source-adapted (CIELAB K-Means)",
        "pccs": "CIELAB K-Means 多色源分离",
        "tokens": {slot: all_tokens[slot] for slot in active},
        "kmeans_k": int(k),
        "source_clusters": [{k2: (round(v, 2) if isinstance(v, float) else v) for k2, v in e.items()}
                            for e in entries],
    }
    return colors, meta


# ---------------------------------------------------------------------------
# Rotated halftone ball screen sampler
# ---------------------------------------------------------------------------
def _bilinear_sample(field: np.ndarray, x: float, y: float) -> float:
    h, w = field.shape[:2]
    if x < 0 or y < 0 or x > w - 1 or y > h - 1:
        return 0.0
    x0 = int(math.floor(x)); y0 = int(math.floor(y))
    x1 = min(w - 1, x0 + 1); y1 = min(h - 1, y0 + 1)
    fx = x - x0; fy = y - y0
    v = (field[y0, x0] * (1 - fx) * (1 - fy) + field[y0, x1] * fx * (1 - fy) +
         field[y1, x0] * (1 - fx) * fy + field[y1, x1] * fx * fy)
    return float(v)


def sample_ball_screen(field: np.ndarray, angle_deg: float, pitch: float, *,
                       seed: int = 7, min_coverage: float = 0.055,
                       r_min_ratio: float = 0.11, r_max_ratio: float = 0.52,
                       gamma: float = 0.9, jitter: float = 0.035) -> List[Tuple[float, float, float, float]]:
    """Sample one rotated square lattice; coverage -> continuous circle radius.

    r = pitch * (r_min + (r_max - r_min) * coverage^gamma).  Larger/darker cores get full
    balls that touch naturally; light/edge zones shrink smoothly to zero. Angles avoid the
    0°/90° axis-aligned "grid" look and produce authentic overprint rosettes.
    """
    h, w = field.shape[:2]
    f = np.asarray(field, dtype=np.float32)
    try:
        import cv2
        f = cv2.GaussianBlur(f, (0, 0), max(0.45, pitch * 0.07))
    except Exception:
        pass
    theta = math.radians(float(angle_deg))
    ca, sa = math.cos(theta), math.sin(theta)
    cx, cy = w / 2.0, h / 2.0
    radius_cover = math.hypot(w, h) / 2.0 + pitch * 2.0
    n = int(math.ceil(radius_cover / pitch)) + 1
    rng = np.random.default_rng(int(seed) + int(round(angle_deg * 17)))
    dots: List[Tuple[float, float, float, float]] = []
    jit = float(jitter) * pitch
    for i in range(-n, n + 1):
        u = i * pitch
        for j in range(-n, n + 1):
            v = j * pitch
            x = cx + u * ca - v * sa
            y = cy + u * sa + v * ca
            if jit > 0:
                x += float(rng.uniform(-jit, jit))
                y += float(rng.uniform(-jit, jit))
            if x < 0 or x > w - 1 or y < 0 or y > h - 1:
                continue
            cov = _bilinear_sample(f, x, y)
            if cov < min_coverage:
                continue
            cov_c = min(1.0, max(0.0, cov))
            r = pitch * (r_min_ratio + (r_max_ratio - r_min_ratio) * (cov_c ** gamma))
            if r < 0.55:
                continue
            dots.append((x, y, r, cov_c))
    # Larger balls sit underneath, small peripheral pearls on top for crisp halftone texture.
    dots.sort(key=lambda d: (-d[2], round(d[1], 2), round(d[0], 2)))
    return dots


def _pitch_default(width: int, height: int, kind: str = "preset") -> float:
    if kind == "from-image":
        return round(max(6.5, min(width, height) / 58.0), 2)
    return round(max(7.5, min(width, height) / 48.0), 2)


# ---------------------------------------------------------------------------
# Coverage fields for built-in art presets
# ---------------------------------------------------------------------------
def _field_grid(width: int, height: int, fw: int = 420):
    """Normalized height-unit coordinates: x in [0, aspect], y in [0, 1]."""
    ar = float(width) / float(height)
    fw = int(max(180, min(int(fw), width * 2)))
    fh = int(max(120, round(fw / ar)))
    xs = (np.arange(fw, dtype=np.float32) + 0.5) / fw * ar
    ys = (np.arange(fh, dtype=np.float32) + 0.5) / fh
    X, Y = np.meshgrid(xs, ys)
    return X, Y, ar, fw, fh


def _resize_field(field: np.ndarray, width: int, height: int) -> np.ndarray:
    try:
        import cv2
        return cv2.resize(np.clip(field, 0, 1).astype(np.float32), (int(width), int(height)),
                          interpolation=cv2.INTER_LINEAR)
    except Exception:
        from PIL import Image as _I
        arr = np.asarray(_I.fromarray((np.clip(field, 0, 1) * 255).astype(np.uint8)).resize((int(width), int(height)), _I.Resampling.BILINEAR))
        return arr.astype(np.float32) / 255.0


def _rot_local(X, Y, cx: float, cy: float, ang_deg: float):
    th = math.radians(float(ang_deg))
    ca, sa = math.cos(th), math.sin(th)
    dx = X - cx; dy = Y - cy
    return dx * ca + dy * sa, -dx * sa + dy * ca


def _star_metric(X, Y, cx: float, cy: float, R: float, ang_deg: float, p: float = 0.56):
    u, v = _rot_local(X, Y, cx, cy, ang_deg)
    q = (np.abs(u / max(R, 1e-4)) ** p + np.abs(v / max(R, 1e-4)) ** p) ** (1.0 / p)
    return q, u, v


def _fields_ribbon(width: int, height: int) -> Dict[str, np.ndarray]:
    X, Y, ar, fw, fh = _field_grid(width, height, fw=420)
    n = 260
    t = np.linspace(0.0, 1.0, n, dtype=np.float64)
    cx = ar * (0.015 + 0.97 * t)
    cy = 0.50 + 0.215 * np.sin(2 * math.pi * (0.93 * t + 0.035)) + 0.040 * np.sin(2 * math.pi * 1.86 * t + 0.9)
    hw = (0.090 + 0.052 * np.sin(2 * math.pi * (0.86 * t) + 0.35)
          + 0.020 * np.sin(2 * math.pi * (2.05 * t) + 1.15))
    hw *= 0.66 + 0.34 * (_smoothstep(0.0, 0.18, t) * (1.0 - _smoothstep(0.82, 1.0, t)))
    # Distance to sampled centerline (field grid ~420px wide, 260 samples -> fast vectorized argmin).
    dx = X[..., None] - cx[None, None, :].astype(np.float32)
    dy = Y[..., None] - cy[None, None, :].astype(np.float32)
    idx = (dx * dx + dy * dy).argmin(axis=-1)
    flat = idx.ravel()
    px = cx[flat].reshape(X.shape).astype(np.float32)
    py = cy[flat].reshape(X.shape).astype(np.float32)
    ts = t[flat].reshape(X.shape).astype(np.float32)
    tw = hw[flat].reshape(X.shape).astype(np.float32)
    tx = np.gradient(cx, t); ty = np.gradient(cy, t)
    txv = tx[flat].reshape(X.shape).astype(np.float32)
    tyv = ty[flat].reshape(X.shape).astype(np.float32)
    tnorm = np.sqrt(txv * txv + tyv * tyv) + 1e-6
    nx = -tyv / tnorm
    ny = txv / tnorm
    s = ((X - px) * nx + (Y - py) * ny) / np.maximum(tw, 1e-4)  # -1..1 across the flowing band
    ds = np.abs(s)
    # Soft, organic edge: core ~0.68 full; 0.68..1.04 shrinks to pearls then dissolves.
    body = 1.0 - _smoothstep(0.64, 1.04, ds)
    ends = _smoothstep(0.0, 0.045, ts) * (1.0 - _smoothstep(0.955, 1.0, ts))
    body *= 0.32 + 0.68 * ends
    # Sweeping silk folds: secondary & highlight ride phase-shifted ribbons through the body.
    w1 = 0.5 + 0.5 * np.cos(2 * math.pi * (1.55 * ts - 0.56 * s) + 0.35).astype(np.float32)
    w2 = 0.5 + 0.5 * np.cos(2 * math.pi * (1.86 * ts + 0.66 * s) + 1.45).astype(np.float32)
    shadow = np.clip((s + 1.0) * 0.5, 0.0, 1.0)
    primary = body * (0.62 + 0.37 * (shadow ** 1.15) + 0.07 * (1.0 - w1))
    secondary = body * (0.10 + 0.90 * _smoothstep(0.43, 0.86, w1)) * (0.80 + 0.20 * (1.0 - ds))
    hi_ridge = _smoothstep(0.66, 0.93, w2) * (0.52 + 0.48 * (1.0 - ds))
    hi_skin = 0.34 * np.exp(-((ds - 0.86) / 0.065) ** 2) * _smoothstep(0.30, 0.82, 0.5 + 0.5 * np.cos(2 * math.pi * 1.25 * ts + 0.6))
    highlight = body * np.clip(0.92 * hi_ridge + hi_skin, 0.0, 1.0)
    # A softer far-side echo ribbon adds depth (still made only of shrinking pearls, never a hard pipe).
    cx2 = ar * (0.02 + 0.96 * t)
    cy2 = 0.51 + 0.17 * np.sin(2 * math.pi * (0.90 * t + 0.20) + 2.30)
    hw2 = 0.068 + 0.020 * np.sin(math.pi * t)
    d2x = X[..., None] - cx2[None, None, :].astype(np.float32)
    d2y = Y[..., None] - cy2[None, None, :].astype(np.float32)
    idx2 = (d2x * d2x + d2y * d2y).argmin(axis=-1)
    f2 = idx2.ravel()
    px2 = cx2[f2].reshape(X.shape); py2 = cy2[f2].reshape(X.shape)
    ts2 = t[f2].reshape(X.shape); hwv2 = hw2[f2].reshape(X.shape)
    tx2 = np.gradient(cx2, t)[f2].reshape(X.shape); ty2 = np.gradient(cy2, t)[f2].reshape(X.shape)
    tn2 = np.sqrt(tx2 * tx2 + ty2 * ty2) + 1e-6
    s2 = ((X - px2) * (-ty2 / tn2) + (Y - py2) * (tx2 / tn2)) / np.maximum(hwv2, 1e-4)
    echo_body = 1.0 - _smoothstep(0.45, 1.06, np.abs(s2))
    echo = echo_body * (0.30 + 0.20 * (0.5 + 0.5 * np.cos(2 * math.pi * 1.35 * ts2 - 0.55 * s2 + 0.6)))
    echo *= _smoothstep(0.03, 0.16, ts2) * (1.0 - _smoothstep(0.84, 0.97, ts2))
    # Keep echo behind the main body; it only glows through where the main ribbon is thin.
    secondary = np.clip(np.maximum(secondary, echo * (1.0 - 0.80 * body)), 0.0, 1.0)
    return {"primary": np.clip(primary, 0, 1), "secondary": np.clip(secondary, 0, 1),
            "highlight": np.clip(highlight, 0, 1)}


def _poly_ellipse(cx: float, cy: float, rx: float, ry: float, ang_deg: float, n: int = 72):
    th = math.radians(ang_deg)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x = rx * math.cos(a); y = ry * math.sin(a)
        pts.append((cx + x * math.cos(th) - y * math.sin(th), cy + x * math.sin(th) + y * math.cos(th)))
    return pts


def _tail_polygon(p0, p1, p2, base_hw: float, bulge_hw: float, notch_depth: float, n: int = 36):
    P0 = np.asarray(p0, float); P1 = np.asarray(p1, float); P2 = np.asarray(p2, float)
    ts = np.linspace(0.0, 1.0, n)
    pts = []
    lefts = []; rights = []
    for t in ts:
        c = (1 - t) ** 2 * P0 + 2 * (1 - t) * t * P1 + t * t * P2
        d = 2 * (1 - t) * (P1 - P0) + 2 * t * (P2 - P1)
        dn = np.linalg.norm(d)
        if dn < 1e-9:
            d = P2 - P0; dn = np.linalg.norm(d) + 1e-9
        tx, ty = d / dn
        nx, ny = -ty, tx
        hw = base_hw + bulge_hw * (math.sin(math.pi * t) ** 0.75) + 0.020 * t
        lefts.append((c[0] + nx * hw, c[1] + ny * hw))
        rights.append((c[0] - nx * hw, c[1] - ny * hw))
    # Swallowtail V notch pulled back along the curve at t=1.
    end_c = P2
    end_t = (P2 - P1) / (np.linalg.norm(P2 - P1) + 1e-9)
    notch = (end_c[0] - end_t[0] * notch_depth, end_c[1] - end_t[1] * notch_depth)
    return lefts + [notch] + rights[::-1]


def _draw_mask(fw: int, fh: int, ar: float, draw_fn, ss: int = 2) -> np.ndarray:
    Wss, Hss = fw * ss, fh * ss
    im = Image.new("L", (Wss, Hss), 0)
    dr = ImageDraw.Draw(im)

    def to_px(x: float, y: float) -> Tuple[float, float]:
        return (x / ar * Wss, y * Hss)
    draw_fn(dr, to_px)
    im = im.resize((fw, fh), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def _mask_support(mask: np.ndarray) -> Tuple[np.ndarray, np.ndarray, float]:
    import cv2
    u8 = (np.clip(mask, 0, 1) > 0.5).astype(np.uint8)
    dt = cv2.distanceTransform(u8, cv2.DIST_L2, 5)
    max_dt = float(dt.max()) if dt.size else 1.0
    return u8, dt, max(1.0, max_dt)


def _petal_polygon(p0, p1, p2, base_hw: float, bulge_hw: float, power: float = 0.82, n: int = 44):
    """Rounded leaf/petal band along a quadratic curve (pinched root -> full body -> rounded tip)."""
    P0 = np.asarray(p0, float); P1 = np.asarray(p1, float); P2 = np.asarray(p2, float)
    ts = np.linspace(0.0, 1.0, n)
    lefts = []; rights = []
    for t in ts:
        c = (1 - t) ** 2 * P0 + 2 * (1 - t) * t * P1 + t * t * P2
        d = 2 * (1 - t) * (P1 - P0) + 2 * t * (P2 - P1)
        dn = np.linalg.norm(d)
        if dn < 1e-9:
            d = P2 - P0; dn = np.linalg.norm(d) + 1e-9
        tx, ty = d / dn
        nx, ny = -ty, tx
        hw = base_hw + bulge_hw * (math.sin(math.pi * (t ** power)) ** 0.82)
        lefts.append((c[0] + nx * hw, c[1] + ny * hw))
        rights.append((c[0] - nx * hw, c[1] - ny * hw))
    return lefts + rights[::-1]


def _loop_polygon(p0, p1, p2, root_hw: float, bulge_hw: float, cap_circle_n: int = 40, n: int = 44):
    """Bow loop silhouette: pinched root at the knot, swelling to a broad rounded outer lobe."""
    P0 = np.asarray(p0, float); P1 = np.asarray(p1, float); P2 = np.asarray(p2, float)
    ts = np.linspace(0.0, 1.0, n)
    lefts = []; rights = []
    for t in ts:
        c = (1 - t) ** 2 * P0 + 2 * (1 - t) * t * P1 + t * t * P2
        d = 2 * (1 - t) * (P1 - P0) + 2 * t * (P2 - P1)
        dn = np.linalg.norm(d)
        if dn < 1e-9:
            d = P2 - P0; dn = np.linalg.norm(d) + 1e-9
        tx, ty = d / dn
        nx, ny = -ty, tx
        hw = root_hw + bulge_hw * (t ** 0.56) * (1.0 - 0.34 * (t ** 4))
        lefts.append((c[0] + nx * hw, c[1] + ny * hw))
        rights.append((c[0] - nx * hw, c[1] - ny * hw))
    return lefts + rights[::-1], (float(P2[0]), float(P2[1]), float(root_hw + bulge_hw * 0.66))


def _fields_bow(width: int, height: int) -> Dict[str, np.ndarray]:
    import cv2
    X, Y, ar, fw, fh = _field_grid(width, height, fw=440)
    cx, cy = ar / 2.0, 0.475

    def draw_loops(dr, to_px):
        for sign in (-1.0, 1.0):
            # lower ruffle behind the main loop
            poly, cap = _loop_polygon((cx + sign * 0.030, cy + 0.045), (cx + sign * 0.23, cy + 0.195),
                                      (cx + sign * 0.44, cy + 0.140), 0.020, 0.078)
            dr.polygon([to_px(x, y) for x, y in poly], fill=255)
            cxp, cyp = to_px(cap[0], cap[1]); rrx = cap[2] / ar * (fw * 2); rry = cap[2] * (fh * 2)
            dr.ellipse((cxp - rrx, cyp - rry, cxp + rrx, cyp + rry), fill=255)
            # main upper loop — pinched at knot, broad rounded outer lobe
            poly, cap = _loop_polygon((cx + sign * 0.028, cy + 0.005), (cx + sign * 0.245, cy - 0.245),
                                      (cx + sign * 0.525, cy - 0.005), 0.022, 0.150)
            dr.polygon([to_px(x, y) for x, y in poly], fill=255)
            cxp, cyp = to_px(cap[0], cap[1]); rrx = cap[2] / ar * (fw * 2); rry = cap[2] * (fh * 2)
            dr.ellipse((cxp - rrx, cyp - rry, cxp + rrx, cyp + rry), fill=255)

    def draw_tails(dr, to_px):
        for sign in (-1.0, 1.0):
            p0 = (cx + sign * 0.046, cy + 0.070)
            p1 = (cx + sign * 0.095, 0.695)
            p2 = (cx + sign * 0.300, 0.925)
            poly = _tail_polygon(p0, p1, p2, 0.036, 0.050, 0.098)
            dr.polygon([to_px(x, y) for x, y in poly], fill=255)

    def draw_knot(dr, to_px):
        pts = _poly_ellipse(cx, cy + 0.018, 0.074, 0.104, 2.0, n=56)
        dr.polygon([to_px(x, y) for x, y in pts], fill=255)

    def draw_holes(dr, to_px):
        for sign in (-1.0, 1.0):
            # almond loop opening near the outer lobe: instantly reads as a ribbon bow
            pts = _poly_ellipse(cx + sign * 0.355, cy - 0.012, 0.072, 0.033, sign * 16.0, n=48)
            dr.polygon([to_px(x, y) for x, y in pts], fill=255)

    def draw_body(dr, to_px):
        draw_tails(dr, to_px)
        draw_loops(dr, to_px)
        draw_knot(dr, to_px)

    def draw_folds(dr, to_px):
        for sign in (-1.0, 1.0):
            # gather crease radiating from knot into the loop
            pts = _poly_ellipse(cx + sign * 0.115, cy + 0.028, 0.100, 0.050, sign * 24.0, n=36)
            dr.polygon([to_px(x, y) for x, y in pts], fill=225)
            # lower ruffle shadow
            poly, cap = _loop_polygon((cx + sign * 0.040, cy + 0.075), (cx + sign * 0.23, cy + 0.215),
                                      (cx + sign * 0.43, cy + 0.170), 0.016, 0.060)
            dr.polygon([to_px(x, y) for x, y in poly], fill=160)
            # tail inner crease / return face
            pts2 = _poly_ellipse(cx + sign * 0.200, 0.745, 0.048, 0.130, -sign * 24.0, n=36)
            dr.polygon([to_px(x, y) for x, y in pts2], fill=150)

    body = _draw_mask(fw, fh, ar, draw_body)
    holes = (_draw_mask(fw, fh, ar, draw_holes) > 0.5).astype(np.float32)
    body = np.clip(body - holes, 0.0, 1.0)
    fold = cv2.GaussianBlur(_draw_mask(fw, fh, ar, draw_folds), (0, 0), 1.8)
    knot = cv2.GaussianBlur(_draw_mask(fw, fh, ar, draw_knot), (0, 0), 1.0)
    _, dt, max_dt = _mask_support(body)
    dt_n = dt / max_dt
    _, dt_knot, max_knot = _mask_support(knot)
    knot_mask = (knot > 0.45).astype(np.float32)
    edge_w = max(5.0, fh * 0.052)
    edge = _smoothstep(0.0, edge_w, dt)
    lower_right = _smoothstep(-0.10, 0.62, 0.68 * (Y - cy) + 0.22 * (X - cx) / max(1e-3, ar) * 2.0 + 0.10)
    loop_l = np.exp(-(((X - (cx - 0.335)) / 0.235) ** 2 + ((Y - (cy - 0.045)) / 0.145) ** 2))
    loop_r = np.exp(-(((X - (cx + 0.335)) / 0.235) ** 2 + ((Y - (cy - 0.045)) / 0.145) ** 2))
    volume = np.clip(0.55 * (loop_l + loop_r), 0.0, 1.0)
    # crease around knot and vertical pinch line make the knot read as a separate cinched band
    knot_ring = knot_mask * np.exp(-((dt_knot - edge_w * 0.55) / max(1.0, edge_w * 0.45)) ** 2)
    knot_crease = knot_mask * np.exp(-((X - cx) / 0.011) ** 2) * 0.55
    primary = edge * np.clip(0.60 + 0.28 * lower_right + 0.16 * volume + 0.10 * (1.0 - fold) + 0.08 * knot, 0.0, 1.0)
    primary *= (1.0 - 0.16 * knot_ring)
    secondary = edge * np.clip(0.95 * fold + 0.68 * (lower_right ** 1.30) + 0.22 * (1.0 - volume) * lower_right
                              + 0.58 * knot_ring + knot_crease, 0.0, 1.0)
    secondary *= (0.88 + 0.12 * knot)
    # highlights: upper-left rim light + two glossy oval glints + knot top light
    rim = np.exp(-((dt - edge_w * 0.64) / max(1.0, edge_w * 0.30)) ** 2)
    light_side = 1.0 - _smoothstep(0.28, 0.80, lower_right)
    glint_l = np.exp(-((((X - (cx - 0.360)) / 0.150) ** 2) + (((Y - (cy - 0.105)) / 0.050) ** 2)))
    glint_r = np.exp(-((((X - (cx + 0.360)) / 0.150) ** 2) + (((Y - (cy - 0.105)) / 0.050) ** 2)))
    glint_k = np.exp(-((((X - (cx - 0.022)) / 0.034) ** 2) + (((Y - (cy - 0.028)) / 0.028) ** 2)))
    highlight = edge * np.clip(0.68 * rim * light_side + 0.96 * glint_l + 0.96 * glint_r + 0.92 * glint_k, 0.0, 1.0)
    return {"primary": np.clip(primary, 0, 1), "secondary": np.clip(secondary, 0, 1),
            "highlight": np.clip(highlight, 0, 1)}


def _fields_star_burst(width: int, height: int) -> Dict[str, np.ndarray]:
    X, Y, ar, fw, fh = _field_grid(width, height, fw=420)
    cx, cy = ar / 2.0, 0.50
    # (center_x, center_y, R, rotation, presence)
    stars = [
        (cx - 0.03 * ar, 0.49, 0.335, -8.0),
        (cx + 0.29 * ar, 0.285, 0.175, 12.0),
        (cx - 0.30 * ar, 0.735, 0.125, -17.0),
        (cx + 0.31 * ar, 0.77, 0.070, 8.0),
        (cx - 0.33 * ar, 0.25, 0.060, 14.0),
    ]
    primary = np.zeros_like(X, dtype=np.float32)
    secondary = np.zeros_like(X, dtype=np.float32)
    highlight = np.zeros_like(X, dtype=np.float32)
    for idx, (sx, sy, R, ang) in enumerate(stars):
        q, u, v = _star_metric(X, Y, sx, sy, R, ang, p=0.56)
        body = 1.0 - _smoothstep(0.70, 1.035, q)
        core = 1.0 - 0.24 * np.clip(q, 0, 1) ** 0.85
        # local shade direction (rotated with the star): lower-right facet
        th = math.radians(ang)
        shade_coord = (u * math.cos(th) + v * math.sin(th)) * 0.48 + (-u * math.sin(th) + v * math.cos(th)) * 0.88
        shade = _smoothstep(-0.06 * R, 0.30 * R, shade_coord)
        p_field = body * core * (0.66 + 0.34 * (1.0 - shade))
        s_field = body * shade * (0.50 + 0.42 * (1.0 - np.clip(q, 0, 1) ** 1.2))
        # offset inner four-point star as facet glint
        gx = sx - math.cos(th) * 0.14 * R + math.sin(th) * 0.12 * R
        gy = sy - math.sin(th) * 0.14 * R - math.cos(th) * 0.12 * R
        qh, _, _ = _star_metric(X, Y, gx, gy, R * 0.60, ang + 9.0, p=0.62)
        h_field = (1.0 - _smoothstep(0.55, 1.03, qh)) * (0.72 + 0.28 * (1.0 - np.clip(qh, 0, 1)))
        primary = np.maximum(primary, p_field)
        secondary = np.maximum(secondary, s_field)
        highlight = np.maximum(highlight, h_field * (0.92 if idx == 0 else 0.82))
    # thin dust ring / satellite mini-stars are covered by the two smallest stars above
    return {"primary": np.clip(primary, 0, 1), "secondary": np.clip(secondary, 0, 1),
            "highlight": np.clip(highlight, 0, 1)}


def _fields_orbit(width: int, height: int) -> Dict[str, np.ndarray]:
    X, Y, ar, fw, fh = _field_grid(width, height, fw=440)
    cx, cy = ar / 2.0, 0.50
    # Track 1 (primary): wide tilted ellipse
    rx1, ry1, rot1 = 0.405 * ar, 0.285, -11.0
    u1, v1 = _rot_local(X, Y, cx, cy, rot1)
    e1 = np.sqrt((u1 / rx1) ** 2 + (v1 / ry1) ** 2) + 1e-6
    th1 = np.arctan2(v1 / ry1, u1 / rx1)
    mod1 = 0.58 + 0.38 * (0.5 + 0.5 * np.cos(th1 - 0.35))
    ring1 = np.exp(-((e1 - 1.0) / 0.070) ** 2)
    ring1_inner = np.exp(-((e1 - 0.908) / 0.036) ** 2)
    # Track 2 (secondary): narrower counter-tilted ellipse
    rx2, ry2, rot2 = 0.300 * ar, 0.355, 27.0
    u2, v2 = _rot_local(X, Y, cx, cy, rot2)
    e2 = np.sqrt((u2 / rx2) ** 2 + (v2 / ry2) ** 2) + 1e-6
    th2 = np.arctan2(v2 / ry2, u2 / rx2)
    mod2 = 0.56 + 0.40 * (0.5 + 0.5 * np.cos(th2 - 2.30))
    ring2 = np.exp(-((e2 - 1.0) / 0.075) ** 2)
    # center and node stars (four-point superellipse)
    stars = [(cx - 0.015 * ar, cy - 0.035, 0.165, 6.0), (cx + 0.385 * ar, cy - 0.19, 0.055, -10.0),
             (cx - 0.39 * ar, cy + 0.235, 0.048, 12.0), (cx + 0.115 * ar, cy + 0.30, 0.042, 4.0)]
    star_p = np.zeros_like(X, dtype=np.float32)
    star_h = np.zeros_like(X, dtype=np.float32)
    for j, (sx, sy, R, ang) in enumerate(stars):
        q, _, _ = _star_metric(X, Y, sx, sy, R, ang, p=0.58)
        body = 1.0 - _smoothstep(0.68, 1.04, q)
        star_p = np.maximum(star_p, body * (0.75 if j == 0 else 0.62))
        qh, _, _ = _star_metric(X, Y, sx - 0.018, sy - 0.020, R * 0.58, ang + 8.0, p=0.64)
        star_h = np.maximum(star_h, 1.0 - _smoothstep(0.55, 1.03, qh))
    # orbiting beads: modulate track density near 4 nodes
    beads1 = np.zeros_like(X, dtype=np.float32)
    for ang_bead in (0.62, 2.38, 4.10):
        bx = cx + rx1 * math.cos(ang_bead) * math.cos(math.radians(rot1)) - ry1 * math.sin(ang_bead) * math.sin(math.radians(rot1))
        by = cy + rx1 * math.cos(ang_bead) * math.sin(math.radians(rot1)) + ry1 * math.sin(ang_bead) * math.cos(math.radians(rot1))
        beads1 = np.maximum(beads1, np.exp(-(((X - bx) ** 2 + (Y - by) ** 2) / (0.030 ** 2))))
    primary = np.clip(ring1 * mod1 + 0.42 * beads1 + 0.82 * star_p, 0.0, 1.0)
    secondary = np.clip(ring2 * mod2 * 0.95 + 0.14 * ring1 * (1.0 - np.clip(e1 - 0.92, 0, 1) * 4.0).clip(0, 1), 0.0, 1.0)
    highlight = np.clip(0.86 * ring1_inner * (0.35 + 0.65 * (0.5 + 0.5 * np.cos(th1 + 2.0)))
                        + 0.72 * ring2 * _smoothstep(0.45, 0.92, 0.5 + 0.5 * np.cos(th2 - 2.55))
                        + 0.90 * star_h, 0.0, 1.0)
    return {"primary": primary, "secondary": secondary, "highlight": highlight}


def _fields_heart(width: int, height: int) -> Dict[str, np.ndarray]:
    import cv2
    X, Y, ar, fw, fh = _field_grid(width, height, fw=420)
    cx, cy = ar / 2.0, 0.485
    scale = 0.355
    u, v = _rot_local(X, Y, cx, cy, -7.0)
    hx = u / scale
    hy = -v / scale  # image y down -> heart y up
    f = (hx * hx + hy * hy - 1.0) ** 3 - hx * hx * (hy ** 3)
    mask = (f <= 0.0).astype(np.float32)
    # Smooth the implicit mask & build interior distance for rounded 3D edge falloff.
    mask = cv2.GaussianBlur(mask, (0, 0), 1.0)
    _, dt, max_dt = _mask_support(mask)
    dt_n = dt / max_dt
    edge_w = max(5.0, fh * 0.060)
    edge = _smoothstep(0.0, edge_w, dt)
    lower_right = _smoothstep(-0.20, 0.62, 0.60 * (u / scale) + 0.82 * (v / scale) + 0.10)
    upper_left = 1.0 - lower_right
    primary = edge * (0.63 + 0.34 * upper_left + 0.09 * (1.0 - dt_n))
    secondary = edge * (0.88 * (lower_right ** 1.25) + 0.12 * (1.0 - dt_n)) * (0.62 + 0.38 * _smoothstep(0.02, 0.20, dt_n))
    # Glossy crescent on upper-left lobe + rim glint
    gx = (u / scale + 0.36); gy = (v / scale + 0.42)
    glint = np.exp(-((gx / 0.38) ** 2 + (gy / 0.17) ** 2))
    rim = np.exp(-((dt - edge_w * 0.62) / max(1.0, edge_w * 0.30)) ** 2)
    glint2 = np.exp(-(((u / scale + 0.60) / 0.065) ** 2 + ((v / scale + 0.32) / 0.18) ** 2)) * 0.72
    highlight = edge * np.clip(0.98 * glint + 0.78 * rim * _smoothstep(0.28, 0.78, upper_left) + glint2, 0.0, 1.0)
    return {"primary": np.clip(primary, 0, 1), "secondary": np.clip(secondary, 0, 1),
            "highlight": np.clip(highlight, 0, 1)}


PRESET_FIELD_BUILDERS = {
    "halftone_ribbon": _fields_ribbon,
    "halftone_bow": _fields_bow,
    "halftone_star_burst": _fields_star_burst,
    "halftone_orbit": _fields_orbit,
    "halftone_heart": _fields_heart,
}


def build_preset_fields(kind: str, width: int, height: int, screens: int = 3) -> Dict[str, np.ndarray]:
    if kind not in PRESET_FIELD_BUILDERS:
        raise ValueError(f"unknown preset kind: {kind}")
    screens = int(screens)
    if screens not in PRESET_SCREENS:
        raise HalftoneError("BAD_SCREENS", f"普通造型 --screens 仅支持 1|2|3|4，收到 {screens}")
    raw = PRESET_FIELD_BUILDERS[kind](width, height)
    fields: Dict[str, np.ndarray] = {}
    if screens == 1:
        # Elegant monochrome: one 15° screen; all form/light/dark is carried by ball radius.
        mono = np.maximum.reduce([
            raw["primary"],
            np.clip(raw["secondary"] * 0.84, 0.0, 1.0),
            np.clip(raw["highlight"] * 0.68, 0.0, 1.0),
        ])
        fields["primary"] = _resize_field(np.clip(mono, 0, 1), width, height)
    elif screens == 2:
        # Classic two-ink overprint: primary 15° + secondary 75°.
        p = np.maximum(raw["primary"], raw["primary"] * 0.70 + raw["highlight"] * 0.66)
        fields["primary"] = _resize_field(np.clip(p, 0, 1), width, height)
        fields["secondary"] = _resize_field(np.clip(raw["secondary"], 0, 1), width, height)
    else:
        for slot in ("primary", "secondary", "highlight"):
            fields[slot] = _resize_field(raw[slot], width, height)
        if screens >= 4:
            # Fourth ink (0°): concentrated deep-core structural shadow where body is solid & highlight is absent.
            body_core = np.clip(raw["primary"] * 0.86 * (1.0 - 0.90 * raw["highlight"]) - 0.46, 0.0, 1.0) * 1.70
            fold_core = np.clip(raw["secondary"] * (1.0 - 0.75 * raw["highlight"]) - 0.52, 0.0, 1.0) * 1.55
            shadow = np.maximum(body_core, fold_core)
            fields["shadow"] = _resize_field(np.clip(shadow, 0, 1), width, height)
    return fields


# ---------------------------------------------------------------------------
# From-image decomposition into 3–5 CIELAB K-Means screen coverages
# ---------------------------------------------------------------------------
def _from_image_fields(rgba: np.ndarray, colors: Dict[str, str], screens: int, pitch: float) -> Tuple[Dict[str, np.ndarray], Dict[str, Any]]:
    """R9: partition each foreground pixel to its nearest real CIELAB screen color and build
    smoothly blurred coverage fields. Supports 3 (P/S/H), 4 (+ shadow 0°) and 5 (+ accent 30°)."""
    import cv2
    h, w = rgba.shape[:2]
    alpha = rgba[..., 3].astype(np.float32) / 255.0
    fg = rgba[..., 3] >= 64
    rgb = rgba[..., :3].astype(np.float64)
    lab = acg_color._lab_array(rgb).astype(np.float32)
    slots = list(_screen_slots(int(screens)))
    pal_lab = {s: np.asarray(acg_color.srgb_to_lab(colors[s]), dtype=np.float32) for s in slots}
    # Perceptual nearest-slot partition in CIELAB (the selected K-Means colours are the representatives).
    dists = np.stack([np.sqrt(((lab - pal_lab[s]) ** 2).sum(axis=-1)) for s in slots], axis=-1)
    assign = dists.argmin(axis=-1)
    lvals = lab[..., 0].astype(np.float32)
    if fg.any():
        p05, p95 = np.percentile(lvals[fg], [5, 95])
    else:
        p05, p95 = 0.0, 100.0
    lum = np.clip((lvals - p05) / max(1e-3, p95 - p05), 0.0, 1.0)
    base_sigma = max(1.4, pitch * 0.44)
    # slot: (weight_formula, sigma_factor, gain)
    tuning = {
        "primary": ("shade", 1.00, 1.30),
        "secondary": ("shade", 0.92, 1.36),
        "highlight": ("light", 0.82, 1.34),
        "shadow": ("deep", 0.70, 1.58),
        "accent": ("shade", 0.92, 1.40),
    }
    fields: Dict[str, np.ndarray] = {}
    counts: Dict[str, int] = {}
    for j, slot in enumerate(slots):
        mask = fg & (assign == j)
        mode, sf, gain = tuning.get(slot, ("shade", 1.0, 1.3))
        if mode == "light":
            wt = 0.68 + 0.32 * lum
        elif mode == "deep":
            wt = 0.80 + 0.20 * (1.0 - lum)
        else:
            wt = 0.60 + 0.40 * (1.0 - lum)
        raw = mask.astype(np.float32) * wt * alpha
        sigma = max(1.0, base_sigma * sf)
        cov = np.clip(cv2.GaussianBlur(raw, (0, 0), sigma) * gain, 0.0, 1.0)
        fields[slot] = cov.astype(np.float32)
        counts[slot] = int(mask.sum())
    return fields, {
        "screen_pixels": counts, "blur_sigma": round(base_sigma, 2),
        "decomposition_rule": "CIELAB K-Means representative colours -> nearest-slot partition + luminance-modulated coverage",
        "slots": slots,
    }


# ---------------------------------------------------------------------------
# SVG assembly
# ---------------------------------------------------------------------------
def _fmt(v: float) -> str:
    s = f"{float(v):.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _build_svg(width: int, height: int, layers: List[Dict[str, Any]], colors: Dict[str, str], *,
               style: str, angles: Dict[str, float], pitch: float, seed: int,
               theme_label: str, theme_requested: str, theme_canonical: str,
               backglow: bool, kind: str, source_image: str = "",
               theme_meta: Optional[Dict[str, Any]] = None, extra_attrs: Optional[Dict[str, Any]] = None) -> Tuple[str, Dict[str, Any]]:
    """Assemble pure Pop Flat SVG: every ball is a solid single-colour <circle fill="#HEX"/>.

    R9 removed all ball radial gradients (`ht_grad_*`) and glint circles (`data-role="glint"`).
    `backglow` remains an optional backdrop halo only (never a ball surface effect).
    """
    style = STYLE_POP
    style_token = STYLE_TOKEN_POP
    defs: List[str] = []
    if backglow:
        for slot in SCREEN_ORDER:
            c = colors.get(slot)
            if c:
                defs.append(
                    f'<radialGradient id="ht_glow_{slot}" cx="50%" cy="50%" r="50%">'
                    f'<stop offset="0%" stop-color="{c}" stop-opacity="0.26"/>'
                    f'<stop offset="100%" stop-color="{c}" stop-opacity="0"/>'
                    f'</radialGradient>'
                )
    body: List[str] = []
    if backglow:
        glow_parts: List[str] = []
        for layer in layers:
            dots = layer["dots"]
            if not dots or not colors.get(layer["slot"]):
                continue
            xs = [d[0] for d in dots]; ys = [d[1] for d in dots]
            bx = (min(xs) + max(xs)) / 2.0; by = (min(ys) + max(ys)) / 2.0
            rr = max(max(xs) - min(xs), max(ys) - min(ys)) * 0.42
            glow_parts.append(f'<circle data-role="backglow" data-color-slot="{layer["slot"]}" cx="{_fmt(bx)}" cy="{_fmt(by)}" r="{_fmt(rr)}" fill="url(#ht_glow_{layer["slot"]})"/>')
        if glow_parts:
            body.append(f'<g data-layer="backglow" data-glow="radial-soft">{"".join(glow_parts)}</g>')
    summary_layers: List[Dict[str, Any]] = []
    for layer in layers:
        slot = layer["slot"]
        c = colors.get(slot)
        dots = layer["dots"]
        if not c:
            continue
        angle = float(layer["angle"])
        circ = [f'<circle data-role="ball" cx="{_fmt(x)}" cy="{_fmt(y)}" r="{_fmt(r)}" fill="{c}"/>'
                for x, y, r, cov in dots]
        radii = [d[2] for d in dots]
        rmin = round(min(radii), 3) if radii else 0.0
        rmax = round(max(radii), 3) if radii else 0.0
        g_attrs = (
            f'data-screen="{slot}" data-color-slot="{slot}" data-screen-angle="{_fmt(angle)}" '
            f'data-halftone-angle="{_fmt(angle)}" data-color="{c}" '
            f'data-pitch="{_fmt(pitch)}" data-ball-count="{len(dots)}" data-radius-range="{_fmt(rmin)}-{_fmt(rmax)}" '
            f'data-ball-fill="solid-flat"'
        )
        body.append(f'<g {g_attrs} fill="{c}">{"".join(circ)}</g>')
        summary_layers.append({
            "screen": slot, "slice_role": slot, "angle": angle, "color": c,
            "color_slot": slot, "balls": len(dots), "glints": 0,
            "radius_min": rmin, "radius_max": rmax, "coverage_max": round(max([d[3] for d in dots] or [0.0]), 3),
        })
    root_attrs = {
        "xmlns": "http://www.w3.org/2000/svg", "viewBox": f"0 0 {int(width)} {int(height)}",
        "width": str(int(width)), "height": str(int(height)),
        "data-generator": "halftone_craft.py", "data-engine-version": ENGINE_VERSION,
        "data-kind": "halftone_craft", "data-art-preset": kind,
        "data-preset": kind, "data-style": style, "data-halftone-craft": "multi-tone-halftone-balls",
        "data-halftone-style": style_token, "data-pop-flat": "1",
        "data-screens": str(len(summary_layers)),
        "data-screen-angles": ",".join(_fmt(l["angle"]) for l in summary_layers),
        "data-theme": theme_canonical, "data-theme-requested": theme_requested,
        "data-theme-label": theme_label, "data-pitch": _fmt(pitch), "data-seed": str(int(seed)),
        "data-unique-colors": str(len({l["color"] for l in summary_layers})),
    }
    if source_image:
        root_attrs["data-source-image"] = os.path.basename(source_image)
    if extra_attrs:
        root_attrs.update({k: v for k, v in extra_attrs.items() if v is not None})
    attrs_str = " ".join(f'{k}="{str(v).replace("&", "&amp;").replace(chr(34), "&quot;")}"' for k, v in root_attrs.items())
    defs_str = "".join(defs)
    title = f"Halftone Craft — {kind} ({style_token}, {len(summary_layers)} screens)"
    svg = (
        f'<svg {attrs_str}><title>{title}</title>'
        + (f"<defs>{defs_str}</defs>" if defs_str else "")
        + "".join(body) + "</svg>"
    )
    total_balls = sum(l["balls"] for l in summary_layers)
    stats = {
        "ball_count": total_balls, "glint_count": 0,
        "total_circles": total_balls, "screens": summary_layers,
    }
    return svg, stats


def _render_png(svg_text: str, png_path: str | Path, width: int, height: int, scale: int = 2) -> str:
    import svg_vectorize as _sv  # type: ignore
    img = _sv.rasterize_svg(svg_text, int(width), int(height), scale=max(1, int(scale)))
    op = Path(png_path)
    op.parent.mkdir(parents=True, exist_ok=True)
    img.save(op)
    return str(op)


# ---------------------------------------------------------------------------
# Public APIs
# ---------------------------------------------------------------------------
def generate_preset(kind: str = "halftone_ribbon", theme: str = "pccs_cherry_tea", *,
                    style: str = "pop", width: int = 1000, height: int = 600,
                    screens: Optional[int] = None, pitch: Optional[float] = None, seed: int = 7,
                    angles: Optional[Dict[str, float]] = None, backglow: bool = False,
                    out: Optional[str | Path] = None, png: Optional[str | Path] = None,
                    png_scale: int = 2, jitter: float = 0.035,
                    colors_override: Optional[Dict[str, str]] = None,
                    role: str = ROLE_AUTO) -> Dict[str, Any]:
    if kind not in PRESET_KINDS:
        raise HalftoneError("UNKNOWN_KIND", f"{kind}; choose from {list(PRESET_KINDS)}")
    style_norm, coerced_from = _normalize_style(style)
    width = int(width); height = int(height)
    if width < 64 or height < 64:
        raise HalftoneError("BAD_SIZE", "width/height 必须 >= 64")
    role_req = _normalize_role(role)
    screens, effective_role, role_token = _resolve_role_screens(
        role_req, screens, default_screens=3, sec_range="1|2|3", hero_range="4")
    if screens not in PRESET_SCREENS:
        raise HalftoneError("BAD_SCREENS", f"普通造型 --screens 仅支持 1|2|3|4，收到 {screens}")
    active_slots = _screen_slots(screens)
    if colors_override:
        colors = {k: acg_color.normalize_hex(v) for k, v in colors_override.items() if k in active_slots}
        for s in active_slots:
            if s not in colors:
                raise HalftoneError("MISSING_COLOR", s)
        theme_meta = {"requested": "custom", "canonical": "custom", "label": "Custom screen colors", "pccs": ""}
    else:
        colors, theme_meta = _theme_screen_colors(theme, screens)
    ang = dict(SCREEN_ANGLES)
    if angles:
        for k, v in angles.items():
            if k in ang and v is not None:
                ang[k] = float(v)
    if pitch is None:
        pitch = _pitch_default(width, height, "preset")
    pitch = float(pitch)
    if pitch < 4.0:
        raise HalftoneError("BAD_PITCH", "--pitch 必须 >= 4")
    fields = build_preset_fields(kind, width, height, screens=screens)
    layers: List[Dict[str, Any]] = []
    for slot in active_slots:
        if slot not in fields:
            continue
        dots = sample_ball_screen(fields[slot], ang[slot], pitch, seed=seed, jitter=jitter)
        layers.append({"slot": slot, "angle": ang[slot], "dots": dots})
    extra_attrs: Dict[str, Any] = {"data-coverage": "preset-analytic", "data-jitter": _fmt(jitter),
                                   "data-halftone-role": role_token,
                                   "data-halftone-role-requested": role_req}
    if coerced_from:
        extra_attrs["data-style-coerced-from"] = coerced_from
        extra_attrs["data-style-requested"] = coerced_from
    svg, stats = _build_svg(
        width, height, layers, colors, style=style_norm, angles=ang, pitch=pitch, seed=seed,
        theme_label=theme_meta["label"], theme_requested=str(theme), theme_canonical=theme_meta["canonical"],
        backglow=bool(backglow), kind=kind, theme_meta=theme_meta, extra_attrs=extra_attrs,
    )
    if out:
        op = Path(out); op.parent.mkdir(parents=True, exist_ok=True); op.write_text(svg, encoding="utf-8")
    png_path = _render_png(svg, png, width, height, png_scale) if png else ""
    res: Dict[str, Any] = {
        "ok": True, "cmd": "preset", "kind": kind, "out": str(out) if out else "",
        "png": png_path, "width": width, "height": height, "style": style_norm,
        "style_token": STYLE_TOKEN_POP,
        "theme": theme_meta["canonical"], "theme_requested": str(theme),
        "theme_label": theme_meta["label"], "palette": colors, "screens_count": len(layers),
        "angles": {k: ang[k] for k in active_slots}, "pitch": round(pitch, 3), "seed": int(seed),
        "backglow": bool(backglow), "bytes": len(svg.encode("utf-8")),
        "colors": sorted({l["color"] for l in stats["screens"]}),
        **_role_result_fields(role_req, effective_role, role_token, active_slots),
        **stats,
    }
    if coerced_from:
        res["style_coerced_from"] = coerced_from
    return res


def generate_from_image(input_path: str | Path, *, theme: str = "auto", style: str = "pop",
                        width: int = 860, height: int = 0, screens: Optional[int] = None,
                        pitch: Optional[float] = None, seed: int = 7,
                        angles: Optional[Dict[str, float]] = None, backglow: bool = False,
                        clean_bg: str = "auto", out: Optional[str | Path] = None,
                        png: Optional[str | Path] = None, png_scale: int = 2,
                        jitter: float = 0.035, role: str = ROLE_AUTO) -> Dict[str, Any]:
    import svg_vectorize as _sv  # type: ignore
    src = Path(input_path)
    if not src.is_file():
        raise FileNotFoundError(f"input image not found: {src}")
    style_norm, coerced_from = _normalize_style(style)
    role_req = _normalize_role(role)
    screens, effective_role, role_token = _resolve_role_screens(
        role_req, screens, default_screens=4, sec_range="3", hero_range="4|5")
    if screens not in ASSET_SCREENS:
        raise HalftoneError(
            "BAD_SCREENS_FOR_ASSET",
            f"素材类 from-image 最低需 3 色网屏以保留质感与色彩层次，支持 --screens 3|4|5，收到 {screens}",
            hint="请改用 --screens 3、4 或 5（默认 4：主色/辅色/亮部高光/深色结构暗部）",
        )
    active_slots = _screen_slots(screens)
    cleaned, bg_stats = _sv.clean_background_rgba(Image.open(src), clean_bg)
    ih, iw = cleaned.shape[:2]
    # Derive the source decomposition palette at native resolution so results are invariant to --width.
    src_colors, src_meta = _derive_source_colors(cleaned, screens=screens)
    width = int(width)
    height = int(height) if int(height) > 0 else int(round(width * ih / max(1, iw)))
    width = max(64, min(4096, width)); height = max(64, min(4096, height))
    pil = Image.fromarray(cleaned, "RGBA").resize((width, height), Image.Resampling.LANCZOS)
    arr = np.asarray(pil, dtype=np.uint8).copy()
    # keep crisp foreground mask after resampling
    arr[..., 3] = np.where(arr[..., 3] >= 64, 255, 0).astype(np.uint8)
    arr[..., :3][arr[..., 3] == 0] = 0
    if theme and str(theme).lower() != "auto":
        colors, theme_meta = _theme_screen_colors(theme, screens)
    else:
        colors = dict(src_colors)
        theme_meta = dict(src_meta)
    ang = dict(SCREEN_ANGLES)
    if angles:
        for k, v in angles.items():
            if k in ang and v is not None:
                ang[k] = float(v)
    if pitch is None:
        pitch = _pitch_default(width, height, "from-image")
    pitch = float(pitch)
    if pitch < 4.0:
        raise HalftoneError("BAD_PITCH", "--pitch 必须 >= 4")
    # Partition follows the SOURCE's own K-Means palette structure; when a theme is requested we
    # keep the structural partition and substitute only the theme's screen colours.
    fields, field_meta = _from_image_fields(arr, src_colors, screens, pitch)
    field_meta["source_palette"] = src_colors
    field_meta["kmeans_k"] = src_meta.get("kmeans_k")
    field_meta["source_tokens"] = src_meta.get("tokens")
    layers: List[Dict[str, Any]] = []
    for slot in active_slots:
        if slot not in fields:
            continue
        dots = sample_ball_screen(fields[slot], ang[slot], pitch, seed=seed, jitter=jitter)
        layers.append({"slot": slot, "angle": ang[slot], "dots": dots})
    extra_attrs: Dict[str, Any] = {
        "data-coverage": "from-image-cielab-kmeans", "data-input-size": f"{iw}x{ih}",
        "data-output-size": f"{width}x{height}", "data-asset-min-screens": str(ASSET_MIN_SCREENS),
        "data-halftone-role": role_token,
        "data-halftone-role-requested": role_req,
    }
    if coerced_from:
        extra_attrs["data-style-coerced-from"] = coerced_from
        extra_attrs["data-style-requested"] = coerced_from
    svg, stats = _build_svg(
        width, height, layers, colors, style=style_norm, angles=ang, pitch=pitch, seed=seed,
        theme_label=theme_meta["label"], theme_requested=str(theme), theme_canonical=theme_meta["canonical"],
        backglow=bool(backglow), kind="from_image", source_image=str(src), theme_meta=theme_meta,
        extra_attrs=extra_attrs,
    )
    if out:
        op = Path(out); op.parent.mkdir(parents=True, exist_ok=True); op.write_text(svg, encoding="utf-8")
    png_path = _render_png(svg, png, width, height, png_scale) if png else ""
    res: Dict[str, Any] = {
        "ok": True, "cmd": "from-image", "input": str(src), "out": str(out) if out else "",
        "png": png_path, "width": width, "height": height, "input_size": [iw, ih],
        "style": style_norm, "style_token": STYLE_TOKEN_POP,
        "theme": theme_meta["canonical"], "theme_requested": str(theme),
        "theme_label": theme_meta["label"], "palette": colors, "screens_count": len(layers),
        "angles": {k: ang[k] for k in active_slots}, "pitch": round(pitch, 3), "seed": int(seed),
        "backglow": bool(backglow), "bytes": len(svg.encode("utf-8")),
        "colors": sorted({l["color"] for l in stats["screens"]}),
        "bg_clean": bg_stats, "decomposition": field_meta,
        "source_clusters": src_meta.get("source_clusters", []),
        "asset_min_screens": ASSET_MIN_SCREENS,
        **_role_result_fields(role_req, effective_role, role_token, active_slots),
        **stats,
    }
    if coerced_from:
        res["style_coerced_from"] = coerced_from
    return res


def list_presets() -> Dict[str, Any]:
    return {
        "ok": True, "cmd": "list-presets", "engine_version": ENGINE_VERSION,
        "presets": list(PRESET_KINDS),
        "styles": [STYLE_POP], "legacy_style_aliases": sorted(LEGACY_STYLE_ALIASES.keys()),
        "screens": list(PRESET_SCREENS), "from_image_screens": list(ASSET_SCREENS),
        "asset_min_screens": ASSET_MIN_SCREENS,
        "roles": list(ROLE_TOKENS.keys()), "role_tokens": dict(ROLE_TOKENS),
        "role_rules": {
            "secondary": {"max_screens": ROLE_MAX_SECONDARY_SCREENS, "tier": "weak",
                          "token": ROLE_TOKENS[ROLE_SECONDARY], "default_screens": ROLE_DEFAULT_SCREENS[ROLE_SECONDARY]},
            "hero": {"min_screens": ROLE_MIN_HERO_SCREENS, "tier": "strong",
                     "token": ROLE_TOKENS[ROLE_HERO], "default_screens": ROLE_DEFAULT_SCREENS[ROLE_HERO]},
            "auto": {"rule": "screens <= 3 -> secondary-subtle; screens >= 4 -> hero-strong"},
        },
        "screen_angles_deg": dict(SCREEN_ANGLES),
        "pccs_themes": list(PCCS_SCREEN_ROLES.keys()),
        "pccs_screen_colors": {t: {slot: acg_color.resolve_palette(t).get(tok) for slot, tok in roles.items()}
                               for t, roles in PCCS_SCREEN_ROLES.items()},
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _parse_angles(a) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for key, attr in (("primary", "angle_primary"), ("secondary", "angle_secondary"),
                      ("highlight", "angle_highlight"), ("shadow", "angle_shadow"),
                      ("accent", "angle_accent")):
        val = getattr(a, attr, None)
        if val is not None:
            out[key] = float(val)
    return out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Artboard V2.3.1 — 纯平波普多色半调小球构成引擎（Halftone Craft R10）")
    sub = parser.add_subparsers(dest="cmd")

    def add_common(p, *, default_screens: int = 3):
        p.add_argument("--theme", default="pccs_cherry_tea")
        p.add_argument("--style", choices=["pop", "glossy"], default=STYLE_POP,
                       help="pop=唯一纯平波普实心球渲染；glossy 为兼容别名，静默降级为 pop 并在 meta 记 style_coerced_from")
        p.add_argument("--role", choices=list(ROLE_CHOICES), default=ROLE_AUTO,
                       help="R10 表现力档位：auto=按 screens 自动判定；secondary=弱表现（screens ≤3，无 0° 阴影层，secondary-subtle）；hero=强表现（screens ≥4，含 0° 深色阴影结构层，hero-strong）；冲突组合报错 ROLE_SCREENS_MISMATCH")
        p.add_argument("--screens", type=int, default=None,
                       help=f"网屏色数（preset 1–4 默认 {default_screens}；from-image 3–5 默认 {default_screens}）；--role 可自动锁定默认值")
        p.add_argument("--pitch", type=float, default=None)
        p.add_argument("--seed", type=int, default=7)
        p.add_argument("--angle-primary", type=float, default=None)
        p.add_argument("--angle-secondary", type=float, default=None)
        p.add_argument("--angle-highlight", type=float, default=None)
        p.add_argument("--angle-shadow", type=float, default=None)
        p.add_argument("--angle-accent", type=float, default=None)
        p.add_argument("--jitter", type=float, default=0.035)
        p.add_argument("--backglow", action="store_true")
        p.add_argument("--out", required=True)
        p.add_argument("--png", default="")
        p.add_argument("--png-scale", type=int, default=2)

    pp = sub.add_parser("preset", help="内置艺术造型：丝带 / 蝴蝶结 / 星芒 / 星环 / 爱心（1–4 屏纯平波普球）")
    pp.add_argument("--kind", choices=list(PRESET_KINDS), default="halftone_ribbon")
    pp.add_argument("--width", type=int, default=1000)
    pp.add_argument("--height", type=int, default=600)
    add_common(pp, default_screens=3)

    pi = sub.add_parser("from-image", help="任意透明/白底 PNG 道具 -> 3–5 色 CIELAB K-Means 纯平波普半调球网屏")
    pi.add_argument("--input", required=True)
    pi.add_argument("--width", type=int, default=860)
    pi.add_argument("--height", type=int, default=0, help="0 = 按输入纵横比自动计算")
    pi.add_argument("--clean-bg", choices=["auto", "white", "alpha"], default="auto")
    add_common(pi, default_screens=4)
    pi.set_defaults(theme="auto")

    sub.add_parser("list-presets", help="列出内置预设、风格、网角与 PCCS 主题")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    raw = list(sys.argv[1:] if argv is None else argv)
    handled, rest, flags = contract.prehandle_argv(
        raw, script="halftone_craft.py", schema=SCHEMA, example=EXAMPLE)
    if handled is not None:
        return handled
    parser = build_parser()
    args = parser.parse_args(rest)
    try:
        if args.cmd == "list-presets":
            res = list_presets()
        elif args.cmd == "preset":
            res = generate_preset(
                kind=args.kind, theme=args.theme, style=args.style, width=args.width, height=args.height,
                screens=args.screens, pitch=args.pitch, seed=args.seed, angles=_parse_angles(args),
                backglow=args.backglow, out=args.out, png=args.png or None, png_scale=args.png_scale,
                jitter=args.jitter, role=args.role,
            )
        elif args.cmd == "from-image":
            res = generate_from_image(
                args.input, theme=args.theme, style=args.style, width=args.width, height=args.height,
                screens=args.screens, pitch=args.pitch, seed=args.seed, angles=_parse_angles(args),
                backglow=args.backglow, clean_bg=args.clean_bg, out=args.out, png=args.png or None,
                png_scale=args.png_scale, jitter=args.jitter, role=args.role,
            )
        else:
            parser.print_help()
            return 2
    except Exception as exc:  # noqa: BLE001
        code = getattr(exc, "code", "") or type(exc).__name__
        if not getattr(exc, "code", ""):
            head = str(exc).split(":", 1)[0].strip()
            if head in ("BAD_SCREENS", "BAD_SCREENS_FOR_ASSET", "UNKNOWN_THEME", "UNKNOWN_STYLE",
                        "UNKNOWN_KIND", "BAD_SIZE", "BAD_PITCH", "MISSING_COLOR",
                        "ROLE_SCREENS_MISMATCH", "UNKNOWN_ROLE"):
                code = head
        payload: Dict[str, Any] = {"ok": False, "cmd": getattr(args, "cmd", ""),
                                   "error": code, "detail": str(exc)}
        if getattr(exc, "hint", ""):
            payload["hint"] = getattr(exc, "hint")
        contract.emit_json(payload)
        return 1
    contract.emit_json(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
