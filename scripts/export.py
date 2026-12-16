"""Artboard 九格式导出：同卷暂存，核验协议、编码、画布和正文，再交付。"""
import argparse
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
import _delivery as delivery
from _proc import run as run_tree
from _runtime import tool

NEED_FLAGS = ('--engine','--height','--vector','--duration')
WEBGPU_ENGINES_BY_FORMAT = {'PNG':{'browser'},'GIF':{'browser-anim'},'MP4':{'browser-anim','browser-anim-webcodecs'}}


def emit(data):
    print(json.dumps(data,ensure_ascii=False,allow_nan=False))


def _export_help(path):
    return run_tree([path,'export','--help'],timeout=20).stdout.encode()


def _supports(path,flags):
    help_text = _export_help(path)
    return all(f.encode() in help_text for f in flags)


def _candidates():
    exe = tool('kiln_cli_exe')
    return [exe] if exe else []


def find_kiln():
    return next((c for c in _candidates() if _supports(c,NEED_FLAGS)), '')


def _temporary_output_path(output):
    dst = Path(os.path.abspath(output))
    if dst.parent.resolve() != dst.parent:
        raise OSError('输出目录不可经过联接或符号链接')
    dst.parent.mkdir(parents=True, exist_ok=True)
    stage = tempfile.TemporaryDirectory(prefix='.artboard-stage-', dir=dst.parent)
    if Path(stage.name).resolve().parent != dst.parent.resolve():
        stage.cleanup()
        raise OSError('非法暂存位置')
    return stage, str(Path(stage.name)/dst.name)


def _discard_temporary_output(stage,path):
    if stage: stage.cleanup()


def _invoke(cmd,a,kind):
    prefer_shell=(a.format=='MP4' and not a.wall and not a.webgpu and a.render!='webcodecs')
    r=run_tree(cmd,timeout=a.timeout,env=delivery.engine_env(prefer_shell=prefer_shell))
    warnings=[]
    if r.timed_out:
        if getattr(r,'deadline_expired',True):
            return 1,dict(ok=False,error=kind+'_TIMEOUT',seconds=round(r.seconds,2)),{}
        if not (r.late_child and r.cleaned and r.returncode==0):
            return 1,dict(ok=False,error='TREE_CLEANUP_FAILED'),{}
        warnings.append('LATE_CHILD_CLEANED')
    if r.returncode:
        cancel=r.returncode==130
        return 1,dict(ok=False,cancelled=cancel,error='KILN_CANCELLED' if cancel else kind+'_FAILED',stderr=r.stderr[-600:]),{}
    if not Path(a.output).is_file(): return 1,dict(ok=False,error=kind+'_NO_OUTPUT'),{}
    try:
        data=json.loads(r.stdout.strip().splitlines()[-1])
        if not isinstance(data,dict) or data.get('ok') is not True or data.get('format')!=a.format: raise ValueError()
    except (IndexError,ValueError):
        return 1,dict(ok=False,error=kind+'_PROTOCOL'),{}
    for line in r.stderr.splitlines():
        try: note=json.loads(line)
        except ValueError: note={}
        if isinstance(note,dict):
            text=note.get('domwarn') or note.get('warn') or (line if 'vb_layout:' in line else '')
            if text: warnings.append(str(text)[:300])
    data['_notes']=warnings
    return 0,{},data


