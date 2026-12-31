# Änderungen

<p>
  <a href="CHANGELOG.md"><img alt="English" src="https://img.shields.io/badge/English-read-30363d?style=for-the-badge"></a>
  <a href="CHANGELOG.de.md"><img alt="Deutsch" src="https://img.shields.io/badge/Deutsch-0070D1?style=for-the-badge"></a>
</p>

## 1.0.15 – 31.12.2026

Die ganze App wurde auf Fehler geprüft: das Studio, sein Server, die Payload, Home Screen Manager und die Werkzeuge für Releases. Das meiste, was dabei auffiel, braucht einen unglücklichen Moment, etwa eine volle Festplatte, ein zweites Fenster oder eine abgerissene Verbindung. Auch dann geht jetzt nichts mehr verloren.

- **Zwei Fenster, ein Theme:** Wurde ein Theme in einem anderen Fenster geändert, fragt das Studio jetzt, welche Fassung bleiben soll. Bisher gewann ohne Hinweis die zuletzt gespeicherte.
- **Verlassen, während das Speichern scheitert:** Lassen sich deine letzten Änderungen nicht speichern, fragt das Studio, bevor es das Theme verlässt, und versucht es auf Wunsch noch einmal. Auch die allerletzte Änderung geht beim schnellen Verlassen nicht mehr verloren.
- **Import, Sicherung und Wiederherstellung:** Ein Theme wird erst ersetzt, wenn das neue vollständig ist. Geht der PC genau in diesem Moment aus, kommt beim nächsten Start das alte zurück. Das Studio nennt Dateien, die es weglassen musste, und Themes, die sich nicht sichern oder wiederherstellen ließen.
- **Voller Speicher, beschädigte Dateien:** Passt ein Theme nicht mehr auf die PS5, ist seine Datei beschädigt (auch nur an einzelnen Stellen) oder wird der USB-Stick zu früh abgezogen, bleibt dein bisheriges Theme heil. Die PS5 sagt, warum das neue nicht installiert wurde. Auch dein gewähltes Theme bleibt gewählt, wenn die PS5 im falschen Moment ausgeht.
- **Payload senden während einer Übertragung oder Installation:** Die Payload sagt, dass sie wartet, und macht von selbst weiter, sobald die laufende fertig ist. Bisher konnte sie eine zweite daneben starten, und der Startbildschirm stürzte ab.
- **Große Dateien auf der PS5:** Animierte Kacheln und Spiel-Hintergründe über 24 MB erscheinen im Editor vollständig.
- **Schutz vor fremden Webseiten:** Zwölf Funktionen von Home Screen Manager (Profilbilder, System-Kacheln, Offline-Aktivierung) konnte jede Webseite nutzen, die in deinem Netzwerk offen war. Jetzt nehmen sie Änderungen nur noch von der eigenen Seite und von Programmen wie dem Studio an. Läuft der Home Screen Manager schon, wenn du diese Version lädst, starte die PS5 einmal neu: Bis dahin bleibt der alte. Ein fremdes Theme kann im Editor keine Bilder aus dem Internet mehr laden.
- **Besser ohne Maus bedienbar:** Bessere Beschriftungen für Vorleseprogramme, bessere Bedienung mit der Tastatur und an mehreren Stellen mehr Kontrast.
- **Klarere Meldungen:** Fehler werden jetzt in deiner Sprache erklärt, mit dem, was du tun kannst.
- **Start-Studio.bat:** Startet auch aus einem Netzwerkordner und sagt Bescheid, wenn noch ein Studio aus einem anderen Ordner oder eine ältere Version läuft.
- **Getestet:** Auf einer PS5 mit Firmware 12.00: ein Theme installieren und ersetzen, ein beschädigtes ablehnen, die Payload mitten in einer Übertragung laden und der Schutz des Home Screen Managers. Auf Firmware 13.60: der Start dieser Version mit Home Screen Manager und Live-Hintergrund.
- **Anleitungen:** Vier neue Einträge unter Fehlerbehebung, in allen fünf Sprachen.

Konsolen mit 1.0.0 bis 1.0.14 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.15](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.15)

## 1.0.14 – 30.12.2026

Deine eigenen Systemsymbole erscheinen jetzt auch im Kontrollzentrum, und Themes erscheinen auch dann sofort, wenn du eine neue Version bei laufendem Live-Hintergrund lädst.

