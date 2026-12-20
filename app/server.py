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

Storage (like /user/data/ZhiThemes on the PS5):
  DIR/Themes/<Name>/theme.json (+ wallpapers/ icons/ fonts/), DIR/Assets/...,
  DIR/active_theme.txt, DIR/steamgrid.key, DIR/Logs/, DIR/Thumbs/, DIR/prefs.json, DIR/ps5.json
"""
import argparse
import hashlib
import http.client
import http.server
import io
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

APP_DIR = os.path.dirname(os.path.abspath(__file__))

ZT_NAME = 'ZhiThemes'
ZT_AUTHOR = 'Zhi'
ZT_VERSION = '0.1.1-alpha'
ZT_BUILD = 451
ZT_HOME = 'https://github.com/itsRealZhi/ZhiThemes'
ZT_KOFI = 'https://ko-fi.com/zhi'
FORK_NAME = 'PS5 Theme Studio'

KINDS = ('wallpapers', 'icons', 'fonts')
PERSONAL = ('folders', 'foldersIcon', 'customTileChoice', 'customBgChoice')
PACK_PERSONAL = PERSONAL + ('favorites', 'steamGridKey')
SAFE_ROOTS = ('/system/', '/system_ex/', '/preinst/', '/user/appmeta/', '/user/app/', '/user/data/ZhiThemes/',
              '/data/ZhiThemes/')

MAX_TEXT = 8 << 20          # theme.json / theme text
MAX_BODY = 24 << 20         # small request bodies
MAX_UPLOAD = 2 << 30        # one uploaded file
MAX_ENTRIES = 256           # ZIP entries in a pack
MAX_ASSETS = 64             # files unpacked from one pack
MAX_ASSET = 2 << 30         # one unpacked file
MAX_PACK = 4 << 30          # every unpacked file
CHUNK = 256 << 10

IDENT = frozenset('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_')
NAME_CHARS = re.compile(r'^[A-Za-z0-9._-]+$')
WIN_RESERVED = re.compile(r'^(con|prn|aux|nul|com[1-9]|lpt[1-9])$', re.I)


# ---------------------------------------------------------------------------
# THEME text: "var THEME = { key: value, ... };" (homeui_js_inject.cpp)
# ---------------------------------------------------------------------------

def find_block(src, head):
    at = src.find(head)
    if at < 0:
        return None
    op = src.find('{', at)
    if op < 0:
        return None
    end = src.find('};', op)
    if end < 0:
        return None
    return op + 1, end


def line_value(line):
    """'key: value' on one line -> (key, value start, value length) or None."""
    n = len(line)
    i = 0
    while i < n and line[i] in ' \t':
        i += 1
    k = i
    while i < n and line[i] in IDENT:
        i += 1
    if i == k or line[k] in '0123456789':
        return None
    key = line[k:i]
    while i < n and line[i] == ' ':
        i += 1
    if i >= n or line[i] != ':':
        return None
    i += 1
    while i < n and line[i] == ' ':
        i += 1
    if i >= n:
        return None
    e = i
    if line[i] == "'":
        e = line.find("'", i + 1)
        if e < 0:
            return None
        e += 1
    else:
        while e < n and line[e] not in ', /':
            e += 1
    if e - i <= 0:
        return None
    return key, i, e - i


def theme_values(src):
    """The (key, raw value) lines of the THEME block, in order."""
    b = find_block(src, 'var THEME')
    if not b:
        return []
    out = []
    for line in src[b[0]:b[1]].split('\n'):
        r = line_value(line)
        if r:
            out.append((r[0], line[r[1]:r[1] + r[2]]))
    return out


def safe_text(s):
    if '};' in s:
        return False    # would end the THEME block early (here and in the payload): every later value would be lost
    for ch in s:
        o = ord(ch)
        if o < 0x20 and o != 9:
            return False
    if '/' not in s:
        return True
    if '..' in s:
        return False
    if s[0] != '/':
        return True
    return s.startswith(SAFE_ROOTS)


def safe_value(v):
    """A theme value is data only: a number, true/false or a 'text' without a backslash."""
    if not v:
        return False
    if v == 'true' or v == 'false':
        return True
    if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
        return '\\' not in v and v.find("'", 1) == len(v) - 1 and safe_text(v[1:-1])
    if len(v) > 24:
        return False    # as value_js: no number of thousands of digits (json.loads refuses over 4300)
    i = 1 if v[0] == '-' else 0
    digits = dots = 0
    for ch in v[i:]:
        if ch in '0123456789':
            digits += 1
        elif ch == '.' and dots == 0:
            dots = 1
        else:
            return False
    return digits > 0


def key_ok(k):
    return 0 < len(k) <= 64 and k[0] not in '0123456789' and all(c in IDENT for c in k)


_FIELD_BOUNDS = None


def field_bounds():
    """key -> (min, max) for every number field, read once from studio/data/fields.json: the
    Studio's own field metadata (its min/max is already the full engine range, past the editor
    slider's own narrower one where real themes use more; see 'rangeExceptions' in that file).
    Used only for pack_plan(..., clamp=True), the one actually sent to a real PS5 (api_ps5_send):
    a stored theme's own numbers stay exact everywhere else (download, backup, duplicate, rename
    -- restoring a backup must give back precisely what was backed up), but an imported, restored
    or hand-edited .ztheme can carry a value the Studio's own editor would never produce, and the
    module's own native parser is not this project's code to make crash-proof against that."""
    global _FIELD_BOUNDS
    if _FIELD_BOUNDS is not None:
        return _FIELD_BOUNDS
    bounds = {}
    try:
        with open(os.path.join(APP_DIR, '..', 'studio', 'data', 'fields.json'), encoding='utf-8') as f:
            data = json.load(f)
        for field in data.get('fields', ()):
            lo, hi = field.get('min'), field.get('max')
            if (field.get('type') == 'number' and isinstance(lo, (int, float)) and isinstance(hi, (int, float))
                    and not isinstance(lo, bool) and not isinstance(hi, bool) and lo <= hi):
                bounds[field['key']] = (lo, hi)
    except (OSError, ValueError, TypeError, KeyError):
        pass    # no studio/ next to this file (classic-editor-only setup): nothing to clamp against
    _FIELD_BOUNDS = bounds
    return bounds


def clamp_number(k, v):
    """A number field's THEME-text value, moved inside the range field_bounds() has for it. Never
    touches a field field_bounds() does not know (every string/bool/color value, and a number
    field this Studio's own fields.json does not (yet) carry): those are safe_value's job only.
    A value that is not a plain number despite that (true/false or 'text' on a number field, from
    a hand-edited or corrupted .ztheme) is left alone too: not this check's job to fix the type."""
    bounds = field_bounds().get(k)
    if bounds is None:
        return v
    try:
        n = float(v)
    except ValueError:
        return v
    lo, hi = bounds
    if lo <= n <= hi:
        return v
    n = max(lo, min(hi, n))
    return str(int(n)) if n == int(n) else ('%.6f' % n).rstrip('0').rstrip('.')


def values_of_text(text):
    """The safe values of a THEME text, each key once (last wins, at the first place)."""
    out = []
    idx = {}
    bad = 0
    for k, v in theme_values(text):
        if k.startswith('homeTrophies'):
            k = 'fakeTrophies' + k[12:]
        if k == 'themeName':
            continue
        if not safe_value(v):
            bad += 1
            continue
        if k in idx:
            out[idx[k]] = (k, v)
        else:
            idx[k] = len(out)
            out.append((k, v))
    return out, bad


def text_of(values):
    return 'var THEME = {\n' + ''.join('    %s: %s,\n' % (k, v) for k, v in values) + '  };\n'


ICON_KEYS = frozenset(('searchIcon', 'settingsIcon', 'powerBtnIcon', 'trophyBtnIcon', 'padInfoIcon', 'tabsGameIcon',
                       'tabsMediaIcon', 'tabsRecentIcon', 'tabsFavIcon', 'tabsNeverIcon', 'tabsGroupLeft',
                       'tabsGroupRight', 'particlesImage'))
FONT_KEYS = frozenset(('elementFont', 'systemFont', 'systemFontBold', 'systemFontItalic', 'systemFontBoldItalic',
                       'footerIconFont'))
WALL_KEYS = frozenset(('wallpaper', 'bgOverlay', 'sysBg', 'homeMusic'))


def is_icon_key(k):
    return k in ICON_KEYS or re.fullmatch(r'deco[0-9]Icon', k) is not None or re.fullmatch(r'footerIcon[0-9]', k) is not None


def unquote(v):
    return v[1:-1] if len(v) >= 2 and v[0] == "'" and v[-1] == "'" else ''


# ---------------------------------------------------------------------------
# theme.json, format 2 (zt_theme_json.cpp)
# ---------------------------------------------------------------------------

class Info:
    __slots__ = ('name', 'author', 'description')

    def __init__(self, name='', author='', description=''):
        self.name, self.author, self.description = name, author, description

    def copy(self):
        return Info(self.name, self.author, self.description)


def json_quote(s):
    out = ['"']
    for ch in s:
        if ch == '"' or ch == '\\':
            out.append('\\' + ch)
        elif ord(ch) < 0x20:
            out.append('\\u%04x' % ord(ch))
        else:
            out.append(ch)
    out.append('"')
    return ''.join(out)


def json_number(v):
    neg = v[:1] == '-'
    d = v[1:] if neg else v
    if d[:1] == '.':
        d = '0' + d
    if d[-1:] == '.':
        d = d[:-1]
    while len(d) > 1 and d[0] == '0' and d[1] != '.':
        d = d[1:]
    return ('-' if neg else '') + d


def json_of(v):
    if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
        return json_quote(v[1:-1])
    if v == 'true' or v == 'false':
        return v
    return json_number(v)


def json_text(info, values):
    out = '{\n  "format": 2,\n'
    out += '  "name": %s,\n' % json_quote(info.name)
    out += '  "author": %s,\n' % json_quote(info.author)
    out += '  "description": %s,\n' % json_quote(info.description)
    out += '  "settings": {'
    for n, (k, v) in enumerate(values):
        out += (',\n    ' if n else '\n    ') + json_quote(k) + ': ' + json_of(v)
    out += '}\n}\n' if not values else '\n  }\n}\n'
    return out


class Num(str):
    """A JSON number kept as it is written."""


class Obj(list):
    """A JSON object as its (key, value) pairs."""


def _bad_constant(name):
    raise ValueError('bad constant ' + name)


def _atoi(s):
    m = re.match(r'-?\d+', s)
    return int(m.group(0)) if m else 0


def parse_theme_json(raw):
    """theme.json -> (Info, values, dropped, format) or None when it is not a theme.json."""
    if isinstance(raw, bytes):
        raw = raw.decode('utf-8', 'replace')
    if raw.startswith('﻿'):
        raw = raw[1:]
    try:
        top = json.loads(raw, object_pairs_hook=Obj, parse_int=Num, parse_float=Num, parse_constant=_bad_constant)
    except (ValueError, RecursionError):
        return None
    if not isinstance(top, Obj):
        return None
    info = Info()
    values = []
    idx = {}
    bad = fmt = 0
    settings = False
    for key, val in top:
        if key == 'format':
            if type(val) is not Num:
                return None
            fmt = _atoi(val)
        elif key in ('name', 'author', 'description'):
            if type(val) is str:
                setattr(info, key, val[:2000])
        elif key == 'settings':
            settings = True
            if not isinstance(val, Obj):
                return None
            for k, v in val:
                js = ''
                if type(v) is str:
                    if "'" not in v and '\\' not in v:
                        js = "'" + v + "'"
                elif v is True:
                    js = 'true'
                elif v is False:
                    js = 'false'
                elif type(v) is Num:
                    js = str(v)
                if not js or not key_ok(k) or not safe_value(js):
                    bad += 1
                    continue
                if k.startswith('homeTrophies'):
                    k = 'fakeTrophies' + k[12:]
                if k in idx:
                    values[idx[k]] = (k, js)
                else:
                    idx[k] = len(values)
                    values.append((k, js))
    if not settings or fmt < 2:
        return None
    return info, values, bad, fmt


# ---------------------------------------------------------------------------
# the factory theme (make_factory.py) and the script the editor gets
# ---------------------------------------------------------------------------

_FACTORY_LINE = re.compile(r"^(\s*)([A-Za-z_]\w*)(\s*:\s*)(-?\d+(?:\.\d+)?|true|false|'[^'\n]*')(\s*,?\s*)(/\*\s*(.*?)\s*\*/)?\s*$")
_FACTORY_STOCK = re.compile(r"\((-?\d+(?:\.\d+)?|true|false|'[^']*')\)\s*$")


def make_factory(src):
    """theme.js with every THEME field at the PS5 stock value (the number in parentheses)."""
    m = re.search(r'var\s+THEME\s*=\s*\{', src)
    if not m:
        return src
    start = m.end()
    end = src.index('};', start)
    out = []
    for line in src[start:end].split('\n'):
        lm = _FACTORY_LINE.match(line)
        if lm and lm.group(7):
            f = _FACTORY_STOCK.search(lm.group(7))
            if f and f.group(1) != lm.group(4):
                line = lm.group(1) + lm.group(2) + lm.group(3) + f.group(1) + lm.group(5) + (lm.group(6) or '')
        out.append(line)
    return src[:start] + '\n'.join(out) + src[end:]


def safe_tokens(block):
    """The user's TOKENS block: only "'name.x': safe value," lines are kept."""
    out = '\n'
    for line in block.split('\n'):
        i = len(line) - len(line.lstrip(' \t'))
        if i >= len(line) or line.startswith('/*', i):
            continue
        ok = line[i] == "'"
        k = i + 1
        while ok and k < len(line) and (line[k] in IDENT or line[k] in '.-'):
            k += 1
        ok = ok and k > i + 1 and k < len(line) and line[k] == "'"
        c = len(line) - len(line[k + 1:].lstrip(' ')) if ok else -1
        ok = ok and 0 <= c < len(line) and line[c] == ':'
        v = -1
        if ok:
            v = c + 1
            while v < len(line) and line[v] == ' ':
                v += 1
            ok = v < len(line)
        e = v
        if ok:
            if line[v] == "'":
                q = line.find("'", v + 1)
                e = q + 1 if q >= 0 else -1
            else:
                while e < len(line) and line[e] not in ', ':
                    e += 1
        ok = ok and e >= 0 and safe_value(line[v:e])
        if ok:
            rest = line[e:].lstrip(' ,')
            ok = rest == '' or (rest.startswith('/*') and rest.endswith('*/') and rest.find('*/') == len(rest) - 2)
        if not ok:
            continue
        out += '    ' + line[i:e] + ',\n'
    return out + '  '


def merge_script(base, user):
    """The script that runs: base (module code at factory values) + the user's values (merged_script())."""
    if not user:
        return base
    bt = find_block(base, 'var THEME')
    ut = find_block(user, 'var THEME')
    if bt is None or ut is None:
        return base
    values = {}
    ublock = user[ut[0]:ut[1]]
    for line in ublock.split('\n'):
        r = line_value(line)
        if not r:
            continue
        key = r[0]
        value = line[r[1]:r[1] + r[2]]
        if key.startswith('homeTrophies'):
            key = 'fakeTrophies' + key[12:]
        if len(key) == 11 and key.startswith('footerText'):
            if value == "''" and ('footerShow' + key[10:]) not in ublock:
                values.setdefault('footerShow' + key[10:], 'false')
            continue
        if safe_value(value):
            values.setdefault(key, value)
    out = [base[:bt[0]]]
    lines = []
    for line in base[bt[0]:bt[1]].split('\n'):
        r = line_value(line)
        if r and r[0] in values:
            line = line[:r[1]] + values[r[0]] + line[r[1] + r[2]:]
        lines.append(line)
    out.append('\n'.join(lines))
    rest = base[bt[1]:]
    bk = find_block(rest, 'var TOKENS')
    uk = find_block(user, 'var TOKENS')
    if bk and uk:
        rest = rest[:bk[0]] + safe_tokens(user[uk[0]:uk[1]]) + rest[bk[1]:]
    out.append(rest)
    return ''.join(out)


# ---------------------------------------------------------------------------
# names, file types, ZIP helpers (zt_storage.cpp, zt_install.cpp)
# ---------------------------------------------------------------------------

def theme_name_ok(name):
    if not name or len(name) > 40 or name[0] in '.-' or name[-1] == '.':
        return False
    if not NAME_CHARS.match(name) or WIN_RESERVED.match(name.split('.')[0]):
        return False
    return not name.endswith(('.ztheme', '.part', '.tmp'))


def file_name_ok(name):
    """name_ok(): what the PS5 accepts as the name of an uploaded file."""
    return (0 < len(name) < 80 and name[0] not in '._-' and bool(NAME_CHARS.match(name))
            and not WIN_RESERVED.match(name.split('.')[0]))


def upload_name_ok(name):
    """The checks of the upload routes (name[0] != '.')."""
    return (0 < len(name) < 80 and name[0] != '.' and bool(NAME_CHARS.match(name))
            and not WIN_RESERVED.match(name.split('.')[0]))


def theme_safe(s):
    """A theme name from any text: other letters become '-', at most 40."""
    n = ''
    for ch in s:
        k = ch if (ch.isascii() and (ch.isalnum() or ch in '._-')) else '-'
        if k == '-' and n.endswith('-'):
            continue
        n += k
    n = n.lstrip('.-')
    n = n[:40].rstrip('-.')
    return n if theme_name_ok(n) else ''


def fold_hash(data):
    h = 5381
    for c in data:
        h = ((h * 33) & 0xFFFFFFFF) ^ c
    digits = '0123456789abcdefghijklmnopqrstuvwxyz'
    out = ''
    while True:
        out = digits[h % 36] + out
        h //= 36
        if not h:
            break
    return out


def upload_name(name):
    """The editor's uploadName: a file name the PS5 accepts (60 letters at most, with a short hash)."""
    raw = name.encode('utf-8')
    n = ''
    for c in raw:
        ch = chr(c)
        k = ch if (c < 128 and (ch.isalnum() or ch in '._-')) else '_'
        if k == '_' and n.endswith('_'):
            continue
        n += k
    n = n.lstrip('._-')
    ext = ''
    dot = n.rfind('.')
    if dot >= 0 and 2 <= len(n) - dot <= 6 and n[dot + 1:].isalnum():
        ext = n[dot:]
    base = n[:len(n) - len(ext)]
    if len(n) > 60:
        base = base[:60 - len(ext) - 8].rstrip('._-')
        base += '_' + ('000000' + fold_hash(raw))[-6:]
    return (base or 'file') + ext


def sniff(h):
    n = len(h)
    if h[:8] == b'\x89PNG\r\n\x1a\n':
        return 'png'
    if n >= 3 and h[0] == 0xFF and h[1] == 0xD8 and h[2] == 0xFF:
        return 'jpg'
    if h[:6] in (b'GIF87a', b'GIF89a'):
        return 'gif'
    if h[:4] == b'RIFF' and h[8:12] == b'WEBP':
        return 'webp'
    if h[:4] == b'RIFF' and h[8:12] == b'WAVE':
        return 'wav'
    if h[4:8] == b'ftyp':
        return 'mp4'
    if h[:4] == b'\x1a\x45\xdf\xa3':
        return 'webm'
    if h[:4] == b'OggS':
        return 'ogg'
    if h[:3] == b'ID3' or (n >= 2 and h[0] == 0xFF and (h[1] & 0xE0) == 0xE0):
        return 'mp3'
    if h[:4] in (b'\x00\x01\x00\x00', b'OTTO', b'true', b'ttcf'):
        return 'font'
    return ''


def allowed_types(kind, file):
    ext = file.rsplit('.', 1)[1].lower() if '.' in file else ''
    picture = ext in ('png', 'jpg', 'jpeg', 'webp', 'gif')
    if kind == 'fonts':
        return 'font' if ext in ('ttf', 'otf', 'ttc') else ''
    if kind == 'icons':
        return 'png jpg webp gif' if picture else ''
    if kind != 'wallpapers':
        return ''
    if picture:
        return 'png jpg webp gif'
    if ext in ('mp4', 'm4v', 'mov', 'webm'):
        return 'mp4 webm'
    if ext in ('mp3', 'aac', 'm4a', 'wav', 'at9', 'ogg'):
        return 'mp3 mp4 wav ogg'
    return ''


def type_ok(allowed, typ):
    return bool(typ) and (' ' + typ + ' ') in (' ' + allowed + ' ')


def unsafe_entry_name(name):
    return ('\x00' in name or '\\' in name or name.startswith('/') or bool(re.match(r'^[A-Za-z]:', name))
            or '..' in name.split('/'))


def quoted_after(text, key, quote):
    at = text.find(key)
    if at < 0:
        return ''
    colon = text.find(':', at + len(key))
    if colon < 0:
        return ''
    q1 = colon + 1
    while q1 < len(text) and text[q1] in ' \t':
        q1 += 1
    if q1 >= len(text) or text[q1] != quote:
        return ''
    q2 = text.find(quote, q1 + 1)
    if q2 < 0 or q2 - q1 > 80:
        return ''
    return text[q1 + 1:q2]


def temp_beside(path, suffix='.tmp'):
    """A new temp file next to path, its own for each writer (two writers of the same file
    never share one): a dot file, so no listing shows it. Returns (fd, name)."""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    return tempfile.mkstemp(prefix='.%s.' % os.path.basename(path)[:40], suffix=suffix, dir=d)


def replace_retry(src, dst, tries=20):
    """os.replace(). On Windows it fails while another thread has dst open (a reader, a
    download streaming it): tried again for about a second."""
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.05)


