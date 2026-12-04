"""One decimal input format for all units (including fractional pieces)."""
from decimal import Decimal, InvalidOperation
import re


def decimal_input(value, *, places=3, maximum='99999999999.999', zero=True, signed=False):
    """Accept a single decimal separator, never a thousands separator."""
    raw = str(value).strip().replace(',', '.')
    try:
        if not re.fullmatch(r'[+-]?\d+(?:\.\d+)?', raw):
            raise ValueError()
        amount = Decimal(raw)
        if abs(amount) > Decimal(maximum) or (amount < 0 and not signed):
            raise ValueError()
        if not zero and not amount:
            raise ValueError()
        if amount != amount.quantize(Decimal(1).scaleb(-places)):
            raise ValueError()
        return amount
    except (ValueError, InvalidOperation):
        raise ValueError(f'Ungültige Menge (maximal {places} Nachkommastellen).') from None
