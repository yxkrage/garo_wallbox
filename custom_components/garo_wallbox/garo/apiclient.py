import asyncio
import datetime
import json
import logging
import time
from typing import Any

import aiohttp

from . import const
from .garocharger import GaroCharger
from .garoconfig import GaroConfig
from .garoenergy import GaroEnergy
from .garometer import GaroMeter
from .garoschema import GaroSchema
from .garostatus import GaroStatus

_LOGGER = logging.getLogger(__name__)
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=10, connect=5)
UPDATE_TIMEOUT = aiohttp.ClientTimeout(total=60, connect=5)


class ApiClient:
    def __init__(self, client: aiohttp.ClientSession, host: str):
        self._client = client
        self._host = host
        self._pre_v1_3 = False
        self._api_detected = False
        self._configuration: GaroConfig | None = None
        self._has_meter_info = False
        self._current_divider = 1
        self._power_divider = 1
        self._configuration_lock = asyncio.Lock()

    @property
    def host(self) -> str:
        return self._host

    async def async_get_status(self, status: GaroStatus | None = None) -> GaroStatus:
        data = await self._async_get_json("status")
        if not isinstance(data, dict) or not data.get("serialNumber"):
            raise ValueError("Invalid wallbox status response")
        if status is None:
            return GaroStatus(data)
        status.load(data)
        return status

    async def _async_get_config_data(self) -> dict[str, Any]:
        data = await self._async_get_json("config", add_tick=True)
        if not isinstance(data, dict) or not data.get("serialNumber"):
            raise ValueError("Invalid wallbox configuration response")
        return data

    async def async_get_configuration(self) -> GaroConfig:
        self._configuration = GaroConfig(await self._async_get_config_data())
        return self._configuration

    async def _async_get_slave_data(self) -> list[dict[str, Any]]:
        data = await self._async_get_json("slaves/false", add_tick=True)
        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise ValueError("Invalid wallbox outlet response")
        return data

    async def async_get_slaves(self, slaves: list[GaroCharger] | None = None) -> list[GaroCharger]:
        data = await self._async_get_slave_data()
        if slaves is None:
            slaves = []
        for item in data:
            if "serialNumber" not in item:
                raise ValueError("Outlet response is missing its serial number")
            for slave in slaves:
                if slave.serial_number == item["serialNumber"]:
                    slave.load(item)
                    break
            else:
                slaves.append(GaroCharger(item))
        return slaves

    async def async_get_external_meter(self, meter: GaroMeter | None = None) -> GaroMeter | None:
        return await self._async_get_meter("meterinfo/EXTERNAL", meter)

    async def async_get_central100_meter(self, meter: GaroMeter | None = None) -> GaroMeter | None:
        return await self._async_get_meter("meterinfo/CENTRAL100", meter)

    async def async_get_central101_meter(self, meter: GaroMeter | None = None) -> GaroMeter | None:
        return await self._async_get_meter("meterinfo/CENTRAL101", meter)

    async def _async_get_meter(self, endpoint: str, meter: GaroMeter | None) -> GaroMeter | None:
        await self._async_load_meter_info()
        data = await self._async_get_json(endpoint, optional=True)
        if data is None:
            return None
        if not isinstance(data, dict) or not data.get("meterSerial"):
            raise ValueError(f"Invalid energy meter response from {endpoint}")
        if meter is None:
            return GaroMeter(data, self._current_divider, self._power_divider)
        meter.load(data)
        return meter

    async def async_get_schema(self) -> list[GaroSchema] | None:
        data = await self._async_get_json("schema", optional=True)
        if data is None:
            return None
        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise ValueError("Invalid charging schedule response")
        return [GaroSchema(item) for item in data]

    async def async_set_schema(self, id: int, start: datetime.time, stop: datetime.time,
                               day_of_the_week: int, charge_limit: int):
        await self._async_write("schema", {
            "schemaId": id,
            "start": start.strftime("%H:%M:%S"),
            "stop": stop.strftime("%H:%M:%S"),
            "weekday": day_of_the_week,
            "chargeLimit": charge_limit,
        })

    async def async_remove_schema(self, id: int):
        await self._async_write(f"schema/{id}", method="DELETE")

    async def async_set_mode(self, mode: const.Mode | str):
        if isinstance(mode, str):
            mode = {"ON": const.Mode.ON, "OFF": const.Mode.OFF}.get(mode.upper()) or const.Mode(mode)
        if self._pre_v1_3:
            await self._async_write("mode", mode.value)
        else:
            await self._async_write(f"mode/{mode.value}")

    @staticmethod
    def _validate_limit(config: GaroConfig, limit: int):
        minimum = config.master_charger.min_current_limit
        if config.twin_charger is not None:
            minimum += config.twin_charger.min_current_limit
        if isinstance(limit, bool) or not isinstance(limit, int) or not minimum <= limit <= config.max_charge_current:
            raise ValueError(f"Charge limit must be between {minimum} and {config.max_charge_current} A")

    async def async_set_current_limit(self, limit: int, replace_periods: bool = False):
        async with self._configuration_lock:
            data = await self._async_get_config_data()
            self._validate_limit(GaroConfig(data), limit)
            periods = data.get("reducedCurrentIntervals", [])
            is_all_day = (
                len(periods) == 1
                and periods[0]["weekday"] == 8
                and periods[0]["start"] == "00:00:00"
                and periods[0]["stop"] in ("00:00:00", "24:00:00")
            )
            if periods and not is_all_day and not replace_periods:
                raise ValueError("Use the period actions, or explicitly set replace_periods: true")
            if is_all_day and not replace_periods:
                periods[0]["chargeLimit"] = limit
            else:
                data["reducedCurrentIntervals"] = [{
                    "chargeLimit": limit, "schemaId": 1,
                    "start": "00:00:00", "stop": "24:00:00", "weekday": 8,
                }]
            await self._async_write("currentlimit", data)

    async def async_enable_charge_limit(self, enable: bool):
        async with self._configuration_lock:
            data = await self._async_get_config_data()
            if enable:
                config = GaroConfig(data)
                for period in config.reduced_current_intervals:
                    self._validate_limit(config, int(period["chargeLimit"]))
            data["reducedIntervalsEnabled"] = enable
            await self._async_write("currentlimit", data)

    @staticmethod
    def _period_time(value: str, *, end: bool = False) -> str:
        if end and value in ("24:00", "24:00:00"):
            return "24:00:00"
        if (
            len(value) not in (5, 8) or value[2] != ":"
            or not value[:2].isdigit() or int(value[:2]) > 23
            or (len(value) == 8 and value[5:] != ":00")
        ):
            raise ValueError("Period times must use HH:MM or HH:MM:00")
        try:
            parsed = datetime.time.fromisoformat(value)
        except ValueError as err:
            raise ValueError("Period times must use HH:MM; only stop may use 24:00") from err
        if parsed.tzinfo is not None or parsed.second or parsed.microsecond:
            raise ValueError("Period times must be local times with whole minutes")
        return parsed.strftime("%H:%M:%S")

    async def async_set_current_limit_period(self, id: int | None, start: str, stop: str,
                                             weekday: int, limit: int):
        start = self._period_time(start)
        stop = self._period_time(stop, end=True)
        if not 1 <= weekday <= 8:
            raise ValueError("Invalid period weekday")
        async with self._configuration_lock:
            data = await self._async_get_config_data()
            self._validate_limit(GaroConfig(data), limit)
            periods = data.setdefault("reducedCurrentIntervals", [])
            if id is None:
                id = max((period["schemaId"] for period in periods), default=0) + 1
                period = {"schemaId": id}
                periods.append(period)
            else:
                period = next((period for period in periods if period["schemaId"] == id), None)
                if period is None:
                    raise ValueError(f"Current limit period {id} does not exist")
            period.update(start=start, stop=stop, weekday=weekday, chargeLimit=limit)
            await self._async_write("currentlimit", data)

    async def async_remove_current_limit_period(self, id: int):
        async with self._configuration_lock:
            data = await self._async_get_config_data()
            periods = data.get("reducedCurrentIntervals", [])
            remaining = [period for period in periods if period["schemaId"] != id]
            if len(remaining) == len(periods):
                raise ValueError(f"Current limit period {id} does not exist")
            data["reducedCurrentIntervals"] = remaining
            await self._async_write("currentlimit", data)

    async def async_set_minimum_current(self, serial_number: int, limit: int):
        async with self._configuration_lock:
            config = GaroConfig(await self._async_get_config_data())
            if isinstance(limit, bool) or not isinstance(limit, int) or not 6 <= limit <= config.max_charge_current:
                raise ValueError(f"Minimum current must be between 6 and {config.max_charge_current} A")
            slaves = await self._async_get_slave_data()
            target = next((slave for slave in slaves if slave["serialNumber"] == serial_number), None)
            if target is None or "minCurrentLimit" not in target:
                raise ValueError("Minimum current is not supported by this outlet")
            target["minCurrentLimit"] = limit
            minimum = sum(slave["minCurrentLimit"] for slave in slaves
                          if slave["serialNumber"] in (config.serial_number, config.twin_serial))
            if config.charge_limit_enabled and any(
                minimum > int(period["chargeLimit"]) for period in config.reduced_current_intervals
            ):
                raise ValueError("Minimum current would exceed a configured reduced-current period")
            await self._async_write("mincurrentlimit", slaves)

    async def async_set_cable_lock_mode(self, serial_number: int, mode: const.CableLockMode):
        async with self._configuration_lock:
            slaves = await self._async_get_slave_data()
            for slave in slaves:
                if slave["serialNumber"] == serial_number:
                    slave["cableLockMode"] = mode.value
                    await self._async_write("cablelock", slave)
                    return
            raise ValueError(f"Outlet {serial_number} does not exist")

    async def async_get_energy(self, serial_number: int, now: datetime.datetime) -> GaroEnergy | None:
        response = await self._request("POST", "energy", optional=True, payload={
            "chargeboxSerial": serial_number, "year": now.year, "month": now.month,
            "meterSerial": "DEFAULT", "resolution": "DAY",
        })
        data = await self._read_json(response, optional=True)
        if data is None:
            return None
        if not isinstance(data, dict) or data.get("chargeboxSerial") != serial_number:
            raise ValueError("Energy history belongs to a different wallbox")
        return GaroEnergy.from_json(data, now)

    async def async_restart(self):
        # GARO's own UI uses GET for this state-changing operation.
        response = await self._request("GET", "warmreset")
        async with response:
            await response.read()

    async def async_get_update_info(self) -> dict[str, Any] | None:
        data = await self._async_get_json("updatecheck", optional=True, add_tick=True)
        if data is not None and not isinstance(data, dict):
            raise ValueError("Invalid firmware update response")
        return data

    async def async_install_update(self, url: str, version: int):
        response = await self._client.request(
            "POST", f"http://{self._host}:8080/update/UpdaterServlet",
            data={"url": url, "version": version}, timeout=UPDATE_TIMEOUT,
        )
        async with response:
            response.raise_for_status()
            result = json.loads(await response.text())
        if not isinstance(result, dict) or result.get("success") != 1:
            raise ValueError("Wallbox rejected the firmware download; check its internet connection")
        _LOGGER.info("Wallbox firmware installation requested")
        return result

    async def _request(self, method: str, action: str, *, optional: bool = False,
                       add_tick: bool = False, payload: Any = None) -> aiohttp.ClientResponse:
        response = await self._client.request(
            method, self._get_url(action, add_tick), json=payload, timeout=REQUEST_TIMEOUT,
        )
        # Only configuration discovery may select the old API. Missing optional
        # data must never change the transport used by the rest of the integration.
        if method == "GET" and action == "config" and not self._api_detected and response.status in (404, 405):
            response.release()
            _LOGGER.info("Trying the pre-v1.3.1 wallbox API")
            response = await self._client.request(
                method, self._get_url(action, add_tick, legacy=True), timeout=REQUEST_TIMEOUT,
            )
            if response.status == 200:
                self._pre_v1_3 = True
        if optional and response.status in (204, 404, 405):
            _LOGGER.debug("Optional wallbox endpoint %s has no data (HTTP %s)", action, response.status)
            return response
        try:
            response.raise_for_status()
        except aiohttp.ClientResponseError:
            response.release()
            raise
        if method == "GET" and action == "config":
            self._api_detected = True
        return response

    async def _read_json(self, response: aiohttp.ClientResponse, *, optional: bool = False) -> Any:
        async with response:
            if optional and response.status in (204, 404, 405):
                return None
            body = await response.text()
        if optional and not body.strip():
            _LOGGER.debug("Optional wallbox response is empty")
            return None
        data = json.loads(body)
        if data is None and not optional:
            raise ValueError("Required wallbox response is empty")
        return data

    async def _async_get_json(self, action: str, *, optional: bool = False, add_tick: bool = False) -> Any:
        response = await self._request("GET", action, optional=optional, add_tick=add_tick)
        return await self._read_json(response, optional=optional)

    async def _async_write(self, action: str, payload: Any = None, *, method: str = "POST"):
        response = await self._request(method, action, payload=payload)
        async with response:
            await response.read()

    def _get_url(self, action: str, add_tick: bool = False, *, legacy: bool = False) -> str:
        tick = f"?_={int(time.time() * 1000)}" if add_tick else ""
        if self._pre_v1_3 or legacy:
            return f"http://{self._host}:2222/rest/chargebox/{action}{tick}"
        return f"http://{self._host}:8080/servlet/rest/chargebox/{action}{tick}"

    async def _async_load_meter_info(self):
        if self._has_meter_info:
            return
        config = self._configuration or await self.async_get_configuration()
        if config.firmware_version == 2 and config.firmware_revision <= 12:
            self._current_divider = 1000
            self._power_divider = 1000
        elif config.firmware_version > 7 or (
            config.firmware_version == 7 and config.firmware_revision >= 7
        ) or (config.firmware_version == 2 and config.firmware_revision >= 13):
            self._current_divider = 10
        self._has_meter_info = True
