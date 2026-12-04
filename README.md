# DODENA Home Inventory

![Home Inventory](assets/home-inventory.png)

Lokale Bestandsverwaltung für Home Assistant mit MariaDB. **Alpha v0.1.13**, Schema 12.

## Funktionen

- Artikelstammdaten, hierarchische Kategorien, Lagerorte und HA-Bereiche/Etagen
- Bestandsbuchungen und automatische Nachbestellplanung mit Verpackungsgrößen und offenen Bestellmengen
- Amazon-Warenkorblink, Kaufland über separaten Firefox-Connector (0.2.0), E-Mail-Händler mit Abhol- und Lieferoptionen
- Bestellverwaltung mit Teillieferungen und native HA-Aktionen für Bestandsbuchungen
- Grafische Bestandsregeln mit HA-Zustandswechseln
- Barcode-, QR- und NFC-Kennungen mit bestätigten Bestandsbuchungen
- Dezimalmengen für sämtliche Einheiten und Datenbankschutz vor Initialisierung/Migration
- Statistiken folgen.

## Installation

Voraussetzungen: Home Assistant ab 2026.11 (vorgesehene Mindestversion, nicht auf allen Versionen getestet), MariaDB, eigener Datenbankbenutzer mit Rechten ausschließlich auf `dodena_home_inventory`. Der vorhandene Recorder-Treiber (MySQLdb oder PyMySQL) und SQLAlchemy werden verwendet.

1. MariaDB sichern. Bei Nutzung des MariaDB-Apps die bestehende Konfiguration um die Datenbank `dodena_home_inventory`, einen eigenen Benutzer und entsprechende Rechte ergänzen. Recorder-Einstellungen unverändert lassen.
2. In Marketplace das benutzerdefinierte Repository `https://github.com/grchb-82/dodena_home_inventory` als Integration hinzufügen, sobald es veröffentlicht ist. Alternativ `custom_components/dodena_home_inventory` nach `/config/custom_components/` kopieren.
3. Home Assistant neu starten; unter Geräte & Dienste DODENA Home Inventory hinzufügen. Host (typisch `core-mariadb`), Port 3306, Benutzer und Passwort eingeben.
4. Home Inventory in der Seitenleiste öffnen (Administrator).

Beim Upgrade auf v0.1.13 wird Schema 12 automatisch ergänzt; bestehende Daten bleiben erhalten. Auch ältere unterstützte Schemaversionen werden migriert. MariaDB-DDL kann implizit committen; Backup vor dem Upgrade erforderlich. Kein Downgrade auf ältere Versionen nach Migration ohne Backup-Restore. Die historische Versionsfolge ist nicht monoton (0.1.66 > 0.1.8); falls Marketplace kein Update anbietet, manuell installieren.

## Kategorien

Kategorien anlegen, bearbeiten, verschieben und unbenutzte Blattkategorien löschen. Optional Beschreibung und MDI-Icon (`mdi:folder-outline`). Namen je Elternebene eindeutig (neue Änderungen), gleichnamige Kategorien in unterschiedlichen Zweigen erlaubt. Artikel im Artikelstamm zuordnen. Artikel- und Einkaufsfilter berücksichtigen Unterkategorien. Historische Artikelzuordnungen bleiben erhalten; auch archivierte Artikel blockieren das Löschen.

## Erweiterte Bestandsverwaltung

