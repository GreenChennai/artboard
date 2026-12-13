"""artboard 兜底导出:独立 Playwright → 静态 PNG/JPG 草稿。

仅在主路径(export.py / WPI)不可用时使用。支持:整页/锁定高度、1-4 倍分辨率、透明底。
不依赖 WPI;需要 playwright 包 + 系统 Edge/Chrome。
"""

import argparse
import http.server
import json
import os
import socket
import sys
import threading
import urllib.parse

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
from _runtime import tool
from pathlib import Path
import tempfile


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def serve(directory: str) -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(  # noqa: E731
        *a, directory=directory, **k)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{port}"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

    p = argparse.ArgumentParser(description="artboard 兜底 PNG 导出")
    p.add_argument("--source", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--scale", type=int, default=1, choices=[1, 2, 4, 8])
    p.add_argument('--jpeg-quality', type=int, default=92)
    p.add_argument("--height", type=int, default=0, help=">0 时锁定高度")
    p.add_argument("--transparent", action="store_true")
    args = p.parse_args()

    ext = Path(args.output).suffix.lower()
    if ext not in ('.png','.jpg','.jpeg') or not 1 <= args.jpeg_quality <= 100:
        emit({'ok':False,'error':'INVALID_FORMAT_OR_QUALITY'})
        return 2
    jpg = ext != '.png'
    channel = tool('chromium')
    if not channel:
        emit({"ok": False, "error": "NO_BROWSER",
              "hint": "未找到 Edge/Chrome(含用户级安装),无法渲染"})
        return 2

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # noqa: BLE001
        emit({"ok": False, "error": "NO_PLAYWRIGHT",
              "hint": "pip install playwright", "detail": str(exc)})
        return 3

    is_dir = os.path.isdir(args.source)
    srv = None
    if is_dir:
        idx = resolve_index(args.source)
        if not idx:
            emit({"ok": False, "error": "NO_INDEX_HTML",
                  "detail": args.source,
                  "hint": "源目录下没有 .html;--source 应指向项目的 src/ 目录"})
            return 2
        srv, base = serve(os.path.abspath(args.source))
        url = base + "/" + idx
    else:
        url = "file:///" + urllib.parse.quote(
            os.path.abspath(args.source).replace("\\", "/"))

    out_dir = os.path.dirname(os.path.abspath(args.output))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    # 视口高度:显式 --height > 0 优先;未给时**不能**拿宽度顶(修前写成
    # args.width:full_page 截图的高度下限就是视口高,凡是 100vh 型画布都被压成
    # 正方形——1080×1440 封面导出成 1080×1080)。未给高时按竖版海报口径 1440,
    # 非 1080×1440 类画幅(banner/square/…)务必显式传 --height。
    vp_height = args.height if args.height > 0 else 1440

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=channel, headless=True)
        try:
            ctx = browser.new_context(
                viewport={"width": args.width, "height": vp_height},
                device_scale_factor=args.scale,
            )
            page = ctx.new_page()
            page.emulate_media(reduced_motion="reduce")
            page.goto(url, wait_until="load", timeout=30000)
            try:
                page.wait_for_load_state("networkidle", timeout=3000)
            except Exception:  # noqa: BLE001
                pass
            page.evaluate("() => document.fonts ? document.fonts.ready : true")
            page.wait_for_timeout(400)

            page.wait_for_function('window.READY !== false', timeout=15000)
            image = page.screenshot(full_page=not args.height, omit_background=args.transparent and not jpg,
                                    **({'type':'jpeg','quality':args.jpeg_quality} if jpg else {'type':'png'}))
            from _delivery import validate_output
            fmt = 'JPG' if jpg else 'PNG'
            with tempfile.TemporaryDirectory(dir=out_dir) as stage:
                tmp = Path(stage)/Path(args.output).name
                tmp.write_bytes(image)
                validate_output(tmp,fmt,args.width,args.height,args.scale)
                os.replace(tmp,args.output)
            emit({'ok':True,'pass':False,'scope':'encoded-draft','format':fmt,'path':os.path.abspath(args.output),
                  'engine':'fallback:playwright','scale':args.scale})
            return 0
        except Exception as exc:  # noqa: BLE001
            emit({"ok": False, "error": type(exc).__name__, "detail": str(exc)})
            return 1
        finally:
            browser.close()
            if srv:
                srv.shutdown()


def resolve_index(directory: str) -> str | None:
    for name in ("index.html", "index.htm"):
        if os.path.isfile(os.path.join(directory, name)):
            return name
    htmls = [f for f in os.listdir(directory) if f.lower().endswith(".html")]
    return htmls[0] if htmls else None


if __name__ == "__main__":
    sys.exit(main())
