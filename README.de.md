# OEPV-Planer für Home Assistant

[English](README.md) · **Deutsch**

## KI-Einsatz

ChatGPT Codex unterstützte Entwicklung und Tests. Google Gemini prüfte den Code von 0.2.4 und den Prüfstand von 0.3.0 statisch. Die Änderungen an 0.3.1 waren nicht Teil dieser Reviews.

## Support

> **Privates Projekt · Kein Support**
>
> Dies ist ein privates Projekt, dessen Quellcode zur Erfüllung der Veröffentlichungs- und Lizenzbedingungen öffentlich zugänglich gemacht wird. Es wird kein Support angeboten. Fehlermeldungen, Verbesserungsvorschläge und externe Beiträge werden nicht entgegengenommen.

## Haftungsausschluss

**Die Nutzung dieser Integration erfolgt auf eigene Gefahr.** Sie wird ohne Gewähr bereitgestellt. Fahrpläne, Verspätungen, Ausfälle und Zugpositionen können unvollständig, fehlerhaft oder veraltet sein. Prüfe wichtige Verbindungen direkt beim Verkehrsunternehmen.

Für Gewährleistung und Haftung gelten die Artikel 7 und 8 der [EUPL 1.2](LICENSE). Gesetzlich zwingende Haftung bleibt unberührt.

**Wann fährt der nächste Zug, und reicht die Zeit zum Umsteigen?** Der OEPV-Planer zeigt Abfahrten in zwei Richtungen, vergleicht Verbindungen und stellt die Halte vor dem Einstieg als Schema dar. Die eigene Home-Assistant-Integration fragt die Fahrplandienste ab. Das Dashboard benötigt nur ein JavaScript-Modul.

**Version 0.3.1** · [Änderungen](CHANGELOG.md) · [Lizenz EUPL 1.2](LICENSE) · [Datenquellen und Datenschutz](docs/Datenquellen.md) · [Entwicklung und Tests](docs/Entwicklung.md)

## Was zeigt das Dashboard?

| Ansicht | Inhalt |
| --- | --- |
| Abfahrten | Bis zu fünf Abfahrten je Richtung, mit Plandaten, Prognose, Ausfällen und Gleis, soweit verfügbar. |
| Verbindungen | Vier gemeinsame Streckenplätze. Je Suche bis zu zwei Reisevorschläge mit Fußwegen, Umstiegen und Hinweisen. |
| Einstellungen | Abfahrtsbahnhof und Richtungen, Freigaben, Favoriten, getrennte Schalter für IRIS und bahn.jetzt, Live-Pause, Diagnose und Abrufstatistik. |
| Kompaktkarte | Beide Richtungen auf einem anderen Dashboard. Ein Klick öffnet den gewählten HA-Pfad oder eine HTTPS-Adresse. |

Bei einer Neuinstallation sind der Monitor und alle vier Streckenplätze leer. Unter **Einstellungen → Abfahrtsmonitor** zuerst den Abfahrtsbahnhof und dann zwei unterschiedliche Richtungsbahnhöfe auswählen. Alle drei Bahnhöfe müssen verschieden sein. Mit **Speichern** übernehmen und **Abfahrten** öffnen. Ein Zug erscheint unter dem ersten passenden Folgehalt, auch wenn er darüber hinaus weiterfährt. Bei einem Update bleiben gespeicherte Bahnhöfe erhalten.

## Vor dem ersten Aufruf

