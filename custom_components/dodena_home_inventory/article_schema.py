"""Additive schema migration and article repository."""
from decimal import Decimal, InvalidOperation
from uuid import uuid4
from .location_v8 import list_locations
from sqlalchemy import text
from .quantities import decimal_input
from .identifiers import normalize_code, ensure_barcode_available
from .categories import list_categories, lock_categories

COLUMNS = {
    'article_number': 'VARCHAR(50) NULL', 'description': 'TEXT NULL',
    'category_id': 'BIGINT NULL', 'manufacturer': 'VARCHAR(150) NULL',
    'brand': 'VARCHAR(150) NULL', 'model': 'VARCHAR(150) NULL',
    'manufacturer_sku': 'VARCHAR(100) NULL',
    'reorder_enabled': 'BOOLEAN NOT NULL DEFAULT TRUE',
    'expiration_tracking': 'BOOLEAN NOT NULL DEFAULT FALSE',
    'batch_tracking': 'BOOLEAN NOT NULL DEFAULT FALSE',
    'default_location_id': 'BIGINT NULL', 'image_url': 'VARCHAR(2048) NULL',
    'icon': 'VARCHAR(100) NULL', 'notes': 'TEXT NULL',
    'created_at': 'DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP',
    'updated_at': 'DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP',
}

def migrate_articles(conn):
    conn.execute(text('CREATE TABLE IF NOT EXISTS categories (id BIGINT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(255) NOT NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4'))
    for name, ddl in COLUMNS.items():
        conn.execute(text(f'ALTER TABLE products ADD COLUMN IF NOT EXISTS {name} {ddl}'))
    conn.execute(text('UPDATE products SET article_number=CONCAT(\'ART-\', LPAD(id,GREATEST(6,CHAR_LENGTH(id)),\'0\')) WHERE article_number IS NULL OR article_number=\'\''))
    conn.execute(text('ALTER TABLE products MODIFY article_number VARCHAR(50) NOT NULL, MODIFY barcode VARCHAR(100) NULL, MODIFY unit VARCHAR(32) NOT NULL DEFAULT \'pcs\''))
    conn.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS uq_products_article_number ON products(article_number)'))
    # Existing signed IDs and wider decimals are deliberately retained for compatibility.
    for name, table in [('category_id','categories'),('default_location_id','locations')]:
        constraint = 'fk_products_' + name
        exists = conn.execute(text('SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME=\'products\' AND CONSTRAINT_NAME=:name'), {'name':constraint}).scalar_one()
        if not exists:
            conn.execute(text(f'ALTER TABLE products ADD CONSTRAINT {constraint} FOREIGN KEY ({name}) REFERENCES {table}(id)'))

TEXT_FIELDS = {'name':255,'description':16000,'manufacturer':150,'brand':150,'model':150,'manufacturer_sku':100,'barcode':100,'unit':32,'image_url':2048,'icon':100,'notes':16000}
BOOL_FIELDS = ('reorder_enabled','expiration_tracking','batch_tracking','active')

def list_articles(engine):
    with engine.connect() as conn:
        rows = [dict(r) for r in conn.execute(text('SELECT * FROM products ORDER BY name,id')).mappings()]
        for row in rows:
            for k,v in row.items():
                if isinstance(v,Decimal): row[k]=str(v)
                elif hasattr(v,'isoformat'): row[k]=v.isoformat()
            for k in BOOL_FIELDS: row[k]=bool(row[k])
        return {'products':rows,'categories':list_categories(conn), 'locations':list_locations(conn)}

def save_article(engine, data, product_id=None):
    values={}
    for k,n in TEXT_FIELDS.items():
        v=data.get(k,'')
        if not isinstance(v,str) or len(v)>n: raise ValueError('Ungültiges Feld: '+k)
        values[k]=v.strip() or None
    if not values['name'] or not values['unit']: raise ValueError('Name und Einheit sind erforderlich.')
    for k in BOOL_FIELDS:
        v=data.get(k, k in ('active','reorder_enabled'))
        if not isinstance(v,bool): raise ValueError('Ungültiger Schalter')
        values[k]=v
    for k in ('min_stock','target_stock'):
        v = decimal_input(data.get(k, 0), maximum='999999999.999')
        values[k]=v
    if values['target_stock']<values['min_stock']: raise ValueError('Sollbestand muss mindestens dem Mindestbestand entsprechen.')
    for k in ('category_id','default_location_id'):
        v=data.get(k)
        if v is not None and (type(v) is not int or v<1): raise ValueError('Ungültige Zuordnung')
        values[k]=v
    with engine.begin() as conn:
        lock_categories(conn)
        if values['barcode']:
            try:
                code = normalize_code('barcode', values['barcode'])
            except ValueError:
                # Preserve the legacy free-text barcode field; only valid EAN/UPC
                # values are resolvable by the scanner.
                code = None
            if code is not None:
                current = conn.execute(text('SELECT barcode FROM products WHERE id=:id'),
                                       {'id': product_id}).scalar_one_or_none() if product_id else None
                if current != values['barcode']:
                    ensure_barcode_available(conn, code, product_id)
        for k,table in [('category_id','categories'),('default_location_id','locations')]:
            if values[k] is not None and not conn.execute(text(f'SELECT id FROM {table} WHERE id=:id'),{'id':values[k]}).scalar_one_or_none(): raise ValueError('Zuordnung nicht vorhanden')
        if product_id is None:
            values['article_number']='TMP-'+uuid4().hex
            result=conn.execute(text('INSERT INTO products ('+','.join(values)+') VALUES ('+','.join(':'+k for k in values)+')'),values)
            product_id=result.lastrowid
            conn.execute(text('UPDATE products SET article_number=:number WHERE id=:id'),{'number':f'ART-{product_id:06d}','id':product_id})
        else:
            if not conn.execute(text('SELECT id FROM products WHERE id=:id FOR UPDATE'),{'id':product_id}).scalar_one_or_none(): raise ValueError('Artikel nicht gefunden')
            conn.execute(text('UPDATE products SET '+','.join(k+'=:'+k for k in values)+' WHERE id=:id'),{**values,'id':product_id})
    return {'id':product_id}
