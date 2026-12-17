#!/usr/bin/env python3
"""artboard 纯 SVG 笔触绘图程序（v2.2.7）。

三条子命令：
  paint   参考图 -> 结构张量流场 + 5 遍油画罩染的纯 SVG 锥形笔触
  compose 无参考图，用程序化高度场/体积场直接生成油画感纯 SVG
  verify  纯矢量红线机检（零位图 / 零外链 / 零占位 / 笔触密度与平涂）

stdout 统一输出单行 JSON；人类可读信息一律不写 stdout。
退出码：0=成功 / 1=业务失败或机检不通过 / 2=用法错误。

算法要点（详见 references/svg-brushstroke-painting.md）：
  1. Scharr 梯度 + 高斯结构张量得到每像素切线角与相干度；
  2. 笔触沿切线追踪 4–7 节点，遇强梯度/强色差提前收笔；
  3. 锥形变宽闭合二次贝塞尔轮廓（两头尖、中段饱满、带手绘弧度）；
  4. Pass 0–3 分层铺底/空气透视/体积塑形/晕涂，Pass 4 用渲染缓冲与参考
     图的误差图驱动加密，优先补画差异最大的眼睛、嘴角、手指与发丝；
  5. 色板约束 + CIELAB 邻近色抖动，远看成画、近看每笔冷暖微差。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
import xml.etree.ElementTree as ET

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import cv2
import numpy as np

SVG_NS = "http://www.w3.org/2000/svg"
HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{3,8})\b")
COLOR_ATTR_RE = re.compile(r'(?:fill|stroke)\s*=\s*"([^"]+)"')
NUM_RE = re.compile(r"[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?")
LAYER_IDS = (
    "pass-0-underpainting",
    "pass-1-atmosphere",
    "pass-2-masses",
    "pass-3-sfumato",
    "pass-4-details",
)
# 每一遍的笔触占比（总和 1.0）
# Pass 0 提高占比并用高不透明度宽笔闭合铺底；Pass 4 保留最大预算精修五官/双手。
PASS_FRACS = (0.08, 0.11, 0.17, 0.21, 0.43)

PALETTES = {
    "renaissance": [
        "#16110c", "#1f1811", "#2a2017", "#35281b", "#40301f", "#4c3925",
        "#5a432b", "#684e31", "#7a5c39", "#8d6b44", "#a37f52", "#b89463",
        "#cba97a", "#dcbe92", "#e8cfa6", "#f0dcb8", "#b98960", "#c69a70",
        "#d2ab80", "#dbbc93", "#e5c9a3", "#9c6b47", "#845434", "#6d4429",
        "#3b4330", "#4a5236", "#5b6442", "#6d7650", "#7f8a5f", "#93a074",
        "#5e6b4e", "#40575a", "#4d696a", "#5f7d7a", "#76938a", "#8fa89e",
        "#a9bcae", "#b9c8b6", "#7a3b24", "#8d4a2c", "#a35c33", "#c07a45",
        "#d8a05e", "#e6b878", "#302a1d", "#242017",
    ],
    "impressionist": [
        "#2b4a6f", "#3f6b91", "#5a8fb0", "#7fb3c9", "#a8cfd6", "#d9e6d2",
        "#f2e2b6", "#f6d27a", "#f0b04e", "#e88a3a", "#dd6b2f", "#c94f36",
        "#a93c47", "#8a3a5c", "#6c4a76", "#4f5a89", "#3a6b5a", "#4f8a63",
        "#6fa86f", "#93c273", "#bfd68a", "#e6e2a0", "#f4f0cf", "#d9c3a0",
        "#b99a72", "#96765a", "#6d5a4a", "#4a4238", "#2e3b33", "#a8b8a0",
        "#c9d8c0", "#7a8a72",
    ],
    "ukiyoe": [
        "#0f1a2b", "#172a44", "#1e3a5f", "#274d78", "#35628f", "#4a7aa6",
        "#6a97bd", "#8fb4cf", "#c3d9e4", "#e8f0ec", "#f4f0da", "#ead9ae",
        "#d9b877", "#c49a4f", "#a97c35", "#8c5f28", "#6f4a22", "#53361c",
        "#c44b32", "#d95e3b", "#e57a45", "#b83a2c", "#8f2a24", "#f0d8c0",
        "#e0b89a", "#c99a7a", "#8a6a52", "#5c4738", "#3a2e26", "#2b241f",
        "#7a8b7a", "#5c6b5f",
    ],
}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")


def fail(error: str, code: int = 1, **extra) -> int:
    payload = {"ok": False, "error": error}
    payload.update(extra)
    emit(payload)
    return code


def hex_to_rgb(value: str) -> np.ndarray:
    s = value.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        raise ValueError(f"非法色值: {value}")
    return np.array([int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)],
                    dtype=np.float32) / 255.0


def rgb_to_hex(rgb) -> str:
    c = np.clip(np.asarray(rgb, dtype=np.float32), 0.0, 1.0)
    return "#" + "".join(f"{int(round(float(v) * 255)):02x}" for v in c[:3])


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB(0–1) -> CIE Lab(D65)，支持 (…,3) 批量输入。"""
    c = np.asarray(rgb, dtype=np.float64)
    single = c.ndim == 1
    c = c.reshape(-1, 3)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ])
    xyz = lin @ m.T
    xyz /= np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    lab = np.stack([
        116.0 * f[:, 1] - 16.0,
        500.0 * (f[:, 0] - f[:, 1]),
        200.0 * (f[:, 1] - f[:, 2]),
    ], axis=1)
    return lab[0] if single else lab


def lab_to_rgb(lab: np.ndarray) -> np.ndarray:
    """CIE Lab(D65) -> sRGB(0–1)，支持 (…,3) 批量输入。"""
    v = np.asarray(lab, dtype=np.float64)
    single = v.ndim == 1
    v = v.reshape(-1, 3)
    fy = (v[:, 0] + 16.0) / 116.0
    fx = fy + v[:, 1] / 500.0
    fz = fy - v[:, 2] / 200.0
    xyz = np.stack([
        np.where(fx ** 3 > 0.008856, fx ** 3, (fx - 16.0 / 116.0) / 7.787),
        np.where(fy ** 3 > 0.008856, fy ** 3, (fy - 16.0 / 116.0) / 7.787),
        np.where(fz ** 3 > 0.008856, fz ** 3, (fz - 16.0 / 116.0) / 7.787),
    ], axis=1) * np.array([0.95047, 1.0, 1.08883])
    m_inv = np.array([
        [3.2404542, -1.5371385, -0.4985314],
        [-0.9692660, 1.8760108, 0.0415560],
        [0.0556434, -0.2040259, 1.0572252],
    ])
    lin = xyz @ m_inv.T
    lin = np.clip(lin, 0.0, 1.0)
    srgb = np.where(lin <= 0.0031308, 12.92 * lin,
                    1.055 * np.power(lin, 1.0 / 2.4) - 0.055)
    srgb = np.clip(srgb, 0.0, 1.0)
    return srgb[0] if single else srgb


def load_image_rgb(path: str) -> np.ndarray:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"输入图不存在: {path}")
    data = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"无法解码输入图: {path}")
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0


def fit_cover(img: np.ndarray, width: int, height: int) -> np.ndarray:
    """等比裁切到目标画幅，避免人物被拉伸变形。"""
    h, w = img.shape[:2]
    scale = max(width / float(w), height / float(h))
    nw, nh = max(width, int(round(w * scale))), max(height, int(round(h * scale)))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LANCZOS4
    resized = cv2.resize(img, (nw, nh), interpolation=interp)
    x0 = (nw - width) // 2
    y0 = (nh - height) // 2
    return np.ascontiguousarray(resized[y0:y0 + height, x0:x0 + width])


def luma(img: np.ndarray) -> np.ndarray:
    return (img[..., 0] * 0.299 + img[..., 1] * 0.587 +
            img[..., 2] * 0.114).astype(np.float32)


def sample_color(img: np.ndarray, x: float, y: float) -> np.ndarray:
    h, w = img.shape[:2]
    x = min(max(float(x), 0.0), w - 1.001)
    y = min(max(float(y), 0.0), h - 1.001)
    x0, y0 = int(x), int(y)
    fx, fy = x - x0, y - y0
    c = (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy) +
         img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)
    return np.asarray(c, dtype=np.float32)


