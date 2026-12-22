#!/usr/bin/env python3
"""
Artboard V2.3.1 (R15) — Real-Alpha SDF, Per-Glyph & Multi-Candidate Collision Engine
====================================================================================
General, parameterized 2D placement and final-composite measurement engine for
foreground props / stickers / character cutouts around stylized titles or hosts.

R15 Upgrades (addressing R14 External Audit P0/P1/P2):
1. Per-glyph masks & enclosed counter (字腔) extraction: reports worst-glyph
   overlap and enclosed counter occlusion in addition to global face overlap.
2. Exact pixel-level inter-prop collision + contour-to-contour minimum distance
   (fixing centroid-only blindness on slender ribbons, hollow rings, eccentric props).
3. Multi-candidate joint evaluation (`solve_fg_placement_candidates`): compares
   clean zero-props, zero-overlap exterior kiss, reduced-prop, and reordered
   multi-prop candidates with explicit selection & rejection reasons.
4. Same-coordinate final-composite measurement (`measure_final_composite_masks`):
   strictly separates `measured`, `proxy_test`, `not_applicable`, and `unknown`
   (unannotated face protection NEVER defaults to 0 px).
5. Backward-compatible `solve_fg_placement` API for existing R14 callers/tests.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import cv2
import numpy as np
from PIL import Image, ImageDraw

try:
    if __package__:
        from . import _evidence_schema as _es
    else:
        import _evidence_schema as _es
except Exception:
    _es = None


def mask_from_alpha(
    source: Union[str, Path, Image.Image, np.ndarray],
    alpha_thresh: int = 16,
) -> np.ndarray:
    """Return a boolean 2D mask (H, W) of non-transparent pixels."""
    if isinstance(source, np.ndarray):
        arr = source
        if arr.ndim == 2:
            return arr >= alpha_thresh
        if arr.ndim == 3 and arr.shape[2] >= 4:
            return arr[:, :, 3] >= alpha_thresh
        gray = arr[:, :, :3].mean(axis=2)
        return gray < (255 - alpha_thresh)
    if isinstance(source, (str, Path)):
        im = Image.open(source).convert("RGBA")
    else:
        im = source.convert("RGBA")
    alpha = np.asarray(im.getchannel("A"), dtype=np.uint8)
    return alpha >= alpha_thresh


def tight_crop_mask(mask: np.ndarray) -> Tuple[np.ndarray, Tuple[int, int, int, int]]:
    """Crop boolean mask to its tight non-zero bbox (x0, y0, x1, y1)."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return np.zeros((1, 1), dtype=bool), (0, 0, 1, 1)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    return mask[y0:y1, x0:x1].copy(), (x0, y0, x1, y1)


def extract_counter_mask(mask: np.ndarray) -> np.ndarray:
    """Extract enclosed interior holes/counters (字腔) of a boolean mask via border floodfill."""
    h, w = mask.shape
    if h < 3 or w < 3 or not mask.any():
        return np.zeros((h, w), dtype=bool)
    # Pad by 1px of background so border-touching background is connected
    inv = np.pad((~mask).astype(np.uint8), ((1, 1), (1, 1)), mode="constant", constant_values=1)
    ff = inv.copy()
    ff_mask = np.zeros((h + 4, w + 4), dtype=np.uint8)
    cv2.floodFill(ff, ff_mask, (0, 0), 2)
    # Pixels still equal to 1 inside original region are enclosed holes/counters
    enclosed = ff[1:-1, 1:-1] == 1
    return enclosed