- **Systemsymbole im Kontrollzentrum:** Deine eigenen Systemsymbole erscheinen jetzt auch im Kontrollzentrum: in der Leiste, auf den Karten und in den Fenstern hinter den Knöpfen. Auch dort kann die PS5 sie einfärben, zum Beispiel auf den Karten. Die kleinen Meldungen am Bildschirmrand behalten die Symbole der PS5. Ausprobiert auf Firmware 12.00 und 13.60.
- **Das Kontrollzentrum lädt selbst neu:** Bringt ein Theme andere Systemsymbole mit, lädt das Kontrollzentrum ein paar Sekunden nach dem Startbildschirm neu. Ein Theme ohne eigene Systemsymbole lässt es in Ruhe.
- **Symbole auswählen:** *Systemsymbole* im Editor hat eine Gruppe *Kontrollzentrum* mit den Symbolen der Leiste.
- **Zeilen in kleinen Fenstern:** Zeilen wie *Ausgabegerät* behielten das Symbol der PS5, auch wenn das Theme ein eigenes hatte; jetzt zeigen sie deines.
- **Neue Version bei laufendem Live-Hintergrund:** Hast du eine neue Version der Payload geladen, während LiveShell lief, wurden gesendete Themes gespeichert, erschienen aber erst nach einem Neustart der PS5. Jetzt erscheinen sie sofort. Dasselbe gilt für dein eigenes Profilbild, wenn du bei laufendem Live-Hintergrund ein Theme mit Profilbild wählst.
- **Der Home Screen Manager startet auch ohne eine bestimmte Bibliothek:** Das Schließen eines Ordners braucht eine Bibliothek des Startbildschirms der PS5. Hätte eine Konsole sie nicht bereitgestellt, wäre der Home Screen Manager gar nicht gestartet. Jetzt sucht er sie beim Start; fehlt sie, schließt nur das Fenster eines Ordners wie im Original: Startest du ein Spiel daraus, bleibt es offen, bis du Kreis drückst. Eine solche Konsole ist nicht bekannt.
- **Getestet:** Auf zwei PS5 mit Firmware 12.00 und 13.60: eigene Systemsymbole im Kontrollzentrum und in der Spielebibliothek, ein Spiel aus einem Ordner starten und einen Ordner verlassen. Auf 13.60 auch das Laden dieser Version, während ein Live-Hintergrund lief, und dabei ein Theme mit eigenem Profilbild.
- **Anleitungen:** Das Benutzerhandbuch nennt die geprüfte Firmware für die Systemsymbole und hat einen neuen Eintrag bei der Problemhilfe, in allen fünf Sprachen.

Konsolen mit 1.0.0 bis 1.0.13 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.14](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.14)

## 1.0.13 – 29.12.2026

Eigener Startton, eigene Systemsymbole und 24 Schriften zur Auswahl. Beim Laden öffnet die Payload kein Fenster mehr und beendet keine anderen Programme.

- **Systemsymbole (experimentell):** Unter *Systemsymbole* im Editor ersetzt du die Symbole der PS5, zum Beispiel die Lupe, das Zahnrad oder die Symbole in den Einstellungen, durch eigene Bilder (PNG oder SVG), höchstens 40 je Theme. Sie gelten in der oberen Leiste, in der Spielebibliothek, auf der Spielseite, in den Einstellungen und in den Trophäen, nicht im Kontrollzentrum. Ist eine Schaltfläche ausgewählt, kann die PS5 das Bild einfärben.
- **24 Schriften:** *Schriften ansehen* zeigt 24 frei lizenzierte Schriften, jede in ihrem eigenen Aussehen. Die gewählte kommt mit ins Theme.
- **Startton (experimentell):** Unter Startbildschirm > Startton ersetzt du den Ton beim Einschalten der PS5 oder den beim Aufwachen aus dem Ruhemodus durch eine eigene WAV- oder MP3-Datei, bis 32 MB. Dein Ton wird auf der PS5 genau in das Format und die Länge des Originals umgewandelt; die Lautstärke kannst du anpassen.
- **Original zurückholen:** Bevor etwas geschrieben wird, sichert Home Screen Manager das Original auf der Konsole und prüft die Sicherung; ohne geprüfte Sicherung wird nichts geschrieben. „Original zurückholen“ stellt die Datei Byte für Byte wieder her, und „Alles rückgängig machen, was ich geändert habe“ in Home Screen Manager ebenso.
- **Getestet:** Auf zwei PS5 mit Firmware 12.00 und 13.60 wurden Einschaltton und Aufwachton ersetzt, gehört und Byte für Byte zurückgeholt. Der Einschaltton kommt auch beim Neustart. Auf 13.60 ist jetzt auch die ganze Payload erprobt: ein Theme senden, eine mitgelieferte Schrift, eigene Systemsymbole an den genannten Stellen, der Start von Home Screen Manager und der Live-Hintergrund auf dem Startbildschirm. Auf 12.00 sind auch eigene Systemsymbole erprobt (außer in der Spielebibliothek), dazu die Medien-Reihe mit mehr als den üblichen 12 Apps (*Apps in der Medien-Reihe*). Andere Firmware ist noch nicht erprobt.
- **Kein Fenster nach dem Laden:** Home Screen Manager öffnet sein Menü nicht mehr im PS5-Browser, wenn die Payload ihn startet, auch wenn er vorher schon ohne PS5 Theme Studio benutzt wurde. Seine eigene Einstellung dafür bleibt, wie sie ist, und gilt weiter, wenn du ihn selbst startest.
- **Andere Programme bleiben in Ruhe:** Nach einem Neustart der PS5 konnte die Payload beim Laden ein anderes Programm beenden, zum Beispiel den ELF-Loader; dann startete Home Screen Manager nicht, und andere Apps erreichten den Loader nicht mehr. Jetzt beendet sie nur noch einen früheren Start von sich selbst. Der Fehler steckte im Original von ZhiThemes und in jeder bisherigen Version.
- **Neustart nötig:** Ein Home Screen Manager, der schon läuft, bleibt der alte. Starte die PS5 nach dem Update neu und lade PS5 Theme Studio wieder.
- **Quelltext:** Der Startton und der Start ohne Fenster sind eigene Teile, die PS5 Theme Studio in Home Screen Manager 2.5 einfügt (`build/homescreen_patches/studio-boot-sound.patch` und `studio-quiet-start.patch`); der geänderte Quelltext liegt dem Release bei.
- **Anleitungen:** Kurzanleitung, Handbuch und FAQ beschreiben den Startton in allen fünf Sprachen, das Handbuch auch die Systemsymbole und die Schriften.

