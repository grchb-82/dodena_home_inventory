## HOME INVENTORY v0.1.14 – Statistics, Forecasting & Usability Update

### Fixes and Usability

- Display the global minimum and target stock values from product master data, including decimal values.
- Clearly distinguish global thresholds from explicitly configured local storage-area policies. Missing local policies no longer display misleading zero defaults.
- Use the existing replenishment planner to display effective thresholds and reorder demand consistently.
- Preserve existing explicit local policies, including zero values.
- Centralized localized date, time, quantity and currency formatting.
- Display available Home Assistant user names instead of technical user IDs; retain a fallback for unresolved IDs.
- Copy article numbers and storage location IDs from the interface.
- Improve selected German validation and error messages.

### Statistics and Forecasting

- Real consumption, purchasing, cost and inventory statistics instead of placeholder values.
- Daily, weekly, monthly, yearly, last-30-day and custom date ranges (up to 366 days).
- Product, hierarchical category and storage-area filters; comparison with the preceding equal-length period.
- Consumption totals, consumption days and daily averages per product, without mixing incompatible units.
- Reconstructed historical stock charts and conservative forecasts based on actual recorded consumption.
- Forecasts use up to 30 completed days, require at least seven observed days and two consumption days, and exclude reversals, transfers, corrections and disposal.
- Estimated remaining stock availability and time until a matching minimum threshold is reached.
- Historical order merchandise values by supplier and product; missing prices are reported explicitly.
- Estimated inventory valuation, stock shortages, reorder demand and expiry indicators.

### Home Assistant Integration

- `dodena_home_inventory_stock_changed`: emitted after a successful transaction with an actual stock change.
- `dodena_home_inventory_minimum_reached`: emitted for newly observed physical minimum-stock conditions.
- `dodena_home_inventory_reorder_needed`: emitted for newly observed reorder demand.
- Stock events reuse the existing transactional ledger and duplicate-request protection; transfers contain both source and destination movements.
- Threshold events are evaluated during coordinator refreshes and are not replayed for conditions already present at startup.
- Persist the latest graphical automation execution result in Home Assistant Storage, including across restart. A storage failure does not retry the stock transaction.
- Preserve all six native inventory actions and existing graphical rules.

### Technical Improvements

- Dedicated statistics, forecast, events, formatter, and clipboard modules.
- Read-only statistics API with administrator authorization, bounded date ranges and row-count protection.
- Existing database safety checks and restricted connection pool preserved.
- Database schema remains at version 12. No additional migration is required when upgrading from v0.1.13.
- No additional runtime dependencies.
- Existing Amazon, Kaufland and email integrations, scanner behavior, branding and MIT license retained.

### Quality Assurance

- 70 Python tests passed, including existing migration/security regressions and new statistics, event and rule-result tests.
- 41 JavaScript assertions passed, covering existing category/replenishment logic and new formatting and statistics helpers.
- Chromium UI smoke test passed, including global minimum/target display, journal formatting and statistics filters.
- Python and JavaScript syntax, JSON metadata and ZIP integrity checked.
- Source comparison against v0.1.13 performed.

### Compatibility and Upgrade

- Home Assistant 2026.11.0 or newer (intended minimum).
- MariaDB schema 12; a dedicated database and dedicated database user remain mandatory.
- DODENA Kaufland Connector v0.2.0 (optional, unchanged).
- Existing qrcode 8.2 dependency unchanged.

1. Back up the MariaDB databases and Home Assistant configuration.
2. Update the integration to v0.1.14 and restart Home Assistant.
3. Refresh the browser to load the updated frontend.
4. Check global product limits and any deliberately configured local policies.

### Known Limitations

- Forecasts are estimates derived from the recorded ledger, not guaranteed availability. Future deliveries are not assumed and insufficient history produces no forecast.
- Historical stock is reconstructed from recorded movements; unrecorded changes cannot be inferred.
- Purchasing values represent recorded merchandise commitments, not verified payments. Shipping, fees and refunds are not calculated. Inventory valuation is an estimate based on available offer prices.
- Statistics are capped at 366 days and 100,000 movement/order rows per query. Very old periods with extensive subsequent history may also exceed the cap.
- Threshold notifications are observed at refresh time; rapid intermediate states can be coalesced and events missed during downtime are not replayed.
- User names that can no longer be resolved retain a fallback label.
- Camera scanning remains browser-dependent. Database separation is not complete isolation from Home Assistant Core.
- Automated tests use SQLite, mocked Home Assistant/MariaDB interfaces and Chromium; production HAOS and MariaDB runtime validation remains pending.

### Development Roadmap

- [x] Product and supplier management
- [x] Hierarchical locations and categories
- [x] Advanced stock and replenishment management
- [x] Order management and native HA actions
- [x] Graphical automation management
- [x] Barcode, QR and NFC identification
- [x] Universal decimal quantities and database security guard
- [x] Statistics, forecasting and usability improvements
- [ ] Advanced system settings (v0.1.15)
- [ ] Multi-location stocktaking and order reversals (v0.1.16)
- [ ] Stabilization and further security review
- [ ] First complete beta release (v0.2.0)

### Development Status

**Alpha – under active development.**

Backups and production environment validation are strongly recommended before upgrading.

---

**HOME INVENTORY by DODENA**

Licensed under the MIT License. DODENA branding is excluded from the software license.
