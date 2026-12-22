# -*- coding: utf-8 -*-
"""R11 anti-trace vector engine for Artboard (`--blend-mode artist`).

Pipeline (structure-gradient decomposition + shared-topology cubic Bezier):
  1. Edge-preserving denoise: pyrMeanShiftFiltering + CIELAB bilateral.
  2. Independent vector line-art separation (dark structural line -> top `line` slot)
     + cv2.inpaint base colour extension underneath the line.
  3. Edge-blocked seed segmentation (never global K-Means) -> zero-speckle absorb
     (area < max(42px^2, 0.18% fg)) -> SIGGRAPH-2023-style gradient-residual RAG merge.
  4. Shared-topology boundary planar graph (each shared edge fitted ONCE), junction &
     >52deg true-corner locks, Taubin lambda=0.48/mu=-0.50 smoothing, Philip Schneider
     least-squares cubic Bezier fitting (C curves, tolerance ~1.6px).
  5. Zero-blur shading: outer silhouette clipPath + 10-stop 2D linear/radial gradients fitted
     on the unquantized source + residual highlight/shadow sub-faces with pure-vector
     alpha-fade gradients (stop-opacity 0.72 -> 0.0), all slot/tone tagged for recolor_svg.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

ARTIST_VERSION = "r11-antitrace-structure-gradient-shared-topology"
ARTIST_REVISION = "r12-hybrid-facet-line"
# ---- R12: dual-threshold hysteresis line extraction + smooth vector line rebuild
LINE_HYST_L_HI = 40.0
LINE_HYST_D_HI = 6.0
LINE_HYST_L_LO = 78.0
LINE_HYST_D_LO = 3.5
LINE_MIN_AREA_PX = 30
LINE_MIN_HI_SUPPORT = 4
LINE_CLOSE_ITERS = 1
LINE_SMOOTH_SIGMA = 0.85
LINE_TAUBIN_ROUNDS = 4
LINE_BEZIER_TOLERANCE = 0.55
LINE_UPSCALE = 2
LINE_STEP = 0.75
LINE_CORNER_DEG = 52.0
LINE_COLOR_GROUPS = 4
LINE_INK_DARKEN = 0.80
# ---- R12: hard-facet (gem/metal crease) preservation
FACET_DE_THR = 16.0
FACET_LINE_RMS_REL = 0.045
FACET_MIN_BOUNDARY_PX = 10
HARD_FACET_GRAD_RATIO = 0.95
HARD_FACET_CORNER_DEG = 35.0
HARD_FACET_BEZIER_TOLERANCE = 0.9
HARD_FACET_LINE_TOL = 0.55
HARD_FACET_MIN_LINE_LEN = 2.0
FACET_BUDGET_BASE = 55
FACET_BUDGET_MIN = 45
FACET_BUDGET_MAX = 75
RIM_MAX_COLORS = 2
TAUBIN_ROUNDS = 5
TAUBIN_LAMBDA = 0.48
TAUBIN_MU = -0.50
BEZIER_TOLERANCE = 1.6
SILHOUETTE_BEZIER_TOLERANCE = 0.45
SILHOUETTE_INWARD_PX = 0.12
CORNER_TURN_DEG = 52.0
SPECKLE_MIN_PX = 42.0
SPECKLE_MIN_RATIO = 0.0018
FACET_STOP_COUNT = 10
ALPHA_SUBFACE_OPACITIES = (0.72, 0.60, 0.45, 0.29, 0.14, 0.0)
ALPHA_SUBFACE_OFFSETS = (0.0, 14.0, 30.0, 50.0, 74.0, 100.0)
ALPHA_STOPS_TOKEN = "0.72-0.60-0.45-0.29-0.14-0"
SLOT_ORDER = ("primary", "secondary", "accent", "shadow", "highlight", "line")


def _fmt(v: float) -> str:
    s = f"{float(v):.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# ---------------------------------------------------------------------------
# 1. R12 dual-threshold hysteresis line extraction (fragment-free)
# ---------------------------------------------------------------------------
def _legacy_line_mask(fg: np.ndarray, L: np.ndarray, L_bg: np.ndarray) -> np.ndarray:
    """R11 single-threshold line rule kept ONLY as a fragmentation benchmark."""
    import cv2
    delta_l = L_bg - L
    cand = fg & (delta_l >= 7.0) & ((L <= 46.0) | ((L <= 64.0) & (delta_l >= 12.0)))
    n0, lab0, st0, _ = cv2.connectedComponentsWithStats(cand.astype(np.uint8), 8)
    keep = np.zeros(n0, dtype=bool)
    if n0 > 1:
        keep[1:] = st0[1:, cv2.CC_STAT_AREA] >= 24
    return keep[lab0] & fg


def _detect_line_mask(fg: np.ndarray, L: np.ndarray, L_bg: np.ndarray) -> Dict[str, Any]:
    """R12 hysteresis linking: high-threshold seeds grow along the low-threshold dark valley,
    micro-close bridges 1-3px breaks, then tiny isolated blobs are dropped."""
    import cv2
    dl = L_bg - L
    cand_hi = fg & (dl >= LINE_HYST_D_HI) & (L <= LINE_HYST_L_HI)
    cand_lo = fg & (dl >= LINE_HYST_D_LO) & (L <= LINE_HYST_L_LO)
    n, lab0, st, _ = cv2.connectedComponentsWithStats(cand_lo.astype(np.uint8), 8)
    keep = np.zeros(n, dtype=bool)
    hi_px = 0
    if n > 1:
        hi_cnt = np.bincount(lab0[cand_hi].ravel(), minlength=n)
        keep[1:] = (st[1:, cv2.CC_STAT_AREA] >= LINE_MIN_AREA_PX) & (hi_cnt[1:] >= LINE_MIN_HI_SUPPORT)
        hi_px = int((keep[lab0] & fg).sum())
    hyst = (keep[lab0] & fg).astype(np.uint8) if n > 1 else np.zeros(fg.shape, dtype=np.uint8)
    kh = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    closed = cv2.morphologyEx(hyst, cv2.MORPH_CLOSE, kh, iterations=LINE_CLOSE_ITERS)
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(closed, 8)
    keep2 = np.zeros(n2, dtype=bool)
    if n2 > 1:
        keep2[1:] = st2[1:, cv2.CC_STAT_AREA] >= LINE_MIN_AREA_PX
    line = ((keep2[lab2] > 0) & fg) if n2 > 1 else np.zeros(fg.shape, dtype=bool)
    legacy = _legacy_line_mask(fg, L, L_bg)
    nl, _labl, _stl, _ = cv2.connectedComponentsWithStats(legacy.astype(np.uint8), 8)
    return {
        "line": line,
        "stats": {
            "cand_hi_px": int(cand_hi.sum()), "cand_lo_px": int(cand_lo.sum()),
            "hyst_px": int(hi_px), "bridged_px": int(line.sum()),
            "line_components": int(n2 - 1), "hyst_components": int(keep[1:].sum()),
            "line_fragments_r11": int(nl - 1),
            "line_px_r11": int(legacy.sum()),
            "bridge_gain_px": int(line.sum()) - int(legacy.sum()),
        },
    }


# ---------------------------------------------------------------------------
# 1-2. Edge-preserving smooth, line separation, inpaint under line
# ---------------------------------------------------------------------------
def _prepare(cleaned: Any) -> Dict[str, Any]:
    """Smooth denoise + structural line separation + inpaint base under line."""
    import cv2
    import acg_color
    import svg_vectorize as sv

    arr = np.asarray(cleaned, dtype=np.uint8)
    h, w = arr.shape[:2]
    fg = arr[..., 3] >= 128
    fg_area = int(fg.sum())
    if fg_area == 0:
        raise ValueError("EMPTY_FOREGROUND: artist mode needs foreground pixels")
    rgb = arr[..., :3].copy()
    rgb_filled = sv._propagate_nearest_rgb(rgb, fg, np.ones_like(fg, dtype=bool), steps=16)
    # --- structural line-art detection on original Lab luminance (dark + darker than local bg)
    lab = acg_color._lab_array(rgb.astype(np.float64)).astype(np.float32)
    L = lab[..., 0]
    L8 = np.clip(L * 2.55, 0, 255).astype(np.uint8)
    L_bg = cv2.medianBlur(L8, 9).astype(np.float32) / 2.55
    lp = _detect_line_mask(fg, L, L_bg)
    line = lp["line"]
    line_stats = lp["stats"]
    inp_mask = (cv2.dilate(line.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & fg
    if inp_mask.any():
        inp_rgb = cv2.inpaint(rgb_filled, inp_mask.astype(np.uint8) * 255, 4, cv2.INPAINT_TELEA)
    else:
        inp_rgb = rgb_filled.copy()
    # --- edge-preserving smoothing (mean-shift + CIELAB bilateral)
    ms = cv2.pyrMeanShiftFiltering(inp_rgb, 4, 18, maxLevel=1)
    lab8 = cv2.cvtColor(ms, cv2.COLOR_RGB2LAB)
    bil = cv2.bilateralFilter(lab8, 7, 16, 7)
    smooth = cv2.cvtColor(bil, cv2.COLOR_LAB2RGB)
    slab = acg_color._lab_array(smooth.astype(np.float64)).astype(np.float32)
    gs = []
    for c in range(3):
        gx = cv2.Sobel(slab[..., c], cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(slab[..., c], cv2.CV_32F, 0, 1, ksize=3)
        gs.append(gx * gx + gy * gy)
    g = np.sqrt(gs[0] + 0.65 * gs[1] + 0.65 * gs[2])
    line_px = int(line.sum())
    line_rgb = rgb[line].astype(np.float64).mean(axis=0) if line_px > 0 else np.array([40.0, 30.0, 40.0])
    line_hex = sv._rgb_hex(int(round(line_rgb[0])), int(round(line_rgb[1])), int(round(line_rgb[2])))
    dt_fg = cv2.distanceTransform(fg.astype(np.uint8), cv2.DIST_L2, 5)
    edge_weight = 1.0 + 2.5 * np.clip((3.2 - dt_fg) / 3.2, 0.0, 1.0)
    return {
        "h": h, "w": w, "fg": fg, "fg_area": fg_area, "fg_area_f": float(fg_area),
        "rgb": rgb, "rgb_filled": rgb_filled, "inp_rgb": inp_rgb,
        "smooth": smooth, "line": line, "line_px": line_px, "line_hex": line_hex,
        "g": g, "line_fraction": float(line_px) / max(fg_area, 1),
        "line_stats": line_stats,
        "edge_weight": edge_weight.astype(np.float32),
    }


# ---------------------------------------------------------------------------
# 3. Edge-blocked segmentation + zero-speckle absorb + gradient RAG merge
# ---------------------------------------------------------------------------
def _shift_into_unknown(limg: np.ndarray, unk: np.ndarray, iters: int = 24) -> np.ndarray:
    h, w = limg.shape
    for _ in range(int(iters)):
        if not unk.any():
            break
        progressed = False
        for dy, dx in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            sh = np.zeros_like(limg)
            ys = slice(max(dy, 0), h + min(dy, 0))
            xs = slice(max(dx, 0), w + min(dx, 0))
            ys2 = slice(max(-dy, 0), h + min(-dy, 0))
            xs2 = slice(max(-dx, 0), w + min(-dx, 0))
            sh[ys, xs] = limg[ys2, xs2]
            upd = unk & (sh > 0)
            if upd.any():
                limg[upd] = sh[upd]
                unk[upd] = False
                progressed = True
        if not progressed:
            break
    return limg


def _nearest_fill_labels(limg: np.ndarray, valid_mask: np.ndarray, target_mask: np.ndarray) -> np.ndarray:
    """Assign target pixels the label of the nearest valid pixel (distanceTransformWithLabels)."""
    import cv2
    if not target_mask.any() or not valid_mask.any():
        return limg
    src = np.ones(limg.shape, dtype=np.uint8)
    src[valid_mask] = 0
    _dist, lbl = cv2.distanceTransformWithLabels(src, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    lut = np.zeros(int(lbl.max()) + 1, dtype=limg.dtype)
    lut[lbl[valid_mask]] = limg[valid_mask]
    out = limg.copy()
    out[target_mask] = lut[lbl[target_mask]]
    return out


def _compact_labels(limg: np.ndarray, mask: Optional[np.ndarray] = None) -> Tuple[np.ndarray, int]:
    sel = limg if mask is None else limg[mask]
    ids = np.unique(sel)
    ids = ids[ids > 0]
    mp = np.zeros(int(limg.max()) + 1, dtype=np.int32)
    mp[ids] = np.arange(1, len(ids) + 1, dtype=np.int32)
    return mp[limg], int(len(ids))


def _adjacency_counts(limg: np.ndarray, g: Optional[np.ndarray] = None) -> Dict[Tuple[int, int], Tuple[int, float]]:
    """4-neighbour label adjacency -> {(lo,hi): (shared_perimeter_px, sum_g_both_sides)}."""
    M = int(limg.max()) + 1
    out: Dict[Tuple[int, int], Tuple[int, float]] = {}
    for axis in (1, 0):
        if axis == 1:
            a, b = limg[:, :-1], limg[:, 1:]
            ga, gb = (g[:, :-1], g[:, 1:]) if g is not None else (None, None)
        else:
            a, b = limg[:-1, :], limg[1:, :]
            ga, gb = (g[:-1, :], g[1:, :]) if g is not None else (None, None)
        sel = a != b
        if not sel.any():
            continue
        av = a[sel].astype(np.int64)
        bv = b[sel].astype(np.int64)
        lo = np.minimum(av, bv)
        hi = np.maximum(av, bv)
        code = lo * M + hi
        uniq, inv, cnt = np.unique(code, return_inverse=True, return_counts=True)
        wsum = None
        if g is not None:
            wv = (ga[sel].astype(np.float64) + gb[sel].astype(np.float64))
            wsum = np.bincount(inv, weights=wv, minlength=len(uniq))
        for k, (c, u) in enumerate(zip(cnt.tolist(), uniq.tolist())):
            pair = divmod(int(u), M)
            ws = float(wsum[k]) if wsum is not None else 0.0
            prev = out.get(pair)
            if prev is None:
                out[pair] = (int(c), ws)
            else:
                out[pair] = (prev[0] + int(c), prev[1] + ws)
    return out


def _absorb_specks(limg: np.ndarray, fg: np.ndarray, min_a: float,
                   max_rounds: int = 48) -> Tuple[np.ndarray, int]:
    """Force-merge every facet below `min_a` into the neighbour sharing the longest perimeter.

    Loops until zero speckle blocks remain; disconnected foreground islands (no active
    neighbour) are attached to the nearest active region instead of being dropped.
    """
    limg = limg.astype(np.int32).copy()
    rounds = 0
    while rounds < max_rounds:
        rounds += 1
        max_id = int(limg.max())
        if max_id <= 1:
            break
        sizes = np.bincount(limg[fg].ravel(), minlength=max_id + 1).astype(np.float64)
        sizes[0] = 0.0
        small = [i for i in range(1, max_id + 1) if 0 < sizes[i] < min_a]
        if not small:
            break
        pairs = _adjacency_counts(limg)
        adj: Dict[int, Dict[int, int]] = defaultdict(dict)
        for (a, b), (cnt, _ws) in pairs.items():
            if a == 0 or b == 0 or a == b:
                continue
            if sizes[a] > 0 and sizes[b] > 0:
                adj[a][b] = cnt
                adj[b][a] = cnt
        rep = np.arange(max_id + 1, dtype=np.int32)
        active = sizes > 0
        merged_any = False
        for sid in sorted(small, key=lambda s: (sizes[s], s)):
            if not active[sid]:
                continue
            neigh = adj.get(sid) or {}
            cand = [(cnt, sizes[nb], nb) for nb, cnt in neigh.items()
                    if nb != sid and active[nb] and rep[nb] == nb]
            if not cand:
                continue
            big = [c for c in cand if c[1] >= min_a]
            pool = big if big else cand
            _cnt, _sz, tgt = max(pool, key=lambda c: (c[0], c[1], -c[2]))
            rep[sid] = tgt
            sizes[tgt] += sizes[sid]
            sizes[sid] = 0.0
            active[sid] = False
            merged_any = True
            for nb, cnt in list((adj.get(sid) or {}).items()):
                if nb == sid:
                    continue
                if active[nb] and rep[nb] == nb:
                    adj[nb].pop(sid, None)
                    adj[nb][tgt] = adj[nb].get(tgt, 0) + cnt
                    adj[tgt][nb] = adj[tgt].get(nb, 0) + cnt
            adj.pop(sid, None)
        if merged_any:
            limg = rep[limg]
            continue
        # No adjacency merge possible -> isolated fg islands: attach to nearest active region.
        valid = np.zeros_like(fg)
        active_px = fg & (sizes[limg] >= min_a)
        valid[active_px] = True
        target = fg & (sizes[limg] < min_a) & (limg > 0)
        if valid.any() and target.any():
            limg = _nearest_fill_labels(limg, valid, target)
            continue
        break
    return limg, rounds


def _segment_one(env: Dict[str, Any], pct: float, min_a: float) -> Tuple[np.ndarray, Dict[str, Any]]:
    """One edge-blocked watershed-style segmentation pass at gradient percentile `pct`."""
    import cv2
    fg = env["fg"]
    line = env["line"]
    g = env["g"]
    thr = float(np.percentile(g[fg], pct))
    wall = ((g >= thr) | line) & fg
    ncomp, comp = cv2.connectedComponents((fg & ~wall).astype(np.uint8), connectivity=4)
    limg = np.where(fg & ~wall, comp, 0).astype(np.int32)
    seed_count = int(ncomp - 1)
    unk = fg & (limg == 0)
    limg = _shift_into_unknown(limg, unk, 24)
    left = fg & (limg == 0)
    if left.any():
        valid = fg & (limg > 0)
        if valid.any():
            limg = _nearest_fill_labels(limg, valid, left)
        else:
            limg[left] = 1
    limg, _ = _compact_labels(limg, fg)
    limg, absorb_rounds = _absorb_specks(limg, fg, min_a)
    limg, K = _compact_labels(limg, fg)
    sizes = np.bincount(limg[fg].ravel(), minlength=K + 1)[1:]
    info = {
        "pct": float(pct), "thr": thr, "seed_count": seed_count, "K": int(K),
        "absorb_rounds": int(absorb_rounds),
        "min_area": float(sizes.min()) if len(sizes) else 0.0,
        "max_area": float(sizes.max()) if len(sizes) else 0.0,
        "speckle_count": int((sizes < min_a).sum()),
    }
    return limg, info


def _segment_edge_blocked(env: Dict[str, Any], target_markers: int = 280) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Edge-blocked watershed oversegmentation (proto3 wall idea, marker-controlled watershed).

    Markers sit on the flattest pixel of each grid cell (never on structural line / strong
    gradient ridges); cv2.watershed floods on the edge-preserving-smoothed colour field so
    watershed lines follow real gradient ridges even when those ridges are not closed loops.
    Oversegmentation (~120-160 patches) is then thinned to the artist range by residual RAG.
    """
    import cv2
    fg = env["fg"]
    g = env["g"]
    line = env["line"]
    h, w = int(env["h"]), int(env["w"])
    fg_area = int(env["fg_area"])
    min_a = max(SPECKLE_MIN_PX, SPECKLE_MIN_RATIO * float(fg_area))
    step = max(10, int(round(math.sqrt(float(fg_area) / float(max(1, target_markers))))))
    markers = np.zeros((h, w), dtype=np.int32)
    mid = 1
    for gy in range(0, h, step):
        y1 = min(h, gy + step)
        for gx in range(0, w, step):
            x1 = min(w, gx + step)
            cf = fg[gy:y1, gx:x1] & ~line[gy:y1, gx:x1]
            if not cf.any():
                cf = fg[gy:y1, gx:x1]
            if not cf.any():
                continue
            gg = np.where(cf, g[gy:y1, gx:x1], np.inf)
            iy, ix = np.unravel_index(int(np.argmin(gg)), gg.shape)
            markers[gy + int(iy), gx + int(ix)] = mid
            mid += 1
    if mid <= 2:
        limg, info = _segment_one(env, 82.0, min_a)
        info["rule"] = "edge-blocked-cc-fallback"
        info["min_area_rule"] = min_a
        return limg, info
    bgr = cv2.cvtColor(env["smooth"], cv2.COLOR_RGB2BGR)
    ws = cv2.watershed(bgr, markers)
    limg = np.where(fg, np.maximum(ws, 0), 0).astype(np.int32)
    valid = fg & (limg > 0)
    unknown = fg & (limg == 0)
    if unknown.any() and valid.any():
        limg = _nearest_fill_labels(limg, valid, unknown)
    elif unknown.any():
        limg[unknown] = 1
    limg, _ = _compact_labels(limg, fg)
    ws_k = int(limg.max())
    limg, absorb_rounds = _absorb_specks(limg, fg, min_a)
    limg, K = _compact_labels(limg, fg)
    sizes = np.bincount(limg[fg].ravel(), minlength=K + 1)[1:]
    info = {
        "rule": "edge-blocked-watershed", "markers": int(mid - 1), "seed_count": int(mid - 1),
        "watershed_K": ws_k, "K": int(K), "absorb_rounds": int(absorb_rounds),
        "min_area": float(sizes.min()) if len(sizes) else 0.0,
        "max_area": float(sizes.max()) if len(sizes) else 0.0,
        "speckle_count": int((sizes < min_a).sum()),
        "min_area_rule": min_a, "grid_step": int(step),
    }
    return limg, info


