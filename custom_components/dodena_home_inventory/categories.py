"""Category persistence. All hierarchy mutations serialize on the schema row."""
import re
from sqlalchemy import text


def migrate_categories(conn):
    conn.execute(text('ALTER TABLE categories ADD COLUMN IF NOT EXISTS parent_id BIGINT NULL'))
    conn.execute(text('ALTER TABLE categories ADD COLUMN IF NOT EXISTS icon VARCHAR(100) NULL'))
    conn.execute(text('ALTER TABLE categories ADD COLUMN IF NOT EXISTS description VARCHAR(2000) NULL'))
    exists = conn.execute(text("SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME='categories' AND CONSTRAINT_NAME='fk_categories_parent' ")).scalar_one()
    if not exists:
        conn.execute(text('ALTER TABLE categories ADD CONSTRAINT fk_categories_parent FOREIGN KEY (parent_id) REFERENCES categories(id) ON DELETE RESTRICT'))


def lock_categories(conn):
    conn.execute(text('SELECT id FROM schema_version WHERE id=1 FOR UPDATE')).scalar_one()


def list_categories(conn):
    return [dict(row) for row in conn.execute(text('''SELECT c.id,c.name,c.parent_id,c.icon,c.description,
        (SELECT COUNT(*) FROM products p WHERE p.category_id=c.id) AS article_count
        FROM categories c ORDER BY c.name,c.id''')).mappings()]


def _id(value):
    if value is not None and (type(value) is not int or value < 1):
        raise ValueError('Ungültige Kategorie-ID.')
    return value


def _field(data, key, limit):
    value = data.get(key, '')
    if (not isinstance(value, str) or len(value) > limit
            or any((ord(c) < 32 or ord(c) == 127) and
                   not (key == 'description' and c in '\r\n\t') for c in value)):
        raise ValueError('Ungültiges Feld: ' + key)
    return value.strip()


def save_category(engine, data):
    cid = _id(data.get('id'))
    parent = _id(data.get('parent_id'))
    name = _field(data, 'name', 255)
    icon = _field(data, 'icon', 100)
    description = _field(data, 'description', 2000)
    if not name or '/' in name:
        raise ValueError('Name erforderlich; Schrägstriche sind Pfadtrenner.')
    if icon and not re.fullmatch(r'mdi:[a-z0-9]+(?:-[a-z0-9]+)*', icon):
        raise ValueError('Symbol im Format mdi:folder eingeben.')
    with engine.begin() as conn:
        lock_categories(conn)
        rows = {r['id']: r for r in list_categories(conn)}
        if cid is not None and cid not in rows:
            raise ValueError('Kategorie nicht gefunden.')
        seen = {cid} if cid is not None else set()
        ancestor = parent
        while ancestor is not None:
            if ancestor in seen:
                raise ValueError('Zyklische Kategoriehierarchie nicht erlaubt.')
            if ancestor not in rows:
                raise ValueError('Übergeordnete Kategorie nicht gefunden.')
            seen.add(ancestor)
            ancestor = rows[ancestor]['parent_id']
        if any(r['id'] != cid and r['parent_id'] == parent and r['name'].casefold() == name.casefold() for r in rows.values()):
            raise ValueError('Dieser Name existiert bereits auf dieser Ebene.')
        values = dict(name=name, parent_id=parent, icon=icon or None, description=description or None)
        if cid is None:
            cid = conn.execute(text('INSERT INTO categories (name,parent_id,icon,description) VALUES (:name,:parent_id,:icon,:description)'), values).lastrowid
        else:
            conn.execute(text('UPDATE categories SET name=:name,parent_id=:parent_id,icon=:icon,description=:description WHERE id=:id'), dict(values,id=cid))
    return {'id': cid}


def delete_category(engine, cid):
    if _id(cid) is None:
        raise ValueError('Kategorie-ID erforderlich.')
    with engine.begin() as conn:
        lock_categories(conn)
        rows = {r['id']: r for r in list_categories(conn)}
        if cid not in rows:
            raise ValueError('Kategorie nicht gefunden.')
        if rows[cid]['article_count'] or any(r['parent_id'] == cid for r in rows.values()):
            raise ValueError('Kategorie wird noch verwendet (Artikel oder Unterkategorien).')
        conn.execute(text('DELETE FROM categories WHERE id=:id'), {'id':cid})
    return {'id':cid}
