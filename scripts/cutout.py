"""artboard 智能抠图引擎(v2):三级引擎(rembg / grabcut / flat) + 专业海报融合后处理。

引擎策略(--engine auto|rembg|grabcut|flat):
  auto(默认):
    1) rembg 已安装 → ONNX 分割(默认 isnet-general-use;卡通 isnet-anime;高质量 birefnet-general-lite)
    2) rembg 缺席时自动检测边缘色散:
       - 纯色/AI 生图平底 → flat(OpenCV/NumPy 边界连通 + 软过渡,毫秒级,离线零模型)
       - 实拍复杂背景     → grabcut(OpenCV 前景迭代分割,兜底可用并标记 degraded=true)
  ★ 许可证红线:禁用 bria-rmbg(RMBG-2.0 商用需向 BRIA 付费),脚本层硬拒绝。

专业海报融合后处理:
  --defringe / --no-defringe  边缘去色溢/去白边(默认开!暗底海报彻底告别白边锯齿)
  --feather 1.0               边缘柔化羽化半径
  --rim-light #HEX            环境光边缘染色(让抠出主体融入海报背景色温,消除贴纸感)
  --rim-strength 0.32         环境光染色强度(0-1)
  --contact-shadow            底部接触阴影(让商品/器物"踩在地面上",不飘在空中)
  --shadow                    方向软投影(--shadow-blur / --shadow-offset)
  --sticker                   贴纸描边(--sticker-width / --sticker-color)
  --trim                      裁掉多余透明边

用法:
  python cutout.py <图片...> [--out <目录>] [--engine auto|rembg|grabcut|flat]
      [--model auto|isnet-anime|birefnet-general-lite] [--quality normal|high]
      [--feather 1.0] [--rim-light #1a120b] [--contact-shadow] [--shadow] [--sticker] [--trim]
  python cutout.py --prefetch isnet-general-use isnet-anime
"""

from __future__ import annotations

import argparse
import io
import json
import os
import pathlib
import subprocess
import sys

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ALLOWED_MODELS = {
    "isnet-general-use", "isnet-anime", "u2net", "u2netp",
    "birefnet-general-lite", "birefnet-general", "birefnet-dis",
}
FORBIDDEN_MODELS = {"bria-rmbg"}  # RMBG-2.0:商用需 BRIA 付费协议,绝不使用
DEFAULT_MODEL = "isnet-general-use"


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def _parse_hex(color: str) -> tuple[int, int, int]:
    c = color.strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        raise ValueError(f"非法颜色值: {color}")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def get_session(model: str, dml: bool):
    from rembg import new_session
    if dml:
        try:
            session = new_session(model, providers=["DmlExecutionProvider"])
            return session, "dml"
        except Exception:  # noqa: BLE001 — 无 directml 时回退 CPU
            pass
    return new_session(model), "cpu"


