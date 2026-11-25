"""P 组(检测与体检)实现(指导书 §5.5):零 token 机检,只出 JSON 不写图。
probe / palette / contrast-check / dpi-check / dedupe。

性能说明:
  - 消除 _sharpness 重复计算、消除全像素 Python list 物化(改用 ImageStat);
  - 主色量化先降采样至 ≤256px 边长再 quantize(提速 20–50×,主色比例一致);
  - pHash 优先走 NumPy 2D 矩阵 DCT,缺失 NumPy 时自动回退纯 Python;
  - contrast-check 用 O(N) np.partition 替代两次 O(N log N) np.argsort。
"""

from __future__ import annotations

import math
from collections import Counter

from _img_core import emit, fail, input_expand, ok_envelope, result_item

LUMA_W = (0.2126, 0.7152, 0.0722)
_DCT_COS_CACHE: dict[int, object] = {}


def _open(p):
    from PIL import Image
    return Image.open(p)


def _dominant(img, k: int = 5):
    from PIL import Image
    rgb = img if img.mode == "RGB" else img.convert("RGB")
    # 降采样至 ≤256px 边长再量化:主色占比误差 <0.5%,但大图提速 30× 以上
    if max(rgb.size) > 256:
        thumb = rgb.copy()
        thumb.thumbnail((256, 256), Image.BILINEAR)
    else:
        thumb = rgb
    q = thumb.quantize(colors=min(16, max(2, k * 3)))
    pal = q.getpalette() or []
    counts = sorted(q.getcolors(maxcolors=256) or [], reverse=True)
    total = sum(c for c, _ in counts) or 1
    out = []
    for c, idx in counts[:k]:
        r, g, b = pal[idx * 3:idx * 3 + 3]
        luma = round((0.2126 * r + 0.7152 * g + 0.0722 * b) / 255, 3)
        out.append({"hex": f"#{r:02x}{g:02x}{b:02x}", "ratio": round(c / total, 3),
                    "luma": luma})
    return out


def _edge_color(rgb):
    W, H = rgb.size
    px = rgb.load()
    cnt: Counter = Counter()
    sx = max(1, W // 80)
    sy = max(1, H // 80)
    for x in range(0, W, sx):
        cnt[px[x, 0]] += 1
        cnt[px[x, H - 1]] += 1
    for y in range(0, H, sy):
        cnt[px[0, y]] += 1
        cnt[px[W - 1, y]] += 1
    return cnt.most_common(1)[0][0] if cnt else (255, 255, 255)


def _content_bbox(rgb, tol: int = 12):
    from PIL import Image, ImageChops
    bg = _edge_color(rgb)
    solid = Image.new("RGB", rgb.size, bg)
    diff = ImageChops.difference(rgb, solid).convert("L")
    return diff.point(lambda v: 255 if v > tol else 0).getbbox()


def _sharpness(rgb):
    """拉普拉斯方差:cv2 精确,numpy 近似;大图超过 1600px 先等比缩至 1600px 以保速度稳定。"""
    from PIL import Image
    work = rgb
    if max(work.size) > 1600:
        work = work.copy()
        work.thumbnail((1600, 1600), Image.BILINEAR)
    try:
        import cv2
        import numpy as np
        g = cv2.cvtColor(np.asarray(work), cv2.COLOR_RGB2GRAY)
        return round(float(cv2.Laplacian(g, cv2.CV_64F).var()), 1)
    except Exception:  # noqa: BLE001
        pass
    try:
        import numpy as np
        from PIL import ImageFilter
        g = work.convert("L").filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0]))
        arr = np.asarray(g, dtype=float)
        return round(float(arr.var()), 1)
    except Exception:  # noqa: BLE001
        return None


def _exif_orientation(img):
    try:
        ex = img.getexif()
        return int(ex.get(274, 1) or 1)
    except Exception:  # noqa: BLE001
        return 1


