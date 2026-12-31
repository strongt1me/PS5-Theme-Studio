# Changelog

<p>
  <a href="CHANGELOG.md"><img alt="English" src="https://img.shields.io/badge/English-0070D1?style=for-the-badge"></a>
  <a href="CHANGELOG.de.md"><img alt="Deutsch" src="https://img.shields.io/badge/Deutsch-lesen-30363d?style=for-the-badge"></a>
</p>

## 1.0.15 – 2026-12-31

The whole app was checked for faults: the Studio, its server, the payload, Home Screen Manager and the release tools. Most of what was found needs an unlucky moment, such as a full disk, a second window or a lost connection. In those moments nothing is lost any more.

- **Two windows, one theme:** If a theme was changed in another window, the Studio now asks which version stays. Before, the last save won without a word.
- **Leaving while saving fails:** If your last changes cannot be saved, the Studio asks before it leaves the theme, and tries again if you like. The very last change is no longer lost when you leave quickly.
- **Import, backup and restore:** A theme is replaced only when the new one is complete. If the PC is switched off at that very moment, the old theme is put back at the next start. The Studio names files it had to leave out, themes it could not back up and themes it could not restore.
- **Full storage, damaged files:** A theme that does not fit on the PS5, or whose file is damaged (even by a few wrong bytes) or on a USB stick that was taken out, no longer harms the one you had. The PS5 says why it was not installed. Your chosen theme also stays chosen if the PS5 is switched off at the wrong moment.
- **Loading the payload during an upload or an install:** The payload says that it is waiting, and goes on by itself when the running one is done. Before, it could start a second one next to it, which crashed the home screen.
- **Large files on the PS5:** Animated tiles and game backgrounds over 24 MB are shown whole in the editor.
- **Protection against other web sites:** Twelve functions of Home Screen Manager (profile pictures, system tiles, offline activation) could be used by any web page open in your network. Now they take changes only from its own page and from programs such as the Studio. If Home Screen Manager is already running when you load this version, restart the PS5 once: until then the old one stays. A theme from someone else can no longer load pictures from the internet in the editor.
- **Easier to use without a mouse:** Better labels for screen readers, better keyboard use and stronger contrast in several places.
- **Clearer messages:** Errors are now explained in your language, with what you can do.
- **Start-Studio.bat:** Also works from a network folder, and says when a Studio from another folder or an older version is still running.
- **Tested:** On a PS5 with firmware 12.00: installing and replacing a theme, refusing a damaged one, loading the payload in the middle of an upload, and the protection of Home Screen Manager. On firmware 13.60: the start of this version with Home Screen Manager and the live wallpaper.
- **Guides:** Four new entries under troubleshooting, in all five languages.

Consoles running 1.0.0 to 1.0.14 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.15](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.15)

## 1.0.14 – 2026-12-30

Your own system icons now also show in the Control Center, and themes show at once even if you load a new version while the live wallpaper runs.

- **System icons in the Control Center:** Your own system icons now also show in the Control Center: in its bar, on its cards and in the windows behind the buttons. The PS5 may tint them there too, for example on the cards. The small messages at the edge of the screen keep the PS5's icons. Tried on firmware 12.00 and 13.60.
- **Control Center loads again by itself:** When a theme brings other system icons, the Control Center loads again a few seconds after the Home screen. A theme without system icons leaves it alone.
- **Choosing icons:** *System icons* in the editor has a group *Control Center* with the icons of its bar.
- **Rows in small windows:** Rows such as *Output Device* kept the PS5's icon even if the theme had its own; now they show yours.
- **New version while the live wallpaper runs:** If you loaded a new version of the payload while LiveShell was running, themes you sent were stored but only showed after a restart of the PS5. Now they show at once. The same goes for your own avatar when you choose a theme with one while the live wallpaper runs.
- **Home Screen Manager starts without a certain library too:** Closing a folder needs a library of the PS5's home screen. If a console had not given it, Home Screen Manager would not have started at all. Now it looks for the library at its start; without it only the window of a folder closes as in the original: after you start a game from it, it stays until you press circle. No such console is known.
- **Tested:** On two PS5s with firmware 12.00 and 13.60: own system icons in the Control Center and in the Game Library, starting a game from a folder and leaving a folder. On 13.60 also loading this version while a live wallpaper was playing, and a theme with your own avatar next to it.
- **Guides:** The manual names the tested firmware for the system icons and has a new entry under troubleshooting, in all five languages.

