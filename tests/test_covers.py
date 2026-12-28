"""The covers API (/api/v1/ps5/games, icon, covers, covers/file, covers/settings) and the SteamGridDB calls (/api/v1/sgdb).

The console is always a stand-in on 127.0.0.1: a second instance of the server itself (it speaks the payload's
routes) or a Stub whose answers the test decides. SteamGridDB is never reached: server.fetch is replaced.
"""
import http.server
import io
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.parse
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'app'))
sys.path.insert(0, HERE)
import server  # noqa: E402
from studiolib import covers as covers_part, sgdb as sgdb_part  # noqa: E402
from test_api_v1 import ApiCase, JPG, closed_port  # noqa: E402
from test_server import PNG, POLL  # noqa: E402

BIN = {'Content-Type': 'application/octet-stream'}
TILE = 'PPSA01528_1x1_1.png'
KEY = 'KEY-abc_123XYZ'


class Stub:
    """A console whose answers the test decides: routes[(method, path)] = (status, body[, content type]) or
    a function (query, body) -> that tuple. hits records (method, path with query, body)."""

    def __init__(self, routes=None):
        self.routes = dict(routes or {})
        self.hits = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def any(self, method):
                u = urllib.parse.urlsplit(self.path)
                n = int(self.headers.get('Content-Length') or 0)
                body = b''
                while len(body) < n:
                    chunk = self.rfile.read(n - len(body))
                    if not chunk:
                        break
                    body += chunk
                outer.hits.append((method, self.path, body))
                r = outer.routes.get((method, u.path))
                if callable(r):
                    r = r(dict(urllib.parse.parse_qsl(u.query)), body)
                r = r or (404, b'not found', 'text/plain')
                data = r[1].encode() if isinstance(r[1], str) else r[1]
                self.send_response(r[0])
                self.send_header('Content-Type', r[2] if len(r) > 2 else 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self.any('GET')

            def do_POST(self):
                self.any('POST')

        class Quiet(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass
        self.httpd = Quiet(('127.0.0.1', 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={'poll_interval': POLL}, daemon=True)
        self.thread.start()

    def posts(self, path):
        return [h for h in self.hits if h[0] == 'POST' and h[1].split('?')[0] == path]

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(5)


STOCK = {'rowMaxGames': '12', 'tileVertical': 'false', 'focusShape': "''", 'customTilesOn': 'false',
         'customTileChoice': "''", 'customBgOn': 'false', 'customBgChoice': "''", 'logoOn': 'false', 'folders': "''"}


def theme_text(**over):
    values = dict(STOCK, **over)
    return ('// engine\nvar THEME = {\n' + ''.join('    %s: %s,      /* note */\n' % kv for kv in values.items())
            + '  };\nvar TOKENS = {\n  };\nrun();\n')


class FakeResp:
    def __init__(self, data):
        self.io = io.BytesIO(data)
        self.headers = {}

    def read(self, n=-1):
        return self.io.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.io.close()


class CoversCase(ApiCase):
    """The Studio's server (self.port) and a stand-in console that is a second server (self.ps5_port)."""

    def setUp(self):
        super().setUp()
        studio = self.httpd, self.port
        self.start(os.path.join(self.tmp, 'ps5data'))        # start() makes the newest server the current one
        self.ps5_port = self.port
        self.httpd, self.port = studio
        self.ok('PUT', '/api/v1/ps5', {'host': '127.0.0.1', 'port': self.ps5_port})

    # -- the stand-in console, asked directly
    def con(self, method, path, body=None):
        return self.call(method, path, body, BIN if body is not None else None, port=self.ps5_port)

    def con_text(self):
        return self.con('GET', '/theme.js')[2].decode()

    def con_values(self):
        return dict(server.theme_values(self.con_text()))

    def con_put(self, **raw):
        """Set raw THEME values on the stand-in the way the classic editor does."""
        text = server.patch_theme_values(self.con_text(), raw)
        self.assertIsNotNone(text)
        self.assertEqual(self.con('POST', '/theme.js', text.encode())[0], 200)

    def con_reloads(self):
        return int(self.con('GET', '/reloads')[2])

    def con_files(self, kind):
        return json.loads(self.con('GET', '/customtiles' if kind == 'tile' else '/custombgs')[2])

    def stub(self, routes=None):
        s = Stub(routes)
        self.fakes.append(s)
        self.ok('PUT', '/api/v1/ps5', {'host': '127.0.0.1', 'port': s.port})
        return s

    def raw(self, method, path, body=None, headers=None):
        return self.call(method, path, body, headers if headers is not None else (BIN if body is not None else {}))

    def put_pic(self, name, data=PNG, kind='tile'):
        st, _, body = self.con('POST', ('/customtile' if kind == 'tile' else '/custombg') + '?name=' + name, data)
        self.assertEqual(st, 200, body)


class Games(CoversCase):
    def test_list(self):
        d = self.ok('GET', '/api/v1/ps5/games')
        self.assertTrue(d['ok'])
        g = d['games']
        self.assertGreater(len(g), 40)
        self.assertEqual(set(g[0]), {'id', 'name', 'icon', 'space'})
        by = {x['id']: x for x in g}
        self.assertEqual(by['PPSA01528'], {'id': 'PPSA01528', 'name': 'Overcooked',
                                           'icon': '/user/app/PPSA01528/sce_sys/icon0.png', 'space': 'game'})
        self.assertEqual(by['PPSA77001']['space'], 'media')
        self.assertIn('NPXS40071', by)

    def test_untrusted_entries_are_cleaned(self):
        ok = {'id': 'PPSA00001', 'name': 'Fine', 'icon': '/user/app/PPSA00001/sce_sys/icon0.png', 'space': 'game'}
        items = [ok, ok, 'text', 5, None, {'name': 'no id'}, {'id': 'bad id!', 'name': 'x'}, {'id': 'x' * 40},
                 {'id': 'PPSA00002', 'name': 'a\x00b\x1fc' + 'z' * 300, 'icon': '/etc/passwd', 'space': 'weird'},
                 {'id': 'PPSA00003', 'icon': '/user/app/../x.png', 'space': 'media'},
                 {'id': 'PPSA00004', 'name': 7, 'icon': '/user/app/a/b.png?x=1'},
                 {'id': 'PPSA00005', 'name': 'Web', 'icon': '/user/appmeta/PPSA00005/icon0.png', 'space': 'media'}]
        s = self.stub({('GET', '/games'): (200, json.dumps(items))})
        d = self.ok('GET', '/api/v1/ps5/games')
        ids = [x['id'] for x in d['games']]
        self.assertEqual(ids, ['PPSA00001', 'PPSA00002', 'PPSA00003', 'PPSA00004', 'PPSA00005'])
        by = {x['id']: x for x in d['games']}
        self.assertEqual(by['PPSA00002']['name'], 'abc' + 'z' * 197)
        self.assertEqual((by['PPSA00002']['icon'], by['PPSA00002']['space']), ('', 'game'))
        self.assertEqual((by['PPSA00003']['name'], by['PPSA00003']['icon'], by['PPSA00003']['space']),
                         ('PPSA00003', '', 'media'))
        self.assertEqual((by['PPSA00004']['name'], by['PPSA00004']['icon']), ('PPSA00004', ''))
        self.assertEqual(by['PPSA00005']['icon'], '/user/appmeta/PPSA00005/icon0.png')
        self.assertEqual([h[:2] for h in s.hits], [('GET', '/games')])

    def test_bad_answers(self):
        s = self.stub({('GET', '/games'): (200, '{"not": "a list"}')})
        d = self.ok('GET', '/api/v1/ps5/games')
        self.assertEqual((d['ok'], d['reason']), (False, 'bad-response'))
        s.routes[('GET', '/games')] = (200, 'not json at all')
        self.assertEqual(self.ok('GET', '/api/v1/ps5/games')['reason'], 'bad-response')
        s.routes[('GET', '/games')] = (500, 'boom\x00\nline')
        d = self.ok('GET', '/api/v1/ps5/games')
        self.assertEqual((d['ok'], d['reason'], d['status'], d['message']), (False, 'rejected', 500, 'boom  line'))


class Icon(CoversCase):
    P = '/user/app/PPSA01528/sce_sys/icon0.png'

    def get(self, p):
        return self.raw('GET', '/api/v1/ps5/icon?p=' + urllib.parse.quote(p, safe='/'))

    def test_stand_in_icon_and_headers(self):
        st, hdr, body = self.get(self.P)
        self.assertEqual(st, 200)
        self.assertEqual(hdr['content-type'], 'image/svg+xml')
        self.assertEqual(hdr['x-content-type-options'], 'nosniff')
        self.assertEqual(hdr['content-security-policy'], "default-src 'none'; style-src 'unsafe-inline'")
        self.assertEqual(hdr['cache-control'], 'private, max-age=300')
        self.assertIn(b'<svg', body)

    def test_the_type_comes_from_the_bytes_not_from_the_console(self):
        s = self.stub({('GET', '/icon'): (200, PNG, 'text/html'), })
        st, hdr, body = self.get(self.P)
        self.assertEqual((st, hdr['content-type'], body), (200, 'image/png', PNG))
        s.routes[('GET', '/icon')] = (200, JPG, 'text/html')
        self.assertEqual(self.get(self.P)[1]['content-type'], 'image/jpeg')
        s.routes[('GET', '/icon')] = (200, '<html><script>alert(1)</script></html>', 'image/png')
        st, hdr, body = self.get(self.P)
        self.assertEqual(st, 502)
        self.assertEqual(json.loads(body)['code'], 'ps5-bad-response')
        s.routes[('GET', '/icon')] = (404, 'no')
        self.assertEqual(self.get(self.P)[0], 404)
        s.routes[('GET', '/icon')] = (500, 'no')
        self.assertEqual(json.loads(self.get(self.P)[2])['code'], 'ps5-rejected')

    def test_path_rules(self):
        s = self.stub({('GET', '/icon'): (200, PNG)})
        for p in ('', '/etc/passwd', '/user/app/PPSA01528/icon0.jpg', '/user/app/../../etc/x.png', '/user/apple/x.png',
                  '/user/app/a%2e%2e/b.png', '/user/app/a\\b.png', '/user/app/a?x=1.png', '/user/app/a#b.png',
                  '/user/app/' + 'a' * 300 + '.png', 'user/app/x.png', '//user/app/x.png'):
            st, _, body = self.get(p)
            self.assertEqual(st, 400, p)
            self.assertEqual(json.loads(body)['code'], 'bad-path', p)
        self.assertEqual(s.hits, [])
        for p in ('/user/appmeta/PPSA01528/icon0.png', '/system_ex/rnps/apps/NPXS1/icon0.png',
                  '/user/app/PPSA 01/sce_sys/icon0.png'):
            self.assertEqual(self.get(p)[0], 200, p)
        self.assertEqual(s.hits[-1][1], '/icon?p=/user/app/PPSA%2001/sce_sys/icon0.png')

    def test_no_p_parameter(self):
        self.assertEqual(self.raw('GET', '/api/v1/ps5/icon')[0], 400)

    def test_system_icon(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><path fill="#fff" d="M0 0h9v9z"/></svg>'
        s = self.stub({('GET', '/sysicon'): (200, svg, 'text/html')})
        st, hdr, body = self.raw('GET', '/api/v1/ps5/sysicon?name=trophy_grade2_gold')
        self.assertEqual((st, hdr['content-type'], body), (200, 'image/svg+xml', svg))
        self.assertEqual(hdr['content-security-policy'], "default-src 'none'; style-src 'unsafe-inline'")
        self.assertEqual(s.hits[-1][1], '/sysicon?name=trophy_grade2_gold')
        s.routes[('GET', '/sysicon')] = (404, 'no')
        self.assertEqual(self.raw('GET', '/api/v1/ps5/sysicon?name=nothing')[0], 404)
        s.routes[('GET', '/sysicon')] = (200, '<html>', 'image/png')
        self.assertEqual(self.raw('GET', '/api/v1/ps5/sysicon?name=search')[0], 502)
        hits = len(s.hits)
        for name in ('', 'Search', '../x', 'a%26b', 'a%20b', 'a.png', 'a%0a', 'a' * 81):
            st, _, body = self.raw('GET', '/api/v1/ps5/sysicon?name=' + name)
            self.assertEqual((st, json.loads(body)['code']), (400, 'bad-name'), name)
        self.assertEqual(self.raw('GET', '/api/v1/ps5/sysicon')[0], 400)
        self.assertEqual(len(s.hits), hits)


class Covers(CoversCase):
    def test_listing_and_default_settings(self):
        for n in (TILE, 'PPSA01528_2x3_2.png', 'PPSA01528_logo_1.png', 'PPSA01528_92x43_1.jpg', 'PPSA01528_1x1_3.mp4',
                  'readme.png', 'PPSA01528_16x9_1.png'):
            self.put_pic(n)
        self.put_pic('PPSA01528_16x9_1.png', kind='bg')
        self.put_pic('PPSA01528_16x9_2.jpg', JPG, kind='bg')
        self.put_pic('PPSA01528_1x1_5.png', kind='bg')
        d = self.ok('GET', '/api/v1/ps5/covers')
        self.assertTrue(d['ok'])
        self.assertEqual(d['tiles'], ['PPSA01528_1x1_1.png', 'PPSA01528_2x3_2.png', 'PPSA01528_92x43_1.jpg',
                                      'PPSA01528_logo_1.png'])
        self.assertEqual(d['bgs'], ['PPSA01528_16x9_1.png', 'PPSA01528_16x9_2.jpg'])
        self.assertEqual(d['settings'], {'customTilesOn': False, 'customBgOn': False, 'logoOn': False,
                                         'tileVertical': False, 'focusShape': '', 'customTileChoice': '',
                                         'customBgChoice': ''})
        self.assertEqual(list(d['settings']), ['customTilesOn', 'customBgOn', 'logoOn', 'tileVertical', 'focusShape',
                                               'customTileChoice', 'customBgChoice'])

    def test_settings_are_parsed_from_the_console(self):
        text = theme_text(tileVertical='true', focusShape="'steam'", customTilesOn='true', logoOn='true',
                          customTileChoice="'PPSA01528/2x3:2; PPSA01474:1'", customBgChoice="'PPSA01528:3'")
        s = self.stub({('GET', '/customtiles'): (200, '[]'), ('GET', '/custombgs'): (200, '[]'),
                       ('GET', '/theme.js'): (200, text, 'text/javascript')})
        d = self.ok('GET', '/api/v1/ps5/covers')
        self.assertEqual(d['settings'], {'customTilesOn': True, 'customBgOn': False, 'logoOn': True,
                                         'tileVertical': True, 'focusShape': 'steam',
                                         'customTileChoice': 'PPSA01528/2x3:2; PPSA01474:1',
                                         'customBgChoice': 'PPSA01528:3'})
        text = theme_text(focusShape="'whatever'")
        s.routes[('GET', '/theme.js')] = (200, text)
        self.assertEqual(self.ok('GET', '/api/v1/ps5/covers')['settings']['focusShape'], '')

    def test_junk_names_and_old_modules(self):
        names = ['PPSA01528_1x1_1.png', 'PPSA01528_16x9_1.png', '../x.png', 'ppsa01528_2x3_4.JPG', 7, None,
                 'PPSA01528_1x1_1.png', 'a"b.png', 'PPSA01528_logo_x.png']
        s = self.stub({('GET', '/customtiles'): (200, json.dumps(names)), ('GET', '/theme.js'): (200, theme_text())})
        d = self.ok('GET', '/api/v1/ps5/covers')
        self.assertEqual(d['tiles'], ['PPSA01528_1x1_1.png', 'ppsa01528_2x3_4.JPG'])
        self.assertEqual(d['bgs'], [])                     # no /custombgs route: an old module, not an error
        s.routes[('GET', '/custombgs')] = (500, 'x')
        self.assertEqual(self.ok('GET', '/api/v1/ps5/covers')['reason'], 'rejected')

    def test_bad_console_answers(self):
        s = self.stub({('GET', '/customtiles'): (200, '{}'), ('GET', '/custombgs'): (200, '[]'),
                       ('GET', '/theme.js'): (200, theme_text())})
        self.assertEqual(self.ok('GET', '/api/v1/ps5/covers')['reason'], 'bad-response')
        s.routes[('GET', '/customtiles')] = (200, '[]')
        s.routes[('GET', '/theme.js')] = (200, 'no block in here')
        self.assertEqual(self.ok('GET', '/api/v1/ps5/covers')['reason'], 'bad-response')
        s.routes[('GET', '/theme.js')] = (503, 'busy')
        d = self.ok('GET', '/api/v1/ps5/covers')
        self.assertEqual((d['reason'], d['status']), ('rejected', 503))
        s.routes[('GET', '/customtiles')] = (404, 'x')
        self.assertEqual(self.ok('GET', '/api/v1/ps5/covers')['reason'], 'rejected')


class Files(CoversCase):
    def up(self, kind, name, data=PNG, status=200):
        st, hdr, body = self.raw('POST', '/api/v1/ps5/covers/file?kind=%s&name=%s' % (kind, name), data)
        self.assertEqual(st, status, body)
        return json.loads(body)

    def test_round_trip(self):
        d = self.up('tile', TILE, PNG + b'tile')
        self.assertEqual(d, {'ok': True, 'name': TILE, 'bytes': len(PNG) + 4})
        self.up('tile', 'PPSA01528_logo_1.jpg', JPG)
        self.up('bg', 'PPSA01528_16x9_1.png', PNG + b'bg')
        self.assertEqual(self.con_files('tile'), [TILE, 'PPSA01528_logo_1.jpg'])
        self.assertEqual(self.con_files('bg'), ['PPSA01528_16x9_1.png'])
        st, hdr, body = self.raw('GET', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE)
        self.assertEqual((st, body), (200, PNG + b'tile'))
        self.assertEqual(hdr['content-type'], 'image/png')
        self.assertEqual(hdr['cache-control'], 'private, max-age=3600')
        self.assertEqual(hdr['x-content-type-options'], 'nosniff')
        st, hdr, body = self.raw('GET', '/api/v1/ps5/covers/file?kind=tile&name=PPSA01528_logo_1.jpg')
        self.assertEqual((st, hdr['content-type'], body), (200, 'image/jpeg', JPG))
        self.assertEqual(self.raw('GET', '/api/v1/ps5/covers/file?kind=bg&name=PPSA01528_16x9_1.png')[2], PNG + b'bg')
        d = self.ok('DELETE', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE)
        self.assertEqual(d, {'ok': True})
        self.assertEqual(self.con_files('tile'), ['PPSA01528_logo_1.jpg'])
        self.err('GET', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE, status=404, code='not-found')
        self.err('DELETE', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE, status=404, code='not-found')

    def test_a_picture_that_is_not_one_is_not_served(self):
        s = self.stub({('GET', '/customtile'): (200, '<script>alert(1)</script>', 'image/png')})
        st, _, body = self.raw('GET', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE)
        self.assertEqual((st, json.loads(body)['code']), (502, 'ps5-bad-response'))
        self.assertEqual(s.hits[-1][1], '/customtile?name=' + TILE)
        s.routes[('GET', '/customtile')] = (500, 'x')
        self.assertEqual(json.loads(self.raw('GET', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE)[2])['code'],
                         'ps5-rejected')

    def test_upload_goes_to_the_right_place(self):
        s = self.stub({('POST', '/customtile'): (200, 'saved'), ('POST', '/custombg'): (200, 'saved')})
        self.up('tile', TILE)
        self.up('bg', 'PPSA01528_16x9_2.png')
        self.assertEqual([(h[0], h[1]) for h in s.hits],
                         [('POST', '/customtile?name=' + TILE), ('POST', '/custombg?name=PPSA01528_16x9_2.png')])
        self.assertEqual(s.hits[0][2], PNG)

    def test_upload_name_rules(self):
        for kind, name in (('tile', 'ppsa01528_1x1_1.png'), ('tile', 'PPSA01528_1x1_0.png'),
                           ('tile', 'PPSA01528_1x1_01.png'), ('tile', 'PPSA01528_1x1_1.PNG'),
                           ('tile', 'PPSA01528_1x1_1.gif'), ('tile', 'PPSA01528_1x1_1.mp4'),
                           ('tile', 'PPSA01528_1x1_1.png.exe'), ('tile', 'PPSA01528_16x9_1.png'),
                           ('bg', 'PPSA01528_1x1_1.png'), ('bg', 'PPSA01528_logo_1.png'),
                           ('tile', 'PPSA0152_1x1_1.png'), ('tile', 'PPSA01528_3x3_1.png'),
                           ('tile', 'PPSA01528_1x1_1234567.png'), ('tile', '../PPSA01528_1x1_1.png'),
                           ('tile', 'a/PPSA01528_1x1_1.png'), ('tile', ''), ('bg', '.png'),
                           ('tile', TILE + '%00'), ('tile', 'PPSA01528_1x1_1.png\n')):
            st, _, body = self.raw('POST', '/api/v1/ps5/covers/file?kind=%s&name=%s'
                                   % (kind, urllib.parse.quote(name, safe='')), PNG)
            self.assertEqual((st, json.loads(body)['code']), (400, 'bad-name'), (kind, name))
        for kind in ('', 'tiles', 'logo', 'TILE'):
            st, _, body = self.raw('POST', '/api/v1/ps5/covers/file?kind=%s&name=%s' % (kind, TILE), PNG)
            self.assertEqual((st, json.loads(body)['code']), (400, 'bad-kind'), kind)
        self.assertEqual(self.con_files('tile'), [])
        self.assertEqual(self.con_files('bg'), [])
        # the connection still works after the refusals (the bodies were read away)
        self.up('tile', TILE)
        self.assertEqual(self.con_files('tile'), [TILE])

    def test_every_kind_and_format_pair(self):
        s = self.stub({('POST', '/customtile'): (200, 'ok'), ('POST', '/custombg'): (200, 'ok')})
        for fmt in ('1x1', '2x3', '92x43', 'logo'):
            self.up('tile', 'PPSA01528_%s_7.png' % fmt)
        self.up('bg', 'PPSA01528_16x9_7.jpeg', JPG)
        self.assertEqual(len(s.hits), 5)

    def test_the_bytes_must_be_the_picture_the_name_says(self):
        s = self.stub({('POST', '/customtile'): (200, 'ok')})
        for name, data in (('PPSA01528_1x1_1.png', JPG), ('PPSA01528_1x1_1.jpg', PNG), ('PPSA01528_1x1_1.jpeg', PNG),
                           ('PPSA01528_1x1_1.png', b'<svg xmlns="http://www.w3.org/2000/svg"/>'),
                           ('PPSA01528_1x1_1.png', b'GIF89a' + b'\x00' * 20), ('PPSA01528_1x1_1.png', b'x' * 30),
                           ('PPSA01528_1x1_1.png', b'MZ' + b'\x00' * 30)):
            st, _, body = self.raw('POST', '/api/v1/ps5/covers/file?kind=tile&name=' + name, data)
            self.assertEqual((st, json.loads(body)['code']), (400, 'bad-picture'), name)
        self.assertEqual(s.hits, [])
        self.up('tile', 'PPSA01528_1x1_1.jpeg', JPG)

    def test_size_cap(self):
        s = self.stub({('POST', '/customtile'): (200, 'ok')})
        self.assertEqual(server.MAX_COVER, 12 << 20)
        with mock.patch.object(covers_part, 'MAX_COVER', 1000):
            self.up('tile', TILE, PNG + b'\x00' * (1000 - len(PNG)))
            st, _, body = self.raw('POST', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE, PNG + b'\x00' * 1000)
            self.assertEqual((st, json.loads(body)['code']), (413, 'too-large'))
        self.assertEqual(len(s.hits), 1)
        st, _, body = self.raw('POST', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE, b'')
        self.assertEqual((st, json.loads(body)['code']), (400, 'empty'))
        st, _, body = self.raw('POST', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE)
        self.assertEqual((st, json.loads(body)['code']), (400, 'empty'))
        self.assertEqual(len(s.hits), 1)

    def test_console_refuses(self):
        s = self.stub({('POST', '/customtile'): (500, 'disk full'), ('POST', '/customtile/delete'): (500, 'locked')})
        d = self.up('tile', TILE)
        self.assertEqual((d['ok'], d['reason'], d['status'], d['message']), (False, 'rejected', 500, 'disk full'))
        d = self.ok('DELETE', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE)
        self.assertEqual((d['ok'], d['reason'], d['message']), (False, 'rejected', 'locked'))
        self.assertEqual(s.hits[-1][1], '/customtile/delete?name=' + TILE)

    def test_get_and_delete_name_rules(self):
        for m in ('GET', 'DELETE'):
            for q in ('kind=tile&name=../x.png', 'kind=tile&name=PPSA01528_16x9_1.png', 'kind=bg&name=' + TILE,
                      'kind=tile', 'name=' + TILE, 'kind=x&name=' + TILE, 'kind=tile&name=PPSA01528_1x1_1.gif'):
                st, _, body = self.raw(m, '/api/v1/ps5/covers/file?' + q)
                self.assertEqual(st, 400, (m, q))
                self.assertIn(json.loads(body)['code'], ('bad-name', 'bad-kind'))
        # old files that are already on the console (other case, leading zeros) can still be shown and removed
        s = self.stub({('GET', '/customtile'): (200, PNG), ('POST', '/customtile/delete'): (200, 'deleted')})
        self.assertEqual(self.raw('GET', '/api/v1/ps5/covers/file?kind=tile&name=ppsa01528_1x1_010.JPG')[0], 200)
        self.assertEqual(self.ok('DELETE', '/api/v1/ps5/covers/file?kind=tile&name=ppsa01528_1x1_010.JPG'), {'ok': True})
        self.assertEqual(len(s.hits), 2)


class Settings(CoversCase):
    def put(self, obj, **kw):
        return self.ok('PUT', '/api/v1/ps5/covers/settings', obj, **kw)

    def test_round_trip_keeps_every_other_value(self):
        before = self.con_text()
        values = dict(server.theme_values(before))
        reloads = self.con_reloads()
        d = self.put({'customTilesOn': True, 'customTileChoice': 'ppsa01528/2x3:2; PPSA01528/1x1:1'})
        self.assertEqual((d['ok'], d['reloaded'], d['written']), (True, True, True))
        self.assertTrue(d['settings']['customTilesOn'])
        self.assertEqual(d['settings']['customTileChoice'], 'PPSA01528/2x3:2; PPSA01528/1x1:1')
        self.assertEqual(self.con_reloads(), reloads + 1)
        after = self.con_text()
        new = dict(server.theme_values(after))
        changed = {k for k in set(values) | set(new) if values.get(k) != new.get(k)}
        self.assertEqual(changed, {'customTilesOn', 'customTileChoice'})
        self.assertEqual(new['customTilesOn'], 'true')
        self.assertEqual(new['customTileChoice'], "'PPSA01528/2x3:2; PPSA01528/1x1:1'")
        self.assertEqual(after, server.patch_theme_values(before, {
            'customTilesOn': 'true', 'customTileChoice': "'PPSA01528/2x3:2; PPSA01528/1x1:1'"}))
        self.assertEqual(self.ok('GET', '/api/v1/ps5/covers')['settings'], d['settings'])

    def test_personal_keys_stay(self):
        self.con_put(folders="'Mine: PPSA01528, PPSA01474'", customBgChoice="'PPSA01528:1'", foldersIcon="'f.png'")
        d = self.put({'customTileChoice': 'PPSA01474:2', 'logoOn': True})
        self.assertEqual(d['settings']['customBgChoice'], 'PPSA01528:1')
        v = self.con_values()
        self.assertEqual((v['folders'], v['foldersIcon'], v['customBgChoice']),
                         ("'Mine: PPSA01528, PPSA01474'", "'f.png'", "'PPSA01528:1'"))
        self.put({'customBgChoice': ''})
        self.assertEqual(self.con_values()['customBgChoice'], "''")
        self.assertEqual(self.con_values()['customTileChoice'], "'PPSA01474:2'")

    def test_flags_both_ways_and_reload_switch(self):
        reloads = self.con_reloads()
        d = self.put({'customBgOn': True, 'logoOn': True, 'reload': False})
        self.assertEqual((d['reloaded'], d['written']), (False, True))
        self.assertEqual(self.con_reloads(), reloads)
        self.assertEqual((d['settings']['customBgOn'], d['settings']['logoOn'], d['settings']['customTilesOn']),
                         (True, True, False))
        d = self.put({'customBgOn': False, 'logoOn': False})
        self.assertEqual((d['settings']['customBgOn'], d['settings']['logoOn']), (False, False))
        self.assertEqual(self.con_reloads(), reloads + 1)

    def test_nothing_to_write(self):
        reloads = self.con_reloads()
        d = self.put({})                       # only the reload
        self.assertEqual((d['ok'], d['written'], d['reloaded']), (True, False, True))
        self.assertEqual(self.con_reloads(), reloads + 1)
        self.put({'customTilesOn': True, 'reload': False})
        d = self.put({'customTilesOn': True, 'reload': False})       # same value again: the console is not written
        self.assertEqual((d['written'], d['reloaded']), (False, False))
        self.assertEqual(self.con_reloads(), reloads + 1)

    def test_the_whole_text_goes_back_and_nothing_else_changes(self):
        orig = theme_text(rowMaxGames='9', folders="'A: PPSA00001'")
        seen = {}

        def post(q, body):
            seen['body'] = body
            return 200, 'saved'
        s = self.stub({('GET', '/theme.js'): (200, orig), ('POST', '/theme.js'): post, ('POST', '/reload'): (200, 'ok')})
        d = self.put({'customTileChoice': 'PPSA00001/92x43:4', 'customTilesOn': True})
        self.assertTrue(d['ok'])
        want = orig.replace("customTileChoice: ''", "customTileChoice: 'PPSA00001/92x43:4'") \
                   .replace('customTilesOn: false', 'customTilesOn: true')
        self.assertEqual(seen['body'].decode(), want)
        self.assertEqual([(h[0], h[1]) for h in s.hits],
                         [('GET', '/theme.js'), ('POST', '/theme.js'), ('POST', '/reload'), ('GET', '/theme.js')])
        self.assertEqual(len(s.posts('/theme.js')), 1)

    def test_non_utf8_bytes_and_crlf_survive(self):
        orig = theme_text().replace('\n', '\r\n').replace('// engine', '// caf\xe9')
        raw = orig.encode('latin-1')
        seen = {}

        def post(q, body):
            seen['body'] = body
            return 200, 'saved'
        self.stub({('GET', '/theme.js'): (200, raw), ('POST', '/theme.js'): post, ('POST', '/reload'): (200, 'ok')})
        self.put({'logoOn': True})
        self.assertEqual(seen['body'], raw.replace(b'logoOn: false', b'logoOn: true'))

    def test_read_after_write(self):
        orig = theme_text()
        shown = []

        def get(q, body):
            shown.append(1)
            return 200, orig if len(shown) == 1 else theme_text(customTilesOn='true', customTileChoice="'PPSA00001:7'")
        self.stub({('GET', '/theme.js'): get, ('POST', '/theme.js'): (200, 'saved'), ('POST', '/reload'): (200, 'ok')})
        d = self.put({'customTilesOn': True, 'customTileChoice': 'PPSA00001:5'})
        self.assertEqual(d['settings']['customTileChoice'], 'PPSA00001:7')
        self.assertEqual(len(shown), 2)

    def test_unsupported_writes_nothing(self):
        old = theme_text().replace('    logoOn: false,      /* note */\n', '')
        s = self.stub({('GET', '/theme.js'): (200, old), ('POST', '/theme.js'): (200, 'saved'),
                       ('POST', '/reload'): (200, 'ok')})
        self.assertTrue(self.put({'customTilesOn': True})['ok'])       # the keys it has can be written...
        s.hits.clear()
        d = self.put({'customTilesOn': True, 'logoOn': True})          # ...a request with a key it lacks writes nothing
        self.assertEqual((d['ok'], d['reason']), (False, 'unsupported'))
        self.assertTrue(d['message'])
        self.assertEqual(s.hits, [('GET', '/theme.js', b'')])

    def test_console_answers_that_stop_the_write(self):
        s = self.stub({('GET', '/theme.js'): (200, theme_text()), ('POST', '/theme.js'): (500, 'read only'),
                       ('POST', '/reload'): (200, 'ok')})
        d = self.put({'logoOn': True})
        self.assertEqual((d['ok'], d['reason'], d['status'], d['message']), (False, 'rejected', 500, 'read only'))
        self.assertEqual(s.posts('/reload'), [])
        s.routes[('GET', '/theme.js')] = (404, 'gone')
        self.assertEqual(self.put({'logoOn': True})['reason'], 'rejected')
        s.routes[('GET', '/theme.js')] = (200, 'no block')
        self.assertEqual(self.put({'logoOn': True})['reason'], 'bad-response')

    def test_a_failed_reload_is_reported_but_the_settings_are_saved(self):
        s = self.stub({('GET', '/theme.js'): (200, theme_text()), ('POST', '/theme.js'): (200, 'saved'),
                       ('POST', '/reload'): (500, 'no')})
        d = self.put({'logoOn': True})
        self.assertEqual((d['ok'], d['reloaded'], d['written']), (True, False, True))
        self.assertIn('500', d['warning'])
        self.assertEqual(len(s.posts('/theme.js')), 1)

    def test_validation(self):
        text = self.con_text()
        reloads = self.con_reloads()
        bad = [({'customTilesOn': 'yes'}, 'bad-field'), ({'customTilesOn': 1}, 'bad-field'),
               ({'logoOn': None}, 'bad-field'), ({'reload': 'no'}, 'bad-field'), ({'foo': True}, 'bad-field'),
               ({'tileVertical': True}, 'bad-field'), ({'focusShape': 'steam'}, 'bad-field'),
               ({'folders': 'x'}, 'bad-field'),
               ({'customTileChoice': 5}, 'bad-choice'), ({'customTileChoice': None}, 'bad-choice'),
               ({'customTileChoice': "PPSA01528:1'; alert(1); '"}, 'bad-choice'),
               ({'customTileChoice': 'PPSA01528\\:1'}, 'bad-choice'), ({'customTileChoice': 'PPSA01528/9x9:1'}, 'bad-choice'),
               ({'customTileChoice': 'PPSA01528/16x9:1'}, 'bad-choice'), ({'customTileChoice': 'PPSA0152:1'}, 'bad-choice'),
               ({'customTileChoice': 'PPSA01528:-1'}, 'bad-choice'), ({'customTileChoice': 'PPSA01528:1.5'}, 'bad-choice'),
               ({'customTileChoice': 'PPSA01528:1234567'}, 'bad-choice'), ({'customTileChoice': 'PPSA01528'}, 'bad-choice'),
               ({'customTileChoice': 'x'}, 'bad-choice'), ({'customTileChoice': 'PPSA01528:1,PPSA01474:2'}, 'bad-choice'),
               ({'customTileChoice': '; '.join('PPSA%05d:1' % i for i in range(400))}, 'bad-choice'),
               ({'customBgChoice': 'PPSA01528/2x3:1'}, 'bad-choice'), ({'customBgChoice': 'PPSA01528/16x9:1'}, 'bad-choice'),
               ({'customBgChoice': ["PPSA01528:1"]}, 'bad-choice'), ({'customBgChoice': "a'b"}, 'bad-choice')]
        for obj, code in bad:
            self.err('PUT', '/api/v1/ps5/covers/settings', obj, status=400, code=code)
        self.err('PUT', '/api/v1/ps5/covers/settings', None, status=400, code='bad-json')
        st, _, body = self.raw('PUT', '/api/v1/ps5/covers/settings', b'[1]', {'Content-Type': 'application/json'})
        self.assertEqual((st, json.loads(body)['code']), (400, 'bad-json'))
        st, _, body = self.raw('PUT', '/api/v1/ps5/covers/settings', b'{oops', {'Content-Type': 'application/json'})
        self.assertEqual((st, json.loads(body)['code']), (400, 'bad-json'))
        self.assertEqual(self.con_text(), text)
        self.assertEqual(self.con_reloads(), reloads)

    def test_a_choice_that_is_empty_or_has_spaces_is_normalised(self):
        d = self.put({'customTileChoice': ' ppsa01528/2x3:1 ;; ppsa01474:2 ; ppsa01528/2x3:4 ', 'customBgChoice': ' ; '})
        self.assertEqual(d['settings']['customTileChoice'], 'PPSA01528/2x3:4; PPSA01474:2')
        self.assertEqual(d['settings']['customBgChoice'], '')

    def test_cross_site_requests_are_refused(self):
        text = self.con_text()

        def refused(call):
            # the server says 403 and closes at once; Windows can report the closed connection instead of the answer
            try:
                return call()
            except ConnectionError:
                return 403, {'code': 'bad-origin'}, b''
        st, d, _ = refused(lambda: self.api('PUT', '/api/v1/ps5/covers/settings', {'logoOn': True},
                                            headers={'Origin': 'http://evil.example'}))
        self.assertEqual((st, d['code']), (403, 'bad-origin'))
        st, d, _ = refused(lambda: self.api('PUT', '/api/v1/ps5/covers/settings', {'logoOn': True},
                                            headers={'Sec-Fetch-Site': 'cross-site'}))
        self.assertEqual(st, 403)
        st, _, _ = refused(lambda: self.raw('POST', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE, PNG,
                                            {'Origin': 'http://evil.example'}))
        self.assertEqual(st, 403)
        self.assertEqual(self.con_text(), text)
        self.assertEqual(self.con_files('tile'), [])


class NoConsole(ApiCase):
    CALLS = (('GET', '/api/v1/ps5/games', None), ('GET', '/api/v1/ps5/icon?p=/user/app/a/b.png', None),
             ('GET', '/api/v1/ps5/sysicon?name=search', None),
             ('GET', '/api/v1/ps5/covers', None), ('GET', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE, None),
             ('DELETE', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE, None),
             ('POST', '/api/v1/ps5/covers/file?kind=tile&name=' + TILE, PNG),
             ('PUT', '/api/v1/ps5/covers/settings', b'{"logoOn":true}'))

    def test_no_address_saved(self):
        for method, path, body in self.CALLS:
            st, hdr, data = self.call(method, path, body, BIN if body else None)
            self.assertEqual(st, 400, path)
            d = json.loads(data)
            self.assertEqual((d['code'], set(d)), ('no-ps5', {'error', 'code'}), path)

    def test_unreachable(self):
        self.ok('PUT', '/api/v1/ps5', {'host': '127.0.0.1', 'port': closed_port()})
        for method, path, body in self.CALLS:
            st, hdr, data = self.call(method, path, body, {'Content-Type': 'application/json'} if body else None)
            d = json.loads(data)
            if path.startswith(('/api/v1/ps5/icon', '/api/v1/ps5/sysicon', '/api/v1/ps5/covers/file?')) and method == 'GET':
                self.assertEqual((st, d['code']), (502, 'ps5-unreachable'), path)
            else:
                self.assertEqual(st, 200, path)
                self.assertEqual((d['ok'], d['reason'], d['host']), (False, 'unreachable', '127.0.0.1'), path)
                self.assertTrue(d['message'])

class Methods(ApiCase):
    def test_wrong_method_is_405_with_allow(self):
        for method, path, allow in (
                ('POST', '/api/v1/ps5/games', 'GET'), ('PUT', '/api/v1/ps5/icon?p=/user/app/a/b.png', 'GET'),
                ('POST', '/api/v1/ps5/sysicon?name=search', 'GET'),
                ('DELETE', '/api/v1/ps5/covers', 'GET'), ('POST', '/api/v1/ps5/covers', 'GET'),
                ('GET', '/api/v1/ps5/covers/settings', 'PUT'), ('POST', '/api/v1/ps5/covers/settings', 'PUT'),
                ('PUT', '/api/v1/ps5/covers/file', 'GET, POST, DELETE'),
                ('POST', '/api/v1/sgdb', 'GET'), ('GET', '/api/v1/sgdb/key', 'PUT'), ('POST', '/api/v1/sgdb/key', 'PUT'),
                ('POST', '/api/v1/sgdb/search', 'GET'), ('DELETE', '/api/v1/sgdb/grids', 'GET'),
                ('PUT', '/api/v1/sgdb/img', 'GET')):
            st, d, hdr = self.api(method, path)
            self.assertEqual((st, d['code']), (405, 'method-not-allowed'), (method, path))
            self.assertEqual(hdr['allow'], allow, (method, path))

    def test_unknown_routes(self):
        for method, path in (('GET', '/api/v1/ps5/games/x'), ('GET', '/api/v1/ps5/icon/x'), ('GET', '/api/v1/ps5/sysicon/x'),
                             ('GET', '/api/v1/ps5/covers/nothing'),
                             ('GET', '/api/v1/ps5/covers/file/x'), ('PUT', '/api/v1/ps5/covers/settings/x'),
                             ('GET', '/api/v1/sgdb/nothing'), ('PUT', '/api/v1/sgdb/key/x'), ('GET', '/api/v1/sgdb/key/x/y')):
            st, d, _ = self.api(method, path)
            self.assertEqual((st, d['code']), (404, 'not-found'), path)


class Sgdb(ApiCase):
    def fake(self, data=b'{"success":true,"data":[]}', **kw):
        """Replace the network call: records (url, key) of every request."""
        calls = []

        def fetch(url, key='', timeout=30):
            calls.append((url, key))
            if isinstance(data, Exception):
                raise data
            return FakeResp(data)
        for part in (sgdb_part, server):        # the Studio's routes and the classic ones
            p = mock.patch.object(part, 'fetch', fetch)
            p.start()
            self.addCleanup(p.stop)
        return calls

    def set_key(self, key=KEY):
        return self.ok('PUT', '/api/v1/sgdb/key', {'key': key})

    def test_key_set_and_remove(self):
        self.assertEqual(self.ok('GET', '/api/v1/sgdb'), {'set': False})
        self.assertEqual(self.set_key(), {'set': True})
        self.assertEqual(self.ok('GET', '/api/v1/sgdb'), {'set': True})
        with open(os.path.join(self.data, 'steamgrid.key')) as f:
            self.assertEqual(f.read(), KEY)
        self.assertEqual(self.ok('PUT', '/api/v1/sgdb/key', {'key': '  ' + KEY + '\n'}), {'set': True})
        self.assertEqual(self.ok('PUT', '/api/v1/sgdb/key', {'key': ''}), {'set': False})
        self.assertFalse(os.path.exists(os.path.join(self.data, 'steamgrid.key')))
        self.assertEqual(self.ok('PUT', '/api/v1/sgdb/key', {'key': ''}), {'set': False})        # again: still fine
        self.assertEqual(self.ok('GET', '/api/v1/sgdb'), {'set': False})

    def test_bad_keys(self):
        for body in ({'key': 'bad key!'}, {'key': 'a' * 200}, {'key': 5}, {'key': None}, {'key': ['x']}, {}, {'k': 'x'},
                     {'key': 'ab\ncd'}, {'key': "a'b"}, {'key': 'ä'}):
            self.err('PUT', '/api/v1/sgdb/key', body, status=400, code='bad-key')
        self.err('PUT', '/api/v1/sgdb/key', None, status=400, code='bad-json')
        self.assertEqual(self.ok('GET', '/api/v1/sgdb'), {'set': False})

    def test_the_key_is_nowhere_else(self):
        self.set_key()
        self.make_theme('Art', {'tileSize': 150}, author='Me')
        seen = [json.dumps(self.ok('GET', '/api/v1/sgdb')), json.dumps(self.ok('GET', '/api/v1/info')),
                self.call('GET', '/log')[2].decode(), self.call('GET', '/api/v1/themes/Art')[2].decode(),
                self.call('GET', '/api/v1/themes/Art/pack')[2].decode('latin-1'),
                self.call('GET', '/theme.js')[2].decode(), self.call('GET', '/api/v1/prefs')[2].decode(),
                self.call('GET', '/api/v1/backup')[2].decode('latin-1')]
        for text in seen:
            self.assertNotIn(KEY, text)
        z = zipfile.ZipFile(io.BytesIO(self.call('GET', '/api/v1/backup')[2]))
        for n in z.namelist():
            self.assertNotIn(KEY.encode(), z.read(n), n)
            self.assertNotIn(b'steamgrid', n.encode())
        self.assertIn('SteamGridDB key saved', self.call('GET', '/log')[2].decode())

    def test_search(self):
        calls = self.fake(b'{"success":true,"data":[{"id":1,"name":"Overcooked"}]}')
        self.err('GET', '/api/v1/sgdb/search?q=x', status=400, code='no-key')
        self.assertEqual(calls, [])
        self.set_key()
        d = self.ok('GET', '/api/v1/sgdb/search?q=Over%20cooked%2F2')
        self.assertEqual(d, {'success': True, 'data': [{'id': 1, 'name': 'Overcooked'}]})
        self.assertEqual(calls, [(server.SGDB_API + 'search/autocomplete/Over%20cooked%2F2', KEY)])
        for q in ('', 'q=', 'q=' + 'x' * 121, 'x=1'):
            self.err('GET', '/api/v1/sgdb/search?' + q, status=400, code='bad-request')
        self.assertEqual(len(calls), 1)

    def test_grids(self):
        calls = self.fake(b'{"success":true,"data":[]}')
        self.set_key()
        want = {
            '2x3': 'grids/game/42?dimensions=600x900&nsfw=false&humor=any&limit=12&types=static&mimes=image/png,image/jpeg',
            '1x1': 'grids/game/42?dimensions=512x512,1024x1024&nsfw=false&humor=any&limit=12&types=static&mimes=image/png,image/jpeg',
            '92x43': 'grids/game/42?dimensions=460x215,920x430&nsfw=false&humor=any&limit=12&types=static&mimes=image/png,image/jpeg',
            '16x9': 'heroes/game/42?nsfw=false&humor=any&limit=12&types=static&mimes=image/png,image/jpeg',
            'logo': 'logos/game/42?nsfw=false&humor=any&limit=12&types=static&mimes=image/png',
        }
        for fmt, tail in want.items():
            self.ok('GET', '/api/v1/sgdb/grids?id=42&fmt=%s' % fmt)
            self.assertEqual(calls[-1], (server.SGDB_API + tail, KEY), fmt)
        self.ok('GET', '/api/v1/sgdb/grids?id=42&fmt=2x3&page=3')
        self.assertEqual(calls[-1][0], server.SGDB_API + want['2x3'] + '&page=3')
        self.ok('GET', '/api/v1/sgdb/grids?id=42&fmt=2x3&anim=1')            # animated ones are never asked for
        self.assertEqual(calls[-1][0], server.SGDB_API + want['2x3'])
        n = len(calls)
        for q in ('id=42', 'fmt=2x3', 'id=x&fmt=2x3', 'id=-1&fmt=2x3', 'id=42&fmt=9x9', 'id=42&fmt=2x3&page=x',
                  'id=%C2%B2&fmt=2x3', 'id=%D9%A4&fmt=2x3', 'id=42&fmt=2x3&page=1234567', 'id=42%0A&fmt=2x3',
                  'id=' + '1' * 12 + '&fmt=2x3', 'id=42&fmt=2x3&page=-1', 'id=4/2&fmt=2x3', 'id=42&fmt=../x'):
            self.err('GET', '/api/v1/sgdb/grids?' + q, status=400, code='bad-request')
        self.err('GET', '/api/v1/sgdb/grids', status=400, code='bad-request')
        self.assertEqual(len(calls), n)

    def test_grids_without_a_key(self):
        calls = self.fake()
        self.err('GET', '/api/v1/sgdb/grids?id=42&fmt=2x3', status=400, code='no-key')
        self.assertEqual(calls, [])

    def test_upstream_trouble_is_a_502_without_the_key(self):
        self.set_key()
        url = server.SGDB_API + 'x'
        def http(code):
            return urllib.error.HTTPError(url, code, 'no', {}, io.BytesIO(b''))
        cases = [(http(401), 'sgdb-key-rejected'), (http(403), 'sgdb-key-rejected'),
                 (http(500), 'upstream-error'), (http(404), 'upstream-error'),
                 (urllib.error.URLError('name not known'), 'upstream-unreachable'),
                 (TimeoutError('slow'), 'upstream-unreachable'), (b'<html>login</html>', 'upstream-error'),
                 (b'12', 'upstream-error'), (b'"text"', 'upstream-error'), (b'x' * ((4 << 20) + 10), 'upstream-error')]
        for what, code in cases:
            def fetch(url, key='', timeout=30, what=what):
                if isinstance(what, Exception):
                    raise what
                return FakeResp(what)
            with mock.patch.object(sgdb_part, 'fetch', fetch):
                st, hdr, body = self.call('GET', '/api/v1/sgdb/search?q=x')
            self.assertEqual(st, 502, what)
            d = json.loads(body)
            self.assertEqual(d['code'], code, what)
            self.assertNotIn(KEY.encode(), body)
        self.assertNotIn(KEY, self.call('GET', '/log')[2].decode())

    def test_img(self):
        calls = self.fake(PNG + b'pixels')
        u = 'https://cdn2.steamgriddb.com/grid/abc_def-1.png'
        st, hdr, body = self.call('GET', '/api/v1/sgdb/img?u=' + urllib.parse.quote(u, safe=''))
        self.assertEqual((st, body), (200, PNG + b'pixels'))
        self.assertEqual((hdr['content-type'], hdr['x-content-type-options']), ('image/png', 'nosniff'))
        self.assertEqual(hdr['cache-control'], 'private, max-age=3600')
        self.assertEqual(calls, [(u, '')])                                   # no key goes to the CDN
        self.set_key()
        for ext, mime in (('jpg', 'image/jpeg'), ('JPEG', 'image/jpeg'), ('webp', 'image/webp'), ('gif', 'image/gif')):
            st, hdr, _ = self.call('GET', '/api/v1/sgdb/img?u=' + urllib.parse.quote('https://cdn.steamgriddb.com/g/a.' + ext, safe=''))
            self.assertEqual((st, hdr['content-type']), (200, mime), ext)
        self.assertEqual([c[1] for c in calls], [''] * 5)

    def test_img_address_rules(self):
        calls = self.fake(PNG)
        for u in ('', 'http://cdn.steamgriddb.com/g/a.png', 'https://evil.example/g/a.png',
                  'https://cdn.steamgriddb.com.evil.example/a.png', 'https://cdn.steamgriddb.com@evil.example/a.png',
                  'https://www.steamgriddb.com/a.png', 'https://cdnx.steamgriddb.com/a.png',
                  'https://cdn.steamgriddb.com/a b.png', 'https://cdn.steamgriddb.com/a?x=1.png',
                  'https://cdn.steamgriddb.com/a.png?x=1', 'https://cdn.steamgriddb.com/a#.png',
                  'https://cdn.steamgriddb.com/a.png\n', 'https://cdn.steamgriddb.com/a.png\r\nHost: x',
                  'https://127.0.0.1/a.png', 'file:///etc/passwd', 'ftp://cdn.steamgriddb.com/a.png'):
            self.err('GET', '/api/v1/sgdb/img?u=' + urllib.parse.quote(u, safe=''), status=400, code='bad-address')
        for u in ('https://cdn.steamgriddb.com/a.mp4', 'https://cdn.steamgriddb.com/a.webm',
                  'https://cdn.steamgriddb.com/a.svg', 'https://cdn.steamgriddb.com/a', 'https://cdn.steamgriddb.com/a.png/'):
            self.err('GET', '/api/v1/sgdb/img?u=' + urllib.parse.quote(u, safe=''), status=400, code='bad-address')
        self.err('GET', '/api/v1/sgdb/img', status=400, code='bad-address')
        self.assertEqual(calls, [])

    def test_img_too_big_or_unreachable(self):
        u = urllib.parse.quote('https://cdn.steamgriddb.com/a.png', safe='')
        self.fake(b'x' * ((32 << 20) + 5))
        self.err('GET', '/api/v1/sgdb/img?u=' + u, status=502, code='upstream-error')
        self.fake(urllib.error.URLError('down'))
        self.err('GET', '/api/v1/sgdb/img?u=' + u, status=502, code='upstream-unreachable')

    def test_the_classic_routes_still_work_the_same(self):
        calls = self.fake(b'{"success":true}')
        self.assertEqual(self.call('POST', '/sgdb/key', KEY.encode())[0], 200)
        st, hdr, body = self.call('GET', '/sgdb/search?q=zelda')
        self.assertEqual((st, body), (200, b'{"success":true}'))
        self.assertEqual(calls[-1], (server.SGDB_API + 'search/autocomplete/zelda', KEY))
        self.assertEqual(self.ok('GET', '/api/v1/sgdb'), {'set': True})                 # one shared key
        st, _, body = self.call('GET', '/sgdb/grids?id=7&fmt=16x9&anim=1&page=2')
        self.assertEqual(st, 200)
        self.assertEqual(calls[-1][0], server.SGDB_API + 'heroes/game/7?nsfw=false&humor=any&limit=12'
                                       '&types=animated&mimes=image/webp,image/png&page=2')
        for q, text in (('/sgdb/grids?id=x&fmt=2x3', b'bad game or format'), ('/sgdb/search?q=', b'bad name'),
                        ('/sgdb/img?u=http://x/a.png', b'address not allowed'),
                        ('/sgdb/img?u=https://cdn.steamgriddb.com/a.gif2', b'png or jpg pictures only')):
            st, _, body = self.call('GET', q)
            self.assertEqual((st, body), (400, text), q)
        st, hdr, body = self.call('GET', '/sgdb/img?u=' + urllib.parse.quote('https://cdn.steamgriddb.com/a.mp4', safe=''))
        self.assertEqual((st, hdr['content-type']), (200, 'video/mp4'))                 # the classic editor may still ask


class PatchHelpers(unittest.TestCase):
    def test_patch_theme_values(self):
        text = theme_text()
        out = server.patch_theme_values(text, {'logoOn': 'true', 'customTileChoice': "'A:1'"})
        self.assertEqual(out, text.replace('logoOn: false', 'logoOn: true').replace("customTileChoice: ''", "customTileChoice: 'A:1'"))
        self.assertIsNone(server.patch_theme_values(text, {'nope': '1'}))
        self.assertIsNone(server.patch_theme_values(text, {'logoOn': 'true', 'nope': '1'}))
        self.assertIsNone(server.patch_theme_values('no block here', {'logoOn': 'true'}))
        self.assertEqual(server.patch_theme_values(text, {}), text)
        # a key outside the block is left alone
        outside = 'logoOn: false,\n' + text
        self.assertEqual(server.patch_theme_values(outside, {'logoOn': 'true'}).count('logoOn: true'), 1)
        self.assertTrue(server.patch_theme_values(outside, {'logoOn': 'true'}).startswith('logoOn: false,'))

    def test_the_real_engine_has_every_key(self):
        with open(os.path.join(os.path.dirname(HERE), 'app', 'theme.js'), encoding='utf-8') as f:
            text = f.read()
        raw = {'customTilesOn': 'true', 'customBgOn': 'true', 'logoOn': 'true',
               'customTileChoice': "'PPSA01528/2x3:2'", 'customBgChoice': "'PPSA01528:1'"}
        out = server.patch_theme_values(text, raw)
        self.assertIsNotNone(out)
        a, b = dict(server.theme_values(text)), dict(server.theme_values(out))
        self.assertEqual({k for k in a if a[k] != b[k]}, set(raw))
        self.assertEqual(len(out.splitlines()), len(text.splitlines()))
        s = server.cover_settings(out)
        self.assertEqual((s['customTilesOn'], s['customBgOn'], s['logoOn']), (True, True, True))
        self.assertEqual(s['customTileChoice'], 'PPSA01528/2x3:2')
        stock = server.cover_settings(text)
        self.assertEqual((stock['tileVertical'], stock['focusShape'], stock['customTileChoice']), (False, '', ''))

    def test_clean_choice(self):
        c = server.clean_choice
        self.assertEqual(c('customTileChoice', ''), '')
        self.assertEqual(c('customTileChoice', ' ; ;'), '')
        self.assertEqual(c('customTileChoice', 'ppsa01528:01;PPSA01528/LOGO:2'), None)
        self.assertEqual(c('customTileChoice', 'ppsa01528:01; PPSA01528/logo:2'), 'PPSA01528:1; PPSA01528/logo:2')
        self.assertEqual(c('customTileChoice', 'A1:1'), None)
        self.assertEqual(c('customBgChoice', 'ppsa01528:0'), 'PPSA01528:0')
        self.assertEqual(c('customBgChoice', 'PPSA01528/16x9:0'), None)
        self.assertIsNone(c('customTileChoice', 'x' * 4001))
        self.assertIsNone(c('customTileChoice', b'PPSA01528:1'))

    def test_names(self):
        ok = server.cover_name_ok
        self.assertTrue(ok('tile', 'PPSA01528_92x43_12.jpeg'))
        self.assertTrue(ok('tile', 'NPXS40071_logo_1.png', new=True))
        self.assertTrue(ok('bg', 'PPSA01528_16x9_1.JPG'))
        self.assertFalse(ok('bg', 'PPSA01528_16x9_1.JPG', new=True))
        self.assertFalse(ok('tile', 'PPSA01528_16x9_1.png'))
        self.assertFalse(ok('bg', 'PPSA01528_1x1_1.png'))
        self.assertFalse(ok('other', 'PPSA01528_1x1_1.png'))
        self.assertFalse(ok('tile', None))
        self.assertFalse(ok('tile', TILE + '\n'))


if __name__ == '__main__':
    unittest.main()
