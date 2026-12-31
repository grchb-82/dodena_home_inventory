"""Find active articles by the words of their name, for voice assistants and automations."""
from decimal import Decimal
from difflib import SequenceMatcher
import re
from sqlalchemy import text
from .stock_advanced import clean, serial

MAX_RESULTS = 10
MAX_SIMILAR = 3
MIN_STEM = 4
MIN_HEARD = 6           # letters; shorter names resemble each other too easily
CERTAIN = 0.9           # resemblance that counts as the article itself ...
AHEAD = 0.08            # ... if no other article comes this close
ALIKE = 0.72            # resemblance that is worth a question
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


def joined(known):
    """Every run of consecutive words written as one, single words included: Spülmaschinen-Tabs as Spülmaschinentabs."""
    return {''.join(known[first:last]) for first in range(len(known)) for last in range(first + 1, len(known) + 1)}


def together(wanted, known):
    """The same words, no matter whether they are written together or apart."""
    runs = {stem(run) for run in joined(known)}
    return stem(''.join(wanted)) in runs or all(stem(term) in runs for term in wanted)


def described(products):
    return [(product, words(product['name']) + words(product['brand'])) for product in products]


def matching(products, query):
    """Articles that contain all words of the query; whole words count before parts of compounds."""
    wanted = words(query)
    if not wanted:
        raise ValueError('Suchbegriff erforderlich.')
    known = described(products)

    def each(fits):
        return lambda spoken, name: all(any(fits(term, word) for word in name) for term in spoken)

    for fits in (each(same), each(same_stem), together, each(part)):
        found = [product for product, name in known if fits(wanted, name)]
        if found:
            # The exact name comes first, then short names before long ones.
            return sorted(found, key=lambda p: (words(p['name']) != wanted, len(p['name']), p['name'], p['id']))
    return []


def resemblance(spoken, known):
    """How much a name sounds like what was said, from 0 to 1, and whether its numbers are the same."""
    best, matcher = (0.0, False), SequenceMatcher(None, '', spoken)
    for run in joined(known):
        matcher.set_seq1(run)
        if matcher.real_quick_ratio() >= ALIKE and matcher.quick_ratio() >= ALIKE:
            best = max(best, (matcher.ratio(), re.findall(r'\d+', run) == re.findall(r'\d+', spoken)))
    return best


def misheard(products, query):
    """For a name that fits no article: the one that was clearly meant, and those that resemble it."""
    spoken = ''.join(words(query))
    if len(spoken) < MIN_HEARD:
        return [], []
    ranked = sorted(((*resemblance(spoken, name), product) for product, name in described(products)),
                    key=lambda entry: (-entry[0], entry[2]['name'], entry[2]['id']))
    ranked = [entry for entry in ranked if entry[0] >= ALIKE]
    if not ranked:
        return [], []
    best, same_numbers, article = ranked[0]
    alone = len(ranked) == 1 or best - ranked[1][0] >= AHEAD
    if best >= CERTAIN and same_numbers and alone:
        return [article], []
    return [], [product for ratio, _, product in ranked if best - ratio < AHEAD][:MAX_SIMILAR]


def find_articles(engine, data):
    """Stock of the matching articles for each storage location; nothing is changed.

    "similar" names articles only if none was found: whoever asked has to say whether one of them was meant.
    """
    query = clean(data['name'], 100)
    with engine.connect() as c:
        products = c.execute(text('''SELECT id,article_number,name,brand,unit,default_location_id,
            expiration_tracking,batch_tracking FROM products WHERE active=TRUE''')).mappings().all()
        found, similar = matching(products, query), []
        if not found:
            found, similar = misheard(products, query)
        # Newer locations keep an internal key in "name".
        names = {r['id']: r['name'] for r in c.execute(text(
            'SELECT id,COALESCE(display_name,name) AS name FROM locations')).mappings()}

        def entry(product):
            lots = c.execute(text('''SELECT location_id,quantity,expires_on FROM inventory
                WHERE product_id=:p AND quantity>0'''), {'p': product['id']}).mappings().all()
            default, stock = product['default_location_id'], {}
            for lot in lots:
                stock[lot['location_id']] = stock.get(lot['location_id'], Decimal(0)) + Decimal(str(lot['quantity']))
            return {
                'article_number': product['article_number'], 'name': product['name'], 'unit': product['unit'],
                'quantity': str(sum(stock.values(), Decimal(0))),
                'default_location': {'location_id': default, 'name': names.get(default, '')} if default else None,
                'needs_expiry': bool(product['expiration_tracking']), 'needs_batch': bool(product['batch_tracking']),
                'next_expiry': min((str(lot['expires_on']) for lot in lots if lot['expires_on']), default=None),
                'locations': serial({'location_id': i, 'name': names.get(i, ''), 'quantity': quantity}
                                    for i, quantity in sorted(stock.items()))}
        return {'articles': [entry(product) for product in found[:MAX_RESULTS]], 'total': len(found),
                'similar': [entry(product) for product in similar]}
