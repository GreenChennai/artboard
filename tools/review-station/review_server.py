# -*- coding: utf-8 -*-
"""审片台服务端(artboard 版)。

它解决什么
    artboard 的动效/视频卡(模式 S/V)与 MV 这类长动效,"改完看不出问题"——
    出一次片要几十秒到几分钟,而绝大多数毛病(卡点错位、元素闪、字没进场、
    字幕遮主体)看一眼逐帧就能发现。审片的本质是**起一个本地服务 + 一个网页 UI**:
      ① 静态服务工程根(影片脚本 / 音频 / 成片在同一棵树下)
      ② 浏览器拖动 MP4 做对照需要 Range 请求 → 自己实现(成片动辄 GB 级)
      ③ `?action=shot`   从**成片**按时间精确取一帧(PNG),做 预览 vs 成片 对照
      ④ `?action=render` 把当前这一段**裁成 mp4**(审片发现问题 → 一键出片段)
      ⑤ `?action=job`    查任务进度(裁切在后台进程,页面轮询它)
      ⑥ `?action=refs`   列出可作对照的成片
    意见/字幕/配置全部落盘成 JSON —— **那是给 Agent 用的接口**(见
    `references/review-loop.md`):下一轮改稿直接读文件,不用人肉转述。

用法(在**项目根**下跑;`--root` 默认取当前目录)
    python <skill>/tools/review-station/review_server.py --root <项目> --no-open
    python <skill>/tools/review-station/review_server.py --root . --port 8870
    python <skill>/tools/review-station/review_station.py --root .        # 启动器(算好 URL,可选 --stop)

目录约定(全部可用参数覆盖)
    <root>/src/…            影片本体(scaffold 产出的项目;也可指向任意含 index.html 的目录)
    <root>/export/*.mp4     成片(refs / shot / render 的数据源)
    <root>/review/          审片台运行期:意见.json / 字幕轨.json / 配置.json / 字幕导出/ / 片段/
    --work-dir 改运行期目录;--audio 指定音频;--mp4 指定成片;--fps 指定帧率

与来源工程(原 `map-studio` 之外的 MV 审片台)的差异 —— 迁移时按 artboard 口径重写过:
    1. `ROOT` 从"`__file__` 上两级"改成**显式 `--root`**(默认 cwd):artboard 项目由
       `scaffold.py` 生成,深度与"上两级"假设不一致(原包 README 必改第 1 条);
    2. 5 个落盘路径全部参数化到 `--work-dir`(必改第 3 条),不再写死 `06_成片输出/`;
    3. **双挂载**:`/__rv/*` 指工具目录、其余指工程根 —— 工具与工程不在同一棵树,
       原版"服务整个工程根"的假设不成立(这是移植里唯一不好照抄的结构性改动);
    4. `shot` / `render` 由"转调工程自带的 `tools/render.py`"改为**基于成片的 ffmpeg 出帧/切片**:
       artboard 的渲染器不支持按时间区间出片,而且"对照成片"本来只需对成片取帧;
    5. `--stop` 补 POSIX 分支(必改第 5 条);
    6. 音频不再硬编码 `Mili.mp3`:`meta` 返回探测结果,前端据此设置 `<audio>`
       (必改第 2 条);字幕候选不再写死探测顺序,统一走 `subfiles`(必改第 4 条)。

依赖:服务端**只用标准库**;只有 `shot` / `render` 需要 ffmpeg(与 artboard 其余脚本同一口径:
`config.json` 的 `ffmpeg` / `ARTBOARD_FFMPEG` / PATH,经 `scripts/_img_core.ffmpeg_path()` 取)。
"""
import argparse
from collections import deque
import hashlib
import io
import json
import math
import os
import queue
import re
import select
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import uuid
import webbrowser

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
# ffmpeg/ffprobe/taskkill 是 GUI 子系统 exe,不加这个每次调用都闪黑框
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

# ── 路径(由 main() 按参数写入;__rv 挂载点用绝对路径常量占位) ──
TOOL = os.path.dirname(os.path.abspath(__file__))          # tools/review-station
SKILL = os.path.dirname(os.path.dirname(TOOL))             # 技能根
MOUNT = "/__rv"                                            # 工具静态挂载点
PAGE = "review.html"
API = os.path.basename(os.path.abspath(__file__))          # review_server.py

ROOT = os.getcwd()          # 工程根
WORK = os.path.join(ROOT, "review")    # 审片台运行期目录
NOTES = os.path.join(WORK, "审片意见.json")
SUBS = os.path.join(WORK, "字幕轨.json")
CFG = os.path.join(WORK, "审片台配置.json")
SRT_OUT = os.path.join(WORK, "字幕导出")
SHOTS = os.path.join(WORK, "_shot")
SEGS = os.path.join(WORK, "片段")
AUDIO = ""       # 显式 --audio;空 = 自动探测
MP4 = ""         # 显式 --mp4;空 = 自动探测


class BadRequest(Exception):
    """请求体不合法 —— 写类 action 必须拒绝落盘,不能当空内容处理。"""


def kill_tree(pid):
    """强杀整棵进程树(Windows 上 Popen.kill() 只杀直接子进程)。"""
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)],
                           capture_output=True, creationflags=_NO_WINDOW)
            return
        except Exception:                               # noqa: BLE001
            pass
    for sig in ("SIGKILL", "SIGTERM"):
        try:
            os.kill(pid, getattr(signal, sig))
            return
        except Exception:                               # noqa: BLE001
            continue
FPS = 30
TITLE = ""
SUB_EXT = (".srt", ".vtt", ".ass", ".ssa")
MEDIA_EXT = (".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac", ".opus")
JOBS = {}
LOCK = threading.Lock()

# ── V2.2.8 审阅台 SSE 实时事件（线程安全广播器 + 最近 20 条环形缓冲） ──
SSE_LOCK = threading.Lock()
SSE_SUBSCRIBERS = []            # [queue.Queue]
SSE_HISTORY = deque(maxlen=20)
EVENT_SEQ = 0


def _iso_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sse_subscribe():
    q = queue.Queue(maxsize=200)
    with SSE_LOCK:
        SSE_SUBSCRIBERS.append(q)
    return q


def sse_unsubscribe(q):
    with SSE_LOCK:
        try:
            SSE_SUBSCRIBERS.remove(q)
        except ValueError:
            pass


def broadcast_event(event):
    """补齐 ts/event_id 并广播给全部 SSE 订阅者；返回 (payload, 活跃订阅者数)。"""
    global EVENT_SEQ
    payload = dict(event or {})
    if not payload.get("ts"):
        payload["ts"] = _iso_now()
    with SSE_LOCK:
        if not payload.get("event_id"):
            EVENT_SEQ += 1
            payload["event_id"] = "ev-%04d-%s" % (EVENT_SEQ, uuid.uuid4().hex[:8])
        SSE_HISTORY.append(payload)
        subs = list(SSE_SUBSCRIBERS)
    for q in subs:
        try:
            q.put_nowait(payload)
        except queue.Full:
            pass
    return payload, len(subs)