Consoles running 1.0.0 to 1.0.13 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.14](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.14)

## 1.0.13 – 2026-12-29

Your own start-up sound, your own system icons and 24 fonts to choose from. Loading the payload no longer opens a window or ends other programs.

- **System icons (experimental):** Under *System icons* in the editor you replace the PS5's own icons, for example the magnifier, the gear or the icons in Settings, by pictures of your own (PNG or SVG), up to 40 per theme. They work in the top bar, the Game Library, on the game page, in Settings and in Trophies, not in the Control Center. While a button is selected, the PS5 may tint the picture.
- **24 fonts:** *Browse fonts* shows 24 freely licensed fonts, each in its own look. The one you choose goes into the theme.
- **Start-up sound (experimental):** Under Home screen > Start-up sound you replace the sound the PS5 makes when it is switched on, or the one when it comes back from rest mode, by a WAV or MP3 file of your own, up to 32 MB. Your sound is converted on the PS5 to exactly the format and length of the original; you can adjust its volume.
- **Restore original:** Before anything is written, Home Screen Manager saves the original on the console and checks that copy; without a checked copy nothing is written. "Restore original" puts the file back byte for byte, and so does "Undo everything I changed" in Home Screen Manager.
- **Tested:** On two PS5s with firmware 12.00 and 13.60 the power-on sound and the wake-up sound were replaced, heard, and restored byte for byte. The power-on sound also plays after a restart. On 13.60 the whole payload has now been tried too: sending a theme, a supplied font, own system icons in the places named above, the start of Home Screen Manager, and the live wallpaper on the Home screen. On 12.00, own system icons (except in the Game Library) and the Media row with more than the usual 12 apps (*Apps in the Media row*) have been tried as well. Other firmware has not been tried.
- **No window after loading:** Home Screen Manager no longer opens its menu in the PS5 browser when the payload starts it, even if it had been used without PS5 Theme Studio before. Its own setting for this stays as it is and still counts when you start it yourself.
- **Other programs are left alone:** After a restart of the PS5, the payload could end another program while loading, for example the ELF loader; then Home Screen Manager did not start, and other apps could not reach the loader. It now ends only an earlier start of itself. The mistake was in the original ZhiThemes and in every version before this one.
- **Restart needed:** A Home Screen Manager that is running already stays the old one. Restart the PS5 after the update and load PS5 Theme Studio again.
- **Source:** The start-up sound and the start without the menu are parts PS5 Theme Studio adds to Home Screen Manager 2.5 (`build/homescreen_patches/studio-boot-sound.patch` and `studio-quiet-start.patch`); the changed source is attached to the release.
- **Guides:** The quick start guide, the manual and the FAQ describe the start-up sound in all five languages, the manual also the system icons and the fonts.

Consoles running 1.0.0 to 1.0.12 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.13](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.13)

## 1.0.12 – 2026-12-28

Game folders of Home Screen Manager now close by themselves when you start a game, and leaving one no longer ends in an empty screen.

- **Starting a game from a folder:** the folder page now closes by itself and the game comes to the front. Until now the PS5 browser with the folder stayed open over the game, and you had to close it with circle.
- **Leaving a folder:** a folder opened from the Game Library no longer leaves an empty screen when you close it with circle; you get to the home screen.
- **Custom backgrounds:** Home Screen Manager could crash when it put a custom background back, for example after a game update, because too little memory was set aside for that task. It now gets enough. So far this has been reproduced on a PC only.
- **Tested:** starting a game from a folder and leaving one were tried on a PS5 with firmware 12.00.
- **Restart needed:** a Home Screen Manager that is already running stays the old one. Restart the PS5 after the update and load PS5 Theme Studio again; then the new one runs.
- **Source:** the three fixes are changes to Home Screen Manager 2.5, sent to its author as pull requests [24](https://github.com/lazyboy6791/PS5HomeScreenManager/pull/24) (taken over for his next version) and [29](https://github.com/lazyboy6791/PS5HomeScreenManager/pull/29). PS5 Theme Studio puts them in when it builds Home Screen Manager (`build/homescreen_patches/`); the source ZIP of the release contains them.

Consoles running 1.0.0 to 1.0.11 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.12](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.12)

