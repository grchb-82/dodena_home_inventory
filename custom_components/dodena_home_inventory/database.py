from decimal import Decimal
from importlib.util import find_spec
from sqlalchemy import create_engine, text, URL
from .const import DEFAULT_DATABASE
from .article_schema import migrate_articles
from .amazon import migrate_amazon, migrate_kaufland, migrate_shop

def migrate_dm(conn):
    migrate_shop(conn, "dm")
    conn.execute(text("ALTER TABLE product_offers ADD COLUMN IF NOT EXISTS dm_price_checked_at VARCHAR(40) NULL"))

from .email_shop import migrate_email, migrate_pickup
from .locations import migrate_delivery
from .location_v8 import migrate_locations
from .categories import migrate_categories
from .stock_advanced import migrate_stock
from .replenishment import read_plan
from .events import threshold_state
from .orders import migrate_orders
from .database_guard import DatabaseSafetyError, verify_database, verify_structure
from .identifiers import migrate_identifiers

SCHEMA = [
"""CREATE TABLE IF NOT EXISTS schema_version (id INT PRIMARY KEY, version INT NOT NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
"""CREATE TABLE IF NOT EXISTS products (id BIGINT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(255) NOT NULL, barcode VARCHAR(64), unit VARCHAR(32) NOT NULL DEFAULT 'Stück', min_stock DECIMAL(14,3) NOT NULL DEFAULT 0, target_stock DECIMAL(14,3) NOT NULL DEFAULT 0, active BOOLEAN NOT NULL DEFAULT TRUE, CHECK (min_stock >= 0 AND target_stock >= min_stock)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
"""CREATE TABLE IF NOT EXISTS locations (id BIGINT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(255) NOT NULL UNIQUE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
"""CREATE TABLE IF NOT EXISTS inventory (id BIGINT AUTO_INCREMENT PRIMARY KEY, product_id BIGINT NOT NULL, location_id BIGINT NOT NULL, quantity DECIMAL(14,3) NOT NULL DEFAULT 0, expires_on DATE, FOREIGN KEY (product_id) REFERENCES products(id), FOREIGN KEY (location_id) REFERENCES locations(id), CHECK (quantity >= 0)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
"""CREATE TABLE IF NOT EXISTS suppliers (id BIGINT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(255) NOT NULL, website VARCHAR(2048)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
"""CREATE TABLE IF NOT EXISTS product_offers (id BIGINT AUTO_INCREMENT PRIMARY KEY, product_id BIGINT NOT NULL, supplier_id BIGINT NOT NULL, sku VARCHAR(255), url VARCHAR(2048), pack_size DECIMAL(14,3) NOT NULL DEFAULT 1, price DECIMAL(14,2), currency CHAR(3) NOT NULL DEFAULT 'EUR', FOREIGN KEY (product_id) REFERENCES products(id), FOREIGN KEY (supplier_id) REFERENCES suppliers(id), CHECK (pack_size > 0)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
"""CREATE TABLE IF NOT EXISTS stock_movements (id BIGINT AUTO_INCREMENT PRIMARY KEY, product_id BIGINT NOT NULL, location_id BIGINT NOT NULL, inventory_id BIGINT, quantity_delta DECIMAL(14,3) NOT NULL, reason VARCHAR(255), event_key VARCHAR(255) UNIQUE, created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (product_id) REFERENCES products(id), FOREIGN KEY (location_id) REFERENCES locations(id), FOREIGN KEY (inventory_id) REFERENCES inventory(id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
"""CREATE TABLE IF NOT EXISTS orders (id BIGINT AUTO_INCREMENT PRIMARY KEY, supplier_id BIGINT NOT NULL, status VARCHAR(32) NOT NULL DEFAULT 'draft', external_ref VARCHAR(255), created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (supplier_id) REFERENCES suppliers(id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
"""CREATE TABLE IF NOT EXISTS order_items (id BIGINT AUTO_INCREMENT PRIMARY KEY, order_id BIGINT NOT NULL, product_id BIGINT NOT NULL, offer_id BIGINT, quantity DECIMAL(14,3) NOT NULL, received_quantity DECIMAL(14,3) NOT NULL DEFAULT 0, FOREIGN KEY (order_id) REFERENCES orders(id), FOREIGN KEY (product_id) REFERENCES products(id), FOREIGN KEY (offer_id) REFERENCES product_offers(id), CHECK (quantity > 0 AND received_quantity >= 0 AND received_quantity <= quantity)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]

def make_engine(data):
    if data['database'] != DEFAULT_DATABASE or data['username'].lower() in ('root', 'service', ''):
        raise DatabaseSafetyError('Nur die eigene Inventory-Datenbank mit separatem Benutzer ist zulässig.')
    driver = 'mysqldb' if find_spec('MySQLdb') else 'pymysql' if find_spec('pymysql') else None
    if driver is None:
        raise ImportError('No existing MariaDB driver found')
    return create_engine(URL.create('mysql+' + driver, username=data['username'], password=data['password'], host=data['host'], port=data['port'], database=data['database'], query={'charset':'utf8mb4'}), hide_parameters=True, pool_timeout=10, pool_pre_ping=True, pool_size=2, max_overflow=0, connect_args={'connect_timeout': 5, 'read_timeout': 10, 'write_timeout': 10})

def probe(data):
    engine = make_engine(data)
    try:
        with engine.connect() as conn:
            verify_database(conn)
    finally:
        engine.dispose()

def initialize(data):
    engine = make_engine(data)
    try:
        with engine.begin() as conn:
            verify_database(conn)
            conn.execute(text(SCHEMA[0]))
            version = conn.execute(text('SELECT version FROM schema_version WHERE id=1')).scalar_one_or_none()
            if version not in (None, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13):
                raise ValueError('Unsupported database schema version')
            for ddl in SCHEMA[1:]:
                conn.execute(text(ddl))
            if version in (None, 1):
                migrate_articles(conn)
                conn.execute(text('INSERT INTO schema_version (id, version) VALUES (1, 2) ON DUPLICATE KEY UPDATE version=2'))
            if version in (None, 1, 2):
                migrate_amazon(conn)
                conn.execute(text("UPDATE schema_version SET version=3 WHERE id=1"))
            if version not in (4, 5, 6, 7, 8, 9, 10, 11, 12, 13):
                migrate_kaufland(conn)
                conn.execute(text("UPDATE schema_version SET version=4 WHERE id=1"))
            if version not in (5, 6, 7, 8, 9, 10, 11, 12, 13):
                migrate_email(conn)
                conn.execute(text("UPDATE schema_version SET version=5 WHERE id=1"))
            if version not in (6, 7, 8, 9, 10, 11, 12, 13):
                migrate_delivery(conn)
                conn.execute(text("UPDATE schema_version SET version=6 WHERE id=1"))
            if version not in (7, 8, 9, 10, 11, 12, 13):
                migrate_pickup(conn)
                conn.execute(text("UPDATE schema_version SET version=7 WHERE id=1"))
            if version not in (8, 9, 10, 11, 12, 13):
                migrate_locations(conn)
                conn.execute(text("UPDATE schema_version SET version=8 WHERE id=1"))
            if version not in (9, 10, 11, 12, 13):
                migrate_categories(conn)
                conn.execute(text("UPDATE schema_version SET version=9 WHERE id=1"))
            if version not in (10, 11, 12, 13):
                migrate_stock(conn)
                conn.execute(text("UPDATE schema_version SET version=10 WHERE id=1"))
            if version not in (11, 12, 13):
                migrate_orders(conn)
                conn.execute(text("UPDATE schema_version SET version=11 WHERE id=1"))
            if version not in (12, 13):
                migrate_identifiers(conn)
                conn.execute(text("UPDATE schema_version SET version=12 WHERE id=1"))
            if version != 13:
                migrate_dm(conn)
                conn.execute(text("UPDATE schema_version SET version=13 WHERE id=1"))
            verify_structure(conn)
        return engine
    except Exception:
        engine.dispose()
        raise

def snapshot(engine):
    with engine.connect() as conn:
        result = dict(conn.execute(text('''SELECT
          (SELECT version FROM schema_version WHERE id=1) AS schema_version,
          (SELECT COUNT(*) FROM products WHERE active=TRUE) AS products,
          (SELECT COUNT(*) FROM locations) AS locations''')).mappings().one())
        plans = read_plan(conn, include_all=True)
        result["low_stock"] = sum(1 for plan in plans if Decimal(plan["need"]) > 0)
        result["thresholds"] = threshold_state(plans)
        return result
