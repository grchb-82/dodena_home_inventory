# DODENA Home Inventory

![Home Inventory](assets/home-inventory.png)

Lokale Bestandsverwaltung für Home Assistant mit MariaDB. **Alpha v0.1.18**, Schema 13.

## Funktionen

- Artikelstammdaten, hierarchische Kategorien, Lagerorte und HA-Bereiche/Etagen
- Bestandsbuchungen und automatische Nachbestellplanung mit Verpackungsgrößen und offenen Bestellmengen
- Amazon-Warenkorblink, Kaufland und dm über separaten DODENA Shopping Connector (dm ab 0.3.0), E-Mail-Händler mit Abhol- und Lieferoptionen
- Bestellverwaltung mit Teillieferungen und native HA-Aktionen für Bestandsbuchungen
- Grafische Bestandsregeln mit HA-Zustandswechseln
- Barcode-, QR- und NFC-Kennungen mit bestätigten Bestandsbuchungen
- Dezimalmengen für sämtliche Einheiten und Datenbankschutz vor Initialisierung/Migration
- Verbrauchs-, Lager- und Einkaufsstatistiken, Restreichweite und Bestandsprognosen
- HA-Ereignisse nach Bestandsbuchungen und bei neu erreichten Bestandsgrenzen

## Installation

Voraussetzungen: Home Assistant ab 2026.11 (vorgesehene Mindestversion, nicht auf allen Versionen getestet), MariaDB, eigener Datenbankbenutzer mit Rechten ausschließlich auf `dodena_home_inventory`. Der vorhandene Recorder-Treiber (MySQLdb oder PyMySQL) und SQLAlchemy werden verwendet.

1. MariaDB sichern. Bei Nutzung des MariaDB-Apps die bestehende Konfiguration um die Datenbank `dodena_home_inventory`, einen eigenen Benutzer und entsprechende Rechte ergänzen. Recorder-Einstellungen unverändert lassen.
2. In Marketplace das benutzerdefinierte Repository `https://github.com/grchb-82/dodena_home_inventory` als Integration hinzufügen, sobald es veröffentlicht ist. Alternativ `custom_components/dodena_home_inventory` nach `/config/custom_components/` kopieren.
3. Home Assistant neu starten; unter Geräte & Dienste DODENA Home Inventory hinzufügen. Host (typisch `core-mariadb`), Port 3306, Benutzer und Passwort eingeben.
4. Home Inventory in der Seitenleiste öffnen (Administrator).

Beim Upgrade von v0.1.14 auf v0.1.15 wird Schema 12 additiv auf 13 migriert (`inventory_dm_shop`, `product_offers.dm_price_checked_at`). Ältere unterstützte Schemaversionen werden wie bisher automatisch migriert. MariaDB-DDL kann implizit committen; Backup vor dem Upgrade erforderlich. Kein Downgrade auf ältere Versionen nach Migration ohne Backup-Restore. Die historische Versionsfolge ist nicht monoton (0.1.66 > 0.1.8); falls Marketplace kein Update anbietet, manuell installieren.

## Kategorien

Kategorien anlegen, bearbeiten, verschieben und unbenutzte Blattkategorien löschen. Optional Beschreibung und MDI-Icon (`mdi:folder-outline`). Namen je Elternebene eindeutig (neue Änderungen), gleichnamige Kategorien in unterschiedlichen Zweigen erlaubt. Artikel im Artikelstamm zuordnen. Artikel- und Einkaufsfilter berücksichtigen Unterkategorien. Historische Artikelzuordnungen bleiben erhalten; auch archivierte Artikel blockieren das Löschen.

## Erweiterte Bestandsverwaltung

