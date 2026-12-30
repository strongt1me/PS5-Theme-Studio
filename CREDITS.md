# Credits

## ZhiThemes

**Zhi**: creator and author of ZhiThemes (theme engine, web editor, folders, custom tiles, logs, theme packs).

The credits below come from ZhiThemes. Paths such as `src/`, `theme/` and `default_themes/` refer to the
original ZhiThemes source tree (<https://github.com/itsRealZhi/ZhiThemes>), not to this repository.

## Built on

- **[OnionHEN](https://github.com/aydencharles/onionHEN)** by aydencharles and contributors (GPL-3.0). ZhiThemes uses its ShellUI injection, Mono/hooking helpers (`libonion_detour`, `libonion_proc`, `libonion_platform`) and ELF loader. The original files are under `src/`, and the changes are listed in `src/ZHITHEMES_CHANGES.md` (in the ZhiThemes source).
- **PS5 payload SDK** (ps5-payload-sdk) and its homebrew libraries: libcurl, OpenSSL, zlib (the SteamGridDB search in the Pictures tab, PNG mosaics).
- **[AniketosHEN](https://git.etawen.dev/Alex0/AniketosHEN)** by xS3Cx and contributors (GPL-3.0). The `.mp4` video wallpaper on the Home (the Home's own video player fed from a local server on the PS5) and the custom font applied without a reboot (the font names pointed at the theme's file, then every label laid out again) follow its methods. The animated avatar (ImageBox hook, and fitting a big GIF on the PS5: `zt_avatar_codec.c`, `zt_avatar_image.hpp`), the system background colour (BGLayer), the video and picture in the system background layer (including the MP4 size check that picks the Full HD or UHD decoder), the panel tint and the idea of the vignette, particles and own clock follow its code and are credited at the top of `src/source/shellui/src/zt_native_theme.cpp` and `zt_sys_video.cpp`. The extra Home tabs (new spaces in the tab bar, L1 / R1 through them) follow the way its Home script adds tabs and are credited in `theme/theme.js`. The debug panel's numbers (memory pools, CPU use from the idle threads, temperatures, fan) follow its telemetry and are credited in `src/source/shellui/src/zt_stats.cpp`. The 23 built-in particle styles (their settings) and their textures (`theme/particles/*.png`) are AniketosHEN's (`particle_presets`, `particle_sim.cpp`, `assets/particles/builtin`), played here by `theme/theme.js` (StyledParticles).
- **[stb_image / stb_image_resize2](https://github.com/nothings/stb)** by Sean Barrett (public domain) and **[msf_gif](https://github.com/notnullnotvoid/msf_gif)** by Miles Fogle (public domain): decoding, resizing and encoding of animated avatars on the PS5 (`src/source/shellui/include/zt_third/`).
- **cJSON** (MIT) and the other code in `src/third_party`, each under its own license.
- **[SteamGridDB](https://www.steamgriddb.com/)**: optional cover/background search in the editor (with your own API key, stored only on your PS5).
- **[motionbgs.com](https://motionbgs.com/)**: the editor can search its live wallpapers (made by fans) for animated game backgrounds. The search and the download go from your PS5 to the site when you ask; ZhiThemes ships and keeps none of its videos.

## PS5 Theme Studio

- **Home Screen Manager** by [lazyboy6791](https://github.com/lazyboy6791/PS5HomeScreenManager) (GPL-3.0), the successor of Home Hider: the Home screen view (hide, rename, tabs, order) works through its HTTP interface on the PS5. The PS5 payload carries Home Screen Manager 2.5 and hands it to the PS5's ELF loader after the theme is in (`build/homescreen_bundle.py`, patch 11 in `build/apply_creator_patches.py`). It is built from the pinned source with three changes: only the three built-in fonts with a free license stay in (Black Ops One and Shojumaru, SIL OFL 1.1; Firecat, public domain), the fixes of its pull requests [24](https://github.com/lazyboy6791/PS5HomeScreenManager/pull/24) and [29](https://github.com/lazyboy6791/PS5HomeScreenManager/pull/29) are put in, and PS5 Theme Studio adds four parts of its own, for the console's start-up sounds (experimental), for a start without its menu, for a start on a console without a certain library, and against changes by other web sites. The first one uses Home Screen Manager's ATRAC9 encoder, a C port of the one in [Prospero Themes](https://github.com/Darkatek7/ProsperoThemes) by Darkatek7 (GPL-3.0-or-later), itself a port of the encoder by [Blaze414](https://github.com/Blaze414/ps5-theme) (GPL-3.0-or-later), which builds on [LibAtrac9](https://github.com/Thealexbarney/LibAtrac9) by Alex Barney (MIT). The changed source (`HomeScreenManager-2.5-studio.source.zip`, with `STUDIO-CHANGES.md`) is attached to every PS5 Theme Studio release.
- **Home Hider** by [Euphoric-Dev](https://github.com/Euphoric-Dev/HomeHider) (GPL-3.0), which Home Screen Manager continues: its notes on tile pictures (square crop, EXIF rotation, transparent PNGs, new file names against the Home Screen's picture cache) informed the Studio's Covers view. Up to 1.0.9 the payload carried its official `HomeHider.elf` 2.1.
- **[LiveShell](https://github.com/ZiZc3/LiveShell)** by ZiZc3 (GPL-3.0): the live wallpaper behind the Home Screen. The PS5 payload carries LiveShell 1.7.0, built by PS5 Theme Studio from its unchanged source (which is in the attached source ZIP), and starts it while the live wallpaper is on; the Studio chooses, uploads and deletes its videos through its interface.
- **[SteamGridDB](https://www.steamgriddb.com/)**: the Studio's optional artwork search uses your own API key, which stays on your PC.
- **[Python](https://www.python.org/)** (Python Software Foundation License): the release ZIP brings python.org's Windows embeddable package in the folder `python`, so the Studio runs without installing Python. Its license is in `python/LICENSE.txt`.

## Pictures and icons

- **Empty tab picture** (`theme/particles/ui_empty_box.png`): "box open" by Royyan Wijaya from [Noun Project](https://thenounproject.com/) (CC BY 3.0).

## Fonts of the Studio

The 24 fonts to choose from (`studio/assets/fonts/`) come from [Google Fonts](https://github.com/google/fonts), commit `d50d12f162efc7bde4ce60f64b03949c56c9f317`. All are under the SIL Open Font License 1.1, Permanent Marker under the Apache License 2.0; the licence of each font is in `studio/assets/fonts/licenses/`. Caveat, Cinzel, Montserrat, Nunito and Oxanium are changed: `tools/build_fonts.py` makes fixed Regular and Bold cuts from the variable fonts, because the PS5 shows one cut per file. The other files are unchanged.

**Caveat** by Impallari Type, **Patrick Hand** by Patrick Wagesreiter, **Shadows Into Light** by Kimberly Geswein, **Indie Flower** by Kimberly Geswein, **Architects Daughter** by Kimberly Geswein, **Permanent Marker** by Font Diner, **Orbitron** by Matt McInerney, **Audiowide** by Astigmatic, **Oxanium** by Severin Meyer, **Rajdhani** by Indian Type Foundry, **Press Start 2P** by CodeMan38, **VT323** by Peter Hull, **Montserrat** by Julieta Ulanovsky, Sol Matas, Juan Pablo del Peral, Jacques Le Bailly, **Poppins** by Indian Type Foundry, Jonny Pinhorn, Ninad Kale, **Nunito** by Vernon Adams, Cyreal, Jacques Le Bailly, **Quicksand** by Andrew Paglinawan, **Comfortaa** by Johan Aakerlund, **Barlow** by Jeremy Tribby, **Bebas Neue** by Ryoichi Tsunekawa, **Bangers** by Vernon Adams, **Righteous** by Astigmatic, **Lobster** by Impallari Type, **Cinzel** by Natanael Gama, **Creepster** by Sideshow.

## Example themes

The ready-made themes in `ZhiThemes-themes.zip` on the Releases page (previews in `default_themes/previews/` of the ZhiThemes source). Each picture, video and font keeps its own license; the links below are where they come from.

- **KindaSelene**: inspired by [Selene](https://github.com/mattxslv/Selene) by mattxslv. Settings wallpaper: photo by [Liana S](https://unsplash.com/pt-br/@cherstve_pechivo) on [Unsplash](https://unsplash.com/pt-br/fotografias/luz-dourada-brilha-sobre-um-fundo-escuro-q-NZ4eFtYx0).
- **CleanWaves** (both versions): inspired by [A PlayStation 5 User Interface Concept](https://dribbble.com/shots/14208203-A-PlayStation-5-User-Interface-Concept) on Dribbble. Settings wallpaper: "Abstract Blue Edge" from [wallpapersden.com](https://wallpapersden.com/).
- **LavaLampPurple**: overlay by Zhi. Settings wallpaper: "Abstract Purple Waves" from [wallpapersden.com](https://wallpapersden.com/).
- **SilverMoon**: video wallpaper ["Flying Moon"](https://pixabay.com/videos/ai-generated-flight-moon-night-sky-312950/) by [doktorkleinmusic](https://pixabay.com/users/doktorkleinmusic-5871510/) from [Pixabay](https://pixabay.com/).
- **SteamDik**: Settings video ["Abstract, Snow, Christmas"](https://pixabay.com/videos/abstract-snow-christmas-winter-19725/) from [Pixabay](https://pixabay.com/).

### Fonts in the example themes

- **JUST Sans** (LavaLampPurple, SilverMoon) by Jacob Cass, from [dafont](https://www.dafont.com/just-sans.font) (100% Free); more weights at [justsans.com](https://justsans.com/).
- **Consola Mono** (sharpcorners) by Wojciech Kalinowski, from [dafont](https://www.dafont.com/consola-mono.font) (Public domain / GPL / OFL).
- **Matcha Style** (RoundAround) by [Khurasan](https://khurasanstudio.com/), from [dafont](https://www.dafont.com/matcha-style.font) (free for personal and commercial use).
- **Manrope** (CleanWaves), **Nunito** (SteamDik), **Poppins** (ProjectClean) and **Titillium Web** (KindaSelene), from [Google Fonts](https://fonts.google.com/) (SIL Open Font License).

## Thanks

- **Roger**, for the help with firmware 13.60.
- **Firmware testers**, for many rounds of test builds, logs and photos on older PS5 firmwares:
  - **[Akegata](https://github.com/Akegata)**: firmware 4.03
  - **[TearsOfAnzar](https://github.com/TearsOfAnzar)**: firmware 6.02
  - **[garfa82](https://github.com/garfa82)**: firmware 7.00
- **[kasobos67](https://github.com/kasobos67)**, for the faster SteamGridDB downloads (PR #11).
- Everyone who tests ZhiThemes on other PS5 models and firmwares and sends logs.