Konsolen mit 1.0.0 bis 1.0.12 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.13](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.13)

## 1.0.12 – 28.12.2026

Die Spielordner von Home Screen Manager schließen sich jetzt von selbst, wenn du ein Spiel startest, und beim Verlassen gibt es keinen leeren Bildschirm mehr.

- **Spiel aus einem Ordner starten:** Die Ordnerseite schließt sich jetzt von selbst, und das Spiel kommt nach vorn. Bisher blieb der PS5-Browser mit dem Ordner über dem Spiel offen, und du musstest ihn mit Kreis schließen.
- **Ordner verlassen:** Ein Ordner, den du aus der Spielebibliothek geöffnet hast, hinterlässt keinen leeren Bildschirm mehr, wenn du ihn mit Kreis schließt; du landest auf dem Startbildschirm.
- **Eigene Hintergründe:** Home Screen Manager konnte abstürzen, wenn er einen eigenen Hintergrund wieder einsetzte, zum Beispiel nach einem Spiel-Update, weil für diese Aufgabe zu wenig Speicher vorgesehen war. Jetzt reicht er. Nachgestellt ist das bisher nur am PC.
- **Getestet:** Der Spielstart aus einem Ordner und das Verlassen eines Ordners wurden auf einer PS5 mit Firmware 12.00 ausprobiert.
- **Neustart nötig:** Ein Home Screen Manager, der schon läuft, bleibt der alte. Starte die PS5 nach dem Update neu und lade PS5 Theme Studio wieder; dann läuft der neue.
- **Quelltext:** Die drei Korrekturen sind Änderungen an Home Screen Manager 2.5 und als Pull Requests [24](https://github.com/lazyboy6791/PS5HomeScreenManager/pull/24) (für die nächste Version übernommen) und [29](https://github.com/lazyboy6791/PS5HomeScreenManager/pull/29) an seinen Autor gegangen. PS5 Theme Studio setzt sie beim Bau von Home Screen Manager ein (`build/homescreen_patches/`); die Quelltext-ZIP des Releases enthält sie.

Konsolen mit 1.0.0 bis 1.0.11 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.12](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.12)

## 1.0.11 – 25.12.2026

Die Payload ist jetzt für Firmware bis 14.42 gemacht, der Live-Hintergrund eingeschlossen, und bringt Home Screen Manager 2.5 mit.

