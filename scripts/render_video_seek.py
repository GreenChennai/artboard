"""确定性帧级 Seek 视频渲染器:HTML 动效 → MP4/WebM/GIF/序列帧(从精确第 0 帧起,同输入同输出)。

用法:
  python scripts/render_video_seek.py page.html --out out.mp4 [--fps 30] [--width 1920] [--height 1080]
         [--dur 3] [--format mp4|webm|gif|frames] [--crf 18] [--ffmpeg <path>] [--keep-chrome]
契约:页面暴露 window.__ab.seek(t)(assets/vendor/artboard-clock.js)或 window.render(t);
      时长取 --dur > window.DUR;等待 document.fonts.ready 与 window.READY !== false。
输出:最后一行单行 JSON。无 ffmpeg 时 mp4/webm 返回 NO_FFMPEG,gif/frames 走纯 PIL。
"""

from __future__ import annotations

import argparse
import glob
import io
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

HIDE_CHROME_CSS = """
.no-record, .progress, .progress-bar, .counter, .tCur, .phases, .phase-label,
.replay, button.replay, [data-role="chrome"], [data-record="hidden"] { display: none !important; }
"""


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def _resolve_ffmpeg(c: str) -> str:
    if not c:
        return ""
    if os.path.isdir(c):
        for n in ("ffmpeg.exe", "ffmpeg", os.path.join("bin", "ffmpeg.exe"), os.path.join("bin", "ffmpeg")):
            if os.path.isfile(os.path.join(c, n)):
                return os.path.join(c, n)
        return ""
    return c if os.path.isfile(c) else ""


def find_ffmpeg(explicit: str = "") -> str:
    """显式 --ffmpeg 只认该路径(无效即返回空串,不回退);
    否则 FFMPEG_BIN/ARTBOARD_FFMPEG > config.json > PATH > 标准系统安装位置。找不到返回空串。"""
    if explicit:
        return _resolve_ffmpeg(explicit)
    from _runtime import tool
    return tool('ffmpeg')


SEEK_JS = '''async t=>{
  for (const name of ['SEEK','__SEEK__','seek','VB_SEEK']) if (typeof window[name]==='function') return await window[name](t);
  if(typeof window.__ab?.seek==='function') return await window.__ab.seek(t);
  const anims=window.__abCaptured || (window.__abCaptured=document.getAnimations());
  anims.forEach(a=>{a.pause();a.currentTime=t*1000});
  if(typeof window.render==='function' && Number.isFinite(window.DUR) && window.DUR>0) return await window.render(t);
  if(!anims.length) throw Error('缺少确定性 seek 驱动');
}'''


def frame_count(dur, fps, policy=None):
    """共享帧数契约：统一复用 `_delivery.frame_count()`（V2.3.1 7.5.3(5)）。

    - 默认采样(None) = ceil(dur*fps)（与 Kiln legacy 实测一致）；
    - loop/hold = 秒域半帧边界取整（round-half-up）。
    `scripts/_delivery.py` 是唯一实现，本模块不再保留 `round` 分支，消除
    export.py / 审片时间轴 / render_video_seek 三处取整分歧。
    """
    from _delivery import frame_count as _shared_frame_count
    try:
        return _shared_frame_count(dur, fps, policy)
    except (TypeError, ValueError):
        raise ValueError('BAD_TIMING')


def samples(dur, fps, policy=None):
    """采样时刻表：复用 `_delivery.sample_times()`，与 frame_count 同一契约。"""
    from _delivery import sample_times as _shared_sample_times
    try:
        return _shared_sample_times(dur, fps, policy)
    except (TypeError, ValueError):
        raise ValueError('BAD_TIMING')


def review_times(dur, fps, policy, step, start=0, end=None):
    import math
    if not math.isfinite(step) or step <= 0:
        raise ValueError('BAD_STEP')
    end = dur if end is None else end
    grid = [t for t in samples(dur, fps, policy) if start <= t <= end]
    if not grid:
        raise ValueError('NO_FRAME_IN_RANGE')
    stride = max(1, round(step * fps))
    return grid[::stride] + ([grid[-1]] if (len(grid)-1) % stride else [])


