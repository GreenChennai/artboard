"""artboard 任务预检:渲染环境一次查清,输出人类可读清单 + 单行 JSON。

检查项与严重级:
  FATAL — config.json 无法解析,或 Kiln 与兜底浏览器双双缺失:无法出图,终止。
  WARN  — Kiln 缺失(走兜底)、ffmpeg 缺失(GIF 降级 Pillow、MP4 不可用)。
  WARN  — 字体/vendor 资产缺失:提示补齐。

用法: python scripts/preflight.py      # 无参数;--help 看用法
退出码: 0=可开工; 1=存在 FATAL。
"""

import argparse
import json
import os
import shutil
import sys

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
from _config import cfg, cfg_raw, config_error, near_workspace  # noqa: E402
from _paths import find_chrome, find_edge  # noqa: E402

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_KILN = near_workspace(os.path.join("Kiln", "target", "release", "kiln-cli.exe"))  # 独立 Kiln 仓库兜底探测
DEFAULT_VQA = near_workspace("VQA")

FONT_EXTS = (".ttf", ".otf", ".woff", ".woff2", ".ttc", ".otc")


def emit(results: list[dict]) -> None:
    print(json.dumps({"items": results}, ensure_ascii=False))


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    # 只有 -h/--help 这一个参数:本预检不带选项,但 `--help` 必须能秒回用法,
    # 不能再被当成"跑一遍完整预检"(README 承诺"权威参数 = 各脚本 --help")。
    ap = argparse.ArgumentParser(
        description="artboard 任务预检:渲染环境一次查清并确保 Artboard Studio 桌面快捷方式(人类可读清单 + 单行 JSON)",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version="artboard preflight")
    ap.add_argument("--no-shortcut", action="store_true",
                    help="跳过在桌面自动创建 Artboard Studio 快捷方式")
    cli_args = ap.parse_args()
    results: list[dict] = []

    def add(name: str, level: str, detail: str, hint: str = "") -> None:
        results.append({"check": name, "level": level, "detail": detail, "hint": hint})
        mark = {"FATAL": "✗", "WARN": "△", "PASS": "✓"}[level]
        line = f"{mark} [{level:<5}] {name}: {detail}"
        if hint:
            line += f"\n         ↳ {hint}"
        print(line)

    # 0. config.json 可解析性(解析失败时 cfg() 全部回落默认值,必须先报)
    cfg_err = config_error()
    if cfg_err:
        add("config.json", "FATAL", f"解析失败({cfg_err})",
            f"修正 {os.path.join(SKILL_DIR, 'config.json')} 后重跑;"
            "当前所有配置按默认值运行,排查结果不可信")

    # 1. Kiln(v1.9 起的唯一导出引擎,与 export.py 的选用顺序一致)
    from _runtime import discover
    runtime = discover({} if cfg_err else None)
    cli = runtime['kiln_cli_exe']['path']
    has_cli = runtime['kiln_cli_exe']['available']
    if has_cli:
        add("Kiln", "PASS", f"CLI 单文件 {cli}")
    else:
        add("Kiln", "WARN", "未找到(kiln_cli_exe 未配置)",
            "跑 scripts/setup_kiln.py 部署;或设 ARTBOARD_KILN_CLI 指向 "
            "Kiln-noGUI-CLI.exe;或仅用 export_fallback.py 兜底(需 playwright)")

    # 1.5 Arachne 3D(可选增强;缺失仅 WARN,可优雅降级)
    if runtime['arachne_cli']['available']:
        add("Arachne 3D", "PASS", f"CLI {runtime['arachne_cli']['path']}")
    else:
        add("Arachne 3D", "WARN", "未找到(可选，不阻断)",
            "可降级用 scripts/three_studio.py、tools/material-viewer 或 references/depth-3d.md；"
            "需要原生 Arachne 3D 时设 ARTBOARD_ARACHNE_CLI / ARACHNE_BIN 或放入 artboard-tools/arachne.exe")

    # 2. 系统浏览器(主路径与兜底都依赖;含用户级安装的 Chrome)
    if runtime['chromium']['available']:
        add("浏览器内核", "PASS", runtime['chromium']['path'])
    else:
        add("浏览器内核", "FATAL", "未找到 Edge/Chrome", "安装 Microsoft Edge 后重试")

    # 3. 主入口解码和内容核验依赖；文档类缺项不阻止位图创作。
    optional = ('pypdfium2', 'requests', 'qrcode')
    for module in ('playwright', 'PIL', 'numpy', *optional):
        try:
            __import__(module)
            add(module, 'PASS', '可导入')
        except (ImportError, OSError):
            add(module, 'WARN' if module in optional else 'FATAL',
                '不能加载', '在当前解释器运行 python -m pip install -r requirements.txt')

    # 4. ffmpeg(动图)
    # WPI 已于 artboard v1.9 退役,不再从 WPI 检出目录兜底探测;
    # 只认配置/环境变量/PATH,变量名统一 ARTBOARD_FFMPEG
    # (WPI_FFMPEG 仅为旧环境兼容保留)
    ffmpeg = runtime['ffmpeg']['path'] if runtime['ffmpeg']['available'] else None
    if ffmpeg:
        add("ffmpeg", "PASS", str(ffmpeg))
    else:
        add("ffmpeg", "WARN", "未找到",
            "GIF 将用 Pillow 回退(质量略降)、MP4 不可用。"
            "提供 ffmpeg.exe 路径后设置环境变量 ARTBOARD_FFMPEG")

    from _delivery import find_probe
    probe = find_probe(ffmpeg)
    add('ffprobe', 'PASS' if probe else 'WARN', probe or '缺少 MP4 核验工具')
    gs = os.environ.get('ARTBOARD_GS', '')
    gs_ok = os.path.isabs(gs) and os.path.isfile(gs)
    add('EPS 核验', 'PASS' if gs_ok else 'WARN', '已指定解码器' if gs_ok else '含文字的 EPS 需指定 ARTBOARD_GS')

    # 5. 字体库
    fonts_dir = os.path.join(SKILL_DIR, "fonts")
    if os.path.isdir(fonts_dir):
        fams = sorted(d for d in os.listdir(fonts_dir)
                      if os.path.isdir(os.path.join(fonts_dir, d))
                      and not d.startswith("."))
        loaded = [f for f in fams if any(
            fn.lower().endswith(FONT_EXTS)
            for fn in os.listdir(os.path.join(fonts_dir, f)))]
        manifest: dict = {}
        manifest_path = os.path.join(fonts_dir, "download.json")
        if os.path.isfile(manifest_path):
            try:
                with open(manifest_path, encoding="utf-8") as _f:
                    manifest = json.load(_f)
            except (OSError, ValueError) as _exc:
                add("字体库清单", "WARN", f"download.json 解析失败: {_exc}",
                    "重新拉取技能仓库,或按需跑 fetch_font.py")
        missing = [d for d, e in manifest.items() if not d.startswith("_") and any(
            not os.path.isfile(os.path.join(fonts_dir, d, f))
            for f in e.get("files", []))]
        add("字体库", "PASS" if loaded else "WARN",
            f"{len(loaded)} 款在位" + (f",缺 {len(missing)} 款: {', '.join(missing)}" if missing else ""),
            "缺的跑 scripts/fetch_font.py --all 一键补齐（或 <目录名> 按需下载）" if missing else
            ("渲染将回退系统字体" if not loaded else ""))
    else:
        add("字体库", "WARN", "fonts/ 目录不存在", "静态海报仍可用系统字体渲染")

    # 6. vendor 资产
    vendor = os.path.join(SKILL_DIR, "assets", "vendor")
    for name in ("echarts.min.js", "gsap.min.js"):
        p = os.path.join(vendor, name)
        add(f"vendor/{name}", "PASS" if os.path.isfile(p) else "WARN",
            "就绪" if os.path.isfile(p) else "缺失(图表/动图场景需要)",
            "" if os.path.isfile(p) else "从 cdn 下载: echarts@5 / gsap@3 dist 单文件")

    # 7. 素材体系
    import importlib.util
    if importlib.util.find_spec("rembg"):
        add("rembg(抠图)", "PASS", "可导入")
    else:
        add("rembg(抠图)", "WARN", "未安装",
            "pip install \"rembg[cpu]\" —— 需要抠图/贴纸化的素材任务必装")
    keys = {"Pexels": cfg("pexels_key"), "Pixabay": cfg("pixabay_key")}
    if any(keys.values()):
        add("图库 key", "PASS", ", ".join(k for k, v in keys.items() if v) + "(config.json/环境变量)")
    else:
        add("图库 key", "WARN", "未配置 Pexels/Pixabay key",
            "找图将仅有爬虫通道(素材自动带「版权风险-」前缀);"
            "在 config.json 填 pexels_key/pixabay_key 启用授权干净的图库源")

    # 7.3 代理(0927 迭代:proxy_enabled 默认关;开=下载走 proxy)
    _pa_on = str(cfg_raw("proxy_enabled", False)).strip().lower() in ("1", "true", "yes", "on")
    _pa_addr = cfg("proxy")
    add("代理", "PASS",
        ("开 → " + ("已配置（地址隐藏）" if _pa_addr else "未填地址(等于直连)")) if _pa_on else "关(默认,全部直连)",
        None if _pa_on or _pa_addr else
        "国内网络拉取海外素材/模型失败时:config.json 填 proxy 并把 proxy_enabled 设为 true")

    # 7.3.1 MCP / Bridge 通道(默认关闭;开启见 references/mcp-assets.md)
    mcp_on = cfg("mcp_enabled")
    # bridge_port 的 0 = 随机端口(config.example.json 的约定);cfg() 现在会把
    # JSON 数字回传成字符串("0" 是真值),所以这里必须按整数判 >0,不能按真值判。
    try:
        fixed_port = int(cfg("bridge_port", 0) or 0)
    except (TypeError, ValueError):
        fixed_port = 0
    add("MCP/Bridge 通道", "PASS",
        ("已启用" if mcp_on else "未启用(默认)")
        + (f";Bridge 固定端口 {fixed_port}" if fixed_port else ";Bridge 随机端口"),
        '此项只表示本机设置；宿主仍需明确授权工作区、联网与 Bridge，见 references/mcp-assets.md')

    # 7.4 视觉模式(Agent 视觉优先 vs 本地模型强制)
    vmode = cfg("vision_mode", "auto")
    add("视觉模式", "PASS",
        f"{vmode}" + ("(Agent 视觉优先,本地 VQA/OCR 为备选)" if vmode == "auto"
                      else "(强制本地 VQA/OCR)") if vmode in ("auto", "local") else f"未知值 {vmode}(按 auto 处理)")

    # 7.5 VQA(看图理解)
    vqa = cfg("vqa_path", DEFAULT_VQA)
    if vqa and os.path.isdir(vqa):
        add("VQA", "PASS", vqa)
    else:
        add("VQA", "WARN", "未找到(vqa_path)",
            "看图理解素材内容时将退回 Agent 自身视觉能力;在 config.json 填 vqa_path 启用本地 VQA")
    illo = os.path.join(SKILL_DIR, "assets", "illustrations")
    packs = [d for d in os.listdir(illo) if os.path.isdir(os.path.join(illo, d))] \
        if os.path.isdir(illo) else []
    add("插画包", "PASS" if packs else "WARN",
        f"{len(packs)} 套: {', '.join(packs)}" if packs else "assets/illustrations/ 为空",
        "" if packs else "人物/吉祥物插画兜底不可用")

    # 8. Artboard Studio 桌面快捷方式（便于用户一键双击拉起工作台）
    skip_sc = cli_args.no_shortcut or os.environ.get("ARTBOARD_SKIP_SHORTCUT", "").strip().lower() in ("1", "true", "yes")
    if not skip_sc:
        sc_ok, sc_detail, sc_hint = _ensure_studio_desktop_shortcut(SKILL_DIR)
        add("Artboard Studio 桌面快捷方式", "PASS" if sc_ok else "WARN", sc_detail, sc_hint)

    emit(results)
    fatal = [r for r in results if r["level"] == "FATAL"]
    warns = [r for r in results if r["level"] == "WARN"]
    pass_n = len(results) - len(fatal) - len(warns)

    # 环境自检报告(人类可读)
    print()
    print("═" * 62)
    print(" artboard 环境自检报告")
    print("═" * 62)
    print(f"  就绪  {pass_n:>2} 项   △ 待补 {len(warns):>2} 项   ✗ 阻断 {len(fatal):>2} 项")
    if fatal:
        for r in fatal:
            print(f"  ✗ {r['check']}: {r['detail']}")
            if r["hint"]:
                print(f"     ↳ {r['hint']}")
    if warns:
        for r in warns:
            print(f"  △ {r['check']}: {r['detail']}")
            if r["hint"]:
                print(f"     ↳ {r['hint']}")
    print("─" * 62)
    # 能力结论(按任务类型)
    def has(name):
        return any(r["check"] == name and r["level"] == "PASS" for r in results)
    caps = []
    caps.append(('静态海报', not fatal and (has_cli or runtime['kiln_cli_exe']['source']=='auto')))
    caps.append(('动图 GIF', not fatal and has_cli))
    caps.append(('MP4 视频', not fatal and has_cli and has('ffmpeg') and has('ffprobe')))
    caps.append(('PDF/AI 核验', not fatal and has_cli and has(optional[0])))
    caps.append(("抠图/贴纸", has("rembg(抠图)")))
    caps.append(("授权图库", has("图库 key")))
    caps.append(('二维码', has('qrcode')))
    caps.append(("VQA 看图", has("VQA")))
    line = " · ".join(f"{'✓' if ok else '✗'}{name}" for name, ok in caps)
    print(f"  能力: {line}")
    if fatal:
        print("  结论: 存在阻断项,先按上面提示处理后开工。")
    elif warns:
        print("  结论: 可开工;待补项按需处理(不阻断当前任务)。")
    else:
        print("  结论: 环境全就绪,可直接开工。")
    print("═" * 62)
    return 1 if fatal else 0


