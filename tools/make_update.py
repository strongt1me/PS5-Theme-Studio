#!/usr/bin/env python3
"""Makes update/latest.json for a release of the PS5 payload of PS5 Theme Studio.

The consoles read that file (raw.githubusercontent.com, branch main) and download the ELF it names
from the GitHub release. Its fields are signed with the publisher's Ed25519 key; the payload only
takes a file that this key signed (the public half is built into it: build/update_public_key.txt).

  python tools/make_update.py --new-key            once: makes the key (kept outside the repository)
  python tools/make_update.py [ELF] --notes "..."  for a release (ELF: release/ZhiThemes-Creator.elf)
  python tools/make_update.py --check              checks update/latest.json against the public key
  python tools/make_update.py --pldmgr             writes only the Payload Manager entry from update/latest.json

A release also writes payload-manager/ps5-theme-studio.json: the entry for itsPLK's PS5 Payload
Manager. The source https://github.com/strongt1me/ps5-payload-source reads it from branch main.

Version, build and repository: build/studio_release.py. Needs the openssl command (OpenSSL 3; Git
for Windows has one). Never commit the private key; lose it and installed consoles can only be
updated by sending a new ELF by hand.
"""
import argparse
import base64
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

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

DEFAULT_KEY = os.path.join(os.path.expanduser("~"), ".ps5-theme-studio", "update-key.pem")
DEFAULT_ELF = os.path.join(ROOT, "release", "ZhiThemes-Creator.elf")
LATEST = os.path.join(ROOT, "update", "latest.json")
PLDMGR = os.path.join(ROOT, "payload-manager", "ps5-theme-studio.json")
# the entry in the Payload Manager (English, like the other entries of the source)
PLDMGR_ID = "ps5-theme-studio"
PLDMGR_NAME = "PS5 Theme Studio"
PLDMGR_DESCRIPTION = (
    "Custom themes for the PS5 home screen (modified version of ZhiThemes by Zhi). Design them on your PC "
    "with PS5 Theme Studio (live preview, one click to the PS5) or edit them in any browser at "
    "http://PS5-IP:4444. Options > PS5 Theme Studio on the PS5. Comes with Home Screen Manager 2.5 by lazyboy6791 "
    "and LiveShell by ZiZc3 and starts them too (off under Options > PS5 Theme Studio > Tools). "
    "Do not run together with etaHEN, OnionHEN or AniketosHEN.")
# DER header of an Ed25519 public key (SubjectPublicKeyInfo), followed by its 32 bytes
ED25519_DER = bytes.fromhex("302a300506032b6570032100")
MAX_ELF = 48 << 20  # the module refuses bigger files
MAX_NOTES = 600    # bytes of UTF-8, as the module counts them
MAX_VERSION = 40   # the module's limit for the version text


