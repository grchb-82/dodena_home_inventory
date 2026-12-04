"""Read-only safety gate for the dedicated Inventory database.

This is protection against configuration mistakes, not a sandbox for Python.
It must run before the first CREATE, ALTER, INSERT or UPDATE statement.
"""
import re

from sqlalchemy import text

from .const import DEFAULT_DATABASE


class DatabaseSafetyError(ValueError):
    """A safe, user-facing explanation of why database access was refused."""


# Tables from the original schema, followed by additive migrations.
BASE_TABLES = frozenset({
    'schema_version', 'products', 'locations', 'inventory', 'suppliers',
    'product_offers', 'stock_movements', 'orders', 'order_items',
})
ADDITIONAL_TABLES = {
    2: {'categories'},
    3: {'inventory_amazon_shop'},
    4: {'inventory_kaufland_shop'},
    5: {'inventory_email_shop'},
    8: {'location_addresses'},
    10: {'stock_policies', 'stock_requests'},
    11: {'order_receipts'},
    12: {'identifiers'},
    13: {'inventory_dm_shop'},
}
KNOWN_TABLES = BASE_TABLES.union(*ADDITIONAL_TABLES.values())

# Minimum columns used to distinguish the Inventory schema from unrelated data.
BASE_COLUMNS = {
    'schema_version': {'id', 'version'},
    'products': {'id', 'name', 'barcode', 'unit', 'min_stock', 'target_stock', 'active'},
    'locations': {'id', 'name'},
    'inventory': {'id', 'product_id', 'location_id', 'quantity', 'expires_on'},
    'suppliers': {'id', 'name', 'website'},
    'product_offers': {'id', 'product_id', 'supplier_id', 'pack_size', 'price'},
    'stock_movements': {'id', 'product_id', 'location_id', 'quantity_delta', 'event_key'},
    'orders': {'id', 'supplier_id', 'status'},
    'order_items': {'id', 'order_id', 'product_id', 'quantity', 'received_quantity'},
    'categories': {'id', 'name'},
    'inventory_amazon_shop': {'id', 'supplier_id'},
    'inventory_kaufland_shop': {'id', 'supplier_id'},
    'inventory_dm_shop': {'id', 'supplier_id'},
    'inventory_email_shop': {'supplier_id', 'email'},
    'location_addresses': {'location_id'},
    'stock_policies': {'product_id', 'location_id', 'min_stock', 'target_stock'},
    'stock_requests': {'event_key', 'product_id'},
    'order_receipts': {'event_key', 'item_id', 'quantity'},
    'identifiers': {'id', 'kind', 'code', 'product_id', 'location_id'},
}

# Columns required by the recorded migration level. Incomplete later migrations
# may be retried, but a database claiming a completed migration must have them.
MIGRATED_COLUMNS = {
    2: {'products': {'article_number', 'description', 'category_id', 'manufacturer',
                     'brand', 'model', 'manufacturer_sku', 'reorder_enabled',
                     'expiration_tracking', 'batch_tracking', 'default_location_id',
                     'image_url', 'icon', 'notes', 'created_at', 'updated_at'}},
    6: {'locations': {'parent_id', 'delivery_address'},
        'inventory_email_shop': {'customer_number'}},
    7: {'inventory_email_shop': {'pickup_default'}},
    8: {'locations': {'display_name', 'kind', 'ha_area_id', 'ha_floor_id', 'description'}},
    9: {'categories': {'parent_id', 'icon', 'description'}},
    10: {'inventory': {'batch_number'},
         'stock_movements': {'actor_id', 'operation', 'note', 'group_key'},
         'stock_requests': {'reversed_group'}},
    11: {'stock_requests': {'request_hash'},
         'orders': {'request_key', 'request_hash', 'note', 'ordered_at'},
         'order_items': {'location_id', 'pack_size', 'packs', 'pack_price', 'sku_snapshot'},
         'order_receipts': {'request_hash', 'created_at'}},
    13: {'product_offers': {'dm_price_checked_at'}},
}

# TRIGGER is required to inspect existing triggers. The standard HA MariaDB
# app's database-scoped ALL PRIVILEGES grant supplies this permission.
REQUIRED_PRIVILEGES = frozenset({
    'SELECT', 'INSERT', 'UPDATE', 'DELETE', 'CREATE', 'ALTER', 'INDEX',
    'REFERENCES', 'TRIGGER',
})
OPTIONAL_PRIVILEGES = frozenset({
    'DROP', 'CREATE TEMPORARY TABLES', 'LOCK TABLES', 'CREATE VIEW',
    'SHOW VIEW', 'CREATE ROUTINE', 'ALTER ROUTINE', 'EXECUTE', 'EVENT',
    'DELETE HISTORY',
})


