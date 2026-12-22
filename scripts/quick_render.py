#!/usr/bin/env python3
"""artboard V2.2.4 极速高清渲染 + 同页 DOM 溢出检测合体工具。

单次浏览器启动同时完成：
  1. 完整加载本地静态目录（支持相对路径图片/SVG/本地 @font-face 字体）；
  2. 同页执行机械 DOM 溢出检测（元素越出画布或文字被裁断）；
  3. 以 2× 高清分辨率导出 PNG/JPG 成品图至 --output；
  4. 可选 --preview <path> 输出 1× 轻量审片图（供快速目检），长图不切碎片。

用法:
  python scripts/quick_render.py --source draft/src/index.html --output output/poster.png --width 1080 --height 1440 --scale 2
"""
from __future__ import annotations

import argparse
import http.server
import json
import os
import socket
import sys
import threading
import time
import urllib.parse
from functools import partial
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
from _runtime import tool  # noqa: E402
import _artifact_registry as artifact_registry  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        return


def _serve(directory: str) -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = partial(_QuietHandler, directory=directory)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{port}"


OVERFLOW_JS = r"""
({W, H, tol}) => {
  const issues = [];
  const physicsAlerts = [];
  const orphanRisks = [];
  const fauxBoldAlerts = [];
  const exemptions = [];
  const failedFonts = [];
  const root = document.querySelector('.poster, .canvas, .longform, .stage, main') || document.body;
  const rRect = root.getBoundingClientRect();
  const maxX = Math.max(W, rRect.right);
  const maxY = Math.max(H, rRect.bottom);
  const textRects = [];

  // Collect @font-face families that only declare a single non-variable regular weight (400)
  const faceWeights = {};
  for (const sheet of Array.from(document.styleSheets || [])) {
    try {
      for (const rule of Array.from(sheet.cssRules || [])) {
        if (rule.type === CSSRule.FONT_FACE_RULE) {
          const fam = (rule.style.fontFamily || '').replace(/['"]/g, '').trim().toLowerCase();
          const fw = (rule.style.fontWeight || '400').trim();
          const src = (rule.style.src || '').toLowerCase();
          if (!fam) continue;
          if (!faceWeights[fam]) faceWeights[fam] = { weights: new Set(), isVF: false };
          if (/\s/.test(fw) || src.includes('-vf')) faceWeights[fam].isVF = true;
          else faceWeights[fam].weights.add(parseInt(fw, 10) || 400);
        }
      }
    } catch (e) {}
  }
  const singleRegularFams = new Set();
  for (const [fam, info] of Object.entries(faceWeights)) {
    if (!info.isVF && info.weights.size === 1 && info.weights.has(400)) {
      singleRegularFams.add(fam);
    }
  }

  const nodes = document.querySelectorAll('h1,h2,h3,h4,p,span,li,div,a,section,article,b,strong');
  for (const el of nodes) {
    if (el.dataset && (el.dataset.allowOverflow !== undefined || el.dataset.allowBleed !== undefined)) {
      exemptions.push({kind: 'overflow', tag: el.tagName.toLowerCase(),
                       cls: (el.className && typeof el.className === 'string') ? el.className.slice(0, 40) : '',
                       text: (el.innerText || '').trim().slice(0, 36),
                       attr: el.dataset.allowOverflow !== undefined ? 'data-allow-overflow' : 'data-allow-bleed'});
      continue;
    }
    const st = getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) continue;
    const text = (el.innerText || '').trim();
    if (!text) continue;
    const hasChildTextBlock = Array.from(el.children).some(c => (c.innerText || '').trim().length > 0 && getComputedStyle(c).display !== 'inline');
    if (hasChildTextBlock) continue;
    const rect = el.getBoundingClientRect();
    if (rect.width < 1 || rect.height < 1) continue;

    // Detect browser-synthesized faux-bold (causes ugly offset/thick blurry strokes on CJK display/kai fonts!)
    const fwNum = parseInt(st.fontWeight, 10) || 400;
    const synthWeight = st.fontSynthesisWeight || st.fontSynthesis || 'auto';
    const primaryFam = (st.fontFamily || '').split(',')[0].replace(/['"]/g, '').trim().toLowerCase();
    const looksSingleRegular = singleRegularFams.has(primaryFam) || /wenkai|dongfang|daoli|smiley|kuaile|maicai|trochut|rozha|frijole|chewy|ranchers|sigmar/i.test(primaryFam);
    if (fwNum >= 600 && looksSingleRegular && synthWeight !== 'none' && fauxBoldAlerts.length < 6) {
      fauxBoldAlerts.push({
        tag: el.tagName.toLowerCase(),
        font: primaryFam,
        font_weight: fwNum,
        text: text.slice(0, 24),
        hint: '致命排版缺陷（浏览器伪粗体/笔画发厚糊边）：单字重字体被设为 bold/≥600 且未禁用 font-synthesis！请在根容器加 font-synthesis: none; 并将该元素改为 font-weight: 400'
      });
    }

    textRects.push({el, rect, text, fs: parseFloat(st.fontSize) || 16});

    if (rect.right > maxX + tol || rect.bottom > maxY + tol || rect.left < -tol || rect.top < -tol) {
      issues.push({
        kind: 'canvas-clip',
        tag: el.tagName.toLowerCase(),
        cls: (el.className && typeof el.className === 'string') ? el.className.slice(0, 40) : '',
        text: text.slice(0, 36),
        rect: [Math.round(rect.left), Math.round(rect.top), Math.round(rect.right), Math.round(rect.bottom)]
      });
    } else if ((st.overflowX === 'hidden' || st.overflowY === 'hidden') && (el.scrollWidth > el.clientWidth + tol + 2 || el.scrollHeight > el.clientHeight + tol + 2)) {
      issues.push({
        kind: 'box-clip',
        tag: el.tagName.toLowerCase(),
        cls: (el.className && typeof el.className === 'string') ? el.className.slice(0, 40) : '',
        text: text.slice(0, 36),
        scroll: [el.scrollWidth, el.scrollHeight],
        client: [el.clientWidth, el.clientHeight]
      });
    } else {
      // Catch text spilling outside fixed-size badges/stamps/boxes even without overflow:hidden
      const bg = st.backgroundColor || '';
      const hasBox = (bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') || parseFloat(st.borderWidth) > 0;
      if (hasBox && rect.width <= 320 && rect.height <= 320 && (el.scrollHeight > el.clientHeight + 4 || el.scrollWidth > el.clientWidth + 4)) {
        issues.push({
          kind: 'badge-overflow',
          tag: el.tagName.toLowerCase(),
          cls: (el.className && typeof el.className === 'string') ? el.className.slice(0, 40) : '',
          text: text.slice(0, 24),
          scroll: [el.scrollWidth, el.scrollHeight],
          client: [el.clientWidth, el.clientHeight],
          hint: '印章/徽章/标签文字溢出框外！请改用自动撑开 padding 或缩小字号，严禁固定小高度导致文字掉出框外'
        });
      }
    }

    // Detect narrow CJK column wrapping / orphan risk (e.g., 3-col cramped lineup)
    const cjkCount = (text.match(/[\u4e00-\u9fff]/g) || []).length;
    const lh = parseFloat(st.lineHeight) || (parseFloat(st.fontSize) * 1.4);
    const estLines = lh > 0 ? Math.round(rect.height / lh) : 1;
    if (cjkCount >= 11 && rect.width < W * 0.33 && estLines >= 2 && orphanRisks.length < 6) {
      orphanRisks.push({
        text: text.slice(0, 32),
        width: Math.round(rect.width),
        est_lines: estLines,
        hint: '窄栏折行易出孤文寡字，建议改用宽幅单列竖排提升阅读体验'
      });
    }
    if (issues.length >= 12) break;
  }

  // Detect background section seams (major horizontal color OR gradient bands)
  const seamYs = [];
  for (const sec of document.querySelectorAll('section, div, header, footer')) {
    const sr = sec.getBoundingClientRect();
    const stSec = getComputedStyle(sec);
    const bg = stSec.backgroundColor || '';
    const bgi = stSec.backgroundImage || 'none';
    const hasBg = (bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') || (bgi && bgi !== 'none');
    if (sr.width >= W * 0.85 && sr.height >= 120 && sr.height < H * 0.88 && hasBg) {
      if (sr.top > 80 && sr.top < H - 80) seamYs.push(Math.round(sr.top));
      if (sr.bottom > 80 && sr.bottom < H - 80) seamYs.push(Math.round(sr.bottom));
    }
  }
  const uniqueSeams = Array.from(new Set(seamYs));

  // Check unloaded images + foreground subject physics (clipping, text collision, seam straddling)
  const brokenImgs = [];
  for (const img of document.querySelectorAll('img')) {
    const src = img.getAttribute('src') || '(no src)';
    if (!img.complete || img.naturalWidth === 0) {
      brokenImgs.push(src);
      continue;
    }
    const st = getComputedStyle(img);
    if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) < 0.15) continue;
    const ir = img.getBoundingClientRect();
    // Skip full-bleed / large ambient backdrop photos, tiny icons/logos, and QR codes
    const areaRatio = (ir.width * ir.height) / Math.max(1, W * H);
    const isBackdrop = (ir.width >= W * 0.85 && ir.height >= H * 0.45) || (areaRatio > 0.42 && /\.jpe?g$/i.test(src));
    const isSmall = ir.width < 180 || ir.height < 180;
    const isQrOrLogo = /qr|logo|icon|grain|noise|paper|orb|halo|ring|spark|decor|frame|sticker|chibi|prop|badge|gem|crystal|title|seal|ribbon/i.test(src + ' ' + (img.className || ''));
    const isDecorative = st.pointerEvents === 'none';
    if (isBackdrop || isSmall || isQrOrLogo || isDecorative) continue;

    // 1. Subject hard-clipped off canvas edge
    const allowEdgeCrop = img.dataset && (img.dataset.allowEdgeCrop !== undefined || img.dataset.allowBleed !== undefined);
    if (allowEdgeCrop) {
      exemptions.push({kind: 'edge-clip', src: src.slice(-40),
                       attr: img.dataset.allowEdgeCrop !== undefined ? 'data-allow-edge-crop' : 'data-allow-bleed'});
    } else {
      const clipRight = Math.round(ir.right - W);
      const clipLeft = Math.round(-ir.left);
      if (clipRight > 48 || clipLeft > 48) {
        physicsAlerts.push({
          kind: 'subject-edge-clip',
          src: src.slice(-40),
          clip_px: Math.max(clipRight, clipLeft),
          hint: '独立主体图超出画布边缘被硬切，请缩小或内移保留呼吸空间'
        });
      }
    }

    // 2. Subject base protruding far past a dark/light horizontal seam (floating overhang)
    // Note: base bottom resting flush ON the seam (within 20px) is valid plinth grounding!
    const baseTop = ir.bottom - ir.height * 0.28;
    for (const sy of uniqueSeams) {
      if (sy > baseTop + 8 && sy < ir.bottom - 24) {
        physicsAlerts.push({
          kind: 'subject-seam-straddle',
          src: src.slice(-40),
          seam_y: sy,
          img_bottom: Math.round(ir.bottom),
          hint: '致命穿帮预警：主体底座悬垂突出跨越明暗分界线超过 24px！请让底座底边精准平齐于展台分界线，勿悬空突入下方区域，也勿画局部黑拱门块硬垫'
        });
        break;
      }
    }

    // 3. Foreground subject colliding with body text
    const allowOverlap = img.dataset && (img.dataset.allowOverlap !== undefined || img.dataset.allowBleed !== undefined);
    if (allowOverlap) {
      exemptions.push({kind: 'overlap', src: src.slice(-40),
                       attr: img.dataset.allowOverlap !== undefined ? 'data-allow-overlap' : 'data-allow-bleed'});
    } else {
      for (const tr of textRects) {
        if (tr.fs >= 44) continue; // Allow large display title artistic interlock
        const ix = Math.max(0, Math.min(ir.right, tr.rect.right) - Math.max(ir.left, tr.rect.left));
        const iy = Math.max(0, Math.min(ir.bottom, tr.rect.bottom) - Math.max(ir.top, tr.rect.top));
        const textArea = Math.max(1, tr.rect.width * tr.rect.height);
        // Require meaningful text-box occlusion (>=18% of text area and >180px²) to avoid false alarms on RGBA transparent corners
        if (ix * iy > 180 && (ix * iy) / textArea >= 0.18) {
          physicsAlerts.push({
            kind: 'img-text-overlap',
            src: src.slice(-40),
            text: tr.text.slice(0, 28),
            hint: '前景主体与正文区域发生明显重叠，请检查避让或隔离带宽度（若为故意透叠请加 data-allow-overlap）'
          });
          break;
        }
      }
    }
  }

  // Missing font detection: declared @font-face that failed to load is a hard defect.
  try {
    if (document.fonts && document.fonts.forEach) {
      document.fonts.forEach(f => {
        if (f.status === 'error' && failedFonts.length < 8) {
          failedFonts.push({family: f.family, weight: f.weight || '', style: f.style || '', status: f.status});
        }
      });
    }
  } catch (e) {}

  return {
    issues,
    brokenImgs,
    physicsAlerts,
    orphanRisks,
    fauxBoldAlerts,
    failedFonts,
    exemptions,
    bodyScroll: [document.documentElement.scrollWidth, document.documentElement.scrollHeight]
  };
}
"""


