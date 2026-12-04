"""Configure the dedicated database account without replacing the integration."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_USERNAME, CONF_PASSWORD

from .const import DOMAIN, DEFAULT_DATABASE
from .database import probe
from .database_guard import DatabaseSafetyError


class InventoryConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _validate_connection(self, data):
        """The connection probe is read-only, including during reconfiguration."""
        try:
            await self.hass.async_add_executor_job(probe, data)
        except ImportError:
            return {'base': 'missing_driver'}
        except DatabaseSafetyError:
            return {'base': 'unsafe_database'}
        except Exception:
            return {'base': 'cannot_connect'}
        return {}

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason='already_configured')
        errors = {}
        if user_input is not None:
            data = {**user_input, 'database': DEFAULT_DATABASE}
            errors = await self._validate_connection(data)
            if not errors:
                return self.async_create_entry(title='DODENA Home Inventory', data=data)
        schema = vol.Schema({
            vol.Required(CONF_HOST, default='core-mariadb'): str,
            vol.Required(CONF_PORT, default=3306): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
            vol.Required(CONF_USERNAME, default=DEFAULT_DATABASE): str,
            vol.Required(CONF_PASSWORD): str,
        })
        return self.async_show_form(step_id='user', data_schema=schema, errors=errors)

    async def async_step_reconfigure(self, user_input=None):
        """Change only login credentials, retaining the existing database and entry ID."""
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            updates = {CONF_USERNAME: user_input[CONF_USERNAME],
                       CONF_PASSWORD: user_input[CONF_PASSWORD]}
            errors = await self._validate_connection({**entry.data, **updates})
            if not errors:
                return self.async_update_reload_and_abort(entry, data_updates=updates,
                                                          reason='reconfigure_successful')
        schema = vol.Schema({
            vol.Required(CONF_USERNAME, default=DEFAULT_DATABASE): str,
            vol.Required(CONF_PASSWORD): str,
        })
        return self.async_show_form(step_id='reconfigure', data_schema=schema, errors=errors)
