"""Conservative consumption estimates, without changing inventory or orders."""
from datetime import timedelta
from decimal import Decimal, ROUND_CEILING


def estimate(stock, minimum, daily_consumption, first_day, today, window=30, minimum_days=7):
    """Use completed calendar days only; include days without consumption.

    At least seven observed days and two distinct consumption days are needed.
    The first recorded movement is an observation boundary, not a proof of
    complete consumption records. Estimates are not guaranteed availability.
    """
    start = today - timedelta(days=window)
    if first_day is None:
        return None
    start = max(start, first_day)
    days = (today - start).days
    selected = [quantity for day, quantity in daily_consumption.items()
                if start <= day < today and quantity > 0]
    if days < minimum_days or len(selected) < 2:
        return None
    average = sum(selected, Decimal(0)) / days
    def remaining(quantity):
        return str((max(Decimal(0), quantity) / average).quantize(Decimal('0.1')))
    empty_days = int((stock / average).to_integral_value(rounding=ROUND_CEILING))
    return {
        'observed_days': days,
        'consumption_days': len(selected),
        'daily_average': str(average.quantize(Decimal('0.000001'))),
        'days_remaining': remaining(stock),
        'days_to_minimum': None if minimum is None else remaining(stock - minimum),
        'estimated_empty_on': (today + timedelta(days=empty_days)).isoformat() if empty_days <= 36500 else None,
        'series': [{'date': (today + timedelta(days=day)).isoformat(),
                    'stock': str(max(Decimal(0), stock-average*day).quantize(Decimal('0.001')))}
                   for day in range(31)],
    }
