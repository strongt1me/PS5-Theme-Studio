#!/usr/bin/env python3
"""Extracts the metadata of every theme field -> studio/data/fields.json

Sources (read-only, nothing is copied by hand except where marked "mirror"):
  app/theme.js              the `var THEME = {...}` block: key, stock value (trailing "(...)" of the comment, like
                            make_factory.py), hint, theme.js section
  app/src/editor.src.html   FIELDS_EN (labels, hints), SECTION_EN, TABS, LAYOUT, MOVE, RANGES + range() rules,
                            DYNMAX, DEPENDS, BASIC / MODULE_FIELDS / EL / VIRT (-> "advanced"), RETIRED, EDITOR_HIDE,
                            the control chain of card() (selects and their options, colour keys, file pickers),
                            PACK_WALL / PACK_ICON / PACK_FONT + packUsed
  themes_examples/Themes/*.ztheme   used to validate the result (keys, types, ranges)

  python -I -X utf8 tools/extract_fields.py            write studio/data/fields.json and print the report
  python -I -X utf8 tools/extract_fields.py --report   only print the report (nothing is written)
  python -I -X utf8 tools/extract_fields.py --check    like the first, exit 1 when the report lists problems

Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).
"""
import glob
import json
import math
import os
import re
import sys
import zipfile
from collections import Counter, OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEME_JS = os.path.join(ROOT, 'app', 'theme.js')
EDITOR = os.path.join(ROOT, 'app', 'src', 'editor.src.html')
SAMPLES = os.path.join(ROOT, 'themes_examples', 'Themes', '*.ztheme')
OUT = os.path.join(ROOT, 'studio', 'data', 'fields.json')
CPP_INSTALL = os.path.join(ROOT, '..', 'research', 'alpha', 'ZhiThemes-0.1.1-alpha', 'src', 'source', 'shellui', 'src', 'zt_install.cpp')

# mirror of zt_install.cpp kPackPersonal (cross-checked with the C++ when the sources are next to the project)
PERSONAL = ['folders', 'foldersIcon', 'customTileChoice', 'customBgChoice', 'favorites', 'steamGridKey']
# the editor's generic X / Y slider rules (+-960 / +-540) are too small for real themes: offsets run across the
# whole screen and several X/Y fields are absolute positions (up to 1920 / 1080) -> the screen box in both directions
SCREEN_WIDEN = {'X$': 1920, 'Y$': 1080}
# numbers that have no slider in the editor (hidden / retired / dev fields): ranges read from their theme.js hints
# (extractor-added, not from the editor): [min, max, step, unit, zeroLabel]
HINT_RANGES = {
    'rowRepeatWindow': [50, 2000, 10, 'ms'],                   # "ms between presses to count as 'in a row'"
    'focusShimmerSpeed': [0, 5, 0.1, '×'],                     # "1 normal, 0.5 half, 0 stopped"
    'trophiesCorners': [0, 100, 1, 'px', 'Stock'],             # "corner radius; 0 = stock"
    'bgCleanTry': [1, 3, 1, ''],                               # "2 empty (best), 3 no picture, 1 miss"
    'homeMusicVolume': [0, 1, 0.05, '%'],                      # "video player only: volume 0-1"
    'footerBgWidth': [0, 1920, 10, 'px'],                      # footer background: width
    'footerBgHeight': [0, 1080, 10, 'px'],                     # footer background: height
    'sysListCorners': [0, 60, 1, 'px', 'Stock'],               # "native corners of the list rows, px; 0 = stock"
    'sysTabCorners': [0, 60, 1, 'px', 'Stock'],                # "native corners of the side bar tabs, px; 0 = stock"
    'panelTintStrength': [0, 1, 0.05, '%'],                    # "how much of the colour, 0-1"
    'foldersPosition': [0, 20, 1, '', 'First'],                # "position of folders without their own, 0 = first"
}
# ranges the native module sets wider than the editor's generic rules (these win over the rules):
# zt_native_theme.cpp clamps panelTintOpacity to 0-2, the editor's opacity rule would stop at 1
NATIVE_RANGES = {
    'panelTintOpacity': [0, 2, 0.05, '×'],                     # "1 = stock, 0.5 = more see-through, up to 2"
}
# fields that have their own editor instead of a card (editor PANEL_SKIP) and where
OWN_EDITOR = {'folders': 'folders tab', 'foldersIcon': 'folders tab', 'favorites': 'options menu "Add to favourites"',
              'customTileChoice': 'pictures tab', 'customBgChoice': 'pictures tab', 'themeName': 'theme list (Rename)',
              'avatarCrop': 'avatar maker'}


# ------------------------------------------------------------------ a small JavaScript literal reader
class Raw(str):
    """an expression the reader does not interpret (function, identifier...)"""


class JsReader:
    def __init__(self, s, i=0):
        self.s, self.i = s, i

    def ws(self):
        s = self.s
        while self.i < len(s):
            c = s[self.i]
            if c in ' \t\r\n':
                self.i += 1
            elif s.startswith('/*', self.i):
                self.i = s.index('*/', self.i) + 2
            elif s.startswith('//', self.i):
                j = s.find('\n', self.i)
                self.i = len(s) if j < 0 else j
            else:
                break

    def string(self):
        s, q = self.s, self.s[self.i]
        self.i += 1
        out = []
        while True:
            c = s[self.i]
            if c == '\\':
                n = s[self.i + 1]
                if n == 'u':
                    out.append(chr(int(s[self.i + 2:self.i + 6], 16)))
                    self.i += 6
                    continue
                if n == 'x':
                    out.append(chr(int(s[self.i + 2:self.i + 4], 16)))
                    self.i += 4
                    continue
                out.append({'n': '\n', 't': '\t', 'r': '\r'}.get(n, n))
                self.i += 2
            elif c == q:
                self.i += 1
                return ''.join(out)
            else:
                out.append(c)
                self.i += 1

    def raw(self):
        """an expression up to the next top-level , ] or }"""
        s, depth, start = self.s, 0, self.i
        while self.i < len(s):
            c = s[self.i]
            if c in '\'"`':
                self.string()
                continue
            if c in '([{':
                depth += 1
            elif c in ')]}':
                if depth == 0:
                    break
                depth -= 1
            elif c == ',' and depth == 0:
                break
            self.i += 1
        return s[start:self.i].strip()

    def value(self):
        self.ws()
        s, c = self.s, self.s[self.i]
        if c == '[':
            self.i += 1
            out = []
            while True:
                self.ws()
                if s[self.i] == ']':
                    self.i += 1
                    return out
                out.append(self.value())
                self.ws()
                if s[self.i] == ',':
                    self.i += 1
        if c == '{':
            self.i += 1
            out = OrderedDict()
            while True:
                self.ws()
                if s[self.i] == '}':
                    self.i += 1
                    return out
                if s[self.i] in '\'"':
                    key = self.string()
                else:
                    m = re.compile(r'[A-Za-z_$][\w$]*').match(s, self.i)
                    key = m.group(0)
                    self.i = m.end()
                self.ws()
                assert s[self.i] == ':', 'expected : after %r near %r' % (key, s[self.i - 20:self.i + 20])
                self.i += 1
                out[key] = self.value()
                self.ws()
                if s[self.i] == ',':
                    self.i += 1
        if c in '\'"':
            return self.string()
        m = re.compile(r'-?\d+(?:\.\d+)?(?![\w.])').match(s, self.i)
        if m:
            self.i = m.end()
            t = m.group(0)
            return float(t) if '.' in t else int(t)
        text = self.raw()
        return {'true': True, 'false': False, 'null': None}.get(text, Raw(text))


