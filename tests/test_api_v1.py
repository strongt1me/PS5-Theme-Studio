# -*- coding: utf-8 -*-
"""Tests for the Studio side of app/server.py: static files, /api/v1, the PS5 link.

Run from the PS5-Theme-Creator folder:
    python -I -m unittest discover -s tests -v
Based on ZhiThemes by Zhi (GPL-3.0); see NOTICE.
"""
import http.client
import http.server
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, 'app')
sys.path.insert(0, APP)
sys.path.insert(0, HERE)
import server  # noqa: E402
from studiolib import backend as backend_part, ps5 as ps5_part, store as store_part  # noqa: E402
from test_server import FONT, MP4, PNG, POLL, SAMPLES, make_pack, needs_samples, theme_json  # noqa: E402

JPG = b'\xff\xd8\xff\xe0' + b'\x00' * 40
WEBP = b'RIFF\x00\x00\x00\x00WEBPVP8 ' + b'\x00' * 20
STUDIO = {
    'index.html': b'<!doctype html><title>studio</title><link rel="stylesheet" href="css/app.css">',
    'css/app.css': b'body{margin:0}', 'js/app.js': b'export const x = 1;', 'js/mod.mjs': b'export default 2',
    'data/langs.json': b'{"a":1}', 'img/logo.svg': b'<svg xmlns="http://www.w3.org/2000/svg"/>', 'img/p.png': PNG,
    'img/p.webp': WEBP, 'font/f.woff2': b'wOF2' + b'\x00' * 20, 'media/v.mp4': MP4, 'unknown.xyz': b'x',
    '.hidden.txt': b'hidden', 'sysinfo': b'shadow', 'themes': b'shadow',
}
SECRET = b'TOP SECRET'


class FakePs5:
    """A stand-in for the ZhiThemes editor server on a PS5: /sysinfo, /themes, /install, /themes/use."""

    def __init__(self, themes=('Zed',), active='Zed', sysinfo=None, sysinfo_status=200, install_status=200,
                 install_text='', delay=0.0):
        self.themes = list(themes)
        self.active = active
        self.sysinfo = sysinfo if sysinfo is not None else {
            'name': 'ZhiThemes', 'version': '0.1.1-alpha', 'build': 451, 'author': 'Zhi', 'fw': '9.60'}
        self.sysinfo_status = sysinfo_status
        self.install_status, self.install_text, self.delay = install_status, install_text, delay
        self.installs, self.uses, self.hits = [], [], []
        self.theme_js = None            # the active theme's /theme.js (None: 404)
        self.log = None                 # the lines /log/find looks through (None: 404, an older payload)
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, body, ctype='application/json'):
                data = body.encode() if isinstance(body, str) else body
                self.send_response(code)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def themes_json(self):
                return json.dumps({'active': outer.active, 'themes': [{'name': n, 'files': 0} for n in outer.themes]})

            def do_GET(self):
                u = urllib.parse.urlsplit(self.path)
                outer.hits.append(('GET', self.path))
                if u.path == '/sysinfo':
                    if outer.delay:
                        time.sleep(outer.delay)
                    return self.reply(outer.sysinfo_status, json.dumps(outer.sysinfo))
                if u.path == '/themes':
                    return self.reply(200, self.themes_json())
                if u.path == '/theme.js' and outer.theme_js is not None:
                    return self.reply(200, outer.theme_js, 'application/javascript')
                if u.path == '/log/find' and outer.log is not None:
                    want = dict(urllib.parse.parse_qsl(u.query)).get('q', '')
                    return self.reply(200, ''.join(x + '\n' for x in outer.log if want in x or 'session start' in x),
                                      'text/plain')
                self.reply(404, 'not found', 'text/plain')

            def do_POST(self):
                u = urllib.parse.urlsplit(self.path)
                q = dict(urllib.parse.parse_qsl(u.query))
                n = int(self.headers.get('Content-Length') or 0)
                body = b''
                while len(body) < n:
                    chunk = self.rfile.read(n - len(body))
                    if not chunk:
                        break
                    body += chunk
                outer.hits.append(('POST', self.path))
                if u.path == '/install':
                    outer.installs.append((self.path, body))
                    if outer.install_status != 200:
                        return self.reply(outer.install_status, outer.install_text, 'text/plain')
                    name = server.theme_safe(json.loads(zipfile.ZipFile(io.BytesIO(body)).read('theme.json'))['name'])
                    if q.get('replace') in outer.themes:
                        name = q['replace']
                    elif name in outer.themes:
                        name += '-2'
                    if name not in outer.themes:
                        outer.themes.append(name)
                    outer.active = name
                    return self.reply(200, json.dumps({'theme': name}))
                if u.path == '/themes/use':
                    outer.uses.append(q.get('name'))
                    outer.active = q.get('name')
                    return self.reply(200, self.themes_json())
                self.reply(404, 'not found', 'text/plain')

        class Quiet(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):     # a client that gave up is not worth a traceback
                pass
        self.httpd = Quiet(('127.0.0.1', 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={'poll_interval': POLL}, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(5)


HELD = []


def closed_port():
    """A port nobody answers on. It stays taken (bound, not listening), so no test running at the same time gets it."""
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    HELD.append(s)
    return s.getsockname()[1]


class ApiCase(unittest.TestCase):
    loopback = True
    studio_files = STUDIO

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='ztapi-')
        self.data = os.path.join(self.tmp, 'data')
        self.studio = os.path.join(self.tmp, 'studio')
        self.app = os.path.join(self.tmp, 'app')
        os.makedirs(self.app)
        shutil.copy(os.path.join(APP, 'theme.js'), self.app)
        with open(os.path.join(self.app, 'editor.html'), 'w') as f:
            f.write('<!doctype html><title>classic editor</title>ZhiThemes')
        with open(os.path.join(self.tmp, 'secret.txt'), 'wb') as f:
            f.write(SECRET)
        for rel, content in (self.studio_files or {}).items():
            path = os.path.join(self.studio, *rel.split('/'))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'wb') as f:
                f.write(content)
        self.fakes = []
        self.servers = []
        self.start()

    def start(self, data=None):
        httpd = server.make_server(data or self.data, 0, app_dir=self.app, studio_dir=self.studio,
                                   allow_loopback_ps5=self.loopback)
        thread = threading.Thread(target=httpd.serve_forever, kwargs={'poll_interval': POLL}, daemon=True)
        thread.start()
        self.servers.append((httpd, thread))
        self.httpd, self.port = httpd, httpd.server_address[1]
        return httpd

    def stop(self):
        httpd, thread = self.servers.pop()
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)

    def tearDown(self):
        while self.servers:
            self.stop()
        for f in self.fakes:
            f.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_ps5(self, **kw):
        f = FakePs5(**kw)
        self.fakes.append(f)
        return f

    # -- requests
    def call(self, method, path, body=None, headers=None, port=None):
        conn = http.client.HTTPConnection('127.0.0.1', port or self.port, timeout=60)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            r = conn.getresponse()
            data = r.read()
            return r.status, {k.lower(): v for k, v in r.getheaders()}, data
        finally:
            conn.close()

    def api(self, method, path, obj=None, port=None, headers=None):
        body = json.dumps(obj).encode('utf-8') if obj is not None else None
        h = {'Content-Type': 'application/json'} if body is not None else {}
        h.update(headers or {})
        st, hdr, data = self.call(method, path, body, h, port)
        try:
            parsed = json.loads(data) if data else None
        except ValueError:
            parsed = None
        return st, parsed, hdr

    def ok(self, method, path, obj=None, status=200, **kw):
        st, d, hdr = self.api(method, path, obj, **kw)
        self.assertEqual(st, status, '%s %s -> %s %r' % (method, path, st, d))
        return d

    def err(self, method, path, obj=None, status=400, code=None, **kw):
        st, d, hdr = self.api(method, path, obj, **kw)
        self.assertEqual(st, status, '%s %s -> %s %r' % (method, path, st, d))
        self.assertEqual(set(d), {'error', 'code'}, d)
        self.assertTrue(d['error'] and isinstance(d['error'], str))
        if code:
            self.assertEqual(d['code'], code)
        self.assertIn('application/json', hdr['content-type'])
        return d

    def make_theme(self, name, settings=None, **extra):
        body = {'name': name}
        if settings is not None:
            body['settings'] = settings
        body.update(extra)
        return self.ok('POST', '/api/v1/themes', body, status=201)

    def upload(self, theme, kind, filename, data, status=201):
        q = urllib.parse.quote(filename, safe='')
        st, hdr, body = self.call('POST', '/api/v1/themes/%s/assets/%s?filename=%s' % (theme, kind, q), data,
                                  {'Content-Type': 'application/octet-stream'})
        self.assertEqual(st, status, body)
        return json.loads(body)

    def theme_dir(self, name):
        return os.path.join(self.data, 'Themes', name)

    def disk_json(self, name):
        with open(os.path.join(self.theme_dir(name), 'theme.json'), 'rb') as f:
            return json.loads(f.read().decode('utf-8'))

    def active(self):
        return self.call('GET', '/themes/active')[2].decode()

    def names(self):
        return [t['name'] for t in self.ok('GET', '/api/v1/themes')]


# ---------------------------------------------------------------------------