def check_grants(grants):
    """Accept only known direct database grants; reject global access and roles.

    Never return or log the original grant strings: MariaDB may include
    authentication hashes in SHOW GRANTS output.
    """
    database = DEFAULT_DATABASE
    escaped_database = database.replace('_', r'\_')
    accepted_scopes = {
        f'`{database}`.*', f'`{escaped_database}`.*', f'{database}.*',
        f'{escaped_database}.*',
    }
    privileges_found = set()
    for grant in grants:
        match = re.fullmatch(r'GRANT (.+?) ON (.+?) TO (.+)', grant, re.I)
        if not match or re.search(r'WITH\s+(GRANT|ADMIN)\s+OPTION', grant, re.I):
            raise DatabaseSafetyError('Unsichere oder unbekannte MariaDB-Berechtigung (Rolle oder Weitergaberecht).')
        privileges, scope, recipient = match.groups()
        if re.match(r'PUBLIC(?:\s|$)', recipient, re.I):
            raise DatabaseSafetyError('Öffentliche MariaDB-Berechtigungen werden nicht unterstützt.')
        privileges = privileges.upper()
        if scope == '*.*' and privileges == 'USAGE':
            continue  # USAGE alone does not grant data access.
        if scope not in accepted_scopes:
            raise DatabaseSafetyError('Datenbankbenutzer besitzt fremde oder globale Rechte.')
        if privileges in ('ALL', 'ALL PRIVILEGES'):
            privileges_found.update(REQUIRED_PRIVILEGES)
        else:
            individual = {part.strip() for part in privileges.split(',')}
            if not individual <= REQUIRED_PRIVILEGES | OPTIONAL_PRIVILEGES:
                raise DatabaseSafetyError('Unbekannte MariaDB-Berechtigung.')
            privileges_found.update(individual)
    if not REQUIRED_PRIVILEGES <= privileges_found:
        raise DatabaseSafetyError('Erforderliche Rechte für die Inventory-Datenbank fehlen.')


def verify_structure(connection):
    """Inspect only the selected schema; never query another application's data."""
    tables = {
        row[0]: (row[1], row[2])
        for row in connection.execute(text('''SELECT TABLE_NAME, TABLE_TYPE, ENGINE
            FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()'''))
    }
    if set(tables) - KNOWN_TABLES:
        raise DatabaseSafetyError('Fremde Datenbanktabellen erkannt; Migration abgebrochen.')
    if any(kind != 'BASE TABLE' or engine != 'InnoDB' for kind, engine in tables.values()):
        raise DatabaseSafetyError('Unerwartete Tabellenart oder Speicher-Engine erkannt.')
    if not tables:
        return  # Empty dedicated database: a new installation is permitted.
    if 'schema_version' not in tables:
        raise DatabaseSafetyError('Unbekannte Inventory-Datenbank ohne Versionskennung.')

    columns = {}
    for table, column in connection.execute(text('''SELECT TABLE_NAME, COLUMN_NAME
        FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()''')):
        columns.setdefault(table, set()).add(column)
    for table in tables:
        if not BASE_COLUMNS[table] <= columns.get(table, set()):
            raise DatabaseSafetyError('Unbekannte oder beschädigte Inventory-Tabellenstruktur.')

    versions = list(connection.execute(text('SELECT id,version FROM schema_version LIMIT 2')))
    if not versions:
        # Do not silently resume an ambiguous, interrupted initialization.
        if set(tables) != {'schema_version'}:
            raise DatabaseSafetyError('Unvollständige Initialisierung ohne Versionskennung; Backup prüfen.')
    else:
        if len(versions) != 1 or versions[0][0] != 1 or versions[0][1] not in range(1, 14):
            raise DatabaseSafetyError('Unbekannte Inventory-Schemaversion.')
        version = versions[0][1]
        expected = set(BASE_TABLES)
        for introduced, added in ADDITIONAL_TABLES.items():
            if introduced <= version:
                expected.update(added)
        if not expected <= set(tables):
            raise DatabaseSafetyError('Inventory-Tabellen fehlen; Backup prüfen.')
        for introduced, changes in MIGRATED_COLUMNS.items():
            if introduced <= version:
                for table, required in changes.items():
                    if not required <= columns.get(table, set()):
                        raise DatabaseSafetyError('Inventory-Migration unvollständig; Backup prüfen.')

    # A view, foreign key or trigger can have side effects outside this schema.
    foreign_keys = connection.execute(text('''SELECT COUNT(*)
        FROM information_schema.KEY_COLUMN_USAGE
        WHERE TABLE_SCHEMA=DATABASE() AND REFERENCED_TABLE_SCHEMA IS NOT NULL
          AND REFERENCED_TABLE_SCHEMA<>DATABASE()''')).scalar_one()
    if foreign_keys:
        raise DatabaseSafetyError('Datenbankübergreifende Fremdschlüssel erkannt.')
    triggers = connection.execute(text('''SELECT COUNT(*) FROM information_schema.TRIGGERS
        WHERE TRIGGER_SCHEMA=DATABASE()''')).scalar_one()
    if triggers:
        raise DatabaseSafetyError('Unerwartete Datenbanktrigger erkannt.')


def verify_database(connection):
    """Fail closed before any schema change. All statements here are read-only."""
    database, account, role = connection.execute(text('SELECT DATABASE(), CURRENT_USER(), CURRENT_ROLE()')).one()
    if (database != DEFAULT_DATABASE or not account
            or account.rsplit('@', 1)[0].lower() in ('root', '', 'service')):
        raise DatabaseSafetyError('Nur die eigene Inventory-Datenbank mit separatem Benutzer ist zulässig.')
    if role and str(role).upper() != 'NONE':
        raise DatabaseSafetyError('Aktive MariaDB-Rollen werden aus Sicherheitsgründen nicht unterstützt.')

    grants = [row[0] for row in connection.execute(text('SHOW GRANTS FOR CURRENT_USER'))]
    check_grants(grants)

    # MariaDB interprets unescaped underscores in grants as wildcards.
    # The official addon uses conventional database grants. Additionally check
    # actual visible databases so matching *existing* foreign schemas are refused.
    visible = {row[0] for row in connection.execute(text('SHOW DATABASES'))}
    if visible - {DEFAULT_DATABASE, 'information_schema'}:
        raise DatabaseSafetyError('Weitere Datenbanken sichtbar; getrennten Benutzer verwenden.')
    verify_structure(connection)
