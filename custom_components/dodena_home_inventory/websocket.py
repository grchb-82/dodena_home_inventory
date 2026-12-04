"""Admin-only article endpoints."""
import logging
import voluptuous as vol
from homeassistant.components import websocket_api
from .const import DOMAIN
from .events import booking_event
from .article_schema import list_articles, save_article
from .amazon import list_offers, save_offer
_LOGGER=logging.getLogger(__name__)

def coordinator(hass):
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state.value == 'loaded' and getattr(entry,'runtime_data',None):
            return entry.runtime_data
    raise ValueError('Integration nicht verfügbar.')

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/articles/list'})
@websocket_api.require_admin
@websocket_api.async_response
async def articles_list(hass, connection, msg):
    try:
        result=await hass.async_add_executor_job(list_articles,coordinator(hass).engine)
        result["ha_areas"]=list(ha_areas(hass).values())
        areas=ha_areas(hass)
        for loc in result["locations"]:
            area=areas.get(loc.get("ha_area_id"))
            if area and loc["kind"]=="area":
                loc["name"]=area["name"]
                loc["floor_changed"]=loc["ha_floor_id"]!=area["floor_id"]
            if loc["kind"]=="floor":
                floor=floor_registry.async_get(hass).async_get_floor(loc["ha_floor_id"]) if loc["ha_floor_id"] else None
                if floor: loc["name"]=floor.name
    except Exception:
        _LOGGER.error('Article list failed')
        connection.send_error(msg['id'],'inventory_error','Artikeldaten nicht verfügbar.')
    else: connection.send_result(msg['id'],result)

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/articles/save',vol.Required('data'):dict,vol.Optional('product_id'):vol.All(int,vol.Range(min=1))})
@websocket_api.require_admin
@websocket_api.async_response
async def articles_save(hass, connection, msg):
    try:
        c=coordinator(hass)
        result=await hass.async_add_executor_job(save_article,c.engine,msg['data'],msg.get('product_id'))
    except ValueError as exc: connection.send_error(msg['id'],'invalid_article',str(exc))
    except Exception:
        _LOGGER.error('Article save failed')
        connection.send_error(msg['id'],'inventory_error','Artikel konnte nicht gespeichert werden.')
    else:
        connection.send_result(msg['id'],result)
        await c.async_request_refresh()

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/amazon/list'})
@websocket_api.require_admin
@websocket_api.async_response
async def amazon_list(hass, connection, msg):
    try:
        result=await hass.async_add_executor_job(list_offers,coordinator(hass).engine)
        connection.send_result(msg['id'],result)
    except Exception:
        _LOGGER.error('Amazon offers list failed')
        connection.send_error(msg['id'],'inventory_error','Amazon-Angebote nicht verfügbar.')

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/amazon/save',vol.Required('data'):dict})
@websocket_api.require_admin
@websocket_api.async_response
async def amazon_save(hass, connection, msg):
    try:
        result=await hass.async_add_executor_job(save_offer,coordinator(hass).engine,msg['data'])
        connection.send_result(msg['id'],result)
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_offer',str(exc))
    except Exception:
        _LOGGER.error('Amazon offer save failed')
        connection.send_error(msg['id'],'inventory_error','Angebot konnte nicht gespeichert werden.')

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/kaufland/list'})
@websocket_api.require_admin
@websocket_api.async_response
async def kaufland_list(hass, connection, msg):
    try:
        result=await hass.async_add_executor_job(list_offers,coordinator(hass).engine,"kaufland")
        connection.send_result(msg['id'],result)
    except Exception:
        _LOGGER.error('Kaufland offers list failed')
        connection.send_error(msg['id'],'inventory_error','Kaufland-Angebote nicht verfügbar.')

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/kaufland/save',vol.Required('data'):dict})
@websocket_api.require_admin
@websocket_api.async_response
async def kaufland_save(hass, connection, msg):
    try:
        result=await hass.async_add_executor_job(save_offer,coordinator(hass).engine,msg['data'],"kaufland")
        connection.send_result(msg['id'],result)
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_offer',str(exc))
    except Exception:
        _LOGGER.error('Kaufland offer save failed')
        connection.send_error(msg['id'],'inventory_error','Angebot konnte nicht gespeichert werden.')

