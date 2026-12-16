"""artboard 真 3D 工作台：离线 Three.js 渲染 / 嵌入 / 预设目录。

用法:
  python scripts/three_studio.py list
  python scripts/three_studio.py render --preset glass-ring --out glass.png
  python scripts/three_studio.py render --preset text-3d --text "声波" --material gold \
         --lighting dark-rim --transparent --out text3d.png
  python scripts/three_studio.py render --model product.glb --lighting studio-soft --out product.png
  python scripts/three_studio.py render --script my_scene.js --out custom.png
  python scripts/three_studio.py embed --preset text-3d --text "声波" --material gold --project <项目目录>

契约:
  - stdout 仅输出单行 UTF-8 JSON；失败时 {"ok":false,"error":"..."} 且退出码 1（fail-closed）。
  - 纯离线：只读取 vendor/three/ 本地文件（three.js r187，MIT），零 CDN / 零裸模块名。
  - 浏览器由 _map_common.launch_kwargs 探测（VB_BROWSER_PATH > Chrome/Edge > Playwright），
    WebGL 固定带 --enable-unsafe-swiftshader --use-angle=swiftshader 软光栅参数。
  - 确定性：同一 --time 与同一输入 → 同像素；动画是 t 的纯函数，无 wall-clock RAF 漂移。
  - 默认 --transparent 输出 RGBA 透明底 PNG，可直接叠进海报；--bg <hex> 输出不透明棚拍底。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import shutil
import sys
import threading
import time as _time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

VENDOR = ROOT / "vendor" / "three"
CLOCK_JS = ROOT / "assets" / "vendor" / "artboard-clock.js"
FONTS_DIR = ROOT / "fonts"
WORK = ROOT / "work" / "three"
THREE_VERSION = "0.187.0"
THREE_LICENSE = "MIT"

PRESETS = {
    "text-3d": {
        "label": "3D 挤出字",
        "summary": "真 3D 挤出字体（中英皆可）：fontTools 提取字形轮廓 → ExtrudeGeometry + 倒角 + PBR 材质",
        "defaultLighting": "studio-soft", "defaultMaterial": "gold",
        "defaultColors": ["#FFD76A", "#FF7A3D", "#6AD7FF"],
        "params": ["text", "font", "weight", "bevel", "depth"],
    },
    "glass-ring": {
        "label": "玻璃轨道环",
        "summary": "虹彩磨砂/折射玻璃圆环 + 金属扭结丝带 + 悬浮玻璃水珠与发光内核",
        "defaultLighting": "cyber-neon", "defaultMaterial": "glass",
        "defaultColors": ["#7C5CFF", "#22D3EE", "#FF5CA8"], "params": [],
    },
    "chrome-blob": {
        "label": "液态铬雕塑",
        "summary": "液态水银/拉丝金属有机扭结 + 铬球水滴，棚拍反射清晰锐利",
        "defaultLighting": "studio-soft", "defaultMaterial": "chrome",
        "defaultColors": ["#E8ECF2", "#FF4FD8", "#39E6FF"], "params": [],
    },
    "clay-shapes": {
        "label": "粉彩黏土几何",
        "summary": "哑光软萌黏土胶囊/球/星/拱门/圆角块簇，柔和落影，品牌波普风",
        "defaultLighting": "clay-pastel", "defaultMaterial": "clay",
        "defaultColors": ["#FF9A8B", "#FFD36E", "#7FD1AE", "#7CA8FF", "#C59BFF"], "params": [],
    },
    "wireframe-vortex": {
        "label": "线框涡旋隧道",
        "summary": "高精度透视 3D 线框隧道/涡旋网格，瑞士先锋/科技海报风",
        "defaultLighting": "cyber-neon", "defaultMaterial": None,
        "defaultColors": ["#00F0FF", "#7C4DFF", "#FF2E93"], "params": [],
    },
    "podium-stage": {
        "label": "建筑展台",
        "summary": "三阶圆角展台 + 拱门背景 + 金属嵌带 + 轨道光珠与地面接影，预留产品抠图位",
        "defaultLighting": "studio-soft", "defaultMaterial": None,
        "defaultColors": ["#EDE7DD", "#FFB24D", "#39C6FF"], "params": [],
    },
    "crystal-prism": {
        "label": "棱镜水晶簇",
        "summary": "切面折射水晶/八面体晶簇 + 色散虹彩 + 彩色轮廓光与环绕金属环",
        "defaultLighting": "dark-rim", "defaultMaterial": "glass",
        "defaultColors": ["#BFE9FF", "#FF4FD8", "#4DF2FF"], "params": [],
    },
    "piano-stage": {
        "label": "钢琴舞台",
        "summary": "透视压缩的真 3D 钢琴琴键 + 霓虹轮廓灯带与按键律动，暗场音乐视觉",
        "defaultLighting": "cyber-neon", "defaultMaterial": None,
        "defaultColors": ["#F5F3EE", "#FF3B6B", "#23D5FF"], "params": [],
    },
}

LIGHTING = {
    "studio-soft": {"label": "柔光棚拍", "summary": "中性影棚柔光主光 + 冷调轮廓光 + 环境补光"},
    "cyber-neon": {"label": "赛博霓虹", "summary": "暗底双侧青/品红霓虹点光 + 冷白主光"},
    "warm-sunset": {"label": "暖阳落日", "summary": "低角度金橙主光 + 玫红轮廓逆光"},
    "dark-rim": {"label": "暗黑轮廓光", "summary": "弱正面补光 + 强双侧轮廓逆光（暗底高级感）"},
    "clay-pastel": {"label": "粉彩黏土", "summary": "高环境柔光 + 低反差暖调，适合黏土/波普"},
    "volumetric-stage": {"label": "舞台聚光", "summary": "顶部聚光束 + 彩色侧逆光，暗场舞台感"},
}

MATERIALS = {
    "chrome": {"label": "镜面铬", "summary": "金属度 1 / 粗糙度 0.07 / 清漆反射"},
    "gold": {"label": "金属金", "summary": "暖金金属 + 清漆高光，适合标题 3D 字"},
    "glass": {"label": "透明玻璃", "summary": "transmission 0.96 + 虹彩 iridescence + 色散"},
    "frosted-glass": {"label": "磨砂玻璃", "summary": "高粗糙透射 + 柔和虹彩"},
    "clay": {"label": "哑光黏土", "summary": "高粗糙 + sheen 绒感，粉彩软萌"},
    "neon": {"label": "发光霓虹", "summary": "自发光 + 金属清漆，暗底荧光"},
    "wireframe": {"label": "线框", "summary": "MeshBasicMaterial 线框（不参与光照）"},
    "matte": {"label": "哑光纯色", "summary": "高粗糙标准材质，无金属"},
}

CAMERA_PRESETS = {
    "hero": {"azim": 24.0, "elev": 14.0, "dist": 7.2},
    "front": {"azim": 0.0, "elev": 8.0, "dist": 7.4},
    "iso": {"azim": 42.0, "elev": 30.0, "dist": 7.8},
    "low-angle": {"azim": 22.0, "elev": 2.0, "dist": 6.2},
    "top-down": {"azim": 0.0, "elev": 76.0, "dist": 8.2},
}

HEX_RE = re.compile(r"^#?(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


class StudioError(Exception):
    def __init__(self, code: str, message: str, **extra):
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = extra


class _ArgParser(argparse.ArgumentParser):
    """把 argparse 的参数错误转成 fail-closed 单行 JSON（退出码 1）。"""

    def error(self, message):
        raise StudioError("BAD_ARGS", message)


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def normalize_hex(value: str, field: str = "color") -> str:
    s = str(value or "").strip()
    if not HEX_RE.match(s):
        raise StudioError("BAD_COLOR", f"非法颜色值 {value!r}（{field} 需要 #RGB 或 #RRGGBB）")
    s = s.lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    return "#" + s.lower()


def hex_to_rgb(hex_color: str):
    s = hex_color.lstrip("#")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def bg_gradient(hex_color: str) -> str:
    rgb = hex_to_rgb(hex_color)

    def mix(t: float, target: int) -> str:
        return "#%02x%02x%02x" % tuple(max(0, min(255, round(rgb[i] + (target - rgb[i]) * t))) for i in range(3))

    return f"radial-gradient(ellipse at 50% 40%, {mix(0.16, 255)} 0%, {hex_color} 52%, {mix(0.38, 0)} 100%)"


def parse_colors(raw):
    if raw is None:
        return None
    parts = [p.strip() for p in str(raw).split(",") if p.strip()]
    if not parts:
        raise StudioError("BAD_COLOR", "--colors 需要逗号分隔的十六进制颜色,如 #7C5CFF,#22D3EE,#FF5CA8")
    if len(parts) > 8:
        raise StudioError("BAD_COLOR", "--colors 最多 8 个颜色")
    return [normalize_hex(p, "--colors") for p in parts]


def parse_camera(raw):
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if s in CAMERA_PRESETS:
        return dict(CAMERA_PRESETS[s])
    parts = [p.strip() for p in s.split(",")]
    if len(parts) != 3:
        raise StudioError("BAD_CAMERA", f"--camera 需要 azim,elev,dist 或命名预设 {', '.join(CAMERA_PRESETS)}")
    try:
        azim, elev, dist = (float(p) for p in parts)
    except ValueError as exc:
        raise StudioError("BAD_CAMERA", f"--camera 数值无法解析: {raw!r}") from exc
    if not all(math.isfinite(v) for v in (azim, elev, dist)) or dist <= 0:
        raise StudioError("BAD_CAMERA", "--camera 需为有限数值且 dist > 0")
    return {"azim": azim, "elev": elev, "dist": dist}


def check_size(width: int, height: int, scale: float):
    if not (64 <= width <= 4096 and 64 <= height <= 4096):
        raise StudioError("BAD_SIZE", f"--width/--height 需在 64..4096 之间,收到 {width}x{height}")
    if not math.isfinite(scale) or not (0.25 <= scale <= 4.0):
        raise StudioError("BAD_SCALE", f"--scale 需在 0.25..4 之间,收到 {scale}")


def repo_url(path) -> str:
    rel = os.path.relpath(os.path.abspath(str(path)), str(ROOT)).replace("\\", "/")
    if rel.startswith(".."):
        raise StudioError("PATH_OUTSIDE_ROOT", f"路径不在技能根目录内,本地服务无法提供: {path}")
    return "/" + quote(rel)


def _is_local_request_url(req_url: str, port: int) -> bool:
    """请求放行判定：仅 http://127.0.0.1:<port>（无 userinfo）与 data:/blob: 协议。"""
    try:
        parts = urlsplit(str(req_url))
    except ValueError:
        return False
    scheme = (parts.scheme or "").lower()
    if scheme in ("data", "blob"):
        return True
    if scheme != "http":
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if parts.hostname != "127.0.0.1":
        return False
    try:
        return parts.port == port
    except ValueError:
        return False


