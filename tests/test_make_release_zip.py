"""tools/make_release_zip.py: the release ZIP carries a checked Python for Windows."""
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_release_zip as mrz  # noqa: E402

PREFIX = "PS5-Theme-Studio-9.9.9/"


def zip_bytes(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


class ReleaseZip(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ztc-relzip-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.package = zip_bytes({"python.exe": b"MZ fake", "python314._pth": b"python314.zip\n.\n",
                                  "LICENSE.txt": b"PSF"})
        self.archive = zip_bytes({PREFIX + n: b"x" for n in mrz.REQUIRED})

    def test_python_goes_next_to_the_launcher(self):
        out = os.path.join(self.tmp, "r.zip")
        mrz.build(self.archive, self.package, PREFIX, out)
        with zipfile.ZipFile(out) as z:
            names = set(z.namelist())
            for n in mrz.REQUIRED:
                self.assertIn(PREFIX + n, names)
            for n in ("python.exe", "python314._pth", "LICENSE.txt", "README.txt"):
                self.assertIn(PREFIX + "python/" + n, names)
            self.assertEqual(z.read(PREFIX + "python/python.exe"), b"MZ fake")
            note = z.read(PREFIX + "python/README.txt").decode("ascii")
            self.assertIn(mrz.PY_SHA256, note)
            self.assertIn(mrz.PY_URL, note)

    def test_archive_without_a_needed_file_is_refused(self):
        for gone in ("Start-Studio.bat", "studio/data/fields.json"):
            files = {PREFIX + n: b"x" for n in mrz.REQUIRED if n != gone}
            with self.assertRaises(SystemExit):
                mrz.build(zip_bytes(files), self.package, PREFIX, os.path.join(self.tmp, "r.zip"))
            self.assertEqual(os.listdir(self.tmp), [], "no half ZIP is left behind")

    def test_a_failed_build_leaves_the_zip_from_before(self):
        out = os.path.join(self.tmp, "r.zip")
        mrz.build(self.archive, self.package, PREFIX, out)
        with open(out, "rb") as f:
            before = f.read()
        with self.assertRaises(SystemExit):
            mrz.build(zip_bytes({PREFIX + "Start-Studio.bat": b"x"}), self.package, PREFIX, out)
        with open(out, "rb") as f:
            self.assertEqual(f.read(), before)

    @unittest.skipUnless(os.path.isdir(os.path.join(ROOT, ".git")), "needs the Git checkout")
    def test_no_ignored_file_the_studio_has_here(self):
        self.assertEqual(mrz.ignored_files(mrz.REQUIRED_DIRS), [])

    @unittest.skipUnless(os.path.isdir(os.path.join(ROOT, ".git")), "needs the Git checkout")
    def test_git_tracks_what_the_studio_needs(self):
        # .gitignore once hid studio/data/fields.json: every release ZIP up to 1.0.2 lacked it
        r = subprocess.run(["git", "-C", ROOT, "ls-files", "--"] + mrz.REQUIRED, capture_output=True, text=True)
        self.assertEqual(sorted(r.stdout.split()), sorted(mrz.REQUIRED))

    @unittest.skipUnless(os.path.isdir(os.path.join(ROOT, ".git")), "needs the Git checkout")
    def test_build_checks_every_tracked_file_under_required_dirs(self):
        # every file Git tracks under REQUIRED_DIRS at HEAD must end up in the ZIP: an archive
        # built only from REQUIRED (missing e.g. a css/js/particle file HEAD does track) is refused
        tracked = mrz.tracked_files("HEAD", mrz.REQUIRED_DIRS)
        self.assertGreater(len(tracked), len(mrz.REQUIRED))  # real repo has far more than the 10 named files
        files = {PREFIX + n: b"x" for n in mrz.REQUIRED}
        files.update({PREFIX + n: b"x" for n in tracked[:-1]})  # one tracked file missing on purpose
        with self.assertRaises(SystemExit):
            mrz.build(zip_bytes(files), self.package, PREFIX, os.path.join(self.tmp, "r.zip"), ref="HEAD")
        files.update({PREFIX + n: b"x" for n in tracked})  # now complete: must pass
        mrz.build(zip_bytes(files), self.package, PREFIX, os.path.join(self.tmp, "r.zip"), ref="HEAD")

    def test_package_with_another_checksum_is_refused(self):
        with open(os.path.join(self.tmp, mrz.PY_FILE), "wb") as f:
            f.write(self.package)
        with self.assertRaises(SystemExit):
            mrz.python_package(cache=self.tmp)  # the real SHA-256 does not fit this stand-in
        good = hashlib.sha256(self.package).hexdigest()
        self.assertEqual(mrz.python_package(cache=self.tmp, expected=good), self.package)

    def test_missing_package_needs_download(self):
        with self.assertRaises(SystemExit):
            mrz.python_package(cache=self.tmp)

    def test_pinned_python(self):
        self.assertRegex(mrz.PY_SHA256, r"^[0-9a-f]{64}$")
        self.assertTrue(mrz.PY_URL.startswith("https://www.python.org/ftp/python/%s/" % mrz.PY_VERSION))
        self.assertTrue(mrz.PY_FILE.endswith("-embed-amd64.zip"))


class Launcher(unittest.TestCase):
    def test_launcher_prefers_the_bundled_python(self):
        with open(os.path.join(ROOT, "Start-Studio.bat"), encoding="ascii") as f:
            bat = f.read()
        self.assertLess(bat.index("python\\python.exe"), bat.index("py -3"))
        self.assertIn("--open", bat)                       # the server opens the window once it listens
        self.assertIn('if not exist "app\\server.py" goto :nozip', bat)
        # a folder on the network: pushd gives it a drive letter, every way out gives it back
        self.assertIn('pushd "%~dp0"', bat)
        self.assertEqual(bat.count("exit /b"), bat.count("popd"))

    @unittest.skipUnless(os.name == "nt", "a Windows start file")
    def test_launcher_passes_on_how_the_studio_ended(self):
        with tempfile.TemporaryDirectory(prefix="ztc bat & ") as tmp:
            os.makedirs(os.path.join(tmp, "app"))
            shutil.copyfile(os.path.join(ROOT, "Start-Studio.bat"), os.path.join(tmp, "Start-Studio.bat"))
            for want in (0, 3):
                with open(os.path.join(tmp, "app", "server.py"), "w") as f:
                    f.write("import os, sys\nsys.exit(%d if os.path.isfile('Start-Studio.bat') else 9)\n" % want)
                r = subprocess.run([os.path.join(tmp, "Start-Studio.bat")], stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
                self.assertEqual(r.returncode, want, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
