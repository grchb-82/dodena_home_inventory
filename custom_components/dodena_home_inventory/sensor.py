from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from .const import DOMAIN

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([InventorySensor(entry, key, icon) for key, icon in [('schema_version','mdi:database-check'),('products','mdi:package-variant-closed'),('low_stock','mdi:cart-alert'),('locations','mdi:warehouse')]])

class InventorySensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    def __init__(self, entry, key, icon):
        super().__init__(entry.runtime_data)
        self.key = key
        self._attr_translation_key = key
        self._attr_unique_id = f'{entry.entry_id}_{key}'
        self._attr_icon = icon
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN,entry.entry_id)}, name='DODENA Home Inventory', manufacturer='DODENA', model='Home Inventory', sw_version='0.1.10')
    @property
    def native_value(self):
        return self.coordinator.data[self.key]