# ------------------------------------------------------------------ 字体 → 字形轮廓

CJK_HINTS = ("alimama-shuheiti", "douyin-sans", "source-han-sans", "smiley-sans", "misans", "zcool-kuaile", "lxgw-wenkai")
LATIN_HINTS = ("english-roboto-flex", "source-han-sans", "smiley-sans")


def _font_files():
    if not FONTS_DIR.is_dir():
        return []
    return [p for p in sorted(FONTS_DIR.rglob("*")) if p.is_file() and p.suffix.lower() in (".ttf", ".otf")]


def has_cjk(text: str) -> bool:
    for ch in text:
        o = ord(ch)
        if 0x2E80 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or 0xAC00 <= o <= 0xD7AF or 0x3000 <= o <= 0x30FF or 0xFF00 <= o <= 0xFFEF:
            return True
    return False


def resolve_font(font_arg, text: str) -> Path:
    files = _font_files()
    if font_arg:
        p = Path(str(font_arg)).expanduser()
        if p.is_file():
            return p.resolve()
        for cand in (ROOT / str(font_arg), FONTS_DIR / str(font_arg)):
            if cand.is_file():
                return cand.resolve()
        key = str(font_arg).strip().lower()
        for fp in files:
            rel = fp.relative_to(FONTS_DIR).as_posix().lower()
            if key in (rel, fp.name.lower(), fp.stem.lower(), rel.split("/")[0]):
                return fp.resolve()
        raise StudioError("FONT_NOT_FOUND", f"未找到字体: {font_arg}",
                          available=sorted({f.parent.name for f in files})[:40])
    hints = CJK_HINTS if has_cjk(text) else LATIN_HINTS
    for hint in hints:
        for fp in files:
            if fp.parent.name == hint:
                return fp.resolve()
    if files:
        return files[0].resolve()
    raise StudioError("FONT_NOT_FOUND", "fonts/ 下没有可用 .ttf/.otf 字体")


