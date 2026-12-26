"""Exercise edit decisions without decoding video, reading private media or installing image libraries."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from shots import project, proxies, render, studio
finally:
    sys.path.pop(0)


class StudioDecisionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.edit = self.root/'预览'
        self.out = self.edit/'exports'/'试改'
        self.path = self.root/'original.json'
        self.a = self.root/'first shot.mp4'
        self.b = self.root/'second.mp4'
        self.audio = self.root/'声音.wav'
        for file in [self.a, self.b, self.audio]:
            file.write_bytes(file.name.encode())
        self.original = dict(version=1, rate='24/1', width=640, height=360, frames=18,
                             audio=self.audio.name, shots=[
            dict(id='A', label='前景', start=0, end=6, source=self.a.name, sourceStart=5,
                 clock='normalized', padding='even', internal=[3]),
            dict(id='B', label='后景', start=6, end=12, source=self.b.name, sourceStart=1, internal=[4]),
            dict(id='C', label='重返', start=12, end=18, source=self.a.name, sourceStart=2,
                 clock='frames', internal=[2])])
        project.write(self.path, self.original)
        # The same file gets separate preview assets when its clock changes.
        sources = [(self.a, '24/1', 24), (self.b, '30/1', 13), (self.a, '24/1', 22)]
        proxies_info = dict(assets=[
            dict(id=key, rate=rate, frames=count, sha256=project.digest(src), src=key+'.mp4', name=src.name)
            for key, (src, rate, count) in zip(('a1', 'a2', 'a3'), sources, strict=True)
        ], shots=[dict(id=name, asset=f'a{i}', thumb=f's{i}.jpg') for i, name in enumerate('ABC', 1)])
        with patch.object(proxies, 'prepare_sources', return_value=proxies_info):
            studio.prepare(self.path, self.edit)
        self.manifest = studio.load_studio(self.edit)
        self.model = self.manifest['model']
        self.draft = studio.default_draft(self.model)

    def build(self):
        return studio.build_project(self.edit, self.manifest, self.draft, self.out)

    def test_default_draft_is_independent_and_offset_change_clears_internal_cut(self):
        self.draft['shots'][0]['sourceStart'] += 1
        self.assertEqual(self.model['shots'][0]['sourceStart'], 5)
        first = self.build()['shots'][0]
        self.assertEqual(first['sourceStart'], 6)
        self.assertNotIn('internal', first)
        self.model['shots'][0]['captionStyle'] = dict(x=50)
        studio.default_draft(self.model)['shots'][0]['captionStyle']['x'] = 21
        self.assertEqual(self.model['shots'][0]['captionStyle']['x'], 50)

    def test_version_inventory_and_path_fields_are_not_editable(self):
        bad_project = self.root/'bad.json'
        project.write(bad_project, {**self.original, 'version': True})
        with self.assertRaises(ValueError), patch.object(proxies, 'prepare_sources') as prepare:
            studio.prepare(bad_project, self.root/'invalid')
        prepare.assert_not_called()
        for extra in ({'version': True}, {'version': 2}, {'version': 1.0},
                      {'base': 'different'}, {'project': 'other.json'}, {'shots': []}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                studio.check_draft(self.model, {**self.draft, **extra})
        for fields in ({'id': 'B'}, {'asset': 'gone'}, {'id': []}, {'asset': {}}, {'source': '../elsewhere.mp4'},
                       {'length': 0}, {'sourceStart': -2}, {'length': 1.0}, {'sourceStart': False},
                       {'caption': 'no font'}, {'captionStyle': 'bad'}, {'clock': 'frames'}):
            bad = deepcopy(self.draft)
            bad['shots'][0].update(fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                studio.check_draft(self.model, bad)
        self.assertEqual(project.read(self.path), self.original)

    def test_changed_manifest_original_audio_and_source_are_rejected(self):
        record = self.edit/'studio.json'
        changed = project.read(record)
        changed['model']['assets'][0]['frames'] += 20
        altered = self.root/'other'
        altered.mkdir()
        project.write(altered/'studio.json', changed)
        with self.assertRaises(ValueError):
            studio.load_studio(altered)
        for file in (self.path, self.audio, self.a, self.b):
            original = file.read_bytes()
            file.write_bytes(original + b' ')
            with self.subTest(file=file.name), self.assertRaises(ValueError):
                studio.publish(self.edit, self.manifest, self.draft, self.out)
            self.assertFalse(self.out.exists())
            file.write_bytes(original)

    def test_rational_source_limits_and_frame_offsets(self):
        # Six output frames consume ceil(6*30/24) = eight native frames, not six.
        row = self.draft['shots'][1]
        row['sourceStart'] = 5
        self.assertEqual(self.build()['shots'][1]['sourceStart'], 5)
        row['sourceStart'] = 6
        with self.assertRaises(ValueError):
            self.build()
        row.update(asset='a3', sourceStart=16)
        self.assertEqual(self.build()['shots'][1]['clock'], 'frames')
        row['sourceStart'] += 1
        with self.assertRaises(ValueError):
            self.build()

    def test_reorder_resize_replace_rebases_project_and_drops_only_stale_cuts(self):
        first, second, third = self.draft['shots']
        self.draft['shots'] = [third, first, second]
        first.update(asset='a2', sourceStart=0, length=9)
        second.update(asset='a1', sourceStart=1)
        report = studio.publish(self.edit, self.manifest, self.draft, self.out)
        self.assertEqual(report['frames'], 21)
        output = project.read(self.out/'project.json')
        self.assertEqual(output['frames'], 21)
        self.assertEqual((self.out/output['audio']).resolve(), self.audio)
        self.assertEqual(project.read(self.out/'draft.json'), self.draft)
        self.assertTrue((self.out/'index.html').is_file())
        rows = project.timeline(self.out/'project.json', 21, '24/1')
        self.assertEqual([(s['id'], s['start'], s['end']) for s in rows],
                         [('C', 0, 6), ('A', 6, 15), ('B', 15, 21)])
        self.assertEqual([s.get('internal') for s in rows], [[2], None, None])
        self.assertEqual([s.get('clock') for s in rows], ['frames', None, 'normalized'])
        self.assertEqual([s.get('padding') for s in rows], [None, None, 'even'])
        self.assertEqual([Path(s['source']) for s in rows], [self.a, self.b, self.a])
        self.assertEqual(rows[1]['boundSha256'], project.digest(self.b))
        self.assertEqual(rows[1]['label'], '前景')
        with self.assertRaises(FileExistsError):
            studio.publish(self.edit, self.manifest, self.draft, self.out)
        self.assertEqual(project.read(self.path), self.original)
        self.assertEqual(self.manifest, studio.load_studio(self.edit))

    def test_caption_and_asset_bindings_survive_template_round_trip(self):
        font = self.root/'字库.ttf'
        font.write_bytes(b'font')
        self.manifest.update(font=project.relative(font, self.edit), fontHash=project.digest(font))
        self.model['font'] = font.name
        style = dict(x=38, y=66, size=5.5)
        self.draft['shots'][0].update(caption='上句\n下句', captionStyle=style)
        with patch.object(render, 'get_caption_layout') as layout:
            result = self.build()
            layout.assert_called_once_with('上句\n下句', font, 640, 360, style)
        self.assertEqual((self.out/result['font']).resolve(), font)
        self.out.mkdir(parents=True)
        project.write(self.out/'project.json', result)
        rows = project.timeline(self.out/'project.json', 18, '24/1')
        template, bindings = project.blueprint(self.root/'output.mp4', result, self.out, rows)
        self.assertNotIn('captionStyle', template['slots'][0])
        self.assertEqual(bindings['shots']['A']['captionStyle'], style)
        project.write(self.out/'template.json', template)
        project.write(self.out/'bindings.json', bindings)
        rebound = project.bind(self.out/'template.json', self.out/'bindings.json', self.root/'again.json')
        shot = rebound['shots'][0]
        self.assertEqual((shot['source'], shot['clock'], shot['padding']), (self.a.name, 'normalized', 'even'))
        self.assertEqual((shot['caption'], shot['captionStyle']), ('上句\n下句', style))
        font.write_bytes(b'changed font')
        with self.assertRaises(ValueError):
            self.build()