def js_value_after(src, pattern, flags=0):
    """parse the literal that follows `pattern` (a regex ending right before the value)"""
    m = re.search(pattern, src, flags)
    if not m:
        raise SystemExit('extract_fields: %r not found in the editor source' % pattern)
    return JsReader(src, m.end()).value()


def js_regex(src, name):
    """var NAME = /.../flags;  ->  compiled Python regex"""
    m = re.search(r'\bvar\s+' + name + r'\s*=\s*/(.+)/([a-z]*);', src)
    if not m:
        raise SystemExit('extract_fields: regex %s not found' % name)
    return re.compile(m.group(1), re.I if 'i' in m.group(2) else 0)


def jsre(body):
    return re.compile(body)


def balanced(src, i, open_c='{', close_c='}'):
    """index after the bracket that closes the one at src[i]"""
    depth = 0
    r = JsReader(src, i)
    while r.i < len(src):
        c = src[r.i]
        if c in '\'"`':
            r.string()
            continue
        if c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return r.i + 1
        r.i += 1
    raise SystemExit('unbalanced bracket')


# ------------------------------------------------------------------ theme.js
LINE = re.compile(r"^(\s*)([A-Za-z_]\w*)(\s*:\s*)(-?\d+(?:\.\d+)?|true|false|'[^'\n]*')(\s*,?\s*)(/\*\s*(.*?)\s*\*/)?\s*$")
SECTION = re.compile(r"^\s*/\*\s*-+\s*(.*?)\s*-+\s*\*/\s*$")
FACTORY = re.compile(r"\((-?\d+(?:\.\d+)?|true|false|'[^']*')\)\s*$")


def typed(token):
    if token == 'true':
        return True
    if token == 'false':
        return False
    if token[0] == "'":
        return token[1:-1]
    return float(token) if '.' in token else int(token)


def read_theme_js():
    src = open(THEME_JS, encoding='utf-8').read()
    start = re.search(r'var\s+THEME\s*=\s*\{', src).end()
    end = src.index('};', start)
    fields, section = [], 'general'
    for line in src[start:end].split('\n'):
        s = SECTION.match(line)
        if s:
            section = s.group(1)
            continue
        m = LINE.match(line)
        if not m:
            continue
        comment = m.group(7) or ''
        f = FACTORY.search(comment)
        block = typed(m.group(4))
        fields.append({'key': m.group(2), 'block': block, 'stock': typed(f.group(1)) if f else None, 'comment': comment,
                       'hint_js': FACTORY.sub('', comment).strip(), 'section_js': section})
    return fields