class StaticFiles(ApiCase):
    def test_root_is_the_studio(self):
        for p in ('/', '/index.html'):
            st, hdr, body = self.call('GET', p)
            self.assertEqual(st, 200)
            self.assertEqual(body, STUDIO['index.html'])
            self.assertEqual(hdr['content-type'], 'text/html; charset=utf-8')
            self.assertEqual(hdr['cache-control'], 'no-cache')
            self.assertIn("script-src 'self'", hdr['content-security-policy'])
            self.assertEqual(hdr['x-frame-options'], 'DENY')
            self.assertEqual(hdr['x-content-type-options'], 'nosniff')

    def test_relative_references_resolve_from_the_root(self):
        want = {'css/app.css': 'text/css', 'js/app.js': 'text/javascript', 'js/mod.mjs': 'text/javascript',
                'data/langs.json': 'application/json', 'img/logo.svg': 'image/svg+xml', 'img/p.png': 'image/png',
                'img/p.webp': 'image/webp', 'font/f.woff2': 'font/woff2', 'media/v.mp4': 'video/mp4',
                'unknown.xyz': 'application/octet-stream'}
        for rel, ctype in want.items():
            st, hdr, body = self.call('GET', '/' + rel)
            self.assertEqual(st, 200, rel)
            self.assertEqual(body, STUDIO[rel], rel)
            self.assertTrue(hdr['content-type'].startswith(ctype), (rel, hdr['content-type']))
            self.assertEqual(hdr['cache-control'], 'no-cache')
            self.assertNotIn('content-security-policy', hdr)

    def test_etag_and_304(self):
        st, hdr, _ = self.call('GET', '/css/app.css')
        st, hdr2, body = self.call('GET', '/css/app.css', headers={'If-None-Match': hdr['etag']})
        self.assertEqual((st, body), (304, b''))
        st, _, body = self.call('GET', '/css/app.css', headers={'If-None-Match': 'W/"nope"'})
        self.assertEqual((st, body), (200, STUDIO['css/app.css']))

    def test_no_traversal(self):
        paths = ['/../secret.txt', '/%2e%2e/secret.txt', '/css/../../secret.txt', '/..%5csecret.txt',
                 '/css/%2e%2e/%2e%2e/secret.txt', '/%2e%2e%2fsecret.txt', '/css/..%2f..%2fsecret.txt', '/.hidden.txt',
                 '/css/', '/css', '/NUL', '/c:/windows/win.ini', '/css/app.css::$DATA', '/js/app.js%00.png',
                 '/css\\..\\..\\secret.txt', '//secret.txt', '/css/./../../secret.txt', '/%252e%252e/secret.txt',
                 '/css/app.css.', '/css/app.css%20', '/js/.']
        for p in paths:
            st, _, body = self.call('GET', p)
            self.assertIn(st, (400, 404), p)
            self.assertNotIn(SECRET, body, p)
        # a link that leads out of the folder is not followed
        try:
            os.symlink(os.path.join(self.tmp, 'secret.txt'), os.path.join(self.studio, 'link.txt'))
        except (OSError, NotImplementedError):
            return
        st, _, body = self.call('GET', '/link.txt')
        self.assertEqual(st, 404)
        self.assertNotIn(SECRET, body)

    def test_classic_editor_moved_and_legacy_routes_untouched(self):
        st, hdr, body = self.call('GET', '/classic')
        self.assertEqual(st, 200)
        self.assertIn(b'classic editor', body)
        # studio files never shadow a route of the classic editor
        self.assertIn(b'"name"', self.call('GET', '/sysinfo')[2])
        self.assertIn(b'"active"', self.call('GET', '/themes')[2])
        self.assertIn(b'var THEME', self.call('GET', '/theme.js')[2])
        self.assertEqual(self.call('POST', '/themes/new?name=Old')[0], 200)
        self.assertEqual(self.call('GET', '/nothing-here')[0], 404)

    def test_put_and_delete_outside_the_api(self):
        for m in ('PUT', 'DELETE'):
            st, hdr, _ = self.call(m, '/themes', body=b'x' if m == 'PUT' else None)
            self.assertEqual(st, 405)
            self.assertIn('GET', hdr['allow'])


class NoStudioFolder(ApiCase):
    studio_files = None

    def test_root_falls_back_to_the_classic_editor(self):
        st, _, body = self.call('GET', '/')
        self.assertEqual(st, 200)
        self.assertIn(b'classic editor', body)
        self.assertEqual(self.call('GET', '/css/app.css')[0], 404)
        self.assertEqual(self.ok('GET', '/api/v1/info')['app'], 'studio')


class Protection(ApiCase):
    def test_origin_host_and_fetch_site(self):
        me = 'http://127.0.0.1:%d' % self.port
        self.err('POST', '/api/v1/themes', {'name': 'X'}, 403, 'bad-origin', headers={'Origin': 'http://evil.example'})
        self.assertNotIn('X', self.names())
        self.err('GET', '/api/v1/themes', None, 403, 'bad-origin', headers={'Origin': 'http://127.0.0.1:1'})
        self.err('POST', '/api/v1/themes', {'name': 'X'}, 403, 'bad-origin', headers={'Origin': 'null'})
        self.err('GET', '/api/v1/themes', None, 403, 'bad-origin', headers={'Sec-Fetch-Site': 'cross-site'})
        self.err('GET', '/api/v1/themes', None, 403, 'bad-host', headers={'Host': 'evil.example:%d' % self.port})
        self.ok('POST', '/api/v1/themes', {'name': 'X'}, 201, headers={'Origin': me})
        self.ok('GET', '/api/v1/themes', headers={'Origin': me, 'Sec-Fetch-Site': 'same-origin'})
        self.assertEqual(self.call('PUT', '/api/v1/prefs', b'{}', {'Origin': 'http://evil.example'})[0], 403)
        self.assertEqual(self.call('DELETE', '/api/v1/themes/X', headers={'Origin': 'http://evil.example'})[0], 403)
        self.assertIn('X', self.names())

    def test_a_refused_request_with_a_body_still_gets_its_answer(self):
        # the body is read away before the 403, so the client sees the answer and not a reset connection
        for _ in range(25):
            self.assertEqual(self.call('POST', '/api/v1/themes', b'x' * 100000, {'Origin': 'http://evil.example'})[0], 403)
            self.assertEqual(self.call('POST', '/api/v1/themes', b'{}', {'Origin': 'null'})[0], 403)
        self.assertNotIn('X', self.names())

    def test_any_error_with_an_unread_body_still_gets_its_answer(self):
        # wrong method or path: the body nobody wanted is read away before the answer too
        for _ in range(25):
            st, hdr, _ = self.call('PUT', '/themes', b'x' * 100000)
            self.assertEqual((st, hdr['allow']), (405, 'GET, POST'))
            self.assertEqual(self.call('PUT', '/api/v1/info', b'x' * 100000)[0], 405)
            self.assertEqual(self.call('POST', '/api/v1/nope', b'x' * 100000)[0], 404)

    def test_error_format(self):
        self.err('GET', '/api/v1/nope', None, 404, 'not-found')
        self.err('GET', '/api/v1/themes/Nope', None, 404, 'not-found')
        self.err('GET', '/api/v1/themes/bad%20name', None, 400, 'invalid-name')
        self.err('GET', '/api/v1/themes/%2e%2e', None, 400, 'invalid-name')
        self.err('GET', '/api/v1/themes/a%2fb', None, 400, 'bad-path')
        self.err('DELETE', '/api/v1/info', None, 405, 'method-not-allowed')
        st, _, hdr = self.api('DELETE', '/api/v1/info')
        self.assertEqual(hdr['allow'], 'GET')
        st, _, body = self.call('POST', '/api/v1/themes', b'{nope', {'Content-Type': 'application/json'})
        self.assertEqual((st, json.loads(body)['code']), (400, 'bad-json'))
        for raw in (b'', b'[]', b'"x"', b'{"name":"A","settings":{"a":NaN}}', b'\xff\xfe'):
            st, _, body = self.call('POST', '/api/v1/themes', raw, {'Content-Type': 'application/json'})
            self.assertEqual((st, json.loads(body)['code']), (400, 'bad-json'), raw)
        st, _, body = self.call('PUT', '/api/v1/prefs', b'x' * (server.MAX_API_JSON + 1))
        self.assertEqual((st, json.loads(body)['code']), (413, 'too-large'))

    def test_info(self):
        d = self.ok('GET', '/api/v1/info')
        self.assertEqual((d['app'], d['apiVersion'], d['canPushToPS5']), ('studio', 1, True))
        self.assertEqual(d['dataDir'], os.path.abspath(self.data))
        self.assertEqual(d['themes'], len(self.names()))
        self.assertTrue(d['version'])
        self.assertEqual(d['engine']['author'], 'Zhi')
        self.assertEqual(self.ok('GET', '/api/v1')['app'], 'studio')


