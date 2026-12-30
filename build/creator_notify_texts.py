#!/usr/bin/env python3
"""The PS5 notifications of the payload and the ShellUI module, in the PS5's system language.

PS5 Theme Creator edition. apply_creator_patches.py writes `zt_notify_i18n.hpp` from this table into
the working copy of the ZhiThemes sources; the payload's notify() and the module's menu_tell()/tell()
pass every message through it, so no call site changes.

Every row is (pattern, English, German, Italian, Spanish, French):
- pattern: the English text the original code sends (after printf), with "%s" for a part that is
  kept as it is (a name, a number) and "%e" for a part that is itself one of these texts (an error
  reason; it is translated too). A pattern must match the whole message; the first row that matches
  wins, so a longer, more specific row comes before a shorter one that would match the same text.
- the translations use {1}, {2}, ... for the parts, in any order.
English is renamed too: "ZhiThemes" as the product becomes "PS5 Theme Studio". Kept as they are:
the folders /data/ZhiThemes and ZhiThemes/no_theme, and the
start notification (its own table in apply_creator_patches.py; "ZhiThemes by Zhi" stays there).
The Options menu entry is called "PS5 Theme Studio" (app/theme.js), so the translations say
"Options > PS5 Theme Studio" where the original says "Options > ZhiThemes".
A message no row matches is sent unchanged.

Languages: SceSystemServiceParamId 1 (language) 4 = German, 5 = Italian, 3/20 = Spanish,
2/22 = French; English for any other.
"""
import re

LANGS = ("en", "de", "it", "es", "fr")

# the module adds this in front of its messages (French puts a space before the colon)
PREFIX = ("PS5 Theme Studio: ", "PS5 Theme Studio: ", "PS5 Theme Studio: ", "PS5 Theme Studio: ",
          "PS5 Theme Studio\u00a0: ")

# added by the module when a USB stick with ZhiThemes/no_theme keeps the themes off
USB_OFF = (" (a USB stick with ZhiThemes/no_theme keeps ZhiThemes off)",
           " (a USB drive with ZhiThemes/no_theme keeps the themes off)",
           " (ein USB-Stick mit ZhiThemes/no_theme lässt die Themes aus)",
           " (una chiavetta USB con ZhiThemes/no_theme tiene disattivati i temi)",
           " (una memoria USB con ZhiThemes/no_theme mantiene los temas desactivados)",
           " (une clé USB avec ZhiThemes/no_theme garde les thèmes désactivés)")

