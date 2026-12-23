"""build/homescreen_bundle.py: Home Screen Manager goes into the payload as PS5 Theme Studio builds it from the
pinned source (only the fonts with a free license, its menu in five languages: tests/test_homescreen_i18n.py),
LiveShell as the pinned, unchanged file of that source."""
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
EMBED = ('import sys\nFONTS = [\n' + "".join('    ("%s", "%s"),\n' % (f, f.title()) for f in hb.KEEP_FONTS + hb.DROP_FONTS)
         + ']\nopen(sys.argv[1], "w").write("/* %d fonts */\\n" % len(FONTS))\n')


PAGE = (b'<!DOCTYPE html>\n<html lang="en">\n<head><title>Home Screen Manager</title></head>\n<body>\n'
        b'<button id="themeBtn">Light mode</button>\n<script>\nvar a = 1;\n</script>\n</body>\n</html>\n')
EMBED_PAGE = (b'import sys\ndata = open(sys.argv[1], "rb").read()\n'
              b'open(sys.argv[2], "w").write("/* %s: %d bytes */\\n" % (sys.argv[3], len(data)))\n')


def tree():
    """A small source tree with the parts prepare() touches."""
    files = {"Makefile": b"all:\n", "src/main.c": b"int main(void) { return 0; }\n", "src/fonts_data.h": b"/* 10 fonts */\n",
             "tools/embed_fonts.py": EMBED.encode(), hb.LS_ELF: LIVESHELL,
             "third_party/fonts/NOTICE.txt": b"ten fonts\n",
             "web/index.html": PAGE, "web/folder.html": PAGE.replace(b"Home Screen Manager", b"Folder"),
             "tools/embed.py": EMBED_PAGE, "src/webui_html.h": b"/* old */\n", "src/folder_html.h": b"/* old */\n"}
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
        self.assertEqual((hb.PORT, hb.OLD_PORT, hb.LS_PORT), (9797, 8090, 9050))
        self.assertIn(hb.VERSION, hb.SOURCE_NAME)
        self.assertEqual(len(set(hb.KEEP_FONTS) | set(hb.DROP_FONTS)), 10)
        self.assertEqual(set(hb.KEEP_FONTS), {"black-ops-one", "shojumaru", "firecat"})

    def test_only_the_free_fonts_stay(self):
        before = tree()
        after = hb.prepare(before)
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
        for part in (hb.COMMIT, hb.CHANGED, "with two changes", "Seven of the ten", "German, Spanish, French and Italian",
                     "`studio-i18n/runtime.js`", "GPL-3.0"):
            self.assertIn(part, changes)
        # the menu and the folder page got their languages, and their headers were generated again
        for page, header, symbol, picker in hb.PAGES:
            self.assertIn(b"var PICKER = %s;" % (b"true" if picker else b"false"), after[page])
            self.assertEqual(after[header], b"/* %s: %d bytes */\n" % (symbol.encode(), len(after[page])))
        self.assertEqual(sorted(n for n in after if n.startswith(hb.I18N_TREE)), sorted(hb.I18N_TREE + n for n in hb.I18N_FILES))
        # nothing else is touched, and the tree given stays as it was
        same = [n for n in before if n in after and before[n] == after[n]]
        self.assertEqual(sorted(same), sorted(["Makefile", "src/main.c", "tools/embed.py", hb.LS_ELF]
                                              + ["third_party/fonts/%s.ttf" % f for f in hb.KEEP_FONTS]))
        self.assertEqual(sorted(set(after) - set(before)), sorted(["STUDIO-CHANGES.md"] + [hb.I18N_TREE + n for n in hb.I18N_FILES]))
        self.assertEqual(before, tree())

    def test_a_source_that_is_not_the_expected_one_is_refused(self):
        for change in (lambda f: f.update({hb.LS_ELF: b"\x7fELF another"}),
                       lambda f: f.pop("third_party/fonts/%s.ttf" % hb.DROP_FONTS[0]),
                       lambda f: f.update({"third_party/fonts/new-font.ttf": b"x"}),
                       lambda f: f.update({"tools/embed_fonts.py": EMBED.replace('("%s",' % hb.DROP_FONTS[1], '("x",').encode()})):
            files = tree()
            change(files)
            with self.assertRaises(SystemExit):
                hb.prepare(files)

    def test_the_tree_hash_tells_every_change(self):
        files = hb.prepare(tree())
        h = hb.tree_hash(files)
        self.assertEqual(h, hb.tree_hash(dict(reversed(list(files.items())))))
        self.assertNotEqual(h, hb.tree_hash(dict(files, **{"src/main.c": b"int main(void) { return 1; }\n"})))
        self.assertNotEqual(h, hb.tree_hash(dict(files, extra=b"")))
        renamed = dict(files)
        renamed["src/main2.c"] = renamed.pop("src/main.c")
        self.assertNotEqual(h, hb.tree_hash(renamed))

    def test_the_source_zip_is_checked_by_what_is_in_it(self):
        files = hb.prepare(tree())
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
            self.assertIn(hb.ZIP_ROOT + hb.LS_ELF, z.namelist())
        with open(os.path.join(ROOT, "build", "build_elf.sh"), encoding="utf-8") as f:
            sh = f.read()
        for part in ('homescreen_bundle.py" build ', 'homescreen_bundle.py" header ', 'homescreen_bundle.py" check-source '):
            self.assertIn(part, sh)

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
                     "ZiZc3 (GPL-3.0)", hb.COMMIT):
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

    @unittest.skipUnless(os.path.isfile(os.path.join(hb.CACHE, hb.SOURCE_NAME)), "the source is not fetched on this PC")
    def test_the_fetched_source_fits(self):
        hb.LS_SHA256 = type(self).real_ls        # this one test looks at the real files
        self.assertIsNone(hb.check_source(hb.CACHE))
        with zipfile.ZipFile(os.path.join(hb.CACHE, hb.SOURCE_NAME)) as z:
            names = set(z.namelist())
            fonts = sorted(n.rsplit("/", 1)[1][:-4] for n in names if n.endswith(".ttf"))
            self.assertEqual(fonts, sorted(hb.KEEP_FONTS))
            ls = z.read(hb.ZIP_ROOT + hb.LS_ELF)
            self.assertEqual((hashlib.sha256(ls).hexdigest(), len(ls)), (hb.LS_SHA256, hb.LS_SIZE))
            header = z.read(hb.ZIP_ROOT + "src/fonts_data.h")
            self.assertNotIn(b"\r\n", header)
            # the files are the commit's own: LF, as the web pages that go into the ELF
            self.assertNotIn(b"\r\n", z.read(hb.ZIP_ROOT + "web/index.html"))
            self.assertNotIn(b"\r\n", z.read(hb.ZIP_ROOT + "Makefile"))
            for part in (b"LICENSE", b"STUDIO-CHANGES.md", b"third_party/liveshell/"):
                self.assertTrue(any(part in n.encode() for n in names), part)
            # the languages: the files of the block as this repository has them, the block in both pages
            for name, data in hb.i18n_files().items():
                self.assertEqual(z.read(hb.ZIP_ROOT + hb.I18N_TREE + name), data, name)
            for page, header, symbol, picker in hb.PAGES:
                html = z.read(hb.ZIP_ROOT + page).decode("utf-8")
                self.assertEqual(html.count("<script>"), 2, page)
                self.assertIn("var PICKER = %s;" % ("true" if picker else "false"), html)
                self.assertIn('<html lang="en"', html[:400])                 # the program looks for it there
                self.assertIn(symbol.encode(), z.read(hb.ZIP_ROOT + header))

    real_ls = hb.LS_SHA256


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
        first = self.src[self.src.index("void zt_hh_first_settings() {"):self.src.index("bool zt_send_elf(")]
        self.assertIn('write_text(file, "open_browser=2\\n")', first)
        self.assertIn("if (stat(file.c_str(), &st) == 0)\n    return;", first)
        self.assertLess(first.index("if (stat(file.c_str(), &st) == 0)"), first.index("write_text("))
        self.assertIn('"/user/data/homescreenmanager"', first)
        self.assertIn('"/user/data/homehider"', first)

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
