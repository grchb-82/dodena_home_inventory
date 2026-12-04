"""Administrator-only dm endpoints and short-lived verified catalogue observations."""
import asyncio
import time
from decimal import Decimal
from datetime import datetime, timezone
import voluptuous as vol
from homeassistant.components import websocket_api
from .const import DOMAIN
from .amazon import list_offers, save_offer
from .shops.dm import dan_from
from .shops.catalogue import lookup, stores, availability


def state(hass):
    from .websocket import coordinator
    c=coordinator(hass)
    if not hasattr(c,'dm_catalogue_state'):
        c.dm_catalogue_state={'lock':asyncio.Lock(), 'last':{}, 'prices':{}, 'stores':set()}
    return c.dm_catalogue_state


async def catalogue_call(hass, slot, func, *args):
    cache=state(hass)
    if cache['lock'].locked():
        raise ValueError('Eine dm-Abfrage läuft bereits.')
    now=time.monotonic()
    if now-cache['last'].get(slot,-100)<5:
        raise ValueError('Bitte kurz warten.')
    cache['last'][slot]=now
    async with cache['lock']:
        # Network operations have bounded timeouts inside the client. Do not
        # release the lock while a cancelled executor job is still running.
        job=asyncio.ensure_future(hass.async_add_executor_job(func,*args))
        try:
            return await asyncio.shield(job)
        except asyncio.CancelledError:
            await asyncio.shield(job)
            raise


def remember_prices(cache, results):
    now=time.monotonic()
    prices=cache['prices']
    for key in list(prices):
        if now-prices[key][0]>600:
            prices.pop(key)
    for item in results:
        if item['price'] is not None and item['price_checked_at']:
            prices[item['dan']]=(now,item)
    while len(prices)>200:
        prices.pop(next(iter(prices)))


def verified_price(cache, data):
    """Return the server-observed timestamp only for the chosen, unchanged price."""
    if data.get('dm_use_verified_price') is not True:
        return None
    try:
        dan=dan_from(data['asin'])
        checked, item=cache['prices'][dan]
        if time.monotonic()-checked>600 or Decimal(str(data['price']).replace(',','.'))!=Decimal(item['price']):
            return None
        return item['price_checked_at']
    except (ValueError, KeyError, TypeError, ArithmeticError):
        return None


@websocket_api.websocket_command({vol.Required('type'):DOMAIN+'/dm/list'})
@websocket_api.require_admin
@websocket_api.async_response
async def dm_list(hass,connection,msg):
    from .websocket import coordinator
    try:
        connection.send_result(msg['id'],await hass.async_add_executor_job(list_offers,coordinator(hass).engine,'dm'))
    except Exception:
        connection.send_error(msg['id'],'inventory_error','dm-Angebote nicht verfügbar.')


@websocket_api.websocket_command({vol.Required('type'):DOMAIN+'/dm/save',vol.Required('data'):dict})
@websocket_api.require_admin
@websocket_api.async_response
async def dm_save(hass,connection,msg):
    from .websocket import coordinator
    try:
        data=dict(msg['data'])
        data['price_checked_at']=verified_price(state(hass),data)
        connection.send_result(msg['id'],await hass.async_add_executor_job(save_offer,coordinator(hass).engine,data,'dm'))
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_offer',str(exc))
    except Exception:
        connection.send_error(msg['id'],'inventory_error','dm-Angebot konnte nicht gespeichert werden.')


async def lookup_response(hass,connection,msg,slot):
    try:
        result=await catalogue_call(hass,slot,lookup,msg['query'])
        remember_prices(state(hass),result)
        connection.send_result(msg['id'],result)
    except ValueError as exc:
        # Do not expose externally supplied error text or response payloads.
        allowed={'Eine dm-Abfrage läuft bereits.','Bitte kurz warten.','Ungültiger Suchbegriff.','Ungültige DAN / GTIN.'}
        connection.send_error(msg['id'],'dm_error',str(exc) if str(exc) in allowed else 'dm-Abfrage fehlgeschlagen oder Antwortformat unbekannt.')
    except Exception:
        connection.send_error(msg['id'],'dm_error','dm-Abfrage fehlgeschlagen oder Antwortformat unbekannt.')


@websocket_api.websocket_command({vol.Required('type'):DOMAIN+'/dm/lookup',vol.Required('query'):vol.All(str,vol.Length(min=1,max=120))})
@websocket_api.require_admin
@websocket_api.async_response
async def dm_lookup(hass,connection,msg):
    await lookup_response(hass,connection,msg,'lookup')


@websocket_api.websocket_command({vol.Required('type'):DOMAIN+'/dm/details',vol.Required('query'):vol.Match(r'^[0-9]{7}$')})
@websocket_api.require_admin
@websocket_api.async_response
async def dm_details(hass,connection,msg):
    # Separate slot allows an explicit detail selection immediately after search.
    await lookup_response(hass,connection,msg,'details')


@websocket_api.websocket_command({vol.Required('type'):DOMAIN+'/dm/stores',vol.Required('location'):vol.All(str,vol.Length(min=1,max=100))})
@websocket_api.require_admin
@websocket_api.async_response
async def dm_stores(hass,connection,msg):
    try:
        data=await catalogue_call(hass,'stores',stores,msg['location'])
        state(hass)['stores']={row['storeId'] for row in data}
        connection.send_result(msg['id'],data)
    except Exception:
        connection.send_error(msg['id'],'dm_error','Filialsuche fehlgeschlagen. Bitte später erneut versuchen.')


@websocket_api.websocket_command({vol.Required('type'):DOMAIN+'/dm/availability',vol.Required('dan'):vol.Match(r'^[0-9]{7}$')})
@websocket_api.require_admin
@websocket_api.async_response
async def dm_availability(hass,connection,msg):
    try:
        from .settings_websocket import preferences
        store=(await preferences(hass))['dm_store_id']
        if not store:
            connection.send_error(msg['id'],'missing_store','Bitte zuerst unter Einstellungen einen dm-Markt wählen.');return
        data=await catalogue_call(hass,'availability',availability,msg['dan'],store)
        connection.send_result(msg['id'],data)
    except Exception:
        connection.send_error(msg['id'],'dm_error','Filialabfrage fehlgeschlagen. Bitte später erneut versuchen.')


COMMANDS=(dm_list,dm_save,dm_lookup,dm_details,dm_stores,dm_availability)