class ThemeCrud(ApiCase):
    def test_create_empty_theme(self):
        d = self.make_theme('Neon', author='Me', description='Line 1\nLine 2')
        self.assertEqual((d['name'], d['title'], d['author'], d['settings'], d['assets'], d['dropped']),
                         ('Neon', 'Neon', 'Me', {}, [], 0))
        self.assertEqual(set(d), {'name', 'title', 'author', 'description', 'settings', 'assets', 'modified', 'files',
                                  'bytes', 'hasThumb', 'dropped', 'rev'})
        disk = self.disk_json('Neon')
        self.assertEqual((disk['format'], disk['name'], disk['author'], disk['description'], disk['settings']),
                         (2, 'Neon', 'Me', 'Line 1\nLine 2', {}))
        for k in ('wallpapers', 'icons', 'fonts'):
            self.assertTrue(os.path.isdir(os.path.join(self.theme_dir('Neon'), k)))
        listing = {t['name']: t for t in self.ok('GET', '/api/v1/themes')}
        self.assertEqual(set(listing['Neon']), {'name', 'title', 'author', 'description', 'modified', 'files', 'bytes',
                                                'hasThumb'})
        self.assertEqual((listing['Neon']['files'], listing['Neon']['bytes'], listing['Neon']['hasThumb']), (0, 0, False))
        self.assertIn('Default', listing)
        self.assertEqual(self.ok('GET', '/api/v1/themes/Neon')['description'], 'Line 1\nLine 2')

    def test_names(self):
        self.make_theme('Neon')
        self.err('POST', '/api/v1/themes', {'name': 'Neon'}, 409, 'exists')
        self.err('POST', '/api/v1/themes', {'name': 'neon'}, 409, 'exists')
        self.err('POST', '/api/v1/themes', {'name': 'NEON'}, 409, 'exists')
        for bad in ('', '../x', 'a b', 'x' * 41, '.hidden', 'con', 'a/b', 'evil.ztheme', 'nul.txt', 'a\\b', 123, None):
            self.err('POST', '/api/v1/themes', {'name': bad}, 400, 'invalid-name')
        self.err('POST', '/api/v1/themes', {'author': 'x'}, 400, 'invalid-name')
        self.err('POST', '/api/v1/themes', {'name': 'A', 'author': 'x' * 81}, 400, 'bad-field')
        self.err('POST', '/api/v1/themes', {'name': 'A', 'description': 'x' * 1001}, 400, 'bad-field')
        self.err('POST', '/api/v1/themes', {'name': 'A', 'author': 'a\nb'}, 400, 'bad-field')
        self.err('POST', '/api/v1/themes', {'name': 'A', 'settings': [1]}, 400, 'bad-settings')
        self.err('POST', '/api/v1/themes', {'name': 'A', 'from': 'Nope'}, 404, 'not-found')
        self.err('POST', '/api/v1/themes', {'name': 'A', 'from': 5}, 400, 'bad-field')
        self.assertNotIn('A', self.names())

    def test_settings_are_filtered_like_the_payload_does(self):
        settings = {'tileSize': 150, 'tileVertical': True, 'ratio': 0.45, 'offset': -12, 'tabsColor': '#ffffff',
                    'wallpaper': 'bg.png', 'safeAbs': '/data/ZhiThemes/x.png', 'homeTrophiesOn': True,
                    'bad quote': 1, 'q': "it's", 'bs': 'a\\b', 'nested': {'a': 1}, 'lst': [1], 'nul': None,
                    'path': '/etc/passwd', 'dots': '../x', 'themeName': 'zzz', '1abc': 1, 'ctl': 'a\nb'}
        d = self.make_theme('Filtered', settings)
        self.assertEqual(d['settings'], {'tileSize': 150, 'tileVertical': True, 'ratio': 0.45, 'offset': -12,
                                         'tabsColor': '#ffffff', 'wallpaper': 'bg.png',
                                         'safeAbs': '/data/ZhiThemes/x.png', 'fakeTrophiesOn': True})
        self.assertEqual(d['dropped'], 11)
        self.assertEqual(self.disk_json('Filtered')['settings'], d['settings'])
        st, _, body = self.call('POST', '/api/v1/themes', b'{"name":"Inf","settings":{"a":1e999,"b":1}}',
                                {'Content-Type': 'application/json'})
        self.assertEqual(st, 201)
        self.assertEqual((json.loads(body)['settings'], json.loads(body)['dropped']), ({'b': 1}, 1))

    def test_only_changed_keys_round_trip(self):
        self.make_theme('Round')
        want = {'tileSize': 150, 'tileVertical': True, 'wallpaper': 'a.png', 'ratio': 0.45, 'offset': -3, 'big': 12345678901}
        d = self.ok('PUT', '/api/v1/themes/Round', {'settings': want})
        self.assertEqual((d['settings'], d['dropped']), (want, 0))
        self.assertEqual(self.ok('GET', '/api/v1/themes/Round')['settings'], want)
        disk = self.disk_json('Round')['settings']
        self.assertEqual(disk, want)
        self.assertEqual(list(disk), list(want))
        # a PUT replaces: keys that are not sent are gone
        d = self.ok('PUT', '/api/v1/themes/Round', {'settings': {'tileSize': 200}, 'author': 'New', 'description': 'D'})
        self.assertEqual((d['settings'], d['author'], d['description']), ({'tileSize': 200}, 'New', 'D'))
        self.assertEqual(self.disk_json('Round')['settings'], {'tileSize': 200})
        d = self.ok('PUT', '/api/v1/themes/Round', {'settings': {}})
        self.assertEqual((d['settings'], d['author']), ({}, 'New'))         # author stays when not sent
        self.err('PUT', '/api/v1/themes/Round', {}, 400, 'bad-settings')
        self.err('PUT', '/api/v1/themes/Round', {'settings': 'x'}, 400, 'bad-settings')
        self.err('PUT', '/api/v1/themes/Round', {'settings': {}, 'author': 5}, 400, 'bad-field')
        self.err('PUT', '/api/v1/themes/Nope', {'settings': {}}, 404, 'not-found')

    @needs_samples
    def test_the_theme_in_use_of_the_classic_editor_is_never_touched(self):
        self.assertEqual(self.active(), 'Default')
        def active_file():
            with open(os.path.join(self.data, 'active_theme.txt')) as f:
                return f.read()
        before = active_file()
        self.make_theme('A', {'tileSize': 1})
        self.ok('PUT', '/api/v1/themes/A', {'settings': {'tileSize': 2}})
        self.ok('POST', '/api/v1/themes/A/duplicate', {'to': 'B'}, 201)
        self.ok('POST', '/api/v1/themes/B/rename', {'to': 'C'})
        self.ok('DELETE', '/api/v1/themes/C')
        with open(SAMPLES[0], 'rb') as f:
            self.call('POST', '/api/v1/import?name=x.ztheme', f.read())
        self.assertEqual(self.active(), 'Default')
        self.assertEqual(active_file(), before)

    def test_duplicate(self):
        self.make_theme('A', {'tileSize': 1}, author='Me', description='desc')
        self.upload('A', 'fonts', 'f.ttf', FONT)
        self.upload('A', 'wallpapers', 'w.png', PNG)
        st, _, _ = self.call('PUT', '/api/v1/themes/A/thumb', PNG)
        self.assertEqual(st, 200)
        d = self.ok('POST', '/api/v1/themes/A/duplicate', {'to': 'B'}, 201)
        self.assertEqual((d['name'], d['title'], d['author'], d['description'], d['settings'], d['hasThumb']),
                         ('B', 'B', 'Me', 'desc', {'tileSize': 1}, True))
        self.assertEqual([(a['kind'], a['file'], a['size']) for a in d['assets']],
                         [('wallpapers', 'w.png', len(PNG)), ('fonts', 'f.ttf', len(FONT))])
        self.assertEqual(self.call('GET', '/api/v1/themes/B/thumb')[2], PNG)
        # independent copies
        self.ok('PUT', '/api/v1/themes/A', {'settings': {'tileSize': 9}})
        self.ok('DELETE', '/api/v1/themes/A/assets/fonts/f.ttf')
        self.assertEqual(self.ok('GET', '/api/v1/themes/B')['settings'], {'tileSize': 1})
        self.assertEqual(len(self.ok('GET', '/api/v1/themes/B')['assets']), 2)
        self.err('POST', '/api/v1/themes/A/duplicate', {'to': 'b'}, 409, 'exists')
        self.err('POST', '/api/v1/themes/A/duplicate', {'to': 'a b'}, 400, 'invalid-name')
        self.err('POST', '/api/v1/themes/A/duplicate', {}, 400, 'invalid-name')
        self.err('POST', '/api/v1/themes/Nope/duplicate', {'to': 'Z'}, 404, 'not-found')
        # `from` at creation: a copy, with its own settings when given
        d = self.ok('POST', '/api/v1/themes', {'name': 'C', 'from': 'B', 'settings': {'x': 5}}, 201)
        self.assertEqual((d['settings'], d['author'], len(d['assets'])), ({'x': 5}, 'Me', 2))

    def test_rename(self):
        self.make_theme('A', {'tileSize': 1})
        self.upload('A', 'fonts', 'f.ttf', FONT)
        self.call('PUT', '/api/v1/themes/A/thumb', PNG)
        d = self.ok('POST', '/api/v1/themes/A/rename', {'to': 'Z'})
        self.assertEqual((d['name'], d['title'], d['settings'], d['hasThumb']), ('Z', 'Z', {'tileSize': 1}, True))
        self.assertEqual(self.disk_json('Z')['name'], 'Z')
        self.assertTrue(os.path.isfile(os.path.join(self.theme_dir('Z'), 'fonts', 'f.ttf')))
        self.assertFalse(os.path.exists(self.theme_dir('A')))
        self.assertEqual(sorted(os.listdir(os.path.join(self.data, 'Thumbs'))), ['Z.png'])
        self.err('GET', '/api/v1/themes/A', None, 404, 'not-found')
        self.make_theme('Other')
        self.err('POST', '/api/v1/themes/Z/rename', {'to': 'other'}, 409, 'exists')
        self.err('POST', '/api/v1/themes/Z/rename', {'to': 'a b'}, 400, 'invalid-name')
        self.err('POST', '/api/v1/themes/Nope/rename', {'to': 'Q'}, 404, 'not-found')
        d = self.ok('POST', '/api/v1/themes/Z/rename', {'to': 'z'})            # only the case changes
        self.assertEqual(d['name'], 'z')
        self.assertIn('z', os.listdir(os.path.join(self.data, 'Themes')))
        self.assertEqual(sorted(os.listdir(os.path.join(self.data, 'Thumbs'))), ['z.png'])
        self.assertEqual(self.ok('POST', '/api/v1/themes/z/rename', {'to': 'z'})['name'], 'z')

    def test_renaming_the_theme_in_use_follows_it(self):
        self.ok('POST', '/api/v1/themes/Default/rename', {'to': 'Home'})
        self.assertEqual(self.active(), 'Home')
        self.assertIn(b'var THEME', self.call('GET', '/theme.js')[2])

    def test_delete(self):
        self.make_theme('A')
        self.upload('A', 'fonts', 'f.ttf', FONT)
        self.call('PUT', '/api/v1/themes/A/thumb', PNG)
        self.assertEqual(self.ok('DELETE', '/api/v1/themes/A'), {'deleted': 'A'})
        self.assertFalse(os.path.exists(self.theme_dir('A')))
        self.assertEqual(os.listdir(os.path.join(self.data, 'Thumbs')), [])
        self.err('DELETE', '/api/v1/themes/A', None, 404, 'not-found')
        self.err('GET', '/api/v1/themes/A', None, 404, 'not-found')

    def test_deleting_the_theme_in_use_hands_over_to_another(self):
        self.make_theme('Other')
        self.ok('DELETE', '/api/v1/themes/Default')
        self.assertEqual(self.active(), 'Other')
        self.assertIn(b'var THEME', self.call('GET', '/theme.js')[2])
        self.ok('DELETE', '/api/v1/themes/Other')
        self.assertEqual(self.names(), ['Default'])
        self.assertEqual(self.active(), 'Default')

    def test_data_survives_a_restart(self):
        self.make_theme('Keep', {'tileSize': 7}, author='Me')
        self.upload('Keep', 'fonts', 'f.ttf', FONT)
        self.call('PUT', '/api/v1/themes/Keep/thumb', PNG)
        self.ok('PUT', '/api/v1/prefs', {'lang': 'de'})
        self.stop()
        self.start()
        d = self.ok('GET', '/api/v1/themes/Keep')
        self.assertEqual((d['settings'], d['author'], d['hasThumb'], len(d['assets'])), ({'tileSize': 7}, 'Me', True, 1))
        self.assertEqual(self.ok('GET', '/api/v1/prefs'), {'lang': 'de'})