- **Firmware 14.42:** Die Payload und Home Screen Manager kennen jetzt auch Firmware 14.42; bisher war 14.40 die letzte, und auf 14.42 startete beides nicht. Auf jeder anderen Firmware arbeitet beides wie bisher. Getestet ist weiterhin nur 12.00.
- **Live-Hintergrund auf neuerer Firmware:** Das fertige LiveShell 1.5.2 in 1.0.10 kannte Firmware nur bis 13.60, auf 14.x gab es deshalb keinen Live-Hintergrund. PS5 Theme Studio baut LiveShell jetzt selbst, aus dem veröffentlichten Quelltext von ZiZc3 und mit demselben SDK wie die Payload. Damit kennt es ebenfalls Firmware bis 14.42.
- **LiveShell 1.7.0:** Auf seiner eigenen Seite (`http://PS5-IP:9050`) gibt es jetzt auch animierte Spielkacheln und Avatare, ein 4K-Video pro Spiel und das nächste Video, wenn eines endet. Ist die PS5 gerade erst eingeschaltet, wartet LiveShell mit dem Video, bis sie zwei Minuten läuft, weil ein früherer Start den Startbildschirm abstürzen lassen konnte. „Discover“, die Online-Liste mit Hintergründen auf LiveShells eigener Seite, fehlt: Diesen Teil des Quelltexts veröffentlicht der Autor nicht.
- **Home Screen Manager 2.5:** Sein Menü, die Seiten seiner Ordner und jetzt auch seine Meldungen auf der PS5 gibt es in sieben Sprachen (neu: Portugiesisch und Türkisch), und er richtet sich nach der Systemsprache der PS5. Die Übersetzung kommt jetzt von Home Screen Manager selbst und ersetzt unsere; hattest du im Menü eine andere Sprache gewählt, wähle sie einmal neu. Ebenfalls neu darin: Ordnerbilder mit zufälligen Spielen, Sortierung, Ansicht und Markierungsfarbe je Ordner und die Kacheln PlayStation Plus und Willkommen. Unter *Erweiterte Einstellungen* kann er jetzt Konten offline aktivieren; von allein passiert dort nichts, und Spielstände können dadurch unbrauchbar sein, bis du es zurücknimmst.
- **Seite Startbildschirm:** Eine Kachel PlayStation Store, PlayStation Plus oder Willkommen, die etwas anderes öffnet, ist jetzt mit *Umgeleitet* markiert, und das Studio sagt, warum sie sich nicht umbenennen lässt.
- **Quelltext:** Die Quelltext-ZIP enthält jetzt genau den Quelltext des LiveShell in der Payload. In 1.0.10 war es der von LiveShell 1.5.0, weil es für 1.5.2 keinen veröffentlichten gibt. Die Schriftensammlung aus dem Repository von Home Screen Manager, die in der ZIP von 1.0.10 noch lag, ist nicht mehr dabei, weil einige ihrer Schriften keine freie Lizenz haben.
- **SDK:** Die Payload wird mit dem PS5 payload SDK 0.52 von EchoStretch/sdk und dem Startcode des offiziellen SDK vom 23.12.2026 gebaut. Neben 14.42 bringt das drei Korrekturen: zwei dagegen, dass beim Lesen oder Schreiben im Speicher eines anderen Programms über das Ende der Daten hinaus kopiert wird, und eine beim Schließen von Bibliotheken. `build/make_sdk.sh` stellt dieses SDK aus öffentlichen Teilen her und prüft das Ergebnis.

Konsolen mit 1.0.0 bis 1.0.10 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.11](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.11)

## 1.0.10 – 24.12.2026

Home Screen Manager 2.4 ersetzt Home Hider, in fünf Sprachen, und den Live-Hintergrund bringt die Payload jetzt selbst mit. Kommt das Theme nicht in den Startbildschirm, versucht die Payload es ein zweites Mal.

