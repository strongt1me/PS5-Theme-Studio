"""A stand-in for Home Screen Manager (its HTTP API, v2.5, with the Studio's start-up sound routes), for LiveShell
(its HTTP API, v1.7.0) and for the two live-wallpaper routes of the PS5 Theme Studio payload (GET /live,
POST /live/power), for tests and for trying the Studio without a console. Only the answers are imitated; none of
Home Screen Manager's or LiveShell's code is used, and the start-up sounds are numbers only: no sound file is in here.

    python homescreen_standin.py [--hh-port 9797] [--live-port 9050] [--ctl-port 4445]
"""
import argparse
import http.server
import json
import struct
import threading
import urllib.parse
import zlib

# how often a server thread looks whether it is to stop: shutdown() waits up to this long (0.5 s by default,
# which made every test with three servers 1.5 s slower)
POLL = 0.05
VIDEO_DIR = '/data/LiveShell/video/'
# the start-up sounds as a PS5 (firmware 12.00) has them: file, bytes, seconds (ATRAC9, 48 kHz, 6 channels, 300 kbit/s)
BOOT_FILES = {'cold': ('sfx_coldboot.at9', 332100, 8.83), 'warm': ('sfx_warmboot.at9', 202500, 5.38)}
BOOT_MAX = 32 << 20
BOOT_BUSY = 'Another long job (an import or a bulk change) is running. Please wait until it has finished.'
BOOT_WHICH = 'Say which sound: which=cold (switching on) or which=warm (coming back from rest mode).'


