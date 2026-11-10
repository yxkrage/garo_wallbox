from copy import deepcopy
from datetime import datetime, timezone
import json
from types import SimpleNamespace
import unittest

import aiohttp

from _garo_wallbox_tests.garo import ApiClient, GaroConfig
from _garo_wallbox_tests.garo.apiclient import REQUEST_TIMEOUT, UPDATE_TIMEOUT


def configuration(periods=None):
    return {
        "serialNumber": 1234, "productId": "67", "maxChargeCurrent": 16,
        "firmwareVersion": 8, "firmwareRevision": 6, "twinSerial": -1,
        "reducedIntervalsEnabled": True, "timezone": "Europe/Stockholm",
        "slaveList": [{"serialNumber": 1234, "minCurrentLimit": 6}],
        "reducedCurrentIntervals": deepcopy(periods if periods is not None else [{
            "schemaId": 10, "start": "00:00:00", "stop": "00:00:00",
            "weekday": 8, "chargeLimit": 8,
        }]),
    }


class Response:
    def __init__(self, data=None, status=200, body=None):
        self.status = status
        self.body = json.dumps(data) if body is None else body
        self.released = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        self.release()

    async def text(self):
        return self.body

    async def read(self):
        return self.body.encode()

    def release(self):
        self.released = True

    def raise_for_status(self):
        if self.status >= 400:
            raise aiohttp.ClientResponseError(
                SimpleNamespace(real_url="http://test.invalid"), (),
                status=self.status, message="test response",
            )


