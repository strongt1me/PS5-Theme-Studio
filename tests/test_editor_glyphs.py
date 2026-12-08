"""The editor opens in the PS5's web browser too: no character there that no PS5 font has.

The PS5 browser (firmware 12.00) shows a box with a question mark for these; none of the
47 fonts in /preinst/common/font, /system/common/font2 and /system_ex/common_ex/font2
has them (checked 2026-12-08). Use ▼ ▲ × or a drawn SVG instead.
"""
import glob
import os
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MISSING_ON_PS5 = {
    "▾": "small down triangle (use ▼)",
    "▴": "small up triangle (use ▲)",
    "⌄": "down arrowhead (use ▼)",
    "✕": "multiplication x (use ×)",
    "⨯": "cross product (use ×)",
    "↺": "anticlockwise arrow (draw an SVG)",
    "↻": "clockwise arrow (draw an SVG)",
    "⟲": "anticlockwise gapped circle arrow (draw an SVG)",
    "⟳": "clockwise gapped circle arrow (draw an SVG)",
    "↶": "anticlockwise semicircle arrow (draw an SVG)",
    "↷": "clockwise semicircle arrow (draw an SVG)",
    "▭": "white rectangle (draw an SVG)",
    "▯": "white vertical rectangle (draw an SVG)",
}


def editor_files():
    yield os.path.join(ROOT, "app", "src", "editor.src.html")
    yield os.path.join(ROOT, "app", "src", "i18n.js")
    yield os.path.join(ROOT, "app", "editor.html")
    for path in sorted(glob.glob(os.path.join(ROOT, "lang", "*.json"))):
        if not os.path.basename(path).startswith("_"):
            yield path
    # the hand-written texts merged on top of each pack
    for path in sorted(glob.glob(os.path.join(ROOT, "lang", "_manual", "*.json"))):
        yield path


class EditorGlyphs(unittest.TestCase):
    def test_no_character_the_ps5_cannot_show(self):
        for path in editor_files():
            with open(path, encoding="utf-8") as f:
                text = f.read()
            for ch, what in MISSING_ON_PS5.items():
                i = text.find(ch)
                self.assertEqual(i, -1, "%s: U+%04X %s near %r" % (
                    os.path.relpath(path, ROOT), ord(ch), what, text[max(0, i - 40):i + 10]))


if __name__ == "__main__":
    unittest.main()
