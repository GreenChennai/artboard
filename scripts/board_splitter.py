#!/usr/bin/env python3
"""Artboard Showcase Board Splitter & Visual Analyzer (V2.3.0).

Automatically detects and precisely crops individual works from multi-work
showcase boards (e.g. ACG merch sheets, poster grids, stylized title sheets),
extracting clean single-work PNGs + dominant color palettes + aspect metadata
for structured visual study and A/B replication.

Usage:
  python scripts/board_splitter.py --input <img_or_dir> --out <out_dir> [--min-area-ratio 0.02]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _dominant_palette(bgr: np.ndarray, k: int = 5) -> list[str]:
    if bgr.size == 0:
        return []
    small = cv2.resize(bgr, (min(96, bgr.shape[1]), min(96, bgr.shape[0])), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).reshape(-1, 3).astype(np.float32)
    if len(rgb) < k:
        return [_rgb_to_hex(tuple(int(v) for v in rgb[0]))]
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 16, 1.0)
    _, labels, centers = cv2.kmeans(rgb, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.flatten(), minlength=k)
    order = np.argsort(-counts)
    return [_rgb_to_hex(tuple(int(round(c)) for c in centers[idx])) for idx in order]


def _estimate_border_bg(bgr: np.ndarray) -> tuple[np.ndarray, float]:
    h, w = bgr.shape[:2]
    m = max(4, min(h, w) // 40)
    strips = np.concatenate([
        bgr[:m, :, :].reshape(-1, 3),
        bgr[-m:, :, :].reshape(-1, 3),
        bgr[:, :m, :].reshape(-1, 3),
        bgr[:, -m:, :].reshape(-1, 3),
    ], axis=0)
    bg_med = np.median(strips, axis=0)
    bg_std = float(np.mean(np.std(strips, axis=0)))
    return bg_med, bg_std


def _merge_or_suppress_boxes(boxes: list[tuple[int, int, int, int]], pad: int = 4) -> list[tuple[int, int, int, int]]:
    # Sort largest area first; suppress boxes heavily contained inside a larger box
    boxes = sorted(boxes, key=lambda b: b[2] * b[3], reverse=True)
    kept: list[tuple[int, int, int, int]] = []
    for bx, by, bw, bh in boxes:
        inside = False
        for kx, ky, kw, kh in kept:
            ix1 = max(bx, kx)
            iy1 = max(by, ky)
            ix2 = min(bx + bw, kx + kw)
            iy2 = min(by + bh, ky + kh)
            if ix2 > ix1 and iy2 > iy1:
                inter = (ix2 - ix1) * (iy2 - iy1)
                if inter / max(1, bw * bh) > 0.72:
                    inside = True
                    break
        if not inside:
            kept.append((bx, by, bw, bh))
    # Sort top-to-bottom, left-to-right (reading order)
    kept.sort(key=lambda b: (b[1] // max(40, b[3] // 2), b[0]))
    return kept


def split_board_image(
    img_path: Path,
    out_dir: Path,
    min_area_ratio: float = 0.015,
    max_area_ratio: float = 0.94,
    pad: int = 8,
) -> dict[str, Any]:
    # Support non-ASCII Windows paths via PIL -> numpy
    pil_img = Image.open(img_path)
    has_alpha = pil_img.mode in ("RGBA", "LA")
    if has_alpha:
        rgba = np.array(pil_img.convert("RGBA"))
        bgr = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2BGR)
        alpha = rgba[:, :, 3]
    else:
        rgb = np.array(pil_img.convert("RGB"))
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        alpha = None

    h, w = bgr.shape[:2]
    total_area = float(h * w)

    if alpha is not None and np.mean(alpha < 16) > 0.08:
        fg_mask = (alpha > 20).astype(np.uint8) * 255
    else:
        bg_color, bg_std = _estimate_border_bg(bgr)
        diff = np.linalg.norm(bgr.astype(np.float32) - bg_color.astype(np.float32), axis=2)
        thresh = max(18.0, min(42.0, bg_std * 2.4 + 14.0))
        fg_mask = (diff > thresh).astype(np.uint8) * 255

    # Clean noise & close internal gaps inside each poster/title piece
    k_open = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    k_close_size = max(11, min(35, int(min(h, w) * 0.018) | 1))
    k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (k_close_size, k_close_size))
    mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, k_open)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k_close)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    raw_boxes: list[tuple[int, int, int, int]] = []
    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        area_ratio = (bw * bh) / total_area
        if area_ratio < min_area_ratio or area_ratio > max_area_ratio:
            continue
        if bw < 64 or bh < 64:
            continue
        raw_boxes.append((x, y, bw, bh))

    boxes = _merge_or_suppress_boxes(raw_boxes, pad=pad)

    # Fallback: if no sub-boxes found (single full-bleed work), keep whole image
    if not boxes:
        boxes = [(0, 0, w, h)]

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = img_path.stem
    pieces: list[dict[str, Any]] = []
    for idx, (x, y, bw, bh) in enumerate(boxes, 1):
        x1 = max(0, x - pad)
        y1 = max(0, y - pad)
        x2 = min(w, x + bw + pad)
        y2 = min(h, y + bh + pad)
        crop_pil = pil_img.crop((x1, y1, x2, y2))
        crop_bgr = bgr[y1:y2, x1:x2]
        out_name = f"{stem}__piece_{idx:02d}.png"
        out_path = out_dir / out_name
        crop_pil.save(out_path, format="PNG")
        palette = _dominant_palette(crop_bgr, k=5)
        cw, ch = x2 - x1, y2 - y1
        pieces.append({
            "index": idx,
            "file": out_name,
            "path": str(out_path),
            "bbox": {"x": x1, "y": y1, "w": cw, "h": ch},
            "aspect": round(cw / max(1, ch), 3),
            "palette": palette,
        })

    return {
        "source": str(img_path),
        "source_size": [w, h],
        "piece_count": len(pieces),
        "pieces": pieces,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Artboard 多作品展示拼板智能切图工具（V2.3.0）")
    ap.add_argument("--input", required=True, help="单张图片路径或包含多张展示图的目录")
    ap.add_argument("--out", required=True, help="切图输出根目录")
    ap.add_argument("--min-area-ratio", type=float, default=0.015, help="单件最小面积占比（默认 0.015）")
    ap.add_argument("--pad", type=int, default=8, help="外扩留白像素（默认 8）")
    args = ap.parse_args(argv)

    inp = Path(args.input).resolve()
    out_root = Path(args.out).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []
    if inp.is_file():
        results.append(split_board_image(inp, out_root, min_area_ratio=args.min_area_ratio, pad=args.pad))
    elif inp.is_dir():
        imgs = sorted([p for p in inp.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS])
        for img_p in imgs:
            rel_parent = img_p.parent.relative_to(inp)
            sub_out = out_root / rel_parent
            results.append(split_board_image(img_p, sub_out, min_area_ratio=args.min_area_ratio, pad=args.pad))
    else:
        print(json.dumps({"ok": False, "error": f"INPUT_NOT_FOUND: {inp}"}, ensure_ascii=False))
        return 1

    manifest_path = out_root / "split_manifest.json"
    total_pieces = sum(r["piece_count"] for r in results)
    summary = {
        "ok": True,
        "input": str(inp),
        "output": str(out_root),
        "boards_processed": len(results),
        "total_pieces": total_pieces,
        "boards": results,
    }
    manifest_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "boards_processed": len(results),
        "total_pieces": total_pieces,
        "manifest": str(manifest_path),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
