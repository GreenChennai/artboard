import json,sys,tempfile,unittest,subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import render_video_seek as render
from _runtime import tool


class Motion(unittest.TestCase):
    def test_half_frame(self):
        self.assertEqual(render.samples(.5,5,'loop'),[0,.2,.4])
        self.assertEqual(render.samples(1,4,'hold'),[0,.25,.5,1])
        self.assertEqual(render.samples(.1,1,'hold'),[0])
        self.assertEqual(render.samples(.5,5,None),[0,.2,.4])
        self.assertEqual(render.review_times(6,15,'hold',.2,3.05,3.18),[46/15,47/15])

    def test_decimal_sampling(self):
        self.assertEqual(len(render.samples(.58,25,'loop')),15)
        self.assertEqual(len(render.samples(.579999999,25,'hold')),14)
        self.assertEqual(render.samples(.7,10,'hold')[-1],.7)

    def test_transient_motion(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'brief.html'
            f.write_text('<div id="a" style="width:100px;height:100px;background:red"></div><script>window.DUR=1;window.render=t=>a.style.background=(t>.09&&t<.11)?"blue":"red"</script>')
            result=subprocess.run([sys.executable,str(ROOT/'scripts/check_motion.py'),str(f),'--sampling','loop','--fps','10','--width','320','--height','180'],capture_output=True)
            data=json.loads(result.stdout)
            self.assertTrue(data['pass'],data)
            self.assertEqual(data['unique_frames'],2)

    def test_clock_contract(self):
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=tool('chromium')); p=b.new_page()
            clock=(ROOT/'assets/vendor/artboard-clock.js').read_text(encoding='utf8')
            p.set_content('<script>window.__seekRender=true;window.count=0;window.render=()=>count++</script><script>'+clock+'</script>')
            p.evaluate('__ab.seek(1)'); self.assertEqual(p.evaluate('count'),0)
            p.evaluate('__ab.onRender(render).onRender(render).seek(0)');self.assertEqual(p.evaluate('count'),1)
            p.evaluate('window.gsap={globalTimeline:{pause(){throw Error("pause-failed")}}}')
            with self.assertRaisesRegex(Exception,'pause-failed'): p.evaluate('__ab.seek(1)')
            b.close()

    def test_kiln_shots(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=tool('chromium'))
            p=browser.new_page();p.set_content('<div id="one"></div><div id="two"></div>')
            p.evaluate('window.__seekRender=true')
            for f in ('js/motion_lib.js','vendor/artboard-clock.js'): p.add_script_tag(path=str(ROOT/'assets'/f))
            p.evaluate("() => {__ab.timeline({dur:4,scenes:[{sel:'#one',at:0,until:2,fade:.5},{sel:'#two',at:2}]})}")
            self.assertEqual(p.evaluate('__ab.getShots()[0].hiddenAt'),2.5)
            self.assertTrue(p.evaluate('__ab.seekAndPaint(1)'))
            self.assertTrue(p.evaluate('__ab.frameSignature(1)===__ab.frameSignature(1.9) && !!__ab.frameSignature(1)'))
            self.assertIsNone(p.evaluate('__ab.frameSignature(2.42)'))
            for expr in ['__ab.continuousCanvas=true','__ab.continuousCanvas=false;window.gsap={}', 'delete window.gsap;__ab.onRender(()=>{})']:
                p.evaluate('()=>{'+expr+'}')
                self.assertIsNone(p.evaluate('__ab.frameSignature(1)'))
                self.assertEqual(p.evaluate('__ab.getShots()'),[])
            browser.close()

    def test_ignore_lock_pid(self):
        from unittest.mock import patch
        import io,contextlib
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'index.html';f.touch();out=Path(d)/'preview.gif'
            lock=Path(str(out)+'.lock');lock.write_text('1234567')
            with patch.object(render.os,'kill',side_effect=AssertionError('lock must not signal a PID')),patch.object(sys,'argv',['render',str(f),'--format','gif','--out',str(out)]),contextlib.redirect_stdout(io.StringIO()):
                self.assertNotEqual(render.main(),0)
            self.assertEqual(lock.read_text(),'1234567')

    def test_seek_roundtrip(self):
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=tool('chromium')); p=b.new_page(viewport={'width':320,'height':180})
            p.set_content('<div style="width:80px;height:60px;background:red"></div>')
            for f in ('js/motion_lib.js','vendor/artboard-clock.js'): p.add_script_tag(path=str(ROOT/'assets'/f))
            p.evaluate('''()=>{window.__ab.timeline({dur:2,bpm:120,marks:{in:0},items:[{sel:'div',at:'@in',keys:[[0,{x:0}],[1,{x:80}],[2,{x:0}]],sfx:'click'},{sel:'div',at:0,dur:2,from:{scale:1,reveal:0},to:{scale:2,reveal:1}}]})}''')
            p.evaluate(render.SEEK_JS,1); a=p.screenshot();events=p.evaluate('EV')
            self.assertIn('80px',p.locator('div').evaluate('el=>el.style.transform'));self.assertTrue(p.locator('div').evaluate('el=>el.style.clipPath'))
            p.evaluate(render.SEEK_JS,2);self.assertNotEqual(a,p.screenshot());p.evaluate(render.SEEK_JS,0);p.evaluate(render.SEEK_JS,1)
            self.assertEqual(a,p.screenshot());self.assertEqual(events,p.evaluate('EV'));self.assertEqual(len(events),1);b.close()

    def test_image_only(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'a.html'
            for mode,issue in [('move',None),('freeze','FROZEN'),('end','BLANK_LAST_FRAME')]:
                js={'move':'a.style.left=100*t+"px"','freeze':'','end':'a.style.display=t>=1?"none":"block"'}[mode]
                f.write_text('<div id="a" style="height:60px;width:60px;background:red;position:absolute"></div><script>window.DUR=1;window.render=t=>{'+js+'}</script>',encoding='utf8')
                r=subprocess.run([sys.executable,str(ROOT/'scripts/check_motion.py'),str(f),'--sampling','hold','--fps','5','--width','320','--height','180'],capture_output=True)
                self.assertTrue(r.stdout,r.stderr);data=json.loads(r.stdout)
                if issue: self.assertTrue(not data['pass'] and issue in str(data['blocking']),data)
                else: self.assertTrue(data['pass'],data)