# ------------------------------------------------------------------ the editor
class Editor:
    def __init__(self):
        self.src = src = open(EDITOR, encoding='utf-8').read()
        self.fields_en = js_value_after(src, r'var FIELDS_EN = ')
        for i in (1, 2, 3):   # mirror of the loop right after FIELDS_EN (editor: [1, 2, 3].forEach)
            n = 'Box %d' % i
            self.fields_en['box%dOn' % i] = [n, 'Free background box (behind descriptions, names…)']
            self.fields_en['box%d' % i] = [n + ' colour', '']
            self.fields_en['box%dOpacity' % i] = [n + ' opacity', '0–1']
            self.fields_en['box%dX' % i] = [n + ' X', 'Distance from the left']
            self.fields_en['box%dY' % i] = [n + ' Y', 'Distance from the top']
            self.fields_en['box%dWidth' % i] = [n + ' width', '']
            self.fields_en['box%dHeight' % i] = [n + ' height', '']
            self.fields_en['box%dCorners' % i] = [n + ' corners', 'Corner radius']
        self.section_en = js_value_after(src, r'var SECTION_EN = ')
        self.tabs = js_value_after(src, r'var TABS = ')
        self.layout = js_value_after(src, r'var LAYOUT = ')
        self.move = js_value_after(src, r'var MOVE = ')
        self.ranges = js_value_after(src, r'var RANGES = ')
        self.basic = js_value_after(src, r'var BASIC = ')
        self.module_fields = js_value_after(src, r'var MODULE_FIELDS = ')
        self.el = js_value_after(src, r'var EL = ')
        self.virt = js_value_after(src, r'var VIRT = ')
        self.font_styles = js_value_after(src, r'var FONT_STYLES = ')
        self.align = js_value_after(src, r'var ALIGN = ')
        self.debug_items = js_value_after(src, r"var DBG = ")
        self.adv_only = js_regex(src, 'ADV_ONLY')
        self.retired = js_regex(src, 'RETIRED')
        self.editor_hide = js_regex(src, 'EDITOR_HIDE')
        self.old_title = js_regex(src, 'OLD_TITLE_KEYS')
        self.colour_key = js_regex(src, 'COLOUR_KEY')
        m = re.search(r'var RGB_KEY = (/[^/]+/), RGB_FOLDED = (/[^/]+/)', src)
        if not m:
            raise SystemExit('extract_fields: RGB_KEY/RGB_FOLDED not found (as one declaration) in the editor source')
        self.rgb_key = jsre(m.group(1)[1:-1])
        self.rgb_folded = jsre(m.group(2)[1:-1])
        self.panel_skip = js_regex(src, 'PANEL_SKIP')
        self.pack_wall = js_regex(src, 'PACK_WALL')
        self.pack_icon = js_regex(src, 'PACK_ICON')
        # the names of the PS5's system icons (iconid_<name> in Sce.PlayStation.PUI_UI3.rco)
        self.system_icons = re.search(r"var SYSTEM_ICONS = '([a-z0-9_,]+)'", src).group(1).split(',')
        self.pack_font = js_regex(src, 'PACK_FONT')
        self.audio_file = js_regex(src, 'AUDIO_FILE')
        self.select_re = jsre(re.search(r'else if \(/(Align\$\|\^elementFont[^\n]*?)/\.test\(f\.key\)\)', src).group(1))
        self.icon_re = jsre(re.search(r'else if \(/(\^\(search\|settings\|powerBtn[^\n]*?)/\.test\(f\.key\)\)', src).group(1))
        self.font_style_re = jsre(re.search(r'else if \(/(FontStyle\$\|\^fontStyle\$)/\.test\(f\.key\)\)', src).group(1))
        self.shadow_re = jsre(re.search(r'else if \(/(\^\(nameCopy\|user\|footer\)Shadow\$)/\.test\(f\.key\)\)', src).group(1))
        self.list_keys = ['tileVertical', 'nameCopyWrap', 'sysBgWallpaper']
        self._chain()
        self._ranges()
        self._depends()
        self._advanced()

    # --- the options of every select (the long ?: chain in card())
    def _chain(self):
        src = self.src
        a = src.index('options(sel, opts ? opts :')
        b = src.index(': ALIGN);', a)
        chain = src[a:b]
        self.opts_by_key, self.opts_by_re = {}, []
        for m in re.finditer(r"f\.key === '(\w+)'\s*\?\s*\[", chain):
            self.opts_by_key[m.group(1)] = self._pairs(JsReader(chain, m.end() - 1).value())
        for m in re.finditer(r"/(\^\([\w|]+\)\$)/\.test\(f\.key\)\s*\?\s*\[", chain):
            self.opts_by_re.append((jsre(m.group(1)), self._pairs(JsReader(chain, m.end() - 1).value())))
        # footerIconN (set before the chain: var opts = /^footerIcon\d$/.test(f.key) ? [[...]] : null)
        m = re.search(r"var opts = /\^footerIcon\\d\$/\.test\(f\.key\)\s*\?\s*\[", src)
        self.opts_footer_icon = self._pairs(JsReader(src, m.end() - 1).value())
        # focusShape: (foldField('tileVertical') === 'true' ? [A] : [B])
        m = re.search(r"f\.key === 'focusShape'\s*\?\s*\(foldField\('tileVertical'\) === 'true'\s*\?\s*\[", chain)
        r = JsReader(chain, m.end() - 1)
        first = self._pairs(r.value())
        r.ws()
        r.i += 1
        second = self._pairs(r.value())
        merged, seen = [], set()
        for o in second + first:
            if o['value'] not in seen:
                seen.add(o['value'])
                merged.append(o)
        self.opts_by_key['focusShape'] = merged
        # titleMode: (now ? [] : [['', 'From the old fields']]).concat([[...]])
        m = re.search(r"f\.key === 'titleMode'\s*\?\s*\(now \? \[\] : (\[\[[^\]]*\]\])\)\.concat\(\s*\[", chain)
        legacy = self._pairs(JsReader(chain, m.start(1)).value())
        modes = self._pairs(JsReader(chain, m.end() - 1).value())
        self.opts_by_key['titleMode'] = modes
        self.title_mode_legacy = legacy
        self.opts_align = self._pairs(self.align)
        self.opts_font_style = self._pairs(self.font_styles)

    @staticmethod
    def _pairs(arr):
        return [OrderedDict([('value', p[0]), ('label', p[1])]) for p in arr]

    def options_of(self, key):
        if key in self.opts_by_key:
            return self.opts_by_key[key]
        for rx, o in self.opts_by_re:
            if rx.search(key):
                return o
        if re.match(r'^footerIcon\d$', key):
            return self.opts_footer_icon
        if self.font_style_re.search(key):
            return self.opts_font_style
        return self.opts_align

    # --- slider ranges: RANGES, then the rule list of range(), then DYNMAX
    def _ranges(self):
        src = self.src
        a = src.index('function range(key, v) {')
        b = src.index('return [Math.min(r[0], v)', a)
        self.range_rules = []
        for m in re.finditer(r"else if \((.+?)\) r = (\[[^\]]*\]);", src[a:b]):
            self.range_rules.append((self._cond(m.group(1)), JsReader(m.group(2)).value()))
        self.dynmax = {}
        a = src.index('var DYNMAX = {')
        blk = src[a:balanced(src, src.index('{', a))]
        for m in re.finditer(r"(\w+): function \(c\) \{ return Math\.round\(\(num\(c\.(\w+)\) \|\| (\d+)\) / 2\); \}", blk):
            self.dynmax[m.group(1)] = {'of': [m.group(2)], 'fallback': int(m.group(3)), 'factor': 0.5, 'op': 'half'}
        for m in re.finditer(r"(\w+): function \(c\) \{ return Math\.round\(Math\.min\(num\(c\.(\w+)\), num\(c\.(\w+)\)\) / 2\); \}", blk):
            self.dynmax[m.group(1)] = {'of': [m.group(2), m.group(3)], 'factor': 0.5, 'op': 'half of the smaller'}

    @staticmethod
    def _cond(text):
        parts = []
        for p in text.split(' || '):
            p = p.strip()
            m = re.match(r"^key === '(\w+)'$", p)
            if m:
                parts.append(('eq', m.group(1)))
                continue
            m = re.match(r"^/(.+)/\.test\(key\)$", p)
            if m:
                parts.append(('re', jsre(m.group(1))))
                continue
            raise SystemExit('range(): unknown condition %r' % p)
        return parts

    def range_of(self, key, default):
        """(min, max, step, unit, zeroLabel, source)"""
        if key in self.ranges:
            r = self.ranges[key]
            return r[0], r[1], r[2], r[3] if len(r) > 3 else '', r[4] if len(r) > 4 else '', 'table'
        if key in NATIVE_RANGES:
            r = NATIVE_RANGES[key]
            return r[0], r[1], r[2], r[3], r[4] if len(r) > 4 else '', 'native'
        for cond, r in self.range_rules:
            for kind, x in cond:
                if (kind == 'eq' and key == x) or (kind == 're' and x.search(key)):
                    if kind == 're' and x.pattern in SCREEN_WIDEN:
                        w = SCREEN_WIDEN[x.pattern]
                        return -w, w, r[2], '', '', 'rule-widened'
                    return r[0], r[1], r[2], '', '', 'rule'
        if key in HINT_RANGES:
            r = HINT_RANGES[key]
            return r[0], r[1], r[2], r[3], r[4] if len(r) > 4 else '', 'hint'
        v = default if isinstance(default, (int, float)) else 0
        return min(0, v * 2), max(100, v * 2), 1, '', '', 'guess'

    # --- when a field applies: DEPENDS (+ dependAll) and DISABLED
    def _depends(self):
        src = self.src
        a = src.index('var DEPENDS = {')
        z = src.index('function applyDepends()', a)
        body = src[a:z]
        self.depends = OrderedDict()
        named = {}
        for m in re.finditer(r"var (\w+) = function \(c\) \{ return (.+?); \};", body):
            named[m.group(1)] = self._expr(m.group(2))
        first = body.index('{')
        end = balanced(body, first)
        for m in re.finditer(r"^\s{4}(\w+): function \(c\) \{", body[:end], re.M):
            o = body.index('{', m.end() - 1)
            e = balanced(body, o)
            self.depends[m.group(1)] = self._expr(re.sub(r'^\s*return\s+|;\s*$', '', body[o + 1:e - 1].strip()))
        for m in re.finditer(r"DEPENDS\.(\w+) = function \(c\) \{", body):
            o = body.index('{', m.end() - 1)
            e = balanced(body, o)
            self.depends[m.group(1)] = self._expr(re.sub(r'^\s*return\s+|;\s*$', '', body[o + 1:e - 1].strip()))
        for m in re.finditer(r"dependAll\(\[([^\]]*)\],\s*(\w+|function \(c\) \{)", body):
            keys = re.findall(r"'(\w+)'", m.group(1))
            if m.group(2) in named:
                expr = named[m.group(2)]
            else:
                o = body.index('{', m.end(1) - 1)
                e = balanced(body, o)
                expr = self._expr(re.sub(r'^\s*return\s+|;\s*$', '', body[o + 1:e - 1].strip()))
            for k in keys:
                self.depends[k] = expr
        self.disabled = {}
        pw = re.search(r"var plainWins = function \(c\) \{ return c\.(\w+) \? '([^']+)'", src)
        a = src.index('var DISABLED = {')
        for m in re.finditer(r"(\w+): (plainWins|plainWinsQuiet)", src[a:src.index('};', a)]):
            self.disabled[m.group(1)] = {'when': pw.group(1), 'reason': pw.group(2) if m.group(2) == 'plainWins' else None}

    @staticmethod
    def _expr(text):
        t = re.sub(r'\bc\.', '', text).strip()
        t = re.sub(r'\bisVideoName\(', 'isVideo(', t)
        return re.sub(r'\s+', ' ', t)

    # --- Advanced: the editor's own rule (ADV_ONLY, or only under "More options" in every module)
    def _advanced(self):
        mods = []
        mf = self.module_fields
        for e in self.el:
            e = dict(e)
            if e['id'] in mf:
                e['extra'] = mf[e['id']]
            mods.append(e)
        basic_set, more_set = set(), set()

        def put(keys, b):
            for x in keys:
                if not x or x[0] == '#':
                    continue
                if b is not None and x not in b:
                    more_set.add(x)
                else:
                    basic_set.add(x)
        for e in mods:
            base = [e.get(k) for k in ('toggle', 'hideKey', 'mx', 'my', 'grow', 'growW', 'growH')]
            base = [k for k in base if k and not k.startswith('_')]
            extra = e.get('extra')
            lst = extra if isinstance(extra, list) else (e.get('keys') or [])
            pre = base + ['#Options'] if (base and isinstance(extra, list) and extra and extra[0][0] != '#') else base
            keys = []
            for k in pre + lst:
                if k and (k[0] == '#' or k not in keys):
                    keys.append(k)
            b = self.basic.get(e['id'])
            put(keys, [x for x in base if x] + b if b is not None else None)
        for m in self.virt:
            put(m['keys'], self.basic.get(m['id']))
        self.adv_set = more_set - basic_set
        self.module_of = {}
        for e in mods:
            for k in (e.get('extra') or []):
                if k and k[0] != '#':
                    self.module_of.setdefault(k, e['id'])
        for m in self.virt:
            for k in m['keys']:
                if k[0] != '#':
                    self.module_of.setdefault(k, m['id'])
        self.debug_keys = set(k for e in mods if e['id'] == 'debugPanel' for k in (e.get('extra') or []))
        self.exp_virt = set(k for m in self.virt if m['id'] == 'scrExperimental' for k in m['keys'])

    def laid_out(self, k):
        if k in self.move:
            return True
        if re.match(r'^(footer|box[123]|deco[1-4])', k):
            return True
        return any(k in p[1] for parts in self.layout.values() for p in parts)

    def is_advanced(self, k):
        if self.adv_only.search(k):
            return True
        if self.laid_out(k):
            return False
        return k in self.adv_set

    # --- the effective section of a field (tabGroups())
    def effective_section(self, key, js_section):
        claim = {}
        for s, parts in self.layout.items():
            for p in parts:
                for k in p[1]:
                    claim[k] = s
        for k, s in self.move.items():
            claim[k] = s
        sec = claim.get(key, js_section)
        if sec != js_section and key not in claim:
            sec = js_section
        if sec == 'hide':
            if re.match(r'^hide(Store|AllApps|Gallery|TileName|Tiles)$', key):
                return 'hide row'
            if re.match(r'^hide(Tabs|Search|Settings|Profile|Clock)$', key):
                return 'hide top'
            return 'hide hub'
        if sec == 'bars':
            if re.match(r'^topBar(Bg|Opacity)', key):
                return 'top bar background'
            if key.startswith('footer'):
                return 'footer'
            if re.match(r'^box\d', key):
                return 'boxes'
            return 'bars'
        return sec


