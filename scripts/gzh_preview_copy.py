#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a self-contained WeChat Official Account (微信公众号) article preview-and-copy page.

V2.3.1 (7.3):
  - 离线 CSS 内联转换引擎：解析 <style> 与内联样式、计算层叠与继承、把 body 背景/字体/间距
    迁移到外层 <section>、把 flex/grid 转为微信安全的线性/表格流，并产出样式兼容差异清单
    （backdrop-filter / gradient / custom-font / box-shadow / position:absolute）。
  - 转换后二次清洗；预览与剪贴板使用同一份最终 HTML。
  - 本地图片清单（缩略图/来源/状态）、导出素材包、上传后 URL 映射替换；不盲目用大 Base64，
    超限明确提醒。
  - 页面与输出只面向本地复制；真实 mp.weixin.qq.com 后台草稿粘贴需用户授权真机测试。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html as html_mod
import io
import json
import os
import re
import sys
import tempfile
import urllib.parse
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from string import Template

MAX_DOCS = 100
MAX_TOTAL_BYTES = 64 * 1024 * 1024
EDITOR_URL = "https://mp.weixin.qq.com/"
MAX_INLINE_IMAGE_BYTES = 200 * 1024
MAX_TOTAL_INLINE_BYTES = 512 * 1024

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input",
             "link", "meta", "param", "source", "track", "wbr"}
DROP_TAGS = {"script", "iframe", "object", "embed", "applet", "form", "style",
             "link", "base", "meta", "template", "video", "audio", "source",
             "track", "svg", "math", "noscript", "canvas"}
ALLOWED_TAGS = {"section", "p", "h1", "h2", "h3", "h4", "h5", "h6", "span",
                "strong", "em", "del", "hr", "br", "img", "table", "thead",
                "tbody", "tr", "th", "td", "ul", "ol", "li", "a", "blockquote",
                "code", "figure", "figcaption"}
TAG_MAP = {
    "div": "section", "main": "section", "article": "section", "header": "section",
    "footer": "section", "nav": "section", "aside": "section", "pre": "section",
    "b": "strong", "i": "em", "small": "span", "u": "span", "s": "del",
    "mark": "span", "label": "span", "font": "span", "center": "section",
}
INHERITED = {"color", "font-family", "font-size", "font-weight", "font-style",
             "line-height", "letter-spacing", "text-align", "word-break",
             "white-space", "direction", "visibility"}
EMIT_PROPS = [
    "box-sizing", "display", "width", "max-width", "min-width", "height", "min-height",
    "margin", "margin-top", "margin-right", "margin-bottom", "margin-left",
    "padding", "padding-top", "padding-right", "padding-bottom", "padding-left",
    "background", "background-color", "background-image", "color",
    "font-family", "font-size", "font-weight", "font-style", "line-height",
    "letter-spacing", "text-align", "text-indent", "text-decoration",
    "white-space", "word-break", "overflow-wrap", "word-wrap", "vertical-align",
    "border", "border-top", "border-right", "border-bottom", "border-left",
    "border-radius", "border-collapse", "border-spacing", "border-color",
    "border-width", "border-style", "box-shadow", "text-shadow", "opacity",
    "overflow", "float", "clear", "list-style", "list-style-type", "table-layout",
    "position", "top", "left", "right", "bottom", "z-index",
]
GENERIC_FONTS = {
    "serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui",
    "-apple-system", "blinkmacsystemfont", "arial", "helvetica", "helvetica neue",
    "segoe ui", "georgia", "times new roman", "times", "courier new", "verdana",
    "tahoma", "pingfang sc", "hiragino sans gb", "microsoft yahei", "microsoft yahei ui",
    "simsun", "simhei", "noto sans sc", "source han sans sc", "heiti sc", "sf pro text",
    "sf mono", "menlo", "consolas", "liberation mono", "roboto", "ubuntu",
}
UNSAFE_CSS_RE = re.compile(r"[\\@]|url\s*\(|expression\s*\(|\bprogid\s*:|\b(?:image-set|image|cross-fade|element|paint)\s*\("
                           r"|(?:^|;)\s*(?:behavior|-moz-binding)\s*:", re.I)


class Node:
    __slots__ = ("tag", "attrs", "children", "parent", "_computed", "_declared", "_inline", "_orig_inline", "_plain")

    def __init__(self, tag, attrs=None, parent=None):
        self.tag = str(tag).lower()
        self.attrs = [[str(k).lower(), "" if v is None else str(v)] for k, v in (attrs or [])]
        self.children = []
        self.parent = parent
        self._computed = {}
        self._declared = {}
        self._inline = []
        self._orig_inline = []
        self._plain = ""


class DomParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("document")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(node)
        if node.tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        low = tag.lower()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == low:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if data:
            self.stack[-1].children.append(data)


def node_attr(node, name):
    for k, v in node.attrs:
        if k == name:
            return v
    return ""


def set_attr(node, name, value):
    for pair in node.attrs:
        if pair[0] == name:
            pair[1] = value
            return
    node.attrs.append([name, value])


def iter_nodes(node):
    for child in node.children:
        if isinstance(child, Node):
            yield child
            yield from iter_nodes(child)


def parse_declarations(block):
    out = []
    depth = 0
    quote = ""
    cur = []
    for ch in block:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
            cur.append(ch)
        elif ch == "(":
            depth += 1
            cur.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            cur.append(ch)
        elif ch == ";" and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        out.append("".join(cur))
    decls = []
    for item in out:
        if ":" not in item:
            continue
        prop, value = item.split(":", 1)
        prop = prop.strip().lower()
        value = value.strip()
        if not prop or not value or prop.startswith("--"):
            continue
        important = False
        if re.search(r"!\s*important\s*$", value, re.I):
            important = True
            value = re.sub(r"!\s*important\s*$", "", value, flags=re.I).strip()
        decls.append((prop, value, important))
    return decls


def expand_font(prop, value):
    """把 font 简写拆成 font-size / line-height / font-weight / font-style / font-family。"""
    if prop != "font":
        return None
    m = re.search(r"(\d+(?:\.\d+)?(?:px|em|rem|%|pt))(?:\s*/\s*([\d.]+(?:px|em|rem|%)?))?", value)
    if not m:
        return None
    out = [("font-size", m.group(1), False)]
    if m.group(2):
        out.append(("line-height", m.group(2), False))
    prefix = value[:m.start()].strip()
    for tok in prefix.split():
        low = tok.lower()
        if low in ("bold", "bolder", "lighter") or re.match(r"^[1-9]00$", low):
            out.append(("font-weight", low, False))
        elif low in ("italic", "oblique"):
            out.append(("font-style", low, False))
        elif low in ("normal", "small-caps"):
            pass
    rest = value[m.end():].strip()
    if rest:
        out.append(("font-family", rest, False))
    return out


def _strip_pseudo(compound):
    # 伪类/伪元素规则不参与静态层叠（:hover 等交互态在微信剪贴板中无效）
    if re.search(r"::?(hover|active|focus|visited|before|after|first-line|first-letter|selection|placeholder|disabled|checked)", compound):
        return None
    return re.sub(r"::?[a-zA-Z-]+(\([^)]*\))?", "", compound)


