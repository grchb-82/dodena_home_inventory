"""Read-only catalogue operations. Exact product matches are mandatory for prices."""
from datetime import datetime, timezone
from .dm import DAN, STORE, valid_gtin, same_gtin, rows, product
from .mcp_client import Client


def search(client, query):
    stamp = datetime.now(timezone.utc).isoformat()
    products = [item for row in rows(client.call('searchProducts',{'query':query})) if (item:=product(row))]
    for item in products:
        item['price_checked_at'] = stamp if item['price'] is not None else None
        item['details'] = False
    return products


def lookup(query, client_factory=Client):
    query = query.strip()
    if not query or len(query)>120:
        raise ValueError('Ungültiger Suchbegriff.')
    client = client_factory(); client.connect()
    by_dan = bool(DAN.fullmatch(query))
    if not by_dan and not valid_gtin(query):
        if query.isdecimal():
            raise ValueError('Ungültige DAN / GTIN.')
        return search(client, query)
    key = 'dans' if by_dan else 'gtins'
    details = rows(client.call('getProductDetails',{key:[int(query)]}))
    result = [p for row in details if (p:=product(row)) and (p['dan']==query if by_dan else same_gtin(p['gtin'],query))]
    if len(result)!=1:
        return []
    item=result[0];item['details']=True;item['price_checked_at']=None
    # Do not lose valid product details if a separate price query fails.
    try:
        candidates=search(client,query)
        matching=[p for p in candidates if p['dan']==item['dan'] and same_gtin(p['gtin'],item['gtin'])]
        if len(matching)==1:
            item.update({k:matching[0][k] for k in ('price','purchasable','price_checked_at','category')})
    except (ValueError, OSError):
        pass
    return result


def stores(location, client_factory=Client):
    client=client_factory();client.connect()
    result=[]
    for row in rows(client.call('findNearbyStores',{'location':location,'min_results':5})):
        store=str(row.get('storeId',''))
        if STORE.fullmatch(store):
            result.append({'storeId':store,'city':str(row.get('city',''))[:120],'street':str(row.get('street',''))[:200]})
    return result


def availability(dan, store, client_factory=Client):
    if not DAN.fullmatch(dan) or not STORE.fullmatch(store):
        raise ValueError('Ungültige Artikel- oder Filialkennung.')
    client=client_factory();client.connect()
    result=client.call('getStoreAvailability',{'dans':[int(dan)],'storeIds':[store]})
    raw=result.get('structuredContent',{}).get('result')
    # The live response shape has not yet been captured. Display the bounded
    # data as a momentary report, not a parsed availability guarantee.
    import json
    if not isinstance(raw,(str,list,dict)) or len(json.dumps(raw,ensure_ascii=False))>20000:
        raise ValueError('Unbekanntes Antwortformat.')
    return raw
