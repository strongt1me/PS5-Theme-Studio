# PS5 Theme Studio

Ein freundliches Studio für **eigene PS5-Themes**. Gestalte deine Startseite mit Live-Vorschau und sende sie mit einem Klick an deine Konsole.

von **strongt1me** · [English](README.md) · Deutsch · Oberfläche: Deutsch, English, Español, Français, Italiano

> Dieses Projekt ist eine geänderte Version von [ZhiThemes](https://github.com/itsRealZhi/ZhiThemes) von Zhi (GPL-3.0). Theme-Engine, Payload und das `.ztheme`-Format stammen von Zhi und bauen auf [OnionHEN](https://github.com/aydencharles/onionHEN) auf. Das Studio setzt einen neuen Editor davor. Es ist **nicht** das Original. Siehe [Credits](#credits-und-lizenz).

## Was es kann

- **Live-Vorschau** der echten PS5-Startseite: Kacheln, Fokusrahmen, Tabs, Uhr, Spielseite, Einstellungen und Trophäen. Klick auf ein Element öffnet seine Einstellungen. Mit `V` vergleichst du mit dem Original.
- **Einfach von Anfang an.** Rund 100 Einstellungen in sieben verständlichen Bereichen (Stil, Hintergrund, Kacheln, Leiste, Text, Effekte, Bereiche) plus *Aufräumen*. Eine Akzentfarbe und ein Rundungs-Regler gestalten alles auf einmal um.
- **Kacheln pro Bereich.** Bis zu 20 Spiele in der Spiele-Reihe (und experimentell bis zu 30 Apps in der Medien-Reihe), damit du die Bibliothek nie öffnen musst.
- **Schnellzugriff-Tabs:** zuletzt gespielt, Favoriten und nie gespielt neben Spiele und Medien.
- **Vorlagen** zum Starten: Klar, Neon, Retro, Minimal, Bibliothek und Offline-Konsole.
- **Wallpaper** aus Bildern (mit Zuschnitt auf 1920 × 1080) oder MP4-Video. Farben lassen sich aus dem Wallpaper aufnehmen.
- **An PS5 senden** übers Netzwerk. Das Studio findet die Konsole, prüft das Theme und installiert es.
- **Gefahrlos ausprobieren:** Rückgängig/Wiederholen mit Verlauf, Autospeichern, Theme-Prüfung vor dem Senden, Zurücksetzen pro Einstellung, Backups.
- **Erweitert** hält alle über 560 Felder der Theme-Engine durchsuchbar bereit. Der Original-ZhiThemes-Editor bleibt unter `/classic` erreichbar.
- **Befehlspalette** (`Strg K`) springt zu jedem Befehl und jeder Einstellung.

## Schnellstart

1. Python 3 installieren (nur Standardbibliothek nötig).
2. **`Start-Studio.bat`** doppelklicken. Das Studio öffnet sich in einem eigenen Fenster (`http://127.0.0.1:4444`).
3. Theme anlegen, Vorlage wählen, anpassen, fertig. Deine Themes liegen in `data/`.
4. Als `.ztheme` exportieren oder **An PS5 senden** drücken.

### An die PS5 senden

Deine PS5 braucht einen Jailbreak, der ELF-Payloads ausführt, und die laufende ZhiThemes-Payload (Firmware 9.00 bis 13.60, wie von ZhiThemes unterstützt). Dann:

1. *Einstellungen > PS5-Verbindung*: IP-Adresse der Konsole eintragen oder **Netzwerk durchsuchen**.
2. Im Editor **An PS5 senden**. Das Theme wird installiert und aktiviert.

Ohne Verbindung kopierst du die exportierte `.ztheme` auf einen USB-Stick (`ZhiThemes/Themes/`) und installierst sie über *Optionen > ZhiThemes*. Das Studio spricht nur mit Adressen in deinem eigenen Netzwerk.

## Für Entwickler

Siehe die [englische Anleitung](README.md#for-developers). Wichtig: Der Server lauscht nur auf `127.0.0.1`, die REST-API liegt unter `/api/v1`, Texte stehen in `studio/i18n/<code>.json`. Die experimentelle Option *Apps in der Medien-Reihe* (`rowMaxMedia`) ist eine Ergänzung der Engine und auf einer echten Konsole noch nicht getestet.

## Credits und Lizenz

- **ZhiThemes** von Zhi, Engine, Payload und `.ztheme`-Format: <https://github.com/itsRealZhi/ZhiThemes> (GPL-3.0 mit Namensnennungs-Klausel, siehe [NOTICE](NOTICE)).
- **OnionHEN** von aydencharles und Mitwirkenden: <https://github.com/aydencharles/onionHEN>.
- **AniketosHEN** von xS3Cx und Mitwirkenden: <https://git.etawen.dev/Alex0/AniketosHEN>.
- **ps5-payload-sdk** von John Törnblom: <https://github.com/ps5-payload-dev/sdk>.
- Studio, Vorschau, lokaler Server und Werkzeuge von **strongt1me**.

Lizenz: **GPL-3.0** ([LICENSE](LICENSE)). Die Nennung „ZhiThemes by Zhi“ muss in Editor, Logs und Dokumentation erhalten bleiben, und geänderte Versionen müssen sich als solche kennzeichnen ([NOTICE](NOTICE), [MODIFICATIONS.md](MODIFICATIONS.md)). Schriften, Bilder und Videos in Themes gehören ihren Urhebern.

Nicht mit Sony Interactive Entertainment verbunden oder von dort unterstützt. „PlayStation“ und „PS5“ sind Marken ihrer Inhaber. Nutzung auf eigene Gefahr.