def pack_when(k):
    """mirror of the editor's packUsed(): when a picture/video/icon field goes into a .ztheme"""
    if k == 'wallpaper':
        return 'wallpaperOn'
    if k == 'bgOverlay':
        return 'bgOverlayOn'
    if k == 'homeMusic':
        return 'homeMusicOn'
    if k == 'sysBg':
        return 'sysOn && sysBgOn && !sysBgWallpaper'
    if k == 'particlesImage':
        return 'particlesOn && !particlesStyle'
    m = re.match(r'^(powerBtn|trophyBtn|padInfo)Icon$', k)
    if m:
        return m.group(1) + 'On'
    m = re.match(r'^deco(\d)Icon$', k)
    if m:
        return 'deco' + m.group(1) + 'On'
    if re.match(r'^tabsGroup(Left|Right)$', k):
        return 'tabsGroup'
    if re.match(r'^tabs(Game|Media|Recent|Fav|Never)Icon$', k):
        return 'tabsIconsOn'
    if re.match(r'^footerIcon\d$', k):
        return 'footer'
    return None


PACK_RULES = ["if (k === 'wallpaper') return on('wallpaperOn');", "if (k === 'bgOverlay') return on('bgOverlayOn');",
              "if (k === 'homeMusic') return on('homeMusicOn');",
              "if (k === 'sysBg') return on('sysOn') && on('sysBgOn') && !on('sysBgWallpaper');",
              "if (k === 'particlesImage') return on('particlesOn') && !textValue(vals.particlesStyle);",
              "if (bm) return on(bm[1] + 'On');", "if (m) return on('deco' + m[1] + 'On');",
              "if (/^tabsGroup(Left|Right)$/.test(k)) return on('tabsGroup');",
              "if (/^tabs(Game|Media|Recent|Fav|Never)Icon$/.test(k)) return on('tabsIconsOn');",
              "if (/^footerIcon\\d$/.test(k)) return on('footer');"]