# rows marked USB_OFF exist twice: with the note above (first) and without it
_PAYLOAD = [
    ("ZhiThemes: stop moving on the Home for a moment.\nLoading starts when the controller is left alone.",
     "PS5 Theme Studio: stop moving on the Home screen for a moment.\nLoading starts when the controller is left alone.",
     "PS5 Theme Studio: Bitte kurz nicht auf dem Startbildschirm bewegen.\nDas Laden beginnt, sobald der Controller ruht.",
     "PS5 Theme Studio: smetti per un attimo di muoverti nella Home.\nIl caricamento inizia quando il controller resta fermo.",
     "PS5 Theme Studio: deja de moverte por la pantalla de inicio un momento.\nLa carga empieza cuando dejes de usar el mando.",
     "PS5 Theme Studio\u00a0: arrêtez un instant de naviguer sur l’écran d’accueil.\nLe chargement commence dès que la manette n’est plus utilisée."),
    ("ZhiThemes will load when you leave the payload manager.",
     "PS5 Theme Studio will load when you leave the payload manager.",
     "PS5 Theme Studio wird geladen, sobald du den Payload Manager verlässt.",
     "PS5 Theme Studio verrà caricato quando esci dal payload manager.",
     "PS5 Theme Studio se cargará cuando salgas del payload manager.",
     "PS5 Theme Studio se chargera quand vous quitterez le payload manager."),
    ("ZhiThemes can't run together with %s.\nRestart the PS5 and load ZhiThemes without it.",
     "PS5 Theme Studio can't run together with {1}.\nRestart the PS5 and load PS5 Theme Studio without it.",
     "PS5 Theme Studio kann nicht zusammen mit {1} laufen.\nStarte die PS5 neu und lade PS5 Theme Studio ohne es.",
     "PS5 Theme Studio non può funzionare insieme a {1}.\nRiavvia la PS5 e carica PS5 Theme Studio senza di esso.",
     "PS5 Theme Studio no puede funcionar junto con {1}.\nReinicia la PS5 y carga PS5 Theme Studio sin él.",
     "PS5 Theme Studio ne peut pas fonctionner avec {1}.\nRedémarrez la PS5 et chargez PS5 Theme Studio sans lui."),
    # PS5 Theme Creator edition (patch 9): another HEN loaded after PS5 Theme Studio
    ("ZhiThemes turned itself off: %s was loaded.\n"
     "Two of them in the Home crash it. Restart the PS5 to use ZhiThemes again.",
     "PS5 Theme Studio turned itself off: {1} was loaded.\n"
     "Both together would crash the Home screen. Restart the PS5 to use PS5 Theme Studio again.",
     "PS5 Theme Studio hat sich ausgeschaltet: {1} wurde geladen.\n"
     "Beide zusammen würden den Startbildschirm abstürzen lassen. Starte die PS5 neu, um PS5 Theme Studio wieder zu nutzen.",
     "PS5 Theme Studio si è disattivato: è stato caricato {1}.\n"
     "Insieme farebbero bloccare la schermata Home. Riavvia la PS5 per usare di nuovo PS5 Theme Studio.",
     "PS5 Theme Studio se ha desactivado: se ha cargado {1}.\n"
     "Juntos harían fallar la pantalla de inicio. Reinicia la PS5 para volver a usar PS5 Theme Studio.",
     "PS5 Theme Studio s’est désactivé\u00a0: {1} a été chargé.\n"
     "Ensemble, ils feraient planter l’écran d’accueil. Redémarrez la PS5 pour réutiliser PS5 Theme Studio."),
    ("ZhiThemes %s crashed twice. Theme off (safe mode).\n"
     "Send your previous ZhiThemes.elf, then Options > ZhiThemes > Updates to report it.",
     "PS5 Theme Studio {1} crashed twice. Theme off (safe mode).\n"
     "Send your previous ELF, then Options > PS5 Theme Studio > Updates to report it.",
     "PS5 Theme Studio {1} ist zweimal abgestürzt. Theme aus (abgesicherter Modus).\n"
     "Sende deine vorherige ELF und melde es dann unter Optionen > PS5 Theme Studio > Updates.",
     "PS5 Theme Studio {1} si è bloccato due volte. Tema disattivato (modalità provvisoria).\n"
     "Invia il tuo ELF precedente, poi segnalalo in Opzioni > PS5 Theme Studio > Aggiornamenti.",
     "PS5 Theme Studio {1} ha fallado dos veces. Tema desactivado (modo seguro).\n"
     "Envía tu ELF anterior y luego informa del fallo en Opciones > PS5 Theme Studio > Actualizaciones.",
     "PS5 Theme Studio {1} a planté deux fois. Thème désactivé (mode sans échec).\n"
     "Envoyez votre ELF précédent, puis signalez-le dans Options > PS5 Theme Studio > Mises à jour."),
    ("ZhiThemes %s crashed twice, so ZhiThemes %e is back.\n"
     "Options > ZhiThemes > Updates: try again or report the problem.",
     "PS5 Theme Studio {1} crashed twice, so version {2} is back.\n"
     "Options > PS5 Theme Studio > Updates: try again or report the problem.",
     "PS5 Theme Studio {1} ist zweimal abgestürzt, daher ist Version {2} zurück.\n"
     "Optionen > PS5 Theme Studio > Updates: erneut versuchen oder das Problem melden.",
     "PS5 Theme Studio {1} si è bloccato due volte, quindi torna la versione {2}.\n"
     "Opzioni > PS5 Theme Studio > Aggiornamenti: riprova o segnala il problema.",
     "PS5 Theme Studio {1} ha fallado dos veces, así que vuelve la versión {2}.\n"
     "Opciones > PS5 Theme Studio > Actualizaciones: vuelve a intentarlo o informa del problema.",
     "PS5 Theme Studio {1} a planté deux fois, la version {2} est donc rétablie.\n"
     "Options > PS5 Theme Studio > Mises à jour\u00a0: réessayez ou signalez le problème."),
    ("(previous)", "(previous)", "(vorherige)", "(precedente)", "(anterior)", "(précédente)"),
    ("ZhiThemes: restart the PS5 to load the previous version.",
     "PS5 Theme Studio: restart the PS5 to load the previous version.",
     "PS5 Theme Studio: Starte die PS5 neu, um die vorherige Version zu laden.",
     "PS5 Theme Studio: riavvia la PS5 per caricare la versione precedente.",
     "PS5 Theme Studio: reinicia la PS5 para cargar la versión anterior.",
     "PS5 Theme Studio\u00a0: redémarrez la PS5 pour charger la version précédente."),
    ("ZhiThemes: SceShellUI not found",
     "PS5 Theme Studio: SceShellUI not found",
     "PS5 Theme Studio: SceShellUI nicht gefunden",
     "PS5 Theme Studio: SceShellUI non trovato",
     "PS5 Theme Studio: no se encontró SceShellUI",
     "PS5 Theme Studio\u00a0: SceShellUI introuvable"),
    ("ZhiThemes: SceShellUI not ready",
     "PS5 Theme Studio: SceShellUI not ready",
     "PS5 Theme Studio: SceShellUI nicht bereit",
     "PS5 Theme Studio: SceShellUI non pronto",
     "PS5 Theme Studio: SceShellUI no está listo",
     "PS5 Theme Studio\u00a0: SceShellUI n’est pas prêt"),
    # PS5 Theme Studio (patch 18)
    ("ZhiThemes is still busy (an upload or an install?).\nLoading goes on by itself when it is done.",
     "PS5 Theme Studio is still busy (an upload or an install?).\nLoading goes on by itself when it is done.",
     "PS5 Theme Studio ist noch beschäftigt (Upload oder Installation?).\nDas Laden geht danach von selbst weiter.",
     "PS5 Theme Studio è ancora occupato (un invio o un’installazione?).\nPoi il caricamento prosegue da solo.",
     "PS5 Theme Studio sigue ocupado (¿una subida o una instalación?).\nDespués, la carga continúa sola.",
     "PS5 Theme Studio est encore occupé (un envoi ou une installation\u00a0?).\nLe chargement reprend ensuite tout seul."),
    ("ZhiThemes: an older theme (OnionHEN) is active.\nReboot without it, then send ZhiThemes again.",
     "PS5 Theme Studio: an older theme (OnionHEN) is active.\nRestart without it, then send PS5 Theme Studio again.",
     "PS5 Theme Studio: Ein älteres Theme (OnionHEN) ist aktiv.\nStarte ohne es neu und sende PS5 Theme Studio dann erneut.",
     "PS5 Theme Studio: è attivo un tema più vecchio (OnionHEN).\nRiavvia senza di esso, poi invia di nuovo PS5 Theme Studio.",
     "PS5 Theme Studio: hay un tema más antiguo (OnionHEN) activo.\nReinicia sin él y vuelve a enviar PS5 Theme Studio.",
     "PS5 Theme Studio\u00a0: un ancien thème (OnionHEN) est actif.\nRedémarrez sans lui, puis renvoyez PS5 Theme Studio."),
    ("ZhiThemes: injection failed",
     "PS5 Theme Studio: injection failed",
     "PS5 Theme Studio: Einschleusen fehlgeschlagen",
     "PS5 Theme Studio: iniezione non riuscita",
     "PS5 Theme Studio: falló la inyección",
     "PS5 Theme Studio\u00a0: échec de l’injection"),
    ("ZhiThemes DIAGNOSTIC build: everything goes to /data/ZhiThemes/Logs and Dumps.\n"
     "Use the normal ZhiThemes.elf for everyday use.",
     "PS5 Theme Studio DIAGNOSTIC build: everything goes to /data/ZhiThemes/Logs and Dumps.\n"
     "Use the normal ELF for everyday use.",
     "PS5 Theme Studio DIAGNOSE-Version: Alles landet in /data/ZhiThemes/Logs und Dumps.\n"
     "Nutze für den Alltag die normale ELF.",
     "PS5 Theme Studio versione di DIAGNOSTICA: tutto va in /data/ZhiThemes/Logs e Dumps.\n"
     "Per l'uso quotidiano usa l'ELF normale.",
     "PS5 Theme Studio, versión de DIAGNÓSTICO: todo va a /data/ZhiThemes/Logs y Dumps.\n"
     "Para el uso diario usa el ELF normal.",
     "PS5 Theme Studio, version de DIAGNOSTIC\u00a0: tout va dans /data/ZhiThemes/Logs et Dumps.\n"
     "Utilisez l’ELF normal au quotidien."),
    ("ZhiThemes %s is installed.\nRestart the PS5 to use it.",
     "PS5 Theme Studio {1} is installed.\nRestart the PS5 to use it.",
     "PS5 Theme Studio {1} ist installiert.\nStarte die PS5 neu, um es zu nutzen.",
     "PS5 Theme Studio {1} è installato.\nRiavvia la PS5 per usarlo.",
     "PS5 Theme Studio {1} está instalado.\nReinicia la PS5 para usarlo.",
     "PS5 Theme Studio {1} est installé.\nRedémarrez la PS5 pour l’utiliser."),
    ("ZhiThemes: ShellUI crashed twice in a row.\nTheme off (safe mode). Send ZhiThemes.elf again.",
     "PS5 Theme Studio: ShellUI crashed twice in a row.\nTheme off (safe mode). Send the ELF again.",
     "PS5 Theme Studio: Die ShellUI ist zweimal hintereinander abgestürzt.\nTheme aus (abgesicherter Modus). Sende die ELF erneut.",
     "PS5 Theme Studio: ShellUI si è bloccata due volte di seguito.\nTema disattivato (modalità provvisoria). Invia di nuovo l'ELF.",
     "PS5 Theme Studio: ShellUI ha fallado dos veces seguidas.\nTema desactivado (modo seguro). Vuelve a enviar el ELF.",
     "PS5 Theme Studio\u00a0: ShellUI a planté deux fois de suite.\nThème désactivé (mode sans échec). Renvoyez l’ELF."),
    # PS5 Theme Creator edition (patch 11): Home Screen Manager and LiveShell come with the payload
    ("ZhiThemes: Home Screen Manager could not be started (no ELF loader on port %s).",
     "PS5 Theme Studio: Home Screen Manager could not be started (no ELF loader on port {1}).",
     "PS5 Theme Studio: Home Screen Manager konnte nicht gestartet werden (kein ELF-Loader auf Port {1}).",
     "PS5 Theme Studio: impossibile avviare Home Screen Manager (nessun ELF loader sulla porta {1}).",
     "PS5 Theme Studio: no se pudo iniciar Home Screen Manager (no hay ELF loader en el puerto {1}).",
     "PS5 Theme Studio\u00a0: impossible de lancer Home Screen Manager (aucun chargeur ELF sur le port {1})."),
    ("ZhiThemes: Home Screen Manager was not started: another app uses its port %s. "
     "Its start can be turned off under Options > PS5 Theme Studio > Tools.",
     "PS5 Theme Studio: Home Screen Manager was not started: another app uses its port {1}. "
     "Its start can be turned off under Options > PS5 Theme Studio > Tools.",
     "PS5 Theme Studio: Home Screen Manager wurde nicht gestartet: Eine andere App nutzt seinen Port {1}. "
     "Der Start lässt sich unter Optionen > PS5 Theme Studio > Werkzeuge abschalten.",
     "PS5 Theme Studio: Home Screen Manager non è stato avviato: un'altra app usa la sua porta {1}. "
     "L'avvio si può disattivare in Opzioni > PS5 Theme Studio > Strumenti.",
     "PS5 Theme Studio: Home Screen Manager no se ha iniciado: otra app usa su puerto {1}. "
     "Su inicio se puede desactivar en Opciones > PS5 Theme Studio > Herramientas.",
     "PS5 Theme Studio\u00a0: Home Screen Manager n’a pas été lancé\u00a0: une autre app utilise son port {1}. "
     "Son lancement peut être désactivé dans Options > PS5 Theme Studio > Outils."),
    ("ZhiThemes: Home Screen Manager was not started: Home Hider is still running. Restart the PS5.",
     "PS5 Theme Studio: Home Screen Manager was not started: Home Hider is still running. Restart the PS5.",
     "PS5 Theme Studio: Home Screen Manager wurde nicht gestartet: Home Hider läuft noch. Starte die PS5 neu.",
     "PS5 Theme Studio: Home Screen Manager non è stato avviato: Home Hider è ancora in esecuzione. Riavvia la PS5.",
     "PS5 Theme Studio: Home Screen Manager no se ha iniciado: Home Hider sigue en marcha. Reinicia la PS5.",
     "PS5 Theme Studio\u00a0: Home Screen Manager n’a pas été lancé\u00a0: Home Hider est encore actif. Redémarrez la PS5."),
    ("ZhiThemes: LiveShell could not be started (no ELF loader on port %s).",
     "PS5 Theme Studio: LiveShell could not be started (no ELF loader on port {1}).",
     "PS5 Theme Studio: LiveShell konnte nicht gestartet werden (kein ELF-Loader auf Port {1}).",
     "PS5 Theme Studio: impossibile avviare LiveShell (nessun ELF loader sulla porta {1}).",
     "PS5 Theme Studio: no se pudo iniciar LiveShell (no hay ELF loader en el puerto {1}).",
     "PS5 Theme Studio\u00a0: impossible de lancer LiveShell (aucun chargeur ELF sur le port {1})."),
]

