"""Admin-only identification API and HA tag event capture."""
import voluptuous as vol
from homeassistant.components import websocket_api
from .const import DOMAIN
from .identifiers import list_identifiers, save_identifier, delete_identifier, lookup, qr_matrix


def make_command(name):
    schema = {vol.Required('type'): DOMAIN + '/identifiers/' + name}
    if name not in ('list', 'last_tag'):
        schema[vol.Required('data')] = dict

    @websocket_api.websocket_command(schema)
    @websocket_api.require_admin
    @websocket_api.async_response
    async def command(hass, connection, msg):
        from .websocket import coordinator
        try:
            c = coordinator(hass)
            data = msg.get('data', {})
            if name == 'last_tag':
                result = getattr(c, 'last_inventory_tag', None)
            elif name == 'qr':
                result = await hass.async_add_executor_job(qr_matrix, data.get('code'))
            elif name == 'lookup':
                result = await hass.async_add_executor_job(lookup, c.engine, data.get('kind'), data.get('code'))
            else:
                function = {'list': list_identifiers, 'save': save_identifier, 'delete': delete_identifier}[name]
                args = () if name == 'list' else (data,)
                result = await hass.async_add_executor_job(function, c.engine, *args)
        except ValueError as exc:
            connection.send_error(msg['id'], 'invalid_identifier', str(exc))
        except Exception:
            connection.send_error(msg['id'], 'identifier_error', 'Kennung konnte nicht verarbeitet werden.')
        else:
            connection.send_result(msg['id'], result)
    return command


COMMANDS = tuple(make_command(name) for name in ('list', 'save', 'delete', 'lookup', 'qr', 'last_tag'))
