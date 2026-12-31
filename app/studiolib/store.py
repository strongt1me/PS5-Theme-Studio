# -*- coding: utf-8 -*-
"""The library on the disk: themes, their files, packing and installing a .ztheme.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import contextlib
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import zipfile

from .base import (
    CHUNK, KINDS, MAX_ASSET, MAX_ASSETS, MAX_ENTRIES, MAX_LOCAL_FILES, MAX_PACK, MAX_TEXT, PACK_PERSONAL, PERSONAL,
    WIN_RESERVED)
from .theme_text import (
    FONT_KEYS, Info, WALL_KEYS, clamp_number, is_icon_key, json_of, json_text, make_factory, merge_script, sys_icon_files,
    parse_theme_json, text_of, theme_values, unquote, values_of_text)
from .files import (
    Refuse, ZIP_ERRORS, allowed_types, file_name_ok, list_files, quoted_after, read_text_file, rename_retry,
    replace_retry, same_name, sniff, temp_beside, theme_name_ok, theme_safe, type_ok, unsafe_entry_name, upload_name,
    upload_name_ok, write_atomic, zip_entry_count)
from .common import ApiError, MAX_THUMB, THUMB_EXTS

SPARE_DISK = 64 << 20       # what an install leaves free on the disk


class Budget:
    """How many bytes may be unpacked: for one pack, or for all packs of a backup together."""

    def __init__(self, limit=MAX_PACK):
        self.left = limit


class Store:
    def __init__(self, data_dir, template_text, log):
        self.root = os.path.abspath(data_dir)
        self.themes_dir = os.path.join(self.root, 'Themes')
        self.assets_dir = os.path.join(self.root, 'Assets')
        self.lock = threading.RLock()
        self.log = log
        self.factory = make_factory(template_text.replace('\r\n', '\n'))
        os.makedirs(self.themes_dir, exist_ok=True)
        self.arriving = []      # follow(): the themes a file is on its way to
        self._put_back()
        self.active = ''
        self._load_active()

    def _put_back(self):
        """At the start: a theme that was between two names when the Studio ended gets its name again, what a delete
        (a file was open) or an install cut short has left goes."""
        for n in sorted(os.listdir(self.themes_dir), reverse=True):     # the newest .replaced- of a theme first
            path = os.path.join(self.themes_dir, n)
            name = ''
            if n.startswith('.rename-'):
                name = n[8:]                    # _move
            elif n.startswith('.replaced-'):
                name = n[10:].partition('-')[2]     # _install_one
            elif not n.startswith(('.deleted-', '.install-')):
                continue
            if (theme_name_ok(name) and os.path.isfile(os.path.join(path, 'theme.json'))
                    and not any(same_name(x, name) for x in self.theme_names())):
                try:
                    for d in [self.theme_dir_of(name, k) for k in KINDS] + [self.theme_path(name)]:
                        with contextlib.suppress(OSError):      # only the empty folders of a theme that is not there
                            os.rmdir(d)
                    rename_retry(path, os.path.join(self.themes_dir, name))
                    self.log.add('storage: theme %s put back (the Studio ended in the middle of a step)' % name)
                except OSError as e:            # it stays for the next start
                    self.log.add('storage: theme %s not put back from %s: %s' % (name, n, e))
            elif not n.startswith('.rename-'):
                shutil.rmtree(path, ignore_errors=True)

    # -- paths
    def theme_path(self, name=''):
        n = name or self.active
        if not theme_name_ok(n):
            raise ValueError('invalid theme name')
        return os.path.join(self.themes_dir, n)

    def theme_file(self, name=''):
        return os.path.join(self.theme_path(name), 'theme.json')

    def theme_dir_of(self, name, kind):
        return os.path.join(self.theme_path(name), kind)

    def asset_dir(self, sub):
        return os.path.join(self.assets_dir, *sub.split('/'))

    def exists(self, name):
        return theme_name_ok(name) and os.path.isfile(self.theme_file(name))

    def taken(self, name):
        """A theme (or a folder) of that name is there; names differing only in case count as the same."""
        if self.exists(name) or os.path.exists(os.path.join(self.themes_dir, name)):
            return True
        low = name.lower()
        try:
            return any(n.lower() == low for n in os.listdir(self.themes_dir))
        except OSError:
            return False

    def theme_names(self):
        try:
            names = os.listdir(self.themes_dir)
        except OSError:
            return []
        out = [n for n in names if theme_name_ok(n) and os.path.isfile(os.path.join(self.themes_dir, n, 'theme.json'))]
        return sorted(out, key=str.lower)

    def make_dirs(self, name):
        for k in KINDS:
            os.makedirs(self.theme_dir_of(name, k), exist_ok=True)

    # -- active theme
    def _active_file(self):
        return os.path.join(self.root, 'active_theme.txt')

    def set_active(self, name):
        with self.lock:
            self.active = name
            write_atomic(self._active_file(), name + '\n')

    def _load_active(self):
        try:
            name = self.disk_name(read_text_file(self._active_file(), 200).strip())
        except OSError:
            name = ''
        names = self.theme_names()
        if not self.exists(name):
            if name:
                self.log.add('storage: theme %s not found; Default is used if it exists' % name)
            name = 'Default' if 'Default' in names else (names[0] if names else 'Default')
        self.active = name
        if not names:
            self.new('Default', '')
        self.set_active(self.active)
        self.log.add('storage: active theme %s' % self.active)

    # -- theme file
    def read_path_text(self, path):
        raw = read_text_file(path)
        if not raw:
            return ''
        p = parse_theme_json(raw)
        if not p:
            self.log.add('theme: %s is not a theme.json (broken JSON?)' % path)
            return ''
        return text_of(p[1])

    def read_text(self, name=''):
        return self.read_path_text(self.theme_file(name))

    def info_of(self, name=''):
        n = name or self.active
        p = parse_theme_json(read_text_file(self.theme_file(n)))
        info = p[0].copy() if p else Info()
        if not p or not info.name:
            info.name = n
        return info

    def save(self, name, info, text):
        values, _ = values_of_text(text)
        i = info.copy()
        if not i.name:
            i.name = name or self.active
        with self.lock:
            return write_atomic(self.theme_file(name), json_text(i, values))

    # read and write under one lock: two saves at the same time must not undo each other
    def write(self, name, text):
        """zt_theme_write: new values, the theme's name / author / description stay."""
        with self.lock:
            file = self.theme_file(name)
            p = parse_theme_json(read_text_file(file))
            info = p[0].copy() if p else Info()
            if not p or not info.name:
                info.name = name or self.active
            return self.save(name, info, text)

    def info_set(self, name, info):
        with self.lock:
            text = self.read_text(name)
            return bool(text) and self.save(name, info, text)

    def set_field(self, name, key, value):
        """`key: 'value'` of the theme's values (added at the top when missing)."""
        with self.lock:
            text = self.read_text(name)
            if not text:
                return False
            values = [list(kv) for kv in values_of_text(text)[0]]
            new = "'" + value + "'"
            for kv in values:
                if kv[0] == key:
                    kv[1] = new
                    break
            else:
                values.insert(0, [key, new])
            return self.write(name, text_of(values))

    def carry_personal(self, from_text, to_name):
        """The folders and custom tile choices follow the user from theme to theme."""
        src = dict(theme_values(from_text))
        for k in PERSONAL:
            v = src.get(k, '')
            if len(v) < 2 or v[0] != "'" or v[-1] != "'":
                continue
            v = v[1:-1]
            cur = dict(theme_values(self.read_text(to_name))).get(k, '')
            if unquote(cur) != v and not self.set_field(to_name, k, v):
                self.log.add('storage: %s not carried to %s' % (k, to_name))

    @staticmethod
    def _with_personal(values, from_text):
        """The same for a theme that is not in its place yet: its values with the personal ones of from_text."""
        src = {k: v for k, v in theme_values(from_text) if k in PERSONAL and len(v) > 1 and v[0] == v[-1] == "'"}
        there = {k for k, _v in values}
        return [(k, v) for k, v in src.items() if k not in there] + [(k, src.get(k, v)) for k, v in values]

    def merged_script(self):
        return merge_script(self.factory, self.read_text(''))

    # -- themes
    def _dir_size(self, directory, depth=0):
        files = size = 0
        try:
            names = os.listdir(directory)
        except OSError:
            return 0, 0
        for n in names:
            p = os.path.join(directory, n)
            if depth > 4:
                continue
            if os.path.isdir(p):
                f, s = self._dir_size(p, depth + 1)
                files += f
                size += s
            elif not n.endswith('.part'):
                try:
                    size += os.path.getsize(p)
                    files += 1
                except OSError:
                    pass
        return files, size

    def themes_json(self):
        items = []
        for n in self.theme_names():
            files, size = self._dir_size(self.theme_path(n))
            try:
                st = os.stat(self.theme_file(n))
            except OSError:     # renamed or deleted since the names were read
                continue
            lst = []
            for k in KINDS:
                d = self.theme_dir_of(n, k)
                for f in list_files(d):
                    if '"' in f or '\\' in f:
                        continue
                    try:
                        lst.append([k, f, os.path.getsize(os.path.join(d, f))])
                    except OSError:
                        pass
            info = self.info_of(n)
            items.append({'name': n, 'files': max(0, files - 1), 'bytes': max(0, size - st.st_size),
                          'modified': int(st.st_mtime), 'title': info.name, 'author': info.author,
                          'description': info.description, 'list': lst})
        return json.dumps({'active': self.active, 'themes': items}, ensure_ascii=False, separators=(',', ':'))

    def disk_name(self, name):
        """The name as its folder is spelt ("default" -> "Default" on Windows); the name itself when none fits."""
        for n in self.theme_names():
            if same_name(n, name):
                return n
        return name

    def use(self, name):
        with self.lock:
            name = self.disk_name(name)
            if not self.exists(name):
                return 'no theme ' + name
            old = self.active
            if name != old:
                self.carry_personal(self.read_text(old), name)
            self.make_dirs(name)
            self.set_active(name)
            self.log.add('storage: theme %s in use (was %s)' % (name, old))
            return ''

    def new(self, name, frm):
        with self.lock:
            if not theme_name_ok(name):
                return 'invalid name (letters, digits, . - _ only)'
            if self.taken(name):
                return 'a theme called ' + name + ' already exists'
            info = Info()
            if not frm:
                text = self.factory
            else:
                if not self.exists(frm) or not (text := self.read_text(frm)):
                    return 'no theme ' + frm
                info = self.info_of(frm)
            info.name = name
            self.make_dirs(name)
            linked = 0
            if frm:
                for k in KINDS:
                    for f in list_files(self.theme_dir_of(frm, k)):
                        src = os.path.join(self.theme_dir_of(frm, k), f)
                        dst = os.path.join(self.theme_dir_of(name, k), f)
                        try:
                            os.link(src, dst)
                        except OSError:
                            try:
                                shutil.copy2(src, dst)
                            except OSError as e:        # no half copy that blocks the name
                                shutil.rmtree(self.theme_path(name), ignore_errors=True)
                                return 'cannot copy %s (%s)' % (f, e.strerror or e.errno)
                        linked += 1
            if not self.save(name, info, text):
                shutil.rmtree(self.theme_path(name), ignore_errors=True)
                return 'cannot write ' + self.theme_file(name)
            self.log.add('storage: theme %s made from %s (%d files)' % (name, frm or 'the factory theme', linked))
            return ''

    def rename(self, name, to):
        with self.lock:
            if not self.exists(name):
                return 'no theme ' + name
            if not theme_name_ok(to):
                return 'invalid name (letters, digits, . - _ only)'
            if to == name:
                return ''
            if not same_name(name, to) and self.taken(to):
                return 'a theme called ' + to + ' already exists'
            try:
                self._move(name, to)
            except OSError as e:
                return 'cannot rename (%s)' % (e.strerror or e.errno)
            self.log.add('storage: theme %s renamed %s' % (name, to))
            return ''

    def _move(self, name, to):
        """The theme's folder gets another name, all of it or not at all (OSError)."""
        old, new = self.theme_path(name), self.theme_path(to)
        if same_name(name, to):         # only the case changes: via a name in between
            mid = os.path.join(self.themes_dir, '.rename-' + name)
            rename_retry(old, mid)
            try:
                rename_retry(mid, new)
            except OSError:
                rename_retry(mid, old)
                raise
        else:
            rename_retry(old, new)
        for a in self.arriving:
            if same_name(a[0], name):
                a[0] = to
        # it has its new name: what fails from here on (another program holds the file) is no failed rename
        if same_name(self.active, name):
            self.set_active(to)
        try:
            self.make_dirs(to)
            info = self.info_of(to)
            info.name = to
            if not self.info_set(to, info):
                self.log.add('storage: %s: the name in its theme.json not changed' % to)
        except OSError as e:
            self.log.add('storage: %s: the name in its theme.json not changed: %s' % (to, e))

    def _aside(self, name, why='deleted'):
        """The theme's folder goes out of the way in one step: a file in it that is still open leaves the theme whole
        (OSError) instead of half of it. -> where it is now. why 'replaced': _put_back brings it back when nothing has
        taken its place."""
        gone = os.path.join(self.themes_dir, '.%s-%d-%s' % (why, time.time_ns(), name))
        rename_retry(self.theme_path(name), gone)
        return gone

    def _remove(self, name):
        """The theme goes with its files (OSError: it is still there, whole)."""
        gone = self._aside(name)
        for a in self.arriving:
            if same_name(a[0], name):
                a[0] = ''
        shutil.rmtree(gone, ignore_errors=True)

    @contextlib.contextmanager
    def follow(self, name):
        """While a file for the theme arrives: a list with the theme's name, which a rename changes and a delete empties."""
        a = [name]
        with self.lock:
            self.arriving.append(a)
        try:
            yield a
        finally:
            with self.lock:
                self.arriving = [x for x in self.arriving if x is not a]

    def delete(self, name):
        with self.lock:
            if not self.exists(name):
                return 'no theme ' + name
            if same_name(name, self.active):
                return 'the theme in use cannot be deleted: use another one first'
            try:
                self._remove(name)
            except OSError as e:
                return 'cannot delete %s (%s)' % (name, e.strerror or e.errno)
            self.log.add('storage: theme %s deleted with its files' % name)
            return ''

    def clear(self, name):
        with self.lock:
            if not self.exists(name):
                return 'no theme ' + name
            for k in KINDS:
                d = self.theme_dir_of(name, k)
                for f in list_files(d):
                    try:
                        os.remove(os.path.join(d, f))
                    except OSError:
                        pass
            self.make_dirs(name)
            self.log.add('storage: files of theme %s cleared' % name)
            return ''

    def clean(self, name, lst):
        with self.lock:
            if not self.exists(name):
                return 'no theme ' + name
            removed = 0
            for line in lst.split('\n'):
                line = line.rstrip('\r ')
                if '/' not in line:
                    continue
                kind, _, file = line.partition('/')
                # upload_name_ok: no "D:x" (on Windows a path on another drive), no separators
                if kind in KINDS and upload_name_ok(file):
                    try:
                        os.remove(os.path.join(self.theme_dir_of(name, kind), file))
                        removed += 1
                    except OSError:
                        pass
            self.log.add('storage: theme %s: %d unused files deleted' % (name, removed))
            return ''

    # -- the .ztheme of a theme (zt_theme_pack_plan)
    def _pack_used(self, k, values):
        def value(f):
            for kk, vv in values:
                if kk == f:
                    return vv
            return ''

        def on(f):
            return value(f) == 'true'
        if k == 'wallpaper':
            return on('wallpaperOn')
        if k == 'bgOverlay':
            return on('bgOverlayOn')
        if k == 'homeMusic':
            return on('homeMusicOn')
        if k == 'sysBg':
            return on('sysOn') and on('sysBgOn') and not on('sysBgWallpaper')
        if k == 'particlesImage':
            return on('particlesOn') and not unquote(value('particlesStyle'))
        if k in ('powerBtnIcon', 'trophyBtnIcon', 'padInfoIcon'):
            return on(k[:-4] + 'On')
        if re.fullmatch(r'deco\dIcon', k):
            return on(k[:5] + 'On')
        if k in ('tabsGroupLeft', 'tabsGroupRight'):
            return on('tabsGroup')
        if k.startswith('tabs') and k.endswith('Icon'):
            return on('tabsIconsOn')
        if re.fullmatch(r'footerIcon\d', k):
            return on('footer')
        return True

    def pack_plan(self, name, full=False, fill=None, clamp=False):
        """-> (error, plan); plan = theme, json, files [(rel, path, size)], missing, size.
        full (a backup): every file of the theme and its personal values too (folders, cover choices,
        favourites), nothing blanked; only the SteamGridDB key never leaves this PC.
        fill: {key: raw value} put in for keys the theme does not set itself.
        clamp: every number field moved inside field_bounds() (api_ps5_send, the one plan that
        reaches a real console); every other caller (download, backup, the classic editor) gets
        the theme's exact numbers back, clamped or not, same as it always has."""
        if not theme_name_ok(name):
            return 'invalid theme name', None
        text = self.read_text(name)
        if not text:
            return 'no theme ' + name, None
        values = theme_values(text)
        fonts = list_files(self.theme_dir_of(name, 'fonts'))
        files, seen, missing = [], set(), [0]
        out = 'var THEME = {\n'

        def add(kind, file):
            rel = kind + '/' + file
            if rel in seen:
                return
            seen.add(rel)
            if not file_name_ok(file):
                # the PS5 does not take this name from a .ztheme: say so instead of leaving it out silently
                self.log.add('pack: %s: %s has a name the PS5 does not take, left out' % (name, rel))
                missing[0] += 1
                return
            path = os.path.join(self.theme_dir_of(name, kind), file)
            if not os.path.isfile(path) and kind != 'fonts':
                legacy = os.path.join(self.assets_dir, 'backgrounds', file)
                if os.path.isfile(legacy):
                    path = legacy
            if not os.path.isfile(path):
                self.log.add('pack: %s: %s is not here, left out' % (name, rel))
                missing[0] += 1
                return
            files.append((rel, path, os.path.getsize(path)))
        for k, value in values:
            if k in (('steamGridKey',) if full else PACK_PERSONAL):
                continue
            v = unquote(value)
            wall = k in WALL_KEYS
            icon = is_icon_key(k)
            if v and (wall or icon) and not full and not self._pack_used(k, values):
                if wall or v.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.gif', '.mp4', '.mp3', '.m4a',
                                               '.aac', '.wav', '.at9', '.ogg')):
                    value = "''"
            elif v and '/' not in v:
                if wall:
                    add('wallpapers', v)
                elif icon and v.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                    add('icons', v)
                elif icon and os.path.isfile(os.path.join(self.theme_dir_of(name, 'icons'), v)):
                    self.log.add('pack: %s: icons/%s is not a PNG, JPEG or WebP, left out' % (name, v))
                    missing[0] += 1
                elif k == 'sysIcons':
                    for f in sys_icon_files(v):
                        add('icons', f)
                elif k in FONT_KEYS and v in fonts:
                    add('fonts', v)
                    stem = v[:v.rfind('.')] if '.' in v else v
                    for tail in ('-regular', '-roman'):
                        if stem.lower().endswith(tail):
                            stem = stem[:-len(tail)]
                    for f in fonts:
                        if f != v and f.startswith(stem + '-'):
                            add('fonts', f)
            out += '    %s: %s,\n' % (k, value)
        own = {k for k, _v in values}
        for k, value in (fill or {}).items():
            if k not in own:
                out += '    %s: %s,\n' % (k, value)
        out += '  };\n'
        if full:
            for kind in KINDS:
                for f in list_files(self.theme_dir_of(name, kind)):
                    add(kind, f)
        most = MAX_LOCAL_FILES if full else MAX_ASSETS
        if len(files) > most:
            return 'too many files for one .ztheme (%d, at most %d)' % (len(files), most), None
        pvals, _ = values_of_text(out)
        if clamp:
            pvals = [(k, clamp_number(k, v)) for k, v in pvals]
        js = json_text(self.info_of(name), pvals)
        size = 22
        for rel, _p, n in [('theme.json', '', len(js.encode('utf-8', 'replace')))] + files:
            size += 30 + 16 + 46 + 2 * len(rel) + n
        if size >= 0xFFFFFFFF:
            return "the theme's files are too big for one .ztheme (4 GB at most)", None
        return '', {'theme': name, 'json': js, 'files': files, 'missing': missing[0], 'size': size}

    def pack_zip(self, plan):
        """The .ztheme as a temporary file (stored entries: theme.json, wallpapers/, icons/, fonts/)."""
        tmp = tempfile.TemporaryFile()
        stamp = time.gmtime()[:6]
        try:
            with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_STORED, allowZip64=False) as z:
                zi = zipfile.ZipInfo('theme.json', date_time=stamp)
                zi.compress_type = zipfile.ZIP_STORED
                z.writestr(zi, plan['json'].encode('utf-8', 'replace'))
                for rel, path, _size in plan['files']:
                    zi = zipfile.ZipInfo(rel, date_time=stamp)
                    zi.compress_type = zipfile.ZIP_STORED
                    with open(path, 'rb') as src, z.open(zi, 'w') as dst:
                        shutil.copyfileobj(src, dst, CHUNK)
        except (zipfile.LargeZipFile, OSError) as e:
            tmp.close()
            raise Refuse('cannot make the .ztheme: %s' % e)
        tmp.seek(0, os.SEEK_END)
        size = tmp.tell()
        tmp.seek(0)
        return tmp, size

    # -- installing a .ztheme / an older theme file (zt_install.cpp install_one)
    def free_name(self, n):
        if not self.taken(n):
            return n
        for i in range(2, 1000):
            tail = '-%d' % i
            base = n[:40 - len(tail)].rstrip('-.')
            m = base + tail
            if theme_name_ok(m) and not self.taken(m):
                return m
        return n

    def install_file(self, path, file_name, replace='', activate=True, budget=None, left=None):
        """-> (error, theme name). activate=False (the Studio): the theme in use stays the one in use, and a theme
        may have more files than the PS5 takes. budget: shared by the packs of a backup. left: a list that gets the
        names of the files left out (wrong type, damaged)."""
        dot = file_name.rfind('.')
        stem = file_name if dot <= 0 else file_name[:dot]
        with self.lock:
            try:
                stage = os.path.join(self.themes_dir, '.install-%d' % time.time_ns())
                os.mkdir(stage)
                return self._install_one(path, stem, replace, activate, stage, budget or Budget(),
                                         left if left is not None else [])
            except OSError as e:
                self.log.add('install: %s: %s' % (os.path.basename(path), e))
                return 'the theme could not be written (%s)' % (e.strerror or e.errno), ''
            finally:
                shutil.rmtree(stage, ignore_errors=True)

    def _install_one(self, path, stem, replace, activate, stage, budget, left):
        """The new theme is made in the folder stage and moved to its place when it is whole: a full disk or a broken
        pack never costs the theme it replaces."""
        most_entries, most_files = (MAX_ENTRIES, MAX_ASSETS) if activate else (MAX_LOCAL_FILES + 100, MAX_LOCAL_FILES)
        try:
            size = os.path.getsize(path)
            with open(path, 'rb') as f:
                head = f.read(4)
        except OSError:
            return 'cannot open', ''
        is_zip = size >= 22 and head == b'PK\x03\x04'
        info = Info()
        text = js = old_info = ''
        assets = []
        zf = None
        try:
            if is_zip:
                count = zip_entry_count(path)
                if count > most_entries * 8:    # an upper bound: long names and folders count too
                    return 'too many files in this pack', ''
                try:
                    zf = zipfile.ZipFile(path) if count >= 0 else None
                    entries = [e for e in zf.infolist() if not e.filename.endswith('/')] if zf else []
                except ZIP_ERRORS:
                    zf = None
                if zf is None:
                    return 'broken ZIP file', ''
                if len(entries) > most_entries:
                    return 'too many files in this pack', ''
                for e in entries:
                    if unsafe_entry_name(e.filename):
                        return 'unsafe file name in this pack: ' + repr(e.filename[:80]), ''
                unpacked = sum(e.file_size for e in entries)
                if unpacked > MAX_PACK:
                    return 'pack too big (more than 4 GB unpacked)', ''
                if unpacked + SPARE_DISK > shutil.disk_usage(self.themes_dir).free:
                    return 'not enough free space on this disk', ''

                def zip_text(e):
                    if e.file_size > MAX_TEXT:
                        return None
                    try:
                        with zf.open(e) as src:
                            data = src.read(MAX_TEXT + 1)
                    except ZIP_ERRORS:
                        return None
                    return data.decode('utf-8', 'replace') if len(data) <= MAX_TEXT else None
                base = ''
                for e in entries:
                    slash = e.filename.find('/')
                    file = e.filename[0 if slash < 0 else slash + 1:]
                    if ((e.filename == 'theme.json' or (file == 'theme.json' and e.filename.find('/', slash + 1) < 0))
                            and (not js or e.filename == 'theme.json')):
                        js = zip_text(e)
                        if js is None:
                            return 'cannot read theme.json', ''
                        base = e.filename[:-10]
                for e in entries:
                    if e.filename == 'theme.ztheme' and not js:
                        text = zip_text(e)
                        if text is None:
                            return 'cannot read theme.ztheme', ''
                    if e.filename == 'zhitheme.json':
                        old_info = zip_text(e) or ''
                    rel = e.filename
                    if base:
                        if not rel.startswith(base):
                            continue
                        rel = rel[len(base):]
                    elif rel.startswith('assets/'):
                        rel = rel[7:]
                    s1 = rel.find('/')
                    if s1 < 0 or rel.find('/', s1 + 1) >= 0 or s1 + 1 >= len(rel):
                        continue
                    if rel[:s1] in KINDS:
                        if len(assets) < most_files:
                            assets.append((e, rel))
                        else:
                            left.append(rel)
                if js:
                    p = parse_theme_json(js)
                    if not p:
                        return 'theme.json of this pack is not a ZhiThemes theme (format 2)', ''
                    info, values, dropped, _fmt = p
                    text = text_of(values)
                    origin = 'pack'
                    if dropped:
                        self.log.add('install: %s: %d values not plain values, left out' % (path, dropped))
                elif not text:
                    return 'no theme.json in this pack', ''
                else:
                    origin = 'old pack, translated'
            else:
                if size > MAX_TEXT:
                    return 'not a theme (too big for a theme text)', ''
                text = read_text_file(path)
                origin = 'old theme text, translated'
            if 'var THEME' not in text:
                return 'no theme.json and no "var THEME = {...}" block: not a ZhiThemes theme', ''
            if not info.name:
                info.name = quoted_after(old_info, '"name"', '"')
            if not info.name:
                info.name = quoted_after(text, 'themeName', "'")
            n = theme_safe(info.name) or theme_safe(stem) or 'New-theme'
            if not info.name:
                info.name = n
            if replace and self.exists(replace):
                n = self.disk_name(replace)
            else:
                asked = n
                n = self.free_name(n)
                if n != asked:
                    self.log.add('install: a theme %s is already there, this one becomes %s' % (asked, n))
            active = self.active
            there = self.exists(n)
            before = self.read_text(active) if n == active else ''
            for kind in KINDS:
                os.makedirs(os.path.join(stage, kind))
            files = 0
            renamed, used = {}, set()
            for e, rel in assets:
                kind, _, orig = rel.partition('/')
                file = orig if file_name_ok(orig) else upload_name(orig)
                if WIN_RESERVED.match(file.split('.')[0]):
                    file = 'f-' + file
                allowed = allowed_types(kind, file)
                if not allowed:
                    self.log.add('install: %s left out (not a %s file type)' % (rel, kind))
                    left.append(rel)
                    continue
                base, ext = os.path.splitext(file)
                for i in range(2, 100):         # two names of the pack can become the same one here
                    if (kind, file.lower()) not in used:
                        break
                    file = '%s-%d%s' % (base[:60], i, ext)
                used.add((kind, file.lower()))
                why = self._unpack(zf, e, os.path.join(stage, kind, file), allowed, budget)
                if why == 'cannot unpack' and there:    # damaged: the theme that is there is the better one
                    self.log.add('install: %s: cannot read %s, %s stays as it is' % (os.path.basename(path), rel, n))
                    return 'broken ZIP file', ''
                if why:
                    self.log.add('install: %s left out: %s' % (rel, why))
                    left.append(rel)
                    continue
                if file != orig:
                    renamed[orig] = file
                files += 1
            if renamed:         # only whole names: "_bg.png" is not a part of "my_bg.png"
                names = '|'.join(re.escape(o) for o in sorted(renamed, key=len, reverse=True))
                text = re.sub('(?<=[\'"=/])(?:%s)(?=[\'";])' % names, lambda m: renamed[m.group(0)], text)
            values = values_of_text(text)[0]
            if before:
                values = self._with_personal(values, before)
            if not write_atomic(os.path.join(stage, 'theme.json'), json_text(info, values)):
                return 'cannot write the theme (is the disk full?)', ''
            gone = self._aside(n, 'replaced') if there else ''
            try:
                rename_retry(stage, self.theme_path(n))
            except OSError:
                if gone:
                    rename_retry(gone, self.theme_path(n))
                raise
            if gone:
                try:        # under this name nothing brings it back
                    old = os.path.join(self.themes_dir, '.deleted-%d-%s' % (time.time_ns(), n))
                    rename_retry(gone, old)
                    gone = old
                except OSError:
                    pass
                shutil.rmtree(gone, ignore_errors=True)
            if n != active and activate:
                err = self.use(n)
                if err:
                    return err, ''
            self.log.add('install: %s -> theme %s (%s, %d of %d files%s)'
                         % (os.path.basename(path), n, origin, files, len(assets), ', replaced the old one' if there else ''))
            if left:
                self.log.add('install: %d file(s) of %s left out' % (len(left), n))
            return '', n
        finally:
            if zf is not None:
                zf.close()

    @staticmethod
    def _whole(zf, e):
        """Do the bytes of this file fit its checksum?"""
        try:
            with zf.open(e) as src:
                while src.read(CHUNK):
                    pass
            return True
        except ZIP_ERRORS:
            return False

    @staticmethod
    def _unpack(zf, e, dest, allowed, budget):
        """One file of a pack -> '' or why it is left out. A disk that cannot be written raises OSError."""
        if e.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            return 'packed in a way that cannot be read here'
        # pictures, videos and fonts hardly shrink in a ZIP: a file packed 100 times smaller is a ZIP bomb
        if e.file_size > (1 << 20) and e.file_size > 100 * max(e.compress_size, 1):
            return 'packed too small for its size'

        def chunks():
            try:
                with zf.open(e) as src:
                    while True:
                        chunk = src.read(CHUNK)
                        if not chunk:
                            return
                        yield chunk
            except ZIP_ERRORS:
                raise Refuse('cannot unpack')
        head = b''
        size = 0
        checked = False
        fd, tmp = temp_beside(dest, '.part')
        try:
            with os.fdopen(fd, 'wb') as out:
                for chunk in chunks():
                    size += len(chunk)
                    if size > e.file_size:
                        raise Refuse('bigger than the pack says')
                    if size > MAX_ASSET or len(chunk) > budget.left:
                        raise Refuse('too big')
                    budget.left -= len(chunk)
                    if not checked:
                        head += chunk[:16 - len(head)]
                        if len(head) == 16 or size >= e.file_size:
                            checked = True
                            if not type_ok(allowed, sniff(head)):
                                raise Refuse('not the kind of file its name says')
                    out.write(chunk)
            if not checked and not type_ok(allowed, sniff(head)):
                raise Refuse('not the kind of file its name says')
            replace_retry(tmp, dest)
            tmp = ''
            return ''
        except Refuse as why:
            if checked and str(why).startswith('not the kind') and not Store._whole(zf, e):
                return 'cannot unpack'      # its first bytes are damaged: no other kind of file
            return str(why)
        finally:
            if tmp:
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    # -- the Studio's view of the store (the theme in use of the classic editor is never changed, except when
    #    that very theme is deleted; then another one takes its place)
    def thumbs_dir(self):
        return os.path.join(self.root, 'Thumbs')

    def thumb_file(self, name):
        for ext in THUMB_EXTS:
            p = os.path.join(self.thumbs_dir(), name + '.' + ext)
            if os.path.isfile(p):
                return p
        return ''

    def thumb_del(self, name):
        for ext in THUMB_EXTS:
            try:
                os.remove(os.path.join(self.thumbs_dir(), name + '.' + ext))
            except OSError:
                pass

    def thumb_set(self, name, ext, data):
        """The new picture first, then one of another kind goes: a theme that has a thumbnail has one at every
        moment (the library asks for it while the editor saves it), and keeps the old one when writing fails."""
        with self.lock:
            if not write_atomic(os.path.join(self.thumbs_dir(), name + '.' + ext), data):
                return False
            for other in THUMB_EXTS:
                if other != ext:
                    try:
                        os.remove(os.path.join(self.thumbs_dir(), name + '.' + other))
                    except OSError:
                        pass
            return True

    def thumb_copy(self, src, dst):
        p = self.thumb_file(src)
        if not p:
            return
        try:
            with open(p, 'rb') as f:
                self.thumb_set(dst, p.rsplit('.', 1)[1], f.read(MAX_THUMB + 1))
        except OSError:
            pass

    def thumb_move(self, src, dst):
        """Also when only the case of the name changes (on Windows both names are one file)."""
        p = self.thumb_file(src)
        if not p or src == dst:
            return
        try:
            with open(p, 'rb') as f:
                data = f.read(MAX_THUMB + 1)
        except OSError:
            return
        self.thumb_del(src)
        self.thumb_set(dst, p.rsplit('.', 1)[1], data)

    def touch(self, name):
        """The theme counts as changed (its files changed): theme.json gets a new time."""
        try:
            os.utime(self.theme_file(name), None)
        except (OSError, ValueError):
            pass

    def assets_of(self, name):
        out = []
        for k in KINDS:
            d = self.theme_dir_of(name, k)
            for f in list_files(d):
                try:
                    out.append({'kind': k, 'file': f, 'size': os.path.getsize(os.path.join(d, f))})
                except OSError:
                    pass
        return out

    def summary(self, name):
        files, size = self._dir_size(self.theme_path(name))
        st = os.stat(self.theme_file(name))
        try:
            info = self.info_of(name)
        except OSError:     # held by another program for a moment: still a theme of the library
            info = Info(name)
        return {'name': name, 'title': info.name, 'author': info.author, 'description': info.description,
                'modified': int(st.st_mtime), 'files': max(0, files - 1), 'bytes': max(0, size - st.st_size),
                'hasThumb': bool(self.thumb_file(name))}

    def summaries(self):
        out = []
        for n in self.theme_names():
            try:
                out.append(self.summary(n))
            except OSError:
                pass
        return out

    def settings_of(self, name):
        text = self.read_text(name)
        if not text:        # never {}: the page would show an empty theme and save it over this one
            raise ApiError(500, 'damaged', 'theme.json of %s cannot be read' % name)
        return {k: json.loads(json_of(v)) for k, v in values_of_text(text)[0]}

    def revision(self, name):
        """Changes with every change of theme.json: a page that saves says which one it has read."""
        return hashlib.sha256(read_text_file(self.theme_file(name)).encode('utf-8', 'replace')).hexdigest()[:16]

    def detail(self, name):
        with self.lock:
            try:
                d = self.summary(name)
            except FileNotFoundError:       # renamed or deleted since the request came
                raise ApiError(404, 'not-found', 'no theme ' + name)
            d['settings'] = self.settings_of(name)
            d['assets'] = self.assets_of(name)
            d['rev'] = self.revision(name)
            return d

    def api_create(self, name, author, description, values, frm=''):
        """-> '' or a slug: invalid-name, exists, not-found, write-failed. values None = keep the copied ones."""
        with self.lock:
            if not theme_name_ok(name):
                return 'invalid-name'
            if self.taken(name):
                return 'exists'
            if frm:
                if not theme_name_ok(frm) or not self.exists(frm):
                    return 'not-found'
                if self.new(name, frm):
                    return 'write-failed'
                info = self.info_of(name)
                if author is not None:
                    info.author = author
                if description is not None:
                    info.description = description
                text = self.read_text(name) if values is None else text_of(values)
                if not self.save(name, info, text):
                    shutil.rmtree(self.theme_path(name), ignore_errors=True)
                    return 'write-failed'
                self.thumb_copy(frm, name)
            else:
                self.make_dirs(name)
                if not self.save(name, Info(name, author or '', description or ''), text_of(values or [])):
                    shutil.rmtree(self.theme_path(name), ignore_errors=True)
                    return 'write-failed'
            self.log.add('storage: theme %s made by the Studio (%s)' % (name, 'copy of ' + frm if frm else 'empty'))
            return ''

    def api_update(self, name, values, author=None, description=None, rev=''):
        """rev: the revision the page has read; another one on the disk (saved in a second window) -> 'changed'."""
        with self.lock:
            if not self.exists(name):
                return 'not-found'
            if rev and rev != self.revision(name):
                return 'changed'
            info = self.info_of(name)
            if author is not None:
                info.author = author
            if description is not None:
                info.description = description
            if not self.save(name, info, text_of(values)):
                return 'write-failed'
            return ''

    def api_rename(self, name, to):
        with self.lock:
            if not self.exists(name):
                return 'not-found'
            if not theme_name_ok(to):
                return 'invalid-name'
            if to == name:
                return ''
            if not same_name(name, to) and self.taken(to):
                return 'exists'
            try:
                self._move(name, to)
            except OSError as e:
                self.log.add('storage: %s not renamed: %s' % (name, e))
                return 'write-failed'
            self.thumb_move(name, to)
            self.log.add('storage: theme %s renamed %s by the Studio' % (name, to))
            return ''

    def api_delete(self, name):
        with self.lock:
            if not self.exists(name):
                return 'not-found'
            try:
                self._remove(name)
            except OSError as e:
                self.log.add('storage: %s not deleted: %s' % (name, e))
                return 'write-failed'
            self.thumb_del(name)
            if same_name(name, self.active):
                names = self.theme_names()
                if names:
                    self.set_active('Default' if 'Default' in names else names[0])
                else:
                    self.new('Default', '')
                    self.set_active('Default')
            self.log.add('storage: theme %s deleted with its files by the Studio' % name)
            return ''
