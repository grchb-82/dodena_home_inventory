"""Regression tests for the three new v0.1.13 modules.

SQLite tests exercise the identifier repository. The MariaDB guard is tested
against explicit simulated metadata; no production server is ever contacted.
"""
import importlib
import sys
import types
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1] / 'custom_components/dodena_home_inventory'
package = types.ModuleType('inventory_identification_test')
package.__path__ = [str(ROOT)]
sys.modules[package.__name__] = package
identifiers = importlib.import_module(package.__name__ + '.identifiers')
quantities = importlib.import_module(package.__name__ + '.quantities')
guard = importlib.import_module(package.__name__ + '.database_guard')
database = importlib.import_module(package.__name__ + '.database')
article_schema = importlib.import_module(package.__name__ + '.article_schema')


class QuantityTests(unittest.TestCase):
    def test_decimal_separators_and_types(self):
        for value in ('0,25', '0.25', 0.25, Decimal('0.250'), ' 0,250 '):
            with self.subTest(value=value):
                self.assertEqual(quantities.decimal_input(value), Decimal('0.25'))
        self.assertEqual(quantities.decimal_input('0'), Decimal(0))
        self.assertEqual(quantities.decimal_input('-0,25', signed=True), Decimal('-.25'))
        self.assertEqual(quantities.decimal_input('99999999999,999'), Decimal('99999999999.999'))

    def test_reject_invalid_values(self):
        for value in ('2,1234', '1,2.3', '1,000,2', '1e3', 'NaN', 'Infinity',
                      '-0.25', '', True, None, '100000000000', ['1']):
            with self.subTest(value=value), self.assertRaises(ValueError):
                quantities.decimal_input(value)
        with self.assertRaises(ValueError):
            quantities.decimal_input('0,0', zero=False)
        with self.assertRaises(ValueError):
            quantities.decimal_input('1,001', places=2)


class IdentificationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://')
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as connection:
            for sql in (
                'CREATE TABLE schema_version (id INTEGER PRIMARY KEY, version INTEGER)',
                'INSERT INTO schema_version VALUES(1,12)',
                'CREATE TABLE products (id INTEGER PRIMARY KEY, barcode TEXT, active BOOLEAN)',
                "INSERT INTO products VALUES(1,'036000291452',TRUE),(2,NULL,TRUE),(3,NULL,FALSE)",
                'CREATE TABLE locations(id INTEGER PRIMARY KEY)',
                'INSERT INTO locations VALUES(1),(2)',
                '''CREATE TABLE identifiers (id INTEGER PRIMARY KEY, kind TEXT, code TEXT,
                    product_id INTEGER, location_id INTEGER, UNIQUE(kind,code),
                    CHECK ((product_id IS NULL) <> (location_id IS NULL)))''',
                'CREATE TABLE inventory(id INTEGER PRIMARY KEY, quantity NUMERIC)',
                'INSERT INTO inventory VALUES(1,2.5)',
            ):
                connection.execute(text(sql))

    def save(self, kind, code, product=None, location=None):
        return identifiers.save_identifier(self.engine, {
            'kind': kind, 'code': code, 'product_id': product, 'location_id': location,
        })

    def test_barcode_validation_and_upc_equivalence(self):
        self.assertEqual(identifiers.normalize_code('barcode', '036000291452'), '0036000291452')
        self.assertEqual(identifiers.normalize_code('barcode', '4006381333931'), '4006381333931')
        self.assertEqual(identifiers.normalize_code('barcode', '96385074'), '96385074')
        for code in ('4006381333932', '96385075', '123', 12345678, '1234-5678', '０３６０００２９１４５２'):
            with self.subTest(code=code), self.assertRaises(ValueError):
                identifiers.normalize_code('barcode', code)

    def test_multiple_codes_and_no_stock_change(self):
        self.save('barcode', '4006381333931', product=1)
        self.save('barcode', '96385074', product=1)
        for code in ('4006381333931', '96385074', '0036000291452', '036000291452'):
            self.assertEqual(identifiers.lookup(self.engine, 'barcode', code)['product_id'], 1)
        self.assertEqual(len(identifiers.list_identifiers(self.engine)), 2)
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text('SELECT quantity FROM inventory')).scalar_one(), 2.5)

    def test_duplicate_barcode_and_legacy_conflict(self):
        with self.assertRaises(ValueError):
            self.save('barcode', '0036000291452', product=2)
        self.save('barcode', '4006381333931', product=1)
        with self.assertRaises(ValueError):
            self.save('barcode', '4006381333931', product=2)
        with self.engine.begin() as connection:
            with self.assertRaises(ValueError):
                identifiers.ensure_barcode_available(connection, '4006381333931', 2)
            with self.assertRaises(ValueError):
                identifiers.ensure_barcode_available(connection, '0036000291452', None)
            identifiers.ensure_barcode_available(connection, '4006381333931', 1)

    def test_qr_generation_nfc_and_namespace(self):
        qr = self.save('qr', '', location=1)
        self.assertEqual(len(qr['code']), 32)
        url = 'https://www.home-assistant.io/tag/' + qr['code']
        self.assertEqual(identifiers.lookup(self.engine, 'qr', url)['location_id'], 1)
        self.assertEqual(identifiers.lookup(self.engine, 'nfc', qr['code'])['location_id'], 1)
        with self.assertRaises(ValueError):
            self.save('nfc', qr['code'], product=2)
        self.save('nfc', 'Tag-2', product=2)
        self.assertEqual(identifiers.lookup(self.engine, 'nfc', 'Tag-2')['product_id'], 2)
        long_tag = 'a' * 100
        self.assertEqual(identifiers.normalize_code('qr', 'https://www.home-assistant.io/tag/' + long_tag), long_tag)
        matrix = identifiers.qr_matrix(qr['code'])
        self.assertGreater(len(matrix), 21)
        self.assertTrue(all(len(row) == len(matrix) for row in matrix))
        self.assertTrue(all(not cell for row in matrix[:4] for cell in row))
        self.assertTrue(any(cell for row in matrix[4:-4] for cell in row))

    def test_invalid_targets_and_injection_strings(self):
        bad = [
            ('barcode', '96385074', None, 1), ('qr', 'tag', 1, 1),
            ('qr', 'tag', None, None), ('qr', 'tag', 3, None),
            ('nfc', 'tag', None, 99), ('nfc', "'; DROP TABLE products;--", 1, None),
            ('qr', 'https://foreign.example/tag/abc', 1, None),
            ('qr', 0, 1, None), ('qr', 'tag', True, None),
            ('unexpected', 'tag', 1, None),
        ]
        for kind, code, product, location in bad:
            with self.subTest(kind=kind, code=code, product=product, location=location), self.assertRaises(ValueError):
                self.save(kind, code, product, location)
        self.assertEqual(identifiers.list_identifiers(self.engine), [])

    def test_archive_delete_and_ambiguous_legacy(self):
        item = self.save('nfc', 'tag1', product=1)
        with self.engine.begin() as connection:
            connection.execute(text('UPDATE products SET active=FALSE WHERE id=1'))
        with self.assertRaises(ValueError):
            identifiers.lookup(self.engine, 'nfc', 'tag1')
        identifiers.delete_identifier(self.engine, {'id': item['id']})
        self.assertEqual(identifiers.list_identifiers(self.engine), [])
        with self.engine.begin() as connection:
            connection.execute(text("UPDATE products SET active=TRUE WHERE id=1"))
            connection.execute(text("UPDATE products SET barcode='0036000291452' WHERE id=2"))
        with self.assertRaises(ValueError):
            identifiers.lookup(self.engine, 'barcode', '036000291452')