class Session:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    async def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_optional_empty_meter_does_not_change_api(self):
        for response in (
            Response(status=204), Response(status=404), Response(status=405),
            Response(body=""), Response(body="null"),
        ):
            with self.subTest(status=response.status, body=response.body):
                session = Session(response, Response({"serialNumber": 1234, "connector": "SEARCH_COMM"}))
                client = ApiClient(session, "test.invalid")
                client._configuration = GaroConfig(configuration())
                self.assertIsNone(await client.async_get_external_meter())
                await client.async_get_status()
                self.assertFalse(client._pre_v1_3)
                self.assertTrue(all(":8080/" in call[1] for call in session.calls))
                self.assertTrue(response.released)

    async def test_optional_server_error_is_not_treated_as_missing(self):
        session = Session(Response(status=500))
        client = ApiClient(session, "test.invalid")
        client._configuration = GaroConfig(configuration())
        with self.assertRaises(aiohttp.ClientResponseError):
            await client.async_get_external_meter()
        self.assertFalse(client._pre_v1_3)

    async def test_required_empty_status_fails_without_fallback(self):
        session = Session(Response(status=204, body=""))
        client = ApiClient(session, "test.invalid")
        with self.assertRaises(ValueError):
            await client.async_get_status()
        self.assertEqual(len(session.calls), 1)
        self.assertFalse(client._pre_v1_3)

    async def test_legacy_detection_is_limited_to_initial_configuration(self):
        session = Session(Response(status=404), Response(configuration()), Response({"serialNumber": 1234}))
        client = ApiClient(session, "test.invalid")
        await client.async_get_configuration()
        await client.async_get_status()
        self.assertIn(":8080/", session.calls[0][1])
        self.assertIn(":2222/", session.calls[1][1])
        self.assertIn(":2222/", session.calls[2][1])

    async def test_failed_legacy_probe_does_not_select_legacy_api(self):
        client = ApiClient(Session(Response(status=404), Response(status=404)), "test.invalid")
        with self.assertRaises(aiohttp.ClientResponseError):
            await client.async_get_configuration()
        self.assertFalse(client._pre_v1_3)

    async def test_later_config_404_does_not_switch_api(self):
        session = Session(Response(configuration()), Response(status=404))
        client = ApiClient(session, "test.invalid")
        await client.async_get_configuration()
        with self.assertRaises(aiohttp.ClientResponseError):
            await client.async_get_configuration()
        self.assertEqual(len(session.calls), 2)
        self.assertFalse(client._pre_v1_3)

    async def test_timeout_is_bounded_and_not_retried(self):
        session = Session(TimeoutError())
        client = ApiClient(session, "test.invalid")
        with self.assertRaises(TimeoutError):
            await client.async_get_status()
        self.assertEqual(len(session.calls), 1)
        self.assertEqual(session.calls[0][2]["timeout"].total, 10)
        self.assertEqual(session.calls[0][2]["timeout"].connect, 5)

    async def test_current_limit_uses_correct_endpoint_and_keeps_period_id(self):
        session = Session(Response(configuration()), Response(body=""))
        await ApiClient(session, "test.invalid").async_set_current_limit(10)
        method, url, kwargs = session.calls[1]
        self.assertEqual(method, "POST")
        self.assertTrue(url.endswith("/currentlimit"))
        self.assertEqual(kwargs["json"]["reducedCurrentIntervals"][0]["schemaId"], 10)
        self.assertEqual(kwargs["json"]["reducedCurrentIntervals"][0]["chargeLimit"], 10)
        self.assertEqual(kwargs["json"]["timezone"], "Europe/Stockholm")
        self.assertIs(kwargs["timeout"], REQUEST_TIMEOUT)

    async def test_current_limit_cannot_silently_replace_periods(self):
        periods = [
            {"schemaId": 2, "start": "10:00:00", "stop": "12:00:00", "weekday": 8, "chargeLimit": 8},
            {"schemaId": 7, "start": "16:00:00", "stop": "18:00:00", "weekday": 8, "chargeLimit": 10},
        ]
        session = Session(Response(configuration(periods)))
        with self.assertRaisesRegex(ValueError, "replace_periods"):
            await ApiClient(session, "test.invalid").async_set_current_limit(12)
        self.assertEqual(len(session.calls), 1)
        session = Session(Response(configuration(periods)), Response(body=""))
        await ApiClient(session, "test.invalid").async_set_current_limit(12, replace_periods=True)
        self.assertEqual(len(session.calls[1][2]["json"]["reducedCurrentIntervals"]), 1)

    async def test_current_limit_bounds(self):
        for limit in (5, 17, True, 6.5):
            with self.subTest(limit=limit):
                session = Session(Response(configuration()))
                with self.assertRaises(ValueError):
                    await ApiClient(session, "test.invalid").async_set_current_limit(limit)
                self.assertEqual(len(session.calls), 1)

    async def test_write_failures_are_reported(self):
        session = Session(Response(configuration()), Response(status=403))
        with self.assertRaises(aiohttp.ClientResponseError):
            await ApiClient(session, "test.invalid").async_set_current_limit(8)
        self.assertEqual(len(session.calls), 2)

    async def test_period_edit_preserves_other_periods(self):
        periods = [
            {"schemaId": 2, "start": "10:00:00", "stop": "12:00:00", "weekday": 8, "chargeLimit": 8},
            {"schemaId": 7, "start": "16:00:00", "stop": "18:00:00", "weekday": 8, "chargeLimit": 10},
        ]
        session = Session(Response(configuration(periods)), Response(body=""))
        await ApiClient(session, "test.invalid").async_set_current_limit_period(2, "09:00", "24:00", 1, 12)
        updated = session.calls[1][2]["json"]["reducedCurrentIntervals"]
        self.assertEqual(updated[1], periods[1])
        self.assertEqual(updated[0], {
            "schemaId": 2, "start": "09:00:00", "stop": "24:00:00", "weekday": 1, "chargeLimit": 12,
        })

    async def test_period_add_allocates_unique_id(self):
        session = Session(Response(configuration()), Response(body=""))
        await ApiClient(session, "test.invalid").async_set_current_limit_period(None, "22:00", "06:00", 8, 8)
        periods = session.calls[1][2]["json"]["reducedCurrentIntervals"]
        self.assertEqual([period["schemaId"] for period in periods], [10, 11])

    async def test_period_remove_preserves_other_periods(self):
        periods = [
            {"schemaId": id, "start": "00:00:00", "stop": "24:00:00", "weekday": id, "chargeLimit": 8}
            for id in (1, 2)
        ]
        session = Session(Response(configuration(periods)), Response(body=""))
        await ApiClient(session, "test.invalid").async_remove_current_limit_period(1)
        self.assertEqual(session.calls[1][2]["json"]["reducedCurrentIntervals"], [periods[1]])

    async def test_unknown_period_id_is_not_written(self):
        session = Session(Response(configuration()))
        with self.assertRaisesRegex(ValueError, "does not exist"):
            await ApiClient(session, "test.invalid").async_remove_current_limit_period(99)
        self.assertEqual(len(session.calls), 1)

    async def test_invalid_period_times_fail_before_requests(self):
        for start, stop in (("24:00", "12:00"), ("0800", "12:00"), ("08:00:01", "12:00"), ("08:00", "25:00")):
            with self.subTest(start=start, stop=stop):
                session = Session()
                with self.assertRaises(ValueError):
                    await ApiClient(session, "test.invalid").async_set_current_limit_period(None, start, stop, 8, 8)
                self.assertFalse(session.calls)

    async def test_minimum_current_preserves_sibling_outlets(self):
        slaves = [
            {"serialNumber": 1234, "minCurrentLimit": 6, "reference": "master"},
            {"serialNumber": 5678, "minCurrentLimit": 6, "reference": "other"},
        ]
        session = Session(Response(configuration()), Response(slaves), Response(body=""))
        await ApiClient(session, "test.invalid").async_set_minimum_current(1234, 7)
        self.assertTrue(session.calls[2][1].endswith("/mincurrentlimit"))
        payload = session.calls[2][2]["json"]
        self.assertEqual(payload[0]["minCurrentLimit"], 7)
        self.assertEqual(payload[1], slaves[1])

    async def test_minimum_cannot_exceed_reduced_current(self):
        session = Session(Response(configuration()), Response([{"serialNumber": 1234, "minCurrentLimit": 6}]))
        with self.assertRaisesRegex(ValueError, "exceed"):
            await ApiClient(session, "test.invalid").async_set_minimum_current(1234, 9)
        self.assertEqual(len(session.calls), 2)

    async def test_firmware_rejection_is_not_reported_as_success(self):
        session = Session(Response({"success": 0}))
        with self.assertRaisesRegex(ValueError, "rejected"):
            await ApiClient(session, "test.invalid").async_install_update("https://example.invalid/update", 200)
        self.assertIs(session.calls[0][2]["timeout"], UPDATE_TIMEOUT)
        self.assertEqual(UPDATE_TIMEOUT.total, 60)

    async def test_optional_energy_uses_read_only_report_payload(self):
        session = Session(Response(status=204))
        client = ApiClient(session, "test.invalid")
        self.assertIsNone(await client.async_get_energy(1234, datetime(2026, 11, 10, tzinfo=timezone.utc)))
        self.assertFalse(client._pre_v1_3)
        self.assertEqual(session.calls[0][2]["json"]["resolution"], "DAY")

    async def test_history_from_another_wallbox_is_rejected(self):
        session = Session(Response({"chargeboxSerial": 9999, "timestamps": [], "values": []}))
        with self.assertRaisesRegex(ValueError, "different wallbox"):
            await ApiClient(session, "test.invalid").async_get_energy(
                1234, datetime(2026, 11, 10, tzinfo=timezone.utc),
            )
