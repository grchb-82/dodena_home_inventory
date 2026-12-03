from datetime import timedelta
import logging
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .database import initialize, snapshot
from .panel import register_panel, remove_panel
from .websocket import register as register_websocket
from .services import register as register_services
from .rules import RuleManager

async def async_setup(hass, config):
    register_services(hass)
    return True

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR]

class InventoryCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, engine):
        super().__init__(hass, _LOGGER, name='DODENA Home Inventory', config_entry=entry, update_interval=timedelta(seconds=60))
        self.engine = engine
    async def _async_update_data(self):
        try:
            return await self.hass.async_add_executor_job(snapshot, self.engine)
        except Exception as exc:
            raise UpdateFailed('Inventory database unavailable') from exc

async def async_setup_entry(hass, entry):
    try:
        engine = await hass.async_add_executor_job(initialize, entry.data)
    except Exception as exc:
        raise ConfigEntryNotReady('Inventory database initialization failed: ' + type(exc).__name__) from exc
    coordinator = InventoryCoordinator(hass, entry, engine)
    try:
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = coordinator
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        try:
            register_websocket(hass)
            coordinator.rule_manager = RuleManager(hass, entry, coordinator)
            await coordinator.rule_manager.start()
            await register_panel(hass)
        except Exception:
            if hasattr(coordinator, "rule_manager"):
                await coordinator.rule_manager.stop()
            await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
            raise
    except Exception:
        await hass.async_add_executor_job(engine.dispose)
        raise
    return True

async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.rule_manager.stop()
    remove_panel(hass)
    await hass.async_add_executor_job(entry.runtime_data.engine.dispose)
    return True