def _fmt_num(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def extract_glyphs(text: str, font_path: Path, weight: float = 800):
    """用 fontTools 把文本转成 em 归一化的 SVG path 轮廓列表（y 向上，与 THREE.Shape 同向）。"""
    try:
        from fontTools.pens.svgPathPen import SVGPathPen
        from fontTools.pens.transformPen import TransformPen
        from fontTools.ttLib import TTFont
    except Exception as exc:  # noqa: BLE001
        raise StudioError("NO_FONTTOOLS", "缺少 fontTools,无法提取字形轮廓(pip install fonttools)") from exc
    try:
        font = TTFont(str(font_path), lazy=True)
    except Exception as exc:  # noqa: BLE001
        raise StudioError("FONT_UNREADABLE", f"字体无法读取: {font_path.name}: {exc}") from exc
    try:
        upem = int(font["head"].unitsPerEm) or 1000
        location = None
        try:
            if "fvar" in font:
                axes = {a.axisTag: a for a in font["fvar"].axes}
                if "wght" in axes and weight is not None:
                    ax = axes["wght"]
                    location = {"wght": max(float(ax.minValue), min(float(ax.maxValue), float(weight)))}
        except Exception:  # noqa: BLE001 — 可变轴异常时回退默认实例
            location = None
        glyphset = font.getGlyphSet(location=location) if location else font.getGlyphSet()
        cmap = font.getBestCmap() or {}
        glyphs = []
        cursor = 0.0
        scale = 1.0 / upem
        for ch in text:
            if ch in ("\n", "\r"):
                continue
            if ch in (" ", "\t"):
                advance = 0.35 if ch == " " else 0.5
                glyphs.append({"ch": ch, "d": "", "adv": advance})
                cursor += advance
                continue
            gname = cmap.get(ord(ch))
            if gname is None:
                glyphs.append({"ch": ch, "d": "", "adv": 0.5})
                cursor += 0.5
                continue
            glyph = glyphset[gname]
            pen = SVGPathPen(glyphset, ntos=_fmt_num)
            tpen = TransformPen(pen, (scale, 0, 0, scale, 0, 0))
            glyph.draw(tpen)
            d = pen.getCommands()
            adv = getattr(glyph, "width", None)
            if adv is None:
                adv = font["hmtx"][gname][0]
            adv = float(adv) * scale
            glyphs.append({"ch": ch, "d": d, "adv": round(adv, 5)})
            cursor += adv
        if not any(g["d"] for g in glyphs):
            raise StudioError("TEXT_NO_OUTLINES", f"字体 {font_path.name} 中没有可渲染的字形(检查文本与字体覆盖)")
        family = font_path.stem
        try:
            fam = font["name"].getDebugName(1)
            if fam:
                family = fam
        except Exception:  # noqa: BLE001
            pass
        return {
            "text": text, "font": font_path.name, "fontPath": str(font_path), "family": family,
            "upem": upem, "weight": weight, "glyphs": glyphs, "width": round(cursor, 4),
        }
    finally:
        try:
            font.close()
        except Exception:  # noqa: BLE001
            pass


# ------------------------------------------------------------------ 自定义脚本 / 场景解析

def transform_custom_script(source: str) -> str:
    """把 `export function buildScene(THREE, ctx)` 转为经典脚本可执行的源码（file:// 也能跑）。

    不支持 import/export 语句；脚本应自包含，THREE 由 buildScene 参数注入。
    """
    src = source.replace("\r\n", "\n").replace("\r", "\n")
    src = re.sub(r"(^|\n)([ \t]*)export\s+default\s+(async\s+)?function\s+buildScene\b",
                 lambda m: m.group(1) + m.group(2) + (m.group(3) or "") + "function buildScene", src)
    src = re.sub(r"(^|\n)([ \t]*)export\s+(?=(?:async\s+)?function\b|const\b|let\b|var\b|class\b)",
                 r"\1\2", src)
    src = re.sub(r"(^|\n)[ \t]*export\s*\{[^}]*\}\s*;?[ \t]*(?=\n|$)", r"\1", src)
    src = re.sub(r"(^|\n)[ \t]*export\s+default\s+([A-Za-z_$][\w$]*)\s*;?",
                 r"\1window.__ABThreeCustomBuild = \2;", src)
    leftover = re.findall(r"^\s*(?:import|export)\s.*$", src, flags=re.M)
    if leftover:
        raise StudioError("SCRIPT_IMPORT_UNSUPPORTED",
                          "自定义脚本须自包含(不支持 import/export 语句,THREE 由 buildScene(THREE, ctx) 参数注入): "
                          + leftover[0].strip()[:100])
    has_fn = re.search(r"(?:function\s+buildScene\b|(?:const|let|var)\s+buildScene\s*=)", src) or "window.__ABThreeCustomBuild" in src
    if not has_fn:
        raise StudioError("SCRIPT_NO_BUILDSCENE", "自定义脚本未导出 buildScene(THREE, ctx) 函数")
    return src.strip() + "\n"


def resolve_scene_config(args, *, embed: bool = False) -> dict:
    preset_arg = getattr(args, "preset", None)
    model_arg = getattr(args, "model", None)
    script_arg = getattr(args, "script", None)

    if sum(1 for x in (preset_arg, model_arg, script_arg) if x) > 1:
        raise StudioError("CONFLICTING_SOURCE", "--preset / --model / --script 只能三选一")
    if sum(1 for x in (preset_arg, model_arg, script_arg) if x) == 0:
        preset_arg = "glass-ring"

    width = int(getattr(args, "width", 1080) or 1080)
    height = int(getattr(args, "height", 1080) or 1080)
    scale = getattr(args, "scale", 2.0)
    if embed and scale is None:
        scale = None
    else:
        scale = 2.0 if scale is None else float(scale)
        check_size(width, height, scale)
    if embed and not (64 <= width <= 4096 and 64 <= height <= 4096):
        raise StudioError("BAD_SIZE", f"--width/--height 需在 64..4096 之间,收到 {width}x{height}")

    time_val = getattr(args, "time", None)
    time_val = 0.0 if time_val is None else float(time_val)
    if not math.isfinite(time_val):
        raise StudioError("BAD_TIME", "--time 需为有限数值(秒)")

    transparent = bool(getattr(args, "transparent", False)) or getattr(args, "bg", None) is None
    bg = None
    if getattr(args, "bg", None) is not None:
        bg = normalize_hex(args.bg, "--bg")
    if getattr(args, "transparent", False):
        transparent = True

    cfg = {
        "canvas": "#ab-three-canvas",
        "width": width, "height": height, "time": time_val, "transparent": transparent,
    }
    if scale is not None:
        cfg["pixelRatio"] = scale

    colors = parse_colors(getattr(args, "colors", None))
    if colors:
        cfg["colors"] = colors

    material = getattr(args, "material", None)
    if material is not None:
        material = str(material).strip()
        if material not in MATERIALS:
            raise StudioError("UNKNOWN_MATERIAL", f"未知材质预设: {material}", available=list(MATERIALS))
        cfg["material"] = material

    extra = {}
    custom_source = None
    ext_mounts = {}

    if model_arg:
        mode = "model"
        mpath = Path(str(model_arg)).expanduser()
        if not mpath.is_file():
            raise StudioError("MODEL_NOT_FOUND", f"模型文件不存在: {mpath}")
        if mpath.suffix.lower() not in (".glb", ".gltf"):
            raise StudioError("UNSUPPORTED_MODEL", f"--model 只支持 .glb / .gltf,收到: {mpath.name}")
        mpath = mpath.resolve()
        lighting = getattr(args, "lighting", None) or "studio-soft"
        token = hashlib.sha1(str(mpath).encode("utf-8")).hexdigest()[:10]
        prefix = f"/__three_ext/{token}/"
        ext_mounts[prefix] = str(mpath.parent)
        cfg["mode"] = "model"
        cfg["modelUrl"] = prefix + quote(mpath.name)
        cfg["modelName"] = mpath.name
        extra = {"model_path": mpath, "model_name": mpath.name}
    elif script_arg:
        mode = "custom"
        spath = Path(str(script_arg)).expanduser()
        if not spath.is_file():
            raise StudioError("SCRIPT_NOT_FOUND", f"脚本文件不存在: {spath}")
        if spath.suffix.lower() not in (".js", ".mjs"):
            raise StudioError("UNSUPPORTED_SCRIPT", f"--script 只支持 .js / .mjs,收到: {spath.name}")
        try:
            raw = spath.read_text(encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            raise StudioError("SCRIPT_UNREADABLE", f"无法读取脚本 {spath.name}: {exc}") from exc
        custom_source = transform_custom_script(raw)
        lighting = getattr(args, "lighting", None) or "studio-soft"
        cfg["mode"] = "custom"
        cfg["custom"] = True
        cfg["customName"] = spath.name
        extra = {"script_path": spath.resolve(), "script_name": spath.name}
    else:
        mode = "preset"
        preset = str(preset_arg)
        if preset not in PRESETS:
            raise StudioError("UNKNOWN_PRESET", f"未知预设: {preset}", available=list(PRESETS))
        meta = PRESETS[preset]
        lighting = getattr(args, "lighting", None) or meta.get("defaultLighting") or "studio-soft"
        cfg["preset"] = preset
        extra["preset"] = preset
        if preset == "text-3d":
            text = getattr(args, "text", None)
            text = "声波" if text is None else str(text)
            if not text.strip():
                raise StudioError("EMPTY_TEXT", "--text 不能为空")
            weight = getattr(args, "weight", None)
            weight = 800.0 if weight is None else float(weight)
            if not math.isfinite(weight) or not (1 <= weight <= 1000):
                raise StudioError("BAD_WEIGHT", "--weight 需在 1..1000 之间")
            bevel = getattr(args, "bevel", None)
            if bevel is not None:
                bevel = float(bevel)
                if not math.isfinite(bevel) or not (0 <= bevel <= 0.3):
                    raise StudioError("BAD_BEVEL", "--bevel 是 em 单位,需在 0..0.3 之间(默认 0.022)")
            depth = getattr(args, "depth", None)
            if depth is not None:
                depth = float(depth)
                if not math.isfinite(depth) or not (0.01 <= depth <= 2.5):
                    raise StudioError("BAD_DEPTH", "--depth 是 em 单位,需在 0.01..2.5 之间(默认 0.24)")
            font_path = resolve_font(getattr(args, "font", None), text)
            glyph_data = extract_glyphs(text, font_path, weight)
            cfg["text"] = text
            cfg["font"] = glyph_data["font"]
            cfg["fontFamily"] = glyph_data["family"]
            cfg["weight"] = weight
            cfg["glyphs"] = glyph_data["glyphs"]
            if bevel is not None:
                cfg["bevel"] = bevel
            if depth is not None:
                cfg["depth"] = depth
            extra.update({"text": text, "font": glyph_data["font"], "fontPath": str(font_path),
                          "glyphCount": len(glyph_data["glyphs"])})
        else:
            if getattr(args, "text", None) is not None:
                raise StudioError("TEXT_REQUIRES_TEXT3D", "--text 只用于 --preset text-3d")
            if getattr(args, "font", None) is not None:
                raise StudioError("FONT_REQUIRES_TEXT3D", "--font 只用于 --preset text-3d")

    if mode in ("model", "custom") and getattr(args, "text", None) is not None:
        raise StudioError("TEXT_REQUIRES_TEXT3D", "--text 只用于 --preset text-3d")
    if lighting not in LIGHTING:
        raise StudioError("UNKNOWN_LIGHTING", f"未知灯光预设: {lighting}", available=list(LIGHTING))
    cfg["lighting"] = lighting
    # 显式 --camera 在 preset / model / custom 全部解析完成后最后写入，
    # 保证覆盖预设内置默认机位（piano-stage / podium-stage 等），不被预设反向覆盖。
    camera = parse_camera(getattr(args, "camera", None))
    if camera:
        cfg["camera"] = camera

    return {
        "mode": mode, "config": cfg, "transparent": transparent, "bg": bg,
        "custom_source": custom_source, "ext_mounts": ext_mounts, "extra": extra,
    }


# ------------------------------------------------------------------ 本地静态服务（ROOT + 外部模型/脚本目录映射）

class _StaticHandler(SimpleHTTPRequestHandler):
    extensions_map = {
        **getattr(SimpleHTTPRequestHandler, "extensions_map", {}),
        ".js": "text/javascript; charset=utf-8",
        ".mjs": "text/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".wasm": "application/wasm",
        ".glb": "model/gltf-binary",
        ".gltf": "model/gltf+json",
        ".bin": "application/octet-stream",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".svg": "image/svg+xml",
    }
    ext_mounts: dict = {}

    def log_message(self, *args):  # 渲染请求日志会淹没单行 JSON
        pass

    def _ext_path(self, clean_path: str):
        for prefix, directory in self.ext_mounts.items():
            if clean_path.startswith(prefix):
                rel = unquote(clean_path[len(prefix):])
                base = os.path.realpath(directory)
                target = os.path.realpath(os.path.join(base, rel.replace("/", os.sep)))
                try:
                    if os.path.commonpath([base, target]) == base:
                        return target
                except ValueError:
                    pass
                return os.path.join(base, "__forbidden__")
        return None

    def translate_path(self, path):
        clean = path.split("?", 1)[0].split("#", 1)[0]
        mapped = self._ext_path(clean)
        if mapped is not None:
            return mapped
        return super().translate_path(path)

    def do_GET(self):
        if self.path.split("?", 1)[0] == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


WEBGL_ARGS = [
    "--enable-unsafe-swiftshader", "--use-angle=swiftshader",
    "--disable-dev-shm-usage", "--ignore-gpu-blocklist", "--hide-scrollbars",
]


def _browser_executable() -> str:
    """与 _map_common 同口径（不依赖 requests）：VB_BROWSER_PATH > Chrome > Edge > Playwright 自带。"""
    env = os.environ.get("VB_BROWSER_PATH", "").strip()
    if env and os.path.isfile(env):
        return env
    try:
        from _paths import find_chrome, find_edge
        return find_chrome() or find_edge() or ""
    except Exception:  # noqa: BLE001
        return ""


def _launch_kwargs(extra_args=()) -> dict:
    kw = {"headless": True}
    exe = _browser_executable()
    if exe:
        kw["executable_path"] = exe
    if extra_args:
        kw["args"] = list(extra_args)
    return kw


def _launch_browser(pw, extra_args=()):
    try:
        return pw.chromium.launch(**_launch_kwargs(extra_args))
    except Exception:  # noqa: BLE001 — 系统浏览器启动失败时回退 Playwright 自带 chromium
        return pw.chromium.launch(headless=True, args=list(extra_args))


def start_server(ext_mounts=None):
    handler_cls = type("_ABThreeStaticHandler", (_StaticHandler,), {"ext_mounts": dict(ext_mounts or {})})
    handler = partial(handler_cls, directory=str(ROOT))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def build_render_html(cfg: dict, *, transparent: bool, bg, custom_source=None) -> str:
    w, h = cfg["width"], cfg["height"]
    if transparent:
        body_bg = "background: transparent;"
    else:
        body_bg = f"background: {bg_gradient(bg or '#101018')}; background-color: {bg or '#101018'};"
    cfg_json = json.dumps(cfg, ensure_ascii=False).replace("</", "<" + chr(92) + "/")
    parts = [
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">',
        f'<style>html,body{{margin:0;padding:0;width:{w}px;height:{h}px;overflow:hidden;{body_bg}}}'
        f'canvas.ab-three-canvas{{display:block;width:{w}px;height:{h}px;}}</style></head><body>',
        '<canvas id="ab-three-canvas" class="ab-three-canvas"></canvas>',
        '<script>window.__seekRender = true;</script>',
        f'<script src="{repo_url(VENDOR / "three.min.js")}"></script>',
        f'<script>window.ABTHREE_CONFIG = {cfg_json};</script>',
    ]
    if custom_source:
        parts.append('<script>' + custom_source.replace("</script", "<" + chr(92) + "/script") + '</script>')
    parts.append(f'<script src="{repo_url(VENDOR / "runtime.js")}"></script>')
    parts.append('</body></html>')
    return "".join(parts)


# ------------------------------------------------------------------ render

def alpha_bbox_of_image(img) -> list[int]:
    """返回 RGBA 图像中非零 alpha 的紧致包围盒 [x, y, w, h]（全透明返回 [0,0,0,0]）。"""
    rgba = img.convert("RGBA")
    bbox = rgba.getchannel("A").getbbox()
    if not bbox:
        return [0, 0, 0, 0]
    x0, y0, x1, y1 = bbox
    return [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]


def trim_transparent_image(img, pad: int = 8):
    """按非零 alpha 包围盒 + pad 裁剪；返回 (crop_img, alpha_bbox, crop_box)。"""
    rgba = img.convert("RGBA")
    ab = alpha_bbox_of_image(rgba)
    if ab[2] <= 0 or ab[3] <= 0:
        return rgba, ab, None
    pad = max(0, int(pad))
    x0 = max(0, ab[0] - pad)
    y0 = max(0, ab[1] - pad)
    x1 = min(rgba.width, ab[0] + ab[2] + pad)
    y1 = min(rgba.height, ab[1] + ab[3] + pad)
    crop_box = [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]
    return rgba.crop((x0, y0, x1, y1)), ab, crop_box


def cmd_render(args) -> int:
    t0 = _time.time()
    if not VENDOR.is_dir() or not (VENDOR / "three.min.js").is_file() or not (VENDOR / "runtime.js").is_file():
        raise StudioError("VENDOR_MISSING", f"vendor/three/ 不完整: {VENDOR}")
    if not getattr(args, "out", None):
        raise StudioError("BAD_ARGS", "render 需要 --out <out.png>")
    out_path = Path(str(args.out)).expanduser()
    if out_path.suffix.lower() != ".png":
        raise StudioError("BAD_OUTPUT", f"--out 必须是 .png 文件: {out_path}")
    if out_path.exists() and out_path.is_dir():
        raise StudioError("BAD_OUTPUT", f"--out 不能是目录: {out_path}")
    out_path = out_path.resolve()
    trim = bool(getattr(args, "trim", False))
    trim_pad = int(getattr(args, "trim_pad", 8))
    if trim_pad < 0 or trim_pad > 500:
        raise StudioError("BAD_ARGS", f"--trim-pad 需在 0..500 之间,收到 {trim_pad}")

    info = resolve_scene_config(args, embed=False)
    cfg = info["config"]
    html = build_render_html(cfg, transparent=info["transparent"], bg=info["bg"], custom_source=info["custom_source"])
    page_dir = WORK / "tmp"
    page_dir.mkdir(parents=True, exist_ok=True)
    page_path = page_dir / ("render_" + hashlib.sha1(html.encode("utf-8")).hexdigest()[:14] + ".html")
    page_path.write_text(html, encoding="utf-8")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_path.with_name("." + out_path.name + ".part.png")
    if tmp_out.exists():
        try:
            tmp_out.unlink()
        except OSError:
            pass

    srv, port = start_server(info["ext_mounts"])
    errors = []
    try:
        url = f"http://127.0.0.1:{port}/" + quote(page_path.relative_to(ROOT).as_posix())
        try:
            from playwright.sync_api import sync_playwright
        except Exception as exc:  # noqa: BLE001
            raise StudioError("NO_PLAYWRIGHT", "缺少 playwright: pip install playwright && playwright install chromium") from exc
        with sync_playwright() as pw:
            browser = _launch_browser(pw, WEBGL_ARGS)
            try:
                ctx_b = browser.new_context(
                    viewport={"width": cfg["width"], "height": cfg["height"]},
                    device_scale_factor=float(cfg["pixelRatio"]),
                )
                page = ctx_b.new_page()
                # SSRF 防护：仅放行本地同端口 127.0.0.1 服务与 data:/blob:，其余请求(含重定向每一跳)一律中断
                def _local_only(route):
                    if _is_local_request_url(route.request.url, port):
                        route.continue_()
                    else:
                        route.abort()

                page.route("**/*", _local_only)
                page.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
                page.goto(url, wait_until="load", timeout=60000)
                try:
                    page.wait_for_function(
                        "() => window.__abThreeReady === true || !!window.__abThreeError", timeout=180000)
                except Exception as exc:  # noqa: BLE001
                    detail = ""
                    try:
                        detail = page.evaluate("() => window.__abThreeError || ''")
                    except Exception:
                        pass
                    raise StudioError("RENDER_TIMEOUT", f"3D 场景未在 180s 内就绪: {detail or str(exc)[:200]}") from exc
                scene_err = page.evaluate("() => window.__abThreeError || ''")
                if scene_err:
                    raise StudioError("SCENE_ERROR", str(scene_err))
                page.evaluate("(t) => window.__seek(t)", cfg["time"])
                page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))")
                page.evaluate("(t) => window.__seek(t)", cfg["time"])
                page.screenshot(path=str(tmp_out), omit_background=bool(info["transparent"]), type="png")
            finally:
                browser.close()
        if errors:
            raise StudioError("CONSOLE_ERRORS", "; ".join(errors[:5])[:900], count=len(errors))
        if not tmp_out.is_file() or tmp_out.stat().st_size < 32:
            raise StudioError("RENDER_FAILED", "截图未产生有效 PNG")
        alpha_bbox = [0, 0, 0, 0]
        trim_box = None
        try:
            from PIL import Image
            with Image.open(tmp_out) as im0:
                im0.load()
                rgba = im0.convert("RGBA")
            if trim:
                cropped, alpha_bbox, trim_box = trim_transparent_image(rgba, trim_pad)
                if trim_box is not None:
                    cropped.save(tmp_out, format="PNG")
            else:
                alpha_bbox = alpha_bbox_of_image(rgba)
        except Exception as exc:  # noqa: BLE001
            raise StudioError("RENDER_FAILED", f"截图后处理失败: {exc}") from exc
        os.replace(tmp_out, out_path)
    finally:
        try:
            if tmp_out.exists():
                tmp_out.unlink()
        except OSError:
            pass
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:  # noqa: BLE001
            pass

    actual_w = actual_h = None
    mode = None
    try:
        from PIL import Image
        with Image.open(out_path) as im:
            actual_w, actual_h, mode = im.width, im.height, im.mode
    except Exception:  # noqa: BLE001
        pass
    result = {
        "ok": True, "mode": info["mode"], "out": str(out_path),
        "width": actual_w or int(round(cfg["width"] * cfg["pixelRatio"])),
        "height": actual_h or int(round(cfg["height"] * cfg["pixelRatio"])),
        "cssWidth": cfg["width"], "cssHeight": cfg["height"], "scale": cfg["pixelRatio"],
        "transparent": info["transparent"], "time": cfg["time"], "lighting": cfg["lighting"],
        "three": THREE_VERSION, "ms": int((_time.time() - t0) * 1000),
        "alpha_bbox": alpha_bbox, "trimmed": bool(trim_box is not None),
    }
    if trim_box is not None:
        result["trim_box"] = trim_box
        result["trim_pad"] = trim_pad
    if "camera" in cfg:
        result["camera"] = cfg["camera"]
    if info["mode"] == "preset":
        result["preset"] = cfg["preset"]
    if "material" in cfg:
        result["material"] = cfg["material"]
    if info["mode"] == "model":
        result["model"] = info["extra"].get("model_name")
    if info["mode"] == "custom":
        result["script"] = info["extra"].get("script_name")
    if info["extra"].get("font"):
        result["font"] = info["extra"]["font"]
        result["text"] = info["extra"]["text"]
    emit(result)
    return 0


