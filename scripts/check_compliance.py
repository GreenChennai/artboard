"""行业规范机检器:广告法 ADVISORY 风险 · 字库版权 P0 · 平台/印刷/对比度 P0/P1。

定位与铁律
----------
- **ADVISORY(《广告法》与强监管行业宣称)绝不阻断**:只提醒、永不参与退出码,
  不改变 export.py 的 pass/blocking;双重落盘(HTML 注释 + 完工汇报 Markdown)。
- **P0(字库黑名单/物理极小字/对比度 <3:1)严格阻断**:命中即 exit 1,
  `--client-override` 也不可豁免。
- **P1(字号低于物料 caption / 平台字数 / 印刷轻微项 / 正文对比度 3–4.5:1)**:
  默认告警不阻断;`--strict` 下阻断;`--client-override` 或 project.json
  `"client_override": true` 时降级为 `EXEMPT-OVERRIDE`(记录进 exempted_p1)。

唯一真相源
----------
`data/registries/compliance-rules.json` 与
`data/registries/formats-registry.json`。本脚本不写回规则文件。

用法
----
  python scripts/check_compliance.py <html_or_project_dir>
    [--format <preset>] [--strict] [--client-override]
    [--annotate-html] [--write-project-json]
    [--report-md <path>] [--json] [--markdown]

默认 stdout 输出单行 JSON(与 artboard 其他脚本一致);人类可读摘要走 stderr。
退出码:0 = 无阻断(P0;或 --strict 下未豁免 P1),即使存在 ADVISORY 命中;
        1 = 存在阻断项;2 = 用法/规则库错误。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable

ROOT_DIR = Path(__file__).resolve().parents[1]
COMPLIANCE_PATH = ROOT_DIR / "data" / "registries" / "compliance-rules.json"
FORMATS_PATH = ROOT_DIR / "data" / "registries" / "formats-registry.json"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}
SKIP_SCAN_TAGS = {"script", "style", "noscript", "template"}
GENERIC_FONT_FAMILIES = {
    "serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui",
    "ui-serif", "ui-sans-serif", "ui-monospace", "ui-rounded", "emoji",
    "math", "fangsong", "inherit", "initial", "unset", "revert",
    "revert-layer", "-apple-system", "blinkmacsystemfont", "sans", "mono",
}
PLATFORM_ALIASES = {
    "xhs": "xhs",
    "gzh": "gzh",
    "moments": "moments",
    "douyin": "douyin",
    "vertical": "douyin",
    "shipinhao": "shipinhao",
    "channel": "shipinhao",
    "bilibili": "bilibili",
    "bili": "bilibili",
    "youtube": "youtube",
    "yt": "youtube",
    "taobao": "taobao",
    "taobao34": "taobao",
    "tmall": "tmall",
    "jd": "jd",
    "pdd": "pdd",
    "instagram": "instagram",
    "ig": "instagram",
    "splash": "splash",
}
NAMED_COLORS = {
    "white": (255, 255, 255), "black": (0, 0, 0), "red": (255, 0, 0),
    "green": (0, 128, 0), "blue": (0, 0, 255), "yellow": (255, 255, 0),
    "gray": (128, 128, 128), "grey": (128, 128, 128), "orange": (255, 165, 0),
    "purple": (128, 0, 128), "navy": (0, 0, 128), "teal": (0, 128, 128),
    "silver": (192, 192, 192), "maroon": (128, 0, 0), "lime": (0, 255, 0),
    "aqua": (0, 255, 255), "fuchsia": (255, 0, 255), "olive": (128, 128, 0),
    "pink": (255, 192, 203), "brown": (165, 42, 42),
    "beige": (245, 245, 220), "ivory": (255, 255, 240), "gold": (255, 215, 0),
}
FONT_FAMILY_RE = re.compile(r"(?<![-\w])font-family\s*:\s*([^;{}]+)", re.I)
FONT_LOCAL_RE = re.compile(r"local\(\s*([\"']?)([^)\"']+)\1\s*\)", re.I)
CSS_RULE_RE = re.compile(r"([^{}]+)\{([^{}]*)\}")


class RegistryError(ValueError):
    """规则库非法时抛出(CLI 应退出 2)。"""


# ------------------------------------------------------------------ 基础工具

def clip(s: str, n: int = 200) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s[: n - 3] + "…" if len(s) > n else s


def read_text(path: str | os.PathLike) -> str:
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def write_text(path: str | os.PathLike, text: str) -> None:
    p = Path(path)
    if p.parent and not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def normalize_font_name(name: str) -> str:
    s = unicodedata.normalize("NFKC", str(name or "")).strip().strip("'\"").lower()
    return re.sub(r"[\s\-_]+", "", s)


def blank_preserve_lines(text: str, pattern: re.Pattern) -> str:
    """把匹配区间替换为等量换行/空格,保留原始行号。"""
    def repl(m: re.Match) -> str:
        return "".join(ch if ch == "\n" else " " for ch in m.group(0))
    return pattern.sub(repl, text)


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, max(0, pos)) + 1


def load_registries() -> tuple[dict, dict]:
    try:
        rules = json.loads(read_text(COMPLIANCE_PATH))
        formats = json.loads(read_text(FORMATS_PATH))
    except Exception as exc:  # noqa: BLE001
        raise RegistryError(f"无法读取规则库:{exc}") from exc
    if not isinstance(rules, dict) or not isinstance(formats, dict):
        raise RegistryError("规则库根节点必须为 JSON 对象")
    ad_rules = rules.get("ad_law_rules")
    if not isinstance(ad_rules, list) or not ad_rules:
        raise RegistryError("compliance-rules.json 缺少 ad_law_rules")
    for rule in ad_rules:
        if not isinstance(rule, dict):
            raise RegistryError("ad_law_rules 条目必须为对象")
        for key in ("id", "pattern", "category", "basis", "single_fix"):
            if not isinstance(rule.get(key), str) or not rule[key].strip():
                raise RegistryError(f"规则 {rule.get('id', '?')} 缺少 {key}")
        fix = rule["single_fix"]
        if any(tok in fix for tok in ("|", "/", "或", "任选")):
            raise RegistryError(f"规则 {rule['id']} 的 single_fix 不是唯一修改方案:{fix!r}")
        try:
            re.compile(rule["pattern"], re.I | re.U)
        except re.error as exc:
            raise RegistryError(f"规则 {rule['id']} 正则非法:{exc}") from exc
    if not isinstance(formats.get("formats"), dict):
        raise RegistryError("formats-registry.json 缺少 formats")
    return rules, formats


# ------------------------------------------------------------------ HTML DOM

class Node:
    __slots__ = ("tag", "attrs", "line", "col", "children", "parent", "path",
                 "text_parts", "open_text", "child_count")

    def __init__(self, tag: str, attrs: dict[str, str], line: int, col: int,
                 parent: "Node | None", path: str):
        self.tag = tag
        self.attrs = attrs
        self.line = line
        self.col = col
        self.children: list[Node] = []
        self.parent = parent
        self.path = path
        self.text_parts: list[str] = []
        self.open_text = f"<{tag}>"
        self.child_count = 0

    def direct_text(self) -> str:
        return "".join(self.text_parts)


class _DOMBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, 1, 1, None, "")
        self.stack: list[Node] = [self.root]

    def _make_node(self, tag: str, attrs: list[tuple[str, str | None]]) -> Node:
        tag = tag.lower()
        line, col = self.getpos()
        ad: dict[str, str] = {}
        for k, v in attrs:
            if not k:
                continue
            k = k.lower()
            if k not in ad:
                ad[k] = "" if v is None else v
        parent = self.stack[-1]
        parent.child_count += 1
        path = f"{parent.path}/{tag}[{parent.child_count}]"
        node = Node(tag, ad, line, col, parent, path)
        node.open_text = self.get_starttag_text() or f"<{tag}>"
        parent.children.append(node)
        return node

    def handle_starttag(self, tag, attrs):
        node = self._make_node(tag, attrs)
        if tag.lower() not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self._make_node(tag, attrs)

    def handle_endtag(self, tag):
        tag = tag.lower()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if data:
            self.stack[-1].text_parts.append(data)

    def handle_comment(self, data):
        # HTML 注释(含 compliance-advisory 自身)不参与正文扫描
        return


def build_dom(raw: str) -> Node:
    parser = _DOMBuilder()
    try:
        parser.feed(raw)
        parser.close()
    except Exception:  # noqa: BLE001 —— 容错:坏 HTML 也要尽量扫出已有内容
        pass
    return parser.root


def walk(node: Node) -> Iterable[Node]:
    yield node
    for child in node.children:
        yield from walk(child)


def in_skipped_subtree(node: Node) -> bool:
    cur: Node | None = node
    while cur is not None and cur.tag != "#root":
        if cur.tag in SKIP_SCAN_TAGS:
            return True
        cur = cur.parent
    return False


def node_has_cjk(node: Node) -> bool:
    """节点自身或后代(排除 script/style)是否含中文。"""
    cjk = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
    for n in walk(node):
        if n.tag in SKIP_SCAN_TAGS:
            continue
        if cjk.search(n.direct_text()):
            return True
    return False


def scan_text_segments(dom: Node) -> Iterable[tuple[Node, str, str]]:
    """产出 (node, text, kind),kind ∈ text/attr。

    覆盖:可见正文(含标题、内联 SVG <text>)、alt/title/aria-label/placeholder、
    meta description / og:title / og:description。忽略 script/style/注释。
    """
    for node in walk(dom):
        if node.tag != "#root" and in_skipped_subtree(node):
            continue
        if node.tag in SKIP_SCAN_TAGS:
            continue
        # 直接的可见文本
        if node.tag != "#root":
            txt = node.direct_text()
            if txt.strip():
                yield node, txt, "text"
        for attr in ("alt", "title", "aria-label", "placeholder"):
            val = node.attrs.get(attr)
            if val and val.strip():
                yield node, val, f"attr:{attr}"
        if node.tag == "meta":
            name = (node.attrs.get("name") or "").lower()
            prop = (node.attrs.get("property") or "").lower()
            if name in ("description", "keywords") or prop in ("og:title", "og:description"):
                content = node.attrs.get("content") or ""
                if content.strip():
                    yield node, content, "attr:meta"


def collect_all_text(dom: Node, include_head: bool = True) -> str:
    parts: list[str] = []
    for node in walk(dom):
        if node.tag in SKIP_SCAN_TAGS:
            continue
        if node.tag in ("head", "meta", "link", "base"):
            if not include_head or node.tag != "head":
                if node.tag == "meta" and include_head:
                    content = node.attrs.get("content") or ""
                    if content:
                        parts.append(content)
                continue
        if in_skipped_subtree(node):
            continue
        txt = node.direct_text()
        if txt:
            parts.append(txt)
        for attr in ("alt", "title", "aria-label"):
            val = node.attrs.get(attr)
            if val:
                parts.append(val)
    return "".join(parts)


def collect_visible_text_for_count(dom: Node) -> str:
    """平台文案字数口径:可见正文(不含 head/meta/style/script/属性)。"""
    body = None
    for node in walk(dom):
        if node.tag == "body":
            body = node
            break
    scope = body if body is not None else dom
    parts: list[str] = []
    for node in walk(scope):
        if node.tag in SKIP_SCAN_TAGS:
            continue
        if body is None and node.tag in ("head", "meta", "title", "link"):
            continue
        if in_skipped_subtree(node):
            continue
        txt = node.direct_text()
        if txt:
            parts.append(txt)
    return "".join(parts)


# ------------------------------------------------------------------ 目标与工程解析

def find_project_json(search_dirs: Iterable[Path]) -> Path | None:
    seen: set[str] = set()
    for d in search_dirs:
        cand = Path(d) / "project.json"
        key = os.path.abspath(str(cand))
        if key in seen:
            continue
        seen.add(key)
        if cand.is_file():
            return cand
    return None


def load_project_json(path: Path | None) -> dict:
    if not path or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def resolve_target(target: str | os.PathLike) -> dict:
    """解析输入(项目目录/src 目录/单 HTML),返回文件清单与 project.json 搜索路径。"""
    p = Path(os.path.abspath(str(target)))
    result: dict[str, Any] = {
        "kind": "missing", "input": p, "html_files": [], "root": p.parent,
        "base_dir": p.parent, "project_search": [],
    }
    if p.is_file():
        if p.suffix.lower() not in (".html", ".htm"):
            return result
        result.update({
            "kind": "file", "html_files": [p], "root": p.parent,
            "base_dir": p.parent,
            "project_search": [p.parent, p.parent.parent],
        })
        return result
    if not p.is_dir():
        return result
    # 项目目录常见结构:<proj>/src/index.html;也接受直接传 src 目录
    src_dir = p / "src"
    if src_dir.is_dir():
        html_in_src = sorted(x for x in src_dir.iterdir()
                             if x.is_file() and x.suffix.lower() in (".html", ".htm"))
        if html_in_src:
            index = src_dir / "index.html"
            files = ([index] if index in html_in_src else []) + [x for x in html_in_src if x != index]
            result.update({
                "kind": "dir", "html_files": files, "root": p,
                "base_dir": src_dir,
                "project_search": [p, src_dir, p.parent],
            })
            return result
    html_here = sorted(x for x in p.iterdir()
                       if x.is_file() and x.suffix.lower() in (".html", ".htm"))
    if html_here:
        index = p / "index.html"
        files = ([index] if index in html_here else []) + [x for x in html_here if x != index]
        result.update({
            "kind": "dir", "html_files": files, "root": p, "base_dir": p,
            "project_search": [p, p.parent],
        })
    return result


def display_path(path: Path, base: Path) -> str:
    try:
        return os.path.relpath(str(path), str(base)).replace("\\", "/")
    except Exception:  # noqa: BLE001
        return path.name


# ------------------------------------------------------------------ 广告法扫描

def _is_negated(text: str, start: int, end: int, neg_terms: list[str]) -> bool:
    """否定词窗口:命中词前 12 字与后 6 字(截断到句读边界)出现否定词即视为免责声明。"""
    if not neg_terms:
        return False
    prefix = text[max(0, start - 12):start]
    prefix = re.split(r"[。！？!?；;\n]", prefix)[-1]
    suffix = text[end:min(len(text), end + 6)]
    suffix = re.split(r"[。！？!?；;\n]", suffix)[0]
    for term in neg_terms:
        if term and (term in prefix or term in suffix):
            return True
    return False


def _find_text_node_line(dom: Node, keyword: str) -> tuple[int, str]:
    for node, text, _kind in scan_text_segments(dom):
        if keyword in text:
            return node.line, clip((node.open_text or "") + text, 160)
    return 1, ""


def scan_ad_law(dom: Node, file_label: str, rules: list[dict]) -> tuple[list[dict], list[dict]]:
    """扫描 75 条广告法规则,返回 (advisories, false_positives)。"""
    compiled = [(r, re.compile(r["pattern"], re.I | re.U)) for r in rules]
    advisories: list[dict] = []
    false_positives: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    seen_fp: set[tuple[str, str, str]] = set()
    for node, text, kind in scan_text_segments(dom):
        if not text or not text.strip():
            continue
        candidates: list[tuple[dict, re.Match, tuple[int, int]]] = []
        for rule, rx in compiled:
            for m in rx.finditer(text):
                if m.end() <= m.start():
                    continue
                hit = re.sub(r"\s+", " ", m.group(0)).strip()
                if not hit:
                    continue
                if _is_negated(text, m.start(), m.end(), rule.get("negation_context_window") or []):
                    key = (rule["id"], re.sub(r"\s+", "", hit), node.path)
                    if key not in seen_fp:
                        seen_fp.add(key)
                        false_positives.append({
                            "id": rule["id"],
                            "severity": "ADVISORY",
                            "category": rule["category"],
                            "hit": hit,
                            "line": node.line,
                            "file": file_label,
                            "basis": rule["basis"],
                            "single_fix": rule["single_fix"],
                            "status": "false-positive",
                        })
                    continue
                candidates.append((rule, m, (m.start(), m.end())))
        # 同一文本节点内重叠匹配(如「全网销量第一」同时命中「第一」)只保留最长最具体那条
        candidates.sort(key=lambda item: (
            -(item[2][1] - item[2][0]), item[0]["id"]))
        accepted: list[tuple[dict, re.Match, tuple[int, int]]] = []
        for cand in candidates:
            span = cand[2]
            if any(not (span[1] <= a[2][0] or span[0] >= a[2][1]) for a in accepted):
                continue
            accepted.append(cand)
        accepted.sort(key=lambda item: item[2][0])
        for rule, m, _span in accepted:
            hit = re.sub(r"\s+", " ", m.group(0)).strip()
            key = (rule["id"], re.sub(r"\s+", "", hit), node.path)
            if key in seen:
                continue
            seen.add(key)
            snippet = clip((node.open_text or f"<{node.tag}>") +
                           ((" " + text) if kind == "text" else f" [{kind}]"), 160)
            advisories.append({
                "id": rule["id"],
                "severity": "ADVISORY",
                "category": rule["category"],
                "hit": hit,
                "line": node.line,
                "file": file_label,
                "node_path": node.path,
                "tag_snippet": snippet,
                "basis": rule["basis"],
                "single_fix": rule["single_fix"],
                "status": "pending",
            })
    return advisories, false_positives


def scan_mandatory_disclaimers(dom: Node, file_label: str, rules_registry: dict) -> list[dict]:
    """强监管行业触发词存在但缺少强制免责角标 → ADVISORY-HIGH(仍不阻断)。"""
    disclaimers = rules_registry.get("mandatory_disclaimers") or {}
    full_text = collect_all_text(dom, include_head=True)
    compact_text = re.sub(r"\s+", "", full_text)
    out: list[dict] = []
    for key, cfg in disclaimers.items():
        if not isinstance(cfg, dict):
            continue
        triggers = cfg.get("trigger_keywords") or []
        hit_kw = next((kw for kw in triggers if kw and (
            kw in full_text or kw.lower() in full_text.lower())), None)
        if not hit_kw:
            continue
        required_texts = [str(t) for t in (cfg.get("required_text") or []) if str(t).strip()]
        pattern = cfg.get("approval_number_pattern")
        present = False
        if pattern:
            try:
                present = bool(re.search(str(pattern), full_text))
            except re.error:
                present = False
        if not present:
            for req in required_texts:
                if re.sub(r"\s+", "", req) in compact_text:
                    present = True
                    break
        if present:
            continue
        single_fix = required_texts[0] if required_texts else str(cfg.get("required_mark") or "").strip()
        if not single_fix:
            continue
        line, snippet = _find_text_node_line(dom, hit_kw)
        out.append({
            "id": f"ADV-DISC-{key.upper()}",
            "severity": "ADVISORY-HIGH",
            "kind": "mandatory-disclaimer",
            "category": "强制免责角标",
            "industry": cfg.get("name_zh", key),
            "hit": hit_kw,
            "line": line,
            "file": file_label,
            "tag_snippet": snippet,
            "basis": cfg.get("basis", ""),
            "single_fix": single_fix,
            "single_fix_note": ("唯一补齐文案(首屏/显著位置清晰可读;"
                                f"位置要求:{cfg.get('placement', '')})"),
            "required_mark": cfg.get("required_mark", ""),
            "status": "pending",
        })
    return out


# ------------------------------------------------------------------ 字体版权

def _split_font_families(value: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    for ch in value:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            buf.append(ch)
        elif ch in (",", "，"):
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    out: list[str] = []
    for part in parts:
        p = re.sub(r"\s*!important\s*$", "", part.strip(), flags=re.I).strip()
        p = p.strip("'\"").strip()
        if not p:
            continue
        if p.lower().startswith("var(") or p.lower() in GENERIC_FONT_FAMILIES:
            continue
        out.append(p)
    return out


def _collect_font_decls_from_css(css: str, base_line: int, source: str) -> list[dict]:
    decls: list[dict] = []
    for m in FONT_FAMILY_RE.finditer(css):
        line = base_line + css.count("\n", 0, m.start())
        for family in _split_font_families(m.group(1)):
            decls.append({
                "family": family,
                "line": line,
                "source": source,
                "snippet": clip(m.group(0), 160),
            })
    for m in FONT_LOCAL_RE.finditer(css):
        fam = m.group(2).strip().strip("'\"")
        if fam and fam.lower() not in GENERIC_FONT_FAMILIES:
            decls.append({
                "family": fam,
                "line": base_line + css.count("\n", 0, m.start()),
                "source": source + " (local)",
                "snippet": clip(m.group(0), 160),
            })
    return decls


def collect_font_declarations(raw_html: str, html_path: Path) -> list[dict]:
    decls: list[dict] = []
    html_clean = blank_preserve_lines(raw_html, re.compile(r"<!--[\s\S]*?-->"))
    html_no_script = blank_preserve_lines(
        html_clean, re.compile(r"<script\b[\s\S]*?</script>", re.I))
    # <style> 块
    for m in re.finditer(r"<style\b[^>]*>([\s\S]*?)</style>", html_no_script, re.I):
        css_raw = m.group(1)
        css = blank_preserve_lines(css_raw, re.compile(r"/\*[\s\S]*?\*/"))
        base_line = line_of(html_no_script, m.start(1))
        decls.extend(_collect_font_decls_from_css(css, base_line, "style"))
    # 内联 style
    for m in re.finditer(r"\bstyle\s*=\s*([\"'])([\s\S]*?)\1", html_no_script, re.I):
        val = m.group(2)
        base_line = line_of(html_no_script, m.start(2))
        css = blank_preserve_lines(val, re.compile(r"/\*[\s\S]*?\*/"))
        decls.extend(_collect_font_decls_from_css(css, base_line, "inline"))
    # 同目录 .css 文件
    try:
        css_files = sorted(x for x in html_path.parent.iterdir()
                           if x.is_file() and x.suffix.lower() == ".css")
    except OSError:
        css_files = []
    for css_path in css_files:
        try:
            css_raw = read_text(css_path)
        except OSError:
            continue
        css = blank_preserve_lines(css_raw, re.compile(r"/\*[\s\S]*?\*/"))
        for item in _collect_font_decls_from_css(css, 1, css_path.name):
            item["source_file"] = css_path
            decls.append(item)
    return decls


def collect_licensed_fonts(raw_html: str, project_data: dict) -> set[str]:
    names: set[str] = set()

    def add_value(value: Any) -> None:
        if isinstance(value, str):
            for tok in re.split(r"[,;，；|\n]+", value):
                tok = tok.strip().strip("'\"")
                if tok:
                    names.add(normalize_font_name(tok))
        elif isinstance(value, (list, tuple, set)):
            for item in value:
                if isinstance(item, dict):
                    for k in ("family", "font", "name"):
                        if item.get(k):
                            add_value(item[k])
                else:
                    add_value(item)
        elif isinstance(value, dict):
            for k, v in value.items():
                add_value(k)
                if isinstance(v, str):
                    add_value(v)

    for m in re.finditer(
            r"data-licensed-fonts\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", raw_html, re.I):
        add_value(m.group(1) or m.group(2) or "")
    if isinstance(project_data, dict):
        for key in ("licensed_fonts", "licensedFonts", "client_font_license",
                    "clientFontLicense", "licensed_font"):
            if key in project_data:
                add_value(project_data[key])
    names.discard("")
    return names


def _is_licensed(family: str, licensed_norms: set[str]) -> bool:
    if not licensed_norms:
        return False
    nf = normalize_font_name(family)
    if not nf:
        return False
    for l in licensed_norms:
        if nf == l or l in nf:
            return True
    return False


def _whitelist_norms(fonts_registry: dict) -> set[str]:
    out: set[str] = set()
    for item in fonts_registry.get("whitelist") or []:
        if not isinstance(item, dict):
            continue
        for alias in item.get("aliases") or []:
            out.add(normalize_font_name(alias))
        if item.get("dir"):
            out.add(normalize_font_name(item["dir"]))
        if item.get("name_zh"):
            out.add(normalize_font_name(item["name_zh"]))
    out.discard("")
    return out


def scan_fonts(raw_html: str, html_path: Path, file_label: str,
               project_data: dict, rules_registry: dict) -> list[dict]:
    fonts_registry = rules_registry.get("fonts") or {}
    blacklist = fonts_registry.get("blacklist") or []
    whitelist_norms = _whitelist_norms(fonts_registry)
    licensed = collect_licensed_fonts(raw_html, project_data)
    decls = collect_font_declarations(raw_html, html_path)
    findings: list[dict] = []
    seen: set[tuple[str, str, str, int]] = set()
    for decl in decls:
        family = decl["family"]
        if _is_licensed(family, licensed):
            continue
        nfk = unicodedata.normalize("NFKC", family)
        matched = None
        for entry in blacklist:
            pat = entry.get("pattern")
            if not pat:
                continue
            try:
                if re.search(pat, family, re.I | re.U) or (
                        nfk != family and re.search(pat, nfk, re.I | re.U)):
                    matched = entry
                    break
            except re.error:
                continue
        source_file = decl.get("source_file", html_path)
        src_label = (display_path(source_file, html_path.parent)
                     if Path(source_file).resolve() != html_path.resolve()
                     else file_label)
        key = (str(source_file), family, str(matched.get("id") if matched else "WL"), decl["line"])
        if matched:
            if key in seen:
                continue
            seen.add(key)
            substitute = matched.get("open_source_substitute", "思源黑体")
            findings.append({
                "severity": "P0",
                "id": "p0.font-unlicensed",
                "rule_id": matched.get("id", "FONT-BLK"),
                "family": family,
                "file": src_label,
                "line": decl["line"],
                "message": ("字库版权 P0:字体 "
                            f"`{family}` 命中黑名单 {matched.get('id', '')} —— "
                            f"{matched.get('risk', '商用需单独授权')}。"),
                "fix": f"改用规则库一对一开源平替:`{substitute}`,并删除/替换该 font-family 声明。",
                "open_source_substitute": substitute,
                "suggested_font": substitute,
                "risk": matched.get("risk", ""),
                "snippet": decl["snippet"],
            })
            continue
        # 非黑名单但也不在白名单且非通用回退/已授权 → 同样按 P0 处理
        fam_norm = normalize_font_name(family)
        if fam_norm and fam_norm not in whitelist_norms:
            if key in seen:
                continue
            seen.add(key)
            substitute = "思源黑体"
            findings.append({
                "severity": "P0",
                "id": "p0.font-unlicensed",
                "rule_id": "FONT-WHITELIST",
                "family": family,
                "file": src_label,
                "line": decl["line"],
                "message": (f"字库版权 P0:字体 `{family}` 不在 artboard 开源可商用白名单内,"
                            "且未在 data-licensed-fonts / project.json licensed_fonts 中声明授权。"),
                "fix": f"改用开源白名单字体 `{substitute}`,或把已购授权凭证挂到 licensed_fonts。",
                "open_source_substitute": substitute,
                "suggested_font": substitute,
                "risk": "未确认免费商用协议一律视为需授权",
                "snippet": decl["snippet"],
            })
    return findings


# ------------------------------------------------------------------ CSS 规则与颜色

def iter_style_blocks(raw: str) -> list[tuple[str, int]]:
    html_clean = blank_preserve_lines(raw, re.compile(r"<!--[\s\S]*?-->"))
    html_no_script = blank_preserve_lines(
        html_clean, re.compile(r"<script\b[\s\S]*?</script>", re.I))
    out: list[tuple[str, int]] = []
    for m in re.finditer(r"<style\b[^>]*>([\s\S]*?)</style>", html_no_script, re.I):
        css = blank_preserve_lines(m.group(1), re.compile(r"/\*[\s\S]*?\*/"))
        out.append((css, line_of(html_no_script, m.start(1))))
    return out


def parse_rules_from_css(css: str, base_line: int, origin: str) -> list[dict]:
    out: list[dict] = []
    for m in CSS_RULE_RE.finditer(css):
        selector = (m.group(1) or "").strip()
        body = m.group(2) or ""
        if not selector or selector.startswith("@"):
            continue
        line = base_line + css.count("\n", 0, m.start(1))
        # 选择器可能含前导空白/注释;取最后一行有效部分
        selector = re.sub(r"\s+", " ", selector).strip()
        out.append({
            "selector": selector, "body": body, "line": line,
            "origin": origin, "inline_node": None,
        })
    return out


def collect_style_rules(raw: str, dom: Node, html_path: Path) -> list[dict]:
    rules: list[dict] = []
    for css, base_line in iter_style_blocks(raw):
        rules.extend(parse_rules_from_css(css, base_line, "style"))
    for node in walk(dom):
        style = node.attrs.get("style")
        if not style:
            continue
        css = blank_preserve_lines(style, re.compile(r"/\*[\s\S]*?\*/")).strip()
        if not css:
            continue
        # 内联 style 没有花括号,直接构造一条规则;selector 用节点标签/类/ID 描述
        desc = node.tag
        if node.attrs.get("id"):
            desc += f"#{node.attrs['id']}"
        for cls in (node.attrs.get("class") or "").split():
            desc += f".{cls}"
        rules.append({
            "selector": desc, "body": css, "line": node.line,
            "origin": "inline", "inline_node": node,
        })
    try:
        css_files = sorted(x for x in html_path.parent.iterdir()
                           if x.is_file() and x.suffix.lower() == ".css")
    except OSError:
        css_files = []
    for css_path in css_files:
        try:
            css = blank_preserve_lines(read_text(css_path), re.compile(r"/\*[\s\S]*?\*/"))
        except OSError:
            continue
        for item in parse_rules_from_css(css, 1, css_path.name):
            item["source_file"] = css_path
            rules.append(item)
    return rules


def collect_css_tokens(rules: list[dict]) -> dict[str, str]:
    tokens: dict[str, str] = {}
    for rule in rules:
        for name, val in re.findall(r"(--[A-Za-z0-9_-]+)\s*:\s*([^;}]+)", rule["body"]):
            tokens.setdefault(name, val.strip())
    return tokens


def resolve_vars(value: str, tokens: dict[str, str]) -> str:
    val = value
    for _ in range(6):
        m = re.search(r"var\(\s*(--[A-Za-z0-9_-]+)\s*(?:,\s*([^()]*(?:\([^()]*\)[^()]*)*))?\)", val)
        if not m:
            break
        name = m.group(1)
        if name in tokens:
            replacement = tokens[name]
        elif m.group(2) is not None:
            replacement = m.group(2).strip()
        else:
            break
        val = val[:m.start()] + replacement + val[m.end():]
    return val


def parse_css_color(value: str) -> tuple[tuple[int, int, int], float] | None:
    """解析 CSS 颜色为 ((r,g,b), alpha)。解析不了返回 None。"""
    s = (value or "").strip().lower()
    if not s or "var(" in s:
        return None
    if any(tok in s for tok in ("gradient(", "url(", "transparent", "none")):
        return None
    m = re.search(r"#([0-9a-f]{3,8})\b", s)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            r, g, b = (int(c * 2, 16) for c in h[:3])
            a = int(h[3] * 2, 16) / 255 if len(h) == 4 else 1.0
            return (r, g, b), a
        if len(h) in (6, 8):
            r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
            a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
            return (r, g, b), a
        return None
    m = re.search(r"rgba?\(([^)]+)\)", s)
    if m:
        raw = [x.strip() for x in re.split(r"[,/\s]+", m.group(1)) if x.strip()]
        if len(raw) < 3:
            return None
        try:
            rgb = []
            for x in raw[:3]:
                if x.endswith("%"):
                    rgb.append(int(round(float(x[:-1]) * 2.55)))
                else:
                    rgb.append(int(round(float(x))))
            alpha = 1.0
            if len(raw) >= 4:
                a_raw = raw[3]
                alpha = (float(a_raw[:-1]) / 100 if a_raw.endswith("%")
                         else float(a_raw))
            rgb = [max(0, min(255, v)) for v in rgb]
            return (rgb[0], rgb[1], rgb[2]), max(0.0, min(1.0, alpha))
        except ValueError:
            return None
    for name, rgb in NAMED_COLORS.items():
        if re.search(rf"(?<![-\w]){re.escape(name)}(?![-\w])", s):
            return rgb, 1.0
    return None


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    def lin(c: float) -> float:
        v = c / 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast_ratio(fg: tuple[int, int, int], bg: tuple[int, int, int]) -> float:
    l1, l2 = relative_luminance(fg), relative_luminance(bg)
    if l1 < l2:
        l1, l2 = l2, l1
    return (l1 + 0.05) / (l2 + 0.05)


def extract_decl(body: str, name: str) -> str | None:
    """取属性声明值(支持 background/background-color 与 color 区分)。"""
    pats = [rf"(?<![-\w]){re.escape(name)}\s*:\s*([^;!}}]+)"]
    if name == "background":
        pats.insert(0, r"(?<![-\w])background-color\s*:\s*([^;!}]+)")
    for pat in pats:
        m = re.search(pat, body, re.I)
        if m:
            val = m.group(1).strip()
            if val:
                return val
    return None


def parse_font_size_px(value: str, tokens: dict[str, str]) -> float | None:
    val = resolve_vars(value, tokens).strip().strip("'\"")
    val = re.sub(r"!important", "", val, flags=re.I).strip()
    m = re.match(r"([\d.]+)\s*(px|pt|em|rem|%)?", val, re.I)
    if not m:
        return None
    try:
        num = float(m.group(1))
    except ValueError:
        return None
    unit = (m.group(2) or "px").lower()
    if unit == "pt":
        return num * 4.0 / 3.0
    if unit in ("em", "rem"):
        return num * 16.0
    if unit == "%":
        return num / 100.0 * 16.0
    return num


def _compound_matches(node: Node, comp: str) -> bool:
    if node.tag == "#root":
        return False
    tag_m = re.match(r"^([a-zA-Z][\w-]*)?", comp)
    tag = tag_m.group(1).lower() if tag_m and tag_m.group(1) else None
    if tag and node.tag != tag:
        return False
    classes = re.findall(r"\.([A-Za-z0-9_-]+)", comp)
    if classes:
        node_classes = set((node.attrs.get("class") or "").split())
        if any(c not in node_classes for c in classes):
            return False
    ids = re.findall(r"#([A-Za-z0-9_-]+)", comp)
    if ids and node.attrs.get("id") not in ids:
        return False
    if not tag and not classes and not ids and comp.strip() not in ("*", ""):
        return False
    return True


def selector_matches_cjk(dom: Node, selector: str) -> bool:
    for part in selector.split(","):
        part = part.strip()
        if not part or "::" in part:
            continue
        part = re.sub(r":[A-Za-z-]+(?:\([^)]*\))?", "", part).strip()
        if not part or part.startswith("@"):
            continue
        comps = [c for c in re.split(r"\s*[>+~]\s*|\s+", part) if c]
        if not comps:
            continue
        comp = comps[-1]
        if comp in ("*",):
            if any(node_has_cjk(n) for n in walk(dom) if n.tag not in SKIP_SCAN_TAGS):
                return True
            continue
        for node in walk(dom):
            if node.tag in SKIP_SCAN_TAGS or in_skipped_subtree(node):
                continue
            if _compound_matches(node, comp) and node_has_cjk(node):
                return True
    return False


# ------------------------------------------------------------------ P0/P1 检查

def scan_font_sizes(dom: Node, rules: list[dict], fmt_entry: dict,
                    file_label: str, html_path: Path) -> tuple[list[dict], list[dict]]:
    """返回 (p0_list, p1_list)。字号 < 12px 物理下限 → P0;< caption → P1。"""
    min_fonts = fmt_entry.get("min_font_px") or {}
    caption = min_fonts.get("caption")
    tokens = collect_css_tokens(rules)
    p0: list[dict] = []
    p1: list[dict] = []
    seen: set[tuple[str, int, str, float]] = set()
    for rule in rules:
        body = rule["body"]
        if "font-size" not in body.lower():
            continue
        for m in re.finditer(r"(?<![-\w])font-size\s*:\s*([^;!}]+)", body, re.I):
            px = parse_font_size_px(m.group(1), tokens)
            if px is None:
                continue
            node = rule.get("inline_node")
            if node is not None:
                has_cjk = node_has_cjk(node)
            else:
                has_cjk = selector_matches_cjk(dom, rule["selector"])
            if not has_cjk:
                continue
            src_file = rule.get("source_file", html_path)
            label = (display_path(src_file, html_path.parent)
                     if Path(src_file).resolve() != html_path.resolve()
                     else file_label)
            selector = rule["selector"]
            line = rule["line"]
            key = (str(src_file), line, selector, round(px, 2))
            if key in seen:
                continue
            seen.add(key)
            if px < 12.0:
                p0.append({
                    "severity": "P0",
                    "id": "p0.font-too-small",
                    "file": label,
                    "line": line,
                    "selector": clip(selector, 80),
                    "message": (f"字号 {px:.1f}px 低于物理下限 12px(印刷 6pt 等效),"
                                f"中文在真实尺寸下不可读:`{clip(selector, 60)}`。"),
                    "fix": "把该规则字号提到可读下限以上(屏幕 ≥12px、印刷 ≥6pt),"
                           "并按物料 min_font_px.caption 收紧到建议值。",
                    "snippet": clip(f"{selector} {{ {body.strip()} }}", 180),
                    "font_size_px": round(px, 2),
                })
            elif isinstance(caption, (int, float)) and px < float(caption):
                p1.append({
                    "severity": "P1",
                    "id": "p1.caption-font-small",
                    "file": label,
                    "line": line,
                    "selector": clip(selector, 80),
                    "message": (f"字号 {px:.1f}px 低于该物料 caption 建议下限 "
                                f"{caption}px:`{clip(selector, 60)}`。"),
                    "fix": f"把注脚/辅助文字字号提高到 ≥{caption}px,或合并进正文层级。",
                    "snippet": clip(f"{selector} {{ {body.strip()} }}", 180),
                    "font_size_px": round(px, 2),
                    "min_caption_px": caption,
                })
    return p0, p1


def scan_platform_limits(dom: Node, platform_cfg: dict, platform_key: str,
                         file_label: str) -> list[dict]:
    out: list[dict] = []
    max_chars = platform_cfg.get("max_chars")
    if isinstance(max_chars, (int, float)) and max_chars > 0:
        text = collect_visible_text_for_count(dom)
        count = len(re.sub(r"\s+", "", text))
        if count > int(max_chars):
            out.append({
                "severity": "P1",
                "id": "p1.platform-max-chars",
                "platform": platform_key,
                "file": file_label,
                "line": 1,
                "message": (f"平台文案超限:{platform_cfg.get('name_zh', platform_key)}"
                            f"上限 {int(max_chars)} 字,当前可见文案 {count} 字。"),
                "fix": f"把可见文案压缩到 ≤{int(max_chars)} 字,或拆分多屏/详情页承载。",
                "count": count,
                "max_chars": int(max_chars),
                "snippet": clip(text, 120),
            })
    return out


def scan_print_rules(dom: Node, rules: list[dict], raw_html: str, fmt_entry: dict,
                     file_label: str) -> list[dict]:
    bleed_mm = fmt_entry.get("bleed_mm", 0) or 0
    color_space = str(fmt_entry.get("color_space", "")).upper()
    if not (bleed_mm > 0 or color_space == "CMYK"):
        return []
    out: list[dict] = []
    pure_black_re = re.compile(
        r"#(?:0{3}|0{6})(?![0-9a-fA-F])|rgba?\(\s*0\s*,\s*0\s*,\s*0(?:\s*,\s*1(?:\.0+)?)?\s*\)",
        re.I)
    hairline_re = re.compile(
        r"(?:border(?:-(?:top|right|bottom|left))?(?:-width)?|outline(?:-width)?|"
        r"column-rule(?:-width)?|stroke-width)\s*:\s*([\d.]+)\s*px", re.I)
    seen_black: set[tuple[int, str]] = set()
    seen_hair: set[tuple[int, str]] = set()
    for rule in rules:
        body = rule["body"]
        bg = extract_decl(body, "background")
        if bg and pure_black_re.search(bg):
            key = (rule["line"], clip(bg, 60))
            if key not in seen_black:
                seen_black.add(key)
                out.append({
                    "severity": "P1",
                    "id": "p1.print-pure-black",
                    "file": file_label,
                    "line": rule["line"],
                    "message": (f"印刷物料背景误用大面积纯黑 `{clip(bg, 40)}` —— "
                                "单色 K100 仅适合文字/细线,大面积深底应用富黑 C40 M30 Y30 K100。"),
                    "fix": "大面积深色底改用 C40 M30 Y30 K100(或按印厂 ICC 的富黑),"
                           "并确保 TAC ≤300%;纯 `#000000` 仅留给正文/小字。",
                    "snippet": clip(f"{rule['selector']} {{ {body.strip()} }}", 180),
                })
        for m in hairline_re.finditer(body):
            try:
                width = float(m.group(1))
            except ValueError:
                continue
            if 0 < width < 0.5:
                key = (rule["line"], m.group(0))
                if key not in seen_hair:
                    seen_hair.add(key)
                    out.append({
                        "severity": "P1",
                        "id": "p1.print-hairline",
                        "file": file_label,
                        "line": rule["line"],
                        "message": (f"印刷物料出现极细线宽 {width}px(<0.5px),"
                                    "印前易断线/丢失。"),
                        "fix": "把线宽提到 ≥0.5px(反白细线 ≥0.5pt)或改用色块/留白分隔。",
                        "snippet": clip(f"{rule['selector']} {{ {body.strip()} }}", 180),
                    })
    # SVG 属性里的 stroke-width
    for m in re.finditer(r"\bstroke-width\s*=\s*[\"']([\d.]+)[\"']", raw_html, re.I):
        try:
            width = float(m.group(1))
        except ValueError:
            continue
        if 0 < width < 0.5:
            out.append({
                "severity": "P1",
                "id": "p1.print-hairline",
                "file": file_label,
                "line": line_of(raw_html, m.start()),
                "message": f"印刷物料 SVG 描边 width={width}(<0.5px),印前易断线。",
                "fix": "把描边加粗到 ≥0.5px(反白 ≥0.5pt)。",
                "snippet": clip(m.group(0), 120),
            })
    if not re.search(r"出血|bleed|data-bleed", raw_html, re.I):
        out.append({
            "severity": "P1",
            "id": "p1.print-bleed-missing",
            "file": file_label,
            "line": 1,
            "message": (f"印刷物料(出血 {bleed_mm}mm / {color_space or 'CMYK'})"
                        "源码中未发现出血提示。"),
            "fix": f"画布四边各扩展 {bleed_mm or 3}mm 出血,并在源码注释或 "
                   "`data-bleed` 属性中显式标注出血/裁切线。",
            "snippet": "",
        })
    return out


def scan_contrast(dom: Node, rules: list[dict], tokens: dict[str, str],
                  file_label: str, html_path: Path) -> tuple[list[dict], list[dict]]:
    p0: list[dict] = []
    p1: list[dict] = []
    seen: set[tuple[str, str, str, str]] = set()
    for rule in rules:
        body = rule["body"]
        fg_raw = extract_decl(body, "color")
        bg_raw = extract_decl(body, "background")
        if not fg_raw or not bg_raw:
            continue
        fg = parse_css_color(resolve_vars(fg_raw, tokens))
        bg = parse_css_color(resolve_vars(bg_raw, tokens))
        if not fg or not bg:
            continue
        (fr, fg_, fb), fa = fg
        bg_rgb, ba = bg
        if ba < 0.99:
            continue  # 背景半透明时静态无法可靠判定
        if fa < 0.99:
            # 文本透明度按与实色背景合成近似
            fr = int(round(fr * fa + bg_rgb[0] * (1 - fa)))
            fg_ = int(round(fg_ * fa + bg_rgb[1] * (1 - fa)))
            fb = int(round(fb * fa + bg_rgb[2] * (1 - fa)))
        ratio = contrast_ratio((fr, fg_, fb), bg_rgb)
        fs_raw = extract_decl(body, "font-size")
        fs_px = parse_font_size_px(fs_raw, tokens) if fs_raw else 16.0
        if fs_px is None:
            fs_px = 16.0
        weight_raw = (extract_decl(body, "font-weight") or "").lower()
        bold = bool(re.search(r"(?:^|\s)(?:bold|bolder|[6-9]00)(?:\s|$)", weight_raw))
        large = fs_px >= 24.0 or (fs_px >= 18.66 and bold)
        src_file = rule.get("source_file", html_path)
        label = (display_path(src_file, html_path.parent)
                 if Path(src_file).resolve() != html_path.resolve()
                 else file_label)
        selector = rule["selector"]
        location = f"{label}:{rule['line']} {clip(selector, 60)}"
        key = (str(src_file), selector, str(fg_raw), str(bg_raw))
        if key in seen:
            continue
        seen.add(key)
        if ratio < 3.0:
            p0.append({
                "severity": "P0",
                "id": "p0.contrast-unreadable",
                "file": label,
                "line": rule["line"],
                "selector": clip(selector, 80),
                "message": (f"WCAG 2.2 对比度 {ratio:.2f}:1 < 3.0:1,完全不可读 —— "
                            f"{location}。"),
                "fix": "拉开文字色与背景色明度差(正文 ≥4.5:1、大字/控件 ≥3:1);"
                       "深底改浅字或浅底改深字。",
                "ratio": round(ratio, 2),
                "foreground": clip(fg_raw, 40),
                "background": clip(bg_raw, 40),
                "snippet": clip(f"{selector} {{ {body.strip()} }}", 180),
            })
        elif not large and ratio < 4.5:
            p1.append({
                "severity": "P1",
                "id": "p1.contrast-low",
                "file": label,
                "line": rule["line"],
                "selector": clip(selector, 80),
                "message": (f"WCAG 2.2 正文对比度 {ratio:.2f}:1 低于 4.5:1 —— "
                            f"{location}。"),
                "fix": "把正文文字色加深/背景提亮到 ≥4.5:1(大标题 ≥3:1)。",
                "ratio": round(ratio, 2),
                "foreground": clip(fg_raw, 40),
                "background": clip(bg_raw, 40),
                "snippet": clip(f"{selector} {{ {body.strip()} }}", 180),
            })
    return p0, p1


# ------------------------------------------------------------------ HTML 注释落盘

def _parse_existing_advisory_comments(prefix: str) -> list[tuple[str, str]]:
    """解析紧邻节点上方的 compliance-advisory 注释块,返回 [(id, hit)]。"""
    blocks = list(re.finditer(
        r"<!--\s*compliance-advisory\b([\s\S]*?)-->", prefix, re.I))
    out: list[tuple[str, str]] = []
    end = len(prefix)
    for m in reversed(blocks):
        between = prefix[m.end():end]
        if between.strip():
            break
        content = m.group(1)
        cid = ""
        hit = ""
        for line in content.splitlines():
            mm = re.match(r"\s*id\s*:\s*(.+?)\s*$", line, re.I)
            if mm:
                cid = mm.group(1).strip()
            mm = re.match(r"\s*hit\s*:\s*(.+?)\s*$", line, re.I)
            if mm:
                raw = mm.group(1).strip()
                if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
                    raw = raw[1:-1]
                hit = raw.replace('\\"', '"')
        if cid or hit:
            out.append((cid, hit))
        end = m.start()
    return out


def format_advisory_comment(advisory: dict, indent: str = "") -> list[str]:
    hit = str(advisory.get("hit", "")).replace("\\", "\\\\").replace('"', '\\"')
    fix = str(advisory.get("single_fix", "")).replace("\\", "\\\\").replace('"', '\\"')
    lines = [
        f"{indent}<!-- compliance-advisory",
        f"{indent}  id: {advisory.get('id', '')}",
        f"{indent}  severity: {advisory.get('severity', 'ADVISORY')}",
        f'{indent}  hit: "{hit}"',
        f"{indent}  category: {advisory.get('category', '')}",
        f"{indent}  basis: {advisory.get('basis', '')}",
        f'{indent}  single-fix: "{fix}"',
        f"{indent}  status: {advisory.get('status', 'pending')}",
        f"{indent}-->",
    ]
    return lines


def annotate_html_file(path: Path, advisories: list[dict]) -> int:
    """把 ADVISORY 命中写到对应节点行紧邻上方;幂等跳过相同 id+hit。返回新增条数。"""
    items = [a for a in advisories
             if a.get("severity") == "ADVISORY" and a.get("kind") != "mandatory-disclaimer"]
    if not items:
        return 0
    try:
        raw = read_text(path)
    except OSError:
        return 0
    newline = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.splitlines(keepends=True)
    if not lines:
        return 0
    by_line: dict[int, list[dict]] = {}
    for adv in items:
        ln = int(adv.get("line") or 1)
        if ln < 1 or ln > len(lines):
            continue
        by_line.setdefault(ln, []).append(adv)
    inserted = 0
    out_lines: list[str] = []
    prefix_accum = ""
    for idx, line in enumerate(lines, start=1):
        candidates = by_line.get(idx, [])
        if candidates:
            existing = _parse_existing_advisory_comments(prefix_accum)
            existing_set = {(cid.lower(), hit) for cid, hit in existing}
            indent = re.match(r"[ \t]*", line).group(0) if line else ""
            for adv in candidates:
                cid = str(adv.get("id", ""))
                hit = str(adv.get("hit", ""))
                if (cid.lower(), hit) in existing_set:
                    continue
                comment_lines = format_advisory_comment(adv, indent)
                for cl in comment_lines:
                    out_lines.append(cl + newline)
                existing_set.add((cid.lower(), hit))
                inserted += 1
        out_lines.append(line)
        prefix_accum += line
    if inserted:
        write_text(path, "".join(out_lines))
    return inserted


# ------------------------------------------------------------------ Markdown 汇报

def render_ad_law_report_md(advisories: list[dict], target_name: str) -> str:
    """生成完工汇报标准《广告法风险提示》Markdown 区块(供 --report-md 落盘)。"""
    try:
        rules_registry, _ = load_registries()
        version = str(rules_registry.get("version", "2.2.2"))
        total_rules = len(rules_registry.get("ad_law_rules") or [])
    except Exception:  # noqa: BLE001
        version, total_rules = "2.2.2", 75
    now = datetime.now().astimezone()
    pending = sum(1 for a in advisories if a.get("status") == "pending")
    replaced = sum(1 for a in advisories if a.get("status") == "replaced")
    retained = sum(1 for a in advisories if a.get("status") == "retained")
    fp = sum(1 for a in advisories if a.get("status") == "false-positive")

    def esc(v: Any) -> str:
        return str(v if v is not None else "").replace("|", "\\|").replace("\n", " ")

    out: list[str] = [
        "## 广告法风险提示（ADVISORY · 不阻断交付）",
        "",
        f"- 扫描对象：{target_name}",
        f"- 扫描时间：{now.strftime('%Y年%m月%d日 %H:%M')}",
        f"- 规则版本：data/registries/compliance-rules.json v{version}（{total_rules} 条）",
        (f"- 命中总数：{len(advisories)}（待处理 {pending} / 已替换 {replaced} / "
         f"保留待确认 {retained} / 否定句误报 {fp}）"),
        ("- 声明：以下提示依据《广告法》及强监管行业规范自动生成，仅供合规自查，"
         "不构成法律意见；最终对外发布前请由甲方/法务确认。"),
        "",
        "### 一、风险词命中与处理",
        "",
        "| # | 规则ID | 原文 | 位置（文件:行） | 分类 | 风险依据 | 唯一修改方案 | 处理状态 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    if advisories:
        for i, adv in enumerate(advisories, start=1):
            loc = f"{adv.get('file', '')}:{adv.get('line', '')}"
            out.append("| " + " | ".join([
                str(i),
                esc(adv.get("id")),
                esc(adv.get("hit")),
                esc(loc),
                esc(adv.get("category")),
                esc(adv.get("basis")),
                esc(adv.get("single_fix")),
                esc(adv.get("status", "pending")),
            ]) + " |")
    else:
        out.append("| - | - | 未命中风险词 | - | - | - | - | - |")
    out.extend([
        "",
        "### 二、保留待确认项（需甲方书面确认）",
        "",
    ])
    pending_items = [a for a in advisories if a.get("status") in ("pending", "retained")]
    if pending_items:
        for adv in pending_items:
            out.append(
                f"- {adv.get('id', '')}｜{adv.get('hit', '')}｜"
                f"{adv.get('file', '')}:{adv.get('line', '')}｜"
                "甲方保留理由：<……>｜确认人：<……>"
            )
    else:
        out.append("- 无")
    out.extend([
        "",
        "### 三、强制免责角标核验",
        "",
        "- [ ] 金融类：「投资有风险，入市需谨慎」/「市场有风险，投资需谨慎」已按规范放置且清晰可读",
        "- [ ] 保健食品：「蓝帽子」标志 +「本品不能代替药物」已放置",
        "- [ ] 酒类：「未成年人禁止饮酒」/「禁止向未成年人售酒」已放置",
        "- [ ] 地图类：审图号已保留且底图来自自然资源部标准地图服务系统",
        "- [ ] 医疗 / 医美：《医疗广告审查证明》文号已标注并按核准样件发布",
        "- [ ] 肖像 / 国旗国徽 / 人民币 / 国家机关形象：已核验无违规使用",
        "- [ ] 数据 / 排名 / 专利：出处、周期、样本量或专利号与类型齐全",
        "- [ ] AIGC 逼真生成内容：已标注「内容由 AI 生成」或「画面仅供参考，请以实物为准」",
        "",
        "### 四、下一步",
        "",
        "- 请甲方在发布前确认「保留待确认项」，其余命中项按「唯一修改方案」完成替换。",
        "",
    ])
    return "\n".join(out)


# ------------------------------------------------------------------ 核心扫描入口

def _notice(count: int) -> str:
    if not count:
        return ""
    return (f"提示：检测到 {count} 条《广告法》/强监管合规风险（ADVISORY，不阻断交付与导出），"
            "请按每条提示的唯一修改方案处理，或由甲方书面确认保留。")


def _write_project_summary(project_json: Path | None, advisories: list[dict],
                           scan_time: str) -> bool:
    if not project_json or not project_json.is_file():
        return False
    try:
        data = json.loads(project_json.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            return False
    except Exception:  # noqa: BLE001
        return False
    compact = [{
        "id": a.get("id"),
        "severity": a.get("severity"),
        "category": a.get("category"),
        "hit": a.get("hit"),
        "file": a.get("file"),
        "line": a.get("line"),
        "basis": a.get("basis"),
        "single_fix": a.get("single_fix"),
        "status": a.get("status", "pending"),
    } for a in advisories]
    data["ad_law_advisories"] = compact
    data["ad_law_advisory_count"] = len(compact)
    data["ad_law_scan_time"] = scan_time
    project_json.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


def scan_target(target: str | os.PathLike, fmt: str | None = None,
                strict: bool = False, client_override: bool | None = None,
                annotate_html: bool = False, write_project_json: bool = False,
                project_json: str | os.PathLike | None = None,
                rules_registry: dict | None = None,
                formats_registry: dict | None = None) -> dict:
    """扫描单个 HTML / 项目目录,返回结构化结果(不打印、不退出)。"""
    if rules_registry is None or formats_registry is None:
        loaded_rules, loaded_formats = load_registries()
        rules_registry = rules_registry or loaded_rules
        formats_registry = formats_registry or loaded_formats
    resolved = resolve_target(target)
    if resolved["kind"] == "missing" or not resolved["html_files"]:
        return {
            "ok": False, "cmd": "check_compliance", "error": "NO_HTML",
            "pass": False, "blocking": [], "findings": [],
            "ad_law_advisories": [], "hint": "传项目目录(内含 src/*.html)、src 目录或单个 HTML 文件",
        }
    pj_path = Path(project_json) if project_json else find_project_json(resolved["project_search"])
    project_data = load_project_json(pj_path)
    # 格式:--format 优先,其次 project.json 的 size / format
    raw_fmt = fmt or project_data.get("format") or project_data.get("size") or ""
    fmt_key = str(raw_fmt).strip().lower()
    formats = formats_registry.get("formats") or {}
    platform_rules = rules_registry.get("platform_rules") or {}
    platform_key = PLATFORM_ALIASES.get(fmt_key, fmt_key if fmt_key in platform_rules else "")
    fmt_entry = formats.get(fmt_key) or {}
    if not fmt_entry and platform_key and platform_key not in formats:
        # 只给了平台名(如 moments)时无 formats-registry 行,仅做平台规则检查
        fmt_entry = {}
    # client_override 生效条件:显式参数为 None 时读 project.json;显式 False 仍尊重项目声明?
    # 约定:自动检测 project.json 的 client_override:true;显式 --client-override 也生效。
    override_active = bool(client_override) or bool(project_data.get("client_override"))
    root_base = resolved["root"]
    base_dir = resolved["base_dir"]
    all_advisories: list[dict] = []
    all_false_positives: list[dict] = []
    findings: list[dict] = []
    annotated_count = 0
    files_info: list[dict] = []

    for html_path in resolved["html_files"]:
        raw = read_text(html_path)
        dom = build_dom(raw)
        label = display_path(html_path, root_base)
        file_adv: list[dict] = []
        fp: list[dict] = []
        adv, fp = scan_ad_law(dom, label, rules_registry.get("ad_law_rules") or [])
        file_adv.extend(adv)
        file_adv.extend(scan_mandatory_disclaimers(dom, label, rules_registry))
        all_advisories.extend(file_adv)
        all_false_positives.extend(fp)
        if annotate_html:
            annotated_count += annotate_html_file(html_path, file_adv)
        # 字体版权 P0
        findings.extend(scan_fonts(raw, html_path, label, project_data, rules_registry))
        # 样式规则集合(平台/印刷/对比度/字号共用)
        rules = collect_style_rules(raw, dom, html_path)
        tokens = collect_css_tokens(rules)
        # 对比度(显式 background + color 同规则)
        c_p0, c_p1 = scan_contrast(dom, rules, tokens, label, html_path)
        findings.extend(c_p0)
        findings.extend(c_p1)
        # 已知 format 时的平台/印刷/字号检查
        if fmt_entry:
            fs_p0, fs_p1 = scan_font_sizes(dom, rules, fmt_entry, label, html_path)
            findings.extend(fs_p0)
            findings.extend(fs_p1)
        if platform_key and platform_rules.get(platform_key):
            findings.extend(scan_platform_limits(
                dom, platform_rules.get(platform_key, {}), platform_key, label))
        if fmt_entry:
            findings.extend(scan_print_rules(dom, rules, raw, fmt_entry, label))
        files_info.append({
            "file": label,
            "advisory_count": len(file_adv),
            "p0": sum(1 for f in findings if f.get("file") == label and f.get("severity") == "P0"),
        })

    # 去重 findings(P0/P1):同 file+line+id+message
    deduped: list[dict] = []
    seen_f: set[tuple] = set()
    for f in findings:
        key = (f.get("file"), f.get("line"), f.get("id"), f.get("message"))
        if key in seen_f:
            continue
        seen_f.add(key)
        deduped.append(f)
    findings = deduped

    exempted_p1: list[dict] = []
    if override_active:
        for f in findings:
            if f.get("severity") == "P1":
                f["original_severity"] = "P1"
                f["severity"] = "P1"
                f["status"] = "EXEMPT-OVERRIDE"
                f["exempted"] = True
                exempted_p1.append(dict(f))

    p0_findings = [f for f in findings if f.get("severity") == "P0"]
    p1_findings = [f for f in findings if f.get("severity") == "P1" and not f.get("exempted")]
    blocking: list[dict] = list(p0_findings)
    if strict:
        blocking.extend(p1_findings)
    passed = len(blocking) == 0
    counts = {
        "P0": len(p0_findings),
        "P1": len(p1_findings),
        "P1_exempted": len(exempted_p1),
        "ADVISORY": sum(1 for a in all_advisories if a.get("severity") == "ADVISORY"),
        "ADVISORY-HIGH": sum(1 for a in all_advisories
                             if a.get("severity") == "ADVISORY-HIGH"),
    }
    now_iso = datetime.now().astimezone().isoformat(timespec="seconds")
    updated_pj = False
    if write_project_json:
        updated_pj = _write_project_summary(pj_path, all_advisories, now_iso)
    result: dict[str, Any] = {
        "ok": True,
        "cmd": "check_compliance",
        "source": str(Path(os.path.abspath(str(target)))),
        "project_json": str(pj_path) if pj_path else "",
        "format": fmt_key,
        "strict": bool(strict),
        "client_override": override_active,
        "pass": passed,
        "blocking": blocking,
        "findings": findings,
        "exempted_p1": exempted_p1,
        "counts": counts,
        "rules_version": str(rules_registry.get("version", "")),
        "format_name": fmt_entry.get("name_zh", ""),
        "ad_law_advisories": all_advisories,
        "ad_law_advisory_count": len(all_advisories),
        "ad_law_notice": _notice(len(all_advisories)),
        "ad_law_false_positives": all_false_positives,
        "files": files_info,
    }
    if override_active:
        result["override_hint"] = ("已启用甲方奇思妙想兜底(client_override):P1 审美类项降级为 "
                                   "EXEMPT-OVERRIDE(见 exempted_p1),P0/ADVISORY 永不豁免;"
                                   "参照 references/client-override-rescue.md 做视觉补偿。")
    if annotate_html:
        result["annotated_count"] = annotated_count
    if write_project_json:
        result["project_json_updated"] = updated_pj
    return result


# ------------------------------------------------------------------ CLI

def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    p = argparse.ArgumentParser(
        description="artboard 行业规范机检:广告法 ADVISORY(不阻断) + 字库版权 P0 + 平台/印刷/对比度 P0/P1",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="退出码:0=无阻断(仅 ADVISORY 也为 0);1=存在阻断项;2=用法/规则库错误")
    p.add_argument("source", nargs="?", default="", help="HTML 文件 / 项目目录 / src 目录")
    p.add_argument("--format", default="", help="物料预设(如 xhs/moments/a4p/card;缺省读 project.json 的 size/format)")
    p.add_argument("--strict", action="store_true", help="P1 也触发退出码 1(ADVISORY 永不参与退出码)")
    p.add_argument("--client-override", action="store_true",
                   help="启用甲方奇思妙想兜底(或自动读取 project.json client_override:true):豁免可让渡 P1;P0 永不豁免")
    p.add_argument("--override-reason", default="", help="可选的豁免理由记录(写进输出)")
    p.add_argument("--annotate-html", action="store_true", help="把 ADVISORY 命中以结构化注释写入 HTML 节点紧邻上方(幂等)")
    p.add_argument("--write-project-json", action="store_true", help="把 ad_law_advisories 摘要回写 project.json(若存在)")
    p.add_argument("--report-md", default="", help="输出完工汇报用 ## 广告法风险提示 Markdown 区块到指定路径")
    p.add_argument("--json", action="store_true", help="stdout 输出机器可读单行 JSON(默认行为)")
    p.add_argument("--markdown", action="store_true", help="stdout 直接输出 Markdown 汇报(不配合 --json 时)")
    args = p.parse_args(argv)

    if not args.source:
        emit({"ok": False, "error": "USAGE", "pass": False, "blocking": [],
              "hint": "用法:python check_compliance.py <html_or_project_dir> "
                      "[--format <preset>] [--strict] [--client-override] "
                      "[--annotate-html] [--write-project-json] [--report-md <path>] [--json]"})
        return 2
    try:
        rules_registry, formats_registry = load_registries()
    except RegistryError as exc:
        emit({"ok": False, "error": "INVALID_REGISTRY", "detail": str(exc),
              "pass": False, "blocking": []})
        return 2

    # 校验 --format
    fmt_key = args.format.strip().lower()
    if fmt_key:
        valid = set((formats_registry.get("formats") or {}).keys()) | set(
            (rules_registry.get("platform_rules") or {}).keys()) | set(PLATFORM_ALIASES.keys())
        if fmt_key not in valid:
            emit({"ok": False, "error": "BAD_FORMAT", "detail": fmt_key,
                  "pass": False, "blocking": [],
                  "hint": f"可用格式:{', '.join(sorted(valid))}"})
            return 2

    result = scan_target(
        args.source,
        fmt=fmt_key or None,
        strict=args.strict,
        client_override=args.client_override or None,
        annotate_html=args.annotate_html,
        write_project_json=args.write_project_json,
        rules_registry=rules_registry,
        formats_registry=formats_registry,
    )
    if args.override_reason:
        result["override_reason"] = args.override_reason
    if result.get("error") == "NO_HTML":
        emit(result)
        return 2

    # --report-md 落盘
    if args.report_md:
        target_name = Path(os.path.abspath(args.source)).name or args.source
        md = render_ad_law_report_md(result.get("ad_law_advisories", []), target_name)
        try:
            write_text(args.report_md, md)
            result["report_md"] = str(Path(args.report_md).absolute())
        except OSError as exc:
            result["report_md_error"] = str(exc)[:150]

    if args.markdown and not args.json:
        target_name = Path(os.path.abspath(args.source)).name or args.source
        print(render_ad_law_report_md(result.get("ad_law_advisories", []), target_name))
    else:
        emit(result)

    # 人类可读摘要(stderr)
    counts = result.get("counts", {})
    adv_count = result.get("ad_law_advisory_count", 0)
    print(f"\n合规机检:{'通过' if result.get('pass') else '阻断'}"
          f"(P0 {counts.get('P0', 0)} · P1 {counts.get('P1', 0)} · "
          f"P1 豁免 {counts.get('P1_exempted', 0)} · ADVISORY {adv_count})",
          file=sys.stderr)
    for f in result.get("blocking", [])[:20]:
        print(f"  ✗ [{f.get('severity')} {f.get('id')}] {f.get('file')}:{f.get('line')} "
              f"{f.get('message')}", file=sys.stderr)
        if f.get("fix"):
            print(f"      修:{f['fix']}", file=sys.stderr)
    for f in result.get("findings", []):
        if f.get("severity") == "P1":
            tag = "EXEMPT-OVERRIDE" if f.get("exempted") else "P1"
            print(f"  △ [{tag} {f.get('id')}] {f.get('file')}:{f.get('line')} "
                  f"{f.get('message')}", file=sys.stderr)
    for a in result.get("ad_law_advisories", [])[:30]:
        print(f"  ! [{a.get('severity')} {a.get('id')}] {a.get('file')}:{a.get('line')} "
              f"「{a.get('hit')}」→ 唯一修改方案:{a.get('single_fix')}", file=sys.stderr)
    if adv_count:
        print("  ADVISORY 仅提醒、不阻断交付与导出;请按唯一修改方案替换或用甲方书面确认保留。",
              file=sys.stderr)
    if result.get("client_override") and result.get("exempted_p1"):
        print("  已启用 client-override:P1 审美项已降级 EXEMPT-OVERRIDE,"
              "补偿配方见 references/client-override-rescue.md;P0 仍严格阻断。", file=sys.stderr)
    return 0 if result.get("pass") else 1


if __name__ == "__main__":
    sys.exit(main())
