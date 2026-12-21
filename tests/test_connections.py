# -*- coding: utf-8 -*-
"""Tests for the kept connections of app/server.py (HTTP/1.1): when one is used again and when it must be closed.

Run: python -m unittest discover -s tests
Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).
"""
import http.client
import json
import socket
import time
import unittest
from unittest import mock

from test_server import ServerCase, server


class KeptConnections(ServerCase):
    def setUp(self):
        super().setUp()
        self.conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=20)

    def tearDown(self):
        self.conn.close()
        super().tearDown()

    def ask(self, method, path, body=None, headers=None):
        """One request on the test's connection -> (status, body, the same connection can go on)."""
        self.conn.request(method, path, body=body, headers=headers or {})
        r = self.conn.getresponse()
        self.assertEqual(r.version, 11)
        data = r.read()
        return r.status, data, not r.will_close

    def raw(self, data, wait=5):
        """Raw bytes to the server -> everything it answers until it closes (or `wait` seconds)."""
        s = socket.create_connection(('127.0.0.1', self.port), timeout=wait)
        out = b''
        try:
            s.sendall(data)
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    return out, True
                out += chunk
        except socket.timeout:
            return out, False
        except ConnectionResetError:
            return out, True
        finally:
            s.close()

    def test_one_connection_serves_many_requests(self):
        self.assertEqual(self.ask('GET', '/api/v1/info')[::2], (200, True))
        first = self.conn.sock
        self.assertIsNotNone(first)
        for path, status in (('/', 200), ('/css/tokens.css', None), ('/api/v1/themes', 200), ('/nothing-here', 404),
                             ('/api/v1/nothing', 404), ('/classic', 200), ('/theme.js', 200)):
            got, _, kept = self.ask('GET', path)
            if status:
                self.assertEqual(got, status, path)
            self.assertTrue(kept, path)
        self.assertIs(self.conn.sock, first)

    def test_not_modified_has_no_body_and_keeps_the_connection(self):
        self.conn.request('GET', '/')
        r = self.conn.getresponse()
        r.read()
        etag = r.getheader('ETag')
        self.assertTrue(etag)
        self.assertEqual(self.ask('GET', '/', headers={'If-None-Match': etag}), (304, b'', True))
        self.assertEqual(self.ask('GET', '/api/v1/info')[0], 200)

    def test_answers_come_without_waiting_for_a_receipt(self):
        # header and body are two writes; with Nagle's algorithm each answer on a kept connection waited some 40 ms
        t = time.monotonic()
        for _ in range(40):
            self.ask('GET', '/api/v1/info')
        self.assertLess(time.monotonic() - t, 1.2)

    def test_a_body_nobody_reads_is_not_the_next_request(self):
        smuggled = b'GET /api/v1/info HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n'
        for method, path in (('GET', '/api/v1/themes'), ('DELETE', '/api/v1/themes/None'), ('POST', '/api/v1/nothing')):
            self.assertEqual(self.ask(method, path, smuggled)[2], True, path)
            status, data, _ = self.ask('GET', '/api/v1/prefs')
            self.assertEqual((status, json.loads(data)), (200, {}), path)

    def test_a_big_body_nobody_reads_closes_the_connection(self):
        body = b'x' * (server.MAX_REFUSED_BODY + (1 << 20))
        head = ('GET /api/v1/themes HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Length: %d\r\n\r\n'
                % (self.port, len(body))).encode()
        try:
            out, closed = self.raw(head + body)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            return                       # closed while the body was still on its way: that is what is wanted
        self.assertTrue(closed)
        self.assertLessEqual(out.count(b'HTTP/1.1 '), 1)

    def test_unclear_request_ends_close_the_connection(self):
        host = 'Host: 127.0.0.1:%d\r\n' % self.port
        second = 'GET /api/v1/info HTTP/1.1\r\n%s\r\n' % host
        for extra in ('Transfer-Encoding: chunked\r\n', 'Content-Length: -5\r\n', 'Content-Length: 1x\r\n'):
            for line in ('GET /api/v1/info', 'POST /api/v1/themes', 'POST /themes/use'):
                out, closed = self.raw(('%s HTTP/1.1\r\n%s%s\r\n%s' % (line, host, extra, second)).encode())
                self.assertTrue(closed, (line, extra))
                self.assertEqual(out.count(b'HTTP/1.1 '), 1, (line, extra, out[:300]))
                self.assertIn(b'Connection: close', out)

    def test_a_foreign_request_closes_the_connection(self):
        status, _, kept = self.ask('GET', '/api/v1/info', headers={'Host': 'example.com'})
        self.assertEqual((status, kept), (403, False))

    def test_an_answer_cut_short_closes_the_connection(self):
        def short(handler, *_):
            handler._begin(200, 'text/plain', 100)
            handler.wfile.write(b'only this')
        with mock.patch.object(server.Handler, '_classic', short):
            out, closed = self.raw(('GET /classic HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n' % self.port).encode())
        self.assertTrue(closed)
        self.assertTrue(out.endswith(b'only this'))

    def test_a_failure_after_the_header_closes_the_connection(self):
        def broken(handler, *_):
            handler._begin(200, 'text/plain', 100)
            raise RuntimeError('made up')
        with mock.patch.object(server.Handler, '_classic', broken):
            out, closed = self.raw(('GET /classic HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n' % self.port).encode())
        self.assertTrue(closed)
        self.assertEqual(out.count(b'HTTP/1.1 '), 1)

    def test_an_answer_of_unknown_length_ends_with_the_connection(self):
        def unknown(handler, *_):
            handler._begin(200, 'text/plain')
            handler.wfile.write(b'all of it')
        with mock.patch.object(server.Handler, '_classic', unknown):
            status, data, kept = self.ask('GET', '/classic')
        self.assertEqual((status, data, kept), (200, b'all of it', False))

    def test_http_1_0_clients_still_get_one_answer(self):
        out, closed = self.raw(b'GET /api/v1/info HTTP/1.0\r\n\r\n')
        self.assertTrue(closed)
        self.assertIn(b' 200 ', out.split(b'\r\n')[0])

    def test_an_idle_connection_ends(self):
        with mock.patch.object(server.Handler, 'idle_timeout', 0.3):
            t = time.monotonic()
            out, closed = self.raw(('GET /api/v1/info HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n' % self.port).encode())
        self.assertTrue(closed)
        self.assertIn(b' 200 ', out.split(b'\r\n')[0])
        self.assertLess(time.monotonic() - t, 4)


if __name__ == '__main__':
    unittest.main()
