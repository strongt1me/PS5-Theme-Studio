#!/usr/bin/env python3
"""Builds the release ZIP of PS5 Theme Studio, with a Python for Windows inside.

The ZIP is the repository at a tag (git archive) plus python/: the official "Windows embeddable
package" from python.org, so nobody has to install Python on Windows (64-bit). Start-Studio.bat
uses it first and falls back to an installed Python 3.8+ without it (a git clone has none).

  python tools/make_release_zip.py              ZIP of the tag v<VERSION> (build/studio_release.py)
  python tools/make_release_zip.py --ref HEAD   ZIP of another commit (for a test)
  python tools/make_release_zip.py --download   fetches the Python package first, if it is missing
  python tools/make_release_zip.py --no-guides  skips the check of the user guides (a test build only)

The user guides (quick start, user manual, FAQ, in every language of the Studio) belong to every release: the ZIP is only built when
docs/manual/manual.json at the tag says they were reviewed for this version and tools/build_docs.py
has built them from the tagged sources into release/docs/<version>/ (built.json there records from what),
ready to upload next to the ZIP.

The Python package is kept outside the repository (~/.ps5-theme-studio/python-embed/) and checked
against the SHA-256 that python.org publishes for it; another file is refused.
"""
import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def shown(path):
    """path as printed: relative to the repository, or as it is when it is on another drive (Windows)"""
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


sys.path.insert(0, os.path.join(ROOT, "build"))
import studio_release as rel  # noqa: E402

# the Python the tests run on; python.org, "Windows embeddable package (64-bit)"
PY_VERSION = "3.14.10"
PY_FILE = "python-%s-embed-amd64.zip" % PY_VERSION
PY_URL = "https://www.python.org/ftp/python/%s/%s" % (PY_VERSION, PY_FILE)
PY_SHA256 = "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"
PY_CACHE = os.path.join(os.path.expanduser("~"), ".ps5-theme-studio", "python-embed")
PY_DIR = "python"  # in the ZIP, next to Start-Studio.bat
# a handful of files the Studio needs to start, checked by name
REQUIRED = ["Start-Studio.bat", "app/server.py", "app/studiolib/backend.py", "app/editor.html", "app/theme.js",
            "studio/index.html", "studio/brand.json", "studio/js/app.js", "studio/data/fields.json", "studio/i18n/en.json",
            "studio/i18n/de.json"]
# every file actually on disk under these folders must be in the ZIP too: a file Git does not
# track (an over-broad .gitignore rule, same class of bug as studio/data/fields.json up to 1.0.2,
# when the Studio showed "Server not reachable") would otherwise go missing from the ZIP without
# the fixed REQUIRED list above ever noticing
REQUIRED_DIRS = ["app/particles", "app/studiolib", "studio/css", "studio/js", "studio/i18n", "studio/data",
                 "studio/assets"]
PY_README = """Python %(v)s for Windows (64-bit), the "Windows embeddable package" from python.org.

Start-Studio.bat runs PS5 Theme Studio with it, so Python does not have to be installed.
It changes nothing on the PC and needs no setup; delete the folder and it is gone.

Source:  %(url)s
SHA-256: %(sha)s
License: Python Software Foundation License, see LICENSE.txt in this folder.
"""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def python_package(download=False, cache=PY_CACHE, expected=PY_SHA256):
    """The bytes of the embeddable package, checked against python.org's SHA-256."""
    path = os.path.join(cache, PY_FILE)
    if not os.path.isfile(path):
        if not download:
            sys.exit("ERROR: %s is missing; run again with --download (fetches %s)" % (path, PY_URL))
        os.makedirs(cache, exist_ok=True)
        print("downloading %s" % PY_URL)
        with urllib.request.urlopen(PY_URL, timeout=120) as r:
            data = r.read()
        if sha256(data) != expected:
            sys.exit("ERROR: the download does not have the SHA-256 python.org publishes; not kept")
        with open(path, "wb") as f:
            f.write(data)
    with open(path, "rb") as f:
        data = f.read()
    if sha256(data) != expected:
        sys.exit("ERROR: %s does not have the SHA-256 python.org publishes (%s): delete it and use --download"
                 % (path, expected))
    return data


