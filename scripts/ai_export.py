"""矢量批量交付：默认 SVG + PDF，重复 --source 生成多画板 AI。"""
import argparse
from contextlib import ExitStack
import math
import os
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export
from export import delivery

FORMATS = ('SVG', 'PDF', 'EPS', 'AI', 'PPTX')


def _board(source, dst, width, height, scale, transparent, index):
    args = export.parser().parse_args(['--source', source, '--output', str(dst), '--timeout', '600'])
    args.width, args.height = width or None, height or None
    args.scale, args.transparent = scale, transparent
    delivery.normalize(args)
    if not Path(args.source).is_file() or Path(args.source).suffix.lower() not in ('.html', '.htm'):
        raise ValueError('INVALID_SOURCE')
    args.page_index = index
    return args


def _compare(reference, output, threshold):
    cmd = [sys.executable, '-I', '-B', str(Path(__file__).with_name('ai_fidelity.py')),
           '--reference', reference, '--ai', str(output), '--min-score', str(threshold)]
    r = export.run_tree(cmd, timeout=300)
    return dict(min=threshold, returncode=-1 if r.timed_out else r.returncode, output=r.stdout.strip()[-2000:])


def batch(sources, outdir, formats, *, width=0, height=0, scale=1, transparent=False, reference='', similarity=97.0, vector=None):
    result = dict(made=[], failed=[], sources=sources, artboards=len(sources), results={})
    if not formats or not set(formats).issubset(FORMATS):
        return export.failure('BAD_FORMAT', **result)
    if len(sources) > 1 and formats != ['AI']:
        return export.failure('MULTI_SOURCE_REQUIRES_AI', **result)
    proofs = [fmt for fmt in formats if fmt in ('PDF', 'AI')]
    if reference and (not proofs or not math.isfinite(similarity) or not 0 <= similarity <= 100):
        return export.failure('INVALID_REFERENCE_OPTIONS', **result)
    first = Path(sources[0]).absolute()
    base = 'poster' if first.is_dir() else first.stem
    folder = Path(outdir) if outdir else (first if first.is_dir() else first.parent) / 'export'
    pending = {}
    try:
        cli = export.find_kiln()
        if not cli:
            return export.failure('KILN_UNAVAILABLE', **result)
        with ExitStack() as stages:
            for fmt in formats:
                dst = folder.absolute() / f'{base}.{fmt.lower()}'
                if dst.is_symlink() or (dst.exists() and not dst.is_file()):
                    return export.failure('INVALID_OUTPUT_PATH', **result)
                boards = [_board(s, dst, width, height, scale, transparent, i) for i, s in enumerate(sources)]
                stage, tmp = export._temporary_output_path(dst)
                stages.enter_context(stage)
                for board in boards:
                    board.output = tmp
                if fmt in ('PDF','AI'):
                    boards[0].vector = vector
                boards[0].extra_boards = boards[1:]
                info = result['results'][fmt] = export.render(boards[0], cli)
                if not info['pass']:
                    result['failed'].append(fmt)
                    if info.get('ok') and not reference:
                        preview = dst.with_name(f'{base}.unverified-{uuid.uuid4().hex}{dst.suffix}')
                        os.replace(tmp, preview)
                        info['path'] = str(preview)
                    continue
                pending[fmt] = (tmp, dst)

            # 指定参考图时，同批的其他格式也必须等对照通过才能发布。
            if reference:
                if result['failed']:
                    return export.failure('BATCH_INCOMPLETE', **result)
                for fmt in proofs:
                    check = _compare(reference, pending[fmt][0], similarity)
                    result['similarity'] = result['results'][fmt]['similarity'] = check
                    if check['returncode'] != 0:
                        result['failed'].append(fmt)
                        return export.failure('REFERENCE_MISMATCH', **result)
            for fmt, (tmp, dst) in pending.items():
                os.replace(tmp, dst)
                result['made'].append(str(dst))
                print(f'[OK] {fmt}: {dst}', file=sys.stderr)
    except (ValueError, TypeError, OverflowError) as exc:
        return export.failure('INVALID_PARAMETERS', detail=str(exc)[:150], **result)
    except OSError as exc:
        return export.failure('OUTPUT_IO', detail=str(exc)[:150], **result)
    if result['failed']:
        return export.failure('BATCH_INCOMPLETE', **result)
    return dict(result, ok=True, blocking=[], **{'pass': True})


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf8')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', nargs='?', help='项目目录 / HTML 文件')
    p.add_argument('--source', dest='source_flags', action='append', default=[], help='重复指定多画板 AI 的各页')
    p.add_argument('--outdir', default='', help='默认输出到项目的 export 目录')
    for fmt in FORMATS:
        p.add_argument('--' + fmt.lower(), action='store_true')
    p.add_argument('--width', type=int, default=0)
    p.add_argument('--height', type=int, default=0, help='统一画板高度；省略时使用工程声明或自动测量')
    p.add_argument('--vector',choices=['dom','dom-v2'],help='指定 PDF/AI 矢量路线')
    p.add_argument('--transparent', action='store_true')
    p.add_argument('--reference', default='', help='与 PDF/AI 第一页同尺寸的参考 PNG')
    p.add_argument('--similarity', type=float, default=97.0)
    args = p.parse_args()
    sources = ([args.source] if args.source else []) + args.source_flags
    if not sources:
        p.error('必须提供项目目录、HTML 或 --source')
    fmts = [fmt for fmt in FORMATS if getattr(args, fmt.lower())] or ['SVG', 'PDF']
    result = batch(sources, args.outdir, fmts, width=args.width, height=args.height, transparent=args.transparent,
                   reference=args.reference, similarity=args.similarity, vector=args.vector)
    export.emit(result)
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
