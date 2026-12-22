"""Local, browser-free outline, raster and rounded-mask regressions."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

import numpy as np
from fontTools.pens.boundsPen import BoundsPen
from fontTools.svgLib.path import parse_path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import glyph_art
import popout_compose
import title_forge
import vector_ornaments


class PixelGeometry(unittest.TestCase):
    def export(self, command, name):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dest = Path(tmp.name) / name
        p = subprocess.run([sys.executable, '-B', '-X', 'utf8', ROOT / 'scripts' / command[0],
                            *command[1:], '--font', 'english-luckiest-guy', '--text', 'ÉűŚ',
                            '--size', '180', '--out', dest], check=True, capture_output=True)
        self.assertTrue(json.loads(p.stdout)['ok'])
        return dest

    def test_outline_contains_all_ink(self):
        for args in [('glyph.py', 'extract'), ('glyph_art.py', 'sticker', '--shadow', '0,0')]:
            root = ET.parse(self.export(args, 'glyph.svg')).getroot()
            x, y, w, h = map(float, root.attrib['viewBox'].split())
            paths = root.findall('.//{*}path')
            self.assertGreaterEqual(len(paths), 3)
            for path in paths:
                pen = BoundsPen(None)
                parse_path(path.attrib['d'], pen)
                l, t, r, b = pen.bounds
                self.assertGreaterEqual(min(l-x, t-y, x+w-r, y+h-b), -0.01)

    def test_sticker_accents_are_visible_and_not_truncated(self):
        path = self.export(('glyph_art.py', 'sticker', '--shadow', '0,0', '--border', '4'), 'glyph.png')
        with Image.open(path) as image:
            pixels = np.asarray(image)
            ink = (pixels[:, :, 3] > 200) & (pixels[:, :, 0] < 90)
            rows = np.flatnonzero(ink.any(axis=1))
            self.assertGreater(rows[0], 10)
            self.assertGreater(rows[-1] - rows[0], 175)
            # Four separate accent marks (acute, double acute, acute).
            y = rows[0] + 20
            self.assertEqual(np.count_nonzero(np.diff(ink[y])), 8)

    def test_bitmap_title_keeps_acute_above_cap_height(self):
        handle = title_forge._get_font('english-luckiest-guy')
        cells, cols, rows = title_forge._pixel_grid('É', handle['path'])
        occupied = np.zeros((rows, cols), dtype=bool)
        for x, y in cells:
            occupied[y, x] = True
        widths = occupied.sum(axis=1)
        self.assertGreater(widths[1], 0)
        self.assertLess(widths[1], cols / 2)
        self.assertGreater(int(widths[6:10].max()), cols * .75)

    def test_boolean_round_counters_and_dots(self):
        for font, ch, contours in [('misans', '０', 2), ('fonts/english-eb-garamond/EBGaramond-Regular.ttf', 'Ä', 4)]:
            handle = title_forge._get_font(str(ROOT / font) if '/' in font else font)
            name = handle['cmap'][ord(ch)]
            self.assertTrue(handle['tt']['glyf'][name].isComposite())
            glyph = title_forge._extract_glyph(handle, ch)
            self.assertEqual(glyph['clean_contours'], contours)
            self.assertEqual(glyph['d_clean'].count('M'), contours)
            self.assertEqual(glyph['d_clean'].count('Z'), contours)
            sample = (0.28, -0.37) if ch == '０' else (0.24, -0.7)
            self.assertTrue(glyph['_popath_clean'].contains(sample))
            if ch == '０':
                self.assertFalse(glyph['_popath_clean'].contains((0.50, -0.37)))

    def test_no_partial_silhouette_when_one_outline_unavailable(self):
        import random
        h = title_forge._get_font('misans')
        items, missing, *_ = title_forge._layout_title('A０', 'bubble_candy', 600, 300, random.Random(3), [h])
        self.assertFalse(missing)
        self.assertTrue(title_forge._union_silhouette(items))
        items[-1]['glyph'] = dict(items[-1]['glyph'], _popath_clean=None)
        self.assertIsNone(title_forge._union_silhouette(items))

    def test_yahei_hinting_is_not_component_loss(self):
        path = Path('C:/Windows/Fonts/msyhbd.ttc')
        if not path.is_file():
            self.skipTest('optional Windows font')
        handle = title_forge._get_font(str(path))
        name = handle['cmap'][ord('图')]
        self.assertFalse(handle['tt']['glyf'][name].isComposite())
        cells, _, _ = title_forge._pixel_grid('图', str(path))
        self.assertGreater(len({y for x, y in cells}), 12)
        for size in (24, 48):
            font = glyph_art.pil_font(str(path), size, '图层轻编辑器')
            for ch in '图层轻编辑器捷':
                l, t, r, b = font.getmask(ch).getbbox()
                self.assertGreater(b - t, size * 0.7)
                self.assertGreater(r - l, size * 0.7)

    def test_no_mid_side_notches(self):
        for w, h, r in [(120, 300, 50), (340, 120, 45), (95, 231, 47), (256, 128, 64)]:
            mask = popout_compose.rect_mask(w, h, 0, 0, w, h, r) >= .5
            pil = Image.new('L', (w, h))
            ImageDraw.Draw(pil).rounded_rectangle((0, 0, w-1, h-1), r, fill=255)
            svg = Image.new('L', (w, h))
            points = vector_ornaments._rounded_rect_samples(0, 0, w-1, h-1, r, step=0.5)
            ImageDraw.Draw(svg).polygon([(round(x), round(y)) for x, y, *_ in points], fill=255)
            for a in [mask, np.asarray(pil)>0, np.asarray(svg)>0]:
                self.assertTrue(a[r:h-r, :].all())
                self.assertTrue(a[:, r:w-r].all())
                for m in (a, a.T):
                    spans = m.sum(axis=1)
                    self.assertTrue((np.diff(spans[:len(m)//2]) >= 0).all())
                    self.assertTrue((np.diff(spans[len(m)//2:]) <= 0).all())
                    self.assertTrue((np.diff(m, axis=1).sum(axis=1) <= 2).all())
