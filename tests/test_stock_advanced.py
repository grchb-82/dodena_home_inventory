import importlib, sys, types
from pathlib import Path
import unittest
from sqlalchemy import create_engine,text
root = Path(__file__).resolve().parents[1] / 'custom_components/dodena_home_inventory'
package = types.ModuleType('inventory_stock_test')
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + '.stock_advanced')
class StockTest(unittest.TestCase):
 def setUp(self):
    self.e=create_engine('sqlite://');self.addCleanup(self.e.dispose);self.i=0
    with self.e.begin() as c:
      for sql in ['CREATE TABLE products(id INTEGER PRIMARY KEY,active BOOLEAN,unit TEXT,expiration_tracking BOOLEAN,batch_tracking BOOLEAN,name TEXT)','CREATE TABLE locations(id INTEGER PRIMARY KEY)','CREATE TABLE inventory(id INTEGER PRIMARY KEY,product_id INTEGER,location_id INTEGER,quantity NUMERIC,expires_on DATE,batch_number TEXT)','CREATE TABLE stock_requests(event_key TEXT PRIMARY KEY,product_id INTEGER,reversed_group TEXT UNIQUE,request_hash TEXT)','CREATE TABLE stock_movements(id INTEGER PRIMARY KEY,product_id INTEGER,location_id INTEGER,inventory_id INTEGER,quantity_delta NUMERIC,reason TEXT,event_key TEXT UNIQUE,actor_id TEXT,operation TEXT,note TEXT,group_key TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP)','CREATE TABLE stock_policies(product_id INTEGER,location_id INTEGER,min_stock NUMERIC,target_stock NUMERIC,PRIMARY KEY(product_id,location_id))','INSERT INTO products VALUES(1,1,\'pcs\',1,1,\'Test\')','INSERT INTO locations VALUES(1),(2)']: c.execute(text(sql))
 def book(self,op,**kw):
    self.i+=1; data=dict(operation=op,product_id=1,event_key=f'{self.i:032x}',**kw);m.book(self.e,data,'user');return data
 def receipt(self): return self.book('receipt',location_id=1,amount='5',expires_on='2027-01-01',batch_number='X')
 def lots(self):
    with self.e.connect() as c:return [tuple(r) for r in c.execute(text('SELECT location_id,quantity,expires_on,batch_number FROM inventory ORDER BY id'))]
 def test_transfer_reverse_duplicate(self):
    d=self.receipt();m.book(self.e,d,'user');self.assertEqual(self.lots()[0][1],5)
    t=self.book('transfer',inventory_id=1,destination_id=2,amount='2');self.assertEqual(self.lots(),[(1,3,'2027-01-01','X'),(2,2,'2027-01-01','X')]);self.book('reverse',group_key=t['event_key']);self.assertEqual([x[1] for x in self.lots()],[5,0]);
    with self.assertRaises(ValueError):self.book('reverse',group_key=t['event_key'])
 def test_rollback(self):
    self.receipt()
    for dest in [1,999]:
      with self.assertRaises(ValueError):self.book('transfer',inventory_id=1,destination_id=dest,amount='2')
      self.assertEqual(self.lots()[0][1],5)
    with self.assertRaises(ValueError):self.book('consume',inventory_id=1,amount='6')
 def test_count_stale_and_disposal(self):
    self.receipt();self.book('dispose',inventory_id=1,amount='1')
    with self.assertRaises(ValueError):self.book('count',inventory_id=1,expected='5',amount='2')
    self.book('count',inventory_id=1,expected='4',amount='2');self.assertEqual(self.lots()[0][1],2)
 def test_invalid_receipt(self):
    for args in [dict(amount='1.0001',expires_on='2027-01-01',batch_number='X'),dict(amount='1',expires_on='',batch_number='X'),dict(amount='1',expires_on='2027-01-01',batch_number='')]:
      with self.assertRaises(ValueError):self.book('receipt',location_id=1,**args)
    self.assertEqual(self.lots(),[])
 def test_policy_rollback(self):
    m.save_policy(self.e,dict(product_id=1,location_id=1,min_stock='2',target_stock='5'))
    with self.assertRaises(ValueError):m.save_policy(self.e,dict(product_id=1,location_id=1,min_stock='7',target_stock='5'))
    self.assertEqual(m.details(self.e)['policies'][0]['min_stock'],2)
