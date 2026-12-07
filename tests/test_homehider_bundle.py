"""build/homehider_bundle.py: Home Hider goes into the payload only as the pinned, unchanged release file."""
import hashlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
import homehider_bundle as hb  # noqa: E402
import creator_notify_texts as nt  # noqa: E402


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class Bundle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ztc-hh-")
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)

    def test_pinned_release(self):
        for sha in (hb.ELF_SHA256, hb.SOURCE_SHA256):
            self.assertRegex(sha, r"^[0-9a-f]{64}$")
        self.assertEqual(hb.DOWNLOAD, "https://github.com/Euphoric-Dev/HomeHider/releases/download/%s/" % hb.TAG)
        self.assertIn(hb.VERSION, hb.SOURCE_NAME)
        self.assertEqual(hb.PORT, 8090)

    def test_another_file_is_refused(self):
        fake = os.path.join(self.tmp, "HomeHider.elf")
        with open(fake, "wb") as f:
            f.write(b"\x7fELF" + b"\0" * 60)
        self.assertIn("is not Home Hider", hb.check_elf(fake))
        with open(fake, "wb") as f:
            f.write(b"MZ not an ELF")
        self.assertIn("not an ELF", hb.check_elf(fake))
        self.assertIn("is missing", hb.check_elf(os.path.join(self.tmp, "none.elf")))
        with self.assertRaises(SystemExit):
            hb.write_header(fake, os.path.join(self.tmp, "out", "zt_homehider_elf.hpp"))

    def test_header_embeds_the_copy(self):
        text = hb.header_text('/w/src "x"/zt_homehider.elf')
        for part in ('#define ZT_HH_VERSION "%s"' % hb.VERSION, '#define ZT_HH_SHA256 "%s"' % hb.ELF_SHA256,
                     "#define ZT_HH_SIZE %du" % hb.ELF_SIZE, "#define ZT_HH_PORT 8090",
                     'extern "C" const unsigned char zt_hh_elf[];', "zt_hh_elf_end:", "Euphoric-Dev (GPL-3.0)"):
            self.assertIn(part, text)
        # a quote in the path stays inside the assembler string, inside the C string
        self.assertIn(r'.incbin \"/w/src \\\"x\\\"/zt_homehider.elf\"', text)

    @unittest.skipUnless(os.path.isfile(os.path.join(hb.CACHE, hb.ELF_NAME)), "Home Hider not fetched on this PC")
    def test_the_cached_release_fits(self):
        elf = os.path.join(hb.CACHE, hb.ELF_NAME)
        self.assertIsNone(hb.check_elf(elf))
        self.assertEqual(os.path.getsize(elf), hb.ELF_SIZE)
        out = os.path.join(self.tmp, "src", "zt_homehider_elf.hpp")
        hb.write_header(elf, out)
        with open(os.path.join(self.tmp, "src", hb.COPY_NAME), "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), hb.ELF_SHA256)

    def test_the_source_zip_is_checked(self):
        self.assertIn("is missing", hb.check_source(self.tmp))
        with open(os.path.join(self.tmp, hb.SOURCE_NAME), "wb") as f:
            f.write(b"PK another zip")
        self.assertIn("is not the source", hb.check_source(self.tmp))
        with mock.patch.object(hb, "SOURCE_SHA256", hashlib.sha256(b"PK another zip").hexdigest()):
            self.assertIsNone(hb.check_source(self.tmp))
        with open(os.path.join(ROOT, "build", "build_elf.sh"), encoding="utf-8") as f:
            self.assertIn('homehider_bundle.py" check-source', f.read())

    def test_fetch_keeps_only_the_pinned_files(self):
        elf, src = b"\x7fELF home hider", b"PK source"
        pins = {"ELF_SHA256": hashlib.sha256(elf).hexdigest(), "SOURCE_SHA256": hashlib.sha256(src).hexdigest()}
        served = {hb.DOWNLOAD + hb.ELF_NAME: elf, hb.DOWNLOAD + hb.SOURCE_NAME: src}
        opener = lambda url, timeout: FakeResponse(served[url])  # noqa: E731
        with mock.patch.multiple(hb, **pins):
            hb.fetch(cache=self.tmp, opener=opener)
            with open(os.path.join(self.tmp, hb.ELF_NAME), "rb") as f:
                self.assertEqual(f.read(), elf)
            served[hb.DOWNLOAD + hb.ELF_NAME] = b"\x7fELF something else"
            os.remove(os.path.join(self.tmp, hb.ELF_NAME))
            with self.assertRaises(SystemExit):
                hb.fetch(cache=self.tmp, opener=opener)
            self.assertFalse(os.path.exists(os.path.join(self.tmp, hb.ELF_NAME)))


class Patches(unittest.TestCase):
    """apply_creator_patches.py, patch 11 (the build runs it on the ZhiThemes sources)."""

    def setUp(self):
        with open(os.path.join(ROOT, "build", "apply_creator_patches.py"), encoding="utf-8") as f:
            self.src = f.read()

    def test_payload_starts_home_hider_after_the_theme(self):
        self.assertIn('#include "zt_homehider_elf.hpp"', self.src)
        self.assertIn('zt_hh_start("start");', self.src)
        self.assertLess(self.src.index('zt_hh_start("start");'),
                        self.src.index("/* ShellUI restarts (rest mode, crashes): inject again into the new one."
                                       "',\n          done=b'  zt_hh_start"))

    def test_another_app_on_the_port_is_not_taken_for_home_hider(self):
        # Home Hider asks whatever holds port 8090 to quit when it starts: only its own status counts
        self.assertEqual(self.src.count('strstr(buf, "HOMEHIDER-ELF-VERSION=")'), 2)
        self.assertEqual(self.src.count('if (there == 2) {'), 2)  # payload start and Tools > on
        self.assertIn('return "Home Hider is not running";', self.src)  # Tools > open checks again
        # an autoloaded Home Hider gets a moment at the start before a second one is sent
        self.assertIn('there == 0 && i < 3 && strcmp(why, "start") == 0', self.src)
        self.assertNotIn("const bool up = connect(", self.src)
        # an unclear port (the check failed) is not taken as free; no SIGPIPE when the loader breaks off
        self.assertIn("if (there != 0) {", self.src)
        self.assertIn("send(fd, zt_hh_elf + at, size - at, MSG_NOSIGNAL)", self.src)
        self.assertEqual(self.src.count("poll(&p, 1, "), 2)  # connects with a time limit

    def test_home_hider_settings_are_written_only_when_there_are_none(self):
        self.assertIn('write_text(file, "open_browser=2\\n")', self.src)
        self.assertIn("if (stat(file.c_str(), &st) == 0)\n    return;", self.src)

    def test_every_new_notification_is_translated(self):
        for en in ("ZhiThemes: Home Hider could not be started (no ELF loader on port 9021).",
                   "ZhiThemes: Home Hider was not started: another app uses its port 8090. "
                   "Its start can be turned off under Options > PS5 Theme Studio > Tools."):
            self.assertTrue(nt.translate(en, 4)[1], en)
        for en in ("Home Hider starts with PS5 Theme Studio again.", "Home Hider is on: it starts in a few seconds.",
                   "Home Hider no longer starts with PS5 Theme Studio. It keeps running until the PS5 restarts.",
                   "Home Hider no longer starts with PS5 Theme Studio.", "cannot write to the ZhiThemes folder",
                   "Home Hider is on, but it cannot start: another app uses its port 8090.",
                   "Home Hider is not running"):
            self.assertNotEqual(nt.prefixed(en, 4), "PS5 Theme Studio: " + en, en)


if __name__ == "__main__":
    unittest.main()
