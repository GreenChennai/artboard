"""九格式导出回归验收；支持与基线脚本和引擎做同输入对照。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import _delivery as delivery
from _runtime import tool


def poster(path,fmt):
    import numpy as np
    data=delivery.validate_output(path,fmt,1080,1440,1)
    gray=np.asarray(delivery.frame_image(path,fmt).convert('L'))
    # 仅用于固定白底样本，不能把该阈值用于任意商业稿件。
    regions={}
    for name,a,b,threshold in [('headline',142,405,15000),('body',448,551,5000),('footer',1335,1375,500)]:
        regions[name]=int((gray[a:b,70:1020]<170).sum())
        if regions[name]<threshold: raise ValueError('MISSING_'+name)
    return dict(data,ink=regions)


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def motion(path,fmt):
    import numpy as np
    w,h,n,dur=(640,400,30,3) if fmt=='GIF' else (640,360,90,6)
    data=delivery.validate_output(path,fmt,w,h,1)
    if data['frames']!=n or abs(data['duration']-dur)>.05: raise ValueError('BAD_TIMING')
    frames=[np.array(delivery.frame_image(path,fmt,i),float) for i in (0,n//2,n-1)]
    differences=[round(float(abs(f-frames[0]).mean()),3) for f in frames[1:]]
    if min(differences)<.2 or min(f.std() for f in frames)<5: raise ValueError('BLANK_OR_FROZEN')
    return dict(data,delta=differences)


def attempt(folder,fmt,script,exe,old=False):
    dst=folder/('out.'+fmt.lower())
    src=ROOT/'docs/samples/slop-good/clean-poster.html'
    opts=['--width','1080','--height','1440','--scale','1']
    if fmt in ('GIF','MP4'):
        src=ROOT/'docs/samples/v22'/('loop' if fmt=='GIF' else 'scene')
        opts=['--render','screenshot'] if fmt=='MP4' else []
    cmd=[sys.executable,'-I','-B',str(script),'--source',str(src),'--output',str(dst),'--format',fmt,'--timeout','180',*opts]
    env=dict(delivery.engine_env(),ARTBOARD_KILN_CLI=str(exe))
    start=time.perf_counter()
    r=subprocess.run(cmd,cwd=ROOT,env=env,capture_output=True,timeout=300)
    seconds=round(time.perf_counter()-start,3)
    try: data=json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError,IndexError): data={'error':'BAD_PROTOCOL'}
    row={k:data[k] for k in ('engine','error','detail','content','warnings','degraded','degraded_artboard','sampling','blocking') if k in data}
    passed=r.returncode==0 and data.get('ok') is True and (old or data.get('pass') is True)
    previews=list(folder.glob('*.unverified-*.'+fmt.lower()))
    if not dst.exists() and len(previews)==1: dst=previews[0];passed=False
    if dst.is_file():
        row['file']=dst.name
        try:
            if fmt in ('PNG','JPG','PDF','AI') or (fmt=='EPS' and passed): info=poster(dst,fmt)
            elif fmt in ('GIF','MP4'): info=motion(dst,fmt)
            else: info=delivery.validate_output(dst,fmt,1080,1440,1)
            if '_text' in info: row['text_length']=len(info.pop('_text'))
            row.update(info);row['structure']=True
        except Exception as e:
            passed=False;row['rejected']=str(e)[:90]
    else: passed=False
    row.update(seconds=seconds,passed=passed,format=fmt,exit_code=r.returncode,
               execution_ok=data.get('ok') is True,delivery_pass=data.get('pass'),encoder=data.get('encoder'))
    print(folder.name,fmt,passed,seconds,row.get('rejected') or row.get('error') or row.get('content'),flush=True)
    return row


def compare_nine(dest,builds,result):
    from PIL import Image, ImageChops, ImageStat
    samples=ROOT/'docs/samples/v22/print'
    for layout in ('cover','split','type'):
        for w,h in ((1080,1080),(1080,1440),(1920,1080)):
            name=f'{layout}-{w}x{h}'
            project=samples/name
            with Image.open(project/'preview.png') as preview:
                ref=preview.convert('RGB')
            if ref.size!=(w,h): raise ValueError('BAD_PREVIEW_SIZE')
            row=result['cases'][name]={}
            tables=[]
            for key,script,binary in builds:
                output=dest/f'{key}-{name}.jpg'
                cmd=[sys.executable,'-I','-B',str(script),'--source',str(project/'src/index.html'),
                     '--width',str(w),'--height',str(h),'--scale','1','--format','JPG','--output',str(output),'--timeout','180']
                r=subprocess.run(cmd,cwd=ROOT,env=dict(delivery.engine_env(),ARTBOARD_KILN_CLI=str(binary)),capture_output=True,timeout=300)
                data=json.loads(r.stdout.strip().splitlines()[-1])
                if r.returncode or data.get('ok') is not True or (key=='new' and data.get('pass') is not True):
                    raise ValueError(f'{name} {key}: '+str(data.get('error') or data.get('blocking')))
                delivery.validate_output(output,'JPG',w,h,1)
                with Image.open(output) as jpg:
                    tables.append(jpg.quantization)
                    diff=ImageChops.difference(jpg.convert('RGB'),ref)
                    row[key]=sum(ImageStat.Stat(diff).mean)/3
            row['same_quantization']=tables[0]==tables[1]
            print(name,row,flush=True)
    medians=result['medians']={k:median(r[k] for r in result['cases'].values()) for k in ('old','new')}
    result['reduction']=1-medians['new']/medians['old'] if medians['old'] else None
    (dest/'results.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(medians,result['reduction'])
    return 0


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--nine-only',action='store_true',help='只测同一简报的九版 JPEG 全图误差，需要旧工作区及引擎')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--candidate',type=Path,default=ROOT/'.build/candidate/Kiln-artboard-2.2.0-rc4.exe')
    p.add_argument('--baseline',type=Path,help='仅接受可信的本机 2.1 工作区')
    p.add_argument('--old-kiln',type=Path)
    a=p.parse_args()
    if a.nine_only and not a.baseline: p.error('--nine-only 需要 --baseline 与 --old-kiln')
    dest=a.out.absolute();exe=a.candidate.resolve(strict=True)
    if a.baseline and not a.old_kiln: p.error('对照需要 --old-kiln')
    dest.mkdir(parents=True,exist_ok=True)
    if any(dest.iterdir()): p.error('需要空目录')
    builds=[('new',ROOT/'scripts/export.py',exe)]
    if a.baseline: builds.insert(0,('old',a.baseline.resolve()/'scripts/export.py',a.old_kiln.resolve(strict=True)))
    result={'hashes':{k:dict(script=fingerprint(s),engine=fingerprint(e)) for k,s,e in builds},'cases':{},'medians':{}}
    if a.nine_only: return compare_nine(dest,builds,result)
    for fmt in delivery.FORMATS:
        repeat=3 if fmt in ('PNG','JPG') else 1
        for i in range(repeat):
            for key,script,binary in builds:
                if key=='old' and repeat==1: continue
                label=key+'-'+fmt
                folder=dest/f'{label}-{i+1}';folder.mkdir()
                runs=result['cases'].setdefault(label,[])
                runs.append(attempt(folder,fmt,script,binary,key=='old'))
                if repeat==3 and len(runs)==3: result['medians'][label]=median(x['seconds'] for x in runs)
                (dest/'results.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8')
    failed=[key for key,rows in result['cases'].items() if key.startswith('new-') and not all(r['passed'] for r in rows)]
    print(json.dumps(dict(ok=not failed,failed=failed,medians=result['medians'])))
    return int(bool(failed))


if __name__=='__main__': sys.exit(main())
