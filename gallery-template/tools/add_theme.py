#!/usr/bin/env python3
"""Adds a theme to this gallery (or updates it). Python 3.8 or newer, nothing else needed.

  python -I -X utf8 tools/add_theme.py . THEME.ztheme --id neon-night --name "Neon Night"
         --author NAME --license "CC BY 4.0" [--preview PICTURE] [--description TEXT] [--description-de TEXT ...]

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
import re
import zipfile

MAX_FILE = 100 << 20        # GitHub does not take bigger files (without LFS, which raw addresses do not serve)
MAX_PREVIEW = 4 << 20
LANGS = ('de', 'es', 'fr', 'it')
ID = re.compile(r'[a-z0-9][a-z0-9-]{0,47}')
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


def main(argv=None):
    ap = argparse.ArgumentParser(description='add a theme to the PS5 Theme Studio gallery')
    ap.add_argument('gallery', help='checkout of the gallery repository (index.json, themes/, previews/)')
    ap.add_argument('theme', help='the .ztheme file (exported from the Studio)')
    ap.add_argument('--id', required=True, help='a-z, 0-9 and -, 48 at most; the same id replaces the entry')
    ap.add_argument('--name', required=True)
    ap.add_argument('--author', required=True)
    ap.add_argument('--license', required=True, help='e.g. "CC BY 4.0"; the pictures and music must allow it too')
    ap.add_argument('--preview', help='a picture of the theme (.png .jpg .webp, 16:9, 4 MB at most)')
    ap.add_argument('--description', default='', help='English, 300 letters at most')
    for code in LANGS:
        ap.add_argument('--description-' + code, default='', help='the description in this language (optional)')
    a = ap.parse_args(argv)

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
        for old in ('png', 'jpg', 'jpeg', 'webp'):         # a new picture of another type replaces the old one
            p = os.path.join(a.gallery, 'previews', '%s.%s' % (a.id, old))
            if old != ext and os.path.exists(p):
                os.remove(p)
        shutil.copyfile(a.preview, os.path.join(a.gallery, entry['preview']))
    old = next((e for e in idx['themes'] if isinstance(e, dict) and e.get('id') == a.id), None)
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
