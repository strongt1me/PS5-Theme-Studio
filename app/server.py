#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PS5 Theme Studio: local backend for the ZhiThemes web editor (no PS5 needed).

Based on ZhiThemes by Zhi (https://github.com/itsRealZhi/ZhiThemes, GPL-3.0):
derived from theme/editor_mock_server.py and modelled on the payload's
zt_theme_json.cpp, zt_install.cpp, zt_storage.cpp, homeui_js_inject.cpp and
theme_web.cpp. This is a MODIFIED version, not the original ZhiThemes; the
author attribution "ZhiThemes by Zhi" must stay (see NOTICE and LICENSE).

Usage: python -I server.py [--port 4444] [--data DIR] [--studio DIR] [--allow-loopback-ps5] [--open [BROWSER]]
  editor.html and theme.js are read from next to this file; DIR defaults to
  ..\\data, the Studio (the web app that talks to /api/v1) to ..\\studio.
  The server only listens on 127.0.0.1. --open (Start-Studio.bat) opens the Studio
  once the server listens, and takes another port when the one asked for is taken.

Pages:
  /          the Studio (studio/index.html; its css/ js/ data/ files are served from the root);
             without a studio folder: the classic editor
  /classic   the classic ZhiThemes editor (app/editor.html), all its routes unchanged
  /api/v1/   the Studio's REST API (themes, assets, thumbnails, prefs, backup, PS5 link)

The code is in studiolib/, one file for each subject; this file puts the parts together and answers the requests.

Storage (like /user/data/ZhiThemes on the PS5):
  DIR/Themes/<Name>/theme.json (+ wallpapers/ icons/ fonts/), DIR/Assets/...,
  DIR/active_theme.txt, DIR/steamgrid.key, DIR/Logs/, DIR/Thumbs/, DIR/prefs.json, DIR/ps5.json
"""
import argparse
import contextlib
import http.client
import http.server
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

# python -I and the Python of the release ZIP leave this file's folder out of the search path
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from studiolib.base import (  # noqa: E402
    APP_DIR, CHUNK, FORK_NAME, KINDS, MAX_BODY, MAX_UPLOAD, ZT_AUTHOR, ZT_BUILD, ZT_HOME, ZT_NAME, ZT_VERSION)
from studiolib.theme_text import _bad_constant, json_quote, values_of_text  # noqa: E402
from studiolib.files import (  # noqa: E402
    Refuse, allowed_types, list_files, read_text_file, replace_retry, temp_beside, theme_name_ok, upload_name_ok,
    write_atomic)
from studiolib.common import (  # noqa: E402
    ApiError, MAX_API_JSON, MAX_PREFS, REPORT_LINES, STUDIO_CSP, mime_of, parse_range, private_text,
    settings_to_values)
from studiolib.net import CountedInput, CountedOutput, fetch  # noqa: E402
from studiolib.ps5 import Ps5Api  # noqa: E402
from studiolib.demo import games_json, measures  # noqa: E402
from studiolib.covers import CoversApi, MAX_REFUSED_BODY  # noqa: E402
from studiolib.home import HH_PORT, LIVE_PORT, HomeApi  # noqa: E402
from studiolib.bootsound import BootSoundApi  # noqa: E402
from studiolib.sgdb import LANG_FILE, MBG_SITE, SgdbApi, sgdb_grids_url, sgdb_img_check, sgdb_search_url  # noqa: E402
from studiolib.gallery import GALLERY_BASE, GalleryApi  # noqa: E402
from studiolib.library import LibraryApi, STORE_ERRORS  # noqa: E402
from studiolib.backend import (  # noqa: E402
    Backend, STUDIO_RELEASE_PAGE, STUDIO_UPDATE_URL, UPDATE_EVERY_SEC, UPDATE_MAX, UPDATE_RETRY_SEC,
    UPDATE_VERSION, _version_key)
# not used here: for the tests and tools, which take the server as one module
from studiolib.base import MAX_ENTRIES, PACK_PERSONAL  # noqa: E402,F401
from studiolib.theme_text import clamp_number, field_bounds, safe_value, theme_values  # noqa: E402,F401
from studiolib.files import file_name_ok, theme_safe, upload_name  # noqa: E402,F401
from studiolib.common import MAX_ASSET_UPLOAD, MAX_THUMB  # noqa: E402,F401
from studiolib.ps5 import default_scan_hosts, ps5_sysinfo  # noqa: E402,F401
from studiolib.covers import MAX_COVER, clean_choice, cover_name_ok, cover_settings, patch_theme_values  # noqa: E402,F401
from studiolib.sgdb import SGDB_API  # noqa: E402,F401
from studiolib.gallery import (  # noqa: E402,F401
    GALLERY_ID, GALLERY_MAX_INDEX, GALLERY_MAX_PREVIEW, GALLERY_MAX_THEME, GALLERY_PAGE, GALLERY_PREVIEW,
    GALLERY_READ_SEC, gallery_item, gallery_items)
from studiolib.backend import STUDIO_REPO  # noqa: E402,F401

STUDIO_VERSION = '1.0.14'
API_PREFIX = '/api/v1'


class ApiMixin(Ps5Api, CoversApi, HomeApi, BootSoundApi, SgdbApi, GalleryApi, LibraryApi):
    """The Studio's REST API (/api/v1): JSON in, JSON out, errors as {"error": text, "code": slug}."""

    # -- plumbing
    def _api_send(self, obj, status=200, extra=None):
        # 'replace': console text read with surrogateescape (not UTF-8) must not turn into a 400
        data = json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode('utf-8', 'replace')
        self._begin(status, 'application/json; charset=utf-8', len(data),
                    dict({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'}, **(extra or {})))
        self.wfile.write(data)

    def _api_error(self, status, code, message, extra=None):
        self._api_send({'error': message, 'code': code}, status, extra)

    def _want(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            raise ApiError(400, 'bad-request', 'bad Content-Length header')
        if n < 0:
            raise ApiError(400, 'bad-request', 'bad Content-Length header')
        return n

    def _refuse_body(self, want, err):
        """Say no to a request whose body is still on its way: read it away first, so the answer arrives."""
        if want <= MAX_UPLOAD:
            self._drain(want)
        else:
            self.close_connection = True
        raise err

    def _json_body(self, required=True, limit=MAX_API_JSON):
        want = self._want()
        if want > limit:
            self._refuse_body(want, ApiError(413, 'too-large', 'the request is too big'))
        raw = self._body(want)
        if len(raw) != want:
            raise ApiError(400, 'incomplete', 'the request did not arrive whole')
        if not raw.strip():
            if required:
                raise ApiError(400, 'bad-json', 'a JSON object is required')
            return {}
        try:
            obj = json.loads(raw.decode('utf-8'), parse_constant=_bad_constant)
        except (ValueError, RecursionError):
            raise ApiError(400, 'bad-json', 'the body is not valid JSON')
        if not isinstance(obj, dict):
            raise ApiError(400, 'bad-json', 'a JSON object is required')
        return obj

    def _theme_arg(self, name, want=None):
        """A theme that exists (ApiError 400 / 404); `want` = a request body still to be read away."""
        err = None
        if not theme_name_ok(name):
            err = ApiError(400, 'invalid-name', STORE_ERRORS['invalid-name'][1])
        elif not self.store.exists(name):
            err = ApiError(404, 'not-found', 'no theme ' + name)
        if err:
            if want is not None:
                self._refuse_body(want, err)
            raise err
        return name

    def _store_error(self, slug, name=''):
        status, text = STORE_ERRORS.get(slug, (500, slug))
        if slug in ('exists', 'not-found') and name:
            text = ('a theme called %s already exists' if slug == 'exists' else 'no theme %s') % name
        return ApiError(status, slug, text)

    def _field(self, body, key, limit, multiline=False):
        v = body.get(key)
        if v is None:
            return None
        bad = '\x00-\x08\x0b\x0c\x0e-\x1f' if multiline else '\x00-\x1f'
        if not isinstance(v, str) or len(v) > limit or re.search('[' + bad + ']', v):
            raise ApiError(400, 'bad-field', '%s must be a text of %d letters at most' % (key, limit))
        return v

    def _settings(self, body, required):
        if 'settings' not in body:
            if required:
                raise ApiError(400, 'bad-settings', 'settings (an object) is required')
            return None, 0
        if not isinstance(body['settings'], dict):
            raise ApiError(400, 'bad-settings', 'settings must be an object')
        return settings_to_values(body['settings'])

    def _recv_temp(self, want, prefix):
        d = os.path.join(self.be.data_dir, 'Install')
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=prefix, suffix='.part', dir=d)
        os.close(fd)
        got = 0
        try:
            with open(tmp, 'wb') as f:
                while got < want:
                    chunk = self.rfile.read(min(CHUNK, want - got))
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
        except OSError:
            self._unlink(tmp)
            raise ApiError(500, 'write-failed', 'the upload could not be written')
        if got != want:
            self._unlink(tmp)
            raise ApiError(400, 'incomplete', 'the upload did not arrive whole')
        return tmp

    @staticmethod
    def _unlink(path):
        try:
            os.remove(path)
        except OSError:
            pass

    def _send_ranged(self, path, ctype, extra=None):
        """A file with HTTP Range support (206 / 416), so <video> and <audio> can seek."""
        try:
            st = os.stat(path)
        except OSError:
            raise ApiError(404, 'not-found', 'no such file')
        size = st.st_size
        hdr = {'Cache-Control': 'no-cache', 'Accept-Ranges': 'bytes', 'X-Content-Type-Options': 'nosniff',
               # a theme file opened in its own tab is shown, never run (an SVG with a script)
               'Content-Security-Policy': "default-src 'none'; img-src 'self'; media-src 'self'; style-src 'unsafe-inline'; sandbox",
               'Last-Modified': time.strftime('%a, %d %b %Y %H:%M:%S GMT', time.gmtime(st.st_mtime))}
        hdr.update(extra or {})
        rng = parse_range(self.headers.get('Range'), size)
        if rng == 'bad':
            raise ApiError(416, 'range-not-satisfiable', 'that part of the file does not exist',
                           {'Content-Range': 'bytes */%d' % size})
        if rng is None:
            first, last, code = 0, size - 1, 200
        else:
            first, last = rng
            code = 206
            hdr['Content-Range'] = 'bytes %d-%d/%d' % (first, last, size)
        self._begin(code, ctype, max(last - first + 1, 0), hdr)
        self._stream(path, st, first, last + 1)

    def _stream(self, path, st, at, end, grows=False):
        """The bytes from `at` to `end` of a file. The file is open only while a part is read, never while the browser
        is waited for: a video being played (its connection can stand still for minutes) must not keep the theme from
        being renamed or deleted. When the file changes or goes, the answer ends early and the connection closes. grows:
        a log, which gets new lines at its end meanwhile."""
        while at < end:
            try:
                with open(path, 'rb') as f:
                    now = os.fstat(f.fileno())
                    if now.st_size < st.st_size if grows else (now.st_size, now.st_mtime_ns) != (st.st_size, st.st_mtime_ns):
                        break
                    f.seek(at)
                    chunk = f.read(min(CHUNK, end - at))
            except OSError:
                break
            if not chunk:
                break
            self.wfile.write(chunk)
            at += len(chunk)

    # -- routing
    def _api(self, method, path, q):
        try:
            self._api_route(method, path, q)
        except ApiError as e:
            if self._started:
                self.close_connection = True
            else:
                self._api_error(e.status, e.code, e.message, e.headers)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            raise
        except ValueError as e:
            if not self._started:
                self._api_error(400, 'bad-request', str(e))
        except OSError as e:    # a file another program holds, a full disk: say which file, never answer without it
            self.be.log.add('api: %s %s failed: %s' % (method, path, e))
            if not self._started:
                self._api_error(500, 'file-error', 'a file could not be read or written: %s (%s)'
                                % (os.path.basename(str(e.filename or '')) or '?', e.strerror or e.errno))
        except Exception as e:  # keep the server alive whatever a request does
            self.be.log.add('api: %s %s failed: %s: %s' % (method, path, type(e).__name__, e))
            if not self._started:
                self._api_error(500, 'internal', 'internal error')

    def _api_route(self, method, path, q):
        parts = []
        for p in path[len(API_PREFIX):].split('/'):
            if not p:
                continue
            d = urllib.parse.unquote(p)
            if '/' in d or '\\' in d or '\x00' in d:
                raise ApiError(400, 'bad-path', 'bad path')
            parts.append(d)
        n = len(parts)

        def only(*methods):
            if method not in methods:
                raise ApiError(405, 'method-not-allowed', 'method not allowed here', {'Allow': ', '.join(methods)})
        if n == 0 or parts == ['info']:
            only('GET')
            return self._api_send(self._api_info())
        head = parts[0]
        if head == 'themes':
            if n == 1:
                only('GET', 'POST')
                if method == 'GET':
                    return self._api_send(self.store.summaries())
                return self._api_theme_create()
            name = parts[1]
            if n == 2:
                only('GET', 'PUT', 'DELETE')
                if method == 'GET':
                    return self._api_send(self.store.detail(self._theme_arg(name)))
                if method == 'PUT':
                    return self._api_theme_put(name)
                return self._api_theme_delete(name)
            sub = parts[2]
            if n == 3 and sub in ('duplicate', 'rename'):
                only('POST')
                return self._api_theme_dup(name) if sub == 'duplicate' else self._api_theme_rename(name)
            if n == 3 and sub == 'pack':
                only('GET')
                return self._api_pack(name, q)
            if n == 3 and sub == 'thumb':
                only('GET', 'PUT', 'DELETE')
                return self._api_thumb(method, name)
            if sub == 'assets' and n == 4:
                only('POST')
                return self._api_asset_post(name, parts[3], q)
            if sub == 'assets' and n == 5:
                only('GET', 'DELETE')
                return self._api_asset_get(name, parts[3], parts[4]) if method == 'GET' \
                    else self._api_asset_delete(name, parts[3], parts[4])
            raise ApiError(404, 'not-found', 'no such API route')
        if head == 'import' and n == 1:
            only('POST')
            return self._api_import(q)
        if head == 'prefs' and n == 1:
            only('GET', 'PUT')
            if method == 'GET':
                return self._api_send(self.be.prefs_get())
            obj = self._json_body(limit=MAX_PREFS)
            if not self.be.prefs_put(obj):
                raise ApiError(500, 'write-failed', 'the preferences could not be saved')
            return self._api_send(obj)
        if head == 'backup' and n == 1:
            only('GET')
            return self._api_backup(q)
        if head == 'restore' and n == 1:
            only('POST')
            return self._api_restore()
        if head == 'report' and n == 1:
            only('GET')
            return self._api_send(self._api_report())
        if head == 'update' and n == 1:
            only('GET')
            return self._api_send(self._api_update(q.get('refresh') == '1'))
        if head == 'ps5':
            return self._api_ps5(method, parts, only, q)
        if head == 'sgdb':
            return self._api_sgdb(method, parts, only, q)
        if head == 'gallery':
            return self._api_gallery(method, parts, only, q)
        raise ApiError(404, 'not-found', 'no such API route')

    def _api_info(self):
        be = self.be
        return {'app': 'studio', 'apiVersion': 1, 'version': STUDIO_VERSION, 'dataDir': be.data_dir,
                'themes': len(be.store.theme_names()), 'canPushToPS5': True, 'fork': FORK_NAME,
                'engine': {'name': ZT_NAME, 'author': ZT_AUTHOR, 'version': ZT_VERSION, 'home': ZT_HOME}}

    # -- a newer version of the Studio (data/update.json keeps the last look, so a restart does not ask again)
    def _api_update(self, refresh=False):
        be = self.be
        out = {'enabled': bool(be.update_url), 'current': STUDIO_VERSION, 'latest': '', 'newer': False, 'page': '',
               'checked': 0, 'error': ''}
        if not be.update_url:
            return out
        path = os.path.join(be.data_dir, 'update.json')
        with be.update_lock:
            try:
                last = json.loads(read_text_file(path, 4096) or '{}')
                last = last if isinstance(last, dict) else {}
            except (ValueError, OSError):
                last = {}
            checked = last.get('checked') if isinstance(last.get('checked'), int) else 0
            latest = last.get('latest') if isinstance(last.get('latest'), str) else ''
            wait = UPDATE_EVERY_SEC if latest else UPDATE_RETRY_SEC
            now = int(time.time())
            if refresh or not 0 <= now - checked < wait:
                got, error = self._update_fetch()
                if got:
                    latest = got
                checked = now
                with be.conf_lock:
                    write_atomic(path, json.dumps({'checked': checked, 'latest': latest}))
                out['error'] = error
        if latest and UPDATE_VERSION.fullmatch(latest):
            out.update(latest=latest, page=STUDIO_RELEASE_PAGE % latest,
                       newer=_version_key(latest) > _version_key(STUDIO_VERSION))
        out['checked'] = checked
        return out

    def _update_fetch(self):
        """-> (version, error): the version the update manifest names, or '' and why not"""
        try:
            with fetch(self.be.update_url, timeout=10) as r:
                data = r.read(UPDATE_MAX + 1)
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            self.be.log.add('api: looking for a newer version failed: %s' % str(getattr(e, 'reason', e))[:120])
            return '', 'unreachable'
        if len(data) > UPDATE_MAX:
            return '', 'too-big'
        try:
            obj = json.loads(data.decode('utf-8'), parse_constant=_bad_constant)
        except (ValueError, RecursionError):
            obj = None
        v = obj.get('version') if isinstance(obj, dict) else None
        if not isinstance(v, str) or not UPDATE_VERSION.fullmatch(v):
            return '', 'bad-answer'
        return v, ''

    # -- a problem report the person sends themself (the Studio sends nothing)
    def _api_report(self):
        be = self.be
        prefs = be.prefs_get()
        lines = ['PS5 Theme Studio %s: problem report' % STUDIO_VERSION,
                 'time: ' + time.strftime('%Y-%m-%d %H:%M:%S'), 'engine: %s %s build %d' % (ZT_NAME, ZT_VERSION, ZT_BUILD),
                 'system: %s' % platform.platform(), 'python: %s (%s)' % (platform.python_version(), platform.machine()),
                 'language: %s, look: %s' % (prefs.get('lang') or '-', prefs.get('appearance') or '-'),
                 'themes: %d' % len(be.store.theme_names()),
                 'console set: %s' % ('yes' if be.ps5_config().get('host') else 'no'), '', 'last log lines:']
        log = be.log.recent(REPORT_LINES)
        return {'text': private_text('\n'.join(lines + (log or ['(none)'])), [be.data_dir]) + '\n'}

class Handler(ApiMixin, http.server.BaseHTTPRequestHandler):
    server_version = 'PS5ThemeCreator'
    sys_version = ''
    # connections are kept and used again (HTTP/1.1): with one per file a slower PC refused some of the Studio's many
    # files, and a busy one ran out of network buffers. _dispatch closes the ones that cannot be used again.
    protocol_version = 'HTTP/1.1'
    disable_nagle_algorithm = True   # header and body are two writes: the second must not wait for the first's receipt
    timeout = 300                    # for one read or write of a request
    idle_timeout = 60                # for the next request on a kept connection

    # -- plumbing
    @property
    def be(self):
        return self.server.backend

    @property
    def store(self):
        return self.server.backend.store

    def log_message(self, *args):
        pass

    def _begin(self, code, ctype, length=None, extra=None):
        if code >= 400:
            self._read_away()
        self._started = True
        self._owed = 0 if code == 304 else length
        if self._owed is None:
            self.close_connection = True   # only the end of the connection tells the end of this answer
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        if not extra or 'X-Content-Type-Options' not in extra:
            self.send_header('X-Content-Type-Options', 'nosniff')
        if length is not None:
            self.send_header('Content-Length', str(length))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        if self.close_connection:
            self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.sent = 0

    def _send(self, code, body, ctype='text/plain; charset=utf-8', extra=None):
        data = body.encode('utf-8') if isinstance(body, str) else body
        self._begin(code, ctype, len(data), extra)
        self.wfile.write(data)

    def _json(self, body, code=200):
        self._send(code, body, 'application/json')

    def _send_file(self, path, ctype='application/octet-stream', extra=None, grows=False):
        try:
            with open(path, 'rb') as f:     # to be opened at all, not only to be there
                st = os.fstat(f.fileno())
        except OSError:
            return self._send(404, 'no such file')
        self._begin(200, ctype, st.st_size, dict({'Cache-Control': 'no-store'}, **(extra or {})))
        self._stream(path, st, 0, st.st_size, grows)

    def _allowed_origins(self):
        port = self.server.server_address[1]
        return {'http://127.0.0.1:%d' % port, 'http://localhost:%d' % port}

    def _host_ok(self):
        host = self.headers.get('Host')
        if host is None:
            return True
        port = self.server.server_address[1]
        return host.lower() in ('127.0.0.1:%d' % port, 'localhost:%d' % port, '[::1]:%d' % port)

    def _origin_ok(self):
        origin = self.headers.get('Origin')
        return origin is None or origin in self._allowed_origins()

    def _body(self, want):
        got = bytearray()
        while len(got) < want:
            chunk = self.rfile.read(min(CHUNK, want - len(got)))
            if not chunk:
                break
            got += chunk
        return bytes(got)

    def _drain(self, want):
        while want > 0:
            chunk = self.rfile.read(min(CHUNK, want))
            if not chunk:
                break
            want -= len(chunk)

    def _read_away(self):
        """Before an error answer: what is left of a small body nobody read is read away, so the client gets
        the answer and not a reset connection (seen on Windows: closing over unread bytes sends a reset that
        can drop the answer). With more left, or when that fails, the connection closes after the answer."""
        got = getattr(self.rfile, 'got', None)
        if got is None:
            return
        try:
            want = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            want = 0
        left = want - got
        if left <= 0:
            return
        if left <= MAX_REFUSED_BODY:
            try:
                self._drain(left)
            except OSError:
                pass
            if self.rfile.got >= want:
                return
        self.close_connection = True

    def _recv_to(self, dest, want):
        """The body to dest while it arrives (never whole in memory): written to a temp file, then renamed."""
        fd, tmp = temp_beside(dest, '.part')
        os.close(fd)
        got = 0
        ok = True
        try:
            with open(tmp, 'wb') as f:
                while got < want:
                    chunk = self.rfile.read(min(CHUNK, want - got))
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                f.flush()
                os.fsync(f.fileno())
        except OSError:
            ok = False
            self._drain(want - got)
        ok = ok and got == want
        if ok:
            try:
                replace_retry(tmp, dest)
            except OSError:
                ok = False
        if not ok:
            try:
                os.remove(tmp)
            except OSError:
                pass
        return ok, got

    def handle_one_request(self):
        self.connection.settimeout(self.idle_timeout)
        super().handle_one_request()

    def _dispatch(self, method):
        self.connection.settimeout(self.timeout)
        rfile, wfile = self.rfile, self.wfile
        self.rfile = CountedInput(rfile)   # what the handlers read of the body (see _read_away)
        self.wfile = CountedOutput(wfile)
        self._owed = None
        length = self.headers.get('Content-Length')
        if self.headers.get('Transfer-Encoding') or (length is not None and not length.strip().isdigit()):
            self.close_connection = True   # where this request ends is not known: no other one after it
        done = False
        try:
            self._handle(method)
            done = True
            if not self.close_connection:
                self._read_away()          # a body nobody asked for must not be taken for the next request
        finally:
            if not done or self.wfile.sent != self._owed:
                self.close_connection = True
            self.rfile, self.wfile = rfile, wfile

    def _handle(self, method):
        self._started = False
        u = urllib.parse.urlsplit(self.path)
        api = u.path == API_PREFIX or u.path.startswith(API_PREFIX + '/')
        denied = None
        if not self._host_ok():
            denied = ('bad Host header', 'bad-host')
        elif (method != 'GET' or api) and not self._origin_ok():
            denied = ('bad Origin', 'bad-origin')
        elif self.headers.get('Sec-Fetch-Site') == 'cross-site' and not (
                method == 'GET' and not api and self.headers.get('Sec-Fetch-Mode') == 'navigate'
                and u.path in ('/', '/classic')):
            # another site may link to the Studio, nothing more: no <script src=/theme.js>, no
            # pack builds or downloads started from a foreign page
            denied = ('cross-site requests are not allowed', 'bad-origin')
        if denied:
            # the 403 reads a small body away first (_read_away), so it arrives instead of a reset connection
            self.close_connection = True
            return self._api_error(403, denied[1], denied[0]) if api else self._send(403, denied[0])
        q = dict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
        try:
            if api:
                self._api(method, u.path, q)
            elif method == 'GET':
                self._get(u.path, q)
            elif method == 'POST':
                self._post(u.path, q)
            else:
                self._send(405, 'method not allowed', extra={'Allow': 'GET, POST'})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, socket.timeout):
            self.close_connection = True
        except ValueError as e:
            if not self._started:
                self._send(400, str(e))
        except Exception as e:  # keep the server alive whatever a request does
            self.be.log.add('web: %s %s failed: %s: %s' % (method, u.path, type(e).__name__, e))
            if not self._started:
                self._send(500, 'internal error')

    def do_GET(self):
        self._dispatch('GET')

    def do_POST(self):
        self._dispatch('POST')

    def do_PUT(self):
        self._dispatch('PUT')

    def do_DELETE(self):
        self._dispatch('DELETE')

    # -- the Studio's own files (studio/, from the root of the server) and the classic editor
    def _classic(self):
        try:
            with open(self.be.page, 'rb') as f:
                # no other site may frame the editor (its buttons send, delete, install)
                return self._send(200, f.read(), 'text/html; charset=utf-8',
                                  {'X-Frame-Options': 'DENY', 'Content-Security-Policy': "frame-ancestors 'none'"})
        except OSError:
            return self._send(404, 'editor.html not found')

    def _studio(self, rel):
        """The file `rel` of the Studio folder; False when there is none."""
        path = self.be.studio_path(rel)
        if not path:
            return False
        try:
            f = open(path, 'rb')
        except OSError:
            return False
        with f:
            st = os.fstat(f.fileno())
            etag = 'W/"%x-%x"' % (st.st_size, st.st_mtime_ns)
            ctype = mime_of(path)
            hdr = {'Cache-Control': 'no-cache', 'ETag': etag, 'X-Content-Type-Options': 'nosniff',
                   'Referrer-Policy': 'no-referrer'}
            if ctype.startswith('text/html'):
                hdr['Content-Security-Policy'] = STUDIO_CSP
                hdr['X-Frame-Options'] = 'DENY'
            if self.headers.get('If-None-Match') == etag:
                self._begin(304, ctype, None, hdr)
                return True
            self._begin(200, ctype, st.st_size, hdr)
            shutil.copyfileobj(f, self.wfile, CHUNK)
        return True

    # -- GET
    def _get(self, path, q):
        be, store = self.be, self.store
        if path in ('/', '/index.html'):
            return self._studio('index.html') or self._classic()
        if path == '/classic':
            return self._classic()
        if path == '/i18n.js':
            try:
                with open(be.i18n, 'rb') as f:
                    return self._send(200, f.read(), 'application/javascript; charset=utf-8',
                                      {'Cache-Control': 'no-store'})
            except OSError:
                return self._send(404, 'no i18n.js', extra={'Cache-Control': 'no-store'})
        if path == '/lang/index.json':
            return self._send(200, json.dumps(be.lang_index(), ensure_ascii=False), 'application/json',
                              {'Cache-Control': 'no-store'})
        if path.startswith('/lang/'):
            name = path[6:]
            if not LANG_FILE.match(name):
                return self._send(404, 'not found', extra={'Cache-Control': 'no-store'})
            try:
                with open(os.path.join(be.lang_dir, name), 'rb') as f:
                    return self._send(200, f.read(), 'application/json; charset=utf-8', {'Cache-Control': 'no-store'})
            except OSError:
                return self._send(404, 'no such language', extra={'Cache-Control': 'no-store'})
        if path == '/theme.js':
            return self._send(200, store.merged_script())
        if path == '/themes':
            return self._json(store.themes_json())
        if path == '/themes/active':
            return self._send(200, store.active)
        if path == '/themes/text':
            name = q.get('name', '')
            if not theme_name_ok(name):
                return self._send(400, 'invalid theme name')
            text = store.read_text(name)
            return self._send(200, text) if text else self._send(404, 'no such theme')
        if path == '/themes/pack':
            return self._pack(q)
        if path == '/log':
            return self._send(200, be.log.tail())
        if path == '/layout':
            lines = [l for l in be.log.tail(2 << 20).split('\n') if '] layout ' in l]
            return self._send(200, '\n'.join(lines) + ('\n' if lines else ''))
        if path.startswith('/mbg/'):
            return self._mbg(path, q)
        if path == '/sgdb/key':
            return self._json('{"set":%s}' % ('true' if be.sgdb_key() else 'false'))
        if path.startswith('/sgdb/'):
            return self._sgdb(path, q)
        if path in ('/customtile', '/custombg'):
            name = q.get('name', '')
            ext = name.rsplit('.', 1)[1].lower() if '.' in name else ''
            if not upload_name_ok(name) or ext not in ('png', 'jpg', 'jpeg', 'mp4'):
                return self._send(400, 'pictures only')
            ctype = {'png': 'image/png', 'mp4': 'video/mp4'}.get(ext, 'image/jpeg')
            return self._send_file(os.path.join(be.store.asset_dir(path[1:]), name), ctype)
        if path in ('/fonts', '/backgrounds', '/customtiles', '/custombgs'):
            return self._list(path, q)
        if path == '/games':
            return self._json(games_json())
        if path == '/icon':
            p = q.get('p', '')
            if (not p.startswith(('/user/app/', '/user/appmeta/', '/system_ex/rnps/apps/')) or not p.endswith('.png')
                    or '..' in p):
                return self._send(400, 'app icons only')
            m = re.search(r'/(?:app|appmeta|apps)/([A-Za-z0-9_-]+)/', p)
            tid = re.sub(r'[^A-Z0-9]', '', (m.group(1).upper() if m else 'X'))
            hue = sum(map(ord, tid)) * 37 % 360
            svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128">'
                   '<rect width="128" height="128" fill="hsl(%d,55%%,40%%)"/>'
                   '<text x="64" y="70" font-size="18" fill="#fff" text-anchor="middle" '
                   'font-family="sans-serif">%s</text></svg>') % (hue, tid[-5:])
            return self._send(200, svg, 'image/svg+xml')
        if path == '/sysicon':
            name = q.get('name', '')
            if not name or len(name) >= 80 or not re.fullmatch(r'[A-Za-z0-9_-]+', name):
                return self._send(400, 'icon names only')
            folder = os.environ.get('ZT_SYSICONS') or os.path.join(be.data_dir, 'SysIcons')
            for ext, typ in (('.svg', 'image/svg+xml'), ('.png', 'image/png')):
                fp = os.path.join(folder, name + ext)
                if os.path.isfile(fp):
                    with open(fp, 'rb') as f:
                        return self._send(200, f.read(), typ)
            return self._send(404, 'no such icon')
        if path == '/reloads':
            return self._send(200, str(be.reloads))
        if path == '/version':
            return self._send(200, 'zhithemes %s (build %d) | %s, python | started %s'
                              % (ZT_VERSION, ZT_BUILD, FORK_NAME, time.strftime('%H:%M:%S', time.gmtime(be.started))))
        if path == '/asset':
            kind, name = q.get('kind', ''), q.get('name', '')
            if not upload_name_ok(name) or kind not in KINDS + ('avatars',):
                return self._send(400, 'invalid kind or name')
            d = store.theme_dir_of('', kind) if kind in KINDS else store.asset_dir('avatars')
            fp = os.path.join(d, name)
            if not os.path.isfile(fp) and kind != 'fonts':
                fp = os.path.join(store.asset_dir('backgrounds'), name)
            return self._send_file(fp)
        if path == '/update':
            return self._json(be.update_json())
        if path == '/sysinfo':
            return self._json(be.sysinfo())
        if path == '/logs':
            return self._json(be.log_list())
        if path == '/logs/file':
            name = q.get('name', '')
            fp = os.path.join(be.log.dir, name)
            if not re.fullmatch(r'[A-Za-z0-9._-]{1,80}', name) or not name.endswith(('.log', '.txt')) \
                    or not os.path.isfile(fp):
                return self._send(404, 'no such log')
            return self._send_file(fp, 'text/plain; charset=utf-8', {'Content-Disposition': 'attachment; filename="%s"' % name},
                                   grows=True)
        if path == '/injectdelay':
            return self._json('{"seconds":%d}' % be.inject_delay())
        # whatever is not a route of the classic editor is a file of the Studio (css/, js/, data/ ...)
        if path.startswith('/') and self._studio(urllib.parse.unquote(path[1:])):
            return
        self._send(404, 'not found')

    def _list(self, path, q):
        store = self.store
        kind, theme = q.get('kind', ''), q.get('theme', '')
        tn = theme if theme_name_ok(theme) else ''
        if path == '/customtiles':
            d = store.asset_dir('customtile')
        elif path == '/custombgs':
            d = store.asset_dir('custombg')
        elif path == '/fonts':
            d = store.theme_dir_of(tn, 'fonts')
        elif kind == 'icons':
            d = store.theme_dir_of(tn, 'icons')
        elif kind == 'folders':
            d = store.asset_dir('folders')
        elif kind == 'avatars':
            d = store.asset_dir('avatars')
        elif kind == 'mosaics':
            d = store.asset_dir('cache/mosaics')
        else:
            d = store.theme_dir_of(tn, 'wallpapers')
        names = [n for n in list_files(d) if '"' not in n and '\\' not in n]
        self._json(json.dumps(names, ensure_ascii=False, separators=(',', ':')))

    def _pack(self, q):
        name = q.get('name', '')
        err, plan = self.store.pack_plan(name)
        if err:
            self.be.log.add('web: Download %s: %s' % (name, err))
            return self._send(400, err)
        if q.get('check') == '1':
            return self._json(json.dumps({'files': len(plan['files']), 'size': plan['size'], 'missing': plan['missing']},
                                         separators=(',', ':')))
        try:
            tmp, size = self.store.pack_zip(plan)
        except Refuse as e:
            return self._send(400, str(e))
        with tmp:
            self._begin(200, 'application/zip', size, {'Cache-Control': 'no-store',
                                                       'Content-Disposition': 'attachment; filename="%s.ztheme"' % name})
            shutil.copyfileobj(tmp, self.wfile, CHUNK)

    # -- proxies: SteamGridDB and motionbgs.com (the browser cannot ask them itself)
    def _proxy(self, url, mime, limit, who, key=''):
        try:
            resp = fetch(url, key)
        except urllib.error.HTTPError as e:
            return self._send(502, '%s: HTTP %d' % (who, e.code))
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            return self._send(502, '%s: %s' % (who, getattr(e, 'reason', e)))
        with resp:
            length = resp.headers.get('Content-Length')
            if length and length.isdigit() and int(length) > limit:
                return self._send(502, '%s: too big' % who)
            self._begin(200, mime, int(length) if length and length.isdigit() else None, {'Cache-Control': 'no-store'})
            sent = 0
            while True:
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                sent += len(chunk)
                if sent > limit:
                    self.close_connection = True
                    return
                self.wfile.write(chunk)

    def _sgdb(self, path, q):
        key = self.be.sgdb_key() or self.headers.get('X-Key') or os.environ.get('ZT_SGDB_KEY', '')
        if path in ('/sgdb/search', '/sgdb/grids'):
            if not key:
                return self._send(400, 'no SteamGridDB API key (Pictures tab)')
            url, err = sgdb_search_url(q) if path == '/sgdb/search' else sgdb_grids_url(q)
            if err:
                return self._send(400, err)
            return self._proxy(url, 'application/json', 4 << 20, 'SteamGridDB', key)
        if path == '/sgdb/img':
            url = q.get('u', '')
            mime, err = sgdb_img_check(url)
            if err:
                return self._send(400, err)
            return self._proxy(url, mime, 400 << 20, 'SteamGridDB')
        self._send(404, 'not found')

    def _mbg(self, path, q):
        if path in ('/mbg/search', '/mbg/page'):
            if path == '/mbg/search':
                term = q.get('q', '')
                if not term or len(term) > 120:
                    return self._send(400, 'bad name')
                ask = 'search?q=' + urllib.parse.quote(term, safe='')
            else:
                ask = q.get('p', '')
                if not (4 < len(ask) < 160 and ask.startswith('tag:') and '..' not in ask
                        and re.fullmatch(r'[A-Za-z0-9:/._-]+', ask)):
                    return self._send(400, 'bad page')
            try:
                with fetch(MBG_SITE + ask) as r:
                    final = r.geturl()
                    html = r.read(4 << 20).decode('utf-8', 'replace')
            except urllib.error.HTTPError as e:
                return self._send(502, 'motionbgs: HTTP %d' % e.code)
            except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
                return self._send(502, 'motionbgs: %s' % getattr(e, 'reason', e))
            at = final[len(MBG_SITE):] if final.startswith(MBG_SITE) else ask
            return self._send(200, at + '\n' + html)
        if path == '/mbg/img':
            p = q.get('u', '')
            media = p.startswith('/media/')
            ok = bool(re.fullmatch(r'/[A-Za-z0-9/._-]+', p)) and len(p) < 220 and '..' not in p and (
                p.startswith('/i/c/') or media)
            webp, jpg = not media and p.endswith('.webp'), not media and p.endswith('.jpg')
            preview = media and p.endswith('.960x540.mp4')
            if not ok or not (webp or jpg or preview):
                return self._send(400, 'bad picture')
            mime = 'image/webp' if webp else 'image/jpeg' if jpg else 'video/mp4'
            return self._proxy(MBG_SITE + p[1:], mime, (40 if preview else 4) << 20, 'motionbgs')
        if path == '/mbg/video':
            vid = q.get('id', '')
            if not vid.isdigit() or len(vid) >= 10:
                return self._send(400, 'bad video')
            self.be.log.add('mbg: video %s asked' % vid)
            return self._proxy(MBG_SITE + 'dl/hd/%s/' % vid, 'video/mp4', 200 << 20, 'motionbgs')
        self._send(404, 'not found')

    # -- POST
    def _post(self, path, q):
        be, store = self.be, self.store
        try:
            want = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            want = -1
        if want < 0:
            self.close_connection = True
            return self._send(400, 'bad Content-Length header')
        if path == '/install':
            return self._install(q, want)
        if path in ('/font', '/background', '/customtile', '/custombg'):
            return self._upload(path, q, want)
        if want > MAX_BODY:
            # read the body away first (as the API does), else Windows resets the connection before the answer
            if want <= MAX_UPLOAD:
                self._drain(want)
            else:
                self.close_connection = True
            return self._send(413, 'body too large')
        raw = self._body(want)
        if path == '/theme.js':
            return self._save_theme(q, raw, want)
        if path == '/themes/info':
            name = q.get('name', '')
            if not theme_name_ok(name) or not store.read_text(name):
                return self._send(400, 'no such theme')
            body = raw.decode('utf-8', 'replace')
            author, nl, desc = body.partition('\n')
            author = author.rstrip('\r ')
            if len(author) > 80 or len(desc) > 1000:
                return self._send(400, 'author (80) or description (1000) too long')
            info = store.info_of(name)
            info.author, info.description = author, desc if nl else ''
            if not store.info_set(name, info):
                return self._send(500, 'cannot write the theme')
            be.log.add('web: theme %s: author / description saved' % name)
            return self._send(200, 'saved')
        if path.startswith('/themes/'):
            return self._themes_post(path, q, raw)
        if path == '/reload':
            be.reloads += 1
            be.log.add('web: HomeUI + game hub reload requested (editor)')
            for line in ['js: THEME installed: (offline)', 'js: THEME applied: constants'] + measures(store.merged_script()):
                be.log.add(line)
            return self._send(200, 'reload queued')
        if path == '/sgdb/key':
            key = raw.decode('utf-8', 'replace').strip()
            if not be.sgdb_key_set(key):
                return self._send(400, 'not a key')
            be.log.add('storage: SteamGridDB key %s' % ('saved' if key else 'removed'))
            return self._json('{"set":%s}' % ('true' if be.sgdb_key() else 'false'))
        if path == '/update':
            return self._json(be.update_json())
        if path == '/avatar/delete':
            name = q.get('name', '')
            if not upload_name_ok(name):
                return self._send(400, 'invalid name')
            gone = False
            try:
                os.remove(os.path.join(store.asset_dir('avatars'), name))
                gone = True
            except OSError:
                pass
            return self._send(200, 'deleted') if gone else self._send(404, 'missing')
        if path in ('/customtile/delete', '/custombg/delete'):
            name = q.get('name', '')
            ext = name.rsplit('.', 1)[1].lower() if '.' in name else ''
            if not upload_name_ok(name) or ext not in ('png', 'jpg', 'jpeg', 'mp4'):
                return self._send(400, 'pictures only')
            try:
                os.remove(os.path.join(store.asset_dir(path[1:].split('/')[0]), name))
            except OSError:
                return self._send(404, 'missing')
            be.log.add('web: %s %s deleted' % (path[1:].split('/')[0], name))
            return self._send(200, 'deleted')
        if path == '/logs/delete':
            name = q.get('name', '')
            fp = os.path.join(be.log.dir, name)
            if (not re.fullmatch(r'[A-Za-z0-9._-]{1,80}', name) or name == 'zhithemes.log'
                    or not name.endswith(('.log', '.txt')) or not os.path.isfile(fp)):
                return self._send(400, 'cannot delete that')
            os.remove(fp)
            return self._send(200, 'deleted')
        if path == '/debug':
            on, sysm = q.get('on') == '1', q.get('sys') == '1'
            saved = ''
            if not on and be.debug:
                saved = 'debug-%s.log' % time.strftime('%Y%m%d-%H%M%S')
                write_atomic(os.path.join(be.log.dir, saved), '\n'.join(be.log.recent(4000)) + '\n')
            be.debug, be.debug_sys = on, on and sysm
            be.log.add('debug mode: ' + ('on' if on else 'stopped'))
            return self._json('{"debug":%s,"saved":"%s"}' % ('true' if on else 'false', saved))
        if path == '/injectdelay':
            try:
                s = int(q.get('s', '15') or 15)
            except ValueError:
                s = 15
            s = max(5, min(120, s))
            write_atomic(os.path.join(be.data_dir, 'inject_delay'), str(s))
            be.log.add('web: inject delay %d s' % s)
            return self._json('{"seconds":%d}' % s)
        if path == '/report':
            what = raw.decode('utf-8', 'replace')[:4000].replace('\r', ' ')
            name = 'zhithemes-report-%s.txt' % time.strftime('%Y%m%d-%H%M%S')
            return self._send(200, be.report_text(what), 'text/plain; charset=utf-8',
                              {'Content-Disposition': 'attachment; filename="%s"' % name, 'Cache-Control': 'no-store'})
        if path == '/log/clear':
            be.log.clear()
            return self._send(200, 'cleared')
        self._send(404, 'not found')

    def _save_theme(self, q, raw, want):
        be, store = self.be, self.store
        if len(raw) != want or not raw:
            return self._send(400, 'incomplete body')
        name = q.get('name', '')
        if name and not theme_name_ok(name):
            return self._send(400, 'invalid theme name')
        body = raw.decode('utf-8', 'replace')
        if 'var THEME' not in body:
            return self._send(400, 'no THEME block in this text')
        target = name or store.active
        before = store.read_text('') if q.get('personal') == '1' else ''
        old = dict(values_of_text(store.read_text(target))[0]) if store.exists(target) else None
        if not store.write(name, body):
            return self._send(500, 'cannot write ' + store.theme_file(name))
        if before:
            store.carry_personal(before, target)
        be.saves += 1
        new = dict(values_of_text(store.read_text(target))[0])
        changed = 'new file' if old is None else '%d fields changed' % (
            sum(1 for k in set(old) | set(new) if old.get(k) != new.get(k)))
        be.log.add('web: Themes/%s/theme.json saved (%d bytes, %s, editor save %d)' % (target, len(raw), changed, be.saves))
        return self._send(200, 'saved')

    def _themes_post(self, path, q, raw):
        store, be = self.store, self.be
        name = q.get('name', '')
        err = ''
        if path == '/themes/use':
            err = store.use(name)
        elif path == '/themes/new':
            err = store.new(name, q.get('from', ''))
        elif path == '/themes/rename':
            err = store.rename(name, q.get('to', ''))
        elif path == '/themes/delete':
            err = store.delete(name)
        elif path == '/themes/clear':
            err = store.clear(name)
        elif path == '/themes/clean':
            err = store.clean(name, raw.decode('utf-8', 'replace'))
        else:
            return self._send(404, 'not found')
        if err:
            be.log.add('web: %s %s: %s' % (path, name, err))
            return self._send(400, err)
        if path == '/themes/rename':
            be.gallery_moved(name, q.get('to', ''))
        elif path == '/themes/delete':
            be.gallery_moved(name)
        be.log.add('theme %s %s (editor)' % (path[8:], name))
        self._json(store.themes_json())

    def _upload(self, path, q, want):
        be, store = self.be, self.store
        kind = q.get('kind', '')
        if path == '/font':
            sub = 'fonts'
        elif path == '/customtile':
            sub = 'customtile'
        elif path == '/custombg':
            sub = 'custombg'
        else:
            sub = {'icons': 'icons', 'folders': 'folders', 'avatars': 'avatars'}.get(kind, 'wallpapers')
        name = q.get('name', '')
        if path == '/background' and name.startswith('zt_folder_'):
            sub = 'cache/mosaics'
        theme = q.get('theme', '')
        ok_name = upload_name_ok(name) and (not theme or theme_name_ok(theme))
        if not ok_name or want == 0 or want > MAX_UPLOAD:
            if want <= MAX_UPLOAD:
                self._drain(want)
            return self._send(400, 'file name too long (79 letters at most)' if len(name) >= 80
                              else 'empty file' if want == 0 else 'file too big' if want > MAX_UPLOAD
                              else 'invalid file name (only A-Z a-z 0-9 . _ -)')
        if sub in KINDS:
            if theme and not store.exists(theme):
                self._drain(want)
                return self._send(400, 'no such theme')
            folder = store.theme_dir_of(theme, sub)
        else:
            folder = store.asset_dir(sub)
        # only the kinds of file the PS5 shows, checked by their first bytes: an .svg or .html
        # "wallpaper" would otherwise be served back from this origin as a live page
        if sub in ('fonts', 'icons', 'wallpapers'):
            allowed = allowed_types(sub, name)
        else:
            # picture content only; the name may be a picture or a video one (a console keeps such
            # odd files and the Studio must list around them), never one served as a page
            allowed = 'png jpg webp gif' if allowed_types('wallpapers', name) in (
                'png jpg webp gif', 'mp4 webm') else ''
        if not allowed:
            self._drain(want)
            return self._send(400, 'file type not allowed')
        with store.follow(theme or store.active) if sub in KINDS else contextlib.nullcontext() as to:
            why = self._recv_checked(os.path.join(folder, name), want, allowed, to)
        be.log.add('web: upload %s %s (%d bytes) %s' % (sub, name, want, why or 'saved'))
        if why == 'gone':
            return self._send(400, 'no such theme')
        if why == 'bad-type':
            return self._send(400, 'not the kind of file its name says')
        return self._send(200, 'saved') if not why else self._send(500, 'write error')

    def _install(self, q, want):
        be, store = self.be, self.store
        fname = q.get('name', '')
        if want == 0 or want > (4 << 30):
            if want <= MAX_UPLOAD:
                self._drain(want)
            return self._send(400, 'empty file' if want == 0 else 'file too big (4 GB at most)')
        tmp_dir = os.path.join(be.data_dir, 'Install')
        os.makedirs(tmp_dir, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix='.editor-upload-', suffix='.part', dir=tmp_dir)
        os.close(fd)
        try:
            got = 0
            with open(tmp, 'wb') as f:
                while got < want:
                    chunk = self.rfile.read(min(CHUNK, want - got))
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
            if got != want:
                be.log.add('web: Install %s: upload cut (%d of %d bytes)' % (fname, got, want))
                return self._send(500, 'the file did not arrive whole')
            err, theme = store.install_file(tmp, fname or 'theme.ztheme', q.get('replace', ''))
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
        if err:
            be.log.add('web: Install %s: %s' % (fname, err))
            return self._send(400, err)
        be.reloads += 1
        return self._json('{"theme":%s}' % json_quote(theme))


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    # Python's default of 5 waiting connections made a slower PC refuse some of the Studio's files
    # (ERR_CONNECTION_REFUSED) when each still came on a connection of its own
    request_queue_size = 64

    def server_bind(self):
        # on Windows SO_REUSEADDR lets another process take the same port: ask for it exclusively instead
        if os.name == 'nt':
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(self.server_address)
        self.server_address = self.socket.getsockname()
        self.server_name, self.server_port = self.server_address[0], self.server_address[1]


def make_server(data_dir, port=4444, app_dir=APP_DIR, lang_dir=None, studio_dir=None, allow_loopback_ps5=False,
                scan_hosts=None, hh_port=HH_PORT, gallery_base=GALLERY_BASE, update_url=STUDIO_UPDATE_URL,
                live_port=LIVE_PORT, live_ctl_port=0):
    """A server on 127.0.0.1 (port 0 = any free one); .backend has the store and the log. OSError: the port is taken;
    DataFolderError: the folder for the themes cannot be used."""
    httpd = Server(('127.0.0.1', port), Handler)    # first: a Studio that runs already keeps its data folder to itself
    try:
        backend = Backend(data_dir, app_dir, lang_dir, studio_dir, allow_loopback_ps5, scan_hosts, gallery_base, update_url)
    except OSError as e:
        httpd.server_close()
        raise DataFolderError(e.errno, e.strerror, e.filename)
    except BaseException:
        httpd.server_close()
        raise
    backend.hh_port = hh_port
    backend.live_port = live_port
    backend.live_ctl_port = live_ctl_port
    httpd.backend = backend
    return httpd


class DataFolderError(Exception):
    """(errno, text, file): the data folder cannot be read or written."""


def studio_running(port):
    """What the PS5 Theme Studio on this port of 127.0.0.1 says about itself ({version, dataDir, ...}), None when
    another program or nothing answers there."""
    try:
        # without the proxy of the system: some of them get 127.0.0.1 too
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open('http://127.0.0.1:%d/api/v1/info' % port, timeout=3) as r:
            info = json.loads(r.read(1 << 16).decode('utf-8'))
        return info if info.get('app') == 'studio' else None
    except Exception:  # anything else on that port, or nothing that answers
        return None


def same_folder(a, b):
    try:
        return os.path.samefile(a, b)
    except (OSError, TypeError, ValueError):
        return False


def open_studio(url, browser=''):
    """Opens the Studio: as an app window of Edge/Chrome when given, else in the default browser."""
    if browser and os.path.isfile(browser):
        try:
            subprocess.Popen([browser, '--app=' + url, '--window-size=1440,900'],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            pass
    import webbrowser
    if not webbrowser.open(url):
        print('open %s in your browser' % url, flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description='PS5 Theme Studio: local backend for the Studio and the ZhiThemes editor')
    ap.add_argument('--port', type=int, default=4444, help='port on 127.0.0.1 (default 4444, 0 = any free one)')
    ap.add_argument('--data', default=os.path.join(APP_DIR, '..', 'data'), help='folder for themes, assets and logs')
    ap.add_argument('--studio', default=os.path.join(APP_DIR, '..', 'studio'), help='folder of the Studio web app')
    ap.add_argument('--allow-loopback-ps5', action='store_true',
                    help='let the PS5 link talk to this PC itself (for tests); normally only hosts of the own network')
    ap.add_argument('--hsm-port', type=int, default=HH_PORT,
                    help='port of Home Screen Manager on the PS5 (default %d; another one only for stand-ins)' % HH_PORT)
    ap.add_argument('--live-port', type=int, default=LIVE_PORT,
                    help='port of LiveShell on the PS5 (default %d; another one only for stand-ins)' % LIVE_PORT)
    ap.add_argument('--live-ctl-port', type=int, default=0,
                    help="port of the payload's /live on the PS5 (default: the saved port of the PS5; stand-ins)")
    ap.add_argument('--no-update-check', action='store_true',
                    help='never look for a newer version of the Studio (tests, stand-ins, screenshots)')
    ap.add_argument('--open', nargs='?', const='', default=None, metavar='BROWSER',
                    help='open the Studio once the server listens: as an app window of this browser (Edge/Chrome), '
                         'or in the default browser; if the port is taken, another one is used')
    args = ap.parse_args(argv)
    # Start-Studio.bat (--open): when the port is taken, a Studio may run there already, else take another port
    ports = [args.port] + ([p for p in range(args.port + 1, args.port + 11) if p < 65536] + [0]
                           if args.open is not None and args.port else [])
    httpd = None
    for want in ports:
        try:
            httpd = make_server(args.data, want, studio_dir=args.studio, allow_loopback_ps5=args.allow_loopback_ps5,
                                hh_port=args.hsm_port, live_port=args.live_port, live_ctl_port=args.live_ctl_port,
                                update_url='' if args.no_update_check else STUDIO_UPDATE_URL)
            break
        except DataFolderError as e:
            folder = os.path.abspath(args.data)
            print('The folder for your themes cannot be used: %s\n  %s\n'
                  'Move PS5 Theme Studio to a folder you may write to (for example Documents) and start it again.\n\n'
                  'Der Ordner fuer deine Themes ist nicht benutzbar. Verschiebe PS5 Theme Studio in einen Ordner, in den du\n'
                  'schreiben darfst (zum Beispiel Dokumente), und starte es neu.'
                  % (folder, '%s: %s' % (e.args[1], e.args[2]) if e.args[2] else e.args[1]), file=sys.stderr, flush=True)
            return 1
        except OSError as e:
            print('cannot listen on 127.0.0.1:%d: %s' % (want, e), file=sys.stderr, flush=True)
            if args.open is None:
                return 1
            info = studio_running(want) if want else None
            if not info:
                continue
            version = str(info.get('version', '?'))[:40]
            if not same_folder(info.get('dataDir'), args.data):     # another copy with themes of its own
                print('another PS5 Theme Studio (%s, folder %s) is running at http://127.0.0.1:%d/'
                      % (version, str(info.get('dataDir', '?'))[:300], want), flush=True)
                continue
            if version != STUDIO_VERSION:       # updated in its place while the old one still runs
                print('PS5 Theme Studio %s is still running with this folder. Close its window, then start again.\n'
                      'PS5 Theme Studio %s laeuft noch mit diesem Ordner. Schliesse sein Fenster und starte dann neu.'
                      % (version, version), file=sys.stderr, flush=True)
                return 1
            print('PS5 Theme Studio is running already at http://127.0.0.1:%d/ (in another window): opening it'
                  % want, flush=True)
            open_studio('http://127.0.0.1:%d/' % want, args.open)
            return 0
    if httpd is None:
        print('no free port found: please restart the PC and try again', file=sys.stderr)
        return 1
    port = httpd.server_address[1]
    if args.port and port != args.port:
        print('port %d is in use: the Studio uses port %d this time' % (args.port, port), flush=True)
    print('PS5 Theme Studio (based on ZhiThemes by Zhi) running at http://127.0.0.1:%d/' % port, flush=True)
    if args.open is not None:
        print('close this window to stop it', flush=True)
        open_studio('http://127.0.0.1:%d/' % port, args.open)
    print('data: %s' % httpd.backend.data_dir, flush=True)
    print('studio: %s%s' % (httpd.backend.studio_dir, '' if os.path.isfile(os.path.join(httpd.backend.studio_dir, 'index.html'))
                            else ' (no index.html yet: / shows the classic editor, also at /classic)'), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
