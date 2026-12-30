#!/usr/bin/env python3
"""Home Screen Manager and LiveShell inside the PS5 payload of PS5 Theme Studio.

Home Screen Manager by lazyboy6791 (GPL-3.0, https://github.com/lazyboy6791/PS5HomeScreenManager), the
successor of Home Hider by Euphoric-Dev, is a payload of its own: it hides, renames and sorts the Home
screen's tiles, makes folders and more. The Studio's Home screen view works through its menu on port
9797. LiveShell by ZiZc3 (GPL-3.0, https://github.com/ZiZc3/LiveShell) plays a video behind the Home
screen; Home Hider had it built in, Home Screen Manager has not, so the payload carries it next to it.

PS5 Theme Studio builds Home Screen Manager itself, from the source of one release with three changes:
only the fonts with a free license stay in (KEEP_FONTS), the seven others are left out, two fixes
that are not in a release yet are applied (PATCHES, the pull requests 24 and 29 of its repository), and
the Studio adds two parts of its own (ADDITIONS): the start-up sounds, which the Studio's Home screen view
changes through it (experimental), and a start without its window when the payload starts it. (Up
to 2.4 it also added the languages of the menu; since 2.5 Home Screen Manager has them itself.) When a
new release has one of the fixes, take its patch out of PATCHES and of build/homescreen_patches/; one
that no longer fits the source stops the build. LiveShell is
built here too, from ZiZc3's published source, unchanged, inside the source tree of ZhiThemes (it uses
the OnionHEN libraries of that tree). Every ELF carries the list of the firmware versions it runs on
from the SDK it was built with: the ready-made HomeScreenManager.elf 2.5 ends at 14.23, the ready-made
liveshell.elf 1.5.2 at 13.60, and that of 1.7.0 is older than the SDK's entries for 14.23, 14.40 and
14.42. The author keeps "Discover" (the online wallpaper list of LiveShell's own page) out of the
published source, so a LiveShell built from it has none. The payload hands both to the PS5's ELF loader
(apply_creator_patches.py, patch 11), so one ELF is enough.

  python build/homescreen_bundle.py fetch              gets the pinned source of both (git, by its commit,
                                                       each file as the commit has it) into the cache
                                                       and writes the source ZIP next to it
  python3 build/homescreen_bundle.py build WORK [CACHE [SDK]]
                                                       builds HomeScreenManager.elf in WORK (Linux/WSL,
                                                       PS5 payload SDK), checked against its SHA-256
  python3 build/homescreen_bundle.py build-liveshell WORK ZHITHEMES [CACHE [SDK]]
                                                       builds liveshell.elf in WORK, in a copy of the
                                                       ZhiThemes source tree, checked the same way
  python3 build/homescreen_bundle.py header WORK OUT   the header the payload includes (build_elf.sh)
  python build/homescreen_bundle.py check-source [DIR] is the source ZIP in DIR (default: the cache)?
  python build/homescreen_bundle.py pins               the tree SHA-256 of the changed source as it is now

After a change to what goes into the source (COMMIT, KEEP_FONTS, PATCHES, ADDITIONS, STUDIO_CHANGES): put
what "pins" prints into SOURCE_TREE_SHA256, build once with build/build_elf.sh and take ELF_SHA256 and
ELF_SIZE from what it reports (build_elf.sh sets up the compiler of the releases; "build" called alone
uses the system's clang, which can give a file that differs from run to run), then run "fetch" again
so that the source ZIP in the cache is the new one. The same goes for LiveShell (LS_SHA256, LS_SIZE).

The files are kept outside the repository, in ~/.ps5-theme-studio/homescreenmanager/<version>/. The
source ZIP (the changed Home Screen Manager source, with LiveShell's source in third_party/liveshell) is
checked against the SHA-256 of its content and attached to every PS5 Theme Studio release
(GPL-3.0 section 6: the source of the object code that is passed on). The same source and the same
compiler give the same HomeScreenManager.elf and liveshell.elf, byte for byte; any other result is
refused.
"""
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

