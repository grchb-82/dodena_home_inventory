"""Web shop offer repository; no retailer credentials or network requests."""
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit, unquote
from sqlalchemy import text
from .quantities import decimal_input

SHOP = 'Amazon Deutschland'
SITE = 'https://www.amazon.de'

def asin_from(value):
    value = value.strip()
    if re.fullmatch(r'[A-Za-z0-9]{10}', value):
        return value.upper()
    try:
        u = urlsplit(value)
        if (u.scheme == 'https' and u.hostname in ('www.amazon.de', 'amazon.de', 'm.amazon.de')
                and not u.username and not u.password and u.port in (None, 443)):
            m = re.search(r'/(?:dp|gp/product|gp/aw/d|gp/offer-listing|exec/obidos/ASIN)/([A-Za-z0-9]{10})(?:/|$)', unquote(u.path), re.IGNORECASE)
            if m:
                return m.group(1).upper()
    except ValueError:
        pass
    raise ValueError('Bitte die vollständige Amazon.de-Produkt-URL aus der Browserleiste einfügen. Kurzlinks bitte zuerst im Browser öffnen.')

def migrate_amazon(conn):
    migrate_shop(conn, "amazon")

def migrate_kaufland(conn):
    migrate_shop(conn, "kaufland")

def shop_info(shop):
    if shop == "amazon": return SHOP, SITE, "inventory_amazon_shop"
    if shop == "kaufland": return "Kaufland Deutschland", "https://www.kaufland.de", "inventory_kaufland_shop"
    if shop == "dm": return "dm-drogerie markt", "https://www.dm.de", "inventory_dm_shop"
    raise ValueError("Unbekannter Händler.")

def kaufland_id(value):
    try:
        u=urlsplit(value.strip())
        if u.scheme=="https" and u.hostname in ("www.kaufland.de", "kaufland.de") and not u.username and not u.password and u.port in (None,443):
            m=re.fullmatch(r"/product/([0-9]{1,15})/?",u.path)
            if m: return m.group(1)
    except ValueError: pass
    raise ValueError("Bitte vollständige Kaufland.de-Produkt-URL einfügen.")

def migrate_shop(conn, shop):
    name, site, table = shop_info(shop)
    conn.execute(text(f"CREATE TABLE IF NOT EXISTS {table} (id INT PRIMARY KEY, supplier_id BIGINT NOT NULL UNIQUE, FOREIGN KEY (supplier_id) REFERENCES suppliers(id)) ENGINE=InnoDB"))
    if not conn.execute(text(f'SELECT supplier_id FROM {table} WHERE id=1')).scalar_one_or_none():
        supplier = conn.execute(text('SELECT id FROM suppliers WHERE name=:name ORDER BY id LIMIT 1'), {'name':name}).scalar_one_or_none()
        if supplier is None:
            supplier = conn.execute(text('INSERT INTO suppliers (name,website) VALUES (:name,:site)'), {'name':name,'site':site}).lastrowid
        conn.execute(text(f'INSERT INTO {table} (id,supplier_id) VALUES (1,:s)'), {'s':supplier})

def list_offers(engine, shop="amazon"):
    _, _, table = shop_info(shop)
    with engine.connect() as conn:
        metadata = ",o.dm_price_checked_at" if shop == "dm" else ""
        rows=conn.execute(text(f'''SELECT o.id,o.product_id,o.supplier_id,o.sku,o.pack_size,o.price{metadata},p.name,p.article_number,p.unit,p.active,p.reorder_enabled,p.min_stock,p.target_stock,
        COALESCE((SELECT SUM(i.quantity) FROM inventory i WHERE i.product_id=p.id),0) stock,
        COALESCE((SELECT SUM(oi.quantity-oi.received_quantity) FROM order_items oi JOIN orders ord ON ord.id=oi.order_id WHERE oi.product_id=p.id AND ord.status IN ('ordered','shipped','partially_received')),0) pending
        FROM product_offers o JOIN {table} s ON s.supplier_id=o.supplier_id JOIN products p ON p.id=o.product_id ORDER BY p.name,o.id''')).mappings()
        return [dict({k:str(v) if isinstance(v,Decimal) else v for k,v in r.items()}, shop=shop) for r in rows]

