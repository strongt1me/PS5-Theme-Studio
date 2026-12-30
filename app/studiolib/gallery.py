# -*- coding: utf-8 -*-
"""The theme gallery: list, previews, installing a theme and packing one to submit.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import base64
import binascii
import hashlib
import http.client
import json
import os
import re
import shutil
import tempfile
import time
import urllib.error
import zipfile

from .base import CHUNK
from .theme_text import _bad_constant
from .files import Refuse, theme_name_ok
from .common import ApiError
from .net import fetch

# ---------------------------------------------------------------------------
# Theme gallery: a public list of themes (index.json) and the .ztheme files next to it, in PS5 Theme Studio's
# gallery repository. Only that address is read, only paths the list names, and every theme file must have the
# size and SHA-256 the list gives; then it goes through the same import as a .ztheme from the PC.

GALLERY_REPO = 'strongt1me/PS5-Theme-Studio-Gallery'
GALLERY_BASE = 'https://raw.githubusercontent.com/%s/main/' % GALLERY_REPO
GALLERY_PAGE = 'https://github.com/%s' % GALLERY_REPO
GALLERY_MAX_INDEX = 1 << 20
GALLERY_MAX_ITEMS = 500
GALLERY_MAX_THEME = 1 << 30
GALLERY_MAX_PREVIEW = 4 << 20
GALLERY_MAX_FILE = 100 << 20    # a theme to submit: GitHub takes no bigger file (gallery-template/tools/add_theme.py)
MAX_PACKAGE_JSON = 6 << 20      # a submission with its preview (base64)
GALLERY_CACHE_SEC = 300
GALLERY_READ_SEC = 60          # the list or a preview, in all
GALLERY_INSTALL_SEC = 1800     # a theme file, in all
GALLERY_ID = re.compile(r'(?!(?:con|prn|aux|nul|com[1-9]|lpt[1-9])$)[a-z0-9][a-z0-9-]{0,47}')     # no name Windows keeps for itself
GALLERY_PATH = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}(/[A-Za-z0-9][A-Za-z0-9._-]{0,99}){0,3}')
GALLERY_PREVIEW = {'png': ('image/png', (b'\x89PNG\r\n\x1a\n',)), 'jpg': ('image/jpeg', (b'\xff\xd8\xff',)),
                   'jpeg': ('image/jpeg', (b'\xff\xd8\xff',)), 'webp': ('image/webp', (b'RIFF',))}


def gallery_text(v, limit):
    """A line of text from the list: no control characters, at most `limit` characters ('' if not text)."""
    if not isinstance(v, str):
        return ''
    v = ''.join(c for c in v if c.isprintable() or c == ' ')
    return ' '.join(v.split())[:limit]


def gallery_path_ok(v, exts):
    return (isinstance(v, str) and GALLERY_PATH.fullmatch(v) is not None and '..' not in v
            and v.rsplit('.', 1)[-1].lower() in exts)


def gallery_item(e):
    """One entry of index.json -> the entry the Studio gets, or None when it is not usable."""
    if not isinstance(e, dict):
        return None
    gid, file, sha, size = e.get('id'), e.get('file'), e.get('sha256'), e.get('size')
    if not isinstance(gid, str) or not GALLERY_ID.fullmatch(gid):
        return None
    if not gallery_path_ok(file, ('ztheme',)):
        return None
    if not isinstance(sha, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', sha):
        return None
    if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= GALLERY_MAX_THEME:
        return None
    desc = e.get('description')
    if isinstance(desc, dict):
        desc = {k: gallery_text(v, 300) for k, v in list(desc.items())[:12]
                if isinstance(k, str) and re.fullmatch(r'[a-z]{2}', k) and gallery_text(v, 300)}
    else:
        desc = gallery_text(desc, 300)
    preview = e.get('preview')
    added = e.get('added')
    return {'id': gid, 'name': gallery_text(e.get('name'), 60) or gid, 'author': gallery_text(e.get('author'), 60),
            'license': gallery_text(e.get('license'), 40), 'description': desc or '', 'size': size,
            'sha256': sha.lower(), 'file': file,
            'preview': preview if gallery_path_ok(preview, GALLERY_PREVIEW) else '',
            'added': added if isinstance(added, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', added) else ''}


def gallery_items(obj):
    """index.json -> ([usable entries], how many were left out). ValueError when it is no gallery list."""
    if not isinstance(obj, dict) or obj.get('format') != 1 or not isinstance(obj.get('themes'), list):
        raise ValueError('not a gallery list (format 1)')
    out, seen = [], set()
    for e in obj['themes'][:GALLERY_MAX_ITEMS]:
        item = gallery_item(e)
        if item is not None and item['id'] not in seen:
            seen.add(item['id'])
            out.append(item)
    return out, len(obj['themes']) - len(out)


class GalleryApi:
    """/api/v1/gallery."""

    # -- theme gallery (GALLERY_BASE: index.json, the previews and the .ztheme files it names)
    def _api_gallery(self, method, parts, only, q):
        sub = parts[1] if len(parts) > 1 else ''
        if len(parts) > 2:
            raise ApiError(404, 'not-found', 'no such API route')
        if not sub:
            only('GET')
            items, skipped, missing = self._gallery_list(q.get('refresh') == '1')
            if missing:                 # no list in the repository yet: an empty gallery, not an error
                return self._api_send({'source': GALLERY_PAGE, 'items': [], 'skipped': 0, 'missing': True})
            rec, store = self.be.gallery_record(), self.store
            out = []
            for it in items:
                r = rec.get(it['id']) or {}
                have = r.get('theme') if r.get('sha256') == it['sha256'] else ''
                out.append(dict({k: v for k, v in it.items() if k != 'file'}, preview=bool(it['preview']),
                                theme=have if isinstance(have, str) and theme_name_ok(have) and store.exists(have)
                                else ''))
            return self._api_send({'source': GALLERY_PAGE, 'items': out, 'skipped': skipped})
        if sub == 'preview':
            only('GET')
            it = self._gallery_find(q.get('id', ''))
            if not it['preview']:
                raise ApiError(404, 'not-found', 'this theme has no preview')
            mime, magics = GALLERY_PREVIEW[it['preview'].rsplit('.', 1)[-1].lower()]
            data = self._gallery_read(it['preview'], GALLERY_MAX_PREVIEW)
            if not data.startswith(magics) or (mime == 'image/webp' and data[8:12] != b'WEBP'):
                raise ApiError(502, 'gallery-bad', 'the preview is not the picture its name says')
            self._begin(200, mime, len(data), {'Cache-Control': 'private, max-age=%d' % GALLERY_CACHE_SEC,
                                               'X-Content-Type-Options': 'nosniff'})
            self.wfile.write(data)
            return
        if sub == 'package':
            only('POST')
            return self._gallery_package(self._json_body(limit=MAX_PACKAGE_JSON))
        if sub == 'install':
            only('POST')
            gid = self._json_body().get('id')
            it = self._gallery_find(gid if isinstance(gid, str) else '')
            return self._gallery_install(it)
        raise ApiError(404, 'not-found', 'no such API route')

    def _gallery_package(self, body):
        """One ZIP with everything the gallery needs for a theme: the .ztheme, its preview and theme-info.json with
        the entry for index.json. The person attaches it to an issue; tools/add_theme.py --package takes it over."""
        store = self.store
        theme = body.get('theme')
        self._theme_arg(theme if isinstance(theme, str) else '')
        gid = body.get('id')
        if not isinstance(gid, str) or not GALLERY_ID.fullmatch(gid):
            raise ApiError(400, 'bad-id', 'the id: a-z, 0-9 and - only, 48 at most')
        entry = {'id': gid}
        for key, limit in (('name', 60), ('author', 60), ('license', 40)):
            v = body.get(key)
            entry[key] = gallery_text(v, limit)
            if not entry[key] or len(v.strip()) > limit:
                raise ApiError(400, 'bad-field', '%s must be a text of 1 to %d letters' % (key, limit))
        desc, lang = body.get('description') or '', body.get('lang') or 'en'
        if not isinstance(desc, str) or len(desc.strip()) > 300 or lang not in ('en', 'de', 'es', 'fr', 'it'):
            raise ApiError(400, 'bad-field', 'description must be a text of 300 letters at most')
        desc = gallery_text(desc, 300)
        try:
            pic = base64.b64decode(body.get('preview') or '', validate=True)
        except (TypeError, ValueError, binascii.Error):
            pic = b''
        if not pic.startswith(GALLERY_PREVIEW['jpg'][1]) or len(pic) > GALLERY_MAX_PREVIEW:
            raise ApiError(400, 'bad-preview', 'the preview must be a JPEG picture of 4 MB at most')
        err, plan = store.pack_plan(theme)
        if err:
            raise ApiError(400, 'pack-failed', err)
        if plan['missing']:
            raise ApiError(409, 'files-missing', '%d files of the theme are missing' % plan['missing'])
        if plan['size'] > GALLERY_MAX_FILE:
            raise ApiError(413, 'too-large', 'the theme is bigger than 100 MB')
        try:
            pack, size = store.pack_zip(plan)
        except Refuse as e:
            raise ApiError(400, 'pack-failed', str(e))
        with pack, tempfile.TemporaryFile() as tmp:
            digest = hashlib.sha256()
            for chunk in iter(lambda: pack.read(CHUNK), b''):
                digest.update(chunk)
            pack.seek(0)
            entry.update(file='themes/%s.ztheme' % gid, size=size, sha256=digest.hexdigest(),
                         preview='previews/%s.jpg' % gid)
            if desc:
                entry['description'] = desc if lang == 'en' else {lang: desc}
            with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_STORED) as z:
                z.writestr('theme-info.json', json.dumps({'format': 1, 'entry': entry}, ensure_ascii=False, indent=2) + '\n')
                z.writestr(gid + '.jpg', pic)
                with z.open(gid + '.ztheme', 'w') as dst:
                    shutil.copyfileobj(pack, dst, CHUNK)
            total = tmp.seek(0, os.SEEK_END)
            tmp.seek(0)
            self._begin(200, 'application/zip', total, {'Cache-Control': 'no-store',
                        'Content-Disposition': 'attachment; filename="gallery-%s.zip"' % gid})
            shutil.copyfileobj(tmp, self.wfile, CHUNK)

    def _gallery_list(self, refresh=False):
        """-> (entries, left out, missing). The list is read without holding the lock, so a slow answer of the
        repository never holds up the other gallery requests; they keep the cached list meanwhile."""
        be = self.be
        with be.gallery_lock:
            c = be.gallery_cache
            if c and not refresh and time.time() - c[0] < GALLERY_CACHE_SEC:
                return c[1], c[2], c[3]
        try:
            obj = json.loads(self._gallery_read('index.json', GALLERY_MAX_INDEX).decode('utf-8'),
                             parse_constant=_bad_constant)
            items, skipped = gallery_items(obj)
            missing = False
        except ApiError as e:
            if e.code != 'gallery-missing':
                raise
            items, skipped, missing = [], 0, True
        except (ValueError, RecursionError) as e:
            be.log.add('api: gallery list refused: %s' % str(e)[:120])
            raise ApiError(502, 'gallery-bad', 'the gallery list cannot be read')
        with be.gallery_lock:
            be.gallery_cache = (time.time(), items, skipped, missing)
        if skipped:
            be.log.add('api: gallery: %d entries left out (incomplete or wrong)' % skipped)
        return items, skipped, missing

    def _gallery_find(self, gid):
        if not GALLERY_ID.fullmatch(gid or ''):
            raise ApiError(400, 'bad-id', 'that is not a gallery theme')
        for it in self._gallery_list()[0]:
            if it['id'] == gid:
                return it
        raise ApiError(404, 'not-found', 'no such theme in the gallery')

    def _gallery_forget_list(self):
        with self.be.gallery_lock:
            self.be.gallery_cache = None

    def _gallery_open(self, path):
        try:
            return fetch(self.be.gallery_base + path)
        except urllib.error.HTTPError as e:
            e.close()
            if e.code == 404:
                raise ApiError(502, 'gallery-missing', 'the gallery has no %s yet' % path)
            raise ApiError(502, 'gallery-unreachable', 'gallery: HTTP %d' % e.code)
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            raise ApiError(502, 'gallery-unreachable', 'gallery: %s' % getattr(e, 'reason', e))

    @staticmethod
    def _gallery_chunks(resp, limit, seconds):
        """The body of a gallery answer in pieces, at most limit + 1 bytes, and no longer than `seconds` in all (the
        socket's timeout counts each read only, so a server that sends a byte now and then would never end)."""
        end, got = time.monotonic() + seconds, 0
        try:
            while got <= limit:
                if time.monotonic() > end:
                    raise ApiError(502, 'gallery-unreachable', 'gallery: the answer takes too long')
                chunk = resp.read(min(CHUNK, limit + 1 - got))
                if not chunk:
                    return
                got += len(chunk)
                yield chunk
        except (http.client.HTTPException, OSError, ValueError) as e:
            raise ApiError(502, 'gallery-unreachable', 'gallery: %s' % e)

    def _gallery_read(self, path, limit):
        resp = self._gallery_open(path)
        with resp:
            data = b''.join(self._gallery_chunks(resp, limit, GALLERY_READ_SEC))
        if len(data) > limit:
            raise ApiError(502, 'gallery-bad', 'gallery: %s is too big' % path)
        return data

    def _gallery_install(self, it):
        be, store = self.be, self.store
        d = os.path.join(be.data_dir, 'Install')
        try:
            os.makedirs(d, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix='.gallery-', suffix='.part', dir=d)
            os.close(fd)
        except OSError as e:
            be.log.add('api: gallery %s: no temp file: %s' % (it['id'], e))
            raise ApiError(500, 'write-failed', 'the theme could not be written')
        try:
            resp = self._gallery_open(it['file'])
            digest, got = hashlib.sha256(), 0
            with resp:
                try:
                    f = open(tmp, 'wb')
                except OSError as e:
                    be.log.add('api: gallery %s: %s' % (it['id'], e))
                    raise ApiError(500, 'write-failed', 'the theme could not be written')
                with f:
                    for chunk in self._gallery_chunks(resp, it['size'], GALLERY_INSTALL_SEC):
                        digest.update(chunk)
                        try:
                            f.write(chunk)
                        except OSError as e:      # the PC's disk, not the gallery
                            be.log.add('api: gallery %s: %s' % (it['id'], e))
                            raise ApiError(500, 'write-failed', 'the theme could not be written')
                        got += len(chunk)
            if got != it['size'] or digest.hexdigest() != it['sha256']:
                be.log.add('api: gallery %s: the file does not match the list (%d bytes)' % (it['id'], got))
                self._gallery_forget_list()      # the list may have changed meanwhile: read it again next time
                raise ApiError(502, 'gallery-mismatch', 'the file does not match the gallery list')
            stem = it['file'].rsplit('/', 1)[-1]
            err, theme = store.install_file(tmp, stem, '', activate=False)
        finally:
            self._unlink(tmp)
        if err:
            be.log.add('api: gallery %s: %s' % (it['id'], err))
            raise ApiError(400, 'bad-pack', err)
        if not be.gallery_remember(it['id'], it['sha256'], theme):
            be.log.add('api: gallery.json could not be written')
        be.log.add('api: gallery theme %s installed as %s' % (it['id'], theme))
        self._api_send({'theme': theme}, 201)
