# -*- coding: utf-8 -*-
"""The home screen through Home Screen Manager and the live wallpaper through LiveShell (/api/v1/ps5/home, /live).

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import io
import json
import re
import time
import urllib.parse

from .base import MAX_UPLOAD
from .common import ApiError, Ps5Error
from .net import BodyReader
from .covers import image_kind

# ---------------------------------------------------------------------------
# the home screen: Home Screen Manager (lazyboy6791, GPL-3.0, the successor of Home Hider by Euphoric-Dev) and the
# live wallpaper of LiveShell (ZiZc3, GPL-3.0) on the console. Only their HTTP interfaces are used; none of their
# code is part of this program. Both come with the PS5 payload of PS5 Theme Studio, which starts them; whether the
# live wallpaper is on is the payload's to say (GET /live, POST /live/power on its own port).
# ---------------------------------------------------------------------------

HH_PORT = 9797              # Home Screen Manager's menu and API
LIVE_PORT = 9050            # LiveShell's own page and API
HOME_ID = re.compile(r'^[A-Za-z0-9_-]{1,40}$')
HOME_TABS = ('games', 'media', 'none')
LIVE_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,115}\.mp4$', re.I)
MAX_HOME_NAME = 64
MAX_HOME_ITEMS = 2000
MAX_LIVE_VIDEOS = 500
MAX_LIVE_VIDEO = 8 << 30    # LiveShell's own limit
# Turned off, LiveShell ends the home screen of the PS5 (SceShellUI) so that a clean one starts: it still answers for
# a few seconds, then the payload's own server is away until the payload is back in the new home screen (about 20 s,
# measured on a PS5 with firmware 12.00). Until that is over the state is "stopping", not "on" and not a failure.
LIVE_STOP_S = 30            # ... and when the payload was never seen away, it is over after this long
LIVE_STOP_MAX_S = 60        # never longer than this: then the console is asked as always
CONTROL = re.compile(r'[\x00-\x1f\x7f]')


def clean_text(v, n):
    """A string from the console without control characters, at most n letters ('' for anything else)."""
    return CONTROL.sub('', v)[:n] if isinstance(v, str) else ''


def home_id_ok(v):
    return isinstance(v, str) and bool(HOME_ID.fullmatch(v))


def home_name_ok(v):
    """A name for a tile: at most 64 letters, no control characters ('' = the original name)."""
    return isinstance(v, str) and len(v) <= MAX_HOME_NAME and not CONTROL.search(v)


def live_path_ok(p):
    return (isinstance(p, str) and 0 < len(p) <= 512 and p.startswith('/') and not CONTROL.search(p)
            and '..' not in p.split('/') and '\\' not in p)


def home_tile(t):
    """One entry of Home Screen Manager's /api/list in the Studio's form, or None."""
    if not isinstance(t, dict) or not home_id_ok(t.get('id')):
        return None
    recent = t.get('recent')
    folder = t.get('folder')
    return {'id': t['id'], 'name': clean_text(t.get('name'), 200) or t['id'],
            'kind': 'system' if t.get('kind') == 'system' else 'game',
            'tab': t.get('tab') if t.get('tab') in HOME_TABS else 'none',
            'hidden': t.get('hidden') is True, 'onList': t.get('on_list') is True,
            'recent': recent if isinstance(recent, int) and not isinstance(recent, bool) else 0,
            'folder': folder if home_id_ok(folder) else '', 'renamed': t.get('renamed') is True,
            'customIcon': t.get('custom_icon') is True, 'locked': t.get('locked') is True}


def home_folder(f):
    if not isinstance(f, dict) or not home_id_ok(f.get('id')):
        return None
    recent = f.get('recent')
    items = f.get('items')
    return {'id': f['id'], 'name': clean_text(f.get('name'), 200) or f['id'],
            'tab': 'media' if f.get('tab') == 'media' else 'games',
            'recent': recent if isinstance(recent, int) and not isinstance(recent, bool) else 0,
            'count': len(items) if isinstance(items, list) else 0}


def live_video(v):
    if not isinstance(v, dict) or not live_path_ok(v.get('path')):
        return None
    where = clean_text(v.get('where'), 40)
    return {'path': v['path'], 'name': clean_text(v.get('name'), 200) or v['path'].rsplit('/', 1)[-1],
            'res': clean_text(v.get('res'), 20), 'snd': v.get('snd') is True, 'where': where,
            'why': clean_text(v.get('why'), 300), 'internal': where == 'Internal'}


def hh_answer(status, data, what='Home Screen Manager'):
    """The JSON answer {ok, ...} of Home Screen Manager or LiveShell: the object, or Ps5Error."""
    try:
        obj = json.loads(data.decode('utf-8', 'replace'))
    except (ValueError, RecursionError):
        obj = None
    if not isinstance(obj, dict) or not isinstance(obj.get('ok'), bool):
        if status == 404:
            raise Ps5Error('not-homehider', '%s does not know this request (not running, or an older version)' % what)
        raise Ps5Error('bad-response', 'that is not an answer of %s' % what)
    if not obj['ok']:
        raise Ps5Error('rejected', clean_text(obj.get('error'), 300) or '%s refused (HTTP %d)' % (what, status))
    return obj


class HomeApi:
    """Tiles, folders and live wallpapers of the saved PS5."""

    # -- the home screen through Home Screen Manager and the live wallpaper through LiveShell (both on the saved PS5)
    def _api_home(self, method, parts, only, q):
        sub, rest = parts[1], parts[2:]
        if len(rest) > 1:
            raise ApiError(404, 'not-found', 'no such API route')
        act = rest[0] if rest else ''
        if sub == 'home':
            if not act:
                only('GET')
                return self._hm_run(self._hm_state)
            if act in ('icon', 'tile'):
                only('GET')
                gid = q.get('id', '')
                if not home_id_ok(gid):
                    raise ApiError(400, 'bad-id', 'not the id of a tile')
                if act == 'icon':
                    return self._hm_image('/api/icon?id=' + gid, 'no such icon', 300)
                return self._hm_run(lambda link: self._hm_tile(link, gid))
            if act == 'order':
                only('PUT', 'DELETE')
                if method == 'DELETE':
                    return self._hm_run(lambda link: self._hm_done(link, '/api/arrange/clear'))
                items = self._hm_items(self._json_body())
                form = {'items': ','.join(items), 'pinned': ''}
                return self._hm_run(lambda link: self._hm_done(link, '/api/arrange/save', form, timeout=60))
            if act in ('hide', 'name', 'tab', 'unhide-all', 'refresh'):
                only('POST')
                body = self._json_body(required=act in ('hide', 'name', 'tab'))
                if act == 'unhide-all':
                    return self._hm_run(lambda link: self._hm_done(link, '/api/unhide_all', timeout=60))
                if act == 'refresh':
                    return self._hm_run(lambda link: self._hm_done(link, '/api/reload_shell', timeout=60))
                gid = body.get('id')
                if not home_id_ok(gid):
                    raise ApiError(400, 'bad-id', 'id: the id of a tile (A-Z, a-z, 0-9, _ and -)')
                if act == 'hide':
                    hidden = body.get('hidden')
                    if not isinstance(hidden, bool):
                        raise ApiError(400, 'bad-field', 'hidden must be true or false')
                    path = '/api/%s?id=%s' % ('hide' if hidden else 'unhide', gid)
                    return self._hm_run(lambda link: self._hm_done(link, path))
                if act == 'name':
                    name = body.get('name')
                    name = name.strip() if isinstance(name, str) else name
                    if not home_name_ok(name):
                        raise ApiError(400, 'bad-name', "name: at most 64 letters ('' = the original name)")
                    path = '/api/custom/name?id=' + gid + ('' if name else '&reset=1')
                    return self._hm_run(lambda link: self._hm_done(link, path, {'name': name}))
                to = body.get('to')
                if to not in ('games', 'media', 'reset'):
                    raise ApiError(400, 'bad-field', 'to must be games, media or reset')
                return self._hm_run(lambda link: self._hm_done(link, '/api/tab?id=%s&to=%s' % (gid, to)))
        if sub == 'live':
            if not act:
                only('GET')
                return self._lv_run(self._lv_state)
            if act == 'thumb':
                only('GET')
                p = q.get('path', '')
                if not live_path_ok(p):
                    raise ApiError(400, 'bad-path', 'not a video of LiveShell')
                return self._lv_thumb(p)
            if act == 'upload':
                only('POST')
                return self._lv_upload(q)
            if act == 'power':
                only('POST')
                on = self._json_body().get('on')
                if not isinstance(on, bool):
                    raise ApiError(400, 'bad-field', 'on must be true or false')
                return self._lv_run(lambda host: self._lv_power(host, on))
            if act in ('use', 'delete'):
                only('POST')
                p = self._json_body().get('path')
                if not live_path_ok(p):
                    raise ApiError(400, 'bad-path', 'path: a video of the list')
                return self._lv_run(lambda host: self._lv_act(host, act, p))
        raise ApiError(404, 'not-found', 'no such API route')

    def _hm_run(self, fn):
        """fn(link to Home Screen Manager) -> the answer; problems with the console become {ok: false, reason, message}."""
        be = self.be
        host, _ = be.ps5_target({})
        port = be.hh_port
        try:
            out = fn(be.ps5_link(host, port))
        except Ps5Error as e:
            return self._ps5_fail(e, host=host, port=port)
        self._api_send(out)

    @staticmethod
    def _hm_call(link, method, path, form=None, limit=4 << 20, timeout=30):
        body, size, ctype = None, 0, 'application/octet-stream'
        if form is not None:
            raw = urllib.parse.urlencode(form, quote_via=urllib.parse.quote).encode('ascii')
            body, size, ctype = io.BytesIO(raw), len(raw), 'application/x-www-form-urlencoded'
        status, data = link.request(method, path, body=body, size=size, ctype=ctype, limit=limit, read_timeout=timeout)
        return hh_answer(status, data)

    def _hm_extra(self, link, path, key, default):
        """A part of the state that older versions do not have: its value, or default."""
        try:
            obj = self._hm_call(link, 'GET', path)
        except Ps5Error as e:
            if e.reason in ('rejected', 'not-homehider', 'bad-response'):
                return default
            raise
        v = obj.get(key)
        return v if isinstance(v, type(default)) else default

    def _hm_done(self, link, path, form=None, timeout=30):
        obj = self._hm_call(link, 'POST', path, form, timeout=timeout)
        self.be.log.add('api: home screen manager %s' % path.split('?')[0])
        return {'ok': True, 'note': clean_text(obj.get('note'), 300)}

    @staticmethod
    def _hm_items(body):
        items = body.get('items')
        if (not isinstance(items, list) or not 0 < len(items) <= MAX_HOME_ITEMS
                or not all(home_id_ok(i) for i in items) or len(set(items)) != len(items)):
            raise ApiError(400, 'bad-order', 'items: the ids of the tiles in their new order (each once)')
        return items

    def _hm_state(self, link):
        st = self._hm_call(link, 'GET', '/api/status', limit=1 << 20)
        db = st.get('db')
        if not isinstance(st.get('version'), str) or not isinstance(db, dict):
            raise Ps5Error('not-homehider', 'this is not Home Screen Manager')
        out = {'ok': True, 'version': clean_text(st['version'], 40),
               'db': {'ok': db.get('ok') is True, 'error': clean_text(db.get('error'), 300)},
               'arrange': {'on': False}, 'tiles': [], 'folders': [], 'moved': {}}
        if not out['db']['ok']:     # the home-screen database cannot be read: nothing more to ask
            return out
        lst = self._hm_call(link, 'GET', '/api/list', limit=16 << 20)
        if not isinstance(lst.get('tiles'), list):
            raise Ps5Error('bad-response', 'that is not an answer of Home Screen Manager')
        seen = set()
        for t in map(home_tile, lst['tiles'][:MAX_HOME_ITEMS]):
            if t and t['id'] not in seen:
                seen.add(t['id'])
                out['tiles'].append(t)
        for f in map(home_folder, self._hm_extra(link, '/api/folders', 'folders', [])[:MAX_HOME_ITEMS]):
            if f and f['id'] not in seen:
                seen.add(f['id'])
                out['folders'].append(f)
        arrange = self._hm_extra(link, '/api/arrange', 'arrange', {})
        out['arrange']['on'] = arrange.get('on') is True
        for m in self._hm_extra(link, '/api/tabs', 'moved', [])[:MAX_HOME_ITEMS]:
            if isinstance(m, dict) and home_id_ok(m.get('id')) and m.get('dest') in ('games', 'media'):
                out['moved'][m['id']] = m['dest']
        return out

    def _hm_tile(self, link, gid):
        it = self._hm_call(link, 'GET', '/api/custom?id=' + gid).get('item')
        if not isinstance(it, dict):
            raise Ps5Error('bad-response', 'that is not an answer of Home Screen Manager')
        return {'ok': True, 'id': gid, 'name': clean_text(it.get('name'), 200),
                'origName': clean_text(it.get('orig_name'), 200), 'renamed': it.get('renamed') is True,
                'canRename': it.get('can_rename') is True}

    def _hm_image(self, path, missing, age):
        be = self.be
        host, _ = be.ps5_target({})
        try:
            status, data = be.ps5_link(host, be.hh_port).request('GET', path, limit=8 << 20, read_timeout=20)
        except Ps5Error as e:
            raise ApiError(502, 'ps5-' + e.reason, e.message)
        kind = image_kind(data) if status == 200 else ''
        if status == 404 or (status == 200 and data[:1] == b'{'):
            raise ApiError(404, 'not-found', missing)
        if status != 200:
            raise ApiError(502, 'ps5-rejected', 'Home Screen Manager refused (HTTP %d)' % status)
        if kind not in ('png', 'jpg'):
            raise ApiError(502, 'ps5-bad-response', 'that is not a picture')
        self._cv_image(data, age)

    # -- the live wallpaper: the payload says whether it is on and starts LiveShell, LiveShell does the rest
    def _lv_run(self, fn):
        """fn(host) -> the answer; problems with the console become {ok: false, reason, message, host, port}."""
        be = self.be
        host, port = be.ps5_target({})
        try:
            out = fn(host)
        except Ps5Error as e:
            return self._ps5_fail(e, host=host, port=getattr(e, 'port', None) or be.live_ctl_port or port)
        self._api_send(out)

    def _lv_payload(self, host, method, path, timeout=30):
        """GET /live or POST /live/power of the PS5 Theme Studio payload: its answer {ok, on, running, version}."""
        be = self.be
        port = be.live_ctl_port or be.ps5_target({})[1]
        status, data = be.ps5_link(host, port).request(method, path, size=0, limit=1 << 16, read_timeout=timeout)
        if status == 404:
            raise Ps5Error('old-payload', 'the payload on the PS5 does not start the live wallpaper yet: '
                                          'PS5 Theme Studio 1.0.10 or newer is needed there')
        try:
            obj = json.loads(data.decode('utf-8', 'replace'))
        except (ValueError, RecursionError):
            obj = None
        if status != 200 or not isinstance(obj, dict) or obj.get('ok') is not True or not isinstance(obj.get('on'), bool):
            raise Ps5Error('bad-response', 'that is not an answer of the PS5 Theme Studio payload')
        return obj

    def _lv_shell(self, host):
        """LiveShell's state (its /api/state), or None while it is not running."""
        try:
            status, data = self.be.ps5_link(host, self.be.live_port).request('GET', '/api/state', limit=8 << 20,
                                                                              read_timeout=20)
            obj = json.loads(data.decode('utf-8', 'replace')) if status == 200 else None
        except Ps5Error as e:
            if e.reason in ('unreachable', 'timeout', 'connection-lost'):
                return None
            raise
        except (ValueError, RecursionError):
            return None
        return obj if isinstance(obj, dict) and isinstance(obj.get('videos'), list) else None

    @staticmethod
    def _lv_index(st, path):
        """The place of a video in LiveShell's list (its requests name a video by that), or -1."""
        for i, v in enumerate(st['videos']):
            if isinstance(v, dict) and v.get('path') == path:
                return i
        return -1

    def _lv_stopping(self, gone=False):
        """How long ago the live wallpaper was turned off here, in seconds, or None when that is over (see
        LIVE_STOP_S). gone: the payload did not answer just now."""
        be = self.be
        stop = be.live_stop
        if stop is None:
            return None
        age = time.monotonic() - stop['at']
        if age < 0 or age > LIVE_STOP_MAX_S:
            be.live_stop = None
            return None
        if gone:
            stop['gone'] = True
        return age

    def _lv_state(self, host):
        be = self.be
        stopping = {'ok': True, 'enabled': False, 'running': False, 'stopping': True, 'version': '',
                    'port': be.live_port, 'current': '', 'status': '', 'videos': []}
        try:
            ctl = self._lv_payload(host, 'GET', '/live')
        except Ps5Error as e:
            if e.reason in ('unreachable', 'timeout', 'connection-lost') and self._lv_stopping(gone=True) is not None:
                return stopping         # the home screen is starting again, and the payload's server with it
            raise
        st = self._lv_shell(host)
        stopping['version'] = clean_text(ctl.get('version'), 40)
        if ctl['on']:
            be.live_stop = None         # turned on again, here or on the console
        else:
            age = self._lv_stopping()
            if age is not None:
                stop = be.live_stop
                if st is not None or not (age >= LIVE_STOP_S or (stop and stop['gone'])):
                    return stopping     # LiveShell is still shutting down, or the home screen has not restarted yet
                be.live_stop = None
        videos, seen = [], set()
        for v in map(live_video, (st['videos'] if st else [])[:MAX_LIVE_VIDEOS]):
            if v and v['path'] not in seen:
                seen.add(v['path'])
                videos.append(v)
        cur = st.get('current') if st else ''
        # LiveShell started by hand (Payload Manager) runs without the payload's switch: it counts as on
        return {'ok': True, 'enabled': ctl['on'] or st is not None, 'running': st is not None, 'stopping': False,
                'version': clean_text(ctl.get('version'), 40), 'port': self.be.live_port,
                'current': cur if live_path_ok(cur) else '', 'status': clean_text(st.get('status'), 200) if st else '',
                'videos': videos}

    def _lv_power(self, host, on):
        was = None if on else self._lv_shell(host)
        self._lv_payload(host, 'POST', '/live/power?on=%d' % on)
        # only a LiveShell that runs ends the home screen when it is turned off
        self.be.live_stop = None if was is None else {'at': time.monotonic(), 'gone': False}
        self.be.log.add('api: live wallpaper %s' % ('on' if on else 'off'))
        return {'ok': True}

    def _lv_gone(self):
        e = Ps5Error('rejected', 'LiveShell is not running. Turn the live wallpaper on first.')
        e.port = self.be.live_port
        return e

    def _lv_act(self, host, act, path):
        st = self._lv_shell(host)
        if st is None:
            raise self._lv_gone()
        i = self._lv_index(st, path)
        v = live_video(st['videos'][i]) if i >= 0 else None
        if v is None:
            raise ApiError(404, 'not-found', 'LiveShell has no such video')
        if act == 'delete' and not v['internal']:
            raise ApiError(400, 'not-internal', 'only videos on the PS5 itself can be deleted (not on a USB drive)')
        try:
            status, data = self.be.ps5_link(host, self.be.live_port).request(
                'GET', '/api/%s?i=%d' % ('select' if act == 'use' else 'delete', i), limit=1 << 16, read_timeout=30)
            hh_answer(status, data, 'LiveShell')
        except Ps5Error as e:
            e.port = self.be.live_port
            raise
        self.be.log.add('api: live wallpaper %s %s' % (act, v['name']))
        return {'ok': True}

    def _lv_thumb(self, path):
        be = self.be
        host, _ = be.ps5_target({})
        try:
            st = self._lv_shell(host)
            i = self._lv_index(st, path) if st else -1
            if i < 0:
                raise ApiError(404, 'not-found', 'no picture of this video yet')
            status, data = be.ps5_link(host, be.live_port).request('GET', '/thumb?i=%d' % i, limit=8 << 20,
                                                                   read_timeout=20)
        except Ps5Error as e:
            raise ApiError(502, 'ps5-' + e.reason, e.message)
        if status != 200 or image_kind(data) not in ('png', 'jpg'):
            raise ApiError(404, 'not-found', 'no picture of this video yet')
        self._cv_image(data, 600)

    def _lv_upload(self, q):
        """A video to LiveShell's own upload (its /api/upload), passed on while it arrives: never whole in memory."""
        be = self.be
        want = self._want()
        name = q.get('name', '')
        if not LIVE_NAME.fullmatch(name):
            self._refuse_body(want, ApiError(400, 'bad-name', 'a plain file name ending in .mp4 (A-Z, a-z, 0-9, . _ -)'))
        if want == 0:
            raise ApiError(400, 'empty', 'the video is empty')
        if want > MAX_LIVE_VIDEO:
            self._refuse_body(want, ApiError(413, 'too-large', 'a video can be 8 GB at most'))
        try:
            host, _ = be.ps5_target({})
        except ApiError as e:
            self._refuse_body(want, e)
        head = self._body(min(want, 64 << 10))
        if len(head) < min(want, 64 << 10):
            self.close_connection = True
            raise ApiError(400, 'incomplete', 'the video did not arrive whole')
        if head[4:8] != b'ftyp':
            self._refuse_body(want - len(head), ApiError(400, 'bad-video', 'the file is not an MP4 video'))
        port = be.live_port
        reader = BodyReader(self.rfile, head, want)
        try:
            status, data = be.ps5_link(host, port).request(
                'POST', '/api/upload?name=' + urllib.parse.quote(name, safe=''), body=reader, size=want,
                ctype='video/mp4', timeout=30, read_timeout=300, limit=1 << 20)
            hh_answer(status, data, 'LiveShell')
        except Ps5Error as e:
            if reader.cut:
                self.close_connection = True
                raise ApiError(400, 'incomplete', 'the video did not arrive whole')
            rest = want - reader.taken
            if rest > MAX_UPLOAD:
                self.close_connection = True
            else:
                self._drain(rest)
            be.log.add('api: video %s to %s:%d failed: %s' % (name, host, port, e.message))
            return self._ps5_fail(e, host=host, port=port)
        be.log.add('api: video %s (%d bytes) sent to %s:%d' % (name, want, host, port))
        self._api_send({'ok': True, 'name': name, 'bytes': want})
