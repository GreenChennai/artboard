#!/usr/bin/env python3
"""V2.3.1 DEL1 验收：Kiln 接入、安全升级、交付质量门禁与成品登记表。

覆盖：
  1. 三版本真机探测：0.15.0 / 0.16.0 / 0.16.0-rc.1 的完整 SemVer、基线、预发布门槛与能力集。
  2. 升级失败保旧：sha256 不符 / selfcheck 非零 / 样张试跑失败 均不改动旧引擎与临时配置。
  3. 拒收旧稿：export.py 与 gzh_cover.py 失败时旧成品逐字节不变，未核验稿只落 .unverified-*，
     且不进入 _artifact_registry 可信清单。
  4. quick_render.py 分级：坏图/文本溢出 rendered=True 但 quality_pass=False、verification_status=rendered。
  5. 0.16.0 隔离真跑：最小 HTML → PNG 与 PDF，并解码核验。
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

KILN_015 = Path(r"D:\artboard-tools\Kiln-noGUI-CLI.exe")
KILN_016 = Path(r"D:\Github\Kiln\target\release\kiln-cli.exe")
KILN_RC = Path(r"D:\Github\VellumBench\target\release\kiln-cli.exe")
KILN_015_SHA = "14aeea5e76606c347b68dcdbc3a04874fb258f86d7443f3c9c32a863fca2c0cf"
KILN_016_SHA = hashlib.sha256(KILN_016.read_bytes()).hexdigest() if KILN_016.is_file() else ""
KILN_RC_SHA = hashlib.sha256(KILN_RC.read_bytes()).hexdigest() if KILN_RC.is_file() else ""

FAKE_ENGINE_PY = '''import json, os, sys
from PIL import Image
args = sys.argv[1:]
def val(flag, default=None):
    return args[args.index(flag) + 1] if flag in args else default
if args and args[0] == "--version":
    print("Kiln-noGUI-cli " + os.environ.get("FAKE_ENGINE_VERSION", "0.16.0"))
    raise SystemExit(0)
if len(args) >= 2 and args[0] == "export" and "--help" in args:
    print("Usage: fake export [OPTIONS] --source <SOURCES> --output <OUTPUT>")
    print("  --format <F> --width <W> --height <H> --scale <S> --engine <E>")
    print("  --vector <V> --duration <D> --fps <F> --webgpu --sampling <S>")
    print("  --encoder <E> --render <R> --profile <P> --workers <W>")
    print("  --transparent --jpeg-quality <Q> --max-wait <S> --wall dom-v2")
    raise SystemExit(0)
if args and args[0] == "selfcheck":
    if os.environ.get("FAKE_SELFCHECK_FAIL"):
        print("fake selfcheck failed", file=sys.stderr)
        raise SystemExit(7)
    print(json.dumps({"ok": True, "engine": "kiln"}))
    raise SystemExit(0)
if args and args[0] == "img" and len(args) > 1 and args[1] == "stitch":
    inputs = val("--inputs", "").split(",")
    out = val("--output")
    gap = int(val("--gap", "0") or 0)
    bg = val("--bg", "#ffffff").lstrip("#")
    color = tuple(int(bg[i:i + 2], 16) for i in (0, 2, 4))
    ims = [Image.open(p).convert("RGB") for p in inputs]
    width = sum(im.width for im in ims) + gap * (len(ims) - 1)
    height = max(im.height for im in ims)
    canvas = Image.new("RGB", (width, height), color)
    x = 0
    for im in ims:
        canvas.paste(im, (x, (height - im.height) // 2))
        x += im.width + gap
    canvas.save(out, "PNG")
    print(json.dumps({"ok": True, "width": width, "height": height}))
    raise SystemExit(0)
if args and args[0] == "export":
    if os.environ.get("FAKE_SAMPLE_FAIL"):
        print("fake sample export failed", file=sys.stderr)
        raise SystemExit(9)
    style = os.environ.get("FAKE_IMAGE_STYLE", "white")
    out = val("--output")
    fmt = val("--format", "PNG")
    width = int(val("--width", "320") or 0) or 320
    height = int(val("--height", "240") or 0) or 240
    scale = int(val("--scale", "1") or 1)
    width, height = width * scale, height * scale
    if os.environ.get("FAKE_BAD_SIZE"):
        width, height = 10, 20
    if style in ("pattern25", "pattern75"):
        image = Image.new("RGB", (width, height), (0, 0, 0))
        pixels = image.load()
        for y in range(height):
            for x in range(width):
                cell = ((x // 3) + (y // 3)) % 4
                if (style == "pattern25" and cell == 0) or (style == "pattern75" and cell != 0):
                    pixels[x, y] = (255, 255, 255)
    else:
        image = Image.new("RGB", (width, height), (255, 255, 255))
        pixels = image.load()
        for y in range(min(32, height)):
            for x in range(min(32, width)):
                pixels[x, y] = (0, 0, 0)
    if fmt == "JPG":
        image.save(out, "JPEG", quality=92)
    else:
        image.save(out, "PNG")
    if os.environ.get("FAKE_ASSET_MISSING"):
        print(json.dumps({"domwarn": "静态资源 404:missing.png(浏览器车道;字体/脚本缺失会静默降级)"},
                         ensure_ascii=False), file=sys.stderr)
    print(json.dumps({"ok": True, "format": fmt, "width": width, "height": height,
                      "bytes": os.path.getsize(out), "frames": 1, "degraded": False,
                      "warnings": 0, "engine": "browser"}))
    raise SystemExit(0)
print("unknown args", args, file=sys.stderr)
raise SystemExit(2)
'''


def clean_env(**extra) -> dict:
    env = os.environ.copy()
    for key in ("ARTBOARD_KILN_CLI", "ARTBOARD_ALLOW_PRERELEASE_KILN",
                "ARTBOARD_ARTIFACT_REGISTRY", "ARTBOARD_STUDIO"):
        env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    for key, value in extra.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = str(value)
    return env


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def write_fake_engine(directory: Path, name: str, marker: str = "") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    script = directory / f"{name}.py"
    script.write_text(FAKE_ENGINE_PY, encoding="utf-8")
    wrapper = directory / f"{name}.cmd"
    wrapper.write_text(
        f'@echo off\r\nREM {marker or name}\r\n"{sys.executable}" "{script}" %*\r\nexit /b %ERRORLEVEL%\r\n',
        encoding="utf-8",
    )
    return wrapper


def run_script(script: str, args, *, env=None, timeout=300):
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPTS / script), *[str(a) for a in args]],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env or clean_env(), timeout=timeout,
    )


def last_json(stdout: str) -> dict:
    lines = [line for line in stdout.splitlines() if line.strip()]
    if not lines:
        raise AssertionError("empty stdout")
    return json.loads(lines[-1])


class TestDel1SemVerAndProbe(unittest.TestCase):
    def setUp(self):
        from _runtime import clear_probe_cache
        clear_probe_cache()

    def test_parse_semver_full_fields_and_precedence(self):
        from _runtime import parse_semver
        semver = parse_semver("0.16.0-rc.1")
        self.assertEqual((semver.major, semver.minor, semver.patch), (0, 16, 0))
        self.assertEqual(semver.prerelease, "rc.1")
        self.assertTrue(semver.is_prerelease)
        self.assertEqual(semver["prerelease"], "rc.1")
        self.assertFalse(parse_semver("0.16.0").is_prerelease)
        self.assertLess(parse_semver("0.16.0-rc.1"), parse_semver("0.16.0"))
        self.assertLess(parse_semver("0.15.9"), parse_semver("0.16.0-rc.1"))
        self.assertEqual(parse_semver("0.16.0+build.7"), parse_semver("0.16.0"))
        self.assertIn("+build.7", str(parse_semver("0.16.0+build.7")))
        with self.assertRaises(ValueError):
            parse_semver("0.16")
        with self.assertRaises(ValueError):
            parse_semver("not-a-version")

    def test_ffmpeg_discovery_real_encode_and_probe(self):
        from _runtime import discover
        found = discover(config={})['ffmpeg']
        self.assertTrue(found['available'], found)
        exe = Path(found['path'])
        probe = exe.with_name('ffprobe' + exe.suffix)
        self.assertTrue(probe.is_file(), probe)
        buf = subprocess.run([str(exe), '-v', 'error', '-f', 'lavfi', '-i', 'color=s=128x96:r=5:d=1',
                              '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-movflags', 'frag_keyframe+empty_moov',
                              '-f', 'mp4', 'pipe:1'], capture_output=True, check=True, timeout=20).stdout
        self.assertEqual(buf[4:8], b'ftyp')
        report = subprocess.run([str(probe), '-v', 'error', '-count_frames', '-show_entries',
                                 'stream=codec_name,pix_fmt,nb_read_frames,width,height', '-of', 'json', 'pipe:0'],
                                input=buf, capture_output=True, check=True, timeout=20)
        self.assertEqual(json.loads(report.stdout)['streams'], [dict(codec_name='h264', width=128, height=96,
                                                                    pix_fmt='yuv420p', nb_read_frames='5')])

    def test_three_real_kiln_capability_probes(self):
        from _runtime import parse_semver, probe_kiln_capabilities
        import setup_kiln
        for exe in (KILN_015, KILN_016, KILN_RC):
            self.assertTrue(exe.is_file(), f"missing real Kiln candidate: {exe}")
        self.assertEqual(setup_kiln.read_version(str(KILN_015)), "0.15.0")
        rel_ver = setup_kiln.read_version(str(KILN_016))
        self.assertGreaterEqual(parse_semver(rel_ver), parse_semver("0.16.0"))
        self.assertFalse(parse_semver(rel_ver).is_prerelease)
        self.assertEqual(setup_kiln.read_version(str(KILN_RC)), "0.16.0-rc.1")
        self.assertEqual(setup_kiln.vtuple("0.16.0-rc.1"), (0, 16, 0))

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ARTBOARD_ALLOW_PRERELEASE_KILN", None)
            p15 = probe_kiln_capabilities(str(KILN_015))
            self.assertTrue(p15["available"])
            self.assertEqual(p15["version"], "0.15.0")
            self.assertFalse(p15["is_prerelease"])
            self.assertFalse(p15["meets_baseline"])
            self.assertTrue(p15["below_baseline"])
            self.assertEqual(p15["status"], "below_baseline")
            self.assertEqual(p15["error"], "below_baseline")
            self.assertFalse(p15["accepted"])
            self.assertTrue(p15["selfcheck_ok"])
            self.assertEqual(p15["sha256"], KILN_015_SHA)
            self.assertFalse(p15["flags"]["sampling"])
            self.assertNotIn("sampling", p15["flags"])
            self.assertTrue(p15["flags"]["webgpu"])
            self.assertTrue(p15["flags"]["vector"])
            self.assertTrue(p15["flags"]["encoder"])

            prc = probe_kiln_capabilities(str(KILN_RC))
            self.assertTrue(prc["available"])
            self.assertEqual(prc["version"], "0.16.0-rc.1")
            self.assertTrue(prc["is_prerelease"])
            self.assertTrue(prc["meets_baseline"])
            self.assertFalse(prc["below_baseline"])
            self.assertTrue(prc["prerelease_blocked"])
            self.assertEqual(prc["status"], "prerelease_blocked")
            self.assertIn("prerelease", prc["error"])
            self.assertFalse(prc["accepted"])
            self.assertTrue(prc["selfcheck_ok"])
            self.assertEqual(prc["sha256"], KILN_RC_SHA)
            self.assertTrue(prc["flags"]["sampling"])

            prc_allowed = probe_kiln_capabilities(str(KILN_RC), allow_prerelease=True)
            self.assertEqual(prc_allowed["version"], "0.16.0-rc.1")
            self.assertEqual(prc_allowed["status"], "ok")
            self.assertTrue(prc_allowed["accepted"])
            self.assertEqual(prc_allowed["error"], "")
            self.assertTrue(prc_allowed["allow_prerelease"])

            with patch.dict(os.environ, {"ARTBOARD_ALLOW_PRERELEASE_KILN": "1"}):
                prc_env = probe_kiln_capabilities(str(KILN_RC))
            self.assertEqual(prc_env["status"], "ok")
            self.assertTrue(prc_env["accepted"])

            p16 = probe_kiln_capabilities(str(KILN_016))
            self.assertGreaterEqual(parse_semver(p16["version"]), parse_semver("0.16.0"))
            self.assertFalse(p16["is_prerelease"])
            self.assertTrue(p16["meets_baseline"])
            self.assertFalse(p16["below_baseline"])
            self.assertEqual(p16["status"], "ok")
            self.assertTrue(p16["accepted"])
            self.assertEqual(p16["error"], "")
            self.assertTrue(p16["selfcheck_ok"])
            self.assertEqual(p16["sha256"], KILN_016_SHA)
            self.assertTrue(p16["flags"]["sampling"])
            self.assertIn("sampling", p16["flags"])
            self.assertTrue(p16["flags"]["webgpu"])
            self.assertTrue(p16["flags"]["vector"])
            self.assertTrue(p16["flags"]["encoder"])

    def test_015_sampling_disabled_in_export(self):
        import export
        self.assertFalse(export._supports(str(KILN_015), ("--sampling",)))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            html = root / "index.html"
            html.write_text("<body style='margin:0;background:#fff'>x</body>", encoding="utf-8")
            args = export.parser().parse_args([
                "--source", str(html), "--output", str(root / "out.gif"),
                "--format", "GIF", "--width", "120", "--height", "90",
                "--fps", "10", "--duration", "1", "--sampling", "loop",
            ])
            args = type("A", (), dict(vars(args)))()
            result = export.render(args, str(KILN_015))
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "KILN_SAMPLING_UNSUPPORTED")
        self.assertFalse(result["pass"])
        self.assertTrue(result.get("below_baseline"))
        self.assertIn("--sampling", result.get("hint", ""))

    def test_shared_frame_count_contract(self):
        import math
        import render_video_seek
        from _delivery import frame_count, sample_times
        for duration, fps in ((0.58, 25), (0.56, 25), (0.579999999, 25), (1.0, 30), (0.5, 5)):
            for policy in ("loop", "hold"):
                self.assertEqual(frame_count(duration, fps, policy),
                                 render_video_seek.frame_count(duration, fps, policy))
            # 旧采样契约：秒域向上取整（与 Kiln 0.16 legacy 实测 0.561*25→15 一致）
            self.assertEqual(frame_count(duration, fps, None),
                             max(1, math.ceil(duration * fps)))
        self.assertEqual(frame_count(0.58, 25, "loop"), 15)
        self.assertEqual(frame_count(0.579999999, 25, "hold"), 14)
        self.assertEqual(sample_times(0.7, 10, "hold")[-1], 0.7)
        with self.assertRaises(ValueError):
            frame_count(0, 25, "loop")
        with self.assertRaises(ValueError):
            frame_count(1, 25, "bad")

    def test_studio_dir_candidate_order(self):
        from _runtime import discover
        home_studio = Path.home() / "artboard-studio"
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ARTBOARD_STUDIO", None)
            entry = discover()["studio_dir"]
        if home_studio.is_dir():
            self.assertEqual(os.path.normcase(entry["path"]), os.path.normcase(str(home_studio)))
            self.assertEqual(entry["source"], "auto")
            self.assertTrue(entry["available"])
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"ARTBOARD_STUDIO": tmp}):
                entry = discover()["studio_dir"]
            self.assertEqual(entry["source"], "env")
            self.assertEqual(os.path.normcase(entry["path"]), os.path.normcase(tmp))
            self.assertTrue(entry["available"])


class TestDel1SetupUpgradeSafety(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.old_engine = write_fake_engine(self.root / "bin", "old-engine", marker="OLD-ENGINE-SENTINEL")
        self.config = self.root / "config.json"
        self.config.write_text(json.dumps({
            "kiln_cli_exe": str(self.old_engine),
            "_note": "MUST-REMAIN-BYTE-IDENTICAL",
        }, indent=2), encoding="utf-8")
        self.old_bytes = self.old_engine.read_bytes()
        self.old_sha = sha256_file(self.old_engine)
        self.config_bytes = self.config.read_bytes()
        # 候选与旧引擎不同字节
        self.candidate = write_fake_engine(self.root / "candidates", "new-engine", marker="NEW-ENGINE-CANDIDATE")
        self.candidate_sha = sha256_file(self.candidate)
        self.staging_glob = "old-engine.cmd.staging-*"

    def _setup(self, candidate, *, sha="", extra_env=None, timeout=300):
        args = ["--force", "--exe", str(candidate), "--config", str(self.config)]
        if sha:
            args += ["--sha256", sha]
        env = clean_env(**(extra_env or {}))
        return run_script("setup_kiln.py", args, env=env, timeout=timeout)

    def _assert_preserved(self):
        self.assertEqual(self.old_engine.read_bytes(), self.old_bytes)
        self.assertEqual(sha256_file(self.old_engine), self.old_sha)
        self.assertEqual(self.config.read_bytes(), self.config_bytes)

    def test_failure_sha256_mismatch_preserves_old(self):
        proc = self._setup(self.candidate, sha="0" * 64)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.returncode, 3)
        self._assert_preserved()
        staged = sorted((self.root / "bin").glob(self.staging_glob))
        self.assertTrue(staged, "failed candidate should stay in isolated staging for diagnosis")
        self.assertEqual(sha256_file(staged[0]), self.candidate_sha)
        self.assertIn("sha256", proc.stdout.lower())

    def test_failure_selfcheck_nonzero_preserves_old(self):
        proc = self._setup(self.candidate, sha=self.candidate_sha,
                           extra_env={"FAKE_SELFCHECK_FAIL": "1"})
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.returncode, 5)
        self._assert_preserved()
        staged = sorted((self.root / "bin").glob(self.staging_glob))
        self.assertTrue(staged, "failed candidate should stay in isolated staging for diagnosis")
        self.assertEqual(sha256_file(staged[0]), self.candidate_sha)
        self.assertIn("selfcheck", proc.stdout.lower())

    def test_failure_sample_export_preserves_old(self):
        proc = self._setup(self.candidate, sha=self.candidate_sha,
                           extra_env={"FAKE_SAMPLE_FAIL": "1"})
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.returncode, 6)
        self._assert_preserved()
        staged = sorted((self.root / "bin").glob(self.staging_glob))
        self.assertTrue(staged, "failed candidate should stay in isolated staging for diagnosis")
        self.assertEqual(sha256_file(staged[0]), self.candidate_sha)
        self.assertIn("sample", proc.stdout.lower())

    def test_prerelease_candidate_rejected_without_opt_in(self):
        prerelease = write_fake_engine(self.root / "candidates", "rc-engine", marker="RC-ENGINE")
        proc = self._setup(prerelease, sha=sha256_file(prerelease),
                           extra_env={"FAKE_ENGINE_VERSION": "0.16.0-rc.1"})
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.returncode, 4)
        self._assert_preserved()
        self.assertIn("prerelease", proc.stdout.lower())
        # 显式允许后可通过 4 道门禁并原子切换
        args = ["--force", "--exe", str(prerelease), "--config", str(self.config),
                "--sha256", sha256_file(prerelease), "--allow-prerelease"]
        env = clean_env(FAKE_ENGINE_VERSION="0.16.0-rc.1")
        proc_ok = run_script("setup_kiln.py", args, env=env, timeout=300)
        self.assertEqual(proc_ok.returncode, 0, proc_ok.stdout + proc_ok.stderr)
        self.assertEqual(self.old_engine.read_bytes(), prerelease.read_bytes())
        self.assertEqual(Path(str(self.old_engine) + ".prev.bak").read_bytes(), self.old_bytes)

    def test_successful_upgrade_atomic_and_backup(self):
        proc = self._setup(self.candidate, sha=self.candidate_sha)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(self.old_engine.read_bytes(), self.candidate.read_bytes())
        backup = Path(str(self.old_engine) + ".prev.bak")
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.read_bytes(), self.old_bytes)
        written = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(os.path.normcase(written["kiln_cli_exe"]),
                         os.path.normcase(str(self.old_engine)))
        self.assertEqual(written["_note"], "MUST-REMAIN-BYTE-IDENTICAL")
        self.assertFalse(list((self.root / "bin").glob(self.staging_glob)))


class TestDel1Registry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _png(self, path: Path, size=(120, 80), color="red") -> Path:
        from PIL import Image
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", size, color).save(path, "PNG")
        return path

    def test_legacy_project_readonly_not_polluted(self):
        import _artifact_registry as registry
        project = self.root / "legacy"
        (project / "src").mkdir(parents=True)
        (project / "src" / "index.html").write_text("<p>old</p>", encoding="utf-8")
        artifact = self._png(project / "export" / "a.png")
        before = sorted(str(p.relative_to(project)) for p in project.rglob("*"))
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ARTBOARD_ARTIFACT_REGISTRY", None)
            result = registry.try_record_artifact(
                project, artifact, role="final", purpose="hero",
                verification_status="quality_pass")
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "legacy_project_readonly")
        after = sorted(str(p.relative_to(project)) for p in project.rglob("*"))
        self.assertEqual(before, after)
        with self.assertRaises(registry.RegistryWriteRefused):
            registry.upsert_artifact(project, artifact, role="final", purpose="hero",
                                     verification_status="quality_pass")

    def test_explicit_and_new_project_registry_and_trust_filter(self):
        import _artifact_registry as registry
        # 显式登记路径：允许旧工程
        legacy = self.root / "legacy2"
        (legacy / "src").mkdir(parents=True)
        (legacy / "src" / "index.html").write_text("<p>old</p>", encoding="utf-8")
        good = self._png(legacy / "export" / "good.png", color="green")
        bad = self._png(legacy / "export" / "bad.unverified-123.png", color="red")
        rejected = self._png(legacy / "export" / "rejected.png", color="blue")
        reg_path = self.root / "explicit_registry.json"
        r1 = registry.try_record_artifact(legacy, good, role="final", purpose="hero",
                                          verification_status="quality_pass",
                                          registry_path=str(reg_path))
        self.assertTrue(r1["recorded"])
        registry.try_record_artifact(legacy, bad, role="unverified", purpose="derived",
                                     verification_status="unverified", registry_path=str(reg_path))
        registry.try_record_artifact(legacy, rejected, role="unverified", purpose="derived",
                                     verification_status="rejected", registry_path=str(reg_path))
        trusted = registry.list_artifacts(registry_path=str(reg_path))
        self.assertEqual([item["name"] for item in trusted], ["good.png"])
        all_items = registry.list_artifacts(registry_path=str(reg_path), include_untrusted=True)
        self.assertEqual(len(all_items), 3)
        entry = trusted[0]
        required = {
            "artifact_id", "project_id", "name", "rel_path", "role", "purpose",
            "entry_html", "source_revision", "render_revision", "format", "width",
            "height", "size_bytes", "mtime", "sha256", "verification_status", "media_id",
        }
        self.assertEqual(set(entry), required)
        self.assertRegex(entry["artifact_id"], r"^art_[0-9a-f]{12}$")
        self.assertRegex(entry["project_id"], r"^proj_[0-9a-f]{12}$")
        self.assertEqual((entry["width"], entry["height"], entry["format"]), (120, 80, "PNG"))
        # 新工程（project.json 含 project_id）自动原子登记
        new_project = self.root / "newproj"
        (new_project / "src").mkdir(parents=True)
        (new_project / "project.json").write_text(json.dumps({
            "project_id": "proj_0123456789ab", "name": "new",
        }), encoding="utf-8")
        new_artifact = self._png(new_project / "export" / "hero.png")
        env = clean_env()
        with patch.dict(os.environ, env, clear=True):
            r2 = registry.try_record_artifact(new_project, new_artifact, role="final",
                                              purpose="hero", verification_status="approved")
        self.assertTrue(r2["recorded"])
        self.assertEqual(r2["registry_path"], str(new_project / "artifacts.json"))
        self.assertTrue((new_project / "artifacts.json").is_file())
        auto = registry.list_artifacts(new_project)
        self.assertEqual(len(auto), 1)
        self.assertEqual(auto[0]["project_id"], "proj_0123456789ab")
        self.assertEqual(auto[0]["verification_status"], "approved")
        # 重复登记同一相对路径应更新而非重复
        registry.try_record_artifact(new_project, new_artifact, role="final", purpose="hero",
                                     verification_status="quality_pass")
        self.assertEqual(len(registry.list_artifacts(new_project, include_untrusted=False)), 1)
        self.assertEqual(registry.list_artifacts(new_project)[0]["verification_status"], "quality_pass")


class TestDel1ExportGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.fake = write_fake_engine(self.root / "fakebin", "fake-kiln")

    def _dark_project(self) -> Path:
        project = self.root / "proj"
        (project / "src").mkdir(parents=True, exist_ok=True)
        (project / "export").mkdir(parents=True, exist_ok=True)
        (project / "src" / "index.html").write_text(
            '<!doctype html><html><head><meta charset="utf-8"><style>'
            'html,body{margin:0;background:#0f1b3d}body{width:320px;height:240px;'
            'display:flex;align-items:center;justify-content:center;'
            'font:32px sans-serif;color:#ffffff}</style></head><body>测试正文</body></html>',
            encoding="utf-8",
        )
        return project

    def test_export_rejects_unverified_keeps_old_and_registry_trusted(self):
        project = self._dark_project()
        target = project / "export" / "poster.png"
        old_bytes = b"OLD-EXPORT-MUST-SURVIVE"
        target.write_bytes(old_bytes)
        registry_path = self.root / "registry.json"
        env = clean_env(ARTBOARD_KILN_CLI=str(self.fake),
                        FAKE_IMAGE_STYLE="pattern75",
                        ARTBOARD_ARTIFACT_REGISTRY=str(registry_path))
        proc = run_script("export.py", [
            "--source", project / "src" / "index.html", "--output", target,
            "--format", "PNG", "--width", "320", "--height", "240", "--scale", "1",
        ], env=env)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        result = last_json(proc.stdout)
        self.assertFalse(result["pass"], result)
        self.assertEqual(result["verification_status"], "unverified")
        self.assertEqual(result["content"], "UNVERIFIED")
        self.assertTrue(result["ok"])
        self.assertEqual(target.read_bytes(), old_bytes)
        produced = Path(result["path"])
        self.assertNotEqual(produced, target)
        self.assertIn(".unverified-", produced.name)
        self.assertTrue(produced.is_file())
        self.assertEqual(len(list((project / "export").glob("poster.unverified-*.png"))), 1)
        # 登记表可信清单不包含未核验稿
        import _artifact_registry as registry
        self.assertEqual(registry.list_artifacts(registry_path=str(registry_path)), [])
        all_entries = registry.list_artifacts(registry_path=str(registry_path), include_untrusted=True)
        self.assertEqual(len(all_entries), 1)
        self.assertEqual(all_entries[0]["verification_status"], "unverified")
        self.assertEqual(all_entries[0]["role"], "unverified")

    def test_export_invalid_output_and_asset_missing_keep_old(self):
        project = self._dark_project()
        target = project / "export" / "poster.png"
        old_bytes = b"OLD-EXPORT-2"
        target.write_bytes(old_bytes)
        registry_path = self.root / "registry2.json"
        for extra, expected_error in (("FAKE_BAD_SIZE", "INVALID_OUTPUT"),
                                      ("FAKE_ASSET_MISSING", "ASSET_MISSING")):
            with self.subTest(mode=extra):
                env = clean_env(ARTBOARD_KILN_CLI=str(self.fake),
                                ARTBOARD_ARTIFACT_REGISTRY=str(registry_path),
                                **{extra: "1"})
                proc = run_script("export.py", [
                    "--source", project / "src" / "index.html", "--output", target,
                    "--format", "PNG", "--width", "320", "--height", "240", "--scale", "1",
                ], env=env)
                self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                result = last_json(proc.stdout)
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"], expected_error)
                self.assertEqual(target.read_bytes(), old_bytes)
                self.assertFalse(list((project / "export").glob("poster.unverified-*.png")))
        import _artifact_registry as registry
        self.assertEqual(registry.list_artifacts(registry_path=str(registry_path)), [])

    def test_real_016_isolated_png_and_pdf_export(self):
        self.assertTrue(KILN_016.is_file(), f"missing {KILN_016}")
        project = self._dark_project()
        env = clean_env(ARTBOARD_KILN_CLI=str(KILN_016))
        png_target = project / "export" / "real.png"
        proc = run_script("export.py", [
            "--source", project / "src" / "index.html", "--output", png_target,
            "--format", "PNG", "--width", "320", "--height", "240", "--scale", "1",
        ], env=env, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stdout[-1500:] + proc.stderr[-500:])
        result = last_json(proc.stdout)
        self.assertTrue(result["ok"] and result["pass"], result)
        self.assertEqual(result["verification_status"], "quality_pass")
        from _runtime import parse_semver
        self.assertGreaterEqual(parse_semver(result["engine_version"]), parse_semver("0.16.0"))
        self.assertTrue(result["report_consistent"])
        self.assertEqual(result["blocking"], [])
        for key in ("degraded", "warnings", "warnings_by_kind", "engine", "encoder", "pix_fmt"):
            self.assertIn(key, result)
        from PIL import Image
        with Image.open(png_target) as image:
            self.assertEqual((image.format, image.size), ("PNG", (320, 240)))
            self.assertTrue(any(lo != hi for lo, hi in image.convert("RGB").getextrema()))

        pdf_target = project / "export" / "real.pdf"
        proc = run_script("export.py", [
            "--source", project / "src" / "index.html", "--output", pdf_target,
            "--format", "PDF", "--width", "320", "--height", "240",
        ], env=env, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stdout[-1500:] + proc.stderr[-500:])
        pdf_result = last_json(proc.stdout)
        self.assertTrue(pdf_result["ok"] and pdf_result["pass"], pdf_result)
        self.assertEqual(pdf_result["pages"], 1)
        self.assertEqual(pdf_result["verification_status"], "quality_pass")
        import pypdfium2 as pdfium
        with pdfium.PdfDocument(str(pdf_target)) as document:
            self.assertEqual(len(document), 1)
            width, height = document[0].get_size()
            self.assertGreater(width, 0)
            self.assertGreater(height, 0)
            text = document[0].get_textpage().get_text_bounded()
            self.assertIn("测试正文", text)
        # 旧工程（无 project_id）且未显式指定登记路径：不得自动写入登记文件
        self.assertFalse((project / "artifacts.json").exists())


class TestDel1GzhCoverRejectOld(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.fake = write_fake_engine(self.root / "fakebin", "fake-kiln")

    def _new_project(self) -> Path:
        studio = self.root / "studio"
        studio.mkdir(exist_ok=True)
        env = clean_env(ARTBOARD_STUDIO=str(studio))
        proc = run_script("gzh_cover.py", [
            "new", "demo", "--title", "测试封面", "--sub-title", "次条",
            "--layout", "center-band", "--fx", "none",
        ], env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        project = studio / "demo"
        meta = json.loads((project / "project.json").read_text(encoding="utf-8"))
        self.assertRegex(meta.get("project_id", ""), r"^proj_[0-9a-f]{12}$")
        return project

    def test_gzh_cover_failure_rejects_old_cover_and_isolation(self):
        project = self._new_project()
        export_dir = project / "export"
        export_dir.mkdir(exist_ok=True)
        old_cover = export_dir / "cover-main-demo.png"
        old_merged = export_dir / "cover-merged-demo.png"
        old_cover.write_bytes(b"OLD-COVER-MUST-SURVIVE")
        old_merged.write_bytes(b"OLD-MERGED-MUST-SURVIVE")
        registry_path = self.root / "gzh_registry.json"
        env = clean_env(ARTBOARD_KILN_CLI=str(self.fake),
                        FAKE_IMAGE_STYLE="pattern25",
                        ARTBOARD_ARTIFACT_REGISTRY=str(registry_path))
        proc = run_script("gzh_cover.py", ["export", str(project), "--only", "main"], env=env)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        payload = last_json(proc.stdout)
        self.assertFalse(payload["ok"], payload)
        self.assertEqual(old_cover.read_bytes(), b"OLD-COVER-MUST-SURVIVE")
        self.assertEqual(old_merged.read_bytes(), b"OLD-MERGED-MUST-SURVIVE")
        unverified = sorted(export_dir.glob("cover-main-demo.unverified-*.png"))
        self.assertEqual(len(unverified), 1, sorted(p.name for p in export_dir.iterdir()))
        # 未核验输出仅出现在隔离路径；可信清单为空
        import _artifact_registry as registry
        self.assertEqual(registry.list_artifacts(registry_path=str(registry_path)), [])
        all_entries = registry.list_artifacts(registry_path=str(registry_path), include_untrusted=True)
        self.assertEqual(len(all_entries), 1)
        self.assertEqual(all_entries[0]["verification_status"], "unverified")
        self.assertIn(".unverified-", all_entries[0]["name"])
        self.assertNotEqual(all_entries[0]["name"], "cover-main-demo.png")


class TestDel1QuickRenderGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.project = self.root / "proj"
        (self.project / "src").mkdir(parents=True, exist_ok=True)

    def _render(self, html: str, *, output_name="out.png", extra=(), env_extra=None):
        html_path = self.project / "src" / "index.html"
        html_path.write_text(html, encoding="utf-8")
        output = self.project / "export" / output_name
        output.parent.mkdir(parents=True, exist_ok=True)
        env = clean_env(**(env_extra or {}))
        proc = run_script("quick_render.py", [
            "--source", html_path, "--output", output,
            "--width", "320", "--height", "240", "--scale", "1", *extra,
        ], env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return output, last_json(proc.stdout)

    def test_broken_image_not_quality_pass(self):
        registry_path = self.root / "quick_registry.json"
        html = ('<!doctype html><html><head><meta charset="utf-8"><style>'
                'html,body{margin:0;background:#faf7ef}</style></head>'
                '<body style="width:320px;height:240px">'
                '<img src="missing.png" style="width:200px;height:200px"></body></html>')
        output, result = self._render(html, env_extra={"ARTBOARD_ARTIFACT_REGISTRY": str(registry_path)})
        self.assertTrue(output.is_file())
        self.assertTrue(result["ok"])
        self.assertTrue(result["rendered"])
        self.assertFalse(result["quality_pass"])
        self.assertFalse(result["pass"])
        self.assertEqual(result["verification_status"], "rendered")
        self.assertFalse(result["approved"])
        self.assertIn("BROKEN_IMAGE", result["delivery_gate"]["blocking"])
        self.assertIn("missing.png", result["broken_images"])
        import _artifact_registry as registry
        self.assertEqual(registry.list_artifacts(registry_path=str(registry_path)), [])
        items = registry.list_artifacts(registry_path=str(registry_path), include_untrusted=True)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["verification_status"], "rendered")
        self.assertEqual(items[0]["role"], "preview")

    def test_overflow_not_quality_pass_and_bleed_exemption(self):
        html_overflow = ('<!doctype html><html><head><meta charset="utf-8"><style>'
                         'html,body{margin:0;background:#faf7ef}</style></head>'
                         '<body style="width:320px;height:240px">'
                         '<div style="display:inline-block;font:60px sans-serif;white-space:nowrap">'
                         '超长文本溢出测试内容超长文本溢出测试内容</div></body></html>')
        _, result = self._render(html_overflow)
        self.assertTrue(result["rendered"])
        self.assertFalse(result["quality_pass"])
        self.assertEqual(result["verification_status"], "rendered")
        self.assertIn("OVERFLOW", result["delivery_gate"]["blocking"])
        self.assertGreater(result["overflow_count"], 0)
        # 显式标注有意出血豁免：同一溢出结构带 data-allow-overflow 应可 quality_pass
        html_exempt = html_overflow.replace('<div style=', '<div data-allow-overflow data-bleed-note="decor" style=')
        _, exempt = self._render(html_exempt, output_name="exempt.png")
        self.assertTrue(exempt["quality_pass"], exempt["delivery_gate"])
        self.assertEqual(exempt["verification_status"], "quality_pass")
        self.assertTrue(exempt["exemptions"])
        # 人工确认：--approve 仅在 quality_pass 时晋升 approved
        _, approved = self._render(html_exempt, output_name="approved.png", extra=("--approve",))
        self.assertTrue(approved["quality_pass"])
        self.assertTrue(approved["approved"])
        self.assertEqual(approved["verification_status"], "approved")
        # 硬伤不可被 --approve 豁免
        _, broken_approved = self._render(html_overflow, output_name="broken-approved.png",
                                          extra=("--approve",))
        self.assertFalse(broken_approved["quality_pass"])
        self.assertFalse(broken_approved["approved"])
        self.assertEqual(broken_approved["verification_status"], "rendered")


class TestDel1WorkspaceBaselineIntact(unittest.TestCase):
    def test_official_config_and_kiln_binary_untouched(self):
        config = ROOT / "config.json"
        self.assertTrue(config.is_file())
        self.assertEqual(sha256_file(config),
                         "6a4f47f943b649261000ac18dafa75a8f9070a39a5830d8740480731c8a6eb4f")
        self.assertTrue(KILN_015.is_file())
        self.assertEqual(sha256_file(KILN_015), KILN_015_SHA)
        data = json.loads(config.read_text(encoding="utf-8-sig"))
        self.assertEqual(data.get("kiln_cli_exe"), str(KILN_015))


if __name__ == "__main__":
    unittest.main()
