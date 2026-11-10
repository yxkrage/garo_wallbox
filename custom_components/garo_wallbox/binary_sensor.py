from dataclasses import dataclass
from typing import Callable

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory

from . import GaroConfigEntry
from .base import GaroEntity
from .garo import GaroStatus


@dataclass(frozen=True, kw_only=True)
class GaroBinarySensorDescription(BinarySensorEntityDescription):
    get_state: Callable[[GaroStatus], bool | None]


async def async_setup_entry(hass, entry: GaroConfigEntry, async_add_entities):
    coordinator = entry.runtime_data.coordinator
    descriptions = [
        GaroBinarySensorDescription(
            key="charging", name="Charging", translation_key="charging",
            device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
            get_state=lambda status: status.is_charging,
        ),
        GaroBinarySensorDescription(
            key="vehicle_connected", name="Vehicle Connected", translation_key="vehicle_connected",
            device_class=BinarySensorDeviceClass.PLUG,
            get_state=lambda status: status.vehicle_connected,
        ),
        GaroBinarySensorDescription(
            key="problem", name="Problem", translation_key="problem",
            device_class=BinarySensorDeviceClass.PROBLEM,
            get_state=lambda status: status.problem,
        ),
        GaroBinarySensorDescription(
            key="internet_connected", name="Internet Connected", translation_key="internet_connected",
            device_class=BinarySensorDeviceClass.CONNECTIVITY,
            entity_category=EntityCategory.DIAGNOSTIC,
            get_state=lambda status: status.connected_to_internet,
        ),
        GaroBinarySensorDescription(
            key="clock_configured", name="Clock Configured", translation_key="clock_configured",
            icon="mdi:clock-check-outline", entity_category=EntityCategory.DIAGNOSTIC,
            get_state=lambda status: status.datetime_configured,
        ),
    ]
    async_add_entities([
        *(GaroBinarySensor(coordinator, entry, description) for description in descriptions),
        GaroConnectivitySensor(coordinator, entry),
    ])


class GaroBinarySensor(GaroEntity, BinarySensorEntity):
    entity_description: GaroBinarySensorDescription

    def __init__(self, coordinator, entry, description):
        self.entity_description = description
        super().__init__(coordinator, entry, description.key)

    def _async_update_attrs(self):
        self._attr_is_on = self.entity_description.get_state(self.coordinator.status)


class GaroConnectivitySensor(GaroEntity, BinarySensorEntity):
    _attr_name = "API Connected"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "api_connected")

    @property
    def available(self) -> bool:
        return True

    def _async_update_attrs(self):
        self._attr_is_on = self.coordinator.last_update_success
