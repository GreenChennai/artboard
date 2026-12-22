import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))


class Acceptance(unittest.TestCase):
    def test_bad_samples(self):
        self.assertTrue((ROOT/'scripts/verify_v22.py').is_file())
        from verify_v22 import poster
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'bad.jpg'
            im=Image.new('RGB',(1080,1440),'white')
            im.save(f,'PNG')
            with self.assertRaisesRegex(ValueError,'ENCODING_MISMATCH'): poster(f,'JPG')
            im.save(f,'JPEG')
            with self.assertRaisesRegex(ValueError,'MISSING'): poster(f,'JPG')
            Image.new('RGB',(620,580)).save(f,'JPEG')
            with self.assertRaisesRegex(ValueError,'CANVAS_MISMATCH'): poster(f,'JPG')

    def test_samples_use_portable_exporter(self):
        exporters=list((ROOT/'docs/samples/v22/print').glob('*/src/导出.py'))
        self.assertEqual(len(exporters),9)
        for item in exporters:
            self.assertEqual(item.read_bytes(),(ROOT/'scripts/export_local.py').read_bytes(),item)

    def test_samples_include_rebuild_briefs(self):
        import json
        projects=list((ROOT/'docs/samples/v22/print').glob('*/project.json'))
        self.assertEqual(len(projects),9)
        for meta in projects:
            brief=meta.with_name('brief.json')
            self.assertTrue(brief.is_file(),brief)
            data=json.loads(brief.read_text(encoding='utf8'))
            self.assertEqual(data['layout'],json.loads(meta.read_text(encoding='utf8'))['layout'])
            self.assertEqual(data.get('image'),None if data['layout']=='type' else 'src/visual.png')

    def test_vector_bans(self):
        import selfcheck
        text=(ROOT/'references/vector-export.md').read_text(encoding='utf8')
        self.assertEqual(selfcheck._count_vector_bans(text),5)
        self.assertEqual(selfcheck._count_vector_bans(text.replace('⑤','')),4)

    def test_nine_requires_baseline(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'unused'
            r=subprocess.run([sys.executable,'-I','-X','utf8','-B',str(ROOT/'scripts/verify_v22.py'),'--nine-only','--out',str(out)],capture_output=True)
            self.assertEqual(r.returncode,2)
            self.assertIn('--nine-only 需要 --baseline',r.stderr.decode('utf8'))
            self.assertFalse(out.exists())

    def test_routes(self):
        s=(ROOT/'SKILL.md').read_text(encoding='utf8')
        import json
        version=json.loads((ROOT/'tools/studio/frontend/package.json').read_text(encoding='utf8'))['version']
        for word in [version,'context_engine.py','compile','patch','check_overflow.py','export.py','map-studio.md','wechat-article.md','h5-interactive.md','review-loop.md']:
            self.assertIn(word,s[:12000],word)
        self.assertNotIn('check_compliance.py', s)
        self.assertEqual((ROOT/'assets/js/motion_lib.js').read_bytes(),(ROOT/'assets/vendor/motion_lib.js').read_bytes())