def _border_stats(rgb_arr):
    """采样四边像素,返回 (中位背景色 RGB, 90分位色散)。"""
    import numpy as np
    h, w = rgb_arr.shape[:2]
    sx = max(1, w // 200)
    sy = max(1, h // 200)
    ring = np.concatenate([
        rgb_arr[0, ::sx, :],
        rgb_arr[-1, ::sx, :],
        rgb_arr[::sy, 0, :],
        rgb_arr[::sy, -1, :],
    ], axis=0).astype(np.int16)
    bg = np.median(ring, axis=0).astype(np.int16)
    dists = np.abs(ring - bg).max(axis=1)
    spread = float(np.percentile(dists, 90))
    return bg, spread


def cutout_flat(img, tol: int = 0):
    """高速平底抠图(AI 生图纯色底 / 白底商品图):边界连通 + 软过渡 alpha。"""
    import numpy as np
    from PIL import Image

    rgba = img.convert("RGBA")
    arr = np.asarray(rgba, dtype=np.uint8)
    # 已有透明通道 → 直接沿用
    if int(arr[:, :, 3].min()) < 245:
        return rgba, "existing-alpha"

    rgb = arr[:, :, :3]
    bg, spread = _border_stats(rgb)
    use_tol = tol if tol > 0 else max(22, int(spread) + 14)

    dist = np.abs(rgb.astype(np.int16) - bg.reshape(1, 1, 3)).max(axis=2)
    cand = (dist <= use_tol).astype(np.uint8)

    try:
        import cv2
        # 从四条边界种子做 connectedComponents,只移除与边界连通的背景(不误伤主体内部同色区)
        n_labels, labels = cv2.connectedComponents(cand, connectivity=4)
        border_labels = np.unique(np.concatenate([
            labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]
        ]))
        border_labels = border_labels[border_labels != 0]
        bg_mask = np.isin(labels, border_labels)
    except ImportError:
        from collections import deque
        h, w = cand.shape
        bg_mask = np.zeros((h, w), dtype=bool)
        q = deque()
        for x in range(w):
            for y in (0, h - 1):
                if cand[y, x] and not bg_mask[y, x]:
                    bg_mask[y, x] = True
                    q.append((x, y))
        for y in range(h):
            for x in (0, w - 1):
                if cand[y, x] and not bg_mask[y, x]:
                    bg_mask[y, x] = True
                    q.append((x, y))
        while q:
            cx, cy = q.popleft()
            for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                if 0 <= nx < w and 0 <= ny < h and cand[ny, nx] and not bg_mask[ny, nx]:
                    bg_mask[ny, nx] = True
                    q.append((nx, ny))

    # 软过渡 alpha:背景完全透明,边界邻近区域按色差线性平滑过渡
    alpha = np.where(bg_mask, 0, 255).astype(np.uint8)
    soft_zone = (~bg_mask) & (dist < use_tol + 24)
    if soft_zone.any():
        # 只对紧邻背景边缘 2px 的像素做软过渡
        try:
            import cv2
            near_bg = cv2.dilate(bg_mask.astype(np.uint8), np.ones((5, 5), np.uint8), iterations=1) > 0
            edge_soft = soft_zone & near_bg
            ramp = np.clip((dist[edge_soft] - use_tol * 0.6) / max(1.0, use_tol * 0.4 + 24.0), 0.0, 1.0)
            alpha[edge_soft] = (ramp * 255).astype(np.uint8)
        except ImportError:
            pass

    out = arr.copy()
    out[:, :, 3] = alpha
    return Image.fromarray(out, "RGBA"), "flat"


def cutout_grabcut(img, iters: int = 5):
    """OpenCV GrabCut 前景分割兜底(无 rembg 时处理实拍照片)。"""
    import cv2
    import numpy as np
    from PIL import Image

    rgb = np.asarray(img.convert("RGB"), dtype=np.uint8)
    h, w = rgb.shape[:2]
    # 大图先在 ≤900px 尺度算 mask 再双线性上采样,提速 6–10× 且边缘更平滑
    scale = 1.0
    if max(h, w) > 900:
        scale = 900.0 / max(h, w)
        work = cv2.resize(rgb, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    else:
        work = rgb
    wh, ww = work.shape[:2]
    mask = np.zeros((wh, ww), np.uint8)
    pad_x = max(4, int(ww * 0.06))
    pad_y = max(4, int(wh * 0.06))
    rect = (pad_x, pad_y, max(4, ww - pad_x * 2), max(4, wh - pad_y * 2))
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    cv2.grabCut(cv2.cvtColor(work, cv2.COLOR_RGB2BGR), mask, rect, bgd, fgd, iters, cv2.GC_INIT_WITH_RECT)
    fg = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    # 形态学开闭去孤立噪点
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, k)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, k)
    if scale < 1.0:
        fg = cv2.resize(fg, (w, h), interpolation=cv2.INTER_LINEAR)
    out = np.dstack([rgb, fg])
    return Image.fromarray(out, "RGBA"), "grabcut"


