# Datenquellen und Datenschutz

[Deutsch](../README.de.md) · [English](../README.md)

## Was verlässt das Heimnetz?

Die Karten verwenden die angemeldete Home-Assistant-Verbindung. Der HA-Server sendet die folgenden HTTPS-Anfragen. Der jeweilige Dienst sieht die öffentliche IP-Adresse des anfragenden Anschlusses und die Programmkennung. Nur Transitous erhält die konfigurierte Kontaktadresse im User-Agent. Die Karte übermittelt keine HA-Zugangsdaten an die Fahrplandienste.

| Dienst und GET-Pfad | Übertragene Angaben | Reguläre Wiederverwendung im Arbeitsspeicher |
| --- | --- | --- |
| Transitous `v1/geocode` | Suchtext, ggf. genaue Adresse, Sprache | 10 Minuten |
| Transitous `v6/plan` | Start und Ziel als Kennung oder Koordinaten, Verkehrsprofil, ggf. Wunschzeit und Ankunftssuche | 40 Sekunden |
| Transitous `v6/trip` | Fahrtkennung, Sprache | 40 Sekunden |
| Transitous `v6/stoptimes` | Haltestellenkennung, Verkehrsmittel, ggf. Zeitfenster und Folgehalte-Option | Monitor 30 Sekunden, Ergänzung einer Verbindung 40 Sekunden |
| DB IRIS `station/{Name}` | Name des Einstiegsbahnhofs, sofern keine manuelle Zuordnung vorliegt | 24 Stunden |
| DB IRIS `plan/{EVA}/{JJMMTT}/{HH}` | Bahnhofsnummer, Datum und Stunde in Ortszeit | 1 Stunde |
| DB IRIS `fchg/{EVA}` | Bahnhofsnummer für Änderungen | 40 Sekunden |
| bahn.jetzt `journeys` | Allgemeiner Positionsabruf ohne Kontaktadresse, Fahrtkennung oder Streckenparameter | 60 Sekunden |

Diese Zeiten sind Fristen für die Wiederverwendung bereits geladener Antworten. Es gibt keinen periodischen Abruf nach Ablauf der Frist. Manuelles Aktualisieren kann einzelne Fristen umgehen. Gleichzeitige identische Abfragen teilen sich einen laufenden Download. Ein Neustart leert den Arbeitsspeicher.

### Fehler und Zeitangaben

Unlesbare Antworten und unerwartete IRIS-Wurzelelemente werden beim Auswerten aus dem Antwortcache entfernt. Erst ein neuer Aufruf fordert die Daten erneut an. Nach HTTP 429 oder 503 berücksichtigt der Planer `Retry-After` pro Anbieter für mindestens fünf Sekunden und höchstens 24 Stunden. Ohne auswertbaren Wert gelten 60 Sekunden. Eine Kürzung auf 24 Stunden erscheint in der Diagnose. Bei einer längeren Vorgabe die Live-Abrufe bis zur Klärung pausieren. Die Frist liegt im Arbeitsspeicher. Ihr Ablauf startet keinen Abruf.

Die Karten gleichen die Browseruhr beim Empfang von Verbindungen und Abfahrten mit der HA-Serverzeit ab. Der Empfangszeitpunkt der ursprünglichen Fahrplandaten bleibt bei Cache-Treffern erhalten. Die Anzeige hängt damit von der Serveruhr und der Übertragungsdauer ab.

### Transitous

Basisadresse `https://api.transitous.org/api/`. Der Planer braucht dafür keinen API-Schlüssel. Der User-Agent enthält Programmname, Version und eine erreichbare E-Mail-Adresse. Eine Funktionsadresse vermeidet die Übermittlung einer persönlichen Adresse.

