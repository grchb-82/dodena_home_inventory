"""Location-specific stock ledger. All writes serialize on the product row."""
from contextlib import nullcontext
from hashlib import sha256
import json
from datetime import date
from decimal import Decimal, InvalidOperation
import re
from sqlalchemy import text
from .quantities import decimal_input

MAX = Decimal('99999999999.999')

def migrate_stock(conn):
    conn.execute(text('ALTER TABLE inventory ADD COLUMN IF NOT EXISTS batch_number VARCHAR(100) NULL'))
    conn.execute(text('ALTER TABLE stock_movements ADD COLUMN IF NOT EXISTS actor_id VARCHAR(100) NULL, ADD COLUMN IF NOT EXISTS operation VARCHAR(32) NULL, ADD COLUMN IF NOT EXISTS note VARCHAR(1000) NULL, ADD COLUMN IF NOT EXISTS group_key VARCHAR(32) NULL'))
    conn.execute(text('''CREATE TABLE IF NOT EXISTS stock_policies (product_id BIGINT NOT NULL, location_id BIGINT NOT NULL, min_stock DECIMAL(14,3) NOT NULL, target_stock DECIMAL(14,3) NOT NULL, PRIMARY KEY(product_id,location_id), FOREIGN KEY(product_id) REFERENCES products(id), FOREIGN KEY(location_id) REFERENCES locations(id), CHECK(min_stock>=0 AND target_stock>=min_stock)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4'''))
    conn.execute(text('''CREATE TABLE IF NOT EXISTS stock_requests (event_key VARCHAR(32) PRIMARY KEY, product_id BIGINT NOT NULL, reversed_group VARCHAR(32) UNIQUE, FOREIGN KEY(product_id) REFERENCES products(id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4'''))

def lock(conn, sql, params):
    return conn.execute(text(sql + (' FOR UPDATE' if conn.dialect.name != 'sqlite' else '')), params)

def ident(v):
    if type(v) is not int or v<1: raise ValueError('Ungültige ID.')
    return v

def qty(v, unit, zero=False):
    return decimal_input(v, zero=zero)


def clean(v,n):
    if not isinstance(v,str) or len(v)>n or any(ord(x)<32 for x in v): raise ValueError('Ungültiger Text.')
    return v.strip()

def serial(rows):
    return [{k:str(v) if isinstance(v,Decimal) else v.isoformat() if hasattr(v,'isoformat') else v for k,v in r.items()} for r in rows]

def details(engine):
    with engine.connect() as c:
        epoch = ', UNIX_TIMESTAMP(m.created_at) AS created_epoch' if c.dialect.name != 'sqlite' else ''
        return {'lots':serial(c.execute(text('SELECT * FROM inventory ORDER BY CASE WHEN expires_on IS NULL THEN 1 ELSE 0 END,expires_on,id')).mappings()), 'policies':serial(c.execute(text('SELECT * FROM stock_policies')).mappings()), 'history':serial(c.execute(text('SELECT m.*,p.name AS product_name, EXISTS(SELECT 1 FROM stock_requests r WHERE r.reversed_group=m.group_key) AS reversed' + epoch + ' FROM stock_movements m JOIN products p ON p.id=m.product_id ORDER BY m.id DESC LIMIT 200')).mappings())}