- **Home Screen Manager ersetzt Home Hider:** Die Payload bringt jetzt Home Screen Manager 2.4 von lazyboy6791 mit, den Nachfolger von Home Hider, und startet ihn wie bisher Home Hider. Beim ersten Start übernimmt er die Daten von Home Hider (ausgeblendete Kacheln, Namen, Reihenfolge, Einstellungen). Sein Menü hat Port 9797 statt 8090. Ein noch laufendes Home Hider wird vorher gebeten, sich zu beenden; nimm es aus deiner Autoload-Liste.
- **Drei Systemschriften:** PS5 Theme Studio baut Home Screen Manager selbst aus dem Quelltext und nimmt nur die Schriften mit freier Lizenz mit (Black Ops One, Shojumaru, Firecat). Die sieben anderen Schriften des Originals fehlen; eigene Schriften kannst du in seinem Menü weiterhin hinzufügen.
- **Home Screen Manager in fünf Sprachen:** Sein Menü und die Seiten seiner Ordner gibt es jetzt neben Englisch auch auf Deutsch, Spanisch, Französisch und Italienisch. Das Menü nimmt die Sprache des Browsers (auf der PS5: die der Konsole); oben rechts wählst du eine andere, und die Wahl bleibt in diesem Browser gespeichert. Meldungen, die Home Screen Manager auf der PS5 einblendet, bleiben englisch.
- **Live-Hintergrund:** Home Screen Manager enthält LiveShell nicht mehr. Deshalb bringt die Payload LiveShell 1.5.2 von ZiZc3 selbst mit, unverändert, und startet es, solange der Live-Hintergrund an ist. War der Live-Hintergrund in Home Hider an, bleibt er an. Schaltest du ihn aus, verschwindet nur das Video: Der Startbildschirm startet dabei nicht neu, und LiveShell bleibt ohne Video geladen, bis die PS5 neu startet. Neu unter *Optionen > PS5 Theme Studio > Werkzeuge*: *Live-Hintergrund (LiveShell)* Ein/Aus.
- **Studio:** Die Seite Startbildschirm spricht mit Home Screen Manager, die Seite Live-Hintergrund mit LiveShell und der Payload. Mit einer älteren Payload auf der PS5 sagt die Seite Live-Hintergrund, dass die Payload aktualisiert werden muss.
- **Zweiter Ladeversuch:** Kommt das Theme beim Laden der Payload oder nach einem Neustart des Startbildschirms nicht in den Startbildschirm, versucht die Payload es nach drei Sekunden selbst noch einmal. Bisher blieb das Theme dann weg, bis du die ELF erneut gesendet hast. Erst wenn auch der zweite Versuch scheitert, meldet die PS5 „Einschleusen fehlgeschlagen“, jetzt auch nach einem Neustart des Startbildschirms.
- **Live-Hintergrund im Studio:** Ein hochgeladenes Video bekommt sofort ein Vorschaubild (wenn dein Browser das Video abspielen kann; HEVC können viele nicht). „Läuft“ steht erst da, wenn das Video auf der PS5 wirklich spielt, bis dahin „Startet“. Kann LiveShell ein Video nicht zeigen, sagt die Seite das.
- **Texte durchgesehen:** Die spanischen, französischen und italienischen Texte von Studio, PS5-Meldungen, Home Screen Manager, klassischem Editor und Anleitungen wurden gegengelesen und an über 150 Stellen verbessert, zum Beispiel falsch benannte Menüpunkte und missverständliche Meldungen. Ein USB-Stick heißt jetzt überall gleich.
- **Port 8090 ist frei:** Die Payload nutzt ihn nicht mehr, und eine andere App dort lässt sie in Ruhe.
- **Quelltext:** Jedem Release liegt `HomeScreenManager-2.4-studio.source.zip` bei, der geänderte Quelltext von Home Screen Manager mit dem Quelltext von LiveShell.
- **SDK 0.52:** Die Payload wird mit dem PS5 payload SDK 0.52 von EchoStretch/sdk gebaut statt mit dem offiziellen 0.50. Es ist das 0.50 mit zwei weiteren Firmwares in der Liste des SDK (14.23 und 14.40); sonst ist nichts anders. Die Payload ist damit für Firmware 1.00 – 14.40 gemacht; getestet ist sie weiterhin nur auf 12.00.

Konsolen mit 1.0.0 bis 1.0.9 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.10](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.10)

## 1.0.9 – 23.12.2026

Neu im Studio: sechs weitere Vorlagen, eigene Themes bei der Galerie einreichen, ein Fehlerbericht und eine Rückfrage, bevor das Senden ausgeschaltete Themes wieder einschaltet. Die Payload auf der PS5 arbeitet wie in 1.0.8.

- **Sechs neue Vorlagen:** OLED-Schwarz (reines Schwarz), Hoher Kontrast (dicker Rahmen, große Kacheln), Frühling, Sommer, Herbst und Winter.
- **Eigenes Theme aus dem Studio einreichen:** *Galerie > Eigenes Theme einreichen* macht eine ZIP mit Theme, Bild und Angaben und öffnet die richtige Seite auf GitHub. Dort hängst du die Datei an; das Studio selbst sendet nichts.
- **Problem melden:** *Einstellungen > Über > Problem melden* stellt Version und letzte Logzeilen zusammen, ohne Adressen, deinen Benutzernamen oder deine Ordner. Du liest, kopierst oder speicherst den Bericht; gesendet wird nichts.
- **Senden ohne Aktivieren:** Waren die Themes auf der PS5 ausgeschaltet (*PS5-Standard*), schaltete das Senden sie ungefragt wieder ein. Das Studio erkennt das jetzt und fragt vorher.
- **Schnellerer Start:** Die Seite des Studios nutzt ihre Verbindungen zum lokalen Server mehrfach, statt für jede Datei eine neue zu öffnen (etwa 1 statt 51 pro Start).
- **Studio:** meldet, wenn eine neue Version erschienen ist. Einmal am Tag liest es die Versionsnummer der neuesten Ausgabe auf GitHub (die Datei, aus der auch die Konsolen ihre Updates holen), zeigt pro Version einmal einen kurzen Hinweis und im Bereich *Über* eine Zeile mit Link zu den Neuerungen. Über dich oder deine Themes wird nichts gesendet; *Einstellungen > Allgemein > Nach neuen Versionen suchen* schaltet es ab.
- **Prüfbare Downloads:** Jedes Release hat ab jetzt `SHA256SUMS.txt.sig`, die Signatur der Prüfsummen mit dem Schlüssel, mit dem die Konsolen Updates prüfen. `python tools/verify_release.py <Ordner>` prüft heruntergeladene Dateien damit.

