"""Read-only inventory statistics. All quantities are per article, never mixed units."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import text

from .forecast import estimate
from .replenishment import read_plan

ZERO = Decimal(0)
MAX_ROWS = 100000


def decimal(value):
    return Decimal(str(value)) if value is not None else ZERO


def descendants(rows, root):
    if root is None:
        return None
    if not any(row['id'] == root for row in rows):
        raise ValueError('Filter nicht gefunden.')
    result = {root}
    for _ in rows:
        updated = result | {row['id'] for row in rows if row['parent_id'] in result}
        if updated == result:
            break
        result = updated
    return result


def read_rows(conn, sql, params=None, *, bounded=False):
    if bounded:
        sql += ' LIMIT 100001'
    rows = conn.execute(text(sql), params or {}).mappings().all()
    if bounded and len(rows) > MAX_ROWS:
        raise ValueError('Zu viele Bewegungen im Zeitraum. Bitte Zeitraum verkürzen.')
    return rows


def as_day(value, zone):
    return datetime.fromtimestamp(float(value), timezone.utc).astimezone(zone).date()


def consumption(movement):
    """Ignore corrections, transfers, disposal and reversed original bookings."""
    operation = movement['operation'] or movement['reason']
    amount = decimal(movement['quantity_delta'])
    return -amount if operation in ('consume', 'Verbrauch') and amount < 0 and not movement['reversed'] else ZERO


def order_value(row):
    """Historical merchandise commitment, not bank-account spending."""
    if row['status'] == 'cancelled':
        quantity = decimal(row['received_quantity'])
    else:
        quantity = decimal(row['quantity'])
    if quantity <= 0:
        return ZERO
    if row['pack_price'] is None or decimal(row['pack_size']) <= 0:
        return None
    return quantity / decimal(row['pack_size']) * decimal(row['pack_price'])


def get_statistics(engine, filters, zone_name, now=None, preferences=None):
    from .settings import validate_settings
    preferences = validate_settings(preferences or {})
    zone = ZoneInfo(zone_name)
    today = (now or datetime.now(timezone.utc)).astimezone(zone).date()
    try:
        start = date.fromisoformat(filters['start']) if filters.get('start') else today - timedelta(days=29)
        end = date.fromisoformat(filters['end']) if filters.get('end') else today
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('Ungültiger Zeitraum.') from exc
    if start < date(2000, 1, 1) or end > today or end < start or (end-start).days > 365:
        raise ValueError('Zeitraum: maximal 366 Tage bis heute.')
    previous_start = start - timedelta(days=(end-start).days+1)
    forecast_start = today - timedelta(days=preferences["forecast_days"])
    earliest = min(previous_start, forecast_start)
    def epoch(day):
        return int(datetime.combine(day, time.min, tzinfo=zone).timestamp())
    with engine.connect() as conn:
        # MariaDB TIMESTAMP values are converted from the server session timezone
        # to epoch seconds. SQLite is used only by the automated test suite.
        mysql = conn.dialect.name != 'sqlite'
        def timestamp(column):
            return f'UNIX_TIMESTAMP({column})' if mysql else f"CAST(strftime('%s', {column}) AS INTEGER)"
        def since(column, bound):
            # Keep timestamp predicates sargable in MariaDB.
            return f'{column} >= FROM_UNIXTIME(:{bound})' if mysql else f'{timestamp(column)} >= :{bound}'
        products = read_rows(conn, 'SELECT id,name,article_number,unit,active,category_id,default_location_id,min_stock,target_stock FROM products ORDER BY name,id')
        # Newer locations keep an internal key in "name" and their readable name in "display_name".
        locations = [{'id': r['id'], 'name': r.get('display_name') or r['name'], 'parent_id': r['parent_id']}
                     for r in read_rows(conn, 'SELECT * FROM locations')]
        categories = read_rows(conn, 'SELECT id,name,parent_id FROM categories')
        location_ids = descendants(locations, filters.get('location_id'))
        category_ids = descendants(categories, filters.get('category_id'))
        product_id = filters.get('product_id')
        if product_id is not None and not any(p['id'] == product_id for p in products):
            raise ValueError('Artikel nicht gefunden.')
        selected = {p['id']: p for p in products if (product_id is None or p['id'] == product_id)
                    and (category_ids is None or p['category_id'] in category_ids)}
        def in_scope(row):
            return row['product_id'] in selected and (location_ids is None or row['location_id'] in location_ids)
        lots = [r for r in read_rows(conn, 'SELECT product_id,location_id,quantity,expires_on FROM inventory') if in_scope(r)]
        plans = read_plan(conn, include_all=True)
        offers = read_rows(conn, "SELECT product_id,pack_size,price FROM product_offers WHERE currency='EUR' AND price IS NOT NULL AND price>=0 AND pack_size>0")
        moves = [r for r in read_rows(conn, f'''SELECT m.product_id,m.location_id,m.quantity_delta,m.operation,m.reason,
            {timestamp('m.created_at')} AS stamp,
            EXISTS(SELECT 1 FROM stock_requests r WHERE r.reversed_group=m.group_key) AS reversed
            FROM stock_movements m WHERE {since('m.created_at','earliest')}
            ORDER BY m.id''', {'earliest': epoch(earliest)}, bounded=True) if in_scope(r)]
        # Older movements establish the earliest observation, without loading all history.
        first = read_rows(conn, f'''SELECT product_id,location_id,MIN({timestamp('created_at')}) AS stamp
            FROM stock_movements GROUP BY product_id,location_id''')
        orders = [r for r in read_rows(conn, f'''SELECT i.product_id,i.location_id,i.quantity,i.received_quantity,
            i.pack_price,i.pack_size,o.status,o.supplier_id,s.name AS supplier_name,
            {timestamp('COALESCE(o.ordered_at,o.created_at)')} AS stamp
            FROM order_items i JOIN orders o ON o.id=i.order_id JOIN suppliers s ON s.id=o.supplier_id
            WHERE o.status IN ('ordered','shipped','partially_received','received','cancelled')
            AND (o.status <> 'cancelled' OR i.received_quantity>0)
            AND {since('COALESCE(o.ordered_at,o.created_at)','earliest')}''', {'earliest':epoch(previous_start)}, bounded=True) if in_scope(r)]
    if location_ids is not None and product_id is None:
        # Count only products with an actual link to the selected area.
        scoped_products = {r['product_id'] for r in [*lots, *moves, *orders]}
        scoped_products.update(r['product_id'] for r in first if in_scope(r))
        scoped_products.update(p['product_id'] for p in plans if any(s['location_id'] in location_ids for s in p['scopes']))
        scoped_products.update(p['id'] for p in selected.values() if p['default_location_id'] in location_ids)
        selected = {pid: p for pid, p in selected.items() if pid in scoped_products}
    daily = defaultdict(lambda: defaultdict(lambda: ZERO))
    changes = defaultdict(lambda: defaultdict(lambda: ZERO))
    first_day = {}
    for row in first:
        if in_scope(row) and row['stamp'] is not None:
            pid = row['product_id']; day = as_day(row['stamp'], zone)
            first_day[pid] = min(first_day.get(pid, day), day)
    for row in moves:
        if row['stamp'] is None:
            continue
        pid = row['product_id']; day = as_day(row['stamp'], zone)
        daily[pid][day] += consumption(row)
        changes[pid][day] += decimal(row['quantity_delta'])
    stock = defaultdict(lambda: ZERO)
    expiry = {'expired': set(), 'soon': set()}
    for row in lots:
        amount = decimal(row['quantity']); pid = row['product_id']
        stock[pid] += amount
        if amount > 0 and row['expires_on'] and selected[pid]['active']:
            expiration = date.fromisoformat(str(row['expires_on']))
            if expiration < today: expiry['expired'].add(pid)
            elif expiration <= today + timedelta(days=preferences["expiry_days"]): expiry['soon'].add(pid)
    unit_prices = {}
    for offer in offers:
        pid = offer['product_id']; price = decimal(offer['price']) / decimal(offer['pack_size'])
        unit_prices[pid] = min(unit_prices.get(pid, price), price)
    by_product = {p['product_id']: p for p in plans}
    period_days = (end-start).days+1
    articles = []
    below = 0; demand = 0; valuation = ZERO; unknown_value = 0
    for pid, product in selected.items():
        # A global limit is not a limit for an arbitrary sublocation.
        scopes = by_product.get(pid, {}).get('scopes', [])
        relevant = [s for s in scopes if (location_ids is None or s['location_id'] in location_ids)]
        exact = next((s for s in relevant if s['location_id'] == filters.get('location_id')), None)
        minimum = decimal(exact['min_stock']) if exact else None
        under = any(decimal(s['stock']) <= decimal(s['min_stock']) and decimal(s['target_stock']) > 0 for s in relevant)
        needs = any(decimal(s['need']) > 0 for s in relevant)
        active = bool(product['active'])
        below += int(active and under); demand += int(active and needs)
        if active and stock[pid] > 0:
            if pid in unit_prices: valuation += stock[pid] * unit_prices[pid]
            else: unknown_value += 1
        total = sum((v for d,v in daily[pid].items() if start <= d <= end), ZERO)
        prev = sum((v for d,v in daily[pid].items() if previous_start <= d < start), ZERO)
        articles.append({'id':pid,'name':product['name'],'article_number':product['article_number'],'unit':product['unit'],
                         'active':active,'stock':str(stock[pid]),'min_stock':None if minimum is None else str(minimum),
                         'below_minimum':under,'reorder':needs,'consumption':str(total),'previous_consumption':str(prev),
                         'consumption_days':sum(v>0 for d,v in daily[pid].items() if start <= d <= end),
                         'daily_average':str((total/period_days).quantize(Decimal('0.000001'))),
                         'forecast':estimate(stock[pid],minimum,daily[pid],first_day.get(pid),today,preferences["forecast_days"],preferences["minimum_days"]) if active else None})
    # Cost totals are order commitments (cancelled positions count only received quantities).
    costs = defaultdict(lambda: ZERO)
    by_day = defaultdict(lambda: ZERO)
    product_costs = defaultdict(lambda: ZERO)
    product_unknown = defaultdict(int)
    unknown_costs = 0
    previous_cost = ZERO
    previous_unknown = 0
    for row in orders:
        if row['stamp'] is None: continue
        day = as_day(row['stamp'], zone)
        value = order_value(row)
        if start <= day <= end:
            if value is None:
                unknown_costs += 1
                product_unknown[row['product_id']] += 1
                continue
            costs[(row['supplier_id'], row['supplier_name'])] += value
            by_day[day] += value
            product_costs[row['product_id']] += value
        elif previous_start <= day < start:
            if value is None:
                previous_unknown += 1
            else:
                previous_cost += value
    series = []
    if product_id in selected:
        balance = stock[product_id] - sum((v for d,v in changes[product_id].items() if d > end), ZERO)
        for i in range(period_days-1,-1,-1):
            day = start + timedelta(days=i)
            series.append({'date':day.isoformat(),'consumption':str(daily[product_id][day]),'stock':str(balance) if first_day.get(product_id) is not None and day>=first_day[product_id] and balance>=0 else None})
            balance -= changes[product_id][day]
        series.reverse()
    def money(value): return str(value.quantize(Decimal('0.01')))
    return {'preferences':preferences,'start':start.isoformat(),'end':end.isoformat(),'today':today.isoformat(),
            'products':[{'id':p['id'],'name':p['name'],'article_number':p['article_number']} for p in products],
            'locations':[dict(r) for r in locations], 'categories':[dict(r) for r in categories],
            'summary':{'active':sum(p['active'] for p in articles),'empty':sum(p['active'] and decimal(p['stock'])==0 for p in articles),
                       'below_minimum':below,'reorder':demand,'expired':len(expiry['expired']),'expiring':len(expiry['soon']),
                       'estimated_value':money(valuation),'unknown_value_articles':unknown_value,'no_consumption':sum(p['active'] and decimal(p['consumption'])==0 for p in articles)},
            'articles':sorted(articles, key=lambda a: (-a['consumption_days'], a['name'].casefold(), a['id'])),'series':series,
            'costs':{'known_total':money(sum(costs.values(),ZERO)),'previous_known_total':money(previous_cost),'unknown_positions':unknown_costs,'previous_unknown_positions':previous_unknown,
                     'suppliers':[{'id':sid,'name':name,'value':money(value)} for (sid,name),value in sorted(costs.items(), key=lambda item: (item[0][1],item[0][0]))],
                     'products':[{'id':pid,'name':selected[pid]['name'],'value':money(product_costs[pid]),'unknown':product_unknown[pid]} for pid in selected if pid in product_costs or pid in product_unknown],
                     'series':[{'date':(start+timedelta(days=i)).isoformat(),'value':money(by_day[start+timedelta(days=i)])} for i in range(period_days)]}}
