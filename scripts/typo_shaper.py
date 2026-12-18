# -*- coding: utf-8 -*-
"""artboard V2.2.9 专业排版测宽与字形特征分析引擎（fontTools + 可选 uharfbuzz）。

子命令：
  features --font <ttf/otf>
      提取字重、可变轴（fvar: wght/wdth/...）、OpenType 特性（kern/liga/tnum/palt 等）
      与是否单字重字体。
  measure  --font <ttf/otf> --text "<文案>" --size <px> [--max-width <px>]
      用真实 hmtx 水平前进宽计算精确像素宽度、中英文比例、是否超宽，
      并给出建议断行 / 建议字号（可用时附带 HarfBuzz shaping 宽度）。
  balance  --text "<多行文案>" --font <ttf/otf> --size <px>
      评估多行标题视觉平衡度（行宽比/CV/评分）与末行孤字风险。

支持 --schema / --example / --brief，兼容 `python -I -B` 隔离模式。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
import unicodedata

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import _cli_contract as contract  # noqa: E402

TYPO_SCHEMA = {
    "name": "typo_shaper.py",
    "description": "专业排版测宽与字形特征分析（fontTools hmtx/fvar/GSUB/GPOS；可选 uharfbuzz shaping）",
    "subcommands": {
        "features": {
            "usage": "features --font <ttf/otf>",
            "output": {"family": "str", "subfamily": "str", "weight_class": "int",
                       "weight_name": "str", "variable": "bool", "axes": "list[{tag,min,default,max,name}]",
                       "has_wght_axis": "bool", "single_weight": "bool", "is_single_weight": "bool",
                       "features": "list[str]", "feature_support": {"kern": "bool", "liga": "bool",
                                                                      "tnum": "bool", "palt": "bool"}},
        },
        "measure": {
            "usage": "measure --font <ttf/otf> --text <文案> --size <px> [--max-width <px>]",
            "output": {"width_px": "number", "line_widths_px": "list[number]", "size_px": "number",
                       "cjk_count": "int", "latin_count": "int", "cjk_ratio": "number",
                       "latin_ratio": "number", "max_width": "number|null", "overflows": "bool",
                       "overflow_px": "number", "suggested_lines": "list[str]",
                       "suggested_breaks": "list[str]", "suggested_font_size": "number|null",
                       "shaped_width_px": "number|null"},
        },
        "balance": {
            "usage": "balance --text <多行文案> --font <ttf/otf> --size <px>",
            "output": {"line_count": "int", "lines": "list[{text,chars,width_px,cjk_count,latin_count}]",
                       "line_widths_px": "list[number]", "width_ratio_min_max": "number",
                       "balance_score": "number", "balanced": "bool", "orphan_risk": "bool",
                       "orphan_risk_level": "str", "orphan_risk_reasons": "list[str]",
                       "suggestions": "list[str]"},
        },
    },
    "flags": ["--schema", "--example", "--brief"],
    "exit_codes": {"0": "成功", "1": "FONT_NOT_FOUND / BAD_FONT / BAD_ARGS / MISSING_DEP"},
}

TYPO_EXAMPLE = {
    "commands": [
        "python scripts/typo_shaper.py features --font fonts/english-roboto-flex/RobotoFlex-VF.ttf",
        "python scripts/typo_shaper.py features --font fonts/alimama-dongfangdakai/AlimamaDongFangDaKai-Regular.ttf --brief",
        "python scripts/typo_shaper.py measure --font fonts/source-han-sans/NotoSansSC-VF.ttf --text \"春季新品发布会\" --size 120 --max-width 900",
        "python scripts/typo_shaper.py balance --font fonts/source-han-sans/NotoSansSC-VF.ttf --text \"春季新品\\n发布会\\n邀\" --size 120",
        "python scripts/typo_shaper.py --schema",
    ],
    "notes": "宽度按真实 hmtx advance × size / unitsPerEm 计算；中英文比例依据 CJK 表意文字与拉丁字母计数；孤字风险针对多行标题末行。",
}

_WEIGHT_NAMES = {
    100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular", 500: "Medium",
    600: "SemiBold", 700: "Bold", 800: "ExtraBold", 900: "Black",
}
_REQUIRED_FEATURES = ("kern", "liga", "tnum", "palt")


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:  # noqa: BLE001
        return False


def _load_font(path: str):
    from fontTools.ttLib import TTFont
    p = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(p):
        raise FileNotFoundError(p)
    try:
        try:
            font = TTFont(p, lazy=True, fontNumber=0)
        except Exception:
            font = TTFont(p, lazy=True)
        # 触发关键表加载，坏字体尽早失败
        _ = font.getBestCmap() or {}
        _ = font["head"].unitsPerEm
        return font, p
    except FileNotFoundError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"{type(exc).__name__}: {exc}") from exc


def _name(font, name_id: int) -> str:
    try:
        table = font["name"]
        try:
            rec = (table.getName(name_id, 3, 1, 0x409)
                   or table.getName(name_id, 1, 0, 0)
                   or table.getName(name_id, 3, 1, 0))
            if rec is not None:
                return str(rec.toUnicode()).strip()
        except Exception:  # noqa: BLE001
            pass
        return str(table.getDebugName(name_id) or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _cmap_hmtx(font):
    cmap = font.getBestCmap() or {}
    metrics = font["hmtx"].metrics
    return cmap, metrics


def _line_units(cmap, metrics, text: str):
    total = 0
    missing = []
    notdef_adv = metrics.get(".notdef", (0, 0))[0]
    for ch in text:
        g = cmap.get(ord(ch))
        if g is None:
            missing.append(ch)
            g = ".notdef"
        adv = metrics.get(g, metrics.get(".notdef", (0, 0)))[0]
        total += int(adv) if adv is not None else 0
    return total, missing


def _line_width_px(cmap, metrics, upem: int, text: str, size: float) -> float:
    units, _ = _line_units(cmap, metrics, text)
    return round(units * float(size) / float(upem), 4)


def _shaped_width_px(font_path: str, upem: int, text: str, size: float):
    """可选 uharfbuzz 真实字形整形宽度（包含 kern/liga 等）。未安装或失败返回 None。"""
    if not _has_module("uharfbuzz"):
        return None
    try:
        import uharfbuzz as hb
        with open(font_path, "rb") as f:
            data = f.read()
        face = hb.Face(data)
        font = hb.Font(face)
        font.scale = (upem, upem)
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(font, buf)
        total = sum(int(p.x_advance) for p in buf.glyph_positions)
        return round(total * float(size) / float(upem), 4)
    except Exception:  # noqa: BLE001
        return None


def _char_kind(ch: str) -> str:
    if not ch or ch.isspace() or unicodedata.category(ch)[0] == "Z":
        return "space"
    cp = ord(ch)
    if (0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF or 0xF900 <= cp <= 0xFAFF
            or 0x20000 <= cp <= 0x2FA1F or 0x3040 <= cp <= 0x30FF or 0xAC00 <= cp <= 0xD7AF):
        return "cjk"
    if ("A" <= ch <= "Z") or ("a" <= ch <= "z"):
        return "latin"
    if ch.isalpha():
        return "other_alpha"
    if ch.isdigit():
        return "digit"
    return "symbol"


def _text_ratio(text: str) -> dict:
    counts = {"cjk": 0, "latin": 0, "other_alpha": 0, "digit": 0, "symbol": 0, "space": 0}
    for ch in text:
        counts[_char_kind(ch)] += 1
    visible = counts["cjk"] + counts["latin"] + counts["other_alpha"] + counts["digit"] + counts["symbol"]
    base = visible or 0
    cjk_ratio = round(counts["cjk"] / base, 4) if base else 0.0
    latin_ratio = round(counts["latin"] / base, 4) if base else 0.0
    other_ratio = round((visible - counts["cjk"] - counts["latin"]) / base, 4) if base else 0.0
    return {
        "char_count": len(text),
        "visible_char_count": visible,
        "cjk_count": counts["cjk"],
        "latin_count": counts["latin"],
        "other_alpha_count": counts["other_alpha"],
        "digit_count": counts["digit"],
        "symbol_count": counts["symbol"],
        "space_count": counts["space"],
        "cjk_ratio": cjk_ratio,
        "latin_ratio": latin_ratio,
        "other_ratio": other_ratio,
        # 语义别名
        "chinese_count": counts["cjk"],
        "english_count": counts["latin"],
        "chinese_ratio": cjk_ratio,
        "english_ratio": latin_ratio,
        "non_space_count": base,
    }


def cmd_features(path: str) -> dict:
    font, abs_path = _load_font(path)
    try:
        upem = int(font["head"].unitsPerEm)
        weight_class = 400
        try:
            weight_class = int(font["OS/2"].usWeightClass)
        except Exception:  # noqa: BLE001
            pass
        weight_name = _WEIGHT_NAMES.get(weight_class)
        if weight_name is None:
            nearest = min(_WEIGHT_NAMES, key=lambda k: abs(k - weight_class))
            weight_name = _WEIGHT_NAMES[nearest]
        axes = []
        try:
            if "fvar" in font and font["fvar"].axes:
                for ax in font["fvar"].axes:
                    tag = str(ax.axisTag)
                    axes.append({
                        "tag": tag,
                        "min": float(ax.minValue),
                        "default": float(ax.defaultValue),
                        "max": float(ax.maxValue),
                        "name": _name(font, int(ax.axisNameID)) or tag,
                    })
        except Exception:  # noqa: BLE001
            axes = []
        axis_tags = [a["tag"] for a in axes]
        has_wght = any(t.lower() == "wght" for t in axis_tags)
        tags = set()
        for table_tag in ("GSUB", "GPOS"):
            try:
                if table_tag in font:
                    table = font[table_tag].table
                    fl = getattr(table, "FeatureList", None)
                    if fl is not None:
                        for fr in fl.FeatureRecord:
                            tags.add(str(fr.FeatureTag).lower())
            except Exception:  # noqa: BLE001
                pass
        try:
            if "kern" in font:
                tags.add("kern")
        except Exception:  # noqa: BLE001
            pass
        features = sorted(tags)
        support = {k: (k in tags) for k in _REQUIRED_FEATURES}
        all_support = {tag: True for tag in features}
        for k in _REQUIRED_FEATURES:
            all_support.setdefault(k, support[k])
        single_weight = not has_wght
        glyph_count = 0
        try:
            glyph_count = int(font["maxp"].numGlyphs)
        except Exception:  # noqa: BLE001
            glyph_count = len(font.getBestCmap() or {})
        try:
            font_format = "otf" if str(font.sfntVersion).strip() == "OTTO" else "ttf"
        except Exception:  # noqa: BLE001
            font_format = os.path.splitext(abs_path)[1].lstrip(".").lower()
        return {
            "ok": True, "cmd": "typo_shaper", "subcommand": "features",
            "font": abs_path,
            "family": _name(font, 1), "subfamily": _name(font, 2),
            "full_name": _name(font, 4), "postscript_name": _name(font, 6),
            "format": font_format, "units_per_em": upem, "glyph_count": glyph_count,
            "weight_class": weight_class, "weight": weight_class,
            "weight_name": weight_name, "is_bold": weight_class >= 600,
            "variable": bool(axes), "is_variable": bool(axes),
            "axes": axes,
            "axes_map": {a["tag"]: {"min": a["min"], "default": a["default"],
                                    "max": a["max"], "name": a["name"]} for a in axes},
            "axis_tags": axis_tags, "has_wght_axis": has_wght,
            "single_weight": single_weight, "is_single_weight": single_weight,
            "features": features, "feature_count": len(features),
            "feature_support": support, "required_features": support,
            "all_features": all_support,
            "uharfbuzz_available": _has_module("uharfbuzz"),
        }
    finally:
        try:
            font.close()
        except Exception:  # noqa: BLE001
            pass


def _wrap_to_width(cmap, metrics, upem, text: str, size: float, max_width: float) -> list[str]:
    if max_width <= 0 or not text:
        return [text]
    if _line_width_px(cmap, metrics, upem, text, size) <= max_width + 1e-6:
        return [text]
    lines: list[str] = []
    cur = ""
    for ch in text:
        if not cur:
            cur = ch
            continue
        candidate = cur + ch
        if _line_width_px(cmap, metrics, upem, candidate, size) > max_width + 1e-6:
            # 英文/含空格文案优先在最近空格处折行
            if ch != " " and " " in cur and not cur.rstrip().endswith(" "):
                head, _, tail = cur.rpartition(" ")
                if _line_width_px(cmap, metrics, upem, tail + ch, size) <= max_width + 1e-6:
                    lines.append(head.rstrip())
                    cur = (tail + ch).lstrip()
                    continue
            lines.append(cur.rstrip() if ch == " " else cur)
            cur = "" if ch == " " else ch
        else:
            cur = candidate
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [text]


def cmd_measure(font_path: str, text: str, size: float, max_width: float | None) -> dict:
    if size <= 0:
        raise ValueError("BAD_ARGS: --size 必须为正数")
    if max_width is not None and max_width < 0:
        raise ValueError("BAD_ARGS: --max-width 不能为负数")
    font, abs_path = _load_font(font_path)
    try:
        upem = int(font["head"].unitsPerEm)
        cmap, metrics = _cmap_hmtx(font)
        raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        lines = raw_lines if raw_lines else [text]
        line_widths = []
        missing_all = []
        total_units = 0
        for ln in lines:
            units, missing = _line_units(cmap, metrics, ln)
            total_units += units
            missing_all.extend(missing)
            line_widths.append(round(units * float(size) / float(upem), 4))
        width_px = max(line_widths) if line_widths else 0.0
        for ln in lines:
            _ = ln
        single_width_px = round(total_units * float(size) / float(upem), 4)
        ratio = _text_ratio(text)
        overflows = False
        overflow_px = 0.0
        overflow_pct = 0.0
        if max_width is not None and max_width > 0:
            overflows = width_px > max_width + 1e-6
            overflow_px = round(max(0.0, width_px - max_width), 4) if overflows else 0.0
            overflow_pct = round(100.0 * overflow_px / max_width, 4) if overflows else 0.0
        if max_width is not None and max_width > 0 and overflows:
            suggested_lines = _wrap_to_width(cmap, metrics, upem, text, size, max_width)
            # 多行原始文案逐行折行
            if len(lines) > 1:
                merged = []
                for ln in lines:
                    merged.extend(_wrap_to_width(cmap, metrics, upem, ln, size, max_width))
                suggested_lines = merged
            suggested_size = round(float(size) * (max_width / width_px), 2) if width_px > 0 else float(size)
            suggested_size = max(1.0, suggested_size)
        else:
            suggested_lines = lines
            suggested_size = float(size) if (max_width is not None and max_width > 0) else None
        shaped_width = _shaped_width_px(abs_path, upem, text, size)
        return {
            "ok": True, "cmd": "typo_shaper", "subcommand": "measure",
            "font": abs_path, "text": text, "size_px": float(size),
            "units_per_em": upem,
            "width_units": int(total_units),
            "width_px": single_width_px if len(lines) <= 1 else width_px,
            "width": single_width_px if len(lines) <= 1 else width_px,
            "single_line_width_px": single_width_px,
            "max_line_width_px": width_px,
            "line_widths_px": line_widths,
            "line_count": len(lines),
            "char_count": len(text),
            "missing_glyphs": sorted(set(missing_all)),
            "max_width": float(max_width) if (max_width is not None and max_width > 0) else None,
            "overflows": overflows, "overflow": overflows, "exceeds_max_width": overflows,
            "fits": (not overflows) if (max_width is not None and max_width > 0) else True,
            "overflow_px": overflow_px, "overflow_pct": overflow_pct,
            "suggested_font_size": suggested_size,
            "suggested_size_px": suggested_size,
            "suggested_line_count": len(suggested_lines),
            "suggested_lines": suggested_lines,
            "suggested_breaks": suggested_lines,
            "shaped_width_px": shaped_width,
            "shaping_engine": "uharfbuzz" if shaped_width is not None else "hmtx",
            **ratio,
        }
    finally:
        try:
            font.close()
        except Exception:  # noqa: BLE001
            pass


def cmd_balance(font_path: str, text: str, size: float) -> dict:
    if size <= 0:
        raise ValueError("BAD_ARGS: --size 必须为正数")
    font, abs_path = _load_font(font_path)
    try:
        upem = int(font["head"].unitsPerEm)
        cmap, metrics = _cmap_hmtx(font)
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        # 去掉末尾空行（排版中的尾部空行不参与平衡/孤字判断），保留中间行
        while len(lines) > 1 and lines[-1] == "":
            lines.pop()
        line_info = []
        widths = []
        for ln in lines:
            units, _missing = _line_units(cmap, metrics, ln)
            w = round(units * float(size) / float(upem), 4)
            widths.append(w)
            r = _text_ratio(ln)
            line_info.append({
                "text": ln, "chars": len(ln), "visible_chars": r["visible_char_count"],
                "width_px": w, "cjk_count": r["cjk_count"], "latin_count": r["latin_count"],
            })
        max_w = max(widths) if widths else 0.0
        min_w = min(widths) if widths else 0.0
        mean_w = (sum(widths) / len(widths)) if widths else 0.0
        std_w = 0.0
        if len(widths) > 1 and mean_w > 0:
            std_w = round((sum((w - mean_w) ** 2 for w in widths) / len(widths)) ** 0.5, 4)
        width_ratio = round(min_w / max_w, 4) if max_w > 0 else 1.0
        cv = round(std_w / mean_w, 4) if mean_w > 0 else 0.0
        last = lines[-1] if lines else ""
        last_visible = line_info[-1]["visible_chars"] if line_info else 0
        last_chars = len(last)
        last_w = widths[-1] if widths else 0.0
        last_ratio = round(last_w / max_w, 4) if max_w > 0 else 1.0
        total_visible = sum(x["visible_chars"] for x in line_info)
        reasons = []
        orphan_level = "none"
        orphan_risk = False
        if len(lines) > 1 and total_visible > 0:
            if last_visible <= 1:
                orphan_risk = True
                orphan_level = "high"
                reasons.append(f"末行仅 {last_visible} 个可见字符，存在明显孤字风险")
            elif last_visible <= 2 or last_ratio < 0.18:
                orphan_risk = True
                orphan_level = "medium"
                reasons.append(f"末行字符过少（{last_visible} 字 / 宽度比 {round(last_ratio * 100, 1)}%），存在孤字/短尾风险")
            elif last_visible <= 3 and last_ratio < 0.28:
                orphan_level = "low"
                reasons.append(f"末行偏短（{last_visible} 字 / 宽度比 {round(last_ratio * 100, 1)}%），建议留意收尾节奏")
        spread_penalty = 0.0
        if max_w > 0 and len(lines) > 1:
            spread_penalty = ((max_w - min_w) / max_w) * 60.0
        orphan_penalty = {"high": 25.0, "medium": 15.0, "low": 5.0, "none": 0.0}.get(orphan_level, 0.0)
        balance_score = round(max(0.0, min(100.0, 100.0 - spread_penalty - orphan_penalty)), 2)
        balanced = bool(balance_score >= 75.0 and not orphan_risk)
        suggestions = []
        if len(lines) <= 1:
            suggestions.append("当前为单行标题；多行标题可进一步评估平衡度与孤字风险。")
        elif orphan_risk:
            suggestions.append("末行孤字风险：建议微调断行位置（将上一行末尾 1–2 字移入末行）或缩小字号/加大行宽。")
        if max_w > 0 and width_ratio < 0.7:
            suggestions.append(f"行宽差异较大（最短/最长 = {width_ratio}），建议令各行宽度趋近或形成有意的阶梯节奏。")
        if not suggestions:
            suggestions.append("行宽分布较均衡，未检出明显孤字风险。")
        return {
            "ok": True, "cmd": "typo_shaper", "subcommand": "balance",
            "font": abs_path, "size_px": float(size), "text": text,
            "line_count": len(lines),
            "lines": line_info,
            "line_widths_px": widths,
            "line_chars": [len(ln) for ln in lines],
            "line_visible_chars": [x["visible_chars"] for x in line_info],
            "max_line_width_px": max_w, "min_line_width_px": min_w,
            "mean_line_width_px": round(mean_w, 4), "std_line_width_px": std_w,
            "width_ratio_min_max": width_ratio, "min_max_width_ratio": width_ratio,
            "width_cv": cv,
            "balance_score": balance_score, "balanced": balanced,
            "orphan_risk": orphan_risk, "orphan_risk_level": orphan_level,
            "orphan_risk_reasons": reasons,
            "last_line_chars": last_chars, "last_line_visible_chars": last_visible,
            "last_line_width_px": last_w, "last_line_width_ratio": last_ratio,
            "suggestions": suggestions,
        }
    finally:
        try:
            font.close()
        except Exception:  # noqa: BLE001
            pass


def _error(code: str, detail: str = "", hint: str = "") -> int:
    contract.emit_json({"ok": False, "cmd": "typo_shaper", "error": code,
                        "detail": detail, "hint": hint})
    return 1


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    raw = list(sys.argv[1:] if argv is None else argv)
    handled, rest, _flags = contract.prehandle_argv(
        raw, script="typo_shaper.py", schema=TYPO_SCHEMA, example=TYPO_EXAMPLE)
    if handled is not None:
        return handled
    p = argparse.ArgumentParser(
        prog="typo_shaper.py",
        description="artboard V2.2.9 专业排版测宽与字形特征分析（fontTools/可选 uharfbuzz）")
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("features", help="字体字重/可变轴/OpenType 特性/是否单字重")
    f.add_argument("--font", required=True, help="ttf/otf/ttc 字体路径")
    m = sub.add_parser("measure", help="真实 hmtx 精确测宽 + 超宽/断行/字号建议")
    m.add_argument("--font", required=True)
    m.add_argument("--text", required=True)
    m.add_argument("--size", type=float, required=True, help="字号 px")
    m.add_argument("--max-width", dest="max_width", type=float, default=None, help="最大行宽 px")
    b = sub.add_parser("balance", help="多行标题视觉平衡度与孤字风险评估")
    b.add_argument("--text", required=True)
    b.add_argument("--font", required=True)
    b.add_argument("--size", type=float, required=True, help="字号 px")
    a = p.parse_args(rest)

    try:
        if a.cmd == "features":
            result = cmd_features(a.font)
        elif a.cmd == "measure":
            result = cmd_measure(a.font, a.text, a.size, a.max_width)
        elif a.cmd == "balance":
            result = cmd_balance(a.font, a.text, a.size)
        else:
            return _error("USAGE", str(a.cmd), "可用子命令: features / measure / balance")
    except FileNotFoundError as exc:
        return _error("FONT_NOT_FOUND", str(exc), "检查 --font 路径是否存在")
    except ImportError as exc:
        return _error("MISSING_DEP", str(exc), "pip install fonttools（可选 uharfbuzz）")
    except ValueError as exc:
        msg = str(exc)
        if msg.startswith("BAD_ARGS:"):
            return _error("BAD_ARGS", msg.split(":", 1)[1].strip())
        return _error("BAD_FONT", msg, "--font 需为有效 TTF/OTF 字体文件")
    except Exception as exc:  # noqa: BLE001
        return _error("INTERNAL_ERROR", f"{type(exc).__name__}: {exc}")
    contract.emit_json(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
