# PS5 Theme Studio

<p>
  <a href="README.md"><img alt="English" src="https://img.shields.io/badge/English-read-30363d?style=for-the-badge"></a>
  <a href="README.de.md"><img alt="Deutsch" src="https://img.shields.io/badge/Deutsch-0070D1?style=for-the-badge"></a>
  <a href="CHANGELOG.de.md"><img alt="Änderungen" src="https://img.shields.io/badge/%C3%84nderungen-30363d?style=for-the-badge"></a>
</p>

Ein freundliches Studio für **eigene PS5-Themes**. Gestalte deine Startseite mit Live-Vorschau und sende sie mit einem Klick an deine Konsole.

<p>
  <a href="#firmware"><img alt="PS5-Firmware 1.00 – 14.42" src="https://img.shields.io/badge/PS5--Firmware-1.00%20%E2%80%93%2014.42-0070D1?logo=playstation&amp;logoColor=white"></a>
  <a href="https://github.com/strongt1me/PS5-Theme-Studio/releases/latest"><img alt="Version 1.0.15" src="https://img.shields.io/badge/Version-1.0.15-2ea44f"></a>
  <a href="LICENSE"><img alt="Lizenz GPL-3.0" src="https://img.shields.io/badge/Lizenz-GPL--3.0-blue"></a>
  <img alt="Sprachen: DE, EN, ES, FR, IT" src="https://img.shields.io/badge/Sprachen-DE%20%C2%B7%20EN%20%C2%B7%20ES%20%C2%B7%20FR%20%C2%B7%20IT-555">
  <img alt="Windows" src="https://img.shields.io/badge/PC-Windows%20%C2%B7%20Python%20inklusive-555">
</p>

von **strongt1me** · [English](README.md) · Deutsch · Oberfläche: Deutsch, English, Español, Français, Italiano

