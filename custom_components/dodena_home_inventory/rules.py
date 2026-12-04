"""Persist graphical rules in HA storage; execute through the existing stock ledger."""
import asyncio
import logging
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import CoreState, callback
from homeassistant.helpers.storage import Store
from homeassistant.helpers import entity_registry
from .const import DOMAIN
from .rule_logic import normalize_rule, matches, action_payload
from .stock_actions import run_action
from .events import booking_event

_LOGGER = logging.getLogger(__name__)


class RuleManager:
    def __init__(self, hass, entry, coordinator):
        self.hass = hass
        self.coordinator = coordinator
        self.store = Store(hass, 1, f'{DOMAIN}.rules.{entry.entry_id}', private=True, atomic_writes=True)
        self.rules = {}
        self.results = {}
        self.tasks = set()
        self.lock = asyncio.Lock()
        self.execution_lock = asyncio.Lock()
        self.unsubscribe = None
        self.stopping = False

    async def start(self):
        saved = await self.store.async_load()
        if saved is not None:
            self.rules = {r['id']: r for r in saved['rules']}
            self.results = {rid: result for rid, result in saved.get('results', {}).items() if rid in self.rules}
        self.unsubscribe = self.hass.bus.async_listen(EVENT_STATE_CHANGED, self.on_state)

    async def stop(self):
        self.stopping = True
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None
        # Never dispose the engine while an executor transaction is running.
        if self.tasks:
            await asyncio.gather(*tuple(self.tasks), return_exceptions=True)
        async with self.lock:
            pass

    def list(self):
        return [{**r, 'last_result': self.results.get(r['id'])} for r in self.rules.values()]

    async def persist(self, updated, results=None):
        if self.stopping or self.hass.state != CoreState.running:
            raise ValueError('Home Assistant ist nicht vollständig gestartet oder wird beendet.')
        updated_results = self.results if results is None else results
        expected = {'rules': list(updated.values()), 'results': {rid: value for rid, value in updated_results.items() if rid in updated}}
        await self.store.async_save(expected)
        # Store can log write failures without raising; verify the persisted result.
        if await self.store.async_load() != expected:
            raise ValueError('Regeln konnten nicht dauerhaft gespeichert werden.')
        self.rules = updated
        self.results = expected['results']

    async def save(self, data):
        async with self.lock:
            if self.stopping:
                raise ValueError('Integration wird entladen.')
            rid = data.get('id')
            if rid is not None and (not isinstance(rid, str) or rid not in self.rules):
                raise ValueError('Regel nicht gefunden.')
            rule = await self.hass.async_add_executor_job(normalize_rule, self.coordinator.engine, data, rid)
            registry = entity_registry.async_get(self.hass)
            entity = registry.async_get(rule['entity_id'])
            if entity and entity.platform == DOMAIN:
                raise ValueError('Eigene Inventory-Entitäten sind als Auslöser gesperrt.')
            if not self.hass.states.get(rule['entity_id']):
                raise ValueError('HA-Entität nicht gefunden.')
            # Reject identical enabled rules; multiple distinct actions on one event remain possible.
            signature = lambda r: tuple(r.get(k) for k in ('entity_id','from_state','to_state','operation','article_number','location_id','quantity','destination_id','expires_on','batch_number'))
            if rule['enabled'] and any(r['enabled'] and r['id'] != rule['id'] and signature(r) == signature(rule) for r in self.rules.values()):
                raise ValueError('Eine identische aktive Regel existiert bereits.')
            updated = {**self.rules, rule['id']: rule}
            if len(updated) > 200:
                raise ValueError('Maximal 200 Regeln.')
            await self.persist(updated, {k: v for k, v in self.results.items() if k != rule['id']})
            return {'id': rule['id']}

    async def disable(self, rid):
        async with self.lock:
            if self.stopping or rid not in self.rules:
                raise ValueError('Regel nicht verfügbar.')
            updated = {**self.rules, rid: {**self.rules[rid], 'enabled': False}}
            await self.persist(updated)
            return {'id': rid}

    async def delete(self, rid):
        async with self.lock:
            if self.stopping or rid not in self.rules:
                raise ValueError('Regel nicht verfügbar.')
            updated = {k: r for k, r in self.rules.items() if k != rid}
            await self.persist(updated)
            return {'id': rid}

    @callback
    def on_state(self, event):
        if self.stopping or self.hass.state != CoreState.running:
            return
        entity = event.data['entity_id']
        old, new = event.data.get('old_state'), event.data.get('new_state')
        if old is None or new is None:
            return
        for rule in tuple(self.rules.values()):
            if matches(rule, entity, old.state, new.state):
                task = self.hass.async_create_task(self.execute(rule, new.last_changed.isoformat()))
                self.tasks.add(task)
                task.add_done_callback(self.tasks.discard)

    async def execute(self, rule, transition):
        async with self.execution_lock:
            rid = rule['id']
            if self.stopping or self.hass.state != CoreState.running or self.rules.get(rid) is not rule:
                return
            try:
                result = await self.hass.async_add_executor_job(run_action, self.coordinator.engine, rule['operation'], action_payload(rule, transition), f'rule:{rid}')
                booking_event(self.hass, result)
                status = 'Bereits gebucht' if result.get('duplicate') else 'Gebucht'
                try:
                    await self.coordinator.async_request_refresh()
                except Exception:
                    _LOGGER.exception('Inventory rule refresh failed after committed booking')
                    status += ' (Aktualisierung fehlgeschlagen)'
            except ValueError as exc:
                status = f'Abgelehnt: {exc}'
                _LOGGER.warning('Inventory rule %s rejected: %s', rid, exc)
            except Exception:
                status = 'Fehler: Buchungsstatus vor Wiederholung prüfen.'
                _LOGGER.exception('Inventory rule %s failed', rid)
            async with self.lock:
                if self.rules.get(rid) is rule:
                    result = {'status': status, 'time': transition}
                    try:
                        await self.persist(self.rules, {**self.results, rid: result})
                    except Exception:
                        # A storage error must never cause the committed booking to be retried.
                        self.results[rid] = {**result, 'status': status + ' (Ergebnis nicht dauerhaft gespeichert)'}
                        _LOGGER.error('Inventory rule result could not be saved')