# ---- RAG merge driven by 2D gradient-plane residual on unquantized source --------
# Row layout (18 cols): [n, Sx, Sy, Sxx, Sxy, Syy, then per RGB-Lab channel: Sv, Sxv, Syv, Svv]
def _plane_stats_matrix(lab_img: np.ndarray, limg: np.ndarray, fg: np.ndarray) -> np.ndarray:
    K = int(limg.max())
    ids = limg[fg].astype(np.int64)
    ys, xs = np.nonzero(fg)
    x = xs.astype(np.float64)
    y = ys.astype(np.float64)
    cols = [np.ones_like(x), x, y, x * x, x * y, y * y]
    for c in range(3):
        v = lab_img[ys, xs, c].astype(np.float64)
        cols += [v, x * v, y * v, v * v]
    out = np.zeros((K + 1, 18), dtype=np.float64)
    for j, col in enumerate(cols):
        out[:, j] = np.bincount(ids, weights=col, minlength=K + 1)
    return out


def _row_plane_sse(row: np.ndarray) -> float:
    n = float(row[0])
    if n < 3.0:
        return float(max(0.0, row[[9, 13, 17]].sum()))
    A = np.array([[row[0], row[1], row[2]],
                  [row[1], row[3], row[4]],
                  [row[2], row[4], row[5]]], dtype=np.float64)
    A = A + np.eye(3) * (1e-6 * max(1.0, float(row[0])))
    sse = 0.0
    for c in range(3):
        b0 = 6 + 4 * c
        b = np.array([row[b0], row[b0 + 1], row[b0 + 2]], dtype=np.float64)
        try:
            beta = np.linalg.solve(A, b)
            s = float(row[b0 + 3] - beta @ b)
            if not np.isfinite(s) or s < -1e-5:
                s = float(row[b0 + 3] - (row[b0] ** 2) / max(n, 1.0))
        except Exception:
            s = float(row[b0 + 3] - (row[b0] ** 2) / max(n, 1.0))
        sse += max(0.0, s)
    return sse


def _pair_boundary_stats(limg: np.ndarray, g: np.ndarray, lab_img: np.ndarray) -> Dict[Tuple[int, int], Dict[str, float]]:
    """Per-pair shared-boundary stats: crossings, gradient sum, cross-boundary Lab dE and
    polygon straightness (PCA line-fit RMS relative to extent)."""
    M = int(limg.max()) + 1
    acc: Dict[Tuple[int, int], Dict[str, Any]] = {}
    for axis in (1, 0):
        if axis == 1:
            a, b = limg[:, :-1], limg[:, 1:]
            ga, gb = g[:, :-1], g[:, 1:]
            la, lb = lab_img[:, :-1], lab_img[:, 1:]
            ys, xs = np.nonzero(a != b)
            pts = np.column_stack([xs + 1.0, ys + 0.5])
        else:
            a, b = limg[:-1, :], limg[1:, :]
            ga, gb = g[:-1, :], g[1:, :]
            la, lb = lab_img[:-1, :], lab_img[1:, :]
            ys, xs = np.nonzero(a != b)
            pts = np.column_stack([xs + 0.5, ys + 1.0])
        if len(ys) == 0:
            continue
        av = a[ys, xs].astype(np.int64)
        bv = b[ys, xs].astype(np.int64)
        lo = np.minimum(av, bv)
        hi = np.maximum(av, bv)
        code = lo * M + hi
        gv = ga[ys, xs].astype(np.float64) + gb[ys, xs].astype(np.float64)
        dev = np.sqrt(((la[ys, xs].astype(np.float64) - lb[ys, xs].astype(np.float64)) ** 2).sum(axis=1))
        uniq, inv, cnt = np.unique(code, return_inverse=True, return_counts=True)
        gsum = np.bincount(inv, weights=gv, minlength=len(uniq))
        desum = np.bincount(inv, weights=dev, minlength=len(uniq))
        order = np.argsort(inv, kind="stable")
        inv_s = inv[order]
        pts_s = pts[order]
        bounds = np.searchsorted(inv_s, np.arange(len(uniq) + 1))
        for k, u in enumerate(uniq.tolist()):
            pair = divmod(int(u), M)
            rec = acc.get(pair)
            if rec is None:
                rec = acc[pair] = {"cnt": 0, "gsum": 0.0, "desum": 0.0, "pts": []}
            rec["cnt"] += int(cnt[k])
            rec["gsum"] += float(gsum[k])
            rec["desum"] += float(desum[k])
            rec["pts"].append(pts_s[int(bounds[k]):int(bounds[k + 1])])
    res: Dict[Tuple[int, int], Dict[str, float]] = {}
    for pair, rec in acc.items():
        cnt = int(rec["cnt"])
        rms_rel = 0.0
        if cnt >= 3:
            P = np.vstack(rec["pts"])
            C = P - P.mean(axis=0)
            evals, evecs = np.linalg.eigh((C.T @ C) / float(cnt))
            proj = C @ evecs[:, 1]
            perp = C @ evecs[:, 0]
            extent = float(proj.max() - proj.min())
            rms = float(np.sqrt((perp ** 2).mean()))
            rms_rel = rms / max(extent, 1.0)
        res[pair] = {
            "cnt": cnt, "gsum": float(rec["gsum"]), "desum": float(rec["desum"]),
            "de": float(rec["desum"]) / max(cnt, 1), "rms_rel": rms_rel,
        }
    return res


def _classify_hard_pairs(limg: np.ndarray, g: np.ndarray, lab_img: np.ndarray, edge_thr: float, *,
                         de_thr: float = FACET_DE_THR, rms_rel_thr: float = FACET_LINE_RMS_REL,
                         min_px: int = FACET_MIN_BOUNDARY_PX,
                         grad_ratio: float = HARD_FACET_GRAD_RATIO) -> Dict[Tuple[int, int], Dict[str, Any]]:
    """R12 hard facet barrier: a shared boundary gets hard_facet = True when its mean
    gradient exceeds the hard threshold, OR it carries a strong cross-boundary Lab jump
    (dE > de_thr) along a polygonal straight edge (PCA line-fit RMS / extent < rms_rel_thr)."""
    st = _pair_boundary_stats(limg, g, lab_img)
    out: Dict[Tuple[int, int], Dict[str, Any]] = {}
    for pair, rec in st.items():
        if pair[0] == 0:
            continue
        ratio = (rec["gsum"] / max(2.0 * float(rec["cnt"]), 1.0)) / max(edge_thr, 1e-6)
        is_grad = ratio > grad_ratio
        is_poly = (rec["de"] > de_thr and rec["rms_rel"] < rms_rel_thr
                   and rec["cnt"] >= int(min_px))
        out[pair] = {
            "cnt": int(rec["cnt"]), "ratio": round(ratio, 4), "de": round(rec["de"], 3),
            "rms_rel": round(rec["rms_rel"], 4), "hard": bool(is_grad or is_poly),
            "reason": ("grad" if is_grad else ("polygon-edge" if is_poly else "")),
        }
    return out