def register(hass):
    key=DOMAIN+'_ws_registered'
    if not hass.data.get(key):
        websocket_api.async_register_command(hass,articles_list)
        websocket_api.async_register_command(hass,articles_save)
        websocket_api.async_register_command(hass,amazon_list)
        websocket_api.async_register_command(hass,amazon_save)
        websocket_api.async_register_command(hass,kaufland_list)
        websocket_api.async_register_command(hass,kaufland_save)
        websocket_api.async_register_command(hass,stock_list)
        websocket_api.async_register_command(hass,stock_book)
        for command in (email_suppliers_list,email_suppliers_save,email_offers_list,email_offers_save,locations_save,categories_save,categories_delete,stock_details,stock_advanced_book,stock_policy,replenishment_list):
            websocket_api.async_register_command(hass,command)
        from .order_websocket import COMMANDS
        for command in COMMANDS: websocket_api.async_register_command(hass,command)
        from .rule_websocket import COMMANDS as RULE_COMMANDS
        for command in RULE_COMMANDS: websocket_api.async_register_command(hass,command)
        from .identifier_websocket import COMMANDS as IDENTIFIER_COMMANDS
        for command in IDENTIFIER_COMMANDS: websocket_api.async_register_command(hass,command)
        from .statistics_websocket import statistics_list
        websocket_api.async_register_command(hass,statistics_list)
        from .shop_websocket import COMMANDS as SHOP_COMMANDS
        from .settings_websocket import COMMANDS as SETTINGS_COMMANDS
        for command in (*SHOP_COMMANDS, *SETTINGS_COMMANDS):
            websocket_api.async_register_command(hass, command)
        hass.data[key]=True

from .stock import list_stock, book_stock

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/stock/list'})
@websocket_api.require_admin
@websocket_api.async_response
async def stock_list(hass, connection, msg):
    try:
        connection.send_result(msg['id'],await hass.async_add_executor_job(list_stock,coordinator(hass).engine))
    except Exception:
        _LOGGER.error('Stock list failed')
        connection.send_error(msg['id'],'inventory_error','Bestand nicht verfügbar.')

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/stock/book',vol.Required('product_id'):vol.All(int,vol.Range(min=1)),vol.Required('amount'):str,vol.Required('event_key'):vol.Match(r'^[a-f0-9]{32}$')})
@websocket_api.require_admin
@websocket_api.async_response
async def stock_book(hass, connection, msg):
    try:
        c=coordinator(hass)
        result=await hass.async_add_executor_job(book_stock,c.engine,msg['product_id'],msg['amount'],msg['event_key'])
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_stock',str(exc))
    except Exception:
        _LOGGER.error('Stock booking failed')
        connection.send_error(msg['id'],'inventory_error','Buchungsstatus unklar. Bestand vor erneutem Buchen aktualisieren.')
    else:
        booking_event(hass, result)
        connection.send_result(msg['id'],result)
        await c.async_request_refresh()

from .email_shop import list_email_suppliers, save_email_supplier, list_email_offers, save_email_offer

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/email/suppliers/list'})
@websocket_api.require_admin
@websocket_api.async_response
async def email_suppliers_list(hass, connection, msg):
    try:
        result=await hass.async_add_executor_job(list_email_suppliers,coordinator(hass).engine)
        connection.send_result(msg['id'],result)
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_email_shop',str(exc))
    except Exception:
        _LOGGER.error('Email shop operation failed')
        connection.send_error(msg['id'],'inventory_error','E-Mail-Händler: Datenbankoperation fehlgeschlagen.')

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/email/suppliers/save',vol.Required('data'):dict})
@websocket_api.require_admin
@websocket_api.async_response
async def email_suppliers_save(hass, connection, msg):
    try:
        result=await hass.async_add_executor_job(save_email_supplier,coordinator(hass).engine,msg['data'])
        connection.send_result(msg['id'],result)
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_email_shop',str(exc))
    except Exception:
        _LOGGER.error('Email shop operation failed')
        connection.send_error(msg['id'],'inventory_error','E-Mail-Händler: Datenbankoperation fehlgeschlagen.')

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/email/offers/list'})
@websocket_api.require_admin
@websocket_api.async_response
async def email_offers_list(hass, connection, msg):
    try:
        result=await hass.async_add_executor_job(list_email_offers,coordinator(hass).engine)
        connection.send_result(msg['id'],result)
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_email_shop',str(exc))
    except Exception:
        _LOGGER.error('Email shop operation failed')
        connection.send_error(msg['id'],'inventory_error','E-Mail-Händler: Datenbankoperation fehlgeschlagen.')

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/email/offers/save',vol.Required('data'):dict})
@websocket_api.require_admin
@websocket_api.async_response
async def email_offers_save(hass, connection, msg):
    try:
        result=await hass.async_add_executor_job(save_email_offer,coordinator(hass).engine,msg['data'])
        connection.send_result(msg['id'],result)
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_email_shop',str(exc))
    except Exception:
        _LOGGER.error('Email shop operation failed')
        connection.send_error(msg['id'],'inventory_error','E-Mail-Händler: Datenbankoperation fehlgeschlagen.')


