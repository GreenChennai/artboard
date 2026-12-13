"""工程参数、离线产物解码和正文核验。验证失败不修改目标。"""
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile

from _runtime import discover, tool

FORMATS = ('PNG','JPG','GIF','MP4','SVG','AI','PDF','EPS','PPTX')


def install_exporter(project_dir, update=False):
    root=Path(project_dir).absolute()
    dest=root/'src'/'导出.py'
    if dest.resolve()!=dest or not (root/'project.json').is_file(): raise ValueError('INVALID_PROJECT')
    src=Path(__file__).resolve().parent
    if dest.exists() and not update: raise FileExistsError(str(dest))
    backup=None
    if dest.exists():
        backup=dest.with_suffix('.py.bak')
        with backup.open('xb') as f: f.write(dest.read_bytes())
    import tempfile
    with tempfile.TemporaryDirectory(dir=dest.parent) as d:
        tmp=Path(d)/dest.name
        tmp.write_text((src/'export_local.py').read_text(encoding='utf8').replace("'__ARTBOARD_HOME__'",repr(str(src.parent))),encoding='utf8')
        os.replace(tmp,dest)
    return str(backup) if backup else None


def project(source):
    p = Path(source).absolute()
    folder = p if p.is_dir() else p.parent
    if folder == p and (p/'src').is_dir():
        folder = p/'src'
    meta = (folder.parent if folder.name == 'src' else folder)/'project.json'
    data = json.loads(meta.read_text(encoding='utf-8-sig')) if meta.is_file() else {}
    if not isinstance(data, dict):
        raise ValueError('工程声明必须为对象')
    if p.is_dir():
        p = next((folder/f for f in ('index.html','index.htm') if (folder/f).is_file()),folder)
    return str(p), data


def normalize(a):
    a.source, data = project(a.source)
    ext = Path(a.output).suffix[1:].upper()
    ext = 'JPG' if ext == 'JPEG' else ext
    a.format = a.format or ext or 'PNG'
    if a.format not in FORMATS or (ext and ext != a.format):
        raise ValueError('扩展名与编码冲突')
    if a.cmyk and a.format not in ('PNG','JPG'):
        raise ValueError('CMYK 必须使用本次 PNG/JPG')
    for key, default in [('width',0),('height',0),('fps',25),('scale',1)]:
        value = getattr(a,key)
        if value is None:
            value = data.get(key,default)
        if isinstance(value,bool) or not isinstance(value,(str,int)) or int(value)<0:
            raise ValueError(key)
        setattr(a,key,int(value))
    if not 1 <= a.fps <= 60 or a.scale not in (1,2,4,8) or not 1 <= a.jpeg_quality <= 100:
        raise ValueError('帧率、倍率或图片质量错误')
    if getattr(a,'vector',None) and a.format not in ('PDF','AI'):
        raise ValueError('矢量模式仅适用于 PDF/AI')
    if a.format!='MP4' and (any(getattr(a,k,None) is not None for k in ('profile','cpu_budget','priority','workers','img','jpeg_q','encoder')) or getattr(a,'no_cache',False) or getattr(a,'no_dedup',False)):
        raise ValueError('视频参数仅适用于 MP4')
    if getattr(a,'profile',None)=='draft':
        if a.wall or a.render=='webcodecs' or not a.width or not a.height:
            raise ValueError('draft 需要确定性截图及明确画板宽高')
        a.fps=min(15,a.fps)
    if a.duration is not None and a.max_wait is not None and a.duration != a.max_wait:
        raise ValueError('片长参数冲突')
    duration = next((v for v in (a.duration,a.max_wait,data.get('duration'),a.default_duration) if v is not None))
    for t in (duration,a.timeout,a.max_wait_budget):
        if t is not None and (isinstance(t,bool) or not math.isfinite(float(t)) or float(t)<=0):
            raise ValueError('时间必须为有限正数')
    a.max_wait = float(duration)
    a.max_wait_budget = a.max_wait_budget or 0
    if a.format in ('GIF','MP4'):
        a.sampling = a.sampling or (None if a.wall else data.get('sampling'))
        if a.sampling not in (None,'loop','hold') or (a.wall and a.sampling):
            raise ValueError('采样策略冲突')
    elif a.sampling:
        raise ValueError('静态导出不支持采样')