## 1.0.11 – 2026-12-25

The payload is now made for firmware up to 14.42, the live wallpaper included, and brings Home Screen Manager 2.5.

- **Firmware 14.42:** the payload and Home Screen Manager now know firmware 14.42 too; until now 14.40 was the last one, and on 14.42 neither started. On every other firmware both work as before. Tested on 12.00 only, as before.
- **Live wallpaper on newer firmware:** the ready-made LiveShell 1.5.2 in 1.0.10 knew firmware up to 13.60 only, so there was no live wallpaper on 14.x. PS5 Theme Studio now builds LiveShell itself, from ZiZc3's published source and with the same SDK as the payload, so it knows firmware up to 14.42 too.
- **LiveShell 1.7.0:** its own page (`http://PS5-IP:9050`) can now also set animated game tiles and avatars, a 4K video per game, and the next video when one ends. When the PS5 has only just been turned on, LiveShell waits until it has been on for two minutes before it shows the video, because starting earlier could crash the home screen. "Discover", the online wallpaper list on LiveShell's own page, is missing: its author does not publish that part of the source.
- **Home Screen Manager 2.5:** its menu, the pages of its folders and now also its messages on the PS5 come in seven languages (new: Portuguese and Turkish) and follow the PS5's system language. The translation is now Home Screen Manager's own and replaces ours; if you had chosen another language in the menu, choose it once more. Also new in it: folder covers with random games, sorting, view and highlight colour per folder, and the PlayStation Plus and Welcome tiles. Its *Advanced Settings* can now activate accounts offline; nothing happens there on its own, and it can make game saves unusable until you undo it.
- **Home screen page:** a PlayStation Store, PlayStation Plus or Welcome tile that opens something else is now marked *Redirected*, and the Studio says why it cannot be renamed.
- **Source:** the source ZIP now holds exactly the source of the LiveShell in the payload. In 1.0.10 it was that of LiveShell 1.5.0, because none was published for 1.5.2. The font collection of Home Screen Manager's repository, which was still in the ZIP of 1.0.10, is no longer in it, because some of its fonts have no free license.
- **SDK:** the payload is built with the PS5 payload SDK 0.52 of EchoStretch/sdk and the start code of the official SDK of December 23, 2026. Besides 14.42, that brings three fixes: two against copying past the end of the data when a program reads or writes the memory of another one, and one for closing libraries. `build/make_sdk.sh` makes this SDK from public parts and checks the result.

Consoles running 1.0.0 to 1.0.10 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.11](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.11)

## 1.0.10 – 2026-12-24

Home Screen Manager 2.4 replaces Home Hider, in five languages, and the live wallpaper now comes with the payload itself. If the theme does not get into the home screen, the payload tries a second time.

