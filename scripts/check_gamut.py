# -*- coding: utf-8 -*-
"""artboard 2D 色域 / 通道诊断（V2.2.9 真实 LittleCMS 色彩管理；支持 --schema / --example / --brief）。

检测内容：
- 图像色彩模式（RGB / RGBA / CMYK / L / LA / P 等）、尺寸与 ICC Profile 色彩空间
  （识别 Display P3 / AdobeRGB / CMYK 等非 sRGB 并给出非阻断告警）；
- 各通道统计：R/G/B（及可选 A，灰度图为 L/LA）的 min / max / mean / std /
  clipped_low_pct（==0 像素占比 %）/ clipped_high_pct（==255 像素占比 %）；
- `--print-check`：计算高饱和溢出 CMYK 色域风险像素比例（HSV 饱和度 > 0.85 或
  朴素 RGB→CMYK 总墨量 TAC > 300% 的像素）；
- `--export-channels DIR`：导出灰度诊断图 channel_R.png / channel_G.png /
  channel_B.png（可选 channel_A.png）与 channel_L.png；
- V2.2.9：`--icc-profile PATH`（PIL.ImageCms 读取真实 ICC 名称/色彩空间）、
  `--soft-proof`（LittleCMS 软打样色偏统计，外部 ICC 或内置 sRGB/CMYK 近似）、
  `--gamut-mask OUT.png`（超色域/高饱和警告热力图）。

用法：
  python scripts/check_gamut.py <image> [--print-check] [--export-channels DIR]
      [--icc-profile PATH] [--soft-proof] [--gamut-mask OUT.png] [--brief]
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
    "description": "2D 色域/通道诊断（V2.2.9 LittleCMS 真色彩管理）：模式/尺寸/ICC 色彩空间、通道裁剪统计、CMYK 风险、软打样色偏、超色域高饱和热力图与单通道灰度诊断导出",
    "usage": "check_gamut.py <image> [--print-check] [--export-channels DIR] [--icc-profile PATH] [--soft-proof] [--gamut-mask OUT.png] [--brief]",
    "args": {"image": "待诊断图片路径（PNG/JPG/WebP/TIFF 等 Pillow 可读格式）",
             "--print-check": "计算高饱和溢出 CMYK 色域风险像素比例（饱和度>0.85 或 TAC>300%）",
             "--export-channels": "导出单通道灰度诊断图到指定目录",
             "--icc-profile": "外部 ICC Profile 路径（ImageCms 读取名称/色彩空间；--soft-proof 时作为打样目标）",
             "--soft-proof": "软打样色偏统计（LittleCMS；外部 ICC 或内置 sRGB/CMYK 近似）",
             "--gamut-mask": "导出超色域/高饱和警告热力图 PNG 输出路径"},
    "flags": ["--schema", "--example", "--brief"],
    "output": {
        "ok": "bool", "format": "str", "mode": "str", "width": "int", "height": "int",
        "icc": {"present": "bool", "is_srgb": "bool", "color_space": "str", "description": "str",
                "size_bytes": "int", "warnings": "list[str]"},
        "icc_profile": {"path": "str|null", "name": "str", "description": "str",
                        "color_space": "str", "connection_space": "str", "valid": "bool"},
        "channels": {"<R|G|B|A|L>": {"min": "int", "max": "int", "mean": "number", "std": "number",
                                     "clipped_low_pct": "number", "clipped_high_pct": "number"}},
        "print_check": {"high_saturation_pct": "number", "overflow_risk_pct": "number",
                        "risk_ratio_pct": "number", "total_pixels": "int"},
        "soft_proof": {"enabled": "bool", "engine": "str", "proof_profile": "object",
                       "mean_delta": "number", "max_delta": "number", "mean_delta_e": "number",
                       "pixels_changed_pct": "number", "warnings": "list[str]"},
        "gamut_mask": {"path": "str", "width": "int", "height": "int",
                       "warning_pixels": "int", "warning_pct": "number"},
        "exported_channels": "list[str]", "warnings": "list[str]",
    },
    "exit_codes": {"0": "成功", "1": "文件/ICC 不存在、无法解码、坏 ICC 或参数错误"},
    "littlecms": {"engine": "PIL.ImageCms", "libraries": ["lcms2"], "rendering_intent": "perceptual"},
}

GAMUT_EXAMPLE = {
    "commands": [
        "python scripts/check_gamut.py export/poster.png",
        "python scripts/check_gamut.py export/poster.png --print-check --brief",
        "python scripts/check_gamut.py export/poster.png --print-check --export-channels .artboard/gamut",
        "python scripts/check_gamut.py export/poster.png --soft-proof --gamut-mask .artboard/gamut_mask.png",
        "python scripts/check_gamut.py export/poster.png --icc-profile /path/to/printer.icc --soft-proof --gamut-mask mask.png",
        "python scripts/check_gamut.py --schema",
    ],
    "notes": "V2.2.8 参数/字段 100% 保留；V2.2.9 新增 LittleCMS 真实 ICC 读取与软打样色偏统计（外部 ICC 或内置 CMYK 近似），全部告警非阻断。",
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


# --------------------------------------------------------------------------- #
# V2.2.9 LittleCMS 真实色彩管理（外部 ICC / 内置 CMYK 近似 / 软打样 / 色域热力图）
# --------------------------------------------------------------------------- #
def _builtin_srgb():
    from PIL import ImageCms
    return ImageCms.createProfile("sRGB")


def _lcms_profile_info(profile) -> dict:
    """读取 ImageCms profile 名称/描述/头部色彩空间（兼容 CmsProfile 与 ImageCmsProfile）。"""
    from PIL import ImageCms
    core = getattr(profile, "profile", profile)
    cs = ""
    for field in ("xcolor_space", "color_space"):
        try:
            v = getattr(core, field)
            if v:
                cs = str(v).strip()
                break
        except Exception:  # noqa: BLE001
            continue
    conn = ""
    try:
        conn = str(getattr(core, "connection_space", "") or "").strip()
    except Exception:  # noqa: BLE001
        conn = ""

    def _call(fn) -> str:
        for obj in (profile, core):
            try:
                return str(fn(obj)).strip()
            except Exception:  # noqa: BLE001
                continue
        return ""

    return {
        "name": _call(ImageCms.getProfileName),
        "description": _call(ImageCms.getProfileDescription),
        "color_space": cs,
        "connection_space": conn,
    }


def load_external_icc(path: str):
    """加载外部 ICC；返回 (profile_obj, info)。文件不存在抛 FileNotFoundError，坏 ICC 抛 ValueError。"""
    from PIL import ImageCms
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    try:
        prof = ImageCms.getOpenProfile(path)
        info = _lcms_profile_info(prof)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"{type(exc).__name__}: {exc}") from exc
    if not info.get("color_space") and not info.get("name"):
        raise ValueError("无法读取 ICC 头部元数据")
    info["path"] = os.path.abspath(path)
    info["valid"] = True
    info["source"] = "external"
    return prof, info


def _icc_bytes_profile(icc_bytes: bytes):
    """尝试用 LittleCMS 读取嵌入 ICC（fake ICC 字节会抛异常）。"""
    import io
    from PIL import ImageCms
    prof = ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes))
    return prof, _lcms_profile_info(prof)


def _find_builtin_cmyk_profile():
    """寻找可用的系统 CMYK ICC（跨平台常见目录）；找不到返回 (None, None, '')。"""
    from PIL import ImageCms
    import glob
    candidates = [
        r"C:\Windows\System32\spool\drivers\color\RSWOP.icm",
        "/usr/share/color/icc/ghostscript/default_cmyk.icc",
        "/usr/share/color/icc/colord/SWOP2006_Coated5v2.icc",
        "/Library/ColorSync/Profiles/Generic CMYK Profile.icc",
        "/System/Library/ColorSync/Profiles/Generic CMYK Profile.icc",
    ]
    for d in (r"C:\Windows\System32\spool\drivers\color", "/usr/share/color/icc",
              "/usr/local/share/color/icc", "/Library/ColorSync/Profiles",
              "/System/Library/ColorSync/Profiles"):
        if os.path.isdir(d):
            try:
                candidates.extend(glob.glob(os.path.join(d, "*.icm")))
                candidates.extend(glob.glob(os.path.join(d, "*.icc")))
            except Exception:  # noqa: BLE001
                pass
    seen = set()
    for path in candidates:
        if not path or path in seen or not os.path.isfile(path):
            continue
        seen.add(path)
        try:
            prof = ImageCms.getOpenProfile(path)
            info = _lcms_profile_info(prof)
            if str(info.get("color_space", "")).upper() == "CMYK":
                return prof, info, path
        except Exception:  # noqa: BLE001
            continue
    return None, None, ""


def _approx_cmyk_roundtrip(rgb):
    """内置 CMYK 近似：朴素 RGB→CMYK（TAC 限墨 180%）→RGB，产生高饱和色域压缩。"""
    import numpy as np
    px = rgb.astype(np.float32) / 255.0
    r, g, b = px[..., 0], px[..., 1], px[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    k = 1.0 - mx
    denom = np.where(1.0 - k > 1e-6, 1.0 - k, 1.0)
    c = np.where(mx > 1e-6, (1.0 - r - k) / denom, 0.0)
    m = np.where(mx > 1e-6, (1.0 - g - k) / denom, 0.0)
    y = np.where(mx > 1e-6, (1.0 - b - k) / denom, 0.0)
    tac = c + m + y + k
    limit = 1.8
    excess = np.maximum(tac - limit, 0.0)
    cmy_sum = np.maximum(c + m + y, 1e-6)
    scale = np.where(tac > limit, np.maximum((tac - excess) / cmy_sum, 0.0), 1.0)
    c, m, y = c * scale, m * scale, y * scale
    r2 = (1.0 - c) * (1.0 - k)
    g2 = (1.0 - m) * (1.0 - k)
    b2 = (1.0 - y) * (1.0 - k)
    out = np.clip(np.stack([r2, g2, b2], axis=-1), 0.0, 1.0)
    return (out * 255.0 + 0.5).astype(np.uint8)


def _soft_proof_with_profile(rgb, proof_prof, proof_cs: str, source_prof=None):
    """经外部/内置 ICC 往返软打样：sRGB→proof space→sRGB。返回 RGB uint8 数组。"""
    from PIL import Image, ImageCms
    import numpy as np
    src = source_prof or _builtin_srgb()
    dst = _builtin_srgb()
    img = Image.fromarray(rgb, "RGB")
    mode_map = {"RGB": "RGB", "CMYK": "CMYK", "GRAY": "L", "GRAYSCALE": "L", "LAB": "LAB"}
    out_mode = mode_map.get(str(proof_cs or "").upper())
    if not out_mode:
        raise ValueError(f"不支持的 proof 色彩空间: {proof_cs!r}")
    t1 = ImageCms.profileToProfile(img, src, proof_prof, renderingIntent=ImageCms.Intent.PERCEPTUAL,
                                   outputMode=out_mode)
    back = ImageCms.profileToProfile(t1, proof_prof, dst, renderingIntent=ImageCms.Intent.PERCEPTUAL,
                                     outputMode="RGB")
    return np.asarray(back.convert("RGB"), dtype=np.uint8)


def _soft_proof_stats(rgb, proof_rgb, *, engine: str, source_info: dict, proof_info: dict):
    """对比原图与软打样图，输出 RGB/Lab(ΔE76) 色偏统计与逐像素差值图。"""
    import numpy as np
    from PIL import Image, ImageCms
    orig = rgb.astype(np.float32)
    pr = proof_rgb.astype(np.float32)
    h, w = orig.shape[:2]
    total = int(h * w)
    absdiff = np.abs(orig - pr)
    pix_mean = absdiff.mean(axis=2)
    pix_max = absdiff.max(axis=2)
    threshold = 2.0
    changed = pix_max > threshold
    mean_delta = round(float(absdiff.mean()), 4) if total else 0.0
    max_delta = round(float(pix_mean.max()), 4) if total else 0.0
    max_ch = round(float(absdiff.max()), 4) if total else 0.0
    changed_n = int(changed.sum())
    mean_de = max_de = None
    de_method = "CIE76 (LittleCMS sRGB→LAB)"
    try:
        srgb = _builtin_srgb()
        lab_prof = ImageCms.createProfile("LAB")
        tr = ImageCms.buildTransform(srgb, lab_prof, "RGB", "LAB",
                                     renderingIntent=ImageCms.Intent.PERCEPTUAL)
        lab_o = np.asarray(ImageCms.applyTransform(Image.fromarray(rgb, "RGB"), tr), dtype=np.float32)
        lab_p = np.asarray(ImageCms.applyTransform(Image.fromarray(proof_rgb, "RGB"), tr), dtype=np.float32)
        dL = (lab_o[..., 0] - lab_p[..., 0]) * (100.0 / 255.0)
        da = lab_o[..., 1] - lab_p[..., 1]
        db = lab_o[..., 2] - lab_p[..., 2]
        de = np.sqrt(dL * dL + da * da + db * db)
        mean_de = round(float(de.mean()), 4) if total else 0.0
        max_de = round(float(de.max()), 4) if total else 0.0
    except Exception as exc:  # noqa: BLE001
        de_method = f"unavailable ({type(exc).__name__})"
    changed_pct = round(100.0 * changed_n / total, 4) if total else 0.0
    warnings = []
    if mean_delta > 0.5:
        warnings.append(f"软打样平均 RGB 色偏 {mean_delta}（0–255 刻度），高饱和区域可能超出目标色域（非阻断告警）。")
    out = {
        "enabled": True,
        "engine": engine,
        "rendering_intent": "perceptual",
        "source_profile": source_info,
        "proof_profile": proof_info,
        "mean_delta": mean_delta,
        "max_delta": max_delta,
        "mean_delta_rgb": mean_delta,
        "max_delta_rgb": max_delta,
        "max_channel_delta": max_ch,
        "mean_delta_e": mean_de,
        "max_delta_e": max_de,
        "delta_e_method": de_method,
        "delta_e_76_mean": mean_de,
        "delta_e_76_max": max_de,
        "pixels_changed": changed_n,
        "pixels_changed_pct": changed_pct,
        "changed_pct": changed_pct,
        "threshold_channel_delta": threshold,
        "total_pixels": total,
        "warnings": warnings,
    }
    return out, pix_mean


def _gamut_risk_fields(rgb):
    """复用 V2.2.8 风险判据，返回 (sat, tac, risk_mask) numpy 数组。"""
    import numpy as np
    px = rgb.astype(np.float32) / 255.0
    r, g, b = px[..., 0], px[..., 1], px[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    k = 1.0 - mx
    denom = np.where(1.0 - k > 1e-6, 1.0 - k, 1.0)
    c = np.where(mx > 1e-6, (1.0 - r - k) / denom, 0.0)
    m = np.where(mx > 1e-6, (1.0 - g - k) / denom, 0.0)
    y = np.where(mx > 1e-6, (1.0 - b - k) / denom, 0.0)
    tac = c + m + y + k
    return sat, tac, (sat > 0.85) | (tac > 3.0)


def _write_gamut_mask(rgb, out_path: str, soft_delta_map=None) -> dict:
    """导出超色域/高饱和警告热力图（黑→红→黄→白），返回统计。"""
    import numpy as np
    from PIL import Image
    sat, tac, risk = _gamut_risk_fields(rgb)
    score = np.zeros(sat.shape, dtype=np.float32)
    high = sat > 0.85
    score = np.where(high, 0.55 + 0.45 * np.clip((sat - 0.85) / 0.15, 0.0, 1.0), score)
    score = np.where(tac > 3.0, np.maximum(score, 0.80), score)
    if soft_delta_map is not None:
        d = np.clip(soft_delta_map.astype(np.float32) / 30.0, 0.0, 1.0)
        score = np.maximum(score, d)
        risk = risk | (soft_delta_map > 2.0)
    r = (np.clip(score * 2.0, 0.0, 1.0) * 255.0).astype(np.uint8)
    g = (np.clip((score - 0.35) * 1.55, 0.0, 1.0) * 255.0).astype(np.uint8)
    b = (np.clip((score - 0.75) * 4.0, 0.0, 1.0) * 255.0).astype(np.uint8)
    heat = np.stack([r, g, b], axis=-1)
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    Image.fromarray(heat, "RGB").save(out_path, format="PNG")
    total = int(risk.size)
    warn = int(risk.sum())
    return {
        "path": os.path.abspath(out_path), "out": os.path.abspath(out_path),
        "width": int(sat.shape[1]), "height": int(sat.shape[0]),
        "bytes": os.path.getsize(out_path),
        "warning_pixels": warn, "warning_pct": round(100.0 * warn / total, 4) if total else 0.0,
        "high_saturation_pixels": int((sat > 0.85).sum()),
        "tac_overflow_pixels": int((tac > 3.0).sum()),
        "soft_proof_delta_pixels": int((soft_delta_map > 2.0).sum()) if soft_delta_map is not None else 0,
    }


def compute_soft_proof(rgb, external_prof=None, external_info=None):
    """V2.2.9 软打样：外部 ICC 优先 → 系统内置 CMYK ICC → 内置 CMYK 近似。"""
    warnings = []
    source_info = _lcms_profile_info(_builtin_srgb())
    source_info["source"] = "builtin"
    engine = "littlecms"
    proof_rgb = None
    proof_info = {}
    if external_prof is not None:
        proof_info = dict(external_info or _lcms_profile_info(external_prof))
        proof_info.setdefault("source", "external")
        try:
            proof_rgb = _soft_proof_with_profile(
                rgb, external_prof, proof_info.get("color_space", ""), source_prof=_builtin_srgb())
            engine = "littlecms"
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"外部 ICC 软打样失败，回退内置 CMYK 近似：{type(exc).__name__}: {exc}")
    if proof_rgb is None:
        cmyk_prof, cmyk_info, cmyk_path = _find_builtin_cmyk_profile()
        if cmyk_prof is not None:
            proof_info = dict(cmyk_info)
            proof_info["source"] = "builtin-system-cmyk-profile"
            proof_info["path"] = cmyk_path
            try:
                proof_rgb = _soft_proof_with_profile(
                    rgb, cmyk_prof, proof_info.get("color_space", "CMYK"), source_prof=_builtin_srgb())
                engine = "littlecms"
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"系统内置 CMYK ICC 软打样失败，回退近似：{type(exc).__name__}: {exc}")
    if proof_rgb is None:
        proof_rgb = _approx_cmyk_roundtrip(rgb)
        proof_info = {
            "name": "Built-in CMYK approximation",
            "description": "内置 CMYK 近似（TAC 180% 限墨往返）",
            "color_space": "CMYK", "connection_space": "-", "source": "builtin-cmyk-approx",
        }
        engine = "littlecms+builtin-cmyk-approx" if external_prof is None else "littlecms-fallback+builtin-cmyk-approx"
    stats, delta_map = _soft_proof_stats(
        rgb, proof_rgb, engine=engine, source_info=source_info, proof_info=proof_info)
    stats["warnings"] = warnings + list(stats.get("warnings", []))
    return stats, delta_map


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
    # V2.2.9：嵌入 ICC 若为合法 LittleCMS profile，补充真实头部信息（不破坏 V2.2.8 字段）
    if icc_present:
        try:
            _emb_prof, _emb_info = _icc_bytes_profile(icc_bytes)
            icc["littlecms"] = _emb_info
            icc["profile_name"] = _emb_info.get("name", "")
            icc["xcolor_space"] = _emb_info.get("color_space", "")
            icc["connection_space"] = _emb_info.get("connection_space", "")
            if not icc["description"] and _emb_info.get("description"):
                icc["description"] = _emb_info["description"]
        except Exception:  # noqa: BLE001 - 非标准/测试用 ICC 字节继续走关键字识别
            pass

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
    p.add_argument("--icc-profile", dest="icc_profile", default="", metavar="PATH",
                   help="外部 ICC Profile 路径（ImageCms 读取名称/色彩空间；--soft-proof 时作为打样目标）")
    p.add_argument("--soft-proof", dest="soft_proof", action="store_true",
                   help="基于 LittleCMS 做软打样色偏统计（外部 ICC 或内置 sRGB/CMYK 近似）")
    p.add_argument("--gamut-mask", dest="gamut_mask", default="", metavar="OUT.png",
                   help="导出超色域/高饱和警告热力图 PNG")
    a = p.parse_args(rest)

    if not os.path.isfile(a.image):
        contract.emit_json({"ok": False, "cmd": "check_gamut", "error": "INPUT_NOT_FOUND",
                            "path": a.image, "hint": "检查图片路径是否存在"})
        return 1
    external_prof = None
    external_info = None
    if a.icc_profile:
        try:
            external_prof, external_info = load_external_icc(a.icc_profile)
        except FileNotFoundError:
            contract.emit_json({"ok": False, "cmd": "check_gamut", "error": "ICC_PROFILE_NOT_FOUND",
                                "path": a.icc_profile, "hint": "检查 --icc-profile 路径是否存在"})
            return 1
        except Exception as exc:  # noqa: BLE001
            contract.emit_json({"ok": False, "cmd": "check_gamut", "error": "BAD_ICC_PROFILE",
                                "path": a.icc_profile, "detail": f"{type(exc).__name__}: {exc}",
                                "hint": "--icc-profile 需为有效 ICC/ICM Profile"})
            return 1
    try:
        result = analyze(a.image)
    except Exception as exc:  # noqa: BLE001
        contract.emit_json({"ok": False, "cmd": "check_gamut", "error": "BAD_IMAGE",
                            "path": a.image, "detail": f"{type(exc).__name__}: {exc}"})
        return 1

    if external_info is not None:
        prof_out = dict(external_info)
        prof_out.setdefault("valid", True)
        # 兼容常见别名
        prof_out["profile_name"] = prof_out.get("name", "")
        prof_out["profile_description"] = prof_out.get("description", "")
        result["icc_profile"] = prof_out
        result["warnings"].append(
            f"已加载外部 ICC：{prof_out.get('name') or prof_out.get('description') or '未知'}（{prof_out.get('color_space') or '?'}）。")

    if a.print_check:
        pc = _print_check(result["_rgb"])
        result["print_check"] = pc
        if pc["risk_ratio_pct"] > 0:
            result["warnings"].append(
                f"高饱和/超出 CMYK 风险像素占比 {pc['risk_ratio_pct']}%（饱和度>0.85 或 TAC>300%，非阻断告警）。")

    soft_delta_map = None
    if a.soft_proof:
        try:
            sp, soft_delta_map = compute_soft_proof(result["_rgb"], external_prof, external_info)
        except Exception as exc:  # noqa: BLE001
            contract.emit_json({"ok": False, "cmd": "check_gamut", "error": "SOFT_PROOF_FAILED",
                                "detail": f"{type(exc).__name__}: {exc}"})
            return 1
        result["soft_proof"] = sp
        result["warnings"].extend(sp.get("warnings") or [])
        result["_soft_delta_map"] = soft_delta_map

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

    if a.gamut_mask:
        try:
            gm = _write_gamut_mask(result["_rgb"], a.gamut_mask,
                                   result.get("_soft_delta_map"))
        except Exception as exc:  # noqa: BLE001
            contract.emit_json({"ok": False, "cmd": "check_gamut", "error": "MASK_FAILED",
                                "path": a.gamut_mask, "detail": f"{type(exc).__name__}: {exc}"})
            return 1
        result["gamut_mask"] = gm
        if gm["warning_pct"] > 0:
            result["warnings"].append(
                f"超色域/高饱和警告像素占比 {gm['warning_pct']}%，热力图已导出 {gm['path']}。")

    result.pop("_rgb", None)
    result.pop("_gray", None)
    result.pop("_alpha", None)
    result.pop("_soft_delta_map", None)
    contract.emit_json(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