def engine_env(*, prefer_shell=False):
    env = os.environ.copy()
    tools = discover()
    for key in ('chromium','ffmpeg'):
        item = tools[key]
        if item['available']:
            if key=='chromium':
                # 自动发现的 Edge 会覆盖 Kiln 的动画 shell 选择。保留显式环境和配置。
                if not prefer_shell or item['source']!='auto':
                    env['VB_BROWSER_PATH'] = item['path']
            else:
                env['PATH'] = str(Path(item['path']).parent)+os.pathsep+env.get('PATH','')
    root = Path(__file__).resolve().parents[1]
    env['VB_ASSET_ROOTS'] = os.pathsep.join(str(root/d) for d in ('fonts','assets/vendor','vendor/shaders','assets/icons'))
    return env


def find_probe(ff):
    probe = Path(ff).with_name('ffprobe'+Path(ff).suffix) if ff else None
    return str(probe) if probe and probe.is_file() else shutil.which('ffprobe')


def video_info(path):
    probe = find_probe(tool('ffmpeg'))
    if not probe:
        raise ValueError('FFPROBE_MISSING')
    cmd = [probe,'-v','error','-count_frames','-show_streams','-show_format','-of','json',str(path)]
    meta = json.loads(subprocess.check_output(cmd,timeout=120,stderr=subprocess.PIPE))
    stream = next(x for x in meta['streams'] if x['codec_type']=='video')
    if 'mp4' not in meta['format']['format_name'] or int(stream['nb_read_frames']) < 1:
        raise ValueError('MP4_INVALID')
    return dict(width=stream['width'],height=stream['height'],frames=int(stream['nb_read_frames']),
                duration=float(stream.get('duration',meta['format']['duration'])),audio=any(s['codec_type']=='audio' for s in meta['streams']))


def _xml(raw):
    if len(raw)>64*1024*1024 or b'\x00' in raw or re.search(rb'<!\s*(?:DOCTYPE|ENTITY)',raw,re.I):
        raise ValueError('XML_UNSUPPORTED')
    return ET.fromstring(raw.decode('utf-8-sig'))


def validate_output(path, fmt, width, height, scale, page_index=0):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise ValueError('NO_NEW_OUTPUT')
    result = {'frames':1}
    raster = fmt in ('PNG','JPG','GIF','MP4')
    if fmt in ('PNG','JPG','GIF'):
        from PIL import Image
        with Image.open(path) as im:
            if im.format != ('JPEG' if fmt=='JPG' else fmt):
                raise ValueError('ENCODING_MISMATCH')
            w,h = im.size
            result['frames'] = im.n_frames if fmt=='GIF' else 1
            total = 0
            for i in range(result['frames']):
                im.seek(i); im.load()
                total += im.info.get('duration',0)
            if fmt=='GIF': result['duration'] = total/1000
    elif fmt=='MP4':
        with path.open('rb') as f:
            if f.read(12)[4:8]!=b'ftyp': raise ValueError('MP4_INVALID')
        result = video_info(path)
        w,h = result['width'],result['height']
    elif fmt in ('PDF','AI'):
        import pypdfium2 as pdfium
        with path.open('rb') as f: header=f.read(2048)
        if not header.startswith(b'%PDF') or (fmt=='AI' and b'AI8_CreatorVersion' not in header and b'AI9_PrivateData' not in header):
            raise ValueError('PDF_HEADER')
        with pdfium.PdfDocument(str(path)) as doc:
            page=doc[page_index]
            w,h=page.get_size()
            result['pages']=len(doc)
            result['_text']=page.get_textpage().get_text_bounded()
    elif fmt=='SVG':
        root=_xml(path.read_bytes())
        if root.tag.split('}')[-1]!='svg' or not len(root): raise ValueError('SVG_EMPTY')
        if 'viewBox' in root.attrib:
            _,_,w,h=map(float,root.attrib['viewBox'].replace(',',' ').split())
        else:
            w,h=(float(root.attrib[k].removesuffix('px')) for k in ('width','height'))
        result['_text']=''.join(''.join(el.itertext()) for el in root.findall('.//{*}text'))
    elif fmt=='EPS':
        raw=path.read_bytes()
        box=re.search(rb'%%BoundingBox:\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)',raw)
        if not raw.startswith(b'%!PS-Adobe') or b'EPSF' not in raw[:128] or not box or b'%%EOF' not in raw[-1024:]: raise ValueError('EPS_INVALID')
        l,b,r,t=map(int,box.groups()); w,h=r-l,t-b
    elif fmt=='PPTX':
        with zipfile.ZipFile(path) as z:
            if z.testzip() or '[Content_Types].xml' not in z.namelist(): raise ValueError('PPTX_INVALID')
            sz=_xml(z.read('ppt/presentation.xml')).find('{*}sldSz')
            w,h=(int(sz.attrib[k])/9525 for k in ('cx','cy'))
            slide=_xml(z.read('ppt/slides/slide1.xml'))
            if slide.find('.//{*}spTree') is None: raise ValueError('PPTX_EMPTY')
            result['_text']=''.join(el.text or '' for el in slide.findall('.//{*}t'))
    else: raise ValueError('FORMAT_UNSUPPORTED')
    units = (scale,) if raster else (1, .75) if fmt in ('PDF','AI') else (1,)
    if not (math.isfinite(w) and math.isfinite(h) and w>0 and h>0 and any(
            (not width or abs(w-width*u)<(0.1 if raster else 1.1)) and
            (not height or abs(h-height*u)<(0.1 if raster else 1.1)) for u in units)):
        raise ValueError(f'CANVAS_MISMATCH:{w}x{h}')
    result.update(width=w,height=h,bytes=path.stat().st_size)
    return result


