"""Part 6 of OptiDose History. Exercise dashboard dates and weekly reports.

Run from the project root with
python -m unittest discover -s tests/unit/history_part -p "test_dashboard_computations.py" -v
"""

import unittest
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

from app.mock_data.history_data import history_dashboard_data
from app.utils.dashboard_computations import calculate_dashboard_metrics

# In Manila the reporting week changes at 16:00 UTC on Sunday.
SUNDAY = "2026-12-06T15:59:59.999999Z"
MONDAY = "2026-12-06T16:00:00Z"


def record(sample, stamp):
    return {"sample_ref_number": sample, "validation": {"session_started_at": stamp}}


def sample_ids(rows):
    return [row["sampleId"] for row in rows]


class DashboardComputationsTests(unittest.TestCase):
    def setUp(self):
        # The clock is set to 00:00 on Monday, Dec 28 in Manila.
        clock = patch(
            "app.utils.datetime_utils._now_utc",
            return_value=datetime(2026, 12, 27, 16, tzinfo=UTC),
        )
        self.now = clock.start()
        self.addCleanup(clock.stop)

    def test_twenty_mock_sessions_keep_their_history_labels_and_original_data(self):
        data = deepcopy(history_dashboard_data)
        original = deepcopy(data)
        metrics = calculate_dashboard_metrics(data)
        rows = metrics["operations"]["trendChart"]
        self.assertEqual(len(rows), 20)
        self.assertEqual(rows, metrics["model"]["doseChart"])
        self.assertEqual(sample_ids(rows[:3]), ["SMPL-0001", "SMPL-0019", "SMPL-0002"])
        for row in rows:
            sample = row["sampleId"]
            with self.subTest(sample=sample):
                expected = (
                    "2026-12-01 19:45:00"
                    if sample == "SMPL-0019"
                    else f"2026-12-{sample[-2:]} 09:45:00"
                )
                self.assertEqual(row["startLabel"], expected)
                self.assertEqual(row["dt"].utcoffset(), timedelta(hours=8))
        self.assertEqual(data, original)

    def test_sunday_utc_crosses_into_a_new_manila_week_at_1600(self):
        data = [record("MON", MONDAY), record("SUN", SUNDAY)]
        for week, sample, label in (
            ("2026-11-30", "SUN", "2026-12-06 23:59:59"),
            ("2026-12-07", "MON", "2026-12-07 00:00:00"),
        ):
            with self.subTest(week=week):
                weekly = calculate_dashboard_metrics(data, week)["weekly"]
                self.assertEqual(weekly["selectedWeek"], week)
                self.assertEqual(weekly["sessionCount"], 1)
                self.assertEqual(sample_ids(weekly["rows"]), [sample])
                self.assertEqual(weekly["rows"][0]["startLabel"], label)
                self.assertEqual(weekly["rows"][0]["weekKey"], week)

    def test_equivalent_offsets_and_aware_datetime_share_one_week_and_time(self):
        values = [
            MONDAY,
            "2026-12-06T16:00:00+00:00",
            "2026-12-07T00:00:00+08:00",
            "2026-12-06T11:00:00-05:00",
            datetime(2026, 12, 6, 16, tzinfo=UTC),
        ]
        data = [record(str(i), value) for i, value in enumerate(values)]
        weekly = calculate_dashboard_metrics(data, "2026-12-07")["weekly"]
        self.assertEqual(weekly["sessionCount"], len(values))
        for row in weekly["rows"]:
            self.assertEqual(row["dt"].isoformat(), "2026-12-07T00:00:00+08:00")
            self.assertEqual(row["startLabel"], "2026-12-07 00:00:00")

    def test_missing_start_never_uses_validated_at_and_valid_start_wins(self):
        missing = {"sample_ref_number": "MISSING", "validation": {"validated_at": MONDAY}}
        empty = record("EMPTY", "")
        empty["validation"]["validated_at"] = MONDAY
        valid = record("VALID", MONDAY)
        valid["validation"]["validated_at"] = SUNDAY
        metrics = calculate_dashboard_metrics([missing, empty, valid], "2026-12-07")
        weekly = metrics["weekly"]
        self.assertEqual(sample_ids(weekly["rows"]), ["VALID"])
        self.assertEqual(weekly["undatedCount"], 2)
        self.assertEqual(metrics["operations"]["kpis"]["totalSessions"], 3)

    def test_invalid_naive_and_date_only_starts_are_undated(self):
        invalid = [
            None,
            "  ",
            123,
            "bad-date",
            "2026-12-07",
            date(2026, 12, 7),
            "2026-12-07T08:00:00",
            datetime(2026, 12, 7, 8),
            "2026-12-07T08:00Z",
            "2026-12-07T08:00:00+07:60",
            "2026-02-30T08:00:00Z",
            "9999-12-31T20:00:00Z",
        ]
        for value in invalid:
            with self.subTest(stamp=value):
                metrics = calculate_dashboard_metrics([record("X", value)], "2026-12-07")
                row = metrics["operations"]["trendChart"][0]
                self.assertIsNone(row["dt"])
                self.assertIsNone(row["weekKey"])
                self.assertEqual(row["startLabel"], "Unavailable")
                self.assertEqual(metrics["weekly"]["undatedCount"], 1)
                self.assertEqual(metrics["weekly"]["rows"], [])

    def test_date_only_selector_is_valid_even_though_a_date_only_start_is_not(self):
        data = [record("STAMP", MONDAY), record("DATE", "2026-12-07")]
        weekly = calculate_dashboard_metrics(data, selected_week="2026-12-07")["weekly"]
        self.assertEqual(weekly["selectedWeek"], "2026-12-07")
        self.assertEqual(sample_ids(weekly["rows"]), ["STAMP"])
        self.assertEqual(weekly["undatedCount"], 1)

    def test_midweek_selection_keeps_monday_key_and_sunday_end_across_new_year(self):
        data = [record("JAN", "2026-12-31T16:00:00Z"), record("DEC", "2026-12-28T01:00:00Z")]
        weekly = calculate_dashboard_metrics(data, "2027-01-01")["weekly"]
        self.assertEqual(weekly["selectedWeek"], "2026-12-28")
        self.assertEqual(weekly["weekLabel"], "2026-12-28 – 2027-01-03")
        self.assertEqual(sample_ids(weekly["rows"]), ["JAN", "DEC"])
        self.assertEqual(weekly["rows"][0]["startLabel"], "2027-01-01 00:00:00")

    def test_leap_day_and_month_boundary_use_the_same_reporting_week(self):
        data = [record("LEAP", "2028-02-28T16:00:00Z")]
        weekly = calculate_dashboard_metrics(data, "2028-03-01")["weekly"]
        self.assertEqual(weekly["weekLabel"], "2028-02-28 – 2028-03-05")
        self.assertEqual(weekly["rows"][0]["startLabel"], "2028-02-29 00:00:00")

    def test_empty_dashboard_uses_the_shared_manila_clock_at_monday_midnight(self):
        for hour, expected in ((15, "2026-12-21"), (16, "2026-12-28")):
            with self.subTest(hour=hour):
                self.now.return_value = datetime(2026, 12, 27, hour, tzinfo=UTC)
                weekly = calculate_dashboard_metrics([])["weekly"]
                self.assertEqual(weekly["selectedWeek"], expected)
                self.assertEqual([opt["key"] for opt in weekly["weekOptions"]], [expected])
                self.assertEqual(weekly["sessionCount"], 0)
                self.assertEqual(weekly["undatedCount"], 0)

    def test_only_undated_sessions_are_never_assigned_to_the_current_week(self):
        data = [record("UNKNOWN", None), {"sample_ref_number": "MISSING"}]
        metrics = calculate_dashboard_metrics(data)
        weekly = metrics["weekly"]
        self.assertEqual(weekly["selectedWeek"], "2026-12-28")
        self.assertEqual(weekly["undatedCount"], 2)
        self.assertEqual(weekly["rows"], [])
        self.assertEqual(sample_ids(metrics["model"]["doseChart"]), ["UNKNOWN", "MISSING"])

    def test_latest_populated_week_is_default_and_options_are_unique_newest_first(self):
        weekly = calculate_dashboard_metrics(history_dashboard_data)["weekly"]
        self.assertEqual(weekly["selectedWeek"], "2026-12-14")
        self.assertEqual(weekly["sessionCount"], 6)
        self.assertEqual(
            [option["key"] for option in weekly["weekOptions"]],
            ["2026-12-28", "2026-12-14", "2026-12-07", "2026-11-30"],
        )
        self.assertEqual(weekly["weekOptions"][-1]["label"], "2026-11-30 – 2026-12-06")

    def test_explicit_empty_week_stays_selected_and_is_in_options(self):
        weekly = calculate_dashboard_metrics(history_dashboard_data, "2026-12-21")["weekly"]
        self.assertEqual(weekly["selectedWeek"], "2026-12-21")
        self.assertEqual(weekly["sessionCount"], 0)
        self.assertIn(
            {"key": "2026-12-21", "label": "2026-12-21 – 2026-12-27"}, weekly["weekOptions"]
        )

    def test_invalid_week_selection_falls_back_to_current_manila_week(self):
        self.now.return_value = datetime(2027, 1, 4, tzinfo=UTC)
        for key in ("bad-week", "2026-02-30"):
            with self.subTest(key=key):
                weekly = calculate_dashboard_metrics(history_dashboard_data, key)["weekly"]
                self.assertEqual(weekly["selectedWeek"], "2027-01-04")
                self.assertEqual(weekly["rows"], [])

    def test_charts_sort_oldest_first_and_weekly_rows_newest_first_with_microseconds(self):
        data = [
            record("NO DATE", None),
            record("LATER", "2026-12-07T01:00:00.900000Z"),
            record("EARLIER", "2026-12-07T01:00:00.100000Z"),
        ]
        metrics = calculate_dashboard_metrics(data)
        chart = metrics["operations"]["trendChart"]
        self.assertEqual(sample_ids(chart), ["EARLIER", "LATER", "NO DATE"])
        self.assertEqual(chart[0]["startLabel"], "2026-12-07 09:00:00")
        self.assertEqual(chart[0]["startLabel"], chart[1]["startLabel"])
        self.assertEqual(sample_ids(metrics["weekly"]["rows"]), ["LATER", "EARLIER"])
        self.assertEqual(metrics["weekly"]["undatedCount"], 1)

    def test_changing_week_does_not_change_operations_or_model_metrics(self):
        first = calculate_dashboard_metrics(history_dashboard_data, "2026-11-30")
        last = calculate_dashboard_metrics(history_dashboard_data, "2026-12-14")
        self.assertEqual(first["operations"], last["operations"])
        self.assertEqual(first["model"], last["model"])
        self.assertEqual(first["weekly"]["sessionCount"], 7)
        self.assertEqual(last["weekly"]["sessionCount"], 6)
        ops = first["operations"]["kpis"]
        model = first["model"]["kpis"]
        self.assertEqual(ops["totalSessions"], 20)
        self.assertAlmostEqual(ops["averageAppliedDose"], 40.15)
        self.assertAlmostEqual(ops["turbidityComplianceRate"], 90)
        self.assertAlmostEqual(ops["averageTreatedTurbidity"], 3.52)
        self.assertAlmostEqual(model["firstTrialPassRate"], 55)
        self.assertAlmostEqual(model["averageDoseDifference"], 20 / 18)
        self.assertAlmostEqual(model["averageTrialsPerSession"], 1.7)

    def test_losing_a_timestamp_keeps_its_treatment_results_in_overall_metrics(self):
        data = deepcopy(history_dashboard_data[:2])
        before = calculate_dashboard_metrics(data, "2026-11-30")
        data[0]["validation"].pop("session_started_at")
        after = calculate_dashboard_metrics(data, "2026-11-30")
        for section in ("operations", "model"):
            self.assertEqual(before[section]["kpis"], after[section]["kpis"])
        self.assertEqual(after["weekly"]["undatedCount"], 1)
        self.assertEqual(sample_ids(after["weekly"]["rows"]), ["SMPL-0002"])


if __name__ == "__main__":
    unittest.main()
