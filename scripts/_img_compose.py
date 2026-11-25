"""C 组(合成层)实现(指导书 §5.4,批次二核心项提前落地):
card(圆角+描边+阴影)/ watermark(文字·平铺)/ stitch(纵·横拼接)/
montage(网格拼图·多稿联络表)/ tone(色调统一)。
混合模式矩阵与 PROFILES 禁止在本模块重建(唯一真源 _img_core)。"""

from __future__ import annotations

import pathlib

from _img_core import (encode_image, fail, input_expand, ok_envelope,
                       out_path_for, parse_color, resample_of, result_item)

# Pillow 三件套提到模块顶部:此前各函数各自 import,cmd_stitch 漏了 → 任何
# `imageops.py stitch` 都 NameError。降级导入保住 imageops.py deps 的 NO_PILLOW
# 优雅路径(imageops 在模块级 import 本模块,硬 import 会让缺 Pillow 时连 deps 都起不来)。
try:
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:  # pragma: no cover — 缺 Pillow 时由 _img_core.load_pillow 兜底报错
    Image = ImageDraw = ImageFilter = None  # type: ignore[assignment]


def _open(p):
    return Image.open(p)


def _load_inputs(paths, cmd: str) -> list:
    """stitch / montage 的共读输入:缺失或损坏一律 `SystemExit(fail(...))`。

    此前这两处直接 `[_open(p) ...]`,文件不存在时裸 FileNotFoundError 穿透到
    顶层 —— 破坏 imageops 的"失败路径末行必为合法 JSON"契约(selfcheck.jsonfail),
    上层脚本链会因末行不可解析而整条断掉。card/watermark 走的是逐图 error 项模式,
    这两个命令是"多图合一"语义,缺一张就没有可交付产物,故按命令级失败处理。
    """
    missing = [p for p in paths if not p.is_file()]
    if missing:
        head = "、".join(str(p) for p in missing[:3]) + ("…" if len(missing) > 3 else "")
        raise SystemExit(fail(cmd, "INPUT_NOT_FOUND", f"输入不是文件: {head}",
                              hint="检查路径拼写;目录输入会递归展开,单文件须真实存在"))
    try:
        return [_open(p).convert("RGB") for p in paths]
    except Exception as exc:  # noqa: BLE001 — OSError / UnidentifiedImageError 统一收口
        raise SystemExit(fail(cmd, "READ_FAILED", f"{type(exc).__name__}: {exc}",
                              hint="损坏或扩展名不符的文件;先跑 imageops.py probe 体检"))


