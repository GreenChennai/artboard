#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Artboard V2.3.1 / S2 验收测试：统一保存、撤销、冲突保护、双窗口隔离与批注协议。

全部场景在临时隔离目录 + 真实 HTTP 临时端口实跑：
  1. 双窗口 A/B 切换与并发防串写（B 目录逐字节不变）
  2. 同稿冲突 409（base_revision 过期，不覆盖客户端 1 内容）
  3. 外部改文件冲突 409（source_digest 过期，不覆盖外部修改）
  4. 连续两次保存 0→1→2 + operation_id 幂等重放 + 服务重启后撤销生成 rev3 回到 rev1 内容
  5. 渲染失败分离（源稿已保存，成品未更新，不回滚/不虚报）
  6. 断写 WAL 恢复 + 无法识别的旧历史只读备份不丢原稿
  7. 批注全链路反例：显式空数组清空、缺字段 400、CLI resolve 后旧页 base_version 409、
     换稿 render_revision 变更旧未解决批注自动 needs_review
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
STUDIO_SERVER = ROOT / "tools" / "studio" / "studio_server.py"
ANNOTATIONS_CLI = ROOT / "scripts" / "annotations.py"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

A_HTML = (
    '<!doctype html><html><head><style>:root { --accent: #112233; }</style></head>'
    '<body><div data-ab-id="hero">A-OLD</div><div data-ab-id="sub">sub</div></body></html>'
)
B_HTML = (
    '<!doctype html><html><head><style>:root { --accent: #445566; }</style></head>'
    '<body><div data-ab-id="hero">B-ORIGINAL</div><div data-ab-id="sub">b-sub</div></body></html>'
)
ORIGINAL_HTML = '<!doctype html><html><body><h1 data-ab-id="hero">ORIGINAL_DRAFT</h1></body></html>'
CURRENT_HTML = '<!doctype html><html><body><h1 data-ab-id="hero">CURRENT_DRAFT</h1></body></html>'


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot_dir(root: Path) -> dict[str, list]:
    files: dict[str, list] = {}
    for current, dirs, fnames in os.walk(root):
        dirs.sort()
        for fn in sorted(fnames):
            p = Path(current) / fn
            rel = p.relative_to(root).as_posix()
            files[rel] = [p.stat().st_size, sha256_file(p)]
    return files


def req_json(url: str, method: str = "GET", body: dict | None = None, timeout: float = 30.0):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except Exception:
                return resp.status, {"raw": raw}
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                return exc.code, json.loads(raw)
            except Exception:
                return exc.code, {"raw": raw}
        finally:
            exc.close()


