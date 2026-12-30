#!/usr/bin/env python3
"""Checks files downloaded from a GitHub release of PS5 Theme Studio.

  python tools/verify_release.py FOLDER

FOLDER holds SHA256SUMS.txt, SHA256SUMS.txt.sig and whichever files of the release you downloaded. The
signature has to be one of the key whose public half is in this repository (build/update_public_key.txt,
the same key the consoles check updates with), and every downloaded file has to have the checksum
SHA256SUMS.txt names. Files of the list that are not in the folder are only mentioned; a file in the folder that
looks like one of PS5 Theme Studio but is not in the list is an error (any other file there is left alone).

Needs the openssl command (3.0 or newer; Git for Windows has it). The same check by hand:

  openssl pkeyutl -verify -pubin -inkey build/update_public_key.pem -rawin -in SHA256SUMS.txt -sigfile SHA256SUMS.txt.sig
  sha256sum -c --ignore-missing SHA256SUMS.txt          (Linux; on Windows: Get-FileHash)
"""
import argparse
import base64
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "build"))
sys.path.insert(0, HERE)
import studio_release as rel  # noqa: E402
import make_update  # noqa: E402

SUMS = "SHA256SUMS.txt"
SIG = SUMS + ".sig"


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check(folder, public_key):
    """-> (problems, lines to print)"""
    problems, lines = [], []
    try:
        with open(os.path.join(folder, SUMS), "rb") as f:
            data = f.read()
        with open(os.path.join(folder, SIG), "rb") as f:
            sig = f.read()
    except OSError as e:
        return ["%s: %s" % (getattr(e, "filename", "") or SUMS, e.strerror or e)], lines
    if len(sig) != 64 or not make_update.verify(data, base64.b64encode(sig), public_key):
        return ["%s: the signature is not one of the PS5 Theme Studio key: do not use these files" % SIG], lines
    lines.append("signature   OK   %s" % SUMS)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return ["%s cannot be read" % SUMS], lines
    seen, listed = 0, set()
    for line in text.splitlines():
        if not line.strip():
            continue
        digest, sep, name = line.partition("  ")
        name = name.lstrip("*")
        if not sep or len(digest) != 64 or not name or os.path.basename(name) != name:
            problems.append("%s: a line that is not a checksum: %r" % (SUMS, line[:80]))
            continue
        listed.add(name)
        p = os.path.join(folder, name)
        if not os.path.isfile(p):
            lines.append("not here         %s" % name)
            continue
        seen += 1
        if sha256_file(p) == digest.lower():
            lines.append("checksum    OK   %s" % name)
        else:
            problems.append("%s: the checksum differs: the file is damaged or not the released one" % name)
    for name in sorted(os.listdir(folder)):
        if name not in listed and name not in (SUMS, SIG) and (name.lower().endswith(".elf") or "theme-studio" in name.lower()):
            problems.append("%s: not in %s: this file is not part of the release" % (name, SUMS))
    if not seen and not problems:
        problems.append("none of the files of %s is in %s" % (SUMS, folder))
    return problems, lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="check downloaded release files of PS5 Theme Studio")
    ap.add_argument("folder", help="the folder with SHA256SUMS.txt, SHA256SUMS.txt.sig and the downloads")
    a = ap.parse_args(argv)
    problems, lines = check(a.folder, rel.public_key(os.path.join(ROOT, "build")))
    for line in lines:
        print(line)
    for p in problems:
        print("ERROR: " + p)
    print("all downloaded files are the released ones" if not problems else "check FAILED")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
