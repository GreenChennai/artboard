"""V2.2.8 收官测试套件（V2.2.9 版本适配）：Arachne 桥接 / CLI 契约 / MCP compact / patch / procedural_svg 新原语 /
审阅台 SSE / design_ledger SET trace / check_gamut 色域诊断。
"""
from __future__ import annotations

import http.client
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
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
PRODUCT_VERSION = json.loads((ROOT / 'tools/studio/frontend/package.json').read_text(encoding='utf-8'))['version']
MCP_SERVER = ROOT / "mcp" / "artboard-mcp" / "src" / "artboard_mcp" / "server.py"
REVIEW_SERVER = ROOT / "tools" / "review-station" / "review_server.py"
V = "io.modelcontextprotocol/protocolVersion"
CAP = "io.modelcontextprotocol/clientCapabilities"
MODERN = {V: "2026-07-28", CAP: {}}


def run_py(script: str, *args, env: dict | None = None, timeout: int = 120) -> subprocess.CompletedProcess:
    merged = dict(os.environ)
    merged["PYTHONIOENCODING"] = "utf-8"
    merged["PYTHONUTF8"] = "1"
    if env:
        merged.update(env)
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *[str(a) for a in args]],
        capture_output=True, text=True, encoding="utf-8", env=merged, cwd=str(ROOT), timeout=timeout)


def json_out(proc: subprocess.CompletedProcess) -> dict:
    lines = [ln for ln in (proc.stdout or "").strip().splitlines() if ln.strip()]
    assert lines, f"no stdout JSON; stderr={proc.stderr[:500]!r}"
    return json.loads(lines[-1])


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


