"""Transactional manual stock movements."""
from decimal import Decimal, InvalidOperation
from sqlalchemy import text


def list_stock(engine):
    with engine.connect() as c:
        rows = c.execute(text('''SELECT p.id,p.name,p.article_number,p.unit,p.min_stock,p.target_stock,p.reorder_enabled,
          COALESCE(SUM(i.quantity),0) AS qty
          FROM products p LEFT JOIN inventory i ON i.product_id=p.id
          WHERE p.active=TRUE GROUP BY p.id,p.name,p.article_number,p.unit,p.min_stock,p.target_stock,p.reorder_enabled ORDER BY p.name,p.id''')).mappings()
        return [{k:str(v) if isinstance(v,Decimal) else v for k,v in r.items()} for r in rows]


def book_stock(engine, product_id, amount, event_key):
    try:
        delta=Decimal(amount)
        if not delta.is_finite() or not delta or abs(delta)>Decimal('999999999.999') or delta!=delta.quantize(Decimal('.001')):
            raise ValueError()
    except (InvalidOperation, ValueError):
        raise ValueError('Ungültige Menge (maximal drei Nachkommastellen).') from None
    with engine.begin() as c:
        p=c.execute(text('SELECT id,unit,default_location_id,expiration_tracking,batch_tracking FROM products WHERE id=:id AND active=TRUE FOR UPDATE'),{'id':product_id}).mappings().first()
        if not p: raise ValueError('Aktiver Artikel nicht gefunden.')
        if p['unit'] in ('pcs','Stück','Stk.') and delta!=delta.to_integral_value(): raise ValueError('Stückzahl muss ganzzahlig sein.')
        if c.execute(text('SELECT id FROM stock_movements WHERE event_key=:key'),{'key':event_key}).first(): return {'ok':True}
        if p['expiration_tracking'] or p['batch_tracking']: raise ValueError('MHD-/Chargenartikel benötigen die spätere Chargenverwaltung.')
        loc=p['default_location_id']
        if loc is None:
            c.execute(text("INSERT INTO locations (name) VALUES ('Nicht zugeordnet') ON DUPLICATE KEY UPDATE name=name"))
            loc=c.execute(text("SELECT id FROM locations WHERE name='Nicht zugeordnet'")).scalar_one()
        rows=c.execute(text('SELECT id,quantity,location_id FROM inventory WHERE product_id=:p AND expires_on IS NULL AND batch_number IS NULL ORDER BY id FOR UPDATE'),{'p':product_id}).mappings().all()
        if delta<0 and sum((r['quantity'] for r in rows),Decimal(0)) < -delta: raise ValueError('Nicht genügend Bestand vorhanden.')
        def movement(row_id, location, change, key):
            c.execute(text('UPDATE inventory SET quantity=quantity+:q WHERE id=:i'),{'q':change,'i':row_id})
            c.execute(text('INSERT INTO stock_movements (product_id,location_id,inventory_id,quantity_delta,reason,event_key) VALUES (:p,:l,:i,:q,:r,:k)'),{'p':product_id,'l':location,'i':row_id,'q':change,'r':'Wareneingang' if change>0 else 'Verbrauch','k':key})
        if delta>0:
            row=next((r for r in rows if r['location_id']==loc),None)
            row_id=row['id'] if row else c.execute(text('INSERT INTO inventory (product_id,location_id,quantity) VALUES (:p,:l,0)'),{'p':product_id,'l':loc}).lastrowid
            movement(row_id,loc,delta,event_key)
        else:
            remaining=-delta
            for i,r in enumerate(rows):
                take=min(remaining,r['quantity'])
                if take:
                    movement(r['id'],r['location_id'],-take,event_key if remaining==-delta else f'{event_key}:{i}')
                    remaining-=take
                if not remaining: break
    return {'ok':True}
