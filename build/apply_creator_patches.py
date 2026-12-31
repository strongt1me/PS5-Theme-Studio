#!/usr/bin/env python3
"""Patches a copy of the ZhiThemes source tree for the "PS5 Theme Creator edition".

Usage: apply_creator_patches.py <tree>      (tree = the folder that contains src/ and theme/)

Idempotent, byte-exact, never touches the original: it only edits the working copy
that build_elf.sh made. Every edit asserts that the expected text is there.

What it changes (ZhiThemes is GPL-3.0 + NOTICE section 7(b): the author attribution
"ZhiThemes by Zhi" stays everywhere, and a modified version must say that it is modified):

 1. zt_brand.hpp   ZT_VERSION / ZT_BUILD are PS5 Theme Studio's (studio_release.py: 1.0.0, build
                   1000 and up); ZT_BASE_VERSION keeps the ZhiThemes version it is based on.
                   ZT_EDITION (printed after the name in every log header and the payload start
                   line) becomes " (modified: PS5 Theme Studio, based on ZhiThemes 0.1.1-alpha)".
 2. main.cpp       the start notification says "Welcome to PS5 Theme Studio!" and "Based on
                   ZhiThemes by Zhi <ver> (modified version).", in the PS5's system language
                   (German, Italian, Spanish, French; English for any other language).
 3. zt_update.cpp  the updater asks PS5 Theme Studio's repository (studio_release.py), not
                   ZhiThemes': its update/latest.json, signed with PS5 Theme Studio's own key
                   (update_public_key.txt) and a signed text of its own, and the ELF from its
                   releases. An update signed for ZhiThemes is refused.
 4. main.cpp       install_staged() only installs a PS5 Theme Studio build (1000 and up): an
                   update an upstream ZhiThemes left on the console is removed. A payload
                   manager entry may be named PS5-Theme-Studio*.elf; an update is written as
                   PS5-Theme-Studio-<version>.elf.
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
 8. main.cpp, zt_install.cpp, new zt_notify_i18n.hpp
                   every other PS5 notification of the payload and the module is shown in the
                   PS5's system language too, and says "PS5 Theme Studio" instead of "ZhiThemes"
                   (the folders keep their names; the menu entry is "PS5 Theme Studio" too). The
                   texts and the rules are in creator_notify_texts.py; a message the table does
                   not know is sent unchanged.
 9. main.cpp       another HEN loaded AFTER PS5 Theme Studio (OnionHEN, AniketosHEN, etaHEN, ...).
                   The original only refuses to start when one is already running; OnionHEN does not
                   know ZhiThemes and puts its own module into ShellUI next to ours, and two modules
                   in one ShellUI crash it. The watcher now reads the process list every 250 ms;
                   when a new process shows up it runs the original's check (foreign_payload) for
                   3 s. OnionHEN starts onion_util and onion_daemon seconds before its module goes
                   in: when one is found, our module leaves (POST /quit, hooks out), the watcher
                   stops (no new injection after a ShellUI restart) and a notification says why.
10. prx.cpp, zt_tools.cpp
                   the Options menu opens the PS5 web browser: Tools > Editor with the editor's
                   address, About with PS5 Theme Studio's GitHub page (studio_release.HOMEPAGE).
                   sceSystemServiceLaunchWebBrowser is looked up with the module's other system
                   calls and called in a thread of its own; when it fails, a notification gives
                   the address to open on a PC or phone.
11. main.cpp, zt_tools.cpp, theme_web.cpp
                   Home Screen Manager (lazyboy6791, GPL-3.0, the successor of Home Hider) and
                   LiveShell (ZiZc3, GPL-3.0) come with the payload (build/homescreen_bundle.py
                   builds the first from its source with only the fonts that have a free license,
                   two fixes and the Studio's start-up sounds, build/homescreen_patches/,
                   takes the second unchanged, and writes zt_homescreen_elf.hpp).
                   After the theme is in, the payload hands Home Screen Manager to the ELF loader
                   (port 9021) unless it is running already (its status on port 9797 names its ELF;
                   at the start it waits up to 6 s for one from an autoload list) or Options > PS5
                   Theme Studio > Tools turned it off (ZhiThemes/homehider_off, the name from when
                   it was Home Hider). When another app holds port 9797, it is not started (it
                   would ask that app to quit) and the PS5 says so. A Home Hider, or a Home Screen
                   Manager from before 2.3, that answers on the old port 8090 is asked to quit
                   first, as a new one asks an old one (two of them must not change the home
                   screen at once); anything else on port 8090 is left alone. Home Screen Manager
                   opens its menu in the PS5 browser at every start unless its settings say
                   otherwise: when it has none yet, the payload writes open_browser=2 (quiet on the
                   first start after a boot, its Autoload mode); settings made in it are never
                   changed. The start by the payload itself is always quiet: it leaves
                   studio_start.txt in the data folder just before, and our Home Screen Manager
                   keeps its menu closed for that one start. The Tools menu gets "Home Screen Manager: <address>" (opens its menu in
                   the PS5 browser) and an on/off item; turning it on asks the payload
                   (ZhiThemes/homehider_start) to start it within 3 s.
                   LiveShell (the live wallpaper) is started the same way while
                   ZhiThemes/liveshell_on is there and nothing listens on its port 9050. Home Hider
                   kept that choice in its settings (live=1): it is taken over once
                   (ZhiThemes/liveshell_seen). Tools gets "Live wallpaper (LiveShell): on/off", and
                   the editor's server GET /live and POST /live/power?on=0|1 for the Studio. Off
                   takes only the video away (LiveShell's /api/off): LiveShell keeps running
                   without a video until the PS5 restarts, and is not started again then. Its
                   other way out (/api/shutdown) ends SceShellUI, and the screen stays black for
                   about 20 s until the new home screen has the theme again. On tells a LiveShell
                   that runs to show the video again (/api/on). Both are asked by the payload's
                   own program, not from the ShellUI (ZhiThemes/liveshell_show, liveshell_hide,
                   looked at every half second): LiveShell answers only when the Home's thread
                   has let go of the video, and a caller that hangs up before the answer could
                   end it (plain send(), SIGPIPE not ignored). A LiveShell that is started
                   because the switch was turned on must not come up without a video: when its
                   config.txt says enabled=0, that one digit is set to 1 first.
12. theme_web.cpp  POST /browser/close: the O button held in the PS5 browser (editor) closes the
                   browser. The page cannot do that itself (window.close() and history.back() do
                   nothing there), so the module brings the Home to the front as the PS button does
                   (pshomeui:navigateToHome, GoToURI: sceShellUIUtilLaunchByUri in a thread of its
                   own), and the shell closes the browser on the way, as in PS5 Cooling & System
                   Center. Only the console's own browser may ask (the peer is this console's
                   address or 127.0.0.1), and only the editor's page: a request whose Origin
                   is another site is refused. The page's few words on the press go to the log.
13. theme_web.cpp  Web pages cannot change anything through the editor's server (CSRF): a browser
                   sends an Origin header with every POST, so a request that is not a GET is taken
                   only without one (the Studio and other tools on the PC send none) or from this
                   server's own page (Origin http://<Host>), and only when Host is an address or a name
                   that only the network at home can have (without a dot, or below .local, .fritz.box and
                   the like), not a name a web site could point at the console (DNS rebinding).
                   The original took such requests from any page open in any browser on the
                   network (delete or overwrite themes, change theme.js).
14. main.cpp, injector.c, libNineS main.c
                   when the module does not go into the ShellUI, the payload tries once more by itself
                   (the original gave up: at the start the payload ended, after a ShellUI restart the
                   theme stayed away until the next one). Seen twice on a PS5 with firmware 12.00: once
                   ShellUI could not be attached to (failed after 1 ms), once while the old module was
                   still leaving; sending the ELF again by hand worked. The second try comes 3 s later
                   and only into the same ShellUI, when none of the first one runs there: no
                   "[boot] ---- module main" line and no answer on port 4444 (two modules in one ShellUI
                   crash it). The log says which step failed, with its errno. The injector's own English
                   notification ("ELF failed to inject!") is gone: it came before the second try, and
                   the payload says it itself when both failed, now after a ShellUI restart too.
15. main.cpp       the payload ends an earlier start of itself, nothing else. The original ends whatever
                   program has the number in watcher.pid; the file outlives a restart of the PS5, and
                   the numbers are given out again: on a PS5 with firmware 13.60 it was the ELF loader's.
                   Now the program must have this payload's name and must have been running already when
                   the file was written; the log names a program that was left alone.
16. homeui_js_inject.cpp, prx.cpp, zt_native_theme.cpp
                   LiveShell (the live wallpaper) hooks two functions of the ShellUI that this module
                   hooks too: Application.Update (every frame) and ImageBox.LoadAsync (own avatar).
                   The original leaves a hooked function alone, so a new payload sent while LiveShell
                   runs never got its frame calls: themes were stored, but the Home did not load again
                   until the PS5 was restarted. Now the module goes in front: only the address in the
                   other side's jump changes, and its function is called next, the way LiveShell does
                   it with ours. Not when an older theme module is still in (its RunScript hook is
                   there): then everything is left alone as before.
17. homeui_js_inject.cpp
                   the list of the PS5's fonts is made by one thread at a time. The original filled it
                   without a lock: two apps of the ShellUI that started at the same moment wrote into the
                   same list, and the ShellUI could crash.
18. main.cpp       a module that is busy is not taken for one that is not there. The module's server answers
                   one request after the other; during a long one (a video being uploaded) it takes a
                   connection but says nothing for longer than the 3 s the original waited, and a second
                   module went in next to it (two of them crash the ShellUI). Now only a refused connection
                   means "no module", and only when none put in before is still starting (it opens its port
                   last, after the themes of the Install folder). A busy one is waited for, on one connection
                   and for as long as it takes; the payload says so once. After a wait it looks again at
                   everything it had looked at before (the browser, the ShellUI, another HEN); a ShellUI that
                   is restarting is waited for (up to 2 min). It stops waiting when another HEN or a newer
                   payload was loaded, and a payload that is not the newest one any more puts no module in and
                   sends none away. The answer to POST /quit is waited for as
                   well: it comes after the wallpaper video and the downloads have ended, up to 10 s later,
                   and the original then said that an old OnionHEN theme was active, with no theme until a
                   restart. The hooks go out at once; an install that runs in the module ends before it
                   answers (zt_install.cpp, theme_web.cpp, prx.cpp): the next module deletes what it finds half
                   done.
19. main.cpp       the look for another HEN is repeated right before the module goes in. The original looked
                   only before it waited for the PS5 browser to close, which has no time limit: one loaded
                   in the meantime shared the ShellUI with ours.
20. zt_storage.cpp, zt_storage.hpp, zt_theme_json.cpp, zt_install.cpp
                   a theme is installed beside the others and takes its place when all of its files are
                   written. The original emptied the old theme first; with no space left on the PS5 (or the
                   PS5 switched off) its pictures were gone, the new ones cut, and it still said that all was
                   well. Now the old theme stays as it was, and the reason is given; so too when the pack cannot
                   be read to its end (damaged, or the USB stick was taken out). The checksums in the pack
                   are compared for that: the original took wrong bytes as long as it could unpack them.
                   Files of the user in the theme's folder move to the new one. What an interrupted install left behind is put back or
                   cleaned up at the next start; only folders called .zt-new-<theme> and .zt-old-<theme> are
                   touched.
21. zt_storage.cpp, zt_mosaic.cpp
                   active_theme.txt is written only when it changes, and into a second file first. The
                   original wrote it at every start of the module; with the PS5 switched off in that moment
                   it was empty, and the next start showed Default. A folder picture that was cut short that
                   way is made again.
22. main.cpp       a connection the other side has closed cannot end the payload (SIGPIPE).
23. theme_web.cpp  GET /customtile, /custombg and /system/f send a big file whole, in pieces. The original read
                   it into the memory, 24 MB at most, and sent the cut file as if it were complete (an
                   animated tile may be bigger).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import creator_notify_texts  # noqa: E402
import homescreen_bundle as hsb  # noqa: E402
import studio_release  # noqa: E402


# 2. the start notification (main.cpp): the original block ...
START_OLD = r"""  char extra[200] = "";
  if (loads >= kInjectWarn)
    snprintf(extra, sizeof(extra),
             "\n\xE2\x9A\xA0 Loaded %d times without a restart: restart the PS5 before testing more.",
             loads);
  /* a theme still in Install/ is being installed by the module: the
     old theme's name would be wrong (the module tells the new one) */
  const int pending = themes_to_install();
  std::string loading;
  if (pending == 1)
    loading = "Installing the new theme from the Install folder";
  else if (pending > 1)
    loading = "Installing " + std::to_string(pending) + " themes from the Install folder";
  else if (stock_mode())
    loading = "ZhiThemes is off (PS5 default): Options on a tile > ZhiThemes to pick a theme";
  else
    loading = "Now loading " + current_theme();
  notify("%sWelcome to ZhiThemes %s by %s! \xF0\x9F\x8E\xA8\nOpen %s:%d to manage your themes.\n%s%s",
         updated.empty() ? "" : "Updated! ", ZT_VERSION, ZT_AUTHOR, ip.empty() ? "the console's IP" : ip.c_str(), kPort,
         loading.c_str(), extra);
"""

# ... and the new one: "PS5 Theme Studio" in the PS5's system language (German, Italian, Spanish,
# French, else English). "ZhiThemes by Zhi" and "modified version" stay in every language
# (NOTICE: the start notification must keep the attribution and say that it is modified).
START_NEW = r"""  char extra[200] = "";
  /* PS5 Theme Creator edition: the start notification says "PS5 Theme Studio", in the
     PS5's system language (German, Italian, Spanish, French; English for any other).
     "ZhiThemes by Zhi" and "modified version" stay in every language (NOTICE). */
  struct StartText {
    const char *welcome, *based, *open, *no_ip, *one, *many, *off, *now, *loads, *updated;
  };
  static const StartText kStartText[] = {
    {"Welcome to PS5 Theme Studio! \xF0\x9F\x8E\xA8", "Based on ZhiThemes by %s %s (modified version).",
     "Open %s:%d to manage your themes.", "the console's IP",
     "Installing the new theme from the Install folder", "Installing %d themes from the Install folder",
     "PS5 Theme Studio is off (PS5 default): Options on a tile > PS5 Theme Studio to pick a theme", "Now loading %s",
     "\xE2\x9A\xA0 Loaded %d times without a restart: restart the PS5 before testing more.", "Updated! "},
    {"Willkommen bei PS5 Theme Studio! \xF0\x9F\x8E\xA8", "Basiert auf ZhiThemes by %s %s (geänderte Version).",
     "Öffne %s:%d, um deine Themes zu verwalten.", "die IP der Konsole",
     "Installiere das neue Theme aus dem Install-Ordner", "Installiere %d Themes aus dem Install-Ordner",
     "PS5 Theme Studio ist aus (PS5-Standard): Optionen auf einer Kachel > PS5 Theme Studio, um ein Theme zu wählen",
     "Lade jetzt %s",
     "\xE2\x9A\xA0 %d-mal ohne Neustart geladen: Starte die PS5 neu, bevor du weiter testest.", "Aktualisiert! "},
    {"Benvenuto in PS5 Theme Studio! \xF0\x9F\x8E\xA8", "Basato su ZhiThemes by %s %s (versione modificata).",
     "Apri %s:%d per gestire i tuoi temi.", "l'IP della console",
     "Installazione del nuovo tema dalla cartella Install", "Installazione di %d temi dalla cartella Install",
     "PS5 Theme Studio è disattivato (predefinito PS5): Opzioni su un riquadro > PS5 Theme Studio per scegliere un tema",
     "Caricamento di %s",
     "\xE2\x9A\xA0 Caricato %d volte senza riavvio: riavvia la PS5 prima di altri test.", "Aggiornato! "},
    {"¡Bienvenido a PS5 Theme Studio! \xF0\x9F\x8E\xA8", "Basado en ZhiThemes by %s %s (versión modificada).",
     "Abre %s:%d para gestionar tus temas.", "la IP de la consola",
     "Instalando el nuevo tema de la carpeta Install", "Instalando %d temas de la carpeta Install",
     "PS5 Theme Studio está desactivado (predeterminado de PS5): Opciones en un mosaico > PS5 Theme Studio para elegir un tema",
     "Cargando %s",
     "\xE2\x9A\xA0 Cargado %d veces sin reiniciar: reinicia la PS5 antes de seguir probando.", "¡Actualizado! "},
    {"Bienvenue dans PS5 Theme Studio\xC2\xA0! \xF0\x9F\x8E\xA8", "Basé sur ZhiThemes by %s %s (version modifiée).",
     "Ouvrez %s:%d pour gérer vos thèmes.", "l’IP de la console",
     "Installation du nouveau thème depuis le dossier Install", "Installation de %d thèmes depuis le dossier Install",
     "PS5 Theme Studio est désactivé (PS5 par défaut)\xC2\xA0: Options sur une vignette > PS5 Theme Studio pour choisir un thème",
     "Chargement de %s",
     "\xE2\x9A\xA0 Chargé %d fois sans redémarrage\xC2\xA0: redémarrez la PS5 avant d’autres tests.", "Mis à jour\xC2\xA0! "},
  };
  int sys_lang = 1; /* SCE_SYSTEM_SERVICE_PARAM_ID_LANG: 1 = English */
  if (sceSystemServiceParamGetInt(1, &sys_lang) < 0)
    sys_lang = 1;
  const StartText &tx = kStartText[sys_lang == 4 ? 1                       /* German */
                                   : sys_lang == 5 ? 2                     /* Italian */
                                   : (sys_lang == 3 || sys_lang == 20) ? 3 /* Spanish, Latin America */
                                   : (sys_lang == 2 || sys_lang == 22) ? 4 /* French, Canada */
                                   : 0];
  if (loads >= kInjectWarn) {
    extra[0] = '\n';
    snprintf(extra + 1, sizeof(extra) - 1, tx.loads, loads);
  }
  /* a theme still in Install/ is being installed by the module: the
     old theme's name would be wrong (the module tells the new one) */
  const int pending = themes_to_install();
  char line[256];
  if (pending == 1)
    snprintf(line, sizeof(line), "%s", tx.one);
  else if (pending > 1)
    snprintf(line, sizeof(line), tx.many, pending);
  else if (stock_mode())
    snprintf(line, sizeof(line), "%s", tx.off);
  else
    snprintf(line, sizeof(line), tx.now, current_theme().c_str());
  const std::string loading = line;
  const std::string version = ZT_BASE_VERSION; /* the ZhiThemes version it is based on */
  char based[160], open_at[160];
  snprintf(based, sizeof(based), tx.based, ZT_AUTHOR, version.c_str());
  snprintf(open_at, sizeof(open_at), tx.open, ip.empty() ? tx.no_ip : ip.c_str(), kPort);
  notify("%s%s\n%s\n%s\n%s%s", updated.empty() ? "" : tx.updated, tx.welcome, based, open_at,
         loading.c_str(), extra);
