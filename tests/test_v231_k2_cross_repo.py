#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V2.3.1 K2 跨仓联调验收：Artboard(export.py/_delivery.py/_runtime.py) × Kiln K1 候选。

覆盖：
  1. probe_kiln_capabilities(K1 候选)：版本/指纹/基线/自检/flags(sampling, dom_v2)。
  2. 静态 7 格式（PNG/JPG/SVG/AI/PDF/EPS/PPTX）经 scripts/export.py 实跑 + 独立解码核验；
     连带验证内联 SVG 在旧 dom 车道(SVG/EPS)的降级一致性（K1 残余风险）。
  3. 动效 GIF/MP4 × --sampling loop/hold：PIL / FFprobe 独立解码帧数/编解码/采样语义。
  4. 透明 PNG：--transparent 真 RGBA、四角 Alpha=0。
  5. 多源 PDF/AI 成功 2 页 vs 多源 SVG/EPS 拒收且旧目标 SHA 不变。
  6. --vector strict：拒收降级稿（rc4 保旧）/放行干净稿；验证 export.py CLI 保旧与错误回执。
  7. setup_kiln.py --force --exe <K1候选> --config <临时配置> 四门禁全通升级、门禁 1 失败保旧、回退后 0.15 禁用采样。
  8. 只读核验：正式 config.json / D:\\artboard-tools 二进制 / VellumBench 基线 02847cb 与兼容日志。

所有输出都在临时目录，不写正式 config.json / D:\\artboard-tools；调用方须带
PYTHONDONTWRITEBYTECODE=1 与 -B 运行。
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

KILN = Path(r"D:\Github\Kiln\target\release\kiln-cli.exe")
KILN_SHA = hashlib.sha256(KILN.read_bytes()).hexdigest() if KILN.is_file() else ""
KILN_015 = Path(r"D:\artboard-tools\Kiln-noGUI-CLI.exe")
KILN_015_SHA = "14aeea5e76606c347b68dcdbc3a04874fb258f86d7443f3c9c32a863fca2c0cf"
CONFIG_JSON = ROOT / "config.json"
CONFIG_JSON_SHA = "6a4f47f943b649261000ac18dafa75a8f9070a39a5830d8740480731c8a6eb4f"
FONT_SOURCE = ROOT / "fonts" / "dingtalk-jinbuti" / "DingTalkJinBuTi-Regular.ttf"
FFBIN = r"D:\Github\SDKLib\ffmpeg\ffmpeg-9.0.2-essentials_build\bin"
FFMPEG = str(Path(FFBIN) / "ffmpeg.exe")
FFPROBE = str(Path(FFBIN) / "ffprobe.exe")
GS = r"D:\Github\SDKLib\temp\gotmp\ab22-gs-bin.ndinH2xt\bin\gswin64c.exe"
VELLUMBENCH = Path(r"D:\Github\VellumBench")
VELUMBENCH_BASELINE = "02847cbdbcef0c8f63eba14c6decebdb48c67872"
K2_EVIDENCE_LOG = Path(r"D:\Github\_v231_runs\run-20261219-v231\K2\vellumbench_compat.log")