def zip_entry_count(path):
    """The entry count in a ZIP's end record, read before zipfile parses the whole central
    directory (a small file with millions of entries would take gigabytes); -1 when unreadable.
    0xFFFF (ZIP64 with more entries) is above every limit here anyway."""
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            size = f.tell()
            back = min(size, 65536 + 22)
            f.seek(size - back)
            tail = f.read(back)
    except OSError:
        return -1
    at = tail.rfind(b'PK\x05\x06')
    if at < 0 or len(tail) - at < 22:
        return -1
    count = int.from_bytes(tail[at + 10:at + 12], 'little')
    # zipfile does not trust the count: it parses the whole central directory, whose size is here too.
    # Every entry there takes 46 bytes at least, so that size also bounds the real count.
    cd_size = int.from_bytes(tail[at + 12:at + 16], 'little')
    return max(count, cd_size // 46)


def same_name(a, b):
    """Theme names are folder names: on Windows "default" and "Default" are the same theme."""
    return (a or '').lower() == (b or '').lower()


def write_atomic(path, data):
    """Written to a temp file, synced, then renamed: a cut never leaves half a file."""
    if isinstance(data, str):
        data = data.encode('utf-8', 'replace')
    tmp = None
    try:
        fd, tmp = temp_beside(path)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        replace_retry(tmp, path)
        return True
    except OSError:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass
        return False


def read_text_file(path, limit=MAX_TEXT):
    try:
        with open(path, 'rb') as f:
            return f.read(limit).decode('utf-8', 'replace')
    except OSError:
        return ''


def list_files(directory):
    """Names of the plain files of a folder (no dot files, no .part/.tmp), sorted."""
    try:
        names = os.listdir(directory)
    except OSError:
        return []
    return sorted(n for n in names if n[0] != '.' and not n.endswith(('.part', '.tmp'))
                  and os.path.isfile(os.path.join(directory, n)))


class Refuse(Exception):
    pass


class Log:
    """zhithemes.log: kept in memory (tail) and on disk, one file for every session."""

    def __init__(self, logs_dir):
        self.dir = logs_dir
        self.path = os.path.join(logs_dir, 'zhithemes.log')
        self.lines = deque(maxlen=4000)
        self.lock = threading.Lock()
        os.makedirs(logs_dir, exist_ok=True)
        try:
            if os.path.getsize(self.path) > (16 << 20):
                os.replace(self.path, self.path + '.old')
        except OSError:
            pass
        self.add('==== session start %s | %s by %s (%s) | %s, modified version, not the original | python %s'
                 % (time.strftime('%Y-%m-%d %H:%M:%S'), ZT_NAME, ZT_AUTHOR, ZT_HOME, FORK_NAME,
                    sys.version.split()[0]), stamp=False)

    def add(self, text, stamp=True):
        line = ('[%s] ' % time.strftime('%H:%M:%S') if stamp else '') + text
        with self.lock:
            self.lines.append(line)
            try:
                with open(self.path, 'a', encoding='utf-8') as f:
                    f.write(line + '\n')
            except OSError:
                pass

    def tail(self, limit=24 << 10):
        with self.lock:
            try:
                with open(self.path, 'rb') as f:
                    f.seek(0, os.SEEK_END)
                    size = f.tell()
                    f.seek(max(0, size - limit))
                    data = f.read()
            except OSError:
                return '\n'.join(self.lines)
        text = data.decode('utf-8', 'replace')
        if size > limit and '\n' in text:
            text = text[text.index('\n') + 1:]
        return text

    def recent(self, count=200):
        with self.lock:
            return list(self.lines)[-count:]

    def clear(self):
        with self.lock:
            self.lines.clear()
            try:
                open(self.path, 'w').close()
            except OSError:
                pass


# ---------------------------------------------------------------------------
# storage: themes on disk
# ---------------------------------------------------------------------------

class Store:
    def __init__(self, data_dir, template_text, log):
        self.root = os.path.abspath(data_dir)
        self.themes_dir = os.path.join(self.root, 'Themes')
        self.assets_dir = os.path.join(self.root, 'Assets')
        self.lock = threading.RLock()
        self.log = log
        self.factory = make_factory(template_text.replace('\r\n', '\n'))
        os.makedirs(self.themes_dir, exist_ok=True)
        for n in os.listdir(self.themes_dir):       # what a delete could not remove while a file was open
            if n.startswith('.deleted-'):
                shutil.rmtree(os.path.join(self.themes_dir, n), ignore_errors=True)
        self.active = ''
        self._load_active()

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
        name = self.disk_name(read_text_file(self._active_file(), 200).strip())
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
            st = os.stat(self.theme_file(n))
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
                            shutil.copy2(src, dst)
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
            try:
                if name.lower() == to.lower():       # only the case changes: via a name in between (as api_rename)
                    mid = os.path.join(self.themes_dir, '.rename-%d' % os.getpid())
                    os.rename(self.theme_path(name), mid)
                    os.rename(mid, self.theme_path(to))
                elif self.taken(to):
                    return 'a theme called ' + to + ' already exists'
                else:
                    os.rename(self.theme_path(name), self.theme_path(to))
            except OSError as e:
                return 'cannot rename (%s)' % (e.strerror or e.errno)
            if same_name(self.active, name):
                self.set_active(to)
            self.make_dirs(to)
            info = self.info_of(to)
            info.name = to
            self.info_set(to, info)
            self.log.add('storage: theme %s renamed %s' % (name, to))
            return ''

    def delete(self, name):
        with self.lock:
            if not self.exists(name):
                return 'no theme ' + name
            if same_name(name, self.active):
                return 'the theme in use cannot be deleted: use another one first'
            shutil.rmtree(self.theme_path(name), ignore_errors=True)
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
        if len(files) > MAX_ASSETS:
            return 'too many files for one .ztheme (%d, at most %d)' % (len(files), MAX_ASSETS), None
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

    def install_file(self, path, file_name, replace='', activate=True):
        """-> (error, theme name). activate=False (the Studio): the theme in use stays the one in use."""
        dot = file_name.rfind('.')
        stem = file_name if dot <= 0 else file_name[:dot]
        with self.lock:
            return self._install_one(path, stem, replace, activate)

    def _install_one(self, path, stem, replace, activate=True):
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
                if zip_entry_count(path) > MAX_ENTRIES * 2:   # folders count too
                    return 'too many files in this pack', ''
                try:
                    zf = zipfile.ZipFile(path)
                    entries = [e for e in zf.infolist() if not e.filename.endswith('/')]
                except (zipfile.BadZipFile, OSError, NotImplementedError):
                    return 'broken ZIP file', ''
                if len(entries) > MAX_ENTRIES:
                    return 'too many files in this pack', ''
                for e in entries:
                    if unsafe_entry_name(e.filename):
                        return 'unsafe file name in this pack: ' + repr(e.filename[:80]), ''
                if sum(e.file_size for e in entries) > MAX_PACK:
                    return 'pack too big (more than 4 GB unpacked)', ''

                def zip_text(e):
                    if e.file_size > MAX_TEXT:
                        return None
                    try:
                        with zf.open(e) as src:
                            data = src.read(MAX_TEXT + 1)
                    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, zlib.error):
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
                    if rel[:s1] in KINDS and len(assets) < MAX_ASSETS:
                        assets.append((e, rel))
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
            err = self.clear(n) if there else self.new(n, '')
            if err:
                return err, ''
            files = refused = 0
            total = [0]
            for e, rel in assets:
                kind, _, orig = rel.partition('/')
                file = orig if file_name_ok(orig) else upload_name(orig)
                if WIN_RESERVED.match(file.split('.')[0]):
                    file = 'f-' + file
                allowed = allowed_types(kind, file)
                if not allowed:
                    self.log.add('install: %s left out (not a %s file type)' % (rel, kind))
                    refused += 1
                    continue
                if file != orig:
                    text = text.replace(orig, file)
                d = self.theme_dir_of(n, kind)
                os.makedirs(d, exist_ok=True)
                ok, why = self._unpack(zf, e, os.path.join(d, file), allowed, total)
                if not ok:
                    self.log.add('install: %s left out: %s' % (rel, why))
                    refused += 1
                    continue
                files += 1
            if not self.save(n, info, text):
                return 'cannot write ' + self.theme_file(n), ''
            if n == active:
                if before:
                    self.carry_personal(before, n)
            elif activate:
                err = self.use(n)
                if err:
                    return err, ''
            self.log.add('install: %s -> theme %s (%s, %d of %d files%s)'
                         % (os.path.basename(path), n, origin, files, len(assets), ', replaced the old one' if there else ''))
            if refused:
                self.log.add('install: %d file(s) of %s left out (wrong type or too big)' % (refused, n))
            return '', n
        finally:
            if zf is not None:
                zf.close()

    def _unpack(self, zf, e, dest, allowed, total):
        # pictures, videos and fonts hardly shrink in a ZIP: a file packed 100 times smaller is a ZIP bomb
        # (a small backup of such packs would otherwise fill the disk)
        if e.file_size > (1 << 20) and e.file_size > 100 * max(e.compress_size, 1):
            return False, 'packed too small for its size'
        fd, tmp = temp_beside(dest, '.part')
        os.close(fd)
        head = b''
        size = 0
        checked = False
        why = ''
        try:
            with zf.open(e) as src, open(tmp, 'wb') as out:
                while True:
                    chunk = src.read(CHUNK)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > e.file_size or size > MAX_ASSET or total[0] + size > MAX_PACK:
                        why = 'bigger than the pack says' if size > e.file_size else 'too big'
                        raise Refuse()
                    if not checked:
                        head += chunk[:16 - len(head)]
                        if len(head) == 16 or size >= e.file_size:
                            checked = True
                            if not type_ok(allowed, sniff(head)):
                                why = 'not the kind of file its name says'
                                raise Refuse()
                    out.write(chunk)
            if not checked and not type_ok(allowed, sniff(head)):
                why = 'not the kind of file its name says'
                raise Refuse()
            replace_retry(tmp, dest)
            total[0] += size
            return True, ''
        except (Refuse, zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, zlib.error):
            try:
                os.remove(tmp)
            except OSError:
                pass
            return False, why or 'cannot unpack'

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
        with self.lock:
            self.thumb_del(name)
            return write_atomic(os.path.join(self.thumbs_dir(), name + '.' + ext), data)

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
        info = self.info_of(name)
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
        values, _ = values_of_text(self.read_text(name))
        return {k: json.loads(json_of(v)) for k, v in values}

    def detail(self, name):
        d = self.summary(name)
        d['settings'] = self.settings_of(name)
        d['assets'] = self.assets_of(name)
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

    def api_update(self, name, values, author=None, description=None):
        with self.lock:
            if not self.exists(name):
                return 'not-found'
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
            try:
                if name.lower() == to.lower():       # only the case changes: via a name in between
                    mid = os.path.join(self.themes_dir, '.rename-%d' % os.getpid())
                    os.rename(self.theme_path(name), mid)
                    os.rename(mid, self.theme_path(to))
                elif self.taken(to):
                    return 'exists'
                else:
                    os.rename(self.theme_path(name), self.theme_path(to))
            except OSError:
                return 'write-failed'
            if same_name(self.active, name):
                self.set_active(to)
            self.make_dirs(to)
            info = self.info_of(to)
            info.name = to
            self.info_set(to, info)
            self.thumb_move(name, to)
            self.log.add('storage: theme %s renamed %s by the Studio' % (name, to))
            return ''

    def api_delete(self, name):
        with self.lock:
            if not self.exists(name):
                return 'not-found'
            path = self.theme_path(name)
            shutil.rmtree(path, ignore_errors=True)
            if os.path.exists(path):     # a file still open (a video being played): move the rest out of the way
                try:
                    os.rename(path, os.path.join(self.themes_dir, '.deleted-%d-%s' % (time.time_ns(), name)))
                except OSError:
                    pass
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