"""



# 10. the Options menu opens the PS5 web browser (zt_tools.cpp, before zt_tool_run)
BROWSER_FUNCS = r"""/* PS5 Theme Creator edition: Options menu > PS5 Theme Studio > Tools > Editor and
   About open the PS5 web browser (sceSystemServiceLaunchWebBrowser, looked up in
   prx.cpp). Called in a thread of its own: the menu's JavaScript thread never waits. */
extern int (*zt_launch_web_browser)(const char *uri, void *param);
static void *zt_browser_thread(void *arg) {
  std::string *url = static_cast<std::string *>(arg);
  const int rc = zt_launch_web_browser ? zt_launch_web_browser(url->c_str(), nullptr) : -1;
  if (rc != 0) {
    zt_log("tools: the browser did not open for %s (0x%x)", url->c_str(), (unsigned)rc);
    zt_menu_notify("the PS5 browser could not be opened. Open " + *url + " on your PC or phone.");
  } else
    zt_log("tools: browser opened with %s", url->c_str());
  delete url;
  return nullptr;
}
static std::string zt_open_browser(const std::string &url) {
  zt_log("tools: opening the browser with %s", url.c_str());
  std::string *arg = new std::string(url);
  pthread_t t;
  if (pthread_create(&t, nullptr, zt_browser_thread, arg) != 0) {
    delete arg;
    return "cannot start the browser";
  }
  pthread_detach(t);
  return "";
}

"""

# 15. only an earlier start of this payload is ended (main.cpp, before stop_previous_watcher())
WATCHER_FUNCS = r"""
std::string proc_entries(pid_t pid, bool threads);
template <typename F> void each_entry(const std::string &buf, F f);

/* PS5 Theme Studio: watcher.pid outlives a restart of the PS5, and the numbers
   are given out again from the start. On 29/12 the number of the watcher from
   before the restart belonged to the ELF loader: it was ended, and Home Screen
   Manager could not be started. The program with that number is an earlier start
   of this payload only when it has this payload's name and was already running
   when the file was written; every other one is left alone. (A real old watcher
   this does not recognise stops by itself, see still_the_watcher().) */
bool zt_left_alone = false;
bool zt_is_old_watcher(pid_t pid) {
  long start = 0;
  std::string name, own;
  each_entry(proc_entries(pid, false), [&](const struct kinfo_proc &kp) {
    if (start)
      return;
    start = (long)kp.ki_start.tv_sec;
    name.assign(kp.ki_comm, strnlen(kp.ki_comm, sizeof(kp.ki_comm)));
  });
  each_entry(proc_entries(getpid(), false), [&](const struct kinfo_proc &kp) {
    if (own.empty())
      own.assign(kp.ki_comm, strnlen(kp.ki_comm, sizeof(kp.ki_comm)));
  });
  struct stat st = {};
  if (stat(kPidFile, &st) == 0 && start > 0 && start <= (long)st.st_mtime && name == own)
    return true;
  logf("pid %d in watcher.pid is another program now (%s), left alone", (int)pid, name.empty() ? "?" : name.c_str());
  zt_left_alone = true;
  return false;
}

"""

# 9. the watcher's wait, watching for another HEN loaded after this one (main.cpp, before main())
GUARD_FUNCS = r"""
/* PS5 Theme Creator edition: another HEN that puts its own module into ShellUI
   (OnionHEN, AniketosHEN, etaHEN, ...) loaded AFTER this one. refuse_foreign()
   only covers one that was there first; OnionHEN does not know ZhiThemes and
   would put its module next to ours, and two modules in one ShellUI crash it.
   OnionHEN starts its helpers (onion_util, then kstuff, then onion_daemon)
   seconds before its module goes in: when one of them shows up, our module
   leaves (hooks out) and the watcher stops, so the other HEN finds the plain
   ShellUI. */

/* one value for the set of running processes (changes when one starts or ends) */
unsigned long long zt_process_set() {
  int mib[3] = {CTL_KERN, KERN_PROC, KERN_PROC_PROC};
  size_t len = 0;
  if (sysctl(mib, 3, nullptr, &len, nullptr, 0) != 0 || !len)
    return 0;
  std::string buf(len + 8192, '\0');
  len = buf.size();
  if (sysctl(mib, 3, &buf[0], &len, nullptr, 0) != 0)
    return 0;
  buf.resize(len);
  unsigned long long set = 1469598103934665603ULL;
  each_entry(buf, [&](const struct kinfo_proc &kp) {
    set = (set ^ (unsigned long long)(unsigned)kp.ki_pid) * 1099511628211ULL;
  });
  return set;
}

/* waits ms milliseconds. Every 250 ms one look at the process list; when it
   changed, the full check (foreign_payload, several lookups) for the next 3 s,
   because a new payload names itself a moment after it starts. True when
   another HEN was found: our module has left and the watcher must stop. */
bool zt_wait_watching_hens(int ms) {
  static unsigned long long last_set = 0;
  static int checks_left = 0;
  for (int waited = 0; waited < ms; waited += 250) {
    usleep(250 * 1000);
    const unsigned long long set = zt_process_set();
    if (set != last_set) {
      last_set = set;
      checks_left = 12;
    }
    if (checks_left <= 0)
      continue;
    --checks_left;
    const char *other = foreign_payload();
    if (!other)
      continue;
    logf("%s was loaded after PS5 Theme Studio: our module leaves ShellUI before its module "
         "goes in (two modules in ShellUI crash it)", other);
    /* swapping modules while someone moved on the Home crashed ShellUI:
       wait up to 1 s for a still Home (wait_still_home() waits up to 30 s,
       too long here: the other HEN's module comes within seconds) */
    for (int i = 0; i < 4; ++i) {
      const std::string idle = ask_module("GET", "/idle");
      char *end = nullptr;
      const long still = strtol(idle.c_str(), &end, 10);
      if (idle.empty() || end == idle.c_str() || still < 0 || still >= 1000)
        break;
      usleep(250 * 1000);
    }
    const std::string bye = ask_module("POST", "/quit");
    logf("quit -> '%s'; watcher stops (no injection after a ShellUI restart)", bye.c_str());
    notify("ZhiThemes turned itself off: %s was loaded.\n"
           "Two of them in the Home crash it. Restart the PS5 to use ZhiThemes again.", other);
    return true;
  }
  return false;
}
"""


# 14. a second try when the module does not go in (main.cpp, before main(); tests/test_inject_retry.py runs it)
RETRY_FUNCS = r"""
/* PS5 Theme Creator edition: the module does not always go into ShellUI at the
   first try (another program holds ShellUI for a moment, the old module is still
   leaving). One more try by itself, into the same ShellUI and only when nothing
   of the first one runs there: two modules in one ShellUI crash it. */

/* the log's size now: what the module writes later comes after it */
off_t zt_log_size() {
  struct stat st = {};
  return stat(kLog, &st) == 0 ? st.st_size : 0;
}

/* true when the module wrote its first line ("[boot] ---- module main") after `from` */
bool zt_module_began(off_t from) {
  const int fd = open(kLog, O_RDONLY);
  if (fd < 0)
    return false;
  struct stat st = {};
  if (fstat(fd, &st) != 0 || st.st_size < from) /* the log was cut meanwhile */
    from = 0;
  static const char kFirst[] = "[boot] ---- module main";
  const size_t keep = sizeof(kFirst) - 2; /* the line may lie across two reads */
  std::string text;
  char buf[4096];
  bool found = false;
  ssize_t got;
  while (!found && (got = pread(fd, buf, sizeof(buf), from)) > 0) {
    from += got;
    text.append(buf, (size_t)got);
    found = text.find(kFirst) != std::string::npos;
    if (text.size() > keep)
      text.erase(0, text.size() - keep);
  }
  close(fd);
  return found;
}

/* inject(), and once more when it failed. Returns the injection number (0 = failed) */
int zt_inject_twice(pid_t shellui, const char *when) {
  if (!still_the_watcher()) {
    logf("%s: a newer payload took over, not injecting", when);
    return 0;
  }
  const off_t log_before = zt_log_size();
  const int first = inject(shellui);
  if (first)
    return first;
  /* it failed while the module was being started: it may be starting all the
     same, or ShellUI may be about to end: a longer look */
  const int wait = strcmp(zt_inject_step, "start") == 0 ? 10 : 3;
  logf("%s: one more try in %d s", when, wait);
  sleep(wait);
  if (!still_the_watcher() || !wait_browser_closed(when))
    return 0;
  close_browser_helpers();
  const pid_t now = onion_find_pid("SceShellUI");
  if (now != shellui) {
    logf("%s: no second try, SceShellUI changed %d -> %d", when, shellui, now);
    return 0;
  }
  if (const char *other = foreign_payload()) {
    logf("%s: no second try, %s is running (two modules in ShellUI crash it)", when, other);
    return 0;
  }
  const bool began = zt_module_began(log_before);
  bool busy = false;
  const std::string version = began ? "" : zt_module_version(&busy);
  if (began || busy || !version.empty()) {
    logf("%s: no second try, the module runs all the same (%s)", when,
         began ? "it wrote its first line" : busy ? "it takes connections" : version.substr(0, 80).c_str());
    return count_injection(shellui);
  }
  if (!still_the_watcher()) /* the browser was open for a while */
    return 0;
  const int second = inject(shellui);
  logf("%s: the second try %s", when, second ? "went in" : "failed too");
  return second;
}
"""


# 11. Home Screen Manager and LiveShell come with the payload (main.cpp, before main(), after the HEN watcher's
#     functions)
HH_FUNCS = r"""
/* PS5 Theme Creator edition: Home Screen Manager (lazyboy6791, GPL-3.0, the
   successor of Home Hider) and LiveShell (ZiZc3, GPL-3.0) come with this payload
   (zt_homescreen_elf.hpp). Each is a payload of its own: once the theme is in,
   it is handed to the ELF loader like an update. Home Screen Manager: unless it
   runs already (its status on its port names its ELF) or Options > PS5 Theme
   Studio > Tools turned it off (homehider_off in our folder, the name from when
   it was Home Hider). LiveShell: while liveshell_on is in our folder and nothing
   listens on its port. */
#include <fcntl.h>
#include <poll.h>
#include <time.h>
#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0x20000 /* FreeBSD: no SIGPIPE when the other side has gone */
#endif

/* connect to 127.0.0.1:port within ms milliseconds: 0, or the errno */
int zt_hh_connect(int fd, int port, int ms) {
  const int flags = fcntl(fd, F_GETFL, 0);
  if (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0)
    return errno ? errno : EINVAL;
  sockaddr_in addr = {};
  addr.sin_family = AF_INET;
  addr.sin_port = htons(port);
  addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  int err = 0;
  if (connect(fd, reinterpret_cast<sockaddr *>(&addr), sizeof(addr)) != 0) {
    err = errno;
    if (err == EINPROGRESS) {
      pollfd p = {};
      p.fd = fd;
      p.events = POLLOUT;
      const int r = poll(&p, 1, ms);
      if (r == 1) {
        socklen_t len = sizeof(err);
        if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &len) != 0)
          err = errno;
      } else {
        err = r == 0 ? ETIMEDOUT : errno;
      }
    }
  }
  fcntl(fd, F_SETFL, flags);
  return err;
}

/* one request to 127.0.0.1:port; the answer's first bytes go into buf (always
   ended with 0). 0, or the errno of the connect; *got = bytes of the answer.
   wait_s: how long the answer may take */
int zt_hh_ask(int port, const char *request, char *buf, size_t size, size_t *got, int wait_s = 3) {
  *got = 0;
  buf[0] = '\0';
  const int fd = socket(AF_INET, SOCK_STREAM, 0);
  if (fd < 0)
    return errno ? errno : EMFILE;
  timeval tv = {wait_s, 0};
  setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
  setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
  const int err = zt_hh_connect(fd, port, 2000);
  if (err) {
    close(fd);
    return err;
  }
  const size_t len = strlen(request);
  if (send(fd, request, len, MSG_NOSIGNAL) == (ssize_t)len) {
    while (*got < size - 1) {
      const ssize_t n = recv(fd, buf + *got, size - 1 - *got, 0);
      if (n < 0 && errno == EINTR)
        continue;
      if (n <= 0)
        break;
      *got += (size_t)n;
    }
  }
  close(fd);
  buf[*got] = '\0';
  return 0;
}

/* Who answers on a port of Home Screen Manager: 0 nobody, 1 Home Screen
   Manager or Home Hider (its status names its ELF), 2 another app, 3 unknown
   (the check itself failed), 4 something that is connected but says nothing.
   A starting Home Screen Manager asks whatever holds its port to quit, so it
   is only started on 0. */
int zt_hh_probe(int port) {
  static const char kAsk[] = "GET /api/status HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n";
  static char buf[16384]; /* the marker comes late in the status; only the payload's main thread asks */
  size_t got = 0;
  const int err = zt_hh_ask(port, kAsk, buf, sizeof(buf), &got);
  if (err == ECONNREFUSED)
    return 0;
  if (err) {
    logf("homescreen: port %d could not be checked: %s", port, strerror(err));
    return 3;
  }
  if (got == 0)
    return 4;
  return (strstr(buf, "HOMESCREENMANAGER-ELF-VERSION=") != nullptr || strstr(buf, "HOMEHIDER-ELF-VERSION=") != nullptr)
             ? 1 : 2;
}

bool zt_hh_wanted() {
  struct stat st = {};
  return stat((std::string(kDir) + "/homehider_off").c_str(), &st) != 0;
}

/* Home Hider, and Home Screen Manager before 2.3, answer on another port
   (ZT_HH_OLD_PORT). Two of them must not change the home screen at once, and
   the new one only asks its own port: an old one is asked to quit here, the
   way a new one asks an old one. Only what names itself in its status is
   asked; another app on that port, or one that says nothing, is left alone.
   false when an old one is still there afterwards. */
bool zt_hh_retire_old() {
  if (zt_hh_probe(ZT_HH_OLD_PORT) != 1)
    return true;
  static const char kQuit[] = "POST /api/quit HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 0\r\n"
                              "Connection: close\r\n\r\n";
  char sink[256];
  size_t got = 0;
  zt_hh_ask(ZT_HH_OLD_PORT, kQuit, sink, sizeof(sink), &got);
  for (int i = 0; i < 25; ++i) { /* up to 5 s */
    usleep(200000);
    const int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0)
      break;
    const int err = zt_hh_connect(fd, ZT_HH_OLD_PORT, 500);
    close(fd);
    if (err == ECONNREFUSED) {
      logf("homescreen: the Home Hider on port %d has quit, Home Screen Manager takes over", ZT_HH_OLD_PORT);
      return true;
    }
  }
  logf("homescreen: the Home Hider on port %d was asked to quit, but still answers", ZT_HH_OLD_PORT);
  return false;
}

/* Home Screen Manager opens its menu in the PS5 browser at every start unless
   its settings say otherwise. When it has none yet: quiet on the first start
   after a boot (its own Autoload mode, open_browser=2). Settings made in it
   are never changed. Home Hider's folder is moved to the new place by Home
   Screen Manager itself at its first start, and only while the new one is not
   there: so the line goes where the data is. */
const char *zt_hh_data_dir() {
  static const char kDirNew[] = "/user/data/homescreenmanager";
  static const char kDirOld[] = "/user/data/homehider";
  struct stat st = {};
  const char *dir = stat(kDirNew, &st) == 0 ? kDirNew : stat(kDirOld, &st) == 0 ? kDirOld : nullptr;
  if (!dir) {
    mkdir(kDirNew, 0777);
    dir = kDirNew;
  }
  return dir;
}

/* The start by this payload never opens the menu, whatever those settings say
   (someone who used Home Screen Manager before has "always open" in them):
   this note next to them keeps it closed for one start. Our Home Screen
   Manager takes the note away when it starts
   (build/homescreen_patches/studio-quiet-start.patch). */
std::string zt_hh_quiet_note() { return std::string(zt_hh_data_dir()) + "/studio_start.txt"; }

void zt_hh_first_settings() {
  struct stat st = {};
  const char *dir = zt_hh_data_dir();
  const std::string file = std::string(dir) + "/settings.txt";
  if (stat(file.c_str(), &st) == 0)
    return;
  const bool ok = write_text(file, "open_browser=2\n");
  logf("homescreen: no settings yet, quiet start after a boot (open_browser=2 in %s): %s", dir,
       ok ? "ok" : strerror(errno));
}

/* an embedded ELF to the ELF loader on this console (as send_to_loader) */
bool zt_send_elf(const char *what, const unsigned char *elf, size_t size, size_t want) {
  if (size != want || memcmp(elf, "\x7f" "ELF", 4) != 0) {
    logf("homescreen: the embedded ELF of %s is damaged (%zu bytes)", what, size);
    return false;
  }
  const int fd = socket(AF_INET, SOCK_STREAM, 0);
  if (fd < 0) {
    logf("homescreen: no socket for the ELF loader: %s", strerror(errno));
    return false;
  }
  timeval tv = {10, 0};
  setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
  int err = zt_hh_connect(fd, kLoaderPort, 3000);
  size_t at = 0;
  while (!err && at < size) {
    const ssize_t n = send(fd, elf + at, size - at, MSG_NOSIGNAL);
    if (n < 0 && errno == EINTR)
      continue;
    if (n < 0)
      err = errno;
    else if (n == 0)
      err = EPIPE;
    else
      at += (size_t)n;
  }
  shutdown(fd, SHUT_WR);
  close(fd);
  if (err)
    logf("homescreen: %s to the ELF loader (:%d): %s after %zu of %zu bytes", what, kLoaderPort, strerror(err), at,
         size);
  else
    logf("homescreen: %s sent to the ELF loader (:%d): ok", what, kLoaderPort);
  return !err;
}

