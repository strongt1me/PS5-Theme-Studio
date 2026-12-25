"""The home-screen API (/api/v1/ps5/home*, through Home Screen Manager) and the live wallpaper (/api/v1/ps5/live*,
through LiveShell and the payload's /live). The console is always the stand-in of homescreen_standin.py on 127.0.0.1.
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
import server  # noqa: E402
from studiolib import home as home_part  # noqa: E402
from homescreen_standin import HomeScreen, VIDEO_DIR  # noqa: E402
from test_api_v1 import ApiCase, closed_port  # noqa: E402
from test_server import MP4, PNG  # noqa: E402

TILE_KEYS = {'id', 'name', 'kind', 'tab', 'hidden', 'onList', 'recent', 'folder', 'renamed', 'customIcon', 'locked', 'ownName'}
JPG = b'\xff\xd8\xff\xe0\x00\x10JFIF\x00' + bytes(range(256)) * 20        # a picture by its first bytes
VIDEO = b'\x00\x00\x00\x20ftypisom' + bytes(range(256)) * 1200      # about 300 KB


class HomeCase(ApiCase):
    def setUp(self):
        super().setUp()
        self.hh = HomeScreen()
        self.fakes.append(self.hh)
        be = self.httpd.backend
        be.hh_port, be.live_port, be.live_ctl_port = self.hh.hh_port, self.hh.live_port, self.hh.ctl_port
        self.ok('PUT', '/api/v1/ps5', {'host': '127.0.0.1', 'port': 4444})

    def posts(self, path, label='hh'):
        return [h for h in self.hh.hits if h[0] == label and h[1] == 'POST' and h[2].split('?')[0] == path]

    def tile(self, tid):
        return self.hh.find(tid)

    def state(self):
        d = self.ok('GET', '/api/v1/ps5/home')
        self.assertTrue(d['ok'], d)
        return d

    def act(self, path, obj=None, method='POST'):
        d = self.ok(method, '/api/v1/ps5/' + path, obj)
        return d


class State(HomeCase):
    def test_state(self):
        d = self.state()
        self.assertEqual(set(d), {'ok', 'version', 'db', 'arrange', 'tiles', 'folders', 'moved'})
        self.assertEqual((d['version'], d['db'], d['arrange'], d['moved']), ('2.5', {'ok': True, 'error': ''}, {'on': False}, {}))
        by = {t['id']: t for t in d['tiles']}
        self.assertEqual(len(by), len(self.hh.tiles))
        for t in d['tiles']:
            self.assertEqual(set(t), TILE_KEYS)
        self.assertEqual(by['NPXS40071']['kind'], 'system')
        self.assertTrue(by['NPXS40071']['locked'])
        self.assertEqual(by['PPSA77001']['tab'], 'media')
        self.assertTrue(by['PPSA99008']['hidden'] and by['PPSA99008']['onList'])
        self.assertEqual(by['PPSA99360']['folder'], 'HHFD00001')
        self.assertEqual(d['folders'], [{'id': 'HHFD00001', 'name': 'Tools', 'tab': 'games', 'recent': 5, 'count': 1}])

    def test_a_tile_that_opens_something_else_brings_its_own_name(self):
        # Home Screen Manager 2.5: PS Store, PS Plus and Welcome can open something else and are named after that
        store = self.tile('NPXS40047')
        store['name'], store['rd_own'] = 'Trophies', 'PlayStation\x07 Store'
        by = {t['id']: t for t in self.state()['tiles']}
        self.assertEqual((by['NPXS40047']['name'], by['NPXS40047']['ownName']), ('Trophies', 'PlayStation Store'))
        self.assertEqual({t['ownName'] for i, t in by.items() if i != 'NPXS40047'}, {''})

    def test_requests_carry_no_origin(self):
        self.state()
        self.act('home/hide', {'id': 'PPSA09076', 'hidden': True})
        self.assertTrue(self.hh.hits)
        for h in self.hh.hits:
            self.assertNotIn('Origin', h[4])

    def test_odd_entries_are_cleaned_or_dropped(self):
        tiles = [{'id': 'BAD/ID', 'name': 'x'}, 'nonsense', {'id': 'PPSA00001', 'name': 'A\x00B\x1b[31m',
                                                             'tab': 'kitchen', 'hidden': 'yes', 'recent': True},
                 {'id': 'PPSA00002'}, {'id': 'PPSA00002', 'name': 'twice'}]
        self.hh.refuse['/api/list'] = (200, {'ok': True, 'tiles': tiles})
        by = {t['id']: t for t in self.state()['tiles']}
        self.assertEqual(set(by), {'PPSA00001', 'PPSA00002'})
        self.assertEqual(by['PPSA00002']['name'], 'PPSA00002')
        self.assertNotIn('BAD/ID', by)
        self.assertEqual(by['PPSA00001']['name'], 'AB[31m')
        self.assertEqual((by['PPSA00001']['tab'], by['PPSA00001']['hidden'], by['PPSA00001']['recent']), ('none', False, 0))

    def test_unreadable_database(self):
        self.hh.db = {'ok': False, 'error': 'database is locked'}
        d = self.state()
        self.assertEqual(d['db'], {'ok': False, 'error': 'database is locked'})
        self.assertEqual(d['tiles'], [])

    def test_home_screen_manager_not_running(self):
        self.httpd.backend.hh_port = closed_port()
        d = self.ok('GET', '/api/v1/ps5/home')
        self.assertEqual((d['ok'], d['reason'], d['host'], d['port']), (False, 'unreachable', '127.0.0.1', self.httpd.backend.hh_port))
        self.assertTrue(self.ok('GET', '/api/v1/ps5/live')['ok'])        # the live wallpaper does not need it

    def test_something_else_on_the_port(self):
        self.hh.refuse['/api/status'] = (404, b'not found')
        self.assertEqual(self.ok('GET', '/api/v1/ps5/home')['reason'], 'not-homehider')
        self.hh.refuse['/api/status'] = (200, {'hello': 'world'})
        self.assertEqual(self.ok('GET', '/api/v1/ps5/home')['reason'], 'bad-response')
        self.hh.refuse['/api/status'] = (200, {'ok': True, 'version': 3, 'db': {}})
        self.assertEqual(self.ok('GET', '/api/v1/ps5/home')['reason'], 'not-homehider')

    def test_older_versions_without_folders_order_and_tabs(self):
        for p in ('/api/folders', '/api/arrange', '/api/tabs'):
            self.hh.refuse[p] = (404, b'not found')
        d = self.state()
        self.assertEqual((d['folders'], d['arrange'], d['moved']), ([], {'on': False}, {}))
        self.assertGreater(len(d['tiles']), 5)

    def test_no_ps5_saved(self):
        self.ok('PUT', '/api/v1/ps5', {'host': ''})
        self.err('GET', '/api/v1/ps5/home', code='no-ps5')
        self.err('POST', '/api/v1/ps5/home/refresh', {}, code='no-ps5')

    def test_routes_and_methods(self):
        self.err('GET', '/api/v1/ps5/home/hide', status=405)
        self.err('POST', '/api/v1/ps5/home', {}, status=405)
        self.err('GET', '/api/v1/ps5/home/nothing', status=404)
        self.err('GET', '/api/v1/ps5/home/icon/x', status=404)
        self.err('DELETE', '/api/v1/ps5/live/use', status=405)
        self.err('GET', '/api/v1/ps5/live/upload', status=405)

    def test_cross_site_requests_never_reach_the_console(self):
        st, _, _ = self.call('POST', '/api/v1/ps5/home/hide', json.dumps({'id': 'PPSA09076', 'hidden': True}).encode(),
                             {'Content-Type': 'application/json', 'Origin': 'http://evil.example'})
        self.assertEqual(st, 403)
        self.assertEqual(self.hh.hits, [])
        self.assertFalse(self.tile('PPSA09076')['hidden'])


class Tiles(HomeCase):
    def test_hide_and_show(self):
        d = self.act('home/hide', {'id': 'PPSA09076', 'hidden': True})
        self.assertTrue(d['ok'])
        self.assertIn('open and close a game', d['note'])
        self.assertTrue(self.tile('PPSA09076')['hidden'])
        (h,) = self.posts('/api/hide')
        self.assertEqual((h[2], h[3]), ('/api/hide?id=PPSA09076', b''))
        self.act('home/hide', {'id': 'PPSA09076', 'hidden': False})
        self.assertFalse(self.tile('PPSA09076')['hidden'])
        self.assertTrue(self.act('home/unhide-all')['ok'])
        self.assertFalse(self.tile('PPSA99008')['hidden'])

    def test_hide_rejected_by_home_screen_manager(self):
        d = self.act('home/hide', {'id': 'PPSA00000', 'hidden': True})
        self.assertEqual((d['ok'], d['reason'], d['message']), (False, 'rejected', 'No such tile'))

    def test_bad_requests(self):
        self.err('POST', '/api/v1/ps5/home/hide', {'id': 'A/B', 'hidden': True}, code='bad-id')
        self.err('POST', '/api/v1/ps5/home/hide', {'id': 'A?x=1', 'hidden': True}, code='bad-id')
        self.err('POST', '/api/v1/ps5/home/hide', {'id': 'PPSA09076', 'hidden': 'yes'}, code='bad-field')
        self.err('POST', '/api/v1/ps5/home/hide', None, code='bad-json')
        self.err('POST', '/api/v1/ps5/home/tab', {'id': 'PPSA09076', 'to': 'kitchen'}, code='bad-field')
        self.err('POST', '/api/v1/ps5/home/name', {'id': 'PPSA09076', 'name': 'x' * 65}, code='bad-name')
        self.err('POST', '/api/v1/ps5/home/name', {'id': 'PPSA09076', 'name': 'a\nb'}, code='bad-name')
        self.err('POST', '/api/v1/ps5/home/name', {'id': 'PPSA09076', 'name': 5}, code='bad-name')
        self.err('GET', '/api/v1/ps5/home/icon?id=..%2Fx', code='bad-id')
        self.assertEqual(self.hh.hits, [])

    def test_rename_and_back(self):
        name = 'Dave & Co. – Tauchen 🐟 50%'
        d = self.act('home/name', {'id': 'PPSA19115', 'name': '  ' + name + ' '})
        self.assertTrue(d['ok'])
        self.assertEqual((self.tile('PPSA19115')['name'], self.tile('PPSA19115')['renamed']), (name, True))
        (h,) = self.posts('/api/custom/name')
        self.assertEqual(h[2], '/api/custom/name?id=PPSA19115')
        self.assertEqual(h[4]['Content-Type'], 'application/x-www-form-urlencoded')
        self.assertNotIn(b'+', h[3])
        info = self.ok('GET', '/api/v1/ps5/home/tile?id=PPSA19115')
        self.assertEqual(info, {'ok': True, 'id': 'PPSA19115', 'name': name, 'origName': 'DAVE THE DIVER',
                                'renamed': True, 'canRename': True})
        self.act('home/name', {'id': 'PPSA19115', 'name': ''})
        self.assertEqual(self.posts('/api/custom/name')[-1][2], '/api/custom/name?id=PPSA19115&reset=1')
        self.assertEqual((self.tile('PPSA19115')['name'], self.tile('PPSA19115')['renamed']), ('DAVE THE DIVER', False))
        self.assertEqual(self.ok('GET', '/api/v1/ps5/home/tile?id=PPSA19115')['renamed'], False)

    def test_rename_a_tile_that_cannot_be_renamed(self):
        self.assertFalse(self.ok('GET', '/api/v1/ps5/home/tile?id=NPXS40047')['canRename'])
        d = self.act('home/name', {'id': 'NPXS40047', 'name': 'Shop'})
        self.assertEqual((d['ok'], d['reason']), (False, 'rejected'))
        self.assertIn('Home Screen Manager can', d['message'])

    def test_move_to_another_tab_and_back(self):
        self.act('home/tab', {'id': 'PPSA09076', 'to': 'media'})
        d = self.state()
        self.assertEqual({t['id']: t['tab'] for t in d['tiles']}['PPSA09076'], 'media')
        self.assertEqual(d['moved'], {'PPSA09076': 'media'})
        self.act('home/tab', {'id': 'PPSA09076', 'to': 'reset'})
        d = self.state()
        self.assertEqual(({t['id']: t['tab'] for t in d['tiles']}['PPSA09076'], d['moved']), ('games', {}))
        d = self.act('home/tab', {'id': 'NPXS40071', 'to': 'media'})
        self.assertEqual((d['ok'], d['reason']), (False, 'rejected'))

    def test_order(self):
        items = ['PPSA01528', 'HHFD00001', 'PPSA19115', 'PPSA77002', 'PPSA77001']
        self.assertTrue(self.act('home/order', {'items': items}, 'PUT')['ok'])
        self.assertEqual(self.hh.order, items)
        (h,) = self.posts('/api/arrange/save')
        self.assertEqual(h[3], b'items=PPSA01528%2CHHFD00001%2CPPSA19115%2CPPSA77002%2CPPSA77001&pinned=')
        self.assertTrue(self.state()['arrange']['on'])
        self.assertTrue(self.act('home/order', None, 'DELETE')['ok'])
        self.assertFalse(self.state()['arrange']['on'])
        for bad in ([], ['A', 'A'], ['A/B'], 'A,B', [1], ['x'] * 2001):
            self.err('PUT', '/api/v1/ps5/home/order', {'items': bad}, code='bad-order')
        d = self.act('home/order', {'items': ['PPSA00000']}, 'PUT')
        self.assertEqual((d['ok'], d['reason']), (False, 'rejected'))

    def test_refresh(self):
        self.assertTrue(self.act('home/refresh')['ok'])
        self.assertEqual(self.hh.reloads, 1)

    def test_icon(self):
        st, hdr, data = self.call('GET', '/api/v1/ps5/home/icon?id=PPSA19115')
        self.assertEqual((st, hdr['content-type'], hdr['x-content-type-options']), (200, 'image/png', 'nosniff'))
        self.assertTrue(data.startswith(b'\x89PNG'))
        self.err('GET', '/api/v1/ps5/home/icon?id=PPSA00000', status=404, code='not-found')
        self.httpd.backend.hh_port = closed_port()
        self.err('GET', '/api/v1/ps5/home/icon?id=PPSA19115', status=502, code='ps5-unreachable')


class Live(HomeCase):
    def live(self):
        d = self.ok('GET', '/api/v1/ps5/live')
        self.assertTrue(d['ok'], d)
        return d

    def gets(self, path):
        return [h[2] for h in self.hh.hits if h[0] == 'live' and h[1] == 'GET' and h[2].split('?')[0] == path]

    def test_state(self):
        d = self.live()
        self.assertEqual(set(d), {'ok', 'enabled', 'running', 'stopping', 'starting', 'failed', 'version', 'port',
                                  'current', 'status', 'videos'})
        self.assertEqual((d['enabled'], d['running'], d['stopping'], d['version'], d['port'], d['videos']),
                         (False, False, False, '1.7.0', self.hh.live_port, []))
        self.hh.live_on()
        d = self.live()
        self.assertEqual((d['enabled'], d['running']), (True, True))
        self.assertEqual([v['internal'] for v in d['videos']], [True, True, False])
        self.assertEqual(set(d['videos'][0]), {'path', 'name', 'res', 'snd', 'where', 'why', 'internal'})

    def test_power_use_and_delete(self):
        self.assertEqual(self.act('live/power', {'on': True}), {'ok': True})
        self.assertEqual([h[2] for h in self.hh.hits if h[0] == 'ctl' and h[1] == 'POST'], ['/live/power?on=1'])
        d = self.live()
        self.assertEqual((d['enabled'], d['running']), (True, False))       # LiveShell is still starting
        while not self.live()['running']:
            pass
        path = VIDEO_DIR + 'neon-city.mp4'
        self.assertEqual(self.act('live/use', {'path': path}), {'ok': True})
        self.assertEqual(self.live()['current'], path)
        self.assertEqual(self.gets('/api/select'), ['/api/select?i=1'])       # LiveShell names a video by its place
        self.assertEqual(self.act('live/delete', {'path': path}), {'ok': True})
        self.assertEqual(self.gets('/api/delete'), ['/api/delete?i=1'])
        self.assertNotIn(path, [v['path'] for v in self.live()['videos']])
        self.err('POST', '/api/v1/ps5/live/delete', {'path': '/mnt/usb0/liveshell/aurora.mp4'}, code='not-internal')
        self.err('POST', '/api/v1/ps5/live/use', {'path': VIDEO_DIR + 'nothing.mp4'}, status=404, code='not-found')
        self.act('live/power', {'on': False})
        d = self.live()
        self.assertEqual((d['enabled'], d['running'], d['videos']), (False, False, []))

    def test_turning_off_takes_only_the_video_away(self):
        # as on a PS5: LiveShell keeps running and follows a moment later; nothing restarts the home screen
        be = self.httpd.backend
        self.hh.live_on()
        self.assertEqual(self.act('live/power', {'on': False}), {'ok': True})
        states = [self.live() for _ in range(3)]
        self.assertEqual([(d['enabled'], d['running'], d['stopping'], d['videos']) for d in states],
                         [(False, False, True, []), (False, False, False, []), (False, False, False, [])])
        self.assertEqual(states[0]['version'], '1.7.0')
        self.assertIsNone(be.live_want)
        self.assertTrue(self.hh.live['running'])                    # LiveShell still answers, without a video
        self.assertEqual(self.gets('/api/shutdown'), [])            # that one would restart the home screen
        # on again: nothing has to start, the video is back a moment later
        self.assertEqual(self.act('live/power', {'on': True}), {'ok': True})
        states = [self.live() for _ in range(2)]
        self.assertEqual([(d['enabled'], d['running'], d['stopping'], len(d['videos'])) for d in states],
                         [(True, False, False, 0), (True, True, False, 3)])
        self.assertIsNone(be.live_want)
        self.assertEqual([h[2] for h in self.hh.hits if h[0] == 'ctl' and h[1] == 'POST'],
                         ['/live/power?on=0', '/live/power?on=1'])

    def test_a_console_that_does_not_follow_is_believed_after_a_while(self):
        be = self.httpd.backend
        self.hh.live_on()
        self.act('live/power', {'on': False})
        with self.hh.lock:
            self.hh.live['want'] = None                             # LiveShell never hears of it
        self.assertEqual(self.live()['stopping'], True)
        self.assertEqual(self.live()['stopping'], True)
        be.live_want['at'] -= home_part.LIVE_TURN_S + 1
        d = self.live()
        self.assertEqual((d['enabled'], d['running'], d['stopping'], len(d['videos'])), (True, True, False, 3))
        self.assertIsNone(be.live_want)
        # the other way round: turned on, and LiveShell keeps the video off
        with self.hh.lock:
            self.hh.live['shown'] = False
        self.act('live/power', {'on': True})
        with self.hh.lock:
            self.hh.live['want'] = None
        d = self.live()
        self.assertEqual((d['enabled'], d['running'], d['stopping']), (True, False, False))
        be.live_want['at'] -= home_part.LIVE_TURN_S + 1
        d = self.live()
        self.assertEqual((d['enabled'], d['running'], d['stopping'], d['videos']), (False, False, False, []))

    def test_turned_off_in_liveshell_itself(self):
        # its own page has a switch too: the payload's switch stays on, the video is off
        self.hh.live_on()
        with self.hh.lock:
            self.hh.live['shown'] = False
        d = self.live()
        self.assertEqual((d['enabled'], d['running'], d['stopping'], d['videos']), (False, False, False, []))
        # no video is chosen behind an "off" (LiveShell turns itself on when one is chosen)
        d = self.act('live/use', {'path': VIDEO_DIR + 'neon-city.mp4'})
        self.assertEqual((d['ok'], d['reason'], d['port']), (False, 'rejected', self.hh.live_port))
        self.assertEqual(self.gets('/api/select'), [])
        self.act('live/power', {'on': True})
        self.live()
        d = self.live()
        self.assertEqual((d['enabled'], d['running'], len(d['videos'])), (True, True, 3))

    def test_turned_off_and_the_ps5_restarted(self):
        # LiveShell is gone with the restart and is not started again; turned on, it comes up with the video
        self.hh.live_on()
        self.act('live/power', {'on': False})
        self.live()
        self.live()
        self.hh.restart()
        d = self.live()
        self.assertEqual((d['enabled'], d['running'], d['stopping']), (False, False, False))
        self.assertFalse(self.hh.live['running'])
        self.act('live/power', {'on': True})
        d = self.live()
        self.assertEqual((d['enabled'], d['running']), (True, False))       # LiveShell is starting
        while not self.live()['running']:
            pass
        self.assertEqual(len(self.live()['videos']), 3)
        # turned off before LiveShell was there: nothing to wait for
        self.hh.restart()
        with self.hh.lock:
            self.hh.live['enabled'] = False
        self.act('live/power', {'on': False})
        d = self.live()
        self.assertEqual((d['enabled'], d['running'], d['stopping']), (False, False, False))
        self.assertIsNone(self.httpd.backend.live_want)

    def test_use_while_liveshell_is_not_running(self):
        d = self.act('live/use', {'path': VIDEO_DIR + 'neon-city.mp4'})
        self.assertEqual((d['ok'], d['reason'], d['port']), (False, 'rejected', self.hh.live_port))
        self.assertEqual(self.gets('/api/select'), [])

    def test_liveshell_started_by_hand_counts_as_on(self):
        with self.hh.lock:
            self.hh.live.update(running=True, shown=True)       # LiveShell plays, the payload's switch is off
        d = self.live()
        self.assertEqual((d['enabled'], d['running'], len(d['videos'])), (True, True, 3))

    def test_an_older_payload(self):
        self.hh.refuse['/live'] = (404, b'Not Found')
        d = self.ok('GET', '/api/v1/ps5/live')
        self.assertEqual((d['ok'], d['reason'], d['port']), (False, 'old-payload', self.hh.ctl_port))
        self.hh.refuse['/live/power'] = (404, b'Not Found')
        d = self.act('live/power', {'on': True})
        self.assertEqual((d['ok'], d['reason']), (False, 'old-payload'))

    def test_the_payload_is_not_there(self):
        self.httpd.backend.live_ctl_port = closed_port()
        d = self.ok('GET', '/api/v1/ps5/live')
        self.assertEqual((d['ok'], d['reason'], d['port']), (False, 'unreachable', self.httpd.backend.live_ctl_port))
        self.hh.refuse['/live'] = (200, {'ok': True, 'on': 'yes'})
        self.httpd.backend.live_ctl_port = self.hh.ctl_port
        self.assertEqual(self.ok('GET', '/api/v1/ps5/live')['reason'], 'bad-response')

    def test_bad_requests(self):
        self.hh.live_on()
        for p in ('../etc/passwd', '/data/../etc', 'x', '', '/a\x00b', 7):
            self.err('POST', '/api/v1/ps5/live/use', {'path': p}, code='bad-path')
        self.err('POST', '/api/v1/ps5/live/power', {'on': 1}, code='bad-field')
        self.err('GET', '/api/v1/ps5/live/thumb?path=..%2F..', code='bad-path')
        self.assertEqual(self.gets('/api/select') + self.gets('/api/delete') + self.gets('/thumb'), [])
        self.assertEqual([h for h in self.hh.hits if h[0] == 'ctl'], [])

    def test_thumb(self):
        self.err('GET', '/api/v1/ps5/live/thumb?path=' + VIDEO_DIR + 'ocean-waves.mp4', status=404, code='not-found')
        self.hh.live_on()
        st, hdr, data = self.call('GET', '/api/v1/ps5/live/thumb?path=' + VIDEO_DIR + 'neon-city.mp4')
        self.assertEqual((st, hdr['content-type']), (200, 'image/png'))
        self.assertEqual(self.gets('/thumb'), ['/thumb?i=1'])
        self.err('GET', '/api/v1/ps5/live/thumb?path=/mnt/usb0/liveshell/aurora.mp4', status=404, code='not-found')

    def phases(self, n):
        return [(d['running'], d['starting'], d['failed']) for d in (self.live() for _ in range(n))]

    def test_starting_until_the_video_plays(self):
        """LiveShell answers a few seconds before its video is on the home screen."""
        with self.hh.lock:
            self.hh.live['current'] = VIDEO_DIR + 'neon-city.mp4'
        self.act('live/power', {'on': True})
        self.assertEqual(self.phases(4), [(False, False, False), (True, True, False), (True, True, False),
                                          (True, False, False)])
        self.assertEqual(self.live()['status'], 'playing ' + VIDEO_DIR + 'neon-city.mp4')

    def test_nothing_is_starting_without_a_video(self):
        self.act('live/power', {'on': True})
        self.assertEqual(self.phases(4)[-1], (True, False, False))

    def test_what_liveshell_says_about_its_video(self):
        self.hh.live_on()
        with self.hh.lock:
            self.hh.live['current'] = VIDEO_DIR + 'neon-city.mp4'
        for status, want in (('playing /x.mp4', (True, False, False)), ('stopped', (True, False, False)),
                             ('failed notfound', (True, False, True)), ('failed 3', (True, False, True))):
            with self.hh.lock:
                self.hh.live['status'] = status
            self.assertEqual(self.phases(1), [want], status)
        # "stopped" right after a video was asked for here: it is on its way, for some seconds at most
        be = self.httpd.backend
        self.act('live/use', {'path': VIDEO_DIR + 'neon-city.mp4'})
        with self.hh.lock:
            self.hh.live['status'] = 'stopped'
        self.assertEqual(self.phases(1), [(True, True, False)])
        be.live_show -= home_part.LIVE_SHOW_S + 1
        self.assertEqual(self.phases(1), [(True, False, False)])

    def test_the_video_before_is_not_the_new_one(self):
        """Right after another video was chosen, LiveShell still plays the one before (named by its other folder)."""
        self.hh.live_on()
        be, folder = self.httpd.backend, '/system_ex/vsh_asset/wallpaper/'
        self.act('live/use', {'path': VIDEO_DIR + 'neon-city.mp4'})
        for name, want in (('ocean-waves.mp4', True), ('neon-city.mp4', False)):
            with self.hh.lock:
                self.hh.live['status'] = 'playing ' + folder + name
            self.assertEqual(self.phases(1), [(True, want, False)], name)
        with self.hh.lock:
            self.hh.live['status'] = 'playing ' + folder + 'ocean-waves.mp4'
        be.live_show -= home_part.LIVE_SHOW_S + 1           # a name that never fits is no reason to wait for ever
        self.assertEqual(self.phases(1), [(True, False, False)])

    def still(self, name, data, ctype='image/jpeg'):
        st, hdr, body = self.call('POST', '/api/v1/ps5/live/thumb?name=' + urllib.parse.quote(name, safe=''), data,
                                  {'Content-Type': ctype})
        return st, json.loads(body)

    def test_picture_of_an_upload(self):
        self.hh.live_on()
        self.assertEqual(self.upload('clip.mp4', VIDEO)[0], 200)
        path = VIDEO_DIR + 'clip.mp4'
        self.err('GET', '/api/v1/ps5/live/thumb?path=' + path, status=404, code='not-found')
        self.assertEqual(self.still('clip.mp4', JPG), (200, {'ok': True}))
        (h,) = self.posts('/thumb', 'live')
        self.assertEqual((h[2], h[3], h[4]['Content-Type']), ('/thumb?i=3', JPG, 'image/jpeg'))
        self.assertEqual(self.hh.stills, {path: JPG})
        st, hdr, data = self.call('GET', '/api/v1/ps5/live/thumb?path=' + path)
        self.assertEqual((st, hdr['content-type'], data), (200, 'image/jpeg', JPG))

    def test_picture_refused(self):
        self.hh.live_on()
        for name, data, code, status in (('neon-city.mp4', JPG[:2000], 'bad-image', 400),
                                         ('neon-city.mp4', b'<svg ' + b'x' * 5000, 'bad-image', 400),
                                         ('neon-city.mp4', JPG + b'x' * (2 << 20), 'too-large', 413),
                                         ('../neon-city.mp4', JPG, 'bad-name', 400),
                                         ('aurora.mp4', JPG, 'not-found', 404),          # on a USB drive
                                         ('nothing.mp4', JPG, 'not-found', 404)):
            st, d = self.still(name, data)
            self.assertEqual((st, d['code']), (status, code), name)
        self.assertEqual(self.posts('/thumb', 'live'), [])
        self.hh.refuse['/thumb'] = (200, {'ok': False, 'error': 'cannot write the thumbnail'})
        st, d = self.still('neon-city.mp4', JPG)
        self.assertEqual((st, d['ok'], d['reason'], d['port']), (200, False, 'rejected', self.hh.live_port))
        self.err('PUT', '/api/v1/ps5/live/thumb', status=405)

    def upload(self, name, data, headers=None):
        st, hdr, body = self.call('POST', '/api/v1/ps5/live/upload?name=' + urllib.parse.quote(name, safe='/%'), data,
                                  headers or {'Content-Type': 'video/mp4'})
        return st, json.loads(body)

    def test_upload(self):
        self.hh.live_on()
        st, d = self.upload('my-clip_2.MP4', VIDEO)
        self.assertEqual((st, d), (200, {'ok': True, 'name': 'my-clip_2.MP4', 'bytes': len(VIDEO)}))
        self.assertEqual(self.hh.uploads['my-clip_2.MP4'], VIDEO)
        (h,) = self.posts('/api/upload', 'live')
        self.assertEqual((h[2], h[4]['Content-Length']), ('/api/upload?name=my-clip_2.MP4', str(len(VIDEO))))
        self.assertIn(VIDEO_DIR + 'my-clip_2.MP4', [v['path'] for v in self.live()['videos']])
        st, d = self.upload('tiny.mp4', MP4)
        self.assertEqual((st, self.hh.uploads['tiny.mp4']), (200, MP4))

    def test_upload_refused(self):
        self.hh.live_on()
        for name in ('a b.mp4', '.hidden.mp4', 'clip.mov', 'x/..%2Fy.mp4', '%2Fetc.mp4', 'c' * 120 + '.mp4'):
            st, d = self.upload(name, VIDEO)
            self.assertEqual((st, d['code']), (400, 'bad-name'), name)
        st, d = self.upload('pic.mp4', PNG + b'\x00' * 100000)
        self.assertEqual((st, d['code']), (400, 'bad-video'))
        st, d = self.upload('none.mp4', b'')
        self.assertEqual((st, d['code']), (400, 'empty'))
        with mock.patch.object(home_part, 'MAX_LIVE_VIDEO', 1000):
            st, d = self.upload('big.mp4', VIDEO)
        self.assertEqual((st, d['code']), (413, 'too-large'))
        self.assertEqual(self.posts('/api/upload', 'live'), [])
        self.assertTrue(self.state()['ok'])          # the server still answers

    def test_upload_without_home_screen_manager(self):
        self.hh.live_on()
        self.httpd.backend.hh_port = closed_port()
        st, d = self.upload('clip.mp4', VIDEO)
        self.assertEqual((st, d['ok']), (200, True))
        self.assertIn('clip.mp4', self.hh.uploads)

    def test_upload_when_liveshell_is_not_there(self):
        self.httpd.backend.live_port = closed_port()
        st, d = self.upload('clip.mp4', VIDEO)
        self.assertEqual((st, d['ok'], d['reason'], d['port']), (200, False, 'unreachable', self.httpd.backend.live_port))
        self.assertEqual(self.ok('GET', '/api/v1/ps5/live')['ok'], True)     # the body was read away


if __name__ == '__main__':
    unittest.main()
