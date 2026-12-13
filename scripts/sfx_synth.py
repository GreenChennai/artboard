"""程序化拟音合成器:纯 numpy + stdlib wave,消费 window.EV 打点或单个预设 → 48kHz 16-bit WAV。

用法:
  python scripts/sfx_synth.py --cues ev.json --dur 3 --out mix.wav
  python scripts/sfx_synth.py --preset whoosh --out whoosh.wav
  python scripts/sfx_synth.py --list
cues 格式:[{"t": 0.4, "sfx": "whoosh", "gain": -6, "pan": 0}, ...](gain 单位 dB)
输出:最后一行单行 JSON(峰值 dBFS、时长、打点数)。
吸收自 lemo-opuscar/core/audio/sfx.py;滤波改为 FFT 频域掩模,不依赖 scipy。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import wave

import numpy as np

SR = 48000
_rng = np.random.default_rng(7)


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def t_(d): return np.arange(int(round(d * SR))) / SR
def env_exp(d, tau): return np.exp(-t_(d) / tau)
def noise(d): return _rng.standard_normal(int(round(d * SR)))


def norm(x, p=1.0):
    m = np.abs(x).max() if len(x) else 0
    return x * (p / m) if m > 0 else x


def _fft_filter(x, lo=None, hi=None, slope=0.15):
    """频域软掩模滤波:lo=高通截止,hi=低通截止(Hz);过渡带为截止频率 ±slope 倍。"""
    if len(x) == 0:
        return x
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.ones_like(f)
    if lo:
        g *= np.clip((f - lo * (1 - slope)) / (lo * 2 * slope), 0, 1)
    if hi:
        g *= np.clip((hi * (1 + slope) - f) / (hi * 2 * slope), 0, 1)
    return np.fft.irfft(X * g, n=len(x))


def lp(x, f): return _fft_filter(x, hi=f)
def hp(x, f): return _fft_filter(x, lo=f)
def bp(x, lo, hi): return _fft_filter(x, lo=lo, hi=hi)


def brown(d):
    w = np.cumsum(noise(d))
    w -= np.linspace(w[0], w[-1], len(w))
    return norm(hp(w, 20))


# —— 拟音原语(全部返回 mono float,峰值 ≈1) ——
def click(v=1.0, pitch=1.0):
    d = .06; tt = t_(d)
    tr = hp(noise(d), 2500) * env_exp(d, .0015)
    res = sum(a * np.sin(2 * np.pi * f * pitch * tt + _rng.random() * 6) * env_exp(d, tau)
              for f, a, tau in [(2900, .6, .012), (4600, .4, .008), (1500, .35, .018)])
    body = np.sin(2 * np.pi * 190 * pitch * tt) * env_exp(d, .01) * .5
    return norm(tr * .8 + res + body) * v


def whoosh(v=1.0, d=.45):
    n = noise(d); tt = t_(d); out = np.zeros_like(n); blk = 1200
    for i in range(0, len(n), blk):
        hi_i = min(len(n), i + blk)
        fc = 600 + 2600 * np.sin(np.pi * i / len(n))
        lo_i = max(0, i - 2400)
        out[i:hi_i] = bp(n[lo_i:hi_i], fc * .7, fc * 1.3)[-(hi_i - i):]
    return norm(out * np.sin(np.pi * tt / d) ** 2) * v


def thump(v=1.0, f=70):
    d = .35; tt = t_(d)
    return norm(np.sin(2 * np.pi * f * tt * (1 - .3 * tt)) * env_exp(d, .07)
                + lp(noise(d), 300) * env_exp(d, .02) * .5) * v


def ding(v=1.0):
    d = 1.6; tt = t_(d)
    x = sum(a * np.sin(2 * np.pi * f * tt) * env_exp(d, tau)
            for f, a, tau in [(1318, 1, .6), (2637, .5, .35), (3951, .3, .2), (1976, .25, .5), (5274, .15, .1)])
    return norm(x) * v


def pop(v=1.0):
    d = .18; tt = t_(d); f = 500 + 1400 * tt / d
    return norm(np.sin(2 * np.pi * np.cumsum(f) / SR) * env_exp(d, .05)) * v


def rumble(v=1.0, d=1.5):
    return norm(lp(brown(d), 200)) * np.sin(np.pi * t_(d) / d) ** 2 * v


def shimmer(v=1.0, d=1.2):
    tt = t_(d); x = np.zeros_like(tt)
    for k, f in enumerate((2093, 2637, 3136, 3951, 4699)):
        x += np.sin(2 * np.pi * f * tt + k) * (0.5 + 0.5 * np.sin(2 * np.pi * (5 + k) * tt)) / (k + 1)
    x += hp(noise(d), 6000) * .08
    e = np.minimum(1, tt / .15) * np.exp(-tt / (d * .45))
    return norm(x * e) * v


def typewriter(v=1.0, n=6, gap=.085):
    d = n * gap + .08; out = np.zeros(int(round(d * SR)))
    for i in range(n):
        c = click(.6 + _rng.random() * .4, .85 + _rng.random() * .3)
        s = int((i * gap + _rng.random() * .012) * SR)
        out[s:s + len(c)] += c[:len(out) - s]
    return norm(out) * v


PRESETS = {"click": click, "whoosh": whoosh, "thump": thump, "ding": ding, "pop": pop,
           "rumble": rumble, "shimmer": shimmer, "typewriter": typewriter}


# —— 处理 ——
def _env_follow(x, win):
    """向量化包络:滑窗最大值(取绝对值)。"""
    a = np.abs(x)
    if win <= 1 or len(a) < win:
        return a
    pad = np.pad(a, (win // 2, win - 1 - win // 2), mode="edge")
    return np.lib.stride_tricks.sliding_window_view(pad, win).max(axis=-1)


def _smooth(g, win):
    if win <= 1:
        return g
    k = np.ones(win) / win
    return np.convolve(np.pad(g, (win // 2, win - 1 - win // 2), mode="edge"), k, mode="valid")


def compress(x, thr=.35, ratio=3.0, win_s=.01):
    """立体声/单声道下行压缩(按通道最大值联动)。"""
    mono = np.abs(x).max(axis=1) if x.ndim == 2 else x
    w = max(1, int(win_s * SR))
    e = _env_follow(mono, w)
    g = np.where(e > thr, (thr + (e - thr) / ratio) / np.maximum(e, 1e-9), 1.0)
    g = _smooth(g, w)
    return x * (g[:, None] if x.ndim == 2 else g)


def limit(x, ceil=.89, look_s=.005):
    mono = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    n = max(1, int(look_s * SR))
    m = _env_follow(mono, 2 * n + 1)
    g = np.minimum(1.0, ceil / np.maximum(m, 1e-9))
    g = np.minimum(g, _smooth(g, n))
    y = x * (g[:, None] if x.ndim == 2 else g)
    return np.clip(y, -ceil, ceil)


def mix(buf, x, at, gain_db=0.0, pan=0.0):
    """把 mono x 以等功率声像混入立体声 buf(at 秒,gain dB)。"""
    s = int(round(at * SR))
    if s >= len(buf) or s + len(x) <= 0:
        return
    if s < 0:
        x = x[-s:]; s = 0
    e = min(len(buf), s + len(x))
    g = 10 ** (gain_db / 20)
    l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    buf[s:e, 0] += x[:e - s] * g * l * 1.414
    buf[s:e, 1] += x[:e - s] * g * r * 1.414


def write_wav(path, stereo):
    pcm = (np.clip(stereo, -1, 1) * 32767).astype("<i2")
    tmp = path + ".part"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    os.replace(tmp, path)


def peak_db(x):
    m = float(np.abs(x).max()) if x.size else 0.0
    return round(20 * np.log10(m), 2) if m > 0 else None


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="程序化拟音合成器(numpy + wave,48kHz 16-bit)")
    p.add_argument("--cues", default="", help="window.EV 导出的 JSON 打点数组")
    p.add_argument("--preset", default="", help="单个拟音:" + "/".join(PRESETS))
    p.add_argument("--dur", type=float, default=0, help="cues 模式总时长(秒;缺省=最后打点+2s)")
    p.add_argument("--out", default="")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--no-master", action="store_true", help="跳过 compress+limit")
    p.add_argument("--list", action="store_true")
    a = p.parse_args()

    global _rng
    _rng = np.random.default_rng(a.seed)
    if a.list:
        emit({"ok": True, "presets": list(PRESETS)})
        return 0
    if not a.cues and not a.preset:
        emit({"ok": False, "error": "USAGE", "hint": "传 --cues ev.json 或 --preset <name>(--list 看可选)"})
        return 2
    if a.preset:
        if a.preset not in PRESETS:
            emit({"ok": False, "error": "UNKNOWN_PRESET", "presets": list(PRESETS)})
            return 2
        x = PRESETS[a.preset]() * 0.7
        buf = np.stack([x, x], axis=1)
        out = a.out or f"{a.preset}.wav"
        write_wav(out, buf)
        emit({"ok": True, "mode": "preset", "preset": a.preset, "out": out, "sr": SR,
              "duration": round(len(buf) / SR, 3), "peak_dbfs": peak_db(buf), "cues": 0})
        return 0
    if not os.path.isfile(a.cues):
        emit({"ok": False, "error": "NOT_FOUND", "path": a.cues})
        return 1
    try:
        with open(a.cues, encoding="utf-8") as f:
            cues = json.load(f)
        if isinstance(cues, dict):
            cues = cues.get("EV") or cues.get("cues") or []
    except ValueError as e:
        emit({"ok": False, "error": "BAD_JSON", "detail": str(e)[:200]})
        return 1
    unknown = sorted({c.get("sfx") for c in cues if c.get("sfx") not in PRESETS})
    dur = a.dur or (max((float(c.get("t", 0)) for c in cues), default=0) + 2.0)
    buf = np.zeros((int(round(dur * SR)), 2))
    used = 0
    for c in cues:
        fn = PRESETS.get(c.get("sfx"))
        if not fn:
            continue
        mix(buf, fn(), float(c.get("t", 0)), float(c.get("gain", -6)), float(c.get("pan", 0)))
        used += 1
    if not a.no_master:
        buf = limit(compress(buf))
    out = a.out or os.path.splitext(a.cues)[0] + ".wav"
    write_wav(out, buf)
    silent = not np.any(np.abs(buf) > 1e-4)
    emit({"ok": True, "mode": "cues", "out": out, "sr": SR, "duration": round(dur, 3),
          "peak_dbfs": peak_db(buf), "cues": used, "unknown_sfx": unknown, "silent": silent})
    return 0


if __name__ == "__main__":
    sys.exit(main())
