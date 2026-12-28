"""The start-up sound API (/api/v1/ps5/bootsound*, through Home Screen Manager). The console is always the stand-in of
homescreen_standin.py on 127.0.0.1; what Home Screen Manager itself does with the files is checked by its own tests
(the group "start-up sounds" that build/homescreen_patches/studio-boot-sound.patch adds to its tests/test_host.py).
"""
import json
import os
import sys
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'app'))
sys.path.insert(0, HERE)
from studiolib import bootsound as boot_part  # noqa: E402
from homescreen_standin import BOOT_FILES, wav  # noqa: E402
from test_api_v1 import closed_port  # noqa: E402
from test_home import HomeCase  # noqa: E402
from test_server import PNG  # noqa: E402

SOUND_KEYS = {'file', 'available', 'usable', 'why', 'whyCode', 'custom', 'changed', 'broken', 'backup', 'seconds', 'rate', 'channels',
              'kbps', 'bytes', 'name', 'soundSeconds', 'cut', 'volumeDb', 'levelDb'}
STATE_KEYS = {'ok', 'version', 'experimental', 'volMin', 'volMax', 'minSeconds', 'maxUpload', 'sounds'}
WAV3 = wav(3)
MP3 = b'ID3\x04\x00\x00\x00\x00\x00\x00' + b'\xff\xfb\x90\x00' + bytes(400)
BASE = '/api/v1/ps5/bootsound'


class BootCase(HomeCase):
    def boot(self):
        d = self.ok('GET', BASE)
        self.assertTrue(d['ok'], d)
        return d

    def send(self, which, data, name='jingle.wav', volume=None, query=None):
        q = query if query is not None else 'which=%s&name=%s' % (which, urllib.parse.quote(name, safe=''))
        if volume is not None:
            q += '&volume=%s' % volume
        st, hdr, body = self.call('POST', BASE + '/upload?' + q, data, {'Content-Type': 'application/octet-stream'})
        return st, json.loads(body)

    def job(self, n):
        return self.ok('GET', BASE + '/job?job=%d' % n)

    def finish(self, n):
        """Polls a job to its end: (its result, the steps and fractions seen on the way)."""
        seen = []
        for _ in range(20):
            d = self.job(n)
            self.assertTrue(d['ok'], d)
            seen.append((d['step'], d['fraction']))
            if d['done']:
                return d['result'], seen
        self.fail('the job never ended: %r' % seen)

    def set(self, which, data=WAV3, **kw):
        st, d = self.send(which, data, **kw)
        self.assertEqual((st, d['ok']), (200, True), d)
        return self.finish(d['job'])[0]

    def boot_posts(self):
        return [h[2] for h in self.hh.hits if h[0] == 'hh' and h[1] == 'POST' and '/api/bootsound/' in h[2]]


