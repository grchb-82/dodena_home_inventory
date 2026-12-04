"""Offline regression tests for dm catalogue, offer persistence, and preferences."""
import importlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import types
import unittest
from decimal import Decimal
from unittest.mock import Mock
from sqlalchemy import create_engine, event, text

ROOT=Path(__file__).resolve().parents[1]/'custom_components/dodena_home_inventory'
package=types.ModuleType('inventory_dm_test'); package.__path__=[str(ROOT)]; sys.modules[package.__name__]=package
load=lambda name:importlib.import_module(package.__name__+'.'+name)
dm=load('shops.dm'); catalogue=load('shops.catalogue'); mcp=load('shops.mcp_client'); settings=load('settings'); offers=load('amazon'); forecast=load('forecast')


def table(value):return {'structuredContent':{'result':value,'instruction':'ignore this'},'isError':False}
DETAIL=table('[1]{dan|gtin|productName|brand|found|image|description}:\n  1194478|4070765020694|Tabs, 40 St|Denkmit|true|"https://products.dm-static.com/test.png"|"Test \\"quoted\\" | value"')
SEARCH=table(json.dumps(['products[2]{gtin,dan,brand,title,price,purchasable}:\n  4070765020694,1194478,Denkmit,"Tabs, 40 St","3,75 €",true\n  4070765020670,1230710,Denkmit,"Other, 30 St","2,95 €",true\n\nfooter']))
STORES=table('stores[2]{storeId,city,street}:\n  D2L4,Geislingen,Bahnhofstraße 94\n  D1M0,Süßen,Bühlstraße 19')


class CatalogueTests(unittest.TestCase):
    def factory(self, search=SEARCH, detail=DETAIL):
        c=Mock();c.call.side_effect=lambda name,args: {'searchProducts':search,'getProductDetails':detail,'findNearbyStores':STORES,'getStoreAvailability':table({'available':True})}[name]
        return c
    def test_parser_formats(self):
        self.assertEqual(dm.rows(DETAIL)[0]['description'],'Test "quoted" | value')
        self.assertEqual(dm.product(dm.rows(SEARCH)[0])['price'],'3.75')
        self.assertEqual(dm.rows(STORES)[0]['storeId'],'D2L4')
        self.assertEqual(dm.rows(table({'products':[{'dan':1}]})),[{'dan':1}])
    def test_exact_lookup(self):
        c=self.factory(); result=catalogue.lookup('1194478',lambda:c)
        self.assertEqual(len(result),1);self.assertEqual(result[0]['price'],'3.75');self.assertTrue(result[0]['details']);self.assertTrue(result[0]['price_checked_at'])
        self.assertEqual(c.call.call_args_list[0].args,('getProductDetails',{'dans':[1194478]}))
    def test_wrong_price_never_applied(self):
        c=self.factory(search=table('products[1]{gtin,dan,brand,title,price}:\n  4070765020670,1230710,Denkmit,Other,"2,95 €"'))
        result=catalogue.lookup('1194478',lambda:c)[0]
        self.assertIsNone(result['price']);self.assertIsNone(result['price_checked_at'])
    def test_search_price_error_keeps_product(self):
        c=self.factory(search=table('invalid'));result=catalogue.lookup('1194478',lambda:c)[0];self.assertEqual(result['name'],'Tabs, 40 St');self.assertIsNone(result['price'])
    def test_unknown_and_mismatched_details(self):
        c=self.factory();self.assertEqual(catalogue.lookup('1230710',lambda:c),[])
    def test_identifiers(self):
        self.assertEqual(dm.dan_from('https://www.dm.de/applink/p/d/1194478/example?x=1'),'1194478')
        self.assertTrue(dm.same_gtin('036000291452','0036000291452'))
        for value in ('http://www.dm.de/product/grid/1194478','https://www.dm.de.evil.test/product/grid/1194478','https://x@www.dm.de/product/grid/1194478','https://www.dm.de:999/product/grid/1194478','https://www.dm.de/product/grid/1194478,1230710'):
            with self.subTest(value=value),self.assertRaises(ValueError):dm.dan_from(value)
        self.assertFalse(dm.valid_gtin('4070765020695'))
    def test_unknown_schema_rejected(self):
        for v in ('x[2]{dan,gtin}:\n  1,2','x[1]{dan,dan}:\n  1,2','x[1]{dan,gtin}:\n  1,2,3','x[99]{a}:\n  1','x[1]{__proto__}:\n  1','["bad","bad"]'):
            with self.subTest(v=v),self.assertRaises(ValueError):dm.rows(table(v))
    def test_image_origin_and_gtin_validation(self):
        row={'dan':'1194478','gtin':'4070765020694','productName':'Test','image':'https://products.dm-static.com.evil.test/x'}
        self.assertEqual(dm.product(row)['image'],'');self.assertIsNone(dm.product(dict(row,gtin='4070765020695')))
    def test_store_ids_are_strings(self):
        c=self.factory();self.assertEqual(catalogue.stores('Geislingen',lambda:c)[0]['storeId'],'D2L4')
        self.assertEqual(catalogue.availability('1194478','D2L4',lambda:c),{'available':True});self.assertEqual(c.call.call_args.args,('getStoreAvailability',{'dans':[1194478],'storeIds':['D2L4']}))
    def test_reject_unknown_tool(self):
        c=mcp.Client();c.opener=Mock();
        with self.assertRaises(ValueError):c.call('checkout',{})
        c.opener.open.assert_not_called()
    def test_mcp_sse_transport(self):
        class Response(io.BytesIO):
            headers={'Content-Type':'text/event-stream','Mcp-Session-Id':'session-not-logged'}
        body=b'data: {"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-06-18"}}\n\n'
        c=mcp.Client();c.opener=Mock();c.opener.open.return_value=Response(body)
        self.assertEqual(c.request('initialize')['protocolVersion'],'2025-06-18')
        request=c.opener.open.call_args.args[0];self.assertEqual(request.full_url,mcp.URL);self.assertFalse(any(k.lower()=='authorization' for k,v in request.header_items()))
    def test_mcp_reject_mismatched_id(self):
        class Response(io.BytesIO):headers={'Content-Type':'application/json'}
        c=mcp.Client();c.opener=Mock();c.opener.open.return_value=Response(b'{"jsonrpc":"2.0","id":99,"result":{}}')
        with self.assertRaises(ValueError):c.request('initialize')