def parse_selector_list(text):
    """返回 [{parts:[(combinator, compound)], specificity, order}]。"""
    text = re.sub(r"\s+", " ", text.strip())
    if not text:
        return []
    selectors = []
    depth = 0
    cur = []
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            selectors.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        selectors.append("".join(cur).strip())
    parsed = []
    for sel in selectors:
        if not sel or sel in ("*",):
            continue
        tokens = re.split(r"\s*(>)\s*|\s+", sel)
        tokens = [t for t in tokens if t]
        parts = []
        comb = " "
        for tok in tokens:
            if tok == ">":
                comb = ">"
                continue
            comp = _strip_pseudo(tok)
            if comp is None:
                parts = None
                break
            if not comp:
                continue
            parts.append((comb, comp))
            comb = " "
        if not parts:
            continue
        spec = [0, 0, 0]
        for _, comp in parts:
            spec[0] += len(re.findall(r"#[A-Za-z0-9_-]+", comp))
            spec[1] += len(re.findall(r"\.[A-Za-z0-9_-]+", comp)) + len(re.findall(r"\[[^\]]+\]", comp))
            tag = re.match(r"^([a-zA-Z][a-zA-Z0-9-]*)", comp)
            if tag:
                spec[2] += 1
        parsed.append({"parts": parts, "specificity": tuple(spec), "selector": sel})
    return parsed


def compound_match(node, comp):
    if not isinstance(node, Node):
        return False
    comp = re.sub(r"\[([^\]]+)\]", lambda m: "[" + m.group(1) + "]", comp)
    if "[" in comp:
        for am in re.finditer(r"\[([A-Za-z0-9_-]+)(?:=[\"']?([^\"'\]]+)[\"']?)?\]", comp):
            name, val = am.group(1), am.group(2)
            got = node_attr(node, name.lower())
            if not got and not any(k == name.lower() for k, _ in node.attrs):
                return False
            if val is not None and got.strip("\"'") != val:
                return False
        comp = re.sub(r"\[[^\]]+\]", "", comp)
    if ":" in comp:
        return False
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9-]*|\*)?", comp)
    tag = m.group(1) if m else ""
    rest = comp[len(tag):] if tag and tag != "*" else comp
    if tag and tag != "*" and node.tag != tag.lower():
        return False
    for idm in re.finditer(r"#([A-Za-z0-9_-]+)", rest):
        if node_attr(node, "id") != idm.group(1):
            return False
    for cm in re.finditer(r"\.([A-Za-z0-9_-]+)", rest):
        classes = node_attr(node, "class").split()
        if cm.group(1) not in classes:
            return False
    return True


def selector_matches(node, parts, idx=None):
    if idx is None:
        idx = len(parts) - 1
    comb, comp = parts[idx]
    if not compound_match(node, comp):
        return False
    if idx == 0:
        return True
    prev_comb = parts[idx][0]
    parent = node.parent
    if prev_comb == ">":
        return isinstance(parent, Node) and selector_matches(parent, parts, idx - 1)
    while isinstance(parent, Node):
        if selector_matches(parent, parts, idx - 1):
            return True
        parent = parent.parent
    return False

# (Part B) CSS cascade / inheritance / compat collector / transform / serialize

FONT_FACE_RE = re.compile(r"@font-face\s*\{", re.I)
IMPORT_RE = re.compile(r"@import\b[^;]*;?", re.I)
AT_RULE_BLOCK_RE = re.compile(r"@(?:media|supports|layer|container|keyframes|-webkit-keyframes)[^{]*\{")


def _parse_css_rules(text, order_start, rules, meta):
    """递归解析 CSS 规则；@media 内部规则展开（不丢弃移动端媒体查询里的样式）。"""
    order = order_start
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    if FONT_FACE_RE.search(text):
        meta.append({"kind": "custom-font", "status": "degraded",
                     "detail": "@font-face 自定义字体声明",
                     "action": "微信编辑区不携带自定义字体，粘贴后回退系统字体；关键信息避免只靠字体表达"})
    for im in IMPORT_RE.finditer(text):
        meta.append({"kind": "css-import", "status": "lost", "detail": im.group(0)[:120],
                     "action": "@import 外部样式已剔除，不会随剪贴板生效"})
    text = IMPORT_RE.sub("", text)
    # 移除 @font-face / @keyframes 等块（连同嵌套内容）
    cleaned = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "@":
            m = re.match(r"@([a-zA-Z-]+)[^{;]*(\{|;)", text[i:])
            if m and m.group(1).lower() in ("font-face", "keyframes", "-webkit-keyframes", "charset", "namespace"):
                if m.group(2) == ";":
                    i += m.end()
                    continue
                depth = 0
                j = i + m.end() - 1
                while j < n:
                    if text[j] == "{":
                        depth += 1
                    elif text[j] == "}":
                        depth -= 1
                        if depth == 0:
                            j += 1
                            break
                    j += 1
                i = j
                continue
            m2 = re.match(r"@(media|supports|layer|container)\b[^{]*\{", text[i:], re.I)
            if m2:
                # 展开 @media 内层规则
                depth = 0
                j = i + m2.end() - 1
                start = j + 1
                while j < n:
                    if text[j] == "{":
                        depth += 1
                    elif text[j] == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                inner = text[start:j]
                order = _parse_css_rules(inner, order, rules, meta)
                i = j + 1
                continue
        cleaned.append(text[i])
        i += 1
    text = "".join(cleaned)
    pos = 0
    while True:
        m = re.search(r"([^{}]+)\{([^{}]*)\}", text[pos:], re.S)
        if not m:
            break
        sel_text = m.group(1).strip()
        body = m.group(2)
        pos += m.end()
        decls = parse_declarations(body)
        if not decls or not sel_text or sel_text.startswith("@"):
            continue
        _compat_from_decls(decls, "css:" + sel_text[:60], meta)
        for sel in parse_selector_list(sel_text):
            rule = {"parts": sel["parts"], "specificity": sel["specificity"],
                    "selector": sel["selector"], "order": order, "decls": decls}
            rules.append(rule)
            order += 1
    return order


def _compat_from_decls(decls, where, collector):
    for prop, value, _imp in decls:
        low = value.lower()
        if prop in ("backdrop-filter", "-webkit-backdrop-filter"):
            collector.append({"kind": "backdrop-filter", "status": "lost",
                              "detail": f"{where}: {prop}: {value[:80]}",
                              "action": "微信编辑器会移除毛玻璃滤镜，背景退化为普通色块"})
        if "gradient(" in low:
            collector.append({"kind": "gradient", "status": "degraded",
                              "detail": f"{where}: {prop}: {value[:100]}",
                              "action": "微信可能降级或移除渐变，建议同时提供纯色背景回退"})
        if prop in ("box-shadow", "text-shadow"):
            collector.append({"kind": "box-shadow", "status": "degraded",
                              "detail": f"{where}: {prop}: {value[:80]}",
                              "action": "阴影可能被移除或削弱，不承载关键信息"})
        if prop == "position" and low.startswith("absolute"):
            collector.append({"kind": "position-absolute", "status": "converted",
                              "detail": f"{where}: position: {value}",
                              "action": "已移除绝对定位并按线性阅读流输出"})
        if prop in ("display",) and low in ("flex", "inline-flex", "grid", "inline-grid"):
            collector.append({"kind": "flex-grid", "status": "converted",
                              "detail": f"{where}: display: {value}",
                              "action": "已转为微信安全的线性/表格兼容流"})
        if prop == "font-family":
            families = [f.strip().strip("\"'").lower() for f in value.split(",") if f.strip()]
            custom = [f for f in families if f and f not in GENERIC_FONTS]
            if custom:
                collector.append({"kind": "custom-font", "status": "degraded",
                                  "detail": f"{where}: font-family: {value[:100]}",
                                  "action": "自定义字体不会随剪贴板携带，将回退系统字体"})