- **Home Screen Manager replaces Home Hider:** the payload now brings Home Screen Manager 2.4 by lazyboy6791, the successor of Home Hider, and starts it like Home Hider before. At its first start it takes over Home Hider's data (hidden tiles, names, order, settings). Its menu is on port 9797 instead of 8090. A Home Hider that still runs is asked to quit first; take it out of your autoload list.
- **Three system fonts:** PS5 Theme Studio builds Home Screen Manager from its source and includes only the fonts with a free license (Black Ops One, Shojumaru, Firecat). The seven other fonts of the original are left out; your own fonts can still be added in its menu.
- **Home Screen Manager in five languages:** its menu and the pages of its folders now speak German, Spanish, French and Italian besides English. The menu takes the language of the browser (on the PS5: the console's language); a switch at the top right chooses another one, and the choice is kept in that browser. The messages Home Screen Manager shows on the PS5 stay English.
- **Live wallpaper:** Home Screen Manager no longer contains LiveShell, so the payload brings LiveShell 1.5.2 by ZiZc3 itself, unchanged, and starts it while the live wallpaper is on. A live wallpaper that was on in Home Hider stays on. Switched off, only the video goes: the home screen does not restart, and LiveShell stays loaded without a video until the PS5 restarts. New under *Options > PS5 Theme Studio > Tools*: *Live wallpaper (LiveShell)* on/off.
- **Studio:** the Home screen page talks to Home Screen Manager, the live wallpaper page to LiveShell and the payload. With an older payload on the PS5 the live wallpaper page says that the payload has to be updated.
- **A second try when loading:** when the theme does not get into the home screen while the payload loads or after the home screen restarted, the payload tries once more by itself after three seconds. Until now the theme stayed away until you sent the ELF again. Only when the second try fails too does the PS5 say "injection failed", now also after a restart of the home screen.
- **Live wallpaper in the Studio:** an uploaded video gets its preview picture at once (when your browser can play the video; many cannot play HEVC). "Playing" appears only when the video really plays on the PS5, and "Starting" until then. When LiveShell cannot show a video, the page says so.
- **Texts reviewed:** the Spanish, French and Italian texts of the Studio, the PS5 messages, Home Screen Manager, the classic editor and the guides were read through and improved in more than 150 places, for example menu items with the wrong name and messages that could be misread. A USB stick now has the same name everywhere.
- **Port 8090 is free:** the payload no longer uses it, and another app there is left alone.
- **Source:** each release carries `HomeScreenManager-2.4-studio.source.zip`, the changed source of Home Screen Manager with LiveShell's source.
- **SDK 0.52:** the payload is built with the PS5 payload SDK 0.52 of EchoStretch/sdk instead of the official 0.50. It is the 0.50 with two more firmwares in the SDK's list (14.23 and 14.40); nothing else differs. The payload is therefore made for firmware 1.00 – 14.40 now; it is still tested on 12.00 only.

Consoles running 1.0.0 to 1.0.9 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.10](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.10)

## 1.0.9 – 2026-12-23

New in the Studio: six more presets, submitting your theme to the gallery, a problem report, and a question before sending turns themes back on. The payload on the PS5 works as in 1.0.8.

- **Six new presets:** OLED Black (pure black), High contrast (thick frame, large tiles), Spring, Summer, Autumn and Winter.
- **Submit your own theme from the Studio:** *Gallery > Submit your own theme* makes one ZIP with the theme, a picture and the details, and opens the right page on GitHub. You attach the file there; the Studio sends nothing itself.
- **Report a problem:** *Settings > About > Report a problem* puts the version and the last log lines together, without addresses, your user name or your folders. You read it, copy it or save it; nothing is sent.
- **Send without activating:** if themes were turned off on the PS5 (*PS5 default*), sending turned them back on without asking. The Studio now notices this and asks first.
- **Faster start:** the Studio's page uses its connections to the local server again instead of opening one for each file (about 1 instead of 51 per start).
- **Studio:** says when a new version is out. Once a day it reads the version number of the latest release on GitHub (the file the consoles read for their updates), shows a short note once per version and a line on the About page with a link to what is new. Nothing about you or your themes is sent; *Settings > General > Look for new versions* switches it off.
- **Downloads you can check:** each release from now on has `SHA256SUMS.txt.sig`, the signature of its checksums made with the key the consoles check updates with. `python tools/verify_release.py <folder>` checks downloaded files against it.

Consoles running 1.0.0 to 1.0.8 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.9](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.9)

## 1.0.8 – 2026-12-18

A fix for the Studio on slower PCs.

- **Studio:** on a slower PC, the Studio's page could miss some of its files while loading (the local server turned connections away when many came at once). It now lets them wait.

The payload on the PS5 works as in 1.0.7; consoles running 1.0.0 to 1.0.7 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.8](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.8)

## 1.0.7 – 2026-12-11

A security fix for the payload and clearer words for the panel tint.

- **Security:** web sites can no longer change anything on the PS5 through the payload. Until now, a page open in a browser on your network could delete or overwrite themes on the console without you noticing. Now only the editor's own page and the Studio may (they work as before).
- **Panel tint:** its hint now says what it does on the PS5 (tried on a console): menus, dialogs and cards are tinted, in the Control Centre too; full-screen page backgrounds such as Settings stay as they are. *Panel opacity* goes up to 2 in the Studio, as on the PS5 (it stopped at 1).
- **Studio:** the Cross button in the button choices shows the same sign as the editor (×).
- **Guides:** the user manual's *Security and privacy* section describes the new check, in every language.

