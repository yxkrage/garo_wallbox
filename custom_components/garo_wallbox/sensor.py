from typing import Callable, Any
from dataclasses import dataclass
from datetime import time
import logging

import voluptuous as vol


from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTemperature, UnitOfElectricCurrent, UnitOfEnergy, UnitOfPower, UnitOfTime
from homeassistant.components.sensor import (
    SensorEntity,
    SensorStateClass,
    SensorDeviceClass,
    SensorEntityDescription
)
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util


from .garo import GaroStatus, const, GaroCharger, GaroMeter, GaroConfig
from .const import (
    SERVICE_SET_MODE, SERVICE_SET_CURRENT_LIMIT, SERVICE_SET_SCHEDULE,
    SERVICE_REMOVE_SCHEDULE, SERVICE_ADD_SCHEDULE, SERVICE_ADD_CURRENT_LIMIT_PERIOD,
    SERVICE_SET_CURRENT_LIMIT_PERIOD, SERVICE_REMOVE_CURRENT_LIMIT_PERIOD,
)
from .coordinator import GaroDeviceCoordinator, GaroMeterCoordinator, GaroEnergyCoordinator
from .base import GaroEntity, GaroMeterEntity
from . import GaroConfigEntry

AVAILABLE_PHASE_COUNTS = ["1","2","3"]

_LOGGER = logging.getLogger(__name__)

@dataclass(frozen=True, kw_only=True)
class GaroSensorEntityDescription(SensorEntityDescription):
    """Describes Garo sensor entity."""
    get_state: Callable[[GaroStatus], Any]

@dataclass(frozen=True, kw_only=True)
class GaroChargerSensorEntityDescription(SensorEntityDescription):
    """Describes Garo sensor entity."""
    get_state: Callable[[GaroCharger], Any]

@dataclass(frozen=True, kw_only=True)
class GaroMeterSensorEntityDescription(SensorEntityDescription):
    """Describes Garo sensor entity."""
    get_state: Callable[[GaroMeter], Any]


@dataclass(frozen=True, kw_only=True)
class GaroConfigSensorEntityDescription(SensorEntityDescription):
    get_state: Callable[[GaroConfig], Any]


