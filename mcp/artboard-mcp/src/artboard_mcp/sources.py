"""复用公开素材搜索；对外结果和下载按域名、字节预算与真实编码限制。"""
from http.client import HTTPSConnection
import io
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
import workspace as ws
import fetch_asset as fa
import bridge

CDNS={'images.pexels.com','cdn.pixabay.com','i.pinimg.com','gd-hbimg.huaban.com','gd-hbimg-other.huaban.com'}
SITES={'www.pexels.com','pexels.com','pixabay.com','www.pinterest.com','huaban.com','www.iconfont.cn','www.svgrepo.com','iconify.design'}


def enabled():
    ws.require(os.environ.get('ARTBOARD_MCP_NETWORK')=='1','NETWORK_DISABLED')


def clean_url(value,allowed):
    if not isinstance(value,str) or len(value)>2048 or '\\' in value: return ''
    u=urlsplit(value)
    if u.scheme!='https' or u.netloc not in allowed or not u.path.startswith('/') or u.path.startswith('//'): return ''
    return 'https://'+u.netloc+u.path


def candidate(c,source):
    url=clean_url(c.get('url'),CDNS)
    if not url: return None
    return dict(source=source,url=url,thumbnail=clean_url(c.get('thumbnail'),CDNS) or url,
                page_url=clean_url(c.get('page_url') or c.get('link'),SITES),
                license='待核对' if source=='bridge' else str(c.get('license') or '待核对')[:160],
                author=str(c.get('author') or '')[:120] if source!='bridge' else '',risk=True)


def public_search(query,sources=None,orientation='',limit=6,image_type='photo'):
    enabled();order=sources or ['pexels','pixabay']
    ws.require(set(order)<={'pexels','pixabay'},'SOURCE_NOT_ALLOWED')
    hits=[]
    for source in order:
        for c in fa.SOURCES[source](query,limit,orientation,image_type):
            item=candidate(c,source)
            if item: hits.append(item)
        if len(hits)>=limit: break
    return dict(ok=bool(hits),items=hits[:limit],error=None if hits else 'NO_RESULTS')


def collect(url='',scroll=True,pages=1,limit=50,min_px=120):
    enabled();ws.require(os.environ.get('ARTBOARD_MCP_BRIDGE')=='1','BRIDGE_DISABLED')
    if url: ws.require(clean_url(url,SITES)==url)
    data=bridge.fetch_page(url,scroll,limit,pages);hits=[]
    for c in data.get('items',[])[:limit]:
        if min_px and any(0<int(c.get(k) or 0)<min_px for k in ('w','h')): continue
        item=candidate(c,'bridge')
        if item: hits.append(item)
    return dict(ok=bool(hits),items=hits,error=None if hits else 'NO_BRIDGE_RESULTS')


def download(items,theme):
    from PIL import Image
    enabled();root=ws.authorized();parent=ws.local(root,'materials');dest=ws.local(parent,theme,single=True)
    ws.require(not dest.exists(),'DESTINATION_EXISTS')
    urls=[clean_url(c['url'],CDNS) for c in items]
    ws.require(all(urls),'SOURCE_NOT_ALLOWED')
    parent.mkdir(exist_ok=True);files=[];rows=['# CREDITS','']
    with tempfile.TemporaryDirectory(dir=parent) as d:
        folder=Path(d)/'images';folder.mkdir()
        for i,(url,c) in enumerate(zip(urls,items),1):
            u=urlsplit(url);conn=HTTPSConnection(u.netloc,timeout=20)
            try:
                conn.request('GET',u.path);r=conn.getresponse();ws.require(r.status==200,'HTTP_FAILED')
                data=r.read(12*1024*1024+1);ws.require(len(data)<=12*1024*1024,'TOO_LARGE')
            finally: conn.close()
            name=fa.RISK_PREFIX+f'asset-{i:02d}.png'
            with Image.open(io.BytesIO(data),formats=['PNG','JPEG','WEBP']) as im:
                ws.require(im.width*im.height<=24000000,'TOO_LARGE')
                im.convert('RGBA').save(folder/name)
            page=clean_url(c.get('page_url'),SITES) or url
            rows.append(f'- {name} | {u.netloc} | 授权待核对 | {page}')
            files.append(dict(file=(dest/name).relative_to(root).as_posix(),risk=True,source=u.netloc,page_url=page,license='待核对'))
        (folder/'CREDITS.md').write_text('\n'.join(rows)+'\n',encoding='utf8')
        ws.require(ws.local(root,'materials/'+theme)==dest and not dest.exists());folder.rename(dest)
    return dict(ok=True,files=files,risk_files=files,credits=(dest/'CREDITS.md').relative_to(root).as_posix(),errors=[])