Consoles running 1.0.0 to 1.0.6 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.7](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.7)

## 1.0.6 – 2026-12-08

One word for each thing in every language, and the guides in all five languages of the Studio.

- **The same words everywhere.** In every language, the Studio, the editor, the PS5 menu and the PS5's notifications now call each thing by one name: the PS5's own word where it has one. English now says "USB drive" throughout, German "Logs", "Spielebibliothek" and "Zuletzt gespielt", Spanish "mosaico" for a tile, French "clé USB" and "Multimédia", Italian "log". The guides follow these words in every language.
- **French:** the PS5 menu and notifications now follow French typography (a no-break space before ":", "!" and "?", "…" and typographic apostrophes).
- **Fixed:** sending a single file said "1 files"; it now says "1 file" (in Spanish "1 archivo", in French "1 fichier").
- **Guides in every language of the Studio:** quick start, user manual and FAQ as PDF (and HTML) in English, German, Spanish, French and Italian, with screenshots of the Studio. Every release carries them; 1.0.5 got them afterwards.
- **Editor on the PS5:** the theme's name in the top bar is shown whole (it was cut to "STUDIO-" in the PS5 browser): short of room, the status line gets narrower and the name's letters smaller. The buttons under the theme list wrap at the narrowest zoom, and the status line shows its whole message as a tooltip.
- **Studio:** buttons and text keep a readable contrast with every accent colour, in light and dark; the About logo has its proper size; a library search without a match says so and offers to clear the search; choices and buttons wrap instead of being cut (Spanish, Italian); in a narrow window the closed side panel no longer covers the left bar.

Consoles running 1.0.0 to 1.0.5 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.6](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.6)

## 1.0.5 – 2026-12-07

One ELF for everything: the PS5 payload now brings Home Hider along.

- **Home Hider comes with the PS5 payload.** The PS5 Theme Studio ELF now carries Home Hider 2.1 by Euphoric-Dev (GPL-3.0), unchanged, and starts it once the theme is loaded, unless it is running already. One ELF is enough for the Studio's Home screen view (hide, rename and sort tiles, live wallpaper). *Options > PS5 Theme Studio > Tools* opens Home Hider's menu in the PS5 browser and switches the start on or off. The first time, Home Hider starts quietly after a reboot instead of opening its menu; settings made in Home Hider stay as they are. If another app already uses port 8090, Home Hider is not started and the PS5 says so. Its source is attached to the release.
- **Home screen view:** a stray word "false" no longer shows next to "Change order" when no tile is hidden.

Consoles running 1.0.0 to 1.0.4 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.5](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.5)

## 1.0.4 – 2026-12-07

An update for the Studio on the PC; the PS5 payload is unchanged apart from its version number.

- **Fixed: sending a theme to a real PS5 could pass it an out-of-range number** (e.g. from an imported or hand-edited `.ztheme`) straight to the payload. Values are now moved into the engine's own range for that field only when sent to a console; the theme kept on the PC is never changed by this.
- A handful of smaller fixes: a network error while downloading a theme's pack now shows a proper message instead of a raw error, two UI listeners now clean up correctly when their view closes before a background task finishes, and the release build now checks every file under `app/particles`, `studio/css`, `studio/js`, `studio/i18n`, `studio/data` and `studio/assets` against Git, not only the small fixed list from before.

Consoles running 1.0.0 to 1.0.3 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.4](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.4)

## 1.0.3 – 2026-12-07

An update for the Studio on the PC; the PS5 payload is unchanged apart from its version number.

- **Fixed: the Studio did not start from the release ZIP.** It showed "Server not reachable", because a file it needs (`studio/data/fields.json`) was missing from the ZIPs of 1.0.0 to 1.0.2. The release build now checks that every file the Studio needs is in the ZIP.
- **Python included:** the release ZIP brings its own Python for Windows (64-bit, python.org's embeddable package, in the folder `python`). Nothing to install any more: unzip, double-click `Start-Studio.bat`.
- **Starting is more reliable:** the Studio window opens only once the Studio is running (before, on slower PCs it could show "Server not reachable"). If port 4444 is taken by another program, the Studio uses another port. Starting it a second time opens the Studio that is running already.
- **Clear messages** in the black window (English and German) when the ZIP was not unzipped or no working Python is found.
- The PS5 does not have to be on to design themes; it is only needed to send them. The README says so now.

Consoles running 1.0.0 to 1.0.2 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.3](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.3)

