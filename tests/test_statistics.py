"""Statistics and forecasting from a real in-memory ledger; no HA required."""
import importlib
import sys
import types
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1] / 'custom_components/dodena_home_inventory'
package = types.ModuleType('inventory_statistics_test')
package.__path__ = [str(ROOT)]
sys.modules[package.__name__] = package
stats = importlib.import_module(package.__name__ + '.statistics')
forecast = importlib.import_module(package.__name__ + '.forecast')
stock = importlib.import_module(package.__name__ + '.stock')
plan = importlib.import_module(package.__name__ + '.replenishment')


class StatisticsTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://')
        self.addCleanup(self.engine.dispose)
        self.now = datetime(2026, 12, 4, 18, tzinfo=timezone.utc)
        statements = [
            'CREATE TABLE products(id INTEGER PRIMARY KEY,name TEXT,article_number TEXT,unit TEXT,active BOOLEAN,reorder_enabled BOOLEAN,category_id INTEGER,default_location_id INTEGER,min_stock NUMERIC,target_stock NUMERIC)',
            'CREATE TABLE locations(id INTEGER PRIMARY KEY,name TEXT,parent_id INTEGER)',
            'CREATE TABLE categories(id INTEGER PRIMARY KEY,name TEXT,parent_id INTEGER)',
            'CREATE TABLE inventory(product_id INTEGER,location_id INTEGER,quantity NUMERIC,expires_on TEXT)',
            'CREATE TABLE stock_policies(product_id INTEGER,location_id INTEGER,min_stock NUMERIC,target_stock NUMERIC)',
            'CREATE TABLE stock_requests(reversed_group TEXT)',
            'CREATE TABLE stock_movements(id INTEGER PRIMARY KEY,product_id INTEGER,location_id INTEGER,quantity_delta NUMERIC,operation TEXT,reason TEXT,group_key TEXT,created_at TEXT)',
            'CREATE TABLE product_offers(id INTEGER PRIMARY KEY,product_id INTEGER,supplier_id INTEGER,sku TEXT,pack_size NUMERIC,price NUMERIC,currency TEXT)',
            'CREATE TABLE suppliers(id INTEGER PRIMARY KEY,name TEXT)',
            'CREATE TABLE orders(id INTEGER PRIMARY KEY,supplier_id INTEGER,status TEXT,ordered_at TEXT,created_at TEXT)',
            'CREATE TABLE order_items(order_id INTEGER,product_id INTEGER,location_id INTEGER,quantity NUMERIC,received_quantity NUMERIC,pack_price NUMERIC,pack_size NUMERIC)',
            "INSERT INTO categories VALUES(1,'Haushalt',NULL),(2,'Filter',1),(3,'Andere',NULL)",
            "INSERT INTO locations VALUES(1,'Haus',NULL),(2,'Küche',1),(3,'Ferienhaus',NULL)",
            "INSERT INTO products VALUES(1,'Tabletten','ART-1','pcs',1,1,2,2,2.25,10.5),(2,'Reiniger','ART-2','l',1,1,3,3,1,4),(3,'Archiviert','ART-3','pcs',0,1,2,2,1,4),(4,'Ohne Nachbestellung','ART-4','pcs',1,0,2,3,2,6)",
            "INSERT INTO inventory VALUES(1,2,2,'2026-12-03'),(2,3,3,'2026-12-10'),(3,2,8,NULL),(4,3,1,NULL)",
            "INSERT INTO product_offers VALUES(1,1,1,'sku',2,3,'EUR'),(2,1,1,'sku2',4,4,'EUR'),(3,2,1,'usd',1,1,'USD')",
            "INSERT INTO suppliers VALUES(1,'Händler A'),(2,'Händler B')",
            "INSERT INTO orders VALUES(1,1,'ordered','2026-12-02 12:00:00','2026-12-01 10:00:00'),(2,1,'draft',NULL,'2026-12-02 12:00:00'),(3,2,'cancelled','2026-12-02 13:00:00','2026-12-02 13:00:00'),(4,2,'received','2026-12-03 12:00:00','2026-12-03 12:00:00'),(5,1,'received','2026-11-29 12:00:00','2026-11-29 12:00:00')",
            'INSERT INTO order_items VALUES(1,1,2,4,0,6,2),(2,1,2,100,0,1,1),(3,1,2,10,2,10,5),(4,2,3,3,3,NULL,1),(5,1,2,2,2,6,2)',
            "INSERT INTO stock_requests VALUES('reversed')",
            # Earlier receipt establishes history. UTC 23:30 is next day in Berlin.
            "INSERT INTO stock_movements VALUES(1,1,2,5,'receipt',NULL,'a','2026-11-01 12:00:00'),(2,1,2,-0.5,'consume',NULL,'b','2026-12-01 23:30:00'),(3,1,2,-0.25,NULL,'Verbrauch',NULL,'2026-12-03 10:00:00'),(4,1,2,-1,'consume',NULL,'reversed','2026-12-03 12:00:00'),(5,1,2,1,'reverse',NULL,'counter','2026-12-03 14:00:00'),(6,1,2,-0.25,'dispose',NULL,'dispose','2026-12-03 16:00:00'),(7,1,2,-2,'transfer',NULL,'transfer','2026-12-04 10:00:00'),(8,1,3,2,'transfer',NULL,'transfer','2026-12-04 10:00:00'),(9,3,2,-1,'consume',NULL,'archive','2026-12-03 12:00:00')",
        ]
        with self.engine.begin() as conn:
            for sql in statements:
                conn.execute(text(sql))

    def read(self, **filters):
        return stats.get_statistics(self.engine, {'start':'2026-12-01','end':'2026-12-04',**filters}, 'Europe/Berlin', self.now)

    def test_global_limits_and_pending(self):
        row = next(r for r in stock.list_stock(self.engine) if r['id'] == 1)
        self.assertEqual(Decimal(str(row['min_stock'])), Decimal('2.25'))
        self.assertEqual(Decimal(str(row['target_stock'])), Decimal('10.5'))
        with self.engine.connect() as conn:
            all_plans = plan.read_plan(conn, include_all=True)
            active = next(p for p in all_plans if p['product_id'] == 1)
            self.assertEqual(Decimal(active['scopes'][0]['min_stock']), Decimal('2.25'))
            self.assertEqual(Decimal(active['need']), Decimal(0))  # pending 4 suppresses reorder
            disabled = next(p for p in all_plans if p['product_id'] == 4)
            self.assertEqual(Decimal(disabled['need']), Decimal(0))
            self.assertNotIn(4, [p['product_id'] for p in plan.read_plan(conn)])

    def test_consumption_timezones_reversal_and_forecast(self):
        result = self.read(product_id=1)
        item = result['articles'][0]
        self.assertEqual(Decimal(item['consumption']), Decimal('0.75'))
        self.assertEqual(Decimal(result['series'][1]['consumption']), Decimal('0.5'))  # local Dec 2
        self.assertEqual(Decimal(result['series'][2]['consumption']), Decimal('0.25'))
        self.assertEqual(Decimal(result['series'][0]['consumption']), Decimal(0))
        self.assertEqual(item['forecast']['observed_days'], 30)
        self.assertEqual(item['forecast']['days_remaining'], '80.0')
        self.assertEqual(item['forecast']['days_to_minimum'], '0.0')
        self.assertEqual(result['summary']['below_minimum'], 1)
        self.assertEqual(result['summary']['reorder'], 0)
        self.assertEqual(result['summary']['expired'], 1)
        self.assertEqual(result['summary']['estimated_value'], '2.00')

    def test_costs_include_historical_price_and_partial_cancel(self):
        result = self.read()
        self.assertEqual(result['costs']['known_total'], '16.00')
        self.assertEqual(result['costs']['previous_known_total'], '6.00')
        self.assertEqual(result['costs']['unknown_positions'], 1)
        self.assertEqual([r['value'] for r in result['costs']['suppliers']], ['12.00','4.00'])
        self.assertEqual(result['summary']['unknown_value_articles'], 2)
        self.assertEqual(result['summary']['expiring'], 1)
        self.assertEqual(result['summary']['active'], 3)
        self.assertEqual(result['summary']['below_minimum'], 2)

    def test_hierarchy_and_location_specific_policies(self):
        with self.engine.begin() as conn:
            conn.execute(text('INSERT INTO stock_policies VALUES(1,1,3,8)'))
        result = self.read(location_id=1, category_id=1)
        self.assertEqual({a['id'] for a in result['articles']}, {1,3})
        item = next(a for a in result['articles'] if a['id']==1)
        self.assertEqual(Decimal(item['stock']), Decimal(2))
        self.assertEqual(Decimal(item['min_stock']), Decimal(3))
        self.assertEqual(item['forecast']['days_to_minimum'], '0.0')
        self.assertEqual(result['costs']['known_total'], '16.00')
        # A parent policy is not automatically a separate limit for its child.
        child = self.read(location_id=2, product_id=1)['articles'][0]
        self.assertIsNone(child['min_stock'])
        self.assertIsNone(child['forecast']['days_to_minimum'])

    def test_historical_reconstruction_and_no_history(self):
        result = self.read(product_id=1, start='2026-12-01',end='2026-12-03')
        # Transfer within the same global scope does not alter aggregate balance.
        self.assertEqual(Decimal(result['series'][-1]['stock']), Decimal(2))
        self.assertIsNone(self.read(product_id=2)['articles'][0]['forecast'])
        self.assertTrue(all(r['stock'] is None for r in self.read(product_id=2)['series']))

    def test_invalid_filters_and_limit(self):
        for args in ({'location_id':999}, {'category_id':999}, {'product_id':999}, {'start':'2025-01-01'}, {'end':'2026-12-05'}, {'start':'2026-12-04','end':'2026-12-01'}, {'start':"2026-12-01'; DROP TABLE products; --"}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.read(**args)

    def test_no_statistics_mutation(self):
        with self.engine.connect() as conn:
            before = list(conn.execute(text('SELECT * FROM inventory')))
            order_before = list(conn.execute(text('SELECT * FROM orders')))
        self.read()
        with self.engine.connect() as conn:
            self.assertEqual(before, list(conn.execute(text('SELECT * FROM inventory'))))
            self.assertEqual(order_before, list(conn.execute(text('SELECT * FROM orders'))))


class ForecastTest(unittest.TestCase):
    def test_requires_history_and_two_consumption_days(self):
        today = date(2026,12,4)
        day = date(2026,12,1)
        self.assertIsNone(forecast.estimate(Decimal(5),Decimal(2),{day:Decimal(1)},date(2026,11,1),today))
        self.assertIsNone(forecast.estimate(Decimal(5),Decimal(2),{day:Decimal(1),date(2026,12,2):Decimal(1)},day,today))
        self.assertIsNone(forecast.estimate(Decimal(5),None,{day:Decimal(1),today:Decimal(1)},date(2026,11,1),today))

    def test_decimal_zero_days_and_no_minimum(self):
        today = date(2026,12,4)
        daily = {date(2026,12,1):Decimal('0.25'),date(2026,12,2):Decimal('0.25')}
        result = forecast.estimate(Decimal('0.5'),None,daily,date(2026,11,1),today)
        self.assertEqual(result['days_remaining'],'30.0')
        self.assertIsNone(result['days_to_minimum'])


if __name__ == '__main__': unittest.main()
