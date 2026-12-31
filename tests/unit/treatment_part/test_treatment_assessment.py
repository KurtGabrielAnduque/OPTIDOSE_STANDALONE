"""Combined Treatment assessment response, updated for Part 3. Run from the OptiDose project root.

python -m unittest discover -s tests/unit/treatment_part -p "test_treatment_assessment.py" -v
"""

import json
import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QGridLayout, QLabel

from app.mock_data.treatment_data import (
    final_data_for_prediction_page,
    mock_assessment_readings,
    validation_result_data,
)
from app.mock_services.mock_treatment_service import build_result_payload
from app.ui.pages.history.components.history_detail_modal import HistoryDetailModal
from app.ui.pages.treatment.treatment_page import TreatmentPage
from app.utils.dashboard_computations import calculate_dashboard_metrics

CLOCK = "app.utils.datetime_utils._now_utc"
NOW = datetime(2026, 12, 31, 9, 0, tzinfo=UTC)
TILE_KEYS = {"ph", "conductivity", "temperature"}


class TreatmentAssessmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.clock = self.enterContext(patch(CLOCK, return_value=NOW))
        self.page = TreatmentPage()
        self.addCleanup(self.dispose, self.page)
        self.bar = self.page.action_bar
        self.service = self.page.treatment_service
        self.sample = deepcopy(final_data_for_prediction_page[0])
        self.page.load_validation_data(self.sample)

    def dispose(self, widget):
        widget.close()
        widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    @property
    def trials(self):
        return self.page._validation_data["validation"]["validation_trials"]

    def fire(self, timer):
        self.assertTrue(timer.isActive())
        timer.stop()
        timer.timeout.emit()

    def settle(self):
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_coag_btn.click()
        self.fire(self.page._coag_timer)
        self.assertEqual(self.bar.current_stage, "coagulation_complete")

    def begin(self):
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_assess_btn.click()

    def finish(self):
        self.fire(self.page._extraction_timer)
        self.fire(self.page._assess_timer)

    def test_saved_examples_do_not_invent_treated_alkalinity(self):
        for record in validation_result_data:
            self.assertIsNotNone(record["raw_water_quality"]["alkalinity"])
            for trial in record["validation"]["validation_trials"]:
                result = trial["resulting_water_quality"]
                self.assertEqual(set(result), TILE_KEYS | {"turbidity", "alkalinity"})
                self.assertIsNone(result["alkalinity"])
                self.assertIsNone(json.loads(json.dumps(result, allow_nan=False))["alkalinity"])

    def test_finished_examples_do_not_drive_live_sensor_values(self):
        example = validation_result_data[0]["validation"]["validation_trials"][0]
        with patch.dict(example["resulting_water_quality"], ph=12.0, turbidity=0.1):
            self.settle()
            self.begin()
            self.finish()
        quality = self.trials[0]["resulting_water_quality"]
        self.assertEqual((quality["ph"], quality["turbidity"]), (6.0, 15.2))
        self.assertEqual(self.trials[0]["status"], "failed")

    def test_start_requires_settling_and_a_new_collection_jar_confirmation(self):
        with patch.object(self.service, "complete_assessment") as read:
            self.bar.chamber_switch.setChecked(True)
            self.page._handle_start_assessment()
            self.bar.start_coag_btn.click()
            self.page._handle_start_assessment()
            self.fire(self.page._coag_timer)
            self.assertFalse(self.bar.is_sample_secured())
            self.bar.start_assess_btn.click()
            read.assert_not_called()
        self.assertEqual(self.bar.toggle_lbl.objectName(), "ChamberLabelWarning")
        self.assertFalse(self.page._extraction_timer.isActive())
        self.assertFalse(self.trials)

    def test_only_one_complete_response_after_both_progress_stages(self):
        with patch.object(
            self.service, "complete_assessment", wraps=self.service.complete_assessment
        ) as complete:
            self.settle()
            self.begin()
            self.assertEqual(self.bar.current_stage, "extracting")
            self.assertFalse(self.trials)
            self.assertIsNone(self.page._latest_trial)
            complete.assert_not_called()
            self.fire(self.page._extraction_timer)
            self.assertEqual(self.bar.current_stage, "analyzing")
            self.assertFalse(self.trials)
            self.assertIsNone(self.page._latest_trial)
            complete.assert_not_called()
            self.fire(self.page._assess_timer)
            complete.assert_called_once_with(
                1,
                chemical=self.sample["recommendation"]["predicted_treatment"],
                dosage=28.0,
                volume=14.0,
            )
        self.assertEqual(len(self.trials), 1)
        self.assertEqual(self.bar.current_stage, "results")
        self.assertEqual(
            self.trials[0]["resulting_water_quality"],
            {
                "ph": 6.0,
                "conductivity": 100.0,
                "temperature": 25.0,
                "turbidity": 15.2,
                "alkalinity": None,
            },
        )

    def test_all_four_values_come_from_the_same_final_response(self):
        self.settle()
        self.begin()
        self.fire(self.page._extraction_timer)
        response = {"ph": 7.1, "conductivity": 123.0, "temperature": 26.0, "turbidity": 4.7}
        with patch.dict(mock_assessment_readings[0], response, clear=True):
            self.fire(self.page._assess_timer)
        self.assertEqual(
            self.trials[0]["resulting_water_quality"], {**response, "alkalinity": None}
        )
        self.assertEqual(self.trials[0]["status"], "passed")
        self.assertEqual(self.page.stage_view.final_turb_lbl.text(), "4.70")
        self.assertEqual(self.page.stage_view._post_tiles["ph"].text(), "7.10")

    def test_response_cannot_override_trial_identity_dose_or_status(self):
        self.settle()
        self.begin()
        with patch.dict(
            mock_assessment_readings[0],
            status="passed",
            applied_dosage=99,
            trial_no=77,
            mock_source_trial=6,
            treatment_jar={"ph": 8},
            clarified_jar={"turbidity": 0},
        ):
            self.finish()
        trial = self.trials[0]
        self.assertEqual((trial["trial_no"], trial["mock_source_trial"]), (1, 1))
        self.assertEqual((trial["applied_dosage"], trial["status"]), (28, "failed"))
        self.assertEqual(
            trial["resulting_water_quality"], {**mock_assessment_readings[0], "alkalinity": None}
        )

    def test_invalid_combined_result_is_rejected_at_completion_and_same_trial_can_retry(self):
        self.settle()
        for field, value in (
            ("ph", None),
            ("ph", -1),
            ("ph", 15),
            ("ph", False),
            ("ph", "bad"),
            ("conductivity", -1),
            ("conductivity", float("inf")),
            ("temperature", float("nan")),
            ("temperature", 10**500),
            ("turbidity", None),
            ("turbidity", -1),
            ("alkalinity", 40),
        ):
            with (
                self.subTest(field=field, value=value),
                patch.dict(mock_assessment_readings[0], {field: value}),
            ):
                self.begin()
                self.assertTrue(self.page._extraction_timer.isActive())
                self.finish()
                self.assertEqual(self.bar.current_stage, "coagulation_complete")
                self.assertFalse(self.bar.is_sample_secured())
                self.assertIsNone(self.page._latest_trial)
                self.assertFalse(self.trials)
                self.assertFalse(self.service._timer.isActive())
        self.begin()
        self.finish()
        self.assertEqual([t["trial_no"] for t in self.trials], [1])
        self.clock.assert_called_once_with()

    def test_no_missing_field_can_be_filled_from_raw_water(self):
        self.settle()
        for field in ("ph", "conductivity", "temperature", "turbidity"):
            with self.subTest(field=field), patch.dict(mock_assessment_readings[0]) as packet:
                del packet[field]
                self.begin()
                self.finish()
                self.assertIn(field, self.bar.toggle_lbl.text())
                self.assertEqual(self.trials, [])
                self.assertIsNone(self.page._latest_trial)

    def test_retry_uses_only_the_new_response(self):
        self.settle()
        self.begin()
        with patch.dict(mock_assessment_readings[0], ph=9.0, turbidity=None):
            self.finish()
        self.assertEqual(self.bar.current_stage, "coagulation_complete")
        self.assertIsNone(self.page._latest_trial)
        self.assertEqual(self.trials, [])
        self.begin()
        with patch.dict(mock_assessment_readings[0], ph=6.8, turbidity=4.0):
            self.finish()
        self.assertEqual(self.trials[0]["resulting_water_quality"]["ph"], 6.8)
        self.assertEqual(self.trials[0]["trial_no"], 1)

    def test_unsolicited_or_duplicate_callbacks_never_create_a_preview_or_trial(self):
        self.page._on_assessment_complete()
        self.assertIsNone(self.page._latest_trial)
        self.settle()
        self.page._on_extraction_complete()
        self.page._on_assessment_complete()
        self.assertFalse(self.page._assess_timer.isActive())
        self.begin()
        timer_id = self.page._extraction_timer.timerId()
        self.page._handle_start_assessment()
        self.page._on_assessment_complete()
        self.assertEqual(self.page._extraction_timer.timerId(), timer_id)
        self.assertFalse(self.trials)
        self.finish()
        self.page._on_coagulation_complete()
        self.page._on_extraction_complete()
        self.page._on_assessment_complete()
        self.assertEqual(len(self.trials), 1)
        self.assertEqual(self.bar.current_stage, "results")

    def test_cannot_save_or_change_dose_mid_assessment(self):
        self.settle()
        self.begin()
        for timer in (self.page._extraction_timer, self.page._assess_timer):
            self.page._handle_save_results()
            self.page._on_dosage_adjusted(99.0, 49.5)
            self.assertFalse(self.service._timer.isActive())
            self.assertFalse(self.trials)
            self.fire(timer)
        self.assertEqual(self.trials[0]["applied_dosage"], 28.0)
        self.assertIsNone(self.page._validation_data["validation"]["finished_session_at"])

    def test_inflight_assessment_finishes_before_explicit_switch_and_late_callback(self):
        self.settle()
        self.begin()
        self.fire(self.page._extraction_timer)
        other = deepcopy(final_data_for_prediction_page[1])
        with self.assertRaisesRegex(ValueError, "running"):
            self.page.load_validation_data(other)
        self.assertTrue(self.page._assess_timer.isActive())
        self.fire(self.page._assess_timer)
        self.assertEqual(len(self.trials), 1)
        self.page.load_validation_data(other, resolve_conflict=lambda *_: "discard")
        self.assertFalse(self.page._assess_timer.isActive())
        with patch.object(self.service, "complete_assessment") as complete:
            self.page._on_assessment_complete()
            complete.assert_not_called()
        self.assertIsNone(self.page._latest_trial)
        self.assertEqual(self.trials, [])
        self.assertEqual(self.bar.current_stage, "idle")

    def test_retest_reads_fresh_values_and_keeps_the_first_trial_unchanged(self):
        self.settle()
        self.begin()
        self.finish()
        first = deepcopy(self.trials[0])
        self.page._on_dosage_adjusted(30.0, 15.0)
        self.settle()
        self.begin()
        self.finish()
        self.assertEqual(self.trials[0], first)
        second = self.trials[1]
        self.assertEqual((second["trial_no"], second["mock_source_trial"]), (2, 2))
        self.assertEqual(second["applied_dosage"], 30.0)
        self.assertEqual(second["resulting_water_quality"]["ph"], 5.9)
        self.assertEqual(second["resulting_water_quality"]["turbidity"], 1.2)
        self.assertIsNone(second["resulting_water_quality"]["alkalinity"])

    def test_only_unrounded_turbidity_controls_the_target(self):
        for ntu, expected in ((5.0, "passed"), (5.001, "failed")):
            with self.subTest(ntu=ntu):
                self.page.load_validation_data(
                    dict(self.sample, analysis_request_id=str(ntu)),
                    resolve_conflict=lambda *_: "discard",
                )
                self.settle()
                self.begin()
                with patch.dict(mock_assessment_readings[0], ph=5.9, turbidity=ntu):
                    self.finish()
                self.assertEqual(self.trials[0]["status"], expected)
                self.assertEqual(self.trials[0]["resulting_water_quality"]["turbidity"], ntu)

    def test_post_treatment_ui_shows_three_tiles_and_raw_alkalinity_is_preserved(self):
        self.settle()
        self.begin()
        self.finish()
        view = self.page.stage_view
        self.assertEqual(set(view._post_tiles), TILE_KEYS)
        self.assertEqual(view._post_tiles["ph"].text(), "6.00")
        self.assertEqual(view.final_turb_lbl.text(), "15.20")
        self.assertEqual(self.page.summary_bar._raw_value_labels["alkalinity"].text(), "40.00 mg/L")
        self.assertFalse(any("alkalinity" in x.text().lower() for x in view.findChildren(QLabel)))

    def test_advanced_raw_alkalinity_stays_manual_when_treated_alkalinity_is_null(self):
        self.page.load_validation_data(deepcopy(final_data_for_prediction_page[1]))
        self.settle()
        self.begin()
        self.finish()
        saved = build_result_payload(self.page._validation_data, above_target_confirmed=True)
        self.assertEqual(saved["alkalinity_source"], "manual")
        self.assertEqual(saved["raw_water_quality"]["alkalinity"], 52.0)
        self.assertIsNone(
            saved["validation"]["validation_trials"][0]["resulting_water_quality"]["alkalinity"]
        )
        self.assertEqual(saved["validation"]["overall_status"], "not_validated")

    def test_save_rechecks_the_full_response_and_rejects_invented_alkalinity(self):
        self.settle()
        self.begin()
        self.finish()
        for key, value in (
            ("temperature", None),
            ("ph", "bad"),
            ("conductivity", -1),
            ("alkalinity", 40),
        ):
            with self.subTest(key=key):
                data = deepcopy(self.page._validation_data)
                data["validation"]["validation_trials"][0]["resulting_water_quality"][key] = value
                with self.assertRaises(ValueError):
                    build_result_payload(data, above_target_confirmed=True)
        self.clock.assert_called_once_with()

    def test_history_dash_and_dashboard_raw_average_after_a_real_mock_save(self):
        self.settle()
        self.begin()
        with patch.dict(mock_assessment_readings[0], turbidity=4.0):
            self.finish()
        self.bar.save_btn.click()
        self.fire(self.service._timer)
        record = self.service.list_records()[0]
        self.assertEqual(record["alkalinity_source"], "estimated")
        self.assertEqual(record["validation"]["overall_status"], "validated")
        modal = HistoryDetailModal(record)
        self.addCleanup(self.dispose, modal)
        row = next(label for label in modal.findChildren(QLabel) if label.text() == "Alkalinity")
        grid = row.parentWidget().layout()
        self.assertIsInstance(grid, QGridLayout)
        index, _, _, _ = grid.getItemPosition(grid.indexOf(row))
        self.assertEqual(grid.itemAtPosition(index, 1).widget().text(), "40.00")
        self.assertEqual(grid.itemAtPosition(index, 2).widget().text(), "—")
        operations = calculate_dashboard_metrics([record])["operations"]
        raw = next(r for r in operations["rawWaterConditions"] if r["key"] == "alkalinity")
        self.assertEqual(raw["average"], 40.0)
        self.assertEqual(operations["kpis"]["averageTreatedTurbidity"], 4.0)


if __name__ == "__main__":
    unittest.main()
