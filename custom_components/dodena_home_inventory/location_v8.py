"""HA-linked hierarchical storage and structured delivery addresses."""
from uuid import uuid4
from sqlalchemy import text

FIELDS = ('recipient', 'street', 'house_number', 'postal_code', 'city', 'country')
LIMITS = (255, 255, 32, 20, 150, 100)


def migrate_locations(conn):
    conn.execute(text("""ALTER TABLE locations
      ADD COLUMN IF NOT EXISTS display_name VARCHAR(255) NULL,
      ADD COLUMN IF NOT EXISTS kind VARCHAR(16) NOT NULL DEFAULT 'legacy',
      ADD COLUMN IF NOT EXISTS ha_area_id VARCHAR(255) NULL,
      ADD COLUMN IF NOT EXISTS ha_floor_id VARCHAR(255) NULL,
      ADD COLUMN IF NOT EXISTS description TEXT NULL"""))
    conn.execute(text("""CREATE TABLE IF NOT EXISTS location_addresses (
      location_id BIGINT PRIMARY KEY, recipient VARCHAR(255), street VARCHAR(255) NOT NULL,
      house_number VARCHAR(32) NOT NULL, postal_code VARCHAR(20) NOT NULL,
      city VARCHAR(150) NOT NULL, country VARCHAR(100),
      FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE CASCADE
      ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"""))


def format_address(r):
    if not r.get('street'):
        return ''
    return '\n'.join(s for s in (r.get('recipient'), f"{r['street']} {r['house_number']}", f"{r['postal_code']} {r['city']}", r.get('country')) if s)


def list_locations(conn):
    rows = [dict(r) for r in conn.execute(text('''SELECT l.id, COALESCE(l.display_name,l.name) AS name,
      l.parent_id,l.kind,l.ha_area_id,l.ha_floor_id,l.description,l.delivery_address AS legacy_address,
      a.recipient,a.street,a.house_number,a.postal_code,a.city,a.country
      FROM locations l LEFT JOIN location_addresses a ON l.id=a.location_id
      ORDER BY COALESCE(l.display_name,l.name),l.id''')).mappings()]
    for r in rows:
        r['delivery_address'] = format_address(r) or r['legacy_address'] or ''
    return rows


def clean(value, limit, multiline=False):
    if not isinstance(value, str) or len(value)>limit or any(ord(c)<32 and (not multiline or c not in '\r\n\t') for c in value):
        raise ValueError('Ungültige Eingabe.')
    return value.strip()


