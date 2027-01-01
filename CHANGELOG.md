# Changelog

## 0.1.18
- Der Filter „Lagerbereich“ der Statistik zeigt die Namen der Lagerorte statt ihrer internen Kennungen.

## 0.1.17
- `find_articles` liefert den Namen des Lagerorts statt seiner internen Kennung.
- `find_articles` findet Artikel unabhängig davon, ob ihr Name zusammen oder getrennt geschrieben ist, und leicht verhörte Namen, wenn nur ein Artikel klar gemeint sein kann.
- Neues Antwortfeld `similar` mit bis zu drei Artikeln ähnlichen Namens, wenn keiner gefunden wurde.

## 0.1.16
- Neue HA-Aktion `find_articles`: aktive Artikel nach Name oder Marke suchen, mit Bestand je Lagerort, Standardlagerort und nächstem Haltbarkeitsdatum.

## 0.1.15
- Kamera unabhängig von BarcodeDetector, lokaler ZXing-JS-Fallback für EAN/UPC/QR, Kameraauswahl und Freigabe.
- dm-Angebote, MCP-Katalog und bestätigter Artikelimport, Preiszeitstempel, experimentelle Filialauskunft und Shopping Connector v0.3.0.
- Persistente Anzeige-, Standardwert-, Prognose- und MHD-Einstellungen in HA Storage.
- Additive MariaDB-Migration auf Schema 13; dedizierter Database Guard bleibt aktiv.
- Supportadresse und Drittbibliothekslizenzen, erweiterte Regressionstests.

## 0.1.14
- Globale und lokale Mindest-/Sollbestände eindeutig angezeigt, nicht vorhandene lokale Vorgaben nicht als Nullwerte dargestellt; bestehende explizite lokale Vorgaben unverändert.
- Verbrauchs-, Einkaufs-, Kosten- und Lagerstatistiken mit hierarchischen Filtern, Zeitvergleich, rekonstruiertem Bestandsverlauf und konservativer Verbrauchsprognose.
- Zentrale lokalisierte Anzeige von Datum/Uhrzeit, Mengen und Preisen; auflösbare HA-Benutzernamen, kopierbare Referenz-IDs.
- HA-Ereignisse nach bestätigten Bestandsbuchungen und neu beobachteten Bestandsgrenzen/Nachbestellbedarf.
- Letztes Regelergebnis dauerhaft in HA Storage; Schreibfehler führen nicht zu einer Wiederholung der Bestandsbuchung.
- Schema 12 und Database Guard unverändert, keine neuen Laufzeitabhängigkeiten, MIT-Lizenz und Branding beibehalten.
- Erweiterte Statistik-, Ereignis-, Formatierungs-, Storage- und Regressionstests.

## 0.1.13
- Barcode-, QR- und NFC-Zuordnungen für Artikel und Lagerorte; EAN-/UPC-Prüfziffern, lokale QR-Etiketten, Tastaturscanner und unterstützte Browser-Kamera.
- Explizit bestätigte Bestandsbuchungen nach Scan, bestehende HA-Aktionen und Buchungsschlüssel wiederverwendet.
- Dezimalmengen für alle Einheiten, Punkt und Komma, maximal drei Nachkommastellen; ganze Händlerpackungen bleiben erhalten.
- Datenbankschutz vor Initialisierung und Migration, begrenzter Verbindungspool, redigierte Diagnosen und Zugangsdaten-Neukonfiguration.
- Schema 12 ergänzt Kennungen; neue Abhängigkeit qrcode==8.2; Branding und MIT-Lizenz unverändert.
- Erweiterte Sicherheits-, Mengen-, Migrations- und Browser-Regressionstests.

## 0.1.12
- Grafische Bestandsregeln für HA-Zustandswechsel, persistente HA-Storage-Konfiguration, Aktivierung/Deaktivierung und letzte Ausführung.
- Wiederverwendung des bestehenden Bestandsjournals, FEFO und Buchungsschlüsselschutz.
- HOME INVENTORY-Wortmarke, by DODENA und neues Regal-Icon.
- Schema 11 und MIT-Lizenz unverändert.

## 0.1.11
- Bestellverwaltung mit Entwürfen, Bestellnummern, Status, Ziellagerorten, Teillieferungen und transaktionalem Wareneingang.
- Offene Bestellmengen werden lagerortbezogen in der Nachbestellplanung berücksichtigt.
- Native HA-Aktionen: consume, restock, set_stock, transfer, dispose, get_stock.
- FEFO-Verteilung, Buchungsschlüsselprüfung und gemeinsames Bestandsjournal.
- Schema 11, erweiterte automatisierte Tests; Shop-Connectoren und MIT-Lizenz beibehalten.

## 0.1.10
- Automatische Nachbestellplanung mit globalen und hierarchischen Lagerbereichsvorgaben, offenen Restbestellmengen und aufgerundeten Verpackungsmengen.
- Gleiche Bedarfslogik für Übersicht, HA-Sensor und Einkaufsfilter; neuer Vorschlagsdialog mit Bezugsquellenauswahl und Übernahme in die Einkaufsliste.
- Auswahl- und Aktualitätsprüfung vor Übernahme; bestehende Einkaufspositionen werden nicht überschrieben.
- Bei offenen Bestellmengen ohne Ziellagerort lokale Vorschläge zur manuellen Prüfung sperren.
- Schema 10 unverändert; keine automatische Bestellung oder Bestellreservierung.
- Zusätzliche Python-, JavaScript- und Chromium-Tests; GitHub-/MIT-Metadaten beibehalten.

## 0.1.9
- Schema 10: Chargen, Buchungsgruppen, Benutzer-ID, Notiz, Bestandsvorgaben und Idempotenzschutz.
- Lagerortbezogene Bestandspositionen, MHD, FEFO-Hinweis, Umbuchung, Entsorgung, Einzelinventur, Korrektur und Gegenbuchung.
- Kategorien- und Lagerortfilter; Bewegungshistorie (200 Einträge).
- MIT-Lizenz für Software; Branding ausgenommen.
- Sammelinventur und automatische Bedarfsermittlung pro Lagerbereich bleiben offen.

## 0.1.8
- Schema 9: Kategorienhierarchie, Beschreibung, MDI-Icon und Fremdschlüssel zum Elternknoten.
- Echte Kategorienverwaltung mit geschütztem Löschen und Artikelzuordnung.
- Kategoriepfade und Filter inklusive Unterkategorien in Artikelverwaltung und Einkauf.
- GitHub-/Marketplace-Metadaten, Tests und CI.

## 0.1.7
- HA-Bereiche und Etagen, Gebäudehierarchie, strukturierte Lieferadressen (Schema 8).

## 0.1.66 und früher
- E-Mail-Händler, Kundennummern, Abholvorgaben, Lieferadressenauswahl; Amazon/Kaufland, Einkaufsdialog, Bestände, Artikelstammdaten und MariaDB-Grundsystem.
