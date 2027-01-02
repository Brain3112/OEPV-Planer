# Entwicklung und Tests

[Deutsch](../README.de.md) · [English](../README.md) · [Datenquellen](Datenquellen.md)

## Vom Klick bis zur Anzeige

1. Home Assistant lädt `custom_components/oepv_planer/www/oepv-planer-card.js` als ES-Modul. Die Datei enthält alle Karten, den visuellen Editor der Kompaktkarte und die Styles. Es gibt keinen Build-Schritt für das Frontend.
2. Die Karte sendet über `hass.callWS` den Typ `oepv_planer/request`. In `custom_components/oepv_planer/__init__.py` prüft das Schema Form und Typen. `execute` ermittelt die Rolle aus dem authentifizierten HA-Konto. Die UI allein ist keine Zugriffskontrolle.
3. `service.py` lädt begrenzte Antworten über die HA-Sitzung. Maximal drei Anfragen laufen gleichzeitig. Bei HTTP 429 oder 503 wird pro Anbieter eine Wartezeit berücksichtigt. HTTP-Weiterleitungen bleiben aus, damit der Kontakt nur zum vorgesehenen Host gelangt.
4. `model.py` normalisiert Zeiten, Fahrten und Halte. Es berechnet Umstiege und ordnet optionale Daten zu. Alle internen Zeitpunkte sind Unix-Sekunden. Lokale Wunschzeiten in der doppelten oder fehlenden Stunde beim Zeitwechsel werden abgelehnt.
5. Die Karte zeichnet nur die jüngste passende Antwort. Timer aktualisieren Anzeige und Alter lokal. Für Verbindungen gilt die Fünf-Minuten-Grenze, für den Monitor zwei Minuten und für gemeldete Positionen 90 Sekunden.

## Interner WebSocket-Vertrag

| Operation | Zugriff | Bedeutung |
| --- | --- | --- |
| `load` | ab Anzeige | Rollengerecht gefilterte Einstellungen |
| `departures` | ab Anzeige | Gemeinsames Bahnhofstrio und zwei Gruppen |
| `route` | ab Anzeige | Gespeicherter Platz mit Revision. Alternativstart erst ab Bearbeiten |
| `search`, `save` | ab Bearbeiten | Suche bzw. gemeinsamer Entwurf mit Revision. Administrative Felder bleiben geschützt |
| `usage`, `log` | Planer- oder HA-Administrator | Aggregierte Abrufe und Vorfälle |
| `accounts`, `set_roles` | nur HA-Administrator | Konten und geänderte Rollen mit eigener Revision |

`config_flow.py` legt eine gemeinsame Instanz an. Eine neue Kontaktadresse darf Rollen nicht überschreiben. Einstellungen und Rollen werden unter derselben Sperre, aber mit getrennten Revisionsnummern geschrieben. Bei einem Konflikt neu laden und auf dem aktuellen Stand bearbeiten. Nach einer längeren Anfrage wird die Rolle vor Rückgabe erneut geprüft.

## Fachliche Entscheidungen

- **Umstieg** – Die Zeit zwischen tatsächlicher bzw. prognostizierter Ankunft und nächster Abfahrt muss für die Fußwege reichen. Ohne spezielle Mindestzeit gelten weniger als drei Minuten Rest als knapp. Das ist eine Heuristik. Durchgebundene Fahrten erzeugen keinen künstlichen Umstieg.
- **Ausfälle** – Gesperrte Abschnitte werden als Hinweis erhalten. Die Suche prüft weitere Kandidaten, bis zwei geeignete Reisen vorliegen oder die Antwort erschöpft ist. Fehlende Zusatzquellen dürfen die Grundauskunft nicht zerstören.
- **Zulauf** – Die Kombination aus Fahrtkennung, Haltestelle und Sollabfahrt muss genau einen Einstieg ergeben. Damit bleiben Schleifenfahrten unterscheidbar. Höchstens fünf vorherige Halte werden gezeigt. Die Projektion auf einen Abschnitt liefert einen Anteil von 0 bis 1, keine geografische Streckenlinie.
- **IRIS** – Wenn die Kategorie vom Liniennamen abweicht, müssen unter anderem Bahnhof, Zugnummer, Sollzeit, Linienkennung, Zwischenhalte bis zum Ausstieg und Ziel zusammenpassen. Für die verkürzte Zielangabe „Hauptbahnhof“ oder „Hbf“ ist zusätzlich mindestens ein passender Zwischenhalt erforderlich. Mehrdeutige Zuordnungen bleiben offen.
- **Cache** – Die monotone Uhr steuert Fristen, die Empfangszeit die Anzeige. Maximal 24 Rohantworten mit insgesamt 2 MiB werden aufbewahrt. Ein laufender Download kann mehrere Aufrufer bedienen. Das Abbrechen eines einzelnen Aufrufers soll den gemeinsamen Download nicht beenden. Im Fehlerfall behält ein altes Ergebnis seinen ursprünglichen Zeitstempel.

