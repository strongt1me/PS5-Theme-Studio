"""build/homescreen_bundle.py: Home Screen Manager goes into the payload as PS5 Theme Studio builds it from the
pinned source (only the fonts with a free license), LiveShell as it builds it from ZiZc3's pinned, unchanged source."""
import hashlib
import io
import os
import re
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
import homescreen_bundle as hb  # noqa: E402
import creator_notify_texts as nt  # noqa: E402

LIVESHELL = b"\x7fELF liveshell"
LS_SOURCE = {"LICENSE": b"GPL-3.0\n", "README.md": b"LiveShell\n", "assets/icon0.png": b"\x89PNG", "src/CMakeLists.txt": b"project(liveshell)\n",
             "src/liveshell_page.html": b"<div><b>LiveShell Engine v%s</b>By ZiZc3</div>\n" % hb.LS_VERSION.encode(), "tools/build.sh": b"#!/bin/sh\n"}
EMBED = ('import sys\nFONTS = [\n' + "".join('    ("%s", "%s"),\n' % (f, f.title()) for f in hb.KEEP_FONTS + hb.DROP_FONTS)
         + ']\nopen(sys.argv[1], "w").write("/* %d fonts */\\n" % len(FONTS))\n')


def tree():
    """A small source tree with the parts prepare() touches."""
    files = {"Makefile": b"all:\n", "src/main.c": b"int main(void) { return 0; }\n", "src/fonts_data.h": b"/* 10 fonts */\n",
             "tools/embed_fonts.py": EMBED.encode(), "third_party/fonts/NOTICE.txt": b"ten fonts\n",
             "web/index.html": b"<p>the menu</p>\n", "web/lang/de.json": b"{}\n", "src/lang_data.h": b"/* languages */\n",
             "assets/icon0.png": b"\x89PNG", "assets/banner.png": b"\x89PNG", "assets/screenshot001.png": b"\x89PNG",
             hb.FONT_COLLECTION: b"PK more than 100 fonts"}
    for font in hb.KEEP_FONTS + hb.DROP_FONTS:
        files["third_party/fonts/%s.ttf" % font] = b"font " + font.encode()
    return files


