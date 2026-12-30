# -*- coding: utf-8 -*-
"""Tests for app/server.py (PS5 Theme Studio backend).

Run from the PS5-Theme-Creator folder:
    python -I -m unittest discover -s tests -v
Based on ZhiThemes by Zhi (GPL-3.0); see NOTICE.
"""
import contextlib
import glob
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
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, 'app')
sys.path.insert(0, APP)
import server  # noqa: E402
from studiolib.theme_text import sys_icon_files  # noqa: E402

# how often a server thread looks whether it is to stop: shutdown() waits up to this long (0.5 s by default,
# which made every test with three servers 1.5 s slower)
POLL = 0.05

SAMPLES = sorted(glob.glob(os.path.join(ROOT, 'themes_examples', 'Themes', '*.ztheme')))
# the sample themes carry third-party media and are not in the repository (.gitignore, CREDITS.md):
# the tests that read them are skipped in a plain clone, for example on GitHub's test runs
needs_samples = unittest.skipUnless(SAMPLES, 'themes_examples/ (sample themes, not in the repository) is missing')
PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 40
FONT = b'\x00\x01\x00\x00' + b'\x00' * 40
MP4 = b'\x00\x00\x00\x18ftypmp42' + b'\x00' * 40


def theme_json(name='Pack', settings=None, **extra):
    d = {'format': 2, 'name': name, 'author': 'T', 'description': 'd', 'settings': settings or {'tileSize': 150}}
    d.update(extra)
    return json.dumps(d)


