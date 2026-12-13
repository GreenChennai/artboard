"""投放到项目 src：双击重导当前 HTML。脱离技能只生成独立草稿。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid


def main():
    if '--help' in sys.argv or '-h' in sys.argv:
        print(__doc__); return 0
    here=Path(__file__).resolve().parent
    if here.name=='scripts' and (here/'preflight.py').exists(): return 2
    config=here.parent/'project.json'
    meta=json.loads(config.read_text(encoding='utf-8-sig')) if config.is_file() else {}
    # 技能位置由投放器写入，绝不从工程声明导入 Python。
    root=os.environ.get('ARTBOARD_HOME') or '__ARTBOARD_HOME__'
    shared=Path(root)/'scripts/export.py'
    linked=shared.is_absolute() and shared.is_file()
    kiln=os.environ.get('ARTBOARD_KILN_CLI')
    if not linked and not (kiln and Path(kiln).is_absolute() and Path(kiln).is_file()):
        print('请将 ARTBOARD_HOME 或 ARTBOARD_KILN_CLI 设为可信绝对路径'); return 2
    dst=here/'导出'
    if dst.resolve()!=dst or dst.is_symlink(): return 2
    dst.mkdir(exist_ok=True)
    failed=0
    files=[f for f in here.iterdir() if f.suffix.lower() in ('.html','.htm') and not f.name.startswith('导出')]
    for src in files:
        text=src.read_text(encoding='utf-8-sig')
        formats=['PNG','PDF']
        if meta.get('duration') or any(k in text for k in ('@keyframes','artboard-clock.js','__ab.seek')): formats+=['GIF','MP4']
        for fmt in formats:
            out=dst/(src.stem+'.'+fmt.lower())
            extra=['--source',str(src),'--format',fmt,'--scale',str(meta.get('scale',2)),'--width',str(meta.get('width',1080))]
            if meta.get('height'): extra+=['--height',str(meta['height'])]
            if fmt in ('GIF','MP4'):
                extra+=['--fps',str(meta.get('fps',25 if fmt=='GIF' else 30)),'--duration',str(meta.get('duration',9 if meta.get('scene_card') else 6))]
                if meta.get('sampling'): extra+=['--sampling',meta['sampling']]
            if linked:
                if fmt=='PNG' and meta.get('print'): extra+=['--cmyk']
                result=subprocess.run([sys.executable,'-I',str(shared),*extra,'--output',str(out)])
                failed+=bool(result.returncode)
            else:
                with tempfile.TemporaryDirectory(dir=dst) as stage:
                    tmp=Path(stage)/out.name
                    r=subprocess.run([kiln,'export',*extra,'--output',str(tmp)],timeout=900)
                    if not r.returncode and tmp.is_file() and tmp.stat().st_size:
                        preview=out.with_name(out.stem+'.unverified-'+uuid.uuid4().hex+out.suffix)
                        os.replace(tmp,preview); print('脱离技能，仅预览：',preview)
                    failed+=1
    return int(not files or failed>0)


if __name__=='__main__': sys.exit(main())
