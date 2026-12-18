# -*- coding: utf-8 -*-
"""artboard V2.2.9 高分辨率物理材质与光效资产生成器（numpy + cv2 + Pillow，确定性 seed）。

预设（--preset）：
  fine-paper            美术馆级棉纸纤维肌理
  linen-weave           精细亚麻织布纹理
  brushed-foil-normal   各向异性拉丝烫金法线/高光图
  film-grain            35mm 柯达胶片有机银盐颗粒
  glass-caustics        水波 / 玻璃折射焦散光斑
  holo-diffraction      全息彩虹光栅衍射底图

用法：
  python scripts/material_assets.py list
  python scripts/material_assets.py generate --preset fine-paper --width 1024 --height 1024 \
      --out textures/paper.png --seed 7 --intensity 0.6
  python scripts/material_assets.py --schema / --example / --brief
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import _cli_contract as contract  # noqa: E402

PRESETS = {
    "fine-paper": {
        "label": "美术馆级棉纸纤维肌理",
        "description": "暖象牙棉纸底 + 多尺度纸浆云斑 + 手抄纤维 + 轻微浮雕受光",
        "output_kind": "RGB texture map",
    },
    "linen-weave": {
        "label": "精细亚麻织布纹理",
        "description": "经纬交织起伏 + 纱线粗细不匀 slub + 织物受光浮雕",
        "output_kind": "RGB texture map",
    },
    "brushed-foil-normal": {
        "label": "各向异性拉丝烫金法线/高光图",
        "description": "单向拉丝高度场求切空间法线 + 金色各向异性高光带",
        "output_kind": "RGB normal/highlight map",
    },
    "film-grain": {
        "label": "35mm 柯达胶片有机银盐颗粒",
        "description": "多尺度银盐团聚颗粒 + 微尘尖点 + 暖调胶片基底",
        "output_kind": "RGB grain overlay map",
    },
    "glass-caustics": {
        "label": "水波/玻璃折射焦散光斑",
        "description": "多向波场折射聚焦 + 拉普拉斯焦散亮网 + 深青水色底",
        "output_kind": "RGB light-effect map",
    },
    "holo-diffraction": {
        "label": "全息彩虹光栅衍射底图",
        "description": "相位扭曲衍射光栅 + 视角彩虹色相偏移 + 闪烁星点",
        "output_kind": "RGB holographic base map",
    },
}
PRESET_NAMES = list(PRESETS)

MATERIAL_SCHEMA = {
    "name": "material_assets.py",
    "description": "高分辨率物理材质与光效资产生成器（6 种真实质感纹理，确定性 seed）",
    "subcommands": {
        "list": {"usage": "list [--brief]", "output": {"presets": "list[{name,label,description,output_kind}]",
                                                       "names": "list[str]", "count": "int"}},
        "generate": {
            "usage": "generate --preset <name> --width W --height H --out <png> [--seed N] [--intensity 0..1] [--brief]",
            "presets": PRESET_NAMES,
            "args": {"--preset": "预设名（见 list）", "--width": "宽 px（16..4096，默认 1024）",
                     "--height": "高 px（16..4096，默认 1024）", "--out": "输出 PNG 路径",
                     "--seed": "随机种子（默认 1，同参数逐字节一致）",
                     "--intensity": "质感强度 0..1（默认 0.6）"},
            "output": {"ok": "bool", "preset": "str", "width": "int", "height": "int",
                       "seed": "int", "intensity": "number", "out": "str", "bytes": "int",
                       "format": "PNG", "mode": "RGB"},
        },
    },
    "flags": ["--schema", "--example", "--brief"],
    "exit_codes": {"0": "成功", "1": "UNKNOWN_PRESET / BAD_ARGS / BAD_OUTPUT / MISSING_DEP"},
}

MATERIAL_EXAMPLE = {
    "commands": [
        "python scripts/material_assets.py list",
        "python scripts/material_assets.py generate --preset fine-paper --width 1024 --height 1024 --out textures/paper.png --seed 7",
        "python scripts/material_assets.py generate --preset brushed-foil-normal --width 1200 --height 800 --out textures/foil.png --seed 3 --intensity 0.85 --brief",
        "python scripts/material_assets.py generate --preset glass-caustics --width 1600 --height 900 --out textures/caustics.png --seed 5",
        "python scripts/material_assets.py generate --preset holo-diffraction --width 1080 --height 1440 --out textures/holo.png --seed 11",
        "python scripts/material_assets.py --schema",
    ],
    "notes": "全部预设确定性可复现（同 preset/width/height/seed/intensity 字节一致）；依赖 numpy + opencv-python-headless + Pillow。",
}


def _np_cv():
    import numpy as np
    import cv2
    return np, cv2


def _blur(a, sx: float, sy: float | None = None):
    _, cv2 = _np_cv()
    return cv2.GaussianBlur(a, (0, 0), sigmaX=max(0.01, float(sx)),
                            sigmaY=max(0.01, float(sy if sy is not None else sx)))


def _norm(a):
    import numpy as np
    a = a.astype(np.float32)
    return (a - float(a.mean())) / (float(a.std()) + 1e-6)


def _noise(rng, h: int, w: int, sx: float, sy: float | None = None):
    import numpy as np
    return _blur(rng.normal(0.0, 1.0, (h, w)).astype(np.float32), sx, sy)


def _shade(height):
    """由高度场求受光浮雕（Sobel 梯度）。"""
    _, cv2 = _np_cv()
    gx = cv2.Sobel(height, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(height, cv2.CV_32F, 0, 1, ksize=3)
    return _norm(gx * 0.80 + gy * 0.60)


def _to_u8(rgb):
    import numpy as np
    return np.clip(rgb, 0.0, 255.0).astype(np.uint8)


# --------------------------------------------------------------------------- #
# 预设实现
# --------------------------------------------------------------------------- #
def _fine_paper(h: int, w: int, rng, intensity: float):
    np, cv2 = _np_cv()
    k = max(0.25, float(intensity))
    # 多尺度纸浆云斑
    low = _norm(_noise(rng, h, w, w * 0.075, h * 0.075))
    mid = _norm(_noise(rng, h, w, max(1.0, w * 0.014)))
    fine = _norm(_noise(rng, h, w, 0.75))
    # 手抄纤维：沿随机方向的短纤维 + 少量弯曲粗纤维
    fib = np.zeros((h, w), dtype=np.float32)
    nfiber = max(120, int(w * h / 520))
    m = float(min(h, w))
    for _ in range(nfiber):
        x0 = float(rng.uniform(0, w))
        y0 = float(rng.uniform(0, h))
        ang = float(rng.uniform(0, math.pi * 2))
        length = float(rng.uniform(m * 0.018, m * 0.085))
        x1 = x0 + math.cos(ang) * length
        y1 = y0 + math.sin(ang) * length
        mx_ = (x0 + x1) * 0.5 + float(rng.uniform(-1.0, 1.0)) * length * 0.10
        my_ = (y0 + y1) * 0.5 + float(rng.uniform(-1.0, 1.0)) * length * 0.10
        val = float(rng.choice([-1.0, 1.0]) * rng.uniform(0.35, 1.0))
        thick = 1 if rng.random() < 0.82 else 2
        pts = np.array([[x0, y0], [mx_, my_], [x1, y1]], dtype=np.float32).reshape(-1, 1, 2)
        cv2.polylines(fib, [np.round(pts * 8).astype(np.int32)], False, val, thick, cv2.LINE_AA, shift=3)
    fib = _norm(_blur(fib, 0.65))
    # 细微压纹方向性
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    grain_dir = np.sin((xx * 0.41 + yy * 0.07)) * 0.10
    height = 0.50 * low + 0.33 * mid + 0.18 * fine + 0.62 * fib + grain_dir
    shade = _shade(height)
    ivory = np.array([243.0, 239.0, 229.0], dtype=np.float32)
    warm = np.array([1.00, 0.96, 0.86], dtype=np.float32)
    tone = (low * 3.2 + mid * 1.8) + height * 7.5 + shade * 6.5 + fine * 1.6
    out = ivory[None, None, :] + (tone * k)[..., None] * warm[None, None, :]
    # 极浅手工纸斑点（天然纸浆杂质）
    spots = np.zeros((h, w), dtype=np.float32)
    nspots = max(8, int(w * h / 18000))
    for _ in range(nspots):
        cx = float(rng.uniform(0, w)); cy = float(rng.uniform(0, h))
        r = float(rng.uniform(0.7, 2.2))
        cv2.circle(spots, (int(round(cx)), int(round(cy))), int(max(1, round(r))),
                   float(rng.uniform(0.25, 1.0)), -1, cv2.LINE_AA)
    spots = _blur(spots, 0.5)
    out -= (spots * 18.0 * k)[..., None] * np.array([1.0, 1.05, 1.20], dtype=np.float32)
    return _to_u8(out)


def _linen_weave(h: int, w: int, rng, intensity: float):
    np, cv2 = _np_cv()
    k = max(0.25, float(intensity))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cells = max(10.0, min(w, h) / 17.0)            # 纱线密度（约 17px 一根）
    u = xx / max(1, w) * cells * 2.0 * math.pi
    v = yy / max(1, h) * cells * 2.0 * math.pi
    ci = np.floor(xx / max(1, w) * cells).astype(np.int32)
    cj = np.floor(yy / max(1, h) * cells).astype(np.int32)
    over = ((ci + cj) % 2) == 0
    # 经/纬纱线横截面 + 交织上下起伏
    warp = np.sin(u) * (0.72 + 0.28 * np.cos(v * 0.5))
    weft = np.sin(v) * (0.72 + 0.28 * np.cos(u * 0.5))
    weave = np.where(over, warp, weft)
    # 纱线捻度细纹
    twist = 0.14 * np.sin(u * 3.1 + v * 0.7) + 0.09 * np.sin(v * 3.4 - u * 0.5)
    # 纱线粗细不匀（slub）：纵向/横向低频噪声
    col_var = _norm(_noise(rng, 1, w, max(1.0, w * 0.01)))[0]
    row_var = _norm(_noise(rng, h, 1, max(1.0, h * 0.01)))[:, 0]
    slub = col_var[None, :] * 0.42 + row_var[:, None] * 0.42
    slub += _norm(_noise(rng, h, w, max(2.0, w * 0.03), max(1.0, h * 0.008))) * 0.35
    fuzz = _norm(_noise(rng, h, w, 0.7))
    height = (weave + twist) * 1.15 + slub * 0.50 + fuzz * 0.10
    shade = _shade(height)
    linen = np.array([207.0, 199.0, 182.0], dtype=np.float32)
    tone = (weave * 8.0 + twist * 9.0 + slub * 6.5 + fuzz * 1.8) + shade * 10.5
    out = linen[None, None, :] + (tone * k)[..., None] * np.array([1.0, 0.98, 0.92], dtype=np.float32)
    # 轻微经向色差（天然亚麻色织感）
    drift = _norm(_noise(rng, h, w, w * 0.12, h * 0.02))
    out[..., 0] += drift * 3.0 * k
    out[..., 2] -= drift * 2.2 * k
    return _to_u8(out)


def _brushed_foil_normal(h: int, w: int, rng, intensity: float):
    np, cv2 = _np_cv()
    k = max(0.25, float(intensity))
    # 水平方向强相关的高频拉丝
    coarse_rows = rng.normal(0.0, 1.0, (h, max(2, w // 24))).astype(np.float32)
    streak = cv2.resize(coarse_rows, (w, h), interpolation=cv2.INTER_CUBIC)
    streak = _norm(_blur(streak, max(1.0, w * 0.018), 0.55))
    raw_fine = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    fine_streak = _norm(_blur(raw_fine, max(1.0, w * 0.035), 0.45))
    long_streak = _norm(_blur(rng.normal(0.0, 1.0, (h, w)).astype(np.float32), max(2.0, w * 0.11), 0.9))
    height = _norm(streak * 0.62 + fine_streak * 0.34 + long_streak * 0.22)
    # 切空间法线（Sobel 高度场）
    gx = cv2.Sobel(height, cv2.CV_32F, 1, 0, ksize=5)
    gy = cv2.Sobel(height, cv2.CV_32F, 0, 1, ksize=5)
    nx = _norm(gx) * 0.55
    ny = _norm(gy) * 0.55
    nz = np.ones_like(nx) * 0.85
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx * inv, ny * inv, nz * inv
    # 各向异性高光（Blinn 近似：光来自左上）
    light = np.array([0.32, -0.42, 0.85], dtype=np.float32)
    light /= float(np.linalg.norm(light))
    diff = np.clip(nx * light[0] + ny * light[1] + nz * light[2], 0.0, 1.0)
    spec = np.clip(diff, 0.0, 1.0) ** 7
    sheen = np.clip(0.5 + 0.5 * np.tanh(height * 1.45), 0.0, 1.0)
    gold = np.array([208.0, 172.0, 108.0], dtype=np.float32)
    light_gold = np.array([255.0, 240.0, 200.0], dtype=np.float32)
    lam = 0.48 + 0.42 * diff + 0.22 * height
    out = gold[None, None, :] * lam[..., None]
    out += (spec * 95.0 + sheen * 22.0)[..., None] * (light_gold / 255.0)[None, None, :] * k
    # 拉丝高光条带 + 极弱冷色法线倾向（便于识别为法线/高光图）
    out[..., 0] += nx * 18.0 * k
    out[..., 1] += ny * 12.0 * k
    out[..., 2] += nz * 22.0 * k + (streak * 6.0 * k)
    # 细密金属微划痕
    micro = rng.normal(0.0, 1.0, (h, w)).astype(np.float32) * 1.8 * k
    out += _norm(_blur(micro, max(1.0, w * 0.02), 0.4))[..., None]
    return _to_u8(out)


def _film_grain(h: int, w: int, rng, intensity: float):
    np, cv2 = _np_cv()
    k = max(0.25, float(intensity))
    # 有机银盐颗粒：多尺度高斯 + 非线性团聚
    g0 = _norm(rng.normal(0.0, 1.0, (h, w)).astype(np.float32))
    g1 = _norm(_blur(rng.normal(0.0, 1.0, (h, w)).astype(np.float32), 0.65))
    g2 = _norm(_blur(rng.normal(0.0, 1.0, (h, w)).astype(np.float32), 1.8))
    clump = _norm(_blur(rng.normal(0.0, 1.0, (h, w)).astype(np.float32), max(1.5, w * 0.009)))
    grain = np.tanh(g0 * 1.35 + g1 * 0.80 + g2 * 0.38)
    # 银盐高光尖点（阈值化大偏差）
    spikes = np.clip((g0 * 0.75 + g1 * 0.55) - 0.92, 0.0, 2.0)
    spikes = _norm(_blur(spikes, 0.5)) * 0.5 + spikes * 0.5
    # 轻微纵向胶片走片密度起伏
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    band = np.sin(yy * 2.0 * math.pi * max(2, int(h / 220)) + 0.7) * 0.25
    density = grain * 19.0 + clump * 9.0 + spikes * 11.0 + band * 6.0
    # 柯达暖调灰基底（银盐颗粒叠加在暖灰上）
    base = np.array([190.0, 184.0, 170.0], dtype=np.float32)
    base_field = base[None, None, :] + (density * (0.55 + 0.75 * k))[..., None]
    # 色粒噪声少量冷暖差异
    chroma_r = _norm(_noise(rng, h, w, 1.4)) * 2.6
    chroma_b = _norm(_noise(rng, h, w, 1.9)) * 2.0
    base_field[..., 0] += chroma_r * k
    base_field[..., 2] -= chroma_b * k
    # 暗角/轻微漏光渐变
    yy2, xx2 = np.mgrid[0:h, 0:w].astype(np.float32)
    vx = (xx2 / max(1, w - 1) - 0.5) * 2.0
    vy = (yy2 / max(1, h - 1) - 0.5) * 2.0
    vign = np.clip(1.0 - 0.20 * (vx * vx + vy * vy) * 0.5, 0.78, 1.0)
    base_field *= vign[..., None]
    return _to_u8(base_field)


def _glass_caustics(h: int, w: int, rng, intensity: float):
    np, cv2 = _np_cv()
    k = max(0.25, float(intensity))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    field = np.zeros((h, w), dtype=np.float32)
    # 多方向水波/折射相位场（整数/连续波矢叠加，避免中心偏移）
    for _ in range(6):
        ang = float(rng.uniform(0.0, math.pi * 2))
        f = float(rng.uniform(2.2, 7.5))
        kx = math.cos(ang) * 2.0 * math.pi * f / max(1, w)
        ky = math.sin(ang) * 2.0 * math.pi * f / max(1, h)
        field += np.sin(xx * kx + yy * ky + float(rng.uniform(0, 2 * math.pi))) * float(rng.uniform(0.45, 1.0))
    field += _norm(_noise(rng, h, w, w * 0.09, h * 0.09)) * 0.85
    field += _norm(_noise(rng, h, w, max(2.0, w * 0.025))) * 0.30
    field = _norm(field)
    # 折射聚焦：聚焦亮网由负/正拉普拉斯能量决定
    lap = cv2.Laplacian(field, cv2.CV_32F, ksize=3)
    focus = np.maximum(-lap, 0.0) * 1.0 + np.abs(lap) * 0.42
    focus = _norm(focus)
    caustic = np.clip((focus + 0.9) / 3.6, 0.0, 1.0) ** 2.1
    caustic = cv2.GaussianBlur(caustic.astype(np.float32), (0, 0), 0.65)
    # 细亮线增强
    fine_lap = cv2.Laplacian(_blur(field, 1.1), cv2.CV_32F, ksize=3)
    fine = np.clip(_norm(np.maximum(-fine_lap, 0.0)) * 0.5, 0.0, 1.0) ** 3.0
    bright = np.clip(caustic + fine * 0.55, 0.0, 1.0)
    # 深青水色底 + 低频明暗
    depth = np.clip(0.5 + 0.5 * _norm(_noise(rng, h, w, w * 0.14, h * 0.14)), 0.0, 1.0)
    deep = np.array([7.0, 35.0, 52.0], dtype=np.float32)
    mid = np.array([18.0, 96.0, 122.0], dtype=np.float32)
    bg = deep[None, None, :] + (mid - deep)[None, None, :] * (depth * 0.55)[..., None]
    cyan = np.array([158.0, 225.0, 242.0], dtype=np.float32)
    white = np.array([250.0, 255.0, 255.0], dtype=np.float32)
    out = bg + (bright[..., None] ** 1.15) * cyan[None, None, :] * (1.15 * (0.35 + 0.95 * k))
    hot = np.clip((bright - 0.72) / 0.28, 0.0, 1.0)
    out += (hot[..., None] ** 1.6) * white[None, None, :] * (1.4 * k + 0.15)
    # 轻微水波暗纹
    out *= (0.96 + 0.06 * field)[..., None]
    return _to_u8(out)


def _holo_diffraction(h: int, w: int, rng, intensity: float):
    np, cv2 = _np_cv()
    k = max(0.25, float(intensity))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # 光栅相位：斜向衍射条纹 + 空间相位扭曲
    ang = float(rng.uniform(0.45, 1.15))
    freq = max(10.0, min(w, h) / 11.0)
    phase = (xx * math.cos(ang) + yy * math.sin(ang)) / max(1, w) * freq * 2.0 * math.pi
    warp1 = _norm(_noise(rng, h, w, w * 0.06, h * 0.06))
    warp2 = _norm(_noise(rng, h, w, max(1.5, w * 0.012)))
    phase2 = phase + warp1 * 2.4 + warp2 * 0.45
    # 细化光栅 + 二次谐波
    grating = 0.5 + 0.5 * np.sin(phase2) * 0.75 + 0.25 * (0.5 + 0.5 * np.sin(phase2 * 2.0 + 0.4))
    grating = np.clip(grating, 0.0, 1.0)
    # 衍射色相：位置对角渐变 + 相位调制 + 扭曲波前
    hue = (xx / max(1, w) * 0.95 + yy / max(1, h) * 0.30) * 360.0 + 58.0 * np.sin(phase2 * 0.65 + 0.8) + 36.0 * warp1
    # 局部棱面高光（刻画全息碎钻感）
    facets = np.abs(np.sin(phase2 * 0.5 + warp2 * 2.2)) ** 1.4
    val = np.clip(0.30 + 0.52 * grating + 0.22 * facets + 0.10 * warp2, 0.0, 1.0)
    sat = np.clip(0.58 + 0.38 * facets, 0.0, 1.0)
    # 闪烁星点
    spark = (rng.random((h, w)) > 0.993).astype(np.float32)
    spark = _blur(spark, 0.45) * 3.6
    val = np.clip(val + spark * 0.9 * k, 0.0, 1.0)
    # 高光白线
    sheen = np.clip((grating - 0.82) / 0.18, 0.0, 1.0) * 0.35
    hsv = np.zeros((h, w, 3), dtype=np.uint8)
    hsv[..., 0] = np.clip(hue / 2.0, 0.0, 179.0).astype(np.uint8)       # OpenCV H: 0..179
    hsv[..., 1] = np.clip(sat * 255.0, 0.0, 255.0).astype(np.uint8)
    hsv[..., 2] = np.clip(val * 255.0, 0.0, 255.0).astype(np.uint8)
    rgb = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB).astype(np.float32)
    # 整体增强对比与轻微彩虹暗场镀膜
    mean = rgb.mean(axis=(0, 1), keepdims=True)
    rgb = mean + (rgb - mean) * (0.55 + 0.75 * k)
    rgb += sheen[..., None] * 110.0 * k
    rgb *= (0.82 + 0.28 * (0.55 + 0.45 * np.sin((xx / w + yy / h) * math.pi * 1.4 + 0.5)))[..., None]
    return _to_u8(rgb)


_GENERATORS = {
    "fine-paper": _fine_paper,
    "linen-weave": _linen_weave,
    "brushed-foil-normal": _brushed_foil_normal,
    "film-grain": _film_grain,
    "glass-caustics": _glass_caustics,
    "holo-diffraction": _holo_diffraction,
}


def generate_asset(preset: str, width: int, height: int, out: str, seed: int = 1, intensity: float = 0.6) -> dict:
    from PIL import Image
    np, _ = _np_cv()
    rng = np.random.RandomState(int(seed) & 0x7FFFFFFF)
    rgb = _GENERATORS[preset](int(height), int(width), rng, float(intensity))
    parent = os.path.dirname(os.path.abspath(out))
    if parent:
        os.makedirs(parent, exist_ok=True)
    img = Image.fromarray(rgb, "RGB")
    img.save(out, format="PNG")
    return {
        "ok": True, "cmd": "material_assets", "subcommand": "generate",
        "preset": preset, "label": PRESETS[preset]["label"],
        "width": int(width), "height": int(height), "seed": int(seed),
        "intensity": round(float(intensity), 4),
        "out": os.path.abspath(out), "path": os.path.abspath(out),
        "bytes": os.path.getsize(out), "format": "PNG", "mode": "RGB",
    }


def _error(code: str, detail: str = "", hint: str = "") -> int:
    contract.emit_json({"ok": False, "cmd": "material_assets", "error": code,
                        "detail": detail, "hint": hint})
    return 1


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    raw = list(sys.argv[1:] if argv is None else argv)
    handled, rest, _flags = contract.prehandle_argv(
        raw, script="material_assets.py", schema=MATERIAL_SCHEMA, example=MATERIAL_EXAMPLE)
    if handled is not None:
        return handled
    p = argparse.ArgumentParser(
        prog="material_assets.py",
        description="artboard V2.2.9 高分辨率物理材质与光效资产生成器")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="列出全部物理材质预设")
    g = sub.add_parser("generate", help="确定性生成指定预设 PNG")
    g.add_argument("--preset", required=True, help="预设名（见 list）")
    g.add_argument("--width", type=int, default=1024)
    g.add_argument("--height", type=int, default=1024)
    g.add_argument("--out", required=True, help="输出 PNG 路径")
    g.add_argument("--seed", type=int, default=1)
    g.add_argument("--intensity", type=float, default=0.6, help="质感强度 0..1")
    a = p.parse_args(rest)

    if a.cmd == "list":
        items = [{"name": name, "label": meta["label"], "description": meta["description"],
                  "output_kind": meta["output_kind"]} for name, meta in PRESETS.items()]
        contract.emit_json({
            "ok": True, "cmd": "material_assets", "subcommand": "list",
            "count": len(items), "presets": items,
            "names": list(PRESET_NAMES), "preset_names": list(PRESET_NAMES),
            "preset_map": {name: meta for name, meta in PRESETS.items()},
        })
        return 0

    if a.cmd != "generate":
        return _error("USAGE", str(a.cmd), "可用子命令: list / generate")
    if a.preset not in PRESETS:
        return _error("UNKNOWN_PRESET", a.preset,
                      "可选 preset: " + ", ".join(PRESET_NAMES))
    if not (16 <= a.width <= 4096 and 16 <= a.height <= 4096):
        return _error("BAD_ARGS", f"width/height 需在 16..4096 之间，收到 {a.width}x{a.height}")
    if not (0.0 <= a.intensity <= 1.0):
        return _error("BAD_ARGS", f"intensity 需在 0..1 之间，收到 {a.intensity}")
    if not str(a.out).lower().endswith(".png"):
        return _error("BAD_OUTPUT", a.out, "--out 需以 .png 结尾")
    try:
        result = generate_asset(a.preset, a.width, a.height, a.out, a.seed, a.intensity)
    except ImportError as exc:
        return _error("MISSING_DEP", str(exc),
                      "pip install -r requirements.txt -r requirements-heavy.txt（需要 numpy/opencv-python-headless/Pillow）")
    except OSError as exc:
        return _error("BAD_OUTPUT", f"{a.out}: {exc}")
    except Exception as exc:  # noqa: BLE001
        return _error("INTERNAL_ERROR", f"{type(exc).__name__}: {exc}")
    contract.emit_json(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
