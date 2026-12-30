# -*- coding: utf-8 -*-
"""Shared by the parts of the REST API: limits, file types, ranges, settings <-> theme values, errors.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import getpass
import ipaddress
import json
import os
import platform
import re
from decimal import Decimal

from .theme_text import key_ok, safe_value

PS5_TIMEOUT = 4.0           # seconds to connect to / hear from a PS5 for the small requests
MAX_API_JSON = 4 << 20
MAX_PREFS = 64 << 10
MAX_THUMB = 512 << 10
MAX_ASSET_UPLOAD = 512 << 20
MAX_RESTORE = 8 << 30
THUMB_EXTS = ('png', 'jpg', 'webp')
ASSET_EXT = {
    'wallpapers': ('png', 'jpg', 'jpeg', 'webp', 'gif', 'mp4', 'mp3', 'm4a', 'aac', 'wav', 'ogg', 'at9'),
    'icons': ('png', 'jpg', 'jpeg', 'webp'),
    'fonts': ('otf', 'ttf', 'ttc'),
}
MIME = {
    'html': 'text/html; charset=utf-8', 'css': 'text/css; charset=utf-8', 'js': 'text/javascript; charset=utf-8',
    'mjs': 'text/javascript; charset=utf-8', 'json': 'application/json; charset=utf-8',
    'webmanifest': 'application/manifest+json', 'txt': 'text/plain; charset=utf-8', 'map': 'application/json',
    'svg': 'image/svg+xml', 'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'webp': 'image/webp',
    'gif': 'image/gif', 'ico': 'image/x-icon', 'woff2': 'font/woff2', 'woff': 'font/woff', 'otf': 'font/otf',
    'ttf': 'font/ttf', 'ttc': 'font/collection', 'mp4': 'video/mp4', 'webm': 'video/webm', 'mp3': 'audio/mpeg',
    'm4a': 'audio/mp4', 'aac': 'audio/aac', 'wav': 'audio/wav', 'ogg': 'audio/ogg',
}
# the Studio page may only talk to this server and run its own scripts; change here if the app needs more
STUDIO_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
              "media-src 'self' blob: data:; font-src 'self' data:; connect-src 'self'; worker-src 'self' blob:; "
              "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
PS5_NETS = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16',
                                                    'fe80::/10', 'fc00::/7'))
HOST_LABEL = re.compile(r'^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$')


def mime_of(name):
    ext = name.rsplit('.', 1)[1].lower() if '.' in name else ''
    return MIME.get(ext, 'application/octet-stream')


def parse_range(header, size):
    """Range header -> None (none, or not understood: send everything), (first, last) or 'bad' (416)."""
    if not header:
        return None
    m = re.fullmatch(r'bytes=(\d*)-(\d*)', header.strip())
    if not m or (not m.group(1) and not m.group(2)):
        return None
    a, b = m.groups()
    if not a:
        n = int(b)
        if n == 0 or size == 0:
            return 'bad'
        return max(0, size - n), size - 1
    first = int(a)
    last = int(b) if b else size - 1
    if b and last < first:
        return None
    if first >= size:
        return 'bad'
    return first, min(last, size - 1)


def value_js(v):
    """A JSON value as the THEME text writes it ('' when it is not a plain value)."""
    if v is True:
        return 'true'
    if v is False:
        return 'false'
    if isinstance(v, str):
        return "'" + v + "'" if "'" not in v and '\\' not in v and '};' not in v else ''
    if isinstance(v, int):
        s = str(v)
    elif isinstance(v, float):
        if v != v or v in (float('inf'), float('-inf')):
            return ''
        s = repr(v)
        if 'e' in s or 'E' in s:
            s = format(Decimal(s), 'f')
        if s.endswith('.0'):
            s = s[:-2]
    else:
        return ''
    return s if len(s) <= 24 else ''


def settings_to_values(settings):
    """{key: JSON value} -> ([(key, THEME text value)], how many were left out). Same rules as the payload."""
    out, dropped = {}, 0
    for k, v in settings.items():
        if not isinstance(k, str) or not key_ok(k) or k == 'themeName':
            dropped += 1
            continue
        js = value_js(v)
        if not js or not safe_value(js):
            dropped += 1
            continue
        if k.startswith('homeTrophies'):
            k = 'fakeTrophies' + k[12:]
        out[k] = js
    return list(out.items()), dropped


REPORT_LINES = 150
_IPV4 = re.compile(r'(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.]*\d)')
_IPV6 = re.compile(r'(?<![\w:])(?=(?:[0-9A-Fa-f]{0,4}:){3})(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])')
_MAC = re.compile(r'(?<![\w:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![\w:-])')
_MAIL = re.compile(r'(?<![\w.+-])[\w.+-]{1,256}@[\w-]{1,256}\.[\w.-]+')     # each letter is looked at once: no hang on a long run


def private_text(text, folders=()):
    """The text of a problem report without what tells who or where: the person's folders, their user name, the
    PC's name, addresses (the console's too)."""
    def hide(s, what, by):
        what = what.rstrip('\\/')
        if len(what) < 3:
            return s
        ways = {what, what.replace('\\', '/'), what.replace('\\', '\\\\')}
        return re.sub(r'(?<!\w)(?:%s)(?!\w)' % '|'.join(re.escape(w) for w in sorted(ways, key=len, reverse=True)),
                      lambda m: by, s, flags=re.I)
    for d in folders:
        text = hide(text, d, '<data>')
    text = hide(text, os.path.expanduser('~'), '<home>')
    text = _MAIL.sub('<mail>', text)
    try:
        text = hide(text, getpass.getuser(), '<user>')
    except Exception:  # no user name on this system: nothing to hide
        pass
    text = hide(text, platform.node(), '<pc>')
    return _IPV4.sub('<ip>', _IPV6.sub('<ip>', _MAC.sub('<mac>', text)))


def json_answer(data):
    """The JSON of an answer from another device, None when it is none (or nested too deeply)."""
    try:
        return json.loads(data.decode('utf-8', 'replace') if isinstance(data, (bytes, bytearray)) else data)
    except (ValueError, RecursionError):
        return None


class ApiError(Exception):
    def __init__(self, status, code, message, headers=None):
        super().__init__(message)
        self.status, self.code, self.message, self.headers = status, code, message, headers or {}


class Ps5Error(Exception):
    def __init__(self, reason, message=''):
        super().__init__(message or reason)
        self.reason, self.message = reason, message or reason
