"""Order records are explicit confirmations, never external purchases."""
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
import re
from sqlalchemy import text
from .stock_advanced import book, clean, ident, lock, qty, serial

OPEN = ('ordered', 'shipped', 'partially_received')

def migrate_orders(c):
    c.execute(text('ALTER TABLE stock_requests ADD COLUMN IF NOT EXISTS request_hash VARCHAR(64) NULL'))
    c.execute(text('ALTER TABLE orders ADD COLUMN IF NOT EXISTS request_key VARCHAR(32) NULL, ADD COLUMN IF NOT EXISTS request_hash VARCHAR(64) NULL, ADD COLUMN IF NOT EXISTS note VARCHAR(1000) NULL, ADD COLUMN IF NOT EXISTS ordered_at DATETIME NULL'))
    c.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS uq_order_request ON orders(request_key)'))
    c.execute(text('ALTER TABLE order_items ADD COLUMN IF NOT EXISTS location_id BIGINT NULL, ADD COLUMN IF NOT EXISTS pack_size DECIMAL(14,3) NULL, ADD COLUMN IF NOT EXISTS packs INT NULL, ADD COLUMN IF NOT EXISTS pack_price DECIMAL(14,2) NULL, ADD COLUMN IF NOT EXISTS sku_snapshot VARCHAR(255) NULL'))
    exists=c.execute(text("SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME='order_items' AND CONSTRAINT_NAME='fk_order_items_location'")).scalar_one()
    if not exists:
        c.execute(text('ALTER TABLE order_items ADD CONSTRAINT fk_order_items_location FOREIGN KEY(location_id) REFERENCES locations(id)'))
    c.execute(text('''CREATE TABLE IF NOT EXISTS order_receipts (event_key VARCHAR(32) PRIMARY KEY, item_id BIGINT NOT NULL, request_hash VARCHAR(64) NOT NULL, quantity DECIMAL(14,3) NOT NULL, created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(item_id) REFERENCES order_items(id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4'''))

def key(data):
    v=data.get('event_key','')
    if not isinstance(v,str) or not re.fullmatch('[a-f0-9]{32}',v): raise ValueError('Ungültiger Auftragsschlüssel.')
    return v

def digest(data):
    return sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def list_orders(engine):
    with engine.connect() as c:
        epoch = ', UNIX_TIMESTAMP(o.created_at) AS created_epoch' if c.dialect.name != 'sqlite' else ''
        orders=serial(c.execute(text('SELECT o.*,s.name supplier_name' + epoch + ' FROM orders o JOIN suppliers s ON s.id=o.supplier_id ORDER BY o.id DESC')).mappings())
        items=serial(c.execute(text('SELECT i.*,p.name product_name,p.article_number,p.unit,p.expiration_tracking,p.batch_tracking FROM order_items i JOIN products p ON p.id=i.product_id ORDER BY i.id')).mappings())
        grouped=defaultdict(list)
        for i in items: grouped[i['order_id']].append(i)
        for o in orders: o['items']=grouped[o['id']]
        return orders

def create_order(engine,data):
    k=key(data); h=digest(data); sid=ident(data.get('supplier_id')); status=data.get('status')
    if status not in ('draft','ordered'): raise ValueError('Ungültiger Bestellstatus.')
    ref=clean(data.get('external_ref',''),255); note=clean(data.get('note',''),1000)
    items=data.get('items')
    if not isinstance(items,list) or not 1<=len(items)<=500: raise ValueError('Bestellpositionen fehlen oder sind zu zahlreich.')
    with engine.begin() as c:
        if not lock(c,'SELECT id FROM suppliers WHERE id=:s',{'s':sid}).first(): raise ValueError('Händler nicht gefunden.')
        old=c.execute(text('SELECT id,request_hash FROM orders WHERE request_key=:k'),{'k':k}).mappings().first()
        if old:
            if old['request_hash']!=h: raise ValueError('Auftragsschlüssel bereits vergeben.')
            return {'id':old['id'],'duplicate':True}
        if ref and c.execute(text("SELECT id FROM orders WHERE supplier_id=:s AND external_ref=:r AND status<>'cancelled'"),{'s':sid,'r':ref}).first(): raise ValueError('Bestellnummer bereits erfasst.')
        validated=[]; seen=set()
        for i in items:
            if not isinstance(i,dict): raise ValueError('Ungültige Bestellposition.')
            oid=ident(i.get('offer_id')); lid=ident(i.get('location_id')); packs=ident(i.get('packs'))
            if packs>99 or (oid,lid) in seen: raise ValueError('Ungültige oder doppelte Bestellposition.')
            seen.add((oid,lid))
            offer=lock(c,'SELECT o.*,p.unit,p.active FROM product_offers o JOIN products p ON p.id=o.product_id WHERE o.id=:o AND o.supplier_id=:s',{'o':oid,'s':sid}).mappings().first()
            if not offer or not offer['active'] or offer['currency']!='EUR': raise ValueError('Bezugsquelle nicht verfügbar.')
            if ident(i.get('product_id'))!=offer['product_id'] or i.get('sku')!=offer['sku']: raise ValueError('Bezugsquelle geändert. Einkauf aktualisieren.')
            if not c.execute(text('SELECT id FROM locations WHERE id=:l'),{'l':lid}).first(): raise ValueError('Ziellagerort fehlt.')
            size=qty(offer['pack_size'],offer['unit']); amount=qty(size*packs,offer['unit'])
            if qty(i.get('pack_size'),offer['unit'])!=size: raise ValueError('Verpackungsgröße geändert. Einkauf aktualisieren.')
            validated.append(dict(p=offer['product_id'],o=oid,l=lid,q=str(amount),size=str(size),packs=packs,price=None if offer['price'] is None else str(offer['price']),sku=offer['sku']))
        order_id=c.execute(text('INSERT INTO orders(supplier_id,status,external_ref,note,request_key,request_hash,ordered_at) VALUES(:s,:st,:r,:n,:k,:h,CASE WHEN :st=\'ordered\' THEN CURRENT_TIMESTAMP ELSE NULL END)'),dict(s=sid,st=status,r=ref or None,n=note,k=k,h=h)).lastrowid
        for i in validated:
            c.execute(text('INSERT INTO order_items(order_id,product_id,offer_id,location_id,quantity,pack_size,packs,pack_price,sku_snapshot) VALUES(:id,:p,:o,:l,:q,:size,:packs,:price,:sku)'),dict(i,id=order_id))
        return {'id':order_id}

