"""Delivery addresses on hierarchical inventory locations."""
from sqlalchemy import text


def migrate_delivery(conn):
    conn.execute(text("ALTER TABLE inventory_email_shop ADD COLUMN IF NOT EXISTS customer_number VARCHAR(100) NULL"))
    conn.execute(text("ALTER TABLE locations ADD COLUMN IF NOT EXISTS parent_id BIGINT NULL, ADD COLUMN IF NOT EXISTS delivery_address TEXT NULL"))
    exists = conn.execute(text("SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME='locations' AND CONSTRAINT_NAME='fk_locations_parent'" )).scalar_one()
    if not exists:
        conn.execute(text("ALTER TABLE locations ADD CONSTRAINT fk_locations_parent FOREIGN KEY (parent_id) REFERENCES locations(id)"))


def save_location(engine, data):
    name = data.get('name', '')
    address = data.get('delivery_address', '')
    parent = data.get('parent_id')
    ident = data.get('id')
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 255 or any(ord(c)<32 for c in name):
        raise ValueError('Ungültiger Lagerortname.')
    if not isinstance(address, str) or len(address)>2000 or any(ord(c)<32 and c not in '\r\n\t' for c in address):
        raise ValueError('Ungültige Lieferadresse.')
    for value in (parent, ident):
        if value is not None and (type(value) is not int or value<1):
            raise ValueError('Ungültiger Lagerort.')
    address = address.replace('\r\n','\n').replace('\r','\n').strip() or None
    with engine.begin() as conn:
        rows = {r['id']:r for r in conn.execute(text('SELECT id,name,parent_id FROM locations ORDER BY id FOR UPDATE')).mappings()}
        if ident is not None and ident not in rows:
            raise ValueError('Lagerort nicht gefunden.')
        if parent is not None and parent not in rows:
            raise ValueError('Übergeordneter Lagerort nicht gefunden.')
        seen = {ident} if ident is not None else set()
        current = parent
        while current is not None:
            if current in seen or current not in rows:
                raise ValueError('Zyklische oder ungültige Lagerorthierarchie.')
            seen.add(current)
            current = rows[current]['parent_id']
        if any(r['id'] != ident and r['name'].casefold() == name.strip().casefold() for r in rows.values()):
            raise ValueError('Dieser Lagerortname existiert bereits.')
        args = {'name':name.strip(),'parent':parent,'address':address,'id':ident}
        if ident is None:
            ident = conn.execute(text('INSERT INTO locations (name,parent_id,delivery_address) VALUES (:name,:parent,:address)'),args).lastrowid
        else:
            conn.execute(text('UPDATE locations SET name=:name,parent_id=:parent,delivery_address=:address WHERE id=:id'),args)
    return {'id':ident}
