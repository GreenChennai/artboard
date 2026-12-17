import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
FONTS = ROOT / "fonts"

TMP = Path(tempfile.mkdtemp(prefix="artboard_v223_"))
atexit.register(shutil.rmtree, TMP, ignore_errors=True)


# --------------------------------------------------------------------------- #
# 素材路径：外部实验目录存在时沿用；不存在（如干净检出/外部素材已清理）则
# 在临时目录用 Pillow + numpy 确定性合成测试图，保证本测试文件零外部依赖。
# --------------------------------------------------------------------------- #
EXTERNAL_ASSETS = Path(r"D:\Github\_research\v223_work\replications\assets")
EXTERNAL_SAMPLES = Path(r"D:\Github\_research\v223_work\craft_samples")


def _synth_r2(path: Path, width: int = 864, height: int = 1152) -> None:
    """R2 综合测试图：渐变 + 高对比主体/几何块，864×1152（ROI 像素坐标依赖此尺寸）。"""
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    u, v = xx / width, yy / height
    # 高变化渐变 + 周期性条纹，保证所有着色器在各 ROI 内都有明显输入差异
    stripe = 26.0 * np.sin((xx + yy) * 0.085) + 18.0 * np.cos((xx - yy) * 0.045)
    r = np.clip(40 + 175 * u + 55 * v + stripe, 0, 255)
    g = np.clip(35 + 90 * np.sin(2.0 * np.pi * v * 1.7) + 120 * (1 - u) + stripe * 0.7, 0, 255)
    b = np.clip(110 + 120 * np.sin(2.0 * np.pi * (u + v) * 0.9) + 45 * (1 - v) - stripe * 0.5, 0, 255)
    base = np.stack([r, g, b], axis=-1).astype(np.uint8)
    img = Image.fromarray(base, "RGB")
    d = ImageDraw.Draw(img)
    # 明亮太阳与深色山形（高对比几何/风景）
    d.ellipse((520, 90, 800, 370), fill=(255, 196, 64))
    d.polygon([(0, 760), (180, 520), (330, 700), (500, 430), (700, 690), (864, 500), (864, 760)],
              fill=(26, 28, 48))
    # 居中人物剪影：深发、暖肤、青蓝服装（与背景强对比）
    d.ellipse((350, 520, 520, 680), fill=(36, 28, 46))          # hair
    d.ellipse((383, 565, 502, 720), fill=(246, 205, 172))       # face
    d.rounded_rectangle((330, 720, 545, 1030), radius=52, fill=(20, 132, 168))
    d.rounded_rectangle((368, 760, 507, 850), radius=18, fill=(255, 92, 120))
    # 左下与右下补充高对比条块（覆盖多 ROI 区域）
    d.rectangle((40, 900, 430, 1090), fill=(238, 72, 110))
    d.rectangle((470, 780, 834, 1030), fill=(60, 204, 224))
    d.polygon([(60, 1040), (400, 820), (430, 1090), (100, 1120)], fill=(250, 208, 70))
    d.ellipse((600, 300, 820, 520), outline=(255, 255, 255), width=14)
    d.line((60, 60, 804, 1100), fill=(255, 255, 255), width=5)
    img.save(path, "JPEG", quality=94, subsampling=0)