# the module's messages (the prefix "PS5 Theme Studio: " comes in front)
_MODULE = [
    ("installing %s from USB...",
     "installing {1} from USB...",
     "Installiere {1} vom USB-Stick ...",
     "Installazione di {1} dalla chiavetta USB...",
     "Instalando {1} desde la memoria USB...",
     "Installation de {1} depuis la clé USB…"),
    ("installing %s from the Install folder...",
     "installing {1} from the Install folder...",
     "Installiere {1} aus dem Install-Ordner ...",
     "Installazione di {1} dalla cartella Install...",
     "Instalando {1} desde la carpeta Install...",
     "Installation de {1} depuis le dossier Install…"),
    ("theme %s installed from USB and in use",
     "theme {1} installed from USB and in use",
     "Theme {1} vom USB-Stick installiert und aktiv",
     "Tema {1} installato dalla chiavetta USB e in uso",
     "Tema {1} instalado desde la memoria USB y en uso",
     "Thème {1} installé depuis la clé USB et utilisé", USB_OFF),
    ("theme %s installed and in use",
     "theme {1} installed and in use",
     "Theme {1} installiert und aktiv",
     "Tema {1} installato e in uso",
     "Tema {1} instalado y en uso",
     "Thème {1} installé et utilisé", USB_OFF),
    ("theme %s installed from the Install folder and in use",
     "theme {1} installed from the Install folder and in use",
     "Theme {1} aus dem Install-Ordner installiert und aktiv",
     "Tema {1} installato dalla cartella Install e in uso",
     "Tema {1} instalado desde la carpeta Install y en uso",
     "Thème {1} installé depuis le dossier Install et utilisé"),
    ("theme %s in use",
     "theme {1} in use",
     "Theme {1} aktiv",
     "Tema {1} in uso",
     "Tema {1} en uso",
     "Thème {1} utilisé", USB_OFF),
    ("%s themes installed from the Install folder; in use: %s",
     "{1} themes installed from the Install folder; in use: {2}",
     "{1} Themes aus dem Install-Ordner installiert; aktiv: {2}",
     "{1} temi installati dalla cartella Install; in uso: {2}",
     "{1} temas instalados desde la carpeta Install; en uso: {2}",
     "{1} thèmes installés depuis le dossier Install\u00a0; utilisé\u00a0: {2}"),
    ("%s not installed: %e (now %s.failed)",
     "{1} not installed: {2} (now {3}.failed)",
     "{1} nicht installiert: {2} (jetzt {3}.failed)",
     "{1} non installato: {2} (ora {3}.failed)",
     "{1} no instalado: {2} (ahora {3}.failed)",
     "{1} non installé\u00a0: {2} (maintenant {3}.failed)"),
    ("%s not installed: %e",
     "{1} not installed: {2}",
     "{1} nicht installiert: {2}",
     "{1} non installato: {2}",
     "{1} no instalado: {2}",
     "{1} non installé\u00a0: {2}"),
    ("%s file(s) of %s left out (wrong type or too big, see the log)",
     "{1} file(s) of {2} left out (wrong type or too big, see the log)",
     "{1} Datei(en) von {2} ausgelassen (falscher Typ oder zu groß, siehe Log)",
     "{1} file di {2} esclusi (tipo errato o troppo grandi, vedi il log)",
     "{1} archivo(s) de {2} omitidos (tipo incorrecto o demasiado grandes, mira el registro)",
     "{1} fichier(s) de {2} ignoré(s) (mauvais type ou trop volumineux, voir le journal)"),
    ("off (PS5 default). Options on a tile > ZhiThemes to pick a theme again.",
     "off (PS5 default). Options on a tile > PS5 Theme Studio to pick a theme again.",
     "Aus (PS5-Standard). Optionen auf einer Kachel > PS5 Theme Studio, um wieder ein Theme zu wählen.",
     "Disattivato (predefinito PS5). Opzioni su un riquadro > PS5 Theme Studio per scegliere di nuovo un tema.",
     "Desactivado (predeterminado de PS5). Opciones en un mosaico > PS5 Theme Studio para elegir de nuevo un tema.",
     "Désactivé (PS5 par défaut). Options sur une vignette > PS5 Theme Studio pour choisir à nouveau un thème."),
    ("avatar %s is not a picture the PS5 can show",
     "avatar {1} is not a picture the PS5 can show",
     "Avatar {1} ist kein Bild, das die PS5 anzeigen kann",
     "L'avatar {1} non è un'immagine che la PS5 può mostrare",
     "El avatar {1} no es una imagen que la PS5 pueda mostrar",
     "L’avatar {1} n’est pas une image que la PS5 peut afficher"),
    ("avatar %s has %s frames (the PS5 plays 150): shown still",
     "avatar {1} has {2} frames (the PS5 plays 150): shown still",
     "Avatar {1} hat {2} Bilder (die PS5 spielt 150 ab): wird als Standbild gezeigt",
     "L'avatar {1} ha {2} fotogrammi (la PS5 ne riproduce 150): mostrato come immagine fissa",
     "El avatar {1} tiene {2} fotogramas (la PS5 reproduce 150): se muestra fijo",
     "L’avatar {1} a {2} images (la PS5 en lit 150)\u00a0: affiché en image fixe"),
    ("avatar %s is %sx%s (the PS5 plays 300x300): shown still",
     "avatar {1} is {2}x{3} (the PS5 plays 300x300): shown still",
     "Avatar {1} ist {2}x{3} (die PS5 spielt 300x300 ab): wird als Standbild gezeigt",
     "L'avatar {1} è {2}x{3} (la PS5 riproduce 300x300): mostrato come immagine fissa",
     "El avatar {1} mide {2}x{3} (la PS5 reproduce 300x300): se muestra fijo",
     "L’avatar {1} fait {2}x{3} (la PS5 lit du 300x300)\u00a0: affiché en image fixe"),
    ("avatar %s is too big to play: shown still",
     "avatar {1} is too big to play: shown still",
     "Avatar {1} ist zu groß zum Abspielen: wird als Standbild gezeigt",
     "L'avatar {1} è troppo grande per essere riprodotto: mostrato come immagine fissa",
     "El avatar {1} es demasiado grande para reproducirse: se muestra fijo",
     "L’avatar {1} est trop volumineux pour être lu\u00a0: affiché en image fixe"),
    ("backing up the themes to the USB stick...",
     "backing up the themes to the USB drive...",
     "Sichere die Themes auf den USB-Stick ...",
     "Backup dei temi sulla chiavetta USB...",
     "Copiando los temas a la memoria USB...",
     "Sauvegarde des thèmes sur la clé USB…"),
    ("copying the screen dump to the USB stick...",
     "copying the screen dump to the USB drive...",
     "Kopiere den Bildschirm-Dump auf den USB-Stick ...",
     "Copia del dump dello schermo sulla chiavetta USB...",
     "Copiando el volcado de pantalla a la memoria USB...",
     "Copie du dump d’écran sur la clé USB…"),
    ("making the problem report...",
     "making the problem report...",
     "Erstelle den Fehlerbericht ...",
     "Creazione della segnalazione del problema...",
     "Creando el informe del problema...",
     "Création du rapport de problème…"),
    ("backup: %e", "backup: {1}", "Sicherung: {1}", "Backup: {1}", "Copia de seguridad: {1}", "Sauvegarde\u00a0: {1}"),
    ("logs: %e", "logs: {1}", "Logs: {1}", "Log: {1}", "Registros: {1}", "Journaux\u00a0: {1}"),
    ("dump: %e", "dump: {1}", "Dump: {1}", "Dump: {1}", "Volcado: {1}", "Dump\u00a0: {1}"),
    ("report: %e", "report: {1}", "Fehlerbericht: {1}", "Segnalazione: {1}", "Informe: {1}", "Rapport\u00a0: {1}"),
    ("problem report saved on the PS5 (no USB stick): get it in the editor, Logs tab: %s",
     "problem report saved on the PS5 (no USB drive): get it in the editor, Logs tab: {1}",
     "Fehlerbericht auf der PS5 gespeichert (kein USB-Stick): Du findest ihn im Editor, Tab Logs: {1}",
     "Segnalazione salvata sulla PS5 (nessuna chiavetta USB): la trovi nell'editor, scheda Log: {1}",
     "Informe guardado en la PS5 (sin memoria USB): lo encontrarás en el editor, pestaña Registros: {1}",
     "Rapport enregistré sur la PS5 (pas de clé USB)\u00a0: récupérez-le dans l’éditeur, onglet Journaux\u00a0: {1}"),
    ("problem report saved to USB: %s (%s). Send that file.",
     "problem report saved to USB: {1} ({2}). Send that file.",
     "Fehlerbericht auf USB gespeichert: {1} ({2}). Sende diese Datei.",
     "Segnalazione salvata su USB: {1} ({2}). Invia quel file.",
     "Informe guardado en USB: {1} ({2}). Envía ese archivo.",
     "Rapport enregistré sur la clé USB\u00a0: {1} ({2}). Envoyez ce fichier."),
    # the rows with "failed" first: the row without it would match them too
    ("themes backed up to USB: %s (%s files, %s, %s failed)",
     "themes backed up to USB: {1} ({2} files, {3}, {4} failed)",
     "Themes auf USB gesichert: {1} ({2} Dateien, {3}, {4} fehlgeschlagen)",
     "Temi salvati su USB: {1} ({2} file, {3}, {4} non riusciti)",
     "Temas guardados en USB: {1} ({2} archivos, {3}, {4} con error)",
     "Thèmes sauvegardés sur la clé USB\u00a0: {1} ({2} fichiers, {3}, {4} en échec)"),
    ("logs copied to USB: %s (%s files, %s, %s failed)",
     "logs copied to USB: {1} ({2} files, {3}, {4} failed)",
     "Logs auf USB kopiert: {1} ({2} Dateien, {3}, {4} fehlgeschlagen)",
     "Log copiati su USB: {1} ({2} file, {3}, {4} non riusciti)",
     "Registros copiados a USB: {1} ({2} archivos, {3}, {4} con error)",
     "Journaux copiés sur la clé USB\u00a0: {1} ({2} fichiers, {3}, {4} en échec)"),
    ("screen dump copied to USB: %s (%s files, %s, %s failed)",
     "screen dump copied to USB: {1} ({2} files, {3}, {4} failed)",
     "Bildschirm-Dump auf USB kopiert: {1} ({2} Dateien, {3}, {4} fehlgeschlagen)",
     "Dump dello schermo copiato su USB: {1} ({2} file, {3}, {4} non riusciti)",
     "Volcado de pantalla copiado a USB: {1} ({2} archivos, {3}, {4} con error)",
     "Dump d’écran copié sur la clé USB\u00a0: {1} ({2} fichiers, {3}, {4} en échec)"),
    ("themes backed up to USB: %s (%s files, %s)",
     "themes backed up to USB: {1} ({2} files, {3})",
     "Themes auf USB gesichert: {1} ({2} Dateien, {3})",
     "Temi salvati su USB: {1} ({2} file, {3})",
     "Temas guardados en USB: {1} ({2} archivos, {3})",
     "Thèmes sauvegardés sur la clé USB\u00a0: {1} ({2} fichiers, {3})"),
    ("logs copied to USB: %s (%s files, %s)",
     "logs copied to USB: {1} ({2} files, {3})",
     "Logs auf USB kopiert: {1} ({2} Dateien, {3})",
     "Log copiati su USB: {1} ({2} file, {3})",
     "Registros copiados a USB: {1} ({2} archivos, {3})",
     "Journaux copiés sur la clé USB\u00a0: {1} ({2} fichiers, {3})"),
    ("screen dump copied to USB: %s (%s files, %s)",
     "screen dump copied to USB: {1} ({2} files, {3})",
     "Bildschirm-Dump auf USB kopiert: {1} ({2} Dateien, {3})",
     "Dump dello schermo copiato su USB: {1} ({2} file, {3})",
     "Volcado de pantalla copiado a USB: {1} ({2} archivos, {3})",
     "Dump d’écran copié sur la clé USB\u00a0: {1} ({2} fichiers, {3})"),
    ("reloading the theme...",
     "reloading the theme...",
     "Lade das Theme neu ...",
     "Ricaricamento del tema...",
     "Recargando el tema...",
     "Rechargement du thème…"),
    ("picture cache cleared (%s files, %s). The Home makes what it needs again.",
     "picture cache cleared ({1} files, {2}). The Home screen makes what it needs again.",
     "Bildercache geleert ({1} Dateien, {2}). Der Startbildschirm erstellt neu, was er braucht.",
     "Cache delle immagini svuotata ({1} file, {2}). La Home ricrea ciò che le serve.",
     "Caché de imágenes vaciada ({1} archivos, {2}). La pantalla de inicio vuelve a crear lo que necesita.",
     "Cache d’images vidé ({1} fichiers, {2}). L’écran d’accueil recrée ce dont il a besoin."),
    # PS5 Theme Creator edition (patch 10): Tools > Editor and About open the PS5 browser
    ("the PS5 browser could not be opened. Open %s on your PC or phone.",
     "the PS5 browser could not be opened. Open {1} on your PC or phone.",
     "Der PS5-Browser ließ sich nicht öffnen. Öffne {1} auf dem PC oder Handy.",
     "Impossibile aprire il browser della PS5. Apri {1} sul PC o sul telefono.",
     "No se pudo abrir el navegador de la PS5. Abre {1} en el PC o en el móvil.",
     "Impossible d’ouvrir le navigateur de la PS5. Ouvrez {1} sur le PC ou le téléphone."),
    # the updater (zt_update.cpp)
    ("version %s is the latest.",
     "version {1} is the latest.",
     "Version {1} ist aktuell.",
     "La versione {1} è la più recente.",
     "La versión {1} es la más reciente.",
     "La version {1} est la plus récente."),
    ("cannot check for updates: %s",
     "cannot check for updates: {1}",
     "Suche nach Updates nicht möglich: {1}",
     "impossibile cercare aggiornamenti: {1}",
     "no se pueden buscar actualizaciones: {1}",
     "impossible de rechercher des mises à jour\u00a0: {1}"),
    ("version %s is available. Options on a tile > ZhiThemes > Updates, or the update button in the editor.",
     "version {1} is available. Options on a tile > PS5 Theme Studio > Updates, or the update button in the editor.",
     "Version {1} ist verfügbar. Optionen auf einer Kachel > PS5 Theme Studio > Updates oder die Update-Schaltfläche im Editor.",
     "È disponibile la versione {1}. Opzioni su un riquadro > PS5 Theme Studio > Aggiornamenti, "
     "oppure il pulsante di aggiornamento nell'editor.",
     "La versión {1} está disponible. Opciones en un mosaico > PS5 Theme Studio > Actualizaciones, "
     "o el botón de actualización del editor.",
     "La version {1} est disponible. Options sur une vignette > PS5 Theme Studio > Mises à jour, "
     "ou le bouton de mise à jour de l’éditeur."),
    ("downloading version %s...",
     "downloading version {1}...",
     "Lade Version {1} herunter ...",
     "Download della versione {1}...",
     "Descargando la versión {1}...",
     "Téléchargement de la version {1}…"),
    ("update download failed: %s",
     "update download failed: {1}",
     "Download des Updates fehlgeschlagen: {1}",
     "download dell'aggiornamento non riuscito: {1}",
     "falló la descarga de la actualización: {1}",
     "échec du téléchargement de la mise à jour\u00a0: {1}"),
    ("the downloaded update is damaged; try again",
     "the downloaded update is damaged; try again",
     "Das heruntergeladene Update ist beschädigt; versuche es noch einmal.",
     "L'aggiornamento scaricato è danneggiato; riprova.",
     "La actualización descargada está dañada; inténtalo de nuevo.",
     "La mise à jour téléchargée est endommagée\u00a0; réessayez."),
    ("version %s downloaded. Starting it now...",
     "version {1} downloaded. Starting it now...",
     "Version {1} heruntergeladen. Sie startet jetzt ...",
     "Versione {1} scaricata. Avvio in corso...",
     "Versión {1} descargada. Iniciándola ahora...",
     "Version {1} téléchargée. Démarrage…"),
    ("version %s is installed. Restart the PS5 to use it (the ELF loader did not answer).",
     "version {1} is installed. Restart the PS5 to use it (the ELF loader did not answer).",
     "Version {1} ist installiert. Starte die PS5 neu, um sie zu nutzen (der ELF-Loader hat nicht geantwortet).",
     "La versione {1} è installata. Riavvia la PS5 per usarla (l'ELF loader non ha risposto).",
     "La versión {1} está instalada. Reinicia la PS5 para usarla (el ELF loader no respondió).",
     "La version {1} est installée. Redémarrez la PS5 pour l’utiliser (le chargeur ELF n’a pas répondu)."),
    ("version %s is installed. Restart the PS5 to use it (on this firmware ZhiThemes cannot be replaced while it runs).",
     "version {1} is installed. Restart the PS5 to use it "
     "(on this firmware PS5 Theme Studio cannot be replaced while it runs).",
     "Version {1} ist installiert. Starte die PS5 neu, um sie zu nutzen "
     "(auf dieser Firmware kann PS5 Theme Studio nicht im laufenden Betrieb ersetzt werden).",
     "La versione {1} è installata. Riavvia la PS5 per usarla "
     "(su questo firmware PS5 Theme Studio non può essere sostituito mentre è in esecuzione).",
     "La versión {1} está instalada. Reinicia la PS5 para usarla "
     "(en este firmware PS5 Theme Studio no se puede sustituir mientras está en marcha).",
     "La version {1} est installée. Redémarrez la PS5 pour l’utiliser "
     "(sur ce firmware, PS5 Theme Studio ne peut pas être remplacé pendant qu’il tourne)."),
    ("version %s is installed. Restart the PS5 to use it (ZhiThemes was already loaded %s times since the PS5 started).",
     "version {1} is installed. Restart the PS5 to use it "
     "(PS5 Theme Studio was already loaded {2} times since the PS5 started).",
     "Version {1} ist installiert. Starte die PS5 neu, um sie zu nutzen "
     "(PS5 Theme Studio wurde seit dem Start der PS5 schon {2}-mal geladen).",
     "La versione {1} è installata. Riavvia la PS5 per usarla "
     "(PS5 Theme Studio è già stato caricato {2} volte dall'avvio della PS5).",
     "La versión {1} está instalada. Reinicia la PS5 para usarla "
     "(PS5 Theme Studio ya se ha cargado {2} veces desde que se encendió la PS5).",
     "La version {1} est installée. Redémarrez la PS5 pour l’utiliser "
     "(PS5 Theme Studio a déjà été chargé {2} fois depuis le démarrage de la PS5)."),
    ("ZhiThemes will check for updates by itself (once a day).",
     "checks for updates by itself now (once a day).",
     "Sucht jetzt selbst nach Updates (einmal am Tag).",
     "Ora cerca aggiornamenti da solo (una volta al giorno).",
     "Ahora busca actualizaciones automáticamente (una vez al día).",
     "Recherche désormais les mises à jour automatiquement (une fois par jour)."),
    ("automatic update checks off.",
     "automatic update checks off.",
     "Automatische Update-Suche aus.",
     "Ricerca automatica degli aggiornamenti disattivata.",
     "Búsqueda automática de actualizaciones desactivada.",
     "Recherche automatique des mises à jour désactivée."),
    # the diagnostic build's tools menu is English only: its path stays English
    ("screen dump on. Open the screens you want, then Tools > Screen dump to USB again.",
     "screen dump on. Open the screens you want, then Tools > Screen dump + decrypted apps to USB again.",
     "Bildschirm-Dump an. Öffne die gewünschten Bildschirme, dann erneut Werkzeuge > Screen dump + decrypted apps to USB.",
     "Dump dello schermo attivo. Apri le schermate che vuoi, poi di nuovo Strumenti > Screen dump + decrypted apps to USB.",
     "Volcado de pantalla activado. Abre las pantallas que quieras y luego otra vez Herramientas > Screen dump + decrypted apps to USB.",
     "Dump d’écran activé. Ouvrez les écrans voulus, puis à nouveau Outils > Screen dump + decrypted apps to USB."),
    # PS5 Theme Creator edition (patch 11): Tools > Home Screen Manager on/off, live wallpaper on/off
    ("Home Screen Manager starts with PS5 Theme Studio again.",
     "Home Screen Manager starts with PS5 Theme Studio again.",
     "Home Screen Manager startet wieder mit PS5 Theme Studio.",
     "Home Screen Manager si avvia di nuovo con PS5 Theme Studio.",
     "Home Screen Manager vuelve a iniciarse con PS5 Theme Studio.",
     "Home Screen Manager se lance de nouveau avec PS5 Theme Studio."),
    ("Home Screen Manager is on, but it cannot start: another app uses its port 9797.",
     "Home Screen Manager is on, but it cannot start: another app uses its port 9797.",
     "Home Screen Manager ist an, kann aber nicht starten: Eine andere App nutzt seinen Port 9797.",
     "Home Screen Manager è attivo, ma non può avviarsi: un'altra app usa la sua porta 9797.",
     "Home Screen Manager está activado, pero no puede iniciarse: otra app usa su puerto 9797.",
     "Home Screen Manager est activé, mais ne peut pas se lancer\u00a0: une autre app utilise son port 9797."),
    ("Home Screen Manager is on: it starts in a few seconds.",
     "Home Screen Manager is on: it starts in a few seconds.",
     "Home Screen Manager ist an: Er startet in ein paar Sekunden.",
     "Home Screen Manager è attivo: si avvia tra pochi secondi.",
     "Home Screen Manager está activado: se inicia en unos segundos.",
     "Home Screen Manager est activé\u00a0: il se lance dans quelques secondes."),
    ("Home Screen Manager no longer starts with PS5 Theme Studio. It keeps running until the PS5 restarts.",
     "Home Screen Manager no longer starts with PS5 Theme Studio. It keeps running until the PS5 restarts.",
     "Home Screen Manager startet nicht mehr mit PS5 Theme Studio. Er läuft weiter, bis die PS5 neu startet.",
     "Home Screen Manager non si avvia più con PS5 Theme Studio. Resta attivo fino al riavvio della PS5.",
     "Home Screen Manager ya no se inicia con PS5 Theme Studio. Sigue en marcha hasta que se reinicie la PS5.",
     "Home Screen Manager ne se lance plus avec PS5 Theme Studio. Il reste actif jusqu’au redémarrage de la PS5."),
    ("Home Screen Manager no longer starts with PS5 Theme Studio.",
     "Home Screen Manager no longer starts with PS5 Theme Studio.",
     "Home Screen Manager startet nicht mehr mit PS5 Theme Studio.",
     "Home Screen Manager non si avvia più con PS5 Theme Studio.",
     "Home Screen Manager ya no se inicia con PS5 Theme Studio.",
     "Home Screen Manager ne se lance plus avec PS5 Theme Studio."),
    ("The live wallpaper is on: LiveShell starts in a few seconds.",
     "The live wallpaper is on: LiveShell starts in a few seconds.",
     "Der Live-Hintergrund ist an: LiveShell startet in ein paar Sekunden.",
     "Lo sfondo animato è attivo: LiveShell si avvia tra pochi secondi.",
     "El fondo animado está activado: LiveShell se inicia en unos segundos.",
     "Le fond d’écran animé est activé\u00a0: LiveShell se lance dans quelques secondes."),
    ("The live wallpaper is on.", "The live wallpaper is on.", "Der Live-Hintergrund ist an.",
     "Lo sfondo animato è attivo.", "El fondo animado está activado.", "Le fond d’écran animé est activé."),
    ("The live wallpaper is off.", "The live wallpaper is off.", "Der Live-Hintergrund ist aus.",
     "Lo sfondo animato è disattivato.", "El fondo animado está desactivado.", "Le fond d’écran animé est désactivé."),
]