- Artikel aufklappen, Bestandspositionen je Lagerort, Charge und MHD anzeigen. Kategorie- und Lagerortfilter berücksichtigen Unterbereiche; der Artikelgesamtbestand bleibt lagerortübergreifend.
- Wareneingang an gewählten Lagerort; Verbrauch, Entsorgung, Umbuchung, Inventur und Korrektur je Bestandsposition. Bei MHD-/Chargenartikeln werden die aktivierten Pflichtfelder beim Zugang geprüft. Bei bestehenden Altbeständen ohne MHD/Charge werden keine Daten erfunden.
- FEFO: Bestandspositionen nach frühestem MHD sortiert, früheste verfügbare datierte Position im gefilterten Bereich markiert. Verbrauch bleibt manuell auswählbar.
- Umbuchungen und Stornos als gemeinsame Transaktion, Schutz vor negativen Beständen, Mengen in DECIMAL(14,3), auch Bruchteile bei Stückartikeln. Inventur vergleicht den erwarteten mit dem aktuellen Bestand.
- Letzte 200 Bewegungen mit Benutzer-ID, Bemerkung und Gegenbuchung für neue Buchungen. Alte Bewegungen bleiben erhalten, haben aber keine neuen Auditfelder und können nicht automatisch storniert werden.
- Optionale Mindest-/Sollvorgaben pro Lagerbereich speichern. Die Nachbestellplanung berücksichtigt diese Vorgaben (siehe unten).
- Inventur derzeit als Einzelbuchung je Bestandsposition; keine persistenten Sammelinventuren oder Inventurabschlüsse. Native Verbrauchs- und Umbuchungsaktionen verteilen per FEFO innerhalb des gewählten Lagerorts. Vollständige Bewegungsfilter und Paginierung folgen.

## Automatische Nachbestellplanung (v0.1.10)

- In der Übersicht, im HA-Sensor Nachbestellbedarf und im Einkaufsfilter wird dieselbe Bedarfsberechnung genutzt. Aktualisieren lädt den Bedarf neu; die Planung ist keine verbindliche Reservierung.
- Ohne Lagerbereichsvorgaben gilt die globale Artikelvorgabe: Istbestand plus offene Bestellmenge wird mit dem Mindestbestand verglichen. Bei Erreichen oder Unterschreiten wird die Differenz zum Sollbestand vorgeschlagen (mindestens null).
- Sobald mindestens eine individuelle Lagerbereichsvorgabe existiert, ersetzt diese Menge von Vorgaben die globale Vorgabe für den Artikel. Bereiche ohne individuelle Vorgabe außerhalb dieser Teilbäume erzeugen keinen zusätzlichen globalen Bedarf. Bestände unterhalb eines Bereichs zählen mit; bei verschachtelten Vorgaben wird der zusätzliche Bedarf tieferer Ebenen zuerst ermittelt und bei den Eltern berücksichtigt, um Doppelmengen zu vermeiden.
- Bei Bestellungen mit Status `ordered`, `shipped` oder `partially_received` zählt nur die noch nicht erhaltene Menge. Entwürfe, stornierte und erhaltene Bestellungen zählen nicht. Schema 11 berücksichtigt den Ziellagerort und seine übergeordneten Bereiche. Bei alten offenen Bestellpositionen ohne Ziel bleibt die automatische lokale Übernahme gesperrt.
- Im Einkauf über **Nachbestellvorschläge** die Bezugsquelle auswählen und **Auswahl übernehmen**. Mengen werden auf ganze Packungen aufgerundet. Bei mehreren vollständig bepreisten Angeboten wird der geringste hinterlegte Warenwert (ohne Versand) vorbelegt; bei einer einzigen gültigen Quelle ebenfalls. Bei mehreren Quellen mit unbekannten Preisen bleibt die Wahl offen. Die Auswahl lässt sich pro Artikel abwählen oder ändern.
- Bestehende Einkaufspositionen werden nicht überschrieben; Artikel, die bereits in der Einkaufsliste stehen, werden nicht nochmals automatisch hinzugefügt. Bedarf und gewählte Angebote werden vor Übernahme erneut geprüft; Änderungen erfordern eine neue Prüfung. Die Einkaufsliste bleibt wie bisher auf die aktuelle Frontend-Sitzung beschränkt.
- Mehrere Lagerbereiche desselben Artikels werden zu einer Einkaufsmenge zusammengefasst. Die Auswahl der Lieferadresse und die anschließende Verteilung auf die Lagerorte bleiben manuell; E-Mail-Entwürfe verwenden die bisherigen Liefer-/Abholregeln. Insbesondere bei mehreren Gebäuden vor dem Kauf prüfen. Die Planung zählt den physischen Bestand einschließlich vorhandener abgelaufener Ware; diese ggf. vor der Planung entsorgen bzw. ausbuchen.
- Keine Bestellung wird automatisch ausgelöst, keine Ware reserviert, keine Bestellbestätigung oder offene Bestellmenge automatisch erzeugt. Wiederholte Warenkorbvorbereitung kann wie bisher zusätzliche Artikel beim Händler erzeugen. Das bestehende Limit von 99 Packungen je Angebot wird bei Vorschlägen berücksichtigt; nicht automatisch übernehmbare Mengen werden angezeigt.
- Keine zusätzlichen Laufzeitabhängigkeiten.

