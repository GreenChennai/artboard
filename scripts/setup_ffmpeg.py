"""artboard 环境部署:一键下载部署 FFmpeg + FFprobe(Windows)。

用法:
  python setup_ffmpeg.py                # 检查并部署;路径写回 config.json
  python setup_ffmpeg.py --dir D:\tools # 指定部署目录
  python setup_ffmpeg.py --exe <路径>   # 使用已手动下载的 ffmpeg.exe

来源与兜底:
  1. 主源: gyan.dev essentials 构建(官方认可发行渠道,免费)
  2. 兜底: GitHub BtbN/FFmpeg-Builds 自动构建(+ _download.py 内置 GitHub 镜像加速)
  3. 同时提取 ffmpeg.exe 与 ffprobe.exe(解锁高质量 GIF 与 MP4 核验)
  4. 若全部网络源不可达: Artboard 静态导出不受影响,GIF 仍可用 Pillow 自动降级。
"""

import argparse
import os
import shutil
import sys
import zipfile

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
from _config import cfg, write_config  # noqa: E402
from _download import download, github_mirror_urls  # noqa: E402

SOURCE_ZIP = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
FALLBACK_ZIPS = [
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
]
DEFAULT_DIR = os.path.join(os.path.expanduser("~"), "artboard-tools", "ffmpeg")


def ok(path: str) -> bool:
    if not path:
        return False
    exe = path if path.lower().endswith(".exe") else os.path.join(path, "ffmpeg.exe")
    return os.path.isfile(exe)


def write_config_ffmpeg(path: str) -> str:
    exe = path if path.lower().endswith(".exe") else os.path.join(path, "ffmpeg.exe")
    return write_config({"ffmpeg": exe})


def _extract_binaries(zip_path: str, target: str) -> tuple[str, str]:
    """从压缩包中提取 ffmpeg.exe 与 ffprobe.exe(若存在)到 target 根目录。"""
    ffmpeg_out = ""
    ffprobe_out = ""
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            norm = info.filename.replace("\\", "/").lower()
            if norm.endswith("/ffmpeg.exe") or norm == "ffmpeg.exe":
                if not ffmpeg_out:
                    dst = os.path.join(target, "ffmpeg.exe")
                    with z.open(info) as src, open(dst, "wb") as out:
                        shutil.copyfileobj(src, out)
                    ffmpeg_out = dst
            elif norm.endswith("/ffprobe.exe") or norm == "ffprobe.exe":
                if not ffprobe_out:
                    dst = os.path.join(target, "ffprobe.exe")
                    with z.open(info) as src, open(dst, "wb") as out:
                        shutil.copyfileobj(src, out)
                    ffprobe_out = dst
            if ffmpeg_out and ffprobe_out:
                break
    return ffmpeg_out, ffprobe_out


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="FFmpeg + FFprobe 一键部署(带多源镜像兜底)")
    p.add_argument("--dir", default="", help="指定部署目录")
    p.add_argument("--exe", default="", help="指向已手动下载的 ffmpeg.exe")
    p.add_argument("--force", action="store_true", help="忽略已有配置重新部署")
    args = p.parse_args()

    if args.exe:
        exe_abs = os.path.abspath(args.exe)
        if not os.path.isfile(exe_abs):
            print(f"[FAIL] --exe 指向的文件不存在: {exe_abs}")
            return 2
        cfg_path = write_config_ffmpeg(exe_abs)
        print(f"[OK] 已写入 {cfg_path}: {exe_abs}")
        return 0

    if not args.force:
        existing = cfg("ffmpeg")
        if existing and os.path.isfile(existing):
            probe = os.path.join(os.path.dirname(existing), "ffprobe.exe")
            print(f"[OK] ffmpeg 已就绪: {existing}" + (" (含 ffprobe)" if os.path.isfile(probe) else " (未发现同目录 ffprobe.exe)"))
            return 0
        which_ff = shutil.which("ffmpeg")
        if which_ff:
            print(f"[OK] ffmpeg 在 PATH 上: {which_ff}")
            return 0

    target = args.dir or DEFAULT_DIR
    print("[1/3] 下载 ffmpeg essentials(约 80MB,支持 gyan.dev + GitHub 镜像自动兜底)…")
    os.makedirs(target, exist_ok=True)
    tmp_zip = os.path.join(target, "_ff.zip")

    mirrors: list[str] = []
    for fb in FALLBACK_ZIPS:
        mirrors.append(fb)
        mirrors.extend(github_mirror_urls(fb))

    try:
        download(
            SOURCE_ZIP,
            tmp_zip,
            label="ffmpeg",
            mirrors=mirrors,
            manual_hint=(
                "或运行 `winget install Gyan.FFmpeg` 后重跑 `python scripts/configure.py detect`；\n"
                "    未装 FFmpeg 不影响静态海报导出，GIF 会自动用 Pillow 兜底"
            ),
        )
    except RuntimeError as exc:
        print(f"[FAIL] {exc}")
        return 1

    print("[2/3] 解压并提取 ffmpeg.exe 与 ffprobe.exe…")
    try:
        try:
            final_ff, final_probe = _extract_binaries(tmp_zip, target)
        finally:
            if os.path.isfile(tmp_zip):
                os.remove(tmp_zip)
    except (zipfile.BadZipFile, OSError) as exc:
        print(f"[FAIL] 解压失败: {exc}")
        return 1
    if not final_ff:
        print("[FAIL] 包内未找到 ffmpeg.exe(发行版结构可能变化)")
        return 1

    path = write_config_ffmpeg(final_ff)
    probe_note = f" + ffprobe: {final_probe}" if final_probe else " (包内不含 ffprobe.exe)"
    print(f"[3/3] 完成!ffmpeg 已部署并写入 {path}: {final_ff}{probe_note}")
    print("  · GIF 走高质量调色板编码,MP4 视频导出与核验解锁。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
