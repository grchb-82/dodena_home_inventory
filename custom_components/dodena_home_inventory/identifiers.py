"""Product and location identifiers. Scans resolve objects, never book automatically."""
import re
from uuid import uuid4
from sqlalchemy import text
from .stock_advanced import ident, serial


def migrate_identifiers(connection):
    connection.execute(text('''CREATE TABLE IF NOT EXISTS identifiers (
        id BIGINT AUTO_INCREMENT PRIMARY KEY,
        kind VARCHAR(16) NOT NULL,
        code VARCHAR(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,
        product_id BIGINT NULL, location_id BIGINT NULL,
        UNIQUE KEY uq_identifier (kind, code),
        FOREIGN KEY (product_id) REFERENCES products(id),
        FOREIGN KEY (location_id) REFERENCES locations(id),
        CHECK (kind IN ('barcode','qr','nfc')),
        CHECK ((product_id IS NULL) <> (location_id IS NULL)),
        CHECK (kind <> 'barcode' OR product_id IS NOT NULL)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4'''))


def normalize_code(kind, value):
    if not isinstance(value, str):
        raise ValueError('Kennung muss Text sein.')
    code = value.strip()
    if kind in ('qr', 'nfc'):
        prefix = 'https://www.home-assistant.io/tag/'
        if code.startswith(prefix):
            code = code[len(prefix):]
    if not code or len(code) > 100 or any(ord(char) < 32 for char in code):
        raise ValueError('Ungültige Kennung.')
    if kind == 'barcode':
        if not re.fullmatch(r'[0-9]{8}|[0-9]{12}|[0-9]{13}', code):
            raise ValueError('EAN-8, UPC-A oder EAN-13 erforderlich.')
        digits = [int(char) for char in reversed(code)]
        if (digits[0] + sum(digit * (3 if i % 2 else 1) for i, digit in enumerate(digits[1:], 1))) % 10:
            raise ValueError('Barcode-Prüfziffer falsch.')
        # UPC-A and its EAN-13 representation identify the same item.
        return code.zfill(13) if len(code) == 12 else code
    if kind in ('qr', 'nfc'):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', code):
            raise ValueError('Ungültige HA-Tag-ID.')
        return code
    raise ValueError('Unbekannter Kennungstyp.')


def list_identifiers(engine):
    with engine.connect() as connection:
        return serial(connection.execute(text('SELECT * FROM identifiers ORDER BY id')).mappings())


def lookup(engine, kind, value):
    code = normalize_code(kind, value)
    with engine.connect() as connection:
        # QR and NFC share the HA tag namespace.
        kinds = "('qr','nfc')" if kind in ('qr', 'nfc') else "('barcode')"
        rows = [dict(row) for row in connection.execute(text(f'SELECT product_id,location_id FROM identifiers WHERE kind IN {kinds} AND code=:code'), {'code': code}).mappings()]
        if kind == 'barcode':
            legacy = code[1:] if len(code) == 13 and code.startswith('0') else code
            rows += [{'product_id': row[0], 'location_id': None} for row in connection.execute(text('SELECT id FROM products WHERE barcode IN (:code,:legacy)'), {'code': code, 'legacy': legacy})]
        targets = {(row['product_id'], row['location_id']) for row in rows}
        if len(targets) != 1:
            raise ValueError('Kennung nicht gefunden oder nicht eindeutig.')
        product, location = targets.pop()
        if product is not None and not connection.execute(
                text('SELECT id FROM products WHERE id=:id AND active=TRUE'), {'id': product}).first():
            raise ValueError('Der zugeordnete Artikel ist archiviert.')
        return {'product_id': product, 'location_id': location, 'code': code}


def ensure_barcode_available(connection, code, product_id):
    """Protect the legacy article field and the additional barcode list together.

    The caller holds the shared schema-row lock. Existing legacy fields are not
    rewritten automatically. UPC-A and its 13-digit equivalent are one code.
    """
    legacy = code[1:] if len(code) == 13 and code.startswith('0') else code
    params = {'code': code, 'legacy': legacy, 'product': product_id}
    old = connection.execute(text('''SELECT id FROM products
        WHERE barcode IN (:code, :legacy) AND (:product IS NULL OR id<>:product)'''), params).first()
    extra = connection.execute(text('''SELECT id FROM identifiers
        WHERE kind='barcode' AND code=:code
          AND (:product IS NULL OR product_id<>:product)'''), params).first()
    if old or extra:
        raise ValueError('Barcode bereits einem anderen Artikel zugeordnet.')


def save_identifier(engine, data):
    kind = data.get('kind')
    raw = data.get('code', '')
    if kind == 'qr' and isinstance(raw, str) and not raw.strip():
        raw = uuid4().hex
    code = normalize_code(kind, raw)
    product = data.get('product_id')
    location = data.get('location_id')
    if (product is None) == (location is None) or (kind == 'barcode' and product is None):
        raise ValueError('Genau ein Ziel auswählen.')
    if product is not None:
        product = ident(product)
    if location is not None:
        location = ident(location)
    with engine.begin() as connection:
        # Serialize mapping changes on the schema row, including QR/NFC collisions.
        suffix = ' FOR UPDATE' if connection.dialect.name != 'sqlite' else ''
        connection.execute(text('SELECT version FROM schema_version WHERE id=1' + suffix)).one()
        if product is not None:
            if not connection.execute(text('SELECT id FROM products WHERE id=:id AND active=TRUE'), {'id': product}).first():
                raise ValueError('Aktiver Artikel nicht gefunden.')
        else:
            if not connection.execute(text('SELECT id FROM locations WHERE id=:id'), {'id': location}).first():
                raise ValueError('Lagerort nicht gefunden.')
        if kind in ('qr', 'nfc') and connection.execute(text("SELECT id FROM identifiers WHERE kind IN ('qr','nfc') AND code=:code"), {'code': code}).first():
            raise ValueError('Tag bereits zugeordnet.')
        if kind == 'barcode':
            ensure_barcode_available(connection, code, product)
            if connection.execute(text("SELECT id FROM identifiers WHERE kind='barcode' AND code=:code"), {'code': code}).first():
                raise ValueError('Barcode bereits zugeordnet.')
        result = connection.execute(text('INSERT INTO identifiers(kind,code,product_id,location_id) VALUES(:kind,:code,:p,:l)'), {'kind': kind, 'code': code, 'p': product, 'l': location})
        return {'id': result.lastrowid, 'code': code}


def delete_identifier(engine, data):
    with engine.begin() as connection:
        connection.execute(text('DELETE FROM identifiers WHERE id=:id'), {'id': ident(data.get('id'))})
    return {'ok': True}


def qr_matrix(code):
    """Produce a local QR matrix, including four-module quiet zone."""
    import qrcode
    qr = qrcode.QRCode(border=4)
    qr.add_data('https://www.home-assistant.io/tag/' + normalize_code('qr', code))
    qr.make(fit=True)
    return qr.get_matrix()
