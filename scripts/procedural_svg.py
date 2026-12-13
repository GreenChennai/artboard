"""artboard 程序化 SVG 纹理/装饰生成器(纯 stdlib,--seed 可复现;stdout 单行 JSON)。

  procedural_svg.py <pattern> [--seed 1] [--bg #F6F1E7] [--ink #1F1A17] [--accent #A92B23]
                    [--intensity subtle|hero|accent] [--width 1080] [--height 1440] [--out out.svg]
  procedural_svg.py --list

9 种:东方 ink-mist / mountains / seal-grain;复古 halftone / riso-grain / paper-torn;
     现代 flow-field / topo-contour / bauhaus-geo。产物带 data-kind="procedural"(check_slop 放行)。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys

PATTERNS = {
    "ink-mist": "东方·水墨晕雾", "mountains": "东方·层叠远山", "seal-grain": "东方·印泥颗粒",
    "halftone": "复古·网点", "riso-grain": "复古·孔版颗粒", "paper-torn": "复古·撕纸边",
    "flow-field": "现代·流场线", "topo-contour": "现代·等高线", "bauhaus-geo": "现代·包豪斯几何",
}
ALPHA = {"subtle": 0.12, "accent": 0.35, "hero": 0.8}


def emit(o: dict) -> None:
    print(json.dumps(o, ensure_ascii=False))


def _noise(r: random.Random, n: int):
    """一维平滑噪声:随机控制点 + 余弦插值。"""
    pts = [r.random() for _ in range(n + 2)]
    def f(t: float) -> float:
        x = t * n; i = int(x); u = (1 - math.cos((x - i) * math.pi)) / 2
        return pts[i] * (1 - u) + pts[i + 1] * u
    return f


def build(p: str, r: random.Random, W: int, H: int, ink: str, acc: str, a: float) -> str:
    out = []
    if p == "ink-mist":
        out.append(f'<defs><filter id="b"><feGaussianBlur stdDeviation="{W*0.04:.0f}"/></filter></defs>')
        for _ in range(7):
            out.append(f'<ellipse cx="{r.uniform(0,W):.0f}" cy="{r.uniform(H*.3,H):.0f}" rx="{r.uniform(W*.2,W*.5):.0f}" ry="{r.uniform(H*.05,H*.15):.0f}" fill="{ink}" opacity="{a*r.uniform(.3,1):.3f}" filter="url(#b)"/>')
    elif p == "mountains":
        for k in range(4):
            f = _noise(r, 6); base = H * (0.45 + k * 0.13)
            d = f"M0 {H} " + " ".join(f"L{x} {base - f(x/W)*H*0.18:.0f}" for x in range(0, W + 1, W // 60)) + f" L{W} {H} Z"
            out.append(f'<path d="{d}" fill="{ink}" opacity="{a*(0.4+k*0.2):.3f}"/>')
    elif p in ("seal-grain", "riso-grain"):
        col = acc if p == "seal-grain" else ink
        for _ in range(int(W * H / 900)):
            out.append(f'<circle cx="{r.uniform(0,W):.0f}" cy="{r.uniform(0,H):.0f}" r="{r.uniform(.6,2.2):.1f}" fill="{col}" opacity="{a*r.random():.3f}"/>')
    elif p == "halftone":
        s = 24
        for y in range(0, H, s):
            for x in range(0, W, s):
                t = (x / W + y / H) / 2
                out.append(f'<circle cx="{x}" cy="{y}" r="{s*0.45*t:.1f}" fill="{ink}" opacity="{a:.3f}"/>')
    elif p == "paper-torn":
        y0 = H * r.uniform(.55, .75)
        d = f"M0 {H} L0 {y0:.0f} " + " ".join(f"L{x} {y0 + r.uniform(-14,14):.0f}" for x in range(0, W + 1, 12)) + f" L{W} {H} Z"
        out.append(f'<path d="{d}" fill="{ink}" opacity="{a:.3f}"/>')
    elif p == "flow-field":
        for _ in range(90):
            x, y = r.uniform(0, W), r.uniform(0, H); pts = [f"M{x:.0f} {y:.0f}"]
            for _ in range(40):
                ang = math.sin(x / W * 4 + r.random() * .2) * math.pi + math.cos(y / H * 3) * math.pi
                x += math.cos(ang) * 12; y += math.sin(ang) * 12; pts.append(f"L{x:.0f} {y:.0f}")
            out.append(f'<path d="{" ".join(pts)}" fill="none" stroke="{ink}" stroke-width="1.2" opacity="{a:.3f}"/>')
    elif p == "topo-contour":
        cx, cy = r.uniform(W*.3, W*.7), r.uniform(H*.3, H*.7)
        for k in range(1, 18):
            # 半径扰动用整数谐波叠加:g(t) 以 2π 严格周期,首尾相位连续,闭合无接缝
            hs = [(h, r.uniform(0, 2 * math.pi), r.uniform(.3, 1) / h) for h in (2, 3, 5)]
            norm = sum(w for _, _, w in hs); R = k * min(W, H) * 0.045; N = 144
            g = lambda t: 0.5 + 0.5 * sum(w * math.sin(h * t + ph) for h, ph, w in hs) / norm
            d = " ".join(f"{'M' if i == 0 else 'L'}{cx + math.cos(t)*R*(0.8+0.4*g(t)):.1f} {cy + math.sin(t)*R*(0.8+0.4*g(t)):.1f}"
                         for i, t in enumerate(j * 2 * math.pi / N for j in range(N)))
            out.append(f'<path d="{d} Z" fill="none" stroke="{ink}" stroke-width="1" stroke-linejoin="round" opacity="{a:.3f}"/>')
    elif p == "bauhaus-geo":
        g = 4; cw, ch = W / g, H / g
        for i in range(g):
            for j in range(g):
                x, y = i * cw, j * ch; col = acc if r.random() < .2 else ink; k = r.randint(0, 2)
                if k == 0: out.append(f'<circle cx="{x+cw/2:.0f}" cy="{y+ch/2:.0f}" r="{min(cw,ch)*.4:.0f}" fill="{col}" opacity="{a:.3f}"/>')
                elif k == 1: out.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{cw/2:.0f}" height="{ch:.0f}" fill="{col}" opacity="{a:.3f}"/>')
                else: out.append(f'<polygon points="{x:.0f},{y+ch:.0f} {x+cw:.0f},{y+ch:.0f} {x+cw/2:.0f},{y:.0f}" fill="{col}" opacity="{a:.3f}"/>')
    return "\n".join(out)


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8")
        except Exception: pass
    p = argparse.ArgumentParser(description="artboard 程序化 SVG 纹理")
    p.add_argument("pattern", nargs="?"); p.add_argument("--list", action="store_true")
    p.add_argument("--seed", type=int, default=1); p.add_argument("--bg", default="#F6F1E7")
    p.add_argument("--ink", default="#1F1A17"); p.add_argument("--accent", default="#A92B23")
    p.add_argument("--intensity", choices=list(ALPHA), default="subtle")
    p.add_argument("--width", type=int, default=1080); p.add_argument("--height", type=int, default=1440)
    p.add_argument("--out", default="")
    a = p.parse_args()
    if a.list or not a.pattern:
        emit({"ok": True, "cmd": "list", "patterns": PATTERNS}); return 0
    if a.pattern not in PATTERNS:
        emit({"ok": False, "error": "UNKNOWN_PATTERN", "hint": f"可选 {', '.join(PATTERNS)}"}); return 1
    W, H = a.width, a.height
    body = build(a.pattern, random.Random(a.seed), W, H, a.ink, a.accent, ALPHA[a.intensity])
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="procedural" data-pattern="{a.pattern}" data-seed="{a.seed}" '
           f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" aria-hidden="true">\n<rect width="{W}" height="{H}" fill="{a.bg}"/>\n{body}\n</svg>\n')
    out = a.out or f"{a.pattern}-{a.seed}.svg"
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    open(out, "w", encoding="utf-8").write(svg)
    emit({"ok": True, "cmd": "procedural_svg", "pattern": a.pattern, "seed": a.seed, "intensity": a.intensity,
          "out": out, "bytes": len(svg.encode())}); return 0


if __name__ == "__main__":
    sys.exit(main())
