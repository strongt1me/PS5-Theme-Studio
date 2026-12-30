#!/usr/bin/env python3
"""A release of PS5 Theme Studio, step by step (Windows, run from anywhere in the repository).

  python tools/release.py status                 where the release stands and what comes next
  python tools/release.py bump 1.0.9 [--summary "..." --summary-de "..."]
                                                 the new version in every place that names it, BUILD + 1,
                                                 a new BUILD_EPOCH, and the "Unreleased" part of both
                                                 changelogs turned into the entry of this version
  python tools/release.py build --notes "..."    ELF (clean build), signed update/latest.json with these notes
                                                 (shown on the PS5, at most 600 bytes), new guide screenshots
  python tools/release.py check                  every check GitHub runs, plus: one version everywhere, the ELF
                                                 is this release's and fits update/latest.json, guides reviewed
  python tools/release.py stage                  (after the commit) tag v<version>, guides from the tag, the ZIP,
                                                 every file of the release in release/upload/<version>/ with
                                                 SHA256SUMS.txt, its signature (.sig, update key) and the
                                                 release page (release-notes.md)
  python tools/release.py publish [--yes]        push the tag, the GitHub release with every file, then main;
                                                 checks what the consoles will read. Asks first (--yes: does not)

Between build and stage: read the guides through (docs/manual/<language>/), change what is new, set
"reviewed_for" in docs/manual/manual.json to the new version, then commit. Nothing here commits for you.

The version lives in build/studio_release.py; `bump` writes it into the other places (app/server.py,
studio/brand.json, the bug report template, both READMEs) and tests/test_release.py fails when one differs.
"""
import argparse
import datetime
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "build"))
sys.path.insert(0, HERE)
import studio_release as rel  # noqa: E402
import homescreen_bundle as hh  # noqa: E402

# every place besides build/studio_release.py that names the version: (file, pattern of the version
# as group "v"); each pattern has to match exactly once
VERSION_PLACES = [
    ("build/studio_release.py", r'^VERSION = "(?P<v>[^"]*)"'),
    ("app/server.py", r"^STUDIO_VERSION = '(?P<v>[^']*)'"),
    ("studio/brand.json", r'^\s*"version": "(?P<v>[^"]*)"'),
    (".github/ISSUE_TEMPLATE/bug_report.yml", r'^\s*placeholder: "(?P<v>\d+\.\d+\.\d+)"'),
    ("README.md", r'alt="Version (?P<v>[^"]*)"'),
    ("README.md", r'badge/version-(?P<v>[0-9.]+)-'),
    ("README.de.md", r'alt="Version (?P<v>[^"]*)"'),
    ("README.de.md", r'badge/Version-(?P<v>[0-9.]+)-'),
]
CHANGELOGS = {"en": ("CHANGELOG.md", "## Unreleased"), "de": ("CHANGELOG.de.md", "## Noch nicht veröffentlicht")}
ELF = os.path.join("release", "ZhiThemes-Creator.elf")
ELF_RECORD = os.path.join("release", "ZhiThemes-Creator.built.json")  # what the ELF was built from (cmd_build)
MANIFEST = os.path.join("update", "latest.json")
MANUAL_META = os.path.join("docs", "manual", "manual.json")
UPLOAD = os.path.join("release", "upload")
SUMS = "SHA256SUMS.txt"
SIG = SUMS + ".sig"  # Ed25519 signature of SHA256SUMS.txt with the update key (tools/verify_release.py checks it)
NOTES = "release-notes.md"
# git push through the GitHub CLI's login (works wherever `gh auth login` was done)
GIT_PUSH = ["git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential", "push"]
LANG_NAMES = {"en": "English", "de": "Deutsch", "es": "Español", "fr": "Français", "it": "Italiano"}


# ---------------------------------------------------------------- small helpers
def path(rel_path, root=ROOT):
    return os.path.join(root, *rel_path.split("/"))


def read(p):
    with io.open(p, encoding="utf-8", newline="") as f:
        return f.read()