def wav(seconds, rate=48000, level=8000):
    """A 16-bit stereo WAV with a plain tone (level 0 = silence)."""
    n = int(seconds * rate)
    data = b''.join(struct.pack('<hh', v, v) for v in ((level if (i // 60) % 2 else -level) for i in range(n)))
    return (b'RIFF' + struct.pack('<I', 36 + len(data)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 2, rate, rate * 4, 4, 16)
            + b'data' + struct.pack('<I', len(data)) + data)


def sound_seconds(data):
    """How long a sound is and whether anything is to be heard: (seconds, loud), or None when it is no WAV or MP3.
    Only what the stand-in needs to answer like Home Screen Manager; an MP3 counts as three seconds."""
    if data[:4] == b'RIFF' and data[8:12] == b'WAVE':
        try:
            at = data.index(b'fmt ') + 8
            _, channels, rate, _, _, bits = struct.unpack('<HHIIHH', data[at:at + 16])
            at = data.index(b'data', at) + 8
        except (ValueError, struct.error):
            return None
        if not channels or not rate or bits != 16:
            return None
        body = data[at:]
        return len(body) / (rate * channels * 2), any(body)
    if data[:3] == b'ID3' or (len(data) > 1 and data[0] == 0xff and data[1] & 0xe0 == 0xe0):
        return 3.0, True
    return None


def png(rgb, size=64):
    """A plain square PNG of one colour."""
    raw = b''.join(b'\x00' + bytes(rgb) * size for _ in range(size))

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def colour(text):
    h = zlib.crc32(text.encode()) & 0xffffff
    return (60 + (h & 0x7f), 60 + ((h >> 8) & 0x7f), 90 + ((h >> 16) & 0x7f))


def tile(tid, name, tab='games', kind='game', **kw):
    t = {'id': tid, 'name': name, 'orig_name': name, 'kind': kind, 'tab': tab, 'hidden': False, 'on_list': False,
         'pinned': False, 'recent': 0, 'folder': None, 'renamed': False, 'custom_icon': False, 'locked': False,
         'can_rename': True}
    t.update(kw)
    return t


def default_tiles():
    out = [tile('NPXS40071', 'Game Library', kind='system', locked=True, can_rename=False),
           tile('NPXS40047', 'PlayStation Store', kind='system', can_rename=False),
           tile('NPXS40075', 'Media Gallery', tab='media', kind='system', can_rename=False)]
    games = [('PPSA19115', 'DAVE THE DIVER'), ('PPSA01474', 'Ratchet & Clank: Rift Apart'), ('PPSA09076', 'DREDGE'),
             ('PPSA18026', 'Planet Zoo'), ('PPSA01528', 'Overcooked! All You Can Eat'), ('PPSA34015', 'EA SPORTS FC 27'),
             ('PPSA99764', 'Dolphin'), ('PPSA99403', 'NFS Most Wanted'), ('PPSA99309', 'Wind Waker')]
    for i, (gid, name) in enumerate(games):
        out.append(tile(gid, name, recent=1000 - i))
    out.append(tile('PPSA77001', 'YouTube', tab='media', recent=500))
    out.append(tile('PPSA77002', 'Netflix', tab='media', recent=499))
    out.append(tile('PPSA99008', 'Emulator', tab='none', hidden=True, on_list=True))
    out.append(tile('PPSA99360', 'PS5-ECAM', recent=10, folder='HHFD00001'))
    return out


GONE = object()     # a route's answer: no answer, the connection just ends


class HomeScreen:
    """Home Screen Manager on hh_port, LiveShell on live_port and the payload's /live on ctl_port (0 = any free
    one), all on 127.0.0.1. As on a PS5: LiveShell answers once the live wallpaper was turned on and it has
    "started" (the second look at the payload's /live). Turned off, it keeps running and only takes the video away
    ("enabled" in its /api/state); it is gone after restart() alone. It follows the payload's switch a moment late:
    the first look at its state after the switch was used still shows the old "enabled". After a start the video comes
    a moment after LiveShell itself: two looks without one ("status" empty, then "starting"), then "playing <file>"."""

    def __init__(self, hh_port=0, live_port=0, ctl_port=0, host='127.0.0.1'):
        self.lock = threading.Lock()
        self.tiles = default_tiles()
        self.folders = [{'id': 'HHFD00001', 'name': 'Tools', 'tab': 'games', 'recent': 5, 'items': ['PPSA99360'],
                         'installed': True}]
        self.arrange_on = False
        self.order = []
        self.moved = {}
        self.reloads = 0
        self.db = {'ok': True, 'error': ''}
        # enabled: the payload's switch. running: LiveShell answers. shown: LiveShell's own "enabled" (the video).
        # want/late: what the payload asked of a running LiveShell, and how many looks at its state it is late
        self.live = {'enabled': False, 'running': False, 'shown': False, 'current': '', 'status': '', 'starting': 0,
                     'want': None, 'late': 0, 'coming': 0}
        self.videos = [
            {'path': VIDEO_DIR + 'ocean-waves.mp4', 'name': 'ocean-waves.mp4', 'where': 'Internal', 'res': '3840x2160',
             'snd': False, 'why': '', 'thumb': True},
            {'path': VIDEO_DIR + 'neon-city.mp4', 'name': 'neon-city.mp4', 'where': 'Internal', 'res': '1920x1080',
             'snd': True, 'why': '', 'thumb': True},
            {'path': '/mnt/usb0/liveshell/aurora.mp4', 'name': 'aurora.mp4', 'where': 'USB', 'res': '1920x1080',
             'snd': False, 'why': '', 'thumb': False},
        ]
        self.uploads = {}           # name -> bytes
        # the start-up sounds (Home Screen Manager as PS5 Theme Studio builds it): what its /api/bootsound tells.
        # boot_api False = a Home Screen Manager without them; boot_fail = the code the next job ends with;
        # boot_busy = another long job runs; boot_written = every sound that reached the "console" (which, name)
        self.boot = {k: self.boot_own() for k in BOOT_FILES}
        self.boot_api, self.boot_fail, self.boot_busy, self.boot_written = True, '', False, []
        self.boot_job = {'job': 0, 'done': True, 'i': 0, 'cancel': False, 'result': None, 'apply': None}
        self.stills = {}            # path of a video -> its picture as it came (POST /thumb)
        self.hits = []              # (port name, method, path with query, body, headers)
        self.refuse = {}            # path -> (status, body) answered instead (tests)
        self.hh = self._serve(host, hh_port, self.hh_route, 'hh')
        self.ls = self._serve(host, live_port, self.live_route, 'live')
        self.ctl = self._serve(host, ctl_port, self.ctl_route, 'ctl')
        self.hh_port = self.hh.server_address[1]
        self.live_port = self.ls.server_address[1]
        self.ctl_port = self.ctl.server_address[1]

    # -- plumbing
    def _serve(self, host, port, route, label):
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def any(self, method):
                n = int(self.headers.get('Content-Length') or 0)
                origin = self.headers.get('Origin')
                if origin is not None and origin != 'http://' + (self.headers.get('Host') or ''):
                    self.rfile.read(n)
                    return self.answer(403, {'ok': False, 'error': 'Cross-site request refused'})
                u = urllib.parse.urlsplit(self.path)
                q = dict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
                if label == 'live' and not outer.live['running']:
                    self.rfile.read(n)
                    return outer.gone(self)
                if label == 'live' and u.path == '/api/upload':
                    return outer.upload(self, q, n)
                body = self.rfile.read(n) if n else b''
                outer.hits.append((label, method, self.path, body, dict(self.headers)))
                if u.path in outer.refuse:
                    st, obj = outer.refuse[u.path]
                    return self.answer(st, obj)
                with outer.lock:
                    r = route(method, u.path, q, body)
                if r is None:
                    return self.answer(404, b'not found', 'text/plain')
                if r is GONE:
                    return outer.gone(self)
                self.answer(*r)

            def answer(self, status, obj, ctype='application/json'):
                data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
                self.send_response(status)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(data)
                self.close_connection = True

            def do_GET(self):
                self.any('GET')

            def do_POST(self):
                self.any('POST')

        class Quiet(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass
        httpd = Quiet((host, port), Handler)
        threading.Thread(target=httpd.serve_forever, kwargs={'poll_interval': POLL}, daemon=True).start()
        return httpd

    def close(self):
        for s in (self.hh, self.ls, self.ctl):
            s.shutdown()
            s.server_close()

    def live_on(self):
        """The live wallpaper on and LiveShell running, as after a start that is over."""
        with self.lock:
            self.live.update(enabled=True, running=True, shown=True, starting=2, want=None)

    def restart(self):
        """The PS5 restarts: LiveShell is gone, and the payload starts it again only while the switch is on."""
        with self.lock:
            self.live.update(running=False, starting=0, want=None)

    def find(self, tid):
        return next((t for t in self.tiles if t['id'] == tid), None)

    # -- the start-up sounds
    @staticmethod
    def boot_own():
        """A sound as the console came with it."""
        return {'available': True, 'usable': True, 'why': '', 'why_code': '', 'custom': False, 'changed': False,
                'broken': False, 'backup': 'none', 'name': '', 'sound_seconds': 0.0, 'cut': False, 'volume_db': 0.0, 'level_db': 0.0}

    def boot_state(self):
        sounds = {}
        for key, (name, size, seconds) in BOOT_FILES.items():
            b = self.boot[key]
            ok = b['usable']
            sounds[key] = dict(b, file=name, seconds=seconds if ok else 0, rate=48000 if ok else 0,
                               channels=6 if ok else 0, kbps=300 if ok else 0, bytes=size if ok else 0)
        return {'experimental': True, 'vol_min': -12, 'vol_max': 12, 'min_seconds': 0.5, 'max_upload': BOOT_MAX,
                'sounds': sounds}

    @staticmethod
    def boot_no(code, error, status=200):
        return status, {'ok': False, 'cancelled': code == 'cancelled', 'code': code, 'error': error}

    def boot_route(self, method, path, q, body):
        """GET /api/bootsound, POST /api/bootsound/prepare|cancel|reset and the job poll they share with the other
        long jobs (GET /api/bulk/job). A job takes three looks: converting, saving the console's own sound, writing."""
        job = self.boot_job
        if method == 'GET' and path == '/api/bootsound':
            return self.ok(**self.boot_state())
        if method == 'GET' and path == '/api/bulk/job':
            if q.get('job') != str(job['job']) or not job['job']:
                return self.no('Unknown job.', 404)
            if not job['done']:
                job['i'] = {0: 100, 100: 500, 500: 920}.get(job['i'], 1000)
                if job['cancel'] and job['i'] <= 920:
                    job.update(done=True, result=self.boot_no('cancelled', 'Cancelled. The sound was not changed.')[1])
                elif job['i'] == 1000:
                    job.update(done=True, result=job['apply']())
            out = {'done': job['done'], 'elapsed': 1, 'i': job['i'], 'n': 1000, 'phase': 'Converting your sound…'}
            if job['done']:
                out['result'] = job['result']
            return self.ok(**out)
        if method != 'POST':
            return (405, b'', 'text/plain') if path.startswith('/api/bootsound/') else None
        which = q.get('which', '')
        if path == '/api/bootsound/cancel':
            job['cancel'] = True
            return self.ok(note='Cancelling…')
        if path not in ('/api/bootsound/prepare', '/api/bootsound/reset'):
            return None
        if self.boot_busy or not job['done']:
            return self.boot_no('busy', BOOT_BUSY, 409)
        if which not in BOOT_FILES:
            return self.boot_no('bad-which', BOOT_WHICH, 400)
        b = self.boot[which]
        if path == '/api/bootsound/reset':
            if b['custom'] and b['backup'] != 'ok':
                return self.boot_no('backup-damaged', 'The saved copy of the console\'s own sound is missing or damaged, '
                                    'so nothing was written. Your sound stays in place.', 500)
            note = ('changed', 'The sound on the console was changed after it was written here, so it was left as it is.') \
                if b['changed'] else ('', '') if b['custom'] else ('none', 'The console\'s own sound is in place; there was '
                                                                   'nothing to put back.')
            self.boot[which] = self.boot_own()
            return self.ok(note=note[1], note_code=note[0], **self.boot_state())
        if len(body) > BOOT_MAX:
            return self.boot_no('too-large', 'That file is too big: a WAV or MP3 sound of up to 32 MB.', 413)
        if not body:
            return self.boot_no('empty', 'No sound arrived: a WAV or MP3 sound of up to 32 MB.', 400)
        try:
            volume = float(q.get('volume') or 0)
        except ValueError:
            volume = 0.0
        name, fail = q.get('name') or 'sound', self.boot_fail
        self.boot_fail = ''

        def apply():
            """What the job ends with. Nothing is "written" before the console's own sound is "saved"."""
            if not b['available']:
                return self.boot_no('no-file', 'This console has no %s, so there is nothing to replace.' % BOOT_FILES[which][0])[1]
            if not b['usable']:
                return self.boot_no('bad-original', b['why'])[1]
            if b['custom'] and b['backup'] != 'ok':
                return self.boot_no('backup-damaged', 'The saved copy of the console\'s own sound is missing or damaged.')[1]
            sound = sound_seconds(body)
            if sound is None:
                return self.boot_no('not-audio', 'That file is not a WAV or MP3 sound.')[1]
            if sound[0] < 0.5:
                return self.boot_no('too-short', 'That sound is shorter than half a second.')[1]
            if not sound[1]:
                return self.boot_no('silent', 'That sound is silent.')[1]
            if fail:
                return self.boot_no(fail, 'The stand-in was told to fail (%s).' % fail)[1]
            own = BOOT_FILES[which][2]
            b.update(custom=True, changed=False, broken=False, backup='ok', name=name, sound_seconds=round(sound[0], 2),
                     cut=sound[0] > own, volume_db=volume, level_db=-23.0 + volume)
            self.boot_written.append((which, name))
            return {'ok': True, 'which': which}
        job.update(job=job['job'] + 1, done=False, i=0, cancel=False, result=None, apply=apply)
        return self.ok(job=job['job'])

    @staticmethod
    def ok(**kw):
        return 200, dict({'ok': True}, **kw)

    @staticmethod
    def no(error, status=200):
        return status, {'ok': False, 'error': error}

    # -- Home Screen Manager
    def hh_route(self, method, path, q, body):
        get = method == 'GET'
        if get and path == '/api/status':
            return self.ok(version='2.5', port=self.hh_port, ip='127.0.0.1', backup=True, db=self.db,
                           settings={'open_browser': 2, 'reapply': True, 'auto_check': False},
                           marker='HOMESCREENMANAGER-ELF-VERSION=2.5;')
        if get and path == '/api/list':
            if not self.db['ok']:
                return self.no(self.db['error'])
            keys = ('id', 'name', 'kind', 'tab', 'hidden', 'on_list', 'pinned', 'recent', 'folder', 'renamed',
                    'custom_icon', 'locked')
            # rd_own: only a system tile that opens something else has it (2.5)
            return self.ok(tiles=[{k: t[k] for k in keys + (('rd_own',) if 'rd_own' in t else ())} for t in self.tiles])
        if get and path == '/api/folders':
            return self.ok(folders=self.folders)
        if get and path == '/api/arrange':
            return self.ok(arrange={'on': self.arrange_on, 'items': self.order})
        if get and path == '/api/tabs':
            return self.ok(moved=[{'id': k, 'dest': v} for k, v in self.moved.items()])
        if get and path == '/api/custom':
            t = self.find(q.get('id', ''))
            if not t:
                return self.no('No such tile')
            return self.ok(item={'id': t['id'], 'name': t['name'], 'orig_name': t['orig_name'], 'renamed': t['renamed'],
                                 'can_rename': t['can_rename'], 'can_icon': True, 'can_bg': t['kind'] == 'game'})
        if get and path == '/api/icon':
            t = self.find(q.get('id', ''))
            return (200, png(colour(t['id'])), 'image/png') if t else (404, b'', 'text/plain')
        if self.boot_api and (path == '/api/bulk/job' or path.split('/')[2:3] == ['bootsound']):
            return self.boot_route(method, path, q, body)
        if get:
            return None
        # POST
        tid = q.get('id', '')
        t = self.find(tid)
        if path in ('/api/hide', '/api/unhide'):
            if not t:
                return self.no('No such tile')
            t['hidden'] = path == '/api/hide'
            t['on_list'] = t['hidden']
            return self.ok(note='Done. Hidden tiles disappear after you open and close a game, or restart')
        if path == '/api/unhide_all':
            n = 0
            for x in self.tiles:
                if x['hidden'] and x['on_list']:
                    x['hidden'] = x['on_list'] = False
                    n += 1
            return self.ok(note='%d tile(s) shown again' % n)
        if path == '/api/custom/name':
            if not t:
                return self.no('No such tile')
            if not t['can_rename']:
                return self.no('This tile\'s name isn\'t stored where Home Screen Manager can change it.')
            form = dict(urllib.parse.parse_qsl(body.decode('utf-8'), keep_blank_values=True))
            name = form.get('name', '').strip()
            if q.get('reset') == '1' or not name:
                t['name'], t['renamed'] = t['orig_name'], False
            elif len(name) > 64:
                return self.no('The name is too long (64 letters at most)')
            else:
                t['name'], t['renamed'] = name, name != t['orig_name']
            return self.ok(note='Saved. Refresh the home screen to see the new name')
        if path == '/api/tab':
            if not t:
                return self.no('No such tile')
            if t['locked']:
                return self.no('The PS5 controls where this tile sits')
            to = q.get('to')
            if to == 'reset':
                self.moved.pop(tid, None)
                t['tab'] = t.pop('orig_tab', t['tab'])
            elif to in ('games', 'media'):
                if t['tab'] != to:
                    t.setdefault('orig_tab', t['tab'])
                    self.moved[tid] = to
                t['tab'] = to
            else:
                return self.no('Bad tab')
            return self.ok(note='Moved. The change shows after you open and close any game, or restart')
        if path == '/api/arrange/save':
            form = dict(urllib.parse.parse_qsl(body.decode('utf-8'), keep_blank_values=True))
            items = [i for i in form.get('items', '').split(',') if i]
            if not items:
                return self.no('Nothing to arrange')
            known = {x['id'] for x in self.tiles} | {f['id'] for f in self.folders}
            bad = [i for i in items if i not in known]
            if bad:
                return self.no('Unknown tile: ' + bad[0])
            self.order, self.arrange_on = items, True
            for rank, i in enumerate(items):
                x = self.find(i) or next(f for f in self.folders if f['id'] == i)
                x['recent'] = 10000 - rank
            return self.ok(note='Order saved')
        if path == '/api/arrange/clear':
            self.arrange_on, self.order = False, []
            return self.ok(note='Automatic order is back')
        if path == '/api/reload_shell':
            self.reloads += 1
            return self.ok(note='Home screen refreshed')
        return None

    # -- the payload's switch for the live wallpaper
    def ctl_route(self, method, path, q, body):
        if method == 'GET' and path == '/live':
            # LiveShell takes a moment to start: it runs from the second look on, with the video on (the payload
            # sees to that before a start by the switch)
            if self.live['enabled'] and not self.live['running']:
                self.live['starting'] += 1
                if self.live['starting'] >= 2:
                    self.live.update(running=True, shown=True, status='', coming=2)
        elif method == 'POST' and path == '/live/power' and q.get('on') in ('0', '1'):
            on = q['on'] == '1'
            if on != self.live['enabled']:
                self.live.update(enabled=on, starting=0)
            if self.live['running']:                # LiveShell is told, and follows a moment later
                self.live.update(want=on, late=1)
        else:
            return None
        return self.ok(on=self.live['enabled'], running=self.live['running'], version='1.7.0', port=self.live_port)

    # -- LiveShell (a video is named by its place in the list)
    @staticmethod
    def gone(handler):
        """What a closed port looks like, as near as a listening stand-in gets: the connection ends at once."""
        handler.close_connection = True
        handler.connection.close()

    def live_route(self, method, path, q, body):
        if method == 'POST' and path == '/thumb':   # the picture its page grabbed, kept beside the video
            try:
                v = self.videos[int(q.get('i', ''))]
            except (ValueError, IndexError):
                return self.no('bad thumbnail')
            if not 3000 <= len(body) <= 2 << 20:
                return self.no('bad thumbnail')
            v['thumb'] = True
            self.stills[v['path']] = body
            return self.ok()
        if method != 'GET':
            return None
        if path in ('/api/on', '/api/off'):         # its own switch (its page, or the payload for ours)
            self.live.update(shown=path == '/api/on', want=None)
            return self.ok()
        if path == '/api/state':
            if self.live['want'] is not None:
                if self.live['late']:
                    self.live['late'] -= 1
                else:
                    self.live.update(shown=self.live['want'], want=None)
            keys = ('path', 'name', 'where', 'res', 'snd', 'why', 'thumb')
            if self.live['coming'] and self.live['current']:
                self.live['coming'] -= 1
                self.live['status'] = ('' if self.live['coming'] else 'starting')
            elif self.live['current'] and self.live['status'] in ('', 'starting'):
                self.live['status'] = 'playing ' + self.live['current']
            status = self.live['status'] if self.live['shown'] else 'stopped'
            return 200, {'enabled': self.live['shown'], 'status': status, 'current': self.live['current'],
                         'ip': '127.0.0.1', 'videos': [{k: v[k] for k in keys} for v in self.videos]}
        if path in ('/api/select', '/api/delete', '/thumb'):
            try:
                v = self.videos[int(q.get('i', ''))]
            except (ValueError, IndexError):
                return (404, b'', 'text/plain') if path == '/thumb' else self.no('No such video')
            if path == '/thumb':
                still = self.stills.get(v['path'])
                if still:
                    return 200, still, 'image/png' if still[:4] == b'\x89PNG' else 'image/jpeg'
                return (200, png(colour(v['name']), 96), 'image/png') if v['thumb'] else (404, b'', 'text/plain')
            if path == '/api/select':               # choosing a video turns it on, as in LiveShell
                self.live.update(current=v['path'], status='playing ' + v['path'], shown=True, want=None, coming=0)
            else:
                if v['where'] != 'Internal':
                    return self.no('Only internal videos can be deleted')
                self.videos.remove(v)
                if self.live['current'] == v['path']:
                    self.live['current'] = ''
            return self.ok()
        return None

    def upload(self, handler, q, n):
        """POST /api/upload?name=<file>.mp4 with the raw file, the way LiveShell takes it."""
        name = ''.join(c if c.isalnum() or c in '-_.' else '-' if c == ' ' else '' for c in q.get('name', ''))
        name = name.lstrip('.')[-120:]
        self.hits.append(('live', 'POST', handler.path, b'', dict(handler.headers)))
        if not name.lower().endswith('.mp4') or len(name) <= 4 or n <= 0:
            handler.rfile.read(n)
            return handler.answer(200, {'ok': False, 'error': 'Only .mp4 files can be uploaded'})
        got = bytearray()
        while len(got) < n:
            chunk = handler.rfile.read(min(1 << 18, n - len(got)))
            if not chunk:
                break
            got += chunk
        if len(got) != n:
            return handler.answer(200, {'ok': False, 'error': 'Upload stopped before the end'})
        with self.lock:
            self.uploads[name] = bytes(got)
            path = VIDEO_DIR + name
            self.videos = [v for v in self.videos if v['path'] != path]
            self.videos.append({'path': path, 'name': name, 'where': 'Internal', 'res': '1920x1080', 'snd': False,
                                'why': '', 'thumb': False})
        handler.answer(200, {'ok': True})


def main():
    ap = argparse.ArgumentParser(description='Home Screen Manager + LiveShell stand-in (127.0.0.1)')
    ap.add_argument('--hh-port', type=int, default=9797)
    ap.add_argument('--live-port', type=int, default=9050)
    ap.add_argument('--ctl-port', type=int, default=4445, help="the payload's /live and /live/power")
    args = ap.parse_args()
    s = HomeScreen(args.hh_port, args.live_port, args.ctl_port)
    print('Home Screen Manager stand-in on 127.0.0.1:%d, LiveShell on 127.0.0.1:%d, the payload\'s /live on '
          '127.0.0.1:%d' % (s.hh_port, s.live_port, s.ctl_port), flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        s.close()


if __name__ == '__main__':
    main()