def make_pack(files, raw_names=()):
    """A stored ZIP: {name: bytes}; names in raw_names are written exactly as given."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_STORED) as z:
        for name, data in files.items():
            zi = zipfile.ZipInfo('x')
            zi.filename = name
            zi.compress_type = zipfile.ZIP_STORED
            z.writestr(zi, data)
    return buf.getvalue()


class ServerCase(unittest.TestCase):
    lang_dir = None

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='ztc-')
        self.data = os.path.join(self.tmp, 'data')
        self.start()

    def start(self, app_dir=server.APP_DIR):
        self.httpd = server.make_server(self.data, 0, app_dir=app_dir, lang_dir=self.lang_dir)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={'poll_interval': POLL}, daemon=True)
        self.thread.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(5)

    def tearDown(self):
        self.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def req(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            r = conn.getresponse()
            data = r.read()
            return r.status, {k.lower(): v for k, v in r.getheaders()}, data
        finally:
            conn.close()

    def get(self, path, **kw):
        return self.req('GET', path, **kw)

    def post(self, path, body=b'', **kw):
        if isinstance(body, str):
            body = body.encode('utf-8')
        return self.req('POST', path, body=body, **kw)

    def theme_json_on_disk(self, name):
        with open(os.path.join(self.data, 'Themes', name, 'theme.json'), 'rb') as f:
            return f.read().decode('utf-8')

    def install(self, data, name='x.ztheme', replace=None):
        q = '/install?name=' + name + ('&replace=' + replace if replace else '')
        return self.post(q, data)


class SampleThemes(ServerCase):
    @needs_samples
    def test_install_and_export_every_sample(self):
        self.assertEqual(len(SAMPLES), 9)
        for path in SAMPLES:
            with self.subTest(sample=os.path.basename(path)):
                with open(path, 'rb') as f:
                    raw_pack = f.read()
                orig = zipfile.ZipFile(io.BytesIO(raw_pack))
                orig_json = orig.read('theme.json').decode('utf-8')
                orig_doc = json.loads(orig_json)
                st, _, body = self.install(raw_pack, os.path.basename(path))
                self.assertEqual(st, 200, body)
                theme = json.loads(body)['theme']
                self.assertEqual(theme, orig_doc['name'])
                self.assertEqual(self.get('/themes/active')[2].decode(), theme)

                st, hdr, check = self.get('/themes/pack?name=%s&check=1' % theme)
                self.assertEqual(st, 200)
                n_assets = len(orig.namelist()) - 1
                self.assertEqual(json.loads(check)['files'], n_assets)
                self.assertEqual(json.loads(check)['missing'], 0)

                st, hdr, pack = self.get('/themes/pack?name=' + theme)
                self.assertEqual(st, 200)
                self.assertEqual(hdr['content-type'], 'application/zip')
                z = zipfile.ZipFile(io.BytesIO(pack))
                self.assertIsNone(z.testzip())
                self.assertEqual({i.compress_type for i in z.infolist()}, {zipfile.ZIP_STORED})
                exported = z.read('theme.json').decode('utf-8')
                doc = json.loads(exported)
                self.assertEqual(doc['format'], 2)
                for k in ('name', 'author', 'description'):
                    self.assertEqual(doc[k], orig_doc[k])
                personal = set(server.PACK_PERSONAL)
                expected = {k: v for k, v in orig_doc['settings'].items() if k not in personal}
                self.assertEqual(doc['settings'], expected)
                # byte for byte the same file the author's payload wrote
                self.assertEqual(exported, orig_json)
                # same files, same bytes
                self.assertEqual(sorted(z.namelist()), sorted(orig.namelist()))
                for n in orig.namelist():
                    self.assertEqual(z.read(n), orig.read(n), n)

    @needs_samples
    def test_name_collision_and_replace(self):
        with open(SAMPLES[0], 'rb') as f:
            pack = f.read()
        name = json.loads(zipfile.ZipFile(io.BytesIO(pack)).read('theme.json'))['name']
        self.assertEqual(json.loads(self.install(pack)[2])['theme'], name)
        self.assertEqual(json.loads(self.install(pack)[2])['theme'], name + '-2')
        self.assertEqual(json.loads(self.install(pack)[2])['theme'], name + '-3')
        self.assertEqual(json.loads(self.install(pack, replace=name)[2])['theme'], name)
        names = [t['name'] for t in json.loads(self.get('/themes')[2])['themes']]
        self.assertEqual(sorted(n for n in names if n.startswith(name)), [name, name + '-2', name + '-3'])


class PackRules(ServerCase):
    def setup_theme(self, settings):
        text = 'var THEME = {\n' + ''.join('    %s: %s,\n' % kv for kv in settings) + '  };\n'
        self.assertEqual(self.post('/themes/new?name=T1')[0], 200)
        self.assertEqual(self.post('/themes/use?name=T1')[0], 200)
        self.assertEqual(self.post('/theme.js', text)[0], 200)

    def export(self, name='T1'):
        st, _, pack = self.get('/themes/pack?name=' + name)
        self.assertEqual(st, 200)
        z = zipfile.ZipFile(io.BytesIO(pack))
        return z, json.loads(z.read('theme.json'))['settings']

    def test_personal_values_stay_out(self):
        self.setup_theme([('tileSize', '150'), ('folders', "'A|x.png|0|game|#fff|1: PPSA1'"), ('foldersIcon', "'x'"),
                          ('customTileChoice', "'ID:2'"), ('customBgChoice', "'ID:3'"), ('favorites', "'A,B'"),
                          ('steamGridKey', "'abc'")])
        _, settings = self.export()
        self.assertEqual(settings, {'tileSize': 150})

    def test_unused_wallpaper_is_left_out_and_blanked(self):
        self.setup_theme([('wallpaperOn', 'false'), ('wallpaper', "'w.mp4'"), ('bgOverlayOn', 'true'),
                          ('bgOverlay', "'o.png'"), ('powerBtnOn', 'false'), ('powerBtnIcon', "'p.png'")])
        for name, data in (('w.mp4', MP4), ('o.png', PNG), ('p.png', PNG)):
            kind = 'wallpapers' if name != 'p.png' else 'icons'
            path = '/background?kind=%s&name=%s' % (kind, name)
            self.assertEqual(self.post(path, data)[0], 200)
        z, settings = self.export()
        self.assertEqual(sorted(n for n in z.namelist() if n != 'theme.json'), ['wallpapers/o.png'])
        self.assertEqual(settings['wallpaper'], '')
        self.assertEqual(settings['bgOverlay'], 'o.png')
        self.assertEqual(settings['powerBtnIcon'], '')

    def test_font_siblings_follow(self):
        self.setup_theme([('systemFont', "'Foo-Regular.ttf'")])
        for n in ('Foo-Regular.ttf', 'Foo-Bold.ttf', 'Foo-Italic.ttf', 'Other.ttf'):
            self.assertEqual(self.post('/font?name=' + n, FONT)[0], 200)
        z, _ = self.export()
        self.assertEqual(sorted(n for n in z.namelist() if n != 'theme.json'),
                         ['fonts/Foo-Bold.ttf', 'fonts/Foo-Italic.ttf', 'fonts/Foo-Regular.ttf'])

    def test_every_font_of_the_studio_is_taken_and_packed(self):
        """The files the Studio copies into a theme: accepted as fonts, and the export brings them all."""
        folder = os.path.join(ROOT, 'studio', 'assets', 'fonts')
        with open(os.path.join(folder, 'fonts.json'), encoding='utf-8') as f:
            fonts = json.load(f)['fonts']
        self.setup_theme([])
        for font in fonts:
            for x in font['files']:
                with open(os.path.join(folder, x['file']), 'rb') as f:
                    self.assertEqual(self.post('/font?name=' + x['file'], f.read())[0], 200, x['file'])
        for font in fonts:
            files = [x['file'] for x in font['files']]
            with self.subTest(font=font['name']):
                self.assertEqual(self.post('/theme.js', "var THEME = {\n    systemFont: '%s',\n  };\n" % files[0])[0], 200)
                z, _ = self.export()
                self.assertEqual(sorted(n for n in z.namelist() if n != 'theme.json'), sorted('fonts/' + n for n in files))
                for n in files:
                    with open(os.path.join(folder, n), 'rb') as f:
                        self.assertEqual(z.read('fonts/' + n), f.read(), n)

    def test_missing_file_is_counted_not_packed(self):
        self.setup_theme([('wallpaperOn', 'true'), ('wallpaper', "'gone.png'")])
        st, _, body = self.get('/themes/pack?name=T1&check=1')
        self.assertEqual(json.loads(body), {'files': 0, 'size': json.loads(body)['size'], 'missing': 1})

    def test_unknown_theme(self):
        self.assertEqual(self.get('/themes/pack?name=Nope')[0], 400)
        self.assertEqual(self.get('/themes/pack?name=../x')[0], 400)


class Safety(ServerCase):
    def test_zip_slip_is_refused(self):
        evil = [
            {'theme.json': theme_json(), 'wallpapers/../../evil.png': PNG},
            {'theme.json': theme_json(), '../evil.png': PNG},
            {'theme.json': theme_json(), '/evil.png': PNG},
            {'theme.json': theme_json(), 'C:/evil.png': PNG},
            {'theme.json': theme_json(), 'wallpapers/..\\..\\evil.png': PNG},
            {'theme.json': theme_json(), 'icons/a/../../../evil.png': PNG},
        ]
        for files in evil:
            with self.subTest(names=list(files)):
                st, _, body = self.install(make_pack(files))
                self.assertEqual(st, 400, body)
                self.assertIn(b'unsafe', body)
        for root, _dirs, names in os.walk(self.tmp):
            for n in names:
                self.assertNotIn('evil', n, os.path.join(root, n))

    def test_odd_but_harmless_names_stay_inside_the_theme(self):
        pack = make_pack({'theme.json': theme_json('Odd', {'wallpaperOn': True, 'wallpaper': 'My wall.png'}),
                          'wallpapers/My wall.png': PNG, 'wallpapers/nul.png': PNG, 'wallpapers/a/b.png': PNG})
        st, _, body = self.install(pack)
        self.assertEqual(st, 200, body)
        folder = os.path.join(self.data, 'Themes', 'Odd', 'wallpapers')
        self.assertEqual(sorted(os.listdir(folder)), ['My_wall.png', 'f-nul.png'])
        self.assertIn("wallpaper: 'My_wall.png'", self.get('/themes/text?name=Odd')[2].decode())

    def test_file_with_wrong_content_is_left_out(self):
        pack = make_pack({'theme.json': theme_json('Fake'), 'wallpapers/a.png': b'not a png at all, just text',
                          'fonts/f.ttf': FONT, 'wallpapers/run.exe': b'MZ', 'icons/i.png': PNG})
        st, _, body = self.install(pack)
        self.assertEqual(st, 200, body)
        base = os.path.join(self.data, 'Themes', 'Fake')
        self.assertEqual(os.listdir(os.path.join(base, 'fonts')), ['f.ttf'])
        self.assertEqual(os.listdir(os.path.join(base, 'icons')), ['i.png'])
        self.assertEqual(os.listdir(os.path.join(base, 'wallpapers')), [])

    def test_too_many_entries(self):
        files = {'theme.json': theme_json('Many')}
        files.update({'wallpapers/f%d.png' % i: PNG for i in range(server.MAX_ENTRIES + 1)})
        st, _, body = self.install(make_pack(files))
        self.assertEqual(st, 400)
        self.assertIn(b'too many', body)

    def test_not_a_theme(self):
        self.assertEqual(self.install(b'hello world')[0], 400)
        self.assertEqual(self.install(make_pack({'readme.txt': b'x'}))[0], 400)
        self.assertEqual(self.install(make_pack({'theme.json': '{"format": 1, "settings": {}}'}))[0], 400)
        self.assertEqual(self.install(b'PK\x03\x04' + b'\x00' * 30)[0], 400)
        self.assertEqual(self.post('/install?name=x.ztheme', b'')[0], 400)

    def test_unsafe_values_in_pack_are_dropped(self):
        settings = ('{"tileSize": 150, "ok": "fine", "quote": "it\'s", "slash": "a\\\\b", "obj": {"a": 1}, "nul": null, '
                    '"arr": [1], "exp": 1e5, "path": "/etc/passwd", "up": "../x", "bad key!": 1, "9lead": 2, '
                    '"ctl": "a\\nb", "flag": true, "neg": -0.5, "home": "/data/ZhiThemes/x.png"}')
        raw = '{"format": 2, "name": "Unsafe", "settings": %s}' % settings
        st, _, body = self.install(make_pack({'theme.json': raw}))
        self.assertEqual(st, 200, body)
        got = json.loads(self.theme_json_on_disk('Unsafe'))['settings']
        self.assertEqual(got, {'tileSize': 150, 'ok': 'fine', 'flag': True, 'neg': -0.5, 'home': '/data/ZhiThemes/x.png'})

    def test_unsafe_values_in_saved_text_are_dropped(self):
        text = ("var THEME = {\n    tileSize: 150,\n    a: 'ok',\n    b: 'it\\'s',\n    c: alert(1),\n    d: '/etc/passwd',\n"
                "    e: '../up',\n    f: 1e9,\n    g: 'x\\\\',\n    themeName: 'Hidden',\n    h: true,\n"
                "    homeTrophiesOn: true,\n  };\n")
        self.assertEqual(self.post('/theme.js', text)[0], 200)
        got = json.loads(self.theme_json_on_disk('Default'))
        self.assertEqual(got['settings'], {'tileSize': 150, 'a': 'ok', 'h': True, 'fakeTrophiesOn': True})
        self.assertNotEqual(got['name'], 'Hidden')

    def test_pack_plan_clamp_is_only_for_a_real_console(self):
        # studio/data/fields.json: tileSize is a number field with min 40, max 400
        lo, hi = server.field_bounds()['tileSize']
        self.assertEqual((lo, hi), (40, 400))
        store = self.httpd.backend.store
        raw = theme_json('Huge', {'tileSize': 999999})
        st, _, body = self.install(make_pack({'theme.json': raw}))
        self.assertEqual(st, 200, body)
        # this PC's own copy keeps the theme's exact value: duplicate/rename/backup/restore
        # and the download pack must give back precisely what a theme was saved with
        self.assertEqual(json.loads(self.theme_json_on_disk('Huge'))['settings']['tileSize'], 999999)
        err, plan = store.pack_plan('Huge')
        self.assertEqual((err, json.loads(plan['json'])['settings']['tileSize']), ('', 999999))
        # only the plan sent to a real console (api_ps5_send) is clamped into the engine's range
        err, plan = store.pack_plan('Huge', clamp=True)
        self.assertEqual((err, json.loads(plan['json'])['settings']['tileSize']), ('', hi))

        in_range = theme_json('Fine', {'tileSize': 150})
        st, _, body = self.install(make_pack({'theme.json': in_range}))
        self.assertEqual(st, 200, body)
        err, plan = store.pack_plan('Fine', clamp=True)
        self.assertEqual((err, json.loads(plan['json'])['settings']['tileSize']), ('', 150))     # already in range

    def test_pack_plan_takes_the_pictures_of_own_system_icons(self):
        # the same list as tests/studio/sysicons.test.mjs: the Studio, the engine and the export read a value the same way
        with open(os.path.join(HERE, 'sysicons_cases.json'), encoding='utf-8') as f:
            cases = json.load(f)
        for value, icons in cases:
            self.assertEqual(sorted(set(sys_icon_files(value))), sorted(set(icons.values())), value)
        raw = theme_json('Icons', {'sysIcons': 'search=a.png;power=b.png;game=a.png;new=gone.png'})
        st, _, body = self.install(make_pack({'theme.json': raw, 'icons/a.png': PNG, 'icons/b.png': PNG, 'icons/unused.png': PNG}))
        self.assertEqual(st, 200, body)
        err, plan = self.httpd.backend.store.pack_plan('Icons')
        self.assertEqual(err, '')
        self.assertEqual(sorted(rel for rel, _, _ in plan['files']), ['icons/a.png', 'icons/b.png'])
        self.assertEqual(plan['missing'], 1)      # new=gone.png: said, not left out silently

    def test_clamp_number_leaves_unknown_or_typed_values_alone(self):
        self.assertEqual(server.clamp_number('notAField', '999999999'), '999999999')     # no bounds known
        self.assertEqual(server.clamp_number('tileSize', "'999'"), "'999'")              # not a plain number
        self.assertEqual(server.clamp_number('tileSize', '150'), '150')                  # already in range

    def test_save_without_theme_block_is_refused(self):
        st, _, body = self.post('/theme.js', 'alert(1)')
        self.assertEqual(st, 400)
        self.assertEqual(self.post('/theme.js', b'')[0], 400)

    def test_value_rules(self):
        ok = ['12', '-3', '0.5', '.5', '3.', 'true', 'false', "''", "'text'", "'/data/ZhiThemes/a.png'", "'a b'", "'x/y.png'"]
        bad = ['', '1e5', '--1', '1.2.3', "'a\\b'", "'it's'", "'/etc/x'", "'../x'", "'a/../b'", 'alert(1)', 'null', '[1]',
               "'a\nb'", '-', '.', "'/system/../x'"]
        for v in ok:
            self.assertTrue(server.safe_value(v), v)
        for v in bad:
            self.assertFalse(server.safe_value(v), repr(v))

    def test_host_and_origin_checks(self):
        self.assertEqual(self.get('/themes', headers={'Host': 'evil.example'})[0], 403)
        self.assertEqual(self.get('/themes', headers={'Host': 'evil.example:%d' % self.port})[0], 403)
        self.assertEqual(self.get('/themes', headers={'Host': 'localhost:%d' % self.port})[0], 200)
        self.assertEqual(self.post('/themes/new?name=Z1', headers={'Origin': 'http://evil.example'})[0], 403)
        self.assertEqual(self.post('/themes/new?name=Z1', headers={'Origin': 'null'})[0], 403)
        self.assertNotIn('Z1', [t['name'] for t in json.loads(self.get('/themes')[2])['themes']])
        ok = self.post('/themes/new?name=Z1', headers={'Origin': 'http://localhost:%d' % self.port})
        self.assertEqual(ok[0], 200)

    def test_uploads_are_checked(self):
        for bad in ('../x.png', 'a/b.png', '.hidden', 'a b.png', 'x' * 80 + '.png', 'nul.png'):
            self.assertEqual(self.post('/background?name=' + bad.replace(' ', '%20'), PNG)[0], 400, bad)
        self.assertEqual(self.post('/background?name=empty.png', b'')[0], 400)
        self.assertEqual(self.post('/background?name=a.png&theme=../evil', PNG)[0], 400)
        self.assertEqual(self.post('/background?name=a.png&theme=Nope', PNG)[0], 400)
        self.assertEqual(self.get('/asset?kind=wallpapers&name=../theme.json')[0], 400)
        self.assertEqual(self.get('/asset?kind=other&name=a.png')[0], 400)
        self.assertEqual(self.get('/customtile?name=a.exe')[0], 400)
        for root, _d, names in os.walk(self.tmp):
            self.assertFalse([n for n in names if n.endswith('.png')], names)

    def test_theme_names(self):
        for bad in ('', '.x', '-x', 'a/b', 'a b', 'x' * 41, 'a.ztheme', 'a.part', 'con', 'NUL.x', 'a.'):
            self.assertFalse(server.theme_name_ok(bad), bad)
        for ok in ('Default', 'My-theme_2', 'a.b', 'x' * 40):
            self.assertTrue(server.theme_name_ok(ok), ok)
        self.assertEqual(self.post('/themes/new?name=../x')[0], 400)
        self.assertEqual(self.post('/themes/new?name=a%2Fb')[0], 400)


class Persistence(ServerCase):
    def test_everything_survives_a_restart(self):
        tpl = os.path.join(APP, 'theme.js')
        self.assertTrue(os.path.isfile(tpl))
        self.assertEqual(self.post('/themes/new?name=Mine')[0], 200)
        self.assertEqual(self.post('/themes/use?name=Mine')[0], 200)
        text = 'var THEME = {\n    tileSize: 177,\n    wallpaperOn: true,\n    wallpaper: \'w.png\',\n  };\n'
        self.assertEqual(self.post('/theme.js', text)[0], 200)
        self.assertEqual(self.post('/background?name=w.png', PNG)[0], 200)
        self.assertEqual(self.post('/font?name=F.ttf', FONT)[0], 200)
        self.assertEqual(self.post('/themes/info?name=Mine', 'Me\nA test theme')[0], 200)
        self.assertEqual(self.post('/sgdb/key', 'KEY-123_abc')[0], 200)
        self.assertEqual(self.post('/injectdelay?s=33')[0], 200)
        self.assertEqual(self.post('/customtile?name=PPSA1_2x3_1.png', PNG)[0], 200)
        before = json.loads(self.get('/themes')[2])
        self.stop()
        self.start()
        after = json.loads(self.get('/themes')[2])
        self.assertEqual(after['active'], 'Mine')
        self.assertEqual(before, after)
        mine = [t for t in after['themes'] if t['name'] == 'Mine'][0]
        self.assertEqual((mine['author'], mine['description']), ('Me', 'A test theme'))
        self.assertEqual(sorted(mine['list']), [['fonts', 'F.ttf', len(FONT)], ['wallpapers', 'w.png', len(PNG)]])
        script = self.get('/theme.js')[2].decode()
        self.assertEqual(dict(server.theme_values(script))['tileSize'], '177')
        self.assertEqual(self.get('/asset?kind=wallpapers&name=w.png')[2], PNG)
        self.assertEqual(json.loads(self.get('/sgdb/key')[2]), {'set': True})
        self.assertNotIn(b'KEY-123', self.get('/sgdb/key')[2] + self.get('/log')[2])
        self.assertEqual(json.loads(self.get('/injectdelay')[2]), {'seconds': 33})
        self.assertEqual(json.loads(self.get('/customtiles')[2]), ['PPSA1_2x3_1.png'])
        self.assertEqual(self.get('/customtile?name=PPSA1_2x3_1.png')[2], PNG)
        self.assertIn(b'session start', self.get('/log')[2])
        self.assertIn(b'ZhiThemes by Zhi', self.get('/log')[2])

    def test_first_start_has_a_default_theme(self):
        doc = json.loads(self.get('/themes')[2])
        self.assertEqual(doc['active'], 'Default')
        self.assertEqual([t['name'] for t in doc['themes']], ['Default'])
        settings = json.loads(self.theme_json_on_disk('Default'))['settings']
        self.assertEqual(settings['tileSize'], 106)  # the PS5 stock value, not the template's 150

    def test_atomic_writes_leave_no_temp_files(self):
        self.post('/theme.js', 'var THEME = {\n    tileSize: 120,\n  };\n')
        for root, _d, names in os.walk(self.data):
            self.assertFalse([n for n in names if n.endswith(('.tmp', '.part'))], names)


class ThemeManagement(ServerCase):
    def themes(self):
        return json.loads(self.get('/themes')[2])

    def test_crud(self):
        self.assertEqual(self.post('/themes/new?name=A')[0], 200)
        self.assertEqual(self.post('/themes/new?name=A')[0], 400)
        self.assertEqual(self.post('/themes/new?name=B&from=A')[0], 200)
        self.assertEqual(self.post('/themes/new?name=C&from=Nope')[0], 400)
        self.assertEqual(self.post('/themes/rename?name=B&to=A')[0], 400)
        self.assertEqual(self.post('/themes/rename?name=B&to=Bee')[0], 200)
        self.assertEqual(self.post('/themes/use?name=Bee')[0], 200)
        self.assertEqual(self.themes()['active'], 'Bee')
        self.assertEqual(self.post('/themes/delete?name=Bee')[0], 400)  # in use
        self.assertEqual(self.post('/themes/delete?name=A')[0], 200)
        self.assertEqual(self.post('/themes/rename?name=Bee&to=Cee')[0], 200)
        self.assertEqual(self.themes()['active'], 'Cee')
        self.assertEqual(self.get('/themes/active')[2], b'Cee')
        names = [t['name'] for t in self.themes()['themes']]
        self.assertEqual(sorted(names), ['Cee', 'Default'])
        self.assertEqual([t['title'] for t in self.themes()['themes'] if t['name'] == 'Cee'], ['Cee'])
        self.assertEqual(self.post('/themes/nothing?name=x')[0], 404)

    def test_new_copy_links_the_files(self):
        self.post('/background?name=w.png', PNG)
        self.post('/theme.js', "var THEME = {\n    tileSize: 131,\n  };\n")
        self.assertEqual(self.post('/themes/new?name=Copy&from=Default')[0], 200)
        copy = [t for t in self.themes()['themes'] if t['name'] == 'Copy'][0]
        self.assertEqual(copy['list'], [['wallpapers', 'w.png', len(PNG)]])
        self.assertEqual(json.loads(self.theme_json_on_disk('Copy'))['settings']['tileSize'], 131)

    def test_clean_and_clear(self):
        self.post('/background?name=a.png', PNG)
        self.post('/background?name=b.png', PNG)
        self.post('/font?name=f.ttf', FONT)
        self.assertEqual(self.post('/themes/clean?name=Default', 'wallpapers/a.png\nfonts/../x\n../x/y\nfonts/f.ttf\n')[0], 200)
        t = self.themes()['themes'][0]
        self.assertEqual(t['list'], [['wallpapers', 'b.png', len(PNG)]])
        self.assertEqual(self.post('/themes/clear?name=Default')[0], 200)
        self.assertEqual(self.themes()['themes'][0]['list'], [])

    def test_personal_values_follow_the_user(self):
        self.post('/themes/new?name=Two')
        self.post('/theme.js', "var THEME = {\n    tileSize: 120,\n    folders: 'Fav|x.png|0|game|#fff|1: PPSA1',\n"
                               "    customTileChoice: 'PPSA1:2',\n  };\n")
        self.assertEqual(self.post('/themes/use?name=Two')[0], 200)
        two = json.loads(self.theme_json_on_disk('Two'))['settings']
        self.assertEqual(two['folders'], 'Fav|x.png|0|game|#fff|1: PPSA1')
        self.assertEqual(two['customTileChoice'], 'PPSA1:2')
        self.assertEqual(json.loads(self.theme_json_on_disk('Default'))['settings']['tileSize'], 120)
        # a pack saved with personal=1 keeps the folders of the theme in use
        self.assertEqual(self.post('/theme.js?name=Two&personal=1', "var THEME = {\n    tileSize: 99,\n  };\n")[0], 200)
        two = json.loads(self.theme_json_on_disk('Two'))['settings']
        self.assertEqual((two['tileSize'], two['folders']), (99, 'Fav|x.png|0|game|#fff|1: PPSA1'))

    def test_info_limits(self):
        self.assertEqual(self.post('/themes/info?name=Default', 'x' * 81 + '\nd')[0], 400)
        self.assertEqual(self.post('/themes/info?name=Default', 'a\n' + 'd' * 1001)[0], 400)
        self.assertEqual(self.post('/themes/info?name=Nope', 'a\nb')[0], 400)
        self.assertEqual(self.post('/themes/info?name=Default', 'Zed\r\nLine 1\nLine 2')[0], 200)
        doc = json.loads(self.theme_json_on_disk('Default'))
        self.assertEqual((doc['author'], doc['description']), ('Zed', 'Line 1\nLine 2'))

    def test_theme_js_merges_values_into_the_factory_script(self):
        factory = self.get('/theme.js')[2].decode()
        self.assertEqual(dict(server.theme_values(factory))['tileSize'], '106')
        self.post('/theme.js', "var THEME = {\n    tileSize: 144,\n    rowMaxGames: 7,\n  };\n")
        script = self.get('/theme.js')[2].decode()
        vals = dict(server.theme_values(script))
        self.assertEqual((vals['tileSize'], vals['rowMaxGames']), ('144', '7'))
        self.assertEqual(len(vals), len(dict(server.theme_values(factory))))
        self.assertEqual(script.split('var THEME', 1)[0], factory.split('var THEME', 1)[0])
        self.assertEqual(script.split('};', 1)[1], factory.split('};', 1)[1])
        self.assertEqual(self.get('/themes/text?name=Default')[0], 200)
        self.assertEqual(self.get('/themes/text?name=Nope')[0], 404)

    def test_old_theme_text_installs(self):
        text = "var THEME = {\n    themeName: 'Old One',\n    tileSize: 140,\n    wallpaper: 'x.png',\n  };\n"
        st, _, body = self.install(text.encode(), 'legacy.js')
        self.assertEqual(st, 200, body)
        theme = json.loads(body)['theme']
        self.assertEqual(theme, 'Old-One')
        doc = json.loads(self.theme_json_on_disk(theme))
        self.assertEqual(doc['name'], 'Old One')  # the text of themeName is the title, the folder name is sanitised
        self.assertEqual(doc['settings'], {'tileSize': 140, 'wallpaper': 'x.png'})

    def test_old_pack_format_installs(self):
        text = "var THEME = {\n    tileSize: 141,\n    wallpaperOn: true,\n    wallpaper: 'bg.png',\n  };\n"
        pack = make_pack({'theme.ztheme': text, 'zhitheme.json': '{"name": "Older Pack", "version": 1}',
                          'assets/wallpapers/bg.png': PNG, 'assets/fonts/F.ttf': FONT})
        st, _, body = self.install(pack, 'old.ztheme')
        self.assertEqual(st, 200, body)
        theme = json.loads(body)['theme']
        self.assertEqual(theme, 'Older-Pack')
        base = os.path.join(self.data, 'Themes', theme)
        self.assertEqual(os.listdir(os.path.join(base, 'wallpapers')), ['bg.png'])
        self.assertEqual(os.listdir(os.path.join(base, 'fonts')), ['F.ttf'])
        self.assertEqual(json.loads(self.theme_json_on_disk(theme))['settings']['tileSize'], 141)

    def test_pack_in_a_folder_and_odd_file_names(self):
        pack = make_pack({'My Theme/theme.json': theme_json('Folded', {'wallpaperOn': True, 'wallpaper': 'big picture (1).png'}),
                          'My Theme/wallpapers/big picture (1).png': PNG})
        st, _, body = self.install(pack, 'folded.ztheme')
        self.assertEqual(st, 200, body)
        settings = json.loads(self.theme_json_on_disk('Folded'))['settings']
        self.assertEqual(settings['wallpaper'], 'big_picture_1_.png')
        self.assertEqual(os.listdir(os.path.join(self.data, 'Themes', 'Folded', 'wallpapers')), ['big_picture_1_.png'])

    def test_misc_endpoints(self):
        info = json.loads(self.get('/sysinfo')[2])
        self.assertEqual((info['name'], info['author'], info['home']),
                         ('ZhiThemes', 'Zhi', 'https://github.com/itsRealZhi/ZhiThemes'))
        self.assertFalse(json.loads(self.get('/update')[2])['available'])
        self.assertEqual(self.get('/reloads')[2], b'1')
        self.post('/reload')
        self.assertEqual(self.get('/reloads')[2], b'2')
        self.assertIn(b'] layout ', self.get('/layout')[2])
        self.assertIn(b'THEME [home] layout tiles', self.get('/layout')[2])
        self.assertTrue(json.loads(self.get('/games')[2]))
        self.assertEqual(self.get('/icon?p=/user/app/PPSA19115/sce_sys/icon0.png')[0], 200)
        self.assertEqual(self.get('/icon?p=/etc/passwd.png')[0], 400)
        self.assertEqual(self.get('/sysicon?name=game')[0], 404)
        self.assertEqual(self.get('/nope')[0], 404)
        st, hdr, body = self.post('/report', 'it broke')
        self.assertEqual(st, 200)
        self.assertIn(b'it broke', body)
        self.assertIn(b'ZhiThemes by Zhi', body)
        self.assertEqual(self.post('/debug?on=1&sys=1')[0], 200)
        st, _, body = self.post('/debug?on=0')
        saved = json.loads(body)['saved']
        self.assertTrue(saved.startswith('debug-'))
        names = [i['name'] for i in json.loads(self.get('/logs')[2])]
        self.assertEqual(names[0], 'zhithemes.log')
        self.assertIn(saved, names)
        self.assertEqual(self.get('/logs/file?name=' + saved)[0], 200)
        self.assertEqual(self.get('/logs/file?name=../theme.json')[0], 404)
        self.assertEqual(self.post('/logs/delete?name=zhithemes.log')[0], 400)
        self.assertEqual(self.post('/logs/delete?name=' + saved)[0], 200)
        self.assertEqual(self.post('/log/clear')[0], 200)

    def test_avatar_and_custom_pictures(self):
        self.assertEqual(self.post('/background?kind=avatars&name=me.gif', b'GIF89a' + b'\x00' * 20)[0], 200)
        self.assertEqual(json.loads(self.get('/backgrounds?kind=avatars')[2]), ['me.gif'])
        self.assertEqual(self.get('/asset?kind=avatars&name=me.gif')[0], 200)
        self.assertEqual(self.post('/avatar/delete?name=me.gif')[0], 200)
        self.assertEqual(self.post('/avatar/delete?name=me.gif')[0], 404)
        self.assertEqual(self.post('/background?kind=icons&name=i.png', PNG)[0], 200)
        self.assertEqual(json.loads(self.get('/backgrounds?kind=icons')[2]), ['i.png'])
        self.assertEqual(self.post('/background?kind=folders&name=f.png', PNG)[0], 200)
        self.assertEqual(json.loads(self.get('/backgrounds?kind=folders')[2]), ['f.png'])
        self.assertEqual(self.post('/background?name=zt_folder_1.png', PNG)[0], 200)
        self.assertEqual(json.loads(self.get('/backgrounds?kind=mosaics')[2]), ['zt_folder_1.png'])
        self.assertEqual(self.post('/custombg?name=PPSA1_16x9_1.png', PNG)[0], 200)
        self.assertEqual(json.loads(self.get('/custombgs')[2]), ['PPSA1_16x9_1.png'])
        self.assertEqual(self.post('/custombg/delete?name=PPSA1_16x9_1.png')[0], 200)
        self.assertEqual(self.post('/custombg/delete?name=PPSA1_16x9_1.png')[0], 404)
        self.post('/themes/new?name=Other')
        self.assertEqual(self.post('/background?name=o.png&theme=Other', PNG)[0], 200)
        self.assertEqual(json.loads(self.get('/backgrounds?theme=Other')[2]), ['o.png'])
        self.assertEqual(json.loads(self.get('/backgrounds')[2]), [])
        self.assertEqual(self.post('/sgdb/key', 'bad key!')[0], 400)
        self.assertEqual(self.post('/sgdb/key', '')[0], 200)
        self.assertEqual(self.get('/sgdb/search?q=x')[0], 400)  # no key


class LanguageRoutes(ServerCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='ztc-')
        self.data = os.path.join(self.tmp, 'data')
        self.lang_dir = os.path.join(self.tmp, 'lang')
        self.app = os.path.join(self.tmp, 'app')
        os.makedirs(self.lang_dir)
        os.makedirs(self.app)
        shutil.copy(os.path.join(APP, 'theme.js'), self.app)
        with open(os.path.join(self.app, 'editor.html'), 'w') as f:
            f.write('<!doctype html><title>t</title>')
        for code, name in (('de', 'German'), ('en', 'English'), ('pt-BR', 'Portuguese')):
            with open(os.path.join(self.lang_dir, code + '.json'), 'w', encoding='utf-8') as f:
                json.dump({'meta': {'code': code, 'name': name, 'native': name + ' (native)'}, 'strings': {'a': 'ä'}}, f)
        with open(os.path.join(self.lang_dir, 'broken.json'), 'w') as f:
            f.write('{nope')
        with open(os.path.join(self.lang_dir, 'xx.json'), 'w') as f:
            f.write('[]')
        with open(os.path.join(self.tmp, 'secret.json'), 'w') as f:
            f.write('{"meta": {}}')
        self.start(app_dir=self.app)

    def test_index_and_files(self):
        st, hdr, body = self.get('/lang/index.json')
        self.assertEqual(st, 200)
        self.assertEqual(hdr['cache-control'], 'no-store')
        codes = [m['code'] for m in json.loads(body)]
        self.assertEqual(codes, ['en', 'de', 'pt-BR'])  # broken.json and the list in xx.json are skipped
        de = [m for m in json.loads(body) if m['code'] == 'de'][0]
        self.assertEqual(de, {'code': 'de', 'name': 'German', 'native': 'German (native)'})
        st, hdr, body = self.get('/lang/de.json')
        self.assertEqual(st, 200)
        self.assertEqual(hdr['cache-control'], 'no-store')
        self.assertEqual(json.loads(body)['strings'], {'a': 'ä'})
        self.assertEqual(self.get('/lang/pt-BR.json')[0], 200)
        self.assertEqual(self.get('/lang/fr.json')[0], 404)

    def test_no_traversal(self):
        for p in ('/lang/../secret.json', '/lang/%2e%2e/secret.json', '/lang/..%5csecret.json', '/lang/de.json/../../secret.json',
                  '/lang/de.JSON', '/lang/.json', '/lang/deu1.json', '/lang/d.json', '/lang/de.json%00.png', '/lang//de.json'):
            st = self.get(p)[0]
            self.assertIn(st, (404, 400), p)
            self.assertNotEqual(self.get(p)[2], b'{"meta": {}}', p)

    def test_i18n_script_route(self):
        st, hdr, _ = self.get('/i18n.js')
        self.assertEqual(st, 404)
        self.assertEqual(hdr['cache-control'], 'no-store')
        with open(os.path.join(self.app, 'i18n.js'), 'w') as f:
            f.write('window.x=1')
        st, hdr, body = self.get('/i18n.js')
        self.assertEqual((st, body), (200, b'window.x=1'))
        self.assertIn('javascript', hdr['content-type'])
        self.assertEqual(hdr['cache-control'], 'no-store')
        st, hdr, body = self.get('/')
        self.assertEqual(st, 200)
        self.assertIn(b'<title>t</title>', body)

    def test_empty_lang_dir(self):
        shutil.rmtree(self.lang_dir)
        self.assertEqual(json.loads(self.get('/lang/index.json')[2]), [])


class Binding(ServerCase):
    def test_listens_on_loopback_only(self):
        self.assertEqual(self.httpd.server_address[0], '127.0.0.1')
        others = set()
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                if not info[4][0].startswith('127.'):
                    others.add(info[4][0])
        except OSError:
            pass
        if not others:
            self.skipTest('no non-loopback IPv4 address on this machine')
        for ip in others:
            with self.assertRaises(OSError):
                socket.create_connection((ip, self.port), timeout=3).close()

    def test_many_connections_at_once_wait_instead_of_being_refused(self):
        # the browser opens a connection per module; a busy server must queue them, not refuse them
        busy = server.make_server(os.path.join(self.tmp, 'data3'), 0)  # not serving yet: nothing is accepted
        socks = []
        try:
            for _ in range(40):
                socks.append(socket.create_connection(('127.0.0.1', busy.server_address[1]), timeout=5))
        finally:
            for s in socks:
                s.close()
            busy.server_close()
        self.assertEqual(len(socks), 40)

    def test_second_server_cannot_take_the_port(self):
        with self.assertRaises(OSError):
            other = server.make_server(os.path.join(self.tmp, 'data2'), self.port)
            other.server_close()


class CommandLine(unittest.TestCase):
    def test_cli_serves_the_editor(self):
        tmp = tempfile.mkdtemp(prefix='ztc-cli-')
        proc = subprocess.Popen([sys.executable, '-I', os.path.join(APP, 'server.py'), '--port', '0', '--data',
                                 os.path.join(tmp, 'd')], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            line = proc.stdout.readline()
            self.assertIn('http://127.0.0.1:', line)
            port = int(line.strip().rstrip('/').rsplit(':', 1)[1])
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
            # '/' is the Studio (or, without a studio folder, the classic editor); the classic editor is at /classic
            for path, needle in (('/', b'<'), ('/classic', b'ZhiThemes'), ('/theme.js', b'var THEME'),
                                 ('/themes', b'"active":"Default"'), ('/lang/index.json', b'['),
                                 ('/api/v1/info', b'"app":"studio"')):
                conn.request('GET', path)
                r = conn.getresponse()
                body = r.read()
                self.assertEqual(r.status, 200, path)
                self.assertIn(needle, body, path)
                if path == '/classic':          # no picture of a theme from someone else may come from outside, before any script runs
                    self.assertLess(body.index(b"img-src 'self' data: blob:;"), body.index(b'<script'))
            conn.close()
            self.assertTrue(os.path.isfile(os.path.join(tmp, 'd', 'Themes', 'Default', 'theme.json')))
            self.assertTrue(os.path.isfile(os.path.join(tmp, 'd', 'active_theme.txt')))
        finally:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
            proc.stdout.close()
            proc.stderr.close()
            shutil.rmtree(tmp, ignore_errors=True)

    def test_cli_port_in_use(self):
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        s.listen(1)
        tmp = tempfile.mkdtemp(prefix='ztc-cli-')
        try:
            r = subprocess.run([sys.executable, '-I', os.path.join(APP, 'server.py'), '--port', str(s.getsockname()[1]),
                                '--data', os.path.join(tmp, 'd')], capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 1)
            self.assertIn('cannot listen', r.stderr)
        finally:
            s.close()
            shutil.rmtree(tmp, ignore_errors=True)


class LauncherStart(unittest.TestCase):
    """Start-Studio.bat runs server.py --open: the window opens only once the server listens."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='ztc-open-')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.opened = []
        for target, value in ((server, 'open_studio'), (server.Server, 'serve_forever')):
            p = mock.patch.object(target, value, (lambda url, browser='': self.opened.append(url))
                                  if value == 'open_studio' else (lambda *a, **k: None))
            p.start()
            self.addCleanup(p.stop)

    def run_main(self, port):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            rc = server.main(['--port', str(port), '--data', os.path.join(self.tmp, 'd'), '--open', ''])
        return rc, out.getvalue()

    def test_free_port_opens_the_window(self):
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
        s.close()
        rc, out = self.run_main(port)
        self.assertEqual(rc, 0)
        self.assertEqual(self.opened, ['http://127.0.0.1:%d/' % port])

    def test_port_of_another_program_takes_another_port(self):
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        s.listen(1)
        self.addCleanup(s.close)
        port = s.getsockname()[1]
        rc, out = self.run_main(port)
        self.assertEqual(rc, 0)
        self.assertEqual(len(self.opened), 1)
        self.assertNotEqual(self.opened[0], 'http://127.0.0.1:%d/' % port)
        self.assertIn('port %d is in use' % port, out)

    def test_second_start_opens_the_running_studio(self):
        port = self.running('d')
        self.assertTrue(server.studio_running(port))
        rc, out = self.run_main(port)
        self.assertEqual(rc, 0)
        self.assertEqual(self.opened, ['http://127.0.0.1:%d/' % port])
        self.assertIn('running already', out)

    def running(self, data):
        httpd = server.make_server(os.path.join(self.tmp, data), 0)
        self.addCleanup(httpd.server_close)
        threading.Thread(target=http.server.HTTPServer.serve_forever, args=(httpd,), daemon=True).start()
        self.addCleanup(httpd.shutdown)
        return httpd.server_address[1]

    def test_a_studio_that_had_to_take_the_next_port_is_found(self):
        # the first port belongs to another program, the Studio of the first start sits on the second one
        port = self.running('d')
        s = socket.socket()
        self.addCleanup(s.close)
        try:
            s.bind(('127.0.0.1', port - 1))
        except OSError:
            self.skipTest('the port before is taken')
        s.listen(1)
        rc, _out = self.run_main(port - 1)
        self.assertEqual((rc, self.opened), (0, ['http://127.0.0.1:%d/' % port]))

    def test_a_studio_with_other_themes_is_not_taken_for_this_one(self):
        port = self.running('first')
        rc, out = self.run_main(port)
        self.assertEqual((rc, len(self.opened)), (0, 1))
        self.assertNotEqual(self.opened[0], 'http://127.0.0.1:%d/' % port)
        self.assertIn('another PS5 Theme Studio', out)

    def test_an_older_studio_on_the_same_folder_has_to_be_closed(self):
        port = self.running('d')
        with mock.patch.object(server, 'STUDIO_VERSION', '99.0.0'), \
                mock.patch.object(server, 'studio_running', return_value={'version': '1.0.0', 'dataDir': os.path.join(self.tmp, 'd')}), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            rc = server.main(['--port', str(port), '--data', os.path.join(self.tmp, 'd'), '--open', ''])
        self.assertEqual((rc, self.opened), (1, []))
        self.assertIn('1.0.0 is still running', err.getvalue())

    def test_a_folder_that_cannot_be_written_is_named(self):
        blocked = os.path.join(self.tmp, 'file')
        with open(blocked, 'w') as f:
            f.write('x')
        with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
            rc = server.main(['--port', '0', '--data', os.path.join(blocked, 'data'), '--open', ''])
        self.assertEqual((rc, self.opened), (1, []))
        self.assertIn('cannot be used', err.getvalue())
        self.assertNotIn('cannot listen', err.getvalue())

    def test_the_running_studio_is_found_past_a_proxy(self):
        port = self.running('d')
        with mock.patch.dict(os.environ, {'http_proxy': 'http://127.0.0.1:9', 'HTTP_PROXY': 'http://127.0.0.1:9'}):
            self.assertTrue(server.studio_running(port))


if __name__ == '__main__':
    unittest.main()
