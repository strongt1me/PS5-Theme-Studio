#!/usr/bin/env python3
"""Dev-harness data for the preview renderer (not part of the shipped Studio).

  python -I -X utf8 studio/dev/make_dev_data.py

Writes (next to this file):
  defaults.json            stock value of every THEME field (the "(...)" at the end of each comment in
                           app/theme.js, exactly like tools make_factory.py; fields without one keep the written value)
  samples/<Name>.json      {"name", "settings", "assets": ["wallpapers/x.mp4", ...]} of each themes_examples/Themes/*.ztheme
  samples/<Name>/<kind>/<file>   the assets of that theme, extracted
  samples/index.json       list of sample names (with the reference screenshot name, if any)
"""
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
THEME_JS = os.path.join(ROOT, 'app', 'theme.js')
EXAMPLES = os.path.join(ROOT, 'themes_examples', 'Themes')

LINE = re.compile(r"^(\s*)([A-Za-z_]\w*)(\s*:\s*)(-?\d+(?:\.\d+)?|true|false|'[^'\n]*')(\s*,?\s*)(/\*\s*(.*?)\s*\*/)?\s*$")
FACTORY = re.compile(r"\((-?\d+(?:\.\d+)?|true|false|'[^']*')\)\s*$")


def js_value(v):
    if v == 'true':
        return True
    if v == 'false':
        return False
    if v.startswith("'"):
        return v[1:-1]
    f = float(v)
    return int(f) if f == int(f) and '.' not in v else f


def defaults():
    src = open(THEME_JS, encoding='utf-8').read()
    start = re.search(r'var\s+THEME\s*=\s*\{', src).end()
    end = src.index('};', start)
    out = {}
    for line in src[start:end].split('\n'):
        m = LINE.match(line)
        if not m:
            continue
        raw = m.group(4)
        if m.group(7):
            f = FACTORY.search(m.group(7))
            if f:
                raw = f.group(1)
        out[m.group(2)] = js_value(raw)
    return out


def main():
    d = defaults()
    d.pop('themeName', None)
    with open(os.path.join(HERE, 'defaults.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    print('defaults.json: %d fields' % len(d))
    sdir = os.path.join(HERE, 'samples')
    os.makedirs(sdir, exist_ok=True)
    names = []
    refs = {f[:-4].lower(): f for f in os.listdir(os.path.join(ROOT, 'studio', 'assets', 'ref')) if f.endswith('.jpg')}
    for fn in sorted(os.listdir(EXAMPLES)):
        if not fn.endswith('.ztheme'):
            continue
        name = fn[:-7]
        with zipfile.ZipFile(os.path.join(EXAMPLES, fn)) as z:
            theme = json.loads(z.read('theme.json').decode('utf-8-sig'))
            assets = []
            for e in z.infolist():
                if e.is_dir() or e.filename == 'theme.json' or '..' in e.filename or e.filename.startswith('/'):
                    continue
                dest = os.path.join(sdir, name, e.filename)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with z.open(e) as src, open(dest, 'wb') as out:
                    out.write(src.read())
                assets.append(e.filename)
        with open(os.path.join(sdir, name + '.json'), 'w', encoding='utf-8', newline='\n') as f:
            json.dump({'name': name, 'settings': theme.get('settings', {}), 'assets': assets}, f, ensure_ascii=False, indent=1)
        ref = refs.get(name.lower()) or refs.get(name.lower().replace('laval', 'lava'))
        names.append({'name': name, 'ref': ref})
        print('%-28s %4d settings, %d assets, ref=%s' % (name, len(theme.get('settings', {})), len(assets), ref))
    with open(os.path.join(sdir, 'index.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(names, f, indent=1)


if __name__ == '__main__':
    sys.exit(main())
