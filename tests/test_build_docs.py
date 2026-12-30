"""tools/build_docs.py and the user guides in docs/manual: complete, in both languages, and part of every release."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_docs as bd  # noqa: E402
import make_release_zip as mrz  # noqa: E402

MARKS = {"de": {"shot": {"w": 100, "h": 50, "marks": {"big": [10, 10, 50, 50], "btn": [60, 80, 8, 4]}}}}


class Sources(unittest.TestCase):
    def test_the_guides_are_complete(self):
        # every guide in every language, its screenshots and marks, the same structure in each language
        self.assertEqual(bd.check(), [])

    def test_reviewed_for_names_a_version(self):
        self.assertRegex(bd.load_meta()["reviewed_for"], r"^\d+\.\d+\.\d+$")

    def test_every_language_of_the_studio_has_the_guides(self):
        # a new Studio language (studio/js/i18n.js) needs its guides before the next release
        studio = bd.app_languages()
        self.assertGreaterEqual(len(studio), 5)
        self.assertEqual(sorted(bd.load_meta()["languages"]), sorted(studio))
        for lang in studio:
            self.assertEqual(set(bd.FRAME[lang]), set(bd.FRAME["en"]), lang)

    def test_a_language_without_month_names_is_reported(self):
        meta = dict(bd.load_meta())
        meta["languages"] = meta["languages"] + ["pt"]
        with mock.patch.dict(bd.FRAME, {"pt": bd.FRAME["en"]}):
            self.assertTrue(any("pt: no month names" in p for p in bd.check(meta, every_language=False)))

    def test_an_unreadable_language_list_is_reported(self):
        with mock.patch.object(bd, "read", return_value="export const LANGUAGES = [];"):
            with self.assertRaises(bd.Problem):
                bd.app_languages()

    def test_a_missing_language_is_reported(self):
        meta = dict(bd.load_meta())
        meta["languages"] = [x for x in meta["languages"] if x != "it"]
        self.assertTrue(any("speaks 'it'" in p for p in bd.check(meta)))
        self.assertFalse(any("speaks" in p for p in bd.check(meta, every_language=False)))

    def test_no_real_console_address_in_the_texts(self):
        for lang in bd.load_meta()["languages"]:
            folder = os.path.join(bd.DOCS, lang)
            for name in os.listdir(folder):
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    self.assertNotRegex(f.read(), r"192\.168\.1\.\d", name)


class Figures(unittest.TestCase):
    def render(self, marks_attr):
        html = '<figure class="shot" data-shot="shot" data-marks="%s"><figcaption>Cap</figcaption></figure>' % marks_attr
        with mock.patch.object(bd, "picture", return_value="data:image/webp;base64,"):
            return bd.figures(html, "de", MARKS)

    def test_marks_are_numbered_in_order(self):
        out = self.render("big btn")
        self.assertIn('class="mark" style="--x:10.00%;--y:10.00%">1<', out)
        # a small target gets its number at its left edge, half way down
        self.assertIn('class="mark edge" style="--x:60.00%;--y:82.00%">2<', out)
        self.assertEqual(out.count('class="box-mark"'), 2)
        self.assertIn('alt="Cap"', out)

    def test_right_edge_mark(self):
        out = self.render("btn:r")
        self.assertIn('class="mark edge-r" style="--x:68.00%;--y:82.00%">1<', out)

    def test_unknown_mark_or_position_is_refused(self):
        with self.assertRaises(bd.Problem):
            self.render("nothing")
        with self.assertRaises(bd.Problem):
            self.render("btn:x")


class Layout(unittest.TestCase):
    """nothing in the guides is cut off or runs out of the page"""
    PAGE = ('<!DOCTYPE html><style>*{box-sizing:border-box}body{margin:0}main{padding:0 16mm}.f{overflow:hidden;position:relative;height:40px}'
            '.w{height:20px;%s}</style><main><div class="f"><div class="w"></div></div></main>')

    def test_no_column_that_grows_with_its_content(self):
        # a bare 1fr column gets as wide as what is in it: that pushed pictures out of the page up to 1.0.14
        css = bd.read(os.path.join(bd.DOCS, "style.css"))
        for columns in re.findall(r"grid-template-columns:([^;}]*)", css):
            self.assertNotRegex(re.sub(r"minmax\(0, [\d.]+fr\)", "", columns), r"\dfr\b", columns)

    @unittest.skipUnless(os.name == "nt" and bd.find_browser(), "needs Edge or Chrome on Windows")
    def test_the_browser_finds_what_is_cut_off(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
            found = bd.layout_problems(bd.find_browser(), [("good", self.PAGE % "width:100%"), ("bad", self.PAGE % "width:120%")], profile)
        self.assertEqual([x for x in found if x.startswith("good")], [])
        for mode in ("PDF", "window", "tablet", "phone"):
            self.assertTrue(any(x.startswith("bad (%s): cut off by <div.f>: <div.w>" % mode) for x in found), (mode, found))


class Text(unittest.TestCase):
    def test_dates_in_every_language(self):
        import datetime
        d8, d1 = datetime.date(2026, 12, 8), datetime.date(2026, 3, 1)
        self.assertEqual(bd.fmt_date(d8, "de"), "08.12.2026")
        self.assertEqual(bd.fmt_date(d8, "en"), "8 December 2026")
        self.assertEqual(bd.fmt_date(d8, "es"), "8 de diciembre de 2026")
        self.assertEqual(bd.fmt_date(d1, "fr"), "1er mars 2026")
        self.assertEqual(bd.fmt_date(d8, "it"), "8 dicembre 2026")

    def test_heading_ids_without_accents(self):
        self.assertEqual(bd.slug("Démarrage <b>rapide</b>"), "demarrage-rapide")
        self.assertEqual(bd.slug("Größe & Año"), "groesse-ano")

    def test_language_links_name_the_language_they_open(self):
        meta = bd.load_meta()
        doc = meta["docs"][0]
        with mock.patch.object(bd, "picture", return_value="data:image/webp;base64,"):
            page = bd.build_html(doc, "de", meta, bd.load_marks(), "9.9.9", __import__("datetime").date(2026, 1, 1), False)
        bar = re.search(r'<div class="langbar screen-only">(.*?)</div>', page).group(1)
        self.assertIn('href="PS5-Theme-Studio-9.9.9-%s.html" lang="en">English<' % doc["en"]["file"], bar)
        self.assertNotIn(">Deutsch<", bar)
        self.assertEqual(bar.count("<a "), len(meta["languages"]) - 1)

    def test_unknown_placeholder_is_refused(self):
        self.assertEqual(bd.fill("v{{version}}", {"version": "1.2.3"}), "v1.2.3")
        with self.assertRaises(bd.Problem):
            bd.fill("{{nope}}", {"version": "1"})

    def test_manual_headings_are_numbered(self):
        text, toc = bd.headings("<h2>Eins</h2><h3>A</h3><h3>B</h3><h2>Zwei</h2>", "manual")
        self.assertEqual([t[0] for t in toc], ["Eins", "Zwei"])
        self.assertEqual(len(toc[0][2]), 2)
        self.assertIn('<span class="num">1.2</span>B', text)
        plain, _ = bd.headings("<h2>Eins</h2>", "faq")
        self.assertNotIn('class="num"', plain)


class ReleaseGate(unittest.TestCase):
    """make_release_zip.py builds no ZIP without guides reviewed for the version and built for it from the tag."""
    FILES = ("PS5-Theme-Studio-9.9.9-FAQ-DE.pdf", "PS5-Theme-Studio-9.9.9-FAQ-EN.pdf", "PS5-Theme-Studio-9.9.9-Docs-HTML.zip")
    AT_TAG = ["a" * 40, "b" * 40]  # git ids of docs/manual and tools/build_docs.py at the tag

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ztc-guides-")
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)
        self.folder = os.path.join(self.tmp, "9.9.9")
        self.meta = {"reviewed_for": "9.9.9", "languages": ["de", "en"],
                     "docs": [{"id": "faq", "de": {"file": "FAQ-DE"}, "en": {"file": "FAQ-EN"}}]}

    def git(self, meta, at_tag=None):
        """git show (manual.json at the tag) and git rev-parse (the sources' ids at the tag)."""
        def run(cmd, **kw):
            if "show" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(meta).encode("utf-8"))
            return subprocess.CompletedProcess(cmd, 0, stdout=("\n".join(at_tag or self.AT_TAG) + "\n").encode("ascii"))
        return mock.patch.object(mrz.subprocess, "run", side_effect=run)

    def built(self, *names, **stamp):
        os.makedirs(self.folder, exist_ok=True)
        for n in names:
            with open(os.path.join(self.folder, n), "wb") as f:
                f.write(n.encode("ascii"))
        record = {"version": "9.9.9", "reviewed_for": "9.9.9", "draft": False, "uncommitted": False,
                  "sources": self.AT_TAG, "files": {n: bd.file_sha256(os.path.join(self.folder, n)) for n in names}}
        record.update(stamp)
        with open(os.path.join(self.folder, "built.json"), "w", encoding="utf-8") as f:
            json.dump(record, f)

    def refused(self, meta=None, at_tag=None):
        with self.git(meta or self.meta, at_tag), self.assertRaises(SystemExit) as e:
            mrz.guides_ready("v9.9.9", self.tmp, "9.9.9")
        return str(e.exception)

    def test_not_reviewed_for_this_version(self):
        self.assertIn("reviewed for 9.9.8", self.refused(dict(self.meta, reviewed_for="9.9.8")))

    def test_not_built(self):
        self.built("PS5-Theme-Studio-9.9.9-FAQ-DE.pdf")
        msg = self.refused()
        self.assertIn("FAQ-EN.pdf", msg)
        self.assertIn("Docs-HTML.zip", msg)

    def test_ready(self):
        self.built(*self.FILES)
        with self.git(self.meta):
            got = mrz.guides_ready("v9.9.9", self.tmp, "9.9.9")
        self.assertEqual([os.path.basename(g) for g in got], list(self.FILES))

    def test_draft_or_uncommitted_build_is_refused(self):
        self.built(*self.FILES, draft=True)
        self.assertIn("draft", self.refused())
        self.built(*self.FILES, uncommitted=True)
        self.assertIn("uncommitted", self.refused())

    def test_build_from_other_sources_is_refused(self):
        self.built(*self.FILES)
        self.assertIn("other sources", self.refused(at_tag=["c" * 40, "b" * 40]))

    def test_file_changed_after_the_build_is_refused(self):
        self.built(*self.FILES)
        with open(os.path.join(self.folder, self.FILES[1]), "ab") as f:
            f.write(b"rebuilt with --only")
        self.assertIn("changed after the build", self.refused())

    def test_no_build_record_is_refused(self):
        self.built(*self.FILES)
        os.remove(os.path.join(self.folder, "built.json"))
        self.assertIn("no build record", self.refused())

    def test_missing_at_the_tag(self):
        failed = subprocess.CalledProcessError(128, ["git"])
        with mock.patch.object(mrz.subprocess, "run", side_effect=failed), self.assertRaises(SystemExit):
            mrz.guides_ready("v9.9.9", self.tmp, "9.9.9")


if __name__ == "__main__":
    unittest.main()