def export_via_kiln(cli,args):
    a=args
    cmd=[cli,'export','--source',a.source]
    for board in getattr(a,'extra_boards',()):
        cmd+=['--source',board.source]
    cmd+=['--output',a.output,'--format',a.format,'--scale',str(a.scale)]
    for k in ('width','height','gop','pix_fmt'):
        v=getattr(a,k,None)
        if v: cmd+=['--'+k.replace('_','-'),str(v)]
    for k in ('webgpu','wall','no_color_tags','transparent'):
        if getattr(a,k,False) and not (k=='transparent' and a.format=='JPG'): cmd+=['--'+k.replace('_','-')]
    if a.bf is not None: cmd+=['--bf',str(a.bf)]
    if a.max_wait_budget: cmd+=['--max-wait',str(a.max_wait_budget)]
    if a.format in ('GIF','MP4'):
        cmd+=['--fps',str(a.fps),'--duration',str(a.max_wait)]
        if getattr(a,'sampling',None): cmd+=['--sampling',a.sampling]
        if getattr(a,'render',None): cmd+=['--render',a.render]
    if getattr(a,'vector',None): cmd+=['--vector',a.vector,'--engine','browser']
    if a.format=='MP4':
        for key in ('profile','cpu_budget','priority','workers','img','jpeg_q','encoder'):
            value=getattr(a,key,None)
            if value is not None: cmd+=['--'+key.replace('_','-'),str(value)]
        for key in ('no_cache','no_dedup'):
            if getattr(a,key,False): cmd.append('--'+key.replace('_','-'))
    if a.format=='JPG': cmd+=['--jpeg-quality',str(a.jpeg_quality),'--engine','browser']
    return _invoke(cmd,a,'KILN_CLI')


def run_playwright_fallback(a):
    cmd=[sys.executable,str(Path(_SCRIPTS)/'export_fallback.py'),'--source',a.source,'--output',a.output,
         '--width',str(a.width or 1080),'--height',str(a.height),'--scale',str(a.scale),'--jpeg-quality',str(a.jpeg_quality)]
    if a.transparent: cmd.append('--transparent')
    rc,error,data=_invoke(cmd,a,'FALLBACK')
    return rc,error if rc else data


def failure(code,**fields):
    return dict(ok=False,error=code,blocking=[code],**{'pass':False},**fields)


def _compliance_target(source):
    """仅当源码为单文件 HTML,或目录下存在 src/index.html / index.html 时返回扫描目标。"""
    try:
        p=Path(source)
        if p.is_file() and p.suffix.lower() in ('.html','.htm'):
            return str(p)
        if p.is_dir():
            if (p/'src'/'index.html').is_file() or (p/'index.html').is_file():
                return str(p)
    except Exception:
        pass
    return None


def _attach_compliance_summary(result,source):
    """非阻断合规摘要钩子:ADVISORY 绝不改变 result['pass'] 或 result['blocking']。"""
    try:
        target=_compliance_target(source)
        if not target:
            return result
        scripts=os.path.dirname(os.path.abspath(__file__))
        if scripts not in sys.path:
            sys.path.insert(0,scripts)
        import check_compliance
        report=check_compliance.scan_target(target)
        advisories=report.get('ad_law_advisories') or []
        if advisories:
            compact=[{'id':a.get('id'),'hit':a.get('hit'),
                      'single_fix':a.get('single_fix'),'basis':a.get('basis')}
                     for a in advisories]
            result['ad_law_advisory_count']=len(compact)
            result['ad_law_advisories']=compact
            result['ad_law_notice']=(
                f"提示：检测到 {len(compact)} 条《广告法》/强监管合规风险"
                "（ADVISORY，不阻断导出），请按每条 single_fix 唯一修改方案处理"
                "或由甲方书面确认保留。")
    except Exception:
        # 合规摘要只是加分项,任何异常都不得破坏正式导出
        return result
    return result