NAME = "Home Screen Manager"
VERSION = "2.5"
TAG = "v2.5"
REPO = "lazyboy6791/PS5HomeScreenManager"
COMMIT = "39e92fdb28aa75866b3d06ca6577e26bb990803c"
HOMEPAGE = "https://github.com/%s" % REPO
ELF_NAME = "HomeScreenManager.elf"
# as clang 18.1.8 and the PS5 payload SDK 0.52 with the firmware 14.42 (build/make_sdk.sh) give it: the
# compiler and SDK of the releases, see .github/workflows/rebuild.yml; another compiler or SDK gives another file
ELF_SHA256 = "d2ac3c51bfd4c8a7b0c80aed12b21bfdc17550a296d3b93da7471617e4853dec"
ELF_SIZE = 2755760
SOURCE_NAME = "HomeScreenManager-%s-studio.source.zip" % VERSION
# the SHA-256 of the list "<SHA-256 of the file>  <path>" of every file of the changed source tree, sorted
# (tree_hash): it names the content of the source ZIP, whatever the ZIP program made of it
SOURCE_TREE_SHA256 = "3d8ec36b8799b717c2bc10ddb87a663a889a330946db97d8bda42bf8cbec0eb0"
CHANGED = "2026-12-25"      # the day the fonts were left out of the source (STUDIO-CHANGES.md)
PATCHED = "2026-12-28"      # the day the fixes were put in
ADDED = "2026-12-28"        # the day the start-up sounds were added
LOOKED_UP = "2026-12-30"    # the day the shell's helper library was no longer linked
OWN_PAGE = "2026-12-30"     # the day other web sites were shut out of every change
PORT = 9797                 # Home Screen Manager's menu and API on the PS5
OLD_PORT = 8090             # Home Hider, and Home Screen Manager before 2.3

# the fonts that stay in: the others carry no free license (third_party/fonts/NOTICE.txt of the source)
KEEP_FONTS = ("black-ops-one", "shojumaru", "firecat")
DROP_FONTS = ("copperplate-gothic-bold", "batman-forever-alternate", "mortal-kombat-4", "angry-birds",
              "distant-galaxy", "god-of-war", "homoarakhn")
# a download of more than 100 fonts for the menu's own-font box, not part of the program: the seven above are among
# them, so it is not passed on
FONT_COLLECTION = "assets/font_collection.zip"
# the pictures of its README (8 MB)
README_PICTURES = re.compile(r"assets/(?:banner|screenshot[0-9]+)\.png")
# the headers that hold the pages, the languages and the fonts: generated, and part of the source
GENERATED = ("src/webui_html.h", "src/folder_html.h", "src/lang_data.h", "src/fonts_data.h")
# the pages whose header a patch has to bring along: page -> (header, its name in it), as the Makefile makes them
PAGES = {"web/index.html": ("src/webui_html.h", "WEBUI_HTML"), "web/folder.html": ("src/folder_html.h", "FOLDER_HTML")}
# the fixes put into the source, in this order: pull requests to Home Screen Manager, as git format-patch gives them
PATCH_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "homescreen_patches")
PATCHES = ("24-big-thread-stack.patch", "29-leave-folder-page.patch")
# what PS5 Theme Studio adds after them, written the same way: its own, not a pull request to Home Screen Manager
ADDITIONS = ("studio-boot-sound.patch", "studio-quiet-start.patch", "studio-shell-library.patch", "studio-own-page-only.patch")