TABLE_VARS = ['FIELDS_EN', 'SECTION_EN', 'RANGES', 'LAYOUT', 'MOVE', 'BASIC', 'MODULE_FIELDS', 'EL', 'VIRT', 'DEPENDS', 'DYNMAX', 'TABS']


def code_without_tables(src):
    """the editor source without comments and without the data tables that only list keys"""
    src = re.sub(r'/\*.*?\*/', ' ', src, flags=re.S)
    spans = []
    for name in TABLE_VARS:
        m = re.search(r'\bvar ' + name + r' = ', src)
        i = m.end()
        spans.append((m.start(), balanced(src, i, src[i], '}' if src[i] == '{' else ']')))
    for m in re.finditer(r'dependAll\(', src):
        spans.append((m.start(), balanced(src, m.end() - 1, '(', ')')))
    for m in re.finditer(r'DEPENDS\.\w+ = function \(c\) \{', src):
        spans.append((m.start(), balanced(src, m.end() - 1, '{', '}')))
    for m in re.finditer(r'^\s*var (ADV_ONLY|RETIRED|COLOUR_KEY|RGB_KEY|PANEL_SKIP|EDITOR_HIDE|OLD_TITLE_KEYS|BAR_BTN_KEYS|PACK_\w+|SYNC)\b[^\n]*', src, re.M):
        spans.append((m.start(), m.end()))
    out, last = [], 0
    for a, b in sorted(spans):
        if a > last:
            out.append(src[last:a])
        last = max(last, b)
    out.append(src[last:])
    return ''.join(out)


_SAMPLES = []


def load_samples():
    """[(theme name, settings)] of the example themes (homeTrophies* read as fakeTrophies*, like the payload)"""
    if not _SAMPLES:
        for path in sorted(glob.glob(SAMPLES)):
            with zipfile.ZipFile(path) as z:
                tj = json.loads(z.read('theme.json').decode('utf-8-sig'))
            _SAMPLES.append((os.path.basename(path)[:-7],
                             OrderedDict((re.sub(r'^homeTrophies', 'fakeTrophies', k), v) for k, v in tj['settings'].items())))
    return _SAMPLES


def humanize(key):
    return re.sub(r'^.', lambda m: m.group(0).upper(), re.sub(r'([a-z])([A-Z0-9])', r'\1 \2', key))


def jsnum(x):
    return int(x) if isinstance(x, float) and x == int(x) else x


