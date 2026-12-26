# -*- coding: utf-8 -*-
"""Artboard 环境部署：一键下载部署 Arachne 3D CLI（独立进程外工具，GPL-3.0-only）。

协议边界：
  - Artboard（ACL-1.0）仅通过子进程调用本机独立安装的 Arachne 可执行文件；
  - 绝不将 Arachne 源码或二进制放进 Artboard 仓库，统一部署到用户目录 ~/artboard-tools/arachne/。

用法：
  python setup_arachne.py                # 探测或从 GitHub Releases 自动下载并写入 config.json
  python setup_arachne.py --force        # 忽略已装版本，重新拉取最新发行版覆盖
  python setup_arachne.py --dir <目录>   # 指定部署目录（默认 ~/artboard-tools/arachne）
  python setup_arachne.py --from <URL>   # 从自定义 ZIP/EXE 直链下载
  python setup_arachne.py --exe <路径>   # 直接绑定手动下载好的 arachne.exe

来源与兜底：
  1. 自动查询 GitHub Releases API（AvroraCL/arachne），优先匹配 Windows x64 便携 ZIP / CLI 包；
  2. 通过 _download.py 自动附加 GitHub 加速镜像兜底 + 低速熔断；
  3. 若网络受限，仍可手动从 https://github.com/AvroraCL/arachne/releases 下载便携包后用 --exe 绑定。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from _config import cfg, write_config  # noqa: E402
from _download import download, github_mirror_urls  # noqa: E402

REPO = "AvroraCL/arachne"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
DEFAULT_DIR = os.path.join(os.path.expanduser("~"), "artboard-tools", "arachne")


def _probe_exe(exe_path: str) -> tuple[bool, str]:
    if not exe_path or not os.path.isfile(exe_path):
        return False, ""
    try:
        r = subprocess.run(
            [exe_path, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        if r.returncode == 0:
            lines = (r.stdout or r.stderr or "").strip().splitlines()
            return True, (lines[0].strip()[:120] if lines else "ok")
    except Exception:
        pass
    return False, ""


def _find_arachne_binary(root_dir: str) -> str:
    """在解压目录内递归定位 arachne CLI 可执行文件（优先原生 CLI）。"""
    root = Path(root_dir)
    if not root.is_dir():
        return ""
    preferred_names = ("arachne-cli.exe", "arachne.exe") if os.name == "nt" else ("arachne-cli", "arachne")
    candidates: list[tuple[int, str]] = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        low = p.name.lower()
        if low in preferred_names:
            # 优先 CLI 命名与浅层路径
            rank = (0 if "cli" in low else 1) * 100 + len(p.parts)
            candidates.append((rank, str(p.resolve())))
    if not candidates:
        return ""
    candidates.sort(key=lambda item: item[0])
    # 优先挑一个能通过 --version 的可执行文件
    for _, path in candidates:
        ok, _ = _probe_exe(path)
        if ok:
            return path
    return candidates[0][1]


def _pick_release_asset(assets: list[dict]) -> tuple[str, str]:
    """从 GitHub Release assets 列表中挑选最适合当前平台的便携压缩包或 CLI 包。"""
    scored: list[tuple[int, str, str]] = []
    is_win = os.name == "nt"
    for asset in assets or []:
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        if not name or not url:
            continue
        low = name.lower()
        if is_win:
            if not (low.endswith(".zip") or low.endswith(".exe")):
                continue
            # 跳过 macOS / Linux 包与校验文件
            if any(k in low for k in ("mac", "darwin", "apple", "arm64-apple", "linux", ".deb", ".dmg", ".sha256", "checksum")):
                continue
            score = 0
            if "cli" in low:
                score += 60
            if "portable" in low:
                score += 50
            if "win" in low or "windows" in low or "x64" in low or "x86_64" in low:
                score += 30
            if low.endswith(".zip"):
                score += 20
            if "setup" in low or "installer" in low:
                score -= 40
            scored.append((score, name, url))
        else:
            if sys.platform == "darwin" and any(k in low for k in ("mac", "darwin", "apple")) and low.endswith(".zip"):
                scored.append((50 + (20 if "cli" in low else 0), name, url))
            elif sys.platform.startswith("linux") and "linux" in low and (low.endswith(".tar.gz") or low.endswith(".zip")):
                scored.append((50 + (20 if "cli" in low else 0), name, url))
    if not scored:
        return "", ""
    scored.sort(key=lambda item: item[0], reverse=True)
    _, best_name, best_url = scored[0]
    return best_name, best_url


def _fetch_latest_release_asset() -> tuple[str, str, str]:
    """查询 GitHub Releases API 获取最新版本 tag 与下载直链。"""
    req = urllib.request.Request(
        API_LATEST,
        headers={"User-Agent": "artboard-skill", "Accept": "application/vnd.github+json"},
    )
    proxy = ""
    try:
        from _config import proxy_active
        proxy = proxy_active() or ""
    except Exception:
        proxy = ""

    openers = []
    if proxy:
        openers.append(urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})))
    openers.append(urllib.request.build_opener())

    last_err: Exception | None = None
    for opener in openers:
        try:
            with opener.open(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            tag = str(data.get("tag_name") or "").strip()
            name, url = _pick_release_asset(data.get("assets") or [])
            if url:
                return tag, name, url
        except Exception as exc:
            last_err = exc
            continue
    if last_err:
        raise RuntimeError(f"无法读取 GitHub Releases 列表（{last_err}）")
    raise RuntimeError("最新 Release 未包含适配当前系统的便携压缩包")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

    p = argparse.ArgumentParser(description="Arachne 3D CLI 一键部署（独立进程外工具，带 GitHub 镜像兜底）")
    p.add_argument("--dir", default="", help="部署目录（默认 ~/artboard-tools/arachne）")
    p.add_argument("--from", dest="from_url", default="", help="指定自定义下载直链（.zip 或 .exe）")
    p.add_argument("--exe", default="", help="直接绑定本机已下载的 arachne.exe")
    p.add_argument("--force", action="store_true", help="忽略已有配置重新下载/更新")
    args = p.parse_args()

    if args.exe:
        exe_abs = os.path.abspath(args.exe)
        if not os.path.isfile(exe_abs):
            print(f"[FAIL] --exe 指向的文件不存在: {exe_abs}")
            return 2
        ok, ver = _probe_exe(exe_abs)
        cfg_path = write_config({"arachne_cli": exe_abs})
        print(f"[OK] 已写入 {cfg_path}: {exe_abs}" + (f" ({ver})" if ok and ver else ""))
        return 0

    if not args.force:
        existing = cfg("arachne_cli")
        if existing and os.path.isfile(existing):
            ok, ver = _probe_exe(existing)
            if ok:
                print(f"[OK] Arachne 3D CLI 已就绪: {existing} ({ver})")
                return 0
        which_bin = shutil.which("arachne") or shutil.which("arachne.exe")
        if which_bin:
            ok, ver = _probe_exe(which_bin)
            if ok:
                write_config({"arachne_cli": which_bin})
                print(f"[OK] 已发现 PATH 中的 Arachne CLI: {which_bin} ({ver})")
                return 0

    target = os.path.abspath(args.dir or DEFAULT_DIR)
    os.makedirs(target, exist_ok=True)

    tag = ""
    asset_name = ""
    download_url = args.from_url.strip()
    if not download_url:
        print(f"[1/4] 查询 {REPO} 最新发行版…")
        try:
            tag, asset_name, download_url = _fetch_latest_release_asset()
            print(f"  命中发行版 {tag or 'latest'} · 资产：{asset_name}")
        except RuntimeError as exc:
            print(f"[FAIL] {exc}")
            print(f"  手动兜底：请前往 {RELEASES_PAGE} 下载 Windows 便携版 ZIP，解压后执行：")
            print("    python scripts/setup_arachne.py --exe <解压目录>\\arachne.exe")
            return 1
    else:
        asset_name = os.path.basename(download_url.split("?")[0]) or "arachne.zip"

    is_zip = asset_name.lower().endswith(".zip")
    tmp_path = os.path.join(target, "_arachne_download.zip" if is_zip else "arachne.exe")

    print(f"[2/4] 下载 {asset_name}（支持 GitHub 加速镜像自动兜底）…")
    try:
        download(
            download_url,
            tmp_path,
            label=f"Arachne {tag}".strip(),
            mirrors=github_mirror_urls(download_url),
            manual_hint=(
                f"请手动访问 {RELEASES_PAGE} 下载便携包，解压后在 Artboard Studio「设置 → 环境与路径」中浏览选择 arachne.exe；\n"
                "    未安装 Arachne 时，Artboard 仍可正常使用内置 Three.js 3D 管线（three_studio.py）"
            ),
        )
    except RuntimeError as exc:
        print(f"[FAIL] {exc}")
        return 1

    final_exe = ""
    if is_zip:
        print("[3/4] 解压 Arachne 便携包…")
        try:
            with zipfile.ZipFile(tmp_path) as zf:
                zf.extractall(target)
        except (zipfile.BadZipFile, OSError) as exc:
            print(f"[FAIL] 解压失败: {exc}")
            return 1
        finally:
            if os.path.isfile(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
        final_exe = _find_arachne_binary(target)
    else:
        final_exe = tmp_path

    if not final_exe or not os.path.isfile(final_exe):
        print(f"[FAIL] 已解压到 {target}，但未找到 arachne.exe / arachne-cli.exe")
        print(f"  请检查 {target} 目录内容，并在 Studio「设置 → 环境与路径」手动指定可执行文件路径。")
        return 1

    print("[4/4] 校验 Arachne CLI 并写入 config.json…")
    ok, ver = _probe_exe(final_exe)
    cfg_path = write_config({"arachne_cli": final_exe})
    if ok:
        print(f"[OK] Arachne 3D CLI 部署完成: {final_exe} ({ver})，已写入 {cfg_path}")
    else:
        print(f"[OK] 已保存路径到 {cfg_path}: {final_exe}（--version 探测未返回版本号，请确认可执行权限）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