class PackAndImport(ApiCase):
    @needs_samples
    def test_every_sample_imports_without_activation_and_exports_identically(self):
        self.assertEqual(len(SAMPLES), 9)
        for path in SAMPLES:
            with self.subTest(sample=os.path.basename(path)):
                with open(path, 'rb') as f:
                    raw_pack = f.read()
                orig = zipfile.ZipFile(io.BytesIO(raw_pack))
                orig_json = orig.read('theme.json').decode('utf-8')
                orig_doc = json.loads(orig_json)
                st, hdr, body = self.call('POST', '/api/v1/import?name=' + os.path.basename(path), raw_pack,
                                          {'Content-Type': 'application/octet-stream'})
                self.assertEqual(st, 201, body)
                theme = json.loads(body)['theme']
                self.assertEqual(theme, orig_doc['name'])
                self.assertEqual(self.active(), 'Default')
                d = self.ok('GET', '/api/v1/themes/' + theme)
                self.assertEqual(d['settings'], self.disk_json(theme)['settings'])
                self.assertEqual(len(d['assets']), len(orig.namelist()) - 1)
                st, hdr, pack = self.call('GET', '/api/v1/themes/%s/pack' % theme)
                self.assertEqual(st, 200)
                self.assertEqual(hdr['content-type'], 'application/zip')
                self.assertEqual(hdr['content-disposition'], 'attachment; filename="%s.ztheme"' % theme)
                z = zipfile.ZipFile(io.BytesIO(pack))
                self.assertIsNone(z.testzip())
                self.assertEqual(z.read('theme.json').decode('utf-8'), orig_json)
                self.assertEqual(sorted(z.namelist()), sorted(orig.namelist()))
                for n in orig.namelist():
                    self.assertEqual(z.read(n), orig.read(n), n)
                check = self.ok('GET', '/api/v1/themes/%s/pack?check=1' % theme)
                self.assertEqual((check['files'], check['missing']), (len(orig.namelist()) - 1, 0))

    @needs_samples
    def test_collisions_and_replace(self):
        with open(SAMPLES[0], 'rb') as f:
            pack = f.read()
        name = json.loads(zipfile.ZipFile(io.BytesIO(pack)).read('theme.json'))['name']

        def imp(q=''):
            st, _, body = self.call('POST', '/api/v1/import?name=x.ztheme' + q, pack)
            return st, json.loads(body)
        self.assertEqual(imp(), (201, {'theme': name, 'left': []}))
        self.assertEqual(imp(), (201, {'theme': name + '-2', 'left': []}))
        self.assertEqual(imp('&replace=' + name), (201, {'theme': name, 'left': []}))
        self.assertEqual(sorted(n for n in self.names() if n.startswith(name)), [name, name + '-2'])
        st, d = imp('&replace=Nope')
        self.assertEqual((st, d['code']), (404, 'not-found'))
        st, d = imp('&replace=..%2fx')
        self.assertEqual((st, d['code']), (404, 'not-found'))
        self.assertEqual(self.active(), 'Default')

    def test_bad_packs(self):
        def imp(data):
            st, _, body = self.call('POST', '/api/v1/import?name=x.ztheme', data)
            return st, json.loads(body)['code']
        self.assertEqual(imp(b'not a zip at all'), (400, 'bad-pack'))
        self.assertEqual(imp(b''), (400, 'empty'))
        self.assertEqual(imp(make_pack({'readme.txt': b'x'})), (400, 'bad-pack'))
        self.assertEqual(imp(make_pack({'theme.json': theme_json(), '../evil.txt': b'x'})), (400, 'bad-pack'))
        self.assertEqual(imp(make_pack({'theme.json': theme_json(), 'C:/evil.txt': b'x'})), (400, 'bad-pack'))
        self.assertEqual(imp(make_pack({'theme.json': theme_json(), 'fonts/../../evil.otf': FONT})), (400, 'bad-pack'))
        self.assertEqual(imp(make_pack({'theme.json': '{"format": 1}'})), (400, 'bad-pack'))
        self.assertEqual(self.names(), ['Default'])
        # unsafe values in a pack are left out, the rest is installed
        st, _, body = self.call('POST', '/api/v1/import?name=x.ztheme',
                                make_pack({'theme.json': theme_json('Mixed', {'tileSize': 1, 'bad': "it's", 'p': '/etc/x'})}))
        self.assertEqual(st, 201)
        self.assertEqual(self.ok('GET', '/api/v1/themes/Mixed')['settings'], {'tileSize': 1})

    @needs_samples
    def test_font_round_trip_through_pack_and_import(self):
        with zipfile.ZipFile(next(p for p in SAMPLES if p.endswith('RoundAround.ztheme'))) as z:
            font = z.read('fonts/Matcha_Style.otf')
        self.make_theme('Round', {'systemFont': 'Matcha_Style.otf', 'tileCorners': 70, 'folders': "x"}, author='Me')
        self.upload('Round', 'fonts', 'Matcha_Style.otf', font)
        st, hdr, pack = self.call('GET', '/api/v1/themes/Round/pack')
        self.assertEqual(st, 200)
        z = zipfile.ZipFile(io.BytesIO(pack))
        self.assertEqual(sorted(z.namelist()), ['fonts/Matcha_Style.otf', 'theme.json'])
        self.assertEqual(z.read('fonts/Matcha_Style.otf'), font)
        doc = json.loads(z.read('theme.json'))
        self.assertEqual((doc['name'], doc['author'], doc['settings']),
                         ('Round', 'Me', {'systemFont': 'Matcha_Style.otf', 'tileCorners': 70}))    # personal keys stay home
        st, _, body = self.call('POST', '/api/v1/import?name=Round.ztheme', pack)
        self.assertEqual((st, json.loads(body)), (201, {'theme': 'Round-2', 'left': []}))
        d = self.ok('GET', '/api/v1/themes/Round-2')
        self.assertEqual(d['settings'], {'systemFont': 'Matcha_Style.otf', 'tileCorners': 70})
        st, _, got = self.call('GET', '/api/v1/themes/Round-2/assets/fonts/Matcha_Style.otf')
        self.assertEqual((st, got), (200, font))

    def test_pack_of_a_missing_theme(self):
        self.err('GET', '/api/v1/themes/Nope/pack', None, 404, 'not-found')


class Assets(ApiCase):
    def setUp(self):
        super().setUp()
        self.make_theme('Art')

    def listing(self):
        return {(a['kind'], a['file']): a['size'] for a in self.ok('GET', '/api/v1/themes/Art')['assets']}

    def test_upload_and_list(self):
        self.assertEqual(self.upload('Art', 'fonts', 'f.ttf', FONT), {'kind': 'fonts', 'file': 'f.ttf', 'size': len(FONT)})
        self.assertEqual(self.upload('Art', 'wallpapers', 'wall.PNG', PNG)['file'], 'wall.png')
        self.upload('Art', 'wallpapers', 'clip.mp4', MP4)
        self.upload('Art', 'icons', 'ico.png', PNG)
        self.upload('Art', 'icons', 'ico.JPEG', JPG)
        self.assertEqual(self.listing(), {('wallpapers', 'wall.png'): len(PNG), ('wallpapers', 'clip.mp4'): len(MP4),
                                          ('icons', 'ico.png'): len(PNG), ('icons', 'ico.jpeg'): len(JPG),
                                          ('fonts', 'f.ttf'): len(FONT)})
        d = self.ok('GET', '/api/v1/themes/Art')
        self.assertEqual((d['files'], d['bytes']), (5, 2 * len(PNG) + len(MP4) + len(JPG) + len(FONT)))
        # the same name again replaces the file
        self.upload('Art', 'icons', 'ico.png', PNG + b'more')
        self.assertEqual(self.listing()[('icons', 'ico.png')], len(PNG) + 4)

    def test_file_types_are_checked_by_name_and_by_content(self):
        def bad(kind, name, data, code='bad-type', status=415):
            st, _, body = self.call('POST', '/api/v1/themes/Art/assets/%s?filename=%s' % (kind, name), data)
            self.assertEqual((st, json.loads(body)['code']), (status, code), (kind, name))
        bad('fonts', 'x.exe', FONT)
        bad('fonts', 'x.mp4', MP4)
        bad('fonts', 'x.ttf', PNG)                   # a picture in a font's name
        bad('icons', 'x.gif', b'GIF89a' + b'\0' * 20)
        bad('icons', 'x.mp4', MP4)
        bad('wallpapers', 'x.svg', b'<svg/>')
        bad('wallpapers', 'x.mp4', PNG)              # content does not match the name
        bad('wallpapers', 'noext', PNG)
        bad('avatars', 'x.png', PNG, 'invalid-kind', 400)
        bad('wallpapers', '', PNG, 'bad-filename', 400)
        bad('wallpapers', 'x' * 300 + '.png', PNG, 'bad-filename', 400)
        bad('wallpapers', 'x.png', b'', 'empty', 400)
        self.assertEqual(self.listing(), {})
        for k in ('wallpapers', 'icons', 'fonts'):
            self.assertEqual(os.listdir(os.path.join(self.theme_dir('Art'), k)), [])      # no .part left behind

    def test_file_names_are_made_safe(self):
        self.assertEqual(self.upload('Art', 'icons', 'My Wall (1).png', PNG)['file'], server.upload_name('My Wall (1).png'))
        self.assertEqual(self.upload('Art', 'icons', '../../evil.png', PNG)['file'], 'evil.png')
        self.assertEqual(self.upload('Art', 'icons', 'con.png', PNG)['file'], 'f-con.png')
        self.assertEqual(self.upload('Art', 'icons', 'ünï.png', PNG)['file'], server.upload_name('ünï.png'))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'evil.png')))
        self.assertFalse(os.path.exists(os.path.join(self.data, 'evil.png')))
        for (kind, file), _ in self.listing().items():
            self.assertTrue(server.file_name_ok(file), file)

    def test_unknown_theme_and_unreadable_names(self):
        self.upload('Nope', 'icons', 'x.png', PNG, status=404)
        st, _, body = self.call('POST', '/api/v1/themes/bad%20name/assets/icons?filename=x.png', PNG)
        self.assertEqual((st, json.loads(body)['code']), (400, 'invalid-name'))

    def test_size_cap(self):
        s = socket.create_connection(('127.0.0.1', self.port), timeout=30)
        s.sendall(('POST /api/v1/themes/Art/assets/wallpapers?filename=big.mp4 HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n'
                   'Content-Length: %d\r\n\r\n' % (self.port, server.MAX_ASSET_UPLOAD + 1)).encode())
        s.shutdown(socket.SHUT_WR)
        data = b''
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
        s.close()
        self.assertTrue(data.startswith(b'HTTP/1.0 413') or data.startswith(b'HTTP/1.1 413'), data[:60])
        self.assertIn(b'too-large', data)

    def test_download_and_ranges(self):
        data = bytes(range(256)) * 40
        movie = MP4 + data
        self.upload('Art', 'wallpapers', 'clip.mp4', movie)
        self.upload('Art', 'fonts', 'f.otf', b'OTTO' + data)
        self.upload('Art', 'icons', 'i.webp', WEBP)
        n = len(movie)
        url = '/api/v1/themes/Art/assets/wallpapers/clip.mp4'
        st, hdr, body = self.call('GET', url)
        self.assertEqual((st, body), (200, movie))
        self.assertEqual(hdr['content-type'], 'video/mp4')
        self.assertEqual(hdr['accept-ranges'], 'bytes')
        self.assertEqual(hdr['x-content-type-options'], 'nosniff')
        self.assertEqual(hdr['content-length'], str(n))
        self.assertEqual(self.call('GET', '/api/v1/themes/Art/assets/fonts/f.otf')[1]['content-type'], 'font/otf')
        self.assertEqual(self.call('GET', '/api/v1/themes/Art/assets/icons/i.webp')[1]['content-type'], 'image/webp')

        def rng(value):
            return self.call('GET', url, headers={'Range': value})
        st, hdr, body = rng('bytes=0-9')
        self.assertEqual((st, body, hdr['content-range'], hdr['content-length']), (206, movie[0:10], 'bytes 0-9/%d' % n, '10'))
        st, hdr, body = rng('bytes=100-')
        self.assertEqual((st, body, hdr['content-range']), (206, movie[100:], 'bytes 100-%d/%d' % (n - 1, n)))
        st, hdr, body = rng('bytes=-7')
        self.assertEqual((st, body, hdr['content-range']), (206, movie[-7:], 'bytes %d-%d/%d' % (n - 7, n - 1, n)))
        st, hdr, body = rng('bytes=5-99999999')
        self.assertEqual((st, body, hdr['content-range']), (206, movie[5:], 'bytes 5-%d/%d' % (n - 1, n)))
        st, hdr, body = rng('bytes=-99999999')
        self.assertEqual((st, body), (206, movie))
        st, hdr, body = rng('bytes=%d-' % n)
        self.assertEqual((st, hdr['content-range']), (416, 'bytes */%d' % n))
        self.assertEqual(json.loads(body)['code'], 'range-not-satisfiable')
        self.assertEqual(rng('bytes=%d-%d' % (n + 5, n + 9))[0], 416)
        self.assertEqual(rng('bytes=-0')[0], 416)
        for ignored in ('bytes=7-3', 'bytes=0-1,5-6', 'bytes=', 'bytes=-', 'items=0-5', 'bytes=a-b', 'garbage'):
            st, hdr, body = rng(ignored)
            self.assertEqual((st, body), (200, movie), ignored)

    def test_delete_and_missing_files(self):
        self.upload('Art', 'icons', 'i.png', PNG)
        self.assertEqual(self.ok('DELETE', '/api/v1/themes/Art/assets/icons/i.png'), {'deleted': 'i.png'})
        self.assertEqual(self.listing(), {})
        self.err('DELETE', '/api/v1/themes/Art/assets/icons/i.png', None, 404, 'not-found')
        self.err('GET', '/api/v1/themes/Art/assets/icons/i.png', None, 404, 'not-found')
        self.err('GET', '/api/v1/themes/Art/assets/avatars/i.png', None, 400, 'invalid-kind')
        for bad in ('%2e%2e', '..%5cx.png', '.hidden', 'a%2fb.png', 'x.png.part'):
            st, _, body = self.call('GET', '/api/v1/themes/Art/assets/icons/' + bad)
            self.assertIn(st, (400, 404), bad)
            self.assertNotIn(SECRET, body)
        with open(os.path.join(self.theme_dir('Art'), 'icons', 'half.png.part'), 'wb') as f:
            f.write(PNG)
        self.assertEqual(self.listing(), {})
        self.err('GET', '/api/v1/themes/Art/assets/icons/half.png.part', None, 404, 'not-found')

    def test_touching_files_changes_the_modified_time(self):
        before = self.ok('GET', '/api/v1/themes/Art')['modified']
        os.utime(os.path.join(self.theme_dir('Art'), 'theme.json'), (before - 1000, before - 1000))
        self.assertEqual(self.ok('GET', '/api/v1/themes/Art')['modified'], before - 1000)
        self.upload('Art', 'icons', 'i.png', PNG)
        self.assertGreaterEqual(self.ok('GET', '/api/v1/themes/Art')['modified'], before)