def book(engine, data, actor, *, connection=None, order_receipt=False):
    """Use the same ledger for UI, automation, and atomic order receipts."""
    key=data.get('event_key',''); op=data.get('operation'); note=clean(data.get('note',''),1000)
    if not isinstance(key,str) or not re.fullmatch('[a-f0-9]{32}',key): raise ValueError('Ungültiger Buchungsschlüssel.')
    if op not in ('receipt','consume','transfer','count','dispose','correction','reverse','auto_consume','auto_transfer','auto_dispose','set_stock'): raise ValueError('Ungültige Buchungsart.')
    with (nullcontext(connection) if connection is not None else engine.begin()) as c:
        if 'article_number' in data:
            number=clean(data['article_number'],50)
            p=lock(c,'SELECT * FROM products WHERE article_number=:n AND active=TRUE',{'n':number}).mappings().first()
        else:
            pid=ident(data.get('product_id'))
            p=lock(c,'SELECT * FROM products WHERE id=:p AND active=TRUE',{'p':pid}).mappings().first()
        if not p: raise ValueError('Aktiver Artikel nicht gefunden.')
        pid=p['id']
        fingerprint=sha256(json.dumps({'request':data,'order_receipt':order_receipt},sort_keys=True,ensure_ascii=False,separators=(',',':'),default=str).encode()).hexdigest()
        previous=c.execute(text('SELECT product_id,request_hash FROM stock_requests WHERE event_key=:k'),{'k':key}).mappings().first()
        if previous is not None:
            if previous['product_id']!=pid or (previous['request_hash'] is not None and previous['request_hash']!=fingerprint):
                raise ValueError('Buchungsschlüssel bereits für eine andere Buchung vergeben.')
            return {'ok':True,'duplicate':True}
        rows={r['id']:dict(r) for r in lock(c,'SELECT * FROM inventory WHERE product_id=:p ORDER BY id',{'p':pid}).mappings()}
        def location(v):
            if v is None: raise ValueError('Kein Standardlagerort: location_id angeben.')
            v=ident(v)
            if not c.execute(text('SELECT id FROM locations WHERE id=:l'),{'l':v}).first(): raise ValueError('Lagerort nicht gefunden.')
            return v
        def lot(l, expiry, batch):
            for r in rows.values():
                if r['location_id']==l and str(r['expires_on'] or '')==str(expiry or '') and (r['batch_number'] or '')==(batch or ''): return r
            i=c.execute(text('INSERT INTO inventory(product_id,location_id,quantity,expires_on,batch_number) VALUES(:p,:l,0,:e,:b)'),{'p':pid,'l':l,'e':expiry,'b':batch}).lastrowid
            r={'id':i,'location_id':l,'quantity':0,'expires_on':expiry,'batch_number':batch}; rows[i]=r; return r
        changes=[]
        def change(r,d):
            new=Decimal(str(r['quantity']))+d
            if new<0 or new>MAX: raise ValueError('Bestand außerhalb des zulässigen Bereichs.')
            if d:
                c.execute(text('UPDATE inventory SET quantity=:q WHERE id=:i'),{'q':str(new),'i':r['id']}); r['quantity']=new; changes.append((r,d))
        reversed_group=None
        if op=='reverse':
            reversed_group=data.get('group_key')
            if not isinstance(reversed_group,str) or not re.fullmatch('[a-f0-9]{32}',reversed_group): raise ValueError('Ungültige Originalbuchung.')
            if c.execute(text('SELECT event_key FROM stock_requests WHERE reversed_group=:g'),{'g':reversed_group}).first(): raise ValueError('Bereits storniert.')
            moves=c.execute(text('SELECT * FROM stock_movements WHERE group_key=:g AND product_id=:p ORDER BY id DESC'),{'g':reversed_group,'p':pid}).mappings().all()
            if not moves or any(m['operation'] in ('reverse','order_receipt') for m in moves): raise ValueError('Buchung nicht stornierbar.')
            for m in moves: change(rows[m['inventory_id']],-Decimal(str(m['quantity_delta'])))
        elif op=='receipt':
            l=location(data.get('location_id') if data.get('location_id') is not None else p.get('default_location_id')); e=clean(data.get('expires_on',''),10); b=clean(data.get('batch_number',''),100)
            if e:
                try: e=date.fromisoformat(e).isoformat()
                except ValueError: raise ValueError('Ungültiges MHD.') from None
            if p['expiration_tracking'] and not e: raise ValueError('MHD erforderlich.')
            if p['batch_tracking'] and not b: raise ValueError('Charge erforderlich.')
            change(lot(l,e or None,b or None),qty(data.get('amount'),p['unit']))
        elif op in ('auto_consume','auto_transfer','auto_dispose','set_stock'):
            l=location(data.get('location_id') if data.get('location_id') is not None else p.get('default_location_id'))
            candidates=[r for r in rows.values() if r['location_id']==l]
            if data.get('inventory_id') is not None:
                candidates=[r for r in candidates if r['id']==ident(data['inventory_id'])]
                if not candidates: raise ValueError('Bestandsposition nicht am gewählten Lagerort.')
            if op=='set_stock':
                amount=qty(data.get('amount'),p['unit'],True)
                if not candidates:
                    if data.get('inventory_id') or p['expiration_tracking'] or p['batch_tracking']:
                        raise ValueError('MHD-/Chargenposition erforderlich.')
                    if 'expected' in data and qty(data['expected'],p['unit'],True)!=0: raise ValueError('Bestand inzwischen geändert.')
                    if amount: change(lot(l,None,None),amount)
                else:
                    # Never silently distribute an absolute count across batches.
                    positive=[r for r in candidates if Decimal(str(r['quantity']))>0]
                    if len(positive)>1 or (not positive and len(candidates)>1):
                        raise ValueError('Mehrere Bestandspositionen: inventory_id angeben.')
                    r=(positive or candidates)[0]
                    if (p['expiration_tracking'] and not r['expires_on']) or (p['batch_tracking'] and not r['batch_number']):
                        raise ValueError('MHD-/Chargenposition erforderlich.')
                    if 'expected' in data and qty(data['expected'],p['unit'],True)!=Decimal(str(r['quantity'])):
                        raise ValueError('Bestand inzwischen geändert.')
                    change(r,amount-Decimal(str(r['quantity'])))
            else:
                amount=qty(data.get('amount'),p['unit'])
                if sum((Decimal(str(r['quantity'])) for r in candidates),Decimal(0))<amount:
                    raise ValueError('Nicht genügend Bestand am gewählten Lagerort.')
                dest=location(data.get('destination_id')) if op=='auto_transfer' else None
                if dest==l: raise ValueError('Quell- und Zielort identisch.')
                candidates.sort(key=lambda r:(r['expires_on'] is None,str(r['expires_on'] or ''),r['id']))
                remaining=amount
                for r in candidates:
                    take=min(remaining,Decimal(str(r['quantity'])))
                    if take:
                        change(r,-take)
                        if dest is not None: change(lot(dest,r['expires_on'],r['batch_number']),take)
                        remaining-=take
                    if not remaining: break
        else:
            r=rows.get(ident(data.get('inventory_id')))
            if r is None: raise ValueError('Bestandsposition nicht gefunden.')
            if op in ('count','correction'):
                expected=qty(data.get('expected'),p['unit'],True)
                if expected!=Decimal(str(r['quantity'])): raise ValueError('Bestand inzwischen geändert; bitte aktualisieren.')
                change(r,qty(data.get('amount'),p['unit'],True)-expected)
            else:
                amount=qty(data.get('amount'),p['unit']); change(r,-amount)
                if op=='transfer':
                    dest=location(data.get('destination_id'))
                    if dest==r['location_id']: raise ValueError('Quell- und Zielort identisch.')
                    change(lot(dest,r['expires_on'],r['batch_number']),amount)
        c.execute(text('INSERT INTO stock_requests(event_key,product_id,reversed_group,request_hash) VALUES(:k,:p,:g,:h)'),{'k':key,'p':pid,'g':reversed_group,'h':fingerprint})
        movement_op='order_receipt' if order_receipt else {'auto_consume':'consume','auto_dispose':'dispose','auto_transfer':'transfer','set_stock':'correction'}.get(op,op)
        for i,(r,d) in enumerate(changes):
            c.execute(text('''INSERT INTO stock_movements(product_id,location_id,inventory_id,quantity_delta,reason,event_key,actor_id,operation,note,group_key) VALUES(:p,:l,:i,:q,:r,:k,:a,:r,:n,:g)'''),{'p':pid,'l':r['location_id'],'i':r['id'],'q':str(d),'r':movement_op,'k':key+':'+str(i),'a':actor,'n':note,'g':key})
    return {'ok':True, 'booking': {'product_id': pid, 'article_number': p.get('article_number'),
            'operation': movement_op, 'changes': [{'location_id': r['location_id'],
            'quantity_delta': str(d)} for r, d in changes]}}

def save_policy(engine,data):
    pid=ident(data.get('product_id')); lid=ident(data.get('location_id'))
    with engine.begin() as c:
        p=lock(c,'SELECT unit FROM products WHERE id=:p',{'p':pid}).scalar_one_or_none()
        if p is None or not c.execute(text('SELECT id FROM locations WHERE id=:l'),{'l':lid}).first(): raise ValueError('Artikel oder Lagerort fehlt.')
        args={'p':pid,'l':lid}
        c.execute(text('DELETE FROM stock_policies WHERE product_id=:p AND location_id=:l'),args)
        if not data.get('remove'):
            mn=qty(data.get('min_stock'),p,True); mx=qty(data.get('target_stock'),p,True)
            if mx<mn: raise ValueError('Sollbestand kleiner als Mindestbestand.')
            c.execute(text('INSERT INTO stock_policies VALUES(:p,:l,:mn,:mx)'),dict(args,mn=str(mn),mx=str(mx)))
    return {'ok':True}