class Bundle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ztc-hsm-")
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)
        patcher = mock.patch.object(hb, "LS_SHA256", hashlib.sha256(LIVESHELL).hexdigest())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_pins(self):
        with open(os.path.join(ROOT, "build", "homescreen_bundle.py"), encoding="utf-8") as f:
            src = f.read()
        for name in ("ELF_SHA256", "SOURCE_TREE_SHA256", "LS_SHA256"):
            self.assertRegex(src, r'(?m)^%s = "[0-9a-f]{64}"$' % name)
        self.assertRegex(hb.COMMIT, r"^[0-9a-f]{40}$")
        self.assertRegex(hb.LS_COMMIT, r"^[0-9a-f]{40}$")
        for name in ("NOTICE", "MODIFICATIONS.md"):         # they name the source of what the payload carries
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                text = f.read()
            self.assertIn("LiveShell %s" % hb.LS_VERSION, text)
            self.assertIn(hb.LS_COMMIT[:12], text)
        self.assertEqual((hb.PORT, hb.OLD_PORT, hb.LS_PORT), (9797, 8090, 9050))
        self.assertIn(hb.VERSION, hb.SOURCE_NAME)
        self.assertEqual(len(set(hb.KEEP_FONTS) | set(hb.DROP_FONTS)), 10)
        self.assertEqual(set(hb.KEEP_FONTS), {"black-ops-one", "shojumaru", "firecat"})

    def test_only_the_free_fonts_stay(self):
        before = tree()
        after = hb.prepare(before, LS_SOURCE)
        self.assertEqual(sorted(n for n in after if n.endswith(".ttf")),
                         sorted("third_party/fonts/%s.ttf" % f for f in hb.KEEP_FONTS))
        script = after["tools/embed_fonts.py"].decode()
        for font in hb.DROP_FONTS:
            self.assertNotIn(font, script)
        for font in hb.KEEP_FONTS:
            self.assertIn('("%s",' % font, script)
        self.assertEqual(after["src/fonts_data.h"], b"/* 3 fonts */\n")      # generated again, line ends of Linux
        self.assertIn(b"Black Ops One", after["third_party/fonts/NOTICE.txt"])
        changes = after["STUDIO-CHANGES.md"].decode()
        for part in (hb.COMMIT, hb.CHANGED, hb.PATCHED, hb.ADDED, "Seven of the ten", hb.FONT_COLLECTION, "GPL-3.0"):
            self.assertIn(part, changes)
        # nothing else is touched, and the tree given stays as it was
        same = [n for n in before if n in after and before[n] == after[n]]
        self.assertEqual(sorted(same), sorted(["Makefile", "src/main.c", "web/index.html", "web/lang/de.json", "src/lang_data.h", "assets/icon0.png"]
                                              + ["third_party/fonts/%s.ttf" % f for f in hb.KEEP_FONTS]))
        self.assertEqual(sorted(set(after) - set(before)), sorted(["STUDIO-CHANGES.md"] + [hb.LS_TREE + n for n in LS_SOURCE]))
        # what is not part of the program stays behind: the font collection and the pictures of the README
        self.assertEqual(sorted(set(before) - set(after)), sorted([hb.FONT_COLLECTION, "assets/banner.png", "assets/screenshot001.png"]
                                                                   + ["third_party/fonts/%s.ttf" % f for f in hb.DROP_FONTS]))
        self.assertEqual(before, tree())

    def test_a_patch_fits_line_by_line_or_not_at_all(self):
        before = {"a.c": b"one\ntwo\nthree\nfour\nfive\n", "b.c": b"x\n"}
        patch = (b"From 1 Mon Sep 17 00:00:00 2001\nSubject: [PATCH] text\n---\n a.c | 4 +++-\n\ndiff --git a/a.c b/a.c\nindex 1..2 100644\n"
                 b"--- a/a.c\n+++ b/a.c\n@@ -1,3 +1,4 @@ int main\n one\n-two\n+TWO\n+more\n three\n@@ -5 +6,2 @@\n five\n+six\n"
                 b"diff --git a/new/c.c b/new/c.c\nnew file mode 100644\n--- /dev/null\n+++ b/new/c.c\n@@ -0,0 +1,2 @@\n+int c;\n+\n-- \n2.50\n\n")
        after = hb.apply_patch(before, patch)
        self.assertEqual(after, {"a.c": b"one\nTWO\nmore\nthree\nfour\nfive\nsix\n", "b.c": b"x\n", "new/c.c": b"int c;\n\n"})
        self.assertEqual(before["a.c"], b"one\ntwo\nthree\nfour\nfive\n")         # the tree given stays as it was
        self.assertEqual(hb.apply_patch(before, patch.replace(b"\n", b"\r\n")), after)  # a checkout with the line ends of Windows
        for files, text in ((dict(before, **{"a.c": b"one\n2\nthree\nfour\nfive\n"}), patch),          # another line there
                            (dict(before, **{"a.c": b"zero\n" + before["a.c"]}), patch),               # moved by one line
                            (dict(before, **{"a.c": before["a.c"][:-1]}), patch), ({"b.c": b"x\n"}, patch),
                            (after, patch), (dict(before, **{"new/c.c": b""}), patch), (before, b"no patch\n"),
                            (before, patch[:patch.index(b" three")]), (before, patch.replace(b"@@ -5 +6,2 @@", b"@@ -5 +7,2 @@")),
                            (before, patch + b"diff --git a/b.c b/d.c\nrename from b.c\nrename to d.c\n")):
            with self.assertRaises(SystemExit) as stop:
                hb.apply_patch(files, text, "the test patch")
            self.assertIn("the test patch does not fit the source", str(stop.exception))

    def test_the_fixes_are_named_wherever_the_source_is_described(self):
        there = sorted(n for n in os.listdir(hb.PATCH_DIR) if n.endswith(".patch"))
        self.assertEqual(there, sorted(hb.PATCHES + hb.ADDITIONS))          # none left over, none missing
        for name in hb.PATCHES + hb.ADDITIONS:
            with open(os.path.join(hb.PATCH_DIR, name), "rb") as f:
                patch = f.read()
            self.assertTrue(patch.startswith(b"From "), name)
        for name in hb.PATCHES:
            number = name.split("-")[0]
            self.assertIn("/pull/%s:" % number, hb.STUDIO_CHANGES)
            for doc in ("NOTICE", "MODIFICATIONS.md", "CREDITS.md", "README.md", "README.de.md"):
                with open(os.path.join(ROOT, doc), encoding="utf-8") as f:
                    self.assertRegex(f.read(), r"(?is)pull[ -]requests?.{0,200}\b%s\b" % number, doc)

    def test_the_studio_s_own_addition_is_named_too(self):
        """the start-up sounds are no pull request: they are described in words wherever the source is"""
        self.assertEqual(hb.ADDITIONS, ("studio-boot-sound.patch", "studio-quiet-start.patch", "studio-shell-library.patch",
                                        "studio-own-page-only.patch"))
        with open(os.path.join(hb.PATCH_DIR, hb.ADDITIONS[0]), "rb") as f:
            patch = f.read()
        files = sorted(set(re.findall(rb"^\+\+\+ b/(\S+)$", patch, re.M)))
        self.assertEqual(files, [b"Makefile", b"src/atrac9.c", b"src/atrac9.h", b"src/main.c", b"src/sysboot.c", b"src/sysboot.h",
                                 b"tests/test_host.py"])
        for name in files:                                                   # every file it touches is listed for the reader
            self.assertIn("`%s`" % name.decode(), hb.STUDIO_CHANGES)
        self.assertIn(b"--- /dev/null\n+++ b/src/sysboot.c\n", patch)           # a part of its own, not a change to the music
        self.assertNotIn(b"web/", patch)                                      # no page, no text of the menu: nothing to translate there
        for part in ("sfx_coldboot.at9", "sfx_warmboot.at9", "experimental", "/api/bootsound"):
            self.assertIn(part, hb.STUDIO_CHANGES)
        program = patch.split(b"diff --git a/tests/test_host.py")[0]          # only two files are ever a target
        added = b"\n".join(line for line in program.split(b"\n") if line.startswith(b"+"))
        self.assertEqual(sorted(set(re.findall(rb'"(\w+\.at9)"', added))), [b"sfx_coldboot.at9", b"sfx_warmboot.at9"])
        for doc, word in (("NOTICE", "start-up sound"), ("MODIFICATIONS.md", "start-up sound"), ("CREDITS.md", "start-up sound"),
                          ("README.md", "start-up sound"), ("README.de.md", "Startton")):
            with open(os.path.join(ROOT, doc), encoding="utf-8") as f:
                self.assertIn(word, f.read(), doc)

    def test_the_shell_library_is_looked_up_and_no_longer_linked(self):
        with open(os.path.join(hb.PATCH_DIR, "studio-shell-library.patch"), "rb") as f:
            patch = f.read()
        part = hb.STUDIO_CHANGES[hb.STUDIO_CHANGES.index("## The shell's helper library"):hb.STUDIO_CHANGES.index("Nothing else was changed")]
        for name in sorted(set(re.findall(rb"^(?:--- a|\+\+\+ b)/(\S+)$", patch, re.M))):  # every file it touches is listed for the reader
            self.assertIn("`%s`" % name.decode(), part)
        self.assertIn(b"\n-PS5_LIBS += -L$(BUILD)/ps5 -lSceShellUIUtil\n", patch)     # a missing library would keep the whole program from starting
        self.assertIn(b"--- a/src/stubs/libSceShellUIUtil.c\n+++ /dev/null\n", patch)
        with open(os.path.join(ROOT, "MODIFICATIONS.md"), encoding="utf-8") as f:
            self.assertIn("studio-shell-library.patch", f.read())

    def test_every_change_goes_through_the_same_two_checks(self):
        """a web page open in any browser in the house must not change anything on the console"""
        with open(os.path.join(hb.PATCH_DIR, "studio-own-page-only.patch"), "rb") as f:
            patch = f.read()
        part = hb.STUDIO_CHANGES[hb.STUDIO_CHANGES.index("## Changes only from its own page"):hb.STUDIO_CHANGES.index("Nothing else was changed")]
        for name in sorted(set(re.findall(rb"^(?:--- a|\+\+\+ b)/(\S+)$", patch, re.M))):
            self.assertIn("`%s`" % name.decode(), part)
        listed = re.findall(rb'^\+    ("/api/.*),$', patch, re.M)
        paths = re.findall(rb'"(/api/[a-z_/]+)"', b" ".join(listed))
        self.assertEqual(len(paths), 12)
        with open(os.path.join(ROOT, "MODIFICATIONS.md"), encoding="utf-8") as f:
            self.assertIn("studio-own-page-only.patch", f.read())
        # no reading path of the source changes something before the two checks, and nothing but these is missing from them
        if not os.path.isfile(os.path.join(hb.CACHE, hb.UPSTREAM_TAR)):
            self.skipTest("the source of Home Screen Manager is not on this PC")
        main = hb.apply_patches(hb.read_tree(os.path.join(hb.CACHE, hb.UPSTREAM_TAR)))["src/main.c"].decode()
        body = main[main.index("static void handle_client(int fd)"):]
        early = body[:body.index("} else if (http_is_cross_origin(&r)) {")]
        self.assertLess(early.index("changes_early(p) && !post"), early.index('"/i18n.js"'))
        reading = set("""lang ping status folders folder folder_preview folder_icon usb_images usb_pic fonts fonts/usb fonts/file
            avatar avatar/picture avatar/pool_pic music bootsound redirect usb_audio_list usb_audio usb_thumb list diag log icon
            custom custom_bg folder_bg arrange tabs launch_status folders/job import/job bulk/job bulk/prefs bulk/bg/preview
            import/usb_files export update/status backup""".split())
        dispatch = early[early.index('"/i18n.js"'):]
        got = set(re.findall(r'strcmp\(p, "/api/([a-z_/]+)"\)', dispatch))
        self.assertEqual(got - reading, set(p.decode()[5:] for p in paths))

    def test_a_patch_can_delete_a_file(self):
        before = {"a.c": b"one\ntwo\n", "b.c": b"x\n"}
        patch = b"diff --git a/a.c b/a.c\ndeleted file mode 100644\n--- a/a.c\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-one\n-two\n"
        self.assertEqual(hb.apply_patch(before, patch), {"b.c": b"x\n"})
        for files, text in (({"a.c": b"one\n2\n", "b.c": b"x\n"}, patch), ({"b.c": b"x\n"}, patch),
                            (before, patch.replace(b"-1,2", b"-1").replace(b"-two\n", b""))):   # a line would be left
            with self.assertRaises(SystemExit) as stop:
                hb.apply_patch(files, text, "the test patch")
            self.assertIn("the test patch does not fit the source", str(stop.exception))

    def test_the_quiet_start_is_named_too(self):
        with open(os.path.join(hb.PATCH_DIR, "studio-quiet-start.patch"), "rb") as f:
            patch = f.read()
        files = sorted(set(re.findall(rb"^\+\+\+ b/(\S+)$", patch, re.M)))
        self.assertEqual(files, [b"src/main.c", b"tests/test_host.py"])
        part = hb.STUDIO_CHANGES[hb.STUDIO_CHANGES.index("## A start without the menu"):hb.STUDIO_CHANGES.index("Nothing else was changed")]
        for word in ("`src/main.c`", "`tests/test_host.py`", "`studio_start.txt`"):
            self.assertIn(word, part)
        for doc, word in (("NOTICE", "keeps its menu"), ("MODIFICATIONS.md", "studio-quiet-start.patch"), ("CREDITS.md", "without its menu"),
                          ("README.md", "without its menu"), ("README.de.md", "ohne Fenster")):
            with open(os.path.join(ROOT, doc), encoding="utf-8") as f:
                self.assertIn(word, f.read(), doc)

    def test_a_patched_page_goes_into_its_header(self):
        embed = b'import sys\nopen(sys.argv[2], "w").write("/* %s %s */\\n" % (sys.argv[3], open(sys.argv[1]).read().strip()))\n'
        files = {"tools/embed.py": embed, "web/index.html": b"menu\n", "web/folder.html": b"old\n",
                 "src/webui_html.h": b"/* as it was */\n", "src/folder_html.h": b"/* FOLDER_HTML old */\n"}
        folder = os.path.join(self.tmp, "patches")
        os.makedirs(folder)
        with open(os.path.join(folder, "1-x.patch"), "wb") as f:
            f.write(b"--- a/web/folder.html\n+++ b/web/folder.html\n@@ -1 +1 @@\n-old\n+new\n")
        with mock.patch.multiple(hb, PATCH_DIR=folder, PATCHES=("1-x.patch",), ADDITIONS=()):
            after = hb.apply_patches(files)
        self.assertEqual(after["src/folder_html.h"], b"/* FOLDER_HTML new */\n")
        self.assertEqual(after["src/webui_html.h"], b"/* as it was */\n")     # its page is the same

    def test_another_source_is_built_again(self):
        """an ELF from before a change to the source must not go into the payload under the old pin"""
        elf, built = b"\x7fELF home screen manager", []

        def make(args, cwd=None, stdout=None, stderr=None):
            built.append(args)
            with open(os.path.join(cwd, hb.ELF_NAME), "wb") as f:
                f.write(elf)
            return mock.Mock(returncode=0)
        files = dict({n: b"" for n in hb.GENERATED}, Makefile=b"all:\n")
        work = os.path.join(self.tmp, "work")
        for text, runs in ((b"1", 1), (b"1", 1), (b"2", 2)):
            tree_now = dict(files, **{"src/main.c": text})
            with mock.patch.multiple(hb, prepared=lambda cache: tree_now, SOURCE_TREE_SHA256=hb.tree_hash(tree_now),
                                     ELF_SHA256=hashlib.sha256(elf).hexdigest()), mock.patch.object(hb.subprocess, "run", make):
                hb.build(work, sdk=self.tmp)
            self.assertEqual(len(built), runs)

    def test_a_source_that_is_not_the_expected_one_is_refused(self):
        for change in (lambda f: f.pop("third_party/fonts/%s.ttf" % hb.DROP_FONTS[0]),
                       lambda f: f.update({"third_party/fonts/new-font.ttf": b"x"}),
                       lambda f: f.pop(hb.FONT_COLLECTION),                                  # moved to another place?
                       lambda f: f.update({"fonts/more.ZIP": b"PK"}), lambda f: f.update({"tools/x.elf": b"\x7fELF"}),
                       lambda f: f.update({hb.LS_TREE + "src/main.cpp": b"a LiveShell of its own again"}),
                       lambda f: f.update({"tools/embed_fonts.py": EMBED.replace('("%s",' % hb.DROP_FONTS[1], '("x",').encode()})):
            files = tree()
            change(files)
            with self.assertRaises(SystemExit):
                hb.prepare(files, LS_SOURCE)
        for name, data in (("src/liveshell_page.html", b"<b>LiveShell Engine v0.1</b>"), ("src/liveshell_page.html", b""),
                           ("src/CMakeLists.txt", None), ("LICENSE", None)):
            source = {n: d for n, d in dict(LS_SOURCE, **{name: data}).items() if d is not None}
            with self.assertRaises(SystemExit) as stop:
                hb.prepare(tree(), source)
            self.assertIn("not the source of LiveShell", str(stop.exception))

    def test_the_source_of_liveshell_is_the_one_that_is_built(self):
        """LiveShell's own tree goes next to Home Screen Manager's"""
        after = hb.prepare(tree(), LS_SOURCE)
        self.assertEqual({n[len(hb.LS_TREE):]: d for n, d in after.items() if n.startswith(hb.LS_TREE)}, LS_SOURCE)
        changes = after["STUDIO-CHANGES.md"].decode()
        for part in ("LiveShell %s by ZiZc3" % hb.LS_VERSION, hb.LS_COMMIT, hb.LS_HOMEPAGE, "Discover"):
            self.assertIn(part, changes)

    def test_liveshell_becomes_a_part_of_the_zhithemes_tree(self):
        zt = os.path.join(self.tmp, "zt")
        for name, data in (("src/source/CMakeLists.txt", b"add_subdirectory(zhithemes)\n"), ("src/scripts/x.sh", b"#!/bin/sh\r\necho\r\n"),
                           ("src/source/a.cpp", b"int a;\r\n"), ("src/build/old.o", b"old"), ("theme/theme.js", b"x")):
            path = os.path.join(zt, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        out = os.path.join(self.tmp, "ls", "src")
        hb.liveshell_tree(zt, LS_SOURCE, out)
        got = {}
        for folder, _, names in os.walk(out):
            for name in names:
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    got[os.path.relpath(path, out).replace(os.sep, "/")] = f.read()
        self.assertEqual(got, {
            "source/CMakeLists.txt": b"add_subdirectory(zhithemes)\n\nadd_subdirectory(liveshell)\n",
            "scripts/x.sh": b"#!/bin/sh\necho\n", "source/a.cpp": b"int a;\r\n",
            "source/liveshell/CMakeLists.txt": LS_SOURCE["src/CMakeLists.txt"],
            "source/liveshell/liveshell_page.html": LS_SOURCE["src/liveshell_page.html"],
            "source/liveshell/icon0.png": LS_SOURCE["assets/icon0.png"]})
        with open(os.path.join(zt, "src", "source", "CMakeLists.txt"), "rb") as f:
            self.assertEqual(f.read(), b"add_subdirectory(zhithemes)\n")        # the original stays as it was

    def test_a_failed_or_another_liveshell_build_is_refused(self):
        zt = os.path.join(self.tmp, "zt")
        os.makedirs(os.path.join(zt, "src", "source"))
        done = os.path.join(self.tmp, "work", "out", hb.LS_ELF_NAME)
        ran = []

        def tool(fails, body):
            def run(args, env=None, stdout=None, stderr=None):
                ran.append(args)
                stdout.write(b"what the compiler says")
                if "--build" in args and not fails:
                    os.makedirs(os.path.join(args[2], "bin"))
                    with open(os.path.join(args[2], "bin", hb.LS_ELF_NAME), "wb") as f:
                        f.write(body)
                return mock.Mock(returncode=1 if fails else 0)
            return run
        with mock.patch.object(hb, "fetch_liveshell", lambda cache: "tar"), mock.patch.object(hb, "read_tree", lambda path: LS_SOURCE):
            for fails, body, says in ((True, b"", "the build of LiveShell failed"), (False, b"\x7fELF another", "expected")):
                with mock.patch.object(hb.subprocess, "run", tool(fails, body)), mock.patch.object(hb.sys, "stderr", io.StringIO()):
                    with self.assertRaises(SystemExit) as stop:
                        hb.build_liveshell(os.path.join(self.tmp, "work"), zt, sdk=self.tmp)
                self.assertIn(says, str(stop.exception))
                self.assertFalse(os.path.exists(done))
            self.assertEqual(len(ran), 3)                                   # after a failed CMake nothing is compiled
            with mock.patch.object(hb.subprocess, "run", tool(False, LIVESHELL)):
                hb.build_liveshell(os.path.join(self.tmp, "work"), zt, sdk=self.tmp)
                self.assertIsNone(hb.check_elf(done, hb.LS_SHA256, "LiveShell"))
                before = len(ran)
                hb.build_liveshell(os.path.join(self.tmp, "work"), zt, sdk=self.tmp)     # there already
                self.assertEqual(len(ran), before)

    def test_the_tree_hash_tells_every_change(self):
        files = hb.prepare(tree(), LS_SOURCE)
        h = hb.tree_hash(files)
        self.assertEqual(h, hb.tree_hash(dict(reversed(list(files.items())))))
        self.assertNotEqual(h, hb.tree_hash(dict(files, **{"src/main.c": b"int main(void) { return 1; }\n"})))
        self.assertNotEqual(h, hb.tree_hash(dict(files, extra=b"")))
        renamed = dict(files)
        renamed["src/main2.c"] = renamed.pop("src/main.c")
        self.assertNotEqual(h, hb.tree_hash(renamed))

    def test_the_source_zip_is_checked_by_what_is_in_it(self):
        files = hb.prepare(tree(), LS_SOURCE)
        self.assertIn("is missing", hb.check_source(self.tmp))
        path = os.path.join(self.tmp, hb.SOURCE_NAME)
        with open(path, "wb") as f:
            f.write(b"PK not a zip")
        self.assertIn("cannot be read", hb.check_source(self.tmp))
        data = hb.source_zip(files)
        self.assertEqual(data, hb.source_zip(dict(reversed(list(files.items())))))       # the same bytes each time
        with open(path, "wb") as f:
            f.write(data)
        self.assertIn("is not the source", hb.check_source(self.tmp))
        with mock.patch.object(hb, "SOURCE_TREE_SHA256", hb.tree_hash(files)):
            self.assertIsNone(hb.check_source(self.tmp))
            # packed again by another program (another compression): still the same source
            with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
                for name, body in files.items():
                    z.writestr(hb.ZIP_ROOT + name, body)
            self.assertIsNone(hb.check_source(self.tmp))
            with zipfile.ZipFile(path, "a") as z:
                z.writestr("outside.txt", b"x")
            self.assertIn("is not the source ZIP", hb.check_source(self.tmp))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertTrue(all(n.startswith(hb.ZIP_ROOT) for n in z.namelist()))
            self.assertIn(hb.ZIP_ROOT + "STUDIO-CHANGES.md", z.namelist())
            self.assertIn(hb.ZIP_ROOT + hb.LS_TREE + "src/CMakeLists.txt", z.namelist())
        with open(os.path.join(ROOT, "build", "build_elf.sh"), encoding="utf-8") as f:
            sh = f.read()
        for part in ('homescreen_bundle.py" build ', 'homescreen_bundle.py" build-liveshell ', 'homescreen_bundle.py" header ', 'homescreen_bundle.py" check-source '):
            self.assertIn(part, sh)

    def test_a_folder_whose_name_starts_with_a_dot_keeps_it(self):
        import tarfile
        path = os.path.join(self.tmp, "a.tar")
        with tarfile.open(path, "w") as tar:
            for name in (".github/FUNDING.yml", "./Makefile", "src/main.c"):
                tar.addfile(tarfile.TarInfo(name), io.BytesIO(b""))
        self.assertEqual(sorted(hb.read_tree(path)), [".github/FUNDING.yml", "Makefile", "src/main.c"])

    def test_another_file_is_refused(self):
        fake = os.path.join(self.tmp, "out", hb.ELF_NAME)
        os.makedirs(os.path.dirname(fake))
        with open(fake, "wb") as f:
            f.write(b"\x7fELF" + b"\0" * 60)
        self.assertIn("is not Home Screen Manager", hb.check_elf(fake))
        self.assertIn("is not LiveShell", hb.check_elf(fake, hb.LS_SHA256, "LiveShell"))
        with open(fake, "wb") as f:
            f.write(b"MZ not an ELF")
        self.assertIn("not an ELF", hb.check_elf(fake))
        self.assertIn("is missing", hb.check_elf(os.path.join(self.tmp, "none.elf")))
        with self.assertRaises(SystemExit):
            hb.write_header(self.tmp, os.path.join(self.tmp, "src", "zt_homescreen_elf.hpp"))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "src")))

    def test_header_embeds_both_copies(self):
        hsm, ls = b"\x7fELF home screen manager", LIVESHELL
        os.makedirs(os.path.join(self.tmp, "out"))
        for name, body in ((hb.ELF_NAME, hsm), ("liveshell.elf", ls)):
            with open(os.path.join(self.tmp, "out", name), "wb") as f:
                f.write(body)
        out = os.path.join(self.tmp, "src", "zt_homescreen_elf.hpp")
        with mock.patch.multiple(hb, ELF_SHA256=hashlib.sha256(hsm).hexdigest(), ELF_SIZE=len(hsm), LS_SIZE=len(ls)):
            hb.write_header(self.tmp, out)
            with mock.patch.object(hb, "LS_SIZE", len(ls) + 1), self.assertRaises(SystemExit):
                hb.write_header(self.tmp, out)
        with open(out, encoding="ascii") as f:
            text = f.read()
        for part in ('#define ZT_HH_VERSION "%s"' % hb.VERSION, "#define ZT_HH_SIZE %du" % len(hsm), "#define ZT_HH_PORT 9797",
                     "#define ZT_HH_OLD_PORT 8090", '#define ZT_LS_VERSION "%s"' % hb.LS_VERSION, "#define ZT_LS_PORT 9050",
                     "#define ZT_LS_SIZE %du" % len(ls), 'extern "C" const unsigned char zt_hh_elf[];', "zt_hh_elf_end:",
                     'extern "C" const unsigned char zt_ls_elf[];', "zt_ls_elf_end:", "lazyboy6791 (GPL-3.0)",
                     "ZiZc3 (GPL-3.0)", hb.COMMIT, hb.LS_COMMIT):
            self.assertIn(part, text)
        for name, body in ((hb.COPY_HSM, hsm), (hb.COPY_LS, ls)):
            with open(os.path.join(self.tmp, "src", name), "rb") as f:
                self.assertEqual(f.read(), body)
        # a quote in the path stays inside the assembler string, inside the C string
        self.assertIn(r'.incbin \"/w/src \\\"x\\\"/a.elf\"', hb.header_text('/w/src "x"/a.elf', "/w/b.elf"))

    def test_the_source_is_taken_as_the_commit_has_it(self):
        def blob(data):
            return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        files = {"Makefile": b"all:\n\tcc main.c\n", "web/index.html": b"<p>\n</p>\n", "a.bin": b"\x00\r\n\x01"}
        ids = {name: blob(data) for name, data in files.items()}
        self.assertEqual(hb.not_as_committed(files, ids), [])
        # git for Windows turns LF into CRLF on the way out (core.autocrlf): such a tree is another source
        turned = dict(files, **{"web/index.html": b"<p>\r\n</p>\r\n"})
        self.assertEqual(hb.not_as_committed(turned, ids), ["web/index.html"])
        self.assertEqual(hb.not_as_committed(dict(files, extra=b"x"), ids), ["extra"])
        self.assertEqual(hb.not_as_committed({n: d for n, d in files.items() if n != "a.bin"}, ids), ["a.bin"])
        # a repository with SHA-256 object names
        ids256 = {n: hashlib.sha256(b"blob %d\0" % len(d) + d).hexdigest() for n, d in files.items()}
        self.assertEqual(hb.not_as_committed(files, ids256), [])
        # and fetch asks git for the files without any conversion, then checks them
        calls = []

        def fake_run(args, **kw):
            calls.append(args)
            if "rev-parse" in args:
                return mock.Mock(stdout=hb.COMMIT + "\n")
            if "ls-tree" in args:
                return mock.Mock(stdout=b"100644 blob %s\tMakefile\0" % ids["Makefile"].encode())
            if "archive" in args:
                import tarfile
                with tarfile.open(args[args.index("-o") + 1], "w") as tar:
                    info = tarfile.TarInfo("Makefile")
                    info.size = len(turned_makefile)
                    tar.addfile(info, io.BytesIO(turned_makefile))
            return mock.Mock(stdout="")
        cache = os.path.join(self.tmp, "cache")
        with mock.patch.object(hb, "run", fake_run):
            turned_makefile = files["Makefile"].replace(b"\n", b"\r\n")
            with self.assertRaises(SystemExit) as stop:
                hb.fetch_upstream(cache)
            self.assertIn("Makefile", str(stop.exception))
            self.assertEqual(os.listdir(cache), [])                  # nothing is kept of it
            turned_makefile = files["Makefile"]
            path = hb.fetch_upstream(cache)
        self.assertEqual(hb.read_tree(path), {"Makefile": files["Makefile"]})
        archive = [c for c in calls if "archive" in c][-1]
        self.assertIn("core.autocrlf=false", archive)
        self.assertLess(archive.index("core.autocrlf=false"), archive.index("archive"))
        # LiveShell: its own commit, and only the files that are needed (not the big pictures of its README)
        calls.clear()

        def liveshell_run(args, **kw):
            if "rev-parse" in args:
                calls.append(args)
                return mock.Mock(stdout=hb.LS_COMMIT + "\n")
            return fake_run(args, **kw)
        with mock.patch.object(hb, "run", liveshell_run):
            self.assertTrue(hb.fetch_liveshell(cache).endswith(hb.LS_TAR))
        self.assertIn(["git", "-C", mock.ANY, "remote", "add", "origin", hb.LS_HOMEPAGE], calls)
        fetch = next(c for c in calls if "fetch" in c)
        self.assertIn("--filter=blob:none", fetch)
        self.assertEqual(fetch[-2:], ["origin", hb.LS_COMMIT])
        for name in ("archive", "ls-tree"):
            args = next(c for c in calls if name in c)
            self.assertEqual(args[-len(hb.LS_PATHS) - 2:], [hb.LS_COMMIT, "--"] + list(hb.LS_PATHS))

    @unittest.skipUnless(os.path.isfile(os.path.join(hb.CACHE, hb.SOURCE_NAME)), "the source is not fetched on this PC")
    def test_the_fetched_source_fits(self):
        self.assertIsNone(hb.check_source(hb.CACHE))
        with zipfile.ZipFile(os.path.join(hb.CACHE, hb.SOURCE_NAME)) as z:
            names = set(z.namelist())
            fonts = sorted(n.rsplit("/", 1)[1][:-4] for n in names if n.endswith(".ttf"))
            self.assertEqual(fonts, sorted(hb.KEEP_FONTS))
            # LiveShell: exactly the files of its commit, and no program next to them
            ls = hb.read_tree(os.path.join(hb.CACHE, hb.LS_TAR))
            self.assertEqual({n[len(hb.ZIP_ROOT + hb.LS_TREE):] for n in names if n.startswith(hb.ZIP_ROOT + hb.LS_TREE)}, set(ls))
            self.assertTrue(all(z.read(hb.ZIP_ROOT + hb.LS_TREE + n) == data for n, data in ls.items()))
            self.assertEqual(hb.liveshell_version(ls), hb.LS_VERSION)
            self.assertEqual([n for n in names if n.endswith(".elf")], [])
            header = z.read(hb.ZIP_ROOT + "src/fonts_data.h")
            self.assertNotIn(b"\r\n", header)
            # the files are the commit's own: LF, as the web pages that go into the ELF
            self.assertNotIn(b"\r\n", z.read(hb.ZIP_ROOT + "web/index.html"))
            self.assertNotIn(b"\r\n", z.read(hb.ZIP_ROOT + "Makefile"))
            for part in (b"LICENSE", b"STUDIO-CHANGES.md", b"third_party/liveshell/"):
                self.assertTrue(any(part in n.encode() for n in names), part)
            # the font collection of the original repository is not passed on, nor any other archive
            self.assertEqual([n for n in names if n.lower().endswith((".zip", ".otf", ".pyc"))], [])
            # the pages, the languages and the fonts in the headers are those of the source next to them
            files = {n[len(hb.ZIP_ROOT):]: z.read(n) for n in names}
            self.assertEqual(hb.fonts_header(files), files["src/fonts_data.h"])
            for name in hb.GENERATED:
                self.assertIn(name, files)
            for page, header in (("web/index.html", "src/webui_html.h"), ("web/folder.html", "src/folder_html.h"), ("web/i18n.js", "src/lang_data.h")):
                numbers = re.search(rb"\[\] = \{([0-9,\s]+)\}", files[header]).group(1)
                self.assertEqual(bytes(int(b) for b in numbers.replace(b"\n", b"").split(b",") if b.strip()).rstrip(b"\0"), files[page], page)
            # the fixes are in: the page closes itself through Home Screen Manager, the two threads have a big stack
            self.assertIn(b"function leaveFolder()", files["web/folder.html"])
            self.assertIn(b'"/api/folders/leave"', files["src/main.c"])
            for thread in (b"&wd, rehide_watchdog", b"&t, folder_job_worker"):
                self.assertIn(b"create_big_thread(" + thread, files["src/main.c"])
            for code in ("de", "es", "fr", "it", "pt", "tr"):        # Home Screen Manager's own languages
                self.assertIn("web/lang/%s.json" % code, files)