def openssl(*args, data=None):
    exe = shutil.which("openssl")
    if not exe:
        sys.exit("ERROR: the openssl command was not found (Git for Windows: C:\\Program Files\\Git\\usr\\bin)")
    r = subprocess.run([exe] + list(args), input=data, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("openssl %s: %s" % (args[0], r.stderr.decode(errors="replace").strip()))
    return r.stdout


def signed_text(m):
    """Exactly what the module checks (zt_update.cpp signed_text())."""
    return "\n".join([rel.SIGNED_TAG, m["version"], str(m["build"]), str(m["size"]), m["sha256"], m["url"],
                      m["notes"]]).encode("utf-8")


def sign(text, key_path):
    with tempfile.TemporaryDirectory() as tmp:
        msg = os.path.join(tmp, "msg")
        with open(msg, "wb") as f:
            f.write(text)
        sig = openssl("pkeyutl", "-sign", "-inkey", key_path, "-rawin", "-in", msg)
    if len(sig) != 64:
        raise RuntimeError("the key did not give an Ed25519 signature (%d bytes)" % len(sig))
    return base64.b64encode(sig).decode("ascii")


# RFC 8032, 7.1, test 2: a signature every openssl that can check Ed25519 files accepts
KNOWN = (b"\x72", "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
         "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00")


def verify(text, sig_b64, public_key):
    """whether the signature fits; SystemExit when the openssl here cannot tell (older than 3.0): that is no forgery"""
    if _verify(text, base64.b64decode(sig_b64), public_key):
        return True
    if not _verify(KNOWN[0], bytes.fromhex(KNOWN[2]), bytes.fromhex(KNOWN[1])):
        sys.exit("ERROR: this openssl cannot check the signature; version 3.0 or newer is needed "
                 "(Git for Windows: C:\\Program Files\\Git\\usr\\bin)")
    return False


def _verify(text, sig, public_key):
    with tempfile.TemporaryDirectory() as tmp:
        paths = {n: os.path.join(tmp, n) for n in ("msg", "sig", "pub.der", "pub.pem")}
        for name, data in (("msg", text), ("sig", sig), ("pub.der", ED25519_DER + public_key)):
            with open(paths[name], "wb") as f:
                f.write(data)
        openssl("pkey", "-pubin", "-inform", "DER", "-in", paths["pub.der"], "-out", paths["pub.pem"])
        try:
            out = openssl("pkeyutl", "-verify", "-pubin", "-inkey", paths["pub.pem"], "-rawin", "-in", paths["msg"],
                          "-sigfile", paths["sig"])
        except RuntimeError:
            return False
    return b"Success" in out


def public_of(key_path):
    der = openssl("pkey", "-in", key_path, "-pubout", "-outform", "DER")
    if len(der) != 44 or not der.startswith(ED25519_DER):
        raise RuntimeError("%s is not an Ed25519 key" % key_path)
    return der[-32:]


def new_key(key_path, build_dir, force=False):
    if os.path.exists(key_path):
        sys.exit("ERROR: %s exists already; a new key would lock out every console that has the old one" % key_path)
    pub_file = os.path.join(build_dir, rel.PUBLIC_KEY_FILE)
    if os.path.exists(pub_file) and not force:
        # also from another PC or with --key elsewhere: the consoles out there only take the key in this file
        sys.exit("ERROR: build/%s holds a key already; a new one locks out every console that has the old one "
                 "(--force to replace it anyway)" % rel.PUBLIC_KEY_FILE)
    if os.path.abspath(key_path).startswith(ROOT + os.sep):
        sys.exit("ERROR: the private key must not be inside the repository")
    os.makedirs(os.path.dirname(key_path), exist_ok=True)
    openssl("genpkey", "-algorithm", "ed25519", "-out", key_path)
    try:
        os.chmod(key_path, 0o600)  # the private half signs every release: owner-only where that applies
    except OSError:
        pass    # e.g. Windows, where chmod does not carry POSIX permissions anyway
    pub = public_of(key_path)
    with open(os.path.join(build_dir, rel.PUBLIC_KEY_FILE), "w", encoding="ascii", newline="\n") as f:
        f.write(pub.hex() + "\n")
    print("private key: %s (back it up; never commit it)" % key_path)
    print("public key:  build/%s = %s" % (rel.PUBLIC_KEY_FILE, pub.hex()))


def check_elf(data, pub=None):
    """The ELF must be the build of build/studio_release.py (else the console would never take it over)."""
    if not data.startswith(b"\x7fELF"):
        sys.exit("ERROR: not an ELF file")
    if len(data) > MAX_ELF:
        sys.exit("ERROR: the ELF is bigger than the %d MB the console takes" % (MAX_ELF >> 20))
    if rel.MANIFEST_URL.encode() not in data or (rel.SIGNED_TAG + "\n").encode() not in data:
        sys.exit("ERROR: this ELF does not check %s for updates (an older or other build?)" % rel.REPO)
    if b"\0" + rel.VERSION.encode() + b"\0" not in data:
        sys.exit("ERROR: this ELF is not version %s (build it again after changing build/studio_release.py)"
                 % rel.VERSION)
    if b"\0%d\0" % rel.BUILD not in data:
        sys.exit("ERROR: this ELF is not build %d (build it again after changing build/studio_release.py)"
                 % rel.BUILD)
    if (pub if pub is not None else rel.public_key(os.path.join(ROOT, "build"))) not in data:
        sys.exit("ERROR: this ELF does not carry the key of build/%s: it could not check later updates"
                 % rel.PUBLIC_KEY_FILE)


def check_older(out_path):
    """A new manifest must be a newer build than the one there (else the consoles never take it)."""
    try:
        with open(out_path, encoding="utf-8") as f:
            old = json.load(f)
        old_build, old_version = int(old.get("build", 0)), str(old.get("version", ""))
    except (OSError, ValueError, TypeError, AttributeError):
        return
    if old_build > rel.BUILD or (old_build == rel.BUILD and old_version != rel.VERSION):
        sys.exit("ERROR: %s has build %d (version %s) already: raise BUILD in build/studio_release.py"
                 % (shown(out_path), old_build, old_version))


def make(elf_path, notes, key_path, out_path, pldmgr_path=PLDMGR):
    if not os.path.exists(key_path):
        sys.exit("ERROR: no key at %s (python tools/make_update.py --new-key)" % key_path)
    if len(notes.encode("utf-8")) > MAX_NOTES:
        sys.exit("ERROR: the notes may have %d bytes (UTF-8), these have %d" % (MAX_NOTES, len(notes.encode("utf-8"))))
    if "\0" in notes:
        sys.exit("ERROR: the notes must not contain a NUL character")
    if len(rel.VERSION.encode("utf-8")) > MAX_VERSION:
        sys.exit("ERROR: the version may have %d characters" % MAX_VERSION)
    pub = rel.public_key(os.path.join(ROOT, "build"))
    if public_of(key_path) != pub:
        sys.exit("ERROR: this key does not belong to build/%s" % rel.PUBLIC_KEY_FILE)
    with open(elf_path, "rb") as f:
        data = f.read()
    check_elf(data, pub)
    check_older(out_path)
    asset = rel.ASSET % rel.VERSION
    m = {"version": rel.VERSION, "build": rel.BUILD, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
         "url": "%sv%s/%s" % (rel.DOWNLOAD_PREFIX, rel.VERSION, asset), "notes": notes}
    m["sig"] = sign(signed_text(m), key_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(m, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print("written: %s" % shown(out_path))
    write_pldmgr(m, pldmgr_path)
    print("1. GitHub release with the tag v%s, the ELF uploaded as %s (%d bytes, sha256 %s)"
          % (rel.VERSION, asset, m["size"], m["sha256"]))
    print("2. commit and push update/latest.json and payload-manager/ to %s (branch %s)" % (rel.REPO, rel.BRANCH))


def pldmgr_entry(m, day=None):
    """The Payload Manager entry for the release that latest.json names (same ELF, same checksum)."""
    # also usable on its own as a source (then the manager shows "name" and "category")
    return {"name": PLDMGR_NAME, "payloads": [{
        "id": PLDMGR_ID,
        "name": PLDMGR_NAME,
        "filename": m["url"].rsplit("/", 1)[1],
        "url": m["url"],
        "description": PLDMGR_DESCRIPTION,
        "version": "v" + m["version"],
        "last_update": day or datetime.date.today().isoformat(),
        "category": "Utilities & Tools",
        "checksum": m["sha256"],
        "author": "strongt1me",
        "details_url": "https://raw.githubusercontent.com/%s/%s/README.md" % (rel.REPO, rel.BRANCH),
        "source": "https://github.com/%s/releases" % rel.REPO,
    }]}


def write_pldmgr(m, path, day=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(pldmgr_entry(m, day), f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("written: %s" % shown(path))


def check_pldmgr(m, path):
    """The Payload Manager entry must name the same ELF as latest.json."""
    try:
        with open(path, encoding="utf-8") as f:
            p = json.load(f)["payloads"][0]
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        print("%s: cannot read it (%s)" % (shown(path), e))
        return False
    ok = (p.get("url"), p.get("checksum"), p.get("version")) == (m["url"], m["sha256"], "v" + m["version"])
    print("%s: %s" % (shown(path), "matches" if ok else
                      "does NOT match update/latest.json (python tools/make_update.py --pldmgr)"))
    return ok


def check(path):
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    ok = verify(signed_text(m), m.get("sig", ""), rel.public_key(os.path.join(ROOT, "build")))
    print("%s: version %s, build %s: signature %s" % (shown(path), m.get("version"), m.get("build"),
                                                       "OK" if ok else "WRONG"))
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("elf", nargs="?", default=DEFAULT_ELF)
    ap.add_argument("--notes", default="", help="what is new (shown on the PS5, at most 600 bytes of UTF-8)")
    ap.add_argument("--key", default=DEFAULT_KEY, help="private key (default: %(default)s)")
    ap.add_argument("--out", default=LATEST)
    ap.add_argument("--new-key", action="store_true", help="make the update key (once)")
    ap.add_argument("--force", action="store_true", help="with --new-key: replace the key in build/ (locks out consoles)")
    ap.add_argument("--check", action="store_true", help="check the signature of update/latest.json")
    ap.add_argument("--pldmgr", action="store_true", help="write the Payload Manager entry from update/latest.json")
    a = ap.parse_args()
    if a.new_key:
        new_key(a.key, os.path.join(ROOT, "build"), a.force)
    elif a.check:
        ok = check(a.out)
        if a.out == LATEST:
            with open(a.out, encoding="utf-8") as f:
                ok = check_pldmgr(json.load(f), PLDMGR) and ok
        sys.exit(0 if ok else 1)
    elif a.pldmgr:
        with open(a.out, encoding="utf-8") as f:
            write_pldmgr(json.load(f), PLDMGR)
    else:
        make(a.elf, a.notes, a.key, a.out)


if __name__ == "__main__":
    main()
