"""tools/release.py: one version everywhere, bump, changelogs, release page and checksums."""
import datetime
import os
import re
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "build"))
import release  # noqa: E402
import studio_release as rel  # noqa: E402


class OneVersion(unittest.TestCase):
    def test_every_place_names_the_version_of_studio_release(self):
        self.assertEqual(release.version_problems(), [])

    def test_build_epoch_is_a_time(self):
        self.assertIsInstance(rel.BUILD_EPOCH, int)
        # after the first release with a fixed build time (1.0.8, 2026-12-18) and not in the future of a year
        self.assertGreaterEqual(rel.BUILD_EPOCH, 1797580325)
        self.assertLess(rel.BUILD_EPOCH, 4102444800)


class Bump(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        files = {f for f, _ in release.VERSION_PLACES} | {f for f, _ in release.CHANGELOGS.values()}
        for f in files:
            dst = release.path(f, self.root)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(release.path(f), dst)

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_bump_writes_every_place(self):
        release.set_version("9.8.7", 4321, 1800000000, root=self.root)
        self.assertEqual(release.version_problems("9.8.7", root=self.root), [])
        text = release.read(release.path("build/studio_release.py", self.root))
        self.assertIn("\nBUILD = 4321\n", text)
        self.assertIn("\nBUILD_EPOCH = 1800000000\n", text)
        # nothing else of the files changed, also not a version in the text ("from version 1.0.9 on")
        def rest(f, root=release.ROOT):
            text = release.read(release.path(f, root))
            for g, pat in release.VERSION_PLACES:
                if g == f:
                    text = re.sub(pat, lambda m: m.group().replace(m.group("v"), "X"), text, flags=re.M)
            return re.sub(r"(?m)^(BUILD|BUILD_EPOCH) = \d+", r"\1 = N", text) if f == "build/studio_release.py" else text
        for f in {f for f, _ in release.VERSION_PLACES}:
            self.assertEqual(rest(f), rest(f, self.root), f)

    def test_a_place_that_is_gone_is_found(self):
        p = release.path("studio/brand.json", self.root)
        release.write(p, release.read(p).replace('"version"', '"versio"'))
        self.assertTrue(any("studio/brand.json" in x for x in release.version_problems(root=self.root)))


class Changelog(unittest.TestCase):
    EN = "# Changelog\n\n## Unreleased\n\n- **Studio:** a fix.\n\n## 1.0.8 – 2026-12-18\n\nOld.\n"
    DE = "# Änderungen\r\n\r\n## Noch nicht veröffentlicht\r\n\r\n- **Studio:** Eine Korrektur.\r\n\r\n## 1.0.8 – 18.12.2026\r\n"

    def test_unreleased_becomes_the_entry(self):
        day = datetime.date(2027, 1, 2)
        en = release.release_changelog(self.EN, "en", "1.0.9", "1.0.8", day, "One fix.")
        self.assertIn("## 1.0.9 – 2027-01-02\n\nOne fix.\n\n- **Studio:** a fix.\n\n"
                      "Consoles running 1.0.0 to 1.0.8 find this update", en)
        self.assertIn("Download: [version 1.0.9](https://github.com/%s/releases/tag/v1.0.9)\n\n## 1.0.8" % rel.REPO, en)
        self.assertNotIn("## Unreleased", en)
        de = release.release_changelog(self.DE, "de", "1.0.9", "1.0.8", day)
        self.assertIn("## 1.0.9 – 02.01.2027\r\n\r\n- **Studio:** Eine Korrektur.\r\n\r\nKonsolen mit 1.0.0 bis 1.0.8", de)
        self.assertNotIn("\n\n", de.replace("\r\n", ""))  # its line ends stay CRLF

    def test_mixed_line_ends(self):
        # a CRLF checkout with a few lines an editor wrote with LF: the file stays CRLF throughout
        text = self.EN.replace("\n", "\r\n").replace("## Unreleased\r\n\r\n- **Studio:** a fix.\r\n",
                                                      "## Unreleased\n\n- **Studio:** a fix.\n")
        out = release.release_changelog(text, "en", "1.0.9", "1.0.8", datetime.date(2027, 1, 2))
        self.assertIn("## 1.0.9 – 2027-01-02\r\n\r\n- **Studio:** a fix.\r\n", out)
        self.assertNotIn("\n", out.replace("\r\n", ""))

    def test_nothing_to_release(self):
        with self.assertRaises(SystemExit):
            release.release_changelog("# Changelog\n\n## Unreleased\n\n## 1.0.8 – x\n", "en", "1.0.9", "1.0.8",
                                      datetime.date.today())
        with self.assertRaises(SystemExit):
            release.release_changelog("# Changelog\n\n## 1.0.8 – x\n", "en", "1.0.9", "1.0.8", datetime.date.today())

    def test_entry_parts(self):
        summary, items, after = release.changelog_entry("en", "1.0.7")
        self.assertTrue(summary.startswith("A security fix"))
        self.assertTrue(items.startswith("- **Security:**"))
        self.assertTrue(after.startswith("Consoles running 1.0.0 to 1.0.6"))
        self.assertNotIn("Download:", after)


class ReleasePage(unittest.TestCase):
    def test_page_of_the_current_version(self):
        notes = release.release_notes()
        v = rel.VERSION
        self.assertTrue(notes.startswith("## PS5 Theme Studio %s\n" % v))
        self.assertEqual(notes.count("<details>"), 1)
        self.assertIn("</details>", notes)
        self.assertIn("`%s`" % (rel.ASSET % v), notes)
        # every guide of every language, in both parts
        import json
        meta = json.loads(release.read(release.path("docs/manual/manual.json")))
        for d in meta["docs"]:
            for lang in meta["languages"]:
                link = "releases/download/v%s/PS5-Theme-Studio-%s-%s.pdf" % (v, v, d[lang]["file"])
                self.assertEqual(notes.count(link), 2, link)
        self.assertNotIn("Download: [", notes)
        self.assertNotIn("{", notes.replace("{{", ""))


class Sums(unittest.TestCase):
    def test_linux_format_sorted(self):
        d = tempfile.mkdtemp()
        try:
            for name, data in (("b.zip", b"b"), ("A.elf", b"a")):
                with open(os.path.join(d, name), "wb") as f:
                    f.write(data)
            text = release.sums_text([os.path.join(d, "b.zip"), os.path.join(d, "A.elf")])
        finally:
            shutil.rmtree(d)
        self.assertEqual(text, "ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb  A.elf\n"
                               "3e23e8160039594a33894f6564e1b1348bbd7a0088d42c4acb73eeaed59c009d  b.zip\n")


@unittest.skipUnless(shutil.which("openssl"), "needs the openssl command")
class SignedSums(unittest.TestCase):
    """stage signs SHA256SUMS.txt with the update key; publish and tools/verify_release.py check it"""

    def setUp(self):
        import make_update as mu
        import verify_release
        self.mu, self.vr = mu, verify_release
        self.tmp = tempfile.mkdtemp()
        self.key = os.path.join(self.tmp, "test-key.pem")
        mu.openssl("genpkey", "-algorithm", "ed25519", "-out", self.key)
        self.pub = mu.public_of(self.key)
        self.out = os.path.join(self.tmp, "upload")
        os.makedirs(self.out)
        for name, data in (("PS5-Theme-Studio-9.9.9.zip", b"zip"), ("PS5-Theme-Studio-9.9.9.elf", b"elf")):
            with open(os.path.join(self.out, name), "wb") as f:
                f.write(data)
        release.write(os.path.join(self.out, release.SUMS), release.sums_text(
            [os.path.join(self.out, n) for n in sorted(os.listdir(self.out))]))
        self.real = rel.public_key
        rel.public_key = lambda build_dir: self.pub

    def tearDown(self):
        rel.public_key = self.real
        shutil.rmtree(self.tmp)

    def test_sign_check_and_verify(self):
        release.sign_sums(self.out, self.key)
        self.assertEqual(os.path.getsize(os.path.join(self.out, release.SIG)), 64)
        self.assertTrue(release.sums_signed(self.out))
        files = release.verify_staged(self.out)
        self.assertEqual([os.path.basename(f) for f in files][-2:], [release.SUMS, release.SIG])
        problems, lines = self.vr.check(self.out, self.pub)
        self.assertEqual(problems, [])
        self.assertEqual(sum("OK" in x for x in lines), 3)
        # a file that is not here is only mentioned
        os.remove(os.path.join(self.out, "PS5-Theme-Studio-9.9.9.zip"))
        problems, lines = self.vr.check(self.out, self.pub)
        self.assertEqual(problems, [])
        self.assertTrue(any(x.startswith("not here") for x in lines))
        # a changed download
        with open(os.path.join(self.out, "PS5-Theme-Studio-9.9.9.elf"), "ab") as f:
            f.write(b"!")
        problems, _ = self.vr.check(self.out, self.pub)
        self.assertEqual(len(problems), 1)
        self.assertIn("checksum differs", problems[0])

    def test_a_changed_list_or_another_key_fails(self):
        release.sign_sums(self.out, self.key)
        with open(os.path.join(self.out, release.SUMS), "a", encoding="utf-8", newline="") as f:
            f.write("0" * 64 + "  evil.elf\n")
        self.assertFalse(release.sums_signed(self.out))
        problems, _ = self.vr.check(self.out, self.pub)
        self.assertIn("signature", problems[0])
        other = os.path.join(self.tmp, "other.pem")
        self.mu.openssl("genpkey", "-algorithm", "ed25519", "-out", other)
        with self.assertRaises(SystemExit):
            release.sign_sums(self.out, other)  # not the key of build/update_public_key.txt

    def test_no_signature(self):
        self.assertFalse(release.sums_signed(self.out))
        with self.assertRaises(SystemExit):
            release.verify_staged(self.out)
        problems, _ = self.vr.check(self.out, self.pub)
        self.assertIn(release.SIG, problems[0])


@unittest.skipUnless(shutil.which("openssl"), "needs the openssl command")
class PublicKeyFiles(unittest.TestCase):
    def test_pem_is_the_same_key(self):
        import make_update as mu
        with open(os.path.join(ROOT, "build", "update_public_key.pem"), "rb") as f:
            der = mu.openssl("pkey", "-pubin", "-outform", "DER", data=f.read())
        self.assertEqual(der, mu.ED25519_DER + rel.public_key(os.path.join(ROOT, "build")))


if __name__ == "__main__":
    unittest.main()
