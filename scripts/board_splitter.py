#!/usr/bin/env python3
"""Artboard Showcase Board Splitter & Visual Analyzer (V2.3.1 / V1).

Detects and crops individual works from showcase boards (ACG merch sheets,
poster grids, stylized title contact sheets).  Unlike the V2.3.0 version this
module does not rely on a single border-colour estimate:

  1. detects and excludes the page chrome (uniform border frame, thin header
     logo/wordmark and footer line) and models the large-scale background
     gradient with a robust polynomial surface fit in CIE-Lab;
  2. combines a LAB local-background difference with multi-channel Sobel
     edges (hysteresis-free confident cores), morphological grouping, contour
     fill (silhouette fusion) and row/column projection-valley splitting;
  3. classifies every board as ``single_verified`` / ``split`` / ``needs_review``
     with per-piece confidence, and applies human ``overrides.json`` entries
     keyed by the source image SHA-256 (merge / split / add / remove / manual);
  4. writes numbered overlay review images, individual crops and, with
     ``--cutout``, RGBA mattes plus black/white background comparison sheets;
  5. writes ``split_manifest.json`` including per-group precision, recall,
     IoU>=0.75 match rate and rejection counts with explicit numerators and
     denominators when a ground-truth file is supplied.

Reference crops are for visual analysis only -- never feed them into a
deliverable asset library.

Usage:
  python scripts/board_splitter.py --input <img_or_dir> --out <out_dir> \
      [--cutout] [--overrides overrides.json] [--ground-truth ground_truth.json]
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

VERSION = "2.3.1-v1"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
STATUSES = ("single_verified", "split", "needs_review")

# Tunable constants (calibrated on the 22 reference boards; see V1 report).
MAX_WORK_SIDE = 1400          # working resolution for segmentation
MIN_AREA_RATIO = 0.0030       # smallest piece bbox / image area
MIN_SIDE_RATIO = 0.025        # smallest piece side / min(image side)
GROUP_RADIUS_RATIO = 0.0090   # dilation radius used to group letters -> piece
VALLEY_DENSITY = 0.05         # row/col projection threshold for a valley
VALLEY_MIN_RUN_RATIO = 0.012  # minimum valley run height / image height
HEADER_BAND = 0.115           # top chrome band (only thin components dropped)
HEADER_MAX_HEIGHT = 0.085
FOOTER_BAND = 0.935
SINGLE_MIN_AREA = 0.34        # one component covering this much => single_verified
LOW_CONFIDENCE = 0.50


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{int(rgb[0]):02x}{int(rgb[1]):02x}{int(rgb[2]):02x}"


def _dominant_palette(rgb_arr: np.ndarray, k: int = 5) -> list[str]:
    """Dominant colours of an RGB array (H,W,3)."""
    if rgb_arr is None or rgb_arr.size == 0:
        return []
    small = cv2.resize(rgb_arr, (min(96, rgb_arr.shape[1]), min(96, rgb_arr.shape[0])), interpolation=cv2.INTER_AREA)
    flat = small.reshape(-1, 3).astype(np.float32)
    if len(flat) < k:
        return [_rgb_to_hex(tuple(int(v) for v in flat[0]))]
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 16, 1.0)
    try:
        _, labels, centers = cv2.kmeans(flat, k, None, criteria, 2, cv2.KMEANS_PP_CENTERS)
        counts = np.bincount(labels.flatten(), minlength=k)
        order = np.argsort(-counts)
        return [_rgb_to_hex(tuple(int(round(c)) for c in centers[idx])) for idx in order]
    except cv2.error:
        return [_rgb_to_hex(tuple(int(v) for v in flat[len(flat) // 2]))]


def _estimate_border_bg(bgr: np.ndarray) -> tuple[np.ndarray, float]:
    """Legacy helper kept for backwards compatibility."""
    h, w = bgr.shape[:2]
    m = max(4, min(h, w) // 40)
    strips = np.concatenate([
        bgr[:m, :, :].reshape(-1, 3),
        bgr[-m:, :, :].reshape(-1, 3),
        bgr[:, :m, :].reshape(-1, 3),
        bgr[:, -m:, :].reshape(-1, 3),
    ], axis=0)
    return np.median(strips, axis=0), float(np.mean(np.std(strips, axis=0)))


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------- #
# Background / foreground modelling
# --------------------------------------------------------------------------- #

def _poly_terms(x: np.ndarray, y: np.ndarray) -> list[np.ndarray]:
    """Degree-3 2-D polynomial basis evaluated at normalised coords x,y in [-1,1]."""
    return [np.ones_like(x), x, y, x * x, y * y, x * y,
            x * x * x, y * y * y, x * x * y, x * y * y]


def _fit_background_surface(lab: np.ndarray, grad: np.ndarray, step: int = 6):
    """Robust polynomial fit of the board background in Lab space.

    Candidates are smooth pixels (local gradient below the 45th percentile),
    trimmed iteratively by residual so foreground items do not pull the
    surface.  Returns (coefs_per_channel, xs, ys) with xs/ys in [-1,1].
    """
    h, w = lab.shape[:2]
    ys_1d = np.linspace(-1.0, 1.0, h, dtype=np.float32)
    xs_1d = np.linspace(-1.0, 1.0, w, dtype=np.float32)
    xs, ys = np.meshgrid(xs_1d, ys_1d)

    sy = np.arange(0, h, step, dtype=np.int32)
    sx = np.arange(0, w, step, dtype=np.int32)
    gx, gy = np.meshgrid(xs_1d[sx], ys_1d[sy])
    px = lab[sy][:, sx].reshape(-1, 3).astype(np.float64)
    gs = grad[sy][:, sx].reshape(-1).astype(np.float64)
    gx = gx.ravel()
    gy = gy.ravel()
    inside = (np.abs(gx) < 0.93) & (np.abs(gy) < 0.93)
    if inside.sum() > 200:
        px, gs, gx, gy = px[inside], gs[inside], gx[inside], gy[inside]
    cand = gs <= np.percentile(gs, 45)
    A = np.stack([t.ravel() for t in _poly_terms(gx, gy)], axis=1).astype(np.float64)

    coefs: list[np.ndarray] = []
    for c in range(3):
        target = px[:, c]
        idx = cand.copy()
        sol = np.zeros(A.shape[1], dtype=np.float64)
        for _ in range(4):
            if idx.sum() < 60:
                break
            sol, *_ = np.linalg.lstsq(A[idx], target[idx], rcond=None)
            resid = np.abs(target - A @ sol)
            thr = float(np.percentile(resid[idx], 82))
            idx2 = idx & (resid <= max(thr, 1e-3))
            if idx2.sum() < 60:
                break
            idx = idx2
        coefs.append(sol.astype(np.float32))
    return coefs, xs, ys


def _eval_background(coefs: list[np.ndarray], xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    h, w = xs.shape
    terms = _poly_terms(xs, ys)
    out = np.empty((h, w, 3), dtype=np.float32)
    for c in range(3):
        acc = np.zeros((h, w), dtype=np.float32)
        for coef, term in zip(coefs[c], terms):
            acc += coef * term
        out[:, :, c] = acc
    return out


def _detect_frame_margin(small_rgb: np.ndarray) -> dict[str, int]:
    """Detect a uniform coloured frame printed around the board edge.

    A line (row or column) belongs to the frame when its colours are nearly
    constant along the line and close to the outermost line colour."""
    h, w = small_rgb.shape[:2]
    max_scan = max(2, int(min(h, w) * 0.035))
    arr = small_rgb.astype(np.float32)

    def scan(side: str) -> int:
        ref = {
            "top": arr[0, w // 2, :],
            "bottom": arr[h - 1, w // 2, :],
            "left": arr[h // 2, 0, :],
            "right": arr[h // 2, w - 1, :],
        }[side]
        k = 0
        for i in range(max_scan):
            line = {"top": arr[i, :, :], "bottom": arr[h - 1 - i, :, :],
                    "left": arr[:, i, :], "right": arr[:, w - 1 - i, :]}[side]
            uniform = float(np.mean(np.abs(line - np.median(line, axis=0)).sum(axis=1) < 28.0)) >= 0.9
            close = float(np.mean(np.linalg.norm(line - ref, axis=1) < 45.0)) >= 0.75
            if uniform and close:
                k = i + 1
            else:
                break
        if k >= max_scan:
            # uniform colour all the way through the scan cap = gradient, not a frame
            return 0
        if k > 0:
            # a real printed frame jumps to a different colour just inside the
            # band; a smooth gradient background keeps matching -> not a frame
            inner = {"top": arr[min(h - 1, k), :, :], "bottom": arr[max(0, h - 1 - k), :, :],
                     "left": arr[:, min(w - 1, k), :], "right": arr[:, max(0, w - 1 - k), :]}[side]
            jump = float(np.mean(np.linalg.norm(inner - ref, axis=1)))
            if jump < 16.0:
                return 0
        return k

    return {"top": scan("top"), "bottom": scan("bottom"), "left": scan("left"), "right": scan("right")}


# --------------------------------------------------------------------------- #
# Segmentation
# --------------------------------------------------------------------------- #

def _pick_thresholds(de: np.ndarray, grad: np.ndarray, target_cov: float = 0.24) -> tuple[float, float]:
    """Choose (t_diff, t_grad) so the confident-core coverage hits ~target_cov.

    The union ``(de > t_diff) | (grad > t_grad)`` is evaluated on a 4px
    subsample over a grid of percentile pairs; among pairs whose coverage is
    within +/-0.035 of the target, the highest (strictest) threshold pair is
    preferred so faint watermarks stay out.
    """
    de_s = de[::4, ::4].ravel()
    gr_s = grad[::4, ::4].ravel()
    pds = [88, 86, 84, 82, 80, 78, 76, 74, 72, 70, 68, 66, 64, 62, 60, 58, 56]
    pgs = [98, 97, 96, 95, 94, 93, 92, 91, 90, 89, 88, 86, 84]
    best = None
    best_score = 1e9
    for pd_ in pds:
        td = float(np.percentile(de_s, pd_))
        if td < 16.0:
            td = 16.0
        if td > 120.0:
            td = 120.0
        de_mask = de_s > td
        for pg in pgs:
            tg = float(np.percentile(gr_s, pg))
            tg = float(np.clip(tg, 30.0, 100.0))
            cov = float(np.mean(de_mask | (gr_s > tg)))
            # prefer coverage near target; tie-break toward stricter thresholds
            score = abs(cov - target_cov) + 0.002 * (100 - pd_) + 0.001 * (100 - pg)
            if score < best_score:
                best_score = score
                best = (td, tg)
    return best if best else (40.0, 60.0)


def _segment_foreground(small_rgb: np.ndarray) -> dict[str, Any]:
    """Return confident foreground cores, gradient/Lab maps and thresholds.

    The background gradient is modelled with a robust polynomial surface in
    Lab.  A pixel is a confident foreground core when its Lab distance to the
    fitted background is large OR its multi-channel gradient is strong.  Thin
    outlines and filled interiors are recovered later by contour fill after
    grouping, so the core mask stays conservative (no faint watermark growth).
    """
    h, w = small_rgb.shape[:2]
    lab = cv2.cvtColor(small_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)

    blur = cv2.GaussianBlur(lab, (0, 0), 0.9)
    gx = cv2.Sobel(blur, cv2.CV_32F, 1, 0, ksize=3) * 0.25
    gy = cv2.Sobel(blur, cv2.CV_32F, 0, 1, ksize=3) * 0.25
    gl = np.sqrt(gx[:, :, 0] ** 2 + gy[:, :, 0] ** 2)
    ga = np.sqrt(gx[:, :, 1] ** 2 + gy[:, :, 1] ** 2)
    gb = np.sqrt(gx[:, :, 2] ** 2 + gy[:, :, 2] ** 2)
    grad = gl + 0.65 * ga + 0.65 * gb

    coefs, xs, ys = _fit_background_surface(lab, grad)
    bg = _eval_background(coefs, xs, ys)
    de = np.linalg.norm(lab - bg, axis=2)

    t_diff, t_grad = _pick_thresholds(de, grad)

    core = ((de > t_diff) | (grad > t_grad)).astype(np.uint8) * 255
    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    core = cv2.morphologyEx(core, cv2.MORPH_OPEN, k3)
    r_close = max(1, int(round(0.0015 * max(h, w))))
    kc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r_close + 1, 2 * r_close + 1))
    core = cv2.morphologyEx(core, cv2.MORPH_CLOSE, kc)
    return {
        "lab": lab, "de": de, "grad": grad, "edges": core,
        "fill": core, "t_grad": t_grad, "t_diff": t_diff,
        "bg_coefs": coefs,
    }


def _find_valley(profile: np.ndarray, min_run: int) -> tuple[int, int] | None:
    low = profile < VALLEY_DENSITY
    n = len(low)
    i = 0
    while i < n:
        if not low[i]:
            i += 1
            continue
        j = i
        while j < n and low[j]:
            j += 1
        if j - i >= min_run and i > int(n * 0.06) and j < int(n * 0.94):
            if profile[:i].max() > 0.25 and profile[j:].max() > 0.25:
                return (i, j)
        i = j
    return None


def _valley_split_box(filled: np.ndarray, ox: int, oy: int, w: int, h: int, min_run: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []

    def recurse(m: np.ndarray, x0: int, y0: int) -> None:
        col = (m > 0).mean(axis=0)
        seg = _find_valley(col, min_run)
        if seg is not None:
            c0, c1 = seg
            recurse(m[:, :c0], x0, y0)
            recurse(m[:, c1:], x0 + c1, y0)
            return
        row = (m > 0).mean(axis=1)
        seg = _find_valley(row, min_run)
        if seg is not None:
            r0, r1 = seg
            recurse(m[:r0, :], x0, y0)
            recurse(m[r1:, :], x0, y0 + r1)
            return
        ys, xs = np.where(m > 0)
        if len(xs) == 0:
            return
        sx1, sx2, sy1, sy2 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
        bw, bh = sx2 - sx1, sy2 - sy1
        if bw < 8 or bh < 8:
            return
        subm = m[sy1:sy2, sx1:sx2] > 0
        results.append({
            "x": x0 + sx1, "y": y0 + sy1, "w": bw, "h": bh,
            "area_ratio": (bw * bh) / float(w * h),
            "fill_ratio": float(subm.mean()),
        })

    recurse((filled > 0).astype(np.uint8) * 255, ox, oy)
    return results


def _clean_isolated_blobs(raw: np.ndarray, h: int, w: int) -> np.ndarray:
    """Remove tiny isolated foreground blobs that form background decoration."""
    total = float(h * w)
    num, labels, stats, _ = cv2.connectedComponentsWithStats(raw, connectivity=8)
    big = np.zeros_like(raw)
    small_ids: list[int] = []
    for lbl in range(1, num):
        x, y, bw, bh, area = stats[lbl]
        if bw * bh >= 0.0012 * total or area >= 0.00045 * total:
            big[y:y + bh, x:x + bw][labels[y:y + bh, x:x + bw] == lbl] = 255
        else:
            small_ids.append(lbl)
    if not small_ids:
        return raw
    prox = max(8, int(round(0.040 * max(h, w))))
    kp = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * prox + 1, 2 * prox + 1))
    big_d = cv2.dilate(big, kp)
    keep = big.copy()
    for lbl in small_ids:
        x, y, bw, bh, _area = stats[lbl]
        comp = labels[y:y + bh, x:x + bw] == lbl
        if bool((big_d[y:y + bh, x:x + bw][comp] > 0).any()):
            keep[y:y + bh, x:x + bw][comp] = 255
    return keep


def _filled_density(cm: np.ndarray) -> float:
    cnts, _ = cv2.findContours(cm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(cm)
    for cnt in cnts:
        if cv2.contourArea(cnt) >= 4:
            cv2.drawContours(filled, [cnt], -1, 255, thickness=cv2.FILLED)
    return float((filled > 0).sum()) / float(max(1, cm.shape[0] * cm.shape[1]))


def _drop_open_decoration_lines(raw: np.ndarray, h: int, w: int) -> tuple[np.ndarray, np.ndarray]:
    """Separate sparse stroke networks (background neon strokes / swirl curves
    / connected frame webs) from solid piece blobs.

    A closed frame silhouette fills its external contour (density ~1.0);
    a thin stroke network has low raw density and moderate contour fill.  For
    dropped networks, their large enclosed holes (e.g. the interiors of card
    frames) are recovered as solid seeds so framed cards keep their boxes.
    Returns (clean_raw, seed_mask).
    """
    num, labels, stats, _ = cv2.connectedComponentsWithStats(raw, connectivity=8)
    out = raw.copy()
    seeds = np.zeros_like(raw)
    maxside = float(max(h, w))
    total = float(h * w)
    for lbl in range(1, num):
        x, y, bw, bh, area = stats[lbl]
        rim_touch = (x <= 1 or y <= 1 or x + bw >= w - 1 or y + bh >= h - 1)
        if rim_touch:
            # page border / frame web: always dropped; recover enclosed piece-
            # sized holes only when the blob is a sparse web (not a solid page).
            cm = (labels[y:y + bh, x:x + bw] == lbl).astype(np.uint8) * 255
            dens = area / float(max(1, bw * bh))
            fd = _filled_density(cm)
            if dens < 0.15 and fd < 0.80:
                cnts, hier = cv2.findContours(cm, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
                if hier is not None:
                    for i, cnt in enumerate(cnts):
                        if hier[0][i][3] != -1:
                            ca = cv2.contourArea(cnt)
                            if 0.012 * total <= ca <= 0.30 * total:
                                cv2.drawContours(seeds[y:y + bh, x:x + bw], [cnt], -1, 255, thickness=cv2.FILLED)
            out[y:y + bh, x:x + bw][cm > 0] = 0
            continue
        if max(bw, bh) < 0.10 * maxside:
            continue
        dens = area / float(max(1, bw * bh))
        if dens > 0.30:
            continue  # not sparse -> likely a real glyph / pattern blob
        cm = (labels[y:y + bh, x:x + bw] == lbl).astype(np.uint8) * 255
        fd = _filled_density(cm)
        if dens < 0.15 and fd < 0.80:
            # sparse stroke network -> drop it, but recover large enclosed holes
            cnts, hier = cv2.findContours(cm, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
            if hier is not None:
                for i, cnt in enumerate(cnts):
                    if hier[0][i][3] != -1:  # a hole inside another contour
                        ca = cv2.contourArea(cnt)
                        if 0.012 * total <= ca <= 0.30 * total:
                            cv2.drawContours(seeds[y:y + bh, x:x + bw], [cnt], -1, 255, thickness=cv2.FILLED)
            out[y:y + bh, x:x + bw][cm > 0] = 0
        elif fd < 0.18:
            out[y:y + bh, x:x + bw][cm > 0] = 0
    return out, seeds


def _component_boxes(raw: np.ndarray, edges: np.ndarray, h: int, w: int) -> tuple[list[dict[str, Any]], None]:
    """Group confident foreground cores into piece boxes.

    Two-pass grouping: large solid blobs (cards, badges, framed boxes) are
    never dilated so neighbouring items keep their own boxes; small blobs
    (letters, sparkles, details) are dilated by a small radius so all parts of
    one title / logo merge.  For each group the external contours of the *raw*
    cores are filled (silhouette fusion), the tight box of the raw pixels is
    the bbox and ``fill_ratio`` = contour-filled area / bbox area.  Solid
    merged boxes are split at empty row/column projection valleys.
    """
    raw, seeds = _drop_open_decoration_lines(raw, h, w)
    raw = _clean_isolated_blobs(raw, h, w)
    seeds = cv2.bitwise_and(seeds, cv2.bitwise_not(0 * raw))
    total = float(h * w)

    num, labels, stats, _ = cv2.connectedComponentsWithStats(raw, connectivity=8)
    big = np.zeros_like(raw)
    small = np.zeros_like(raw)
    for lbl in range(1, num):
        x, y, bw, bh, area = stats[lbl]
        comp_mask = labels[y:y + bh, x:x + bw] == lbl
        if area >= 0.0016 * total and area >= 0.16 * max(1, bw * bh):
            big[y:y + bh, x:x + bw][comp_mask] = 255
        else:
            small[y:y + bh, x:x + bw][comp_mask] = 255

    big = cv2.bitwise_or(big, seeds)
    radius = max(4, int(round(GROUP_RADIUS_RATIO * max(h, w))))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))

    # Attach small clusters to a big blob only when they lie within `radius`
    # of exactly one big blob.  A cluster bridging two or more big blobs is
    # background decoration and is dropped (prevents chain-merging).  A
    # standalone dense text cluster (title specimen) is kept as its own group.
    num_b, big_lbl = cv2.connectedComponents(big, connectivity=8)
    big_d = cv2.dilate((big > 0).astype(np.uint8), ker) > 0
    num_s, s_lbl, s_stats, _ = cv2.connectedComponentsWithStats(small, connectivity=8)
    grouped = np.zeros((h, w), dtype=np.uint8)
    for bid in range(1, num_b):
        grouped[big_lbl == bid] = 255
    # store bridges/clusters per big id in a dict of masks (lazy)
    extra: dict[int, np.ndarray] = {}
    standalone = np.zeros((h, w), dtype=np.uint8)
    for sid in range(1, num_s):
        x, y, bw, bh, area = s_stats[sid]
        comp = s_lbl[y:y + bh, x:x + bw] == sid
        ex1, ey1 = max(0, x - radius), max(0, y - radius)
        ex2, ey2 = min(w, x + bw + radius), min(h, y + bh + radius)
        sub_d = big_d[ey1:ey2, ex1:ex2]
        sub_b = big_lbl[ey1:ey2, ex1:ex2]
        ids = sorted(set(int(v) for v in np.unique(sub_b[sub_d])) - {0})
        if len(ids) == 1:
            bid = ids[0]
            if bid not in extra:
                extra[bid] = np.zeros((h, w), dtype=np.uint8)
            # paint the cluster dilated by radius so it touches the big blob
            cm = (s_lbl == sid).astype(np.uint8) * 255
            cm_d = cv2.dilate(cm, ker)
            extra[bid] = cv2.bitwise_or(extra[bid], cm_d)
        elif len(ids) == 0:
            cm = (s_lbl[y:y + bh, x:x + bw] == sid).astype(np.uint8) * 255
            dens = _filled_density(cm)
            if dens >= 0.35 and (bw * bh) >= 0.012 * total:
                cm_d = cv2.dilate((s_lbl == sid).astype(np.uint8) * 255, ker)
                standalone = cv2.bitwise_or(standalone, cm_d)
    for bid, m in extra.items():
        grouped = cv2.bitwise_or(grouped, cv2.bitwise_and(m, big_d | (big > 0)))
        # also keep cluster pixels themselves inside grouped via dilation contact
        grouped = cv2.bitwise_or(grouped, m)
    grouped = cv2.bitwise_or(grouped, standalone)
    num, labels = cv2.connectedComponents(grouped, connectivity=8)

    boxes: list[dict[str, Any]] = []
    for lbl in range(1, num):
        comp = labels == lbl
        raw_in = (raw > 0) & comp
        seed_in = (seeds > 0) & comp
        ys, xs = np.where(raw_in | seed_in)
        if len(xs) == 0:
            continue
        x1, x2, y1, y2 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
        bw, bh = x2 - x1, y2 - y1
        cm = raw_in[y1:y2, x1:x2].astype(np.uint8) * 255
        cnts, _ = cv2.findContours(cm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        filled = np.zeros_like(cm)
        for cnt in cnts:
            if cv2.contourArea(cnt) >= 12:
                cv2.drawContours(filled, [cnt], -1, 255, thickness=cv2.FILLED)
        filled = cv2.bitwise_or(filled, seed_in[y1:y2, x1:x2].astype(np.uint8) * 255)
        fill_ratio = float((filled > 0).sum()) / max(1, bw * bh)
        boxes.append({
            "x": x1, "y": y1, "w": bw, "h": bh,
            "area_ratio": (bw * bh) / float(w * h),
            "fill_ratio": fill_ratio,
            "filled": filled,
            "label": lbl,
            "from_seed": bool(seed_in.any()),
        })

    split_boxes: list[dict[str, Any]] = []
    min_run = max(4, int(round(VALLEY_MIN_RUN_RATIO * h)))
    min_run_solid = max(4, int(round(0.006 * h)))
    for b in boxes:
        if b.get("from_seed"):
            split_boxes.append({k: v for k, v in b.items() if k != "filled"})
        elif b["fill_ratio"] >= 0.94 and (b["w"] > 0.10 * w or b["h"] > 0.10 * h):
            split_boxes.extend(_valley_split_box(b["filled"], b["x"], b["y"], w, h, min_run_solid))
        elif b["fill_ratio"] >= 0.62 and (b["w"] > 0.10 * w or b["h"] > 0.10 * h):
            split_boxes.extend(_valley_split_box(b["filled"], b["x"], b["y"], w, h, min_run))
        else:
            split_boxes.append({k: v for k, v in b.items() if k != "filled"})
    return split_boxes, None


def _filled_mask_of_box(raw: np.ndarray, bx: int, by: int, bw: int, bh: int) -> np.ndarray:
    """Filled silhouette mask (0/255) for a piece box cut from the core mask."""
    cm = (raw[by:by + bh, bx:bx + bw] > 0).astype(np.uint8) * 255
    cnts, _ = cv2.findContours(cm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = np.zeros_like(cm)
    for cnt in cnts:
        if cv2.contourArea(cnt) >= 6:
            cv2.drawContours(out, [cnt], -1, 255, thickness=cv2.FILLED)
    k = np.ones((3, 3), np.uint8)
    return cv2.bitwise_or(out, cv2.dilate(cm, k))


# --------------------------------------------------------------------------- #
# Piece quality / confidence
# --------------------------------------------------------------------------- #

def _piece_confidence(fill_ratio: float, mean_de: float, edge_density: float, area_ratio: float) -> float:
    solidity = min(1.0, fill_ratio / 0.62)
    contrast = min(1.0, mean_de / 38.0)
    edge = min(1.0, edge_density / 0.16)
    size = min(1.0, area_ratio / 0.02)
    score = 0.34 * solidity + 0.30 * contrast + 0.22 * edge + 0.14 * size
    return round(float(np.clip(score, 0.05, 0.99)), 3)


def _is_chrome(box: dict[str, Any], h: int, w: int) -> str | None:
    x, y, bw, bh = box["x"], box["y"], box["w"], box["h"]
    y2 = y + bh
    if y2 <= HEADER_BAND * h and bh <= HEADER_MAX_HEIGHT * h and bw <= 0.52 * w:
        return "header"
    if y2 <= HEADER_BAND * h and bh <= 0.035 * h:
        return "header"
    if y <= 0.07 * h and bh <= 0.11 * h and bw <= 0.25 * w:
        return "header"
    if y >= FOOTER_BAND * h and bh <= 0.065 * h:
        return "footer"
    # thin full-width watermark / slogan text line across the content area
    if bh <= 0.022 * h and bw >= 0.40 * w:
        return "watermark_text"
    return None


def _is_border_decoration(box: dict[str, Any], h: int, w: int) -> bool:
    x, y, bw, bh = box["x"], box["y"], box["w"], box["h"]
    if bw < 0.13 * w and (x < 0.02 * w or x + bw > 0.98 * w):
        return True
    if bh < 0.13 * h and (y < 0.02 * h or y + bh > 0.98 * h):
        return True
    # very wide short band = enclosed background hole / decorative strip
    if bw > 0.82 * w and bh < 0.24 * h:
        return True
    return False


# --------------------------------------------------------------------------- #
# Overrides (keyed by source SHA-256)
# --------------------------------------------------------------------------- #

def _iouou(a: list[float], b: list[float]) -> float:
    ax1, ay1, aw, ah = a
    bx1, by1, bw, bh = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax1 + aw, bx1 + bw), min(ay1 + ah, by1 + bh)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def box_iou(a: list[float], b: list[float]) -> float:
    """IoU for boxes in [x, y, w, h] format (same coordinate space)."""
    return _iouou(list(a), list(b))


def _norm_to_pixel(b: list[float], w: int, h: int) -> dict[str, Any]:
    x, y, bw, bh = [float(v) for v in b[:4]]
    x1, y1 = max(0, int(round(x * w))), max(0, int(round(y * h)))
    x2, y2 = min(w, int(round((x + bw) * w))), min(h, int(round((y + bh) * h)))
    return {"x": x1, "y": y1, "w": max(1, x2 - x1), "h": max(1, y2 - y1), "manual": True}


def _apply_overrides(auto_boxes: list[dict[str, Any]], entry: dict[str, Any] | None,
                     w: int, h: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply one overrides.json entry.

    Boxes in the override file are normalised ``[x, y, w, h]`` unless the entry
    sets ``"coord_space": "pixel"``.  Supported ops (applied in this order):
    ``manual_boxes`` (full replacement), ``remove`` (1-based indices),
    ``merge`` (list of index groups), ``split`` ({index, boxes}), ``add``.
    """
    if not entry:
        return auto_boxes, []
    applied: list[dict[str, Any]] = []
    space = entry.get("coord_space", "normalized")

    def conv(b: list[float]) -> dict[str, Any]:
        if space == "pixel":
            x, y, bw, bh = [float(v) for v in b[:4]]
            return {"x": int(round(x)), "y": int(round(y)), "w": int(round(bw)), "h": int(round(bh)), "manual": True}
        return _norm_to_pixel(b, w, h)

    boxes = [dict(b) for b in auto_boxes]
    if entry.get("manual_boxes"):
        boxes = [conv(b) for b in entry["manual_boxes"]]
        applied.append({"op": "manual_boxes", "count": len(boxes), "note": entry.get("note", "")})
    for idx in sorted(entry.get("remove", []), reverse=True):
        i = int(idx)
        if 1 <= i <= len(boxes):
            boxes.pop(i - 1)
            applied.append({"op": "remove", "index": i})
    for group in entry.get("merge", []):
        ids = sorted({int(i) for i in group if 1 <= int(i) <= len(boxes)})
        if len(ids) >= 2:
            sel = [boxes[i - 1] for i in ids]
            x1 = min(b["x"] for b in sel)
            y1 = min(b["y"] for b in sel)
            x2 = max(b["x"] + b["w"] for b in sel)
            y2 = max(b["y"] + b["h"] for b in sel)
            for i in reversed(ids):
                boxes.pop(i - 1)
            boxes.append({"x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1, "manual": True})
            applied.append({"op": "merge", "indices": ids, "merged_bbox": [x1, y1, x2 - x1, y2 - y1]})
    for item in entry.get("split", []):
        i = int(item.get("index", 0))
        repl = item.get("boxes", [])
        if 1 <= i <= len(boxes) and repl:
            boxes.pop(i - 1)
            for b in repl:
                boxes.append(conv(b))
            applied.append({"op": "split", "index": i, "into": len(repl)})
    for b in entry.get("add", []):
        boxes.append(conv(b))
        applied.append({"op": "add", "box": b})
    return boxes, applied


# --------------------------------------------------------------------------- #
# Rendering helpers: overlay, cutout, contacts
# --------------------------------------------------------------------------- #

def _draw_overlay(small_rgb: np.ndarray, boxes: list[dict[str, Any]], out_path: Path,
                  status: str, header_y: int, footer_y: int, scale_to: int = 1400) -> None:
    img = Image.fromarray(small_rgb)
    k = scale_to / max(img.size)
    if k > 1:
        img = img.resize((int(img.width * k), int(img.height * k)), Image.LANCZOS)
    kx = img.width / small_rgb.shape[1]
    ky = img.height / small_rgb.shape[0]
    dr = ImageDraw.Draw(img, "RGBA")
    dr.rectangle([0, 0, img.width, int(header_y * ky)], fill=(120, 120, 120, 42))
    dr.rectangle([0, int(footer_y * ky), img.width, img.height], fill=(120, 120, 120, 42))
    try:
        font = ImageFont.truetype("arial.ttf", max(14, img.width // 62))
    except Exception:
        font = ImageFont.load_default()
    for i, b in enumerate(boxes, 1):
        x1, y1 = b["x"] * kx, b["y"] * ky
        x2, y2 = (b["x"] + b["w"]) * kx, (b["y"] + b["h"]) * ky
        if status == "single_verified":
            color = (40, 110, 230, 255)
        elif b.get("needs_review") or status == "needs_review":
            color = (240, 140, 20, 255)
        else:
            color = (20, 170, 90, 255)
        dr.rectangle([x1, y1, x2, y2], outline=color, width=max(3, img.width // 380))
        label = f"{i:02d} {float(b.get('confidence', 0.0)):.2f}"
        tw = dr.textlength(label, font=font)
        dr.rectangle([x1, max(0, y1 - 22), x1 + tw + 10, max(22, y1)], fill=color)
        dr.text((x1 + 5, max(2, y1 - 20)), label, fill=(255, 255, 255), font=font)
    img.save(out_path, quality=88)


def _alpha_over(bg_rgb: tuple[int, int, int], rgba: Image.Image) -> Image.Image:
    bg = Image.new("RGB", rgba.size, bg_rgb)
    bg.paste(rgba, (0, 0), rgba.split()[3])
    return bg


def _build_cutout_matte(crop_rgb: np.ndarray, coarse_mask: np.ndarray, src_alpha: np.ndarray | None,
                        is_dark_bg: bool) -> tuple[np.ndarray, dict[str, Any]]:
    """Create an honest coarse alpha matte for a crop (visible pixels only)."""
    h, w = crop_rgb.shape[:2]
    if src_alpha is not None:
        alpha = src_alpha.astype(np.float32)
        mode = "source_alpha"
    else:
        m = cv2.resize(coarse_mask.astype(np.float32) / 255.0, (w, h), interpolation=cv2.INTER_LINEAR)
        m = np.clip((m - 0.15) / 0.7, 0.0, 1.0)
        if is_dark_bg:
            lum = crop_rgb.astype(np.float32).max(axis=2)
            key = np.clip((lum - 10.0) / 42.0, 0.0, 1.0)
            m = np.maximum(m * 0.85, key * (m > 0.15))
        elif h > 4 and w > 4:
            m = cv2.GaussianBlur(m, (0, 0), 1.2)
        alpha = np.clip(m, 0.0, 1.0) * 255.0
        mode = "coarse_segmentation_mask"
    alpha = np.clip(alpha, 0, 255).astype(np.uint8)
    valid = alpha > 10
    semi = float(np.mean(alpha[valid] < 245)) if bool(valid.any()) else 0.0
    meta = {
        "matte_mode": mode,
        "semi_transparent_pixel_ratio": round(semi, 4),
        "matte_quality": "coarse_auto",
        "visible_only": True,
        "occluded_region_reconstructed": False,
    }
    return alpha, meta


def _save_cutout_bw_sheet(tiles: list[dict[str, Any]], out_path: Path) -> None:
    if not tiles:
        return
    tile_w, tile_h = 300, 300
    pad, label_h = 12, 20
    cols = 2
    rows = math.ceil(len(tiles) / cols)
    sheet = Image.new("RGB", (cols * (2 * tile_w + pad) + pad, rows * (tile_h + label_h + pad) + pad), (235, 235, 238))
    dr = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 13)
    except Exception:
        font = ImageFont.load_default()
    for idx, t in enumerate(tiles):
        r, c = divmod(idx, cols)
        ox = pad + c * (2 * tile_w + pad)
        oy = pad + r * (tile_h + label_h + pad)
        im = Image.open(t["rgba"]).convert("RGBA")
        im.thumbnail((tile_w - 8, tile_h - 8), Image.LANCZOS)
        for j, bg in enumerate(((0, 0, 0), (255, 255, 255))):
            cell = Image.new("RGB", (tile_w, tile_h), bg)
            px = (tile_w - im.width) // 2
            py = (tile_h - im.height) // 2
            cell.paste(im, (px, py), im)
            sheet.paste(cell, (ox + j * (tile_w + pad), oy + label_h))
        dr.rectangle([ox + 1, oy + label_h + 1, ox + 2 * tile_w + pad - 2, oy + label_h + tile_h - 2],
                     outline=(180, 180, 185))
        dr.text((ox + 2, oy + 2), f"{t['label']}  | black / white", fill=(30, 30, 34), font=font)
    sheet.save(out_path, quality=90)


# --------------------------------------------------------------------------- #
# Core board processing
# --------------------------------------------------------------------------- #

def split_board_image(
    img_path: Path,
    out_dir: Path,
    min_area_ratio: float = MIN_AREA_RATIO,
    max_area_ratio: float = 0.97,
    pad: int = 8,
    *,
    cutout: bool = False,
    override_entry: dict[str, Any] | None = None,
    group: str = "",
    rel_path: str = "",
    max_work_side: int = MAX_WORK_SIDE,
    page_type_hint: str | None = None,
) -> dict[str, Any]:
    img_path = Path(img_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sha = _sha256_file(img_path)
    stem = img_path.stem

    pil_img = Image.open(img_path)
    pil_img.load()
    W, H = pil_img.size
    mode = pil_img.mode
    has_meaningful_alpha = False
    if mode in ("RGBA", "LA"):
        alpha_full = np.array(pil_img.convert("RGBA").split()[3])
        has_meaningful_alpha = float(np.mean(alpha_full < 16)) > 0.04
        del alpha_full

    scale = min(1.0, float(max_work_side) / float(max(W, H)))
    sw, sh = max(1, int(round(W * scale))), max(1, int(round(H * scale)))
    src_alpha_small = None
    if mode == "RGBA" and has_meaningful_alpha:
        rgba_small = pil_img.convert("RGBA").resize((sw, sh), Image.LANCZOS)
        arr = np.array(rgba_small)
        src_alpha_small = arr[:, :, 3].copy()
        small_rgb = arr[:, :, :3].copy()
        del arr, rgba_small
    else:
        small_rgb = np.array(pil_img.convert("RGB").resize((sw, sh), Image.LANCZOS))
    sx, sy = W / float(sw), H / float(sh)

    frame = _detect_frame_margin(small_rgb)
    work = small_rgb.copy()
    border_mask = np.zeros((sh, sw), dtype=bool)
    if frame["top"] > 2:
        border_mask[:frame["top"], :] = True
    if frame["bottom"] > 2:
        border_mask[sh - frame["bottom"]:, :] = True
    if frame["left"] > 2:
        border_mask[:, :frame["left"]] = True
    if frame["right"] > 2:
        border_mask[:, sw - frame["right"]:] = True
    if border_mask.any():
        med = np.median(work[~border_mask].reshape(-1, 3), axis=0)
        work[border_mask] = med.astype(np.uint8)

    if has_meaningful_alpha and src_alpha_small is not None:
        core = (src_alpha_small > 20).astype(np.uint8) * 255
        seg = {"de": np.zeros((sh, sw), dtype=np.float32), "edges": core, "fill": core,
               "t_grad": 0.0, "t_diff": 0.0}
    else:
        seg = _segment_foreground(work)

    fill = seg["fill"].copy()
    if border_mask.any():
        fill[border_mask] = 0
    edges = seg["edges"]

    raw_boxes, _ = _component_boxes(fill, edges, sh, sw)

    min_side_px = MIN_SIDE_RATIO * min(sw, sh)
    filtered: list[dict[str, Any]] = []
    chrome_excluded: list[dict[str, Any]] = []
    rejected_small = 0
    rejected_decor = 0
    rejected_lowfill = 0
    for s in raw_boxes:
        chrome_zone = _is_chrome(s, sh, sw)
        if chrome_zone:
            chrome_excluded.append({
                "reason": chrome_zone,
                "bbox_norm": [round(s["x"] / sw, 4), round(s["y"] / sh, 4),
                              round(s["w"] / sw, 4), round(s["h"] / sh, 4)],
            })
            continue
        if _is_border_decoration(s, sh, sw):
            rejected_decor += 1
            continue
        if (s["w"] < min_side_px or s["h"] < min_side_px or s["area_ratio"] < min_area_ratio
                or s["area_ratio"] > max_area_ratio):
            rejected_small += 1
            continue
        if s["fill_ratio"] < 0.10:
            rejected_lowfill += 1
            continue
        bx, by, bw, bh = s["x"], s["y"], s["w"], s["h"]
        region_de = seg["de"][by:by + bh, bx:bx + bw]
        region_edges = (edges[by:by + bh, bx:bx + bw] > 0)
        mean_de = float(region_de.mean()) if region_de.size else 0.0
        edge_dens = float(region_edges.mean()) if region_edges.size else 0.0
        conf = _piece_confidence(s["fill_ratio"], mean_de, edge_dens, s["area_ratio"])
        # tiny low-fill isolated sparkle/decoration blob (4-point star, dot)
        if s["area_ratio"] < 0.013 and s["fill_ratio"] < 0.30 and conf < 0.75:
            rejected_lowfill += 1
            continue
        s2 = dict(s)
        s2["mean_de"] = round(mean_de, 2)
        s2["edge_density"] = round(edge_dens, 4)
        s2["confidence"] = conf
        filtered.append(s2)

    # merge duplicates and suppress boxes mostly contained in a larger box
    filtered.sort(key=lambda b: -(b["w"] * b["h"]))
    kept: list[dict[str, Any]] = []
    for b in filtered:
        duplicate = False
        for k in kept:
            iou = _iouou([b["x"], b["y"], b["w"], b["h"]], [k["x"], k["y"], k["w"], k["h"]])
            ix1, iy1 = max(b["x"], k["x"]), max(b["y"], k["y"])
            ix2, iy2 = min(b["x"] + b["w"], k["x"] + k["w"]), min(b["y"] + b["h"], k["y"] + k["h"])
            overlap = max(0, ix2 - ix1) * max(0, iy2 - iy1) / float(max(1, b["w"] * b["h"]))
            if iou > 0.65 or overlap > 0.70:
                duplicate = True
                if iou > 0.65 and b["confidence"] > k["confidence"]:
                    k.update(b)
                break
        if not duplicate:
            kept.append(b)

    # merge boxes whose bboxes overlap substantially (parts of one sticker)
    merged_pass = True
    while merged_pass:
        merged_pass = False
        kept.sort(key=lambda b: -(b["w"] * b["h"]))
        for i in range(len(kept)):
            for j in range(i + 1, len(kept)):
                a, c = kept[i], kept[j]
                ix1, iy1 = max(a["x"], c["x"]), max(a["y"], c["y"])
                ix2, iy2 = min(a["x"] + a["w"], c["x"] + c["w"]), min(a["y"] + a["h"], c["y"] + c["h"])
                inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
                smaller = float(min(a["w"] * a["h"], c["w"] * c["h"]))
                both_fragment = (a.get("fill_ratio", 1.0) < 0.62 and c.get("fill_ratio", 1.0) < 0.62)
                small_ar = min(a.get("area_ratio", 1.0), c.get("area_ratio", 1.0))
                gx = max(0, max(a["x"], c["x"]) - min(a["x"] + a["w"], c["x"] + c["w"]))
                gy = max(0, max(a["y"], c["y"]) - min(a["y"] + a["h"], c["y"] + c["h"]))
                ov_y = max(0, min(a["y"] + a["h"], c["y"] + c["h"]) - max(a["y"], c["y"]))
                ov_x = max(0, min(a["x"] + a["w"], c["x"] + c["w"]) - max(a["x"], c["x"]))
                maxside_w = float(max(sh, sw))
                tiny = small_ar < 0.021
                aligned_gap = tiny and ((gx <= 0.012 * maxside_w and ov_y >= 0.55 * min(a["h"], c["h"])) or
                                        (gy <= 0.012 * maxside_w and ov_x >= 0.55 * min(a["w"], c["w"])))
                ov_ratio = (inter / smaller) if smaller > 0 else 0.0
                do_merge = (ov_ratio >= 0.30) or (tiny and ov_ratio >= 0.12) or aligned_gap
                if do_merge and both_fragment and not a.get("manual") and not c.get("manual"):
                    x1 = min(a["x"], c["x"]); y1 = min(a["y"], c["y"])
                    x2 = max(a["x"] + a["w"], c["x"] + c["w"]); y2 = max(a["y"] + a["h"], c["y"] + c["h"])
                    a.update({
                        "x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1,
                        "area_ratio": ((x2 - x1) * (y2 - y1)) / float(sw * sh),
                        "fill_ratio": max(a.get("fill_ratio", 0.0), c.get("fill_ratio", 0.0)),
                        "confidence": max(a.get("confidence", 0.0), c.get("confidence", 0.0)),
                    })
                    kept.pop(j)
                    merged_pass = True
                    break
            if merged_pass:
                break

    kept.sort(key=lambda b: (int(b["y"] // max(24, 0.035 * sh)), b["x"]))

    # ---- overrides --------------------------------------------------------
    auto_n = len(kept)
    override_boxes, override_applied = _apply_overrides(kept, override_entry, sw, sh)
    boxes: list[dict[str, Any]] = []
    for i, b in enumerate(override_boxes, 1):
        if b.get("manual"):
            boxes.append({"x": b["x"], "y": b["y"], "w": b["w"], "h": b["h"], "manual": True,
                          "confidence": 1.0, "fill_ratio": 1.0, "area_ratio": (b["w"] * b["h"]) / float(sw * sh)})
        else:
            boxes.append({"x": b["x"], "y": b["y"], "w": b["w"], "h": b["h"], "manual": False,
                          "confidence": float(b.get("confidence", 0.7)),
                          "fill_ratio": float(b.get("fill_ratio", 0.5)),
                          "area_ratio": float(b.get("area_ratio", 0.0))})
    boxes.sort(key=lambda b: (int(b["y"] // max(24, 0.035 * sh)), b["x"]))

    # ---- status decision --------------------------------------------------
    reasons: list[str] = []
    if len(boxes) == 0:
        status = "needs_review"
        reasons.append("no_foreground_piece_found")
        boxes = [{"x": 0, "y": 0, "w": sw, "h": sh, "manual": False, "confidence": 0.10,
                  "fill_ratio": 0.5, "area_ratio": 1.0, "needs_review": True}]
    elif len(boxes) == 1:
        b = boxes[0]
        bbox_area_ratio = (b["w"] * b["h"]) / float(sw * sh)
        if has_meaningful_alpha or (bbox_area_ratio >= SINGLE_MIN_AREA and b.get("fill_ratio", 0.0) >= 0.30):
            status = "single_verified"
            b["single_verified"] = True
        else:
            status = "needs_review"
            reasons.append("single_small_or_loose_box_requires_review")
            b["needs_review"] = True
    else:
        status = "split"
        low = [i for i, b in enumerate(boxes, 1) if (not b.get("manual")) and b["confidence"] < LOW_CONFIDENCE]
        if low:
            status = "needs_review"
            reasons.append(f"low_confidence_pieces:{low}")
            for i in low:
                boxes[i - 1]["needs_review"] = True
    if status == "single_verified" and len(boxes) == 1 and not has_meaningful_alpha and not boxes[0].get("manual"):
        # a full-page single showcase: the work is the whole content area
        # between the detected frame and the header/footer chrome bands.
        bx1 = frame["left"] if frame["left"] > 2 else int(round(0.04 * sw))
        bx2 = sw - (frame["right"] if frame["right"] > 2 else int(round(0.04 * sw)))
        by1 = int(round(0.085 * sh))
        by2 = int(round(FOOTER_BAND * sh))
        b0 = boxes[0]
        b0.update({"x": bx1, "y": by1, "w": max(1, bx2 - bx1), "h": max(1, by2 - by1),
                   "area_ratio": ((bx2 - bx1) * (by2 - by1)) / float(sw * sh)})
    if override_entry and override_entry.get("force_status") in STATUSES:
        status = override_entry["force_status"]
        if status == "needs_review" and not reasons:
            reasons.append("manual_override_needs_review")
        if status == "single_verified" and len(boxes) == 1:
            boxes[0]["single_verified"] = True
            boxes[0].pop("needs_review", None)

    # ---- save pieces ------------------------------------------------------
    pad_full = int(round(pad * max(sx, sy))) if pad else 0
    is_dark = float(small_rgb.mean()) < 96.0
    pieces: list[dict[str, Any]] = []
    tiles: list[dict[str, Any]] = []
    for idx, b in enumerate(boxes, 1):
        x1 = max(0, int(round(b["x"] * sx)) - pad_full)
        y1 = max(0, int(round(b["y"] * sy)) - pad_full)
        x2 = min(W, int(round((b["x"] + b["w"]) * sx)) + pad_full)
        y2 = min(H, int(round((b["y"] + b["h"]) * sy)) + pad_full)
        cw, ch = max(1, x2 - x1), max(1, y2 - y1)
        crop_pil = pil_img.crop((x1, y1, x2, y2))
        out_name = f"{stem}__piece_{idx:02d}.png"
        out_path = out_dir / out_name
        crop_pil.save(out_path, format="PNG")
        crop_rgb_full = np.array(crop_pil.convert("RGB"))
        palette = _dominant_palette(crop_rgb_full, k=5)
        del crop_rgb_full
        piece: dict[str, Any] = {
            "index": idx,
            "file": out_name,
            "path": str(out_path),
            "bbox": {"x": x1, "y": y1, "w": cw, "h": ch},
            "bbox_norm": [round(b["x"] / sw, 4), round(b["y"] / sh, 4),
                          round(b["w"] / sw, 4), round(b["h"] / sh, 4)],
            "bbox_work": [b["x"], b["y"], b["w"], b["h"]],
            "aspect": round(cw / max(1, ch), 3),
            "palette": palette,
            "confidence": round(float(b.get("confidence", 0.7)), 3),
            "state": ("single_verified" if b.get("single_verified") else
                      ("needs_review" if b.get("needs_review") else ("ok" if status == "split" else "ok"))),
            "source": "override" if b.get("manual") else "auto",
            "fill_ratio": round(float(b.get("fill_ratio", 0.0)), 3),
            "occlusion_auto": None,
            "shadow_suspected": False,
        }
        if cutout:
            ms = np.zeros((max(1, int(round(ch / sy))), max(1, int(round(cw / sx)))), dtype=np.uint8)
            pm = _filled_mask_of_box(fill, b["x"], b["y"], b["w"], b["h"])
            off_x = int(round((b["x"] * sx - x1) / sx))
            off_y = int(round((b["y"] * sy - y1) / sy))
            # paste with clipping
            dx1, dy1 = max(0, off_x), max(0, off_y)
            px1, py1 = max(0, -off_x), max(0, -off_y)
            pw = min(pm.shape[1] - px1, ms.shape[1] - dx1)
            ph = min(pm.shape[0] - py1, ms.shape[0] - dy1)
            if pw > 0 and ph > 0:
                ms[dy1:dy1 + ph, dx1:dx1 + pw] = pm[py1:py1 + ph, px1:px1 + pw]
            crop_rgb = np.array(pil_img.crop((x1, y1, x2, y2)).convert("RGB"))
            src_alpha_crop = None
            if has_meaningful_alpha:
                src_alpha_crop = np.array(pil_img.crop((x1, y1, x2, y2)).convert("RGBA").split()[3])
            alpha, ameta = _build_cutout_matte(crop_rgb, ms, src_alpha_crop, is_dark)
            rgba = np.dstack([crop_rgb, alpha])
            rgba_path = out_dir / f"{stem}__piece_{idx:02d}_rgba.png"
            Image.fromarray(rgba, "RGBA").save(rgba_path)
            on_black = out_dir / f"{stem}__piece_{idx:02d}_on_black.jpg"
            on_white = out_dir / f"{stem}__piece_{idx:02d}_on_white.jpg"
            _alpha_over((0, 0, 0), Image.fromarray(rgba, "RGBA")).save(on_black, quality=90)
            _alpha_over((255, 255, 255), Image.fromarray(rgba, "RGBA")).save(on_white, quality=90)
            try:
                dil = cv2.dilate((alpha > 20).astype(np.uint8), np.ones((9, 9), np.uint8))
                ring = (dil > 0) & (alpha <= 20)
                if ring.sum() > 40:
                    lum = crop_rgb.astype(np.float32).mean(axis=2)
                    if float(lum[ring].mean()) < float(lum[alpha > 128].mean()) - 12.0:
                        piece["shadow_suspected"] = True
            except Exception:
                pass
            piece["cutout"] = {
                "rgba": str(rgba_path),
                "on_black": str(on_black),
                "on_white": str(on_white),
                **ameta,
                "shadow_included": bool(piece["shadow_suspected"]),
                "occluded": None,
                "occlusion_note": "auto: not evaluated; record occlusion in ground truth / overrides",
            }
            tiles.append({"rgba": str(rgba_path), "label": f"p{idx:02d} {stem[:8]}"})
            del crop_rgb, rgba, alpha
        pieces.append(piece)

    # ---- overlay ----------------------------------------------------------
    overlay_path = out_dir / f"{stem}__overlay.jpg"
    _draw_overlay(small_rgb, boxes, overlay_path, status,
                  int(HEADER_BAND * sh), int(FOOTER_BAND * sh))
    if cutout and tiles:
        _save_cutout_bw_sheet(tiles, out_dir / f"{stem}__cutout_bw_sheet.jpg")

    board = {
        "source": str(img_path),
        "rel_path": rel_path or img_path.name,
        "file": img_path.name,
        "sha256": sha,
        "group": group,
        "source_size": [W, H],
        "source_mode": mode,
        "page_type_estimate": page_type_hint or ("single_showcase" if status == "single_verified" else
                                                  ("multi_piece_board" if status == "split" else "unknown")),
        "status": status,
        "page_state": status,
        "review_required": status == "needs_review",
        "reasons": reasons,
        "confidence": round(float(np.mean([p["confidence"] for p in pieces])) if pieces else 0.0, 3),
        "piece_count": len(pieces),
        "pieces": pieces,
        "auto_piece_count": auto_n,
        "overrides_applied": override_applied,
        "overrides_used": bool(override_applied) or bool(override_entry and override_entry.get("manual_boxes")),
        "chrome": {
            "frame_px_small": frame,
            "header_band_ratio": HEADER_BAND,
            "footer_band_ratio": FOOTER_BAND,
            "excluded_components": chrome_excluded,
            "rejected_small": rejected_small,
            "rejected_decor": rejected_decor,
            "rejected_lowfill": rejected_lowfill,
        },
        "thresholds": {"t_grad": round(float(seg.get("t_grad", 0.0)), 2),
                       "t_diff": round(float(seg.get("t_diff", 0.0)), 2)},
        "overlay": str(overlay_path),
        "cutout_sheet": str(out_dir / f"{stem}__cutout_bw_sheet.jpg") if (cutout and tiles) else None,
    }
    return board


# --------------------------------------------------------------------------- #
# Evaluation against ground truth
# --------------------------------------------------------------------------- #

INTEREST_GROUPS_ORDER = ["案例一", "案例二", "案例三", "案例四", "风格化标题设计"]


def evaluate_against_ground_truth(boards: list[dict[str, Any]], gt: dict[str, Any],
                                  iou_threshold: float = 0.75) -> dict[str, Any]:
    """One-to-one greedy matching at IoU >= threshold, per-group numerators/denominators."""
    images_gt = gt.get("images", {})
    # tolerant lookup: exact filename, relative path, or 8-char stem prefix
    prefix_map: dict[str, str] = {}
    for key in images_gt:
        stem_key = Path(key).stem
        prefix_map[stem_key[:8].lower()] = key
        prefix_map[stem_key.lower()] = key
    per_board: list[dict[str, Any]] = []
    groups: dict[str, dict[str, Any]] = {}

    def blank_group() -> dict[str, Any]:
        return {
            "boards": 0, "gt_targets": 0, "gt_items_total": 0, "auto_boxes": 0,
            "tp": 0, "fp": 0, "fn": 0,
            "boards_single_expected": 0, "boards_single_verified_correct": 0,
            "single_false_split": 0, "single_misses": 0,
            "rejected_boards": 0, "rejected_pieces": 0, "fn_in_rejected_boards": 0,
            "manual_corrected_boards": 0,
            "precision": None, "recall": None, "iou75_match_rate": None,
        }

    for b in boards:
        name = b["file"]
        g = images_gt.get(name) or images_gt.get(b.get("rel_path", "")) or {}
        if not g:
            stem_l = Path(name).stem.lower()
            key = prefix_map.get(stem_l) or prefix_map.get(stem_l[:8])
            if key:
                g = images_gt[key] or {}
        group = g.get("group") or b.get("group") or "ungrouped"
        st = groups.setdefault(group, blank_group())
        st["boards"] += 1
        gt_targets = g.get("targets", [])
        gt_boxes = [list(map(float, t["bbox"])) for t in gt_targets]
        auto_boxes = [list(map(float, p["bbox_norm"])) for p in b["pieces"]]
        st["gt_targets"] += len(gt_boxes)
        st["gt_items_total"] += int(g.get("design_item_count", len(gt_boxes)))
        st["auto_boxes"] += len(auto_boxes)
        if b["status"] == "needs_review":
            st["rejected_boards"] += 1
        st["rejected_pieces"] += sum(1 for p in b["pieces"] if p["state"] == "needs_review")
        if b.get("overrides_used"):
            st["manual_corrected_boards"] += 1
        page_type = g.get("page_type", "")
        single_expected = page_type == "single_showcase" or len(gt_boxes) == 1
        if single_expected:
            st["boards_single_expected"] += 1
            if b["status"] == "single_verified":
                st["boards_single_verified_correct"] += 1
            elif b["status"] == "needs_review":
                st["single_misses"] += 1
            if len(auto_boxes) > 1:
                st["single_false_split"] += 1

        pairs = []
        for i, ab in enumerate(auto_boxes):
            for j, gb in enumerate(gt_boxes):
                iou = box_iou(ab, gb)
                if iou >= iou_threshold:
                    pairs.append((iou, i, j))
        pairs.sort(reverse=True)
        used_a, used_g, matches = set(), set(), []
        for iou, i, j in pairs:
            if i in used_a or j in used_g:
                continue
            used_a.add(i)
            used_g.add(j)
            matches.append({"auto_index": i + 1, "gt_id": gt_targets[j].get("id", f"t{j + 1}"),
                            "gt_label": gt_targets[j].get("label", ""), "iou": round(iou, 4)})
        tp = len(matches)
        fp = len(auto_boxes) - tp
        fn = len(gt_boxes) - tp
        st["tp"] += tp
        st["fp"] += fp
        st["fn"] += fn
        if b["status"] == "needs_review":
            st["fn_in_rejected_boards"] += fn

        for m in matches:
            j = next(k for k, t in enumerate(gt_targets) if t.get("id", f"t{k + 1}") == m["gt_id"])
            p = b["pieces"][m["auto_index"] - 1]
            t = gt_targets[j]
            p["gt"] = {
                "id": m["gt_id"], "label": t.get("label", ""),
                "overlap_group": bool(t.get("overlap_group", False)),
                "occlusion": t.get("occlusion", "none"),
                "shadow": bool(t.get("shadow", False)),
                "notes": t.get("notes", ""),
                "iou": m["iou"],
            }
            if p.get("cutout"):
                p["cutout"]["occluded"] = t.get("occlusion", "none") != "none"
                p["cutout"]["occlusion_note"] = (t.get("notes", "")
                                                 or "visible pixels only; occluded parts not reconstructed")
                p["cutout"]["shadow_included"] = bool(t.get("shadow", False) or p.get("shadow_suspected"))
        per_board.append({
            "file": name, "group": group, "page_type": page_type,
            "status": b["status"], "gt_targets": len(gt_boxes), "auto_boxes": len(auto_boxes),
            "tp": tp, "fp": fp, "fn": fn, "matches": matches,
            "missed": [gt_targets[j].get("id", f"t{j + 1}") for j in range(len(gt_boxes)) if j not in used_g],
            "false_positives": [i + 1 for i in range(len(auto_boxes)) if i not in used_a],
        })

    def finalize(st: dict[str, Any]) -> None:
        st["precision"] = _ratio(st["tp"], st["tp"] + st["fp"])
        st["recall"] = _ratio(st["tp"], st["tp"] + st["fn"])
        st["iou75_match_rate"] = _ratio(st["tp"], st["gt_targets"])
        st["precision_frac"] = f"{st['tp']}/{st['tp'] + st['fp']}"
        st["recall_frac"] = f"{st['tp']}/{st['tp'] + st['fn']}"
        st["iou75_match_rate_frac"] = f"{st['tp']}/{st['gt_targets']}"

    for st in groups.values():
        finalize(st)
    total = blank_group()
    for st in groups.values():
        for k, v in st.items():
            if isinstance(v, int):
                total[k] += v
    finalize(total)
    ordered = {k: groups[k] for k in INTEREST_GROUPS_ORDER if k in groups}
    for k, v in groups.items():
        if k not in ordered:
            ordered[k] = v
    return {
        "iou_threshold": iou_threshold,
        "groups": ordered,
        "total": total,
        "per_board": per_board,
        "definition": {
            "tp": "one-to-one greedy match, auto bbox vs ground-truth target bbox, IoU >= threshold",
            "fp": "auto boxes without a matched ground-truth target",
            "fn": "ground-truth targets without a matched auto box (includes misses inside rejected boards)",
            "precision": "tp / (tp + fp)",
            "recall": "tp / (tp + fn)",
            "iou75_match_rate": "tp / gt_targets",
            "single_false_split": "single_showcase boards whose auto output has more than one box",
            "rejected_boards": "boards with status needs_review (rejection); their missed targets are still counted as FN",
            "overlap_note": "ground-truth targets are visually separable units; overlapping stack groups are one target covering the union box",
        },
    }


def _ratio(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _load_json(path: Path | None) -> Any:
    if not path or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _find_ground_truth(out_root: Path, explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit)
        return p if p.exists() else None
    for cand in (out_root.parent / "reference_ground_truth.json", out_root / "reference_ground_truth.json"):
        if cand.exists():
            return cand
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Artboard 多作品展示拼板智能切图工具（V2.3.1 / V1）")
    ap.add_argument("--input", required=True, help="单张图片路径或包含多张展示图的目录")
    ap.add_argument("--out", required=True, help="切图输出根目录")
    ap.add_argument("--min-area-ratio", type=float, default=MIN_AREA_RATIO, help="单件最小面积占比（默认 0.003）")
    ap.add_argument("--pad", type=int, default=8, help="外扩留白像素（默认 8）")
    ap.add_argument("--cutout", action="store_true", help="输出 RGBA 透明抠图与黑白底对照拼图")
    ap.add_argument("--overrides", default="", help="人工覆盖 JSON（按源图 SHA-256 键）")
    ap.add_argument("--ground-truth", default="", help="真值 JSON；缺省自动寻找 output 上级 reference_ground_truth.json")
    ap.add_argument("--max-side", type=int, default=MAX_WORK_SIDE, help="分割工作分辨率长边上限")
    args = ap.parse_args(argv)

    inp = Path(args.input).resolve()
    out_root = Path(args.out).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    overrides = _load_json(Path(args.overrides)) if args.overrides else None
    if overrides is None and (out_root / "overrides.json").exists():
        overrides = _load_json(out_root / "overrides.json")
    overrides_map = (overrides or {}).get("by_sha256", overrides or {})

    if inp.is_file():
        targets = [(inp, out_root, "", inp.name)]
    elif inp.is_dir():
        imgs = sorted([p for p in inp.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS])
        targets = []
        for img_p in imgs:
            rel_parent = img_p.parent.relative_to(inp)
            sub_out = out_root / rel_parent if str(rel_parent) != "." else out_root
            group = img_p.parent.name if img_p.parent != inp else inp.name
            targets.append((img_p, sub_out, group, str(img_p.relative_to(inp))))
    else:
        print(json.dumps({"ok": False, "error": f"INPUT_NOT_FOUND: {inp}"}, ensure_ascii=False))
        return 1

    results: list[dict[str, Any]] = []
    for img_p, sub_out, group, rel in targets:
        sha = _sha256_file(img_p)
        entry = overrides_map.get(sha) if isinstance(overrides_map, dict) else None
        res = split_board_image(
            img_p, sub_out, min_area_ratio=args.min_area_ratio, pad=args.pad,
            cutout=args.cutout, override_entry=entry, group=group, rel_path=rel,
            max_work_side=args.max_side,
        )
        results.append(res)

    status_counts = {s: sum(1 for r in results if r["status"] == s) for s in STATUSES}
    total_pieces = sum(r["piece_count"] for r in results)
    summary: dict[str, Any] = {
        "ok": True,
        "version": VERSION,
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "input": str(inp),
        "output": str(out_root),
        "boards_processed": len(results),
        "total_pieces": total_pieces,
        "status_counts": status_counts,
        "boards": results,
    }

    gt_path = _find_ground_truth(out_root, args.ground_truth or None)
    if gt_path:
        gt = _load_json(gt_path)
        if gt and gt.get("images"):
            summary["evaluation"] = evaluate_against_ground_truth(results, gt)
            summary["ground_truth"] = str(gt_path)

    manifest_path = out_root / "split_manifest.json"
    manifest_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    brief = {
        "ok": True,
        "version": VERSION,
        "boards_processed": len(results),
        "total_pieces": total_pieces,
        "status_counts": status_counts,
    }
    if "evaluation" in summary:
        tot = summary["evaluation"]["total"]
        brief["evaluation_total"] = {k: tot[k] for k in ("tp", "fp", "fn", "gt_targets", "precision_frac",
                                                         "recall_frac", "iou75_match_rate_frac")}
    brief["manifest"] = str(manifest_path)
    print(json.dumps(brief, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
