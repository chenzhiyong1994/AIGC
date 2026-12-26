"""Loopback editor service checks, with media encoding replaced by a local stub."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import sys
import tempfile
from threading import Event, Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from shots import render, studio, studio_server
finally:
    sys.path.pop(0)


class StudioServerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = self.folder = Path(temp.name)
        (folder/'media').mkdir()
        (folder/'media/a1.mp4').write_bytes(b'0123456789')
        (folder/'media/s1.jpg').write_bytes(b'poster')
        (folder/'media/unlisted.mp4').write_bytes(b'other')
        source = folder/'original.mp4'
        source.write_bytes(b'original')
        path = folder/'project.json'
        path.write_text(json.dumps(dict(version=1, width=96, height=54, rate=24,
            shots=[dict(id='A', source=source.name, sourceStart=0, start=0, end=6)])), encoding='utf8')
        model = dict(base='base', rate='24/1', font=None,
                     assets=[dict(id='a1', src='a1.mp4', rate='24/1', frames=10, sha256=studio.digest(source))],
                     meta={'A': dict(thumb='s1.jpg')},
                     shots=[dict(id='A', asset='a1', sourceStart=0, length=6, caption='')])
        self.manifest = dict(project=path.name, projectHash=studio.digest(path), font=None, model=model)
        self.draft = studio.default_draft(model)
        with patch.object(studio_server, 'page', return_value='本地试剪') as page:
            server, url = studio_server.create_server(folder, self.manifest, self.draft)
            page.assert_called_once_with(model, self.draft, live=True)
        self.addCleanup(server.server_close)
        self.assertEqual(server.server_address[0], '127.0.0.1')
        self.prefix = urlsplit(url).path
        self.host = urlsplit(url).netloc
        self.headers = {'Content-Type': 'application/json', 'Origin': 'http://'+self.host, 'X-Studio': '1'}
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)

    def request(self, resource, headers=None, body=None):
        client = HTTPConnection(self.host, timeout=8)
        try:
            path = resource if resource.startswith('/') else self.prefix+resource
            client.request('GET' if body is None else 'POST', path, body, headers or {})
            response = client.getresponse()
            return response.status, response.headers, response.read()
        finally:
            client.close()

    def submit(self, draft):
        status, _, body = self.request('export', self.headers, json.dumps(draft).encode())
        return status, json.loads(body)

    def test_private_resource_list_and_range_seek(self):
        status, headers, body = self.request('')
        self.assertEqual((status, body.decode(), headers['Cache-Control']), (200, '本地试剪', 'no-store'))
        self.assertEqual(headers['Referrer-Policy'], 'no-referrer')
        self.assertEqual(headers['X-Frame-Options'], 'DENY')
        for path in ('/', '/media/a1.mp4', 'media/unlisted.mp4', 'project.json', 'original.mp4', 'export'):
            self.assertEqual(self.request(path)[0], 404)
        self.assertEqual(self.request('', {'Host': 'wrong.invalid'})[0], 404)
        status, headers, body = self.request('media/s1.jpg')
        self.assertEqual((status, headers['Content-Type'], body), (200, 'image/jpeg', b'poster'))
        (self.folder/'media/s1.jpg').unlink()
        self.assertEqual(self.request('media/s1.jpg')[0], 404)
        for req, span, data in [('2-5', '2-5', b'2345'), ('8-', '8-9', b'89'), ('9-12', '9-9', b'9')]:
            status, headers, body = self.request('media/a1.mp4', {'Range':'bytes='+req})
            self.assertEqual((status, body), (206, data))
            self.assertEqual(headers['Content-Type'], 'video/mp4')
            self.assertEqual(headers['Content-Range'], f'bytes {span}/10')
            self.assertEqual(int(headers['Content-Length']), len(data))
        for bad in ('bytes=10-', 'bytes=6-3', 'bytes=0-1,4-5'):
            self.assertEqual(self.request('media/a1.mp4', {'Range':bad})[0], 416)

    def test_rejects_wrong_origin_invalid_drafts_and_unregistered_media(self):
        body = json.dumps(self.draft).encode()
        with patch.object(render, 'render') as encode:
            for key, value in [('Origin', 'null'), ('Host', 'wrong.invalid'),
                               ('Content-Type', 'text/plain'), ('X-Studio', '0')]:
                headers = {**self.headers, key:value}
                self.assertEqual(self.request('export', headers, body)[0], 403)
            self.assertEqual(self.request('/export', self.headers, body)[0], 403)
            self.assertEqual(self.request('export', self.headers, b'')[0], 413)
            large = {**self.headers, 'Content-Length':'1048577'}
            self.assertEqual(self.request('export', large, b'')[0], 413)
            self.assertEqual(self.request('export', self.headers, b'{bad')[0], 400)
            for draft in ({**self.draft, 'base':'old'}, {**self.draft, 'shots':[]},
                          {**self.draft, 'shots':[{**self.draft['shots'][0], 'source':'other.mp4'}]}):
                status, result = self.submit(draft)
                self.assertEqual(status, 400)
                self.assertIn('error', result)
            encode.assert_not_called()
        self.assertFalse((self.folder/'exports').exists())
        self.manifest['model']['assets'][0]['src'] = '../original.mp4'
        with patch.object(studio_server, 'page', return_value=''), self.assertRaises(ValueError):
            studio_server.create_server(self.folder, self.manifest, self.draft)

    def test_export_busy_then_release_and_preserve_prior_video(self):
        started, resume = Event(), Event()

        def encode(project, target, cache):
            started.set()
            if not resume.wait(5):
                raise ValueError('test did not release the encoder')
            target.write_bytes(b'finished')
            return dict(sha256=studio.digest(target), rendered=['A'], reused=[], review=['A'], overlaps=[])

        with patch.object(studio, 'page', return_value='review'), patch.object(render, 'render', encode):
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(self.submit, self.draft)
                try:
                    self.assertTrue(started.wait(5))
                    status, result = self.submit(self.draft)
                    self.assertEqual(status, 409)
                    self.assertIn('error', result)
                finally:
                    resume.set()
                status, result = future.result(timeout=8)
            self.assertEqual((status, result['frames'], result['rendered']), (200, 6, ['A']))
            status, second = self.submit(self.draft)
            self.assertEqual(status, 200)
            self.assertNotEqual(second['revision'], result['revision'])
            self.assertEqual(self.request(result['url'])[2], b'finished')
            self.assertEqual(self.request('exports/'+result['revision']+'/project.json')[0], 404)
            self.assertEqual((self.folder/'original.mp4').read_bytes(), b'original')