Die [API-Regeln](https://transitous.org/api/) und die [FAQ](https://transitous.org/usage-faq/) verlangen für den regulären Betrieb öffentlich zugänglichen Quellcode der gesamten Anwendung unter einer anerkannten Open-Source-Lizenz. Leichte Prototypentests sind vorab vorgesehen. Ein lokales ZIP allein erfüllt die Veröffentlichungsvorgabe nicht. **Keine kommerzielle Nutzung der öffentlichen API.** Automatisierte Anfragen, viele Nutzer oder hohe Last vorher abstimmen. Die genannte Größenordnung von etwa 720 aufwendigen Anfragen in 24 Stunden ist ein Anlass zur Abstimmung, kein zugesichertes Kontingent. Eine sichtbare Karte kann beim Öffnen, bei Tab-Rückkehr oder erneutem Einblenden Anfragen auslösen.

[Datenlieferanten und Bedingungen](https://transitous.org/sources/) · [OpenStreetMap-Urheberhinweise](https://www.openstreetmap.org/copyright). Abdeckung, Prognosen und Gleisangaben hängen von den gelieferten Daten ab.

### DB IRIS

Basisadresse `https://iris.noncd.db.de/iris-tts/timetable/`. Der direkte XML-Zugang ist standardmäßig aus. Es wird kein DB-Marketplace-Schlüssel verwendet. Bedingungen und Limits eines [DB-API-Marketplace](https://developers.deutschebahn.com/)-Vertrags lassen sich nicht pauschal auf diesen Direktzugang übertragen. Eine verbindliche Nutzungserlaubnis für diesen Weg ist ungeklärt. Vor Aktivierung selbst klären.

Die automatische Zuordnung akzeptiert eindeutige Treffer. Unter **IRIS-Bahnhöfe** können einzelne Bahnhöfe mit siebenstelliger EVA-Nummer hinterlegt werden. Eine manuelle Zuordnung erspart dort die Namenssuche. Sollplan und Änderungen werden weiterhin angefragt. IRIS ergänzt Gründe und Ausfallhinweise, keine fehlenden Gleise.

### bahn.jetzt

`https://bahn.jetzt/api/journeys` liefert eine Momentaufnahme. Dies ist eine Abhängigkeit von einer öffentlichen Webanwendung ohne hier bestätigte Schnittstellengarantie oder verbindliche Abrufgrenze. Vor breiter Nutzung die Bedingungen bei [bahn.jetzt](https://bahn.jetzt/) klären. Der Positionsabruf ist unabhängig von IRIS. Der Schalter ist bei der Ersteinrichtung und beim Wechsel von einer Version ohne Schalter aus. Nur nach Aktivierung werden bei passenden Fahrten Positionen angefordert. Die globale Pause stoppt neue Abrufe.

Eine Fahrt muss innerhalb der nächsten 45 Minuten am Einstieg abfahren und Zulaufhalte besitzen. Zusätzlich muss der Zug seine Fahrt laut Daten spätestens in zwei Minuten beginnen. Fahrtag, Zugnummer, Start- und Endbahnhof müssen eindeutig passen. Für das Schema prüft der Planer den gemeldeten Punkt gegen Halte und gerade Verbindungslinien im Zulauf. Kurvige Strecken und mehrdeutige Zuordnungen können dazu führen, dass kein Symbol erscheint. Die Abrufzeit ist bekannt, der Messzeitpunkt kann fehlen. Eine Fahrplanschätzung ist gesondert gekennzeichnet.

### Browser und externe Links

Erst die geöffnete Zielkarte lädt eine Einbettung von `www.openstreetmap.org/export/embed.html` mit Zielkoordinaten und einem festen Abstand von 0,005 Grad in jede Richtung. Einstieg, Zulauf und Zwischenhalte bestimmen den Ausschnitt nicht mit. Ohne gültigen Zielpunkt bleibt die Einbettung aus. Der Browser kontaktiert dafür externe Server direkt. Ein Klick auf eine externe Zieladresse der Kompaktkarte öffnet die gewählte Seite. Die Live-Pause sperrt ausgehende Fahrplananfragen des Backends. Sie ist keine Netzwerksperre für Browser, externe Links oder bereits gestartete Übertragungen.

## Was wird lokal gespeichert?

- Im HA-Konfigurationseintrag liegen die Kontaktadresse und Rollen anhand der HA-Benutzerkennungen. Alte Benutzerfreigaben bleiben bis zur ersten Rollenänderung als Bearbeitungsrechte erhalten.
- `oepv_planer.settings` enthält die gemeinsamen Strecken, Favoriten, Monitorbahnhöfe, IRIS-Einstellungen, den Schalter für bahn.jetzt, Pause und Revision. Backups können diese Informationen enthalten.
- `oepv_planer.incidents` gruppiert Vorfälle nach Platz oder Funktion, Quelle, Schritt, Fehlerart und HTTP-Status. Beim Start, beim Öffnen der Diagnose und im Betrieb bei neuen Meldungen bereinigt der Planer die Liste. Höchstens 5.000 Vorfälle bleiben erhalten. Die Frist von 30 Tagen zählt ab dem letzten Auftreten. Die physische Löschung aus der lokalen Datei erfolgt beim nächsten Speichern. Ohne Aktivität gibt es keinen eigenen Löschzeitgeber.
- Bei Fehlern im Download steht in „Letzter Abruf“ die Dauer bis zum Abbruch oder Ende der Übertragung. Bei einer nicht lesbaren Antwort kann auch HTTP 200 erscheinen. Wartezeit vor dem Abruf und anschließende Verarbeitung zählen nicht mit. Bei Wiederholungen bleiben Anzahl und letzte Dauer erhalten. Lokal blockierte Wiederholungen während einer Wartefrist erzeugen keine neue HTTP-Messung.
- Alte Einträge und rein fachliche Hinweise wie fehlende Echtzeitdaten enthalten keine nachträglich geschätzten Werte. Der Diagnoseexport enthält die ausgewählten Vorfälle einschließlich Zeitangaben, jedoch keine Suchtexte, Anfragen, Kontaktadressen oder Antwortinhalte. Vor dem Teilen prüfen.
- `oepv_planer.usage` zählt ausgehende Versuche je Tag und Endpunkt, einschließlich fehlgeschlagener HTTP-Antworten. Cachetreffer erhöhen den Zähler nicht. Der Monitor und die ergänzende Tafel nutzen denselben Zähler. Eine Verbindung kann mehrere Abrufe auslösen. Es werden keine Suchtexte in der Statistik gespeichert.
- Die acht Zeiträume sind aktueller und voriger Tag, Woche ab Montag, Monat und Jahr in Europe/Berlin. Die Zählung beginnt mit der Einrichtung der Statistik. Frühere Zeiträume können fehlen oder unvollständig sein. Beim ersten Zählen eines neuen Tages werden Tage vor dem Vorjahr entfernt.
- Im Browser bleibt die Layoutwahl unter `oepv_planer.layout` erhalten. Vorherige Ergebnisse können auf einem geöffneten Gerät sichtbar bleiben. Bei geteilten Geräten nach einem Rollenwechsel neu laden.

Die Laufzeitdateien enthalten keine persönlichen Benutzerfreigaben. Der Monitor beginnt ohne Bahnhofsvorgaben. Die Vorschau im Karteneditor verwendet erfundene Namen. Gespeicherte Bahnhöfe bleiben bei einem Update erhalten.