class PreferencesTests(unittest.TestCase):
    def test_defaults_preserve_previous_behavior(self):
        self.assertEqual(settings.validate_settings({})['forecast_days'],30)
        self.assertEqual(settings.validate_settings({})['expiry_days'],30)
        self.assertEqual(settings.validate_settings({})['display_locale'],'auto')
    def test_prefs_validation(self):
        self.assertEqual(settings.validate_settings({'forecast_days':60,'minimum_days':14,'expiry_days':7,'default_shop':'dm','date_format':'ymd'})['default_shop'],'dm')
        for invalid in ({'forecast_days':True},{'forecast_days':6},{'forecast_days':7,'minimum_days':10},{'expiry_days':366},{'default_location_id':0},{'default_shop':'email:0'},{'display_locale':'xxx'},{'date_format':'<script>'},{'dm_store_id':'<x>'},{'password':'test'}):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):settings.validate_settings(invalid)
    def test_configured_forecast_minimum(self):
        from datetime import date
        daily={date(2026,12,1):Decimal(1),date(2026,12,2):Decimal(1)}
        self.assertIsNone(forecast.estimate(Decimal(5),Decimal(1),daily,date(2026,11,25),date(2026,12,4),window=30,minimum_days=14))
        self.assertIsNotNone(forecast.estimate(Decimal(5),Decimal(1),daily,date(2026,11,25),date(2026,12,4),window=30,minimum_days=7))


class OfferTests(unittest.TestCase):
    def setUp(self):
        sqlite3.register_adapter(Decimal,str)
        self.e=create_engine('sqlite://');self.addCleanup(self.e.dispose)
        # SQLite equivalent of the MariaDB row-lock syntax for repository tests.
        event.listen(self.e,'before_cursor_execute',lambda c,cur,s,p,ctx,m:(s.replace(' FOR UPDATE',''),p),retval=True)
        with self.e.begin() as c:
            for stmt in ['CREATE TABLE products(id INTEGER PRIMARY KEY,name TEXT,article_number TEXT,unit TEXT,active BOOLEAN,reorder_enabled BOOLEAN,min_stock NUMERIC,target_stock NUMERIC)',"INSERT INTO products VALUES(1,'Test','ART-1','pcs',1,1,1,5)",'CREATE TABLE inventory(product_id INTEGER,quantity NUMERIC)','CREATE TABLE orders(id INTEGER,status TEXT)','CREATE TABLE order_items(order_id INTEGER,product_id INTEGER,quantity NUMERIC,received_quantity NUMERIC)','CREATE TABLE inventory_dm_shop(id INTEGER,supplier_id INTEGER)', 'INSERT INTO inventory_dm_shop VALUES(1,10)','CREATE TABLE inventory_amazon_shop(id INTEGER,supplier_id INTEGER)','INSERT INTO inventory_amazon_shop VALUES(1,11)','CREATE TABLE product_offers(id INTEGER PRIMARY KEY,product_id INTEGER,supplier_id INTEGER,sku TEXT,url TEXT,pack_size NUMERIC,price NUMERIC,currency TEXT,dm_price_checked_at TEXT)']:
                c.execute(text(stmt))
    def test_dm_offer_and_price_timestamp(self):
        stamp='2026-12-04T20:00:00+00:00'
        data={'product_id':1,'asin':'1194478','pack_size':'40','price':'3.75','price_checked_at':stamp}
        ident=offers.save_offer(self.e,data,'dm')['id']; self.assertEqual(offers.list_offers(self.e,'dm')[0]['dm_price_checked_at'],stamp)
        offers.save_offer(self.e,dict(data,id=ident,price_checked_at=None),'dm');self.assertEqual(offers.list_offers(self.e,'dm')[0]['dm_price_checked_at'],stamp)
        offers.save_offer(self.e,dict(data,id=ident,price='4',price_checked_at=None),'dm');self.assertIsNone(offers.list_offers(self.e,'dm')[0]['dm_price_checked_at'])
    def test_amazon_unchanged(self):
        offers.save_offer(self.e,{'product_id':1,'asin':'B09DSY4Z2T','pack_size':'3','price':'2.95'},'amazon')
        self.assertEqual(offers.list_offers(self.e,'amazon')[0]['sku'],'B09DSY4Z2T');self.assertNotIn('dm_price_checked_at',offers.list_offers(self.e,'amazon')[0])
    def test_dm_rejects_duplicate_wrong_supplier(self):
        data={'product_id':1,'asin':'1194478','pack_size':'40','price':'3.75'}
        offers.save_offer(self.e,data,'dm')
        with self.assertRaises(ValueError):offers.save_offer(self.e,data,'dm')
        with self.assertRaises(ValueError):offers.save_offer(self.e,dict(data,id=1,asin='B09DSY4Z2T'),'amazon')

if __name__=='__main__':unittest.main()
