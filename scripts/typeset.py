"""artboard 排版烘焙器(stdlib + Playwright;stdout 单行 JSON;默认 dry-run,--write 才写回)。

子命令:
  fit   <html> [--write] [--json]  data-fit="width|box" 标题二分求最大字号,写死为行内 font-size + data-fit-baked
  space <html> [--write] [--json]  中西文/数字之间插 U+2005(1/4 em)
  punct <html> [--write] [--json]  中文语境标点规范:.../。。。→……,汉字间 --→——,成对直引号→“”

流水线(Step 5 导出前):定稿 → typeset.py punct/space --write → fit --write → 导出 → 机检
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from html.parser import HTMLParser

Q = " "
HAN = r"[㐀-鿿豈-﫿]"
LAT = r"[A-Za-z0-9]"
SKIP_TAGS = {"style", "script", "code", "pre", "title", "textarea"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "source", "track", "wbr"}
# 块级 / 断行标签:跨越它们的相邻文本节点不视为同一行内,不插跨节点空格
BLOCK = {"p", "div", "section", "article", "header", "footer", "main", "aside", "nav", "li", "ul",
         "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "th", "br", "hr", "blockquote", "pre",
         "figure", "figcaption", "dt", "dd"}


def emit(o: dict) -> None:
    print(json.dumps(o, ensure_ascii=False))


class TextMap(HTMLParser):
    """记录每个可编辑文本节点在源码中的 (start, end) 偏移;跳过 SKIP_TAGS 与 data-typeset-skip 子树。"""

    def __init__(self, src: str):
        super().__init__(convert_charrefs=False)
        self.src = src
        self.lines = [0]
        for m in re.finditer("\n", src):
            self.lines.append(m.end())
        self.stack: list[tuple[str, bool]] = []
        self.nodes: list[tuple[int, int, int]] = []
        self.seg = 0  # 行内段编号:遇块级/断行/跳过子树边界即 +1

    def _off(self) -> int:
        ln, col = self.getpos()
        return self.lines[ln - 1] + col

    def _skipping(self) -> bool:
        return any(s for _, s in self.stack)

    def handle_starttag(self, tag, attrs):
        if tag in BLOCK:
            self.seg += 1
        if tag in VOID:
            return
        skip = tag in SKIP_TAGS or any(k == "data-typeset-skip" for k, _ in attrs)
        if skip:
            self.seg += 1
        self.stack.append((tag, skip))

    def handle_startendtag(self, tag, attrs):
        if tag in BLOCK:
            self.seg += 1

    def handle_endtag(self, tag):
        if tag in BLOCK:
            self.seg += 1
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                if any(s for _, s in self.stack[i:]):
                    self.seg += 1
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self._skipping() or not data:
            return
        s = self._off()
        self.nodes.append((s, s + len(data), self.seg))


def text_nodes(src: str) -> list[tuple[int, int, int]]:
    p = TextMap(src)
    p.feed(src)
    p.close()
    return p.nodes


def rewrite(src: str, fn) -> tuple[str, int]:
    nodes = text_nodes(src)
    out, last, n = [], 0, 0
    for i, (s, e, seg) in enumerate(nodes):
        same_prev = i and nodes[i - 1][2] == seg
        same_next = i + 1 < len(nodes) and nodes[i + 1][2] == seg
        prev_tail = src[nodes[i - 1][1] - 1] if same_prev and nodes[i - 1][1] > 0 else ""
        nxt_head = src[nodes[i + 1][0]] if same_next else ""
        new, k = fn(src[s:e], prev_tail, nxt_head)
        out.append(src[last:s]); out.append(new); last = e; n += k
    out.append(src[last:])
    return "".join(out), n


def _space(t: str, prev: str, nxt: str) -> tuple[str, int]:
    n = 0
    t2, k = re.subn(rf"({HAN})({LAT})", rf"\1{Q}\2", t); n += k
    t2, k = re.subn(rf"({LAT})({HAN})", rf"\1{Q}\2", t2); n += k
    # 跨行内标签:中<b>A</b> —— 本节点开头与上节点结尾
    if t2 and prev and not prev.isspace() and (
            (re.match(HAN, prev) and re.match(LAT, t2[0])) or (re.match(LAT, prev) and re.match(HAN, t2[0]))):
        t2 = Q + t2; n += 1
    return t2, n


def _punct(t: str, prev: str, nxt: str) -> tuple[str, int]:
    if not re.search(HAN, t):
        return t, 0
    n = 0
    t, k = re.subn(r"\.{3,}|。{3,}|(?<!…)…(?!…)", "……", t); n += k
    t, k = re.subn(rf"(?<={HAN})\s*--+\s*(?={HAN})", "——", t); n += k
    t, k = re.subn(r'"([^"\n]*)"', "“\\1”", t); n += k
    return t, n


def cmd_text(path: str, kind: str, write: bool) -> int:
    src = open(path, encoding="utf-8").read()
    new, n = rewrite(src, _space if kind == "space" else _punct)
    # 幂等:不重复插(相邻已有 U+2005 / 空白时正则不命中)
    if write and new != src:
        open(path, "w", encoding="utf-8").write(new)
    emit({"ok": True, "cmd": kind, "file": path, "changes": n, "written": bool(write and n)})
    return 0


FIT_JS = r"""
async () => {
  await document.fonts.ready;
  const out = [];
  for (const el of document.querySelectorAll('[data-fit]')) {
    const mode = el.dataset.fit, lo0 = +(el.dataset.fitMin || 12), hi0 = +(el.dataset.fitMax || 400);
    const step = +(el.dataset.fitStep || 1), box = el.parentElement;
    if (mode === 'width') { el.style.whiteSpace = 'nowrap'; el.style.width = 'max-content'; }
    const ok = () => mode === 'box'
      ? el.scrollHeight <= el.clientHeight + 0.5 && el.scrollWidth <= el.clientWidth + 0.5
      : el.getBoundingClientRect().width <= (box ? box.clientWidth : 1e9) + 0.5;
    let lo = lo0, hi = hi0, best = null;
    while (hi - lo >= step) {
      const mid = Math.floor((lo + hi) / 2 / step) * step || lo;
      el.style.fontSize = mid + 'px';
      if (ok()) { best = mid; lo = mid + step; } else { hi = mid - step; }
    }
    el.style.fontSize = lo + 'px'; if (ok()) best = Math.max(best || 0, lo);
    if (mode === 'width') { el.style.whiteSpace = ''; el.style.width = ''; }
    out.push({mode, min: lo0, max: hi0, size: best, overflow: best === null});
  }
  return out;
}
"""


def cmd_fit(path: str, write: bool) -> int:
    src = open(path, encoding="utf-8").read()
    tags = list(re.finditer(r"<([a-zA-Z][\w-]*)\b([^>]*\bdata-fit\s*=[^>]*)>", src))
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        emit({"ok": False, "error": "NO_PLAYWRIGHT", "hint": "pip install playwright"})
        return 1
    with sync_playwright() as pw:
        try:
            b = pw.chromium.launch(channel="msedge")
        except Exception:
            b = pw.chromium.launch()
        pg = b.new_page()
        pg.goto("file:///" + os.path.abspath(path).replace("\\", "/"))
        res = pg.evaluate(FIT_JS)
        b.close()
    if len(res) != len(tags):
        emit({"ok": False, "error": "FIT_COUNT_MISMATCH", "dom": len(res), "source": len(tags),
              "hint": "有 data-fit 节点由脚本生成,无法安全写回源码"})
        return 1
    if write:
        out, last = [], 0
        for m, r in zip(tags, res):
            if r["size"] is None:
                continue
            attrs = re.sub(r'\sdata-fit-baked\s*=\s*"[^"]*"', "", m.group(2))
            if re.search(r'\sstyle\s*=\s*"', attrs):
                def _bake(s, size=r["size"]):
                    rest = re.sub(r"font-size\s*:[^;]*;?\s*", "", s.group(2)).strip().strip(";").strip()
                    return s.group(1) + (rest + "; " if rest else "") + f'font-size:{size}px"'
                attrs = re.sub(r'(\sstyle\s*=\s*")([^"]*)"', _bake, attrs, count=1)
            else:
                attrs += f' style="font-size:{r["size"]}px"'
            attrs += f' data-fit-baked="{r["size"]}"'
            out.append(src[last:m.start()]); out.append(f"<{m.group(1)}{attrs}>"); last = m.end()
        out.append(src[last:])
        open(path, "w", encoding="utf-8").write("".join(out))
    emit({"ok": not any(r["overflow"] for r in res), "cmd": "fit", "file": path,
          "items": res, "written": write})
    return 0


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="artboard 排版烘焙器:fit / space / punct")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("fit", "space", "punct"):
        sp = sub.add_parser(name)
        sp.add_argument("html")
        sp.add_argument("--write", action="store_true", help="写回文件(默认 dry-run)")
        sp.add_argument("--json", action="store_true", help="JSON 输出(默认即 JSON,保留兼容)")
    a = p.parse_args()
    if not os.path.isfile(a.html):
        emit({"ok": False, "error": "NOT_FOUND", "path": a.html})
        return 1
    if a.cmd == "fit":
        return cmd_fit(a.html, a.write)
    return cmd_text(a.html, a.cmd, a.write)


if __name__ == "__main__":
    sys.exit(main())