LS_NAME = "LiveShell"
LS_VERSION = "1.7.0"
LS_REPO = "ZiZc3/LiveShell"
LS_COMMIT = "0cf248ea5a4d92026ebbbdbe0963116473a67791"
LS_HOMEPAGE = "https://github.com/%s" % LS_REPO
LS_ELF_NAME = "liveshell.elf"
# built with the same compiler and SDK as ELF_SHA256 above
LS_SHA256 = "95f95038dd57a650f22b967237729d28bd8ea677ab0bc597c79dcf521f608e18"
LS_SIZE = 1379152
# the build time in it (__DATE__, __TIME__): a LiveShell takes over from a running one without a restart of the
# home screen when both name the same, so it changes with the pins and only with them
LS_BUILT = ("Dec 24 2026", "12:00:00")
# what is taken of its repository: all but the pictures of its README (25 MB)
LS_PATHS = ("LICENSE", "README.md", "assets/icon0.png", "src", "tools")
LS_TREE = "third_party/liveshell/"      # where the source ZIP keeps it
LS_PORT = 9050              # LiveShell's own page and API on the PS5

CACHE = os.path.join(os.path.expanduser("~"), ".ps5-theme-studio", "homescreenmanager", VERSION)
UPSTREAM_TAR = "upstream-%s.tar" % COMMIT[:12]
LS_TAR = "liveshell-%s.tar" % LS_COMMIT[:12]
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
(%(home)s, commit %(commit)s, GPL-3.0) with these changes:

## Fonts (%(day)s)

Seven of the ten built-in system fonts were left out, because their files state no free license:
Copperplate Gothic Bold, Batman Forever Alternate, Mortal Kombat 4, Angry Birds, Distant Galaxy,
God of War and Homoarakhn. Black Ops One, Shojumaru and Firecat stay in. For this,
`third_party/fonts/` holds three font files, `tools/embed_fonts.py` lists three fonts,
`src/fonts_data.h` was generated again from them, and `third_party/fonts/NOTICE.txt` says so.

## Fixes (%(patched)s)

Two pull requests to Home Screen Manager were put in, which its release %(v)s does not have:

- %(home)s/pull/24: the thread that puts custom backgrounds
  back, and the one that makes a folder, get a big stack. With the console's default of 64 KB Home
  Screen Manager could crash there. (`src/main.c`; taken over by its author for the next release.)
- %(home)s/pull/29: the folder page closes by itself after a
  game was started from it, and leaving a folder that was opened from the Game Library no longer gives
  an empty screen. (`src/main.c`, `src/platform.h`, `src/platform_host.c`, `src/platform_ps5.c`,
  `src/stubs/libSceShellUIUtil.c`, `web/folder.html`, `Makefile`, `tests/test_host.py`, `CHANGELOG.md`.)
  `src/folder_html.h` was generated again from the page.

## Start-up sounds (%(added)s, experimental)

PS5 Theme Studio added a part of its own, which is not a pull request to Home Screen Manager: the sound
the console plays when it is switched on (`/system_ex/vsh_asset/sfx_coldboot.at9`) and the one it plays
when it comes back from rest mode (`sfx_warmboot.at9`) can be replaced by a sound of your own (WAV or
MP3) and put back. It works the way Home Screen Manager's own home screen music does, with its ATRAC9
encoder, and with more care: the new file repeats the console's own one in everything but the sound
(the same header, the same length, the same size); nothing is written before a copy of the console's
own file is on the console, with its SHA-256 next to it, and has been read back and compared; what is
about to be written is noted first, so that a job cut short never leaves a sound of yours that could be
taken for the console's own; the new file is read back before and after it takes its place; the saved
copy is put back byte for byte, after a check against that SHA-256; and a saved copy is never deleted
(once it has been put back it is moved to `bootsound/kept/` in the data folder). No other file of that
folder is touched. It has no page in Home Screen Manager's menu: the Studio on the PC uses it through
`GET /api/bootsound` and `POST /api/bootsound/prepare`, `/cancel` and `/reset`, and "Undo everything I
changed" puts both sounds back too. When it was added it had only run on the desktop build
(`make host`) and its tests, not on a console.
(New: `src/sysboot.c`, `src/sysboot.h`. Changed: `src/main.c`, `src/atrac9.c`, `src/atrac9.h`,
`Makefile`, `tests/test_host.py`.)

