# -*- coding: utf-8 -*-
"""/api/v1/update: the Studio looks for a newer version in the update manifest, at most once a day."""
import json
import os
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'app'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, HERE)
import server  # noqa: E402
import studio_release as rel  # noqa: E402
from test_api_v1 import ApiCase  # noqa: E402
from test_server import POLL  # noqa: E402
from test_gallery import Repo  # noqa: E402


class Constants(unittest.TestCase):
    def test_same_manifest_as_the_payload(self):
        self.assertEqual(server.STUDIO_UPDATE_URL, rel.MANIFEST_URL)
        self.assertEqual(server.STUDIO_REPO, rel.REPO)

    def test_version_order(self):
        self.assertGreater(server._version_key('1.0.10'), server._version_key('1.0.9'))
        self.assertGreater(server._version_key('1.1.0'), server._version_key('1.0.99'))


class UpdateApi(ApiCase):
    def setUp(self):
        self.repo = Repo()
        self.url = self.repo.base + 'update/latest.json'
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.repo.close()

    def start(self, data=None, url=None):
        httpd = server.make_server(data or self.data, 0, app_dir=self.app, studio_dir=self.studio,
                                   allow_loopback_ps5=self.loopback, update_url=self.url if url is None else url)
        thread = threading.Thread(target=httpd.serve_forever, kwargs={'poll_interval': POLL}, daemon=True)
        thread.start()
        self.servers.append((httpd, thread))
        self.httpd, self.port = httpd, httpd.server_address[1]
        return httpd

    def manifest(self, version):
        self.repo.put('update/latest.json', json.dumps({'version': version, 'build': 1999, 'notes': 'n'}))

    def get(self, refresh=False):
        st, obj, _ = self.api('GET', '/api/v1/update' + ('?refresh=1' if refresh else ''))
        self.assertEqual(st, 200)
        return obj

    def test_newer_version(self):
        self.manifest('99.0.0')
        r = self.get()
        self.assertTrue(r['enabled'])
        self.assertEqual(r['current'], server.STUDIO_VERSION)
        self.assertEqual(r['latest'], '99.0.0')
        self.assertTrue(r['newer'])
        self.assertEqual(r['page'], 'https://github.com/%s/releases/tag/v99.0.0' % rel.REPO)
        self.assertEqual(r['error'], '')

    def test_same_version_is_not_newer(self):
        self.manifest(server.STUDIO_VERSION)
        r = self.get()
        self.assertFalse(r['newer'])
        self.assertEqual(r['latest'], server.STUDIO_VERSION)

    def test_once_a_day(self):
        self.manifest('99.0.0')
        self.get()
        self.get()
        self.assertEqual(len([h for h in self.repo.hits if h.startswith('/update/')]), 1)
        # a restart of the Studio does not ask again either (data/update.json)
        self.stop()
        self.start()
        self.assertEqual(self.get()['latest'], '99.0.0')
        self.assertEqual(len([h for h in self.repo.hits if h.startswith('/update/')]), 1)
        # unless asked to (the About page's button)
        self.manifest('99.0.1')
        self.assertEqual(self.get(refresh=True)['latest'], '99.0.1')
        # a day later it looks again
        path = os.path.join(self.data, 'update.json')
        with open(path) as f:
            last = json.load(f)
        last['checked'] -= server.UPDATE_EVERY_SEC + 1
        with open(path, 'w') as f:
            json.dump(last, f)
        self.manifest('99.0.2')
        self.assertEqual(self.get()['latest'], '99.0.2')

    def test_unreachable_or_wrong(self):
        r = self.get()  # no manifest there: 404
        self.assertEqual((r['latest'], r['newer'], r['error']), ('', False, 'unreachable'))
        for bad in ('{"version": "1.0.8; rm -rf"}', '{"version": 5}', '[1]', 'not json', 'x' * (server.UPDATE_MAX + 10)):
            self.repo.put('update/latest.json', bad)
            r = self.get(refresh=True)
            self.assertFalse(r['newer'], bad[:20])
            self.assertEqual(r['latest'], '', bad[:20])
            self.assertTrue(r['error'], bad[:20])

    def test_a_failed_look_keeps_the_last_good_answer(self):
        self.manifest('99.0.0')
        self.get()
        self.repo.put('update/latest.json', 'broken')
        r = self.get(refresh=True)
        self.assertEqual((r['latest'], r['newer'], r['error']), ('99.0.0', True, 'bad-answer'))

    def test_switched_off(self):
        self.stop()
        self.start(url='')
        self.manifest('99.0.0')
        r = self.get(refresh=True)
        self.assertEqual((r['enabled'], r['latest'], r['newer']), (False, '', False))
        self.assertEqual(self.repo.hits, [])

    def test_only_get(self):
        st, _, _ = self.api('POST', '/api/v1/update', {})
        self.assertEqual(st, 405)


class CommandLine(unittest.TestCase):
    def test_no_update_check_option(self):
        seen = {}
        real = server.make_server

        def fake(*a, **kw):
            seen.update(kw)
            raise OSError('stop here')
        server.make_server = fake
        try:
            server.main(['--port', '1', '--no-update-check', '--data', os.path.join(HERE, 'no-such-dir')])
        finally:
            server.make_server = real
        self.assertEqual(seen.get('update_url'), '')


if __name__ == '__main__':
    unittest.main()
