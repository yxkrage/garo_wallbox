from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError

from . import GaroConfigEntry
from .base import GaroEntity


async def async_setup_entry(hass, entry: GaroConfigEntry, async_add_entities):
    async_add_entities([GaroRestartButton(entry.runtime_data.coordinator, entry)])


class GaroRestartButton(GaroEntity, ButtonEntity):
    _attr_name = "Restart"
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "restart")

    def _async_update_attrs(self):
        pass

    async def async_press(self):
        if not self.coordinator.last_update_success or self.coordinator.status.is_charging is not False:
            raise HomeAssistantError("Stop charging and confirm the wallbox status before restarting")
        await self.coordinator.api_client.async_restart()