def extract_prop_contour(mask: np.ndarray) -> Dict[str, object]:
    """Extract tight mask, alpha bbox, OBB (minAreaRect), and contour polygon."""
    cropped, bbox = tight_crop_mask(mask)
    u8 = (cropped.astype(np.uint8) * 255)
    contours, _ = cv2.findContours(u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        all_pts = np.vstack(contours)
        rect = cv2.minAreaRect(all_pts)
        obb_pts = cv2.boxPoints(rect).tolist()
        hull = cv2.convexHull(all_pts).reshape(-1, 2).tolist()
    else:
        h, w = cropped.shape
        obb_pts = [[0, 0], [w, 0], [w, h], [0, h]]
        hull = obb_pts
    fill_ratio = float(cropped.mean()) if cropped.size else 0.0
    return {
        "mask": cropped,
        "bbox": bbox,
        "w": int(cropped.shape[1]),
        "h": int(cropped.shape[0]),
        "obb": obb_pts,
        "hull": hull,
        "fill_ratio": round(fill_ratio, 4),
    }


def build_host_zones(
    host_mask: np.ndarray,
    core_erode_frac: float = 0.30,
    edge_dilate_px: int = 6,
    face_avoid_boxes: Optional[Sequence[Tuple[float, float, float, float]]] = None,
    face_protect_mask: Optional[np.ndarray] = None,
) -> Dict[str, np.ndarray]:
    """Compute exact 2D SDF, interior core proxy zone, enclosed counters, and edge band."""
    h, w = host_mask.shape
    m_u8 = host_mask.astype(np.uint8)
    inv_u8 = (~host_mask).astype(np.uint8)

    dist_in = cv2.distanceTransform(m_u8, cv2.DIST_L2, 5)
    dist_out = cv2.distanceTransform(inv_u8, cv2.DIST_L2, 5)
    sdf = dist_out - dist_in  # <0 inside, 0 boundary, >0 outside

    max_in = float(dist_in.max()) if dist_in.size else 0.0
    core_thresh = max(1.8, max_in * float(core_erode_frac))
    core_mask = dist_in >= core_thresh

    counter_mask = extract_counter_mask(host_mask)

    edge_band = (
        (host_mask & (~core_mask))
        | ((~host_mask) & (dist_out <= max(2.0, float(edge_dilate_px))))
    )

    face_mask = np.zeros((h, w), dtype=bool)
    if face_protect_mask is not None and face_protect_mask.shape == (h, w):
        face_mask |= face_protect_mask.astype(bool)
    if face_avoid_boxes:
        for bx0, by0, bx1, by1 in face_avoid_boxes:
            ix0 = max(0, int(math.floor(bx0)))
            iy0 = max(0, int(math.floor(by0)))
            ix1 = min(w, int(math.ceil(bx1)))
            iy1 = min(h, int(math.ceil(by1)))
            if ix1 > ix0 and iy1 > iy0:
                face_mask[iy0:iy1, ix0:ix1] = True

    return {
        "host_mask": host_mask,
        "dist_in": dist_in,
        "dist_out": dist_out,
        "sdf": sdf,
        "core_mask": core_mask,
        "counter_mask": counter_mask,
        "edge_band": edge_band,
        "face_mask": face_mask,
    }


def transform_prop_mask(
    prop_mask: np.ndarray,
    target_w: float,
    rot_deg: float = 0.0,
    flip_x: bool = False,
) -> np.ndarray:
    """Scale, optionally mirror, and rotate a tight boolean prop mask."""
    cropped, _ = tight_crop_mask(prop_mask)
    if flip_x:
        cropped = cropped[:, ::-1]
    ph, pw = cropped.shape
    scale = max(1e-3, float(target_w) / max(float(pw), 1.0))
    nw = max(2, int(round(pw * scale)))
    nh = max(2, int(round(ph * scale)))
    u8 = cv2.resize((cropped.astype(np.uint8) * 255), (nw, nh), interpolation=cv2.INTER_AREA)
    if abs(rot_deg) > 0.25:
        rad = math.radians(-rot_deg)
        ca, sa = abs(math.cos(rad)), abs(math.sin(rad))
        rw = max(2, int(math.ceil(nw * ca + nh * sa)))
        rh = max(2, int(math.ceil(nw * sa + nh * ca)))
        M = cv2.getRotationMatrix2D((nw * 0.5, nh * 0.5), -rot_deg, 1.0)
        M[0, 2] += (rw - nw) * 0.5
        M[1, 2] += (rh - nh) * 0.5
        u8 = cv2.warpAffine(u8, M, (rw, rh), flags=cv2.INTER_LINEAR, borderValue=0)
    return u8 >= 96


def _paste_overlap_stats(
    pmask: np.ndarray,
    cx: float,
    cy: float,
    zones: Dict[str, np.ndarray],
    occupied: np.ndarray,
    occ_dist: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Evaluate exact pixel overlaps and real contour distance of `pmask` centered at `(cx, cy)`."""
    H, W = zones["host_mask"].shape
    ph, pw = pmask.shape
    x0 = int(round(cx - pw * 0.5))
    y0 = int(round(cy - ph * 0.5))
    x1 = x0 + pw
    y1 = y0 + ph

    ix0, iy0 = max(0, x0), max(0, y0)
    ix1, iy1 = min(W, x1), min(H, y1)
    p_area = int(pmask.sum())
    if p_area <= 0 or ix1 <= ix0 or iy1 <= iy0:
        return {
            "host_ov_px": 0, "core_ov_px": 0, "counter_ov_px": 0, "edge_ov_px": 0,
            "face_ov_px": 0, "prop_ov_px": 0, "min_prop_dist_px": 999.0,
            "in_bounds_frac": 0.0, "oob_px": p_area, "p_area": max(1, p_area),
            "bbox": (x0, y0, x1, y1),
        }

    sub_p = pmask[iy0 - y0:iy1 - y0, ix0 - x0:ix1 - x0]
    in_px = int(sub_p.sum())
    host_ov = int(np.count_nonzero(sub_p & zones["host_mask"][iy0:iy1, ix0:ix1]))
    core_ov = int(np.count_nonzero(sub_p & zones["core_mask"][iy0:iy1, ix0:ix1]))
    counter_ov = int(np.count_nonzero(sub_p & zones["counter_mask"][iy0:iy1, ix0:ix1]))
    edge_ov = int(np.count_nonzero(sub_p & zones["edge_band"][iy0:iy1, ix0:ix1]))
    face_ov = int(np.count_nonzero(sub_p & zones["face_mask"][iy0:iy1, ix0:ix1]))
    prop_ov = int(np.count_nonzero(sub_p & occupied[iy0:iy1, ix0:ix1]))

    min_prop_dist = 999.0
    if occ_dist is not None and in_px > 0:
        min_prop_dist = float(occ_dist[iy0:iy1, ix0:ix1][sub_p].min())

    return {
        "host_ov_px": host_ov,
        "core_ov_px": core_ov,
        "counter_ov_px": counter_ov,
        "edge_ov_px": edge_ov,
        "face_ov_px": face_ov,
        "prop_ov_px": prop_ov,
        "min_prop_dist_px": min_prop_dist,
        "in_bounds_frac": in_px / float(p_area),
        "oob_px": max(0, p_area - in_px),
        "p_area": p_area,
        "bbox": (x0, y0, x1, y1),
    }


def _anchor_ray(anchor: str, tx0: float, ty0: float, tx1: float, ty1: float) -> Tuple[float, float, float, float]:
    """Return (origin_x, origin_y, out_dx, out_dy) on the host bbox perimeter."""
    cx, cy = (tx0 + tx1) * 0.5, (ty0 + ty1) * 0.5
    s2 = 1.0 / math.sqrt(2.0)
    mapping = {
        "tl": (tx0, ty0, -s2, -s2),
        "tr": (tx1, ty0, s2, -s2),
        "bl": (tx0, ty1, -s2, s2),
        "br": (tx1, ty1, s2, s2),
        "left": (tx0, cy, -1.0, 0.0),
        "right": (tx1, cy, 1.0, 0.0),
        "top": (cx, ty0, 0.0, -1.0),
        "bottom": (cx, ty1, 0.0, 1.0),
    }
    return mapping.get(anchor, mapping["tl"])


def _evaluate_per_glyph(
    glyph_masks: Optional[Sequence[Dict[str, Any]]],
    fg_union: np.ndarray,
    zones: Dict[str, np.ndarray],
) -> Tuple[List[Dict[str, Any]], float, Optional[int], Optional[str]]:
    """Compute per-glyph face, core-proxy, and counter overlap metrics."""
    if not glyph_masks:
        return [], 0.0, None, None
    out: List[Dict[str, Any]] = []
    worst_ov = 0.0
    worst_idx: Optional[int] = None
    worst_ch: Optional[str] = None
    for g in glyph_masks:
        gmask = g["mask"].astype(bool)
        garea = int(gmask.sum())
        if garea <= 0:
            continue
        gov = int(np.count_nonzero(gmask & fg_union))
        gcore = gmask & zones["core_mask"]
        gcore_area = int(gcore.sum())
        gcore_ov = int(np.count_nonzero(gcore & fg_union))
        gcnt = extract_counter_mask(gmask)
        gcnt_area = int(gcnt.sum())
        gcnt_ov = int(np.count_nonzero(gcnt & fg_union))
        ov_r = gov / float(garea)
        core_r = (gcore_ov / float(gcore_area)) if gcore_area > 0 else 0.0
        cnt_r = (gcnt_ov / float(gcnt_area)) if gcnt_area > 0 else 0.0
        idx = int(g.get("index", len(out)))
        ch = str(g.get("char", ""))
        out.append({
            "index": idx,
            "char": ch,
            "area_px": garea,
            "overlap_px": gov,
            "overlap_ratio": round(ov_r, 4),
            "core_area_px": gcore_area,
            "core_overlap_px": gcore_ov,
            "core_overlap_ratio": round(core_r, 4),
            "counter_area_px": gcnt_area,
            "counter_overlap_px": gcnt_ov,
            "counter_overlap_ratio": round(cnt_r, 4),
        })
        if ov_r > worst_ov or worst_idx is None:
            worst_ov = ov_r
            worst_idx = idx
            worst_ch = ch
    return out, round(worst_ov, 4), worst_idx, worst_ch


def _solve_single_sequence(
    host_mask: np.ndarray,
    zones: Dict[str, np.ndarray],
    prop_specs: Sequence[Dict[str, Any]],
    *,
    target_total_overlap: Tuple[float, float],
    max_core_overlap: float,
    zero_overlap_mode: bool = False,
    glyph_masks: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Internal solver for one ordered prop sequence (either kiss-overlap or zero-overlap)."""
    H, W = host_mask.shape
    host_area = int(host_mask.sum())
    _, (tx0, ty0, tx1, ty1) = tight_crop_mask(host_mask)
    tw, th = max(1, tx1 - tx0), max(1, ty1 - ty0)

    occupied = np.zeros((H, W), dtype=bool)
    occ_dist: Optional[np.ndarray] = None
    placed_centers: List[Tuple[float, float, float]] = []
    union_fg_mask = np.zeros((H, W), dtype=bool)
    union_fg_on_host = np.zeros((H, W), dtype=bool)
    placements: List[Dict[str, Any]] = []
    total_prop_prop_ov_px = 0
    total_oob_px = 0

    n_props = max(1, len(prop_specs))
    mid_total = 0.0 if zero_overlap_mode else 0.5 * (target_total_overlap[0] + target_total_overlap[1])
    default_anchors = ["tl", "br", "tr", "bl", "left", "right"]

    for idx, spec in enumerate(prop_specs):
        pid = str(spec.get("id", f"prop_{idx}"))
        raw_mask = spec["mask"]
        target_w = float(spec.get("target_w", max(20.0, tw * 0.28)))
        rot = float(spec.get("rot", 0.0))
        flip_x = bool(spec.get("flip_x", False))
        pref_anchor = spec.get("anchor")
        if zero_overlap_mode:
            target_r = 0.0
        else:
            target_r = float(spec.get("target_ratio", mid_total / n_props))
            target_r = max(0.0, min(0.11, target_r))

        pmask = transform_prop_mask(raw_mask, target_w=target_w, rot_deg=rot, flip_x=flip_x)
        ph, pw = pmask.shape
        radius = 0.5 * math.hypot(pw, ph)

        cand_anchors = [str(pref_anchor)] if pref_anchor else list(default_anchors)
        if pref_anchor:
            for a in default_anchors:
                if a != pref_anchor:
                    cand_anchors.append(a)

        best_score = float("inf")
        best_cand = None

        def _score_candidate(cx: float, cy: float, st: Dict[str, Any], a_idx: int) -> float:
            ov_r = st["host_ov_px"] / float(host_area)
            core_r = st["core_ov_px"] / float(host_area)
            counter_r = st["counter_ov_px"] / float(max(1, int(zones["counter_mask"].sum()))) if zones["counter_mask"].any() else 0.0
            edge_frac = st["edge_ov_px"] / float(st["p_area"])
            prop_col = st["prop_ov_px"] / float(st["p_area"])
            oob = max(0.0, 0.92 - st["in_bounds_frac"])

            bx0, by0 = max(tx0, cx - pw * 0.5), max(ty0, cy - ph * 0.5)
            bx1, by1 = min(tx1, cx + pw * 0.5), min(ty1, cy + ph * 0.5)
            bbox_ov_r = (max(0.0, bx1 - bx0) * max(0.0, by1 - by0)) / float(tw * th)

            if zero_overlap_mode:
                # Strongly penalize ANY overlap on host glyphs, reward staying close to exterior edge band
                loss = ov_r * 160.0 + core_r * 240.0 + counter_r * 120.0
                # Mild attraction to exterior edge band (near host without touching)
                loss -= edge_frac * 2.2
            else:
                loss = abs(ov_r - target_r) * 14.0
                if target_r > 0.01 and ov_r < 0.025:
                    loss += (0.025 - ov_r) * 36.0
                if bbox_ov_r > 0.13:
                    loss += (bbox_ov_r - 0.13) * 18.0
                if core_r > max_core_overlap * 0.55:
                    loss += (core_r - max_core_overlap * 0.55) * 42.0
                loss += counter_r * 28.0
                loss -= edge_frac * 1.4

            if st["face_ov_px"] > 0:
                loss += 120.0 + (st["face_ov_px"] / float(st["p_area"])) * 240.0
            # Real contour-to-contour collision penalty (not just centroid distance!)
            if st["prop_ov_px"] > 0:
                loss += 45.0 + prop_col * 80.0
            elif st["min_prop_dist_px"] < 8.0:
                loss += (8.0 - st["min_prop_dist_px"]) * 1.8
            for pcx, pcy, prad in placed_centers:
                sep = math.hypot(cx - pcx, cy - pcy)
                min_sep = 1.08 * (radius + prad)
                if sep < min_sep:
                    loss += ((min_sep - sep) / max(1.0, min_sep)) * 24.0
            loss += oob * 28.0
            if a_idx > 0:
                loss += 0.35 * a_idx
            return loss

        norm_lo = 0.25 * radius if zero_overlap_mode else -0.22 * radius
        norm_hi = 1.35 * radius if zero_overlap_mode else 0.92 * radius
        norm_vals = np.linspace(norm_lo, norm_hi, 19)
        tan_vals = np.linspace(-0.22 * max(tw, th), 0.22 * max(tw, th), 7)

        for a_idx, anc in enumerate(cand_anchors):
            ox, oy, dx, dy = _anchor_ray(anc, tx0, ty0, tx1, ty1)
            tx_vec, ty_vec = -dy, dx
            for dn in norm_vals:
                for dt in tan_vals:
                    cx = ox + dx * dn + tx_vec * dt
                    cy = oy + dy * dn + ty_vec * dt
                    st = _paste_overlap_stats(pmask, cx, cy, zones, occupied, occ_dist)
                    loss = _score_candidate(cx, cy, st, a_idx)
                    if loss < best_score:
                        best_score = loss
                        best_cand = (anc, cx, cy, st, a_idx)
            if (
                a_idx == 0
                and best_cand is not None
                and best_cand[3]["face_ov_px"] == 0
                and best_cand[3]["prop_ov_px"] == 0
                and best_score < (0.8 if zero_overlap_mode else 1.2)
            ):
                break

        if best_cand is not None:
            anc, bcx, bcy, _, b_aidx = best_cand
            step = max(2.0, radius * 0.06)
            for ddx in (-step, -step * 0.5, 0.0, step * 0.5, step):
                for ddy in (-step, -step * 0.5, 0.0, step * 0.5, step):
                    cx, cy = bcx + ddx, bcy + ddy
                    st = _paste_overlap_stats(pmask, cx, cy, zones, occupied, occ_dist)
                    loss = _score_candidate(cx, cy, st, b_aidx)
                    if loss < best_score:
                        best_score = loss
                        best_cand = (anc, cx, cy, st, b_aidx)

        anc, cx, cy, st, _ = best_cand
        placed_centers.append((cx, cy, radius))
        total_prop_prop_ov_px += int(st["prop_ov_px"])
        total_oob_px += int(st["oob_px"])

        x0 = int(round(cx - pw * 0.5))
        y0 = int(round(cy - ph * 0.5))
        ix0, iy0 = max(0, x0), max(0, y0)
        ix1, iy1 = min(W, x0 + pw), min(H, y0 + ph)
        if ix1 > ix0 and iy1 > iy0:
            sub_p = pmask[iy0 - y0:iy1 - y0, ix0 - x0:ix1 - x0]
            occupied[iy0:iy1, ix0:ix1] |= sub_p
            union_fg_mask[iy0:iy1, ix0:ix1] |= sub_p
            union_fg_on_host[iy0:iy1, ix0:ix1] |= (sub_p & host_mask[iy0:iy1, ix0:ix1])
            occ_dist = cv2.distanceTransform((~occupied).astype(np.uint8), cv2.DIST_L2, 5)

        placements.append({
            "id": pid,
            "anchor": anc,
            "cx": round(float(cx), 2),
            "cy": round(float(cy), 2),
            "rot": round(float(rot), 2),
            "flip_x": flip_x,
            "width": pw,
            "height": ph,
            "bbox": (x0, y0, x0 + pw, y0 + ph),
            "real_overlap_ratio": round(st["host_ov_px"] / float(host_area), 4),
            "core_overlap_ratio": round(st["core_ov_px"] / float(host_area), 4),
            "counter_overlap_px": int(st["counter_ov_px"]),
            "face_overlap_px": int(st["face_ov_px"]),
            "prop_overlap_px": int(st["prop_ov_px"]),
            "min_prop_dist_px": round(float(st["min_prop_dist_px"]), 2) if st["min_prop_dist_px"] < 900 else None,
            "in_bounds_frac": round(st["in_bounds_frac"], 4),
            "oob_px": int(st["oob_px"]),
            "_mask": pmask,
        })

    union_ov = float(np.count_nonzero(union_fg_on_host)) / float(host_area)
    core_area = int(zones["core_mask"].sum())
    union_core_on_host = float(np.count_nonzero(union_fg_on_host & zones["core_mask"])) / float(host_area)
    union_core_on_core = (
        float(np.count_nonzero(union_fg_on_host & zones["core_mask"])) / float(core_area)
        if core_area > 0 else 0.0
    )
    counter_area = int(zones["counter_mask"].sum())
    union_counter = (
        float(np.count_nonzero(union_fg_mask & zones["counter_mask"])) / float(counter_area)
        if counter_area > 0 else 0.0
    )
    face_total = sum(int(p["face_overlap_px"]) for p in placements)
    per_glyph, worst_g_ov, worst_g_idx, worst_g_ch = _evaluate_per_glyph(glyph_masks, union_fg_mask, zones)

    return {
        "placements": placements,
        "union_overlap_ratio": round(union_ov, 4),
        "core_overlap_ratio": round(union_core_on_host, 4),
        "core_overlap_ratio_of_core": round(union_core_on_core, 4),
        "counter_overlap_ratio": round(union_counter, 4),
        "face_overlap_px": face_total,
        "prop_prop_overlap_px": total_prop_prop_ov_px,
        "oob_px": total_oob_px,
        "per_glyph": per_glyph,
        "worst_glyph_overlap_ratio": worst_g_ov,
        "worst_glyph_index": worst_g_idx,
        "worst_glyph_char": worst_g_ch,
        "host_area_px": host_area,
        "core_area_px": core_area,
        "counter_area_px": counter_area,
        "host_bbox": (tx0, ty0, tx1, ty1),
        "zones": zones,
    }


def solve_fg_placement_candidates(
    host_mask: np.ndarray,
    prop_specs: Sequence[Dict[str, Any]],
    *,
    target_total_overlap: Tuple[float, float] = (0.0, 0.18),
    max_core_overlap: float = 0.048,
    max_worst_glyph_overlap: float = 0.30,
    face_avoid_boxes: Optional[Sequence[Tuple[float, float, float, float]]] = None,
    face_protect_mask: Optional[np.ndarray] = None,
    has_character: bool = True,
    glyph_masks: Optional[Sequence[Dict[str, Any]]] = None,
    core_erode_frac: float = 0.30,
    edge_dilate_px: int = 6,
    allow_zero_props: bool = True,
    allow_zero_overlap: bool = True,
    allow_prop_reduction: bool = True,
    prefer_clean: bool = False,
) -> Dict[str, Any]:
    """Generate and rank multiple interpretable foreground placement candidates.

    Evaluates:
      1. `zero_props` (clean title, 0 props, 0% overlap)
      2. `zero_overlap_exterior` (all props placed near perimeter without overlapping glyph faces)
      3. `reduced_single_prop` (best single prop when >=2 props provided)
      4. `full_props_fwd` (all props in original order)
      5. `full_props_rev` (all props in reversed order to avoid greedy first-prop anchor bias)
    """
    H, W = host_mask.shape
    host_area = int(host_mask.sum())
    has_face_annotation = bool(face_avoid_boxes) or (face_protect_mask is not None and bool(face_protect_mask.any()))
    face_status = "not_applicable" if not has_character else ("measured" if has_face_annotation else "unknown")

    if host_area <= 0:
        return {
            "selected_candidate_id": "zero_props",
            "selection_reason": "empty_host_mask",
            "face_overlap_status": face_status,
            "candidates": [],
            "selected": {
                "placements": [], "union_overlap_ratio": 0.0, "core_overlap_ratio": 0.0,
                "face_overlap_px": 0 if face_status == "measured" else None,
                "host_area_px": 0,
            },
        }

    zones = build_host_zones(
        host_mask,
        core_erode_frac=core_erode_frac,
        edge_dilate_px=edge_dilate_px,
        face_avoid_boxes=face_avoid_boxes,
        face_protect_mask=face_protect_mask,
    )

    candidate_runs: List[Tuple[str, str, Dict[str, Any]]] = []
    if allow_zero_props:
        res0 = _solve_single_sequence(
            host_mask, zones, [],
            target_total_overlap=(0.0, 0.0), max_core_overlap=max_core_overlap,
            zero_overlap_mode=True, glyph_masks=glyph_masks,
        )
        candidate_runs.append(("zero_props", "零前景道具（干净标题基线）", res0))

    if prop_specs:
        if allow_zero_overlap:
            res_zo = _solve_single_sequence(
                host_mask, zones, prop_specs,
                target_total_overlap=(0.0, 0.0), max_core_overlap=max_core_overlap,
                zero_overlap_mode=True, glyph_masks=glyph_masks,
            )
            candidate_runs.append(("zero_overlap_exterior", "全部道具外缘零压字排布", res_zo))

        if allow_prop_reduction and len(prop_specs) >= 2:
            res_1 = _solve_single_sequence(
                host_mask, zones, [prop_specs[0]],
                target_total_overlap=target_total_overlap, max_core_overlap=max_core_overlap,
                zero_overlap_mode=False, glyph_masks=glyph_masks,
            )
            candidate_runs.append(("reduced_single_prop", "减件方案（仅保留主道具）", res_1))

        res_fwd = _solve_single_sequence(
            host_mask, zones, prop_specs,
            target_total_overlap=target_total_overlap, max_core_overlap=max_core_overlap,
            zero_overlap_mode=False, glyph_masks=glyph_masks,
        )
        candidate_runs.append(("full_props_fwd", "全道具顺排联合方案", res_fwd))

        if len(prop_specs) >= 2:
            res_rev = _solve_single_sequence(
                host_mask, zones, list(reversed(prop_specs)),
                target_total_overlap=target_total_overlap, max_core_overlap=max_core_overlap,
                zero_overlap_mode=False, glyph_masks=glyph_masks,
            )
            candidate_runs.append(("full_props_rev", "全道具逆序联合方案（防先放抢位）", res_rev))

    ranked: List[Dict[str, Any]] = []
    for cid, label, res in candidate_runs:
        violations: List[str] = []
        if has_face_annotation and res["face_overlap_px"] > 0:
            violations.append(f"face_overlap={res['face_overlap_px']}px")
        if res["core_overlap_ratio"] > max_core_overlap:
            violations.append(f"core_overlap={res['core_overlap_ratio']:.3f}>{max_core_overlap}")
        if res["per_glyph"] and res["worst_glyph_overlap_ratio"] > max_worst_glyph_overlap:
            violations.append(
                f"worst_glyph({res['worst_glyph_char']})={res['worst_glyph_overlap_ratio']:.3f}>{max_worst_glyph_overlap}"
            )
        if res["prop_prop_overlap_px"] > 0:
            violations.append(f"prop_collision={res['prop_prop_overlap_px']}px")
        if res["oob_px"] > 0:
            violations.append(f"oob={res['oob_px']}px")

        # Transparent composite penalty (lower is better; hard violations dominate)
        pen = 0.0
        if has_face_annotation:
            pen += res["face_overlap_px"] * 10.0
        pen += max(0.0, res["core_overlap_ratio"] - max_core_overlap) * 180.0
        if res["per_glyph"]:
            pen += max(0.0, res["worst_glyph_overlap_ratio"] - max_worst_glyph_overlap) * 90.0
        pen += res["counter_overlap_ratio"] * 45.0
        pen += (res["prop_prop_overlap_px"] / float(max(1, host_area))) * 150.0
        pen += (res["oob_px"] / float(max(1, host_area))) * 120.0

        # Style preference tie-breaker ONLY among constraint-clean candidates
        if prefer_clean:
            pen += res["union_overlap_ratio"] * 12.0
            if cid == "zero_props":
                pen -= 0.05
        else:
            lo, hi = target_total_overlap
            ov = res["union_overlap_ratio"]
            if ov > hi:
                pen += (ov - hi) * 30.0
            elif cid == "zero_props" and prop_specs:
                # Only fall back to zero_props when prop candidates violate safety constraints
                pen += 0.35
            elif cid == "zero_overlap_exterior":
                pen += 0.08
            elif cid == "reduced_single_prop":
                pen += 0.12

        ranked.append({
            "candidate_id": cid,
            "label": label,
            "penalty": round(pen, 4),
            "constraint_clean": len(violations) == 0,
            "violations": violations,
            "n_props": len(res["placements"]),
            "union_overlap_ratio": res["union_overlap_ratio"],
            "core_overlap_ratio": res["core_overlap_ratio"],
            "counter_overlap_ratio": res["counter_overlap_ratio"],
            "worst_glyph_overlap_ratio": res["worst_glyph_overlap_ratio"],
            "worst_glyph_char": res["worst_glyph_char"],
            "prop_prop_overlap_px": res["prop_prop_overlap_px"],
            "oob_px": res["oob_px"],
            "face_overlap_px": res["face_overlap_px"] if face_status == "measured" else None,
            "face_overlap_status": face_status,
            "_result": res,
        })

    ranked.sort(key=lambda r: (0 if r["constraint_clean"] else 1, r["penalty"]))
    winner = ranked[0]
    sel_reason = (
        f"Selected '{winner['candidate_id']}' (clean={winner['constraint_clean']}, penalty={winner['penalty']}, "
        f"union_ov={winner['union_overlap_ratio']*100:.1f}%, core_ov={winner['core_overlap_ratio']*100:.1f}%, "
        f"worst_glyph={winner['worst_glyph_overlap_ratio']*100:.1f}%)"
    )
    candidates_public = []
    for r in ranked:
        item = {k: v for k, v in r.items() if k != "_result"}
        if r["candidate_id"] == winner["candidate_id"]:
            item["decision"] = "selected"
            item["reason"] = sel_reason
        else:
            item["decision"] = "rejected"
            if r["violations"]:
                item["reason"] = "Constraint violation: " + "; ".join(r["violations"])
            else:
                item["reason"] = f"Higher penalty ({r['penalty']}) than selected ({winner['penalty']})"
        candidates_public.append(item)

    return {
        "selected_candidate_id": winner["candidate_id"],
        "selection_reason": sel_reason,
        "face_overlap_status": face_status,
        "candidates": candidates_public,
        "selected": winner["_result"],
    }


def solve_fg_placement(
    host_mask: np.ndarray,
    prop_specs: Sequence[Dict[str, object]],
    target_total_overlap: Tuple[float, float] = (0.08, 0.18),
    max_core_overlap: float = 0.048,
    face_avoid_boxes: Optional[Sequence[Tuple[float, float, float, float]]] = None,
    core_erode_frac: float = 0.30,
    edge_dilate_px: int = 6,
    *,
    glyph_masks: Optional[Sequence[Dict[str, Any]]] = None,
    allow_zero_overlap: bool = False,
) -> Dict[str, object]:
    """Backward-compatible wrapper around R15 multi-order collision solver.

    Evaluates forward and reversed prop ordering (plus zero-overlap if requested)
    and returns the winning placement dict with all R14 keys preserved and R15
    per-glyph / counter / inter-prop / candidate diagnostics added.
    """
    H, W = host_mask.shape
    host_area = int(host_mask.sum())
    has_face_ann = bool(face_avoid_boxes)
    if host_area <= 0:
        return {
            "placements": [],
            "union_overlap_ratio": 0.0,
            "core_overlap_ratio": 0.0,
            "counter_overlap_ratio": 0.0,
            "face_overlap_px": 0 if has_face_ann else None,
            "face_overlap_status": "measured" if has_face_ann else "unknown",
            "prop_prop_overlap_px": 0,
            "oob_px": 0,
            "host_area_px": 0,
        }

    zones = build_host_zones(
        host_mask,
        core_erode_frac=core_erode_frac,
        edge_dilate_px=edge_dilate_px,
        face_avoid_boxes=face_avoid_boxes,
    )
    res_fwd = _solve_single_sequence(
        host_mask, zones, prop_specs,
        target_total_overlap=target_total_overlap, max_core_overlap=max_core_overlap,
        zero_overlap_mode=allow_zero_overlap and (target_total_overlap[1] <= 0.01),
        glyph_masks=glyph_masks,
    )
    best = res_fwd
    best_id = "full_props_fwd"
    cand_summary = [{
        "candidate_id": "full_props_fwd",
        "union_overlap_ratio": res_fwd["union_overlap_ratio"],
        "core_overlap_ratio": res_fwd["core_overlap_ratio"],
        "prop_prop_overlap_px": res_fwd["prop_prop_overlap_px"],
        "face_overlap_px": res_fwd["face_overlap_px"] if has_face_ann else None,
    }]

    if len(prop_specs) >= 2:
        res_rev = _solve_single_sequence(
            host_mask, zones, list(reversed(prop_specs)),
            target_total_overlap=target_total_overlap, max_core_overlap=max_core_overlap,
            zero_overlap_mode=allow_zero_overlap and (target_total_overlap[1] <= 0.01),
            glyph_masks=glyph_masks,
        )
        cand_summary.append({
            "candidate_id": "full_props_rev",
            "union_overlap_ratio": res_rev["union_overlap_ratio"],
            "core_overlap_ratio": res_rev["core_overlap_ratio"],
            "prop_prop_overlap_px": res_rev["prop_prop_overlap_px"],
            "face_overlap_px": res_rev["face_overlap_px"] if has_face_ann else None,
        })
        # Pick reversed if it strictly reduces face/prop collisions or core overlap
        fwd_key = (res_fwd["face_overlap_px"], res_fwd["prop_prop_overlap_px"], res_fwd["core_overlap_ratio"])
        rev_key = (res_rev["face_overlap_px"], res_rev["prop_prop_overlap_px"], res_rev["core_overlap_ratio"])
        if rev_key < fwd_key:
            best = res_rev
            best_id = "full_props_rev"

    best["selected_candidate_id"] = best_id
    best["candidates_summary"] = cand_summary
    best["face_overlap_status"] = "measured" if has_face_ann else "unknown"
    return best


def measure_final_composite_masks(
    title_face_mask: np.ndarray,
    fg_prop_masks: Sequence[Dict[str, Any]],
    *,
    title_stroke_mask: Optional[np.ndarray] = None,
    glyph_masks: Optional[Sequence[Dict[str, Any]]] = None,
    face_protect_mask: Optional[np.ndarray] = None,
    face_avoid_boxes: Optional[Sequence[Tuple[float, float, float, float]]] = None,
    has_character: bool = True,
    has_face_annotation: Optional[bool] = None,
    occluders_above_face_mask: Optional[np.ndarray] = None,
    core_erode_frac: float = 0.30,
    alpha_threshold: int = 16,
) -> Dict[str, Any]:
    """Measure exact pixel geometry on same-coordinate masks from the FINAL composite render.

    Implements R14 External Audit Section 5 Measurement Definitions:
    - `title_face_overlap_ratio`: |visible_face ∩ fg_union| / |visible_face| (stroke/extrude separate).
    - `title_stroke_overlap_ratio`: |stroke_only ∩ fg_union| / |stroke_only|.
    - `core_overlap_ratio`: proxy metric using distance-transform interior mask, denominator = core_area_px.
    - `face_overlap_px`: `measured` ONLY when valid annotation exists; `unknown` when unannotated;
      `not_applicable` when `has_character=False`.
    """
    H, W = title_face_mask.shape
    face_area = int(title_face_mask.sum())

    if has_face_annotation is None:
        has_face_annotation = bool(face_avoid_boxes) or (
            face_protect_mask is not None and bool(face_protect_mask.any())
        )

    zones = build_host_zones(
        title_face_mask,
        core_erode_frac=core_erode_frac,
        face_avoid_boxes=face_avoid_boxes,
        face_protect_mask=face_protect_mask,
    )

    fg_union = np.zeros((H, W), dtype=bool)
    prop_prop_ov_px = 0
    prop_min_dist: Optional[float] = None
    prop_border_touch_px = 0

    for idx, pm_rec in enumerate(fg_prop_masks):
        pm = pm_rec["mask"].astype(bool)
        if pm.shape != (H, W):
            raise ValueError(f"Prop mask {pm_rec.get('id', idx)} shape {pm.shape} != canvas {(H, W)}")
        if idx > 0 and fg_union.any() and pm.any():
            ov_p = int(np.count_nonzero(fg_union & pm))
            prop_prop_ov_px += ov_p
            dt = cv2.distanceTransform((~fg_union).astype(np.uint8), cv2.DIST_L2, 5)
            dmin = float(dt[pm].min())
            prop_min_dist = dmin if prop_min_dist is None else min(prop_min_dist, dmin)
        fg_union |= pm
        # Border touch detection (1px canvas rim)
        if pm.any():
            rim = np.zeros((H, W), dtype=bool)
            rim[0, :] = rim[-1, :] = rim[:, 0] = rim[:, -1] = True
            prop_border_touch_px += int(np.count_nonzero(pm & rim))

    # Host border clipping check (1px canvas rim)
    host_rim = np.zeros((H, W), dtype=bool)
    host_rim[0, :] = host_rim[-1, :] = host_rim[:, 0] = host_rim[:, -1] = True
    host_border_touch_px = int(np.count_nonzero(title_face_mask & host_rim))

    # 1. Title face overlap
    face_ov_px = int(np.count_nonzero(title_face_mask & fg_union))
    face_ov_ratio = (face_ov_px / float(face_area)) if face_area > 0 else 0.0

    # 2. Title stroke/extrude overlap (reported separately from face)
    stroke_metric: Dict[str, Any]
    if title_stroke_mask is not None:
        stroke_only = title_stroke_mask.astype(bool) & (~title_face_mask)
        stroke_area = int(stroke_only.sum())
        if stroke_area > 0:
            s_ov_px = int(np.count_nonzero(stroke_only & fg_union))
            stroke_metric = {
                "value": round(s_ov_px / float(stroke_area), 4),
                "overlap_px": s_ov_px,
                "area_px": stroke_area,
                "kind": "measured",
                "unit": "ratio",
                "definition": "|stroke_only ∩ fg_union| / |stroke_only|",
            }
        else:
            stroke_metric = {"value": None, "kind": "not_applicable", "unit": "ratio", "reason": "empty_stroke_only_mask"}
    else:
        stroke_metric = {"value": None, "kind": "not_applicable", "unit": "ratio", "reason": "no_stroke_mask_provided"}

    # 3. Core overlap (explicitly marked as proxy_test with core_area_px denominator)
    core_area = int(zones["core_mask"].sum())
    if core_area > 0:
        core_ov_px = int(np.count_nonzero(zones["core_mask"] & fg_union))
        core_metric = {
            "value": round(core_ov_px / float(core_area), 4),
            "overlap_px": core_ov_px,
            "denominator_px": core_area,
            "kind": "proxy_test",
            "unit": "ratio",
            "definition": f"|eroded_core_mask(frac={core_erode_frac}) ∩ fg_union| / |eroded_core_mask|",
            "proxy_limitation": "Distance-transform interior erosion proxy; does not recognize semantic character strokes.",
        }
    else:
        core_metric = {"value": None, "kind": "not_applicable", "unit": "ratio", "reason": "empty_core_mask"}

    # 4. Enclosed counter (字腔) overlap
    counter_area = int(zones["counter_mask"].sum())
    if counter_area > 0:
        cnt_ov_px = int(np.count_nonzero(zones["counter_mask"] & fg_union))
        counter_metric = {
            "value": round(cnt_ov_px / float(counter_area), 4),
            "overlap_px": cnt_ov_px,
            "denominator_px": counter_area,
            "kind": "measured",
            "unit": "ratio",
            "definition": "|enclosed_counters ∩ fg_union| / |enclosed_counters|",
        }
    else:
        counter_metric = {"value": None, "kind": "not_applicable", "unit": "ratio", "reason": "no_enclosed_counters"}

    # 5. Character face protection overlap (3-control strict semantics)
    if not has_character:
        face_protect_metric = {
            "value": None,
            "kind": "not_applicable",
            "unit": "px",
            "reason": "no_character_in_frame",
        }
    elif not has_face_annotation:
        face_protect_metric = {
            "value": None,
            "kind": "unknown",
            "unit": "px",
            "reason": "missing_face_protection_annotation",
        }
    else:
        occ_layer = occluders_above_face_mask.astype(bool) if occluders_above_face_mask is not None else (title_face_mask | fg_union)
        f_ov_px = int(np.count_nonzero(zones["face_mask"] & occ_layer))
        face_protect_metric = {
            "value": f_ov_px,
            "protect_area_px": int(zones["face_mask"].sum()),
            "kind": "measured",
            "unit": "px",
            "definition": f"|annotated_face_protect_mask ∩ occluders_above_face| (alpha>={alpha_threshold})",
        }

    # 6. Per-glyph breakdown
    per_glyph, worst_g_ov, worst_g_idx, worst_g_ch = _evaluate_per_glyph(glyph_masks, fg_union, zones)
    if per_glyph:
        worst_glyph_metric = {
            "value": worst_g_ov,
            "glyph_index": worst_g_idx,
            "glyph_char": worst_g_ch,
            "kind": "measured",
            "unit": "ratio",
            "definition": "max_i (|glyph_i_face ∩ fg_union| / |glyph_i_face|)",
        }
    else:
        worst_glyph_metric = {
            "value": None,
            "kind": "unknown",
            "unit": "ratio",
            "reason": "no_per_glyph_masks_provided",
        }

    # 7. Inter-prop collision
    if len(fg_prop_masks) >= 2:
        prop_col_metric = {
            "value": prop_prop_ov_px,
            "min_contour_dist_px": round(prop_min_dist, 2) if prop_min_dist is not None else None,
            "kind": "measured",
            "unit": "px",
            "definition": "Sum of pairwise pixel intersections between rendered foreground props",
        }
    else:
        prop_col_metric = {
            "value": None,
            "min_contour_dist_px": None,
            "kind": "not_applicable",
            "unit": "px",
            "reason": f"prop_count={len(fg_prop_masks)}<2",
        }

    return {
        "canvas_size_px": [W, H],
        "alpha_threshold": int(alpha_threshold),
        "title_face_area_px": face_area,
        "fg_prop_count": len(fg_prop_masks),
        "title_face_overlap_ratio": {
            "value": round(face_ov_ratio, 4),
            "overlap_px": face_ov_px,
            "denominator_px": face_area,
            "kind": "measured" if face_area > 0 else "unknown",
            "unit": "ratio",
            "definition": "|visible_title_face ∩ fg_union| / |visible_title_face|",
        },
        "title_stroke_overlap_ratio": stroke_metric,
        "core_overlap_ratio": core_metric,
        "counter_overlap_ratio": counter_metric,
        "worst_glyph_overlap_ratio": worst_glyph_metric,
        "per_glyph": per_glyph,
        "face_protection_overlap_px": face_protect_metric,
        "prop_prop_overlap_px": prop_col_metric,
        "host_border_touch_px": {
            "value": host_border_touch_px,
            "kind": "measured",
            "unit": "px",
            "definition": "Visible title face pixels touching 1px canvas boundary (clipping indicator)",
        },
        "prop_border_touch_px": {
            "value": prop_border_touch_px,
            "kind": "measured" if len(fg_prop_masks) > 0 else "not_applicable",
            "unit": "px",
            "definition": "Visible foreground prop pixels touching 1px canvas boundary",
        },
        "_zones": zones,
        "_fg_union": fg_union,
    }


def render_collision_debug(
    result: Dict[str, object],
    out_path: Optional[Union[str, Path]] = None,
    face_avoid_boxes: Optional[Sequence[Tuple[float, float, float, float]]] = None,
) -> Image.Image:
    """Render an RGB collision-box debug visualization (host / core / counters / props / overlaps)."""
    zones = result["zones"]
    host = zones["host_mask"]
    core = zones["core_mask"]
    edge = zones["edge_band"]
    counters = zones.get("counter_mask")
    H, W = host.shape

    canvas = np.full((H, W, 3), (20, 22, 30), dtype=np.uint8)
    canvas[edge] = (38, 125, 108)
    canvas[host] = (72, 130, 224)
    canvas[core] = (218, 68, 88)
    if counters is not None and counters.any():
        canvas[counters] = (232, 194, 72)

    im = Image.fromarray(canvas, mode="RGB")
    draw = ImageDraw.Draw(im, "RGBA")

    if face_avoid_boxes:
        for bx0, by0, bx1, by1 in face_avoid_boxes:
            draw.rectangle([bx0, by0, bx1, by1], fill=(255, 185, 48, 55), outline=(255, 200, 64, 240), width=3)
    elif zones.get("face_mask") is not None and zones["face_mask"].any():
        fm_u8 = (zones["face_mask"].astype(np.uint8) * 255)
        fcnts, _ = cv2.findContours(fm_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in fcnts:
            pts = [(int(pt[0][0]), int(pt[0][1])) for pt in c]
            if len(pts) >= 3:
                draw.polygon(pts, fill=(255, 185, 48, 55), outline=(255, 200, 64, 240))

    if "host_bbox" in result:
        hx0, hy0, hx1, hy1 = result["host_bbox"]
        draw.rectangle([hx0, hy0, hx1, hy1], outline=(130, 175, 255, 160), width=2)

    palette = [
        (255, 214, 72),
        (100, 232, 165),
        (255, 128, 206),
        (110, 212, 255),
    ]
    seen_props = np.zeros((H, W), dtype=bool)
    for i, pl in enumerate(result.get("placements", [])):
        col = palette[i % len(palette)]
        pmask = pl["_mask"]
        x0, y0, x1, y1 = pl["bbox"]
        u8 = (pmask.astype(np.uint8) * 255)
        cnts, _ = cv2.findContours(u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        ov_arr = np.zeros((H, W, 4), dtype=np.uint8)
        ix0, iy0 = max(0, x0), max(0, y0)
        ix1, iy1 = min(W, x1), min(H, y1)
        if ix1 > ix0 and iy1 > iy0:
            sub = pmask[iy0 - y0:iy1 - y0, ix0 - x0:ix1 - x0]
            ov_arr[iy0:iy1, ix0:ix1][sub] = (*col, 115)
            ov_host = sub & host[iy0:iy1, ix0:ix1]
            ov_arr[iy0:iy1, ix0:ix1][ov_host] = (255, 255, 255, 230)
            ov_prop = sub & seen_props[iy0:iy1, ix0:ix1]
            ov_arr[iy0:iy1, ix0:ix1][ov_prop] = (255, 40, 220, 245)
            seen_props[iy0:iy1, ix0:ix1] |= sub
        im = Image.alpha_composite(im.convert("RGBA"), Image.fromarray(ov_arr, mode="RGBA")).convert("RGB")
        draw = ImageDraw.Draw(im, "RGBA")
        for c in cnts:
            pts = [(int(pt[0][0] + x0), int(pt[0][1] + y0)) for pt in c]
            if len(pts) >= 3:
                draw.polygon(pts, outline=(*col, 255))
        if cnts:
            all_pts = np.vstack(cnts)
            box = cv2.boxPoints(cv2.minAreaRect(all_pts))
            obb = [(float(pt[0] + x0), float(pt[1] + y0)) for pt in box]
            draw.polygon(obb, outline=(*col, 180))

    if out_path is not None:
        out_p = Path(out_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        im.save(out_p)
    return im


def render_composite_mask_overlay(
    final_rgb_image: Union[str, Path, Image.Image],
    title_face_mask: np.ndarray,
    fg_prop_masks: Sequence[Dict[str, Any]],
    *,
    face_protect_mask: Optional[np.ndarray] = None,
    face_avoid_boxes: Optional[Sequence[Tuple[float, float, float, float]]] = None,
    core_mask: Optional[np.ndarray] = None,
    out_path: Optional[Union[str, Path]] = None,
) -> Image.Image:
    """Overlay exact measured masks onto the ACTUAL final composite image for audit verification."""
    if isinstance(final_rgb_image, (str, Path)):
        base = Image.open(final_rgb_image).convert("RGBA")
    else:
        base = final_rgb_image.convert("RGBA")
    W, H = base.size
    if title_face_mask.shape != (H, W):
        t_u8 = cv2.resize((title_face_mask.astype(np.uint8) * 255), (W, H), interpolation=cv2.INTER_NEAREST)
        tmask = t_u8 > 127
    else:
        tmask = title_face_mask.astype(bool)

    overlay = np.zeros((H, W, 4), dtype=np.uint8)
    # Title face in cyan tint
    overlay[tmask] = (46, 210, 255, 85)
    if core_mask is not None:
        cm = core_mask
        if cm.shape != (H, W):
            cm = cv2.resize((cm.astype(np.uint8) * 255), (W, H), interpolation=cv2.INTER_NEAREST) > 127
        overlay[cm] = (255, 68, 102, 105)

    fg_union = np.zeros((H, W), dtype=bool)
    for pm_rec in fg_prop_masks:
        pm = pm_rec["mask"].astype(bool)
        if pm.shape != (H, W):
            pm = cv2.resize((pm.astype(np.uint8) * 255), (W, H), interpolation=cv2.INTER_NEAREST) > 127
        # Prop collision highlight
        pcol = pm & fg_union
        overlay[pm] = (255, 214, 72, 95)
        overlay[pcol] = (255, 40, 220, 210)
        fg_union |= pm

    # Exact occluded title pixels in bright white
    ov_face = tmask & fg_union
    overlay[ov_face] = (255, 255, 255, 235)

    comp = Image.alpha_composite(base, Image.fromarray(overlay, mode="RGBA"))
    draw = ImageDraw.Draw(comp, "RGBA")
    if face_avoid_boxes:
        for bx0, by0, bx1, by1 in face_avoid_boxes:
            draw.rectangle([bx0, by0, bx1, by1], fill=(255, 185, 48, 45), outline=(255, 200, 64, 240), width=4)
    if face_protect_mask is not None and face_protect_mask.any():
        fm = face_protect_mask
        if fm.shape != (H, W):
            fm = cv2.resize((fm.astype(np.uint8) * 255), (W, H), interpolation=cv2.INTER_NEAREST) > 127
        fcnts, _ = cv2.findContours((fm.astype(np.uint8) * 255), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in fcnts:
            pts = [(int(pt[0][0]), int(pt[0][1])) for pt in c]
            if len(pts) >= 3:
                draw.polygon(pts, fill=(255, 185, 48, 45), outline=(255, 200, 64, 240))

    rgb = comp.convert("RGB")
    if out_path is not None:
        out_p = Path(out_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        rgb.save(out_p)
    return rgb


def rasterize_polygons_mask(
    polygons: Sequence[Sequence[Tuple[float, float]]],
    w: int,
    h: int,
    scale: float = 0.5,
) -> np.ndarray:
    """Rasterize a list of 2D polygons into a boolean mask at (h*scale, w*scale)."""
    sw = max(16, int(round(w * scale)))
    sh = max(16, int(round(h * scale)))
    canvas = np.zeros((sh, sw), dtype=np.uint8)
    for poly in polygons:
        if len(poly) < 3:
            continue
        pts = np.array([[int(round(x * scale)), int(round(y * scale))] for x, y in poly], dtype=np.int32)
        cv2.fillPoly(canvas, [pts], 255)
    return canvas > 0
