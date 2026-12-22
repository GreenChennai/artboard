"""离线简报构图：生成可编辑的纯字、图文分栏或满版海报和缩略图。"""
import argparse
from html import escape
import json
import math
from pathlib import Path
import re
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from _delivery import install_exporter
from _runtime import tool
from design_kit import (GRAIN_CSS, HARD_EDGE_PROTECT_STYLES, resolve_style,
                        style_font_stack)
import style_router


def _build_mood_enum():
    """mood 合法枚举与 style_router / moods-registry.json 保持一致。"""
    vals = {""}
    try:
        reg = style_router.load_moods_registry()
        for m in reg.get("moods", []):
            if not isinstance(m, dict):
                continue
            slug = str(m.get("slug") or "").strip()
            if slug:
                vals.add(slug)
            name = str(m.get("name_zh") or "").strip()
            if name:
                vals.add(name)
                compact = re.sub(r"[\s/／·、,，\-_]+", "", name)
                if compact:
                    vals.add(compact)
                for part in re.split(r"[/／·、\s]+", name):
                    part = part.strip()
                    if len(part) >= 2:
                        vals.add(part)
            for kw in m.get("keywords") or []:
                kval = str(kw).strip()
                if kval:
                    vals.add(kval)
        vals.update(str(k).strip() for k in (getattr(style_router, "MOOD_ALIASES", {}) or {}).keys() if str(k).strip())
    except Exception:
        pass
    return sorted(vals)


MOOD_ENUM = _build_mood_enum()


BRIEF_KEYS = {'title','body','subtitle','source','kicker','width','height','style','layout','image','focus','brand','mask','texture','require_photo','mood','client_override'}


