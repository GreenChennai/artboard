import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

S = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(S))
import _config as c

# 配置图形界面已从 config_gui.py 迁移到 Artboard Studio「设置」页
# （tools/studio/frontend/src/components/SettingsView.tsx + studio_server.py /api/settings*）。


class Config(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.p = Path(d.name) / 'config.json'
        self.p.write_text('{"old":"keep","pixabay_key":"unchanged"}', encoding='utf-8-sig')

    def cli(self, text, *args):
        r = subprocess.run([sys.executable, str(S / 'configure.py'), 'import', '--config', str(self.p), *args],
                           input=text.encode(), capture_output=True)
        self.assertNotIn(b'private-sentinel', r.stdout + r.stderr)
        self.assertTrue(r.stdout, r.stderr)
        return json.loads(r.stdout)

    def test_roundtrip(self):
        text = 'bridge_port=0\nproxy_enabled=false\npexels_key=private-sentinel==\npixabay_key='
        self.assertFalse(self.cli(text)['saved'])
        self.assertNotIn('bridge_port', c.read_config(self.p))
        self.assertTrue(self.cli(text, '--apply')['saved'])
        self.assertEqual(c.read_config(self.p), dict(old='keep', bridge_port=0, proxy_enabled=False,
                                                      pexels_key='private-sentinel==', pixabay_key='unchanged'))

    def test_preserve_bom(self):
        for prefix in (b'\xef\xbb\xbf',b''):
            with self.subTest(prefix=prefix):
                self.p.write_bytes(prefix+'{"old":"沿江"}'.encode())
                self.assertTrue(self.cli('bridge_port=0','--apply')['saved'])
                self.assertEqual(self.p.read_bytes().startswith(b'\xef\xbb\xbf'),bool(prefix))
                self.assertEqual(c.read_config(self.p),dict(old='沿江',bridge_port=0))

    def test_legacy_bom_consumers(self):
        import asset_hunt,render_video_seek
        with patch.object(asset_hunt,'SKILL',str(self.p.parent)),patch.object(render_video_seek,'ROOT',str(self.p.parent)):
            self.p.write_text(json.dumps(dict(chromium=str(self.p),old='沿江')),encoding='utf-8-sig')
            self.assertIn(str(self.p),render_video_seek.find_chromium())
            asset_hunt._write_config('bridge_port',0)
            self.assertEqual(c.read_config(self.p)['old'],'沿江')
            self.assertTrue(self.p.read_bytes().startswith(b'\xef\xbb\xbf'))

    def test_bad_config(self):
        for broken in (b'{oops', b'[]', b'null', b'\xff'):
            self.p.write_bytes(broken)
            with self.assertRaises(ValueError):
                c.write_config({'proxy_enabled': False}, str(self.p))
            self.assertEqual(self.p.read_bytes(), broken)

    def test_redaction(self):
        for s in ('bridge_port=70000', 'private-sentinel=on', 'proxy_enabled=private-sentinel',
                  '{"mcp_enabled":true,"mcp_enabled":false}', 'ffmpeg=missing-private-sentinel.exe'):
            self.assertFalse(self.cli(s, '--apply')['ok'])

    def test_concurrent(self):
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda i: c.write_config({str(i): i}, str(self.p)), range(8)))
        self.assertEqual(len(json.loads(self.p.read_text(encoding='utf-8-sig'))), 10)
        self.assertTrue(self.p.read_bytes().startswith(b'\xef\xbb\xbf'))

    def test_env_precedence(self):
        with patch.dict(os.environ, ARTBOARD_KILN_CLI='missing.exe'):
            self.assertTrue((S / '_runtime.py').exists())
            from _runtime import discover
            item = discover()['kiln_cli_exe']
            self.assertEqual((item['source'], item['available']), ('env', False))

    def test_preflight_decoders(self):
        import contextlib,io,preflight
        buf=io.StringIO()
        with patch.object(c,'_cache',{}),patch.object(c,'CONFIG_PATH',str(self.p)),patch.object(sys,'argv',['preflight.py']),contextlib.redirect_stdout(buf):
            preflight.main()
        for key in ('numpy','PIL','ffprobe','pypdfium2'):
            self.assertIn(key,buf.getvalue())

    def test_settings_ui_lives_in_studio(self):
        """独立快捷设置器已退役：配置界面统一迁入 Artboard Studio「设置」页。"""
        root = Path(__file__).resolve().parents[1]
        self.assertFalse((S / 'config_gui.py').exists())
        self.assertTrue((root / 'tools' / 'studio' / 'frontend' / 'src' / 'components' / 'SettingsView.tsx').is_file())
        self.assertTrue((root / 'tools' / 'studio' / 'studio_server.py').is_file())