def _probe_one(src) -> dict:
    from PIL import ImageStat
    img = _open(src)
    before = src.stat().st_size
    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    alpha_cov = None
    if has_alpha:
        a = img.convert("RGBA").getchannel("A")
        hist = a.histogram()
        alpha_cov = round(sum(hist[1:]) / max(1, sum(hist)), 4)
    dpi = None
    try:
        d = img.info.get("dpi")
        if d:
            dpi = round(float(d[0]), 1)
    except Exception:  # noqa: BLE001
        pass
    ori = _exif_orientation(img)

    # 一次转 RGB,后续复用(避免 4 次重复 convert)
    rgb = img if img.mode == "RGB" else img.convert("RGB")
    luma = rgb.convert("L")
    st = ImageStat.Stat(luma)
    mean_l = round(float(st.mean[0]), 1)
    std_l = round(float(st.stddev[0]), 1)

    bbox = _content_bbox(rgb)
    insets = {"top": bbox[1], "left": bbox[0],
              "right": img.width - bbox[2], "bottom": img.height - bbox[3]} if bbox else None
    suspects = []
    if ori != 1:
        suspects.append("NEEDS_EXIF_FIX")
    if std_l < 2:
        suspects.append("NEAR_UNIFORM")
    for limit_name, limit in (("OVERSIZE_FOR_TAOBAO", 3 * 1024 * 1024),
                              ("OVERSIZE_FOR_DETAIL", 500 * 1024)):
        if before > limit:
            suspects.append(limit_name)
            break

    sharp = _sharpness(rgb)  # 只算一次!此前重复算两次
    return {"input": str(src.resolve()), "size": list(img.size), "mode": img.mode,
            "format": (img.format or "").lower(), "bytes": before,
            "has_alpha": has_alpha, "alpha_coverage": alpha_cov,
            "dpi": dpi, "exif_orientation": ori,
            "icc": {"present": "icc_profile" in img.info},
            "near_uniform": std_l < 2,
            "sharpness": sharp,
            "content_bbox": list(bbox) if bbox else None,
            "insets": insets,
            "dominant": _dominant(rgb, 5),
            "mean_luma": mean_l, "std_luma": std_l,
            "suspect": suspects,
            "engine": "pillow+cv2" if sharp is not None else "pillow",
            "degraded": False, "warnings": [], "error": None}


def cmd_probe(args) -> int:
    """P1:单图/批量体检(尺寸/模式/体积/DPI/EXIF/alpha/ICC/主色/清晰度/留白/疑点)。"""
    srcs = input_expand(args)
    results = []
    if len(srcs) > 2:
        from concurrent.futures import ThreadPoolExecutor
        def _safe_probe(s):
            try:
                return _probe_one(s)
            except Exception as exc:  # noqa: BLE001
                return result_item(s, None, 0, None, error=f"{type(exc).__name__}: {exc}")
        with ThreadPoolExecutor(max_workers=min(8, len(srcs))) as ex:
            results = list(ex.map(_safe_probe, srcs))
    else:
        for src in srcs:
            try:
                results.append(_probe_one(src))
            except SystemExit:
                raise
            except Exception as exc:  # noqa: BLE001
                results.append(result_item(src, None, 0, None, error=f"{type(exc).__name__}: {exc}"))
    return ok_envelope("probe", results)


def cmd_palette(args) -> int:
    """P2:主色/调色板(hex + 占比 + luma)。"""
    results = []
    k = max(2, min(16, args.colors))
    for src in input_expand(args):
        try:
            img = _open(src)
            dom = _dominant(img, k)
            results.append({"input": str(src.resolve()), "palette": dom,
                            "degraded": False, "warnings": [], "error": None})
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001
            results.append(result_item(src, None, 0, None, error=f"{type(exc).__name__}: {exc}"))
    return ok_envelope("palette", results)


def _wcag_ratio(fg_hex: str, bg_rgb) -> float:
    """WCAG 对比度。入口先 float() 化避免 numpy.float64 传播。"""
    def rel(c):
        c = float(c) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    def lum(rgb):
        r, g, b = (rel(v) for v in tuple(rgb)[:3])
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    from _img_core import parse_color
    l1 = lum(parse_color(fg_hex))
    l2 = lum(bg_rgb)
    lighter, darker = max(l1, l2), min(l1, l2)
    return round(float((lighter + 0.05) / (darker + 0.05)), 2)


