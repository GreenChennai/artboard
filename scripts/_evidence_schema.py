#!/usr/bin/env python3
"""
Artboard V2.3.1 (R15) — Strict Evidence, Provenance & Measurement Semantics
===========================================================================
Enforces R14 External Audit P0/P2 discipline:
1. Explicit distinction among:
   - `measured`        : direct pixel/geometric measurement on the exact final render
   - `proxy_test`      : indirect or geometric-proxy measurement (must state proxy limitation)
   - `human_review`    : independent human/external reviewer judgment (never self-filled)
   - `not_applicable`  : metric does not apply to this specimen (e.g., no character in frame)
   - `unknown`         : required annotation or measurement is missing (NEVER coerced to 0 or PASS)
2. Hard prohibition on filling missing face/visual metrics with `0`, default `PASS`,
   or constant self-scores.
3. Strict SVG closed-path inspection (parses actual `<path d="...">` subpaths for Z/z closure)
   and explicit color-space attribute inspection (no silent default fallback).
4. Reproducible provenance metadata (git commit, script path/version, render size,
   browser, DPR, alpha threshold, input assets, and thresholds).
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

MEASUREMENT_KINDS = (
    "measured",
    "proxy_test",
    "human_review",
    "not_applicable",
    "unknown",
)

REVIEW_STATUSES = (
    "not_reviewed",
    "reviewed",
)


def make_metric(
    value: Any,
    kind: str,
    *,
    unit: str = "",
    definition: str = "",
    threshold: Optional[Dict[str, Any]] = None,
    reason: str = "",
    proxy_limitation: str = "",
) -> Dict[str, Any]:
    """Construct a typed metric record that never conflates unknown/N/A with zero."""
    if kind not in MEASUREMENT_KINDS:
        raise ValueError(f"Invalid measurement kind: {kind!r}; expected one of {MEASUREMENT_KINDS}")
    if kind in ("unknown", "not_applicable") and value is not None:
        raise ValueError(f"Metric with kind={kind!r} must have value=None, got {value!r}")
    rec: Dict[str, Any] = {
        "value": value,
        "kind": kind,
        "unit": unit,
    }
    if definition:
        rec["definition"] = definition
    if threshold is not None:
        rec["threshold"] = threshold
    if reason:
        rec["reason"] = reason
    if proxy_limitation:
        rec["proxy_limitation"] = proxy_limitation
    return rec


def make_unreviewed_blind_review(note: str = "未评审：等待独立人工或外部 Agent 盲审") -> Dict[str, Any]:
    """Return the canonical unreviewed blind-review stub (never self-scored)."""
    return {
        "status": "not_reviewed",
        "kind": "human_review",
        "score": None,
        "reviewer": None,
        "rubric_dimensions": [
            "信息层级 (0-2)",
            "题字设计 (0-2)",
            "素材融合 (0-2)",
            "主题一致性 (0-2)",
            "商业完成度与独创性 (0-2)",
        ],
        "deductions": [],
        "note": note,
    }


def get_git_commit(repo_dir: Path) -> str:
    """Return short HEAD commit hash plus dirty indicator, or 'unknown'."""
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(repo_dir),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=str(repo_dir),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return f"{sha}-dirty" if dirty else sha
    except Exception:
        return "unknown"


def file_sha256_short(path: Path) -> str:
    """Return first 12 hex chars of a file's SHA-256 for script/asset traceability."""
    try:
        h = hashlib.sha256(path.read_bytes()).hexdigest()
        return h[:12]
    except Exception:
        return "unknown"


def build_provenance(
    *,
    repo_dir: Path,
    script_path: Path,
    script_version: str,
    render_size: Sequence[int],
    browser_name: str,
    browser_version: str,
    dpr: float,
    alpha_threshold: int,
    input_assets: Sequence[str],
    final_image_path: Optional[str] = None,
    mask_overlay_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a complete, auditable provenance block for a rendered specimen."""
    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": get_git_commit(repo_dir),
        "script_path": str(script_path),
        "script_version": script_version,
        "script_sha256_12": file_sha256_short(script_path),
        "render_size_px": [int(render_size[0]), int(render_size[1])],
        "browser": browser_name,
        "browser_version": browser_version,
        "dpr": float(dpr),
        "alpha_threshold": int(alpha_threshold),
        "input_assets": [str(a) for a in input_assets],
        "final_image_path": str(final_image_path) if final_image_path else None,
        "mask_overlay_path": str(mask_overlay_path) if mask_overlay_path else None,
    }


_SUBPATH_SPLIT_RE = re.compile(r"(?=[Mm])")


def inspect_svg_closed_paths(svg_text: str) -> Dict[str, Any]:
    """Strictly inspect foreground/ornament SVG elements for unclosed paths & open primitives.

    Unlike R14's partial check (which only looked at `fill="none"` + `stroke`),
    this parses every `<path d="...">` subpath inside `data-layer="fg"` (and overall)
    to verify whether each subpath terminates with `Z`/`z`.
    """
    root = ET.fromstring(svg_text)
    fg_open_primitives = 0
    fg_open_subpaths = 0
    fg_total_subpaths = 0
    fg_unclosed_details: List[str] = []

    for g in root.iter():
        if g.attrib.get("data-layer") != "fg":
            continue
        for el in g.iter():
            tag = el.tag.split("}")[-1]
            if tag in ("line", "polyline"):
                fg_open_primitives += 1
                fg_unclosed_details.append(f"{tag}:{el.attrib.get('id', '')}")
            elif tag == "path":
                d = (el.attrib.get("d") or "").strip()
                if not d:
                    continue
                subpaths = [sp.strip() for sp in _SUBPATH_SPLIT_RE.split(d) if sp.strip()]
                for sp in subpaths:
                    fg_total_subpaths += 1
                    if not (sp.endswith("Z") or sp.endswith("z")):
                        fg_open_subpaths += 1
                        if len(fg_unclosed_details) < 12:
                            fg_unclosed_details.append(
                                f"path:{el.attrib.get('id', '')}:{sp[:32]}"
                            )

    # Explicit color-space attribute (NO silent fallback to oklch!)
    color_space_attr = next(
        (e.attrib.get("data-color-space") for e in root.iter() if e.attrib.get("data-color-space")),
        None,
    )
    composition_attr = root.attrib.get("data-composition")
    dangling_bev = "_bev)" in svg_text

    return {
        "fg_open_primitives": fg_open_primitives,
        "fg_open_subpaths": fg_open_subpaths,
        "fg_total_subpaths": fg_total_subpaths,
        "fg_open_total": fg_open_primitives + fg_open_subpaths,
        "fg_unclosed_samples": fg_unclosed_details,
        "dangling_bev_ref": dangling_bev,
        "color_space_attr": color_space_attr,
        "color_space_kind": "measured" if color_space_attr else "unknown",
        "composition_attr": composition_attr,
        "composition_kind": "measured" if composition_attr else "unknown",
    }
