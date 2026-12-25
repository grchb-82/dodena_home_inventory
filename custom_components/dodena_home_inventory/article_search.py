"""Find active articles by the words of their name, for voice assistants and automations."""
from decimal import Decimal
import re
from sqlalchemy import text
from .stock_advanced import clean, serial

MAX_RESULTS = 10
MIN_STEM = 4
ENDINGS = ('en', 'er', 'n', 'e', 's')


def words(value):
    """Words in lower case; umlauts stay, ß counts as ss."""
    return re.findall(r'\w+', str(value or '').casefold())


def stem(word):
    """Bring simple German plurals and their singular together, e.g. Batterien and Batterie."""
    for ending in ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= MIN_STEM:
            return word[:-len(ending)]
    return word


def same(term, word):
    return term == word


def same_stem(term, word):
    return stem(term) == stem(word)


def part(term, word):
    """German compounds: Pulver finds Waschpulver, Wasch finds it as well."""
    return len(term) > 1 and (word.startswith(stem(term)) or word.endswith((term, stem(term))))


def matching(products, query):
    """Articles that contain all words of the query; whole words count before parts of compounds."""
    wanted = words(query)
    if not wanted:
        raise ValueError('Suchbegriff erforderlich.')
    described = [(product, words(product['name']) + words(product['brand'])) for product in products]
    for fits in (same, same_stem, part):
        found = [product for product, known in described
                 if all(any(fits(term, word) for word in known) for term in wanted)]
        if found:
            # The exact name comes first, then short names before long ones.
            return sorted(found, key=lambda p: (words(p['name']) != wanted, len(p['name']), p['name'], p['id']))
    return []


def find_articles(engine, data):
    """Stock of the matching articles for each storage location; nothing is changed."""
    query = clean(data['name'], 100)
    with engine.connect() as c:
        products = c.execute(text('''SELECT id,article_number,name,brand,unit,default_location_id,
            expiration_tracking,batch_tracking FROM products WHERE active=TRUE''')).mappings().all()
        found = matching(products, query)
        names = {r['id']: r['name'] for r in c.execute(text('SELECT id,name FROM locations')).mappings()}
        articles = []
        for product in found[:MAX_RESULTS]:
            lots = c.execute(text('''SELECT location_id,quantity,expires_on FROM inventory
                WHERE product_id=:p AND quantity>0'''), {'p': product['id']}).mappings().all()
            default, stock = product['default_location_id'], {}
            for lot in lots:
                stock[lot['location_id']] = stock.get(lot['location_id'], Decimal(0)) + Decimal(str(lot['quantity']))
            articles.append({
                'article_number': product['article_number'], 'name': product['name'], 'unit': product['unit'],
                'quantity': str(sum(stock.values(), Decimal(0))),
                'default_location': {'location_id': default, 'name': names.get(default, '')} if default else None,
                'needs_expiry': bool(product['expiration_tracking']), 'needs_batch': bool(product['batch_tracking']),
                'next_expiry': min((str(lot['expires_on']) for lot in lots if lot['expires_on']), default=None),
                'locations': serial({'location_id': i, 'name': names.get(i, ''), 'quantity': quantity}
                                    for i, quantity in sorted(stock.items()))})
        return {'articles': articles, 'total': len(found)}
