# DODENA Home Inventory

![DODENA](assets/dodena-smart-home.svg)

Lokale Bestandsverwaltung für Home Assistant mit MariaDB. **Alpha v0.1.10**, Schema 10.

## Funktionen

- Artikelstammdaten, hierarchische Kategorien, Lagerorte und HA-Bereiche/Etagen
- Bestandsbuchungen und automatische Nachbestellplanung mit Verpackungsgrößen und offenen Bestellmengen
- Amazon-Warenkorblink, Kaufland über separaten Firefox-Connector (0.2.0), E-Mail-Händler mit Abhol- und Lieferoptionen
- Bestellungen, Scanner, Statistiken und Automatisierung sind noch nicht vollständig implementiert.

## Installation

Voraussetzungen: Home Assistant ab 2026.11 (vorgesehene Mindestversion, nicht auf allen Versionen getestet), MariaDB, eigener Datenbankbenutzer mit Rechten ausschließlich auf `dodena_home_inventory`. Der vorhandene Recorder-Treiber (MySQLdb oder PyMySQL) und SQLAlchemy werden verwendet.

1. MariaDB sichern. Bei Nutzung des MariaDB-Apps die bestehende Konfiguration um die Datenbank `dodena_home_inventory`, einen eigenen Benutzer und entsprechende Rechte ergänzen. Recorder-Einstellungen unverändert lassen.
2. In Marketplace das benutzerdefinierte Repository `https://github.com/grchb-82/dodena_home_inventory` als Integration hinzufügen, sobald es veröffentlicht ist. Alternativ `custom_components/dodena_home_inventory` nach `/config/custom_components/` kopieren.
3. Home Assistant neu starten; unter Geräte & Dienste DODENA Home Inventory hinzufügen. Host (typisch `core-mariadb`), Port 3306, Benutzer und Passwort eingeben.
4. Home Inventory in der Seitenleiste öffnen (Administrator).

Beim Upgrade von v0.1.9 auf v0.1.10 bleibt Schema 10 unverändert. Von v0.1.8 oder älteren Versionen werden die bisherigen Migrationen automatisch ausgeführt. MariaDB-DDL kann implizit committen; Backup vor dem Upgrade erforderlich. Kein Downgrade auf ältere Versionen nach Migration ohne Backup-Restore. Die historische Versionsfolge ist nicht monoton (0.1.66 > 0.1.8); falls Marketplace kein Update anbietet, manuell installieren.

## Kategorien

Kategorien anlegen, bearbeiten, verschieben und unbenutzte Blattkategorien löschen. Optional Beschreibung und MDI-Icon (`mdi:folder-outline`). Namen je Elternebene eindeutig (neue Änderungen), gleichnamige Kategorien in unterschiedlichen Zweigen erlaubt. Artikel im Artikelstamm zuordnen. Artikel- und Einkaufsfilter berücksichtigen Unterkategorien. Historische Artikelzuordnungen bleiben erhalten; auch archivierte Artikel blockieren das Löschen.

## Erweiterte Bestandsverwaltung

- Artikel aufklappen, Bestandspositionen je Lagerort, Charge und MHD anzeigen. Kategorie- und Lagerortfilter berücksichtigen Unterbereiche; der Artikelgesamtbestand bleibt lagerortübergreifend.
- Wareneingang an gewählten Lagerort; Verbrauch, Entsorgung, Umbuchung, Inventur und Korrektur je Bestandsposition. Bei MHD-/Chargenartikeln werden die aktivierten Pflichtfelder beim Zugang geprüft. Bei bestehenden Altbeständen ohne MHD/Charge werden keine Daten erfunden.
- FEFO: Bestandspositionen nach frühestem MHD sortiert, früheste verfügbare datierte Position im gefilterten Bereich markiert. Verbrauch bleibt manuell auswählbar.
- Umbuchungen und Stornos als gemeinsame Transaktion, Schutz vor negativen Beständen, Mengen in DECIMAL(14,3); Stück ganzzahlig. Inventur vergleicht den erwarteten mit dem aktuellen Bestand.
- Letzte 200 Bewegungen mit Benutzer-ID, Bemerkung und Gegenbuchung für neue Buchungen. Alte Bewegungen bleiben erhalten, haben aber keine neuen Auditfelder und können nicht automatisch storniert werden.
- Optionale Mindest-/Sollvorgaben pro Lagerbereich speichern. Die Nachbestellplanung berücksichtigt diese Vorgaben (siehe unten).
- Inventur derzeit als Einzelbuchung je Bestandsposition; keine persistenten Sammelinventuren oder Inventurabschlüsse. Keine automatische FEFO-Verteilung über mehrere Chargen. Vollständige Bewegungsfilter und Paginierung folgen.

## Automatische Nachbestellplanung (v0.1.10)

