"""Read-only replenishment planning; no order or stock mutation."""
from collections import defaultdict
from decimal import Decimal, ROUND_CEILING
from sqlalchemy import text

ZERO = Decimal(0)


def plan(products, locations, lots, policies, incoming, offers, *, include_all=False):
    """Explicit policies override global policy. Nested scopes count child plans once.

    Incoming quantities without a destination cannot safely be assigned to local
    policies. Show gross local demand but block automatic selection in that case.
    """
    parents = {r['id']: r['parent_id'] for r in locations}
    paths = {}
    for lid in parents:
        chain, current = [], lid
        while current is not None:
            if current in chain or current not in parents:
                raise ValueError('Ungültige Lagerorthierarchie.')
            chain.append(current)
            current = parents[current]
        paths[lid] = chain
    stocks, rules, pending, sources = (defaultdict(list) for _ in range(4))
    for row in lots: stocks[row['product_id']].append(row)
    for row in policies: rules[row['product_id']].append(row)
    for row in incoming: pending[row['product_id']].append(row)
    for row in offers: sources[row['product_id']].append(row)
    result = []
    def d(value): return Decimal(str(value))
    for p in products:
        if not p['active'] or (not p['reorder_enabled'] and not include_all): continue
        pid = p['id']
        physical = sum((d(r['quantity']) for r in stocks[pid]), ZERO)
        outstanding = sum((d(r['quantity']) for r in pending[pid]), ZERO)
        local = rules[pid]
        scopes = []
        for rule in sorted(local or [dict(p, location_id=None)],
                           key=lambda r: (-len(paths.get(r['location_id'], [])), r['location_id'] or 0)):
            lid = rule['location_id']
            if lid is not None and lid not in paths: raise ValueError('Lagerbereich nicht gefunden.')
            actual = physical if lid is None else sum((d(r['quantity']) for r in stocks[pid] if lid in paths.get(r['location_id'], [])), ZERO)
            child_need = sum((d(s['need']) for s in scopes if lid in paths.get(s['location_id'], [])[1:]), ZERO)
            credited = outstanding if lid is None else sum((d(r['quantity']) for r in pending[pid] if lid in paths.get(r.get('location_id'), [])), ZERO)
            minimum, target = d(rule['min_stock']), d(rule['target_stock'])
            projected = actual + credited + child_need
            need = max(ZERO, target-projected) if p['reorder_enabled'] and projected <= minimum else ZERO
            scopes.append({'location_id': lid, 'stock':str(actual), 'pending':str(credited), 'child_need':str(child_need), 'min_stock':str(minimum), 'target_stock':str(target), 'need':str(need)})
        total = sum((d(s['need']) for s in scopes), ZERO)
        if not total and not include_all: continue
        options=[]
        for o in sources[pid] if total else []:
            pack=d(o['pack_size'])
            if pack <= 0: continue
            packs=int((total/pack).to_integral_value(rounding=ROUND_CEILING))
            # Existing checkout accepts at most 99 packs per offer.
            if packs>99: continue
            price=None if o['price'] is None else d(o['price'])*packs
            options.append({'id':o['id'],'sku':o.get('sku'),'supplier_id':o.get('supplier_id'),'pack_size':str(pack),'price':None if o['price'] is None else str(d(o['price'])),'packs':packs,'quantity':str(pack*packs),'total_price':None if price is None else str(price)})
        options.sort(key=lambda o:(o['total_price'] is None, d(o['total_price']) if o['total_price'] is not None else ZERO, o['id']))
        result.append({'product_id':pid,'name':p['name'],'article_number':p['article_number'],'unit':p['unit'],'stock':str(physical),'pending':str(outstanding),'need':str(total),'scopes':scopes,'blocked':bool(local and any(d(r['quantity'])>0 and r.get('location_id') not in paths for r in pending[pid])),'options':options})
    return result


def read_plan(conn, *, include_all=False):
    def rows(sql): return conn.execute(text(sql)).mappings().all()
    return plan(
        rows('SELECT id,name,article_number,unit,active,reorder_enabled,min_stock,target_stock FROM products WHERE active=TRUE ORDER BY name,id'),
        rows('SELECT id,parent_id FROM locations'),
        rows('SELECT product_id,location_id,quantity FROM inventory'),
        rows('SELECT product_id,location_id,min_stock,target_stock FROM stock_policies'),
        rows("SELECT oi.product_id,oi.location_id,SUM(oi.quantity-oi.received_quantity) quantity FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE o.status IN ('ordered','shipped','partially_received') GROUP BY oi.product_id,oi.location_id"),
        rows('SELECT id,product_id,supplier_id,sku,pack_size,price FROM product_offers WHERE currency=\'EUR\''),
        include_all=include_all,
    )


def list_replenishment(engine, include_all=False):
    with engine.connect() as conn:
        return read_plan(conn, include_all=include_all)
