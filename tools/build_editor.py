#!/usr/bin/env python3
"""Builds app/editor.html (one self-contained page) from app/src/editor.src.html,
app/src/i18n.js and every lang/<code>.json (files starting with "_" are tools' data).

The PS5 payload serves the editor as one embedded page and the local server serves
the same file, so the language packs are inlined: add a language = drop lang/<code>.json
and run this script again.

Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).

  python -I tools/build_editor.py          build + report
  python -I tools/build_editor.py --check  validate the packs only
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'app', 'src', 'editor.src.html')
I18N = os.path.join(ROOT, 'app', 'src', 'i18n.js')
LANG = os.path.join(ROOT, 'lang')
OUT = os.path.join(ROOT, 'app', 'editor.html')
MARK = '<!--ZT-I18N-->'
CODE = re.compile(r'^[A-Za-z]{2,3}(-[A-Za-z]{2,4})?$')


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


TEMPLATE_KEYS = {}


def load_packs():
    packs, problems = {}, []
    for name in sorted(os.listdir(LANG)):
        if not name.endswith('.json') or name.startswith('_'):
            continue
        code = name[:-5]
        try:
            pack = json.loads(read(os.path.join(LANG, name)))
        except ValueError as e:
            problems.append('%s: invalid JSON (%s)' % (name, e))
            continue
        meta = pack.get('meta') or {}
        if not CODE.match(code) or meta.get('code') != code:
            problems.append('%s: meta.code must equal the file name' % name)
            continue
        if code == 'en':
            continue
        strings = pack.get('strings')
        if not isinstance(strings, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in strings.items()):
            problems.append('%s: "strings" must map text to text' % name)
            continue
        manual = os.path.join(LANG, '_manual', name)
        if os.path.exists(manual):
            m = json.loads(read(manual))
            strings.update(m.get('strings', {}))
            pack['templates'] = dict(pack.get('templates', {}), **m.get('templates', {}))
        patterns = list(pack.get('patterns', []))
        for pat in patterns:
            try:
                re.compile(pat[0])
            except (re.error, IndexError, TypeError):
                problems.append('%s: bad pattern %r' % (name, pat))
        templates = pack.get('templates', {})
        TEMPLATE_KEYS[code] = set(templates)
        for en, tr in sorted(templates.items(), key=lambda kv: -len(re.sub(r'\{\d+\}', '', kv[0]))):
            ids_en = sorted(re.findall(r'\{\d+\}', en))
            if ids_en != sorted(re.findall(r'\{\d+\}', tr)):
                problems.append('%s: template placeholders differ: %r' % (name, en))
                continue
            patterns.append(template_pattern(en, tr))
        packs[code] = {'meta': meta, 'strings': strings, 'patterns': patterns}
    return packs, problems


def template_pattern(en, tr):
    """"Delete {0} from the PS5?" + its translation -> [regex on the English text, replacement with $n]"""
    rx, last = '^', 0
    for m in re.finditer(r'\{(\d+)\}', en):
        rx += re.escape(en[last:m.start()]) + '([\\s\\S]*?)'
        last = m.end()
    rx += re.escape(en[last:]) + '$'
    return [rx, re.sub(r'\{(\d+)\}', lambda m: '$%d' % (int(m.group(1)) + 1), tr.replace('$', '$$'))]


def catalog():
    path = os.path.join(LANG, '_catalog.json')
    if not os.path.exists(path):
        return None
    return json.loads(read(path))


def js_json(obj):
    s = json.dumps(obj, ensure_ascii=False, separators=(',', ':'))
    return s.replace('</', '<\\/').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')


def main():
    packs, problems = load_packs()
    cat = catalog()
    for code, p in packs.items():
        line = '%-6s %-12s %5d texts, %d patterns' % (code, p['meta'].get('native', ''), len(p['strings']), len(p['patterns']))
        if cat:
            keys = cat['texts'] + cat['html']
            done = sum(1 for k in keys if k in p['strings'])
            tdone = sum(1 for k in cat['templates'] if k in TEMPLATE_KEYS.get(code, ()))
            line += '  covers %d of %d texts (%.0f%%), %d of %d templates' % (
                done, len(keys), 100.0 * done / max(1, len(keys)), tdone, len(cat['templates']))
        print(line)
    for pr in problems:
        print('PROBLEM', pr)
    if '--check' in sys.argv:
        return 1 if problems else 0
    if problems:
        return 1
    html = read(SRC)
    if html.count(MARK) != 1:
        print('PROBLEM: %s must appear exactly once in %s' % (MARK, SRC))
        return 1
    block = '<script>window.__ZT_LANGS=%s;</script>\n<script>\n%s\n</script>' % (js_json(packs), read(I18N))
    out = html.replace(MARK, block)
    tmp = OUT + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    os.replace(tmp, OUT)
    print('wrote %s (%d bytes, %d languages + English)' % (OUT, len(out.encode('utf-8')), len(packs)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
