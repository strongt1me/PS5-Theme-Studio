#!/usr/bin/env python3
"""Builds lang/_catalog.json: every English text of the editor that needs a translation.

Sources
  1. lang/_harvest_raw.json   texts the editor showed in a browser (i18n collect mode, all tabs)
  2. app/src/editor.src.html  FIELDS_EN labels and hints, SECTION_EN, TABS (fields not on screen in the crawl)
                              and the messages of status() / alert() / confirm() / prompt() / fail(new Error())
Output
  texts      plain English texts (translated 1:1 at run time)
  templates  messages with dynamic parts, written "Delete {0} from the PS5?"; a translation keeps the {n}
  review     things the filters kept out (ids, numbers, user data) so nothing is lost silently

Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'app', 'src', 'editor.src.html')
LANG = os.path.join(ROOT, 'lang')
HARVEST = os.path.join(LANG, '_harvest_raw.json')
OUT = os.path.join(LANG, '_catalog.json')

LETTERS = re.compile(r'[A-Za-z]{2}')
IDENT = re.compile(r'^[a-z][a-z0-9]*[A-Z0-9][A-Za-z0-9_]*$')
UNITS = re.compile(r'^(px|ms|s|%|x|×|ms\)|px\))$')
DEMO_NAMES = {'My-theme', 'Default', 'DAVE THE DIVER', 'Ratchet & Clank', 'PS5-ECAM', 'Game 3', 'Dolphin', 'DREDGE',
              'Planet Zoo', 'Emulator', 'Overcooked', 'NFS Most Wanted', 'Wind Waker', 'EA FC 27', 'Game Library',
              'YouTube', 'Netflix'}


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def norm(s):
    return re.sub(r'\s+', ' ', s).strip()


def js_unescape(s):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == '\\' and i + 1 < len(s):
            n = s[i + 1]
            if n == 'u' and i + 5 < len(s) + 0 and re.match(r'[0-9a-fA-F]{4}', s[i + 2:i + 6]):
                out.append(chr(int(s[i + 2:i + 6], 16)))
                i += 6
                continue
            out.append({'n': '\n', 't': '\t', 'r': '\r'}.get(n, n))
            i += 2
            continue
        out.append(c)
        i += 1
    return ''.join(out)


VALUE_ONLY = re.compile(r'^[\d.,\s×x%\-–/:]*\s*(px|ms|MB|KB|GB|s|fps|%|°C)?\)?$')
DEMO = re.compile(r'^(Extra game \d+|PPSA\d+|NPXS\d+)|\((PPSA|NPXS)\d+\)$')
LOGLINE = re.compile(r'^(====|\[\d\d:\d\d:\d\d\]|all sessions )')
BADGE = re.compile(r'^<html>.*<span class="fab">default .*</span>$|^<html><span>[\d.]+ px</span>$')
REAL_MARKUP = re.compile(r'<(b|small|code|a|i|em|strong|kbd|u)[ >]')
NUM = re.compile(r'(?<![A-Za-z])\d+(?:\.\d+)?')
HTML_NOISE = re.compile(r'<svg|style="|<a |class="key"|id="|\{\d+\}|^<b>[^<]*</b><small>|<b>\d')
EXTRA = os.path.join(LANG, '_catalog_extra.json')


def keep(text):
    """(kept?, reason) for a text seen on screen"""
    if text.startswith('<html>'):
        if BADGE.match(text) or not REAL_MARKUP.search(text):
            return False, 'html-covered-by-fragments'
        return False, 'html'
    if not LETTERS.search(text) or UNITS.match(text) or VALUE_ONLY.match(text):
        return False, 'no-words'
    if IDENT.match(text) and ' ' not in text:
        return False, 'id'
    if text in DEMO_NAMES or DEMO.search(text):
        return False, 'demo-data'
    if LOGLINE.match(text):
        return False, 'log-line'
    return True, ''


def cluster(texts):
    """texts with digits: several that differ only in their numbers are one template ("Default: {0}")"""
    groups = {}
    for t in texts:
        if NUM.search(t):
            groups.setdefault(NUM.sub('{#}', t), []).append(t)
    static, templates = set(), set()
    for key, members in groups.items():
        if len(set(members)) >= 2:
            n = [0]

            def sub(_):
                i = n[0]
                n[0] += 1
                return '{%d}' % i
            templates.add(NUM.sub(sub, members[0]))
        else:
            static.add(members[0])
    return static | {t for t in texts if not NUM.search(t)}, templates


def fields_and_sections(src):
    texts = set()
    pair = re.compile(r"^\s+[\w'\-\" ]+:\s*\[\s*'((?:\\.|[^'\\])*)'\s*,\s*'((?:\\.|[^'\\])*)'\s*\]", re.M)
    a = src.index('var FIELDS_EN = {')
    b = src.index('var TOOL_IDS')
    chunk = src[a:b]
    for m in pair.finditer(chunk):
        for g in m.groups():
            t = norm(js_unescape(g))
            if t:
                texts.add(t)
    sec = re.search(r"var SECTION_EN = \{(.*?)\n  \};", chunk, re.S)
    if sec:
        for m in re.finditer(r":\s*'((?:\\.|[^'\\])*)'", sec.group(1)):
            texts.add(norm(js_unescape(m.group(1))))
    for m in re.finditer(r"\{\s*id:\s*'\w+',\s*label:\s*'((?:\\.|[^'\\])*)'(?:,\s*desc:\s*'((?:\\.|[^'\\])*)')?", chunk):
        for g in m.groups():
            if g:
                texts.add(norm(js_unescape(g)))
    return texts


CALLS = re.compile(r'\b(status|alert|confirm|prompt)\s*\(|\bfail\s*\(\s*new Error\s*\(')


def split_args(src, start):
    """text between the parentheses opened at start-1, and the index after the closing one"""
    depth, i, q = 1, start, None
    while i < len(src) and depth:
        c = src[i]
        if q:
            if c == '\\':
                i += 1
            elif c == q:
                q = None
        elif c in '\'"`':
            q = c
        elif c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
        i += 1
    return src[start:i - 1], i


def top_level_args(expr):
    args, depth, q, cur = [], 0, None, []
    i = 0
    while i < len(expr):
        c = expr[i]
        if q:
            cur.append(c)
            if c == '\\' and i + 1 < len(expr):
                cur.append(expr[i + 1])
                i += 1
            elif c == q:
                q = None
        elif c in '\'"`':
            q = c
            cur.append(c)
        elif c in '([{':
            depth += 1
            cur.append(c)
        elif c in ')]}':
            depth -= 1
            cur.append(c)
        elif c == ',' and depth == 0:
            args.append(''.join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    args.append(''.join(cur))
    return args


def tokens(expr):
    """top-level '+' operands of a concatenation"""
    ops, depth, q, cur, i = [], 0, None, [], 0
    while i < len(expr):
        c = expr[i]
        if q:
            cur.append(c)
            if c == '\\' and i + 1 < len(expr):
                cur.append(expr[i + 1])
                i += 1
            elif c == q:
                q = None
        elif c in '\'"':
            q = c
            cur.append(c)
        elif c in '([{':
            depth += 1
            cur.append(c)
        elif c in ')]}':
            depth -= 1
            cur.append(c)
        elif c == '+' and depth == 0:
            ops.append(''.join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    ops.append(''.join(cur).strip())
    return ops


LIT = re.compile(r"^'((?:\\.|[^'\\])*)'$|^\"((?:\\.|[^\"\\])*)\"$")


def literal(tok):
    m = LIT.match(tok.strip())
    if not m:
        return None
    return js_unescape(m.group(1) if m.group(1) is not None else m.group(2))


def messages(src):
    texts, templates = set(), set()
    for m in CALLS.finditer(src):
        inner, _ = split_args(src, m.end())
        first = top_level_args(inner)[0].strip()
        if not first:
            continue
        toks = tokens(first)
        lits = [literal(t) for t in toks]
        if all(l is not None for l in lits):
            t = norm(''.join(lits))
            if LETTERS.search(t):
                texts.add(t)
            continue
        # a ternary (?:) or other code inside: list its literals one by one
        if any(('?' in t and ':' in t) for t in toks if literal(t) is None) and len(toks) == 1:
            for lm in re.finditer(r"'((?:\\.|[^'\\])*)'", first):
                t = norm(js_unescape(lm.group(1)))
                if LETTERS.search(t) and len(t) > 3:
                    texts.add(t)
            continue
        parts, n = [], 0
        for t, l in zip(toks, lits):
            if l is not None:
                parts.append(l)
            else:
                inner_lits = re.findall(r"'((?:\\.|[^'\\])*)'", t)
                if '?' in t and inner_lits:        # (x ? 's' : '') style plural bits become a placeholder
                    parts.append('{%d}' % n)
                else:
                    parts.append('{%d}' % n)
                n += 1
        tpl = ''.join(parts)
        tpl = re.sub(r'\s+', ' ', tpl).strip()
        if LETTERS.search(re.sub(r'\{\d+\}', '', tpl)):
            templates.add(tpl)
    return texts, templates


def main():
    src = read(SRC)
    kept, review, html = set(), {}, set()
    if os.path.exists(HARVEST):
        raw = json.loads(read(HARVEST))
        for t in raw['seen']:
            ok, why = keep(t)
            if ok:
                kept.add(t)
            elif why == 'html':
                h = t[len('<html>'):]
                if HTML_NOISE.search(h):
                    review.setdefault('html-noise', []).append(t)
                else:
                    html.add(h)
            else:
                review.setdefault(why, []).append(t)
    static = fields_and_sections(src)
    m_texts, m_templates = messages(src)
    plain, c_templates = cluster({norm(t) for t in kept if t})
    texts = set(plain | {norm(t) for t in static | m_texts if t})
    templates = set(m_templates | c_templates)
    if os.path.exists(EXTRA):
        extra = json.loads(read(EXTRA))
        texts |= set(extra.get('texts', []))
        templates |= set(extra.get('templates', []))
        html |= set(extra.get('html', []))
        templates -= set(extra.get('drop_templates', []))
    # the header line of each tab: "<label>: <description> (N fields, M changed)"
    for m in re.finditer(r"\{ id: '\w+', label: '((?:\\.|[^'\\])*)', desc: '((?:\\.|[^'\\])*)'", src):
        templates.add('%s: %s ({0} fields, {1} changed)' % (norm(js_unescape(m.group(1))), norm(js_unescape(m.group(2)))))
    templates = sorted(templates)
    texts = sorted(texts)
    # a template already written out as a plain text (or the other way round) is listed once
    texts = [t for t in texts if t not in templates]
    cat = {
        'texts': texts,
        'templates': templates,
        'html': sorted(html),
        'review': {k: sorted(v) for k, v in review.items()},
    }
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(cat, f, ensure_ascii=False, indent=1)
    print('texts %d (harvest %d + fields %d + messages %d), templates %d (messages %d + numbers %d), html %d' % (
        len(texts), len(kept), len(static), len(m_texts), len(templates), len(m_templates), len(c_templates), len(html)))
    print('review buckets:', {k: len(v) for k, v in review.items()})
    return 0


if __name__ == '__main__':
    sys.exit(main())
