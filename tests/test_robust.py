# -*- coding: utf-8 -*-
"""Nothing gets lost: locked and damaged files, a full disk, two windows on one theme, big backups, a console that
answers half or never.

Run from the PS5-Theme-Creator folder:
    python -I tests/test_robust.py
Based on ZhiThemes by Zhi (GPL-3.0); see NOTICE.
"""
import http.client
import io
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_api_v1 import ApiCase, FONT, PNG  # noqa: E402  (puts app/ on the path too)
from studiolib import common, files, library, ps5, store, theme_text  # noqa: E402


def pack(settings, entries=(), name='Neon', **kw):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', kw.get('method', zipfile.ZIP_STORED)) as z:
        z.writestr('theme.json', json.dumps({'format': 2, 'name': name, 'settings': settings}))
        for n, data in entries:
            z.writestr(n, data)
    return buf.getvalue()


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='ztr-')
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def path(self, data=None, name='f'):
        p = os.path.join(self.tmp, name)
        if data is not None:
            with open(p, 'wb') as f:
                f.write(data)
        return p

    def test_a_missing_file_is_empty_and_a_locked_one_is_an_error(self):
        self.assertEqual(files.read_text_file(self.path()), '')
        self.path(b'x')
        self.assertEqual(files.read_text_file(os.path.join(self.tmp, 'f', 'below')), '')
        with mock.patch.object(files, 'open', create=True, side_effect=PermissionError(13, 'locked')), \
                mock.patch.object(files.time, 'sleep') as slept:
            with self.assertRaises(PermissionError):
                files.read_text_file(self.path())
        self.assertGreater(slept.call_count, 5)

    def test_a_file_that_is_locked_for_a_moment_is_read(self):
        p, calls = self.path(b'text'), []

        def flaky(*a, **kw):
            calls.append(a)
            if len(calls) < 4:
                raise PermissionError(13, 'locked')
            return open(*a, **kw)
        with mock.patch.object(files, 'open', create=True, side_effect=flaky), mock.patch.object(files.time, 'sleep'):
            self.assertEqual(files.read_text_file(p), 'text')

    def test_entry_count_of_a_zip(self):
        def count(data):
            return files.zip_entry_count(self.path(data))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            for i in range(300):
                z.writestr('%d' % i, b'')
            z.comment = b'a comment'
        n = count(buf.getvalue())
        self.assertTrue(300 <= n <= 400, n)
        self.assertEqual(count(b'no zip at all, but long enough for one'), -1)
        self.assertEqual(count(b''), -1)
        # a comment with a second, harmless end record in it: zipfile reads the directory of the real one
        z = buf.getvalue()[:-len(b'a comment')]
        fake = b'PK\x05\x06' + b'\0' * 18
        z = z[:-2] + len(fake).to_bytes(2, 'little') + fake
        try:
            real = len(zipfile.ZipFile(io.BytesIO(z)).infolist())
        except zipfile.BadZipFile:
            real = 0
        self.assertGreaterEqual(count(z), real)

    def test_entry_count_of_a_zip64(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            for i in range(70000):
                z.writestr(zipfile.ZipInfo('%d' % i), b'')
        self.assertGreaterEqual(files.zip_entry_count(self.path(buf.getvalue())), 70000)

    def test_a_long_line_neither_fills_nor_stops_the_log(self):
        log = files.Log(self.tmp)
        log.add('x' * 500000)
        self.assertLess(len(log.recent(1)[0]), files.LOG_LINE_MAX + 100)
        t = time.monotonic()
        self.assertNotIn('me@mail.example', common.private_text('a' * 300000 + ' me@mail.example ' + 'b.' * 100000, []))
        self.assertLess(time.monotonic() - t, 3)

    def test_many_and_huge_settings_are_cut(self):
        doc = {'format': 2, 'name': 'X', 'settings': dict({'k%d' % i: i for i in range(theme_text.MAX_SETTINGS + 50)})}
        self.assertLessEqual(len(theme_text.parse_theme_json(json.dumps(doc))[1]), theme_text.MAX_SETTINGS)
        doc['settings'] = {'a': 'x' * (theme_text.MAX_VALUE + 10), 'b': 1}
        self.assertEqual([k for k, _v in theme_text.parse_theme_json(json.dumps(doc))[1]], ['b'])


class KeepsThemes(ApiCase):
    def setUp(self):
        super().setUp()
        self.make_theme('Neon', {'tileSize': 200})

    def test_a_locked_theme_is_not_shown_empty_and_not_overwritten(self):
        real = os.path.join(self.theme_dir('Neon'), 'theme.json')

        def locked(path, *a, **kw):
            if os.path.abspath(str(path)) == real:
                raise PermissionError(13, 'Permission denied', path)
            return open(path, *a, **kw)
        with mock.patch.object(files, 'open', create=True, side_effect=locked), mock.patch.object(files.time, 'sleep'):
            self.err('GET', '/api/v1/themes/Neon', status=500, code='file-error')
            self.err('PUT', '/api/v1/themes/Neon', {'settings': {'bgDim': 0.5}}, status=500, code='file-error')
            self.assertIn('Neon', self.names())         # still there, only its details are missing
        self.assertEqual(self.ok('GET', '/api/v1/themes/Neon')['settings'], {'tileSize': 200})

    def test_a_damaged_theme_is_said_to_be_damaged(self):
        with open(os.path.join(self.theme_dir('Neon'), 'theme.json'), 'w') as f:
            f.write('{"format":2,"name":"Neon","settings":{"tileSi')
        self.err('GET', '/api/v1/themes/Neon', status=500, code='damaged')
        self.assertIn('Neon', self.names())

    def test_a_second_window_does_not_overwrite_the_first(self):
        a = self.ok('GET', '/api/v1/themes/Neon')
        b = self.ok('PUT', '/api/v1/themes/Neon', {'settings': {'tileSize': 300}, 'rev': a['rev']})
        self.assertNotEqual(a['rev'], b['rev'])
        self.err('PUT', '/api/v1/themes/Neon', {'settings': {'tileSize': 111}, 'rev': a['rev']}, status=409, code='changed')
        self.assertEqual(self.disk_json('Neon')['settings'], {'tileSize': 300})
        self.ok('PUT', '/api/v1/themes/Neon', {'settings': {'tileSize': 111}, 'rev': b['rev']})
        self.ok('PUT', '/api/v1/themes/Neon', {'settings': {'tileSize': 112}})      # without rev: always (older pages)
        self.err('PUT', '/api/v1/themes/Neon', {'settings': {}, 'rev': 5}, status=400, code='bad-field')

    def test_the_revision_follows_a_rename(self):
        d = self.ok('POST', '/api/v1/themes/Neon/rename', {'to': 'Neo'})
        self.ok('PUT', '/api/v1/themes/Neo', {'settings': {'tileSize': 5}, 'rev': d['rev']})

    def test_a_full_disk_keeps_the_theme_that_should_be_replaced(self):
        self.upload('Neon', 'wallpapers', 'old.png', PNG)
        before = self.ok('GET', '/api/v1/themes/Neon')
        data = pack({'tileSize': 1}, [('wallpapers/new.png', PNG)])

        def refused():
            st, _, body = self.call('POST', '/api/v1/import?name=x.ztheme&replace=Neon', data)
            self.assertEqual(st, 400, body)
            self.assertEqual(self.ok('GET', '/api/v1/themes/Neon'), before)
            self.assertEqual([n for n in os.listdir(os.path.join(self.data, 'Themes')) if n.startswith('.')], [])
        with mock.patch.object(store, 'temp_beside', side_effect=OSError(28, 'No space left on device')):
            refused()
        with mock.patch.object(store, 'write_atomic', return_value=False):
            refused()
        with mock.patch.object(store.shutil, 'disk_usage', return_value=mock.Mock(free=1000)):
            refused()
        st, _, body = self.call('POST', '/api/v1/import?name=x.ztheme&replace=Neon', data)
        self.assertEqual((st, json.loads(body)), (201, {'theme': 'Neon', 'left': []}))
        self.assertEqual([a['file'] for a in self.ok('GET', '/api/v1/themes/Neon')['assets']], ['new.png'])

    def test_a_damaged_pack_does_not_replace_a_good_theme(self):
        self.upload('Neon', 'wallpapers', 'old.png', PNG)
        before = self.ok('GET', '/api/v1/themes/Neon')
        data = bytearray(pack({'tileSize': 1}, [('wallpapers/one.png', PNG), ('wallpapers/two.png', PNG + b'2' * 3000)]))
        at = data.index(b'wallpapers/two.png') + 40
        data[at:at + 8] = b'\xff' * 8
        st, _, body = self.call('POST', '/api/v1/import?name=x.ztheme&replace=Neon', bytes(data))
        self.assertEqual(st, 400, body)
        self.assertIn(b'broken ZIP file', body)
        self.assertEqual(self.ok('GET', '/api/v1/themes/Neon'), before)
        # the first bytes wrong: damaged too, not "another kind of file"
        first = bytearray(pack({'tileSize': 1}, [('wallpapers/two.png', PNG + b'2' * 3 * store.CHUNK)]))
        first[first.index(b'wallpapers/two.png') + 18] ^= 1
        st, _, body = self.call('POST', '/api/v1/import?name=x.ztheme&replace=Neon', bytes(first))
        self.assertEqual((st, b'broken ZIP file' in body), (400, True), body)
        self.assertEqual(self.ok('GET', '/api/v1/themes/Neon'), before)
        # as a theme of its own it comes in, and the file that is missing is named
        st, _, body = self.call('POST', '/api/v1/import?name=x.ztheme', bytes(data))
        self.assertEqual((st, json.loads(body)['left']), (201, ['wallpapers/two.png']))

    def test_files_left_out_are_named(self):
        data = pack({}, [('wallpapers/ok.png', PNG), ('wallpapers/no.png', b'not a picture at all, really'),
                         ('fonts/run.exe', b'MZ')], name='Mixed')
        st, _, body = self.call('POST', '/api/v1/import?name=x.ztheme', data)
        self.assertEqual((st, json.loads(body)), (201, {'theme': 'Mixed', 'left': ['wallpapers/no.png', 'fonts/run.exe']}))

    def test_renamed_files_are_found_by_their_whole_name(self):
        # "_bg.png" gets another name here; it is also the end of "my_bg.png"
        data = pack({'bgImage': '_bg.png', 'bgOverlay': 'my_bg.png'},
                    [('wallpapers/_bg.png', PNG), ('wallpapers/my_bg.png', PNG)], name='Names')
        st, _, body = self.call('POST', '/api/v1/import?name=x.ztheme', data)
        self.assertEqual(st, 201, body)
        d = self.ok('GET', '/api/v1/themes/Names')
        have = {a['file'] for a in d['assets']}
        self.assertEqual(len(have), 2)
        self.assertEqual({d['settings']['bgImage'], d['settings']['bgOverlay']}, have)
        self.assertEqual(d['settings']['bgOverlay'], 'my_bg.png')

    @unittest.skipUnless(os.name == 'nt', 'only Windows keeps an open file in its place')
    def test_a_file_in_use_keeps_the_whole_theme(self):
        self.upload('Neon', 'wallpapers', 'a.png', PNG)
        with open(os.path.join(self.theme_dir('Neon'), 'wallpapers', 'a.png'), 'rb'), mock.patch.object(files.time, 'sleep'):
            self.err('DELETE', '/api/v1/themes/Neon', status=500, code='write-failed')
            self.err('POST', '/api/v1/themes/Neon/rename', {'to': 'NEON'}, status=500, code='write-failed')
            self.assertEqual(len(self.ok('GET', '/api/v1/themes/Neon')['assets']), 1)
        self.api('DELETE', '/api/v1/themes/Neon')
        self.assertNotIn('Neon', self.names())

    def test_a_video_being_played_does_not_block_rename_and_delete(self):
        big = b'\0\0\0\x18ftypmp42' + b'\0' * (24 << 20)
        self.upload('Neon', 'wallpapers', 'v.mp4', big)
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30)
        self.addCleanup(conn.close)
        conn.request('GET', '/api/v1/themes/Neon/assets/wallpapers/v.mp4')
        r = conn.getresponse()
        self.assertEqual(r.status, 200)
        r.read(1000)            # the browser has the beginning and does not ask for more
        time.sleep(0.3)
        self.ok('POST', '/api/v1/themes/Neon/rename', {'to': 'Film'})
        self.assertEqual(self.ok('GET', '/api/v1/themes/Film')['assets'][0]['file'], 'v.mp4')
        self.ok('DELETE', '/api/v1/themes/Film')
        r.close()

    def test_a_cut_rename_is_finished_and_leftovers_go_at_the_start(self):
        self.stop()
        root = os.path.join(self.data, 'Themes')
        os.rename(os.path.join(root, 'Neon'), os.path.join(root, '.rename-Neon'))
        os.mkdir(os.path.join(root, '.install-1'))
        os.mkdir(os.path.join(root, '.deleted-1-Old'))
        self.start()
        self.assertEqual(self.ok('GET', '/api/v1/themes/Neon')['settings'], {'tileSize': 200})
        self.assertEqual([n for n in os.listdir(root) if n.startswith('.')], [])

    def test_an_install_cut_between_its_two_steps_brings_the_old_theme_back(self):
        self.stop()
        root = os.path.join(self.data, 'Themes')
        os.rename(os.path.join(root, 'Neon'), os.path.join(root, '.replaced-7-Neon'))
        os.makedirs(os.path.join(root, '.replaced-5-Neon', 'icons'))        # a rest of an earlier one
        os.makedirs(os.path.join(root, 'Neon', 'wallpapers'))               # empty folders only
        os.mkdir(os.path.join(root, '.install-1'))
        self.start()
        self.assertEqual(self.ok('GET', '/api/v1/themes/Neon')['settings'], {'tileSize': 200})
        self.assertEqual([n for n in os.listdir(root) if n.startswith('.')], [])
        self.stop()         # cut later: the new one has its place, the old one goes
        shutil.copytree(os.path.join(root, 'Neon'), os.path.join(root, '.replaced-9-Neon'))
        with open(os.path.join(root, '.replaced-9-Neon', 'theme.json'), 'w') as f:
            json.dump({'format': 2, 'name': 'Neon', 'settings': {'tileSize': 1}}, f)
        self.start()
        self.assertEqual(self.ok('GET', '/api/v1/themes/Neon')['settings'], {'tileSize': 200})
        self.assertEqual([n for n in os.listdir(root) if n.startswith('.')], [])

    def test_a_replaced_theme_survives_when_both_steps_fail(self):
        real, root = store.rename_retry, os.path.join(self.data, 'Themes')

        def fail(src, dst):
            if os.path.basename(dst) == 'Neon':
                raise PermissionError(13, 'locked')
            real(src, dst)
        with mock.patch.object(store, 'rename_retry', fail):
            st, _, _b = self.call('POST', '/api/v1/import?name=x.ztheme&replace=Neon', pack({'tileSize': 1}))
        self.assertEqual(st, 400)
        self.assertFalse(os.path.exists(os.path.join(root, 'Neon')))
        self.stop()
        self.start()
        self.assertEqual(self.ok('GET', '/api/v1/themes/Neon')['settings'], {'tileSize': 200})
        self.assertEqual([n for n in os.listdir(root) if n.startswith('.')], [])

    def test_the_folders_follow_when_the_theme_in_use_is_replaced(self):
        st = self.httpd.backend.store
        self.assertEqual(st.use('Neon'), '')
        self.ok('PUT', '/api/v1/themes/Neon', {'settings': {'tileSize': 3, 'folders': 'Mine: A,B'}})
        code, _, body = self.call('POST', '/api/v1/import?name=x.ztheme&replace=Neon', pack({'tileSize': 1}))
        self.assertEqual(code, 201, body)
        self.assertEqual(self.ok('GET', '/api/v1/themes/Neon')['settings'], {'tileSize': 1, 'folders': 'Mine: A,B'})

    def test_a_rename_that_has_happened_is_no_error(self):
        be = self.httpd.backend
        with mock.patch.object(type(be), 'gallery_record', side_effect=PermissionError(13, 'locked')), \
                mock.patch.object(store.Store, 'info_of', side_effect=PermissionError(13, 'locked')):
            self.assertEqual(self.ok('POST', '/api/v1/themes/Neon/rename', {'to': 'Neo'})['name'], 'Neo')
        self.assertEqual(self.ok('GET', '/api/v1/themes/Neo')['settings'], {'tileSize': 200})
        with mock.patch.object(type(be), 'gallery_record', side_effect=PermissionError(13, 'locked')):
            self.ok('DELETE', '/api/v1/themes/Neo')
        self.assertNotIn('Neo', self.names())

    def slow_upload(self, path, data, meanwhile):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30)
        self.addCleanup(conn.close)
        conn.putrequest('POST', path)
        conn.putheader('Content-Length', str(len(data)))
        conn.endheaders()
        conn.send(data[:2000])
        for _ in range(200):        # the server has begun to write it
            if self.httpd.backend.store.arriving:
                break
            time.sleep(0.02)
        meanwhile()
        conn.send(data[2000:])
        r = conn.getresponse()
        r.read()
        self.assertEqual(self.httpd.backend.store.arriving, [])
        return r.status

    def test_a_file_follows_the_theme_to_its_new_name(self):
        big = PNG + b'\0' * 9000
        url = '/api/v1/themes/%s/assets/icons?filename=i.png'
        self.assertEqual(self.slow_upload(url % 'Neon', big, lambda: self.ok(
            'POST', '/api/v1/themes/Neon/rename', {'to': 'Neo'})), 201)
        self.assertEqual([a['file'] for a in self.ok('GET', '/api/v1/themes/Neo')['assets']], ['i.png'])
        self.assertEqual(self.slow_upload('/background?kind=icons&theme=Neo&name=two.png', big, lambda: self.ok(
            'POST', '/api/v1/themes/Neo/rename', {'to': 'NEO'})), 200)
        self.assertEqual([a['file'] for a in self.ok('GET', '/api/v1/themes/NEO')['assets']], ['i.png', 'two.png'])

        def away():     # another theme of that name is not the one the file was for
            self.ok('DELETE', '/api/v1/themes/NEO')
            self.make_theme('NEO', {})
        self.assertEqual(self.slow_upload(url % 'NEO', big, away), 404)
        self.assertEqual(self.ok('GET', '/api/v1/themes/NEO')['assets'], [])
        self.assertEqual(os.listdir(os.path.join(self.data, 'Install')), [])

    def test_a_pack_with_long_names_is_not_too_many_files(self):
        entries = [('icons/%s-%03d.png' % ('n' * 60, i), PNG) for i in range(90)]
        with mock.patch.object(store, 'MAX_LOCAL_FILES', 0), mock.patch.object(store, 'MAX_ASSETS', 100):
            buf = pack({}, entries, name='Long')        # at most 100 files: 91 are fine, their list is 2.6 times as long
            self.assertEqual(self.call('POST', '/api/v1/import?name=x.ztheme', buf)[0], 201)
            many = pack({}, entries + [('icons/%d.png' % i, PNG) for i in range(20)], name='Many')
            self.assertEqual(self.call('POST', '/api/v1/import?name=x.ztheme', many)[0], 400)

    def test_the_log_can_be_saved_while_it_grows(self):
        log = self.httpd.backend.log
        with open(log.path, 'ab') as f:
            f.write((b'x' * 99 + b'\n') * 240000)
        size = os.path.getsize(log.path)
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30)
        self.addCleanup(conn.close)
        conn.request('GET', '/logs/file?name=zhithemes.log')
        r = conn.getresponse()
        got = len(r.read(1000))
        log.add('another line')
        got += len(r.read())
        self.assertEqual(got, size)

    def test_a_copy_that_fails_leaves_nothing_behind(self):
        self.upload('Neon', 'wallpapers', 'a.png', PNG)
        with mock.patch.object(store.os, 'link', side_effect=OSError(1, 'no links')), \
                mock.patch.object(store.shutil, 'copy2', side_effect=OSError(28, 'No space left on device')):
            st, _d, _h = self.api('POST', '/api/v1/themes/Neon/duplicate', {'as': 'Copy'})
            self.assertGreaterEqual(st, 400)
        self.assertNotIn('Copy', self.names())
        self.assertFalse(os.path.exists(self.theme_dir('Copy')))

    def test_an_upload_waits_outside_of_the_theme(self):
        self.upload('Neon', 'wallpapers', 'a.png', PNG)
        self.assertEqual(os.listdir(os.path.join(self.theme_dir('Neon'), 'wallpapers')), ['a.png'])
        self.assertEqual([n for n in os.listdir(os.path.join(self.data, 'Install'))], [])

    def test_the_report_of_the_classic_editor_is_private_too(self):
        self.httpd.backend.log.add('web: from someone@mail.example at %s' % self.httpd.backend.data_dir)
        st, _, body = self.call('POST', '/report', b'it broke for someone@mail.example')
        self.assertEqual(st, 200)
        text = body.decode('utf-8', 'replace')
        if 'what happened' not in text:         # the route answers with the name of the file it wrote
            for d, _dirs, names in os.walk(os.path.join(self.data, 'Logs')):
                text += ''.join(open(os.path.join(d, n), encoding='utf-8', errors='replace').read()
                                for n in names if n.startswith('report'))
        self.assertIn('what happened', text)
        self.assertNotIn('someone@mail.example', text)


