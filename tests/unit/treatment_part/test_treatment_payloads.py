"""Treatment payloads, Part 1. Run this file from the OptiDose project root with
python -m unittest discover -s tests/unit/treatment_part -p "test_treatment_payloads.py" -v
"""

import json
import os
import unittest
from copy import deepcopy
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from app.mock_data.dosage_data import (
    ALTERNATIVE,
    ALUM,
    MAIN,
    PACL,
    advanced_dosage_recommendation_payload,
    dosage_recommendation_payload,
    manual_prediction_input,
)
from app.mock_data.history_data import history_dashboard_data
from app.mock_data.settings_payload import settings_payload
from app.mock_data.treatment_data import (
    final_data_for_prediction_page,
    initial_validation_data,
    validation_result_data,
)
from app.mock_services.mock_treatment_service import build_result_payload, checked_trial
from app.ui.main_window import MainWindow
from app.utils.dashboard_computations import calculate_dashboard_metrics
from app.utils.datetime_utils import format_session_duration, parse_timestamp
from app.utils.dosage_utils import calculate_dispense_volume

SOURCES = (dosage_recommendation_payload, advanced_dosage_recommendation_payload)
STAGES = (final_data_for_prediction_page, initial_validation_data, validation_result_data)
CLOCK = "app.utils.datetime_utils._now_utc"


