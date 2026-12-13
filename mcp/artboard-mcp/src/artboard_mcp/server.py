"""本机 stdio 工具注册表。只分派已声明的参数和受信任的业务函数。"""
import contextlib
import io
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import workspace as ws
import plan
import sources
import capabilities

SERVER_INFO={'name':'artboard-mcp','version':'2.2.1'}
LEGACY=['2024-11-05','2025-11-25']
MODERN='2026-07-28'
PREFIX='io.modelcontextprotocol/'
VERSION=PREFIX+'protocolVersion'
CAPS=PREFIX+'clientCapabilities'
TEXT={'type':'string','maxLength':5000}
BOOL={'type':'boolean'}


def obj(props, *required):
    return dict(type='object',properties=props,additionalProperties=False,required=list(required))


def arr(item,maximum,minimum=1):
    return dict(type='array',items=item,maxItems=maximum,minItems=minimum)


def integer(lo,hi):
    return dict(type='integer',minimum=lo,maximum=hi)


def valid(value,schema):
    t=schema['type']
    if t=='object':
        props=schema['properties']
        return (isinstance(value,dict) and set(schema['required'])<=value.keys()<=props.keys()
                and all(valid(v,props[k]) for k,v in value.items()))
    if t=='array':
        return (isinstance(value,list) and schema['minItems']<=len(value)<=schema['maxItems']
                and all(valid(x,schema['items']) for x in value))
    if t=='string':
        return isinstance(value,str) and len(value)<=schema['maxLength'] and ('enum' not in schema or value in schema['enum'])
    if t=='boolean': return type(value) is bool
    return (type(value) in ((int,) if t=='integer' else (int,float)) and
            schema['minimum']<=value<=schema['maximum'] and math.isfinite(value))


def machine():
    data=capabilities.detect()
    return dict(ok=True,bins=data['bins'],libs=data['libs'],workspace=bool(os.environ.get('ARTBOARD_MCP_ROOT')),
                network=os.environ.get('ARTBOARD_MCP_NETWORK')=='1',render_scope=['compose','loop','scene'])


def cookie(site):
    return dict(ok=False,error='LOCAL_SETTINGS_ONLY',hint='请在本机配置编辑器中管理授权；MCP 不读取、保存或返回登录凭据。')


brief=obj({**dict.fromkeys(('title','body','source','subtitle','kicker','image','brand','style','layout'),TEXT),
           'width':integer(300,4096),'height':integer(300,4096),'focus':arr(dict(type='number',minimum=0,maximum=1),2,2),
           'mask':BOOL,'texture':BOOL,'require_photo':BOOL},'title')
item=obj({**dict.fromkeys(('id','url','page_url','source','author','license','thumbnail','title'),TEXT),'risk':BOOL},'url')
REGISTRY={
    'assets_plan':('判定是否配图，不联网',obj(dict(brief=TEXT,category=TEXT,style=TEXT,need=dict(TEXT,enum=['','yes','no'])),'brief'),lambda **kw: dict(ok=True,**plan.plan(**kw))),
    'assets_search':('授权后检索公开图库',obj(dict(query=TEXT,sources=arr(TEXT,4),orientation=TEXT,limit=integer(1,50),image_type=TEXT),'query'),sources.public_search),
    'assets_fetch_page':('经已连接的本机 Bridge 采集候选',obj(dict(url=TEXT,scroll=BOOL,pages=integer(1,5),limit=integer(1,50),min_px=integer(0,8192))),sources.collect),
    'assets_download':('许可图床下载到新素材主题并登记来源',obj(dict(theme=TEXT,items=arr(item,20)),'theme','items'),sources.download),
    'assets_cookie':('仅提供本机授权迁移指引',obj(dict(site=dict(TEXT,enum=['huaban','iconfont','pinterest'])),'site'),cookie),
    'assets_dedupe':('工作区内图片查重，只报告',obj(dict(dir=TEXT,files=arr(TEXT,256),threshold=integer(0,64))),ws.images),
    'artboard_capabilities':('脱敏探测本机依赖',obj({}),machine),
    'artboard_compose':('在工作区新建可编辑版式',obj(dict(brief=brief,output=TEXT),'brief','output'),ws.new_project),
    'artboard_check_design':('检查可重建的平面工程',obj(dict(project=TEXT),'project'),ws.inspect_project),
    'artboard_check_motion':('检查内置动效样例的本地副本',obj(dict(project=TEXT),'project'),lambda project: ws.inspect_project(project,motion=True)),
    'artboard_export':('导出至工程 export 目录，output 只填文件名',obj(dict(project=TEXT,output=TEXT,overwrite=BOOL),'project','output'),ws.export_project),
}
TOOLS=[dict(name=k,description=d,inputSchema=s) for k,(d,s,_) in REGISTRY.items()]


