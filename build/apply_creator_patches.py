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
 5. main.cpp       diagnostic build only (ZT_DIAG): two more payload lines after the injection
                   (address read, welcome notification sent), each on the disk at once, to place a
                   crash in the gap between "injection 1" and the module's first "[boot]" line.
 6. prx.cpp        ShellUI keeps its own authid while the module starts. The original switched
                   the whole ShellUI process to the ptrace authid from "module main" until the
                   hooks were in; when ShellUI was busy in that window (right after the Payload
                   Manager's browser closed) its memory allocator failed ("[PMalloc Error]
                   Failed to commit 80d40009") and ShellUI died with SIGILL in libScePsm (kernel
                   log, PS5 12.00). The module handles now come from the kernel's module list
                   (kernel_dynlib_handle), which needs no ptrace authid. The diagnostic boot line
                   says "authid kept" instead of "authid ptrace".
 7. prx.cpp        diagnostic build only: the module list (zt_diag_modules) switches to the ptrace
                   authid just for its few system calls and back, so it is no longer empty.
"""
import os
import sys


def patch(path, old, new, done=None):
    """old -> new, exactly once. `done`: text only the patched file has, for a patch whose new
    text still contains the old one (then "old not in data" cannot tell that it is in)."""
    with open(path, "rb") as f:
        data = f.read()
    if (done is not None and done in data) or (done is None and new in data and old not in data):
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

    patch(main_cpp,
          b'  const std::string ip = console_ip();\n  char extra[200] = "";',
          b'  const std::string ip = console_ip();\n'
          b'  if (ZT_DIAG) /* PS5 Theme Creator edition: crash placement */\n'
          b'    logf("diag: after the injection: address %s", ip.empty() ? "-" : ip.c_str());\n'
          b'  char extra[200] = "";')
    patch(main_cpp,
          b'         loading.c_str(), extra);\n  if (ZT_DIAG)\n    notify("ZhiThemes DIAGNOSTIC build',
          b'         loading.c_str(), extra);\n'
          b'  if (ZT_DIAG) /* PS5 Theme Creator edition: crash placement */\n'
          b'    logf("diag: welcome notification sent");\n'
          b'  if (ZT_DIAG)\n    notify("ZhiThemes DIAGNOSTIC build')

    # 6. ShellUI keeps its own authid while the module starts (crash fix, see the docstring)
    prx = os.path.join(src, "shellui", "src", "prx.cpp")
    patch(prx,
          b'// ---------------------------------------------------------------------------\n'
          b'// Globals (referenced by other shellui translation units)',
          b'/* PS5 Theme Creator edition: module handles through the kernel\'s module list\n'
          b'   (kernel_dynlib_handle, no ptrace authid needed); the syscalls of\n'
          b'   get_module_handle() only as a fallback. ShellUI keeps its own authid. */\n'
          b'static int zt_module_handle(pid_t pid, const char *name) {\n'
          b'  uint32_t h = 0;\n'
          b'  if (kernel_dynlib_handle(pid, name, &h) == 0 && h)\n'
          b'    return (int)h;\n'
          b'  return get_module_handle(pid, name);\n'
          b'}\n'
          b'#define get_module_handle zt_module_handle\n'
          b'\n'
          b'// ---------------------------------------------------------------------------\n'
          b'// Globals (referenced by other shellui translation units)',
          done=b'static int zt_module_handle(')
    patch(prx,
          b'  AuthIdGuard auth(pid, set_ucred_to_ptrace());\n',
          b'  /* PS5 Theme Creator edition: no ptrace authid for ShellUI. Under it ShellUI\'s\n'
          b'     memory allocator failed ("PMalloc Error Failed to commit 80d40009") and\n'
          b'     ShellUI died (SIGILL in libScePsm) when it was busy, e.g. right after the\n'
          b'     Payload Manager closed (PS5 12.00). 0 = authid never changed. */\n'
          b'  AuthIdGuard auth(pid, 0);\n'
          b'  auth.release();\n')
    patch(prx,
          b'  set_proc_authid(pid, old_authid);\n  zt_log("zhithemes: module ready',
          b'  if (old_authid) /* PS5 Theme Creator edition: 0 = authid never changed */\n'
          b'    set_proc_authid(pid, old_authid);\n'
          b'  zt_log("zhithemes: module ready',
          done=b'if (old_authid) /* PS5 Theme Creator edition')
    patch(prx,
          b'  zt_boot_fine("authid ptrace");\n',
          b'  zt_boot_fine("authid kept (PS5 Theme Creator edition)");\n')

    # 7. diagnostic build only: the module list needs the ptrace authid, now just for the list itself
    patch(prx,
          b'void zt_diag_modules(pid_t pid) {\n#if ZT_DIAG\n',
          b'[[maybe_unused]] static void zt_diag_modules_list(pid_t pid);\n'
          b'/* PS5 Theme Creator edition: the module list needs the ptrace authid. ShellUI\n'
          b'   gets it only while the list is read (a few system calls), never for the start. */\n'
          b'void zt_diag_modules(pid_t pid) {\n'
          b'#if ZT_DIAG\n'
          b'  const uintptr_t prev = set_ucred_to_ptrace();\n'
          b'  zt_diag_modules_list(pid);\n'
          b'  if (prev)\n'
          b'    set_proc_authid(pid, prev);\n'
          b'#else\n'
          b'  (void)pid;\n'
          b'#endif\n'
          b'}\n'
          b'static void zt_diag_modules_list(pid_t pid) {\n'
          b'#if ZT_DIAG\n',
          done=b'static void zt_diag_modules_list(pid_t pid) {')

    upd = os.path.join(src, "shellui", "src", "zt_update.cpp")
    patch(upd,
          b'#if defined(ZHITHEMES) && ZHITHEMES\n\n#include <arpa/inet.h>',
          b'#if 0 /* PS5 Theme Creator edition: self-update compiled out (stub branch below) */\n\n#include <arpa/inet.h>')


if __name__ == "__main__":
    main()