# ---------------------------------------------------------------------------
# Studio: helpers of the REST API (file types, ranges, settings <-> theme values, the PS5 link)
# ---------------------------------------------------------------------------

STUDIO_VERSION = '1.0.8'
API_PREFIX = '/api/v1'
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

PS5_TIMEOUT = 4.0           # seconds to connect to / hear from a PS5 for the small requests
MAX_API_JSON = 4 << 20
MAX_PREFS = 64 << 10
MAX_THUMB = 512 << 10
MAX_ASSET_UPLOAD = 512 << 20
MAX_RESTORE = 8 << 30
THUMB_EXTS = ('png', 'jpg', 'webp')
ASSET_EXT = {
    'wallpapers': ('png', 'jpg', 'jpeg', 'webp', 'gif', 'mp4', 'mp3', 'm4a', 'aac', 'wav', 'ogg', 'at9'),
    'icons': ('png', 'jpg', 'jpeg', 'webp'),
    'fonts': ('otf', 'ttf', 'ttc'),
}
MIME = {
    'html': 'text/html; charset=utf-8', 'css': 'text/css; charset=utf-8', 'js': 'text/javascript; charset=utf-8',
    'mjs': 'text/javascript; charset=utf-8', 'json': 'application/json; charset=utf-8',
    'webmanifest': 'application/manifest+json', 'txt': 'text/plain; charset=utf-8', 'map': 'application/json',
    'svg': 'image/svg+xml', 'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'webp': 'image/webp',
    'gif': 'image/gif', 'ico': 'image/x-icon', 'woff2': 'font/woff2', 'woff': 'font/woff', 'otf': 'font/otf',
    'ttf': 'font/ttf', 'ttc': 'font/collection', 'mp4': 'video/mp4', 'webm': 'video/webm', 'mp3': 'audio/mpeg',
    'm4a': 'audio/mp4', 'aac': 'audio/aac', 'wav': 'audio/wav', 'ogg': 'audio/ogg',
}
# the Studio page may only talk to this server and run its own scripts; change here if the app needs more
STUDIO_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
              "media-src 'self' blob: data:; font-src 'self' data:; connect-src 'self'; worker-src 'self' blob:; "
              "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
