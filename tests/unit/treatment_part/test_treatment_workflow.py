"""OptiDose Treatment Part 3. Run from the project root with
python -m unittest discover -s tests/unit/treatment_part -p "test_treatment_workflow.py" -v
"""

import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from app.mock_data.dosage_data import ALUM
from app.mock_data.treatment_data import final_data_for_prediction_page, mock_assessment_readings
from app.ui.pages.treatment.treatment_page import TreatmentPage

SERVICE = "app.mock_services.mock_treatment_service"
PAGE = "app.ui.pages.treatment.treatment_page"
START = datetime(2026, 12, 31, 10, tzinfo=UTC)
BUTTONS = QMessageBox.StandardButton


class TreatmentWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.clock = self.enterContext(
            patch("app.utils.datetime_utils._now_utc", return_value=START)
        )
        self.warning = self.enterContext(
            patch.object(QMessageBox, "warning", return_value=BUTTONS.Cancel)
        )
        self.page = TreatmentPage()
        self.addCleanup(self.dispose)
        self.bar = self.page.action_bar
        self.view = self.page.stage_view
        self.service = self.page.treatment_service
        self.saved = []
        self.page.validation_session_saved.connect(self.saved.append)
        self.sample = deepcopy(final_data_for_prediction_page[0])
        self.page.load_validation_data(self.sample)

    def dispose(self):
        self.page.close()
        self.page.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    @property
    def validation(self):
        return self.page._validation_data["validation"]

    def fire(self, timer):
        self.assertTrue(timer.isActive())
        timer.stop()
        timer.timeout.emit()

    def start(self):
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_coag_btn.click()

    def begin_assessment(self):
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_assess_btn.click()

    def run_trial(self):
        self.start()
        self.fire(self.page._coag_timer)
        self.begin_assessment()
        self.fire(self.page._extraction_timer)
        self.fire(self.page._assess_timer)

    def assert_stage(self, stage, widget):
        self.assertEqual(self.bar.current_stage, stage)
        self.assertIs(self.view.currentWidget(), widget)

    def complete(self, number):
        return self.service.complete_assessment(number, chemical=ALUM, dosage=32, volume=16)

    def test_each_simulated_device_reply_contains_only_four_flat_fields(self):
        for response in mock_assessment_readings:
            self.assertEqual(set(response), {"turbidity", "ph", "conductivity", "temperature"})
            self.assertTrue(all(type(v) in (float, int) for v in response.values()))

    def test_service_returns_independent_checked_trials_without_saving(self):
        before = deepcopy(mock_assessment_readings)
        first = self.complete(1)
        first["resulting_water_quality"]["ph"] = 12.0
        again = self.complete(1)
        self.assertEqual(mock_assessment_readings, before)
        self.assertEqual(again["resulting_water_quality"], {**before[0], "alkalinity": None})
        self.assertEqual(again["status"], "failed")
        self.assertNotIn("id", again)
        self.assertEqual(self.service.list_records(), [])
        self.assertEqual(self.validation["validation_trials"], [])
        self.clock.assert_not_called()

    def test_bad_sequence_numbers_and_empty_simulator_are_rejected(self):
        for bad in (True, 0, -1, None, "2", 2.0):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.complete(bad)
        with patch(SERVICE + ".mock_assessment_readings", ()), self.assertRaises(ValueError):
            self.complete(1)

    def test_reusing_the_last_response_preserves_the_actual_trial_and_adjustment(self):
        trial = self.complete(4)
        self.assertEqual((trial["trial_no"], trial["mock_source_trial"]), (4, 2))
        self.assertEqual((trial["applied_dosage"], trial["applied_volume"]), (32, 16))
        self.assertEqual(trial["resulting_water_quality"]["turbidity"], 1.2)
        self.assertEqual(trial["status"], "passed")

    def test_center_card_and_controls_agree_through_save(self):
        self.assert_stage("idle", self.view._page_idle)
        self.start()
        self.assert_stage("treating", self.view._page_treating)
        self.fire(self.page._coag_timer)
        self.assert_stage("coagulation_complete", self.view._page_coag_done)
        self.begin_assessment()
        self.assert_stage("extracting", self.view._page_extracting)
        self.fire(self.page._extraction_timer)
        self.assert_stage("analyzing", self.view._page_analyzing)
        with patch.dict(mock_assessment_readings[0], turbidity=5.0):
            self.fire(self.page._assess_timer)
        self.assert_stage("results", self.view._page_results)
        self.bar.save_btn.click()
        self.assert_stage("saving", self.view._page_results)
        self.fire(self.service._timer)
        self.assert_stage("finished", self.view._page_results)
        self.assertEqual(self.view.final_turb_lbl.text(), "5.00")
        self.assertEqual(len(self.saved), 1)
        self.warning.assert_not_called()

    def test_only_the_final_timeout_can_complete_the_trial_once(self):
        with patch.object(
            self.service, "complete_assessment", wraps=self.service.complete_assessment
        ) as finish:
            self.start()
            self.page._on_assessment_complete()
            self.fire(self.page._coag_timer)
            self.begin_assessment()
            self.page._handle_start_assessment()
            self.page._on_assessment_complete()
            finish.assert_not_called()
            self.fire(self.page._extraction_timer)
            self.page._on_extraction_complete()
            self.fire(self.page._assess_timer)
            self.page._on_assessment_complete()
            finish.assert_called_once()
        self.assertEqual(len(self.validation["validation_trials"]), 1)

    def test_unusable_response_never_falls_back_to_raw_or_previous_format(self):
        self.start()
        self.fire(self.page._coag_timer)
        old = {
            "treatment_jar": {"ph": 6, "temperature": 25, "conductivity": 100},
            "clarified_jar": {"turbidity": 1.0},
        }
        for response in (None, [], {}, "bad", old, {"turbidity": 1.0}):
            with (
                self.subTest(response=response),
                patch(SERVICE + ".mock_assessment_readings", (response,)),
            ):
                self.begin_assessment()
                self.fire(self.page._extraction_timer)
                self.fire(self.page._assess_timer)
                self.assert_stage("coagulation_complete", self.view._page_coag_done)
                self.assertEqual(self.validation["validation_trials"], [])
                self.assertFalse(self.bar.is_sample_secured())
                self.page._handle_save_results()
                self.assertFalse(self.service._timer.isActive())
        self.assertEqual(self.saved, [])

    def test_adjustment_dialog_is_blocked_during_processing(self):
        with patch(PAGE + ".DosageAdjustmentModal") as modal:
            self.start()
            self.page._open_adjust_modal()
            self.fire(self.page._coag_timer)
            self.page._open_adjust_modal()
            self.begin_assessment()
            self.page._open_adjust_modal()
            self.fire(self.page._extraction_timer)
            self.page._open_adjust_modal()
            modal.assert_not_called()

    def test_duplicate_adjustments_require_one_fresh_confirmation_and_one_trial_number(self):
        self.run_trial()
        initial = self.validation["session_started_at"]
        self.page._on_dosage_adjusted(30, 15)
        self.bar.chamber_switch.setChecked(True)
        self.page._on_dosage_adjusted(34, 17)
        self.assert_stage("retest_idle", self.view._page_idle)
        self.assertFalse(self.bar.is_sample_secured())
        self.bar.start_coag_btn.click()
        self.assertEqual(self.page._trial_no, 1)
        self.assertFalse(self.page._coag_timer.isActive())
        self.run_trial()
        trials = self.validation["validation_trials"]
        self.assertEqual([(t["trial_no"], t["applied_dosage"]) for t in trials], [(1, 28), (2, 34)])
        self.assertEqual(self.validation["session_started_at"], initial)
        self.clock.assert_called_once_with()

    def test_failed_second_response_preserves_first_trial_and_retries_same_trial(self):
        self.run_trial()
        first = deepcopy(self.validation["validation_trials"][0])
        self.page._on_dosage_adjusted(31, 15.5)
        with patch.dict(mock_assessment_readings[1], conductivity=None):
            self.run_trial()
        self.assert_stage("coagulation_complete", self.view._page_coag_done)
        self.assertEqual(self.validation["validation_trials"], [first])
        self.assertIsNone(self.page._latest_trial)
        self.page._handle_save_results()
        self.assertFalse(self.service._timer.isActive())
        self.begin_assessment()
        self.fire(self.page._extraction_timer)
        self.fire(self.page._assess_timer)
        one, two = self.validation["validation_trials"]
        self.assertEqual(one, first)
        self.assertEqual((two["trial_no"], two["applied_dosage"]), (2, 31))
        self.assertEqual(two["status"], "passed")
        self.clock.assert_called_once_with()

    def test_above_target_cancel_then_confirm_saves_without_another_read(self):
        with patch.object(
            self.service, "complete_assessment", wraps=self.service.complete_assessment
        ) as read:
            self.run_trial()
            self.bar.save_btn.click()
            self.assert_stage("results", self.view._page_results)
            self.assertIsNone(self.validation["finished_session_at"])
            self.assertFalse(self.service._timer.isActive())
            self.clock.return_value = START + timedelta(minutes=4)
            self.warning.return_value = BUTTONS.Save
            self.bar.save_btn.click()
            self.fire(self.service._timer)
            read.assert_called_once()
        self.assertEqual(len(self.saved), 1)
        self.assertEqual(self.validation["overall_status"], "not_validated")
        self.assertTrue(self.validation["above_target_confirmed"])
        self.assertIsNone(self.validation["final_validated_dosage"])
        self.assertIsNotNone(self.validation["finished_session_at"])

    def test_duplicate_and_unsolicited_save_signals_do_not_publish_or_replace_a_session(self):
        self.service.session_saved.emit({})
        self.service.save_failed.emit("out of order")
        self.assert_stage("idle", self.view._page_idle)
        self.warning.assert_not_called()
        with patch.dict(mock_assessment_readings[0], turbidity=3.0):
            self.run_trial()
        self.bar.save_btn.click()
        self.fire(self.service._timer)
        original = deepcopy(self.saved[0])
        self.service.session_saved.emit(deepcopy(original))
        self.service.save_failed.emit("late")
        self.assertEqual(self.saved, [original])
        self.assertEqual(self.service.list_records(), [original])
        self.assert_stage("finished", self.view._page_results)
        self.warning.assert_not_called()
        self.page.load_validation_data(final_data_for_prediction_page[1])
        self.service.session_saved.emit(original)
        self.assert_stage("idle", self.view._page_idle)
        self.assertEqual(self.validation["validation_trials"], [])
        self.assertEqual(self.saved, [original])


if __name__ == "__main__":
    unittest.main()
