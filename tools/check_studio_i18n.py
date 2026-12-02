#!/usr/bin/env python3
"""Checks studio/i18n/<code>.json against studio/i18n/en.json: same keys, same {placeholders}, no empty values.

  python -I -X utf8 tools/check_studio_i18n.py [code ...]     (default: every language file)
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, 'studio', 'i18n')
PH = re.compile(r'\{(\w+)\}')


def load(code):
    with open(os.path.join(DIR, code + '.json'), encoding='utf-8') as f:
        return json.load(f)


def check(code, en):
    d = load(code)
    problems = []
    for k in en:
        if k not in d:
            problems.append('missing key: ' + k)
            continue
        v = d[k]
        if not isinstance(v, str) or not v.strip():
            problems.append('empty value: ' + k)
            continue
        if sorted(PH.findall(en[k])) != sorted(PH.findall(v)):
            problems.append('placeholders differ in %s: %r vs %r' % (k, en[k], v))
    for k in d:
        if k not in en:
            problems.append('unknown key: ' + k)
    same = sum(1 for k in en if d.get(k) == en[k])
    print('%s: %d/%d keys, %d identical to English, %d problems' % (code, sum(1 for k in en if k in d), len(en), same, len(problems)))
    for p in problems[:30]:
        print('  ' + p)
    return not problems


def main():
    en = load('en')
    codes = sys.argv[1:] or [os.path.basename(p)[:-5] for p in sorted(glob.glob(os.path.join(DIR, '*.json'))) if not p.endswith('en.json')]
    ok = all(check(c, en) for c in codes)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