class Patches(unittest.TestCase):
    """apply_creator_patches.py, patch 11 (the build runs it on the ZhiThemes sources)."""

    def setUp(self):
        with open(os.path.join(ROOT, "build", "apply_creator_patches.py"), encoding="utf-8") as f:
            self.src = f.read()

    def test_payload_starts_both_after_the_theme(self):
        self.assertIn('#include "zt_homescreen_elf.hpp"', self.src)
        self.assertNotIn("zt_homehider_elf.hpp", self.src)
        start = self.src.index('if (zt_hh_start("start") && zt_ls_wanted())')
        self.assertLess(self.src.index("zt_ls_adopt();", start - 200), start)       # Home Hider's live=1 first
        self.assertLess(start, self.src.index('zt_ls_start("start");', start))
        self.assertLess(start, self.src.index("/* ShellUI restarts (rest mode, crashes): inject again into the new one.", start))

    def test_another_app_on_a_port_is_not_taken_for_home_screen_manager(self):
        # only what names itself in its status counts, on the new port and on Home Hider's
        probe = self.src[self.src.index("int zt_hh_probe(int port) {"):self.src.index("bool zt_hh_wanted() {")]
        self.assertIn('strstr(buf, "HOMESCREENMANAGER-ELF-VERSION=")', probe)
        self.assertIn('strstr(buf, "HOMEHIDER-ELF-VERSION=")', probe)
        self.assertIn("static char buf[16384];", probe)             # the marker comes late in the status
        self.assertIn("if (err == ECONNREFUSED)\n    return 0;", probe)
        start = self.src[self.src.index("bool zt_hh_start(const char *why) {"):self.src.index("bool zt_ls_wanted()")]
        self.assertIn("if (there == 2) {", start)
        self.assertIn("if (there != 0) {", start)                   # an unclear port is not taken as free
        self.assertLess(start.index("if (there != 0) {"), start.index("zt_hh_retire_old()"))
        self.assertLess(start.index("zt_hh_retire_old()"), start.index("zt_send_elf("))
        # an autoloaded one gets a moment at the start before a second one is sent
        self.assertIn('there == 0 && i < 3 && strcmp(why, "start") == 0', start)
        self.assertIn('return "Home Screen Manager is not running";', self.src)      # Tools > open checks again
        self.assertIn("send(fd, elf + at, size - at, MSG_NOSIGNAL)", self.src)       # no SIGPIPE
        self.assertNotIn("const bool up = connect(", self.src)

    def test_turning_the_live_wallpaper_off_never_restarts_the_home_screen(self):
        # LiveShell's /api/shutdown ends SceShellUI (about 20 s of black screen): off takes only the video away
        self.assertNotIn("GET /api/shutdown", self.src)        # named in comments only
        self.assertNotIn("shellui_restart", self.src)
        at = self.src.index("std::string zt_live_set(bool on) {")
        sw = self.src[at:self.src.index("std::string zt_tools_json() {", at)]
        # the ShellUI only leaves marks (this runs on the Home's thread): nothing is asked of LiveShell from there
        self.assertNotIn("zt_local_ask(", sw)
        off = sw[sw.index('unlink(ZT_DIR "/liveshell_start");'):]
        self.assertLess(off.index('unlink(ZT_DIR "/liveshell_on")'), off.index('zt_touch(ZT_DIR "/liveshell_hide")'))
        self.assertIn('unlink(ZT_DIR "/liveshell_show");', off)
        on = sw[:sw.index('unlink(ZT_DIR "/liveshell_start");')]
        self.assertIn('unlink(ZT_DIR "/liveshell_hide");', on)
        self.assertIn('zt_ls_running() ? ZT_DIR "/liveshell_show" : ZT_DIR "/liveshell_start"', on)
        # the payload's own program asks, waits for the answer (LiveShell has no guard against a caller that hangs
        # up early) and forgets a request from before a restart
        at = self.src.index("void zt_ls_show_tick() {")
        tick = self.src[at:self.src.index("\n}\n", at)]
        self.assertIn('"GET /api/on HTTP/1.0', tick)
        self.assertIn('"GET /api/off HTTP/1.0', tick)
        self.assertIn("buf, sizeof(buf), &got, 15);", tick)
        self.assertLess(tick.index("if (age < 0 || age > 60) {"), tick.index("zt_hh_ask("))
        self.assertIn("if (age < 20)\n        continue;", tick)
        # looked at every half second, in the watcher's 3 s wait
        loop = self.src[self.src.index("for (int zt_part = 0; zt_part < 6; ++zt_part) {"):]
        self.assertLess(loop.index("if (zt_wait_watching_hens(500))"), loop.index("zt_ls_show_tick();"))
        self.assertLess(loop.index("zt_ls_show_tick();"), loop.index('"/liveshell_start" : "/homehider_start"'))

    def test_a_liveshell_started_by_the_switch_comes_up_with_the_video(self):
        # turned off, LiveShell keeps "enabled=0" in its config: one digit is changed before a start by the switch
        at = self.src.index("void zt_ls_saved_on() {")
        saved = self.src[at:self.src.index("\n}\n", at)]
        self.assertIn('"/user/data/LiveShell/config.txt"', saved)
        self.assertIn('pwrite(fd, "1", 1, (off_t)(at - text) + (off_t)sizeof(kOff) - 2) == 1', saved)
        self.assertIn("at[-1] != '\\n'", saved)                       # the line itself, not a part of another one
        self.assertNotIn("O_TRUNC", saved)
        self.assertNotIn("O_CREAT", saved)
        at = self.src.index("void zt_ls_start(const char *why) {")
        start = self.src[at:self.src.index("\n}\n", at)]
        self.assertLess(start.index("if (err != ECONNREFUSED) {"), start.index('if (strcmp(why, "menu") == 0)\n    zt_ls_saved_on();'))
        self.assertLess(start.index("zt_ls_saved_on();"), start.index("zt_send_elf("))

    def test_only_a_home_hider_is_asked_to_quit(self):
        at = self.src.index("bool zt_hh_retire_old() {")
        retire = self.src[at:self.src.index("\n}\n", at) + 3]
        self.assertTrue(retire.startswith("bool zt_hh_retire_old() {\n  if (zt_hh_probe(ZT_HH_OLD_PORT) != 1)\n    return true;"))
        self.assertEqual(retire.count("POST /api/quit"), 1)
        self.assertEqual(self.src.count("POST /api/quit"), 1)
        self.assertIn("if (err == ECONNREFUSED) {", retire)
        self.assertTrue(retire.endswith("  return false;\n}\n"))

    def test_first_settings_are_written_only_when_there_are_none(self):
        first = self.src[self.src.index("const char *zt_hh_data_dir() {"):self.src.index("bool zt_send_elf(")]
        self.assertIn('write_text(file, "open_browser=2\\n")', first)
        self.assertIn("if (stat(file.c_str(), &st) == 0)\n    return;", first)
        self.assertLess(first.index("if (stat(file.c_str(), &st) == 0)"), first.index("write_text("))
        self.assertIn('"/user/data/homescreenmanager"', first)
        self.assertIn('"/user/data/homehider"', first)

    def test_the_start_by_the_payload_never_opens_the_menu(self):
        # the note goes next to the settings right before the ELF, and away again when the ELF could not be sent
        start = self.src[self.src.index("bool zt_hh_start(const char *why) {"):self.src.index("bool zt_ls_wanted()")]
        self.assertIn('return std::string(zt_hh_data_dir()) + "/studio_start.txt"', self.src)
        self.assertLess(start.index("zt_hh_first_settings();"), start.index('write_text(note, "1\\n")'))
        self.assertLess(start.index('write_text(note, "1\\n")'), start.index("zt_send_elf("))
        self.assertLess(start.index("zt_send_elf("), start.index("unlink(note.c_str());"))
        self.assertEqual(self.src.count("unlink(note.c_str());"), 1)
        # Home Screen Manager reads the same name
        self.assertIn("studio-quiet-start.patch", hb.ADDITIONS)
        with open(os.path.join(hb.PATCH_DIR, "studio-quiet-start.patch"), encoding="utf-8") as f:
            self.assertIn('+  snprintf(path, sizeof(path), "%s/studio_start.txt", g_data_dir);', f.read())

    def test_liveshell_only_while_it_is_wanted_and_its_port_is_free(self):
        ls = self.src[self.src.index("bool zt_ls_wanted()"):self.src.index('"""', self.src.index("bool zt_ls_wanted()"))]
        self.assertIn("/liveshell_on", ls)
        self.assertIn("/liveshell_seen", ls)
        self.assertIn("ZT_LS_PORT", ls)
        self.assertIn("zt_ls_elf", ls)
        for route in ('path == "/live"', 'path == "/live/power"'):
            self.assertIn(route, self.src)
        for tool in ('"lson"', '"lsoff"', '"hhon"', '"hhoff"', '"openhh"'):
            self.assertIn(tool, self.src)

    def test_every_new_notification_is_translated(self):
        notes = re.findall(r'notify\("(ZhiThemes: (?:Home Screen Manager|LiveShell)[^;]*?)"[,)]', self.src, re.S)
        notes = ["".join(re.findall(r'[^"\n ][^"\n]*|(?<=") +', n.replace('"\n', "").replace('           "', ""))) for n in notes]
        self.assertGreaterEqual(len(notes), 4)
        for en in notes:
            en = en.replace("%d", "9021")
            self.assertTrue(nt.translate(en, 4)[1], en)
        menu = set(re.findall(r'"((?:Home Screen Manager (?:is|starts|no longer)|The live wallpaper is)[^"]*)"', self.src))
        self.assertGreaterEqual(len(menu), 8)
        whole = [m.replace("%(port)d", str(hb.PORT)) for m in menu if not m.endswith(" ")]      # not half a sentence
        whole += ["Home Screen Manager no longer starts with PS5 Theme Studio. It keeps running until the PS5 restarts.",
                  "cannot write to the ZhiThemes folder"]
        for en in sorted(whole):
            for sce in (1, 2, 3, 4, 5):
                self.assertTrue(nt.prefixed(en, sce).startswith("PS5 Theme Studio"), en)
            self.assertNotEqual(nt.prefixed(en, 4), "PS5 Theme Studio: " + en, en)


if __name__ == "__main__":
    unittest.main()
