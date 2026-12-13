"""MCP 只渲染在私有暂存区重建的工程，不加载工作区内的脚本或 HTML。"""
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import sys
import tempfile

HOME = Path(__file__).resolve().parents[4]
SCRIPTS = HOME/'scripts'
sys.path.insert(0, str(SCRIPTS))
from _proc import run
from compose import BRIEF_KEYS, compose


class Refused(Exception):
    pass


def require(condition, code='NOT_AUTHORIZED'):
    if not condition:
        raise Refused(code)


def authorized():
    raw = os.environ.get('ARTBOARD_MCP_ROOT','')
    p = Path(raw)
    require(raw and p.is_absolute() and not raw.startswith(('//','\\\\')) and p.is_dir(), 'WORKSPACE_REQUIRED')
    require(p == p.resolve() and p.parent != p and HOME != p and HOME not in p.parents and p not in HOME.parents)
    return p


def local(base, name, *, single=False):
    # 分段拒绝重解析点，包括先绕出去再返回工作区的目录联接。
    parts = name.replace('\\','/').split('/')
    require(not single or len(parts)==1)
    p = base
    for part in parts:
        require(part and part == part.strip() and not part.endswith('.') and not re.search(r'[\x00-\x1f:<>"|?*]',part))
        require(not PureWindowsPath(part).is_reserved())
        p = p/part
        try:
            s = p.lstat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISLNK(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400)
        require(stat.S_ISDIR(s.st_mode) or (stat.S_ISREG(s.st_mode) and s.st_nlink==1))
    require(p.resolve()==p and base in p.parents)
    return p


def small(path, limit=65536):
    require(path.is_file() and path.stat().st_size<=limit,'INVALID_SOURCE')
    return path.read_bytes()


def rebuild(brief, base, target):
    require(isinstance(brief,dict) and not brief.keys()-BRIEF_KEYS,'INVALID_BRIEF')
    data = dict(brief)
    if data.get('image'):
        src = local(base,data['image'])
        require(src.is_file() and src.suffix.lower() in ('.jpg','.jpeg','.png','.webp') and src.stat().st_size<=24*1024*1024)
        data['image']=str(src)
    # 构图器在私有目录内限像素解码并重编码；不直接引用工作区的原图。
    result=compose(data,target)
    if result['layout']!='type':
        require((target/'src/visual.png').stat().st_size<=24*1024*1024,'IMAGE_TOO_LARGE')
    return result


def new_project(brief, output):
    root=authorized(); dst=local(root,output)
    require(dst.parent.is_dir() and not dst.exists(),'DESTINATION_EXISTS')
    with tempfile.TemporaryDirectory(dir=dst.parent) as d:
        tmp=Path(d); ready=tmp/'ready'
        result=rebuild(brief,root,ready)
        require(not local(root,output).exists(),'DESTINATION_EXISTS')
        ready.rename(dst)
    return dict(result,project=output)


def isolated(project,tmp):
    src=local(project,'src'); target=tmp/'project'
    code=small(local(src,'index.html'))
    if local(project,'brief.json').is_file():
        brief=json.loads(small(project/'brief.json').decode('utf-8-sig'))
        rebuild(brief,project,target)
        require(code==(target/'src/index.html').read_bytes(),'UNTRUSTED_HTML')
    else:
        for name in ('loop','scene'):
            model=HOME/'docs/samples/v22'/name
            if code!=(model/'src/index.html').read_bytes(): continue
            for file in (model/'src').iterdir():
                require(small(local(src,file.name),24*1024*1024)==file.read_bytes(),'UNTRUSTED_ASSET')
            (target/'src').mkdir(parents=True)
            for file in (model/'src').iterdir():
                shutil.copyfile(file,target/'src'/file.name)
            shutil.copyfile(model/'project.json',target/'project.json')
            break
        else: raise Refused('UNTRUSTED_HTML')
    original=json.loads(small(local(project,'project.json')).decode('utf-8-sig'))
    trusted=json.loads((target/'project.json').read_text(encoding='utf8'))
    require(isinstance(original,dict) and all(original.get(k)==trusted.get(k) for k in ('width','height','duration','fps','sampling','scale')),'PROJECT_CHANGED')
    return target


def invoke(script,*args):
    cmd=[sys.executable,'-I','-B',str(SCRIPTS/script),*map(str,args)]
    proc=run(cmd,cwd=str(HOME),timeout=180)
    require(not proc.timed_out or (proc.late_child and proc.cleaned and not proc.returncode),'TIMEOUT')
    data=json.loads(proc.stdout.strip().splitlines()[-1])
    require(not proc.returncode or data.get('pass') is False,'TOOL_FAILED')
    return {k:v for k,v in data.items() if k in {'ok','pass','scope','score','blocking','engine','format','width','height','frames','duration','sampling','unique_frames','bytes','content','error'}}


def inspect_project(project, *, motion=False):
    p=local(authorized(),project)
    with tempfile.TemporaryDirectory() as d:
        safe=isolated(p,Path(d)); html=safe/'src/index.html'
        if motion: return invoke('check_motion.py',html)
        require((safe/'preview.png').is_file(),'STATIC_REQUIRED')
        return invoke('check_design.py',safe/'preview.png','--html',html)


def export_project(project,output,overwrite=False):
    root=authorized(); p=local(root,project); dest=local(p,'export')
    dst=local(dest,output,single=True)
    require(dst.suffix.lower() in ('.jpg','.jpeg','.png','.gif','.mp4','.pdf','.svg','.eps','.ai','.pptx'),'BAD_FORMAT')
    require(not dst.exists() or (overwrite and dst.is_file()),'DESTINATION_EXISTS')
    with tempfile.TemporaryDirectory() as d:
        safe=isolated(p,Path(d)); staged=Path(d)/('verified'+dst.suffix)
        result=invoke('export.py','--source',safe,'--output',staged,'--timeout',150)
        if not result.get('pass'): return result
        require(local(root,project+'/export')==dest)
        dest.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest) as folder:
            out=Path(folder)/dst.name
            shutil.copyfile(staged,out)
            require(local(root,project+'/export/'+output)==dst)
            if overwrite: os.replace(out,dst)
            else: os.link(out,dst)  # 同卷独占发布；已存在时不会覆盖。
        return dict(result,path=dst.relative_to(root).as_posix())


def images(dir=None,files=None,threshold=6):
    import dedupe
    root=authorized();require(bool(dir)!=bool(files),'INVALID_TARGET')
    paths=[]
    if dir:
        stack=[local(root,dir)]; seen=0
        while stack:
            parent=stack.pop()
            for child in parent.iterdir():
                seen+=1;require(seen<=3000,'TOO_MANY_FILES')
                path=local(parent,child.name,single=True)
                if path.is_dir(): stack.append(path)
                elif path.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.gif','.bmp'): paths.append(path)
    else: paths=[local(root,f) for f in files]
    require(len(paths)<=256 and all(f.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.gif','.bmp') and f.is_file() for f in paths))
    result=dedupe.dedupe([str(f) for f in paths],threshold)
    def rel(f): return Path(f).relative_to(root).as_posix()
    if result.get('ok'):
        result['dups']=[[rel(a),rel(b),n] for a,b,n in result['dups']]
        result['kept']=[rel(f) for f in result['kept']]
    return result