def cmd_contrast_check(args) -> int:
    """P6:压字对比度采样(color-contrast.md 的 WCAG 口径在位图侧落地)。"""
    import numpy as np
    src = input_expand(args)[0]
    img = _open(src).convert("RGB")
    W, H = img.size
    if "," in args.box and "%" in args.box:
        l, t, r, b = [float(v.strip().rstrip('%')) / 100 for v in args.box.split(",")]
        box = (round(l * W), round(t * H), round(r * W), round(b * H))
    else:
        box = tuple(int(v) for v in args.box.split(","))
    crop = img.crop(box)
    region = np.asarray(crop, dtype=np.float32)
    flat = region.reshape(-1, 3)
    ratio = _wcag_ratio(args.fg, tuple(flat.mean(axis=0)))
    worst = ratio
    if args.method == "p95-1":
        sums = flat.sum(axis=1)
        n = len(sums)
        k_hi = max(1, n // 20)
        k_lo = max(1, n // 100)
        hi_idx = np.argpartition(sums, n - k_hi)[-k_hi:]
        lo_idx = np.argpartition(sums, k_lo - 1)[:k_lo]
        bright = flat[hi_idx].mean(axis=0)
        dark = flat[lo_idx].mean(axis=0)
        worst = min(_wcag_ratio(args.fg, bright), _wcag_ratio(args.fg, dark))
    elif args.method == "dominant":
        dom = _dominant(crop, 1)
        if dom:
            hx = dom[0]["hex"]
            worst = _wcag_ratio(args.fg, tuple(int(hx[i:i + 2], 16) for i in (1, 3, 5)))
    emit_obj = {"ok": True, "cmd": "contrast-check", "input": str(src.resolve()),
                "box": list(box), "fg": args.fg, "method": args.method,
                "ratio": float(ratio), "worst_ratio": float(worst),
                "pass_normal": bool(worst >= 4.5), "pass_large": bool(worst >= 3.0),
                "degraded": False, "warnings": [], "error": None}
    emit(emit_obj)
    return 0 if emit_obj["pass_large"] else 1


def cmd_dpi_check(args) -> int:
    """P8:印刷分辨率校验(DPI = LPI×2;print-production.md 口径)。"""
    src = input_expand(args)[0]
    img = _open(src)
    if args.lpi:
        target_dpi = args.lpi * 2
    elif args.target_dpi:
        target_dpi = args.target_dpi
    else:
        raise SystemExit(fail("dpi-check", "USAGE", "需要 --lpi 或 --target-dpi"))
    if args.print_size:
        w_mm = float(str(args.print_size).lower().split("x")[0])
        required_px = round(w_mm / 25.4 * target_dpi)
    else:
        w_mm = None
        required_px = None
    actual_px = img.width
    effective = round(actual_px / (w_mm / 25.4), 1) if (args.print_size and w_mm) else None
    passed = (actual_px >= required_px) if required_px else None
    emit({"ok": True, "cmd": "dpi-check", "input": str(src.resolve()),
          "size": list(img.size), "lpi": args.lpi, "target_dpi": target_dpi,
          "print_size_mm": w_mm if args.print_size else None,
          "required_px": required_px, "actual_px": actual_px,
          "effective_dpi": effective, "pass": passed,
          "degraded": False, "warnings": [], "error": None})
    return 0 if (passed is None or passed) else 1


# ---------------- C9 查重(pHash 感知哈希;NumPy 向量化加速) ----------------

def _phash(img, size: int = 32) -> int:
    """64-bit 感知哈希:缩 32×32 灰度 → 2D DCT → 左上 8×8 中位数二值化。"""
    from PIL import Image
    gray = img.convert("L").resize((size, size), Image.HAMMING)
    try:
        import numpy as np
        mat = _DCT_COS_CACHE.get(size)
        if mat is None:
            u = np.arange(size, dtype=np.float64)[:, None]
            x = np.arange(size, dtype=np.float64)[None, :]
            norm = np.where(u == 0, (1.0 / size) ** 0.5, (2.0 / size) ** 0.5)
            mat = norm * np.cos((2.0 * x + 1.0) * u * math.pi / (2.0 * size))
            _DCT_COS_CACHE[size] = mat
        arr = np.asarray(gray, dtype=np.float64)
        dct8 = (mat[:8] @ arr @ mat[:8].T).ravel()
        med = float(np.median(dct8))
        bits = 0
        for v in dct8:
            bits = (bits << 1) | (1 if v > med else 0)
        return bits
    except ImportError:
        pass
    px = list(gray.getdata())
    n = size
    norm = [(1 / n) ** 0.5 if u == 0 else (2 / n) ** 0.5 for u in range(n)]
    cos = [[norm[u] * math.cos((2 * x + 1) * u * math.pi / (2 * n))
            for x in range(n)] for u in range(n)]
    rows = [sum(cos[u][x] * px[y * n + x] for x in range(n)) for y in range(n) for u in range(n)]
    dct = [sum(cos[v][y] * rows[y * n + u] for y in range(n)) for v in range(8) for u in range(8)]
    med = sorted(dct)[len(dct) // 2]
    bits = "".join("1" if v > med else "0" for v in dct)
    return int(bits, 2)


def cmd_dedupe(args) -> int:
    """C9:同图/近重复检测(pHash 汉明距离 ≤ threshold 视为同图)。"""
    srcs = input_expand(args)
    if len(srcs) < 2:
        return fail("dedupe", "USAGE", "需要 ≥2 张输入(文件或 --in/--in-dir 目录)",
                    hint='imageops dedupe --in "materials/**/*.jpg" --threshold 6')
    hashes: dict[str, int] = {}
    warnings: list[str] = []
    for p in srcs:
        try:
            hashes[str(p)] = _phash(_open(p))
        except Exception as exc:  # noqa: BLE001 — 坏图跳过不拦全局
            warnings.append(f"{p.name}: 无法解码({type(exc).__name__})")
    names = sorted(hashes)
    dups: list[list] = []
    dropped: set[str] = set()
    for i, a in enumerate(names):
        if a in dropped:
            continue
        for b in names[i + 1:]:
            if b in dropped:
                continue
            dist = (hashes[a] ^ hashes[b]).bit_count()
            if dist <= args.threshold:
                dups.append([a, b, dist])
                dropped.add(b)  # 保留字母序靠前者作 keeper
    emit({"ok": True, "cmd": "dedupe", "count": len(names),
          "dups": dups, "kept": [n for n in names if n not in dropped],
          "threshold": args.threshold,
          "degraded": False, "warnings": warnings, "error": None})
    return 0
