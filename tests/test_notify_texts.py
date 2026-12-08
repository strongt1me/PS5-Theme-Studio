"""The table of the PS5 notifications (build/creator_notify_texts.py)."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build"))
import creator_notify_texts as nt  # noqa: E402

DE, IT, ES, FR, EN, JA = 4, 5, 3, 2, 1, 0


class NotifyTexts(unittest.TestCase):
    def test_rows_are_complete(self):
        nt.check_rows()

    def test_no_row_hides_a_later_one(self):
        for i, row in enumerate(nt.ROWS):
            n = iter(range(1, 10))
            sample = re.sub(r"%[se]", lambda m: "Ab%d" % next(n), row[0])
            for earlier in nt.ROWS[:i]:
                self.assertIsNone(nt._match(earlier[0], sample),
                                  "%r is matched by the earlier row %r" % (row[0], earlier[0]))

    def test_languages(self):
        self.assertEqual([nt.lang_index(v) for v in (4, 5, 3, 20, 2, 22, 1, 0, 18, 6)], [1, 2, 3, 3, 4, 4, 0, 0, 0, 0])

    def test_payload(self):
        self.assertEqual(nt.translate("ZhiThemes: injection failed", DE)[0],
                         "PS5 Theme Studio: Einschleusen fehlgeschlagen")
        self.assertEqual(nt.translate("ZhiThemes: injection failed", JA)[0], "PS5 Theme Studio: injection failed")
        self.assertEqual(nt.translate("ZhiThemes can't run together with HomeHider.\n"
                                      "Restart the PS5 and load ZhiThemes without it.", IT)[0],
                         "PS5 Theme Studio non può funzionare insieme a HomeHider.\n"
                         "Riavvia la PS5 e carica PS5 Theme Studio senza di esso.")
        self.assertEqual(nt.translate("ZhiThemes 0.2 crashed twice, so ZhiThemes (previous) is back.\n"
                                      "Options > ZhiThemes > Updates: try again or report the problem.", DE)[0],
                         "PS5 Theme Studio 0.2 ist zweimal abgestürzt, daher ist Version (vorherige) zurück.\n"
                         "Optionen > PS5 Theme Studio > Updates: erneut versuchen oder das Problem melden.")

    def test_updates(self):
        self.assertEqual(nt.prefixed("version 1.0.0 is the latest.", DE), "PS5 Theme Studio: Version 1.0.0 ist aktuell.")
        self.assertEqual(nt.prefixed("downloading version 1.0.1...", FR),
                         "PS5 Theme Studio\u00a0: Téléchargement de la version 1.0.1…")
        self.assertEqual(nt.prefixed("version 1.0.1 is installed. Restart the PS5 to use it (ZhiThemes was already "
                                     "loaded 3 times since the PS5 started).", DE),
                         "PS5 Theme Studio: Version 1.0.1 ist installiert. Starte die PS5 neu, um sie zu nutzen "
                         "(PS5 Theme Studio wurde seit dem Start der PS5 schon 3-mal geladen).")
        self.assertEqual(nt.prefixed("the update information is not signed by PS5 Theme Studio", IT),
                         "PS5 Theme Studio: Le informazioni sull'aggiornamento non sono firmate da PS5 Theme Studio")
        self.assertEqual(nt.prefixed("cannot start the update", ES),
                         "PS5 Theme Studio: No se puede iniciar la actualización")

    def test_start_notification_is_left_alone(self):
        welcome = "Willkommen bei PS5 Theme Studio!\nBasiert auf ZhiThemes by Zhi 0.1.1-alpha (geänderte Version)."
        self.assertEqual(nt.translate(welcome, DE), (welcome, False))

    def test_module(self):
        self.assertEqual(nt.prefixed("installing Neon.ztheme from USB...", DE),
                         "PS5 Theme Studio: Installiere Neon.ztheme vom USB-Stick ...")
        self.assertEqual(nt.prefixed("installing Neon.ztheme from USB...", EN),
                         "PS5 Theme Studio: Installing Neon.ztheme from USB...")
        self.assertEqual(nt.prefixed("theme Neon installed from USB and in use"
                                     " (a USB stick with ZhiThemes/no_theme keeps ZhiThemes off)", DE),
                         "PS5 Theme Studio: Theme Neon vom USB-Stick installiert und aktiv"
                         " (ein USB-Stick mit ZhiThemes/no_theme lässt die Themes aus)")
        self.assertEqual(nt.prefixed("theme Neon in use", FR), "PS5 Theme Studio\u00a0: Thème Neon utilisé")
        self.assertEqual(nt.prefixed("Neon.ztheme not installed: broken ZIP file (now Neon.ztheme.failed)", ES),
                         "PS5 Theme Studio: Neon.ztheme no instalado: archivo ZIP dañado (ahora Neon.ztheme.failed)")
        self.assertEqual(nt.prefixed("neon.zip not installed: cannot write /data/ZhiThemes/Themes/neon/theme.js", DE),
                         "PS5 Theme Studio: neon.zip nicht installiert: "
                         "/data/ZhiThemes/Themes/neon/theme.js kann nicht geschrieben werden")
        self.assertEqual(nt.prefixed("backup: no USB stick found", DE), "PS5 Theme Studio: Sicherung: kein USB-Stick gefunden")
        self.assertEqual(nt.prefixed("themes backed up to USB: ZhiThemes/Backup-1 (12 files, 3.4 MB, 2 failed)", DE),
                         "PS5 Theme Studio: Themes auf USB gesichert: ZhiThemes/Backup-1 (12 Dateien, 3.4 MB, 2 fehlgeschlagen)")
        self.assertEqual(nt.prefixed("themes backed up to USB: ZhiThemes/Backup-1 (12 files, 3.4 MB)", DE),
                         "PS5 Theme Studio: Themes auf USB gesichert: ZhiThemes/Backup-1 (12 Dateien, 3.4 MB)")
        self.assertEqual(nt.prefixed("avatar me.gif is 640x480 (the PS5 plays 300x300): shown still", DE),
                         "PS5 Theme Studio: Avatar me.gif ist 640x480 (die PS5 spielt 300x300 ab): "
                         "wird als Standbild gezeigt")
        self.assertEqual(nt.prefixed("ZhiThemes is off", DE), "PS5 Theme Studio: Themes sind aus (PS5-Standard)")
        self.assertEqual(nt.prefixed("another theme is being installed", IT),
                         "PS5 Theme Studio: È in corso l'installazione di un altro tema")  # accented capital too

    def test_unknown_message_is_sent_as_it_is(self):
        self.assertEqual(nt.prefixed("something new", DE), "PS5 Theme Studio: something new")
        self.assertEqual(nt.prefixed("x.ztheme not installed: something new", DE),
                         "PS5 Theme Studio: x.ztheme nicht installiert: something new")

    def test_header(self):
        h = nt.header()
        self.assertIn("namespace zt_i18n", h)
        self.assertIn('"PS5 Theme Studio\u00a0: "', h)  # French: no-break space before the colon
        self.assertNotIn("@ROWS@", h)


if __name__ == "__main__":
    unittest.main()