def _synth_portrait(path: Path, width: int, height: int, bg, jacket, accent, hair=(30, 24, 38)) -> None:
    """R4/R5 人像测试图：近纯色微渐变背景（可泛洪抠图）+ 大而清晰的前景人像主体。"""
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    # 背景在角点颜色 ±10 内缓慢变化：边界泛洪(容差 46)可完整识别并去除
    wave = 8.0 * np.sin(xx / width * np.pi) + 6.0 * np.cos(yy / height * np.pi)
    base = np.empty((height, width, 3), dtype=np.float32)
    for i in range(3):
        base[..., i] = np.clip(bg[i] + wave, 0, 255)
    img = Image.fromarray(base.astype(np.uint8), "RGB")
    d = ImageDraw.Draw(img)
    # 主体包围盒：约居中、四周保留明显背景边（供抠图/破框/阴影）
    cx = width // 2
    top = int(height * 0.11)
    head_w = int(width * 0.34)
    head_h = int(height * 0.30)
    body_top = top + head_h - int(height * 0.06)
    body_w = int(width * 0.58)
    body_h = int(height * 0.56)
    # 头发 + 脸 + 脖颈
    d.ellipse((cx - head_w // 2, top, cx + head_w // 2, top + head_h), fill=hair)
    d.ellipse((cx - int(head_w * 0.41), top + int(head_h * 0.18),
               cx + int(head_w * 0.41), top + int(head_h * 0.96)), fill=(245, 202, 168))
    d.rounded_rectangle((cx - int(head_w * 0.15), top + int(head_h * 0.78),
                         cx + int(head_w * 0.15), body_top + 40), radius=24, fill=(232, 184, 150))
    # 高对比五官（墨镜 + 唇 + 高光）
    d.rounded_rectangle((cx - int(head_w * 0.33), top + int(head_h * 0.43),
                         cx + int(head_w * 0.33), top + int(head_h * 0.62)), radius=20, fill=(16, 18, 26))
    d.ellipse((cx - int(head_w * 0.24), top + int(head_h * 0.50),
               cx - int(head_w * 0.05), top + int(head_h * 0.58)), fill=accent)
    d.ellipse((cx + int(head_w * 0.05), top + int(head_h * 0.50),
               cx + int(head_w * 0.24), top + int(head_h * 0.58)), fill=accent)
    d.ellipse((cx - int(head_w * 0.10), top + int(head_h * 0.75),
               cx + int(head_w * 0.10), top + int(head_h * 0.80)), fill=(206, 58, 92))
    # 外套主体（大色块 + 高光/图案）
    d.rounded_rectangle((cx - body_w // 2, body_top, cx + body_w // 2, body_top + body_h),
                        radius=int(width * 0.10), fill=jacket)
    d.rounded_rectangle((cx - int(body_w * 0.33), body_top + int(body_h * 0.08),
                         cx + int(body_w * 0.33), body_top + int(body_h * 0.72)),
                        radius=int(width * 0.05), fill=accent)
    d.polygon([(cx, body_top + int(body_h * 0.14)),
               (cx + int(body_w * 0.26), body_top + int(body_h * 0.38)),
               (cx, body_top + int(body_h * 0.62)),
               (cx - int(body_w * 0.26), body_top + int(body_h * 0.38))],
              fill=(250, 248, 240))
    # 手臂与胸前高光（连在主体上，不触边）
    for sign in (-1, 1):
        d.rounded_rectangle((cx + sign * int(body_w * 0.47) - 42, body_top + int(body_h * 0.12),
                             cx + sign * int(body_w * 0.47) + 42, body_top + int(body_h * 0.72)),
                            radius=40, fill=hair)
    img.save(path, "JPEG", quality=94, subsampling=0)


ASSETS = EXTERNAL_ASSETS
SAMPLES = EXTERNAL_SAMPLES
R2 = ASSETS / "r2_brain_cloud.jpg"
R4 = ASSETS / "r4_singer.jpg"
R5 = ASSETS / "r5_fashion_model.jpg"
if not (R2.is_file() and R4.is_file() and R5.is_file()):
    ASSETS = TMP / "assets"
    ASSETS.mkdir(parents=True, exist_ok=True)
    R2, R4, R5 = ASSETS / "r2_brain_cloud.jpg", ASSETS / "r4_singer.jpg", ASSETS / "r5_fashion_model.jpg"
    if not R2.is_file():
        _synth_r2(R2)
    if not R4.is_file():
        _synth_portrait(R4, 1200, 1600, bg=(238, 232, 220), jacket=(224, 48, 98),
                        accent=(255, 214, 64))
    if not R5.is_file():
        _synth_portrait(R5, 1100, 1500, bg=(206, 224, 231), jacket=(250, 196, 56),
                        accent=(214, 60, 150), hair=(44, 32, 58))
if not SAMPLES.is_dir():
    SAMPLES = TMP / "samples"
    SAMPLES.mkdir(parents=True, exist_ok=True)


def run_tool(script: str, *args, env: dict | None = None) -> subprocess.CompletedProcess:
    merged_env = dict(os.environ)
    merged_env["PYTHONIOENCODING"] = "utf-8"
    if env:
        merged_env.update(env)
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *[str(a) for a in args]],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=merged_env,
        cwd=str(ROOT),
    )


def run_ok(tc: unittest.TestCase, script: str, *args) -> tuple[dict, subprocess.CompletedProcess]:
    proc = run_tool(script, *args)
    tc.assertEqual(
        proc.returncode, 0,
        msg=f"{script} {' '.join(str(a) for a in args)}\nstdout: {proc.stdout}\nstderr: {proc.stderr}",
    )
    lines = proc.stdout.strip().splitlines()
    tc.assertEqual(len(lines), 1, msg=f"stdout 必须是单行 JSON: {proc.stdout!r}")
    data = json.loads(lines[0])
    tc.assertIs(data.get("ok"), True, msg=f"JSON 未返回 ok=true: {data}")
    return data, proc


def run_fail(tc: unittest.TestCase, script: str, *args) -> dict:
    proc = run_tool(script, *args)
    tc.assertEqual(
        proc.returncode, 1,
        msg=f"{script} {' '.join(str(a) for a in args)} 应失败并退出 1，实际 {proc.returncode}\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}",
    )
    out = proc.stdout.strip()
    tc.assertTrue(out, msg="失败时 stdout 仍应输出单行 JSON")
    lines = out.splitlines()
    tc.assertEqual(len(lines), 1, msg=f"失败时 stdout 必须是单行 JSON: {proc.stdout!r}")
    obj = json.loads(lines[0])
    tc.assertIs(obj.get("ok"), False)
    tc.assertIsInstance(obj.get("error"), str)
    tc.assertTrue(obj.get("error"), msg=f"错误码为空: {obj}")
    return obj


def assert_svg_valid(tc: unittest.TestCase, path: Path, min_bytes: int = 200) -> str:
    tc.assertTrue(path.is_file(), msg=f"SVG 不存在: {path}")
    data = path.read_bytes()
    tc.assertGreater(len(data), min_bytes, msg=f"SVG 文件过小: {len(data)}")
    text = data.decode("utf-8")
    root = ET.fromstring(text)
    tc.assertTrue(root.tag.endswith("svg"), msg=f"根节点不是 svg: {root.tag}")
    tc.assertTrue(any(k.split("}")[-1] == "width" for k in root.attrib), "缺少 width")
    tc.assertTrue(any(k.split("}")[-1] == "height" for k in root.attrib), "缺少 height")
    tags = [c.tag.split("}")[-1] for c in root.iter()]
    tc.assertTrue(
        any(t in ("path", "polygon", "circle", "ellipse", "text", "rect", "use", "g") for t in tags),
        msg="SVG 中没有任何图形/文本元素",
    )
    return text


def assert_rgba_png(
    tc: unittest.TestCase,
    path: Path,
    *,
    require_transparency: bool = True,
    min_alpha_max: float = 0.85,
    min_coverage: float = 0.01,
    min_size: tuple[int, int] = (16, 16),
    min_bytes: int = 300,
    min_rgb_std: float = 0.01,
) -> np.ndarray:
    tc.assertTrue(path.is_file(), msg=f"PNG 不存在: {path}")
    tc.assertGreater(path.stat().st_size, min_bytes, msg="PNG 文件过小")
    im = Image.open(path)
    tc.assertEqual(im.format, "PNG")
    tc.assertEqual(im.mode, "RGBA", msg=f"期望 RGBA，实际 {im.mode}")
    tc.assertGreaterEqual(im.width, min_size[0])
    tc.assertGreaterEqual(im.height, min_size[1])
    arr = np.asarray(im, dtype=np.float32) / 255.0
    alpha = arr[..., 3]
    rgb = arr[..., :3]
    tc.assertGreater(float(alpha.max()), min_alpha_max, msg="alpha 最大值过低（主体为空？）")
    if require_transparency:
        tc.assertLess(float(alpha.min()), 0.9, msg="PNG 没有真实透明区域")
    coverage = float((alpha > 0.05).mean())
    tc.assertGreater(coverage, min_coverage, msg=f"可见像素覆盖率过低: {coverage}")
    tc.assertGreater(float(alpha.std()), 0.01, msg="alpha 缺乏变化")
    if min_rgb_std > 0.0:
        vis = rgb[alpha > 0.05]
        tc.assertGreater(float(vis.std()), min_rgb_std, msg="可见像素 RGB 缺乏变化")
    return arr


def assert_rgb_png(tc: unittest.TestCase, path: Path, min_size=(16, 16)) -> np.ndarray:
    tc.assertTrue(path.is_file(), msg=f"PNG 不存在: {path}")
    tc.assertGreater(path.stat().st_size, 300)
    im = Image.open(path)
    tc.assertEqual(im.format, "PNG")
    tc.assertEqual(im.mode, "RGB")
    tc.assertGreaterEqual(im.width, min_size[0])
    tc.assertGreaterEqual(im.height, min_size[1])
    arr = np.asarray(im, dtype=np.float32) / 255.0
    tc.assertGreater(float(arr.std()), 0.01, msg="RGB 图像缺乏像素变化")
    return arr


# --------------------------------------------------------------------------- #
# 1. glyph_art.py —— 5 种艺术字形模式（中文 & 英文 / SVG & transparent RGBA PNG）
# --------------------------------------------------------------------------- #
class TestGlyphArt(unittest.TestCase):
    MODES = {
        "ransom": {
            "zh": ["--text", "时光", "--patch", "torn", "--palette", "#FFE66D,#FF6B6B,#4ECDC4"],
            "en": ["--text", "TIME", "--patch", "rect", "--palette", "#FFE66D,#4ECDC4,#B8B8FF"],
        },
        "sticker": {
            "zh": ["--text", "*你好*世界", "--border", "16", "--inner-border", "6", "--shadow", "7,9"],
            "en": ["--text", "HELLO *WORLD*", "--border", "14", "--inner-border", "5"],
        },
        "halftone-word": {
            "zh": ["--text", "半调", "--dot-pitch", "12", "--angle", "45"],
            "en": ["--text", "ASCII", "--dot-pitch", "11", "--halo-color", "#4ECDC4"],
        },
        "arch-extrude": {
            "zh": ["--text", "时光机", "--arc-deg", "35", "--gradient", "#FFD93D,#FF6B35"],
            "en": ["--text", "TIME", "--curve", "wave", "--extrude-x", "7", "--extrude-y", "9"],
        },
        "stroke-split": {
            "zh": ["--text", "拆解记忆", "--accent-chars", "解忆", "--glitch-slices", "4"],
            "en": ["--text", "SPLIT", "--accent-chars", "LI", "--scatter-rot", "4", "--scatter-px", "4"],
        },
    }

    def test_all_modes_chinese_and_english_svg_and_png(self):
        self.assertTrue((FONTS / "zcool-kuaile").is_dir(), "缺少本地字体 fonts/zcool-kuaile")
        for mode, texts in self.MODES.items():
            for lang in ("zh", "en"):
                with self.subTest(mode=mode, lang=lang):
                    svg = TMP / f"glyph_{mode}_{lang}.svg"
                    png = TMP / f"glyph_{mode}_{lang}.png"
                    args = texts[lang]
                    d_svg, _ = run_ok(self, "glyph_art.py", mode, *args, "--size", "112",
                                      "--font", "zcool-kuaile", "--out", svg)
                    d_png, _ = run_ok(self, "glyph_art.py", mode, *args, "--size", "112",
                                      "--font", "zcool-kuaile", "--out", png)
                    self.assertEqual(d_svg["format"], "svg")
                    self.assertEqual(d_png["format"], "png")
                    text = assert_svg_valid(self, svg)
                    self.assertGreater(d_svg["bytes"], 200)
                    self.assertIn("<svg", text)
                    if mode == "ransom":
                        self.assertIn("data-char", text)
                    elif mode == "halftone-word":
                        self.assertIn("<circle", text)
                    elif mode == "arch-extrude":
                        self.assertIn("data-layer=\"extrude\"", text)
                        if "--gradient" in args:
                            self.assertIn("gradient", text.lower())
                    elif mode == "stroke-split":
                        self.assertIn("data-contour", text)
                    assert_rgba_png(self, png, min_coverage=0.005, min_alpha_max=0.8)
                    self.assertGreater(d_png["bytes"], 500)

    def test_local_font_path_resolution(self):
        font_path = FONTS / "lxgw-wenkai" / "LXGWWenKai-Regular.ttf"
        self.assertTrue(font_path.is_file(), msg=f"缺少字体文件: {font_path}")
        out = TMP / "glyph_local_font_path.svg"
        d, _ = run_ok(self, "glyph_art.py", "sticker", "--text", "本地字体*路径*",
                      "--font", str(font_path), "--out", out, "--size", "96")
        self.assertTrue(d["ok"])
        text = assert_svg_valid(self, out)
        self.assertIn("<path", text)

    def test_missing_font_fails_closed(self):
        obj = run_fail(self, "glyph_art.py", "ransom", "--text", "X",
                       "--font", "definitely-no-such-font-slug", "--out", TMP / "x.svg")
        self.assertEqual(obj["error"], "FONT_NOT_FOUND")


# --------------------------------------------------------------------------- #
# 2. procedural_fx.py —— 7 种效果（非空输出 + --seed 逐字节确定）
# --------------------------------------------------------------------------- #
class TestProceduralFx(unittest.TestCase):
    def test_brush_stroke_presets_and_determinism(self):
        presets = [
            ("highlighter", ["--color", "#FFE95C", "--opacity", "0.55"]),
            ("dry-brush", ["--color", "#222222"]),
            ("underline-loop", ["--variant", "loop", "--color", "#E63946"]),
            ("scribble", ["--color", "#1D1A17"]),
        ]
        for i, (preset, extra) in enumerate(presets):
            with self.subTest(preset=preset):
                ext = "svg" if preset == "underline-loop" else "png"
                out_a = TMP / f"brush_{i}_a.{ext}"
                out_b = TMP / f"brush_{i}_b.{ext}"
                base = ["brush-stroke", "--preset", preset, "--width", "420", "--height", "150",
                        "--seed", "11"] + extra
                d1, _ = run_ok(self, "procedural_fx.py", *base, "--out", out_a)
                d2, _ = run_ok(self, "procedural_fx.py", *base, "--out", out_b)
                self.assertEqual(out_a.read_bytes(), out_b.read_bytes(), "同 seed 输出应逐字节一致")
                self.assertEqual(d1["preset"], preset)
                self.assertGreater(d1["bytes"], 200)
                if ext == "svg":
                    assert_svg_valid(self, out_a)
                else:
                    # 单色笔触的 RGB 恒定，变化体现在 alpha（压力/飞白）；
                    # highlighter 为半透明荧光笔，alpha 峰值本就较低
                    assert_rgba_png(self, out_a, min_coverage=0.005,
                                    min_alpha_max=0.4 if preset == "highlighter" else 0.8,
                                    min_rgb_std=0.0)
        # 不同 seed 的行笔应当不同
        p1, p2 = TMP / "brush_seed1.png", TMP / "brush_seed2.png"
        run_ok(self, "procedural_fx.py", "brush-stroke", "--preset", "dry-brush",
               "--width", "320", "--height", "140", "--seed", "1", "--out", p1)
        run_ok(self, "procedural_fx.py", "brush-stroke", "--preset", "dry-brush",
               "--width", "320", "--height", "140", "--seed", "2", "--out", p2)
        self.assertNotEqual(p1.read_bytes(), p2.read_bytes())

    def test_torn_paper_and_seed_determinism(self):
        a = TMP / "torn_a.png"
        b = TMP / "torn_b.png"
        c = TMP / "torn_c.png"
        base = ["torn-paper", "--width", "300", "--height", "220", "--edge", "all",
                "--fringe", "7", "--crumple", "0.35"]
        d, _ = run_ok(self, "procedural_fx.py", *base, "--seed", "5", "--out", a)
        run_ok(self, "procedural_fx.py", *base, "--seed", "5", "--out", b)
        run_ok(self, "procedural_fx.py", *base, "--seed", "6", "--out", c)
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertNotEqual(a.read_bytes(), c.read_bytes())
        self.assertEqual(d["effect"], "torn-paper")
        arr = assert_rgba_png(self, a, min_coverage=0.3)
        # 纸边撕裂：至少存在一条边有透明缺口
        self.assertLess(float(arr[..., 3].min()), 0.5)

    def test_paper_crumple_papers_and_determinism(self):
        for paper in ("white", "kraft", "xuan", "newsprint"):
            with self.subTest(paper=paper):
                out = TMP / f"crumple_{paper}.png"
                d, _ = run_ok(self, "procedural_fx.py", "paper-crumple", "--paper", paper,
                              "--width", "180", "--height", "130", "--seed", "3", "--out", out)
                self.assertEqual(d["paper"], paper)
                arr = assert_rgb_png(self, out, min_size=(180, 130))
                self.assertGreater(float(arr.mean()), 0.25)
        a, b = TMP / "crumple_det_a.png", TMP / "crumple_det_b.png"
        run_ok(self, "procedural_fx.py", "paper-crumple", "--width", "180", "--height", "130",
               "--seed", "9", "--out", a)
        run_ok(self, "procedural_fx.py", "paper-crumple", "--width", "180", "--height", "130",
               "--seed", "9", "--out", b)
        self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_riso_grain_styles_and_determinism(self):
        for i, style in enumerate(("chromatic", "dust", "roller-skip", "halftone-burst")):
            with self.subTest(style=style):
                a = TMP / f"riso_{i}_a.png"
                b = TMP / f"riso_{i}_b.png"
                base = ["riso-grain", "--style", style, "--width", "260", "--height", "180",
                        "--seed", "21", "--density", "0.55"]
                d, _ = run_ok(self, "procedural_fx.py", *base, "--out", a)
                run_ok(self, "procedural_fx.py", *base, "--out", b)
                self.assertEqual(d["style"], style)
                self.assertEqual(a.read_bytes(), b.read_bytes(), f"{style} 同 seed 应一致")
                assert_rgba_png(self, a, min_coverage=0.01, min_alpha_max=0.6,
                                min_rgb_std=0.0 if style == "roller-skip" else 0.01)
        # 再次显式验证风格间确有差异
        self.assertNotEqual((TMP / "riso_0_a.png").read_bytes(), (TMP / "riso_2_a.png").read_bytes())

    def test_tape_and_determinism(self):
        a = TMP / "tape_a.png"
        b = TMP / "tape_b.png"
        base = ["tape", "--text", "限定 2026", "--tape-width", "360", "--tape-height", "96",
                "--angle", "-3", "--ends", "serrated", "--seed", "8"]
        d, _ = run_ok(self, "procedural_fx.py", *base, "--out", a)
        run_ok(self, "procedural_fx.py", *base, "--out", b)
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertTrue(d["has_text"])
        self.assertEqual(d["ends"], "serrated")
        arr = assert_rgba_png(self, a, min_coverage=0.2, min_alpha_max=0.7)
        self.assertTrue((arr[..., 3] < 0.99).any(), "胶带应半透明而非完全不透明")
        # 固定画布 + 撕裂端
        c = TMP / "tape_torn.png"
        d2, _ = run_ok(self, "procedural_fx.py", "tape", "--ends", "torn", "--text", "TAPE",
                       "--width", "420", "--height", "150", "--seed", "5", "--out", c)
        self.assertEqual((d2["width"], d2["height"]), (420, 150))
        assert_rgba_png(self, c, min_coverage=0.1, min_alpha_max=0.7)

    def test_ascii_field_svg_png_html_and_determinism(self):
        svg_a = TMP / "ascii_radial_a.svg"
        svg_b = TMP / "ascii_radial_b.svg"
        d, _ = run_ok(self, "procedural_fx.py", "ascii-field", "--field", "radial",
                      "--cols", "60", "--out", svg_a)
        run_ok(self, "procedural_fx.py", "ascii-field", "--field", "radial",
               "--cols", "60", "--out", svg_b)
        self.assertEqual(svg_a.read_bytes(), svg_b.read_bytes())
        text = assert_svg_valid(self, svg_a)
        self.assertIn("data-kind=\"ascii-field\"", text)
        self.assertEqual(d["cols"], 60)
        self.assertEqual(d["rows"], 28)
        self.assertGreater(d["density_chars"], 100)
        self.assertEqual(text.count("<text "), d["rows"])
        self.assertIn("#", text)

        png = TMP / "ascii_wave.png"
        dp, _ = run_ok(self, "procedural_fx.py", "ascii-field", "--field", "wave",
                       "--cols", "60", "--bg", "#0E0E0F", "--out", png)
        self.assertEqual(dp["format"], "png")
        arr = assert_rgb_png(self, png)
        self.assertLess(float(arr.mean()), 0.5)  # 深色底

        html = TMP / "ascii_field.html"
        dh, _ = run_ok(self, "procedural_fx.py", "ascii-field", "--field", "wave",
                       "--cols", "50", "--out", html)
        body = html.read_text(encoding="utf-8")
        self.assertIn("data-kind=\"ascii-field\"", body)
        self.assertIn("<pre", body)
        self.assertEqual(dh["format"], "html")

        img_svg = TMP / "ascii_from_image.svg"
        di, _ = run_ok(self, "procedural_fx.py", "ascii-field", "--in", R2,
                       "--cols", "48", "--out", img_svg)
        self.assertEqual(di["field"], "image")
        assert_svg_valid(self, img_svg)
        self.assertGreater(di["density_chars"], 50)

    def test_rough_frame_shapes_fills_and_determinism(self):
        shapes = ["rect", "ellipse", "starburst", "arrow", "brackets"]
        for i, shape in enumerate(shapes):
            with self.subTest(shape=shape):
                out = TMP / f"rough_{shape}.svg"
                d, _ = run_ok(self, "procedural_fx.py", "rough-frame", "--shape", shape,
                              "--width", "360", "--height", "260", "--seed", "17",
                              "--fill", "#FFD9A0", "--stroke", "#111111", "--out", out)
                self.assertEqual(d["shape"], shape)
                text = assert_svg_valid(self, out)
                self.assertIn("data-kind=\"procedural\"", text)
                self.assertIn("data-role=\"outline\"", text)
                self.assertGreater(d["stroke_ops"], 4)
                if shape != "brackets":
                    self.assertIn("data-role=\"fill\"", text)
                    self.assertGreater(d["fill_ops"], 4)
        # 不同填充风格
        for style in ("hachure", "zigzag", "cross-hatch", "solid"):
            with self.subTest(fill_style=style):
                out = TMP / f"rough_fill_{style}.svg"
                d, _ = run_ok(self, "procedural_fx.py", "rough-frame", "--shape", "rect",
                              "--width", "320", "--height", "240", "--fill", "#FF9A8B",
                              "--fill-style", style, "--out", out)
                text = assert_svg_valid(self, out)
                self.assertIn("data-role=\"outline\"", text)
                if style == "solid":
                    self.assertIn("fill=\"#ff9a8b\"", text.lower())
                else:
                    self.assertGreater(d["fill_ops"], 4)
        a, b, c = TMP / "rough_a.svg", TMP / "rough_b.svg", TMP / "rough_c.svg"
        base = ["rough-frame", "--shape", "starburst", "--fill", "#FF2E93",
                "--fill-style", "zigzag", "--width", "360", "--height", "260"]
        run_ok(self, "procedural_fx.py", *base, "--seed", "42", "--out", a)
        run_ok(self, "procedural_fx.py", *base, "--seed", "42", "--out", b)
        run_ok(self, "procedural_fx.py", *base, "--seed", "43", "--out", c)
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertNotEqual(a.read_bytes(), c.read_bytes())


# --------------------------------------------------------------------------- #
# 3. roi_shader.py —— apply + multi-roi（真实 r2_brain_cloud.jpg）
# --------------------------------------------------------------------------- #
SHADER_LIST = ("thermal", "op-wave", "halftone", "dither", "duotone",
               "glitch-rgb", "crt-scanlines", "hud-tint")


class TestRoiShader(unittest.TestCase):
    def test_apply_all_shaders_on_r2(self):
        self.assertTrue(R2.is_file(), msg=f"缺少真实素材: {R2}")
        orig = Image.open(R2).convert("RGB")
        orig_arr = np.asarray(orig, dtype=np.float32) / 255.0
        W, H = orig.size
        params_by_shader = {
            "halftone": '{"mode":"mono","pitch":10,"angle":45}',
            "dither": '{"mode":"bayer","colors":["#14131F","#F4EFE4"]}',
            "glitch-rgb": '{"shift":6,"slices":10,"slice-shift":30}',
            "hud-tint": '{"rec":true}',
        }
        for shader in SHADER_LIST:
            with self.subTest(shader=shader):
                out = TMP / f"roi_apply_{shader}.png"
                args = ["apply", "--in", R2, "--out", out, "--shader", shader, "--seed", "42"]
                if shader in params_by_shader:
                    args += ["--params", params_by_shader[shader]]
                data, _ = run_ok(self, "roi_shader.py", *args)
                self.assertEqual(data["mode"], "apply")
                self.assertEqual((data["width"], data["height"]), (W, H))
                self.assertEqual(data["shader"], shader)
                im = Image.open(out)
                self.assertEqual(im.mode, "RGB")
                self.assertEqual(im.size, (W, H))
                arr = np.asarray(im, dtype=np.float32) / 255.0
                self.assertGreater(float(arr.std()), 0.05)
                diff = float(np.abs(arr - orig_arr).mean())
                self.assertGreater(diff, 0.002, msg=f"{shader} 对原图几乎没有影响")

    def test_apply_masked_roi_is_sharp_outside_unchanged(self):
        out = TMP / "roi_apply_masked.png"
        data, _ = run_ok(
            self, "roi_shader.py", "apply", "--in", R2, "--out", out,
            "--shader", "thermal", "--roi", "0.10,0.10,0.30,0.30", "--seed", "7",
        )
        self.assertIsNotNone(data["roi"])
        self.assertEqual(data["roi"]["unit"], "normalized")
        orig = np.asarray(Image.open(R2).convert("RGB"))
        out_arr = np.asarray(Image.open(out).convert("RGB"))
        W, H = Image.open(R2).size
        x0, y0, x1, y1 = 0.10, 0.10, 0.40, 0.40
        px0, py0 = int(round(x0 * W)), int(round(y0 * H))
        px1, py1 = int(round(x1 * W)), int(round(y1 * H))
        inside = (out_arr[py0:py1, px0:px1] != orig[py0:py1, px0:px1]).any(axis=-1)
        self.assertGreater(float(inside.mean()), 0.2, msg="ROI 内应当被着色")
        mask = np.ones((H, W), dtype=bool)
        mask[py0:py1, px0:px1] = False
        self.assertTrue(np.array_equal(out_arr[mask], orig[mask]), msg="ROI 外应保持原图不变")

    def _multi_spec(self):
        # 7 项必需着色器 + crt-scanlines（同时覆盖归一化与像素坐标混合）
        return [
            {"x": 0.04, "y": 0.05, "w": 0.44, "h": 0.42, "shader": "thermal",
             "params": {"palette": ["#06031F", "#0057FF", "#00E5FF", "#FF2E93", "#FFE14D"]},
             "border": "#00E5FF,3", "label": "THERMAL"},
            {"x": 0.52, "y": 0.05, "w": 0.44, "h": 0.30, "shader": "op-wave",
             "params": {"pitch": 10, "angle": -8, "waves": 2.4},
             "border": "#F5F0E4,3", "label": "OP-WAVE"},
            {"x": 0.04, "y": 0.50, "w": 0.29, "h": 0.27, "shader": "halftone",
             "params": {"mode": "mono", "pitch": 8, "angle": 45},
             "border": "#FFE14D,3", "label": "HALFTONE"},
            {"x": 0.35, "y": 0.52, "w": 0.27, "h": 0.33, "shader": "dither",
             "params": {"mode": "bayer", "colors": ["#14131F", "#F4EFE4"]},
             "border": "#8A7CFF,3", "label": "BAYER"},
            {"x": 0.66, "y": 0.38, "w": 0.30, "h": 0.28, "shader": "duotone",
             "params": {"shadow": "#261B52", "highlight": "#F3ECFF"},
             "border": "#FF2E93,3", "label": "DUOTONE"},
            {"x": 40, "y": 900, "w": 390, "h": 190, "shader": "glitch-rgb",
             "params": {"shift": 8, "slice-shift": 34, "slices": 18},
             "border": "#FF7A00,3", "label": "GLITCH-RGB"},
            {"x": 0.52, "y": 0.70, "w": 0.44, "h": 0.25, "shader": "hud-tint",
             "params": {"color": "#00E5A8", "opacity": 0.20, "rec": True, "rec-text": "REC 00:42"},
             "border": "#00E5A8,3", "label": "HUD-TINT"},
            {"x": 0.04, "y": 0.81, "w": 0.44, "h": 0.14, "shader": "crt-scanlines",
             "params": {"strength": 0.3, "vignette": 0.5, "mask": 0.2},
             "border": "#AAAAAA,2", "label": "CRT"},
        ]

    def test_multi_roi_combines_shaders_and_saves_preview(self):
        self.assertTrue(R2.is_file(), msg=f"缺少真实素材: {R2}")
        SAMPLES.mkdir(parents=True, exist_ok=True)
        out = SAMPLES / "r2_roi_preview.png"
        meta_path = SAMPLES / "r2_roi_preview.json"
        spec = self._multi_spec()
        spec_json = json.dumps(spec, ensure_ascii=False)
        data, _ = run_ok(
            self, "roi_shader.py", "multi-roi", "--in", R2, "--rois", spec_json,
            "--out", out, "--meta", meta_path, "--seed", "42",
        )
        self.assertEqual(data["mode"], "multi-roi")
        self.assertEqual(data["count"], len(spec))
        self.assertEqual((data["width"], data["height"]), (864, 1152))
        self.assertTrue(out.is_file())
        self.assertGreater(out.stat().st_size, 50_000)
        self.assertTrue(meta_path.is_file())
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(meta["count"], len(spec))
        self.assertEqual([r["shader"] for r in data["rois"]],
                         [s["shader"] for s in spec])
        self.assertEqual(data["rois"][0]["unit"], "normalized")
        self.assertEqual(data["rois"][5]["unit"], "px")

        im = Image.open(out)
        self.assertEqual(im.mode, "RGB")
        self.assertEqual(im.size, (864, 1152))
        arr = np.asarray(im, dtype=np.float32) / 255.0
        orig = np.asarray(Image.open(R2).convert("RGB"), dtype=np.float32) / 255.0
        self.assertGreater(float(arr.std()), 0.05)
        for roi in data["rois"]:
            b = roi["bbox"]
            self.assertGreaterEqual(b["x"], 0)
            self.assertGreaterEqual(b["y"], 0)
            self.assertLessEqual(b["x"] + b["w"], 864)
            self.assertLessEqual(b["y"] + b["h"], 1152)
            sub_out = arr[b["y"]:b["y"] + b["h"], b["x"]:b["x"] + b["w"]]
            sub_orig = orig[b["y"]:b["y"] + b["h"], b["x"]:b["x"] + b["w"]]
            diff = float(np.abs(sub_out - sub_orig).mean())
            self.assertGreater(diff, 0.01, msg=f"ROI {roi['index']} {roi['shader']} 未生效")

        # 同 seed 输出逐字节一致
        out2 = TMP / "r2_roi_preview_again.png"
        run_ok(self, "roi_shader.py", "multi-roi", "--in", R2, "--rois", spec_json,
               "--out", out2, "--seed", "42")
        self.assertEqual(out.read_bytes(), out2.read_bytes())

    def test_multi_roi_file_spec_and_mixed_units(self):
        spec = {
            "rois": [
                {"x": 40, "y": 60, "w": 220, "h": 180, "shader": "duotone",
                 "params": {"shadow": "#1B2A4A", "highlight": "#FFE8C2"}, "label": "A"},
                {"x": 0.5, "y": 0.2, "w": 0.3, "h": 0.25, "shader": "dither",
                 "params": {"mode": "atkinson", "colors": ["#000000", "#FFFFFF"]}},
            ]
        }
        spec_path = TMP / "roi_spec_file.json"
        spec_path.write_text(json.dumps(spec), encoding="utf-8")
        out = TMP / "roi_file_spec.png"
        data, _ = run_ok(self, "roi_shader.py", "multi-roi", "--in", R2,
                         "--rois", spec_path, "--out", out, "--seed", "3")
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["rois"][0]["unit"], "px")
        self.assertEqual(data["rois"][1]["unit"], "normalized")
        self.assertEqual(data["rois"][0]["bbox"], {"x": 40, "y": 60, "w": 220, "h": 180})
        self.assertGreater(out.stat().st_size, 50_000)