- Artikel aufklappen, Bestandspositionen je Lagerort, Charge und MHD anzeigen. Kategorie- und Lagerortfilter berücksichtigen Unterbereiche; der Artikelgesamtbestand bleibt lagerortübergreifend.
- Wareneingang an gewählten Lagerort; Verbrauch, Entsorgung, Umbuchung, Inventur und Korrektur je Bestandsposition. Bei MHD-/Chargenartikeln werden die aktivierten Pflichtfelder beim Zugang geprüft. Bei bestehenden Altbeständen ohne MHD/Charge werden keine Daten erfunden.
- FEFO: Bestandspositionen nach frühestem MHD sortiert, früheste verfügbare datierte Position im gefilterten Bereich markiert. Verbrauch bleibt manuell auswählbar.
- Umbuchungen und Stornos als gemeinsame Transaktion, Schutz vor negativen Beständen, Mengen in DECIMAL(14,3), auch Bruchteile bei Stückartikeln. Inventur vergleicht den erwarteten mit dem aktuellen Bestand.
- Letzte 200 Bewegungen mit lokalisiertem Datum, Uhrzeit und Mengen, auflösbarem HA-Benutzernamen (sonst ID), Bemerkung und Gegenbuchung für neue Buchungen. Alte Bewegungen bleiben erhalten, haben aber keine neuen Auditfelder und können nicht automatisch storniert werden.
- Globale Mindest-/Sollvorgaben werden aus den Artikelstammdaten übernommen. Im Min./Soll-Dialog sind eigene Lagerbereichsvorgaben eindeutig gekennzeichnet; ohne lokale Vorgabe werden die globalen Werte als Ausgangswerte angezeigt. Lokale Vorgaben ersetzen die globale Nachbestellplanung. Bestehende explizite Nullvorgaben werden nicht automatisch entfernt.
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
| `find_articles` | nur `name`, Antwortvariable erforderlich |

Alle Aktionen außer `find_articles` benötigen `article_number`, optional `location_id`. Ohne Lagerort wird bei Schreibaktionen der Standardlagerort verwendet; fehlt dieser, muss die ID angegeben werden. Ein Lagerort bezeichnet genau einen Ort, nicht seine Unterbereiche. Bei `get_stock` ohne Ort werden alle Orte summiert. Verbrauch, Entsorgung und Umbuchung nutzen FEFO über die Bestandspositionen am Quellort; eine explizite Bestandspositions-ID beschränkt die Buchung. `set_stock` verlangt bei mehreren positiven Bestandspositionen eine eindeutige Positions-ID und unterstützt den optionalen Vergleichswert `expected`. Mengen in Basiseinheiten, maximal drei Nachkommastellen, Punkt oder Komma als Dezimaltrennzeichen (z. B. `quantity: 0.25` oder `quantity: "0,25"`). Auch Stückartikel erlauben Bruchteile. Optional `note` und `event_key` (32 kleine Hex-Zeichen, einmalig pro Buchungsereignis) für Schreibaktionen. Ohne Schlüssel entsteht pro Aufruf ein neuer Auftrag; die Automation selbst muss wiederholte Auslöser verhindern.

```yaml
action: dodena_home_inventory.get_stock
data:
  article_number: ART-000001
response_variable: inventory_result
```

`find_articles` sucht aktive Artikel nach Wörtern aus Name oder Marke und ändert nichts. Ganze Wörter zählen vor einfachen Ein- und Mehrzahlformen und Teilen zusammengesetzter Wörter: „Batterie“ findet „Batterien AA“, „Pulver“ findet „Waschpulver“. Ob zusammen oder getrennt geschrieben, spielt keine Rolle: „Spülmaschinentabs“ findet „Spülmaschinen-Tabs“. Passt kein Artikel, zählt auch ein leicht verhörter Name wie „Spielmaschinentabs“, sofern nur ein Artikel klar gemeint sein kann und die Zahlen im Namen gleich sind.