PS5_NETS = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16',
                                                    'fe80::/10', 'fc00::/7'))
HOST_LABEL = re.compile(r'^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$')


def mime_of(name):
    ext = name.rsplit('.', 1)[1].lower() if '.' in name else ''
    return MIME.get(ext, 'application/octet-stream')


def parse_range(header, size):
    """Range header -> None (none, or not understood: send everything), (first, last) or 'bad' (416)."""
    if not header:
        return None
    m = re.fullmatch(r'bytes=(\d*)-(\d*)', header.strip())
    if not m or (not m.group(1) and not m.group(2)):
        return None
    a, b = m.groups()
    if not a:
        n = int(b)
        if n == 0 or size == 0:
            return 'bad'
        return max(0, size - n), size - 1
    first = int(a)
    last = int(b) if b else size - 1
    if b and last < first:
        return None
    if first >= size:
        return 'bad'
    return first, min(last, size - 1)


def value_js(v):
    """A JSON value as the THEME text writes it ('' when it is not a plain value)."""
    if v is True:
        return 'true'
    if v is False:
        return 'false'
    if isinstance(v, str):
        return "'" + v + "'" if "'" not in v and '\\' not in v and '};' not in v else ''
    if isinstance(v, int):
        s = str(v)
    elif isinstance(v, float):
        if v != v or v in (float('inf'), float('-inf')):
            return ''
        s = repr(v)
        if 'e' in s or 'E' in s:
            s = format(Decimal(s), 'f')
        if s.endswith('.0'):
            s = s[:-2]
    else:
        return ''
    return s if len(s) <= 24 else ''


def settings_to_values(settings):
    """{key: JSON value} -> ([(key, THEME text value)], how many were left out). Same rules as the payload."""
    out, dropped = {}, 0
    for k, v in settings.items():
        if not isinstance(k, str) or not key_ok(k) or k == 'themeName':
            dropped += 1
            continue
        js = value_js(v)
        if not js or not safe_value(js):
            dropped += 1
            continue
        if k.startswith('homeTrophies'):
            k = 'fakeTrophies' + k[12:]
        out[k] = js
    return list(out.items()), dropped


class ApiError(Exception):
    def __init__(self, status, code, message, headers=None):
        super().__init__(message)
        self.status, self.code, self.message, self.headers = status, code, message, headers or {}


class Ps5Error(Exception):
    def __init__(self, reason, message=''):
        super().__init__(message or reason)
        self.reason, self.message = reason, message or reason


def ps5_check_host(host, allow_loopback=False):
    """The address of a PS5: a host of the own network (private / link-local address, *.local name). -> normalised
    host; ValueError(text) otherwise. Loopback only with allow_loopback (tests)."""
    h = (host or '').strip().lower() if isinstance(host, str) else ''
    if not h:
        raise ValueError('the address of the PS5 is missing')
    if len(h) > 253 or '://' in h or re.search(r'[\s/\\?#@%\x00-\x1f\x7f]', h):
        raise ValueError('give only the address of the PS5 (no http://, no path)')
    bare = h[1:-1] if h.startswith('[') and h.endswith(']') else h
    try:
        ip = ipaddress.ip_address(bare)
    except ValueError:
        ip = None
    if ip is not None:
        if getattr(ip, 'ipv4_mapped', None):
            ip = ip.ipv4_mapped
        if any(ip.version == n.version and ip in n for n in PS5_NETS) or (allow_loopback and ip.is_loopback):
            return str(ip)
        raise ValueError('only addresses of your own network can be used (10.x, 172.16-31.x, 192.168.x, 169.254.x)')
    if ':' in h:
        raise ValueError('give the address without a port: the port is a separate field')
    labels = h.split('.')
    if not all(HOST_LABEL.match(x) for x in labels):
        raise ValueError('not a valid host name')
    if (h.endswith('.local') and len(labels) >= 2) or (allow_loopback and h == 'localhost'):
        return h
    raise ValueError('only addresses of your own network or *.local names can be used')