# reasons the module gives (alone after the prefix, or inside a message above as "%e")
_REASONS = [
    ("broken ZIP file", "broken ZIP file", "beschädigte ZIP-Datei", "file ZIP danneggiato",
     "archivo ZIP dañado", "fichier ZIP endommagé"),
    ("too many files in this pack", "too many files in this pack", "zu viele Dateien in diesem Paket",
     "troppi file in questo pacchetto", "demasiados archivos en este paquete", "trop de fichiers dans ce pack"),
    ("pack too big (more than 4 GB unpacked)", "pack too big (more than 4 GB unpacked)",
     "Paket zu groß (entpackt mehr als 4 GB)", "pacchetto troppo grande (oltre 4 GB decompresso)",
     "paquete demasiado grande (más de 4 GB descomprimido)", "pack trop volumineux (plus de 4 Go décompressé)"),
    ("cannot read theme.json", "cannot read theme.json", "theme.json kann nicht gelesen werden",
     "impossibile leggere theme.json", "no se puede leer theme.json", "impossible de lire theme.json"),
    ("cannot read theme.ztheme", "cannot read theme.ztheme", "theme.ztheme kann nicht gelesen werden",
     "impossibile leggere theme.ztheme", "no se puede leer theme.ztheme", "impossible de lire theme.ztheme"),
    ("theme.json of this pack is not a ZhiThemes theme (format 2)",
     "theme.json of this pack is not a valid theme (format 2)",
     "theme.json in diesem Paket ist kein gültiges Theme (Format 2)",
     "il theme.json di questo pacchetto non è un tema valido (formato 2)",
     "el theme.json de este paquete no es un tema válido (formato 2)",
     "le theme.json de ce pack n’est pas un thème valide (format 2)"),
    ("no theme.json in this pack", "no theme.json in this pack", "kein theme.json in diesem Paket",
     "nessun theme.json in questo pacchetto", "no hay theme.json en este paquete", "aucun theme.json dans ce pack"),
    ("not a theme (too big for a theme text)", "not a theme (too big for a theme text)",
     "kein Theme (zu groß für einen Theme-Text)", "non è un tema (troppo grande per un testo di tema)",
     "no es un tema (demasiado grande para un texto de tema)", "pas un thème (trop volumineux pour un texte de thème)"),
    ('no theme.json and no "var THEME = {...}" block: not a ZhiThemes theme',
     'no theme.json and no "var THEME = {...}" block: not a valid theme',
     'kein theme.json und kein Block "var THEME = {...}": kein gültiges Theme',
     'nessun theme.json e nessun blocco "var THEME = {...}": non è un tema valido',
     'no hay theme.json ni bloque "var THEME = {...}": no es un tema válido',
     'aucun theme.json ni bloc "var THEME = {...}"\u00a0: pas un thème valide'),
    ("cannot open", "cannot open", "kann nicht geöffnet werden", "impossibile aprire", "no se puede abrir",
     "impossible d’ouvrir"),
    # before "cannot write %s"
    ("cannot write the theme file", "cannot write the theme file",
     "die Theme-Datei kann nicht geschrieben werden", "impossibile scrivere il file del tema",
     "no se puede escribir el archivo del tema", "impossible d’écrire le fichier du thème"),
    ("cannot write to the USB stick", "cannot write to the USB drive",
     "auf den USB-Stick kann nicht geschrieben werden", "impossibile scrivere sulla chiavetta USB",
     "no se puede escribir en la memoria USB", "impossible d’écrire sur la clé USB"),
    # PS5 Theme Creator edition (patch 11): Tools > Home Screen Manager on/off, live wallpaper on/off
    ("Home Screen Manager is not running", "Home Screen Manager is not running", "Home Screen Manager läuft nicht",
     "Home Screen Manager non è in esecuzione", "Home Screen Manager no está en marcha", "Home Screen Manager n’est pas lancé"),
    ("cannot write to the ZhiThemes folder", "cannot write to the ZhiThemes folder",
     "in den ZhiThemes-Ordner kann nicht geschrieben werden", "impossibile scrivere nella cartella ZhiThemes",
     "no se puede escribir en la carpeta ZhiThemes", "impossible d’écrire dans le dossier ZhiThemes"),
    # PS5 Theme Studio (patch 20)
    ("cannot write the files of this theme (is the storage full?)",
     "cannot write the files of this theme (is the storage full?)",
     "die Dateien dieses Themes können nicht geschrieben werden (ist der Speicher voll?)",
     "impossibile scrivere i file di questo tema (memoria piena?)",
     "no se pueden escribir los archivos de este tema (¿almacenamiento lleno?)",
     "impossible d’écrire les fichiers de ce thème (stockage plein\u00a0?)"),
    ("the file cannot be read to its end (damaged, or the USB stick was taken out?)",
     "the file cannot be read to its end (damaged, or the USB stick was taken out?)",
     "die Datei lässt sich nicht bis zum Ende lesen (beschädigt, oder USB-Stick abgezogen?)",
     "impossibile leggere il file fino alla fine (danneggiato, o chiavetta USB rimossa?)",
     "no se puede leer el archivo hasta el final (¿dañado o memoria USB retirada?)",
     "impossible de lire le fichier jusqu’au bout (endommagé, ou clé USB retirée\u00a0?)"),
    ("cannot write %s", "cannot write {1}", "{1} kann nicht geschrieben werden", "impossibile scrivere {1}",
     "no se puede escribir {1}", "impossible d’écrire {1}"),
    ("no USB stick found", "no USB drive found", "kein USB-Stick gefunden", "nessuna chiavetta USB trovata",
     "no se encontró ninguna memoria USB", "aucune clé USB trouvée"),
    ("cannot make %s (errno %s)", "cannot make {1} (errno {2})", "{1} kann nicht angelegt werden (errno {2})",
     "impossibile creare {1} (errno {2})", "no se puede crear {1} (errno {2})", "impossible de créer {1} (errno {2})"),
    ("nothing could be copied (USB stick full or read only?)",
     "nothing could be copied (USB drive full or read-only?)",
     "es konnte nichts kopiert werden (USB-Stick voll oder schreibgeschützt?)",
     "non è stato possibile copiare nulla (chiavetta USB piena o di sola lettura?)",
     "no se pudo copiar nada (¿memoria USB llena o de solo lectura?)",
     "rien n’a pu être copié (clé USB pleine ou en lecture seule\u00a0?)"),
    ("no theme %s", "no theme {1}", "kein Theme {1}", "nessun tema {1}", "no existe el tema {1}", "aucun thème {1}"),
    ("another theme is being installed", "another theme is being installed",
     "ein anderes Theme wird gerade installiert", "è in corso l'installazione di un altro tema",
     "ya se está instalando otro tema", "un autre thème est en cours d’installation"),
    ("the update information is not valid", "the update information is not valid",
     "die Update-Informationen sind ungültig", "le informazioni sull'aggiornamento non sono valide",
     "la información de la actualización no es válida", "les informations de mise à jour ne sont pas valides"),
    ("the update information is incomplete", "the update information is incomplete",
     "die Update-Informationen sind unvollständig", "le informazioni sull'aggiornamento sono incomplete",
     "la información de la actualización está incompleta", "les informations de mise à jour sont incomplètes"),
    ("the update information is not signed by PS5 Theme Studio",
     "the update information is not signed by PS5 Theme Studio",
     "die Update-Informationen sind nicht von PS5 Theme Studio signiert",
     "le informazioni sull'aggiornamento non sono firmate da PS5 Theme Studio",
     "la información de la actualización no está firmada por PS5 Theme Studio",
     "les informations de mise à jour ne sont pas signées par PS5 Theme Studio"),
    ("wait, the update is still busy", "wait, the update is still busy", "warte, das Update läuft noch",
     "attendi, l'aggiornamento è ancora in corso", "espera, la actualización sigue en marcha",
     "patientez, la mise à jour est encore en cours"),
    ("unknown update command %s", "unknown update command {1}", "unbekannter Update-Befehl {1}",
     "comando di aggiornamento sconosciuto {1}", "comando de actualización desconocido {1}",
     "commande de mise à jour inconnue {1}"),
    # before "cannot start %s"
    ("cannot start the browser", "cannot start the browser", "der Browser kann nicht starten",
     "impossibile avviare il browser", "no se puede iniciar el navegador", "impossible de lancer le navigateur"),
    ("cannot start the update", "cannot start the update", "das Update kann nicht starten",
     "impossibile avviare l'aggiornamento", "no se puede iniciar la actualización",
     "impossible de lancer la mise à jour"),
    ("cannot start the install", "cannot start the install", "die Installation kann nicht starten",
     "impossibile avviare l'installazione", "no se puede iniciar la instalación", "impossible de lancer l’installation"),
    ("cannot start %s", "cannot start {1}", "{1} kann nicht starten", "impossibile avviare {1}",
     "no se puede iniciar {1}", "impossible de lancer {1}"),
    ("file not found (USB stick taken out?)", "file not found (USB drive taken out?)",
     "Datei nicht gefunden (USB-Stick abgezogen?)", "file non trovato (chiavetta USB rimossa?)",
     "archivo no encontrado (¿se ha quitado la memoria USB?)", "fichier introuvable (clé USB retirée\u00a0?)"),
    ("invalid theme name", "invalid theme name", "ungültiger Theme-Name", "nome del tema non valido",
     "nombre de tema no válido", "nom de thème non valide"),
    ("invalid name (letters, digits, . - _ only)", "invalid name (letters, digits, . - _ only)",
     "ungültiger Name (nur Buchstaben, Ziffern, . - _)", "nome non valido (solo lettere, cifre, . - _)",
     "nombre no válido (solo letras, dígitos, . - _)", "nom non valide (lettres, chiffres, . - _ uniquement)"),
    ("invalid name", "invalid name", "ungültiger Name", "nome non valido", "nombre no válido", "nom non valide"),
    ("a theme called %s already exists", "a theme called {1} already exists", "ein Theme namens {1} gibt es schon",
     "esiste già un tema chiamato {1}", "ya existe un tema llamado {1}", "un thème nommé {1} existe déjà"),
    ("cannot rename (errno %s)", "cannot rename (errno {1})", "Umbenennen nicht möglich (errno {1})",
     "impossibile rinominare (errno {1})", "no se puede renombrar (errno {1})", "impossible de renommer (errno {1})"),
    ("the theme in use cannot be deleted: use another one first",
     "the theme in use cannot be deleted: use another one first",
     "das aktive Theme kann nicht gelöscht werden: aktiviere zuerst ein anderes",
     "il tema in uso non può essere eliminato: prima usane un altro",
     "el tema en uso no se puede borrar: usa otro primero",
     "le thème utilisé ne peut pas être supprimé\u00a0: utilisez-en d’abord un autre"),
    ("not a quick setting: %s", "not a quick setting: {1}", "keine Schnelleinstellung: {1}",
     "non è un'impostazione rapida: {1}", "no es un ajuste rápido: {1}", "pas un paramètre rapide\u00a0: {1}"),
    ("ZhiThemes is off", "themes are off (PS5 default)", "Themes sind aus (PS5-Standard)",
     "i temi sono disattivati (predefinito PS5)", "los temas están desactivados (predeterminado de PS5)",
     "les thèmes sont désactivés (PS5 par défaut)"),
    ("the screen dump is in ZhiThemes-diag.elf only", "the screen dump is in the diagnostic ELF only",
     "den Bildschirm-Dump gibt es nur in der Diagnose-ELF", "il dump dello schermo è solo nell'ELF di diagnostica",
     "el volcado de pantalla solo está en el ELF de diagnóstico", "le dump d’écran n’existe que dans l’ELF de diagnostic"),
    ("unknown tool %s", "unknown tool {1}", "unbekanntes Werkzeug {1}", "strumento sconosciuto {1}",
     "herramienta desconocida {1}", "outil inconnu {1}"),
    ("wait, %s is still running", "wait, {1} is still running", "warte, {1} läuft noch",
     "attendi, {1} è ancora in corso", "espera, {1} todavía está en marcha", "patientez, {1} est encore en cours"),
    ("not in this build", "not in this build", "nicht in dieser Version", "non in questa versione",
     "no disponible en esta versión", "pas dans cette version"),
]


