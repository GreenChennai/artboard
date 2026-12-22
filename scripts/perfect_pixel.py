#!/usr/bin/env python3
"""Artboard V2.3.0 — Perfect Pixel (像素资产精修引擎).

Pure-Python (numpy + cv2/PIL) clean-room implementation of the core three
stages of the open-source project ``theamusing/perfectPixel`` (MIT):

  1. GRID PERIOD  — 2D FFT magnitude spectrum of the image (edge energy after
     removing the DC / illumination trend) is integrated along the orthogonal
     frequency axis; the fundamental lattice peak yields the pixel-grid period
     (cycles / pixel -> pixels / cell).  Harmonic peaks (2f, 3f) are rejected in
     favour of the fundamental and the FFT estimate is cross-checked with the
     autocorrelation of the Sobel edge profile.
  2. GRID ALIGN   — Sobel |Gx| / |Gy| edge responses are collapsed into 1-D
     column / row profiles; their sub-pixel local maxima are located by
     parabolic interpolation, assigned to integer grid indices, and robustly
     fitted (iterative outlier rejection) to x_k = offset + k * period.  That
     gives sub-pixel grid line positions even for blurred / non-integer
     scaled / slightly warped upscaled pixel art.
  3. RESAMPLE     — every aligned cell is sampled at its inner core (25 % .. 75 %
     box, immune to boundary blur), colours are median-filtered and optionally
     palette-quantised (near-duplicate merge), producing a crisp 1:1 PNG and a
     seam-free vector SVG (one closed ``<path>`` per colour, horizontal runs,
     ``shape-rendering="crispEdges"``).

CLI
---
  python scripts/perfect_pixel.py grid-info <image.png> [--json]
  python scripts/perfect_pixel.py refine    <image.png> --out out.png [--svg out.svg]
                                            [--scale N] [--quant-tol 12] [--json report.json]
  python scripts/perfect_pixel.py to-svg    <image.png> --out out.svg [--quant-tol 12]
                                            [--scale N]

Python API
----------
  analyze_grid(img)              -> GridInfo
  detect_period_fft(gray)        -> dict(p_x, p_y, conf_x, conf_y, ...)
  sobel_edge_profiles(bgr)       -> (ex, ey)
  align_axis(ex, period)         -> dict(period, offset, rms, lines, confidence)
  resample_grid(img, info)       -> np.ndarray (rows, cols, 4) uint8 RGBA
  quantize_grid(grid, tol)       -> (grid, palette)
  grid_to_svg(grid, ...)         -> str
  grid_to_png(grid, scale)       -> PIL.Image
  refine_image(img, ...)         -> dict
  refine_file(src, ...)          -> dict
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

try:  # cv2 is optional: numpy fallbacks keep the module usable without it
    import cv2  # type: ignore
except Exception:  # pragma: no cover
    cv2 = None  # type: ignore


# ---------------------------------------------------------------------------
# Image IO helpers
# ---------------------------------------------------------------------------

def _load_rgba(src) -> np.ndarray:
    """Accept path / PIL.Image / ndarray -> (H, W, 4) uint8 RGBA."""
    if isinstance(src, np.ndarray):
        arr = src
        if arr.ndim == 2:
            arr = np.stack([arr, arr, arr, np.full_like(arr, 255)], axis=-1)
        elif arr.shape[2] == 3:
            arr = np.concatenate([arr, np.full(arr.shape[:2] + (1,), 255, arr.dtype)], axis=-1)
        return arr.astype(np.uint8, copy=False)[:, :, :4]
    if isinstance(src, (str, Path)):
        from PIL import Image
        with Image.open(str(src)) as im:
            return np.array(im.convert("RGBA"), dtype=np.uint8)
    # PIL.Image
    return np.array(src.convert("RGBA"), dtype=np.uint8)


def _gray_of(rgba: np.ndarray) -> np.ndarray:
    """Luminance with alpha composited over white (float64, 0..255)."""
    rgb = rgba[:, :, :3].astype(np.float64)
    a = rgba[:, :, 3:4].astype(np.float64) / 255.0
    comp = rgb * a + 255.0 * (1.0 - a)
    return comp[:, :, 0] * 0.299 + comp[:, :, 1] * 0.587 + comp[:, :, 2] * 0.114


def _sobel(gray: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    g = gray.astype(np.float32)
    if cv2 is not None:
        return cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    # numpy fallback (same 3x3 Sobel kernels)
    kx = np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], dtype=np.float32)
    ky = kx.T
    gp = np.pad(g, 1, mode="edge")
    outx = np.zeros_like(g)
    outy = np.zeros_like(g)
    for dy in range(3):
        for dx in range(3):
            outx += kx[dy, dx] * gp[dy:dy + g.shape[0], dx:dx + g.shape[1]]
            outy += ky[dy, dx] * gp[dy:dy + g.shape[0], dx:dx + g.shape[1]]
    return outx, outy


def sobel_edge_profiles(rgba_or_img) -> Tuple[np.ndarray, np.ndarray]:
    """Return (column profile ex, row profile ey) of absolute Sobel responses."""
    rgba = _load_rgba(rgba_or_img)
    gray = _gray_of(rgba)
    gx, gy = _sobel(gray)
    ex = np.abs(gx).sum(axis=0).astype(np.float64)
    ey = np.abs(gy).sum(axis=1).astype(np.float64)
    return ex, ey


# ---------------------------------------------------------------------------
# Stage 1 — 2D FFT magnitude spectrum grid period detection
# ---------------------------------------------------------------------------

def _spectral_autocorr_period(emag: np.ndarray, axis: str) -> Tuple[float, float]:
    """Grid period from the 2-D FFT magnitude spectrum (Wiener-Khinchin).

    1. ``mag2d = |FFT2(edge_map)|`` is the 2-D magnitude spectrum.
    2. ``acf = IFFT2(mag2d ** 2)`` is the exact 2-D autocorrelation.
    3. Collapsing the autocorrelation along the orthogonal lag axis turns the
       repeating block-edge lines into a sharp 1-D train: the first strong
       peak after lag 0 is the grid period (sub-pixel via parabolic fit).
    """
    h, w = emag.shape
    e = emag.astype(np.float64)
    e = e - float(e.mean())
    mag2d = np.abs(np.fft.fft2(e))
    acf = np.fft.ifft2(mag2d ** 2).real
    if axis == "x":
        band = min(4, h), min(3, h)
        prof = acf[:band[0], : w // 2].sum(axis=0) + acf[-band[1]:, : w // 2].sum(axis=0)
        maxp = w // 2 - 2
    else:
        band = min(4, w), min(3, w)
        prof = acf[: h // 2, : band[0]].sum(axis=1) + acf[: h // 2, -band[1]:].sum(axis=1)
        maxp = h // 2 - 2
    if maxp < 4:
        return 0.0, 0.0
    prof = np.asarray(prof[: maxp + 1], dtype=np.float64)
    s = np.convolve(prof[1:maxp + 1], np.ones(3) / 3.0, mode="same")
    s = s - float(s.min())
    mx = float(s.max())
    if mx <= 1e-12:
        return 0.0, 0.0
    # lag 1..2 is always the intra-cell blur/AA correlation skirt: skip it
    peaks = [(i + 1, float(s[i])) for i in range(2, len(s) - 1)
             if s[i] >= s[i - 1] and s[i] >= s[i + 1] and s[i] >= 0.10 * mx]
    if not peaks:
        return float(int(np.argmax(s)) + 1), 0.0

    def _at(k: int) -> float:
        # local max within +-0.7px so non-integer periods (7.5px -> peaks at
        # 8,15,23,30...) still align their harmonic echoes
        lo = max(0, k - 2)
        hi = min(len(s) - 1, k)
        window = s[lo:hi + 1]
        return float(window.max() / mx) if len(window) else 0.0

    # harmonic-series scoring: the fundamental k has echoes at 2k, 3k, 4k;
    # a harmonic peak (e.g. 2k) misses the odd multiples and therefore loses.
    scored = [(v / mx + 0.55 * _at(2 * k) + 0.35 * _at(3 * k) + 0.22 * _at(4 * k), k)
              for k, v in peaks]
    best_score, k = max(scored, key=lambda t: (round(t[0], 4), -t[1]))
    i = k - 1
    if 0 < i < len(s) - 1:
        a, b, c = float(s[i - 1]), float(s[i]), float(s[i + 1])
        den = a - 2.0 * b + c
        delta = max(-0.5, min(0.5, 0.5 * (a - c) / den)) if abs(den) > 1e-12 else 0.0
        return float(k) + delta, round(float(best_score), 3)
    return float(k), round(float(best_score), 3)


def _acf_period(sig: np.ndarray, p_guess: float) -> float:
    """Cross-check period candidate with autocorrelation of the edge profile."""
    x = sig.astype(np.float64) - float(np.mean(sig))
    n = len(x)
    if n < 8 or p_guess <= 1.0:
        return p_guess
    denom = float(np.dot(x, x)) or 1.0
    lo = max(2, int(math.floor(p_guess * 0.72)))
    hi = min(n - 2, int(math.ceil(p_guess * 1.28)) + 2)
    if hi <= lo:
        return p_guess
    ac = np.zeros(hi + 2, dtype=np.float64)
    for k in range(1, hi + 2):
        if k < n:
            ac[k] = float(np.dot(x[:-k], x[k:])) / denom
    # first local max in the search band, refined parabolically
    best_k, best_v = -1, -1e9
    for k in range(lo, hi + 1):
        if ac[k] >= ac[k - 1] and ac[k] >= ac[k + 1] and ac[k] > best_v:
            best_k, best_v = k, ac[k]
    if best_k < 0 or best_v < 0.12:
        return p_guess
    a, b, c = ac[best_k - 1], ac[best_k], ac[best_k + 1]
    den = a - 2.0 * b + c
    delta = 0.5 * (a - c) / den if abs(den) > 1e-12 else 0.0
    delta = max(-0.5, min(0.5, delta))
    return float(best_k + delta)


def detect_period_fft(gray_or_img) -> dict:
    """Detect the pixel-grid period (px/cell) from the 2-D FFT magnitude spectrum.

    The Sobel edge-magnitude map of pixel art is a 2-D train of lines repeating
    every cell.  Its 2-D FFT magnitude spectrum therefore carries a 2-D lattice
    of sharp peaks; squaring it and taking the inverse FFT (Wiener-Khinchin)
    gives the autocorrelation whose orthogonal-collapsed 1-D profile has an
    unambiguous first peak at the grid period.  The 0.1-px accurate estimate is
    handed to the Sobel alignment stage and cross-checked with the 1-D edge
    profile autocorrelation.
    """
    if isinstance(gray_or_img, np.ndarray) and gray_or_img.ndim == 2 and gray_or_img.dtype != np.uint8:
        gray = gray_or_img.astype(np.float64)
    else:
        gray = _gray_of(_load_rgba(gray_or_img))
    h, w = gray.shape
    gx, gy = _sobel(gray)
    # |Gx| isolates vertical grid lines (x period); |Gy| horizontal lines (y period)
    period_x, conf_x = _spectral_autocorr_period(np.abs(gx).astype(np.float64), "x")
    period_y, conf_y = _spectral_autocorr_period(np.abs(gy).astype(np.float64), "y")
    # independent cross-check: 1-D autocorrelation of the folded Sobel profiles
    ex = np.abs(gx).sum(axis=0).astype(np.float64)
    ey = np.abs(gy).sum(axis=1).astype(np.float64)
    acf_x = _acf_period(ex, period_x) if period_x > 1 else 0.0
    acf_y = _acf_period(ey, period_y) if period_y > 1 else 0.0
    return {
        "period_x_fft": round(period_x, 4), "period_y_fft": round(period_y, 4),
        "period_x_acf": round(acf_x, 4), "period_y_acf": round(acf_y, 4),
        "confidence_x": round(conf_x, 3), "confidence_y": round(conf_y, 3),
        "spectrum_shape": [h, w],
    }


# ---------------------------------------------------------------------------
# Stage 2 — Sobel edge alignment of the grid lines
# ---------------------------------------------------------------------------

def _parabolic_refine(profile: np.ndarray, i: int) -> float:
    a, b, c = float(profile[i - 1]), float(profile[i]), float(profile[i + 1])
    den = a - 2.0 * b + c
    if abs(den) < 1e-12:
        return float(i)
    d = 0.5 * (a - c) / den
    return float(i) + max(-0.5, min(0.5, d))


def _local_peaks(profile: np.ndarray, rel_thr: float = 0.16) -> List[Tuple[float, float]]:
    p = np.asarray(profile, dtype=np.float64)
    if len(p) < 3:
        return []
    base = float(np.median(p))
    mx = float(p.max())
    thr = base + rel_thr * (mx - base)
    peaks: List[Tuple[float, float]] = []
    for i in range(1, len(p) - 1):
        if p[i] >= p[i - 1] and p[i] >= p[i + 1] and p[i] >= thr:
            if peaks and abs(peaks[-1][0] - i) < 1.0:
                continue  # plateau: keep first
            peaks.append((_parabolic_refine(p, i), float(p[i])))
    return peaks


def align_axis(profile, period: float) -> dict:
    """Align grid lines to the Sobel edge response: x_k = offset + k * period.

    1. Global comb search: score(p, phi) = sum(profile at comb lines) - mean*N
       (excess-over-background comb response) over p in +-18% of the FFT
       estimate and a fine phase sweep; refined on two zoom levels.
    2. Sub-pixel centroid fit: inside +-0.4p of every comb line take the
       energy-weighted centroid of the profile, then robust weighted linear
       least squares x_k = a + p*k (outliers rejected iteratively).
    """
    p = np.asarray(profile, dtype=np.float64)
    n = len(p)
    fallback = {"period": float(period), "offset": 0.0, "rms": 0.0, "lines": 0,
                "confidence": 0.0, "grid_score": 0.0}
    if n < 6 or period < 1.5:
        return fallback
    xs = np.arange(n, dtype=np.float64)
    p0 = float(period)
    bkg = float(p.mean())

    def phase_best(pv: float, phi_step: float) -> Tuple[float, float]:
        best_sc, best_phi = -1e18, 0.0
        for phi in np.arange(0.0, pv, max(0.04, phi_step)):
            k = np.arange(0, int((n - 1 - phi) / pv) + 1, dtype=np.float64)
            if len(k) < 3:
                continue
            pos = phi + k * pv
            pos = pos[(pos >= 0) & (pos <= n - 1)]
            if len(pos) < 3:
                continue
            sc = float(np.interp(pos, xs, p).sum() - bkg * len(pos))
            if sc > best_sc:
                best_sc, best_phi = sc, float(phi)
        return best_sc, best_phi

    pmin = max(3.0, p0 * 0.82)
    pmax = max(pmin + 0.5, min(n / 3.0, p0 * 1.18))
    best_sc, best_p, best_phi = -1e18, p0, 0.0
    for pv in np.linspace(pmin, pmax, 81 if p0 > 9 else 61):
        sc, phi = phase_best(float(pv), max(0.3, float(pv) / 90.0))
        if sc > best_sc:
            best_sc, best_p, best_phi = sc, float(pv), phi
    for span, npts, phs in ((0.012, 21, 0.06), (0.003, 15, 0.02)):
        lo, hi = best_p * (1.0 - span), best_p * (1.0 + span)
        for pv in np.linspace(lo, hi, npts):
            sc, phi = phase_best(float(pv), phs)
            if sc > best_sc:
                best_sc, best_p, best_phi = sc, float(pv), phi

    # 2) energy-weighted centroid per comb line + robust weighted least squares
    base = float(np.median(p))
    thr = base + 0.20 * (float(p.max()) - base)
    rows = []
    k = 0
    start = best_phi
    while start <= n - 0.5 + 0.25 * best_p:
        a = max(0, int(math.floor(start - 0.40 * best_p)))
        b = min(n, int(math.ceil(start + 0.40 * best_p)) + 1)
        seg = p[a:b]
        w = np.clip(seg - thr, 0.0, None)
        if w.sum() > 0:
            cen = float((np.arange(a, b, dtype=np.float64) * w).sum() / w.sum())
            rows.append((float(k), cen + 0.5, float(w.sum())))
        k += 1
        start += best_p
    period_out = best_p
    offset_cont = best_phi + 0.5
    rms, used = 0.0, len(rows)
    if len(rows) >= 3:
        K = np.array([r[0] for r in rows])
        X = np.array([r[1] for r in rows])
        W = np.array([r[2] for r in rows])
        for _ in range(4):
            if len(K) < 3:
                break
            A = np.vstack([np.ones_like(K), K]).T
            sol, *_ = np.linalg.lstsq(A * W[:, None], X * W, rcond=None)
            a_f, p_f = float(sol[0]), float(sol[1])
            if p_f <= 1.2 or abs(p_f - best_p) > 0.12 * best_p:
                break
            res = X - (a_f + p_f * K)
            ok = np.abs(res) < max(0.09 * best_p, 0.45)
            rms = float(np.sqrt(np.mean(res[ok] ** 2))) if ok.any() else float(np.sqrt(np.mean(res ** 2)))
            used = int(ok.sum())
            period_out, offset_cont = p_f, a_f
            if ok.all():
                break
            K, X, W = K[ok], X[ok], W[ok]
    period_out = max(1.5, period_out)
    expected = max(1, int(n / max(period_out, 1.0)))
    ridge = float(np.mean(p)) or 1.0
    return {"period": round(period_out, 5),
            "offset": round((offset_cont - 0.5) % period_out, 4),
            "rms": round(rms, 4), "lines": int(used),
            "confidence": round(min(1.0, used / max(expected * 0.55, 1.0)), 3),
            "grid_score": round(best_sc / max(1.0, ridge * expected), 3)}


# ---------------------------------------------------------------------------
# GridInfo + analyze_grid
# ---------------------------------------------------------------------------

@dataclass
class GridInfo:
    width: int = 0
    height: int = 0
    period_x: float = 0.0
    period_y: float = 0.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    cols: int = 0
    rows: int = 0
    confidence_x: float = 0.0
    confidence_y: float = 0.0
    rms_x: float = 0.0
    rms_y: float = 0.0
    lines_x: int = 0
    lines_y: int = 0
    grid_score_x: float = 0.0
    grid_score_y: float = 0.0
    fft_period_x: float = 0.0
    fft_period_y: float = 0.0
    fft_confidence_x: float = 0.0
    fft_confidence_y: float = 0.0
    acf_period_x: float = 0.0
    acf_period_y: float = 0.0
    grid_lines_x: List[float] = field(default_factory=list)
    grid_lines_y: List[float] = field(default_factory=list)


def analyze_grid(img) -> GridInfo:
    """Full 3-stage analysis: 2D-FFT period -> Sobel alignment -> GridInfo."""
    rgba = _load_rgba(img)
    h, w = rgba.shape[:2]
    fft_res = detect_period_fft(rgba)
    ex, ey = sobel_edge_profiles(rgba)
    px_guess = fft_res["period_x_fft"] or fft_res["period_x_acf"]
    py_guess = fft_res["period_y_fft"] or fft_res["period_y_acf"]
    if px_guess <= 1.5:
        px_guess = fft_res["period_x_acf"] or 8.0
    if py_guess <= 1.5:
        py_guess = fft_res["period_y_acf"] or 8.0
    ax = align_axis(ex, px_guess)
    ay = align_axis(ey, py_guess)
    period_x = ax["period"] or px_guess
    period_y = ay["period"] or py_guess
    # Sobel profile indices are pixel centres: continuous boundary = index + 0.5
    offset_x = (ax["offset"] + 0.5) % period_x
    offset_y = (ay["offset"] + 0.5) % period_y
    # snap sub-0.06px wrap-around to 0 (full-bleed grid whose boundary sits at x=0)
    if period_x - offset_x < 0.06:
        offset_x = 0.0
    if period_y - offset_y < 0.06:
        offset_y = 0.0
    cols = max(1, int(math.floor((w - offset_x) / period_x + 0.04)))
    rows = max(1, int(math.floor((h - offset_y) / period_y + 0.04)))
    # guard against a spurious huge/small grid from degenerate inputs
    if cols > w // 2 + 2:
        cols = max(1, int(w // max(period_x, 1.0)))
    if rows > h // 2 + 2:
        rows = max(1, int(h // max(period_y, 1.0)))
    info = GridInfo(
        width=w, height=h,
        period_x=round(float(period_x), 5), period_y=round(float(period_y), 5),
        offset_x=round(float(offset_x), 4), offset_y=round(float(offset_y), 4),
        cols=int(cols), rows=int(rows),
        confidence_x=ax["confidence"], confidence_y=ay["confidence"],
        rms_x=ax["rms"], rms_y=ay["rms"],
        lines_x=ax["lines"], lines_y=ay["lines"],
        grid_score_x=ax["grid_score"], grid_score_y=ay["grid_score"],
        fft_period_x=fft_res["period_x_fft"], fft_period_y=fft_res["period_y_fft"],
        fft_confidence_x=fft_res["confidence_x"], fft_confidence_y=fft_res["confidence_y"],
        acf_period_x=fft_res["period_x_acf"], acf_period_y=fft_res["period_y_acf"],
        grid_lines_x=[round(offset_x + k * period_x, 2) for k in range(cols + 1)],
        grid_lines_y=[round(offset_y + k * period_y, 2) for k in range(rows + 1)],
    )
    return info


# ---------------------------------------------------------------------------
# Stage 3 — aligned-grid resampling, quantisation, PNG + clean SVG
# ---------------------------------------------------------------------------

def resample_grid(rgba_or_img, info: GridInfo) -> np.ndarray:
    """Sample the inner 25-75 % core of every aligned cell -> (rows, cols, 4)."""
    rgba = _load_rgba(rgba_or_img)
    h, w = rgba.shape[:2]
    out = np.zeros((info.rows, info.cols, 4), dtype=np.uint8)
    px, py = info.period_x, info.period_y
    for j in range(info.rows):
        y0 = info.offset_y + j * py
        y1 = y0 + py
        iy0 = max(0, min(h - 1, int(math.ceil(y0 + 0.25 * py))))
        iy1 = max(iy0 + 1, min(h, int(math.floor(y1 - 0.25 * py))))
        for i in range(info.cols):
            x0 = info.offset_x + i * px
            x1 = x0 + px
            ix0 = max(0, min(w - 1, int(math.ceil(x0 + 0.25 * px))))
            ix1 = max(ix0 + 1, min(w, int(math.floor(x1 - 0.25 * px))))
            patch = rgba[iy0:iy1, ix0:ix1].reshape(-1, 4)
            if patch.size == 0:
                cx = max(0, min(w - 1, int(round((x0 + x1) / 2.0 - 0.5))))
                cy = max(0, min(h - 1, int(round((y0 + y1) / 2.0 - 0.5))))
                out[j, i] = rgba[cy, cx]
            else:
                out[j, i] = np.median(patch, axis=0).round().astype(np.uint8)
            if out[j, i, 3] < 16:
                out[j, i] = (0, 0, 0, 0)
    return out


def quantize_grid(grid: np.ndarray, tol: float = 12.0) -> Tuple[np.ndarray, List[str]]:
    """Merge near-duplicate cell colours (blur/AA residue) into clean palette."""
    grid = np.asarray(grid, dtype=np.uint8)
    rows, cols = grid.shape[:2]
    flat = grid.reshape(-1, 4)
    opaque = flat[flat[:, 3] >= 16]
    if len(opaque) == 0:
        return grid.copy(), []
    uniq, counts = np.unique(opaque[:, :3], axis=0, return_counts=True)
    order = np.argsort(-counts)
    centers: List[List] = []  # [mean rgb float, count]
    mapping: Dict[Tuple[int, int, int], int] = {}
    for idx in order:
        c = uniq[idx].astype(np.float64)
        best_j, best_d = -1, float(tol)
        for j, (cc, _cnt) in enumerate(centers):
            d = float(np.linalg.norm(c - cc))
            if d < best_d:
                best_d, best_j = d, j
        key = (int(c[0]), int(c[1]), int(c[2]))
        if best_j < 0:
            centers.append([c, int(counts[idx])])
            mapping[key] = len(centers) - 1
        else:
            cc, cnt = centers[best_j]
            ncnt = cnt + int(counts[idx])
            centers[best_j] = [(cc * cnt + c * int(counts[idx])) / ncnt, ncnt]
            mapping[key] = best_j
    pal = [np.clip(np.round(cc), 0, 255).astype(np.uint8) for cc, _ in centers]
    out = grid.copy()
    for j in range(rows):
        for i in range(cols):
            if out[j, i, 3] < 16:
                out[j, i] = (0, 0, 0, 0)
                continue
            key = (int(out[j, i, 0]), int(out[j, i, 1]), int(out[j, i, 2]))
            cidx = mapping.get(key)
            if cidx is None:
                cidx = int(np.argmin([np.linalg.norm(out[j, i, :3].astype(np.float64) - cc)
                                      for cc in pal]))
            out[j, i, :3] = pal[cidx]
    return out, ["#%02X%02X%02X" % (int(c[0]), int(c[1]), int(c[2])) for c in pal]


def _hex_rgb(c) -> str:
    return "#%02X%02X%02X" % (int(c[0]), int(c[1]), int(c[2]))


def grid_to_svg(grid: np.ndarray, scale: int = 1, background: Optional[str] = None,
                extra_attrs: str = "") -> str:
    """Seam-free vector SVG: horizontal colour runs merged into one closed <path> per colour."""
    grid = np.asarray(grid, dtype=np.uint8)
    rows, cols = grid.shape[:2]
    runs: Dict[str, List[Tuple[int, int, int]]] = {}
    for r in range(rows):
        c = 0
        while c < cols:
            px = grid[r, c]
            if px[3] < 16:
                c += 1
                continue
            key = _hex_rgb(px)
            c0 = c
            c += 1
            while c < cols:
                q = grid[r, c]
                if q[3] < 16 or _hex_rgb(q) != key:
                    break
                c += 1
            runs.setdefault(key, []).append((c0, r, c - c0))
    paths = []
    for col, rr in sorted(runs.items(), key=lambda kv: -sum(x[2] for x in kv[1])):
        d = "".join("M%d %dh%dv1H%dz" % (x, y, w, x) for x, y, w in rr)
        paths.append(f'<path fill="{col}" d="{d}"/>')
    bg_rect = f'<rect width="{cols}" height="{rows}" fill="{background}"/>' if background else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {cols} {rows}" '
        f'width="{cols * scale}" height="{rows * scale}" shape-rendering="crispEdges" '
        f'data-perfect-pixel="1" data-grid="{cols}x{rows}" data-palette="{len(runs)}"{extra_attrs}>'
        f'{bg_rect}{"".join(paths)}</svg>'
    )


def grid_to_png(grid: np.ndarray, scale: int = 1):
    from PIL import Image
    img = Image.fromarray(np.asarray(grid, dtype=np.uint8), "RGBA")
    scale = max(1, int(scale))
    if scale != 1:
        img = img.resize((img.width * scale, img.height * scale), Image.Resampling.NEAREST)
    return img


def refine_image(img, scale: int = 1, quant_tol: float = 12.0,
                 quantize: bool = True) -> dict:
    """Run all three stages and return refined grid + palette + PNG + SVG + report."""
    rgba = _load_rgba(img)
    info = analyze_grid(rgba)
    raw_grid = resample_grid(rgba, info)
    if quantize and quant_tol > 0:
        grid, palette = quantize_grid(raw_grid, tol=quant_tol)
    else:
        grid, palette = raw_grid, []
    svg = grid_to_svg(grid, scale=scale)
    png = grid_to_png(grid, scale=scale)
    report = {
        "ok": True,
        "source_size": [info.width, info.height],
        "grid": {"cols": info.cols, "rows": info.rows, "cell_px": [info.period_x, info.period_y]},
        "period_x": info.period_x, "period_y": info.period_y,
        "offset_x": info.offset_x, "offset_y": info.offset_y,
        "confidence_x": info.confidence_x, "confidence_y": info.confidence_y,
        "rms_x": info.rms_x, "rms_y": info.rms_y,
        "fft_period_x": info.fft_period_x, "fft_period_y": info.fft_period_y,
        "acf_period_x": info.acf_period_x, "acf_period_y": info.acf_period_y,
        "palette": palette, "palette_size": len(palette),
        "svg_bytes": len(svg),
    }
    return {"info": info, "grid": grid, "palette": palette, "png": png, "svg": svg, "report": report}


def refine_file(src, out_png, out_svg: Optional[str] = None, scale: int = 1,
                quant_tol: float = 12.0, json_path: Optional[str] = None,
                quantize: bool = True) -> dict:
    res = refine_image(src, scale=scale, quant_tol=quant_tol, quantize=quantize)
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    res["png"].save(out_png)
    if out_svg:
        p = Path(out_svg)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(res["svg"], encoding="utf-8")
    rep = dict(res["report"])
    rep["out_png"] = str(out_png)
    rep["png_size"] = list(res["png"].size)
    if out_svg:
        rep["out_svg"] = str(out_svg)
    if json_path:
        Path(json_path).parent.mkdir(parents=True, exist_ok=True)
        Path(json_path).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _print_json(payload: dict) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="perfect_pixel.py",
        description="Artboard V2.3.0 Perfect Pixel — FFT grid detection + Sobel alignment + crisp pixel refine/vector",
    )
    sub = parser.add_subparsers(dest="cmd")

    p_info = sub.add_parser("grid-info", help="Detect grid period/offset and print JSON report")
    p_info.add_argument("image")
    p_info.add_argument("--json", dest="json_out", default="", help="Write report JSON to file")

    p_ref = sub.add_parser("refine", help="Refine a distorted/blurry pixel-art image -> crisp PNG (+ SVG)")
    p_ref.add_argument("image")
    p_ref.add_argument("--out", required=True, help="Output PNG path")
    p_ref.add_argument("--svg", default="", help="Optional output SVG path")
    p_ref.add_argument("--scale", type=int, default=1, help="Integer upsample (nearest) for PNG/SVG")
    p_ref.add_argument("--quant-tol", type=float, default=12.0, help="Palette merge tolerance (RGB dist)")
    p_ref.add_argument("--no-quant", action="store_true", help="Disable palette quantisation")
    p_ref.add_argument("--json", dest="json_out", default="", help="Write report JSON to file")

    p_svg = sub.add_parser("to-svg", help="Analyze + resample + emit seam-free vector SVG")
    p_svg.add_argument("image")
    p_svg.add_argument("--out", required=True, help="Output SVG path")
    p_svg.add_argument("--scale", type=int, default=1)
    p_svg.add_argument("--quant-tol", type=float, default=12.0)
    p_svg.add_argument("--json", dest="json_out", default="")

    args = parser.parse_args(argv)
    if not args.cmd:
        parser.print_help()
        return 2
    if args.cmd == "grid-info":
        info = analyze_grid(args.image)
        rep = asdict(info)
        rep["ok"] = True
        if args.json_out:
            Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.json_out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        _print_json(rep)
        return 0
    if args.cmd == "refine":
        rep = refine_file(args.image, args.out, out_svg=args.svg or None, scale=args.scale,
                          quant_tol=args.quant_tol, json_path=args.json_out or None,
                          quantize=not args.no_quant)
        _print_json(rep)
        return 0
    if args.cmd == "to-svg":
        res = refine_image(args.image, scale=args.scale, quant_tol=args.quant_tol)
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(res["svg"], encoding="utf-8")
        rep = dict(res["report"])
        rep["out_svg"] = str(out)
        if args.json_out:
            Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.json_out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        _print_json(rep)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
