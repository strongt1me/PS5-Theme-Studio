# -*- coding: utf-8 -*-
"""The problem report (/api/v1/report) and a theme packed for the gallery (/api/v1/gallery/package)."""
import base64
import getpass
import hashlib
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'app'))
sys.path.insert(0, HERE)
import server  # noqa: E402
from test_api_v1 import ApiCase, JPG  # noqa: E402

TOOL = os.path.join(ROOT, 'gallery-template', 'tools', 'add_theme.py')


class PrivateText(unittest.TestCase):
    def test_what_is_hidden(self):
        home = os.path.expanduser('~')
        text = server.private_text('\n'.join([
            'send to 192.0.2.7:4444', 'v6 fe80::1:2:3 ::1:2:3', 'mac a1:b2:c3:d4:e5:f6', 'mail me@example.org',
            'at %s%sx.png' % (home, os.sep), 'data C:\\Studio\\data\\themes and C:/Studio/data/themes',
            'by ' + getpass.getuser(), 'on ' + platform.node()]), ['C:\\Studio\\data'])
        for leak in ('192.0.2.7', 'fe80', 'a1:b2', 'example.org', home, 'C:\\Studio', 'C:/Studio'):
            self.assertNotIn(leak, text)
        self.assertIn('send to <ip>:4444', text)
        self.assertIn('<data>\\themes and <data>/themes', text)

    def test_what_stays(self):
        keep = '2026-12-21 10:20:30 v1.0.8 Windows-11-10.0.26200 0.1.1-alpha a/b.png 12:34'
        self.assertEqual(server.private_text(keep), keep)


class Report(ApiCase):
    def test_report(self):
        self.httpd.backend.log.add('video clip.mp4 to 192.0.2.9:4444 from ' + self.data)
        text = self.ok('GET', '/api/v1/report')['text']
        self.assertIn('PS5 Theme Studio ' + server.STUDIO_VERSION, text)
        self.assertIn('video clip.mp4 to <ip>:4444 from <data>', text)
        self.assertNotIn('192.0.2.9', text)
        self.assertNotIn(self.data, text)
        self.err('POST', '/api/v1/report', status=405)


class Package(ApiCase):
    def setUp(self):
        super().setUp()
        self.ok('POST', '/api/v1/themes', {'name': 'Mine', 'settings': {'tileSize': 120}}, status=201)

    def body(self, **kw):
        return dict({'theme': 'Mine', 'id': 'my-theme', 'name': 'My theme', 'author': 'Someone', 'license': 'CC BY 4.0',
                     'description': 'Schön', 'lang': 'de', 'preview': base64.b64encode(JPG).decode()}, **kw)

    def pack(self, **kw):
        st, hdr, data = self.call('POST', '/api/v1/gallery/package', json.dumps(self.body(**kw)),
                                  {'Content-Type': 'application/json'})
        self.assertEqual(st, 200, data[:200])
        self.assertIn('gallery-my-theme.zip', hdr['content-disposition'])
        return data

    def test_zip(self):
        with zipfile.ZipFile(io.BytesIO(self.pack())) as z:
            self.assertEqual(sorted(z.namelist()), ['my-theme.jpg', 'my-theme.ztheme', 'theme-info.json'])
            theme, info = z.read('my-theme.ztheme'), json.loads(z.read('theme-info.json'))
            self.assertEqual(z.read('my-theme.jpg'), JPG)
        e = info['entry']
        self.assertEqual((e['size'], e['sha256']), (len(theme), hashlib.sha256(theme).hexdigest()))
        self.assertEqual(e['description'], {'de': 'Schön'})
        self.assertEqual(server.gallery_item(e)['id'], 'my-theme')     # the Studio's own gallery takes the entry
        with zipfile.ZipFile(io.BytesIO(theme)) as z:
            self.assertIn('theme.json', z.namelist())

    def test_refused(self):
        for bad in ({'id': 'My'}, {'id': '../x'}, {'id': None}, {'name': ''}, {'author': 'x' * 61}, {'license': 5},
                    {'description': 'x' * 301}, {'description': [1]}, {'lang': 'xx'}, {'preview': 'no'},
                    {'preview': base64.b64encode(b'GIF89a').decode()}, {'preview': 7}):
            self.err('POST', '/api/v1/gallery/package', self.body(**bad))
        self.err('POST', '/api/v1/gallery/package', self.body(theme='Nope'), status=404)
        self.err('GET', '/api/v1/gallery/package', status=405)

    def test_the_tool_takes_it_over(self):
        repo = tempfile.mkdtemp(prefix='ztsub-')
        self.addCleanup(shutil.rmtree, repo, ignore_errors=True)
        with open(os.path.join(repo, 'index.json'), 'w') as f:
            f.write('{"format": 1, "themes": []}')
        data = self.pack()

        def add(content, *more):
            path = os.path.join(repo, 'in.zip')
            with open(path, 'wb') as f:
                f.write(content)
            r = subprocess.run([sys.executable, '-I', '-X', 'utf8', TOOL, repo, '--package', path] + list(more),
                               capture_output=True, text=True, encoding='utf-8')
            return r.returncode, r.stdout + r.stderr
        broken = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as a, zipfile.ZipFile(broken, 'w') as b:
            for n in a.namelist():
                b.writestr(n, a.read(n) + (b' ' if n.endswith('.ztheme') else b''))
        self.assertNotEqual(add(broken.getvalue())[0], 0)
        self.assertNotEqual(add(b'PK no zip')[0], 0)
        code, out = add(data, '--name', 'Better name')
        self.assertEqual(code, 0, out)
        with open(os.path.join(repo, 'index.json'), encoding='utf-8') as f:
            [e] = json.load(f)['themes']
        self.assertEqual((e['id'], e['name'], e['author']), ('my-theme', 'Better name', 'Someone'))
        self.assertTrue(os.path.isfile(os.path.join(repo, *e['file'].split('/'))))
        self.assertTrue(os.path.isfile(os.path.join(repo, *e['preview'].split('/'))))

        # the same author may send a new version; another one does not get the place without being told to
        self.assertEqual(add(data)[0], 0)
        self.assertEqual(add(data, '--author', 'Another')[0], 2)
        with open(os.path.join(repo, 'index.json'), encoding='utf-8') as f:
            self.assertEqual([x['author'] for x in json.load(f)['themes']], ['Someone'])
        self.assertEqual(add(data, '--author', 'Another', '--id', 'my-theme-2')[0], 0)
        self.assertEqual(add(data, '--author', 'Another', '--replace')[0], 0)


if __name__ == '__main__':
    unittest.main()
