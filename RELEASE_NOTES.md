## DODENA Home Inventory v0.1.15 – Camera Scanner, dm Integration & Advanced Settings

**Status: Alpha – local regression checks passed; live validation pending.**

### Fixed

- Camera access no longer depends on the presence of the browser's native `BarcodeDetector` API.
- Local EAN-8, EAN-13, UPC-A and QR decoding using the bundled ZXing JavaScript source snapshot.
- Camera selection, rear-camera preference, optional torch control, explicit stop and automatic stream release on scan, dialog closure or page departure.
- Clearer camera permission, secure-context and device error messages.

### Added

- dm retailer offers, product lookup by name, GTIN or supported product URL, and user-reviewed article imports.
- Read-only dm MCP client with bounded responses, timeouts, redirect rejection, serialized calls and per-operation cooldowns.
- Exact DAN and GTIN matching for identifier-based price retrieval; price observation timestamps and manual confirmation before saving.
- Preferred dm store and explicit experimental store availability queries; no recurring polling.
- DODENA Shopping Connector v0.3.0 cart handoff, personalized-session workflow and result messages. Kaufland and dm must be prepared separately. No automatic checkout or order recording.
- Persistent settings for number/date formatting, default storage location, quantity unit and retailer, forecasting and expiry warning windows. German UI, HA timezone and EUR remain in use.
- Contact: support@dodena.de; third-party license notices and upstream ZXing build recipe.

### Database and compatibility

- Additive MariaDB migration from schema 12 to 13: `inventory_dm_shop` and nullable `product_offers.dm_price_checked_at`.
- Existing data and dedicated database account remain required. Database Guard recognizes the new schema; no privilege expansion.
- Preferences stored in Home Assistant Storage, not MariaDB.
- No additional Python runtime dependency; `qrcode==8.2` remains required. Local ZXing snapshot is supplied under Apache-2.0 with original notices; DODENA code remains MIT.

### Validation

- 88 Python regression tests, 41 JavaScript assertions, 10 local decoder and simulated camera lifecycle checks.
- Chromium smoke coverage for existing workflows, settings persistence, dm article import preview and simulated connector message handoff with duplicate-click protection.
- Syntax checks, archive integrity and byte-level comparison against v0.1.14.

### Known limitations

- Real Windows, Android and iOS camera access depends on OS, browser and HA WebView permissions and a secure context; not live-tested here.
- Live HAOS/MariaDB migration, current dm exact-price and store-availability calls, and end-to-end Firefox Shopping Connector validation remain pending.
- Store availability is experimental and not a reservation or pickup guarantee. Product quantities and prices must be checked before purchase.
- The connector version is not actively detected; install v0.3.0 or later for dm. Internal shop endpoints can change. No automatic retry of uncertain cart submissions.
- Settings provide formatting preferences, not translated UI or arbitrary currencies. Expiry warning configuration affects statistics. No new database administration UI or notification engine.
- No automatic price history or background price polling. Existing manual order recording remains separate.
- This is not a production security audit.

### Upgrade

1. Back up MariaDB and Home Assistant configuration.
2. Replace the integration with v0.1.15 and restart HA. Migration is automatic. Do not downgrade against schema 13 without restoring the previous backup.
3. Refresh the browser or Companion App frontend.
4. Install/authorize the separately distributed Shopping Connector v0.3.0 for dm. Test with small quantities and verify the actual cart.
5. Test camera permissions and scan known codes on each device.
