#!/usr/bin/env python3
"""artboard V2.2.4 动态按需上下文拼装与增量热切换引擎。

核心能力:
  1. compile : 根据标准化极简问卷参数，动态检索风格/氛围/载体/本地字体/工具链，
               拼装一段精炼、去匠气、高信噪比的专属设计提示词，并持久化状态。
  2. patch   : 读取既有 --state 快照，仅对中途变更的风格/载体/氛围/尺寸/禁忌计算差量，
               输出极简增量补丁（REVOKE 旧约束 + INJECT 新差量），免去全量上下文重载。
  3. inspect : 查看当前 state 快照摘要。

示例:
  python scripts/context_engine.py compile \
    --brief "2026独立音乐与数字艺术节主视觉海报" \
    --format poster --size 1080x1440 --style "先锋音乐暗场" \
    --assets "photo,logo,qr" --state draft/artboard_state.json

  python scripts/context_engine.py patch \
    --state draft/artboard_state.json \
    --style "蒸汽朋克复古风" --format gzh_long --size 640x2400
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

# Ensure UTF-8 stdout on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
DATA_DIR = ROOT / "data"
REG_DIR = DATA_DIR / "registries"
CARDS_PATH = DATA_DIR / "knowledge_cards.json"
FONTS_DIR = ROOT / "fonts"

FORMAT_ALIASES = {
    "海报": "poster",
    "竖版海报": "poster",
    "主视觉": "poster",
    "主视觉海报": "poster",
    "活动海报": "poster",
    "商业海报": "poster",
    "poster": "poster",
    "公众号长图": "gzh_long",
    "微信长图": "gzh_long",
    "纯图长图": "gzh_long",
    "长图": "gzh_long",
    "长图文": "gzh_long",
    "gzh_long": "gzh_long",
    "gzh-long": "gzh_long",
    "wechat_long": "gzh_long",
    "公众号封面": "gzh",
    "双封面": "gzh",
    "gzh": "gzh",
    "小红书": "xhs",
    "小红书封面": "xhs",
    "xhs": "xhs",
    "kv": "kv",
    "横版": "kv",
    "banner": "banner",
    "横幅": "banner",
    "竖屏": "vertical",
    "9:16": "vertical",
    "vertical": "vertical",
    "方图": "square",
    "square": "square",
    "信息长图": "long",
    "long": "long",
    "a4": "a4p",
    "a4p": "a4p",
    "易拉宝": "rollup",
    "rollup": "rollup",
    "名片": "card",
    "card": "card",
    "ppt": "slide",
    "slide": "slide",
}

SINGLE_WEIGHT_HINTS = {
    "AlimamaShuHeiTi-Bold.ttf": (700, True),
    "DouyinSansBold.ttf": (700, True),
    "DingTalkJinBuTi-Regular.ttf": (400, True),
    "AlimamaDaoLiTi-Regular.ttf": (400, True),
    "AlimamaDongFangDaKai-Regular.ttf": (400, True),
    "SmileySans-Oblique.ttf": (400, True),
    "LXGWWenKai-Regular.ttf": (400, True),
    "ZCOOLKuaiLe-Regular.ttf": (400, True),
    "TaoBaoMaiCaiTi-Regular.ttf": (400, True),
    "RozhaOne-Regular.otf": (400, True),
    "Trochut-Regular.ttf": (400, True),
    "Ranchers-Regular.ttf": (400, True),
    "Sigmar-Regular.ttf": (400, True),
    "Frijole-Regular.ttf": (400, True),
    "MissFajardose-Regular.ttf": (400, True),
    "EBGaramond-Regular.ttf": (400, False),
    "EBGaramond-Italic.ttf": (400, False),
    "MiSans-Regular.ttf": (400, False),
    "NotoSansSC-VF.ttf": (400, False),
    "NotoSerifSC-VF.ttf": (400, False),
    "RobotoFlex-VF.ttf": (400, False),
    "AlimamaAgileVF-Thin.ttf": (400, False),
    "AlimamaFangYuanTiVF-Thin.ttf": (400, False),
}


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _index_local_fonts() -> dict[str, Path]:
    found: dict[str, Path] = {}
    if not FONTS_DIR.exists():
        return found
    for ext in ("*.ttf", "*.otf", "*.woff2"):
        for p in FONTS_DIR.rglob(ext):
            found[p.name] = p.resolve()
    return found


def _parse_size(size_str: str | None, fmt_data: dict[str, Any]) -> tuple[int, int, str]:
    if size_str:
        m = re.match(r"^\s*(\d+)\s*[xX×*]\s*(\d+)\s*$", size_str.strip())
        if m:
            w, h = int(m.group(1)), int(m.group(2))
            return w, h, f"{w}x{h}"
    w = int(fmt_data.get("w") or 1080)
    h = int(fmt_data.get("h") or 1440)
    if h <= 0:
        h = 2400
    return w, h, f"{w}x{h}"


def _resolve_format(raw_fmt: str | None, brief: str, formats_reg: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    formats = formats_reg.get("formats") or {}
    text = (raw_fmt or "").strip()
    low = text.lower()
    if low in formats:
        return low, formats[low]
    if low in FORMAT_ALIASES and FORMAT_ALIASES[low] in formats:
        key = FORMAT_ALIASES[low]
        return key, formats[key]
    for alias, key in FORMAT_ALIASES.items():
        if alias and alias in low and key in formats:
            return key, formats[key]
    # Infer from brief
    b_low = (brief or "").lower()
    if any(k in b_low for k in ("公众号长图", "纯图长图", "长图", "长图文")):
        return "gzh_long", formats.get("gzh_long", {})
    if any(k in b_low for k in ("公众号封面", "双封面")):
        return "gzh", formats.get("gzh", {})
    if any(k in b_low for k in ("小红书", "xhs")):
        return "xhs", formats.get("xhs", {})
    if any(k in b_low for k in ("16:9", "横版", "kv", "宽屏")):
        return "kv", formats.get("kv", {})
    return "poster", formats.get("poster", {"name_zh": "竖版海报", "w": 1080, "h": 1440, "scale": 2})


def _resolve_style(
    raw_style: str | None,
    brief: str,
    fmt_key: str,
    mood_raw: str | None,
    cards: dict[str, Any],
    styles_reg: dict[str, Any],
) -> dict[str, Any]:
    profiles = cards.get("style_profiles") or {}
    query = f"{raw_style or ''} {brief or ''}".lower()
    style_input = (raw_style or "").strip()

    # 1. Score curated high-aesthetic style profiles first (explicit style input weighted 3x)
    best_key = None
    best_score = 0
    for key, prof in profiles.items():
        score = 0
        if style_input and style_input.lower() == key:
            score += 100
        for alias in prof.get("aliases") or []:
            al = alias.lower()
            if style_input and al in style_input.lower():
                score += 30 + len(al)
            elif al in query:
                score += 10 + len(al)
        if score > best_score:
            best_score = score
            best_key = key

    # 2. Also consult 52-style registry for fine-grained palette/DNA enrichment
    reg_hit = None
    try:
        if str(SCRIPTS_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPTS_DIR))
        import style_router

        if style_input:
            slug = style_router.resolve_style_slug(style_input, styles_reg)
            if slug:
                for st in styles_reg.get("styles", []):
                    if st.get("slug") == slug:
                        reg_hit = st
                        break
        if reg_hit is None:
            route_query = f"{style_input} {brief or ''}".strip() or "现代海报"
            routed = style_router.route_styles(
                brief=route_query,
                fmt="poster" if fmt_key == "gzh_long" else fmt_key,
                mood=mood_raw or "",
                top_n=1,
            )
            top = (routed.get("top3") or routed.get("candidates") or [])
            if top:
                slug = top[0].get("style_slug")
                for st in styles_reg.get("styles", []):
                    if st.get("slug") == slug:
                        reg_hit = st
                        break
    except Exception:
        reg_hit = None

    if best_key and best_score >= 12:
        prof = dict(profiles[best_key])
        prof["profile_key"] = best_key
        prof["user_intent"] = style_input or prof["name"]
        if reg_hit:
            prof["registry_slug"] = reg_hit.get("slug")
            prof["registry_palette"] = reg_hit.get("palette")
        return prof

    # Fallback: distill directly from 52-style registry hit or modern-brand-product
    fallback = dict(profiles.get("modern-brand-product", {}))
    fallback["profile_key"] = (reg_hit.get("slug") if reg_hit else "modern-brand-product")
    fallback["user_intent"] = style_input or (reg_hit.get("name_zh") if reg_hit else "现代高审美视觉")
    if reg_hit:
        fallback["name"] = reg_hit.get("name_zh") or fallback.get("name", "现代视觉")
        fallback["registry_slug"] = reg_hit.get("slug")
        fallback["registry_palette"] = reg_hit.get("palette")
        pal = reg_hit.get("palette") or {}
        if pal:
            pal_str = ", ".join(f"{k}:{v}" for k, v in pal.items() if isinstance(v, str))
            fallback["palette_hint"] = f"注册表参考色阶（可随实拍主图协调微调）：{pal_str}"
        dna = reg_hit.get("signature_dna") or []
        if isinstance(dna, list) and dna:
            fallback["soul"] = [str(x) for x in dna[:3]] + fallback.get("soul", [])[:1]
    return fallback


def _resolve_mood(raw_mood: str | None, moods_reg: dict[str, Any]) -> dict[str, Any]:
    if not raw_mood or not raw_mood.strip():
        return {"slug": "auto", "label": "随题材与风格自然呈现", "hint": ""}
    try:
        if str(SCRIPTS_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPTS_DIR))
        import style_router

        m, _ = style_router.resolve_mood(raw_mood, moods_reg)
        if m:
            return {
                "slug": m.get("slug", raw_mood),
                "label": f"{m.get('name_zh', raw_mood)} ({raw_mood})",
                "hint": m.get("shadow_note") or m.get("hsb_target", {}).get("note", ""),
            }
    except Exception:
        pass
    return {"slug": raw_mood.strip(), "label": raw_mood.strip(), "hint": ""}


def _resolve_fonts(style_prof: dict[str, Any], local_fonts: dict[str, Path]) -> list[dict[str, Any]]:
    pref = style_prof.get("fonts_pref") or {}
    picked: list[dict[str, Any]] = []
    seen: set[str] = set()
    role_labels = [
        ("display_zh", "中文主标"),
        ("body_zh", "中文正文"),
        ("accent_en", "英文/数字展示"),
    ]
    for role_key, role_zh in role_labels:
        candidates = pref.get(role_key) or []
        chosen = None
        for fname in candidates:
            if fname in local_fonts and fname not in seen:
                chosen = fname
                break
        if not chosen:
            # Sensible fallbacks guaranteed in local fonts
            fallback_order = {
                "display_zh": ["AlimamaShuHeiTi-Bold.ttf", "NotoSansSC-VF.ttf"],
                "body_zh": ["MiSans-Regular.ttf", "NotoSansSC-VF.ttf"],
                "accent_en": ["RobotoFlex-VF.ttf", "EBGaramond-Regular.ttf"],
            }[role_key]
            for fname in fallback_order:
                if fname in local_fonts and fname not in seen:
                    chosen = fname
                    break
        if chosen:
            seen.add(chosen)
            weight, single_weight = SINGLE_WEIGHT_HINTS.get(chosen, (400, False))
            fam = Path(chosen).stem.replace("-", "")
            picked.append({
                "role": role_key,
                "role_zh": role_zh,
                "file": chosen,
                "family": fam,
                "abs_path": str(local_fonts[chosen]),
                "weight": weight,
                "single_weight": single_weight,
            })
    return picked


def _select_tools(
    style_prof: dict[str, Any],
    assets_raw: str | None,
    brief: str,
    cards: dict[str, Any],
    w: int = 1080,
    h: int = 1440,
) -> list[dict[str, str]]:
    snippets = cards.get("tool_snippets") or {}
    assets_low = (assets_raw or "").lower()
    brief_low = (brief or "").lower()
    want: list[str] = []

    def add(key: str) -> None:
        if key in snippets and key not in want:
            want.append(key)

    if any(k in assets_low or k in brief_low for k in ("qr", "二维码", "http", "扫码")):
        add("qr")
    if any(k in assets_low or k in brief_low for k in ("photo", "主图", "实拍", "素材", "人像", "产品")):
        add("imageops")
    for k in style_prof.get("recommended_tools") or []:
        if len(want) >= 4:
            break
        add(k)
    if not want:
        add("gradient_engine")

    scripts_posix = str(SCRIPTS_DIR).replace("\\", "/")
    out = []
    for k in want[:4]:
        item = snippets[k]
        cmd = (
            item["cmd"]
            .replace("{SCRIPTS}", scripts_posix)
            .replace("{W}", str(w))
            .replace("{H}", str(h))
        )
        out.append({
            "key": k,
            "label": item["label"],
            "when": item["when"],
            "cmd": cmd,
        })
    return out


def _copy_fonts_to(fonts: list[dict[str, Any]], dest_dir: str | None) -> list[str]:
    if not dest_dir:
        return []
    dst = Path(dest_dir)
    dst.mkdir(parents=True, exist_ok=True)
    copied = []
    for f in fonts:
        src = Path(f["abs_path"])
        if src.exists():
            target = dst / src.name
            if not target.exists():
                shutil.copy2(src, target)
            copied.append(str(target))
    return copied


def _estimate_tokens(text: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    other = len(text) - cjk
    return int(cjk * 1.15 + other * 0.35)


def _format_font_lines(fonts: list[dict[str, Any]]) -> list[str]:
    lines = []
    for f in fonts:
        note = f"（单字重 weight:{f['weight']}，勿写 bold）" if f["single_weight"] else ""
        path_posix = f["abs_path"].replace("\\", "/")
        lines.append(f"- **{f['role_zh']}**：`{f['family']}` ← `{path_posix}`{note}")
    return lines


def _render_full_prompt(state: dict[str, Any], cards: dict[str, Any]) -> str:
    fmt = state["resolved_format"]
    style = state["resolved_style"]
    mood = state["resolved_mood"]
    fmt_card = (cards.get("format_cards") or {}).get(fmt["key"]) or (cards.get("format_cards") or {}).get("default", {})
    scripts_posix = str(SCRIPTS_DIR).replace("\\", "/")

    parts: list[str] = []
    parts.append(f"# Artboard V2.2.6 专属设计简报 [{fmt['label']} · {state['size']}]")
    parts.append("")
    parts.append("## 1. 创意方向与视觉世界观（风格高度统一，拒绝生硬割裂与套路剧本）")
    parts.append(f"- **核心风格锚点**：{style['user_intent']}（匹配谱系：{style['name']}）")
    if mood["slug"] != "auto":
        parts.append(f"- **氛围情绪**：{mood['label']}" + (f" — {mood['hint']}" if mood["hint"] else ""))
    for s in style.get("soul") or []:
        parts.append(f"- {s}")
    if style.get("palette_hint"):
        parts.append(f"- **色彩方向**：{style['palette_hint']}")
    if state.get("exclude"):
        parts.append(f"- **明确避让**：{state['exclude']}")
    for av in (style.get("avoid") or [])[:2]:
        parts.append(f"- **防踩坑**：{av}")

    parts.append("")
    parts.append(f"## 2. 载体规格与构图节奏（{fmt['label']} · {state['w']}×{state['h']}）")
    safe = fmt.get("safe_note") or "四边留白 ≥6%"
    parts.append(f"- **画布与导出**：逻辑画布 `{state['w']}×{state['h']}px`，建议 `2×` 导出高清 PNG；安全区：{safe}")
    for r in fmt_card.get("rhythm") or []:
        parts.append(f"- {r}")

    parts.append("")
    parts.append("## 3. 本机直用字体（直接复制至项目 `src/fonts/` 或 `@font-face` 引用；根容器必写 `font-synthesis: none;` 防伪粗体糊边！）")
    parts.extend(_format_font_lines(state["fonts"]))

    parts.append("")
    parts.append("## 4. 极速工具箱（只调必需工具，严禁自己手写渲染脚本或去读 scripts/ 源码）")
    for t in state["tools"]:
        parts.append(f"- **{t['label']}**（{t['when']}）：`{t['cmd']}`")
    parts.append(
        f"- **一键 2× 高清导出 + 溢出/物理穿帮/孤字机检（静态 PNG/JPG 唯一首选，~6s）**：\n"
        f"  `python \"{scripts_posix}/quick_render.py\" --source <proj>/src/index.html --output <最终成品路径.png> --width {state['w']} --height {state['h']} --scale 2`"
    )
    parts.append(
        f"- （仅当需 PDF/AI/SVG/CMYK/MP4 时再用 `export.py`）"
    )

    parts.append("")
    parts.append("## 5. 顶级设计总监 6 条第一性原理（天然比无技能更专业美观的核心壁垒）")
    rules = cards.get("first_principles") or cards.get("commercial_floor") or []
    for idx, rule in enumerate(rules, 1):
        parts.append(f"{idx}. {rule}")

    return "\n".join(parts) + "\n"


def _render_patch_prompt(
    old_state: dict[str, Any],
    new_state: dict[str, Any],
    changed: list[str],
    cards: dict[str, Any],
) -> str:
    scripts_posix = str(SCRIPTS_DIR).replace("\\", "/")
    unchanged = [k for k in ("format", "size", "style", "mood", "assets", "exclude") if k not in changed]

    parts: list[str] = []
    parts.append(f"# Artboard V2.2.6 增量热切换补丁（Turn {old_state.get('turn', 1)} → {new_state.get('turn', 2)}）")
    parts.append("")
    parts.append("## [UNCHANGED — 直接沿用，无需重查]")
    if unchanged:
        summary_map = {
            "format": f"载体={new_state['resolved_format']['label']}",
            "size": f"尺寸={new_state['size']}",
            "style": f"风格={new_state['resolved_style']['user_intent']}",
            "mood": f"氛围={new_state['resolved_mood']['label']}",
            "assets": f"素材={new_state.get('assets') or '沿用'}",
            "exclude": f"禁忌={new_state.get('exclude') or '无'}",
        }
        parts.append("- " + " | ".join(summary_map[k] for k in unchanged))
    else:
        parts.append("- 仅保留既有用户事实文案与商稿 4 条托底红线。")

    parts.append("")
    parts.append("## [REVOKE — 立即解除以下旧参数]")
    if "style" in changed:
        parts.append(
            f"- 废弃旧风格「{old_state['resolved_style']['user_intent']}」的色板、视觉手法与风格定位。"
        )
    if "format" in changed or "size" in changed:
        parts.append(
            f"- 废弃旧画布 `{old_state['resolved_format']['label']} ({old_state['size']})` 的版面结构与比例假设。"
        )
    if "mood" in changed:
        parts.append(f"- 废弃旧氛围「{old_state['resolved_mood']['label']}」。")
    if "exclude" in changed and old_state.get("exclude"):
        parts.append(f"- 旧避让条件更新为：{new_state.get('exclude') or '无'}。")

    parts.append("")
    parts.append("## [INJECT — 仅注入本次变更差量]")

    if "style" in changed or "mood" in changed:
        style = new_state["resolved_style"]
        mood = new_state["resolved_mood"]
        parts.append(f"### 新风格灵魂：{style['user_intent']}（{style['name']}）")
        if mood["slug"] != "auto":
            parts.append(f"- **新氛围**：{mood['label']}" + (f" — {mood['hint']}" if mood["hint"] else ""))
        for s in style.get("soul") or []:
            parts.append(f"- {s}")
        if style.get("palette_hint"):
            parts.append(f"- **新色彩方向**：{style['palette_hint']}")
        for av in (style.get("avoid") or [])[:2]:
            parts.append(f"- **防踩坑**：{av}")

    if "format" in changed or "size" in changed:
        fmt = new_state["resolved_format"]
        fmt_card = (cards.get("format_cards") or {}).get(fmt["key"]) or (cards.get("format_cards") or {}).get("default", {})
        parts.append(f"### 新载体与构图节奏：{fmt['label']}（{new_state['w']}×{new_state['h']}）")
        parts.append(f"- **画布与导出**：逻辑尺寸 `{new_state['w']}×{new_state['h']}px`，安全区：{fmt.get('safe_note') or '四边留白 ≥6%'}")
        for r in fmt_card.get("rhythm") or []:
            parts.append(f"- {r}")
        parts.append(
            f"- **新一键渲染命令**：`python \"{scripts_posix}/quick_render.py\" --source <proj>/src/index.html --output <out.png> --width {new_state['w']} --height {new_state['h']} --scale 2`"
        )

    old_font_files = {f["file"] for f in old_state.get("fonts") or []}
    new_fonts_delta = [f for f in new_state["fonts"] if f["file"] not in old_font_files]
    if new_fonts_delta:
        parts.append("### 新增推荐本地字体（替换旧风格字体）")
        parts.extend(_format_font_lines(new_fonts_delta))

    old_tool_keys = {t["key"] for t in old_state.get("tools") or []}
    new_tools_delta = [t for t in new_state["tools"] if t["key"] not in old_tool_keys]
    if new_tools_delta:
        parts.append("### 新增按需工具")
        for t in new_tools_delta:
            parts.append(f"- **{t['label']}**（{t['when']}）：`{t['cmd']}`")

    if "exclude" in changed and new_state.get("exclude"):
        parts.append(f"### 新避让约束\n- {new_state['exclude']}")

    return "\n".join(parts) + "\n"


def _build_state(
    brief: str,
    fmt_raw: str | None,
    size_raw: str | None,
    style_raw: str | None,
    mood_raw: str | None,
    assets_raw: str | None,
    exclude_raw: str | None,
    turn: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    cards = _load_json(CARDS_PATH)
    formats_reg = _load_json(REG_DIR / "formats-registry.json")
    styles_reg = _load_json(REG_DIR / "styles-registry.json")
    moods_reg = _load_json(REG_DIR / "moods-registry.json")
    local_fonts = _index_local_fonts()

    fmt_key, fmt_data = _resolve_format(fmt_raw, brief, formats_reg)
    w, h, size_norm = _parse_size(size_raw, fmt_data)
    style_prof = _resolve_style(style_raw, brief, fmt_key, mood_raw, cards, styles_reg)
    mood_obj = _resolve_mood(mood_raw, moods_reg)
    fonts = _resolve_fonts(style_prof, local_fonts)
    tools = _select_tools(style_prof, assets_raw, brief, cards, w=w, h=h)

    safe_area = fmt_data.get("safe_area") or {}
    state = {
        "version": "2.2.6",
        "turn": turn,
        "brief": brief,
        "format": fmt_key,
        "size": size_norm,
        "w": w,
        "h": h,
        "style": style_raw or style_prof["user_intent"],
        "mood": mood_raw or "",
        "assets": assets_raw or "",
        "exclude": exclude_raw or "",
        "resolved_format": {
            "key": fmt_key,
            "label": fmt_data.get("name_zh") or fmt_key,
            "scale": fmt_data.get("scale", 2),
            "safe_note": safe_area.get("note", ""),
        },
        "resolved_style": style_prof,
        "resolved_mood": mood_obj,
        "fonts": fonts,
        "tools": tools,
    }
    return state, cards


def cmd_compile(args: argparse.Namespace) -> int:
    state, cards = _build_state(
        brief=args.brief or "",
        fmt_raw=args.format,
        size_raw=args.size,
        style_raw=args.style,
        mood_raw=args.mood,
        assets_raw=args.assets,
        exclude_raw=args.exclude,
        turn=1,
    )
    copied = _copy_fonts_to(state["fonts"], args.copy_fonts)
    prompt_text = _render_full_prompt(state, cards)
    est_tokens = _estimate_tokens(prompt_text)

    if args.state:
        sp = Path(args.state)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(prompt_text, encoding="utf-8")

    if args.json:
        print(json.dumps({
            "ok": True,
            "mode": "compile",
            "format": state["format"],
            "size": state["size"],
            "style_profile": state["resolved_style"]["profile_key"],
            "fonts": [f["file"] for f in state["fonts"]],
            "copied_fonts": copied,
            "tools": [t["key"] for t in state["tools"]],
            "char_count": len(prompt_text),
            "estimated_tokens": est_tokens,
            "state_path": str(args.state or ""),
            "prompt": prompt_text,
        }, ensure_ascii=False))
    else:
        sys.stdout.write(prompt_text)
        if copied:
            sys.stderr.write(f"[context_engine] copied {len(copied)} fonts -> {args.copy_fonts}\n")
    return 0


def cmd_patch(args: argparse.Namespace) -> int:
    sp = Path(args.state)
    if not sp.exists():
        print(json.dumps({"ok": False, "error": f"STATE_NOT_FOUND: {sp}"}, ensure_ascii=False))
        return 1
    old_state = json.loads(sp.read_text(encoding="utf-8-sig"))

    # If format changes and user didn't pass explicit --size, reset size so new format default applies
    new_fmt = args.format if args.format is not None else old_state.get("format")
    if args.size is not None:
        new_size = args.size
    elif args.format is not None and args.format != old_state.get("format"):
        new_size = None
    else:
        new_size = old_state.get("size")

    new_brief = args.brief if args.brief is not None else old_state.get("brief", "")
    new_style = args.style if args.style is not None else old_state.get("style")
    new_mood = args.mood if args.mood is not None else old_state.get("mood")
    new_assets = args.assets if args.assets is not None else old_state.get("assets")
    new_exclude = args.exclude if args.exclude is not None else old_state.get("exclude")

    new_state, cards = _build_state(
        brief=new_brief,
        fmt_raw=new_fmt,
        size_raw=new_size,
        style_raw=new_style,
        mood_raw=new_mood,
        assets_raw=new_assets,
        exclude_raw=new_exclude,
        turn=int(old_state.get("turn", 1)) + 1,
    )

    changed: list[str] = []
    if new_state["format"] != old_state.get("format"):
        changed.append("format")
    if new_state["size"] != old_state.get("size"):
        changed.append("size")
    if (
        new_state["resolved_style"]["profile_key"] != old_state.get("resolved_style", {}).get("profile_key")
        or new_state["resolved_style"]["user_intent"] != old_state.get("resolved_style", {}).get("user_intent")
    ):
        changed.append("style")
    if new_state["resolved_mood"]["slug"] != old_state.get("resolved_mood", {}).get("slug"):
        changed.append("mood")
    if new_state["assets"] != old_state.get("assets"):
        changed.append("assets")
    if new_state["exclude"] != old_state.get("exclude"):
        changed.append("exclude")

    old_font_files = {f["file"] for f in old_state.get("fonts") or []}
    delta_fonts = [f for f in new_state["fonts"] if f["file"] not in old_font_files]
    copied = _copy_fonts_to(delta_fonts, args.copy_fonts)

    patch_text = _render_patch_prompt(old_state, new_state, changed, cards)
    full_text = _render_full_prompt(new_state, cards)
    patch_tokens = _estimate_tokens(patch_text)
    full_tokens = _estimate_tokens(full_text)
    saved_pct = round((1.0 - patch_tokens / max(1, full_tokens)) * 100, 1)

    sp.write_text(json.dumps(new_state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(patch_text, encoding="utf-8")

    if args.json:
        print(json.dumps({
            "ok": True,
            "mode": "patch",
            "turn": new_state["turn"],
            "changed_fields": changed,
            "format": new_state["format"],
            "size": new_state["size"],
            "style_profile": new_state["resolved_style"]["profile_key"],
            "delta_fonts": [f["file"] for f in delta_fonts],
            "copied_fonts": copied,
            "patch_chars": len(patch_text),
            "full_chars": len(full_text),
            "patch_tokens_est": patch_tokens,
            "full_tokens_est": full_tokens,
            "saved_pct": saved_pct,
            "prompt": patch_text,
        }, ensure_ascii=False))
    else:
        sys.stdout.write(patch_text)
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    sp = Path(args.state)
    if not sp.exists():
        print(json.dumps({"ok": False, "error": f"STATE_NOT_FOUND: {sp}"}, ensure_ascii=False))
        return 1
    st = json.loads(sp.read_text(encoding="utf-8-sig"))
    print(json.dumps({
        "ok": True,
        "turn": st.get("turn"),
        "format": st.get("format"),
        "size": st.get("size"),
        "style": st.get("resolved_style", {}).get("user_intent"),
        "style_profile": st.get("resolved_style", {}).get("profile_key"),
        "mood": st.get("resolved_mood", {}).get("label"),
        "fonts": [f["file"] for f in st.get("fonts") or []],
        "tools": [t["key"] for t in st.get("tools") or []],
    }, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="artboard V2.2.4 动态按需上下文拼装与增量热切换引擎")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("compile", help="首轮根据问卷参数动态拼装专属提示词")
    c.add_argument("--brief", default="", help="一句话主题/文案概要")
    c.add_argument("--format", default="", help="载体：poster / gzh_long / xhs / kv / gzh / banner 等")
    c.add_argument("--size", default="", help="逻辑画布尺寸，如 1080x1440 或 640x2400")
    c.add_argument("--style", default="", help="自然语言风格或风格 slug，留空则自动路由")
    c.add_argument("--mood", default="", help="氛围情绪关键词（可选）")
    c.add_argument("--assets", default="", help="已有素材类型，如 photo,logo,qr（可选）")
    c.add_argument("--exclude", default="", help="明确不要出现的元素（可选）")
    c.add_argument("--state", default="", help="保存状态快照的 JSON 路径（支持后续 patch 热切换）")
    c.add_argument("--copy-fonts", default="", help="自动将命中的本地字体拷贝到指定目录（如 proj/src/fonts）")
    c.add_argument("--out", default="", help="将拼装后的提示词同时写入指定文件")
    c.add_argument("--json", action="store_true", help="以 JSON 格式输出元数据与提示词")

    pt = sub.add_parser("patch", help="中途局部改风格/改载体/改氛围，仅输出差量补丁")
    pt.add_argument("--state", required=True, help="既有 artboard_state.json 路径")
    pt.add_argument("--brief", default=None)
    pt.add_argument("--format", default=None)
    pt.add_argument("--size", default=None)
    pt.add_argument("--style", default=None)
    pt.add_argument("--mood", default=None)
    pt.add_argument("--assets", default=None)
    pt.add_argument("--exclude", default=None)
    pt.add_argument("--copy-fonts", default="", help="仅将新增字体拷贝到指定目录")
    pt.add_argument("--out", default="")
    pt.add_argument("--json", action="store_true")

    ins = sub.add_parser("inspect", help="查看状态快照摘要")
    ins.add_argument("--state", required=True)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "compile":
        return cmd_compile(args)
    if args.cmd == "patch":
        return cmd_patch(args)
    if args.cmd == "inspect":
        return cmd_inspect(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
