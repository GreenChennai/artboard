"""Studio HTTP integration without a browser, user data or a fixed port."""
import http.client
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/studio'))
import studio_server as studio
import _config
import export


class StudioBoundaries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.config = base / 'config.json'
        self.config.write_text(json.dumps({'proxy': 'hidden-value', 'pexels_key': 'hidden-key',
                                           'unrelated': 'hidden-other'}), encoding='utf-8-sig')
        self.enterContext(patch.object(_config, 'CONFIG_PATH', str(self.config)))
        self.enterContext(patch.dict(os.environ, {'ARTBOARD_ARTIFACT_REGISTRY': ''}))
        self.enterContext(patch.object(studio, 'DIST_DIR', base / 'dist'))
        assets = base / 'dist/assets'
        assets.mkdir(parents=True)
        (assets / 'test.js').write_bytes(b'let test=1;')
        (assets / 'test.css').write_bytes(b'html{}')
        (base / 'dist/index.html').write_bytes(b'index')
        self.root = base / 'ws/project'
        (self.root / 'src').mkdir(parents=True)
        (self.root / 'src/index.html').write_bytes(b'<html>ok</html>')
        (self.root / 'project.json').write_text(json.dumps({'project_id': 'proj_0123456789ab', 'revision': 5}))
        state = studio.StudioState(self.root, self.root.parent, None, port=0, review_enabled=False,
                                   index_path=base / 'index.json', thumb_cache_dir=base / 'cache')
        self.server = studio.ThreadingHTTPServer(('127.0.0.1', 0), studio.make_handler(state))
        state.port = self.server.server_port
        worker = threading.Thread(target=self.server.serve_forever, args=(0.02,))
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join, 3)
        self.addCleanup(self.server.shutdown)

    def request(self, path, body=None, **headers):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            conn.request('POST' if body is not None else 'GET', path,
                         json.dumps(body) if body is not None else None,
                         {'Content-Type': 'application/json', **headers})
            resp = conn.getresponse()
            content = resp.read()
            mime = resp.getheader('Content-Type')
            return resp.status, mime, json.loads(content) if 'json' in mime else content
        finally:
            conn.close()

    def test_assets(self):
        for ext, mime, content in [('js', 'application/javascript', b'let test=1;'), ('css', 'text/css', b'html{}')]:
            status, kind, data = self.request('/assets/test.' + ext + '?v=1')
            self.assertEqual(status, 200)
            self.assertTrue(kind.startswith(mime))
            self.assertEqual(data, content)
        for rel in ('missing.js', '%2e%2e/config.json'):
            self.assertEqual(self.request('/assets/' + rel)[0], 404)
        self.assertEqual(self.request('/gallery')[2], b'index')

    def test_settings(self):
        url = '/api/settings'
        initial = self.config.read_bytes()
        for body in ({'unexpected': 1}, {'bridge_port': 65536}, {'vision_mode': 'off'}, {'proxy_enabled': 'maybe'}):
            self.assertEqual(self.request(url, body)[0], 400)
        self.assertEqual(self.request(url, {'bridge_port': 1}, Origin='http://other.invalid')[0], 403)
        self.assertEqual(self.config.read_bytes(), initial)
        for body in (None, {'values': {'bridge_port': 3210, 'mcp_enabled': 'false', 'proxy': '', 'pexels_key': 'hidden-new'}}):
            status, _, data = self.request(url, body)
            self.assertEqual(status, 200)
            self.assertTrue(data['ok'])
            total_fields = len(data['schema']) + len((data.get('vector_ai') or {}).get('fields', []))
            self.assertEqual(total_fields, len(_config.FIELDS))
            self.assertNotIn('hidden-', json.dumps(data))
        self.assertTrue(self.config.read_bytes().startswith(b'\xef\xbb\xbf'))
        self.assertEqual(_config.read_config(), {'proxy': 'hidden-value', 'pexels_key': 'hidden-new',
                                                 'unrelated': 'hidden-other', 'bridge_port': 3210, 'mcp_enabled': False})
        self.assertEqual(self.request('/api/shutdown', {}, Authorization='Bearer test')[0], 403)

    def test_preview_never_publishes(self):
        def renderer(script, args, cwd, timeout):
            self.assertEqual(script, 'quick_render.py')
            path = Path(args[args.index('--output') + 1])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'preview')
            self.assertEqual(Path(args[args.index('--registry') + 1]).parent, path.parent)
            return 0, {'ok': True, 'quality_pass': True}
        with patch.object(studio, '_run_py_json', side_effect=renderer):
            code, _, data = self.request('/api/render', {'output': '../real.png'})
        self.assertEqual(code, 200, data)
        self.assertTrue(data['output_path'].startswith('.artboard/renders/rev_0005_'))
        self.assertEqual(self.request(data['output_url'])[2], b'preview')
        self.assertFalse((self.root / 'export').exists())
        self.assertFalse((self.root / 'artifacts.json').exists())

    def test_strict_no_publish_on_rejection(self):
        dst = self.root / 'old.pdf'
        dst.write_bytes(b'keep')
        args = export.parser().parse_args(['--source', str(self.root / 'src/index.html'), '--output', str(dst),
                                           '--format', 'PDF', '--vector', 'strict', '--width', '480', '--height', '270'])
        def reject(opts, cli):
            self.assertEqual(opts.vector, 'strict')
            Path(opts.output).write_bytes(b'bad')
            return export.failure('KILN_CLI_FAILED', stderr='strict')
        with patch.object(export, 'find_kiln', return_value='isolated'), patch.object(export, 'render', side_effect=reject):
            result = export.deliver(args)
        self.assertFalse(result['pass'])
        self.assertEqual(result['error'], 'KILN_CLI_FAILED')
        self.assertEqual(dst.read_bytes(), b'keep')