async def async_setup_entry(hass: HomeAssistant, entry: GaroConfigEntry, async_add_entities):
    """Set up using config_entry."""
    coordinator = entry.runtime_data.coordinator
    entities:list[SensorEntity] = [
        GaroSensorEntity(coordinator, entry, description) for description in [            
            GaroSensorEntityDescription(
                key="status",
                translation_key="status",
                name="Status",
                options=[opt.value for opt in const.Connector],
                device_class=SensorDeviceClass.ENUM,
                state_class=None,
                get_state=lambda status: status.connector.value,
            ),
            GaroSensorEntityDescription(
                key="current_charging_current",
                translation_key="current_charging_current",
                name="Charging Current",
                icon="mdi:flash",
                device_class=SensorDeviceClass.CURRENT,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                get_state=lambda status: status.current_charging_current,
            ),
            GaroSensorEntityDescription(
                key="current_charging_power",
                translation_key="current_charging_power",
                name="Charging Power",
                icon="mdi:flash",
                device_class=SensorDeviceClass.POWER,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfPower.WATT,
                get_state=lambda status: status.current_charging_power,
            ),
            GaroSensorEntityDescription(
                key="nr_of_phases",
                translation_key="nr_of_phases",
                name="Number of Phases",
                options=AVAILABLE_PHASE_COUNTS,
                device_class=SensorDeviceClass.ENUM,
                state_class=None,
                get_state=lambda status: str(status.number_of_phases),
            ),
            GaroSensorEntityDescription(
                key="current_limit",
                translation_key="current_limit",
                name="Current Limit",
                icon="mdi:gauge",
                device_class=SensorDeviceClass.CURRENT,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                get_state=lambda status: status.current_limit,
            ),
            GaroSensorEntityDescription(
                key="pilot_level",
                translation_key="pilot_level",
                name="Pilot Level",
                icon="mdi:gauge",
                device_class=SensorDeviceClass.CURRENT,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                get_state=lambda status: status.pilot_level,
            ),
            GaroSensorEntityDescription(
                key="acc_session_energy",
                translation_key="acc_session_energy",
                name="Session Energy",
                icon="mdi:flash-outline",
                device_class=SensorDeviceClass.ENERGY,
                state_class=SensorStateClass.TOTAL_INCREASING,
                native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
                get_state=lambda status: status.accumulated_session_energy,
            ),
            GaroSensorEntityDescription(
                key="session_time",
                translation_key="session_time",
                name="Session Time",
                icon="mdi:flash-outline",
                device_class=SensorDeviceClass.DURATION,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfTime.MILLISECONDS,
                get_state=lambda status: status.accumulated_session_millis,
            ),
            GaroSensorEntityDescription(
                key="latest_reading",
                translation_key="latest_reading",
                name="Total Energy",
                icon="mdi:flash",
                device_class=SensorDeviceClass.ENERGY,
                state_class=SensorStateClass.TOTAL_INCREASING,
                native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
                get_state=lambda status: status.latest_reading,
            ),
            GaroSensorEntityDescription(
                key="latest_reading_k",
                translation_key="latest_reading_k",
                name="Total Energy kWh",
                icon="mdi:flash",
                device_class=SensorDeviceClass.ENERGY,
                state_class=SensorStateClass.TOTAL_INCREASING,
                native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
                get_state=lambda status: status.latest_reading / 1000 if status.latest_reading else None,
            ),
            GaroSensorEntityDescription(
                key="current_temperature",
                translation_key="current_temperature",
                name="Temperature",
                icon="mdi:thermometer",
                device_class=SensorDeviceClass.TEMPERATURE,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfTemperature.CELSIUS,
                get_state=lambda status: status.current_temperature,
            )
        ]]
    if (coordinator.config.has_twin):
        entities.extend(GaroSensorEntity(coordinator, entry, description) for description in [    
            GaroSensorEntityDescription(
                key="left_status",
                translation_key="left_status",
                name="Left Status",
                options=[opt.value for opt in const.Connector],
                device_class=SensorDeviceClass.ENUM,
                state_class=None,
                get_state=lambda status: status.main_charger.connector.value,
            ),
            GaroSensorEntityDescription(
                key="left_current_charging_current",
                translation_key="left_current_charging_current",
                name="Left Charging Current",
                icon="mdi:flash",
                device_class=SensorDeviceClass.CURRENT,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                get_state=lambda status: status.main_charger.current_charging_current,
            ),
            GaroSensorEntityDescription(
                key="left_current_charging_power",
                translation_key="left_current_charging_power",
                name="Left Charging Power",
                icon="mdi:flash",
                device_class=SensorDeviceClass.POWER,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfPower.WATT,
                get_state=lambda status: status.main_charger.current_charging_power,
            ),
            GaroSensorEntityDescription(
                key="left_nr_of_phases",
                translation_key="left_nr_of_phases",
                name="Left Number of Phases",
                options=AVAILABLE_PHASE_COUNTS,
                device_class=SensorDeviceClass.ENUM,
                state_class=None,
                get_state=lambda status: str(status.main_charger.number_of_phases),
            ),
            GaroSensorEntityDescription(
                key="left_pilot_level",
                translation_key="left_pilot_level",
                name="Left Pilot Level",
                icon="mdi:gauge",
                device_class=SensorDeviceClass.CURRENT,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                get_state=lambda status: status.main_charger.pilot_level,
            ),
            GaroSensorEntityDescription(
                key="left_acc_session_energy",
                translation_key="left_acc_session_energy",
                name="Left Session Energy",
                icon="mdi:flash-outline",
                device_class=SensorDeviceClass.ENERGY,
                state_class=SensorStateClass.TOTAL_INCREASING,
                native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
                get_state=lambda status: status.main_charger.accumulated_session_energy,
            ),
            GaroSensorEntityDescription(
                key="left_session_time",
                translation_key="left_session_time",
                name="Left Session Time",
                icon="mdi:flash-outline",
                device_class=SensorDeviceClass.DURATION,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfTime.MILLISECONDS,
                get_state=lambda status: status.main_charger.accumulated_session_millis,
            ),
            GaroSensorEntityDescription(
                key="left_acc_energy",
                translation_key="left_acc_energy",
                name="Left Energy",
                icon="mdi:flash",
                device_class=SensorDeviceClass.ENERGY,
                state_class=SensorStateClass.TOTAL_INCREASING,
                native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
                get_state=lambda status: status.main_charger.accumulated_energy / 1000 if status.main_charger.accumulated_energy else None,
            ),
            GaroSensorEntityDescription(
                key="right_status",
                translation_key="right_status",
                name="Right Status",
                options=[opt.value for opt in const.Connector],
                device_class=SensorDeviceClass.ENUM,
                state_class=None,
                get_state=lambda status: status.twin_charger.connector.value,
            ),
            GaroSensorEntityDescription(
                key="right_current_charging_current",
                translation_key="right_current_charging_current",
                name="Right Charging Current",
                icon="mdi:flash",
                device_class=SensorDeviceClass.CURRENT,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                get_state=lambda status: status.twin_charger.current_charging_current,
            ),
            GaroSensorEntityDescription(
                key="right_current_charging_power",
                translation_key="right_current_charging_power",
                name="Right Charging Power",
                icon="mdi:flash",
                device_class=SensorDeviceClass.POWER,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfPower.WATT,
                get_state=lambda status: status.twin_charger.current_charging_power,
            ),
            GaroSensorEntityDescription(
                key="right_nr_of_phases",
                translation_key="right_nr_of_phases",
                name="Right Number of Phases",
                options=AVAILABLE_PHASE_COUNTS,
                device_class=SensorDeviceClass.ENUM,
                state_class=None,
                get_state=lambda status: str(status.twin_charger.number_of_phases),
            ),
            GaroSensorEntityDescription(
                key="right_pilot_level",
                translation_key="right_pilot_level",
                name="Right Pilot Level",
                icon="mdi:gauge",
                device_class=SensorDeviceClass.CURRENT,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                get_state=lambda status: status.twin_charger.pilot_level,
            ),
            GaroSensorEntityDescription(
                key="right_acc_session_energy",
                translation_key="right_acc_session_energy",
                name="Right Session Energy",
                icon="mdi:flash-outline",
                device_class=SensorDeviceClass.ENERGY,
                state_class=SensorStateClass.TOTAL_INCREASING,
                native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
                get_state=lambda status: status.twin_charger.accumulated_session_energy,
            ),
            GaroSensorEntityDescription(
                key="right_session_time",
                translation_key="right_session_time",
                name="Right Session Time",
                icon="mdi:flash-outline",
                device_class=SensorDeviceClass.DURATION,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfTime.MILLISECONDS,
                get_state=lambda status: status.twin_charger.accumulated_session_millis,
            ),
            GaroSensorEntityDescription(
                key="right_acc_energy",
                translation_key="right_acc_energy",
                name="Right Energy",
                icon="mdi:flash",
                device_class=SensorDeviceClass.ENERGY,
                state_class=SensorStateClass.TOTAL_INCREASING,
                native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
                get_state=lambda status: status.twin_charger.accumulated_energy / 1000 if status.twin_charger.accumulated_energy else None,
            ),
        ])
    entities.append(
        GaroLegacySensorEntity(
            coordinator, 
            entry, 
            GaroSensorEntityDescription(
                key="sensor",
                translation_key="sensor",
                name=coordinator.main_charger_name,
                icon="mdi:car-electric",
                options=[opt.value for opt in const.Mode],
                device_class=SensorDeviceClass.ENUM,
                state_class=None,
                get_state=lambda status: status.mode.value,
            )
        ))
    
    def add_charger_entities(charger: GaroCharger):
        entities.extend(GaroChargerSensorEntity(coordinator, entry, description, charger) for description in [    
            GaroChargerSensorEntityDescription(
                key="status",
                translation_key="status",
                name="Status",
                options=[opt.value for opt in const.Connector],
                device_class=SensorDeviceClass.ENUM,
                state_class=None,
                get_state=lambda charger: charger.connector.value,
            ),
            GaroChargerSensorEntityDescription(
                key="current_charging_current",
                translation_key="current_charging_current",
                name="Charging Current",
                icon="mdi:flash",
                device_class=SensorDeviceClass.CURRENT,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                get_state=lambda charger: charger.current_charging_current,
            ),
            GaroChargerSensorEntityDescription(
                key="current_charging_power",
                translation_key="current_charging_power",
                name="Charging Power",
                icon="mdi:flash",
                device_class=SensorDeviceClass.POWER,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfPower.WATT,
                get_state=lambda charger: charger.current_charging_power,
            ),
            GaroChargerSensorEntityDescription(
                key="nr_of_phases",
                translation_key="nr_of_phases",
                name="Number of Phases",
                options=AVAILABLE_PHASE_COUNTS,
                device_class=SensorDeviceClass.ENUM,
                state_class=None,
                get_state=lambda charger: str(charger.number_of_phases),
            ),
            GaroChargerSensorEntityDescription(
                key="pilot_level",
                translation_key="pilot_level",
                name="Pilot Level",
                icon="mdi:gauge",
                device_class=SensorDeviceClass.CURRENT,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                get_state=lambda charger: charger.pilot_level,
            ),
            GaroChargerSensorEntityDescription(
                key="acc_session_energy",
                translation_key="acc_session_energy",
                name="Session Energy",
                icon="mdi:flash-outline",
                device_class=SensorDeviceClass.ENERGY,
                state_class=SensorStateClass.TOTAL_INCREASING,
                native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
                get_state=lambda charger: charger.accumulated_session_energy,
            ),
            GaroChargerSensorEntityDescription(
                key="session_time",
                translation_key="session_time",
                name="Session Time",
                icon="mdi:flash-outline",
                device_class=SensorDeviceClass.DURATION,
                state_class=SensorStateClass.MEASUREMENT,
                native_unit_of_measurement=UnitOfTime.MILLISECONDS,
                get_state=lambda charger: charger.accumulated_session_millis,
            ),
            GaroChargerSensorEntityDescription(
                key="acc_energy",
                translation_key="acc_energy",
                name="Total Energy",
                icon="mdi:flash",
                device_class=SensorDeviceClass.ENERGY,
                state_class=SensorStateClass.TOTAL_INCREASING,
                native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
                get_state=lambda charger: charger.accumulated_energy / 1000 if charger.accumulated_energy else None,
            )
        ])
    entities.append(GaroScheduleSensorEntity(coordinator, entry))

    if coordinator.config.has_slaves:
        for slave in coordinator.slaves:
            add_charger_entities(slave)

    if entry.runtime_data.meter_coordinator:
        meter_coordinator = entry.runtime_data.meter_coordinator
        def add_meter_sentities(meter: GaroMeter, is_3_phase: bool = True):
            entities.extend(GaroMeterSensorEntity(meter_coordinator, entry, description, meter) for description in [    
                GaroMeterSensorEntityDescription(
                    key="meter_l1_current",
                    translation_key="meter_l1_current",
                    name="Current phase L1",
                    device_class=SensorDeviceClass.CURRENT,
                    state_class=SensorStateClass.MEASUREMENT,
                    native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                    get_state=lambda meter: meter.l1_current,
                ),
                GaroMeterSensorEntityDescription(
                    key="meter_l2_current",
                    translation_key="meter_l2_current",
                    name="Current phase L2",
                    device_class=SensorDeviceClass.CURRENT,
                    state_class=SensorStateClass.MEASUREMENT,
                    native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                    get_state=lambda meter: meter.l2_current,
                    entity_registry_enabled_default=is_3_phase
                ),
                GaroMeterSensorEntityDescription(
                    key="meter_l3_current",
                    translation_key="meter_l3_current",
                    name="Current phase L3",
                    device_class=SensorDeviceClass.CURRENT,
                    state_class=SensorStateClass.MEASUREMENT,
                    native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
                    get_state=lambda meter: meter.l3_current,
                    entity_registry_enabled_default=is_3_phase,
                ),
                GaroMeterSensorEntityDescription(
                    key="meter_l1_power",
                    translation_key="meter_l1_power",
                    name="Power consumption phase L1",
                    device_class=SensorDeviceClass.POWER,
                    state_class=SensorStateClass.MEASUREMENT,
                    native_unit_of_measurement=UnitOfPower.KILO_WATT,
                    get_state=lambda meter: round(meter.l1_current*meter_coordinator.voltage, -1)/1000 if meter_coordinator.calculate_power else meter.l1_power,
                ),
                GaroMeterSensorEntityDescription(
                    key="meter_l2_power",
                    translation_key="meter_l2_power",
                    name="Power consumption phase L2",
                    device_class=SensorDeviceClass.POWER,
                    state_class=SensorStateClass.MEASUREMENT,
                    native_unit_of_measurement=UnitOfPower.KILO_WATT,
                    get_state=lambda meter: round(meter.l2_current*meter_coordinator.voltage, -1)/1000 if meter_coordinator.calculate_power else meter.l2_power,
                    entity_registry_enabled_default=is_3_phase,
                ),
                GaroMeterSensorEntityDescription(
                    key="meter_l3_power",
                    translation_key="meter_l3_power",
                    name="Power consumption phase L3",
                    device_class=SensorDeviceClass.POWER,
                    state_class=SensorStateClass.MEASUREMENT,
                    native_unit_of_measurement=UnitOfPower.KILO_WATT,
                    get_state=lambda meter: round(meter.l3_current*meter_coordinator.voltage, -1)/1000 if meter_coordinator.calculate_power else meter.l3_power,
                    entity_registry_enabled_default=is_3_phase,
                ),
                GaroMeterSensorEntityDescription(
                    key="meter_power_consumption",
                    translation_key="meter_power_consumption",
                    name="Power consumption",
                    device_class=SensorDeviceClass.POWER,
                    state_class=SensorStateClass.MEASUREMENT,
                    native_unit_of_measurement=UnitOfPower.KILO_WATT,
                    get_state=lambda meter: round((meter.l1_current+meter.l2_current+meter.l3_current)*meter_coordinator.voltage, -1)/1000 if meter_coordinator.calculate_power else meter.apparent_power,
                ),
                GaroMeterSensorEntityDescription(
                    key="meter_accumulated_energy",
                    translation_key="meter_accumulated_energy",
                    name="Energy consumption (total)",
                    device_class=SensorDeviceClass.ENERGY,
                    state_class=SensorStateClass.TOTAL_INCREASING,
                    native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
                    get_state=lambda meter: meter.accumulated_energy,
                )])
        
        if meter_coordinator.has_external_meter:
            add_meter_sentities(meter_coordinator.external_meter, meter_coordinator.external_meter.type not in [103,104])
        if meter_coordinator.has_central100_meter:
            add_meter_sentities(meter_coordinator.central100_meter, meter_coordinator.central100_meter.type not in [103,104])
        if meter_coordinator.has_central101_meter:
            add_meter_sentities(meter_coordinator.central101_meter)

    entities.extend(GaroSensorEntity(coordinator, entry, description) for description in [
        GaroSensorEntityDescription(
            key="power_mode", name="Power Mode", translation_key="power_mode",
            device_class=SensorDeviceClass.ENUM, options=[mode.value for mode in const.PowerMode],
            get_state=lambda status: status.power_mode.value,
        ),
        GaroSensorEntityDescription(
            key="charge_status_code", name="Charge Status Code", translation_key="charge_status_code",
            entity_category=EntityCategory.DIAGNOSTIC, icon="mdi:code-tags",
            get_state=lambda status: hex(status.charge_status),
        ),
    ])
    entities.extend(GaroConfigSensorEntity(coordinator, entry, description) for description in [
        GaroConfigSensorEntityDescription(
            key="warning_temperature", name="Warning Temperature", translation_key="warning_temperature",
            entity_category=EntityCategory.DIAGNOSTIC,
            device_class=SensorDeviceClass.TEMPERATURE,
            native_unit_of_measurement=UnitOfTemperature.CELSIUS,
            get_state=lambda config: config.warning_temperature,
        ),
        GaroConfigSensorEntityDescription(
            key="cutoff_temperature", name="Cutoff Temperature", translation_key="cutoff_temperature",
            entity_category=EntityCategory.DIAGNOSTIC,
            device_class=SensorDeviceClass.TEMPERATURE,
            native_unit_of_measurement=UnitOfTemperature.CELSIUS,
            get_state=lambda config: config.cutoff_temperature,
        ),
    ])
    entities.extend([
        GaroStatusAcquisitionSensor(coordinator, entry),
        GaroCurrentLimitPeriodsSensor(coordinator, entry),
        GaroEnergyHistorySensor(entry.runtime_data.energy_coordinator, "energy_today", "Energy Today"),
        GaroEnergyHistorySensor(entry.runtime_data.energy_coordinator, "energy_this_month", "Energy This Month"),
    ])
    async_add_entities(entities)

    platform = entity_platform.current_platform.get()
    if platform is not None:
        platform.async_register_entity_service(
            SERVICE_SET_MODE,
            {
                vol.Required('mode'): cv.string,
            },
            "async_set_mode",
        )
        platform.async_register_entity_service(
            SERVICE_SET_CURRENT_LIMIT,
            {
                vol.Required('limit'): cv.positive_int,
                vol.Optional('replace_periods', default=False): cv.boolean,
            },
            "async_set_current_limit",
        )
        platform.async_register_entity_service(
            SERVICE_ADD_SCHEDULE,
            {
                vol.Required('start'): cv.time,
                vol.Required('stop'): cv.time,
                vol.Required('day_of_the_week'): cv.enum(const.SchemaDayOfWeek),
                vol.Optional('charge_limit'): cv.positive_int,
            },
            "async_add_schedule",
        )
        platform.async_register_entity_service(
            SERVICE_SET_SCHEDULE,
            {
                vol.Required('id'): cv.positive_int,
                vol.Required('start'): cv.time,
                vol.Required('stop'): cv.time,
                vol.Required('day_of_the_week'): cv.enum(const.SchemaDayOfWeek),
                vol.Optional('charge_limit'): cv.positive_int,
            },
            "async_set_schedule",
        )
        platform.async_register_entity_service(
            SERVICE_REMOVE_SCHEDULE,
            {
                vol.Required('id'): cv.positive_int,
            },
            "async_remove_schedule",
        )
        period_fields = {
            vol.Required("start"): cv.string,
            vol.Required("stop"): cv.string,
            vol.Optional("day_of_the_week", default="EVERY_DAY"):
                vol.In([day.name for day in const.SchemaDayOfWeek] + ["EVERY_DAY"]),
            vol.Required("charge_limit"): cv.positive_int,
        }
        platform.async_register_entity_service(
            SERVICE_ADD_CURRENT_LIMIT_PERIOD, period_fields, "async_add_current_limit_period",
        )
        platform.async_register_entity_service(
            SERVICE_SET_CURRENT_LIMIT_PERIOD,
            {**period_fields, vol.Required("id"): cv.positive_int},
            "async_set_current_limit_period",
        )
        platform.async_register_entity_service(
            SERVICE_REMOVE_CURRENT_LIMIT_PERIOD,
            {vol.Required("id"): cv.positive_int},
            "async_remove_current_limit_period",
        )
        