Die Antwort enthält höchstens zehn `articles` mit Bestand, Beständen je Lagerort, Standardlagerort und nächstem Haltbarkeitsdatum sowie die Trefferzahl `total`. Ist `articles` leer, stehen unter `similar` bis zu drei Artikel mit ähnlichem Namen; ob einer davon gemeint war, muss erst nachgefragt werden. DODENA AKUDIKO nutzt die Aktion für Fragen nach dem Vorrat und für Buchungen.

```yaml
action: dodena_home_inventory.find_articles
data:
  name: Waschpulver
response_variable: search_result
```

Die Antwort von `get_stock` enthält `quantity` als Dezimalzeichenkette, `unit` und `lots`. Beispiel im Template: `{{ inventory_result.quantity | float }}`. Kein Shop-Kauf wird durch diese Aktionen ausgelöst.

## Beschaffung und Datenschutz

Kein automatischer Kauf oder E-Mail-Versand. Amazon verwendet einen experimentellen Warenkorblink. Kaufland und dm benötigen den separat installierten und freigegebenen Firefox-Connector (dm: Shopping Connector v0.3.0); interne Schnittstellen können sich ändern. Der Connector ist nicht Bestandteil dieses Repositorys. Preise und Mengen vor dem Kauf prüfen. E-Mail-Entwürfe öffnen den lokalen Mailclient. Zugangsdaten bleiben im HA-Konfigurationseintrag; Backups schützen. Keine HAR-Dateien, Zugangsdaten oder privaten Adressen in GitHub hochladen.

## Tests / Entwicklungsstatus

`python -m unittest discover -s tests -v` (SQLAlchemy und qrcode==8.2 erforderlich), `node tests/test_frontend.mjs`. Optional: `python tests/browser_smoke.py` (Playwright und Chromium; simulierte HA-WebSocket-Antworten). SQLite-CRUD-Tests ersetzen weder einen echten MariaDB-Migrationstest noch einen HA-Laufzeittest. GitHub Actions führt Quellcodeprüfungen und den simulierten Chromium-Oberflächentest aus. Live-Shop-Tests und Marketplace-Freigabe stehen aus.

Fehlerberichte: https://github.com/grchb-82/dodena_home_inventory/issues

Lizenz: [MIT](LICENSE) für den eigenen Quellcode und die Dokumentation. Drittbibliotheken unterliegen ihren eigenen Lizenzen, siehe [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). DODENA-Logo und Wortmarke (einschließlich Branding-Dateien) sind ausgenommen; es werden keine Markenrechte eingeräumt.

## Grafische Bestandsregeln (v0.1.12)

Unter **Automatisierung → Regel hinzufügen** eine HA-Entität, einen optionalen Ausgangszustand und den exakten Zielzustand (z. B. `off` → `on`) auswählen. Dann Artikel, Lagerort, Aktion und feste Menge festlegen. Regeln werden deaktiviert angelegt, sofern die Aktivierung nicht ausdrücklich ausgewählt wird. Vor Aktivierung den tatsächlichen Rohzustand prüfen.

- Verbrauch, Wareneingang, Bestandssetzung, Umbuchung und Entsorgung nutzen die vorhandene transaktionssichere Buchungslogik, inklusive FEFO und Buchungsschlüsseln.
- Kein Startauslöser, keine reine Attributänderung, kein Wechsel von oder zu `unknown`/`unavailable`. Ausfallzeiten werden nicht rückwirkend verarbeitet.
- Beim Speichern wird der Standardlagerort aufgelöst und fest gespeichert. Bei MHD-/Chargenpflicht feste Werte angeben; dynamische Werte und komplexe Trigger weiterhin über native HA-Automationen konfigurieren.
- Regeln werden in der HA-eigenen Storage-Datei `dodena_home_inventory.rules.<entry_id>` gespeichert. HA-Konfiguration zusätzlich zu MariaDB sichern. Die Regelspeicherung benötigt keine eigene MariaDB-Tabelle.
- Letztes Ergebnis wird seit v0.1.14 zusammen mit den Regeln in HA Storage gespeichert (Aktualisieren); erfolgreiche Bewegungen bleiben dauerhaft im Bestandsjournal. Fehler werden protokolliert, nicht automatisch wiederholt. Deaktivieren/Löschen verhindert noch nicht gestartete Buchungen; bereits laufende Buchungen können abgeschlossen werden.
- Eigene Inventory-Entitäten sind als Auslöser gesperrt. Indirekte Automationskreise und parallel erstellte HA-Automationen selbst vermeiden.
- Die Integration liefert das Regal-Icon in 256/512 px und für den Panel-Header mit transparentem Hintergrund.


