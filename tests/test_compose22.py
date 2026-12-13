import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from _runtime import tool
from pack import untrusted_project_source_links


class Compose(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.img=self.root/'图 片.png'
        Image.new('RGB',(480,320),'steelblue').save(self.img)

    def compose(self,brief,folder='new'):
        f=self.root/'b.json'; f.write_text(json.dumps(brief),encoding='utf8')
        r=subprocess.run([sys.executable,str(ROOT/'scripts/compose.py'),'--brief',str(f),'--output',str(self.root/folder)],capture_output=True)
        self.assertTrue(r.stdout,r.stderr)
        return json.loads(r.stdout)

    def test_reflow(self):
        title='江上，<A&B>「再见」'
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=tool('chromium'))
            for layout in ('type','split','cover'):
                for w,h in ((540,720),(540,540),(960,540)):
                    name=layout+str(w+h)
                    data=self.compose(dict(title=title,width=w,height=h,body='沿江。\nBetween two banks.',layout=layout,image=str(self.img),focus=[.82,.33]),name)
                    self.assertTrue(data['ok'],data)
                    p=b.new_page(viewport={'width':w,'height':h});p.goto((self.root/name/'src/index.html').as_uri())
                    self.assertEqual(p.locator('h1').text_content(),title)
                    self.assertTrue(p.evaluate('document.body.scrollWidth<=innerWidth && document.body.scrollHeight<=innerHeight'))
                    self.assertTrue(data['pass'] and data['focus_visible']);p.close()
            b.close()

    def test_long_title(self):
        self.assertEqual(self.compose(dict(title='长标题'*200,width=540,height=540))['error'],'TEXT_OVERFLOW')
        self.assertEqual(self.compose(dict(title='实拍',require_photo=True))['error'],'IMAGE_REQUIRED')
        self.assertEqual(self.compose(dict(title='可无图',layout='split'))['layout'],'type')

    def scaffold(self, name, *args):
        return subprocess.run([sys.executable,'-B',str(ROOT/'scripts/scaffold.py'),name,'--fonts','smiley-sans',*args],
                              env=dict(os.environ,ARTBOARD_STUDIO=str(self.root)),capture_output=True)

    def test_force_rejects_linked_writes_before_mkdir(self):
        from junction import create_junction
        for i,rel in enumerate(('', 'src','export','src/vendor','src/fonts','src/fonts/smiley-sans','project.json','src/index.html')):
            with self.subTest(path=rel):
                name='p'+str(i); proj=self.root/name; outside=self.root/('guard'+str(i)); outside.mkdir()
                sentinel=outside/'index.html'; sentinel.write_bytes(b'keep')
                dest=proj/rel; dest.parent.mkdir(exist_ok=True,parents=True)
                if dest.suffix: os.link(sentinel,dest)
                else: create_junction(str(dest),str(outside))
                args=['--force']+(['--embed-fonts'] if i>=3 else [])
                run=self.scaffold(name,*args)
                self.assertEqual(sentinel.read_bytes(),b'keep')
                self.assertEqual(list(outside.iterdir()),[sentinel])
                self.assertFalse((proj/'export').exists() if rel!='export' else (proj/'src').exists())
                self.assertNotEqual(run.returncode,0)
                self.assertEqual(json.loads(run.stdout)['error'],'UNSAFE_TARGET')

    def test_force_preserves_readonly_assets(self):
        for args in [(),('--force',)]:
            r=self.scaffold('readonly',*args)
            self.assertEqual(r.returncode,0,(r.stdout,r.stderr))
        self.assertFalse(untrusted_project_source_links(str(self.root/'readonly/src')))

    def test_portable(self):
        env=dict(os.environ,ARTBOARD_STUDIO=str(self.root))
        subprocess.check_call([sys.executable,str(ROOT/'scripts/scaffold.py'),'old','--embed-fonts','--fonts','smiley-sans'],env=env,stdout=subprocess.DEVNULL)
        dest=self.root/'迁移 后'; shutil.move(self.root/'old',dest)
        src=dest/'src'; self.assertTrue(list((src/'fonts/smiley-sans').glob('*.ttf')))
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=tool('chromium')); p=b.new_page();p.goto((src/'index.html').as_uri())
            p.add_script_tag(url='vendor/motion_lib.js');p.add_script_tag(url='vendor/artboard-clock.js')
            self.assertTrue(p.evaluate('async()=>{await Promise.all([...document.fonts].map(f=>f.load()));return !!(window.ABMotion && window.__ab && document.fonts.size)}'));b.close()
        if os.name=='nt': subprocess.check_call(['cmd','/c','mklink','/J',str(src/'escape'),str(self.root)],stdout=subprocess.DEVNULL)
        else: (src/'escape').symlink_to(self.root,target_is_directory=True)
        self.assertIn('escape',untrusted_project_source_links(str(src)))