def _expand(rows):
    out = []
    for row in rows:
        if len(row) == 7:  # with the USB note: the longer row first
            note = row[6]
            out.append(tuple(t + n for t, n in zip(row[:6], note)))
            row = row[:6]
        out.append(tuple(row))
    return out


ROWS = _expand(_PAYLOAD) + _expand(_MODULE) + _expand(_REASONS)

_HOLE = re.compile(r"%[se]")
_REF = re.compile(r"\{([1-9])\}")


def check_rows(rows=ROWS):
    """Every translation names each part of its pattern exactly once (and no other)."""
    for row in rows:
        if len(row) != 1 + len(LANGS):
            raise ValueError("row needs %d texts: %r" % (1 + len(LANGS), row[0]))
        holes = len(_HOLE.findall(row[0]))
        for lang, tr in zip(LANGS, row[1:]):
            refs = sorted(int(n) for n in _REF.findall(tr))
            if refs != list(range(1, holes + 1)):
                raise ValueError("%s: %r uses parts %r, the pattern has %d" % (lang, row[0], refs, holes))
            if "%" in _REF.sub("", tr):
                raise ValueError("%s: %r has a %% sign" % (lang, tr))


def lang_index(sce):
    return 1 if sce == 4 else 2 if sce == 5 else 3 if sce in (3, 20) else 4 if sce in (2, 22) else 0