/* true when Home Screen Manager was handed to the ELF loader */
bool zt_hh_start(const char *why) {
  if (!zt_hh_wanted()) {
    logf("homescreen (%s): Home Screen Manager is off in Options > PS5 Theme Studio > Tools", why);
    return false;
  }
  int there = zt_hh_probe(ZT_HH_PORT);
  /* at the payload's start, a Home Screen Manager from an autoload list may be
     on its way: a moment for it, so that it is not started twice (the second
     start would not count as the first after the boot and open the browser) */
  for (int i = 0; there == 0 && i < 3 && strcmp(why, "start") == 0; ++i) {
    sleep(2);
    there = zt_hh_probe(ZT_HH_PORT);
  }
  if (there == 1 || there == 4) { /* 4: connected, but no answer (busy): taken for it, like before */
    logf("homescreen (%s): Home Screen Manager is running already (:%d%s), not started again", why, ZT_HH_PORT,
         there == 4 ? ", busy" : "");
    return false;
  }
  if (there == 2) {
    logf("homescreen (%s): another app uses port %d, Home Screen Manager not started", why, ZT_HH_PORT);
    notify("ZhiThemes: Home Screen Manager was not started: another app uses its port %d. "
           "Its start can be turned off under Options > PS5 Theme Studio > Tools.", ZT_HH_PORT);
    return false;
  }
  if (there != 0) { /* the port could not be checked (logged): not started over an unknown app */
    logf("homescreen (%s): port %d unclear, Home Screen Manager not started", why, ZT_HH_PORT);
    return false;
  }
  if (!zt_hh_retire_old()) {
    notify("ZhiThemes: Home Screen Manager was not started: Home Hider is still running. Restart the PS5.");
    return false;
  }
  zt_hh_first_settings();
  const std::string note = zt_hh_quiet_note();
  if (!write_text(note, "1\n"))
    logf("homescreen: cannot write %s: %s (its menu may open)", note.c_str(), strerror(errno));
  if (!zt_send_elf("Home Screen Manager " ZT_HH_VERSION, zt_hh_elf, (size_t)(zt_hh_elf_end - zt_hh_elf), ZT_HH_SIZE)) {
    unlink(note.c_str());
    notify("ZhiThemes: Home Screen Manager could not be started (no ELF loader on port %d).", kLoaderPort);
    return false;
  }
  return true;
}

/* LiveShell (the live wallpaper): wanted while liveshell_on is in our folder
   (Options > PS5 Theme Studio > Tools, or the Studio) */
bool zt_ls_wanted() {
  struct stat st = {};
  return stat((std::string(kDir) + "/liveshell_on").c_str(), &st) == 0;
}

/* Home Hider started its built-in LiveShell when its setting "live" was on.
   Home Screen Manager has no such setting, so the choice is taken over once
   (before Home Screen Manager writes its settings again). */
void zt_ls_adopt() {
  const std::string seen = std::string(kDir) + "/liveshell_seen";
  struct stat st = {};
  if (stat(seen.c_str(), &st) == 0)
    return;
  static const char *const kFiles[] = {"/user/data/homescreenmanager/settings.txt",
                                       "/user/data/homehider/settings.txt"};
  bool on = false;
  for (const char *file : kFiles) {
    FILE *f = fopen(file, "r");
    if (!f)
      continue;
    char line[512];
    while (fgets(line, sizeof(line), f))
      if (strncmp(line, "live=1", 6) == 0 && (line[6] == '\n' || line[6] == '\r' || line[6] == '\0'))
        on = true;
    fclose(f);
  }
  if (on && !zt_ls_wanted())
    write_text(std::string(kDir) + "/liveshell_on", "1\n");
  write_text(seen, "1\n");
  logf("homescreen: live wallpaper of Home Hider: %s", on ? "was on, LiveShell stays on" : "was not on");
}

/* LiveShell keeps in its config.txt whether the video is on. Turned off with our
   switch it says "enabled=0" there, and a LiveShell started later would come up
   without a video. Called before it is started because the switch was turned on:
   that one digit is set to 1 (nothing else in the file is touched; LiveShell does
   not run then, so nobody else writes it). */
void zt_ls_saved_on() {
  static const char kFile[] = "/user/data/LiveShell/config.txt";
  static const char kOff[] = "enabled=0";
  const int fd = open(kFile, O_RDWR);
  if (fd < 0)
    return; /* no config yet: LiveShell starts with the video on */
  char text[4096];
  const ssize_t n = pread(fd, text, sizeof(text) - 1, 0);
  if (n > 0) {
    text[n] = '\0';
    for (const char *at = text; (at = strstr(at, kOff)) != nullptr; at += sizeof(kOff) - 1) {
      const char after = at[sizeof(kOff) - 1];
      if ((at != text && at[-1] != '\n') || (after != '\n' && after != '\r' && after != '\0'))
        continue; /* not the line itself */
      const bool ok = pwrite(fd, "1", 1, (off_t)(at - text) + (off_t)sizeof(kOff) - 2) == 1;
      logf("homescreen: LiveShell had the video turned off (config.txt): %s",
           ok ? "turned on again before its start" : strerror(errno));
      break;
    }
  }
  close(fd);
}

/* why: "start" (the payload's own start) or "menu" (the switch was turned on in
   Options > PS5 Theme Studio > Tools or in the Studio) */
void zt_ls_start(const char *why) {
  if (!zt_ls_wanted())
    return;
  const int fd = socket(AF_INET, SOCK_STREAM, 0);
  if (fd < 0) {
    logf("homescreen (%s): no socket to check LiveShell: %s", why, strerror(errno));
    return;
  }
  const int err = zt_hh_connect(fd, ZT_LS_PORT, 1500);
  close(fd);
  if (err != ECONNREFUSED) { /* it answers, or the port is unclear: not started twice */
    logf("homescreen (%s): LiveShell %s (:%d), not started", why, err ? "could not be checked" : "is running already",
         ZT_LS_PORT);
    return;
  }
  if (strcmp(why, "menu") == 0)
    zt_ls_saved_on();
  if (!zt_send_elf("LiveShell " ZT_LS_VERSION, zt_ls_elf, (size_t)(zt_ls_elf_end - zt_ls_elf), ZT_LS_SIZE))
    notify("ZhiThemes: LiveShell could not be started (no ELF loader on port %d).", kLoaderPort);
}

/* The live wallpaper's switch while LiveShell runs: the ShellUI (zt_live_set in
   zt_tools.cpp) leaves liveshell_show or liveshell_hide in our folder, and
   LiveShell is told here: /api/on shows the video again, /api/off takes only the
   video away. LiveShell keeps running then. Its other way out (/api/shutdown) ends
   SceShellUI so that the system starts a clean one, and the screen stays black for
   about 20 s until the new home screen has the theme again.
   Asked from here and not from the ShellUI: LiveShell answers /api/off only when
   the Home's thread has let go of the video (about 2 s, it waits up to 8 s), and a
   caller that hangs up before the answer could end LiveShell (plain send(), SIGPIPE
   not ignored there). So the answer is waited for, 15 s at most.
   A request that finds nobody on LiveShell's port is kept for a while: LiveShell
   may be starting (a "hide" right after a "show"), or just gone ("show"). */
void zt_ls_show_tick() {
  for (int show = 0; show < 2; ++show) {
    const std::string ask = std::string(kDir) + (show ? "/liveshell_show" : "/liveshell_hide");
    struct stat sb = {};
    if (stat(ask.c_str(), &sb) != 0)
      continue;
    const long long age = (long long)time(nullptr) - (long long)sb.st_mtime;
    if (age < 0 || age > 60) { /* from before a restart: no longer meant */
      unlink(ask.c_str());
      continue;
    }
    char buf[512];
    size_t got = 0;
    const int err = zt_hh_ask(ZT_LS_PORT, show ? "GET /api/on HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n"
                                               : "GET /api/off HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n",
                              buf, sizeof(buf), &got, 15);
    if (err) {
      if (age < 20)
        continue; /* looked at again in half a second */
      unlink(ask.c_str());
      if (show || err != ECONNREFUSED) /* "hide" and no LiveShell: nothing shows, nothing to say */
        logf("homescreen: live wallpaper %s: LiveShell did not answer on :%d (%s)", show ? "on" : "off", ZT_LS_PORT,
             strerror(err));
      continue;
    }
    unlink(ask.c_str());
    const char *body = strstr(buf, "\r\n\r\n");
    if (strstr(buf, "\"ok\":true"))
      logf("homescreen: live wallpaper %s: LiveShell %s", show ? "on" : "off",
           show ? "shows the video again" : "took the video away and keeps running without it");
    else
      logf("homescreen: live wallpaper %s: LiveShell said '%s'", show ? "on" : "off", body ? body + 4 : buf);
  }
}
"""


# 16. in front of another tool's hook (homeui_js_inject.cpp; tests/test_shared_hook.py runs it)
SHARED_HOOK_FUNCS = r"""
/* PS5 Theme Studio: LiveShell hooks Application.Update and ImageBox.LoadAsync
   too. Its hook is "jmp qword [rip+0]" and the address of its function, as
   ours is: that address is changed to our function, and ours calls theirs.
   Their code is not touched. Taken out again, the address is put back. */
struct SharedHook {
  uint64_t address, mine, theirs;
};
SharedHook g_shared_hooks[4];
int g_shared_count = 0;

/* one locked step: a thread at the jump reads the old address or the new one */
bool shared_swap(uint64_t address, uint64_t from, uint64_t to) {
  unsigned char done = 0;
  __asm__ volatile("lock; cmpxchgq %3, %1; sete %0"
                   : "=q"(done), "+m"(*reinterpret_cast<volatile uint64_t *>(address + 6)),
                     "+a"(from)
                   : "r"(to)
                   : "cc", "memory");
  return done != 0;
}

/* false: not hooked by another tool in that way, or an older theme module is
   still in (it has RunScript, so ours is not in there): zt_hook decides */
bool shared_hook(uint64_t address, void *destination, void **original) {
  static const uint8_t kJump[6] = {0xFF, 0x25, 0, 0, 0, 0};
  if (!address || !g_run_script_orig || g_shared_count >= 4 || !MakeCodeReadable(address, 16) ||
      memcmp(reinterpret_cast<const void *>(address), kJump, sizeof(kJump)) != 0)
    return false;
  uint64_t theirs = 0;
  memcpy(&theirs, reinterpret_cast<const void *>(address + 6), sizeof(theirs));
  const uint64_t mine = reinterpret_cast<uint64_t>(destination);
  if (!theirs || theirs == mine)
    return false;
  memcpy(original, &theirs, sizeof(theirs)); /* before the first call can come */
  if (!shared_swap(address, theirs, mine)) {
    memset(original, 0, sizeof(*original));
    return false;
  }
  g_shared_hooks[g_shared_count++] = {address, mine, theirs};
  zt_log("zhithemes: %#lx is hooked by another tool too (LiveShell?); ours runs first, then theirs",
         (unsigned long)address);
  return true;
}

/* how many went out; one that something else sits on by now stays and only
   passes the calls on */
int shared_unhook() {
  int out = 0;
  for (int i = g_shared_count - 1; i >= 0; --i)
    out += shared_swap(g_shared_hooks[i].address, g_shared_hooks[i].mine, g_shared_hooks[i].theirs) ? 1 : 0;
  return out;
}
"""


# 18. a module that is busy is not "no module" (main.cpp, in place of ask_module() and
# replace_running_module(); tests/test_takeover.py runs them)
ASK_FUNCS = r"""
/* PS5 Theme Studio: how a request to the module ended. Only a refused
   connection says that nobody is there: a busy server does not answer, and
   when a few callers wait already it breaks the next connection. */
enum ZtAsked { ZT_ANSWERED, ZT_NOBODY, ZT_HUNG_UP, ZT_BUSY };

/* One HTTP request to the module in ShellUI; returns the body ("" = no
   answer, nothing listening). PS5 Theme Studio: secs = how long each piece of
   the answer may take (0 = as long as go_on() says so, asked every second). */
std::string ask_module(const char *method, const char *path, int secs = 3, ZtAsked *how = nullptr,
                       bool (*go_on)() = nullptr) {
  ZtAsked end = ZT_BUSY;
  std::string out;
  const int fd = socket(AF_INET, SOCK_STREAM, 0);
  if (fd >= 0) {
    timeval tv = {3, 0};
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
    sockaddr_in addr = {};
    addr.sin_family = AF_INET;
    addr.sin_port = htons(kPort);
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (connect(fd, reinterpret_cast<sockaddr *>(&addr), sizeof(addr)) == 0) {
      char req[160];
      const int n = snprintf(req, sizeof(req),
                             "%s %s HTTP/1.0\r\nContent-Length: 0\r\n\r\n",
                             method, path);
      bool more = send(fd, req, n, MSG_NOSIGNAL) == n;
      for (int waited = 0; more;) {
        pollfd p = {fd, POLLIN, 0};
        const int r = poll(&p, 1, 1000);
        if (r < 0 && errno == EINTR)
          continue;
        if (r == 0) {
          ++waited;
          more = secs ? waited < secs : go_on && go_on();
          continue;
        }
        char buf[512];
        const ssize_t got = r < 0 ? -1 : recv(fd, buf, sizeof(buf), 0);
        if (got > 0)
          out.append(buf, (size_t)got);
        else if (got == 0 && out.empty())
          end = ZT_HUNG_UP;
        more = got > 0;
        waited = 0;
      }
      if (!out.empty())
        end = ZT_ANSWERED;
    } else if (errno == ECONNREFUSED) {
      end = ZT_NOBODY;
    }
    close(fd);
  }
  if (how)
    *how = end;
  const size_t body = out.find("\r\n\r\n");
  return body == std::string::npos ? out : out.substr(body + 4);
}

bool still_the_watcher();
const char *foreign_payload();
int themes_to_install();
int zt_injections(pid_t shellui);

/* PS5 Theme Studio: false when there is nothing to wait for any more: a newer
   payload has taken over, or another HEN was loaded */
bool zt_go_on() { return still_the_watcher() && !foreign_payload(); }

/* PS5 Theme Studio: a module went into this ShellUI before and has not left it.
   When it does not answer it is starting (themes of the Install folder are
   installed first, its port opens last), or it opens its port again */
bool zt_module_in_there() {
  if (zt_injections(onion_find_pid("SceShellUI")) <= 0)
    return false;
  const int fd = open(kLog, O_RDONLY);
  if (fd < 0)
    return false;
  struct stat st = {};
  fstat(fd, &st);
  off_t at = st.st_size > (1 << 20) ? st.st_size - (1 << 20) : 0;
  std::string text;
  char buf[4096];
  for (ssize_t got; (got = pread(fd, buf, sizeof(buf), at)) > 0; at += got)
    text.append(buf, (size_t)got);
  close(fd);
  const size_t began = text.rfind("[boot] ---- module main");
  return began != std::string::npos && text.find("zhithemes: unloaded", began) == std::string::npos;
}

/* PS5 Theme Studio: the ShellUI's number. None = it is restarting: up to 2 min
   for the new one */
pid_t zt_wait_shellui() {
  pid_t pid = onion_find_pid("SceShellUI");
  for (int i = 0; pid <= 0 && i < 120 && zt_go_on(); ++i) {
    usleep(1000 * 1000);
    pid = onion_find_pid("SceShellUI");
  }
  return pid;
}

/* PS5 Theme Studio: the version of the module in ShellUI ("" = none). *busy =
   there is one and it did not answer. With waited, one that is busy or still
   starting is waited for (an upload over a slow network takes minutes), on one
   connection: the ones given up would fill its queue; *waited = that took a
   while. "" and *busy then: zt_go_on() has ended the wait. */
std::string zt_module_version(bool *busy, bool *waited = nullptr) {
  static bool told = false;
  static int starting = 0, pending = 0; /* seconds without a sign of it; themes in the Install folder */
  int silent = 0, hung_up = 0;
  if (waited)
    *waited = false;
  for (;;) {
    ZtAsked how = ZT_NOBODY;
    const std::string version = ask_module("GET", "/version", silent ? 0 : 3, &how, zt_go_on);
    *busy = how == ZT_BUSY || how == ZT_HUNG_UP;
    if (how == ZT_ANSWERED || !waited)
      return version;
    if (how == ZT_NOBODY) {
      const int left = themes_to_install();
      if (left != pending && starting > 1) /* one of them is done: it goes on */
        starting = 1;
      pending = left;
      if (starting >= (left ? 900 : 20) || !zt_module_in_there())
        return "";
      if (!starting++)
        logf("the module put in before does not answer yet, waiting for it");
      *busy = true;
    } else if (how == ZT_HUNG_UP && ++hung_up >= 20) {
      logf("something on :%d hangs up without a word, none of our modules does that", kPort);
      *busy = *waited = false;
      return "";
    } else if (!silent++) {
      logf("the module on :%d is busy with another request, waiting for it", kPort);
    }
    if (!told && (silent || starting > 2)) {
      told = true;
      notify("ZhiThemes is still busy (an upload or an install?).\n"
             "Loading goes on by itself when it is done.");
    }
    *waited = true;
    if (!zt_go_on())
      return "";
    usleep(1000 * 1000);
  }
}
"""

SWAP_FUNCS = r"""
/* A module already in ShellUI leaves (hooks out, port closed). False when
   something answers that cannot leave (an old OnionHEN theme build), or
   (zt_module_waited, PS5 Theme Studio) when it had to be waited for: main()
   then looks at the browser, the ShellUI and other HENs once more. */
bool zt_module_waited = false;
bool replace_running_module() {
  static int hung_up = 0;
  bool busy = false;
  const std::string version = still_the_watcher() ? zt_module_version(&busy, &zt_module_waited) : "";
  if (busy || zt_module_waited || !still_the_watcher()) {
    zt_module_waited = true;
    return false;
  }
  if (version.empty()) {
    logf("no module answering on :%d", kPort);
    return true;
  }
  logf("running module: '%s'", version.c_str());
  wait_still_home();
  if (!still_the_watcher()) { /* the module that answers can be the newer payload's by now */
    zt_module_waited = true;
    return false;
  }
  /* it answers when its video, its downloads and an install have ended: 10 s and more */
  const time_t t0 = time(nullptr);
  ZtAsked how = ZT_BUSY;
  const std::string bye = ask_module("POST", "/quit", 0, &how, zt_go_on);
  const long took = (long)(time(nullptr) - t0);
  logf("quit -> '%s'%s (%ld s)", bye.c_str(), how == ZT_ANSWERED ? "" : " (no answer)", took);
  if (how == ZT_ANSWERED && bye.rfind("bye", 0) != 0)
    return false;
  if (how != ZT_ANSWERED || took > 30) { /* gone all the same? */
    zt_module_waited = how != ZT_HUNG_UP || ++hung_up < 3;
    return false;
  }
  /* the hooks are out when it answers and its thread ends right after;
     the new module's server retries :4444 until the old one closed it.
     Short: the Home must still be still when the new module starts */
  usleep(500 * 1000);
  return true;
}
"""


# 20. a theme is installed beside the others, then takes its place (zt_storage.cpp, before zt_theme_clear();
# tests/test_module_code.py runs it)
STAGE_FUNCS = r"""
/* PS5 Theme Studio: a theme is put together in Themes/.zt-new-<name>/ (names
   with a dot in front are no themes) and takes its place when everything is
   written. The old one is Themes/.zt-old-<name>/ for the moment between the
   two renames; zt_theme_recover() puts it back when the PS5 went off right
   then. */
