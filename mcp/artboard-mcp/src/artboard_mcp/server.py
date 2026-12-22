"""本机 stdio 工具注册表。只分派已声明的参数和受信任的业务函数。"""
import contextlib
import io
import json
import math
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import workspace as ws
import compose as compose_mod
import plan
import sources
import capabilities

MOOD_ENUM = compose_mod.MOOD_ENUM

from context_engine import PRODUCT_VERSION
SERVER_INFO={'name':'artboard-mcp','version':PRODUCT_VERSION}
PROFILE=(os.environ.get('ARTBOARD_MCP_PROFILE') or 'full').strip().lower()
if PROFILE not in ('full','compact'): PROFILE='full'
JOBS={}
JOB_ORDER=[]
JOB_SEQ=0
JOB_LIMIT=100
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
        if not isinstance(value,dict): return False
        if 'properties' not in schema: return True
        props=schema['properties']
        return (set(schema.get('required',[]))<=value.keys()<=props.keys()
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


brief=obj({**dict.fromkeys(('title','body','source','subtitle','kicker','image','brand','style'),TEXT),
           'layout':dict(TEXT,enum=['type','split','cover']),
           'mood':dict(TEXT,enum=MOOD_ENUM),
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

# ---- Compact profile: 4 aggregate tools over the same REGISTRY ----------------
ANY_OBJECT={'type':'object','additionalProperties':True}
COMPACT_SCHEMAS={
    'artboard_find':obj(dict(query=TEXT,group=TEXT,limit=integer(1,50))),
    'artboard_info':obj(dict(name=TEXT),'name'),
    'artboard_execute':obj(dict(tool=TEXT,arguments=ANY_OBJECT),'tool'),
    'artboard_job':obj(dict(id=TEXT)),
}
COMPACT_DESC={
    'artboard_find':'按关键词/分组检索可用工具与摘要；不执行。',
    'artboard_info':'按工具名返回完整 description + inputSchema。',
    'artboard_execute':'按 tool + arguments 路由并校验执行 REGISTRY 中任意工具；返回结果带 jobId。',
    'artboard_job':'按 id 查询或列举近期 artboard_execute / tools/call 调用状态。',
}
COMPACT_ORDER=['artboard_find','artboard_info','artboard_execute','artboard_job']
COMPACT_TOOLS=[dict(name=k,description=COMPACT_DESC[k],inputSchema=COMPACT_SCHEMAS[k]) for k in COMPACT_ORDER]


def active_tools():
    return COMPACT_TOOLS if PROFILE=='compact' else TOOLS


def _record_job(tool,name_args,result,elapsed_ms):
    global JOB_SEQ
    JOB_SEQ+=1
    jid=f'job-{JOB_SEQ:04d}'
    ok=bool(result.get('ok')) and result.get('pass') is not False
    rec=dict(id=jid,tool=tool,ok=ok,error=result.get('error'),startedAt=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
             elapsedMs=round(elapsed_ms,2),durationMs=round(elapsed_ms,2),profile=PROFILE,
             arguments=name_args,result=result)
    JOBS[jid]=rec; JOB_ORDER.append(jid)
    while len(JOB_ORDER)>JOB_LIMIT:
        old=JOB_ORDER.pop(0); JOBS.pop(old,None)
    return jid


def _find_tools(args):
    q=str(args.get('query','') or '').strip().lower()
    group=str(args.get('group','') or '').strip().lower()
    limit=int(args.get('limit',50) or 50)
    hits=[]
    for name,(desc,schema,_) in REGISTRY.items():
        g=name.split('_',1)[0]
        if group and g!=group: continue
        hay=f'{name} {desc} {g}'.lower()
        if q and q not in hay: continue
        hits.append(dict(name=name,group=g,summary=desc,
                         required=list(schema.get('required',[])),
                         properties=list(schema.get('properties',{}).keys())))
    return dict(ok=True,tool='artboard_find',query=q,group=group,total=len(REGISTRY),count=len(hits),tools=hits[:limit])


def _info_tool(args):
    name=args.get('name')
    entry=REGISTRY.get(name)
    if entry is None: return dict(ok=False,error='UNKNOWN_TOOL',name=name,hint='先调用 artboard_find 检索工具名')
    desc,schema,_=entry
    return dict(ok=True,tool='artboard_info',name=name,group=name.split('_',1)[0],
                description=desc,inputSchema=schema,
                required=list(schema.get('required',[])),properties=list(schema.get('properties',{}).keys()))


def _execute_tool(args):
    tool=args.get('tool'); arguments=args.get('arguments')
    if arguments is None: arguments={}
    t0=time.perf_counter()
    result=call_tool(tool,arguments)
    elapsed=(time.perf_counter()-t0)*1000
    jid=_record_job(tool,arguments,result,elapsed) if isinstance(result,dict) else None
    out=dict(result) if isinstance(result,dict) else dict(ok=bool(result),result=result)
    if jid: out['jobId']=jid
    out['tool']=tool
    return out


def _job_tool(args):
    jid=args.get('id')
    if jid:
        rec=JOBS.get(jid)
        if rec is None: return dict(ok=False,error='JOB_NOT_FOUND',id=jid,count=len(JOBS))
        return dict(ok=True,tool='artboard_job',job=rec)
    jobs=[]
    for k in reversed(JOB_ORDER):
        r=JOBS.get(k) or {}
        jobs.append(dict(id=r.get('id'),tool=r.get('tool'),ok=r.get('ok'),error=r.get('error'),
                         elapsedMs=r.get('elapsedMs'),startedAt=r.get('startedAt')))
    return dict(ok=True,tool='artboard_job',count=len(jobs),jobs=jobs)


COMPACT_HANDLERS={'artboard_find':_find_tools,'artboard_info':_info_tool,
                  'artboard_execute':_execute_tool,'artboard_job':_job_tool}


def dispatch_tool(name,args):
    if PROFILE=='compact':
        fn=COMPACT_HANDLERS.get(name)
        if fn is None: return dict(ok=False,error='UNKNOWN_TOOL')
        if not isinstance(args,dict) or not valid(args,COMPACT_SCHEMAS[name]):
            return dict(ok=False,error='INVALID_PARAMS')
        try:
            with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                return fn(args)
        except Exception:
            return dict(ok=False,error='TOOL_FAILED')
    result=call_tool(name,args)
    if name in REGISTRY and isinstance(args,dict) and result.get('error') not in ('UNKNOWN_TOOL','INVALID_PARAMS'):
        _record_job(name,args,result,0.0)
    return result


def call_tool(name,args):
    if not isinstance(name,str) or name not in REGISTRY: return dict(ok=False,error='UNKNOWN_TOOL')
    _,schema,fn=REGISTRY[name]
    if not valid(args,schema): return dict(ok=False,error='INVALID_PARAMS')
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return fn(**args)
    except ws.Refused as e: return dict(ok=False,error=str(e))
    except ValueError as e: return dict(ok=False,error=str(e)[:160])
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
    elif method=='tools/list': result=dict(tools=active_tools())
    elif method=='tools/call':
        out=dispatch_tool(params.get('name'),params.get('arguments',{}))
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


def _parse_profile(argv):
    global PROFILE
    rest=[];i=0
    while i<len(argv):
        a=argv[i]
        if a=='--profile' and i+1<len(argv):
            p=argv[i+1].strip().lower();PROFILE=p if p in ('full','compact') else 'full';i+=2;continue
        if a.startswith('--profile='):
            p=a.split('=',1)[1].strip().lower();PROFILE=p if p in ('full','compact') else 'full';i+=1;continue
        rest.append(a);i+=1
    return rest


def main(argv=None):
    argv=_parse_profile(list(sys.argv[1:] if argv is None else argv))
    if not argv: return serve_stdio()
    if argv==['docs']:
        print('| 工具 | 用途 | 参数（* 必填） |\n|---|---|---|')
        for t in active_tools():
            s=t['inputSchema']; req=s.get('required',[])
            names=', '.join(k+('*' if k in req else '') for k in s.get('properties',{}))
            print(f"| `{t['name']}` | {t['description']} | {names} |")
        return 0
    if argv==['tools']: data=dict(ok=True,profile=PROFILE,tools=[t['name'] for t in active_tools()])
    elif argv[0]=='call' and len(argv) in (2,3):
        try: data=dispatch_tool(argv[1],json.loads(argv[2]) if len(argv)>2 else {})
        except (ValueError,RecursionError): data=dict(ok=False,error='INVALID_PARAMS')
    else: data=dict(ok=False,error='USAGE')
    print(json.dumps(data,ensure_ascii=False));return 0 if data.get('ok') and data.get('pass') is not False else 1


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    sys.exit(main())
