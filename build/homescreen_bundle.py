#!/usr/bin/env python3
"""Home Screen Manager and LiveShell inside the PS5 payload of PS5 Theme Studio.

Home Screen Manager by lazyboy6791 (GPL-3.0, https://github.com/lazyboy6791/PS5HomeScreenManager), the
successor of Home Hider by Euphoric-Dev, is a payload of its own: it hides, renames and sorts the Home
screen's tiles, makes folders and more. The Studio's Home screen view works through its menu on port
9797. LiveShell by ZiZc3 (GPL-3.0, https://github.com/ZiZc3/LiveShell) plays a video behind the Home
screen; Home Hider had it built in, Home Screen Manager has not, so the payload carries it next to it.

PS5 Theme Studio builds Home Screen Manager itself, from the source of one release with two changes:
only the fonts with a free license stay in (KEEP_FONTS), the seven others are left out; and its menu
and folder page speak German, Spanish, French and Italian besides English (build/homescreen_i18n/:
one block of script per page, which translates what the page shows). LiveShell is the liveshell.elf
that comes in the same source tree, unchanged. The payload hands both to the PS5's ELF loader
(apply_creator_patches.py, patch 11), so one ELF is enough.

  python build/homescreen_bundle.py fetch              gets the pinned source (git, by its commit, each
                                                       file as the commit has it) into the cache and
                                                       writes the source ZIP next to it
  python3 build/homescreen_bundle.py build WORK [CACHE [SDK]]
                                                       builds HomeScreenManager.elf in WORK (Linux/WSL,
                                                       PS5 payload SDK), checked against its SHA-256
  python3 build/homescreen_bundle.py header WORK OUT   the header the payload includes (build_elf.sh)
  python build/homescreen_bundle.py check-source [DIR] is the source ZIP in DIR (default: the cache)?
  python build/homescreen_bundle.py pins               the tree SHA-256 of the changed source as it is now

After a change to what goes into the source (build/homescreen_i18n/, KEEP_FONTS, STUDIO_CHANGES): put
what "pins" prints into SOURCE_TREE_SHA256, build once with build/build_elf.sh and take ELF_SHA256 and
ELF_SIZE from what it reports (build_elf.sh sets up the compiler of the releases; "build" called alone
uses the system's clang, which can give a file that differs from run to run), then run "fetch" again
so that the source ZIP in the cache is the new one.

The files are kept outside the repository, in ~/.ps5-theme-studio/homescreenmanager/<version>/. The
source ZIP (the changed Home Screen Manager source, with liveshell.elf and LiveShell's source in
third_party/liveshell) is checked against the SHA-256 of its content and attached to every PS5 Theme Studio release
(GPL-3.0 section 6: the source of the object code that is passed on). The same source and the same
compiler give the same HomeScreenManager.elf, byte for byte; any other result is refused.
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

NAME = "Home Screen Manager"
VERSION = "2.4"
TAG = "v2.4"
REPO = "lazyboy6791/PS5HomeScreenManager"
COMMIT = "27e735740debfc257500c0e7bc86d7868ad99a6b"
HOMEPAGE = "https://github.com/%s" % REPO
ELF_NAME = "HomeScreenManager.elf"
# as clang 18.1.8 and the PS5 payload SDK 0.52 give it (the compiler and SDK of the releases, see
# .github/workflows/rebuild.yml); another compiler or SDK gives another file
ELF_SHA256 = "7264d8ee4f17346a2a1a5da82da21baf31938a9d578febb41647b52e601da5a0"
ELF_SIZE = 2263600
SOURCE_NAME = "HomeScreenManager-%s-studio.source.zip" % VERSION
# the SHA-256 of the list "<SHA-256 of the file>  <path>" of every file of the changed source tree, sorted
# (tree_hash): it names the content of the source ZIP, whatever the ZIP program made of it
SOURCE_TREE_SHA256 = "b5c37c918f3cd9f02828becaaff22d29efecf1ee185450c68bd3e8677bafd985"
CHANGED = "2026-12-24"      # the day of PS5 Theme Studio's change to the source (STUDIO-CHANGES.md)
PORT = 9797                 # Home Screen Manager's menu and API on the PS5
OLD_PORT = 8090             # Home Hider, and Home Screen Manager before 2.3

# the fonts that stay in: the others carry no free license (third_party/fonts/NOTICE.txt of the source)
KEEP_FONTS = ("black-ops-one", "shojumaru", "firecat")
DROP_FONTS = ("copperplate-gothic-bold", "batman-forever-alternate", "mortal-kombat-4", "angry-birds",
              "distant-galaxy", "god-of-war", "homoarakhn")

LS_NAME = "LiveShell"
LS_VERSION = "1.5.2"
LS_HOMEPAGE = "https://github.com/ZiZc3/LiveShell"
LS_ELF = "third_party/liveshell/liveshell.elf"      # in the source tree, as released by ZiZc3
LS_SHA256 = "6c71e163d2b31d7db1dee64afeb0af122b9cc04c52f30579b83bffc8a2ffb6e6"
LS_SIZE = 1329224
LS_PORT = 9050              # LiveShell's own page and API on the PS5

CACHE = os.path.join(os.path.expanduser("~"), ".ps5-theme-studio", "homescreenmanager", VERSION)
UPSTREAM_TAR = "upstream-%s.tar" % COMMIT[:12]
# the copies next to the header in the working tree (the header's .incbin names them)
COPY_HSM = "zt_homescreen.elf"
COPY_LS = "zt_liveshell.elf"

FONTS_NOTICE = """Fonts offered by Home Screen Manager as a system font
=====================================================