#define ZT_STAGE_NEW ".zt-new-"
#define ZT_STAGE_OLD ".zt-old-"

/* what was made or renamed in a folder is on the disk */
void sync_dir(const std::string &path) {
  const int fd = open(path.c_str(), O_RDONLY);
  if (fd < 0)
    return;
  fsync(fd);
  close(fd);
}

/* as a theme takes its place: with its folders. (A setting saved while it was
   away has made only the folder and theme.json again.) */
bool theme_whole(const std::string &dir) {
  bool ok = exists(dir + "/theme.json");
  for (const char *k : kThemeKinds)
    ok = ok && exists(dir + "/" + k);
  return ok;
}

/* what the user put into a theme's folder moves along: next to theme.json and
   the folders of its pictures, and in those (kind) the folders and the files
   with a dot in front, which no theme has */
void keep_the_users(const std::string &from, const std::string &to, bool kind) {
  std::vector<std::string> names;
  if (DIR *d = opendir(from.c_str())) {
    while (dirent *e = readdir(d))
      if (strcmp(e->d_name, ".") != 0 && strcmp(e->d_name, "..") != 0)
        names.push_back(e->d_name);
    closedir(d);
  }
  for (const std::string &n : names) {
    struct stat st = {};
    bool own = kind ? n[0] != '.' && (stat((from + "/" + n).c_str(), &st) != 0 || !S_ISDIR(st.st_mode))
                    : n == "theme.json" || n == "theme.json.tmp";
    for (const char *k : kThemeKinds)
      own = own || (!kind && n == k);
    if (!own && !exists(to + "/" + n))
      rename((from + "/" + n).c_str(), (to + "/" + n).c_str());
  }
}

/* Themes/.zt-old-<name>/: back in its place when no theme has taken it. Else
   it goes, without what the user put there. Its theme.json goes first: a rest
   that cannot be deleted is no theme. */
void settle_old(const std::string &name) {
  const std::string base = ZT_THEMES "/", to = base + name, old = base + ZT_STAGE_OLD + name;
  if (!exists(old))
    return;
  if (!theme_whole(to) && exists(old + "/theme.json")) {
    rename((to + "/theme.json").c_str(), (old + "/theme.json").c_str()); /* if there is one, it is newer */
    for (const char *k : kThemeKinds) /* only the empty folders of a theme that is not there */
      rmdir((to + "/" + k).c_str());
    rmdir(to.c_str());
    if (rename(old.c_str(), to.c_str()) == 0)
      zt_logl('W', "storage: theme %s put back (an install was interrupted)", name.c_str());
    else
      zt_logl('W', "storage: theme %s still in %s (errno %d)", name.c_str(), old.c_str(), errno);
    return;
  }
  keep_the_users(old, to, false);
  for (const char *k : kThemeKinds)
    keep_the_users(old + "/" + k, to + "/" + k, true);
  unlink((old + "/theme.json").c_str());
  remove_tree(old);
}

std::string zt_theme_stage(const std::string &name) {
  const std::string stage = ZT_STAGE_NEW + name;
  remove_tree(std::string(ZT_THEMES "/") + stage);
  make_theme_dirs(stage);
  return stage;
}

void zt_theme_unstage(const std::string &stage) { remove_tree(std::string(ZT_THEMES "/") + stage); }

std::string zt_theme_commit(const std::string &stage, const std::string &name, bool replace) {
  const std::string base = ZT_THEMES "/", from = base + stage, to = base + name, old = base + ZT_STAGE_OLD + name;
  if (!zt_theme_name_ok(name))
    return "invalid name";
  for (const char *k : kThemeKinds) {
    if (!exists(from + "/" + k)) /* taken away meanwhile: not a theme without its pictures */
      return "cannot write " + to;
    sync_dir(from + "/" + k);
  }
  sync_dir(from);
  bool there = false;
  {
    /* no setting is saved between the two: it would make the folder again, and the new one could not take its place */
    std::lock_guard<ZtWriteLock> lock(zt_theme_write_lock());
    settle_old(name);
    there = exists(to);
    if (there && !replace)
      return "a theme called " + name + " already exists";
    if (there && rename(to.c_str(), old.c_str()) != 0)
      return "cannot write " + to;
    if (rename(from.c_str(), to.c_str()) != 0) {
      zt_logl('W', "storage: %s not put in its place (errno %d)", to.c_str(), errno);
      if (there)
        rename(old.c_str(), to.c_str());
      return "cannot write " + to;
    }
  }
  sync_dir(ZT_THEMES); /* the new one is there for certain before the old one goes */
  if (there)
    settle_old(name);
  zt_log("storage: theme %s %s", name.c_str(), there ? "replaced" : "added");
  return "";
}

/* only what the functions above have made: <prefix><a theme's name> */
void zt_theme_recover() {
  std::vector<std::string> names;
  if (DIR *d = opendir(ZT_THEMES)) {
    while (dirent *e = readdir(d))
      if (starts(e->d_name, ZT_STAGE_NEW) || starts(e->d_name, ZT_STAGE_OLD))
        names.push_back(e->d_name);
    closedir(d);
  }
  for (const std::string &n : names) {
    const std::string name = n.substr(strlen(ZT_STAGE_NEW));
    if (!zt_theme_name_ok(name))
      continue;
    if (starts(n, ZT_STAGE_OLD)) {
      settle_old(name);
    } else {
      remove_tree(std::string(ZT_THEMES "/") + n);
      zt_log("storage: %s of an interrupted install deleted", n.c_str());
    }
  }
}

"""


# 21. a picture of the cache that is whole (zt_mosaic.cpp, before save_png(); tests/test_module_code.py runs it)
PNG_FUNCS = r"""
/* PS5 Theme Studio: a PNG up to its last chunk (the PS5 went off while it was
   being written: the name is there, the end is not) */
bool png_whole(const char *path) {
  static const unsigned char kEnd[12] = {0, 0, 0, 0, 'I', 'E', 'N', 'D', 0xae, 0x42, 0x60, 0x82};
  unsigned char end[12] = {};
  const int fd = open(path, O_RDONLY);
  if (fd < 0)
    return false;
  const off_t size = lseek(fd, 0, SEEK_END);
  const bool ok = size > 12 && pread(fd, end, sizeof(end), size - 12) == 12 && memcmp(end, kEnd, sizeof(end)) == 0;
  close(fd);
  return ok;
}

"""


# 23. a file of any size, whole (theme_web.cpp, before handle())
WHOLE_FUNCS = r"""
/* PS5 Theme Studio: a file of any size, whole and in pieces; from a thread of
   its own while one is free, as GET /asset does. False = not there or empty. */
bool send_whole(int fd, const std::string &file, const char *type) {
  const int in = open(file.c_str(), O_RDONLY);
  struct stat st = {};
  if (in < 0 || fstat(in, &st) != 0 || !S_ISREG(st.st_mode) || st.st_size <= 0) {
    if (in >= 0)
      close(in);
    return false;
  }
  char head[256];
  const int n = snprintf(head, sizeof(head),
                         "HTTP/1.0 200 OK\r\n"
                         "Content-Type: %s\r\n"
                         "Content-Length: %lld\r\n"
                         "Cache-Control: no-store\r\n"
                         "Connection: close\r\n\r\n",
                         type, (long long)st.st_size);
  auto *job = new AssetJob{fd, in, n > 0 ? std::string(head, (size_t)n) : std::string()};
  pthread_t t;
  pthread_mutex_lock(&g_asset_lock);
  const bool room = st.st_size > (1 << 20) && g_asset_clients < 4; /* a small one is sent at once */
  if (room)
    ++g_asset_clients;
  pthread_mutex_unlock(&g_asset_lock);
  if (room && pthread_create(&t, nullptr, asset_client, job) == 0) {
    pthread_detach(t);
    g_fd_taken = true;
    return true;
  }
  if (room) {
    pthread_mutex_lock(&g_asset_lock);
    --g_asset_clients;
    pthread_mutex_unlock(&g_asset_lock);
  }
  job->fd = -1; /* sent here; the server thread closes fd */
  asset_send(fd, *job);
  delete job;
  return true;
}

