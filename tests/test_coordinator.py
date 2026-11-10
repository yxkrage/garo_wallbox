import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from _garo_wallbox_tests.garo import GaroConfig, GaroMeter, GaroStatus
from test_api import configuration


def status(connector, power=5000, reading=10000):
    return {
        "serialNumber": 1234, "connector": connector, "currentChargingPower": power,
        "currentChargingCurrent": 8000, "latestReading": reading,
    }


class Api:
    def __init__(self, *samples):
        self.samples = list(samples)

    async def async_get_status(self, previous=None):
        sample = self.samples.pop(0)
        if isinstance(sample, BaseException):
            raise sample
        if previous is None:
            return GaroStatus(sample)
        previous.load(sample)
        return previous


def test_stale_power_confirmation_transitions(coordinator_module, entry):
    async def run():
        api = Api(
            status("SEARCH_COMM"), status("CHARGING"), status("CHARGING"),
            status("CHARGING", 5100), status("NOT_CONNECTED", 5100),
        )
        coordinator = coordinator_module.GaroDeviceCoordinator(None, entry, api, GaroConfig(configuration()))
        for expected in (False, False, False, True, False):
            await coordinator._fetch_device_data()
            assert coordinator.charging_power_confirmed is expected
        assert coordinator.status.current_charging_power == 5100
    asyncio.run(run())


def test_timeout_requires_new_confirmation_after_recovery(coordinator_module, entry):
    async def run():
        api = Api(
            status("CHARGING"), status("CHARGING", 5100), TimeoutError(),
            status("CHARGING", 5200), status("CHARGING", 5300),
        )
        coordinator = coordinator_module.GaroDeviceCoordinator(None, entry, api, GaroConfig(configuration()))
        await coordinator._fetch_device_data()
        await coordinator._fetch_device_data()
        assert coordinator.charging_power_confirmed
        with pytest.raises(coordinator_module.UpdateFailed):
            await coordinator._fetch_device_data()
        assert not coordinator.charging_power_confirmed
        coordinator.last_update_success = False
        await coordinator._fetch_device_data()
        assert not coordinator.charging_power_confirmed
        coordinator.last_update_success = True
        await coordinator._fetch_device_data()
        assert coordinator.charging_power_confirmed
    asyncio.run(run())


def test_success_timestamp_advances_on_unchanged_status(coordinator_module, entry, monkeypatch):
    async def run():
        clock = [datetime(2026, 11, 10, tzinfo=timezone.utc)]
        monkeypatch.setattr(coordinator_module.dt_util, "utcnow", lambda: clock[0])
        coordinator = coordinator_module.GaroDeviceCoordinator(
            None, entry, Api(status("SEARCH_COMM"), status("SEARCH_COMM")), GaroConfig(configuration()),
        )
        await coordinator._fetch_device_data()
        first = coordinator.last_status_success
        clock[0] += timedelta(seconds=15)
        await coordinator._fetch_device_data()
        assert coordinator.last_status_success == first + timedelta(seconds=15)
    asyncio.run(run())


def test_cancellation_is_not_swallowed(coordinator_module, entry):
    async def run():
        coordinator = coordinator_module.GaroDeviceCoordinator(
            None, entry, Api(asyncio.CancelledError()), GaroConfig(configuration()),
        )
        with pytest.raises(asyncio.CancelledError):
            await coordinator._fetch_device_data()
    asyncio.run(run())


def test_secondary_configuration_timeout_does_not_invalidate_fresh_status(coordinator_module, entry):
    async def run():
        api = Api(status("SEARCH_COMM"))

        async def fail():
            raise TimeoutError("configuration")
        api.async_get_configuration = fail
        coordinator = coordinator_module.GaroDeviceCoordinator(None, entry, api, GaroConfig(configuration()))
        coordinator._last_config_fetch -= timedelta(seconds=301)
        await coordinator._fetch_device_data()
        assert coordinator.last_status_success is not None
        assert not coordinator.configuration_available
    asyncio.run(run())


def test_missing_meter_is_unavailable_without_replacing_existing_object(coordinator_module, entry):
    async def run():
        data = configuration()
        data["localLoadBalanced"] = True
        meter = GaroMeter({"meterSerial": "test", "phase1Current": 10})
        samples = [meter, None, meter]

        async def fetch(previous):
            return samples.pop(0)
        api = SimpleNamespace(async_get_external_meter=fetch)
        coordinator = coordinator_module.GaroMeterCoordinator(None, entry, api, GaroConfig(data))
        await coordinator._fetch_device_data()
        assert "test" in coordinator.available_meter_serials
        await coordinator._fetch_device_data()
        assert "test" not in coordinator.available_meter_serials
        assert coordinator.external_meter is meter
        await coordinator._fetch_device_data()
        assert "test" in coordinator.available_meter_serials
    asyncio.run(run())
