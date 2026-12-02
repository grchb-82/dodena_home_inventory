import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_USERNAME, CONF_PASSWORD
from .const import DOMAIN, DEFAULT_DATABASE
from .database import probe

class InventoryConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason='already_configured')
        errors = {}
        if user_input is not None:
            data = {**user_input, 'database': DEFAULT_DATABASE}
            try:
                await self.hass.async_add_executor_job(probe, data)
            except ImportError:
                errors['base'] = 'missing_driver'
            except Exception:
                errors['base'] = 'cannot_connect'
            else:
                return self.async_create_entry(title='DODENA Home Inventory', data=data)
        return self.async_show_form(step_id='user', data_schema=vol.Schema({vol.Required(CONF_HOST, default='core-mariadb'): str, vol.Required(CONF_PORT, default=3306): vol.All(vol.Coerce(int), vol.Range(min=1,max=65535)), vol.Required(CONF_USERNAME, default=DEFAULT_DATABASE): str, vol.Required(CONF_PASSWORD): str}), errors=errors)