## Bestellverwaltung (v0.1.11)

Im Einkauf pro Händler **Bestellung erfassen** wählen. Packungsmengen, Ziellagerort, optional externe Bestellnummer und Bemerkung prüfen. Ein Entwurf lässt die Einkaufsliste unverändert; nach dem tatsächlichen Kauf unter Bestellungen als bestellt markieren. Alternativ direkt als bereits bestellt erfassen. Das Öffnen eines Warenkorbs oder einer E-Mail ist keine Bestellung und erzeugt keine offene Bestellmenge.

Status: Entwurf, bestellt, versendet, teilweise geliefert, geliefert, storniert. Wareneingänge je Position werden zusammen mit der Bestandsbuchung transaktional gespeichert. MHD und Charge sind bei entsprechend konfigurierten Artikeln Pflicht. Eine Stornierung betrifft offene Restmengen; erhaltene Bestände bleiben bestehen. Bestellwareneingänge sind gegen isolierte Gegenbuchung gesperrt, damit Bestellmenge und Lagerjournal nicht auseinanderlaufen. Rücksendungen und bestellbezogene Rückabwicklung folgen. Die externe Bestellnummer kann nachgetragen werden. Bei fehlender externer Bestellnummer ist eine manuell nochmals erfasste Bestellung nicht sicher als Duplikat erkennbar.

## Native HA-Aktionen (v0.1.11)

In der HA-Automation eine Aktion aus `dodena_home_inventory` auswählen oder YAML verwenden. Artikelnummern und Lagerort-IDs stehen unter Home Inventory → Automatisierung. Die Felder im HA-Editor sind Texteingaben; der grafische DODENA-Regel-Editor ist separat verfügbar. Die Aktionen verwenden das vorhandene Bestandsjournal und sind für Administratoren bzw. zulässige HA-Systemkontexte registriert.

```yaml
action: dodena_home_inventory.consume
data:
  article_number: ART-000001
  quantity: 1
```

| Aktion | Zusätzliche Angaben |
|---|---|
| `consume` | `quantity`, optional `inventory_id` |
| `restock` | `quantity`, bei Bedarf `expires_on` (YYYY-MM-DD), `batch_number` |
| `set_stock` | `quantity` (absolut), optional `inventory_id`, `expected` |
| `transfer` | `quantity`, `destination_id`, optional `inventory_id` |
| `dispose` | `quantity`, optional `inventory_id` |
| `get_stock` | keine Mengenangabe, Antwortvariable erforderlich |

Alle Aktionen benötigen `article_number`, optional `location_id`. Ohne Lagerort wird bei Schreibaktionen der Standardlagerort verwendet; fehlt dieser, muss die ID angegeben werden. Ein Lagerort bezeichnet genau einen Ort, nicht seine Unterbereiche. Bei `get_stock` ohne Ort werden alle Orte summiert. Verbrauch, Entsorgung und Umbuchung nutzen FEFO über die Bestandspositionen am Quellort; eine explizite Bestandspositions-ID beschränkt die Buchung. `set_stock` verlangt bei mehreren positiven Bestandspositionen eine eindeutige Positions-ID und unterstützt den optionalen Vergleichswert `expected`. Mengen in Basiseinheiten, maximal drei Nachkommastellen, Punkt oder Komma als Dezimaltrennzeichen (z. B. `quantity: 0.25` oder `quantity: "0,25"`). Auch Stückartikel erlauben Bruchteile. Optional `note` und `event_key` (32 kleine Hex-Zeichen, einmalig pro Buchungsereignis) für Schreibaktionen. Ohne Schlüssel entsteht pro Aufruf ein neuer Auftrag; die Automation selbst muss wiederholte Auslöser verhindern.

```yaml
action: dodena_home_inventory.get_stock
data:
  article_number: ART-000001
response_variable: inventory_result
```