def save_offer(engine,data,shop="amazon"):
    _, site, table = shop_info(shop)
    product=data.get('product_id'); offer=data.get('id'); raw=data.get('asin','')
    if type(product) is not int or product<1 or (offer is not None and (type(offer) is not int or offer<1)) or not isinstance(raw,str): raise ValueError('Ungültige Artikelzuordnung.')
    if shop == "dm":
        from .shops.dm import dan_from
        asin = dan_from(raw)
    else:
        asin=asin_from(raw) if shop=="amazon" else kaufland_id(raw)
    try: pack=decimal_input(data.get('pack_size'), maximum='999999999.999', zero=False); price=decimal_input(data['price'], places=2, maximum='999999999.99') if data.get('price') not in ('',None) else None
    except (InvalidOperation,ValueError): raise ValueError('Ungültige Verpackungsgröße oder Preis.') from None
    if not pack.is_finite() or not 0<pack<=Decimal('999999999.999') or pack!=pack.quantize(Decimal('.001')): raise ValueError('Verpackungsgröße muss positiv sein (max. 3 Nachkommastellen).')
    if price is not None and (not price.is_finite() or not 0<=price<=Decimal('999999999.99') or price!=price.quantize(Decimal('.01'))): raise ValueError('Ungültiger Packungspreis.')
    with engine.begin() as conn:
        supplier=conn.execute(text(f'SELECT supplier_id FROM {table} WHERE id=1 FOR UPDATE')).scalar_one()
        if not conn.execute(text('SELECT id FROM products WHERE id=:p AND active=TRUE'),{'p':product}).scalar_one_or_none(): raise ValueError('Aktiver Artikel nicht gefunden.')
        existing=conn.execute(text('SELECT id FROM product_offers WHERE supplier_id=:s AND product_id=:p AND sku=:sku'),{'s':supplier,'p':product,'sku':asin}).scalars().all()
        if any(x!=offer for x in existing): raise ValueError('Diese Produkt-ID ist dem Artikel bereits zugeordnet.')
        args={'p':product,'s':supplier,'sku':asin,'url':site+('/dp/'+asin if shop=='amazon' else '/product/grid/'+asin if shop=='dm' else '/product/'+asin+'/'),'pack':pack,'price':price,'id':offer}
        old_dm = None
        if shop == 'dm' and offer is not None:
            old_dm = conn.execute(text('SELECT sku,price,dm_price_checked_at FROM product_offers WHERE id=:id AND supplier_id=:s FOR UPDATE'),args).mappings().one_or_none()
        if offer is None:
            result=conn.execute(text("INSERT INTO product_offers (product_id,supplier_id,sku,url,pack_size,price,currency) VALUES (:p,:s,:sku,:url,:pack,:price,'EUR')"),args)
            offer=result.lastrowid
        else:
            if not conn.execute(text('SELECT id FROM product_offers WHERE id=:id AND supplier_id=:s'),args).scalar_one_or_none(): raise ValueError('Angebot nicht gefunden.')
            conn.execute(text('UPDATE product_offers SET product_id=:p,sku=:sku,url=:url,pack_size=:pack,price=:price WHERE id=:id AND supplier_id=:s'),args)
        if shop == 'dm':
            stamp = data.get('price_checked_at') if price is not None else None
            if stamp is None and old_dm and old_dm['sku']==asin and old_dm['price']==price:
                stamp = old_dm['dm_price_checked_at']
            if stamp is not None:
                from datetime import datetime, timedelta
                parsed = datetime.fromisoformat(stamp)
                if parsed.utcoffset()!=timedelta(0) or len(stamp)>40:
                    raise ValueError('Ungültiger Preiszeitstempel.')
            conn.execute(text('UPDATE product_offers SET dm_price_checked_at=:stamp WHERE id=:id AND supplier_id=:s'), {'stamp':stamp,'id':offer,'s':supplier})
    return {'id':offer}