## Barcode, QR und NFC (v0.1.13)

Im Bereich Barcode/NFC einen Artikel oder Lagerort wählen und eine Kennung zuordnen. Mehrere Kennungen pro Ziel sind möglich. EAN-8, EAN-13 und UPC-A werden anhand ihrer Prüfziffer validiert; UPC-A wird als EAN-13 mit führender Null gespeichert. Vorhandene gültige Artikelbarcodes bleiben auffindbar. Ungültige historische Freitextwerte werden nicht automatisch verändert. Ein Barcode identifiziert nur Artikel.

- QR-Kennungen werden lokal erzeugt und als Etikett gedruckt. NFC-Tags können mit vorhandenen HA-Tag-IDs verknüpft werden. QR-/NFC-Kennungen verwenden den HA-Tag-Link `https://www.home-assistant.io/tag/<id>`.
- USB-/Bluetooth-Scanner mit Tastaturemulation: Kennung in das Suchfeld scannen. Enter identifiziert nur, es bucht nichts. Kamera-Scan benötigt Kamerazugriff und einen sicheren Kontext (HTTPS mit gültigem Zertifikat oder localhost). Die lokal eingebundene ZXing-JS-Bibliothek erkennt EAN-8, EAN-13, UPC-A und QR auch ohne `BarcodeDetector`. Kameraauswahl und Taschenlampe sind abhängig von Browser, WebView und Hardware.
- Alternativ QR/NFC mit der HA Companion App lesen und den letzten HA-Tag im geöffneten Panel ausdrücklich übernehmen. Der letzte Tag ist ein gemeinsames, kurzzeitig verfügbares HA-Ereignis, keine gerätespezifische Zuordnung. Vor dem Buchen Ziel und Menge prüfen.
- Verbrauch, Wareneingang oder Umbuchung auswählen und ausdrücklich bestätigen. Unbekannte Kennungen setzen die Auswahl zurück. Keine automatische Bestandsbuchung allein aufgrund eines Scans.
- QR-Erstellung erfolgt lokal mit der zusätzlichen Abhängigkeit `qrcode==8.2`; keine externe EAN-Produktdatenbank für die lokale Identifikation. Der optionale dm-Import fragt dm nur auf ausdrückliche Anforderung ab. Schema 12 ergänzte die Tabelle `identifiers`.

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


## Statistiken, Prognosen und HA-Ereignisse (v0.1.14)

Unter **Statistiken** den Zeitraum (heute, diese Woche, dieser Monat, dieses Jahr, letzte 30 Tage oder individuell), Artikel, Kategorie und Lagerbereich auswählen. Unterbereiche werden einbezogen. Das Zeitfenster umfasst höchstens 366 Kalendertage. Die Anzeige vergleicht den gewählten Zeitraum mit dem gleich langen Vorzeitraum. Datum und Uhrzeit nutzen die HA-Sprache und HA-Zeitzone, sofern ein eindeutiger Zeitstempel vorliegt. Historische Datumswerte ohne Offset werden nicht durch eine erratene Zeitzone verschoben.