def _match(pat, s):
    """The parts of s for pattern pat (first, shortest fit), or None. Same as the C++ one."""
    if not pat:
        return [] if not s else None
    m = _HOLE.match(pat)
    if m:
        for end in range(1, len(s) + 1):
            rest = _match(pat[2:], s[end:])
            if rest is not None:
                return [s[:end]] + rest
        return None
    if s and s[0] == pat[0]:
        return _match(pat[1:], s[1:])
    return None


# longer messages are shown as they are: the matching backtracks, its cost grows fast with the length
MAX_IN = 1024


def translate(text, sce, depth=0, rows=ROWS):
    """(translated text, starts with a fixed word) -- mirrors zt_i18n::text()."""
    lang = lang_index(sce)
    if len(text.encode("utf-8")) > MAX_IN:
        return text, False
    for row in rows:
        parts = _match(row[0], text)
        if parts is None:
            continue
        kinds = [h[1] for h in _HOLE.findall(row[0])]
        tr = row[1 + lang]

        def fill(m):
            i = int(m.group(1)) - 1
            return translate(parts[i], sce, depth + 1, rows)[0] if kinds[i] == "e" and depth < 2 else parts[i]
        return _REF.sub(fill, tr), not tr.startswith("{")
    return text, False


def prefixed(text, sce):
    """The module's message as the PS5 shows it -- mirrors zt_i18n::prefixed()."""
    out, fixed = translate(text, sce)
    # a-z and the Latin-1 letters à..þ (French "échec", Italian "è"), as the C++ code does
    if fixed and out[:1] and (("a" <= out[0] <= "z") or ("à" <= out[0] <= "þ" and out[0] != "÷")):
        out = out[0].upper() + out[1:]
    return PREFIX[lang_index(sce)] + out