## A start without the menu (%(added)s)

The payload of PS5 Theme Studio starts Home Screen Manager next to its theme. Nobody asked for the menu
then, so it stays closed for that one start, whatever the settings say: the payload leaves
`studio_start.txt` in the data folder just before, and Home Screen Manager takes it away when it starts.
The settings are not changed, and every other start works as before. (Changed: `src/main.c`,
`tests/test_host.py`.)

## The shell's helper library (%(looked)s)

The folder page's way to the home screen (pull request 29 above) linked `libSceShellUIUtil.sprx`. A payload
that links a library the console does not give it is not started at all. Now the library is looked up, and
loaded if needed, once at the start; without it Home Screen Manager works as usual, and a folder closes as in
%(v)s: through the browser itself, and after a game was started from it its window stays until circle is pressed. Home Screen Manager's author does the same in the version after %(v)s; the code here is PS5 Theme
Studio's own. (`src/main.c`, `src/platform.h`, `src/platform_host.c`, `src/platform_ps5.c`, `web/folder.html`,
`Makefile`, `tests/test_host.py`; `src/stubs/libSceShellUIUtil.c` is no longer needed and was taken out.)

## Changes only from its own page (%(own)s)

Twelve paths that change something (profile pictures, where the system tiles open, offline activation and
fake sign-in) stood before the checks every other change goes through: a web page open in any browser in the
same network could use them, with nothing but a picture that has such an address. They need a POST now, and a
request from another web site is refused, also from one that points a name of its own at the console (Host has
to be an address or a name only the network at home can have, such as localhost, ps5, ps5.local or
ps5.fritz.box). The menu, and programs that are no browser, work as before. (`src/http.c`, `src/main.c`,
`tests/test_host.py`.)

Nothing else was changed in the program; the README and the tests still describe the ten fonts of the
original. Two things of the original repository that are not part of the program are missing here:
`assets/font_collection.zip` (more than 100 fonts to download, the seven above among them) and the
pictures of the README.

## LiveShell

`third_party/liveshell/` holds the source of the LiveShell that comes inside the same payload, for the
live wallpaper: LiveShell %(ls)s by ZiZc3 (%(lshome)s, commit %(lscommit)s, GPL-3.0), unchanged
(without the two pictures of its README). Home Screen Manager itself does not use LiveShell.

PS5 Theme Studio builds `liveshell.elf` from it, so that it knows the same firmware versions as the
rest of the payload. "Discover", the online wallpaper list of the ready-made LiveShell, is not in the
published source and therefore not in this build.

## Build

