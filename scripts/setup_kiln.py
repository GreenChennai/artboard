"""Kiln 引擎一键部署(v1.9.0 起,WPI 已退役)。

优先级:
  1. 已配置(config.json: kiln_cli_exe / env ARTBOARD_KILN_CLI)→ 直接可用
  2. 仓库内自动探测:<工作区>/Kiln/target/release/kiln-cli.exe(或 dist/Kiln-noGUI-CLI.exe)
  3. --from <url> 手动下载(默认重定向至 Kiln 独立仓库发行页: https://github.com/GreenChennai/Kiln/releases)
  4. 上游构建:克隆独立仓库 Kiln → cargo build -p vb_kiln --release --bin kiln-cli

用法:
  python setup_kiln.py                # 探测 + 写 config.json + 自检
  python setup_kiln.py --from <url>   # 首次部署:从指定 URL 下载后写入
  python setup_kiln.py --force        # 升级:忽略已装引擎,重新下载覆盖
  python setup_kiln.py --exe <路径>   # 用手动下载的 exe(可与 --force 并用)
  python setup_kiln.py --allow-prerelease --exe <路径>  # 显式允许预发布候选
  python setup_kiln.py --config <临时配置> ...          # 隔离测试,不碰正式 config.json

安全升级(v2.3.1):
  下载/复制必须先落入目标同目录的隔离候选文件 *.staging-<pid>.<ext>，依次通过
  4 道门禁后才原子替换目标并保留 .prev.bak 备份，配置只在全部通过后原子写入:
    1) SHA-256 校验（官方发行或显式 --sha256）
    2) 完整 SemVer 与预发布门槛校验（低于 BASELINE / 预发布未显式允许均拒绝）
    3) export --help 与 selfcheck 退出码校验
    4) 只读代表 HTML 夹具最小导出试跑（PNG 解码且尺寸非空）
  任一门禁失败：原可用二进制与原 config 逐字节保持不变，候选文件留在隔离位置供诊断。
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
from _config import cfg, write_config, near_workspace, read_config  # noqa: E402
from _runtime import (  # noqa: E402
    BASELINE,
    env_allows_prerelease,
    extract_semver,
    parse_semver,
    probe_kiln_capabilities,
)

CANDIDATES = [
    near_workspace(os.path.join("Kiln", "target", "release", "kiln-cli.exe")),
    near_workspace(os.path.join("Kiln", "dist", "Kiln-noGUI-CLI.exe")),
    near_workspace(os.path.join("VellumBench", "dist", "Kiln-noGUI-CLI.exe")),
    near_workspace(os.path.join("VellumBench", "target", "release", "kiln-cli.exe")),
    near_workspace(os.path.join("artboard-tools", "Kiln-noGUI-CLI.exe")),
]

SELF_CHECK = ["--help"]

# ── 发行同步(改版本时三处同改:URL / SHA256 / BASELINE)────────────────────
KILN_VERSION = "0.17.0"
RELEASE_URL = ("https://github.com/GreenChennai/Kiln/releases/download/"
               "v" + KILN_VERSION + "/Kiln-noGUI-CLI.exe")
# 正式版才承诺 sha256(GB 镜像「可复现但无 sha256」是另一条路,见文档头注)
RELEASE_SHA256 = "caa39986c8ff5446daa0e338dc8cab53d6ab1daa2eaa9a8cab744ee891a5341f"

# 只读代表夹具：不含外链、字体与脚本依赖，仅用于验证候选引擎最小导出链路。
SAMPLE_FIXTURE_HTML = """<!doctype html>
<html><head><meta charset="utf-8">
<style>
html,body{margin:0;padding:0;width:160px;height:120px;background:#f4f0e6;overflow:hidden}
#sample{width:160px;height:120px;display:flex;align-items:center;justify-content:center;
font:16px sans-serif;color:#123a5a;box-sizing:border-box}
</style></head>
<body><div id="sample">KILN SAMPLE 样张</div></body></html>
"""

SAMPLE_SIZE = (160, 120)


def probe(config_path=""):
    """解析当前选定引擎路径（尊重环境变量 > 指定/正式配置，不修改任何文件）。"""
    env_path = os.environ.get("ARTBOARD_KILN_CLI", "")
    if env_path:
        return env_path if os.path.isfile(env_path) else ""
    try:
        data = read_config(config_path or None)
    except (OSError, ValueError):
        return ""
    value = data.get("kiln_cli_exe", "")
    if isinstance(value, str) and value and os.path.isfile(value):
        return value
    return ""


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _run_capture(cmd, timeout=120, env=None):
    started = time.monotonic()
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout, env=env)
        return {
            "returncode": proc.returncode,
            "timed_out": False,
            "stdout": proc.stdout.decode("utf-8", errors="replace"),
            "stderr": proc.stderr.decode("utf-8", errors="replace"),
            "seconds": round(time.monotonic() - started, 3),
        }
    except subprocess.TimeoutExpired:
        return {"returncode": 124, "timed_out": True, "stdout": "", "stderr": "timeout",
                "seconds": round(time.monotonic() - started, 3)}
    except OSError as exc:
        return {"returncode": 127, "timed_out": False, "stdout": "", "stderr": str(exc),
                "seconds": round(time.monotonic() - started, 3)}


def read_version(exe):
    """`Kiln-noGUI-cli 0.16.0-rc.1` → `0.16.0-rc.1`(完整 SemVer,保留预发布后缀)。"""
    result = _run_capture([exe, "--version"], timeout=30)
    if result["returncode"] != 0:
        return ""
    semver = extract_semver(result["stdout"] or result["stderr"])
    return str(semver) if semver else ""


def vtuple(v):
    try:
        semver = parse_semver(v)
        return semver.core
    except (ValueError, TypeError):
        try:
            return tuple(int(x) for x in str(v).split(".")[:3])
        except Exception:  # noqa: BLE001
            return (0, 0, 0)


def subprocess_run(cmd):
    result = _run_capture(cmd, timeout=120)
    text = (result["stdout"] or result["stderr"] or "").strip()
    return text or "(无输出)"


def staging_path_for(dest):
    """同目录隔离候选路径（保留原扩展名以便 Windows 可直接执行 .exe/.cmd）。"""
    dest = os.path.abspath(dest)
    ext = os.path.splitext(dest)[1]
    base = dest + f".staging-{os.getpid()}"
    candidate = base + ext
    index = 1
    while os.path.exists(candidate):
        candidate = f"{base}-{index}{ext}"
        index += 1
    return candidate


def sample_export_check(exe, timeout=180):
    """门禁 4：只读代表 HTML 夹具最小导出，解码 PNG 校验尺寸非空。"""
    try:
        import _delivery
        env = _delivery.engine_env()
    except Exception:  # noqa: BLE001
        env = os.environ.copy()
    with tempfile.TemporaryDirectory(prefix="artboard-kiln-sample-") as tmp:
        fixture = Path(tmp) / "sample.html"
        fixture.write_text(SAMPLE_FIXTURE_HTML, encoding="utf-8")
        try:
            os.chmod(fixture, 0o444)  # 引擎仅可读；夹具本身保持只读
        except OSError:
            pass
        output = Path(tmp) / "sample.png"
        cmd = [
            exe, "export", "--source", str(fixture), "--output", str(output),
            "--format", "PNG", "--width", str(SAMPLE_SIZE[0]),
            "--height", str(SAMPLE_SIZE[1]), "--scale", "1",
        ]
        try:
            result = _run_capture(cmd, timeout=timeout, env=env)
        finally:
            try:
                os.chmod(fixture, 0o666)
            except OSError:
                pass
        if result["returncode"] != 0:
            detail = (result["stderr"] or result["stdout"] or "").strip()[-300:]
            return {"ok": False, "error": "sample_export_failed",
                    "detail": detail or f"exit={result['returncode']}",
                    "exit_code": result["returncode"], "timed_out": result["timed_out"]}
        if not output.is_file() or output.stat().st_size <= 0:
            return {"ok": False, "error": "sample_no_output"}
        try:
            from PIL import Image
            with Image.open(output) as image:
                image.load()
                image_format = image.format
                width, height = image.size
                pixels = image.convert("RGB").getextrema()
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": "sample_image_undecodable", "detail": str(exc)[:200]}
        if image_format != "PNG":
            return {"ok": False, "error": "sample_bad_format", "detail": str(image_format)}
        if width <= 0 or height <= 0:
            return {"ok": False, "error": "sample_empty_image",
                    "detail": f"{width}x{height}"}
        if not any(lo != hi for lo, hi in pixels):
            return {"ok": False, "error": "sample_blank_image", "detail": "uniform pixels"}
        return {"ok": True, "width": width, "height": height,
                "bytes": output.stat().st_size, "seconds": result["seconds"]}


def validate_candidate(exe, expected_sha256="", allow_prerelease=False, sample_timeout=180):
    """依次执行 4 道门禁；返回结构化结果（不修改任何目标文件）。"""
    report = {"ok": False, "error": "", "gate": "", "sha256": "",
              "expected_sha256": (expected_sha256 or "").lower(), "version": "",
              "probe": None, "sample": None}
    # 门禁 1: SHA-256
    try:
        got = sha256_of(exe)
    except OSError as exc:
        report.update(gate="sha256", error="hash_failed", detail=str(exc)[:200])
        return report
    report["sha256"] = got
    if expected_sha256:
        if got.lower() != expected_sha256.lower():
            report.update(gate="sha256", error="sha256_mismatch",
                          detail=f"expected={expected_sha256.lower()} actual={got.lower()}")
            return report
    # 门禁 2/3: 完整 SemVer + 预发布门槛 + export --help + selfcheck
    probe_result = probe_kiln_capabilities(exe, allow_prerelease=allow_prerelease)
    report["probe"] = probe_result
    report["version"] = probe_result.get("version", "")
    status = probe_result.get("status")
    if status == "version_failed":
        report.update(gate="semver", error="invalid_semver",
                      detail=probe_result.get("error", ""))
        return report
    if probe_result.get("below_baseline"):
        report.update(gate="semver", error="below_baseline",
                      detail=f"version={report['version']} baseline={'.'.join(map(str, BASELINE))}")
        return report
    if probe_result.get("prerelease_blocked"):
        report.update(gate="semver", error="prerelease_requires_opt_in",
                      detail=f"version={report['version']} is prerelease")
        return report
    if not probe_result.get("help_ok"):
        report.update(gate="selfcheck", error="export_help_failed")
        return report
    if not probe_result.get("selfcheck_ok"):
        report.update(gate="selfcheck", error="selfcheck_failed")
        return report
    # 门禁 4: 代表夹具最小导出
    sample = sample_export_check(exe, timeout=sample_timeout)
    report["sample"] = sample
    if not sample.get("ok"):
        report.update(gate="sample_export", error=sample.get("error", "sample_export_failed"),
                      detail=sample.get("detail", ""))
        return report
    report.update(ok=True, error="", gate="")
    return report


def _backup_and_replace(staging, dest):
    """保留 .prev.bak 备份后原子替换目标；返回备份路径（无旧文件时为空串）。"""
    backup = ""
    if os.path.exists(dest):
        backup = dest + ".prev.bak"
        tmp_backup = backup + f".tmp-{os.getpid()}"
        shutil.copy2(dest, tmp_backup)
        os.replace(tmp_backup, backup)
    os.replace(staging, dest)
    return backup


def _resolve_target_from_config(config_path, candidate_exe=""):
    """升级目标：配置文件里的旧引擎路径（忽略环境变量，绝不改写外部 env 构建）或默认安装位。"""
    try:
        data = read_config(config_path or None)
    except (OSError, ValueError):
        data = {}
    configured = data.get("kiln_cli_exe", "") if isinstance(data, dict) else ""
    if isinstance(configured, str) and configured and os.path.isfile(configured):
        return os.path.abspath(configured)
    if candidate_exe:
        return os.path.abspath(candidate_exe)
    return near_workspace(os.path.join("artboard-tools", "Kiln-noGUI-CLI.exe"))


def _print_candidate_failure(report, staging, dest, config_path):
    print(f"[X] 候选引擎校验失败(门禁: {report.get('gate')})：{report.get('error')}")
    detail = report.get("detail") or ""
    if detail:
        print(f"    {str(detail)[:400]}")
    if report.get("version"):
        print(f"    候选版本: {report['version']}")
    if report.get("sha256"):
        print(f"    候选 sha256: {report['sha256']}")
    if report.get("expected_sha256"):
        print(f"    期望 sha256: {report['expected_sha256']}")
    if staging and os.path.isfile(staging):
        print(f"    隔离候选已保留供诊断: {staging}")
    print(f"    原引擎未被改动: {dest}")
    print(f"    配置未被改动: {config_path or 'config.json'}")
    gate = report.get("gate")
    return {"sha256": 3, "semver": 4, "selfcheck": 5, "sample_export": 6}.get(gate, 1)


def _describe_probe(probe_result):
    version = probe_result.get("version") or "?"
    status = probe_result.get("status")
    if status == "below_baseline":
        print(f"[!] 引擎版本 {version} 低于已知基线 {'.'.join(map(str, BASELINE))}"
              f"(当前发行版 {KILN_VERSION})。")
        print("    export.py 会按 below_baseline 禁用不支持的参数(如 --sampling)并给出降级提示；")
        print("    升级:python scripts/setup_kiln.py --force")
    else:
        print(f"[OK] 引擎版本 {version}(基线 {'.'.join(map(str, BASELINE))}，状态 {status})")
    if probe_result.get("is_prerelease"):
        print("[i] 预发布版已通过显式允许门槛启用")
    if probe_result.get("sha256"):
        print(f"    sha256: {probe_result['sha256']}")
    flags = probe_result.get("flags") or {}
    if flags:
        enabled = [name for name in ("sampling", "webgpu", "vector", "encoder") if flags.get(name)]
        print(f"    能力: {', '.join(enabled) if enabled else '仅基础导出'}")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(description="Kiln 引擎部署 / 升级")
    ap.add_argument("--from", dest="from_url", default=RELEASE_URL,
                    help="从 URL 下载 Kiln-noGUI-CLI.exe(默认 Kiln 仓库发行页最新资产)")
    ap.add_argument("--exe", dest="exe", default="",
                    help="指向已手动下载的 Kiln-noGUI-CLI.exe(跳过下载,校验后写入 config)")
    ap.add_argument("--sha256", dest="sha256", default="",
                    help="配合 --from/--exe 校验候选文件(默认:官方发行 URL 用内置 RELEASE_SHA256)")
    ap.add_argument("--force", action="store_true",
                    help="已装可用引擎时也重新下载/覆盖(升级路径)")
    ap.add_argument("--allow-prerelease", action="store_true",
                    help="显式允许预发布版 Kiln(等价 ARTBOARD_ALLOW_PRERELEASE_KILN=1)")
    ap.add_argument("--config", default="",
                    help="隔离使用的配置文件路径(默认正式 config.json)")
    args = ap.parse_args(argv)
    allow_prerelease = bool(args.allow_prerelease) or env_allows_prerelease()
    config_path = args.config or ""

    found = "" if args.force else probe(config_path)
    if args.force:
        print("[i] --force:忽略已装引擎,按 --exe / --from 重新部署")

    # ── 路径 A：使用手动指定的 --exe（隔离候选 + 4 门禁 + 原子替换）──────────
    if args.exe:
        if not os.path.isfile(args.exe):
            print(f"[X] --exe 指向的文件不存在: {args.exe}")
            return 2
        candidate_src = os.path.abspath(args.exe)
        dest = _resolve_target_from_config(config_path, candidate_src)
        if os.path.normcase(dest) != os.path.normcase(candidate_src) and os.path.isfile(dest):
            staging = staging_path_for(dest)
            try:
                shutil.copy2(candidate_src, staging)
            except OSError as exc:
                print(f"[X] 复制候选到隔离位置失败: {exc}")
                return 1
            validate_target = staging
        else:
            dest = candidate_src
            staging = ""
            validate_target = candidate_src
        expected = (args.sha256 or "").strip().lower()
        print(f"[i] 隔离候选: {validate_target}")
        report = validate_candidate(validate_target, expected_sha256=expected,
                                    allow_prerelease=allow_prerelease)
        if not report["ok"]:
            return _print_candidate_failure(report, staging, dest, config_path)
        backup = ""
        if validate_target != dest:
            backup = _backup_and_replace(validate_target, dest)
        write_config({"kiln_cli_exe": dest}, config_path)
        probe_result = report.get("probe") or {}
        print(f"[OK] sha256: {report.get('sha256')}" +
              ("（已与期望值一致）" if expected else "（已记录实际指纹，未提供期望值）"))
        print(f"[OK] 门禁 2/3/4 全部通过：SemVer/预发布门槛、export --help + selfcheck、样张导出")
        if report.get("sample"):
            print(f"[OK] 样张试跑: {report['sample'].get('width')}x{report['sample'].get('height')} "
                  f"PNG ({report['sample'].get('bytes')} 字节)")
        if backup:
            print(f"[OK] 旧引擎已备份: {backup}")
        print(f"[OK] 已原子切换引擎: {dest}")
        print(f"[OK] 已原子写入配置: {config_path or 'config.json'}")
        _describe_probe(probe_result)
        return 0

    # ── 路径 B：无 --exe，不强制升级且已有选中引擎 ──────────────────────────
    if not args.force and found:
        probe_result = probe_kiln_capabilities(found, allow_prerelease=allow_prerelease)
        if probe_result.get("prerelease_blocked"):
            print(f"[X] 预发布版引擎 {probe_result.get('version')} 默认不启用；"
                  "需显式 --allow-prerelease 或 ARTBOARD_ALLOW_PRERELEASE_KILN=1")
            return 4
        if probe_result.get("status") == "version_failed":
            print(f"[!] 引擎版本无法解析: {probe_result.get('error')}")
        elif probe_result.get("status") == "selfcheck_failed":
            print("[!] 引擎 selfcheck 未通过(通常仍可导出，建议人工确认)")
        _describe_probe(probe_result)
        write_config({"kiln_cli_exe": found}, config_path)
        print(f"[OK] Kiln 引擎:{found}")
        print(f"[OK] 已写入配置: {config_path or 'config.json'} (kiln_cli_exe)")
        return 0

    # ── 路径 C：下载安装 / 升级（先隔离候选，门禁通过才原子替换+写配置）──────
    if not args.from_url:
        print("[X] 未找到 Kiln 引擎。任选其一:")
        print("    1) 克隆上游并构建:git clone https://github.com/GreenChennai/Kiln")
        print("       cd Kiln && cargo build -p vb_kiln --release --bin kiln-cli")
        print("       产物:target/release/kiln-cli.exe(复制到 dist/Kiln-noGUI-CLI.exe)")
        print("    2) 从 Kiln 仓库发行页(https://github.com/GreenChennai/Kiln/releases)下载 Kiln-noGUI-CLI.exe 后:")
        print("       python setup_kiln.py --force --from <exe 直链>")
        return 1
    dest = _resolve_target_from_config(config_path)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    staging = staging_path_for(dest)
    want = (args.sha256 or "").strip().lower()
    if not want and args.from_url.rstrip("/") == RELEASE_URL.rstrip("/"):
        want = RELEASE_SHA256.lower()
    print(f"下载 {args.from_url} → 隔离候选 {staging}")
    if not want:
        print("  (非官方发行资产且未给 --sha256，将在门禁 1 记录实际指纹)")
    try:
        from _download import download
        download(
            args.from_url,
            staging,
            label="Kiln",
            manual_hint=(
                f"或手动下载 Kiln-noGUI-CLI.exe 后执行: python scripts/setup_kiln.py --exe <该文件路径>\n"
                "  · 离线/下载受阻兜底: 未装 Kiln 时 Artboard 仍可通过 Playwright(scripts/export_fallback.py) 导出静态 PNG/JPG/PDF"
            ),
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[X] 下载失败: {exc}")
        return 1
    report = validate_candidate(staging, expected_sha256=want,
                                allow_prerelease=allow_prerelease)
    if not report["ok"]:
        return _print_candidate_failure(report, staging, dest, config_path)
    try:
        backup = _backup_and_replace(staging, dest)
    except OSError as exc:
        print(f"[X] 原子替换失败: {exc}（原引擎保持不变）")
        return 1
    write_config({"kiln_cli_exe": dest}, config_path)
    print(f"[OK] sha256: {report.get('sha256')}")
    if backup:
        print(f"[OK] 旧引擎已备份: {backup}")
    print(f"[OK] Kiln 引擎:{dest}")
    print(f"[OK] 已原子写入配置: {config_path or 'config.json'} (kiln_cli_exe)")
    _describe_probe(report.get("probe") or {})
    return 0


if __name__ == "__main__":
    sys.exit(main())