class Result:
    """Minimal SQLAlchemy result interface for the read-only MariaDB guard."""
    def __init__(self, rows):
        self.rows = rows

    def __iter__(self):
        return iter(self.rows)

    def one(self):
        if len(self.rows) != 1:
            raise AssertionError('Expected exactly one row')
        return self.rows[0]

    def scalar_one(self):
        return self.one()[0]


class MetadataConnection:
    def __init__(self, version=11):
        self.queries = []
        self.database = guard.DEFAULT_DATABASE
        self.account = 'inventory@%'
        self.role = None
        self.grants = [
            "GRANT USAGE ON *.* TO `inventory`@`%` IDENTIFIED BY PASSWORD 'redacted'",
            "GRANT ALL PRIVILEGES ON `dodena_home_inventory`.* TO `inventory`@`%`",
        ]
        self.visible = ['information_schema', guard.DEFAULT_DATABASE]
        tables = set(guard.BASE_TABLES)
        for level, additions in guard.ADDITIONAL_TABLES.items():
            if level <= version:
                tables.update(additions)
        self.tables = {table: ('BASE TABLE', 'InnoDB') for table in tables}
        self.columns = {table: set(guard.BASE_COLUMNS[table]) for table in tables}
        for level, additions in guard.MIGRATED_COLUMNS.items():
            if level <= version:
                for table, columns in additions.items():
                    self.columns[table].update(columns)
        self.versions = [(1, version)]
        self.foreign_keys = 0
        self.triggers = 0

    def execute(self, statement):
        sql = ' '.join(str(statement).split())
        self.queries.append(sql)
        if not sql.startswith(('SELECT ', 'SHOW ')):
            raise AssertionError('The database guard must never write')
        if sql.startswith('SELECT DATABASE()'):
            return Result([(self.database, self.account, self.role)])
        if sql.startswith('SHOW GRANTS'):
            return Result([(grant,) for grant in self.grants])
        if sql.startswith('SHOW DATABASES'):
            return Result([(schema,) for schema in self.visible])
        if 'FROM information_schema.TABLES' in sql:
            return Result([(name, *properties) for name, properties in self.tables.items()])
        if 'FROM information_schema.COLUMNS' in sql:
            return Result([(table, column) for table, columns in self.columns.items() for column in columns])
        if 'FROM schema_version' in sql:
            return Result(self.versions)
        if 'FROM information_schema.KEY_COLUMN_USAGE' in sql:
            return Result([(self.foreign_keys,)])
        if 'FROM information_schema.TRIGGERS' in sql:
            return Result([(self.triggers,)])
        raise AssertionError(sql)


