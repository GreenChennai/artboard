# -*- coding: utf-8 -*-
"""Comprehensive tests for scripts/poster_craft.py (Python API + CLI)."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
SCRIPT_PATH = SCRIPTS / "poster_craft.py"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import poster_craft  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT_PATH), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


def _assert_single_line_json(stdout: str) -> dict:
    lines = [ln for ln in stdout.strip().splitlines() if ln.strip()]
    assert len(lines) == 1, f"Expected single-line JSON, got {len(lines)} lines: {stdout!r}"
    return json.loads(lines[0])


def _assert_valid_svg_no_external_urls(svg_path: Path, expected_w: int, expected_h: int) -> ET.Element:
    assert svg_path.is_file(), f"SVG not created: {svg_path}"
    raw = svg_path.read_text(encoding="utf-8")
    root = ET.fromstring(raw)
    assert root.get("width") == str(expected_w)
    assert root.get("height") == str(expected_h)
    assert root.get("viewBox") == f"0 0 {expected_w} {expected_h}"
    # Strip the standard W3C SVG namespace declaration and ensure ZERO external URLs remain
    no_ns = raw.replace('xmlns="http://www.w3.org/2000/svg"', "")
    assert "http://" not in no_ns, f"External http:// URL found in {svg_path}"
    assert "https://" not in no_ns, f"External https:// URL found in {svg_path}"
    return root


def _make_sample_cutout_png(path: Path, w: int = 420, h: int = 560) -> Path:
    """Create a vibrant synthetic transparent-background RGBA subject PNG."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im, "RGBA")
    # Stylized geometric mascot/character silhouette (theme-neutral)
    d.ellipse((110, 48, 310, 238), fill=(48, 36, 68, 255))
    d.ellipse((138, 86, 282, 230), fill=(252, 218, 190, 255))
    d.ellipse((166, 134, 190, 162), fill=(52, 160, 235, 255))
    d.ellipse((230, 134, 254, 162), fill=(52, 160, 235, 255))
    d.rounded_rectangle((96, 232, 324, 495), radius=54, fill=(242, 94, 138, 255))
    d.polygon([(210, 255), (275, 340), (210, 425), (145, 340)], fill=(255, 224, 102, 255))
    d.ellipse((62, 265, 128, 395), fill=(76, 198, 232, 255))
    d.ellipse((292, 265, 358, 395), fill=(76, 198, 232, 255))
    im.save(path, format="PNG")
    return path


def _make_blank_transparent_png(path: Path) -> Path:
    Image.new("RGBA", (128, 128), (0, 0, 0, 0)).save(path, format="PNG")
    return path


# ---------------------------------------------------------------------------
# 1. Docstring, --help, and CLI Error Contract Tests
# ---------------------------------------------------------------------------

def test_module_docstring_first_line_within_80_chars() -> None:
    tree = ast.parse(SCRIPT_PATH.read_text(encoding="utf-8"))
    doc = ast.get_docstring(tree) or ""
    first_line = next((ln.strip() for ln in doc.splitlines() if ln.strip()), "")
    assert first_line, "Module docstring first line must be non-empty"
    assert len(first_line) <= 80, f"First line too long ({len(first_line)} > 80): {first_line!r}"


@pytest.mark.parametrize(
    "args",
    [
        ("--help",),
        ("backdrop", "--help"),
        ("shell", "--help"),
        ("merch", "--help"),
        ("card", "--help"),
        ("ornament", "--help"),
    ],
)
def test_cli_help_exits_zero(args: tuple[str, ...]) -> None:
    proc = _run_cli(*args)
    assert proc.returncode == 0
    assert "usage:" in proc.stdout.lower()


@pytest.mark.parametrize(
    "bad_args",
    [
        ("backdrop", "--mode", "invalid_mode", "--out", "x.png"),
        ("backdrop", "--stops", "not-a-hex", "--out", "x.png"),
        ("backdrop", "--halftone-corners", "zz:#ff0000", "--out", "x.png"),
        ("backdrop", "--width", "0", "--out", "x.png"),
        ("shell", "--frame-style", "solid", "--border-color", "#12345", "--out", "x.svg"),
        ("merch", "--kind", "round_badge", "--in", "nonexistent_art_999.png", "--out", "x.png"),
        ("card", "--kind", "social_card", "--image", "missing_img_999.png", "--out", "x.svg"),
        ("ornament", "--kind", "sparkles", "--layer", "middle", "--out", "x.svg"),
        ("backdrop",),  # missing --out
    ],
)
def test_cli_errors_return_nonzero_and_single_line_json(bad_args: tuple[str, ...]) -> None:
    proc = _run_cli(*bad_args)
    assert proc.returncode != 0, f"Expected failure for {bad_args}, got rc=0"
    payload = _assert_single_line_json(proc.stdout)
    assert payload["ok"] is False
    assert isinstance(payload.get("error"), str) and payload["error"]
    assert isinstance(payload.get("hint"), str) and payload["hint"]