# ------------------------------------------------------------------ embed

def _safe_name(name: str) -> str:
    s = str(name or "").strip()
    if not s or s in (".", "..") or ".." in s or any(ch in s for ch in ("/", "\\", ":")):
        raise StudioError("BAD_NAME", f"非法的 --name: {name!r}(只允许单层文件名)")
    if not re.match(r"^[A-Za-z0-9._-]+$", s):
        raise StudioError("BAD_NAME", f"非法的 --name: {name!r}(只允许字母数字 . _ -)")
    return s


def _is_link_like(path) -> bool:
    """检测路径是否本身为符号链接 / Windows 目录联接（junction）/ 重解析点。"""
    p = str(path)
    try:
        if os.path.islink(p):
            return True
    except OSError:
        pass
    try:
        isjunction = getattr(os.path, "isjunction", None)
        if isjunction is not None and isjunction(p):
            return True
    except OSError:
        pass
    try:
        st = os.lstat(p)
    except OSError:
        return False
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & 0x0400)  # FILE_ATTRIBUTE_REPARSE_POINT


def _real_within_project(real_project: str, path, label: str) -> str:
    real = os.path.realpath(str(path))
    try:
        common = os.path.commonpath([real_project, real])
    except ValueError as exc:
        raise StudioError("PATH_ESCAPE", f"{label} 与项目目录不在同一盘符: {path}") from exc
    if os.path.normcase(common) != os.path.normcase(real_project):
        raise StudioError("PATH_ESCAPE", f"{label} 越出项目目录: {path}")
    return real


