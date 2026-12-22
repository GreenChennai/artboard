#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V2.3.1 OMNISVG-INTEGRATION-R7 实跑验收。

全程使用临时配置（ARTBOARD_CONFIG_PATH）与临时目录，绝不触碰正式 config.json。
覆盖：配置契约 7 字段与校验、默认关闭回退原生、local 模式 mock inference.py 端到端与
<script>/on* 清洗、endpoint 模式本地 mock HTTP 端到端、异常/超时自动安全回退、
studio_server /api/settings vector_ai 分组 + /api/omnisvg/probe + 路径校验 + handshake、
文档/索引/前端构建静态契约、正式 config.json 零变动。
"""
from __future__ import annotations

import hashlib
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
BRIDGE = SCRIPTS / "omnisvg_bridge.py"
STUDIO_SERVER = ROOT / "tools" / "studio" / "studio_server.py"
FRONT = ROOT / "tools" / "studio" / "frontend" / "src"
DIST = ROOT / "tools" / "studio" / "dist" / "index.html"
FORMAL_CONFIG = ROOT / "config.json"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import _config as cfg_mod  # noqa: E402

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 48

MOCK_INFERENCE = r'''# -*- coding: utf-8 -*-
import argparse, json, os, sys, time
from pathlib import Path

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--task", default="text-to-svg")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    p.add_argument("--model-size", default="4B")
    p.add_argument("--weight-path", default="")
    p.add_argument("--num-candidates", type=int, default=1)
    args, unknown = p.parse_known_args()
    record = os.environ.get("R7_MOCK_RECORD", "")
    input_info = {"path": args.input, "exists": os.path.isfile(args.input)}
    if input_info["exists"]:
        raw = Path(args.input).read_bytes()
        input_info["bytes"] = len(raw)
        if args.task == "text-to-svg":
            input_info["text"] = raw.decode("utf-8", errors="replace").strip()
        else:
            input_info["suffix"] = Path(args.input).suffix.lower()
    if record:
        Path(record).write_text(json.dumps({
            "argv": sys.argv[1:], "task": args.task, "model_size": args.model_size,
            "weight_path": args.weight_path, "num_candidates": args.num_candidates,
            "input": input_info, "cwd": os.getcwd(),
        }, ensure_ascii=False), encoding="utf-8")
    behavior = os.environ.get("R7_MOCK_BEHAVIOR", "ok")
    if behavior == "sleep":
        time.sleep(30)
    if behavior == "fail":
        print("mock inference failed", file=sys.stderr)
        sys.exit(3)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    if behavior == "nosvg":
        (out / "notes.txt").write_text("no svg here", encoding="utf-8")
        return
    for i in range(max(1, args.num_candidates)):
        paths = "".join('<path d="M%d %dh2v2z"/>' % (i * 4, j * 4) for j in range(1 + i))
        payload = (
            '<svg width="256" height="256"><script>alert("xss-%d")</script>'
            '<g onclick="evil(%d)" onmouseover="x()">%s'
            '<path d="M0 0h10v10z" onload="bad()"/></g></svg>' % (i, i, paths)
        )
        (out / ("candidate_%d.svg" % i)).write_text(payload, encoding="utf-8")

if __name__ == "__main__":
    main()
'''

MOCK_STATE: dict = {"requests": [], "gets": [], "behavior": "ok"}


class MockEndpoint(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401
        return

    def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        MOCK_STATE["gets"].append(self.path)
        self._send(200, json.dumps({"ok": True, "service": "mock-omnisvg"}).encode("utf-8"))

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            req = json.loads(raw.decode("utf-8")) if raw else {}
        except ValueError:
            req = {"_raw": raw.decode("utf-8", errors="replace")}
        MOCK_STATE["requests"].append(req)
        behavior = MOCK_STATE.get("behavior", "ok")
        if behavior == "fail":
            self._send(500, json.dumps({"error": "mock failure"}).encode("utf-8"))
            return
        if behavior == "invalid":
            body = {"data": ['<svg xmlns="http://www.w3.org/2000/svg"><g><path d="M0 0"></svg>']}
        elif behavior == "nosvg":
            body = {"data": ["plain text without any vector markup"]}
        elif behavior == "image":
            body = {"svg": (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
                '<script>x()</script><path onclick="y()" d="M0 0h5v5z"/><circle cx="5" cy="5" r="3"/></svg>'
            )}
        else:
            body = {"data": [(
                '<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128">'
                '<script>alert(1)</script><g onclick="evil()">'
                '<path d="M0 0h10v10z" onload="bad()"/><path d="M2 2h6v6z"/></g></svg>'
            )]}
        self._send(200, json.dumps(body, ensure_ascii=False).encode("utf-8"))


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean_env(config_path: Path | None = None, extra: dict | None = None) -> dict:
    env = dict(os.environ)
    for key in list(env):
        if key.startswith("ARTBOARD_") and key not in ("ARTBOARD_TOOLS",):
            env.pop(key, None)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
    if config_path is not None:
        env["ARTBOARD_CONFIG_PATH"] = str(config_path)
    if extra:
        env.update(extra)
    return env


def run_bridge(args: list, config_path: Path, extra_env: dict | None = None, timeout: float = 120.0):
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "-B", str(BRIDGE), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=clean_env(config_path, extra_env), cwd=str(ROOT), timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )
    lines = [line for line in (proc.stdout or "").splitlines() if line.strip()]
    data = json.loads(lines[-1]) if lines else {}
    return proc.returncode, data, proc


def write_json(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


class Http:
    def __init__(self, base: str) -> None:
        self.base = base

    def json(self, path: str, method: str = "GET", body: dict | None = None, timeout: float = 30.0):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with OPENER.open(req, timeout=timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            try:
                raw = exc.read().decode("utf-8", errors="replace")
                try:
                    return exc.code, json.loads(raw)
                except Exception:  # noqa: BLE001
                    return exc.code, {"raw": raw}
            finally:
                exc.close()


class IsolatedStudio:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.config = base / "studio_config.json"
        self.workspace = base / "studio_workspace"
        self.proj = self.workspace / "proj_omnisvg_r7"
        self.state = base / "studio_state"
        self.proc: subprocess.Popen | None = None
        self.port = 0
        self.http = Http("")

    def start(self) -> dict:
        (self.proj / "src").mkdir(parents=True, exist_ok=True)
        (self.proj / "export").mkdir(exist_ok=True)
        (self.proj / "project.json").write_text(json.dumps({
            "title": "OmniSVG R7 Fixture", "width": 1080, "height": 1440,
            "project_id": "proj_0a1b2c3d4e5f",
        }, ensure_ascii=False), encoding="utf-8")
        (self.proj / "src" / "index.html").write_text(
            "<!doctype html><html><body><h1>R7 Fixture</h1></body></html>", encoding="utf-8")
        write_json(self.config, {
            "kiln_cli_exe": "",
            "studio_dir": str(self.workspace),
            "bridge_port": 0,
        })
        self.port = free_port()
        self.http = Http(f"http://127.0.0.1:{self.port}")
        env = clean_env(self.config, {"ARTBOARD_DISABLE_BROWSE": "1"})
        self.proc = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-B", str(STUDIO_SERVER),
             "--root", str(self.proj), "--workspace", str(self.workspace), "--archive", "",
             "--port", str(self.port), "--review-port", "0", "--no-review-station",
             "--index-path", str(self.state / "index.json"),
             "--thumb-cache", str(self.state / "thumbs"), "--no-open"],
            cwd=str(self.proj), env=env,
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
                    return health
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
        finally:
            try:
                if proc.stderr:
                    proc.stderr.close()
            except Exception:  # noqa: BLE001
                pass


class OmniSvgR7(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name).resolve()
        cls.formal_before = {
            "exists": FORMAL_CONFIG.exists(),
            "sha256": sha256_file(FORMAL_CONFIG) if FORMAL_CONFIG.is_file() else "",
            "mtime_ns": FORMAL_CONFIG.stat().st_mtime_ns if FORMAL_CONFIG.is_file() else 0,
            "bytes": FORMAL_CONFIG.read_bytes() if FORMAL_CONFIG.is_file() else b"",
        }
        # 本地 mock 仓库 / 权重 / 图片夹具
        cls.repo = cls.base / "OmniSVG"
        cls.repo.mkdir(parents=True)
        (cls.repo / "inference.py").write_text(MOCK_INFERENCE, encoding="utf-8")
        cls.weights = cls.base / "models" / "OmniSVG1.1_4B"
        cls.weights.mkdir(parents=True)
        (cls.weights / "config.json").write_text('{"model_type": "omnisvg"}', encoding="utf-8")
        (cls.weights / "model.safetensors").write_bytes(b"\x00" * 16)
        cls.empty_dir = cls.base / "empty_dir"
        cls.empty_dir.mkdir()
        cls.readme_dir = cls.base / "readme_only"
        cls.readme_dir.mkdir()
        (cls.readme_dir / "readme.txt").write_text("no model files", encoding="utf-8")
        cls.no_inf_repo = cls.base / "repo_without_inference"
        cls.no_inf_repo.mkdir()
        cls.not_python = cls.base / "python.txt"
        cls.not_python.write_text("not an executable", encoding="utf-8")
        cls.image = cls.base / "refs" / "sketch.png"
        cls.image.parent.mkdir(parents=True)
        cls.image.write_bytes(PNG_BYTES)
        cls.empty_config = write_json(cls.base / "cfg_empty.json", {})
        # mock HTTP endpoint
        cls.mock_port = free_port()
        cls.mock_server = http.server.ThreadingHTTPServer(("127.0.0.1", cls.mock_port), MockEndpoint)
        cls.mock_thread = threading.Thread(target=cls.mock_server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.mock_thread.start()
        cls.mock_url = f"http://127.0.0.1:{cls.mock_port}/api/predict"

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls.mock_server.shutdown()
            cls.mock_server.server_close()
        finally:
            cls.tmp.cleanup()

    def cfg(self, name: str, data: dict) -> Path:
        return write_json(self.base / f"cfg_{name}.json", data)

    def local_cfg_data(self, **overrides) -> dict:
        data = {
            "omnisvg_enabled": True,
            "omnisvg_mode": "local",
            "omnisvg_repo_dir": str(self.repo),
            "omnisvg_weight_path": str(self.weights),
            "omnisvg_python": sys.executable,
            "omnisvg_model_size": "4B",
            "omnisvg_endpoint": "",
        }
        data.update(overrides)
        return data

    def test_01_config_contract_and_validation(self) -> None:
        self.assertEqual(len(cfg_mod.FIELDS), 25)
        legacy = ["studio_dir", "kiln_cli_exe", "ffmpeg", "chromium", "arachne_cli", "vision_mode",
                  "vqa_path", "ocr_path", "proxy_enabled", "proxy", "mcp_enabled", "bridge_port",
                  "bridge_token_ttl", "pexels_key", "pixabay_key", "huaban_cookie",
                  "iconfont_cookie", "pinterest_cookie"]
        self.assertEqual(list(cfg_mod.FIELDS)[:18], legacy)
        expected_new = {
            "omnisvg_enabled": "bool", "omnisvg_mode": "omnisvg_mode", "omnisvg_repo_dir": "dir",
            "omnisvg_weight_path": "dir", "omnisvg_python": "file",
            "omnisvg_model_size": "omnisvg_size", "omnisvg_endpoint": "url",
        }
        for key, kind in expected_new.items():
            self.assertEqual(cfg_mod.FIELDS[key][1], kind)
            self.assertIn(key, cfg_mod.ENV_MAP)
        self.assertEqual(cfg_mod.ENV_MAP["omnisvg_enabled"], "ARTBOARD_OMNISVG_ENABLED")
        self.assertEqual(cfg_mod.ENV_MAP["omnisvg_mode"], "ARTBOARD_OMNISVG_MODE")
        self.assertEqual(cfg_mod.ENV_MAP["omnisvg_repo_dir"], "ARTBOARD_OMNISVG_REPO")
        self.assertEqual(cfg_mod.ENV_MAP["omnisvg_weight_path"], "ARTBOARD_OMNISVG_WEIGHTS")
        self.assertEqual(cfg_mod.ENV_MAP["omnisvg_python"], "ARTBOARD_OMNISVG_PYTHON")
        self.assertEqual(cfg_mod.ENV_MAP["omnisvg_model_size"], "ARTBOARD_OMNISVG_SIZE")
        self.assertEqual(cfg_mod.ENV_MAP["omnisvg_endpoint"], "ARTBOARD_OMNISVG_ENDPOINT")
        self.assertIs(cfg_mod.DEFAULTS["omnisvg_enabled"], False)
        self.assertEqual(cfg_mod.DEFAULTS["omnisvg_mode"], "local")
        self.assertEqual(cfg_mod.DEFAULTS["omnisvg_model_size"], "4B")
        parsed = cfg_mod.parse_updates(json.dumps({
            "omnisvg_enabled": True, "omnisvg_mode": "endpoint", "omnisvg_model_size": "8B",
            "omnisvg_repo_dir": str(self.repo), "omnisvg_weight_path": str(self.weights),
            "omnisvg_python": sys.executable, "omnisvg_endpoint": self.mock_url,
        }))
        self.assertIs(parsed["omnisvg_enabled"], True)
        self.assertEqual(parsed["omnisvg_mode"], "endpoint")
        self.assertEqual(parsed["omnisvg_model_size"], "8B")
        self.assertEqual(parsed["omnisvg_endpoint"], self.mock_url)
        self.assertEqual(cfg_mod.parse_updates("omnisvg_endpoint=\nomnisvg_enabled=off")["omnisvg_enabled"], False)
        for bad in ("omnisvg_mode=cloud", "omnisvg_model_size=12B", "omnisvg_endpoint=ftp://gpu.local/x",
                    "omnisvg_endpoint=http://", "omnisvg_endpoint=https://a b/c",
                    "omnisvg_repo_dir=relative/dir", f"omnisvg_repo_dir={self.base / 'missing_dir'}",
                    f"omnisvg_python={self.base / 'missing.exe'}"):
            with self.assertRaises(ValueError, msg=bad):
                cfg_mod.parse_updates(bad)
        self.assertTrue(cfg_mod.valid_http_url("http://127.0.0.1:7860/api/predict"))
        self.assertTrue(cfg_mod.valid_http_url("https://gpu.example.com/predict"))
        self.assertFalse(cfg_mod.valid_http_url("javascript:alert(1)"))
        self.assertFalse(cfg_mod.valid_http_url("file:///etc/passwd"))

    def test_02_default_disabled_fallback_native(self) -> None:
        rc, probe, _ = run_bridge(["probe"], self.empty_config)
        self.assertEqual(rc, 0)
        self.assertTrue(probe["ok"])
        for key in ("ok", "enabled", "mode", "available", "ready_reason", "fallback", "model_size",
                    "repo_dir", "weight_path", "python", "endpoint", "hardware_hint"):
            self.assertIn(key, probe)
        self.assertIs(probe["enabled"], False)
        self.assertIs(probe["available"], False)
        self.assertEqual(probe["status"], "disabled")
        self.assertEqual(probe["fallback"], "artboard_native")
        self.assertEqual(probe["mode"], "local")
        self.assertEqual(probe["model_size"], "4B")
        self.assertIn("未启用", probe["ready_reason"])
        self.assertIn("17GB", probe["hardware_hint"])
        self.assertIn("24GB", probe["hardware_hint"])
        for task in ("icon", "ornament", "illustration", "text_to_svg", "image_to_svg"):
            rc, route, _ = run_bridge(["route", "--task", task], self.empty_config)
            self.assertEqual(rc, 0)
            self.assertTrue(route["ok"])
            self.assertEqual(route["task"], task)
            self.assertEqual(route["engine"], "artboard_native")
            self.assertEqual(route["fallback"], "artboard_native")
            self.assertTrue(route["reason"])
            self.assertIn("scripts/vector_ornaments.py", route["native_pipeline"])
        rc, bad_route, _ = run_bridge(["route", "--task", "bogus"], self.empty_config)
        self.assertEqual(rc, 2)
        self.assertFalse(bad_route["ok"])
        out = self.base / "out" / "should_not_exist.svg"
        rc, gen, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "icon", "--out", str(out)], self.empty_config)
        self.assertEqual(rc, 0)
        self.assertTrue(gen["ok"])
        self.assertEqual(gen["used_engine"], "fallback_required")
        self.assertEqual(gen["fallback"], "artboard_native")
        self.assertIn("未启用", gen["reason"])
        self.assertFalse(out.exists())
        rc, strict, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "icon", "--out", str(out), "--strict-omnisvg"], self.empty_config)
        self.assertEqual(rc, 2)
        self.assertFalse(strict["ok"])
        self.assertEqual(strict["error"], "OMNISVG_NOT_READY")
        self.assertEqual(strict["fallback"], "artboard_native")
        self.assertFalse(out.exists())
        rc, bad_args, _ = run_bridge(["generate", "--task", "text-to-svg", "--out", str(out)], self.empty_config)
        self.assertEqual(rc, 2)
        self.assertEqual(bad_args["error"], "BAD_ARGS")
        rc, missing_img, _ = run_bridge(["generate", "--task", "image-to-svg", "--image", str(self.base / "nope.png"), "--out", str(out)], self.empty_config)
        self.assertEqual(rc, 2)
        self.assertEqual(missing_img["error"], "IMAGE_NOT_FOUND")
        cfg8 = self.cfg("size8_disabled", {"omnisvg_model_size": "8B"})
        rc, probe8, _ = run_bridge(["probe"], cfg8)
        self.assertEqual(rc, 0)
        self.assertEqual(probe8["model_size"], "8B")
        self.assertIn("26GB", probe8["hardware_hint"])
        self.assertIn("32GB", probe8["hardware_hint"])
        self.assertEqual(probe8["vram_min_gb"], 26)
        self.assertEqual(probe8["vram_recommended_gb"], 32)
        rc, schema, _ = run_bridge(["--schema"], self.empty_config)
        self.assertEqual(rc, 0)
        self.assertEqual(schema["kind"], "schema")
        self.assertIn("generate", schema["schema"]["subcommands"])
        rc, example, _ = run_bridge(["--example"], self.empty_config)
        self.assertEqual(rc, 0)
        self.assertEqual(example["kind"], "example")
        self.assertTrue(example["example"]["examples"])

    def test_03_local_mode_end_to_end_and_sanitize(self) -> None:
        cfg = self.cfg("local_ok", self.local_cfg_data())
        rc, probe, _ = run_bridge(["probe"], cfg)
        self.assertEqual(rc, 0)
        self.assertTrue(probe["available"], probe)
        self.assertEqual(probe["status"], "ready")
        self.assertEqual(probe["mode"], "local")
        self.assertEqual(probe["model_size"], "4B")
        self.assertIn("已就绪", probe["ready_reason"])
        self.assertTrue(probe["checks"]["inference_exists"])
        self.assertTrue(probe["checks"]["weight_has_model_config"])
        self.assertTrue(probe["checks"]["python_executable"])
        rc, route, _ = run_bridge(["route", "--task", "illustration"], cfg)
        self.assertEqual(rc, 0)
        self.assertEqual(route["engine"], "omnisvg")
        self.assertEqual(route["selected_engine"], "omnisvg")
        self.assertEqual(route["fallback"], "artboard_native")
        self.assertIn("generate", route["recommended_cli"])
        record_path = self.base / "local_record_1.json"
        out = self.base / "out" / "icon.svg"
        prompt = "lantern festival icon · 元宵灯笼"
        rc, gen, _ = run_bridge(
            ["generate", "--task", "text-to-svg", "--prompt", prompt, "--out", str(out),
             "--num-candidates", "2", "--timeout", "30"],
            cfg, extra_env={"R7_MOCK_RECORD": str(record_path)})
        self.assertEqual(rc, 0, gen)
        self.assertTrue(gen["ok"])
        self.assertEqual(gen["used_engine"], "omnisvg")
        self.assertEqual(gen["engine"], "omnisvg")
        self.assertEqual(gen["mode"], "local")
        self.assertEqual(gen["path_count"], 3)
        self.assertEqual(gen["stats"]["shape_count"], 3)
        self.assertEqual(gen["stats"]["viewBox"], "0 0 256 256")
        self.assertEqual(gen["candidates_found"], 2)
        self.assertEqual(gen["best_candidate"], "candidate_1.svg")
        self.assertEqual(gen["sanitized"]["scripts_removed"], 1)
        self.assertGreaterEqual(gen["sanitized"]["handlers_removed"], 2)
        self.assertTrue(gen["sanitized"]["xmlns_added"])
        self.assertTrue(gen["sanitized"]["viewbox_added"])
        self.assertTrue(out.is_file())
        text = out.read_text(encoding="utf-8")
        self.assertTrue(text.startswith('<?xml version="1.0" encoding="UTF-8"?>'))
        self.assertIn('xmlns="http://www.w3.org/2000/svg"', text)
        self.assertIn('viewBox="0 0 256 256"', text)
        self.assertNotIn("<script", text.lower())
        for attr in ("onclick", "onload", "onmouseover"):
            self.assertNotIn(attr, text.lower())
        root = ET.fromstring(text)
        self.assertEqual(root.tag.rsplit("}", 1)[-1], "svg")
        self.assertEqual(sum(1 for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "path"), 3)
        leftover = [p.name for p in out.parent.iterdir() if p.name != out.name]
        self.assertEqual(leftover, [], "原子写入不应留下临时文件")
        record = json.loads(record_path.read_text(encoding="utf-8"))
        self.assertEqual(record["task"], "text-to-svg")
        self.assertEqual(record["model_size"], "4B")
        self.assertEqual(Path(record["weight_path"]).resolve(), self.weights.resolve())
        self.assertEqual(record["num_candidates"], 2)
        self.assertEqual(record["input"]["text"], prompt)
        self.assertTrue(record["input"]["exists"])
        self.assertEqual(os.path.normcase(os.path.realpath(record["cwd"])), os.path.normcase(str(self.repo.resolve())))
        argv = record["argv"]
        for token in ("--task", "text-to-svg", "--input", "--output", "--model-size", "4B",
                      "--weight-path", "--num-candidates", "2"):
            self.assertIn(token, argv)
        # image-to-svg 走临时输入副本
        record_path2 = self.base / "local_record_2.json"
        out2 = self.base / "out" / "vector.svg"
        rc, gen2, _ = run_bridge(
            ["generate", "--task", "image-to-svg", "--image", str(self.image), "--out", str(out2), "--brief"],
            cfg, extra_env={"R7_MOCK_RECORD": str(record_path2)})
        self.assertEqual(rc, 0, gen2)
        self.assertTrue(gen2["ok"])
        self.assertEqual(gen2["used_engine"], "omnisvg")
        self.assertEqual(gen2["task"], "image-to-svg")
        rec2 = json.loads(record_path2.read_text(encoding="utf-8"))
        self.assertEqual(rec2["task"], "image-to-svg")
        self.assertEqual(rec2["input"]["suffix"], ".png")
        self.assertEqual(rec2["input"]["bytes"], len(PNG_BYTES))
        self.assertTrue(out2.is_file())
        # 8B 规格透传
        cfg8 = self.cfg("local_8b", self.local_cfg_data(omnisvg_model_size="8B"))
        rc, probe8, _ = run_bridge(["probe"], cfg8)
        self.assertEqual(probe8["model_size"], "8B")
        self.assertEqual(probe8["vram_min_gb"], 26)
        record_path3 = self.base / "local_record_3.json"
        rc, gen3, _ = run_bridge(
            ["generate", "--task", "text-to-svg", "--prompt", "badge", "--out", str(self.base / "out" / "badge.svg")],
            cfg8, extra_env={"R7_MOCK_RECORD": str(record_path3)})
        self.assertEqual(rc, 0, gen3)
        self.assertEqual(json.loads(record_path3.read_text(encoding="utf-8"))["model_size"], "8B")

    def test_04_endpoint_mode_end_to_end(self) -> None:
        MOCK_STATE["requests"].clear()
        MOCK_STATE["gets"].clear()
        MOCK_STATE["behavior"] = "ok"
        cfg = self.cfg("endpoint_ok", {
            "omnisvg_enabled": True, "omnisvg_mode": "endpoint",
            "omnisvg_endpoint": self.mock_url, "omnisvg_model_size": "4B",
        })
        rc, probe, _ = run_bridge(["probe"], cfg)
        self.assertEqual(rc, 0)
        self.assertTrue(probe["available"], probe)
        self.assertEqual(probe["mode"], "endpoint")
        self.assertEqual(probe["status"], "ready")
        self.assertIn("远端", probe["ready_reason"])
        rc, route, _ = run_bridge(["route", "--task", "icon"], cfg)
        self.assertEqual(route["engine"], "omnisvg")
        out = self.base / "out" / "endpoint_icon.svg"
        rc, gen, _ = run_bridge(
            ["generate", "--task", "text-to-svg", "--prompt", "paper lantern badge", "--out", str(out),
             "--num-candidates", "3", "--timeout", "20"], cfg)
        self.assertEqual(rc, 0, gen)
        self.assertTrue(gen["ok"])
        self.assertEqual(gen["used_engine"], "omnisvg")
        self.assertEqual(gen["mode"], "endpoint")
        self.assertEqual(gen["path_count"], 2)
        self.assertEqual(gen["stats"]["shape_count"], 2)
        self.assertEqual(gen["stats"]["viewBox"], "0 0 128 128")
        self.assertEqual(gen["sanitized"]["scripts_removed"], 1)
        self.assertEqual(gen["sanitized"]["handlers_removed"], 2)
        self.assertTrue(gen["sanitized"]["xmlns_added"] is False)
        self.assertTrue(out.is_file())
        text = out.read_text(encoding="utf-8")
        self.assertNotIn("<script", text.lower())
        self.assertNotIn("onclick", text.lower())
        self.assertNotIn("onload", text.lower())
        self.assertEqual(ET.fromstring(text).tag.rsplit("}", 1)[-1], "svg")
        self.assertGreaterEqual(len(MOCK_STATE["requests"]), 1)
        req = MOCK_STATE["requests"][-1]
        self.assertEqual(req["task"], "text-to-svg")
        self.assertEqual(req["prompt"], "paper lantern badge")
        self.assertEqual(req["num_candidates"], 3)
        self.assertEqual(req["model_size"], "4B")
        self.assertEqual(req["data"], ["paper lantern badge"])
        # image-to-svg：base64 上传 + 响应中提取 <svg>
        MOCK_STATE["behavior"] = "image"
        import base64 as _b64
        out_img = self.base / "out" / "endpoint_img.svg"
        rc, gen_img, _ = run_bridge(
            ["generate", "--task", "image-to-svg", "--image", str(self.image), "--out", str(out_img)], cfg)
        self.assertEqual(rc, 0, gen_img)
        self.assertEqual(gen_img["used_engine"], "omnisvg")
        self.assertEqual(gen_img["path_count"], 1)
        self.assertEqual(gen_img["stats"]["shape_count"], 2)
        self.assertEqual(gen_img["stats"]["viewBox"], "0 0 64 64")
        req_img = MOCK_STATE["requests"][-1]
        self.assertEqual(req_img["task"], "image-to-svg")
        self.assertEqual(req_img["image_base64"], _b64.b64encode(PNG_BYTES).decode("ascii"))
        self.assertEqual(req_img["image_name"], "sketch.png")
        self.assertEqual(req_img["data"], [req_img["image_base64"]])
        # 远端 500 / 非 SVG 响应：非严格安全回退，严格报错 2
        MOCK_STATE["behavior"] = "fail"
        out_fail = self.base / "out" / "endpoint_fail.svg"
        rc, fb, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out_fail), "--timeout", "10"], cfg)
        self.assertEqual(rc, 0)
        self.assertTrue(fb["ok"])
        self.assertEqual(fb["used_engine"], "fallback_required")
        self.assertEqual(fb["fallback"], "artboard_native")
        self.assertIn("ENDPOINT", fb["error"])
        self.assertFalse(out_fail.exists())
        rc, st, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out_fail), "--timeout", "10", "--strict-omnisvg"], cfg)
        self.assertEqual(rc, 2)
        self.assertFalse(st["ok"])
        self.assertIn("ENDPOINT", st["error"])
        self.assertFalse(out_fail.exists())
        MOCK_STATE["behavior"] = "invalid"
        rc, inv, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out_fail), "--timeout", "10"], cfg)
        self.assertEqual(rc, 0)
        self.assertEqual(inv["used_engine"], "fallback_required")
        self.assertEqual(inv["error"], "INVALID_SVG_XML")
        rc, inv_st, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out_fail), "--timeout", "10", "--strict-omnisvg"], cfg)
        self.assertEqual(rc, 2)
        self.assertEqual(inv_st["error"], "INVALID_SVG_XML")
        self.assertFalse(out_fail.exists())
        MOCK_STATE["behavior"] = "nosvg"
        rc, nosvg, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out_fail), "--timeout", "10"], cfg)
        self.assertEqual(rc, 0)
        self.assertEqual(nosvg["used_engine"], "fallback_required")
        self.assertEqual(nosvg["error"], "OMNISVG_NO_SVG")
        MOCK_STATE["behavior"] = "ok"
        # 可达性探测：reachable / unreachable
        rc, p_ok, _ = run_bridge(["probe", "--check-endpoint"], cfg)
        self.assertEqual(rc, 0)
        self.assertTrue(p_ok["available"])
        self.assertIs(p_ok["checks"]["endpoint_reachable"], True)
        closed_port = free_port()
        cfg_dead = self.cfg("endpoint_dead", {
            "omnisvg_enabled": True, "omnisvg_mode": "endpoint",
            "omnisvg_endpoint": f"http://127.0.0.1:{closed_port}/api/predict",
        })
        rc, p_dead, _ = run_bridge(["probe", "--check-endpoint"], cfg_dead)
        self.assertEqual(rc, 0)
        self.assertFalse(p_dead["available"])
        self.assertEqual(p_dead["status"], "fallback")
        self.assertIn("不可达", p_dead["ready_reason"])
        rc, g_dead, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(self.base / "out" / "dead.svg"), "--timeout", "4"], cfg_dead)
        self.assertEqual(rc, 0)
        self.assertEqual(g_dead["used_engine"], "fallback_required")
        rc, g_dead_strict, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(self.base / "out" / "dead.svg"), "--timeout", "4", "--strict-omnisvg"], cfg_dead)
        self.assertEqual(rc, 2)
        self.assertFalse(g_dead_strict["ok"])
        self.assertFalse((self.base / "out" / "dead.svg").exists())

    def test_05_local_failures_timeout_and_needs_config(self) -> None:
        cfg = self.cfg("local_ok_fail", self.local_cfg_data())
        out = self.base / "out" / "fail.svg"
        rc, fb, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out)],
                               cfg, extra_env={"R7_MOCK_BEHAVIOR": "fail"})
        self.assertEqual(rc, 0)
        self.assertTrue(fb["ok"])
        self.assertEqual(fb["used_engine"], "fallback_required")
        self.assertEqual(fb["fallback"], "artboard_native")
        self.assertEqual(fb["error"], "OMNISVG_LOCAL_FAILED")
        self.assertFalse(out.exists())
        rc, fb_strict, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out), "--strict-omnisvg"],
                                      cfg, extra_env={"R7_MOCK_BEHAVIOR": "fail"})
        self.assertEqual(rc, 2)
        self.assertFalse(fb_strict["ok"])
        self.assertEqual(fb_strict["error"], "OMNISVG_LOCAL_FAILED")
        rc, nosvg, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out)],
                                  cfg, extra_env={"R7_MOCK_BEHAVIOR": "nosvg"})
        self.assertEqual(rc, 0)
        self.assertEqual(nosvg["used_engine"], "fallback_required")
        self.assertEqual(nosvg["error"], "OMNISVG_NO_OUTPUT")
        rc, nosvg_strict, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out), "--strict-omnisvg"],
                                         cfg, extra_env={"R7_MOCK_BEHAVIOR": "nosvg"})
        self.assertEqual(rc, 2)
        self.assertEqual(nosvg_strict["error"], "OMNISVG_NO_OUTPUT")
        started = time.time()
        rc, to, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out), "--timeout", "1"],
                               cfg, extra_env={"R7_MOCK_BEHAVIOR": "sleep"}, timeout=40)
        elapsed = time.time() - started
        self.assertEqual(rc, 0)
        self.assertEqual(to["used_engine"], "fallback_required")
        self.assertEqual(to["error"], "OMNISVG_TIMEOUT")
        self.assertLess(elapsed, 20.0)
        self.assertFalse(out.exists())
        rc, to_strict, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out), "--timeout", "1", "--strict-omnisvg"],
                                      cfg, extra_env={"R7_MOCK_BEHAVIOR": "sleep"}, timeout=40)
        self.assertEqual(rc, 2)
        self.assertEqual(to_strict["error"], "OMNISVG_TIMEOUT")
        # 配置不完整 → needs_config，route 回退原生
        cases = [
            ("needs_repo", self.local_cfg_data(omnisvg_repo_dir=str(self.no_inf_repo))),
            ("needs_weight_empty", self.local_cfg_data(omnisvg_weight_path=str(self.empty_dir))),
            ("needs_weight_cfg", self.local_cfg_data(omnisvg_weight_path=str(self.readme_dir))),
            ("needs_python", self.local_cfg_data(omnisvg_python=str(self.not_python))),
            ("needs_blank", {"omnisvg_enabled": True, "omnisvg_mode": "local"}),
            ("needs_endpoint_blank", {"omnisvg_enabled": True, "omnisvg_mode": "endpoint"}),
        ]
        for name, data in cases:
            cpath = self.cfg(name, data)
            rc, p, _ = run_bridge(["probe"], cpath)
            self.assertEqual(rc, 0)
            self.assertFalse(p["available"], name)
            self.assertEqual(p["status"], "needs_config", name)
            self.assertIn("需配置", p["ready_reason"], name)
            rc, r, _ = run_bridge(["route", "--task", "ornament"], cpath)
            self.assertEqual(r["engine"], "artboard_native", name)
            self.assertIn("需配置", r["fallback_reason"], name)
            rc, g, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out)], cpath)
            self.assertEqual(rc, 0)
            self.assertEqual(g["used_engine"], "fallback_required", name)
        cfg_bad_url = self.cfg("bad_url", {"omnisvg_enabled": True, "omnisvg_mode": "endpoint", "omnisvg_endpoint": "ftp://gpu.local/x"})
        rc, p_bad, _ = run_bridge(["probe"], cfg_bad_url)
        self.assertFalse(p_bad["available"])
        self.assertEqual(p_bad["status"], "needs_config")
        rc, g_bad, _ = run_bridge(["generate", "--task", "text-to-svg", "--prompt", "x", "--out", str(out), "--strict-omnisvg"], cfg_bad_url)
        self.assertEqual(rc, 2)
        self.assertFalse(g_bad["ok"])

    def test_06_studio_server_settings_probe_and_handshake(self) -> None:
        studio = IsolatedStudio(self.base / "studio_case")
        health = studio.start()
        try:
            http = studio.http
            cap0 = health["handshake"]["capabilities"]["omnisvg"]
            self.assertIs(cap0["enabled"], False)
            self.assertIs(cap0["ready"], False)
            self.assertEqual(cap0["fallback"], "artboard_native")
            self.assertEqual(cap0["mode"], "local")
            self.assertEqual(cap0["status"], "disabled")

            status, payload = http.json("/api/settings")
            self.assertEqual(status, 200, payload)
            self.assertTrue(payload["ok"])
            self.assertEqual(len(payload["schema"]), 18)
            legacy_keys = {f["key"] for f in payload["schema"]}
            self.assertNotIn("omnisvg_enabled", legacy_keys)
            self.assertIn("vector_ai", payload)
            self.assertIn("omnisvg", payload)
            va = payload["vector_ai"]
            self.assertEqual(va["group"], "vector_ai")
            self.assertIn("OmniSVG", va["title"])
            self.assertEqual(len(va["fields"]), 7)
            self.assertEqual([f["key"] for f in va["fields"]], list(cfg_mod.OMNISVG_FIELDS))
            for field in va["fields"]:
                self.assertEqual(field["group"], "vector_ai")
            by_key = {f["key"]: f for f in va["fields"]}
            self.assertEqual(by_key["omnisvg_mode"]["options"], ["local", "endpoint"])
            self.assertEqual(by_key["omnisvg_model_size"]["options"], ["4B", "8B"])
            self.assertEqual(by_key["omnisvg_mode"]["kind"], "select")
            self.assertEqual(by_key["omnisvg_enabled"]["kind"], "bool")
            self.assertEqual(payload["values"]["omnisvg_enabled"], False)
            self.assertEqual(payload["values"]["omnisvg_mode"], "local")
            self.assertEqual(payload["values"]["omnisvg_model_size"], "4B")
            for key in cfg_mod.OMNISVG_FIELDS:
                self.assertIn(key, payload["runtime"])
                self.assertIn(key, va["runtime"])
            p0 = payload["omnisvg"]
            self.assertIs(p0["enabled"], False)
            self.assertIs(p0["available"], False)
            self.assertEqual(p0["fallback"], "artboard_native")
            self.assertEqual(p0["status"], "disabled")
            self.assertTrue(p0["ready_reason"])
            self.assertIn("17GB", p0["hardware_hint"])

            status, info = http.json("/api/info")
            self.assertEqual(status, 200)
            cap_info = info["handshake"]["capabilities"]["omnisvg"]
            self.assertEqual(cap_info["status"], "disabled")
            self.assertEqual(cap_info["fallback"], "artboard_native")

            # validate-path：omnisvg_repo_dir 须含 inference.py
            s, v = http.json("/api/settings/validate-path", "POST", {"key": "omnisvg_repo_dir", "path": str(self.repo)})
            self.assertEqual(s, 200, v)
            self.assertTrue(v["valid"])
            self.assertTrue(v["inference_py_exists"])
            s, v = http.json("/api/settings/validate-path", "POST", {"key": "omnisvg_repo_dir", "path": str(self.no_inf_repo)})
            self.assertEqual(s, 200)
            self.assertFalse(v["valid"])
            self.assertEqual(v["error"], "INFERENCE_PY_MISSING")
            s, v = http.json("/api/settings/validate-path", "POST", {"key": "omnisvg_repo_dir", "path": str(self.repo / "inference.py")})
            self.assertEqual(s, 200)
            self.assertFalse(v["valid"])
            self.assertEqual(v["error"], "NOT_A_DIRECTORY")
            s, v = http.json("/api/settings/validate-path", "POST", {"key": "omnisvg_repo_dir", "path": "relative/repo"})
            self.assertEqual(s, 400)
            self.assertEqual(v["error"], "PATH_NOT_ABSOLUTE")
            # validate-path：omnisvg_weight_path 非空 + 模型配置文件
            s, v = http.json("/api/settings/validate-path", "POST", {"key": "omnisvg_weight_path", "path": str(self.weights)})
            self.assertEqual(s, 200)
            self.assertTrue(v["valid"], v)
            self.assertTrue(v["has_model_config"])
            s, v = http.json("/api/settings/validate-path", "POST", {"key": "omnisvg_weight_path", "path": str(self.empty_dir)})
            self.assertEqual(s, 200)
            self.assertFalse(v["valid"])
            self.assertEqual(v["error"], "WEIGHT_DIR_EMPTY")
            s, v = http.json("/api/settings/validate-path", "POST", {"key": "omnisvg_weight_path", "path": str(self.readme_dir)})
            self.assertEqual(s, 200)
            self.assertFalse(v["valid"])
            self.assertEqual(v["error"], "MODEL_CONFIG_NOT_FOUND")
            # validate-path：omnisvg_python 可执行
            s, v = http.json("/api/settings/validate-path", "POST", {"key": "omnisvg_python", "path": sys.executable})
            self.assertEqual(s, 200, v)
            self.assertTrue(v["valid"])
            self.assertTrue(v["executable"])
            s, v = http.json("/api/settings/validate-path", "POST", {"key": "omnisvg_python", "path": str(self.not_python)})
            self.assertEqual(s, 200)
            self.assertFalse(v["valid"])
            self.assertEqual(v["error"], "NOT_EXECUTABLE")
            s, v = http.json("/api/settings/validate-path", "POST", {"key": "omnisvg_python", "path": str(self.base / "no_python.exe")})
            self.assertEqual(s, 200)
            self.assertFalse(v["exists"])

            # 非法值拒绝且不写配置
            before = studio.config.read_bytes()
            for bad in ({"omnisvg_mode": "cloud"}, {"omnisvg_model_size": "12B"},
                        {"omnisvg_endpoint": "ftp://bad.local/x"}):
                s, res = http.json("/api/settings", "POST", {"values": bad})
                self.assertEqual(s, 400, (bad, res))
                self.assertFalse(res["ok"])
            self.assertEqual(studio.config.read_bytes(), before)

            # 保存本地配置 → 探测就绪 + handshake 同步
            s, saved = http.json("/api/settings", "POST", {"values": {
                "omnisvg_enabled": True, "omnisvg_mode": "local",
                "omnisvg_repo_dir": str(self.repo), "omnisvg_weight_path": str(self.weights),
                "omnisvg_python": sys.executable, "omnisvg_model_size": "8B",
            }})
            self.assertEqual(s, 200, saved)
            self.assertTrue(saved["ok"])
            self.assertEqual(len(saved["schema"]), 18)
            self.assertEqual(len(saved["vector_ai"]["fields"]), 7)
            self.assertIs(saved["omnisvg"]["enabled"], True)
            self.assertIs(saved["omnisvg"]["available"], True)
            self.assertEqual(saved["omnisvg"]["status"], "ready")
            self.assertEqual(saved["omnisvg"]["model_size"], "8B")
            self.assertIn("已就绪", saved["omnisvg"]["ready_reason"])
            self.assertTrue(saved["runtime"]["omnisvg_repo_dir"]["valid"])
            self.assertTrue(saved["runtime"]["omnisvg_weight_path"]["valid"])
            self.assertTrue(saved["runtime"]["omnisvg_python"]["valid"])
            cfg_disk = json.loads(studio.config.read_text(encoding="utf-8-sig"))
            self.assertIs(cfg_disk["omnisvg_enabled"], True)
            self.assertEqual(cfg_disk["omnisvg_mode"], "local")
            self.assertEqual(cfg_disk["omnisvg_model_size"], "8B")
            s, health2 = http.json("/api/health")
            cap1 = health2["handshake"]["capabilities"]["omnisvg"]
            self.assertIs(cap1["ready"], True)
            self.assertIs(cap1["enabled"], True)
            self.assertEqual(cap1["status"], "ready")
            self.assertEqual(cap1["model_size"], "8B")
            self.assertEqual(cap1["mode"], "local")
            self.assertEqual(cap1["fallback"], "artboard_native")
            s, probe_res = http.json("/api/omnisvg/probe", "POST", {"test_connection": True})
            self.assertEqual(s, 200, probe_res)
            self.assertTrue(probe_res["ok"])
            self.assertEqual(probe_res["cmd"], "probe")
            self.assertIs(probe_res["available"], True)
            self.assertEqual(probe_res["status"], "ready")
            self.assertEqual(probe_res["status_label"], "就绪可用")
            self.assertIs(probe_res["tested_connection"], True)

            # 切远端端点：可达 / 不可达
            MOCK_STATE["behavior"] = "ok"
            s, saved_ep = http.json("/api/settings", "POST", {"values": {
                "omnisvg_mode": "endpoint", "omnisvg_endpoint": self.mock_url, "omnisvg_model_size": "4B",
            }})
            self.assertEqual(s, 200, saved_ep)
            self.assertEqual(saved_ep["omnisvg"]["mode"], "endpoint")
            self.assertIs(saved_ep["omnisvg"]["available"], True)
            s, probe_ep = http.json("/api/omnisvg/probe", "POST", {"test_connection": True})
            self.assertEqual(s, 200, probe_ep)
            self.assertIs(probe_ep["available"], True)
            self.assertEqual(probe_ep["status"], "ready")
            self.assertIs(probe_ep["checks"]["endpoint_reachable"], True)
            self.assertIn("远端", probe_ep["ready_reason"])
            closed_port = free_port()
            s, saved_dead = http.json("/api/settings", "POST", {"values": {
                "omnisvg_endpoint": f"http://127.0.0.1:{closed_port}/api/predict",
            }})
            self.assertEqual(s, 200, saved_dead)
            s, probe_dead = http.json("/api/omnisvg/probe", "POST", {"test_connection": True})
            self.assertEqual(s, 200, probe_dead)
            self.assertIs(probe_dead["available"], False)
            self.assertEqual(probe_dead["status"], "fallback")
            self.assertEqual(probe_dead["status_label"], "自动回退原生引擎")
            self.assertIn("不可达", probe_dead["ready_reason"])
            self.assertNotEqual(studio.config.resolve(), FORMAL_CONFIG.resolve())
        finally:
            studio.stop()

    def test_07_docs_index_build_and_static_contracts(self) -> None:
        dist = DIST.read_text(encoding="utf-8")
        self.assertGreater(len(dist.encode("utf-8")), 400_000)
        for marker in ("settings-vector-ai-section", "omnisvg-probe-btn", "omnisvg-toggle",
                       "omnisvg-mode-local", "omnisvg-mode-endpoint", "omnisvg-input-",
                       "omnisvg_repo_dir", "omnisvg-size-4B", "omnisvg-size-8B",
                       "AI 矢量引擎", "OmniSVG1.1-4B", "OmniSVG1.1-8B", "vector_ornaments.py"):
            self.assertIn(marker, dist)
        self.assertNotRegex(dist, r'(?:src|href)="\./?assets/')
        vec_src = (FRONT / "components" / "VectorAiSection.tsx").read_text(encoding="utf-8")
        for token in ("AI 矢量引擎 · OmniSVG（可选）", "默认关闭", "就绪可用", "需配置路径",
                      "自动回退原生引擎", "开启后矢量绘制优先调用 OmniSVG，未就绪或关闭时自动回退至 Artboard 原生引擎",
                      "本地 GPU 推理", "远端推理端点", "OmniSVG1.1-4B", "OmniSVG1.1-8B",
                      "检测状态", "omnisvg-probe-btn", "settings-vector-ai-section",
                      "omnisvg_repo_dir", "omnisvg_weight_path", "omnisvg_python", "omnisvg_endpoint"):
            self.assertIn(token, vec_src)
        settings_src = (FRONT / "components" / "SettingsView.tsx").read_text(encoding="utf-8")
        for token in ("VectorAiSection", "AI 矢量引擎", "probeOmniSvg", "settings-panel-vector"):
            self.assertIn(token, settings_src)
        self.assertNotIn("page-title", settings_src)
        self.assertNotIn("page-head", settings_src)
        api_src = (FRONT / "api.ts").read_text(encoding="utf-8")
        self.assertIn("/api/omnisvg/probe", api_src)
        for css_path in [FRONT / "styles.css", *sorted((FRONT / "styles").glob("*.css"))]:
            css_text = css_path.read_text(encoding="utf-8")
            for m in re.finditer(r"font(?:-size)?:\s*([^;{}]*?)(\d+(?:\.\d+)?)px", css_text):
                self.assertGreaterEqual(float(m.group(2)), 12.0, f"{css_path.name}: {m.group(0)}")
        setup = (ROOT / "docs" / "setup.md").read_text(encoding="utf-8")
        for token in ("OmniSVG", "omnisvg_bridge.py", "ARTBOARD_OMNISVG_ENABLED", "omnisvg_enabled",
                      "omnisvg_mode", "omnisvg_repo_dir", "omnisvg_weight_path", "omnisvg_python",
                      "omnisvg_model_size", "omnisvg_endpoint", "本地 GPU", "远端", "默认关闭",
                      "vector_ornaments.py"):
            self.assertIn(token, setup)
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for token in ("omnisvg_bridge.py", "OmniSVG", "vector_ornaments.py", "fallback_required"):
            self.assertIn(token, skill)
        vec_ref = (ROOT / "references" / "vector-drawing.md").read_text(encoding="utf-8")
        for token in ("omnisvg_bridge.py", "route/generate", "vector_ornaments.py", "回退"):
            self.assertIn(token, vec_ref)
        registry = json.loads((ROOT / "scripts" / "registry.json").read_text(encoding="utf-8"))
        entry = next((e for e in registry["scripts"] if e["name"] == "omnisvg_bridge.py"), None)
        self.assertIsNotNone(entry)
        self.assertFalse(entry["internal"])
        self.assertIn("references/vector-drawing.md", entry["used_by"])
        self.assertIn("SKILL.md", entry["used_by"])
        self.assertIn("omnisvg_bridge.py", (ROOT / "docs" / "scripts.md").read_text(encoding="utf-8"))
        server_src = STUDIO_SERVER.read_text(encoding="utf-8")
        for token in ("/api/omnisvg/probe", "vector_ai", "probe_omnisvg", "omnisvg_repo_dir",
                      "INFERENCE_PY_MISSING", "WEIGHT_DIR_EMPTY", "MODEL_CONFIG_NOT_FOUND", "NOT_EXECUTABLE"):
            self.assertIn(token, server_src)

    def test_08_formal_config_untouched(self) -> None:
        self.assertTrue(self.formal_before["exists"])
        self.assertEqual(sha256_file(FORMAL_CONFIG), self.formal_before["sha256"])
        self.assertEqual(FORMAL_CONFIG.stat().st_mtime_ns, self.formal_before["mtime_ns"])
        self.assertEqual(FORMAL_CONFIG.read_bytes(), self.formal_before["bytes"])
        self.assertNotIn(b"omnisvg", self.formal_before["bytes"])



