# OEPV-Planer für Home Assistant

[English](README.md) · **Deutsch**

> **Privates Projekt · Kein Support**
>
> Dies ist ein privates Projekt, dessen Quellcode zur Erfüllung der Veröffentlichungs- und Lizenzbedingungen öffentlich zugänglich gemacht wird. Es wird kein Support angeboten. Fehlermeldungen, Verbesserungsvorschläge und externe Beiträge werden nicht entgegengenommen.

**Wann fährt der nächste Zug, und reicht die Zeit zum Umsteigen?** Der OEPV-Planer zeigt Abfahrten in zwei Richtungen, vergleicht Verbindungen und stellt die Halte vor dem Einstieg als Schema dar. Die eigene Home-Assistant-Integration fragt die Fahrplandienste ab. Das Dashboard benötigt nur ein JavaScript-Modul.

**Stand 0.2.4 · Testversion · manuelle Installation** · [Lizenz EUPL 1.2](LICENSE) · [Datenquellen und Datenschutz](docs/Datenquellen.md) · [Entwicklung und Tests](docs/Entwicklung.md)

## Was zeigt das Dashboard?

| Ansicht | Inhalt |
| --- | --- |
| Abfahrten | Bis zu fünf Abfahrten je Richtung, mit Plandaten, Prognose, Ausfällen und Gleis, soweit verfügbar. |
| Verbindungen | Vier gemeinsame Streckenplätze. Je Suche bis zu zwei Reisevorschläge mit Fußwegen, Umstiegen und Hinweisen. |
| Einstellungen | Abfahrtsbahnhof und Richtungen, Freigaben, Favoriten, IRIS, Live-Pause, Diagnose und Abrufstatistik. |
| Kompaktkarte | Beide Richtungen auf einem anderen Dashboard. Ein Klick öffnet den gewählten HA-Pfad oder eine HTTPS-Adresse. |

Bei einer Neuinstallation sind der Monitor und alle vier Streckenplätze leer. Unter **Einstellungen → Abfahrtsmonitor** zuerst den Abfahrtsbahnhof und dann zwei unterschiedliche Richtungsbahnhöfe auswählen. Alle drei Bahnhöfe müssen verschieden sein. Mit **Speichern** übernehmen und **Abfahrten** öffnen. Ein Zug erscheint unter dem ersten passenden Folgehalt, auch wenn er darüber hinaus weiterfährt. Bei einem Update bleiben gespeicherte Bahnhöfe erhalten.

## Vor dem ersten Aufruf