Konsolen mit 1.0.0 bis 1.0.8 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.9](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.9)

## 1.0.8 – 18.12.2026

Eine Korrektur für das Studio auf langsameren PCs.

- **Studio:** Auf einem langsameren PC konnten der Seite des Studios beim Laden einzelne Dateien fehlen (der lokale Server wies Verbindungen ab, wenn viele gleichzeitig kamen). Jetzt lässt er sie warten.

Die Payload auf der PS5 arbeitet wie in 1.0.7; Konsolen mit 1.0.0 bis 1.0.7 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.8](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.8)

## 1.0.7 – 11.12.2026

Eine Sicherheitskorrektur für die Payload und klarere Worte zur Panel-Tönung.

- **Sicherheit:** Webseiten können über die Payload nichts mehr auf der PS5 ändern. Bisher konnte eine Seite, die in einem Browser in deinem Netzwerk offen war, unbemerkt Themes auf der Konsole löschen oder überschreiben. Jetzt dürfen das nur noch die eigene Seite des Editors und das Studio (beide funktionieren wie bisher).
- **Panel-Tönung:** Der Hinweis sagt jetzt, was sie auf der PS5 tut (auf einer Konsole ausprobiert): Menüs, Dialoge und Karten werden getönt, auch im Kontrollzentrum; ganzseitige Hintergründe wie die Einstellungen bleiben, wie sie sind. Die *Panel-Deckkraft* geht im Studio bis 2, wie auf der PS5 (sie endete bei 1).
- **Studio:** Die Kreuz-Taste in der Tastenauswahl zeigt dasselbe Zeichen wie der Editor (×).
- **Anleitungen:** Der Abschnitt *Sicherheit und Datenschutz* im Benutzerhandbuch beschreibt die neue Prüfung, in jeder Sprache.

Konsolen mit 1.0.0 bis 1.0.6 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.7](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.7)

## 1.0.6 – 08.12.2026

Ein Wort für jede Sache in jeder Sprache, und die Anleitungen in allen fünf Sprachen des Studios.

- **Überall dieselben Begriffe.** In jeder Sprache nennen Studio, Editor, PS5-Menü und PS5-Benachrichtigungen jede Sache jetzt gleich: mit dem Wort der PS5, wo sie eines hat. Im Deutschen heißt es durchgehend „Logs“, „Spielebibliothek“ und „Zuletzt gespielt“, im Englischen „USB drive“, im Spanischen „mosaico“ für eine Kachel, im Französischen „clé USB“ und „Multimédia“, im Italienischen „log“. Die Anleitungen verwenden in jeder Sprache dieselben Wörter.
- **Französisch:** PS5-Menü und Benachrichtigungen folgen jetzt der französischen Typografie (geschütztes Leerzeichen vor „:“, „!“ und „?“, „…“ und typografische Apostrophe).
- **Behoben:** Beim Senden einer einzelnen Datei stand im Englischen, Spanischen und Französischen die Mehrzahl („1 files“); jetzt steht dort „1 file“, „1 archivo“ bzw. „1 fichier“.
- **Anleitungen in jeder Sprache des Studios:** Kurzanleitung, Benutzerhandbuch und FAQ als PDF (und HTML) auf Deutsch, Englisch, Spanisch, Französisch und Italienisch, mit Screenshots des Studios. Sie liegen jedem Release bei; bei 1.0.5 wurden sie nachgereicht.
- **Editor auf der PS5:** Der Name des Themes in der oberen Leiste wird vollständig angezeigt (im PS5-Browser war er auf „STUDIO-“ abgeschnitten): Fehlt Platz, wird zuerst die Statuszeile schmaler und dann die Schrift des Namens kleiner. Die Knöpfe unter der Theme-Liste brechen in der kleinsten Zoomstufe um, und die Statuszeile zeigt ihre ganze Meldung als Tooltip.
- **Studio:** Knöpfe und Texte bleiben mit jeder Akzentfarbe gut lesbar, hell wie dunkel; das Logo im Info-Fenster hat wieder seine richtige Größe; eine Suche in der Bibliothek ohne Treffer sagt das und bietet an, die Suche zu leeren; Auswahlfelder und Knöpfe brechen um, statt abgeschnitten zu werden (Spanisch, Italienisch); im schmalen Fenster verdeckt das geschlossene Seitenfeld nicht mehr die linke Leiste.

Konsolen mit 1.0.0 bis 1.0.5 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.6](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.6)

## 1.0.5 – 07.12.2026

Eine ELF für alles: Die PS5-Payload bringt jetzt Home Hider mit.