def _ensure_studio_desktop_shortcut(skill_dir: str) -> tuple[bool, str, str]:
    """Ensure a clickable 'Artboard Studio' desktop shortcut exists (idempotent across Win/macOS/Linux)."""
    import subprocess
    home = os.path.expanduser("~")
    desktop = os.path.join(home, "Desktop")
    if sys.platform == "win32":
        # Prefer Windows Shell Desktop path (handles OneDrive & custom folder redirection)
        try:
            r_desk = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
                capture_output=True, text=True, timeout=8,
            )
            shell_desk = (r_desk.stdout or "").strip()
            if shell_desk and os.path.isdir(shell_desk):
                desktop = shell_desk
        except Exception:  # noqa: BLE001
            pass
        if not os.path.isdir(desktop):
            od = os.path.join(home, "OneDrive", "Desktop")
            if os.path.isdir(od):
                desktop = od
    if not os.path.isdir(desktop):
        return False, "未找到桌面目录", "可手动启动 tools/studio-tray/artboard-studio-tray.exe 或 tools/studio/studio_server.py --open"

    tray_exe = os.path.join(skill_dir, "tools", "studio-tray", "artboard-studio-tray.exe")
    studio_py = os.path.join(skill_dir, "tools", "studio", "studio_server.py")

    try:
        if sys.platform == "win32":
            lnk_path = os.path.join(desktop, "Artboard Studio.lnk")
            if os.path.isfile(tray_exe):
                target = tray_exe
                arguments = ""
            else:
                py_exe = sys.executable
                pyw_exe = os.path.join(os.path.dirname(py_exe), "pythonw.exe")
                target = pyw_exe if os.path.isfile(pyw_exe) else py_exe
                arguments = f'"{studio_py}" --open'
            icon_ico = os.path.join(skill_dir, "assets", "brand", "artboard-logo.ico")
            icon_line = (
                f"$sc.IconLocation = '{icon_ico.replace(chr(39), chr(39)*2)},0'; "
                if os.path.isfile(icon_ico) else ""
            )
            ps = (
                "$ws = New-Object -ComObject WScript.Shell; "
                f"$sc = $ws.CreateShortcut('{lnk_path.replace(chr(39), chr(39)*2)}'); "
                f"$sc.TargetPath = '{target.replace(chr(39), chr(39)*2)}'; "
                f"$sc.Arguments = '{arguments.replace(chr(39), chr(39)*2)}'; "
                f"$sc.WorkingDirectory = '{skill_dir.replace(chr(39), chr(39)*2)}'; "
                f"{icon_line}"
                "$sc.Description = 'Artboard Studio 工作台'; "
                "$sc.Save()"
            )
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=15)
            if r.returncode == 0 and os.path.isfile(lnk_path):
                return True, f"已就绪 ({lnk_path})", ""
            return False, "创建 Windows 快捷方式失败", "可手动双击 tools/studio-tray/artboard-studio-tray.exe 启动"
        if sys.platform == "darwin":
            cmd_path = os.path.join(desktop, "Artboard Studio.command")
            content = f'#!/bin/bash\ncd "{skill_dir}"\n"{sys.executable}" "{studio_py}" --open\n'
            with open(cmd_path, "w", encoding="utf-8") as fh:
                fh.write(content)
            os.chmod(cmd_path, 0o755)
            return True, f"已就绪 ({cmd_path})", ""
        desk_path = os.path.join(desktop, "Artboard Studio.desktop")
        content = (
            "[Desktop Entry]\nType=Application\nName=Artboard Studio\n"
            f'Exec="{sys.executable}" "{studio_py}" --open\n'
            f"Path={skill_dir}\nTerminal=false\n"
        )
        with open(desk_path, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.chmod(desk_path, 0o755)
        return True, f"已就绪 ({desk_path})", ""
    except Exception as exc:  # noqa: BLE001
        return False, f"创建异常 ({type(exc).__name__})", "可手动启动 tools/studio/studio_server.py --open"


if __name__ == "__main__":
    sys.exit(main())