def ps5_check_port(port):
    if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535:
        raise ValueError('the port must be a number from 1024 to 65535')
    return port


def resolve_name(host, port):
    return socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)


def ps5_resolve(host, port, allow_loopback=False):
    """The addresses to connect to; every one the name points to must be of the own network."""
    try:
        return [str(ipaddress.ip_address(host.strip('[]')))]
    except ValueError:
        pass
    try:
        infos = resolve_name(host, port)
    except (OSError, UnicodeError):
        raise Ps5Error('unreachable', 'cannot find ' + host)
    ips = []
    for _fam, _t, _p, _c, sa in infos:
        a = sa[0]
        try:
            ip = ipaddress.ip_address(a.split('%')[0])
        except ValueError:
            continue
        if getattr(ip, 'ipv4_mapped', None):
            ip = ip.ipv4_mapped
        if not (any(ip.version == n.version and ip in n for n in PS5_NETS) or (allow_loopback and ip.is_loopback)):
            raise Ps5Error('not-allowed', host + ' points outside your own network')
        if '%' not in a and str(ip) not in ips:
            ips.append(str(ip))
    if not ips:
        raise Ps5Error('unreachable', 'cannot find ' + host)
    ips.sort(key=lambda s: ':' in s)
    return ips


class Ps5Link:
    """One PS5 (the ZhiThemes editor's web server on it): plain HTTP, no redirects, no proxies."""

    def __init__(self, ips, port):
        self.ips, self.port = ips, port

    def request(self, method, path, body=None, size=0, connect_timeout=None, timeout=None, read_timeout=None,
                limit=4 << 20, ctype='application/octet-stream'):
        """-> (status, body bytes); body = a file object that is sent as it is read."""
        connect_timeout = PS5_TIMEOUT if connect_timeout is None else connect_timeout
        timeout = PS5_TIMEOUT if timeout is None else timeout
        last = Ps5Error('unreachable')
        for ip in self.ips:
            conn = http.client.HTTPConnection(ip, self.port, timeout=connect_timeout)
            try:
                try:
                    conn.connect()
                except TimeoutError:
                    last = Ps5Error('timeout', 'no answer from %s' % ip)
                    continue
                except OSError as e:
                    last = Ps5Error('unreachable', '%s: %s' % (ip, e.strerror or e))
                    continue
                conn.sock.settimeout(timeout)
                conn.putrequest(method, path, skip_accept_encoding=True)
                conn.putheader('User-Agent', 'PS5-Theme-Studio')
                conn.putheader('Connection', 'close')
                if method == 'POST':
                    conn.putheader('Content-Length', str(size))
                    conn.putheader('Content-Type', ctype)
                conn.endheaders()
                if body is not None:
                    while True:
                        chunk = body.read(CHUNK)
                        if not chunk:
                            break
                        conn.send(chunk)
                conn.sock.settimeout(read_timeout or timeout)
                resp = conn.getresponse()
                data = resp.read(limit + 1)
                if len(data) > limit:
                    raise Ps5Error('bad-response', 'the answer is too big')
                return resp.status, data
            except Ps5Error:
                raise
            except TimeoutError:
                raise Ps5Error('timeout', 'the PS5 did not answer in time')
            except (ConnectionError, http.client.IncompleteRead):
                raise Ps5Error('connection-lost', 'the connection to the PS5 broke')
            except (http.client.HTTPException, ValueError):
                raise Ps5Error('bad-response', 'that is not a ZhiThemes answer')
            except OSError as e:
                raise Ps5Error('unreachable', str(e.strerror or e))
            finally:
                conn.close()
        raise last


def ps5_sysinfo(link, connect_timeout=None, timeout=None):
    """-> {'ok': True, name, version, ...} or {'ok': False, 'reason': ...}; never raises for network problems."""
    try:
        status, body = link.request('GET', '/sysinfo', connect_timeout=connect_timeout, timeout=timeout,
                                    limit=256 << 10)
    except Ps5Error as e:
        return {'ok': False, 'reason': e.reason, 'message': e.message}
    try:
        obj = json.loads(body.decode('utf-8', 'replace'))
    except ValueError:
        obj = None
    if status != 200 or not isinstance(obj, dict) or 'zhithemes' not in str(obj.get('name', '')).lower():
        return {'ok': False, 'reason': 'not-zhithemes', 'message': 'this is not a ZhiThemes payload', 'status': status}
    return {'ok': True, 'name': str(obj.get('name', '')), 'version': obj.get('version', ''),
            'build': obj.get('build', 0), 'fw': obj.get('fw', ''), 'author': obj.get('author', ''), 'raw': obj}


def local_ipv4():
    """The PC's own address on the network it uses (a UDP socket is connected, nothing is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1', 9))
        return s.getsockname()[0]
    except OSError:
        return ''
    finally:
        s.close()


def default_scan_hosts():
    """The other 253 addresses of the PC's own /24, when that is a private network."""
    me = local_ipv4()
    try:
        ip = ipaddress.ip_address(me)
    except ValueError:
        return []
    if ip.version != 4 or not any(ip in n for n in PS5_NETS if n.version == 4):
        return []
    base = me.rsplit('.', 1)[0]
    return [base + '.%d' % i for i in range(1, 255) if base + '.%d' % i != me]


# ---------------------------------------------------------------------------
# the console's stand-ins (games, icons) and the editor's measurements
# ---------------------------------------------------------------------------

GAMES = [('PPSA19115', 'DAVE THE DIVER'), ('PPSA01474', 'Ratchet & Clank'), ('PPSA99360', 'PS5-ECAM'),
         ('PPSA99000', 'Game 3'), ('PPSA99764', 'Dolphin'), ('PPSA09076', 'DREDGE'), ('PPSA18026', 'Planet Zoo'),
         ('PPSA99008', 'Emulator'), ('PPSA01528', 'Overcooked'), ('PPSA99403', 'NFS Most Wanted'),
         ('PPSA99309', 'Wind Waker'), ('PPSA34015', 'EA FC 27'), ('NPXS40071', 'Game Library')] + \
        [('PPSA%05d' % (50000 + i), 'Extra game %d' % (i + 1)) for i in range(30)]


def games_json():
    items = [{'id': i, 'name': n, 'icon': '/user/app/%s/sce_sys/icon0.png' % i, 'space': 'game'} for i, n in GAMES]
    items.append({'id': 'PPSA77001', 'name': 'YouTube', 'icon': '/user/app/PPSA77001/sce_sys/icon0.png', 'space': 'media'})
    items.append({'id': 'PPSA77002', 'name': 'Netflix', 'icon': '/user/app/PPSA77002/sce_sys/icon0.png', 'space': 'media'})
    return json.dumps(items, ensure_ascii=False, separators=(',', ':'))


def measures(script):
    """"layout" lines as the console writes them (stock Home measured + the theme's fields)."""
    v = {}
    for k, val in theme_values(script):
        try:
            v[k] = float(val)
        except ValueError:
            pass
    g = lambda k: v.get(k, 0)
    dy = g('rowOffsetY') + g('focusSize') - 168
    boxes = {
        ('home', 'tabs'): (84 + g('tabsX'), g('tabsY'), 611, 126, ['tabsX', 'tabsY']),
        ('home', 'search'): (1232 + g('iconsX') - g('clockGap') + g('searchX'), 35 + g('iconsY') + g('searchY'), 104, 56,
                             ['iconsX', 'iconsY', 'clockGap', 'searchX', 'searchY']),
        ('home', 'clock'): (1736 + g('iconsX'), 38 + g('iconsY') + g('clockY'), 100, 50, ['iconsX', 'iconsY', 'clockY']),
        ('home', 'row'): (0, 126 + g('rowOffsetY'), 1920, g('focusSize'), ['rowOffsetY', 'tileSize', 'focusSize']),
        ('hub', 'title'): (172 + g('titleX'), 1549 + dy + g('titleY'), 772, 76, ['titleX', 'titleY']),
        ('hub', 'buttons'): (172 + g('buttonsX'), 1705 + dy + g('buttonsY'), 422, 73, ['buttonsX', 'buttonsY']),
    }
    out = []
    for (app, name), (x, y, w, h, fields) in boxes.items():
        rec = ','.join('%s=%g' % (k, g(k)) for k in fields)
        out.append('js: THEME [%s] layout %s %d %d %d %d window %s' % (app, name, x, y, w, h, rec))
    t, f = g('tileSize'), g('focusSize')
    xs, x = [], 50
    for i in range(14):
        focus = i == 1
        y = 126 + g('rowOffsetY') + (g('focusY') if focus else 0)
        xs.append('%d:%d:%d' % (x + (g('focusX') if focus else 0), y, t))
        x += (f + 17) if focus else (t + 16 if i == 0 else t + 8)
    rec = ','.join('%s=%g' % (k, g(k)) for k in ['rowOffsetY', 'tileSize', 'focusSize', 'focusX', 'focusY'])
    out.append('js: THEME [home] layout tiles 50 126 1920 %d window %s xs=%s' % (t, rec, '/'.join(xs)))
    return out


# ---------------------------------------------------------------------------
# covers: the pictures of games on the console (customtile / custombg) and the THEME values that pick them
# ---------------------------------------------------------------------------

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


class BodyReader:
    """A request body for Ps5Link while it arrives: `head` (already read) first, then the rest from rfile.
    taken = the bytes read from rfile so far; cut = True when the sender stopped early."""

    def __init__(self, rfile, head, total):
        self.rfile, self.head, self.total, self.cut = rfile, head, total, False
        self.taken = len(head)

    def read(self, n):
        if self.head:
            out, self.head = self.head[:n], self.head[n:]
            return out
        want = min(n, self.total - self.taken)
        if want <= 0:
            return b''
        try:
            out = self.rfile.read(want)
        except OSError:
            out = b''
        if not out:
            self.cut = True
            raise ConnectionAbortedError('the upload stopped')
        self.taken += len(out)
        return out