# ---------------------------------------------------------------------------
# 结构张量流场
# ---------------------------------------------------------------------------
def structure_field(rgb: np.ndarray, diag_scale: float = 1.0) -> dict:
    """强平滑 ETF 方向场 + 低梯度水平引导。

    1. 结构张量用 10–16px 大尺度高斯平滑，抹平龟裂纹与笔毛级噪点；
    2. 相干度加权双角向量传播方向，只让真实结构影响笔触；
    3. 低梯度/低相干区平滑插值向水平 ±12° 的柔和微斜走向；
    4. 返回切线角/相干度/梯度幅值/背景权重供追踪与采样使用。
    """
    h, w = rgb.shape[:2]
    gray_s = cv2.GaussianBlur(luma(rgb), (0, 0), max(1.0, 2.4 * diag_scale))
    gx = cv2.Scharr(gray_s, cv2.CV_32F, 1, 0)
    gy = cv2.Scharr(gray_s, cv2.CV_32F, 0, 1)

    # ① 大尺度结构张量（1200×1600 时 σ≈11.5，落在 10–16 区间）
    sigma_t = float(np.clip(11.5 * diag_scale, 9.5, 16.0))
    jxx = cv2.GaussianBlur(gx * gx, (0, 0), sigma_t)
    jyy = cv2.GaussianBlur(gy * gy, (0, 0), sigma_t)
    jxy = cv2.GaussianBlur(gx * gy, (0, 0), sigma_t)
    denom = jxx + jyy + 1e-8
    grad_angle = 0.5 * np.arctan2(2.0 * jxy, jxx - jyy)
    coh_raw = np.clip(
        np.sqrt((jxx - jyy) ** 2 + 4.0 * jxy ** 2) / denom, 0.0, 1.0)
    theta_raw = (grad_angle + math.pi * 0.5).astype(np.float32)

    # ② 相干度加权双角向量平滑：方向只在有结构处传播
    sigma_dir = max(3.0, 6.0 * diag_scale)
    c2 = cv2.GaussianBlur((np.cos(2.0 * theta_raw) * coh_raw).astype(np.float32),
                          (0, 0), sigma_dir)
    s2 = cv2.GaussianBlur((np.sin(2.0 * theta_raw) * coh_raw).astype(np.float32),
                          (0, 0), sigma_dir)
    wsum = cv2.GaussianBlur(coh_raw.astype(np.float32), (0, 0), sigma_dir)
    theta_s = (0.5 * np.arctan2(s2, c2)).astype(np.float32)
    coh_s = np.clip(np.sqrt(c2 * c2 + s2 * s2) / (wsum + 1e-6), 0.0, 1.0)

    # ③ 低梯度 / 低相干区：插值向柔和水平或 ±12° 微斜走向
    gmag = np.sqrt(np.maximum(jxx + jyy, 0.0)).astype(np.float32)
    hi = float(np.percentile(gmag, 99.0)) + 1e-6
    gmag_n = np.clip(gmag / hi, 0.0, 1.5).astype(np.float32)
    gm_low = cv2.GaussianBlur(gmag_n, (0, 0), max(6.0, 12.0 * diag_scale))
    gm_low = gm_low / (float(np.percentile(gm_low, 98.0)) + 1e-6)
    low_grad = 1.0 - _smoothstep(0.06, 0.34, gm_low)
    low_coh = 1.0 - _smoothstep(0.05, 0.40, coh_s)
    dark = np.clip(
        (0.40 - cv2.GaussianBlur(luma(rgb), (0, 0), max(3.0, 6.0 * diag_scale)))
        / 0.40, 0.0, 1.0)
    # 暗部（头发、衣料）保留结构走向，不强行拉平
    low = np.clip((low_grad * low_coh) * (1.0 - 0.72 * dark),
                  0.0, 1.0) ** 0.9

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / max(w - 1, 1)
    yn = yy / max(h - 1, 1)
    tilt = 0.205 * (0.68 * np.sin(2.0 * math.pi * xn + 0.55) +
                    0.32 * np.sin(2.0 * math.pi * yn * 1.7 + 1.25))
    tilt = np.clip(tilt, -0.209, 0.209).astype(np.float32)
    theta = _blend_orientation(theta_s, tilt, low * 0.92)
    coh = (coh_s * (1.0 - 0.78 * low)).astype(np.float32)

    # ④ 空气透视背景权重：上方 + 低边缘高频 + 弱梯度
    lap = cv2.GaussianBlur(np.abs(cv2.Laplacian(gray_s, cv2.CV_32F)),
                           (0, 0), max(3.0, 8.0 * diag_scale))
    lap = np.clip(lap / (float(np.percentile(lap, 95.0)) + 1e-6), 0.0, 1.0)
    gm_bg = cv2.GaussianBlur(gmag_n, (0, 0), max(8.0, 18.0 * diag_scale))
    gm_bg = np.clip(gm_bg / (float(np.percentile(gm_bg, 97.0)) + 1e-6), 0.0, 1.0)
    vert = np.clip(1.18 - 1.05 * yn, 0.0, 1.0)
    bg = (0.32 + 0.68 * vert) * (1.0 - 0.55 * lap) * (1.0 - 0.45 * gm_bg)
    bg = cv2.GaussianBlur(bg.astype(np.float32), (0, 0),
                          max(8.0, 14.0 * diag_scale))
    bg = np.clip(bg / (float(np.percentile(bg, 98.0)) + 1e-6), 0.0, 1.0)

    return {
        "theta": theta,
        "coh": coh,
        "gmag": gmag_n,
        "gdir": grad_angle.astype(np.float32),
        "bg": bg.astype(np.float32),
    }


def _flow_at(field: dict, x: float, y: float) -> tuple[float, float]:
    th, coh = field["theta"], field["coh"]
    h, w = th.shape[:2]
    xi = int(round(x))
    yi = int(round(y))
    xi = 0 if xi < 0 else w - 1 if xi >= w else xi
    yi = 0 if yi < 0 else h - 1 if yi >= h else yi
    return float(th[yi, xi]), float(coh[yi, xi])


def _align(theta: float, direction: float) -> float:
    return theta + math.pi if math.cos(theta - direction) < 0.0 else theta


def _lerp_angle(a: float, b: float, t: float) -> float:
    d = math.atan2(math.sin(b - a), math.cos(b - a))
    return a + d * t


def _pixel_scalar(arr: np.ndarray, x: float, y: float) -> float:
    h, w = arr.shape[:2]
    xi = min(max(int(round(x)), 0), w - 1)
    yi = min(max(int(round(y)), 0), h - 1)
    return float(arr[yi, xi])


def _wrap_angle(a: float) -> float:
    return math.atan2(math.sin(a), math.cos(a))


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-9), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _blend_orientation(a: np.ndarray, b, t: np.ndarray) -> np.ndarray:
    """在双角空间按 t 混合两个线方向（自动处理 mod π）。"""
    ca, sa = np.cos(2.0 * a), np.sin(2.0 * a)
    cb, sb = np.cos(2.0 * b), np.sin(2.0 * b)
    return (0.5 * np.arctan2((1.0 - t) * sa + t * sb,
                             (1.0 - t) * ca + t * cb)).astype(np.float32)


def trace_stroke(cx: float, cy: float, base_angle: float, length: float,
                 n_pts: int, field: dict, ref_barrier: np.ndarray,
                 rng: np.random.Generator, follow: float = 0.9,
                 bend: float = 0.0, color_tol: float = 0.16,
                 edge_stop: float = 0.7, ref_lab: np.ndarray | None = None,
                 max_delta: float = 24.0,
                 max_turn: float = math.radians(16.0)) -> list[tuple[float, float]]:
    """沿局部切线流场追踪笔触中心线。

    每步执行两条硬约束：
      ① 与起笔色的 CIELAB ΔE 超过 ``max_delta`` 立刻截断（Color-Stop）；
      ② 相邻两步的转向角钳制在 ``max_turn``（默认 16°），杜绝弯钩/折返尖刺。
    """
    h, w = ref_barrier.shape[:2]
    start_color = sample_color(ref_barrier, cx, cy)
    start_lab = sample_color(ref_lab, cx, cy) if ref_lab is not None else None
    n_pts = int(np.clip(n_pts, 4, 7))
    fwd = (n_pts - 1) // 2
    bwd = (n_pts - 1) - fwd
    half = max(3.0, length * 0.5)
    step = half / max(1, max(fwd, bwd))
    max_steps = max(fwd, bwd)
    bend_sign = -1.0 if rng.random() < 0.5 else 1.0
    bend_total = bend * bend_sign

    def march(count: int, direction: float) -> list[tuple[float, float]]:
        x, y = cx, cy
        a = direction
        th0, coh0 = _flow_at(field, x, y)
        if coh0 > 0.12:
            a = _lerp_angle(a, _align(th0, a), follow * min(1.0, coh0 * 1.7))
        pts: list[tuple[float, float]] = [(x, y)]
        for k in range(count):
            u = (k + 1.0) / max(1, max_steps)
            th, coh = _flow_at(field, x, y)
            if coh > 0.12:
                cand = _align(th, a)
                turn = _wrap_angle(cand - a)
                a += float(np.clip(turn, -max_turn, max_turn)) * \
                    follow * min(1.0, coh * 1.7)
            local_bend = bend_total * (0.35 + 0.65 * u) * (1.0 - 0.72 * coh)
            ang = a + float(np.clip(_wrap_angle(local_bend), -max_turn, max_turn))
            nx = x + step * math.cos(ang)
            ny = y + step * math.sin(ang)
            if nx < 1.0 or nx > w - 2.0 or ny < 1.0 or ny > h - 2.0:
                break
            # 强边缘：梯度方向与前进方向接近正交时禁止跨边涂抹
            gm = _pixel_scalar(field["gmag"], nx, ny)
            if gm > edge_stop:
                gd = _pixel_scalar(field["gdir"], nx, ny)
                if abs(math.cos(ang - gd)) > 0.55:
                    break
            # 色差截断：精细层用 CIELAB ΔE，粗层退回 RGB 平均差
            if start_lab is not None:
                de = float(np.linalg.norm(sample_color(ref_lab, nx, ny) - start_lab))
                if de > max_delta:
                    break
            elif float(np.abs(sample_color(ref_barrier, nx, ny) -
                              start_color).mean()) > color_tol:
                break
            x, y = nx, ny
            a = ang
            pts.append((x, y))
        return pts

    forward = march(fwd, base_angle)
    backward = march(bwd, base_angle + math.pi)
    pts = list(reversed(backward)) + forward[1:]
    if len(pts) < 3:
        d = base_angle
        dx, dy = math.cos(d), math.sin(d)
        pts = [(cx - dx * half * 0.45, cy - dy * half * 0.45),
               (cx, cy),
               (cx + dx * half * 0.45, cy + dy * half * 0.45)]
    return pts


