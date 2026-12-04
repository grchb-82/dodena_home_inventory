"""Replenishment domain and read-only SQL tests."""
import importlib.util
from pathlib import Path
import unittest
from sqlalchemy import create_engine, text

spec = importlib.util.spec_from_file_location('replenishment', Path(__file__).resolve().parents[1]/'custom_components/dodena_home_inventory/replenishment.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.product = dict(id=1, name='Filter', article_number='ART-1', unit='pcs', active=True, reorder_enabled=True, min_stock='2', target_stock='10')
        self.locations = [dict(id=1,parent_id=None),dict(id=2,parent_id=1),dict(id=3,parent_id=None),dict(id=4,parent_id=3)]
        self.offers = [dict(id=1,product_id=1,pack_size='6',price='8.00'),dict(id=2,product_id=1,pack_size='4',price='3.00'),dict(id=3,product_id=1,pack_size='10',price=None)]

    def plan(self, lots=(), policies=(), pending=(), offers=None):
        return m.plan([self.product],self.locations,lots,policies,pending,self.offers if offers is None else offers)

    def lot(self,location,qty): return dict(product_id=1,location_id=location,quantity=qty)
    def rule(self,location,mn,mx): return dict(product_id=1,location_id=location,min_stock=mn,target_stock=mx)
    def incoming(self,qty): return [dict(product_id=1,quantity=qty)]

    def test_global_threshold_and_pack_rounding(self):
        x=self.plan([self.lot(2,2)])[0]
        self.assertEqual(x['need'],'8')
        self.assertEqual([(o['id'],o['packs']) for o in x['options']],[(2,2),(1,2),(3,1)])
        self.assertEqual(x['options'][0]['total_price'],'6.00')
        self.assertEqual(self.plan([self.lot(2,3)]),[])

    def test_pending_global(self):
        self.assertEqual(self.plan([self.lot(2,1)],pending=self.incoming(2)),[])
        self.assertEqual(self.plan(pending=self.incoming(2))[0]['need'],'8')

    def test_independent_buildings(self):
        x=self.plan([self.lot(2,10)],[self.rule(1,2,6),self.rule(3,2,4)])[0]
        self.assertEqual(x['need'],'4'); self.assertEqual(x['scopes'][1]['location_id'],3)

    def test_nested_no_double_count(self):
        x=self.plan([], [self.rule(1,5,10),self.rule(2,2,4)])[0]
        self.assertEqual(x['need'],'10'); self.assertEqual([s['need'] for s in x['scopes']],['4','6'])
        x=self.plan([], [self.rule(1,2,10),self.rule(2,2,4)])[0]
        self.assertEqual(x['need'],'4')

    def test_pending_local_unallocated(self):
        x=self.plan([], [self.rule(1,2,4)], self.incoming(4))[0]
        self.assertTrue(x['blocked']); self.assertEqual(x['need'],'4')

    def test_disabled_and_archived(self):
        self.product['reorder_enabled']=False; self.assertEqual(self.plan(),[])
        self.product['reorder_enabled']=True; self.product['active']=False; self.assertEqual(self.plan(),[])

    def test_zero_and_fractional(self):
        self.product.update(min_stock='0',target_stock='0'); self.assertEqual(self.plan(),[])
        self.product.update(unit='kg',min_stock='0.100',target_stock='0.301')
        x=self.plan([self.lot(2,'0.100')],offers=[dict(id=5,product_id=1,pack_size='0.100',price=None)])[0]
        self.assertEqual(x['need'],'0.201'); self.assertEqual(x['options'][0]['packs'],3)

    def test_no_offer_and_limit(self):
        self.assertEqual(self.plan(offers=[])[0]['options'],[])
        self.product['target_stock']='1000'
        self.assertEqual(self.plan(offers=[dict(id=5,product_id=1,pack_size='1',price='1')])[0]['options'],[])

    def test_fractional_piece_pack_allowed(self):
        x=self.plan(offers=[dict(id=4,product_id=1,pack_size='0.5',price='1')])[0]
        self.assertEqual(x["options"][0]["packs"], 20)

    def test_cycle(self):
        self.locations[0]['parent_id']=2
        with self.assertRaises(ValueError): self.plan()

    def test_actual_amazon_offer_fields(self):
        import sys, types
        root=Path(__file__).resolve().parents[1]/'custom_components/dodena_home_inventory'
        package=types.ModuleType('inventory_offer_test'); package.__path__=[str(root)];sys.modules[package.__name__]=package
        import importlib
        am=importlib.import_module(package.__name__+'.amazon')
        e=create_engine('sqlite://');self.addCleanup(e.dispose)
        with e.begin() as c:
            for sql in [
                'CREATE TABLE products(id INTEGER,name TEXT,article_number TEXT,unit TEXT,active BOOLEAN,reorder_enabled BOOLEAN,min_stock NUMERIC,target_stock NUMERIC)',
                'CREATE TABLE product_offers(id INTEGER,product_id INTEGER,supplier_id INTEGER,sku TEXT,pack_size NUMERIC,price NUMERIC)',
                'CREATE TABLE inventory(product_id INTEGER,quantity NUMERIC)',
                'CREATE TABLE orders(id INTEGER,status TEXT)',
                'CREATE TABLE order_items(order_id INTEGER,product_id INTEGER,quantity NUMERIC,received_quantity NUMERIC)',
                'CREATE TABLE inventory_amazon_shop(id INTEGER,supplier_id INTEGER)',
                'CREATE TABLE inventory_kaufland_shop(id INTEGER,supplier_id INTEGER)',
                "INSERT INTO products VALUES(1,'Filter','ART-1','pcs',1,1,2,10)",
                "INSERT INTO product_offers VALUES(10,1,20,'B09DSY4Z2T',3,4),(11,1,21,'497189165',4,5)",
                'INSERT INTO inventory_amazon_shop VALUES(1,20)', 'INSERT INTO inventory_kaufland_shop VALUES(1,21)',
            ]: c.execute(text(sql))
        self.assertEqual(am.list_offers(e,'amazon')[0]['supplier_id'],20)
        self.assertEqual(am.list_offers(e,'kaufland')[0]['supplier_id'],21)

    def test_sql_incoming_status_and_no_mutation(self):
        e=create_engine('sqlite://'); self.addCleanup(e.dispose)
        with e.begin() as c:
            for sql in [
                'CREATE TABLE products(id INTEGER,name TEXT,article_number TEXT,unit TEXT,active BOOLEAN,reorder_enabled BOOLEAN,min_stock NUMERIC,target_stock NUMERIC)',
                'CREATE TABLE locations(id INTEGER,parent_id INTEGER)',
                'CREATE TABLE inventory(product_id INTEGER,location_id INTEGER,quantity NUMERIC)',
                'CREATE TABLE stock_policies(product_id INTEGER,location_id INTEGER,min_stock NUMERIC,target_stock NUMERIC)',
                'CREATE TABLE orders(id INTEGER,status TEXT)',
                'CREATE TABLE order_items(order_id INTEGER,product_id INTEGER,quantity NUMERIC,received_quantity NUMERIC,location_id INTEGER)',
                'CREATE TABLE product_offers(id INTEGER,product_id INTEGER,pack_size NUMERIC,price NUMERIC,currency TEXT,supplier_id INTEGER,sku TEXT)',
                "INSERT INTO products VALUES(1,'Filter','ART-1','pcs',1,1,2,10)",
                'INSERT INTO locations VALUES(1,NULL)', 'INSERT INTO inventory VALUES(1,1,1)',
                "INSERT INTO orders VALUES(1,'partially_received'),(2,'draft'),(3,'cancelled'),(4,'received')",
                'INSERT INTO order_items VALUES(1,1,3,2,1),(2,1,20,0,1),(3,1,20,0,1),(4,1,20,20,1)',
                "INSERT INTO product_offers VALUES(1,1,3,4,'EUR',1,'A'),(2,1,3,1,'USD',2,'B')",
            ]: c.execute(text(sql))
        x=m.list_replenishment(e)[0]
        self.assertEqual(x['pending'],'1'); self.assertEqual(x['need'],'8'); self.assertEqual(x['options'][0]['packs'],3)
        self.assertEqual(len(x['options']),1)
        with e.connect() as c: self.assertEqual(c.execute(text('SELECT quantity FROM inventory')).scalar_one(),1)

if __name__=='__main__': unittest.main()
