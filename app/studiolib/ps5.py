# -*- coding: utf-8 -*-
"""The link to the PS5: which hosts are allowed, requests to it, and /api/v1/ps5.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import http.client
import ipaddress
import re
import socket
import threading
import time
import urllib.parse

from .base import CHUNK
from .theme_text import find_block
from .files import Refuse, theme_name_ok, theme_safe, upload_name
from .common import ApiError, HOST_LABEL, PS5_NETS, PS5_TIMEOUT, Ps5Error, json_answer
from .covers import COVER_FLAGS, cover_settings
from .library import STORE_ERRORS

# lines of the payload's log, see ps5_themes_off
OFF_MARK = 'Home gets only the Options menu item'
LOAD_MARK = 'theme.js evaluated in home'


def ps5_check_host(host, allow_loopback=False):
    """The address of a PS5: a host of the own network (private / link-local address, *.local name). -> normalised
    host; ValueError(text) otherwise. Loopback only with allow_loopback (tests)."""
    h = (host or '').strip().lower() if isinstance(host, str) else ''
    if not h:
        raise ValueError('the address of the PS5 is missing')
    if len(h) > 253 or '://' in h or re.search(r'[\s/\\?#@%\x00-\x1f\x7f]', h):
        raise ValueError('give only the address of the PS5 (no http://, no path)')
    bare = h[1:-1] if h.startswith('[') and h.endswith(']') else h
    try:
        ip = ipaddress.ip_address(bare)
    except ValueError:
        ip = None
    if ip is not None:
        if getattr(ip, 'ipv4_mapped', None):
            ip = ip.ipv4_mapped
        if any(ip.version == n.version and ip in n for n in PS5_NETS) or (allow_loopback and ip.is_loopback):
            return str(ip)
        raise ValueError('only addresses of your own network can be used (10.x, 172.16-31.x, 192.168.x, 169.254.x)')
    if ':' in h:
        raise ValueError('give the address without a port: the port is a separate field')
    labels = h.split('.')
    if not all(HOST_LABEL.match(x) for x in labels):
        raise ValueError('not a valid host name')
    if (h.endswith('.local') and len(labels) >= 2) or (allow_loopback and h == 'localhost'):
        return h
    raise ValueError('only addresses of your own network or *.local names can be used')


def ps5_check_port(port):
    if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535:
        raise ValueError('the port must be a number from 1024 to 65535')
    return port


def resolve_name(host, port):
    return socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)


def ps5_resolve(host, port, allow_loopback=False):
    """The addresses to connect to; every one the name points to must be of the own network."""
    try:
        return [str(ipaddress.ip_address(host.strip('[]')))]
    except ValueError:
        pass
    try:
        infos = resolve_name(host, port)
    except (OSError, UnicodeError):
        raise Ps5Error('unreachable', 'cannot find ' + host)
    ips = []
    for _fam, _t, _p, _c, sa in infos:
        a = sa[0]
        try:
            ip = ipaddress.ip_address(a.split('%')[0])
        except ValueError:
            continue
        if getattr(ip, 'ipv4_mapped', None):
            ip = ip.ipv4_mapped
        if not (any(ip.version == n.version and ip in n for n in PS5_NETS) or (allow_loopback and ip.is_loopback)):
            raise Ps5Error('not-allowed', host + ' points outside your own network')
        if '%' not in a and str(ip) not in ips:
            ips.append(str(ip))
    if not ips:
        raise Ps5Error('unreachable', 'cannot find ' + host)
    ips.sort(key=lambda s: ':' in s)
    return ips


def notice_dead_peer(sock):
    """A console that is switched off or loses its network says nothing: the system asks it after 15 s of silence, so
    a long wait (an install) ends about a minute later and not after its whole time limit."""
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if hasattr(socket, 'SIO_KEEPALIVE_VALS'):
            sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, 15000, 5000))
        else:
            for name, value in (('TCP_KEEPIDLE', 15), ('TCP_KEEPINTVL', 5), ('TCP_KEEPCNT', 9)):
                if hasattr(socket, name):
                    sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, name), value)
    except OSError:
        pass


class Ps5Link:
    """One PS5 (the ZhiThemes editor's web server on it): plain HTTP, no redirects, no proxies."""

    def __init__(self, ips, port):
        self.ips, self.port = ips, port

    def request(self, method, path, body=None, size=0, connect_timeout=None, timeout=None, read_timeout=None,
                limit=4 << 20, ctype='application/octet-stream', total=None):
        """-> (status, body bytes); body = a file object that is sent as it is read. timeout and read_timeout are for one
        step (connect, send, hear something); total is for the whole answer, so one that drips in ends too."""
        connect_timeout = PS5_TIMEOUT if connect_timeout is None else connect_timeout
        timeout = PS5_TIMEOUT if timeout is None else timeout
        last = Ps5Error('unreachable')
        for ip in self.ips:
            conn = http.client.HTTPConnection(ip, self.port, timeout=connect_timeout)
            late, timer = threading.Event(), None
            try:
                try:
                    conn.connect()
                except TimeoutError:
                    last = Ps5Error('timeout', 'no answer from %s' % ip)
                    continue
                except OSError as e:
                    last = Ps5Error('unreachable', '%s: %s' % (ip, e.strerror or e))
                    continue
                conn.sock.settimeout(timeout)
                notice_dead_peer(conn.sock)
                conn.putrequest(method, path, skip_accept_encoding=True)
                conn.putheader('User-Agent', 'PS5-Theme-Studio')
                conn.putheader('Connection', 'close')
                if method == 'POST':
                    conn.putheader('Content-Length', str(size))
                    conn.putheader('Content-Type', ctype)
                conn.endheaders()
                if body is not None:
                    while True:
                        chunk = body.read(CHUNK)
                        if not chunk:
                            break
                        conn.send(chunk)
                sock = conn.sock
                sock.settimeout(read_timeout or timeout)

                def stop():
                    late.set()
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                timer = threading.Timer(total or (read_timeout or timeout) + 30, stop)
                timer.daemon = True
                timer.start()
                resp = conn.getresponse()
                data = resp.read(limit + 1)
                if late.is_set():
                    raise TimeoutError
                if len(data) > limit:
                    raise Ps5Error('bad-response', 'the answer is too big')
                if resp.length:         # the connection ended before the length the answer had announced
                    raise Ps5Error('connection-lost', 'the answer of the PS5 did not arrive whole')
                return resp.status, data
            except Ps5Error:
                raise
            except (OSError, http.client.HTTPException, ValueError) as e:
                if late.is_set() or isinstance(e, TimeoutError):
                    raise Ps5Error('timeout', 'the PS5 did not answer in time')
                if isinstance(e, (ConnectionError, http.client.IncompleteRead)):
                    raise Ps5Error('connection-lost', 'the connection to the PS5 broke')
                if isinstance(e, OSError):
                    raise Ps5Error('unreachable', str(e.strerror or e))
                raise Ps5Error('bad-response', 'that is not a ZhiThemes answer')
            finally:
                if timer:
                    timer.cancel()
                conn.close()
        raise last


def ps5_sysinfo(link, connect_timeout=None, timeout=None):
    """-> {'ok': True, name, version, ...} or {'ok': False, 'reason': ...}; never raises for network problems."""
    try:
        status, body = link.request('GET', '/sysinfo', connect_timeout=connect_timeout, timeout=timeout,
                                    limit=256 << 10, total=2 * (timeout or PS5_TIMEOUT))
    except Ps5Error as e:
        return {'ok': False, 'reason': e.reason, 'message': e.message}
    obj = json_answer(body)
    if status != 200 or not isinstance(obj, dict) or 'zhithemes' not in str(obj.get('name', '')).lower():
        return {'ok': False, 'reason': 'not-zhithemes', 'message': 'this is not a ZhiThemes payload', 'status': status}
    return {'ok': True, 'name': str(obj.get('name', '')), 'version': obj.get('version', ''),
            'build': obj.get('build', 0), 'fw': obj.get('fw', ''), 'author': obj.get('author', ''), 'raw': obj}


def ps5_themes_off(link):
    """True when "PS5 default" is chosen on the console (the themes are off there). GET /themes does not say it, but
    the payload's log does: with the themes off, each load of the Home logs OFF_MARK before LOAD_MARK. No more than
    one load after the last OFF_MARK means that the newest load was one with the themes off. No such line (an older
    payload, a cleared log) counts as on."""
    def times(mark):
        status, data = link.request('GET', '/log/find?q=' + urllib.parse.quote(mark, safe=''), limit=16 << 20,
                                    read_timeout=20)
        lines = data.decode('utf-8', 'replace').splitlines() if status == 200 else []
        return [ln[:23] for ln in lines if mark in ln]      # the time in front; the answer has other lines too
    off = times(OFF_MARK)
    return bool(off) and sum(t >= off[-1] for t in times(LOAD_MARK)) <= 1


def local_ipv4():
    """The PC's own address on the network it uses (a UDP socket is connected, nothing is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1', 9))
        return s.getsockname()[0]
    except OSError:
        return ''
    finally:
        s.close()


def default_scan_hosts():
    """The other 253 addresses of the PC's own /24, when that is a private network."""
    me = local_ipv4()
    try:
        ip = ipaddress.ip_address(me)
    except ValueError:
        return []
    if ip.version != 4 or not any(ip in n for n in PS5_NETS if n.version == 4):
        return []
    base = me.rsplit('.', 1)[0]
    return [base + '.%d' % i for i in range(1, 255) if base + '.%d' % i != me]


class Ps5Api:
    """/api/v1/ps5 (only on request of the user, only to hosts of the own network)."""

    # -- the PS5 link (only on request of the user, only to hosts of the own network)
    def _ps5_fail(self, e, **extra):
        out = {'ok': False, 'reason': e.reason, 'message': e.message}
        out.update(extra)
        return self._api_send(out)

    def _api_ps5(self, method, parts, only, q=None):
        be = self.be
        sub = parts[1] if len(parts) > 1 else ''
        if sub in ('games', 'icon', 'sysicon', 'covers'):
            return self._api_covers(method, parts, only, q or {})
        if sub in ('home', 'live'):
            return self._api_home(method, parts, only, q or {})
        if sub == 'bootsound':
            return self._api_bootsound(method, parts, only, q or {})
        if len(parts) > 2:
            raise ApiError(404, 'not-found', 'no such API route')
        if not sub:
            only('GET', 'PUT')
            if method == 'GET':
                return self._api_send(be.ps5_config())
            body = self._json_body()
            host = body.get('host', '')
            port = body.get('port', 4444)
            if host in ('', None):      # forget the address
                host = ''
                try:
                    port = ps5_check_port(port)
                except ValueError as e:
                    raise ApiError(400, 'bad-port', str(e))
            else:
                host, port = be.ps5_check(host, port)
            if not be.ps5_config_put(host, port):
                raise ApiError(500, 'write-failed', 'the PS5 address could not be saved')
            return self._api_send(be.ps5_config())
        if sub == 'discover':
            only('POST')
            body = self._json_body(required=False)
            port = body.get('port', be.ps5_config()['port'])
            try:
                port = ps5_check_port(port)
            except ValueError as e:
                raise ApiError(400, 'bad-port', str(e))
            return self._api_send(be.discover(port))
        if sub not in ('test', 'send', 'themes', 'use'):
            raise ApiError(404, 'not-found', 'no such API route')
        only('GET' if sub == 'themes' else 'POST')
        body = self._json_body(required=False) if method == 'POST' else {}
        host, port = be.ps5_target(body)
        try:
            link = be.ps5_link(host, port)
        except Ps5Error as e:
            return self._ps5_fail(e, host=host, port=port)
        if sub == 'test':
            info = ps5_sysinfo(link)
            info.update(host=host, port=port)
            return self._api_send(info)
        if sub == 'send':
            return self._api_ps5_send(link, host, port, body)
        try:
            if sub == 'themes':
                status, data = link.request('GET', '/themes', limit=16 << 20)
            else:
                name = body.get('name')
                if not isinstance(name, str) or not theme_name_ok(name):
                    raise ApiError(400, 'invalid-name', STORE_ERRORS['invalid-name'][1])
                status, data = link.request('POST', '/themes/use?name=' + urllib.parse.quote(name, safe=''), size=0)
        except Ps5Error as e:
            return self._ps5_fail(e, host=host, port=port)
        if status != 200:
            return self._api_send({'ok': False, 'reason': 'rejected', 'status': status,
                                   'message': data.decode('utf-8', 'replace')[:300]})
        if sub == 'use':
            return self._api_send({'ok': True, 'name': name})
        obj = json_answer(data)
        if not isinstance(obj, dict):
            return self._api_send({'ok': False, 'reason': 'bad-response', 'message': 'that is not a ZhiThemes answer'})
        out = {'ok': True}
        out.update(obj)
        self._api_send(out)

    @staticmethod
    def _ps5_cover_switches(link):
        """The cover switches that are on in the console's active theme ({key: 'true'}). The Covers view writes
        them there, not into the copy on this PC: sending that theme again keeps them unless it sets them itself."""
        status, data = link.request('GET', '/theme.js', limit=16 << 20, read_timeout=20)
        text = data.decode('utf-8', 'surrogateescape') if status == 200 else ''
        if find_block(text, 'var THEME') is None:
            return {}
        flags = cover_settings(text)
        return {k: 'true' for k in COVER_FLAGS if flags[k]}

    def _api_ps5_send(self, link, host, port, body):
        be, store = self.be, self.store
        theme = body.get('theme')
        activate = body.get('activate', True)
        turn_on = body.get('turnOn', False)
        if not isinstance(theme, str):
            raise ApiError(400, 'invalid-name', 'theme (the name of a theme) is required')
        if not isinstance(activate, bool):
            raise ApiError(400, 'bad-field', 'activate must be true or false')
        if not isinstance(turn_on, bool):
            raise ApiError(400, 'bad-field', 'turnOn must be true or false')
        self._theme_arg(theme)
        err, plan = store.pack_plan(theme, clamp=True)
        if err:
            raise ApiError(400, 'pack-failed', err)
        t0 = time.time()
        info = ps5_sysinfo(link)
        if not info['ok']:
            info.update(host=host, port=port)
            return self._api_send(info)
        # what the PS5 has now is read first: without it an install could overwrite the wrong theme, lose the cover
        # switches or leave the wrong theme in use, so a question without an answer ends it here
        target = theme_safe(store.info_of(theme).name) or theme_safe(theme) or theme
        try:
            # an install always turns the themes on, and the payload has no request to turn them off again
            was_off = not activate and ps5_themes_off(link)
            status, data = link.request('GET', '/themes', limit=16 << 20, read_timeout=20)
            obj = json_answer(data) if status == 200 else {}
            if not isinstance(obj, dict):
                raise Ps5Error('bad-response', 'that is not a ZhiThemes answer')
            there = obj.get('themes') if isinstance(obj.get('themes'), list) else []
            names = {t.get('name') for t in there if isinstance(t, dict) and isinstance(t.get('name'), str)}
            active_before = obj.get('active') if isinstance(obj.get('active'), str) else ''
            replace = target in names
            kept = self._ps5_cover_switches(link) if replace and target == active_before else {}
        except Ps5Error as e:
            be.log.add('api: %s not sent to %s:%d: %s' % (theme, host, port, e.message))
            return self._ps5_fail(e, host=host, port=port)
        if was_off and not turn_on:
            return self._api_send({'ok': False, 'reason': 'themes-off', 'message': 'the themes are off on the PS5 '
                                   '(PS5 default) and an install turns them on: send turnOn to do it anyway',
                                   'host': host, 'port': port})
        if kept:
            err, plan = store.pack_plan(theme, fill=kept, clamp=True)
            if err:
                raise ApiError(400, 'pack-failed', err)
            be.log.add('api: %s: the PS5 has %s on, kept where the theme does not set it' % (theme, ', '.join(sorted(kept))))
        path = '/install?name=' + urllib.parse.quote(upload_name(theme + '.ztheme'), safe='')
        if replace:
            path += '&replace=' + urllib.parse.quote(target, safe='')
        try:
            tmp, size = store.pack_zip(plan)
        except Refuse as e:
            raise ApiError(400, 'pack-failed', str(e))
        with tmp:
            try:
                status, data = link.request('POST', path, body=tmp, size=size, timeout=60, read_timeout=900)
            except Ps5Error as e:
                be.log.add('api: send %s to %s:%d failed: %s' % (theme, host, port, e.message))
                return self._ps5_fail(e, host=host, port=port)
        text = data.decode('utf-8', 'replace')
        if status != 200:
            be.log.add('api: send %s to %s:%d rejected (%d): %s' % (theme, host, port, status, text[:120]))
            return self._api_send({'ok': False, 'reason': 'rejected', 'status': status, 'message': text[:300]})
        obj = json_answer(text)
        installed = obj.get('theme') if isinstance(obj, dict) else ''
        if not isinstance(installed, str) or not installed:
            installed = target
        activated = True
        warning = ''
        if not activate and active_before and installed != active_before:
            # the payload always uses a theme it installs: switch back to the one that was in use
            try:
                st2, _ = link.request('POST', '/themes/use?name=' + urllib.parse.quote(active_before, safe=''), size=0)
                activated = st2 != 200
                if st2 != 200:
                    warning = 'the PS5 refused to switch back to ' + active_before
            except Ps5Error as e:
                warning = 'could not switch back to %s: %s' % (active_before, e.message)
        be.log.add('api: %s sent to %s:%d as %s (%d bytes)' % (theme, host, port, installed, size))
        out = {'ok': True, 'theme': installed, 'replaced': replace, 'activated': activated, 'bytes': size,
               'seconds': round(time.time() - t0, 2), 'host': host, 'port': port}
        if was_off:
            out['turnedOn'] = True
        if warning:
            out['warning'] = warning
        self._api_send(out)
