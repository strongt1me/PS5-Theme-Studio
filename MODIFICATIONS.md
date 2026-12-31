# Modifications

**PS5 Theme Studio** is a *modified version* of **ZhiThemes by Zhi**
(<https://github.com/itsRealZhi/ZhiThemes>, GPL-3.0 with the additional attribution term in
[NOTICE](NOTICE)). It is **not** the original ZhiThemes and is not endorsed by its author.
ZhiThemes is built on OnionHEN (<https://github.com/aydencharles/onionHEN>, GPL-3.0).

Base: ZhiThemes 0.1.1-alpha. The author attribution "ZhiThemes by Zhi" is kept in the editors' headers and About
pages, the payload start notification, the log headers and the documentation.

Modified by strongt1me, December 2026 (last change: 2026-12-30). The exact changes to the ZhiThemes sources are
the patches in `build/apply_creator_patches.py`, applied to the unchanged ZhiThemes 0.1.1-alpha source. Every
published ELF is built from that source plus this repository; both are available, so the complete corresponding
source of the binary is.

## What was added or changed

**PS5 Theme Studio** (`studio/`, new, by strongt1me)
- A new editor in front of the unchanged `.ztheme` format: simple settings in plain language, live preview of the
  Home, Game page, Settings and Trophies, presets, undo/redo, theme check, command palette, backups.
- Sends themes to a PS5 over the local network (`/api/v1/ps5/*` in the local server). A console running the
  PS5 Theme Studio payload (build 1000 and up) is shown as "PS5 Theme Studio <version>".
- A Covers view for the per-game pictures the engine already supports (square, vertical, Steam, background, logo): lists the
  console's games and pictures, adds pictures from the PC (cropper) or SteamGridDB, and writes the choice into the active
  theme with the same `GET`/`POST /theme.js` and `/reload` calls the original editor uses. The payload is unchanged.
- A Home screen view that works through the HTTP interface of Home Screen Manager (lazyboy6791, GPL-3.0; up to 1.0.9:
  Home Hider by Euphoric-Dev) on the PS5: hide and show
  tiles, rename them, move them between the Games and Media tabs, change their order and refresh the Home Screen; and the
  live wallpaper of LiveShell (ZiZc3, GPL-3.0): on/off through the payload, choose, upload and delete videos through
  LiveShell. The local server passes `/api/v1/ps5/home*`, `/api/v1/ps5/bootsound*` and `/api/v1/ps5/live*` on to them.
  The tab "Start-up sound" of that view (experimental, `studio/js/views/bootsound.js`, `app/studiolib/bootsound.py`)
  replaces the PS5's power-on or wake-up sound by a WAV or MP3 and restores the original, through the part the Studio
  added to Home Screen Manager (see below). A video that was just
  uploaded gets the still LiveShell keeps for each clip (`POST /thumb`) from the file on the PC (`studio/js/still.js`).
- Home Screen Manager and LiveShell come with the PS5 payload (patch 11 of `build/apply_creator_patches.py`,
  `build/homescreen_bundle.py`). Home Screen Manager 2.5 (lazyboy6791, GPL-3.0, the successor of Home Hider) is built
  from its pinned commit (`39e92fdb28aa`) with the changes that `STUDIO-CHANGES.md` in its source names; the result is
  checked against its SHA-256. Seven of its ten built-in fonts, whose files state no free license, are left out
  (2026-12-25). Two fixes that its release 2.5 does not have yet are put in (2026-12-28, `build/homescreen_patches/`): its
  pull request 24 gives the threads that put custom backgrounds back and that make a folder a big stack (the console's
  default of 64 KB was too small there and could end Home Screen Manager), and its pull request 29 closes the folder page
  after a game was started from it and goes to the home screen when a folder is left with circle (one opened from the Game
  Library left an empty screen). Four parts are the Studio's own, two of 2026-12-28. The first (`studio-boot-sound.patch`, experimental): the
  start-up sounds. `src/sysboot.c` replaces the sound of switching on (`sfx_coldboot.at9`) or of coming back from rest mode
  (`sfx_warmboot.at9`) in `/system_ex/vsh_asset/` by a WAV or MP3 of your own, the way Home Screen Manager replaces its home
  screen music, and puts the console's own file back byte for byte; nothing is written before a checked copy of that file is
  on the console, and the new file has the header, length and size of the console's own. The second (`studio-quiet-start.patch`): when the payload starts Home Screen Manager, its menu stays closed for that one start, whatever its settings say (the payload leaves `studio_start.txt` in the data folder just before).
  A third one (2026-12-30, `studio-shell-library.patch`): pull request 29 linked the console's `libSceShellUIUtil.sprx`, and a
  payload that links a library the console does not give it is not started at all; now the library is looked up at the start,
  and without it a folder closes as in the original 2.5 (after a game was started its window stays until circle is pressed).
  A fourth one (2026-12-30, `studio-own-page-only.patch`): twelve paths that change something (profile pictures, where the
  system tiles open, offline activation, fake sign-in) could be used by a web page open in any browser in the same network;
  now they need a POST from Home Screen Manager's own page or from a program that is no browser, as every other change does.
  A patch that does not fit the source line by line stops the build. The source ZIP also leaves out what is not part of the program: the font collection of its repository (more than
  100 fonts to download, those seven among them) and the pictures of its README. The block of script that translated the
  menu of 2.4 in 1.0.10 (`build/homescreen_i18n/`) is gone: 2.5 speaks seven languages itself, takes the PS5's system
  language and shows its messages on the PS5 in it too.
  LiveShell 1.7.0 (ZiZc3, GPL-3.0) is built the same way from its published source (commit `0cf248ea5a4d`), unchanged,
  in a copy of the original ZhiThemes source tree (it uses the OnionHEN libraries of that tree), and checked against its
  SHA-256. The list of the firmware versions a program runs on comes from the SDK it was built with: the ready-made
  `liveshell.elf` 1.5.2 of payload 1.0.10 knows none after 13.60, the one built here knows the same as the payload.
  "Discover" of the ready-made LiveShell is not in the published source and therefore missing.
  Both are embedded in the payload. After the theme is in, the payload hands Home Screen Manager to the ELF loader on
  port 9021, unless it is running already (its status on port 9797 names its ELF) or *Options > PS5 Theme Studio >
  Tools* turned it off (`ZhiThemes/homehider_off`, the name from when it was Home Hider). When another app holds port
  9797, Home Screen Manager is not started (a starting one asks whatever holds its port to quit) and the PS5 says so.
  A Home Hider that still runs on port 8090 (its status names its ELF) is asked to quit first, so that two programs do
  not change the Home Screen at once; another app on that port is left alone.
  When there are no settings yet, the payload writes `open_browser=2` to `settings.txt` in `/data/homescreenmanager`
  (or in `/data/homehider`, while only that folder is there: Home Screen Manager moves it at its first start), quiet on
  the first start after a boot; existing settings are never changed.
  LiveShell is handed to the ELF loader while the live wallpaper is on (`ZhiThemes/liveshell_on`) and nothing listens
  on its port 9050; a live wallpaper that was on in Home Hider (`live=1` in its settings) is taken over once. The
  payload's web server gets `GET /live` and `POST /live/power?on=0|1` for the Studio. Turned off, only the video is
  taken away (LiveShell's `/api/off`): LiveShell keeps running without a video until the PS5 restarts, and the home
  screen is not restarted (its `/api/shutdown` ends SceShellUI, about 20 s of black screen). Turned on, a LiveShell
  that runs shows the video again (`/api/on`). The payload's own program asks LiveShell, not the module in the home
  screen (the marks `ZhiThemes/liveshell_show` and `liveshell_hide`, looked at every half second), and it waits for
  the answer. Before LiveShell is started by the switch, `enabled=0` in its `config.txt` is set to `enabled=1`.
  The Tools menu gets *Home Screen Manager: <address>* (its menu in the PS5 browser), *start now*, the on/off item and
  *Live wallpaper (LiveShell)* on/off. The source of both is attached to every release.
- "Music & sound" in the simple view: the engine's existing Home music and video sound fields. The music is made
  into an MP4 with AAC sound in the browser before the upload, because the PS5 plays the Home music only in that
  form. This is the classic editor's conversion (`musicMp4`, `mp4ProgressiveAll`), ported to `studio/js/music.js`.
  There is also a Listen button.
- A Gallery view for themes from the public list of PS5 Theme Studio's gallery repository
  (`strongt1me/PS5-Theme-Studio-Gallery`, `index.json`):
  - The local server (`/api/v1/gallery*`) reads only that address and only the paths the list names.
  - It loads a theme only when the file has the size and SHA-256 the list gives, and then imports it like a
    `.ztheme` from the PC.
  - `gallery.json` in the data folder remembers which gallery theme is in the library.
  - `gallery-template/` is the starting content for that repository: README, an empty list, and
    `tools/add_theme.py`, which writes an entry.
  - Tests: `tests/test_gallery.py`.
- Covers: a note that the list holds every installed title, homebrew apps too (the payload's `/games` already
  did). Each format also gets a "Download template" button: an empty picture in the format's size with the safe
  area marked, drawn in the browser.
- Languages: English, Deutsch, Español, Français, Italiano.
- Every accent colour stays readable, dark and light: `studio/js/accent.js` sets the accent's lightness and the text
  colour of its buttons per hue (tests: `tests/studio/accent.test.mjs`). UI check: `tools/studio_audit.mjs`.
- Display fixes found by that check and by looking at every view (dark and light, 1600, 1100 and 640 pixels wide):
  the logo in Settings > About has its size again (it filled the dialog), a library search without a match says so
  (with a button that clears it), buttons and choices ("Normal | Bold | Italic | Bold italic") in a narrow side
  panel wrap instead of being cut off, and in a narrow window the closed settings panel no longer covers part of
  the side rail (closed, it is out of the Tab order too).
- `studio/data/fields.json` is generated from the engine by `tools/extract_fields.py` (568 fields with ranges,
  defaults and conditions), so the Advanced view covers every field.

**Local server** (`app/server.py`, replaces `theme/editor_mock_server.py`)
- Stores themes on disk in the format the payload uses; `.ztheme` export/import follow `zt_theme_json.cpp` and
  `zt_install.cpp`. Listens on 127.0.0.1 only, checks Host and Origin, limits ZIP entries and sizes.
- Serves the Studio at `/`, the original ZhiThemes editor at `/classic`, and a REST API under `/api/v1`.
- An import, a restore or a rename happens whole or not at all: a theme is put together beside the others and takes its
  place when it is complete. Each theme has a revision (`rev`); a save that names an older one is refused (409 `changed`), so
  two windows do not overwrite each other. Files left out of an import (`left`), themes that cannot go into a backup
  (`GET /api/v1/backup?check=1`) and those a restore could not bring back (`failed`, `incomplete`) are named.
- Tests: `tests/test_server.py`, `tests/test_api_v1.py`, `tests/test_robust.py`, `tests/test_covers.py`, `tests/test_gallery.py`,
  `tests/test_home.py` (against `tests/homescreen_standin.py`), `tests/studio/`; step by step in a browser: `tools/studio_flows.mjs`.

**Classic editor** (`app/src/editor.src.html`, built into `app/editor.html`)
- Multilingual interface (language layer `app/src/i18n.js`, packs in `lang/`); "Modified version" badge;
  the external Google Fonts request was removed, and pictures, videos and fonts are loaded only from the editor's own
  server (Content-Security-Policy): a "colour" with `url(...)` in someone else's theme cannot call another web site.
- "Report a problem" points to PS5 Theme Studio's issues (`strongt1me/PS5-Theme-Studio`), not ZhiThemes', and
  the report file is called `PS5-Theme-Studio-report-<time>.txt`. The links to the original project stay.
- Back, view by view: each view (tab, Info page, Home / Settings / Trophies of the Screen tab, the element picked
  there) is one step, so the browser's Back button goes back to the start view. In the PS5 browser the O button
  (it arrives as the Escape key) does the same: open windows and menus close first, and on the start view it shows
  "Close the browser?". Only O held down (about one second) closes the browser, through the payload's
  `POST /browser/close` (below), as in PS5 Cooling & System Center. Tests: `tools/navtest.mjs`.
- Readability: the grey secondary texts (a tab's second line, field counts, hints) are lighter, with a contrast of at
  least 4.5:1, the language menu opens inside the window when the PS5 browser is zoomed in, the buttons under the
  theme list wrap at the narrowest zoom, and the status line shows its whole message as a tooltip. The theme's
  name in the top bar is always shown whole: short of room, the status line gets narrower first, then the name's
  letters get smaller, then Install, Download and Reset move to the ⋯ menu; only a name too long even then ends
  in "…". Checked by `tools/ui_audit.mjs` in every language and zoom size.

**Theme engine** (`app/theme.js`)
- New experimental field `rowMaxMedia` (apps shown in the Media row, 0 = as the PS5). Tried on a real PS5 (firmware 12.00) with 5 apps, and with 30, where the row went on past the usual 12.
- The Options menu entry on the PS5 is called "PS5 Theme Studio" (was "ZhiThemes"); so are the texts "not answering",
  "PS5 default (... off)" and "safe mode" in every language, and the About item says "PS5 Theme Studio <version>"
  and opens PS5 Theme Studio's GitHub page in the PS5 browser (the original showed a QR code of ZhiThemes'
  page there). "Support ZhiThemes" (the ko-fi.com/zhi QR code) stays Zhi's.
- Tools > Editor opens the editor in the PS5 browser (the original only showed its address).
- New experimental field `sysIcons`: pictures of the theme in place of the PS5's own system icons (up to 40). In the
  Control Center (`rnps-control-center`, NPXS40003) and its cards (`rnps-action-cards`, NPXS40036) the engine does this
  and nothing else, and only for a theme that has such pictures; the payload loads both again when they change
  (`homeui_js_inject.cpp`, `mono_runtime.cpp`). Tried on firmware 12.00 and 13.60.

Everything else in the engine is unchanged.

**Payload** (`build/build_elf.ps1`, patches in `build/apply_creator_patches.py`)
- Embeds the multilingual classic editor and the engine above.
- Version and build are PS5 Theme Studio's own (`build/studio_release.py`), based on ZhiThemes 0.1.1-alpha; the
  log headers say "ZhiThemes (modified: PS5 Theme Studio, based on ZhiThemes 0.1.1-alpha) <version> ... by Zhi".
- The start notification says "Welcome to PS5 Theme Studio!" and "Based on ZhiThemes by Zhi 0.1.1-alpha (modified
  version).", in the PS5's system language (German, Italian, Spanish, French; English for any other language).
  The attribution "ZhiThemes by Zhi" and the note that the version is modified stay in every language.
- Every other PS5 notification of the payload and the ShellUI module (installing, tools, errors, safe mode) is shown
  in the same languages and names the product "PS5 Theme Studio". The texts are a table in
  `build/creator_notify_texts.py`, written into the build as `zt_notify_i18n.hpp`; the payload's `notify()` and the
  module's `tell()`/`menu_tell()` translate each message by that table, and a message it does not know is shown
  unchanged. They name the menu "Options > PS5 Theme Studio"; the folders `/data/ZhiThemes` and `ZhiThemes/no_theme`
  keep their names. Tests: `tests/test_notify_texts.py`.
- The payload's self-update (Options > PS5 Theme Studio > Updates, the editor's update button) asks PS5 Theme Studio's
  repository (`strongt1me/PS5-Theme-Studio`), not ZhiThemes': its `update/latest.json`, signed with PS5 Theme
  Studio's own Ed25519 key (public half in `build/update_public_key.txt`) over a signed text of its own, and the ELF
  from its releases. An update signed for ZhiThemes is refused, and the payload never installs a build below 1000, so
  an upstream ELF cannot replace this build. Updates are written to the payload manager as
  `PS5-Theme-Studio-<version>.elf`. With several payload manager entries the update replaces PS5 Theme Studio's
  own (`PS5-Theme-Studio-*`, then `ZhiThemes-Creator*`) and an upstream ZhiThemes entry only when there is no
  other. `tools/make_update.py` makes and signs `update/latest.json` and refuses an ELF of another build or key
  (tests: `tests/test_make_update.py`).
