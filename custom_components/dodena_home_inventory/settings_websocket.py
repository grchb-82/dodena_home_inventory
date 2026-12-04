"""Admin-only persistent preferences using Home Assistant Storage."""
import asyncio
import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.helpers.storage import Store
from sqlalchemy import text
from .const import DOMAIN
from .settings import validate_settings


def context(hass):
    from .websocket import coordinator
    c = coordinator(hass)
    if not hasattr(c, 'preferences_store'):
        c.preferences_store = Store(hass, 1, DOMAIN + '.preferences.' + c.entry_id)
        c.preferences_lock = asyncio.Lock()
    return c


async def preferences(hass):
    c = context(hass)
    async with c.preferences_lock:
        return validate_settings(await c.preferences_store.async_load() or {})


def location_exists(engine, location):
    with engine.connect() as conn:
        return conn.execute(text("SELECT id FROM locations WHERE id=:id AND kind NOT IN ('building','floor')"), {'id':location}).scalar_one_or_none() is not None


def email_exists(engine, supplier):
    with engine.connect() as conn:
        return conn.execute(text('SELECT supplier_id FROM inventory_email_shop WHERE supplier_id=:id'), {'id':supplier}).scalar_one_or_none() is not None


@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/settings/get'})
@websocket_api.require_admin
@websocket_api.async_response
async def settings_get(hass, connection, msg):
    try:
        connection.send_result(msg['id'], await preferences(hass))
    except Exception:
        connection.send_error(msg['id'],'settings_error','Einstellungen nicht verfügbar.')


@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/settings/save',vol.Required('data'):dict})
@websocket_api.require_admin
@websocket_api.async_response
async def settings_save(hass, connection, msg):
    try:
        c = context(hass)
        value = validate_settings(msg['data'])
        if value['default_location_id'] and not await hass.async_add_executor_job(location_exists,c.engine,value['default_location_id']):
            raise ValueError('Lagerort nicht verfügbar.')
        if value['default_shop'].startswith('email:'):
            supplier=int(value['default_shop'].split(':')[1])
            if not await hass.async_add_executor_job(email_exists,c.engine,supplier):
                raise ValueError('Standardhändler nicht verfügbar.')
        from .shop_websocket import state
        async with c.preferences_lock:
            old = validate_settings(await c.preferences_store.async_load() or {})
            if value['dm_store_id'] and value['dm_store_id']!=old['dm_store_id'] and value['dm_store_id'] not in state(hass)['stores']:
                raise ValueError('Bitte zuerst einen dm-Markt über die Filialsuche auswählen.')
            await c.preferences_store.async_save(value)
        connection.send_result(msg['id'],value)
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_settings',str(exc))
    except Exception:
        connection.send_error(msg['id'],'settings_error','Einstellungen konnten nicht gespeichert werden.')

COMMANDS = (settings_get, settings_save)
