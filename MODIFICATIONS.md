# Modifications

**PS5 Theme Studio** is a *modified version* of **ZhiThemes by Zhi**
(<https://github.com/itsRealZhi/ZhiThemes>, GPL-3.0 with the additional attribution term in
[NOTICE](NOTICE)). It is **not** the original ZhiThemes and is not endorsed by its author.
ZhiThemes is built on OnionHEN (<https://github.com/aydencharles/onionHEN>, GPL-3.0).

Base: ZhiThemes 0.1.1-alpha. The author attribution "ZhiThemes by Zhi" is kept in the editors' headers and About
pages, the payload start notification, the log headers and the documentation.

Modified by strongt1me, December 2026 (last change: 2026-12-04). The exact changes to the ZhiThemes sources are
the patches in `build/apply_creator_patches.py`, applied to the unchanged ZhiThemes 0.1.1-alpha source. Every
published ELF is built from that source plus this repository; both are available, so the complete corresponding
source of the binary is.

## What was added or changed

**PS5 Theme Studio** (`studio/`, new, by strongt1me)
- A new editor in front of the unchanged `.ztheme` format: simple settings in plain language, live preview of the
  Home, Game page, Settings and Trophies, presets, undo/redo, theme check, command palette, backups.
- Sends themes to a PS5 over the local network (`/api/v1/ps5/*` in the local server).
- A Covers view for the per-game pictures the engine already supports (square, vertical, Steam, background, logo): lists the
  console's games and pictures, adds pictures from the PC (cropper) or SteamGridDB, and writes the choice into the active
  theme with the same `GET`/`POST /theme.js` and `/reload` calls the original editor uses. The payload is unchanged.
- A Home screen view that works through the HTTP interface of Home Hider (Euphoric-Dev, GPL-3.0) on the PS5: hide and show
  tiles, rename them, move them between the Games and Media tabs, change their order and refresh the Home Screen; and the
  live wallpaper of LiveShell (ZiZc3, GPL-3.0), which comes with Home Hider: on/off, choose, upload and delete videos.
  The local server passes `/api/v1/ps5/home*` and `/api/v1/ps5/live*` on to them. No code of either was copied.
- Languages: English, Deutsch, Español, Français, Italiano.
- `studio/data/fields.json` is generated from the engine by `tools/extract_fields.py` (568 fields with ranges,
  defaults and conditions), so the Advanced view covers every field.

**Local server** (`app/server.py`, replaces `theme/editor_mock_server.py`)
- Stores themes on disk in the format the payload uses; `.ztheme` export/import follow `zt_theme_json.cpp` and
  `zt_install.cpp`. Listens on 127.0.0.1 only, checks Host and Origin, limits ZIP entries and sizes.
- Serves the Studio at `/`, the original ZhiThemes editor at `/classic`, and a REST API under `/api/v1`.
- Tests: `tests/test_server.py`, `tests/test_api_v1.py`, `tests/test_covers.py`, `tests/test_home.py` (against
  `tests/homehider_standin.py`), `tests/studio/`.

**Classic editor** (`app/src/editor.src.html`, built into `app/editor.html`)
- Multilingual interface (language layer `app/src/i18n.js`, packs in `lang/`); "Modified version" badge;
  the external Google Fonts request was removed.

**Theme engine** (`app/theme.js`)
- New experimental field `rowMaxMedia` (apps shown in the Media row, 0 = as the PS5). Not tested on a real console.
  Everything else in the engine is unchanged.

**Payload** (`build/build_elf.ps1`, patches in `build/apply_creator_patches.py`)
- Embeds the multilingual classic editor and the engine above.
- Version `0.1.1-alpha+creator`; the start notification, log headers and editor say "modified: PS5 Theme Creator edition".
- The payload's self-update is switched off, so an upstream ELF cannot replace this build.
- Crash fix for loading through a browser-based Payload Manager: the original ShellUI module switched the whole ShellUI
  process to the ptrace authid while it started. When ShellUI was busy in that moment (right after the Payload Manager's
  browser closed), its memory allocator failed (`[PMalloc Error] Failed to commit 80d40009` in the kernel log) and
  ShellUI died with SIGILL in `libScePsm` (seen on PS5 12.00). ShellUI now keeps its own authid; the module looks up
  system modules through the kernel's module list (`kernel_dynlib_handle`) instead. Tested on 12.00 via pldmgr.
- `build_elf.ps1 -Diag` / `build_elf.sh --diag` builds a diagnostic ELF (`release/ZhiThemes-Creator-diag.elf`) with
  extra fsynced log lines; `tools/klog_record.py` records a console's kernel log (klogsrv, port 3232) to a file.
  In that build the module list switches to the ptrace authid only for its own few system calls (the module start
  keeps ShellUI's authid), and its boot line says "authid kept".

Not changed: the `.ztheme` format and the payload sources otherwise.