class CountedInput:
    """A request's input while it is handled: counts the body bytes the handlers read, so an error answer
    can read away what is left first (Handler._read_away)."""

    def __init__(self, raw):
        self.raw, self.got = raw, 0

    def read(self, n=-1):
        out = self.raw.read(n)
        self.got += len(out)
        return out


# ---------------------------------------------------------------------------
# the web server
# ---------------------------------------------------------------------------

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
GALLERY_CACHE_SEC = 300
GALLERY_READ_SEC = 60          # the list or a preview, in all
GALLERY_INSTALL_SEC = 1800     # a theme file, in all
GALLERY_ID = re.compile(r'[a-z0-9][a-z0-9-]{0,47}')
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
        self.hh_port = HH_PORT                # Home Hider on the PS5 (another port only for stand-ins)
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
        old name is not taken for the gallery's."""
        with self.conf_lock:
            rec = self.gallery_record()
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
        return '\n'.join(lines + self.log.recent(200)) + '\n'


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlsplit(newurl)
        host = (u.hostname or '').lower()
        try:
            ipaddress.ip_address(host)
            literal = True
        except ValueError:
            literal = False
        if u.scheme != 'https' or literal or host == 'localhost' or host.endswith('.localhost'):
            raise urllib.error.HTTPError(newurl, code, 'redirect not allowed', headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        # urllib copies every header to the new address: the SteamGridDB key only goes to its own host
        if new is not None and host != (urllib.parse.urlsplit(req.full_url).hostname or '').lower():
            new.remove_header('Authorization')
        return new


_opener = urllib.request.build_opener(_Redirects)


def fetch(url, key='', timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': 'PS5-Theme-Creator'})
    if key:
        req.add_header('Authorization', 'Bearer ' + key)
    return _opener.open(req, timeout=timeout)


STORE_ERRORS = {
    'invalid-name': (400, 'invalid theme name (letters, digits, . - _ only, 40 at most)'),
    'exists': (409, 'a theme with that name already exists'),
    'not-found': (404, 'no such theme'),
    'write-failed': (500, 'the theme could not be written'),
}


class ApiMixin:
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
            f = open(path, 'rb')
        except OSError:
            raise ApiError(404, 'not-found', 'no such file')
        with f:
            st = os.fstat(f.fileno())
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
            left = last - first + 1
            self._begin(code, ctype, max(left, 0), hdr)
            f.seek(first)
            while left > 0:
                chunk = f.read(min(CHUNK, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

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
            return self._api_backup()
        if head == 'restore' and n == 1:
            only('POST')
            return self._api_restore()
        if head == 'update' and n == 1:
            only('GET')
            return self._api_send(self._api_update(q.get('refresh', [''])[0] == '1'))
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
            except ValueError:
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

    # -- themes
    def _api_theme_create(self):
        store = self.store
        body = self._json_body()
        name = body.get('name')
        if not isinstance(name, str):
            raise ApiError(400, 'invalid-name', 'name is required')
        author, desc = self._field(body, 'author', 80), self._field(body, 'description', 1000, True)
        values, dropped = self._settings(body, False)
        frm = body.get('from') or ''
        if not isinstance(frm, str):
            raise ApiError(400, 'bad-field', 'from must be the name of a theme')
        err = store.api_create(name, author, desc, values, frm)
        if err:
            raise self._store_error(err, frm if err == 'not-found' else name)
        d = store.detail(name)
        d['dropped'] = dropped
        self._api_send(d, 201)

    def _api_theme_put(self, name):
        store = self.store
        self._theme_arg(name, self._want())
        body = self._json_body()
        author, desc = self._field(body, 'author', 80), self._field(body, 'description', 1000, True)
        values, dropped = self._settings(body, True)
        err = store.api_update(name, values, author, desc)
        if err:
            raise self._store_error(err, name)
        d = store.detail(name)
        d['dropped'] = dropped
        self._api_send(d)

    def _api_theme_delete(self, name):
        self._theme_arg(name)
        err = self.store.api_delete(name)
        if err:
            raise self._store_error(err, name)
        self.be.gallery_moved(name)
        self._api_send({'deleted': name})

    def _api_theme_dup(self, name):
        self._theme_arg(name, self._want())
        to = self._json_body().get('to')
        if not isinstance(to, str):
            raise ApiError(400, 'invalid-name', 'to (the new name) is required')
        err = self.store.api_create(to, None, None, None, name)
        if err:
            raise self._store_error(err, to)
        self._api_send(self.store.detail(to), 201)

    def _api_theme_rename(self, name):
        self._theme_arg(name, self._want())
        to = self._json_body().get('to')
        if not isinstance(to, str):
            raise ApiError(400, 'invalid-name', 'to (the new name) is required')
        err = self.store.api_rename(name, to)
        if err:
            raise self._store_error(err, to)
        self.be.gallery_moved(name, to)
        self._api_send(self.store.detail(to))

    def _api_pack(self, name, q):
        store = self.store
        self._theme_arg(name)
        err, plan = store.pack_plan(name)
        if err:
            raise ApiError(400, 'pack-failed', err)
        if q.get('check') == '1':
            return self._api_send({'files': len(plan['files']), 'size': plan['size'], 'missing': plan['missing']})
        try:
            tmp, size = store.pack_zip(plan)
        except Refuse as e:
            raise ApiError(400, 'pack-failed', str(e))
        with tmp:
            self._begin(200, 'application/zip', size, {'Cache-Control': 'no-store',
                                                       'Content-Disposition': 'attachment; filename="%s.ztheme"' % name})
            shutil.copyfileobj(tmp, self.wfile, CHUNK)

    def _api_import(self, q):
        store = self.store
        want = self._want()
        replace = q.get('replace', '')
        if replace and (not theme_name_ok(replace) or not store.exists(replace)):
            self._refuse_body(want, ApiError(404, 'not-found', 'no theme ' + replace[:60]))
        if want == 0 or want > (4 << 30):
            self._refuse_body(want, ApiError(413 if want else 400, 'too-large' if want else 'empty',
                                             'file too big (4 GB at most)' if want else 'empty file'))
        tmp = self._recv_temp(want, '.studio-import-')
        try:
            err, theme = store.install_file(tmp, (q.get('name') or 'theme.ztheme')[:200], replace, activate=False)
        finally:
            self._unlink(tmp)
        if err:
            self.be.log.add('api: import %s: %s' % (q.get('name', ''), err))
            raise ApiError(400, 'bad-pack', err)
        self._api_send({'theme': theme}, 201)

    # -- files of a theme
    def _api_asset_post(self, name, kind, q):
        be, store = self.be, self.store
        want = self._want()
        self._theme_arg(name, want)

        def refuse(err):
            self._refuse_body(want, err)
        if kind not in KINDS:
            refuse(ApiError(400, 'invalid-kind', 'kind must be wallpapers, icons or fonts'))
        raw = q.get('filename', '')
        if not raw or len(raw) > 255:
            refuse(ApiError(400, 'bad-filename', 'filename is missing or too long'))
        file = upload_name(raw)
        dot = file.rfind('.')
        ext = file[dot + 1:].lower() if dot > 0 else ''
        if ext not in ASSET_EXT[kind]:
            refuse(ApiError(415, 'bad-type', 'a %s file must be one of: %s' % (kind, ', '.join(ASSET_EXT[kind]))))
        file = file[:dot + 1] + ext
        if WIN_RESERVED.match(file.split('.')[0]):
            file = 'f-' + file
        if not file_name_ok(file):
            refuse(ApiError(400, 'bad-filename', 'that file name cannot be used'))
        if want == 0:
            refuse(ApiError(400, 'empty', 'empty file'))
        if want > MAX_ASSET_UPLOAD:
            refuse(ApiError(413, 'too-large', 'file too big (512 MB at most)'))
        dest = os.path.join(store.theme_dir_of(name, kind), file)
        why = self._recv_checked(dest, want, allowed_types(kind, file), theme=name)
        if why:
            be.log.add('api: upload %s/%s to %s: %s' % (kind, file, name, why))
            raise {'bad-type': ApiError(415, 'bad-type', 'the file is not the kind of file its name says'),
                   'gone': ApiError(404, 'not-found', 'the theme was deleted'),
                   'incomplete': ApiError(400, 'incomplete', 'the upload did not arrive whole')}.get(
                       why, ApiError(500, 'write-failed', 'the file could not be written'))
        store.touch(name)
        be.log.add('api: upload %s/%s to %s (%d bytes)' % (kind, file, name, want))
        self._api_send({'kind': kind, 'file': file, 'size': want}, 201)

    def _recv_checked(self, dest, want, allowed, theme=None):
        """The body to dest while it arrives, checked against its type; '' or bad-type / incomplete / write-failed,
        or gone when the theme (a file of a theme) was deleted while the file arrived."""
        fd, tmp = temp_beside(dest, '.part')
        os.close(fd)
        got = 0
        head = b''
        try:
            with open(tmp, 'wb') as f:
                while got < want:
                    chunk = self.rfile.read(min(CHUNK, want - got))
                    if not chunk:
                        break
                    if len(head) < 16:
                        head += chunk[:16 - len(head)]
                    f.write(chunk)
                    got += len(chunk)
                f.flush()
                os.fsync(f.fileno())
        except OSError:
            self._drain(want - got)
            self._unlink(tmp)
            return 'write-failed'
        if got != want:
            self._unlink(tmp)
            return 'incomplete'
        if not type_ok(allowed, sniff(head)):
            self._unlink(tmp)
            return 'bad-type'
        with self.store.lock:
            if theme is not None and not self.store.exists(theme):
                # deleted meanwhile: on Windows the open .part kept its folders, which would block the name for good
                self._unlink(tmp)
                for d in (os.path.dirname(dest), os.path.dirname(os.path.dirname(dest))):
                    try:
                        os.rmdir(d)     # only when empty
                    except OSError:
                        pass
                return 'gone'
            try:
                replace_retry(tmp, dest)
            except OSError:
                self._unlink(tmp)
                return 'write-failed'
        return ''

    def _asset_path(self, name, kind, file):
        self._theme_arg(name)
        if kind not in KINDS:
            raise ApiError(400, 'invalid-kind', 'kind must be wallpapers, icons or fonts')
        if not upload_name_ok(file) or file.endswith(('.part', '.tmp')):
            raise ApiError(404, 'not-found', 'no such file')
        path = os.path.join(self.store.theme_dir_of(name, kind), file)
        if not os.path.isfile(path):
            raise ApiError(404, 'not-found', 'no such file')
        return path

    def _api_asset_get(self, name, kind, file):
        path = self._asset_path(name, kind, file)
        self._send_ranged(path, mime_of(file), {'Content-Disposition': 'inline'})

    def _api_asset_delete(self, name, kind, file):
        path = self._asset_path(name, kind, file)
        try:
            os.remove(path)
        except OSError:
            raise ApiError(500, 'write-failed', 'the file could not be deleted')
        self.store.touch(name)
        self.be.log.add('api: %s/%s deleted from %s' % (kind, file, name))
        self._api_send({'deleted': file})

    def _api_thumb(self, method, name):
        store = self.store
        want = self._want() if method == 'PUT' else 0
        self._theme_arg(name, want if method == 'PUT' else None)
        if method == 'GET':
            p = store.thumb_file(name)
            if not p:
                raise ApiError(404, 'not-found', 'this theme has no thumbnail')
            return self._send_ranged(p, mime_of(p))
        if method == 'DELETE':
            store.thumb_del(name)
            return self._api_send({'hasThumb': False})
        if want == 0:
            raise ApiError(400, 'empty', 'empty file')
        if want > MAX_THUMB:
            self._refuse_body(want, ApiError(413, 'too-large', 'a thumbnail is 512 KB at most'))
        data = self._body(want)
        if len(data) != want:
            raise ApiError(400, 'incomplete', 'the upload did not arrive whole')
        ext = {'png': 'png', 'jpg': 'jpg', 'webp': 'webp'}.get(sniff(data[:16]))
        if not ext:
            raise ApiError(415, 'bad-type', 'a thumbnail must be a PNG, JPEG or WebP picture')
        if not store.thumb_set(name, ext, data):
            raise ApiError(500, 'write-failed', 'the thumbnail could not be saved')
        self._api_send({'hasThumb': True, 'size': want})

    # -- backup and restore
    def _api_backup(self):
        store = self.store
        tmp = tempfile.TemporaryFile()
        stamp = time.gmtime()[:6]
        items = []
        with tmp:
            with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_STORED, allowZip64=True) as z:
                for n in store.theme_names():
                    err, plan = store.pack_plan(n, full=True)
                    if err:
                        items.append({'name': n, 'error': err})
                        continue
                    try:
                        inner, size = store.pack_zip(plan)
                    except Refuse as e:
                        items.append({'name': n, 'error': str(e)})
                        continue
                    with inner:
                        zi = zipfile.ZipInfo(n + '.ztheme', date_time=stamp)
                        zi.compress_type = zipfile.ZIP_STORED
                        with z.open(zi, 'w', force_zip64=True) as dst:
                            shutil.copyfileobj(inner, dst, CHUNK)
                    item = {'name': n, 'file': n + '.ztheme', 'files': len(plan['files']), 'size': size}
                    th = store.thumb_file(n)
                    if th:
                        try:
                            with open(th, 'rb') as f:
                                z.writestr('thumbs/' + os.path.basename(th), f.read(MAX_THUMB + 1))
                            item['thumb'] = 'thumbs/' + os.path.basename(th)
                        except OSError:
                            pass
                    items.append(item)
                z.writestr('manifest.json', json.dumps({
                    'app': 'PS5 Theme Studio', 'format': 1, 'created': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                    'engine': '%s %s by %s' % (ZT_NAME, ZT_VERSION, ZT_AUTHOR), 'themes': items}, indent=1))
            size = tmp.seek(0, os.SEEK_END)
            tmp.seek(0)
            name = 'ps5-theme-studio-backup-%s.zip' % time.strftime('%Y%m%d-%H%M%S')
            self._begin(200, 'application/zip', size, {'Cache-Control': 'no-store',
                                                       'Content-Disposition': 'attachment; filename="%s"' % name})
            shutil.copyfileobj(tmp, self.wfile, CHUNK)

    def _api_restore(self):
        want = self._want()
        if want == 0 or want > MAX_RESTORE:
            self._refuse_body(want, ApiError(413 if want else 400, 'too-large' if want else 'empty',
                                             'backup too big (8 GB at most)' if want else 'empty file'))
        tmp = self._recv_temp(want, '.studio-restore-')
        try:
            result = self._restore_zip(tmp)
        finally:
            self._unlink(tmp)
        self._api_send(result)

    def _restore_zip(self, path):
        store = self.store
        if zip_entry_count(path) > 2200:   # 1100 files plus their folders
            raise ApiError(400, 'bad-zip', 'too many files in this backup')
        try:
            zf = zipfile.ZipFile(path)
            entries = [e for e in zf.infolist() if not e.filename.endswith('/')]
        except (zipfile.BadZipFile, OSError, NotImplementedError):
            raise ApiError(400, 'bad-zip', 'that is not a backup file')
        with zf:
            if len(entries) > 1100:
                raise ApiError(400, 'bad-zip', 'too many files in this backup')
            if sum(e.file_size for e in entries) > MAX_RESTORE:
                raise ApiError(413, 'too-large', 'backup too big (8 GB unpacked at most)')
            for e in entries:
                if unsafe_entry_name(e.filename):
                    raise ApiError(400, 'bad-zip', 'unsafe file name in this backup')
            packs = [e for e in entries if '/' not in e.filename and e.filename.endswith('.ztheme')]
            if not packs:
                raise ApiError(400, 'not-a-backup', 'no themes in this file')
            restored, failed, names = [], [], {}
            for e in packs:
                stem = e.filename[:-7]
                tmp = ''
                try:
                    if e.file_size > (4 << 30):
                        raise Refuse('theme too big')
                    d = os.path.join(self.be.data_dir, 'Install')
                    os.makedirs(d, exist_ok=True)
                    fd, tmp = tempfile.mkstemp(prefix='.studio-restore-', suffix='.part', dir=d)
                    with os.fdopen(fd, 'wb') as out, zf.open(e) as src:
                        got = 0
                        while True:
                            chunk = src.read(CHUNK)
                            if not chunk:
                                break
                            got += len(chunk)
                            if got > e.file_size:
                                raise Refuse('bigger than the backup says')
                            out.write(chunk)
                    err, theme = store.install_file(tmp, e.filename, '', activate=False)
                    if err:
                        raise Refuse(err)
                    restored.append(theme)
                    names[stem] = theme
                except (Refuse, OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError, zlib.error) as ex:
                    failed.append({'file': e.filename, 'error': str(ex) or 'cannot unpack'})
                finally:
                    if tmp:
                        self._unlink(tmp)
            for e in entries:
                parts = e.filename.split('/')
                if len(parts) != 2 or parts[0] != 'thumbs' or '.' not in parts[1]:
                    continue
                stem, ext = parts[1].rsplit('.', 1)
                if ext not in THUMB_EXTS or stem not in names or e.file_size > MAX_THUMB:
                    continue
                try:
                    with zf.open(e) as src:
                        data = src.read(MAX_THUMB + 1)
                except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError, zlib.error):
                    continue
                if len(data) <= MAX_THUMB and sniff(data[:16]) == ext:
                    store.thumb_set(names[stem], ext, data)
        self.be.log.add('api: restore: %d themes restored, %d failed' % (len(restored), len(failed)))
        return {'restored': restored, 'failed': failed}

    # -- the PS5 link (only on request of the user, only to hosts of the own network)
    def _ps5_fail(self, e, **extra):
        out = {'ok': False, 'reason': e.reason, 'message': e.message}
        out.update(extra)
        return self._api_send(out)

    def _api_ps5(self, method, parts, only, q=None):
        be = self.be
        sub = parts[1] if len(parts) > 1 else ''
        if sub in ('games', 'icon', 'covers'):
            return self._api_covers(method, parts, only, q or {})
        if sub in ('home', 'live'):
            return self._api_home(method, parts, only, q or {})
        if len(parts) > 2:
            raise ApiError(404, 'not-found', 'no such API route')
        if not sub:
            only('GET', 'PUT')
            if method == 'GET':
                return self._api_send(be.ps5_config())
            body = self._json_body()
            host = body.get('host', '')
            port = body.get('port', 4444)
            if host in ('', None):      # forget the address
                host = ''
                try:
                    port = ps5_check_port(port)
                except ValueError as e:
                    raise ApiError(400, 'bad-port', str(e))
            else:
                host, port = be.ps5_check(host, port)
            if not be.ps5_config_put(host, port):
                raise ApiError(500, 'write-failed', 'the PS5 address could not be saved')
            return self._api_send(be.ps5_config())
        if sub == 'discover':
            only('POST')
            body = self._json_body(required=False)
            port = body.get('port', be.ps5_config()['port'])
            try:
                port = ps5_check_port(port)
            except ValueError as e:
                raise ApiError(400, 'bad-port', str(e))
            return self._api_send(be.discover(port))
        if sub not in ('test', 'send', 'themes', 'use'):
            raise ApiError(404, 'not-found', 'no such API route')
        only('GET' if sub == 'themes' else 'POST')
        body = self._json_body(required=False) if method == 'POST' else {}
        host, port = be.ps5_target(body)
        try:
            link = be.ps5_link(host, port)
        except Ps5Error as e:
            return self._ps5_fail(e, host=host, port=port)
        if sub == 'test':
            info = ps5_sysinfo(link)
            info.update(host=host, port=port)
            return self._api_send(info)
        if sub == 'send':
            return self._api_ps5_send(link, host, port, body)
        try:
            if sub == 'themes':
                status, data = link.request('GET', '/themes', limit=16 << 20)
            else:
                name = body.get('name')
                if not isinstance(name, str) or not theme_name_ok(name):
                    raise ApiError(400, 'invalid-name', STORE_ERRORS['invalid-name'][1])
                status, data = link.request('POST', '/themes/use?name=' + urllib.parse.quote(name, safe=''), size=0)
        except Ps5Error as e:
            return self._ps5_fail(e, host=host, port=port)
        if status != 200:
            return self._api_send({'ok': False, 'reason': 'rejected', 'status': status,
                                   'message': data.decode('utf-8', 'replace')[:300]})
        if sub == 'use':
            return self._api_send({'ok': True, 'name': name})
        try:
            obj = json.loads(data.decode('utf-8', 'replace'))
        except ValueError:
            obj = None
        if not isinstance(obj, dict):
            return self._api_send({'ok': False, 'reason': 'bad-response', 'message': 'that is not a ZhiThemes answer'})
        out = {'ok': True}
        out.update(obj)
        self._api_send(out)

    @staticmethod
    def _ps5_cover_switches(link):
        """The cover switches that are on in the console's active theme ({key: 'true'}). The Covers view writes
        them there, not into the copy on this PC: sending that theme again keeps them unless it sets them itself."""
        try:
            status, data = link.request('GET', '/theme.js', limit=16 << 20)
        except Ps5Error:
            return {}
        text = data.decode('utf-8', 'surrogateescape') if status == 200 else ''
        if find_block(text, 'var THEME') is None:
            return {}
        flags = cover_settings(text)
        return {k: 'true' for k in COVER_FLAGS if flags[k]}

    def _api_ps5_send(self, link, host, port, body):
        be, store = self.be, self.store
        theme = body.get('theme')
        activate = body.get('activate', True)
        if not isinstance(theme, str):
            raise ApiError(400, 'invalid-name', 'theme (the name of a theme) is required')
        if not isinstance(activate, bool):
            raise ApiError(400, 'bad-field', 'activate must be true or false')
        self._theme_arg(theme)
        err, plan = store.pack_plan(theme, clamp=True)
        if err:
            raise ApiError(400, 'pack-failed', err)
        t0 = time.time()
        info = ps5_sysinfo(link)
        if not info['ok']:
            info.update(host=host, port=port)
            return self._api_send(info)
        names, active_before = set(), ''
        try:
            status, data = link.request('GET', '/themes', limit=16 << 20)
            obj = json.loads(data.decode('utf-8', 'replace')) if status == 200 else {}
            if isinstance(obj, dict):
                names = {t.get('name') for t in obj.get('themes', []) if isinstance(t, dict)}
                active_before = obj.get('active') if isinstance(obj.get('active'), str) else ''
        except (Ps5Error, ValueError):
            pass
        target = theme_safe(store.info_of(theme).name) or theme_safe(theme) or theme
        replace = target in names
        kept = self._ps5_cover_switches(link) if replace and target == active_before else {}
        if kept:
            err, plan = store.pack_plan(theme, fill=kept, clamp=True)
            if err:
                raise ApiError(400, 'pack-failed', err)
            be.log.add('api: %s: the PS5 has %s on, kept where the theme does not set it' % (theme, ', '.join(sorted(kept))))
        path = '/install?name=' + urllib.parse.quote(upload_name(theme + '.ztheme'), safe='')
        if replace:
            path += '&replace=' + urllib.parse.quote(target, safe='')
        try:
            tmp, size = store.pack_zip(plan)
        except Refuse as e:
            raise ApiError(400, 'pack-failed', str(e))
        with tmp:
            try:
                status, data = link.request('POST', path, body=tmp, size=size, timeout=60, read_timeout=900)
            except Ps5Error as e:
                be.log.add('api: send %s to %s:%d failed: %s' % (theme, host, port, e.message))
                return self._ps5_fail(e, host=host, port=port)
        text = data.decode('utf-8', 'replace')
        if status != 200:
            be.log.add('api: send %s to %s:%d rejected (%d): %s' % (theme, host, port, status, text[:120]))
            return self._api_send({'ok': False, 'reason': 'rejected', 'status': status, 'message': text[:300]})
        try:
            installed = json.loads(text).get('theme') or target
        except (ValueError, AttributeError):
            installed = target
        activated = True
        warning = ''
        if not activate and active_before and installed != active_before:
            # the payload always uses a theme it installs: switch back to the one that was in use
            try:
                st2, _ = link.request('POST', '/themes/use?name=' + urllib.parse.quote(active_before, safe=''), size=0)
                activated = st2 != 200
                if st2 != 200:
                    warning = 'the PS5 refused to switch back to ' + active_before
            except Ps5Error as e:
                warning = 'could not switch back to %s: %s' % (active_before, e.message)
        be.log.add('api: %s sent to %s:%d as %s (%d bytes)' % (theme, host, port, installed, size))
        out = {'ok': True, 'theme': installed, 'replaced': replace, 'activated': activated, 'bytes': size,
               'seconds': round(time.time() - t0, 2), 'host': host, 'port': port}
        if warning:
            out['warning'] = warning
        self._api_send(out)

    # -- covers: the games of the console, the pictures they can show and the settings that pick them
    def _api_covers(self, method, parts, only, q):
        sub, rest = parts[1], parts[2:]
        if sub == 'games' and not rest:
            only('GET')
            return self._cv_games()
        if sub == 'icon' and not rest:
            only('GET')
            return self._cv_icon(q)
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
        if sub == 'install':
            only('POST')
            gid = self._json_body().get('id')
            it = self._gallery_find(gid if isinstance(gid, str) else '')
            return self._gallery_install(it)
        raise ApiError(404, 'not-found', 'no such API route')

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


class Handler(ApiMixin, http.server.BaseHTTPRequestHandler):
    server_version = 'PS5ThemeCreator'
    sys_version = ''
    timeout = 300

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
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        if not extra or 'X-Content-Type-Options' not in extra:
            self.send_header('X-Content-Type-Options', 'nosniff')
        if length is not None:
            self.send_header('Content-Length', str(length))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def _send(self, code, body, ctype='text/plain; charset=utf-8', extra=None):
        data = body.encode('utf-8') if isinstance(body, str) else body
        self._begin(code, ctype, len(data), extra)
        self.wfile.write(data)

    def _json(self, body, code=200):
        self._send(code, body, 'application/json')

    def _send_file(self, path, ctype='application/octet-stream', extra=None):
        try:
            f = open(path, 'rb')
        except OSError:
            return self._send(404, 'no such file')
        with f:
            size = os.fstat(f.fileno()).st_size
            self._begin(200, ctype, size, dict({'Cache-Control': 'no-store'}, **(extra or {})))
            shutil.copyfileobj(f, self.wfile, CHUNK)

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

    def _dispatch(self, method):
        raw = self.rfile
        self.rfile = CountedInput(raw)   # what the handlers read of the body (see _read_away)
        try:
            self._handle(method)
        finally:
            self.rfile = raw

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
            return self._send_file(fp, 'text/plain; charset=utf-8', {'Content-Disposition': 'attachment; filename="%s"' % name})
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
        why = self._recv_checked(os.path.join(folder, name), want, allowed,
                                 theme=(theme or store.active) if sub in KINDS else None)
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
    # the browser loads the Studio's many modules at once, each on a connection of its own (HTTP/1.0);
    # Python's default of 5 waiting connections made a slower PC refuse some of them (ERR_CONNECTION_REFUSED)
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
                scan_hosts=None, hh_port=HH_PORT, gallery_base=GALLERY_BASE, update_url=STUDIO_UPDATE_URL):
    """A server on 127.0.0.1 (port 0 = any free one); .backend has the store and the log."""
    backend = Backend(data_dir, app_dir, lang_dir, studio_dir, allow_loopback_ps5, scan_hosts, gallery_base, update_url)
    backend.hh_port = hh_port
    httpd = Server(('127.0.0.1', port), Handler)
    httpd.backend = backend
    return httpd


def studio_running(port):
    """Whether PS5 Theme Studio answers on this port of 127.0.0.1 (a second start of Start-Studio.bat)."""
    try:
        with urllib.request.urlopen('http://127.0.0.1:%d/api/v1/info' % port, timeout=3) as r:
            return json.loads(r.read(4096).decode('utf-8')).get('app') == 'studio'
    except Exception:  # anything else on that port, or nothing that answers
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
    ap.add_argument('--home-hider-port', type=int, default=HH_PORT,
                    help='port of Home Hider on the PS5 (default %d; another one only for stand-ins)' % HH_PORT)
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
    for i, want in enumerate(ports):
        try:
            httpd = make_server(args.data, want, studio_dir=args.studio, allow_loopback_ps5=args.allow_loopback_ps5,
                                hh_port=args.home_hider_port,
                                update_url='' if args.no_update_check else STUDIO_UPDATE_URL)
            break
        except OSError as e:
            print('cannot listen on 127.0.0.1:%d: %s' % (want, e), file=sys.stderr, flush=True)
            if args.open is None:
                return 1
            if i == 0 and studio_running(want):
                print('PS5 Theme Studio is running already at http://127.0.0.1:%d/ (in another window): opening it'
                      % want, flush=True)
                open_studio('http://127.0.0.1:%d/' % want, args.open)
                return 0
    if httpd is None:
        print('no free port found: please restart the PC and try again', file=sys.stderr)
        return 1
    port = httpd.server_address[1]
    if args.port and port != args.port:
        print('port %d is used by another program: the Studio uses port %d this time' % (args.port, port), flush=True)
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