def git_archive(ref, prefix):
    r = subprocess.run(["git", "-C", ROOT, "archive", "--format=zip", "--prefix=" + prefix, ref],
                       capture_output=True)
    if r.returncode != 0:
        sys.exit("ERROR: git archive %s: %s" % (ref, r.stderr.decode(errors="replace").strip()))
    return r.stdout


def tracked_files(ref, dirs):
    """Every file Git tracks under `dirs` at `ref` (git ls-tree, not the working copy: a
    checkout can hold local changes the archived ref does not have, and vice versa)."""
    r = subprocess.run(["git", "-C", ROOT, "ls-tree", "-r", "--name-only", ref, "--"] + dirs,
                       capture_output=True)
    if r.returncode != 0:
        sys.exit("ERROR: git ls-tree %s: %s" % (ref, r.stderr.decode(errors="replace").strip()))
    return r.stdout.decode().splitlines()


def ignored_files(dirs):
    """Files on this PC under `dirs` that an ignore rule keeps out of Git: the Studio here has them, the ZIP would not."""
    r = subprocess.run(["git", "-C", ROOT, "ls-files", "-o", "-i", "--exclude-standard", "--"] + dirs, capture_output=True)
    if r.returncode != 0:
        sys.exit("ERROR: git ls-files: %s" % r.stderr.decode(errors="replace").strip())
    # Python's cache and the original artwork studio/assets/ref are kept out on purpose
    return [n for n in r.stdout.decode().splitlines() if "/__pycache__/" not in n and not n.startswith("studio/assets/ref/")]


def build(archive, package, prefix, out_path, ref=None):
    """The repository ZIP plus <prefix>python/ from the embeddable package. With `ref`, every
    file Git tracks under REQUIRED_DIRS at that ref must be in the archive too: a file Git does
    not track there (an over-broad .gitignore rule, same class of bug as studio/data/fields.json
    up to 1.0.2, when the Studio showed "Server not reachable") would otherwise go missing from
    the ZIP without anyone noticing. The ZIP gets its name only when it is whole."""
    part = out_path + ".part"
    try:
        _build(archive, package, prefix, part, ref)
        os.replace(part, out_path)
    finally:
        if os.path.exists(part):
            os.remove(part)


def _build(archive, package, prefix, out_path, ref):
    names = set()
    with zipfile.ZipFile(io.BytesIO(archive)) as src, zipfile.ZipFile(io.BytesIO(package)) as py, \
            zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for info in src.infolist():
            if info.filename.startswith(prefix + PY_DIR + "/"):
                sys.exit("ERROR: the repository has a %s/ folder already" % PY_DIR)
            out.writestr(info, src.read(info.filename), zipfile.ZIP_DEFLATED, 9)
            names.add(info.filename)
        missing = [n for n in REQUIRED if prefix + n not in names]
        if ref is not None:
            missing += [n for n in tracked_files(ref, REQUIRED_DIRS) if prefix + n not in names]
        if missing:
            sys.exit("ERROR: the archive lacks %s (not tracked by Git? see .gitignore)" % ", ".join(missing))
        for info in py.infolist():
            if info.is_dir():
                continue
            entry = zipfile.ZipInfo(prefix + PY_DIR + "/" + info.filename, info.date_time)
            entry.external_attr = info.external_attr
            out.writestr(entry, py.read(info.filename), zipfile.ZIP_DEFLATED, 9)
        note = zipfile.ZipInfo(prefix + PY_DIR + "/README.txt", (2026, 1, 1, 0, 0, 0))
        out.writestr(note, (PY_README % {"v": PY_VERSION, "url": PY_URL, "sha": PY_SHA256}).replace("\n", "\r\n"),
                     zipfile.ZIP_DEFLATED, 9)