class State(BootCase):
    def test_state(self):
        d = self.boot()
        self.assertEqual(set(d), STATE_KEYS)
        self.assertEqual((d['version'], d['experimental'], d['volMin'], d['volMax'], d['minSeconds'], d['maxUpload']),
                         ('2.5', True, -12, 12, 0.5, 32 << 20))
        self.assertEqual(set(d['sounds']), {'cold', 'warm'})
        for key, (name, size, seconds) in BOOT_FILES.items():
            s = d['sounds'][key]
            self.assertEqual(set(s), SOUND_KEYS)
            self.assertEqual((s['file'], s['bytes'], s['seconds'], s['rate'], s['channels'], s['kbps']), (name, size, seconds, 48000, 6, 300))
            self.assertEqual((s['available'], s['usable'], s['custom'], s['changed'], s['backup'], s['name'], s['why'], s['whyCode']),
                             (True, True, False, False, 'none', '', '', ''))

    def test_only_the_two_sounds_reach_the_page(self):
        # whatever a console says: nothing but cold and warm, and only plain values
        real = self.hh.boot_state

        def odd():
            st = real()
            st['sounds']['initial'] = dict(st['sounds']['cold'], file='sfx_initialboot.at9')
            st['sounds']['cold'].update(name='my\x07 sound\n', why='x' * 900, why_code='<b>', backup='maybe', seconds='9',
                                        bytes=-5, level_db=float('inf'), rate=True)
            st['vol_max'], st['max_upload'] = 99, 1 << 40
            return st
        self.hh.boot_state = odd
        d = self.boot()
        self.assertEqual(set(d['sounds']), {'cold', 'warm'})
        c = d['sounds']['cold']
        self.assertEqual((c['name'], len(c['why']), c['whyCode'], c['backup'], c['seconds'], c['bytes'], c['levelDb'], c['rate']),
                         ('my sound', 400, '', 'none', 0, 0, 0, 0))
        self.assertEqual((d['volMax'], d['maxUpload']), (12, 32 << 20))

    def test_a_console_file_that_is_left_alone(self):
        self.hh.boot['warm'].update(usable=False, why='The console\'s sound file loops, so it is left alone.', why_code='loops')
        self.hh.boot['cold'].update(available=False, usable=False, why='This console has no sfx_coldboot.at9.', why_code='no-file')
        s = self.boot()['sounds']
        self.assertEqual((s['warm']['usable'], s['warm']['whyCode'], s['warm']['seconds'], s['warm']['bytes']), (False, 'loops', 0, 0))
        self.assertEqual((s['cold']['available'], s['cold']['whyCode']), (False, 'no-file'))

    def test_an_older_home_screen_manager(self):
        self.hh.boot_api = False
        d = self.ok('GET', BASE)
        self.assertEqual((d['ok'], d['reason'], d['code'], d['port']), (False, 'no-bootsound', '', self.hh.hh_port))
        self.assertTrue(self.state()['ok'])          # its home screen part works as before

    def test_no_home_screen_manager(self):
        self.httpd.backend.hh_port = closed_port()
        d = self.ok('GET', BASE)
        self.assertEqual((d['ok'], d['reason'], d['port']), (False, 'unreachable', self.httpd.backend.hh_port))

    def test_something_else_on_the_port(self):
        self.hh.refuse['/api/status'] = (200, {'hello': 'world'})
        self.assertEqual(self.ok('GET', BASE)['reason'], 'bad-response')
        self.hh.refuse['/api/status'] = (200, {'ok': True, 'name': 'other'})
        self.assertEqual(self.ok('GET', BASE)['reason'], 'not-homehider')
        del self.hh.refuse['/api/status']
        self.hh.refuse['/api/bootsound'] = (200, {'ok': True, 'sounds': {'cold': {}}})
        self.assertEqual(self.ok('GET', BASE)['reason'], 'bad-response')

    def test_no_console_saved(self):
        self.ok('PUT', '/api/v1/ps5', {'host': '', 'port': 4444})
        self.err('GET', BASE, code='no-ps5')

    def test_routes(self):
        self.err('POST', BASE, {}, status=405)
        self.err('GET', BASE + '/upload', status=405)
        self.err('GET', BASE + '/reset', status=405)
        self.err('GET', BASE + '/cancel', status=405)
        self.err('POST', BASE + '/job', {}, status=405)
        self.err('GET', BASE + '/nothing', status=404)
        self.err('GET', BASE + '/job/1', status=404)
        self.assertEqual(self.boot_posts(), [])