class Backups(ApiCase):
    def restore(self, data):
        st, _, body = self.call('POST', '/api/v1/restore', data)
        return st, json.loads(body)

    def test_a_theme_with_many_files_comes_back_whole(self):
        self.make_theme('Big', {'tileSize': 7})
        d = os.path.join(self.theme_dir('Big'), 'icons')
        os.makedirs(d, exist_ok=True)
        for i in range(150):
            with open(os.path.join(d, 'i%03d.png' % i), 'wb') as f:
                f.write(PNG)
        self.assertEqual(self.ok('GET', '/api/v1/backup?check=1')['left'], [])
        st, _, data = self.call('GET', '/api/v1/backup')
        self.assertEqual(st, 200)
        self.ok('DELETE', '/api/v1/themes/Big')
        st, out = self.restore(data)
        self.assertEqual((st, out['failed'], out['incomplete']), (200, [], []))
        self.assertIn('Big', out['restored'])
        self.assertEqual(len(self.ok('GET', '/api/v1/themes/Big')['assets']), 150)

    def test_what_cannot_be_packed_is_said_before(self):
        self.make_theme('Neon', {})
        with mock.patch.object(store.Store, 'pack_plan', side_effect=PermissionError(13, 'locked')):
            left = self.ok('GET', '/api/v1/backup?check=1')['left']
            st, _, data = self.call('GET', '/api/v1/backup')
        self.assertIn('Neon', [x['name'] for x in left])
        self.assertEqual(st, 200)
        items = json.loads(zipfile.ZipFile(io.BytesIO(data)).read('manifest.json'))['themes']
        self.assertTrue(all(x['error'] for x in items))

    def test_a_theme_renamed_while_the_backup_runs_is_in_it(self):
        for n in ('Aaa', 'Zzz'):
            self.make_theme(n, {'tileSize': 3})
        st, real = self.httpd.backend.store, library.LibraryApi._backup_theme
        done = []

        def slow(api, z, n):
            out = real(api, z, n)
            if n == 'Aaa' and not done:     # another window renames the next one now
                done.append(st.api_rename('Zzz', 'Bbb'))
            return out
        with mock.patch.object(library.LibraryApi, '_backup_theme', slow):
            _s, _, data = self.call('GET', '/api/v1/backup')
        self.assertEqual(done, [''])
        items = json.loads(zipfile.ZipFile(io.BytesIO(data)).read('manifest.json'))['themes']
        self.assertTrue({'Aaa', 'Bbb'} <= {x['name'] for x in items if x.get('file')}, items)

    def test_a_backup_cannot_fill_the_disk(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            for i in range(4):
                z.writestr('T%d.ztheme' % i, pack({}, [('fonts/f.otf', FONT + b'\0' * 300000)], name='T%d' % i))
        with mock.patch.object(library, 'Budget', lambda limit: store.Budget(700000)):
            st, out = self.restore(buf.getvalue())
        self.assertEqual(st, 200)
        self.assertEqual(len(out['incomplete']) + len(out['failed']), 2, out)

    def test_broken_files_are_answers(self):
        for data in (b'PK\x03\x04' + b'x' * 100, b'x' * 100, b''):
            st, _out = self.restore(data)
            self.assertEqual(st, 400)


class HalfAnswers(ApiCase):
    """A console that is switched off, sleeps or answers nonsense."""

    def console(self, answer, hold=0.0):
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        s.listen(8)
        stop = threading.Event()

        def serve():
            while not stop.is_set():
                try:
                    c, _ = s.accept()
                except OSError:
                    return
                threading.Thread(target=talk, args=(c,), daemon=True).start()

        def talk(c):
            with c:
                try:
                    head = b''
                    while b'\r\n\r\n' not in head:
                        d = c.recv(4096)
                        if not d:
                            return
                        head += d
                    data = answer(head.split(b' ')[1].decode())
                    if hold:
                        for i in range(0, len(data)):
                            c.sendall(data[i:i + 1])
                            if stop.wait(hold):
                                return
                    else:
                        c.sendall(data)
                except OSError:
                    pass
        threading.Thread(target=serve, daemon=True).start()
        self.addCleanup(s.close)
        self.addCleanup(stop.set)
        return s.getsockname()[1]

    @staticmethod
    def http(body, length=None, status=200):
        return b'HTTP/1.1 %d OK\r\nContent-Length: %d\r\n\r\n%s' % (status, len(body) if length is None else length, body)

    def test_an_answer_that_stops_in_the_middle(self):
        port = self.console(lambda p: self.http(b'[]', 5000))
        with self.assertRaises(common.Ps5Error) as e:
            ps5.Ps5Link(['127.0.0.1'], port).request('GET', '/x')
        self.assertEqual(e.exception.reason, 'connection-lost')

    def test_an_answer_that_drips_ends(self):
        port = self.console(lambda p: self.http(b'x' * 5000), hold=0.05)
        t = time.monotonic()
        with self.assertRaises(common.Ps5Error) as e:
            ps5.Ps5Link(['127.0.0.1'], port).request('GET', '/x', total=1)
        self.assertEqual(e.exception.reason, 'timeout')
        self.assertLess(time.monotonic() - t, 5)

    def test_nonsense_is_an_answer_not_an_error_of_this_server(self):
        self.make_theme('Neon', {})
        for body in (b'{"themes":null}', b'{"themes":[1,{"name":[]}],"active":5}', b'[' * 100000, b'null', b'\xff\xfe',
                     b'{"ok":true}', b'{"ok":true,"on":true,"version":"x","games":5,"apps":7,"videos":3,"tiles":null}',
                     b'{"ok":true,"on":true,"version":"x","games":[1,null],"apps":[[]],"videos":[4,{"path":3}]}'):
            port = self.console(lambda p, body=body: self.http(body))
            be = self.httpd.backend
            be.hh_port = be.live_port = port
            self.ok('PUT', '/api/v1/ps5', {'host': '127.0.0.1', 'port': port})
            for method, path, obj in (('GET', '/api/v1/ps5/themes', None), ('POST', '/api/v1/ps5/test', {}),
                                      ('POST', '/api/v1/ps5/send', {'theme': 'Neon'}), ('GET', '/api/v1/ps5/covers', None),
                                      ('GET', '/api/v1/ps5/games', None), ('GET', '/api/v1/ps5/home', None),
                                      ('GET', '/api/v1/ps5/live', None), ('GET', '/api/v1/ps5/bootsound', None)):
                st, d, _ = self.api(method, path, obj)
                self.assertEqual(st, 200, (body[:20], path, d))

    def test_nothing_is_sent_when_the_themes_of_the_console_are_unknown(self):
        self.make_theme('Neon', {})
        ps = self.fake_ps5(themes=('Neon',), active='Neon')
        self.ok('PUT', '/api/v1/ps5', {'host': '127.0.0.1', 'port': ps.port})
        real = ps5.Ps5Link.request

        def cut(link, method, path, **kw):
            if path.startswith(broken):
                raise common.Ps5Error('timeout', 'the PS5 did not answer in time')
            return real(link, method, path, **kw)
        for broken in ('/themes', '/theme.js'):
            with mock.patch.object(ps5.Ps5Link, 'request', cut):
                d = self.ok('POST', '/api/v1/ps5/send', {'theme': 'Neon'})
            self.assertEqual((d['ok'], d['reason']), (False, 'timeout'), broken)
            self.assertEqual(ps.installs, [])
        self.assertTrue(self.ok('POST', '/api/v1/ps5/send', {'theme': 'Neon'})['ok'])
        self.assertEqual(len(ps.installs), 1)


if __name__ == '__main__':
    unittest.main()
