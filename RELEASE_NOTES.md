## DODENA Home Inventory v0.1.17 – Misheard article names

### Fixed

- `dodena_home_inventory.find_articles` returned the internal key of newer storage locations, such as `dhi:…`, instead of their name. DODENA AKUDIKO read this key aloud when it asked for the confirmation of a booking, and a storage location could not be named by voice.
- Articles are found no matter whether their name is written together or apart: "Spülmaschinentabs" finds "Spülmaschinen-Tabs Revolution".

### Added

- A slightly misheard name such as "Spielmaschinentabs" finds the article as well, provided that only one article can be meant and the numbers in the name are the same.
- New response field `similar` with up to three articles of a similar name if none was found. DODENA AKUDIKO 0.7.14 uses it to ask "Meinst du …?" before anything is booked.

### Upgrade notes

- Replace `custom_components/dodena_home_inventory/` and restart Home Assistant.