class Thumbnails(ApiCase):
    def setUp(self):
        super().setUp()
        self.make_theme('Art')
        self.thumbs = os.path.join(self.data, 'Thumbs')

    def test_put_get_replace_delete(self):
        self.err('GET', '/api/v1/themes/Art/thumb', None, 404, 'not-found')
        st, _, body = self.call('PUT', '/api/v1/themes/Art/thumb', PNG)
        self.assertEqual((st, json.loads(body)), (200, {'hasThumb': True, 'size': len(PNG)}))
        st, hdr, got = self.call('GET', '/api/v1/themes/Art/thumb')
        self.assertEqual((st, got, hdr['content-type']), (200, PNG, 'image/png'))
        self.assertTrue(self.ok('GET', '/api/v1/themes/Art')['hasThumb'])
        self.assertEqual({t['name']: t['hasThumb'] for t in self.ok('GET', '/api/v1/themes')}['Art'], True)
        for data, ext, ctype in ((JPG, 'jpg', 'image/jpeg'), (WEBP, 'webp', 'image/webp'), (PNG, 'png', 'image/png')):
            self.assertEqual(self.call('PUT', '/api/v1/themes/Art/thumb', data)[0], 200)
            self.assertEqual(os.listdir(self.thumbs), ['Art.' + ext])             # only one thumbnail per theme
            st, hdr, got = self.call('GET', '/api/v1/themes/Art/thumb')
            self.assertEqual((got, hdr['content-type']), (data, ctype))
        self.assertEqual(self.ok('DELETE', '/api/v1/themes/Art/thumb'), {'hasThumb': False})
        self.assertEqual(os.listdir(self.thumbs), [])
        self.err('GET', '/api/v1/themes/Art/thumb', None, 404, 'not-found')
        self.assertEqual(self.ok('DELETE', '/api/v1/themes/Art/thumb'), {'hasThumb': False})   # nothing to delete: fine

    def test_replacing_never_leaves_a_theme_without_its_thumbnail(self):
        # the library asks for the picture while the editor saves a new one: it must be there at every moment
        store = self.httpd.backend.store
        self.call('PUT', '/api/v1/themes/Art/thumb', PNG)
        seen = []
        real = store_part.write_atomic

        def watched(path, data):
            seen.append(os.path.basename(store.thumb_file('Art')))      # what a GET gets right before the write ...
            done = real(path, data)
            seen.append(os.path.basename(store.thumb_file('Art')))      # ... and right after it
            return done
        with mock.patch.object(store_part, 'write_atomic', watched):
            self.assertEqual(self.call('PUT', '/api/v1/themes/Art/thumb', WEBP)[0], 200)
        self.assertEqual(seen, ['Art.png', 'Art.png'])                  # the old one until the new one is whole
        self.assertEqual(os.listdir(self.thumbs), ['Art.webp'])
        # a write that fails keeps the old picture
        with mock.patch.object(store_part, 'write_atomic', lambda path, data: False):
            st, _, body = self.call('PUT', '/api/v1/themes/Art/thumb', PNG)
        self.assertEqual((st, json.loads(body)['code']), (500, 'write-failed'))
        self.assertEqual(os.listdir(self.thumbs), ['Art.webp'])
        self.assertEqual(self.call('GET', '/api/v1/themes/Art/thumb')[2], WEBP)

    def test_limits_and_types(self):
        def put(data, name='Art'):
            st, _, body = self.call('PUT', '/api/v1/themes/%s/thumb' % name, data)
            return st, json.loads(body)['code']
        self.assertEqual(put(b'just text, not a picture'), (415, 'bad-type'))
        self.assertEqual(put(b'<svg xmlns="http://www.w3.org/2000/svg"/>'), (415, 'bad-type'))
        self.assertEqual(put(b'GIF89a' + b'\0' * 30), (415, 'bad-type'))
        self.assertEqual(put(b''), (400, 'empty'))
        self.assertEqual(put(PNG + b'\0' * (server.MAX_THUMB - len(PNG) + 1)), (413, 'too-large'))
        self.assertEqual(put(PNG, 'Nope'), (404, 'not-found'))
        st, _, _ = self.call('PUT', '/api/v1/themes/Art/thumb', PNG + b'\0' * (server.MAX_THUMB - len(PNG)))
        self.assertEqual(st, 200)                                                  # exactly 512 KB is fine
        self.assertEqual(os.listdir(self.thumbs), ['Art.png'])

    def test_follows_rename_duplicate_delete(self):
        self.call('PUT', '/api/v1/themes/Art/thumb', JPG)
        self.ok('POST', '/api/v1/themes/Art/duplicate', {'to': 'Copy'}, 201)
        self.assertEqual(sorted(os.listdir(self.thumbs)), ['Art.jpg', 'Copy.jpg'])
        self.ok('POST', '/api/v1/themes/Art/rename', {'to': 'Moved'})
        self.assertEqual(sorted(os.listdir(self.thumbs)), ['Copy.jpg', 'Moved.jpg'])
        self.assertEqual(self.call('GET', '/api/v1/themes/Moved/thumb')[2], JPG)
        self.ok('DELETE', '/api/v1/themes/Moved')
        self.assertEqual(os.listdir(self.thumbs), ['Copy.jpg'])