class Change(BootCase):
    def test_a_sound_of_your_own(self):
        st, d = self.send('cold', WAV3, name='Mein Ton ä.wav', volume='-3.5')
        self.assertEqual((st, d), (200, {'ok': True, 'job': 1, 'which': 'cold'}))
        (h,) = [x for x in self.hh.hits if x[2].startswith('/api/bootsound/prepare')]
        self.assertEqual(h[2], '/api/bootsound/prepare?which=cold&volume=-3.5&name=Mein%20Ton%20%C3%A4.wav')
        self.assertEqual((h[3], h[4]['Content-Length']), (WAV3, str(len(WAV3))))
        self.assertNotIn('Origin', h[4])
        result, seen = self.finish(d['job'])
        self.assertEqual(result, {'ok': True, 'which': 'cold'})
        self.assertEqual([s for s, _ in seen], ['fit', 'convert', 'save', 'write'])
        self.assertEqual(seen[-1][1], 1.0)
        self.assertTrue(all(a[1] <= b[1] for a, b in zip(seen, seen[1:])), seen)
        s = self.boot()['sounds']
        self.assertEqual((s['cold']['custom'], s['cold']['backup'], s['cold']['name'], s['cold']['soundSeconds'], s['cold']['cut'],
                          s['cold']['volumeDb']), (True, 'ok', 'Mein Ton ä.wav', 3.0, False, -3.5))
        self.assertEqual(s['cold']['bytes'], BOOT_FILES['cold'][1])           # the file keeps the console's own size
        self.assertFalse(s['warm']['custom'])
        self.assertEqual(self.hh.boot_written, [('cold', 'Mein Ton ä.wav')])

    def test_the_wake_up_sound_and_an_mp3(self):
        self.assertEqual(self.set('warm', MP3, name='wake.mp3'), {'ok': True, 'which': 'warm'})
        s = self.boot()['sounds']
        self.assertEqual((s['warm']['custom'], s['warm']['name'], s['cold']['custom']), (True, 'wake.mp3', False))

    def test_a_longer_sound_is_cut(self):
        self.set('warm', wav(7), name='long.wav')
        w = self.boot()['sounds']['warm']
        self.assertEqual((w['cut'], w['soundSeconds'], w['seconds']), (True, 7.0, BOOT_FILES['warm'][2]))

    def test_what_the_job_refuses(self):
        for data, code in ((wav(0.2), 'too-short'), (wav(2, level=0), 'silent')):
            st, d = self.send('cold', data)
            self.assertEqual((st, d['ok']), (200, True))
            result, _ = self.finish(d['job'])
            self.assertEqual((result['ok'], result['cancelled'], result['code']), (False, False, code))
            self.assertTrue(result['message'])
        self.assertEqual(self.hh.boot_written, [])
        self.assertFalse(self.boot()['sounds']['cold']['custom'])

    def test_every_failure_of_the_console_keeps_its_word(self):
        # the short words Home Screen Manager ends a job with reach the page as they are
        for code in sorted(boot_part.BOOT_CODES - {'cancelled', 'bad-which'}):
            self.hh.boot_fail = code
            result = self.set('cold')
            self.assertEqual((result['ok'], result['code'], result['cancelled']), (False, code, False), code)
        self.hh.boot_fail = 'something-new <script>'
        result = self.set('cold')
        self.assertEqual((result['ok'], result['code']), (False, 'failed'))
        self.assertEqual(self.hh.boot_written, [])

    def test_a_console_file_that_is_left_alone(self):
        self.hh.boot['cold'].update(usable=False, why='The console\'s sound file loops, so it is left alone.', why_code='loops')
        result = self.set('cold')
        self.assertEqual((result['code'], result['message']), ('bad-original', 'The console\'s sound file loops, so it is left alone.'))
        self.assertEqual(self.hh.boot_written, [])

    def test_a_damaged_copy_stops_everything(self):
        self.set('cold')
        self.hh.boot['cold']['backup'] = 'damaged'
        self.assertEqual(self.set('cold', name='second.wav')['code'], 'backup-damaged')
        d = self.ok('POST', BASE + '/reset', {'which': 'cold'})
        self.assertEqual((d['ok'], d['reason'], d['code']), (False, 'rejected', 'backup-damaged'))
        c = self.boot()['sounds']['cold']
        self.assertEqual((c['custom'], c['name'], c['backup']), (True, 'jingle.wav', 'damaged'))

    def test_cancel(self):
        st, d = self.send('cold', WAV3)
        self.assertFalse(self.job(d['job'])['done'])
        self.assertEqual(self.ok('POST', BASE + '/cancel'), {'ok': True})
        result, _ = self.finish(d['job'])
        self.assertEqual((result['ok'], result['cancelled'], result['code']), (False, True, 'cancelled'))
        self.assertEqual(self.hh.boot_written, [])
        self.assertFalse(self.boot()['sounds']['cold']['custom'])

    def test_one_job_at_a_time(self):
        st, d = self.send('cold', WAV3)
        st, d2 = self.send('warm', WAV3)
        self.assertEqual((st, d2['ok'], d2['reason'], d2['code'], d2['port']), (200, False, 'rejected', 'busy', self.hh.hh_port))
        r = self.ok('POST', BASE + '/reset', {'which': 'cold'})
        self.assertEqual((r['ok'], r['code']), (False, 'busy'))
        self.assertEqual(self.finish(d['job'])[0], {'ok': True, 'which': 'cold'})
        self.assertEqual(self.hh.boot_written, [('cold', 'jingle.wav')])

    def test_a_job_the_console_forgot(self):
        d = self.job(7)
        self.assertEqual((d['ok'], d['reason'], d['code']), (False, 'rejected', 'no-job'))
        for bad in ('', '0', '-1', 'x', '1.5', '1' * 10, '%C2%B2'):
            self.err('GET', BASE + '/job?job=' + bad, code='bad-job')

    def test_reset(self):
        self.set('cold')
        self.set('warm')
        d = self.ok('POST', BASE + '/reset', {'which': 'cold'})
        self.assertEqual(set(d), (STATE_KEYS - {'version'}) | {'which', 'note', 'noteCode'})
        self.assertEqual((d['ok'], d['which'], d['note'], d['noteCode']), (True, 'cold', '', ''))
        self.assertEqual((d['sounds']['cold']['custom'], d['sounds']['cold']['backup'], d['sounds']['warm']['custom']), (False, 'none', True))
        self.assertEqual(self.boot_posts()[-1], '/api/bootsound/reset?which=cold')
        d = self.ok('POST', BASE + '/reset', {'which': 'cold'})
        self.assertEqual((d['ok'], d['noteCode']), (True, 'none'))
        self.assertTrue(d['note'])

    def test_reset_after_a_firmware_update(self):
        self.set('cold')
        self.hh.boot['cold']['changed'] = True
        d = self.ok('POST', BASE + '/reset', {'which': 'cold'})
        self.assertEqual((d['ok'], d['noteCode'], d['sounds']['cold']['custom']), (True, 'changed', False))

    def test_a_write_that_did_not_read_back(self):
        # Home Screen Manager then says "broken": putting back writes its saved copy over whatever is there
        self.set('cold')
        self.hh.boot['cold']['broken'] = True
        c = self.boot()['sounds']['cold']
        self.assertEqual((c['custom'], c['broken'], c['backup']), (True, True, 'ok'))
        d = self.ok('POST', BASE + '/reset', {'which': 'cold'})
        self.assertEqual((d['ok'], d['noteCode'], d['sounds']['cold']['custom'], d['sounds']['cold']['broken']), (True, '', False, False))

    def test_reset_refused(self):
        for body in ({}, {'which': 'initial'}, {'which': 'transition'}, {'which': '../bgm_home'}, {'which': ['cold']}, {'which': ''}):
            self.err('POST', BASE + '/reset', body, code='bad-which')
        self.err('POST', BASE + '/reset', status=400, code='bad-json')
        self.assertEqual(self.boot_posts(), [])