def _c_string(s):
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def header():
    """zt_notify_i18n.hpp (UTF-8)."""
    check_rows()
    rows = ",\n".join("      {%s,\n       {%s}}" % (_c_string(r[0]), ",\n        ".join(_c_string(t) for t in r[1:]))
                      for r in ROWS)
    prefix = ", ".join(_c_string(p) for p in PREFIX)
    return HEADER_TEMPLATE.replace("@ROWS@", rows).replace("@PREFIX@", prefix).replace("@COUNT@", str(len(ROWS)))


HEADER_TEMPLATE = r"""/* PS5 Theme Creator edition: the PS5 notifications in the PS5's system language.
   Generated by build/creator_notify_texts.py (the table and its rules are there); do not edit. */
#pragma once

#include <string>
#include <vector>

namespace zt_i18n {

struct Row {
  const char *pattern;
  const char *text[5]; /* English, German, Italian, Spanish, French */
};

inline const Row *rows(int *count) {
  static const Row kRows[] = {
@ROWS@
  };
  *count = (int)(sizeof(kRows) / sizeof(kRows[0])); /* @COUNT@ */
  return kRows;
}

/* SceSystemServiceParamId 1: 4 German, 5 Italian, 3/20 Spanish, 2/22 French, else English */
inline int lang_index(int sce) {
  return sce == 4 ? 1 : sce == 5 ? 2 : (sce == 3 || sce == 20) ? 3 : (sce == 2 || sce == 22) ? 4 : 0;
}

/* the whole of s against p: "%s" / "%e" take one or more characters (shortest first) */
inline bool match(const char *p, const char *s, std::vector<std::string> &parts) {
  while (*p) {
    if (p[0] == '%' && (p[1] == 's' || p[1] == 'e')) {
      for (const char *e = s + 1; e[-1]; ++e) {
        parts.emplace_back(s, (size_t)(e - s));
        if (match(p + 2, e, parts))
          return true;
        parts.pop_back();
      }
      return false;
    }
    if (*p != *s)
      return false;
    ++p;
    ++s;
  }
  return *s == 0;
}

/* the message in the language; *fixed: it starts with a fixed word (not a name) */
inline std::string text(const std::string &in, int sce, int depth = 0, bool *fixed = nullptr) {
  const int lang = lang_index(sce);
  if (in.size() > 1024) { /* as MAX_IN: the matching backtracks, its cost grows fast with the length */
    if (fixed)
      *fixed = false;
    return in;
  }
  int count = 0;
  const Row *all = rows(&count);
  for (int r = 0; r < count; ++r) {
    std::vector<std::string> parts;
    if (!match(all[r].pattern, in.c_str(), parts))
      continue;
    std::vector<char> kinds;
    for (const char *p = all[r].pattern; *p; ++p)
      if (p[0] == '%' && (p[1] == 's' || p[1] == 'e'))
        kinds.push_back(*++p);
    const char *t = all[r].text[lang];
    std::string out;
    for (; *t; ++t) {
      if (t[0] == '{' && t[1] >= '1' && t[1] <= '9' && t[2] == '}') {
        const size_t i = (size_t)(t[1] - '1');
        if (i < parts.size())
          out += kinds[i] == 'e' && depth < 2 ? text(parts[i], sce, depth + 1) : parts[i];
        t += 2;
      } else
        out += *t;
    }
    if (fixed)
      *fixed = all[r].text[lang][0] != '{';
    return out;
  }
  if (fixed)
    *fixed = false;
  return in;
}

/* the module's messages: "PS5 Theme Studio: " + the message in the language */
inline std::string prefixed(const std::string &in, int sce) {
  static const char *const kPrefix[] = {@PREFIX@};
  bool fixed = false;
  std::string out = text(in, sce, 0, &fixed);
  if (fixed && !out.empty() && out[0] >= 'a' && out[0] <= 'z')
    out[0] = (char)(out[0] - 'a' + 'A');
  else if (fixed && out.size() >= 2 && (unsigned char)out[0] == 0xC3 && (unsigned char)out[1] >= 0xA0 &&
           (unsigned char)out[1] <= 0xBE && (unsigned char)out[1] != 0xB7)
    out[1] = (char)((unsigned char)out[1] - 0x20); /* UTF-8 à..þ -> À..Þ (French, Italian) */
  return kPrefix[lang_index(sce)] + out;
}

} // namespace zt_i18n
"""


if __name__ == "__main__":
    import sys
    sys.stdout.buffer.write(header().encode("utf-8"))
