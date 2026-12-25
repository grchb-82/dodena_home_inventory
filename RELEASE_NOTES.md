## DODENA Home Inventory v0.1.16 – Find articles by name

### Added

- New read-only action `dodena_home_inventory.find_articles`. It finds active articles by words of their name or brand and returns the stock for each storage location, the default storage location and the next expiry date.
- Whole words count before singular and plural forms and before parts of German compounds.
- DODENA AKUDIKO 0.2.1 uses the action to answer questions such as "Wie viel Waschpulver ist noch da?" and to prepare bookings that are confirmed by voice.

### Upgrade notes

- Replace `custom_components/dodena_home_inventory/` and restart Home Assistant.