def _resolve_html(source: str) -> Path | None:
    p = Path(source).resolve()
    if p.is_file():
        return p
    for rel in ("src/index.html", "index.html"):
        cand = p / rel
        if cand.is_file():
            return cand
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="artboard V2.2.4 极速高清渲染 + 同页溢出检查")
    ap.add_argument("--source", required=True, help="HTML 文件或项目目录")
    ap.add_argument("--output", required=True, help="输出 PNG/JPG 路径")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1440)
    ap.add_argument("--scale", type=int, default=2, choices=[1, 2, 3, 4])
    ap.add_argument("--jpeg-quality", type=int, default=92)
    ap.add_argument("--transparent", action="store_true")
    ap.add_argument("--tol", type=int, default=4, help="溢出容差 px")
    ap.add_argument("--preview", default="", help="可选：另存 1× 轻量预览图（供快速审片）")
    ap.add_argument("--approve", action="store_true",
                    help="人工确认通过（仅在 quality_pass 时晋升 approved，绝不可豁免硬伤）")
    ap.add_argument("--registry", default="", help="显式成品登记表路径（默认仅新工程自动登记）")
    args = ap.parse_args()

    t0 = time.time()
    html_path = _resolve_html(args.source)
    if not html_path:
        print(json.dumps({"ok": False, "error": "NO_INDEX_HTML", "source": args.source}, ensure_ascii=False))
        return 2

    browser_exe = tool("chromium")
    if not browser_exe:
        print(json.dumps({"ok": False, "error": "NO_BROWSER", "hint": "未找到本地 Edge/Chrome"}, ensure_ascii=False))
        return 2

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        print(json.dumps({"ok": False, "error": "NO_PLAYWRIGHT", "detail": str(exc)}, ensure_ascii=False))
        return 3

    # Serve parent of project if html is in src/, so relative ../assets/ works seamlessly too
    serve_root = html_path.parent
    if serve_root.name.lower() == "src" and serve_root.parent.is_dir():
        serve_root = serve_root.parent
    rel_url = html_path.relative_to(serve_root).as_posix()

    srv, base_url = _serve(str(serve_root))
    url = f"{base_url}/{urllib.parse.quote(rel_url)}"

    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    is_jpg = out_path.suffix.lower() in (".jpg", ".jpeg")

    launch_kwargs = {
        "headless": True,
        "args": [
            "--disable-gpu-sandbox",
            "--font-render-hinting=none",
            "--enable-font-antialiasing",
            "--disable-lcd-text",
        ],
    }
    if os.path.isfile(browser_exe):
        launch_kwargs["executable_path"] = browser_exe
    else:
        launch_kwargs["channel"] = browser_exe

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(**launch_kwargs)
            ctx = browser.new_context(
                viewport={"width": args.width, "height": max(100, args.height)},
                device_scale_factor=args.scale,
            )
            page = ctx.new_page()
            page.goto(url, wait_until="networkidle", timeout=30000)
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            page.wait_for_timeout(180)

            check = page.evaluate(OVERFLOW_JS, {"W": args.width, "H": args.height, "tol": args.tol})
            shot_kwargs = {
                "path": str(out_path),
                "clip": {"x": 0, "y": 0, "width": args.width, "height": args.height},
                "omit_background": bool(args.transparent and not is_jpg),
                "type": "jpeg" if is_jpg else "png",
            }
            if is_jpg:
                shot_kwargs["quality"] = args.jpeg_quality
            page.screenshot(**shot_kwargs)
            browser.close()
    finally:
        srv.shutdown()

    issues = check.get("issues") or []
    broken = check.get("brokenImgs") or []
    physics = check.get("physicsAlerts") or []
    orphans = check.get("orphanRisks") or []
    faux = check.get("fauxBoldAlerts") or []
    failed_fonts = check.get("failedFonts") or []
    exemptions = check.get("exemptions") or []

    expected_size = (args.width * args.scale, args.height * args.scale)
    try:
        from PIL import Image
        with Image.open(out_path) as im:
            im.load()
            actual_format = im.format
            actual_size = im.size
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": "INVALID_OUTPUT",
                          "detail": str(exc)[:200], "path": str(out_path)}, ensure_ascii=False))
        return 1

    hard_defects = []
    blocking = []
    if broken:
        hard_defects.append({"kind": "broken_images", "items": broken})
        blocking.append("BROKEN_IMAGE")
    if issues:
        hard_defects.append({"kind": "overflow", "items": issues})
        blocking.append("OVERFLOW")
    if failed_fonts:
        hard_defects.append({"kind": "missing_font", "items": failed_fonts})
        blocking.append("MISSING_FONT")
    if faux:
        hard_defects.append({"kind": "faux_bold", "items": faux})
        blocking.append("FAUX_BOLD")
    if physics:
        hard_defects.append({"kind": "physics_alerts", "items": physics})
        blocking.append("PHYSICS_ALERT")
    if tuple(actual_size) != expected_size or actual_format not in ("PNG", "JPEG"):
        hard_defects.append({"kind": "output_mismatch",
                             "detail": f"decoded={actual_format}:{actual_size} expected={expected_size}"})
        blocking.append("OUTPUT_MISMATCH")
    quality_pass = not hard_defects
    approved = bool(getattr(args, "approve", False)) and quality_pass
    verification_status = ("approved" if approved
                           else "quality_pass" if quality_pass else "rendered")
    gate_warnings = []
    if orphans:
        gate_warnings.append({"kind": "orphan_risks", "items": orphans})
    delivery_gate = {
        "rendered": True,
        "quality_pass": quality_pass,
        "approved": approved,
        "verification_status": verification_status,
        "blocking": blocking,
        "hard_defects": hard_defects,
        "warnings": gate_warnings,
        "exemptions": exemptions,
        "checked": ["broken_images", "overflow", "missing_font", "faux_bold",
                    "physics_alerts", "output_decode"],
    }

    preview_path = ""
    if args.preview:
        pv = Path(args.preview).resolve()
        pv.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(out_path) as im:
            im.resize((args.width, args.height), Image.Resampling.LANCZOS).save(pv)
        preview_path = str(pv)

    project_root = html_path.parent.parent if html_path.parent.name.lower() == "src" else html_path.parent
    try:
        entry_html = html_path.relative_to(project_root).as_posix()
    except ValueError:
        entry_html = html_path.name
    try:
        registry_record = artifact_registry.try_record_artifact(
            project_root, out_path, role=("final" if quality_pass else "preview"),
            purpose="derived", verification_status=verification_status,
            registry_path=getattr(args, "registry", "") or None, entry_html=entry_html)
    except Exception as exc:  # noqa: BLE001
        registry_record = {"recorded": False, "reason": f"{type(exc).__name__}:{exc}"}

    ms = int((time.time() - t0) * 1000)
    res = {
        "ok": True,
        "path": str(out_path),
        "css_size": [args.width, args.height],
        "pixel_size": [args.width * args.scale, args.height * args.scale],
        "scale": args.scale,
        "overflow_count": len(issues),
        "overflows": issues,
        "broken_images": broken,
        "physics_alerts": physics,
        "orphan_risks": orphans,
        "faux_bold_alerts": faux,
        "failed_fonts": failed_fonts,
        "exemptions": exemptions,
        "rendered": True,
        "quality_pass": quality_pass,
        "approved": approved,
        "pass": quality_pass,
        "verification_status": verification_status,
        "delivery_gate": delivery_gate,
        "registry": registry_record,
        "decoded": {"format": actual_format, "size": list(actual_size)},
        "visual_audit_checklist": [
            "字形锐利无伪粗：确认根容器已设 font-synthesis:none，单字重楷体/展示体笔画纤细清晰绝无路径偏移般发厚糊边？",
            "主体物理落位与材质衔接：产品底座是否稳落无穿帮？手撕纸边/暗亮过渡是否严丝合缝无双层残缝？",
            "核心转化与耐看度：价格与二维码是否聚焦突出？长图/复古题材是否具备手账邮戳/徽章/纹饰巧思而绝不干白单薄？",
            "无溢出与干净收口：文字与 SVG Logo 均无裁切，无假网址、无重复车轱辘文案？"
        ],
        "preview": preview_path,
        "ms": ms,
    }
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