- Für die Einrichtung ist ein HA-Administratorkonto erforderlich, für die manuelle Installation zusätzlich Zugriff auf den Konfigurationsordner. Die Dashboard-Beispiele verwenden die HA-Oberfläche. Die Integration unterstützt Deutsch und Englisch, die Karten sind deutschsprachig. Zeitzone ist `Europe/Berlin`.
- Version 0.3.1 wurde lokal mit simulierten HA-Schnittstellen und Fahrplandaten geprüft. Der letzte Praxistest betraf 0.2.5. Eine Mindestversion für Core ist noch nicht bestimmt. Der HACS-Umstieg wurde noch nicht im Zielsystem getestet.
- **Ein leerer Monitor ruft keine Fahrplandaten ab.** Bereits die Bahnhofssuche sendet den Suchbegriff an Transitous und erfordert aktive Live-Abrufe. Nach der Einrichtung können das Öffnen des Monitors, das Einblenden der Kompaktkarte und das Aufrufen gespeicherter Verbindungen externe Anfragen auslösen. Für einen Test ohne externe Abrufe keine Suche starten. Bei vorhandenen Einstellungen zuerst die Live-Abrufe über die Einstellungskarte pausieren.
- Den öffentlichen Transitous-Dienst nur im Rahmen der [Nutzungsregeln](https://transitous.org/api/) verwenden. **Kommerzielle Nutzung dieses Dienstes ist untersagt.** Automatisierte Abrufe vorab mit Transitous abstimmen. Das gilt es insbesondere bei dauerhaft angezeigten Dashboards und automatischem Wiederöffnen zu klären. Hinweise zu IRIS und bahn.jetzt vor der Verwendung lesen.

## Installation

Wer den Planer bereits nutzt, findet unter [Update und Entfernung](#update-und-entfernung) die Schritte zum Erhalt der bisherigen Einstellungen.

1. Sicherung prüfen. Einen der beiden Installationswege wählen.
   - **HACS** · Unter [Benutzerdefinierte Repositories](https://www.hacs.xyz/docs/faq/custom_repositories/) `https://github.com/Brain3112/OEPV-Planer` als **Integration** hinzufügen. Anschließend den OEPV-Planer in HACS öffnen und einmal **Herunterladen** wählen. Prüfen, ob die gewünschte Version angeboten wird.
   - **Manuell** · Den vollständigen Ordner `custom_components/oepv_planer/` einschließlich `www/` unter demselben Pfad ins HA-Konfigurationsverzeichnis kopieren. Gemeinsame Ordner erhalten.
2. HA-Konfiguration prüfen. Bei erfolgreicher Prüfung Home Assistant Core neu starten. HA verwaltet die im Manifest genannte Bibliothek `defusedxml` selbst.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → OEPV-Planer**. Eine erreichbare Kontakt-E-Mail eintragen. Sie wird bei jeder Transitous-Anfrage im HTTP-Header übermittelt. Änderungen sind über **Neu konfigurieren** möglich.
4. Browser neu laden. Die Integration lädt die Karten automatisch. Keine zusätzliche Dashboard-Ressource eintragen.
5. Ein leeres Dashboard mit URL-Pfad `oepv-planer` erstellen. Im Rohkonfigurationseditor des **neuen** Dashboards den Inhalt von [examples/dashboard.yaml](examples/dashboard.yaml) einfügen. Bestehende Dashboards dabei nicht überschreiben. Die erste Ansicht ist der Abfahrtsmonitor. Die Option `zentral: true` blendet doppelte Einstellungsbuttons aus.

Für einen ersten Test nur mit Einstellungen anstelle des Dashboards aus Schritt 5 diese manuelle Karte hinzufügen und **Live-Abrufe pausieren** wählen.

```yaml
type: custom:oepv-planer-card
einstellungen: true
```

### Kompaktkarte auf dem Hauptdashboard

Im Kartenmenü nach **OEPV-Planer – Kompaktkarte** suchen. Dashboard oder Link im grafischen Editor auswählen. Die Vorschau verwendet Beispieldaten. Alternativ [diese manuelle Karte](examples/kompakt.yaml) einfügen:

```yaml
type: custom:oepv-kompakt
ziel: /oepv-planer/abfahrten
```

Für ein externes Ziel beispielsweise `ziel: "https://example.org/"` setzen. Bei einer abweichenden Dashboard-URL den Pfad anpassen. Die Karte nutzt dieselben Bahnhöfe und Berechtigungen wie der große Monitor.

## Zugriffe verwalten

Als HA-Administrator **Einstellungen → Benutzerverwaltung** öffnen, Rolle wählen und **Berechtigungen speichern**. Die Rollen gelten nur im Planer. Die HA-Einstellung „Nur für Administratoren“ am Dashboard muss für andere Konten zusätzlich ausgeschaltet sein.

| Rolle | Befugnisse |
| --- | --- |
| Kein Zugriff | Keine Planerdaten. Voreinstellung für neue reguläre Konten. |
| Nur Anzeige | Abfahrten und gespeicherte Verbindungen einschließlich Fahrtinformationen abrufen. |
| Bearbeiten | Zusätzlich suchen, Alternativen planen und gemeinsame Strecken und Favoriten ändern. |
| Administrator | Zusätzlich Monitor, Pause, IRIS, bahn.jetzt, Statistik und Diagnose verwalten. |
| HA-Administrator | Alle Funktionen einschließlich Rollenvergabe. Fest zugeordnet. |

Inaktive Konten sind gesperrt. Ihre Freigaben lassen sich entziehen, damit sie bei Reaktivierung keinen Zugriff zurückerhalten. Beim Speichern werden Freigaben gelöschter Konten entfernt. Lesende Konten können Wunschzeiten wählen, aber keine Aktualisierung unter Umgehung des Zwischenspeichers erzwingen.

**Die Strecken sind gemeinsam.** Keine privaten Ziele speichern, die andere berechtigte Personen nicht sehen sollen. Entzogene Rechte greifen für weitere Abfragen. Bereits angezeigte Inhalte können bis zum Neuladen sichtbar bleiben.

## Schnittstellen im Überblick

| Quelle | Aufgabe | Wann? |
| --- | --- | --- |
| [Transitous / MOTIS](https://transitous.org/api/) | Ortssuche, Verbindungen, Zuglauf und Abfahrten | Bei Suche, Anzeige oder Aktualisierung |
| [DB IRIS](https://iris.noncd.db.de/) | Ergänzende Störungsgründe und Ausfälle | Optional, standardmäßig aus. Nutzungsbedingungen des Direktzugangs offen |
| [bahn.jetzt](https://bahn.jetzt/) | Positionsdaten für den Zulauf | Nur nach Aktivierung unter **Einstellungen → bahn.jetzt aktivieren**, bei geeigneten Fahrten |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Zielpunkt auf der eingebetteten Karte | Beim Öffnen der Kartenansicht im Browser |

Transitous erhält die Kontaktadresse und je nach Anfrage Suchtexte, Haltestellenkennungen, Koordinaten oder Reisezeiten. Bei aktiviertem IRIS kann der Planer Bahnhofsnamen, Bahnhofsnummern und Zeitfenster an die Deutsche Bahn senden. Von bahn.jetzt ruft er eine allgemeine Momentaufnahme ohne Kontaktadresse oder Strecke ab. Beim Öffnen der Karte sendet der Browser einen festen Ausschnitt um das Ziel und dessen Koordinaten direkt an OpenStreetMap.

[Welche Daten werden übertragen? Wie lange bleiben Ergebnisse gültig?](docs/Datenquellen.md) · [Transitous-Quellen](https://transitous.org/sources/) · © [OpenStreetMap-Mitwirkende](https://www.openstreetmap.org/copyright)

## Häufige Fragen

**Was bedeutet +0?** Die gemeldete Abfahrtszeit entspricht exakt dem Fahrplan. „Geschätzt“ übernimmt die Abweichung eines früheren Ereignisses. „Prognose“ bezeichnet eine Vorhersage für diesen Halt, „bestätigt“ eine beobachtete Zeit. Bei reinen Fahrplandaten oder veralteten Angaben gibt es kein grünes +0. „Gleis offen“ bedeutet, dass keine Gleisnummer vorliegt. „In 5 min“ zählt bis zur angezeigten Abfahrt. Entfällt der Richtungshalt, wird die Fahrt für diese Richtung ausgelassen. Ganze Zugausfälle bleiben als Ausfall sichtbar.

**Warum fehlt die Zugposition?** Zuerst den Schalter für bahn.jetzt prüfen. Die Abrufzeit sagt nichts über den unbekannten Messzeitpunkt aus. Der Planer braucht eine eindeutige Fahrt und einen plausiblen Punkt vor dem Einstieg. Der Abruf muss weniger als 90 Sekunden zurückliegen. Eine Angabe von bahn.jetzt ist keine garantierte GPS-Messung. Die Anzahl der Abrufe belegt keine erfolgreiche Zuordnung. Die OpenStreetMap-Ansicht zeigt nur das Ziel.

**Warum fehlen Abfahrten oder Gleise?** Der Monitor wertet bis zu 36 angeforderte Schienenabfahrten aus. Fehlt der gewählte Folgehalt oder das Gleis in den Daten, kann die Anzeige unvollständig sein. Umstiegswarnungen sind Näherungen. Für wichtige Reisen die Angaben des Verkehrsunternehmens prüfen.

**Wie stoppe ich Abrufe?** In den zentralen Einstellungen **Live-Abrufe pausieren** wählen. Die Pause gilt für alle Geräte und übersteht einen Neustart. **Live-Abrufe fortsetzen** hebt sie auf. Bereits laufende Anfragen und externe Browserinhalte sind davon ausgenommen.

**Karte unbekannt oder Zugriff fehlt?** Prüfen, ob die Integration geladen ist und ob noch eine alte manuelle Ressource eingetragen ist. Browser neu laden und Dashboard-Sichtbarkeit sowie Planerrolle getrennt kontrollieren.

## Diagnose

Unter **Einstellungen → Diagnose** können Planer- und HA-Administratoren die Vorfälle nach Quelle und Status (offen oder behoben) filtern. Der Planer behält bis zu 5.000 Vorfälle für 30 Tage ab dem letzten Auftreten. Er fasst Wiederholungen zusammen. Bei fehlgeschlagenen Abrufen zeigt er die Dauer des letzten Versuchs in Millisekunden und, soweit vorhanden, den HTTP-Status. Bei einer Zeitüberschreitung kann der Status fehlen.

Pro Seite erscheinen 50 Vorfälle, die jüngsten zuerst. **Treffer exportieren** speichert alle gefilterten Vorfälle als JSON, auch die auf weiteren Seiten. Für einen vollständigen Export beide Filter auf „Alle“ stellen. Den Export vor dem Teilen prüfen.

## Update und Entfernung

Beim Update den bestehenden HA-Eintrag und die Dashboards behalten. **Die Integration nicht entfernen.** Strecken, Favoriten, Monitor, IRIS, Live-Pause, Kontakt und Rechte bleiben lokal erhalten. Bei einer Neuinstallation oder einem Update von einer Version ohne eigenen Schalter ist bahn.jetzt zunächst ausgeschaltet. Zugpositionen lassen sich unter **Einstellungen → bahn.jetzt aktivieren** einschalten. Spätere Updates behalten die Auswahl.

**Einmalig beim Wechsel von 0.2.5 oder älter**

1. Sicherung prüfen, Live-Abrufe pausieren und die bisherige Ressourcen-URL für den Rückweg notieren. Die alte Datei `www/oepv-planer-card.js` zunächst behalten.
2. Den kompletten Integrationsordner wie in [Installation](#installation), Schritt 1, aktualisieren. Für die Übernahme in HACS ist auch bei einer vorhandenen manuellen Installation ein einmaliger Download erforderlich. Den vorhandenen HA-Eintrag behalten und die Einrichtung nicht wiederholen.
3. Unter **Einstellungen → Dashboards → Menü → Ressourcen** nur den alten Eintrag `/local/oepv-planer-card.js` einschließlich eines etwaigen Versionsparameters entfernen. Bei YAML-Verwaltung den vollständigen Ressourceneintrag mit `url` und `type` entfernen. Keine Karteneinträge im Dashboard löschen.
4. Konfiguration prüfen, Core neu starten, alle offenen HA-Seiten neu laden und Karten, Einstellungen und Berechtigungen prüfen. Erst danach kann die alte separate Datei entfallen.

**Spätere Updates** erfolgen nach einer Sicherung über **Einstellungen → Updates** bei HACS-Verwaltung oder durch Austausch des Integrationsordners. Konfiguration prüfen, Core neu starten und Browser neu laden. Die Karten-URL folgt der Version automatisch.

**Versionsauswahl in HACS** · Bei GitHub-Releases die gewünschte Release-Version auswählen. Ohne Releases kann HACS dem Standardzweig folgen. Dann können auch reine Dokumentationsänderungen als Update erscheinen. Ein Git-Tag allein erzeugt kein GitHub-Release. Bei einer Warnung über mehrfach geladene Karten die alten Ressourcen prüfen und alle Browser-Tabs neu laden.

**Rückweg** Bei Bedarf den vorherigen Integrationsordner und bei Versionen bis 0.2.5 auch die separate Kartendatei samt notierter Ressource wiederherstellen. Core neu starten und Browser neu laden. Bei inkompatiblen Daten die passende Sicherung verwenden.

Für den Rückbau zuerst die Karten entfernen. Die Integration über HA entfernen, solange ihr Python-Code noch vorhanden ist. **Dabei werden Einstellungen, Statistik und Diagnose gelöscht.** Danach nur die zugehörigen Dateien entfernen und Core neu starten. Keine direkten Änderungen in `.storage` vornehmen.

## Lizenz

Der Projektcode steht unter der [European Union Public Licence 1.2](LICENSE) (SPDX `EUPL-1.2`). [Amtlicher deutscher Text](https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:32017D0863). Die Lizenz erlaubt auch kommerzielle Codenutzung und enthält Copyleft-Pflichten. Bei Weitergabe oder Bereitstellung geänderter Fassungen insbesondere Artikel 3 und 5 beachten.

Die Lizenz erteilt keine Rechte an fremden Diensten oder Fahrplandaten. **Für kommerzielle Anwendungen darf der hier konfigurierte öffentliche Transitous-Dienst nicht genutzt werden.** Die Software müsste dafür mit einer geeigneten eigenen oder anderweitig lizenzierten Datenversorgung betrieben werden. Abhängigkeiten behalten ihre jeweiligen Lizenzen.

Unabhängiges Projekt ohne offizielle Verbindung zu Home Assistant, der Deutschen Bahn oder den anderen genannten Anbietern.
