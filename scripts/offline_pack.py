"""artboard 离线单文件打包:把 HTML 引用的本地 CSS/JS/图片/字体内联为 data URI(stdlib;stdout 单行 JSON)。

  offline_pack.py <html> [--out <packed.html>]

远程 http(s) 资源不下载,列入 skipped(离线铁律:应先落盘到本地)。
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import sys
from urllib.parse import unquote

MIME = {".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf",
        ".svg": "image/svg+xml", ".webp": "image/webp"}


def emit(o: dict) -> None:
    print(json.dumps(o, ensure_ascii=False))


class Packer:
    def __init__(self):
        self.inlined, self.skipped, self.missing, self.bytes = [], [], [], 0

    def _local(self, ref: str, base: str):
        ref = ref.strip().strip("'\"")
        if not ref or ref.startswith(("data:", "#", "about:", "javascript:")):
            return None, ref
        if re.match(r"^(https?:)?//", ref, re.I):
            self.skipped.append(ref); return None, ref
        p = os.path.normpath(os.path.join(base, unquote(ref.split("?")[0].split("#")[0])))
        if not os.path.isfile(p):
            self.missing.append(ref); return None, ref
        return p, ref

    def uri(self, ref: str, base: str) -> str:
        p, ref = self._local(ref, base)
        if not p:
            return ref
        ext = os.path.splitext(p)[1].lower()
        mt = MIME.get(ext) or mimetypes.guess_type(p)[0] or "application/octet-stream"
        data = open(p, "rb").read(); self.bytes += len(data); self.inlined.append(ref)
        return f"data:{mt};base64,{base64.b64encode(data).decode()}"

    def css(self, text: str, base: str) -> str:
        text = re.sub(r"@import\s+(?:url\()?['\"]?([^'\")]+)['\"]?\)?\s*;",
                      lambda m: self._import(m, base), text)
        return re.sub(r"url\(\s*([^)]+?)\s*\)", lambda m: f"url(\"{self.uri(m.group(1), base)}\")", text)

    def _import(self, m, base):
        p, ref = self._local(m.group(1), base)
        if not p:
            return m.group(0)
        self.inlined.append(ref)
        return self.css(open(p, encoding="utf-8", errors="replace").read(), os.path.dirname(p))


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8")
        except Exception: pass
    ap = argparse.ArgumentParser(description="artboard 离线单文件打包")
    ap.add_argument("html"); ap.add_argument("--out", default="")
    a = ap.parse_args()
    if not os.path.isfile(a.html):
        emit({"ok": False, "error": "NOT_FOUND", "path": a.html}); return 1
    base = os.path.dirname(os.path.abspath(a.html))
    src = open(a.html, encoding="utf-8", errors="replace").read()
    pk = Packer()

    def link(m):
        tag = m.group(0)
        if not re.search(r"rel\s*=\s*['\"]?stylesheet", tag, re.I):
            return tag
        h = re.search(r"href\s*=\s*['\"]([^'\"]+)", tag, re.I)
        p, ref = pk._local(h.group(1), base) if h else (None, "")
        if not p:
            return tag
        pk.inlined.append(ref)
        return "<style>" + pk.css(open(p, encoding="utf-8", errors="replace").read(), os.path.dirname(p)) + "</style>"

    def script(m):
        p, ref = pk._local(m.group(2), base)
        if not p:
            return m.group(0)
        pk.inlined.append(ref)
        js = open(p, encoding="utf-8", errors="replace").read().replace("</script", "<\\/script")
        return f"<script{m.group(1)}{m.group(3)}>{js}</script>"

    out = re.sub(r"<link\b[^>]*>", link, src, flags=re.I)
    out = re.sub(r"<script\b([^>]*?)\s+src\s*=\s*['\"]([^'\"]+)['\"]([^>]*)>\s*</script>", script, out, flags=re.I)
    out = re.sub(r"(<style\b[^>]*>)([\s\S]*?)(</style>)", lambda m: m.group(1) + pk.css(m.group(2), base) + m.group(3), out, flags=re.I)
    out = re.sub(r"(\sstyle\s*=\s*\")([^\"]*)(\")", lambda m: m.group(1) + pk.css(m.group(2), base).replace('"', "'") + m.group(3), out, flags=re.I)
    out = re.sub(r"(<(?:img|source|video|audio|image)\b[^>]*?\s(?:src|href|xlink:href|poster)\s*=\s*['\"])([^'\"]+)(['\"])",
                 lambda m: m.group(1) + pk.uri(m.group(2), base) + m.group(3), out, flags=re.I)
    dst = a.out or os.path.splitext(a.html)[0] + ".offline.html"
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    open(dst, "w", encoding="utf-8").write(out)
    emit({"ok": not pk.missing and not pk.skipped, "cmd": "offline_pack", "source": a.html, "out": dst,
          "inlined": len(pk.inlined), "inlined_bytes": pk.bytes, "out_bytes": len(out.encode()),
          "missing": pk.missing, "skipped_remote": pk.skipped,
          "hint": "远程资源请先落盘到本地再打包" if pk.skipped else ("有缺失引用" if pk.missing else "")})
    return 0


if __name__ == "__main__":
    sys.exit(main())