- The published ELF carries no paths of the build machine: no RUNPATH, and the file names in log lines are
  relative (`build_elf.sh`, which also checks this after every build).
- Crash fix for loading through a browser-based Payload Manager: the original ShellUI module switched the whole ShellUI
  process to the ptrace authid while it started. When ShellUI was busy in that moment (right after the Payload Manager's
  browser closed), its memory allocator failed (`[PMalloc Error] Failed to commit 80d40009` in the kernel log) and
  ShellUI died with SIGILL in `libScePsm` (seen on PS5 12.00). ShellUI now keeps its own authid; the module looks up
  system modules through the kernel's module list (`kernel_dynlib_handle`) instead. Tested on 12.00 via pldmgr.
- Another HEN loaded *after* PS5 Theme Studio (OnionHEN, AniketosHEN, etaHEN, Yoncore, kylin-core, wmdw-jwm,
  CheatRunner): the original only refuses to start when one is already running. OnionHEN does not know ZhiThemes and
  puts its own module into ShellUI next to it, and two modules in one ShellUI crash it. The payload's watcher now
  reads the process list every 250 ms; when a process starts it runs the original's check for 3 s. OnionHEN starts
  its helpers (`onion_util`, then kstuff, then `onion_daemon`) seconds before its module goes in, so PS5 Theme
  Studio's module leaves ShellUI first (hooks out), the watcher stops and a notification says why. Restart the PS5
  to use the themes again.
