"""Local inventory management panel."""
from pathlib import Path
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from .const import DOMAIN

PATH = 'dodena-inventory'
STATIC = '/dodena_inventory_static'

async def register_panel(hass):
    if not hass.data.get(DOMAIN + '_static_registered'):
        await hass.http.async_register_static_paths([StaticPathConfig(STATIC, str(Path(__file__).parent / 'frontend'), False)])
        hass.data[DOMAIN + '_static_registered'] = True
    await panel_custom.async_register_panel(hass, frontend_url_path=PATH, webcomponent_name='dodena-inventory-panel-v0110replenishment', sidebar_title='Home Inventory', sidebar_icon='mdi:warehouse', module_url=STATIC + '/panel-v0110replenishment.js', require_admin=True, embed_iframe=False, config={})

def remove_panel(hass):
    frontend.async_remove_panel(hass, PATH)
