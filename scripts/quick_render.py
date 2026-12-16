#!/usr/bin/env python3
"""artboard V2.2.4 极速高清渲染 + 同页 DOM 溢出检测合体工具。

单次浏览器启动同时完成：
  1. 完整加载本地静态目录（支持相对路径图片/SVG/本地 @font-face 字体）；
  2. 同页执行机械 DOM 溢出检测（元素越出画布或文字被裁断）；
  3. 以 2× 高清分辨率导出 PNG/JPG 成品图至 --output；
  4. 可选 --preview <path> 输出 1× 轻量审片图（供快速目检），长图不切碎片。

用法:
  python scripts/quick_render.py --source draft/src/index.html --output output/poster.png --width 1080 --height 1440 --scale 2
"""
from __future__ import annotations

import argparse
import http.server
import json
import os
import socket
import sys
import threading
import time
import urllib.parse
from functools import partial
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
from _runtime import tool  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        return


def _serve(directory: str) -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = partial(_QuietHandler, directory=directory)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{port}"


OVERFLOW_JS = r"""
({W, H, tol}) => {
  const issues = [];
  const root = document.querySelector('.poster, .canvas, .longform, .stage, main') || document.body;
  const rRect = root.getBoundingClientRect();
  const maxX = Math.max(W, rRect.right);
  const maxY = Math.max(H, rRect.bottom);
  const nodes = document.querySelectorAll('h1,h2,h3,h4,p,span,li,div,a,section,article');
  for (const el of nodes) {
    if (el.dataset && el.dataset.allowOverflow !== undefined) continue;
    const st = getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) continue;
    const text = (el.innerText || '').trim();
    if (!text) continue;
    // Only check leaf-ish text containers to avoid noisy parent duplicates
    const hasChildTextBlock = Array.from(el.children).some(c => (c.innerText || '').trim().length > 0 && getComputedStyle(c).display !== 'inline');
    if (hasChildTextBlock) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width < 1 || rect.height < 1) continue;
    if (rect.right > maxX + tol || rect.bottom > maxY + tol || rect.left < -tol || rect.top < -tol) {
      issues.push({
        kind: 'canvas-clip',
        tag: el.tagName.toLowerCase(),
        cls: (el.className && typeof el.className === 'string') ? el.className.slice(0, 40) : '',
        text: text.slice(0, 36),
        rect: [Math.round(rect.left), Math.round(rect.top), Math.round(rect.right), Math.round(rect.bottom)]
      });
    } else if ((st.overflowX === 'hidden' || st.overflowY === 'hidden') && (el.scrollWidth > el.clientWidth + tol + 2 || el.scrollHeight > el.clientHeight + tol + 2)) {
      issues.push({
        kind: 'box-clip',
        tag: el.tagName.toLowerCase(),
        cls: (el.className && typeof el.className === 'string') ? el.className.slice(0, 40) : '',
        text: text.slice(0, 36),
        scroll: [el.scrollWidth, el.scrollHeight],
        client: [el.clientWidth, el.clientHeight]
      });
    }
    if (issues.length >= 12) break;
  }
  // Check unloaded images
  const brokenImgs = [];
  for (const img of document.querySelectorAll('img')) {
    if (!img.complete || img.naturalWidth === 0) {
      brokenImgs.push(img.getAttribute('src') || '(no src)');
    }
  }
  return {issues, brokenImgs, bodyScroll: [document.documentElement.scrollWidth, document.documentElement.scrollHeight]};
}
"""


def _resolve_html(source: str) -> Path | None:
    p = Path(source).resolve()
    if p.is_file():
        return p
    for rel in ("src/index.html", "index.html"):
        cand = p / rel
        if cand.is_file():
            return cand
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="artboard V2.2.4 极速高清渲染 + 同页溢出检查")
    ap.add_argument("--source", required=True, help="HTML 文件或项目目录")
    ap.add_argument("--output", required=True, help="输出 PNG/JPG 路径")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1440)
    ap.add_argument("--scale", type=int, default=2, choices=[1, 2, 3, 4])
    ap.add_argument("--jpeg-quality", type=int, default=92)
    ap.add_argument("--transparent", action="store_true")
    ap.add_argument("--tol", type=int, default=4, help="溢出容差 px")
    ap.add_argument("--preview", default="", help="可选：另存 1× 轻量预览图（供快速审片）")
    args = ap.parse_args()

    t0 = time.time()
    html_path = _resolve_html(args.source)
    if not html_path:
        print(json.dumps({"ok": False, "error": "NO_INDEX_HTML", "source": args.source}, ensure_ascii=False))
        return 2

    browser_exe = tool("chromium")
    if not browser_exe:
        print(json.dumps({"ok": False, "error": "NO_BROWSER", "hint": "未找到本地 Edge/Chrome"}, ensure_ascii=False))
        return 2

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        print(json.dumps({"ok": False, "error": "NO_PLAYWRIGHT", "detail": str(exc)}, ensure_ascii=False))
        return 3

    # Serve parent of project if html is in src/, so relative ../assets/ works seamlessly too
    serve_root = html_path.parent
    if serve_root.name.lower() == "src" and serve_root.parent.is_dir():
        serve_root = serve_root.parent
    rel_url = html_path.relative_to(serve_root).as_posix()

    srv, base_url = _serve(str(serve_root))
    url = f"{base_url}/{urllib.parse.quote(rel_url)}"

    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    is_jpg = out_path.suffix.lower() in (".jpg", ".jpeg")

    launch_kwargs = {
        "headless": True,
        "args": [
            "--disable-gpu-sandbox",
            "--font-render-hinting=none",
            "--enable-font-antialiasing",
            "--disable-lcd-text",
        ],
    }
    if os.path.isfile(browser_exe):
        launch_kwargs["executable_path"] = browser_exe
    else:
        launch_kwargs["channel"] = browser_exe

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(**launch_kwargs)
            ctx = browser.new_context(
                viewport={"width": args.width, "height": max(100, args.height)},
                device_scale_factor=args.scale,
            )
            page = ctx.new_page()
            page.goto(url, wait_until="networkidle", timeout=30000)
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            page.wait_for_timeout(180)

            check = page.evaluate(OVERFLOW_JS, {"W": args.width, "H": args.height, "tol": args.tol})
            shot_kwargs = {
                "path": str(out_path),
                "clip": {"x": 0, "y": 0, "width": args.width, "height": args.height},
                "omit_background": bool(args.transparent and not is_jpg),
                "type": "jpeg" if is_jpg else "png",
            }
            if is_jpg:
                shot_kwargs["quality"] = args.jpeg_quality
            page.screenshot(**shot_kwargs)
            browser.close()
    finally:
        srv.shutdown()

    preview_path = ""
    if args.preview:
        from PIL import Image
        pv = Path(args.preview).resolve()
        pv.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(out_path) as im:
            im.resize((args.width, args.height), Image.Resampling.LANCZOS).save(pv)
        preview_path = str(pv)

    ms = int((time.time() - t0) * 1000)
    res = {
        "ok": True,
        "path": str(out_path),
        "css_size": [args.width, args.height],
        "pixel_size": [args.width * args.scale, args.height * args.scale],
        "scale": args.scale,
        "overflow_count": len(check.get("issues") or []),
        "overflows": check.get("issues") or [],
        "broken_images": check.get("brokenImgs") or [],
        "preview": preview_path,
        "ms": ms,
    }
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