def change_status(engine,data):
    oid=ident(data.get('order_id')); target=data.get('status')
    transitions={'draft':('ordered','cancelled'),'ordered':('shipped','cancelled'),'shipped':('cancelled',),'partially_received':('cancelled',)}
    with engine.begin() as c:
        # Supplier first, as in creation, to serialize external reference checks.
        sid=c.execute(text('SELECT supplier_id FROM orders WHERE id=:i'),{'i':oid}).scalar_one_or_none()
        if sid is None: raise ValueError('Bestellung fehlt.')
        lock(c,'SELECT id FROM suppliers WHERE id=:s',{'s':sid}).one()
        o=lock(c,'SELECT * FROM orders WHERE id=:i',{'i':oid}).mappings().first()
        if not o: raise ValueError('Bestellung fehlt.')
        if target!=o['status'] and target not in transitions.get(o['status'],()): raise ValueError('Statuswechsel nicht zulässig.')
        ref=clean(data['external_ref'],255) if 'external_ref' in data else (o['external_ref'] or '')
        note=clean(data['note'],1000) if 'note' in data else (o['note'] or '')
        if ref and target!='cancelled' and lock(c,"SELECT id FROM orders WHERE supplier_id=:s AND external_ref=:r AND id<>:i AND status<>'cancelled'",{'s':sid,'r':ref,'i':oid}).first(): raise ValueError('Bestellnummer bereits erfasst.')
        c.execute(text("UPDATE orders SET status=:s,external_ref=:r,note=:n,ordered_at=CASE WHEN :s='ordered' AND ordered_at IS NULL THEN CURRENT_TIMESTAMP ELSE ordered_at END WHERE id=:i"),{'s':target,'r':ref or None,'n':note,'i':oid})
    return {'ok':True}

def receive(engine,data,actor):
    k=key(data); h=digest(data); oid=ident(data.get('order_id')); iid=ident(data.get('item_id'))
    with engine.begin() as c:
        o=lock(c,'SELECT * FROM orders WHERE id=:i',{'i':oid}).mappings().first()
        if not o: raise ValueError('Bestellung fehlt.')
        prior=c.execute(text('SELECT item_id,request_hash FROM order_receipts WHERE event_key=:k'),{'k':k}).mappings().first()
        if prior:
            if prior['item_id']!=iid or prior['request_hash']!=h: raise ValueError('Auftragsschlüssel bereits vergeben.')
            return {'ok':True,'duplicate':True}
        if o['status'] not in OPEN: raise ValueError('Bestellung ist nicht offen.')
        i=lock(c,'SELECT i.*,p.unit FROM order_items i JOIN products p ON p.id=i.product_id WHERE i.id=:i AND i.order_id=:o',{'i':iid,'o':oid}).mappings().first()
        if not i: raise ValueError('Bestellposition fehlt.')
        amount=qty(data.get('amount'),i['unit']); new=Decimal(str(i['received_quantity']))+amount
        if new>Decimal(str(i['quantity'])): raise ValueError('Menge überschreitet offenen Wareneingang.')
        lid=ident(data.get('location_id') if i['location_id'] is None else i['location_id'])
        if data.get('location_id',lid)!=lid: raise ValueError('Abweichender Ziellagerort.')
        result=book(engine,dict(product_id=i['product_id'],location_id=lid,amount=str(amount),expires_on=data.get('expires_on',''),batch_number=data.get('batch_number',''),event_key=k,operation='receipt',note=f'Bestellung #{oid}, Position #{iid}'),actor,connection=c,order_receipt=True)
        if result.get('duplicate'): raise ValueError('Buchungsschlüssel bereits anderweitig verwendet.')
        c.execute(text('UPDATE order_items SET received_quantity=:q,location_id=:l WHERE id=:i'),{'q':str(new),'l':lid,'i':iid})
        c.execute(text('INSERT INTO order_receipts(event_key,item_id,request_hash,quantity) VALUES(:k,:i,:h,:q)'),{'k':k,'i':iid,'h':h,'q':str(amount)})
        remaining=c.execute(text('SELECT COUNT(*) FROM order_items WHERE order_id=:o AND received_quantity<quantity'),{'o':oid}).scalar_one()
        c.execute(text('UPDATE orders SET status=:s WHERE id=:o'),{'s':'partially_received' if remaining else 'received','o':oid})
    return result
