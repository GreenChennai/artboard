"""两阶段动态风格路由引擎（Stage 1 题材锁定候选池 → Stage 2 氛围/反垄断/MMR 配额选 Top-N）。

数据源（只读）:
  data/registries/styles-registry.json  —— 52 套风格 / 10 集群 / 16 题材 / 反参照词典
  data/registries/moods-registry.json   —— 12 个氛围调制器
  data/registries/formats-registry.json —— 25 套物料预设

用法示例:
  python scripts/style_router.py --brief "宋代极简高端茶礼中秋海报" --format poster --mood 高雅奢华
  python scripts/style_router.py --brief "独立音乐节先锋印刷海报" --format a4p --mood 抽象先锋
  python scripts/style_router.py --list-styles
  python scripts/style_router.py --brief "AI 发布会 KV" --domain ai-tech-launch --pure-code --exclude "不要暗黑"
  python scripts/style_router.py --history history.json --record-pick risograph
"""

from __future__ import annotations

import argparse
import colorsys
import datetime as _dt
import itertools
import json
import math
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_DIR = ROOT / "data" / "registries"
STYLES_PATH = REGISTRY_DIR / "styles-registry.json"
MOODS_PATH = REGISTRY_DIR / "moods-registry.json"
FORMATS_PATH = REGISTRY_DIR / "formats-registry.json"

# 部分物料预设不在 style.formats 的枚举里，按媒介家族做兼容映射（精确命中优先）
FORMAT_COMPAT = {
    "yt": ["kv", "banner", "slide"],
    "og": ["banner", "gzh", "kv"],
    "ig": ["xhs", "square"],
    "channel": ["vertical", "xhs"],
    "bili": ["kv", "banner", "slide"],
    "splash": ["vertical", "kv"],
    "taobao34": ["taobao", "xhs", "square"],
    "detail": ["long", "xhs", "taobao"],
    "trifold": ["a4p", "poster", "book"],
    "a3p": ["a4p", "poster"],
}

MOOD_ALIASES = {
    "warm-healing": "healing-warm",
    "minimal-restrained": "restrained-minimal",
    "minimal": "restrained-minimal",
    "luxury": "luxury-elegant",
    "playful": "playful-energy",
    "warm": "healing-warm",
    "healing": "healing-warm",
    "professional": "professional-authority",
    "fresh": "fresh-natural",
    "industrial": "hardcore-industrial",
    "dark": "mysterious-dark",
    "opulent": "grand-opulent",
    "delicate": "refined-delicate",
}

PURE_CODE_FIDELITY_MIN = 70
PURE_CODE_PENALTY = 0.18
MOOD_CONFLICT_PENALTY = 0.60

_CACHE: dict[str, dict] = {}


class RouteError(ValueError):
    def __init__(self, code: str, hint: str = ""):
        super().__init__(code)
        self.code = code
        self.hint = hint


def _load_json(path: Path, tag: str) -> dict:
    key = str(path)
    if key in _CACHE:
        return _CACHE[key]
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise RouteError("REGISTRY_MISSING", f"缺少注册表: {path}") from exc
    except json.JSONDecodeError as exc:
        raise RouteError("REGISTRY_BAD_JSON", f"{path}: {exc}") from exc
    if not isinstance(data, dict):
        raise RouteError("REGISTRY_BAD_JSON", f"{tag} 顶层必须是对象: {path}")
    _CACHE[key] = data
    return data


def load_styles_registry() -> dict:
    return _load_json(STYLES_PATH, "styles")


def load_moods_registry() -> dict:
    return _load_json(MOODS_PATH, "moods")


def load_formats_registry() -> dict:
    return _load_json(FORMATS_PATH, "formats")


def _norm_zh(s: str) -> str:
    return re.sub(r"[\s/／·、,，\-_]+", "", str(s or "")).lower()


def _style_index(styles_reg: dict) -> tuple[dict[str, dict], dict[str, str]]:
    styles = {s["slug"]: s for s in styles_reg.get("styles", [])}
    aliases = {str(k).lower(): str(v) for k, v in (styles_reg.get("legacy_aliases") or {}).items()}
    return styles, aliases


def resolve_style_slug(slug: str, styles_reg: dict | None = None) -> str | None:
    """把 slug / legacy alias 归一为 52 套规范 slug；不存在返回 None。"""
    styles_reg = styles_reg or load_styles_registry()
    styles, aliases = _style_index(styles_reg)
    key = str(slug or "").strip().lower()
    if key in styles:
        return key
    canonical = aliases.get(key)
    if canonical in styles:
        return canonical
    return None


def resolve_mood(value: str, moods_reg: dict | None = None):
    """解析 mood slug / legacy 别名 / 中文口语氛围词；返回 (mood_dict, match_type) 或 (None, None)。"""
    moods_reg = moods_reg or load_moods_registry()
    moods = moods_reg.get("moods", [])
    raw = str(value or "").strip()
    if not raw:
        return None, None
    low = raw.lower()
    by_slug = {m["slug"]: m for m in moods}
    if low in by_slug:
        return by_slug[low], "slug"
    alias = MOOD_ALIASES.get(low)
    if alias and alias in by_slug:
        return by_slug[alias], "alias"
    norm = _norm_zh(raw)
    for m in moods:
        name_norm = _norm_zh(m.get("name_zh", ""))
        if norm and name_norm and (norm == name_norm or norm in name_norm or name_norm in norm):
            return m, "name"
    best, best_score = None, 0.0
    for m in moods:
        score = 0.0
        for kw in m.get("keywords", []):
            k = str(kw).strip().lower()
            if not k:
                continue
            if k == low:
                score += 10.0
            elif len(k) >= 2 and (k in low or (len(low) >= 2 and low in k)):
                score += max(1.0, len(k) * 0.8)
        for part in re.split(r"[/／·、\s]+", m.get("name_zh", "")):
            p = _norm_zh(part)
            if len(p) >= 2 and norm and (p in norm or norm in p):
                score += 1.2
        if score > best_score:
            best, best_score = m, score
    if best and best_score >= 1.0:
        return best, "keyword"
    return None, None


