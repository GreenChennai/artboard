#!/usr/bin/env python3
"""artboard V2.2.7 快慢双轨动态上下文拼装、深度分册路由与增量热切换引擎。

核心能力:
  1. compile : 支持 --mode fast（默认极速低 Token 拼装）与 --mode deep（深度分册路由，
               按需精准返回核心 references/*.md 清单与高阶工艺工具链），并持久化状态。
  2. route   : 根据需求自动判定推荐轨道（fast vs deep）并列出最小必要分册组合。
  3. patch   : 读取既有 --state 快照，仅对中途变更的风格/载体/氛围/尺寸/轨道计算差量，
               输出极简增量补丁（REVOKE 旧约束 + INJECT 新差量），免去全量上下文重载。
  4. inspect : 查看当前 state 快照摘要。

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
PRODUCT_VERSION = re.search(r'(?m)^version:\s*(\d+\.\d+\.\d+)$', (ROOT / 'SKILL.md').read_text(encoding='utf-8')).group(1)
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
    "吧唧": "acg_merch",
    "徽章": "acg_merch",
    "镭射票": "acg_merch",
    "票根": "acg_merch",
    "谷子": "acg_merch",
    "周边": "acg_merch",
    "色纸": "acg_merch",
    "acg_merch": "acg_merch",
    "acg-merch": "acg_merch",
    "手幅": "fandom_banner",
    "应援手幅": "fandom_banner",
    "饭圈": "fandom_banner",
    "fandom_banner": "fandom_banner",
    "svg_painting": "svg_painting",
    "纯svg": "svg_painting",
    "笔触svg": "svg_painting",
    "地图": "map",
    "区位图": "map",
    "map": "map",
    "h5": "h5",
    "交互h5": "h5",
    "交互 h5": "h5",
    "落地页": "h5",
    "animation": "animation",
    "动效": "animation",
    "动效视频": "animation",
    "wechat_article": "wechat_article",
    "公众号正文": "wechat_article",
    "正文排版": "wechat_article",
}

VIRTUAL_FORMATS = {
    "acg_merch": {"name_zh": "二次元谷子周边", "w": 1200, "h": 1600, "scale": 2, "safe_area": {"note": "58mm 吧唧留 Ø70mm 卷边出血，1:3 镭射票四边留 4mm 安全距"}},
    "fandom_banner": {"name_zh": "饭圈双面应援手幅", "w": 1800, "h": 600, "scale": 2, "safe_area": {"note": "1:3 比例（450×150mm / 420×140mm），四周留 10mm 握持安全区"}},
    "svg_painting": {"name_zh": "纯 SVG 笔触绘画", "w": 1200, "h": 1600, "scale": 1, "safe_area": {"note": "纯矢量零位图，严禁内嵌 base64 或外链图片"}},
    "map": {"name_zh": "商业地图 / 区位图", "w": 1200, "h": 1600, "scale": 2, "safe_area": {"note": "图例、比例尺、指北针与关键地名避开四边 ≥48px 安全区"}},
    "h5": {"name_zh": "交互式营销 H5 / 落地页", "w": 390, "h": 844, "scale": 2, "safe_area": {"note": "375–430px 移动端视口，触控目标 ≥44px，底部避让安全区"}},
    "animation": {"name_zh": "动效视频 / 动态海报", "w": 1920, "h": 1080, "scale": 1, "safe_area": {"note": "16:9 时间轴构图，关键文字与 Logo 距四边 ≥80px"}},
    "wechat_article": {"name_zh": "公众号正文富文本排版", "w": 677, "h": 1200, "scale": 1, "safe_area": {"note": "适配 375/430/677px 三档手机宽度，正文左右留白 16–24px"}},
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
    "GreatVibes-Regular.ttf": (400, True),
    "PlayfairDisplay-VF.ttf": (400, False),
    "PlayfairDisplay-Italic-VF.ttf": (400, False),
    "Syne-VF.ttf": (700, False),
    "CherryBombOne-Regular.ttf": (400, True),
    "Bungee-Regular.ttf": (400, True),
    "PressStart2P-Regular.ttf": (400, True),
    "fusion-pixel-12px-proportional-zh_hans.ttf": (400, True),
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
    formats = dict(formats_reg.get("formats") or {})
    for vk, vd in VIRTUAL_FORMATS.items():
        formats.setdefault(vk, vd)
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
    if any(k in b_low for k in ("手幅", "应援手幅", "饭圈")):
        return "fandom_banner", formats.get("fandom_banner", VIRTUAL_FORMATS["fandom_banner"])
    if any(k in b_low for k in ("吧唧", "镭射票", "票根", "色纸", "谷子周边")):
        return "acg_merch", formats.get("acg_merch", VIRTUAL_FORMATS["acg_merch"])
    if any(k in b_low for k in ("纯svg", "纯 svg", "笔触", "油画矢量", "蒙娜丽莎")):
        return "svg_painting", formats.get("svg_painting", VIRTUAL_FORMATS["svg_painting"])
    if any(k in b_low for k in ("公众号长图", "纯图长图", "长图", "长图文")):
        return "gzh_long", formats.get("gzh_long", {})
    if any(k in b_low for k in ("公众号封面", "双封面")):
        return "gzh", formats.get("gzh", {})
    if any(k in b_low for k in ("小红书", "xhs")):
        return "xhs", formats.get("xhs", {})
    if any(k in b_low for k in ("16:9", "横版", "kv", "宽屏")):
        return "kv", formats.get("kv", {})
    return "poster", formats.get("poster", {"name_zh": "竖版海报", "w": 1080, "h": 1440, "scale": 2})


STYLE_ROUTER_FORMAT_MAP = {
    "gzh_long": "poster",
    "acg_merch": "square",
    "fandom_banner": "banner",
    "svg_painting": "poster",
    "map": "poster",
    "h5": "vertical",
    "animation": "vertical",
    "wechat_article": "poster",
}


def _keyword_hit(keyword: str, text: str) -> bool:
    """中文按子串匹配；纯 ASCII 关键词按词边界匹配，避免 map 误中 bitmap。"""
    k = str(keyword or "").strip().lower()
    if not k:
        return False
    if re.fullmatch(r"[a-z0-9][a-z0-9 \-_/]*", k):
        return re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", text) is not None
    return k in text


def _compat_route_format(fmt_key: str, formats_reg: dict[str, Any]) -> tuple[str, str | None]:
    """把 context_engine 的虚拟/扩展载体映射为 style_router 可识别的 25 套格式。"""
    fmts = formats_reg.get("formats") or {}
    # gzh_long 虽在 formats-registry 中存在，但 52 套风格未声明该 format，统一按同媒介家族映射为 poster
    if fmt_key in STYLE_ROUTER_FORMAT_MAP:
        mapped = STYLE_ROUTER_FORMAT_MAP[fmt_key]
        if mapped not in fmts:
            mapped = next(iter(fmts), "poster")
        return mapped, f"载体 {fmt_key} 按同媒介家族映射为 {mapped}"
    if fmt_key in fmts:
        return fmt_key, None
    mapped = STYLE_ROUTER_FORMAT_MAP.get(fmt_key, "poster")
    if mapped not in fmts:
        mapped = next(iter(fmts), "poster")
    return mapped, f"载体 {fmt_key} 按同媒介家族映射为 {mapped}"


def _resolve_style(
    raw_style: str | None,
    brief: str,
    fmt_key: str,
    mood_raw: str | None,
    cards: dict[str, Any],
    styles_reg: dict[str, Any],
    formats_reg: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    profiles = cards.get("style_profiles") or {}
    style_input = (raw_style or "").strip()
    query = f"{style_input} {brief or ''}".lower()

    # 1. 先评估本地高审美风格画像（显式 style 输入加权，brief 别名次之）
    best_key = None
    best_score = 0
    best_terms: list[str] = []
    for key, prof in profiles.items():
        score = 0
        terms: list[str] = []
        if style_input and style_input.lower() == key:
            score += 100
            terms.append(f"exact:{key}")
        for alias in prof.get("aliases") or []:
            al = alias.lower()
            if style_input and al in style_input.lower():
                score += 30 + len(al)
                terms.append(f"style:{alias}")
            elif al in query:
                score += 10 + len(al)
                terms.append(f"brief:{alias}")
        if score > best_score:
            best_score = score
            best_key = key
            best_terms = terms

    style_routing: dict[str, Any] = {
        "engine": "style_router.route_style",
        "ok": False,
        "source": None,
        "slug": None,
        "name_zh": None,
        "profile_key": None,
        "recommendations": [],
        "routing_reason": "",
        "fallback_reason": None,
        "degraded": False,
        "error": None,
        "query": "",
        "format": None,
        "domain": None,
        "mood": None,
    }
    reg_hit: dict[str, Any] | None = None

    # 2. 接入真实 style_router.route_style 并读取 stage2.recommendations[].slug
    try:
        if str(SCRIPTS_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPTS_DIR))
        import style_router

        slug = style_router.resolve_style_slug(style_input, styles_reg) if style_input else None
        if slug:
            for st in styles_reg.get("styles", []):
                if st.get("slug") == slug:
                    reg_hit = st
                    break
            if reg_hit is not None:
                style_routing.update({
                    "ok": True,
                    "source": "explicit_registry_slug",
                    "slug": slug,
                    "name_zh": reg_hit.get("name_zh"),
                    "routing_reason": f"显式风格 '{style_input}' 命中风格注册表 slug={slug}（{reg_hit.get('name_zh', '')}）",
                })

        if reg_hit is None:
            route_query = f"{style_input} {brief or ''}".strip() or "现代海报"
            route_fmt, fmt_note = _compat_route_format(fmt_key, formats_reg)
            style_routing["query"] = route_query
            style_routing["format"] = route_fmt
            routed = style_router.route_style(
                brief=route_query,
                format=route_fmt,
                mood=mood_raw or None,
                top=1,
            )
            if not isinstance(routed, dict):
                raise TypeError("route_style returned non-dict")
            stage1 = routed.get("stage1") or {}
            stage2 = routed.get("stage2") or {}
            recs = stage2.get("recommendations") or []
            if not isinstance(recs, list):
                recs = []
            rec_summary = [
                {
                    "rank": rec.get("rank"),
                    "slug": rec.get("slug"),
                    "name_zh": rec.get("name_zh"),
                    "score": rec.get("score"),
                    "reason": rec.get("reason", ""),
                }
                for rec in recs
                if isinstance(rec, dict)
            ]
            style_routing["recommendations"] = rec_summary
            style_routing["domain"] = stage1.get("domain")
            style_routing["mood"] = stage2.get("mood")
            if not rec_summary:
                style_routing.update({
                    "ok": False,
                    "degraded": True,
                    "error": "NO_RECOMMENDATION",
                    "fallback_reason": "style_router.route_style 返回空 recommendations",
                    "routing_reason": "style_router.route_style 无推荐结果，回落本地风格画像/兜底画像",
                })
            else:
                rec0 = rec_summary[0]
                slug = rec0.get("slug")
                for st in styles_reg.get("styles", []):
                    if st.get("slug") == slug:
                        reg_hit = st
                        break
                if reg_hit is None:
                    style_routing.update({
                        "ok": False,
                        "degraded": True,
                        "error": "UNKNOWN_RECOMMENDED_SLUG",
                        "fallback_reason": f"style_router.route_style 推荐 slug={slug} 未在 styles-registry 中找到",
                        "routing_reason": "style_router 推荐结果无法解析，回落本地风格画像/兜底画像",
                    })
                else:
                    note = f"；{fmt_note}" if fmt_note else ""
                    reason = rec0.get("reason") or ""
                    name_zh = rec0.get("name_zh") or reg_hit.get("name_zh")
                    style_routing.update({
                        "ok": True,
                        "source": "style_router.route_style",
                        "slug": slug,
                        "name_zh": name_zh,
                        "routing_reason": f"style_router.route_style 推荐 {slug}（{name_zh or ''}）" + (f"：{reason}" if reason else "") + note,
                    })
                    if fmt_note:
                        style_routing["format_note"] = fmt_note
    except Exception as exc:
        code = getattr(exc, "code", type(exc).__name__)
        hint = getattr(exc, "hint", "")
        msg = f"{code}: {exc}" + (f"（{hint}）" if hint else "")
        style_routing.update({
            "ok": False,
            "degraded": True,
            "error": code,
            "fallback_reason": f"style_router.route_style 调用失败: {msg}",
            "routing_reason": "style_router 路由异常，回落本地风格画像/兜底画像",
        })

    if best_key and best_score >= 12:
        prof = dict(profiles[best_key])
        prof["profile_key"] = best_key
        prof["user_intent"] = style_input or prof["name"]
        prof["profile_basis"] = f"本地风格画像命中 {best_key}（score={best_score}，依据={', '.join(best_terms[:4])}）"
        if style_routing.get("routing_reason"):
            prof["routing_reason"] = f"{prof['profile_basis']}；{style_routing['routing_reason']}"
        else:
            prof["routing_reason"] = prof["profile_basis"]
        if reg_hit:
            prof["registry_slug"] = reg_hit.get("slug")
            prof["registry_palette"] = reg_hit.get("palette")
        style_routing["profile_key"] = best_key
        style_routing["routing_reason"] = prof["routing_reason"]
        return prof, style_routing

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
        if not style_routing.get("routing_reason"):
            style_routing["routing_reason"] = f"采用 style_router 推荐风格 {reg_hit.get('slug')} 作为兜底画像"
    else:
        if not style_routing.get("routing_reason"):
            style_routing["routing_reason"] = "使用通用商业品牌画像 modern-brand-product 兜底"
        if not style_routing.get("fallback_reason"):
            style_routing["fallback_reason"] = "未命中风格注册表且本地风格画像无足够匹配，回落 modern-brand-product 通用画像"
        style_routing["degraded"] = True
    style_routing["profile_key"] = fallback["profile_key"]
    fallback["routing_reason"] = style_routing.get("routing_reason", "")
    return fallback, style_routing


def _resolve_mood(raw_mood: str | None, moods_reg: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    raw = (raw_mood or "").strip()
    if not raw:
        return {"slug": "auto", "label": "随题材与风格自然呈现", "hint": ""}, {
            "resolved": True, "raw": raw, "source": "default", "error": None, "degraded": False,
        }
    try:
        if str(SCRIPTS_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPTS_DIR))
        import style_router

        m, match = style_router.resolve_mood(raw, moods_reg)
        if m:
            name_zh = m.get("name_zh", raw)
            label = f"{name_zh} ({raw})" if name_zh != raw else raw
            return {
                "slug": m.get("slug", raw),
                "label": label,
                "hint": m.get("shadow_note") or (m.get("hsb_target") or {}).get("note", ""),
            }, {"resolved": True, "raw": raw, "source": match or "keyword", "error": None, "degraded": False}
        return {"slug": raw, "label": raw, "hint": ""}, {
            "resolved": False, "raw": raw, "source": None,
            "error": f"UNKNOWN_MOOD: 未在 moods-registry 中识别氛围 '{raw}'",
            "degraded": True,
        }
    except Exception as exc:
        return {"slug": raw, "label": raw, "hint": ""}, {
            "resolved": False, "raw": raw, "source": None,
            "error": f"mood 解析异常: {type(exc).__name__}: {exc}",
            "degraded": True,
        }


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
    root_posix = str(ROOT).replace("\\", "/")
    out = []
    for k in want[:4]:
        item = snippets[k]
        cmd = (
            item["cmd"]
            .replace("{SCRIPTS}", scripts_posix)
            .replace("{ROOT}", root_posix)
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


def _resolve_deep_route(
    brief: str,
    fmt_key: str,
    style_raw: str | None,
    style_prof: dict[str, Any],
    cards: dict[str, Any],
    requested_mode: str | None = None,
) -> dict[str, Any]:
    """根据内容语义、载体与显式模式解析深度分册路由。

    优先级：显式用户意图（--mode / 显式 style） > 内容专项（brief/style 关键词） > 载体形状。
    banner 等泛化载体形状不能单独触发饭圈应援/手幅专项；显式 --mode 必须被尊重。
    """
    routes = cards.get("deep_routes") or []
    brief_low = (brief or "").lower()
    style_low = (style_raw or "").lower()
    matched: list[dict[str, Any]] = []
    domain_triggers: list[dict[str, Any]] = []

    for r in routes:
        rid = str(r.get("id", ""))
        if rid == "deep-craft-general":
            continue
        route_triggers: list[dict[str, Any]] = []
        for kw in r.get("keywords") or []:
            kw_s = str(kw)
            in_brief = _keyword_hit(kw_s, brief_low)
            in_style = _keyword_hit(kw_s, style_low)
            if in_brief or in_style:
                source = "brief+style" if (in_brief and in_style) else ("brief" if in_brief else "style")
                route_triggers.append({
                    "route_id": rid,
                    "label": r.get("label", ""),
                    "kind": "keyword",
                    "trigger": kw_s,
                    "source": source,
                })
        # 载体形状只作辅助触发：banner / 手幅形状不能单独触发饭圈应援专项，必须由 brief/style 内容语义触发。
        if rid != "fandom-support" and fmt_key in (r.get("formats") or []):
            route_triggers.append({
                "route_id": rid,
                "label": r.get("label", ""),
                "kind": "format",
                "trigger": fmt_key,
                "source": "format",
            })
        if route_triggers:
            matched.append(r)
            domain_triggers.extend(route_triggers)

    general_route = next((r for r in routes if r.get("id") == "deep-craft-general"), None)
    general_triggers: list[dict[str, Any]] = []
    if general_route:
        for kw in general_route.get("keywords") or []:
            kw_s = str(kw)
            in_brief = _keyword_hit(kw_s, brief_low)
            in_style = _keyword_hit(kw_s, style_low)
            if in_brief or in_style:
                source = "brief+style" if (in_brief and in_style) else ("brief" if in_brief else "style")
                general_triggers.append({
                    "route_id": "deep-craft-general",
                    "label": general_route.get("label", ""),
                    "kind": "keyword",
                    "trigger": kw_s,
                    "source": source,
                })
    explicit_deep_kw = bool(general_triggers)

    mode_explicit = requested_mode in ("fast", "deep")
    if mode_explicit:
        mode = str(requested_mode)
        mode_source = "explicit"
    else:
        mode = "deep" if (matched or explicit_deep_kw) else "fast"
        mode_source = "auto"
    recommended_track = mode
    specialist_matched = bool(matched)

    upgrade_suggestion: dict[str, Any] | None = None
    if mode_explicit and mode == "fast" and (specialist_matched or explicit_deep_kw):
        why_bits = []
        if specialist_matched:
            why_bits.append("命中内容专项：" + "、".join(str(r.get("label", "")) for r in matched))
        if explicit_deep_kw:
            why_bits.append("命中复杂度关键词：" + "、".join(t["trigger"] for t in general_triggers[:3]))
        upgrade_suggestion = {
            "suggested_mode": "deep",
            "reason": "；".join(why_bits) + "。当前显式 --mode fast 已被尊重，轨道保持 fast；如需按专项工艺深修可改用 --mode deep。",
            "matched_routes": [str(r.get("id", "")) for r in matched],
        }

    if mode == "deep" and not specialist_matched and general_route:
        matched.append(general_route)
        if general_triggers:
            domain_triggers.extend(general_triggers)
        else:
            domain_triggers.append({
                "route_id": "deep-craft-general",
                "label": general_route.get("label", ""),
                "kind": "explicit_mode" if mode_explicit else "auto",
                "trigger": "--mode deep" if mode_explicit else "auto_deep",
                "source": "explicit_mode" if mode_explicit else "auto",
            })

    handbooks: list[dict[str, Any]] = []
    seen_hb: set[str] = set()
    typography_constraints: list[str] = []
    seen_typo: set[str] = set()
    delivery_types: list[str] = []
    for r in matched:
        for rel_hb in r.get("handbooks") or []:
            if rel_hb in seen_hb:
                continue
            seen_hb.add(rel_hb)
            abs_hb = ROOT / rel_hb
            handbooks.append({
                "path": rel_hb,
                "abs_path": str(abs_hb).replace("\\", "/"),
                "exists": abs_hb.exists(),
                "reason": r.get("why", r.get("label", "")),
                "route_id": r.get("id", ""),
            })
            if len(handbooks) >= 4:
                break
        for t in r.get("typography") or []:
            ts = str(t)
            if ts and ts not in seen_typo:
                seen_typo.add(ts)
                typography_constraints.append(ts)
        for d in r.get("delivery_types") or []:
            ds = str(d)
            if ds and ds not in delivery_types:
                delivery_types.append(ds)
        if len(handbooks) >= 4:
            break

    fmt_card = (cards.get("format_cards") or {}).get(fmt_key) or (cards.get("format_cards") or {}).get("default", {})
    for item in fmt_card.get("rhythm") or []:
        label = f"载体排版[{fmt_key}]：{item}"
        if label not in seen_typo:
            seen_typo.add(label)
            typography_constraints.append(label)
    if not delivery_types:
        delivery_types = [f"{fmt_key}_static"]

    missing_hb = [h["path"] for h in handbooks if not h.get("exists")]
    domain_degraded = bool(missing_hb)
    domain_fallback_reason = f"命中的专项分册缺失: {', '.join(missing_hb)}" if missing_hb else None

    if specialist_matched:
        trigger_summary = []
        for t in domain_triggers:
            if t.get("route_id") == "deep-craft-general":
                continue
            item = f"{t['trigger']}({t['source']}/{t['kind']})"
            if item not in trigger_summary:
                trigger_summary.append(item)
        base_reason = (
            f"内容专项命中：{'、'.join(str(r.get('label', '')) for r in matched)}；"
            f"触发依据：{', '.join(trigger_summary[:6])}"
        )
    elif mode == "deep":
        if explicit_deep_kw:
            base_reason = "命中通用复杂度关键词，加载 deep-craft-general"
        else:
            base_reason = "显式 --mode deep 但未命中内容专项关键词，加载通用深度分册 deep-craft-general"
    else:
        base_reason = "未命中内容专项与复杂度关键词，按默认规则选择快轨"

    if upgrade_suggestion:
        routing_reason = f"{base_reason}；显式 --mode fast 被尊重，轨道=fast，并附升级建议 --mode deep"
    else:
        routing_reason = f"{base_reason}；轨道={mode}（{mode_source}）"

    return {
        "mode": mode,
        "mode_explicit": mode_explicit,
        "mode_source": mode_source,
        "requested_mode": requested_mode,
        "recommended_track": recommended_track,
        "matched_routes": [r.get("id") for r in matched],
        "matched_labels": [r.get("label") for r in matched],
        "handbooks": handbooks,
        "domain_triggers": domain_triggers,
        "typography_constraints": typography_constraints,
        "delivery_types": delivery_types,
        "upgrade_suggestion": upgrade_suggestion,
        "routing_reason": routing_reason,
        "fallback_reason": domain_fallback_reason,
        "degraded": domain_degraded,
    }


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
    track_tag = "慢轨·深度分册" if state.get("mode") == "deep" else "快轨·灵感直出"
    parts.append(f"# Artboard V{PRODUCT_VERSION} 专属艺术总监简报 [{fmt['label']} · {state['size']} · {track_tag}]")
    parts.append("")

    spark = cards.get("creative_spark") or {}
    if spark:
        parts.append("## 1. 导演创意火花（Director's Spark — 写 HTML 前先锁定惊艳点，拒绝平庸安全模版）")
        if spark.get("mantra"):
            parts.append(f"> {spark['mantra']}")
        for q in spark.get("three_questions") or []:
            parts.append(f"- {q}")
        parts.append("")

    parts.append("## 2. 风格美学基因与情绪张力（构图自由发挥，仅借气质与质感，绝不套死剧本）")
    parts.append(f"- **核心风格锚点**：{style['user_intent']}（匹配谱系：{style['name']}）")
    if mood["slug"] != "auto":
        parts.append(f"- **氛围情绪**：{mood['label']}" + (f" — {mood['hint']}" if mood["hint"] else ""))
    for s in style.get("soul") or []:
        parts.append(f"- {s}")
    if style.get("palette_hint"):
        parts.append(f"- **色彩张力方向**：{style['palette_hint']}")
    if state.get("exclude"):
        parts.append(f"- **明确避让**：{state['exclude']}")
    for av in (style.get("avoid") or [])[:2]:
        parts.append(f"- **避坑提示**：{av}")

    parts.append("")
    parts.append(f"## 3. 载体规格与构图节奏（{fmt['label']} · {state['w']}×{state['h']}）")
    safe = fmt.get("safe_note") or "四边留白 ≥6%"
    parts.append(f"- **画布与导出**：逻辑画布 `{state['w']}×{state['h']}px`，建议 `2×` 导出高清 PNG；安全区：{safe}")
    for r in fmt_card.get("rhythm") or []:
        parts.append(f"- {r}")
    route_typo = [c for c in (state.get("typography_constraints") or []) if not str(c).startswith("载体排版[")]
    if route_typo:
        parts.append("- **专项排版约束**：")
        for c in route_typo:
            parts.append(f"  - {c}")
    if state.get("delivery_types"):
        parts.append(f"- **交付类型**：{', '.join(state['delivery_types'])}")

    parts.append("")
    parts.append("## 4. 本机直用字体（复制至项目 `src/fonts/` 并 `@font-face` 引用；根容器写 `font-synthesis: none;`）")
    parts.extend(_format_font_lines(state["fonts"]))

    parts.append("")
    parts.append("## 5. 质感与工艺工具箱（按需调用真物理材质/矢量/测宽工具拉高上限，严禁手写 Playwright 截图脚本）")
    for t in state["tools"]:
        parts.append(f"- **{t['label']}**（{t['when']}）：`{t['cmd']}`")
    parts.append(
        f"- **一键 2× 高清导出 + 溢出/物理穿帮/孤字机检（静态 PNG/JPG 唯一首选，~6s）**：\n"
        f"  `python \"{scripts_posix}/quick_render.py\" --source <proj>/src/index.html --output <最终成品路径.png> --width {state['w']} --height {state['h']} --scale 2`"
    )
    parts.append(
        f"- （PDF/AI/SVG/CMYK/MP4 用 `export.py`；交互式浏览对照、微调元素位置/文案或 3D 预览用 `tools/studio/studio_server.py`）"
    )

    parts.append("")
    parts.append("## 6. 仅此 5 条物理与事实底线（其余审美表达完全开放，大胆创作）")
    rules = cards.get("first_principles") or cards.get("commercial_floor") or []
    for idx, rule in enumerate(rules, 1):
        parts.append(f"{idx}. {rule}")
    if spark.get("wow_factor_gate"):
        parts.append(f"- **惊艳度自检（Wow-Factor Gate）**：{spark['wow_factor_gate']}")

    deep_info = state.get("deep_route") or {}
    hbs = deep_info.get("handbooks") or []
    if state.get("mode") == "deep" and hbs:
        parts.append("")
        parts.append("## 7. 深度分册路由（慢轨按需精读清单 — 精准精读下列分册，不漫游无关文件）")
        for hb in hbs:
            parts.append(f"- `{hb['path']}`（{hb['reason']}）")
    elif state.get("mode") == "fast" and (
        (deep_info.get("recommended_track") == "deep" and hbs)
        or (deep_info.get("upgrade_suggestion") and hbs)
    ):
        hb_list = "、".join(f"`{h['path']}`" for h in hbs[:2])
        parts.append("")
        parts.append(f"> **深度分册提示**：本任务命中专项高阶工艺（{', '.join(deep_info.get('matched_labels') or [])}）；如需精细打磨，可追加 `--mode deep` 或直接按需精读 {hb_list}。")

    return "\n".join(parts) + "\n"


def _render_patch_prompt(
    old_state: dict[str, Any],
    new_state: dict[str, Any],
    changed: list[str],
    cards: dict[str, Any],
) -> str:
    scripts_posix = str(SCRIPTS_DIR).replace("\\", "/")
    unchanged = [k for k in ("brief", "format", "size", "style", "mood", "assets", "exclude") if k not in changed]

    parts: list[str] = []
    parts.append(f"# Artboard V{PRODUCT_VERSION} 增量热切换补丁（Turn {old_state.get('turn', 1)} → {new_state.get('turn', 2)}）")
    parts.append("")
    parts.append("## [UNCHANGED — 直接沿用，无需重查]")
    if unchanged:
        summary_map = {
            "brief": f"主题={new_state.get('brief') or '沿用'}",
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
    if "brief" in changed:
        parts.append(f"- 废弃旧主题 brief「{old_state.get('brief', '')}」及其内容专项、排版与交付假设。")
    if "style" in changed:
        parts.append(
            f"- 废弃旧风格「{old_state['resolved_style']['user_intent']}」的色板、视觉手法与风格定位。"
        )
    if "format" in changed or "size" in changed:
        parts.append(
            f"- 废弃旧画布 `{old_state['resolved_format']['label']} ({old_state['size']})` 的版面结构与比例假设。"
        )
    if "brief" in changed or "domain" in changed:
        old_labels = (old_state.get("deep_route") or {}).get("matched_labels") or []
        old_hbs = [h.get("path") for h in (old_state.get("deep_route") or {}).get("handbooks") or []]
        if old_labels:
            parts.append(f"- 清除旧专项领域：{'、'.join(old_labels)}。")
        if old_hbs:
            parts.append(f"- 不再沿用旧必读分册：{', '.join(old_hbs)}。")
    if "typography" in changed or "brief" in changed or "format" in changed:
        old_typo = old_state.get("typography_constraints") or []
        if old_typo:
            parts.append(f"- 废弃旧排版约束 {len(old_typo)} 条（含旧载体节奏与专项排版规范）。")
    if "delivery" in changed or "brief" in changed or "format" in changed:
        old_del = old_state.get("delivery_types") or []
        if old_del:
            parts.append(f"- 废弃旧交付类型：{', '.join(old_del)}。")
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

    if "brief" in changed:
        parts.append(f"### 新主题 brief\n- {new_state.get('brief', '')}")

    domain_section_emitted = False
    if "brief" in changed or "domain" in changed or "typography" in changed or "delivery" in changed:
        deep = new_state.get("deep_route") or {}
        if deep.get("matched_routes"):
            parts.append(f"### 新专项领域：{'、'.join(deep.get('matched_labels') or [])}")
            for tr in new_state.get("domain_triggers") or []:
                parts.append(f"- 触发 {tr.get('trigger')}（{tr.get('source')}/{tr.get('kind')}）→ {tr.get('label')}")
            for hb in deep.get("handbooks") or []:
                parts.append(f"- `{hb['path']}`（{hb['reason']}）")
            domain_section_emitted = True
        elif "brief" in changed or "domain" in changed:
            parts.append("### 新专项领域：无（未命中内容专项/复杂度关键词）")
        route_typo = [c for c in (new_state.get("typography_constraints") or []) if not str(c).startswith("载体排版[")]
        if route_typo:
            parts.append("### 新专项排版约束")
            for c in route_typo:
                parts.append(f"- {c}")
        if new_state.get("delivery_types"):
            parts.append(f"### 新交付类型：{', '.join(new_state['delivery_types'])}")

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

    if "mode" in changed and new_state.get("mode") == "deep" and not domain_section_emitted:
        hbs = (new_state.get("deep_route") or {}).get("handbooks") or []
        if hbs:
            parts.append("### 升级为慢轨深度精修：按需精读以下分册")
            for hb in hbs:
                parts.append(f"- `{hb['path']}`（{hb['reason']}）")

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
    mode: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    cards = _load_json(CARDS_PATH)
    formats_reg = _load_json(REG_DIR / "formats-registry.json")
    styles_reg = _load_json(REG_DIR / "styles-registry.json")
    moods_reg = _load_json(REG_DIR / "moods-registry.json")
    local_fonts = _index_local_fonts()

    fmt_key, fmt_data = _resolve_format(fmt_raw, brief, formats_reg)
    w, h, size_norm = _parse_size(size_raw, fmt_data)
    style_prof, style_routing = _resolve_style(style_raw, brief, fmt_key, mood_raw, cards, styles_reg, formats_reg)
    mood_obj, mood_routing = _resolve_mood(mood_raw, moods_reg)
    fonts = _resolve_fonts(style_prof, local_fonts)
    tools = _select_tools(style_prof, assets_raw, brief, cards, w=w, h=h)
    deep_route = _resolve_deep_route(brief, fmt_key, style_raw, style_prof, cards, requested_mode=mode)

    fallback_parts: list[str] = []
    if style_routing.get("fallback_reason"):
        fallback_parts.append(str(style_routing["fallback_reason"]))
    if deep_route.get("fallback_reason"):
        fallback_parts.append(str(deep_route["fallback_reason"]))
    if not mood_routing.get("resolved"):
        fallback_parts.append(str(mood_routing.get("error") or f"UNKNOWN_MOOD: {mood_raw}"))
    degraded = bool(
        style_routing.get("degraded")
        or deep_route.get("degraded")
        or not mood_routing.get("resolved")
    )

    routing_bits: list[str] = []
    style_basis = style_routing.get("routing_reason") or style_prof.get("profile_key") or ""
    routing_bits.append(f"风格：{style_basis}")
    routing_bits.append(f"领域：{deep_route.get('routing_reason', '')}")
    routing_reason = "；".join(b for b in routing_bits if b)

    safe_area = fmt_data.get("safe_area") or {}
    state = {
        "version": PRODUCT_VERSION,
        "mode": deep_route["mode"],
        "mode_explicit": deep_route["mode_explicit"],
        "mode_source": deep_route["mode_source"],
        "requested_mode": deep_route["requested_mode"],
        "turn": turn,
        "brief": brief,
        "format": fmt_key,
        "size": size_norm,
        "w": w,
        "h": h,
        "style": style_raw or "",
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
        "style_routing": style_routing,
        "mood_routing": mood_routing,
        "routing_reason": routing_reason,
        "fallback_reason": "；".join(fallback_parts) if fallback_parts else None,
        "degraded": degraded,
        "domain_triggers": deep_route["domain_triggers"],
        "typography_constraints": deep_route["typography_constraints"],
        "delivery_types": deep_route["delivery_types"],
        "upgrade_suggestion": deep_route["upgrade_suggestion"],
        "fonts": fonts,
        "tools": tools,
        "deep_route": deep_route,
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
        mode=args.mode,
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
        dr = state["deep_route"]
        print(json.dumps({
            "ok": True,
            "cmd": "compile",
            "mode": "compile",
            "track": state["mode"],
            "requested_mode": state["requested_mode"],
            "mode_explicit": state["mode_explicit"],
            "mode_source": state["mode_source"],
            "recommended_track": dr["recommended_track"],
            "upgrade_suggestion": state["upgrade_suggestion"],
            "routing_reason": state["routing_reason"],
            "fallback_reason": state["fallback_reason"],
            "degraded": state["degraded"],
            "style_routing": state["style_routing"],
            "matched_routes": dr["matched_routes"],
            "matched_labels": dr["matched_labels"],
            "domain_triggers": state["domain_triggers"],
            "typography_constraints": state["typography_constraints"],
            "delivery_types": state["delivery_types"],
            "deep_handbooks": [h["path"] for h in dr["handbooks"]],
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


def cmd_route(args: argparse.Namespace) -> int:
    state, _ = _build_state(
        brief=args.brief or "",
        fmt_raw=args.format,
        size_raw=args.size,
        style_raw=args.style,
        mood_raw=args.mood,
        assets_raw=args.assets,
        exclude_raw="",
        turn=1,
        mode=args.mode,
    )
    dr = state["deep_route"]
    payload = {
        "ok": True,
        "cmd": "route",
        "mode": state["mode"],
        "track": state["mode"],
        "requested_mode": state["requested_mode"],
        "mode_explicit": state["mode_explicit"],
        "mode_source": state["mode_source"],
        "recommended_track": dr["recommended_track"],
        "upgrade_suggestion": state["upgrade_suggestion"],
        "routing_reason": state["routing_reason"],
        "fallback_reason": state["fallback_reason"],
        "degraded": state["degraded"],
        "style_routing": state["style_routing"],
        "domain_triggers": state["domain_triggers"],
        "typography_constraints": state["typography_constraints"],
        "delivery_types": state["delivery_types"],
        "format": state["format"],
        "size": state["size"],
        "style_profile": state["resolved_style"]["profile_key"],
        "matched_routes": dr["matched_routes"],
        "matched_labels": dr["matched_labels"],
        "handbooks": dr["handbooks"],
        "deep_handbooks": [h["path"] for h in dr["handbooks"]],
        "tools": [t["key"] for t in state["tools"]],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(f"Recommended Track: {dr['recommended_track'].upper()} ({state['format']} / {state['resolved_style']['profile_key']})")
        print(f"Routing Reason: {state['routing_reason']}")
        if state["fallback_reason"]:
            print(f"Fallback/Upgrade: {state['fallback_reason']}")
        if state.get("upgrade_suggestion"):
            print(f"Upgrade Suggestion: {state['upgrade_suggestion'].get('reason')}")
        if dr["handbooks"]:
            print("Deep Handbooks:")
            for h in dr["handbooks"]:
                print(f"  - {h['path']}: {h['reason']}")
        else:
            print("Deep Handbooks: (none needed — use Fast Track)")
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
    if args.mode is not None:
        new_mode: str | None = args.mode
    elif old_state.get("mode_explicit"):
        # 旧快照是用户显式指定的轨道，热切换时继续尊重显式意图
        new_mode = old_state.get("mode", "fast")
    else:
        # 旧轨道来自默认/自动判定：brief 或 format 变更后按新内容重新选轨
        new_mode = None

    new_state, cards = _build_state(
        brief=new_brief,
        fmt_raw=new_fmt,
        size_raw=new_size,
        style_raw=new_style,
        mood_raw=new_mood,
        assets_raw=new_assets,
        exclude_raw=new_exclude,
        turn=int(old_state.get("turn", 1)) + 1,
        mode=new_mode,
    )

    changed: list[str] = []
    if new_state["brief"] != old_state.get("brief", ""):
        changed.append("brief")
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
    if new_state["mode"] != old_state.get("mode", "fast"):
        changed.append("mode")
    old_dr = old_state.get("deep_route") or {}
    new_dr = new_state.get("deep_route") or {}
    old_domain_sig = (
        tuple(old_dr.get("matched_routes") or []),
        tuple(h.get("path") for h in (old_dr.get("handbooks") or [])),
    )
    new_domain_sig = (
        tuple(new_dr.get("matched_routes") or []),
        tuple(h.get("path") for h in (new_dr.get("handbooks") or [])),
    )
    if old_domain_sig != new_domain_sig:
        changed.append("domain")
    if "typography_constraints" in old_state:
        if old_state.get("typography_constraints") != new_state.get("typography_constraints"):
            changed.append("typography")
    elif "brief" in changed or "format" in changed:
        changed.append("typography")
    if "delivery_types" in old_state:
        if old_state.get("delivery_types") != new_state.get("delivery_types"):
            changed.append("delivery")
    elif "brief" in changed or "format" in changed:
        changed.append("delivery")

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
        dr = new_state["deep_route"]
        print(json.dumps({
            "ok": True,
            "mode": "patch",
            "turn": new_state["turn"],
            "brief": new_state["brief"],
            "track": new_state["mode"],
            "requested_mode": new_state["requested_mode"],
            "mode_explicit": new_state["mode_explicit"],
            "mode_source": new_state["mode_source"],
            "recommended_track": dr["recommended_track"],
            "upgrade_suggestion": new_state["upgrade_suggestion"],
            "routing_reason": new_state["routing_reason"],
            "fallback_reason": new_state["fallback_reason"],
            "degraded": new_state["degraded"],
            "style_routing": new_state["style_routing"],
            "changed_fields": changed,
            "format": new_state["format"],
            "size": new_state["size"],
            "style_profile": new_state["resolved_style"]["profile_key"],
            "matched_routes": dr["matched_routes"],
            "matched_labels": dr["matched_labels"],
            "domain_triggers": new_state["domain_triggers"],
            "deep_handbooks": [h["path"] for h in dr["handbooks"]],
            "handbooks": dr["handbooks"],
            "typography_constraints": new_state["typography_constraints"],
            "delivery_types": new_state["delivery_types"],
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
        "brief": st.get("brief"),
        "mode": st.get("mode"),
        "mode_source": st.get("mode_source"),
        "format": st.get("format"),
        "size": st.get("size"),
        "style": st.get("resolved_style", {}).get("user_intent"),
        "style_profile": st.get("resolved_style", {}).get("profile_key"),
        "mood": st.get("resolved_mood", {}).get("label"),
        "matched_routes": (st.get("deep_route") or {}).get("matched_routes", []),
        "routing_reason": st.get("routing_reason"),
        "fallback_reason": st.get("fallback_reason"),
        "degraded": st.get("degraded"),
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
    c.add_argument("--mode", choices=["fast", "deep"], default=None, help="路由轨道：显式 fast/deep 会被严格尊重；省略时按内容专项自动选轨")
    c.add_argument("--state", default="", help="保存状态快照的 JSON 路径（支持后续 patch 热切换）")
    c.add_argument("--copy-fonts", default="", help="自动将命中的本地字体拷贝到指定目录（如 proj/src/fonts）")
    c.add_argument("--out", default="", help="将拼装后的提示词同时写入指定文件")
    c.add_argument("--json", action="store_true", help="以 JSON 格式输出元数据与提示词")

    rt = sub.add_parser("route", help="快慢双轨判定与深度分册路由查询")
    rt.add_argument("--brief", default="", help="一句话主题/文案概要")
    rt.add_argument("--format", default="", help="载体")
    rt.add_argument("--size", default="", help="尺寸（可选）")
    rt.add_argument("--style", default="", help="风格")
    rt.add_argument("--mood", default="", help="氛围")
    rt.add_argument("--assets", default="", help="素材类型")
    rt.add_argument("--mode", choices=["fast", "deep"], default=None, help="省略时按内容专项自动选轨；显式 fast/deep 会被严格尊重")
    rt.add_argument("--json", action="store_true")

    pt = sub.add_parser("patch", help="中途局部改风格/改载体/改氛围，仅输出差量补丁")
    pt.add_argument("--state", required=True, help="既有 artboard_state.json 路径")
    pt.add_argument("--brief", default=None)
    pt.add_argument("--format", default=None)
    pt.add_argument("--size", default=None)
    pt.add_argument("--style", default=None)
    pt.add_argument("--mood", default=None)
    pt.add_argument("--assets", default=None)
    pt.add_argument("--exclude", default=None)
    pt.add_argument("--mode", choices=["fast", "deep"], default=None, help="中途从快轨切入慢轨深修")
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
    if args.cmd == "route":
        return cmd_route(args)
    if args.cmd == "patch":
        return cmd_patch(args)
    if args.cmd == "inspect":
        return cmd_inspect(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
