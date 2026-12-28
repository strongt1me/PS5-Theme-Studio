# -*- coding: utf-8 -*-
"""Covers and tiles of the games on the console (/api/v1/ps5/covers).

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import io
import json
import re
import threading
import urllib.parse

from .theme_text import find_block, line_value, theme_values, unquote
from .files import sniff
from .common import ApiError, Ps5Error

COVER_FORMATS = {'tile': ('1x1', '2x3', '92x43', 'logo'), 'bg': ('16x9',)}
COVER_ROUTES = {'tile': ('/customtile', '/customtiles'), 'bg': ('/custombg', '/custombgs')}
COVER_NAME = re.compile(r'^([A-Za-z]{4}[0-9]{5})_(1x1|2x3|92x43|logo|16x9)_([0-9]{1,6})\.(png|jpe?g)$', re.I)
COVER_NAME_NEW = re.compile(r'^([A-Z]{4}[0-9]{5})_(1x1|2x3|92x43|logo|16x9)_([1-9][0-9]{0,5})\.(png|jpg|jpeg)$')
COVER_FLAGS = ('customTilesOn', 'customBgOn', 'logoOn')
COVER_CHOICES = ('customTileChoice', 'customBgChoice')
CHOICE_ENTRY = {
    'customTileChoice': re.compile(r'^([A-Za-z]{4}[0-9]{5})(?:/(1x1|2x3|92x43|logo))?:([0-9]{1,6})$'),
    'customBgChoice': re.compile(r'^([A-Za-z]{4}[0-9]{5}):([0-9]{1,6})$'),
}
FOCUS_SHAPES = ('', 'vertical', 'steam')
SYS_ICON = re.compile(r'[a-z0-9_]{1,80}')     # the name of a system icon: the payload reads its picture from the console
ICON_ROOTS = ('/user/app/', '/user/appmeta/', '/system_ex/rnps/apps/')
IMAGE_MIME = {'png': 'image/png', 'jpg': 'image/jpeg', 'svg': 'image/svg+xml'}
IMAGE_CSP = "default-src 'none'; style-src 'unsafe-inline'"
MAX_REFUSED_BODY = 256 << 10  # a refused request's body is read away up to this size
MAX_COVER = 12 << 20        # one uploaded picture
MAX_GAMES = 2000
MAX_COVER_NAMES = 5000
COVERS_LOCK = threading.Lock()


def cover_name_ok(kind, name, new=False):
    """A picture file name of this kind (tile / bg); new=True: the stricter form an upload must have."""
    m = (COVER_NAME_NEW if new else COVER_NAME).fullmatch(name) if isinstance(name, str) else None
    return bool(m) and m.group(2).lower() in COVER_FORMATS.get(kind, ())


def icon_path_ok(p):
    return (isinstance(p, str) and 0 < len(p) <= 300 and p.startswith(ICON_ROOTS) and p.endswith('.png')
            and '..' not in p and not re.search(r'[\x00-\x1f\x7f\\?#%]', p))


def image_kind(data):
    """'png', 'jpg' or 'svg' from the first bytes of a picture, '' for anything else."""
    k = sniff(data[:16])
    if k in ('png', 'jpg'):
        return k
    if data[:512].lstrip().startswith((b'<svg', b'<?xml')) and b'<svg' in data[:1024]:
        return 'svg'
    return ''


def clean_choice(key, text):
    """A customTileChoice / customBgChoice text in its plain form ('ID/fmt:n; ID:n'), or None when it is not one."""
    if not isinstance(text, str) or len(text) > 4000:
        return None
    entries = {}
    for part in text.split(';'):
        part = part.strip()
        if not part:
            continue
        m = CHOICE_ENTRY[key].fullmatch(part)
        if not m:
            return None
        gid = m.group(1).upper()
        if key == 'customTileChoice':
            k = gid + ('/' + m.group(2) if m.group(2) else '')
            n = int(m.group(3))
        else:
            k, n = gid, int(m.group(2))
        entries[k] = n          # a repeated game keeps its place, the last number wins
    out = '; '.join('%s:%d' % kv for kv in entries.items())
    return out if len(out) <= 4000 else None


def cover_settings(text):
    """The values of the covers feature in a theme.js text (a missing key = off / empty)."""
    v = dict(theme_values(text))
    out = {k: v.get(k) == 'true' for k in COVER_FLAGS}
    out['tileVertical'] = v.get('tileVertical') == 'true'
    shape = unquote(v.get('focusShape', ''))
    out['focusShape'] = shape if shape in FOCUS_SHAPES else ''
    for k in COVER_CHOICES:
        out[k] = unquote(v.get(k, ''))
    return out


def patch_theme_values(text, values):
    """text with the raw values of {key: raw} put into the THEME block and every other byte unchanged;
    None when there is no block or a key has no line in it."""
    b = find_block(text, 'var THEME')
    if not b:
        return None
    start, end = b
    lines, seen = [], set()
    for line in text[start:end].split('\n'):
        r = line_value(line)
        if r and r[0] in values:
            line = line[:r[1]] + values[r[0]] + line[r[1] + r[2]:]
            seen.add(r[0])
        lines.append(line)
    if seen != set(values):
        return None
    return text[:start] + '\n'.join(lines) + text[end:]


class CoversApi:
    """The games of the console, the pictures they can show and the settings that pick them."""

    # -- covers: the games of the console, the pictures they can show and the settings that pick them
    def _api_covers(self, method, parts, only, q):
        sub, rest = parts[1], parts[2:]
        if sub == 'games' and not rest:
            only('GET')
            return self._cv_games()
        if sub == 'icon' and not rest:
            only('GET')
            return self._cv_icon(q)
        if sub == 'sysicon' and not rest:
            only('GET')
            return self._cv_sysicon(q)
        if sub == 'covers':
            if not rest:
                only('GET')
                return self._cv_list()
            if rest == ['file']:
                only('GET', 'POST', 'DELETE')
                if method == 'POST':
                    return self._cv_upload(q)
                kind, name = self._cv_args(q)
                return self._cv_get(kind, name) if method == 'GET' else self._cv_delete(kind, name)
            if rest == ['settings']:
                only('PUT')
                return self._cv_settings()
        raise ApiError(404, 'not-found', 'no such API route')

    def _cv_args(self, q, new=False, want=None):
        """(kind, name) of a picture from the query; `want` = a request body still to be read away."""
        kind, name = q.get('kind', ''), q.get('name', '')
        err = None
        if kind not in COVER_FORMATS:
            err = ApiError(400, 'bad-kind', 'kind must be tile or bg')
        elif not cover_name_ok(kind, name, new):
            err = ApiError(400, 'bad-name', 'not a picture name of this kind (<TITLEID>_<format>_<n>.png)')
        if err:
            if want is not None:
                self._refuse_body(want, err)
            raise err
        return kind, name

    def _cv_rejected(self, status, data):
        text = re.sub(r'[\x00-\x1f\x7f]', ' ', data.decode('utf-8', 'replace'))[:300]
        return self._api_send({'ok': False, 'reason': 'rejected', 'status': status, 'message': text})

    def _cv_bad(self, text='that is not a ZhiThemes answer'):
        return self._api_send({'ok': False, 'reason': 'bad-response', 'message': text})

    @staticmethod
    def _cv_names(data, kind):
        """The picture names of a /customtiles or /custombgs answer: a sorted list, or None."""
        try:
            obj = json.loads(data.decode('utf-8', 'replace'))
        except (ValueError, RecursionError):
            return None
        if not isinstance(obj, list):
            return None
        return sorted({n for n in obj[:MAX_COVER_NAMES * 2] if cover_name_ok(kind, n)})[:MAX_COVER_NAMES]

    def _cv_games(self):
        be = self.be
        host, port = be.ps5_target({})
        try:
            status, data = be.ps5_link(host, port).request('GET', '/games', limit=8 << 20)
        except Ps5Error as e:
            return self._ps5_fail(e, host=host, port=port)
        if status != 200:
            return self._cv_rejected(status, data)
        try:
            obj = json.loads(data.decode('utf-8', 'replace'))
        except (ValueError, RecursionError):
            obj = None
        if not isinstance(obj, list):
            return self._cv_bad()
        games, seen = [], set()
        for g in obj[:MAX_GAMES]:
            gid = g.get('id') if isinstance(g, dict) else None
            if not isinstance(gid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,32}', gid) or gid in seen:
                continue
            seen.add(gid)
            name = g.get('name') if isinstance(g.get('name'), str) else ''
            name = re.sub(r'[\x00-\x1f\x7f]', '', name)[:200] or gid
            icon = g.get('icon')
            games.append({'id': gid, 'name': name, 'icon': icon if icon_path_ok(icon) else '',
                          'space': 'media' if g.get('space') == 'media' else 'game'})
        self._api_send({'ok': True, 'games': games})

    def _cv_icon(self, q):
        p = q.get('p', '')
        if not icon_path_ok(p):
            raise ApiError(400, 'bad-path', 'app icons only')
        data = self._cv_fetch('/icon?p=' + urllib.parse.quote(p, safe='/'), 'no such icon', 4 << 20,
                              ('png', 'jpg', 'svg'))
        self._cv_image(data, 300)

    def _cv_sysicon(self, q):
        """The console's own picture of a system icon (Systemsymbole page). It is only passed on, never stored."""
        name = q.get('name', '')
        if not SYS_ICON.fullmatch(name):
            raise ApiError(400, 'bad-name', 'not a system icon name')
        data = self._cv_fetch('/sysicon?name=' + name, 'no such icon on this firmware', 4 << 20, ('png', 'jpg', 'svg'))
        self._cv_image(data, 86400)

    def _cv_fetch(self, path, missing, limit, kinds):
        """A picture from the console: its bytes, or an ApiError (404 / 502). The answer must be a picture of `kinds`."""
        be = self.be
        host, port = be.ps5_target({})
        try:
            status, data = be.ps5_link(host, port).request('GET', path, limit=limit)
        except Ps5Error as e:
            raise ApiError(502, 'ps5-' + e.reason, e.message)
        if status == 404:
            raise ApiError(404, 'not-found', missing)
        if status != 200:
            raise ApiError(502, 'ps5-rejected', 'the PS5 refused (HTTP %d)' % status)
        if image_kind(data) not in kinds:
            raise ApiError(502, 'ps5-bad-response', 'that is not a picture')
        return data

    def _cv_image(self, data, age):
        self._begin(200, IMAGE_MIME[image_kind(data)], len(data),
                    {'Cache-Control': 'private, max-age=%d' % age, 'X-Content-Type-Options': 'nosniff',
                     'Content-Security-Policy': IMAGE_CSP})
        self.wfile.write(data)

    def _cv_list(self):
        be = self.be
        host, port = be.ps5_target({})
        try:
            link = be.ps5_link(host, port)
            status, data = link.request('GET', COVER_ROUTES['tile'][1], limit=4 << 20)
            if status != 200:
                return self._cv_rejected(status, data)
            tiles = self._cv_names(data, 'tile')
            status, data = link.request('GET', COVER_ROUTES['bg'][1], limit=4 << 20)
            if status == 404:          # a module without custom backgrounds
                bgs = []
            elif status != 200:
                return self._cv_rejected(status, data)
            else:
                bgs = self._cv_names(data, 'bg')
            status, data = link.request('GET', '/theme.js', limit=16 << 20)
        except Ps5Error as e:
            return self._ps5_fail(e, host=host, port=port)
        if tiles is None or bgs is None:
            return self._cv_bad()
        if status != 200:
            return self._cv_rejected(status, data)
        text = data.decode('utf-8', 'surrogateescape')
        if find_block(text, 'var THEME') is None:
            return self._cv_bad('that is not a ZhiThemes theme.js')
        self._api_send({'ok': True, 'tiles': tiles, 'bgs': bgs, 'settings': cover_settings(text)})

    def _cv_get(self, kind, name):
        data = self._cv_fetch('%s?name=%s' % (COVER_ROUTES[kind][0], urllib.parse.quote(name, safe='')),
                              'no such picture on the PS5', 32 << 20, ('png', 'jpg'))
        self._cv_image(data, 3600)

    def _cv_upload(self, q):
        be = self.be
        want = self._want()
        kind, name = self._cv_args(q, new=True, want=want)
        if want == 0:
            raise ApiError(400, 'empty', 'the picture is empty')
        if want > MAX_COVER:
            self._refuse_body(want, ApiError(413, 'too-large', 'a picture can be 12 MB at most'))
        data = self._body(want)
        if len(data) != want:
            raise ApiError(400, 'incomplete', 'the picture did not arrive whole')
        ext = name.rsplit('.', 1)[1]
        if sniff(data[:16]) != ('png' if ext == 'png' else 'jpg'):
            raise ApiError(400, 'bad-picture', 'the file is not a %s picture' % ('PNG' if ext == 'png' else 'JPEG'))
        host, port = be.ps5_target({})
        try:
            status, resp = be.ps5_link(host, port).request(
                'POST', '%s?name=%s' % (COVER_ROUTES[kind][0], urllib.parse.quote(name, safe='')),
                body=io.BytesIO(data), size=len(data), timeout=30, read_timeout=120)
        except Ps5Error as e:
            return self._ps5_fail(e, host=host, port=port)
        if status != 200:
            return self._cv_rejected(status, resp)
        be.log.add('api: picture %s (%d bytes) sent to %s:%d' % (name, len(data), host, port))
        self._api_send({'ok': True, 'name': name, 'bytes': len(data)})

    def _cv_delete(self, kind, name):
        be = self.be
        host, port = be.ps5_target({})
        try:
            status, data = be.ps5_link(host, port).request(
                'POST', '%s/delete?name=%s' % (COVER_ROUTES[kind][0], urllib.parse.quote(name, safe='')), size=0)
        except Ps5Error as e:
            return self._ps5_fail(e, host=host, port=port)
        if status == 404:
            raise ApiError(404, 'not-found', 'no such picture on the PS5')
        if status != 200:
            return self._cv_rejected(status, data)
        be.log.add('api: picture %s deleted on %s:%d' % (name, host, port))
        self._api_send({'ok': True})

    def _cv_settings(self):
        be = self.be
        body = self._json_body()
        updates, reload = {}, True
        for k, v in body.items():
            if k == 'reload':
                if not isinstance(v, bool):
                    raise ApiError(400, 'bad-field', 'reload must be true or false')
                reload = v
            elif k in COVER_FLAGS:
                if not isinstance(v, bool):
                    raise ApiError(400, 'bad-field', '%s must be true or false' % k)
                updates[k] = 'true' if v else 'false'
            elif k in COVER_CHOICES:
                c = clean_choice(k, v)
                if c is None:
                    raise ApiError(400, 'bad-choice', '%s: entries like PPSA01528/2x3:2, separated by ; (4000 letters '
                                                      'at most)' % k)
                updates[k] = "'" + c + "'"
            else:
                raise ApiError(400, 'bad-field', 'not a setting of the covers')
        host, port = be.ps5_target({})
        written = reloaded = False
        warning = ''
        with COVERS_LOCK:
            try:
                link = be.ps5_link(host, port)
                status, data = link.request('GET', '/theme.js', limit=16 << 20)
                if status != 200:
                    return self._cv_rejected(status, data)
                text = data.decode('utf-8', 'surrogateescape')
                if find_block(text, 'var THEME') is None:
                    return self._cv_bad('that is not a ZhiThemes theme.js')
                if updates:
                    patched = patch_theme_values(text, updates)
                    if patched is None:
                        return self._api_send({'ok': False, 'reason': 'unsupported',
                                               'message': 'this ZhiThemes version has no settings for custom pictures'})
                    if patched != text:
                        raw = patched.encode('utf-8', 'surrogateescape')
                        status, data = link.request('POST', '/theme.js', body=io.BytesIO(raw), size=len(raw),
                                                    timeout=30, read_timeout=60)
                        if status != 200:
                            return self._cv_rejected(status, data)
                        written, text = True, patched
                        be.log.add('api: covers settings written to %s:%d (%s)' % (host, port, ', '.join(sorted(updates))))
                if reload:
                    try:
                        status, _ = link.request('POST', '/reload', size=0)
                        reloaded = status == 200
                        if not reloaded:
                            warning = 'the PS5 did not reload the Home (HTTP %d)' % status
                    except Ps5Error as e:
                        warning = 'the settings are saved, but the Home was not reloaded: ' + e.message
                try:        # read after write: what the console has now
                    status, data = link.request('GET', '/theme.js', limit=16 << 20)
                    if status == 200 and find_block(data.decode('utf-8', 'surrogateescape'), 'var THEME'):
                        text = data.decode('utf-8', 'surrogateescape')
                except Ps5Error:
                    pass
            except Ps5Error as e:
                return self._ps5_fail(e, host=host, port=port)
        out = {'ok': True, 'settings': cover_settings(text), 'reloaded': reloaded, 'written': written}
        if warning:
            out['warning'] = warning
        self._api_send(out)
