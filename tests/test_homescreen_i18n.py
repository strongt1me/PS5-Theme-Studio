"""build/homescreen_i18n/: the languages of Home Screen Manager's menu (German, Spanish, French, Italian), and how
build/homescreen_bundle.py puts them into the two pages of the source. What the block does with them in a page:
tests/studio/homescreen-menu-i18n.test.mjs."""
import io
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
import homescreen_bundle as hb  # noqa: E402

PLAIN_TAGS = "b|i|em|strong|u|br|kbd"          # the tags an entry may carry: the block builds nothing else
MENU = ('<!DOCTYPE html>\n<html lang="en">\n<head><title>Home Screen Manager</title></head>\n<body>\n'
        '<button id="themeBtn">Light mode</button>\n<script>\nvar a = 1;\nfunction b() {}\n</script>\n<div id="toast"></div>\n'
        '</body>\n</html>\n').encode()
FOLDER = MENU.replace(b"Home Screen Manager", b"Folder").replace(b'<button id="themeBtn">Light mode</button>\n', b"")
EMBED = ('import sys\ndata = open(sys.argv[1], "rb").read()\n'
         'open(sys.argv[2], "w").write("/* %s: %d bytes */\\n" % (sys.argv[3], len(data)))\n').encode()


def pages():
    """The parts of a source tree that add_languages() touches."""
    return {"web/index.html": MENU, "web/folder.html": FOLDER, "tools/embed.py": EMBED,
            "src/webui_html.h": b"/* old */\n", "src/folder_html.h": b"/* old */\n"}


def problems(key, text, lang):
    """What is wrong with one translation, as short notes."""
    out = []
    if sorted(re.findall(r"\{(\d)(?::[tn])?\}", key)) != sorted(re.findall(r"\{(\d)\}", text)):
        out.append("its {0} {1} ... are not the ones of the English text")
    if re.search(r"\{\d:[tn]\}", text):
        out.append("':n' and ':t' belong to the English text only")
    if re.search(r"[{}]", re.sub(r"\{\d\}", "", text)):
        out.append("a brace that is no placeholder")
    if sorted(re.findall(r"</?[a-z]+>", key)) != sorted(re.findall(r"</?[a-z]+>", text)):
        out.append("its tags are not the ones of the English text")
    if re.search(r"<(?!/?(?:%s)>)" % PLAIN_TAGS, text):
        out.append("a '<' that is not one of the plain tags")

    def end(s):
        m = re.search(r"(…|\.\.\.|[.:!?)])$", re.sub(r"</[a-z]+>$", "", s.rstrip()))
        return m.group(1) if m else ""
    if end(key) != end(text) and not (end(key) in ("", ")") and end(text) in ("", ")")):
        out.append("ends with %r, the English text with %r" % (end(text), end(key)))
    if "..." in text and "..." not in key:
        out.append("three dots instead of …")
    if text != text.strip() or "  " in text:
        out.append("a space at an end, or two in a row")
    if key[:1].isupper() and text[:1].islower():
        out.append("starts lower-case, the English text does not")
    if key[:1].islower() and text[:1].isupper() and lang != "de":      # a part of a list; German nouns keep theirs
        out.append("starts with a capital, the English text does not")
    if "\u2014" in text and "\u2014" not in key:
        out.append("a dash (—) the English text does not have")
    if lang == "fr":
        own = text
        for quoted in re.findall(r'"([^"]+)"', key):                  # a line of the log, given as the log has it
            own = own.replace(quoted, "")
        own = re.sub(r"https?://\S+|\(\?\)|<[^>]*>", "", own)
        if re.search(r"[^\s\u00a0\u202f][;!?]", own) or re.search(r"[^\s\u00a0\u202f:/\d]:(?!//)", own):
            out.append("French: a no-break space belongs before ; : ! ?")
        if re.search(r" [;:!?]", own):
            out.append("French: a plain space before ; : ! ? (U+00A0 it is)")
    return out