def _defringe_rgba(img, radius: int = 3):
    """边缘去色溢(Color Decontamination):用主体内部颜色向外填充半透明边缘 RGB,
    彻底消除白底/彩底抠图贴到深色海报上的白边与锯齿。"""
    try:
        import cv2
        import numpy as np
        from PIL import Image
    except ImportError:
        return img

    arr = np.asarray(img.convert("RGBA"), dtype=np.uint8).copy()
    alpha = arr[:, :, 3]
    core = alpha >= 235
    fringe = (alpha > 0) & (alpha < 235)
    if not core.any() or not fringe.any():
        return img

    # 对 RGB 仅在非核心区域用核心色做最近邻外推(cv2.inpaint 或多次膨胀均值)
    inv_core = (~core).astype(np.uint8) * 255
    rgb_bgr = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_RGB2BGR)
    # 用 cv2.inpaint 在边缘环带快速填充内部真实颜色
    ring = cv2.dilate(fringe.astype(np.uint8), np.ones((radius * 2 + 1, radius * 2 + 1), np.uint8)) > 0
    inpaint_mask = (inv_core > 0) & ring
    if inpaint_mask.any():
        cleaned = cv2.inpaint(rgb_bgr, inpaint_mask.astype(np.uint8) * 255, radius, cv2.INPAINT_TELEA)
        cleaned_rgb = cv2.cvtColor(cleaned, cv2.COLOR_BGR2RGB)
        arr[fringe, :3] = cleaned_rgb[fringe]
    return Image.fromarray(arr, "RGBA")


