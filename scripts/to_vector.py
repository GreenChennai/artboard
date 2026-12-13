"""按 --formats 清单批量导出矢量并输出核验结果。"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai_export
import export


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf8')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True, help='项目目录 / HTML 文件')
    p.add_argument('--outdir', required=True, help='输出目录')
    p.add_argument('--formats', default='svg,pdf', help=','.join(ai_export.FORMATS))
    p.add_argument('--scale', type=int, default=1)
    args = p.parse_args()
    formats = list(dict.fromkeys(v.strip().upper() for v in args.formats.split(',') if v.strip()))
    result = ai_export.batch([args.source], args.outdir, formats, scale=args.scale)
    result.update(files=result['made'], count=len(result['made']))
    export.emit(result)
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
