"""Rule validation, event matching, persistence and booking against test doubles."""
import asyncio
import importlib
import sys
import types
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch
from sqlalchemy import create_engine, text

root = Path(__file__).resolve().parents[1] / 'custom_components/dodena_home_inventory'
package = types.ModuleType('inventory_rules_test')
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
logic = importlib.import_module(package.__name__ + '.rule_logic')
stock_actions = importlib.import_module(package.__name__ + '.stock_actions')


def mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    return m


class Store:
    def __init__(self, hass, version, key, **kwargs): self.hass = hass; self.key = key
    async def async_load(self): return self.hass.saved.get(self.key)
    async def async_save(self, value):
        if self.hass.fail_save: raise OSError('disk error')
        if not self.hass.silent_fail: self.hass.saved[self.key] = value


fake_modules = {
    'homeassistant': mod('homeassistant'),
    'homeassistant.const': mod('homeassistant.const', EVENT_STATE_CHANGED='state_changed'),
    'homeassistant.core': mod('homeassistant.core', callback=lambda f: f, CoreState=types.SimpleNamespace(running='running', starting='starting', stopping='stopping')),
    'homeassistant.helpers': mod('homeassistant.helpers'),
    'homeassistant.helpers.storage': mod('homeassistant.helpers.storage', Store=Store),
    'homeassistant.helpers.entity_registry': mod('homeassistant.helpers.entity_registry', async_get=lambda hass: hass.registry),
}
with patch.dict(sys.modules, fake_modules):
    manager_module = importlib.import_module(package.__name__ + '.rules')


class RuleTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.e = create_engine('sqlite://')
        self.addCleanup(self.e.dispose)
        with self.e.begin() as c:
            for sql in [
                'CREATE TABLE products(id INTEGER PRIMARY KEY,article_number TEXT,active BOOLEAN,unit TEXT,expiration_tracking BOOLEAN,batch_tracking BOOLEAN,default_location_id INTEGER)',
                'CREATE TABLE locations(id INTEGER PRIMARY KEY)',
                'CREATE TABLE inventory(id INTEGER PRIMARY KEY,product_id INTEGER,location_id INTEGER,quantity NUMERIC,expires_on DATE,batch_number TEXT)',
                'CREATE TABLE stock_requests(event_key TEXT PRIMARY KEY,product_id INTEGER,reversed_group TEXT UNIQUE,request_hash TEXT)',
                'CREATE TABLE stock_movements(id INTEGER PRIMARY KEY,product_id INTEGER,location_id INTEGER,inventory_id INTEGER,quantity_delta NUMERIC,reason TEXT,event_key TEXT UNIQUE,actor_id TEXT,operation TEXT,note TEXT,group_key TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP)',
                "INSERT INTO products VALUES(1,'ART-1',1,'pcs',0,0,1),(2,'ART-2',1,'pcs',1,1,1),(3,'ART-3',0,'pcs',0,0,1)",
                'INSERT INTO locations VALUES(1),(2)',
                'INSERT INTO inventory VALUES(1,1,1,5,NULL,NULL)',
            ]: c.execute(text(sql))
        self.hass = types.SimpleNamespace(saved={}, fail_save=False, silent_fail=False, state='running',
            registry=types.SimpleNamespace(async_get=lambda eid: types.SimpleNamespace(platform='dodena_home_inventory') if eid=='sensor.own' else None),
            states={'binary_sensor.machine': object(), 'sensor.own': object()}, async_create_task=asyncio.create_task)
        self.callback = None
        def listen(event, callback):
            self.callback = callback
            return lambda: setattr(self, 'callback', None)
        self.hass.bus = types.SimpleNamespace(async_listen=listen, async_fire=lambda *args, **kwargs: None)
        async def executor(fn, *args): return fn(*args)
        self.hass.async_add_executor_job = executor
        async def refresh(): self.refreshes += 1
        self.refreshes = 0
        self.coord = types.SimpleNamespace(engine=self.e, async_request_refresh=refresh)
        self.entry = types.SimpleNamespace(entry_id='entry')
        self.m = manager_module.RuleManager(self.hass, self.entry, self.coord)
        await self.m.start()
        self.addAsyncCleanup(self.m.stop)

    def data(self, **kw):
        return dict({'name':'Machine','entity_id':'binary_sensor.machine','from_state':'off','to_state':'on',
                     'operation':'consume','article_number':'ART-1','quantity':'1','enabled':True}, **kw)

    def stock(self):
        with self.e.connect() as c: return c.execute(text('SELECT quantity FROM inventory WHERE id=1')).scalar_one()

    def fire(self, old, new, *, stamp=1, entity='binary_sensor.machine'):
        t = datetime(2026, 12, 3, 12, 0, stamp, tzinfo=timezone.utc)
        state = lambda value: types.SimpleNamespace(state=value,last_changed=t) if value is not None else None
        self.callback(types.SimpleNamespace(data={'entity_id':entity,'old_state':state(old),'new_state':state(new)}))

    async def drain(self):
        if self.m.tasks: await asyncio.gather(*tuple(self.m.tasks))

    async def test_real_ledger_and_duplicate(self):
        rid = (await self.m.save(self.data()))['id']
        self.fire('off','on'); self.fire('off','on'); await self.drain()
        self.assertEqual(self.stock(),4)
        self.assertEqual(self.m.results[rid]['status'],'Bereits gebucht')
        self.fire('off','on',stamp=2); await self.drain()
        self.assertEqual(self.stock(),3)
        with self.e.connect() as c:
            self.assertEqual(c.execute(text('SELECT actor_id FROM stock_movements LIMIT 1')).scalar_one(),'rule:'+rid)

    async def test_ignored_events_and_disabled(self):
        await self.m.save(self.data())
        for old,new in [(None,'on'),('on','on'),('unknown','on'),('unavailable','on'),('off','unknown'),('idle','on'),('off',None)]: self.fire(old,new)
        self.fire('off','on',entity='binary_sensor.other')
        self.hass.state='starting';self.fire('off','on');self.hass.state='running'
        await self.drain();self.assertEqual(self.stock(),5)
        rid=next(iter(self.m.rules));await self.m.disable(rid);self.fire('off','on');await self.drain();self.assertEqual(self.stock(),5)

    async def test_persistence_and_failure(self):
        rid=(await self.m.save(self.data(enabled=False)))['id']
        self.hass.fail_save=True
        with self.assertRaises(OSError): await self.m.save(self.data(id=rid))
        self.assertFalse(self.m.rules[rid]['enabled'])
        self.hass.fail_save=False
        self.hass.silent_fail=True
        with self.assertRaises(ValueError): await self.m.save(self.data(id=rid))
        self.assertFalse(self.m.rules[rid]['enabled'])
        self.hass.silent_fail=False
        await self.m.stop();other=manager_module.RuleManager(self.hass,self.entry,self.coord);await other.start()
        self.addAsyncCleanup(other.stop)
        self.assertFalse(other.list()[0]['enabled']);self.assertEqual(other.list()[0]['location_id'],1)
        await other.delete(rid);self.assertEqual(other.list(),[])

    async def test_last_result_survives_reload(self):
        rid = (await self.m.save(self.data()))['id']
        self.fire('off','on'); await self.drain()
        original = dict(self.m.results[rid])
        await self.m.stop()
        other = manager_module.RuleManager(self.hass, self.entry, self.coord)
        await other.start(); self.addAsyncCleanup(other.stop)
        self.assertEqual(other.list()[0]['last_result'], original)
        await other.delete(rid)
        self.assertEqual(self.hass.saved[other.store.key]['results'], {})

    async def test_result_storage_failure_does_not_repeat_stock(self):
        rid = (await self.m.save(self.data()))['id']
        self.hass.silent_fail = True
        self.fire('off','on'); await self.drain()
        self.assertEqual(self.stock(), 4)
        self.assertIn('nicht dauerhaft gespeichert', self.m.results[rid]['status'])
        self.hass.silent_fail = False
        self.fire('off','on'); await self.drain()
        self.assertEqual(self.stock(), 4)
        self.assertEqual(self.m.results[rid]['status'], 'Bereits gebucht')

    async def test_bad_rule_validation(self):
        for changes in [dict(quantity='1.0001'),dict(quantity='0'),dict(location_id=0),dict(location_id=99),dict(article_number='ART-3'),dict(entity_id='invalid'),dict(entity_id='sensor.own'),dict(entity_id='sensor.missing'),dict(to_state='unknown'),dict(from_state='on'),dict(operation='get_stock'),dict(enabled='false'),dict(operation='transfer',destination_id=1),dict(operation='restock',article_number='ART-2')]:
            with self.subTest(changes=changes), self.assertRaises(ValueError): await self.m.save(self.data(**changes))
        self.assertEqual(self.m.list(),[])
        await self.m.save(self.data())
        with self.assertRaises(ValueError): await self.m.save(self.data(name='duplicate',quantity='1.0'))

    async def test_failed_booking_no_retry(self):
        rid=(await self.m.save(self.data(quantity='6')))['id']
        self.fire('off','on');await self.drain()
        self.assertEqual(self.stock(),5);self.assertTrue(self.m.results[rid]['status'].startswith('Abgelehnt'))

    async def test_disable_queued_and_unload(self):
        rid=(await self.m.save(self.data()))['id']
        async with self.m.execution_lock:
            self.fire('off','on');await self.m.disable(rid)
        await self.drain();self.assertEqual(self.stock(),5)
        await self.m.stop();self.assertIsNone(self.callback)

    async def test_payload_operations(self):
        for operation, extra in [('transfer',{'destination_id':2}),('restock',{'article_number':'ART-2','expires_on':'2027-01-01','batch_number':'A'}),('set_stock',{'quantity':'0'}),('dispose',{})]:
            rule=logic.normalize_rule(self.e,self.data(operation=operation,**extra))
            payload=logic.action_payload(rule,'stamp')
            self.assertEqual(len(payload['event_key']),32)
            self.assertEqual(payload,logic.action_payload(rule,'stamp'))
            self.assertNotEqual(payload['event_key'],logic.action_payload(rule,'next')['event_key'])
            for k,v in extra.items(): self.assertEqual(payload[k],v)

if __name__ == '__main__': unittest.main()