"""


def patch(path, old, new, done=None, count=1):
    """old -> new, exactly `count` times. `done`: text only the patched file has, for a patch whose
    new text still contains the old one (then "old not in data" cannot tell that it is in)."""
    with open(path, "rb") as f:
        data = f.read()
    if (done is not None and done in data) or (done is None and new in data and old not in data):
        print("  already patched:", os.path.relpath(path))
        return
    n = data.count(old)
    if n != count:
        sys.exit("ERROR: %s: expected exactly %d occurrence(s) of %r, found %d" % (path, count, old, n))
    with open(path, "wb") as f:
        f.write(data.replace(old, new, count))
    print("  patched:", os.path.relpath(path))


def patch_block(path, first, after, new, done):
    """Everything from `first` up to (not with) `after` -> new; both have to be there exactly once."""
    with open(path, "rb") as f:
        data = f.read()
    if done in data:
        print("  already patched:", os.path.relpath(path))
        return
    for mark in (first, after):
        if data.count(mark) != 1:
            sys.exit("ERROR: %s: expected exactly 1 occurrence of %r, found %d" % (path, mark, data.count(mark)))
    start, end = data.index(first), data.index(after)
    if end < start:
        sys.exit("ERROR: %s: %r comes before %r" % (path, after, first))
    with open(path, "wb") as f:
        f.write(data[:start] + new + data[end:])
    print("  patched:", os.path.relpath(path))


def write_file(path, data):
    """A new file of this edition (written again only when it differs)."""
    if os.path.exists(path):
        with open(path, "rb") as f:
            if f.read() == data:
                print("  already written:", os.path.relpath(path))
                return
    with open(path, "wb") as f:
        f.write(data)
    print("  written:", os.path.relpath(path))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    tree = os.path.abspath(sys.argv[1])
    src = os.path.join(tree, "src", "source")

    brand = os.path.join(src, "shellui", "include", "zt_brand.hpp")
    rel = studio_release
    patch(brand,
          b'#define ZT_VERSION "%s"' % rel.BASE_VERSION.encode(),
          b'#define ZT_VERSION "%s" /* PS5 Theme Studio (build/studio_release.py) */\n'
          b'#define ZT_BASE_VERSION "%s" /* the ZhiThemes version it is based on */'
          % (rel.VERSION.encode(), rel.BASE_VERSION.encode()))
    patch(brand,
          b'#define ZT_BUILD 451',
          b'#define ZT_BUILD %d /* PS5 Theme Studio builds: %d and up */' % (rel.BUILD, rel.FIRST_BUILD))
    patch(brand,
          b'#define ZT_EDITION (ZT_DIAG ? " diag" : "")',
          b'/* modified version (NOTICE, GPL-3.0 section 7(b)): says so wherever the name is printed */\n'
          b'#define ZT_MODIFIED_NOTE "(modified: PS5 Theme Studio, based on ZhiThemes " ZT_BASE_VERSION ")"\n'
          b'#define ZT_EDITION (ZT_DIAG ? " diag " ZT_MODIFIED_NOTE : " " ZT_MODIFIED_NOTE)')

    # own system icons in the Control Centre: its app and the cards in it get theme.js too (theme.js: ICON_APP,
    # icons only), and only for a theme that has icons of its own. Both apps run since the sign-in, so a theme
    # change loads them again, like the Settings, but only when their icons change.
    inject_cpp = os.path.join(src, "shellui", "src", "homeui_js_inject.cpp")
    patch(inject_cpp,
          b'    {"NPXS40025", "trophy"},   /* rnps-trophy: Trophies (screen map only) */\n',
          b'    {"NPXS40025", "trophy"},   /* rnps-trophy: Trophies (screen map only) */\n'
          b'    {"NPXS40003", "control"},  /* rnps-control-center: system icons only */\n'
          b'    {"NPXS40036", "cards"},    /* rnps-action-cards, in the Control Centre: system icons only */\n',
          done=b'"NPXS40003", "control"')
    patch(inject_cpp,
          b'void eval_theme(MonoObject *self, const char *app, unsigned hub_id = 0) {\n',
          b'/* PS5 Theme Creator edition: own system icons in the Control Centre.\n'
          b'   The icons the running Control Centre was started with ("" = none, or\n'
          b'   started before this module), as theme + sysIcons value. */\n'
          b'std::mutex g_control_lock;\n'
          b'std::string g_control_icons;\n'
          b'std::string control_icons_wanted() {\n'
          b'  if (zt_stock_on())\n'
          b'    return "";\n'
          b'  const std::string icons = theme_string(zt_theme_read(), "sysIcons");\n'
          b'  return icons.empty() ? "" : zt_theme_name() + "|" + icons;\n'
          b'}\n'
          b'/* the Control Centre or its cards start: true = with theme.js */\n'
          b'bool control_starts(const char *app) {\n'
          b'  const std::string icons = control_icons_wanted();\n'
          b'  if (strcmp(app, "control") == 0) {\n'
          b'    std::lock_guard<std::mutex> lock(g_control_lock);\n'
          b'    g_control_icons = icons;\n'
          b'  }\n'
          b'  if (icons.empty())\n'
          b'    zt_log("js: no own system icons in the theme; %s left stock", app);\n'
          b'  return !icons.empty();\n'
          b'}\n\n'
          b'void eval_theme(MonoObject *self, const char *app, unsigned hub_id = 0) {\n'
          b'  if ((strcmp(app, "control") == 0 || strcmp(app, "cards") == 0) && !control_starts(app))\n'
          b'    return;\n',
          done=b'bool control_starts(const char *app) {')
    patch(inject_cpp,
          b'std::string theme_script() { return merged_script(); }\n',
          b'std::string theme_script() { return merged_script(); }\n\n'
          b'/* PS5 Theme Creator edition: does the running Control Centre show other\n'
          b'   system icons than the theme in use wants? (mono_runtime.cpp) */\n'
          b'bool zt_control_icons_stale() {\n'
          b'  const std::string icons = control_icons_wanted();\n'
          b'  std::lock_guard<std::mutex> lock(g_control_lock);\n'
          b'  return icons != g_control_icons;\n'
          b'}\n',
          done=b'bool zt_control_icons_stale() {')
    # 16. LiveShell hooks two of our functions too: go in front of it instead of staying out
    patch(inject_cpp,
          b'bool theme_hook(uint64_t address, void *destination, void **original) {\n'
          b'  return zt_hook(address, destination, original);\n'
          b'}\n',
          b'bool theme_hook(uint64_t address, void *destination, void **original) {\n'
          b'  return zt_hook(address, destination, original);\n'
          b'}\n\n'
          b'namespace {\n' + SHARED_HOOK_FUNCS.strip("\n").encode() + b'\n} // namespace\n\n'
          b'bool theme_hook_shared(uint64_t address, void *destination, void **original) {\n'
          b'  return shared_hook(address, destination, original) || zt_hook(address, destination, original);\n'
          b'}\n',
          done=b'bool theme_hook_shared(uint64_t address')
    patch(inject_cpp,
          b'  *hooks = active;\n',
          b'  *hooks = active + g_shared_count;\n')
    patch(inject_cpp,
          b'  int reverted = 0;\n'
          b'  for (int i = g_hook_count - 1; i >= 0; --i)\n'
          b'    reverted += RevertDetour(&g_hooks[i]) ? 1 : 0;\n'
          b'  zt_log("zhithemes: unloaded, %d of %d hooks reverted", reverted,\n'
          b'                 g_hook_count);\n',
          b'  int reverted = shared_unhook();\n'
          b'  for (int i = g_hook_count - 1; i >= 0; --i)\n'
          b'    reverted += RevertDetour(&g_hooks[i]) ? 1 : 0;\n'
          b'  zt_log("zhithemes: unloaded, %d of %d hooks reverted", reverted,\n'
          b'                 g_hook_count + g_shared_count);\n')
    patch(inject_cpp,
          b'bool theme_hook(uint64_t, void *, void **) { return false; }\n',
          b'bool theme_hook(uint64_t, void *, void **) { return false; }\n'
          b'bool theme_hook_shared(uint64_t, void *, void **) { return false; }\n',
          done=b'bool theme_hook_shared(uint64_t, void *, void **) { return false; }')
    patch(os.path.join(src, "shellui", "include", "homeui_js_inject.hpp"),
          b'bool theme_hook(uint64_t address, void *destination, void **original);\n',
          b'bool theme_hook(uint64_t address, void *destination, void **original);\n'
          b'/* PS5 Theme Studio: the same for a function LiveShell hooks too */\n'
          b'bool theme_hook_shared(uint64_t address, void *destination, void **original);\n',
          done=b'bool theme_hook_shared(')
    patch(os.path.join(src, "shellui", "src", "prx.cpp"),
          b'                    theme_hook(update, reinterpret_cast<void *>(&ZT_OnRender_Hook),\n'
          b'                               reinterpret_cast<void **>(&g_zt_render_orig));\n',
          b'                    theme_hook_shared(update, reinterpret_cast<void *>(&ZT_OnRender_Hook),\n'
          b'                                      reinterpret_cast<void **>(&g_zt_render_orig));\n')
    patch(os.path.join(src, "shellui", "src", "zt_native_theme.cpp"),
          b'                  theme_hook(at, reinterpret_cast<void *>(&BoxLoad_Hook),\n'
          b'                             reinterpret_cast<void **>(&g_box_orig));\n',
          b'                  theme_hook_shared(at, reinterpret_cast<void *>(&BoxLoad_Hook),\n'
          b'                                    reinterpret_cast<void **>(&g_box_orig));\n')
    mono_cpp = os.path.join(src, "shellui", "src", "mono_runtime.cpp")
    patch(mono_cpp,
          b'long theme_idle_ms(); /* homeui_js_inject.cpp: ms the Home focus has been still, -1 = unknown */\n',
          b'long theme_idle_ms(); /* homeui_js_inject.cpp: ms the Home focus has been still, -1 = unknown */\n'
          b'bool zt_control_icons_stale(); /* homeui_js_inject.cpp: the Control Centre shows other icons than the theme */\n',
          done=b'bool zt_control_icons_stale();')
    patch(mono_cpp,
          b'  static long long last_reload = 0;\n'
          b'  if (!g_hub_reload_pending.load(std::memory_order_acquire) &&\n'
          b'      !g_home_reload_pending.load(std::memory_order_acquire))\n'
          b'    return;\n',
          b'  static long long last_reload = 0;\n'
          b'#if defined(ZHITHEMES) && ZHITHEMES\n'
          b'  /* PS5 Theme Creator edition: the Control Centre and its cards load again\n'
          b'     4 s after the Home, on their own, and only when their icons change */\n'
          b'  static bool control_due = false;\n'
          b'#endif\n'
          b'  if (!g_hub_reload_pending.load(std::memory_order_acquire) &&\n'
          b'      !g_home_reload_pending.load(std::memory_order_acquire)) {\n'
          b'#if defined(ZHITHEMES) && ZHITHEMES\n'
          b'    if (control_due && reload_now_ms() - last_reload >= 4000) {\n'
          b'      control_due = false;\n'
          b'      if (zt_control_icons_stale()) {\n'
          b'        last_reload = reload_now_ms();\n'
          b'        zt_logl(\'I\', "reload: Control Centre, for its system icons");\n'
          b'        ReloadRNPSApp("NPXS40003");\n'
          b'        ReloadRNPSApp("NPXS40036");\n'
          b'      }\n'
          b'    }\n'
          b'#endif\n'
          b'    return;\n'
          b'  }\n',
          done=b'static bool control_due = false;')
    patch(mono_cpp,
          b'  zt_log_reload_done();\n#endif\n',
          b'  zt_log_reload_done();\n'
          b'  control_due = true;\n#endif\n',
          done=b'control_due = true;')

    main_cpp = os.path.join(src, "zhithemes", "source", "main.cpp")
    # 2. the start notification: PS5 Theme Studio, in the PS5's system language
    patch(main_cpp,
          b'int sceKernelSendNotificationRequest(int, void *, size_t, int);\n}\n',
          b'int sceKernelSendNotificationRequest(int, void *, size_t, int);\n'
          b'int sceSystemServiceParamGetInt(int, int *); /* PS5 Theme Creator edition: system language */\n'
          b'}\n')
    patch(main_cpp, START_OLD.encode('utf-8'), START_NEW.encode('utf-8'))
    patch(main_cpp,
          b'std::string install_staged() {\n  const std::string st = state();',
          b'std::string install_staged() {\n'
          b'  /* PS5 Theme Creator edition: only a PS5 Theme Studio build (an update a ZhiThemes\n'
          b'     module left here is removed, never installed) */\n'
          b'  if (atoi(kv(state(), "staged_build").c_str()) < %d) {\n'
          b'    logf("update: the staged update is not a PS5 Theme Studio build, removed");\n'
          b'    state_set({{"staged_version", ""}, {"staged_build", ""}, {"staged_from_version", ""},\n'
          b'               {"staged_from_build", ""}, {"staged_mode", ""}});\n'
          b'    unlink(upd("staged.elf").c_str());\n'
          b'    return "";\n'
          b'  }\n'
          b'  const std::string st = state();' % studio_release.FIRST_BUILD)
    patch(main_cpp,
          b'    if (low.rfind("zhithemes", 0) != 0 || low.size() < 5 ||',
          b'    if ((low.rfind("zhithemes", 0) != 0 && low.rfind("ps5-theme-studio", 0) != 0) || low.size() < 5 ||')
    # several entries: this edition's own first (PS5-Theme-Studio-*, then ZhiThemes-Creator*), an upstream
    # ZhiThemes entry only when there is no other; else an update could replace upstream's ELF
    patch(main_cpp,
          b'  std::string best_at;\n  while (dirent *e = readdir(d)) {',
          b'  std::string best_at;\n  int best_rank = -1; /* PS5 Theme Studio: its own entries first */\n'
          b'  while (dirent *e = readdir(d)) {')
    patch(main_cpp,
          b'    const std::string at = json_str(meta, "installed_at");\n'
          b'    if (dir.empty() || at > best_at) {\n'
          b'      dir = here;\n'
          b'      file = f;\n'
          b'      best_at = at;\n',
          b'    const std::string at = json_str(meta, "installed_at");\n'
          b'    const int rank = low.rfind("ps5-theme-studio", 0) == 0 ? 2 : low.rfind("zhithemes-creator", 0) == 0 ? 1 : 0;\n'
          b'    if (dir.empty() || rank > best_rank || (rank == best_rank && at > best_at)) {\n'
          b'      dir = here;\n'
          b'      file = f;\n'
          b'      best_at = at;\n'
          b'      best_rank = rank;\n')
    patch(main_cpp,
          b'  const std::string name = "ZhiThemes-" + safe + ".elf";',
          b'  const std::string name = "PS5-Theme-Studio-" + safe + ".elf"; /* PS5 Theme Creator edition */')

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

    # 8. every other notification in the PS5's system language, named "PS5 Theme Studio"
    #    (the table: creator_notify_texts.py; a message it does not know is sent unchanged)
    write_file(os.path.join(src, "shellui", "include", "zt_notify_i18n.hpp"),
               creator_notify_texts.header().encode("utf-8"))
    patch(main_cpp,
          b'#include "../../shellui/include/zt_brand.hpp"\n',
          b'#include "../../shellui/include/zt_brand.hpp"\n'
          b'#include "../../shellui/include/zt_notify_i18n.hpp" /* PS5 Theme Creator edition */\n',
          done=b'#include "../../shellui/include/zt_notify_i18n.hpp"')
    patch(main_cpp,
          b'  vsnprintf(req.message, sizeof(req.message), fmt, ap);\n'
          b'  va_end(ap);\n'
          b'  sceKernelSendNotificationRequest(0, &req, sizeof(req), 0);\n',
          b'  vsnprintf(req.message, sizeof(req.message), fmt, ap);\n'
          b'  va_end(ap);\n'
          b'  { /* PS5 Theme Creator edition: in the PS5\'s system language (zt_notify_i18n.hpp) */\n'
          b'    int sys_lang = 1;\n'
          b'    if (sceSystemServiceParamGetInt(1, &sys_lang) < 0)\n'
          b'      sys_lang = 1;\n'
          b'    const std::string text = zt_i18n::text(req.message, sys_lang);\n'
          b'    snprintf(req.message, sizeof(req.message), "%s", text.c_str());\n'
          b'  }\n'
          b'  sceKernelSendNotificationRequest(0, &req, sizeof(req), 0);\n')
    install = os.path.join(src, "shellui", "src", "zt_install.cpp")
    patch(install,
          b'#include "external_symbols.hpp"\n',
          b'#include "external_symbols.hpp"\n'
          b'#include "zt_notify_i18n.hpp" /* PS5 Theme Creator edition */\n',
          done=b'#include "zt_notify_i18n.hpp"')
    # tell() and menu_tell(): the same line twice
    patch(install,
          b'  snprintf(req.message, sizeof(req.message), "ZhiThemes: %s", text.c_str());\n',
          b'  int sys_lang = 1; /* PS5 Theme Creator edition: in the PS5\'s system language */\n'
          b'  if (!sceSystemServiceParamGetInt || sceSystemServiceParamGetInt(1, &sys_lang) < 0)\n'
          b'    sys_lang = 1;\n'
          b'  snprintf(req.message, sizeof(req.message), "%s", zt_i18n::prefixed(text, sys_lang).c_str());\n',
          count=2)
    # the pictures of sysIcons ('search=my.png;power=other.png') go into a .ztheme made on the PS5 too
    # (the same rules as sys_icon_files() in app/studiolib/theme_text.py and sysIconMap() in theme.js)
    patch(install,
          b'/* the editor\'s packUsed: is the field\'s picture / video shown? */\n',
          b'/* PS5 Theme Creator edition: the picture files of a sysIcons value */\n'
          b'std::vector<std::string> sys_icon_files(const std::string &v) {\n'
          b'  std::vector<std::string> names, files;\n'
          b'  auto trim = [](const std::string &s) {\n'
          b'    const size_t a = s.find_first_not_of(" \\t"), b = s.find_last_not_of(" \\t");\n'
          b'    return a == std::string::npos ? std::string() : s.substr(a, b - a + 1);\n'
          b'  };\n'
          b'  size_t at = 0;\n'
          b'  while (at <= v.size()) {\n'
          b'    size_t end = v.find(\';\', at);\n'
          b'    if (end == std::string::npos)\n'
          b'      end = v.size();\n'
          b'    const std::string part = v.substr(at, end - at);\n'
          b'    at = end + 1;\n'
          b'    const size_t eq = part.find(\'=\');\n'
          b'    if (eq == std::string::npos)\n'
          b'      continue;\n'
          b'    const std::string id = trim(part.substr(0, eq)), file = trim(part.substr(eq + 1));\n'
          b'    bool ok = !id.empty() && id.size() <= 80 && name_ok(file) && ends_any(file, {".png", ".jpg", ".jpeg"});\n'
          b'    for (char c : id)\n'
          b'      ok = ok && ((c >= \'a\' && c <= \'z\') || (c >= \'0\' && c <= \'9\') || c == \'_\');\n'
          b'    if (!ok || std::find(names.begin(), names.end(), id) != names.end())\n'
          b'      continue;\n'
          b'    names.push_back(id);\n'
          b'    if (std::find(files.begin(), files.end(), file) == files.end())\n'
          b'      files.push_back(file);\n'
          b'  }\n'
          b'  return files;\n'
          b'}\n'
          b'\n'
          b'/* the editor\'s packUsed: is the field\'s picture / video shown? */\n',
          done=b'std::vector<std::string> sys_icon_files(')
    patch(install,
          b'      else if (pack_font(k) && std::find(fonts.begin(), fonts.end(), v) != fonts.end()) {\n',
          b'      else if (k == "sysIcons") {\n'
          b'        for (const std::string &f : sys_icon_files(v))\n'
          b'          add("icons", f);\n'
          b'      } else if (pack_font(k) && std::find(fonts.begin(), fonts.end(), v) != fonts.end()) {\n',
          done=b'k == "sysIcons"')

    # 9. another HEN loaded after this one: our module leaves before the other one's goes in
    patch(main_cpp,
          b'\nint main() {\n',
          GUARD_FUNCS.encode('utf-8') + b'\nint main() {\n',
          done=b'bool zt_wait_watching_hens(int ms) {')
    patch(main_cpp,
          b'  for (;;) {\n    sleep(3);\n    if (!still_the_watcher()) {',
          b'  for (;;) {\n'
          b'    /* PS5 Theme Creator edition: the 3 s wait also watches for another HEN */\n'
          b'    if (zt_wait_watching_hens(3000))\n'
          b'      return 0;\n'
          b'    if (!still_the_watcher()) {',
          done=b'the 3 s wait also watches for another HEN')

    # 3. the updater: PS5 Theme Studio's repository, key and signed text
    upd = os.path.join(src, "shellui", "src", "zt_update.cpp")
    patch(upd,
          b'constexpr const char *kManifestUrl = "https://raw.githubusercontent.com/itsRealZhi/ZhiThemes/main/update/latest.json";\n'
          b'constexpr const char *kDownloadPrefix = "https://github.com/itsRealZhi/ZhiThemes/releases/download/";\n',
          b'/* PS5 Theme Creator edition: PS5 Theme Studio\'s repository (build/studio_release.py) */\n'
          b'constexpr const char *kManifestUrl = "%s";\n'
          b'constexpr const char *kDownloadPrefix = "%s";\n'
          % (rel.MANIFEST_URL.encode(), rel.DOWNLOAD_PREFIX.encode()))
    key = rel.public_key(os.path.dirname(os.path.abspath(__file__)))
    key_c = b", ".join(b"0x%02x" % k for k in key)
    patch(upd,
          b'/* the author\'s update key (Ed25519, public half); the private half signs\n'
          b'   update/latest.json and never leaves the author\'s PC */\n'
          b'const unsigned char kUpdateKey[32] = {0x42, 0x82, 0xe1, 0xcb, 0x90, 0xf6, 0x0f, 0xb6, 0x46, 0x87, 0x68,\n'
          b'                                      0x2d, 0x35, 0x01, 0x0e, 0x25, 0x33, 0xe3, 0xe8, 0x80, 0x54, 0x64,\n'
          b'                                      0xd2, 0xd9, 0xd3, 0xc7, 0x87, 0xc9, 0x61, 0x8c, 0x8b, 0x6c};\n',
          b'/* PS5 Theme Creator edition: PS5 Theme Studio\'s update key (Ed25519, public half,\n'
          b'   build/update_public_key.txt); the private half signs update/latest.json and\n'
          b'   never leaves the publisher\'s PC */\n'
          b'const unsigned char kUpdateKey[32] = {%s};\n' % key_c)
    patch(upd,
          b'  return "ZhiThemes-update\\n" + l.version',
          b'  return "%s\\n" + l.version' % rel.SIGNED_TAG.encode())
    patch(upd,
          b'"the update information is not signed by ZhiThemes\' author"',
          b'"the update information is not signed by PS5 Theme Studio"')


    # 10. the Options menu opens the PS5 web browser (Tools > Editor, About)
    patch(prx,
          b'// Globals (referenced by other shellui translation units)\n'
          b'// ---------------------------------------------------------------------------\n'
          b'\n',
          b'// Globals (referenced by other shellui translation units)\n'
          b'// ---------------------------------------------------------------------------\n'
          b'\n'
          b'/* PS5 Theme Creator edition: the PS5 web browser (zt_tools.cpp), looked up with the rest */\n'
          b'int (*zt_launch_web_browser)(const char *uri, void *param) = nullptr;\n',
          done=b'int (*zt_launch_web_browser)(const char *uri, void *param) = nullptr;')
    patch(prx,
          b'  KERNEL_DLSYM(system_service, sceSystemServiceGetAppTitleId);\n',
          b'  KERNEL_DLSYM(system_service, sceSystemServiceGetAppTitleId);\n'
          b'  { /* PS5 Theme Creator edition: the PS5 web browser (Options menu > Tools > Editor, About) */\n'
          b'    void* sceSystemServiceLaunchWebBrowser = nullptr; /* local: check_dlsym.py knows this form */\n'
          b'    KERNEL_DLSYM(system_service, sceSystemServiceLaunchWebBrowser);\n'
          b'    zt_launch_web_browser = reinterpret_cast<int (*)(const char *, void *)>(sceSystemServiceLaunchWebBrowser);\n'
          b'    if (!zt_launch_web_browser)\n'
          b'      LOG_ERROR("Failed to resolve sceSystemServiceLaunchWebBrowser");\n'
          b'  }\n',
          done=b'zt_launch_web_browser = reinterpret_cast')
    tools = os.path.join(src, "shellui", "src", "zt_tools.cpp")
    patch(tools,
          b'std::string zt_tool_run(const std::string &tool, void (*reload)()) {\n',
          BROWSER_FUNCS.encode('utf-8') +
          b'std::string zt_tool_run(const std::string &tool, void (*reload)()) {\n'
          b'  if (tool == "opengithub") /* PS5 Theme Creator edition: About */\n'
          b'    return zt_open_browser("%s");\n'
          b'  if (tool == "openeditor") { /* PS5 Theme Creator edition: Tools > Editor */\n'
          b'    char ip[ONION_NET_IP_ADDRESS_SIZE] = {};\n'
          b'    const bool net = onion_net_get_ip_address(ip, sizeof(ip)) == ONION_NET_IP_OK;\n'
          b'    return zt_open_browser(std::string("http://") + (net ? ip : "127.0.0.1") + ":4444");\n'
          b'  }\n' % rel.HOMEPAGE.encode(),
          done=b'static std::string zt_open_browser(')

    # 15. the number in watcher.pid can belong to another program after a restart of the PS5
    patch(main_cpp,
          b'\nvoid stop_previous_watcher() {\n',
          WATCHER_FUNCS.encode('utf-8') + b'void stop_previous_watcher() {\n',
          done=b'bool zt_is_old_watcher(pid_t pid) {')
    patch(main_cpp,
          b'    if (old > 1 && old != getpid() && kill(old, 0) == 0) {\n',
          b'    if (old > 1 && old != getpid() && kill(old, 0) == 0 && zt_is_old_watcher(old)) {\n')
    patch(main_cpp,
          b'    const int n = snprintf(buf, sizeof(buf), "%d", getpid());\n'
          b'    (void)write(out, buf, n);\n'
          b'    close(out);\n'
          b'  }\n',
          b'    const int n = snprintf(buf, sizeof(buf), "%d", getpid());\n'
          b'    (void)write(out, buf, n);\n'
          b'    close(out);\n'
          b'  }\n'
          b'  if (zt_left_alone) /* PS5 Theme Studio: it can be an earlier start with another name after all. It stops by\n'
          b'                        itself; an injection it has begun ends first, so that this one sees its module */\n'
          b'    sleep(3);\n',
          done=b'  if (zt_left_alone) /* PS5 Theme Studio')

    # 14. a second try when the module does not go in, and which step failed
    injector = os.path.join(src, "libNineS", "src", "injector.c")
    patch(injector,
          b'int inject_elf(struct proc* proc, void* elf)\n{\n',
          b'/* PS5 Theme Creator edition: the step the last inject_elf() stopped at ("" = it went in) and\n'
          b' * its errno, for the payload\'s log and its second try (zt_inject_twice in main.cpp) */\n'
          b'const char *zt_inject_step = "";\n'
          b'int zt_inject_errno = 0;\n'
          b'\n'
          b'int inject_elf(struct proc* proc, void* elf)\n{\n'
          b'    zt_inject_step = "arguments";\n'
          b'    zt_inject_errno = 0;\n',
          done=b'const char *zt_inject_step = "";')
    patch(injector, b'        status = false;\n', b'        zt_inject_errno = errno;\n        status = false;\n',
          done=b'        zt_inject_errno = errno;\n', count=10)
    for step, before in (("attach", b'    if (pt_attach(proc->pid) < 0)\n    {\n        LOG_ERROR("Error attaching into PID: '),
                         ("load", b'    LOG_DEBUG("[+] Loading ELF on %d...[+]", proc->pid);\n'),
                         ("arguments of the module", b'    LOG_DEBUG("[+] Allocating payload args on %d...[+]", proc->pid);\n'),
                         ("start code", b'    uint64_t bootstrap = pt_mmap(proc->pid, 0, shellcode_size, '),
                         ("start", b'    LOG_DEBUG("[+] Triggering entrypoint... [+]");\n')):
        line = b'    zt_inject_step = "%s";\n' % step.encode()
        patch(injector, before, line + before, done=line)
    patch(injector,
          b'exit:\n    if (ptrace_authid_changed)\n',
          b'exit:\n    if (status)\n        zt_inject_step = "";\n    if (ptrace_authid_changed)\n',
          done=b'        zt_inject_step = "";\n')
    patch(os.path.join(src, "libNineS", "src", "main.c"),
          b'        if (!(success = inject_elf(target_proc, elf)))\n'
          b'            notify_send("ELF failed to inject!");\n',
          b'        /* PS5 Theme Creator edition: no notification here, the payload tries once more first\n'
          b'         * (zt_inject_twice in main.cpp) and says it when that failed too */\n'
          b'        success = inject_elf(target_proc, elf);\n')
    patch(main_cpp,
          b'bool Inject_Toolbox(int pid, uint8_t *elf);\n',
          b'bool Inject_Toolbox(int pid, uint8_t *elf);\n'
          b'extern const char *zt_inject_step; /* PS5 Theme Creator edition: injector.c */\n'
          b'extern int zt_inject_errno;\n',
          done=b'extern const char *zt_inject_step;')
    patch(main_cpp,
          b'  /* diagnostic build: is that ShellUI running, stuck or stopped afterwards */\n',
          b'  if (!ok) /* PS5 Theme Creator edition */\n'
          b'    logf("injection: stopped at the step \'%s\': errno %d (%s)", zt_inject_step, zt_inject_errno,\n'
          b'         strerror(zt_inject_errno));\n'
          b'  /* diagnostic build: is that ShellUI running, stuck or stopped afterwards */\n',
          done=b'    logf("injection: stopped at the step \'%s\'')
    patch(main_cpp,
          b'\nint main() {\n',
          RETRY_FUNCS.encode('utf-8') + b'\nint main() {\n',
          done=b'int zt_inject_twice(pid_t shellui, const char *when) {')
    patch(main_cpp,
          b'  const int loads = inject(shellui);\n',
          b'  const int loads = zt_inject_twice(shellui, "start"); /* PS5 Theme Creator edition */\n')
    patch(main_cpp,
          b'    (void)inject(shellui);\n',
          b'    /* PS5 Theme Creator edition: once more when it failed, and said when that failed too */\n'
          b'    if (!zt_inject_twice(shellui, "restart") && still_the_watcher() &&\n'
          b'        onion_find_pid("SceShellUI") == shellui && !foreign_payload())\n'
          b'      notify("ZhiThemes: injection failed");\n')

    # 11. Home Screen Manager and LiveShell come with the payload (build/homescreen_bundle.py writes the header)
    patch(main_cpp,
          b'#include "../../shellui/include/zt_notify_i18n.hpp" /* PS5 Theme Creator edition */\n',
          b'#include "../../shellui/include/zt_notify_i18n.hpp" /* PS5 Theme Creator edition */\n'
          b'#include "zt_homescreen_elf.hpp" /* PS5 Theme Creator edition: Home Screen Manager, LiveShell */\n',
          done=b'#include "zt_homescreen_elf.hpp"')
    patch(main_cpp,
          b'\nint main() {\n',
          HH_FUNCS.encode('utf-8') + b'\nint main() {\n',
          done=b'bool zt_hh_start(const char *why) {')
    patch(main_cpp,
          b'  /* ShellUI restarts (rest mode, crashes): inject again into the new one.',
          b'  /* PS5 Theme Creator edition: Home Screen Manager, once the theme is in (it opens\n'
          b'     the browser on some starts, and the injection waits while the browser is open),\n'
          b'     then LiveShell; the ELF loader gets a moment between the two */\n'
          b'  zt_ls_adopt();\n'
          b'  if (zt_hh_start("start") && zt_ls_wanted())\n'
          b'    sleep(2);\n'
          b'  zt_ls_start("start");\n'
          b'\n'
          b'  /* ShellUI restarts (rest mode, crashes): inject again into the new one.',
          done=b'  if (zt_hh_start("start") && zt_ls_wanted())\n')
    patch(main_cpp,
          b'    if (zt_wait_watching_hens(3000))\n'
          b'      return 0;\n',
          b'    /* PS5 Theme Creator edition: the 3 s wait in six parts, so that the live\n'
          b'       wallpaper\'s switch is answered within half a second */\n'
          b'    for (int zt_part = 0; zt_part < 6; ++zt_part) {\n'
          b'      if (zt_wait_watching_hens(500))\n'
          b'        return 0;\n'
          b'      zt_ls_show_tick();\n'
          b'    }\n'
          b'    /* PS5 Theme Creator edition: Options > Tools (or the Studio) turned Home Screen\n'
          b'       Manager or the live wallpaper on */\n'
          b'    for (int which = 0; which < 2; ++which) {\n'
          b'      const std::string ask = std::string(kDir) + (which ? "/liveshell_start" : "/homehider_start");\n'
          b'      struct stat sb = {};\n'
          b'      if (stat(ask.c_str(), &sb) == 0) {\n'
          b'        static bool told = false; /* removed first: one answer per request */\n'
          b'        if (unlink(ask.c_str()) == 0) {\n'
          b'          if (which)\n'
          b'            zt_ls_start("menu");\n'
          b'          else\n'
          b'            zt_hh_start("menu");\n'
          b'        } else if (!told) {\n'
          b'          told = true;\n'
          b'          logf("homescreen: cannot remove %s: %s", ask.c_str(), strerror(errno));\n'
          b'        }\n'
          b'      }\n'
          b'    }\n',
          done=b'            zt_hh_start("menu");\n')

    # the menu: Tools > "Home Screen Manager: <address>", "Start Home Screen Manager too: on/off" and
    # "Live wallpaper (LiveShell): on/off" (app/theme.js)
    patch(tools,
          b'#include <vector>\n',
          b'#include <vector>\n'
          b'#include <arpa/inet.h> /* PS5 Theme Creator edition: is Home Screen Manager running? */\n'
          b'#include <netinet/in.h>\n'
          b'#include <poll.h>\n'
          b'#include <sys/socket.h>\n'
          b'#include <sys/time.h>\n',
          done=b'#include <arpa/inet.h> /* PS5 Theme Creator edition')
    patch(tools,
          b'std::string zt_tools_json() {\n',
          b'/* PS5 Theme Creator edition: Home Screen Manager (lazyboy6791, the successor of\n'
          b'   Home Hider) and LiveShell (ZiZc3) come with the payload. Asked on the Home\'s\n'
          b'   thread when the Options menu opens: short waits only, the connect included. */\n'
          b'#ifndef MSG_NOSIGNAL\n'
          b'#define MSG_NOSIGNAL 0x20000 /* FreeBSD: no SIGPIPE when the other side has gone */\n'
          b'#endif\n'
          b'/* one request to 127.0.0.1:port: 0 nobody listens, 1 connected (the answer\'s\n'
          b'   first bytes in out), 3 unknown (the check failed) */\n'
          b'static int zt_local_ask(int port, const char *request, std::string &out) {\n'
          b'  out.clear();\n'
          b'  const int fd = socket(AF_INET, SOCK_STREAM, 0);\n'
          b'  if (fd < 0)\n'
          b'    return 3;\n'
          b'  timeval tv = {0, 500000};\n'
          b'  setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));\n'
          b'  setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));\n'
          b'  sockaddr_in addr = {};\n'
          b'  addr.sin_family = AF_INET;\n'
          b'  addr.sin_port = htons(port);\n'
          b'  addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);\n'
          b'  const int flags = fcntl(fd, F_GETFL, 0);\n'
          b'  int err = (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) ? EINVAL : 0;\n'
          b'  if (!err && connect(fd, reinterpret_cast<sockaddr *>(&addr), sizeof(addr)) != 0) {\n'
          b'    err = errno;\n'
          b'    if (err == EINPROGRESS) {\n'
          b'      pollfd p = {};\n'
          b'      p.fd = fd;\n'
          b'      p.events = POLLOUT;\n'
          b'      const int r = poll(&p, 1, 500);\n'
          b'      socklen_t len = sizeof(err);\n'
          b'      if (r != 1)\n'
          b'        err = ETIMEDOUT;\n'
          b'      else if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &len) != 0)\n'
          b'        err = errno;\n'
          b'    }\n'
          b'  }\n'
          b'  if (!err)\n'
          b'    fcntl(fd, F_SETFL, flags);\n'
          b'  if (err) {\n'
          b'    close(fd);\n'
          b'    return err == ECONNREFUSED ? 0 : 3;\n'
          b'  }\n'
          b'  const size_t len = request ? strlen(request) : 0;\n'
          b'  if (len && send(fd, request, len, MSG_NOSIGNAL) == (ssize_t)len) {\n'
          b'    char buf[2048];\n'
          b'    while (out.size() < 16384) { /* the marker comes late in the status */\n'
          b'      const ssize_t n = recv(fd, buf, sizeof(buf), 0);\n'
          b'      if (n < 0 && errno == EINTR)\n'
          b'        continue;\n'
          b'      if (n <= 0)\n'
          b'        break;\n'
          b'      out.append(buf, (size_t)n);\n'
          b'    }\n'
          b'  }\n'
          b'  close(fd);\n'
          b'  return 1;\n'
          b'}\n'
          b'/* Who answers on Home Screen Manager\'s port %(port)d (its status names its ELF):\n'
          b'   0 nobody, 1 Home Screen Manager, 2 another app, 3 unknown (the check failed). */\n'
          b'static int zt_hh_probe() {\n'
          b'  std::string got;\n'
          b'  const int r = zt_local_ask(%(port)d, "GET /api/status HTTP/1.1\\r\\nHost: 127.0.0.1\\r\\n"\n'
          b'                                   "Connection: close\\r\\n\\r\\n", got);\n'
          b'  if (r != 1)\n'
          b'    return r;\n'
          b'  /* no answer at all (busy): taken for Home Screen Manager */\n'
          b'  return (got.empty() || got.find("HOMESCREENMANAGER-ELF-VERSION=") != std::string::npos) ? 1 : 2;\n'
          b'}\n'
          b'static bool zt_hh_running() { return zt_hh_probe() == 1; }\n'
          b'static bool zt_hh_on() { return access(ZT_DIR "/homehider_off", F_OK) != 0; }\n'
          b'static bool zt_touch(const std::string &path) {\n'
          b'  const int fd = open(path.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0666);\n'
          b'  if (fd < 0)\n'
          b'    return false;\n'
          b'  close(fd);\n'
          b'  return true;\n'
          b'}\n'
          b'/* LiveShell, the live wallpaper: on while liveshell_on is in our folder (the\n'
          b'   payload starts it then); it listens on port %(lsport)d while it runs */\n'
          b'static bool zt_ls_on() { return access(ZT_DIR "/liveshell_on", F_OK) == 0; }\n'
          b'static bool zt_ls_running() {\n'
          b'  std::string got;\n'
          b'  return zt_local_ask(%(lsport)d, nullptr, got) == 1;\n'
          b'}\n'
          b'std::string zt_live_json() {\n'
          b'  return std::string("{\\"ok\\":true,\\"on\\":") + (zt_ls_on() ? "true" : "false") + ",\\"running\\":" +\n'
          b'         (zt_ls_running() ? "true" : "false") + ",\\"version\\":\\"%(lsv)s\\",\\"port\\":%(lsport)d}";\n'
          b'}\n'
          b'/* The switch. LiveShell itself is asked by the payload\'s own program, which looks\n'
          b'   for the marks left here every half second (zt_ls_show_tick in main.cpp says why\n'
          b'   not from here; this runs on the Home\'s thread when the menu is used).\n'
          b'   on: a LiveShell that runs shows the video again (liveshell_show); one that does\n'
          b'   not run is started within 3 s (liveshell_start).\n'
          b'   off: a LiveShell that runs takes the video away (liveshell_hide) and keeps\n'
          b'   running without it until the PS5 restarts; nothing restarts the home screen.\n'
          b'   The mark is left when nothing listens too: LiveShell may just be starting.\n'
          b'   "" or what went wrong. */\n'
          b'std::string zt_live_set(bool on) {\n'
          b'  zt_touch(ZT_DIR "/liveshell_seen"); /* the choice is made here now, not taken from Home Hider */\n'
          b'  if (on) {\n'
          b'    unlink(ZT_DIR "/liveshell_hide");\n'
          b'    if (!zt_touch(ZT_DIR "/liveshell_on"))\n'
          b'      return "cannot write to the ZhiThemes folder";\n'
          b'    if (!zt_touch(zt_ls_running() ? ZT_DIR "/liveshell_show" : ZT_DIR "/liveshell_start"))\n'
          b'      return "cannot write to the ZhiThemes folder";\n'
          b'    return "";\n'
          b'  }\n'
          b'  unlink(ZT_DIR "/liveshell_start");\n'
          b'  unlink(ZT_DIR "/liveshell_show");\n'
          b'  if (unlink(ZT_DIR "/liveshell_on") != 0 && errno != ENOENT)\n'
          b'    return "cannot write to the ZhiThemes folder";\n'
          b'  if (!zt_touch(ZT_DIR "/liveshell_hide"))\n'
          b'    return "cannot write to the ZhiThemes folder";\n'
          b'  return "";\n'
          b'}\n'
          b'\n'
          b'std::string zt_tools_json() {\n' % {b'port': hsb.PORT, b'lsport': hsb.LS_PORT, b'lsv': hsb.LS_VERSION.encode()},
          done=b'static bool zt_hh_running() {')
    patch(tools,
          b'  out += ",\\"busy\\":" + jstr(busy) + "}";\n',
          b'  out += ",\\"hh\\":{\\"on\\":"; /* PS5 Theme Creator edition: Home Screen Manager */\n'
          b'  out += zt_hh_on() ? "true" : "false";\n'
          b'  out += ",\\"running\\":";\n'
          b'  out += zt_hh_running() ? "true" : "false";\n'
          b'  out += "}";\n'
          b'  out += ",\\"ls\\":{\\"on\\":"; /* PS5 Theme Creator edition: LiveShell */\n'
          b'  out += zt_ls_on() ? "true" : "false";\n'
          b'  out += ",\\"running\\":";\n'
          b'  out += zt_ls_running() ? "true" : "false";\n'
          b'  out += "}";\n'
          b'  out += ",\\"busy\\":" + jstr(busy) + "}";\n',
          done=b'  out += ",\\"ls\\":{\\"on\\":";')
    patch(tools,
          b'    return zt_open_browser(std::string("http://") + (net ? ip : "127.0.0.1") + ":4444");\n'
          b'  }\n',
          b'    return zt_open_browser(std::string("http://") + (net ? ip : "127.0.0.1") + ":4444");\n'
          b'  }\n'
          b'  if (tool == "openhh") { /* PS5 Theme Creator edition: Tools > Home Screen Manager */\n'
          b'    if (!zt_hh_running()) /* it quit since the menu was opened */\n'
          b'      return "Home Screen Manager is not running";\n'
          b'    char ip[ONION_NET_IP_ADDRESS_SIZE] = {};\n'
          b'    const bool net = onion_net_get_ip_address(ip, sizeof(ip)) == ONION_NET_IP_OK;\n'
          b'    return zt_open_browser(std::string("http://") + (net ? ip : "127.0.0.1") + ":%(port)d");\n'
          b'  }\n'
          b'  if (tool == "hhon") {\n'
          b'    if (unlink(ZT_DIR "/homehider_off") != 0 && errno != ENOENT)\n'
          b'      return "cannot write to the ZhiThemes folder";\n'
          b'    const int there = zt_hh_probe();\n'
          b'    if (there == 1) {\n'
          b'      zt_menu_notify("Home Screen Manager starts with PS5 Theme Studio again.");\n'
          b'      return "";\n'
          b'    }\n'
          b'    if (there == 2) { /* the payload would not start it either */\n'
          b'      zt_menu_notify("Home Screen Manager is on, but it cannot start: another app uses its port %(port)d.");\n'
          b'      return "";\n'
          b'    }\n'
          b'    if (!zt_touch(ZT_DIR "/homehider_start"))\n'
          b'      return "cannot write to the ZhiThemes folder";\n'
          b'    zt_menu_notify("Home Screen Manager is on: it starts in a few seconds.");\n'
          b'    return "";\n'
          b'  }\n'
          b'  if (tool == "hhoff") {\n'
          b'    unlink(ZT_DIR "/homehider_start");\n'
          b'    if (!zt_touch(ZT_DIR "/homehider_off"))\n'
          b'      return "cannot write to the ZhiThemes folder";\n'
          b'    zt_menu_notify(zt_hh_running() ? "Home Screen Manager no longer starts with PS5 Theme Studio. "\n'
          b'                                     "It keeps running until the PS5 restarts."\n'
          b'                                   : "Home Screen Manager no longer starts with PS5 Theme Studio.");\n'
          b'    return "";\n'
          b'  }\n'
          b'  if (tool == "lson" || tool == "lsoff") { /* PS5 Theme Creator edition: Tools > Live wallpaper */\n'
          b'    const bool on = tool == "lson", was = zt_ls_running();\n'
          b'    const std::string err = zt_live_set(on);\n'
          b'    if (!err.empty())\n'
          b'      return err;\n'
          b'    zt_menu_notify(!on ? "The live wallpaper is off."\n'
          b'                   : was ? "The live wallpaper is on."\n'
          b'                         : "The live wallpaper is on: LiveShell starts in a few seconds.");\n'
          b'    return "";\n'
          b'  }\n' % {b'port': hsb.PORT},
          done=b'  if (tool == "openhh") {')

    # the Studio: is the live wallpaper on, and on/off (the editor's server; patch 13 keeps web pages out)
    web = os.path.join(src, "shellui", "src", "theme_web.cpp")
    patch(web,
          b'  if (method == "POST" && path == "/log/clear") {\n',
          b'  /* PS5 Theme Studio: the live wallpaper (LiveShell comes with the payload) */\n'
          b'  if (method == "GET" && path == "/live")\n'
          b'    return reply(fd, 200, "OK", "application/json", zt_live_json());\n'
          b'  if (method == "POST" && path == "/live/power") {\n'
          b'    const std::string on = query_value(query, "on");\n'
          b'    if (on != "0" && on != "1")\n'
          b'      return reply(fd, 400, "Bad Request", "text/plain", "on=0 or on=1");\n'
          b'    const std::string err = zt_live_set(on == "1");\n'
          b'    zt_logl(\'A\', "web: live wallpaper %s%s%s", on == "1" ? "on" : "off", err.empty() ? "" : ": ", err.c_str());\n'
          b'    if (!err.empty())\n'
          b'      return reply(fd, 500, "Internal Server Error", "text/plain", err);\n'
          b'    return reply(fd, 200, "OK", "application/json", zt_live_json());\n'
          b'  }\n'
          b'  if (method == "POST" && path == "/log/clear") {\n',
          done=b'path == "/live/power"')
    # declared outside the file's unnamed namespace: they live in zt_tools.cpp
    patch(web,
          b' * (shellui_poll_home_reload), as for the reload after injection.\n */\n\nnamespace {\n',
          b' * (shellui_poll_home_reload), as for the reload after injection.\n */\n\n'
          b'std::string zt_live_json();        /* PS5 Theme Studio: zt_tools.cpp */\n'
          b'std::string zt_live_set(bool on);\n\nnamespace {\n',
          done=b'std::string zt_live_set(bool on);')

    # 12. the O button held in the PS5 browser closes the browser (the editor asks, the module does it)
    patch(web,
          b'  if (method == "POST" && path == "/log/clear") {\n',
          b'  /* PS5 Theme Studio: the O button held in the console\'s browser (editor).\n'
          b'     The page cannot close the browser itself, so the Home comes to the\n'
          b'     front as with the PS button and the shell closes the browser on the\n'
          b'     way (as PS5 Cooling & System Center does). Only the console\'s own\n'
          b'     browser may ask (the peer is this console\'s address or 127.0.0.1),\n'
          b'     and only this server\'s page: another site open in that browser\n'
          b'     sends its own Origin and is refused. */\n'
          b'  if (method == "POST" && path == "/browser/close") {\n'
          b'    struct sockaddr_in peer = {}, self = {};\n'
          b'    socklen_t pl = sizeof(peer), sl = sizeof(self);\n'
          b'    const bool here = getpeername(fd, (struct sockaddr *)&peer, &pl) == 0 &&\n'
          b'                      getsockname(fd, (struct sockaddr *)&self, &sl) == 0 &&\n'
          b'                      peer.sin_family == AF_INET &&\n'
          b'                      (peer.sin_addr.s_addr == self.sin_addr.s_addr ||\n'
          b'                       peer.sin_addr.s_addr == htonl(INADDR_LOOPBACK));\n'
          b'    if (!here)\n'
          b'      return reply(fd, 403, "Forbidden", "text/plain", "only the console\'s own browser");\n'
          b'    auto header = [&head](const std::string &name) {\n'
          b'      for (size_t at = 0; (at = head.find("\\r\\n", at)) != std::string::npos;) {\n'
          b'        at += 2;\n'
          b'        if (head.size() - at <= name.size() || head[at + name.size()] != \':\' ||\n'
          b'            strncasecmp(head.c_str() + at, name.c_str(), name.size()) != 0)\n'
          b'          continue;\n'
          b'        size_t v = at + name.size() + 1, e = head.find("\\r\\n", v);\n'
          b'        if (e == std::string::npos)\n'
          b'          e = head.size();\n'
          b'        while (v < e && (head[v] == \' \' || head[v] == \'\\t\'))\n'
          b'          v++;\n'
          b'        while (e > v && (head[e - 1] == \' \' || head[e - 1] == \'\\t\'))\n'
          b'          e--;\n'
          b'        return head.substr(v, e - v);\n'
          b'      }\n'
          b'      return std::string();\n'
          b'    };\n'
          b'    const std::string origin = header("Origin"), host = header("Host");\n'
          b'    if (!origin.empty() && (host.empty() || strcasecmp(origin.c_str(), ("http://" + host).c_str()) != 0)) {\n'
          b'      zt_logl(\'W\', "web: browser close refused: origin %.80s, host %.80s", origin.c_str(), host.c_str());\n'
          b'      return reply(fd, 403, "Forbidden", "text/plain", "only the editor\'s page");\n'
          b'    }\n'
          b'    if (!sceShellUIUtilInitialize || !sceShellUIUtilLaunchByUri) {\n'
          b'      zt_logl(\'W\', "web: browser close asked, but the shell call is missing");\n'
          b'      return reply(fd, 503, "Service Unavailable", "text/plain", "cannot close the browser");\n'
          b'    }\n'
          b'    std::string why = body.substr(0, 120);\n'
          b'    for (char &ch : why)\n'
          b'      if ((unsigned char)ch < 32 || (unsigned char)ch > 126)\n'
          b'        ch = \'?\';\n'
          b'    zt_logl(\'A\', "web: browser closed with the O button held (%s)", why.c_str());\n'
          b'    GoToURI("pshomeui:navigateToHome?bootCondition=psButton");\n'
          b'    return reply(fd, 200, "OK", "application/json", "{\\"ok\\":true}");\n'
          b'  }\n'
          b'  if (method == "POST" && path == "/log/clear") {\n',
          done=b'path == "/browser/close"')

    # 13. web pages cannot change anything through the server (CSRF, DNS rebinding)
    patch(web,
          b'void video_stop(); /* below */\n\nvoid handle(int fd) {\n',
          b'void video_stop(); /* below */\n\n'
          b'/* PS5 Theme Studio: a header of the request ("" when it is missing) */\n'
          b'std::string req_header(const std::string &head, const char *name) {\n'
          b'  const size_t len = strlen(name);\n'
          b'  for (size_t at = 0; (at = head.find("\\r\\n", at)) != std::string::npos;) {\n'
          b'    at += 2;\n'
          b'    if (head.size() - at <= len || head[at + len] != \':\' || strncasecmp(head.c_str() + at, name, len) != 0)\n'
          b'      continue;\n'
          b'    size_t v = at + len + 1, e = head.find("\\r\\n", v);\n'
          b'    if (e == std::string::npos)\n'
          b'      e = head.size();\n'
          b'    while (v < e && (head[v] == \' \' || head[v] == \'\\t\'))\n'
          b'      v++;\n'
          b'    while (e > v && (head[e - 1] == \' \' || head[e - 1] == \'\\t\'))\n'
          b'      e--;\n'
          b'    return head.substr(v, e - v);\n'
          b'  }\n'
          b'  return std::string();\n'
          b'}\n\n'
          b'/* PS5 Theme Studio: Host (with or without a port) is an IPv4 address, or a name that only the network at\n'
          b'   home can have: one without a dot (localhost, ps5) or below .local, .fritz.box and the like. A web site\n'
          b'   can point any other name at the console (DNS rebinding) */\n'
          b'bool host_is_home(const std::string &host) {\n'
          b'  static const char *const kHome[] = {".local", ".lan", ".home", ".internal", ".home.arpa", ".fritz.box"};\n'
          b'  const std::string h = host.substr(0, host.find(\':\'));\n'
          b'  int dots = 0;\n'
          b'  bool digits = true;\n'
          b'  for (char ch : h) {\n'
          b'    if (ch == \'.\')\n'
          b'      dots++;\n'
          b'    else if (ch < \'0\' || ch > \'9\')\n'
          b'      digits = false;\n'
          b'  }\n'
          b'  if (h.empty() || dots == 0 || (digits && dots == 3))\n'
          b'    return !h.empty();\n'
          b'  for (const char *end : kHome) {\n'
          b'    const size_t n = strlen(end);\n'
          b'    if (h.size() > n && strcasecmp(h.c_str() + h.size() - n, end) == 0)\n'
          b'      return true;\n'
          b'  }\n'
          b'  return false;\n'
          b'}\n\n'
          b'void handle(int fd) {\n',
          done=b'bool host_is_home(')
    patch(web,
          b'  path = path.substr(0, qmark);\n\n  const size_t want = content_length(head);\n',
          b'  path = path.substr(0, qmark);\n\n'
          b'  /* PS5 Theme Studio: a web page open in a browser (on the PC or the PS5) must not change\n'
          b'     anything here. Browsers send an Origin header with every POST: a request that is not a\n'
          b'     GET is taken without one (the Studio and other tools send none) or from this server\'s\n'
          b'     own page, the editor (Origin http://<Host>), and only when Host is of the home network. */\n'
          b'  if (method != "GET" && method != "HEAD") {\n'
          b'    const std::string origin = req_header(head, "Origin"), host = req_header(head, "Host");\n'
          b'    if (!origin.empty() &&\n'
          b'        (!host_is_home(host) || strcasecmp(origin.c_str(), ("http://" + host).c_str()) != 0)) {\n'
          b'      zt_logl(\'W\', "web: %s %.60s refused: origin %.80s, host %.80s", method.c_str(), path.c_str(),\n'
          b'              origin.c_str(), host.c_str());\n'
          b'      return reply(fd, 403, "Forbidden", "text/plain", "only the editor\'s own page may change things");\n'
          b'    }\n'
          b'  }\n\n'
          b'  const size_t want = content_length(head);\n',
          done=b'only the editor\'s own page may change things')

    # 17. the list of the PS5's fonts is made by one thread at a time
    patch(inject_cpp,
          b'std::string font_table() {\n'
          b'  static std::string cached;\n',
          b'std::string font_table() {\n'
          b'  /* PS5 Theme Studio: two apps of the ShellUI start at the same moment, each in its own thread */\n'
          b'  static std::mutex one_at_a_time;\n'
          b'  std::lock_guard<std::mutex> lock(one_at_a_time);\n'
          b'  static std::string cached;\n')
    # nothing found (never seen): the next call starts with an empty list instead of adding to it
    patch(inject_cpp,
          b'  std::vector<std::string> roots = {"/system", "/system_ex", "/preinst"};\n',
          b'  g_font_paths.clear(); /* PS5 Theme Studio: a first try that found nothing */\n'
          b'  std::vector<std::string> roots = {"/system", "/system_ex", "/preinst"};\n',
          done=b'  g_font_paths.clear(); /* PS5 Theme Studio')

    # 18. a module that is busy is not "no module"
    patch_block(main_cpp,
                b'/* One HTTP request to the module in ShellUI; returns the body ("" = no\n'
                b'   answer, nothing listening). */\n',
                b'/* Swapping the module while someone moves on the Home crashed ShellUI:\n',
                b'#ifndef MSG_NOSIGNAL\n'
                b'#define MSG_NOSIGNAL 0x20000 /* FreeBSD: no SIGPIPE when the other side has gone */\n'
                b'#endif\n' + ASK_FUNCS.lstrip("\n").encode("utf-8") + b'\n',
                done=b'std::string zt_module_version(bool *busy, bool *waited = nullptr) {')
    patch(main_cpp, b'#include <netinet/in.h>\n#include <signal.h>\n',
          b'#include <netinet/in.h>\n#include <poll.h>\n#include <signal.h>\n')
    patch(main_cpp,
          b'long long now_ms() {\n',
          b'/* PS5 Theme Studio: how many modules went into this ShellUI (count_injection()) */\n'
          b'int zt_injections(pid_t shellui) {\n'
          b'  long pid = 0, count = 0, boot = 0;\n'
          b'  const int fd = open(kCountFile, O_RDONLY);\n'
          b'  if (fd < 0)\n'
          b'    return 0;\n'
          b'  char buf[64] = {};\n'
          b'  (void)read(fd, buf, sizeof(buf) - 1);\n'
          b'  close(fd);\n'
          b'  sscanf(buf, "%ld %ld %ld", &pid, &count, &boot);\n'
          b'  const long now_boot = boot_time();\n'
          b'  return shellui > 0 && pid == (long)shellui && (!boot || !now_boot || labs(boot - now_boot) < 60) ? (int)count : 0;\n'
          b'}\n\n'
          b'long long now_ms() {\n',
          done=b'int zt_injections(pid_t shellui) {\n')
    patch_block(main_cpp,
                b'/* A module already in ShellUI leaves (hooks out, port closed). False when\n'
                b'   something answers that cannot leave (an old OnionHEN theme build). */\n',
                b'std::string proc_entries(pid_t pid, bool threads);\n',
                SWAP_FUNCS.lstrip("\n").encode("utf-8") + b'\n',
                done=b'bool zt_module_waited = false;')
    patch(main_cpp,
          b'  /* the waits first, the module swap last: the still-Home check ran 4 s\n',
          b'zt_checks: /* PS5 Theme Studio: from here again when the module had to be waited for: what follows is true only now */\n'
          b'  /* the waits first, the module swap last: the still-Home check ran 4 s\n',
          done=b'zt_checks: /* PS5 Theme Studio')
    patch(main_cpp,
          b'  if (!replace_running_module()) {\n',
          b'  if (!replace_running_module()) {\n'
          b'    if (zt_module_waited) { /* PS5 Theme Studio */\n'
          b'      if (!still_the_watcher()) {\n'
          b'        logf("watcher %d: a newer watcher took over, stopping", getpid());\n'
          b'        return 0;\n'
          b'      }\n'
          b'      if (foreign_payload()) /* ours leaves as soon as it can: two modules in ShellUI crash it */\n'
          b'        ask_module("POST", "/quit", 20);\n'
          b'      if (refuse_foreign("start"))\n'
          b'        return 1;\n'
          b'      goto zt_checks;\n'
          b'    }\n',
          done=b'    if (zt_module_waited) { /* PS5 Theme Studio */\n')
    patch(main_cpp,
          b'    const std::string running = ask_module("GET", "/version");\n'
          b'    if (!running.empty()) {\n',
          b'    bool busy = false, waited = false; /* PS5 Theme Studio: there, but with no time to answer */\n'
          b'    const std::string running = zt_module_version(&busy, &waited);\n'
          b'    if (busy) { /* the wait has ended: another HEN, or a newer payload */\n'
          b'      if (!refuse_foreign("restart"))\n'
          b'        logf("watcher %d: a newer watcher took over, stopping", getpid());\n'
          b'      return 0;\n'
          b'    }\n'
          b'    if (!running.empty()) {\n')
    patch(main_cpp,
          b'    const std::string bye = ask_module("POST", "/quit");\n'
          b'    logf("quit -> \'%s\'; watcher stops',
          b'    const std::string bye = ask_module("POST", "/quit", 20);\n'
          b'    logf("quit -> \'%s\'; watcher stops')

    # 19. another HEN loaded while the payload waited for the PS5 browser
    patch(main_cpp,
          b'  const int loads = zt_inject_twice(shellui, "start"); /* PS5 Theme Creator edition */\n',
          b'  if (refuse_foreign("start")) /* PS5 Theme Studio: loaded while this one waited above */\n'
          b'    return 1;\n'
          b'  const int loads = zt_inject_twice(shellui, "start"); /* PS5 Theme Creator edition */\n',
          done=b'  if (refuse_foreign("start")) /* PS5 Theme Studio')
    patch(main_cpp,
          b'  if (!loads) {\n',
          b'  if (!loads && !still_the_watcher()) /* PS5 Theme Studio: the newer payload does it */\n'
          b'    return 0;\n'
          b'  static bool zt_again = false;\n'
          b'  if (!loads && !zt_again && onion_find_pid("SceShellUI") != shellui) { /* it ended before the module was in */\n'
          b'    zt_again = true;\n'
          b'    logf("start: once more, into the new SceShellUI");\n'
          b'    goto zt_checks;\n'
          b'  }\n'
          b'  if (!loads) {\n',
          done=b'  if (!loads && !still_the_watcher())')
    # 18. the ShellUI can restart while a busy module is waited for: the new one is waited for as well
    patch(main_cpp,
          b'  shellui = onion_find_pid("SceShellUI"); /* it may have restarted meanwhile */\n',
          b'  shellui = zt_wait_shellui(); /* it may have restarted meanwhile (PS5 Theme Studio: or be restarting) */\n'
          b'  if (!still_the_watcher())\n'
          b'    return 0;\n')
    patch(main_cpp,
          b'  pid_t shellui = onion_find_pid("SceShellUI");\n',
          b'  pid_t shellui = zt_wait_shellui(); /* PS5 Theme Studio: it may be restarting right now */\n'
          b'  if (!still_the_watcher())\n'
          b'    return 0;\n')
    patch(main_cpp,
          b'    shellui = onion_find_pid("SceShellUI");\n'
          b'    logf("ShellUI restarted while starting; now pid %d", shellui);\n',
          b'    shellui = zt_wait_shellui(); /* PS5 Theme Studio */\n'
          b'    logf("ShellUI restarted while starting; now pid %d", shellui);\n')
    patch(main_cpp,
          b'    /* PS5 Theme Creator edition: once more when it failed, and said when that failed too */\n',
          b'    if (refuse_foreign("restart")) /* PS5 Theme Studio: loaded while this one waited above */\n'
          b'      return 0;\n'
          b'    /* PS5 Theme Creator edition: once more when it failed, and said when that failed too */\n',
          done=b'    if (refuse_foreign("restart")) /* PS5 Theme Studio')

    # 20. a theme is installed beside the others, then takes its place
    storage = os.path.join(src, "shellui", "src", "zt_storage.cpp")
    patch(storage,
          b'std::string zt_theme_clear(const std::string &name) {\n',
          STAGE_FUNCS.lstrip("\n").encode("utf-8") + b'std::string zt_theme_clear(const std::string &name) {\n',
          done=b'std::string zt_theme_stage(const std::string &name) {')
    patch(storage,
          b'  zt_mkdirs(ZT_ASSETS);\n  zt_mkdirs(ZT_THEME_BACKUPS);\n  int moved = 0;\n',
          b'  zt_mkdirs(ZT_ASSETS);\n  zt_mkdirs(ZT_THEME_BACKUPS);\n'
          b'  zt_theme_recover(); /* PS5 Theme Studio */\n  int moved = 0;\n')
    patch(os.path.join(src, "shellui", "include", "zt_storage.hpp"),
          b'/* empties a theme\'s folder (before a pack replaces it) */\n',
          b'/* PS5 Theme Studio: a theme installed beside the others (stage), then put in the place of `name`\n'
          b'   (commit; replace = a theme of that name may be there) or thrown away (unstage). recover: what an\n'
          b'   interrupted install left behind, at the start */\n'
          b'std::string zt_theme_stage(const std::string &name);\n'
          b'std::string zt_theme_commit(const std::string &stage, const std::string &name, bool replace);\n'
          b'void zt_theme_unstage(const std::string &stage);\n'
          b'void zt_theme_recover();\n'
          b'/* held while a theme.json is written or a value in it is changed, and while a theme takes its place.\n'
          b'   Its thread may take it again. (std::recursive_mutex needs calls of the PS5 this module has never made\n'
          b'   in ShellUI.) */\n'
          b'class ZtWriteLock {\n'
          b'public:\n'
          b'  void lock() {\n'
          b'    const void *me = (const void *)pthread_self();\n'
          b'    if (owner_.load() != me) {\n'
          b'      mutex_.lock();\n'
          b'      owner_.store(me);\n'
          b'    }\n'
          b'    ++depth_;\n'
          b'  }\n'
          b'  void unlock() {\n'
          b'    if (--depth_)\n'
          b'      return;\n'
          b'    owner_.store(nullptr);\n'
          b'    mutex_.unlock();\n'
          b'  }\n\n'
          b'private:\n'
          b'  std::mutex mutex_;\n'
          b'  std::atomic<const void *> owner_{nullptr};\n'
          b'  int depth_ = 0;\n'
          b'};\n'
          b'ZtWriteLock &zt_theme_write_lock();\n'
          b'/* empties a theme\'s folder (before a pack replaces it) */\n',
          done=b'std::string zt_theme_stage(const std::string &name);')
    patch(os.path.join(src, "shellui", "include", "zt_storage.hpp"),
          b'#include <stdint.h>\n\n#include <functional>\n#include <string>\n',
          b'#include <pthread.h>\n#include <stdint.h>\n\n#include <atomic>\n#include <functional>\n#include <mutex>\n#include <string>\n')
    patch(os.path.join(src, "shellui", "src", "zt_theme_json.cpp"),
          b'/* ---------------- the theme file ---------------- */\n',
          b'/* ---------------- the theme file ---------------- */\n\n'
          b'ZtWriteLock &zt_theme_write_lock() { return g_write_lock; } /* PS5 Theme Studio */\n',
          done=b'ZtWriteLock &zt_theme_write_lock() {')
    # one value changed: from the read to the write, or the old theme's values go into the one that has just replaced it
    theme_json = os.path.join(src, "shellui", "src", "zt_theme_json.cpp")
    patch(theme_json, b'\nstd::mutex g_write_lock;\n', b'\nZtWriteLock g_write_lock; /* PS5 Theme Studio */\n')
    patch(theme_json,
          b'  std::lock_guard<std::mutex> lock(g_write_lock);\n  return write_atomic(',
          b'  std::lock_guard<ZtWriteLock> lock(g_write_lock);\n  return write_atomic(')
    for head in (b'bool zt_theme_write_path(const std::string &file, const std::string &text) {\n',
                 b'bool zt_theme_info_set(const std::string &name, const ZtThemeInfo &info) {\n'):
        patch(theme_json, head, head + b'  std::lock_guard<ZtWriteLock> lock(g_write_lock); /* PS5 Theme Studio */\n',
              done=head + b'  std::lock_guard<')
    for head in (b'bool theme_set_field_in(const std::string &file, const std::string &key, const std::string &value) {\n',
                 b'bool theme_set_bool(const std::string &key, bool on) {\n'):
        patch(os.path.join(src, "shellui", "src", "theme_web.cpp"), head,
              head + b'  std::lock_guard<ZtWriteLock> lock(zt_theme_write_lock()); /* PS5 Theme Studio */\n',
              done=head + b'  std::lock_guard<')
    install = os.path.join(src, "shellui", "src", "zt_install.cpp")
    patch(install,
          b'#include <algorithm>\n#include <atomic>\n#include <functional>\n#include <initializer_list>\n#include <string>\n',
          b'#include <algorithm>\n#include <atomic>\n#include <functional>\n#include <initializer_list>\n'
          b'#include <mutex>\n#include <string>\n')
    patch(install,
          b'  if (!ok && why->empty())\n    *why = "cannot unpack";\n',
          b'  if (!ok && (why->empty() || (why->rfind("not the kind", 0) == 0 && !zip_whole(fd, e))))\n'
          b'    *why = "cannot unpack"; /* PS5 Theme Studio: also when its first bytes are the damaged ones */\n')
    # the ZIP's own checksum: wrong bytes that can still be unpacked are damage too
    patch(install,
          b'  uint32_t csize = 0, usize = 0, local = 0;\n};\n',
          b'  uint32_t csize = 0, usize = 0, local = 0;\n  uint32_t crc = 0; /* PS5 Theme Studio */\n};\n')
    patch(install,
          b'    e.csize = le32(&c[p + 20]);\n',
          b'    e.crc = le32(&c[p + 16]); /* PS5 Theme Studio */\n    e.csize = le32(&c[p + 20]);\n',
          done=b'    e.crc = le32(&c[p + 16]);')
    patch(install,
          b'template <typename Sink> bool zip_read(int fd, const Entry &e, Sink sink) {\n  unsigned char h[30];\n',
          b'template <typename Sink> bool zip_unpack(int fd, const Entry &e, Sink sink) {\n  unsigned char h[30];\n')
    patch(install,
          b'bool zip_text(int fd, const Entry &e, std::string &out) {\n',
          b'/* PS5 Theme Studio: true only when they are the bytes that were packed (size and checksum) */\n'
          b'template <typename Sink> bool zip_read(int fd, const Entry &e, Sink sink) {\n'
          b'  uLong crc = crc32(0L, Z_NULL, 0);\n'
          b'  uint64_t size = 0;\n'
          b'  return zip_unpack(fd, e, [&](const char *d, size_t n) {\n'
          b'           crc = crc32(crc, (const Bytef *)d, (uInt)n);\n'
          b'           size += n;\n'
          b'           return sink(d, n);\n'
          b'         }) && size == e.usize && (uint32_t)crc == e.crc;\n'
          b'}\n\n'
          b'bool zip_whole(int fd, const Entry &e) {\n'
          b'  uint64_t size = 0;\n'
          b'  return zip_read(fd, e, [&](const char *, size_t n) { return (size += n) <= e.usize; });\n'
          b'}\n\n'
          b'bool zip_text(int fd, const Entry &e, std::string &out) {\n',
          done=b'bool zip_whole(int fd, const Entry &e) {\n')
    patch(install,
          b'bool zip_file(int fd, const Entry &e, const std::string &dest, const char *allowed, uint64_t *total,\n'
          b'              std::string *why) {\n',
          b'const char kCannotWrite[] = "cannot write"; /* PS5 Theme Studio: the PS5\'s fault, not the file\'s */\n'
          b'bool zip_file(int fd, const Entry &e, const std::string &dest, const char *allowed, uint64_t *total,\n'
          b'              std::string *why) {\n',
          done=b'const char kCannotWrite[] = "cannot write";')
    patch(install, b'    *why = "cannot write";\n    return false;\n  }\n  unsigned char head[16] = {};\n',
          b'    *why = kCannotWrite;\n    return false;\n  }\n  unsigned char head[16] = {};\n')
    patch(install,
          b'    return write_out(out, d, n);\n  });\n  if (ok && !checked',
          b'    if (write_out(out, d, n))\n'
          b'      return true;\n'
          b'    *why = kCannotWrite;\n'
          b'    return false;\n'
          b'  });\n  if (ok && !checked')
    patch(install,
          b'  ok = ok && rename(temp.c_str(), dest.c_str()) == 0;\n  if (!ok)\n    unlink(temp.c_str());\n  else\n    *total += size;\n',
          b'  ok = ok && rename(temp.c_str(), dest.c_str()) == 0;\n'
          b'  if (!ok && why->empty())\n    *why = kCannotWrite;\n'
          b'  if (!ok)\n    unlink(temp.c_str());\n  else\n    *total += size;\n')
    patch(install,
          b'                        const std::string &replace = std::string()) {\n'
          b'  const int fd = open(path.c_str(), O_RDONLY);\n',
          b'                        const std::string &replace = std::string()) {\n'
          b'  /* PS5 Theme Studio: one after the other (two of the same name would share one folder) */\n'
          b'  static std::mutex one_at_a_time;\n'
          b'  std::lock_guard<std::mutex> lock(one_at_a_time);\n'
          b'  const int fd = open(path.c_str(), O_RDONLY);\n')
    patch(install,
          b'  std::string err = there ? zt_theme_clear(n) : zt_theme_new(n, std::string());\n'
          b'  if (!err.empty()) {\n'
          b'    close(fd);\n'
          b'    return err;\n'
          b'  }\n',
          b'  /* PS5 Theme Studio: beside the others; the theme it replaces stays until every file is written */\n'
          b'  const std::string stage = zt_theme_stage(n);\n'
          b'  std::string err;\n')
    patch(install,
          b'std::atomic<bool> g_menu_installing{false};\n',
          b'std::atomic<bool> g_menu_installing{false};\n'
          b'std::atomic<bool> g_leaving{false}; /* PS5 Theme Studio: zt_install_leave() */\n',
          done=b'std::atomic<bool> g_leaving{false};')
    patch(install,
          b'    g_menu_installing.store(true);\n    pthread_t t;\n',
          b'    bool idle = false; /* PS5 Theme Studio: the editor can begin one at the same moment, the module can leave */\n'
          b'    if (!g_menu_installing.compare_exchange_strong(idle, true))\n'
          b'      return "another theme is being installed";\n'
          b'    if (g_leaving.load()) {\n'
          b'      g_menu_installing.store(false);\n'
          b'      return "another theme is being installed";\n'
          b'    }\n'
          b'    pthread_t t;\n')
    patch(install,
          b'void zt_menu_notify(const std::string &text) { menu_tell(text); }\n',
          b'/* PS5 Theme Studio: the module is about to leave (POST /quit): no install begins any more. wait: one that runs\n'
          b'   ends first (the next module deletes what it finds half done) */\n'
          b'void zt_install_leave(bool wait) {\n'
          b'  g_leaving.store(true);\n'
          b'  if (wait && g_menu_installing.load())\n'
          b'    zt_log("install: one is running, the module leaves when it is done");\n'
          b'  while (wait && g_menu_installing.load())\n'
          b'    usleep(100 * 1000);\n'
          b'}\n\n'
          b'void zt_menu_notify(const std::string &text) { menu_tell(text); }\n',
          done=b'void zt_install_leave(bool wait) {\n')
    patch(os.path.join(src, "shellui", "include", "zt_storage.hpp"),
          b'void zt_install_dropped();\n',
          b'void zt_install_dropped();\n'
          b'/* PS5 Theme Studio: before the module leaves: no install begins any more; wait: and one that runs is done */\n'
          b'void zt_install_leave(bool wait);\n',
          done=b'void zt_install_leave(bool wait);\n')
    patch(web,
          b'  if (method == "POST" && path == "/quit") {\n',
          b'  if (method == "POST" && path == "/quit") {\n'
          b'    zt_install_leave(false); /* PS5 Theme Studio */\n',
          done=b'    zt_install_leave(false); /* PS5 Theme Studio */\n')
    patch(web,
          b'    return reply(fd, 200, "OK", "text/plain", "bye " + std::to_string(n));\n',
          b'    zt_install_leave(true); /* PS5 Theme Studio: after the hooks are out, another HEN may be waiting for that */\n'
          b'    return reply(fd, 200, "OK", "text/plain", "bye " + std::to_string(n));\n',
          done=b'    zt_install_leave(true); /* PS5 Theme Studio')
    prx_cpp = os.path.join(src, "shellui", "src", "prx.cpp")
    patch(prx_cpp,
          b'#include "zt_stats.hpp"\n',
          b'#include "zt_stats.hpp"\n'
          b'#include "zt_storage.hpp" /* PS5 Theme Studio: zt_install_leave() */\n',
          done=b'#include "zt_storage.hpp"')
    patch(prx_cpp,
          b'  zt_memory_log(pid, "quit");\n',
          b'  zt_install_leave(true); /* PS5 Theme Studio: its thread runs this module\'s code */\n'
          b'  zt_memory_log(pid, "quit");\n',
          done=b'  zt_install_leave(true); /* PS5 Theme Studio')
    patch(install,
          b'    const std::string dir = zt_theme_dir_of(n, kind.c_str());\n'
          b'    zt_mkdirs(dir);\n'
          b'    const std::string dest = dir + "/" + file;\n'
          b'    std::string why;\n'
          b'    if (!zip_file(fd, e, dest, allowed, &total, &why)) {\n',
          b'    const std::string dir = zt_theme_dir_of(stage, kind.c_str());\n'
          b'    const std::string dest = dir + "/" + file;\n'
          b'    std::string why;\n'
          b'    if (!zip_file(fd, e, dest, allowed, &total, &why)) {\n'
          b'      if (why == kCannotWrite) { /* no space left: not a theme with half of its pictures */\n'
          b'        zt_logl(\'W\', "install: %s: cannot write %s (errno %d)", path.c_str(), dest.c_str(), errno);\n'
          b'        close(fd);\n'
          b'        zt_theme_unstage(stage);\n'
          b'        return "cannot write the files of this theme (is the storage full?)";\n'
          b'      }\n'
          b'      if (why == "cannot unpack" && (e.method == 0 || e.method == 8)) { /* nor one that ends in the middle */\n'
          b'        zt_logl(\'W\', "install: %s: cannot read %s (errno %d)", path.c_str(), e.name.c_str(), errno);\n'
          b'        close(fd);\n'
          b'        zt_theme_unstage(stage);\n'
          b'        return "the file cannot be read to its end (damaged, or the USB stick was taken out?)";\n'
          b'      }\n')
    patch(install,
          b'  if (!zt_theme_save(n, info, text))\n'
          b'    return "cannot write " + zt_theme_file(n);\n'
          b'  if (n == active) {\n'
          b'    if (!before.empty())\n'
          b'      zt_carry_personal(before, zt_theme_file(n));\n'
          b'  } else if (!(err = zt_theme_use(n)).empty())\n'
          b'    return err;\n',
          b'  if (!zt_theme_save(stage, info, text)) {\n'
          b'    zt_theme_unstage(stage);\n'
          b'    return "cannot write " + zt_theme_file(n);\n'
          b'  }\n'
          b'  if (n == active && !before.empty())\n'
          b'    zt_carry_personal(before, zt_theme_file(stage));\n'
          b'  if (!(err = zt_theme_commit(stage, n, there)).empty()) {\n'
          b'    zt_theme_unstage(stage);\n'
          b'    return err;\n'
          b'  }\n'
          b'  if (n != active && !(err = zt_theme_use(n)).empty())\n'
          b'    return err;\n')

    # 21. files the PS5 reads at the next start are never half written
    patch(storage,
          b'  write_all(ZT_ACTIVE_FILE, name + "\\n");\n}\n',
          b'  /* PS5 Theme Studio: only when it changes, and never half written */\n'
          b'  const std::string line = name + "\\n", part = ZT_ACTIVE_FILE ".part";\n'
          b'  if (read_all(ZT_ACTIVE_FILE) == line)\n'
          b'    return;\n'
          b'  if (!write_all(part.c_str(), line) || rename(part.c_str(), ZT_ACTIVE_FILE) != 0) {\n'
          b'    unlink(part.c_str());\n'
          b'    zt_logl(\'W\', "storage: active_theme.txt not written (errno %d)", errno);\n'
          b'  }\n}\n')
    mosaic = os.path.join(src, "shellui", "src", "zt_mosaic.cpp")
    patch(mosaic,
          b'  chunk("IEND", nullptr, 0);\n  close(fd);\n  return ok && rename(tmp.c_str(), path) == 0;\n',
          b'  chunk("IEND", nullptr, 0);\n'
          b'  close(fd);\n'
          b'  if (ok && rename(tmp.c_str(), path) == 0)\n'
          b'    return true;\n'
          b'  unlink(tmp.c_str());\n'
          b'  return false;\n')
    # its pictures are made on the Home's own thread: no fsync there, a picture the PS5 went off with is made again
    patch(mosaic,
          b'/* RGBA PNG, deflated a row at a time',
          PNG_FUNCS.lstrip("\n").encode("utf-8") + b'/* RGBA PNG, deflated a row at a time',
          done=b'bool png_whole(const char *path) {')
    patch(mosaic,
          b'  if (stat(path.c_str(), &st) == 0) {\n    /* same games, colour and opacity',
          b'  if (stat(path.c_str(), &st) == 0 && png_whole(path.c_str())) {\n    /* same games, colour and opacity')
    patch(mosaic,
          b'  if (stat(path.c_str(), &st) == 0)\n    return true; /* same games, style and colour: already made */\n',
          b'  if (stat(path.c_str(), &st) == 0 && png_whole(path.c_str()))\n'
          b'    return true; /* same games, style and colour: already made */\n')
    patch(mosaic,
          b'  if (stat(dest.c_str(), &st) == 0)\n    return true;\n',
          b'  if (stat(dest.c_str(), &st) == 0 && png_whole(dest.c_str()))\n    return true;\n')

    # 22. a connection the other side has closed cannot end the payload
    patch(main_cpp,
          b'int main() {\n  mkdir("/user/data", 0777);\n',
          b'int main() {\n'
          b'  signal(SIGPIPE, SIG_IGN); /* PS5 Theme Studio: the other side of a connection may go at any time */\n'
          b'  mkdir("/user/data", 0777);\n')

    # 23. a big file is sent whole
    patch(web,
          b'/* PS5 Theme Studio: a header of the request ("" when it is missing) */\n',
          WHOLE_FUNCS.lstrip("\n").encode("utf-8") +
          b'/* PS5 Theme Studio: a header of the request ("" when it is missing) */\n',
          done=b'bool send_whole(int fd, const std::string &file, const char *type) {')
    patch(web,
          b'    const std::string data = read_file(file.c_str());\n'
          b'    if (data.empty())\n'
          b'      return reply(fd, 404, "Not Found", "text/plain", "missing");\n'
          b'    return reply(fd, 200, "OK", ext == "png" ? "image/png" : ext == "mp4" ? "video/mp4" : "image/jpeg", data);\n',
          b'    if (!send_whole(fd, file, ext == "png" ? "image/png" : ext == "mp4" ? "video/mp4" : "image/jpeg"))\n'
          b'      return reply(fd, 404, "Not Found", "text/plain", "missing");\n'
          b'    return;\n')
    patch(web,
          b'    const std::string data = read_file(file.c_str());\n'
          b'    if (data.empty())\n'
          b'      return reply(fd, 404, "Not Found", "text/plain", "no access");\n'
          b'    return reply(fd, 200, "OK", "application/octet-stream", data);\n',
          b'    if (!send_whole(fd, file, "application/octet-stream"))\n'
          b'      return reply(fd, 404, "Not Found", "text/plain", "no access");\n'
          b'    return;\n')


if __name__ == "__main__":
    main()
