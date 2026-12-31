# PS5 Theme Studio

<p>
  <a href="README.md"><img alt="English" src="https://img.shields.io/badge/English-0070D1?style=for-the-badge"></a>
  <a href="README.de.md"><img alt="Deutsch" src="https://img.shields.io/badge/Deutsch-lesen-30363d?style=for-the-badge"></a>
  <a href="CHANGELOG.md"><img alt="Changelog" src="https://img.shields.io/badge/Changelog-30363d?style=for-the-badge"></a>
</p>

A friendly studio for **PS5 custom themes**. Design your home screen with a live preview and send it to your console in one click.

<p>
  <a href="#firmware"><img alt="PS5 firmware 1.00 – 14.42" src="https://img.shields.io/badge/PS5%20firmware-1.00%20%E2%80%93%2014.42-0070D1?logo=playstation&amp;logoColor=white"></a>
  <a href="https://github.com/strongt1me/PS5-Theme-Studio/releases/latest"><img alt="Version 1.0.15" src="https://img.shields.io/badge/version-1.0.15-2ea44f"></a>
  <a href="LICENSE"><img alt="License GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-blue"></a>
  <img alt="Languages: EN, DE, ES, FR, IT" src="https://img.shields.io/badge/languages-EN%20%C2%B7%20DE%20%C2%B7%20ES%20%C2%B7%20FR%20%C2%B7%20IT-555">
  <img alt="Windows" src="https://img.shields.io/badge/PC-Windows%20%C2%B7%20Python%20included-555">
</p>

by **strongt1me** · English · [Deutsch](README.de.md) · UI languages: English, Deutsch, Español, Français, Italiano

