# DODENA Home Inventory

![DODENA](assets/dodena-smart-home.svg)

Lokale Bestandsverwaltung für Home Assistant mit MariaDB. **Alpha v0.1.8**, Schema 9.

## Funktionen

- Artikelstammdaten, hierarchische Kategorien, Lagerorte und HA-Bereiche/Etagen
- Bestandsbuchungen und Nachbestellübersicht
- Amazon-Warenkorblink, Kaufland über separaten Firefox-Connector (0.2.0), E-Mail-Händler mit Abhol- und Lieferoptionen
- Bestellungen, Scanner, Statistiken und Automatisierung sind noch nicht vollständig implementiert.

## Installation

Voraussetzungen: Home Assistant ab 2026.11 (vorgesehene Mindestversion, nicht auf allen Versionen getestet), MariaDB, eigener Datenbankbenutzer mit Rechten ausschließlich auf `dodena_home_inventory`. Der vorhandene Recorder-Treiber (MySQLdb oder PyMySQL) und SQLAlchemy werden verwendet.

1. MariaDB sichern. Bei Nutzung des MariaDB-Apps die bestehende Konfiguration um die Datenbank `dodena_home_inventory`, einen eigenen Benutzer und entsprechende Rechte ergänzen. Recorder-Einstellungen unverändert lassen.
2. In Marketplace das benutzerdefinierte Repository `https://github.com/grchb-82/dodena_home_inventory` als Integration hinzufügen, sobald es veröffentlicht ist. Alternativ `custom_components/dodena_home_inventory` nach `/config/custom_components/` kopieren.
3. Home Assistant neu starten; unter Geräte & Dienste DODENA Home Inventory hinzufügen. Host (typisch `core-mariadb`), Port 3306, Benutzer und Passwort eingeben.
4. Home Inventory in der Seitenleiste öffnen (Administrator).

Beim Upgrade von v0.1.7 auf v0.1.8 wird Schema 8 automatisch auf 9 erweitert. MariaDB-DDL kann implizit committen; Backup vor dem Upgrade erforderlich. Kein Downgrade auf ältere Versionen nach Migration ohne Backup-Restore. Die historische Versionsfolge ist nicht monoton (0.1.66 > 0.1.8); falls Marketplace kein Update anbietet, manuell installieren.

## Kategorien

Kategorien anlegen, bearbeiten, verschieben und unbenutzte Blattkategorien löschen. Optional Beschreibung und MDI-Icon (`mdi:folder-outline`). Namen je Elternebene eindeutig (neue Änderungen), gleichnamige Kategorien in unterschiedlichen Zweigen erlaubt. Artikel im Artikelstamm zuordnen. Artikel- und Einkaufsfilter berücksichtigen Unterkategorien. Historische Artikelzuordnungen bleiben erhalten; auch archivierte Artikel blockieren das Löschen.

## Beschaffung und Datenschutz

Kein automatischer Kauf oder E-Mail-Versand. Amazon verwendet einen experimentellen Warenkorblink. Kaufland benötigt den separat installierten und freigegebenen Firefox-Connector; interne Schnittstellen können sich ändern. Der Connector ist nicht Bestandteil dieses Repositorys. Preise und Mengen vor dem Kauf prüfen. E-Mail-Entwürfe öffnen den lokalen Mailclient. Zugangsdaten bleiben im HA-Konfigurationseintrag; Backups schützen. Keine HAR-Dateien, Zugangsdaten oder privaten Adressen in GitHub hochladen.

## Tests / Entwicklungsstatus

`python -m unittest discover -s tests -v` (SQLAlchemy erforderlich), `node tests/test_frontend.mjs`. Optional: `python tests/browser_smoke.py` (Playwright und Chromium; simulierte HA-WebSocket-Antworten). SQLite-CRUD-Tests ersetzen weder einen echten MariaDB-Migrationstest noch einen HA-Laufzeittest. GitHub Actions führt lokale Quellcodeprüfungen aus. Live-Shop-Tests und Marketplace-Freigabe stehen aus.

Fehlerberichte: https://github.com/grchb-82/dodena_home_inventory/issues

Lizenz: Eine öffentliche Nutzungslizenz wurde noch nicht festgelegt. DODENA-Branding bleibt unverändert.
