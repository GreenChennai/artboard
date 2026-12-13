"""跨平台音画混录与响度母带:视频 + WAV → 双遍 EBU R128 loudnorm(-14 LUFS / -1 dBTP)成片。

用法:
  python scripts/mux_video.py --video v.mp4 --audio mix.wav --out film.mp4 [--fps 30] [--grain 0..20]
         [--subtitles subs.srt] [--burn] [--ffmpeg <path>]
移植自 lemo-opuscar/core/render/mux.sh:WAV 完整性校验、静音跳过归一化、音频短于画面补静音、
临时文件原子替换。输出:最后一行单行 JSON(实测 I/LRA/TP、路径、大小);无 ffmpeg 返回 NO_FFMPEG。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render_video_seek import find_ffmpeg  # noqa: E402

TARGET_I, TARGET_TP, TARGET_LRA = -14.0, -1.0, 11.0


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def check_wav(path: str) -> dict:
    """返回 {ok, error?, silent?, declared, actual}。只校验 RIFF/WAVE 文件;其它格式交给 ffmpeg。"""
    size = os.path.getsize(path)
    if size == 0:
        return {"ok": False, "error": "EMPTY_AUDIO"}
    with open(path, "rb") as f:
        head = f.read(12)
        if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
            return {"ok": True, "wav": False}
        off = 12
        while off + 8 <= size:
            f.seek(off)
            cid, ln = struct.unpack("<4sI", f.read(8))
            if cid == b"data":
                if ln not in (0, 0xFFFFFFFF) and off + 8 + ln > size:
                    return {"ok": False, "error": "WAV_TRUNCATED", "declared": ln, "actual": size - off - 8}
                f.seek(off + 8)
                data = f.read(min(ln if ln not in (0, 0xFFFFFFFF) else size, 64 * 1024 * 1024))
                silent = not any(b not in (0, 255) for b in data[::97]) if data else True
                return {"ok": True, "wav": True, "silent": silent}
            off += 8 + ln + (ln & 1)
    return {"ok": False, "error": "WAV_NO_DATA_CHUNK"}


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def ffprobe_of(ff: str) -> str:
    d, b = os.path.split(ff)
    cand = os.path.join(d, b.replace("ffmpeg", "ffprobe"))
    return cand if os.path.isfile(cand) else "ffprobe"


def duration(fp: str, path: str) -> float:
    r = run([fp, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    try:
        return float(r.stdout.strip().splitlines()[0])
    except (ValueError, IndexError):
        return 0.0


def measure_loudnorm(ff: str, audio: str, pre_filter: str = "") -> dict | None:
    """pre_filter:可选前置滤镜(以逗号结尾,如 'volume=-3dB,'),使测量作用于处理后的音频流。"""
    r = run([ff, "-hide_banner", "-nostats", "-i", audio, "-af",
             f"{pre_filter}loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA={TARGET_LRA}:print_format=json", "-f", "null", "-"])
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m:
        return None
    j = json.loads(m.group(0))
    if any(re.search(r"inf|nan", str(j.get(k, "")), re.I) for k in
           ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")):
        return None
    return j


def measure_out(ff: str, path: str) -> dict:
    r = run([ff, "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
    tail = r.stderr[r.stderr.rfind("Summary:"):] if "Summary:" in r.stderr else r.stderr
    g = lambda k: (lambda m: float(m.group(1)) if m else None)(re.search(rf"{k}:\s+(-?[\d.]+)", tail))
    return {"I": g("I"), "LRA": g("LRA"), "TP": g("Peak")}


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="音画混录 + 双遍 EBU R128 响度母带(-14 LUFS / -1 dBTP)")
    p.add_argument("--video", required=False, default="")
    p.add_argument("--audio", required=False, default="")
    p.add_argument("--out", default="")
    p.add_argument("--fps", type=float, default=0, help="输出帧率(缺省沿用原片)")
    p.add_argument("--grain", type=float, default=0, help="后期胶片颗粒 0..20(0=无)")
    p.add_argument("--subtitles", default="", help=".srt 字幕")
    p.add_argument("--burn", action="store_true", help="字幕烧录进画面(缺省为软字幕封装)")
    p.add_argument("--crf", type=int, default=19)
    p.add_argument("--ffmpeg", default="")
    a = p.parse_args()

    if not a.video or not a.audio:
        emit({"ok": False, "error": "USAGE", "hint": "--video v.mp4 --audio mix.wav --out film.mp4"})
        return 2
    for k, v in (("video", a.video), ("audio", a.audio)) + ((("subtitles", a.subtitles),) if a.subtitles else ()):
        if not os.path.isfile(v):
            emit({"ok": False, "error": "NOT_FOUND", "what": k, "path": v})
            return 1
    if not 0 <= a.grain <= 20:
        emit({"ok": False, "error": "BAD_GRAIN", "hint": "--grain 取 0..20"})
        return 2
    ff = find_ffmpeg(a.ffmpeg)
    if not ff:
        emit({"ok": False, "error": "NO_FFMPEG", "hint": "传 --ffmpeg / 设 FFMPEG_BIN / 配 config.json ffmpeg"})
        return 1
    fp = ffprobe_of(ff)
    wav = check_wav(a.audio)
    if not wav["ok"]:
        emit({"ok": False, **wav, "path": a.audio})
        return 1
    warnings = []
    out = a.out or os.path.splitext(a.video)[0] + "_final.mp4"

    meas = None if wav.get("silent") else measure_loudnorm(ff, a.audio)
    if meas:
        pre = ""
        if float(meas["input_i"]) > 0:
            pre = f"volume=-{float(meas['input_i']) + 14:.2f}dB,"
            warnings.append("mix louder than 0 LUFS, pre-attenuated")
            meas = measure_loudnorm(ff, a.audio, pre_filter=pre) or meas
        af = (f"{pre}loudnorm=I={TARGET_I}:TP={TARGET_TP - 0.2}:LRA={TARGET_LRA}:"
              f"measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:measured_LRA={meas['input_lra']}:"
              f"measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}:linear=true"
              ",aresample=192000,alimiter=limit=0.83:attack=10:release=200:level=disabled:latency=1")
    else:
        af = "anull"
        warnings.append("audio silent or below -70 LUFS; loudnorm skipped")
    vd, ad = duration(fp, a.video), duration(fp, a.audio)
    if vd and ad and ad < vd - 0.02:
        af += f",aresample=48000,apad=whole_dur={vd}"
        warnings.append(f"audio {ad:.2f}s shorter than video {vd:.2f}s; padded")
    else:
        af += ",aresample=48000"

    vf = []
    if a.fps:
        vf.append(f"fps={a.fps:g}")
    if a.grain > 0:
        vf.append(f"noise=c0s={a.grain:g}:allf=t")
    if a.subtitles and a.burn:
        sp = os.path.abspath(a.subtitles).replace("\\", "/").replace(":", "\\:")
        vf.append(f"subtitles='{sp}'")
    vf.append("format=yuv420p")
    ext = os.path.splitext(out)[1] or ".mp4"
    tmp = out + f".{os.getpid()}.part{ext}"
    cmd = [ff, "-y", "-loglevel", "error", "-i", a.video, "-i", a.audio]
    soft = a.subtitles and not a.burn
    if soft:
        cmd += ["-i", a.subtitles]
    cmd += ["-filter_complex", f"[0:v]{','.join(vf)}[v];[1:a]{af}[a]", "-map", "[v]", "-map", "[a]"]
    if soft:
        cmd += ["-map", "2:s", "-c:s", "mov_text" if ext == ".mp4" else "srt"]
    cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", str(a.crf), "-c:a", "aac", "-b:a", "256k",
            "-movflags", "+faststart", "-shortest", tmp]
    r = run(cmd)
    if r.returncode != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) == 0:
        if os.path.exists(tmp):
            os.remove(tmp)
        emit({"ok": False, "error": "FFMPEG_FAILED", "detail": (r.stderr or "")[-400:]})
        return 1
    os.replace(tmp, out)
    m = measure_out(ff, out)
    on_target = (m["I"] is not None and abs(m["I"] - TARGET_I) <= 1 and (m["TP"] is None or m["TP"] <= TARGET_TP))
    if meas and not on_target:
        warnings.append("missed loudness target; lower the mix / tame peaks")
    emit({"ok": True, "out": out, "bytes": os.path.getsize(out), "loudness": m,
          "input": {k: meas[k] for k in ("input_i", "input_tp", "input_lra")} if meas else None,
          "target": {"I": TARGET_I, "TP": TARGET_TP}, "on_target": bool(on_target) if meas else None,
          "grain": a.grain, "subtitles": a.subtitles or None, "burn": a.burn, "warnings": warnings, "ffmpeg": ff})
    return 0


if __name__ == "__main__":
    sys.exit(main())