def _mid_range(values, nd=3):
    if not values:
        return None
    try:
        vals = sorted(float(v) for v in values)
    except (TypeError, ValueError):
        return None
    if not vals:
        return None
    mid = (vals[0] + vals[1]) / 2.0 if len(vals) == 2 else vals[len(vals) // 2]
    return round(mid, nd)


def _css_num(v):
    return f"{float(v):.3f}".rstrip("0").rstrip(".") or "0"


MEASURE='''async ({minimum,maximum,focus})=>{
 const poster=document.querySelector('main'), h=document.querySelector('h1'), copy=h.parentElement;
 await document.fonts.ready;
 const collision=()=>[...poster.querySelectorAll('h1,p,header,footer,small')].some(el=>{
   const r=el.getBoundingClientRect();return r.left<0||r.right>innerWidth+1||r.bottom>innerHeight+1||r.top<0||el.scrollWidth>el.clientWidth+1;
 });
 const lines=()=>{
   const node=h.firstChild, rect=document.createRange(),result=[];let offset=0,y=-Infinity;
   for (const s of node.data){rect.setStart(node,offset);offset+=s.length;rect.setEnd(node,offset);
     const r=rect.getBoundingClientRect();if(!result.length||r.y>y+4){result.push('');y=r.y}result[result.length-1]+=s;}
   return result;
 };
 for(let size=maximum;size>=minimum;size--){
   h.style.fontSize=size+'px';
   if(copy.scrollHeight>copy.clientHeight+1||collision())continue;
   const rows=lines();
   if(rows.some(line=>/^[，。：；、！？」』）》】]/.test(line)||/[「『（《【]$/.test(line)))continue;
   const img=document.querySelector('img');let point=null;
   if(img){const box=img.getBoundingClientRect();point=[box.left+focus[0]*box.width,box.top+focus[1]*box.height];
    if(poster.classList.contains('cover') && [h,document.querySelector('p')].filter(Boolean).some(el=>{
      const r=document.createRange();r.selectNodeContents(el);return [...r.getClientRects()].some(b=>point[0]>=b.left&&point[0]<=b.right&&point[1]>=b.top&&point[1]<=b.bottom);
    }))continue;}
   return {size,lines:rows,point};
 }return null;
}'''


def compose(brief,output):
    from PIL import Image
    from playwright.sync_api import sync_playwright
    dst=Path(output).absolute()
    if dst.exists() or dst.is_symlink(): raise ValueError('EXISTS')
    w,h=int(brief.get('width',1080)),int(brief.get('height',1440))
    if not 300<=min(w,h)<=max(w,h)<=8192 or w*h>24000000: raise ValueError('BAD_CANVAS')
    layout=brief.get('layout','type')
    if layout not in ('type','split','cover'): raise ValueError('BAD_LAYOUT')
    style=brief.get('style','swiss-editorial')
    style_info=resolve_style(style)
    if not style_info: raise ValueError('BAD_STYLE')
    colors=style_info['palette']
    brand=brief.get('brand',colors['primary'])
    if not re.fullmatch('#[a-fA-F0-9]{6}',brand): raise ValueError('BAD_COLOR')
    title=brief.get('title','')
    if not title.strip(): raise ValueError('TITLE_REQUIRED')
    if len(title)>400 or len(brief.get('body',''))>5000: raise ValueError('TEXT_OVERFLOW')
    image=Path(brief.get('image') or '.')
    if not image.is_file():
        if brief.get('require_photo'): raise ValueError('IMAGE_REQUIRED')
        layout='type'
    fx,fy=map(float,brief.get('focus',[.5,.5]))
    if not 0<=fx<=1 or not 0<=fy<=1: raise ValueError('BAD_FOCUS')
    cover=layout=='cover'; split=layout=='split'; wide=w>h*1.25; portrait=h>w*1.14
    mood_raw=brief.get('mood')
    mood_meta=None
    if mood_raw not in (None,''):
        mood_meta,_mood_match=style_router.resolve_mood(str(mood_raw))
        if not mood_meta: raise ValueError('BAD_MOOD')
    unit=min(w,h)
    margin_factor=.065
    if mood_meta:
        ws_mid=_mid_range(mood_meta.get('whitespace_range'),3)
        if ws_mid is not None:
            margin_factor=min(.085,max(.05,.065+(ws_mid-.55)*.02))
    m=round(unit*margin_factor); fs=max(16,round(unit*.031)); caption=max(13,round(unit*.022))
    mood_radius=0; mood_track=None; mood_lh=None; mood_contrast=None; hard_edge_protected=False
    if mood_meta:
        hard_edge_protected=bool(style_info['meta'].get('hard_edge') or style_info['slug'] in HARD_EDGE_PROTECT_STYLES)
        rvals=mood_meta.get('radius_px') or []
        if not hard_edge_protected and rvals:
            try:
                rf=sorted(float(x) for x in rvals)
                mood_radius=int(round(min(rf[len(rf)//2],48)))
            except (TypeError,ValueError):
                mood_radius=0
        mood_track=_mid_range(mood_meta.get('title_tracking_em'),4)
        mood_lh=_mid_range(mood_meta.get('body_line_height'),3)
        axes=mood_meta.get('design_kit_axes') or {}
        try: mood_contrast=max(0.0,min(1.0,float(axes.get('contrast',0.5))))
        except (TypeError,ValueError): mood_contrast=0.5
    bg=colors['bg']; ink='#ffffff' if cover else colors['ink']
    if split and portrait: photo=(0,round(.42*h),w,round(.49*h))
    elif split: photo=(round(w*.51),0,w-round(w*.51),h)
    else: photo=(0,0,w,h)
    x,y,pw,ph=photo
    align_right=cover and fx<.45
    col=round(w*(.43 if split and not portrait else .58 if cover and not portrait else .82 if wide else .87))
    left=w-col-m if align_right else m
    top=round(h*(.115 if split and portrait else .17 if not cover else .13))
    bottom=round(h*(.395 if split and portrait else .855 if not cover or fy<.55 else .7))
    if cover and portrait and fy<.54: top=round(.52*h)
    if layout=='type': top=round(.18*h); bottom=round(.85*h)
    dst.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dst.parent) as work:
        proj=Path(work)/'project';src=proj/'src';src.mkdir(parents=True);(proj/'export').mkdir()
        media=''; mask='';crop=None
        if layout!='type':
            from PIL import ImageOps
            # 工程统一用实际解码后的像素，避免依赖外部路径或继承原文件元数据。
            with Image.open(image,formats=['JPEG','PNG','WEBP']) as im:
                if im.width*im.height>24000000: raise ValueError('IMAGE_TOO_LARGE')
                pixels=ImageOps.exif_transpose(im).convert('RGBA')
                pixels.info.clear()
                iw,ih=pixels.size
                pixels.save(src/'visual.png')
            s=max(pw/iw,ph/ih);dx=min(0,max(pw-iw*s,pw/2-fx*iw*s));dy=min(0,max(ph-ih*s,ph/2-fy*ih*s))
            crop=[x,y,pw,ph,dx,dy,s]
            media=f'<figure style="left:{x}px;top:{y}px;width:{pw}px;height:{ph}px"><img alt="" src="visual.png" style="left:{dx}px;top:{dy}px;width:{iw*s}px;height:{ih*s}px"></figure>'
            if cover and brief.get('mask',True):
                direction=('top' if fy<.54 else 'bottom') if portrait else ('left' if align_right else 'right')
                mask=f'figure:after{{content:"";position:absolute;inset:0;background:linear-gradient(to {direction},#060c16f5,#071121bb 41%,#040b151a 90%),linear-gradient(#060912aa,transparent 16%,transparent 84%,#060912af)}}'
        def field(name,tag):
            return f'<{tag}>{escape(brief[name])}</{tag}>' if brief.get(name) else ''
        grain=GRAIN_CSS if brief.get('texture',False) else ''
        font_display=style_font_stack(style_info,'display')
        font_body=style_font_stack(style_info,'body')
        h1_tracking=f'letter-spacing:{_css_num(mood_track)}em;' if mood_track is not None else ''
        p_lh=_css_num(mood_lh) if mood_lh is not None else '1.65'
        header_rule=max(1,round(mood_contrast*3)) if mood_contrast is not None else 2
        p_rule=max(2,round(2+mood_contrast*2)) if mood_contrast is not None else 3
        mood_vars=''
        figure_rule=''
        if mood_meta:
            mood_vars=(f'--mood-name:"{escape(str(mood_meta.get("name_zh","")),quote=True)}";'
                       f'--mood-slug:{mood_meta.get("slug")};--mood-radius:{mood_radius}px;'
                       f'--mood-tracking:{_css_num(mood_track or 0)}em;--mood-lh:{p_lh};'
                       f'--mood-contrast:{_css_num(mood_contrast or 0)};'
                       f'--mood-conflict:{"true" if style_info["slug"] in (mood_meta.get("conflict_styles") or []) else "false"};')
            if mood_radius>0:
                figure_rule=f'figure{{border-radius:{mood_radius}px}}'
        css=f'''*{{margin:0;box-sizing:border-box}}body{{color:{ink};font-family:{font_body};background:{bg};{mood_vars}}}
main{{position:relative;width:{w}px;height:{h}px;overflow:hidden;background:{bg}}}
figure,img,header,footer,section,aside{{position:absolute}}figure{{overflow:hidden}}{mask}{figure_rule}
header,footer{{left:{left}px;width:{col}px;font:600 {caption}px/1.35 {font_body};white-space:pre-wrap;overflow-wrap:anywhere}}
header{{top:{m*.72}px;border-top:{header_rule}px solid;padding-top:{m*.18}px}}footer{{bottom:{m*.64}px}}
section{{left:{left}px;top:{top}px;width:{col}px;height:{bottom-top}px;display:flex;flex-direction:column;justify-content:{'flex-end' if cover and fy<.54 else 'center'};gap:{m*.28}px}}
section>*{{flex:none;line-break:strict;overflow-wrap:anywhere;white-space:pre-wrap}}h1{{font-family:{font_display};{h1_tracking}font-weight:900;line-height:1.3;text-wrap:balance;font-size:__SIZE__px}}
small{{font:italic {round(fs*1.35)}px/1.18 Georgia,serif}}p{{font-size:{fs}px;line-height:{p_lh};max-width:28em}}
.type p{{align-self:flex-end;width:{'48%' if wide else '72%'};border-top:{p_rule}px solid {brand};padding-top:{m*.25}px}}
.type aside{{right:{m}px;top:{top}px;width:{m*.55}px;height:{(bottom-top)*.44}px;background:{brand};transform:skewY(-30deg)}}
.type h1{{width:92%}}.split h1{{border-left:{max(4,m//8)}px solid {brand};padding-left:{m*.3}px}}{grain}'''
        html=f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>{escape(title)}</title><style>{css}</style><body><main class="poster {layout} bg-grain">{media}<aside></aside>{field('kicker','header')}<section><h1>{escape(title)}</h1>{field('subtitle','small')}{field('body','p')}</section>{field('source','footer')}</main></body></html>'''
        pagefile=src/'index.html'; pagefile.write_text(html.replace('__SIZE__','48'),encoding='utf8')
        with sync_playwright() as pwright:
            b=pwright.chromium.launch(executable_path=tool('chromium'));p=b.new_page(viewport={'width':w,'height':h});p.goto(pagefile.as_uri())
            measured=p.evaluate(MEASURE,dict(minimum=max(24,round(unit*.049)),maximum=round(unit*(.24 if layout=='type' else .155)),focus=[fx,fy]))
            if not measured: raise ValueError('TEXT_OVERFLOW')
            pagefile.write_text(html.replace('__SIZE__px',str(measured['size'])+'px',1),encoding='utf8')
            p.reload();p.evaluate('document.fonts.ready')
            check=p.evaluate('''()=>{const items=[...document.querySelectorAll('header,footer,section>*')].map(el=>el.getBoundingClientRect());return items.every((r,i)=>items.slice(i+1).every(s=>r.bottom<=s.top+.5||r.top>=s.bottom-.5))}''')
            if not check or p.locator('h1').text_content()!=title: raise ValueError('TEXT_OVERFLOW')
            p.screenshot(path=str(proj/'preview.png')); b.close()
        with Image.open(proj/'preview.png') as thumb:
            thumb.thumbnail((480,480)); thumb.save(proj/'thumb.png')
        point=measured['point']; visible=not point or x-1<=point[0]<=x+pw+1 and y-1<=point[1]<=y+ph+1
        if not visible: raise ValueError('FOCUS_CLIPPED')
        meta=dict(width=w,height=h,scale=1,layout=layout,style=style,style_canonical=style_info['slug'],
                  title_size=measured['size'],lines=measured['lines'],
                  focus_visible=visible,crop=crop,focus=[fx,fy],margin=m,grid=[left,top,col,bottom-top],created_by='artboard.compose')
        if mood_raw not in (None,''):
            meta['mood']=mood_raw
            meta['mood_resolved']=mood_meta.get('slug') if mood_meta else None
            meta['mood_adjustments']={'radius_px':mood_radius,'margin_px':m,'line_height':mood_lh,
                                      'title_tracking_em':mood_track,'contrast':mood_contrast,
                                      'hard_edge_protected':hard_edge_protected}
        if 'client_override' in brief:
            meta['client_override']=brief.get('client_override')
        (proj/'project.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf8')
        saved={key:value for key,value in brief.items() if key in BRIEF_KEYS and key!='image'}
        saved.update(width=w,height=h,layout=layout,style=style,focus=[fx,fy])
        if layout!='type': saved['image']='src/visual.png'
        else: saved.pop('require_photo',None)
        (proj/'brief.json').write_text(json.dumps(saved,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
        install_exporter(proj);proj.rename(dst)
    return dict(meta,ok=True,project=str(dst),scope='layout',**{'pass':True})


def load_brief(path):
    file=Path(path).absolute()
    data=json.loads(file.read_text(encoding='utf-8-sig'))
    if not isinstance(data,dict): raise ValueError('BAD_BRIEF')
    if data.get('image'): data['image']=str(file.parent/data['image'])
    return data


COMPOSE_SCHEMA = {
    "name": "compose.py", "description": "离线简报构图：生成可编辑的纯字/图文分栏/满版海报与缩略图",
    "usage": "compose.py --brief <brief.json> --output <project_dir>",
    "args": {"--brief": "输入简报 JSON 文件路径（必填）；无值时作为紧凑输出开关",
             "--output": "目标工程目录（必填）"},
    "flags": ["--schema", "--example", "--compact"],
    "output": {"ok": "bool", "pass": "bool", "project": "str", "export": "str"},
    "exit_codes": {"0": "成功", "1": "构图失败"},
}
COMPOSE_EXAMPLE = {
    "command": "python scripts/compose.py --brief brief.json --output ./my_project",
    "brief": {"title": "光影", "width": 1080, "height": 1440, "layout": "split", "focus": [0.3, 0.4]},
    "contract": ["python scripts/compose.py --schema", "python scripts/compose.py --example"],
}

def main():
    if hasattr(sys.stdout,'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    from _cli_contract import prehandle_argv, emit_json
    handled, argv, flags = prehandle_argv(list(sys.argv[1:]), script='compose.py',
                                          schema=COMPOSE_SCHEMA, example=COMPOSE_EXAMPLE,
                                          brief_takes_value=True)
    if handled is not None: return handled
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--brief',required=True);p.add_argument('--output',required=True);a=p.parse_args(argv)
    try: result=compose(load_brief(a.brief),a.output)
    except Exception as e: result={'ok':False,'pass':False,'error':str(e)[:160] if isinstance(e,ValueError) else type(e).__name__}
    emit_json(result, brief=bool(flags.get('brief')));return 0 if result['ok'] else 1


if __name__=='__main__':sys.exit(main())
