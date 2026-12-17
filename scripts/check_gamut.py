# -*- coding: utf-8 -*-
"""artboard 2D 色域 / 通道诊断（纯 Python + Pillow/numpy；支持 --schema / --example / --brief）。

检测内容：
- 图像色彩模式（RGB / RGBA / CMYK / L / LA / P 等）、尺寸与 ICC Profile 色彩空间
  （识别 Display P3 / AdobeRGB / CMYK 等非 sRGB 并给出非阻断告警）；
- 各通道统计：R/G/B（及可选 A，灰度图为 L/LA）的 min / max / mean / std /
  clipped_low_pct（==0 像素占比 %）/ clipped_high_pct（==255 像素占比 %）；
- `--print-check`：计算高饱和溢出 CMYK 色域风险像素比例（HSV 饱和度 > 0.85 或
  朴素 RGB→CMYK 总墨量 TAC > 300% 的像素）；
- `--export-channels DIR`：导出灰度诊断图 channel_R.png / channel_G.png /
  channel_B.png（可选 channel_A.png）与 channel_L.png。

用法：
  python scripts/check_gamut.py <image> [--print-check] [--export-channels DIR] [--brief]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import _cli_contract as contract  # noqa: E402

GAMUT_SCHEMA = {
    "name": "check_gamut.py",
    "description": "2D 色域/通道诊断：模式、尺寸、ICC 色彩空间（非 sRGB 告警）、通道裁剪统计、CMYK 风险与单通道灰度诊断导出",
    "usage": "check_gamut.py <image> [--print-check] [--export-channels DIR] [--brief]",
    "args": {"image": "待诊断图片路径（PNG/JPG/WebP/TIFF 等 Pillow 可读格式）",
             "--print-check": "计算高饱和溢出 CMYK 色域风险像素比例（饱和度>0.85 或 TAC>300%）",
             "--export-channels": "导出单通道灰度诊断图到指定目录"},
    "flags": ["--schema", "--example", "--brief"],
    "output": {
        "ok": "bool", "format": "str", "mode": "str", "width": "int", "height": "int",
        "icc": {"present": "bool", "is_srgb": "bool", "color_space": "str", "description": "str",
                "size_bytes": "int", "warnings": "list[str]"},
        "channels": {"<R|G|B|A|L>": {"min": "int", "max": "int", "mean": "number", "std": "number",
                                     "clipped_low_pct": "number", "clipped_high_pct": "number"}},
        "print_check": {"high_saturation_pct": "number", "overflow_risk_pct": "number",
                        "risk_ratio_pct": "number", "total_pixels": "int"},
        "exported_channels": "list[str]", "warnings": "list[str]",
    },
    "exit_codes": {"0": "成功", "1": "文件不存在 / 无法解码 / 参数错误"},
}

GAMUT_EXAMPLE = {
    "commands": [
        "python scripts/check_gamut.py export/poster.png",
        "python scripts/check_gamut.py export/poster.png --print-check --brief",
        "python scripts/check_gamut.py export/poster.png --print-check --export-channels .artboard/gamut",
        "python scripts/check_gamut.py --schema",
    ],
    "notes": "颜色空间识别基于 ICC 文本关键字；高饱和风险为启发式（S>0.85 或 TAC>300%），非阻断告警。",
}

_SRGB_RISK_NOTE = "检测到非 sRGB ICC 配置，屏幕/印刷转换可能产生色偏（非阻断告警）。"


def _json_default(v):
    return float(v) if hasattr(v, "item") else str(v)


def _icc_keywords(data: bytes) -> tuple[str, str, bool]:
    """从 ICC 二进制中提取可读描述并归类色彩空间。返回 (color_space, description, is_srgb)。"""
    low = data.lower()
    try:
        latin = data.decode("latin-1", errors="ignore").lower()
    except Exception:  # noqa: BLE001
        latin = ""
    hay = low + b"\n" + latin.encode("latin-1", errors="ignore")
    try:
        u16 = data.decode("utf-16-be", errors="ignore").lower()
    except Exception:  # noqa: BLE001
        u16 = ""
    hay_s = hay.decode("latin-1", errors="ignore") + "\n" + u16

    def has(*keys: str) -> bool:
        return any(k in hay_s for k in keys)

    if has("display p3", "displayp3", "display p3"):
        return "Display P3", "Display P3", False
    if has("adobe rgb", "adobe-rgb", "adobergb", "adobe rgb (1998)"):
        return "AdobeRGB", "Adobe RGB (1998)", False
    if has("cmyk", "fogra", "swop", "coated", "uncoated"):
        return "CMYK", "CMYK ICC profile", False
    if has("srgb"):
        return "sRGB", "sRGB", True
    if has("prophoto"):
        return "ProPhoto RGB", "ProPhoto RGB", False
    if has("rec.2020", "rec2020", "bt2020"):
        return "Rec.2020", "Rec.2020", False
    # 尝试提取 desc 标签附近的可打印 ASCII 文本作为描述
    printable = []
    cur = []
    for b in data:
        if 32 <= b < 127:
            cur.append(chr(b))
        else:
            if len(cur) >= 4:
                printable.append("".join(cur))
            cur = []
    if len(cur) >= 4:
        printable.append("".join(cur))
    desc = ""
    for s in printable:
        if any(ch.isalpha() for ch in s) and s.strip().lower() not in ("desc", "mluc"):
            desc = s.strip()[:120]
            break
    return "unknown", desc or "嵌入 ICC（未识别色彩空间）", False


def _channel_stats(arr):
    """arr: float/uint8 单通道 2D 数组。返回统计字典（0..255 刻度）。"""
    import numpy as np

    a = arr.astype(np.float32)
    total = int(a.size)
    if total == 0:
        return {"min": 0, "max": 0, "mean": 0.0, "std": 0.0,
                "clipped_low_pct": 0.0, "clipped_high_pct": 0.0}
    return {
        "min": int(round(float(a.min()))),
        "max": int(round(float(a.max()))),
        "mean": round(float(a.mean()), 4),
        "std": round(float(a.std()), 4),
        "clipped_low_pct": round(100.0 * float((a <= 0.0).sum()) / total, 4),
        "clipped_high_pct": round(100.0 * float((a >= 255.0).sum()) / total, 4),
    }


def _print_check(rgb: "np.ndarray") -> dict:
    """高饱和溢出 CMYK 色域风险：HSV S>0.85 或朴素 CMYK 总墨量 TAC>300%。"""
    import numpy as np

    px = rgb.astype(np.float32) / 255.0
    total = int(px.shape[0] * px.shape[1])
    if total == 0:
        return {"high_saturation_pct": 0.0, "overflow_risk_pct": 0.0, "risk_ratio_pct": 0.0,
                "risk_pct": 0.0, "high_saturation_pixels": 0, "tac_overflow_pixels": 0,
                "risk_pixels": 0, "total_pixels": 0, "tac_limit_pct": 300.0,
                "high_saturation_threshold": 0.85}
    r, g, b = px[..., 0], px[..., 1], px[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    delta = mx - mn
    sat = np.where(mx > 1e-6, delta / np.maximum(mx, 1e-6), 0.0)
    high_sat = sat > 0.85
    # 朴素 RGB→CMYK（不依赖 ICC）
    k = 1.0 - mx
    denom = np.where(1.0 - k > 1e-6, 1.0 - k, 1.0)
    c = np.where(mx > 1e-6, (1.0 - r - k) / denom, 0.0)
    m = np.where(mx > 1e-6, (1.0 - g - k) / denom, 0.0)
    y = np.where(mx > 1e-6, (1.0 - b - k) / denom, 0.0)
    tac = c + m + y + k
    tac_overflow = tac > 3.0
    risk = high_sat | tac_overflow
    hs = int(high_sat.sum())
    to = int(tac_overflow.sum())
    rk = int(risk.sum())
    pct = lambda n: round(100.0 * n / total, 4)  # noqa: E731
    return {
        "high_saturation_threshold": 0.85,
        "high_saturation_pixels": hs,
        "high_saturation_pct": pct(hs),
        "high_saturation_ratio_pct": pct(hs),
        "tac_limit_pct": 300.0,
        "tac_overflow_pixels": to,
        "tac_overflow_pct": pct(to),
        "risk_pixels": rk,
        "total_risk_pixels": rk,
        "total_pixels": total,
        "risk_ratio_pct": pct(rk),
        "risk_pct": pct(rk),
        "overflow_risk_pct": pct(rk),
    }


def analyze(path: str):
    from PIL import Image
    import numpy as np

    with Image.open(path) as im:
        fmt = im.format or os.path.splitext(path)[1].lstrip(".").upper()
        mode = im.mode
        width, height = im.size
        info = dict(im.info or {})
        icc_bytes = info.get("icc_profile") or b""
        if isinstance(icc_bytes, str):
            icc_bytes = icc_bytes.encode("latin-1", errors="ignore")
        has_alpha = mode in ("RGBA", "LA") or ("transparency" in info and mode in ("P", "RGB", "L"))
        # 归一化到 RGB / RGBA / L / LA 供分析
        if mode in ("L", "LA"):
            gray = np.asarray(im.convert("L"), dtype=np.uint8)
            alpha = np.asarray(im.getchannel("A"), dtype=np.uint8) if mode == "LA" else None
            rgb_img = im.convert("RGB")
            rgb = np.asarray(rgb_img, dtype=np.uint8)
        else:
            if has_alpha:
                rgba = im.convert("RGBA")
                arr = np.asarray(rgba, dtype=np.uint8)
                rgb = arr[..., :3]
                alpha = arr[..., 3]
            else:
                rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
                alpha = None
            gray = np.asarray(Image.fromarray(rgb, "RGB").convert("L"), dtype=np.uint8)
        # 重新打开独立对象后导出通道（避免 with 关闭）
        src_for_export = Image.open(path)
        src_for_export.load()
        gray_export = np.asarray(src_for_export.convert("L"), dtype=np.uint8)

    channels = {}
    if mode in ("L", "LA"):
        channels["L"] = _channel_stats(gray)
        if mode == "LA" and alpha is not None:
            channels["A"] = _channel_stats(alpha)
    else:
        r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        channels["R"] = _channel_stats(r)
        channels["G"] = _channel_stats(g)
        channels["B"] = _channel_stats(b)
        if alpha is not None:
            channels["A"] = _channel_stats(alpha)
    if mode == "CMYK":
        try:
            cmyk = np.asarray(src_for_export, dtype=np.uint8)
            if cmyk.ndim == 3 and cmyk.shape[-1] == 4:
                for idx, name in enumerate(("C", "M", "Y", "K")):
                    channels[name] = _channel_stats(cmyk[..., idx])
        except Exception:  # noqa: BLE001
            pass
    try:
        src_for_export.close()
    except Exception:  # noqa: BLE001
        pass

    icc_present = bool(icc_bytes)
    icc_warnings = []
    if icc_present:
        cs, desc, is_srgb = _icc_keywords(icc_bytes)
        if not is_srgb:
            icc_warnings.append(_SRGB_RISK_NOTE + f" 识别为 {cs}.")
    else:
        cs, desc, is_srgb = "untagged", "", (mode not in ("CMYK",))
        if mode == "CMYK":
            icc_warnings.append("图像模式为 CMYK（非 sRGB），转屏显可能偏色（非阻断告警）。")

    icc = {
        "present": icc_present,
        "size_bytes": len(icc_bytes),
        "color_space": cs,
        "description": desc,
        "is_srgb": bool(is_srgb),
        "warnings": icc_warnings,
    }

    warnings = list(icc_warnings)
    # 通道裁剪提示（非阻断）
    for name in ("R", "G", "B"):
        st = channels.get(name)
        if st and (st["clipped_high_pct"] > 5.0 or st["clipped_low_pct"] > 5.0):
            warnings.append(f"通道 {name} 存在明显裁剪（低 {st['clipped_low_pct']}% / 高 {st['clipped_high_pct']}%），可能丢失层次。")

    return {
        "ok": True,
        "cmd": "check_gamut",
        "file": os.path.abspath(path),
        "format": fmt,
        "mode": mode,
        "width": width,
        "height": height,
        "has_alpha": bool(alpha is not None),
        "size_bytes": os.path.getsize(path),
        "icc": icc,
        "channels": channels,
        "warnings": warnings,
        "_rgb": rgb,
        "_gray": gray_export,
        "_alpha": alpha,
    }


def export_channels(result: dict, out_dir: str) -> tuple[list[str], list[str]]:
    from PIL import Image
    import numpy as np

    os.makedirs(out_dir, exist_ok=True)
    names: list[str] = []
    paths: list[str] = []
    rgb = result["_rgb"]
    mode = result["mode"]
    items: list[tuple[str, "np.ndarray"]] = []
    if mode in ("L", "LA"):
        items.append(("channel_L.png", result["_gray"]))
    else:
        items.append(("channel_R.png", rgb[..., 0]))
        items.append(("channel_G.png", rgb[..., 1]))
        items.append(("channel_B.png", rgb[..., 2]))
    alpha = result.get("_alpha")
    if alpha is not None:
        items.append(("channel_A.png", alpha))
    if mode not in ("L", "LA"):
        items.append(("channel_L.png", result["_gray"]))
    for fn, arr in items:
        p = os.path.join(out_dir, fn)
        Image.fromarray(np.asarray(arr, dtype=np.uint8), "L").save(p, format="PNG")
        names.append(fn)
        paths.append(os.path.abspath(p))
    return names, paths


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    raw = list(sys.argv[1:] if argv is None else argv)
    handled, rest, _flags = contract.prehandle_argv(
        raw, script="check_gamut.py", schema=GAMUT_SCHEMA, example=GAMUT_EXAMPLE)
    if handled is not None:
        return handled
    p = argparse.ArgumentParser(
        prog="check_gamut.py",
        description="artboard 2D 色域/通道诊断（ICC/通道裁剪/CMYK 风险/单通道导出）")
    p.add_argument("image", help="图片路径")
    p.add_argument("--print-check", dest="print_check", action="store_true",
                   help="计算高饱和溢出 CMYK 色域风险像素比例")
    p.add_argument("--export-channels", dest="export_channels", default="", metavar="DIR",
                   help="导出单通道灰度诊断图到目录")
    a = p.parse_args(rest)

    if not os.path.isfile(a.image):
        contract.emit_json({"ok": False, "cmd": "check_gamut", "error": "INPUT_NOT_FOUND",
                            "path": a.image, "hint": "检查图片路径是否存在"})
        return 1
    try:
        result = analyze(a.image)
    except Exception as exc:  # noqa: BLE001
        contract.emit_json({"ok": False, "cmd": "check_gamut", "error": "BAD_IMAGE",
                            "path": a.image, "detail": f"{type(exc).__name__}: {exc}"})
        return 1

    if a.print_check:
        pc = _print_check(result["_rgb"])
        result["print_check"] = pc
        if pc["risk_ratio_pct"] > 0:
            result["warnings"].append(
                f"高饱和/超出 CMYK 风险像素占比 {pc['risk_ratio_pct']}%（饱和度>0.85 或 TAC>300%，非阻断告警）。")
    if a.export_channels:
        try:
            names, paths = export_channels(result, a.export_channels)
        except Exception as exc:  # noqa: BLE001
            contract.emit_json({"ok": False, "cmd": "check_gamut", "error": "EXPORT_FAILED",
                                "dir": a.export_channels, "detail": f"{type(exc).__name__}: {exc}"})
            return 1
        result["export_dir"] = os.path.abspath(a.export_channels)
        result["exported_channels"] = names
        result["exported_paths"] = paths

    result.pop("_rgb", None)
    result.pop("_gray", None)
    result.pop("_alpha", None)
    contract.emit_json(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