# 每个文本行盒单独比较，避免大面积背景掩盖缺字；排除隐藏模板和脚本。
TEXT_JS = '''() => {
 const walk=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT), out=[];
 while(walk.nextNode()){
   const n=walk.currentNode, el=n.parentElement;
   if(!n.textContent.trim() || !el.checkVisibility({opacityProperty:true,visibilityProperty:true}))continue;
   const rg=document.createRange();rg.selectNodeContents(n);
   const boxes=Array.from(rg.getClientRects()).filter(b=>b.width>1&&b.height>1);
   if(!boxes.length) continue;
   let clip=false;
   for(let p=el;p;p=p.parentElement){const s=getComputedStyle(p),r=p.getBoundingClientRect();
     if(boxes.some(b=>(['hidden','clip'].includes(s.overflowX)&&(b.x<r.x-2||b.right>r.right+2))||(['hidden','clip'].includes(s.overflowY)&&(b.y<r.y-2||b.bottom>r.bottom+2))))clip=true;}
   out.push({text:n.textContent,clip,boxes:boxes.map(b=>[b.x,b.y,b.right,b.bottom])});
 }return out;
}'''


def frame_image(path,fmt,index=0):
    from PIL import Image
    if fmt in ('AI','PDF'):
        import pypdfium2 as pdfium
        with pdfium.PdfDocument(str(path)) as doc:
            return doc[index].render(scale=1).to_pil().convert('RGB')
    if fmt=='EPS':
        # 只核验本次可信引擎生成的 EPS；解码器由宿主指定，工程不能指定程序。
        gs=os.environ.get('ARTBOARD_GS','')
        if not os.path.isabs(gs) or not os.path.isfile(gs): raise ValueError('EPS_DECODER_MISSING')
        import tempfile
        from _proc import run
        with tempfile.TemporaryDirectory() as tmp:
            cmd=[gs,'-q','-dSAFER','-dBATCH','-dNOPAUSE','-dEPSCrop','-dTextAlphaBits=4',
                 '-dGraphicsAlphaBits=4','-sDEVICE=png16m','-r72','-sOutputFile=proof.png','-f',str(Path(path).resolve())]
            r=run(cmd,cwd=tmp,timeout=60)
            if r.returncode or r.timed_out: raise ValueError('EPS_DECODE_FAILED')
            with Image.open(Path(tmp)/'proof.png') as proof: return proof.convert('RGB')
    if fmt=='MP4':
        cmd=[tool('ffmpeg'),'-v','error','-i',str(path),'-vf',f'select=eq(n\\,{index})','-frames:v','1','-f','image2pipe','-vcodec','png','pipe:1']
        path=io.BytesIO(subprocess.check_output(cmd,timeout=60,stderr=subprocess.PIPE))
    with Image.open(path) as im:
        if fmt=='GIF': im.seek(index)
        # 按浏览器截图默认白底核对可见像素，不把全透明像素中的 RGB 当作正文或图案。
        if 'A' in im.getbands() or 'transparency' in im.info:
            return Image.alpha_composite(Image.new('RGBA',im.size,'white'),im.convert('RGBA')).convert('RGB')
        return im.convert('RGB')


