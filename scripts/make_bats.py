"""artboard 一键导出批处理生成:给 src/ 下每个 HTML 生成一个双击即出图的 .bat。

用法:
  python make_bats.py <项目目录>              # 扫 <项目>/src/*.html
  python make_bats.py <项目目录>/src          # 也可直接给 src 目录
  python make_bats.py <项目目录> --formats PNG,PDF,GIF
  python make_bats.py <项目目录> --embed      # 兼容旧参数，回退由共享交付入口控制

产物:
  <项目>/src/导出-<名字>.bat     —— 双击即导出该张 HTML,不必再叫 Agent
  (配合 scaffold.py 投放的 <项目>/src/导出.py 使用:那个是批量导全部,
   这些 bat 是单个导一张)

细节:
- 画布参数(width/height/scale/print)从 <项目>/project.json 读,不写死;
- HTML 含 @keyframes 且能找到 ffmpeg → 自动追加 GIF / MP4;
- project.json 里 "print": true → 追加 --cmyk(CMYK PDF + TIFF);
- bat 里写死当前 Python 解释器与 export.py 的绝对路径(双击运行时
  系统 PATH 里通常没有 python);
- 已存在的同名 bat 直接覆盖(幂等)。
"""

import argparse
import json
import os
from pathlib import Path
import sys

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
from _runtime import tool
from _delivery import FORMATS

EXPORT_PY = os.path.join(SCRIPTS, "export.py")

BAT_HEAD = """@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
"""

BAT_TAIL_OK = """
echo.
echo [OK] 已导出到 ..\\export\\
pause
"""

BAT_TAIL_FAIL = """
echo.
echo [FAIL] 导出失败,看上面 JSON 里的 hint 字段。
pause
exit /b 1
"""


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def project_of(src_dir: str) -> str:
    return os.path.dirname(src_dir) if os.path.basename(src_dir) == "src" else src_dir


def read_project(proj: str) -> dict:
    pj = os.path.join(proj, "project.json")
    if not os.path.isfile(pj):
        return {}
    try:
        with open(pj, encoding="utf-8") as f:
            j = json.load(f)
        return j if isinstance(j, dict) else {}
    except (OSError, ValueError) as exc:
        print(f"△ project.json 读取失败({exc}),用默认 1080 / scale 2")
        return {}


def ffmpeg_path() -> str:
    return tool('ffmpeg')


def steps_for(html_text: str, formats: list[str], is_print: bool) -> list[tuple[str, list[str]]]:
    """返回 [(产物后缀, 传给 export.py 的额外参数)]。"""
    out = []
    for fmt in formats:
        fmt = fmt.strip().upper()
        if not fmt:
            continue
        if fmt not in FORMATS:
            raise ValueError('不支持的导出格式')
        if fmt not in ('GIF','MP4'):
            out.append((fmt.lower(), ["--format", fmt]))
        elif fmt in ("GIF", "MP4"):
            fps = "25" if fmt == "GIF" else "30"
            out.append((fmt.lower(), ["--format", fmt, "--fps", fps, "--default-duration", "6"]))
    # 动图:仅在 HTML 真有动画且 ffmpeg 在时才加
    if "@keyframes" in html_text and ffmpeg_path():
        for fmt, extra in (("gif", ["--format", "GIF", "--fps", "25", "--default-duration", "6"]),
                           ("mp4", ["--format", "MP4", "--fps", "30", "--default-duration", "6"])):
            if fmt not in [s for s, _ in out]:
                out.append((fmt, extra))
    return out


def _q(s: str) -> str:
    if any(ch in s for ch in ('"', '\r', '\n')):
        raise ValueError('非法批处理参数')
    return '"' + s.replace('%','%%') + '"'


def _cmd(py: str, opts: list[tuple[str, str]]) -> str:
    """拼 `python <脚本> --k v …`。opts 里值为空串的当**开关**(只写 --k)。"""
    parts = [_q(sys.executable), '-I', _q(py)]
    for k, v in opts:
        parts.append(k)
        if v != "":
            parts.append(_q(v))
    return " ".join(parts)