CLEAN_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>K2 clean static fixture</title>
<style>
@font-face{font-family:"ABKai";src:url("fonts/DingTalkJinBuTi-Regular.ttf");font-weight:400;font-style:normal}
*{margin:0;padding:0;box-sizing:border-box}
html,body{margin:0;background:#f4f0e6}
.vb-artboard.poster{position:relative;width:480px;height:270px;overflow:hidden;background:#f4f0e6}
.kicker{position:absolute;left:28px;top:24px;font:600 14px/1.2 Arial,sans-serif;letter-spacing:1px;color:#1c6b5a}
.title{position:absolute;left:28px;top:48px;font:400 44px/1.15 "ABKai",sans-serif;color:#14233a}
.subtitle{position:absolute;left:28px;top:108px;font:400 20px/1.2 "ABKai",sans-serif;color:#334155}
.body{position:absolute;left:28px;top:158px;width:250px;font:600 13px/1.5 Arial,sans-serif;color:#475569}
.art-card{position:absolute;right:24px;top:58px;width:140px;height:154px;border-radius:14px;background:linear-gradient(160deg,#0f766e 0%,#115e59 100%)}
.art-dot{position:absolute;right:54px;top:78px;width:68px;height:68px;border-radius:50%;background:#6df8cd}
.art-bar{position:absolute;right:70px;top:172px;width:48px;height:10px;border-radius:5px;background:#ffd166}
.tag{position:absolute;left:28px;bottom:18px;font:700 12px/1.2 Arial,sans-serif;color:#0f766e}
</style></head><body>
<section class="vb-artboard poster">
<div class="kicker">ARTBOARD × KILN · CROSS-REPO</div>
<div class="title">跨仓联调 K2</div>
<div class="subtitle">中文简体 + English 核验</div>
<div class="body">Artboard export.py meets Kiln 0.16.0 candidate.<br>中英文文本与本地字体 DingTalk JinBuTi。</div>
<div class="art-card"></div><div class="art-dot"></div><div class="art-bar"></div>
<div class="tag">K2 · 9 FORMATS · 0.16.0</div>
</section></body></html>
"""

INLINE_SVG_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>K2 inline SVG fixture</title>
<style>
@font-face{font-family:"ABKai";src:url("fonts/DingTalkJinBuTi-Regular.ttf");font-weight:400;font-style:normal}
*{margin:0;padding:0;box-sizing:border-box}
html,body{margin:0;background:#f4f0e6}
.vb-artboard.poster{position:relative;width:480px;height:270px;overflow:hidden;background:#f4f0e6}
.kicker{position:absolute;left:28px;top:24px;font:600 14px/1.2 Arial,sans-serif;letter-spacing:1px;color:#1c6b5a}
.title{position:absolute;left:28px;top:48px;font:400 44px/1.15 "ABKai",sans-serif;color:#14233a}
.subtitle{position:absolute;left:28px;top:108px;font:400 20px/1.2 "ABKai",sans-serif;color:#334155}
.body{position:absolute;left:28px;top:158px;width:250px;font:600 13px/1.5 Arial,sans-serif;color:#475569}
.art{position:absolute;right:24px;top:58px;width:140px;height:154px}
.tag{position:absolute;left:28px;bottom:18px;font:700 12px/1.2 Arial,sans-serif;color:#0f766e}
</style></head><body>
<section class="vb-artboard poster">
<div class="kicker">ARTBOARD × KILN · CROSS-REPO</div>
<div class="title">跨仓联调 K2</div>
<div class="subtitle">中文简体 + English 核验</div>
<div class="body">Artboard export.py meets Kiln 0.16.0 candidate.<br>中英文文本与本地字体 DingTalk JinBuTi。</div>
<svg class="art" viewBox="0 0 140 154" xmlns="http://www.w3.org/2000/svg">
<rect x="4" y="4" width="132" height="146" rx="14" fill="#0f766e"/>
<circle cx="70" cy="58" r="34" fill="#6df8cd"/>
<path d="M28 128 L70 78 L112 128 Z" fill="#ffd166"/>
<rect x="46" y="118" width="48" height="10" rx="5" fill="#f4f0e6"/>
</svg>
<div class="tag">K2 · 9 FORMATS · 0.16.0</div>
</section></body></html>
"""

TRANSPARENT_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>K2 transparent fixture</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{margin:0;background:transparent}
.vb-artboard.poster{position:relative;width:480px;height:270px;overflow:hidden;background:transparent}
.badge{position:absolute;left:160px;top:56px;width:160px;height:160px;border-radius:28px;background:#0f766e}
.label{position:absolute;left:0;right:0;top:112px;text-align:center;font:700 28px/1.2 Arial,sans-serif;color:#ffffff}
</style></head><body>
<section class="vb-artboard poster"><div class="badge"></div><div class="label">ALPHA 透明</div></section>
</body></html>
"""

MOTION_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>K2 deterministic motion fixture</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{margin:0;width:480px;height:270px;overflow:hidden;background:#0b1f2a}
.vb-artboard.poster{position:relative;width:480px;height:270px;overflow:hidden;background:#0b1f2a}
.bar{position:absolute;left:40px;top:56px;width:120px;height:14px;border-radius:7px;background:#6df8cd;transform-origin:left center}
.title{position:absolute;left:40px;top:92px;font:700 44px/1.15 Arial,sans-serif;color:#ffffff}
.sub{position:absolute;left:40px;top:164px;font:600 18px/1.2 Arial,sans-serif;color:#ffd166}
</style></head><body>
<section class="vb-artboard poster"><div class="bar"></div><div class="title">跨仓联调</div>
<div class="sub">K2 · KILN 0.16.0 · SEEK</div></section>
<script>
(function(){
 var dur=1.0;window.DUR=dur;window.READY=true;window.EV=[];
 window.SEEK=function(t){
  t=Math.max(0,Math.min(1,+t||0));
  var bar=document.querySelector('.bar'),sub=document.querySelector('.sub');
  bar.style.transform='translateX('+Math.round(t*200)+'px) scaleX('+(0.5+0.5*t)+')';
  sub.style.opacity=String(0.35+0.65*t);
  return t;
 };
 window.SEEK(0);
})();
</script></body></html>
"""


def multi_page_html(letter: str, color: str, cn: str, marker: str, sub: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>K2 multi {letter}</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{margin:0;background:#ffffff}}
.vb-artboard.poster{{position:relative;width:480px;height:270px;overflow:hidden;background:#ffffff}}
.letter{{position:absolute;left:32px;top:28px;font:700 140px/1.05 Arial,sans-serif;color:{color}}}
.marker{{position:absolute;left:190px;top:62px;font:700 40px/1.2 Arial,sans-serif;color:#111111}}
.sub{{position:absolute;left:190px;top:126px;font:400 20px/1.3 Arial,sans-serif;color:#444444}}
</style></head><body>
<section class="vb-artboard poster"><div class="letter">{letter}</div>
<div class="marker">{cn} {marker}</div><div class="sub">{sub}</div></section>
</body></html>
"""


DEGRADED_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>K2 degraded strict fixture</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{margin:0;background:#f8fafc}
.vb-artboard.poster{position:relative;width:480px;height:270px;overflow:hidden;background:#f8fafc}
.g{position:absolute;left:20px;top:20px;width:440px;height:120px;
 background:linear-gradient(180deg,#eaf2ff 0%,#93a9d6 46%,#ffffff 52%,#93a9d6 58%,#eaf2ff 100%);
 -webkit-background-clip:text;background-clip:text;color:transparent;
 font:800 72px/1.25 Arial,sans-serif}
.plain{position:absolute;left:20px;top:170px;font:700 28px/1.2 Arial,sans-serif;color:#111a3a}
</style></head><body>
<section class="vb-artboard poster"><div class="g">渐变文字 STRICT</div><div class="plain">纯色文字 CLEAN</div></section>
</body></html>
"""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def clean_env(*, kiln=True, extra=None) -> dict:
    env = os.environ.copy()
    env["PATH"] = FFBIN + os.pathsep + env.get("PATH", "")
    env["ARTBOARD_GS"] = GS
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    for key in ("ARTBOARD_ALLOW_PRERELEASE_KILN", "ARTBOARD_ARTIFACT_REGISTRY", "ARTBOARD_STUDIO"):
        env.pop(key, None)
    if kiln:
        env["ARTBOARD_KILN_CLI"] = str(KILN)
    else:
        env.pop("ARTBOARD_KILN_CLI", None)
    if extra:
        env.update(extra)
    return env


@contextlib.contextmanager
def patched_environ(env: dict):
    old = os.environ.copy()
    os.environ.clear()
    os.environ.update(env)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(old)


def make_project(project_dir: Path, html: str, *, with_font: bool = True) -> Path:
    src = project_dir / "src"
    src.mkdir(parents=True, exist_ok=True)
    if with_font:
        fonts = src / "fonts"
        fonts.mkdir(exist_ok=True)
        shutil.copy2(FONT_SOURCE, fonts / FONT_SOURCE.name)
    target = src / "index.html"
    target.write_text(html, encoding="utf-8")
    return target


class K2Base(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        for path in (KILN, KILN_015, FONT_SOURCE, Path(FFMPEG), Path(FFPROBE), Path(GS)):
            if not path.is_file():
                raise unittest.SkipTest(f"missing K2 dependency: {path}")
        cls._export = None

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="k2-cross-repo-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def out_path(self, name: str) -> Path:
        out = self.tmp / "out"
        out.mkdir(exist_ok=True)
        return out / name

    def run_export(self, source: Path, output: Path, fmt: str, extra=(), *, env=None, timeout=600, width=480, height=270):
        cmd = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "export.py"),
               "--source", str(source), "--output", str(output), "--format", fmt,
               "--width", str(width), "--height", str(height), "--scale", "1", *extra]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=env or clean_env(), timeout=timeout)
        lines = [line for line in proc.stdout.strip().splitlines() if line.strip()]
        self.assertTrue(lines, f"no JSON stdout for {fmt}: rc={proc.returncode} stderr={proc.stderr[-500:]}")
        return proc.returncode, json.loads(lines[-1]), proc.stderr

    def deliver_multi(self, sources, output: Path, fmt: str, *, env=None):
        with patched_environ(env or clean_env()):
            import _runtime
            _runtime.clear_probe_cache()
            import export
            base = ["--source", str(sources[0]), "--output", str(output), "--format", fmt,
                    "--width", "480", "--height", "270", "--scale", "1", "--timeout", "600"]
            args = export.parser().parse_args(base)
            boards = []
            for index, src in enumerate(sources[1:], 1):
                board = export.parser().parse_args(
                    ["--source", str(src), "--output", str(output), "--format", fmt,
                     "--width", "480", "--height", "270", "--scale", "1", "--timeout", "600"])
                board.page_index = index
                boards.append(board)
            args.extra_boards = boards
            return export.deliver(args)

    def deliver_strict(self, source: Path, output: Path, *, width=480, height=270, env=None):
        with patched_environ(env or clean_env()):
            import _runtime
            _runtime.clear_probe_cache()
            import export
            args = export.parser().parse_args(
                ["--source", str(source), "--output", str(output), "--format", "PDF",
                 "--width", str(width), "--height", str(height), "--scale", "1", "--timeout", "600"])
            args.vector = "strict"
            return export.deliver(args)


class TestK2CapabilityProbe(K2Base):
    def test_probe_k1_candidate_fields(self):
        with patched_environ(clean_env()):
            import _runtime
            _runtime.clear_probe_cache()
            probe = _runtime.probe_kiln_capabilities(str(KILN))
        self.assertGreaterEqual(_runtime.parse_semver(probe["version"]), _runtime.parse_semver("0.16.0"))
        self.assertEqual(probe["sha256"], KILN_SHA)
        self.assertTrue(probe["meets_baseline"])
        self.assertFalse(probe["below_baseline"])
        self.assertTrue(probe["selfcheck_ok"])
        self.assertTrue(probe["help_ok"])
        self.assertTrue(probe["flags"]["sampling"])
        self.assertTrue(probe["flags"]["dom_v2"])
        self.assertEqual(probe["status"], "ok")
        self.assertTrue(probe["accepted"])
        self.assertFalse(probe["is_prerelease"])


class TestK2StaticFormats(K2Base):
    def _decode_png_jpg(self, path: Path, fmt: str, result: dict):
        from PIL import Image
        raw = path.read_bytes()
        magic = raw[:8] == b"\x89PNG\r\n\x1a\n" if fmt == "PNG" else raw[:3] == b"\xff\xd8\xff"
        self.assertTrue(magic, f"{fmt} magic")
        with Image.open(path) as im:
            im.load()
            self.assertEqual(im.format, "PNG" if fmt == "PNG" else "JPEG")
            self.assertEqual(im.size, (480, 270))
            self.assertEqual(im.mode, result.get("pix_fmt"))
            rgb = im.convert("RGB")
            self.assertTrue(any(lo != hi for lo, hi in rgb.getextrema()), "uniform image")
            dark = sum(1 for v in rgb.crop((20, 40, 420, 150)).convert("L").tobytes() if v < 120)
            self.assertGreater(dark, 400, "title ink missing")
        self.assertEqual(len(raw), result["bytes"])
        self.assertEqual((result["width"], result["height"]), (480, 270))

    def test_static_clean_all_seven_formats_pass_and_decode(self):
        import pypdfium2 as pdfium
        from PIL import Image
        src = make_project(self.tmp / "clean", CLEAN_HTML)
        out_dir = self.tmp / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        expectations = {
            "PNG": ("browser", "RGB", ""),
            "JPG": ("browser", "RGB", ""),
            "SVG": ("browser-dom", "", "dom"),
            "AI": ("browser-dom", "", "dom-v2"),
            "PDF": ("browser-dom", "", "dom-v2"),
            "EPS": ("browser-dom", "", "dom"),
            "PPTX": ("kiln", "", ""),
        }
        for fmt, (engine, pix, vector) in expectations.items():
            with self.subTest(fmt=fmt):
                dst = out_dir / f"poster.{fmt.lower()}"
                rc, res, _ = self.run_export(src, dst, fmt)
                self.assertEqual(rc, 0, res)
                self.assertTrue(res["ok"], res)
                self.assertTrue(res["pass"], res)
                self.assertEqual(res["verification_status"], "quality_pass")
                self.assertFalse(res["degraded"])
                self.assertIsInstance(res["warnings_by_kind"], dict)
                self.assertEqual(res["engine"], engine)
                self.assertEqual(res.get("vector", ""), vector)
                if fmt in ("PNG", "JPG"):
                    self.assertEqual(res.get("encoder", ""), "")
                    self.assertEqual(res.get("pix_fmt"), pix)
                    self._decode_png_jpg(dst, fmt, res)
                elif fmt == "SVG":
                    raw = dst.read_text(encoding="utf-8")
                    root = ET.fromstring(raw)
                    self.assertEqual(root.tag.split("}")[-1], "svg")
                    self.assertEqual(root.attrib.get("viewBox"), "0 0 480 270")
                    texts = "".join("".join(el.itertext()) for el in root.iter() if el.tag.split("}")[-1] == "text")
                    self.assertIn("跨仓联调", texts)
                    self.assertIn("ARTBOARD", texts.upper())
                    shapes = sum(1 for el in root.iter()
                                 if el.tag.split("}")[-1] in {"rect", "circle", "path", "ellipse", "polygon", "line"})
                    self.assertGreaterEqual(shapes, 3)
                    self.assertNotIn("image missing", raw)
                    self.assertEqual(len(raw.encode("utf-8")), res["bytes"])
                elif fmt in ("AI", "PDF"):
                    raw = dst.read_bytes()
                    header = raw[:2048]
                    self.assertTrue(raw.startswith(b"%PDF-"))
                    if fmt == "AI":
                        self.assertTrue(b"AI8_CreatorVersion" in header or b"AI9_PrivateData" in header)
                    else:
                        self.assertNotIn(b"AI8_CreatorVersion", header)
                    with pdfium.PdfDocument(str(dst)) as doc:
                        self.assertEqual(len(doc), 1)
                        self.assertEqual(res["pages"], 1)
                        self.assertEqual([round(v) for v in doc[0].get_size()], [480, 270])
                        text = doc[0].get_textpage().get_text_bounded()
                        self.assertIn("跨仓联调", text)
                        self.assertIn("ARTBOARD", text.upper())
                        self.assertIn("KILN", text.upper())
                        rendered = doc[0].render(scale=0.5).to_pil().convert("RGB")
                        self.assertTrue(any(lo != hi for lo, hi in rendered.getextrema()))
                    self.assertEqual(len(raw), res["bytes"])
                    self.assertIn("pix_fmt", res)
                elif fmt == "EPS":
                    raw = dst.read_bytes()
                    self.assertTrue(raw.startswith(b"%!PS-Adobe"))
                    self.assertIn(b"EPSF", raw[:128])
                    self.assertIn(b"%%EOF", raw[-1024:])
                    box = re.search(rb"%%BoundingBox:\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)", raw)
                    self.assertIsNotNone(box)
                    l, b, r, t = map(int, box.groups())
                    self.assertEqual((r - l, t - b), (480, 270))
                    self.assertEqual(res["width"], 480)
                    self.assertEqual(res["height"], 270)
                    self.assertEqual(len(raw), res["bytes"])
                    with tempfile.TemporaryDirectory() as td:
                        prove = subprocess.run(
                            [GS, "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dEPSCrop",
                             "-dTextAlphaBits=4", "-dGraphicsAlphaBits=4", "-sDEVICE=png16m",
                             "-r72", "-sOutputFile=proof.png", "-f", str(dst.resolve())],
                            cwd=td, capture_output=True, text=True, timeout=120)
                        self.assertEqual(prove.returncode, 0, prove.stderr)
                        with Image.open(Path(td) / "proof.png") as proof:
                            proof.load()
                            self.assertEqual(proof.size, (480, 270))
                            self.assertTrue(any(lo != hi for lo, hi in proof.convert("RGB").getextrema()))
                elif fmt == "PPTX":
                    raw = dst.read_bytes()
                    with zipfile.ZipFile(dst) as z:
                        self.assertIsNone(z.testzip())
                        names = z.namelist()
                        for member in ("[Content_Types].xml", "ppt/presentation.xml", "ppt/slides/slide1.xml"):
                            self.assertIn(member, names)
                        pres = z.read("ppt/presentation.xml").decode("utf-8")
                        match = re.search(r'<p:sldSz cx="(\d+)" cy="(\d+)"', pres)
                        self.assertIsNotNone(match)
                        self.assertAlmostEqual(int(match.group(1)) / 9525, 480.0, places=1)
                        self.assertAlmostEqual(int(match.group(2)) / 9525, 270.0, places=1)
                        slide = z.read("ppt/slides/slide1.xml").decode("utf-8")
                        texts = "".join(re.findall(r"<a:t>([^<]*)</a:t>", slide))
                        self.assertIn("跨仓联调", texts)
                        self.assertIn("ARTBOARD", texts.upper())
                        self.assertIn("<p:spTree>", slide)
                        self.assertGreaterEqual(slide.count("<p:sp>"), 2)
                    self.assertEqual(len(raw), res["bytes"])
                    self.assertEqual(res["width"], 480.0)
                    self.assertEqual(res["height"], 270.0)

    def test_inline_svg_legacy_dom_degradation_is_consistent(self):
        """内联 SVG 在旧 dom 车道(SVG/EPS)被栅格化且占位(含 image_missing 告警)：
        K1 残余风险实证；export.py 必须以 pass=false 隔离产物，独立解码须见到占位。"""
        src = make_project(self.tmp / "inline", INLINE_SVG_HTML)
        out_dir = self.tmp / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        for fmt in ("SVG", "EPS"):
            with self.subTest(fmt=fmt):
                dst = out_dir / f"inline.{fmt.lower()}"
                rc, res, _ = self.run_export(src, dst, fmt)
                self.assertEqual(rc, 1, res)
                self.assertTrue(res["ok"])
                self.assertFalse(res["pass"])
                self.assertEqual(res["verification_status"], "unverified")
                self.assertTrue(res["degraded"])
                self.assertIn("ENGINE_REPORTED_DEGRADED", res["blocking"])
                wbk = res["warnings_by_kind"]
                self.assertEqual(wbk.get("inline_svg_rasterized"), 1, wbk)
                self.assertEqual(wbk.get("image_missing"), 1, wbk)
                self.assertFalse(dst.exists(), "unverified output must not overwrite target")
                artifact = Path(res["path"])
                self.assertIn(".unverified-", artifact.name)
                self.assertTrue(artifact.is_file())
                if fmt == "SVG":
                    raw = artifact.read_text(encoding="utf-8")
                    self.assertIn("image missing", raw)
                    self.assertIn("跨仓联调", raw)
                else:
                    raw = artifact.read_bytes()
                    self.assertTrue(raw.startswith(b"%!PS-Adobe"))
                    self.assertIn(b"closepath stroke", raw)
                    self.assertNotIn(b"image missing", raw)


class TestK2MotionAndTransparent(K2Base):
    def _bar_span(self, im):
        rgb = im.convert("RGB")
        xs = []
        for y in range(58, 68):
            for x in range(480):
                r, g, b = rgb.getpixel((x, y))
                if g > 150 and b > 100 and r < 160:
                    xs.append(x)
        return [min(xs), max(xs)] if xs else None

    def test_gif_and_mp4_sampling_loop_hold(self):
        from PIL import Image
        src = make_project(self.tmp / "motion", MOTION_HTML, with_font=False)
        out_dir = self.tmp / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        expected_last = {"loop": [227, 342], "hold": [240, 359]}
        for fmt in ("GIF", "MP4"):
            low = fmt.lower()
            for sampling in ("loop", "hold"):
                with self.subTest(fmt=fmt, sampling=sampling):
                    dst = out_dir / f"poster_{low}_{sampling}.{low}"
                    rc, res, _ = self.run_export(
                        src, dst, fmt, ["--fps", "15", "--duration", "1", "--sampling", sampling])
                    self.assertEqual(rc, 0, res)
                    self.assertTrue(res["pass"], res)
                    self.assertEqual(res["verification_status"], "quality_pass")
                    self.assertEqual(res["sampling"], sampling)
                    self.assertEqual(res["frames"], 15)
                    self.assertAlmostEqual(res["duration"], 1.0, delta=0.11)
                    self.assertEqual((res["width"], res["height"]), (480, 270))
                    self.assertFalse(res["degraded"])
                    if fmt == "GIF":
                        raw = dst.read_bytes()
                        self.assertIn(raw[:6], (b"GIF89a", b"GIF87a"))
                        self.assertEqual(res["engine"], "browser-anim")
                        self.assertIn("palettegen", res["encoder"])
                        self.assertIn("paletteuse", res["encoder"])
                        self.assertEqual(res["pix_fmt"], "P")
                        with Image.open(dst) as im:
                            self.assertEqual(im.format, "GIF")
                            self.assertEqual(im.size, (480, 270))
                            self.assertEqual(im.mode, "P")
                            self.assertEqual(im.n_frames, 15)
                            self.assertEqual(im.info.get("loop"), 0)
                            durations = []
                            for i in range(im.n_frames):
                                im.seek(i)
                                im.load()
                                durations.append(im.info.get("duration"))
                            self.assertEqual(sum(durations), 1000)
                            im.seek(0); im.load(); first = self._bar_span(im)
                            im.seek(7); im.load(); mid = self._bar_span(im)
                            im.seek(14); im.load(); last = self._bar_span(im)
                        self.assertEqual(first, [40, 99])
                        self.assertEqual(mid, [133, 220])
                        self.assertEqual(last, expected_last[sampling])
                        self.assertEqual(len(raw), res["bytes"])
                    else:
                        raw = dst.read_bytes()
                        self.assertEqual(raw[4:8], b"ftyp")
                        self.assertEqual(res["engine"], "browser-anim")
                        self.assertEqual(res["encoder"], "libx264")
                        self.assertEqual(res["pix_fmt"], "yuv420p")
                        probe = subprocess.run(
                            [FFPROBE, "-v", "error", "-count_frames", "-show_streams", "-show_format",
                             "-of", "json", str(dst)], capture_output=True, text=True, timeout=120)
                        self.assertEqual(probe.returncode, 0, probe.stderr)
                        meta = json.loads(probe.stdout)
                        stream = next(s for s in meta["streams"] if s["codec_type"] == "video")
                        self.assertEqual(stream["codec_name"], "h264")
                        self.assertEqual(stream["pix_fmt"], "yuv420p")
                        self.assertEqual((stream["width"], stream["height"]), (480, 270))
                        self.assertEqual(int(stream["nb_read_frames"]), 15)
                        self.assertAlmostEqual(float(stream["duration"]), 1.0, delta=0.11)
                        self.assertIn("mp4", meta["format"]["format_name"])
                        self.assertFalse(any(s["codec_type"] == "audio" for s in meta["streams"]))
                        self.assertIn("libx264", (stream.get("tags") or {}).get("encoder", ""))
                        spans = {}
                        for idx in (0, 7, 14):
                            png = subprocess.check_output(
                                [FFMPEG, "-v", "error", "-i", str(dst), "-vf", f"select=eq(n\\,{idx})",
                                 "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "pipe:1"], timeout=60)
                            with Image.open(io.BytesIO(png)) as frame:
                                spans[idx] = self._bar_span(frame)
                        self.assertEqual(spans[0], [40, 99])
                        self.assertEqual(spans[7], [133, 220])
                        self.assertEqual(spans[14], expected_last[sampling])
                        self.assertEqual(len(raw), res["bytes"])

    def test_transparent_png_is_true_rgba_with_zero_alpha_corners(self):
        from PIL import Image
        src = make_project(self.tmp / "transparent", TRANSPARENT_HTML, with_font=False)
        dst = self.out_path("alpha.png")
        rc, res, _ = self.run_export(src, dst, "PNG", ["--transparent"])
        self.assertEqual(rc, 0, res)
        self.assertTrue(res["pass"], res)
        self.assertEqual(res["verification_status"], "quality_pass")
        self.assertEqual(res["mode"], "RGBA")
        self.assertEqual(res["pix_fmt"], "RGBA")
        self.assertTrue(res["alpha"])
        self.assertFalse(res["degraded"])
        raw = dst.read_bytes()
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        with Image.open(dst) as im:
            im.load()
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.getbands(), ("R", "G", "B", "A"))
            self.assertEqual(im.size, (480, 270))
            corners = [im.getpixel(p) for p in [(0, 0), (479, 0), (0, 269), (479, 269)]]
            for corner in corners:
                self.assertEqual(corner, (0, 0, 0, 0))
            self.assertEqual(im.getchannel("A").getextrema(), (0, 255))
            self.assertEqual(im.getpixel((240, 135))[3], 255)
        self.assertEqual(len(raw), res["bytes"])


class TestK2Gates(K2Base):
    def _multi_fixture(self):
        a = make_project(self.tmp / "page_a", multi_page_html("A", "#d00000", "多源A页", "PAGE_A_K2", "multi-source PDF/AI page one"),
                         with_font=False)
        b = make_project(self.tmp / "page_b", multi_page_html("B", "#0033cc", "多源B页", "PAGE_B_K2", "multi-source PDF/AI page two"),
                         with_font=False)
        return a, b

    def test_multisource_pdf_ai_two_pages_and_svg_eps_rejected_keep_old(self):
        import pypdfium2 as pdfium
        a, b = self._multi_fixture()
        out_dir = self.tmp / "out"
        out_dir.mkdir(exist_ok=True)
        for fmt in ("PDF", "AI"):
            with self.subTest(fmt=fmt):
                dst = out_dir / f"multi.{fmt.lower()}"
                res = self.deliver_multi([a, b], dst, fmt)
                self.assertTrue(res["ok"], res)
                self.assertTrue(res["pass"], res)
                self.assertEqual(res["verification_status"], "quality_pass")
                self.assertEqual(res["pages"], 2)
                self.assertEqual(res["content"], "pages")
                self.assertEqual(res["page_content"], ["extracted", "extracted"])
                self.assertFalse(res["degraded"])
                raw = dst.read_bytes()
                header = raw[:2048]
                self.assertTrue(raw.startswith(b"%PDF-"))
                if fmt == "AI":
                    self.assertTrue(b"AI8_CreatorVersion" in header or b"AI9_PrivateData" in header)
                else:
                    self.assertNotIn(b"AI8_CreatorVersion", header)
                with pdfium.PdfDocument(str(dst)) as doc:
                    self.assertEqual(len(doc), 2)
                    texts = [doc[i].get_textpage().get_text_bounded() for i in range(2)]
                    for i in range(2):
                        self.assertEqual([round(v) for v in doc[i].get_size()], [480, 270])
                    self.assertTrue("多源A页" in texts[0] and "PAGE_A_K2" in texts[0], texts[0])
                    self.assertTrue("多源B页" in texts[1] and "PAGE_B_K2" in texts[1], texts[1])
                    self.assertNotIn("PAGE_B_K2", texts[0])
                    self.assertNotIn("PAGE_A_K2", texts[1])
        old = b"K2-OLD-MULTI-TARGET-MUST-SURVIVE" * 40
        for fmt in ("SVG", "EPS"):
            with self.subTest(fmt=fmt):
                dst = out_dir / f"multi_reject.{fmt.lower()}"
                dst.write_bytes(old)
                before = sha256_file(dst)
                res = self.deliver_multi([a, b], dst, fmt)
                self.assertFalse(res["ok"], res)
                self.assertFalse(res["pass"], res)
                self.assertEqual(res["verification_status"], "rejected")
                self.assertEqual(res["error"], "KILN_CLI_FAILED")
                self.assertIn("多源导出仅支持可多页合体的 PDF/AI", res.get("stderr", ""))
                self.assertEqual(sha256_file(dst), before, "old target changed")
                self.assertEqual(dst.read_bytes(), old)
                leftovers = [p.name for p in out_dir.iterdir()
                             if p.name.startswith(".") or (p.name.startswith(dst.name) and p.name != dst.name)]
                self.assertEqual(leftovers, [])

    def test_vector_strict_rejects_degraded_releases_clean(self):
        degraded = make_project(self.tmp / "degraded", DEGRADED_HTML, with_font=False)
        clean = make_project(self.tmp / "clean", multi_page_html("A", "#d00000", "多源A页", "PAGE_A_K2",
                                                               "strict clean page"), with_font=False)
        out_dir = self.tmp / "out"
        out_dir.mkdir(exist_ok=True)
        old = b"K2-OLD-STRICT-TARGET" * 40
        # (a) Kiln CLI strict 拒收降级稿 rc4，旧目标不变，stderr 单行 JSON
        dst = out_dir / "strict_degraded.pdf"
        dst.write_bytes(old)
        before = sha256_file(dst)
        proc = subprocess.run([str(KILN), "export", "--source", str(degraded), "--output", str(dst),
                               "--format", "PDF", "--vector", "strict", "--width", "480", "--height", "270"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=clean_env(), timeout=300)
        self.assertEqual(proc.returncode, 4, proc.stderr)
        self.assertEqual(sha256_file(dst), before)
        self.assertEqual(dst.read_bytes(), old)
        reject = None
        for line in proc.stderr.strip().splitlines():
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict) and obj.get("ok") is False and "strict" in str(obj.get("error", "")):
                reject = obj
        self.assertIsNotNone(reject, proc.stderr)
        self.assertTrue(reject.get("degraded"))
        self.assertEqual(reject.get("warnings_by_kind", {}).get("raster_isolated"), 1)
        # (b) Kiln CLI strict 干净稿 rc0 且无告警
        dst_clean = out_dir / "strict_clean.pdf"
        proc = subprocess.run([str(KILN), "export", "--source", str(clean), "--output", str(dst_clean),
                               "--format", "PDF", "--vector", "strict", "--width", "480", "--height", "270"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=clean_env(), timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        info = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(info["ok"])
        self.assertEqual(info["vector"], "dom-v2")
        self.assertEqual(info["warnings"], 0)
        self.assertFalse(info["degraded"])
        self.assertTrue(dst_clean.read_bytes().startswith(b"%PDF-"))
        # (c) export.py 层（deliver 传入 vector='strict'）
        dst = out_dir / "exportpy_strict_degraded.pdf"
        dst.write_bytes(old)
        before = sha256_file(dst)
        res = self.deliver_strict(degraded, dst)
        self.assertFalse(res["ok"], res)
        self.assertFalse(res["pass"])
        self.assertEqual(res["error"], "KILN_CLI_FAILED")
        self.assertIn("strict", res.get("stderr", ""))
        self.assertEqual(sha256_file(dst), before)
        res = self.deliver_strict(clean, out_dir / "exportpy_strict_clean.pdf")
        self.assertTrue(res["ok"] and res["pass"], res)
        self.assertEqual(res["verification_status"], "quality_pass")
        self.assertEqual(res["vector"], "dom-v2")
        self.assertFalse(res["degraded"])
        # (d) CLI 接收 strict 并将拒收结果写入 JSON，旧目标保持不变。
        cli_dst = out_dir / "cli_probe.pdf"
        cli_dst.write_bytes(old)
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "export.py"),
             "--source", str(degraded), "--output", str(out_dir / "cli_probe.pdf"),
             "--format", "PDF", "--vector", "strict", "--width", "480", "--height", "270"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=clean_env(), timeout=60)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        report = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertFalse(report['ok'])
        self.assertFalse(report['pass'])
        self.assertEqual(report['error'], 'KILN_CLI_FAILED')
        self.assertIn('strict', report['stderr'])
        self.assertEqual(cli_dst.read_bytes(), old)

    def test_setup_kiln_four_gates_upgrade_failure_preserve_and_rollback(self):
        import _runtime
        work = self.tmp / "setup"
        work.mkdir()
        target = work / "Kiln-noGUI-CLI.exe"
        shutil.copy2(KILN_015, target)
        cfg = work / "config.json"
        cfg.write_text(json.dumps({"kiln_cli_exe": str(target.resolve()),
                                   "_note": "K2-TEMP-CONFIG-MUST-KEEP"}, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        # 1) 四门禁全通升级
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "setup_kiln.py"),
             "--force", "--exe", str(KILN), "--config", str(cfg)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=clean_env(kiln=False), timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("样张试跑: 160x120 PNG", proc.stdout)
        self.assertEqual(sha256_file(target), KILN_SHA)
        backup = work / "Kiln-noGUI-CLI.exe.prev.bak"
        self.assertTrue(backup.is_file())
        self.assertEqual(sha256_file(backup), KILN_015_SHA)
        data = json.loads(cfg.read_text(encoding="utf-8"))
        self.assertEqual(data["kiln_cli_exe"], str(target.resolve()))
        self.assertEqual(data["_note"], "K2-TEMP-CONFIG-MUST-KEEP")
        self.assertEqual([p.name for p in work.iterdir() if ".staging-" in p.name], [])
        # 2) 门禁 1 摘要不符：旧引擎/配置保持不变，隔离候选保留诊断
        fail_dir = self.tmp / "sha_fail"
        fail_dir.mkdir()
        fail_target = fail_dir / "Kiln-noGUI-CLI.exe"
        shutil.copy2(KILN_015, fail_target)
        fail_cfg = fail_dir / "config.json"
        fail_cfg.write_text(json.dumps({"kiln_cli_exe": str(fail_target.resolve()),
                                        "_note": "MUST-KEEP"}, ensure_ascii=False), encoding="utf-8")
        cfg_before = sha256_file(fail_cfg)
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "setup_kiln.py"),
             "--force", "--exe", str(KILN), "--sha256", "0" * 64, "--config", str(fail_cfg)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=clean_env(kiln=False), timeout=120)
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertIn("门禁: sha256", proc.stdout)
        self.assertEqual(sha256_file(fail_target), KILN_015_SHA)
        self.assertEqual(sha256_file(fail_cfg), cfg_before)
        self.assertTrue([p.name for p in fail_dir.iterdir() if ".staging-" in p.name])
        # 3) 回退：.prev.bak 恢复旧引擎 → 重新探测 0.15.0 禁用 sampling，导出拒绝
        shutil.copy2(backup, target)
        self.assertEqual(sha256_file(target), KILN_015_SHA)
        with patched_environ(clean_env(kiln=False)):
            _runtime.clear_probe_cache()
            probe = _runtime.probe_kiln_capabilities(str(target))
        self.assertEqual(probe["version"], "0.15.0")
        self.assertTrue(probe["below_baseline"])
        self.assertFalse(probe["flags"]["sampling"])
        self.assertFalse(probe["flags"]["dom_v2"])
        motion = make_project(self.tmp / "motion", MOTION_HTML, with_font=False)
        dst = self.out_path("rollback.gif")
        rc, res, _ = self.run_export(
            motion, dst, "GIF", ["--fps", "15", "--duration", "1", "--sampling", "loop"],
            env=clean_env(kiln=False, extra={"ARTBOARD_KILN_CLI": str(target)}), timeout=120)
        self.assertEqual(rc, 1, res)
        self.assertFalse(res["pass"])
        self.assertEqual(res["error"], "KILN_SAMPLING_UNSUPPORTED")
        self.assertTrue(res.get("below_baseline"))
        self.assertFalse(dst.exists())


class TestK2ReadonlyGuards(K2Base):
    def test_official_config_and_installed_binary_untouched(self):
        self.assertEqual(sha256_file(CONFIG_JSON), CONFIG_JSON_SHA)
        self.assertEqual(json.loads(CONFIG_JSON.read_text(encoding="utf-8-sig"))["kiln_cli_exe"],
                         r"D:\artboard-tools\Kiln-noGUI-CLI.exe")
        self.assertEqual(sha256_file(KILN_015), KILN_015_SHA)
        self.assertEqual(sha256_file(KILN), KILN_SHA)

    def test_vellumbench_baseline_clean_and_compat_log(self):
        if not VELLUMBENCH.is_dir():
            self.skipTest("VellumBench not present")
        head = subprocess.check_output(["git", "-C", str(VELLUMBENCH), "rev-parse", "HEAD"],
                                       text=True, encoding="utf-8", errors="replace").strip()
        self.assertEqual(head, VELUMBENCH_BASELINE)
        status = subprocess.check_output(["git", "-C", str(VELLUMBENCH), "status", "--porcelain"],
                                         text=True, encoding="utf-8", errors="replace").strip()
        self.assertEqual(status, "", "VellumBench worktree must remain clean")
        if not K2_EVIDENCE_LOG.is_file():
            self.skipTest("K2 VellumBench compat log not generated yet")
        text = K2_EVIDENCE_LOG.read_text(encoding="utf-8", errors="replace")
        self.assertIn("CARGO_BUILD_JOBS=2 cargo check --workspace --tests", text)
        self.assertIn("CARGO_CHECK_RC=0", text)
        self.assertIn("git status before: []", text)
        self.assertIn("git status after: []", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