- **Home Hider ist in der PS5-Payload dabei.** Die PS5-Theme-Studio-ELF bringt jetzt Home Hider 2.1 von Euphoric-Dev (GPL-3.0) unverändert mit und startet es, sobald das Theme geladen ist, außer es läuft schon. Für die Startbildschirm-Seite des Studios (Kacheln ausblenden, umbenennen und sortieren, Live-Hintergrund) reicht damit eine ELF. *Optionen > PS5 Theme Studio > Werkzeuge* öffnet das Menü von Home Hider im PS5-Browser und schaltet das Mitstarten ein oder aus. Beim ersten Mal startet Home Hider nach einem Neustart still, statt sein Menü zu öffnen; Einstellungen, die in Home Hider gemacht wurden, bleiben, wie sie sind. Nutzt schon eine andere App Port 8090, startet Home Hider nicht, und die PS5 sagt das. Sein Quelltext liegt dem Release bei.
- **Startbildschirm-Seite:** Neben „Reihenfolge ändern“ steht kein verirrtes „false“ mehr, wenn keine Kachel ausgeblendet ist.

Konsolen mit 1.0.0 bis 1.0.4 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.5](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.5)

## 1.0.4 – 07.12.2026

Ein Update für das Studio am PC; die PS5-Payload ist bis auf die Versionsnummer unverändert.

- **Behoben: Das Senden eines Themes an eine echte PS5 konnte ihr einen Wert ausserhalb des gültigen Bereichs übergeben** (z. B. aus einer importierten oder handbearbeiteten `.ztheme`). Werte werden jetzt nur beim Senden an eine Konsole in den Bereich der Engine geklemmt; das am PC gespeicherte Theme ändert sich dadurch nie.
- Ein paar kleinere Fixes: Ein Netzwerkfehler beim Herunterladen des Pakets eines Themes zeigt jetzt eine passende Meldung statt eines rohen Fehlers, zwei UI-Listener melden sich jetzt korrekt ab, wenn ihre Ansicht schliesst bevor eine Hintergrundaufgabe fertig ist, und der Release-Bau prüft jetzt jede Datei unter `app/particles`, `studio/css`, `studio/js`, `studio/i18n`, `studio/data` und `studio/assets` gegen Git, nicht nur die vorherige feste Liste.

Konsolen mit 1.0.0 bis 1.0.3 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.4](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.4)

## 1.0.3 – 07.12.2026

Ein Update für das Studio am PC; die PS5-Payload ist bis auf die Versionsnummer unverändert.

- **Behoben: Das Studio startete aus der Release-ZIP nicht.** Es zeigte „Server nicht erreichbar“, weil eine nötige Datei (`studio/data/fields.json`) in den ZIPs von 1.0.0 bis 1.0.2 fehlte. Der Release-Bau prüft jetzt, dass alle Dateien in der ZIP sind, die das Studio braucht.
- **Python inklusive:** Die Release-ZIP bringt ihr eigenes Python für Windows mit (64 Bit, das „embeddable package“ von python.org, im Ordner `python`). Nichts mehr zu installieren: entpacken, `Start-Studio.bat` doppelklicken.
- **Zuverlässiger Start:** Das Studio-Fenster öffnet sich erst, wenn das Studio läuft (vorher konnte auf langsameren PCs „Server nicht erreichbar“ erscheinen). Ist Port 4444 von einem anderen Programm belegt, nimmt das Studio einen anderen Port. Ein zweiter Start öffnet das schon laufende Studio.
- **Klare Meldungen** im schwarzen Fenster (Deutsch und Englisch), wenn die ZIP nicht entpackt wurde oder kein funktionierendes Python gefunden wird.
- Zum Gestalten muss die PS5 nicht an sein, gebraucht wird sie erst zum Senden. Das steht jetzt auch in der Anleitung.

Konsolen mit 1.0.0 bis 1.0.2 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.3](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.3)

## 1.0.2 – 05.12.2026

- **Editor im PS5-Browser:** *Optionen > PS5 Theme Studio > Werkzeuge > Editor* öffnet jetzt den Browser der PS5 mit dem Editor. Bisher stand dort nur die Adresse.
- **Info:** Der Versions-Eintrag unter *Info* öffnet die GitHub-Seite von PS5 Theme Studio im Browser der PS5 und heißt nur noch „PS5 Theme Studio <Version>“. Bisher zeigte er den QR-Code des Original-ZhiThemes. *Unterstützen* zeigt weiter den Ko-fi-QR-Code von Zhi.
- Beides geht auch, wenn die Themes ausgeschaltet sind. Öffnet sich der Browser nicht, nennt die PS5 die Adresse für PC oder Handy.

Konsolen mit 1.0.0 oder 1.0.1 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.2](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.2)