def _apply_rim_light(img, hex_color: str, strength: float = 0.32):
    """环境光边缘染色:在主体外缘 2–5px 内混入海报背景/主光源色,消除生硬贴纸感。"""
    try:
        import cv2
        import numpy as np
        from PIL import Image
    except ImportError:
        return img

    rgb_tint = np.array(_parse_hex(hex_color), dtype=np.float32).reshape(1, 1, 3)
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    alpha = arr[:, :, 3]
    fg = (alpha > 16).astype(np.uint8)
    if not fg.any():
        return img
    # 距离变换求每个前景像素到边缘的距离(px)
    dist = cv2.distanceTransform(fg, cv2.DIST_L2, 3)
    rim_w = max(3.0, min(14.0, min(arr.shape[:2]) * 0.015))
    weight = np.clip(1.0 - dist / rim_w, 0.0, 1.0) * float(np.clip(strength, 0.0, 0.85)) * (alpha / 255.0)
    w3 = weight[:, :, None]
    arr[:, :, :3] = arr[:, :, :3] * (1.0 - w3) + rgb_tint * w3
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def postprocess(img, feather: float, defringe: bool, sticker: bool,
                sticker_width: int, sticker_color: str,
                shadow: bool, shadow_blur: int, shadow_offset: tuple[int, int],
                shadow_opacity: int, contact_shadow: bool,
                rim_light: str, rim_strength: float, trim: bool):
    """专业海报融合后处理链:去色溢 → 羽化 → 环境光 → 贴纸描边 → 接触阴影/方向投影 → 裁边。"""
    from PIL import Image, ImageDraw, ImageFilter

    img = img.convert("RGBA")

    # 1) 去色溢(在羽化前保留内部纯色)
    if defringe:
        img = _defringe_rgba(img, radius=3)

    # 2) 轻微收边与羽化
    alpha = img.getchannel("A")
    if feather > 0:
        alpha = alpha.filter(ImageFilter.MinFilter(3))
        alpha = alpha.filter(ImageFilter.GaussianBlur(feather))
        img = img.copy()
        img.putalpha(alpha)

    # 3) 环境光边缘染色(与海报背景色融合)
    if rim_light:
        img = _apply_rim_light(img, rim_light, rim_strength)
        alpha = img.getchannel("A")

    # 4) 贴纸描边(支持自定义宽度与颜色)
    if sticker:
        k = max(3, int(sticker_width) * 2 + 1)
        if k % 2 == 0:
            k += 1
        thick = alpha.filter(ImageFilter.MaxFilter(k))
        if feather > 0:
            thick = thick.filter(ImageFilter.GaussianBlur(max(0.5, feather * 0.6)))
        pad = sticker_width + 6
        sc = _parse_hex(sticker_color)
        canvas = Image.new("RGBA", (img.width + pad * 2, img.height + pad * 2), (0, 0, 0, 0))
        fill_layer = Image.new("RGBA", img.size, (*sc, 255))
        canvas.paste(fill_layer, (pad, pad), thick)
        canvas.paste(img, (pad, pad), img)
        img = canvas
        alpha = img.getchannel("A")

    # 5) 底部接触阴影 + 方向软投影(双层光影更真实)
    layers = []
    if contact_shadow:
        bbox = alpha.getbbox()
        if bbox:
            bx0, by0, bx1, by1 = bbox
            bw = max(8, bx1 - bx0)
            bh = max(8, by1 - by0)
            cs_h = max(10, int(bh * 0.08))
            cs_w = int(bw * 0.78)
            cs = Image.new("RGBA", (img.width, img.height + cs_h), (0, 0, 0, 0))
            d = ImageDraw.Draw(cs)
            cx = (bx0 + bx1) // 2
            cy = by1 - max(2, cs_h // 6)
            d.ellipse((cx - cs_w // 2, cy - cs_h // 2, cx + cs_w // 2, cy + cs_h // 2),
                      fill=(0, 0, 0, 125))
            cs = cs.filter(ImageFilter.GaussianBlur(max(4, cs_h // 2)))
            layers.append((0, 0, cs))

    if shadow:
        sil = Image.new("RGBA", img.size, (0, 0, 0, 0))
        black = Image.new("RGBA", img.size, (0, 0, 0, max(10, min(255, shadow_opacity))))
        sil.paste(black, mask=alpha)
        sil = sil.filter(ImageFilter.GaussianBlur(max(1, shadow_blur)))
        layers.append((shadow_offset[0], shadow_offset[1], sil))

    if layers:
        pad = max(shadow_blur * 3, 24)
        extra_h = max(lay.height for _, _, lay in layers) - img.height
        canvas = Image.new("RGBA", (img.width + pad * 2, img.height + pad * 2 + max(0, extra_h)), (0, 0, 0, 0))
        for dx, dy, lay in layers:
            canvas.paste(lay, (pad + dx, pad + dy), lay)
        canvas.paste(img, (pad, pad), img)
        img = canvas

    # 6) 透明边裁切
    if trim:
        bbox = img.getchannel("A").getbbox()
        if bbox:
            img = img.crop(bbox)
    return img


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="artboard 智能抠图与海报融合后处理(rembg / grabcut / flat)")
    p.add_argument("inputs", nargs="*", help="待抠图路径(可多张)")
    p.add_argument("--prefetch", nargs="*", choices=sorted(ALLOWED_MODELS), default=None,
                   help="只下载模型到本地缓存,不处理图片")
    p.add_argument("--out", default="", help="输出目录(默认与输入同目录)")
    p.add_argument("--engine", default="auto", choices=["auto", "rembg", "grabcut", "flat"],
                   help="抠图引擎:auto 优先 rembg,缺席自动按底色选 flat/grabcut")
    p.add_argument("--model", default="auto",
                   help="rembg 模型:auto=isnet-general-use;卡通/吉祥物传 isnet-anime")
    p.add_argument("--quality", default="normal", choices=["normal", "high"],
                   help="high → birefnet-general-lite(慢,建议配 --dml)")
    p.add_argument("--tol", type=int, default=0, help="flat 引擎色差容差(0=自动估算)")
    p.add_argument("--feather", type=float, default=1.0, help="边缘羽化半径(px)")
    p.add_argument("--no-defringe", dest="defringe", action="store_false", default=True,
                   help="关闭边缘去色溢(默认开启)")
    p.add_argument("--rim-light", default="", dest="rim_light",
                   help="环境光边缘染色 hex(如 '#1a1410'),消除主体贴纸感")
    p.add_argument("--rim-strength", type=float, default=0.32, dest="rim_strength",
                   help="环境光染色强度 0-0.85(默认 0.32)")
    p.add_argument("--sticker", action="store_true", help="贴纸描边")
    p.add_argument("--sticker-width", type=int, default=8, dest="sticker_width", help="贴纸描边宽度(px)")
    p.add_argument("--sticker-color", default="#FFFFFF", dest="sticker_color", help="贴纸描边颜色(默认白)")
    p.add_argument("--shadow", action="store_true", help="方向软投影")
    p.add_argument("--shadow-blur", type=int, default=12, dest="shadow_blur")
    p.add_argument("--shadow-offset", default="0,10", dest="shadow_offset", help="投影偏移 dx,dy")
    p.add_argument("--shadow-opacity", type=int, default=150, dest="shadow_opacity", help="投影透明度 0-255")
    p.add_argument("--contact-shadow", action="store_true", dest="contact_shadow",
                   help="底部接触阴影(商品/器物落地感)")
    p.add_argument("--trim", action="store_true", help="裁掉透明边")
    p.add_argument("--dml", action="store_true",
                   help="尝试 DirectML 加速(需 onnxruntime-directml;仅 birefnet 值得)")
    args = p.parse_args()

    # 许可证红线(脚本层硬拒绝)
    if args.model in FORBIDDEN_MODELS:
        emit({"ok": False, "error": "MODEL_FORBIDDEN",
              "hint": f"{args.model} = RMBG-2.0,商用需向 BRIA 付费。"
                      f"改用 {DEFAULT_MODEL}(默认)/ isnet-anime(卡通)/ birefnet-general-lite(high)"})
        return 2

    if args.prefetch is not None:
        for m in args.prefetch:
            try:
                get_session(m, False)
                emit({"ok": True, "prefetched": m, "engine": "pooch"})
                continue
            except Exception as exc:  # noqa: BLE001
                pooch_err = f"{type(exc).__name__}: {exc}"
            home = pathlib.Path.home() / ".rembg" / "models" / m
            home.mkdir(parents=True, exist_ok=True)
            url = f"https://github.com/danielgatis/rembg/releases/download/v0.0.0/{m}.onnx"
            dst = home / f"{m}.onnx"
            try:
                r = subprocess.run(["curl", "-L", "-o", str(dst), url],
                                   capture_output=True, text=True, timeout=1800)
                rc, curl_err = r.returncode, (r.stderr or "")
            except Exception as exc:  # noqa: BLE001
                rc, curl_err = 1, f"{type(exc).__name__}: {exc}"
            if rc != 0 or not dst.exists() or dst.stat().st_size < 1024:
                emit({"ok": False, "error": "PREFETCH_FAILED",
                      "detail": f"pooch: {pooch_err[:160]} | curl: {curl_err[-160:]}",
                      "hint": f"手动下载 {url} 放到 {dst}"})
                return 1
            try:
                get_session(m, False)
                emit({"ok": True, "prefetched": m, "engine": "curl"})
            except Exception as exc:  # noqa: BLE001
                emit({"ok": False, "error": "PREFETCH_VERIFY_FAILED",
                      "detail": f"{type(exc).__name__}: {exc}", "hint": str(dst)})
                return 1
        return 0

    if not args.inputs:
        emit({"ok": False, "error": "NO_INPUT", "hint": "传图片路径,或用 --prefetch 预取模型"})
        return 1

    try:
        from PIL import Image
    except ImportError as exc:
        emit({"ok": False, "error": "NO_PILLOW", "detail": str(exc), "hint": "pip install Pillow"})
        return 3

    try:
        sx, sy = (int(v.strip()) for v in args.shadow_offset.split(","))
    except ValueError:
        emit({"ok": False, "error": "BAD_SHADOW_OFFSET", "hint": "--shadow-offset 格式为 dx,dy 如 4,12"})
        return 2

    model = DEFAULT_MODEL if args.model == "auto" else args.model
    if args.quality == "high" and args.model == "auto":
        model = "birefnet-general-lite"
    if model not in ALLOWED_MODELS:
        emit({"ok": False, "error": "UNKNOWN_MODEL",
              "hint": f"允许的模型:{', '.join(sorted(ALLOWED_MODELS))}"})
        return 2

    # 决定引擎(优先 rembg;缺失时 auto 自动降级 flat/grabcut)
    rembg_remove = None
    session = None
    used_engine = args.engine
    degraded = False
    warnings: list[str] = []

    if args.engine in ("auto", "rembg"):
        try:
            from rembg import remove as _rm
            session, dev = get_session(model, args.dml)
            rembg_remove = _rm
            used_engine = f"rembg:{dev}"
        except ImportError as exc:
            if args.engine == "rembg":
                emit({"ok": False, "error": "NO_REMBG", "detail": str(exc),
                      "hint": 'pip install "rembg[cpu]" Pillow 或改用 --engine flat/grabcut'})
                return 3
            degraded = True
            warnings.append("rembg 未安装,已自动降级到本地几何/平底抠图引擎(安装 rembg[cpu] 可获更佳人像/毛发精度)")

    results = []
    out_dir = args.out
    for src in args.inputs:
        try:
            if rembg_remove is not None:
                data = open(src, "rb").read()
                raw = rembg_remove(data, session=session)
                img = Image.open(io.BytesIO(raw)).convert("RGBA")
                item_engine = used_engine
            else:
                raw_img = Image.open(src).convert("RGBA")
                if args.engine == "flat":
                    img, item_engine = cutout_flat(raw_img, tol=args.tol)
                elif args.engine == "grabcut":
                    img, item_engine = cutout_grabcut(raw_img)
                else:
                    # auto 降级判定:边缘色散 <= 32 视为纯色/AI 平底 → flat;否则 → grabcut
                    import numpy as np
                    _, spread = _border_stats(np.asarray(raw_img.convert("RGB"), dtype=np.uint8))
                    if spread <= 32.0:
                        img, item_engine = cutout_flat(raw_img, tol=args.tol)
                    else:
                        img, item_engine = cutout_grabcut(raw_img)

            img = postprocess(
                img,
                feather=args.feather,
                defringe=args.defringe,
                sticker=args.sticker,
                sticker_width=args.sticker_width,
                sticker_color=args.sticker_color,
                shadow=args.shadow,
                shadow_blur=args.shadow_blur,
                shadow_offset=(sx, sy),
                shadow_opacity=args.shadow_opacity,
                contact_shadow=args.contact_shadow,
                rim_light=args.rim_light,
                rim_strength=args.rim_strength,
                trim=args.trim,
            )
            base = os.path.splitext(os.path.basename(src))[0]
            dst_dir = out_dir or os.path.dirname(os.path.abspath(src))
            os.makedirs(dst_dir, exist_ok=True)
            dst = os.path.join(dst_dir, f"{base}-cutout.png")
            img.save(dst)
            results.append({"input": src, "output": dst, "size": list(img.size), "engine": item_engine})
        except Exception as exc:  # noqa: BLE001
            results.append({"input": src, "error": f"{type(exc).__name__}: {exc}"})

    ok = all("output" in r for r in results)
    emit({"ok": ok, "model": model if rembg_remove else None, "engine": used_engine,
          "degraded": degraded, "warnings": warnings, "results": results})
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