def build_bat(name: str, steps, width: int, height: int, scale: int,
              is_print: bool, embed_fallback: bool, source_suffix='.html') -> str:
    lines = [BAT_HEAD]
    for ext, extra in steps:
        opts = [("--source", name+source_suffix),
                ("--output", f"..\\export\\{name}.{ext}"),
                ("--width", str(width)), ("--scale", str(scale))]
        opts += [(extra[i], extra[i + 1]) for i in range(0, len(extra), 2)]
        if height:
            opts.append(("--height", str(height)))
        if is_print and ext == "png":
            opts.append(("--cmyk", ""))          # 开关参数,无值

        lines.append(f'echo [{ext.upper()}] {_q(name+"."+ext)} ...')
        lines.append(_cmd(EXPORT_PY, opts))
        lines.append("if errorlevel 1 (")
        # 自动兜底由统一入口校验，不允许批处理绕过正文失败。
        lines.append("  goto :fail")
        lines.append(")")
    lines.append(BAT_TAIL_OK)
    lines.append("exit /b 0")
    lines.append(":fail")
    lines.append(BAT_TAIL_FAIL)
    return "\n".join(lines)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

    p = argparse.ArgumentParser(description="给每个 HTML 生成双击即出图的 bat")
    p.add_argument("project", help="项目目录(或直接给 src/ 目录)")
    p.add_argument("--formats", default="PNG,PDF",
                   help="每种格式出一个产物,逗号分隔;默认 PNG,PDF")
    p.add_argument("--embed", action="store_true",
                   help="兼容旧调用；统一入口负责校验和可用的位图回退")
    args = p.parse_args()

    src_dir = os.path.abspath(args.project)
    if os.path.basename(src_dir) != "src":
        cand = os.path.join(src_dir, "src")
        src_dir = cand if os.path.isdir(cand) else src_dir
    if not os.path.isdir(src_dir):
        emit({"ok": False, "error": "NO_SRC", "detail": src_dir,
              "hint": "参数应是项目目录(内含 src/),或直接给 src/ 目录"})
        return 2

    proj = project_of(src_dir)
    formats = [v.strip().upper() for v in args.formats.split(',') if v.strip()]
    if not formats or any(v not in FORMATS for v in formats):
        emit({'ok':False,'error':'BAD_FORMAT'}); return 2
    for folder in (src_dir, os.path.join(proj,'export')):
        if Path(folder).resolve() != Path(folder):
            emit({'ok':False,'error':'INVALID_PROJECT'}); return 2
    meta = read_project(proj)
    width = int(meta.get("width") or 1080)
    height = int(meta.get("height") or 0)
    scale = int(meta.get("scale") or 2)
    is_print = bool(meta.get("print"))
    out_dir = os.path.join(proj, "export")
    os.makedirs(out_dir, exist_ok=True)

    htmls = sorted(f for f in os.listdir(src_dir)
                   if f.lower().endswith((".html", ".htm"))
                   and not f.startswith("导出"))
    if not htmls:
        emit({"ok": False, "error": "NO_HTML", "detail": src_dir})
        return 1

    made = []
    for fn in htmls:
        name = os.path.splitext(fn)[0]
        try:
            with open(os.path.join(src_dir, fn), encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except OSError:
            text = ""
        selected = list(dict.fromkeys(formats))
        if meta.get('duration') or 'artboard-clock.js' in text:
            selected += [f for f in ('GIF','MP4') if f not in selected]
        steps = steps_for(text, selected, is_print)
        for ext, flags in steps:
            if '--fps' in flags and meta.get('fps'): flags[flags.index('--fps')+1]=str(int(meta['fps']))
        bat = os.path.join(src_dir, f"导出-{name}.bat")
        if Path(bat).is_symlink() or (os.path.exists(bat) and os.stat(bat).st_nlink>1):
            emit({'ok':False,'error':'INVALID_OUTPUT_PATH'}); return 2
        with open(bat, 'w', encoding='utf-8', newline='\r\n') as f:
            f.write(build_bat(name, steps, width, height, scale, is_print, args.embed, Path(fn).suffix))
        made.append(bat)

    emit({"ok": True, "project": proj, "src": src_dir, "export": out_dir,
          "count": len(made), "bats": made,
          "canvas": {"width": width, "height": height, "scale": scale,
                     "print": is_print}})
    return 0


if __name__ == "__main__":
    sys.exit(main())
