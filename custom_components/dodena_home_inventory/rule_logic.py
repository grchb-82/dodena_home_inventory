"""Pure validation and state-transition matching for inventory rules."""
from datetime import date
from hashlib import sha256
import re
from uuid import uuid4
from sqlalchemy import text
from .stock_advanced import clean, ident, qty
from .stock_actions import OPERATIONS

INVALID_STATES = {'unknown', 'unavailable', ''}


def normalize_rule(engine, data, rule_id=None):
    if not isinstance(data, dict):
        raise ValueError('Ungültige Regel.')
    name = clean(data.get('name', ''), 100)
    entity = clean(data.get('entity_id', ''), 255)
    before = clean(data.get('from_state', ''), 255)
    after = clean(data.get('to_state', ''), 255)
    operation = data.get('operation')
    enabled = data.get('enabled', False)
    if not name or not re.fullmatch(r'[a-z0-9_]+\.[a-z0-9_]+', entity):
        raise ValueError('Name und gültige Entität erforderlich.')
    if after in INVALID_STATES or before in {'unknown', 'unavailable'} or before == after:
        raise ValueError('Gültiger, unterschiedlicher Zielzustand erforderlich.')
    if operation not in OPERATIONS or type(enabled) is not bool:
        raise ValueError('Ungültige Aktion oder Aktivierung.')
    number = clean(data.get('article_number', ''), 50)
    with engine.connect() as c:
        p = c.execute(text('SELECT * FROM products WHERE article_number=:n AND active=TRUE'), {'n': number}).mappings().first()
        if not p:
            raise ValueError('Aktiver Artikel nicht gefunden.')
        def location(value):
            value = ident(value)
            if not c.execute(text('SELECT id FROM locations WHERE id=:i'), {'i': value}).first():
                raise ValueError('Lagerort nicht gefunden.')
            return value
        # Pin the resolved location so a later default change cannot silently redirect a rule.
        loc = location(data['location_id'] if 'location_id' in data else p['default_location_id'])
        amount = qty(data.get('quantity'), p['unit'], zero=operation == 'set_stock')
        payload = {'article_number': number, 'location_id': loc, 'quantity': format(amount.normalize(), 'f'),
                   'note': clean(data.get('note', ''), 800)}
        if operation == 'transfer':
            dest = location(data.get('destination_id'))
            if dest == loc:
                raise ValueError('Quelle und Ziel müssen verschieden sein.')
            payload['destination_id'] = dest
        if operation == 'restock':
            expiry = clean(data.get('expires_on', ''), 10)
            batch = clean(data.get('batch_number', ''), 100)
            if expiry:
                expiry = date.fromisoformat(expiry).isoformat()
            if p['expiration_tracking'] and not expiry:
                raise ValueError('MHD erforderlich.')
            if p['batch_tracking'] and not batch:
                raise ValueError('Charge erforderlich.')
            payload.update(expires_on=expiry, batch_number=batch)
    return {'id': rule_id or uuid4().hex, 'name': name, 'entity_id': entity,
            'from_state': before, 'to_state': after, 'enabled': enabled,
            'operation': operation, **payload}


def matches(rule, entity, old, new):
    return (rule['enabled'] and entity == rule['entity_id'] and old is not None and new is not None
            and old not in INVALID_STATES and new not in INVALID_STATES and old != new
            and new == rule['to_state'] and (not rule['from_state'] or old == rule['from_state']))


def action_payload(rule, transition):
    keys = ('article_number', 'location_id', 'quantity', 'destination_id', 'expires_on', 'batch_number')
    data = {k: rule[k] for k in keys if k in rule}
    data['event_key'] = sha256(f"{rule['id']}:{rule['entity_id']}:{transition}".encode()).hexdigest()[:32]
    data['note'] = f"Regel: {rule['name']}" + (f" – {rule['note']}" if rule['note'] else '')
    return data