def render(a,cli):
    if a.webgpu and a.format not in WEBGPU_ENGINES_BY_FORMAT: return failure('WEBGPU_FORMAT_UNSUPPORTED')
    if a.wall and a.format not in ('GIF','MP4'): return failure('WALL_FORMAT_UNSUPPORTED')
    if cli:
        keys=('webgpu','wall','sampling','render','vector','profile','cpu_budget','priority','workers','img','jpeg_q','encoder','no_cache','no_dedup')
        selected=[k for k in keys if getattr(a,k,None) or (k=='workers' and getattr(a,k,None)==0)]
        if selected:
            required=['--'+k.replace('_','-') for k in selected]
            if getattr(a,'vector',None)=='dom-v2': required.append('dom-v2')
            if not _supports(cli,required):
                help_text=_export_help(cli)
                missing=next((flag for flag in required if flag.encode() not in help_text),'feature')
                return failure('KILN_'+missing.lstrip('-').upper().replace('-','_')+'_UNSUPPORTED')
    old_jpg=a.format=='JPG' and cli and not _supports(cli,('--sampling',))
    fallback=not cli or old_jpg
    notes=[]
    if not fallback:
        rc,err,out=export_via_kiln(cli,a)
        if rc: return failure(err['error'],**{k:v for k,v in err.items() if k not in ('ok','error')})
        if a.webgpu and (out.get('webgpu') is not True or out.get('engine') not in WEBGPU_ENGINES_BY_FORMAT[a.format] or out.get('engine_fallback')):
            return failure('KILN_WEBGPU_UNVERIFIED')
        fallback=bool(out.get('engine_fallback'))
        notes+=out.get('_notes',[])
    if fallback:
        if a.webgpu or a.no_auto_fallback or a.format not in ('PNG','JPG') or (not cli and (tool('kiln_cli_exe') or os.environ.get('ARTBOARD_KILN_CLI'))):
            return failure('KILN_DEGRADED' if cli else 'KILN_UNAVAILABLE')
        Path(a.output).unlink(missing_ok=True)
        rc,out=run_playwright_fallback(a)
        if rc: return failure(out.get('error','FALLBACK_FAILED'))
        notes+=['PLAYWRIGHT_FALLBACK',*out.get('_notes',[])]
    if any(msg.startswith('静态资源 404:') for msg in notes): return failure('ASSET_MISSING',warnings=notes)
    try:
        if getattr(a,'vector',None)=='dom-v2' and out.get('vector')!='dom-v2': return failure('KILN_DOM_V2_UNVERIFIED')
        if getattr(a,'profile',None)=='draft':
            if out.get('profile')!='draft': return failure('KILN_DRAFT_UNVERIFIED')
            ratio=min(a.scale,1280/max(a.width,a.height),720/min(a.width,a.height))
            info=delivery.validate_output(a.output,a.format,int(a.width*ratio+.5),int(a.height*ratio+.5),1)
        else:
            info=delivery.validate_output(a.output,a.format,a.width,a.height,a.scale)
    except Exception as e:
        return failure('INVALID_OUTPUT',detail=str(e)[:200])
    if a.format in ('GIF','MP4') and not a.wall:
        from render_video_seek import frame_count
        expected=frame_count(a.max_wait,a.fps,a.sampling) if a.sampling else max(1, __import__('math').ceil(a.fps*max(.1,a.max_wait)))
        if info['frames']!=expected or abs(info['duration']-a.max_wait)>1/a.fps+.011*expected:
            return failure('TIMING_MISMATCH',actual=info)
    boards=[a,*getattr(a,'extra_boards',())]
    if info.get('pages',1)!=len(boards):
        return failure('PAGE_COUNT',expected=len(boards),actual=info['pages'])
    statuses=[]
    for index,board in enumerate(boards):
        try:
            page_info=info if not index else delivery.validate_output(a.output,a.format,board.width,board.height,board.scale,index)
        except Exception as exc:
            return failure('INVALID_OUTPUT',page=index+1,detail=str(exc)[:200])
        try:
            status=delivery.content(board,page_info)
        except Exception as exc:
            status='UNVERIFIED'
            notes.append('CONTENT_CHECK:'+type(exc).__name__)
        if status not in ('verified','extracted','no-visible-text','keyframes','UNVERIFIED'):
            return failure(status,page=index+1)
        statuses.append(status)
    if len(boards)>1:
        info['page_content']=statuses
        status='UNVERIFIED' if 'UNVERIFIED' in statuses else 'pages'
    info.pop('_text',None)
    for key in ('encoder','webgpu','degraded_artboard','vector','degraded','profile','fps','tabs','captured','reused','cache_hits','segments'):
        if key in out: info[key]=out[key]
    if a.format in ('MP4','GIF'): info['sampling']='wall' if a.wall else a.sampling or 'legacy-kiln'
    return dict(info,ok=True,format=a.format,engine=out.get('engine','kiln'),warnings=notes,content=status,
                blocking=[] if status!='UNVERIFIED' else [status],**{'pass':status!='UNVERIFIED'})


