"""HA-independent adapter for the native stock actions."""
from decimal import Decimal
from uuid import uuid4
from sqlalchemy import text
from .stock_advanced import book, clean, ident, serial

OPERATIONS = {
    'consume': 'auto_consume', 'restock': 'receipt', 'set_stock': 'set_stock',
    'transfer': 'auto_transfer', 'dispose': 'auto_dispose',
}


def get_stock(engine, data):
    number = clean(data['article_number'], 50)
    with engine.connect() as c:
        product = c.execute(text('SELECT id,unit,article_number FROM products WHERE article_number=:n AND active=TRUE'), {'n': number}).mappings().first()
        if not product:
            raise ValueError('Aktiver Artikel nicht gefunden.')
        params = {'p': product['id']}
        sql = 'SELECT * FROM inventory WHERE product_id=:p'
        if 'location_id' in data:
            params['l'] = ident(data['location_id'])
            if not c.execute(text('SELECT id FROM locations WHERE id=:l'), params).first():
                raise ValueError('Lagerort nicht gefunden.')
            sql += ' AND location_id=:l'
        rows = serial(c.execute(text(sql+' ORDER BY id'), params).mappings())
        return {'article_number': product['article_number'], 'unit': product['unit'],
                'quantity': str(sum((Decimal(str(r['quantity'])) for r in rows), Decimal(0))),
                'lots': rows}


def run_action(engine, name, data, actor):
    """Use exactly the same transaction and journal as the interactive panel."""
    if name == 'get_stock':
        return get_stock(engine, data)
    if name not in OPERATIONS:
        raise ValueError('Ungültige Aktion.')
    payload = dict(data)
    payload.update(operation=OPERATIONS[name], amount=payload.pop('quantity'),
                   event_key=payload.get('event_key') or uuid4().hex)
    return book(engine, payload, actor)
