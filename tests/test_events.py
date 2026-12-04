"""Event edge and duplicate checks; payloads are free of notes and actor data."""
import importlib
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'custom_components/dodena_home_inventory'
package = types.ModuleType('inventory_events_test')
package.__path__ = [str(ROOT)]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + '.events')


def plan(stock='3', need='0', location=None, pending='0'):
    return {'product_id':1,'article_number':'ART-1','name':'Tabletten','unit':'pcs','need':need,'blocked':False,
            'scopes':[{'location_id':location,'stock':stock,'pending':pending,'child_need':'0','min_stock':'2.25','target_stock':'10.5','need':need}]}


class EventTest(unittest.TestCase):
    def test_threshold_edges_and_separate_pending(self):
        high = m.threshold_state([plan()])
        low_pending = m.threshold_state([plan('2.25',pending='10')])
        low_reorder = m.threshold_state([plan('2','8.5')])
        self.assertEqual(m.new_threshold_events(None,low_pending),[])
        self.assertEqual([n for n,_ in m.new_threshold_events(high,low_pending)],['dodena_home_inventory_minimum_reached'])
        self.assertEqual(m.new_threshold_events(low_pending,low_pending),[])
        self.assertEqual([n for n,_ in m.new_threshold_events(low_pending,low_reorder)],['dodena_home_inventory_reorder_needed'])
        self.assertEqual(m.new_threshold_events(low_reorder,high),[])
        self.assertEqual(len(m.new_threshold_events(high,low_reorder)),2)

    def test_local_scope_and_zero_threshold(self):
        p = plan('0','0',location=5)
        self.assertIn((1,5),m.threshold_state([p])[0])
        p['scopes'][0].update(min_stock='0',target_stock='0')
        self.assertEqual(m.threshold_state([p])[0],{})

    def test_booking_event_only_when_actual_change(self):
        events = []
        hass = types.SimpleNamespace(bus=types.SimpleNamespace(async_fire=lambda name,data,context=None: events.append((name,data,context))))
        booking = {'product_id':1,'operation':'consume','changes':[{'location_id':2,'quantity_delta':'-0.25'}]}
        for result in ({'ok':True},{'ok':True,'duplicate':True,'booking':booking},{'booking':{**booking,'changes':[]}}):
            m.booking_event(hass,result)
        self.assertEqual(events,[])
        m.booking_event(hass,{'ok':True,'booking':booking},'context')
        self.assertEqual(events,[('dodena_home_inventory_stock_changed',{**booking,'quantity_delta':'-0.25','location_id':2},'context')])


if __name__ == '__main__': unittest.main()