Die Antwort enthält `quantity` als Dezimalzeichenkette, `unit` und `lots`. Beispiel im Template: `{{ inventory_result.quantity | float }}`. Kein Shop-Kauf wird durch diese Aktionen ausgelöst.

## Beschaffung und Datenschutz

Kein automatischer Kauf oder E-Mail-Versand. Amazon verwendet einen experimentellen Warenkorblink. Kaufland benötigt den separat installierten und freigegebenen Firefox-Connector; interne Schnittstellen können sich ändern. Der Connector ist nicht Bestandteil dieses Repositorys. Preise und Mengen vor dem Kauf prüfen. E-Mail-Entwürfe öffnen den lokalen Mailclient. Zugangsdaten bleiben im HA-Konfigurationseintrag; Backups schützen. Keine HAR-Dateien, Zugangsdaten oder privaten Adressen in GitHub hochladen.

## Tests / Entwicklungsstatus

`python -m unittest discover -s tests -v` (SQLAlchemy und qrcode==8.2 erforderlich), `node tests/test_frontend.mjs`. Optional: `python tests/browser_smoke.py` (Playwright und Chromium; simulierte HA-WebSocket-Antworten). SQLite-CRUD-Tests ersetzen weder einen echten MariaDB-Migrationstest noch einen HA-Laufzeittest. GitHub Actions führt Quellcodeprüfungen und den simulierten Chromium-Oberflächentest aus. Live-Shop-Tests und Marketplace-Freigabe stehen aus.

Fehlerberichte: https://github.com/grchb-82/dodena_home_inventory/issues

Lizenz: [MIT](LICENSE) für den Quellcode und die Dokumentation. DODENA-Logo und Wortmarke (einschließlich Branding-Dateien) sind ausgenommen; es werden keine Markenrechte eingeräumt.

## Grafische Bestandsregeln (v0.1.12)

Unter **Automatisierung → Regel hinzufügen** eine HA-Entität, einen optionalen Ausgangszustand und den exakten Zielzustand (z. B. `off` → `on`) auswählen. Dann Artikel, Lagerort, Aktion und feste Menge festlegen. Regeln werden deaktiviert angelegt, sofern die Aktivierung nicht ausdrücklich ausgewählt wird. Vor Aktivierung den tatsächlichen Rohzustand prüfen.

- Verbrauch, Wareneingang, Bestandssetzung, Umbuchung und Entsorgung nutzen die vorhandene transaktionssichere Buchungslogik, inklusive FEFO und Buchungsschlüsseln.
- Kein Startauslöser, keine reine Attributänderung, kein Wechsel von oder zu `unknown`/`unavailable`. Ausfallzeiten werden nicht rückwirkend verarbeitet.
- Beim Speichern wird der Standardlagerort aufgelöst und fest gespeichert. Bei MHD-/Chargenpflicht feste Werte angeben; dynamische Werte und komplexe Trigger weiterhin über native HA-Automationen konfigurieren.
- Regeln werden in der HA-eigenen Storage-Datei `dodena_home_inventory.rules.<entry_id>` gespeichert. HA-Konfiguration zusätzlich zu MariaDB sichern. Die Regelspeicherung benötigt keine eigene MariaDB-Tabelle.
- Letztes Ergebnis ist bis zum Neustart abrufbar (Aktualisieren); erfolgreiche Bewegungen bleiben dauerhaft im Bestandsjournal. Fehler werden protokolliert, nicht automatisch wiederholt. Deaktivieren/Löschen verhindert noch nicht gestartete Buchungen; bereits laufende Buchungen können abgeschlossen werden.
- Eigene Inventory-Entitäten sind als Auslöser gesperrt. Indirekte Automationskreise und parallel erstellte HA-Automationen selbst vermeiden.
- Die Integration liefert das Regal-Icon in 256/512 px und für den Panel-Header mit transparentem Hintergrund.


## Barcode, QR und NFC (v0.1.13)