def build_tapered_stroke(pts: list[tuple[float, float]], wmax: float,
                         belly_skew: float = 0.0) -> tuple[str, list[tuple[float, float]]]:
    """由中心线生成锥形变宽闭合二次贝塞尔轮廓与栅格近似多边形。"""
    n = len(pts)
    left: list[tuple[float, float]] = []
    right: list[tuple[float, float]] = []
    for i, (x, y) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - x, pts[1][1] - y
        elif i == n - 1:
            dx, dy = x - pts[i - 1][0], y - pts[i - 1][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        ln = math.hypot(dx, dy)
        if ln < 1e-6:
            nx, ny = 0.0, 1.0
        else:
            nx, ny = -dy / ln, dx / ln
        t = i / max(1, n - 1)
        profile = math.sin(math.pi * t) ** 0.55
        asym = max(0.25, 1.0 + belly_skew * (2.0 * t - 1.0))
        half = max(0.10, 0.5 * wmax * profile * asym)
        left.append((x + nx * half, y + ny * half))
        right.append((x - nx * half, y - ny * half))
    boundary = left + right[-2:0:-1]  # 去掉两端重复点，形成闭合环
    m = len(boundary)
    mids = [((boundary[i][0] + boundary[(i + 1) % m][0]) * 0.5,
             (boundary[i][1] + boundary[(i + 1) % m][1]) * 0.5) for i in range(m)]
    start = mids[-1]
    parts = [f"M{start[0]:.1f} {start[1]:.1f}"]
    poly: list[tuple[float, float]] = []
    for i in range(m):
        p = boundary[i]
        q = mids[i]
        parts.append(f"Q{p[0]:.1f} {p[1]:.1f} {q[0]:.1f} {q[1]:.1f}")
        prev = start if i == 0 else mids[i - 1]
        poly.append((0.25 * prev[0] + 0.5 * p[0] + 0.25 * q[0],
                     0.25 * prev[1] + 0.5 * p[1] + 0.25 * q[1]))
        poly.append(q)
    parts.append("Z")
    return "".join(parts), poly


# ---------------------------------------------------------------------------
# 栅格渲染缓冲：只为误差驱动采样服务，不参与交付
# ---------------------------------------------------------------------------
def raster_blend(canvas: np.ndarray, poly: list[tuple[float, float]],
                 color: np.ndarray, alpha: float) -> None:
    h, w = canvas.shape[:2]
    pts = np.asarray(poly, dtype=np.float32)
    x0 = max(0, int(math.floor(float(pts[:, 0].min()))) - 2)
    x1 = min(w, int(math.ceil(float(pts[:, 0].max()))) + 3)
    y0 = max(0, int(math.floor(float(pts[:, 1].min()))) - 2)
    y1 = min(h, int(math.ceil(float(pts[:, 1].max()))) + 3)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return
    mask = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
    shifted = np.round((pts - np.array([x0, y0], dtype=np.float32)) * 16.0).astype(np.int32)
    cv2.fillPoly(mask, [shifted], 255, lineType=cv2.LINE_AA, shift=4)
    a = (mask.astype(np.float32) * (alpha / 255.0))[..., None]
    roi = canvas[y0:y1, x0:x1]
    roi *= 1.0 - a
    roi += color.reshape(1, 1, 3) * a


def error_small(canvas: np.ndarray, target: np.ndarray, scale: int = 4) -> np.ndarray:
    diff = np.abs(canvas - target).mean(axis=2)
    diff = cv2.GaussianBlur(diff.astype(np.float32), (0, 0), 1.8)
    h, w = diff.shape[:2]
    return cv2.resize(diff, (max(8, w // scale), max(8, h // scale)),
                      interpolation=cv2.INTER_AREA)


def sample_positions(rng: np.random.Generator, weights: np.ndarray,
                     count: int, out_w: int | None = None,
                     out_h: int | None = None) -> list[tuple[float, float]]:
    """按权重图（误差/背景/暗部）抽位置，并映射回输出画布坐标。"""
    h, w = weights.shape
    out_w = int(out_w if out_w is not None else w)
    out_h = int(out_h if out_h is not None else h)
    flat = np.asarray(weights, dtype=np.float64).ravel()
    flat = np.where(np.isfinite(flat), flat, 0.0)
    flat = np.maximum(flat, 0.0)
    total = float(flat.sum())
    if total <= 1e-12:
        idx = rng.integers(0, flat.size, count)
    else:
        cdf = np.cumsum(flat)
        cdf /= cdf[-1]
        idx = np.searchsorted(cdf, rng.random(count))
        idx = np.clip(idx, 0, flat.size - 1)
    sx = out_w / w
    sy = out_h / h
    out = []
    for k in idx:
        iy, ix = int(k) // w, int(k) % w
        out.append((min(max((ix + 0.15 + rng.random() * 0.7) * sx, 0.0),
                        out_w - 1.0),
                    min(max((iy + 0.15 + rng.random() * 0.7) * sy, 0.0),
                        out_h - 1.0)))
    return out


def jittered_grid_positions(rng: np.random.Generator, width: int, height: int,
                            count: int) -> list[tuple[float, float]]:
    """抖动网格保证全幅覆盖，避免纯随机造成的大片漏白。"""
    cols = max(1, int(round(math.sqrt(max(1, count) * width / max(1, height)))))
    rows = max(1, int(math.ceil(count / cols)))
    cells = [(c, r) for r in range(rows) for c in range(cols)]
    order = rng.permutation(len(cells))[:count]
    cw, ch = width / cols, height / rows
    out = []
    for oi in order:
        c, r = cells[int(oi)]
        out.append(((c + rng.uniform(0.08, 0.92)) * cw,
                    (r + rng.uniform(0.08, 0.92)) * ch))
    while len(out) < count:
        out.append((rng.uniform(0, width), rng.uniform(0, height)))
    return out


def staggered_grid_positions(rng: np.random.Generator, width: int, height: int,
                             count: int) -> list[tuple[float, float]]:
    """密排错位网格：奇数行横移半格，让宽笔铺底相互咬合、零暗缝。"""
    if count <= 0:
        return []
    aspect = max(0.05, width / max(1.0, height))
    cols = max(1, int(round(math.sqrt(count * aspect))))
    rows = max(1, int(math.ceil(count / cols)))
    cw, ch = width / cols, height / rows
    cells = [(c, r) for r in range(rows) for c in range(cols)]
    order = rng.permutation(len(cells))[:count]
    out: list[tuple[float, float]] = []
    for oi in order:
        c, r = cells[int(oi)]
        ox = 0.5 if (r % 2) else 0.0
        x = (c + 0.5 + ox + rng.uniform(-0.16, 0.16)) * cw
        y = (r + 0.5 + rng.uniform(-0.16, 0.16)) * ch
        out.append((min(max(x, 0.5), width - 1.0),
                    min(max(y, 0.5), height - 1.0)))
    while len(out) < count:
        out.append((rng.uniform(0, width), rng.uniform(0, height)))
    return out


def detail_saliency(rgb: np.ndarray, diag_scale: float) -> tuple[np.ndarray, np.ndarray]:
    """局部对比度/细节显着性：Sobel + Laplacian + 局部方差，叠加肖像先验。

    返回 (saliency, focus)：focus 是五官/双手区域的温和增益掩膜，
    用于统计中细笔触预算是否落在人脸与手上。
    """
    gray = luma(rgb)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.sqrt(gx * gx + gy * gy)
    mag = np.clip(mag / (float(np.percentile(mag, 99.0)) + 1e-6), 0.0, 1.5)
    lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F))
    lap = np.clip(lap / (float(np.percentile(lap, 99.0)) + 1e-6), 0.0, 1.5)
    sig = max(1.2, 2.6 * diag_scale)
    mu = cv2.GaussianBlur(gray, (0, 0), sig)
    var = cv2.GaussianBlur(gray * gray, (0, 0), sig) - mu * mu
    var = np.clip(var, 0.0, None)
    var = np.clip(var / (float(np.percentile(var, 99.0)) + 1e-6), 0.0, 1.5)
    sal = (0.46 * mag + 0.30 * lap + 0.24 * var).astype(np.float32)
    sal = cv2.GaussianBlur(sal, (0, 0), max(1.0, 2.2 * diag_scale))

    h, w = gray.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / max(w - 1, 1)
    yn = yy / max(h - 1, 1)
    face = np.exp(-(((xn - 0.49) / 0.155) ** 2 + ((yn - 0.255) / 0.165) ** 2))
    hands = np.exp(-(((xn - 0.46) / 0.21) ** 2 + ((yn - 0.795) / 0.085) ** 2))
    focus = np.clip(face + 0.75 * hands, 0.0, 1.0).astype(np.float32)
    sal = sal * (1.0 + 0.85 * face + 0.55 * hands)
    sal = np.clip(sal / (float(np.percentile(sal, 99.0)) + 1e-6), 0.0, 1.5)
    return sal.astype(np.float32), focus


def residual_small(canvas: np.ndarray, target: np.ndarray,
                   diag_scale: float, scale: int = 4) -> np.ndarray:
    """实时画布与逐层模糊目标的真实色彩残差，降采样供权重采样。"""
    diff = np.abs(canvas - target).mean(axis=2)
    diff = cv2.GaussianBlur(diff.astype(np.float32), (0, 0),
                            max(1.0, 1.8 * diag_scale))
    h, w = diff.shape[:2]
    return cv2.resize(diff, (max(8, w // scale), max(8, h // scale)),
                      interpolation=cv2.INTER_AREA)


# ---------------------------------------------------------------------------
# 色板与 CIELAB 抖动
# ---------------------------------------------------------------------------
def extract_palette(rgb: np.ndarray, k: int = 30, seed: int = 42) -> np.ndarray:
    h, w = rgb.shape[:2]
    small = cv2.resize(rgb, (max(8, w // 6), max(8, h // 6)),
                       interpolation=cv2.INTER_AREA)
    pixels = small.reshape(-1, 3).astype(np.float32)
    if len(pixels) > 24000:
        idx = np.random.default_rng(seed).choice(len(pixels), 24000, replace=False)
        pixels = pixels[idx]
    cv2.setRNGSeed(int(seed))
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 12, 0.5)
    _compact, labels, centers = cv2.kmeans(
        pixels, int(k), None, criteria, 2, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.ravel(), minlength=int(k)).astype(np.float64)
    order = np.argsort(-counts)
    return np.clip(centers[order], 0.0, 1.0)


def resolve_palette(name: str, rgb: np.ndarray, seed: int) -> tuple[np.ndarray, str]:
    key = (name or "auto").strip()
    low = key.lower()
    if low == "auto":
        return extract_palette(rgb, 30, seed), "auto"
    if low in PALETTES:
        return np.stack([hex_to_rgb(c) for c in PALETTES[low]]), low
    if os.path.isfile(key):
        with open(key, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list) or not data:
            raise ValueError("自定义色板 JSON 必须是非空色值数组")
        return np.stack([hex_to_rgb(str(c)) for c in data]), os.path.basename(key)
    raise ValueError(
        f"未知色板: {name}（可选 auto/renaissance/impressionist/ukiyoe 或 JSON 色板路径）")


def style_color(rgb: np.ndarray, pal_lab: np.ndarray, pal_rgb: np.ndarray,
                strength: float, jitter: float, rng: np.random.Generator,
                atmo: float = 0.0, jitter_mult: float = 1.0,
                tone: np.ndarray | None = None) -> tuple[np.ndarray, str]:
    """目标色 -> Lab 色板吸附 + 空气透视漂移 + 受控邻近色抖动。

    ``tone`` 是极克制的色温润色（renaissance 只用 +0.5/+1.4 的暖偏移），
    色板吸附强度本身压到 0.02–0.10，保证肤色与天空蓝绿忠实于原图。
    """
    lab = rgb_to_lab(np.clip(rgb, 0.0, 1.0))
    if atmo > 0.0:
        lab = lab.copy()
        lab[1] *= (1.0 - 0.18 * atmo)
        lab[2] *= (1.0 - 0.18 * atmo)
        lab[1] += -0.9 * atmo
        lab[2] += -2.6 * atmo
        lab[0] += (58.0 - lab[0]) * 0.03 * atmo
    if tone is not None:
        lab = lab + np.asarray(tone, dtype=np.float64)
    if strength > 0.0 and pal_lab.size:
        nearest = int(np.argmin(np.sum((pal_lab - lab) ** 2, axis=1)))
        lab = lab * (1.0 - strength) + pal_lab[nearest] * strength
    sig = max(0.0, float(jitter)) * float(jitter_mult)
    if sig > 0.0:
        d_l = rng.normal(0.0, 14.0 * sig)
        d_a = rng.normal(0.0, 9.0 * sig) + rng.uniform(-5.0, 5.0) * sig
        d_b = rng.normal(0.0, 10.0 * sig) + rng.uniform(-5.0, 5.0) * sig * 1.2
        lab = lab + np.array([d_l, d_a, d_b])
        if lab[0] < 3.0:
            lab[0] = 3.0 + abs(d_l) * 0.25
    out = lab_to_rgb(lab)
    return out.astype(np.float32), rgb_to_hex(out)


# ---------------------------------------------------------------------------
# 主绘制管线
# ---------------------------------------------------------------------------
def allocate_strokes(total: int) -> list[int]:
    if total < len(PASS_FRACS):
        raise ValueError(f"strokes 至少为 {len(PASS_FRACS)}")
    counts = [max(1, int(round(f * total))) for f in PASS_FRACS]
    while sum(counts) > total:
        idx = int(np.argmax(counts))
        if counts[idx] <= 1:
            break
        counts[idx] -= 1
    while sum(counts) < total:
        counts[-1] += 1
    return counts


def paint_from_image(rgb: np.ndarray, width: int, height: int, strokes: int,
                     palette_name: str, jitter: float, atmosphere: float,
                     seed: int, title: str = "SVG brushstroke study",
                     ground_override: np.ndarray | None = None) -> tuple[str, dict]:
    """核心：给一张目标 RGB 图，输出五层笔触 SVG 文本与统计。"""
    rgb = np.ascontiguousarray(rgb[:height, :width])
    if rgb.shape[0] != height or rgb.shape[1] != width:
        rgb = fit_cover(rgb, width, height)
    rng = np.random.default_rng(seed)
    diag_scale = math.sqrt((width * height) / (1200.0 * 1600.0))
    field = structure_field(rgb, diag_scale)

    # 逐层减小的参考模糊半径：Pass 0 σ=16 的柔和铺底 → Pass 4 近乎原图
    refs = {
        0: cv2.GaussianBlur(rgb, (0, 0), max(3.0, 16.0 * diag_scale)),
        1: cv2.GaussianBlur(rgb, (0, 0), max(2.2, 7.0 * diag_scale)),
        2: cv2.GaussianBlur(rgb, (0, 0), max(1.4, 3.4 * diag_scale)),
        3: cv2.GaussianBlur(rgb, (0, 0), max(0.9, 1.6 * diag_scale)),
        4: cv2.GaussianBlur(rgb, (0, 0), max(0.45, 0.8 * diag_scale)),
    }
    ref_labs = {k: rgb_to_lab(v) for k, v in refs.items()}
    saliency, focus = detail_saliency(rgb, diag_scale)

    # 色板只做极克制的色温/微抖动润色，绝不粗暴量化偏色
    pal_rgb, pal_name = resolve_palette(palette_name, rgb, seed)
    pal_lab = rgb_to_lab(pal_rgb)
    tone = (np.array([0.8, 0.5, 1.3], dtype=np.float64)
            if pal_name == "renaissance" else None)

    # 暖色底布：兜底缝隙也应是暖褐而非纯黑
    mean_blur = refs[0].reshape(-1, 3).mean(axis=0)
    if ground_override is not None:
        ground_rgb = np.clip(np.asarray(ground_override, dtype=np.float32), 0, 1)
    else:
        gl = rgb_to_lab(mean_blur)
        gl = np.array([
            float(np.clip(gl[0] * 0.90 + 9.0, 36.0, 60.0)),
            float(gl[1] * 0.58 + 2.0),
            float(gl[2] * 0.66 + 8.0),
        ], dtype=np.float64)
        ground_rgb = lab_to_rgb(gl).astype(np.float32)
    ground_hex = rgb_to_hex(ground_rgb)
    canvas = np.ones((height, width, 3), dtype=np.float32) * ground_rgb.reshape(1, 1, 3)

    counts = allocate_strokes(strokes)
    # 每遍参数：节点数、长度、宽度、不透明度、参考层、色板强度、
    # 弯曲、RGB 色差门槛、边缘门槛、流场跟随、抖动倍率、Lab ΔE 截断、宽度倍率
    params = [
        dict(n=(5, 5), ln=(180, 290), wd=(40, 66), op=(0.88, 0.95), ref=0,
             snap=0.10, bend=0.018, tol=0.30, edge=1.20, follow=0.70,
             jm=0.85, dmax=55.0, wscale=1.60),
        dict(n=(6, 6), ln=(105, 180), wd=(22, 38), op=(0.55, 0.76), ref=1,
             snap=0.06, bend=0.020, tol=0.22, edge=0.95, follow=0.82,
             jm=1.00, dmax=40.0, wscale=1.00),
        dict(n=(6, 7), ln=(58, 112), wd=(8.5, 17.0), op=(0.74, 0.90), ref=2,
             snap=0.07, bend=0.022, tol=0.16, edge=0.72, follow=0.90,
             jm=0.80, dmax=30.0, wscale=1.00),
        dict(n=(5, 7), ln=(24, 52), wd=(3.6, 7.4), op=(0.30, 0.52), ref=3,
             snap=0.04, bend=0.024, tol=0.12, edge=0.60, follow=0.94,
             jm=0.52, dmax=24.0, wscale=1.00),
        dict(n=(5, 6), ln=(8, 22), wd=(1.6, 4.2), op=(0.50, 0.82), ref=4,
             snap=0.02, bend=0.020, tol=0.09, edge=0.50, follow=0.96,
             jm=0.34, dmax=20.0, wscale=1.00),
    ]

    layers: list[list[str]] = [[] for _ in PASS_FRACS]
    focus_total = 0
    focus_hits = 0

    def add_stroke(pass_idx: int, x: float, y: float, p: dict,
                   width_scale: float = 1.0, length_scale: float = 1.0,
                   jm_override: float | None = None,
                   snap_override: float | None = None,
                   alpha_override: float | None = None) -> dict:
        nonlocal focus_total, focus_hits
        detail = min(1.0, _pixel_scalar(field["gmag"], x, y))
        if pass_idx >= 2:
            width_scale *= 1.0 - 0.24 * detail
            length_scale *= 1.0 - 0.20 * detail
        length = rng.uniform(*p["ln"]) * length_scale * diag_scale
        wmax = rng.uniform(*p["wd"]) * width_scale * p["wscale"] * diag_scale
        npts = int(rng.integers(p["n"][0], p["n"][1] + 1))
        th, coh = _flow_at(field, x, y)
        if coh > 0.20:
            base = th + rng.normal(0.0, 0.07)
        else:
            base = rng.normal(0.0, 0.15 if pass_idx <= 1 else 0.22)
        pts = trace_stroke(x, y, base, length, npts, field, refs[pass_idx], rng,
                           follow=p["follow"], bend=p["bend"],
                           color_tol=p["tol"], edge_stop=p["edge"],
                           ref_lab=ref_labs[pass_idx], max_delta=p["dmax"])
        belly = rng.uniform(-0.28, 0.28)
        d, poly = build_tapered_stroke(pts, wmax, belly)

        cx = sum(q[0] for q in pts) / len(pts)
        cy = sum(q[1] for q in pts) / len(pts)
        col = sample_color(refs[pass_idx], cx, cy)
        atmo_w = 0.0
        if pass_idx == 1:
            atmo_w = float(atmosphere) * _pixel_scalar(field["bg"], cx, cy)
        elif pass_idx == 2:
            atmo_w = float(atmosphere) * 0.30 * _pixel_scalar(field["bg"], cx, cy)
        atmo_w = float(np.clip(atmo_w, 0.0, 1.0))
        snap = float(np.clip(p["snap"] if snap_override is None else snap_override,
                             0.0, 0.95))
        jm = p["jm"] if jm_override is None else jm_override
        rgb_col, hex_col = style_color(col, pal_lab, pal_rgb, snap, jitter, rng,
                                       atmo=atmo_w, jitter_mult=jm, tone=tone)
        alpha = float(rng.uniform(*p["op"]) if alpha_override is None
                      else alpha_override)
        layers[pass_idx].append(
            f'<path d="{d}" fill="{hex_col}" fill-opacity="{alpha:.2f}"/>')
        raster_blend(canvas, poly, rgb_col, alpha)

        if pass_idx >= 3:
            focus_total += 1
            if _pixel_scalar(focus, cx, cy) > 0.28:
                focus_hits += 1
        return {"x": cx, "y": cy, "w": wmax, "hex": hex_col}

    # ---------------- Pass 0：密排错位宽笔 100% 闭合铺底 ----------------
    p0 = params[0]
    for x, y in staggered_grid_positions(rng, width, height, counts[0]):
        add_stroke(0, x, y, p0)

    # ---------------- Pass 1–4：残差 × 显着性驱动逐层加密 ----------------
    for pass_idx in (1, 2, 3, 4):
        p = params[pass_idx]
        remaining = counts[pass_idx]
        batch = 64 if pass_idx == 4 else 88
        produced = 0
        while produced < remaining:
            take = min(batch, remaining - produced)
            err = residual_small(canvas, refs[pass_idx], diag_scale, 4)
            eh, ew = err.shape
            sal_s = cv2.resize(saliency, (ew, eh), interpolation=cv2.INTER_AREA)
            if pass_idx == 1:
                bg_s = cv2.resize(field["bg"], (ew, eh),
                                  interpolation=cv2.INTER_AREA)
                wgt = (np.power(err + 1e-5, 1.15) *
                       (0.30 + 1.60 * bg_s) * (0.65 + 0.55 * sal_s))
            elif pass_idx == 2:
                wgt = np.power(err + 1e-5, 1.45) * (0.45 + 1.25 * sal_s)
            elif pass_idx == 3:
                wgt = np.power(err + 1e-5, 1.25) * (0.50 + 1.15 * sal_s)
                # 留一点均匀底噪，保证晕涂层仍是全幅罩染而非只补局部
                wgt = wgt / (float(wgt.max()) + 1e-9) + 0.045
            else:
                wgt = np.power(err + 1e-5, 1.95) * (0.35 + 1.85 * sal_s)
            wgt = wgt / (float(wgt.max()) + 1e-9)
            wgt = cv2.GaussianBlur(wgt.astype(np.float32), (0, 0), 1.0)
            spots = sample_positions(rng, wgt + 1e-4, take,
                                     out_w=width, out_h=height)
            for sx, sy in spots:
                x = float(np.clip(sx + rng.normal(0, 1.4), 1, width - 2))
                y = float(np.clip(sy + rng.normal(0, 1.4), 1, height - 2))
                gm = _pixel_scalar(field["gmag"], x, y)
                if pass_idx >= 3:
                    ws = float(np.clip(1.05 - 0.35 * gm, 0.70, 1.10))
                    ls = float(np.clip(1.00 - 0.18 * gm, 0.80, 1.05))
                else:
                    ws = float(np.clip(1.02 - 0.20 * gm, 0.75, 1.05))
                    ls = float(np.clip(1.00 - 0.12 * gm, 0.85, 1.02))
                add_stroke(pass_idx, x, y, p, width_scale=ws, length_scale=ls)
                produced += 1

    # ---------------- 组装 SVG ----------------
    def group(pass_idx: int) -> str:
        body = "\n".join(layers[pass_idx])
        return f'<g id="{LAYER_IDS[pass_idx]}" data-pass="{pass_idx}">\n{body}\n</g>'

    svg = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="{SVG_NS}" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">\n'
        f"<title>{title}</title>\n"
        f'<rect id="ground-base" data-role="ground" x="0" y="0" '
        f'width="{width}" height="{height}" fill="{ground_hex}"/>\n'
        + "\n".join(group(i) for i in range(len(PASS_FRACS))) + "\n</svg>\n"
    )
    stats = {
        "width": width,
        "height": height,
        "strokes": sum(counts),
        "passes": dict(zip(LAYER_IDS, counts)),
        "palette": pal_name,
        "palette_colors": int(len(pal_rgb)),
        "ground": ground_hex,
        "detail_focus_ratio": (round(focus_hits / focus_total, 3)
                               if focus_total else 0.0),
    }
    return svg, stats


# ---------------------------------------------------------------------------
# compose：程序化目标图
# ---------------------------------------------------------------------------
def _fbm(rng: np.random.Generator, width: int, height: int, cell: float,
         octaves: int = 4) -> np.ndarray:
    out = np.zeros((height, width), dtype=np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        gw = max(2, int(width / (cell * (2 ** o))))
        gh = max(2, int(height / (cell * (2 ** o))))
        grid = rng.random((gh, gw)).astype(np.float32)
        out += amp * cv2.resize(grid, (width, height), interpolation=cv2.INTER_CUBIC)
        total += amp
        amp *= 0.52
    return np.clip(out / total, 0.0, 1.0)


def _mix(a, b, t):
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    t = np.asarray(t, dtype=np.float32)
    if t.ndim == 1:
        return a * (1.0 - t) + b * t
    if t.ndim == 2:
        t = t[..., None]
    if a.ndim == 1:
        a = a.reshape(1, 1, 3)
    if b.ndim == 1:
        b = b.reshape(1, 1, 3)
    return a * (1.0 - t) + b * t


def preset_landscape(width: int, height: int, rng: np.random.Generator) -> np.ndarray:
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    x = xx / max(width - 1, 1)
    y = yy / max(height - 1, 1)
    sky_top = np.array([0.16, 0.30, 0.40], np.float32)
    sky_hor = np.array([0.82, 0.74, 0.52], np.float32)
    img = np.ones((height, width, 3), np.float32)
    tsky = np.clip(y / 0.56, 0, 1) ** 0.9
    img[:] = _mix(sky_top, sky_hor, tsky)
    cloud = _fbm(rng, width, height, 34, 4)
    cloud_belt = np.exp(-((y - 0.30) / 0.16) ** 2) * np.clip(cloud * 1.4 - 0.35, 0, 1)
    img = _mix(img, np.array([0.94, 0.88, 0.73], np.float32), cloud_belt * 0.5)
    # 太阳与光晕
    sun_x, sun_y = 0.70, 0.30
    dist = np.sqrt(((x - sun_x) * 1.0) ** 2 + ((y - sun_y) * 0.75) ** 2)
    glow = np.exp(-(dist / 0.16) ** 2) * 0.55
    img = _mix(img, np.array([1.0, 0.86, 0.60], np.float32), glow)
    disc = np.clip((0.045 - dist) / 0.008, 0, 1) * 0.8
    img = _mix(img, np.array([1.0, 0.93, 0.72], np.float32), disc)
    # 远山脊线
    ridge_far = 0.455 + 0.020 * np.sin(x * 7.0 + 0.8) + 0.028 * (_fbm(rng, width, 1, 60, 2)[0] - 0.5)
    ridge_near = 0.492 + 0.030 * np.sin(x * 4.2 + 2.1) + 0.020 * np.sin(x * 11.0)
    m_far = np.clip((y - ridge_far) / 0.012, 0, 1)
    m_near = np.clip((y - ridge_near) / 0.010, 0, 1)
    far_col = np.array([0.42, 0.47, 0.44], np.float32)
    near_col = np.array([0.28, 0.35, 0.31], np.float32)
    mountain = np.clip(m_far * (1.0 - np.clip(y / 0.56, 0, 1) * 0.0), 0, 1)
    img = _mix(img, far_col, np.clip(m_far * 0.85, 0, 1) * (y < 0.56))
    img = _mix(img, near_col, np.clip(m_near * 0.9, 0, 1) * (y < 0.57))
    # 山体受光/背光
    slope = _fbm(rng, width, height, 22, 3)
    img = _mix(img, np.array([0.55, 0.57, 0.50], np.float32),
               np.clip((slope - 0.45) * 1.4, 0, 1) * np.clip(m_near - m_far, 0, 1) * 0.7)
    # 湖面
    lake = np.clip((y - 0.565) / 0.01, 0, 1) * np.clip((0.735 - y) / 0.01, 0, 1)
    lake_col = _mix(np.array([0.38, 0.52, 0.55], np.float32),
                    np.array([0.18, 0.30, 0.35], np.float32),
                    np.clip((y - 0.565) / 0.17, 0, 1))
    ripples = 0.05 * np.sin((y * 220.0) + np.sin(x * 16.0) * 2.0)
    img = _mix(img, np.clip(lake_col + ripples[..., None], 0, 1), lake)
    img = _mix(img, np.array([0.92, 0.85, 0.66], np.float32),
               lake * glow * 0.5)
    # 前景坡地
    fg_line = 0.70 + 0.045 * np.sin(x * 4.6 + 0.4) + 0.02 * (_fbm(rng, width, 1, 80, 2)[0] - 0.5)
    fg = np.clip((y - fg_line) / 0.012, 0, 1)
    soil = _fbm(rng, width, height, 18, 4)
    fg_col = _mix(np.array([0.33, 0.35, 0.17], np.float32),
                  np.array([0.55, 0.49, 0.24], np.float32), soil)
    img = _mix(img, fg_col, fg)
    # 蜿蜒小径
    trail_x = 0.58 + 0.10 * np.sin((y - 0.70) * 9.0) + 0.02 * np.sin(y * 30.0)
    trail = np.exp(-((x - trail_x) / 0.028) ** 2) * fg
    img = _mix(img, np.array([0.72, 0.63, 0.43], np.float32), trail * 0.7)
    # 前景树木（暗绿团块）
    for tx, th, tw in ((0.11, 0.20, 0.030), (0.19, 0.15, 0.024), (0.87, 0.17, 0.028)):
        base_y = fg_line[int(tx * (width - 1))]
        canopy = np.exp(-(((x - tx) / tw) ** 2 + ((y - (base_y - th)) / (th * 0.75)) ** 2) * 1.8)
        trunk = (np.abs(x - tx) < tw * 0.16) & (y > base_y - th * 0.9) & (y < base_y + 0.02)
        img = _mix(img, np.array([0.13, 0.20, 0.11], np.float32), np.clip(canopy * 0.9, 0, 1))
        img[trunk] = np.array([0.20, 0.14, 0.09], np.float32)
    # 顶层大气冷调 + 轻微暗角
    img = _mix(img, np.array([0.56, 0.63, 0.63], np.float32), 0.06)
    vign = np.clip(((x - 0.5) ** 2 + (y - 0.5) ** 2) * 0.55, 0, 0.28)
    img *= (1.0 - vign[..., None])
    return np.clip(img, 0.0, 1.0).astype(np.float32)


def preset_portrait(width: int, height: int, rng: np.random.Generator) -> np.ndarray:
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    x = xx / max(width - 1, 1)
    y = yy / max(height - 1, 1)
    # 暖褐背景
    bg_top = np.array([0.17, 0.17, 0.11], np.float32)
    bg_low = np.array([0.32, 0.27, 0.17], np.float32)
    img = np.ones((height, width, 3), np.float32)
    img[:] = _mix(bg_top, bg_low, np.clip(y / 1.0, 0, 1))
    halo = np.exp(-(((x - 0.50) / 0.30) ** 2 + ((y - 0.30) / 0.24) ** 2)) * 0.40
    img = _mix(img, np.array([0.55, 0.48, 0.30], np.float32), halo)
    grain = _fbm(rng, width, height, 26, 3)
    img = _mix(img, np.array([0.42, 0.37, 0.26], np.float32), (grain - 0.5) * 0.25)
    # 头发（先画，脸和身体压在上面）
    hx, hy = 0.50, 0.345
    hair_rx, hair_ry = 0.205, 0.255
    hd = ((x - hx) / hair_rx) ** 2 + ((y - hy) / hair_ry) ** 2
    hair_mask = np.clip((1.02 - hd) / 0.08, 0, 1)
    side = (np.exp(-((x - 0.315) / 0.045) ** 2) + np.exp(-((x - 0.685) / 0.045) ** 2))
    cascade = side * np.clip((y - 0.34) / 0.06, 0, 1) * np.clip((0.72 - y) / 0.05, 0, 1)
    hair_mask = np.clip(hair_mask + cascade * 0.85, 0, 1)
    hair_col = _mix(np.array([0.16, 0.11, 0.07], np.float32),
                    np.array([0.36, 0.26, 0.14], np.float32),
                    _fbm(rng, width, height, 14, 4))
    strand = 0.5 + 0.5 * np.sin(x * 260.0 + np.sin(y * 16.0) * 3.0)
    hair_col = _mix(hair_col, np.array([0.58, 0.44, 0.24], np.float32), strand * 0.16)
    img = _mix(img, hair_col, hair_mask)
    # 衣裙
    dress = (((x - 0.50) / 0.440) ** 2 + ((y - 0.86) / 0.360) ** 2 < 1.0)
    dress &= y > 0.585
    fold = 0.5 + 0.5 * np.sin((x - 0.5) * 42.0 + (y - 0.6) * 9.0)
    dress_col = _mix(np.array([0.09, 0.12, 0.11], np.float32),
                     np.array([0.22, 0.28, 0.24], np.float32), fold)
    dress_col = _mix(dress_col, np.array([0.35, 0.30, 0.15], np.float32),
                     np.clip((0.70 - x) * 0.6, 0, 1) * 0.25)
    img = np.where(dress[..., None], dress_col, img)
    # 脖子
    neck = (np.abs(x - 0.50) < 0.082) & (y > 0.49) & (y < 0.625)
    neck_shade = np.clip(1.0 - ((x - 0.50) / 0.085) ** 2, 0, 1)
    neck_col = _mix(np.array([0.55, 0.38, 0.26], np.float32),
                    np.array([0.83, 0.63, 0.44], np.float32), neck_shade * 0.85)
    img = np.where(neck[..., None], neck_col, img)
    # 头部（略旋转的椭球 + 左上方向光）
    ang = -0.05
    rx, ry = 0.156, 0.207
    px, py = x - hx, y - 0.345
    u = (px * math.cos(ang) + py * math.sin(ang)) / rx
    v = (-px * math.sin(ang) + py * math.cos(ang)) / ry
    d2 = u * u + v * v
    face = np.clip((1.0 - d2) / 0.05, 0, 1)
    z = np.sqrt(np.clip(1.0 - d2, 0.0, 1.0))
    nx, ny, nz = u, v, z
    lnorm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    light = (-0.45, -0.55, 0.70)
    lam = np.clip((nx * light[0] + ny * light[1] + nz * light[2]) / lnorm, 0, 1)
    skin_dark = np.array([0.46, 0.31, 0.20], np.float32)
    skin_light = np.array([0.95, 0.77, 0.55], np.float32)
    skin = _mix(skin_dark, skin_light, lam ** 1.25)
    cheek = np.exp(-(((x - 0.435) / 0.045) ** 2 + ((y - 0.395) / 0.045) ** 2)) * 0.20
    cheek += np.exp(-(((x - 0.565) / 0.045) ** 2 + ((y - 0.395) / 0.045) ** 2)) * 0.16
    skin = _mix(skin, np.array([0.83, 0.45, 0.32], np.float32), cheek)
    img = _mix(img, skin, face)
    # 眼睛
    for ex in (0.445, 0.555):
        eye = ((x - ex) / 0.035) ** 2 + ((y - 0.325) / 0.018) ** 2
        eye_m = np.clip((1.0 - eye) / 0.25, 0, 1)
        iris = ((x - ex) / 0.017) ** 2 + ((y - 0.327) / 0.015) ** 2 < 1
        img = _mix(img, np.array([0.24, 0.15, 0.09], np.float32), eye_m * 0.65)
        img[iris] = np.array([0.30, 0.20, 0.10], np.float32)
        pup = ((x - ex) / 0.007) ** 2 + ((y - 0.327) / 0.007) ** 2 < 1
        img[pup] = np.array([0.08, 0.05, 0.03], np.float32)
        gl = ((x - (ex - 0.006)) / 0.005) ** 2 + ((y - 0.321) / 0.005) ** 2 < 1
        img[gl] = np.array([0.92, 0.86, 0.72], np.float32)
        brow = ((x - ex) / 0.048) ** 2 + ((y - 0.293 - 0.010 * np.abs(x - ex) / 0.048) / 0.008) ** 2
        img = _mix(img, np.array([0.25, 0.17, 0.10], np.float32),
                   np.clip((1.0 - brow) / 0.4, 0, 1) * 0.55)
    # 鼻梁与鼻翼阴影
    nose_light = np.exp(-(((x - 0.502) / 0.014) ** 2 + ((y - 0.368) / 0.05) ** 2)) * 0.35
    img = _mix(img, np.array([1.0, 0.84, 0.64], np.float32), nose_light)
    nose_shadow = np.exp(-(((x - 0.517) / 0.020) ** 2 + ((y - 0.397) / 0.012) ** 2)) * 0.5
    img = _mix(img, np.array([0.45, 0.29, 0.19], np.float32), nose_shadow)
    # 嘴与微笑
    smile = 0.447 + 0.006 * np.abs(x - 0.5) / 0.08
    mouth = ((x - 0.5) / 0.052) ** 2 + ((y - smile) / 0.011) ** 2
    img = _mix(img, np.array([0.56, 0.25, 0.19], np.float32),
               np.clip((1.0 - mouth) / 0.35, 0, 1) * 0.85)
    lips = ((x - 0.5) / 0.048) ** 2 + ((y - 0.438) / 0.006) ** 2
    img = _mix(img, np.array([0.70, 0.36, 0.28], np.float32),
               np.clip((1.0 - lips) / 0.4, 0, 1) * 0.7)
    corners = (np.exp(-((x - 0.448) / 0.012) ** 2) + np.exp(-((x - 0.552) / 0.012) ** 2))
    img = _mix(img, np.array([0.36, 0.20, 0.14], np.float32),
               corners * np.exp(-((y - 0.452) / 0.02) ** 2) * 0.35)
    # 手（交叠在腹前）
    for cx0, cy0, rx0, ry0, tone in ((0.42, 0.795, 0.15, 0.045, 0.9),
                                     (0.59, 0.815, 0.14, 0.040, 0.8)):
        hand = ((x - cx0) / rx0) ** 2 + ((y - cy0) / ry0) ** 2
        hm = np.clip((1.0 - hand) / 0.10, 0, 1)
        shade = 0.55 + 0.45 * np.clip(1.0 - ((x - (cx0 - 0.03)) / rx0) ** 2, 0, 1)
        hand_col = _mix(np.array([0.47, 0.32, 0.21], np.float32),
                        np.array([0.88, 0.68, 0.47], np.float32), shade * tone)
        img = _mix(img, hand_col, hm)
        for fx in np.linspace(cx0 - rx0 * 0.65, cx0 + rx0 * 0.5, 4):
            finger = ((x - fx) / 0.012) ** 2 + ((y - (cy0 + 0.012)) / 0.030) ** 2
            img = _mix(img, np.array([0.70, 0.52, 0.35], np.float32),
                       np.clip((1.0 - finger) / 0.25, 0, 1) * 0.35)
    # 暗角
    vign = np.clip(((x - 0.5) ** 2 + (y - 0.45) ** 2) * 0.62, 0, 0.35)
    img *= (1.0 - vign[..., None])
    return np.clip(img, 0.0, 1.0).astype(np.float32)


def preset_still_life(width: int, height: int, rng: np.random.Generator) -> np.ndarray:
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    x = xx / max(width - 1, 1)
    y = yy / max(height - 1, 1)
    img = np.ones((height, width, 3), np.float32)
    img[:] = _mix(np.array([0.12, 0.11, 0.08], np.float32),
                  np.array([0.28, 0.23, 0.15], np.float32),
                  np.clip(y / 0.7, 0, 1))
    glow = np.exp(-(((x - 0.36) / 0.30) ** 2 + ((y - 0.24) / 0.22) ** 2)) * 0.55
    img = _mix(img, np.array([0.56, 0.48, 0.31], np.float32), glow)
    # 桌面与垂布
    table = np.clip((y - 0.60) / 0.012, 0, 1)
    img = _mix(img, np.array([0.23, 0.18, 0.12], np.float32), table)
    cloth = y > 0.615
    fold = 0.5 + 0.5 * np.sin((x - 0.1) * 30.0 + np.sin(y * 12.0) * 1.2)
    cloth_col = _mix(np.array([0.20, 0.22, 0.20], np.float32),
                     np.array([0.42, 0.42, 0.31], np.float32), fold * 0.8)
    left_lit = np.clip((0.62 - x) * 1.5, 0, 1)
    cloth_col = _mix(cloth_col, np.array([0.54, 0.45, 0.28], np.float32), left_lit * 0.35)
    img = np.where(cloth[..., None], cloth_col, img)
    # 桌面边缘高光
    edge = np.exp(-((y - 0.607) / 0.006) ** 2) * 0.5
    img = _mix(img, np.array([0.62, 0.52, 0.33], np.float32), edge)
    # 花瓶颈/瓶身
    bx, by = 0.735, 0.455
    bottle = (((x - bx) / 0.070) ** 2 + ((y - by) / 0.155) ** 2 < 1.0) & (y > 0.31)
    neck = (np.abs(x - bx) < 0.022) & (y > 0.24) & (y < 0.36)
    bmask = np.clip(bottle.astype(np.float32) + neck.astype(np.float32), 0, 1)
    cyl = np.clip(1.0 - ((x - (bx - 0.018)) / 0.075) ** 2, 0, 1)
    bottle_col = _mix(np.array([0.12, 0.25, 0.23], np.float32),
                      np.array([0.52, 0.71, 0.62], np.float32), cyl ** 0.8)
    bottle_col = _mix(bottle_col, np.array([0.78, 0.80, 0.66], np.float32),
                      np.exp(-((x - (bx - 0.032)) / 0.012) ** 2) * 0.55)
    img = _mix(img, bottle_col, bmask)
    # 盘子 / 碗
    bowl_cx, bowl_cy = 0.46, 0.585
    bowl_outer = ((x - bowl_cx) / 0.245) ** 2 + ((y - bowl_cy) / 0.075) ** 2
    bowl_mask = np.clip((1.0 - bowl_outer) / 0.06, 0, 1)
    rim_light = 0.5 + 0.5 * np.sin((x - bowl_cx) * 20.0)
    bowl_col = _mix(np.array([0.54, 0.55, 0.50], np.float32),
                    np.array([0.86, 0.84, 0.73], np.float32), rim_light * 0.7)
    img = _mix(img, bowl_col, bowl_mask * (y > 0.545))
    # 水果（球体，左上光）
    fruits = (
        (0.355, 0.545, 0.082, np.array([0.82, 0.42, 0.12], np.float32)),
        (0.475, 0.528, 0.092, np.array([0.74, 0.20, 0.13], np.float32)),
        (0.585, 0.548, 0.074, np.array([0.83, 0.66, 0.16], np.float32)),
        (0.425, 0.590, 0.068, np.array([0.42, 0.22, 0.40], np.float32)),
    )
    for fx, fy, r, base in fruits:
        sphere = ((x - fx) ** 2 + (y - fy) ** 2) / (r * r)
        m = np.clip((1.0 - sphere) / 0.10, 0, 1)
        if m.max() <= 0:
            continue
        zz = np.sqrt(np.clip(1.0 - sphere, 0, 1))
        lam = np.clip((-0.45 * (x - fx) / r - 0.55 * (y - fy) / r + 0.70 * zz), 0, 1)
        col = _mix(base * 0.36, base * 1.18, lam ** 1.15)
        spec = np.exp(-(((x - (fx - 0.026)) / (r * 0.22)) ** 2 +
                        ((y - (fy - 0.030)) / (r * 0.22)) ** 2)) * 0.55
        col = _mix(col, np.array([1.0, 0.96, 0.82], np.float32), spec)
        img = _mix(img, np.clip(col, 0, 1), m)
        shadow = np.exp(-(((x - fx) / (r * 1.2)) ** 2 + ((y - (0.665 + (fx - 0.46) * 0.06)) / 0.025) ** 2))
        img = _mix(img, np.array([0.08, 0.065, 0.05], np.float32), shadow * 0.35)
    # 碗前缘再次压住水果
    front = (((x - bowl_cx) / 0.245) ** 2 + ((y - (bowl_cy + 0.028)) / 0.070) ** 2 < 1.0) & (y > 0.585)
    img = np.where(front[..., None],
                   _mix(np.array([0.66, 0.64, 0.54], np.float32),
                        np.array([0.90, 0.87, 0.74], np.float32),
                        np.clip((x - bowl_cx + 0.24) / 0.48, 0, 1)), img)
    # 台布投影与暗角
    img = _mix(img, np.array([0.10, 0.09, 0.07], np.float32),
               np.clip((0.70 - y) * 0.0, 0, 1))
    vign = np.clip(((x - 0.5) ** 2 + (y - 0.5) ** 2) * 0.55, 0, 0.32)
    img *= (1.0 - vign[..., None])
    return np.clip(img, 0.0, 1.0).astype(np.float32)


PRESETS = {
    "landscape": preset_landscape,
    "portrait-study": preset_portrait,
    "still-life": preset_still_life,
}


# ---------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _fmt_num(v: float) -> str:
    return f"{v:g}"


def _path_bbox(d: str) -> tuple[float, float, float, float] | None:
    nums = [float(v) for v in NUM_RE.findall(d or "")]
    if len(nums) < 4:
        return None
    xs, ys = nums[0::2], nums[1::2]
    if not xs or not ys:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def verify_svg(path: str, min_strokes: int) -> tuple[dict, int]:
    raw = ""
    issues: list[dict] = []

    def add(code: str, msg: str) -> None:
        issues.append({"code": code, "msg": msg})

    if not os.path.isfile(path):
        return {"ok": False, "error": "IO_MISSING", "file": path,
                "issues": [{"code": "IO_MISSING", "msg": f"文件不存在: {path}"}]}, 1
    try:
        raw = open(path, encoding="utf-8", errors="replace").read()
    except OSError as exc:
        return {"ok": False, "error": "IO_ERROR", "file": path,
                "issues": [{"code": "IO_ERROR", "msg": str(exc)}]}, 1
    # 拒绝 DOCTYPE/ENTITY：阻断 XXE 与 billion-laughs 实体膨胀
    if re.search(r"<!DOCTYPE|<!ENTITY", raw, flags=re.IGNORECASE):
        return {"ok": False, "error": "XML_UNSAFE", "file": path,
                "issues": [{"code": "XML_UNSAFE",
                            "msg": "禁止 DOCTYPE/ENTITY 声明"}]}, 1
    try:
        root = ET.fromstring(raw)
        xml_ok = True
    except ET.ParseError as exc:
        return {"ok": False, "error": "XML_PARSE", "file": path,
                "issues": [{"code": "XML_PARSE", "msg": str(exc)}]}, 1

    if _local(root.tag) != "svg":
        add("ROOT_NOT_SVG", "根元素必须是 svg")

    width = height = 0.0
    w_attr = root.get("width", "").strip()
    h_attr = root.get("height", "").strip()
    try:
        width = float(re.sub(r"[^0-9.+-]", "", w_attr))
        height = float(re.sub(r"[^0-9.+-]", "", h_attr))
    except ValueError:
        pass
    if width <= 0 or height <= 0:
        add("SIZE_INVALID", "width/height 必须为正值")
    vb = (root.get("viewBox") or "").strip()
    vb_nums = [float(v) for v in NUM_RE.findall(vb)]
    if len(vb_nums) != 4 or vb_nums[2] <= 0 or vb_nums[3] <= 0:
        add("VIEWBOX_INVALID", "viewBox 必须是 4 个数字且宽高为正")
        vb_w = vb_h = 0.0
    else:
        vb_w, vb_h = vb_nums[2], vb_nums[3]
        if width > 0 and abs(vb_w - width) > max(1.0, width * 0.01):
            add("VIEWBOX_MISMATCH", f"viewBox 宽 {vb_w:g} 与 width {width:g} 不一致")
        if height > 0 and abs(vb_h - height) > max(1.0, height * 0.01):
            add("VIEWBOX_MISMATCH", f"viewBox 高 {vb_h:g} 与 height {height:g} 不一致")

    # ② 零位图伪装 / 零外链
    lower = raw.lower()
    if re.search(r"<\s*image\b", lower):
        add("RASTER_IMAGE", "出现 <image> 位图伪装")
    if "data:image/" in lower:
        add("DATA_IMAGE", "出现 data:image/ 内联位图")
    if "base64" in lower:
        add("BASE64", "出现 base64 数据")
    without_ns = re.sub(r'xmlns(?::[\w.-]+)?\s*=\s*"[^"]*"', "", raw)
    if re.search(r"https?://", without_ns, flags=re.IGNORECASE):
        add("EXTERNAL_REF", "出现 http/https 外部资源引用")
    if re.search(r"<foreignObject\b", raw, flags=re.IGNORECASE):
        add("FOREIGN_OBJECT", "出现 foreignObject 外部 HTML 混入")

    # ③ 零占位节点
    for word in ("TODO", "FIXME", "placeholder"):
        if re.search(r"\b" + word + r"\b", raw, flags=re.IGNORECASE):
            add("PLACEHOLDER_TEXT", f"出现 {word} 占位标记")
    layers: list[str] = []
    for el in root.iter():
        if _local(el.tag) == "g":
            gid = el.get("id", "")
            if gid:
                layers.append(gid)
            if len(list(el)) == 0 and not (el.text or "").strip():
                add("EMPTY_GROUP", f"空 <g> 占位: {gid or '(无 id)'}")
    top_level_groups = sum(1 for el in list(root) if _local(el.tag) == "g")

    paths = [el for el in root.iter() if _local(el.tag) == "path"]
    strokes = sum(1 for el in paths if (el.get("d") or "").strip())
    colors = set()
    for m in COLOR_ATTR_RE.finditer(raw):
        value = m.group(1).strip().lower()
        if value.startswith("#"):
            colors.add(value)
        elif re.fullmatch(r"[a-z]+", value) and value not in ("none", "currentcolor"):
            colors.add(value)

    # ④ 巨型单一路径平涂
    cw = vb_w if vb_w > 0 else width
    ch = vb_h if vb_h > 0 else height
    giant = 0
    for el in root.iter():
        name = _local(el.tag)
        if name not in ("path", "rect", "polygon", "ellipse", "circle"):
            continue
        marker = " ".join((el.get("id") or "", el.get("data-role") or "",
                           el.get("class") or "")).lower()
        if "ground" in marker or "base" in marker or "underpaint" in marker:
            continue
        if name == "path":
            bb = _path_bbox(el.get("d") or "")
            if not bb:
                continue
            bw, bh = bb[2] - bb[0], bb[3] - bb[1]
        elif name == "rect":
            try:
                bw = float(el.get("width", "0"))
                bh = float(el.get("height", "0"))
            except ValueError:
                continue
        else:
            continue
        if cw > 0 and ch > 0 and (bw * bh) / (cw * ch) > 0.40:
            giant += 1
            add("GIANT_FLAT", f"覆盖 >40% 画布的单一路径平涂: "
                              f"{name}#{el.get('id', '') or '(无 id)'}")
    if giant == 0:
        pass

    checks = {
        "xml": xml_ok,
        "viewbox": not any(i["code"].startswith("VIEWBOX") or i["code"] == "SIZE_INVALID"
                           for i in issues),
        "no_raster": not any(i["code"] in ("RASTER_IMAGE", "DATA_IMAGE", "BASE64",
                                           "EXTERNAL_REF", "FOREIGN_OBJECT")
                             for i in issues),
        "no_placeholders": not any(i["code"] in ("PLACEHOLDER_TEXT", "EMPTY_GROUP")
                                   for i in issues),
        "strokes": strokes >= int(min_strokes),
        "layers": top_level_groups >= 3,
        "colors": len(colors) >= 24,
        "no_giant_flat": giant == 0,
    }
    if strokes < int(min_strokes):
        add("STROKES_LOW", f"笔触数 {strokes} < 下限 {min_strokes}")
    if top_level_groups < 3:
        add("LAYERS_LOW", f"顶层图层数 {top_level_groups} < 3")
    if len(colors) < 24:
        add("COLORS_LOW", f"唯一颜色数 {len(colors)} < 24")

    ok = all(checks.values()) and not issues
    payload = {
        "ok": ok,
        "file": path,
        "bytes": os.path.getsize(path),
        "width": int(round(width)) if width > 0 else 0,
        "height": int(round(height)) if height > 0 else 0,
        "viewBox": vb,
        "strokes": strokes,
        "layers": top_level_groups,
        "layer_ids": layers,
        "unique_colors": len(colors),
        "giant_flat_paths": giant,
        "checks": checks,
        "issues": issues,
    }
    if not ok:
        payload["error"] = "VERIFY_FAILED"
    return payload, 0 if ok else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def cmd_paint(args: argparse.Namespace) -> int:
    start = time.time()
    try:
        img = load_image_rgb(args.input)
        target = fit_cover(img, args.width, args.height)
        svg, stats = paint_from_image(
            target, args.width, args.height, args.strokes, args.palette,
            args.jitter, args.atmosphere, args.seed,
            title=os.path.splitext(os.path.basename(args.input))[0] + " — brushstroke study",
        )
        os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
    except (OSError, ValueError, KeyError) as exc:
        return fail(f"{type(exc).__name__}: {exc}")
    payload = {
        "ok": True,
        "out": args.out,
        "bytes": os.path.getsize(args.out),
        "elapsed_sec": round(time.time() - start, 2),
        **stats,
        "jitter": args.jitter,
        "atmosphere": args.atmosphere,
        "seed": args.seed,
    }
    emit(payload)
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    start = time.time()
    try:
        if args.preset not in PRESETS:
            raise ValueError(f"未知 preset: {args.preset}")
        if args.strokes < 5:
            raise ValueError("strokes 至少为 5")
        rng = np.random.default_rng(args.seed)
        target = PRESETS[args.preset](args.width, args.height, rng)
        # 预先量化到自动色板，让程序化目标图天然带油画色域
        svg, stats = paint_from_image(
            target, args.width, args.height, args.strokes, "auto",
            args.jitter, args.atmosphere, args.seed,
            title=f"procedural {args.preset} — brushstroke study",
        )
        os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
    except (OSError, ValueError, KeyError) as exc:
        return fail(f"{type(exc).__name__}: {exc}")
    payload = {
        "ok": True,
        "out": args.out,
        "preset": args.preset,
        "bytes": os.path.getsize(args.out),
        "elapsed_sec": round(time.time() - start, 2),
        **stats,
        "jitter": args.jitter,
        "atmosphere": args.atmosphere,
        "seed": args.seed,
    }
    emit(payload)
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    payload, code = verify_svg(args.file, args.min_strokes)
    emit(payload)
    return code


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="svg_painter.py",
        description="artboard 纯 SVG 笔触绘图程序（paint / compose / verify）",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("paint", help="参考图驱动的五遍罩染纯 SVG 笔触")
    p.add_argument("--in", dest="input", required=True, help="参考图路径")
    p.add_argument("--out", required=True, help="输出 SVG 路径")
    p.add_argument("--width", type=int, default=1200)
    p.add_argument("--height", type=int, default=1600)
    p.add_argument("--strokes", type=int, default=7200)
    p.add_argument("--palette", default="auto",
                   help="auto|renaissance|impressionist|ukiyoe 或 JSON 色板路径")
    p.add_argument("--jitter", type=float, default=0.08)
    p.add_argument("--atmosphere", type=float, default=0.35)
    p.add_argument("--seed", type=int, default=42)
    p.set_defaults(func=cmd_paint)

    c = sub.add_parser("compose", help="无参考图的程序化油画笔触")
    c.add_argument("--preset", required=True,
                   choices=sorted(PRESETS.keys()))
    c.add_argument("--out", required=True)
    c.add_argument("--width", type=int, default=1200)
    c.add_argument("--height", type=int, default=1600)
    c.add_argument("--strokes", type=int, default=2500)
    c.add_argument("--jitter", type=float, default=0.10)
    c.add_argument("--atmosphere", type=float, default=0.18)
    c.add_argument("--seed", type=int, default=42)
    c.set_defaults(func=cmd_compose)

    v = sub.add_parser("verify", help="纯矢量红线与笔触密度机检")
    v.add_argument("file")
    v.add_argument("--min-strokes", type=int, default=800)
    v.set_defaults(func=cmd_verify)
    return ap


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "width", 0) is not None and hasattr(args, "width"):
        if args.width < 16 or args.height < 16:
            return fail("width/height 至少为 16")
    if hasattr(args, "strokes") and args.strokes < 5:
        return fail("strokes 至少为 5")
    if hasattr(args, "jitter") and not (0.0 <= args.jitter <= 1.0):
        return fail("jitter 必须在 0–1 之间")
    if hasattr(args, "atmosphere") and not (0.0 <= args.atmosphere <= 1.0):
        return fail("atmosphere 必须在 0–1 之间")
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
