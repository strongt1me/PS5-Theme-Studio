# Contributing to PS5 Theme Studio

*Deutsch: [unten aufklappen](#deutsch).*

Thank you for helping! Bug reports, ideas, translations and fixes are all welcome.

## Bugs and ideas

Open an [issue](https://github.com/strongt1me/PS5-Theme-Studio/issues/new/choose). For a bug, the form asks for the version, the PS5 firmware and the logs (on the PS5: *Options > PS5 Theme Studio > Tools > Copy logs to USB*). English or German are both fine.

## Translations

The Studio speaks English, German, Spanish, French and Italian. A new language, or a better wording in one of them, is a great first contribution. You don't need to do every part at once: the Studio texts alone already help, and English stands in for anything not translated yet.

Language codes are the short ones (`pt`, `nl`, `pl`, or `pt-BR` where it matters). Write the way the language already reads in the Studio: in German, for example, the Studio says *du*. Keep the names of the PS5's own menus as the PS5 shows them in that language.

| Part | Where | How to check |
| --- | --- | --- |
| **1. Studio** (the app on the PC) | `studio/i18n/<code>.json`: copy `en.json`, translate the values, keep the keys and every `{placeholder}`. Then add the language to `LANGS` in `studio/js/i18n.js`. | `python -I -X utf8 tools/check_studio_i18n.py <code>` |
| **2. Theme settings and classic editor** (field names and hints, the editor in the PS5 browser) | `lang/<code>.json`, keyed by the English text. `python -I -X utf8 tools/pack_tools.py skeleton <code>` cuts the list of texts into files `lang/_parts/<code>/todo_NN.json`; translate each into a `done_NN.json` of the same shape, then `pack_tools.py merge <code> <English name> <native name>`. Corrections by hand go into `lang/_manual/<code>.json`. | `python -I -X utf8 tools/pack_tools.py check <code>`, then `python -I tools/build_editor.py` (rebuilds `app/editor.html`) |
| **3. PS5** (the menu on the PS5, its notices) | The menu: `ZT_TEXT` in `app/theme.js`, one line per language (many languages are already there). The notifications: `build/creator_notify_texts.py`. | `python -I -m unittest discover -s tests -p test_notify_texts.py`. The texts reach the PS5 with the next payload build, which the maintainer makes. |
| **4. Guides** (quick start, manual, FAQ) | `docs/manual/<code>/quickstart.html`, `manual.html`, `faq.html`, with the same sections as `docs/manual/en/`. Add the language to `docs/manual/manual.json` (titles, file names), to `FRAME` and `MONTHS` in `tools/build_docs.py`, and sample data to `SAMPLE` in `tools/docs_shots.mjs`. | `python -I -X utf8 tools/build_docs.py --check` |
| **5. Home Screen Manager's menu** (on port 9797, in the PS5 browser) | `build/homescreen_i18n/<code>.json`, keyed by the English text of the menu: copy `de.json`, translate the values, keep every `{0}`, every tag such as `<b>` and the order of the entries. For a new language, add the code to `LANGS` in `build/homescreen_bundle.py`, its name to `NAMES` and `ORDER` in `build/homescreen_i18n/runtime.js`, and the code to the two tests. | `python -I -X utf8 -m unittest discover -s tests -p test_homescreen_i18n.py` and `node --test tests/studio/homescreen-menu-i18n.test.mjs`. Every change here changes the Home Screen Manager inside the payload: the maintainer renews its checksums in `build/homescreen_bundle.py` with the next payload build. |

Once a language is in `LANGS` (part 1), the guides (part 4) are needed too: the release tools refuse to build without them. If you only translate part 1, say so in the pull request, and the guides can follow later or from someone else.

## Code

- The [README](README.md#for-developers) describes how the project is laid out, how to start it and how to build the payload.
- Change `app/src/editor.src.html`, not `app/editor.html`: `python -I tools/build_editor.py` builds the latter.
- Keep pull requests small and about one thing. Say what you tried, and on which firmware if the PS5 was involved.

## Before you open a pull request

These checks run on GitHub for every pull request too (*Checks*). They need neither a console nor the ELF build:

```
python -I -X utf8 -m unittest discover -s tests
node --test "tests/studio/*.test.mjs"
python -I -X utf8 tools/check_studio_i18n.py
python -I -X utf8 tools/build_editor.py --check
python -I -X utf8 tools/build_docs.py --check
```

For changes you can see, `node tools/studio_audit.mjs` (Studio) and `node tools/ui_audit.mjs` (classic editor) open every view in every language and report cut-off texts, texts left in English and too little contrast. They need Edge or Chrome.

## Please keep in mind

- PS5 Theme Studio is a modified version of ZhiThemes by Zhi and is licensed under the [GPL-3.0](LICENSE). What you contribute is published under the same licence. The attribution "ZhiThemes by Zhi" stays ([NOTICE](NOTICE)).
- No pictures, videos, fonts or themes whose rights you don't hold, and nothing from Sony's firmware.
- No private data in files or screenshots: no IP addresses of your own (examples use `192.168.0.50`), no account names, no API keys.

---

<details>
<summary id="deutsch"><b>Deutsch – hier klicken</b></summary>

### Mitmachen bei PS5 Theme Studio

Danke für deine Hilfe! Fehlermeldungen, Ideen, Übersetzungen und Korrekturen sind alle willkommen.

#### Fehler und Ideen

Eröffne ein [Issue](https://github.com/strongt1me/PS5-Theme-Studio/issues/new/choose). Bei einem Fehler fragt das Formular nach Version, PS5-Firmware und Logs (auf der PS5: *Optionen > PS5 Theme Studio > Werkzeuge > Logs auf USB kopieren*). Deutsch oder Englisch, beides geht.

#### Übersetzungen

Das Studio spricht Deutsch, Englisch, Spanisch, Französisch und Italienisch. Eine neue Sprache oder eine bessere Formulierung ist ein guter erster Beitrag. Du musst nicht alles auf einmal machen: Schon die Texte des Studios helfen, und was noch fehlt, erscheint auf Englisch.

Sprachcodes sind die kurzen (`pt`, `nl`, `pl`, oder `pt-BR`, wo es darauf ankommt). Schreib so, wie die Sprache im Studio schon klingt: Auf Deutsch sagt das Studio zum Beispiel *du*. Die Namen der PS5-eigenen Menüs bleiben so, wie die PS5 sie in dieser Sprache zeigt.

| Teil | Wo | Prüfen |
| --- | --- | --- |
| **1. Studio** (die App am PC) | `studio/i18n/<code>.json`: `en.json` kopieren, die Werte übersetzen, Schlüssel und jeden `{Platzhalter}` behalten. Dann die Sprache in `LANGS` in `studio/js/i18n.js` eintragen. | `python -I -X utf8 tools/check_studio_i18n.py <code>` |
| **2. Theme-Einstellungen und klassischer Editor** (Feldnamen und Hinweise, der Editor im PS5-Browser) | `lang/<code>.json`, mit dem englischen Text als Schlüssel. `python -I -X utf8 tools/pack_tools.py skeleton <code>` teilt die Liste der Texte in Dateien `lang/_parts/<code>/todo_NN.json`; jede in eine `done_NN.json` mit gleichem Aufbau übersetzen, dann `pack_tools.py merge <code> <englischer Name> <eigener Name>`. Korrekturen von Hand kommen in `lang/_manual/<code>.json`. | `python -I -X utf8 tools/pack_tools.py check <code>`, dann `python -I tools/build_editor.py` (baut `app/editor.html` neu) |
| **3. PS5** (das Menü auf der PS5, ihre Meldungen) | Das Menü: `ZT_TEXT` in `app/theme.js`, eine Zeile je Sprache (viele Sprachen sind schon da). Die Benachrichtigungen: `build/creator_notify_texts.py`. | `python -I -m unittest discover -s tests -p test_notify_texts.py`. Auf die PS5 kommen die Texte mit dem nächsten Payload-Build, den der Maintainer macht. |
| **4. Anleitungen** (Kurzanleitung, Handbuch, FAQ) | `docs/manual/<code>/quickstart.html`, `manual.html`, `faq.html`, mit denselben Abschnitten wie `docs/manual/en/`. Die Sprache in `docs/manual/manual.json` (Titel, Dateinamen), in `FRAME` und `MONTHS` in `tools/build_docs.py` und Beispieldaten in `SAMPLE` in `tools/docs_shots.mjs` eintragen. | `python -I -X utf8 tools/build_docs.py --check` |
| **5. Menü von Home Screen Manager** (auf Port 9797, im PS5-Browser) | `build/homescreen_i18n/<code>.json`, mit dem englischen Text des Menüs als Schlüssel: `de.json` kopieren, die Werte übersetzen, jedes `{0}`, jedes Tag wie `<b>` und die Reihenfolge der Einträge behalten. Für eine neue Sprache den Code in `LANGS` in `build/homescreen_bundle.py`, ihren Namen in `NAMES` und `ORDER` in `build/homescreen_i18n/runtime.js` und den Code in den beiden Tests eintragen. | `python -I -X utf8 -m unittest discover -s tests -p test_homescreen_i18n.py` und `node --test tests/studio/homescreen-menu-i18n.test.mjs`. Jede Änderung hier ändert den Home Screen Manager in der Payload: Seine Prüfsummen in `build/homescreen_bundle.py` erneuert der Maintainer mit dem nächsten Payload-Build. |

Steht eine Sprache in `LANGS` (Teil 1), braucht sie auch die Anleitungen (Teil 4): Die Release-Werkzeuge bauen sonst nicht. Übersetzt du nur Teil 1, schreib das in den Pull Request; die Anleitungen können später oder von jemand anderem kommen.

#### Code

- Die [README](README.md#for-developers) beschreibt den Aufbau, den Start und den Bau der Payload.
- `app/src/editor.src.html` ändern, nicht `app/editor.html`: Diese baut `python -I tools/build_editor.py`.
- Pull Requests klein halten, eine Sache je PR. Schreib dazu, was du ausprobiert hast, und auf welcher Firmware, wenn die PS5 beteiligt war.

#### Bevor du einen Pull Request öffnest

Diese Prüfungen laufen auch auf GitHub bei jedem Pull Request (*Checks*). Sie brauchen weder Konsole noch ELF-Build:

```
python -I -X utf8 -m unittest discover -s tests
node --test "tests/studio/*.test.mjs"
python -I -X utf8 tools/check_studio_i18n.py
python -I -X utf8 tools/build_editor.py --check
python -I -X utf8 tools/build_docs.py --check
```

Für sichtbare Änderungen öffnen `node tools/studio_audit.mjs` (Studio) und `node tools/ui_audit.mjs` (klassischer Editor) jede Ansicht in jeder Sprache und melden abgeschnittene Texte, Texte, die noch Englisch sind, und zu wenig Kontrast. Sie brauchen Edge oder Chrome.

#### Bitte beachten

- PS5 Theme Studio ist eine geänderte Version von ZhiThemes von Zhi und steht unter der [GPL-3.0](LICENSE). Was du beiträgst, erscheint unter derselben Lizenz. Die Namensnennung „ZhiThemes by Zhi“ bleibt ([NOTICE](NOTICE)).
- Keine Bilder, Videos, Schriften oder Themes, an denen du keine Rechte hast, und nichts aus Sonys Firmware.
- Keine privaten Daten in Dateien oder Screenshots: keine eigenen IP-Adressen (Beispiele nutzen `192.168.0.50`), keine Kontonamen, keine API-Schlüssel.

</details>