class IsolatedStudio:
    """临时隔离工作区 + 真实 studio_server.py 子进程（临时空闲端口/索引/缩略图缓存）。"""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.projects_dir = tmp / "projects"
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.workspace = self.projects_dir
        self.archive = tmp / "archive"
        self.archive.mkdir(parents=True, exist_ok=True)
        self.index = tmp / "state" / "index.json"
        self.thumbs = tmp / "state" / "thumbs"
        self.projects: dict[str, dict] = {}
        self.proc: subprocess.Popen | None = None
        self.port = 0
        self.base_url = ""

    def add_project(self, key: str, project_id: str, html: str, *,
                    export_as_file: bool = False, revision: int = 0,
                    extra_pj: dict | None = None) -> dict:
        pdir = self.projects_dir / f"proj_{key}"
        (pdir / "src").mkdir(parents=True, exist_ok=True)
        html_path = pdir / "src" / "index.html"
        html_path.write_text(html, encoding="utf-8")
        pj = {"title": f"Project {key.upper()}", "width": 640, "height": 480,
              "project_id": project_id}
        if revision:
            pj["revision"] = revision
        if extra_pj:
            pj.update(extra_pj)
        (pdir / "project.json").write_text(
            json.dumps(pj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if export_as_file:
            (pdir / "export").write_text("BLOCKED-BY-TEST", encoding="utf-8")
        else:
            (pdir / "export").mkdir(exist_ok=True)
        info = {"key": key, "dir": pdir, "pid": project_id, "html": html_path,
                "pj": pdir / "project.json"}
        self.projects[key] = info
        return info

    def start(self, root_key: str = "a") -> dict:
        self.port = free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        env = dict(os.environ)
        env.update({
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        })
        root_dir = self.projects[root_key]["dir"]
        self.proc = subprocess.Popen(
            [
                sys.executable, "-X", "utf8", "-B", str(STUDIO_SERVER),
                "--root", str(root_dir),
                "--workspace", str(self.workspace),
                "--archive", str(self.archive),
                "--port", str(self.port),
                "--review-port", "0",
                "--no-review-station",
                "--index-path", str(self.index),
                "--thumb-cache", str(self.thumbs),
                "--no-open",
            ],
            cwd=str(root_dir),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
            creationflags=CREATE_NO_WINDOW,
        )
        deadline = time.time() + 25.0
        last_err = ""
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise AssertionError(f"studio server 提前退出 rc={self.proc.returncode}")
            try:
                st, health = req_json(self.base_url + "/api/health", timeout=1.5)
                if st == 200 and health.get("ok"):
                    return health
            except Exception as exc:  # noqa: BLE001
                last_err = f"{type(exc).__name__}: {exc}"
            time.sleep(0.15)
        raise AssertionError(f"studio server 未就绪: {last_err}")

    def stop(self) -> None:
        proc = self.proc
        self.proc = None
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

    def restart(self, root_key: str = "a") -> dict:
        self.stop()
        return self.start(root_key)

    def status(self, key: str, entry_html: str = "src/index.html") -> tuple[int, dict]:
        p = self.projects[key]
        q = urllib.parse.urlencode({"project_id": p["pid"], "entry_html": entry_html})
        return req_json(f"{self.base_url}/api/patch/status?{q}")

    def apply(self, key: str, ops: list, op_id: str, *, base_revision=None,
              source_digest=None, entry_html: str = "src/index.html",
              extra: dict | None = None, method: str = "POST", path: str = "/api/patch/apply"):
        p = self.projects[key]
        body = {
            "project_id": p["pid"],
            "entry_html": entry_html,
            "base_revision": base_revision,
            "source_digest": source_digest,
            "operation_id": op_id,
            "ops": ops,
        }
        if extra:
            body.update(extra)
        return req_json(self.base_url + path, method, body)


def run_annotations_cli(args: list[str]) -> tuple[int, str, str]:
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "-B", str(ANNOTATIONS_CLI), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, timeout=30,
    )
    return proc.returncode, proc.stdout, proc.stderr


class TestS2SaveUndoAnnotations(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="artboard_s2_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    # 1 ─────────────────────────────────────────────────────────────
    def test_01_dual_window_ab_isolation_and_concurrent_writes(self) -> None:
        h = IsolatedStudio(self.tmp)
        a = h.add_project("a", "proj_111111111111", A_HTML)
        b = h.add_project("b", "proj_222222222222", B_HTML)
        h.start("a")
        self.addCleanup(h.stop)

        st, st_a = h.status("a")
        self.assertEqual(st, 200, st_a)
        self.assertEqual(st_a["revision"], 0)
        self.assertEqual(len(st_a["source_digest"]), 64)

        # 窗口 2 把 Studio 全局激活切到项目 B
        st, sel = req_json(h.base_url + "/api/projects/select", "POST",
                           {"project_id": b["pid"]})
        self.assertEqual(st, 200, sel)
        self.assertTrue(sel["ok"])
        self.assertEqual(Path(sel["root"]).resolve(), b["dir"].resolve())
        st, info = req_json(h.base_url + "/api/info")
        self.assertEqual(st, 200)
        self.assertEqual(Path(info["root"]).resolve(), b["dir"].resolve())

        b_before = snapshot_dir(b["dir"])

        # 窗口 1 仍提交 A 的保存（显式带 A 的 project_id + 切换前读取的 rev/digest）
        st, res = h.apply(
            "a",
            [{"op": "replace_anchor", "anchor_id": "hero", "mode": "text",
              "value": "A-WINDOW1-NEW"}],
            "win1-save-a",
            base_revision=st_a["revision"],
            source_digest=st_a["source_digest"],
        )
        self.assertEqual(st, 200, res)
        self.assertTrue(res["ok"])
        self.assertTrue(res["saved"])
        self.assertEqual(res["revision"], 1)
        self.assertEqual(res["project_id"], a["pid"])
        self.assertIn("A-WINDOW1-NEW", a["html"].read_text(encoding="utf-8"))
        self.assertNotIn("B-ORIGINAL", a["html"].read_text(encoding="utf-8"))
        self.assertEqual(json.loads(a["pj"].read_text(encoding="utf-8"))["revision"], 1)
        self.assertEqual(snapshot_dir(b["dir"]), b_before, "写 A 不得触碰 B 的任何字节")

        # 窗口 1 以 A 的 project_id 写批注，仍只落到 A
        st, ann_res = req_json(h.base_url + "/api/annotations/upsert", "POST", {
            "project_id": a["pid"],
            "annotation": {
                "id": "ann_a_window1", "kind": "pin", "point": [0.25, 0.35],
                "artifact_id": "art_a", "render_revision": 1,
                "image_width": 640, "image_height": 480,
                "element_id": "hero", "note": "A 窗口批注",
            },
        })
        self.assertEqual(st, 200, ann_res)
        self.assertEqual(ann_res["annotation"]["project_id"], a["pid"])
        self.assertTrue((a["dir"] / "review" / "annotations.json").is_file())
        self.assertFalse((b["dir"] / "review" / "annotations.json").exists())
        self.assertEqual(snapshot_dir(b["dir"]), b_before, "批注写 A 不得触碰 B")

        # 并发：A 与 B 各自带自身 project_id 同时保存，互不串写
        _, st_a2 = h.status("a")
        _, st_b0 = h.status("b")
        results: dict[str, tuple[int, dict]] = {}

        def _do(key: str, state: dict, op: str, val: str) -> None:
            results[key] = h.apply(
                key,
                [{"op": "replace_anchor", "anchor_id": "sub", "mode": "text", "value": val}],
                op, base_revision=state["revision"], source_digest=state["source_digest"],
            )

        t1 = threading.Thread(target=_do, args=("a", st_a2, "concurrent-a", "A-CONCURRENT"))
        t2 = threading.Thread(target=_do, args=("b", st_b0, "concurrent-b", "B-CONCURRENT"))
        t1.start(); t2.start(); t1.join(timeout=30); t2.join(timeout=30)
        self.assertFalse(t1.is_alive() or t2.is_alive())
        for key, expected_rev in (("a", 2), ("b", 1)):
            code, payload = results[key]
            self.assertEqual(code, 200, payload)
            self.assertEqual(payload["revision"], expected_rev)
            self.assertEqual(payload["project_id"], h.projects[key]["pid"])
        html_a = a["html"].read_text(encoding="utf-8")
        html_b = b["html"].read_text(encoding="utf-8")
        self.assertIn("A-WINDOW1-NEW", html_a)
        self.assertIn("A-CONCURRENT", html_a)
        self.assertNotIn("B-CONCURRENT", html_a)
        self.assertNotIn("A-WINDOW1-NEW", html_b)
        self.assertIn("B-ORIGINAL", html_b)
        self.assertIn("B-CONCURRENT", html_b)

    # 2 ─────────────────────────────────────────────────────────────
    def test_02_same_draft_revision_conflict_409(self) -> None:
        h = IsolatedStudio(self.tmp)
        a = h.add_project("a", "proj_111111111111", A_HTML)
        h.start("a")
        self.addCleanup(h.stop)

        _, st0 = h.status("a")
        st, r1 = h.apply(
            "a", [{"op": "replace_anchor", "anchor_id": "hero", "mode": "text", "value": "REV1"}],
            "setup-rev1", base_revision=0, source_digest=st0["source_digest"])
        self.assertEqual(st, 200, r1)
        self.assertEqual(r1["revision"], 1)

        # 两个客户端同时读取 rev=1 与 source_digest
        _, shared = h.status("a")
        self.assertEqual(shared["revision"], 1)
        digest1 = shared["source_digest"]

        # 客户端 1 保存成功升到 rev=2
        st, c1 = h.apply(
            "a", [{"op": "replace_anchor", "anchor_id": "hero", "mode": "text", "value": "CLIENT1"}],
            "client-1", base_revision=1, source_digest=digest1)
        self.assertEqual(st, 200, c1)
        self.assertEqual(c1["revision"], 2)
        html_after_c1 = a["html"].read_bytes()
        digest2 = hashlib.sha256(html_after_c1).hexdigest()
        self.assertEqual(c1["source_digest"], digest2)

        # 客户端 2 仍带 base_revision=1 与旧 digest 提交 -> 409
        st, c2 = h.apply(
            "a", [{"op": "replace_anchor", "anchor_id": "hero", "mode": "text", "value": "CLIENT2"}],
            "client-2", base_revision=1, source_digest=digest1)
        self.assertEqual(st, 409, c2)
        self.assertFalse(c2["ok"])
        self.assertIs(c2["conflict"], True)
        self.assertEqual(c2["error"], "REVISION_CONFLICT")
        self.assertEqual(c2["current_revision"], 2)
        self.assertEqual(c2["current_digest"], digest2)
        self.assertEqual(c2["expected_revision"], 1)
        self.assertTrue(c2.get("hint"))
        self.assertEqual(a["html"].read_bytes(), html_after_c1, "冲突绝不覆盖客户端 1 的内容")
        self.assertIn("CLIENT1", a["html"].read_text(encoding="utf-8"))
        self.assertNotIn("CLIENT2", a["html"].read_text(encoding="utf-8"))
        self.assertEqual(json.loads(a["pj"].read_text(encoding="utf-8"))["revision"], 2)

    # 3 ─────────────────────────────────────────────────────────────
    def test_03_external_file_change_digest_conflict_409(self) -> None:
        h = IsolatedStudio(self.tmp)
        a = h.add_project("a", "proj_111111111111", A_HTML)
        h.start("a")
        self.addCleanup(h.stop)

        _, st0 = h.status("a")
        st, r1 = h.apply(
            "a", [{"op": "replace_anchor", "anchor_id": "hero", "mode": "text", "value": "V1"}],
            "ext-setup-1", base_revision=0, source_digest=st0["source_digest"])
        self.assertEqual(st, 200, r1)
        st, r2 = h.apply(
            "a", [{"op": "replace_anchor", "anchor_id": "hero", "mode": "text", "value": "V2"}],
            "ext-setup-2", base_revision=1, source_digest=r1["source_digest"])
        self.assertEqual(st, 200, r2)
        self.assertEqual(r2["revision"], 2)

        _, state = h.status("a")
        self.assertEqual(state["revision"], 2)
        old_digest = state["source_digest"]

        # 外部直接改 HTML（revision 仍为 2）
        external_bytes = a["html"].read_bytes() + b"\n<!-- EXTERNAL EDIT -->\n"
        a["html"].write_bytes(external_bytes)
        external_digest = hashlib.sha256(external_bytes).hexdigest()
        self.assertNotEqual(external_digest, old_digest)

        st, conflict = h.apply(
            "a", [{"op": "replace_anchor", "anchor_id": "hero", "mode": "text", "value": "STALE"}],
            "external-stale", base_revision=2, source_digest=old_digest)
        self.assertEqual(st, 409, conflict)
        self.assertFalse(conflict["ok"])
        self.assertIs(conflict["conflict"], True)
        self.assertEqual(conflict["error"], "SOURCE_DIGEST_CONFLICT")
        self.assertEqual(conflict["current_revision"], 2)
        self.assertEqual(conflict["current_digest"], external_digest)
        self.assertEqual(conflict["expected_digest"], old_digest)
        self.assertEqual(a["html"].read_bytes(), external_bytes, "外部修改不得被覆盖")
        self.assertIn(b"EXTERNAL EDIT", a["html"].read_bytes())
        self.assertNotIn(b"STALE", a["html"].read_bytes())
        self.assertEqual(json.loads(a["pj"].read_text(encoding="utf-8"))["revision"], 2)

    # 4 ─────────────────────────────────────────────────────────────
    def test_04_two_saves_idempotent_replay_restart_undo_linear_rev3(self) -> None:
        h = IsolatedStudio(self.tmp)
        a = h.add_project("a", "proj_111111111111", A_HTML)
        h.start("a")
        self.addCleanup(h.stop)

        _, st0 = h.status("a")
        digest0 = st0["source_digest"]
        payload1 = [{"op": "replace_anchor", "anchor_id": "hero", "mode": "text", "value": "SAVE1"}]
        st, r1 = h.apply("a", payload1, "op-a", base_revision=0, source_digest=digest0)
        self.assertEqual(st, 200, r1)
        self.assertEqual(r1["revision"], 1)
        html_after_1 = a["html"].read_bytes()
        digest1 = r1["source_digest"]
        self.assertEqual(hashlib.sha256(html_after_1).hexdigest(), digest1)

        payload2 = [{"op": "replace_anchor", "anchor_id": "sub", "mode": "text", "value": "SAVE2"}]
        st, r2 = h.apply("a", payload2, "op-b", base_revision=1, source_digest=digest1)
        self.assertEqual(st, 200, r2)
        self.assertEqual(r2["revision"], 2)
        html_after_2 = a["html"].read_bytes()
        self.assertIn(b"SAVE2", html_after_2)
        self.assertEqual(hashlib.sha256(html_after_2).hexdigest(), r2["source_digest"])

        # 幂等重放 op-a：不递增修订，返回原回执（revision=1）
        st, replay = h.apply("a", payload1, "op-a", base_revision=0, source_digest=digest0)
        self.assertEqual(st, 200, replay)
        self.assertIs(replay.get("replayed"), True)
        self.assertEqual(replay["revision"], 1)
        self.assertEqual(replay["source_digest"], digest1)
        _, state_now = h.status("a")
        self.assertEqual(state_now["revision"], 2, "幂等重放不得递增修订")
        self.assertEqual(a["html"].read_bytes(), html_after_2)
        self.assertEqual(json.loads(a["pj"].read_text(encoding="utf-8"))["revision"], 2)

        # 幂等重放 op-b 同样不叠加
        st, replay_b = h.apply("a", payload2, "op-b", base_revision=1, source_digest=digest1)
        self.assertEqual(st, 200, replay_b)
        self.assertIs(replay_b.get("replayed"), True)
        self.assertEqual(replay_b["revision"], 2)
        _, state_now2 = h.status("a")
        self.assertEqual(state_now2["revision"], 2)

        # 服务重启后刷新读取 rev=2 / digest2，再执行 Undo
        h.restart("a")
        st, refreshed = h.status("a")
        self.assertEqual(st, 200, refreshed)
        self.assertEqual(refreshed["revision"], 2)
        self.assertEqual(refreshed["source_digest"], r2["source_digest"])

        st, undo = req_json(h.base_url + "/api/patch/undo", "POST", {
            "project_id": a["pid"],
            "entry_html": "src/index.html",
            "base_revision": refreshed["revision"],
            "source_digest": refreshed["source_digest"],
            "operation_id": "op-undo-1",
            "steps": 1,
        })
        self.assertEqual(st, 200, undo)
        self.assertTrue(undo["ok"])
        self.assertTrue(undo["saved"])
        self.assertEqual(undo["revision"], 3, "Undo 必须生成新的递增修订 3")
        self.assertEqual(undo["previousRevision"], 2)
        self.assertEqual(undo["restoredRevision"], 1)
        self.assertEqual(a["html"].read_bytes(), html_after_1, "撤销内容精确回到 rev 1")
        self.assertEqual(json.loads(a["pj"].read_text(encoding="utf-8"))["revision"], 3)
        self.assertEqual(sha256_file(a["html"]), digest1)
        _, after_undo = h.status("a")
        self.assertEqual(after_undo["revision"], 3)
        self.assertEqual(after_undo["source_digest"], digest1)
        self.assertTrue((a["dir"] / ".artboard" / "checkpoints" / "rev_0002.json").is_file())
        # 线性历史：原 rev0/rev1/rev2 快照均存在且 history 追加记录
        for rev in (0, 1, 2):
            self.assertTrue((a["dir"] / ".artboard" / "checkpoints" / f"rev_{rev:04d}.json").is_file())
        hist_file = a["dir"] / ".artboard" / "history.jsonl"
        self.assertTrue(hist_file.is_file())
        entries = [json.loads(line) for line in hist_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual([e["revision"] for e in entries], [1, 2, 3])
        self.assertEqual(entries[-1]["kind"], "undo")
        self.assertEqual(entries[-1]["restored_revision"], 1)

    # 5 ─────────────────────────────────────────────────────────────
    def test_05_render_failure_keeps_saved_source_and_reports_honestly(self) -> None:
        h = IsolatedStudio(self.tmp)
        # 预览已迁出 export；堵住实际输出目录，保留原来的失败与保旧断言。
        a = h.add_project("a", "proj_111111111111", A_HTML, export_as_file=True)
        (a['dir'] / '.artboard').mkdir(exist_ok=True)
        (a['dir'] / '.artboard/renders').write_text('BLOCKED-BY-TEST', encoding='utf-8')
        h.start("a")
        self.addCleanup(h.stop)

        _, st0 = h.status("a")
        st, res = h.apply(
            "a",
            [{"op": "replace_anchor", "anchor_id": "hero", "mode": "text",
              "value": "SAVED-BEFORE-RENDER-FAIL"}],
            "render-fail-op",
            base_revision=0,
            source_digest=st0["source_digest"],
            extra={"render": True, "summary": "保存并渲染失败分离测试"},
        )
        self.assertEqual(st, 200, res)
        self.assertTrue(res["ok"])
        self.assertIs(res["saved"], True)
        self.assertIs(res["rendered"], False)
        self.assertIs(res["render_requested"], True)
        self.assertIs(res["render_ok"], False)
        self.assertEqual(res["status_message"], "源稿已保存，成品未更新")
        self.assertTrue(res.get("render_error"), res)
        self.assertNotIn("output_url", res)
        self.assertEqual(res["revision"], 1)
        # 源稿已写入新修订且未回滚
        html_now = a["html"].read_text(encoding="utf-8")
        self.assertIn("SAVED-BEFORE-RENDER-FAIL", html_now)
        self.assertEqual(json.loads(a["pj"].read_text(encoding="utf-8"))["revision"], 1)
        _, after = h.status("a")
        self.assertEqual(after["revision"], 1)
        self.assertEqual(after["source_digest"], hashlib.sha256(a["html"].read_bytes()).hexdigest())
        self.assertEqual(res["source_digest"], after["source_digest"])

    # 6 ─────────────────────────────────────────────────────────────
    def test_06_wal_recovery_and_unrecognized_history_readonly_backup(self) -> None:
        h = IsolatedStudio(self.tmp)
        a = h.add_project("a", "proj_111111111111", ORIGINAL_HTML, extra_pj={"revision": 0})
        b = h.add_project("b", "proj_222222222222", CURRENT_HTML, revision=2)
        self.addCleanup(h.stop)

        # 遗留有效 WAL（模拟写 HTML 后、写 project.json 前崩溃/半写）
        orig_bytes = a["html"].read_bytes()
        pj_before = json.loads(a["pj"].read_text(encoding="utf-8"))
        wal_dir = a["dir"] / ".artboard" / "wal"
        wal_dir.mkdir(parents=True, exist_ok=True)
        wal = {
            "format": "artboard.patch.wal.v1",
            "tx_id": "tx_crash",
            "kind": "apply",
            "operation_id": "op-crashed",
            "project_id": a["pid"],
            "created_at": "2026-12-19T00:00:00+00:00",
            "html_path": "src/index.html",
            "before": {
                "htmlContent": ORIGINAL_HTML,
                "htmlDigest": hashlib.sha256(orig_bytes).hexdigest(),
                "projectJson": pj_before,
                "revision": 0,
            },
            "after": {"htmlDigest": hashlib.sha256(b"PARTIAL-NEW").hexdigest(), "revision": 1},
        }
        (wal_dir / "tx_crash.json").write_text(
            json.dumps(wal, ensure_ascii=False, indent=2), encoding="utf-8")
        # 模拟半写后的坏现场
        a["html"].write_text("PARTIAL-NEW", encoding="utf-8")
        pj_broken = dict(pj_before)
        pj_broken["revision"] = 1
        a["pj"].write_text(json.dumps(pj_broken, ensure_ascii=False), encoding="utf-8")

        # 无法识别的旧历史目录（新格式未知 format + 旧 .artboard_checkpoints 未知文件）
        bad_cp_dir = b["dir"] / ".artboard" / "checkpoints"
        bad_cp_dir.mkdir(parents=True, exist_ok=True)
        bad_cp = bad_cp_dir / "rev_0001.json"
        bad_cp_bytes = json.dumps({
            "format": "legacy.unknown.v99",
            "revision": 1,
            "htmlContent": "x",
            "htmlPath": "src/index.html",
        }, ensure_ascii=False).encode("utf-8")
        bad_cp.write_bytes(bad_cp_bytes)
        legacy_dir = b["dir"] / ".artboard_checkpoints"
        legacy_dir.mkdir(parents=True, exist_ok=True)
        junk = legacy_dir / "junk.bin"
        junk_bytes = b"\x00\x01UNRECOGNIZED-LEGACY-HISTORY"
        junk.write_bytes(junk_bytes)
        current_b_bytes = b["html"].read_bytes()
        b_pj_bytes = b["pj"].read_bytes()

        # 启动服务 -> 启动恢复 A 的遗留 WAL；解析 B 时触发其恢复检查
        h.start("a")
        self.addCleanup(h.stop)

        self.assertEqual(a["html"].read_bytes(), orig_bytes, "WAL 恢复必须回到原稿前像")
        self.assertEqual(json.loads(a["pj"].read_text(encoding="utf-8"))["revision"], 0)
        self.assertFalse((wal_dir / "tx_crash.json").exists())
        self.assertTrue((wal_dir / "done" / "tx_crash.json").is_file())
        st, st_a = h.status("a")
        self.assertEqual(st, 200, st_a)
        self.assertEqual(st_a["revision"], 0)
        self.assertEqual(st_a["source_digest"], hashlib.sha256(orig_bytes).hexdigest())

        # 触发 B 的恢复检查并读取状态
        st, st_b = h.status("b")
        self.assertEqual(st, 200, st_b)
        self.assertEqual(st_b["revision"], 2)
        self.assertEqual(b["html"].read_bytes(), current_b_bytes, "无法识别历史不得破坏原稿")
        self.assertEqual(b["pj"].read_bytes(), b_pj_bytes)
        self.assertEqual(bad_cp.read_bytes(), bad_cp_bytes, "旧历史文件原样保留")
        self.assertEqual(junk.read_bytes(), junk_bytes, "旧历史文件原样保留")

        backups = b["dir"] / ".artboard" / "backups"
        self.assertTrue(backups.is_dir(), "应生成只读备份目录")
        backed_cp = backups / "unrecognized_history" / "rev_0001.json"
        backed_legacy = backups / "unrecognized_legacy_history" / "junk.bin"
        self.assertTrue(backed_cp.is_file(), list(backups.rglob("*")))
        self.assertTrue(backed_legacy.is_file(), list(backups.rglob("*")))
        self.assertEqual(backed_cp.read_bytes(), bad_cp_bytes)
        self.assertEqual(backed_legacy.read_bytes(), junk_bytes)
        self.assertEqual(backed_cp.stat().st_mode & 0o222, 0, "备份应为只读")
        self.assertEqual(backed_legacy.stat().st_mode & 0o222, 0, "备份应为只读")

        # 对无法识别历史执行撤销：拒绝并保留原稿/旧历史
        st, undo_err = req_json(h.base_url + "/api/patch/undo", "POST", {
            "project_id": b["pid"],
            "entry_html": "src/index.html",
            "base_revision": 2,
            "source_digest": st_b["source_digest"],
            "operation_id": "undo-bad-history",
            "steps": 1,
        })
        self.assertIn(st, (400, 500), undo_err)
        self.assertFalse(undo_err["ok"])
        self.assertIn(undo_err["error"], ("HISTORY_UNREADABLE", "LEGACY_HISTORY_UNRECOGNIZED"))
        self.assertEqual(b["html"].read_bytes(), current_b_bytes)
        self.assertEqual(b["pj"].read_bytes(), b_pj_bytes)
        self.assertEqual(bad_cp.read_bytes(), bad_cp_bytes)
        self.assertEqual(junk.read_bytes(), junk_bytes)
        for p in backups.rglob("*"):
            if p.is_file():
                self.assertEqual(p.stat().st_mode & 0o222, 0, f"备份 {p} 应为只读")

    def test_06b_legacy_checkpoint_validated_on_copy_then_undo_linear(self) -> None:
        base = self.tmp / "legacy_case"
        base.mkdir()
        h = IsolatedStudio(base)
        c = h.add_project("c", "proj_333333333333", CURRENT_HTML, revision=1)
        legacy_dir = c["dir"] / ".artboard_checkpoints"
        legacy_dir.mkdir(parents=True, exist_ok=True)
        legacy_content = "<!doctype html><html><body><h1 data-ab-id=\"hero\">LEGACY-READABLE</h1></body></html>"
        (legacy_dir / "rev_0000.html").write_text(legacy_content, encoding="utf-8")
        h.start("c")
        self.addCleanup(h.stop)
        st, state = h.status("c")
        self.assertEqual(st, 200, state)
        self.assertEqual(state["revision"], 1)
        legacy_bytes = (legacy_dir / "rev_0000.html").read_bytes()
        st, undo = req_json(h.base_url + "/api/patch/undo", "POST", {
            "project_id": c["pid"],
            "entry_html": "src/index.html",
            "base_revision": 1,
            "source_digest": state["source_digest"],
            "operation_id": "legacy-undo-1",
            "steps": 1,
        })
        self.assertEqual(st, 200, undo)
        self.assertEqual(undo["revision"], 2, "撤销旧历史也生成新的递增修订")
        self.assertEqual(undo["restoredRevision"], 0)
        self.assertEqual(c["html"].read_text(encoding="utf-8"), legacy_content)
        self.assertEqual(json.loads(c["pj"].read_text(encoding="utf-8"))["revision"], 2)
        self.assertEqual((legacy_dir / "rev_0000.html").read_bytes(), legacy_bytes,
                         "旧历史目录原件不得被修改/删除")

    # 7 ─────────────────────────────────────────────────────────────
    def test_07_annotation_protocol_full_chain_and_counterexamples(self) -> None:
        h = IsolatedStudio(self.tmp)
        a = h.add_project("a", "proj_111111111111", A_HTML)
        h.start("a")
        self.addCleanup(h.stop)
        pid = a["pid"]

        def upsert(ann: dict):
            return req_json(h.base_url + "/api/annotations/upsert", "POST",
                            {"project_id": pid, "annotation": ann})

        def get_anns():
            return req_json(f"{h.base_url}/api/annotations?project_id={urllib.parse.quote(pid)}")

        # ── 结构字段与归一化坐标 ──────────────────────────────────
        st, r_box = upsert({
            "id": "ann_box_1", "kind": "box", "box": [0.1, 0.2, 0.3, 0.4],
            "note": "框选标题区域", "artifact_id": "art_demo", "render_revision": 1,
            "image_width": 800, "image_height": 600, "element_id": "hero",
            "image": "export/a.png",
        })
        self.assertEqual(st, 200, r_box)
        box = r_box["annotation"]
        self.assertEqual(box["id"], "ann_box_1")
        self.assertEqual(box["annotation_id"], "ann_box_1")
        self.assertEqual(box["project_id"], pid)
        self.assertEqual(box["artifact_id"], "art_demo")
        self.assertEqual(box["render_revision"], 1)
        self.assertEqual((box["image_width"], box["image_height"]), (800, 600))
        self.assertEqual(box["kind"], "box")
        self.assertEqual(box["box"], [0.1, 0.2, 0.3, 0.4])
        self.assertEqual(box["element_id"], "hero")
        self.assertEqual(box["note"], "框选标题区域")
        self.assertEqual(box["status"], "open")

        st, r_move = upsert({
            "id": "ann_move_1", "kind": "move", "move": [0.2, 0.3, 0.5, 0.6],
            "note": "标题右移", "artifact_id": "art_demo", "render_revision": 1,
        })
        self.assertEqual(st, 200, r_move)
        self.assertEqual(r_move["annotation"]["move"], [0.2, 0.3, 0.5, 0.6])
        self.assertEqual(r_move["annotation"]["from_point"], [0.2, 0.3])
        self.assertEqual(r_move["annotation"]["to_point"], [0.5, 0.6])

        st, r_pin = upsert({
            "id": "ann_pin_1", "kind": "pin", "point": [0.15, 0.25],
            "note": "点标", "artifact_id": "art_demo", "render_revision": 1,
        })
        self.assertEqual(st, 200, r_pin)
        self.assertEqual(r_pin["annotation"]["point"], [0.15, 0.25])

        st, listing = get_anns()
        self.assertEqual(st, 200, listing)
        self.assertEqual(listing["count"], 3)
        self.assertEqual(listing["base_version"], r_pin["base_version"])

        # ── PATCH 切换 resolved 状态 ──────────────────────────────
        st, patched = req_json(h.base_url + "/api/annotations/ann_pin_1", "PATCH",
                               {"project_id": pid, "resolved": True, "resolution_note": "已处理"})
        self.assertEqual(st, 200, patched)
        self.assertEqual(patched["annotation"]["status"], "resolved")
        self.assertEqual(patched["annotation"]["resolution_note"], "已处理")
        st, patched2 = req_json(h.base_url + "/api/annotations/ann_pin_1", "PATCH",
                                {"project_id": pid, "resolved": False})
        self.assertEqual(st, 200, patched2)
        self.assertEqual(patched2["annotation"]["status"], "open")

        # ── DELETE 最后一条 & 显式空数组清空 ───────────────────────
        st, deleted = req_json(
            f"{h.base_url}/api/annotations/ann_pin_1?project_id={urllib.parse.quote(pid)}",
            "DELETE")
        self.assertEqual(st, 200, deleted)
        self.assertEqual(deleted["count"], 2)

        # 1) {"annotations": [], "clear_all": true} 显式清空成功
        st, cleared = req_json(h.base_url + "/api/annotations", "POST",
                               {"project_id": pid, "annotations": [], "clear_all": True})
        self.assertEqual(st, 200, cleared)
        self.assertEqual(cleared["count"], 0)
        st, listing0 = get_anns()
        self.assertEqual(listing0["count"], 0)

        # 2) 缺字段请求拒绝清空（不作清空，返回 400）
        st, keep = upsert({"id": "ann_keep", "kind": "pin", "point": [0.1, 0.1],
                           "note": "保留项", "artifact_id": "art_demo", "render_revision": 1})
        self.assertEqual(st, 200, keep)
        st, miss = req_json(h.base_url + "/api/annotations", "POST",
                            {"project_id": pid, "clear_all": True})
        self.assertEqual(st, 400, miss)
        self.assertEqual(miss["error"], "MISSING_ANNOTATIONS_FIELD")
        st, miss2 = req_json(h.base_url + "/api/annotations", "POST",
                             {"project_id": pid, "replace_all": True})
        self.assertEqual(st, 400, miss2)
        self.assertEqual(miss2["error"], "MISSING_ANNOTATIONS_FIELD")
        st, listing_keep = get_anns()
        self.assertEqual(listing_keep["count"], 1, "缺字段不得清空现有批注")
        self.assertEqual(listing_keep["annotations"][0]["id"], "ann_keep")

        # 3) DELETE 删除最后一条
        st, del_last = req_json(
            f"{h.base_url}/api/annotations/ann_keep?project_id={urllib.parse.quote(pid)}",
            "DELETE")
        self.assertEqual(st, 200, del_last)
        self.assertEqual(del_last["count"], 0)
        st, listing_empty = get_anns()
        self.assertEqual(listing_empty["count"], 0)

        # 4) 显式 annotations: [] 也能清空
        st, _ = upsert({"id": "ann_clear2", "kind": "pin", "point": [0.2, 0.2],
                        "note": "待清空", "artifact_id": "art_demo", "render_revision": 1})
        self.assertEqual(st, 200)
        st, cleared2 = req_json(h.base_url + "/api/annotations", "POST",
                                {"project_id": pid, "annotations": []})
        self.assertEqual(st, 200, cleared2)
        self.assertEqual(cleared2["count"], 0)

        # ── CLI resolve 后旧网页带旧 base_version 整表保存必须 409 ──
        for ann in (
            {"id": "ann_cli_1", "kind": "box", "box": [10, 20, 30, 40],
             "note": "框选主视觉", "image": "export/a.png",
             "artifact_id": "art_cli", "render_revision": 0,
             "image_width": 640, "image_height": 480, "element_id": "hero"},
            {"id": "ann_cli_2", "kind": "move", "move": [0.2, 0.4, 0.2, 0.2],
             "note": "主标题上移 20px", "artifact_id": "art_cli", "render_revision": 0},
            {"id": "ann_cli_3", "kind": "pin", "point": [0.5, 0.5],
             "note": "点标备注", "artifact_id": "art_cli", "render_revision": 0},
        ):
            st, r = upsert(ann)
            self.assertEqual(st, 200, r)
        st, listing_pre_cli = get_anns()
        old_version = listing_pre_cli["base_version"]
        stale_items = [dict(it, status="open") for it in listing_pre_cli["annotations"]]
        # 旧 UI 的百分比坐标被规范化为归一化 0..1
        c1 = next(it for it in listing_pre_cli["annotations"] if it["id"] == "ann_cli_1")
        self.assertEqual(c1["box"], [0.1, 0.2, 0.3, 0.4])

        rc, out, err = run_annotations_cli([
            "resolve", "--root", str(a["dir"]), "--id", "ann_cli_1",
            "--note", "已完成标题调整", "--before", "before.png", "--after", "after.png",
            "--resolution-meta", '{"method":"patch.py","operator":"agent"}',
        ])
        self.assertEqual(rc, 0, (out, err))
        cli_res = json.loads(out.strip().splitlines()[-1])
        self.assertTrue(cli_res["ok"])
        self.assertEqual(cli_res["status"], "resolved")
        self.assertEqual(cli_res["base_version"], old_version + 1)
        cli_ann = cli_res["annotation"]
        self.assertEqual(cli_ann["status"], "resolved")
        self.assertEqual(cli_ann["resolution_note"], "已完成标题调整")
        self.assertEqual(cli_ann["resolution_meta"]["before"], "before.png")
        self.assertEqual(cli_ann["resolution_meta"]["after"], "after.png")
        self.assertEqual(cli_ann["resolution_meta"]["method"], "patch.py")

        # CLI list（路径）与 summary 读取 图片/区域/位移/文字/已解决
        rc, out, err = run_annotations_cli(
            ["list", "--root", str(a["dir"]), "--status", "all"])
        self.assertEqual(rc, 0, (out, err))
        cli_list = json.loads(out)
        self.assertEqual(cli_list["base_version"], old_version + 1)
        by_id = {it["id"]: it for it in cli_list["annotations"]}
        self.assertEqual(by_id["ann_cli_1"]["status"], "resolved")
        self.assertEqual(by_id["ann_cli_1"]["resolution_note"], "已完成标题调整")
        self.assertEqual(by_id["ann_cli_1"]["image"], "export/a.png")
        self.assertEqual(by_id["ann_cli_2"]["kind"], "move")
        self.assertEqual(by_id["ann_cli_3"]["note"], "点标备注")

        rc, out, err = run_annotations_cli(
            ["summary", "--root", str(a["dir"]), "--status", "resolved"])
        self.assertEqual(rc, 0, (out, err))
        self.assertIn("已完成标题调整", out)
        self.assertIn("框选主视觉", out)

        # CLI 按 project_id + index-path 读取（需求：按 project_id/路径读取）
        rc, out, err = run_annotations_cli([
            "list", "--project-id", pid, "--index-path", str(h.index), "--status", "all"])
        self.assertEqual(rc, 0, (out, err))
        cli_by_pid = json.loads(out)
        self.assertEqual(cli_by_pid["count"], 3)
        self.assertEqual({i["id"] for i in cli_by_pid["annotations"]},
                         {"ann_cli_1", "ann_cli_2", "ann_cli_3"})

        # 旧网页带旧 base_version 整表保存 -> 409，不覆盖 Agent 已解决状态
        st, stale_resp = req_json(h.base_url + "/api/annotations", "POST", {
            "project_id": pid, "replace_all": True,
            "base_version": old_version, "annotations": stale_items,
        })
        self.assertEqual(st, 409, stale_resp)
        self.assertIs(stale_resp["conflict"], True)
        self.assertEqual(stale_resp["error"], "ANNOTATION_VERSION_CONFLICT")
        self.assertEqual(stale_resp["current_version"], old_version + 1)
        self.assertEqual(stale_resp["base_version"], old_version)
        st, after_stale = get_anns()
        resolved_now = {i["id"]: i for i in after_stale["annotations"]}["ann_cli_1"]
        self.assertEqual(resolved_now["status"], "resolved", "旧页 409 不得覆盖 Agent 已解决状态")
        self.assertEqual(resolved_now["resolution_note"], "已完成标题调整")

        # 整表非空写入缺 base_version 也被拒绝
        st, no_ver = req_json(h.base_url + "/api/annotations", "POST", {
            "project_id": pid, "replace_all": True, "annotations": stale_items,
        })
        self.assertEqual(st, 409, no_ver)
        self.assertEqual(no_ver["error"], "ANNOTATION_VERSION_REQUIRED")
        st, after_no_ver = get_anns()
        self.assertEqual(
            {i["id"]: i for i in after_no_ver["annotations"]}["ann_cli_1"]["status"],
            "resolved")

        # ── 换稿 render_revision 变更 -> 旧修订未解决批注自动 needs_review ──
        st, r_open = upsert({
            "id": "ann_rr_open", "kind": "pin", "point": [0.6, 0.6],
            "note": "旧稿未解决批注", "artifact_id": "art_demo", "render_revision": 1,
        })
        self.assertEqual(st, 200, r_open)
        st, r_res = upsert({
            "id": "ann_rr_resolved", "kind": "box", "box": [0.1, 0.1, 0.2, 0.2],
            "note": "旧稿已解决批注", "artifact_id": "art_demo", "render_revision": 1,
        })
        self.assertEqual(st, 200, r_res)
        st, pat = req_json(h.base_url + "/api/annotations/ann_rr_resolved", "PATCH",
                           {"project_id": pid, "status": "resolved"})
        self.assertEqual(st, 200, pat)

        st, rec = req_json(h.base_url + "/api/annotations/reconcile", "POST", {
            "project_id": pid, "artifact_id": "art_demo", "render_revision": 2,
        })
        self.assertEqual(st, 200, rec)
        self.assertEqual(rec["changed"], 1)
        rec_by_id = {i["id"]: i for i in rec["annotations"]}
        self.assertEqual(rec_by_id["ann_rr_open"]["status"], "needs_review")
        self.assertEqual(rec_by_id["ann_rr_open"]["previous_status"], "open")
        self.assertEqual(rec_by_id["ann_rr_open"]["needs_review_reason"], "render_revision_changed")
        self.assertEqual(rec_by_id["ann_rr_open"]["stale_render_revision"], 1)
        self.assertEqual(rec_by_id["ann_rr_open"]["latest_render_revision"], 2)
        self.assertEqual(rec_by_id["ann_rr_resolved"]["status"], "resolved")
        # artifact_id 不同的批注不受影响
        self.assertEqual(rec_by_id["ann_cli_2"]["status"], "open")

        st, after_rec = get_anns()
        self.assertEqual(
            {i["id"]: i for i in after_rec["annotations"]}["ann_rr_open"]["status"],
            "needs_review")
        rc, out, err = run_annotations_cli(
            ["list", "--root", str(a["dir"]), "--status", "needs_review"])
        self.assertEqual(rc, 0, (out, err))
        needs_list = json.loads(out)
        self.assertEqual(needs_list["count"], 1)
        self.assertEqual(needs_list["annotations"][0]["id"], "ann_rr_open")
        rc, out, err = run_annotations_cli(
            ["summary", "--root", str(a["dir"]), "--status", "needs_review"])
        self.assertEqual(rc, 0, (out, err))
        self.assertIn("needs_review", out)
        self.assertIn("旧稿未解决批注", out)

    # 8 ─────────────────────────────────────────────────────────────
    def test_08_patch_cli_project_compat_linear_undo_and_conflict_exit4(self) -> None:
        proj = self.tmp / "cli_proj"
        (proj / "src").mkdir(parents=True)
        html = ('<!doctype html><html><body><h1 data-ab-id="hero">CLI-OLD</h1>'
                '<p data-ab-id="tail">尾</p></body></html>')
        (proj / "src" / "index.html").write_text(html, encoding="utf-8")
        (proj / "project.json").write_text('{"name":"cli","revision":0}\n', encoding="utf-8")

        def run_patch(*args: str):
            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
                       PYTHONDONTWRITEBYTECODE="1")
            proc = subprocess.run(
                [sys.executable, "-X", "utf8", "-B", str(ROOT / "scripts" / "patch.py"), *args],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                env=env, timeout=30,
            )
            out = (proc.stdout or "").strip()
            data = json.loads(out.splitlines()[-1]) if out else {}
            return proc.returncode, data

        rc, st0 = run_patch("status", "--project", str(proj))
        self.assertEqual(rc, 0, st0)
        self.assertEqual(st0["revision"], 0)
        self.assertEqual(st0["htmlPath"], "src/index.html")
        self.assertEqual(len(st0["source_digest"]), 64)
        self.assertIn("hero", st0["anchorIds"])

        rc, a1 = run_patch("apply", "--project", str(proj), "--if-revision", "0",
                           "--replace-id", "hero", "--text", "CLI-新标题")
        self.assertEqual(rc, 0, a1)
        self.assertEqual(a1["revision"], 1)
        self.assertEqual(a1["checkpoint"], ".artboard/checkpoints/rev_0000.json")
        self.assertIn("CLI-新标题", (proj / "src" / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(a1["source_digest"], sha256_file(proj / "src" / "index.html"))

        # 乐观锁冲突：退出码 4 + 结构化冲突字段，不覆盖文件
        before = (proj / "src" / "index.html").read_bytes()
        rc, conflict = run_patch("apply", "--project", str(proj), "--if-revision", "0",
                                 "--replace-id", "tail", "--text", "不应写入")
        self.assertEqual(rc, 4, conflict)
        self.assertFalse(conflict["ok"])
        self.assertEqual(conflict["error"], "REVISION_CONFLICT")
        self.assertIs(conflict["conflict"], True)
        self.assertEqual(conflict["current_revision"], 1)
        self.assertEqual(conflict["current_digest"], a1["source_digest"])
        self.assertEqual((proj / "src" / "index.html").read_bytes(), before)

        # CLI undo 同样生成递增新修订（线性历史）并恢复 rev0 内容
        rc, u = run_patch("undo", "--project", str(proj), "--if-revision", "1", "--steps", "1")
        self.assertEqual(rc, 0, u)
        self.assertEqual(u["revision"], 2)
        self.assertEqual(u["previousRevision"], 1)
        self.assertEqual(u["restoredRevision"], 0)
        self.assertEqual((proj / "src" / "index.html").read_text(encoding="utf-8"), html)
        self.assertEqual(json.loads((proj / "project.json").read_text(encoding="utf-8"))["revision"], 2)

    # 9 ─────────────────────────────────────────────────────────────
    def test_09_controlled_write_html_and_missing_identity_rejected(self) -> None:
        h = IsolatedStudio(self.tmp)
        a = h.add_project("a", "proj_111111111111", A_HTML)
        h.start("a")
        self.addCleanup(h.stop)

        # 缺显式身份字段的写请求被拒绝，不产生任何写入
        before = a["html"].read_bytes()
        st, err = req_json(h.base_url + "/api/patch/apply", "POST", {
            "ab_id": "hero", "text": "X", "if_revision": 0,
        })
        self.assertEqual(st, 400, err)
        self.assertEqual(err["error"], "MISSING_TARGET_IDENTITY")
        self.assertIn("project_id", err["missing"])
        self.assertIn("entry_html", err["missing"])
        self.assertIn("source_digest", err["missing"])
        self.assertIn("operation_id", err["missing"])
        self.assertEqual(a["html"].read_bytes(), before)

        # 受控整文档 HTML 写入（write_html op）走同一锁/快照/WAL/修订路径
        _, st0 = h.status("a")
        new_html = ('<!doctype html><html><head><style>:root { --accent: #ff0000; }</style></head>'
                    '<body><div data-ab-id="hero">FULL-REWRITE</div>'
                    '<div data-ab-id="fresh">NEW-ANCHOR</div></body></html>')
        st, res = h.apply("a", [{"op": "write_html", "html": new_html}], "full-html-op",
                          base_revision=0, source_digest=st0["source_digest"])
        self.assertEqual(st, 200, res)
        self.assertTrue(res["saved"])
        self.assertEqual(res["revision"], 1)
        self.assertEqual(a["html"].read_text(encoding="utf-8"), new_html)
        self.assertEqual(res["source_digest"], hashlib.sha256(a["html"].read_bytes()).hexdigest())
        _, after = h.status("a")
        self.assertEqual(after["revision"], 1)
        self.assertIn("fresh", after["anchorIds"])
        saved_cp = a["dir"] / ".artboard" / "checkpoints" / "rev_0000.json"
        self.assertTrue(saved_cp.is_file())
        cp_data = json.loads(saved_cp.read_text(encoding="utf-8"))
        self.assertEqual(cp_data["htmlContent"], A_HTML)


if __name__ == "__main__":
    unittest.main()