> Dieses Projekt ist eine geänderte Version von [ZhiThemes](https://github.com/itsRealZhi/ZhiThemes) von Zhi (GPL-3.0). Theme-Engine, Payload und das `.ztheme`-Format stammen von Zhi und bauen auf [OnionHEN](https://github.com/aydencharles/onionHEN) auf. Das Studio setzt einen neuen Editor davor. Es ist **nicht** das Original. Siehe [Credits](#credits-und-lizenz).

![Der Editor: links die Einstellungen, rechts die Live-Vorschau des PS5-Startbildschirms](docs/screenshots/de/editor-home.webp)

## Ein Blick hinein

| | |
| :---: | :---: |
| ![Bibliothek mit deinen Themes und Vorlagen](docs/screenshots/de/library.webp) | ![Kacheln und die Spielseite](docs/screenshots/de/editor-hub.webp) |
| **Deine Themes** – mit einer Vorlage starten oder eine `.ztheme` importieren | **Kacheln** – Form, Größe und Anzahl, in der Vorschau der Spielseite |
| ![Hintergrund-Einstellungen mit dem Einstellungen-Bildschirm](docs/screenshots/de/editor-settings.webp) | ![Der Trophäen-Bildschirm](docs/screenshots/de/editor-trophies.webp) |
| **Hintergrund** – Wallpaper, Abdunkeln, Partikel; hier auf dem Einstellungen-Bildschirm | **Trophäen** – jeder Bildschirm, den das Theme ändert, in der Vorschau |
| ![Musik und Ton](docs/screenshots/de/editor-music.webp) | |
| **Musik & Ton** – eigene Musik für den Startbildschirm, umgewandelt in die MP4, die die PS5 abspielt | |

Download: [neueste Version](https://github.com/strongt1me/PS5-Theme-Studio/releases/latest) (das Studio als ZIP und die PS5-Payload).

## Was es kann

- **Live-Vorschau** der echten PS5-Startseite: Kacheln, Fokusrahmen, Tabs, Uhr, Spielseite, Einstellungen und Trophäen. Klick auf ein Element öffnet seine Einstellungen. Mit `V` vergleichst du mit dem Original.
- **Einfach von Anfang an.** Rund 100 Einstellungen in sieben verständlichen Bereichen (Stil, Hintergrund, Kacheln, Leiste, Text, Effekte, Bereiche) plus *Aufräumen*. Eine Akzentfarbe und ein Rundungs-Regler gestalten alles auf einmal um.
- **Kacheln pro Bereich.** Bis zu 20 Spiele in der Spiele-Reihe (und experimentell bis zu 30 Apps in der Medien-Reihe), damit du die Bibliothek nie öffnen musst.
- **Schnellzugriff-Tabs:** zuletzt gespielt, Favoriten und nie gespielt neben Spiele und Medien.
- **Vorlagen** zum Starten: Klar, Neon, Retro, Minimal, Bibliothek, Offline-Konsole, OLED-Schwarz, Hoher Kontrast und eine für jede Jahreszeit.
- **Wallpaper** aus Bildern (mit Zuschnitt auf 1920 × 1080) oder MP4-Video. Farben lassen sich aus dem Wallpaper aufnehmen.
- **Cover pro Spiel.** Wähle für jedes Spiel das quadratische, hochkante, Steam-, Hintergrund- und Logo-Bild: eigene Bilder (mit Zuschnitt) oder SteamGridDB-Suche, mit Anzeige, welches der Startbildschirm gerade nutzt, und Übernahme auf die Konsole.
- **Kacheln und Live-Hintergrund des Startbildschirms** (Home Screen Manager und LiveShell sind in der PS5-Payload dabei): Kacheln ausblenden, umbenennen und sortieren, zwischen Spiele- und Medien-Tab verschieben und mit LiveShell ein MP4 hinter dem Startbildschirm abspielen.
- **Musik & Ton:** eigene Musik für den Startbildschirm aus MP3, M4A, AAC, WAV, OGG oder MP4. Das Studio macht daraus die MP4 mit AAC-Ton, die die PS5 abspielt, und du kannst vorher reinhören.
- **Systemsymbole und Schriften:** Ersetze die Symbole der PS5 durch eigene Bilder (experimentell, höchstens 40 je Theme) und wähle aus 24 frei lizenzierten Schriften oder nimm deine eigene.
- **Startton (experimentell):** Ersetze den Ton beim Einschalten der PS5 oder beim Aufwachen aus dem Ruhemodus. Das Original wird vorher gesichert und lässt sich jederzeit zurückholen.
- **Galerie:** Themes aus der Community-Galerie laden. Jede Datei wird vor dem Laden mit der Galerie-Liste abgeglichen. *Eigenes Theme einreichen* packt eines von dir mit Bild und Angaben für das [Galerie-Repository](https://github.com/strongt1me/PS5-Theme-Studio-Gallery).
- **An PS5 senden** übers Netzwerk. Das Studio findet die Konsole, prüft das Theme und installiert es.
- **Gefahrlos ausprobieren:** Rückgängig/Wiederholen mit Verlauf, Autospeichern, Theme-Prüfung vor dem Senden, Zurücksetzen pro Einstellung, Backups.
- **Erweitert** hält alle über 560 Felder der Theme-Engine durchsuchbar bereit. Der Original-ZhiThemes-Editor bleibt unter `/classic` erreichbar.
- **Befehlspalette** (`Strg K`) springt zu jedem Befehl und jeder Einstellung.

## Schnellstart

1. Die ZIP des Releases komplett entpacken (Rechtsklick, *Alle extrahieren*).
2. **`Start-Studio.bat`** doppelklicken. Das Studio öffnet sich in einem eigenen Fenster (`http://127.0.0.1:4444`); das schwarze Fenster dabei offen lassen. Die PS5 muss dafür nicht an sein.

Unter Windows (64 Bit) ist nichts zu installieren: Die Release-ZIP bringt ihr eigenes Python mit (das „embeddable package“ von python.org, im Ordner `python`). Ohne diesen Ordner, etwa nach einem `git clone` oder unter Linux/macOS, braucht das Studio Python 3.8 oder neuer (nur Standardbibliothek): `python3 app/server.py --open`.
3. Theme anlegen, Vorlage wählen, anpassen, fertig. Deine Themes liegen in `data/`.
4. Als `.ztheme` exportieren oder **An PS5 senden** drücken.

**Download prüfen (freiwillig):** `SHA256SUMS.txt`, `SHA256SUMS.txt.sig` und die heruntergeladenen Dateien in einen Ordner legen und `python tools/verify_release.py <Ordner>` aus diesem Repository starten. Es prüft, dass die Liste mit dem Schlüssel signiert ist, mit dem auch die Konsolen Updates prüfen (`build/update_public_key.txt`), und dass jede Datei dazu passt. Von Hand: `openssl pkeyutl -verify -pubin -inkey build/update_public_key.pem -rawin -in SHA256SUMS.txt -sigfile SHA256SUMS.txt.sig` (ab Version 1.0.9).

**Anleitungen:** Jedes Release enthält eine Kurzanleitung, ein Benutzerhandbuch und eine FAQ, als PDF und HTML in jeder Sprache des Studios (Deutsch, Englisch, Spanisch, Französisch, Italienisch) ([neueste Version](https://github.com/strongt1me/PS5-Theme-Studio/releases/latest)).

### An die PS5 senden

Deine PS5 braucht einen Jailbreak, der ELF-Payloads ausführt, und die laufende Payload von PS5 Theme Studio (oder die Original-Payload von ZhiThemes). Dann:

1. *Einstellungen > PS5-Verbindung*: IP-Adresse der Konsole eintragen oder **Netzwerk durchsuchen**.
2. Im Editor **An PS5 senden**. Das Theme wird installiert und aktiviert.

**Nicht zusammen mit anderen HENs:** etaHEN, OnionHEN, AniketosHEN (sowie Yoncore, kylin-core, wmdw-jwm, CheatRunner) laden sich ebenfalls in den Startbildschirm, und zwei davon bringen ihn zum Absturz. Läuft einer davon, startet die Payload nicht. Wird einer später geladen, schaltet sich PS5 Theme Studio ab, bevor der andere in den Startbildschirm lädt. Starte danach die PS5 neu, um die Themes wieder zu nutzen. Verwende nur kstuff und einen ELF-Loader.

Beim Start der Payload zeigt die PS5 „Willkommen bei PS5 Theme Studio!“ mit der Adresse der Konsole. Diese und alle anderen Meldungen auf der PS5 (Installation, Werkzeuge, Fehler) erscheinen in der Systemsprache der PS5 (Deutsch, Italienisch, Spanisch, Französisch, sonst Englisch).

Ohne Verbindung kopierst du die exportierte `.ztheme` auf einen USB-Stick (`ZhiThemes/Themes/`) und installierst sie über *Optionen > PS5 Theme Studio*. Das Studio spricht nur mit Adressen in deinem eigenen Netzwerk.

### Firmware

| Firmware | Stand |
| --- | --- |
| **1.00 – 14.42** | Unterstützt: Die Payload ist für jede Firmware gemacht, auf der ein Jailbreak ELF-Payloads ausführt. |
| 12.00 | Mit PS5 Theme Studio getestet. |
| 13.60 | Mit PS5 Theme Studio getestet: Theme senden, Schriften, Systemsymbole, Home Screen Manager, Starttöne und Live-Hintergrund. |
| 9.60 | ZhiThemes wurde auf dieser Version gebaut. |
| 4.03 – 7.00 | Tester von ZhiThemes: Das Theme erscheint, Teile der älteren Startseite folgen ihm aber noch nicht. |

Andere Firmware-Versionen sind noch nicht getestet. Berichte sind in den [Issues](https://github.com/strongt1me/PS5-Theme-Studio/issues) willkommen.

### Cover

Bei verbundener Konsole öffnest du **Cover** in der Kopfleiste:

1. Spiel wählen, dann ein Format (Quadrat, Hochformat, Steam, Hintergrund, Logo).
2. Ein Bild auswählen oder mit **Bild hinzufügen** (oder per Ziehen auf das Feld) ein neues anlegen. Bilder vom PC laufen durch einen Zuschnitt und werden als PNG gespeichert, **SteamGridDB** sucht Artwork.
3. **An PS5 übernehmen** drücken. Die Auswahl wird in das aktive Theme auf der Konsole geschrieben und der Startbildschirm lädt neu.

Die Bilder liegen auf der Konsole (`customtile/` und `custombg/`), nicht in einer `.ztheme`, und jedes neue Bild bekommt eine neue Nummer, damit der Startbildschirm nie eine alte Kopie zeigt. Die Schalter *Eigene Kacheln*, *Hintergründe* und *Logos* schalten die Funktion ein. SteamGridDB braucht deinen eigenen kostenlosen API-Schlüssel (steamgriddb.com, Preferences, API). Er bleibt nur auf diesem PC, nie in einem Theme oder Backup.

### Startbildschirm und Live-Hintergrund

Diese Seite arbeitet über [Home Screen Manager](https://github.com/lazyboy6791/PS5HomeScreenManager) von lazyboy6791 auf der PS5 (Port 9797), den Nachfolger von [Home Hider](https://github.com/Euphoric-Dev/HomeHider) von Euphoric-Dev. **Die PS5-Theme-Studio-Payload bringt ihn mit:** Sobald das Theme geladen ist, startet die Payload auch Home Screen Manager, außer er läuft schon. Du musst nichts weiter laden. Nutzt schon eine andere App Port 9797, startet Home Screen Manager nicht, und die PS5 sagt das. Lädst du Home Screen Manager selbst (zum Beispiel über eine Autoload-Liste), schalte das Mitstarten unter *Werkzeuge* aus, damit er nicht zweimal startet. Auf der PS5 öffnet *Optionen > PS5 Theme Studio > Werkzeuge* das eigene Menü von Home Screen Manager im PS5-Browser, schaltet das Mitstarten ein oder aus und schaltet den Live-Hintergrund ein oder aus. Startet die Payload Home Screen Manager, öffnet sich sein Menü nicht von selbst; Einstellungen, die du gemacht hast, bleiben, wie sie sind.

Umstieg von Home Hider (PS5 Theme Studio bis 1.0.9): Beim ersten Start übernimmt Home Screen Manager die Daten von Home Hider (ausgeblendete Kacheln, Namen, Reihenfolge, Einstellungen). Ein noch laufendes Home Hider bittet die Payload vorher, sich zu beenden; nimm es aus deiner Autoload-Liste. Port 8090 ist danach frei, und eine andere App dort lässt die Payload in Ruhe. Den Home Screen Manager in der Payload baut PS5 Theme Studio selbst aus dem Quelltext; er bietet drei Systemschriften an (Black Ops One, Shojumaru, Firecat), die mit freier Lizenz. Eigene Schriften kannst du in seinem Menü hinzufügen. Sein Menü und seine Meldungen gibt es auf Deutsch, Englisch, Spanisch, Französisch, Italienisch, Portugiesisch und Türkisch: Er nimmt die Systemsprache der PS5, und oben rechts im Menü wählst du eine andere. Öffne **Startbildschirm** in der Kopfleiste des Studios:

- **Kacheln:** Kachel aus- oder einblenden, umbenennen (leerer Name = Originalname), auf den Spiele- oder Medien-Tab verschieben oder mit **Reihenfolge ändern** die Kacheln ziehen (oder die Pfeile bzw. `Alt` + `↑`/`↓` nutzen). **Automatische Reihenfolge** lässt die PS5 wieder nach letzter Nutzung sortieren. Jede Änderung wird sofort auf der Konsole gespeichert; **Startbildschirm aktualisieren** zeigt neue Namen. Ausgeblendete oder verschobene Kacheln ändern sich, nachdem du ein Spiel geöffnet und geschlossen oder die PS5 neu gestartet hast.
- **Live-Hintergrund:** einschalten, mit **Verwenden** ein Video wählen, MP4-Dateien (H.264 oder HEVC, bis 4K und 8 GB) mit **MP4 hinzufügen** oder per Ziehen auf die Seite hinzufügen, oder Videos auf der Konsole löschen. Videos in einem Ordner `liveshell` auf einem USB-Stick erscheinen ebenfalls. Der Live-Hintergrund ist [LiveShell](https://github.com/ZiZc3/LiveShell) 1.7.0, das mit der PS5-Theme-Studio-Payload kommt und von ihr gestartet wird, solange der Live-Hintergrund an ist; er ist unabhängig vom Video-Wallpaper eines Themes.

Das Studio am PC ruft nur die eigenen HTTP-Schnittstellen von Home Screen Manager und LiveShell auf, dazu die der Payload für den Schalter des Live-Hintergrunds. Die PS5-Payload enthält Home Screen Manager 2.5 (aus dem Quelltext gebaut, nur mit den frei lizenzierten Schriften, mit zwei Korrekturen, die seiner 2.5 noch fehlen, und mit den eigenen Teilen des Studios für den Startton, für den Start ohne Fenster und gegen Änderungen durch fremde Webseiten) und LiveShell 1.7.0 (aus dem unveränderten Quelltext gebaut, damit es dieselbe Firmware kennt wie die Payload; „Discover“, die Online-Liste des fertigen LiveShell, steht nicht im veröffentlichten Quelltext und fehlt deshalb), beide GPL-3.0, und übergibt sie dem ELF-Loader der PS5; der Quelltext liegt jedem Release bei (`HomeScreenManager-2.5-studio.source.zip`). Läuft Home Screen Manager nicht, sagt die Seite das und verlinkt ihn.

## Für Entwickler

Siehe die [englische Anleitung](README.md#for-developers). Übersetzungen, Fehlermeldungen und Pull Requests: siehe [CONTRIBUTING.md](CONTRIBUTING.md) (mit deutschem Teil). GitHub lässt bei jedem Push und Pull Request die Tests und Prüfungen laufen, die keine Konsole brauchen (`.github/workflows/checks.yml`), und einmal pro Woche die Prüfungen der Oberfläche (`ui-audit.yml`; auch von Hand unter Actions). Wichtig: Der Server lauscht nur auf `127.0.0.1`, die REST-API liegt unter `/api/v1`, Texte stehen in `studio/i18n/<code>.json`. Die experimentelle Option *Apps in der Medien-Reihe* (`rowMaxMedia`) ist eine Ergänzung der Engine. Auf einer echten PS5 (Firmware 12.00) liefen bereits Netzwerksuche, Verbindungstest, die Theme-Liste der Konsole, die Spieleliste, die Cover-Ansicht mit dem Hochladen eines Bildes, das Senden eines Themes (installiert und aktiviert) und *Apps in der Medien-Reihe* (mit 5 Apps). Auch Home Screen Manager 2.4 und der Live-Hintergrund (LiveShell 1.7.0 von 1.0.11, davor 1.5.2) liefen dort. Von Home Screen Manager 2.5 aus 1.0.11 wurden dort Start, Sprache, Kachelliste, das Ausblenden und Umbenennen einer Kachel und das Anlegen und Löschen eines Ordners ausprobiert; bei dem aus 1.0.12 außerdem das Verlassen eines Ordners mit Kreis, geöffnet vom Startbildschirm und aus der Spielebibliothek, und der Start eines Spiels aus einem Ordner. Auf Firmware 14.x wurde noch gar nichts ausprobiert. Die Startbildschirm-Seite des Studios wird außerdem gegen Test-Nachbauten von Home Screen Manager, LiveShell und der Payload auf dem PC geprüft. Für Tests ohne Konsole: `tests/homescreen_standin.py --hh-port 9797 --live-port 9050 --ctl-port 4445`.

Die Payload lässt sich vom PC (elfldr, Port 9021) oder über einen Payload Manager im Browser starten. War der Browser offen, brachte das Original-Modul auf PS5 12.00 die ShellUI direkt nach dem Schließen des Managers zum Absturz. Diese Ausgabe behebt das (siehe [MODIFICATIONS.md](MODIFICATIONS.md)). Gebaut wird sie mit `build/build_elf.ps1` (`-Clean`, `-Diag`, `-Baseline`, `-Sdk`, `-Work`, `-Epoch`). Die Voraussetzungen stehen in der [englischen Anleitung](README.md#for-developers). Der Bau ist nachbaubar: Als Bauzeit steht `BUILD_EPOCH` aus `build/studio_release.py` in der ELF, nicht die Uhrzeit. Derselbe Quelltext ergibt also dieselbe ELF, Byte für Byte; ein Release-Tag neu gebaut ergibt die veröffentlichte Payload (ab 1.0.9). GitHub prüft das bei jedem neuen Release nur mit öffentlichen Bestandteilen (`.github/workflows/rebuild.yml`: SDK 0.52 mit der Firmware 14.42 und den Bibliotheken aus PacBrew 0.41.1, ZhiThemes 0.1.1-alpha, Home Screen Manager 2.5, LiveShell 1.7.0, clang 18 aus Ubuntu 26.04, jeweils fest angegeben).

### Updates veröffentlichen

Die PS5-Payload aktualisiert sich aus diesem Repository (*Optionen > PS5 Theme Studio > Updates* auf der PS5 oder die Update-Taste im Editor). Sie liest `update/latest.json` im Branch `main` und lädt die ELF aus dem dort genannten GitHub-Release. Die Datei ist signiert, und die Payload nimmt nur Dateien an, die mit dem Schlüssel dieses Projekts signiert sind.

Einmalig: `python tools/make_update.py --new-key` erzeugt den Schlüssel. Der private Teil liegt in `~/.ps5-theme-studio/update-key.pem` (sichern, nie committen), der öffentliche in `build/update_public_key.txt`. Der Bau bettet Home Screen Manager und LiveShell ein: `python build/homescreen_bundle.py fetch` holt die festgelegten Commits von beiden einmalig (braucht git), macht an Home Screen Manager die Änderung von PS5 Theme Studio (nur die frei lizenzierten Schriften) und schreibt die Quelltext-ZIP, alles geprüft gegen die SHA-256, nach `~/.ps5-theme-studio/homescreenmanager/`. `build/build_elf.sh` baut daraus `HomeScreenManager.elf` und `liveshell.elf` mit demselben SDK (LiveShell in einer Kopie des ZhiThemes-Quelltexts, dessen OnionHEN-Bibliotheken es benutzt) und prüft jedes Ergebnis gegen seine SHA-256.

`tools/release.py` erledigt ein Release in Schritten; `python tools/release.py status` zeigt, wo es steht und was als Nächstes kommt.

1. Was neu ist, unter `## Unreleased` in `CHANGELOG.md` und `## Noch nicht veröffentlicht` in `CHANGELOG.de.md` eintragen.
2. `python tools/release.py bump 1.0.9 --summary "..." --summary-de "..."` schreibt die Version an jede Stelle, die sie nennt (`build/studio_release.py` mit `BUILD` + 1 und neuer `BUILD_EPOCH`, `app/server.py`, `studio/brand.json`, die Fehler-Vorlage, beide READMEs), und macht aus beiden Changelog-Teilen den Eintrag dieser Version. `tests/test_release.py` schlägt fehl, wenn eine dieser Stellen abweicht.
3. `python tools/release.py build --notes "Was ist neu"` baut die ELF (leerer Build-Ordner), schreibt die signierte `update/latest.json` und `payload-manager/ps5-theme-studio.json` (den Eintrag für den PS5 Payload Manager von itsPLK) mit diesem Text (auf der PS5 angezeigt, höchstens 600 Bytes) und nimmt neue Screenshots für die Anleitungen auf (`tools/docs_shots.mjs`, jede Sprache, mit Test-Nachbauten der Konsole).
4. Die Anleitungen in `docs/manual/<Sprache>/` durchlesen und anpassen, was neu ist, in jeder Sprache des Studios (alle Sprachen behalten denselben Aufbau; eine neue Studio-Sprache braucht auch die Anleitungen). In `docs/manual/manual.json` `reviewed_for` auf die neue Version setzen, dann committen. `python tools/release.py check` lässt alle Prüfungen laufen, die auch GitHub ausführt, und prüft zusätzlich: überall dieselbe Version, die ELF gehört zu diesem Release und ist die, die `update/latest.json` nennt, die Anleitungen sind durchgesehen.
5. `python tools/release.py stage` setzt den Tag `v<Version>`, baut die Anleitungen aus dem Tag (`tools/build_docs.py`: PDFs und eine HTML-ZIP, braucht Edge oder Chrome), die ZIP des Tags mit Python für Windows (`tools/make_release_zip.py`, geprüft gegen die SHA-256 von python.org; `--download` lädt es einmalig) und legt alle Dateien des Releases nach `release/upload/<Version>/`: die ZIP, die ELF als `PS5-Theme-Studio-<Version>.elf`, die Quelltext-ZIP von Home Screen Manager und LiveShell (die ELF gibt beide weiter, also gehört ihr Quelltext dazu, GPL-3.0 Abschnitt 6), drei PDFs je Sprache und die HTML-ZIP, `SHA256SUMS.txt` mit der Signatur `SHA256SUMS.txt.sig` (mit dem Update-Schlüssel, braucht also `~/.ps5-theme-studio/update-key.pem`; `--key` für einen anderen Ort) und `release-notes.md`, die Release-Seite (Englisch, Deutsch zum Aufklappen) aus den Changelogs.
6. `python tools/release.py publish` fragt nach, pusht dann den Tag, legt das GitHub-Release mit allen Dateien an, pusht `main` und prüft, was die Konsolen lesen werden (die ELF auf GitHub und `update/latest.json` in `main`). Die Payload-Quelle [strongt1me/ps5-payload-source](https://github.com/strongt1me/ps5-payload-source) übernimmt den neuen Eintrag innerhalb einer Stunde.

Die Konsolen finden das Update erst, wenn das Repository (oder zumindest `update/latest.json` und das Release) öffentlich ist.

## Credits und Lizenz

- **ZhiThemes** von Zhi, Engine, Payload und `.ztheme`-Format: <https://github.com/itsRealZhi/ZhiThemes> (GPL-3.0 mit Namensnennungs-Klausel, siehe [NOTICE](NOTICE)).
- **OnionHEN** von aydencharles und Mitwirkenden: <https://github.com/aydencharles/onionHEN>.
- **AniketosHEN** von xS3Cx und Mitwirkenden: <https://git.etawen.dev/Alex0/AniketosHEN>.
- **ps5-payload-sdk** von John Törnblom: <https://github.com/ps5-payload-dev/sdk>. Die Releases werden mit dem 0.52 von [EchoStretch/sdk](https://github.com/EchoStretch/sdk) gebaut, das die Firmwares 14.23 und 14.40 ergänzt, dazu mit dem Startcode des offiziellen SDK vom 23.12.2026 (Firmware 14.42 und drei Korrekturen).
- **SteamGridDB**: <https://www.steamgriddb.com/> für die optionale Artwork-Suche (dein eigener API-Schlüssel).
- **Home Screen Manager** von lazyboy6791 (GPL-3.0): <https://github.com/lazyboy6791/PS5HomeScreenManager>. Der Nachfolger von Home Hider; die Startbildschirm-Seite arbeitet über seine HTTP-Schnittstelle auf der PS5. Die PS5-Payload enthält Version 2.5, aus dem Quelltext gebaut, nur mit den drei frei lizenzierten Schriften, mit zwei Korrekturen, seinen Pull Requests 24 und 29, und mit den Teilen, die das Studio für den Startton der Konsole, für den Start ohne Fenster, für den Start ohne eine bestimmte Bibliothek der PS5 und gegen Änderungen durch fremde Webseiten ergänzt (eine geänderte Fassung), und startet sie; der geänderte Quelltext liegt jedem Release bei.
- **Home Hider** von Euphoric-Dev (GPL-3.0): <https://github.com/Euphoric-Dev/HomeHider>. Home Screen Manager führt es fort. Dessen Hinweise zur Bildverarbeitung (quadratischer Zuschnitt, EXIF-Drehung, transparente PNGs, neue Dateinamen gegen den Bild-Cache des Startbildschirms) flossen in die Cover-Ansicht ein.
- **LiveShell** von ZiZc3 (GPL-3.0): <https://github.com/ZiZc3/LiveShell>. Der Live-Hintergrund; die PS5-Payload enthält LiveShell 1.7.0, von PS5 Theme Studio aus dem unveränderten Quelltext gebaut, und startet es, und das Studio steuert es über seine Schnittstelle. Der Quelltext steckt in der beiliegenden Quelltext-ZIP.
- Studio, Vorschau, lokaler Server und Werkzeuge von **strongt1me**.

Lizenz: **GPL-3.0** ([LICENSE](LICENSE)). Die Nennung „ZhiThemes by Zhi“ muss in Editor, Logs und Dokumentation erhalten bleiben, und geänderte Versionen müssen sich als solche kennzeichnen ([NOTICE](NOTICE), [MODIFICATIONS.md](MODIFICATIONS.md)). Schriften, Bilder und Videos in Themes gehören ihren Urhebern.

Nicht mit Sony Interactive Entertainment verbunden oder von dort unterstützt. „PlayStation“ und „PS5“ sind Marken ihrer Inhaber. Nutzung auf eigene Gefahr.