def resolve_domain(value: str, styles_reg: dict) -> dict | None:
    key = str(value or "").strip()
    if not key:
        return None
    low = key.lower()
    for d in styles_reg.get("domains", []):
        if low in (str(d.get("id", "")).lower(), str(d.get("code", "")).lower(), str(d.get("name", "")).lower()):
            return d
        if key == d.get("name"):
            return d
    for d in styles_reg.get("domains", []):
        if low == _norm_zh(d.get("name", "")):
            return d
    return None


def _format_fit(style: dict, fmt: str) -> float:
    fmts = set(style.get("formats") or [])
    if fmt in fmts:
        return 1.0
    for alt in FORMAT_COMPAT.get(fmt, []):
        if alt in fmts:
            return 0.85
    return 0.0


_STOP_BIGRAMS = {
    "海报", "设计", "风格", "品牌", "视觉", "画面", "版式", "商业", "需求",
    "作品", "一张", "不要", "需要", "主题", "活动", "内容", "主图", "封面",
}


def _brief_tokens(brief: str) -> set[str]:
    text = str(brief or "").lower()
    out: set[str] = set()
    for run in re.findall(r"[一-鿿]+", text):
        if len(run) >= 2:
            for i in range(len(run) - 1):
                bg = run[i:i + 2]
                if bg not in _STOP_BIGRAMS:
                    out.add(bg)
        if len(run) >= 3:
            out.add(run)
    for w in re.findall(r"[a-z0-9][a-z0-9\-]{1,}", text):
        if len(w) >= 2:
            out.add(w)
    return out


def _brief_style_affinity(style: dict, brief: str, tokens: set[str] | None = None) -> float:
    text = str(brief or "").lower().strip()
    if not text:
        return 0.0
    tokens = tokens if tokens is not None else _brief_tokens(brief)
    score = 0.0
    slug = str(style.get("slug") or "").lower()
    if slug and (slug in text or slug.replace("-", " ") in text):
        score += 6.0
    name = str(style.get("name_zh") or "")
    if name and len(name) >= 2 and name.lower() in text:
        score += 6.0
    for part in re.split(r"[\s/／·、]+", name):
        p = part.lower()
        if len(p) >= 2 and p in text:
            score += 3.5
        elif len(p) >= 4:
            # 捕获如「港风街招霓虹」中的「港风」「霓虹」、「民国月份牌」中的「民国」等前缀/切片
            if p[:2] in text:
                score += 2.5
            if p[2:4] in text:
                score += 1.5
    for tag in style.get("tags", []):
        t = str(tag).lower()
        if len(t) >= 2 and t in text:
            score += 2.5
    hay = " ".join([
        name,
        " ".join(style.get("tags", [])),
        " ".join(style.get("layouts", [])),
        str(style.get("use_when") or ""),
        str(style.get("signature_dna") or ""),
    ]).lower()
    for tok in tokens:
        if tok and tok in hay:
            score += 0.5 if len(tok) == 2 else 1.0
    return round(score, 3)


def _infer_domain(brief: str, styles_reg: dict, explicit_mood: dict | None = None):
    text = str(brief or "").lower()
    best_domain, best_key = None, None
    for idx, d in enumerate(styles_reg.get("domains", [])):
        matched = [kw for kw in d.get("keywords", []) if str(kw).lower() in text]
        score = sum(1.5 + 0.5 * len(str(kw)) for kw in matched)
        mood_pref = 1 if (explicit_mood and explicit_mood.get("slug") in (d.get("default_moods") or [])) else 0
        key = (round(score, 3), len(matched), mood_pref, -idx)
        if matched and (best_key is None or key > best_key):
            best_domain, best_key = d, key
    info = {"matched_keywords": [], "score": 0.0, "method": "keyword" if best_domain else "fallback"}
    if best_domain:
        matched = [kw for kw in best_domain.get("keywords", []) if str(kw).lower() in text]
        info["matched_keywords"] = matched
        info["score"] = round(sum(1.5 + 0.5 * len(str(kw)) for kw in matched), 3)
    return best_domain, info


def expand_exclude(exclude_raw: str | None, styles_reg: dict) -> dict:
    """把口语反参照展开为硬过滤目标集合，并计算每个受影响风格的剔除原因。"""
    styles, aliases = _style_index(styles_reg)
    lex = styles_reg.get("exclude_lexicon") or {}
    targets = {
        "clusters": set(), "tags": set(), "styles": set(),
        "variant_styles": set(), "moods": set(), "temperatures": set(),
    }
    raw_terms = [t.strip() for t in re.split(r"[,，;；\n]+", str(exclude_raw or "")) if t.strip()]
    term_rules: dict[str, list[str]] = {}
    for term in raw_terms:
        low_t = term.lower()
        matched_keys: list[str] = []
        for key, rule in lex.items():
            if key == term or key.lower() == low_t or (len(term) >= 2 and (key in term or term in key)):
                matched_keys.append(key)
                for field in ("clusters", "tags", "styles", "variant_styles", "moods", "temperatures"):
                    for val in rule.get(field) or []:
                        v = str(val)
                        if field in ("styles", "variant_styles"):
                            canon = resolve_style_slug(v, styles_reg)
                            targets[field].add(canon if canon else v)
                        else:
                            targets[field].add(v)
        if low_t in styles or low_t in aliases:
            canon = resolve_style_slug(low_t, styles_reg)
            if canon:
                targets["styles"].add(canon)
                matched_keys.append(f"style:{canon}")
        for s in styles.values():
            nm = str(s.get("name_zh") or "")
            if len(term) >= 2 and nm and (nm == term or nm in term or term in nm):
                targets["styles"].add(s["slug"])
                matched_keys.append(f"style:{s['slug']}")
        for c in styles_reg.get("clusters", []):
            cid, cname = str(c.get("id") or ""), str(c.get("name") or "")
            if low_t == cid.lower() or (len(term) >= 2 and cname and (cname == term or cname in term or term in cname)):
                targets["clusters"].add(cid)
                matched_keys.append(f"cluster:{cid}")
        term_rules[term] = sorted(set(matched_keys))

    reasons_by_slug: dict[str, list[str]] = {}
    for slug, s in styles.items():
        reasons: list[str] = []
        if slug in targets["styles"]:
            reasons.append("style")
        if slug in targets["variant_styles"]:
            reasons.append("variant")
        if s.get("cluster") in targets["clusters"]:
            reasons.append(f"cluster={s.get('cluster')}")
        hit_tags = sorted(set(s.get("tags", [])) & targets["tags"])
        if hit_tags:
            reasons.append("tags=" + ",".join(hit_tags))
        if s.get("temperature") in targets["temperatures"]:
            reasons.append(f"temperature={s.get('temperature')}")
        if reasons:
            trig: list[str] = []
            for term, keys in term_rules.items():
                for k in keys:
                    rule = lex.get(k)
                    if k.startswith("style:") and k.split(":", 1)[1] == slug:
                        trig.append(term)
                    elif rule and (
                        (slug in targets["variant_styles"] and slug in (rule.get("variant_styles") or []))
                        or (s.get("cluster") in (rule.get("clusters") or []))
                        or (set(rule.get("tags") or []) & set(s.get("tags", [])))
                        or (s.get("temperature") in (rule.get("temperatures") or []))
                        or (slug in (rule.get("styles") or []))
                    ):
                        trig.append(term)
            label = ",".join(dict.fromkeys(trig)) if trig else "exclude"
            reasons_by_slug[slug] = [f"exclude:{label}({';'.join(reasons)})"]

    return {
        "terms": raw_terms,
        "term_rules": term_rules,
        "targets": {k: sorted(v) for k, v in targets.items()},
        "reasons_by_slug": reasons_by_slug,
    }


