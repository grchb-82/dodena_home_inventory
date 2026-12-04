# Security policy

Home Inventory is alpha software. Use the latest release and back up Home Assistant and MariaDB before updating.

## Database boundary

Use a dedicated MariaDB account with rights only on `dodena_home_inventory`, never the recorder account or root. The read-only startup guard rejects unexpected database names, accounts, privileges, roles, visible foreign schemas, unknown tables, incompatible schema structures, triggers and cross-database foreign keys before initialization or migration. It never grants or revokes privileges. Startup failure is intentional: investigate permissions or restore a verified backup, rather than bypassing the guard.

MariaDB's database grants can interpret unescaped underscores as wildcards. The guard accepts the conventional database grant created by the HA MariaDB app and the explicitly escaped variant, and rejects other visible databases. Prefer escaped underscores where practical. The conventional grant can match future similarly named databases. Historical grants may persist after changes to app configuration. Recheck effective grants and restart after changing permissions.

## Scope and limitations

Custom integrations run inside HA Core, not in an independent security sandbox. This guard reduces accidental cross-database access by this integration; it does not prevent arbitrary malicious Python code from accessing HA resources. Shared database availability, disk usage and server vulnerabilities remain shared risks. Permission checks occur at setup/reconfiguration, not on every SQL statement. SQLite unit tests and mocked browser tests are not a full MariaDB/HA runtime security audit.

Barcode, QR and NFC scans identify targets; they do not authorize a transaction. Administrative confirmation and the existing transactional stock actions are required. HA tag events are not authentication tokens. Review inventory automations and avoid duplicate triggers.

## Reporting

Report suspected vulnerabilities privately to support@dodena.de or through GitHub's private vulnerability reporting feature if available, or request a private reporting channel without disclosing details in a public issue. Never publish database passwords, authentication hashes, HA tokens, unredacted logs or personal data. Include version, affected component and reproduction steps using test data.

## Optional retailer access and camera

The dm MCP client connects to a fixed HTTPS endpoint without retailer credentials and rejects redirects. Calls are administrator-only, user-triggered, serialized and rate-limited; external data is validated and treated as untrusted. Do not enter personal information into catalogue queries. Camera frames remain local. The separate shopping connector uses the existing browser session; its page-world bridge is not a trusted security boundary. Always verify the actual cart; no automatic purchase or retry. Live HAOS, MariaDB and Firefox testing remains required.
