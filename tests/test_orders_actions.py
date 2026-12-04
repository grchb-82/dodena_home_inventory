"""Order and automation integration tests against an isolated SQLite ledger."""
import importlib,sys,types,unittest
from pathlib import Path
from sqlalchemy import create_engine,text
root=Path(__file__).resolve().parents[1]/'custom_components/dodena_home_inventory'
package=types.ModuleType('inventory_orders_test');package.__path__=[str(root)];sys.modules[package.__name__]=package
orders=importlib.import_module(package.__name__+'.orders')
stock=importlib.import_module(package.__name__+'.stock_advanced')
plan=importlib.import_module(package.__name__+'.replenishment')
actions=importlib.import_module(package.__name__+'.stock_actions')

class OrderActionTest(unittest.TestCase):
 def setUp(self):
    self.e=create_engine('sqlite://');self.addCleanup(self.e.dispose);self.i=0
    with self.e.begin() as c:
      for sql in [
        'CREATE TABLE products(id INTEGER PRIMARY KEY,article_number TEXT,active BOOLEAN,unit TEXT,expiration_tracking BOOLEAN,batch_tracking BOOLEAN,name TEXT,default_location_id INTEGER,reorder_enabled BOOLEAN,min_stock NUMERIC,target_stock NUMERIC)',
        'CREATE TABLE locations(id INTEGER PRIMARY KEY,parent_id INTEGER)',
        'CREATE TABLE inventory(id INTEGER PRIMARY KEY,product_id INTEGER,location_id INTEGER,quantity NUMERIC,expires_on DATE,batch_number TEXT)',
        'CREATE TABLE stock_requests(event_key TEXT PRIMARY KEY,product_id INTEGER,reversed_group TEXT UNIQUE,request_hash TEXT)',
        'CREATE TABLE stock_movements(id INTEGER PRIMARY KEY,product_id INTEGER,location_id INTEGER,inventory_id INTEGER,quantity_delta NUMERIC,reason TEXT,event_key TEXT UNIQUE,actor_id TEXT,operation TEXT,note TEXT,group_key TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP)',
        'CREATE TABLE stock_policies(product_id INTEGER,location_id INTEGER,min_stock NUMERIC,target_stock NUMERIC,PRIMARY KEY(product_id,location_id))',
        'CREATE TABLE suppliers(id INTEGER PRIMARY KEY,name TEXT)',
        'CREATE TABLE product_offers(id INTEGER PRIMARY KEY,product_id INTEGER,supplier_id INTEGER,sku TEXT,pack_size NUMERIC,price NUMERIC,currency TEXT)',
        'CREATE TABLE orders(id INTEGER PRIMARY KEY,supplier_id INTEGER,status TEXT,external_ref TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,ordered_at TEXT,note TEXT,request_key TEXT UNIQUE,request_hash TEXT)',
        'CREATE TABLE order_items(id INTEGER PRIMARY KEY,order_id INTEGER,product_id INTEGER,offer_id INTEGER,location_id INTEGER,quantity NUMERIC,received_quantity NUMERIC DEFAULT 0,pack_size NUMERIC,packs INTEGER,pack_price NUMERIC,sku_snapshot TEXT)',
        'CREATE TABLE order_receipts(event_key TEXT PRIMARY KEY,item_id INTEGER,request_hash TEXT,quantity NUMERIC)',
        "INSERT INTO products VALUES(1,'ART-000001',1,'pcs',1,1,'Filter',1,1,2,6),(2,'ART-000002',1,'pcs',0,0,'Tabs',1,1,2,6)",
        'INSERT INTO locations VALUES(1,NULL),(2,NULL)',"INSERT INTO suppliers VALUES(1,'Shop'),(2,'Other')", "INSERT INTO product_offers VALUES(1,1,1,'A',3,4,'EUR'),(2,2,1,'B',2,5,'EUR')"]: c.execute(text(sql))
 def key(self): self.i+=1;return f'{self.i:032x}'
 def action(self,op,**kw): return stock.book(self.e,dict(article_number='ART-000001',operation=op,event_key=self.key(),**kw),'automation')
 def receipt(self,qty=3,expiry='2027-01-01',batch='A'): return self.action('receipt',amount=qty,expires_on=expiry,batch_number=batch)
 def total(self,lid=1):
    with self.e.connect() as c:return c.execute(text('SELECT COALESCE(SUM(quantity),0) FROM inventory WHERE location_id=:l'),{'l':lid}).scalar_one()
 def order(self,**kw):
    d=dict(event_key=self.key(),supplier_id=1,status='ordered',external_ref='ABC',items=[dict(offer_id=1,product_id=1,sku='A',location_id=1,packs=2,pack_size='3')]);d.update(kw);return d
 def receive(self,**kw):
    d=dict(event_key=self.key(),order_id=1,item_id=1,location_id=1,amount='2',expires_on='2027-01-01',batch_number='X');d.update(kw);return d
 def test_order_partial_full_and_duplicate(self):
    d=self.order();self.assertEqual(orders.create_order(self.e,d)['id'],1);self.assertTrue(orders.create_order(self.e,d)['duplicate']);self.assertEqual(self.total(),0)
    self.assertFalse(any(x['product_id']==1 for x in plan.list_replenishment(self.e)))
    r=self.receive();orders.receive(self.e,r,'user');self.assertTrue(orders.receive(self.e,r,'user')['duplicate']);self.assertEqual(self.total(),2);self.assertEqual(orders.list_orders(self.e)[0]['status'],'partially_received')
    orders.receive(self.e,self.receive(amount='4'),'user');self.assertEqual(self.total(),6);self.assertEqual(orders.list_orders(self.e)[0]['status'],'received')
    with self.assertRaises(ValueError):orders.receive(self.e,self.receive(),'user')
 def test_invalid_receipt_atomic(self):
    orders.create_order(self.e,self.order());
    for kw in [dict(amount='7'),dict(amount='1.0001'),dict(location_id=2),dict(batch_number=''),dict(expires_on='')]:
      with self.assertRaises(ValueError):orders.receive(self.e,self.receive(**kw),'user')
    self.assertEqual(self.total(),0);self.assertEqual(orders.list_orders(self.e)[0]['items'][0]['received_quantity'],0)
 def test_draft_cancel_and_ref(self):
    orders.create_order(self.e,self.order(status='draft'));self.assertTrue(any(x['product_id']==1 for x in plan.list_replenishment(self.e)))
    with self.assertRaises(ValueError):orders.receive(self.e,self.receive(),'user')
    orders.change_status(self.e,dict(order_id=1,status='ordered'));orders.change_status(self.e,dict(order_id=1,status='shipped'))
    with self.assertRaises(ValueError):orders.create_order(self.e,self.order())
    orders.receive(self.e,self.receive(),'user');orders.change_status(self.e,dict(order_id=1,status='cancelled'));self.assertEqual(self.total(),2);self.assertTrue(any(x['product_id']==1 for x in plan.list_replenishment(self.e)))
 def test_stale_offer_rejected(self):
    for item in [dict(offer_id=1,product_id=1,sku='A',location_id=1,packs=2,pack_size='4'),dict(offer_id=1,product_id=1,sku='A',location_id=99,packs=2,pack_size='3'),dict(offer_id=1,product_id=1,sku='A',location_id=1,packs=0,pack_size='3')]:
      with self.assertRaises(ValueError):orders.create_order(self.e,self.order(items=[item]))
    self.assertEqual(orders.list_orders(self.e),[])
 def test_fefo_transfer_and_consume(self):
    self.receipt(3,'2027-02-01','B');self.receipt(2,'2027-01-01','A');self.action('auto_transfer',amount='3',destination_id=2);self.assertEqual(self.total(2),3);self.assertEqual(self.total(),2)
    with self.e.connect() as c:self.assertEqual([tuple(r) for r in c.execute(text('SELECT batch_number,quantity FROM inventory WHERE location_id=2 ORDER BY expires_on'))],[('A',2),('B',1)])
    self.action('auto_consume',location_id=2,amount='3');self.assertEqual(self.total(2),0)
    with self.assertRaises(ValueError):self.action('auto_consume',amount='3')
    self.assertEqual(self.total(),2)
 def test_absolute_set_and_ambiguous_lot(self):
    self.receipt();self.receipt(2,'2027-02-01','B')
    with self.assertRaises(ValueError):self.action('set_stock',amount='0')
    self.action('set_stock',inventory_id=1,amount='1',expected='3');self.assertEqual(self.total(),3)
    with self.assertRaises(ValueError):self.action('set_stock',inventory_id=1,amount='0',expected='3')
    stock.book(self.e,dict(article_number='ART-000002',operation='set_stock',amount='4',event_key=self.key()),'automation');self.assertEqual(self.total(),7)
 def test_receipt_reversal_protected(self):
    orders.create_order(self.e,self.order());r=self.receive();orders.receive(self.e,r,'user')
    with self.assertRaises(ValueError):self.action('reverse',group_key=r['event_key'])
    self.assertEqual(self.total(),2)
 def test_local_pending_correct_building(self):
    stock.save_policy(self.e,dict(product_id=1,location_id=1,min_stock='2',target_stock='6'));stock.save_policy(self.e,dict(product_id=1,location_id=2,min_stock='2',target_stock='4'));orders.create_order(self.e,self.order());x=next(x for x in plan.list_replenishment(self.e) if x['product_id']==1);self.assertEqual(x['need'],'4');self.assertFalse(x['blocked'])

 def test_native_action_adapter(self):
    d=dict(article_number='ART-000001',quantity='5',expires_on='2027-01-01',batch_number='X',event_key=self.key())
    actions.run_action(self.e,'restock',d,'automation');self.assertTrue(actions.run_action(self.e,'restock',d,'automation')['duplicate'])
    with self.assertRaises(ValueError):actions.run_action(self.e,'restock',dict(d,quantity='4'),'automation')
    actions.run_action(self.e,'consume',dict(article_number='ART-000001',quantity='2'),'automation')
    actions.run_action(self.e,'transfer',dict(article_number='ART-000001',quantity='1',destination_id=2),'automation')
    actions.run_action(self.e,'dispose',dict(article_number='ART-000001',quantity='1',location_id=2),'automation')
    r=actions.run_action(self.e,'get_stock',dict(article_number='ART-000001'),'automation');self.assertEqual(r['quantity'],'2');self.assertEqual(len(r['lots']),2)
    r=actions.run_action(self.e,'get_stock',dict(article_number='ART-000001',location_id=2),'automation');self.assertEqual(r['quantity'],'0')
    actions.run_action(self.e,'set_stock',dict(article_number='ART-000001',quantity='6',expected='2'),'automation');self.assertEqual(self.total(),6)
    with self.assertRaises(ValueError):actions.run_action(self.e,'get_stock',dict(article_number='ART-000001',location_id=99),'automation')
 def test_missing_default_and_stale_empty(self):
    with self.e.begin() as c:c.execute(text('UPDATE products SET default_location_id=NULL WHERE id=2'))
    with self.assertRaises(ValueError):actions.run_action(self.e,'restock',dict(article_number='ART-000002',quantity='3'),'automation')
    with self.assertRaises(ValueError):actions.run_action(self.e,'set_stock',dict(article_number='ART-000002',quantity='2',location_id=1,expected='1'),'automation')
    self.assertEqual(self.total(),0)

 def test_changed_offer_and_reference(self):
    with self.assertRaises(ValueError):orders.create_order(self.e,self.order(items=[dict(offer_id=1,product_id=2,sku='A',location_id=1,packs=1,pack_size='3')]))
    orders.create_order(self.e,self.order(status='draft',external_ref=''))
    orders.change_status(self.e,dict(order_id=1,status='ordered',external_ref='REF-123',note='confirmed'))
    self.assertEqual(orders.list_orders(self.e)[0]['external_ref'],'REF-123')
    with self.assertRaises(ValueError):orders.create_order(self.e,self.order(external_ref='REF-123'))

 def test_fractional_native_actions_and_receipt(self):
    article = 'ART-000002'
    actions.run_action(self.e, 'restock', dict(article_number=article, quantity='2,5'), 'automation')
    actions.run_action(self.e, 'consume', dict(article_number=article, quantity='0.25'), 'automation')
    actions.run_action(self.e, 'transfer', dict(article_number=article, quantity='0,5', destination_id=2), 'automation')
    actions.run_action(self.e, 'dispose', dict(article_number=article, quantity='0.125', location_id=2), 'automation')
    self.assertEqual(self.total(), 1.75)
    self.assertEqual(self.total(2), 0.375)
    actions.run_action(self.e, 'set_stock', dict(article_number=article, quantity='1,125', expected='1.75'), 'automation')
    self.assertEqual(self.total(), 1.125)
    self.assertEqual(float(actions.run_action(self.e, 'get_stock', dict(article_number=article), 'automation')['quantity']), 1.5)
    orders.create_order(self.e, self.order())
    orders.receive(self.e, self.receive(amount='0,25'), 'user')
    self.assertEqual(orders.list_orders(self.e)[0]['items'][0]['received_quantity'], 0.25)
    self.assertEqual(self.total(), 1.375)