def set_paths(root, work, audio, mp4, fps, title):
    """把命令行参数落到模块级(函数式写法的代价:用一个显式入口收敛)。"""
    global ROOT, WORK, NOTES, SUBS, CFG, SRT_OUT, SHOTS, SEGS, AUDIO, MP4, FPS, TITLE
    ROOT = os.path.abspath(root)
    WORK = os.path.abspath(work or os.path.join(ROOT, "review"))
    NOTES = os.path.join(WORK, "审片意见.json")
    SUBS = os.path.join(WORK, "字幕轨.json")
    CFG = os.path.join(WORK, "审片台配置.json")
    SRT_OUT = os.path.join(WORK, "字幕导出")
    SHOTS = os.path.join(WORK, "_shot")
    SEGS = os.path.join(WORK, "片段")
    AUDIO, MP4 = audio or "", mp4 or ""
    FPS, TITLE = int(fps or 30), title or ""


def rel(p):
    try:
        return os.path.relpath(p, ROOT).replace("\\", "/")
    except ValueError:
        return p


# ── ffmpeg / ffprobe(与 artboard 其余脚本同一套配置口径) ──
def ffmpeg_exe():
    scripts = os.path.join(SKILL, "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    try:
        from _runtime import discover
        info = discover().get("ffmpeg") or {}
        if info.get("available") and info.get("path") and os.path.isfile(info["path"]):
            return info["path"]
    except Exception:
        pass
    try:
        from _img_core import ffmpeg_path      # noqa: PLC0415 — 延迟导入:自检冒烟时不依赖它
        p = ffmpeg_path()
        if p:
            return p
    except Exception:
        pass
    return shutil.which("ffmpeg") or ""


def ffprobe_exe():
    """优先 _runtime.discover()['ffmpeg'] 同目录的 ffprobe.exe（V2.3.1 7.2）。"""
    scripts = os.path.join(SKILL, "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    candidates = []
    try:
        from _runtime import discover
        info = discover().get("ffmpeg") or {}
        if info.get("available") and info.get("path"):
            exe_dir = os.path.dirname(info["path"])
            candidates.append(os.path.join(exe_dir, "ffprobe.exe" if os.name == "nt" else "ffprobe"))
    except Exception:
        pass
    exe = ffmpeg_exe()
    if exe:
        candidates.append(os.path.join(os.path.dirname(exe), "ffprobe.exe" if os.name == "nt" else "ffprobe"))
    for cand in candidates:
        if os.path.isfile(cand):
            return cand
    return shutil.which("ffprobe") or ""


def project_info():
    """项目身份：project_id + revision + name（契约 artifact_identity_v1）。"""
    scripts = os.path.join(SKILL, "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    pid = ""
    try:
        from _artifact_registry import project_id_for
        pid = project_id_for(ROOT)
    except Exception:
        pid = "proj_" + hashlib.sha256(os.path.normcase(os.path.abspath(ROOT)).encode("utf-8")).hexdigest()[:12]
    revision = 0
    name = os.path.basename(os.path.abspath(ROOT)) or "未命名"
    meta_path = os.path.join(ROOT, "project.json")
    meta = read_json(meta_path, {}) or {}
    if isinstance(meta, dict):
        try:
            revision = int(meta.get("revision", meta.get("source_revision", 0)) or 0)
        except (TypeError, ValueError):
            revision = 0
        name = str(meta.get("name") or meta.get("title") or name)
    return {"project_id": pid, "revision": revision, "name": name, "root": ROOT}


_PROBE_CACHE = {}


def _parse_rate(raw):
    try:
        text = str(raw or "").strip()
        if "/" in text:
            a, b = text.split("/", 1)
            b = float(b)
            return round(float(a) / b, 6) if b else 0.0
        return round(float(text), 6)
    except (TypeError, ValueError, ZeroDivisionError):
        return 0.0


def probe_media(path, project_id=""):
    """FFprobe 真实媒体信息：帧率/时间基/起始时间/时长/VFR PTS 列表。"""
    ap = os.path.abspath(path)
    try:
        st = os.stat(ap)
        cache_key = (ap, st.st_size, int(st.st_mtime))
    except OSError:
        st = None
        cache_key = None
    if cache_key and cache_key in _PROBE_CACHE:
        cached = dict(_PROBE_CACHE[cache_key])
        cached["project_id"] = project_id
        return cached
    relp = rel(ap)
    media_id = "med_" + hashlib.sha1((str(project_id) + ":" + relp).encode("utf-8")).hexdigest()[:12]
    info = {
        "media_id": media_id, "project_id": project_id, "name": os.path.basename(ap),
        "rel": relp, "url": _url(ap), "size": st.st_size if st else 0,
        "mtime": int(st.st_mtime) if st else 0,
        "duration": 0.0, "fps": float(FPS), "r_frame_rate": "", "avg_frame_rate": "",
        "time_base": "", "start_time": 0.0, "vfr": False, "frame_count": 0,
        "frame_times": [], "video_codec": "", "audio_codec": "", "width": 0, "height": 0,
        "has_audio": False, "probe_source": "none",
    }
    pb = ffprobe_exe()
    if pb and os.path.isfile(ap):
        try:
            r = subprocess.run(
                [pb, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", ap],
                capture_output=True, timeout=60, encoding="utf-8", errors="replace",
                creationflags=_NO_WINDOW)
            data = json.loads(r.stdout or "{}") if r.stdout else {}
            fmt = data.get("format") or {}
            streams = data.get("streams") or []
            vstream = next((s for s in streams if s.get("codec_type") == "video"), {})
            astream = next((s for s in streams if s.get("codec_type") == "audio"), None)
            info["probe_source"] = "ffprobe"
            info["duration"] = round(float(fmt.get("duration") or 0), 6)
            info["start_time"] = round(float(fmt.get("start_time") or 0), 6)
            info["r_frame_rate"] = str(vstream.get("r_frame_rate") or "")
            info["avg_frame_rate"] = str(vstream.get("avg_frame_rate") or "")
            info["time_base"] = str(vstream.get("time_base") or "")
            info["video_codec"] = str(vstream.get("codec_name") or "")
            info["width"] = int(vstream.get("width") or 0)
            info["height"] = int(vstream.get("height") or 0)
            info["has_audio"] = bool(astream)
            info["audio_codec"] = str((astream or {}).get("codec_name") or "")
            r_fps = _parse_rate(info["r_frame_rate"])
            a_fps = _parse_rate(info["avg_frame_rate"])
            info["fps"] = round(a_fps or r_fps or float(FPS), 6)
            # 逐帧 PTS（变帧率按真实 PTS 定位）
            r2 = subprocess.run(
                [pb, "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time",
                 "-of", "csv=p=0", ap],
                capture_output=True, timeout=90, encoding="utf-8", errors="replace",
                creationflags=_NO_WINDOW)
            pts = []
            for line in (r2.stdout or "").splitlines():
                line = line.strip().strip(",")
                if not line or line == "N/A":
                    continue
                try:
                    pts.append(round(float(line), 6))
                except ValueError:
                    continue
            pts.sort()
            info["frame_times"] = pts[:60000]
            info["frame_count"] = len(pts)
            if len(pts) >= 3:
                deltas = [pts[i + 1] - pts[i] for i in range(min(len(pts) - 1, 500))]
                positive = sorted(d for d in deltas if d > 1e-6)
                if positive:
                    med = positive[len(positive) // 2]
                    tol = max(0.002, med * 0.12)
                    info["vfr"] = any(abs(d - med) > tol for d in positive) or (a_fps > 0 and r_fps > 0 and abs(a_fps - r_fps) > 0.05)
            if not info["duration"] and pts:
                info["duration"] = round(pts[-1], 6)
        except Exception:
            info["probe_source"] = "ffprobe_error"
    elif os.path.isfile(ap):
        info["duration"] = probe_duration(ap)
    if cache_key:
        _PROBE_CACHE[cache_key] = dict(info)
    return info


def find_media():
    pinfo = project_info()
    pid = pinfo["project_id"]
    out = []
    for p in find_mp4s():
        item = probe_media(p, pid)
        item["revision"] = pinfo["revision"]
        out.append(item)
    return out


def probe_duration(path):
    """成片时长(秒);取不到返回 0(页面会自己按影片时长兜底)。"""
    pb = ffprobe_exe()
    if not (pb and path and os.path.isfile(path)):
        return 0.0
    try:
        r = subprocess.run([pb, "-v", "error", "-show_entries", "format=duration",
                           "-of", "csv=p=0", path],
                          capture_output=True, text=True, timeout=30,
                          encoding="utf-8", errors="replace",
                          creationflags=_NO_WINDOW)
        return float((r.stdout or "0").strip() or 0)
    except Exception:
        return 0.0


def _scan(names, dirs, depth=3):
    """在 dirs 下按扩展名找文件(限深,不进 node_modules/.git);按 mtime 新→旧。"""
    hits = []
    for d in dirs:
        if not d or not os.path.isdir(d):
            continue
        base_depth = d.rstrip("\\/").count(os.sep)
        for cur, subdirs, files in os.walk(d):
            subdirs[:] = [s for s in subdirs
                          if not s.startswith((".", "_")) and s != "node_modules"]
            if cur.count(os.sep) - base_depth >= depth:
                subdirs[:] = []
            for fn in files:
                low = fn.lower()
                if ".part." in low or low.endswith(".part.mp4"):
                    continue
                if low.endswith(tuple(names)):
                    hits.append(os.path.join(cur, fn))
    hits.sort(key=lambda p: -os.path.getmtime(p))
    return hits


def find_audio():
    if AUDIO:
        return AUDIO if os.path.isfile(AUDIO) else ""
    hits = _scan(MEDIA_EXT, [os.path.join(ROOT, "src"), os.path.join(ROOT, "assets"),
                             os.path.join(ROOT, "audio"), ROOT], depth=3)
    return hits[0] if hits else ""


def find_mp4s():
    """可作对照的成片:export/ 与运行期目录下的 mp4(按体积降序)。

    ⚠️ 必须排除工具自己吐出的东西(`片段/`、`字幕导出/`、`_shot/`):审片台把裁好的
    片段也落在 WORK 下,`primary_mp4()` 又取体积最大的那个 —— 点几次「渲染此段」
    之后,数据源会悄悄变成某个片段,取帧与对照全错。`_scan` 只跳过 `.`/`_` 开头的
    目录,而「片段」「字幕导出」是中文名,躲不过去。
    """
    junk = (os.path.abspath(SEGS), os.path.abspath(SRT_OUT), os.path.abspath(SHOTS))
    hits = [p for p in
            _scan([".mp4"], [os.path.join(ROOT, "export"), WORK, os.path.join(ROOT, "dist")],
                  depth=2)
            if not any(os.path.abspath(p).startswith(j + os.sep) for j in junk)]
    hits.sort(key=lambda p: -os.path.getsize(p))
    if MP4 and os.path.isfile(MP4):
        hits = [MP4] + [p for p in hits if os.path.abspath(p) != os.path.abspath(MP4)]
    return hits


def primary_mp4():
    if MP4 and os.path.isfile(MP4):
        return MP4
    hits = find_mp4s()
    return hits[0] if hits else ""


def _url(p):
    """本地文件 → 页面可用 URL(工程根内用根相对;工具目录用 /__rv)。"""
    ap = os.path.abspath(p)
    if ap.startswith(os.path.abspath(TOOL) + os.sep):
        return MOUNT + "/" + urllib.parse.quote(os.path.relpath(ap, TOOL).replace("\\", "/"))
    if ap.startswith(os.path.abspath(ROOT) + os.sep):
        return "/" + urllib.parse.quote(os.path.relpath(ap, ROOT).replace("\\", "/"))
    return ""


# ── 落盘(原子替换;临时名唯一) ──
_WRITE_LOCK = threading.Lock()


def atomic_write(path, text):
    """原子写:同目录**唯一**临时名 → os.replace。

    ⚠️ 临时名必须唯一(来源工程的实测教训):服务是多线程的,前端一次编辑可能连发两次
    保存,固定临时名会让两个线程互相 `os.replace` 撞 EINVAL/找不到文件,用户看到"保存失败"。
    """
    with _WRITE_LOCK:
        d = os.path.dirname(path) or "."
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=d)
        try:
            with io.open(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            os.replace(tmp, path)
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
    return rel(path)


def read_json(path, default=None):
    """读 JSON;坏文件当空(不让页面白屏)。"""
    try:
        with io.open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def notes_load():
    if not os.path.isfile(NOTES):
        return [], rel(NOTES)
    d = read_json(NOTES)
    if d is None:
        return [], "意见文件读不出来(坏 JSON?):%s" % rel(NOTES)
    return (d or {}).get("notes", []), rel(NOTES)


def notes_save(notes, bindings=None):
    pinfo = project_info()
    data = {"film": TITLE or os.path.basename(ROOT),
            "note": "审片台导出的修改意见。t0/t1 单位秒;t1==t0 表示时间点;"
                    "el 是元素拾取器抓到的画布坐标与外观。给 Agent 读的就是这份文件。",
            "project_id": pinfo["project_id"], "revision": pinfo["revision"],
            "bindings": bindings or {"project_id": pinfo["project_id"], "revision": pinfo["revision"]},
            "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
            "notes": notes}
    return atomic_write(NOTES, json.dumps(data, ensure_ascii=False, indent=2))


def subs_load():
    """字幕轨存档;没有则 None(前端回落到影片自带的歌词层)。"""
    if not os.path.isfile(SUBS):
        return None, rel(SUBS)
    d = read_json(SUBS)
    if d is None:
        return None, "字幕轨读不出来(坏 JSON?)"
    return d, rel(SUBS)


# ─────────────── 带 Range 的静态服务(双挂载) ───────────────
class Handler(__import__("http.server", fromlist=["SimpleHTTPRequestHandler"]).SimpleHTTPRequestHandler):
    def translate_path(self, path):
        """URL 路径 → 本地文件。

        ⚠️ 三个坑(前两个来自来源工程):
          ① `urlparse` 会把最后一段 `;` 之后当 **params** 切掉(`a.mp3;b` → `a.mp3`),
             必须用 **urlsplit**;
          ② 不能对 URL 路径调 `os.path.normpath` —— Windows 的 ntpath 会把分号当分隔符;
          ③ 新增:`/__rv/*` 指工具目录,其余指工程根(工具与工程不同树)。
        """
        p = urllib.parse.unquote(urllib.parse.urlsplit(path).path)
        base = TOOL if p == MOUNT or p.startswith(MOUNT + "/") else ROOT
        if base is TOOL:
            p = p[len(MOUNT):]
        parts = []
        for seg in p.replace("\\", "/").split("/"):
            if not seg or seg in (".", ".."):
                continue
            parts.append(seg)
        return os.path.join(base, *parts)

    def end_headers(self):
        """所有响应 no-store:审片台是开发工具,改完文件刷新就必须生效。
        SSE 长连接自行设置 Cache-Control: no-cache 与逐条 flush，不走 no-store。"""
        if not getattr(self, "_skip_default_headers", False):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
        super().end_headers()

    def log_message(self, fmt, *a):          # 静音访问日志
        pass

    # ---- V2.2.8 SSE：GET /api/events ----
    def serve_events(self):
        """Server-Sent Events 长连接：: connected → agent 事件 → 15s keepalive。"""
        q = sse_subscribe()
        try:
            self.protocol_version = "HTTP/1.1"
            self._skip_default_headers = True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            self.wfile.write(b": connected\n\n")
            self.wfile.flush()
            last_write = time.monotonic()
            conn = self.connection
            while True:
                try:
                    ev = q.get(timeout=0.5)
                except queue.Empty:
                    # 客户端断开探测（select + MSG_PEEK，避免等下一次写才清理订阅者）
                    try:
                        r, _, _ = select.select([conn], [], [], 0)
                        if r:
                            peek = conn.recv(1, getattr(socket, "MSG_PEEK", 2))
                            if peek == b"":
                                break
                    except Exception:  # noqa: BLE001
                        pass
                    if time.monotonic() - last_write >= 15.0:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
                        last_write = time.monotonic()
                    continue
                if ev is None:
                    break
                line = "event: agent\ndata: " + json.dumps(ev, ensure_ascii=False, separators=(",", ":")) + "\n\n"
                self.wfile.write(line.encode("utf-8"))
                self.wfile.flush()
                last_write = time.monotonic()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError, ValueError):
            pass
        finally:
            sse_unsubscribe(q)
            self.close_connection = True
        return None

    # ---- Range:Chrome 的 <video> 拖动必须要 ----
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        if (u.path.rstrip("/") or "/") == "/api/events":
            try:
                return self.serve_events()
            except Exception as e:                      # noqa: BLE001
                print("[review] SSE 异常:\n" + traceback.format_exc())
                return None
        if os.path.basename(u.path) == API:
            try:
                return self.api(u, "GET")
            except Exception as e:                      # noqa: BLE001
                print("[review] 未捕获异常:\n" + traceback.format_exc())
                try:
                    return self.j({"ok": False, "error": "%s" % e})
                except Exception:
                    return self.send_error(500)
        rng = self.headers.get("Range")
        if not rng:
            return super().do_GET()
        fs = self.translate_path(u.path)
        if not os.path.isfile(fs):
            return super().do_GET()
        m = re.match(r"bytes=(\d*)-(\d*)\s*$", rng.strip())
        if not m:
            return super().do_GET()
        if "," in rng:
            # 多段 Range 本工具不支持;按整文件 200 回(单段 206 会让客户端
            # 以为拿到了全部区间,拼出坏文件)
            return super().do_GET()
        size = os.path.getsize(fs)
        g1, g2 = m.group(1), m.group(2)
        # `bytes=-N` 是**后缀**区间(末 N 字节),不是 `bytes=0-N`
        if not g1:
            if not g2:
                return self.send_error(416)
            a, b = max(0, size - int(g2)), size - 1
        else:
            a = int(g1)
            b = int(g2) if g2 else size - 1
        a, b = max(0, a), min(size - 1, b)
        if a > b:
            self.send_response(416)
            self.send_header("Content-Range", "bytes */%d" % size)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(fs))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", "bytes %d-%d/%d" % (a, b, size))
        self.send_header("Content-Length", str(b - a + 1))
        self.end_headers()
        with open(fs, "rb") as f:
            f.seek(a)
            left = b - a + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except Exception:               # noqa: BLE001
                    return
                left -= len(chunk)

    # ---- POST 也走 API ----
    def do_POST(self):
        u = urllib.parse.urlsplit(self.path)
        path = (u.path.rstrip("/") or "/")
        if path == "/api/agent-event":
            try:
                return self.api_agent_event()
            except Exception as e:                      # noqa: BLE001
                print("[review] agent-event 异常:\n" + traceback.format_exc())
                return self.j({"ok": False, "error": "%s" % e})
        if path == "/api/agent-action":
            try:
                return self.api_agent_action()
            except Exception as e:                      # noqa: BLE001
                print("[review] agent-action 异常:\n" + traceback.format_exc())
                return self.j({"ok": False, "error": "%s" % e})
        if os.path.basename(u.path) != API:
            return self.send_error(405)
        try:
            return self.api(u, "POST")
        except Exception as e:                          # noqa: BLE001
            # 顶层兜底:抛出去连接会被直接关掉,浏览器只看到 "Failed to fetch",看不到原因
            tb = traceback.format_exc()
            print("[review] 未捕获异常:\n" + tb)
            try:
                return self.j({"ok": False, "error": "%s" % e, "tb": tb[-800:]})
            except Exception:
                return self.send_error(500)

    def read_json(self):
        """读请求体。**解析失败必须报错,不能返回 `{}`** —— 返回 `{}` 会让
        notes/subs/config 的 POST 把它当"用户要存空内容",静默清空已落盘的
        审片意见(Content-Length 与实际长度不符、代理截断、浏览器崩一下就会
        触发,且不可恢复)。空 body 才是合法的 `{}`。"""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except Exception:                               # noqa: BLE001
            n = 0
        if n <= 0:
            return {}
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except Exception as e:                          # noqa: BLE001
            msg = "[review] 请求体不是合法 JSON(%d 字节):%s" % (n, e)
            print(msg)
            raise BadRequest(msg)

    def read_json_or_400(self):
        """给写类 action 用:坏 body 直接 400 拒写,绝不落盘。返回 (obj, status)，
        status 非 None 时调用方必须原样 return。"""
        try:
            return self.read_json(), None
        except BadRequest as e:
            return self.j({"ok": False, "error": "BAD_JSON", "detail": str(e),
                           "hint": "请求体被截断或不是 JSON;**没有写入任何文件**。"},
                          400), 400

    # ---- API ----
    def api(self, u, method):
        q = urllib.parse.parse_qs(u.query)
        act = (q.get("action") or [""])[0]
        try:
            if act == "ping":
                return self.j({"ok": True, "pong": True, "root": ROOT, "work": WORK})
            if act == "meta":
                return self.j(self.meta())
            if act == "refs":
                return self.j({"ok": True, "refs": [_url(p) for p in find_mp4s()]})
            if act == "subfiles":
                return self.j({"ok": True, "files": list_subfiles()})
            if act == "shot":
                return self.shot(float((q.get("t") or ["0"])[0]), (q.get("media_id") or [""])[0])
            if act == "subs" and method == "GET":
                data, where = subs_load()
                return self.j({"ok": True, "data": data, "file": where})
            if act == "subs" and method == "POST":
                body, bad = self.read_json_or_400()
                if bad:
                    return
                try:
                    where = atomic_write(SUBS, json.dumps(body, ensure_ascii=False, indent=2))
                except Exception as e:                  # noqa: BLE001
                    return self.j({"ok": False, "error": "%s" % e})
                print("[review] 字幕轨已保存 -> %s(%d 段)"
                      % (where, len(body.get("lines") or [])))
                return self.j({"ok": True, "file": where, "n": len(body.get("lines") or [])})
            if act == "config" and method == "GET":
                return self.j({"ok": True, "data": read_json(CFG, {}) or {}, "file": rel(CFG)})
            if act == "config" and method == "POST":
                body, bad = self.read_json_or_400()
                if bad:
                    return
                try:
                    where = atomic_write(CFG, json.dumps(body, ensure_ascii=False, indent=2))
                except Exception as e:                  # noqa: BLE001
                    return self.j({"ok": False, "error": "%s" % e})
                print("[review] 审片台配置已保存 -> %s" % where)
                return self.j({"ok": True, "file": where})
            if act == "srt" and method == "POST":
                return self.save_srt()
            if act == "notes" and method == "GET":
                ns, where = notes_load()
                return self.j({"ok": True, "notes": ns, "file": where})
            if act == "notes" and method == "POST":
                body, bad = self.read_json_or_400()
                if bad:
                    return
                try:
                    where = notes_save(body.get("notes") or [], body.get("bindings"))
                except Exception as e:                  # noqa: BLE001
                    tb = traceback.format_exc()
                    print("[review] 意见保存失败:\n" + tb)
                    return self.j({"ok": False, "error": "%s" % e, "tb": tb[-900:]})
                print("[review] 意见已落盘 -> %s" % where)
                return self.j({"ok": True, "file": where, "n": len(body.get("notes") or []),
                               "bindings": body.get("bindings") or {}})
            if act == "job":
                return self.j(job((q.get("id") or [""])[0]))
            if act == "render" and method == "POST":
                body = self.read_json()
                return self.j(start(body))
            return self.j({"ok": False, "error": "unknown action: %s" % act})
        except Exception as e:                          # noqa: BLE001
            return self.j({"ok": False, "error": "%s: %s" % (type(e).__name__, e)})

    # ---- V2.2.8 智能体事件与审阅动作 ----
    def api_agent_event(self):
        """POST /api/agent-event：补齐 ts/event_id 并广播给全部 SSE 订阅者。"""
        body, bad = self.read_json_or_400()
        if bad:
            return
        if not isinstance(body, dict):
            return self.j({"ok": False, "error": "BAD_JSON",
                           "hint": "请求体须为 JSON 对象"}, 400)
        ev = dict(body)
        defaults = {"project": ROOT, "target_id": "", "action": "", "revision": None,
                    "summary": "", "diff_summary": ""}
        for k, v in defaults.items():
            if k not in ev or ev.get(k) is None and k != "revision":
                ev[k] = v
        payload, n = broadcast_event(ev)
        return self.j({"ok": True, "subscribers": n, "event": payload,
                       "event_id": payload.get("event_id")})

    def api_agent_action(self):
        """POST /api/agent-action：keep（广播确认事件）/ undo（调用 patch.py undo 并广播）。"""
        body, bad = self.read_json_or_400()
        if bad:
            return
        if not isinstance(body, dict):
            return self.j({"ok": False, "error": "BAD_JSON",
                           "hint": "请求体须为 JSON 对象"}, 400)
        action = str(body.get("action") or "").strip().lower()
        if action not in ("keep", "undo"):
            return self.j({"ok": False, "error": "BAD_ACTION", "action": action,
                           "hint": "action 须为 keep 或 undo"}, 400)
        raw_project = body.get("project") or ""
        if raw_project:
            project = raw_project if os.path.isabs(raw_project) else os.path.abspath(os.path.join(ROOT, raw_project))
        else:
            project = ROOT
        target_id = str(body.get("target_id") or "")
        if action == "keep":
            ev = {
                "project": project, "target_id": target_id, "action": "keep",
                "revision": body.get("revision"), "summary": body.get("summary") or "保留当前版本",
                "diff_summary": body.get("diff_summary") or "Keep：确认保留当前修订",
            }
            if body.get("event_id"):
                ev["ref_event_id"] = body.get("event_id")
            payload, n = broadcast_event(ev)
            print("[review] agent-action keep -> %s" % payload.get("event_id"))
            return self.j({"ok": True, "action": "keep", "receipt": {"ok": True, "action": "keep",
                                                                   "event_id": payload.get("event_id")},
                           "event": payload, "subscribers": n})

        # undo → 调用 scripts/patch.py undo <project> --steps <N>
        try:
            steps = int(body.get("steps") or 1)
        except (TypeError, ValueError):
            return self.j({"ok": False, "error": "BAD_STEPS",
                           "hint": "steps 须为正整数"}, 400)
        if steps < 1:
            return self.j({"ok": False, "error": "BAD_STEPS",
                           "hint": "steps 须为正整数"}, 400)
        script = os.path.join(SKILL, "scripts", "patch.py")
        if not os.path.isfile(script):
            return self.j({"ok": False, "action": "undo", "error": "PATCH_SCRIPT_MISSING",
                           "detail": script})
        cmd = [sys.executable, script, "undo", "--project", project, "--steps", str(steps), "--brief"]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=60, creationflags=_NO_WINDOW,
                                  env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        except subprocess.TimeoutExpired:
            return self.j({"ok": False, "action": "undo", "error": "PATCH_TIMEOUT",
                           "project": project, "steps": steps})
        receipt = {}
        for line in reversed((proc.stdout or "").strip().splitlines()):
            line = line.strip()
            if line.startswith("{"):
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        receipt = obj
                        break
                except ValueError:
                    continue
        if not receipt:
            return self.j({"ok": False, "action": "undo", "error": "PATCH_FAILED",
                           "project": project, "steps": steps, "returncode": proc.returncode,
                           "stderr": (proc.stderr or "")[-500:],
                           "stdout": (proc.stdout or "")[-500:]})
        ok = bool(receipt.get("ok"))
        if ok:
            summary = "撤销 %d 步：rev %s → %s" % (
                steps, receipt.get("previousRevision", "?"), receipt.get("revision", "?"))
        else:
            summary = "撤销失败：%s" % (receipt.get("error") or "UNDO_FAILED")
        ev = {
            "project": project, "target_id": target_id, "action": "undo",
            "revision": receipt.get("revision"), "summary": summary,
            "diff_summary": ("restoredFrom=%s; html=%s" % (receipt.get("restoredFrom", ""),
                                                            receipt.get("htmlPath", ""))) if ok
                            else str(receipt.get("error") or "UNDO_FAILED"),
        }
        if body.get("event_id"):
            ev["ref_event_id"] = body.get("event_id")
        payload, n = broadcast_event(ev)
        resp = {"ok": ok, "action": "undo", "project": project, "steps": steps,
                "receipt": receipt, "event": payload, "subscribers": n}
        if not ok:
            resp["error"] = receipt.get("error") or "UNDO_FAILED"
            resp["returncode"] = proc.returncode
        else:
            print("[review] agent-action undo ok -> rev %s (%s)" % (receipt.get("revision"), payload.get("event_id")))
        return self.j(resp)

    # ---- 各 action 的实现 ----
    def meta(self):
        """影片元信息 + 媒体身份 + 动效能力（V2.3.1 E1）。"""
        audio = find_audio()
        pinfo = project_info()
        media = find_media()
        mp4 = primary_mp4()
        dur = media[0]["duration"] if media else probe_duration(mp4)
        src_dir = os.path.join(ROOT, "src")
        html_entry_path = ""
        for cand in (os.path.join(src_dir, "index.html"), os.path.join(ROOT, "index.html")):
            if os.path.isfile(cand):
                html_entry_path = cand
                break
        has_film_css = os.path.isfile(os.path.join(src_dir, "film.css"))
        has_engine_js = os.path.isfile(os.path.join(src_dir, "engine.js"))
        film_scripts = []
        for name in ("data.js", "data_girl.js", "engine.js", "kit.js", "kit2.js",
                     "mathfx.js", "scenes.js", "scenes2.js", "seams.js", "main.js"):
            if os.path.isfile(os.path.join(src_dir, name)):
                film_scripts.append(name)
        film_ui = bool(has_film_css and has_engine_js and "main.js" in film_scripts)
        seek_candidate = False
        if html_entry_path:
            try:
                blob = open(html_entry_path, encoding="utf-8", errors="replace").read(400000)
                for name in film_scripts:
                    try:
                        blob += open(os.path.join(src_dir, name), encoding="utf-8", errors="replace").read(400000)
                    except OSError:
                        pass
                seek_candidate = bool(re.search(
                    r"\bwindow\.SEEK\s*=|function\s+SEEK\s*\(|__ab\.seek|artboard-clock|window\.render\s*=",
                    blob))
            except OSError:
                seek_candidate = False
        project_meta = read_json(os.path.join(ROOT, "project.json"), {}) or {}
        has_video = bool(media)
        if has_video and seek_candidate:
            mode = "mixed"
        elif has_video:
            mode = "video"
        elif seek_candidate:
            mode = "animation"
        else:
            mode = "static"
        return {"ok": True, "root": ROOT, "work": WORK,
                "title": TITLE or pinfo["name"] or "未命名",
                "project": pinfo,
                "project_id": pinfo["project_id"],
                "revision": pinfo["revision"],
                "mode": mode,
                "media": media,
                "html": {
                    "entry": _url(html_entry_path) if html_entry_path else "",
                    "entry_rel": rel(html_entry_path) if html_entry_path else "",
                    "has_index_html": bool(html_entry_path),
                    "has_film_css": has_film_css,
                    "has_engine_js": has_engine_js,
                    "film_ui": film_ui,
                    "film_scripts": film_scripts if film_ui else [],
                    "seek_candidate": seek_candidate,
                    "duration": float(project_meta.get("duration") or 0) if isinstance(project_meta, dict) else 0,
                    "fps": float(project_meta.get("fps") or FPS) if isinstance(project_meta, dict) else float(FPS),
                    "width": int(project_meta.get("width") or 1920) if isinstance(project_meta, dict) else 1920,
                    "height": int(project_meta.get("height") or 1080) if isinstance(project_meta, dict) else 1080,
                    "sampling": project_meta.get("sampling") if isinstance(project_meta, dict) else None,
                },
                "project_meta": project_meta if isinstance(project_meta, dict) else {},
                "media_id": media[0]["media_id"] if media else "",
                "fps": FPS,
                "dur": dur,
                "audio": _url(audio) if audio else "",
                "audio_name": os.path.basename(audio) if audio else "",
                "mp4": _url(mp4) if mp4 else "",
                "mp4_name": os.path.basename(mp4) if mp4 else "",
                "refs": [m["url"] for m in media],
                "page": MOUNT + "/" + PAGE,
                "ffmpeg": bool(ffmpeg_exe()),
                "ffprobe": ffprobe_exe(),
                "hint": ("" if audio else "未探测到音频(--audio 可显式指定);"
                         "无水印/无音频不影响逐帧审片")
                        + ("" if mp4 else ";未探测到成片(export/*.mp4),'成片对照'页签将为空")}

    def save_srt(self):
        body = self.read_json()
        text = body.get("srt") or ""
        try:
            dur = float(body.get("dur") or 0)
        except Exception:                               # noqa: BLE001
            dur = 0
        clipped = dropped = 0
        if dur > 0:
            # 字幕允许排到片长之外,但导出**以实际片长为准**:结束时间截到 dur,
            # 整条落在片长之外的丢弃(来源工程铁律⑰)。
            text, clipped, dropped = clip_srt(text, dur)
        name = os.path.basename((body.get("name") or "").strip() or "字幕.srt")
        name = name.replace("/", "_").replace("\\", "_")
        if not name.lower().endswith(SUB_EXT):
            name += ".srt"
        try:
            where = atomic_write(os.path.join(SRT_OUT, name), text)
        except Exception as e:                          # noqa: BLE001
            return self.j({"ok": False, "error": "%s" % e})
        print("[review] 字幕已写出 -> %s%s" % (
            where, ("(按片长 %.3fs 裁剪:截断 %d / 丢弃 %d)" % (dur, clipped, dropped)) if dur else ""))
        return self.j({"ok": True, "file": where, "clipped": clipped,
                       "dropped": dropped, "dur": dur})

    def j(self, obj, status=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def shot(self, t, media_id=""):
        """从成片按时间取一帧(PNG)。可选 media_id 严格绑定所选媒体。"""
        mp4 = ""
        if media_id:
            hit = next((m for m in find_media() if m["media_id"] == media_id), None)
            if not hit:
                return self.j({"ok": False, "error": "UNKNOWN_MEDIA", "media_id": media_id})
            mp4 = os.path.join(ROOT, hit["rel"])
        if not mp4:
            mp4 = primary_mp4()
        if not mp4:
            return self.j({"ok": False, "error": "NO_MP4",
                           "hint": "没找到成片(export/*.mp4);先用 export.py 出片,"
                                   "或直接用页面里的实时预览逐帧看"})
        exe = ffmpeg_exe()
        if not exe:
            return self.j({"ok": False, "error": "NO_FFMPEG",
                           "hint": "配置 config.json 的 ffmpeg 或设 ARTBOARD_FFMPEG"})
        os.makedirs(SHOTS, exist_ok=True)
        # 缓存键带 mtime **秒 + 字节数**:只按秒的话,同一秒内重导成片会命中旧 PNG。
        st = os.stat(mp4)
        stamp = "%d_%d_%07.3f" % (int(st.st_mtime), st.st_size, t)
        png = os.path.join(SHOTS, "f%s.png" % stamp)
        if not os.path.exists(png):
            cmd = [exe, "-y", "-v", "error", "-ss", "%.3f" % max(0.0, t), "-i", mp4,
                   "-frames:v", "1", "-f", "image2", png]
            r = subprocess.run(cmd, capture_output=True, timeout=180,
                               encoding="utf-8", errors="replace",
                               creationflags=_NO_WINDOW)
            if not os.path.exists(png) or os.path.getsize(png) == 0:
                # ffmpeg 中途失败会留下 0 字节文件:不删掉的话,之后永远命中这张坏图
                try:
                    os.remove(png)
                except OSError:
                    pass
                return self.j({"ok": False, "error": "SHOT_FAILED",
                               "detail": (r.stderr or "")[-300:]})
        with open(png, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Shot-File", rel(png))
        self.end_headers()
        self.wfile.write(data)


SUB_TIME = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*"
                      r"(\d+):(\d+):(\d+)[,.](\d+)")


def _tc(x):
    """秒 → SRT 时间码(毫秒四舍五入,别留 3.9995 这种尾巴)。"""
    ms = int(round(x * 1000))
    h, ms = divmod(ms, 3600000)
    mnt, ms = divmod(ms, 60000)
    sec, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d,%03d" % (h, mnt, sec, ms)


def clip_srt(text, dur):
    """按片长裁剪 SRT:结束时间截到 dur,整条在片长之外的丢弃。
    返回 (新文本, 被截断条数, 被丢弃条数)。WEBVTT/NOTE 头部原样保留。"""
    blocks = re.split(r"\n\s*\n",
                      text.replace("\r\n", "\n").replace("\r", "\n").strip())
    cues, raws = [], []
    clipped = dropped = 0
    for b in blocks:
        lines = [x for x in b.split("\n") if x.strip() != ""]
        if not lines:
            continue
        hi = 0 if "-->" in lines[0] else (1 if len(lines) > 1 else 0)
        head = lines[hi] if hi < len(lines) else ""
        m = SUB_TIME.search(head)
        if not m:
            # 看着像字幕块(有序号行或 -->)却解析不出时间 → 坏条目,丢掉;
            # 否则它会被原样保留又被重新编号,产出编号重复的坏 SRT
            if re.match(r"^\s*\d+\s*$", lines[0]) or "-->" in b:
                dropped += 1
                continue
            raws.append("\n".join(lines))
            continue
        g = [int(x) for x in m.groups()]
        t0 = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0
        t1 = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0
        if t0 >= dur - 1e-6:
            dropped += 1
            continue
        if t1 > dur:
            t1 = dur
            clipped += 1
        cues.append("\n".join([_tc(t0) + " --> " + _tc(t1)] + lines[hi + 1:]))
    out = list(raws)
    for k, b in enumerate(cues, 1):
        if out:
            out.append("")
        out.append(str(k))
        out.append(b)
    return "\n".join(out) + "\n", clipped, dropped


def list_subfiles():
    """可编辑的字幕候选:工程里所有字幕文件(不写死探测顺序——原版 README 必改第 4 条)。"""
    hits = [p for p in
            _scan(SUB_EXT, [WORK, os.path.join(ROOT, "export"),
                            os.path.join(ROOT, "src"), ROOT], depth=3)
            if not os.path.abspath(p).startswith(os.path.abspath(SRT_OUT) + os.sep)]
    return [{"name": os.path.basename(p), "path": rel(p), "size": os.path.getsize(p),
             "mtime": int(os.path.getmtime(p)), "url": _url(p)}
            for p in hits if _url(p)]


# ─────────────── 裁片段(后台任务) ───────────────
def start(cfg):
    """把 [t0,t1] 从**所选媒体**裁成 mp4（FFmpeg trim，不是重渲染动画）。

    V2.3.1 7.2：携带 media_id 时严格解析该媒体；切到 B 片后导出必须来自 B 片。
    输出文件名包含 media_id 短码，避免 A/B 同一时间段的片段互相覆盖。
    """
    media_id = str(cfg.get("media_id") or "").strip()
    hit = None
    if media_id:
        hit = next((m for m in find_media() if m["media_id"] == media_id), None)
        if not hit:
            return {"ok": False, "error": "UNKNOWN_MEDIA", "media_id": media_id,
                    "hint": "所选媒体不在当前项目媒体清单中"}
        mp4 = os.path.join(ROOT, hit["rel"])
    else:
        mp4 = primary_mp4()
        if mp4:
            hit = next((m for m in find_media() if os.path.abspath(os.path.join(ROOT, m["rel"])) == os.path.abspath(mp4)), None)
    if not mp4 or not os.path.isfile(mp4):
        return {"ok": False, "error": "NO_MP4", "hint": "先有成片(export/*.mp4)才能裁片段"}
    exe = ffmpeg_exe()
    if not exe:
        return {"ok": False, "error": "NO_FFMPEG", "hint": "配置 config.json 的 ffmpeg"}
    try:
        t0 = float(cfg.get("t0", 0))
        t1 = float(cfg.get("t1", t0 + 5))
    except (TypeError, ValueError):
        return {"ok": False, "error": "BAD_RANGE", "hint": "t0/t1 必须为数字"}
    if t1 <= t0 or t0 < 0:
        return {"ok": False, "error": "BAD_RANGE", "hint": "t1 必须大于 t0 且 t0 >= 0"}
    preset = cfg.get("preset", "veryfast")
    try:
        crf = int(cfg.get("crf", 18))
    except Exception:                                   # noqa: BLE001
        crf = 18
    os.makedirs(SEGS, exist_ok=True)
    mid = (hit or {}).get("media_id") or hashlib.sha1(rel(mp4).encode("utf-8")).hexdigest()[:8]
    out = os.path.join(SEGS, "seg_%s_%07.2f-%07.2f.mp4" % (mid[4:] if mid.startswith("med_") else mid[:8], t0, t1))
    jid = "r" + uuid.uuid4().hex[:8]
    cmd = [exe, "-y", "-v", "error", "-progress", "pipe:1", "-nostats",
           "-ss", "%.3f" % max(0.0, t0), "-to", "%.3f" % t1, "-i", mp4,
           "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-bf", "0",
           "-pix_fmt", "yuv420p", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
           "-movflags", "+faststart", out]
    pinfo = project_info()
    bindings = {
        "project_id": str(cfg.get("project_id") or pinfo["project_id"]),
        "revision": cfg.get("revision", pinfo["revision"]),
        "media_id": (hit or {}).get("media_id", ""),
        "kind": "trim_current_video",
    }
    with LOCK:
        JOBS[jid] = {"id": jid, "state": "running", "t0": t0, "t1": t1,
                     "out": rel(out), "out_url": _url(out), "pct": 0.0, "tail": "", "mp4": rel(mp4),
                     "media_id": bindings["media_id"], "bindings": bindings,
                     "kind": "trim_current_video", "started": time.time()}
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace",
                         creationflags=_NO_WINDOW)
    threading.Thread(target=watch, args=(jid, p, t1 - t0), daemon=True).start()
    print("[review] 裁片段 %s(%s) 的 %.2f–%.2fs -> %s" % (rel(mp4), bindings["media_id"], t0, t1, rel(out)))
    return {"ok": True, "id": jid, "out": rel(out), "out_url": _url(out),
            "media_id": bindings["media_id"], "bindings": bindings,
            "kind": "trim_current_video", "source": rel(mp4)}


def watch(jid, proc, span):
    """跟着 ffmpeg 的 `-progress pipe:1` 走:解析 out_time_us 算百分比。

    墙钟看门狗:ffmpeg 卡死(磁盘满/IO 挂起)时 `for line in proc.stdout` 会
    永远阻塞,JOBS[jid] 永远停在 running,前端 1.5s 一次无限轮询,JOBS 只增
    不删。这里按段长 6 倍 + 60s 兜底强杀整棵进程树,口径与 `scripts/_proc.py`
    一致(Windows 上 `Popen.kill()` 只杀直接子进程,必须 taskkill /T)。
    """
    budget = max(60.0, span * 6.0)

    def _elapsed():
        with LOCK:
            return time.time() - JOBS.get(jid, {}).get("started", time.time())

    timed_out = False
    try:
        for line in proc.stdout or []:
            line = line.strip()
            m = re.match(r"out_time_us=(\d+)", line)
            with LOCK:
                JOBS[jid]["tail"] = line[:160]
                if m and span > 0:
                    JOBS[jid]["pct"] = min(100.0, float(m.group(1)) / 1e6 / span * 100.0)
            if _elapsed() > budget:
                timed_out = True
                break
        if timed_out:
            kill_tree(proc.pid)
            with LOCK:
                JOBS[jid]["tail"] = ("超过 %.0fs 未收口,已强杀 ffmpeg 进程树;"
                                     "%.1fs 片段正常应在 %.0fs 内完成"
                                     % (budget, span, budget))
        rc = proc.returncode if proc.poll() is not None else proc.wait(timeout=15)
    except Exception as e:                              # noqa: BLE001
        rc = -1
        with LOCK:
            JOBS[jid]["tail"] = "watch 异常:%s" % e
    with LOCK:
        j = JOBS.get(jid)
        if j is not None:               # 强杀/异常后可能已被清掉
            j["state"] = "done" if rc == 0 else "error"
            j["pct"] = 100.0 if rc == 0 else j.get("pct", 0.0)


def job(jid):
    with LOCK:
        j = JOBS.get(jid)
    if not j:
        return {"ok": False, "error": "no such job"}
    return {"ok": True, "state": j["state"], "pct": round(j.get("pct", 0), 1),
            "out": j["out"], "out_url": j.get("out_url", ""), "tail": j.get("tail", ""),
            "media_id": j.get("media_id", ""), "bindings": j.get("bindings", {}),
            "kind": j.get("kind", "")}


# ─────────────── 入口 ───────────────
def page_url(port):
    return "http://127.0.0.1:%d%s/%s" % (port, MOUNT, PAGE)


def main():
    ap = argparse.ArgumentParser(
        description="审片台服务端(artboard 版):把动效/成片变成可逐帧审、可批注、可回读的网页",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="例:python review_server.py --root <项目> --no-open\n"
               "页面地址会自动打印;审片意见/字幕轨/配置都落在 <项目>/review/")
    ap.add_argument("--root", default="", help="工程根(默认当前目录;里面应有 src/ 与 export/)")
    ap.add_argument("--work-dir", default="", help="运行期目录(默认 <root>/review)")
    ap.add_argument("--port", type=int, default=8860)
    ap.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    ap.add_argument("--audio", default="", help="显式指定音频文件(默认自动探测)")
    ap.add_argument("--mp4", default="", help="显式指定成片(默认取 export/ 下最大的)")
    ap.add_argument("--fps", type=int, default=30, help="帧率(默认 30;MV 类常用 60)")
    ap.add_argument("--title", default="", help="片名(默认取目录名)")
    a = ap.parse_args()

    set_paths(a.root or os.getcwd(), a.work_dir, a.audio, a.mp4, a.fps, a.title)
    if not os.path.isdir(ROOT):
        print(json.dumps({"ok": False, "error": "NO_ROOT", "root": ROOT,
                          "hint": "--root 指向的目录不存在"}, ensure_ascii=False))
        return 2
    os.makedirs(WORK, exist_ok=True)

    class S(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True
        # 页面一次会并发拉十几张帧图,默认 accept 队列(5)会溢出成 ERR_CONNECTION_REFUSED
        request_queue_size = 128

    try:
        srv = S(("127.0.0.1", a.port), Handler)
    except OSError as e:
        print(json.dumps({"ok": False, "error": "PORT_BUSY", "detail": str(e),
                          "hint": "换 --port,或用 review_station.py --stop 收掉旧实例"},
                         ensure_ascii=False))
        return 2

    url = page_url(a.port)
    print("[review] 页面:%s" % url)
    print("[review] 工程根:%s" % ROOT)
    print("[review] 运行期:%s" % WORK)
    print("[review] 成片 %d 个 / 音频 %s / ffmpeg %s"
          % (len(find_mp4s()), os.path.basename(find_audio()) or "未探测到",
             "可用" if ffmpeg_exe() else "缺失(shot/render 不可用)"))
    if not a.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[review] 已停止")
    except Exception:                                   # noqa: BLE001
        print("[review] **服务异常退出**(上面的堆栈是原因):")
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