## 1.0.1 – 05.12.2026

Ein Sicherheits-Update für die PS5-Payload.

- **Später geladene andere HENs:** etaHEN, OnionHEN, AniketosHEN (sowie Yoncore, kylin-core, wmdw-jwm, CheatRunner) laden sich ebenfalls in den Startbildschirm, und zwei davon bringen ihn zum Absturz. Läuft einer davon schon, startete die Payload bisher schon nicht. Wird einer *nach* PS5 Theme Studio geladen, schaltet sich das Theme jetzt ab, bevor der andere in den Startbildschirm lädt, und die PS5 sagt warum. Starte danach die PS5 neu, um die Themes wieder zu nutzen.
- Der Hinweis zu *Apps in der Medien-Reihe* sagt jetzt, dass die Option erst kurz auf einer echten Konsole ausprobiert wurde.

Konsolen mit 1.0.0 finden dieses Update unter Optionen > PS5 Theme Studio > Updates.

Download: [Version 1.0.1](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.1)

## 1.0.0 – 05.12.2026

Die erste öffentliche Version: ein freundliches Studio für eigene PS5-Themes. Gestalte deinen Startbildschirm mit Live-Vorschau und sende ihn mit einem Klick an deine Konsole.

PS5 Theme Studio ist eine geänderte Version von [ZhiThemes](https://github.com/itsRealZhi/ZhiThemes) von Zhi (GPL-3.0) und baut auf [OnionHEN](https://github.com/aydencharles/onionHEN) auf. Es ist **nicht** das Original-ZhiThemes und wird von dessen Autor nicht unterstützt. Was geändert wurde, steht in [MODIFICATIONS.md](MODIFICATIONS.md).

### Das Wichtigste

- **Live-Vorschau** von Startbildschirm, Spielseite, Einstellungen und Trophäen. Klick auf ein Element öffnet seine Einstellungen, mit gehaltenem `V` vergleichst du mit dem Original.
- **Einfach von Anfang an:** rund 100 Einstellungen in verständlichen Bereichen, eine Akzentfarbe und ein Rundungs-Regler. Alle über 560 Felder der Engine bleiben unter *Erweitert* durchsuchbar.
- **Vorlagen:** Klar, Neon, Retro, Minimal, Bibliothek, Offline-Konsole.
- **Wallpaper** aus Bildern (mit Zuschnitt) oder MP4, Farben aus dem Wallpaper aufnehmen.
- **Musik & Ton:** Musik für den Startbildschirm aus MP3, M4A, AAC, WAV, OGG oder MP4. Der Browser wandelt sie in die MP4 um, die die PS5 abspielt; mit „Anhören“-Knopf.
- **Cover pro Spiel:** quadratische, hochkante, Steam-, Hintergrund- und Logo-Bilder für jeden installierten Titel (auch Homebrew-Apps), vom PC oder von SteamGridDB, dazu leere Vorlagen in der richtigen Größe.
- **Startbildschirm** (mit Home Hider auf der PS5): Kacheln ausblenden, umbenennen, sortieren und verschieben; Live-Hintergrund mit LiveShell.
- **Galerie:** eine Seite für Themes aus der Community-Galerie. Jede Datei wird vor dem Laden mit der Galerie-Liste abgeglichen. Die Galerie startet leer; Themes kommen über Pull Requests im [Galerie-Repository](https://github.com/strongt1me/PS5-Theme-Studio-Gallery) dazu.
- **An PS5 senden** übers Netzwerk, mit Netzwerksuche und Theme-Prüfung vor dem Senden.
- Rückgängig/Wiederholen mit Verlauf, Autospeichern, Backups, Befehlspalette (`Strg K`).
- Sprachen der Oberfläche: Deutsch, English, Español, Français, Italiano. Die Meldungen auf der PS5 folgen der Systemsprache der Konsole.

### Bitte beachten

- **Firmware 1.00 – 14.22:** Die Payload ist für jede PS5-Firmware gemacht, auf der ein Jailbreak ELF-Payloads ausführt. Getestet auf 12.00; ZhiThemes wurde auf 9.60 gebaut und auf 13.60 bestätigt; auf 4.03 – 7.00 folgen Teile der älteren Startseite dem Theme noch nicht. Andere Versionen sind noch nicht getestet, Berichte sind willkommen.
- Die Option *Apps in der Medien-Reihe* (`rowMaxMedia`) ist experimentell.
- Die Übersetzungen sind maschinell unterstützt und noch nicht von Muttersprachlern geprüft.
- Ohne Netzwerkverbindung exportierst du eine `.ztheme` und installierst sie von einem USB-Stick.

Download: [Version 1.0.0](https://github.com/strongt1me/PS5-Theme-Studio/releases/tag/v1.0.0)