- In der Übersicht, im HA-Sensor Nachbestellbedarf und im Einkaufsfilter wird dieselbe Bedarfsberechnung genutzt. Aktualisieren lädt den Bedarf neu; die Planung ist keine verbindliche Reservierung.
- Ohne Lagerbereichsvorgaben gilt die globale Artikelvorgabe: Istbestand plus offene Bestellmenge wird mit dem Mindestbestand verglichen. Bei Erreichen oder Unterschreiten wird die Differenz zum Sollbestand vorgeschlagen (mindestens null).
- Sobald mindestens eine individuelle Lagerbereichsvorgabe existiert, ersetzt diese Menge von Vorgaben die globale Vorgabe für den Artikel. Bereiche ohne individuelle Vorgabe außerhalb dieser Teilbäume erzeugen keinen zusätzlichen globalen Bedarf. Bestände unterhalb eines Bereichs zählen mit; bei verschachtelten Vorgaben wird der zusätzliche Bedarf tieferer Ebenen zuerst ermittelt und bei den Eltern berücksichtigt, um Doppelmengen zu vermeiden.
- Bei Bestellungen mit Status `ordered`, `shipped` oder `partially_received` zählt nur die noch nicht erhaltene Menge. Entwürfe, stornierte und erhaltene Bestellungen zählen nicht. Schema 10 kennt noch keinen Ziellagerort an Bestellpositionen: Bei lokalen Vorgaben und offenen Bestellmengen wird der rechnerische Bruttobedarf angezeigt, aber die automatische Übernahme gesperrt. Die eigentliche Bestellverwaltung (inklusive Erfassung der offenen Mengen) folgt in v0.1.11.
- Im Einkauf über **Nachbestellvorschläge** die Bezugsquelle auswählen und **Auswahl übernehmen**. Mengen werden auf ganze Packungen aufgerundet. Bei mehreren vollständig bepreisten Angeboten wird der geringste hinterlegte Warenwert (ohne Versand) vorbelegt; bei einer einzigen gültigen Quelle ebenfalls. Bei mehreren Quellen mit unbekannten Preisen bleibt die Wahl offen. Die Auswahl lässt sich pro Artikel abwählen oder ändern.
- Bestehende Einkaufspositionen werden nicht überschrieben; Artikel, die bereits in der Einkaufsliste stehen, werden nicht nochmals automatisch hinzugefügt. Bedarf und gewählte Angebote werden vor Übernahme erneut geprüft; Änderungen erfordern eine neue Prüfung. Die Einkaufsliste bleibt wie bisher auf die aktuelle Frontend-Sitzung beschränkt.
- Mehrere Lagerbereiche desselben Artikels werden zu einer Einkaufsmenge zusammengefasst. Die Auswahl der Lieferadresse und die anschließende Verteilung auf die Lagerorte bleiben manuell; E-Mail-Entwürfe verwenden die bisherigen Liefer-/Abholregeln. Insbesondere bei mehreren Gebäuden vor dem Kauf prüfen. Die Planung zählt den physischen Bestand einschließlich vorhandener abgelaufener Ware; diese ggf. vor der Planung entsorgen bzw. ausbuchen.
- Keine Bestellung wird automatisch ausgelöst, keine Ware reserviert, keine Bestellbestätigung oder offene Bestellmenge automatisch erzeugt. Wiederholte Warenkorbvorbereitung kann wie bisher zusätzliche Artikel beim Händler erzeugen. Das bestehende Limit von 99 Packungen je Angebot wird bei Vorschlägen berücksichtigt; nicht automatisch übernehmbare Mengen werden angezeigt.
- Keine neue Datenbanktabelle, keine zusätzlichen Abhängigkeiten und keine neue Migration.

## Beschaffung und Datenschutz

Kein automatischer Kauf oder E-Mail-Versand. Amazon verwendet einen experimentellen Warenkorblink. Kaufland benötigt den separat installierten und freigegebenen Firefox-Connector; interne Schnittstellen können sich ändern. Der Connector ist nicht Bestandteil dieses Repositorys. Preise und Mengen vor dem Kauf prüfen. E-Mail-Entwürfe öffnen den lokalen Mailclient. Zugangsdaten bleiben im HA-Konfigurationseintrag; Backups schützen. Keine HAR-Dateien, Zugangsdaten oder privaten Adressen in GitHub hochladen.

## Tests / Entwicklungsstatus

`python -m unittest discover -s tests -v` (SQLAlchemy erforderlich), `node tests/test_frontend.mjs`. Optional: `python tests/browser_smoke.py` (Playwright und Chromium; simulierte HA-WebSocket-Antworten). SQLite-CRUD-Tests ersetzen weder einen echten MariaDB-Migrationstest noch einen HA-Laufzeittest. GitHub Actions führt lokale Quellcodeprüfungen aus. Live-Shop-Tests und Marketplace-Freigabe stehen aus.

Fehlerberichte: https://github.com/grchb-82/dodena_home_inventory/issues

Lizenz: [MIT](LICENSE) für den Quellcode und die Dokumentation. DODENA-Logo und Wortmarke (einschließlich Branding-Dateien) sind ausgenommen; es werden keine Markenrechte eingeräumt.