def save_location(engine, data, areas):
    kind = data.get('kind')
    if kind not in ('building','area','storage','floor','legacy'):
        raise ValueError('Ungültiger Lagerorttyp.')
    ident, parent = data.get('id'), data.get('parent_id')
    for v in (ident,parent):
        if v is not None and (type(v) is not int or v<1): raise ValueError('Ungültige ID.')
    name = clean(data.get('name',''),255)
    description = clean(data.get('description',''),2000,True)
    legacy = clean(data.get('legacy_address',''),2000,True)
    address = {k:clean(data.get(k,''),n) for k,n in zip(FIELDS,LIMITS)}
    if any(address.values()) and not all(address[k] for k in ('street','house_number','postal_code','city')):
        raise ValueError('Straße, Hausnummer, PLZ und Ort sind gemeinsam erforderlich.')
    if any(address.values()): legacy = ''
    area_id = data.get('ha_area_id') or None
    floor_id = None
    with engine.begin() as c:
        # Serialize hierarchy edits including implicit floor creation.
        c.execute(text('SELECT version FROM schema_version WHERE id=1 FOR UPDATE')).scalar_one()
        rows={r['id']:dict(r) for r in c.execute(text('SELECT * FROM locations ORDER BY id FOR UPDATE')).mappings()}
        old=rows.get(ident)
        if ident is not None and not old: raise ValueError('Lagerort nicht gefunden.')
        if parent is not None and parent not in rows: raise ValueError('Übergeordneter Lagerort nicht gefunden.')
        def chain(start):
            seen={ident} if ident is not None else set()
            while start is not None:
                if start in seen or start not in rows: raise ValueError('Zyklische Lagerorthierarchie.')
                seen.add(start); row=rows[start]; yield row; start=row['parent_id']
        list(chain(parent))
        if old and old['name']=='Nicht zugeordnet': raise ValueError('Systemlagerort kann nicht geändert werden.')
        if old and old['kind'] not in ('legacy',kind): raise ValueError('Typ eines bestehenden Lagerorts kann nicht geändert werden.')
        if kind=='building':
            if parent is not None: raise ValueError('Gebäude sind oberste Ebene.')
            area_id=None
        elif kind=='area':
            if not isinstance(area_id,str) or area_id not in areas: raise ValueError('HA-Bereich auswählen.')
            area=areas[area_id]; name=area['name']; floor_id=area['floor_id']
            if any(r['id']!=ident and r['kind']=='area' and r['ha_area_id']==area_id for r in rows.values()): raise ValueError('Dieser HA-Bereich ist bereits zugeordnet.')
            if parent is not None and rows[parent]['kind']=='floor': parent=rows[parent]['parent_id']
            if parent is not None and rows[parent]['kind']!='building': raise ValueError('Für Bereiche ein Gebäude oder kein Gebäude auswählen.')
            if floor_id:
                floor=next((r for r in rows.values() if r['kind']=='floor' and r['ha_floor_id']==floor_id and r['parent_id']==parent),None)
                if floor: parent=floor['id']
                else:
                    parent=c.execute(text("INSERT INTO locations (name,display_name,kind,parent_id,ha_floor_id) VALUES (:key,:name,'floor',:parent,:floor)"),{'key':'dhi:'+uuid4().hex,'name':area['floor_name'],'parent':parent,'floor':floor_id}).lastrowid
        elif kind=='storage':
            if parent is None or rows[parent]['kind'] not in ('area','storage','legacy'): raise ValueError('Übergeordneten Bereich oder Lagerort auswählen.')
            ancestor=next((r for r in chain(parent) if r['kind']=='area'),None)
            if not ancestor or ancestor['ha_area_id'] not in areas: raise ValueError('Der übergeordnete Lagerort benötigt einen gültigen HA-Bereich.')
            area_id=None
        elif kind=='floor':
            if not old or old['kind']!='floor': raise ValueError('Etagen werden automatisch aus HA übernommen.')
            parent=old['parent_id']; floor_id=old['ha_floor_id']; name=old['display_name'] or old['name']; area_id=None
        else:
            if not old or old['kind']!='legacy': raise ValueError('Neue Lagerorte benötigen einen HA-Bereich.')
            # Existing unmapped data stays editable and is not silently reassigned.
            area_id=None
        if not name: raise ValueError('Name ist erforderlich.')
        if any(r['id']!=ident and r['parent_id']==parent and (r['display_name'] or r['name']).casefold()==name.casefold() for r in rows.values()): raise ValueError('Dieser Name existiert bereits auf dieser Ebene.')
        args={'name':name,'parent':parent,'kind':kind,'area':area_id,'floor':floor_id,'description':description or None,'legacy':legacy or None,'id':ident}
        if ident is None:
            ident=c.execute(text('''INSERT INTO locations (name,display_name,parent_id,kind,ha_area_id,ha_floor_id,description,delivery_address)
                VALUES (:key,:name,:parent,:kind,:area,:floor,:description,:legacy)'''),dict(args,key='dhi:'+uuid4().hex)).lastrowid
        else:
            c.execute(text('''UPDATE locations SET display_name=:name,parent_id=:parent,kind=:kind,ha_area_id=:area,ha_floor_id=:floor,
                description=:description,delivery_address=:legacy WHERE id=:id'''),args)
        c.execute(text('DELETE FROM location_addresses WHERE location_id=:id'),{'id':ident})
        if any(address.values()):
            c.execute(text('''INSERT INTO location_addresses (location_id,recipient,street,house_number,postal_code,city,country)
              VALUES (:id,:recipient,:street,:house_number,:postal_code,:city,:country)'''),dict(address,id=ident))
    return {'id':ident}