def compute_styles(body_node, rules, collector):
    """计算层叠与继承：rule 排序(important, specificity, order) < inline。"""
    order = 0
    for rule in rules:
        for prop, value, important in rule["decls"]:
            exp = expand_font(prop, value)
            decls = exp if exp else [(prop, value, important)]
            for p, v, imp in decls:
                rule.setdefault("_flat", []).append((p, v, imp or important))
    def walk(node, inherited):
        computed = dict(inherited)
        winners = {}
        if isinstance(node, Node) and node.tag not in ("document",):
            for rule in rules:
                matched = False
                for parts in [rule["parts"]]:
                    if selector_matches(node, parts):
                        matched = True
                        break
                if not matched:
                    continue
                for idx, (prop, value, important) in enumerate(rule.get("_flat", [])):
                    key = (1 if important else 0, 0, rule["specificity"], rule["order"], idx)
                    if prop not in winners or key >= winners[prop][0]:
                        winners[prop] = (key, value)
            inline = parse_declarations(node_attr(node, "style"))
            node._orig_inline = [(p, v) for p, v, _ in inline]
            in_idx = 0
            for prop, value, important in inline:
                exp = expand_font(prop, value)
                decls = exp if exp else [(prop, value, important)]
                for p, v, imp in decls:
                    in_idx += 1
                    key = (1 if (important or imp) else 0, 1, (0, 0, 0), 10**9, in_idx)
                    if p not in winners or key >= winners[p][0] or not winners[p][0][1]:
                        if p not in winners or key >= winners[p][0]:
                            winners[p] = (key, v)
            for prop, (key, value) in winners.items():
                if prop in INHERITED or prop in EMIT_PROPS or prop in ("background", "background-color"):
                    computed[prop] = value
            computed = {k: v for k, v in computed.items() if k not in ("position",) or not v.lower().startswith("absolute")}
            node._declared = {p: v for p, (_k, v) in winners.items()}
            node._computed = computed
            _compat_from_decls([(p, v, False) for p, (_k, v) in winners.items()],
                               "computed:" + node.tag, collector)
        inherited_next = {k: computed[k] for k in INHERITED if k in computed}
        for child in list(getattr(node, "children", [])):
            if isinstance(child, Node):
                walk(child, inherited_next)
    walk(body_node, {})
    return body_node


def _style_for(node, collector=None, emit_inherited=True):
    """序列化节点的最终内联样式：保留原始内联声明顺序，再追加其余计算属性。"""
    computed = node._computed or {}
    parts = []
    seen = set()
    for prop, raw_val in getattr(node, "_orig_inline", []):
        if prop in ("font",):
            continue
        if prop not in EMIT_PROPS and prop not in ("background", "background-color"):
            continue
        val = computed.get(prop, raw_val)
        if prop == "position" and str(val).lower().startswith(("absolute", "fixed")):
            continue
        if not _safe_css_value(prop, val):
            continue
        parts.append(f"{prop}:{val}")
        seen.add(prop)
    for prop in EMIT_PROPS:
        if prop in seen:
            continue
        val = computed.get(prop)
        if val is None or val == "":
            continue
        if prop in ("display",) and str(val).lower() in ("flex", "inline-flex", "grid", "inline-grid"):
            val = "block"
        if prop == "position":
            continue  # 绝对/相对定位统一线性化
        if not _safe_css_value(prop, val):
            continue
        if prop in INHERITED and not emit_inherited:
            continue
        parts.append(f"{prop}:{val}")
        seen.add(prop)
    return ";".join(parts)


def _safe_css_value(prop, value):
    value = str(value)
    if UNSAFE_CSS_RE.search(value) or re.search(r"url\s*\(", value, re.I):
        return False
    if prop == "position" and value.lower().startswith("fixed"):
        return False
    return True

# (Part C) DOM transform (flex/grid -> table/linear, body -> section), sanitize/serialize

BODY_MIGRATE_PROPS = [
    "background", "background-color", "background-image", "color", "font-family",
    "font-size", "font-weight", "font-style", "line-height", "letter-spacing",
    "text-align", "word-break", "overflow-wrap", "padding", "padding-top",
    "padding-right", "padding-bottom", "padding-left", "margin", "margin-top",
    "margin-right", "margin-bottom", "margin-left", "max-width", "box-sizing",
]


def _new_node(tag, style, children=None):
    node = Node(tag)
    node._computed = dict(style)
    node.children = list(children or [])
    for c in node.children:
        if isinstance(c, Node):
            c.parent = node
    return node


def _strip_dropped(node):
    kept = []
    for child in node.children:
        if isinstance(child, Node):
            if child.tag in DROP_TAGS:
                continue
            kept.append(child)
        else:
            kept.append(child)
    node.children = kept
    for child in kept:
        if isinstance(child, Node):
            _strip_dropped(child)


def _extract_body(root):
    """找到 body（或无 body 时取全部非 head 内容），返回 (body_children, body_node_or_None, style_texts)。"""
    styles = []
    for node in list(iter_nodes(root)):
        if node.tag == "style":
            styles.append("".join(c for c in node.children if isinstance(c, str)))
    body = None
    for node in iter_nodes(root):
        if node.tag == "body":
            body = node
            break
    if body is None:
        body = Node("body")
        body._computed = {}
        for child in root.children:
            if isinstance(child, Node) and child.tag in ("html", "head"):
                for sub in child.children:
                    if isinstance(sub, Node) and sub.tag == "head":
                        continue
                    body.children.append(sub)
            else:
                body.children.append(child)
    _strip_dropped(body)
    return body, styles


def _transform_node(node, collector):
    """递归转换 flex/grid 为微信安全流；返回替换后的节点/节点列表。"""
    if not isinstance(node, Node):
        return node
    style = node._computed or {}
    disp = str(style.get("display", "")).lower()
    children = []
    for child in node.children:
        if isinstance(child, Node):
            res = _transform_node(child, collector)
            if isinstance(res, list):
                children.extend(res)
            else:
                children.append(res)
        else:
            children.append(child)
    node.children = children
    if disp in ("flex", "inline-flex", "grid", "inline-grid"):
        if disp.startswith("grid"):
            cols = 1
            gtc = str(style.get("grid-template-columns", "")).strip()
            if gtc and gtc != "none":
                if "repeat(" in gtc:
                    m = re.search(r"repeat\(\s*(\d+)", gtc)
                    cols = max(1, int(m.group(1))) if m else len(gtc.split())
                else:
                    cols = len([t for t in gtc.split() if t])
            row_like = cols > 1
            ncols = cols
        else:
            direction = str(style.get("flex-direction", "row")).lower()
            row_like = direction.startswith("row")
            ncols = 1
            for c in children:
                if isinstance(c, Node) and c._computed.get("flex") and re.match(r"^\d+$", c._computed.get("flex")):
                    ncols += 0
        element_children = [c for c in children if isinstance(c, Node)]
        if row_like and len(element_children) >= 2:
            ncol = max(2, ncols if disp.startswith("grid") and ncols > 1 else len(element_children))
            table_style = {}
            for k in ("width", "max-width", "margin", "margin-top", "margin-right", "margin-bottom", "margin-left",
                      "background", "background-color", "border", "border-radius", "padding", "padding-top",
                      "padding-right", "padding-bottom", "padding-left", "color", "font-family", "font-size",
                      "font-weight", "line-height", "letter-spacing", "text-align", "box-sizing"):
                if k in style and _safe_css_value(k, style[k]):
                    table_style[k] = style[k]
            table_style["display"] = "table"
            table_style.setdefault("width", "100%")
            table_style["border-collapse"] = "collapse"
            cells = []
            # 单元格：每个直接子元素放进 td；连续文本也放进独立 td 以免丢失
            groups = []
            for c in children:
                if isinstance(c, Node):
                    groups.append([c])
                elif isinstance(c, str) and c.strip():
                    groups.append([c])
            n = max(1, len(groups))
            for grp in groups:
                child = grp[0]
                td_style = {"width": f"{max(1, int(round(100 / n)))}%" if n > 1 else "100%",
                            "vertical-align": "top", "box-sizing": "border-box", "padding": "6px", "border": "0"}
                if isinstance(child, Node):
                    if "background" in child._computed or "background-color" in child._computed:
                        pass
                td = _new_node("td", td_style, [child])
                cells.append(td)
            tr = _new_node("tr", {"box-sizing": "border-box"}, cells)
            tbody = _new_node("tbody", {"box-sizing": "border-box"}, [tr])
            table = _new_node("table", table_style, [tbody])
            collector.append({"kind": "flex-grid", "status": "converted",
                              "detail": f"<{node.tag}> display:{disp} → table 流",
                              "action": "已转为微信安全的表格兼容流"})
            return table
        # 线性流：块级纵向堆叠
        style["display"] = "block"
        for c in children:
            if isinstance(c, Node):
                cstyle = c._computed
                if cstyle.get("display") in ("flex", "inline-flex", "grid", "inline-grid"):
                    cstyle["display"] = "block"
                if c.tag in ("section", "p", "ul", "ol", "table", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"):
                    cstyle.setdefault("display", "block")
        collector.append({"kind": "flex-grid", "status": "converted",
                          "detail": f"<{node.tag}> display:{disp} → 线性块流",
                          "action": "已转为微信安全的线性流"})
    return node


def _sanitize_style_value(style_str):
    if not style_str:
        return ""
    if UNSAFE_CSS_RE.search(style_str):
        # 逐条过滤危险声明，保留其余
        pass
    out = []
    for prop, value, _imp in parse_declarations(style_str):
        if not _safe_css_value(prop, value):
            continue
        out.append(f"{prop}:{value}")
    return ";".join(out)


def _safe_url(url, *, image=False):
    value = str(url or "").strip()
    if not value or "\\" in value or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value):
        return ""
    low = value.lower()
    if low.startswith(("data:",)):
        if image and re.match(r"^data:image/(?:png|jpe?g|gif|webp|avif|bmp);base64,", value, re.I):
            return value
        return ""
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", value):
        scheme = value.split(":", 1)[0].lower()
        if image and scheme in ("http", "https"):
            return value
        if not image and scheme in ("http", "https", "mailto", "tel"):
            return value
        return ""
    return value


