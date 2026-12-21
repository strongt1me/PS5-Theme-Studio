# -*- coding: utf-8 -*-
"""SteamGridDB and motionbgs.com: addresses that may be asked.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import http.client
import json
import os
import re
import urllib.error
import urllib.parse

from .common import ApiError
from .net import fetch

SGDB_API = 'https://www.steamgriddb.com/api/v2/'
SGDB_FORMATS = ('2x3', '1x1', '92x43', '16x9', 'logo')
SGDB_IMG = re.compile(r'^https://cdn\d*\.steamgriddb\.com/[A-Za-z0-9/._~%-]+$')
SGDB_MIMES = {'png': 'image/png', 'jpg': 'image/jpeg', 'webp': 'image/webp', 'gif': 'image/gif',
              'webm': 'video/webm', 'mp4': 'video/mp4'}
MBG_SITE = 'https://motionbgs.com/'
LANG_FILE = re.compile(r'^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?\.json$')


def sgdb_search_url(q):
    """-> (url, '') or ('', what is wrong)."""
    term = q.get('q', '')
    if not term or len(term) > 120:
        return '', 'bad name'
    return SGDB_API + 'search/autocomplete/' + urllib.parse.quote(term, safe=''), ''


def sgdb_grids_url(q, anim=None):
    """-> (url, '') or ('', what is wrong); anim None: as the query says (anim=1)."""
    gid, page, fmt = q.get('id', ''), q.get('page', ''), q.get('fmt', '')
    if (not re.fullmatch(r'[0-9]{1,11}', gid) or (page and not re.fullmatch(r'[0-9]{1,6}', page))
            or fmt not in SGDB_FORMATS):
        return '', 'bad game or format'
    if anim is None:
        anim = q.get('anim') == '1'
    kind = '&types=animated&mimes=image/webp,image/png' if anim else '&types=static&mimes=image/png,image/jpeg'
    if fmt == '16x9':
        url = SGDB_API + 'heroes/game/%s?nsfw=false&humor=any&limit=12%s' % (gid, kind)
    elif fmt == 'logo':
        url = SGDB_API + 'logos/game/%s?nsfw=false&humor=any&limit=12%s' % (
            gid, kind if anim else '&types=static&mimes=image/png')
    else:
        dims = {'2x3': '600x900', '92x43': '460x215,920x430'}.get(fmt, '512x512,1024x1024')
        url = SGDB_API + 'grids/game/%s?dimensions=%s&nsfw=false&humor=any&limit=12%s' % (gid, dims, kind)
    return url + ('&page=' + page if page else ''), ''


def sgdb_img_check(url, mimes=SGDB_MIMES):
    """-> (mime, '') for a picture address of the SteamGridDB CDN, or ('', what is wrong)."""
    if not SGDB_IMG.fullmatch(url):
        return '', 'address not allowed'
    tail = url.rsplit('/', 1)[1]
    ext = tail.rsplit('.', 1)[1].lower() if '.' in tail else ''
    ext = 'jpg' if ext == 'jpeg' else ext
    if ext not in mimes:
        return '', 'png or jpg pictures only'
    return mimes[ext], ''


class SgdbApi:
    """The search for covers; the key stays on this PC."""

    # -- SteamGridDB (the key stays on this PC: steamgrid.key, never in an answer, a log, a theme or a backup)
    def _sgdb_key(self):
        return self.be.sgdb_key() or os.environ.get('ZT_SGDB_KEY', '')

    def _api_sgdb(self, method, parts, only, q):
        sub = parts[1] if len(parts) > 1 else ''
        if len(parts) > 2:
            raise ApiError(404, 'not-found', 'no such API route')
        if not sub:
            only('GET')
            return self._api_send({'set': bool(self._sgdb_key())})
        if sub == 'key':
            only('PUT')
            key = self._json_body().get('key')
            key = key.strip() if isinstance(key, str) else None
            if key is None or (key and not re.fullmatch(r'[A-Za-z0-9_-]{1,199}', key)):
                raise ApiError(400, 'bad-key', 'that is not an API key (letters, digits, - and _)')
            if not self.be.sgdb_key_set(key):
                raise ApiError(500, 'write-failed', 'the key could not be saved')
            self.be.log.add('api: SteamGridDB key %s' % ('saved' if key else 'removed'))
            return self._api_send({'set': bool(self._sgdb_key())})
        if sub not in ('search', 'grids', 'img'):
            raise ApiError(404, 'not-found', 'no such API route')
        only('GET')
        if sub == 'img':        # still pictures only: the Studio decodes them in the page
            url = q.get('u', '')
            mime, err = sgdb_img_check(url, {k: v for k, v in SGDB_MIMES.items() if v.startswith('image/')})
            if err:
                raise ApiError(400, 'bad-address', err)
            data = self._sgdb_read(url, '', 32 << 20)
            self._begin(200, mime, len(data), {'Cache-Control': 'private, max-age=3600',
                                               'X-Content-Type-Options': 'nosniff'})
            self.wfile.write(data)
            return
        key = self._sgdb_key()
        if not key:
            raise ApiError(400, 'no-key', 'no SteamGridDB API key yet')
        url, err = sgdb_search_url(q) if sub == 'search' else sgdb_grids_url(q, anim=False)
        if err:
            raise ApiError(400, 'bad-request', err)
        try:
            obj = json.loads(self._sgdb_read(url, key, 4 << 20).decode('utf-8', 'replace'))
        except (ValueError, RecursionError):
            raise ApiError(502, 'upstream-error', 'SteamGridDB did not answer with JSON')
        if not isinstance(obj, (dict, list)):
            raise ApiError(502, 'upstream-error', 'SteamGridDB did not answer with JSON')
        self._api_send(obj)

    @staticmethod
    def _sgdb_read(url, key, limit):
        """The body of a SteamGridDB answer (at most `limit` bytes) or an ApiError 502."""
        try:
            resp = fetch(url, key)
            with resp:
                data = resp.read(limit + 1)
        except urllib.error.HTTPError as e:
            e.close()
            if e.code in (401, 403):
                raise ApiError(502, 'sgdb-key-rejected', 'SteamGridDB did not accept the API key')
            raise ApiError(502, 'upstream-error', 'SteamGridDB: HTTP %d' % e.code)
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            raise ApiError(502, 'upstream-unreachable', 'SteamGridDB: %s' % getattr(e, 'reason', e))
        if len(data) > limit:
            raise ApiError(502, 'upstream-error', 'SteamGridDB: the answer is too big')
        return data
