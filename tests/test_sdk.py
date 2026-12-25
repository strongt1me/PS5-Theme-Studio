"""build/make_sdk.sh and the rebuild check on GitHub: the same SDK in both, and the script refuses anything else.
Building the file needs clang-22 and the SDK's source; GitHub does that with every release (rebuild.yml)."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "build", "make_sdk.sh")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class Sdk(unittest.TestCase):
    def test_one_commit_everywhere(self):
        commit = re.search(r"^SDK_COMMIT=([0-9a-f]{40})$", read("build", "make_sdk.sh"), re.M).group(1)
        flow = read(".github", "workflows", "rebuild.yml")
        self.assertEqual(re.findall(r"repository: ps5-payload-dev/sdk\s+ref: ([0-9a-f]{40})\n", flow), [commit])
        self.assertIn(commit[:7], read("README.md"))

    def test_firmware_in_readme_and_guides(self):
        """the newest firmware of the SDK is the one the README and the guides name"""
        fw = re.search(r"case 0x(\d\d)(\d\d)0000:", read("build", "make_sdk.sh"))
        fw = "%s.%s" % fw.groups()
        self.assertIn("| **1.00 \u2013 %s** |" % fw, read("README.md"))
        self.assertIn("| **1.00 \u2013 %s** |" % fw, read("README.de.md"))
        for lang in ("de", "en", "es", "fr", "it"):
            for page in ("faq.html", "manual.html", "quickstart.html"):
                self.assertIn(fw, read("docs", "manual", lang, page), (lang, page))

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash") and shutil.which("sha256sum"), "needs a Unix shell")
    def test_refuses_another_sdk(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run(["bash", SCRIPT, "--sdk", d, "--source", d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("no PS5 payload SDK in", r.stderr)
            lib = os.path.join(d, "target", "lib")
            os.makedirs(lib)
            crt = os.path.join(lib, "crt1.o")
            with open(crt, "wb") as f:
                f.write(b"another crt")
            r = subprocess.run(["bash", SCRIPT, "--sdk", d, "--source", d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("is not the ready-made SDK v0.52", r.stderr)
            with open(crt, "rb") as f:
                self.assertEqual(f.read(), b"another crt")


if __name__ == "__main__":
    unittest.main()