class Tables(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = hb.i18n_files()
        cls.keys, cls.tables, cls.folder = hb.i18n_tables(cls.src)

    def test_every_language_has_every_text_in_the_same_order(self):
        self.assertEqual(hb.LANGS, ("de", "es", "fr", "it"))
        self.assertGreater(len(self.keys), 800)
        for code in hb.LANGS:
            self.assertEqual(list(self.tables[code]), self.keys, code)
        self.assertEqual(sorted(hb.I18N_FILES), sorted(os.listdir(hb.I18N)))
        for name, data in self.src.items():
            self.assertNotIn(b"\r\n", data, name)
            if name.endswith(".json"):                                  # written the same way every time
                want = json.dumps(json.loads(data.decode("utf-8")), ensure_ascii=False, indent=1) + "\n"
                self.assertEqual(data.decode("utf-8"), want, name)

    def test_the_translations_keep_placeholders_tags_and_ends(self):
        bad = []
        for code in hb.LANGS:
            for key in self.keys:
                bad += ["%s: %s\n   %s\n   %s" % (code, note, key, self.tables[code][key])
                        for note in problems(key, self.tables[code][key], code)]
        self.assertEqual(bad, [], "\n" + "\n".join(bad[:20]))

    def test_the_check_finds_what_it_is_for(self):
        for key, text, lang, part in (
                ("{0:n} of {1:n}", "{0} von {2}", "de", "{0} {1}"), ("{0:n} tiles", "{0:n} Kacheln", "de", "':n'"),
                ("Press <b>Edit</b>.", "Drücke Bearbeiten.", "de", "tags"), ("Saved.", "Gespeichert", "de", "ends with"),
                ("Saving…", "Speichern...", "de", "three dots"), ("Open", "ouvrir", "fr", "lower-case"),
                ("games", "Jeux", "fr", "capital"), ("Sort by:", "Trier par:", "fr", "no-break"),
                ("Really?", "Vraiment ?", "fr", "plain space"), ("A, b", "A — b", "de", "dash"),
                ("Open", "<a>Öffnen</a>", "de", "plain tags"), ("Open", "Öffnen ", "de", "space")):
            self.assertTrue(any(part in note for note in problems(key, text, lang)), (key, text))
        self.assertEqual(problems("Sort by:", "Trier par\u00a0:", "fr"), [])
        self.assertEqual(problems("games", "Spiele-Tab", "de"), [])
        self.assertEqual(problems('See "a: b" in the log.', "Voir «\u00a0a: b\u00a0» dans le journal.", "fr"), [])

    def test_a_pattern_is_what_the_block_takes_for_one(self):
        # {0} any text, {0:n} a number, {0:t} a text that is looked up itself: nothing else, each number once
        for key in self.keys:
            marks = re.findall(r"\{[^{}]*\}", key)
            for mark in marks:
                self.assertRegex(mark, r"^\{\d(:[tn])?\}$", key)
            numbers = [m[1] for m in marks]
            self.assertEqual(sorted(numbers), [str(i) for i in range(len(numbers))], key)
            self.assertFalse(re.search(r"\}\{", key), key)              # two in a row cannot be told apart
        patterns = [k for k in self.keys if "{" in k]
        self.assertGreater(len(patterns), 150)
        # a count is never taken for a name: "3 folders removed, 2 tiles shown again" is two entries, not one
        self.assertIn("{0:n} tiles shown again", self.keys)
        self.assertNotIn("{0} tiles shown again", self.keys)

    def test_the_folder_page_gets_its_own_short_list(self):
        self.assertTrue(set(self.folder) <= set(self.keys))
        self.assertLess(len(self.folder), 60)                           # what the page says itself and what the server answers it
        for key in ("Folder", "Sort by:", "Most Recent", "Edit this folder in Home Screen Manager", "Folder not found."):
            self.assertIn(key, self.folder)

    def test_a_broken_table_is_refused(self):
        def changed(name, edit):
            table = json.loads(self.src[name].decode("utf-8"))
            edit(table)
            return dict(self.src, **{name: json.dumps(table, ensure_ascii=False).encode("utf-8")})
        first = self.keys[0]
        for src in (changed("fr.json", lambda t: t.pop(first)), changed("it.json", lambda t: t.update({"A new text": "x"})),
                    changed("es.json", lambda t: t.update({first: ""})), changed("folder.json", lambda t: t.append("Not a text")),
                    dict(self.src, **{"de.json": b'{"Cancel": "a", "Cancel": "b"}'})):
            with self.assertRaises(SystemExit):
                hb.i18n_tables(src)


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = hb.i18n_files()

    def test_the_block_carries_the_texts_and_cannot_end_its_script(self):
        keys, tables, folder = hb.i18n_tables(self.src)
        menu = hb.i18n_script(self.src, True)
        self.assertTrue(menu.startswith("<script>\n") and menu.endswith("</script>\n"))
        body = menu[len("<script>\n"):-len("</script>\n")]
        self.assertNotIn("</script", body.lower())
        self.assertNotIn("<!--", body)
        self.assertNotIn("HSM_I18N_", body)                              # both marks are filled in
        self.assertIn("var PICKER = true;", body)
        data = json.loads(re.search(r"var DATA = (\{.*?\});\n", body, re.S).group(1))
        self.assertEqual(data["k"], keys)
        self.assertEqual(sorted(data["t"]), sorted(hb.LANGS))
        for code in hb.LANGS:
            self.assertEqual(data["t"][code], [tables[code][k] for k in keys])
        self.assertIn("\\u003cb>", body)                                 # a "<" of a text never opens a tag in the page
        small = hb.i18n_script(self.src, False, set(folder))
        self.assertIn("var PICKER = false;", small)
        self.assertEqual(json.loads(re.search(r"var DATA = (\{.*?\});\n", small, re.S).group(1))["k"],
                         [k for k in keys if k in folder])
        self.assertLess(len(small), len(menu) // 10)
        for broken in (b"var a = '</script>';", self.src["runtime.js"] + b"/*HSM_I18N_PICKER*/false", b"var DATA = 1;"):
            with self.assertRaises(SystemExit):
                hb.i18n_script(dict(self.src, **{"runtime.js": broken}), True)

    def test_the_block_goes_to_the_end_of_the_page(self):
        block = "<script>\nvar x;\n</script>\n"
        out = hb.with_languages(MENU, block).decode()
        self.assertEqual(out.replace(block, ""), MENU.decode())          # the page itself is as it was
        self.assertTrue(out.endswith(block + "</body>\n</html>\n"))
        # the page's own script keeps its line numbers (it names a line when it fails), and <html lang> its place
        self.assertEqual(out[:out.index("</script>")], MENU.decode()[:MENU.decode().index("</script>")])
        self.assertIn('<html lang="en"', out[:400])
        for odd in (MENU.replace(b"<script>", b"<script>\n</script>\n<script>", 1), MENU.replace(b"</body>", b""),
                    MENU.replace(b'lang="en"', b'lang="de"'), MENU.replace(b"<script>", b'<script src="a.js">'),
                    MENU.replace(b"</body>", b"").replace(b"<script>", b"</body><script>")):
            with self.assertRaises(SystemExit):
                hb.with_languages(odd, block)

    def test_both_pages_and_their_headers_are_made_again(self):
        files = pages()
        before = dict(files)
        hb.add_languages(files)
        menu, folder = files["web/index.html"].decode(), files["web/folder.html"].decode()
        self.assertIn("var PICKER = true;", menu)
        self.assertIn("var PICKER = false;", folder)                     # the switch is in the menu only
        self.assertGreater(len(menu), 5 * len(folder))
        for page, header, symbol, _ in hb.PAGES:
            self.assertEqual(files[header], b"/* %s: %d bytes */\n" % (symbol.encode(), len(files[page])))
            self.assertNotEqual(files[page], before[page])
        self.assertEqual(files["tools/embed.py"], EMBED)
        for name in hb.I18N_FILES:                                       # what the block was made of goes with the source
            self.assertEqual(files[hb.I18N_TREE + name], self.src[name])
        self.assertEqual(len(files), len(before) + len(hb.I18N_FILES))
        for gone in ("web/folder.html", "src/webui_html.h", "tools/embed.py"):
            files = pages()
            del files[gone]
            with self.assertRaises(SystemExit):
                hb.add_languages(files)

    def test_the_block_is_written_for_the_ps5_browser(self):
        code = re.sub(r"/\*.*?\*/", "", self.src["runtime.js"].decode("utf-8"), flags=re.S)
        for part in ("=>", "`", "(?<", "\nlet ", " let ", "const ", "class ", "async ", "...", ".includes(", "innerHTML"):
            self.assertNotIn(part, code)
        with io.open(os.path.join(ROOT, "tests", "studio", "homescreen-menu-i18n.test.mjs"), encoding="utf-8") as f:
            self.assertIn("build', 'homescreen_i18n'", f.read())         # the block itself is tested there


if __name__ == "__main__":
    unittest.main()
