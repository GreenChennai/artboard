"""审片接触表与逐帧动作条生成器:动态 HTML → 带时间戳网格 PNG(全景)/ 高密度动作条 PNG。

用法:
  python scripts/contact_sheet.py page.html --out sheet.png [--interval 1.0] [--cols 4] [--thumb 480]
  python scripts/contact_sheet.py page.html --strip-start 0 --strip-end 1.2 --strip-step 0.2 --strip-out strip.png
契约:页面暴露 window.__ab.seek(t) 或 window.render(t);时长取 --dur > window.DUR。
输出:最后一行单行 JSON(可直接交给 tools/review-station 审阅)。
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render_video_seek import SEEK_JS, open_page, page_dur  # noqa: E402


def emit(o):
    print(json.dumps(o, ensure_ascii=False))


def grab(page, t, w, h):
    from PIL import Image
    page.evaluate(SEEK_JS, t)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    return Image.open(io.BytesIO(page.screenshot(clip={"x": 0, "y": 0, "width": w, "height": h}))).convert("RGB")


def compose(frames, cols, thumb, title):
    from PIL import Image, ImageDraw, ImageFont
    w0, h0 = frames[0][1].size
    tw, th = thumb, int(round(thumb * h0 / w0))
    pad, lab, head = 12, 28, 44
    cols = max(1, min(cols, len(frames)))
    rows = (len(frames) + cols - 1) // cols
    W = pad + cols * (tw + pad)
    H = head + rows * (th + lab + pad) + pad
    sheet = Image.new("RGB", (W, H), (18, 18, 22))
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    d.text((pad, 12), title, fill=(230, 230, 230), font=font)
    for i, (t, im) in enumerate(frames):
        r, c = divmod(i, cols)
        x, y = pad + c * (tw + pad), head + r * (th + lab + pad)
        sheet.paste(im.resize((tw, th)), (x, y))
        d.rectangle([x - 1, y - 1, x + tw, y + th], outline=(70, 70, 80))
        d.text((x, y + th + 5), f"t={t:.2f}s  #{i}", fill=(255, 200, 90), font=font)
    return sheet


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="审片接触表 + 逐帧动作条生成器(Playwright + PIL)")
    p.add_argument("html")
    p.add_argument("--out", default="", help="全景接触表 PNG")
    p.add_argument("--interval", type=float, default=1.0)
    p.add_argument("--cols", type=int, default=4)
    p.add_argument("--thumb", type=int, default=480)
    p.add_argument('--dur','--duration',type=float)
    p.add_argument('--fps',type=float);p.add_argument('--sampling',choices=['loop','hold'])
    p.add_argument('--width',type=int);p.add_argument('--height',type=int)
    p.add_argument("--strip-start", type=float, default=None, dest="ss")
    p.add_argument("--strip-end", type=float, default=None, dest="se")
    p.add_argument("--strip-step", type=float, default=0.2, dest="sstep")
    p.add_argument("--strip-out", default="", dest="sout")
    a = p.parse_args()
    if not os.path.isfile(a.html):
        emit({"ok": False, "error": "NOT_FOUND", "path": a.html})
        return 1
    import math
    if not all(math.isfinite(v) and v > 0 for v in (a.interval, a.sstep)):
        emit({"ok": False, "error": "BAD_STEP"})
        return 2
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        emit({"ok": False, "error": "NO_PLAYWRIGHT"})
        return 1
    base = os.path.splitext(a.html)[0]
    res = {"ok": True}
    try:
        with sync_playwright() as pw:
            from render_video_seek import project_args,review_times
            project_args(a)
            res['sampling']=a.sampling or 'legacy-sheet'
            browser, page = open_page(pw, a.html, a.width, a.height, False)
            dur = page_dur(page, a.dur)
            if dur <= 0:
                browser.close()
                emit({"ok": False, "error": "NO_DURATION", "hint": "传 --dur 或设 window.DUR"})
                return 1
            res["duration"] = dur
            want_strip = a.ss is not None or a.se is not None
            if a.out or not want_strip:
                if a.sampling:
                    ts = review_times(dur, a.fps, a.sampling, a.interval)
                else:
                    ts, t = [], 0.0
                    while t < dur - 1e-6:
                        ts.append(round(t, 4)); t += a.interval
                    ts.append(round(max(0, dur - 1 / 30), 4))
                frames = [(t, grab(page, t, a.width, a.height)) for t in ts]
                out = a.out or base + "_sheet.png"
                compose(frames, a.cols, a.thumb, f"{os.path.basename(a.html)}  ·  contact sheet  ·  every {a.interval:g}s").save(out)
                res["sheet"] = {"out": out, "frames": len(frames), "times": ts, "bytes": os.path.getsize(out)}
            if want_strip:
                s0 = max(0.0, a.ss or 0.0)
                s1 = min(dur, a.se if a.se is not None else dur)
                if a.sampling:
                    ts = review_times(dur, a.fps, a.sampling, a.sstep, s0, s1)
                else:
                    ts, t = [], s0
                    while t <= s1 + 1e-6:
                        ts.append(round(t, 4)); t += a.sstep
                    if not ts: raise ValueError('NO_FRAME_IN_RANGE')
                frames = [(t, grab(page, t, a.width, a.height)) for t in ts]
                sout = a.sout or base + "_strip.png"
                compose(frames, len(frames), max(160, a.thumb // 2),
                        f"action strip  {s0:g}s → {s1:g}s  step {a.sstep:g}s").save(sout)
                res["strip"] = {"out": sout, "frames": len(frames), "times": ts, "bytes": os.path.getsize(sout)}
            browser.close()
    except Exception as e:
        emit({"ok": False, "error": "SHEET_FAILED", "detail": str(e)[:400]})
        return 1
    emit(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
