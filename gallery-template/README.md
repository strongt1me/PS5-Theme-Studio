# PS5 Theme Studio Gallery

Themes for **PS5 Theme Studio** by strongt1me, a modified version of ZhiThemes by Zhi. The Studio's **Gallery**
reads `index.json` from this repository and shows its themes. A theme can be loaded into the Studio or sent straight
to the PS5.

*Deutsch: siehe unten.*

## How the Studio uses this repository

- The Studio reads only `index.json` and the files it names, from this repository.
- Each theme file must have exactly the `size` and `sha256` given in `index.json`. Otherwise the Studio does not
  load it.
- A loaded theme then goes through the same checks as a `.ztheme` file opened from the PC.

## Submitting a theme

**The short way** (PS5 Theme Studio 1.0.9 or newer, a free GitHub account, a ZIP of 25 MB at most):

1. In the Studio open **Gallery > Submit your own theme**, fill in the details and choose **Create ZIP**.
2. Choose **Open GitHub**, drag the ZIP into the form there and send it.

The theme appears in the gallery after a check.

**With a pull request** (for bigger themes, or if you like it better):

1. Export the theme from PS5 Theme Studio (**Export**, a `.ztheme` file, 100 MB at most).
2. Make a 16:9 picture of it (`.png`, `.jpg` or `.webp`, 4 MB at most).
3. Fork this repository, then add the theme with `tools/add_theme.py` (Python 3.8 or newer):

   ```
   python -I -X utf8 tools/add_theme.py . MyTheme.ztheme --id my-theme --name "My Theme" --author "your name" --license "CC BY 4.0" --preview my-theme.jpg --description "One line about it"
   ```

   The tool copies the files to `themes/` and `previews/` and writes the entry, with size and SHA-256, into
   `index.json`.
   With the ZIP from the Studio it is shorter: `python -I -X utf8 tools/add_theme.py . --package gallery-my-theme.zip`
4. Open a pull request.

### Rules

- Only your own work, or pictures, videos, music and fonts you are allowed to share under the licence you give.
- Give a licence, for example `CC BY 4.0`.
- Leave out personal data: account names, avatars, photos of people, your console's IP address.
- One theme per issue or pull request. The same `id` replaces an older version.

## `index.json`

```json
{
  "format": 1,
  "themes": [
    {
      "id": "my-theme",
      "name": "My Theme",
      "author": "your name",
      "license": "CC BY 4.0",
      "file": "themes/my-theme.ztheme",
      "size": 123456,
      "sha256": "64 hex digits",
      "preview": "previews/my-theme.jpg",
      "description": { "en": "One line about it", "de": "Eine Zeile dazu" },
      "added": "2026-12-05"
    }
  ]
}
```

| Field | Rules |
|---|---|
| `id` | a–z, 0–9 and `-`, 48 characters at most |
| `name` | 60 characters at most |
| `author` | 60 characters at most |
| `license` | 40 characters at most |
| `file` | a `.ztheme` file in this repository |
| `size`, `sha256` | must match the file |
| `preview` | optional: `.png`, `.jpg` or `.webp` |
| `description` | optional: text, or one text per language (`en`, `de`, `es`, `fr`, `it`), 300 characters at most |

An entry that breaks these rules is left out of the list.

---

## Deutsch

Themes für **PS5 Theme Studio** von strongt1me, eine geänderte Version von ZhiThemes by Zhi. Die **Galerie** im
Studio liest `index.json` aus diesem Repository und zeigt die Themes daraus an. Ein Theme lässt sich ins Studio
laden oder direkt an die PS5 senden.

**Wie das Studio dieses Repository nutzt:**

- Das Studio liest nur `index.json` und die Dateien, die darin stehen.
- Jede Theme-Datei muss genau die Größe (`size`) und die Prüfsumme (`sha256`) aus `index.json` haben. Sonst lädt
  das Studio sie nicht.
- Ein geladenes Theme durchläuft danach dieselben Prüfungen wie eine `.ztheme` vom PC.

**Theme einreichen, der kurze Weg** (ab PS5 Theme Studio 1.0.9, kostenloses GitHub-Konto, ZIP bis 25 MB):

1. Öffne im Studio **Galerie > Eigenes Theme einreichen**, trage die Angaben ein und wähle **ZIP erstellen**.
2. Wähle **GitHub öffnen**, zieh die ZIP dort in das Formular und sende es ab.

Nach einer Prüfung erscheint das Theme in der Galerie.

**Per Pull Request** (für größere Themes, oder wenn dir das lieber ist):

1. Exportiere das Theme im Studio als `.ztheme`, höchstens 100 MB.
2. Lege ein 16:9-Vorschaubild an (`.png`, `.jpg` oder `.webp`, höchstens 4 MB).
3. Forke dieses Repository und trage das Theme mit `tools/add_theme.py` ein (Befehle siehe oben).
4. Stelle einen Pull Request.

**Regeln:**

- Nur eigene Arbeit, oder Bilder, Videos, Musik und Schriften, die du unter der angegebenen Lizenz weitergeben
  darfst.
- Gib immer eine Lizenz an.
- Keine persönlichen Daten: keine Kontonamen, keine Avatare, keine Fotos von Personen, keine IP-Adresse der
  Konsole.
