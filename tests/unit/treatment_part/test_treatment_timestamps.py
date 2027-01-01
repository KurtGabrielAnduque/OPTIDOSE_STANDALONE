"""OptiDose Treatment, Part 1. Check the three fixed sample records.

Run from the project root with
python -m unittest discover -s tests/unit/treatment_part -p "test_treatment_timestamps.py" -v
"""

import unittest
from copy import deepcopy
from datetime import UTC, datetime, timedelta

from app.mock_data.treatment_data import (
    final_data_for_prediction_page,
    initial_validation_data,
    validation_result_data,
)
from app.utils.dashboard_computations import calculate_dashboard_metrics
from app.utils.datetime_utils import format_datetime, parse_timestamp


class TreatmentTimestampTests(unittest.TestCase):
    def setUp(self):
        self.prediction = final_data_for_prediction_page[0]
        self.initial = initial_validation_data[0]
        self.result = validation_result_data[0]
        self.stages = {
            "prediction": self.prediction,
            "before_trial_1": self.initial,
            "completed": self.result,
        }

    def test_all_stages_keep_the_same_sample_and_analysis_time(self):
        for stage, sample in self.stages.items():
            with self.subTest(stage=stage):
                self.assertEqual(sample["sample_ref_number"], self.prediction["sample_ref_number"])
                self.assertEqual(sample.get("analyzed_at"), "2026-12-21T01:00:00Z")
                self.assertNotIn("analyzed_at", sample.get("validation", {}))

    def test_prediction_analysis_displays_the_original_manila_time(self):
        stamp = self.prediction["analyzed_at"]
        self.assertEqual(parse_timestamp(stamp), datetime(2026, 12, 21, 1, tzinfo=UTC))
        self.assertEqual(format_datetime(stamp), "2026-12-21 09:00:00")
        self.assertNotIn("session_started_at", self.prediction)
        self.assertNotIn("session_started_at", self.prediction.get("validation", {}))

    def test_before_trial_one_the_start_is_explicitly_none(self):
        validation = self.initial["validation"]
        self.assertIn("session_started_at", validation)
        self.assertIsNone(validation["session_started_at"])
        self.assertEqual(validation["validation_trials"], [])
        self.assertIsNone(validation["final_validated_dosage"])

    def test_completed_session_start_restores_the_original_manila_time(self):
        stamp = self.result["validation"]["session_started_at"]
        self.assertEqual(stamp, "2026-12-21T01:45:00Z")
        self.assertEqual(parse_timestamp(stamp), datetime(2026, 12, 21, 1, 45, tzinfo=UTC))
        self.assertEqual(format_datetime(stamp), "2026-12-21 09:45:00")

    def test_example_keeps_the_original_45_minute_gap(self):
        # This is specific to SMPL-0021, not a sample validity limit.
        analyzed = parse_timestamp(self.result.get("analyzed_at"))
        started = parse_timestamp(self.result["validation"].get("session_started_at"))
        self.assertIsNotNone(analyzed)
        self.assertIsNotNone(started)
        self.assertEqual(started - analyzed, timedelta(minutes=45))

    def test_both_trials_belong_to_one_session(self):
        validation = self.result["validation"]
        self.assertNotIn("session_started_at", self.result)
        self.assertIsNotNone(validation["session_started_at"])
        trials = validation["validation_trials"]
        self.assertEqual(
            [(t["trial_no"], t["status"]) for t in trials], [(1, "failed"), (2, "passed")]
        )
        for trial in trials:
            self.assertNotIn("session_started_at", trial)
        self.assertEqual(validation["final_validated_dosage"], 30)
        self.assertEqual(validation["overall_status"], "validated")

    def test_validated_at_is_absent_even_when_the_value_would_be_none(self):
        for stage, sample in self.stages.items():
            with self.subTest(stage=stage):
                self.assertNotIn("validated_at", sample)
                validation = sample.get("validation", {})
                self.assertNotIn("validated_at", validation)
                for trial in validation.get("validation_trials", []):
                    self.assertNotIn("validated_at", trial)

    def test_process_durations_stay_in_seconds(self):
        for sample in (self.initial, self.result):
            procedure = sample["validation"]["treatment_procedure_configuration"]
            coag = procedure["coagulation_config"]
            self.assertEqual(coag["flash_mixing_duration"], 8)
            self.assertEqual(coag["coagulant_dispense_timing"], 5)
            self.assertEqual(
                [s["duration"] for s in coag["slow_mixing_configurations"]], [100, 60, 120]
            )
            self.assertEqual(coag["settling_duration"], 960)

    def test_analyzed_at_alone_does_not_assign_a_reporting_week(self):
        metrics = calculate_dashboard_metrics([deepcopy(self.initial)], selected_week="2026-12-21")
        self.assertEqual(metrics["weekly"]["undatedCount"], 1)
        self.assertEqual(metrics["weekly"]["rows"], [])
        self.assertIsNone(metrics["operations"]["trendChart"][0]["weekKey"])

    def test_dashboard_dates_the_result_by_session_start_and_preserves_utc(self):
        sample = deepcopy(self.result)
        original = deepcopy(sample)
        weekly = calculate_dashboard_metrics([sample], selected_week="2026-12-21")["weekly"]
        self.assertEqual(weekly["sessionCount"], 1)
        self.assertEqual(weekly["undatedCount"], 0)
        row = weekly["rows"][0]
        self.assertEqual(row["sampleId"], self.result["sample_ref_number"])
        self.assertEqual(row["startLabel"], "2026-12-21 09:45:00")
        self.assertEqual(row["weekKey"], "2026-12-21")
        self.assertEqual(row["trialCount"], 2)
        self.assertEqual(sample, original)


if __name__ == "__main__":
    unittest.main()