# --------------------------------------------------------------------------- #
# 1. Arachne 进程外桥接（缺省码 2 / dry-run / fake CLI / 冲突码 4 / preflight WARN）
# --------------------------------------------------------------------------- #
class TestArachneBridgeV228(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix="artboard_v228_arachne_"))
        self.addCleanup(shutil.rmtree, self.td, ignore_errors=True)

    def _fake_arachne(self) -> Path:
        if os.name == "nt":
            p = self.td / "arachne.cmd"
            p.write_text(
                "@echo off\r\n"
                "if \"%1\"==\"--version\" (echo arachne 0.1.0-fake & exit /b 0)\r\n"
                "if \"%1\"==\"material\" (echo {\"ok\":false,\"error\":\"REVISION_CONFLICT\",\"actual\":9,\"revision\":9} & exit /b 4)\r\n"
                "if \"%1\"==\"studio\" (echo {\"ok\":true,\"pngs\":[\"a.png\"],\"exrs\":[\"a.exr\"],\"arcd\":\"card.arcd\",\"revision\":7} & exit /b 0)\r\n"
                "if \"%1\"==\"view\" (echo {\"ok\":true,\"pngs\":[\"cmp.png\"],\"out\":\"cmp.png\",\"revision\":7} & exit /b 0)\r\n"
                "exit /b 1\r\n", encoding="utf-8")
            return p
        p = self.td / "arachne"
        p.write_text(
            "#!/bin/sh\n"
            "case \"$1\" in\n"
            "  --version) echo arachne 0.1.0-fake;;\n"
            "  material) echo '{\"ok\":false,\"error\":\"REVISION_CONFLICT\",\"actual\":9,\"revision\":9}'; exit 4;;\n"
            "  studio) echo '{\"ok\":true,\"pngs\":[\"a.png\"],\"exrs\":[\"a.exr\"],\"arcd\":\"card.arcd\",\"revision\":7}';;\n"
            "  view) echo '{\"ok\":true,\"pngs\":[\"cmp.png\"],\"out\":\"cmp.png\",\"revision\":7}';;\n"
            "  *) exit 1;;\n"
            "esac\n", encoding="utf-8")
        p.chmod(0o755)
        return p

    def test_probe_missing_and_graceful_fallback(self):
        missing = str(self.td / "no-such-arachne.exe")
        env = {"ARTBOARD_ARACHNE_CLI": missing, "ARACHNE_BIN": missing}
        r = run_py("arachne_bridge.py", "probe", "--brief", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        p = json_out(r)
        self.assertTrue(p["ok"])
        self.assertFalse(p["available"])
        self.assertTrue(p["fallback"])
        self.assertIn("scripts/three_studio.py", p["fallbackTools"])
        # run/material/compare 未安装 → 退出码 2 + ARACHNE_NOT_INSTALLED
        for args in (["run", "--spec", '{"a":1}', "--brief"],
                     ["material", "--project", "a.arcd", "--target", "front", "--set", "foil=gold"],
                     ["compare", "--project", "a.arcd", "--variants", "holo,foil"]):
            r2 = run_py("arachne_bridge.py", *args, env=env)
            self.assertEqual(r2.returncode, 2, (args, r2.stdout, r2.stderr))
            d = json_out(r2)
            self.assertFalse(d["ok"])
            self.assertEqual(d["error"], "ARACHNE_NOT_INSTALLED")
            self.assertTrue(d["fallback"])

    def test_fake_cli_dry_run_receipts_and_conflict(self):
        fake = self._fake_arachne()
        env = {"ARTBOARD_ARACHNE_CLI": str(fake), "ARACHNE_BIN": str(fake)}
        r = run_py("arachne_bridge.py", "probe", "--brief", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        p = json_out(r)
        self.assertTrue(p["available"]); self.assertFalse(p["fallback"])
        self.assertEqual(p["source"], "env")
        self.assertIn("fake", p["version"])

        # run --dry-run：命令范式固定为 arachne studio run --spec ... --out-dir ... --brief
        out_dir = self.td / "assets" / "3d"
        r = run_py("arachne_bridge.py", "run", "--spec", '{"object":"card"}',
                   "--out-dir", str(out_dir), "--dry-run", "--brief", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        cmd = d["command"]
        self.assertTrue(d["dryRun"])
        self.assertEqual(cmd[1:3], ["studio", "run"])
        self.assertIn("--spec", cmd); self.assertIn("--out-dir", cmd); self.assertIn("--brief", cmd)
        self.assertEqual(cmd[cmd.index("--out-dir") + 1], str(out_dir))

        # run 真实回执解析
        r = run_py("arachne_bridge.py", "run", "--spec", '{"object":"card"}',
                   "--out-dir", str(out_dir), "--brief", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["ok"])
        self.assertEqual(d["pngs"], ["a.png"])
        self.assertEqual(d["exrs"], ["a.exr"])
        self.assertEqual(d["arcd"], "card.arcd")
        self.assertEqual(d["revision"], 7)
        self.assertTrue(out_dir.is_dir())

        # material 冲突：透传 AI 退出码 4 + REVISION_CONFLICT
        r = run_py("arachne_bridge.py", "material", "--project", "a.arcd", "--target", "front",
                   "--set", "foil=gold", "--if-revision", "3", "--out", "o.png", "--brief", env=env)
        self.assertEqual(r.returncode, 4, (r.stdout, r.stderr))
        d = json_out(r)
        self.assertFalse(d["ok"])
        self.assertEqual(d["error"], "REVISION_CONFLICT")
        self.assertEqual(d["expected"], 3)
        self.assertEqual(d["actual"], 9)

        # material / compare dry-run 命令
        r = run_py("arachne_bridge.py", "material", "--project", "a.arcd", "--target", "front",
                   "--set", "foil=gold", "--set", "holo=0.6", "--if-revision", "3",
                   "--dry-run", "--brief", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        cmd = json_out(r)["command"]
        self.assertEqual(cmd[1:3], ["material", "set"])
        self.assertEqual(cmd.count("--set"), 2); self.assertIn("--if-revision", cmd)
        r = run_py("arachne_bridge.py", "compare", "--project", "a.arcd", "--variants", "holo,foil",
                   "--out", "cmp.png", "--dry-run", "--brief", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        cmd = json_out(r)["command"]
        self.assertIn("view", cmd); self.assertIn("--compare-materials", cmd)
        self.assertIn("--variants", cmd); self.assertIn("--brief", cmd)

    def test_preflight_arachne_check_is_warn_never_fatal(self):
        missing = str(self.td / "no-such-arachne.exe")
        env = {"ARTBOARD_ARACHNE_CLI": missing, "ARACHNE_BIN": missing}
        r = run_py("preflight.py", env=env)
        items = None
        for line in r.stdout.splitlines():
            if line.strip().startswith('{"items"'):
                items = json.loads(line)["items"]
                break
        self.assertIsNotNone(items, r.stdout[:500])
        ar = [x for x in items if x["check"] == "Arachne 3D"]
        self.assertEqual(len(ar), 1, items)
        self.assertEqual(ar[0]["level"], "WARN")
        self.assertIn("three_studio.py", ar[0]["hint"])
        self.assertEqual([x for x in items if x["check"] == "Arachne 3D" and x["level"] == "FATAL"], [])


# --------------------------------------------------------------------------- #
# 2. 统一 CLI 自解释契约（含 check_gamut.py）
# --------------------------------------------------------------------------- #
class TestCliContractV228(unittest.TestCase):
    SCRIPTS = ["compose.py", "pixel.py", "shader_fx.py", "procedural_svg.py", "check_design.py",
               "check_overflow.py", "check_slop.py", "design_ledger.py", "arachne_bridge.py",
               "patch.py", "check_gamut.py"]

    def test_schema_and_example_for_all_core_scripts(self):
        for name in self.SCRIPTS:
            with self.subTest(script=name):
                r = run_py(name, "--schema")
                self.assertEqual(r.returncode, 0, f"{name} --schema: {r.stderr}")
                d = json_out(r)
                self.assertTrue(d["ok"]); self.assertEqual(d["kind"], "schema")
                self.assertEqual(d["script"], name)
                self.assertTrue(d["schema"])
                r = run_py(name, "--example")
                self.assertEqual(r.returncode, 0, f"{name} --example: {r.stderr}")
                e = json_out(r)
                self.assertTrue(e["ok"]); self.assertEqual(e["kind"], "example")
                self.assertTrue(e["example"])


# --------------------------------------------------------------------------- #
# 3. MCP compact 4 工具 + full 兼容
# --------------------------------------------------------------------------- #
class TestMcpCompactV228(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix="artboard_v228_mcp_"))
        self.addCleanup(shutil.rmtree, self.td, ignore_errors=True)

    def _send(self, messages, profile=None, argv=None):
        lines = "".join(json.dumps(m) + "\n" for m in messages)
        env = dict(os.environ, ARTBOARD_MCP_ROOT=str(self.td), ARTBOARD_MCP_NETWORK="0")
        env.pop("ARTBOARD_MCP_PROFILE", None)
        if profile:
            env["ARTBOARD_MCP_PROFILE"] = profile
        cmd = [sys.executable, "-I", "-B", str(MCP_SERVER), *(argv or [])]
        r = subprocess.run(cmd, input=lines.encode("utf-8"), env=env, capture_output=True, timeout=90)
        self.assertEqual(r.returncode, 0, r.stderr[:500])
        self.assertFalse(r.stderr, r.stderr[:500])
        return [json.loads(line) for line in r.stdout.decode("utf-8").splitlines() if line.strip()]

    @staticmethod
    def _req(i, method, **a):
        return dict(jsonrpc="2.0", id=i, method=method, params=a)

    def _call(self, i, _tool, **args):
        return self._req(i, "tools/call", name=_tool, arguments=args, _meta=MODERN)

    def test_full_default_profile_preserved(self):
        out = self._send([
            self._req(1, "initialize", protocolVersion="2024-11-05"),
            self._req(2, "tools/list", _meta=MODERN),
        ], profile="full")
        self.assertEqual(out[0]["result"]["serverInfo"], {"name": "artboard-mcp", "version": PRODUCT_VERSION})
        names = [t["name"] for t in out[1]["result"]["tools"]]
        self.assertEqual(len(names), 11)
        self.assertIn("artboard_export", names)
        self.assertNotIn("artboard_find", names)

    def test_compact_profile_four_aggregates_and_execute(self):
        for mode in ("env", "argv"):
            with self.subTest(mode=mode):
                msgs = [
                    self._req(1, "server/discover", _meta=MODERN),
                    self._req(2, "tools/list", _meta=MODERN),
                    self._call(3, "artboard_find", query="export"),
                    self._call(4, "artboard_info", name="artboard_export"),
                    self._call(5, "artboard_execute", tool="artboard_capabilities", arguments={}),
                    self._req(6, "tools/call", name="artboard_job", arguments={}, _meta=MODERN),
                    self._call(7, "artboard_execute", tool="no_such_tool", arguments={}),
                    self._call(8, "artboard_export", project="x", output="y.png"),
                ]
                if mode == "env":
                    out = self._send(msgs, profile="compact")
                else:
                    out = self._send(msgs, argv=["--profile", "compact"])
                self.assertEqual(out[0]["result"]["_meta"]["io.modelcontextprotocol/serverInfo"]["version"], PRODUCT_VERSION)
                tools = [t["name"] for t in out[1]["result"]["tools"]]
                self.assertEqual(tools, ["artboard_find", "artboard_info", "artboard_execute", "artboard_job"])
                find = json.loads(out[2]["result"]["content"][0]["text"])
                self.assertTrue(find["ok"]); self.assertEqual(find["total"], 11)
                self.assertIn("artboard_export", [t["name"] for t in find["tools"]])
                info = json.loads(out[3]["result"]["content"][0]["text"])
                self.assertTrue(info["ok"]); self.assertEqual(info["name"], "artboard_export")
                self.assertIn("inputSchema", info); self.assertTrue(info["description"])
                exe = json.loads(out[4]["result"]["content"][0]["text"])
                self.assertTrue(exe["ok"]); self.assertIn("bins", exe)
                self.assertTrue(exe.get("jobId")); self.assertIn("arachne", exe["bins"])
                job = json.loads(out[5]["result"]["content"][0]["text"])
                self.assertTrue(job["ok"]); self.assertGreaterEqual(job["count"], 1)
                self.assertIn("error", out[6])  # unknown underlying tool
                self.assertIn("error", out[7])  # compact mode does not expose raw tool directly


# --------------------------------------------------------------------------- #
# 4. patch.py：嵌套同名标签 / token / 冲突码 4 / 多步 undo
# --------------------------------------------------------------------------- #
class TestPatchEngineV228(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix="artboard_v228_patch_"))
        self.addCleanup(shutil.rmtree, self.td, ignore_errors=True)
        self.proj = self.td / "proj"
        (self.proj / "src").mkdir(parents=True)
        self.html = ('<!doctype html><html><head><style>:root { --primary: #111111; --accent: #222222; }'
                     '.alt { --primary: #111111; }</style></head><body>'
                     '<div data-ab-id="hero"><div class="inner">old<div>nested</div></div><p>keep</p></div>'
                     '<h2 data-ab-id="tail">尾</h2><img data-ab-id="logo" src="a.png">'
                     '<footer data-ab-id="foot">end</footer></body></html>')
        (self.proj / "src" / "index.html").write_text(self.html, encoding="utf-8")
        (self.proj / "project.json").write_text(json.dumps({"name": "demo", "revision": 0}, ensure_ascii=False),
                                                encoding="utf-8")

    def test_status_apply_conflict_and_multi_step_undo(self):
        r = run_py("patch.py", "status", "--project", self.proj)
        self.assertEqual(r.returncode, 0, r.stderr)
        st = json_out(r)
        self.assertEqual(st["revision"], 0)
        self.assertEqual(set(st["anchorIds"]), {"hero", "tail", "logo", "foot"})
        self.assertEqual(st["tokens"]["--primary"], "#111111")
        self.assertEqual(st["snapshotCount"], 0)

        # 1) 嵌套同名 div 完整替换 + CSS token（多出现次数一起替换）
        r = run_py("patch.py", "apply", "--project", self.proj, "--if-revision", "0",
                   "--replace-id", "hero", "--html", '<div data-ab-id="hero"><span>NEW</span></div>',
                   "--set-token", "primary=#2563eb", "--reason", "aesthetic_refinement")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["ok"]); self.assertEqual(d["revision"], 1)
        self.assertEqual(d["checkpoint"], ".artboard/checkpoints/rev_0000.json")
        html = (self.proj / "src" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<div data-ab-id="hero"><span>NEW</span></div>', html)
        self.assertNotIn("nested", html)  # 同名嵌套 div 的闭合必须正确配对，后续兄弟节点才不被误删
        self.assertIn("尾", html); self.assertIn("data-ab-id=\"foot\"", html)
        self.assertEqual(html.count("--primary: #2563eb"), 2)
        self.assertTrue((self.proj / ".artboard" / "checkpoints" / "rev_0000.json").is_file())
        self.assertEqual(json.loads((self.proj / "project.json").read_text(encoding="utf-8"))["revision"], 1)

        # 2) 乐观锁冲突：退出码 4 + REVISION_CONFLICT(expected/actual)，且不写文件
        before = (self.proj / "src" / "index.html").read_text(encoding="utf-8")
        r = run_py("patch.py", "apply", "--project", self.proj, "--if-revision", "0",
                   "--replace-id", "tail", "--text", "X")
        self.assertEqual(r.returncode, 4, (r.stdout, r.stderr))
        c = json_out(r)
        self.assertFalse(c["ok"]); self.assertEqual(c["error"], "REVISION_CONFLICT")
        self.assertEqual(c["expected"], 0); self.assertEqual(c["actual"], 1)
        self.assertEqual((self.proj / "src" / "index.html").read_text(encoding="utf-8"), before)

        # 3) --text 仅替换内文（外层标签保留、转义）+ --html-file
        r = run_py("patch.py", "apply", "--project", self.proj, "--if-revision", "1",
                   "--replace-id", "tail", "--text", "<新>")
        self.assertEqual(r.returncode, 0, r.stderr)
        d2 = json_out(r); self.assertEqual(d2["revision"], 2)
        html2 = (self.proj / "src" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<h2 data-ab-id="tail">&lt;新&gt;</h2>', html2)
        self.assertIn('<div data-ab-id="hero"><span>NEW</span></div>', html2)

        # 4) 多步 undo（2 步）确定性回滚到 rev 0 原文与 project.json
        r = run_py("patch.py", "undo", "--project", self.proj, "--steps", "2", "--if-revision", "2")
        self.assertEqual(r.returncode, 0, r.stderr)
        u = json_out(r)
        self.assertTrue(u["ok"]); self.assertEqual(u["revision"], 3); self.assertEqual(u["restoredRevision"], 0); self.assertEqual(u["steps"], 2)
        self.assertEqual((self.proj / "src" / "index.html").read_text(encoding="utf-8"), self.html)
        pj = json.loads((self.proj / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(pj, {"name": "demo", "revision": 3})

    def test_html_file_and_notify_failure_nonblocking(self):
        snip = self.td / "snip.html"
        snip.write_text('<img data-ab-id="logo" src="b.png">', encoding="utf-8")
        r = run_py("patch.py", "apply", "--project", self.proj, "--replace-id", "logo",
                   "--html-file", snip, "--notify-review", "http://127.0.0.1:1/api/agent-event")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["ok"])
        self.assertTrue(d["notify"]["attempted"]); self.assertFalse(d["notify"]["ok"])
        html = (self.proj / "src" / "index.html").read_text(encoding="utf-8")
        self.assertIn('src="b.png"', html)


# --------------------------------------------------------------------------- #
# 5. procedural_svg.py 4 个新原语 + --spec + 确定性（旧 9 种兼容）
# --------------------------------------------------------------------------- #
class TestProceduralSvgV228(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix="artboard_v228_svg_"))
        self.addCleanup(shutil.rmtree, self.td, ignore_errors=True)
        self.legacy = {"ink-mist", "mountains", "seal-grain", "halftone", "riso-grain",
                       "paper-torn", "flow-field", "topo-contour", "bauhaus-geo"}
        self.new = {"ticks", "grid", "array", "waveform"}

    def _run_svg(self, name, spec, out, extra=()):
        spec_arg = spec if isinstance(spec, str) else json.dumps(spec, ensure_ascii=False)
        r = run_py("procedural_svg.py", name, "--spec", spec_arg,
                   "--width", "900", "--height", "900", "--out", out, *extra)
        self.assertEqual(r.returncode, 0, f"{name} {spec}: {r.stdout} {r.stderr}")
        d = json_out(r)
        self.assertTrue(d["ok"]); self.assertEqual(d["pattern"], name)
        text = Path(out).read_text(encoding="utf-8")
        root = ET.fromstring(text)
        self.assertTrue(root.tag.endswith("svg"))
        return d, text

    def test_list_and_legacy_backward_compat(self):
        r = run_py("procedural_svg.py", "--list")
        self.assertEqual(r.returncode, 0, r.stderr)
        pats = json_out(r)["patterns"]
        self.assertTrue(self.legacy.issubset(set(pats.keys())))
        self.assertTrue(self.new.issubset(set(pats.keys())))
        self.assertEqual(len(pats), 13)
        for name in ("halftone", "bauhaus-geo"):
            out = self.td / f"legacy_{name}.svg"
            r = run_py("procedural_svg.py", name, "--seed", "3", "--width", "400", "--height", "400", "--out", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(json_out(r)["ok"])
            self.assertIn('data-kind="procedural"', out.read_text(encoding="utf-8"))

    def test_ticks_grid_array_waveform(self):
        cases = [
            ("ticks", {"mode": "radial", "count": 24, "major_every": 6, "minor_len": 8, "major_len": 20,
                       "start_deg": 0, "end_deg": 360, "radius": 300, "labels": True,
                       "stroke": "#223344", "stroke_width": 2, "font_size": 16}, 24),
            ("ticks", {"mode": "linear", "count": 11, "major_every": 5, "minor_len": 6, "major_len": 18,
                       "labels": ["A", "B", "C"], "font_size": 14}, 11),
            ("grid", {"cols": 10, "rows": 6, "subdivisions": 3, "crosshair": True, "cross_size": 5,
                      "border": True, "coords": True, "stroke": "#0f0f0f", "opacity": 0.3}, None),
            ("array", {"mode": "polar", "shape": "diamond", "count": 18, "radius": 260, "size": 20,
                       "rotate_tangent": True, "scale_ramp": True, "opacity_ramp": True,
                       "color": "#ff5500"}, 18),
            ("array", {"mode": "linear", "shape": "circle", "count": 9, "cols": 3, "size": 16,
                       "rotate_tangent": False, "scale_ramp": False, "opacity_ramp": True}, 9),
            ("array", {"mode": "linear", "shape": "rect", "count": 6}, 6),
            ("array", {"mode": "linear", "shape": "line", "count": 6}, 6),
            ("array", {"mode": "linear", "shape": "cross", "count": 6}, 6),
            ("waveform", {"mode": "sine", "freq": 3, "mod_freq": 1, "amp": 0.3, "samples": 120,
                          "phase": 20, "stroke": "#cc3366", "stroke_width": 2.5, "fill_under": True}, None),
            ("waveform", {"mode": "am", "freq": 4, "mod_freq": 1.5, "samples": 100}, None),
            ("waveform", {"mode": "harmonic", "freq": 2, "harmonics": 5, "samples": 140, "fill_under": True}, None),
            ("waveform", {"mode": "bars", "freq": 5, "mod_freq": 2, "samples": 40}, None),
        ]
        for i, (name, spec, count_items) in enumerate(cases):
            with self.subTest(name=name, mode=spec.get("mode")):
                out = self.td / f"case_{i}_{name}.svg"
                d, text = self._run_svg(name, spec, out)
                if count_items is not None:
                    self.assertEqual(text.count('data-role="tick"') if name == "ticks"
                                     else text.count('data-role="array-item"'), count_items, name)
                if name == "grid":
                    self.assertIn('data-role="grid-major"', text)
                    self.assertIn('data-role="crosshair"', text)
                    self.assertIn('data-role="grid-border"', text)
                    self.assertIn('data-role="coord"', text)
                if name == "waveform":
                    if spec["mode"] == "bars":
                        self.assertEqual(text.count('data-role="bar"'), spec["samples"])
                    else:
                        self.assertIn('data-role="waveform"', text)
                        if spec.get("fill_under"):
                            self.assertIn('data-role="waveform-fill"', text)
                # 同 spec 同 seed 确定性
                out2 = self.td / f"case_{i}_{name}_again.svg"
                self._run_svg(name, spec, out2)
                self.assertEqual(out.read_bytes(), out2.read_bytes(), f"{name} 同 spec 应逐字节一致")

    def test_spec_file_merge_cli_override_and_errors(self):
        spec_file = self.td / "spec.json"
        spec_file.write_text(json.dumps({"pattern": "grid",
                                         "params": {"cols": 4, "rows": 3, "stroke": "#111111"}}),
                             encoding="utf-8")
        out = self.td / "grid_override.svg"
        r = run_py("procedural_svg.py", "--spec", spec_file, "--cols", "7", "--width", "800",
                   "--height", "600", "--out", out, "--brief")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["ok"]); self.assertTrue(d.get("spec_applied"))
        text = out.read_text(encoding="utf-8")
        self.assertIn('width="800" height="600"', text)
        # cols CLI 显式覆盖 spec 的 4 → 7 个主格 ⇒ 8 条主垂直线 + 4 条主水平线 = 12
        self.assertEqual(text.count('data-role="grid-major"'), 12)

        # 非法 spec / 非法 mode / 非法 shape 均返回单行 JSON 错误
        for args, code in ((["ticks", "--spec", "{oops"], "BAD_SPEC"),
                           (["array", "--spec", '{"mode":"zzz"}'], "BAD_SPEC"),
                           (["array", "--spec", '{"shape":"triangle"}'], "BAD_SPEC")):
            r = run_py("procedural_svg.py", *args, "--out", self.td / "bad.svg")
            self.assertEqual(r.returncode, 1, (args, r.stdout, r.stderr))
            e = json_out(r)
            self.assertFalse(e["ok"]); self.assertEqual(e["error"], code)


# --------------------------------------------------------------------------- #
# 6. 审阅台 SSE + agent-event + agent-action keep & undo
# --------------------------------------------------------------------------- #
class TestReviewStationV228(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix="artboard_v228_review_"))
        self.addCleanup(shutil.rmtree, self.td, ignore_errors=True)
        self.proj = self.td / "proj"
        (self.proj / "src").mkdir(parents=True)
        (self.proj / "src" / "index.html").write_text(
            '<!doctype html><html><body><div data-ab-id="hero">OLD</div>'
            '<div data-ab-id="tail">尾旧</div></body></html>', encoding="utf-8")
        (self.proj / "project.json").write_text('{"revision":0}', encoding="utf-8")
        # 预置 revision 1（生成 rev_0000 检查点）
        r = run_py("patch.py", "apply", "--project", self.proj, "--if-revision", "0",
                   "--replace-id", "hero", "--text", "NEW", "--brief")
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
        self.port = free_port()
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        self.srv = subprocess.Popen(
            [sys.executable, str(REVIEW_SERVER), "--root", str(self.proj), "--port", str(self.port), "--no-open"],
            cwd=str(self.proj), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        self.conn = None
        try:
            for _ in range(100):
                time.sleep(0.1)
                try:
                    with urllib.request.urlopen(
                            f"http://127.0.0.1:{self.port}/review_server.py?action=ping", timeout=1) as rr:
                        if json.load(rr).get("ok"):
                            break
                except Exception:
                    continue
            else:
                self.fail("review_server 未在超时内启动")

            self.conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
            self.conn.request("GET", "/api/events")
            self.resp = self.conn.getresponse()
            self.assertEqual(self.resp.status, 200)
            self.assertIn("text/event-stream", self.resp.getheader("Content-Type", ""))
            self.assertIn("no-cache", self.resp.getheader("Cache-Control", ""))
            first = self.resp.fp.readline().decode("utf-8")
            self.assertEqual(first.strip(), ": connected")
            self.resp.fp.readline()  # connected 后的空行
        except Exception:
            self._stop_server()
            raise

    def _stop_server(self):
        if getattr(self, "conn", None):
            try:
                if getattr(self, "resp", None):
                    self.resp.close()
                self.conn.close()
            except Exception:
                pass
            self.conn = None
        if getattr(self, "srv", None):
            self.srv.terminate()
            try:
                self.srv.wait(timeout=5)
            except Exception:
                self.srv.kill()

    def tearDown(self):
        self._stop_server()

    def _read_event(self):
        while True:
            block = []
            while True:
                raw = self.resp.fp.readline()
                if not raw:
                    return None, None
                line = raw.decode("utf-8").rstrip("\r\n")
                if line == "":
                    break
                block.append(line)
            ev, data = None, None
            for line in block:
                if line.startswith("event:"):
                    ev = line.split(":", 1)[1].strip()
                elif line.startswith("data:"):
                    data = line.split(":", 1)[1].strip()
            if data is not None:
                return ev, json.loads(data)
            # 注释行（: keepalive）忽略继续读

    def _post(self, path, payload, timeout=15):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)

    def test_sse_broadcast_keep_notify_undo_and_cleanup(self):
        # agent-event → 补齐 ts/event_id 并广播到 SSE
        payload = {"project": str(self.proj), "target_id": "hero", "action": "apply", "revision": 1,
                   "summary": "更新了 hero 标题", "diff_summary": "replace-id=hero"}
        res = self._post("/api/agent-event", payload)
        self.assertTrue(res["ok"]); self.assertEqual(res["subscribers"], 1)
        ev = res["event"]
        self.assertTrue(ev.get("event_id")); self.assertTrue(ev.get("ts"))
        for k in ("project", "target_id", "action", "revision", "summary", "diff_summary"):
            self.assertIn(k, ev)
        event, data = self._read_event()
        self.assertEqual(event, "agent")
        self.assertEqual(data["event_id"], ev["event_id"])
        self.assertEqual(data["target_id"], "hero")
        self.assertEqual(data["summary"], "更新了 hero 标题")
        self.assertEqual(data["revision"], 1)

        # Keep：广播确认事件返回 ok true
        keep = self._post("/api/agent-action", {"action": "keep", "project": str(self.proj),
                                                "event_id": ev["event_id"]})
        self.assertTrue(keep["ok"]); self.assertEqual(keep["action"], "keep")
        self.assertEqual(keep["event"]["action"], "keep")
        event_k, data_k = self._read_event()
        self.assertEqual(event_k, "agent"); self.assertEqual(data_k["action"], "keep")

        # patch.py --notify-review 基址自动补 /api/agent-event，字段结构一致
        r = run_py("patch.py", "apply", "--project", self.proj, "--if-revision", "1",
                   "--replace-id", "tail", "--text", "新尾", "--reason", "gate_failure_rework",
                   "--notify-review", f"http://127.0.0.1:{self.port}", "--brief")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json_out(r)
        self.assertTrue(d["notify"]["ok"], d)
        self.assertEqual(d["revision"], 2)
        event_p, data_p = self._read_event()
        self.assertEqual(event_p, "agent")
        for k in ("project", "target_id", "action", "revision", "summary", "diff_summary", "ts", "event_id"):
            self.assertIn(k, data_p)
        self.assertEqual(data_p["action"], "apply"); self.assertEqual(data_p["target_id"], "tail")
        self.assertEqual(data_p["revision"], 2)
        self.assertEqual(set(data_p.keys()), {"project", "target_id", "action", "revision",
                                              "summary", "diff_summary", "ts", "event_id"})

        # Undo（不传 project 默认审阅台当前项目）：调用 patch.py undo 并广播回滚事件
        undo = self._post("/api/agent-action", {"action": "undo", "steps": 1,
                                                "event_id": ev["event_id"]})
        self.assertTrue(undo["ok"], undo)
        self.assertEqual(undo["action"], "undo")
        self.assertEqual(undo["receipt"]["revision"], 3)
        self.assertEqual(undo["receipt"]["restoredRevision"], 1)
        self.assertEqual(undo["receipt"]["previousRevision"], 2)
        self.assertEqual(undo["event"]["action"], "undo")
        self.assertEqual(undo["event"]["revision"], 3)
        event_u, data_u = self._read_event()
        self.assertEqual(event_u, "agent"); self.assertEqual(data_u["action"], "undo")
        self.assertEqual(data_u["revision"], 3)
        pj = json.loads((self.proj / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(pj["revision"], 3)
        html = (self.proj / "src" / "index.html").read_text(encoding="utf-8")
        self.assertIn("<div data-ab-id=\"hero\">NEW</div>", html)
        self.assertIn("<div data-ab-id=\"tail\">尾旧</div>", html)

        # 断开 SSE 后订阅者自动清理
        self.resp.close(); self.conn.close(); self.conn = None
        n = None
        for _ in range(20):
            time.sleep(0.2)
            res = self._post("/api/agent-event", {"project": str(self.proj), "target_id": "x",
                                                  "action": "apply", "revision": 1,
                                                  "summary": "cleanup", "diff_summary": ""})
            n = res["subscribers"]
            if n == 0:
                break
        self.assertEqual(n, 0)

    def test_agent_action_bad_request(self):
        # 注意：SSE 已在 setUp 建立连接；此用例独立验证错误响应
        try:
            self._post("/api/agent-action", {"action": "explode"})
            self.fail("bad action must fail")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)
            body = json.loads(e.read().decode("utf-8"))
            self.assertFalse(body["ok"]); self.assertEqual(body["error"], "BAD_ACTION")


# --------------------------------------------------------------------------- #
# 7. design_ledger.py SET trace / trace-summary
# --------------------------------------------------------------------------- #
class TestDesignLedgerTraceV228(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix="artboard_v228_trace_"))
        self.addCleanup(shutil.rmtree, self.td, ignore_errors=True)
        self.trace = str(self.td / "trace.jsonl")

    def _trace(self, *args):
        r = run_py("design_ledger.py", "trace", "--trace-file", self.trace, *args)
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
        return json_out(r)

    def test_trace_append_fields_and_summary(self):
        r1 = self._trace("--project", "p1", "--revision", "1", "--step", "1", "--tool", "quick_render.py",
                         "--category", "initial_build", "--passed", "--duration-ms", "500", "--note", "首稿")
        r2 = self._trace("--project", "p1", "--revision", "1", "--tool", "check_overflow.py",
                         "--category", "gate_failure_rework", "--gate", "overflow",
                         "--passed", "false", "--duration-ms", "800", "--note", "标题溢出")
        r3 = self._trace("--project", "p1", "--revision", "2", "--tool", "quick_render.py",
                         "--category", "aesthetic_refinement", "--passed", "true", "--duration-ms", "700")
        r4 = self._trace("--project", "p2", "--tool", "export.py", "--category", "export",
                         "--passed", "true", "--duration-ms", "300")
        self.assertEqual(r2["entry"]["step"], 2)  # 缺省 step 自动递增
        self.assertEqual(r3["entry"]["step"], 3)
        self.assertEqual(r4["entry"]["step"], 1)  # 按 project 分别计数
        rows = [json.loads(x) for x in Path(self.trace).read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertEqual(set(row.keys()), {"ts", "project", "revision", "step", "tool",
                                               "category", "gate", "passed", "duration_ms", "note"})
        self.assertFalse(rows[1]["passed"]); self.assertTrue(rows[0]["passed"])
        self.assertEqual(rows[1]["gate"], "overflow")

        r = run_py("design_ledger.py", "trace-summary", "--trace-file", self.trace)
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json_out(r)
        self.assertTrue(s["ok"])
        self.assertEqual(s["total_steps"], 4)
        self.assertEqual(s["gate_failure_rework_count"], 1)
        self.assertEqual(s["gate_failure_rework_pct"], 25.0)
        self.assertEqual(s["aesthetic_refinement_count"], 1)
        self.assertEqual(s["aesthetic_refinement_pct"], 25.0)
        self.assertEqual(s["categories"]["initial_build"]["count"], 1)
        self.assertEqual(s["categories"]["export"]["count"], 1)
        self.assertEqual(s["total_duration_ms"], 2300.0)
        self.assertEqual(s["avg_duration_ms"], 575.0)
        self.assertEqual(s["gate_failures"], {"overflow": 1})
        self.assertEqual(s["failed_steps"], 1)

        # --brief 仍为合法 JSON 且保留关键统计
        rb = run_py("design_ledger.py", "trace-summary", "--trace-file", self.trace, "--brief")
        self.assertEqual(rb.returncode, 0, rb.stderr)
        sb = json_out(rb)
        self.assertTrue(sb["ok"]); self.assertEqual(sb["total_steps"], 4)
        self.assertEqual(sb["gate_failure_rework_count"], 1)

        # --project 过滤
        rp = run_py("design_ledger.py", "trace-summary", "--trace-file", self.trace, "--project", "p1")
        self.assertEqual(json_out(rp)["total_steps"], 3)

        # 非法 category 拒绝且不落盘
        rbad = run_py("design_ledger.py", "trace", "--trace-file", self.trace,
                      "--project", "p1", "--category", "nonsense")
        self.assertEqual(rbad.returncode, 1)
        self.assertEqual(json_out(rbad)["error"], "BAD_CATEGORY")
        self.assertEqual(len(Path(self.trace).read_text(encoding="utf-8").splitlines()), 4)


# --------------------------------------------------------------------------- #
# 8. check_gamut.py 色域检测 / 打印检查 / 通道导出
# --------------------------------------------------------------------------- #
class TestCheckGamutV228(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp(prefix="artboard_v228_gamut_"))
        self.addCleanup(shutil.rmtree, self.td, ignore_errors=True)

    def _run(self, path, *args):
        r = run_py("check_gamut.py", path, *args)
        return r, (json_out(r) if r.stdout.strip() else {})

    def test_rgb_stats_print_check_and_channel_export(self):
        arr = np.zeros((100, 100, 3), dtype=np.uint8)
        arr[:50, :50] = [255, 0, 0]      # 红（饱和度 1）
        arr[:50, 50:] = [255, 255, 255]  # 白
        arr[50:, :50] = [128, 128, 128]  # 灰
        arr[50:, 50:] = [0, 255, 0]      # 绿（饱和度 1）
        p = self.td / "rgb.png"
        Image.fromarray(arr, "RGB").save(p)
        outdir = self.td / "channels"
        r, d = self._run(p, "--print-check", "--export-channels", outdir)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(d["ok"]); self.assertEqual(d["mode"], "RGB")
        self.assertEqual((d["width"], d["height"]), (100, 100))
        self.assertEqual(list(d["channels"]), ["R", "G", "B"])
        R = d["channels"]["R"]
        self.assertEqual((R["min"], R["max"]), (0, 255))
        self.assertAlmostEqual(R["mean"], 159.5, places=2)
        self.assertGreater(R["std"], 50)
        self.assertAlmostEqual(R["clipped_low_pct"], 25.0, places=2)
        self.assertAlmostEqual(R["clipped_high_pct"], 50.0, places=2)
        self.assertAlmostEqual(d["channels"]["B"]["clipped_low_pct"], 50.0, places=2)
        pc = d["print_check"]
        self.assertAlmostEqual(pc["risk_ratio_pct"], 50.0, places=1)
        self.assertAlmostEqual(pc["high_saturation_pct"], 50.0, places=1)
        self.assertEqual(pc["total_pixels"], 10000)
        self.assertEqual(pc["risk_pixels"], 5000)
        self.assertEqual(sorted(d["exported_channels"]),
                         ["channel_B.png", "channel_G.png", "channel_L.png", "channel_R.png"])
        for fn in d["exported_channels"]:
            fp = outdir / fn
            self.assertTrue(fp.is_file(), fp)
            with Image.open(fp) as im:
                self.assertEqual(im.mode, "L")
                self.assertEqual(im.size, (100, 100))

        # --brief 精简输出仍含关键诊断字段
        r, db = self._run(p, "--print-check", "--brief")
        self.assertTrue(db["ok"]); self.assertIn("channels", db); self.assertIn("print_check", db)

    def test_rgba_icc_colorspace_and_alpha_export(self):
        arr = np.zeros((80, 60, 4), dtype=np.uint8)
        arr[..., :3] = [200, 120, 40]
        arr[..., 3] = 128
        p = self.td / "rgba.png"
        Image.fromarray(arr, "RGBA").save(p, icc_profile=b"fake icc Display P3 profile")
        r, d = self._run(p, "--export-channels", self.td / "rgba_ch")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d["mode"], "RGBA")
        self.assertTrue(d["has_alpha"])
        self.assertIn("A", d["channels"])
        self.assertEqual(d["channels"]["A"]["min"], 128)
        self.assertEqual(d["channels"]["A"]["max"], 128)
        self.assertTrue(d["icc"]["present"]); self.assertFalse(d["icc"]["is_srgb"])
        self.assertEqual(d["icc"]["color_space"], "Display P3")
        self.assertTrue(any("Display P3" in w or "非 sRGB" in w for w in d["warnings"]))
        self.assertIn("channel_A.png", d["exported_channels"])
        self.assertTrue((self.td / "rgba_ch" / "channel_A.png").is_file())

    def test_gray_cmyk_and_missing_input(self):
        # 灰度 L
        pg = self.td / "gray.png"
        Image.fromarray(np.full((40, 50), 200, dtype=np.uint8), "L").save(pg)
        r, d = self._run(pg, "--export-channels", self.td / "gray_ch")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d["mode"], "L"); self.assertEqual(list(d["channels"]), ["L"])
        self.assertEqual(d["channels"]["L"]["min"], 200); self.assertEqual(d["channels"]["L"]["max"], 200)
        self.assertEqual(d["exported_channels"], ["channel_L.png"])
        self.assertEqual(sorted(os.listdir(self.td / "gray_ch")), ["channel_L.png"])

        # CMYK + 非 sRGB ICC
        pc = self.td / "cmyk.jpg"
        Image.fromarray(np.full((40, 40, 4), 100, dtype=np.uint8), "CMYK").save(
            pc, icc_profile=b"Adobe RGB (1998) profile")
        r, d = self._run(pc)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d["mode"], "CMYK")
        self.assertTrue(d["icc"]["present"]); self.assertFalse(d["icc"]["is_srgb"])
        self.assertEqual(d["icc"]["color_space"], "AdobeRGB")
        self.assertTrue(any("非 sRGB" in w or "Adobe" in w for w in d["warnings"]))
        for ch in ("R", "G", "B"):
            self.assertIn(ch, d["channels"])

        # 缺失文件
        r = run_py("check_gamut.py", self.td / "missing.png")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json_out(r)["error"], "INPUT_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
