"""Part 1 of the OptiDose History integration.

The expected times below describe the 20 original mock sessions in Philippine
time. SMPL-0019 was recorded on December 1 at 19:45, the second session that day.
Run from the project root with
python -m unittest discover -s tests/unit/history_part -p "test_history_timestamps.py" -v
"""

import unittest
from datetime import UTC, datetime, timedelta, timezone

from app.mock_data.history_data import history_dashboard_data
from app.utils.dashboard_computations import calculate_dashboard_metrics
from app.utils.datetime_utils import format_datetime, parse_timestamp

# Pin the source data independently of the production timezone helper.
PHILIPPINE_TIME = timezone(timedelta(hours=8))
ORIGINAL_LOCAL = {
    f"SMPL-{day:04d}": datetime(2026, 12, day, 9, 45, tzinfo=PHILIPPINE_TIME)
    for day in range(1, 21)
    if day != 19
}
ORIGINAL_LOCAL["SMPL-0019"] = datetime(2026, 12, 1, 19, 45, tzinfo=PHILIPPINE_TIME)


class HistoryTimestampTests(unittest.TestCase):
    def test_original_twenty_sample_references_are_present_once(self):
        samples = [row["sample_ref_number"] for row in history_dashboard_data]
        self.assertCountEqual(samples, ORIGINAL_LOCAL.keys())

    def test_all_session_starts_are_valid_utc_strings_ending_in_z(self):
        for row in history_dashboard_data:
            with self.subTest(sample=row["sample_ref_number"]):
                stamp = row["validation"].get("session_started_at")
                self.assertIsInstance(stamp, str)
                self.assertTrue(stamp.endswith("Z"), f"Expected a UTC Z suffix in {stamp!r}")
                self.assertIsNotNone(parse_timestamp(stamp), f"Invalid timestamp {stamp!r}")

    def test_each_sample_has_the_expected_utc_instant(self):
        for row in history_dashboard_data:
            sample = row["sample_ref_number"]
            with self.subTest(sample=sample):
                original = ORIGINAL_LOCAL[sample]
                expected = original.astimezone(UTC).isoformat().replace("+00:00", "Z")
                self.assertEqual(row["validation"]["session_started_at"], expected)

    def test_shared_formatter_restores_the_original_manila_date_and_time(self):
        for row in history_dashboard_data:
            sample = row["sample_ref_number"]
            with self.subTest(sample=sample):
                stamp = row["validation"]["session_started_at"]
                expected = ORIGINAL_LOCAL[sample].strftime("%Y-%m-%d %H:%M:%S")
                self.assertEqual(format_datetime(stamp), expected)

    def test_december_first_keeps_both_morning_and_evening_sessions(self):
        sessions = {
            row["sample_ref_number"]: row["validation"]["session_started_at"]
            for row in history_dashboard_data
        }
        self.assertEqual(sessions["SMPL-0001"], "2026-12-01T01:45:00Z")
        self.assertEqual(sessions["SMPL-0019"], "2026-12-01T11:45:00Z")

    def test_dashboard_keeps_all_sessions_in_their_original_reporting_weeks(self):
        weeks = {
            "2026-11-30": [1, 2, 3, 4, 5, 6, 19],
            "2026-12-07": [7, 8, 9, 10, 11, 12, 13],
            "2026-12-14": [14, 15, 16, 17, 18, 20],
        }
        for monday, numbers in weeks.items():
            with self.subTest(week=monday):
                metrics = calculate_dashboard_metrics(history_dashboard_data, selected_week=monday)
                weekly = metrics["weekly"]
                self.assertEqual(weekly["selectedWeek"], monday)
                self.assertEqual(weekly["undatedCount"], 0)
                self.assertCountEqual(
                    [row["sampleId"] for row in weekly["rows"]],
                    [f"SMPL-{number:04d}" for number in numbers],
                )


if __name__ == "__main__":
    unittest.main()