Home Screen Manager: `make` with the PS5 payload SDK, as BUILDING.md says. LiveShell: `src/` and
`assets/icon0.png` go into `src/source/liveshell/` of the ZhiThemes source tree (its OnionHEN libraries
are part of LiveShell), with `add_subdirectory(liveshell)` in `src/source/CMakeLists.txt` and the CMake
target `liveshell`. `build/homescreen_bundle.py` of PS5 Theme Studio (`build`, `build-liveshell`) does
both and checks each result against its SHA-256.
"""


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def open_text(path):
    with open(path, encoding="ascii", errors="replace") as f:
        return f.read()


def run(args, **kw):
    return subprocess.run(args, check=True, **kw)


# ---------------------------------------------------------------- the source
def fetch_upstream(cache=CACHE, homepage=HOMEPAGE, commit=COMMIT, tar_name=UPSTREAM_TAR, paths=()):
    """The source tree of a commit (paths: only these of it) as a tar file in the cache (git names a commit by the
    hash of its content)."""
    path = os.path.join(cache, tar_name)
    if os.path.isfile(path):
        print("present: %s" % path)
        return path
    os.makedirs(cache, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="hsm-git-")
    try:
        run(["git", "init", "-q", "--bare", tmp])
        print("fetching %s at %s" % (homepage, commit))
        source = homepage
        if paths:       # the other files are not even downloaded: git archive gets the contents it needs by itself
            run(["git", "-C", tmp, "remote", "add", "origin", homepage])
            source = "origin"
        run(["git", "-C", tmp, "fetch", "-q", "--depth", "1"] + (["--filter=blob:none"] if paths else []) + [source, commit])
        got = run(["git", "-C", tmp, "rev-parse", "FETCH_HEAD"], capture_output=True, text=True).stdout.strip()
        if got != commit:
            sys.exit("ERROR: git gave commit %s, not %s" % (got, commit))
        # the files as the commit has them: git for Windows would turn LF into CRLF here (core.autocrlf)
        run(["git", "-C", tmp, "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive", "--format=tar",
             "-o", path + ".part", commit] + (["--"] + list(paths) if paths else []))
        differ = not_as_committed(read_tree(path + ".part"), blob_ids(tmp, commit, paths))
        if differ:
            os.remove(path + ".part")
            sys.exit("ERROR: git did not give these files as the commit has them (line ends converted?): %s" % (
                ", ".join(differ[:5]) + (" and %d more" % (len(differ) - 5) if len(differ) > 5 else "")))
        os.replace(path + ".part", path)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("written: %s (%d bytes)" % (path, os.path.getsize(path)))
    return path


def fetch_liveshell(cache=CACHE):
    return fetch_upstream(cache, LS_HOMEPAGE, LS_COMMIT, LS_TAR, LS_PATHS)


def blob_ids(repo, commit=COMMIT, paths=()):
    """{path: blob id} of the regular files of a commit (paths: only these of it) in the git repository repo."""
    out = run(["git", "-C", repo, "ls-tree", "-r", "-z", commit] + (["--"] + list(paths) if paths else []),
              capture_output=True).stdout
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
                name = m.name[2:] if m.name.startswith("./") else m.name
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


def page_header(files, page):
    """The header of a page as tools/embed.py of the tree writes it (run on the tree, line ends as on Linux)."""
    tmp = tempfile.mkdtemp(prefix="hsm-page-")
    try:
        for name, data in (("embed.py", files["tools/embed.py"]), ("page.html", files[page])):
            with open(os.path.join(tmp, name), "wb") as f:
                f.write(data)
        out = os.path.join(tmp, "page.h")
        run([sys.executable, "-I", os.path.join(tmp, "embed.py"), os.path.join(tmp, "page.html"), out, PAGES[page][1]])
        with open(out, "rb") as f:
            return f.read().replace(b"\r\n", b"\n")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


HUNK = re.compile(rb"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def apply_patch(files, patch, what="the patch"):
    """The source tree {path: bytes} with a patch as git format-patch writes it (bytes). Every line has to be where
    the patch says: a patch for another source is refused, never squeezed in."""
    def refuse(why):
        sys.exit("ERROR: %s does not fit the source: %s" % (what, why))
    files, lines, at, name, hunks = dict(files), patch.replace(b"\r\n", b"\n").split(b"\n"), 0, None, 0
    while at < len(lines):
        line = lines[at]
        if line.startswith((b"rename ", b"copy ", b"GIT binary patch", b"Binary files ")):
            refuse("%s is not supported" % line.decode("utf-8", "replace"))
        gone = line.startswith(b"--- a/") and lines[at + 1:at + 2] == [b"+++ /dev/null"]     # the patch deletes the file
        if gone or line.startswith(b"--- ") and at + 1 < len(lines) and lines[at + 1].startswith(b"+++ b/"):
            name, new = (line if gone else lines[at + 1])[6:].decode("utf-8"), line == b"--- /dev/null"
            if new == (name in files) or (not new and line != b"--- a/" + name.encode("utf-8")):
                refuse("%s %s" % (name, "is there already" if new else "is not there"))
            old, done, moved = ([] if new else files[name].split(b"\n")), 0, 0
            if old and old.pop() != b"":
                refuse("%s does not end with a line end" % name)
            result = []
            at += 2
            while at < len(lines) and lines[at].startswith(b"@@ "):
                m = HUNK.match(lines[at])
                start, count, start_new, count_new = (int(v) if v is not None else 1 for v in m.groups())
                start -= 1 if count else 0
                if start < done or start_new - (1 if count_new else 0) != start + moved:
                    refuse("%s, the part at line %d" % (name, start + 1))
                result += old[done:start]
                done, end, end_new = start, start + count, len(result) + count_new
                at += 1
                while done < end or len(result) < end_new:
                    kind, text = (lines[at][:1], lines[at][1:]) if at < len(lines) else (b"", b"")
                    if kind in (b" ", b"-"):
                        if done >= len(old) or old[done] != text:
                            refuse("%s, line %d is another one" % (name, done + 1))
                        done += 1
                    if kind in (b" ", b"+"):
                        result.append(text)
                    elif kind != b"-":
                        refuse("%s, the part at line %d is cut off" % (name, start + 1))
                    at += 1
                if done != end or len(result) != end_new or lines[at:at + 1] and lines[at].startswith(b"\\"):
                    refuse("%s, the part at line %d" % (name, start + 1))
                moved += count_new - count
                hunks += 1
            files[name] = b"\n".join(result + old[done:]) + b"\n"
            if gone and files.pop(name) != b"\n":
                refuse("%s would not be empty" % name)
            continue
        at += 1
    if not hunks:
        refuse("there is nothing in it")
    return files


def apply_patches(files):
    """The fixes of PATCHES and the Studio's ADDITIONS in the source tree {path: bytes}, with the headers of the pages
    they change made again."""
    before = files
    for name in PATCHES + ADDITIONS:
        with open(os.path.join(PATCH_DIR, name), "rb") as f:
            files = apply_patch(files, f.read(), "build/homescreen_patches/" + name)
    for page, (header, _) in PAGES.items():
        if files.get(page) != before.get(page):
            files[header] = page_header(files, page)
    return files


def liveshell_version(liveshell):
    """The version that LiveShell's source tree {path: bytes} gives on its own page, or None."""
    found = re.search(rb"<b>LiveShell Engine v([0-9.]+)</b>", liveshell.get("src/liveshell_page.html", b""))
    return found.group(1).decode("ascii") if found else None


