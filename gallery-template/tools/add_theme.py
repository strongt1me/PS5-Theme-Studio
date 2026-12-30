#!/usr/bin/env python3
"""Adds a theme to this gallery (or updates it). Python 3.8 or newer, nothing else needed.

  python -I -X utf8 tools/add_theme.py . THEME.ztheme --id neon-night --name "Neon Night"
         --author NAME --license "CC BY 4.0" [--preview PICTURE] [--description TEXT] [--description-de TEXT ...]

  python -I -X utf8 tools/add_theme.py . --package gallery-neon-night.zip

The second form takes the ZIP that "Submit your own theme" in PS5 Theme Studio makes (theme, picture and
theme-info.json); --id, --name, --author, --license and --description given as well replace what it says. When its id
is taken by a theme of another author it stops: give it another --id, or --replace when it is meant to replace that one.

Copies the theme to themes/<id>.ztheme and the picture to previews/<id>.<ext>, and writes its entry with size and
SHA-256 into index.json, so PS5 Theme Studio loads only exactly this file. The rules are the ones the Studio
uses for each entry (an entry that breaks them is left out of its list).
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import sys
import tempfile
import re
import zipfile

MAX_FILE = 100 << 20        # GitHub does not take bigger files (without LFS, which raw addresses do not serve)
MAX_PREVIEW = 4 << 20
LANGS = ('de', 'es', 'fr', 'it')
ID = re.compile(r'(?!(?:con|prn|aux|nul|com[1-9]|lpt[1-9])$)[a-z0-9][a-z0-9-]{0,47}')     # no name Windows keeps for itself
PREVIEW = {'png': (b'\x89PNG\r\n\x1a\n',), 'jpg': (b'\xff\xd8\xff',), 'jpeg': (b'\xff\xd8\xff',), 'webp': (b'RIFF',)}
LIMITS = {'name': 60, 'author': 60, 'license': 40}


def entry_ok(e):
    """The Studio's rules for one entry (app/server.py: gallery_item)."""
    if not ID.fullmatch(e['id']) or not re.fullmatch(r'[0-9a-f]{64}', e['sha256']):
        return False
    if any(len(e[k]) > n or not e[k].isprintable() for k, n in LIMITS.items()):
        return False
    d = e.get('description', '')
    texts = d.values() if isinstance(d, dict) else [d]
    return all(len(x) <= 300 and x.isprintable() for x in texts)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def fail(msg):
    print('gallery_entry: ' + msg, file=sys.stderr)
    return 2


def unpack(path, folder):
    """The ZIP of a submission -> (theme file, picture, entry). Only the three names it must have are read, each up
    to its limit, and the theme must be exactly the one its entry describes. ValueError when it is not one."""
    try:
        with zipfile.ZipFile(path) as z:
            with z.open('theme-info.json') as f:
                raw = f.read((64 << 10) + 1)
            info = json.loads(raw.decode('utf-8')) if len(raw) <= 64 << 10 else None
            e = info.get('entry') if isinstance(info, dict) and info.get('format') == 1 else None
            if not isinstance(e, dict) or not isinstance(e.get('id'), str) or not ID.fullmatch(e['id']):
                raise ValueError('theme-info.json is not a submission')
            if any(not isinstance(e.get(k), str) or not e[k] for k in LIMITS):
                raise ValueError('theme-info.json lacks name, author or license')
            out = []
            for ext, limit in (('ztheme', MAX_FILE), ('jpg', MAX_PREVIEW)):
                dest, left = os.path.join(folder, 'package.' + ext), limit
                with z.open('%s.%s' % (e['id'], ext)) as src, open(dest, 'wb') as dst:
                    while True:
                        chunk = src.read(1 << 20)
                        if not chunk:
                            break
                        left -= len(chunk)
                        if left < 0:
                            raise ValueError('the .%s in it is too big' % ext)
                        dst.write(chunk)
                out.append(dest)
    except (OSError, KeyError, RuntimeError, UnicodeDecodeError, zipfile.BadZipFile) as x:
        raise ValueError('not a submission ZIP: %s' % x)
    if os.path.getsize(out[0]) != e.get('size') or sha256(out[0]) != e.get('sha256'):
        raise ValueError('the theme in it is not the one theme-info.json describes')
    return out[0], out[1], e


def main(argv=None):
    with tempfile.TemporaryDirectory(prefix='add-theme-') as tmp:
        return run(argv, tmp)


