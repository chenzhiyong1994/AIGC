"""Real media regressions for source-clock proxies and thumbnail mapping."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from shots.proxies import prepare_sources
    from shots.render import render
finally:
    sys.path.pop(0)


def _ff(*args, data=None):
    result = subprocess.run(['ffmpeg', '-v', 'error', '-n', '-nostdin', *map(str, args)],
                            input=data, capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode('utf8', 'replace'))
    return result.stdout


def _pixels(path):
    # Track one central pixel in every frame, even if thumbnail sizes differ.
    return list(_ff('-i', path, '-vf', 'scale=8:8', '-fps_mode', 'passthrough',
                    '-f', 'rawvideo', '-pix_fmt', 'gray', 'pipe:1')[36::64])


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'requires FFmpeg')
class StudioProxyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / '旧作 1.mp4'
        self.project = self.root / '剪辑.json'
        self.out = self.root / '预览 100%'
        self.data = dict(version=1, rate='24/1', width=64, height=48, shots=[
            dict(id=f'S{i}', start=i*4, end=(i+1)*4, source=self.source.name, sourceStart=n)
            for i, n in enumerate([8, 0, 8, 13])])

    def footage(self, variable=False):
        filters = 'format=yuv420p'
        if variable:
            filters += ",setpts='PTS+gte(N,10)*4'"
        data = b''.join(bytes([24 + 10*i])*64*48 for i in range(20))
        _ff('-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '64x48', '-r', '30000/1001',
            '-i', 'pipe:0', '-f', 'lavfi', '-i', 'anullsrc=d=0.5',
            '-vf', filters, '-fps_mode', 'passthrough', '-c:v', 'libx264', '-qp', '0',
            '-c:a', 'aac', self.source, data=data)
        self.original = hashlib.sha256(self.source.read_bytes()).hexdigest()
        for s in self.data['shots']:
            s['boundSha256'] = self.original

    def build(self):
        self.project.write_text(json.dumps(self.data), encoding='utf8')
        return prepare_sources(self.project, self.out)

    def test_reused_asset_and_shot_order_with_non_integral_clock(self):
        self.footage()
        result = self.build()
        self.assertEqual(len(result['assets']), 1)
        asset, = result['assets']
        self.assertEqual((asset['frames'], asset['rate'], asset['sha256']), (20, '30000/1001', self.original))
        self.assertEqual([s['asset'] for s in result['shots']], [asset['id']]*4)
        self.assertNotIn(str(self.root), json.dumps(result))
        self.assertEqual(asset['name'], self.source.name)
        video = self.out / asset['src']
        channels = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams',
                                                       '-of', 'json', video]))['streams']
        self.assertEqual([(c['codec_name'], c['width'], c['height']) for c in channels], [('h264', 64, 48)])
        samples = _pixels(video)
        self.assertEqual(len(samples), 20)
        for index, level in enumerate(samples):
            self.assertAlmostEqual(level, 24+10*index, delta=3)
        for s, middle in zip(result['shots'], (10, 2, 10, 15)):
            self.assertAlmostEqual(_pixels(self.out/s['thumb'])[0], samples[middle], delta=3)
        with self.assertRaises(FileExistsError):
            self.build()

    def test_variable_clock_and_normalization_match_render(self):
        self.footage(variable=True)
        self.data['width'], self.data['height'] = 1080, 1440
        with self.assertRaisesRegex(ValueError, '恒定帧率'):
            self.build()
        self.assertFalse(self.out.exists())
        shots = self.data['shots']
        shots[0]['clock'] = shots[1]['clock'] = shots[2]['clock'] = 'normalized'
        shots[2]['padding'] = 'even'
        shots[3]['clock'] = 'frames'
        result = self.build()
        self.assertEqual([s['asset'] for s in result['shots']], ['a1', 'a1', 'a2', 'a3'])
        self.assertEqual([a['rate'] for a in result['assets']], ['24/1']*3)
        video = self.out / 'a1.mp4'
        shape = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'stream=width,height',
                                         '-of', 'csv=p=0', video])
        self.assertEqual(shape.strip(), b'720,960')
        # Letterbox a landscape source to portrait. The same central content
        # should be present at each edit position in the clip and the proxy.
        actual = render(self.project, self.root/'edit.mp4', self.root/'cache')
        levels = _pixels(actual['output'])
        sources = {a['id']: _pixels(self.out/a['src']) for a in result['assets']}
        for shot, preview in zip(shots, result['shots']):
            offsets = sources[preview['asset']]
            for i in range(4):
                self.assertAlmostEqual(levels[shot['start']+i], offsets[shot['sourceStart']+i], delta=4)

    def test_invalid_bounds_stale_source_and_mutation(self):
        self.footage()
        last = self.data['shots'][-1]
        last['boundSha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, '重新绑定'):
            self.build()
        last['boundSha256'] = self.original
        last['sourceStart'] = 16  # Four target frames need five source frames.
        with self.assertRaisesRegex(ValueError, '超出'):
            self.build()
        last['sourceStart'] = 13
        with patch('shots.proxies._thumbnails', side_effect=lambda *_: self.project.write_bytes(b'{}')):
            with self.assertRaisesRegex(ValueError, '发生变化'):
                self.build()
        self.assertFalse(self.out.exists())
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(), self.original)
