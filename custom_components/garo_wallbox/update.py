from datetime import timedelta
import logging

from aiohttp import ClientError
from homeassistant.components.update import UpdateDeviceClass, UpdateEntity, UpdateEntityFeature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import UpdateFailed

from . import GaroConfigEntry

_LOGGER = logging.getLogger(__name__)
SCAN_INTERVAL = timedelta(hours=12)


async def async_setup_entry(hass, entry: GaroConfigEntry, async_add_entities):
    async_add_entities([GaroFirmwareUpdate(entry.runtime_data.coordinator)], True)


class GaroFirmwareUpdate(UpdateEntity):
    _attr_has_entity_name = True
    _attr_name = "Firmware"
    _attr_translation_key = "firmware"
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_supported_features = UpdateEntityFeature.INSTALL | UpdateEntityFeature.PROGRESS

    def __init__(self, coordinator):
        self._coordinator = coordinator
        self._attr_unique_id = f"{coordinator.device_id}-firmware"
        self._attr_device_info = coordinator.device_info
        self._attr_installed_version = str(coordinator.config.software_version)
        self._latest_url: str | None = None
        self._attr_available = False

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self._coordinator.async_add_listener(self._handle_status_update))

    def _handle_status_update(self):
        self._attr_installed_version = str(self._coordinator.config.software_version)
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        return self._attr_available and self._coordinator.last_update_success

    @property
    def in_progress(self) -> bool:
        status = self._coordinator.status.firmware_update_status
        serial = self._coordinator.config.serial_number
        return status.get("currentlyUpdating", -1) == serial or serial in status.get("serialsToUpdate", [])

    @property
    def update_percentage(self) -> int | None:
        progress = self._coordinator.status.firmware_update_status.get("currentProgress")
        return progress if self.in_progress and isinstance(progress, int) and 0 <= progress <= 100 else None

    @property
    def extra_state_attributes(self):
        return {
            "package_version": self._coordinator.config.package_version,
            "failed_update": self._coordinator.status.firmware_update_status.get("failedUpdate"),
        }

    async def async_update(self):
        self._latest_url = None
        self._attr_available = False
        try:
            data = await self._coordinator.api_client.async_get_update_info()
            if data is None:
                _LOGGER.debug("Firmware update checks are not supported by this wallbox")
                return
            latest = int(data["latest_version"])
            if latest == -1:
                raise ValueError("The wallbox cannot reach the firmware server")
            if latest == -2:
                raise ValueError("The wallbox clock must be corrected before checking firmware")
            if latest < 0:
                raise ValueError("The wallbox returned an invalid firmware version")
            self._latest_url = data.get("url")
            self._attr_installed_version = str(self._coordinator.config.software_version)
            self._attr_latest_version = str(latest)
            self._attr_available = True
        except (ClientError, TimeoutError, ValueError, KeyError, ConnectionError) as err:
            raise UpdateFailed(f"Firmware check failed: {err}") from err

    async def async_install(self, version, backup, **kwargs):
        if not self.available or not self._latest_url:
            raise HomeAssistantError("Check for an available firmware package before installing")
        if self._coordinator.status.is_charging is not False:
            raise HomeAssistantError("Stop charging and confirm the wallbox status before installing firmware")
        if version is not None and version != self.latest_version:
            raise HomeAssistantError("Only the firmware version offered by the wallbox can be installed")
        try:
            await self._coordinator.api_client.async_install_update(self._latest_url, int(self.latest_version))
        except TimeoutError as err:
            raise HomeAssistantError(
                "Firmware request timed out; check the wallbox before retrying because installation may have started"
            ) from err
