#!/usr/bin/env python3
"""Patches a copy of the ZhiThemes source tree for the "PS5 Theme Creator edition".

Usage: apply_creator_patches.py <tree>      (tree = the folder that contains src/ and theme/)

Idempotent, byte-exact, never touches the original: it only edits the working copy
that build_elf.sh made. Every edit asserts that the expected text is there.

What it changes (ZhiThemes is GPL-3.0 + NOTICE section 7(b): the author attribution
"ZhiThemes by Zhi" stays everywhere, and a modified version must say that it is modified):

 1. zt_brand.hpp   ZT_VERSION gets "+creator"; ZT_EDITION (printed after the name in
                   every log header and the payload start line) becomes
                   " (modified: PS5 Theme Creator edition)"; the note is a macro.
 2. main.cpp       the start notification says "Welcome to ZhiThemes <ver> by Zhi
                   (modified: PS5 Theme Creator edition)!".
 3. zt_update.cpp  the real updater is compiled out (the file's own stub branch is used):
                   no request to raw.githubusercontent.com, no download of the original
                   ELF, /update answers "{}" so the editor offers nothing.
 4. main.cpp       install_staged() returns at once, so a staged ELF left on the console
                   by an upstream ZhiThemes can never replace this modified build.
"""
import os
import sys


def patch(path, old, new):
    with open(path, "rb") as f:
        data = f.read()
    if new in data and old not in data:
        print("  already patched:", os.path.relpath(path))
        return
    n = data.count(old)
    if n != 1:
        sys.exit("ERROR: %s: expected exactly 1 occurrence of %r, found %d" % (path, old, n))
    with open(path, "wb") as f:
        f.write(data.replace(old, new, 1))
    print("  patched:", os.path.relpath(path))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    tree = os.path.abspath(sys.argv[1])
    src = os.path.join(tree, "src", "source")

    brand = os.path.join(src, "shellui", "include", "zt_brand.hpp")
    patch(brand,
          b'#define ZT_VERSION "0.1.1-alpha"',
          b'#define ZT_VERSION "0.1.1-alpha+creator"')
    patch(brand,
          b'#define ZT_EDITION (ZT_DIAG ? " diag" : "")',
          b'/* modified version (NOTICE, GPL-3.0 section 7(b)): says so wherever the name is printed */\n'
          b'#define ZT_MODIFIED_NOTE "(modified: PS5 Theme Creator edition)"\n'
          b'#define ZT_EDITION (ZT_DIAG ? " diag " ZT_MODIFIED_NOTE : " " ZT_MODIFIED_NOTE)')

    main_cpp = os.path.join(src, "zhithemes", "source", "main.cpp")
    patch(main_cpp,
          b'Welcome to ZhiThemes %s by %s! \\xF0',
          b'Welcome to ZhiThemes %s by %s " ZT_MODIFIED_NOTE "! \\xF0')
    patch(main_cpp,
          b'std::string install_staged() {\n  const std::string st = state();',
          b'std::string install_staged() {\n'
          b'  if (true) return std::string(); /* PS5 Theme Creator edition: self-update disabled */\n'
          b'  const std::string st = state();')

    upd = os.path.join(src, "shellui", "src", "zt_update.cpp")
    patch(upd,
          b'#if defined(ZHITHEMES) && ZHITHEMES\n\n#include <arpa/inet.h>',
          b'#if 0 /* PS5 Theme Creator edition: self-update compiled out (stub branch below) */\n\n#include <arpa/inet.h>')


if __name__ == "__main__":
    main()