## 1.0.2 – 2026-12-05

- **Editor in the PS5 browser:** *Options > PS5 Theme Studio > Tools > Editor* now opens the PS5's browser with the editor. Before, it only showed the address.
- **About:** the version item under *About* opens PS5 Theme Studio's GitHub page in the PS5's browser and now reads just "PS5 Theme Studio <version>". Before, it showed the QR code of the original ZhiThemes. *Support* still shows Zhi's Ko-fi QR code.
- Both work with the themes off too. If the browser does not open, the PS5 shows the address to open on a PC or phone.

Consoles running 1.0.0 or 1.0.1 find this update under Options > PS5 Theme Studio > Updates.

Download: [version 1.0.2](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.2)

## 1.0.1 – 2026-12-05

A safety update for the PS5 payload.

- **Other HENs loaded later:** etaHEN, OnionHEN, AniketosHEN (and Yoncore, kylin-core, wmdw-jwm, CheatRunner) also load into the Home, and two of them there crash it. The payload already refused to start when one of them was running. If one is loaded *after* PS5 Theme Studio, the theme now turns itself off before the other one loads into the Home, and the PS5 says why. Restart the PS5 to use the themes again.
- The hint of *Apps in the Media row* says it was only briefly tried on a real console.

Consoles running 1.0.0 find this update under Options > PS5 Theme Studio > Updates.

Download: [release 1.0.1](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.1)

## 1.0.0 – 2026-12-05

The first public release: a friendly studio for PS5 custom themes. Design your home screen with a live preview and send it to your console in one click.

PS5 Theme Studio is a modified version of [ZhiThemes](https://github.com/itsRealZhi/ZhiThemes) by Zhi (GPL-3.0), built on [OnionHEN](https://github.com/aydencharles/onionHEN). It is **not** the original ZhiThemes and is not endorsed by its author. What was changed is listed in [MODIFICATIONS.md](MODIFICATIONS.md).

### Highlights

- **Live preview** of the PS5 home screen, game page, Settings and Trophies. Click an element to edit it, hold `V` to compare with the stock look.
- **Simple by default:** about 100 settings in plain areas, one accent colour and one roundness slider. All 560+ engine fields stay searchable under *Advanced*.
- **Presets:** Clean, Neon, Retro, Minimal, Library, Offline console.
- **Wallpapers** from images (with a cropper) or MP4, colours picked from the wallpaper.
- **Music & sound:** Home music from MP3, M4A, AAC, WAV, OGG or MP4, converted in the browser to the MP4 the PS5 plays, with a Listen button.
- **Covers per game:** square, vertical, Steam, background and logo pictures for every installed title (homebrew apps too), from your PC or SteamGridDB, plus empty templates in the right size.
- **Home screen** (with Home Hider on the PS5): hide, rename, sort and move tiles; live wallpaper with LiveShell.
- **Gallery:** a page for themes from the community gallery, each checked against the gallery list before it is loaded. The gallery starts empty; themes are added through pull requests to the [gallery repository](https://github.com/strongt1me/PS5-Theme-Studio-Gallery).
- **Send to PS5** over your network, with network search and a theme check before sending.
- Undo/redo with history, autosave, backups, command palette (`Ctrl K`).
- UI languages: English, Deutsch, Español, Français, Italiano. The PS5 notifications follow the console's system language.

### Please note

- **Firmware 1.00 – 14.22:** the payload is made for every PS5 firmware on which a jailbreak runs ELF payloads. Tested on 12.00; ZhiThemes was made on 9.60 and confirmed on 13.60; on 4.03 – 7.00 parts of the older Home do not follow the theme yet. Other versions have not been tested; reports are welcome.
- The *Apps in the Media row* option (`rowMaxMedia`) is experimental.
- Translations are machine-assisted and have not been reviewed by native speakers.
- Without a network connection, export a `.ztheme` and install it from a USB drive.

Download: [release 1.0.0](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.0)