- The Options menu opens the PS5 web browser (Tools > Editor, About): the ShellUI module looks up
  `sceSystemServiceLaunchWebBrowser` with its other system calls and calls it in a thread of its own. If the
  browser does not open, a notification gives the address to open on a PC or phone.
- `POST /browser/close` in the module's web server (patch 12): the editor asks for it when O is held down in the PS5
  browser. The page cannot close the browser itself, so the module brings the Home to the front as the PS button
  does (`pshomeui:navigateToHome`, `sceShellUIUtilLaunchByUri` in a thread of its own), and the browser closes on
  the way. Only the console's own browser may ask (the peer is the console's address or 127.0.0.1), and only the
  editor's page (a request whose Origin is another site is refused).
- The module's web server no longer lets other web sites change anything (patch 13). The original took every request
  from any page open in any browser on the network: a site visited on the PC could delete or overwrite themes or
  `theme.js` on the console without being able to read the answer (CSRF; tried on a PS5). Browsers send an Origin
  header with every POST, so a request that is not a GET is taken only without one (the Studio and other tools on
  the PC send none) or from the editor's own page (Origin `http://<Host>`), and only when Host is an IPv4 address or a
  name that only the network at home can have (without a dot, or below `.local`, `.lan`, `.home`, `.internal`,
  `.home.arpa` or `.fritz.box`), not a name a site could point at the console (DNS rebinding). Refused requests are
  logged.