class PrefsBackupInfo(ApiCase):
    def test_prefs(self):
        self.assertEqual(self.ok('GET', '/api/v1/prefs'), {})
        prefs = {'lang': 'de', 'view': {'zoom': 1.5, 'tabs': ['a', 'b']}, 'ünï': 'ö'}
        self.assertEqual(self.ok('PUT', '/api/v1/prefs', prefs), prefs)
        self.assertEqual(self.ok('GET', '/api/v1/prefs'), prefs)
        with open(os.path.join(self.data, 'prefs.json'), encoding='utf-8') as f:
            self.assertEqual(json.load(f), prefs)
        self.ok('PUT', '/api/v1/prefs', {'only': 1})
        self.assertEqual(self.ok('GET', '/api/v1/prefs'), {'only': 1})                 # a PUT replaces
        self.err('PUT', '/api/v1/prefs', None, 400, 'bad-json')
        st, _, body = self.call('PUT', '/api/v1/prefs', b'[1,2]')
        self.assertEqual((st, json.loads(body)['code']), (400, 'bad-json'))
        big = json.dumps({'x': 'a' * server.MAX_PREFS}).encode()
        st, _, body = self.call('PUT', '/api/v1/prefs', big)
        self.assertEqual((st, json.loads(body)['code']), (413, 'too-large'))
        ok = json.dumps({'x': 'a' * (server.MAX_PREFS - 20)}).encode()
        self.assertEqual(self.call('PUT', '/api/v1/prefs', ok)[0], 200)
        self.assertEqual(self.call('DELETE', '/api/v1/prefs')[0], 405)

    @needs_samples
    def test_backup_and_restore_into_a_fresh_data_folder(self):
        with zipfile.ZipFile(next(p for p in SAMPLES if p.endswith('RoundAround.ztheme'))) as z:
            font = z.read('fonts/Matcha_Style.otf')
        self.make_theme('Round', {'systemFont': 'Matcha_Style.otf', 'tileCorners': 70}, author='Me')
        self.upload('Round', 'fonts', 'Matcha_Style.otf', font)
        self.call('PUT', '/api/v1/themes/Round/thumb', PNG)
        self.make_theme('Plain', {'tileSize': 3})
        st, hdr, backup = self.call('GET', '/api/v1/backup')
        self.assertEqual(st, 200)
        self.assertEqual(hdr['content-type'], 'application/zip')
        self.assertRegex(hdr['content-disposition'], r'^attachment; filename="ps5-theme-studio-backup-\d{8}-\d{6}\.zip"$')
        z = zipfile.ZipFile(io.BytesIO(backup))
        self.assertIsNone(z.testzip())
        self.assertEqual(sorted(z.namelist()),
                         ['Default.ztheme', 'Plain.ztheme', 'Round.ztheme', 'manifest.json', 'thumbs/Round.png'])
        manifest = json.loads(z.read('manifest.json'))
        self.assertEqual(manifest['format'], 1)
        self.assertEqual(sorted(t['name'] for t in manifest['themes']), ['Default', 'Plain', 'Round'])
        inner = zipfile.ZipFile(io.BytesIO(z.read('Round.ztheme')))
        self.assertEqual(inner.read('fonts/Matcha_Style.otf'), font)
        # restore into another, empty data folder: the same names, settings, files and thumbnail
        other = self.start(os.path.join(self.tmp, 'data2'))
        port2 = other.server_address[1]
        d = json.loads(self.call('POST', '/api/v1/restore', backup, port=port2)[2])
        self.assertEqual((sorted(d['restored']), d['failed']), (['Default-2', 'Plain', 'Round'], []))   # Default exists there
        rd = self.ok('GET', '/api/v1/themes/Round', port=port2)
        self.assertEqual((rd['settings'], rd['author'], rd['hasThumb']),
                         ({'systemFont': 'Matcha_Style.otf', 'tileCorners': 70}, 'Me', True))
        self.assertEqual(self.call('GET', '/api/v1/themes/Round/thumb', port=port2)[2], PNG)
        self.assertEqual(self.call('GET', '/api/v1/themes/Round/assets/fonts/Matcha_Style.otf', port=port2)[2], font)
        self.assertEqual(self.ok('GET', '/api/v1/themes/Plain', port=port2)['settings'], {'tileSize': 3})
        self.assertEqual(self.call('GET', '/themes/active', port=port2)[2], b'Default')
        # restoring on top of the same data: every name collides and gets -2
        d = json.loads(self.call('POST', '/api/v1/restore', backup, port=port2)[2])
        self.assertEqual(sorted(d['restored']), ['Default-3', 'Plain-2', 'Round-2'])
        self.assertEqual(self.call('GET', '/api/v1/themes/Round-2/thumb', port=port2)[2], PNG)

    def test_bad_restores(self):
        def restore(data):
            st, _, body = self.call('POST', '/api/v1/restore', data)
            return st, json.loads(body).get('code')
        self.assertEqual(restore(b'not a zip'), (400, 'bad-zip'))
        self.assertEqual(restore(b''), (400, 'empty'))
        self.assertEqual(restore(make_pack({'readme.txt': b'x'})), (400, 'not-a-backup'))
        good = make_pack({'A.ztheme': make_pack({'theme.json': theme_json('A')})})
        self.assertEqual(restore(make_pack({'../A.ztheme': make_pack({'theme.json': theme_json('A')})})), (400, 'bad-zip'))
        self.assertEqual(restore(make_pack({'sub/A.ztheme': b'x'})), (400, 'not-a-backup'))      # only flat names count
        self.assertEqual(self.names(), ['Default'])
        st, _, body = self.call('POST', '/api/v1/restore', make_pack({'A.ztheme': b'broken', 'B.ztheme': make_pack(
            {'theme.json': theme_json('B')})}))
        d = json.loads(body)
        self.assertEqual((st, d['restored'], [f['file'] for f in d['failed']]), (200, ['B'], ['A.ztheme']))
        self.assertEqual(restore(good), (200, None))
        self.assertEqual(self.names(), ['A', 'B', 'Default'])
        self.assertEqual(self.active(), 'Default')


class Ps5Config(ApiCase):
    def test_default_save_validate(self):
        self.assertEqual(self.ok('GET', '/api/v1/ps5'), {'host': '', 'port': 4444, 'configured': False})
        d = self.ok('PUT', '/api/v1/ps5', {'host': ' 192.168.1.50 '})
        self.assertEqual(d, {'host': '192.168.1.50', 'port': 4444, 'configured': True})
        with open(os.path.join(self.data, 'ps5.json')) as f:
            self.assertEqual(json.load(f), {'host': '192.168.1.50', 'port': 4444})
        for host in ('10.1.2.3', '172.16.0.9', '172.31.255.1', '169.254.4.4', 'fe80::1', 'PS5.local', 'my-ps5.local',
                     '[fe80::2]', 'fd00::5'):
            d = self.ok('PUT', '/api/v1/ps5', {'host': host, 'port': 4445})
            self.assertEqual((d['host'], d['port'], d['configured']), (host.strip('[]').lower(), 4445, True), host)
        before = self.ok('GET', '/api/v1/ps5')
        for host in ('http://192.168.1.50', '192.168.1.50/x', '192.168.1.50:4444', '8.8.8.8', '1.1.1.1', '172.32.0.1',
                     '11.0.0.1', 'example.com', 'ps5', 'localhost.evil.com', 'a b.local', 'x@192.168.1.5', '192.168.1.5?x',
                     'fe80::1%eth0', '2001:4860:4860::8888', '::ffff:8.8.8.8', '3232235777', '-bad.local', 5, [], {}):
            self.err('PUT', '/api/v1/ps5', {'host': host}, 400, 'bad-host')
        for port in (80, 22, 1023, 65536, 0, -1, 'abc', 4444.5, True):
            self.err('PUT', '/api/v1/ps5', {'host': '192.168.1.5', 'port': port}, 400, 'bad-port')
        self.assertEqual(self.ok('GET', '/api/v1/ps5'), before)                      # refused values are not saved
        self.assertEqual(self.ok('PUT', '/api/v1/ps5', {'host': ''})['configured'], False)
        self.assertEqual(self.ok('GET', '/api/v1/ps5')['host'], '')

    def test_survives_a_restart(self):
        self.ok('PUT', '/api/v1/ps5', {'host': 'ps5.local', 'port': 5555})
        self.stop()
        self.start()
        self.assertEqual(self.ok('GET', '/api/v1/ps5'), {'host': 'ps5.local', 'port': 5555, 'configured': True})

    def test_a_hand_edited_file_is_checked_again(self):
        with open(os.path.join(self.data, 'ps5.json'), 'w') as f:
            json.dump({'host': '8.8.8.8', 'port': 80}, f)
        self.assertEqual(self.ok('GET', '/api/v1/ps5'), {'host': '', 'port': 4444, 'configured': False})
        with open(os.path.join(self.data, 'ps5.json'), 'w') as f:
            f.write('{broken')
        self.assertEqual(self.ok('GET', '/api/v1/ps5')['configured'], False)