def compare_text(page, rows, actual, animated=False):
    import numpy as np
    from PIL import Image
    ref=Image.open(io.BytesIO(page.screenshot())).convert('RGB')
    if actual.size!=ref.size: actual=actual.resize(ref.size)
    w,h=ref.size
    if animated or not rows:
        # 无字稿与动画必须核对整幅画面，缩小后再比较以减轻编码噪声。
        ref_small=np.asarray(ref.resize((96,54)),float)
        actual_small=np.asarray(actual.resize((96,54)),float)
        diff=np.abs(actual_small-ref_small)
        if diff.mean()>18 or (diff.max(axis=2)>65).mean()>.04:
            return 'UNVERIFIED'
    for row in rows:
        widths=[]
        for box in row['boxes']:
            x,y,r,b=map(round,box)
            if row['clip'] or x < -2 or y < -2 or r>w+2 or b>h+2:
                if animated: continue
                return 'TEXT_CLIPPED'
            area=(max(x,0),max(y,0),min(w,r),min(h,b))
            if area[0]>=area[2] or area[1]>=area[3]: continue
            src=np.asarray(ref.crop(area).convert('L'),dtype=float)
            dst=np.asarray(actual.crop(area).convert('L'),dtype=float)
            if not animated:
                l=np.sort(dst.ravel()/255); k=max(1,len(l)//10)
                linear=np.where(l<=.04045,l/12.92,((l+.055)/1.055)**2.4)
                if (linear[-k:].mean()+.05)/(linear[:k].mean()+.05)<2: return 'P0_LOW_CONTRAST'
            if dst.std()<src.std()*.35: return 'TEXT_MISSING'
            # 允许抗锯齿和字面基线差异，但不能少掉整行或行内的一段。
            groups=max(1, min(64, src.shape[1]//max(12,src.shape[0])))
            multiline=len(row['boxes'])>1
            for j,(s,d) in enumerate(zip(np.array_split(src,groups,axis=1),np.array_split(dst,groups,axis=1))):
                if s.std()>15 and d.std()<s.std()*.3 and not (multiline and j==groups-1): return 'TEXT_MISSING'
            if multiline:
                # 换行点偏移时，前行变长应补偿后行变短。
                region=(area[0],area[1],min(w,area[2]+src.shape[0]*2),area[3])
                def extent(im):
                    columns=np.where(np.asarray(im.crop(region).convert('L')).std(axis=0)>10)[0]
                    return int(columns[-1]+1) if columns.size else 0
                widths.append(extent(actual)-extent(ref))
            sample=(groups,2)
            s=np.array(ref.crop(area).convert('L').resize(sample),float)
            d=np.array(actual.crop(area).convert('L').resize(sample),float)
            if np.abs(d-s).mean()>max(16,src.std()*.42): return 'UNVERIFIED'
        if widths and sum(widths) < -max(8,src.shape[0]*.55): return 'UNVERIFIED'
    return 'verified'


def content(a, info):
    from playwright.sync_api import sync_playwright
    animated=a.format in ('GIF','MP4')
    w=a.width or round(info['width']/a.scale); h=a.height or round(info['height']/a.scale)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=tool('chromium'))
        page=browser.new_page(viewport={'width':w,'height':h})
        page.add_init_script('window.__recording=window.__seekRender=true')
        page.goto(Path(a.source).resolve().as_uri(),wait_until='load',timeout=20000)
        page.wait_for_function('window.READY !== false',timeout=15000)
        page.evaluate('document.fonts.ready')
        if page.evaluate('Array.from(document.images).some(i=>!i.naturalWidth)'): return 'MISSING_IMAGE'
        if animated:
            if a.wall: return 'UNVERIFIED'
            from render_video_seek import SEEK_JS
            n=info['frames']
            for i in sorted({0,n//2,n-1}):
                t=a.max_wait if i==n-1 and (not a.sampling or (a.sampling=='hold' and n>1)) else i/a.fps
                page.evaluate(SEEK_JS,t)
                rows=page.evaluate(TEXT_JS)
                status=compare_text(page,rows,frame_image(a.output,a.format,i),True)
                if status!='verified': return status
            return 'keyframes'
        rows=page.evaluate(TEXT_JS)
        # 当前 EPS 写入器对图片可能只画占位框，不能按文字或空白页认定通过。
        if a.format=='EPS' and page.evaluate('''() => !!document.querySelector('img,canvas,video,svg image') ||
            [...document.querySelectorAll('*')].some(el=>getComputedStyle(el).backgroundImage.includes('url('))'''):
            return 'UNVERIFIED'
        if not rows:
            if a.format not in ('PNG','JPG','PDF','AI','EPS'): return 'UNVERIFIED'
            return compare_text(page,rows,frame_image(a.output,a.format,getattr(a,'page_index',0)))
        if any(row['clip'] for row in rows): return 'TEXT_CLIPPED'
        if a.format not in ('PNG','JPG'):
            norm=lambda s: ''.join(s.split()).casefold()
            text=norm(info.get('_text',''))
            if text and all(norm(r['text']) in text for r in rows): return 'extracted'
            if a.format not in ('PDF','AI','EPS'): return 'UNVERIFIED'
            if a.format=='EPS' and not os.environ.get('ARTBOARD_GS'): return 'UNVERIFIED'
        return compare_text(page,rows,frame_image(a.output,a.format,getattr(a,'page_index',0)))
