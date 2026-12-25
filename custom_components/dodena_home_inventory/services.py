"""Native HA actions, using the existing transactional stock ledger."""
import logging
import re
import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.service import async_register_admin_service
from .const import DOMAIN
from .article_search import find_articles
from .events import booking_event
from .stock_actions import OPERATIONS, get_stock, run_action

_LOGGER=logging.getLogger(__name__)
def strict_id(value):
    if isinstance(value,str) and re.fullmatch(r'[1-9][0-9]{0,18}',value): value=int(value)
    if type(value) is int and 0<value<=9223372036854775807: return value
    raise vol.Invalid('Positive ganzzahlige ID erforderlich.')

ID=strict_id
BASE={vol.Required('article_number'):vol.All(str,vol.Length(min=1,max=50)),vol.Optional('location_id'):ID}

QUERIES={'get_stock':get_stock,'find_articles':find_articles}

def schema(name):
    if name=='find_articles': return vol.Schema({vol.Required('name'):vol.All(str,vol.Length(min=1,max=100))})
    fields=dict(BASE)
    if name!='get_stock':
        fields.update({vol.Required('quantity'):vol.Any(str,int,float),vol.Optional('event_key'):vol.Match(r'^[a-f0-9]{32}$'),vol.Optional('note',default=''):str})
        if name=='restock': fields.update({vol.Optional('expires_on',default=''):str,vol.Optional('batch_number',default=''):str})
        else: fields[vol.Optional('inventory_id')]=ID
        if name=='transfer': fields[vol.Required('destination_id')]=ID
        if name=='set_stock': fields[vol.Optional('expected')]=vol.Any(str,int,float)
    return vol.Schema(fields)

def register(hass):
    if hass.services.has_service(DOMAIN,'consume'): return
    def handler(name):
        async def run(call):
            entries=[e for e in hass.config_entries.async_entries(DOMAIN) if e.state.value=='loaded' and getattr(e,'runtime_data',None)]
            if len(entries)!=1: raise ServiceValidationError('DODENA Home Inventory nicht eindeutig verfügbar.')
            c=entries[0].runtime_data; data=dict(call.data)
            try:
                if name in QUERIES: return await hass.async_add_executor_job(QUERIES[name],c.engine,data)
                result=await hass.async_add_executor_job(run_action,c.engine,name,data,call.context.user_id or 'automation')
            except ValueError as exc: raise ServiceValidationError(str(exc)) from exc
            except Exception as exc:
                _LOGGER.error('Inventory action failed')
                raise HomeAssistantError('Datenbankoperation fehlgeschlagen; Bestand vor erneutem Buchen prüfen.') from None
            booking_event(hass, result, call.context)
            await c.async_request_refresh()
        return run
    for name in (*OPERATIONS,*QUERIES):
        async_register_admin_service(hass,DOMAIN,name,handler(name),schema=schema(name),supports_response=SupportsResponse.ONLY if name in QUERIES else SupportsResponse.NONE)