def project_args(a):
    import math
    from _delivery import project
    _,data=project(a.html)
    for k,default in [('width',1920),('height',1080),('fps',30),('dur',0),('sampling',None)]:
        if getattr(a,k,None) is None:
            setattr(a,k,data.get('duration' if k=='dur' else k,default))
        elif k!='sampling' and not (math.isfinite(getattr(a,k)) and getattr(a,k)>0):
            raise ValueError('BAD_TIMING')
    if not all(math.isfinite(x) and x>0 for x in [a.width,a.height,a.fps]) or not math.isfinite(a.dur) or a.dur<0: raise ValueError('BAD_TIMING')


def find_chromium() -> list[str]:
    """Playwright 自带浏览器版本不匹配时的回退候选:env > config.json > ms-playwright 其它版本 > Edge > Chrome。"""
    c = [os.environ.get("PLAYWRIGHT_CHROMIUM", ""), os.environ.get("ARTBOARD_CHROMIUM", "")]
    cfgp = os.path.join(ROOT, "config.json")
    if os.path.isfile(cfgp):
        try:
            from _config import read_config
            c.append(read_config(cfgp).get('chromium', '') or '')
        except (OSError, ValueError):
            pass
    base = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or os.path.join(
        os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "ms-playwright")
    for pat in ("chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe",
                "chromium-*/chrome-win64/chrome.exe", "chromium-*/chrome-win/chrome.exe",
                "chromium_headless_shell-*/chrome-linux/headless_shell", "chromium-*/chrome-linux/chrome"):
        c += sorted(glob.glob(os.path.join(base, pat)), reverse=True)
    c += [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
          r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
          r"C:\Program Files\Google\Chrome\Application\chrome.exe",
          "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
          shutil.which("chromium") or "", shutil.which("google-chrome") or ""]
    return [p for p in c if p and os.path.isfile(p)]


def launch_chromium(pw):
    from _runtime import discover
    browser=discover()['chromium']
    if browser['available'] or browser['source']!='auto':
        return pw.chromium.launch(executable_path=browser['path'])
    try:
        return pw.chromium.launch()
    except Exception as first:
        for exe in find_chromium():
            try:
                return pw.chromium.launch(executable_path=exe)
            except Exception:
                continue
        raise RuntimeError("NO_BROWSER: playwright 自带浏览器缺失且无可用回退"
                           "(设 PLAYWRIGHT_CHROMIUM 或跑 playwright install chromium);"
                           + str(first).splitlines()[0][:160])


def open_page(pw, html: str, w: int, h: int, keep_chrome: bool):
    browser = launch_chromium(pw)
    ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
    ctx.add_init_script("window.__seekRender = true; window.__recording = true;"
                        "window.__ab_lost = false; document.addEventListener('webglcontextlost',"
                        "() => { window.__ab_lost = true; }, true);")
    page = ctx.new_page()
    page.goto("file:///" + os.path.abspath(html).replace("\\", "/"), wait_until="load", timeout=60000)
    if not keep_chrome:
        page.add_style_tag(content=HIDE_CHROME_CSS)
    page.evaluate("() => document.fonts.ready")
    page.wait_for_function("() => window.READY !== false", timeout=15000)
    return browser, page