def prepare(files, liveshell):
    """What goes into the source ZIP of the (patched) source tree {path: bytes}: only the fonts with a free license.
    LiveShell's source tree goes next to it; the pictures of the README and the font collection do not come along."""
    if liveshell_version(liveshell) != LS_VERSION or "src/CMakeLists.txt" not in liveshell or "LICENSE" not in liveshell:
        sys.exit("ERROR: this is not the source of LiveShell %s" % LS_VERSION)
    if any(name.startswith(LS_TREE) for name in files):
        sys.exit("ERROR: the source brings a LiveShell of its own in %s" % LS_TREE)
    files = {name: data for name, data in files.items() if not README_PICTURES.fullmatch(name)}
    if files.pop(FONT_COLLECTION, None) is None:
        sys.exit("ERROR: the source has no %s: is the font collection somewhere else now?" % FONT_COLLECTION)
    more = sorted(n for n in files if n.lower().endswith((".zip", ".otf", ".pyc", ".elf")))
    if more:        # nothing that nobody looked at is passed on
        sys.exit("ERROR: the source has unexpected files: %s" % ", ".join(more[:5]))
    files.update((LS_TREE + name, data) for name, data in liveshell.items())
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
    notes = {"v": VERSION, "day": CHANGED, "patched": PATCHED, "added": ADDED, "looked": LOOKED_UP, "own": OWN_PAGE, "home": HOMEPAGE, "commit": COMMIT, "ls": LS_VERSION,
             "lshome": LS_HOMEPAGE, "lscommit": LS_COMMIT}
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
    return prepare(apply_patches(read_tree(fetch_upstream(cache))), read_tree(fetch_liveshell(cache)))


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
    """Builds HomeScreenManager.elf in work/src from the prepared source and puts it into work/out. The result must
    be the pinned file."""
    sdk = sdk or os.environ.get("PS5_PAYLOAD_SDK") or "/opt/ps5-payload-sdk"
    files = prepared(cache)
    if tree_hash(files) != SOURCE_TREE_SHA256:
        sys.exit("ERROR: the changed source is not the pinned one (tree SHA-256 %s, expected %s)" % (
            tree_hash(files), SOURCE_TREE_SHA256))
    out = os.path.join(work, "out")
    done = os.path.join(out, ELF_NAME)
    from_source = done + ".source"      # the tree the ELF there was built from: a pin of the source changed alone builds again
    if check_elf(done) is None and os.path.isfile(from_source) and open_text(from_source) == SOURCE_TREE_SHA256:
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
    for name in GENERATED:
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
    with open(from_source, "w", encoding="ascii") as f:
        f.write(SOURCE_TREE_SHA256)
    print("homescreen: %s (%d bytes, SHA-256 %s)" % (done, os.path.getsize(done), ELF_SHA256))