def _escape_text(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _escape_attr(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _serialize(node, out):
    if isinstance(node, str):
        out.append(_escape_text(node))
        return
    tag = TAG_MAP.get(node.tag, node.tag)
    if tag not in ALLOWED_TAGS:
        tag = "section" if node.children and any(isinstance(c, Node) and c.tag in ("section", "div", "p", "table", "ul", "ol") for c in node.children) else "span"
    style = _sanitize_style_value(_style_for(node))
    attrs = [f'style="{_escape_attr(style)}"']
    if tag == "a":
        href = _safe_url(node_attr(node, "href"), image=False)
        if href:
            attrs.insert(0, f'href="{_escape_attr(href)}"')
    if tag == "img":
        src = _safe_url(node_attr(node, "src"), image=True)
        if src:
            attrs.insert(0, f'src="{_escape_attr(src)}"')
            orig = node_attr(node, "data-gzh-src") or node_attr(node, "src")
            if orig:
                attrs.append(f'data-gzh-src="{_escape_attr(orig)}"')
        alt = node_attr(node, "alt")
        if alt and src:
            attrs.append(f'alt="{_escape_attr(alt)}"')
    for name in ("colspan", "rowspan"):
        val = node_attr(node, name)
        if val and re.match(r"^\d+$", val):
            attrs.append(f'{name}="{val}"')
    out.append(f"<{tag} {' '.join(attrs)}>")
    if tag in ("img", "br", "hr"):
        return
    for child in node.children:
        _serialize(child, out)
    out.append(f"</{tag}>")


def convert_document(markup, base="", title="", image_map=None):
    """离线转换 + 二次清洗。返回最终 HTML 与兼容差异清单、图片清单、警告。"""
    parser = DomParser()
    parser.feed(str(markup or ""))
    parser.close()
    root = parser.root
    body, style_texts = _extract_body(root)
    collector = []
    rules = []
    order = 0
    for css in style_texts:
        _compat_from_decls(parse_declarations(css), "style", collector)
        order = _parse_css_rules(css, order, rules, collector)
    compute_styles(body, rules, collector)
    # body 样式迁移到外层 section
    body_computed = body._computed or {}
    migrate = {}
    for prop in BODY_MIGRATE_PROPS:
        val = body_computed.get(prop)
        if val and _safe_css_value(prop, val):
            migrate[prop] = val
    if body.tag != "body" and not migrate:
        pass
    # flex/grid 转换作用于 body 子节点（以及 body 自身如为 flex/grid）
    transformed_children = []
    body_disp = str(body_computed.get("display", "")).lower()
    if body_disp in ("flex", "inline-flex", "grid", "inline-grid"):
        tmp = _new_node("section", {"display": body_disp}, body.children)
        _transform_node(tmp, collector)
        transformed_children = tmp.children
    else:
        for child in body.children:
            res = _transform_node(child, collector) if isinstance(child, Node) else child
            if isinstance(res, list):
                transformed_children.extend(res)
            else:
                transformed_children.append(res)
    section = _new_node("section", migrate, transformed_children)
    section._orig_inline = []
    # 图片清单（在序列化前扫描，用于映射和素材包）
    base_dir = _base_to_dir(base)
    images = []
    counts = {}
    for node in iter_nodes(section):
        if node.tag != "img":
            continue
        raw_src = node_attr(node, "src")
        mapped = _apply_map_lookup(raw_src, image_map, base_dir)
        if mapped:
            set_attr(node, "src", mapped)
        info = _describe_image(raw_src, base_dir, title, mapped)
        images.append(info)
        counts[info["status"]] = counts.get(info["status"], 0) + 1
        set_attr(node, "data-gzh-src", raw_src)
        if not node_attr(node, "alt"):
            set_attr(node, "alt", info.get("name") or "")
    # 二次清洗：序列化后校验禁用模式（class/id/script/style 标签由构建器保证不产生）
    out = []
    _serialize(section, out)
    final_html = "".join(out)
    warnings = []
    inline_bytes = sum(img.get("bytes", 0) for img in images if img["source"] == "data")
    if inline_bytes > MAX_TOTAL_INLINE_BYTES or any(img["source"] == "data" and img.get("bytes", 0) > MAX_INLINE_IMAGE_BYTES for img in images):
        warnings.append("内联 Base64 图片体积超限（单张>%dKB 或合计>%dKB）：微信编辑器可能过滤/截断，请上传素材库后替换 URL"
                        % (MAX_INLINE_IMAGE_BYTES // 1024, MAX_TOTAL_INLINE_BYTES // 1024))
    for img in images:
        w = img.get("warning")
        if w and w not in warnings:
            warnings.append(w)
    # 去重兼容差异清单
    seen = set()
    items = []
    for it in collector:
        key = (it["kind"], it["detail"])
        if key in seen:
            continue
        seen.add(key)
        items.append(it)
    compat = {"schema": "gzh_compat_diff_v1", "items": items,
              "counts": _count_kinds(items),
              "degraded": len([i for i in items if i["status"] == "degraded"]),
              "lost": len([i for i in items if i["status"] == "lost"]),
              "converted": len([i for i in items if i["status"] == "converted"])}
    return {"html": final_html, "compat": compat, "images": images, "warnings": warnings,
            "body_migrated": sorted(migrate.keys()), "image_counts": counts}


def _count_kinds(items):
    out = {}
    for it in items:
        out[it["kind"]] = out.get(it["kind"], 0) + 1
    return out

# (Part D) image helpers / asset pack / mapping

def _base_to_dir(base):
    """把 file:/// URI 或目录路径转为本地目录 Path（无法解析返回 None）。"""
    if not base:
        return None
    try:
        text = str(base)
        if text.startswith("file:"):
            parsed = urllib.parse.urlsplit(text)
            path = urllib.parse.unquote(parsed.path or "")
            if os.name == "nt" and re.match(r"^/[A-Za-z]:", path):
                path = path[1:]
            p = Path(path)
            return p if p.is_dir() else (p.parent if p.parent.is_dir() else None)
        p = Path(text)
        return p if p.is_dir() else (p.parent if p.is_file() else None)
    except Exception:
        return None


def _make_thumb(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            im = im.convert("RGBA")
            im.thumbnail((120, 120))
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        try:
            data = Path(path).read_bytes()
            if len(data) <= 40000:
                ext = Path(path).suffix.lower().lstrip(".") or "png"
                mime = "jpeg" if ext in ("jpg", "jpeg") else ext
                return f"data:image/{mime};base64," + base64.b64encode(data).decode("ascii")
        except Exception:
            pass
    return ""


def _describe_image(src, base_dir, doc_title, mapped=None):
    src = str(src or "")
    low = src.lower()
    info = {"src": src, "name": "", "source": "unknown", "status": "unknown",
            "thumb": "", "bytes": 0, "path": "", "url": "", "replacement": "", "warning": ""}
    if low.startswith("data:image/"):
        info["source"] = "data"
        info["name"] = "inline-data-image"
        info["bytes"] = len(src)
        info["status"] = "inline_data"
        if len(src) > MAX_INLINE_IMAGE_BYTES:
            info["warning"] = "Base64 图片 %.0fKB 超过 %dKB：微信编辑器可能过滤，请上传素材库后替换 URL" % (
                len(src) / 1024, MAX_INLINE_IMAGE_BYTES // 1024)
        return info
    if low.startswith("data:"):
        info["source"] = "data"
        info["name"] = "removed-data-uri"
        info["status"] = "unsafe_data_removed"
        info["warning"] = "非栅格 data URL 已移除（不进入剪贴板）"
        return info
    if low.startswith(("http://", "https://", "//")):
        info["source"] = "remote"
        info["url"] = src
        info["name"] = os.path.basename(urllib.parse.urlsplit(src).path) or src[:60]
        info["status"] = "url_mapped" if mapped else "remote_url"
        info["replacement"] = mapped or ""
        return info
    info["source"] = "local"
    info["name"] = os.path.basename(urllib.parse.urlsplit(src).path) or src
    local_path = None
    if base_dir is not None:
        try:
            cand = Path(urllib.parse.unquote(src))
            if not cand.is_absolute():
                cand = Path(base_dir) / cand
            if cand.is_file():
                local_path = cand.resolve()
        except Exception:
            local_path = None
    if local_path is not None:
        info["path"] = str(local_path)
        try:
            info["bytes"] = local_path.stat().st_size
        except OSError:
            pass
        info["thumb"] = _make_thumb(local_path)
        if mapped:
            info["status"] = "url_mapped"
            info["replacement"] = mapped
        else:
            info["status"] = "needs_upload"
            info["warning"] = "本地图片尚未替换为已上传 URL：请导出素材包上传到公众号素材库，再填写 URL 映射"
    else:
        info["status"] = "missing_local"
        info["warning"] = "无法解析的图片地址（本地文件不存在或超出工程目录）：%s" % src[:120]
    if mapped:
        info["status"] = "url_mapped"
        info["replacement"] = mapped
    return info


def _apply_map_lookup(src, image_map, base_dir):
    """在 URL 映射中查找：原 src / 文件名 / 相对路径 / 绝对路径。"""
    if not image_map or not src:
        return ""
    if src in image_map:
        return str(image_map[src])
    name = os.path.basename(urllib.parse.urlsplit(src).path)
    if name in image_map:
        return str(image_map[name])
    if base_dir is not None:
        try:
            cand = Path(base_dir) / urllib.parse.unquote(src)
            relp = os.path.relpath(cand, base_dir).replace("\\", "/")
            if relp in image_map:
                return str(image_map[relp])
            if str(cand.resolve()) in image_map:
                return str(image_map[str(cand.resolve())])
        except Exception:
            pass
    return ""


def apply_mapping_to_final_html(final_html, image_map):
    """将 URL 映射应用到已生成 HTML 中（按 data-gzh-src / src / 文件名）。"""
    if not image_map:
        return final_html

    def repl(m):
        tag = m.group(0)
        src_m = re.search(r'\bsrc="([^"]*)"', tag)
        orig_m = re.search(r'\bdata-gzh-src="([^"]*)"', tag)
        src = html_mod.unescape(src_m.group(1)) if src_m else ""
        orig = html_mod.unescape(orig_m.group(1)) if orig_m else src
        new_url = image_map.get(src) or image_map.get(orig) or image_map.get(os.path.basename(urllib.parse.urlsplit(orig).path))
        if new_url:
            tag = re.sub(r'\bsrc="[^"]*"', 'src="' + _escape_attr(new_url) + '"', tag, count=1)
        return tag
    return re.sub(r"<img\b[^>]*>", repl, final_html)


def write_assets_pack(output_path, docs_images):
    """把本地图片 + manifest.json 打成 zip，放在输出文件旁；返回 (path or '', manifest)。"""
    entries = []
    seen = set()
    for doc_title, images in docs_images:
        for img in images:
            if img.get("source") == "local" and img.get("path") and Path(img["path"]).is_file():
                if img["path"] in seen:
                    continue
                seen.add(img["path"])
                entries.append((doc_title, img))
    if not entries:
        return "", {"images": [], "note": "no local images"}
    out = Path(output_path)
    zip_path = out.with_name(out.stem + ".assets.zip")
    manifest = {"schema": "gzh_assets_pack_v1", "output": str(out),
                "images": [{"doc": t, "src": i["src"], "name": i["name"], "file": "images/" + i["name"],
                            "status": i["status"], "bytes": i.get("bytes", 0)} for t, i in entries],
                "note": "上传这些图片到公众号素材库，然后用页面/CLI 的 URL 映射替换 src 后再复制"}
    fd, tmp = tempfile.mkstemp(prefix=".gzh-assets-", suffix=".tmp", dir=str(out.parent))
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
            for t, img in entries:
                arc = "images/" + img["name"]
                zf.write(img["path"], arc)
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        os.replace(tmp, zip_path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
    return zip_path.name, manifest

PAGE_TEMPLATE = Template(r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>$page_title</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f5f6f8;color:#1d2430;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif}
.top{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid #e5e8ee;padding:14px 22px;box-shadow:0 3px 12px rgba(18,45,68,.06)}
.wrap{max-width:1280px;margin:0 auto}
.title{font-size:20px;font-weight:700;line-height:1.4}
.sub{margin-top:5px;color:#667085;font-size:13px;line-height:1.6}
.controls{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:12px}
.select{min-width:240px;max-width:100%;height:38px;padding:0 12px;border:1px solid #d0d7e2;border-radius:8px;background:#fff;color:#1d2430;font-size:13px}
.button{min-height:38px;padding:0 16px;border:0;border-radius:8px;background:#1a73e8;color:#fff;font-size:13px;font-weight:600;cursor:pointer}
.button.secondary{background:#f2f4f7;color:#344054;border:1px solid #d0d7e2}
.button:focus-visible,.select:focus-visible{outline:3px solid #78baff;outline-offset:2px}
.status{max-width:1280px;margin:10px auto 0;padding:0 22px;color:#15803d;font-size:13px;line-height:1.6}
.hint{max-width:1280px;margin:12px auto 0;padding:12px 15px;border:1px solid #e5e7eb;border-radius:8px;background:#fff;color:#475467;font-size:12.5px;line-height:1.7}
.layout{max-width:1280px;margin:18px auto 48px;padding:0 16px;display:flex;gap:18px;align-items:flex-start;flex-wrap:wrap}
.preview-col{flex:1 1 460px;min-width:320px}
.preview-shell{margin:0 auto;padding:10px;background:#e5e8ee;border-radius:16px;box-shadow:0 10px 30px rgba(18,45,68,.1);width:100%;max-width:430px}
iframe{display:block;width:100%;height:calc(100vh - 260px);min-height:640px;border:0;background:#fff;border-radius:10px}
.side-col{flex:0 0 380px;max-width:100%;display:flex;flex-direction:column;gap:12px}
.card{background:#fff;border:1px solid #e5e8ee;border-radius:10px;padding:12px 14px}
.card h3{margin:0 0 8px;font-size:14px}
.badge{display:inline-block;padding:1px 7px;border-radius:999px;font-size:11px;border:1px solid #d0d7e2;background:#f8fafc;color:#475467;margin:0 4px 4px 0}
.badge.lost{background:#fef2f2;border-color:#fecaca;color:#b42318}
.badge.degraded{background:#fff7ed;border-color:#fed7aa;color:#9a3412}
.badge.converted{background:#eff6ff;border-color:#bfdbfe;color:#1d4ed8}
.badge.ok{background:#f0fdf4;border-color:#bbf7d0;color:#15803d}
.badge.warn{background:#fffbeb;border-color:#fde68a;color:#92400e}
.compat-item{font-size:12px;line-height:1.6;padding:6px 0;border-top:1px dashed #e5e8ee}
.compat-item:first-child{border-top:0}
.compat-item .detail{color:#344054;word-break:break-all}
.compat-item .action{color:#667085}
.img-item{display:flex;gap:8px;padding:7px 0;border-top:1px dashed #e5e8ee;font-size:12px}
.img-item:first-child{border-top:0}
.img-thumb{width:56px;height:56px;flex:0 0 56px;border-radius:6px;background:#f2f4f7;border:1px solid #e5e8ee;object-fit:contain}
.img-meta{min-width:0;line-height:1.55;word-break:break-all}
textarea.mapbox{width:100%;min-height:72px;border:1px solid #d0d7e2;border-radius:8px;padding:8px;font:12px/1.5 Consolas,monospace}
.warn-list{color:#92400e;font-size:12px;line-height:1.6;margin:6px 0 0;padding-left:18px}
.small{font-size:12px;color:#667085;line-height:1.6}
a.dl{color:#1a73e8;font-weight:600}
@media(max-width:900px){.side-col{flex:1 1 100%}.layout{padding:0 8px}}
</style></head><body>
<header class="top"><div class="wrap">
  <div class="title">公众号文章预览 · 一键复制到微信公众号</div>
  <div class="sub">离线 CSS 内联 → 二次清洗 → 手机宽度预览；预览与剪贴板使用同一份最终 HTML。真实 mp.weixin.qq.com 后台草稿粘贴待用户授权真机测试。</div>
  <div class="controls">
    <label for="pick">当前版本</label>
    <select id="pick" class="select" aria-label="选择文章版本"></select>
    <label for="widthPick">预览宽度</label>
    <select id="widthPick" class="select" style="min-width:120px">
      <option value="375">375 px</option>
      <option value="430" selected>430 px</option>
      <option value="677">677 px</option>
    </select>
    <button class="button" id="copy" type="button">一键复制到微信公众号</button>
    <button class="button secondary" id="openWechatOA" type="button">打开微信公众号后台</button>
  </div>
</div></header>
<div id="status" class="status" role="status" aria-live="polite">请选择文章版本。</div>
<div class="hint"><b>复制流程：</b>选择版本 → 点击「一键复制到微信公众号」→ 直接粘贴到微信公众号图文编辑区（正文区域，无需切换源码模式）。<br><b>诚实边界：</b>本页已完成本地离线内联、清洗与 375/430/677 宽度预览；未在真实 mp.weixin.qq.com 后台草稿执行粘贴/保存重开/手机预览（需用户授权真机测试）。<br><b>图片：</b>本地图片不会被盲目转成大 Base64；请导出素材包上传素材库，再用下方 URL 映射替换后复制。</div>
<main class="layout">
  <section class="preview-col"><div class="preview-shell" id="previewShell"><iframe id="preview" title="公众号文章预览" sandbox="allow-same-origin" referrerpolicy="no-referrer"></iframe></div></section>
  <aside class="side-col">
    <div class="card"><h3>样式兼容差异清单</h3><div id="compatList" class="small">—</div><ul id="warnList" class="warn-list"></ul></div>
    <div class="card"><h3>图片清单与素材包</h3><div id="imgList" class="small">—</div><div id="assetPack" class="small" style="margin-top:8px"></div></div>
    <div class="card"><h3>上传后 URL 映射替换</h3>
      <div class="small">填入 JSON 映射（键：原 src / 文件名 / 相对路径；值：上传后的 https URL），点「应用映射」即时替换并刷新预览与复制内容。</div>
      <textarea id="mapInput" class="mapbox" placeholder='{"hero.png":"https://mmbiz.qpic.cn/..."}'></textarea>
      <div style="margin-top:8px"><button class="button secondary" id="applyMap" type="button">应用 URL 映射</button> <span id="mapStatus" class="small">—</span></div>
    </div>
  </aside>
</main>
<script>
'use strict';
const docs = $docs_json;
const editorUrl = $editor_url;
const select = document.getElementById('pick');
const frame = document.getElementById('preview');
const status = document.getElementById('status');
const copyButton = document.getElementById('copy');
const widthPick = document.getElementById('widthPick');
const previewShell = document.getElementById('previewShell');

docs.forEach((doc, index) => {
  const option = document.createElement('option');
  option.value = String(index);
  option.textContent = doc.title;
  select.appendChild(option);
});

function escapeAttribute(value) {
  return String(value).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
}
function safeUrlAttribute(name, rawValue) {
  if (/[\u0000-\u001f\u007f]/.test(rawValue) || name === 'action' ||
      name === 'formaction' || name === 'ping') return false;
  const value = rawValue.trim();
  if (!value) return true;
  if (value.includes('\\')) return false;
  const scheme = /^([a-z][a-z0-9+.-]*):/i.exec(value);
  if (!scheme) return true; // 相对路径、片段与协议相对URL
  const protocol = scheme[1].toLowerCase();
  if (name === 'href' && ['http', 'https', 'mailto', 'tel'].includes(protocol)) return true;
  if ((name === 'src' || name === 'xlink:href') && ['http', 'https'].includes(protocol)) return true;
  // 富文本会离开 sandbox；只允许惰性的栅格 data:image，禁止 data:text/html/SVG。
  if (name === 'src' && protocol === 'data' &&
      /^data:image\/(?:png|jpe?g|gif|webp|avif|bmp);base64,/i.test(value)) return true;
  return false;
}
function safeStyleAttribute(rawValue) {
  const value = String(rawValue);
  // Reject CSS escapes/comments and active/resource-loading constructs before
  // any style is copied; these can disguise tokens from a textual URL check.
  if (/[\\@]/.test(value) || /\/\*|\*\//.test(value) ||
      /url\s*\(|expression\s*\(|\bprogid\s*:/i.test(value) ||
      /\b(?:-webkit-)?(?:image-set|image|cross-fade|element|paint)\s*\(/i.test(value) ||
       /(?:^|;)\s*(?:behavior|-moz-binding)\s*:/i.test(value) ||
      /(?:^|;)\s*position\s*:\s*fixed\b/i.test(value)) return false;
  return true;
}
function sanitizeMarkup(markup) {
  const parsed = new DOMParser().parseFromString(String(markup), 'text/html');
  // Remove across the parsed document: HTMLParser may relocate these nodes to head.
  parsed.querySelectorAll('script,iframe,object,embed,applet,form,style,link,base,meta,template,video,audio,source,track')
    .forEach((node) => node.remove());
  parsed.querySelectorAll('*').forEach((node) => {
    // Clipboard HTML leaves the sandbox; remove every non-HTML namespace so SVG
    // SMIL href animation and MathML cannot revive a javascript: URL on paste.
    if (node.namespaceURI !== 'http://www.w3.org/1999/xhtml') {
      node.remove();
      return;
    }
    Array.from(node.attributes).forEach((attr) => {
      const name = attr.name.toLowerCase();
      const urlAttribute = ['href', 'src', 'srcset', 'xlink:href', 'action', 'formaction', 'ping'].includes(name);
      if (name.startsWith('on') || name === 'srcdoc' ||
          (name === 'style' && !safeStyleAttribute(attr.value)) ||
          (urlAttribute && (name === 'srcset' || !safeUrlAttribute(name, attr.value)))) {
        node.removeAttribute(attr.name);
      }
    });
  });
  return parsed.body.innerHTML;
}
function finalMarkup(doc) {
  if (doc.__final == null) doc.__final = sanitizeMarkup(doc.html);
  return doc.__final;
}
function previewDocument(doc) {
  const base = doc.base ? '<base href="' + escapeAttribute(doc.base) + '">' : '';
  return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1">' + base +
    '<style>html,body{margin:0;background:#fff}body{overflow-x:hidden}</style>' +
    '</head><body>' + finalMarkup(doc) + '</body></html>';
}
function escHtml(value) {
  return String(value == null ? '' : value).replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function renderCompat(doc) {
  const box = document.getElementById('compatList');
  const warn = document.getElementById('warnList');
  const items = (doc.compat && doc.compat.items) || [];
  if (!items.length) {
    box.innerHTML = '<span class="badge ok">无降级项</span><div class="small">未检测到 backdrop-filter / gradient / custom-font / box-shadow / position:absolute / flex-grid。</div>';
  } else {
    const counts = (doc.compat && doc.compat.counts) || {};
    const chips = Object.keys(counts).map((k) => '<span class="badge ' + (['lost'].includes(k) ? 'lost' : 'degraded') + '">' + escHtml(k) + ' × ' + counts[k] + '</span>').join('');
    box.innerHTML = chips + items.map((it) =>
      '<div class="compat-item"><span class="badge ' + escHtml(it.status) + '">' + escHtml(it.status) + '</span>' +
      '<b>' + escHtml(it.kind) + '</b> <span class="detail">' + escHtml(it.detail) + '</span>' +
      '<div class="action">' + escHtml(it.action || '') + '</div></div>').join('');
  }
  const ws = doc.warnings || [];
  warn.innerHTML = ws.map((w) => '<li>' + escHtml(w) + '</li>').join('');
}
function renderImages(doc) {
  const box = document.getElementById('imgList');
  const imgs = doc.images || [];
  if (!imgs.length) { box.innerHTML = '<span class="small">本文没有图片。</span>'; }
  else {
    box.innerHTML = imgs.map((img) => {
      const badgeClass = img.status === 'needs_upload' || img.status === 'missing_local' ? 'warn' :
        (img.status === 'url_mapped' || img.status === 'remote_url' ? 'ok' : '');
      const thumb = img.thumb ? '<img class="img-thumb" src="' + escHtml(img.thumb) + '" alt="">' : '<div class="img-thumb"></div>';
      return '<div class="img-item">' + thumb + '<div class="img-meta"><b>' + escHtml(img.name || 'image') + '</b> ' +
        '<span class="badge">' + escHtml(img.source) + '</span><span class="badge ' + badgeClass + '">' + escHtml(img.status) + '</span>' +
        '<div>src: ' + escHtml(img.src) + (img.replacement ? ' → ' + escHtml(img.replacement) : '') + '</div>' +
        (img.warning ? '<div style="color:#92400e">' + escHtml(img.warning) + '</div>' : '') + '</div></div>';
    }).join('');
  }
  const pack = document.getElementById('assetPack');
  if (doc.assets_zip) {
    pack.innerHTML = '<a class="dl" href="' + escapeAttribute(doc.assets_zip) + '" download>下载素材包（' + escHtml(doc.assets_zip) + '）</a> · 上传到公众号素材库后填写 URL 映射';
  } else {
    pack.innerHTML = '<span class="small">无本地图片素材包。</span>';
  }
}
function applyWidth() {
  const w = Number(widthPick.value) || 430;
  const style = getComputedStyle(previewShell);
  previewShell.style.maxWidth = (w + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight)) + 'px';
}
function show() {
  const doc = docs[Number(select.value) || 0];
  if (!doc) return;
  applyWidth();
  frame.srcdoc = previewDocument(doc);
  renderCompat(doc);
  renderImages(doc);
  status.textContent = '预览中：' + doc.title + '（' + Number(widthPick.value) + 'px）';
}
function plainText(markup) {
  const parsed = new DOMParser().parseFromString(markup, 'text/html');
  return parsed.body.innerText || parsed.body.textContent || '';
}
function fallbackCopy(markup) {
  const box = document.createElement('div');
  box.contentEditable = 'true';
  box.setAttribute('aria-hidden', 'true');
  box.style.cssText = 'position:fixed;left:-10000px;top:0;width:677px;max-height:1px;overflow:hidden;';
  box.innerHTML = markup;
  document.body.appendChild(box);
  const range = document.createRange();
  range.selectNodeContents(box);
  const selection = window.getSelection();
  const previous = [];
  if (selection) {
    for (let i = 0; i < selection.rangeCount; i += 1) previous.push(selection.getRangeAt(i).cloneRange());
    selection.removeAllRanges();
    selection.addRange(range);
  }
  let copied = false;
  try { copied = document.execCommand('copy'); } finally {
    if (selection) {
      selection.removeAllRanges();
      previous.forEach((saved) => selection.addRange(saved));
    }
    box.remove();
  }
  if (!copied) throw new Error('浏览器拒绝剪贴板访问；请刷新页面或在浏览器中打开本地文件。');
}
function copyPayload(doc) {
  const safeHtml = finalMarkup(doc);
  return { safeHtml: safeHtml, text: plainText(safeHtml) };
}
async function copyCurrent() {
  const doc = docs[Number(select.value) || 0];
  if (!doc) return;
  const payload = copyPayload(doc);
  const safeHtml = payload.safeHtml;
  const text = payload.text;
  try {
    if (!navigator.clipboard || !window.ClipboardItem || !window.isSecureContext) {
      throw new Error('Rich Clipboard API unavailable');
    }
    await navigator.clipboard.write([new ClipboardItem({
      'text/html': new Blob([safeHtml], {type: 'text/html'}),
      'text/plain': new Blob([text], {type: 'text/plain'})
    })]);
    status.textContent = '已复制富文本与纯文本（与预览同一 HTML）：' + doc.title + '。现在可直接粘贴到微信公众号编辑区。';
  } catch (_) {
    try {
      fallbackCopy(safeHtml);
      status.textContent = '已用兼容方式复制（与预览同一 HTML）：' + doc.title + '。现在可直接粘贴到微信公众号编辑区。';
    } catch (error) {
      status.textContent = '复制失败：' + String(error && error.message || error);
    }
  }
}
function applyMappingToHtml(markup, map) {
  const parsed = new DOMParser().parseFromString(String(markup), 'text/html');
  parsed.querySelectorAll('img').forEach((img) => {
    const orig = img.getAttribute('data-gzh-src') || img.getAttribute('src') || '';
    const name = orig.split('/').pop().split('?')[0];
    const cur = img.getAttribute('src') || '';
    const url = map[orig] || map[cur] || map[name];
    if (url) img.setAttribute('src', url);
  });
  return parsed.body.innerHTML;
}
function applyMapFromUi() {
  const doc = docs[Number(select.value) || 0];
  if (!doc) return;
  let map;
  try { map = JSON.parse(document.getElementById('mapInput').value || '{}'); }
  catch (e) { document.getElementById('mapStatus').textContent = 'JSON 解析失败：' + e.message; return; }
  if (!map || typeof map !== 'object' || Array.isArray(map)) { document.getElementById('mapStatus').textContent = '映射必须是 JSON 对象'; return; }
  doc.html = applyMappingToHtml(doc.html, map);
  doc.__final = null;
  (doc.images || []).forEach((img) => {
    const name = String(img.src || '').split('/').pop().split('?')[0];
    const url = map[img.src] || map[img.replacement || ''] || map[name];
    if (url) { img.status = 'url_mapped'; img.replacement = url; }
  });
  show();
  document.getElementById('mapStatus').textContent = '已应用 ' + Object.keys(map).length + ' 条映射并刷新预览/复制 HTML';
}
select.addEventListener('change', show);
widthPick.addEventListener('change', show);
copyButton.addEventListener('click', copyCurrent);
document.getElementById('applyMap').addEventListener('click', applyMapFromUi);
document.getElementById('openWechatOA').addEventListener('click', () => window.open(editorUrl, '_blank', 'noopener,noreferrer'));
window.__gzh = { docs: docs, finalMarkup: finalMarkup, previewDocument: previewDocument, copyPayload: copyPayload, applyMappingToHtml: applyMappingToHtml };
show();
</script></body></html>
''')

# (Part F) page rendering, assets pack, CLI

def _script_json(value: object) -> str:
    """Serialize data safely into an inline script element."""
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            .replace("&", "\\u0026")
            .replace("<", "\\u003c")
            .replace(">", "\\u003e")
            .replace("\u2028", "\\u2028")
            .replace("\u2029", "\\u2029"))


def render_page(documents: list[dict], page_title: str = "公众号文章预览与复制") -> str:
    if not documents:
        raise ValueError("至少需要一篇 HTML 文章")
    if len(documents) > MAX_DOCS:
        raise ValueError(f"最多支持 {MAX_DOCS} 个文章版本")
    clean_docs: list[dict] = []
    for item in documents:
        title = str(item.get("title", "")).strip()
        markup = item.get("html", "")
        if not title or not isinstance(markup, str) or not markup.strip():
            raise ValueError("每个版本都需要非空 title 和 html")
        clean_docs.append({
            "title": title, "html": markup, "raw": item.get("raw", markup),
            "base": str(item.get("base", "")),
            "compat": item.get("compat") or {"items": [], "counts": {}},
            "images": item.get("images") or [],
            "warnings": item.get("warnings") or [],
            "assets_zip": str(item.get("assets_zip", "")),
        })
    return PAGE_TEMPLATE.substitute(
        page_title=html_mod.escape(page_title, quote=False),
        docs_json=_script_json(clean_docs),
        editor_url=json.dumps(EDITOR_URL))


def write_preview_copy_page(documents: list[dict], output_path: str | Path,
                            page_title: str = "公众号文章预览与复制",
                            image_map: dict | None = None) -> dict:
    """转换 + 二次清洗 + 生成独立预览/复制页与素材包。"""
    if not documents:
        raise ValueError("至少需要一篇 HTML 文章")
    if len(documents) > MAX_DOCS:
        raise ValueError(f"最多支持 {MAX_DOCS} 个文章版本")
    output = Path(os.path.abspath(os.fspath(Path(output_path).expanduser())))
    output.parent.mkdir(parents=True, exist_ok=True)
    processed: list[dict] = []
    total = 0
    for item in documents:
        title = str(item.get("title", "")).strip()
        markup = item.get("html", "")
        base = str(item.get("base", ""))
        if not title or not isinstance(markup, str) or not markup.strip():
            raise ValueError("每个版本都需要非空 title 和 html")
        total += len(markup.encode("utf-8"))
        if total > MAX_TOTAL_BYTES:
            raise ValueError(f"文章总大小超过 {MAX_TOTAL_BYTES // (1024 * 1024)} MiB 限制")
        conv = convert_document(markup, base, title, image_map)
        final_html = conv["html"]
        if image_map:
            final_html = apply_mapping_to_final_html(final_html, image_map)
        processed.append({
            "title": title, "html": final_html, "raw": markup, "base": base,
            "compat": conv["compat"], "images": conv["images"], "warnings": conv["warnings"],
            "assets_zip": "",
        })
    assets_zip = ""
    if any(img.get("source") == "local" for doc in processed for img in doc.get("images", [])):
        assets_zip, _manifest = write_assets_pack(output, [(d["title"], d["images"]) for d in processed])
        if assets_zip:
            for d in processed:
                d["assets_zip"] = assets_zip
    page = render_page(processed, page_title)
    fd, temp_name = tempfile.mkstemp(prefix=".artboard-preview-", suffix=".tmp",
                                     dir=str(output.parent))
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            fd = -1
            stream.write(page)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, output)
    finally:
        if fd >= 0:
            os.close(fd)
        try:
            temp.unlink()
        except FileNotFoundError:
            pass
    agg_compat: dict = {}
    warnings: list[str] = []
    images_all: list[dict] = []
    for d in processed:
        for it in d["compat"]["items"]:
            agg_compat[it["kind"]] = agg_compat.get(it["kind"], 0) + 1
        for w in d["warnings"]:
            if w not in warnings:
                warnings.append(w)
        images_all.extend(d["images"])
    final_hash = hashlib.sha256("\n".join(d["html"] for d in processed).encode("utf-8")).hexdigest()
    return {"ok": True, "output": str(output), "documents": len(processed),
            "bytes": output.stat().st_size,
            "compat": {"schema": "gzh_compat_diff_v1", "counts": agg_compat,
                       "documents": [d["compat"] for d in processed]},
            "compat_counts": agg_compat,
            "images": images_all,
            "image_counts": {s: sum(1 for i in images_all if i["status"] == s)
                             for s in sorted({i["status"] for i in images_all})},
            "assets_zip": assets_zip,
            "warnings": warnings,
            "final_html_sha256": final_hash}


def _read_doc_spec(spec: str) -> dict[str, str]:
    if "=" not in spec:
        raise ValueError(f"--doc 格式为 标题=HTML路径：{spec}")
    title, raw_path = spec.split("=", 1)
    path = Path(raw_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"文章 HTML 不存在：{path}")
    markup = path.read_text(encoding="utf-8")
    return {"title": title.strip() or path.stem, "html": markup,
            "base": path.parent.as_uri() + "/"}


def main() -> int:
    parser = argparse.ArgumentParser(description="生成公众号正文预览与富文本复制页（离线内联 + 兼容差异清单）")
    parser.add_argument("html", nargs="?", help="单篇文章 HTML 片段")
    parser.add_argument("--doc", action="append", default=[], metavar="标题=路径",
                        help="添加一个文章/品牌版本；可重复，用于切换预览")
    parser.add_argument("--label", default="", help="单篇文章的下拉名称(默认文件名)")
    parser.add_argument("--out", type=Path, default=None, help="输出独立预览复制页")
    parser.add_argument("--page-title", default="公众号文章预览与复制", help="页面标题")
    parser.add_argument("--image-map", type=Path, default=None,
                        help="上传后的 URL 映射 JSON（键=原 src/文件名/相对路径，值=https URL）")
    args = parser.parse_args()
    try:
        image_map = None
        if args.image_map:
            image_map = json.loads(args.image_map.read_text(encoding="utf-8-sig"))
            if not isinstance(image_map, dict):
                raise ValueError("--image-map 必须是 JSON 对象")
        documents = [_read_doc_spec(spec) for spec in args.doc]
        if args.html:
            path = Path(args.html).expanduser().resolve()
            if not path.is_file():
                raise FileNotFoundError(f"文章 HTML 不存在：{path}")
            documents.insert(0, {"title": args.label or path.stem,
                                 "html": path.read_text(encoding="utf-8"),
                                 "base": path.parent.as_uri() + "/"})
        if not documents:
            raise ValueError("提供 <html> 或至少一个 --doc 标题=路径")
        output = args.out
        if output is None:
            if not args.html:
                raise ValueError("多篇文章时必须指定 --out")
            output = Path(args.html).expanduser().with_suffix(".preview-copy.html")
        result = write_preview_copy_page(documents, output, args.page_title, image_map=image_map)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
