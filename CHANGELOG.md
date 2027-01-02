# Änderungen

## 0.3.1

- Fehlerhafte Antworten blockieren neue Abrufe nach einem Parserfehler oder falschem IRIS-Wurzelelement nicht mehr. Die Diagnose weist auf Wartefristen hin, die auf 24 Stunden begrenzt wurden.
- Die Bahnhofssuche unterstützt die Eingabetaste in beiden Ansichten und verwirft überholte Ergebnisse. Der Monitor weist auf den Schienenverkehrsfilter hin.
- Abfahrtsmonitor, Kompaktkarte und Verbindungsansicht berücksichtigen bei der Anzeige von Alter und Restzeit den Zeitversatz zum HA-Server.
- Die Browserkonsole warnt beim mehrfachen Laden der Karte. Der Link zu bahn.jetzt folgt der Einstellung. Die Statistik gibt Datumsangaben als Text aus.
- Beide READMEs enthalten die aktualisierten KI-Hinweise, den Haftungshinweis und die Schritte zur einmaligen HACS-Übernahme.
- Beim Wechsel von 0.2.5 [die Umstiegsanleitung beachten](README.de.md#update-und-entfernung). Der bestehende HA-Eintrag bleibt erhalten. Ab 0.3.0 ist kein manueller Wechsel der Kartenressource mehr nötig.

## 0.3.0

- Integration und Karten werden gemeinsam unter `custom_components/oepv_planer/` ausgeliefert. Die Integration registriert das JavaScript-Modul mit Versionsparameter beim Laden.
- **Einmaliger Wechsel** Den bisherigen HA-Eintrag und die Dashboards behalten. Den alten manuellen Ressourceneintrag gemäß [Anleitung](README.de.md#update-und-entfernung) entfernen. Speicherformat, Rollen und Kartenbezeichnungen bleiben erhalten.
- Metadaten für die lokale Einbindung als benutzerdefiniertes HACS-Repository ergänzt. Kein Eintrag im Standardkatalog beantragt.
- Beide READMEs erläutern die KI-Unterstützung bei Entwicklung und Review.

## 0.2.5

**Update von einer älteren Version** · Integration und Karte gemeinsam aktualisieren. Den bestehenden HA-Eintrag, die Dashboards und die gespeicherten Einstellungen beibehalten. Die bisherige Kartenressource auf `/local/oepv-planer-card.js?v=0.2.5` ändern. Bei der ersten Aktualisierung von einer Version ohne eigenen Schalter bleibt bahn.jetzt aus, bis es ausdrücklich aktiviert wird.

- Abfahrtsmonitor und Kompaktkarte unterscheiden geschätzte, prognostizierte und bestätigte Zeiten. Grünes +0 nur bei aktueller Zeitangabe und exakt gleicher Sollzeit. Unbekannte Gleise und entfallende Richtungshalte werden berücksichtigt.
- Die Zielkarte nutzt nur den Zielpunkt. Eigener Schalter für bahn.jetzt, zunächst aus. Die Anzeige berücksichtigt den Zeitversatz zum Server und erklärt fehlende Treffer.
- Im Einzelmonitor verwalten auch Planeradministratoren Einstellungen. HA-Administratoren können Freigaben inaktiver Konten entziehen. Beim Speichern werden verwaiste Freigaben entfernt. Lesende Konten können den Routencache nicht mehr per Aktualisieren umgehen. Andere Wunschzeiten können weiterhin neue Anfragen auslösen.
- Diagnose für 30 Tage und bis zu 5.000 Vorfälle mit HTTP-Status, Dauer des letzten fehlgeschlagenen Abrufs, Filtern für Quelle und Status sowie JSON-Export aller Treffer. Abfahrtsmonitor und Ortssuche melden jetzt ebenfalls Abruffehler.
- Unabhängiges Speichern von Statistik und Diagnose beim Entladen, monotone Wartefristen, Hinweise zu Wunschzeiten und Korrektur des IRIS-Dialogs.

## 0.2.4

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