# --------------------------------------------------------------------------- #
# 4. popout_compose.py —— die-cut / frame-popout（真实 r4_singer / r5_fashion_model）
# --------------------------------------------------------------------------- #
class TestPopoutCompose(unittest.TestCase):
    def test_die_cut_smooth_with_offset_shadow_and_contact_shadow(self):
        self.assertTrue(R4.is_file(), msg=f"缺少真实素材: {R4}")
        SAMPLES.mkdir(parents=True, exist_ok=True)
        out = SAMPLES / "diecut_r4_singer_smooth.png"
        data, _ = run_ok(
            self, "popout_compose.py", "die-cut", "--in", R4, "--out", out,
            "--edge", "smooth", "--border-width", "28",
            "--offset-shadow", "#FF2E93,14,10", "--contact-shadow", "0.32",
            "--seed", "42",
        )
        self.assertEqual(data["mode"], "die-cut")
        self.assertEqual(data["edge"], "smooth")
        self.assertEqual(data["border_color"], "#FFFFFF")
        self.assertEqual(data["offset_shadow"]["color"], "#FF2E93")
        self.assertEqual((data["offset_shadow"]["dx"], data["offset_shadow"]["dy"]), (14.0, 10.0))
        self.assertEqual(data["contact_shadow"], 0.32)
        self.assertIn(data["cutout_method"], ("floodfill", "alpha"))
        self.assertGreater(data["width"], 800)
        self.assertGreater(data["height"], 1000)

        arr = assert_rgba_png(self, out, min_coverage=0.35, min_alpha_max=0.95)
        alpha = arr[..., 3]
        rgb = arr[..., :3]
        self.assertLess(float(alpha[0, 0]), 0.05, "左上角应透明")
        # 白色模切边像素
        white = (rgb[..., 0] > 0.95) & (rgb[..., 1] > 0.95) & (rgb[..., 2] > 0.95) & (alpha > 0.9)
        self.assertGreater(int(white.sum()), 1000, "应存在平滑白色外扩边框")
        # 玫红 #FF2E93 偏移剪影阴影
        magenta = (rgb[..., 0] > 0.85) & (rgb[..., 1] < 0.45) & (rgb[..., 2] > 0.40) & (alpha > 0.85)
        self.assertGreater(int(magenta.sum()), 200, "应存在 #FF2E93 偏移剪影阴影")
        # 主体真实像素（非纯白/纯阴影）存在
        visible = rgb[alpha > 0.5]
        self.assertGreater(float(visible.std()), 0.05)

    def test_die_cut_deckled_with_offset_shadow(self):
        self.assertTrue(R5.is_file(), msg=f"缺少真实素材: {R5}")
        SAMPLES.mkdir(parents=True, exist_ok=True)
        out = SAMPLES / "diecut_r5_fashion_model_deckled.png"
        data, _ = run_ok(
            self, "popout_compose.py", "die-cut", "--in", R5, "--out", out,
            "--edge", "deckled", "--border-width", "30", "--deckle", "9",
            "--offset-shadow", "#FFD23F,12,10", "--seed", "7",
        )
        self.assertEqual(data["edge"], "deckled")
        self.assertEqual(data["deckle"], 9.0)
        self.assertEqual(data["border_color"], "#F6F1E6")
        self.assertEqual(data["offset_shadow"]["color"], "#FFD23F")
        arr = assert_rgba_png(self, out, min_coverage=0.35, min_alpha_max=0.95)
        rgb = arr[..., :3]
        alpha = arr[..., 3]
        self.assertLess(float(alpha[0, 0]), 0.05)
        # 奶油色手撕纸边
        paper = (rgb[..., 0] > 0.88) & (rgb[..., 1] > 0.85) & (rgb[..., 2] > 0.78) & (alpha > 0.9)
        self.assertGreater(int(paper.sum()), 1000, "应存在手撕纸边")
        # 明黄 #FFD23F 偏移剪影阴影
        yellow = (rgb[..., 0] > 0.95) & (rgb[..., 1] > 0.75) & (rgb[..., 2] < 0.35) & (alpha > 0.85)
        self.assertGreater(int(yellow.sum()), 200, "应存在 #FFD23F 偏移剪影阴影")

    def test_die_cut_accepts_existing_transparent_rgba(self):
        subject = Image.new("RGBA", (140, 180), (0, 0, 0, 0))
        px = subject.load()
        for y in range(30, 150):
            for x in range(25, 115):
                if ((x - 70) / 45.0) ** 2 + ((y - 90) / 60.0) ** 2 <= 1.0:
                    px[x, y] = (40, 110, 220, 255)
        src = TMP / "rgba_subject.png"
        subject.save(src)
        out = TMP / "diecut_rgba_input.png"
        data, _ = run_ok(self, "popout_compose.py", "die-cut", "--in", src, "--out", out,
                         "--border-width", "14", "--offset-shadow", "#000000,6,4")
        self.assertEqual(data["cutout_method"], "alpha")
        arr = assert_rgba_png(self, out, min_coverage=0.2)
        alpha = arr[..., 3]
        self.assertLess(float(alpha[0, 0]), 0.05)
        # 蓝色主体仍存在
        blue = (arr[..., 2] > 0.6) & (arr[..., 0] < 0.4) & (alpha > 0.9)
        self.assertGreater(int(blue.sum()), 500)

    def test_frame_popout_polaroid(self):
        self.assertTrue(R4.is_file(), msg=f"缺少真实素材: {R4}")
        SAMPLES.mkdir(parents=True, exist_ok=True)
        out = SAMPLES / "frame_r4_singer_polaroid.png"
        data, _ = run_ok(
            self, "popout_compose.py", "frame-popout", "--in", R4, "--out", out,
            "--frame", "polaroid", "--tilt", "-4", "--popout-top", "0.28",
            "--caption", "LIVE · 2026", "--bg-color", "#DCE3E8", "--border-color", "#FAF6EE",
        )
        self.assertEqual(data["frame"], "polaroid")
        self.assertEqual(data["tilt"], -4.0)
        self.assertEqual(data["popout_top"], 0.28)
        self.assertEqual(data["caption"], "LIVE · 2026")
        self.assertEqual(data["bg_color"], "#DCE3E8")
        self.assertEqual(data["border_color"], "#FAF6EE")
        self.assertGreater(data["width"], 1000)
        self.assertGreater(data["height"], 1200)
        arr = assert_rgba_png(self, out, min_coverage=0.35, min_alpha_max=0.95)
        alpha = arr[..., 3]
        rgb = arr[..., :3]
        self.assertLess(float(alpha[0, 0]), 0.05, "倾斜画框四角应透明")
        # 开窗背景色与相纸色都真实出现
        bg_hits = (np.abs(rgb - np.array([220 / 255, 227 / 255, 232 / 255])).max(axis=-1) < 0.04) & (alpha > 0.9)
        border_hits = (np.abs(rgb - np.array([250 / 255, 246 / 255, 238 / 255])).max(axis=-1) < 0.04) & (alpha > 0.9)
        self.assertGreater(int(bg_hits.sum()), 1000, "应出现 --bg-color 开窗背景")
        self.assertGreater(int(border_hits.sum()), 5000, "应出现 --border-color 相纸框")

    def test_frame_popout_browser(self):
        self.assertTrue(R5.is_file(), msg=f"缺少真实素材: {R5}")
        SAMPLES.mkdir(parents=True, exist_ok=True)
        out = SAMPLES / "frame_r5_fashion_model_browser.png"
        data, _ = run_ok(
            self, "popout_compose.py", "frame-popout", "--in", R5, "--out", out,
            "--frame", "browser", "--tilt", "-4", "--popout-top", "0.28",
            "--caption", "shoot_042.png", "--bg-color", "#23262D", "--border-color", "#F1EDE4",
        )
        self.assertEqual(data["frame"], "browser")
        self.assertEqual(data["tilt"], -4.0)
        self.assertEqual(data["caption"], "shoot_042.png")
        self.assertEqual(data["bg_color"], "#23262D")
        arr = assert_rgba_png(self, out, min_coverage=0.35, min_alpha_max=0.95)
        alpha = arr[..., 3]
        rgb = arr[..., :3]
        self.assertLess(float(alpha[0, 0]), 0.05)
        content_hits = (np.abs(rgb - np.array([35 / 255, 38 / 255, 45 / 255])).max(axis=-1) < 0.05) & (alpha > 0.9)
        self.assertGreater(int(content_hits.sum()), 1000, "应出现深色窗口内容区背景")
        chrome_hits = (np.abs(rgb - np.array([241 / 255, 237 / 255, 228 / 255])).max(axis=-1) < 0.06) & (alpha > 0.9)
        self.assertGreater(int(chrome_hits.sum()), 1000, "应出现浏览器窗口外框")
        # 交通灯三色圆点
        red = (rgb[..., 0] > 0.85) & (rgb[..., 1] < 0.5) & (rgb[..., 2] < 0.5) & (alpha > 0.9)
        green = (rgb[..., 1] > 0.65) & (rgb[..., 0] < 0.4) & (rgb[..., 2] < 0.45) & (alpha > 0.9)
        self.assertGreater(int(red.sum()), 10)
        self.assertGreater(int(green.sum()), 10)


