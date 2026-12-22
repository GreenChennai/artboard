# -*- coding: utf-8 -*-
"""Unit & CLI tests for V2.5 scripts/character_stage.py."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import character_stage as cs  # noqa: E402


def _make_synthetic_character(w: int = 420, h: int = 640) -> Image.Image:
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im, "RGBA")
    # Head
    d.ellipse((135, 45, 285, 195), fill=(255, 224, 212, 255))
    # Hair & cat ears
    d.polygon([(145, 70), (168, 12), (200, 62)], fill=(125, 92, 185, 255))
    d.polygon([(275, 70), (252, 12), (220, 62)], fill=(125, 92, 185, 255))
    d.pieslice((128, 36, 292, 175), 175, 365, fill=(125, 92, 185, 255))
    # Eyes
    d.ellipse((168, 108, 194, 134), fill=(48, 30, 82, 255))
    d.ellipse((226, 108, 252, 134), fill=(48, 30, 82, 255))
    d.ellipse((174, 112, 184, 122), fill=(255, 255, 255, 255))
    d.ellipse((232, 112, 242, 122), fill=(255, 255, 255, 255))
    # Dress & torso
    d.polygon([(165, 192), (255, 192), (335, 590), (85, 590)], fill=(238, 105, 148, 255))
    d.rectangle((188, 230, 232, 310), fill=(255, 236, 170, 255))
    return im


def test_rim_light_brightens_lit_edge_and_preserves_alpha():
    char = _make_synthetic_character()
    lit = cs.add_rim_light(char, rim_color="#FFFFFF", glow_color="#69E6FF", strength=0.95, sticker_border=6)
    assert lit.mode == "RGBA"
    assert lit.width >= 200 and lit.height >= 500
    a = np.array(lit.getchannel("A"))
    assert int((a > 200).sum()) > 15000
    assert int((a == 0).sum()) > 1000  # still transparent outside


@pytest.mark.parametrize("frame_style", ["ticket", "card", "scallop", "arch", "gem_panel"])
def test_popout_stage_all_frame_styles(frame_style: str):
    char = _make_synthetic_character()
    out = cs.render_popout_stage(
        char,
        width=520,
        height=680,
        frame_style=frame_style,
        bg_text="RAY",
        palette="#F06584,#69E6FF,#FFE694,#2D1E3E",
        gem_preset="gem_prism_holo",
    )
    assert out.mode == "RGBA"
    assert out.size == (520, 680)
    arr = np.array(out)
    # Top pop-out zone (y < 140) must have opaque character pixels breaking out above frame!
    top_zone_alpha = arr[:140, :, 3]
    assert int((top_zone_alpha > 180).sum()) > 800, f"No pop-out pixels detected for {frame_style}"
    # Transparent corners outside container
    assert int(arr[2, 2, 3]) == 0


@pytest.mark.parametrize("crop_mode", ["thigh", "waist"])
def test_popout_stage_bold_truncation_modes(crop_mode: str):
    char = _make_synthetic_character()
    out = cs.render_popout_stage(
        char, width=520, height=680, frame_style="ticket",
        bg_text="RAY", crop_mode=crop_mode, gem_preset="gem_peach_opal",
    )
    assert out.size == (520, 680)
    arr = np.array(out)
    assert int((arr[:140, :, 3] > 180).sum()) > 1000
    assert int(arr[2, 2, 3]) == 0


def test_generate_character_variants_all_four(tmp_path: Path):
    char = _make_synthetic_character()
    outs = cs.generate_character_variants(char, str(tmp_path), palette="#F06584,#69E6FF,#FFE694,#2D1E3E")
    assert set(outs.keys()) == {"chibi_bust", "macro_eye_strip", "silhouette_pop", "duotone_vignette"}
    for kind, fp in outs.items():
        p = Path(fp)
        assert p.exists(), f"Missing {kind}"
        im = Image.open(p)
        assert im.mode == "RGBA"
        assert im.width >= 160 and im.height >= 120


@pytest.mark.parametrize("preset", ["gem_prism_holo", "gem_ruby_cherry", "gem_aqua_sapphire", "gem_peach_opal"])
def test_gem_frame_hollow_and_filled(preset: str):
    hollow = cs.render_gem_frame(width=400, height=500, gem_preset=preset, border_px=22)
    assert hollow.size == (400, 500)
    a = np.array(hollow.getchannel("A"))
    # Center window is transparent when src is None
    assert int(a[250, 200]) == 0
    # Border ring is opaque
    assert int(a[16, 200]) > 220

    char = _make_synthetic_character()
    filled = cs.render_gem_frame(width=400, height=500, gem_preset=preset, border_px=22, src=char)
    af = np.array(filled.getchannel("A"))
    assert int((af[80:420, 80:320] > 180).sum()) > 10000


def test_cli_roundtrip_and_schema(tmp_path: Path):
    hero = tmp_path / "hero.png"
    _make_synthetic_character().save(hero)

    # --schema contract
    r_schema = subprocess.run(
        [sys.executable, str(SCRIPTS / "character_stage.py"), "--schema"],
        capture_output=True, text=True, check=True,
    )
    sc = json.loads(r_schema.stdout.strip())
    assert sc["ok"] is True
    assert "popout" in sc["schema"]["subcommands"]

    # popout CLI
    out_pop = tmp_path / "pop.png"
    r_pop = subprocess.run(
        [sys.executable, str(SCRIPTS / "character_stage.py"), "popout",
         "--in", str(hero), "--out", str(out_pop), "--frame-style", "ticket", "--bg-text", "STAR"],
        capture_output=True, text=True, check=True,
    )
    payload = json.loads(r_pop.stdout.strip())
    assert payload["ok"] is True
    assert out_pop.exists()

    # variants CLI
    vdir = tmp_path / "vars"
    r_var = subprocess.run(
        [sys.executable, str(SCRIPTS / "character_stage.py"), "variants",
         "--in", str(hero), "--out-dir", str(vdir)],
        capture_output=True, text=True, check=True,
    )
    vp = json.loads(r_var.stdout.strip())
    assert vp["ok"] is True
    assert len(vp["files"]) == 4