- Verbrauch: nur als Verbrauch protokollierte Buchungen, einschließlich älterer Buchungen mit Grund `Verbrauch`. Stornierte Originalbuchungen, Umbuchungen, Entsorgung, Korrekturen und Inventur sind kein Verbrauch. Unterschiedliche Mengeneinheiten werden nicht summiert. Verbrauchstage machen Artikel über unterschiedliche Einheiten hinweg vergleichbar.
- Prognose: durchschnittlicher Verbrauch aus standardmäßig höchstens 30 abgeschlossenen Tagen; standardmäßig mindestens sieben beobachtete Kalendertage und zwei unterschiedliche Verbrauchstage. Tage ohne Verbrauch werden mitgerechnet. Der Prognosezeitraum ist unabhängig vom gewählten Statistikzeitraum. Die Schätzung ignoriert zukünftige Wareneingänge; ein fehlender oder nicht passender Mindestbestand wird nicht als null ausgegeben. Ein früher erster Journaleintrag belegt nicht, dass die gesamte Historie vollständig ist.
- Historischer Bestandsverlauf: vom aktuellen Bestand aus anhand der aufgezeichneten Bewegungen rückwärts rekonstruiert; fehlende oder unplausible historische Bestände sind keine erfundenen Nullwerte.
- Kosten: historischer Packungspreis × bestellte Menge in Packungseinheiten; Entwürfe und stornierte Restmengen zählen nicht. Bei stornierten Teilbestellungen zählen erhaltene Mengen anteilig. Das sind Warenwerte, keine nachgewiesenen Zahlungen. Versand, Gebühren und Erstattungen werden nicht ermittelt. Fehlende Preise werden gezählt und nicht als kostenlos behandelt.
- Lagerwert: Näherung aus dem günstigsten hinterlegten EUR-Einheitspreis pro Artikel; unbepreiste Artikel werden separat gezählt. MHD und Istbestand sind aktuelle Werte, auch wenn ein historischer Zeitraum ausgewählt wird. Für Gebäude-/Lagerbereichswerte den entsprechenden Lagerbereich auswählen.
- Bei sehr umfangreichen Bewegungs-/Bestelldaten ist die Auswertung auf jeweils 100.000 Datensätze begrenzt; statt unvollständiger Ergebnisse erscheint eine Fehlermeldung. Für sehr alte Zeiträume kann auch ein kürzeres Fenster zu viele nachfolgende Bewegungen für die Rekonstruktion benötigen.
- Benutzerauflösung erfolgt nur über die Admin-Schnittstelle; historische IDs werden nicht umgeschrieben. Artikelnummern und Lagerort-IDs sind unter Automatisierung kopierbar.

### Ereignisse für eigene HA-Automationen

| Ereignistyp | Auslösung |
|---|---|
| `dodena_home_inventory_stock_changed` | Nach einer erfolgreich abgeschlossenen Bestandsbuchung mit tatsächlicher Mengenänderung. Keine erneute Meldung bei identischem Buchungsschlüssel. |
| `dodena_home_inventory_minimum_reached` | Neu beobachtete Unterschreitung oder Erreichen einer aktiven physischen Bestandsgrenze je Artikel und Lagerbereich (`location_id: null` = global). |
| `dodena_home_inventory_reorder_needed` | Neu beobachteter Nachbestellbedarf je Artikel; offene Bestellungen werden wie bisher angerechnet. |

Die beiden Schwellenereignisse entstehen bei der Coordinator-Aktualisierung (nach Buchungen bzw. regulär alle 60 Sekunden), nicht bei jeder einzelnen Zwischenänderung. Bereits beim Start bestehende Zustände werden als Ausgangslage übernommen und nicht erneut gemeldet. Die Ereignisse sind keine dauerhafte Warteschlange und werden nach Ausfall nicht nachgeliefert. Konfigurations- und Bestellstatusänderungen können neue Schwellenzustände auslösen. Keine parallelen Automationen mit ungewollter Rückkopplung betreiben.

Beispiel für einen nativen HA-Ereignisauslöser:

