from datetime import datetime, timezone
import json
from pathlib import Path

from jinja2 import Environment, StrictUndefined
import pytest
import yaml

CONFIG = Path(__file__).parents[3]
pytestmark = pytest.mark.skipif(
    not (CONFIG / "templates.yaml").is_file(),
    reason="This test applies to the surrounding Home Assistant deployment",
)


def expression(key):
    def find(value):
        if isinstance(value, dict):
            if key in value and isinstance(value[key], str):
                return value[key]
            for child in value.values():
                if (found := find(child)) is not None:
                    return found
        if isinstance(value, list):
            for child in value:
                if (found := find(child)) is not None:
                    return found
        return None
    result = find(yaml.safe_load((CONFIG / "templates.yaml").read_text()))
    assert result is not None
    return result


@pytest.mark.parametrize("age,available,expected", [
    (0, True, "True"), (90, True, "True"), (90.001, True, "False"),
    (-1, True, "False"), (0, False, "False"),
])
def test_exact_garo_freshness_boundary(age, available, expected):
    now = datetime(2026, 11, 10, tzinfo=timezone.utc)
    acquired = now.timestamp() - age
    env = Environment(undefined=StrictUndefined)
    output = env.from_string(expression("garo_fresh")).render(
        now=lambda: now, states=lambda entity: acquired,
        as_timestamp=lambda value, default=None: value.timestamp() if isinstance(value, datetime) else value,
        state_attr=lambda entity, key: available,
    )
    assert output.strip() == expected


@pytest.mark.parametrize("connector,fresh,confirmed,power,expected", [
    ("SEARCH_COMM", True, False, 5000, "status_derived_zero"),
    ("NOT_CONNECTED", True, False, 5000, "status_derived_zero"),
    ("SEARCH_COMM", False, False, 5000, "unavailable"),
    ("RCD_FAULT", True, False, 5000, "uncertain_status"),
    ("UNKNOWN", True, False, 5000, "uncertain_status"),
    ("CHARGING", True, False, 5000, "pending"),
    ("CHARGING", True, True, 5000, "measured"),
    ("CHARGING", True, True, 0, "pending"),
])
def test_actual_energy_quality_template(connector, fresh, confirmed, power, expected):
    env = Environment(undefined=StrictUndefined)
    output = env.from_string(expression("garo_quality")).render(
        garo_status=connector, garo_fresh=fresh, garo_raw=power,
        is_number=lambda value: isinstance(value, (int, float)),
        state_attr=lambda entity, key: confirmed,
    )
    assert output.strip() == expected


def test_reference_dashboard_covers_every_control_and_period_action():
    dashboard = (CONFIG / "lovelace" / "device-reference.yaml").read_text()
    yaml.safe_load(dashboard)
    for entity in (
        "select.garo_wallbox_garo_wallbox", "number.garo_wallbox_current_limit",
        "number.garo_wallbox_minimum_current", "switch.garo_wallbox_charge_limiter",
        "select.garo_wallbox_outlet", "button.garo_wallbox_restart",
        "update.garo_wallbox_firmware", "sensor.garo_wallbox_current_limit_periods",
    ):
        assert entity in dashboard
    for action in ("add_current_limit_period", "set_current_limit_period", "remove_current_limit_period"):
        assert f"garo_wallbox.{action}" in dashboard


def test_existing_price_policy_is_preserved_and_uses_native_select():
    automations = yaml.safe_load((CONFIG / "automations.yaml").read_text())
    allow = next(item for item in automations if item.get("id") == "1661805454322")
    disallow = next(item for item in automations if item.get("id") == "1661805615207")
    assert allow["triggers"][0]["below"] == 1.25
    assert allow["triggers"][1]["at"] == "23:00:00"
    assert disallow["triggers"][0]["above"] == 1.25
    assert disallow["conditions"][0]["after"] == "05:59:00"
    assert disallow["conditions"][0]["before"] == "23:00:00"
    for item, mode in ((allow, "ALWAYS_ON"), (disallow, "ALWAYS_OFF")):
        assert item["actions"] == [{
            "action": "select.select_option",
            "target": {"entity_id": "select.garo_wallbox_garo_wallbox"},
            "data": {"option": mode},
        }]


def test_service_and_translation_metadata_are_valid():
    integration = Path(__file__).parents[1] / "custom_components" / "garo_wallbox"
    services = yaml.safe_load((integration / "services.yaml").read_text())
    assert {"add_current_limit_period", "set_current_limit_period", "remove_current_limit_period"} <= services.keys()
    for file in (integration / "strings.json", integration / "translations" / "en.json"):
        data = json.loads(file.read_text())
        assert "minimum_current" in data["entity"]["number"]
        assert "firmware" in data["entity"]["update"]