def write(p, text):
    with io.open(p, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fail(msg):
    sys.exit("ERROR: " + msg)


def step(msg):
    print("\n==> " + msg, flush=True)


def run(cmd, **kw):
    print("$ " + " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=ROOT, **kw)
    if r.returncode != 0:
        fail("%s ended with %d" % (" ".join(cmd[:4]), r.returncode))
    return r


def git(*args):
    r = subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


def version_tuple(v):
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", v)
    if not m:
        fail("a version looks like 1.0.9, not %r" % v)
    return tuple(int(x) for x in m.groups())


# ---------------------------------------------------------------- the version in every place
def version_places(root=ROOT):
    """[(file, pattern, [versions found])] for every place of VERSION_PLACES"""
    out = []
    for f, pat in VERSION_PLACES:
        out.append((f, pat, [m.group("v") for m in re.finditer(pat, read(path(f, root)), re.M)]))
    return out


def version_problems(version=None, root=ROOT):
    """what does not name `version` (default: VERSION of build/studio_release.py), one line each"""
    version = version or rel.VERSION
    problems = []
    for f, pat, found in version_places(root):
        if len(found) != 1:
            problems.append("%s: %d matches of %s (expected one)" % (f, len(found), pat))
        elif found[0] != version:
            problems.append("%s: %s instead of %s" % (f, found[0], version))
    return problems


def set_version(version, build, epoch, root=ROOT):
    for f, pat in VERSION_PLACES:
        p = path(f, root)
        text = read(p)
        m = list(re.finditer(pat, text, re.M))
        if len(m) != 1:
            fail("%s: %d matches of %s (expected one)" % (f, len(m), pat))
        text = text[:m[0].start("v")] + version + text[m[0].end("v"):]
        write(p, text)
    p = path("build/studio_release.py", root)
    text = read(p)
    for name, value in (("BUILD", build), ("BUILD_EPOCH", epoch)):
        text, n = re.subn(r"^%s = \d+" % name, "%s = %d" % (name, value), text, flags=re.M)
        if n != 1:
            fail("build/studio_release.py: no line %s = ..." % name)
    write(p, text)


# ---------------------------------------------------------------- changelogs
def changelog_date(lang, day):
    return day.isoformat() if lang == "en" else "%02d.%02d.%d" % (day.day, day.month, day.year)


def changelog_footer(lang, version, previous):
    tag = "https://github.com/%s/releases/tag/v%s" % (rel.REPO, version)
    if lang == "en":
        return ("Consoles running 1.0.0 to %s find this update under Options > PS5 Theme Studio > Updates.\n\n"
                "Download: [version %s](%s)" % (previous, version, tag))
    return ("Konsolen mit 1.0.0 bis %s finden dieses Update unter Optionen > PS5 Theme Studio > Updates.\n\n"
            "Download: [Version %s](%s)" % (previous, version, tag))


def release_changelog(text, lang, version, previous, day, summary=None):
    """the "Unreleased" part of a changelog as the entry of `version`; the file keeps the line end most of
    its lines have (an editor may have mixed in the other kind)"""
    head = CHANGELOGS[lang][1]
    crlf = text.count("\r\n")
    nl = "\r\n" if crlf > text.count("\n") - crlf else "\n"
    lines = text.replace("\r\n", "\n").split("\n")
    if head not in lines:
        fail("%s has no part %r: write what is new there first" % (CHANGELOGS[lang][0], head))
    start = lines.index(head)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    body = lines[start + 1:end]
    while body and not body[0].strip():
        body.pop(0)
    while body and not body[-1].strip():
        body.pop()
    if not body:
        fail("%s: the part %r is empty" % (CHANGELOGS[lang][0], head))
    if re.search(r"^## %s\b" % re.escape(version), text, re.M):
        fail("%s has an entry for %s already" % (CHANGELOGS[lang][0], version))
    new = ["## %s – %s" % (version, changelog_date(lang, day)), ""]
    if summary:
        new += [summary, ""]
    new += body + [""]
    if not any(l.startswith("Download:") for l in body):
        new += changelog_footer(lang, version, previous).split("\n") + [""]
    return nl.join(lines[:start] + new + lines[end:])


def changelog_entry(lang, version, root=ROOT):
    """(summary, items, after) of the version's entry: the text before the list, the list, the
    paragraphs after it without the Download line"""
    text = read(path(CHANGELOGS[lang][0], root)).replace("\r\n", "\n")
    m = re.search(r"^## %s [–-] [^\n]*\n(.*?)(?=^## |\Z)" % re.escape(version), text, re.M | re.S)
    if not m:
        fail("%s has no entry for %s" % (CHANGELOGS[lang][0], version))
    blocks = [b.strip("\n") for b in re.split(r"\n\s*\n", m.group(1).strip("\n")) if b.strip()]
    is_list = [b.lstrip().startswith("- ") for b in blocks]
    if True not in is_list:
        fail("%s: the entry of %s has no list of what is new" % (CHANGELOGS[lang][0], version))
    first = is_list.index(True)
    last = len(is_list) - 1 - is_list[::-1].index(True)
    summary = "\n\n".join(blocks[:first])
    items = "\n\n".join(blocks[first:last + 1])
    after = "\n\n".join(b for b in blocks[last + 1:] if not b.startswith("Download:"))
    return summary, items, after


# ---------------------------------------------------------------- release page
def guides_table(lang, version, meta):
    tag = "https://github.com/%s/releases/download/v%s/" % (rel.REPO, version)
    docs = {d["id"]: d for d in meta["docs"]}
    order = ["en", "de"] if lang == "en" else ["de", "en"]
    order += [l for l in meta["languages"] if l not in order]
    if lang == "en":
        head = "| Language | Quick start | User manual | FAQ |\n| --- | --- | --- | --- |"
    else:
        head = "| Sprache | Kurzanleitung | Benutzerhandbuch | FAQ |\n| --- | --- | --- | --- |"
    rows = []
    for l in order:
        cells = ["[%s](%sPS5-Theme-Studio-%s-%s.pdf)" % (docs[i][l]["title"], tag, version, docs[i][l]["file"])
                 for i in ("quickstart", "manual", "faq")]
        rows.append("| %s | %s |" % (LANG_NAMES.get(l, l), " | ".join(cells)))
    return head + "\n" + "\n".join(rows)


def release_notes(version=None, root=ROOT):
    """the text of the GitHub release page: English, then German in a part to open"""
    version = version or rel.VERSION
    meta = json.loads(read(path(MANUAL_META.replace(os.sep, "/"), root)))
    blob = "https://github.com/%s/blob/%s/" % (rel.REPO, rel.BRANCH)
    hh_release = "https://github.com/%s/tree/%s" % (hh.REPO, hh.COMMIT)
    zh = "https://github.com/itsRealZhi/ZhiThemes"
    onion = "https://github.com/aydencharles/onionHEN"
    asset = rel.ASSET % version
    parts = {}
    for lang in ("en", "de"):
        summary, items, after = changelog_entry(lang, version, root)
        parts[lang] = (summary + "\n\n" if summary else "", items, "\n\n" + after if after else "",
                       guides_table(lang, version, meta))
    s_en, i_en, a_en, g_en = parts["en"]
    s_de, i_de, a_de, g_de = parts["de"]
    en = f"""## PS5 Theme Studio {version}

<p>
  <a href="{blob}CHANGELOG.md"><img alt="English" src="https://img.shields.io/badge/English-0070D1?style=for-the-badge"></a>
  <a href="{blob}CHANGELOG.de.md"><img alt="Deutsch" src="https://img.shields.io/badge/Deutsch-lesen-30363d?style=for-the-badge"></a>
</p>

*Deutsch: unten aufklappen oder den Knopf „Deutsch“ drücken.*

{s_en}PS5 Theme Studio is a modified version of [ZhiThemes]({zh}) by Zhi (GPL-3.0), built on [OnionHEN]({onion}). It is **not** the original ZhiThemes and is not endorsed by its author. What was changed is listed in [MODIFICATIONS.md]({blob}MODIFICATIONS.md).

### What is new

{i_en}{a_en}

### Download

| File | What it is |
| --- | --- |
| `PS5-Theme-Studio-{version}.zip` | The Studio for Windows, with Python included. Unzip it completely, double-click `Start-Studio.bat`. Nothing to install. |
| `{asset}` | The PS5 payload (modified ZhiThemes, with Home Screen Manager {hh.VERSION} and LiveShell {hh.LS_VERSION} inside). Load it with your payload loader or payload manager. It updates itself from this repository (*Options > PS5 Theme Studio > Updates*). |
| `{hh.SOURCE_NAME}` | The source of the Home Screen Manager {hh.VERSION} inside the payload: [the original]({hh_release}) with the changes of PS5 Theme Studio (only the three fonts with a free license, the fixes of its pull requests 24 and 29, and the Studio's own parts for the start-up sounds, a start without the menu, a start without a certain library, and against changes by other web sites; see `STUDIO-CHANGES.md` in it), and in `third_party/liveshell` the unchanged source of the LiveShell {hh.LS_VERSION} inside the payload. It is here because the ELF passes both on (GPL-3.0). |
| `PS5-Theme-Studio-{version}-*.pdf`, `PS5-Theme-Studio-{version}-Docs-HTML.zip` | The guides in five languages (see below). |
| `{SUMS}`, `{SIG}` | Checksums of all files of this release, signed with the key the consoles check updates with. To check a download: `python tools/verify_release.py <folder>` (from this repository). |

### Guides

A quick start guide, a user manual and an FAQ with screenshots, as PDF in every language of the Studio, updated for this version.

{g_en}

`PS5-Theme-Studio-{version}-Docs-HTML.zip` holds all of them as HTML pages to read in the browser (open `index.html`).

### Credits and license

- Theme engine, payload and `.ztheme` format: **ZhiThemes by Zhi** (GPL-3.0, with the attribution term in [NOTICE]({blob}NOTICE)). Support Zhi: [ko-fi.com/zhi](https://ko-fi.com/zhi).
- Built on **OnionHEN** (GPL-3.0).
- **Home Screen Manager** by lazyboy6791 (GPL-3.0, the successor of **Home Hider** by Euphoric-Dev), inside the payload, built from its source with only the freely licensed fonts, two fixes and the Studio's own parts, and **LiveShell** by ZiZc3 (GPL-3.0), inside the payload, built from its unchanged source.
- The ZIP includes **Python** for Windows (Python Software Foundation License, `python/LICENSE.txt`).
- Everything else: see [CREDITS.md]({blob}CREDITS.md).

PS5 Theme Studio is released under the GPL-3.0. The complete source of this payload is this repository plus the unchanged ZhiThemes {rel.BASE_VERSION} source (see MODIFICATIONS.md) and, for the Home Screen Manager and the LiveShell it carries, `{hh.SOURCE_NAME}`. Built again from the tag `v{version}`, the payload is the same file, byte for byte (build/build_elf.ps1).

---
"""
    de = f"""
<details>
<summary><b>Deutsch – hier klicken, um auf Deutsch zu lesen</b></summary>

### PS5 Theme Studio {version}

{s_de}PS5 Theme Studio ist eine geänderte Version von [ZhiThemes]({zh}) von Zhi (GPL-3.0) und baut auf [OnionHEN]({onion}) auf. Es ist **nicht** das Original-ZhiThemes und wird von dessen Autor nicht unterstützt. Was geändert wurde, steht in [MODIFICATIONS.md]({blob}MODIFICATIONS.md).

#### Was ist neu

{i_de}{a_de}

#### Download

| Datei | Was es ist |
| --- | --- |
| `PS5-Theme-Studio-{version}.zip` | Das Studio für Windows, mit Python. Komplett entpacken, `Start-Studio.bat` doppelklicken. Nichts zu installieren. |
| `{asset}` | Die PS5-Payload (geänderte ZhiThemes, mit Home Screen Manager {hh.VERSION} und LiveShell {hh.LS_VERSION}). Mit deinem Payload-Loader oder Payload Manager laden. Sie aktualisiert sich selbst aus diesem Repository (*Optionen > PS5 Theme Studio > Updates*). |
| `{hh.SOURCE_NAME}` | Der Quelltext des Home Screen Manager {hh.VERSION} in der Payload: [das Original]({hh_release}) mit den Änderungen von PS5 Theme Studio (nur die drei frei lizenzierten Schriften, die Korrekturen seiner Pull Requests 24 und 29 und die eigenen Teile des Studios für den Startton, den Start ohne Fenster, den Start ohne eine bestimmte Bibliothek und gegen Änderungen durch fremde Webseiten; siehe `STUDIO-CHANGES.md` darin), dazu in `third_party/liveshell` der unveränderte Quelltext von LiveShell {hh.LS_VERSION} in der Payload. Er liegt hier, weil die ELF beide weitergibt (GPL-3.0). |
| `PS5-Theme-Studio-{version}-*.pdf`, `PS5-Theme-Studio-{version}-Docs-HTML.zip` | Die Anleitungen in fünf Sprachen (siehe unten). |
| `{SUMS}`, `{SIG}` | Prüfsummen aller Dateien dieses Releases, signiert mit dem Schlüssel, mit dem die Konsolen Updates prüfen. Download prüfen: `python tools/verify_release.py <Ordner>` (aus diesem Repository). |

#### Anleitungen

Eine Kurzanleitung, ein Benutzerhandbuch und eine FAQ mit Screenshots, als PDF in jeder Sprache des Studios, passend zu dieser Version.

{g_de}

`PS5-Theme-Studio-{version}-Docs-HTML.zip` enthält alle als HTML-Seiten zum Lesen im Browser (`index.html` öffnen).

#### Credits und Lizenz

- Theme-Engine, Payload und `.ztheme`-Format: **ZhiThemes von Zhi** (GPL-3.0, mit der Namensnennungs-Klausel in [NOTICE]({blob}NOTICE)). Zhi unterstützen: [ko-fi.com/zhi](https://ko-fi.com/zhi).
- Baut auf **OnionHEN** auf (GPL-3.0).
- **Home Screen Manager** von lazyboy6791 (GPL-3.0, Nachfolger von **Home Hider** von Euphoric-Dev), in der Payload, aus dem Quelltext gebaut, nur mit den frei lizenzierten Schriften, mit zwei Korrekturen und mit den eigenen Teilen des Studios, und **LiveShell** von ZiZc3 (GPL-3.0), in der Payload, aus dem unveränderten Quelltext gebaut.
- Die ZIP enthält **Python** für Windows (Python Software Foundation License, `python/LICENSE.txt`).
- Alles Weitere: siehe [CREDITS.md]({blob}CREDITS.md).

PS5 Theme Studio steht unter der GPL-3.0. Der vollständige Quelltext dieser Payload ist dieses Repository plus der unveränderte Quelltext von ZhiThemes {rel.BASE_VERSION} (siehe MODIFICATIONS.md) und, für den mitgelieferten Home Screen Manager und LiveShell, `{hh.SOURCE_NAME}`. Aus dem Tag `v{version}` neu gebaut, ist die Payload dieselbe Datei, Byte für Byte (build/build_elf.ps1).

</details>
"""
    return en + de


# ---------------------------------------------------------------- files of a release
def sums_text(files):
    """SHA256SUMS.txt as sha256sum writes it on Linux: hash, two spaces, name; sorted by name"""
    return "".join("%s  %s\n" % (sha256_file(p), os.path.basename(p))
                   for p in sorted(files, key=lambda p: os.path.basename(p)))


def release_files(version=None):
    """(name in the release, path on this PC) of every file of the release"""
    version = version or rel.VERSION
    docs_dir = path("release/docs/%s" % version)
    built = os.path.join(docs_dir, "built.json")
    if not os.path.isfile(built):
        fail("the guides of %s are not built (python tools/build_docs.py)" % version)
    with open(built, encoding="utf-8") as f:
        docs = sorted(json.load(f)["files"])
    out = [("PS5-Theme-Studio-%s.zip" % version, path("release/PS5-Theme-Studio-%s.zip" % version)),
           (rel.ASSET % version, path(ELF.replace(os.sep, "/"))),
           (hh.SOURCE_NAME, os.path.join(hh.CACHE, hh.SOURCE_NAME))]
    out += [(n, os.path.join(docs_dir, n)) for n in docs]
    for name, p in out:
        if not os.path.isfile(p):
            fail("missing for the release: %s (%s)" % (name, p))
    return out


# ---------------------------------------------------------------- checks of the state
def manifest():
    with open(path(MANIFEST.replace(os.sep, "/")), encoding="utf-8") as f:
        return json.load(f)


def elf_inputs():
    """one hash of everything here that goes into the ELF, as it is on this PC: build/, the web editor, theme.js"""
    code, out = git("ls-files", "-z", "--", "build", "app/editor.html", "app/theme.js")
    names = sorted(n for n in out.split("\0") if n)
    if code != 0 or not names:
        fail("git does not list the files of build/ (is this a clone of the repository?)")
    h = hashlib.sha256()
    for n in names:
        h.update(("%s  %s\n" % (sha256_file(path(n)), n)).encode("utf-8"))
    return h.hexdigest()


def record_elf():
    with open(path(ELF_RECORD.replace(os.sep, "/")), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"elf": sha256_file(path(ELF.replace(os.sep, "/"))), "inputs": elf_inputs()}, f)


def record_problem():
    """None when the ELF was built (tools/release.py build) from the files as they are now"""
    again = "build it again (tools/release.py build)"
    try:
        with open(path(ELF_RECORD.replace(os.sep, "/")), encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return "%s: no record of what it was built from: %s" % (ELF, again)
    if rec.get("elf") != sha256_file(path(ELF.replace(os.sep, "/"))):
        return "%s is not the file the last build wrote: %s" % (ELF, again)
    if rec.get("inputs") != elf_inputs():
        return "build/, app/editor.html or app/theme.js changed after %s was built: %s" % (ELF, again)
    return None


def elf_problem():
    """None when release/ZhiThemes-Creator.elf is this release's build, else what is wrong"""
    p = path(ELF.replace(os.sep, "/"))
    if not os.path.isfile(p):
        return "%s is missing (tools/release.py build)" % ELF
    import make_update  # noqa: E402  (here: it needs nothing else at import)
    with open(p, "rb") as f:
        data = f.read()
    try:
        make_update.check_elf(data)
    except SystemExit as e:
        return str(e)
    return record_problem()


def manifest_problem():
    m = manifest()
    if (m.get("version"), m.get("build")) != (rel.VERSION, rel.BUILD):
        return "%s is for %s / %s, not %s / %d (tools/release.py build)" % (
            MANIFEST, m.get("version"), m.get("build"), rel.VERSION, rel.BUILD)
    p = path(ELF.replace(os.sep, "/"))
    if os.path.isfile(p) and m.get("sha256") != sha256_file(p):
        return "%s names another ELF than %s (built again after it was written?)" % (MANIFEST, ELF)
    return None


def reviewed_problem():
    with open(path(MANUAL_META.replace(os.sep, "/")), encoding="utf-8") as f:
        got = json.load(f).get("reviewed_for")
    if got != rel.VERSION:
        return "the guides are reviewed for %s, not %s (read them, then set reviewed_for in %s)" % (
            got, rel.VERSION, MANUAL_META)
    return None


def changelog_problems():
    out = []
    for lang, (f, head) in CHANGELOGS.items():
        text = read(path(f))
        if not re.search(r"^## %s [–-] " % re.escape(rel.VERSION), text, re.M):
            out.append("%s has no entry for %s" % (f, rel.VERSION))
        if re.search(r"^%s\s*$" % re.escape(head), text, re.M):
            out.append("%s still has a part %r" % (f, head))
    return out


def dirty():
    """changed files Git sees (release/ and other ignored folders do not count)"""
    code, out = git("status", "--porcelain")
    if code != 0:
        fail("git status does not work here: is this a clone of the repository, and git installed?")
    return [l for l in out.splitlines() if l.strip()]


def tag_commit(version):
    code, out = git("rev-parse", "-q", "--verify", "refs/tags/v%s^{commit}" % version)
    return out if code == 0 else None


def github_release(version):
    """{file name: "sha256:..."} of the release on GitHub, None when there is none, SystemExit when GitHub cannot be asked"""
    try:
        r = subprocess.run(["gh", "release", "view", "v" + version, "--repo", rel.REPO, "--json", "assets"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    except OSError:
        fail("the GitHub CLI (gh) is not installed")
    if r.returncode == 0:
        return {x.get("name"): x.get("digest") or "" for x in json.loads(r.stdout or "{}").get("assets", [])}
    if "release not found" in r.stderr.lower():
        return None
    fail("GitHub did not answer: %s" % (r.stderr.strip() or "gh ended with %d" % r.returncode))


def branch_problem():
    """None when GitHub's branch is an ancestor of HEAD (a push would go through), else what is wrong"""
    r = subprocess.run(["git", "-C", ROOT, "fetch", "--quiet", "origin", rel.BRANCH], capture_output=True, text=True)
    if r.returncode != 0:
        return "git fetch does not reach GitHub: %s" % r.stderr.strip()
    if git("merge-base", "--is-ancestor", "FETCH_HEAD", "HEAD")[0] != 0:
        return "GitHub's %s has commits that are not here: git pull first, then stage again" % rel.BRANCH
    return None


# ---------------------------------------------------------------- commands
def cmd_status(a):
    print("version %s, build %d, build time %s UTC (BUILD_EPOCH %d)" % (
        rel.VERSION, rel.BUILD, datetime.datetime.fromtimestamp(rel.BUILD_EPOCH, datetime.timezone.utc)
        .strftime("%Y-%m-%d %H:%M:%S"), rel.BUILD_EPOCH))
    elf, man, rev, changed = elf_problem(), manifest_problem(), reviewed_problem(), dirty()
    checks = [("one version everywhere", version_problems()),
              ("changelogs", changelog_problems()),
              ("ELF", [elf] if elf else []),
              ("update/latest.json", [man] if man else []),
              ("guides reviewed", [rev] if rev else []),
              ("committed", ["%d changed files" % len(changed)] if changed else [])]
    for name, problems in checks:
        print("  %-24s %s" % (name, "ok" if not problems else problems[0]))
        for p in problems[1:]:
            print("  %-24s %s" % ("", p))
    tag = tag_commit(rel.VERSION)
    _, head = git("rev-parse", "HEAD")
    print("  %-24s %s" % ("tag v" + rel.VERSION, "none" if not tag else ("at HEAD" if tag == head else "at " + tag[:10])))
    staged = os.path.isfile(os.path.join(path(UPLOAD.replace(os.sep, "/")), rel.VERSION, SUMS))
    print("  %-24s %s" % ("staged", "yes, release/upload/%s" % rel.VERSION if staged else "no"))
    try:
        published = github_release(rel.VERSION) is not None
        print("  %-24s %s" % ("on GitHub", "yes" if published else "no"))
    except SystemExit as e:
        published = None
        print("  %-24s unknown (%s)" % ("on GitHub", str(e).replace("ERROR: ", "")))
    if published:
        code, ahead = git("rev-list", "--count", "origin/%s..HEAD" % rel.BRANCH)
        if code == 0 and ahead != "0":
            print("  %-24s %s commits are not on GitHub yet" % (rel.BRANCH, ahead))
    unreleased = any(re.search(r"^%s\s*$" % re.escape(head), read(path(f)), re.M) for f, head in CHANGELOGS.values())
    if published is None and not unreleased and tag and not changed:
        nxt = "GitHub could not be asked: gh auth status"
    elif published and not unreleased:
        nxt = "nothing: %s is out. Next release: write what is new under \"## Unreleased\", then bump" % rel.VERSION
    elif published or version_problems() or changelog_problems():
        nxt = "tools/release.py bump <version> --summary \"...\" --summary-de \"...\""
    elif elf or man:
        nxt = "tools/release.py build --notes \"...\""
    elif rev or changed:
        nxt = "read the guides, set reviewed_for, commit; then tools/release.py check"
    elif not staged:
        nxt = "tools/release.py stage"
    else:
        nxt = "tools/release.py publish"
    print("next: " + nxt)


def cmd_bump(a):
    if version_tuple(a.version) <= version_tuple(rel.VERSION):
        fail("%s is not newer than %s" % (a.version, rel.VERSION))
    problems = version_problems()
    if problems:
        fail("the places do not agree on %s yet:\n  %s" % (rel.VERSION, "\n  ".join(problems)))
    build = a.build if a.build else rel.BUILD + 1
    if build <= rel.BUILD:
        fail("BUILD has to rise: %d is not above %d" % (build, rel.BUILD))
    epoch = a.epoch if a.epoch is not None else int(time.time())
    day = datetime.date.fromisoformat(a.date) if a.date else datetime.date.today()
    texts = {}
    for lang, (f, _) in CHANGELOGS.items():
        texts[f] = release_changelog(read(path(f)), lang, a.version, rel.VERSION, day,
                                     a.summary if lang == "en" else a.summary_de)
    set_version(a.version, build, epoch)
    for f, t in texts.items():
        write(path(f), t)
    print("version %s, build %d, build time %s UTC" % (
        a.version, build, datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")))
    print("written: %s, CHANGELOG.md, CHANGELOG.de.md" % ", ".join(sorted({f for f, _ in VERSION_PLACES})))
    if not a.summary or not a.summary_de:
        print("note: no summary line above the list (--summary / --summary-de); add one by hand if you like")
    print("next: tools/release.py build --notes \"what is new, for the PS5\"")


def cmd_build(a):
    if version_problems():
        fail("the version places do not agree: tools/release.py status")
    if len(a.notes.encode("utf-8")) > 600:
        fail("the notes may have 600 bytes (UTF-8), these have %d" % len(a.notes.encode("utf-8")))
    ps = shutil.which("pwsh") or shutil.which("powershell")
    if not ps:
        fail("PowerShell not found (the ELF is built through build/build_elf.ps1 and WSL)")
    step("ELF %s / %d (clean build in WSL)" % (rel.VERSION, rel.BUILD))
    run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path("build/build_elf.ps1"), "-Clean"])
    record_elf()
    problem = elf_problem()
    if problem:
        fail(problem)
    step("signed update/latest.json and the payload manager entry")
    run([sys.executable, "-I", path("tools/make_update.py"), "--notes", a.notes])
    if not a.no_shots:
        step("screenshots of the guides, every language")
        run(["node", path("tools/docs_shots.mjs")])
    print("\nnext: read the guides (docs/manual/<language>/), change what is new, set reviewed_for to %s in %s,"
          "\n      commit, then tools/release.py check and stage" % (rel.VERSION, MANUAL_META))


def cmd_check(a):
    problems = version_problems() + changelog_problems()
    for p in (elf_problem(), manifest_problem(), reviewed_problem(), hh.check_source()):
        if p:
            problems.append(p)
    if problems:
        fail("not ready:\n  " + "\n  ".join(problems))
    print("ok: one version everywhere, changelogs, ELF, update/latest.json, guides reviewed, Home Screen Manager's source")
    if a.quick:
        return
    py = [sys.executable, "-I", "-X", "utf8"]
    node_tests = sorted(glob.glob(path("tests/studio/*.test.mjs")))  # by name: node says "ok" to a pattern that fits nothing
    if not node_tests:
        fail("no tests in tests/studio")
    for cmd in (py + ["-m", "unittest", "discover", "-s", "tests"],
                ["node", "--test"] + [os.path.relpath(p, ROOT) for p in node_tests],
                py + ["tools/check_studio_i18n.py"],
                py + ["tools/build_editor.py", "--check"],
                py + ["tools/build_docs.py", "--check"]):
        step(" ".join(cmd[len(py):] if cmd[0] == sys.executable else cmd))
        run(cmd)
    print("\nok: every check passed")


def cmd_stage(a):
    v = rel.VERSION
    changed = dirty()
    if changed:
        fail("commit first:\n  " + "\n  ".join(changed[:10]))
    cmd_check(argparse.Namespace(quick=True))
    _, head = git("rev-parse", "HEAD")
    tag = tag_commit(v)
    if tag and tag != head:
        fail("the tag v%s is on %s, not on HEAD %s" % (v, tag[:10], head[:10]))
    if not tag:
        step("tag v%s on HEAD" % v)
        run(["git", "tag", "-a", "v" + v, "-m", "PS5 Theme Studio " + v])
    step("guides from the tagged sources")
    run([sys.executable, "-I", path("tools/build_docs.py")])
    step("the ZIP of the tag")
    run([sys.executable, "-I", path("tools/make_release_zip.py")])
    step("release/upload/%s" % v)
    out = os.path.join(path(UPLOAD.replace(os.sep, "/")), v)
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    files = []
    for name, src in release_files(v):
        dst = os.path.join(out, name)
        shutil.copyfile(src, dst)
        files.append(dst)
    if sha256_file(os.path.join(out, rel.ASSET % v)) != manifest()["sha256"]:
        fail("the ELF is not the one update/latest.json names")
    write(os.path.join(out, SUMS), sums_text(files))
    sign_sums(out, a.key)
    write(os.path.join(out, NOTES), release_notes(v))
    print("%d files + %s + %s, release page: %s" % (len(files), SUMS, SIG, os.path.join(UPLOAD, v, NOTES)))
    print("next: read the release page, then tools/release.py publish")


def sign_sums(out, key_path):
    """SHA256SUMS.txt.sig: the raw 64-byte Ed25519 signature of SHA256SUMS.txt, made with the update key"""
    import base64
    import make_update  # noqa: E402
    key_path = key_path or make_update.DEFAULT_KEY
    if not os.path.isfile(key_path):
        fail("no update key at %s" % key_path)
    if make_update.public_of(key_path) != rel.public_key(path("build")):
        fail("%s is not the key of build/%s" % (key_path, rel.PUBLIC_KEY_FILE))
    with open(os.path.join(out, SUMS), "rb") as f:
        data = f.read()
    sig = base64.b64decode(make_update.sign(data, key_path))
    with open(os.path.join(out, SIG), "wb") as f:
        f.write(sig)
    if not sums_signed(out):
        fail("the new signature of %s does not check out" % SUMS)


def sums_signed(out):
    """whether SHA256SUMS.txt.sig is a signature of SHA256SUMS.txt by the key of build/update_public_key.txt"""
    import base64
    import make_update  # noqa: E402
    try:
        with open(os.path.join(out, SUMS), "rb") as f:
            data = f.read()
        with open(os.path.join(out, SIG), "rb") as f:
            sig = f.read()
    except OSError:
        return False
    return len(sig) == 64 and make_update.verify(data, base64.b64encode(sig), rel.public_key(path("build")))


def verify_staged(out):
    sums = {}
    for line in read(os.path.join(out, SUMS)).splitlines():
        h, name = line.split("  ", 1)
        sums[name] = h
    if not sums_signed(out):
        fail("release/upload: %s is not signed, or the signature does not fit (tools/release.py stage)" % SUMS)
    names = sorted(n for n in os.listdir(out) if n not in (SUMS, SIG, NOTES))
    if sorted(sums) != names:
        fail("release/upload: the files and %s differ" % SUMS)
    for n in names:
        if sha256_file(os.path.join(out, n)) != sums[n]:
            fail("release/upload: %s changed after stage" % n)
    return [os.path.join(out, n) for n in names] + [os.path.join(out, SUMS), os.path.join(out, SIG)]


def cmd_publish(a):
    v = rel.VERSION
    out = os.path.join(path(UPLOAD.replace(os.sep, "/")), v)
    if not os.path.isfile(os.path.join(out, SUMS)):
        fail("nothing staged for %s (tools/release.py stage)" % v)
    files = verify_staged(out)
    changed = dirty()
    if changed:
        fail("uncommitted changes:\n  " + "\n  ".join(changed[:10]))
    _, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    if branch != rel.BRANCH:
        fail("on branch %s, not %s" % (branch, rel.BRANCH))
    _, head = git("rev-parse", "HEAD")
    if tag_commit(v) != head:
        fail("the tag v%s is not on HEAD (tools/release.py stage)" % v)
    problem = manifest_problem() or branch_problem()
    if problem:
        fail(problem)
    elf_sha = sha256_file(os.path.join(out, rel.ASSET % v))
    if manifest().get("sha256") != elf_sha:
        fail("the staged ELF is not the one %s names (tools/release.py stage)" % MANIFEST)
    # a publish that stopped half-way (no network) goes on here: only with exactly the staged files on GitHub
    there = github_release(v)
    if there is not None:
        want = {os.path.basename(p): "sha256:" + sha256_file(p) for p in files}
        if there != want:
            fail("GitHub has a release v%s already, with other files: %s" % (
                v, ", ".join(sorted(n for n in set(want) | set(there) if want.get(n) != there.get(n))) or "?"))
    print("PS5 Theme Studio %s (build %d) to %s:" % (v, rel.BUILD, rel.REPO))
    if there is not None:
        print("  the release is there with every file already: only what is missing follows")
    print("  push tag v%s, release with %d files, then push %s (update/latest.json: the consoles find %s)"
          % (v, len(files), rel.BRANCH, v))
    if not a.yes:
        if input("type %s to publish: " % v).strip() != v:
            fail("not published")
    step("push tag v%s" % v)
    run(GIT_PUSH + ["origin", "refs/tags/v%s" % v])
    if there is None:
        step("GitHub release v%s" % v)
        run(["gh", "release", "create", "v" + v, "--repo", rel.REPO, "--verify-tag", "--title", "PS5 Theme Studio " + v,
             "--notes-file", os.path.join(out, NOTES)] + files)
    step("push %s" % rel.BRANCH)
    run(GIT_PUSH + ["origin", rel.BRANCH])
    step("what the consoles will read")
    digest = (github_release(v) or {}).get(rel.ASSET % v, "")
    if digest != "sha256:" + elf_sha:
        fail("the ELF of the release on GitHub is not the staged one (%r): the consoles refuse the update until it is "
             "replaced (gh release upload v%s <ELF> --clobber)" % (digest, v))
    print("  release ELF: ok")
    for attempt in range(10):  # raw.githubusercontent.com caches for a few minutes
        try:
            with urllib.request.urlopen(rel.MANIFEST_URL + "?t=%d" % time.time(), timeout=20) as f:
                m = json.loads(f.read().decode("utf-8"))
            if (m.get("version"), m.get("build"), m.get("sha256")) == (v, rel.BUILD, elf_sha):
                print("  update/latest.json on GitHub: ok (%s / %d)" % (v, rel.BUILD))
                break
        except (OSError, ValueError):
            pass
        time.sleep(30)
    else:
        fail("update/latest.json on GitHub is not %s after five minutes: look at %s" % (v, rel.MANIFEST_URL))
    print("\nhttps://github.com/%s/releases/tag/v%s" % (rel.REPO, v))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    b = sub.add_parser("bump")
    b.add_argument("version")
    b.add_argument("--summary", help="one sentence above the list, English")
    b.add_argument("--summary-de", help="one sentence above the list, German")
    b.add_argument("--build", type=int, help="default: BUILD + 1")
    b.add_argument("--epoch", type=int, help="build time in the ELF, seconds since 1970 (default: now)")
    b.add_argument("--date", help="date of the changelog entries, YYYY-MM-DD (default: today)")
    bu = sub.add_parser("build")
    bu.add_argument("--notes", required=True, help="what is new, shown on the PS5 (at most 600 bytes)")
    bu.add_argument("--no-shots", action="store_true", help="keep the guide screenshots")
    c = sub.add_parser("check")
    c.add_argument("--quick", action="store_true", help="the release checks only, no tests")
    st = sub.add_parser("stage")
    st.add_argument("--key", help="the private update key (default: the one tools/make_update.py uses)")
    p = sub.add_parser("publish")
    p.add_argument("--yes", action="store_true", help="do not ask")
    a = ap.parse_args(argv)
    {"status": cmd_status, "bump": cmd_bump, "build": cmd_build, "check": cmd_check, "stage": cmd_stage,
     "publish": cmd_publish}[a.cmd](a)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
