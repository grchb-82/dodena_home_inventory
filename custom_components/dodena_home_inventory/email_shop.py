"""Local email suppliers; no mail is sent by Home Assistant."""
import re
from decimal import Decimal, InvalidOperation
from sqlalchemy import text
from .quantities import decimal_input

EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\Z", re.ASCII)

def migrate_email(conn):
    conn.execute(text('CREATE TABLE IF NOT EXISTS inventory_email_shop (supplier_id BIGINT PRIMARY KEY, email VARCHAR(254) NOT NULL, FOREIGN KEY (supplier_id) REFERENCES suppliers(id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4'))

def migrate_pickup(conn):
    conn.execute(text('ALTER TABLE inventory_email_shop ADD COLUMN IF NOT EXISTS pickup_default BOOLEAN NOT NULL DEFAULT FALSE'))

def list_email_suppliers(engine):
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(text('SELECT s.id,s.name,e.email,e.customer_number,e.pickup_default FROM suppliers s JOIN inventory_email_shop e ON e.supplier_id=s.id ORDER BY s.name,s.id')).mappings()]

def save_email_supplier(engine,data):
    name=data.get('name',''); email=data.get('email',''); sid=data.get('id')
    if not isinstance(name,str) or not 1<=len(name.strip())<=255 or any(ord(c)<32 for c in name): raise ValueError('Ungültiger Händlername.')
    if not isinstance(email,str) or len(email.strip())>254 or not EMAIL.fullmatch(email.strip()) or len(email.strip().split('@')[0])>64: raise ValueError('Bitte eine einzelne gültige E-Mail-Adresse eingeben.')
    if sid is not None and (type(sid) is not int or sid<1): raise ValueError('Ungültiger Händler.')
    customer=data.get('customer_number','')
    if not isinstance(customer,str) or len(customer)>100 or any(ord(c)<32 or ord(c)==127 for c in customer): raise ValueError('Ungültige Kundennummer.')
    customer=customer.strip() or None
    pickup=data.get('pickup_default',False)
    if type(pickup) is not bool: raise ValueError('Ungültige Abholoption.')
    with engine.begin() as conn:
        if sid is None:
            sid=conn.execute(text('INSERT INTO suppliers (name) VALUES (:name)'),{'name':name.strip()}).lastrowid
            conn.execute(text('INSERT INTO inventory_email_shop (supplier_id,email,customer_number,pickup_default) VALUES (:id,:email,:customer,:pickup)'),{'id':sid,'email':email.strip(),'customer':customer,'pickup':pickup})
        else:
            if not conn.execute(text('SELECT supplier_id FROM inventory_email_shop WHERE supplier_id=:id FOR UPDATE'),{'id':sid}).scalar_one_or_none(): raise ValueError('E-Mail-Händler nicht gefunden.')
            conn.execute(text('UPDATE suppliers SET name=:name WHERE id=:id'),{'id':sid,'name':name.strip()})
            conn.execute(text('UPDATE inventory_email_shop SET email=:email,customer_number=:customer,pickup_default=:pickup WHERE supplier_id=:id'),{'id':sid,'email':email.strip(),'customer':customer,'pickup':pickup})
    return {'id':sid}

def list_email_offers(engine):
    with engine.connect() as conn:
        rows=conn.execute(text('''SELECT o.id,o.product_id,o.supplier_id,o.sku,o.pack_size,o.price,p.name,p.article_number,p.unit,p.active,p.reorder_enabled,p.min_stock,p.target_stock,s.name supplier_name,e.email,
        COALESCE((SELECT SUM(i.quantity) FROM inventory i WHERE i.product_id=p.id),0) stock,
        COALESCE((SELECT SUM(oi.quantity-oi.received_quantity) FROM order_items oi JOIN orders ord ON ord.id=oi.order_id WHERE oi.product_id=p.id AND ord.status IN ('ordered','shipped','partially_received')),0) pending
        FROM product_offers o JOIN inventory_email_shop e ON e.supplier_id=o.supplier_id JOIN suppliers s ON s.id=o.supplier_id JOIN products p ON p.id=o.product_id ORDER BY p.name,o.id''')).mappings()
        return [dict({k:str(v) if isinstance(v,Decimal) else v for k,v in r.items()},shop='email:'+str(r['supplier_id'])) for r in rows]

def save_email_offer(engine,data):
    product=data.get('product_id'); sid=data.get('supplier_id'); oid=data.get('id'); sku=data.get('sku','')
    if any(type(v) is not int or v<1 for v in (product,sid)) or (oid is not None and (type(oid) is not int or oid<1)): raise ValueError('Ungültige Zuordnung.')
    if not isinstance(sku,str) or len(sku)>255 or any(ord(c)<32 for c in sku): raise ValueError('Ungültige Händlerartikelnummer.')
    try:
        pack=decimal_input(data.get('pack_size'), maximum='999999999.999', zero=False); price=decimal_input(data['price'], places=2, maximum='999999999.99') if data.get('price') not in ('',None) else None
    except (InvalidOperation,ValueError): raise ValueError('Ungültige Menge oder Preis.') from None
    if not pack.is_finite() or not 0<pack<=Decimal('999999999.999') or pack!=pack.quantize(Decimal('.001')): raise ValueError('Ungültige Packungsgröße.')
    if price is not None and (not price.is_finite() or not 0<=price<=Decimal('999999999.99') or price!=price.quantize(Decimal('.01'))): raise ValueError('Ungültiger Packungspreis.')
    args={'p':product,'s':sid,'sku':sku.strip(),'pack':pack,'price':price,'id':oid}
    with engine.begin() as conn:
        if not conn.execute(text('SELECT supplier_id FROM inventory_email_shop WHERE supplier_id=:s FOR UPDATE'),args).scalar_one_or_none(): raise ValueError('E-Mail-Händler nicht gefunden.')
        if not conn.execute(text('SELECT id FROM products WHERE id=:p AND active=TRUE'),args).scalar_one_or_none(): raise ValueError('Aktiver Artikel nicht gefunden.')
        ids=conn.execute(text('SELECT id FROM product_offers WHERE supplier_id=:s AND product_id=:p AND sku=:sku'),args).scalars().all()
        if any(i!=oid for i in ids): raise ValueError('Diese Bezugsquelle existiert bereits.')
        if oid is None:
            oid=conn.execute(text("INSERT INTO product_offers (product_id,supplier_id,sku,pack_size,price,currency) VALUES (:p,:s,:sku,:pack,:price,'EUR')"),args).lastrowid
        else:
            if not conn.execute(text('SELECT id FROM product_offers WHERE id=:id AND supplier_id=:s'),args).scalar_one_or_none(): raise ValueError('Bezugsquelle nicht gefunden.')
            conn.execute(text('UPDATE product_offers SET product_id=:p,sku=:sku,pack_size=:pack,price=:price WHERE id=:id AND supplier_id=:s'),args)
    return {'id':oid}