def liveshell_tree(zhithemes, liveshell, tree):
    """A copy of the ZhiThemes source tree (its src folder) in tree, with LiveShell's source {path: bytes} as one more
    part of it, as LiveShell's own tools/build.sh does it."""
    shutil.copytree(os.path.join(zhithemes, "src"), tree, ignore=shutil.ignore_patterns("build", "build-diag"))
    for folder, _, names in os.walk(tree):
        for name in names:
            if name.endswith((".sh", ".py")):       # the tree may come from Windows: scripts need line ends of Linux
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    data = f.read()
                if b"\r\n" in data:
                    with open(path, "wb") as f:
                        f.write(data.replace(b"\r\n", b"\n"))
    part = os.path.join(tree, "source", "liveshell")
    os.makedirs(part)
    for name, data in liveshell.items():
        if name.startswith("src/") or name == "assets/icon0.png":
            with open(os.path.join(part, name.rsplit("/", 1)[1]), "wb") as f:
                f.write(data)
    with open(os.path.join(tree, "source", "CMakeLists.txt"), "ab") as f:
        f.write(b"\nadd_subdirectory(liveshell)\n")


def build_liveshell(work, zhithemes, cache=CACHE, sdk=None, jobs=4):
    """Builds liveshell.elf in work/liveshell, in a copy of the ZhiThemes source tree, and puts it into work/out. The
    result must be the pinned file."""
    sdk = os.path.abspath(sdk or os.environ.get("PS5_PAYLOAD_SDK") or "/opt/ps5-payload-sdk")
    done = os.path.join(work, "out", LS_ELF_NAME)
    if check_elf(done, LS_SHA256, LS_NAME) is None:
        print("homescreen: %s %s is built already: %s" % (LS_NAME, LS_VERSION, done))
        return
    base = os.path.abspath(os.path.join(work, "liveshell"))
    shutil.rmtree(base, ignore_errors=True)
    tree, out = os.path.join(base, "src"), os.path.join(base, "build")
    liveshell_tree(zhithemes, read_tree(fetch_liveshell(cache)), tree)
    # an input of another part of the tree, which is not built: nothing is downloaded for it
    stub = os.path.join(base, "kstuff.elf")
    with open(stub, "wb") as f:
        f.write(b"OnionHEN-STUB:kstuff.elf\0")
    # no paths of this machine and no clock in the ELF (as build_elf.sh does it for the payload)
    options = os.path.join(base, "paths.cmake")
    with open(options, "w", encoding="utf-8", newline="\n") as f:
        f.write('add_compile_options("-ffile-prefix-map=%s=/build" "-ffile-prefix-map=%s=/sdk")\n' % (base, sdk))
        f.write('add_compile_options("-Wno-builtin-macro-redefined" "-D__DATE__=\\"%s\\"" "-D__TIME__=\\"%s\\"")\n' % LS_BUILT)
    print("homescreen: building %s %s (PS5_PAYLOAD_SDK=%s)" % (LS_NAME, LS_VERSION, sdk))
    env = dict(os.environ, PS5_PAYLOAD_SDK=sdk, PATH=os.path.join(sdk, "bin") + os.pathsep + os.environ.get("PATH", ""))
    log = os.path.join(work, "liveshell.log")
    with open(log, "wb") as f:
        for args in ([os.path.join(sdk, "bin", "prospero-cmake"), "-S", os.path.join(tree, "source"), "-B", out, "-G", "Ninja",
                      "-DCMAKE_BUILD_TYPE=Release", "-DONIONHEN_KSTUFF_ELF=" + stub, "-DPS5_PAYLOAD_SDK=" + sdk,
                      "-DCMAKE_SKIP_RPATH=ON", "-DCMAKE_PROJECT_INCLUDE=" + options],
                     ["cmake", "--build", out, "-j%d" % jobs, "--target", "liveshell"]):
            r = subprocess.run(args, env=env, stdout=f, stderr=subprocess.STDOUT)
            if r.returncode != 0:
                break
    if r.returncode != 0:
        with open(log, "rb") as f:
            sys.stderr.write(f.read()[-3000:].decode("utf-8", "replace"))
        sys.exit("ERROR: the build of %s failed (%s)" % (LS_NAME, log))
    built = os.path.join(out, "bin", LS_ELF_NAME)
    problem = check_elf(built, LS_SHA256, "%s %s as PS5 Theme Studio builds it" % (LS_NAME, LS_VERSION))
    if problem:
        sys.exit("ERROR: " + problem + "\n       (another compiler or SDK than the release was built with?)")
    os.makedirs(os.path.dirname(done), exist_ok=True)
    shutil.copyfile(built, done)
    print("homescreen: %s (%d bytes, SHA-256 %s)" % (done, os.path.getsize(done), LS_SHA256))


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
        "   with only the fonts that have a free license, two fixes of its pull requests 24 and 29 and the\n"
        "   start-up sounds added by PS5 Theme Studio (experimental), and\n"
        "   LiveShell %(lsv)s by ZiZc3 (GPL-3.0), built by PS5 Theme Studio from its unchanged source:\n"
        "   %(lshome)s (commit %(lscommit)s)\n"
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
           "lscommit": LS_COMMIT, "lssha": LS_SHA256, "lssize": LS_SIZE, "lsport": LS_PORT}
        + incbin("zt_hh_elf", hsm_path) + incbin("zt_ls_elf", ls_path))


def write_header(work, out_hpp):
    """Checks both ELFs of work/out, copies them next to out_hpp and writes the header that embeds the copies."""
    hsm = os.path.join(work, "out", ELF_NAME)
    ls = os.path.join(work, "out", LS_ELF_NAME)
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
    elif len(argv) in (4, 5, 6) and argv[1] == "build-liveshell":
        build_liveshell(argv[2], argv[3], cache=argv[4] if len(argv) > 4 else CACHE, sdk=argv[5] if len(argv) > 5 else None)
    elif len(argv) in (2, 3) and argv[1] == "check-source":
        folder = argv[2] if len(argv) == 3 else CACHE
        problem = check_source(folder)
        if problem:
            sys.exit("ERROR: " + problem + " (every release carries it next to the ELF)")
        print("ok: %s is the source of %s %s and %s %s" % (os.path.join(folder, SOURCE_NAME), NAME, VERSION, LS_NAME, LS_VERSION))
    elif len(argv) == 4 and argv[1] == "header":
        write_header(argv[2], argv[3])
    elif len(argv) == 2 and argv[1] == "pins":      # for whoever raises the version: the values to put in above
        print("SOURCE_TREE_SHA256 = \"%s\"" % tree_hash(prepared()))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
