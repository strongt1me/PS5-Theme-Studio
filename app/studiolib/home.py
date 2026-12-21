# -*- coding: utf-8 -*-
"""The home screen through Home Hider and the live wallpaper through LiveShell (/api/v1/ps5/home, /live).

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import io
import json
import re
import urllib.parse

from .base import MAX_UPLOAD
from .common import ApiError, Ps5Error
from .net import BodyReader
from .covers import image_kind

# ---------------------------------------------------------------------------
# the home screen: Home Hider (Euphoric-Dev, GPL-3.0) and the live wallpaper of LiveShell (ZiZc3, GPL-3.0) on the
# console. Only their HTTP interfaces are used; none of their code is part of this program.
# ---------------------------------------------------------------------------

HH_PORT = 8090              # Home Hider's menu and API
LIVE_PORT = 9050            # LiveShell's own page (uploads), when Home Hider does not say another one
HOME_ID = re.compile(r'^[A-Za-z0-9_-]{1,40}$')
HOME_TABS = ('games', 'media', 'none')
LIVE_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,115}\.mp4$', re.I)
MAX_HOME_NAME = 64
MAX_HOME_ITEMS = 2000
MAX_LIVE_VIDEOS = 500
MAX_LIVE_VIDEO = 8 << 30    # LiveShell's own limit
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
    """One entry of Home Hider's /api/list in the Studio's form, or None."""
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


def hh_answer(status, data, what='Home Hider'):
    """The JSON answer {ok, ...} of Home Hider or LiveShell: the object, or Ps5Error."""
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

    # -- the home screen through Home Hider and the live wallpaper through LiveShell (both on the saved PS5)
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
                return self._hm_run(self._lv_state)
            if act == 'thumb':
                only('GET')
                p = q.get('path', '')
                if not live_path_ok(p):
                    raise ApiError(400, 'bad-path', 'not a video of LiveShell')
                return self._hm_image('/api/live/thumb?path=' + urllib.parse.quote(p, safe=''),
                                      'no picture of this video yet', 600)
            if act == 'upload':
                only('POST')
                return self._lv_upload(q)
            if act == 'power':
                only('POST')
                on = self._json_body().get('on')
                if not isinstance(on, bool):
                    raise ApiError(400, 'bad-field', 'on must be true or false')
                return self._hm_run(lambda link: self._hm_done(link, '/api/live/power?on=%d' % on, timeout=30))
            if act in ('use', 'delete'):
                only('POST')
                p = self._json_body().get('path')
                if not live_path_ok(p):
                    raise ApiError(400, 'bad-path', 'path: a video of the list')
                return self._hm_run(lambda link: self._lv_act(link, act, p))
        raise ApiError(404, 'not-found', 'no such API route')

    def _hm_run(self, fn):
        """fn(link to Home Hider) -> the answer; problems with the console become {ok: false, reason, message}."""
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
        """A part of the state that older Home Hider versions do not have: its value, or default."""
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
        self.be.log.add('api: home hider %s' % path.split('?')[0])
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
            raise Ps5Error('not-homehider', 'this is not Home Hider')
        out = {'ok': True, 'version': clean_text(st['version'], 40),
               'db': {'ok': db.get('ok') is True, 'error': clean_text(db.get('error'), 300)},
               'arrange': {'on': False}, 'tiles': [], 'folders': [], 'moved': {}}
        if not out['db']['ok']:     # the home-screen database cannot be read: nothing more to ask
            return out
        lst = self._hm_call(link, 'GET', '/api/list', limit=16 << 20)
        if not isinstance(lst.get('tiles'), list):
            raise Ps5Error('bad-response', 'that is not an answer of Home Hider')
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
            raise Ps5Error('bad-response', 'that is not an answer of Home Hider')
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
            raise ApiError(502, 'ps5-rejected', 'Home Hider refused (HTTP %d)' % status)
        if kind not in ('png', 'jpg'):
            raise ApiError(502, 'ps5-bad-response', 'that is not a picture')
        self._cv_image(data, age)

    def _lv_state(self, link):
        j = self._hm_call(link, 'GET', '/api/live')
        st = j.get('state') if isinstance(j.get('state'), dict) else {}
        port = j.get('port')
        if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535:
            port = LIVE_PORT
        videos, seen = [], set()
        raw = st.get('videos') if isinstance(st.get('videos'), list) else []
        for v in map(live_video, raw[:MAX_LIVE_VIDEOS]):
            if v and v['path'] not in seen:
                seen.add(v['path'])
                videos.append(v)
        cur = st.get('current')
        return {'ok': True, 'enabled': j.get('enabled') is True, 'running': j.get('running') is True,
                'version': clean_text(j.get('version'), 40), 'port': port,
                'current': cur if live_path_ok(cur) else '', 'status': clean_text(st.get('status'), 200),
                'videos': videos}

    def _lv_act(self, link, act, path):
        v = next((x for x in self._lv_state(link)['videos'] if x['path'] == path), None)
        if v is None:
            raise ApiError(404, 'not-found', 'LiveShell has no such video')
        if act == 'delete' and not v['internal']:
            raise ApiError(400, 'not-internal', 'only videos on the PS5 itself can be deleted (not on a USB drive)')
        self._hm_call(link, 'POST', '/api/live/%s?path=%s' % ('select' if act == 'use' else 'delete',
                                                             urllib.parse.quote(path, safe='')))
        self.be.log.add('api: live wallpaper %s %s' % (act, v['name']))
        return {'ok': True}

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
        port = LIVE_PORT
        try:
            port = self._lv_state(be.ps5_link(host, be.hh_port))['port']
        except Ps5Error:
            pass        # Home Hider does not answer: LiveShell may still be there on its usual port
        except ApiError as e:
            self._refuse_body(want - len(head), e)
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