def guides_ready(ref, out_base=os.path.join(ROOT, "release", "docs"), version=rel.VERSION):
    """The built user guides of this version (PDFs and the HTML ZIP), or SystemExit with what to do."""
    try:
        shown = subprocess.run(["git", "-C", ROOT, "show", "%s:docs/manual/manual.json" % ref],
                               capture_output=True, check=True).stdout
        meta = json.loads(shown.decode("utf-8"))
    except (OSError, subprocess.CalledProcessError, ValueError):
        raise SystemExit("the user guides are missing at %s (docs/manual/manual.json)" % ref)
    if meta.get("reviewed_for") != version:
        raise SystemExit("the user guides were last reviewed for %s, not %s: read them through, change what is new, "
                         "set \"reviewed_for\" in docs/manual/manual.json, commit, then run tools/build_docs.py"
                         % (meta.get("reviewed_for"), version))
    folder = os.path.join(out_base, version)
    want = ["PS5-Theme-Studio-%s-%s.pdf" % (version, d[lang]["file"]) for d in meta["docs"] for lang in meta["languages"]]
    want.append("PS5-Theme-Studio-%s-Docs-HTML.zip" % version)
    missing = [w for w in want if not os.path.isfile(os.path.join(folder, w))]
    if missing:
        raise SystemExit("build the user guides first (python tools/build_docs.py); not in %s: %s"
                         % (folder, ", ".join(missing)))
    # built.json (tools/build_docs.py): built for this version, not as a draft, from the sources at ref, unchanged since
    again = "build them again from the tagged sources (python tools/build_docs.py)"
    try:
        with open(os.path.join(folder, "built.json"), encoding="utf-8") as f:
            stamp = json.load(f)
    except (OSError, ValueError):
        raise SystemExit("the user guides in %s have no build record: %s" % (folder, again))
    if stamp.get("version") != version or stamp.get("draft") or stamp.get("uncommitted"):
        raise SystemExit("the user guides in %s were built as a draft, for another version or from uncommitted "
                         "changes: %s" % (folder, again))
    try:
        at_ref = subprocess.run(["git", "-C", ROOT, "rev-parse", "%s:docs/manual" % ref, "%s:tools/build_docs.py" % ref],
                                capture_output=True, check=True).stdout.decode("ascii").split()
    except (OSError, subprocess.CalledProcessError):
        raise SystemExit("cannot read the guides' sources at %s" % ref)
    if stamp.get("sources") != at_ref:
        raise SystemExit("the user guides in %s were built from other sources than %s: %s" % (folder, ref, again))
    for w in want:
        with open(os.path.join(folder, w), "rb") as f:
            if sha256(f.read()) != stamp.get("files", {}).get(w):
                raise SystemExit("%s changed after the build: %s" % (w, again))
    return [os.path.join(folder, w) for w in want]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", default="v" + rel.VERSION, help="tag or commit (default: %(default)s)")
    ap.add_argument("--out", default=os.path.join(ROOT, "release", "PS5-Theme-Studio-%s.zip" % rel.VERSION))
    ap.add_argument("--download", action="store_true", help="fetch the Python package if it is missing")
    ap.add_argument("--no-guides", action="store_true", help="skip the check of the user guides (a test build only)")
    a = ap.parse_args()
    guides = [] if a.no_guides else guides_ready(a.ref)
    ignored = ignored_files(REQUIRED_DIRS)
    if ignored:
        sys.exit("ERROR: .gitignore keeps these files out of the ZIP: %s" % ", ".join(ignored[:10]))
    package = python_package(a.download)
    prefix = "PS5-Theme-Studio-%s/" % rel.VERSION
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    build(git_archive(a.ref, prefix), package, prefix, a.out, ref=a.ref)
    with open(a.out, "rb") as f:
        data = f.read()
    print("written: %s (%d bytes, sha256 %s)" % (shown(a.out), len(data), sha256(data)))
    print("with Python %s for Windows in %s%s/" % (PY_VERSION, prefix, PY_DIR))
    if guides:
        print("upload these user guides with the release too:")
        for g in guides:
            print("  " + shown(g))


if __name__ == "__main__":
    main()