def _guard_embed_target(real_project: str, path, label: str) -> None:
    if _is_link_like(path):
        code = "PROJECT_VENDOR_LINKED" if label.startswith("src/vendor") else "PROJECT_LINKED"
        raise StudioError(code, f"{label} 是符号链接或目录联接，拒绝写入/复制: {path}")
    _real_within_project(real_project, path, label)


def cmd_embed(args) -> int:
    if not VENDOR.is_dir() or not (VENDOR / "runtime.js").is_file() or not (VENDOR / "three.min.js").is_file():
        raise StudioError("VENDOR_MISSING", f"vendor/three/ 不完整: {VENDOR}")
    if not CLOCK_JS.is_file():
        raise StudioError("CLOCK_MISSING", f"缺少 artboard-clock.js: {CLOCK_JS}")

    info = resolve_scene_config(args, embed=True)
    cfg = info["config"]
    mode = info["mode"]
    project = Path(str(args.project)).expanduser()
    if project.exists() and not project.is_dir():
        raise StudioError("PROJECT_NOT_DIR", f"--project 不是目录: {project}")
    project = project.resolve()
    real_project = os.path.realpath(str(project))
    src_dir = project / "src"
    vendor_holder = src_dir / "vendor"
    dst_vendor = vendor_holder / "three"
    dst_clock = vendor_holder / "artboard-clock.js"

    default_name = {"preset": f"three_{cfg.get('preset', 'scene')}", "model": "three_model", "custom": "three_custom"}[mode]
    name = _safe_name(getattr(args, "name", None) or default_name)
    if not name.lower().endswith(".html"):
        name += ".html"
    stem = Path(name).stem
    html_path = src_dir / name

    dur = getattr(args, "dur", None)
    dur = 3.0 if dur is None else float(dur)
    if not math.isfinite(dur) or dur <= 0:
        raise StudioError("BAD_DUR", "--dur 需为 > 0 的有限秒数")

    extra_files = []
    extra_head_tags = []
    extra_body_tags = []
    custom_file = None
    model_js = None
    model_path = None
    if mode == "custom" and info.get("custom_source"):
        custom_file = src_dir / f"{stem}.custom.js"
        extra_files.append(str(custom_file))
        extra_body_tags.append(f'<script src="./{custom_file.name}"></script>')
    if mode == "model":
        model_path = info["extra"]["model_path"]
        if model_path.suffix.lower() != ".glb":
            raise StudioError("MODEL_EMBED_NEEDS_GLB",
                              "embed --model 仅支持自包含 .glb(glTF 的外部 .bin/贴图无法在 file:// 下加载);请先转成 .glb 或改用 render")
        model_js = src_dir / f"{stem}.model.js"
        extra_files.append(str(model_js))
        extra_body_tags.insert(0, f'<script src="./{model_js.name}"></script>')

    # 安全加固：任何 mkdir / copytree / 写入之前，先用 realpath + commonpath 校验
    # 所有目标都在项目目录内，并拒绝已存在的符号链接 / 目录联接。
    guard_targets = [
        (src_dir, "src"),
        (vendor_holder, "src/vendor"),
        (dst_vendor, "src/vendor/three"),
        (dst_clock, "src/vendor/artboard-clock.js"),
        (html_path, "输出 HTML"),
    ]
    if custom_file is not None:
        guard_targets.append((custom_file, "输出自定义 JS"))
    if model_js is not None:
        guard_targets.append((model_js, "输出模型 JS"))
    for gp, label in guard_targets:
        _guard_embed_target(real_project, gp, label)
    if dst_vendor.exists() and not dst_vendor.is_dir():
        raise StudioError("PROJECT_VENDOR_LINKED", f"src/vendor/three 不是目录: {dst_vendor}")
    if dst_vendor.is_dir():
        for root, dirs, files in os.walk(dst_vendor, followlinks=False):
            for nm in dirs + files:
                p = os.path.join(root, nm)
                if _is_link_like(p):
                    raise StudioError(
                        "PROJECT_VENDOR_LINKED",
                        f"src/vendor/three 内含符号链接/目录联接，拒绝覆盖: {p}")
                _real_within_project(real_project, p, "src/vendor/three 内容")
    for src_item in VENDOR.rglob("*"):
        dest = dst_vendor / src_item.relative_to(VENDOR)
        if _is_link_like(dest):
            raise StudioError(
                "PROJECT_VENDOR_LINKED",
                f"vendor 目标含符号链接/目录联接，拒绝覆盖: {dest}")
        _real_within_project(real_project, dest, "vendor 目标")

    src_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(VENDOR, dst_vendor, dirs_exist_ok=True)
    dst_clock.parent.mkdir(parents=True, exist_ok=True)
    if not dst_clock.exists() or dst_clock.read_bytes() != CLOCK_JS.read_bytes():
        shutil.copy2(CLOCK_JS, dst_clock)

    if custom_file is not None:
        custom_file.write_text(info["custom_source"], encoding="utf-8")
    if mode == "model":
        raw = model_path.read_bytes()
        b64 = base64.b64encode(raw).decode("ascii")
        model_js.write_text(
            "window.ABTHREE_EMBED_MODEL = " + json.dumps({"name": model_path.name, "bytes": len(raw), "base64": b64}, ensure_ascii=False) + ";\n",
            encoding="utf-8")
        cfg.pop("modelUrl", None)
        cfg["embedModel"] = True
        cfg["modelName"] = model_path.name

    if info["transparent"]:
        body_bg = "background: transparent;"
    else:
        body_bg = f"background: {bg_gradient(info['bg'] or '#101018')}; background-color: {info['bg'] or '#101018'};"
    w, h = cfg["width"], cfg["height"]
    cfg_json = json.dumps(cfg, ensure_ascii=False).replace("</", "<" + chr(92) + "/")
    title = f"Artboard 3D · {cfg.get('preset') or mode}"
    script_tags = [
        f"<script>window.DUR = {dur:g};</script>",
        '<script src="./vendor/artboard-clock.js"></script>',
        *extra_body_tags,
        '<script src="./vendor/three/three.min.js"></script>',
        f'<script>window.ABTHREE_CONFIG = {cfg_json};</script>',
        '<script src="./vendor/three/runtime.js"></script>',
    ]
    snippet = (
        f'<canvas id="ab-three-canvas" class="ab-three-canvas" style="display:block;width:{w}px;height:{h}px"></canvas>\n'
        + "\n".join(script_tags)
    )
    html = (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
        f'<title>{title}</title>\n'
        '<!-- Generated by artboard scripts/three_studio.py embed · offline three.js r187 (MIT) · deterministic __seek(t) -->\n'
        f'<style>html,body{{margin:0;padding:0;width:{w}px;height:{h}px;overflow:hidden;{body_bg}}}'
        f'canvas.ab-three-canvas{{display:block;width:{w}px;height:{h}px;}}</style></head><body>\n'
        f'<canvas id="ab-three-canvas" class="ab-three-canvas"></canvas>\n'
        + "\n".join(script_tags) + '\n</body></html>\n'
    )
    html_path.write_text(html, encoding="utf-8")
    # 校验写出内容完整
    if not html_path.is_file() or html_path.stat().st_size < 200:
        raise StudioError("EMBED_WRITE_FAILED", f"写入失败: {html_path}")

    files = [str(html_path), str(dst_clock)] + extra_files
    for p in sorted(dst_vendor.rglob("*")):
        if p.is_file():
            files.append(str(p))
    result = {
        "ok": True, "mode": mode, "project": str(project), "html": str(html_path),
        "rel": html_path.relative_to(project).as_posix(),
        "vendor": str(dst_vendor), "clock": str(dst_clock),
        "files": files, "snippet": snippet, "config": cfg, "dur": dur,
        "width": w, "height": h, "transparent": info["transparent"],
        "seek": ["window.__seek(t)", "window.__SEEK__(t)", "window.__ab.seek(t)"],
        "video": f"python scripts/render_video_seek.py {html_path} --format mp4 --out out.mp4",
    }
    if mode == "preset":
        result["preset"] = cfg["preset"]
    emit(result)
    return 0