Im Bereich Barcode/NFC einen Artikel oder Lagerort wählen und eine Kennung zuordnen. Mehrere Kennungen pro Ziel sind möglich. EAN-8, EAN-13 und UPC-A werden anhand ihrer Prüfziffer validiert; UPC-A wird als EAN-13 mit führender Null gespeichert. Vorhandene gültige Artikelbarcodes bleiben auffindbar. Ungültige historische Freitextwerte werden nicht automatisch verändert. Ein Barcode identifiziert nur Artikel.

- QR-Kennungen werden lokal erzeugt und als Etikett gedruckt. NFC-Tags können mit vorhandenen HA-Tag-IDs verknüpft werden. QR-/NFC-Kennungen verwenden den HA-Tag-Link `https://www.home-assistant.io/tag/<id>`.
- USB-/Bluetooth-Scanner mit Tastaturemulation: Kennung in das Suchfeld scannen. Enter identifiziert nur, es bucht nichts. Kamera-Scan setzt einen unterstützten Browser mit BarcodeDetector, Kamerazugriff und sicherem Kontext voraus. Nicht alle Browser unterstützen diese Funktion.
- Alternativ QR/NFC mit der HA Companion App lesen und den letzten HA-Tag im geöffneten Panel ausdrücklich übernehmen. Der letzte Tag ist ein gemeinsames, kurzzeitig verfügbares HA-Ereignis, keine gerätespezifische Zuordnung. Vor dem Buchen Ziel und Menge prüfen.
- Verbrauch, Wareneingang oder Umbuchung auswählen und ausdrücklich bestätigen. Unbekannte Kennungen setzen die Auswahl zurück. Keine automatische Bestandsbuchung allein aufgrund eines Scans.
- QR-Erstellung erfolgt lokal mit der zusätzlichen Abhängigkeit `qrcode==8.2`; keine externe EAN-Produktdatenbank. Schema 12 ergänzt die Tabelle `identifiers`.

## Datenbankschutz und Upgrade (v0.1.13)

Vor dem Update die MariaDB-Datenbanken und die HA-Konfiguration sichern. Der Recorder und Home Inventory müssen unterschiedliche Datenbankbenutzer verwenden. Der Inventory-Benutzer darf ausschließlich Rechte auf die Datenbank `dodena_home_inventory` besitzen.

Beispiel für die **zusätzlichen** MariaDB-App-Einträge (Recorder-Einträge beibehalten, eigenes starkes Passwort verwenden):

```yaml
databases:
  - dodena_home_inventory
logins:
  - username: dodena_home_inventory
    password: "EIGENES_STARKES_PASSWORT"
rights:
  - username: dodena_home_inventory
    database: dodena_home_inventory
```

Als Inventory-Benutzer lassen sich die wirksamen Rechte lesend prüfen:

```sql
SELECT CURRENT_USER();
SHOW GRANTS FOR CURRENT_USER;
```

Die Ausgabe kann Authentifizierungsinformationen enthalten; nicht öffentlich teilen. Historische Rechte können in MariaDB weiterhin bestehen, auch wenn sie aus der App-Konfiguration entfernt wurden. Im Zweifel einen neuen separaten Benutzer anlegen. Unter Einstellungen → Geräte & Dienste → DODENA Home Inventory → Neu konfigurieren lassen sich Benutzer und Passwort ändern, ohne den Integrationseintrag oder seine Regeln zu löschen.

Vor Initialisierung und Migration prüft `database_guard.py` die ausgewählte Datenbank, den effektiven Benutzer, direkte Rechte, sichtbare Datenbanken, vorhandene Tabellen, Schema-Kennung, Speicher-Engine, Trigger und datenbankübergreifende Fremdschlüssel. Unsichere oder unbekannte Strukturen werden abgelehnt, nicht automatisch repariert. Keine Änderung fremder Tabellen oder Datenbankrechte. Die offizielle MariaDB-App verwendet konventionelle Datenbank-Grants; unmaskierte Unterstriche können dabei als Platzhalter wirken. Der Guard prüft zusätzlich sichtbare Datenbanken. Explizit maskierte Unterstriche sind strenger. Rechteänderungen erfordern eine erneute Prüfung durch Neustart.

Die Schutzprüfung ist keine Sandbox für HA-Custom-Integrationen. Sie ersetzt weder Backups noch einen vollständigen Security-Audit. Details: [SECURITY.md](SECURITY.md).
