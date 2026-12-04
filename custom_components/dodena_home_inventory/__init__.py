from datetime import timedelta
import logging
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .database import initialize, snapshot
from .database_guard import DatabaseSafetyError
from .panel import register_panel, remove_panel
from .websocket import register as register_websocket
from .services import register as register_services
from .rules import RuleManager
from .events import new_threshold_events
from homeassistant.core import CoreState

async def async_setup(hass, config):
    register_services(hass)
    return True

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR]

class InventoryCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, engine):
        super().__init__(hass, _LOGGER, name='DODENA Home Inventory', config_entry=entry, update_interval=timedelta(seconds=60))
        self.engine = engine
        self.entry_id = entry.entry_id
        self.thresholds = None
    async def _async_update_data(self):
        try:
            data = await self.hass.async_add_executor_job(snapshot, self.engine)
            current = data.pop("thresholds")
            # Never alert during startup, or replay existing alerts on restart.
            if self.hass.state == CoreState.running:
                for name, payload in new_threshold_events(self.thresholds, current):
                    self.hass.bus.async_fire(name, payload)
            self.thresholds = current
            return data
        except Exception as exc:
            raise UpdateFailed('Inventory database unavailable') from None

async def async_setup_entry(hass, entry):
    try:
        engine = await hass.async_add_executor_job(initialize, entry.data)
    except DatabaseSafetyError as exc:
        raise ConfigEntryNotReady(str(exc)) from None
    except Exception as exc:
        raise ConfigEntryNotReady('Inventory database initialization failed: ' + type(exc).__name__) from None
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
            from homeassistant.core import callback
            @callback
            def capture_tag(event):
                tag = event.data.get("tag_id")
                if isinstance(tag, str) and len(tag) <= 100:
                    coordinator.last_inventory_tag = {"code": tag, "time": event.time_fired.isoformat()}
            entry.async_on_unload(hass.bus.async_listen("tag_scanned", capture_tag))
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