- Verwaltung über die HA-Oberfläche, Zugriff auf das Verzeichnis mit `configuration.yaml` und ein Administratorkonto sind erforderlich. Die Einrichtung der Integration gibt es auf Deutsch und Englisch. Die Karten sind deutschsprachig. Zeitangaben beziehen sich auf Europe/Berlin.
- Die frühere Version 0.2.2 wurde mit Home Assistant Core 2026.12.4 erprobt. 0.2.4 wurde lokal mit simulierten Diensten geprüft. Eine Mindestversion ist nicht bestimmt. Es gibt keine HACS-Installation in diesem Paket.
- **Ein leerer Monitor ruft keine Fahrplandaten ab.** Bereits die Bahnhofssuche sendet den Suchbegriff an Transitous und erfordert aktive Live-Abrufe. Nach der Einrichtung können das Öffnen des Monitors, das Einblenden der Kompaktkarte und das Aufrufen gespeicherter Verbindungen externe Anfragen auslösen. Für einen Test ohne externe Abrufe keine Suche starten. Bei vorhandenen Einstellungen zuerst die Live-Abrufe über die Einstellungskarte pausieren.
- Den öffentlichen Transitous-Dienst nur im Rahmen der [Nutzungsregeln](https://transitous.org/api/) verwenden. **Kommerzielle Nutzung dieses Dienstes ist untersagt.** Automatisierte Abrufe vorab mit Transitous abstimmen. Das gilt es insbesondere bei dauerhaft angezeigten Dashboards und automatischem Wiederöffnen zu klären. Hinweise zu IRIS und bahn.jetzt vor der Verwendung lesen.

## Installation

1. Erfolgreiches HA-Backup und vorhandene Dateien prüfen. Aus dem entpackten Projekt nur den Ordner `custom_components/oepv_planer/` und die Datei `www/oepv-planer-card.js` in die gleichnamigen Pfade unter dem HA-Konfigurationsverzeichnis kopieren. Gemeinsame Ordner erhalten. Keine privaten Daten unter `www` ablegen.
2. HA-Konfiguration prüfen. Bei erfolgreicher Prüfung Home Assistant Core neu starten. HA verwaltet die im Manifest genannte Bibliothek `defusedxml` selbst.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → OEPV-Planer**. Eine erreichbare Kontakt-E-Mail eintragen. Sie wird bei jeder Transitous-Anfrage im HTTP-Header übermittelt. Änderungen sind über **Neu konfigurieren** möglich.
4. Über **Einstellungen → Dashboards → Menü → Ressourcen** einmalig `/local/oepv-planer-card.js?v=0.2.4` als **JavaScript-Modul** registrieren. Falls nötig den erweiterten Modus im Profil aktivieren. Browser neu laden.
5. Ein leeres Dashboard mit URL-Pfad `oepv-planer` erstellen. Im Rohkonfigurationseditor des **neuen** Dashboards den Inhalt von [examples/dashboard.yaml](examples/dashboard.yaml) einfügen. Bestehende Dashboards dabei nicht überschreiben. Die erste Ansicht ist der Abfahrtsmonitor. Die Option `zentral: true` blendet doppelte Einstellungsbuttons aus.

Für die reine Einstellungsansicht genügt eine manuelle Karte:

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
| Administrator | Zusätzlich Monitor, Pause, IRIS, Statistik und Diagnose verwalten. |
| HA-Administrator | Alle Funktionen einschließlich Rollenvergabe. Fest zugeordnet. |

**Die Strecken sind gemeinsam.** Keine privaten Ziele speichern, die andere berechtigte Personen nicht sehen sollen. Entzogene Rechte greifen für weitere Abfragen. Bereits angezeigte Inhalte können bis zum Neuladen sichtbar bleiben.

## Schnittstellen im Überblick

| Quelle | Aufgabe | Wann? |
| --- | --- | --- |
| [Transitous / MOTIS](https://transitous.org/api/) | Ortssuche, Verbindungen, Zuglauf und Abfahrten | Bei Suche, Anzeige oder Aktualisierung |
| [DB IRIS](https://iris.noncd.db.de/) | Ergänzende Störungsgründe und Ausfälle | Optional, standardmäßig aus. Nutzungsbedingungen des Direktzugangs offen |
| [bahn.jetzt](https://bahn.jetzt/) | Positionsdaten für den Zulauf | Automatisch bei geeigneten Fahrten, keine eigene Ein/Aus-Option |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Zielpunkt auf der eingebetteten Karte | Beim Öffnen der Kartenansicht im Browser |

Transitous erhält die Kontaktadresse und je nach Anfrage Suchtexte, Haltestellenkennungen, Koordinaten oder Reisezeiten. Bei aktiviertem IRIS kann der Planer Bahnhofsnamen, Bahnhofsnummern und Zeitfenster an die Deutsche Bahn senden. Von bahn.jetzt ruft er eine allgemeine Momentaufnahme ohne Kontaktadresse oder Strecke ab. Beim Öffnen der Karte sendet der Browser Kartenausschnitt und Zielkoordinaten direkt an OpenStreetMap.

[Welche Daten werden übertragen? Wie lange bleiben Ergebnisse gültig?](docs/Datenquellen.md) · [Transitous-Quellen](https://transitous.org/sources/) · © [OpenStreetMap-Mitwirkende](https://www.openstreetmap.org/copyright)

## Häufige Fragen

**Warum fehlt die Zugposition?** Der Planer braucht eine eindeutige Fahrt und einen plausiblen Punkt vor dem Einstieg. Der Abruf muss weniger als 90 Sekunden zurückliegen. Eine Angabe von bahn.jetzt ist keine garantierte GPS-Messung. Die Anzahl der Abrufe belegt keine erfolgreiche Zuordnung. Die OpenStreetMap-Ansicht zeigt nur das Ziel.

**Warum fehlen Abfahrten oder Gleise?** Der Monitor wertet bis zu 36 angeforderte Schienenabfahrten aus. Fehlt der gewählte Folgehalt oder das Gleis in den Daten, kann die Anzeige unvollständig sein. Umstiegswarnungen sind Näherungen. Für wichtige Reisen die Angaben des Verkehrsunternehmens prüfen.

**Wie stoppe ich Abrufe?** In den zentralen Einstellungen **Live-Abrufe pausieren** wählen. Die Pause gilt für alle Geräte und übersteht einen Neustart. **Live-Abrufe fortsetzen** hebt sie auf. Bereits laufende Anfragen und externe Browserinhalte sind davon ausgenommen.

**Karte unbekannt oder Zugriff fehlt?** Ressourcentyp, Pfad, Versionsparameter und geladene Integration prüfen. Browser neu laden und Dashboard-Sichtbarkeit sowie Planerrolle getrennt kontrollieren.

## Update und Entfernung

Bei einem Update zuerst sichern. Integration und Karte zusammen ersetzen, Konfiguration prüfen, Core neu starten und die vorhandene Ressourcen-URL auf die neue Version ändern. Bei Problemen die vorherige Dateiversion mit passender Ressource wiederherstellen. Bei inkompatiblen gespeicherten Daten das passende Backup verwenden.

Für den Rückbau zuerst die Karten und die Ressource entfernen. Die Integration über HA entfernen, solange ihr Python-Code noch vorhanden ist. **Dabei werden Einstellungen, Statistik und Diagnose gelöscht.** Danach nur die zugehörigen Dateien entfernen und Core neu starten. Keine direkten Änderungen in `.storage` vornehmen.

## Lizenz

Der Projektcode steht unter der [European Union Public Licence 1.2](LICENSE) (SPDX `EUPL-1.2`). [Amtlicher deutscher Text](https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:32017D0863). Die Lizenz erlaubt auch kommerzielle Codenutzung und enthält Copyleft-Pflichten. Bei Weitergabe oder Bereitstellung geänderter Fassungen insbesondere Artikel 3 und 5 beachten.

Die Lizenz erteilt keine Rechte an fremden Diensten oder Fahrplandaten. **Für kommerzielle Anwendungen darf der hier konfigurierte öffentliche Transitous-Dienst nicht genutzt werden.** Die Software müsste dafür mit einer geeigneten eigenen oder anderweitig lizenzierten Datenversorgung betrieben werden. Abhängigkeiten behalten ihre jeweiligen Lizenzen.

Unabhängiges Projekt ohne offizielle Verbindung zu Home Assistant, der Deutschen Bahn oder den anderen genannten Anbietern.
