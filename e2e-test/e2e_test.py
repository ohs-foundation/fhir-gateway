#
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#       http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

"""Unit tests for E2E AuditEvent timestamp and verification helpers."""

import copy
from datetime import datetime, timezone
import os
from typing import Any, Dict
import unittest

import clients
import e2e


class ParseFhirTimestampTest(unittest.TestCase):

    def test_parses_utc_offset_with_millis(self) -> None:
        parsed = clients.parse_fhir_timestamp("2026-12-24T04:48:15.907+00:00")
        self.assertEqual(
            parsed,
            datetime(2026, 12, 24, 4, 48, 15, 907000, tzinfo=timezone.utc),
        )

    def test_parses_z_suffix_and_variable_fractional_seconds(self) -> None:
        self.assertEqual(
            clients.parse_fhir_timestamp("2026-12-24T04:48:15Z"),
            datetime(2026, 12, 24, 4, 48, 15, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            clients.parse_fhir_timestamp("2026-12-24T04:48:15.9Z"),
            datetime(2026, 12, 24, 4, 48, 15, 900000, tzinfo=timezone.utc),
        )
        self.assertEqual(
            clients.parse_fhir_timestamp("2026-12-24T04:48:15.123456789+00:00"),
            datetime(2026, 12, 24, 4, 48, 15, 123456, tzinfo=timezone.utc),
        )

    def test_converts_non_utc_offsets_to_utc(self) -> None:
        self.assertEqual(
            clients.parse_fhir_timestamp("2026-12-23T20:48:15.907-08:00"),
            datetime(2026, 12, 24, 4, 48, 15, 907000, tzinfo=timezone.utc),
        )
        self.assertEqual(
            clients.parse_fhir_timestamp("2025-07-09T16:07:38.926+03:00"),
            datetime(2025, 7, 9, 13, 7, 38, 926000, tzinfo=timezone.utc),
        )
        self.assertEqual(
            clients.parse_fhir_timestamp("2026-12-24T04:48:15+0000"),
            datetime(2026, 12, 24, 4, 48, 15, 0, tzinfo=timezone.utc),
        )

    def test_rejects_missing_or_naive_timestamps(self) -> None:
        invalid_timestamps = [
            None,
            "",
            "2026-12-24",
            "2026-12-24T04:48:15",
            "not-a-ts",
        ]
        for invalid in invalid_timestamps:
            with self.assertRaises(ValueError):
                clients.parse_fhir_timestamp(invalid)  # type: ignore[arg-type]


class AssertAuditEventsTimestampTest(unittest.TestCase):

    def _base_audit_event(
        self, recorded: str, period: Dict[str, Any]
    ) -> Dict[str, Any]:
        return {
            "recorded": recorded,
            "period": period,
        }

    def test_passes_across_host_and_server_timezone_date_boundary(self) -> None:
        # 2026-12-24T04:48:15Z is 2026-12-23T20:48:15 PST (issue #476 failure).
        expected = self._base_audit_event(
            "2025-07-09T16:07:38.926+03:00",
            {"start": "2025-07-09T16:07:16+03:00"},
        )
        actual = self._base_audit_event(
            "2026-12-24T04:48:15.907+00:00",
            {
                "start": "2026-12-24T04:48:15+00:00",
                "end": "2026-12-24T04:48:15+00:00",
            },
        )
        start_utc = datetime(
            2026, 12, 24, 4, 48, 15, 500000, tzinfo=timezone.utc
        )
        end_utc = datetime(2026, 12, 24, 4, 49, 15, 500000, tzinfo=timezone.utc)
        e2e._assert_audit_events(expected, actual, start_utc, end_utc)

    def test_passes_across_utc_midnight_rollover_during_polling(self) -> None:
        expected = self._base_audit_event(
            "2025-07-09T16:07:38.926+03:00",
            {"start": "2025-07-09T16:07:16+03:00"},
        )
        actual = self._base_audit_event(
            "2026-12-23T23:59:59.900+00:00",
            {
                "start": "2026-12-23T23:59:59+00:00",
                "end": "2026-12-24T00:00:00+00:00",
            },
        )
        start_utc = datetime(2026, 12, 23, 23, 59, 59, 0, tzinfo=timezone.utc)
        end_utc = datetime(2026, 12, 24, 0, 1, 0, 0, tzinfo=timezone.utc)
        e2e._assert_audit_events(expected, actual, start_utc, end_utc)

    def test_passes_when_server_uses_non_utc_offset(self) -> None:
        expected = self._base_audit_event(
            "2025-07-09T16:07:38.926+03:00",
            {"start": "2025-07-09T16:07:16+03:00"},
        )
        # 2026-12-24T07:48:15+03:00 == 2026-12-24T04:48:15Z
        actual = self._base_audit_event(
            "2026-12-24T07:48:15.907+03:00",
            {
                "start": "2026-12-24T07:48:15+03:00",
                "end": "2026-12-24T07:48:16+03:00",
            },
        )
        start_utc = datetime(2026, 12, 24, 4, 48, 14, 0, tzinfo=timezone.utc)
        end_utc = datetime(2026, 12, 24, 4, 48, 17, 0, tzinfo=timezone.utc)
        e2e._assert_audit_events(expected, actual, start_utc, end_utc)

    def test_fails_when_recorded_outside_window(self) -> None:
        expected = self._base_audit_event(
            "2025-07-09T16:07:38.926+03:00",
            {"start": "2025-07-09T16:07:16+03:00"},
        )
        actual = self._base_audit_event(
            "2026-12-24T04:40:00.000+00:00",
            {
                "start": "2026-12-24T04:48:15+00:00",
                "end": "2026-12-24T04:48:15+00:00",
            },
        )
        start_utc = datetime(2026, 12, 24, 4, 48, 15, 0, tzinfo=timezone.utc)
        end_utc = datetime(2026, 12, 24, 4, 48, 20, 0, tzinfo=timezone.utc)
        with self.assertRaises(AssertionError) as ctx:
            e2e._assert_audit_events(expected, actual, start_utc, end_utc)
        self.assertIn("recorded", str(ctx.exception))

    def test_fails_when_period_end_missing(self) -> None:
        expected = self._base_audit_event(
            "2025-07-09T16:07:38.926+03:00",
            {"start": "2025-07-09T16:07:16+03:00"},
        )
        actual = self._base_audit_event(
            "2026-12-24T04:48:15.907+00:00",
            {"start": "2026-12-24T04:48:15+00:00"},
        )
        start_utc = datetime(2026, 12, 24, 4, 48, 15, 0, tzinfo=timezone.utc)
        end_utc = datetime(2026, 12, 24, 4, 48, 20, 0, tzinfo=timezone.utc)
        with self.assertRaises(AssertionError) as ctx:
            e2e._assert_audit_events(expected, actual, start_utc, end_utc)
        self.assertIn("period.end", str(ctx.exception))

    def test_passes_with_full_observation_fixture_and_second_truncation(
        self,
    ) -> None:
        fixture_path = os.path.join(
            os.path.dirname(__file__), "observation_audit_events.json"
        )
        expected = clients.read_file(fixture_path)[0]
        actual = copy.deepcopy(expected)
        actual["recorded"] = "2026-12-24T04:48:15.907+00:00"
        # HAPI serializes Period.start/end with second precision (truncated).
        actual["period"] = {
            "start": "2026-12-24T04:48:15+00:00",
            "end": "2026-12-24T04:48:15+00:00",
        }
        start_utc = datetime(
            2026, 12, 24, 4, 48, 15, 900000, tzinfo=timezone.utc
        )
        end_utc = datetime(2026, 12, 24, 4, 49, 15, 900000, tzinfo=timezone.utc)
        e2e._assert_audit_events(expected, actual, start_utc, end_utc)

    def test_fails_when_period_start_outside_window(self) -> None:
        expected = self._base_audit_event(
            "2025-07-09T16:07:38.926+03:00",
            {"start": "2025-07-09T16:07:16+03:00"},
        )
        actual = self._base_audit_event(
            "2026-12-24T04:48:15.907+00:00",
            {
                "start": "2026-12-24T04:40:00+00:00",
                "end": "2026-12-24T04:48:15+00:00",
            },
        )
        start_utc = datetime(2026, 12, 24, 4, 48, 15, 0, tzinfo=timezone.utc)
        end_utc = datetime(2026, 12, 24, 4, 48, 20, 0, tzinfo=timezone.utc)
        with self.assertRaises(AssertionError) as ctx:
            e2e._assert_audit_events(expected, actual, start_utc, end_utc)
        self.assertIn("period.start", str(ctx.exception))

    def test_fails_when_period_is_not_a_dict(self) -> None:
        expected = self._base_audit_event(
            "2025-07-09T16:07:38.926+03:00",
            {"start": "2025-07-09T16:07:16+03:00"},
        )
        actual = self._base_audit_event(
            "2026-12-24T04:48:15.907+00:00",
            None,  # type: ignore[arg-type]
        )
        start_utc = datetime(2026, 12, 24, 4, 48, 15, 0, tzinfo=timezone.utc)
        end_utc = datetime(2026, 12, 24, 4, 48, 20, 0, tzinfo=timezone.utc)
        with self.assertRaises(AssertionError) as ctx:
            e2e._assert_audit_events(expected, actual, start_utc, end_utc)
        self.assertIn("period", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
