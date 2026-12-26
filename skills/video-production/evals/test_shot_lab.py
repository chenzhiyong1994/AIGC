"""Round trips, cut evidence and time mapping on local, disposable footage."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
READY = all(importlib.util.find_spec(name) for name in ('cv2', 'numpy', 'PIL')) and all(
    shutil.which(name) for name in ('ffmpeg', 'ffprobe'))
sys.path.insert(0, str(SCRIPTS))
try:
    from shots.project import bind, blueprint, boundaries, check_receipt, cut_metrics, digest, read, timeline, write
    if READY:
        from shots.review import segments
finally:
    sys.path.pop(0)


class TemplateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.asset = self.work/'原片 #1.mp4'
        self.asset.write_bytes(b'source')
        self.info = dict(rate='24/1', frames=24, width=32, height=32, sha256=digest(self.asset))
        self.clip = dict(id='a', file=self.asset.name, timelineStartFrame=0, timelineEndFrame=24,
                         sourceStartFrame=10, frameCount=24, internalShotCuts=[4, 18],
                         sourceSha256=self.info['sha256'], normalization='pad-to-target')
        self.sheet = self.work/'cuts.json'
        write(self.sheet, dict(fps=24, clips=[self.clip]))

    def test_boundaries_and_one_to_one_hits(self):
        rows = timeline(self.sheet, 24, '24')
        self.assertEqual(boundaries(rows), [4, 18])
        metric = cut_metrics([4, 18], [2, 4, 9])
        self.assertEqual(metric['missed'], [18])
        self.assertEqual(len(metric['extra']), 2)
        self.assertEqual(metric['recall'], .5)
        with self.assertRaises(ValueError):
            timeline(self.sheet, 24, '25')
        with self.assertRaises(ValueError):
            timeline(self.sheet, 25, '24')

    def test_unbound_template_and_explicit_change(self):
        rows = timeline(self.sheet, 24, '24', clip_clock='normalized')
        spec, payload = blueprint(self.asset, self.info, self.work, rows)
        self.assertNotIn('mp4', str(spec))
        pattern, content = self.work/'template.json', self.work/'bindings.json'
        payload['font'] = 'test.ttf'
        payload['audio'] = 'bed.wav'
        payload['shots']['a']['caption'] = 'test'
        write(pattern, spec)
        write(content, payload)
        out = self.work/'new'/'assembly.json'
        original = bind(pattern, content, out)
        self.assertEqual(bind(pattern, None, out, [('a', self.asset, 0)])['shots'][0]['sourceStart'], 0)
        with self.assertRaisesRegex(ValueError, '缺少素材'):
            bind(pattern, None, out)
        self.assertEqual(original['shots'][0]['clock'], 'normalized')
        self.assertEqual(original['shots'][0]['padding'], 'even')
        self.assertEqual(original['font'], '../test.ttf')
        self.assertEqual(original['audio'], '../bed.wav')
        self.asset.write_bytes(b'new picture')
        with self.assertRaises(ValueError):
            bind(pattern, content, out)
        changed = bind(pattern, content, out, [('a', self.asset, 2)])
        self.assertNotIn('internal', changed['shots'][0])
        self.assertNotIn('clock', changed['shots'][0])
        self.assertEqual(changed['shots'][0]['caption'], 'test')
        with self.assertRaises(ValueError):
            bind(pattern, content, out, [('missing', self.asset, 0)])
        out.parent.mkdir()
        write(out, original)
        reloaded = timeline(out, 24, '24')
        with self.assertRaisesRegex(ValueError, '与登记的素材不符'):
            blueprint(self.asset, dict(self.info, sha256=digest(self.asset)), self.work, reloaded)

    def test_wrong_project_same_length_is_not_evidence(self):
        write(self.asset.with_suffix('.render.json'), dict(sha256=digest(self.asset), projectSha256=digest(self.sheet)))
        check_receipt(self.asset, self.sheet, self.info['sha256'])
        self.sheet.write_text('{}')
        with self.assertRaisesRegex(ValueError, '工程'):
            check_receipt(self.asset, self.sheet, self.info['sha256'])


@unittest.skipUnless(READY, 'use the locked video environment for image measurements')
class ReviewTests(unittest.TestCase):
    def test_knots_and_nonmonotone_anchors(self):
        rows = [dict(id='a', start=0, end=16)]
        parts = segments(rows, [[4, 4], [10, 6]], 16, 12)
        self.assertEqual([r['refEnd'] for r in parts], [4, 6, 12])
        self.assertEqual([r['end'] for r in parts], [4, 10, 16])
        for bad in ([[12, 3], [13, 2]], [[17, 1]], [[0, 0]], [[2, 1.5]]):
            with self.assertRaises(ValueError):
                segments(rows, bad, 16, 12)

    def test_cli_swap_and_comparison(self):
        def run(*args):
            proc = subprocess.run([sys.executable, '-B', SCRIPTS/'shot_lab.py', *args], capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr.decode('utf-8', 'replace'))
            return json.loads(proc.stdout)

        with tempfile.TemporaryDirectory() as folder:
            d = Path(folder)
            video, edited = d/'例 #片.mp4', d/'swapped.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=blue:s=64x48:r=12:d=1',
                            '-f','lavfi','-i','color=green:s=64x48:r=12:d=1','-filter_complex',
                            '[0:v][1:v]concat=n=2:v=1:a=0','-c:v','libx264',video],check=True)
            out, report, project = d/'scan', d/'review', d/'filled.json'
            info = run('analyze', video, '--out', out)
            self.assertEqual(info['shots'], 2)
            self.assertTrue((out/'board-01.jpg').is_file())
            run('fill', out/'template.json', out/'bindings.json', '--out', project,
                '--replace', 'S002', video, '0')
            result = run('render', project, '--out', edited)
            self.assertEqual(result['overlaps'][0]['end'], 12)
            title = '</script><script>bad()</script>'
            review = run('compare', video, edited, '--timeline', project, '--title', title, '--out', report)
            self.assertEqual(review['missingCuts'], [12])
            self.assertEqual(review['inspect'][0], 'S002')
            self.assertEqual(read(report/'comparison.json')['rows'][0]['related'], ['S002'])
            html = (report/'index.html').read_text(encoding='utf8')
            self.assertNotIn(title, html)
            self.assertIn('%23', html)
            self.assertNotIn('__REVIEW_JSON__', html)


if __name__ == '__main__':
    unittest.main()