class GaroStatusAcquisitionSensor(GaroEntity, SensorEntity):
    _attr_name = "Last Status Success"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: GaroDeviceCoordinator, entry):
        super().__init__(coordinator, entry, "last_status_success")
        self.entity_id = "sensor.garo_wallbox_last_status_success"

    def _async_update_attrs(self) -> None:
        self._attr_native_value = self.coordinator.last_status_success
        self._attr_extra_state_attributes = {
            "charging_power_confirmed": self.coordinator.charging_power_confirmed,
            "status_available": self.coordinator.last_update_success,
        }


class GaroSensorEntity(GaroEntity, SensorEntity):
    
    entity_description: GaroSensorEntityDescription

    def __init__(self, coordinator: GaroDeviceCoordinator, entry, description: GaroSensorEntityDescription):
        self.entity_description = description
        super().__init__(coordinator, entry, description.key)

  
    def _async_update_attrs(self) -> None:
        """Update the attributes of the sensor."""
        self._attr_native_value = self.entity_description.get_state(self.coordinator.status)

class GaroChargerSensorEntity(GaroEntity, SensorEntity):
    
    entity_description: GaroChargerSensorEntityDescription

    def __init__(self, coordinator: GaroDeviceCoordinator, entry, description: GaroChargerSensorEntityDescription, charger: GaroCharger):
        self.entity_description = description
        self._charger = charger
        super().__init__(coordinator, entry, description.key, charger)

  
    def _async_update_attrs(self) -> None:
        """Update the attributes of the sensor."""
        self._attr_native_value = self.entity_description.get_state(self._charger)

