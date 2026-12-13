"""Run offline with python3 scripts/test_engine.py. No fixtures outside this folder."""
from base64 import b64decode
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree

from audit import audit, pack, unpack
from brief import Brief, ROOT, blocked, contact, read
from massing import build, contours
from search import solve

EXAMPLES = ROOT / 'references/examples'


def vectors(raw, spec, index):
    a = spec['accessors'][index]
    view = spec['bufferViews'][a['bufferView']]
    start = view['byteOffset']
    code = {5125: 'I', 5126: 'fff'}[a['componentType']]
    return list(struct.iter_unpack('<'+code, raw[start:start+view['byteLength']]))


def determinant(a, b, c):
    x, y, z = a
    i, j, k = b
    p, q, r = c
    return x*(j*r-k*q) - y*(i*r-k*p) + z*(i*q-j*p)


class Engine(unittest.TestCase):
    def setUp(self):
        self.raw = read(EXAMPLES/'round-3.json')
        self.b = Brief(self.raw)
        self.book = read(EXAMPLES/'published.json')
        self.opts = unpack(self.b, self.book)
        self.layout = self.opts['B'][1]

    def test_reference_measurements(self):
        for code, wall, tiles, enclosed, outline, powder in (
                ('A', 148, 7, 1132, 152, 0), ('B', 152, 8, 1148, 156, 0), ('C', 164, 6, 1116, 164, 6)):
            level = audit(self.b, self.opts[code][1])['levels']['main']
            self.assertEqual((level['metrics']['perimeter'], level['tile_count'], level['enclosed'],
                              level['outline'], level['exposed_wall']['PWR']),
                             (wall, tiles, enclosed, outline, powder))
            self.assertEqual(level['areas']['walk'], 16*tiles)
            self.assertEqual(set(level['access']['MWC']), {'MBR'})
            self.assertEqual(set(level['access']['MBA']), {'MBR'})

    def test_model_and_binary(self):
        scene, raw = build(self.b, self.layout)
        self.assertEqual((scene['height'], scene['enclosed']), (22, 2008))
        self.assertEqual([(v['area'], v['base'], v['top']) for v in scene['volumes']],
                         [(860, 0, 10), (288, 0, 10), (48, 0, 10), (860, 10, 12), (860, 12, 22)])
        outline = [[2, 8], [20, 8], [20, 28], [34, 28], [34, 34], [32, 34], [32, 46], [8, 46],
                   [8, 40], [2, 40], [2, 28], [4, 28], [4, 20], [2, 20]]
        for i in (0, 3, 4):
            self.assertEqual(scene['volumes'][i]['loops'], [outline])
        magic, version, length, n, chunk = struct.unpack_from('<4sIII4s', raw)
        self.assertEqual((magic, version, length, chunk), (b'glTF', 2, len(raw), b'JSON'))
        spec = json.loads(raw[20:20+n])
        data = raw[28+n:]
        self.assertEqual(len(spec['meshes']), 5)
        for mesh, v in zip(spec['meshes'], scene['volumes']):
            prim = mesh['primitives'][0]
            pts = vectors(data, spec, prim['attributes']['POSITION'])
            indices = [x for x, in vectors(data, spec, prim['indices'])]
            seams = Counter()
            measured = 0
            for i in range(0, len(indices), 3):
                a, b, c = indices[i:i+3]
                measured += determinant(pts[a], pts[b], pts[c])/6
                for pair in ((a, b), (b, c), (c, a)):
                    seams[tuple(sorted(pair))] += 1
            self.assertEqual(set(seams.values()), {2})
            self.assertEqual({round(p[1]/.3048, 4) for p in pts}, {v['base'], v['top']})
            volume = v['area']*(v['top']-v['base'])*.3048**3
            self.assertTrue(math.isclose(measured, volume, rel_tol=1e-6))

    def test_contract_rejects_bad_inputs(self):
        for mutation in (dict(typo=2), dict(grid=5), dict(max_area=900), dict(tolerance=10),
                         dict(massing=[dict(source='other', height=9)])):
            with self.assertRaises(ValueError):
                Brief({**self.raw, **mutation})
        self.raw['levels'][0]['rooms'][6]['via'] = 'MBA'
        with self.assertRaisesRegex(ValueError, 'cyclic'):
            Brief(self.raw)

    def test_invalid_placements_rejected(self):
        for k, rect in [('GAR', (19, 4, 12, 24)), ('PWR', (20, 27, 6, 6)), ('FPO', (12, 8, 8, 6)),
                       ('MBA', (0, 40, 12, 6)), ('KIT', (2, 28, 13, 12)), ('MBR', (30, 36, 12, 12))]:
            layout = deepcopy(self.layout)
            layout['main'][0][k] = rect
            with self.assertRaises(ValueError):
                audit(self.b, layout)
        self.layout['main'][1].pop(3)
        with self.assertRaisesRegex(ValueError, 'disconnected'):
            audit(self.b, self.layout)

    def test_projection_and_corner(self):
        self.assertEqual(blocked((0, 0, 4, 4), (3, 9, 2, 2)), 'N')
        self.assertEqual(blocked((0, 0, 4, 4), (3, 9, 2, 2), True), '')
        self.assertEqual(contact((0, 0, 4, 4), (4, 4, 1, 1)), 0)
        self.assertEqual(contact((0, 0, 4, 4), (4, 1, 1, 3)), 3)
        donut = {(i, j) for i in range(3) for j in range(3)}-{(1, 1)}
        self.assertEqual(len(contours(donut)), 2)

    def test_seeded_search_without_placements(self):
        opts = solve(self.b)
        self.assertEqual(len(opts), 3)
        for i, layout in enumerate(opts):
            report = audit(self.b, layout)
            encoded = dict(version=1, options=[pack(self.b, layout, 'X', 'Generated')])
            self.assertEqual(audit(self.b, unpack(self.b, encoded)['X'][1]), report)
        self.assertEqual(len({tuple(sorted(x['main'][0].items())) for x in opts}), 3)

    def test_metric_and_stacked(self):
        for stem in ('cottage', 'two-level'):
            b = Brief(read(EXAMPLES/(stem+'.json')))
            plans = solve(b)
            self.assertEqual(len(plans), 3)
            self.assertEqual(solve(b), plans)
            for layout in plans:
                audit(b, layout)
                build(b, layout)
                if stem == 'two-level':
                    self.assertEqual(layout['lower'][0]['stairs'], layout['upper'][0]['landing'])
                else:
                    self.assertLessEqual(audit(b, layout)['counted'], 62)

    def test_room_dimensions(self):
        limits = read(ROOT/'references/room-dimensions.json')
        self.assertEqual(len(limits), 15)
        for name, (a, b, c, d) in limits.items():
            with self.subTest(room=name):
                room = dict(id=name, sizes=[[a, c], [d, b]], rotate=False)
                raw = dict(version=1, title='Limits', units='ft', grid=1, site=[30, 30],
                           levels=[dict(id='main', rooms=[room])])
                Brief(raw)
                room.update(id='r1', label=name.lower())
                for bad in [[a-1, c], [b+1, d], [a, c-1], [b, d+1]]:
                    room['sizes'] = [[a, c], bad]
                    with self.assertRaisesRegex(ValueError, name):
                        Brief(raw)
        room.update(id='Kitchen', label='Kitchen', sizes=[[3.5, 4.5]])
        raw.update(units='m', grid=.5)
        Brief(raw)
        room['sizes'] = [[3, 4.5]]
        with self.assertRaisesRegex(ValueError, 'Kitchen'):
            Brief(raw)

    def test_no_tiles(self):
        raw = dict(version=1, title='Duet', units='m', grid=.5, site=[6, 5],
                   levels=[dict(id='one', rooms=[
                       dict(id='study', sizes=[[3, 3]], at=[0, 0]),
                       dict(id='store', sizes=[[1.5, 2]], via='study', contact=1.1)])])
        b = Brief(raw)
        options = solve(b, count=1)
        self.assertTrue(options)
        self.assertGreaterEqual(audit(b, options[0])['levels']['one']['access']['store']['study'], 1.5)

    def test_revision_preserves_geometry(self):
        new = deepcopy(self.raw)
        new['massing'][1].update(height=11, floor=1.5)
        revised = Brief(new)
        original = pack(self.b, self.layout, 'B', 'Published')
        scene, _ = build(revised, self.layout)
        self.assertEqual(scene['height'], 22.5)
        self.assertEqual(scene['enclosed'], 2008)
        self.assertEqual(original, pack(revised, self.layout, 'B', 'Published'))

    def test_no_solution_is_explicit(self):
        raw = dict(version=1, title='Restricted entry', units='ft', grid=1, site=[12, 12],
                   levels=[dict(id='main', walk=dict(size=4, min=1, max=2),
                                rooms=[dict(id='alcove', sizes=[[3, 3]])])])
        self.assertEqual(solve(Brief(raw)), [])

    def test_cli_offline(self):
        with TemporaryDirectory() as temp:
            out = Path(temp)/'study'
            cmd = [sys.executable, '-B', '-S', str(ROOT/'scripts/plan.py'), 'render',
                   str(EXAMPLES/'round-3.json'), '--plans', str(EXAMPLES/'published.json'),
                   '--option', 'B', '--out', str(out)]
            subprocess.run(cmd, cwd=temp, capture_output=True, check=True)
            self.assertFalse((out/'A.glb').exists())
            doc = (out/'study.html').read_text(encoding='utf8')
            data = json.loads(re.search(r'const data=(.*);', doc)[1])
            self.assertEqual(b64decode(data['options'][0]['glb']), (out/'B.glb').read_bytes())
            self.assertNotIn('<script src=', doc)
            ElementTree.parse(out/'B-main.svg')
            self.assertEqual(subprocess.run(cmd, cwd=temp, capture_output=True).returncode, 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
