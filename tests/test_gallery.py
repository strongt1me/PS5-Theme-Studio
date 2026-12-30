# -*- coding: utf-8 -*-
"""The theme gallery (/api/v1/gallery) against a stand-in for the gallery repository, and its add_theme tool."""
import hashlib
import http.server
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'app'))
sys.path.insert(0, HERE)
import server  # noqa: E402
from test_api_v1 import ApiCase, JPG  # noqa: E402
from test_server import PNG, POLL, SAMPLES, needs_samples  # noqa: E402

TOOL = os.path.join(ROOT, 'gallery-template', 'tools', 'add_theme.py')


class Repo:
    """A folder served over HTTP like raw.githubusercontent.com serves the gallery repository."""

    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix='ztgal-')
        self.hits = []
        outer = self

        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **kw):
                super().__init__(*a, directory=outer.dir, **kw)

            def log_message(self, *a):
                pass

            def do_GET(self):
                outer.hits.append(self.path)
                return super().do_GET()
        self.httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={'poll_interval': POLL}, daemon=True)
        self.thread.start()
        self.base = 'http://127.0.0.1:%d/' % self.httpd.server_address[1]

    def put(self, rel, data):
        p = os.path.join(self.dir, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(data if isinstance(data, bytes) else data.encode('utf-8'))

    def index(self, themes, fmt=1):
        self.put('index.json', json.dumps({'format': fmt, 'themes': themes}))

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(self.dir, ignore_errors=True)


def entry(gid, data, **kw):
    e = {'id': gid, 'name': gid.title(), 'author': 'A', 'license': 'CC BY 4.0', 'file': 'themes/%s.ztheme' % gid,
         'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    e.update(kw)
    return e


class GalleryRules(unittest.TestCase):
    def test_entries(self):
        good = entry('neon', b'x' * 10, preview='previews/neon.jpg', added='2026-12-05',
                     description={'en': 'Hi\x07 there', 'de': 'Hallo', 'xx1': 'no'})
        it = server.gallery_item(good)
        self.assertEqual((it['id'], it['preview'], it['description'], it['added']),
                         ('neon', 'previews/neon.jpg', {'en': 'Hi there', 'de': 'Hallo'}, '2026-12-05'))
        for bad in ({'id': 'Neon'}, {'id': '-x'}, {'file': '../x.ztheme'}, {'file': 'https://x/y.ztheme'},
                    {'file': 'themes/x.zip'}, {'sha256': 'ab'}, {'size': 0}, {'size': True},
                    {'size': server.GALLERY_MAX_THEME + 1}, {'file': 'themes/../../x.ztheme'}):
            self.assertIsNone(server.gallery_item(dict(good, **bad)), bad)
        self.assertEqual(server.gallery_item(dict(good, preview='/etc/x.png'))['preview'], '')
        self.assertEqual(server.gallery_item(dict(good, name='\n' * 5))['name'], 'neon')
        self.assertEqual(len(server.gallery_item(dict(good, name='y' * 99))['name']), 60)
        items, skipped = server.gallery_items({'format': 1, 'themes': [good, good, {'id': 'x'}, 'x']})
        self.assertEqual(([i['id'] for i in items], skipped), (['neon'], 3))
        for bad in ({'format': 2, 'themes': []}, {'themes': []}, [], {'format': 1, 'themes': {}}):
            with self.assertRaises(ValueError):
                server.gallery_items(bad)

    def test_the_tool_has_the_same_rules(self):
        spec = importlib.util.spec_from_file_location('add_theme', TOOL)
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        self.assertEqual(tool.ID.pattern, server.GALLERY_ID.pattern)
        self.assertEqual(tool.MAX_PREVIEW, server.GALLERY_MAX_PREVIEW)
        self.assertEqual(tool.PREVIEW, {k: v[1] for k, v in server.GALLERY_PREVIEW.items()})
        self.assertLessEqual(tool.MAX_FILE, server.GALLERY_MAX_THEME)


class GalleryApi(ApiCase):
    def setUp(self):
        self.repo = Repo()
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.repo.close()

    def start(self, data=None):
        httpd = server.make_server(data or self.data, 0, app_dir=self.app, studio_dir=self.studio,
                                   allow_loopback_ps5=self.loopback, gallery_base=self.repo.base)
        thread = threading.Thread(target=httpd.serve_forever, kwargs={'poll_interval': POLL}, daemon=True)
        thread.start()
        self.servers.append((httpd, thread))
        self.httpd, self.port = httpd, httpd.server_address[1]
        return httpd

    def sample(self):
        if not SAMPLES:
            self.skipTest('themes_examples/ (sample themes, not in the repository) is missing')
        with open(SAMPLES[0], 'rb') as f:
            pack = f.read()
        return pack, json.loads(zipfile.ZipFile(io.BytesIO(pack)).read('theme.json'))['name']

    def test_list_preview_install(self):
        pack, name = self.sample()
        self.repo.put('themes/one.ztheme', pack)
        self.repo.put('previews/one.png', PNG)
        self.repo.index([entry('one', pack, preview='previews/one.png', description='first'), {'id': 'bad'}])
        d = self.ok('GET', '/api/v1/gallery')
        self.assertEqual(d['source'], server.GALLERY_PAGE)
        self.assertEqual(d['skipped'], 1)
        [it] = d['items']
        self.assertEqual((it['id'], it['preview'], it['theme'], it['description']), ('one', True, '', 'first'))
        self.assertNotIn('file', it)
        st, hdr, body = self.call('GET', '/api/v1/gallery/preview?id=one')
        self.assertEqual((st, hdr['content-type'], body), (200, 'image/png', PNG))
        self.assertEqual(self.ok('POST', '/api/v1/gallery/install', {'id': 'one'}, status=201), {'theme': name})
        self.assertIn(name, [t['name'] for t in self.ok('GET', '/api/v1/themes')])
        self.assertEqual(self.ok('GET', '/api/v1/gallery')['items'][0]['theme'], name)
        # the list is kept for a while: one index.json read for all of this
        self.assertEqual(self.repo.hits.count('/index.json'), 1)
        # a new version in the gallery (another SHA-256): not "in the library" any more
        self.repo.index([entry('one', pack + b'\0')])
        self.assertEqual(self.ok('GET', '/api/v1/gallery?refresh=1')['items'][0]['theme'], '')
        # the theme deleted from the library: not "in the library"
        self.repo.index([entry('one', pack)])
        self.ok('GET', '/api/v1/gallery?refresh=1')
        self.ok('DELETE', '/api/v1/themes/' + name)
        self.assertEqual(self.ok('GET', '/api/v1/gallery')['items'][0]['theme'], '')
        # ... and another theme of that name later is not taken for the gallery's
        self.ok('POST', '/api/v1/themes/Default/duplicate', {'to': name}, status=201)
        self.assertEqual(self.ok('GET', '/api/v1/gallery')['items'][0]['theme'], '')
        self.ok('DELETE', '/api/v1/themes/' + name)
        # renamed in the library: the card follows the new name
        self.ok('POST', '/api/v1/gallery/install', {'id': 'one'}, status=201)
        self.ok('POST', '/api/v1/themes/%s/rename' % name, {'to': 'Mine'})
        self.assertEqual(self.ok('GET', '/api/v1/gallery')['items'][0]['theme'], 'Mine')
        with open(os.path.join(self.data, 'gallery.json'), encoding='utf-8') as f:
            self.assertEqual(json.load(f)['one']['theme'], 'Mine')

    def test_file_must_match_the_list(self):
        pack, _ = self.sample()
        self.repo.put('themes/one.ztheme', pack)
        self.repo.put('themes/two.ztheme', pack)
        self.repo.index([entry('one', pack[:-1] + b'X'), entry('two', pack, size=len(pack) - 1)])
        for gid in ('one', 'two'):
            self.err('POST', '/api/v1/gallery/install', {'id': gid}, status=502, code='gallery-mismatch')
        self.assertEqual([t['name'] for t in self.ok('GET', '/api/v1/themes')], ['Default'])
        self.assertEqual([n for n in os.listdir(os.path.join(self.data, 'Install')) if n.startswith('.gallery-')], [])
        # a mismatch drops the kept list: once the gallery's list is right, the next try works without "Reload"
        self.repo.index([entry('one', pack)])
        self.ok('POST', '/api/v1/gallery/install', {'id': 'one'}, status=201)

    def test_a_slow_list_does_not_hold_up_the_kept_one(self):
        pack, _ = self.sample()
        self.repo.index([entry('one', pack)])
        self.assertEqual(len(self.ok('GET', '/api/v1/gallery')['items']), 1)
        gate = threading.Event()
        real = server.ApiMixin._gallery_read

        def slow(handler, path, limit):
            gate.wait(10)
            return real(handler, path, limit)
        server.ApiMixin._gallery_read = slow
        try:
            t = threading.Thread(target=lambda: self.call('GET', '/api/v1/gallery?refresh=1'), daemon=True)
            t.start()
            # while the refresh waits for the repository, the kept list answers at once
            t0 = time.monotonic()
            self.assertEqual(len(self.ok('GET', '/api/v1/gallery')['items']), 1)
            self.assertLess(time.monotonic() - t0, 3)
        finally:
            gate.set()
            server.ApiMixin._gallery_read = real
        t.join(10)

    def test_the_whole_answer_has_a_time_limit(self):
        class Drip:
            def read(self, n):
                return b'x'
        old = server.GALLERY_READ_SEC
        server.GALLERY_READ_SEC = -1
        try:
            with self.assertRaises(server.ApiError) as c:
                b''.join(server.ApiMixin._gallery_chunks(Drip(), 100, server.GALLERY_READ_SEC))
            self.assertEqual(c.exception.code, 'gallery-unreachable')
        finally:
            server.GALLERY_READ_SEC = old

    def test_bad_pack_and_bad_requests(self):
        junk = b'PK\x03\x04 not a zip at all' * 3
        self.repo.put('themes/junk.ztheme', junk)
        self.repo.index([entry('junk', junk), entry('gone', b'abc')])
        self.err('POST', '/api/v1/gallery/install', {'id': 'junk'}, status=400, code='bad-pack')
        self.err('POST', '/api/v1/gallery/install', {'id': 'gone'}, status=502, code='gallery-missing')
        self.err('POST', '/api/v1/gallery/install', {'id': 'nope'}, status=404, code='not-found')
        self.err('POST', '/api/v1/gallery/install', {'id': '../x'}, status=400, code='bad-id')
        self.err('POST', '/api/v1/gallery/install', {'id': 5}, status=400, code='bad-id')
        self.err('GET', '/api/v1/gallery/preview?id=junk', status=404, code='not-found')
        self.err('GET', '/api/v1/gallery/install', status=405)
        self.err('GET', '/api/v1/gallery/x/y', status=404)

    def test_preview_must_be_what_it_says(self):
        self.repo.put('previews/p.jpg', PNG)
        self.repo.put('previews/q.jpg', JPG)
        self.repo.index([entry('p', b'x', preview='previews/p.jpg'), entry('q', b'x', preview='previews/q.jpg')])
        self.err('GET', '/api/v1/gallery/preview?id=p', status=502, code='gallery-bad')
        st, hdr, body = self.call('GET', '/api/v1/gallery/preview?id=q')
        self.assertEqual((st, hdr['content-type'], hdr['x-content-type-options']), (200, 'image/jpeg', 'nosniff'))

    def test_missing_broken_and_unreachable_list(self):
        # no list in the repository yet: an empty gallery, not an error (no red line in the browser's console)
        self.assertEqual(self.ok('GET', '/api/v1/gallery'), {'source': server.GALLERY_PAGE, 'items': [], 'skipped': 0,
                                                            'missing': True})
        self.err('POST', '/api/v1/gallery/install', {'id': 'one'}, status=404, code='not-found')
        self.repo.put('index.json', '{"format": 1, "themes": [')
        self.err('GET', '/api/v1/gallery?refresh=1', status=502, code='gallery-bad')
        self.repo.index([], fmt=2)
        self.err('GET', '/api/v1/gallery?refresh=1', status=502, code='gallery-bad')
        self.repo.put('index.json', b' ' * (server.GALLERY_MAX_INDEX + 1))
        self.err('GET', '/api/v1/gallery?refresh=1', status=502, code='gallery-bad')
        self.repo.index([])
        self.assertEqual(self.ok('GET', '/api/v1/gallery?refresh=1')['items'], [])
        self.repo.httpd.shutdown()
        self.repo.httpd.server_close()
        self.err('GET', '/api/v1/gallery?refresh=1', status=502, code='gallery-unreachable')
        self.repo.httpd = http.server.HTTPServer(('127.0.0.1', 0), http.server.BaseHTTPRequestHandler)
        self.repo.thread = threading.Thread(target=self.repo.httpd.serve_forever, kwargs={'poll_interval': POLL}, daemon=True)
        self.repo.thread.start()


class AddThemeTool(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='ztgaltool-')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_tool(self, *args):
        return subprocess.run([sys.executable, '-I', '-X', 'utf8', TOOL, *args], capture_output=True, text=True,
                              encoding='utf-8')

    @needs_samples
    def test_add_and_update(self):
        pic = os.path.join(self.tmp, 'p.png')
        with open(pic, 'wb') as f:
            f.write(PNG)
        repo = os.path.join(self.tmp, 'repo')
        r = self.run_tool(repo, SAMPLES[0], '--id', 'neon', '--name', 'Neon', '--author', 'me', '--license',
                          'CC BY 4.0', '--preview', pic, '--description', 'hi', '--description-de', 'hallo')
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(repo, 'index.json'), encoding='utf-8') as f:
            idx = json.load(f)
        items, skipped = server.gallery_items(idx)
        self.assertEqual((len(items), skipped), (1, 0))
        it = items[0]
        with open(SAMPLES[0], 'rb') as f:
            self.assertEqual(it['sha256'], hashlib.sha256(f.read()).hexdigest())
        self.assertEqual((it['file'], it['preview'], it['description']),
                         ('themes/neon.ztheme', 'previews/neon.png', {'en': 'hi', 'de': 'hallo'}))
        self.assertTrue(os.path.isfile(os.path.join(repo, 'themes', 'neon.ztheme')))
        r = self.run_tool(repo, SAMPLES[1], '--id', 'neon', '--name', 'Neon 2', '--author', 'me', '--license', 'MIT')
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(repo, 'index.json'), encoding='utf-8') as f:
            idx = json.load(f)
        self.assertEqual([(e['id'], e['name']) for e in idx['themes']], [('neon', 'Neon 2')])

    @needs_samples
    def test_refuses(self):
        repo = os.path.join(self.tmp, 'repo')
        bad_pic = os.path.join(self.tmp, 'p.png')
        with open(bad_pic, 'wb') as f:
            f.write(JPG)
        not_zip = os.path.join(self.tmp, 'x.ztheme')
        with open(not_zip, 'wb') as f:
            f.write(b'hello')
        base = ['--name', 'N', '--author', 'a', '--license', 'MIT']
        for args in ([SAMPLES[0], '--id', 'Bad_Id'] + base, [SAMPLES[0], '--id', 'con'] + base, [not_zip, '--id', 'x'] + base,
                     [SAMPLES[0], '--id', 'x', '--preview', bad_pic] + base,
                     [SAMPLES[0], '--id', 'x', '--name', 'n' * 61, '--author', 'a', '--license', 'MIT']):
            r = self.run_tool(repo, *args)
            self.assertEqual(r.returncode, 2, args)
        self.assertFalse(os.path.exists(os.path.join(repo, 'index.json')))


if __name__ == '__main__':
    unittest.main()