This is the copy of Home Screen Manager that comes with PS5 Theme Studio. It carries only the fonts
with a free license; the seven others of Home Screen Manager %(v)s (Copperplate Gothic Bold, Batman
Forever Alternate, Mortal Kombat 4, Angry Birds, Distant Galaxy, God of War, Homoarakhn) were left out
on %(day)s, see STUDIO-CHANGES.md. Your own fonts can still be added in the menu.

The fonts are included unchanged. Each file carries its own copyright text in its name table; what
each one says is repeated here.

Black Ops One  (black-ops-one.ttf)
  Copyright (c) 2011-2012, Sorkin Type Co (www.sorkintype.com), with Reserved Font Name "Black Ops One".
  Licensed under the SIL Open Font License, Version 1.1 (http://scripts.sil.org/OFL).

Shojumaru  (shojumaru.ttf)
  Copyright (c) 2012 by Brian J. Bonislawsky DBA Astigmatic (AOETI) (astigma@astigmatic.com).
  Licensed under the SIL Open Font License, Version 1.1 (http://scripts.sil.org/OFL).

Firecat  (firecat.ttf)
  Created by David Rakowski, 1993, and placed into the public domain by him.
"""

STUDIO_CHANGES = """# Changes by PS5 Theme Studio

This is the source of the Home Screen Manager that comes inside the PS5 payload of PS5 Theme Studio
(https://github.com/strongt1me/PS5-Theme-Studio). It is Home Screen Manager %(v)s by lazyboy6791
(%(home)s, commit %(commit)s, GPL-3.0) with two changes, made on %(day)s:

- Seven of the ten built-in system fonts were left out, because their files state no free license:
  Copperplate Gothic Bold, Batman Forever Alternate, Mortal Kombat 4, Angry Birds, Distant Galaxy,
  God of War and Homoarakhn. Black Ops One, Shojumaru and Firecat stay in. For this,
  `third_party/fonts/` holds three font files, `tools/embed_fonts.py` lists three fonts,
  `src/fonts_data.h` was generated again from them, and `third_party/fonts/NOTICE.txt` says so.

- The menu and the folder page speak German, Spanish, French and Italian besides English. For this,
  `web/index.html` and `web/folder.html` got one block of script each, at the end of the page (the
  lines of the page's own script keep their numbers), and `src/webui_html.h` and `src/folder_html.h`
  were generated again from the two pages with `tools/embed.py`. The block is
  `studio-i18n/runtime.js` with the texts of `studio-i18n/de.json`, `es.json`, `fr.json` and
  `it.json` filled in (English text -> translation; the folder page carries only the entries that
  `studio-i18n/folder.json` lists). `build/homescreen_bundle.py` of PS5 Theme Studio puts it
  together. The block translates what the page shows, takes the language of the browser (on the
  PS5: of the console) and adds a language switch next to the light/dark button of the menu; the
  choice is kept in that browser. The pages' own code and the program on the console were not
  changed: a text nobody translated stays English, and so do the pop-ups on the PS5.

Nothing else was changed; the README and the tests still describe the ten fonts of the original.
`third_party/liveshell/` (LiveShell %(ls)s by ZiZc3, GPL-3.0: `liveshell.elf` and its source) is as
in the original source tree. Home Screen Manager itself no longer uses it; PS5 Theme Studio's payload
starts that `liveshell.elf`, unchanged, for the live wallpaper.

Build: `make` with the PS5 payload SDK, as BUILDING.md says. PS5 Theme Studio's
`build/homescreen_bundle.py build` does that and checks the result against its SHA-256.
"""


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def run(args, **kw):
    return subprocess.run(args, check=True, **kw)


# ---------------------------------------------------------------- the source
def fetch_upstream(cache=CACHE):
    """The source tree of COMMIT as a tar file in the cache (git names a commit by the hash of its content)."""
    path = os.path.join(cache, UPSTREAM_TAR)
    if os.path.isfile(path):
        print("present: %s" % path)
        return path
    os.makedirs(cache, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="hsm-git-")
    try:
        run(["git", "init", "-q", "--bare", tmp])
        print("fetching %s at %s" % (HOMEPAGE, COMMIT))
        run(["git", "-C", tmp, "fetch", "-q", "--depth", "1", HOMEPAGE, COMMIT])
        got = run(["git", "-C", tmp, "rev-parse", "FETCH_HEAD"], capture_output=True, text=True).stdout.strip()
        if got != COMMIT:
            sys.exit("ERROR: git gave commit %s, not %s" % (got, COMMIT))
        # the files as the commit has them: git for Windows would turn LF into CRLF here (core.autocrlf)
        run(["git", "-C", tmp, "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive", "--format=tar",
             "-o", path + ".part", COMMIT])
        differ = not_as_committed(read_tree(path + ".part"), blob_ids(tmp))
        if differ:
            os.remove(path + ".part")
            sys.exit("ERROR: git did not give these files as the commit has them (line ends converted?): %s" % (
                ", ".join(differ[:5]) + (" and %d more" % (len(differ) - 5) if len(differ) > 5 else "")))
        os.replace(path + ".part", path)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("written: %s (%d bytes)" % (path, os.path.getsize(path)))
    return path


def blob_ids(repo):
    """{path: blob id} of the regular files of COMMIT in the git repository repo."""
    out = run(["git", "-C", repo, "ls-tree", "-r", "-z", COMMIT], capture_output=True).stdout
    ids = {}
    for entry in out.split(b"\0"):
        if entry:
            meta, name = entry.split(b"\t", 1)
            mode, kind, blob = meta.split()
            if kind == b"blob" and mode in (b"100644", b"100755"):
                ids[name.decode("utf-8")] = blob.decode("ascii")
    return ids


def not_as_committed(files, ids):
    """The paths of the tree {path: bytes} whose content is not the blob that git names for them (sorted)."""
    def blob_id(data, like):
        h = hashlib.sha1() if len(like) == 40 else hashlib.sha256()
        h.update(b"blob %d\0" % len(data) + data)
        return h.hexdigest()
    return sorted(n for n in set(files) | set(ids)
                  if n not in files or n not in ids or blob_id(files[n], ids[n]) != ids[n])


def read_tree(tar_path):
    """{path: bytes} of the regular files in the tar."""
    files = {}
    with tarfile.open(tar_path) as tar:
        for m in tar.getmembers():
            if m.isfile():
                name = m.name.lstrip("./")
                if name.startswith("/") or ".." in name.split("/"):
                    sys.exit("ERROR: strange path in the source: %s" % m.name)
                files[name] = tar.extractfile(m).read()
    return files


def fonts_header(files):
    """src/fonts_data.h as tools/embed_fonts.py of the tree writes it (run on the tree, line ends as on Linux)."""
    tmp = tempfile.mkdtemp(prefix="hsm-fonts-")
    try:
        for name in ["tools/embed_fonts.py"] + ["third_party/fonts/%s.ttf" % f for f in KEEP_FONTS]:
            path = os.path.join(tmp, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(files[name])
        out = os.path.join(tmp, "fonts_data.h")
        run([sys.executable, "-I", os.path.join(tmp, "tools", "embed_fonts.py"), out])
        with open(out, "rb") as f:
            return f.read().replace(b"\r\n", b"\n")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- the languages of the menu
I18N = os.path.join(os.path.dirname(os.path.abspath(__file__)), "homescreen_i18n")
LANGS = ("de", "es", "fr", "it")        # English is the page itself
I18N_FILES = ("runtime.js", "folder.json") + tuple("%s.json" % code for code in LANGS)
I18N_TREE = "studio-i18n/"              # where the source tree keeps these files
# the page, the header that carries it, its symbol there, with the language switch?
PAGES = (("web/index.html", "src/webui_html.h", "WEBUI_HTML", True),
         ("web/folder.html", "src/folder_html.h", "FOLDER_HTML", False))
I18N_DATA = "/*HSM_I18N_DATA*/{ k: [], t: {} }"
I18N_PICKER = "/*HSM_I18N_PICKER*/false"


def i18n_files(folder=I18N):
    """{name: bytes} of the files of the translation block, line ends as on Linux."""
    out = {}
    for name in I18N_FILES:
        with open(os.path.join(folder, name), "rb") as f:
            out[name] = f.read().replace(b"\r\n", b"\n")
    return out


def i18n_tables(src):
    """(keys, {language: {key: text}}, keys of the folder page) of the files {name: bytes}. A key is the English
    text as the page writes it; every language has every key."""
    def no_twice(pairs):
        table = dict(pairs)
        if len(table) != len(pairs):
            sys.exit("ERROR: a text is listed twice in a file of %s" % I18N)
        return table
    tables = {code: json.loads(src["%s.json" % code].decode("utf-8"), object_pairs_hook=no_twice) for code in LANGS}
    keys = list(tables[LANGS[0]])
    for code in LANGS:
        if set(tables[code]) != set(keys):
            odd = sorted(set(tables[code]) ^ set(keys))
            sys.exit("ERROR: %s.json and %s.json do not list the same texts: %r" % (LANGS[0], code, odd[:3]))
        if not all(isinstance(v, str) and v for v in tables[code].values()):
            sys.exit("ERROR: %s.json has an entry without a text" % code)
    folder = json.loads(src["folder.json"].decode("utf-8"))
    if not folder or set(folder) - set(keys):
        sys.exit("ERROR: folder.json lists texts that %s.json does not have" % LANGS[0])
    return keys, tables, folder


def i18n_script(src, picker, only=None):
    """The <script> block for one page: runtime.js with the texts filled in (only: the keys this page needs)."""
    keys, tables, _ = i18n_tables(src)
    if only is not None:
        keys = [k for k in keys if k in only]
    data = json.dumps({"k": keys, "t": {code: [tables[code][k] for k in keys] for code in LANGS}},
                      ensure_ascii=False, separators=(",", ":"))
    # inside a <script>: no "<" that the page's parser could take for a tag, no line ends of other scripts
    data = data.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    js = src["runtime.js"].decode("utf-8")
    for mark, value in ((I18N_DATA, data), (I18N_PICKER, "true" if picker else "false")):
        if js.count(mark) != 1:
            sys.exit("ERROR: runtime.js has not exactly one %s" % mark)
        js = js.replace(mark, value)
    if "</script" in js.lower() or "<!--" in js:
        sys.exit("ERROR: runtime.js would end the <script> block it is put into")
    return "<script>\n" + js + "</script>\n"


def with_languages(html, script):
    """The page with the block at its end: after the page's own script, whose lines keep their numbers (the page
    names a line when its script fails), and after everything the page is written with."""
    text = html.decode("utf-8")
    if (text.count("<script>") != 1 or text.count("</script>") != 1 or text.count("</body>") != 1
            or text.index("</script>") > text.index("</body>") or '<html lang="en"' not in text[:400]):
        sys.exit("ERROR: a page of the source is not built as expected (one <script>, one </body>, <html lang=\"en\">)")
    return text.replace("</body>", script + "</body>").encode("utf-8")


def page_header(files, page, symbol):
    """The header for a page as tools/embed.py of the tree writes it (run on the tree, line ends as on Linux)."""
    tmp = tempfile.mkdtemp(prefix="hsm-page-")
    try:
        for name in ("tools/embed.py", page):
            path = os.path.join(tmp, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(files[name])
        out = os.path.join(tmp, "page.h")
        run([sys.executable, "-I", os.path.join(tmp, "tools", "embed.py"), os.path.join(tmp, *page.split("/")), out, symbol])
        with open(out, "rb") as f:
            return f.read().replace(b"\r\n", b"\n")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def add_languages(files, src=None):
    """The second change, in place: both pages get their block, their headers are generated again, and the files
    of the block go into the tree."""
    src = src or i18n_files()
    folder = set(i18n_tables(src)[2])
    for page, header, symbol, picker in PAGES:
        if page not in files or header not in files or "tools/embed.py" not in files:
            sys.exit("ERROR: the source has no %s, %s or tools/embed.py" % (page, header))
        files[page] = with_languages(files[page], i18n_script(src, picker, None if picker else folder))
        files[header] = page_header(files, page, symbol)
    for name, data in src.items():
        files[I18N_TREE + name] = data


def prepare(files):
    """PS5 Theme Studio's changes to the source tree {path: bytes}: only the fonts with a free license stay in,
    and the menu and the folder page speak five languages."""
    files = dict(files)
    if sha256_bytes(files.get(LS_ELF, b"")) != LS_SHA256:
        sys.exit("ERROR: %s in the source is not LiveShell %s" % (LS_ELF, LS_VERSION))
    for font in DROP_FONTS:
        if files.pop("third_party/fonts/%s.ttf" % font, None) is None:
            sys.exit("ERROR: the source has no font %s" % font)
    left = sorted(n[len("third_party/fonts/"):-4] for n in files if n.startswith("third_party/fonts/") and n.endswith(".ttf"))
    if left != sorted(KEEP_FONTS):
        sys.exit("ERROR: the fonts of the source are not the expected ones: %s" % ", ".join(left))
    script = files["tools/embed_fonts.py"].decode("utf-8")
    for font in DROP_FONTS:
        script, n = re.subn(r'^[ \t]*\("%s",[^\n]*\n' % re.escape(font), "", script, flags=re.M)
        if n != 1:
            sys.exit("ERROR: tools/embed_fonts.py does not list %s once" % font)
    files["tools/embed_fonts.py"] = script.encode("utf-8")
    files["src/fonts_data.h"] = fonts_header(files)
    add_languages(files)
    notes = {"v": VERSION, "day": CHANGED, "home": HOMEPAGE, "commit": COMMIT, "ls": LS_VERSION}
    files["third_party/fonts/NOTICE.txt"] = (FONTS_NOTICE % notes).encode("utf-8")
    files["STUDIO-CHANGES.md"] = (STUDIO_CHANGES % notes).encode("utf-8")
    return files


def tree_hash(files):
    """One SHA-256 for a source tree {path: bytes}."""
    lines = ["%s  %s\n" % (sha256_bytes(files[name]), name) for name in sorted(files)]
    return sha256_bytes("".join(lines).encode("utf-8"))


ZIP_ROOT = "HomeScreenManager-%s-studio/" % VERSION


def source_zip(files):
    """The tree as a ZIP file (sorted, one date, one mode)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(ZIP_ROOT + name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3
            z.writestr(info, files[name])
    return buf.getvalue()


def prepared(cache=CACHE):
    return prepare(read_tree(fetch_upstream(cache)))


def check_source(folder=CACHE):
    """None when folder holds the pinned source ZIP (it goes with every release), else the reason."""
    path = os.path.join(folder, SOURCE_NAME)
    if not os.path.isfile(path):
        return "%s is missing: run  python build/homescreen_bundle.py fetch" % path
    try:
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            if any(not n.startswith(ZIP_ROOT) for n in names):
                return "%s is not the source ZIP of the %s of PS5 Theme Studio" % (path, NAME)
            got = tree_hash({n[len(ZIP_ROOT):]: z.read(n) for n in names})
    except (zipfile.BadZipFile, OSError) as e:
        return "%s cannot be read as a ZIP file (%s)" % (path, e)
    if got != SOURCE_TREE_SHA256:
        return "%s is not the source of the %s %s of PS5 Theme Studio (tree SHA-256 %s, expected %s)" % (
            path, NAME, VERSION, got, SOURCE_TREE_SHA256)
    return None


def fetch(cache=CACHE):
    """The source into the cache and the source ZIP next to it (kept only when its SHA-256 fits)."""
    files = prepared(cache)
    got = tree_hash(files)
    if got != SOURCE_TREE_SHA256:
        sys.exit("ERROR: the changed source has the tree SHA-256 %s, expected %s; no source ZIP written\n"
                 "       (a copy from an older PS5 Theme Studio in the cache? Delete %s and fetch again)" % (
                     got, SOURCE_TREE_SHA256, os.path.join(cache, UPSTREAM_TAR)))
    path = os.path.join(cache, SOURCE_NAME)
    if check_source(cache) is None:
        print("present: %s" % path)
        return
    data = source_zip(files)
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)
    print("written: %s (%d bytes)" % (path, len(data)))


# ---------------------------------------------------------------- the build (Linux or WSL)
def check_elf(path, sha=None, what=None):
    """None when path is the pinned ELF, else the reason."""
    sha = sha or ELF_SHA256
    what = what or "%s %s as PS5 Theme Studio builds it" % (NAME, VERSION)
    if not os.path.isfile(path):
        return "%s is missing" % path
    with open(path, "rb") as f:
        if f.read(4) != b"\x7fELF":
            return "%s is not an ELF file" % path
    got = sha256_file(path)
    if got != sha:
        return "%s is not %s (SHA-256 %s, expected %s)" % (path, what, got, sha)
    return None


def build(work, cache=CACHE, sdk=None, jobs=4):
    """Builds HomeScreenManager.elf in work/src from the prepared source and puts it, liveshell.elf and nothing
    else into work/out. The result must be the pinned file."""
    sdk = sdk or os.environ.get("PS5_PAYLOAD_SDK") or "/opt/ps5-payload-sdk"
    files = prepared(cache)
    if tree_hash(files) != SOURCE_TREE_SHA256:
        sys.exit("ERROR: the changed source is not the pinned one (tree SHA-256 %s, expected %s)" % (
            tree_hash(files), SOURCE_TREE_SHA256))
    out = os.path.join(work, "out")
    done = os.path.join(out, ELF_NAME)
    ls = os.path.join(out, "liveshell.elf")
    if check_elf(done) is None and check_elf(ls, LS_SHA256, "LiveShell") is None:
        print("homescreen: %s %s is built already: %s" % (NAME, VERSION, done))
        return
    src = os.path.join(work, "src")
    shutil.rmtree(src, ignore_errors=True)
    for name, data in files.items():
        path = os.path.join(src, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    # the generated headers are part of the source: make must not think that they are older than their inputs
    for name in ("src/webui_html.h", "src/folder_html.h", "src/fonts_data.h"):
        os.utime(os.path.join(src, *name.split("/")))
    print("homescreen: building %s %s (PS5_PAYLOAD_SDK=%s)" % (NAME, VERSION, sdk))
    log = os.path.join(work, "build.log")
    with open(log, "wb") as f:
        r = subprocess.run(["make", "-j%d" % jobs, "PS5_PAYLOAD_SDK=" + sdk, ELF_NAME], cwd=src, stdout=f,
                           stderr=subprocess.STDOUT)
    if r.returncode != 0:
        with open(log, "rb") as f:
            sys.stderr.write(f.read()[-3000:].decode("utf-8", "replace"))
        sys.exit("ERROR: the build of %s failed (%s)" % (NAME, log))
    built = os.path.join(src, ELF_NAME)
    problem = check_elf(built)
    if problem:
        sys.exit("ERROR: " + problem + "\n       (another compiler or SDK than the release was built with?)")
    os.makedirs(out, exist_ok=True)
    shutil.copyfile(built, done)
    with open(ls, "wb") as f:
        f.write(files[LS_ELF])
    print("homescreen: %s (%d bytes, SHA-256 %s)" % (done, os.path.getsize(done), ELF_SHA256))


# ---------------------------------------------------------------- the header of the payload
def incbin(symbol, path):
    quoted = path.replace("\\", "\\\\").replace('"', '\\"')
    quoted = quoted.replace("\\", "\\\\").replace('"', '\\"')
    return ('extern "C" const unsigned char %(s)s[];\n'
            'extern "C" const unsigned char %(s)s_end[];\n'
            '__asm__(".pushsection .rodata.%(s)s,\\"a\\",@progbits\\n"\n'
            '        ".balign 16\\n"\n'
            '        ".globl %(s)s\\n"\n'
            '        "%(s)s:\\n"\n'
            '        ".incbin \\"%(p)s\\"\\n"\n'
            '        ".globl %(s)s_end\\n"\n'
            '        "%(s)s_end:\\n"\n'
            '        ".popsection\\n");\n' % {"s": symbol, "p": quoted})


def header_text(hsm_path, ls_path):
    """The C++ header: both ELFs as the symbols zt_hh_elf .. zt_hh_elf_end and zt_ls_elf .. zt_ls_elf_end."""
    return (
        "/* generated by build/homescreen_bundle.py: do not edit.\n"
        "   %(name)s %(v)s by lazyboy6791 (GPL-3.0), built by PS5 Theme Studio from\n"
        "   %(home)s (commit %(commit)s)\n"
        "   with only the fonts that have a free license and its menu in five languages, and\n"
        "   LiveShell %(lsv)s by ZiZc3 (GPL-3.0), unchanged: %(lshome)s\n"
        "   (source of both: %(src)s) */\n"
        "#pragma once\n"
        "#define ZT_HH_VERSION \"%(v)s\"\n"
        "#define ZT_HH_SHA256 \"%(sha)s\"\n"
        "#define ZT_HH_SIZE %(size)du\n"
        "#define ZT_HH_PORT %(port)d\n"
        "#define ZT_HH_OLD_PORT %(old)d\n"
        "#define ZT_LS_VERSION \"%(lsv)s\"\n"
        "#define ZT_LS_SHA256 \"%(lssha)s\"\n"
        "#define ZT_LS_SIZE %(lssize)du\n"
        "#define ZT_LS_PORT %(lsport)d\n"
        % {"name": NAME, "v": VERSION, "home": HOMEPAGE, "commit": COMMIT, "src": SOURCE_NAME, "sha": ELF_SHA256,
           "size": ELF_SIZE, "port": PORT, "old": OLD_PORT, "lsv": LS_VERSION, "lshome": LS_HOMEPAGE,
           "lssha": LS_SHA256, "lssize": LS_SIZE, "lsport": LS_PORT}
        + incbin("zt_hh_elf", hsm_path) + incbin("zt_ls_elf", ls_path))


def write_header(work, out_hpp):
    """Checks both ELFs of work/out, copies them next to out_hpp and writes the header that embeds the copies."""
    hsm = os.path.join(work, "out", ELF_NAME)
    ls = os.path.join(work, "out", "liveshell.elf")
    for problem in (check_elf(hsm), check_elf(ls, LS_SHA256, "LiveShell %s" % LS_VERSION)):
        if problem:
            sys.exit("ERROR: " + problem)
    if os.path.getsize(hsm) != ELF_SIZE or os.path.getsize(ls) != LS_SIZE:
        sys.exit("ERROR: ELF_SIZE or LS_SIZE in build/homescreen_bundle.py is wrong")
    out_dir = os.path.dirname(os.path.abspath(out_hpp))
    os.makedirs(out_dir, exist_ok=True)
    copies = (os.path.join(out_dir, COPY_HSM), os.path.join(out_dir, COPY_LS))
    shutil.copyfile(hsm, copies[0])
    shutil.copyfile(ls, copies[1])
    with open(out_hpp, "w", encoding="ascii", newline="\n") as f:
        f.write(header_text(*copies))
    print("homescreen: %s %s (%d bytes) and LiveShell %s (%d bytes) -> %s" % (ELF_NAME, VERSION, ELF_SIZE, LS_VERSION,
                                                                            LS_SIZE, out_hpp))


def main(argv):
    if len(argv) == 2 and argv[1] == "fetch":
        fetch()
    elif len(argv) in (3, 4, 5) and argv[1] == "build":
        build(argv[2], cache=argv[3] if len(argv) > 3 else CACHE, sdk=argv[4] if len(argv) > 4 else None)
    elif len(argv) in (2, 3) and argv[1] == "check-source":
        folder = argv[2] if len(argv) == 3 else CACHE
        problem = check_source(folder)
        if problem:
            sys.exit("ERROR: " + problem + " (every release carries it next to the ELF)")
        print("ok: %s is the source of %s %s" % (os.path.join(folder, SOURCE_NAME), NAME, VERSION))
    elif len(argv) == 4 and argv[1] == "header":
        write_header(argv[2], argv[3])
    elif len(argv) == 2 and argv[1] == "pins":      # for whoever raises the version: the values to put in above
        print("SOURCE_TREE_SHA256 = \"%s\"" % tree_hash(prepared()))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