> This project is a modified version of [ZhiThemes](https://github.com/itsRealZhi/ZhiThemes) by Zhi (GPL-3.0). The theme engine, the payload and the `.ztheme` format are Zhi's work and are built on [OnionHEN](https://github.com/aydencharles/onionHEN). The Studio adds a new editor in front of them. It is **not** the original ZhiThemes. See [Credits](#credits-and-license).

![The editor: settings on the left, the live preview of the PS5 home screen on the right](docs/screenshots/en/editor-home.webp)

## A look inside

| | |
| :---: | :---: |
| ![Library with your themes and presets](docs/screenshots/en/library.webp) | ![Tiles and the game page](docs/screenshots/en/editor-hub.webp) |
| **Your themes** – start from a preset or import a `.ztheme` | **Tiles** – shape, size and count, previewed on the game page |
| ![Background settings with the Settings screen](docs/screenshots/en/editor-settings.webp) | ![The Trophies screen](docs/screenshots/en/editor-trophies.webp) |
| **Background** – wallpaper, darkening, particles; here on the Settings screen | **Trophies** – every screen the theme changes, in the preview |
| ![Music and sound](docs/screenshots/en/editor-music.webp) | |
| **Music & sound** – your own Home music, made into the MP4 the PS5 plays | |

Download: [latest release](https://github.com/strongt1me/PS5-Theme-Studio/releases/latest) (the Studio as a ZIP and the PS5 payload).

## What it does

- **Live preview** of the real PS5 home screen: tiles, focus frame, tabs, clock, game page, Settings and Trophies. Click an element to edit it. Hold `V` to compare with the stock look.
- **Simple by default.** About 100 settings in seven plain areas (Style, Background, Tiles, Top bar, Text, Effects, Screens) plus *Declutter*. One accent colour and one roundness slider restyle everything at once.
- **Tiles per area.** Show up to 20 games in the Games row (and, experimentally, up to 30 apps in the Media row) so you never need to open the Library.
- **Quick-access tabs:** recently played, favourites and never played, next to Games and Media.
- **Presets** to start from: Clean, Neon, Retro, Minimal, Library, Offline console, OLED Black, High contrast and one for each season.
- **Wallpapers** from images (with a cropper to 1920 × 1080) or MP4 video. Colours can be picked from your wallpaper.
- **Covers per game.** Choose the square, vertical, Steam, background and logo picture of every game: add your own (with a cropper) or search SteamGridDB, see which one the Home Screen uses, and apply it to the console.
- **Home screen tiles and live wallpaper** (Home Screen Manager and LiveShell come with the PS5 payload): hide, rename and sort tiles, move them between the Games and Media tabs, and play an MP4 behind the Home Screen with LiveShell.
- **Music & sound:** your own Home music from MP3, M4A, AAC, WAV, OGG or MP4. The Studio makes it into the MP4 with AAC sound that the PS5 plays, and you can listen to it first.
- **System icons and fonts:** replace the PS5's own icons by your pictures (experimental, up to 40 per theme) and choose from 24 freely licensed fonts, or use your own.
- **Start-up sound (experimental):** replace the sound the PS5 makes when it is switched on or wakes from rest mode. The original is saved first and can be put back at any time.
- **Gallery:** load themes from the community gallery. Every file is checked against the gallery list before it is loaded. *Submit your own theme* packs one of yours, with a picture and the details, for the [gallery repository](https://github.com/strongt1me/PS5-Theme-Studio-Gallery).
- **Send to PS5** over your network. The Studio finds your console, checks the theme and installs it.
- **Everything is safe to try:** undo/redo with history, autosave, a theme check before sending, one-click reset per setting, backups.
- **Advanced** keeps all 560+ fields of the theme engine searchable, so nothing is lost. The original ZhiThemes editor stays available at `/classic`.
- **Command palette** (`Ctrl K`) jumps to any command or setting.

## Quick start

1. Unzip the whole ZIP of the release (right-click, *Extract All*).
2. Double-click **`Start-Studio.bat`**. The Studio opens in its own window (`http://127.0.0.1:4444`); keep the black window open while you use it. The PS5 does not have to be on for this.

Nothing to install on Windows (64-bit): the release ZIP brings its own Python (python.org's embeddable package, in the folder `python`). Without it, for example in a `git clone` or on Linux/macOS, the Studio needs Python 3.8 or newer (standard library only): `python3 app/server.py --open`.
3. Create a theme, pick a preset, adjust, done. Your themes live in `data/`.
4. Export a `.ztheme`, or press **Send to PS5**.

**Check a download (optional):** put `SHA256SUMS.txt`, `SHA256SUMS.txt.sig` and the files you downloaded in one folder and run `python tools/verify_release.py <folder>` from this repository. It checks that the list is signed with the key the consoles check updates with (`build/update_public_key.txt`) and that every file matches it. By hand: `openssl pkeyutl -verify -pubin -inkey build/update_public_key.pem -rawin -in SHA256SUMS.txt -sigfile SHA256SUMS.txt.sig` (from version 1.0.9 on).

**Guides:** every release comes with a quick start guide, a user manual and an FAQ, as PDF and HTML in every language of the Studio (English, German, Spanish, French, Italian) ([latest release](https://github.com/strongt1me/PS5-Theme-Studio/releases/latest)).

### Sending to your PS5

Your PS5 needs a jailbreak that runs ELF payloads and the PS5 Theme Studio payload (or the original ZhiThemes payload) running. Then:

1. *Settings > PS5 connection*: enter the console's IP address, or use **Search network**.
2. **Send to PS5** in the editor. The theme is installed and activated.

**Not together with other HENs:** etaHEN, OnionHEN, AniketosHEN (and Yoncore, kylin-core, wmdw-jwm, CheatRunner) also load into the Home, and two of them there crash it. If one is running, the payload does not start. If one is loaded later, PS5 Theme Studio turns itself off before the other one loads into the Home. Restart the PS5 to use the themes again. Use kstuff and an ELF loader only.

When the payload starts, the PS5 shows "Welcome to PS5 Theme Studio!" with the console's address. This and every other notification on the PS5 (installing, tools, errors) are in the PS5's system language (German, Italian, Spanish, French, otherwise English).

Without a connection, copy the exported `.ztheme` to a USB drive (`ZhiThemes/Themes/`) and install it from *Options > PS5 Theme Studio*. The Studio only talks to addresses on your own network.

### Firmware

| Firmware | Status |
| --- | --- |
| **1.00 – 14.42** | Supported: the payload is made for every firmware on which a jailbreak runs ELF payloads. |
| 12.00 | Tested with PS5 Theme Studio. |
| 13.60 | Tested with PS5 Theme Studio: sending a theme, fonts, system icons, Home Screen Manager, start-up sounds and the live wallpaper. |
| 9.60 | ZhiThemes was made on this version. |
| 4.03 – 7.00 | Testers of ZhiThemes: the theme shows, but parts of the older Home do not follow it yet. |

Other firmware versions have not been tested yet. Reports are welcome in the [issues](https://github.com/strongt1me/PS5-Theme-Studio/issues).

### Covers

With the console connected, open **Covers** in the header:

1. Pick a game, then a format (Square, Vertical, Steam, Background, Logo).
2. Choose a picture, or add one with **Add picture** (or drag a file onto the panel). Pictures from your PC go through a cropper and are saved as PNG; **SteamGridDB** searches for artwork.
3. Press **Apply to PS5**. The choice is written into the active theme on the console and the Home Screen reloads.

Pictures live on the console (`customtile/` and `custombg/`), not inside a `.ztheme`, and every new picture gets a new number so the Home Screen never shows an old copy. The switches *Custom tiles*, *Backgrounds* and *Logos* turn the feature on. SteamGridDB needs your own free API key (steamgriddb.com, Preferences, API); it is kept on this PC only, never in a theme or backup.

### Home screen and live wallpaper

This page works through [Home Screen Manager](https://github.com/lazyboy6791/PS5HomeScreenManager) by lazyboy6791 on the PS5 (port 9797), the successor of [Home Hider](https://github.com/Euphoric-Dev/HomeHider) by Euphoric-Dev. **The PS5 Theme Studio payload brings it along:** once the theme is loaded, the payload starts Home Screen Manager too, unless it is running already. Nothing else to load. If another app already uses port 9797, Home Screen Manager is not started and the PS5 says so. If you load Home Screen Manager yourself (for example from an autoload list), turn its start off under *Tools*, so it is not started twice. On the PS5, *Options > PS5 Theme Studio > Tools* opens Home Screen Manager's own menu in the PS5 browser, switches the start on or off and switches the live wallpaper on or off. When the payload starts Home Screen Manager, its menu does not open by itself; settings you made stay as they are.

Coming from Home Hider (PS5 Theme Studio up to 1.0.9): at its first start Home Screen Manager takes over Home Hider's data (hidden tiles, names, order, settings). A Home Hider that still runs is asked by the payload to quit first; take it out of your autoload list. Port 8090 is free afterwards, and another app there is left alone. The Home Screen Manager in the payload is built by PS5 Theme Studio from its source and offers three system fonts (Black Ops One, Shojumaru, Firecat), the ones with a free license; your own fonts can be added in its menu. Its menu and its messages come in English, German, Spanish, French, Italian, Portuguese and Turkish: it takes the PS5's system language, and a list at its top right chooses another one. Open **Home screen** in the Studio's header:

- **Tiles:** hide or show a tile, rename it (leave the name empty for the original one), move it to the Games or Media tab, or press **Change order** and drag the tiles (or use the arrows, or `Alt` + `↑`/`↓`). **Automatic order** lets the PS5 sort by last use again. Every change is saved on the console at once; **Refresh home screen** shows new names. Hidden or moved tiles change after you open and close a game, or restart the PS5.
- **Live wallpaper:** switch it on, pick a video with **Use**, add MP4 files (H.264 or HEVC, up to 4K and 8 GB) with **Add MP4** or by dropping them on the page, or delete videos stored on the console. Videos in a `liveshell` folder on a USB drive show up too. The live wallpaper is [LiveShell](https://github.com/ZiZc3/LiveShell) 1.7.0, which comes with the PS5 Theme Studio payload and is started by it while the live wallpaper is on; it is separate from a theme's own video wallpaper.

The Studio on the PC only calls Home Screen Manager's and LiveShell's own HTTP interfaces, and the payload's for the live wallpaper's switch. The PS5 payload carries Home Screen Manager 2.5 (built from its source with only the freely licensed fonts, with two fixes its 2.5 does not have yet and with the Studio's own parts for the start-up sound, for a start without its menu and against changes by other web sites) and LiveShell 1.7.0 (built from its unchanged source, so that it knows the same firmware as the payload; "Discover", the online list of the ready-made LiveShell, is not in the published source and therefore missing), both GPL-3.0, and hands them to the PS5's ELF loader; their source is attached to every release (`HomeScreenManager-2.5-studio.source.zip`). If Home Screen Manager is not running, the page says so and links to it.

## For developers

```
studio/      the Studio (static ES modules, no build step)
  js/          app, views, ui kit, preview renderer, schema, presets, health check
  i18n/        UI texts per language
  data/        fields.json: metadata of every theme field (generated)
app/         server.py (local server + REST API; its parts are in studiolib/), theme.js (engine), classic editor
lang/        language packs of the classic editor
tools/       release.py (a release, step by step), extract_fields.py, build_editor.py, language tools, tests helpers
build/       build_elf.ps1 / .sh: builds the PS5 payload (WSL + ps5-payload-sdk)
tests/       python -I -m unittest discover -s tests
docs/manual/ the user guides (quick start, manual, FAQ) in de/, en/, es/, fr/, it/, screenshots in img/
```

- Translations, bug reports and pull requests: see [CONTRIBUTING.md](CONTRIBUTING.md). GitHub runs the tests and checks that need no console (`.github/workflows/checks.yml`) on every push and pull request, and the UI checks below once a week (`ui-audit.yml`; also by hand under Actions).
- The server listens on `127.0.0.1` only and checks Host and Origin headers. The REST API is under `/api/v1`.
- `python -I -X utf8 tools/extract_fields.py` regenerates `studio/data/fields.json` from the engine.
- Texts: `studio/i18n/<code>.json`; check with `python -I -X utf8 tools/check_studio_i18n.py`.
- UI checks (they start their own servers and Edge headless, and ask no console or web site):
  - `node tools/ui_audit.mjs` opens every view of the classic editor in every language at the PS5 browser's zoom sizes;
  - `node tools/studio_audit.mjs` opens every view and dialog of the Studio in every language, dark and light, at
    several window sizes (with stand-ins for the console, Home Screen Manager and the gallery).
  - Both report texts left in English, cut-off or covered texts, menus past the window's edge, text with too little
    contrast (WCAG AA, `tools/page_checks.mjs`) and JavaScript errors, the Studio's also controls that a screen reader or
    the keyboard cannot use (`tools/access_checks.mjs`); `--shots <folder>` keeps a picture of each view.
  - `node tools/studio_flows.mjs` goes through steps that no picture shows: the same theme in two windows, a save that
    fails, an upload that outlives its theme, undo while a slider has the focus, a theme with hostile values.
  - `node tools/navtest.mjs` checks Back and the PS5's O button in the classic editor (steps back, "Close the
    browser?", O held to close).
- Home screen view: the server passes `/api/v1/ps5/home*`, `/api/v1/ps5/bootsound*` and `/api/v1/ps5/live*` on to Home Screen Manager (`--hsm-port`, default 9797), LiveShell (`--live-port`, default 9050) and the payload's `/live` (`--live-ctl-port`, default: the PS5's saved port). `tests/homescreen_standin.py --hh-port 9797 --live-port 9050 --ctl-port 4445` stands in for all three when you have no console.
- Building the payload: `build/build_elf.ps1` runs `build/build_elf.sh` in WSL2 (distro `Ubuntu-26.04` by default, `-Distro` to change it). It needs:
  - clang 18 plus an LLVM 19 to 22 install (for `llvm-nm` / `llvm-ar`), cmake, ninja, rsync, dos2unix, binutils, `rev` (bsdextrautils), `rsvg-convert` (librsvg2-bin) and python3-pyelftools;
  - the ps5-payload-sdk 0.52 of [EchoStretch/sdk](https://github.com/EchoStretch/sdk/releases/tag/v0.52) (the official [ps5-payload-sdk](https://github.com/ps5-payload-dev/sdk) 0.50 plus the firmwares 14.23 and 14.40 in its list) with the curl/openssl/zlib libraries of PacBrew 0.41.1, and the start code of the official SDK at dfcd88c (firmware 14.42 and three fixes): `build/make_sdk.sh --sdk <SDK> --source <source of ps5-payload-dev/sdk at dfcd88c>` puts it in (needs clang-22 and lld-22). `.github/workflows/rebuild.yml` names the exact files the releases are built with;
  - the unchanged ZhiThemes 0.1.1-alpha sources in `upstream/ZhiThemes-0.1.1-alpha/` (with `src/source/` and `theme/`).

  Machine-specific paths go into `build/local.env` (`PS5_PAYLOAD_SDK`, `ZT_UPSTREAM`, `ZT_WORK`, `ZT_LLVM`); a value set in the environment wins over it, and `-Sdk` / `-Work` win over both. Options: `-Clean` (empty build folder), `-Diag` (diagnostic ELF with extra log lines), `-Baseline` (the unmodified upstream, for comparison). Before it builds, it checks the SDK (and names complete SDKs elsewhere on the machine when one lacks something) and that the build folder belongs to you.
- Reproducible: the build time in the ELF is `BUILD_EPOCH` of `build/studio_release.py` (`-Epoch` for another), not the clock, so the same source gives the same ELF, byte for byte. Building a release tag again gives the published payload (from 1.0.9 on); GitHub checks this for every new release with public parts only (`.github/workflows/rebuild.yml`: the SDK 0.52 with the firmware 14.42 and the libraries of PacBrew 0.41.1, ZhiThemes 0.1.1-alpha, Home Screen Manager 2.5, LiveShell 1.7.0, clang 18 of Ubuntu 26.04, each pinned). The changes to the ZhiThemes sources are the patches in `build/apply_creator_patches.py`. The payload embeds the classic editor; the Studio runs on your PC.
- The payload can be started from the PC (elfldr, port 9021) or from a browser-based payload manager. When a browser was open, the original module crashed ShellUI on PS5 12.00 right after the manager closed; this edition fixes that (see [MODIFICATIONS.md](MODIFICATIONS.md)). `tools/klog_record.py <ip>` records a console's kernel log (klogsrv, port 3232) for such cases.

### Releasing an update

The PS5 payload updates itself from this repository (Options > PS5 Theme Studio > Updates on the PS5, or the update button in the editor). The console reads `update/latest.json` on the `main` branch and downloads the ELF from the GitHub release it names; the file is signed, and the payload only takes files signed with this project's key.

Once: `python tools/make_update.py --new-key` makes the key. The private half goes to `~/.ps5-theme-studio/update-key.pem` (back it up, never commit it), the public half to `build/update_public_key.txt`, which every build embeds. The build embeds Home Screen Manager and LiveShell: `python build/homescreen_bundle.py fetch` fetches the pinned commits of both once (needs git), makes PS5 Theme Studio's change to Home Screen Manager (only the freely licensed fonts) and writes the source ZIP, all checked against their SHA-256, into `~/.ps5-theme-studio/homescreenmanager/`. `build/build_elf.sh` then builds `HomeScreenManager.elf` and `liveshell.elf` from it with the same SDK (LiveShell in a copy of the ZhiThemes source tree, whose OnionHEN libraries it uses) and checks each result against its SHA-256.

`tools/release.py` does a release in steps; `python tools/release.py status` says where it stands and what comes next.

1. Write what is new under `## Unreleased` in `CHANGELOG.md` and `## Noch nicht veröffentlicht` in `CHANGELOG.de.md`.
2. `python tools/release.py bump 1.0.9 --summary "..." --summary-de "..."` writes the version into every place that names it (`build/studio_release.py` with `BUILD` + 1 and a new `BUILD_EPOCH`, `app/server.py`, `studio/brand.json`, the bug report template, both READMEs) and turns both changelog parts into the entry of this version. `tests/test_release.py` fails when one of these places differs.
3. `python tools/release.py build --notes "what is new"` builds the ELF (clean), writes the signed `update/latest.json` and `payload-manager/ps5-theme-studio.json` (the entry for itsPLK's PS5 Payload Manager) with these notes (shown on the PS5, at most 600 bytes) and takes new screenshots for the guides (`tools/docs_shots.mjs`, every language, with stand-ins for the console).
4. Read the user guides in `docs/manual/<language>/` through and change what is new, in every language the Studio speaks (all languages keep the same structure; a new Studio language needs its guides too). Set `reviewed_for` in `docs/manual/manual.json` to the new version, then commit. `python tools/release.py check` runs every check GitHub runs, plus: one version everywhere, the ELF is this release's and is the one `update/latest.json` names, the guides are reviewed.
5. `python tools/release.py stage` tags `v<version>`, builds the guides from the tag (`tools/build_docs.py`: PDFs and an HTML ZIP, needs Edge or Chrome), the ZIP of the tag with Python for Windows inside (`tools/make_release_zip.py`, checked against python.org's SHA-256; `--download` fetches it once) and puts every file of the release into `release/upload/<version>/`: the ZIP, the ELF as `PS5-Theme-Studio-<version>.elf`, the source ZIP of Home Screen Manager and LiveShell (the ELF passes both on, so their source goes with it, GPL-3.0 section 6), three PDFs per language and the HTML ZIP, `SHA256SUMS.txt` with its signature `SHA256SUMS.txt.sig` (made with the update key, so it needs `~/.ps5-theme-studio/update-key.pem`; `--key` for another place), and `release-notes.md`, the release page (English, German to open) made from the changelogs.
6. `python tools/release.py publish` asks, then pushes the tag, makes the GitHub release with every file, pushes `main` and checks what the consoles will read (the ELF on GitHub and `update/latest.json` on `main`). The payload source [strongt1me/ps5-payload-source](https://github.com/strongt1me/ps5-payload-source) picks up the new entry within an hour.

The consoles only find it when the repository (or at least `update/latest.json` and the release) is public.

The experimental *Apps in the Media row* option (`rowMaxMedia`) is an addition to the engine. On a real PS5 (firmware 12.00) the network search, the connection test, the console's theme list, the game list, the Covers view with uploading a picture, sending a theme (installed and activated) *Apps in the Media row* (with 5 apps, and with 30, where the row went on past the usual 12), own system icons (all places but the Game Library), the Home Screen Manager 2.4 and the live wallpaper (LiveShell 1.7.0 of 1.0.11, 1.5.2 before) have been tried. Of the Home Screen Manager 2.5 of 1.0.11 the start, the language, the tile list, hiding and renaming a tile and making and deleting a folder have been tried there; of the one of 1.0.12 also leaving a folder with circle, opened from the home screen and from the Game Library, and starting a game from a folder. The two start-up sounds have been replaced and restored on 12.00 and 13.60. On 13.60 the whole payload has been tried as well: loading it from the PC, sending and activating a theme, a supplied font, own system icons in the top bar, the Game Library, on the game page, in Settings and in Trophies, the start of Home Screen Manager without its menu, and the live wallpaper on the Home screen. Nothing has been tried on firmware 14.x. The Studio's Home screen view is also tested against stand-ins for Home Screen Manager, LiveShell and the payload on the PC.

## Credits and license

- **ZhiThemes** by Zhi, the engine, the payload and the `.ztheme` format: <https://github.com/itsRealZhi/ZhiThemes> (GPL-3.0 with an attribution term, see [NOTICE](NOTICE)).
- **OnionHEN** by aydencharles and contributors: <https://github.com/aydencharles/onionHEN>.
- **AniketosHEN** by xS3Cx and contributors: <https://git.etawen.dev/Alex0/AniketosHEN>.
- **ps5-payload-sdk** by John Törnblom: <https://github.com/ps5-payload-dev/sdk>. The releases are built with the 0.52 of [EchoStretch/sdk](https://github.com/EchoStretch/sdk), which adds the firmwares 14.23 and 14.40, with the start code of the official SDK of 2026-12-23 (firmware 14.42 and three fixes).
- **SteamGridDB**: <https://www.steamgriddb.com/> for the optional artwork search (your own API key).
- **Home Screen Manager** by lazyboy6791 (GPL-3.0): <https://github.com/lazyboy6791/PS5HomeScreenManager>. The successor of Home Hider; the Home screen view works through its HTTP interface on the PS5. The PS5 payload carries version 2.5, built from its source with only the three freely licensed fonts, with two fixes, its pull requests 24 and 29, and with the parts the Studio adds for the console's start-up sounds, for a start without its menu, for a start without a certain library of the PS5 and against changes by other web sites (a modified version), and starts it; the changed source is attached to every release.
- **Home Hider** by Euphoric-Dev (GPL-3.0): <https://github.com/Euphoric-Dev/HomeHider>. Home Screen Manager continues it. Its notes on picture handling (square crop, EXIF rotation, transparent PNGs, new file names against the Home Screen's picture cache) informed the Covers view.
- **LiveShell** by ZiZc3 (GPL-3.0): <https://github.com/ZiZc3/LiveShell>. The live wallpaper; the PS5 payload carries LiveShell 1.7.0, built from its unchanged source by PS5 Theme Studio, and starts it, and the Studio controls it through its interface. Its source is in the attached source ZIP.
- Studio, preview, local server and tooling by **strongt1me**.

Licensed under the **GPL-3.0** ([LICENSE](LICENSE)). The attribution "ZhiThemes by Zhi" must stay in the editor, logs and documentation, and modified versions must say so ([NOTICE](NOTICE), [MODIFICATIONS.md](MODIFICATIONS.md)). Fonts, pictures and videos in themes belong to their authors.

Not affiliated with or endorsed by Sony Interactive Entertainment. "PlayStation" and "PS5" are trademarks of their owners. Use at your own risk.