from .location_v8 import save_location
from homeassistant.helpers import area_registry, floor_registry

def ha_areas(hass):
    floors=floor_registry.async_get(hass)
    result={}
    for area in area_registry.async_get(hass).async_list_areas():
        floor=floors.async_get_floor(area.floor_id) if area.floor_id else None
        result[area.id]={"id":area.id,"name":area.name,"floor_id":area.floor_id,"floor_name":floor.name if floor else ""}
    return result

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/locations/save',vol.Required('data'):dict})
@websocket_api.require_admin
@websocket_api.async_response
async def locations_save(hass, connection, msg):
    try:
        c=coordinator(hass)
        result=await hass.async_add_executor_job(save_location,c.engine,msg['data'],ha_areas(hass))
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_location',str(exc))
    except Exception:
        _LOGGER.error('Location save failed')
        connection.send_error(msg['id'],'inventory_error','Lagerort konnte nicht gespeichert werden.')
    else:
        connection.send_result(msg['id'],result)
        await c.async_request_refresh()

from .categories import save_category, delete_category

async def category_operation(hass, connection, msg, operation, value):
    try:
        result = await hass.async_add_executor_job(operation, coordinator(hass).engine, value)
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_category', str(exc))
    except Exception:
        _LOGGER.error('Category operation failed')
        connection.send_error(msg['id'], 'inventory_error', 'Kategorie konnte nicht verarbeitet werden.')
    else:
        connection.send_result(msg['id'], result)

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/categories/save', vol.Required('data'):dict})
@websocket_api.require_admin
@websocket_api.async_response
async def categories_save(hass, connection, msg):
    await category_operation(hass, connection, msg, save_category, msg['data'])

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/categories/delete', vol.Required('category_id'):vol.All(int,vol.Range(min=1))})
@websocket_api.require_admin
@websocket_api.async_response
async def categories_delete(hass, connection, msg):
    await category_operation(hass, connection, msg, delete_category, msg['category_id'])

from .stock_advanced import details, book as advanced_book, save_policy

async def advanced_operation(hass, connection, msg, fn, *args):
    try:
        c=coordinator(hass)
        result=await hass.async_add_executor_job(fn,c.engine,*args)
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_stock',str(exc))
    except Exception:
        _LOGGER.error('Advanced stock operation failed')
        connection.send_error(msg['id'],'inventory_error','Bestandsoperation fehlgeschlagen; Bestand aktualisieren.')
    else:
        if fn is details:
            # Resolve only IDs present in the returned journal, to admins only.
            actors = {row.get('actor_id') for row in result['history']}
            names = {}
            try:
                names = {u.id: u.name for u in await hass.auth.async_get_users() if u.id in actors and u.name}
                rules = getattr(c, 'rule_manager', None)
                if rules:
                    names.update({'rule:' + r['id']: r['name'] for r in rules.list() if 'rule:' + r['id'] in actors})
            except Exception:
                _LOGGER.warning('Inventory actor names unavailable')
            result['actor_names'] = names
        else:
            booking_event(hass, result)
        connection.send_result(msg['id'],result)
        if fn is not details: await c.async_request_refresh()

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/stock/details'})
@websocket_api.require_admin
@websocket_api.async_response
async def stock_details(hass,connection,msg):
    await advanced_operation(hass,connection,msg,details)

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/stock/advanced',vol.Required('data'):dict})
@websocket_api.require_admin
@websocket_api.async_response
async def stock_advanced_book(hass,connection,msg):
    await advanced_operation(hass,connection,msg,advanced_book,msg['data'],connection.user.id)

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/stock/policy',vol.Required('data'):dict})
@websocket_api.require_admin
@websocket_api.async_response
async def stock_policy(hass,connection,msg):
    await advanced_operation(hass,connection,msg,save_policy,msg['data'])

from .replenishment import list_replenishment

@websocket_api.websocket_command({vol.Required('type'): DOMAIN+'/replenishment/list', vol.Optional('include_all', default=False): bool})
@websocket_api.require_admin
@websocket_api.async_response
async def replenishment_list(hass, connection, msg):
    try:
        result = await hass.async_add_executor_job(list_replenishment, coordinator(hass).engine, msg.get('include_all', False))
        connection.send_result(msg['id'], result)
    except Exception:
        _LOGGER.error('Replenishment plan failed')
        connection.send_error(msg['id'], 'inventory_error', 'Nachbestellbedarf nicht verfügbar.')
