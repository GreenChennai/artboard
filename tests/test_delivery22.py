import contextlib, io, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import _proc, export


class Delivery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root/'测试 海报.html'
        self.src.write_text('<style>body{margin:0;background:red}</style>', encoding='utf8')
        self.dst = self.root/'poster.png'

    def run_cli(self, fake, *extra):
        argv = ['export.py','--source',str(self.src),'--output',str(self.dst),'--width','320','--height','240',*extra]
        buf = io.StringIO()
        with patch.object(sys,'argv',argv), patch.object(export,'find_kiln',return_value='mock'), patch.object(export,'_supports',return_value=True), patch.object(export,'run_tree',fake), contextlib.redirect_stdout(buf):
            rc = export.main()
        return rc, json.loads(buf.getvalue().splitlines()[-1])

    def test_standalone_requires_explicit_engine(self):
        import export_local
        src=self.root/'src';src.mkdir()
        (src/'index.html').write_text('<p>Test</p>')
        planted=self.root/'VellumBench/dist/Kiln-noGUI-CLI.exe'
        planted.parent.mkdir(parents=True);planted.touch()
        with patch.dict(os.environ,{'ARTBOARD_HOME':'','ARTBOARD_KILN_CLI':''}), \
                patch.object(export_local,'__file__',str(src/'导出.py')), \
                patch.object(subprocess,'run',side_effect=AssertionError('工程不得选择引擎')), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(export_local.main(),2)
        self.assertFalse((src/'导出').exists())

    def test_output_junction(self):
        outside=self.root/'outside'; outside.mkdir(); link=self.root/'link'
        if os.name=='nt': subprocess.check_call(['cmd','/c','mklink','/J',str(link),str(outside)],stdout=subprocess.PIPE)
        else: link.symlink_to(outside,target_is_directory=True)
        with self.assertRaises(OSError):
            stage,_=export._temporary_output_path(link/'nested'/'x.png')
            stage.cleanup()
        self.assertEqual(list(outside.iterdir()),[])

    def test_static_image_only(self):
        for fmt in ('PNG','JPG','PDF','SVG'):
            self.dst=self.root/('poster.'+fmt.lower())
            for color in ('white','gradient','red'):
                with self.subTest(fmt=fmt,color=color):
                    self.dst.write_bytes(b'old')
                    def fake(cmd,**kw):
                        out=Path(cmd[cmd.index('--output')+1])
                        if fmt=='SVG':
                            out.write_text('<svg viewBox="0 0 320 240"><rect width="320" height="240" fill="red"/></svg>')
                        else:
                            im=Image.linear_gradient('L').resize((320,240)).convert('RGB') if color=='gradient' else Image.new('RGB',(320,240),color)
                            im.save(out)
                        return SimpleNamespace(returncode=0,timed_out=False,stderr='',stdout=json.dumps(dict(ok=True,format=fmt)))
                    rc,data=self.run_cli(fake)
                    if color=='red' and fmt!='SVG':
                        self.assertEqual(rc,0,data)
                        self.assertTrue(data['pass'])
                    else:
                        self.assertNotEqual(rc,0,data)
                        self.assertEqual(self.dst.read_bytes(),b'old')
                        self.assertFalse(data['pass'])
                if fmt=='SVG': break

    def test_invisible_png_preserves_old(self):
        self.dst.write_bytes(b'old')
        def fake(cmd,**kw):
            Image.new('RGBA',(320,240),(255,0,0,0)).save(cmd[cmd.index('--output')+1])
            return SimpleNamespace(returncode=0,timed_out=False,stderr='',stdout='{"ok":true,"format":"PNG"}')
        rc,data=self.run_cli(fake)
        self.assertNotEqual(rc,0,data)
        self.assertEqual(self.dst.read_bytes(),b'old')

    def test_404_warning_scope(self):
        for message,missing in [('动画导出 404 帧',False),('耗时 1404 ms',False),('静态资源 404:image.png(浏览器车道;字体/脚本缺失会静默降级)',True)]:
            with self.subTest(message=message):
                self.dst.write_bytes(b'old')
                def fake(cmd,**kw):
                    Image.new('RGB',(320,240),'red').save(cmd[cmd.index('--output')+1])
                    return SimpleNamespace(returncode=0,timed_out=False,stderr=json.dumps(dict(domwarn=message)),stdout='{"ok":true,"format":"PNG"}')
                rc,data=self.run_cli(fake)
                if missing:
                    self.assertEqual(data['error'],'ASSET_MISSING')
                    self.assertEqual(self.dst.read_bytes(),b'old')
                else: self.assertEqual(rc,0,data)

    def test_wrong_nontext_frame(self):
        buf=io.BytesIO(); Image.new('RGB',(320,240),'red').save(buf,'PNG')
        page=SimpleNamespace(screenshot=buf.getvalue)
        actual=Image.new('RGB',(320,240),'white')
        self.assertNotEqual(export.delivery.compare_text(page,[],actual,True),'verified')

    def test_batch_commands(self):
        import make_bats as m
        steps=m.steps_for('', ['JPG'],False)
        self.assertEqual(steps,[('jpg',['--format','JPG'])])
        bat=m.build_bat('第一版&第二版',steps,320,240,1,False,True)
        self.assertIn('"第一版&第二版.html"',bat)
        self.assertNotIn('echo [JPG] 第一版&第二版',bat)
        self.assertNotIn('export_fallback.py',bat)
        with self.assertRaises(ValueError): m.steps_for('', ['bad'],False)

    def vector_cli(self, module, fake, *extra):
        buf=io.StringIO()
        argv=[module.__name__,'--source',str(self.src),'--outdir',str(self.root),*extra]
        with patch.object(sys,'argv',argv), patch.object(module,'find_kiln',return_value='mock',create=True), \
                patch.object(export,'find_kiln',return_value='mock'), patch.object(export,'run_tree',fake), \
                patch.object(subprocess,'run',fake), contextlib.redirect_stdout(buf):
            rc=module.main()
        return rc,json.loads(buf.getvalue().splitlines()[-1])

    def test_vector_batch_must_not_reuse_old(self):
        import ai_export,to_vector
        out=self.src.with_suffix('.svg')
        for module,flags in [(ai_export,['--svg']),(to_vector,['--formats','svg'])]:
            for mode in ('absent','protocol','wrong'):
                with self.subTest(module=module.__name__,mode=mode):
                    out.write_bytes(b'old')
                    def fake(cmd,**kw):
                        if mode!='absent': Path(cmd[cmd.index('--output')+1]).write_bytes(b'not svg')
                        return SimpleNamespace(returncode=0,timed_out=False,stderr='',stdout='{}' if mode=='protocol' else '{"ok":true,"format":"SVG"}')
                    rc,result=self.vector_cli(module,fake,*flags)
                    self.assertNotEqual(rc,0,result)
                    self.assertFalse(result['ok'])
                    self.assertEqual(out.read_bytes(),b'old')

    def test_vector_partial_failure(self):
        import ai_export
        def fake(cmd,**kw):
            fmt=cmd[cmd.index('--format')+1]
            if fmt=='SVG': Path(cmd[cmd.index('--output')+1]).write_text('<svg viewBox="0 0 320 240"><rect width="320" height="240" fill="red"/></svg>')
            return SimpleNamespace(returncode=0,timed_out=False,stderr='',stdout=json.dumps(dict(ok=True,format=fmt)))
        with patch.object(export.delivery,'content',return_value='no-visible-text'):
            rc,data=self.vector_cli(ai_export,fake)
        self.assertNotEqual(rc,0,data)
        self.assertEqual(data['failed'],['PDF'])
        self.assertEqual(len(data['made']),1)

    def test_reference_rejection_preserves_batch(self):
        import ai_export
        old=self.src.with_suffix('.pdf');old.write_bytes(b'old')
        ref=self.root/'ref.png';Image.new('RGB',(320,240),'black').save(ref)
        def fake(cmd,**kw):
            verify='--reference' in cmd
            if not verify: Image.new('RGB',(320,240),'red').save(cmd[cmd.index('--output')+1],'PDF')
            return SimpleNamespace(returncode=2 if verify else 0,timed_out=False,stderr='',stdout='mismatch' if verify else '{"ok":true,"format":"PDF"}')
        with patch.object(export.delivery,'content',return_value='no-visible-text'):
            rc,data=self.vector_cli(ai_export,fake,'--pdf','--reference',str(ref))
        self.assertNotEqual(rc,0,data)
        self.assertEqual(old.read_bytes(),b'old')
        self.assertEqual(data['made'],[])

    def test_reference_size_mismatch(self):
        import ai_fidelity
        ref=self.root/'ref.png';pdf=self.root/'proof.pdf'
        Image.new('RGB',(1,1),'red').save(ref)
        Image.new('RGB',(320,240),'red').save(pdf)
        with self.assertRaises(ValueError): ai_fidelity.score(ref,pdf)

    def test_wrong_multiboard_count(self):
        import ai_export
        out=self.src.with_suffix('.ai');out.write_bytes(b'old')
        def fake(cmd,**kw):
            output=Path(cmd[cmd.index('--output')+1])
            Image.new('RGB',(320,240),'red').save(output,'PDF')
            # 用等长注释模拟 AI 标志，保留单页 PDF 的真实交叉引用偏移。
            comment=b'created by Pillow PDF driver'
            output.write_bytes(output.read_bytes().replace(comment,b'AI8_CreatorVersion'.ljust(len(comment)),1))
            return SimpleNamespace(returncode=0,timed_out=False,stderr='',stdout='{"ok":true,"format":"AI"}')
        with patch.object(export.delivery,'content',return_value='no-visible-text'):
            rc,data=self.vector_cli(ai_export,fake,'--source',str(self.src),'--ai')
        self.assertNotEqual(rc,0,data)
        self.assertEqual(out.read_bytes(),b'old')
        self.assertIn('PAGE_COUNT',str(data))

    def test_eps_photo_placeholder_is_not_final(self):
        self.dst=self.root/'poster.eps'
        Image.new('RGB',(320,240),'red').save(self.root/'photo.png')
        self.src.write_text('<body style="margin:0"><img src="photo.png"></body>')
        self.dst.write_bytes(b'old')
        def fake(cmd,**kw):
            Path(cmd[cmd.index('--output')+1]).write_bytes(b'%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 320 240\n%%EOF\n')
            return SimpleNamespace(returncode=0,timed_out=False,stderr='',stdout='{"ok":true,"format":"EPS"}')
        rc,data=self.run_cli(fake)
        self.assertNotEqual(rc,0,data)
        self.assertEqual(self.dst.read_bytes(),b'old')

    def test_cmyk_failure_keeps_old_set(self):
        for path in [self.dst,self.root/'poster-cmyk.pdf']: path.write_bytes(b'old')
        (self.root/'poster-cmyk.tif').mkdir()
        def fake(cmd,**kw):
            Image.new('RGB',(320,240),'red').save(cmd[cmd.index('--output')+1])
            return SimpleNamespace(returncode=0,timed_out=False,stderr='',stdout='{"ok":true,"format":"PNG"}')
        self.assertNotEqual(self.run_cli(fake,'--cmyk')[0],0)
        self.assertEqual(self.dst.read_bytes(),b'old')
        self.assertEqual((self.root/'poster-cmyk.pdf').read_bytes(),b'old')

    def test_not_committed(self):
        for mode in ('absent','zero','wrong','size','timeout','cancel','fallback','protocol'):
            with self.subTest(mode=mode):
                self.dst.write_bytes(b'old')
                def fake(cmd,**kw):
                    out = Path(cmd[cmd.index('--output')+1])
                    if mode=='zero': out.touch()
                    elif mode!='absent': Image.new('RGB',(10,20) if mode=='size' else (320,240),'red').save(out,'JPEG' if mode=='wrong' else 'PNG')
                    meta = dict(ok=True,format='PNG',engine='browser',engine_fallback=mode=='fallback')
                    return SimpleNamespace(returncode=130 if mode=='cancel' else 0,timed_out=mode=='timeout',seconds=1,stderr='',stdout='' if mode=='protocol' else json.dumps(meta))
                rc, data = self.run_cli(fake,'--no-auto-fallback')
                self.assertNotEqual(rc,0,data)
                self.assertEqual(self.dst.read_bytes(),b'old')
                self.assertFalse(list(self.root.glob('.artboard-stage-*')))

    def test_time_flags(self):
        self.dst = self.dst.with_suffix('.gif')
        commands=[]
        def fake(cmd,**kw):
            commands.append(cmd)
            return SimpleNamespace(returncode=130,timed_out=False,stderr='',stdout='')
        self.run_cli(fake,'--duration','1','--sampling','loop')
        self.assertNotIn('--max-wait',commands[0])
        self.assertIn('--duration',commands[0]); self.assertIn('--sampling',commands[0])
        for flags in [('--duration','1','--max-wait','2'),('--duration','nan'),('--timeout','inf'),('--max-wait-budget','0')]:
            self.assertNotEqual(self.run_cli(fake,*flags)[0],0)
        self.assertEqual(len(commands),1)

    def test_late_child(self):
        code = 'import subprocess,sys;subprocess.Popen([sys.executable,"-c","import time;time.sleep(9)"])'
        r = _proc.run([sys.executable,'-c',code],timeout=6)
        self.assertTrue(r.timed_out and r.late_child and r.cleaned and not r.deadline_expired)
        self.assertTrue(_proc.run([sys.executable,'-c','import time;time.sleep(5)'],timeout=.3).deadline_expired)

    def test_missing_text(self):
        self.src.write_text('<style>body{margin:0} .poster{width:320px;height:240px;font:32px Arial}</style><div class="poster">Missing body</div>',encoding='utf8')
        Image.new('RGB',(320,240),'white').save(self.dst)
        out = subprocess.check_output([sys.executable,str(ROOT/'scripts/check_design.py'),str(self.dst),'--html',str(self.src)])
        info = json.loads(out)
        self.assertTrue(info['ok']); self.assertFalse(info['pass']); self.assertTrue(info['blocking'])

    def test_fallback(self):
        self.dst = self.dst.with_suffix('.jpg')
        subprocess.check_call([sys.executable,str(ROOT/'scripts/export_fallback.py'),'--source',str(self.src),'--output',str(self.dst),'--width','320','--height','240','--scale','2'],stdout=subprocess.PIPE)
        with Image.open(self.dst) as im:
            self.assertEqual((im.format, im.size),('JPEG',(640,480)))
