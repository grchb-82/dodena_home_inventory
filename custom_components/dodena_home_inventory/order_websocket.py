"""Admin-only order endpoints."""
import logging
import voluptuous as vol
from homeassistant.components import websocket_api
from .const import DOMAIN
from .events import booking_event
from .orders import list_orders,create_order,change_status,receive
_LOGGER=logging.getLogger(__name__)

def make_command(name,fn,write=False,actor=False):
    schema={vol.Required('type'):DOMAIN+'/orders/'+name}
    if write: schema[vol.Required('data')]=dict
    @websocket_api.websocket_command(schema)
    @websocket_api.require_admin
    @websocket_api.async_response
    async def command(hass,connection,msg):
        from .websocket import coordinator
        try:
            c=coordinator(hass)
            args=[c.engine]
            if write: args.append(msg['data'])
            if actor: args.append(connection.user.id)
            result=await hass.async_add_executor_job(fn,*args)
        except ValueError as exc: connection.send_error(msg['id'],'invalid_order',str(exc))
        except Exception:
            _LOGGER.error('Order operation failed')
            connection.send_error(msg['id'],'inventory_error','Bestellstatus unklar. Vor Wiederholung aktualisieren.')
        else:
            if write: booking_event(hass, result)
            connection.send_result(msg['id'],result)
            if write: await c.async_request_refresh()
    return command

COMMANDS=(make_command('list',list_orders),make_command('create',create_order,True),make_command('status',change_status,True),make_command('receive',receive,True,True))
