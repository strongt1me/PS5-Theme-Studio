"""build/apply_creator_patches.py on the ZhiThemes source itself: every edit finds its place, and a second run changes
nothing. The source is not in this repository (README, "Building the payload"); without it the test is skipped."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATCHER = os.path.join(ROOT, "build", "apply_creator_patches.py")


def upstream():
    """The source build_elf.sh takes: ZT_UPSTREAM (environment, then build/local.env), then upstream/."""
    places = [os.environ.get("ZT_UPSTREAM", "")]
    try:
        with open(os.path.join(ROOT, "build", "local.env"), encoding="utf-8") as f:
            places += re.findall(r'(?m)^\s*(?:export\s+)?ZT_UPSTREAM=["\']?([^"\'\r\n]+)', f.read())
    except OSError:
        pass
    places.append(os.path.join(ROOT, "upstream", "ZhiThemes-0.1.1-alpha"))
    for p in places:
        if os.name == "nt":
            p = re.sub(r"^/mnt/([a-z])/", lambda m: m.group(1).upper() + ":/", p)
        if p and os.path.isdir(os.path.join(p, "src", "source")):
            return p
    return None


def tree_hash(root):
    h = hashlib.sha256()
    for folder, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                h.update(os.path.relpath(path, root).encode() + b"\0" + hashlib.sha256(f.read()).digest())
    return h.hexdigest()


@unittest.skipUnless(upstream(), "the ZhiThemes source is not on this PC")
class Patcher(unittest.TestCase):
    def run_patcher(self, tree):
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", PATCHER, tree], capture_output=True, text=True,
                           encoding="utf-8")
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-2000:])
        return r.stdout

    def test_every_edit_fits_and_a_second_run_changes_nothing(self):
        tmp = tempfile.mkdtemp(prefix="ztc-patch-")
        self.addCleanup(shutil.rmtree, tmp, True)
        shutil.copytree(os.path.join(upstream(), "src", "source"), os.path.join(tmp, "src", "source"))
        first = self.run_patcher(tmp)
        self.assertNotIn("already", first)
        done = tree_hash(tmp)
        second = self.run_patcher(tmp)
        self.assertNotRegex(second, r"(?m)^  (patched|written):")
        self.assertEqual(tree_hash(tmp), done)


if __name__ == "__main__":
    unittest.main()
