#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V2.3.1 STUDIO-SETTINGS-FONTS-R6 实跑验收。

严格使用临时配置与临时私有字体目录（ARTBOARD_CONFIG_PATH / ARTBOARD_USER_FONTS_DIR），
绝不触碰正式 D:\\Github\\artboard\\config.json 与仓库 fonts/user-custom/。
覆盖：快捷设置器退役、设置 schema/密钥不回显、Kiln/FFmpeg 路径重定向与实时校验、
自动检测/粘贴预览/清除密钥、真实 TTF 上传解析/去重/损坏拒收/@font-face 伺服/停用/删除/
内置字体 403、路径穿越拒绝，以及前端构建与静态契约。
"""
from __future__ import annotations

import base64
import glob
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
STUDIO_SERVER = ROOT / "tools" / "studio" / "studio_server.py"
FRONT = ROOT / "tools" / "studio" / "frontend" / "src"
DIST = ROOT / "tools" / "studio" / "dist" / "index.html"
FORMAL_CONFIG = ROOT / "config.json"
FORMAL_USER_FONTS = ROOT / "fonts" / "user-custom"
OLD_KILN = Path(r"D:\artboard-tools\Kiln-noGUI-CLI.exe")
NEW_KILN = Path(r"D:\Github\Kiln\target\release\kiln-cli.exe")
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def find_ffmpeg() -> Path:
    found = shutil.which("ffmpeg")
    if found:
        return Path(found).resolve()
    for pattern in (r"D:\Github\SDKLib\ffmpeg\*\bin\ffmpeg.exe", r"D:\Github\S*Lib\ffmpeg\*\bin\ffmpeg.exe"):
        hits = sorted(glob.glob(pattern), reverse=True)
        if hits:
            return Path(hits[0]).resolve()
    raise AssertionError("本机未找到 FFmpeg，无法执行重定向测试")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


class Http:
    def __init__(self, base: str) -> None:
        self.base = base

    def json(self, path: str, method: str = "GET", body: dict | None = None, *, headers: dict | None = None,
             timeout: float = 30.0) -> tuple[int, dict]:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        hdrs = {"Content-Type": "application/json"} if body is not None else {}
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(self.base + path, data=data, headers=hdrs, method=method)
        try:
            with OPENER.open(req, timeout=timeout) as resp:
                raw = resp.read()
                return resp.status, json.loads(raw.decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            try:
                raw = exc.read().decode("utf-8", errors="replace")
                try:
                    return exc.code, json.loads(raw)
                except Exception:
                    return exc.code, {"raw": raw}
            finally:
                exc.close()

    def raw(self, path: str, method: str = "GET", data: bytes | None = None, *,
            content_type: str | None = None, timeout: float = 30.0) -> tuple[int, dict, bytes]:
        headers = {"Content-Type": content_type} if content_type else {}
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with OPENER.open(req, timeout=timeout) as resp:
                return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read()
            finally:
                exc.close()

    def multipart_font(self, filename: str, data: bytes, fields: dict[str, str] | None = None) -> tuple[int, dict]:
        boundary = "----ArtboardR6Boundary9f3a"
        chunks: list[bytes] = []
        for key, value in (fields or {}).items():
            chunks.append(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode("utf-8"))
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n".encode("utf-8") + data + b"\r\n")
        chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
        status, _, raw = self.raw("/api/fonts/upload", "POST", b"".join(chunks),
                                  content_type=f"multipart/form-data; boundary={boundary}", timeout=60)
        try:
            return status, json.loads(raw.decode("utf-8", errors="replace"))
        except Exception:
            return status, {"raw": raw.decode("utf-8", errors="replace")}


class IsolatedStudio:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.config = base / "config.json"
        self.user_fonts = base / "user-custom"
        self.workspace = base / "workspace"
        self.archive = base / "archive"
        self.projects = self.workspace / "proj_settings_r6"
        self.index = base / "state" / "index.json"
        self.thumbs = base / "state" / "thumbs"
        self.proc: subprocess.Popen | None = None
        self.port = 0
        self.http = Http("")
        self.ffmpeg = find_ffmpeg()

    def prepare(self) -> None:
        self.archive.mkdir(parents=True, exist_ok=True)
        (self.projects / "src").mkdir(parents=True, exist_ok=True)
        (self.projects / "export").mkdir(exist_ok=True)
        (self.projects / "project.json").write_text(json.dumps({
            "title": "Studio Settings R6 Fixture", "width": 1080, "height": 1440,
            "project_id": "proj_0123456789ab",
        }, ensure_ascii=False), encoding="utf-8")
        (self.projects / "src" / "index.html").write_text(
            "<!doctype html><html><body><h1>R6 Settings Fixture</h1></body></html>", encoding="utf-8")
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_bytes(b"\xef\xbb\xbf" + json.dumps({
            "kiln_cli_exe": str(OLD_KILN),
            "studio_dir": str(self.workspace),
            "pexels_key": "R6-SECRET-SENTINEL-7c1d",
            "proxy": "R6-PROXY-SECRET-4b2e:7890",
            "bridge_port": 0,
        }, ensure_ascii=False, indent=2).encode("utf-8"))

    def start(self) -> None:
        self.prepare()
        self.port = free_port()
        self.http = Http(f"http://127.0.0.1:{self.port}")
        env = dict(os.environ)
        for key in list(env):
            if key.startswith("ARTBOARD_") and key not in ("ARTBOARD_TOOLS",):
                env.pop(key, None)
        env.update({
            "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1",
            "ARTBOARD_CONFIG_PATH": str(self.config),
            "ARTBOARD_USER_FONTS_DIR": str(self.user_fonts),
            "ARTBOARD_VISION_MODE": "local",
            "ARTBOARD_DISABLE_BROWSE": "1",
        })
        self.proc = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-B", str(STUDIO_SERVER),
             "--root", str(self.projects), "--workspace", str(self.workspace), "--archive", "",
             "--port", str(self.port), "--review-port", "0", "--no-review-station",
             "--index-path", str(self.index), "--thumb-cache", str(self.thumbs), "--no-open"],
            cwd=str(self.projects), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW,
        )
        deadline = time.time() + 25.0
        last = ""
        while time.time() < deadline:
            if self.proc.poll() is not None:
                err = (self.proc.stderr.read() or b"").decode("utf-8", errors="replace")[-1500:]
                raise AssertionError(f"studio_server 提前退出 rc={self.proc.returncode}: {err}")
            try:
                status, health = self.http.json("/api/health", timeout=1.5)
                if status == 200 and health.get("ok"):
                    return
            except Exception as exc:  # noqa: BLE001
                last = f"{type(exc).__name__}: {exc}"
            time.sleep(0.12)
        raise AssertionError(f"studio_server 未就绪: {last}")

    def stop(self) -> None:
        proc, self.proc = self.proc, None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            pass
        try:
            if proc.stderr:
                proc.stderr.close()
        except Exception:  # noqa: BLE001
            pass


class StudioSettingsFontsR6(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name).resolve()
        cls.formal_before = {
            "exists": FORMAL_CONFIG.exists(),
            "sha256": sha256_file(FORMAL_CONFIG) if FORMAL_CONFIG.is_file() else "",
            "mtime_ns": FORMAL_CONFIG.stat().st_mtime_ns if FORMAL_CONFIG.is_file() else 0,
        }
        cls.default_user_dir_exists = FORMAL_USER_FONTS.exists()
        cls.default_user_dir_entries = sorted(p.relative_to(FORMAL_USER_FONTS).as_posix()
                                              for p in FORMAL_USER_FONTS.rglob("*") if p.is_file()) if FORMAL_USER_FONTS.is_dir() else []
        cls.studio = IsolatedStudio(cls.base)
        cls.studio.start()
        cls.http = cls.studio.http

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls.studio.stop()
        finally:
            cls.tmp.cleanup()

    def test_01_decommission_and_static_contracts(self) -> None:
        self.assertFalse((ROOT / "tools" / "config-editor").exists())
        self.assertFalse((ROOT / "scripts" / "config_gui.py").exists())
        self.assertEqual(glob.glob(str(ROOT / ".build" / "artboard-config-editor*")), [])
        selfcheck = (ROOT / "scripts" / "selfcheck.py").read_text(encoding="utf-8")
        for banned in ("config_gui", "config-editor", "artboard-config-editor"):
            self.assertNotIn(banned, selfcheck)
        self.assertIn("BUILD_PAIRS = ()", selfcheck)
        gen_index = (ROOT / "scripts" / "gen_script_index.py").read_text(encoding="utf-8")
        self.assertNotIn('"config_gui.py"', gen_index)
        registry = json.loads((ROOT / "scripts" / "registry.json").read_text(encoding="utf-8"))
        self.assertNotIn("config_gui.py", [e["name"] for e in registry["scripts"]])
        self.assertNotIn("config_gui.py", (ROOT / "docs" / "scripts.md").read_text(encoding="utf-8"))
        cfg_test = (ROOT / "tests" / "test_config22.py").read_text(encoding="utf-8")
        self.assertNotIn("from config_gui import App", cfg_test)
        self.assertIn("SettingsView", cfg_test)
        self.assertIn("Artboard Studio", cfg_test)
        setup = (ROOT / "docs" / "setup.md").read_text(encoding="utf-8")
        for token in ("Artboard Studio", "设置", "环境与路径", "字体管理", "密钥与集成", "诊断与粘贴", "0.16.0"):
            self.assertIn(token, setup)
        self.assertNotIn("config_gui.py", setup)
        self.assertNotIn("artboard-config-editor.exe", setup)
        for rel, token in (("README.md", "Artboard Studio"), ("README.en.md", "Settings"),
                           ("README.en.md", "Font Manager")):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(token, text)
            self.assertNotIn("config-editor", text)
            self.assertNotIn("config_gui.py", text)
        mat = (FRONT / "components" / "MaterialLabView.tsx").read_text(encoding="utf-8")
        for token in ("quicksand_block", "parallax_holo_card", "流麻砖", "3D 视差闪卡",
                      "ACG_QUICK_ACTIONS", "摇一摇流沙 / 翻面", "material-acg-action",
                      "studio:setCarrier", "studio:carrierAction"):
            self.assertIn(token, mat)
        for carrier in ("laser_ticket", "badge", "clear_card", "acrylic_standee", "quicksand_block",
                        "parallax_holo_card", "poster_print", "folding_box", "gift_box", "pouch", "bottle_label"):
            self.assertIn(carrier, mat)
        embed_css = (FRONT / "styles" / "embed.css").read_text(encoding="utf-8")
        self.assertNotIn("top: 50%", embed_css)
        self.assertIn("left: 10px; top: 8px", embed_css)
        settings_src = (FRONT / "components" / "SettingsView.tsx").read_text(encoding="utf-8")
        for token in ("settings-subnav", "环境与路径", "字体管理", "密钥与集成", "诊断与粘贴",
                      "FontsSection", "font-dropzone", "font-specimen-input", "settings-paste-card",
                      "Artboard 设置", "重新检测", "粘贴配置", "保存设置"):
            self.assertIn(token, settings_src)
        self.assertNotIn("page-title", settings_src)
        self.assertNotIn("page-head", settings_src)
        for css_path in [FRONT / "styles.css", *sorted((FRONT / "styles").glob("*.css"))]:
            css_text = css_path.read_text(encoding="utf-8")
            for m in __import__("re").finditer(r"font(?:-size)?:\s*([^;{}]*?)(\d+(?:\.\d+)?)px", css_text):
                self.assertGreaterEqual(float(m.group(2)), 12.0, f"{css_path.name}: {m.group(0)}")
        dist = DIST.read_text(encoding="utf-8")
        self.assertGreater(len(dist.encode("utf-8")), 300_000)
        for marker in ("settings-paths-section", "font-dropzone", "font-specimen-input",
                       "quicksand_block", "parallax_holo_card", "review-float-actions"):
            self.assertIn(marker, dist)
        self.assertNotRegex(dist, r'(?:src|href)="\./?assets/')

    def test_02_settings_schema_and_secret_redaction(self) -> None:
        status, data = self.http.json("/api/settings")
        self.assertEqual(status, 200, data)
        self.assertTrue(data["ok"])
        expected = 18
        self.assertEqual(len(data["schema"]), expected)
        self.assertEqual(set(data.keys()) >= {"ok", "config_path", "values", "schema", "runtime", "baseline"}, True)
        self.assertEqual(data["baseline"], "0.16.0")
        keys = [f["key"] for f in data["schema"]]
        for key in ("studio_dir", "kiln_cli_exe", "ffmpeg", "chromium", "arachne_cli", "vision_mode",
                    "vqa_path", "ocr_path", "proxy_enabled", "proxy", "mcp_enabled", "bridge_port",
                    "bridge_token_ttl", "pexels_key", "pixabay_key", "huaban_cookie",
                    "iconfont_cookie", "pinterest_cookie"):
            self.assertIn(key, keys)
            self.assertIn(key, data["runtime"])
        payload_text = json.dumps(data, ensure_ascii=False)
        self.assertNotIn("R6-SECRET-SENTINEL-7c1d", payload_text)
        self.assertNotIn("R6-PROXY-SECRET-4b2e", payload_text)
        pexels = next(f for f in data["schema"] if f["key"] == "pexels_key")
        self.assertEqual(pexels["value"], "")
        self.assertTrue(pexels["has_value"])
        proxy = next(f for f in data["schema"] if f["key"] == "proxy")
        self.assertTrue(proxy["has_value"])
        self.assertEqual(proxy["value"], "")
        self.assertEqual(data["values"]["pexels_key"], "")
        self.assertEqual(data["values"]["proxy"], "")
        # 初始配置里 Kiln 指向 0.15.0，应如实判定为低于基线。
        kiln = data["runtime"]["kiln_cli_exe"]
        self.assertEqual(kiln["source"], "config")
        self.assertEqual(kiln["version"], "0.15.0")
        self.assertFalse(kiln["meets_baseline"])
        self.assertTrue(kiln["below_baseline"])
        ff = data["runtime"]["ffmpeg"]
        self.assertTrue(ff["available"])
        self.assertTrue(ff["version"])
        self.assertTrue(ff["ffprobe_ok"])
        # 非路径字段来源：config / env / auto / missing 均真实可见。
        self.assertEqual(data["runtime"]["pexels_key"]["source"], "config")
        self.assertEqual(data["runtime"]["vision_mode"]["source"], "env")
        self.assertEqual(data["runtime"]["arachne_cli"]["source"], "missing")

    def test_03_path_validation_and_redirection(self) -> None:
        s, old = self.http.json("/api/settings/validate-path", "POST",
                                {"key": "kiln_cli_exe", "path": str(OLD_KILN)})
        self.assertEqual(s, 200, old)
        self.assertTrue(old["valid"])
        self.assertEqual(old["version"], "0.15.0")
        self.assertFalse(old["meets_baseline"])
        s, new = self.http.json("/api/settings/validate-path", "POST",
                                {"key": "kiln_cli_exe", "path": str(NEW_KILN)})
        self.assertEqual(s, 200, new)
        self.assertTrue(new["valid"])
        self.assertGreaterEqual(tuple(int(x) for x in new["version"].split(".")[:3]), (0, 16, 0))
        self.assertTrue(new["meets_baseline"])
        self.assertFalse(new["is_prerelease"])
        s, ff = self.http.json("/api/settings/validate-path", "POST",
                               {"key": "ffmpeg", "path": str(self.studio.ffmpeg)})
        self.assertEqual(s, 200, ff)
        self.assertTrue(ff["valid"])
        self.assertTrue(ff["version_ok"])
        self.assertTrue(ff["ffprobe_ok"])
        self.assertTrue(ff["ffprobe_exists"])
        self.assertEqual(Path(ff["ffprobe_path"]).parent, self.studio.ffmpeg.parent)
        s, missing = self.http.json("/api/settings/validate-path", "POST",
                                    {"key": "kiln_cli_exe", "path": str(self.base / "no-such-kiln.exe")})
        self.assertEqual(s, 200)
        self.assertFalse(missing["valid"])
        self.assertFalse(missing["exists"])
        s, wrong = self.http.json("/api/settings/validate-path", "POST",
                                  {"key": "kiln_cli_exe", "path": str(self.base)})
        self.assertEqual(s, 200)
        self.assertFalse(wrong["valid"])
        self.assertEqual(wrong["error"], "NOT_A_FILE")
        s, rel = self.http.json("/api/settings/validate-path", "POST", {"key": "ffmpeg", "path": "ffmpeg.exe"})
        self.assertEqual(s, 400)
        self.assertFalse(rel["valid"])

        before = self.studio.config.read_bytes()
        s, saved = self.http.json("/api/settings", "POST", {"values": {
            "kiln_cli_exe": str(NEW_KILN), "ffmpeg": str(self.studio.ffmpeg),
        }})
        self.assertEqual(s, 200, saved)
        self.assertTrue(saved["ok"])
        self.assertTrue(saved["saved"] >= 2)
        self.assertGreaterEqual(tuple(int(x) for x in saved["runtime"]["kiln_cli_exe"]["version"].split(".")[:3]), (0, 16, 0))
        self.assertTrue(saved["runtime"]["kiln_cli_exe"]["meets_baseline"])
        self.assertEqual(saved["runtime"]["kiln_cli_exe"]["source"], "config")
        self.assertEqual(saved["runtime"]["ffmpeg"]["source"], "config")
        self.assertTrue(saved["runtime"]["ffmpeg"]["ffprobe_ok"])
        raw_after = self.studio.config.read_bytes()
        self.assertTrue(raw_after.startswith(b"\xef\xbb\xbf"))
        cfg = json.loads(raw_after.decode("utf-8-sig"))
        self.assertEqual(cfg["kiln_cli_exe"], str(NEW_KILN))
        self.assertEqual(cfg["ffmpeg"], str(self.studio.ffmpeg))
        self.assertNotEqual(before, raw_after)
        s, health = self.http.json("/api/health")
        self.assertEqual(s, 200)
        self.assertEqual(Path(health["handshake"]["capabilities"]["kiln"]["path"]).resolve(), NEW_KILN.resolve())
        self.assertEqual(Path(health["handshake"]["capabilities"]["ffmpeg"]["path"]).resolve(), self.studio.ffmpeg.resolve())

    def test_04_detect_browse_and_sources(self) -> None:
        s, detect = self.http.json("/api/settings/detect", "POST", {})
        self.assertEqual(s, 200, detect)
        self.assertTrue(detect["ok"])
        for key in ("kiln_cli_exe", "ffmpeg", "chromium", "studio_dir", "arachne_cli"):
            self.assertIn(key, detect["detected"])
            self.assertIn(key, detect["recommended"])
        rec_kiln = Path(detect["recommended"]["kiln_cli_exe"])
        self.assertTrue(rec_kiln.is_file())
        self.assertGreaterEqual(tuple(int(x) for x in detect["versions"]["kiln_cli_exe"].split(".")[:3]), (0, 16, 0))
        self.assertTrue(detect["detected"]["kiln_cli_exe"]["meets_baseline"])
        self.assertEqual(Path(detect["recommended"]["ffmpeg"]).resolve(), self.studio.ffmpeg.resolve())
        self.assertTrue(detect["versions"]["ffmpeg"])
        s, quick = self.http.json("/api/settings/browse", "POST", {"kind": "file"}, timeout=5)
        self.assertEqual(s, 400)
        self.assertEqual(quick["error"], "BROWSE_REQUIRES_INTERACTIVE")
        s, disabled = self.http.json("/api/settings/browse", "POST",
                                     {"kind": "file", "interactive": True}, timeout=5)
        self.assertEqual(s, 503)
        self.assertEqual(disabled["error"], "BROWSE_DISABLED")

    def test_05_paste_preview_apply_and_clear_keys(self) -> None:
        raw_before = self.studio.config.read_bytes()
        text = "pexels_key=R6-PASTED-SECRET-9988\nbridge_port=3456\nproxy_enabled=true"
        s, preview = self.http.json("/api/settings/paste", "POST", {"text": text})
        self.assertEqual(s, 200, preview)
        self.assertTrue(preview["ok"])
        self.assertFalse(preview["applied"])
        self.assertEqual(preview["count"], 3)
        self.assertNotIn("R6-PASTED-SECRET-9988", json.dumps(preview, ensure_ascii=False))
        self.assertIn("pexels_key", preview["secret_keys"])
        rows = {item["key"]: item for item in preview["preview"]}
        self.assertTrue(rows["pexels_key"]["is_secret"])
        self.assertTrue(rows["pexels_key"]["will_change"])
        self.assertEqual(rows["bridge_port"]["next"], 3456)
        self.assertEqual(self.studio.config.read_bytes(), raw_before, "预览不得写配置")
        s, bad = self.http.json("/api/settings/paste", "POST", {"text": "not-a-key=1"})
        self.assertEqual(s, 400)
        self.assertEqual(bad["error"], "INVALID_CONFIG_TEXT")
        s, applied = self.http.json("/api/settings/paste", "POST", {"text": text, "apply": True})
        self.assertEqual(s, 200, applied)
        self.assertTrue(applied["ok"])
        self.assertTrue(applied["applied"])
        self.assertNotIn("R6-PASTED-SECRET-9988", json.dumps(applied, ensure_ascii=False))
        cfg = json.loads(self.studio.config.read_bytes().decode("utf-8-sig"))
        self.assertEqual(cfg["pexels_key"], "R6-PASTED-SECRET-9988")
        self.assertEqual(cfg["bridge_port"], 3456)
        self.assertIs(cfg["proxy_enabled"], True)
        self.assertTrue(self.studio.config.read_bytes().startswith(b"\xef\xbb\xbf"))
        # 非密钥字段不允许通过 clear_keys 清除。
        s, bad_clear = self.http.json("/api/settings", "POST", {"clear_keys": ["bridge_port"]})
        self.assertEqual(s, 400)
        self.assertEqual(bad_clear["error"], "ONLY_SECRETS_CAN_BE_CLEARED")
        s, cleared = self.http.json("/api/settings", "POST", {
            "values": {"mcp_enabled": True}, "clear_keys": ["pexels_key", "proxy"],
        })
        self.assertEqual(s, 200, cleared)
        self.assertTrue(cleared["ok"])
        self.assertNotIn("R6-SECRET-SENTINEL-7c1d", json.dumps(cleared, ensure_ascii=False))
        self.assertNotIn("R6-PASTED-SECRET-9988", json.dumps(cleared, ensure_ascii=False))
        by_key = {f["key"]: f for f in cleared["schema"]}
        self.assertFalse(by_key["pexels_key"]["has_value"])
        self.assertFalse(by_key["proxy"]["has_value"])
        self.assertEqual(by_key["pexels_key"]["value"], "")
        cfg = json.loads(self.studio.config.read_bytes().decode("utf-8-sig"))
        self.assertEqual(cfg["pexels_key"], "")
        self.assertEqual(cfg["proxy"], "")
        self.assertIs(cfg["mcp_enabled"], True)
        self.assertTrue(self.studio.config.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_06_font_library_upload_serving_patch_delete(self) -> None:
        s, listed = self.http.json("/api/fonts")
        self.assertEqual(s, 200, listed)
        self.assertTrue(listed["ok"])
        builtin_count = listed["counts"]["builtin"]
        self.assertGreaterEqual(builtin_count, 20)
        self.assertEqual(listed["counts"]["user"], 0)
        required = {"id", "name", "family", "subfamily", "weight", "is_variable", "axes", "cjk_count",
                    "latin_count", "format", "size_bytes", "source", "license_label", "enabled",
                    "preview_url", "css_family", "notes"}
        for item in listed["fonts"]:
            self.assertTrue(required <= set(item.keys()), f"font item missing fields: {item.get('id')}")
            self.assertEqual(item["source"], "builtin")
            self.assertTrue(item["preview_url"].startswith("/api/fonts/file/"))
        self.assertTrue(any("ZCOOL" in f["family"] for f in listed["fonts"]))

        font_path = ROOT / "fonts" / "zcool-kuaile" / "ZCOOLKuaiLe-Regular.ttf"
        font_bytes = font_path.read_bytes()
        s, up = self.http.multipart_font("MyPaidDisplay.ttf", font_bytes, {
            "alias": "樱桃茶会·自购展示体", "notes": "个人商业授权，仅本机使用",
        })
        self.assertEqual(s, 200, up)
        self.assertTrue(up["ok"])
        self.assertFalse(up["deduplicated"])
        font = up["font"]
        self.assertEqual(font["source"], "user")
        self.assertEqual(font["license_label"], "用户自购/本地私有")
        self.assertEqual(font["format"], "ttf")
        self.assertEqual(font["weight"], 400)
        self.assertGreater(font["cjk_count"], 1000)
        self.assertGreater(font["latin_count"], 0)
        self.assertFalse(font["is_variable"])
        self.assertTrue(font["enabled"])
        self.assertEqual(font["name"], "樱桃茶会·自购展示体")
        self.assertEqual(font["css_family"], "樱桃茶会·自购展示体")
        self.assertTrue(font["copied"])
        fid = font["id"]
        manifest_path = self.studio.user_fonts / "user_fonts.json"
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual([e["id"] for e in manifest["fonts"]], [fid])
        stored = self.studio.user_fonts / manifest["fonts"][0]["stored_file"]
        self.assertTrue(stored.is_file())
        self.assertEqual(sha256_file(stored), sha256_bytes(font_bytes))
        self.assertEqual(font["sha256"], sha256_bytes(font_bytes))

        # JSON base64 重复上传应按 SHA-256 去重。
        s, dup = self.http.json("/api/fonts/upload", "POST", {
            "filename": "duplicate-copy.ttf", "content_base64": base64.b64encode(font_bytes).decode("ascii"),
        })
        self.assertEqual(s, 200, dup)
        self.assertTrue(dup["ok"])
        self.assertTrue(dup["deduplicated"])
        self.assertEqual(dup["font"]["id"], fid)

        # 实时 @font-face 伺服：字节一致、准确 MIME 与缓存头。
        s, headers, body = self.http.raw(font["preview_url"])
        self.assertEqual(s, 200)
        self.assertEqual(body, font_bytes)
        self.assertEqual(headers.get("content-type"), "font/ttf")
        self.assertIn("max-age", headers.get("cache-control", ""))
        self.assertEqual(headers.get("cache-control"), "public, max-age=3600")

        # 损坏 / 伪造 / 空字体全部 400 拒收。
        s, corrupt = self.http.multipart_font("broken-paid.ttf", b"this is definitely not a ttf font")
        self.assertEqual(s, 400)
        self.assertEqual(corrupt["error"], "INVALID_FONT_FILE")
        s, wrong_ext = self.http.multipart_font("payload.exe", b"MZ" + b"0" * 200)
        self.assertEqual(s, 400)
        self.assertEqual(wrong_ext["error"], "UNSUPPORTED_FONT_FORMAT")
        s, empty = self.http.multipart_font("empty.ttf", b"")
        self.assertEqual(s, 400)
        self.assertEqual(empty["error"], "INVALID_FONT_FILE")
        s, bad_b64 = self.http.json("/api/fonts/upload", "POST", {"filename": "bad.ttf", "content_base64": "!!!@@@"})
        self.assertEqual(s, 400)

        # PATCH：别名 / 启用停用 / 授权备注。
        s, patched = self.http.json(f"/api/fonts/{fid}", "PATCH", {
            "alias": "茶会手写体", "enabled": False, "notes": "授权范围：个人商用；禁止转售字体文件",
        })
        self.assertEqual(s, 200, patched)
        self.assertTrue(patched["ok"])
        self.assertEqual(patched["font"]["name"], "茶会手写体")
        self.assertEqual(patched["font"]["css_family"], "茶会手写体")
        self.assertFalse(patched["font"]["enabled"])
        self.assertIn("禁止转售", patched["font"]["notes"])
        s, listed = self.http.json("/api/fonts")
        mine = next(f for f in listed["fonts"] if f["id"] == fid)
        self.assertFalse(mine["enabled"])
        self.assertEqual(listed["counts"]["user"], 1)
        self.assertEqual(listed["counts"]["builtin"], builtin_count)

        # 内置字体只读/禁删，路径穿越拒绝。
        builtin_id = next(f for f in listed["fonts"] if f["source"] == "builtin")["id"]
        s, p403 = self.http.json(f"/api/fonts/{builtin_id}", "PATCH", {"alias": "hack"})
        self.assertEqual(s, 403)
        s, d403 = self.http.json(f"/api/fonts/{builtin_id}", "DELETE", {})
        self.assertEqual(s, 403)
        self.assertEqual(d403["error"], "BUILTIN_FONT_DELETE_FORBIDDEN")
        s, trav = self.http.json("/api/fonts/file/..%2F..%2Fconfig.json")
        self.assertEqual(s, 403)
        self.assertNotIn(b"R6-", self.http.raw("/api/fonts/file/..%2F..%2Fconfig.json")[2])

        # DELETE：移除私有副本与清单项。
        s, deleted = self.http.json(f"/api/fonts/{fid}", "DELETE", {})
        self.assertEqual(s, 200, deleted)
        self.assertTrue(deleted["ok"])
        self.assertTrue(deleted["deleted_file"])
        self.assertFalse(stored.exists())
        self.assertEqual(json.loads(manifest_path.read_text(encoding="utf-8"))["fonts"], [])
        s, _ = self.http.json(font["preview_url"])
        self.assertEqual(s, 404)
        s, listed = self.http.json("/api/fonts")
        self.assertEqual(listed["counts"]["user"], 0)
        self.assertEqual(listed["counts"]["builtin"], builtin_count)

    def test_07_font_import_path_reference_and_copy(self) -> None:
        ext_dir = self.base / "external-fonts"
        ext_dir.mkdir(exist_ok=True)
        ref_bytes = (ROOT / "fonts" / "zcool-qingke-huangyou" / "ZCOOLQingKeHuangYou-Regular.ttf").read_bytes()
        ref_file = ext_dir / "ref-paid.ttf"
        ref_file.write_bytes(ref_bytes)
        s, imported = self.http.json("/api/fonts/import-path", "POST", {
            "path": str(ref_file), "copy": False, "alias": "仅引用·外置付费字体",
        })
        self.assertEqual(s, 200, imported)
        self.assertTrue(imported["ok"])
        self.assertFalse(imported["font"]["copied"])
        self.assertEqual(imported["font"]["license_label"], "用户自购/本地私有")
        ref_id = imported["font"]["id"]
        manifest = json.loads((self.studio.user_fonts / "user_fonts.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["fonts"][0]["reference_path"], str(ref_file.resolve()))
        s, headers, served = self.http.raw(imported["font"]["preview_url"])
        self.assertEqual(s, 200)
        self.assertEqual(served, ref_bytes)
        s, deleted = self.http.json(f"/api/fonts/{ref_id}", "DELETE", {})
        self.assertEqual(s, 200)
        self.assertTrue(ref_file.is_file(), "仅引用模式删除记录时不得删除用户原字体")
        self.assertFalse(deleted["deleted_file"])

        copy_bytes = (ROOT / "fonts" / "smiley-sans" / "SmileySans-Oblique.ttf").read_bytes()
        copy_src = ext_dir / "copy-paid.ttf"
        copy_src.write_bytes(copy_bytes)
        s, copied = self.http.json("/api/fonts/import-path", "POST", {
            "path": str(copy_src), "copy": True, "alias": "复制入库·自购体",
        })
        self.assertEqual(s, 200, copied)
        self.assertTrue(copied["font"]["copied"])
        manifest = json.loads((self.studio.user_fonts / "user_fonts.json").read_text(encoding="utf-8"))
        stored_name = manifest["fonts"][0]["stored_file"]
        stored_path = self.studio.user_fonts / stored_name
        self.assertTrue(stored_path.is_file())
        self.assertEqual(sha256_file(stored_path), sha256_bytes(copy_bytes))
        s, deleted = self.http.json(f"/api/fonts/{copied['font']['id']}", "DELETE", {})
        self.assertEqual(s, 200)
        self.assertTrue(deleted["deleted_file"])
        self.assertFalse(stored_path.exists())
        self.assertTrue(copy_src.is_file(), "复制入库删除时不应删除用户外部源文件")

        bad_file = ext_dir / "corrupt.ttf"
        bad_file.write_bytes(b"corrupt font payload")
        s, bad = self.http.json("/api/fonts/import-path", "POST", {"path": str(bad_file), "copy": True})
        self.assertEqual(s, 400)
        self.assertEqual(bad["error"], "INVALID_FONT_FILE")
        s, rel = self.http.json("/api/fonts/import-path", "POST", {"path": "relative/font.ttf", "copy": True})
        self.assertEqual(s, 400)
        self.assertEqual(rel["error"], "PATH_NOT_ABSOLUTE")
        s, missing = self.http.json("/api/fonts/import-path", "POST",
                                    {"path": str(ext_dir / "missing.ttf"), "copy": True})
        self.assertEqual(s, 400)
        self.assertEqual(missing["error"], "FONT_FILE_NOT_FOUND")
        manifest = json.loads((self.studio.user_fonts / "user_fonts.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["fonts"], [])
        self.assertEqual([p.name for p in self.studio.user_fonts.glob("*.ttf")], [])

    def test_08_formal_config_and_private_dir_untouched(self) -> None:
        self.assertNotEqual(self.studio.config.resolve(), FORMAL_CONFIG.resolve())
        self.assertTrue(FORMAL_CONFIG.exists())
        self.assertEqual(sha256_file(FORMAL_CONFIG), self.formal_before["sha256"])
        self.assertEqual(FORMAL_CONFIG.stat().st_mtime_ns, self.formal_before["mtime_ns"])
        self.assertEqual(FORMAL_USER_FONTS.exists(), self.default_user_dir_exists)
        if FORMAL_USER_FONTS.is_dir():
            entries = sorted(p.relative_to(FORMAL_USER_FONTS).as_posix()
                             for p in FORMAL_USER_FONTS.rglob("*") if p.is_file())
            self.assertEqual(entries, self.default_user_dir_entries)
        self.assertIn("fonts/user-custom/", (ROOT / ".gitignore").read_text(encoding="utf-8"))