class TreatmentPayloadTests(unittest.TestCase):
    def test_both_modes_are_present_in_all_three_stages(self):
        for stage in STAGES:
            self.assertEqual([row["prediction_mode"] for row in stage], ["standard", "advance"])
            self.assertEqual(json.loads(json.dumps(stage, allow_nan=False)), stage)

    def test_treatment_inputs_preserve_the_prediction_and_select_alum(self):
        for index, role in enumerate((MAIN, ALTERNATIVE)):
            source = SOURCES[index]
            sample = final_data_for_prediction_page[index]
            self.assertIsNone(source["selected_for_validation"])
            self.assertNotIn("recommendation", source)
            self.assertNotIn("validation", sample)
            expected = deepcopy(source)
            if index == 0:
                expected["analyzed_at"] = "2026-09-17T01:00:00Z"
            expected.update(selected_for_validation=role, recommendation=source[role])
            self.assertEqual(sample, expected)
            self.assertIsNot(sample["recommendation"], sample[role])
            self.assertEqual(sample["recommendation"]["predicted_treatment"], ALUM)
            self.assertTrue(sample["recommendation"]["treatment_supported"])

    def test_standard_keeps_analysis_settings_and_estimated_raw_alkalinity(self):
        sample = final_data_for_prediction_page[0]
        self.assertEqual(sample["input_source"], "esp32")
        self.assertEqual(
            sample["analysis_config"], dosage_recommendation_payload["analysis_config"]
        )
        self.assertEqual(sample["alkalinity_source"], "estimated")
        self.assertIsNone(sample["raw_water_quality"]["flow_rate"])
        self.assertEqual(sample[MAIN]["predicted_dosage"], 28)
        self.assertEqual(sample[ALTERNATIVE]["predicted_treatment"], PACL)

    def test_advanced_preserves_the_original_pacl_ranking_and_manual_flow(self):
        for stage in STAGES:
            sample = stage[1]
            self.assertEqual(sample["input_source"], "manual")
            self.assertIsNone(sample["analysis_config"])
            self.assertEqual(sample["alkalinity_source"], "manual")
            self.assertEqual(sample["raw_water_quality"], manual_prediction_input)
            self.assertEqual(sample[MAIN]["predicted_treatment"], PACL)
            self.assertFalse(sample[MAIN]["treatment_supported"])
            self.assertEqual(sample["selected_for_validation"], ALTERNATIVE)
            self.assertEqual(sample["recommendation"], sample[ALTERNATIVE])
            self.assertEqual(sample["recommendation"]["predicted_dosage"], 32)

    def test_snapshots_share_no_mutable_containers(self):
        # Check references without editing global examples or depending on test order.
        seen = {}

        def visit(value, path):
            if not isinstance(value, (dict, list)):
                return
            previous = seen.setdefault(id(value), path)
            self.assertEqual(previous, path, f"Shared container at {previous} and {path}")
            children = value.items() if isinstance(value, dict) else enumerate(value)
            for key, child in children:
                visit(child, f"{path}.{key}")

        for i, obj in enumerate((*SOURCES, settings_payload, *STAGES)):
            visit(obj, str(i))

    def test_initial_validation_is_fresh_and_keeps_the_prediction_id(self):
        for sample, initial in zip(
            final_data_for_prediction_page, initial_validation_data, strict=True
        ):
            val = initial["validation"]
            self.assertEqual({k: v for k, v in initial.items() if k != "validation"}, sample)
            self.assertNotIn("id", val)
            self.assertNotIn("prediction_id", initial)
            self.assertIsNone(val["session_started_at"])
            self.assertIsNone(val["finished_session_at"])
            self.assertEqual(val["validation_trials"], [])
            self.assertIsNone(val["final_validated_dosage"])
            self.assertEqual(val["overall_status"], "in_progress")
            self.assertNotIn("above_target_confirmed", val)

    def test_procedure_snapshot_has_only_the_three_handoff_fields(self):
        expected = {key: settings_payload[key] for key in ("id", "name", "coagulation_config")}
        for stage in (initial_validation_data, validation_result_data):
            for sample in stage:
                proc = sample["validation"]["treatment_procedure_configuration"]
                self.assertEqual(proc, expected)
                self.assertEqual(proc["id"], sample["settings_id"])
                self.assertNotIn("operator_name", sample["validation"])

    def test_saved_ids_are_distinct_from_the_seeded_records(self):
        all_records = history_dashboard_data + validation_result_data
        all_vals = [r["validation"] for r in all_records]
        all_trials = [t for val in all_vals for t in val["validation_trials"]]
        for group in (all_records, all_vals, all_trials):
            self.assertEqual(len({item["id"] for item in group}), len(group))
        for sample, saved in zip(
            final_data_for_prediction_page, validation_result_data, strict=True
        ):
            self.assertEqual(saved["prediction_id"], sample["id"])
            self.assertNotIn("status", saved)
            for key in ("analysis_request_id", "sample_ref_number", "analyzed_at", "settings_id"):
                self.assertEqual(saved[key], sample[key])

    def test_saved_times_are_ordered_without_a_stored_duration(self):
        for record, expected in zip(validation_result_data, ("01:00:00", "00:30:00"), strict=True):
            val = record["validation"]
            start, end = val["session_started_at"], val["finished_session_at"]
            self.assertLessEqual(parse_timestamp(record["analyzed_at"]), parse_timestamp(start))
            self.assertLessEqual(parse_timestamp(start), parse_timestamp(end))
            self.assertEqual(format_session_duration(start, end), expected)
            for obj in (record, val, *val["validation_trials"]):
                self.assertNotIn("validated_at", obj)
                self.assertNotIn("session_duration", obj)

    def test_standard_retest_keeps_the_original_prediction(self):
        record = validation_result_data[0]
        val = record["validation"]
        first, second = val["validation_trials"]
        self.assertEqual(record["recommendation"]["predicted_dosage"], 28)
        self.assertEqual([t["applied_dosage"] for t in (first, second)], [28, 30])
        self.assertEqual([t["applied_volume"] for t in (first, second)], [14, 15])
        self.assertEqual(
            [t["resulting_water_quality"]["turbidity"] for t in (first, second)], [15.2, 1.2]
        )
        self.assertEqual([first["status"], second["status"]], ["failed", "passed"])
        self.assertEqual(val["overall_status"], "validated")
        self.assertEqual(val["final_validated_dosage"], 30)
        self.assertFalse(val["above_target_confirmed"])

    def test_advanced_confirmed_failure_preserves_the_applied_dose(self):
        val = validation_result_data[1]["validation"]
        self.assertEqual(len(val["validation_trials"]), 1)
        trial = val["validation_trials"][0]
        self.assertEqual((trial["applied_dosage"], trial["applied_volume"]), (32, 16))
        self.assertEqual(trial["status"], "failed")
        self.assertTrue(val["above_target_confirmed"])
        self.assertEqual(val["overall_status"], "not_validated")
        self.assertIsNone(val["final_validated_dosage"])

    def test_each_trial_passes_the_real_service_checks(self):
        for record in validation_result_data:
            rec = record["recommendation"]
            for number, trial in enumerate(record["validation"]["validation_trials"], start=1):
                self.assertEqual(trial["trial_no"], number)
                self.assertEqual(trial["mock_source_trial"], number)
                self.assertTrue(trial["is_mock"])
                self.assertEqual(trial["applied_chemical"], ALUM)
                self.assertEqual(checked_trial(trial), trial)
                volume = calculate_dispense_volume(
                    trial["applied_dosage"],
                    record["raw_sample_volume_ml"],
                    rec["stock_concentration_mg_per_ml"],
                )
                self.assertAlmostEqual(trial["applied_volume"], float(volume))
                self.assertEqual(
                    set(trial["resulting_water_quality"]),
                    {"turbidity", "ph", "conductivity", "temperature", "alkalinity"},
                )

    def test_finished_examples_cannot_be_saved_a_second_time(self):
        for record in validation_result_data:
            with self.assertRaisesRegex(ValueError, "already finished"):
                build_result_payload(record, above_target_confirmed=True)

    def test_dashboard_uses_selected_doses_and_excludes_the_unvalidated_dose_offset(self):
        data = calculate_dashboard_metrics(validation_result_data)
        rows = data["operations"]["trendChart"]
        self.assertEqual([r["predictedDose"] for r in rows], [28, 32])
        self.assertEqual([r["validatedDose"] for r in rows], [30, None])
        self.assertEqual([r["doseOffset"] for r in rows], [2, None])
        self.assertEqual(data["model"]["kpis"]["averageDoseDifference"], 2)
        self.assertEqual(data["model"]["kpis"]["averageTrialsPerSession"], 1.5)


class TreatmentPayloadIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def fire(self, timer):
        self.assertTrue(timer.isActive())
        timer.stop()
        timer.timeout.emit()

    def dispose(self, window):
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_both_examples_match_the_actual_prediction_treatment_and_save_paths(self):
        # Freeze time and request IDs. Let OptiDose create the real payloads and IDs.
        originals = deepcopy(STAGES)
        window = MainWindow()
        self.addCleanup(self.dispose, window)
        p, t = window.dosage_recommendation, window.treatment
        bar = t.action_bar
        now = self.enterContext(patch(CLOCK))
        uuid = self.enterContext(patch("app.mock_services.mock_prediction_service.uuid4"))
        warning = self.enterContext(
            patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Save)
        )
        self.assertEqual(window.history._records, history_dashboard_data)
        for i, expected in enumerate(validation_result_data):
            with self.subTest(mode=expected["prediction_mode"]):
                window._navigate_to(p)
                now.return_value = parse_timestamp(expected["analyzed_at"])
                uuid.return_value = expected["analysis_request_id"]
                if i == 0:
                    p.action_bar.chamber_switch.setChecked(True)
                    p.action_bar.start_btn.click()
                    self.fire(window.prediction_service._timer)
                else:
                    p._handle_advance_model_submit(deepcopy(manual_prediction_input))
                    self.assertFalse(p.action_bar.validate_btn.isEnabled())
                    p.prediction_panel.alt_btn.click()
                self.assertTrue(p.action_bar.validate_btn.isEnabled())
                p.action_bar.validate_btn.click()
                self.assertIs(window.pages.currentWidget(), t)
                self.assertNotIn("validation", p._current_data)
                self.assertEqual(t._validation_data, initial_validation_data[i])
                val = expected["validation"]
                now.return_value = parse_timestamp(val["session_started_at"])
                for n in range(2 if i == 0 else 1):
                    if n == 1:
                        t._on_dosage_adjusted(30.0, 15.0)
                    bar.chamber_switch.setChecked(True)
                    bar.start_coag_btn.click()
                    self.fire(t._coag_timer)
                    bar.chamber_switch.setChecked(True)
                    bar.start_assess_btn.click()
                    self.fire(t._extraction_timer)
                    self.fire(t._assess_timer)
                now.return_value = parse_timestamp(val["finished_session_at"])
                bar.save_btn.click()
                self.fire(t.treatment_service._timer)
                self.assertEqual(warning.call_count, i)
                self.assertEqual(t._validation_data, expected)
                self.assertEqual(window.history._records[-1], expected)
                self.assertEqual(window.dashboard._data[-1], expected)
        self.assertEqual(STAGES, originals)


if __name__ == "__main__":
    unittest.main()