# ------------------------------------------------------------------ list + CLI

def cmd_list(args) -> int:
    emit({
        "ok": True,
        "three": THREE_VERSION,
        "license": THREE_LICENSE,
        "vendor": "vendor/three",
        "presets": [
            {"id": k, "label": v["label"], "summary": v["summary"],
             "defaultLighting": v.get("defaultLighting"), "defaultMaterial": v.get("defaultMaterial"),
             "defaultColors": v.get("defaultColors", []), "params": v.get("params", [])}
            for k, v in PRESETS.items()
        ],
        "lighting": [{"id": k, "label": v["label"], "summary": v["summary"]} for k, v in LIGHTING.items()],
        "materials": [{"id": k, "label": v["label"], "summary": v["summary"]} for k, v in MATERIALS.items()],
        "cameras": [{"id": k, **v} for k, v in CAMERA_PRESETS.items()],
    })
    return 0


def _add_scene_options(p):
    p.add_argument("--preset", help=f"内置预设: {', '.join(PRESETS)}")
    p.add_argument("--model", help="外部本地 .glb/.gltf 模型(自动居中 + 包围盒取景 + 棚拍灯光)")
    p.add_argument("--script", help="自定义 Three.js 场景脚本: export function buildScene(THREE, ctx)")
    p.add_argument("--text", help="text-3d 文本(支持中文/英文;默认 声波)")
    p.add_argument("--font", help="字体:fonts/ 目录名/文件名或本地字体路径")
    p.add_argument("--weight", type=float, default=None, help="可变字体 wght 轴(1..1000,默认 800)")
    p.add_argument("--bevel", type=float, default=None, help="text-3d 倒角(em 单位,默认 0.022;0 关闭)")
    p.add_argument("--depth", type=float, default=None, help="text-3d 挤出深度(em 单位,默认 0.24)")
    p.add_argument("--lighting", help=f"灯光预设: {', '.join(LIGHTING)}")
    p.add_argument("--material", help=f"材质预设: {', '.join(MATERIALS)}")
    p.add_argument("--colors", help="逗号分隔十六进制色板: #primary,#accent,#rim")
    p.add_argument("--camera", help=f"azim,elev,dist 或命名预设: {', '.join(CAMERA_PRESETS)}")
    p.add_argument("--width", type=int, default=1080, help="画布 CSS 宽(默认 1080)")
    p.add_argument("--height", type=int, default=1080, help="画布 CSS 高(默认 1080)")


