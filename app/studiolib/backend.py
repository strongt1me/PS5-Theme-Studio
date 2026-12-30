# -*- coding: utf-8 -*-
"""Everything a running server holds: the library, the settings, the PS5 and the gallery it talks to.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .base import APP_DIR, FORK_NAME, WIN_RESERVED, ZT_AUTHOR, ZT_BUILD, ZT_HOME, ZT_KOFI, ZT_NAME, ZT_VERSION
from .files import Log, read_text_file, write_atomic
from .store import Store
from .common import ApiError, MAX_PREFS, Ps5Error, private_text
from .ps5 import Ps5Link, default_scan_hosts, ps5_check_host, ps5_check_port, ps5_resolve, ps5_sysinfo
from .home import HH_PORT, LIVE_PORT
from .sgdb import LANG_FILE
from .gallery import GALLERY_BASE

# a newer version: the update manifest the PS5 payload reads (build/studio_release.py MANIFEST_URL), at most once a
# day; only its version number is used, and the Studio only shows a link to the release page
STUDIO_REPO = 'strongt1me/PS5-Theme-Studio'
STUDIO_UPDATE_URL = 'https://raw.githubusercontent.com/%s/main/update/latest.json' % STUDIO_REPO
STUDIO_RELEASE_PAGE = 'https://github.com/%s/releases/tag/v%%s' % STUDIO_REPO
UPDATE_EVERY_SEC = 20 * 3600     # one look a day (a little less, so a daily start always gets one)
UPDATE_RETRY_SEC = 3600          # after a failed look
UPDATE_MAX = 64 << 10
UPDATE_VERSION = re.compile(r'\d{1,4}\.\d{1,4}\.\d{1,4}')


def _version_key(v):
    """'1.0.10' -> (1, 0, 10), so that 1.0.10 is newer than 1.0.9"""
    return tuple(int(x) for x in v.split('.'))


class Backend:
    """What the request handlers share."""

    def __init__(self, data_dir, app_dir=APP_DIR, lang_dir=None, studio_dir=None, allow_loopback_ps5=False,
                 scan_hosts=None, gallery_base=GALLERY_BASE, update_url=STUDIO_UPDATE_URL):
        self.app_dir = app_dir
        self.page = os.path.join(app_dir, 'editor.html')
        self.i18n = os.path.join(app_dir, 'i18n.js')
        self.lang_dir = lang_dir or os.path.join(app_dir, '..', 'lang')
        self.studio_dir = os.path.abspath(studio_dir or os.path.join(app_dir, '..', 'studio'))
        self.allow_loopback = bool(allow_loopback_ps5)
        self.hh_port = HH_PORT                # Home Screen Manager on the PS5 (another port only for stand-ins)
        self.live_port = LIVE_PORT            # LiveShell on the PS5 (another port only for stand-ins)
        self.live_ctl_port = 0                # the payload's /live (0: the saved port of the PS5; stand-ins)
        self.live_want = None                 # {on, at}: the live wallpaper's switch was used here a moment ago
        self.live_show = None                 # when a video was last asked for here (switched on, or chosen)
        self.scan_hosts = scan_hosts          # None = the PC's own /24; a list or a function (tests)
        self.scan_lock = threading.Lock()
        self.conf_lock = threading.Lock()     # prefs.json, ps5.json, steamgrid.key: one writer at a time
        self.gallery_base = gallery_base      # another address only for tests
        self.gallery_lock = threading.Lock()
        self.gallery_cache = None             # (time, entries, left out)
        self.update_url = update_url          # '' = never look for a newer version (tests, stand-ins, --no-update-check)
        self.update_lock = threading.Lock()
        self.data_dir = os.path.abspath(data_dir)
        self.log = Log(os.path.join(self.data_dir, 'Logs'))
        template = read_text_file(os.path.join(app_dir, 'theme.js'), 64 << 20)
        self.store = Store(self.data_dir, template, self.log)
        self.started = int(time.time())
        self.reloads = 1
        self.debug = False
        self.debug_sys = False
        self.debug_since = 0
        self.saves = 0

    # -- SteamGridDB key (steamgrid.key; never in a theme, never logged)
    def sgdb_key(self):
        return read_text_file(os.path.join(self.data_dir, 'steamgrid.key'), 400).strip()

    def sgdb_key_set(self, key):
        path = os.path.join(self.data_dir, 'steamgrid.key')
        if not key:
            try:
                with self.conf_lock:
                    os.remove(path)
            except OSError:
                pass
            return True
        if len(key) >= 200 or not re.fullmatch(r'[A-Za-z0-9_-]+', key):
            return False
        with self.conf_lock:
            return write_atomic(path, key)

    # -- gallery.json: which gallery theme (id, SHA-256) became which theme of the library
    def gallery_record(self):
        try:
            obj = json.loads(read_text_file(os.path.join(self.data_dir, 'gallery.json'), 1 << 20) or '{}')
        except ValueError:
            return {}
        return {k: v for k, v in obj.items() if isinstance(v, dict)} if isinstance(obj, dict) else {}

    def gallery_remember(self, gid, sha, theme):
        with self.conf_lock:
            rec = self.gallery_record()
            rec[gid] = {'sha256': sha, 'theme': theme}
            return write_atomic(os.path.join(self.data_dir, 'gallery.json'),
                                json.dumps(rec, ensure_ascii=False, indent=1))

    def gallery_moved(self, name, to=''):
        """A theme of the library was renamed (to) or deleted (to ''): gallery.json follows, so a later theme of the
        old name is not taken for the gallery's. False: not written (the theme has moved all the same)."""
        with self.conf_lock:
            try:
                rec = self.gallery_record()
            except OSError as e:
                self.log.add('gallery: gallery.json not changed: %s' % e)
                return False
            hit = [k for k, v in rec.items() if isinstance(v.get('theme'), str) and v['theme'].lower() == name.lower()]
            if not hit:
                return True
            for k in hit:
                if to:
                    rec[k]['theme'] = to
                else:
                    del rec[k]
            return write_atomic(os.path.join(self.data_dir, 'gallery.json'),
                                json.dumps(rec, ensure_ascii=False, indent=1))

    # -- the Studio's files: one folder, served from the root of the server
    def studio_path(self, rel):
        """Absolute path of a file of the Studio folder, or '' (no traversal, no dot files, no links out)."""
        if not rel or '\x00' in rel or '\\' in rel:
            return ''
        for part in rel.split('/'):
            if (not part or part[0] == '.' or ':' in part or part[-1] in '. ' or WIN_RESERVED.match(part.split('.')[0])
                    or len(part) > 200):
                return ''
        root = os.path.realpath(self.studio_dir)
        full = os.path.realpath(os.path.join(root, *rel.split('/')))
        try:
            inside = os.path.commonpath([root, full]) == root
        except ValueError:
            inside = False
        return full if inside and os.path.isfile(full) else ''

    # -- prefs and the PS5 link (data/prefs.json, data/ps5.json)
    def prefs_get(self):
        try:
            obj = json.loads(read_text_file(os.path.join(self.data_dir, 'prefs.json'), MAX_PREFS * 2))
        except ValueError:
            return {}
        return obj if isinstance(obj, dict) else {}

    def prefs_put(self, obj):
        with self.conf_lock:
            return write_atomic(os.path.join(self.data_dir, 'prefs.json'),
                                json.dumps(obj, ensure_ascii=False, separators=(',', ':')))

    def ps5_config(self):
        try:
            obj = json.loads(read_text_file(os.path.join(self.data_dir, 'ps5.json'), 4096))
        except ValueError:
            obj = {}
        if not isinstance(obj, dict):
            obj = {}
        host, port = obj.get('host', ''), obj.get('port', 4444)
        try:
            host = ps5_check_host(host, self.allow_loopback) if host else ''
            port = ps5_check_port(port)
        except ValueError:
            host, port = '', 4444
        return {'host': host, 'port': port, 'configured': bool(host)}

    def ps5_config_put(self, host, port):
        with self.conf_lock:
            return write_atomic(os.path.join(self.data_dir, 'ps5.json'), json.dumps({'host': host, 'port': port}))

    def ps5_check(self, host, port):
        """Validated (host, port) or ApiError 400 (bad-host / bad-port)."""
        try:
            host = ps5_check_host(host, self.allow_loopback)
        except ValueError as e:
            raise ApiError(400, 'bad-host', str(e))
        try:
            port = ps5_check_port(port)
        except ValueError as e:
            raise ApiError(400, 'bad-port', str(e))
        return host, port

    def ps5_target(self, body):
        """(host, port) of the PS5 to talk to: the one in the request, else the saved one."""
        cfg = self.ps5_config()
        body = body if isinstance(body, dict) else {}
        host = body.get('host', cfg['host'])
        port = body.get('port', cfg['port'])
        if not host:
            raise ApiError(400, 'no-ps5', 'no PS5 address saved yet')
        return self.ps5_check(host, port)

    def ps5_link(self, host, port):
        try:
            return Ps5Link(ps5_resolve(host, port, self.allow_loopback), port)
        except Ps5Error as e:
            if e.reason == 'not-allowed':
                raise ApiError(400, 'bad-host', e.message)
            raise

    def discover(self, port):
        """ZhiThemes payloads in the PC's own /24 (port 4444 unless told otherwise): [{host, name, version, fw}]."""
        if not self.scan_lock.acquire(blocking=False):
            raise ApiError(409, 'busy', 'a search is already running')
        try:
            src = self.scan_hosts
            hosts = list(src() if callable(src) else src) if src is not None else default_scan_hosts()
            hosts = hosts[:254]

            def probe(h):
                try:
                    ps5_check_host(h, self.allow_loopback)
                except ValueError:
                    return None
                info = ps5_sysinfo(Ps5Link([h], port), connect_timeout=0.4, timeout=0.4)
                if not info.get('ok'):
                    return None
                return {'host': h, 'name': info['name'], 'version': info['version'], 'build': info['build'],
                        'fw': info['fw']}
            with ThreadPoolExecutor(max_workers=64) as pool:
                found = [r for r in pool.map(probe, hosts) if r]
            found.sort(key=lambda r: [int(x) if x.isdigit() else x for x in re.split(r'[.:]', r['host'])])
            return found
        finally:
            self.scan_lock.release()

    def inject_delay(self):
        try:
            s = int(read_text_file(os.path.join(self.data_dir, 'inject_delay'), 20).strip())
        except ValueError:
            return 15
        return s if 5 <= s <= 120 else 15

    def sysinfo(self):
        return json.dumps({'name': ZT_NAME, 'version': ZT_VERSION, 'build': ZT_BUILD, 'author': ZT_AUTHOR,
                           'home': ZT_HOME, 'kofi': ZT_KOFI, 'fw': '9.60', 'fwHex': '0x09600004',
                           'debug': self.debug, 'sys': self.debug_sys, 'started': self.started,
                           'fork': FORK_NAME, 'offline': True}, separators=(',', ':'))

    def update_json(self):
        return json.dumps({'current': ZT_VERSION, 'build': ZT_BUILD, 'state': 'idle', 'error': '', 'progress': -1,
                           'auto': False, 'checkedAgo': 0, 'available': False, 'latest': ZT_VERSION,
                           'latestBuild': ZT_BUILD, 'notes': '', 'size': 0, 'crashedBefore': False, 'restart': False,
                           'restartVersion': '', 'restartPldmgr': True, 'restartWhere': '', 'rolledBack': '',
                           'rolledBackTo': '', 'loads': 1, 'loadLimit': 5}, separators=(',', ':'))

    def lang_index(self):
        out = []
        try:
            names = sorted(os.listdir(self.lang_dir))
        except OSError:
            names = []
        for n in names:
            if not LANG_FILE.match(n):
                continue
            code = n[:-5]
            meta = {}
            try:
                with open(os.path.join(self.lang_dir, n), 'rb') as f:
                    meta = json.loads(f.read().decode('utf-8-sig')).get('meta') or {}
            except (OSError, ValueError, AttributeError):
                continue
            if not isinstance(meta, dict):
                meta = {}
            out.append({'code': str(meta.get('code') or code), 'name': str(meta.get('name') or code),
                        'native': str(meta.get('native') or meta.get('name') or code)})
        out.sort(key=lambda m: (m['code'] != 'en', m['code']))
        return out

    def log_list(self):
        items = []
        try:
            names = os.listdir(self.log.dir)
        except OSError:
            names = []
        for n in names:
            if len(n) < 5 or not n.endswith(('.log', '.txt')):
                continue
            try:
                st = os.stat(os.path.join(self.log.dir, n))
            except OSError:
                continue
            items.append({'name': n, 'size': st.st_size, 'time': int(st.st_mtime)})
        items.sort(key=lambda i: (i['name'] != 'zhithemes.log', -i['time']))
        return json.dumps(items, separators=(',', ':'))

    def report_text(self, what):
        lines = ['%s by %s: problem report (%s, modified version)' % (ZT_NAME, ZT_AUTHOR, FORK_NAME),
                 'time: ' + time.strftime('%Y-%m-%d %H:%M:%S'), 'version: %s build %d' % (ZT_VERSION, ZT_BUILD),
                 'python: ' + sys.version.split()[0], 'platform: ' + sys.platform,
                 'theme in use: ' + self.store.active, 'debug mode: ' + ('on' if self.debug else 'off'), '',
                 'what happened:', what.strip() or '(nothing written)', '', 'last log lines:']
        return private_text('\n'.join(lines + self.log.recent(200)), [self.data_dir]) + '\n'
