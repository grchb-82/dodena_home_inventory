"""HA events for committed stock changes and observed threshold transitions."""
from decimal import Decimal
import logging
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def booking_event(hass, result, context=None):
    """Called only after the database transaction has committed successfully.

    No event for duplicate requests or transactions with no actual change.
    Only stock-related fields are published; notes and user IDs remain private.
    """
    booking = result.get('booking')
    if result.get('duplicate') or not booking or not booking['changes']:
        return
    changes = booking['changes']
    locations = {row['location_id'] for row in changes}
    payload = {**booking, 'quantity_delta': str(sum((Decimal(row['quantity_delta']) for row in changes), Decimal(0))),
               'location_id': next(iter(locations)) if len(locations) == 1 else None}
    try:
        hass.bus.async_fire(DOMAIN + '_stock_changed', payload, context=context)
    except Exception:
        # Notification failure must not make a committed booking look failed.
        _LOGGER.error('Inventory stock event could not be published')


def threshold_state(plans):
    """Keep the physical minimum distinct from the projected reorder threshold."""
    minimum, demand = {}, {}
    for plan in plans:
        base = {'product_id': plan['product_id'], 'article_number': plan['article_number'], 'name': plan['name'], 'unit': plan['unit']}
        for scope in plan['scopes']:
            if Decimal(scope['target_stock']) > 0 and Decimal(scope['stock']) <= Decimal(scope['min_stock']):
                minimum[(plan['product_id'], scope['location_id'])] = {**base, **scope}
        if Decimal(plan['need']) > 0:
            demand[plan['product_id']] = {**base, 'need': plan['need'], 'scopes': plan['scopes'], 'blocked': plan['blocked']}
    return minimum, demand


def new_threshold_events(previous, current):
    """Only rising edges; initial observation is a silent baseline."""
    if previous is None:
        return []
    names = ('minimum_reached', 'reorder_needed')
    return [(DOMAIN + '_' + name, data) for name, old, new in zip(names, previous, current)
            for key, data in new.items() if key not in old]