# ------------------------------------------------------------------ build
def build():
    ed = Editor()
    tj = read_theme_js()

    # sections and tabs
    tab_of = {}
    tabs_out = []
    for i, t in enumerate(ed.tabs):
        tabs_out.append(OrderedDict([('id', t['id']), ('label', t['label']), ('order', i)] +
                                    ([('desc', t['desc'])] if t.get('desc') else []) +
                                    ([('sections', t['sections'])] if t.get('sections') else []) +
                                    ([('tool', True)] if t.get('tool') or t.get('tools') else []) +
                                    ([('soon', True)] if t.get('soon') else [])))
        for s in t.get('sections', []):
            tab_of.setdefault(s, t['id'])

    fields = []
    for i, f in enumerate(tj):
        k = f['key']
        stock_src = 'comment' if f['stock'] is not None else 'block'
        default = f['stock'] if f['stock'] is not None else f['block']
        en = ed.fields_en.get(k)
        label = en[0] if en else humanize(k)
        hint = en[1] if en else f['hint_js']
        section = ed.effective_section(k, f['section_js'])
        out = OrderedDict()
        out['key'] = k
        # ---- type, in the order of card()
        t = None
        extra = OrderedDict()
        if k == 'debugItems':
            t = 'enum'
            extra['multi'] = True
            extra['separator'] = ' '
            extra['options'] = [OrderedDict([('value', x), ('label', x)]) for x in ed.debug_items]
        elif k in ed.list_keys:
            t = 'bool'
            extra['control'] = 'select'
            if k == 'tileVertical':
                extra['controlOptions'] = [OrderedDict([('value', 'false'), ('label', 'Square 1:1 (PS5)')]), OrderedDict([('value', 'true'), ('label', 'Cover 2:3')])]
            elif k == 'sysBgWallpaper':
                extra['controlNote'] = 'one list for sysBgWallpaper + sysBgOn: None / the Home wallpaper (sysBgWallpaper) / own image (sysBgOn + sysBg)'
            else:
                extra['controlNote'] = 'one list for nameCopyWrap + nameCopyScroll: cut with … / more lines (wrap) / scroll sideways (nameCopyScroll)'
        elif isinstance(default, bool):
            t = 'bool'
        elif ed.font_style_re.search(k):
            t = 'enum'
            extra['options'] = ed.opts_font_style
            extra['legacyValues'] = ['element font', 'new font']
        elif ed.icon_re.search(k):
            t = 'file'
            extra['fileKind'] = 'icons'
            extra['accept'] = ['.png', '.jpg', '.jpeg', '.webp']
            extra['symbolic'] = k != 'particlesImage'    # also a PS5 system icon name or a controller button ('l1', 'id:<icon>')
        elif k == 'avatar':
            t = 'file'
            extra['fileKind'] = 'avatars'
            extra['accept'] = ['.gif', '.webp', '.png', '.jpg', '.jpeg', '.mp4', '.webm']
            extra['fileInPack'] = False
        elif k == 'homeMusic':
            t = 'file'
            extra['fileKind'] = 'wallpapers'
            extra['accept'] = ['.mp3', '.m4a', '.aac', '.wav', '.at9', '.ogg', '.mp4']
        elif k in ('wallpaper', 'bgOverlay', 'sysBg'):
            t = 'file'
            extra['fileKind'] = 'wallpapers'
            extra['accept'] = ['.png', '.jpg', '.jpeg'] + (['.mp4'] if k != 'bgOverlay' else [])
        elif ed.select_re.search(k):
            t = 'enum'
            opts = list(ed.options_of(k))
            if isinstance(default, str) and default and not any(o['value'] == default for o in opts) and k.startswith('footerIcon'):
                opts.append(OrderedDict([('value', default), ('label', default)]))
            extra['options'] = opts
            if k == 'titleMode':
                extra['legacyValues'] = ['']
            if ed.pack_font.search(k):
                extra['fileKind'] = 'fonts'
                extra['accept'] = ['.otf', '.ttf']
                extra['allowCustom'] = True     # the fonts uploaded to the theme come on top of the PS5 ones
            if k.startswith('footerIcon'):
                extra['allowCustom'] = True
        elif ed.shadow_re.search(k):
            t = 'number'
            extra['special'] = [OrderedDict([('value', -1), ('label', 'like the text shadow of all texts')]),
                                OrderedDict([('value', 0), ('label', 'none')])]
        elif ed.rgb_key.search(k) or ed.rgb_folded.search(k):
            t = 'number'
        elif isinstance(default, str) and ed.colour_key.search(k):
            t = 'color'
            extra['empty'] = default == ''
            if re.match(r'^#[0-9a-fA-F]{8}$', default):
                extra['alpha'] = True
        elif isinstance(default, str):
            t = 'string'
            if ed.pack_font.search(k):
                extra['fileKind'] = 'fonts'
                extra['accept'] = ['.otf', '.ttf']
        else:
            t = 'number'
        out['type'] = t
        out['default'] = default
        out['section'] = section
        out['label'] = label
        if hint:
            out['hint'] = hint
        if f['hint_js'] and f['hint_js'] != hint:
            out['hintJs'] = f['hint_js']
        if t == 'number':
            lo, hi, step, unit, zero, rsrc = ed.range_of(k, default)
            out['min'], out['max'], out['step'] = jsnum(lo), jsnum(hi), jsnum(step)
            if unit:
                out['unit'] = unit
            if zero:
                out['zeroLabel'] = zero
            out['rangeSource'] = rsrc
            if k in ed.dynmax:
                out['maxFrom'] = ed.dynmax[k]
            if ed.rgb_key.search(k) or ed.rgb_folded.search(k):
                out['min'], out['max'], out['step'] = 0, 255, 1
        for kk, vv in extra.items():
            out[kk] = vv
        # ---- file fields: kind + when the file goes into a .ztheme
        if ed.pack_wall.search(k) and 'fileKind' not in out:
            out['fileKind'] = 'wallpapers'
        if ed.pack_icon.search(k) and 'fileKind' not in out and not re.match(r'^footerIcon\d$', k):
            out['fileKind'] = 'icons'
        if ed.pack_font.search(k) and 'fileKind' not in out:
            out['fileKind'] = 'fonts'
        # ---- flags
        out['advanced'] = ed.is_advanced(k)
        out['experimental'] = bool(section == 'experimental' or k in ed.exp_virt or k in ed.debug_keys or (hint or '').startswith('Experimental'))
        out['personal'] = k in PERSONAL
        if k in ed.depends:
            out['visibleWhen'] = ed.depends[k]
        if k in ed.disabled:
            out['disabledWhen'] = ed.disabled[k]['when']
            if ed.disabled[k]['reason']:
                out['disabledReason'] = ed.disabled[k]['reason']
        # ---- how the editor shows it (omitted = a card of its own)
        if k in OWN_EDITOR:
            out['visibility'] = 'own-editor'
            out['visibilityNote'] = OWN_EDITOR[k]
        elif ed.rgb_folded.search(k):
            out['visibility'] = 'folded'
            out['visibilityNote'] = 'part of the colour picker on its R field'
        elif ed.old_title.search(k) or 'Detached' in k:
            out['visibility'] = 'legacy'
            out['visibilityNote'] = 'old name field (converted to titleMode)' if ed.old_title.search(k) else 'old detached icon (icons move with X/Y now)'
        elif ed.editor_hide.search(k):
            out['visibility'] = 'other-control'
            out['visibilityNote'] = 'no card: set by another control or left as it is (EDITOR_HIDE)'
        elif ed.retired.search(k):
            out['visibility'] = 'conditional'
            out['visibilityNote'] = 'retired: the editor shows it only while it differs from stock'
        pw = pack_when(k)
        if pw and 'fileKind' in out:
            out['packWhen'] = pw
        if ed.rgb_key.search(k) or ed.rgb_folded.search(k):
            m = re.match(r'^(focus(?:Line|Glow))([RGB])$', k)
            out['colorGroup'] = m.group(1)
            out['colorChannel'] = m.group(2).lower()
        out['defaultSource'] = stock_src
        out['themeJsSection'] = f['section_js']
        out['order'] = i
        fields.append(out)

    # ---- sections in the editor's order, with their groups
    used = []
    for f in fields:
        if f['section'] not in used:
            used.append(f['section'])
    ordered = []
    for t in ed.tabs:
        for s in t.get('sections', []):
            if s in used and s not in ordered:
                ordered.append(s)
    ordered += [s for s in used if s not in ordered]
    sections = []
    for n, sid in enumerate(ordered):
        sec_fields = [f['key'] for f in fields if f['section'] == sid]
        groups = []
        if sid in ed.layout:
            seen = set()
            for p in ed.layout[sid]:
                ks = [k for k in p[1] if k[0] != '#' and k in sec_fields and k not in seen]
                seen.update(ks)
                if ks:
                    g = OrderedDict([('title', p[0]), ('keys', ks)])
                    if len(p) > 2:
                        g['class'] = p[2]
                    groups.append(g)
            rest = [k for k in sec_fields if k not in seen]
            if rest:
                if groups:
                    groups[-1]['keys'] += rest
                else:
                    groups.append(OrderedDict([('title', None), ('keys', rest)]))
        else:
            groups.append(OrderedDict([('title', None), ('keys', sec_fields)]))
        sections.append(OrderedDict([('id', sid), ('title', ed.section_en.get(sid, humanize(sid))), ('tab', tab_of.get(sid, 'more')),
                                     ('order', n), ('groups', groups)]))

    color_keys = []
    by_key = {f['key']: f for f in fields}
    lab = re.search(r"pre === 'focusLine' \? '([^']+)' : '([^']+)'", ed.src)
    for pre, name in (('focusLine', lab.group(1)), ('focusGlow', lab.group(2))):
        ks = [pre + c for c in 'RGB']
        if all(x in by_key for x in ks):
            color_keys.append(OrderedDict([('id', pre), ('label', name), ('keys', ks),
                                           ('alphaKey', pre + 'Alpha' if pre + 'Alpha' in by_key else None),
                                           ('toggleKey', pre + 'ColorOn' if pre + 'ColorOn' in by_key else None)]))

    # ---- ranges: real themes use values outside a few of the editor's slider ranges -> widen them, say so
    exceptions = []
    for f in fields:
        if f['type'] != 'number':
            continue
        vals = [s[f['key']] for _, s in load_samples() if isinstance(s.get(f['key']), (int, float)) and not isinstance(s.get(f['key']), bool)]
        if not vals:
            continue
        lo, hi, step = min(vals), max(vals), f['step']
        if lo < f['min'] or hi > f['max']:
            old = [f['min'], f['max']]
            if lo < f['min']:
                f['min'] = jsnum(round(math.floor(lo / step + 1e-9) * step, 6))
            if hi > f['max']:
                f['max'] = jsnum(round(math.ceil(hi / step - 1e-9) * step, 6))
            f['editorRange'] = old
            f['rangeWidened'] = True
            exceptions.append(OrderedDict([('key', f['key']), ('editorRange', old), ('now', [f['min'], f['max']]), ('seen', [jsnum(lo), jsnum(hi)])]))

    doc = OrderedDict()
    doc['version'] = 1
    doc['source'] = 'ZhiThemes 0.1.1-alpha theme.js + editor'
    doc['notes'] = OrderedDict([
        ('default', 'the PS5 stock value: the "(…)" at the end of the theme.js comment (like make_factory.py); defaultSource "block" = no stock in the comment, the value written in the THEME block'),
        ('numbers', 'min/max/step are slider ranges, not hard limits: the editor widens its slider to any stored value and the payload takes any number. The editor\'s own range is kept in editorRange where a field was widened (rangeWidened) because one of the sample themes uses a value outside it'),
        ('unit', '"%" = stored 0..1, shown as 0..100 %; zeroLabel = what 0 means (shown instead of the unit)'),
        ('visibleWhen', 'boolean expression over field values: identifiers = field keys, ! && || > === ; isVideo(x) = x ends in .mp4/.m4v; __fake = titleMode is "fake"; __mode = titleMode ("game" when empty/old)'),
        ('maxFrom', 'dynamic upper bound: op "half" = round(value of of[0] (fallback if 0) / 2); "half of the smaller" = round(min(of[0], of[1]) / 2)'),
        ('colorKeys', 'focusLine / focusGlow colours are stored as three numbers 0..255 (R, G, B) + an alpha 0..1; the editor shows one colour picker on the R field (the G and B fields are folded): hex = "#" + two-digit hex of R, G, B'),
        ('advanced', 'the editor\'s own rule: ADV_ONLY, or a field that only appears under "More options" in every Screen module'),
        ('fileKind', 'folder inside a .ztheme (wallpapers / icons / fonts); avatars are never packed'),
        ('personal', 'never in a .ztheme (each user keeps their own); stripped when a theme is exported'),
        ('visibility', 'how the editor shows the field; omitted = a card of its own. own-editor: Folders/Pictures/avatar maker/theme list; folded: part of another colour picker; legacy: old fields kept for old themes; other-control: no card (another control sets it or it stays as it is); conditional: retired, shown only while not at stock'),
        ('rangeSource', "table = the editor's RANGES; native = NATIVE_RANGES (the native module allows more than the editor's rule); rule = its range() rules; rule-widened = a generic X/Y rule widened to the screen box; hint = taken from the theme.js hint (extractor-added); guess = the editor's fallback; rangeWidenedFromSamples = widened because real themes use values outside"),
        ('packWhen', 'a file field goes into a .ztheme only while this expression is true (editor packUsed / zt_install.cpp)'),
        ('hintJs', 'the developer comment of theme.js, only when the editor has another (or no) hint'),
    ])
    doc['tabs'] = tabs_out
    doc['sections'] = sections
    doc['colorKeys'] = color_keys
    doc['personalKeys'] = PERSONAL
    doc['rangeExceptions'] = exceptions
    doc['systemIcons'] = ed.system_icons
    doc['fields'] = fields
    return doc, ed