def _shadow_layer(size, radius, shadow: str) -> tuple:
    """C1 阴影:dx,dy,blur,#rrggbbaa → (独立 RGBA 层, dx, dy, blur)。

    blur **必须先转数值**再参与算术:`split(",")` 出来的是字符串,直接做
    `W + blur * 4` 必然 `TypeError: int + str`。
    层内图形画在 (2b, 2b),故调用方按 `pad - 2b + dx` 贴合即可对齐。
    """
    parts = [p.strip() for p in shadow.split(",")]
    if len(parts) != 4:
        raise SystemExit(fail("card", "BAD_SHADOW",
                              f"--shadow 形如 dx,dy,blur,#rrggbbaa,收到:{shadow}"))
    try:
        dx, dy = int(float(parts[0])), int(float(parts[1]))
        blur = max(0, int(float(parts[2])))
    except ValueError:
        raise SystemExit(fail("card", "BAD_SHADOW", f"--shadow 前三项须是数字:{shadow}"))
    W, H = size
    layer = Image.new("RGBA", (W + blur * 4, H + blur * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([blur * 2, blur * 2, blur * 2 + W, blur * 2 + H],
                        radius=radius, fill=parse_color(parts[3]))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    return layer, dx, dy, blur


def cmd_card(args) -> int:
    """C1:圆角 + 描边 + 阴影(任意矩形卡片化,不依赖 alpha)。"""
    results = []
    for src in input_expand(args):
        try:
            img = _open(src).convert("RGBA")
            before = src.stat().st_size
            radius = int(args.radius or 0)
            pad = 0
            shadow_layer = None
            dx = dy = blur = 0
            if args.shadow:
                shadow_layer, dx, dy, blur = _shadow_layer(img.size, radius, args.shadow)
                # 留出模糊半径 + 实际偏移量,偏移方向不再被裁掉
                pad = blur * 2 + max(abs(dx), abs(dy))
            W, H = img.width + pad * 2, img.height + pad * 2
            canvas = Image.new("RGBA", (W, H), parse_color(args.bg or "transparent"))
            if shadow_layer is not None:
                canvas.alpha_composite(shadow_layer, (pad - blur * 2 + dx, pad - blur * 2 + dy))
            # 圆角蒙版裁切主体
            if radius > 0:
                mask = Image.new("L", img.size, 0)
                d = ImageDraw.Draw(mask)
                d.rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=radius, fill=255)
                canvas.paste(img, (pad, pad), mask)
            else:
                canvas.paste(img, (pad, pad), img)
            if args.border:
                w_str, col = args.border.split(":", 1)
                bw = int(w_str)
                d = ImageDraw.Draw(canvas)
                d.rounded_rectangle([pad, pad, pad + img.width - 1, pad + img.height - 1],
                                    radius=radius, outline=parse_color(col), width=bw)
            out = pathlib.Path(args.out) if args.out else out_path_for(src, args, "card", "png")
            data, meta = encode_image(canvas, "png", 95)
            out.write_bytes(data)
            results.append(result_item(src, out, before, data, engine=meta["engine"]))
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001
            results.append(result_item(src, None, 0, None, error=f"{type(exc).__name__}: {exc}"))
    return ok_envelope("card", results)


def cmd_watermark(args) -> int:
    """C3:水印(文字/图片,单点九锚/平铺)。禁压主体是设计纪律,工具不拦。"""
    results = []
    for src in input_expand(args):
        try:
            from PIL import ImageFont  # 仅此处与 _label_font 用字体,故留在函数内
            img = _open(src).convert("RGBA")
            before = src.stat().st_size
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            opacity = max(0.05, min(1.0, float(args.opacity or 0.35)))
            if args.text:
                font = ImageFont.truetype(args.font, int(args.size or 24)) if args.font else ImageFont.load_default()
                color = parse_color(args.color or "#ffffff")
                color = (color[0], color[1], color[2], int(255 * opacity))
                if args.position == "tile":
                    tw, th = (int(v) for v in (args.tile_gap or "240x180").lower().split("x"))
                    for y in range(0, img.height + th, th):
                        for x in range(0, img.width + tw, tw):
                            d.text((x, y), args.text, font=font, fill=color)
                else:
                    anchors = {"tl": "la", "tc": "ma", "tr": "ra", "ml": "lm", "mc": "mm",
                               "mr": "rm", "bl": "ls", "bc": "ms", "br": "rs"}
                    pos = args.position or "br"
                    margin = int(args.margin or 24)
                    xy = {"la": (margin, margin), "ma": (img.width // 2, margin),
                          "ra": (img.width - margin, margin),
                          "lm": (margin, img.height // 2), "mm": (img.width // 2, img.height // 2),
                          "rm": (img.width - margin, img.height // 2),
                          "ls": (margin, img.height - margin),
                          "ms": (img.width // 2, img.height - margin),
                          "rs": (img.width - margin, img.height - margin)}
                    # 坐标表按 anchor 码取值:位置名 → anchor 码 → 坐标。
                    # 直接拿位置名索引坐标表必 KeyError
                    code = anchors[pos]
                    d.text(xy[code], args.text, font=font, fill=color, anchor=code)
            elif args.image:
                logo = _open(args.image).convert("RGBA")
                if args.scale and args.scale != 1:
                    logo = logo.resize((max(1, round(logo.width * args.scale)),
                                        max(1, round(logo.height * args.scale))), resample_of(None, False))
                xy = (img.width - logo.width - int(args.margin or 24),
                      img.height - logo.height - int(args.margin or 24))
                if opacity < 1.0:
                    a = logo.getchannel("A").point(lambda v: int(v * opacity))
                    logo.putalpha(a)
                layer.alpha_composite(logo, xy)
            out_img = Image.alpha_composite(img, layer)
            fmt = (src.suffix.lstrip('.') or "png").lower()
            fmt = {"jpg": "jpeg"}.get(fmt, fmt)
            ext = "jpg" if fmt == "jpeg" else fmt
            out = pathlib.Path(args.out) if args.out else out_path_for(src, args, "wm", ext)
            if fmt == "jpeg":
                out_img = out_img.convert("RGB")
            data, meta = encode_image(out_img, fmt, 92)
            out.write_bytes(data)
            results.append(result_item(src, out, before, data, engine=meta["engine"]))
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001
            results.append(result_item(src, None, 0, None, error=f"{type(exc).__name__}: {exc}"))
    return ok_envelope("watermark", results)


def cmd_stitch(args) -> int:
    """C4:拼接(横/纵;通用补位,公众号双封面仍走 gzh_cover.py)。"""
    paths = input_expand(args)
    if len(paths) < 2:
        raise SystemExit(fail("stitch", "USAGE", "至少两张图"))
    imgs = _load_inputs(paths, "stitch")
    gap = int(args.gap or 0)
    direction = args.direction or "h"
    if direction == "h":
        h = min(i.height for i in imgs)
        imgs = [i.resize((max(1, round(i.width * h / i.height)), h), resample_of(None, False)) for i in imgs]
        W = sum(i.width for i in imgs) + gap * (len(imgs) - 1)
        canvas = Image.new("RGB", (W, h), parse_color(args.bg or "#ffffff")[:3])
        x = 0
        for i in imgs:
            canvas.paste(i, (x, 0))
            x += i.width + gap
    else:
        w = min(i.width for i in imgs)
        imgs = [i.resize((w, max(1, round(i.height * w / i.width))), resample_of(None, False)) for i in imgs]
        H = sum(i.height for i in imgs) + gap * (len(imgs) - 1)
        canvas = Image.new("RGB", (w, H), parse_color(args.bg or "#ffffff")[:3])
        y = 0
        for i in imgs:
            canvas.paste(i, (0, y))
            y += i.height + gap
    src0 = paths[0]
    # 修 NameError 后暴露的第二处:--out 传进来是 str,直接 .write_bytes 必
    # AttributeError;与 card/watermark/montage 一致地转 pathlib.Path
    out = pathlib.Path(args.out) if args.out else out_path_for(src0, args, "stitch", "png")
    data, meta = encode_image(canvas, "png", 95)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
    except OSError as e:
        return fail("stitch", "WRITE_FAILED", detail=f"{out}: {e}",
                    hint="检查输出路径与权限,或改用 --out 指定可写位置")
    results = [result_item(src0, out, src0.stat().st_size, data, engine=meta["engine"])]
    return ok_envelope("stitch", results)


def _label_font(size: int):
    """montage 标签字体:优先 load_default(size)(Pillow ≥10.1 矢量默认字),
    旧 Pillow 退回位图默认字(小,但不崩)。不依赖 fonts/ 目录。"""
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _suggest_grid(n: int) -> str:
    """给 n 张图推荐浪费格最少、行列最方正的网格(3 图 → 1x3)。"""
    best_key, best = None, "1x1"
    for cols in range(1, n + 1):
        rows = -(-n // cols)  # ceil(n/cols)
        key = (rows * cols - n, abs(cols - rows), rows, cols)
        if best_key is None or key < best_key:
            best_key, best = key, f"{rows}x{cols}"
    return best


def cmd_montage(args) -> int:
    """C5:网格拼图(多稿联络表 contact sheet;与 stitch 同族,一表看全 N 稿)。
    行为契约:图数 < 格数 → 空格留底色(warn 不报错);图数 > 格数 → 报错并给建议网格;
    各图等比缩进格子居中(不裁内容——联络表要"看全");--label 在每格左上角叠 A/B/C/D…。"""
    paths = input_expand(args)
    if len(paths) < 1:
        raise SystemExit(fail("montage", "USAGE", "至少一张图(多稿联络表通常 4 张)",
                              hint="montage --in a.png b.png c.png d.png --grid 2x2 --gap 24 --label"))
    if not args.grid:
        raise SystemExit(fail("montage", "USAGE", "需要 --grid 行x列,如 2x2",
                              hint="4 稿 → 2x2;3 稿 → 1x3;6 稿 → 2x3"))
    try:
        rows, cols = (int(v) for v in str(args.grid).lower().split("x"))
    except ValueError:
        raise SystemExit(fail("montage", "USAGE", f"--grid 形如 行x列(如 2x2),收到: {args.grid}",
                              hint="4 稿 → 2x2;3 稿 → 1x3;6 稿 → 2x3"))
    if rows < 1 or cols < 1:
        raise SystemExit(fail("montage", "USAGE", "--grid 行与列都必须 ≥1"))
    cells = rows * cols
    if len(paths) > cells:
        raise SystemExit(fail("montage", "GRID_OVERFLOW",
                              f"{len(paths)} 张图放不进 {rows}x{cols}={cells} 格",
                              hint=f"{len(paths)} 图建议 --grid {_suggest_grid(len(paths))}"
                                   f";或加大网格留空格"))
    imgs = _load_inputs(paths, "montage")
    gap = int(args.gap or 0)
    margin = int(getattr(args, "margin", 0) or 0)
    cw = max(i.width for i in imgs)
    ch = max(i.height for i in imgs)
    W = margin * 2 + cols * cw + gap * (cols - 1)
    H = margin * 2 + rows * ch + gap * (rows - 1)
    canvas = Image.new("RGB", (W, H), parse_color(args.bg or "#ffffff")[:3])
    warnings = []
    if len(paths) < cells:
        warnings.append(f"GRID_EMPTY_CELLS: {cells - len(paths)} 格留底色"
                        f"(3 稿也可改 --grid {_suggest_grid(len(paths))})")
    d = ImageDraw.Draw(canvas)
    label_size = int(getattr(args, "label_size", 0) or 0) or max(28, ch // 24)
    font = _label_font(label_size) if args.label else None
    stroke = max(2, label_size // 12)
    for idx, img in enumerate(imgs):
        r, c = divmod(idx, cols)
        s = min(cw / img.width, ch / img.height)  # cw/ch 是全图最大值,故 s ≤ 1,只缩不放
        if s < 1.0:
            img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))),
                             resample_of(None, False))
        ox = margin + c * (cw + gap) + (cw - img.width) // 2
        oy = margin + r * (ch + gap) + (ch - img.height) // 2
        canvas.paste(img, (ox, oy))
        if args.label:
            letter = chr(ord("A") + idx) if idx < 26 else f"#{idx + 1}"
            d.text((ox + label_size // 2, oy + label_size // 2), letter, font=font,
                   fill=(255, 255, 255), stroke_width=stroke, stroke_fill=(0, 0, 0))
    src0 = paths[0]
    out = pathlib.Path(args.out) if args.out else out_path_for(src0, args, "montage", "png")
    data, meta = encode_image(canvas, "png", 95)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
    except OSError as e:
        return fail("montage", "WRITE_FAILED", detail=f"{out}: {e}",
                    hint="检查输出路径与权限,或改用 --out 指定可写位置")
    item = result_item(src0, out, src0.stat().st_size, data, engine=meta["engine"])
    item["grid"] = f"{rows}x{cols}"
    item["inputs"] = len(paths)
    item["cell"] = [cw, ch]
    item["labels"] = [chr(ord("A") + i) if i < 26 else f"#{i + 1}"
                      for i in range(len(paths))] if args.label else []
    return ok_envelope("montage", [item], warnings=warnings)


def cmd_tone(args) -> int:
    """C8:统一色调 / 双色调 / 饱和度 / 温度(materials.md 色彩纪律的工具化)。"""
    results = []
    for src in input_expand(args):
        try:
            from PIL import ImageOps
            import numpy as np
            img = _open(src).convert("RGB")
            before = src.stat().st_size
            if args.duotone:
                c1 = parse_color(args.duotone.split(",")[0])[:3]
                c2 = parse_color(args.duotone.split(",")[1])[:3]
                g = ImageOps.grayscale(img)
                lut = []
                for ch in range(3):
                    lut += [round(c1[ch] + (c2[ch] - c1[ch]) * v / 255) for v in range(256)]
                img = g.convert("RGB").point(lut)
            if args.saturation and abs(args.saturation - 1) > 1e-3:
                from PIL import ImageEnhance
                img = ImageEnhance.Color(img).enhance(float(args.saturation))
            if args.temp and int(args.temp) != 0:
                arr = np.asarray(img).astype(float)
                t = int(args.temp) / 100 * 30
                arr[:, :, 0] = arr[:, :, 0].clip(0, 255) + t
                arr[:, :, 2] = arr[:, :, 2].clip(0, 255) - t
                img = __import__("PIL.Image", fromlist=["Image"]).fromarray(arr.clip(0, 255).astype("uint8"))
            if args.autocontrast is not None:
                img = ImageOps.autocontrast(img, cutoff=int(args.autocontrast))
            if args.equalize:
                img = ImageOps.equalize(img)
            if args.gamma and abs(args.gamma - 1) > 1e-3:
                import numpy as np
                arr = (np.asarray(img).astype(float) / 255) ** (1 / float(args.gamma)) * 255
                img = __import__("PIL.Image", fromlist=["Image"]).fromarray(arr.clip(0, 255).astype("uint8"))
            fmt = (src.suffix.lstrip('.') or "png").lower()
            fmt = {"jpg": "jpeg"}.get(fmt, fmt)
            ext = "jpg" if fmt == "jpeg" else fmt
            out = pathlib.Path(args.out) if args.out else out_path_for(src, args, "tone", ext)
            data, meta = encode_image(img, fmt, 92)
            out.write_bytes(data)
            results.append(result_item(src, out, before, data, engine=meta["engine"]))
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001
            results.append(result_item(src, None, 0, None, error=f"{type(exc).__name__}: {exc}"))
    return ok_envelope("tone", results)


def cmd_fade_edge(args) -> int:
    """C10:边缘渐隐羽化(让背景图/局部图无缝融进海报底色,告别生硬矩形边)。"""
    import numpy as np
    from PIL import Image
    results = []
    sides = {s.strip().lower() for s in args.sides.split(",") if s.strip()}
    if "all" in sides:
        sides = {"top", "bottom", "left", "right"}
    feather = max(0.02, min(0.5, float(args.feather)))
    power = max(0.5, min(4.0, float(args.curve)))
    for src in input_expand(args):
        try:
            img = _open(src).convert("RGBA")
            before = src.stat().st_size
            arr = np.asarray(img, dtype=np.uint8).copy()
            h, w = arr.shape[:2]
            mask = np.ones((h, w), dtype=np.float32)
            if "top" in sides:
                n = max(1, int(h * feather))
                ramp = (np.linspace(0.0, 1.0, n, dtype=np.float32) ** power)[:, None]
                mask[:n, :] *= ramp
            if "bottom" in sides:
                n = max(1, int(h * feather))
                ramp = (np.linspace(1.0, 0.0, n, dtype=np.float32) ** power)[:, None]
                mask[h - n:, :] *= ramp
            if "left" in sides:
                n = max(1, int(w * feather))
                ramp = (np.linspace(0.0, 1.0, n, dtype=np.float32) ** power)[None, :]
                mask[:, :n] *= ramp
            if "right" in sides:
                n = max(1, int(w * feather))
                ramp = (np.linspace(1.0, 0.0, n, dtype=np.float32) ** power)[None, :]
                mask[:, w - n:] *= ramp
            arr[:, :, 3] = np.clip(arr[:, :, 3].astype(np.float32) * mask, 0, 255).astype(np.uint8)
            out_img = Image.fromarray(arr, "RGBA")
            out = pathlib.Path(args.out) if args.out else out_path_for(src, args, "fade", "png")
            data, meta = encode_image(out_img, "png", 95)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            results.append(result_item(src, out, before, data, engine=meta["engine"]))
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001
            results.append(result_item(src, None, 0, None, error=f"{type(exc).__name__}: {exc}"))
    return ok_envelope("fade-edge", results)


def cmd_match_tone(args) -> int:
    """C11:主色氛围融合(向目标海报色温和色偏靠拢,保留透明通道,用于抠图主体/多图统一)。"""
    import numpy as np
    from PIL import Image
    results = []
    target = np.array(parse_color(args.target)[:3], dtype=np.float32).reshape(1, 1, 3)
    strength = max(0.0, min(0.85, float(args.strength)))
    for src in input_expand(args):
        try:
            raw = _open(src)
            before = src.stat().st_size
            has_a = raw.mode in ("RGBA", "LA")
            img = raw.convert("RGBA") if has_a else raw.convert("RGB")
            arr = np.asarray(img, dtype=np.float32).copy()
            rgb = arr[:, :, :3]
            # 柔光式色偏对齐:高光保留,中间调与暗部柔和偏向目标氛围色
            luma = (0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2])[:, :, None] / 255.0
            tint_layer = target * (0.35 + 0.65 * luma)
            arr[:, :, :3] = np.clip(rgb * (1.0 - strength) + tint_layer * strength, 0, 255)
            out_img = Image.fromarray(arr.astype(np.uint8), "RGBA" if has_a else "RGB")
            fmt = "png" if has_a else (src.suffix.lstrip(".") or "png").lower()
            fmt = {"jpg": "jpeg"}.get(fmt, fmt)
            ext = "jpg" if fmt == "jpeg" else fmt
            out = pathlib.Path(args.out) if args.out else out_path_for(src, args, "match", ext)
            data, meta = encode_image(out_img, fmt, 92)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            results.append(result_item(src, out, before, data, engine=meta["engine"]))
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001
            results.append(result_item(src, None, 0, None, error=f"{type(exc).__name__}: {exc}"))
    return ok_envelope("match-tone", results)