def _stage1_pool(domain: dict | None, fmt: str, brief: str, styles_reg: dict, exclude_info: dict, mood_hint: dict | None = None) -> dict:
    styles, _ = _style_index(styles_reg)
    excluded_reasons = exclude_info["reasons_by_slug"]
    forbidden = set(domain.get("forbidden_styles") or []) if domain else set()
    filtered_out: dict[str, str] = {}

    def filter_reason(slug: str):
        s = styles.get(slug)
        if not s:
            return "unknown_style"
        if slug in excluded_reasons:
            return excluded_reasons[slug][0]
        if slug in forbidden:
            return f"forbidden:{domain['id']}"
        if _format_fit(s, fmt) <= 0:
            return f"format_incompatible:{fmt}"
        return None

    pool: list[str] = []
    source: dict[str, str] = {}

    if domain:
        for kind, key in (("primary", "primary_styles"), ("breakout", "breakout_styles")):
            for slug in domain.get(key) or []:
                if slug in source:
                    continue
                why = filter_reason(slug)
                if why:
                    filtered_out.setdefault(slug, why)
                    continue
                pool.append(slug)
                source[slug] = kind

    tokens = _brief_tokens(brief)
    candidates = []
    for s in styles_reg.get("styles", []):
        slug = s.get("slug")
        if not slug or slug in source or slug in pool:
            continue
        why = filter_reason(slug)
        if why:
            dom_hit = bool(domain and domain.get("id") in (s.get("domains") or []))
            aff = _brief_style_affinity(s, brief, tokens)
            if slug in excluded_reasons or dom_hit or aff > 0:
                filtered_out.setdefault(slug, why)
            continue
        dom_hit = bool(domain and domain.get("id") in (s.get("domains") or []))
        aff = _brief_style_affinity(s, brief, tokens)
        mood_boost = 0.0
        if mood_hint:
            mf, mconf = _mood_fit(s, mood_hint)
            mood_boost = -3.5 if mconf else (1.8 if mf >= 1.0 else (0.9 if mf >= 0.7 else 0.0))
        base_score = aff + (2.6 if dom_hit else 0.0) + mood_boost + (0.8 if s.get("tier") == "longtail" else 0.0) \
            + (float(s.get("code_fidelity") or 0) / 500.0)
        candidates.append({
            "style": s,
            "score": round(base_score, 4),
            "semantic": aff,
            "domains_hit": dom_hit,
        })

    pool_clusters = {styles[x]["cluster"] for x in pool}
    while len(pool) < 12 and candidates:
        best_i, best_key = None, None
        for i, cand in enumerate(candidates):
            s = cand["style"]
            div_bonus = 0.55 if s["cluster"] not in pool_clusters else 0.0
            key = (round(cand["score"] + div_bonus, 4), s.get("tier") == "longtail",
                   s.get("code_fidelity", 0), s["slug"])
            if best_key is None or key > best_key:
                best_i, best_key = i, key
        if best_i is None:
            break
        cand = candidates.pop(best_i)
        slug = cand["style"]["slug"]
        pool.append(slug)
        source[slug] = "cross-cluster" if domain else "fallback"
        pool_clusters.add(cand["style"]["cluster"])

    pool_entries = []
    for slug in pool:
        s = styles[slug]
        pool_entries.append({
            "slug": slug,
            "name_zh": s.get("name_zh"),
            "source": source.get(slug),
            "cluster": s.get("cluster"),
            "tier": s.get("tier"),
            "temperature": s.get("temperature"),
            "code_fidelity": s.get("code_fidelity"),
            "format_fit": _format_fit(s, fmt),
            "domains_hit": bool(domain and domain.get("id") in (s.get("domains") or [])),
            "semantic_match": _brief_style_affinity(s, brief, tokens),
        })

    filtered_list = [{"slug": k, "reason": v} for k, v in sorted(filtered_out.items())]
    return {
        "pool_slugs": pool,
        "pool_entries": pool_entries,
        "source": source,
        "filtered_out": filtered_list,
    }


def _parse_ts(ts) -> float | None:
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        v = float(ts)
        return v / 1000.0 if v > 1e11 else v
    s = str(ts).strip()
    if not s:
        return None
    try:
        v = float(s)
        return v / 1000.0 if v > 1e11 else v
    except ValueError:
        pass
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = _dt.datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_dt.timezone.utc)
        return dt.timestamp()
    except ValueError:
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
            try:
                return _dt.datetime.strptime(s, fmt).replace(tzinfo=_dt.timezone.utc).timestamp()
            except ValueError:
                continue
    return None