- A second try when the module does not go into ShellUI (patch 14). The original gave up: at the start the payload
  ended, and after a ShellUI restart the theme stayed away until the next one. The payload now waits 3 s (10 s when
  the module was already being started) and tries once more, only into the same ShellUI and only when nothing of the
  first try runs there (no first line of the module in the log, no answer on port 4444). The log names the step that
  failed and its errno. The injector's own notification ("ELF failed to inject!") is gone; "injection failed" comes
  after the second try, now after a ShellUI restart too. Tests: `tests/test_inject_retry.py` compiles the function and
  runs it through every case; `tests/test_creator_patches.py` runs the patcher on the ZhiThemes source twice.
- The module goes in front of LiveShell's hook (patch 16). LiveShell and this module both hook `Application.Update`
  (every frame) and `ImageBox.LoadAsync` (own avatar). The original leaves a function alone that is hooked already, so
  a new payload sent while LiveShell ran got no frame calls: themes were stored, but the Home did not load again until
  the PS5 was restarted. Now only the address in the other side's jump is changed (one locked step), and its function is
  called after ours, the way LiveShell does it with ours; leaving puts the address back. Not while an older theme module
  is still in. Test: `tests/test_shared_hook.py` runs it on real machine code.
- The payload ends an earlier start of itself and nothing else (patch 15). The original ended whatever program had the
  process number in `watcher.pid`. That file outlives a restart of the PS5, and the numbers are given out again: on a
  PS5 with firmware 13.60 it was the ELF loader's, so Home Screen Manager could not be started. Now the program must
  have the payload's own name and must have been running already when the file was written. Test:
  `tests/test_watcher_pid.py`.
