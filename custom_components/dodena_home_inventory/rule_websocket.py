"""Admin-only graphical rule configuration endpoints."""
import logging
import voluptuous as vol
from homeassistant.components import websocket_api
from .const import DOMAIN
_LOGGER = logging.getLogger(__name__)


def make_command(name):
    schema = {vol.Required('type'): DOMAIN + '/rules/' + name}
    if name == 'save': schema[vol.Required('data')] = dict
    if name in ('delete', 'disable'): schema[vol.Required('rule_id')] = str
    @websocket_api.websocket_command(schema)
    @websocket_api.require_admin
    @websocket_api.async_response
    async def command(hass, connection, msg):
        from .websocket import coordinator
        try:
            manager = coordinator(hass).rule_manager
            if name == 'list': result = manager.list()
            elif name == 'save': result = await manager.save(msg['data'])
            elif name == 'disable': result = await manager.disable(msg['rule_id'])
            else: result = await manager.delete(msg['rule_id'])
        except ValueError as exc:
            connection.send_error(msg['id'], 'invalid_rule', str(exc))
        except Exception:
            _LOGGER.exception('Rule operation failed')
            connection.send_error(msg['id'], 'rule_error', 'Regel konnte nicht verarbeitet werden.')
        else:
            connection.send_result(msg['id'], result)
    return command


COMMANDS = tuple(make_command(name) for name in ('list', 'save', 'disable', 'delete'))