def load_history(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise RouteError("BAD_HISTORY", f"历史台账无法解析: {p}: {exc}") from exc
    if isinstance(data, dict):
        data = data.get("history") or data.get("picks") or data.get("items") or []
    if not isinstance(data, list):
        raise RouteError("BAD_HISTORY", "历史台账必须是 [{\"slug\":\"...\",\"ts\":...}] 数组")
    out = []
    for item in data:
        if isinstance(item, dict) and item.get("slug"):
            out.append({"slug": str(item["slug"]), "ts": item.get("ts", item.get("used_at"))})
    return out


def save_history(path: str | Path, history: list[dict]) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def record_pick(path: str | Path, slug: str, ts: float | None = None) -> list[dict]:
    canon = resolve_style_slug(slug)
    if not canon:
        raise RouteError("UNKNOWN_STYLE", f"未知风格 slug: {slug}")
    history = load_history(path)
    history.append({"slug": canon, "ts": int(ts if ts is not None else time.time())})
    save_history(path, history)
    return history


def _history_stats(history: list[dict], slug: str, styles_reg: dict, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    _, aliases = _style_index(styles_reg)
    canon = resolve_style_slug(slug, styles_reg) or slug
    hits = []
    for item in history or []:
        if not isinstance(item, dict):
            continue
        raw = str(item.get("slug") or "").strip().lower()
        if not raw:
            continue
        if aliases.get(raw, raw) != canon:
            continue
        hits.append(_parse_ts(item.get("ts")))
    valid = [t for t in hits if t is not None]
    days_ago = max(0.0, (now - max(valid)) / 86400.0) if valid else None
    count_30d = sum(1 for t in valid if 0 <= (now - t) / 86400.0 < 30.0)
    p_recent = 0.35 * math.exp(-days_ago / 7.0) if (days_ago is not None and days_ago < 30.0) else 0.0
    p_freq = 0.25 * min(1.0, count_30d / 3.0)
    return {
        "days_since": round(days_ago, 2) if days_ago is not None else None,
        "count_30d": count_30d,
        "penalty": round(p_recent + p_freq, 4),
        "p_recent": round(p_recent, 4),
        "p_freq": round(p_freq, 4),
    }


def _hex_to_hue(hex_color: str | None) -> float | None:
    if not hex_color:
        return None
    hx = str(hex_color).strip().lstrip("#")
    if len(hx) == 3:
        hx = "".join(ch * 2 for ch in hx)
    if len(hx) != 6:
        return None
    try:
        r, g, b = int(hx[0:2], 16) / 255.0, int(hx[2:4], 16) / 255.0, int(hx[4:6], 16) / 255.0
    except ValueError:
        return None
    h, _s, _v = colorsys.rgb_to_hsv(r, g, b)
    return h * 360.0


def _hue_similarity(hex_a: str | None, hex_b: str | None) -> float:
    ha, hb = _hex_to_hue(hex_a), _hex_to_hue(hex_b)
    if ha is None or hb is None:
        return 0.0
    diff = abs(ha - hb)
    diff = min(diff, 360.0 - diff)
    return max(0.0, 1.0 - diff / 180.0)


def _temp_align(mood: dict, temperature: str) -> float:
    axes = mood.get("design_kit_axes") or {}
    try:
        energy = float(axes.get("energy", 0.5))
    except (TypeError, ValueError):
        energy = 0.5
    if energy <= 0.32:
        table = {"quiet": 1.0, "neutral": 0.7, "bold": 0.35}
    elif energy >= 0.72:
        table = {"bold": 1.0, "neutral": 0.5, "quiet": 0.15}
    else:
        table = {"neutral": 1.0, "bold": 0.7, "quiet": 0.6}
    return table.get(temperature, 0.5)


def _mood_fit(style: dict, mood: dict) -> tuple[float, bool]:
    slug = style.get("slug")
    if slug in set(mood.get("conflict_styles") or []):
        return 0.0, True
    if slug in set(mood.get("golden_styles") or []):
        return 1.0, False
    if mood.get("slug") in (style.get("recommended_moods") or []):
        return 0.72, False
    return 0.35, False


def _pick_fallback_mood(pool_slugs: list[str], styles: dict, moods_reg: dict,
                        excluded_moods: set[str], domain: dict | None,
                        current_slug: str | None = None) -> str | None:
    prefs = set(domain.get("default_moods") or []) if domain else set()
    best_slug, best_score = None, None
    for idx, m in enumerate(moods_reg.get("moods", [])):
        slug = m.get("slug")
        if not slug or slug in excluded_moods or slug == current_slug:
            continue
        golden = sum(1 for s in pool_slugs if s in set(m.get("golden_styles") or []))
        conflict = sum(1 for s in pool_slugs if s in set(m.get("conflict_styles") or []))
        score = golden * 1.0 - conflict * 1.5 + (0.25 if slug in prefs else 0.0)
        key = (round(score, 4), -idx)
        if best_score is None or key > best_score:
            best_slug, best_score = slug, key
    return best_slug


def _build_candidate(slug: str, source: str, style: dict, mood: dict, domain: dict | None,
                     fmt: str, brief: str, styles_reg: dict, history: list[dict],
                     pure_code: bool, has_photo: bool, now: float) -> dict:
    aff = _brief_style_affinity(style, brief)
    if domain:
        if source == "primary":
            domain_fit = 1.0
        elif source == "breakout":
            domain_fit = 0.7
        else:
            dom_hit = domain.get("id") in (style.get("domains") or [])
            domain_fit = 0.6 if dom_hit else (0.5 if aff > 0 else 0.4)
    else:
        domain_fit = min(0.8, 0.4 + aff * 0.05)
    mood_fit, conflict = _mood_fit(style, mood)
    format_fit = _format_fit(style, fmt)
    longtail_bonus = 1.0 if style.get("tier") == "longtail" else 0.0
    temp_align = _temp_align(mood, style.get("temperature"))
    brief_intent_bonus = round(min(0.32, aff * 0.04), 4)
    hstats = _history_stats(history, slug, styles_reg, now)
    monopoly_penalty = hstats["penalty"]
    fidelity = int(style.get("code_fidelity") or 0)
    pc_penalty = PURE_CODE_PENALTY if (pure_code and fidelity < PURE_CODE_FIDELITY_MIN) else 0.0
    conflict_penalty = MOOD_CONFLICT_PENALTY if conflict else 0.0

    score = (
        0.35 * domain_fit
        + 0.25 * mood_fit
        + 0.15 * format_fit
        + 0.15 * longtail_bonus
        + 0.10 * temp_align
        + brief_intent_bonus
        - monopoly_penalty
        - pc_penalty
        - conflict_penalty
    )

    bitmap_assist = bool(style.get("bitmap_assist") == "required" or fidelity < PURE_CODE_FIDELITY_MIN)
    notes = []
    if pure_code and fidelity < PURE_CODE_FIDELITY_MIN:
        bitmap_assist = True
        notes.append(f"code_fidelity={fidelity}<{PURE_CODE_FIDELITY_MIN}，纯代码还原度不足，需位图协同（AI 生图/实拍素材）并已降权 -{pc_penalty:.2f}")
    elif fidelity < PURE_CODE_FIDELITY_MIN:
        notes.append(f"code_fidelity={fidelity}<{PURE_CODE_FIDELITY_MIN}，建议位图协同")
    if style.get("bitmap_assist") == "required":
        notes.append("该风格 registry.bitmap_assist=required，需位图/AI 素材协同")
    elif has_photo and style.get("bitmap_assist") == "optional":
        notes.append("已提供位图/实拍素材，可发挥 bitmap_assist=optional 的协同优势")

    reasons = []
    if source == "primary":
        reasons.append(f"题材主推荐 {(domain or {}).get('code', '')}")
    elif source == "breakout":
        reasons.append(f"题材破圈池 {(domain or {}).get('code', '')}")
    elif source == "cross-cluster":
        reasons.append("跨集群高匹配补位")
    else:
        reasons.append("全库兜底候选")
    if mood_fit >= 1.0:
        reasons.append("氛围黄金组合")
    elif conflict:
        reasons.append("命中氛围冲突，已重罚")
    elif mood_fit >= 0.7:
        reasons.append("风格推荐氛围命中")
    else:
        reasons.append("氛围中性匹配")
    if format_fit >= 1.0:
        reasons.append(f"格式 {fmt} 原生适配")
    elif format_fit > 0:
        reasons.append(f"格式 {fmt} 同媒介家族适配")
    if longtail_bonus:
        reasons.append("长尾风格配额")
    if temp_align >= 0.9:
        reasons.append(f"温度 {style.get('temperature')} 贴合氛围")
    if monopoly_penalty > 0:
        d = hstats["days_since"]
        reasons.append(f"反垄断衰减 -{monopoly_penalty:.3f}（近 {d} 天用过 / 30天 {hstats['count_30d']} 次）")
    else:
        reasons.append("账本无近期使用记录")
    if pure_code and fidelity < PURE_CODE_FIDELITY_MIN:
        reasons.append("纯代码还原度不足已扣分")

    return {
        "slug": slug,
        "style": style,
        "source": source,
        "domain_fit": round(domain_fit, 4),
        "mood_fit": round(mood_fit, 4),
        "format_fit": round(format_fit, 4),
        "longtail_bonus": longtail_bonus,
        "temp_align": round(temp_align, 4),
        "monopoly_penalty": monopoly_penalty,
        "pure_code_penalty": pc_penalty,
        "mood_conflict_penalty": conflict_penalty,
        "score": round(score, 4),
        "mood_conflict": conflict,
        "bitmap_assist": bitmap_assist,
        "bitmap_assist_note": "；".join(notes),
        "history": hstats,
        "reasons": reasons,
    }


def _select_with_quotas(candidates: list[dict], top_n: int, quiet_requested: bool) -> tuple[list[dict], dict]:
    empty_checks = {"Q_cluster_distinct": True, "Q_longtail": True, "Q_bold": True,
                    "Q_mood_conflict_free": True, "Q_quiet_le_1": True}
    if not candidates:
        return [], empty_checks
    top_n = min(top_n, len(candidates))
    non_conflict = [c for c in candidates if not c["mood_conflict"]]
    eligible = non_conflict if len(non_conflict) >= top_n else list(candidates)
    scores = [c["score"] for c in eligible]
    smin, smax = min(scores), max(scores)
    span = (smax - smin) or 1.0

    def norm(c):
        return (c["score"] - smin) / span if smax != smin else 0.5

    def sim(a, b):
        sa, sb = a["style"], b["style"]
        same_cluster = 1.0 if sa.get("cluster") == sb.get("cluster") else 0.0
        same_temp = 1.0 if sa.get("temperature") == sb.get("temperature") else 0.0
        hue = _hue_similarity((sa.get("palette") or {}).get("primary"), (sb.get("palette") or {}).get("primary"))
        return 0.5 * same_cluster + 0.3 * same_temp + 0.2 * hue

    def mmr(c, selected):
        max_s = max((sim(c, x) for x in selected), default=0.0)
        return 0.70 * norm(c) - 0.30 * max_s

    all_clusters = {c["style"].get("cluster") for c in eligible}
    require_unique_cluster = len(all_clusters) >= top_n
    any_longtail = any(c["style"].get("tier") == "longtail" for c in eligible)
    any_bold = any(c["style"].get("temperature") == "bold" for c in eligible)
    need_longtail = top_n >= 3 and any_longtail
    need_bold = top_n >= 3 and any_bold and not quiet_requested
    cap_quiet = top_n >= 3 and sum(1 for c in eligible if c["style"].get("temperature") == "quiet") > 1

    def quotas_met(chosen: list[dict], strict_cluster=True, strict_quiet=True) -> bool:
        if len(chosen) < top_n:
            return False
        head = chosen[:top_n]
        clusters = [c["style"].get("cluster") for c in head]
        if strict_cluster and require_unique_cluster and len(set(clusters)) < len(head):
            return False
        if need_longtail and not any(c["style"].get("tier") == "longtail" for c in head):
            return False
        if need_bold and not any(c["style"].get("temperature") == "bold" for c in head):
            return False
        if strict_quiet and cap_quiet:
            if sum(1 for c in head if c["style"].get("temperature") == "quiet") > 1:
                return False
        return True

    def can_complete(chosen: list[dict], remaining: list[dict], slots: int, mode: int) -> bool:
        if slots == 0:
            return quotas_met(chosen, strict_cluster=(mode == 0), strict_quiet=(mode <= 1))
        if len(remaining) < slots:
            return False
        if slots > 4:
            return True
        for combo in itertools.combinations(remaining, slots):
            if quotas_met(chosen + list(combo), strict_cluster=(mode == 0), strict_quiet=(mode <= 1)):
                return True
        return False

    selected: list[dict] = []
    remaining = list(eligible)
    while len(selected) < top_n and remaining:
        slots_after = top_n - len(selected) - 1
        picked = None
        for mode in (0, 1, 2, 3):
            feasible = []
            for c in remaining:
                rest = [x for x in remaining if x is not c]
                if can_complete(selected + [c], rest, slots_after, mode):
                    feasible.append(c)
            if not feasible:
                cluster_used = {x["style"].get("cluster") for x in selected}
                feasible = [c for c in remaining if c["style"].get("cluster") not in cluster_used]
            if not feasible:
                feasible = list(remaining)
            if len(selected) == 0:
                cooled_ok = [c for c in feasible if (c["history"].get("days_since") is None or c["history"]["days_since"] >= 14.0)]
                if cooled_ok:
                    feasible = cooled_ok
            picked = max(
                feasible,
                key=lambda c: (
                    round(mmr(c, selected), 6),
                    c["score"],
                    1 if (not selected and c["style"].get("tier") == "longtail") else 0,
                    -len(c["slug"]),
                ),
            )
            break
        if picked is None:
            break
        selected.append(picked)
        remaining = [x for x in remaining if x is not picked]

    checks = {
        "Q_cluster_distinct": len({c["style"].get("cluster") for c in selected}) == len(selected) if require_unique_cluster else True,
        "Q_longtail": (not need_longtail) or any(c["style"].get("tier") == "longtail" for c in selected),
        "Q_bold": (not need_bold) or any(c["style"].get("temperature") == "bold" for c in selected),
        "Q_mood_conflict_free": not any(c["mood_conflict"] for c in selected),
        "Q_quiet_le_1": (sum(1 for c in selected if c["style"].get("temperature") == "quiet") <= 1) if cap_quiet else True,
    }
    return selected, checks


def route_style(
    brief: str = "",
    domain: str | None = None,
    format: str = "xhs",
    mood: str | None = None,
    exclude: str | None = "",
    has_photo: bool = False,
    pure_code: bool = False,
    history: list[dict] | None = None,
    top: int = 3,
) -> dict:
    """核心两阶段路由；返回可直接 JSON 序列化的结果字典。"""
    styles_reg = load_styles_registry()
    moods_reg = load_moods_registry()
    formats_reg = load_formats_registry()
    styles, aliases = _style_index(styles_reg)
    fmt = str(format or "xhs").strip().lower()
    formats = formats_reg.get("formats") or {}
    if fmt not in formats:
        raise RouteError("UNKNOWN_FORMAT", f"可选格式: {', '.join(sorted(formats))}")
    try:
        top_n = max(1, int(top or 3))
    except (TypeError, ValueError):
        top_n = 3

    explicit_mood_info = None
    explicit_mood_match = None
    if mood is not None and str(mood).strip():
        explicit_mood_info, explicit_mood_match = resolve_mood(mood, moods_reg)
        if not explicit_mood_info:
            raise RouteError("UNKNOWN_MOOD", f"未识别氛围: {mood}；可用 slug: {', '.join(m['slug'] for m in moods_reg.get('moods', []))}")

    if domain is not None and str(domain).strip():
        dom = resolve_domain(domain, styles_reg)
        if not dom:
            raise RouteError("UNKNOWN_DOMAIN", f"未识别题材: {domain}；可用 id: {', '.join(d['id'] for d in styles_reg.get('domains', []))}")
        domain_info = {"matched_keywords": [], "score": 1.0, "method": "explicit"}
    else:
        dom, domain_info = _infer_domain(brief, styles_reg, explicit_mood_info)
    if dom is None:
        domain_info = dict(domain_info)
        domain_info["method"] = "fallback"

    exclude_info = expand_exclude(exclude, styles_reg)
    stage1 = _stage1_pool(dom, fmt, brief, styles_reg, exclude_info, mood_hint=explicit_mood_info)
    pool_slugs = stage1["pool_slugs"]

    excluded_moods = set(exclude_info["targets"].get("moods") or [])
    mood_source = "explicit" if explicit_mood_info else "default"
    mood_warnings: list[str] = []
    mood_info = explicit_mood_info
    if mood_info is None:
        default_choices = list(dom.get("default_moods") or []) if dom else []
        chosen = next((s for s in default_choices if s not in excluded_moods), None)
        if chosen is None:
            chosen = _pick_fallback_mood(pool_slugs, styles, moods_reg, excluded_moods, dom, None)
            mood_source = "auto_fallback"
            if chosen:
                mood_warnings.append(f"题材默认氛围均被反参照剔除或缺失，自动选用兼容氛围 {chosen}")
        if chosen is None:
            raise RouteError("MOOD_UNAVAILABLE", "没有可用氛围（请检查 --exclude）")
        mood_info, _ = resolve_mood(chosen, moods_reg)
        if mood_info is None:
            mood_info = next((m for m in moods_reg.get("moods", []) if m.get("slug") == chosen), None)
    elif mood_info.get("slug") in excluded_moods:
        alt = _pick_fallback_mood(pool_slugs, styles, moods_reg, excluded_moods, dom, mood_info.get("slug"))
        if alt:
            mood_warnings.append(f"显式氛围 {mood_info.get('slug')} 被 --exclude 硬剔除，改用兼容氛围 {alt}")
            mood_info, _ = resolve_mood(alt, moods_reg)
            mood_source = "explicit_overridden_by_exclude"
    if mood_info is None:
        raise RouteError("UNKNOWN_MOOD", "氛围解析失败")

    mood_slug = mood_info.get("slug")
    now = time.time()
    history_list = list(history or [])
    quiet_requested = (
        mood_slug in ("restrained-minimal", "minimal-restrained")
        or any(k in str(exclude or "") for k in ("大胆", "安静", "克制"))
    )

    candidates = []
    for entry in stage1["pool_entries"]:
        slug = entry["slug"]
        style = styles[slug]
        cand = _build_candidate(
            slug, entry["source"], style, mood_info, dom, fmt, brief,
            styles_reg, history_list, pure_code, has_photo, now,
        )
        cand["source_order"] = pool_slugs.index(slug)
        candidates.append(cand)

    conflict_candidates = [c["slug"] for c in candidates if c["mood_conflict"]]
    fallback_mood = None
    mood_conflict_warning = None
    if conflict_candidates:
        fallback_mood = _pick_fallback_mood(pool_slugs, styles, moods_reg, excluded_moods, dom, mood_slug)
        mood_conflict_warning = (
            f"所选氛围 {mood_slug}（{mood_info.get('name_zh')}）与候选池内风格冲突: "
            f"{', '.join(conflict_candidates)}；已施加强冲突扣分 -{MOOD_CONFLICT_PENALTY:.2f} 并在可选时排除"
            + (f"；建议替代氛围 fallback_mood={fallback_mood}" if fallback_mood else "")
        )

    selected, quota_checks = _select_with_quotas(candidates, top_n, quiet_requested)

    recommendations = []
    for rank, cand in enumerate(selected, start=1):
        s = cand["style"]
        slug = cand["slug"]
        reasons = list(cand["reasons"])
        if rank == 1:
            reasons.append("MMR 综合得分第一")
        else:
            prev_clusters = {x["style"].get("cluster") for x in selected[:rank - 1]}
            if s.get("cluster") not in prev_clusters:
                reasons.append(f"跨集群差异化（{s.get('cluster')}）")
        if cand["mood_conflict"]:
            reasons.append("mood_conflict_warning：风格骨架优先，建议 w_mood=0.3")
        if cand["bitmap_assist_note"]:
            reasons.append(cand["bitmap_assist_note"])
        recommendations.append({
            "rank": rank,
            "slug": slug,
            "name_zh": s.get("name_zh"),
            "cluster": s.get("cluster"),
            "tier": s.get("tier"),
            "temperature": s.get("temperature"),
            "code_fidelity": s.get("code_fidelity"),
            "bitmap_assist": cand["bitmap_assist"],
            "bitmap_assist_note": cand["bitmap_assist_note"],
            "score": cand["score"],
            "mood": mood_slug,
            "mood_conflict": cand["mood_conflict"],
            "palette": s.get("palette"),
            "fonts": s.get("fonts"),
            "signature_dna": s.get("signature_dna"),
            "avoid_when": s.get("avoid_when"),
            "reason": "；".join(reasons),
            "reasons": reasons,
            "tokens_cmd": f"python scripts/design_kit.py tokens --style {slug} --mood {mood_slug}",
            "score_breakdown": {
                "domain_fit": cand["domain_fit"],
                "mood_fit": cand["mood_fit"],
                "format_fit": cand["format_fit"],
                "longtail_bonus": cand["longtail_bonus"],
                "temp_align": cand["temp_align"],
                "monopoly_penalty": cand["monopoly_penalty"],
                "pure_code_penalty": cand["pure_code_penalty"],
                "mood_conflict_penalty": cand["mood_conflict_penalty"],
            },
            "source": cand["source"],
        })

    domain_out = dom.get("id") if dom else "fallback"
    stage1_out = {
        "domain": domain_out,
        "domain_code": dom.get("code") if dom else "T0",
        "domain_name": dom.get("name") if dom else "全库兜底（未命中 16 类题材关键词）",
        "domain_match": domain_info,
        "format": fmt,
        "format_name": (formats.get(fmt) or {}).get("name_zh"),
        "excluded": sorted(exclude_info["reasons_by_slug"].keys()),
        "exclude_terms": exclude_info["terms"],
        "exclude_targets": exclude_info["targets"],
        "pool_size": len(pool_slugs),
        "pool_slugs": pool_slugs,
        "filtered_out": stage1["filtered_out"],
    }

    stage2_out = {
        "mood": mood_slug,
        "mood_name": mood_info.get("name_zh"),
        "mood_source": mood_source,
        "mood_match": explicit_mood_match or ("default" if mood_source == "default" else mood_source),
        "mood_warnings": mood_warnings,
        "mood_conflict_warning": mood_conflict_warning,
        "mood_conflict_styles": conflict_candidates,
        "fallback_mood": fallback_mood,
        "fallback_mood_name": next((m.get("name_zh") for m in moods_reg.get("moods", []) if m.get("slug") == fallback_mood), None),
        "pure_code": bool(pure_code),
        "has_photo": bool(has_photo),
        "quiet_requested": quiet_requested,
        "history_used": bool(history_list),
        "quota_checks": quota_checks,
        "recommendations": recommendations,
    }

    return {
        "ok": True,
        "route_version": "1.3B-v2",
        "brief": brief,
        "stage1": stage1_out,
        "stage1_pool": stage1["pool_entries"],
        "stage2": stage2_out,
    }


def render_markdown(result: dict) -> str:
    s1, s2 = result.get("stage1", {}), result.get("stage2", {})
    lines = [
        "# 风格路由推荐卡片",
        "",
        f"- 题材: `{s1.get('domain_code')} {s1.get('domain_name')}`（{s1.get('domain')}）",
        f"- 物料格式: `{s1.get('format')}`（{s1.get('format_name') or ''}）",
        f"- 候选池: {s1.get('pool_size')} 套；过滤 {len(s1.get('filtered_out', []))} 条",
        f"- 氛围: `{s2.get('mood')}`（{s2.get('mood_name')}，来源 {s2.get('mood_source')}）",
    ]
    if s2.get("mood_conflict_warning"):
        lines.append(f"- 氛围冲突提示: {s2['mood_conflict_warning']}")
    lines.append("")
    for rec in s2.get("recommendations", []):
        pal = rec.get("palette") or {}
        fonts = rec.get("fonts") or {}
        lines.extend([
            f"## Rank {rec['rank']} · {rec['name_zh']} (`{rec['slug']}`)",
            "",
            f"- 集群: `{rec['cluster']}` ｜ 层级: `{rec['tier']}` ｜ 温度: `{rec['temperature']}` ｜ 还原度: {rec['code_fidelity']}%",
            f"- 综合得分: **{rec['score']}** ｜ 氛围: `{rec['mood']}` ｜ 冲突: {'是' if rec.get('mood_conflict') else '否'}",
            f"- 色板: bg `{pal.get('bg')}` / ink `{pal.get('ink')}` / primary `{pal.get('primary')}` / accent `{pal.get('accent')}`",
            f"- 字体: display `{fonts.get('css_display')}` ｜ body `{fonts.get('css_body')}`",
            f"- 基因: {rec.get('signature_dna')}",
            f"- 避坑: {rec.get('avoid_when')}",
            f"- 推荐理由: {rec.get('reason')}",
            f"- 生成 tokens: `{rec.get('tokens_cmd')}`",
            "",
        ])
    return "\n".join(lines).rstrip() + "\n"


def _emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="两阶段动态风格路由引擎（52 风格 × 12 氛围 × 16 题材）")
    p.add_argument("--brief", default="", help="自由中文/英文需求文案")
    p.add_argument("--domain", default=None, help="16 类题材 ID 之一（缺省由 --brief 关键词推断）")
    p.add_argument("--format", default="xhs", help="物料预设，默认 xhs，支持 formats-registry 25 套")
    p.add_argument("--mood", default=None, help="12 套 mood slug 或中文口语氛围词（如 高级奢华 / 治愈温暖）")
    p.add_argument("--exclude", default="", help="逗号分隔反参照，如 '不要暗黑,不要国风,不要促销腔'")
    p.add_argument("--has-photo", action="store_true", help="本次有实拍/位图素材协同")
    p.add_argument("--pure-code", action="store_true", help="纯 HTML/CSS 无位图预算；对 code_fidelity<70 的风格降权")
    p.add_argument("--history", default=None, help="近期使用历史 JSON 路径（[{\"slug\":\"...\",\"ts\":...}]）")
    p.add_argument("--record-pick", default=None, help="配合 --history 记录一次选用并更新台账")
    p.add_argument("--top", type=int, default=3, help="输出 Top-N，默认 3")
    p.add_argument("--list-domains", action="store_true", help="列出全部 16 类题材")
    p.add_argument("--list-moods", action="store_true", help="列出全部 12 类氛围调制器")
    p.add_argument("--list-styles", action="store_true", help="列出全部 52 套风格摘要")
    p.add_argument("--markdown", action="store_true", help="附加人类可读推荐卡片输出")
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        styles_reg = load_styles_registry()
        moods_reg = load_moods_registry()
        if args.list_domains:
            rows = [{
                "code": d.get("code"), "id": d.get("id"), "name": d.get("name"),
                "keywords": d.get("keywords", []),
                "primary_styles": d.get("primary_styles", []),
                "breakout_styles": d.get("breakout_styles", []),
                "forbidden_styles": d.get("forbidden_styles", []),
                "default_moods": d.get("default_moods", []),
            } for d in styles_reg.get("domains", [])]
            _emit({"ok": True, "cmd": "list-domains", "count": len(rows), "items": rows})
            return 0
        if args.list_moods:
            rows = [{
                "index": m.get("index"), "slug": m.get("slug"), "name_zh": m.get("name_zh"),
                "keywords": m.get("keywords", []),
                "design_kit_axes": m.get("design_kit_axes", {}),
                "radius_px": m.get("radius_px"), "border_px": m.get("border_px"),
                "shadow_mode": m.get("shadow_mode"),
                "title_tracking_em": m.get("title_tracking_em"),
                "body_line_height": m.get("body_line_height"),
                "motion": m.get("motion"),
                "golden_styles": m.get("golden_styles", []),
                "conflict_styles": m.get("conflict_styles", []),
            } for m in moods_reg.get("moods", [])]
            _emit({"ok": True, "cmd": "list-moods", "count": len(rows), "items": rows})
            return 0
        if args.list_styles:
            rows = [{
                "slug": s.get("slug"), "name_zh": s.get("name_zh"),
                "cluster": s.get("cluster"), "tier": s.get("tier"),
                "temperature": s.get("temperature"), "code_fidelity": s.get("code_fidelity"),
                "bitmap_assist": s.get("bitmap_assist"),
                "formats": s.get("formats", []), "domains": s.get("domains", []),
            } for s in styles_reg.get("styles", [])]
            _emit({"ok": True, "cmd": "list-styles", "count": len(rows), "items": rows})
            return 0

        routing_intent = any([args.brief, args.domain, args.mood, args.exclude])
        if args.record_pick and not routing_intent:
            if not args.history:
                raise RouteError("HISTORY_REQUIRED", "--record-pick 需配合 --history <json_path> 使用")
            history = record_pick(args.history, args.record_pick)
            _emit({"ok": True, "cmd": "record-pick",
                   "recorded_pick": resolve_style_slug(args.record_pick, styles_reg),
                   "history_path": str(Path(args.history)),
                   "history_count": len(history)})
            return 0

        history = load_history(args.history) if args.history else []
        result = route_style(
            brief=args.brief,
            domain=args.domain,
            format=args.format,
            mood=args.mood,
            exclude=args.exclude,
            has_photo=args.has_photo,
            pure_code=args.pure_code,
            history=history,
            top=args.top,
        )
        if args.record_pick:
            if not args.history:
                raise RouteError("HISTORY_REQUIRED", "--record-pick 需配合 --history <json_path> 使用")
            canon = resolve_style_slug(args.record_pick, styles_reg)
            if not canon:
                raise RouteError("UNKNOWN_STYLE", f"未知风格 slug: {args.record_pick}")
            history.append({"slug": canon, "ts": int(time.time())})
            save_history(args.history, history)
            result["recorded_pick"] = canon
            result["history_path"] = str(Path(args.history))
        if args.markdown:
            print(json.dumps(result, ensure_ascii=False))
            print()
            print(render_markdown(result))
        else:
            _emit(result)
        return 0
    except RouteError as exc:
        _emit({"ok": False, "error": exc.code, "hint": exc.hint})
        return 2


if __name__ == "__main__":
    sys.exit(main())