# ---------------------------------------------------------------------------
# 2. Subcommand: backdrop
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["dark_charcoal", "nocturnal_holo", "pastel_veil", "pop_diagonal"])
def test_backdrop_modes_python_api(tmp_path: Path, mode: str) -> None:
    out = tmp_path / f"bg_{mode}.png"
    res = poster_craft.render_backdrop(width=360, height=480, mode=mode, seed=13, out=str(out))
    assert res["ok"] is True
    assert out.is_file()
    with Image.open(out) as im:
        assert im.size == (360, 480)
        assert im.mode == "RGB"
        arr = np.array(im, dtype=np.float32)
    assert arr.std() > 1.5
    mean_luma = float(arr.mean())
    if mode in ("dark_charcoal", "nocturnal_holo"):
        assert mean_luma < 120.0
    else:
        assert mean_luma > 180.0


@pytest.mark.parametrize("pattern", ["none", "gingham", "argyle", "grid"])
def test_backdrop_patterns_and_custom_stops_cli(tmp_path: Path, pattern: str) -> None:
    art = _make_sample_cutout_png(tmp_path / "echo_art.png", 260, 320)
    out = tmp_path / f"bg_{pattern}.png"
    proc = _run_cli(
        "backdrop",
        "--width", "420",
        "--height", "560",
        "--mode", "pop_diagonal",
        "--stops", "#1C2541,#3A506B,#5BC0BE",
        "--art", str(art),
        "--art-opacity", "0.22",
        "--halftone-corners", "tl:#F7A8BE,br:#62DCE8",
        "--speedlines",
        "--pattern", pattern,
        "--pattern-color", "#FFFFFF",
        "--grain", "0.025",
        "--seed", "42",
        "--out", str(out),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = _assert_single_line_json(proc.stdout)
    assert payload["ok"] is True
    assert payload["halftone_corners"] == ["tl", "br"]
    assert payload["speedlines"] is True
    assert payload["has_art_echo"] is True
    arr = np.array(Image.open(out), dtype=np.float32)
    assert arr.shape == (560, 420, 3)
    assert arr.std() > 15.0


def test_backdrop_halftone_and_speed_at_1080x1440(tmp_path: Path) -> None:
    out_plain = tmp_path / "plain_1080.png"
    out_ht = tmp_path / "ht_1080.png"

    t0 = time.perf_counter()
    poster_craft.render_backdrop(
        width=1080,
        height=1440,
        mode="nocturnal_holo",
        halftone_corners="tl:#F7A8BE,br:#62DCE8",
        speedlines=True,
        pattern="grid",
        grain=0.03,
        seed=7,
        out=str(out_ht),
    )
    elapsed = time.perf_counter() - t0
    assert elapsed < 3.0, f"Full 1080x1440 backdrop took too long: {elapsed:.2f}s"

    poster_craft.render_backdrop(
        width=1080,
        height=1440,
        mode="nocturnal_holo",
        pattern="grid",
        grain=0.03,
        seed=7,
        out=str(out_plain),
    )
    a_plain = np.array(Image.open(out_plain), dtype=np.float32)
    a_ht = np.array(Image.open(out_ht), dtype=np.float32)
    # Top-left corner should shift clearly toward pink halftone dots
    tl_diff = np.abs(a_ht[:180, :180] - a_plain[:180, :180]).mean()
    br_diff = np.abs(a_ht[-180:, -180:] - a_plain[-180:, -180:]).mean()
    assert tl_diff > 8.0
    assert br_diff > 8.0


# ---------------------------------------------------------------------------
# 3. Subcommand: shell
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("style", ["solid", "iridescent_foil", "scallop_lace", "double_line"])
def test_shell_all_styles_with_masthead_and_footer_cli(tmp_path: Path, style: str) -> None:
    out = tmp_path / f"shell_{style}.svg"
    proc = _run_cli(
        "shell",
        "--width", "1080",
        "--height", "1440",
        "--frame-style", style,
        "--border-color", "#E85D75",
        "--border-stops", "#FF9CE3,#A69EFF,#69E6FF,#8CFFD9",
        "--border-width", "22",
        "--ink-color", "#FFFFFF",
        "--bar-color", "#FFFDF9",
        "--left-brand", "ATELIER & CO.",
        "--center-title", "AUTUMN <2026>",
        "--center-sub", "LIMITED PRINT SERIES",
        "--right-mark", "NO. 042",
        "--footer-text", "COLLECTOR EDITION",
        "--out", str(out),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = _assert_single_line_json(proc.stdout)
    assert payload["ok"] is True
    assert payload["has_header"] is True
    assert payload["has_footer"] is True
    _assert_valid_svg_no_external_urls(out, 1080, 1440)
    text = out.read_text(encoding="utf-8")
    assert "shell-masthead" in text
    assert "shell-footer" in text
    assert "ATELIER &amp; CO." in text
    if style == "iridescent_foil":
        assert "linearGradient" in text
    if style == "scallop_lace":
        assert "stroke-dasharray" in text


def test_shell_omits_empty_header_and_footer(tmp_path: Path) -> None:
    out = tmp_path / "shell_minimal.svg"
    res = poster_craft.render_shell(
        width=800,
        height=1000,
        frame_style="solid",
        out=str(out),
    )
    assert res["ok"] is True
    assert res["has_header"] is False
    assert res["has_footer"] is False
    _assert_valid_svg_no_external_urls(out, 800, 1000)
    raw = out.read_text(encoding="utf-8")
    assert "shell-masthead" not in raw
    assert "shell-footer" not in raw
    assert "<text" not in raw


# ---------------------------------------------------------------------------
# 4. Subcommand: merch
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "kind",
    ["acrylic_standee", "star_badge", "round_badge", "scallop_tile", "acrylic_charm"],
)
def test_merch_all_kinds_cli_and_alpha_variance(tmp_path: Path, kind: str) -> None:
    art = _make_sample_cutout_png(tmp_path / "cutout.png")
    out = tmp_path / f"merch_{kind}.png"
    proc = _run_cli(
        "merch",
        "--kind", kind,
        "--in", str(art),
        "--primary", "#3A86FF",
        "--secondary", "#E0F2FE",
        "--accent", "#FFBE0B",
        "--pattern", "gingham",
        "--size", "480",
        "--out", str(out),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = _assert_single_line_json(proc.stdout)
    assert payload["ok"] is True
    assert payload["kind"] == kind
    assert out.is_file()

    with Image.open(out) as im:
        assert im.mode == "RGBA"
        assert im.size == (480, 480)
        arr = np.array(im, dtype=np.uint8)

    alpha = arr[..., 3]
    # Must have transparent exterior AND substantial opaque collectible interior
    assert int((alpha == 0).sum()) > 480 * 480 * 0.08
    assert int((alpha > 200).sum()) > 480 * 480 * 0.12
    # Must have real color variance inside visible pixels
    visible_rgb = arr[alpha > 40, :3].astype(np.float32)
    assert float(visible_rgb.std()) > 22.0

    if kind == "acrylic_standee":
        # Translucent flange/baseplate must have intermediate alpha pixels
        mid_alpha = int(((alpha > 30) & (alpha < 210)).sum())
        assert mid_alpha > 1500
        # Bottom baseplate region should contain non-transparent pixels
        assert int((alpha[int(480 * 0.84):int(480 * 0.94), :] > 40).sum()) > 400


@pytest.mark.parametrize("pattern", ["gingham", "stripe", "glitter", "solid"])
def test_merch_all_patterns_python_api(tmp_path: Path, pattern: str) -> None:
    art = _make_sample_cutout_png(tmp_path / "art_pat.png", 260, 320)
    out = tmp_path / f"badge_{pattern}.png"
    res = poster_craft.render_merch(
        kind="round_badge",
        inp=str(art),
        primary="#9B5DE5",
        secondary="#F3E8FF",
        accent="#00F5D4",
        pattern=pattern,
        size=360,
        out=str(out),
    )
    assert res["ok"] is True
    arr = np.array(Image.open(out), dtype=np.uint8)
    assert arr.shape == (360, 360, 4)
    assert float(arr[arr[..., 3] > 80, :3].std()) > 18.0


def test_merch_rejects_fully_transparent_input(tmp_path: Path) -> None:
    blank = _make_blank_transparent_png(tmp_path / "blank.png")
    out = tmp_path / "fail.png"
    with pytest.raises(ValueError, match="no visible"):
        poster_craft.render_merch(kind="acrylic_standee", inp=str(blank), out=str(out))


# ---------------------------------------------------------------------------
# 5. Subcommand: card
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "kind,w,h",
    [
        ("social_card", 460, 540),
        ("laser_ticket", 900, 300),
        ("cd_jewel", 500, 500),
    ],
)
def test_card_all_kinds_with_and_without_image_cli(tmp_path: Path, kind: str, w: int, h: int) -> None:
    art = _make_sample_cutout_png(tmp_path / "card_art.png", 220, 220)

    # Without image
    out_plain = tmp_path / f"card_{kind}_plain.svg"
    proc1 = _run_cli(
        "card",
        "--kind", kind,
        "--width", str(w),
        "--height", str(h),
        "--primary", "#FF6B6B",
        "--secondary", "#4ECDC4",
        "--accent", "#FFE66D",
        "--ink", "#292F36",
        "--title", "STUDIO ARCHIVE",
        "--tag", "EDITION 01",
        "--subtitle", "PRESSING & COLLECTIBLE",
        "--shadow-color", "#292F36",
        "--out", str(out_plain),
    )
    assert proc1.returncode == 0, proc1.stdout + proc1.stderr
    p1 = _assert_single_line_json(proc1.stdout)
    assert p1["ok"] is True
    assert p1["embedded_image"] is False
    _assert_valid_svg_no_external_urls(out_plain, w, h)

    # With embedded local image (base64 data URI, zero external URLs)
    out_img = tmp_path / f"card_{kind}_img.svg"
    proc2 = _run_cli(
        "card",
        "--kind", kind,
        "--width", str(w),
        "--height", str(h),
        "--image", str(art),
        "--title", "CUSTOM <ART>",
        "--out", str(out_img),
    )
    assert proc2.returncode == 0, proc2.stdout + proc2.stderr
    p2 = _assert_single_line_json(proc2.stdout)
    assert p2["ok"] is True
    assert p2["embedded_image"] is True
    _assert_valid_svg_no_external_urls(out_img, w, h)
    svg_txt = out_img.read_text(encoding="utf-8")
    assert "data:image/png;base64," in svg_txt


# ---------------------------------------------------------------------------
# 6. Subcommand: ornament
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "kind",
    ["cross_stitch", "sparkles", "scallop_lace", "orbital_swoosh", "memphis_pop"],
)
def test_ornament_all_kinds_cli(tmp_path: Path, kind: str) -> None:
    out = tmp_path / f"orn_{kind}.svg"
    proc = _run_cli(
        "ornament",
        "--kind", kind,
        "--width", "600",
        "--height", "300",
        "--primary", "#00BBF9",
        "--secondary", "#F15BB5",
        "--accent", "#FEE440",
        "--ink", "#3A2E39",
        "--seed", "19",
        "--out", str(out),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = _assert_single_line_json(proc.stdout)
    assert payload["ok"] is True
    assert payload["kind"] == kind
    root = _assert_valid_svg_no_external_urls(out, 600, 300)
    # Ensure non-empty drawing primitives
    assert len(list(root)) >= 1


def test_ornament_orbital_swoosh_layer_splitting(tmp_path: Path) -> None:
    out_back = tmp_path / "orbit_back.svg"
    out_front = tmp_path / "orbit_front.svg"
    out_both = tmp_path / "orbit_both.svg"

    poster_craft.render_ornament(kind="orbital_swoosh", layer="back", out=str(out_back))
    poster_craft.render_ornament(kind="orbital_swoosh", layer="front", out=str(out_front))
    poster_craft.render_ornament(kind="orbital_swoosh", layer="both", out=str(out_both))

    for p in (out_back, out_front, out_both):
        _assert_valid_svg_no_external_urls(p, 600, 300)

    t_back = out_back.read_text(encoding="utf-8")
    t_front = out_front.read_text(encoding="utf-8")
    t_both = out_both.read_text(encoding="utf-8")

    assert 'id="orbital-back"' in t_back and 'id="orbital-front"' not in t_back
    assert 'id="orbital-front"' in t_front and 'id="orbital-back"' not in t_front
    assert 'id="orbital-back"' in t_both and 'id="orbital-front"' in t_both


def test_ornament_seed_determinism(tmp_path: Path) -> None:
    a1 = tmp_path / "s1.svg"
    a2 = tmp_path / "s2.svg"
    b1 = tmp_path / "s3.svg"
    poster_craft.render_ornament(kind="sparkles", seed=77, out=str(a1))
    poster_craft.render_ornament(kind="sparkles", seed=77, out=str(a2))
    poster_craft.render_ornament(kind="sparkles", seed=99, out=str(b1))
    assert a1.read_text(encoding="utf-8") == a2.read_text(encoding="utf-8")
    assert a1.read_text(encoding="utf-8") != b1.read_text(encoding="utf-8")
