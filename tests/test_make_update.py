"""tools/make_update.py: the signed update/latest.json for the PS5 payload."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "build"))
import make_update as mu  # noqa: E402
import studio_release as rel  # noqa: E402


class Release(unittest.TestCase):
    def test_versions_agree(self):
        with open(os.path.join(ROOT, "app", "server.py"), encoding="utf-8") as f:
            self.assertIn("STUDIO_VERSION = '%s'" % rel.VERSION, f.read())
        self.assertGreaterEqual(rel.BUILD, rel.FIRST_BUILD)
        self.assertEqual(len(rel.public_key(os.path.join(ROOT, "build"))), 32)
        self.assertTrue(rel.MANIFEST_URL.startswith("https://raw.githubusercontent.com/" + rel.REPO + "/"))

    def test_signed_text_is_the_modules(self):
        m = {"version": "1.0.1", "build": 1001, "size": 5, "sha256": "ab" * 32, "url": "u", "notes": "n"}
        self.assertEqual(mu.signed_text(m), ("PS5-Theme-Studio-update\n1.0.1\n1001\n5\n" + "ab" * 32 + "\nu\nn").encode())

    def test_elf_check(self):
        pub = bytes(range(32))
        good = b"\x7fELF" + rel.MANIFEST_URL.encode() + b"\0" + (rel.SIGNED_TAG + "\n").encode() + b"\0" + \
            rel.VERSION.encode() + b"\0" + str(rel.BUILD).encode() + b"\0" + pub
        mu.check_elf(good, pub)
        for bad in (b"MZ" + good[4:], good.replace(rel.MANIFEST_URL.encode(), b"x"),
                    good.replace(b"\0" + rel.VERSION.encode() + b"\0", b"\0" + b"9.9.9" + b"\0"),
                    good.replace(b"\0" + str(rel.BUILD).encode() + b"\0", b"\0" + b"999" + b"\0"),
                    good.replace(pub, b"k" * 32)):
            with self.assertRaises(SystemExit):
                mu.check_elf(bad, pub)

    def test_older_manifest_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "latest.json")
            mu.check_older(out)                                          # none there
            for old, refused in (({"build": rel.BUILD + 1, "version": "9"}, True),
                                 ({"build": rel.BUILD, "version": rel.VERSION + "x"}, True),
                                 ({"build": rel.BUILD, "version": rel.VERSION}, False),
                                 ({"build": rel.BUILD - 1, "version": "0"}, False)):
                with open(out, "w", encoding="utf-8") as f:
                    json.dump(old, f)
                if refused:
                    with self.assertRaises(SystemExit):
                        mu.check_older(out)
                else:
                    mu.check_older(out)


@unittest.skipUnless(shutil.which("openssl"), "needs the openssl command")
class Signing(unittest.TestCase):
    def test_sign_and_check_with_a_test_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = os.path.join(tmp, "k.pem")
            mu.openssl("genpkey", "-algorithm", "ed25519", "-out", key)
            pub = mu.public_of(key)
            text = b"PS5-Theme-Studio-update\n1.0.1"
            sig = mu.sign(text, key)
            self.assertEqual(len(sig), 88)  # what the module takes
            self.assertTrue(mu.verify(text, sig, pub))
            self.assertFalse(mu.verify(text + b"!", sig, pub))
            # an openssl that cannot check such signatures (1.1.1 has no -rawin) is no proof of a forged file
            real = mu.openssl

            def old(*args, **kw):
                if args[0] == "pkeyutl":
                    raise RuntimeError("pkeyutl: Unrecognized flag rawin")
                return real(*args, **kw)
            with mock.patch.object(mu, "openssl", old), self.assertRaisesRegex(SystemExit, "3.0 or newer"):
                mu.verify(text, sig, pub)
            # a whole latest.json, with this test key in place of the real one
            elf = os.path.join(tmp, "p.elf")
            with open(elf, "wb") as f:
                f.write(b"\x7fELF" + rel.MANIFEST_URL.encode() + b"\0" + (rel.SIGNED_TAG + "\n").encode() + b"\0" +
                        rel.VERSION.encode() + b"\0" + str(rel.BUILD).encode() + b"\0" + pub + b"x" * 100)
            out = os.path.join(tmp, "latest.json")
            pld = os.path.join(tmp, "pldmgr.json")
            with mock.patch.object(rel, "public_key", return_value=pub):
                mu.make(elf, "Neu: alles", key, out, pld)
                self.assertTrue(mu.check(out))
                with self.assertRaises(SystemExit):              # bytes count, not characters
                    mu.make(elf, "\U0001F600" * 200, key, out, pld)
            with open(out, encoding="utf-8") as f:
                m = json.load(f)
            self.assertEqual((m["version"], m["build"]), (rel.VERSION, rel.BUILD))
            self.assertTrue(m["url"].startswith(rel.DOWNLOAD_PREFIX + "v" + rel.VERSION + "/"))
            self.assertEqual(m["size"], os.path.getsize(elf))
            # the Payload Manager entry names the same ELF
            self.assertTrue(mu.check_pldmgr(m, pld))
            with open(pld, encoding="utf-8") as f:
                p = json.load(f)["payloads"][0]
            self.assertEqual(p["filename"], rel.ASSET % rel.VERSION)
            self.assertEqual(p["checksum"], m["sha256"])


class PayloadManager(unittest.TestCase):
    def test_entry_fits_the_manager(self):
        m = {"version": "9.9.9", "sha256": "ab" * 32,
             "url": rel.DOWNLOAD_PREFIX + "v9.9.9/" + rel.ASSET % "9.9.9"}
        p = mu.pldmgr_entry(m, "2026-01-02")["payloads"][0]
        self.assertRegex(p["id"], r"^[a-z0-9._-]+$")                 # what the source's build_source.py takes
        self.assertRegex(p["filename"], r"^[A-Za-z0-9._-]+\.elf$")  # a safe file name for the manager
        self.assertEqual((p["version"], p["last_update"]), ("v9.9.9", "2026-01-02"))
        self.assertLess(len(p["description"].encode("utf-8")), 512)
        self.assertIn("ZhiThemes by Zhi", p["description"])          # NOTICE: credit the original

    def test_repository_entry_matches_latest_json(self):
        with open(mu.LATEST, encoding="utf-8") as f:
            self.assertTrue(mu.check_pldmgr(json.load(f), mu.PLDMGR))


if __name__ == "__main__":
    unittest.main()
