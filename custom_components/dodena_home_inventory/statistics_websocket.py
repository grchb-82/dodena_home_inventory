"""Read-only, admin-only statistics and forecast endpoint."""
import logging
import voluptuous as vol
from homeassistant.components import websocket_api
from .const import DOMAIN
from .statistics import get_statistics
from .services import strict_id

_LOGGER = logging.getLogger(__name__)

@websocket_api.websocket_command({
    vol.Required('type'): DOMAIN + '/statistics/list',
    vol.Optional('start'): vol.All(str, vol.Match(r'^\d{4}-\d{2}-\d{2}$')),
    vol.Optional('end'): vol.All(str, vol.Match(r'^\d{4}-\d{2}-\d{2}$')),
    vol.Optional('product_id'): strict_id,
    vol.Optional('category_id'): strict_id,
    vol.Optional('location_id'): strict_id,
})
@websocket_api.require_admin
@websocket_api.async_response
async def statistics_list(hass, connection, msg):
    from .websocket import coordinator
    try:
        from .settings_websocket import preferences
        options = await preferences(hass)
        data = await hass.async_add_executor_job(get_statistics, coordinator(hass).engine,
                                                  msg, hass.config.time_zone or 'UTC', None, options)
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_statistics', str(exc))
    except Exception:
        _LOGGER.error('Inventory statistics failed')
        connection.send_error(msg['id'], 'inventory_error', 'Statistiken nicht verfügbar.')
    else:
        connection.send_result(msg['id'], data)
