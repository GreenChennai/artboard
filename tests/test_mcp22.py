import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT/'mcp/artboard-mcp/src/artboard_mcp/server.py'
V = 'io.modelcontextprotocol/protocolVersion'
CAP = 'io.modelcontextprotocol/clientCapabilities'
MODERN = {V:'2026-07-28', CAP:{}}
SENTINEL = 'PRIVATE-TEST-44c9'


def req(i, method, **args):
    return dict(jsonrpc='2.0', id=i, method=method, params=args)


def call(i, name, **args):
    return req(i, 'tools/call', name=name, arguments=args, _meta=MODERN)


class MCP(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'本地 测试'
        self.root.mkdir()

    def send(self, *msgs):
        lines = ''.join((m if isinstance(m,str) else json.dumps(m))+'\n' for m in msgs)
        env = dict(os.environ, ARTBOARD_MCP_ROOT=str(self.root), ARTBOARD_MCP_NETWORK='0', ARTBOARD_PEXELS_KEY=SENTINEL)
        r = subprocess.run([sys.executable,'-I','-B',str(SERVER)],input=lines.encode(),env=env,capture_output=True,timeout=150)
        self.assertNotIn(SENTINEL.encode(), r.stderr+r.stdout)
        self.assertEqual(r.returncode,0,r.stderr[:400]);self.assertFalse(r.stderr,r.stderr[:400])
        return [json.loads(l) for l in r.stdout.splitlines()]

    def test_stdio(self):
        out = self.send(req(1,'initialize',protocolVersion='2024-11-05'),req(2,'initialize',protocolVersion='2025-11-25'),
                        req(3,'initialize',protocolVersion='unknown'),req(4,'server/discover',_meta=MODERN),
                        req(5,'tools/list',_meta=MODERN), {'jsonrpc':'2.0','method':'ping'},
                        'bad-json', [], req(6,'tools/list',_meta={V:'unknown',CAP:{}}),
                        call(7,'no_tool'), call(8,'assets_plan',brief=False),req(9,'tools/list',_meta=MODERN))
        self.assertEqual(self.send(req(1,'initialize',protocolVersion='2024-11-05'),'bad-json',req(10,'ping'))[-1]['result'],{})
        self.assertEqual([r['result']['protocolVersion'] for r in out[:3]], ['2024-11-05','2025-11-25','2025-11-25'])
        version = json.loads((ROOT/'tools/studio/frontend/package.json').read_text(encoding='utf-8'))['version']
        self.assertEqual(out[0]['result']['serverInfo'], {'name':'artboard-mcp','version':version})
        self.assertIn('2026-07-28',out[3]['result']['supportedVersions'])
        self.assertIn('io.modelcontextprotocol/serverInfo',out[3]['result']['_meta'])
        self.assertEqual(len({t['name'] for t in out[4]['result']['tools']}),11)
        self.assertEqual([x['id'] for x in out[5:]], [None,None,6,7,8,9]);self.assertTrue(all('error' in r for r in out[5:10]))
        self.assertEqual(out[-1]['result']['resultType'],'complete')
        self.assertIn('error',self.send(req(1,'server/discover',_meta=MODERN),req(2,'tools/list'))[-1])

    def test_authorization(self):
        outdir = self.root.parent/'outside';outdir.mkdir()
        if os.name=='nt': subprocess.check_call(['cmd','/c','mklink','/J',str(self.root/'link'),str(outdir)],stdout=subprocess.DEVNULL)
        else: (self.root/'link').symlink_to(outdir,target_is_directory=True)
        bad = self.root/'tampered';(bad/'src').mkdir(parents=True)
        (bad/'src/index.html').write_text('<script>fetch("https://invalid.invalid")</script>')
        (bad/'project.json').write_text(json.dumps({'skill_dir':SENTINEL,'created_by':'artboard.compose'}))
        out=self.send(call(1,'artboard_compose',brief={'title':'A'},output='link/new'),
                      call(2,'artboard_compose',brief={'title':'A'},output='../outside/new'),
                      call(3,'artboard_export',project='tampered',output='a.png'),
                      call(4,'artboard_capabilities'),call(5,'assets_dedupe',dir='link'),
                      call(6,'artboard_export',project='tampered',output='x.png',kiln=SENTINEL))
        self.assertTrue(out[3]['result']['isError'] is False)
        self.assertTrue(all(r['result']['isError'] for r in [*out[:3],out[4]]))
        self.assertIn('error',out[5]);self.assertEqual(list(outdir.iterdir()),[])
        # 旧版尚有凭据路径时绝不实际调用。
        self.assertNotIn('fetch_cookie(',SERVER.read_text(encoding='utf8'))
        self.assertIn('LOCAL_SETTINGS_ONLY',str(self.send(call(7,'assets_cookie',site='huaban'))))

    def test_cli_projects_rebuild(self):
        from PIL import Image
        for ext in ('type','jpeg','png','webp'):
            with self.subTest(ext=ext):
                brief=dict(title='光影',width=540,height=720,private_note=SENTINEL)
                project=self.root/ext
                if ext!='type':
                    img=self.root.parent/('photo.'+ext)
                    Image.new('RGB',(640,480),'steelblue').save(img)
                    brief.update(image=str(img),layout='split',focus=[.3,.4])
                infile=self.root/'input.json'; infile.write_text(json.dumps(brief))
                run=subprocess.run([sys.executable,'-I','-B',str(ROOT/'scripts/compose.py'),'--brief',str(infile),'--output',str(project)],capture_output=True)
                self.assertEqual(run.returncode,0,(run.stdout,run.stderr))
                result=self.send(call(1,'artboard_check_design',project=ext),call(2,'artboard_export',project=ext,output='check.png'))
                self.assertEqual([r['result']['isError'] for r in result],[False,False],result)
                saved=(project/'brief.json').read_text(encoding='utf8')
                self.assertNotIn(SENTINEL,saved)
                self.assertEqual(json.loads(saved).get('image'),None if ext=='type' else 'src/visual.png')
                output=project/'export/check.png'; original=output.read_bytes()
                self.assertTrue(original.startswith(b'\x89PNG'))
                with (project/'src/index.html').open('a') as html: html.write('<script>throw Error()</script>')
                bad=self.send(call(3,'artboard_export',project=ext,output='check.png',overwrite=True))
                self.assertIn('UNTRUSTED_HTML',str(bad))
                self.assertEqual(original,output.read_bytes())

    def test_workflow(self):
        shutil.copytree(ROOT/'docs/samples/v22/loop',self.root/'loop')
        a=dict(project='poster',output='poster.png')
        out=self.send(call(1,'artboard_compose',brief={'title':'光影','width':540,'height':720},output='poster'),
                      call(2,'artboard_check_design',project='poster'),call(3,'artboard_export',**a),
                      call(4,'artboard_export',**a),call(5,'artboard_check_motion',project='loop'),req(6,'tools/list',_meta=MODERN))
        self.assertEqual([x['result'].get('isError',False) for x in out],[False,False,False,True,False,False],out)
        p=self.root/'poster/export/poster.png';old=p.read_bytes();self.assertTrue(old.startswith(b'\x89PNG'))
        with (self.root/'poster/src/index.html').open('a') as f: f.write('<img src="file:///outside.png">')
        self.assertTrue(self.send(call(7,'artboard_export',overwrite=True,**a))[0]['result']['isError'])
        self.assertEqual(p.read_bytes(),old)