```yaml
triggers:
  - trigger: event
    event_type: dodena_home_inventory_minimum_reached
    event_data:
      article_number: ART-000004
```

Das Buchungsereignis enthält unter anderem `product_id`, `article_number`, `operation`, `quantity_delta`, `location_id` und `changes` (einzelne Mengenänderungen je Lagerort). Dezimalwerte sind Zeichenketten. Eine Umbuchung hat netto null und enthält trotzdem Quell- und Zielbewegungen. Notizen und Benutzer-IDs werden nicht über das Buchungsereignis veröffentlicht.

**Upgrade:** MariaDB-Schema 13; keine neuen Python-Laufzeitabhängigkeiten. Vor dem Update HA-Konfiguration und MariaDB sichern. Der Database Guard kennt die zusätzlichen Schemaelemente; die dedizierte Rechtevergabe bleibt Pflicht. Die Tests verwenden SQLite, simulierte HA-/MariaDB-Schnittstellen und Chromium; die produktive HAOS-/MariaDB-Installation muss separat validiert werden.


## Neu in v0.1.15: dm, Kamera und Einstellungen

- Unter Artikel den dm-Import öffnen und nach Produktname, Barcode oder unterstütztem dm-Link suchen. Daten vor Übernahme prüfen, anschließend Artikelentwurf speichern; vorhandene Barcode-Zuordnungen werden nicht automatisch überschrieben. Verpackungsinhalt ist ein optionaler Vorschlag, kein garantiert korrektes Stammdatum.
- Unter Händler dm als Bezugsquelle auswählen. Eine bestätigte Online-Preisabfrage kann den Preis und Abrufzeitpunkt speichern. Eine exakte Kennungszuordnung ist erforderlich; kein Preis wird aus einem ähnlichen Treffer übernommen. Fehlende Preise bleiben unbekannt.
- Einkauf: dm benötigt DODENA Shopping Connector v0.3.0, freigegebene HA-Adresse und eine angemeldete dm-Sitzung im normalen Firefox-Fenster. dm und Kaufland separat vorbereiten. Im dm-Tab Mengen bestätigen und den nativen Warenkorb-Button betätigen. Bei unklarer Rückmeldung den Warenkorb prüfen; nicht blind erneut senden. Warenkorbübernahme ist keine Bestellung.
- Offizieller dm-MCP unter `https://mcp.dm.de/mcp`: nur ausdrücklich ausgelöste Katalog-, Preis- und Filialabfragen. Keine Zugangsdaten, keine automatische Filialüberwachung; keine privaten Angaben in Suchfelder eingeben. Filialauskunft ist experimentell, keine Reservierung oder Abholgarantie. Live-Preisabfrage per Kennung und Filialbestand müssen noch in HA verifiziert werden.
- Einstellungen: Formatierung für Zahlen und Datum, Standardlagerort, Einheit und Händler, bevorzugter dm-Markt, Prognosefenster (7–90 Tage), Mindestbeobachtung und MHD-Warnzeitraum (1–365 Tage). Einstellungen liegen in HA Storage, nicht in der MariaDB. Oberflächentexte bleiben deutsch, Zeitzone aus HA, Einkaufswährung EUR. MHD-Zeitraum gilt für die Statistik.
- Kamera: lokale ZXing-Fallback-Erkennung; keine Übertragung von Bildern. Bei verweigertem Zugriff die OS-/Browser-/App-Berechtigungen und HTTPS prüfen. Tatsächlicher Kamera- und WebView-Test auf Windows, Android und iOS steht noch aus.
- Der Connector meldet Auftragsstatus über das bestehende Bridge-Protokoll. Eine aktive Versionsabfrage ist noch nicht implementiert; dm erfordert mindestens v0.3.0.

## Kontakt

Support: [support@dodena.de](mailto:support@dodena.de). Sicherheitsmeldungen bitte privat gemäß [SECURITY.md](SECURITY.md).