class GaroMeterSensorEntity(GaroMeterEntity, SensorEntity):
    
    entity_description: GaroMeterSensorEntityDescription

    def __init__(self, coordinator: GaroMeterCoordinator, entry, description: GaroMeterSensorEntityDescription, meter: GaroMeter):
        self.entity_description = description
        self._meter = meter
        super().__init__(coordinator, entry, description.key, meter)

  
    def _async_update_attrs(self) -> None:
        """Update the attributes of the sensor."""
        self._attr_native_value = self.entity_description.get_state(self._meter)


class GaroLegacySensorEntity(GaroSensorEntity):

    async def async_set_mode(self, mode):
        await self.coordinator.async_set_mode(mode)

    async def async_set_current_limit(self, limit, replace_periods=False):
        await self.coordinator.async_set_current_limit(limit, replace_periods)

class GaroScheduleSensorEntity(GaroEntity, SensorEntity):
    

    def __init__(self, coordinator: GaroDeviceCoordinator, entry):
        self.entity_description = SensorEntityDescription(
            key="schedule",
            translation_key="schedule",
            icon="mdi:calendar-clock",
            name="Schedule",
            state_class=None
        )
        super().__init__(coordinator, entry, self.entity_description.key)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.schema_available
  
    def _async_update_attrs(self) -> None:
        """Update the attributes of the sensor."""
        self._entries = self.coordinator.schema
        self._attr_native_value = len(self._entries)
        _LOGGER.debug(f"Updated schedule entries: {len(self._entries)}")
        
    @property
    def entries(self):
        return [{
            'id': entry.id,
            'start': entry.start,
            'stop': entry.stop,
            'day_of_the_week': entry.day_of_the_week.name,
            'charge_limit': entry.charge_limit
        } for entry in self._entries]

    @property
    def extra_state_attributes(self):
        """Return the data of the entity."""
        output = {
            "entries": self.entries,
        }
        return output
    
    async def async_add_schedule(self, start:str|time, stop:str|time, day_of_the_week: const.SchemaDayOfWeek | int, charge_limit: int = 0):
        if isinstance(day_of_the_week, const.SchemaDayOfWeek):
            day_of_the_week = day_of_the_week.value
        await self.coordinator.async_set_schema(0, start, stop, day_of_the_week, charge_limit)
        self._async_update_attrs()
        self.async_write_ha_state()
    
    async def async_set_schedule(self, id:int, start: str|time, stop:str|time, day_of_the_week: const.SchemaDayOfWeek | int, charge_limit: int = 0):
        if isinstance(day_of_the_week, const.SchemaDayOfWeek):
            day_of_the_week = day_of_the_week.value
        await self.coordinator.async_set_schema(id, start, stop, day_of_the_week, charge_limit)
        self._async_update_attrs()
        self.async_write_ha_state()

    async def async_remove_schedule(self, id:int):
        await self.coordinator.async_remove_schema(id)
        self._async_update_attrs()
        self.async_write_ha_state()


