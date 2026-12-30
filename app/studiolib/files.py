# -*- coding: utf-8 -*-
"""Names, file types, safe writing and the log.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import os
import re
import sys
import tempfile
import threading
import time
import zipfile
import zlib
from collections import deque

from .base import FORK_NAME, MAX_TEXT, NAME_CHARS, WIN_RESERVED, ZT_AUTHOR, ZT_HOME, ZT_NAME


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


def retry_locked(do, tries=20):
    """do(). On Windows a file cannot be read, replaced or renamed for a moment while another thread or a virus
    scanner has it open: tried again for about a second, then the error is raised."""
    for i in range(tries):
        try:
            return do()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.05)


def replace_retry(src, dst, tries=20):
    """os.replace() of a file that others may read at this moment."""
    retry_locked(lambda: os.replace(src, dst), tries)


def rename_retry(src, dst):
    """os.rename() of a theme's folder: on Windows it fails while a file in it is open."""
    retry_locked(lambda: os.rename(src, dst))


# what reading a damaged or crafted ZIP raises (EOFError: data that ends early, ValueError: a name that is not UTF-8)
ZIP_ERRORS = (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, EOFError, ValueError, zlib.error)


def zip_entry_count(path):
    """How many entries a ZIP can have, from its end record, read before zipfile parses the whole central
    directory (a file with millions of entries would take gigabytes); -1 when there is no end record that
    zipfile and this function read the same way."""
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            size = f.tell()
            back = min(size, 65536 + 22 + 76)
            f.seek(size - back)
            tail = f.read(back)
    except OSError:
        return -1
    # as zipfile: the last 22 bytes when they are an end record without a comment, else the last one before a comment
    at = len(tail) - 22
    if at < 0 or tail[at:at + 4] != b'PK\x05\x06' or tail[-2:] != b'\0\0':
        at = tail.rfind(b'PK\x05\x06')
    if at < 0 or len(tail) - at < 22:
        return -1

    def num(pos, n):
        return int.from_bytes(tail[pos:pos + n], 'little')
    # zipfile does not trust the count: it parses the whole central directory, whose size is here too.
    # Every entry there takes 46 bytes at least, so that size also bounds the real count.
    count = max(num(at + 10, 2), num(at + 12, 4) // 46)
    if at >= 20 and tail[at - 20:at - 16] == b'PK\x06\x07':      # ZIP64: its own end record counts, not this one
        end = at - 76
        if end < 0 or tail[end:end + 4] != b'PK\x06\x06':
            return -1
        count = max(num(end + 32, 8), num(end + 40, 8) // 46)
    return count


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
    """The text of a file, '' when there is none. A file that is there and cannot be read raises OSError: taken
    for empty, a theme would open without its settings and the next save would wipe them."""
    def read():
        with open(path, 'rb') as f:
            return f.read(limit).decode('utf-8', 'replace')
    try:
        return retry_locked(read)
    except (FileNotFoundError, NotADirectoryError):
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


LOG_LINE_MAX = 2000         # letters of one line: a value of a foreign theme can be megabytes long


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
        if len(text) > LOG_LINE_MAX:
            text = text[:LOG_LINE_MAX] + ' ... (%d letters)' % len(text)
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