class Upload(BootCase):
    def test_only_the_two_sounds(self):
        # sfx_initialboot.at9, sfx_transition.at9 and the home music are out of reach: nothing is passed on
        for which in ('initial', 'transition', 'bgm_home', '../bgm_home', 'cold/../x', '', 'COLD'):
            st, d = self.send(which, WAV3)
            self.assertEqual((st, d['code']), (400, 'bad-which'), which)
        st, d = self.send('', WAV3, query='name=x.wav')
        self.assertEqual((st, d['code']), (400, 'bad-which'))
        self.assertEqual(self.boot_posts(), [])

    def test_refused_before_anything_is_sent(self):
        for data, code, status in ((b'', 'empty', 400), (PNG + bytes(5000), 'bad-sound', 400), (b'RIFF' + bytes(60), 'bad-sound', 400),
                                   (b'\x00\x00\x00\x20ftypisom' + bytes(5000), 'bad-sound', 400)):
            st, d = self.send('cold', data)
            self.assertEqual((st, d['code']), (status, code))
        for volume in ('13', '-12.5', 'nan', 'inf', 'loud', '1e9'):
            st, d = self.send('cold', WAV3, volume=volume)
            self.assertEqual((st, d['code']), (400, 'bad-volume'), volume)
        with mock.patch.object(boot_part, 'MAX_BOOT_SOUND', 1000):
            st, d = self.send('cold', WAV3)
        self.assertEqual((st, d['code']), (413, 'too-large'))
        self.assertEqual(self.boot_posts(), [])
        self.assertTrue(self.boot()['ok'])           # the server still answers

    def test_the_name_that_is_shown(self):
        self.set('cold', name='a\x00b\nc' + 'x' * 300 + '.wav')
        name = self.boot()['sounds']['cold']['name']
        self.assertEqual((name[:3], len(name)), ('abc', 100))
        self.set('warm', query='which=warm')
        self.assertEqual(self.boot()['sounds']['warm']['name'], 'sound')

    def test_volume_limits(self):
        for volume, want in (('12', 12), ('-12', -12), ('0', 0), ('', 0)):
            self.set('cold', volume=volume)
            self.assertEqual(self.boot()['sounds']['cold']['volumeDb'], want)

    def test_without_home_screen_manager(self):
        self.httpd.backend.hh_port = closed_port()
        st, d = self.send('cold', WAV3)
        self.assertEqual((st, d['ok'], d['reason'], d['port']), (200, False, 'unreachable', self.httpd.backend.hh_port))
        self.assertEqual(self.ok('GET', '/api/v1/ps5')['host'], '127.0.0.1')      # the body was read away

    def test_an_older_home_screen_manager(self):
        self.hh.boot_api = False
        st, d = self.send('cold', WAV3)
        self.assertEqual((st, d['ok'], d['reason']), (200, False, 'no-bootsound'))
        d = self.ok('POST', BASE + '/reset', {'which': 'cold'})
        self.assertEqual((d['ok'], d['reason']), (False, 'no-bootsound'))

    def test_an_answer_that_is_none(self):
        self.hh.refuse['/api/bootsound/prepare'] = (200, {'ok': True, 'job': 'soon'})
        st, d = self.send('cold', WAV3)
        self.assertEqual((st, d['ok'], d['reason']), (200, False, 'bad-response'))
        self.hh.refuse['/api/bootsound/prepare'] = (413, {'ok': False, 'error': 'too big'})
        st, d = self.send('cold', WAV3)
        self.assertEqual((d['reason'], d['code'], d['message']), ('rejected', 'too-large', 'too big'))


if __name__ == '__main__':
    unittest.main()