class GaroConfigSensorEntity(GaroEntity, SensorEntity):
    entity_description: GaroConfigSensorEntityDescription

    def __init__(self, coordinator, entry, description: GaroConfigSensorEntityDescription):
        self.entity_description = description
        super().__init__(coordinator, entry, description.key)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.configuration_available

    def _async_update_attrs(self):
        self._attr_native_value = self.entity_description.get_state(self.coordinator.config)


class GaroCurrentLimitPeriodsSensor(GaroEntity, SensorEntity):
    _attr_name = "Current Limit Periods"
    _attr_icon = "mdi:calendar-clock"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "current_limit_periods"

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "current_limit_periods")

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.configuration_available

    def _async_update_attrs(self):
        periods = self.coordinator.config.reduced_current_intervals
        self._attr_native_value = len(periods)
        self._attr_extra_state_attributes = {
            "enabled": self.coordinator.config.charge_limit_enabled,
            "periods": [
                {
                    "id": period["schemaId"], "start": period["start"], "stop": period["stop"],
                    "day_of_the_week": "EVERY_DAY" if period["weekday"] == 8
                        else const.SchemaDayOfWeek(period["weekday"]).name,
                    "charge_limit": period["chargeLimit"],
                } for period in periods
            ],
        }

    async def async_add_current_limit_period(self, start, stop, day_of_the_week, charge_limit):
        await self.coordinator.async_set_current_limit_period(None, start, stop, day_of_the_week, charge_limit)

    async def async_set_current_limit_period(self, id, start, stop, day_of_the_week, charge_limit):
        await self.coordinator.async_set_current_limit_period(id, start, stop, day_of_the_week, charge_limit)

    async def async_remove_current_limit_period(self, id):
        await self.coordinator.async_remove_current_limit_period(id)


class GaroEnergyHistorySensor(CoordinatorEntity[GaroEnergyCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_icon = "mdi:counter"

    def __init__(self, coordinator: GaroEnergyCoordinator, key: str, name: str):
        super().__init__(coordinator)
        self._key = key
        self._attr_name = name
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.device_coordinator.device_id}-{key}"
        self._attr_device_info = coordinator.device_coordinator.device_info

    @property
    def available(self) -> bool:
        data = self.coordinator.data
        now = dt_util.now().date()
        return (
            super().available and data is not None and data.month == now.replace(day=1)
            and (self._key != "energy_today" or now in data.daily)
        )

    @property
    def native_value(self):
        data = self.coordinator.data
        if data is None:
            return None
        return data.daily.get(dt_util.now().date()) if self._key == "energy_today" else data.month_total

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        if data is None:
            return {}
        return {
            "meter_serial": data.meter_serial,
            "month": data.month.isoformat(),
            "daily_energy_kwh": {day.isoformat(): value for day, value in data.daily.items()},
        }