def build_parser() -> argparse.ArgumentParser:
    parser = _ArgParser(prog="three_studio.py", description=__doc__,
                        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="列出内置预设 / 灯光 / 材质 / 视角")

    p_render = sub.add_parser("render", help="渲染 3D 场景为高分辨率 PNG(默认透明底)")
    _add_scene_options(p_render)
    p_render.add_argument("--time", type=float, default=0.0, help="确定性动画时间戳 t 秒(默认 0)")
    p_render.add_argument("--scale", type=float, default=2.0, help="像素倍率(默认 2 = Retina)")
    p_render.add_argument("--transparent", action="store_true", default=False, help="透明底输出(未传 --bg 时默认开启)")
    p_render.add_argument("--bg", help="不透明背景色 #RRGGBB(传入即默认不透明;显式 --transparent 可覆盖)")
    p_render.add_argument("--trim", action="store_true", default=False,
                          help="裁剪透明 RGBA 到紧致非零 alpha 包围盒（仍始终返回 alpha_bbox）")
    p_render.add_argument("--trim-pad", dest="trim_pad", type=int, default=8,
                          help="--trim 裁剪时保留的透明边距 px（默认 8）")
    p_render.add_argument("--out", help="输出 PNG 路径")

    p_embed = sub.add_parser("embed", help="输出离线可嵌入 HTML 片段并复制 vendor/three/ 到项目")
    _add_scene_options(p_embed)
    p_embed.add_argument("--time", type=float, default=None, help="初始帧时间戳(默认 0)")
    p_embed.add_argument("--scale", type=float, default=None, help="固定像素倍率(默认随设备 devicePixelRatio)")
    p_embed.add_argument("--transparent", action="store_true", default=False, help="透明底(未传 --bg 时默认开启)")
    p_embed.add_argument("--bg", help="不透明背景色 #RRGGBB")
    p_embed.add_argument("--project", required=True, help="目标 Artboard 项目目录(写入 <project>/src/)")
    p_embed.add_argument("--name", help="HTML 文件名(默认 three_<preset>.html)")
    p_embed.add_argument("--dur", type=float, default=3.0, help="window.DUR 时长秒(默认 3)")
    return parser


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    try:
        args = build_parser().parse_args(argv)
        if args.command == "list":
            return cmd_list(args)
        if args.command == "render":
            return cmd_render(args)
        if args.command == "embed":
            return cmd_embed(args)
        raise StudioError("BAD_COMMAND", f"未知子命令: {args.command}")
    except StudioError as exc:
        payload = {"ok": False, "error": exc.code, "message": exc.message}
        payload.update(exc.extra)
        emit(payload)
        return 1
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        emit({"ok": False, "error": "INTERNAL_ERROR", "message": f"{type(exc).__name__}: {exc}"})
        return 1


if __name__ == "__main__":
    sys.exit(main())