# --------------------------------------------------------------------------- #
# 5. JSON 失败契约：4 个脚本全部校验（单行合法 JSON + 退出码 1）
# --------------------------------------------------------------------------- #
class TestJsonFailContract(unittest.TestCase):
    def test_glyph_art_fail_json(self):
        obj = run_fail(self, "glyph_art.py", "ransom", "--text", "X")
        self.assertEqual(obj["error"], "BAD_ARGS")
        obj = run_fail(self, "glyph_art.py", "ransom", "--text", "X",
                       "--out", TMP / "fail.txt")
        self.assertEqual(obj["error"], "BAD_OUTPUT")
        obj = run_fail(self, "glyph_art.py", "nope", "--text", "X", "--out", TMP / "fail.svg")
        self.assertEqual(obj["error"], "BAD_ARGS")
        obj = run_fail(self, "glyph_art.py", "sticker", "--text", "X",
                       "--font", "no-such-font", "--out", TMP / "fail.svg")
        self.assertEqual(obj["error"], "FONT_NOT_FOUND")

    def test_procedural_fx_fail_json(self):
        obj = run_fail(self, "procedural_fx.py", "tape")
        self.assertEqual(obj["error"], "BAD_ARGS")
        obj = run_fail(self, "procedural_fx.py", "brush-stroke", "--preset", "nope",
                       "--out", TMP / "fail.png")
        self.assertEqual(obj["error"], "BAD_ARGS")
        obj = run_fail(self, "procedural_fx.py", "torn-paper", "--out", TMP / "fail.jpg")
        self.assertEqual(obj["error"], "BAD_OUTPUT")
        obj = run_fail(self, "procedural_fx.py", "tape", "--color", "zzz",
                       "--out", TMP / "fail.png")
        self.assertEqual(obj["error"], "BAD_COLOR")
        obj = run_fail(self, "procedural_fx.py", "ascii-field", "--in", TMP / "no_such.png",
                       "--out", TMP / "fail.svg")
        self.assertEqual(obj["error"], "INPUT_NOT_FOUND")
        obj = run_fail(self, "procedural_fx.py", "rough-frame", "--shape", "hexagon",
                       "--out", TMP / "fail.svg")
        self.assertEqual(obj["error"], "BAD_ARGS")

    def test_roi_shader_fail_json(self):
        obj = run_fail(self, "roi_shader.py", "apply", "--in", TMP / "no_such.jpg",
                       "--out", TMP / "fail.png", "--shader", "thermal")
        self.assertEqual(obj["error"], "INPUT_NOT_FOUND")
        obj = run_fail(self, "roi_shader.py", "apply", "--in", R2, "--out", TMP / "fail.jpg",
                       "--shader", "thermal")
        self.assertEqual(obj["error"], "BAD_OUTPUT")
        obj = run_fail(self, "roi_shader.py", "apply", "--in", R2, "--out", TMP / "fail.png",
                       "--shader", "warp")
        self.assertEqual(obj["error"], "UNKNOWN_SHADER")
        obj = run_fail(self, "roi_shader.py", "apply", "--in", R2, "--out", TMP / "fail.png",
                       "--shader", "thermal", "--params", "{bad json")
        self.assertEqual(obj["error"], "BAD_PARAMS")
        obj = run_fail(self, "roi_shader.py", "multi-roi", "--in", R2,
                       "--out", TMP / "fail.png", "--rois", TMP / "no_such_rois.json")
        self.assertEqual(obj["error"], "ROIS_NOT_FOUND")
        obj = run_fail(self, "roi_shader.py", "multi-roi", "--in", R2, "--out", TMP / "fail.png",
                       "--rois", json.dumps([{"x": 0.9, "y": 0.1, "w": 0.5, "h": 0.2,
                                              "shader": "thermal"}]))
        self.assertEqual(obj["error"], "BAD_ROI")
        obj = run_fail(self, "roi_shader.py", "multi-roi", "--in", R2,
                       "--out", TMP / "fail.png")
        self.assertEqual(obj["error"], "BAD_ARGS")

    def test_popout_compose_fail_json(self):
        obj = run_fail(self, "popout_compose.py", "die-cut", "--in", TMP / "no_such.jpg",
                       "--out", TMP / "fail.png")
        self.assertEqual(obj["error"], "INPUT_NOT_FOUND")
        obj = run_fail(self, "popout_compose.py", "die-cut", "--in", R4,
                       "--out", TMP / "fail.png", "--edge", "jagged")
        self.assertEqual(obj["error"], "BAD_ARGS")
        obj = run_fail(self, "popout_compose.py", "die-cut", "--in", R4,
                       "--out", TMP / "fail.png", "--offset-shadow", "bad")
        self.assertEqual(obj["error"], "BAD_SHADOW")
        obj = run_fail(self, "popout_compose.py", "die-cut", "--in", R4,
                       "--out", TMP / "fail.jpg")
        self.assertEqual(obj["error"], "BAD_OUTPUT")
        obj = run_fail(self, "popout_compose.py", "frame-popout", "--in", R4,
                       "--out", TMP / "fail.png", "--frame", "hex")
        self.assertEqual(obj["error"], "BAD_ARGS")
        obj = run_fail(self, "popout_compose.py", "frame-popout", "--in", R4,
                       "--out", TMP / "fail.png", "--tilt", "80")
        self.assertEqual(obj["error"], "BAD_ARGS")
        obj = run_fail(self, "popout_compose.py", "frame-popout", "--out", TMP / "fail.png")
        self.assertEqual(obj["error"], "BAD_ARGS")


if __name__ == "__main__":
    unittest.main()
