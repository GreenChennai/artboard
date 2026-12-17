"""artboard 渲染后量化审美质检(PIL + numpy 像素指标 + 可选 Playwright DOM 指标)。

用法:
  python scripts/check_design.py <成图.png> [--html <src/index.html>] [--density 0.5]
  python scripts/check_design.py <src/index.html>            # 自动用 Playwright 渲染再评

输出单行 JSON:{"score": 0-100, "metrics": {...}, "issues": [{metric, severity, value, fix}]}
指标(与 design-review-rubric.md 五维映射):
  focal 焦点唯一性 · thumb 缩略图可读 · whitespace 留白率/分布 · align 对齐秩序(DOM)
  type_scale 字号阶(DOM) · text_contrast 压图文字实际像素对比(DOM) · color 色彩数/强调占比 · balance 视觉重心
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import _cli_contract as contract

DESIGN_SCHEMA = {
    "name": "check_design.py", "description": "artboard 渲染后量化审美质检（像素指标 + 可选 DOM 指标）",
    "usage": "check_design.py <成图.png|index.html> [--html <src/index.html>] [--density 0.5]",
    "args": {"src": "成图 PNG 或 HTML", "--html": "对应 HTML（启用 DOM 指标）", "--density": "风格向量 density 目标 0–1"},
    "flags": ["--schema", "--example", "--brief"],
    "output": {"ok": "bool", "pass": "bool", "blocking": "list", "score": "number", "issues": "list"},
    "exit_codes": {"0": "检查完成（pass 表示是否阻断）", "1": "输入缺失/依赖缺失/无法渲染"},
}
DESIGN_EXAMPLE = {
    "commands": [
        "python scripts/check_design.py export/poster.png",
        "python scripts/check_design.py src/index.html --density 0.6",
        "python scripts/check_design.py --schema",
    ],
    "output_sample": {"ok": True, "pass": True, "blocking": [], "score": 92},
}


def emit(o: dict) -> None:
    contract.emit_json(o)


DOM_JS = r"""
async () => {
  await document.fonts.ready;
  const root = document.querySelector('.poster') || document.body;
  const R = root.getBoundingClientRect();
  const out = [];
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const t = walk.currentNode; if (!t.textContent.trim()) continue;
    const el = t.parentElement, cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || +cs.opacity === 0) continue;
    const rg = document.createRange(); rg.selectNodeContents(t);
    const b = rg.getBoundingClientRect(); if (b.width < 2 || b.height < 2) continue;
    out.push({x: b.left - R.left, y: b.top - R.top, w: b.width, h: b.height,
              fs: parseFloat(cs.fontSize), color: cs.color, n: t.textContent.trim().length});
  }
  return {w: R.width, h: R.height, texts: out};
}
"""


def render(html: str, png: str | None) -> tuple[str | None, dict | None]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return png, None
    with sync_playwright() as pw:
        try:
            b = pw.chromium.launch(channel="msedge")
        except Exception:
            b = pw.chromium.launch()
        pg = b.new_page(viewport={"width": 2400, "height": 3000})
        pg.goto("file:///" + os.path.abspath(html).replace("\\", "/"))
        dom = pg.evaluate(DOM_JS)
        if not png:
            png = os.path.join(tempfile.mkdtemp(), "render.png")
            el = pg.query_selector(".poster")
            (el or pg).screenshot(path=png)
        b.close()
    return png, dom


def srgb_lin(a):
    import numpy as np
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def lum(rgb):
    l = srgb_lin(rgb / 255.0)
    return 0.2126 * l[..., 0] + 0.7152 * l[..., 1] + 0.0722 * l[..., 2]


def oklch(rgb):
    import numpy as np
    r, g, b = [srgb_lin(rgb[..., i] / 255.0) for i in range(3)]
    l = np.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m = np.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s = np.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    A = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    B = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return L, np.hypot(A, B), (np.degrees(np.arctan2(B, A)) % 360)


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="artboard 渲染后量化审美质检")
    p.add_argument("src", help="成图 PNG 或 HTML")
    p.add_argument("--html", default="", help="对应 HTML(启用 DOM 指标)")
    p.add_argument("--density", type=float, default=0.5, help="风格向量 density 目标 0–1")
    handled, argv, _flags = contract.prehandle_argv(
        list(sys.argv[1:]), script="check_design.py", schema=DESIGN_SCHEMA, example=DESIGN_EXAMPLE)
    if handled is not None:
        return handled
    a = p.parse_args(argv)
    if not os.path.isfile(a.src):
        emit({"ok": False, "error": "NOT_FOUND", "path": a.src})
        return 1
    try:
        import numpy as np
        from PIL import Image
    except ImportError as e:
        emit({"ok": False, "error": "MISSING_DEP", "detail": str(e), "hint": "pip install numpy pillow"})
        return 1
    png, html = (None, a.src) if a.src.lower().endswith((".html", ".htm")) else (a.src, a.html)
    dom = None
    if html:
        png, dom = render(html, png)
    if not png:
        emit({"ok": False, "error": "NO_RENDER", "hint": "无 Playwright 时请直接传 PNG"})
        return 1

    im = Image.open(png).convert("RGB")
    full = np.asarray(im).astype("float64")
    H0, W0 = full.shape[:2]
    k = max(1, max(H0, W0) // 400)
    img = np.asarray(im.resize((W0 // k, H0 // k))).astype("float64")
    H, W = img.shape[:2]
    Y = lum(img)
    issues, M = [], {}

    # 背景 = 最常见量化色
    q = (img // 16).astype(int)
    codes = q[..., 0] * 256 + q[..., 1] * 16 + q[..., 2]
    vals, cnt = np.unique(codes, return_counts=True)
    bg_code = vals[cnt.argmax()]
    bg_mask = np.abs(Y - np.median(Y[codes == bg_code])) < 0.04

    # 1 焦点唯一性:局部对比 × 中心偏置,网格取峰
    from PIL import ImageFilter
    y8 = Image.fromarray(np.clip(Y * 255, 0, 255).astype("uint8"), mode="L")
    blur = np.asarray(y8.filter(ImageFilter.GaussianBlur(6))).astype("float64") / 255
    sal = np.abs(Y - blur) + 0.5 * np.abs(Y - np.median(Y))
    yy, xx = np.mgrid[0:H, 0:W]
    sal *= 1 - 0.4 * np.hypot((xx - W / 2) / W, (yy - H / 2) / H)
    g = 6
    cells = sorted((sal[i * H // g:(i + 1) * H // g, j * W // g:(j + 1) * W // g].sum(), i, j)
                   for i in range(g) for j in range(g))
    top, second = cells[-1], next((c for c in reversed(cells[:-1]) if abs(c[1] - cells[-1][1]) + abs(c[2] - cells[-1][2]) > 1), cells[-2])
    focal = round(top[0] / max(second[0], 1e-6), 2)
    M["focal"] = focal
    if focal < 1.6:
        issues.append({"metric": "focal", "severity": "P1", "value": focal,
                       "fix": "两处视觉峰值在抢:次要元素降到 60% 明度/饱和度,或缩小 30%;主标放大一级"})

    # 2 缩略图可读:缩到 1/8,看最大文字区的明度跨度
    th = np.asarray(im.resize((max(1, W0 // 8), max(1, H0 // 8)))).astype("float64")
    tY = lum(th)
    thumb = round(float(np.percentile(tY, 98) - np.percentile(tY, 2)), 3)
    if dom and dom["texts"]:
        big = max(dom["texts"], key=lambda t: t["fs"])
        sx, sy = th.shape[1] / dom["w"], th.shape[0] / dom["h"]
        x0, y0 = int(big["x"] * sx), int(big["y"] * sy)
        reg = tY[y0:max(y0 + 1, int((big["y"] + big["h"]) * sy)), x0:max(x0 + 1, int((big["x"] + big["w"]) * sx))]
        if reg.size:
            thumb = round(float(reg.max() - reg.min()), 3)
        M["thumb_title_px"] = round(big["fs"] / 8, 1)
        if big["fs"] / 8 < 6:
            issues.append({"metric": "thumb", "severity": "P1", "value": M["thumb_title_px"],
                           "fix": "信息流缩略图里主标字高 <6px 读不出:主标放大或减字"})
    M["thumb_contrast"] = thumb
    if thumb < 0.25:
        issues.append({"metric": "thumb", "severity": "P1", "value": thumb,
                       "fix": "缩略图主标与底明度差不足:加深字色或提亮/压暗标题下方底"})

    # 3 留白率与分布
    ws = round(float(bg_mask.mean()), 3)
    quads = [bg_mask[:H // 2, :W // 2].mean(), bg_mask[:H // 2, W // 2:].mean(),
             bg_mask[H // 2:, :W // 2].mean(), bg_mask[H // 2:, W // 2:].mean()]
    M["whitespace"], M["whitespace_quad_std"] = ws, round(float(np.std(quads)), 3)
    target = 0.65 - 0.4 * a.density
    if abs(ws - target) > 0.2:
        issues.append({"metric": "whitespace", "severity": "P2", "value": ws,
                       "fix": f"留白率偏离 density 目标 {target:.2f}:" + ("内容太挤,删次要信息或缩小辅助字" if ws < target else "画面偏空,主标放大或加底材")})

    # 4/5/6 DOM 指标
    if dom and dom["texts"]:
        T = [t for t in dom["texts"] if t["n"] >= 2]
        edges = set()
        for t in T:
            edges.add(("L", round(t["x"] / 8)))
        n_edges = len(edges)
        M["align_edges"] = n_edges
        if n_edges > 6:
            issues.append({"metric": "align", "severity": "P1", "value": n_edges,
                           "fix": "文本块左边线过多 = 没有网格:统一到 2–3 条对齐线"})
        sizes = sorted({round(t["fs"]) for t in T}, reverse=True)
        M["type_scale"] = sizes
        if len(sizes) > 5:
            issues.append({"metric": "type_scale", "severity": "P2", "value": len(sizes),
                           "fix": "字号种类过多:收敛到 3 级(主/次/注)"})
        if len(sizes) >= 2 and sizes[0] / sizes[1] < 2:
            issues.append({"metric": "type_scale", "severity": "P1", "value": round(sizes[0] / sizes[1], 2),
                           "fix": "主次字号比 <2×,层级不清:主标放大或次级缩小"})
        sx, sy = W0 / dom["w"], H0 / dom["h"]
        worst = None
        cmin = None  # 全部文字的最低实测对比(无论是否达标)
        for t in T:
            x0, y0 = int(t["x"] * sx), int(t["y"] * sy)
            x1, y1 = int((t["x"] + t["w"]) * sx), int((t["y"] + t["h"]) * sy)
            reg = full[max(0, y0):y1, max(0, x0):x1]
            if reg.size < 12:
                continue
            rl = np.sort(lum(reg).ravel())
            n = max(1, len(rl) // 10)
            dark, light = rl[:n].mean(), rl[-n:].mean()
            cr = (light + 0.05) / (dark + 0.05)
            need = 3.0 if t["fs"] >= 24 else 4.5
            if cmin is None or cr < cmin:
                cmin = cr
            if cr < need and (worst is None or cr < worst[0]):
                worst = (round(cr, 2), need, t["fs"])
        M["text_contrast_min"] = round(cmin, 2) if cmin is not None else None
        if worst:
            issues.append({"metric": "text_contrast", "severity": "P0" if worst[0] < 2 else "P1", "value": worst[0],
                           "fix": f"{worst[2]:.0f}px 文字实际像素对比 {worst[0]}:1 < {worst[1]}:1:加底色块/蒙版或换字色"})

    # 7 色彩数与强调色占比
    L, C, Hh = oklch(img)
    chroma = C > 0.06
    hues = np.histogram(Hh[chroma], bins=12, range=(0, 360))[0] if chroma.any() else np.zeros(12)
    main = int((hues > 0.03 * max(chroma.sum(), 1)).sum())
    accent_area = round(float(chroma.mean()), 3)
    M["color_hues"], M["chromatic_area"] = main, accent_area
    if main > 4:
        issues.append({"metric": "color", "severity": "P1", "value": main,
                       "fix": "有效色相 >4 种,色彩发散:收敛到 1 主色 + 1 强调色"})
    if 0.25 < accent_area < 0.6 and main >= 3:
        issues.append({"metric": "color", "severity": "P2", "value": accent_area,
                       "fix": "彩色面积偏离 90/10:要么底色彩色化(大面积单色),要么强调色压到 ≤10%"})

    # 8 视觉重心
    wgt = np.abs(Y - np.median(Y[bg_mask])) if bg_mask.any() else 1 - Y
    tot = max(wgt.sum(), 1e-6)
    cx, cy = float((wgt * xx).sum() / tot / W), float((wgt * yy).sum() / tot / H)
    M["balance"] = {"cx": round(cx, 3), "cy": round(cy, 3)}
    if abs(cx - 0.5) > 0.2 or cy > 0.68:
        issues.append({"metric": "balance", "severity": "P2", "value": M["balance"],
                       "fix": "视觉重心偏侧/下沉过多:若非骨架有意为之,把主体上移或在对侧补一个重量元素"})

    pen = {"P0": 20, "P1": 10, "P2": 4}
    score = max(0, 100 - sum(pen[i["severity"]] for i in issues))
    blocking = [i for i in issues if i['severity'] == 'P0']
    if html and not dom:
        blocking.append({'metric': 'DOM_UNVERIFIED'})
    if dom and any(t['x'] < -1 or t['y'] < -1 or t['x']+t['w'] > dom['w']+1 or t['y']+t['h'] > dom['h']+1 for t in dom['texts']):
        blocking.append({'metric': 'TEXT_CLIPPED'})
    emit({"ok": True, "pass": not blocking, "blocking": blocking, "cmd": "check_design", "file": png, "dom": bool(dom),
          "score": score, "metrics": M, "issues": issues})
    return 0


if __name__ == "__main__":
    sys.exit(main())
