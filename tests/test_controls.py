import asyncio
from enum import IntFlag
import importlib
from types import ModuleType, SimpleNamespace
import sys
from unittest.mock import AsyncMock

import pytest

from _garo_wallbox_tests.garo import GaroStatus


@pytest.fixture
def controls(coordinator_module, monkeypatch):
    class HomeAssistantError(Exception):
        pass

    class GaroEntity:
        def __init__(self, coordinator, entry, key):
            self.coordinator = coordinator

    class UpdateEntity:
        @property
        def latest_version(self):
            return self._attr_latest_version

    class Features(IntFlag):
        INSTALL = 1
        PROGRESS = 4

    monkeypatch.setattr(
        sys.modules["homeassistant.const"], "EntityCategory",
        SimpleNamespace(CONFIG="config"), raising=False,
    )
    monkeypatch.setattr(sys.modules["_garo_wallbox_tests"], "GaroConfigEntry", object, raising=False)
    modules = {
        "homeassistant.components": {},
        "homeassistant.components.button": {
            "ButtonDeviceClass": SimpleNamespace(RESTART="restart"), "ButtonEntity": object,
        },
        "homeassistant.components.update": {
            "UpdateDeviceClass": SimpleNamespace(FIRMWARE="firmware"),
            "UpdateEntity": UpdateEntity, "UpdateEntityFeature": Features,
        },
        "homeassistant.exceptions": {"HomeAssistantError": HomeAssistantError},
        "_garo_wallbox_tests.base": {"GaroEntity": GaroEntity},
    }
    for name, attributes in modules.items():
        module = ModuleType(name)
        module.__path__ = []
        module.__dict__.update(attributes)
        monkeypatch.setitem(sys.modules, name, module)
    for name in ("button", "update"):
        monkeypatch.delitem(sys.modules, f"_garo_wallbox_tests.{name}", raising=False)
    return SimpleNamespace(
        button=importlib.import_module("_garo_wallbox_tests.button"),
        update=importlib.import_module("_garo_wallbox_tests.update"),
        error=HomeAssistantError,
        update_failed=coordinator_module.UpdateFailed,
    )


def device(connector="SEARCH_COMM"):
    return SimpleNamespace(
        status=GaroStatus({"serialNumber": 1234, "connector": connector}),
        last_update_success=True,
        device_id="garo_1234", device_info={},
        config=SimpleNamespace(software_version=190, package_version="1.3.8", serial_number=1234),
        api_client=SimpleNamespace(
            async_restart=AsyncMock(), async_install_update=AsyncMock(),
            async_get_update_info=AsyncMock(return_value={
                "latest_version": 200, "url": "https://example.invalid/firmware",
            }),
        ),
    )


def test_restart_rejects_charging_unknown_and_offline(controls):
    async def run():
        for connector in ("CHARGING", "UNKNOWN", "RCD_FAULT"):
            coordinator = device(connector)
            button = controls.button.GaroRestartButton(coordinator, None)
            with pytest.raises(controls.error):
                await button.async_press()
            coordinator.api_client.async_restart.assert_not_awaited()
        coordinator = device()
        coordinator.last_update_success = False
        with pytest.raises(controls.error):
            await controls.button.GaroRestartButton(coordinator, None).async_press()
        coordinator.api_client.async_restart.assert_not_awaited()
    asyncio.run(run())


def test_restart_only_sends_request_after_deliberate_idle_press(controls):
    async def run():
        coordinator = device()
        button = controls.button.GaroRestartButton(coordinator, None)
        coordinator.api_client.async_restart.assert_not_awaited()
        await button.async_press()
        coordinator.api_client.async_restart.assert_awaited_once()
    asyncio.run(run())


def test_firmware_check_does_not_install_and_errors_are_unavailable(controls):
    async def run():
        coordinator = device()
        entity = controls.update.GaroFirmwareUpdate(coordinator)
        await entity.async_update()
        assert entity.available
        coordinator.api_client.async_install_update.assert_not_awaited()
        coordinator.api_client.async_get_update_info.return_value = {"latest_version": -2}
        with pytest.raises(controls.update_failed, match="clock"):
            await entity.async_update()
        assert not entity.available
        assert entity._latest_url is None
    asyncio.run(run())


def test_firmware_install_rejects_active_unknown_stale_and_wrong_version(controls):
    async def run():
        for connector in ("CHARGING", "UNKNOWN", "RCD_FAULT"):
            coordinator = device(connector)
            entity = controls.update.GaroFirmwareUpdate(coordinator)
            await entity.async_update()
            with pytest.raises(controls.error):
                await entity.async_install(None, False)
            coordinator.api_client.async_install_update.assert_not_awaited()
        coordinator = device()
        entity = controls.update.GaroFirmwareUpdate(coordinator)
        await entity.async_update()
        with pytest.raises(controls.error, match="offered"):
            await entity.async_install("199", False)
        coordinator.last_update_success = False
        with pytest.raises(controls.error):
            await entity.async_install(None, False)
        coordinator.api_client.async_install_update.assert_not_awaited()
    asyncio.run(run())


def test_firmware_install_only_submits_offered_package_on_manual_request(controls):
    async def run():
        coordinator = device()
        entity = controls.update.GaroFirmwareUpdate(coordinator)
        await entity.async_update()
        coordinator.api_client.async_install_update.assert_not_awaited()
        await entity.async_install(None, False)
        coordinator.api_client.async_install_update.assert_awaited_once_with(
            "https://example.invalid/firmware", 200,
        )
    asyncio.run(run())