class Ps5Ssrf(ApiCase):
    loopback = False

    def test_only_the_own_network(self):
        for host in ('127.0.0.1', '::1', 'localhost', '127.1.2.3', '0.0.0.0', '8.8.8.8', 'example.com', '[::1]'):
            self.err('PUT', '/api/v1/ps5', {'host': host}, 400, 'bad-host')
            self.err('POST', '/api/v1/ps5/test', {'host': host}, 400, 'bad-host')
            self.err('POST', '/api/v1/ps5/send', {'host': host, 'theme': 'Default'}, 400, 'bad-host')
            self.err('POST', '/api/v1/ps5/use', {'host': host, 'name': 'Default'}, 400, 'bad-host')
        self.err('POST', '/api/v1/ps5/test', None, 400, 'no-ps5')
        self.err('POST', '/api/v1/ps5/test', {'host': 'http://192.168.1.5'}, 400, 'bad-host')
        self.err('POST', '/api/v1/ps5/test', {'host': '192.168.1.5', 'port': 25}, 400, 'bad-port')

    def test_a_name_that_points_outside_is_refused(self):
        def fake_getaddrinfo(host, port, *a, **kw):
            ip = {'evil.local': '93.184.216.34', 'mixed.local': '192.168.1.9', 'ok.local': '192.168.1.9'}[host]
            out = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, port))]
            if host == 'mixed.local':
                out.append((socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.4.4', port)))
            return out
        with mock.patch.object(ps5_part, 'resolve_name', fake_getaddrinfo), \
                mock.patch.object(ps5_part, 'PS5_TIMEOUT', 0.3):
            self.err('POST', '/api/v1/ps5/test', {'host': 'evil.local'}, 400, 'bad-host')
            self.err('POST', '/api/v1/ps5/test', {'host': 'mixed.local'}, 400, 'bad-host')
            d = self.ok('POST', '/api/v1/ps5/test', {'host': 'ok.local', 'port': closed_port()})
            self.assertFalse(d['ok'])
            self.assertIn(d['reason'], ('unreachable', 'timeout'))

    def test_a_name_that_does_not_resolve_is_just_unreachable(self):
        with mock.patch.object(ps5_part, 'resolve_name', side_effect=socket.gaierror('nope')):
            d = self.ok('POST', '/api/v1/ps5/test', {'host': 'nothing.local'})
        self.assertEqual((d['ok'], d['reason']), (False, 'unreachable'))

    def test_discovery_scans_only_a_private_network(self):
        with mock.patch.object(ps5_part, 'local_ipv4', return_value='192.168.7.23'):
            hosts = server.default_scan_hosts()
        self.assertEqual(len(hosts), 253)
        self.assertNotIn('192.168.7.23', hosts)
        self.assertEqual((hosts[0], hosts[-1]), ('192.168.7.1', '192.168.7.254'))
        self.assertEqual(len(set(hosts)), 253)
        for ip in ('8.8.8.8', '127.0.0.1', '', '100.64.1.1', '172.32.1.1'):
            with mock.patch.object(ps5_part, 'local_ipv4', return_value=ip):
                self.assertEqual(server.default_scan_hosts(), [], ip)
        for ip in ('10.0.0.5', '172.20.1.1', '169.254.3.3'):
            with mock.patch.object(ps5_part, 'local_ipv4', return_value=ip):
                self.assertEqual(len(server.default_scan_hosts()), 253, ip)
        # loopback is never probed without the flag, even when a scan range names it
        fake = self.fake_ps5()
        self.httpd.backend.scan_hosts = ['127.0.0.1', '8.8.8.8']
        self.assertEqual(self.ok('POST', '/api/v1/ps5/discover', {'port': fake.port}, ), [])
        self.assertEqual(fake.hits, [])


class Ps5Link(ApiCase):
    def setUp(self):
        super().setUp()
        self.ps5 = self.fake_ps5()
        self.ok('PUT', '/api/v1/ps5', {'host': '127.0.0.1', 'port': self.ps5.port})

    def test_test(self):
        d = self.ok('POST', '/api/v1/ps5/test')
        self.assertEqual((d['ok'], d['name'], d['version'], d['build'], d['fw'], d['author'], d['host'], d['port']),
                         (True, 'ZhiThemes', '0.1.1-alpha', 451, '9.60', 'Zhi', '127.0.0.1', self.ps5.port))
        self.assertEqual(d['raw']['name'], 'ZhiThemes')
        # an address in the request wins over the saved one, without being saved
        other = self.fake_ps5(sysinfo={'name': 'ZhiThemes', 'version': '9.9', 'fw': '13.00'})
        d = self.ok('POST', '/api/v1/ps5/test', {'host': '127.0.0.1', 'port': other.port})
        self.assertEqual((d['ok'], d['version'], d['fw']), (True, '9.9', '13.00'))
        self.assertEqual(self.ok('GET', '/api/v1/ps5')['port'], self.ps5.port)

    def test_failures_are_answers_not_errors(self):
        self.ps5.sysinfo = {'name': 'Something else'}
        d = self.ok('POST', '/api/v1/ps5/test')
        self.assertEqual((d['ok'], d['reason']), (False, 'not-zhithemes'))
        self.assertNotIn('raw', d)
        self.ps5.sysinfo_status = 404
        self.ps5.sysinfo = {'name': 'ZhiThemes'}
        self.assertEqual(self.ok('POST', '/api/v1/ps5/test')['reason'], 'not-zhithemes')
        d = self.ok('POST', '/api/v1/ps5/test', {'host': '127.0.0.1', 'port': closed_port()})
        self.assertEqual((d['ok'], d['reason']), (False, 'unreachable'))
        # something that is not even HTTP
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        s.listen(1)

        def junk():
            c, _ = s.accept()
            c.recv(1024)
            c.sendall(b'SSH-2.0-OpenSSH\r\n')
            c.close()
        t = threading.Thread(target=junk, daemon=True)
        t.start()
        d = self.ok('POST', '/api/v1/ps5/test', {'host': '127.0.0.1', 'port': s.getsockname()[1]})
        s.close()
        self.assertEqual((d['ok'], d['reason']), (False, 'bad-response'))

    def test_timeout(self):
        self.ps5.delay = 1.5
        with mock.patch.object(ps5_part, 'PS5_TIMEOUT', 0.3):
            t0 = time.time()
            d = self.ok('POST', '/api/v1/ps5/test')
        self.assertEqual((d['ok'], d['reason']), (False, 'timeout'))
        self.assertLess(time.time() - t0, 1.4)

    def test_redirects_are_not_followed(self):
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        s.listen(2)
        seen = []

        def redirect():
            for _ in range(2):
                try:
                    c, _ = s.accept()
                except OSError:
                    return
                seen.append(c.recv(2048))
                c.sendall(b'HTTP/1.0 302 Found\r\nLocation: http://127.0.0.1:%d/sysinfo\r\nContent-Length: 0\r\n\r\n'
                          % self.ps5.port)
                c.close()
        threading.Thread(target=redirect, daemon=True).start()
        d = self.ok('POST', '/api/v1/ps5/test', {'host': '127.0.0.1', 'port': s.getsockname()[1]})
        s.close()
        self.assertEqual((d['ok'], d['reason']), (False, 'not-zhithemes'))
        self.assertEqual(self.ps5.hits, [])

    def test_send_install_and_resend(self):
        self.make_theme('Art', {'systemFont': 'f.ttf', 'tileSize': 150}, author='Me')
        self.upload('Art', 'fonts', 'f.ttf', FONT)
        self.upload('Art', 'wallpapers', 'unused.png', PNG)
        d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art'})
        self.assertEqual((d['ok'], d['theme'], d['replaced'], d['activated'], d['host'], d['port']),
                         (True, 'Art', False, True, '127.0.0.1', self.ps5.port))
        self.assertGreater(d['bytes'], 0)
        self.assertIsInstance(d['seconds'], float)
        path, body = self.ps5.installs[0]
        self.assertEqual(path, '/install?name=Art.ztheme')
        z = zipfile.ZipFile(io.BytesIO(body))
        self.assertEqual(sorted(z.namelist()), ['fonts/f.ttf', 'theme.json'])          # the unused wallpaper stays home
        self.assertEqual(d['bytes'], len(body))
        pack = zipfile.ZipFile(io.BytesIO(self.call('GET', '/api/v1/themes/Art/pack')[2]))
        for n in pack.namelist():
            self.assertEqual(z.read(n), pack.read(n), n)
        self.assertEqual(json.loads(z.read('theme.json'))['settings'], {'systemFont': 'f.ttf', 'tileSize': 150})
        self.assertEqual((self.ps5.active, self.ps5.themes), ('Art', ['Zed', 'Art']))
        # sending it again replaces the theme there, it does not make Art-2
        d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art', 'activate': True})
        self.assertEqual((d['ok'], d['replaced'], d['theme']), (True, True, 'Art'))
        self.assertEqual(self.ps5.installs[1][0], '/install?name=Art.ztheme&replace=Art')
        self.assertEqual(self.ps5.themes, ['Zed', 'Art'])
        self.assertEqual(self.ps5.uses, [])
        self.assertEqual(self.active(), 'Default')                                   # nothing changed on this PC

    def test_send_clamps_out_of_range_values_this_pc_s_copy_keeps_them(self):
        # studio/data/fields.json: tileSize is a number field with min 40, max 400
        lo, hi = server.field_bounds()['tileSize']
        self.assertEqual((lo, hi), (40, 400))
        self.make_theme('Huge', {'tileSize': 999999, 'tileCorners': -500})
        d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Huge'})
        self.assertTrue(d['ok'])
        sent = json.loads(zipfile.ZipFile(io.BytesIO(self.ps5.installs[0][1])).read('theme.json'))['settings']
        self.assertEqual(sent, {'tileSize': hi, 'tileCorners': 0})
        # this PC's own copy (and the download pack) keep the exact value the theme was created with
        self.assertEqual(self.ok('GET', '/api/v1/themes/Huge')['settings'], {'tileSize': 999999, 'tileCorners': -500})
        pack = json.loads(zipfile.ZipFile(io.BytesIO(self.call('GET', '/api/v1/themes/Huge/pack')[2])).read('theme.json'))
        self.assertEqual(pack['settings'], {'tileSize': 999999, 'tileCorners': -500})

    def test_resend_keeps_the_cover_switches_of_the_console(self):
        # the Covers view writes its switches into the active theme on the console, not into the copy here
        self.make_theme('Art', {'tileSize': 150, 'logoOn': False})
        self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art'})
        self.assertEqual(self.ps5.active, 'Art')
        self.ps5.theme_js = ('var THEME = {\n    tileSize: 150,\n    customTilesOn: true,\n    customBgOn: false,\n'
                             '    logoOn: true,\n  };\n')
        d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art'})
        self.assertEqual((d['ok'], d['replaced']), (True, True))
        sent = json.loads(zipfile.ZipFile(io.BytesIO(self.ps5.installs[1][1])).read('theme.json'))['settings']
        # tiles on stays on; the theme's own logoOn wins; nothing is added for a switch that is off
        self.assertEqual(sent, {'tileSize': 150, 'logoOn': False, 'customTilesOn': True})
        self.assertNotIn('customTilesOn', self.ok('GET', '/api/v1/themes/Art')['settings'])   # this PC's copy unchanged
        # Art is not the active theme there: its switches are not known, nothing is added
        self.ps5.active = 'Zed'
        self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art'})
        sent = json.loads(zipfile.ZipFile(io.BytesIO(self.ps5.installs[2][1])).read('theme.json'))['settings']
        self.assertEqual(sent, {'tileSize': 150, 'logoOn': False})
        # no theme.js (an older payload) or not a theme: nothing is added either
        self.ps5.theme_js = 'nonsense'
        self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art'})
        sent = json.loads(zipfile.ZipFile(io.BytesIO(self.ps5.installs[3][1])).read('theme.json'))['settings']
        self.assertEqual(sent, {'tileSize': 150, 'logoOn': False})

    def test_send_without_activating_switches_back(self):
        self.make_theme('Art', {'tileSize': 1})
        d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art', 'activate': False})
        self.assertEqual((d['ok'], d['activated'], d['theme']), (True, False, 'Art'))
        self.assertEqual((self.ps5.uses, self.ps5.active, self.ps5.themes), (['Zed'], 'Zed', ['Zed', 'Art']))
        self.assertNotIn('warning', d)

    def test_send_without_activating_asks_when_the_themes_are_off(self):
        self.make_theme('Art', {'tileSize': 1})
        start = '2026-12-18 18:52:55.648 +0.001 I  ==== session start (ShellUI pid 220) ===='
        load1 = '2026-12-18 18:53:07.196 +11.548 I  js: theme.js evaluated in home (733451 bytes)'
        off = '2026-12-18 18:53:18.261 +22.613 I  js: ZhiThemes off (PS5 default): Home gets only the Options menu item'
        load2 = '2026-12-18 18:53:18.481 +22.834 I  js: theme.js evaluated in home (733391 bytes)'
        load3 = '2026-12-18 18:59:00.000 +365.00 I  js: theme.js evaluated in home (733451 bytes)'
        send = {'theme': 'Art', 'activate': False}
        for log in ([start, load1, off, load2], [start, load1, off]):       # loaded, and still loading
            self.ps5.log = log
            d = self.ok('POST', '/api/v1/ps5/send', send)
            self.assertEqual((d['ok'], d['reason']), (False, 'themes-off'))
        self.assertEqual((self.ps5.installs, self.ps5.uses), ([], []))      # nothing was changed there
        d = self.ok('POST', '/api/v1/ps5/send', dict(send, turnOn=True))
        self.assertEqual((d['ok'], d['activated'], d['turnedOn'], self.ps5.active), (True, False, True, 'Zed'))
        # activating turns them on anyway: no question
        d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art'})
        self.assertEqual((d['ok'], d['activated']), (True, True))
        self.assertNotIn('turnedOn', d)
        # a theme was picked again since, never off, a cleared log, an older payload: sent as usual
        for log in ([start, load1, off, load2, load3], [start, load1], [], None):
            self.ps5.log = log
            d = self.ok('POST', '/api/v1/ps5/send', dict(send, turnOn=True))
            self.assertTrue(d['ok'])
            self.assertNotIn('turnedOn', d)
        self.err('POST', '/api/v1/ps5/send', dict(send, turnOn='yes'), 400, 'bad-field')

    def test_send_big_wallpaper_intact(self):
        self.make_theme('Big', {'wallpaperOn': True, 'wallpaper': 'clip.mp4'})
        movie = MP4 + os.urandom(3 << 20)
        self.upload('Big', 'wallpapers', 'clip.mp4', movie)
        d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Big'})
        self.assertTrue(d['ok'], d)
        z = zipfile.ZipFile(io.BytesIO(self.ps5.installs[0][1]))
        self.assertEqual(z.read('wallpapers/clip.mp4'), movie)

    def test_send_failures(self):
        self.make_theme('Art', {'tileSize': 1})
        self.ps5.install_status, self.ps5.install_text = 400, 'not a ZhiThemes theme'
        d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art'})
        self.assertEqual((d['ok'], d['reason'], d['status'], d['message']), (False, 'rejected', 400, 'not a ZhiThemes theme'))
        self.ps5.install_status = 200
        self.ps5.sysinfo = {'name': 'Other'}
        self.ps5.installs.clear()
        d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art'})
        self.assertEqual((d['ok'], d['reason']), (False, 'not-zhithemes'))
        self.assertEqual(self.ps5.installs, [])                                      # nothing was uploaded
        d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art', 'host': '127.0.0.1', 'port': closed_port()})
        self.assertEqual((d['ok'], d['reason']), (False, 'unreachable'))
        self.err('POST', '/api/v1/ps5/send', {'theme': 'Nope'}, 404, 'not-found')
        self.err('POST', '/api/v1/ps5/send', {'theme': 'Art', 'activate': 'yes'}, 400, 'bad-field')
        self.err('POST', '/api/v1/ps5/send', {}, 400, 'invalid-name')
        self.err('POST', '/api/v1/ps5/send', {'theme': '../x'}, 400, 'invalid-name')
        self.err('GET', '/api/v1/ps5/send', None, 405, 'method-not-allowed')

    def test_send_when_the_connection_breaks(self):
        self.make_theme('Art', {'tileSize': 1})
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        s.listen(5)
        port = s.getsockname()[1]

        def answer():
            n = 0
            while n < 3:
                try:
                    c, _ = s.accept()
                except OSError:
                    return
                n += 1
                req = c.recv(65536)
                if b'/sysinfo' in req:
                    body = json.dumps({'name': 'ZhiThemes', 'version': '1'}).encode()
                    c.sendall(b'HTTP/1.0 200 OK\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
                elif b'GET /themes' in req:
                    body = b'{"active":"Zed","themes":[]}'
                    c.sendall(b'HTTP/1.0 200 OK\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
                c.close()                                                      # the install: hang up
        threading.Thread(target=answer, daemon=True).start()
        d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Art', 'host': '127.0.0.1', 'port': port})
        s.close()
        self.assertEqual(d['ok'], False)
        self.assertIn(d['reason'], ('connection-lost', 'bad-response'))

    def test_themes_and_use(self):
        d = self.ok('GET', '/api/v1/ps5/themes')
        self.assertEqual((d['ok'], d['active'], [t['name'] for t in d['themes']]), (True, 'Zed', ['Zed']))
        self.ps5.themes += ['Art']
        d = self.ok('POST', '/api/v1/ps5/use', {'name': 'Art'})
        self.assertEqual(d, {'ok': True, 'name': 'Art'})
        self.assertEqual((self.ps5.uses, self.ps5.active), (['Art'], 'Art'))
        self.err('POST', '/api/v1/ps5/use', {'name': '../x'}, 400, 'invalid-name')
        self.err('POST', '/api/v1/ps5/use', {}, 400, 'invalid-name')
        self.err('GET', '/api/v1/ps5/use', None, 405, 'method-not-allowed')
        self.err('POST', '/api/v1/ps5/themes', None, 405, 'method-not-allowed')
        self.ps5.close()
        for call in (lambda: self.ok('GET', '/api/v1/ps5/themes'), lambda: self.ok('POST', '/api/v1/ps5/use', {'name': 'Art'})):
            d = call()
            self.assertEqual((d['ok'], d['reason']), (False, 'unreachable'))
        self.fakes.remove(self.ps5)

    def test_discover(self):
        other = self.fake_ps5(sysinfo={'name': 'NotOurs'})
        self.httpd.backend.scan_hosts = ['127.0.0.1']
        found = self.ok('POST', '/api/v1/ps5/discover', {'port': self.ps5.port})
        self.assertEqual(found, [{'host': '127.0.0.1', 'name': 'ZhiThemes', 'version': '0.1.1-alpha', 'build': 451,
                                  'fw': '9.60'}])
        self.assertEqual(self.ok('POST', '/api/v1/ps5/discover', {'port': other.port}), [])      # not a ZhiThemes answer
        self.assertEqual(self.ok('POST', '/api/v1/ps5/discover', {'port': closed_port()}), [])
        self.httpd.backend.scan_hosts = lambda: ['127.0.0.1', '8.8.8.8', 'nonsense host']       # only own-network hosts
        self.assertEqual([f['host'] for f in self.ok('POST', '/api/v1/ps5/discover', {'port': self.ps5.port})], ['127.0.0.1'])
        self.httpd.backend.scan_hosts = []
        self.assertEqual(self.ok('POST', '/api/v1/ps5/discover'), [])
        self.err('POST', '/api/v1/ps5/discover', {'port': 22}, 400, 'bad-port')
        # a search that is already running
        self.assertTrue(self.httpd.backend.scan_lock.acquire(False))
        try:
            self.err('POST', '/api/v1/ps5/discover', {}, 409, 'busy')
        finally:
            self.httpd.backend.scan_lock.release()
        # the range is cut at 254 hosts
        probed = []
        real = server.ps5_sysinfo

        def counting(link, *a, **kw):
            probed.append(link.ips[0])
            return {'ok': False}
        self.httpd.backend.scan_hosts = ['127.0.0.1'] * 400
        with mock.patch.object(backend_part, 'ps5_sysinfo', counting):
            self.ok('POST', '/api/v1/ps5/discover', {'port': self.ps5.port})
        self.assertEqual(len(probed), 254)
        self.assertIs(server.ps5_sysinfo, real)


class CommandLine(unittest.TestCase):
    def test_cli_serves_the_studio_and_the_api(self):
        tmp = tempfile.mkdtemp(prefix='ztapi-cli-')
        studio = os.path.join(tmp, 'studio')
        os.makedirs(os.path.join(studio, 'js'))
        with open(os.path.join(studio, 'index.html'), 'w') as f:
            f.write('<title>cli studio</title>')
        with open(os.path.join(studio, 'js', 'a.js'), 'w') as f:
            f.write('1')
        proc = subprocess.Popen([sys.executable, '-I', os.path.join(APP, 'server.py'), '--port', '0', '--data',
                                 os.path.join(tmp, 'd'), '--studio', studio, '--allow-loopback-ps5'],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            line = proc.stdout.readline()
            port = int(line.strip().rstrip('/').rsplit(':', 1)[1])
            proc.stdout.readline()
            self.assertIn(studio, proc.stdout.readline())
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
            for path, needle in (('/', b'cli studio'), ('/js/a.js', b'1'), ('/api/v1/info', b'"apiVersion":1'),
                                 ('/api/v1/themes', b'"Default"'), ('/classic', b'ZhiThemes'), ('/themes', b'"active"')):
                conn.request('GET', path)
                r = conn.getresponse()
                body = r.read()
                self.assertEqual(r.status, 200, path)
                self.assertIn(needle, body, path)
            conn.request('PUT', '/api/v1/ps5', body=json.dumps({'host': '127.0.0.1'}))
            r = conn.getresponse()
            self.assertEqual(r.status, 200)        # --allow-loopback-ps5 is on
            r.read()
            conn.close()
        finally:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
            proc.stdout.close()
            proc.stderr.close()
            shutil.rmtree(tmp, ignore_errors=True)

    def test_loopback_is_refused_by_default(self):
        tmp = tempfile.mkdtemp(prefix='ztapi-cli-')
        proc = subprocess.Popen([sys.executable, '-I', os.path.join(APP, 'server.py'), '--port', '0', '--data',
                                 os.path.join(tmp, 'd')], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            port = int(proc.stdout.readline().strip().rstrip('/').rsplit(':', 1)[1])
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
            conn.request('PUT', '/api/v1/ps5', body=json.dumps({'host': '127.0.0.1'}))
            r = conn.getresponse()
            self.assertEqual((r.status, json.loads(r.read())['code']), (400, 'bad-host'))
            conn.close()
        finally:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
            proc.stdout.close()
            proc.stderr.close()
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