## Lokale Prüfung

Getestet mit Python 3.14 und Node.js 26. Die Tests simulieren Home Assistant und externe Antworten. Zum Installieren der Entwicklungsabhängigkeiten wird üblicherweise Internet benötigt. Die Tests selbst benötigen weder HA noch Zugangsdaten.

```sh
python -m venv .venv
# Linux / macOS
. .venv/bin/activate
# In PowerShell stattdessen .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
npm ci --ignore-scripts
python -m unittest discover -s tests
python -m ruff check --select E9,F,I .
node --check custom_components/oepv_planer/www/oepv-planer-card.js
npm test
python tests/bench.py
```

- `test_core.py` prüft unter anderem Zeitwechsel, Abfahrten, Umstiege, Positionsabgleich, XML und Cache.
- `test_bridge.py` simuliert HA-Speicher, Rollen, konkurrierende Änderungen, die Live-Pause und den Lebenszyklus der Kartenregistrierung.
- `test_distribution.py` prüft die Paketstruktur, Metadaten und Lizenzkopie ohne HACS-Zugriff.
- `card.cjs` lädt das tatsächliche Modul in jsdom und prüft unter anderem das Schema, die Navigation, den Editor und Berechtigungen.
- `bench.py` misst den XML-Pfad mit künstlichen Antworten. Die Zeiten sind keine Messung auf einem produktiven HA-System.

Für Updates denselben Integrationsnamen und dieselben Speicherkennungen beibehalten. Neue optionale Felder beim Laden ergänzen und bei Schreibzugriffen älterer Karten erhalten. Der Test test_upgrade_from_022_and_reload simuliert diesen Ablauf mit erfundenen Daten. Bei Änderungen am Speicherformat einen Test für die bisherige Version ergänzen. Keine echten HA-Daten als Testfälle übernehmen.

Die Diagnosetests prüfen Aufbewahrung, Zusammenfassung, HTTP-Fehler, Wartefristen, Zeitüberschreitungen und simulierte Abrufzeiten. Der Kartentest prüft die Filter und den seitenübergreifenden JSON-Export mit 5.000 Einträgen.

Die Regressionstests für 0.3.1 simulieren unter anderem ungültige Antworten mit HTTP 200, einen verspäteten Parser nach einer Aktualisierung, überlange Wartezeiten, abweichende Browseruhren und konkurrierende Bahnhofssuchen. Der Kartentest lädt das Modul zweimal und prüft Warnung und Registrierung.

Ein manueller Test sollte mit einem leeren Testdashboard und deaktivierten Live-Abrufen beginnen. Rollen mit eigens dafür vorgesehenen Konten prüfen. Erst nach Klärung der Anbieterbedingungen Fahrten abrufen. Am Ende Pause, Diagnose und Abrufstatistik kontrollieren.

## Änderungen und Releases

Die Version in `manifest.json`, `VERSION` in `service.py` und beiden READMEs zusammen ändern. User-Agent und Karten-URL verwenden dieselbe Konstante. Beim Start registriert `async_setup` nur die öffentliche JavaScript-Datei. Der einzelne Konfigurationseintrag fügt die URL nach erfolgreichem Laden hinzu und entfernt sie beim Entladen. Die URL gilt für das gesamte Frontend. Datenzugriffe bleiben an die serverseitige Rollenprüfung gebunden.

Für 0.3.1 ist ein reguläres GitHub-Release zum neuen Tag `v0.3.1` vorgesehen. HACS bezieht den Integrationsordner aus dem Quellstand. Für diesen Weg ist kein ZIP-Anhang erforderlich. Ohne Releases kann HACS Änderungen des Standardzweigs als Updates melden. Die manuelle Installations-ZIP hat zusätzlich übergeordnete Verzeichnisse und ist kein HACS-Release-Asset. Das Feld `issue_tracker` verweist auf den Supporthinweis. Eine lokale Strukturprüfung ersetzt keinen Test in HACS. Bei der ersten Umstellung auch ein zweites Browserfenster neu laden und auf doppelte Ressourcen prüfen.

ChatGPT Codex unterstützte Entwicklung und Tests. Google Gemini prüfte 0.2.4 und den Prüfstand von 0.3.0 statisch. Die Änderungen von 0.3.1 sind davon ausgenommen.

Bei einem Fork den Dokumentationslink und den Supportverweis im Manifest an das neue Repository anpassen. Die Lizenzkopie im Integrationsordner muss der Lizenz im Projektstamm entsprechen, damit sie auch bei Installation nur dieses Ordners enthalten ist. Den vollständigen Projektordner einschließlich `LICENSE` veröffentlichen. Das Installationspaket lässt sich zusätzlich mit `python tools/package.py` erzeugen.

Keine HA-Sicherungen, echten Suchergebnisse, privaten Kontakte, Benutzer-IDs oder Diagnoseexporte einchecken. Fehler mit künstlichen Daten reproduzieren. Sicherheitsrelevante Details vertraulich mit der Projektverwaltung klären.