def page_dur(page, dur: float) -> float:
    if dur and dur > 0:
        return dur
    d = page.evaluate("() => +window.DUR || 0")
    return float(d) if d else 0.0


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="确定性帧级 Seek 视频渲染器(Playwright + ffmpeg image2pipe)")
    p.add_argument("html")
    p.add_argument("--out", default="")
    p.add_argument("--format", choices=["mp4", "webm", "gif", "frames"], default="mp4")
    p.add_argument('--fps',type=float)
    p.add_argument('--width',type=int);p.add_argument('--height',type=int)
    p.add_argument('--dur','--duration',type=float)
    p.add_argument('--sampling',choices=['loop','hold'])
    p.add_argument("--crf", type=int, default=18)
    p.add_argument("--ffmpeg", default="")
    p.add_argument("--keep-chrome", action="store_true")
    a = p.parse_args()
    try: project_args(a)
    except (TypeError,ValueError): emit({'ok':False,'error':'BAD_TIMING'});return 2

    if not os.path.isfile(a.html):
        emit({"ok": False, "error": "NOT_FOUND", "path": a.html})
        return 1
    out = a.out or os.path.splitext(a.html)[0] + ("_frames" if a.format == "frames" else "." + a.format)
    ff = ""
    if a.format in ("mp4", "webm"):
        ff = find_ffmpeg(a.ffmpeg)
        if not ff:
            emit({"ok": False, "error": "NO_FFMPEG",
                  "hint": "传 --ffmpeg / 设 FFMPEG_BIN / 配 config.json ffmpeg;或改用 --format gif|frames(纯 PIL)"})
            return 1
    lock = out + ".lock"
    # 锁内容仅供人工诊断，不能把文件中的数字当作可操作的进程。
    try:
        with open(lock, 'x') as f:
            f.write(str(os.getpid()))
    except FileExistsError:
        emit({'ok':False,'error':'LOCKED','lock':lock,'hint':'确认无渲染任务后再处理残留锁'})
        return 1

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        os.remove(lock)
        emit({"ok": False, "error": "NO_PLAYWRIGHT", "hint": "pip install playwright && playwright install chromium"})
        return 1

    t_start = time.time()
    proc = None
    frames_pil = []
    n = 0
    try:
        with sync_playwright() as pw:
            browser, page = open_page(pw, a.html, a.width, a.height, a.keep_chrome)
            dur = page_dur(page, a.dur)
            if dur <= 0:
                browser.close()
                emit({"ok": False, "error": "NO_DURATION", "hint": "传 --dur 或在页面设 window.DUR"})
                return 1
            grid = samples(dur,a.fps,a.sampling)
            if a.format in ("mp4", "webm"):
                vc = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(a.crf), "-preset", "medium",
                      "-movflags", "+faststart"] if a.format == "mp4" else \
                     ["-c:v", "libvpx-vp9", "-pix_fmt", "yuv420p", "-crf", str(a.crf), "-b:v", "0"]
                tmp_out = out + ".part." + a.format
                proc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(a.fps),
                                         "-c:v", "png", "-i", "-", *vc, "-r", str(a.fps), tmp_out],
                                        stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            elif a.format == "frames":
                os.makedirs(out, exist_ok=True)
            for i,t in enumerate(grid):
                page.evaluate(SEEK_JS, t)
                page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                if page.evaluate("() => window.__ab_lost"):
                    raise RuntimeError(f"WEBGL_CONTEXT_LOST at frame {i}")
                png = page.screenshot(clip={"x": 0, "y": 0, "width": a.width, "height": a.height})
                if proc:
                    proc.stdin.write(png)
                elif a.format == "frames":
                    with open(os.path.join(out, f"frame-{i:06d}.png"), "wb") as f:
                        f.write(png)
                else:
                    from PIL import Image
                    frames_pil.append(Image.open(io.BytesIO(png)).convert("RGB"))
                n += 1
            browser.close()
        if proc:
            proc.stdin.close()
            err = proc.stderr.read().decode("utf-8", "replace")
            if proc.wait() != 0:
                raise RuntimeError("ffmpeg 失败: " + err[-400:])
            os.replace(out + ".part." + a.format, out)
        elif a.format == "gif":
            from PIL import Image
            pal = [f.quantize(colors=255, method=Image.Quantize.MEDIANCUT) for f in frames_pil]
            pal[0].save(out, save_all=True, append_images=pal[1:], duration=int(round(1000 / a.fps)),
                        loop=0, optimize=False, disposal=1)
    except Exception as e:
        if proc:
            try:
                proc.kill()
            except Exception:
                pass
            proc.wait()
            if os.path.isfile(tmp_out): os.remove(tmp_out)
        emit({"ok": False, "error": "RENDER_FAILED", "detail": str(e)[:400], "frames": n})
        return 1
    finally:
        if os.path.exists(lock):
            os.remove(lock)
    size = (sum(os.path.getsize(f) for f in glob.glob(os.path.join(out, "*.png")))
            if a.format == "frames" else os.path.getsize(out))
    emit({"ok": True, 'sampling':a.sampling or 'legacy-grid', "out": out, "format": a.format, "frames": n, "fps": a.fps, "duration": round(n / a.fps, 3),
          "width": a.width, "height": a.height, "bytes": size, "ffmpeg": ff or None,
          "elapsed_s": round(time.time() - t_start, 2)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
