# -*- coding: utf-8 -*-
"""Theme text: the values of a theme, theme.json and the factory script.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import json
import os
import re

from .base import APP_DIR, IDENT, SAFE_ROOTS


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


_SYS_ICON = re.compile(r'\s*([a-z0-9_]{1,80})\s*=\s*([A-Za-z0-9][A-Za-z0-9._-]{0,78})\s*')


def sys_icon_files(v):
    """The picture files of a sysIcons value ('search=my.png;power=other.png'), each once, by the engine's rules
    (sysIconMap in theme.js): system icon name = uploaded .png / .jpg; the first entry of a name counts."""
    names, files = set(), {}
    for part in v.split(';'):
        m = _SYS_ICON.fullmatch(part)
        if not m or not m.group(2).lower().endswith(('.png', '.jpg', '.jpeg')) or m.group(1) in names:
            continue
        names.add(m.group(1))
        files[m.group(2)] = True
    return list(files)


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


MAX_VALUE = 256 << 10       # letters of one value, far more than any setting needs (the longest: folders, sysIcons)
MAX_SETTINGS = 5000         # settings of one theme (the engine knows fewer than 1000)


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
                if not js or len(js) > MAX_VALUE or len(values) >= MAX_SETTINGS or not key_ok(k) or not safe_value(js):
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
