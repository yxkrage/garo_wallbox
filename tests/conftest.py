import importlib
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from datetime import datetime, timezone

import pytest

INTEGRATION = Path(__file__).parents[1] / "custom_components" / "garo_wallbox"
PACKAGE = "_garo_wallbox_tests"
package = ModuleType(PACKAGE)
package.__path__ = [str(INTEGRATION)]
sys.modules[PACKAGE] = package
importlib.import_module(f"{PACKAGE}.garo")


@pytest.fixture
def coordinator_module(monkeypatch):
    class UpdateFailed(Exception):
        pass

    class Coordinator:
        def __class_getitem__(cls, key):
            return cls

        def __init__(self, *args, **kwargs):
            self.last_update_success = True
            self.data = None
            self.update_method = kwargs.get("update_method")
            self.notifications = 0

        def async_update_listeners(self):
            self.notifications += 1

        async def async_request_refresh(self):
            self.data = await self.update_method()

    class Store:
        def __init__(self, *args, **kwargs):
            pass

        async def async_load(self):
            return {}

    attributes = {
        "homeassistant": {},
        "homeassistant.core": {"HomeAssistant": object},
        "homeassistant.const": {"CONF_NAME": "name"},
        "homeassistant.config_entries": {"ConfigEntry": object},
        "homeassistant.helpers": {},
        "homeassistant.helpers.update_coordinator": {
            "DataUpdateCoordinator": Coordinator, "UpdateFailed": UpdateFailed,
        },
        "homeassistant.helpers.entity": {"DeviceInfo": dict},
        "homeassistant.helpers.storage": {"Store": Store},
        "homeassistant.util": {},
        "homeassistant.util.dt": {
            "utcnow": lambda: datetime.now(timezone.utc),
            "now": lambda: datetime.now(timezone.utc),
        },
    }
    for name, fields in attributes.items():
        module = ModuleType(name)
        module.__path__ = []
        module.__dict__.update(fields)
        monkeypatch.setitem(sys.modules, name, module)
        parent, _, child = name.rpartition(".")
        if parent in sys.modules:
            setattr(sys.modules[parent], child, module)
    monkeypatch.delitem(sys.modules, f"{PACKAGE}.coordinator", raising=False)
    return importlib.import_module(f"{PACKAGE}.coordinator")


@pytest.fixture
def entry():
    return SimpleNamespace(data={"name": "Test Wallbox"}, options={})