# ------------------------------------------------------------------ validation / report
HEX = re.compile(r'^#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$')


def inside(f, v):
    return f['min'] <= v <= f['max']


def short(items, n=30):
    items = list(items)
    return ', '.join(items[:n]) + (' …(+%d)' % (len(items) - n) if len(items) > n else '') if items else 'none'


def report(doc, ed):
    lines, problems = [], 0
    fields = doc['fields']
    by_key = {f['key']: f for f in fields}
    lines.append('fields: %d   sections: %d   tabs: %d' % (len(fields), len(doc['sections']), len(doc['tabs'])))
    lines.append('by type: ' + ', '.join('%s %d' % kv for kv in sorted(Counter(f['type'] for f in fields).items())))
    lines.append('by section: ' + ', '.join('%s %d' % (s['id'], sum(1 for f in fields if f['section'] == s['id'])) for s in doc['sections']))
    lines.append('flags: advanced %d, experimental %d, personal %d, visibleWhen %d, file fields %d, enums %d, colours %d' % (
        sum(f['advanced'] for f in fields), sum(f['experimental'] for f in fields), sum(f['personal'] for f in fields),
        sum('visibleWhen' in f for f in fields), sum(f['type'] == 'file' for f in fields),
        sum(f['type'] == 'enum' for f in fields), sum(f['type'] == 'color' for f in fields)))
    # labels / hints
    no_label = [f['key'] for f in fields if f['key'] not in ed.fields_en]
    no_hint = [f['key'] for f in fields if not f.get('hint') and not f.get('hintJs')]
    only_js = [f['key'] for f in fields if not f.get('hint') and f.get('hintJs')]
    lines.append('without a FIELDS_EN entry (label made from the key): %d -> %s' % (len(no_label), short(no_label)))
    lines.append('without any hint (editor or theme.js): %d -> %s' % (len(no_hint), short(no_hint)))
    lines.append('no editor hint but a theme.js comment (hintJs): %d' % len(only_js))
    # numbers
    nums = [f for f in fields if f['type'] == 'number']
    lines.append('numbers: %d  ranges from: %s' % (len(nums), ', '.join('%s %d' % kv for kv in sorted(Counter(f['rangeSource'] for f in nums).items()))))
    guess = [f['key'] for f in nums if f['rangeSource'] == 'guess']
    hint = [f['key'] for f in nums if f['rangeSource'] == 'hint']
    lines.append('numbers without a range in the editor, ranges read from the hint: %d -> %s' % (len(hint), short(hint)))
    lines.append('numbers with only the editor fallback range (guess): %d -> %s' % (len(guess), short(guess)))
    lines.append('ranges widened because sample themes use values outside the editor range: %d' % len(doc['rangeExceptions']))
    for e in doc['rangeExceptions']:
        lines.append('    %s: editor %r -> %r (samples use %r)' % (e['key'], e['editorRange'], e['now'], e['seen']))
    blockdef = [f['key'] for f in fields if f['defaultSource'] == 'block']
    lines.append('defaults taken from the THEME block (no stock in the comment): %d -> %s' % (len(blockdef), ', '.join(blockdef)))
    # defaults against their own type information
    for f in fields:
        d = f['default']
        if f['type'] == 'number' and not inside(f, d):
            lines.append('PROBLEM default outside range: %s = %r not in %r..%r' % (f['key'], d, f['min'], f['max']))
            problems += 1
        if f['type'] == 'enum' and not f.get('multi') and not f.get('allowCustom') and d not in [o['value'] for o in f['options']] and d not in f.get('legacyValues', []):
            lines.append('PROBLEM default not in options: %s = %r' % (f['key'], d))
            problems += 1
        if f['type'] == 'color' and d and not HEX.match(d):
            lines.append('PROBLEM default is not a hex colour: %s = %r' % (f['key'], d))
            problems += 1
    # what the editor shows
    vis = Counter(f.get('visibility', 'card') for f in fields)
    lines.append('editor: ' + ', '.join('%s %d' % kv for kv in sorted(vis.items())))
    code = code_without_tables(ed.src)
    hidden = [f['key'] for f in fields if f.get('visibility') in ('legacy', 'other-control')]
    used_by_code = [k for k in hidden if re.search(r'(?<![\w])' + re.escape(k) + r'(?![\w])', code)]
    never = [k for k in hidden if k not in used_by_code]
    lines.append('no card, but custom editor code reads or sets them: %d -> %s' % (len(used_by_code), short(used_by_code, 40)))
    lines.append('no editor control or code touches them (kept only as stored values for old themes): %d -> %s' % (len(never), short(never, 40)))
    # samples
    samples = load_samples()
    unknown, bad_type, outside, legacy_col, personal_in, enum_out = Counter(), [], [], [], [], []
    used_keys = set()
    for name, settings in samples:
        for k, v in settings.items():
            used_keys.add(k)
            f = by_key.get(k)
            if f is None:
                unknown[k] += 1
                continue
            if k in PERSONAL:
                personal_in.append('%s:%s' % (name, k))
            t = f['type']
            ok = (isinstance(v, bool) if t == 'bool' else
                  (isinstance(v, (int, float)) and not isinstance(v, bool)) if t == 'number' else isinstance(v, str))
            if not ok:
                bad_type.append('%s:%s=%r (%s)' % (name, k, v, t))
                continue
            if t == 'number' and not inside(f, v):
                outside.append('%s:%s=%r (%r..%r)' % (name, k, v, f['min'], f['max']))
            if t == 'color' and v and not HEX.match(v):
                legacy_col.append('%s:%s=%r' % (name, k, v))
            if t == 'enum' and not f.get('multi') and not f.get('allowCustom') and v not in [o['value'] for o in f['options']] and v not in f.get('legacyValues', []):
                enum_out.append('%s:%s=%r' % (name, k, v))
    lines.append('sample themes: %d (%s)' % (len(samples), ', '.join(n for n, _ in samples)))
    lines.append('  distinct keys used by the samples: %d of %d' % (len(used_keys), len(fields)))
    lines.append('  keys no sample uses: %s' % short(sorted(set(by_key) - used_keys), 20))
    lines.append('  unknown keys: %s' % (', '.join('%s (x%d)' % kv for kv in sorted(unknown.items())) if unknown else 'none'))
    lines.append('  personal keys inside a sample: %s' % short(personal_in))
    lines.append('  wrong value type: %s' % short(bad_type, 10))
    lines.append('  numbers outside min/max: %s' % short(outside, 10))
    lines.append('  enum values not in the options: %s' % short(enum_out, 10))
    lines.append('  colours that are not hex (rgba()/names): %s' % short(legacy_col, 10))
    problems += len(unknown) + len(bad_type) + len(personal_in) + len(enum_out) + len(outside)
    # the pack rules and the personal list must still match the sources they mirror
    src = ed.src
    for rule in PACK_RULES:
        if rule not in src:
            lines.append('PROBLEM editor packUsed() no longer contains: %s' % rule)
            problems += 1
    if os.path.exists(CPP_INSTALL):
        cpp = open(CPP_INSTALL, encoding='utf-8').read()
        m = re.search(r'kPackPersonal\[\] = \{([^}]*)\}', cpp)
        names = re.findall(r'"(\w+)"', m.group(1)) if m else []
        lines.append('personal list vs zt_install.cpp: %s' % ('same' if names == PERSONAL else 'DIFFERENT: %r' % names))
        if names != PERSONAL:
            problems += 1
    lines.append('problems: %d' % problems)
    return '\n'.join(lines), problems


def main():
    doc, ed = build()
    text, problems = report(doc, ed)
    if '--report' not in sys.argv:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        tmp = OUT + '.tmp'
        with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
            f.write('\n')
        os.replace(tmp, OUT)
        print('wrote %s (%d bytes)' % (OUT, os.path.getsize(OUT)))
    print(text)
    return 1 if ('--check' in sys.argv and problems) else 0


if __name__ == '__main__':
    sys.exit(main())
