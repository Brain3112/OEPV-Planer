# Änderungen

## 0.2.4 · Veröffentlichungskandidat

- Keine vorbelegten Bahnhöfe bei neuen Installationen. Ohne Auswahl erfolgen keine Abfahrtsanfragen. Bestehende Einstellungen bleiben erhalten.
- Fiktive Beispiele in Vorschau und Tests. IRIS prüft bei abweichenden Kategorien die Angaben zur konkreten Fahrt ohne ortsgebundene Sonderregel.
- Aktualisierung erfordert die gemeinsame Installation von Integration und Karte.

## 0.2.3

- Dokumentation für Einrichtung, Rechte, Anbieter, Datenschutz und Entwicklung ergänzt. EUPL 1.2 mitgeliefert.
- Versionskennung für HTTP-Anfragen an die Integrationsversion angeglichen und mit einem Test abgesichert.
- Quellenlinks in der Kompaktkarte vom konfigurierbaren Ziel getrennt.
- Standardziel der Kompaktkarte auf `/oepv-planer/abfahrten` geändert. Bereits explizit konfigurierte Pfade bleiben erhalten. Karten ohne `ziel` bei abweichendem Dashboard-Pfad anpassen.
- Tests und Paketbau für ein eigenständiges Repository vorbereitet. Keine Änderung der Positionszuordnung.

## 0.2.2

- Gemeinsame Benutzerverwaltung mit serverseitigen Rollen und Schutz vor konkurrierenden Änderungen.

## 0.2.1

- Grafische Auswahl und Editor für die Kompaktkarte.

## 0.2.0

- Abfahrtsmonitor, Kompaktkarte, zentrale Einstellungen, Live-Pause, API-Statistik und ergänzende Positionsdaten.
