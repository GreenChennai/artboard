"""PNG ↔ 可编辑 AI/PDF 相似度门禁。

AI 是 PDF 兼容流，使用 pypdfium2 将第一页栅格化后与参考 PNG 按
MAD 评分。默认单页最低 97 分；多画板每次通过 --page 指定一页，参考图必须同尺寸。
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops


def score(reference: Path, ai: Path, page: int = 0) -> tuple[float, float, tuple[int, int]]:
    import pypdfium2 as pdfium

    with Image.open(reference) as image:
        ref = image.convert('RGB')
    with pdfium.PdfDocument(str(ai)) as doc:
        if not 0 <= page < len(doc):
            raise ValueError(f'AI 画板不存在: page={page}, pages={len(doc)}')
        rendered = doc[page].render(scale=1.0).to_pil().convert('RGB')
    if ref.size != rendered.size:
        raise ValueError(f'参考图尺寸不一致: {ref.size} != {rendered.size}')
    diff = ImageChops.difference(ref, rendered)
    hist = diff.histogram()
    mad = sum((i % 256) * n for i, n in enumerate(hist)) / (ref.width * ref.height * 3)
    return 100.0 * (1.0 - mad / 255.0), mad, ref.size


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", required=True, type=Path)
    ap.add_argument("--ai", required=True, type=Path)
    ap.add_argument("--page", type=int, default=0)
    ap.add_argument("--min-score", type=float, default=97.0)
    args = ap.parse_args()
    try:
        s, mad, size = score(args.reference, args.ai, args.page)
    except Exception as exc:
        print(f"[FAIL] AI 相似度无法计算: {exc}")
        return 2
    print(f"AI similarity={s:.2f} mad={mad:.3f} size={size} threshold={args.min_score:.2f}")
    return 0 if s >= args.min_score else 2


if __name__ == "__main__":
    raise SystemExit(main())