- The list of the PS5's fonts is made by one thread at a time (patch 17). The original filled it without a lock; two apps
  of ShellUI that started at the same moment could crash it.
- A busy module is not taken for a missing one (patch 18). The module's server answers one request after the other. During
  a long one (a video being uploaded) it said nothing for longer than the 3 s the original waited, and a second module went
  in next to it. Now only a refused connection means that none is there, and only when none put in before is still
  starting. A busy one is waited for as long as it takes, on one connection; the payload says so once and then looks
  again at everything it had looked at before (the browser, ShellUI, another HEN); a ShellUI that is restarting is waited
  for (up to 2 min). It stops waiting when another HEN or a newer payload was loaded, and a payload that is not the newest
  one any more puts no module in. The answer to `POST /quit` is waited for as well, because it comes after the wallpaper video
  and running downloads have ended; the original then named an old OnionHEN theme, and no theme showed until a restart.
  The hooks go out at once; an install that runs in the module ends before the module answers. The payload also survives a connection the other side
  has closed (patch 22, SIGPIPE).
- The look for another HEN is repeated right before the module goes in (patch 19): waiting for the PS5 browser to close has
  no time limit, and one can be loaded in the meantime. Tests for the three: `tests/test_takeover.py`.
- A theme is installed beside the others and takes its place when all of its files are written (patch 20). The original
  emptied the old theme first: with no space left on the PS5 its pictures were gone, the new ones cut, and it still said
  that all was well. Now the old theme stays as it was, and the reason is given, also when the pack cannot be read to its
  end (damaged, or the USB stick was taken out). The checksums in the pack are compared for that; the original took wrong
  bytes as long as it could unpack them. Files of the user in the theme's folder
  move to the new one. What an interrupted install left behind is put back or cleaned up at the next start (only folders
  called `.zt-new-<theme>` and `.zt-old-<theme>`). A setting saved in the same moment waits for it. `active_theme.txt` is written only when it changes, and into a second
  file first (patch 21): with the PS5 switched off in that moment it was empty, and the next start showed *Default*. A
  folder picture that was cut short that way is made again.
- Animated tiles, game backgrounds and system fonts of any size are sent whole (patch 23); the original cut them at 24 MB.
  Tests for these: `tests/test_module_code.py` compiles the changed files of the module itself and runs them on the PC.
- `build_elf.ps1 -Diag` / `build_elf.sh --diag` builds a diagnostic ELF (`release/ZhiThemes-Creator-diag.elf`) with
  extra fsynced log lines; `tools/klog_record.py` records a console's kernel log (klogsrv, port 3232) to a file.
  In that build the module list switches to the ptrace authid only for its own few system calls (the module start
  keeps ShellUI's authid), and its boot line says "authid kept".

Not changed: the `.ztheme` format and the payload sources otherwise.
