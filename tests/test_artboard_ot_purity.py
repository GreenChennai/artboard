"""Phase 5 purity gate for skills/artboard-ot/SKILL.md.

Verifies that the Only Tool skill stays strictly tool-only:
1. Valid YAML frontmatter (name/version/description).
2. Zero forbidden design-methodology tokens or paths.
3. Every referenced ``*.py`` script exists in ``scripts/``.
4. All required core & V2.2.3 tools are documented.
5. Token-efficient size (<= 12 KB).
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_MD = ROOT / "skills" / "artboard-ot" / "SKILL.md"
SCRIPTS_DIR = ROOT / "scripts"

FORBIDDEN_TOKENS = [
    # Paths / scripts
    "references/",
    "style_router",
    "styles-registry",
    "moods-registry",
    "check_slop",
    "check_design",
    "check_compliance",
    "design-core",
    "guardrails",
    "design-thinking",
    "design-review-rubric",
    "china-aesthetic",
    "international-design",
    "mood-system",
    "styles-catalog",
    "client-override",
    "composition.md",
    "design_ledger",
    # Prescriptive aesthetic prose
    "70/20/10",
    "最多三款字体",
    "AI味",
    "排版套路",
    "审美原则",
    "色板搭配",
    "留白比例",
    "设计方法论",
]

REQUIRED_SCRIPTS = [
    # Environment & scaffolding
    "preflight.py",
    "configure.py",
    "calc_size.py",
    "scaffold.py",
    "fetch_font.py",
    "add_font.py",
    "offline_pack.py",
    "pack.py",
    # Export & mechanical verification
    "export.py",
    "export_fallback.py",
    "check_overflow.py",
    "ai_export.py",
    "to_vector.py",
    "compare.py",
    "polish_slice.py",
    # V2.2.3 perceptual gradients
    "gradient_engine.py",
    # V2.2.3 3D studio
    "three_studio.py",
    # V2.2.3 glyph tools
    "glyph_art.py",
    "glyph.py",
    "typeset.py",
    # V2.2.3 procedural textures
    "procedural_fx.py",
    "procedural_svg.py",
    "shader_fx.py",
    # V2.2.3 ROI shader & popout
    "roi_shader.py",
    "popout_compose.py",
    "cutout.py",
    "imageops.py",
    "pixel.py",
    "extract_parts.py",
    # Utilities / maps / video
    "qr.py",
    "fetch_svg.py",
    "render_video_seek.py",
    "contact_sheet.py",
    "sfx_synth.py",
    "mux_video.py",
    "beat_sheet.py",
    "check_motion.py",
    "map_tiles.py",
    "render_3d.py",
    "render_3d_vec.py",
    "svg_map.py",
]

REQUIRED_CONTRACT_TOKENS = [
    "PNG",
    "JPG",
    "WebP",
    "PDF",
    "SVG",
    "AI",
    "EPS",
    "GIF",
    "MP4",
    "--slice-vertical",
    "--uniform-lightness",
    "--fade-edge",
    "--dither",
    "--transparent",
    "--trim",
    "--camera",
    "--model",
    "--script",
    "--points",
    "--border-width 0",
    "--offset-shadow",
    "text-3d",
    "glass-ring",
    "chrome-blob",
    "clay-shapes",
    "wireframe-vortex",
    "podium-stage",
    "crystal-prism",
    "piano-stage",
    "ransom",
    "sticker",
    "halftone-word",
    "arch-extrude",
    "stroke-split",
    "brush-stroke",
    "torn-paper",
    "paper-crumple",
    "riso-grain",
    "ascii-field",
    "rough-frame",
    "thermal",
    "op-wave",
    "halftone",
    "dither",
    "duotone",
    "glitch-rgb",
    "crt-scanlines",
    "hud-tint",
    "die-cut",
    "frame-popout",
    "vendor/three/",
    "vendor/shaders/",
    "assets/vendor/echarts.min.js",
    "assets/vendor/gsap.min.js",
    "assets/vendor/artboard-clock.js",
    "assets/vendor/motion_lib.js",
    "fonts/",
    "ARTBOARD_SCRIPTS",
]

REQUIRED_VENDOR_PATHS = [
    "vendor/three/",
    "vendor/shaders/",
    "assets/vendor/echarts.min.js",
    "assets/vendor/gsap.min.js",
    "assets/vendor/artboard-clock.js",
    "assets/vendor/motion_lib.js",
    "fonts/",
]


def _text() -> str:
    assert SKILL_MD.is_file(), f"missing {SKILL_MD}"
    return SKILL_MD.read_text(encoding="utf-8")


def _frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = re.match(r"\A---\s*\n(.*?)\n---\s*\n(.*)\Z", text, re.DOTALL)
    assert match, "SKILL.md must start with a YAML frontmatter block"
    raw, body = match.group(1), match.group(2)
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(raw)
        assert isinstance(data, dict), "frontmatter must be a mapping"
    except ImportError:  # minimal fallback for simple key: value frontmatter
        data = {}
        for line in raw.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                data[key.strip()] = value.strip()
    return {str(k): str(v) for k, v in data.items()}, body


def test_frontmatter_valid():
    data, body = _frontmatter(_text())
    assert data.get("name") == "artboard-ot"
    assert data.get("version") == "2.2.9"
    desc = data.get("description", "")
    assert desc.strip(), "description must not be empty"
    assert "Only Tool" in desc
    assert "ZERO design methodology" in desc
    assert body.strip()


def test_no_forbidden_methodology_tokens():
    text = _text().lower()
    hits = [token for token in FORBIDDEN_TOKENS if token.lower() in text]
    assert not hits, f"forbidden methodology tokens found in SKILL.md: {hits}"


def test_no_references_or_aesthetic_directories_referenced():
    text = _text()
    # No markdown links or raw paths into references/ or styles/moods catalogs.
    assert not re.search(r"references[/\\]", text, re.IGNORECASE)
    assert not re.search(r"\bstyl(?:e|es)[-_/](?:router|catalog)", text, re.IGNORECASE)
    assert not re.search(r"\bmood(?:s)?[-_/](?:registry|system)", text, re.IGNORECASE)


def test_every_referenced_python_script_exists():
    text = _text()
    referenced = sorted(set(re.findall(r"[A-Za-z0-9_\-]+\.py\b", text)))
    assert referenced, "SKILL.md must reference deterministic CLI scripts"
    missing = [name for name in referenced if not (SCRIPTS_DIR / name).is_file()]
    assert not missing, f"SKILL.md references scripts that do not exist: {missing}"


def test_required_tool_coverage():
    text = _text()
    missing = []
    for name in REQUIRED_SCRIPTS:
        if name not in text:
            missing.append(name)
        if not (SCRIPTS_DIR / name).is_file():
            missing.append(f"{name} (missing on disk)")
    assert not missing, f"required tools missing from SKILL.md/scripts: {missing}"


def test_required_cli_contract_tokens_present():
    text = _text()
    missing = [token for token in REQUIRED_CONTRACT_TOKENS if token not in text]
    assert not missing, f"required CLI contract tokens missing: {missing}"


def test_offline_vendor_paths_exist():
    text = _text()
    missing_doc = [p for p in REQUIRED_VENDOR_PATHS if p not in text]
    assert not missing_doc, f"vendor paths missing from SKILL.md: {missing_doc}"
    missing_disk = [p for p in REQUIRED_VENDOR_PATHS if not (ROOT / p.rstrip("/")).exists()]
    assert not missing_disk, f"vendor paths missing on disk: {missing_disk}"


def test_size_discipline():
    size = SKILL_MD.stat().st_size
    assert size <= 12 * 1024, f"SKILL.md too large: {size} bytes (limit 12288)"


def test_has_mode_declaration_and_path_resolution():
    text = _text()
    assert "ARTBOARD_SCRIPTS" in text
    assert "<skill_dir>/../../scripts" in text
    assert "<skill_dir>/scripts" in text
    assert "$SCRIPTS/<tool>.py" in text
    assert "--help" in text
    assert "完全交由调用方" in text


def test_only_tool_skill_file_location():
    assert SKILL_MD.as_posix().endswith("skills/artboard-ot/SKILL.md")
    files = sorted(p.name for p in (ROOT / "skills" / "artboard-ot").iterdir())
    assert files == ["SKILL.md"], f"artboard-ot skill must contain only SKILL.md: {files}"