def call_tool(name,args):
    if not isinstance(name,str) or name not in REGISTRY: return dict(ok=False,error='UNKNOWN_TOOL')
    _,schema,fn=REGISTRY[name]
    if not valid(args,schema): return dict(ok=False,error='INVALID_PARAMS')
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return fn(**args)
    except ws.Refused as e: return dict(ok=False,error=str(e))
    except Exception: return dict(ok=False,error='TOOL_FAILED')


def error(mid,code,text,**fields):
    return dict(jsonrpc='2.0',id=mid,error=dict(code=code,message=text,**fields))


def handle(msg,session=None):
    if session is None: session={}
    if not isinstance(msg,dict) or msg.get('jsonrpc')!='2.0' or not isinstance(msg.get('method'),str):
        return error(None,-32600,'请求格式无效')
    if 'id' not in msg: return None
    mid=msg['id'];method=msg['method'];params=msg.get('params',{})
    if type(mid) not in (int,str): return error(None,-32600,'请求编号无效')
    if not isinstance(params,dict) or not isinstance(params.get('_meta',{}),dict): return error(mid,-32602,'参数无效')
    meta=params.get('_meta',{})
    modern=VERSION in meta or CAPS in meta or method=='server/discover'
    if modern:
        if meta.get(VERSION)!=MODERN:
            import re
            v=meta.get(VERSION)
            requested=v if isinstance(v,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',v) else ''
            return error(mid,-32022,'不支持的协议版本',data={'requested':requested,'supported':[MODERN,*reversed(LEGACY)]})
        if not isinstance(meta.get(CAPS),dict): return error(mid,-32602,'缺少客户端能力声明')
        session['modern']=True
    elif method=='initialize': session['modern']=False
    elif session.get('modern'): return error(mid,-32602,'缺少逐请求元数据')
    if method=='initialize' and not modern:
        version=params.get('protocolVersion',LEGACY[0])
        result=dict(protocolVersion=version if version in LEGACY else LEGACY[-1],capabilities={'tools':{}},serverInfo=SERVER_INFO)
    elif method=='server/discover': result=dict(supportedVersions=[MODERN,*reversed(LEGACY)],capabilities={'tools':{}})
    elif method=='ping' and not modern: result={}
    elif method=='tools/list': result=dict(tools=TOOLS)
    elif method=='tools/call':
        out=call_tool(params.get('name'),params.get('arguments',{}))
        if out.get('error') in ('UNKNOWN_TOOL','INVALID_PARAMS'): return error(mid,-32602,out['error'])
        result=dict(content=[dict(type='text',text=json.dumps(out,ensure_ascii=False,allow_nan=False))],
                    isError=not out.get('ok') or out.get('pass') is False)
    else: return error(mid,-32601,'未知方法')
    if modern: result.update(resultType='complete',_meta={PREFIX+'serverInfo':SERVER_INFO})
    return dict(jsonrpc='2.0',id=mid,result=result)


def serve_stdio():
    session={};stream=sys.stdin.buffer;limit=1024*1024
    while raw:=stream.readline(limit+1):
        try:
            if len(raw)>limit:
                while raw and not raw.endswith(b'\n'): raw=stream.readline(limit+1)
                raise ValueError()
            response=handle(json.loads(raw.decode('utf8')),session)
            if response is None: continue
            line=json.dumps(response,allow_nan=False)
        except (ValueError,UnicodeError,RecursionError): line=json.dumps(error(None,-32700,'JSON 解析失败'))
        except Exception: line=json.dumps(error(None,-32603,'处理失败'))
        print(line,flush=True)
    return 0


def main(argv=None):
    argv=sys.argv[1:] if argv is None else argv
    if not argv: return serve_stdio()
    if argv==['docs']:
        print('| 工具 | 用途 | 参数（* 必填） |\n|---|---|---|')
        for t in TOOLS:
            s=t['inputSchema']; names=', '.join(k+('*' if k in s['required'] else '') for k in s['properties'])
            print(f"| `{t['name']}` | {t['description']} | {names} |")
        return 0
    if argv==['tools']: data=dict(ok=True,tools=list(REGISTRY))
    elif argv[0]=='call' and len(argv) in (2,3):
        try: data=call_tool(argv[1],json.loads(argv[2]) if len(argv)>2 else {})
        except (ValueError,RecursionError): data=dict(ok=False,error='INVALID_PARAMS')
    else: data=dict(ok=False,error='USAGE')
    print(json.dumps(data,ensure_ascii=False));return 0 if data.get('ok') and data.get('pass') is not False else 1


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    sys.exit(main())
