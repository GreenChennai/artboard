"""动态视频阅读时长与运动质检门禁:按 --step 扫全片,查越界/阅读时长/并发运动/首尾帧。

用法:
  python scripts/check_motion.py page.html [--dur 3] [--step 0.2] [--width 1920] [--height 1080]
         [--safe 0.05] [--max-moving 3]
契约:页面暴露 window.__ab.seek(t) 或 window.render(t);window.TEXTS(t) 缺省回退 DOM 文本扫描。
阅读门禁:每条文字连续可见 >= max(1.5, cjk/4.5 + latin/15 + 1.2) 秒(到片尾仍可见者不计为过短切屏)。
输出:最后一行单行 JSON(ok, score, duration, issues, text_timelines)。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render_video_seek import SEEK_JS, open_page, page_dur  # noqa: E402

CJK = re.compile(r"[㐀-鿿豈-﫿぀-ヿ가-힯]")
LATIN = re.compile(r"[A-Za-z0-9]")

TEXTS_JS = """(t) => {
  const vw = innerWidth, vh = innerHeight;
  if (typeof window.TEXTS === 'function') { try { const r = window.TEXTS(t); if (Array.isArray(r)) return r; } catch (e) {} }
  const out = [];
  document.querySelectorAll('body *').forEach((el, idx) => {
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own) return;
    let op = 1, e = el;
    while (e && e.nodeType === 1) { const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') return; op *= +cs.opacity; e = e.parentElement; }
    if (op < 0.6) return;
    const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) return;
    out.push({ id: el.id || el.tagName.toLowerCase() + '#' + idx, text: el.textContent.trim(), x: r.left, y: r.top, w: r.width, h: r.height, opacity: op });
  });
  return out;
}"""

MOVING_JS = """() => {
  const prev = window.__cm_prev || {}, cur = {}; let moving = 0;
  document.querySelectorAll('body *').forEach((el, i) => {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    const k = el.id || i, sig = [r.left|0, r.top|0, r.width|0, r.height|0, (+cs.opacity).toFixed(2)].join(',');
    cur[k] = sig; if (prev[k] !== undefined && prev[k] !== sig && el.parentElement && !el.parentElement.__cm_mv) { moving++; el.__cm_mv = 1; }
  });
  document.querySelectorAll('body *').forEach(el => { delete el.__cm_mv; });
  window.__cm_prev = cur; return moving;
}"""

BLANK_JS = """() => document.body.innerText.trim().length"""


def emit(o):
    print(json.dumps(o, ensure_ascii=False))


def need_s(text: str) -> float:
    return max(1.5, len(CJK.findall(text)) / 4.5 + len(LATIN.findall(text)) / 15.0 + 1.2)


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="动态视频阅读时长与运动质检门禁")
    p.add_argument("html")
    p.add_argument('--dur','--duration',type=float)
    p.add_argument('--step',type=float,default=.2)
    p.add_argument('--fps',type=float);p.add_argument('--sampling',choices=['loop','hold'])
    p.add_argument('--width',type=int);p.add_argument('--height',type=int)
    p.add_argument('--allow-still',action='store_true',help='明确允许全片静止')
    p.add_argument("--safe", type=float, default=0.05, help="安全区边距占画布比例")
    p.add_argument("--max-moving", type=int, default=3, dest="max_moving")
    a = p.parse_args()
    if not os.path.isfile(a.html):
        emit({"ok": False, "error": "NOT_FOUND", "path": a.html})
        return 1
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        emit({"ok": False, "error": "NO_PLAYWRIGHT"})
        return 1
    issues, tl = [], {}
    try:
        with sync_playwright() as pw:
            import math,io
            from PIL import Image
            from render_video_seek import review_times,project_args
            project_args(a)
            if not math.isfinite(a.step) or a.step<=0: raise ValueError('BAD_STEP')
            browser, page = open_page(pw, a.html, a.width, a.height, False)
            dur = page_dur(page, a.dur)
            if dur <= 0:
                browser.close()
                emit({"ok": False, "error": "NO_DURATION", "hint": "传 --dur 或设 window.DUR"})
                return 1
            mx, my = a.width * a.safe, a.height * a.safe
            n = int(round(dur / a.step))
            oob_seen = set()
            first_blank = last_blank = False
            times=review_times(dur,a.fps,a.sampling,a.step) if a.sampling else [round(min(dur,i*a.step),4) for i in range(n+1)]
            n=len(times)-1
            signatures=set()
            for i,t in enumerate(times):
                page.evaluate(SEEK_JS, t)
                texts = page.evaluate(TEXTS_JS, t)
                moving = page.evaluate(MOVING_JS)
                if i > 0 and moving > a.max_moving:
                    issues.append({"level": "P2", "type": "CONCURRENT_MOTION", "t": t, "moving": moving})
                with Image.open(io.BytesIO(page.screenshot())) as im:
                    thumb=im.convert('RGB').resize((96,54))
                signatures.add(thumb.tobytes())
                blank=not texts and all(hi-lo<4 for lo,hi in thumb.getextrema())
                if i==0: first_blank=blank
                if i==n: last_blank=blank
                seen = set()
                for x in texts:
                    key = (x.get("id"), x.get("text", "")[:40])
                    if key in seen:
                        continue
                    seen.add(key)
                    r = tl.setdefault(key, {"id": key[0], "text": x.get("text", ""), "runs": [], "_open": None})
                    if r["_open"] is None:
                        r["_open"] = t
                    r["_last"] = t
                    if (x["x"] < mx or x["y"] < my or x["x"] + x["w"] > a.width - mx or x["y"] + x["h"] > a.height - my) and key not in oob_seen:
                        oob_seen.add(key)
                        lvl = "P0" if (x["x"] < 0 or x["y"] < 0 or x["x"] + x["w"] > a.width or x["y"] + x["h"] > a.height) else "P1"
                        issues.append({"level": lvl, "type": "OUT_OF_SAFE_AREA", "t": t, "id": key[0],
                                       "text": key[1], "bbox": [round(x["x"]), round(x["y"]), round(x["w"]), round(x["h"])]})
                for k, r in tl.items():
                    if r["_open"] is not None and k not in seen:
                        r["runs"].append([r["_open"], t])
                        r["_open"] = None
            events=page.evaluate('window.EV || []')
            # 抽样相同不能证明冻结；只在有疑问时补查编码帧，发现变化即停。
            probes=[]
            if n>0 and len(signatures)==1 and not a.allow_still:
                from render_video_seek import samples
                checked=set(times)
                for t in samples(dur,a.fps,a.sampling):
                    if t in checked: continue
                    page.evaluate(SEEK_JS,t)
                    with Image.open(io.BytesIO(page.screenshot())) as im:
                        signatures.add(im.convert('RGB').resize((96,54)).tobytes())
                    probes.append(t)
                    if len(signatures)>1: break
            browser.close()
    except Exception as e:
        emit({"ok": False, "error": "CHECK_FAILED", "detail": str(e)[:400]})
        return 1
    timelines = []
    for r in tl.values():
        tail = r["_open"] is not None
        if tail:
            r["runs"].append([r["_open"], round(dur, 4)])
        need = round(need_s(r["text"]), 2)
        best = max((b - s for s, b in r["runs"]), default=0)
        ok = best + 1e-6 >= need or tail
        if not ok:
            issues.append({"level": "P1", "type": "READ_TOO_SHORT", "id": r["id"], "text": r["text"][:40],
                           "need_s": need, "got_s": round(best, 2)})
        timelines.append({"id": r["id"], "text": r["text"][:60], "runs": r["runs"], "need_s": need,
                          "got_s": round(best, 2), "held_to_end": tail, "ok": ok})
    if n>0 and len(signatures)==1 and not a.allow_still:
        issues.append({'level':'P0','type':'FROZEN'})
    if first_blank: issues.append({'level':'P1','type':'BLANK_FIRST_FRAME','t':0})
    if last_blank: issues.append({'level':'P0','type':'BLANK_LAST_FRAME','t':times[-1]})
    w = {"P0": 30, "P1": 12, "P2": 4}
    score = max(0, 100 - sum(w.get(i["level"], 0) for i in issues))
    ok = not any(i["level"] in ("P0", "P1") for i in issues)
    emit({'ok':ok,'pass':ok,'blocking':[i for i in issues if i['level'] in ('P0','P1')], 'sampling':a.sampling or 'legacy-review','times':times,'freeze_probes':probes,'unique_frames':len(signatures), 'events':events, "score": score, "duration": dur, "step": a.step, "issues": issues, "text_timelines": timelines})
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