def _rag_merge(limg: np.ndarray, fg: np.ndarray, lab_img: np.ndarray, g: np.ndarray, *,
               soft_target: int = 34, min_target: int = 18, max_final: int = FACET_BUDGET_BASE,
               rmse_limit: float = 6.0, rmse_hard: float = 24.0,
               edge_limit: float = 1.0, edge_pct: float = 88.0,
               hard_facet: bool = True, facet_de_thr: float = FACET_DE_THR,
               facet_line_rms_rel: float = FACET_LINE_RMS_REL,
               facet_min_px: int = FACET_MIN_BOUNDARY_PX,
               hard_grad_ratio: float = HARD_FACET_GRAD_RATIO,
               budget_min: int = FACET_BUDGET_MIN, budget_max: int = FACET_BUDGET_MAX
               ) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Greedy RAG merge driven by the 2D gradient-plane residual on the unquantized source.

    R11: pairs whose shared boundary is a strong edge (mean boundary gradient > edge_limit*P88)
    are never merged. R12 adds the hard-facet barrier (gradient ridge OR high-dE straight
    polygonal crease), so gem/metal facets are never fused; the facet budget adapts 45-75
    from the number of hard-barrier-separated structural cells while soft props stay ~55.
    """
    import heapq
    K0 = int(limg.max())
    stats = _plane_stats_matrix(lab_img, limg, fg)
    edge_thr = float(np.percentile(g[fg], edge_pct)) if fg.any() else 1.0
    pst = _pair_boundary_stats(limg, g, lab_img)
    adj: Dict[int, Dict[int, List[float]]] = defaultdict(dict)
    hidden_poly = 0
    for (a, b), rec in pst.items():
        if a == 0 or b == 0 or a == b:
            continue
        cnt = float(rec["cnt"])
        ws = float(rec["gsum"])
        ratio = (ws / max(2.0 * cnt, 1.0)) / max(edge_thr, 1e-6)
        is_poly = (rec["de"] > facet_de_thr and rec["rms_rel"] < facet_line_rms_rel
                   and rec["cnt"] >= int(facet_min_px))
        is_hard = False
        if hard_facet:
            is_hard = (ratio > hard_grad_ratio) or is_poly
        if is_poly and ratio <= 1.3:
            # straight high-dE polygonal crease below the ultra-strong ridge level:
            # classic gem / metal facet interior edge that R11 merged away
            hidden_poly += 1
        ent = [cnt, ws, ratio, 1.0 if is_hard else 0.0]
        adj[a][b] = ent
        adj[b][a] = list(ent)
    # adaptive facet budget 45..75: base 55 for soft props, +gem/metal polygon facet quota
    hc_est = sum(1 for a in range(1, K0 + 1) for b, ent in adj.get(a, {}).items() if a < b and ent[3] > 0.5)
    if hard_facet:
        # a single stray polygon crease is not a gem: only multi-facet props earn quota
        extra = min(budget_max - max_final, int(round(1.15 * float(hidden_poly)))) if hidden_poly > 1 else 0
        eff_max = int(max(budget_min, min(budget_max, max_final + max(0, extra))))
    else:
        eff_max = int(max_final)
    active = np.zeros(K0 + 1, dtype=bool)
    active[1:] = True
    rep = np.arange(K0 + 1, dtype=np.int32)
    stamp = np.zeros(K0 + 1, dtype=np.int64)

    def root(x: int) -> int:
        while int(rep[x]) != x:
            x = int(rep[x])
        return x

    heap: List[Tuple[float, int, int, int, int, float]] = []

    def push_pair(ra: int, rb: int) -> None:
        if ra == rb or not active[ra] or not active[rb]:
            return
        edge = adj.get(ra, {}).get(rb)
        if edge is None or edge[2] > edge_limit or edge[3] > 0.5:
            return
        row = stats[ra] + stats[rb]
        sse_m = _row_plane_sse(row)
        rmse = math.sqrt(max(sse_m, 0.0) / max(float(row[0]), 1.0))
        ka, kb = (ra, rb) if ra < rb else (rb, ra)
        heapq.heappush(heap, (rmse, ka, kb, int(stamp[ka]), int(stamp[kb]), float(edge[2])))

    for a in range(1, K0 + 1):
        for b in adj.get(a, {}):
            if a < b:
                push_pair(a, b)
    merges = 0
    k_active = K0
    stopped = "none"
    last_rmse = 0.0
    while heap and k_active > min_target:
        rmse, ka, kb, sa, sb, ratio = heapq.heappop(heap)
        if not active[ka] or not active[kb] or root(ka) != ka or root(kb) != kb:
            continue
        if int(stamp[ka]) != sa or int(stamp[kb]) != sb:
            continue
        if k_active > eff_max:
            if rmse > rmse_hard:
                stopped = "rmse_hard_limit"
                break
        elif rmse > rmse_limit:
            stopped = "rmse_limit"
            break
        # merge kb into ka
        stats[ka] = stats[ka] + stats[kb]
        active[kb] = False
        rep[kb] = ka
        stamp[ka] += 1
        k_active -= 1
        merges += 1
        last_rmse = rmse
        for nb, val in list(adj.get(kb, {}).items()):
            nr = root(nb)
            if nr == ka or nr == kb or not active[nr]:
                continue
            prev = adj[ka].get(nr)
            if prev is None:
                adj[ka][nr] = list(val)
            else:
                nc = prev[0] + val[0]
                ng = prev[1] + val[1]
                adj[ka][nr] = [nc, ng, (ng / max(2.0 * nc, 1.0)) / max(edge_thr, 1e-6),
                               max(prev[3], val[3])]
            adj[nr][ka] = adj[ka][nr]
            adj[nr].pop(kb, None)
            push_pair(ka, nr)
        adj.pop(kb, None)
        adj[ka].pop(kb, None)
    mp = np.zeros(K0 + 1, dtype=np.int32)
    for i in range(1, K0 + 1):
        mp[i] = root(i)
    limg2 = mp[limg]
    limg2, K = _compact_labels(limg2, fg)
    info = {
        "initial_K": K0, "final_K": int(K), "merges": int(merges),
        "stopped": stopped, "soft_target": soft_target, "rmse_limit": rmse_limit,
        "rmse_hard": rmse_hard, "edge_limit": edge_limit, "edge_thr": round(edge_thr, 3),
        "last_merged_rmse": round(last_rmse, 3),
        "hard_facet": bool(hard_facet), "facet_de_thr": facet_de_thr,
        "facet_line_rms_rel": facet_line_rms_rel,
        "hard_grad_ratio": hard_grad_ratio,
        "hard_pairs_initial": int(hc_est), "hidden_poly_facets": int(hidden_poly),
        "budget_base": int(max_final), "budget_min": int(budget_min),
        "budget_max": int(budget_max), "budget_effective": int(eff_max),
    }
    return limg2, info


# ---------------------------------------------------------------------------
# 4. Shared-topology boundary planar graph + Taubin + Philip Schneider Bezier
# ---------------------------------------------------------------------------
def _build_boundary_edges(limg: np.ndarray) -> List[Tuple[int, int, int, int, int]]:
    """Boundary pixel-lattice unit edges: (eid, v0, v1, left_label, right_label).

    Canonical direction v0->v1 has `left_label` on its left and `right_label` on its
    right; every undirected unit edge is unique and shared by exactly two regions (0=bg).
    """
    h, w = limg.shape
    W1 = w + 1
    VOFF = (h + 1) * W1
    edges: List[Tuple[int, int, int, int, int]] = []
    top = limg[:-1, :]
    bot = limg[1:, :]
    ys, xs = np.nonzero(top != bot)
    for y0, x in zip(ys.tolist(), xs.tolist()):
        y = y0 + 1
        v0 = y * W1 + x
        edges.append((v0, v0, v0 + 1, int(top[y0, x]), int(bot[y0, x])))
    for x in np.nonzero(limg[0, :] > 0)[0].tolist():
        edges.append((x, x, x + 1, 0, int(limg[0, x])))
    for x in np.nonzero(limg[h - 1, :] > 0)[0].tolist():
        v0 = h * W1 + x
        edges.append((v0, v0, v0 + 1, int(limg[h - 1, x]), 0))
    left = limg[:, :-1]
    right = limg[:, 1:]
    ys, xs = np.nonzero(left != right)
    for y, x0 in zip(ys.tolist(), xs.tolist()):
        x = x0 + 1
        v0 = y * W1 + x
        edges.append((VOFF + v0, v0, v0 + W1, int(right[y, x0]), int(left[y, x0])))
    for y in np.nonzero(limg[:, 0] > 0)[0].tolist():
        v0 = y * W1
        edges.append((VOFF + v0, v0, v0 + W1, int(limg[y, 0]), 0))
    for y in np.nonzero(limg[:, w - 1] > 0)[0].tolist():
        v0 = y * W1 + w
        edges.append((VOFF + v0, v0, v0 + W1, 0, int(limg[y, w - 1])))
    return edges


def _trace_region_loops(edges: List[Tuple[int, int, int, int, int]], w: int):
    """Trace each region's directed boundary loops; also return planar-graph junctions."""
    W1 = w + 1
    outs: Dict[int, Dict[int, List[Tuple[int, int]]]] = defaultdict(lambda: defaultdict(list))
    deg: Dict[int, int] = defaultdict(int)
    for eid, v0, v1, la, lb in edges:
        deg[v0] += 1
        deg[v1] += 1
        if la > 0:
            outs[la][v0].append((v1, eid))
        if lb > 0:
            outs[lb][v1].append((v0, eid))
    junctions = {v for v, d in deg.items() if d != 2}
    loops_by_region: Dict[int, List[List[Tuple[int, int, int]]]] = {}
    for R in sorted(outs):
        out_r = outs[R]
        all_dirs = []
        for v, lst in out_r.items():
            for to_vid, eid in lst:
                all_dirs.append((eid, v, to_vid))
        all_dirs.sort()
        used = set()
        loops = []
        for eid0, v_start, v_next in all_dirs:
            if eid0 in used:
                continue
            loop = []
            v_from, v_to, eid = v_start, v_next, eid0
            guard = 0
            while guard < 8 * len(edges) + 16:
                guard += 1
                used.add(eid)
                loop.append((v_from, v_to, eid))
                if v_to == v_start:
                    break
                cands = [(to, e) for (to, e) in out_r.get(v_to, []) if e not in used]
                if not cands:
                    break
                if len(cands) == 1:
                    n_to, n_eid = cands[0]
                else:
                    vx, vy = v_to % W1, v_to // W1
                    dx_in = vx - (v_from % W1)
                    dy_in = vy - (v_from // W1)
                    best = None
                    for to, e in cands:
                        tx, ty = to % W1, to // W1
                        cross = dx_in * (ty - vy) - dy_in * (tx - vx)
                        dot = dx_in * (tx - vx) + dy_in * (ty - vy)
                        ang = math.atan2(cross, dot)
                        if best is None or ang < best[0]:
                            best = (ang, to, e)
                    n_to, n_eid = best[1], best[2]
                v_from, v_to, eid = v_to, n_to, n_eid
            loops.append(loop)
        loops_by_region[R] = loops
    return loops_by_region, junctions


def _decompose_chains(loops_by_region, junctions, edges, w: int):
    """Split region loops at planar junctions; dedupe shared chains (canonical orientation
    = smaller-label region on the left, so each shared boundary is fitted ONCE)."""
    W1 = w + 1
    edge_info = {eid: (v0, v1, la, lb) for eid, v0, v1, la, lb in edges}
    chains: Dict[Tuple[int, ...], Dict[str, Any]] = {}
    region_loops: Dict[int, List[List[Tuple[Tuple[int, ...], int]]]] = {}
    for R in sorted(loops_by_region):
        rloops = []
        for loop in loops_by_region[R]:
            loop_is_closed = bool(loop) and loop[-1][1] == loop[0][0]
            starts = [i for i, (fv, _tv, _e) in enumerate(loop) if fv in junctions]
            segs: List[Tuple[List[Tuple[int, int, int]], bool]] = []
            if not starts and loop_is_closed:
                segs.append((loop, True))
            elif starts:
                rot = loop[starts[0]:] + loop[:starts[0]]
                cur = [rot[0]]
                for item in rot[1:]:
                    if item[0] in junctions:
                        segs.append((cur, False))
                        cur = [item]
                    else:
                        cur.append(item)
                segs.append((cur, False))
            elif loop:
                segs.append((loop, loop_is_closed))
            rloop_chains = []
            for seg, closed in segs:
                if not seg:
                    continue
                eids = tuple(sorted(e for (_fv, _tv, e) in seg))
                eid0 = seg[0][2]
                v0, v1, la, lb = edge_info[eid0]
                if la == R:
                    other = lb
                elif lb == R:
                    other = la
                else:
                    continue
                lo, hi = (R, other) if R < other else (other, R)
                verts_trav = [fv for (fv, _tv, _e) in seg]
                if not closed:
                    verts_trav = verts_trav + [seg[-1][1]]
                if R == lo:
                    canon_edges = list(seg)
                    canon_verts = verts_trav
                    orient = 1
                else:
                    canon_edges = [(tv, fv, e) for (fv, tv, e) in reversed(seg)]
                    if closed:
                        canon_verts = [tv for (_fv, tv, _e) in reversed(seg)]
                    else:
                        canon_verts = list(reversed(verts_trav))
                    orient = -1
                if eids not in chains:
                    chains[eids] = {
                        "key": eids,
                        "pair": (lo, hi),
                        "closed": bool(closed),
                        "verts": np.array([[v % W1, v // W1] for v in canon_verts], dtype=np.float64),
                        "start_vid": int(canon_edges[0][0]),
                        "end_vid": int(canon_edges[-1][1]),
                        "fitted": None,
                    }
                rloop_chains.append((eids, orient))
            if rloop_chains:
                rloops.append(rloop_chains)
        region_loops[R] = rloops
    return chains, region_loops


def _resample_chain(verts: np.ndarray, closed: bool, step: float = 1.0) -> np.ndarray:
    """Uniform arc-length resample (keeps exact endpoints for open chains)."""
    v = np.asarray(verts, dtype=np.float64)
    if len(v) == 0:
        return v
    if closed:
        pts = np.vstack([v, v[:1]])
    else:
        pts = v
    if len(pts) < 2:
        return v.copy() if not closed else v.copy()
    seg = np.diff(pts, axis=0)
    seglen = np.hypot(seg[:, 0], seg[:, 1])
    keep = np.concatenate([[True], seglen > 1e-9])
    pts = pts[keep]
    if len(pts) < 2:
        return v.copy()
    seg = np.diff(pts, axis=0)
    seglen = np.hypot(seg[:, 0], seg[:, 1])
    cum = np.concatenate([[0.0], np.cumsum(seglen)])
    total = float(cum[-1])
    if total < 1e-6:
        return v.copy()
    if closed:
        n = max(6, int(round(total / step)))
        if n < 4 or total < 4.0 * step:
            return v.copy()
        s = np.linspace(0.0, total, n, endpoint=False)
        x = np.interp(s, cum, pts[:, 0])
        y = np.interp(s, cum, pts[:, 1])
        return np.column_stack([x, y])
    if total < 2.0 * step or len(pts) <= 2:
        return pts.copy()
    n = max(2, int(round(total / step)) + 1)
    s = np.linspace(0.0, total, n)
    x = np.interp(s, cum, pts[:, 0])
    y = np.interp(s, cum, pts[:, 1])
    out = np.column_stack([x, y])
    out[0] = pts[0]
    out[-1] = pts[-1]
    return out


def _detect_chain_corners(pts: np.ndarray, closed: bool,
                          angle_deg: float = CORNER_TURN_DEG, eps: float = 1.35) -> set:
    """Detect true sharp corners (turn > 52 deg) on the simplified chain polyline."""
    import cv2
    n = len(pts)
    corners: set = set()
    if n < 5:
        return corners
    approx = cv2.approxPolyDP(pts.reshape(-1, 1, 2).astype(np.float32), eps, bool(closed))
    approx = approx.reshape(-1, 2).astype(np.float64)
    m = len(approx)
    if closed and m < 3:
        return corners
    if (not closed) and m < 3:
        return corners
    cands: List[Tuple[float, int]] = []
    rng = range(m) if closed else range(1, m - 1)
    for i in rng:
        p_prev = approx[(i - 1) % m]
        p = approx[i]
        p_next = approx[(i + 1) % m]
        v1 = p - p_prev
        v2 = p_next - p
        n1 = float(np.hypot(v1[0], v1[1]))
        n2 = float(np.hypot(v2[0], v2[1]))
        if n1 < 1e-6 or n2 < 1e-6:
            continue
        cosv = float(np.clip((v1 @ v2) / (n1 * n2), -1.0, 1.0))
        turn = math.degrees(math.acos(cosv))
        if turn <= angle_deg:
            continue
        d2 = ((pts - p[None, :]) ** 2).sum(axis=1)
        idx = int(np.argmin(d2))
        if not closed and (idx <= 0 or idx >= n - 1):
            continue
        cands.append((turn, idx))
    cands.sort(key=lambda t: (-t[0], t[1]))
    for _turn, idx in cands:
        if closed:
            ok = all(min(abs(idx - c), n - abs(idx - c)) >= 3 for c in corners)
        else:
            ok = all(abs(idx - c) >= 3 and idx >= 2 and idx <= n - 3 for c in corners)
        if ok:
            corners.add(idx)
    return corners


def _taubin_smooth(pts: np.ndarray, closed: bool, locked: np.ndarray,
                   rounds: int = TAUBIN_ROUNDS, lam: float = TAUBIN_LAMBDA,
                   mu: float = TAUBIN_MU) -> np.ndarray:
    """Shrink-free Taubin smoothing (lambda=0.48 / mu=-0.50) with locked junctions/corners."""
    P = np.asarray(pts, dtype=np.float64).copy()
    n = len(P)
    if n < 4:
        return P
    free = ~locked
    if not free.any():
        return P
    for _ in range(int(rounds)):
        for factor in (lam, mu):
            if closed:
                avg = 0.5 * (np.roll(P, 1, axis=0) + np.roll(P, -1, axis=0))
            else:
                avg = 0.5 * (np.vstack([P[:1], P[:-1]]) + np.vstack([P[1:], P[-1:]]))
            upd = P + factor * (avg - P)
            P[free] = upd[free]
    return P


def _bezier_point(c: np.ndarray, t: float) -> np.ndarray:
    u = 1.0 - t
    return (u * u * u) * c[0] + (3.0 * u * u * t) * c[1] + (3.0 * u * t * t) * c[2] + (t * t * t) * c[3]


def _bezier_deriv(c: np.ndarray, t: float) -> np.ndarray:
    u = 1.0 - t
    return 3.0 * u * u * (c[1] - c[0]) + 6.0 * u * t * (c[2] - c[1]) + 3.0 * t * t * (c[3] - c[2])


def _bezier_deriv2(c: np.ndarray, t: float) -> np.ndarray:
    u = 1.0 - t
    return 6.0 * u * (c[2] - 2.0 * c[1] + c[0]) + 6.0 * t * (c[3] - 2.0 * c[2] + c[1])


def _chord_param(pts: np.ndarray) -> Tuple[np.ndarray, float]:
    d = np.hypot(np.diff(pts[:, 0]), np.diff(pts[:, 1]))
    u = np.concatenate([[0.0], np.cumsum(d)])
    total = float(u[-1])
    if total <= 1e-9:
        return np.linspace(0.0, 1.0, len(pts)), 0.0
    return u / total, total


def _generate_bezier(pts: np.ndarray, u: np.ndarray, t1: np.ndarray, t2: np.ndarray) -> np.ndarray:
    P0 = pts[0]
    P3 = pts[-1]
    uu = u[:, None]
    om = 1.0 - uu
    B0 = om ** 3
    B1 = 3.0 * uu * om ** 2
    B2 = 3.0 * uu ** 2 * om
    B3 = uu ** 3
    A1 = B1 * t1[None, :]
    A2 = B2 * t2[None, :]
    C00 = float((A1 * A1).sum())
    C01 = float((A1 * A2).sum())
    C11 = float((A2 * A2).sum())
    tmp = pts - ((B0 + B1) * P0[None, :] + (B2 + B3) * P3[None, :])
    X0 = float((A1 * tmp).sum())
    X1 = float((A2 * tmp).sum())
    det = C00 * C11 - C01 * C01
    seg_len = float(np.hypot(*(P3 - P0)))
    alpha_l = alpha_r = 0.0
    if abs(det) > 1e-9:
        alpha_l = (X0 * C11 - X1 * C01) / det
        alpha_r = (C00 * X1 - C01 * X0) / det
    eps = 1e-6 * seg_len
    if alpha_l < eps or alpha_r < eps or alpha_l > seg_len * 3.0 or alpha_r > seg_len * 3.0:
        alpha_l = alpha_r = max(seg_len / 3.0, 1e-3)
    P1 = P0 + t1 * alpha_l
    P2 = P3 + t2 * alpha_r
    return np.array([P0, P1, P2, P3], dtype=np.float64)


def _reparameterize(pts: np.ndarray, u: np.ndarray, bez: np.ndarray) -> np.ndarray:
    out = u.copy()
    for i in range(len(pts)):
        t = float(out[i])
        q = _bezier_point(bez, t)
        q1 = _bezier_deriv(bez, t)
        q2 = _bezier_deriv2(bez, t)
        diff = q - pts[i]
        num = float(diff @ q1)
        den = float(q1 @ q1 + diff @ q2)
        if abs(den) > 1e-12:
            out[i] = max(0.0, min(1.0, t - num / den))
    out[0] = 0.0
    out[-1] = 1.0
    return out


def _compute_max_error(pts: np.ndarray, bez: np.ndarray, u: np.ndarray) -> Tuple[float, int]:
    errs = np.empty(len(pts), dtype=np.float64)
    for i in range(len(pts)):
        q = _bezier_point(bez, float(u[i]))
        errs[i] = float(np.sum((q - pts[i]) ** 2))
    idx = int(np.argmax(errs))
    return float(errs[idx]), idx


def _fit_cubic_rec(pts: np.ndarray, t1: np.ndarray, t2: np.ndarray, tol2: float,
                   out: List[np.ndarray], depth: int = 0, max_depth: int = 16) -> None:
    """Philip Schneider recursive least-squares cubic Bezier fit (C commands, tol in px)."""
    n = len(pts)
    if n < 2:
        return
    if n == 2:
        P0, P3 = pts[0], pts[1]
        dist = float(np.hypot(*(P3 - P0))) / 3.0
        if dist < 1e-6:
            return
        out.append(np.array([P0, P0 + t1 * dist, P3 + t2 * dist, P3], dtype=np.float64))
        return
    u, total = _chord_param(pts)
    if total <= 1e-9:
        return
    bez = _generate_bezier(pts, u, t1, t2)
    max_err, split = _compute_max_error(pts, bez, u)
    if max_err < tol2:
        out.append(bez)
        return
    if max_err < tol2 * 16.0:
        for _ in range(4):
            u = _reparameterize(pts, u, bez)
            bez = _generate_bezier(pts, u, t1, t2)
            max_err, split = _compute_max_error(pts, bez, u)
            if max_err < tol2:
                out.append(bez)
                return
    if depth >= max_depth or n <= 3:
        out.append(bez)
        return
    split = max(1, min(n - 2, int(split)))
    tc = pts[split - 1] - pts[split + 1]
    nrm = float(np.hypot(tc[0], tc[1]))
    if nrm < 1e-9:
        tc = pts[split - 1] - pts[split]
        nrm = float(np.hypot(tc[0], tc[1]))
    if nrm < 1e-9:
        tc = np.array([1.0, 0.0])
    else:
        tc = tc / nrm
    _fit_cubic_rec(pts[:split + 1], t1, tc, tol2, out, depth + 1, max_depth)
    _fit_cubic_rec(pts[split:], -tc, t2, tol2, out, depth + 1, max_depth)


def _endpoint_tangent(pts: np.ndarray, at_start: bool, k: int = 3) -> np.ndarray:
    n = len(pts)
    if n < 2:
        return np.array([1.0, 0.0])
    k = min(k, n - 1)
    if at_start:
        v = pts[k] - pts[0]
        if float(np.hypot(v[0], v[1])) < 1e-9:
            v = pts[1] - pts[0]
    else:
        v = pts[n - 1 - k] - pts[n - 1]
        if float(np.hypot(v[0], v[1])) < 1e-9:
            v = pts[n - 2] - pts[n - 1]
    nrm = float(np.hypot(v[0], v[1]))
    if nrm < 1e-9:
        return np.array([1.0, 0.0])
    return v / nrm


def _fit_polyline_runs(pts: np.ndarray, closed: bool, locks: Sequence[int],
                       tol: float = BEZIER_TOLERANCE) -> List[np.ndarray]:
    tol2 = float(tol) * float(tol)
    cubics: List[np.ndarray] = []
    n = len(pts)
    if n < 2:
        return cubics
    lock_sorted = sorted(set(int(i) for i in locks))
    if closed and not lock_sorted:
        ring = np.vstack([pts, pts[:1]])
        k = min(3, max(1, n // 4))
        seam = pts[k % n] - pts[(-k) % n]
        nrm = float(np.hypot(seam[0], seam[1]))
        if nrm < 1e-9:
            seam = pts[1] - pts[0]
            nrm = float(np.hypot(seam[0], seam[1]))
        seam = seam / (nrm if nrm > 1e-9 else 1.0)
        _fit_cubic_rec(ring, seam, -seam, tol2, cubics)
    elif closed:
        m = len(lock_sorted)
        for j in range(m):
            i0 = lock_sorted[j]
            i1 = lock_sorted[(j + 1) % m]
            if i0 == i1:
                continue
            if i1 > i0:
                run = pts[i0:i1 + 1]
            else:
                run = np.vstack([pts[i0:], pts[:i1 + 1]])
            if len(run) < 2:
                continue
            _fit_cubic_rec(run, _endpoint_tangent(run, True), _endpoint_tangent(run, False), tol2, cubics)
    else:
        locks_full = sorted(set([0, n - 1] + [i for i in lock_sorted if 0 < i < n - 1]))
        for j in range(len(locks_full) - 1):
            i0, i1 = locks_full[j], locks_full[j + 1]
            run = pts[i0:i1 + 1]
            if len(run) < 2:
                continue
            _fit_cubic_rec(run, _endpoint_tangent(run, True), _endpoint_tangent(run, False), tol2, cubics)
    return cubics


def _locked_runs(pts: np.ndarray, closed: bool, locks: Sequence[int]) -> List[np.ndarray]:
    """Split a resampled polyline into runs between hard locks (endpoints included)."""
    n = len(pts)
    runs: List[np.ndarray] = []
    lock_sorted = sorted(set(int(i) for i in locks))
    if closed:
        if not lock_sorted:
            runs.append(np.vstack([pts, pts[:1]]))
        else:
            m = len(lock_sorted)
            for j in range(m):
                i0 = lock_sorted[j]
                i1 = lock_sorted[(j + 1) % m]
                if i0 == i1:
                    continue
                if i1 > i0:
                    run = pts[i0:i1 + 1]
                else:
                    run = np.vstack([pts[i0:], pts[:i1 + 1]])
                if len(run) >= 2:
                    runs.append(run)
    else:
        lf = sorted(set([0, n - 1] + [i for i in lock_sorted if 0 < i < n - 1]))
        for j in range(len(lf) - 1):
            run = pts[lf[j]:lf[j + 1] + 1]
            if len(run) >= 2:
                runs.append(run)
    return runs


def _run_line_dev(run: np.ndarray) -> float:
    """Max perpendicular deviation (px) of a polyline run from its chord."""
    p0, p1 = run[0], run[-1]
    chord = p1 - p0
    clen = float(np.hypot(chord[0], chord[1]))
    if clen < 1e-6:
        return float("inf")
    perp = np.abs((run[:, 0] - p0[0]) * chord[1] - (run[:, 1] - p0[1]) * chord[0]) / clen
    return float(perp.max())


def _fit_hard_runs(pts: np.ndarray, closed: bool, locks: Sequence[int],
                   tol: float = HARD_FACET_BEZIER_TOLERANCE) -> Tuple[List[np.ndarray], int]:
    """R12 hard-facet fit: straight facet edges -> exact L segment; curved runs -> tight C."""
    tol2 = float(tol) * float(tol)
    out: List[np.ndarray] = []
    n_lines = 0
    for run in _locked_runs(pts, closed, locks):
        chord = float(np.hypot(*(run[-1] - run[0])))
        if len(run) >= 2 and chord >= HARD_FACET_MIN_LINE_LEN and _run_line_dev(run) <= HARD_FACET_LINE_TOL:
            out.append(np.array([run[0], run[-1]], dtype=np.float64))
            n_lines += 1
            continue
        _fit_cubic_rec(run, _endpoint_tangent(run, True), _endpoint_tangent(run, False), tol2, out)
    return out, n_lines


def _fit_chain(chain: Dict[str, Any], tol: float = BEZIER_TOLERANCE,
               inward_px: float = 0.0, hard: bool = False) -> Dict[str, Any]:
    """Resample -> corner detect (>52deg; >35deg on hard facets) -> Taubin smooth ->
    Philip Schneider cubic fit (straight hard-facet runs become exact L segments)."""
    verts = np.asarray(chain["verts"], dtype=np.float64).copy()
    closed = bool(chain["closed"])
    if inward_px > 0.0 and len(verts) >= 3:
        if closed:
            tang = np.roll(verts, -1, axis=0) - np.roll(verts, 1, axis=0)
            fac = np.ones(len(verts), dtype=np.float64)
        else:
            tang = np.zeros_like(verts)
            tang[1:-1] = verts[2:] - verts[:-2]
            tang[0] = verts[1] - verts[0]
            tang[-1] = verts[-1] - verts[-2]
            fac = np.ones(len(verts), dtype=np.float64)
            fac[0] = 0.0
            fac[-1] = 0.0
            if len(verts) > 4:
                fac[1] = 0.5
                fac[-2] = 0.5
        nrm = np.hypot(tang[:, 0], tang[:, 1])
        nrm[nrm < 1e-9] = 1.0
        nx = -tang[:, 1] / nrm
        ny = tang[:, 0] / nrm
        verts = verts + np.column_stack([nx, ny]) * (float(inward_px) * fac)[:, None]
    res = _resample_chain(verts, closed, step=1.0)
    n = len(res)
    corner_deg = HARD_FACET_CORNER_DEG if hard else CORNER_TURN_DEG
    corners = _detect_chain_corners(res, closed, angle_deg=corner_deg) if n >= 5 else set()
    locked = np.zeros(n, dtype=bool)
    if n >= 1:
        if closed:
            for i in corners:
                locked[i] = True
        else:
            locked[0] = True
            locked[-1] = True
            for i in corners:
                locked[i] = True
    smooth = _taubin_smooth(res, closed, locked, rounds=TAUBIN_ROUNDS)
    locks = sorted(int(i) for i in np.nonzero(locked)[0])
    n_lines = 0
    if hard:
        cubics, n_lines = _fit_hard_runs(smooth, closed, locks, tol=min(tol, HARD_FACET_BEZIER_TOLERANCE))
    else:
        cubics = _fit_polyline_runs(smooth, closed, locks, tol=tol)
    chain["fitted"] = cubics
    chain["corners"] = len(corners)
    chain["resampled"] = n
    chain["hard_facet"] = bool(hard)
    chain["line_segments"] = int(n_lines)
    return {
        "segments": len(cubics), "control_points": 3 * len(cubics),
        "corners": len(corners), "locked": len(locks), "resampled_vertices": n,
        "line_segments": int(n_lines), "hard": bool(hard),
    }


def _reverse_cubics(cubics: List[np.ndarray]) -> List[np.ndarray]:
    return [c[::-1].copy() for c in reversed(cubics)]


def _cubic_cmd(c: np.ndarray) -> str:
    if len(c) == 2:
        return f"L{_fmt(c[1][0])} {_fmt(c[1][1])}"
    return (f"C{_fmt(c[1][0])} {_fmt(c[1][1])} {_fmt(c[2][0])} {_fmt(c[2][1])} "
            f"{_fmt(c[3][0])} {_fmt(c[3][1])}")


def _outward_offset_closed(pts: np.ndarray, mask: np.ndarray, dist: float) -> np.ndarray:
    """Push a closed pixel-centre contour toward the transparent side of `mask`."""
    n = len(pts)
    if n < 3 or dist == 0.0:
        return pts
    h, w = mask.shape[:2]
    normals = np.zeros_like(pts)
    for i in range(n):
        e1 = pts[i] - pts[(i - 1) % n]
        e2 = pts[(i + 1) % n] - pts[i]
        n1 = np.array([e1[1], -e1[0]])
        n2 = np.array([e2[1], -e2[0]])
        l1 = float(np.hypot(n1[0], n1[1]))
        l2 = float(np.hypot(n2[0], n2[1]))
        nn = (n1 / l1 if l1 > 1e-6 else 0.0) + (n2 / l2 if l2 > 1e-6 else 0.0)
        ln = float(np.hypot(nn[0], nn[1]))
        if ln > 1e-6:
            normals[i] = nn / ln

    def _outside(sign: float) -> float:
        cand = pts + sign * normals
        ix = np.clip(np.round(cand[:, 0] - 0.5).astype(np.int32), 0, w - 1)
        iy = np.clip(np.round(cand[:, 1] - 0.5).astype(np.int32), 0, h - 1)
        inside = (cand[:, 0] >= 0.0) & (cand[:, 0] <= w) & (cand[:, 1] >= 0.0) & (cand[:, 1] <= h)
        vals = mask[iy, ix]
        return float(((vals == 0) | (~inside)).mean())

    sign = 1.0 if _outside(1.0) >= _outside(-1.0) else -1.0
    return pts + sign * dist * normals


def _vectorize_line_mask(line: np.ndarray) -> Tuple[str, Dict[str, Any]]:
    """R12 smooth line-art rebuild: sub-pixel Gaussian anti-alias on a 2x mask lattice ->
    contour tracing -> corner-preserving Taubin (4 rounds) -> Philip Schneider cubic Bezier.

    Every contour is emitted as closed M + C + Z subpaths (fill-rule evenodd keeps counters),
    so the line-art has zero pixel stair-steps and zero single-threshold broken fragments.
    """
    import cv2
    line = np.asarray(line, dtype=bool)
    h, w = line.shape[:2]
    if not line.any():
        return "", {"line_contours": 0, "line_curve_segments": 0, "line_straight_segments": 0,
                    "line_subpaths": 0}
    up = LINE_UPSCALE
    m8 = (line.astype(np.uint8)) * 255
    up_m = cv2.resize(m8, (w * up, h * up), interpolation=cv2.INTER_NEAREST)
    soft = cv2.GaussianBlur(up_m.astype(np.float32), (0, 0), LINE_SMOOTH_SIGMA)
    bin2 = (soft >= 127.5).astype(np.uint8)
    contours, _hier = cv2.findContours(bin2, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    parts: List[str] = []
    n_seg = 0
    n_straight = 0
    for c in contours:
        if len(c) < 3 or cv2.contourArea(c) < 4.0:
            continue
        pts = (c.reshape(-1, 2).astype(np.float64) + 0.5) / float(up)
        pts = _outward_offset_closed(pts, line, 0.38)
        res = _resample_chain(pts, True, step=LINE_STEP)
        n = len(res)
        if n < 4:
            continue
        corners = _detect_chain_corners(res, True, angle_deg=LINE_CORNER_DEG, eps=1.1)
        locked = np.zeros(n, dtype=bool)
        for i in corners:
            locked[i] = True
        smooth = _taubin_smooth(res, True, locked, rounds=LINE_TAUBIN_ROUNDS)
        locks = sorted(int(i) for i in np.nonzero(locked)[0])
        cubics = _fit_polyline_runs(smooth, True, locks, tol=LINE_BEZIER_TOLERANCE)
        if not cubics:
            continue
        p0 = cubics[0][0]
        seg_parts = [f"M{_fmt(p0[0])} {_fmt(p0[1])}"]
        for cb in cubics:
            seg_parts.append(_cubic_cmd(cb))
            if len(cb) == 2:
                n_straight += 1
            else:
                n_seg += 1
        seg_parts.append("Z")
        parts.append(" ".join(seg_parts))
    return " ".join(parts), {
        "line_contours": len(parts), "line_curve_segments": n_seg,
        "line_straight_segments": n_straight, "line_subpaths": len(parts),
        "line_smooth_method": "subpixel-gauss-taubin-schneider",
        "line_smooth_sigma": LINE_SMOOTH_SIGMA, "line_taubin_rounds": LINE_TAUBIN_ROUNDS,
        "line_bezier_tolerance": LINE_BEZIER_TOLERANCE,
    }


def _line_color_clusters(rgb: np.ndarray, line: np.ndarray,
                         k: int = LINE_COLOR_GROUPS) -> List[Tuple[np.ndarray, np.ndarray, int]]:
    """Split line pixels into <=k tone clusters (deterministic k-means in Lab) so the crisp
    line layer keeps the source's dark hue variety instead of one flat mean colour."""
    import acg_color
    ys, xs = np.nonzero(line)
    n = len(ys)
    px = rgb[ys, xs].astype(np.float64)
    if n == 0:
        return []
    if n < 48 or int(k) <= 1:
        return [(line.copy(), px.mean(axis=0), n)]
    lab = acg_color._lab_array(px)
    kk = max(1, min(int(k), n // 16))
    centers = [lab[int(np.argmin(lab[:, 0]))].copy()]
    for _ in range(kk - 1):
        d2 = np.min(((lab[:, None, :] - np.array(centers)[None, :, :]) ** 2).sum(axis=2), axis=1)
        centers.append(lab[int(np.argmax(d2))].copy())
    centers_a = np.array(centers)
    idx = np.zeros(n, dtype=np.int32)
    for it in range(14):
        d2 = ((lab[:, None, :] - centers_a[None, :, :]) ** 2).sum(axis=2)
        new_idx = d2.argmin(axis=1).astype(np.int32)
        if it > 0 and np.array_equal(new_idx, idx):
            break
        idx = new_idx
        for j in range(kk):
            sel = idx == j
            if sel.any():
                centers_a[j] = lab[sel].mean(axis=0)
    out: List[Tuple[np.ndarray, np.ndarray, int]] = []
    for j in range(kk):
        sel = idx == j
        cnt = int(sel.sum())
        if cnt < 12:
            continue
        m = np.zeros(line.shape, dtype=bool)
        m[ys[sel], xs[sel]] = True
        out.append((m, px[sel].mean(axis=0), cnt))
    if not out:
        out.append((line.copy(), px.mean(axis=0), n))
    return out


def _assemble_loop_path(loop_chains, chains: Dict[Tuple[int, ...], Dict[str, Any]]) -> str:
    segs: List[np.ndarray] = []
    for key, orient in loop_chains:
        ch = chains.get(key)
        if ch is None:
            continue
        cu = ch.get("fitted") or []
        if orient < 0:
            cu = _reverse_cubics(cu)
        segs.extend(cu)
    if not segs:
        return ""
    p0 = segs[0][0]
    parts = [f"M{_fmt(p0[0])} {_fmt(p0[1])}"]
    for c in segs:
        parts.append(_cubic_cmd(c))
    parts.append("Z")
    return " ".join(parts)


def _region_path_d(region_loops, chains, R: int) -> str:
    parts = []
    for loop_chains in region_loops.get(R, []):
        d = _assemble_loop_path(loop_chains, chains)
        if d:
            parts.append(d)
    return " ".join(parts)


def _silhouette_clip_d(chains: Dict[Tuple[int, ...], Dict[str, Any]]) -> str:
    """Assemble the fg|background chains into one crisp evenodd outer clip path."""
    sil_keys = sorted(k for k, ch in chains.items() if 0 in ch["pair"])
    adj: Dict[int, List[Tuple[Tuple[int, ...], int]]] = defaultdict(list)
    for k in sil_keys:
        ch = chains[k]
        if ch["closed"]:
            continue
        adj[ch["start_vid"]].append((k, 0))
        adj[ch["end_vid"]].append((k, 1))
    used = set()
    loops: List[List[Tuple[Tuple[int, ...], int]]] = []
    for k in sil_keys:
        ch = chains[k]
        if ch["closed"] and k not in used:
            used.add(k)
            loops.append([(k, 1)])
    for k0 in sil_keys:
        ch0 = chains[k0]
        if ch0["closed"] or k0 in used:
            continue
        used.add(k0)
        loop: List[Tuple[Tuple[int, ...], int]] = [(k0, 1)]
        cur_vid = ch0["end_vid"]
        guard = 0
        while cur_vid != ch0["start_vid"] and guard < len(sil_keys) + 4:
            guard += 1
            cand = [(k, side) for (k, side) in adj.get(cur_vid, []) if k not in used]
            if not cand:
                break
            if len(cand) == 1:
                nk, side = cand[0]
            else:
                prev_ch = chains[loop[-1][0]]
                prev_rev = loop[-1][1] < 0
                pcu = prev_ch.get("fitted") or []
                if pcu:
                    cl = pcu[0] if prev_rev else pcu[-1]
                    din = (cl[0] - cl[1]) if prev_rev else (cl[3] - cl[2])
                else:
                    din = np.array([1.0, 0.0])
                dn = float(np.hypot(din[0], din[1])) or 1.0
                best = None
                for ck, cside in cand:
                    nch = chains[ck]
                    ncu = nch.get("fitted") or []
                    rev = (cside == 1)
                    if ncu:
                        cf = ncu[-1] if rev else ncu[0]
                        dout = (cf[3] - cf[2]) if rev else (cf[1] - cf[0])
                    else:
                        dout = np.array([1.0, 0.0])
                    dn2 = float(np.hypot(dout[0], dout[1])) or 1.0
                    score = float(np.dot(din / dn, dout / dn2))
                    if best is None or score > best[0]:
                        best = (score, ck, cside)
                nk, side = best[1], best[2]
            used.add(nk)
            orient = 1 if side == 0 else -1
            loop.append((nk, orient))
            nch = chains[nk]
            cur_vid = nch["end_vid"] if orient > 0 else nch["start_vid"]
        loops.append(loop)
    parts = []
    for loop in loops:
        d = _assemble_loop_path(loop, chains)
        if d:
            parts.append(d)
    return " ".join(parts)


# ---------------------------------------------------------------------------
# 5. Zero-blur shading: 10-stop 2D gradients + residual alpha-fade sub-faces
# ---------------------------------------------------------------------------
def _stop_xml(offset: float, color: str, slot: str, base_hex: str, *,
              opacity: Optional[float] = None, role: str = "source-fit") -> str:
    import svg_vectorize as sv
    tone = sv._tone_from_luma(color, base_hex)
    op = f' stop-opacity="{_fmt(opacity)}"' if opacity is not None else ""
    return (f'<stop offset="{_fmt(offset)}%" stop-color="{color}"{op} '
            f'data-color-slot="{slot}" data-stop-tone="{tone}" data-stop-role="{role}"/>')


def _profile_from_vals(v: np.ndarray, bi: np.ndarray, bins: int = FACET_STOP_COUNT,
                       w: Optional[np.ndarray] = None) -> np.ndarray:
    wv = np.ones(len(bi), dtype=np.float64) if w is None else np.asarray(w, dtype=np.float64)
    cnt = np.bincount(bi, weights=wv, minlength=bins).astype(np.float64)
    mc = np.zeros((bins, 3), dtype=np.float64)
    for c in range(3):
        mc[:, c] = np.bincount(bi, weights=wv * v[:, c], minlength=bins)
    nz = cnt > 0
    if nz.any():
        mc[nz] /= cnt[nz, None]
        idxs = np.nonzero(nz)[0]
        for b in range(bins):
            if not nz[b]:
                mc[b] = mc[idxs[int(np.argmin(np.abs(idxs - b)))]]
    return np.clip(mc, 0.0, 255.0)


def _stops_from_profile(prof: np.ndarray) -> np.ndarray:
    """Sample a 10-bin 1D profile at the 10 uniform SVG stop offsets (0..100%)."""
    bins = len(prof)
    s = np.arange(bins) / float(bins - 1)
    coords = np.clip(s * bins - 0.5, 0.0, bins - 1.0)
    out = np.zeros((bins, 3), dtype=np.float64)
    for c in range(3):
        out[:, c] = np.interp(coords, np.arange(bins), prof[:, c])
    return np.clip(out, 0.0, 255.0)


def _eval_stops(stops: np.ndarray, s: np.ndarray) -> np.ndarray:
    bins = len(stops)
    idx = s * (bins - 1)
    out = np.zeros((len(s), 3), dtype=np.float64)
    for c in range(3):
        out[:, c] = np.interp(idx, np.arange(bins), stops[:, c])
    return np.clip(out, 0.0, 255.0)


def _layer_geom_s(typ: str, prm: Any, x: np.ndarray, y: np.ndarray, cx: float, cy: float):
    if typ == "linear":
        d = prm
        t = (x - cx) * d[0] + (y - cy) * d[1]
        t0 = float(t.min()) if len(t) else -0.5
        t1 = float(t.max()) if len(t) else 0.5
        if t1 - t0 < 1e-3:
            t0 -= 0.5
            t1 += 0.5
        s = np.clip((t - t0) / max(t1 - t0, 1e-6), 0.0, 1.0)
        geom = {"kind": "linear", "x1": cx + t0 * d[0], "y1": cy + t0 * d[1],
                "x2": cx + t1 * d[0], "y2": cy + t1 * d[1]}
        return s, geom
    if isinstance(prm, tuple) and len(prm) == 4:
        # R12 focal radial (SVG fx/fy != cx/cy): spotlight / gem-highlight falloff
        rcx, rcy, fx, fy = prm
        dx = x - fx
        dy = y - fy
        dd = dx * dx + dy * dy
        rr_c = np.hypot(x - rcx, y - rcy)
        rmax = max(float(rr_c.max()) if len(rr_c) else 2.0, 1.0) * 1.02
        b = 2.0 * (dx * (fx - rcx) + dy * (fy - rcy))
        c0 = (fx - rcx) ** 2 + (fy - rcy) ** 2 - rmax * rmax
        disc = np.maximum(b * b - 4.0 * dd * c0, 0.0)
        t_root = (-b + np.sqrt(disc)) / (2.0 * np.maximum(dd, 1e-9))
        s = np.where(dd > 1e-9, 1.0 / np.maximum(t_root, 1e-9), 0.0)
        s = np.clip(s, 0.0, 1.0)
        return s, {"kind": "radial", "cx": float(rcx), "cy": float(rcy), "r": float(rmax),
                   "fx": float(fx), "fy": float(fy)}
    rcx, rcy = prm
    rr = np.hypot(x - rcx, y - rcy)
    rmax = max(float(np.percentile(rr, 99.5)) if len(rr) else 2.0, 1.0)
    s = np.clip(rr / rmax, 0.0, 1.0)
    return s, {"kind": "radial", "cx": float(rcx), "cy": float(rcy), "r": float(rmax),
               "fx": float(rcx), "fy": float(rcy)}
def _fit_facet_gradient(mask: np.ndarray, src_rgb: np.ndarray, pal_lab: np.ndarray,
                        pal_hex: Sequence[str], pal_slot: Sequence[str],
                        pal_rgb: np.ndarray, weights: Optional[np.ndarray] = None) -> Dict[str, Any]:
    """Two-layer 2D gradient fit: (1-a)*layer1 + a*layer2 (a=0.5), 10 stops per layer.

    Layer 1 is a 10-stop linear profile along the luminance-plane direction; layer 2 is the
    best 10-stop linear/radial profile over residual candidates (residual gradient direction,
    8 angle probes, centroid/peak radial centres), solved by alternating least squares.
    """
    import acg_color
    import svg_vectorize as sv
    ys, xs = np.nonzero(mask)
    n = len(xs)
    rgb = src_rgb[ys, xs].astype(np.float64)
    x = xs.astype(np.float64)
    y = ys.astype(np.float64)
    cx = float(x.mean()) if n else 0.0
    cy = float(y.mean()) if n else 0.0
    lum_w = np.array([0.299, 0.587, 0.114])
    X = np.column_stack([np.ones(n), x, y]) if n else np.zeros((1, 3))
    try:
        coef, *_ = np.linalg.lstsq(X, rgb if n else np.zeros((1, 3)), rcond=None)
    except Exception:
        coef = np.zeros((3, 3))
    gx = float(coef[1] @ lum_w) if n else 0.0
    gy = float(coef[2] @ lum_w) if n else 0.0
    gn = math.hypot(gx, gy)
    if gn < 1e-7 and n:
        xm = x - cx
        ym = y - cy
        a11 = float((xm * xm).sum())
        a12 = float((xm * ym).sum())
        a22 = float((ym * ym).sum())
        tr = a11 + a22
        disc = math.sqrt(max(0.0, tr * tr / 4.0 - (a11 * a22 - a12 * a12)))
        lam1 = tr / 2.0 + disc
        if abs(a12) > 1e-9:
            gx, gy = lam1 - a22, a12
        elif a11 >= a22:
            gx, gy = 1.0, 0.0
        else:
            gx, gy = 0.0, 1.0
        gn = math.hypot(gx, gy) or 1.0
    d1 = np.array([gx / (gn or 1.0), gy / (gn or 1.0)])
    a_mix = 0.5
    s1, geom1 = _layer_geom_s("linear", d1, x, y, cx, cy)
    bi1 = np.clip((s1 * FACET_STOP_COUNT).astype(int), 0, FACET_STOP_COUNT - 1)
    wv = None
    if weights is not None and n:
        wv = np.asarray(weights, dtype=np.float64)
        if len(wv) != n:
            wv = None
    wss = (wv[:, None] if wv is not None else 1.0)
    f_prof = _profile_from_vals(rgb, bi1, w=wv)
    best = None
    if n >= 2:
        res = rgb - f_prof[bi1]
        Xc = np.column_stack([x - cx, y - cy, np.ones(n)])
        try:
            c2, *_ = np.linalg.lstsq(Xc, res, rcond=None)
        except Exception:
            c2 = np.zeros((3, 3))
        r2x = float(c2[0] @ lum_w)
        r2y = float(c2[1] @ lum_w)
        cands: List[Tuple[str, Any]] = []
        rn = math.hypot(r2x, r2y)
        if rn > 1e-6:
            cands.append(("linear", np.array([r2x / rn, r2y / rn])))
        for ang in np.linspace(0.0, math.pi, 16, endpoint=False):
            d = np.array([math.cos(ang), math.sin(ang)])
            if all(abs(float(d @ c[1])) < 0.94 for c in cands if c[0] == "linear"):
                cands.append(("linear", d))
        if n >= 30:
            lum_px = rgb @ lum_w
            ix_hi = int(np.argmax(lum_px))
            ix_lo = int(np.argmin(lum_px))
            cands.append(("radial", (cx, cy)))
            cands.append(("radial", (float(x[ix_hi]), float(y[ix_hi]))))
            cands.append(("radial", (float(x[ix_lo]), float(y[ix_lo]))))
            cands.append(("radial", (cx, cy, float(x[ix_hi]), float(y[ix_hi]))))
            cands.append(("radial", (cx, cy, float(x[ix_lo]), float(y[ix_lo]))))
            if n >= 120:
                for ex_, ey_ in ((x + y, None), (x - y, None)):
                    for ii in (int(np.argmax(ex_)), int(np.argmin(ex_))):
                        cands.append(("radial", (float(x[ii]), float(y[ii]))))
        for typ, prm in cands:
            s2, geom2 = _layer_geom_s(typ, prm, x, y, cx, cy)
            bi2 = np.clip((s2 * FACET_STOP_COUNT).astype(int), 0, FACET_STOP_COUNT - 1)
            f_cur = f_prof
            g_cur = _profile_from_vals(rgb, bi2, w=wv)
            for _it in range(4):
                tf = np.clip((rgb - a_mix * g_cur[bi2]) / (1.0 - a_mix), 0.0, 255.0)
                f_cur = _profile_from_vals(tf, bi1, w=wv)
                tg = np.clip((rgb - (1.0 - a_mix) * f_cur[bi1]) / a_mix, 0.0, 255.0)
                g_cur = _profile_from_vals(tg, bi2, w=wv)
            f_stops = _stops_from_profile(f_cur)
            g_stops = _stops_from_profile(g_cur)
            p1 = _eval_stops(f_stops, s1)
            p2 = _eval_stops(g_stops, s2)
            pred = (1.0 - a_mix) * p1 + a_mix * p2
            sse = float((((rgb - pred) ** 2) * wss).sum()) if wv is not None else float(((rgb - pred) ** 2).sum())
            if best is None or sse < best[0]:
                best = (sse, geom1, f_stops, geom2, g_stops, pred)
    if best is None:
        f_stops = _stops_from_profile(f_prof)
        p1 = _eval_stops(f_stops, s1) if n else np.zeros((0, 3))
        best = (0.0, geom1, f_stops, dict(geom1), f_stops.copy(), p1)
    sse, geom1, f_stops, geom2, g_stops, pred_best = best
    layers = []
    for li, (geom, stops) in enumerate(((geom1, f_stops), (geom2, g_stops))):
        stop_hex = [sv._rgb_hex(int(round(st[0])), int(round(st[1])), int(round(st[2]))) for st in stops]
        mean_lab = acg_color._lab_array(stops.mean(axis=0).reshape(1, 3))[0]
        d2 = ((pal_lab - mean_lab[None, :]) ** 2).sum(axis=1)
        pidx = int(np.argmin(d2)) if len(pal_lab) else 0
        layer = dict(geom)
        layer.update({
            "layer": li + 1, "stops": stop_hex, "stops_rgb": stops,
            "pal_idx": pidx, "base_hex": str(pal_hex[pidx]).upper(),
            "slot": str(pal_slot[pidx]), "mean_rgb": stops.mean(axis=0),
        })
        layers.append(layer)
    rmse = math.sqrt(max(float(((rgb - pred_best) ** 2).sum()) if n else 0.0, 0.0) / max(n * 3.0, 1.0))
    return {
        "ys": ys, "xs": xs, "pred": pred_best, "area": int(n), "rmse": rmse,
        "layers": layers, "alpha": a_mix, "mean_rgb": rgb.mean(axis=0) if n else np.zeros(3),
        "pal_idx": layers[0]["pal_idx"], "base_hex": layers[0]["base_hex"],
        "slot": layers[0]["slot"],
    }


def _extract_subfaces(facet_records: Dict[int, Dict[str, Any]], src_rgb: np.ndarray,
                      fg: np.ndarray, line: np.ndarray, fg_area: int,
                      pal_lab: np.ndarray, pal_hex: Sequence[str],
                      pal_slot: Sequence[str], *,
                      max_total: int = 18, max_per_facet: int = 2) -> List[Dict[str, Any]]:
    """Extract top residual highlight / core-shadow blobs -> pure-vector alpha-fade sub-faces."""
    import cv2
    import acg_color
    import svg_vectorize as sv
    h, w = fg.shape
    lum_w = np.array([0.299, 0.587, 0.114])
    min_blob = max(36.0, 0.0012 * float(fg_area))
    cands: List[Dict[str, Any]] = []
    for k in sorted(facet_records):
        rec = facet_records[k]
        ys, xs, pred = rec["ys"], rec["xs"], rec["pred"]
        if len(ys) < 30:
            continue
        src = src_rgb[ys, xs].astype(np.float64)
        delta = (src - pred) @ lum_w
        dmap = np.zeros((h, w), dtype=np.float32)
        dmap[ys, xs] = delta.astype(np.float32)
        for sign, sign_name in ((1.0, "highlight"), (-1.0, "shadow")):
            dv = delta * sign
            pos = dv[dv > 0]
            if len(pos) < 24:
                continue
            thr = max(5.0, float(np.percentile(pos, 90)) * 0.85)
            sel = dv >= thr
            if int(sel.sum()) < 24:
                continue
            bmask = np.zeros((h, w), dtype=np.uint8)
            sx = xs[sel]
            sy = ys[sel]
            ok = (~line[sy, sx]) & fg[sy, sx]
            sx = sx[ok]
            sy = sy[ok]
            if len(sx) < 24:
                continue
            bmask[sy, sx] = 1
            ncomp, comp, stats, _cent = cv2.connectedComponentsWithStats(bmask, connectivity=8)
            for ci in range(1, ncomp):
                area = int(stats[ci, cv2.CC_STAT_AREA])
                if area < min_blob:
                    continue
                cm = comp == ci
                cys, cxs = np.nonzero(cm)
                mean_dv = float(sign * dmap[cys, cxs].astype(np.float64).mean())
                if mean_dv < 4.0:
                    continue
                col = src_rgb[cys, cxs].astype(np.float64).mean(axis=0)
                cands.append({
                    "facet_id": k, "mask": cm, "area": area, "sign": sign,
                    "sign_name": sign_name, "score": area * mean_dv * mean_dv,
                    "color_rgb": col, "mean_delta": mean_dv,
                })
    cands.sort(key=lambda c: (-c["score"], c["facet_id"]))
    picked: List[Dict[str, Any]] = []
    per_facet: Dict[int, int] = defaultdict(int)
    # R12: keep at least 2 residual core-shadow subfaces when the budget allows
    n_shadow_reserve = min(2, max(0, int(max_total)))
    ordered: List[Dict[str, Any]] = []
    if n_shadow_reserve > 0:
        for c in cands:
            if len(ordered) >= n_shadow_reserve:
                break
            if c["sign"] < 0:
                ordered.append(c)
    ordered.extend(cands)
    picked_ids: set = set()
    for c in ordered:
        if len(picked) >= max_total:
            break
        if id(c) in picked_ids:
            continue
        if per_facet[c["facet_id"]] >= max_per_facet:
            continue
        picked_ids.add(id(c))
        per_facet[c["facet_id"]] += 1
        col = c["color_rgb"]
        col_hex = sv._rgb_hex(int(np.clip(round(col[0]), 0, 255)),
                              int(np.clip(round(col[1]), 0, 255)),
                              int(np.clip(round(col[2]), 0, 255)))
        target_slot = "highlight" if c["sign"] > 0 else "shadow"
        slot_idx = [i for i, s in enumerate(pal_slot) if s == target_slot]
        if not slot_idx:
            slot_idx = [i for i, s in enumerate(pal_slot) if s in (("secondary", "accent", "primary") if c["sign"] > 0 else ("line", "primary"))]
        if not slot_idx:
            slot_idx = list(range(len(pal_hex)))
        col_lab = acg_color._lab_array(col.reshape(1, 3).astype(np.float64))[0]
        d2 = ((pal_lab[slot_idx] - col_lab[None, :]) ** 2).sum(axis=1)
        pidx = slot_idx[int(np.argmin(d2))]
        base_hex = str(pal_hex[pidx]).upper()
        slot = str(pal_slot[pidx])
        cys, cxs = np.nonzero(c["mask"])
        cx = float(cxs.mean())
        cy = float(cys.mean())
        rx = cxs.astype(np.float64) - cx
        ry = cys.astype(np.float64) - cy
        rr = np.hypot(rx, ry)
        rmax = max(2.0, float(np.percentile(rr, 99.0)) * 1.04)
        # major axis / aspect decides radial (compact) vs linear (elongated) fade
        a11 = float((rx * rx).mean())
        a12 = float((rx * ry).mean())
        a22 = float((ry * ry).mean())
        tr = a11 + a22
        det = a11 * a22 - a12 * a12
        disc = math.sqrt(max(0.0, tr * tr / 4.0 - det))
        l1 = tr / 2.0 + disc
        l2 = max(tr / 2.0 - disc, 1e-6)
        aspect = math.sqrt(max(l1, 1e-6) / l2)
        c.update({
            "color_hex": col_hex, "base_hex": base_hex, "slot": slot,
            "cx": cx, "cy": cy, "rmax": rmax, "aspect": aspect,
            "kind": "linear" if aspect > 2.2 else "radial",
        })
        if c["kind"] == "linear":
            if abs(a12) > 1e-9:
                mx, my = l1 - a22, a12
            elif a11 >= a22:
                mx, my = 1.0, 0.0
            else:
                mx, my = 0.0, 1.0
            mn = math.hypot(mx, my) or 1.0
            dx, dy = mx / mn, my / mn
            proj = rx * dx + ry * dy
            # orient toward the longer side from centroid (core -> tip fade)
            if abs(float(proj.min())) > abs(float(proj.max())):
                dx, dy = -dx, -dy
                proj = -proj
            length = max(3.0, float(proj.max()))
            c.update({"x1": cx, "y1": cy, "x2": cx + dx * length, "y2": cy + dy * length})
        picked.append(c)
    return picked


def _subface_parts(subfaces: List[Dict[str, Any]], uid: str) -> Tuple[List[str], List[str], List[Dict[str, Any]]]:
    """Turn residual blobs into smooth Bezier sub-face paths + pure-vector alpha-fade gradients."""
    import cv2
    import svg_vectorize as sv
    grad_defs: List[str] = []
    paths: List[str] = []
    meta: List[Dict[str, Any]] = []
    for si, sf in enumerate(subfaces):
        aid = f"{uid}_a{si}"
        slot = sf["slot"]
        base_hex_p = sf["base_hex"]
        col = sf["color_hex"]
        m_u8 = (sf["mask"].astype(np.uint8) * 255)
        m_u8 = cv2.morphologyEx(m_u8, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        m_u8 = cv2.morphologyEx(m_u8, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        if int((m_u8 > 0).sum()) < 16:
            continue
        d, ncont = sv._silhouette_path_from_binary((m_u8 > 0).astype(np.uint8), eps_scale=1.5,
                                                   min_area=max(12.0, float(sf["area"]) * 0.02))
        if not d or ncont == 0:
            continue
        stops_xml = "".join(
            _stop_xml(off, col, slot, base_hex_p, opacity=op, role="alpha-ramp")
            for off, op in zip(ALPHA_SUBFACE_OFFSETS, ALPHA_SUBFACE_OPACITIES)
        )
        if sf["kind"] == "linear":
            gtag = (f'<linearGradient id="{aid}" gradientUnits="userSpaceOnUse" x1="{_fmt(sf["x1"])}" '
                    f'y1="{_fmt(sf["y1"])}" x2="{_fmt(sf["x2"])}" y2="{_fmt(sf["y2"])}" '
                    f'data-color-slot="{slot}" data-color-base="{base_hex_p}" '
                    f'data-gradient-fit="artist-alpha-ramp" data-gradient-kind="linear" '
                    f'data-alpha-stops="{ALPHA_STOPS_TOKEN}" data-stop-count="{len(ALPHA_SUBFACE_OPACITIES)}" '
                    f'data-residual-sign="{sf["sign_name"]}">{stops_xml}</linearGradient>')
        else:
            gtag = (f'<radialGradient id="{aid}" gradientUnits="userSpaceOnUse" cx="{_fmt(sf["cx"])}" '
                    f'cy="{_fmt(sf["cy"])}" r="{_fmt(sf["rmax"])}" fx="{_fmt(sf["cx"])}" fy="{_fmt(sf["cy"])}" '
                    f'data-color-slot="{slot}" data-color-base="{base_hex_p}" '
                    f'data-gradient-fit="artist-alpha-ramp" data-gradient-kind="radial" '
                    f'data-alpha-stops="{ALPHA_STOPS_TOKEN}" data-stop-count="{len(ALPHA_SUBFACE_OPACITIES)}" '
                    f'data-residual-sign="{sf["sign_name"]}">{stops_xml}</radialGradient>')
        grad_defs.append(gtag)
        paths.append(
            f'<path d="{d}" fill="url(#{aid})" fill-rule="evenodd" data-color-slot="{slot}" '
            f'data-color-base="{base_hex_p}" data-blend-role="artist-alpha-subface" '
            f'data-feather-method="vector-alpha-ramp" data-alpha-stops="{ALPHA_STOPS_TOKEN}" data-blur="none" '
            f'data-gradient-kind="{sf["kind"]}" data-residual-sign="{sf["sign_name"]}" '
            f'data-subface-area="{sf["area"]}" data-residual-delta="{_fmt(sf["mean_delta"])}" '
            f'data-facet-ref="{sf["facet_id"]}"/>')
        meta.append({
            "facet_ref": sf["facet_id"], "sign": sf["sign_name"], "kind": sf["kind"],
            "slot": slot, "base": base_hex_p, "color": col, "area": int(sf["area"]),
            "mean_delta": round(float(sf["mean_delta"]), 2),
            "opacities": list(ALPHA_SUBFACE_OPACITIES), "aspect": round(float(sf["aspect"]), 2),
        })
    return grad_defs, paths, meta


def _open_catmull_path(pts: Sequence[Sequence[float]]) -> str:
    n = len(pts)
    if n < 2:
        return ""
    P = [np.asarray(p, dtype=np.float64) for p in pts]
    if n == 2:
        return f"M{_fmt(P[0][0])} {_fmt(P[0][1])} L{_fmt(P[1][0])} {_fmt(P[1][1])}"
    parts = [f"M{_fmt(P[0][0])} {_fmt(P[0][1])}"]
    for i in range(n - 1):
        p0 = P[max(0, i - 1)]
        p1 = P[i]
        p2 = P[i + 1]
        p3 = P[min(n - 1, i + 2)]
        c1 = p1 + (p2 - p0) / 6.0
        c2 = p2 - (p3 - p1) / 6.0
        parts.append(f"C{_fmt(c1[0])} {_fmt(c1[1])} {_fmt(c2[0])} {_fmt(c2[1])} "
                     f"{_fmt(p2[0])} {_fmt(p2[1])}")
    return " ".join(parts)


def _build_rim_layer(chains, env: Dict[str, Any], pal_hex: Sequence[str],
                     pal_slot: Sequence[str], pal_rgb: np.ndarray,
                     stroke_px: float = 6.0,
                     max_colors: int = RIM_MAX_COLORS) -> Tuple[List[str], Dict[str, Any]]:
    """Smooth palette-keyed rim strokes along fitted silhouette curves (clipped to outer clip).

    Samples original cleaned colours just inside the silhouette; coloured rim/outline bands
    that smooth facet gradients average away are preserved as crisp zero-blur vector strokes.
    """
    rgb_img = env["rgb"].astype(np.float64)
    h, w = int(env["h"]), int(env["w"])
    runs_by_pal: Dict[int, List[str]] = defaultdict(list)
    samples_all = 0
    for key in sorted(chains):
        ch = chains[key]
        if 0 not in ch["pair"]:
            continue
        cubics = ch.get("fitted") or []
        if not cubics:
            continue
        pts: List[Tuple[float, float]] = []
        cols: List[np.ndarray] = []
        for c in cubics:
            chord = float(np.hypot(*(c[3] - c[0])))
            nstep = max(2, int(round(chord / 2.0)) + 1)
            for tt in np.linspace(0.0, 1.0, nstep, endpoint=False):
                p = _bezier_point(c, float(tt))
                dv = _bezier_deriv(c, float(tt))
                dn = float(np.hypot(dv[0], dv[1])) or 1.0
                nx, ny = -dv[1] / dn, dv[0] / dn  # inward (fg) side for canonical bg-left curve
                q = p + np.array([nx, ny]) * 1.7
                ix = int(np.clip(round(float(q[0]) - 0.5), 0, w - 1))
                iy = int(np.clip(round(float(q[1]) - 0.5), 0, h - 1))
                pts.append((float(p[0]), float(p[1])))
                cols.append(rgb_img[iy, ix])
        if len(pts) < 2:
            continue
        samples_all += len(pts)
        cols_arr = np.asarray(cols, dtype=np.float64)
        d2 = ((cols_arr[:, None, :] - pal_rgb[None, :, :]) ** 2).sum(axis=2)
        labs = d2.argmin(axis=1).astype(np.int32)
        n = len(pts)
        if n >= 5:
            for _ in range(2):
                new_lab = labs.copy()
                for i in range(n):
                    i0 = (i - 1) % n if ch["closed"] else max(0, i - 1)
                    i2 = (i + 1) % n if ch["closed"] else min(n - 1, i + 1)
                    if labs[i0] == labs[i2] != labs[i]:
                        new_lab[i] = labs[i0]
                labs = new_lab
        runs: List[Tuple[int, List[int], bool]] = []
        if ch["closed"]:
            change = [i for i in range(n) if labs[i] != labs[i - 1]]
            if not change:
                runs.append((int(labs[0]), list(range(n)) + [0], True))
            else:
                st = change[0]
                seq = [(st + j) % n for j in range(n)]
                cur = [seq[0]]
                for idx in seq[1:]:
                    if labs[idx] == labs[cur[0]]:
                        cur.append(idx)
                    else:
                        runs.append((int(labs[cur[0]]), cur, False))
                        cur = [idx]
                runs.append((int(labs[cur[0]]), cur, False))
        else:
            cur = [0]
            for i in range(1, n):
                if labs[i] == labs[cur[0]]:
                    cur.append(i)
                else:
                    runs.append((int(labs[cur[0]]), cur, False))
                    cur = [i]
            runs.append((int(labs[cur[0]]), cur, False))
        for lab_idx, idxs, is_full in runs:
            if len(idxs) < 2:
                continue
            if not is_full:
                first, last = idxs[0], idxs[-1]
                if ch["closed"]:
                    idxs = [(first - 1) % n] + idxs + [(last + 1) % n]
                else:
                    if first > 0:
                        idxs = [first - 1] + idxs
                    if last < n - 1:
                        idxs = idxs + [last + 1]
            if len(idxs) > 7:
                step = max(1, len(idxs) // 12)
                idxs2 = idxs[::step]
                if idxs2[-1] != idxs[-1]:
                    idxs2.append(idxs[-1])
                idxs = idxs2
            d = _open_catmull_path([pts[i] for i in idxs])
            if d:
                runs_by_pal[int(lab_idx)].append(d)
    paths: List[str] = []
    used_colors: List[str] = []
    pal_rank = sorted(runs_by_pal, key=lambda pi: (-len(runs_by_pal[pi]), pi))
    kept = set(pal_rank[:max(1, int(max_colors))]) if max_colors else set(pal_rank)
    dropped = [pi for pi in pal_rank if pi not in kept]
    for pi in sorted(kept):
        hexc = pal_hex[pi]
        slot = pal_slot[pi]
        used_colors.append(hexc)
        paths.append(
            f'<path d="{" ".join(runs_by_pal[pi])}" fill="none" stroke="{hexc}" '
            f'stroke-width="{_fmt(stroke_px)}" stroke-linecap="round" stroke-linejoin="round" '
            f'data-color-slot="{slot}" data-color-base="{hexc}" '
            f'data-blend-role="artist-rim-stroke" data-rim-source="silhouette-band" data-blur="none"/>')
    return paths, {"rim_paths": len(paths), "rim_colors": used_colors,
                   "rim_colors_dropped": len(dropped), "rim_color_cap": int(max_colors),
                   "rim_stroke_px": stroke_px, "rim_samples": samples_all}


def artistify_cel(cleaned: Any, palette: List[Dict[str, Any]], *,
                  input_name: str = "", seed: int = 7) -> Tuple[str, Dict[str, Any]]:
    """Full R11 anti-trace pipeline -> (artist SVG, stats)."""
    import hashlib
    import re
    import acg_color
    import svg_vectorize as sv

    env = _prepare(cleaned)
    h, w = int(env["h"]), int(env["w"])
    fg = env["fg"]
    fg_area = int(env["fg_area"])
    limg, seg_info = _segment_edge_blocked(env)
    lab_img = acg_color._lab_array(env["inp_rgb"].astype(np.float64)).astype(np.float32)
    limg, rag_info = _rag_merge(limg, fg, lab_img, env["g"])
    K = int(limg.max())
    sizes = np.bincount(limg[fg].ravel(), minlength=K + 1)[1:]
    min_a = float(seg_info["min_area_rule"])
    speckle_facets = int((sizes < min_a).sum())
    # ---- R12 hard-facet barrier map on the FINAL facet labels
    edge_thr_88 = float(np.percentile(env["g"][fg], 88.0)) if fg.any() else 1.0
    hard_pairs_info = _classify_hard_pairs(limg, env["g"], lab_img, edge_thr_88)
    hard_pair_set = {p for p, v in hard_pairs_info.items() if v.get("hard")}
    hard_fit = {"chains": 0, "line_segments": 0, "locked": 0}
    # ---- shared-topology topology + Taubin + Schneider cubic Bezier
    edges = _build_boundary_edges(limg)
    loops_by_region, junctions = _trace_region_loops(edges, w)
    chains, region_loops = _decompose_chains(loops_by_region, junctions, edges, w)
    fit_total = {"segments": 0, "control_points": 0, "corners": 0, "resampled_vertices": 0}
    for key in sorted(chains):
        ch = chains[key]
        is_sil = 0 in ch["pair"]
        pair_ab = ch["pair"]
        is_hard = (not is_sil) and ((int(pair_ab[0]), int(pair_ab[1])) in hard_pair_set)
        tol_k = SILHOUETTE_BEZIER_TOLERANCE if is_sil else BEZIER_TOLERANCE
        st = _fit_chain(ch, tol=tol_k, inward_px=SILHOUETTE_INWARD_PX if is_sil else 0.0,
                        hard=is_hard)
        for kk in fit_total:
            fit_total[kk] += st[kk]
        if is_hard:
            hard_fit["chains"] += 1
            hard_fit["line_segments"] += int(st.get("line_segments", 0))
            hard_fit["locked"] += int(st.get("locked", 0))
    clip_d = _silhouette_clip_d(chains)
    region_ds = {R: _region_path_d(region_loops, chains, R) for R in range(1, K + 1)}
    region_cmds = sum(d.count("C") for d in region_ds.values() if d)
    region_l_cmds = sum(d.count("L") for d in region_ds.values() if d)
    # ---- palette + optimal per-facet 2D gradients on unquantized source
    pal_hex: List[str] = []
    pal_slot: List[str] = []
    pal_rgb = np.zeros((max(1, len(palette)), 3), dtype=np.float64)
    for i, e in enumerate(palette):
        hx = str(e.get("hex", "#CCCCCC")).upper()
        if not hx.startswith("#"):
            hx = "#" + hx
        pal_hex.append(hx)
        pal_slot.append(str(e.get("slot", "primary")))
        r, g, b = sv._hex_rgb(hx)
        pal_rgb[i] = [r, g, b]
    if not pal_hex:
        pal_hex = ["#FF6F95"]
        pal_slot = ["primary"]
        pal_rgb = np.array([[255.0, 111.0, 149.0]])
    pal_lab = acg_color._lab_array(pal_rgb)
    src_rgb = env["inp_rgb"].astype(np.float32)
    facet_records: Dict[int, Dict[str, Any]] = {}
    for k in range(1, K + 1):
        mask = limg == k
        if mask.any():
            facet_records[k] = _fit_facet_gradient(
                mask, src_rgb, pal_lab, pal_hex, pal_slot, pal_rgb,
                weights=env["edge_weight"][mask])
    pal_area = np.zeros(len(pal_hex), dtype=np.float64)
    for rec in facet_records.values():
        pal_area[rec["pal_idx"]] += rec["area"]
    prim_idxs = [i for i, s in enumerate(pal_slot) if s == "primary"]
    if prim_idxs:
        base_idx = max(prim_idxs, key=lambda i: (pal_area[i], -i))
    else:
        base_idx = int(np.argmax(pal_area)) if len(pal_area) else 0
    base_hex = pal_hex[base_idx]
    base_slot = pal_slot[base_idx]
    digest = hashlib.sha1(f"{input_name}:{int(seed)}:{w}x{h}:artist".encode("utf-8")).hexdigest()[:6]
    uid = f"cela_{digest}"
    clip_id = f"{uid}_outer_clip"
    offsets = [j * 100.0 / (FACET_STOP_COUNT - 1) for j in range(FACET_STOP_COUNT)]
    grad_defs: List[str] = []
    facets_base_by_slot: Dict[str, List[str]] = defaultdict(list)
    facets_over_by_slot: Dict[str, List[str]] = defaultdict(list)
    n_linear = n_radial = 0
    layer2_alpha = 0.5

    def _grad_tag(gid: str, lay: Dict[str, Any], lay_rmse: float) -> str:
        slot = lay["slot"]
        base_hex_p = lay["base_hex"]
        kind = lay["kind"]
        ops = layer2_alpha if int(lay["layer"]) == 2 else None
        role_s = "source-fit" if int(lay["layer"]) == 1 else "layer2-blend"
        stops_xml = "".join(_stop_xml(off, col, slot, base_hex_p, opacity=ops, role=role_s)
                            for off, col in zip(offsets, lay["stops"]))
        if kind == "radial":
            return (f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" cx="{_fmt(lay["cx"])}" '
                    f'cy="{_fmt(lay["cy"])}" r="{_fmt(lay["r"])}" fx="{_fmt(lay["fx"])}" '
                    f'fy="{_fmt(lay["fy"])}" data-color-slot="{slot}" data-color-base="{base_hex_p}" '
                    f'data-gradient-layer="{lay["layer"]}" data-gradient-fit="artist-plane-radial" '
                    f'data-gradient-kind="radial" data-stop-count="{FACET_STOP_COUNT}" '
                    f'data-fit-rmse="{_fmt(lay_rmse)}">{stops_xml}</radialGradient>')
        return (f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{_fmt(lay["x1"])}" '
                f'y1="{_fmt(lay["y1"])}" x2="{_fmt(lay["x2"])}" y2="{_fmt(lay["y2"])}" '
                f'data-color-slot="{slot}" data-color-base="{base_hex_p}" '
                f'data-gradient-layer="{lay["layer"]}" data-gradient-fit="artist-plane-linear" '
                f'data-gradient-kind="linear" data-stop-count="{FACET_STOP_COUNT}" '
                f'data-fit-rmse="{_fmt(lay_rmse)}">{stops_xml}</linearGradient>')

    for k in sorted(facet_records, key=lambda kk: (-facet_records[kk]["area"], kk)):
        rec = facet_records[k]
        d = region_ds.get(k, "")
        if not d:
            continue
        for lay in rec["layers"]:
            li = int(lay["layer"])
            gid = f"{uid}_g{k}" if li == 1 else f"{uid}_g{k}b"
            grad_defs.append(_grad_tag(gid, lay, rec["rmse"]))
            if lay["kind"] == "radial":
                n_radial += 1
            else:
                n_linear += 1
            slot = lay["slot"]
            base_hex_p = lay["base_hex"]
            if li == 1:
                facets_base_by_slot[slot].append(
                    f'<path d="{d}" fill="url(#{gid})" fill-rule="evenodd" data-color-slot="{slot}" '
                    f'data-color-base="{base_hex_p}" data-facet-id="{k}" data-facet-area="{rec["area"]}" '
                    f'data-blend-role="artist-facet" data-blur="none" data-gradient-layer="1" '
                    f'data-gradient-kind="{lay["kind"]}" data-fit-rmse="{_fmt(rec["rmse"])}" '
                    f'data-stop-count="{FACET_STOP_COUNT}"/>')
            else:
                facets_over_by_slot[slot].append(
                    f'<path d="{d}" fill="url(#{gid})" fill-rule="evenodd" data-color-slot="{slot}" '
                    f'data-color-base="{base_hex_p}" data-facet-id="{k}" data-facet-area="{rec["area"]}" '
                    f'data-blend-role="artist-facet-overlay" data-blur="none" data-gradient-layer="2" '
                    f'data-gradient-kind="{lay["kind"]}" data-blend-alpha="{_fmt(layer2_alpha)}" '
                    f'data-fit-rmse="{_fmt(rec["rmse"])}" data-stop-count="{FACET_STOP_COUNT}"/>')
    rim_paths, rim_meta = _build_rim_layer(chains, env, pal_hex, pal_slot, pal_rgb, stroke_px=6.0)
    # R12 line layer: up to LINE_COLOR_GROUPS tone clusters, each a smooth C-curve path
    line_layers: List[Dict[str, Any]] = []
    line_colors: List[str] = []
    if env["line_px"] > 0:
        for _gi, (lmask, lrgb, lcnt) in enumerate(_line_color_clusters(env["rgb"], env["line"])):
            ld, lmeta = _vectorize_line_mask(lmask)
            if not ld:
                continue
            _ink = np.asarray(lrgb, dtype=np.float64) * LINE_INK_DARKEN
            lhex = sv._rgb_hex(int(np.clip(round(float(_ink[0])), 0, 255)),
                               int(np.clip(round(float(_ink[1])), 0, 255)),
                               int(np.clip(round(float(_ink[2])), 0, 255)))
            line_colors.append(lhex)
            line_layers.append({"d": ld, "hex": lhex, "pixels": int(lcnt), "meta": lmeta})
    line_paths = len(line_layers)
    line_meta: Dict[str, Any] = {
        "line_contours": 0, "line_curve_segments": 0, "line_straight_segments": 0,
        "line_subpaths": 0, "line_smooth_method": "subpixel-gauss-taubin-schneider",
        "line_color_groups": line_paths, "line_smooth_sigma": LINE_SMOOTH_SIGMA,
        "line_taubin_rounds": LINE_TAUBIN_ROUNDS, "line_bezier_tolerance": LINE_BEZIER_TOLERANCE}
    for _ll in line_layers:
        for _mk in ("line_contours", "line_curve_segments", "line_straight_segments", "line_subpaths"):
            line_meta[_mk] += int(_ll["meta"].get(_mk, 0))
    # QA path budget (max 160): 2 facet layers + rim + line + clip/base + alpha ramps
    alpha_max_total = max(0, min(18, 159 - (2 * K + int(rim_meta["rim_paths"]) + line_paths + 2)))
    subfaces = _extract_subfaces(facet_records, src_rgb, fg, env["line"], fg_area,
                                 pal_lab, pal_hex, pal_slot, max_total=alpha_max_total)
    alpha_defs, alpha_paths, alpha_meta = _subface_parts(subfaces, uid)
    all_slot_keys = set(facets_base_by_slot) | set(facets_over_by_slot)
    slots_present = [s for s in SLOT_ORDER if s in all_slot_keys] + \
        [s for s in all_slot_keys if s not in SLOT_ORDER]
    facet_groups = "".join(
        f'<g data-color-slot="{slot}" data-color-layer="1" data-gradient-layer="1" '
        f'data-blend-role="artist-facet-group">{"".join(facets_base_by_slot[slot])}</g>'
        for slot in slots_present if facets_base_by_slot.get(slot))
    facet_groups += "".join(
        f'<g data-color-slot="{slot}" data-color-layer="2" data-gradient-layer="2" '
        f'data-blend-role="artist-facet-overlay-group">{"".join(facets_over_by_slot[slot])}</g>'
        for slot in slots_present if facets_over_by_slot.get(slot))
    defs_parts = [f'<clipPath id="{clip_id}" clipPathUnits="userSpaceOnUse">'
                  f'<path d="{clip_d}" clip-rule="evenodd"/></clipPath>'] + grad_defs + alpha_defs
    layers = [
        f'<g data-layer="base-silhouette" data-color-slot="{base_slot}" clip-path="url(#{clip_id})">'
        f'<path d="{clip_d}" fill="{base_hex}" fill-rule="evenodd" data-color-slot="{base_slot}" '
        f'data-color-base="{base_hex}" data-layer-role="seamless-base" data-blur="none"/></g>',
        f'<g data-layer="artist-structure-facets" data-blur="none" data-blend-role="artist-facet-backbone" '
        f'clip-path="url(#{clip_id})">{facet_groups}</g>',
    ]
    if alpha_paths:
        layers.append(
            f'<g data-blend-group="artist-alpha-subfaces" data-layer="vector-feather-subfaces" '
            f'data-feather-method="vector-alpha-ramp" data-alpha-stops="{ALPHA_STOPS_TOKEN}" data-blur="none" '
            f'clip-path="url(#{clip_id})">{"".join(alpha_paths)}</g>')
    if rim_paths:
        layers.append(
            f'<g data-blend-group="artist-rim-strokes" data-layer="crisp-rim-stroke" '
            f'data-rim-stroke-px="{_fmt(rim_meta["rim_stroke_px"])}" data-blur="none" '
            f'clip-path="url(#{clip_id})">{"".join(rim_paths)}</g>')
    if line_layers:
        _line_path_tags = "".join(
            f'<path d="{ll["d"]}" fill="{ll["hex"]}" fill-rule="evenodd" '
            f'data-color-slot="line" data-color-base="{ll["hex"]}" data-blend-role="crisp-line" '
            f'data-line-source="separated-structure" data-line-tone-group="{gi}" '
            f'data-line-smooth="subpixel-gauss-taubin-schneider" data-blur="none"/>'
            for gi, ll in enumerate(line_layers))
        layers.append(
            f'<g data-color-slot="line" data-color-layer="1" data-blend-role="crisp-line-top" data-blur="none" '
            f'data-line-color-groups="{line_paths}" clip-path="url(#{clip_id})">{_line_path_tags}</g>')
    out = (f'<svg xmlns="{sv.SVG_NS}" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
           f'<defs>{"".join(defs_parts)}</defs>{"".join(layers)}</svg>')
    total_paths = len(re.findall(r'<path\b', out, flags=re.I))
    color_count = len(sv.extract_layer_colors(out))
    rmse_vals = [float(r["rmse"]) for r in facet_records.values()]
    stats: Dict[str, Any] = {
        "applied": True, "version": ARTIST_VERSION, "uid": uid, "outer_clip_id": clip_id,
        "facet_count": K, "speckle_facets": speckle_facets,
        "facet_areas": sorted((int(r["area"]) for r in facet_records.values()), reverse=True),
        "min_facet_area": float(sizes.min()) if len(sizes) else 0.0,
        "smallest_facet_area": int(sizes.min()) if len(sizes) else 0,
        "max_facet_area": int(sizes.max()) if len(sizes) else 0,
        "min_area_rule": min_a, "initial_seed_count": int(seg_info["seed_count"]),
        "initial_K": int(rag_info["initial_K"]), "rag_merges": int(rag_info["merges"]),
        "rag": rag_info, "segmentation": seg_info,
        "gradient_count": len(grad_defs), "linear_gradients": n_linear, "radial_gradients": n_radial,
        "facet_gradient_layers": 2, "layer2_alpha": layer2_alpha,
        "alpha_gradient_count": len(alpha_defs), "alpha_ramp_paths": len(alpha_paths),
        "subfaces": alpha_meta,
        "alpha_ramp": {"opacities": list(ALPHA_SUBFACE_OPACITIES), "offsets": list(ALPHA_SUBFACE_OFFSETS),
                       "stops_token": ALPHA_STOPS_TOKEN},
        "line_paths": line_paths, "line_colors": line_colors,
        "line_color_groups": int(line_paths), "line_pixels": int(env["line_px"]),
        "line_fraction": round(float(env["line_fraction"]), 5), "line_color": env["line_hex"],
        "line_stats": dict(env.get("line_stats") or {}),
        "line_components": int((env.get("line_stats") or {}).get("line_components", 0)),
        "line_fragments_r11": int((env.get("line_stats") or {}).get("line_fragments_r11", 0)),
        "line_bridged_px": int((env.get("line_stats") or {}).get("bridged_px", 0)),
        "line_meta": dict(line_meta),
        "line_curve_segments": int(line_meta.get("line_curve_segments", 0)),
        "line_contours": int(line_meta.get("line_contours", 0)),
        "line_smooth_method": str(line_meta.get("line_smooth_method", "")),
        "hard_facet_edges": int(len(hard_pair_set)),
        "hard_facet_polygon_edges": int(sum(1 for p in hard_pair_set
                                            if hard_pairs_info[p]["reason"] == "polygon-edge")),
        "hard_facet_chains": int(hard_fit["chains"]),
        "hard_facet_line_segments": int(hard_fit["line_segments"]),
        "hard_facet_locked": int(hard_fit["locked"]),
        "hard_facet_line_cmds": int(region_l_cmds),
        "hard_facet_corner_deg": HARD_FACET_CORNER_DEG,
        "facet_budget": {"base": FACET_BUDGET_BASE, "min": FACET_BUDGET_MIN,
                         "max": FACET_BUDGET_MAX,
                         "effective": int(rag_info.get("budget_effective", FACET_BUDGET_BASE)),
                         "hidden_poly_facets": int(rag_info.get("hidden_poly_facets", 0))},
        "rim_paths": int(rim_meta["rim_paths"]), "rim_colors": rim_meta["rim_colors"],
        "rim_stroke_px": rim_meta["rim_stroke_px"], "rim_samples": int(rim_meta["rim_samples"]),
        "blur_filters": 0, "feGaussianBlur_count": 0,
        "shared_chains": len(chains), "shared_edges": len(edges), "junctions": len(junctions),
        "locked_corners": int(fit_total["corners"]), "taubin_rounds": TAUBIN_ROUNDS,
        "taubin": {"rounds": TAUBIN_ROUNDS, "lambda": TAUBIN_LAMBDA, "mu": TAUBIN_MU},
        "bezier_tolerance": BEZIER_TOLERANCE, "silhouette_tolerance": SILHOUETTE_BEZIER_TOLERANCE,
        "bezier_segments": int(region_cmds),
        "bezier_control_points": int(region_cmds * 3),
        "total_bezier_segments": int(fit_total["segments"]),
        "total_control_points": int(fit_total["control_points"]),
        "resampled_vertices": int(fit_total["resampled_vertices"]),
        "used_slots": slots_present, "base_color": base_hex,
        "facet_rmse_mean": round(sum(rmse_vals) / max(len(rmse_vals), 1), 3),
        "paths": total_paths, "color_count": color_count, "bytes": len(out.encode("utf-8")),
    }
    out = sv._set_root_attrs(out, {
        "data-blend-mode": "artist", "data-artist-version": ARTIST_VERSION,
        "data-artist-revision": ARTIST_REVISION,
        "data-outer-clip": clip_id, "data-clipped-interior": "1",
        "data-line-components": str(int((env.get("line_stats") or {}).get("line_components", 0))),
        "data-line-fragments-r11": str(int((env.get("line_stats") or {}).get("line_fragments_r11", 0))),
        "data-line-smooth": str(line_meta.get("line_smooth_method", "")),
        "data-line-curve-segments": str(int(line_meta.get("line_curve_segments", 0))),
        "data-hard-facet-edges": str(int(len(hard_pair_set))),
        "data-hard-facet-chains": str(int(hard_fit["chains"])),
        "data-hard-facet-line-segments": str(int(hard_fit["line_segments"])),
        "data-hard-facet-corner-deg": _fmt(HARD_FACET_CORNER_DEG),
        "data-facet-budget": str(int(rag_info.get("budget_effective", FACET_BUDGET_BASE))),
        "data-blur-filter-count": "0", "data-line-blurred": "0",
        "data-facet-count": str(K), "data-speckle-facets": str(speckle_facets),
        "data-min-facet-area": _fmt(sizes.min() if len(sizes) else 0),
        "data-seed-count": str(seg_info["seed_count"]),
        "data-rag-merges": str(rag_info["merges"]),
        "data-gradient-count": str(len(grad_defs)),
        "data-facet-gradient-layers": "2", "data-layer2-alpha": _fmt(layer2_alpha),
        "data-linear-gradients": str(n_linear), "data-radial-gradients": str(n_radial),
        "data-alpha-ramp-gradients": str(len(alpha_defs)),
        "data-alpha-ramp-paths": str(len(alpha_paths)),
        "data-subface-count": str(len(alpha_paths)),
        "data-line-path-count": str(line_paths),
        "data-rim-paths": str(rim_meta["rim_paths"]),
        "data-rim-stroke-px": _fmt(rim_meta["rim_stroke_px"]),
        "data-shared-topology": "1", "data-shared-chains": str(len(chains)),
        "data-shared-edges": str(len(edges)), "data-junctions": str(len(junctions)),
        "data-locked-corners": str(fit_total["corners"]),
        "data-taubin-rounds": str(TAUBIN_ROUNDS),
        "data-bezier-tolerance": _fmt(BEZIER_TOLERANCE),
        "data-bezier-segments": str(region_cmds),
        "data-bezier-control-points": str(region_cmds * 3),
        "data-path-count": str(total_paths), "data-color-count": str(color_count),
    })
    return out, stats
