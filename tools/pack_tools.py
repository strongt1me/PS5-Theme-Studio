#!/usr/bin/env python3
"""Helpers for the language packs (lang/<code>.json).

  python -I -X utf8 tools/pack_tools.py skeleton <code>    write lang/_parts/<code>/todo_NN.json: the catalog cut into chunks
                                                           (each chunk: {"strings": {EN: ""}, "templates": {EN: ""}})
  python -I -X utf8 tools/pack_tools.py merge <code> <name> <native>
                                                           merge lang/_parts/<code>/done_*.json (same shape, EN -> translation)
                                                           into lang/<code>.json; what the pack has already stays
  python -I -X utf8 tools/pack_tools.py check <code>       validate lang/<code>.json against lang/_catalog.json

Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANG = os.path.join(ROOT, 'lang')
CHUNK = 220
PH = re.compile(r'\{\d+\}')
TAG = re.compile(r'</?[a-zA-Z][^>]*>')
KEEP = re.compile(r'(ZhiThemes|PS5|PlayStation|ShellUI|SteamGridDB|motionbgs|Ko-fi|GitHub|\.ztheme|theme\.json|theme\.js|zhithemes\.log)')


def jload(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def jsave(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write('\n')


def skeleton(code):
    cat = jload(os.path.join(LANG, '_catalog.json'))
    items = [('strings', t) for t in cat['texts'] + cat['html']] + [('templates', t) for t in cat['templates']]
    out = os.path.join(LANG, '_parts', code)
    for old in glob.glob(os.path.join(out, 'todo_*.json')):
        os.remove(old)
    n = 0
    for i in range(0, len(items), CHUNK):
        part = {'strings': {}, 'templates': {}}
        for kind, en in items[i:i + CHUNK]:
            part[kind][en] = ''
        n += 1
        jsave(os.path.join(out, 'todo_%02d.json' % n), part)
    print('%d chunks of up to %d entries in %s' % (n, CHUNK, out))


def merge(code, name, native):
    target = os.path.join(LANG, code + '.json')
    old = jload(target) if os.path.exists(target) else {}
    strings, templates = dict(old.get('strings', {})), dict(old.get('templates', {}))
    files = sorted(glob.glob(os.path.join(LANG, '_parts', code, 'done_*.json')))
    if not files:
        print('no done_*.json files in lang/_parts/%s' % code)
        return 1
    for f in files:
        part = jload(f)
        strings.update({k: v for k, v in part.get('strings', {}).items() if v.strip()})      # "" = not translated yet
        templates.update({k: v for k, v in part.get('templates', {}).items() if v.strip()})
    pack = {'meta': {**old.get('meta', {}), 'code': code, 'name': name, 'native': native}, 'strings': strings, 'templates': templates}
    jsave(target, pack)
    print('merged %d chunks: %d texts, %d templates -> lang/%s.json' % (len(files), len(strings), len(templates), code))
    return check(code)


def check(code):
    cat = jload(os.path.join(LANG, '_catalog.json'))
    pack = jload(os.path.join(LANG, code + '.json'))
    strings, templates = dict(pack.get('strings', {})), dict(pack.get('templates', {}))
    manual = os.path.join(LANG, '_manual', code + '.json')
    if os.path.exists(manual):
        m = jload(manual)
        strings.update(m.get('strings', {}))
        templates.update(m.get('templates', {}))
    bad, same = [], 0
    keys = cat['texts'] + cat['html']
    for en in keys:
        tr = strings.get(en)
        if tr is None or not tr.strip():
            bad.append(('missing', en))
            continue
        if tr == en:
            same += 1
        if TAG.findall(en) != TAG.findall(tr) and en in cat['html']:
            bad.append(('html tags differ', en))
        for tok in KEEP.findall(en):
            if tok not in tr:
                bad.append(('kept term "%s" lost' % tok, en))
    for en in cat['templates']:
        tr = templates.get(en)
        if tr is None or not tr.strip():
            bad.append(('template missing', en))
        elif sorted(PH.findall(en)) != sorted(PH.findall(tr)):
            bad.append(('placeholders differ', en))
    extra = [k for k in strings if k not in set(keys)] + [k for k in templates if k not in set(cat['templates'])]
    print('%s: %d/%d texts, %d/%d templates; %d identical to English; %d problems; %d entries not in the catalog' % (
        code, sum(1 for k in keys if strings.get(k, '').strip()), len(keys),
        sum(1 for k in cat['templates'] if templates.get(k, '').strip()), len(cat['templates']),
        same, len(bad), len(extra)))
    for kind, en in bad[:40]:
        print('  %s: %r' % (kind, en[:100]))
    if len(bad) > 40:
        print('  … %d more' % (len(bad) - 40))
    return 1 if bad else 0


def prune(code):
    """drop entries that are no longer in the catalog (after the catalog was rebuilt)"""
    cat = jload(os.path.join(LANG, '_catalog.json'))
    keep_s, keep_t = set(cat['texts']) | set(cat['html']), set(cat['templates'])
    path = os.path.join(LANG, code + '.json')
    pack = jload(path)
    n = len(pack['strings']) + len(pack.get('templates', {}))
    pack['strings'] = {k: v for k, v in pack['strings'].items() if k in keep_s}
    pack['templates'] = {k: v for k, v in pack.get('templates', {}).items() if k in keep_t}
    jsave(path, pack)
    print('%s: pruned %d entries' % (code, n - len(pack['strings']) - len(pack['templates'])))


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == 'prune':
        return prune(sys.argv[2]) or 0
    if len(sys.argv) >= 3 and sys.argv[1] == 'skeleton':
        return skeleton(sys.argv[2]) or 0
    if len(sys.argv) >= 5 and sys.argv[1] == 'merge':
        return merge(sys.argv[2], sys.argv[3], sys.argv[4])
    if len(sys.argv) >= 3 and sys.argv[1] == 'check':
        return check(sys.argv[2])
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
