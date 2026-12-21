# -*- coding: utf-8 -*-
"""Bodies that arrive or leave piece by piece, and reading from the internet.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import ipaddress
import urllib.error
import urllib.parse
import urllib.request


class BodyReader:
    """A request body for Ps5Link while it arrives: `head` (already read) first, then the rest from rfile.
    taken = the bytes read from rfile so far; cut = True when the sender stopped early."""

    def __init__(self, rfile, head, total):
        self.rfile, self.head, self.total, self.cut = rfile, head, total, False
        self.taken = len(head)

    def read(self, n):
        if self.head:
            out, self.head = self.head[:n], self.head[n:]
            return out
        want = min(n, self.total - self.taken)
        if want <= 0:
            return b''
        try:
            out = self.rfile.read(want)
        except OSError:
            out = b''
        if not out:
            self.cut = True
            raise ConnectionAbortedError('the upload stopped')
        self.taken += len(out)
        return out


class CountedInput:
    """A request's input while it is handled: counts the body bytes the handlers read, so an error answer
    can read away what is left first (Handler._read_away)."""

    def __init__(self, raw):
        self.raw, self.got = raw, 0

    def read(self, n=-1):
        out = self.raw.read(n)
        self.got += len(out)
        return out


class CountedOutput:
    """A request's output while it is handled: counts the bytes of the answer's body, so a connection is kept only
    after an answer that was as long as its Content-Length said (Handler._dispatch)."""

    def __init__(self, raw):
        self.raw, self.sent = raw, 0

    def write(self, data):
        self.raw.write(data)
        self.sent += len(data)
        return len(data)

    def flush(self):
        self.raw.flush()


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlsplit(newurl)
        host = (u.hostname or '').lower()
        try:
            ipaddress.ip_address(host)
            literal = True
        except ValueError:
            literal = False
        if u.scheme != 'https' or literal or host == 'localhost' or host.endswith('.localhost'):
            raise urllib.error.HTTPError(newurl, code, 'redirect not allowed', headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        # urllib copies every header to the new address: the SteamGridDB key only goes to its own host
        if new is not None and host != (urllib.parse.urlsplit(req.full_url).hostname or '').lower():
            new.remove_header('Authorization')
        return new


_opener = urllib.request.build_opener(_Redirects)


def fetch(url, key='', timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': 'PS5-Theme-Creator'})
    if key:
        req.add_header('Authorization', 'Bearer ' + key)
    return _opener.open(req, timeout=timeout)
