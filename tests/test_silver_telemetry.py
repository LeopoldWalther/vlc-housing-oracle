"""A Silver run's telemetry: peak memory in one unit and one machine-readable line."""

import json
import unittest

from src.silver.telemetry import peak_rss_mib, run_line

KEYS = [
    "event",
    "mode",
    "outcome",
    "pending_runs",
    "processed_runs",
    "affected_listings",
    "duration_seconds",
    "peak_rss_mib",
    "transformation_version",
]


class TestPeakRssMib(unittest.TestCase):
    def test_linux_counts_kibibytes_and_darwin_bytes(self) -> None:
        self.assertEqual(2048.0, peak_rss_mib(2_097_152, "linux"))
        self.assertEqual(2048.0, peak_rss_mib(2_147_483_648, "darwin"))

    def test_it_rounds_to_a_tenth(self) -> None:
        self.assertEqual(1.5, peak_rss_mib(1_536, "linux"))
        self.assertEqual(0.1, peak_rss_mib(123, "linux"))

    def test_another_platform_is_refused_by_name(self) -> None:
        with self.assertRaisesRegex(ValueError, "win32"):
            peak_rss_mib(1, "win32")


class TestRunLine(unittest.TestCase):
    def line(self, **overrides) -> str:
        values = {
            "mode": "incremental",
            "outcome": "ok",
            "pending_runs": 3,
            "processed_runs": 3,
            "affected_listings": 120,
            "duration_seconds": 42.4567,
            "peak_rss_mib": 512.3,
            "transformation_version": "silver-v1",
        }
        return run_line(**{**values, **overrides})

    def test_it_is_one_json_line_with_the_nine_keys_event_first(self) -> None:
        line = self.line()

        self.assertNotIn("\n", line)
        parsed = json.loads(line)
        self.assertEqual(KEYS, list(parsed))
        self.assertEqual("silver_run", parsed["event"])
        self.assertEqual(42.5, parsed["duration_seconds"])

    def test_none_is_written_as_null(self) -> None:
        line = self.line(outcome="refused", pending_runs=None, affected_listings=None)

        parsed = json.loads(line)
        self.assertIsNone(parsed["pending_runs"])
        self.assertIsNone(parsed["affected_listings"])
        self.assertIn('"pending_runs": null', line)


if __name__ == "__main__":
    unittest.main()