class DatabaseSafetyTests(unittest.TestCase):
    def test_dedicated_grants_and_versions(self):
        for version in range(1, 14):
            with self.subTest(version=version):
                conn = MetadataConnection(version)
                guard.verify_database(conn)
        conn = MetadataConnection()
        conn.grants[1] = r'GRANT ALL PRIVILEGES ON `dodena\_home\_inventory`.* TO `inventory`@`%`'
        guard.verify_database(conn)
        conn.grants[1] = 'GRANT ' + ', '.join(sorted(guard.REQUIRED_PRIVILEGES)) + ' ON `dodena_home_inventory`.* TO `inventory`@`%`'
        guard.verify_database(conn)

    def test_empty_database_allowed(self):
        conn = MetadataConnection()
        conn.tables.clear()
        conn.columns.clear()
        conn.versions.clear()
        guard.verify_database(conn)

    def test_privileges_rejected(self):
        invalid = [
            'GRANT ALL PRIVILEGES ON *.* TO `inventory`@`%`',
            'GRANT SELECT ON `homeassistant`.* TO `inventory`@`%`',
            'GRANT ALL PRIVILEGES ON `dodena%`.* TO `inventory`@`%`',
            'GRANT ALL PRIVILEGES ON `dodena_home_inventory`.* TO `inventory`@`%` WITH GRANT OPTION',
            'GRANT `some_role` TO `inventory`@`%`',
            'GRANT SELECT ON *.* TO PUBLIC',
            'GRANT ALL PRIVILEGES ON `dodena_home_inventory`.* TO PUBLIC',
            'GRANT PROXY ON ``@`` TO `inventory`@`%` WITH GRANT OPTION',
            'GRANT UNKNOWN ON `dodena_home_inventory`.* TO `inventory`@`%`',
        ]
        for extra in invalid:
            with self.subTest(extra=extra), self.assertRaises(guard.DatabaseSafetyError):
                conn = MetadataConnection()
                conn.grants.append(extra)
                guard.verify_database(conn)
        conn = MetadataConnection()
        conn.grants[1] = 'GRANT SELECT ON `dodena_home_inventory`.* TO `inventory`@`%`'
        with self.assertRaises(guard.DatabaseSafetyError):
            guard.verify_database(conn)

    def test_wrong_user_schema_role_and_visible_database(self):
        for attribute, value in [
            ('database', 'homeassistant'), ('account', 'root@localhost'),
            ('account', 'service@172.30.32.%'), ('account', '@localhost'),
            ('role', 'administrator'), ('visible', ['information_schema', guard.DEFAULT_DATABASE, 'homeassistant']),
            ('visible', ['information_schema', guard.DEFAULT_DATABASE, 'dodenaXhomeXinventory']),
        ]:
            with self.subTest(attribute=attribute, value=value), self.assertRaises(guard.DatabaseSafetyError):
                conn = MetadataConnection()
                setattr(conn, attribute, value)
                guard.verify_database(conn)

    def test_foreign_tables_schema_views_triggers_and_columns(self):
        def invalid(change):
            conn = MetadataConnection()
            change(conn)
            with self.assertRaises(guard.DatabaseSafetyError):
                guard.verify_database(conn)
        invalid(lambda conn: conn.tables.update(states=('BASE TABLE', 'InnoDB')))
        invalid(lambda conn: conn.tables.update(products=('VIEW', None)))
        invalid(lambda conn: conn.tables.update(products=('BASE TABLE', 'MyISAM')))
        invalid(lambda conn: conn.tables.pop('schema_version'))
        invalid(lambda conn: conn.tables.pop('inventory'))
        invalid(lambda conn: conn.columns['products'].remove('unit'))
        invalid(lambda conn: conn.columns['order_items'].remove('location_id'))
        invalid(lambda conn: setattr(conn, 'versions', [(1, 14)]))
        invalid(lambda conn: setattr(conn, 'versions', [(1, 11), (2, 11)]))
        invalid(lambda conn: setattr(conn, 'versions', []))
        invalid(lambda conn: setattr(conn, 'foreign_keys', 1))
        invalid(lambda conn: setattr(conn, 'triggers', 1))

    def test_guard_runs_before_any_ddl(self):
        engine = MagicMock()
        connection = engine.begin.return_value.__enter__.return_value
        with patch.object(database, 'make_engine', return_value=engine), \
             patch.object(database, 'verify_database', side_effect=guard.DatabaseSafetyError('blocked')), \
             self.assertRaises(guard.DatabaseSafetyError):
            database.initialize({})
        connection.execute.assert_not_called()
        engine.dispose.assert_called_once()

    def test_invalid_config_refused_before_driver(self):
        for username, name in [('root', guard.DEFAULT_DATABASE), ('service', guard.DEFAULT_DATABASE), ('ci', 'homeassistant')]:
            with self.subTest(username=username, name=name), self.assertRaises(guard.DatabaseSafetyError):
                database.make_engine({'username': username, 'database': name})
