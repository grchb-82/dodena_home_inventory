"""Validated dm identifiers and observed catalogue response formats (read only)."""
import json
import re
from urllib.parse import urlsplit
from decimal import Decimal

DAN = re.compile(r'[0-9]{7}\Z')
GTIN = re.compile(r'(?:[0-9]{8}|[0-9]{12,14})\Z')
STORE = re.compile(r'[A-Za-z0-9]{1,20}\Z')


def dan_from(value):
    value = value.strip()
    if DAN.fullmatch(value):
        return value
    u = urlsplit(value)
    if u.scheme != 'https' or u.hostname not in ('dm.de', 'www.dm.de') or u.username or u.password or u.port not in (None, 443):
        raise ValueError('Bitte eine dm.de-Produktadresse verwenden.')
    match = re.fullmatch(r'/applink/p/d/([0-9]{7})/[^/]+/?', u.path) or re.fullmatch(r'/product/grid/([0-9]{7})/?', u.path)
    if match:
        return match[1]
    raise ValueError('DAN nicht im Link enthalten. Bitte über MCP suchen oder DAN eingeben.')


def valid_gtin(code):
    return isinstance(code, str) and bool(GTIN.fullmatch(code)) and sum(int(c)*(3 if i%2 else 1) for i,c in enumerate(reversed(code)))%10==0


def same_gtin(a,b):
    return valid_gtin(a) and valid_gtin(b) and a.zfill(14)==b.zfill(14)


def split_row(line, separator):
    """Split the observed TOON tabular dialect, respecting JSON-quoted cells."""
    cells = []
    while True:
        if line.startswith('"'):
            value, end = json.JSONDecoder().raw_decode(line)
            if not isinstance(value, str):
                raise ValueError('Ungültiger dm-Tabellenwert.')
            rest = line[end:]
            if rest and not rest.startswith(separator):
                raise ValueError('Ungültige dm-Tabellenzeile.')
            cells.append(value)
            if not rest:
                return cells
            line = rest[1:]
        else:
            value, delim, line = line.partition(separator)
            cells.append(value)
            if not delim:
                return cells


def rows(result):
    """Decode only observed dm table/JSON variants; never interpret instruction text."""
    if not isinstance(result, dict) or result.get('isError'):
        raise ValueError('dm meldet einen Fehler.')
    value = result.get('structuredContent', {}).get('result')
    if isinstance(value, dict) and isinstance(value.get('products'), list):
        output = value['products']
        if len(output) > 50 or any(not isinstance(item, dict) for item in output):
            raise ValueError('Ungültige dm-Produktliste.')
        return output
    if not isinstance(value, str) or len(value) > 2_000_000:
        raise ValueError('Unbekanntes dm-Antwortformat.')
    if value.startswith('["'):
        wrapper = json.loads(value)
        if len(wrapper) != 1 or not isinstance(wrapper[0], str):
            raise ValueError('Unbekanntes dm-Antwortformat.')
        value = wrapper[0]
    lines = value.splitlines()
    header = re.fullmatch(r'\w*\[(\d{1,3})\]\{([^{}]+)\}:', lines[0]) if lines else None
    if not header or int(header[1]) > 50:
        raise ValueError('Unbekanntes dm-Tabellenformat.')
    sep = '|' if '|' in header[2] else ','
    keys = header[2].split(sep)
    if len(keys) > 100 or len(set(keys)) != len(keys) or any(not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*',k) for k in keys):
        raise ValueError('Ungültige dm-Tabellenspalten.')
    output = []
    for line in lines[1:]:
        if not line.startswith('  '):
            continue  # Non-table footer in the observed search result.
        cells = split_row(line[2:], sep)
        if len(cells) != len(keys):
            raise ValueError('Ungültige dm-Tabellenzeile.')
        output.append(dict(zip(keys, cells)))
    if len(output) != int(header[1]):
        raise ValueError('Ungültige dm-Tabelle.')
    return output


def product(row):
    dan, gtin = str(row.get('dan','')), str(row.get('gtin',''))
    if not DAN.fullmatch(dan) or not valid_gtin(gtin) or str(row.get('found', True)).lower() != 'true':
        return None
    name = str(row.get('title') or row.get('productName') or '')[:255]
    if not name.strip():
        return None
    raw_price = str(row.get('price','')).replace('\u00a0',' ').strip()
    price = str(Decimal(raw_price[:-1].strip().replace(',','.'))) if re.fullmatch(r'[0-9]{1,9},[0-9]{2}\s*€',raw_price) else None
    image = str(row.get('image',''))[:2048]
    try:
        u = urlsplit(image)
        if u.scheme != 'https' or u.hostname != 'products.dm-static.com' or u.username or u.password or u.port not in (None,443):
            image = ''
    except ValueError:
        image = ''
    return {'dan':dan,'gtin':gtin,'name':name,'brand':str(row.get('brand',''))[:150],
            'description':str(row.get('description',''))[:4000],
            'url':'https://www.dm.de/product/grid/'+dan,'image':image,'price':price,
            'category':str(row.get('category',''))[:255],
            'purchasable': {'true':True,'false':False}.get(str(row.get('purchasable','')).lower())}
