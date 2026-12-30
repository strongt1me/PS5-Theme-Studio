"""The editor's language packs (lang/<code>.json + the hand-written lang/_manual/<code>.json on top).

Every language translates the same texts; a translation keeps the placeholders ({0}, {1}...) of its
English text and the same HTML tags (texts translated as a whole HTML string), and none is empty.
Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).
"""
import glob
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LANG = os.path.join(ROOT, "lang")
CODES = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(LANG, "*.json"))
               if not os.path.basename(p).startswith("_") and not p.endswith("en.json"))


def load(code):
    with open(os.path.join(LANG, code + ".json"), encoding="utf-8") as f:
        pack = json.load(f)
    strings, templates = dict(pack.get("strings", {})), dict(pack.get("templates", {}))
    manual = os.path.join(LANG, "_manual", code + ".json")
    if os.path.exists(manual):
        with open(manual, encoding="utf-8") as f:
            m = json.load(f)
        strings.update(m.get("strings", {}))
        templates.update(m.get("templates", {}))
    return strings, templates


def tags(s):
    return re.findall(r"</?([a-z][a-z0-9]*)\b", s)


class LangPacks(unittest.TestCase):
    def test_languages_found(self):
        self.assertGreaterEqual(len(CODES), 4, CODES)

    def test_every_language_translates_the_same_texts(self):
        ref_code = CODES[0]
        ref_s, ref_t = load(ref_code)
        for code in CODES[1:]:
            s, t = load(code)
            self.assertEqual(sorted(set(ref_s) ^ set(s)), [], "texts only in %s or %s" % (ref_code, code))
            self.assertEqual(sorted(set(ref_t) ^ set(t)), [], "templates only in %s or %s" % (ref_code, code))

    def test_templates_keep_their_placeholders(self):
        for code in CODES:
            _, templates = load(code)
            for en, tr in templates.items():
                with self.subTest(lang=code, text=en[:60]):
                    self.assertTrue(re.search(r"\{\d+\}", en), "a template without {0}")
                    self.assertEqual(sorted(set(re.findall(r"\{\d+\}", en))), sorted(set(re.findall(r"\{\d+\}", tr))))

    def test_html_strings_keep_their_tags(self):
        for code in CODES:
            strings, _ = load(code)
            for en, tr in strings.items():
                if "<" not in en:
                    continue
                with self.subTest(lang=code, text=en[:60]):
                    self.assertEqual(sorted(tags(en)), sorted(tags(tr)))

    def test_no_empty_translation(self):
        for code in CODES:
            strings, templates = load(code)
            empty = [k for k, v in list(strings.items()) + list(templates.items()) if not str(v).strip()]
            self.assertEqual(empty, [], code)

    def test_manual_packs_are_well_formed(self):
        for path in sorted(glob.glob(os.path.join(LANG, "_manual", "*.json"))):
            with open(path, encoding="utf-8") as f:
                m = json.load(f)
            with self.subTest(pack=os.path.basename(path)):
                self.assertEqual(sorted(m), ["_note", "strings", "templates"])
                for en in m["templates"]:
                    self.assertTrue(re.search(r"\{\d+\}", en), en)
                for en in m["strings"]:
                    self.assertFalse(re.search(r"\{\d+\}", en), "belongs in templates: " + en)


class PackTools(unittest.TestCase):
    """tools/pack_tools.py merge: a few new texts are added to a pack; they do not replace it"""

    def test_merge_keeps_what_is_there(self):
        sys.path.insert(0, os.path.join(ROOT, 'tools'))
        import pack_tools
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        put = lambda rel, obj: pack_tools.jsave(os.path.join(tmp, *rel.split('/')), obj)
        put('_catalog.json', {'texts': ['Old', 'New', 'Later'], 'html': [], 'templates': []})
        put('xx.json', {'meta': {'code': 'xx', 'name': 'X', 'native': 'X', 'by': 'someone'}, 'strings': {'Old': 'Alt'}, 'templates': {}})
        put('_parts/xx/done_01.json', {'strings': {'New': 'Neu', 'Old': '', 'Later': ''}, 'templates': {}})
        with mock.patch.object(pack_tools, 'LANG', tmp), mock.patch('builtins.print'):
            self.assertEqual(pack_tools.merge('xx', 'X', 'X'), 1, 'Later is still to be translated')
        pack = pack_tools.jload(os.path.join(tmp, 'xx.json'))
        self.assertEqual(pack['strings'], {'Old': 'Alt', 'New': 'Neu'})
        self.assertEqual(pack['meta']['by'], 'someone')


if __name__ == "__main__":
    unittest.main()