def deliver(args):
    delivery.normalize(args)
    dst=Path(args.output).absolute()
    if dst.is_symlink() or dst.resolve()==Path(args.source).resolve(): return failure('INVALID_OUTPUT_PATH')
    cli=find_kiln()
    a=copy.copy(args)
    stage,a.output=_temporary_output_path(dst)
    with stage:
        result=render(a,cli)
        if not result['ok']: return result
        if not result['pass']:
            dst=dst.with_name(dst.stem+'.unverified-'+uuid.uuid4().hex+dst.suffix)
        elif args.cmyk:
            from PIL import Image
            with Image.open(a.output) as im: cmyk=im.convert('CMYK')
            import shutil
            files=[]
            for suffix,options in [('.pdf',{'resolution':300}),('.tif',{'compression':'tiff_lzw'})]:
                target=dst.with_name(dst.stem+'-cmyk'+suffix)
                if target.is_symlink() or (target.exists() and not target.is_file()):
                    return failure('INVALID_CMYK_TARGET')
                tmp=Path(stage.name)/target.name
                cmyk.save(tmp,**options)
                backup=tmp.with_suffix(tmp.suffix+'.bak') if target.exists() else None
                if backup: shutil.copy2(target,backup)
                files.append((tmp,target,backup))
            # 主文件最后替换；跨文件没有原子事务，失败时撤销已替换的附件。
            written=[]
            try:
                for tmp,target,backup in files:
                    os.replace(tmp,target)
                    written.append((target,backup))
                os.replace(a.output,dst)
            except OSError:
                for target,backup in reversed(written):
                    if backup: os.replace(backup,target)
                    else: target.unlink(missing_ok=True)
                raise
        if not args.cmyk or not result['pass']:
            os.replace(a.output,dst)
        result['path']=str(dst)
        result=_attach_compliance_summary(result,args.source)
        return result


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--update-exporter',metavar='PROJECT',help='仅更新一个工程，原导出器备份为 .py.bak')
    for k in ('source','output'): p.add_argument('--'+k)
    p.add_argument('--format',type=str.upper,choices=delivery.FORMATS)
    for key in ('width','height','scale','fps','gop','bf'): p.add_argument('--'+key,type=int)
    p.add_argument('--jpeg-quality',type=int,default=92)
    p.add_argument('--pix-fmt')
    for key in ('wall','transparent','webgpu','no-auto-fallback','no-color-tags','cmyk'): p.add_argument('--'+key,action='store_true')
    p.add_argument('--duration',type=float,help='动画片长，秒')
    p.add_argument('--max-wait',type=float,help='旧片长别名')
    p.add_argument('--default-duration',type=float,default=15,help=argparse.SUPPRESS)
    p.add_argument('--max-wait-budget',type=float,help='浏览器等待预算，秒')
    p.add_argument('--timeout',type=float,default=900,help='引擎进程树期限，秒')
    p.add_argument('--sampling',choices=['loop','hold'])
    p.add_argument('--render',choices=['auto','screenshot','webcodecs'])
    p.add_argument('--vector',choices=['auto','dom','dom-v2','chrome'])
    p.add_argument('--profile',choices=['draft','final'])
    p.add_argument('--cpu-budget',type=int,metavar='1..100',choices=range(1,101))
    p.add_argument('--priority',choices=['normal','below-normal'])
    p.add_argument('--workers',type=int,choices=range(5))
    p.add_argument('--img',choices=['jpeg','png'])
    p.add_argument('--jpeg-q',type=int,metavar='1..100',choices=range(1,101))
    p.add_argument('--encoder',choices=['auto','x264','amf','nvenc','qsv'])
    for k in ('no-cache','no-dedup'): p.add_argument('--'+k,action='store_true')
    return p


def main():
    for s in (sys.stdout,sys.stderr):
        if hasattr(s,'reconfigure'): s.reconfigure(encoding='utf8')
    try:
        args=parser().parse_args()
        if args.update_exporter:
            emit(dict(ok=True,backup=delivery.install_exporter(args.update_exporter,True)))
            return 0
        if not args.source or not args.output: raise ValueError('需要 --source 和 --output')
        result=deliver(args)
    except (ValueError,TypeError,OverflowError) as e: result=failure('INVALID_PARAMETERS',detail=str(e)[:150])
    except OSError as e: result=failure('OUTPUT_IO',detail=str(e)[:150])
    emit(result)
    return 0 if result['pass'] else 1


if __name__=='__main__': sys.exit(main())