def run(argv, tmp):
    ap = argparse.ArgumentParser(description='add a theme to the PS5 Theme Studio gallery')
    ap.add_argument('gallery', help='checkout of the gallery repository (index.json, themes/, previews/)')
    ap.add_argument('theme', nargs='?', help='the .ztheme file (exported from the Studio)')
    ap.add_argument('--package', help='the ZIP of "Submit your own theme" in the Studio, instead of THEME and the rest')
    ap.add_argument('--id', help='a-z, 0-9 and -, 48 at most; the same id replaces the entry')
    ap.add_argument('--name')
    ap.add_argument('--author')
    ap.add_argument('--license', help='e.g. "CC BY 4.0"; the pictures and music must allow it too')
    ap.add_argument('--preview', help='a picture of the theme (.png .jpg .webp, 16:9, 4 MB at most)')
    ap.add_argument('--replace', action='store_true', help='with --package: replace the theme of another author too')
    ap.add_argument('--description', default='', help='English, 300 letters at most')
    for code in LANGS:
        ap.add_argument('--description-' + code, default='', help='the description in this language (optional)')
    a = ap.parse_args(argv)
    if a.package:
        if a.theme or a.preview:
            return fail('--package brings its own theme and picture')
        try:
            a.theme, a.preview, given = unpack(a.package, tmp)
        except ValueError as x:
            return fail(str(x))
        for k in ('id', 'name', 'author', 'license'):
            setattr(a, k, getattr(a, k) or given[k])
        said = given.get('description') or ''
        for code, v in (said if isinstance(said, dict) else {'en': said}).items():
            key = 'description' if code == 'en' else 'description_' + code
            if isinstance(v, str) and (code == 'en' or code in LANGS) and not getattr(a, key):
                setattr(a, key, v)
    lacks = [k for k in ('theme', 'id', 'name', 'author', 'license') if not getattr(a, k)]
    if lacks:
        return fail('missing: ' + ', '.join(lacks))

    if not ID.fullmatch(a.id):
        return fail('--id: a-z, 0-9 and - only (48 at most), starting with a letter or digit')
    size = os.path.getsize(a.theme)
    if not 0 < size <= MAX_FILE:
        return fail('the theme file must be 1 byte to 100 MB (GitHub limit)')
    if not zipfile.is_zipfile(a.theme):
        return fail('the theme is not a .ztheme (ZIP) file')
    ext = ''
    if a.preview:
        ext = a.preview.rsplit('.', 1)[-1].lower()
        if ext not in PREVIEW or os.path.getsize(a.preview) > MAX_PREVIEW:
            return fail('--preview: .png, .jpg or .webp, 4 MB at most')
        with open(a.preview, 'rb') as f:
            if not f.read(16).startswith(PREVIEW[ext]):
                return fail('--preview is not the picture its name says')

    idx_path = os.path.join(a.gallery, 'index.json')
    try:
        with open(idx_path, encoding='utf-8') as f:
            idx = json.load(f)
    except FileNotFoundError:
        idx = {'format': 1, 'themes': []}
    if idx.get('format') != 1 or not isinstance(idx.get('themes'), list):
        return fail('index.json is not a gallery list (format 1)')
    old = next((e for e in idx['themes'] if isinstance(e, dict) and e.get('id') == a.id), None)
    if a.package and old and old.get('author') != a.author and not a.replace:
        return fail('the id %s belongs to "%s" by %s already: give another --id, or --replace to replace that theme'
                    % (a.id, old.get('name'), old.get('author')))

    desc = {'en': a.description} if a.description else {}
    for code in LANGS:
        v = getattr(a, 'description_' + code)
        if v:
            desc[code] = v
    entry = {'id': a.id, 'name': a.name, 'author': a.author, 'license': a.license,
             'file': 'themes/%s.ztheme' % a.id, 'size': size, 'sha256': sha256(a.theme),
             'added': datetime.date.today().isoformat()}
    if a.preview:
        entry['preview'] = 'previews/%s.%s' % (a.id, ext)
    if desc:
        entry['description'] = desc if len(desc) > 1 else desc.get('en', next(iter(desc.values())))
    if not entry_ok(entry):
        return fail('the entry is not valid: name and author 60, licence 40, description 300 letters at most')

    os.makedirs(os.path.join(a.gallery, 'themes'), exist_ok=True)
    shutil.copyfile(a.theme, os.path.join(a.gallery, entry['file']))
    if a.preview:
        os.makedirs(os.path.join(a.gallery, 'previews'), exist_ok=True)
        for kind in ('png', 'jpg', 'jpeg', 'webp'):         # a new picture of another type replaces the old one
            p = os.path.join(a.gallery, 'previews', '%s.%s' % (a.id, kind))
            if kind != ext and os.path.exists(p):
                os.remove(p)
        shutil.copyfile(a.preview, os.path.join(a.gallery, entry['preview']))
    if old and old.get('added'):
        entry['added'] = old['added']
    idx['themes'] = [e for e in idx['themes'] if not (isinstance(e, dict) and e.get('id') == a.id)] + [entry]
    with open(idx_path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(idx, ensure_ascii=False, indent=2) + '\n')
    print('%s %s: %s (%d bytes); the list has %d themes' % (
        'updated' if old else 'added', a.id, entry['file'], size, len(idx['themes'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
