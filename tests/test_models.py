from datetime import datetime, timezone
import ast
from pathlib import Path
import unittest
from zoneinfo import ZoneInfo

from _garo_wallbox_tests.garo import GaroConfig, GaroEnergy, GaroStatus
from _garo_wallbox_tests.garo.const import Connector
from test_api import configuration
from _garo_wallbox_tests.const import ENERGY_FETCH_INTERVAL, DEFAULT_DEVICE_FETCH_INTERVAL


class ModelTests(unittest.TestCase):
    def test_requested_polling_intervals(self):
        self.assertEqual(ENERGY_FETCH_INTERVAL, 300)
        self.assertEqual(DEFAULT_DEVICE_FETCH_INTERVAL, 15)

    def test_sensor_platform_cannot_use_configuration_category(self):
        source = Path(__file__).parents[1] / "custom_components" / "garo_wallbox" / "sensor.py"
        invalid_categories = [
            node for node in ast.walk(ast.parse(source.read_text()))
            if isinstance(node, ast.Attribute) and node.attr == "CONFIG"
            and isinstance(node.value, ast.Name) and node.value.id == "EntityCategory"
        ]
        self.assertEqual(invalid_categories, [])

    def test_string_false_does_not_enable_load_balancing(self):
        data = configuration()
        data.update(localLoadBalanced="false", groupLoadBalanced="FALSE", groupLoadBalanced101=False)
        self.assertFalse(GaroConfig(data).has_load_balancer)

    def test_unknown_connector_does_not_retain_old_charging_state(self):
        status = GaroStatus({"serialNumber": 1234, "connector": "CHARGING"})
        status.load({"serialNumber": 1234, "connector": "NEW_UNKNOWN_STATUS"})
        self.assertEqual(status.connector, Connector.UNKNOWN)
        self.assertIsNone(status.is_charging)
        self.assertIsNone(status.vehicle_connected)
        self.assertIsNone(status.problem)

    def test_search_comm_matches_native_unplugged_state_without_altering_raw_power(self):
        status = GaroStatus({"serialNumber": 1234, "connector": "SEARCH_COMM", "currentChargingPower": 5000})
        self.assertFalse(status.vehicle_connected)
        self.assertFalse(status.is_charging)
        self.assertFalse(status.problem)
        self.assertEqual(status.current_charging_power, 5000)

    def test_vehicle_connection_cycle_while_disabled_by_mode(self):
        status = GaroStatus({"serialNumber": 1234, "mode": "ALWAYS_OFF",
                             "connector": "SEARCH_COMM", "chargeStatus": 0x10})
        self.assertFalse(status.vehicle_connected)
        blocked = {"serialNumber": 1234, "mode": "ALWAYS_OFF",
                   "connector": "DISABLED", "chargeStatus": 0x30}
        status.load(blocked)
        self.assertTrue(status.vehicle_connected)
        self.assertFalse(status.is_charging)
        self.assertEqual(status.connector, Connector.DISABLED)
        self.assertEqual(status.charge_status, 0x30)
        status.load(dict(blocked, connector="SEARCH_COMM", chargeStatus=0x10))
        self.assertFalse(status.vehicle_connected)

    def test_disabled_connection_hint_requires_explicit_mode_and_code(self):
        blocked = {"serialNumber": 1234, "mode": "ALWAYS_OFF",
                   "connector": "DISABLED", "chargeStatus": 0x30}
        for changes in ({"mode": "SCHEMA"}, {"mode": "ALWAYS_ON"},
                        {"chargeStatus": 0x10}, {"mode": None}, {"chargeStatus": None}):
            with self.subTest(changes=changes):
                status = GaroStatus(blocked)
                payload = dict(blocked, **changes)
                payload = {key: value for key, value in payload.items() if value is not None}
                self.assertTrue(status.load(payload))
                self.assertIsNone(status.vehicle_connected)
                self.assertFalse(status.is_charging)

    def test_connected_and_paused_are_not_charging(self):
        for connector in ("CONNECTED", "CHARGING_PAUSED", "CHARGING_FINISHED", "UNAVAILABLE"):
            with self.subTest(connector=connector):
                status = GaroStatus({"serialNumber": 1234, "connector": connector})
                self.assertTrue(status.vehicle_connected)
                self.assertFalse(status.is_charging)

    def test_fault_does_not_invent_vehicle_or_charging_state(self):
        status = GaroStatus({"serialNumber": 1234, "connector": "RCD_FAULT"})
        self.assertTrue(status.problem)
        self.assertIsNone(status.vehicle_connected)
        self.assertIsNone(status.is_charging)

    def test_optional_diagnostics_remain_unknown_when_absent(self):
        status = GaroStatus({"serialNumber": 1234})
        self.assertIsNone(status.connected_to_internet)
        self.assertIsNone(status.datetime_configured)

    def test_history_dates_use_local_timezone_and_values_are_kwh(self):
        now = datetime(2026, 11, 10, 15, tzinfo=ZoneInfo("Europe/Stockholm"))
        timestamp = datetime(2026, 11, 9, 23, 30, tzinfo=timezone.utc).timestamp() * 1000
        energy = GaroEnergy.from_json({"timestamps": [timestamp], "values": [16.7], "meterSerial": "test"}, now)
        self.assertEqual(energy.daily[now.date()], 16.7)
        self.assertEqual(energy.month_total, 16.7)

    def test_history_rejects_bad_shapes_and_values(self):
        now = datetime(2026, 11, 10, tzinfo=timezone.utc)
        timestamp = now.timestamp() * 1000
        for data in (
            {}, {"timestamps": [timestamp], "values": []},
            {"timestamps": [timestamp], "values": [-1]},
            {"timestamps": [timestamp], "values": [float("nan")]},
            {"timestamps": [timestamp], "values": [True]},
            {"timestamps": [timestamp, timestamp], "values": [1, 2]},
            {"timestamps": [datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp() * 1000], "values": [1]},
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                GaroEnergy.from_json(data, now)
