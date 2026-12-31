"""Part 2. Session timing on the actual OptiDose Treatment page.

Run from the project root with
python -m unittest discover -s tests/unit/treatment_part -p "test_treatment_page.py" -v
"""

import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from app.mock_data.treatment_data import final_data_for_prediction_page, initial_validation_data
from app.ui.pages.treatment.treatment_page import TreatmentPage
from app.utils.datetime_utils import format_datetime

START = datetime(2026, 12, 31, 15, 58, 0, 123456, tzinfo=UTC)
START_TEXT = "2026-12-31T15:58:00.123456Z"


class TreatmentPageTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        clock = patch("app.utils.datetime_utils._now_utc", return_value=START)
        self.now = clock.start()
        self.addCleanup(clock.stop)
        self.page = TreatmentPage()
        self.addCleanup(self.dispose)
        self.bar = self.page.action_bar
        self.sample = deepcopy(final_data_for_prediction_page[0])
        self.sample["analysis_request_id"] = "analysis-1"
        self.page.resize(1024, 600)
        self.page.show()
        self.app.processEvents()

    def dispose(self):
        self.page.close()
        self.page.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    @property
    def validation(self):
        return self.page._validation_data["validation"]

    def load(self):
        self.page.load_validation_data(self.sample)

    def start(self):
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_coag_btn.click()
        self.assertTrue(self.page._coag_timer.isActive())

    def fire(self, timer):
        # Use the real connected slot without waiting for the simulation delay.
        self.assertTrue(timer.isActive())
        timer.stop()
        timer.timeout.emit()

    def assess(self):
        self.fire(self.page._coag_timer)
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_assess_btn.click()
        self.fire(self.page._extraction_timer)
        self.fire(self.page._assess_timer)

    def test_empty_page_cannot_start(self):
        self.bar.chamber_switch.setChecked(True)
        self.page._handle_start_coagulation()
        self.assertIsNone(self.page._validation_data)
        self.assertFalse(self.page._coag_timer.isActive())
        self.now.assert_not_called()

    def test_prediction_load_prepares_both_fields_without_reading_the_clock(self):
        self.load()
        self.assertIsNone(self.validation["session_started_at"])
        self.assertIsNone(self.validation["finished_session_at"])
        self.assertNotIn("validated_at", self.validation)
        self.assertEqual(self.page._validation_data["analyzed_at"], self.sample["analyzed_at"])
        self.assertEqual(self.page._trial_no, 1)
        self.now.assert_not_called()

    def test_nested_configuration_and_original_input_are_preserved(self):
        incoming = deepcopy(initial_validation_data[0])
        before = deepcopy(incoming)
        self.page.load_validation_data(incoming)
        self.start()
        self.assertEqual(incoming, before)
        self.assertEqual(self.page._validation_data["analyzed_at"], before["analyzed_at"])
        self.assertEqual(
            self.validation["treatment_procedure_configuration"],
            before["validation"]["treatment_procedure_configuration"],
        )
        self.assertEqual(self.validation["session_started_at"], START_TEXT)

    def test_unsecured_start_warns_without_recording_time(self):
        self.load()
        self.bar.start_coag_btn.click()
        self.assertEqual(self.bar.toggle_lbl.objectName(), "ChamberLabelWarning")
        self.assertIsNone(self.validation["session_started_at"])
        self.assertIsNone(self.validation["finished_session_at"])
        self.assertFalse(self.page._coag_timer.isActive())
        self.now.assert_not_called()

    def test_first_accepted_start_uses_click_time_in_utc_with_microseconds(self):
        self.now.return_value = START - timedelta(minutes=5)
        self.load()
        self.bar.start_coag_btn.click()
        self.now.return_value = START
        self.start()
        self.assertEqual(self.validation["session_started_at"], START_TEXT)
        self.assertEqual(
            format_datetime(self.validation["session_started_at"]), "2026-12-31 23:58:00"
        )
        self.assertIsNone(self.validation["finished_session_at"])
        self.assertEqual(self.page.trial_pill.text(), "TRIAL 1")
        self.assertNotIn("validation", self.sample)
        self.now.assert_called_once_with()

    def test_duplicate_start_does_not_restart_the_timer_or_increment_trial(self):
        self.load()
        self.start()
        timer_id = self.page._coag_timer.timerId()
        self.now.return_value = START + timedelta(seconds=1)
        self.page._handle_start_coagulation()
        self.assertEqual(self.page._coag_timer.timerId(), timer_id)
        self.assertEqual(self.page._trial_no, 1)
        self.assertEqual(self.validation["session_started_at"], START_TEXT)
        self.now.assert_called_once_with()

    def test_assessment_and_adjustments_leave_the_session_open(self):
        self.load()
        self.start()
        self.assess()
        self.assertEqual(self.page._latest_trial["status"], "failed")
        self.assertIsNone(self.validation["finished_session_at"])
        self.page._on_dosage_adjusted(30.0, 15.0)
        self.page._on_dosage_adjusted(32.0, 16.0)
        self.assertEqual(self.page._trial_no, 1)
        self.assertIsNone(self.page._latest_trial)
        self.assertEqual(self.validation["session_started_at"], START_TEXT)
        self.assertIsNone(self.validation["finished_session_at"])
        self.now.assert_called_once_with()

    def test_unconfirmed_retest_does_not_consume_the_next_trial_number(self):
        self.load()
        self.start()
        self.assess()
        self.page._on_dosage_adjusted(30.0, 15.0)
        self.bar.start_coag_btn.click()
        self.assertTrue(self.page._retest_pending)
        self.assertEqual(self.page._trial_no, 1)
        self.assertFalse(self.page._coag_timer.isActive())
        self.start()
        self.assertEqual(self.page._trial_no, 2)
        self.assertFalse(self.page._retest_pending)
        self.assertEqual(self.validation["session_started_at"], START_TEXT)
        self.now.assert_called_once_with()

    def test_three_trials_crossing_manila_midnight_keep_one_start(self):
        self.load()
        for trial in (1, 2, 3):
            if trial > 1:
                self.page._on_dosage_adjusted(30.0, 15.0)
            self.now.return_value = START + timedelta(minutes=25 * (trial - 1))
            self.start()
            self.assess()
            self.assertEqual(self.page._latest_trial["trial_no"], trial)
            self.assertEqual(self.validation["session_started_at"], START_TEXT)
            self.assertIsNone(self.validation["finished_session_at"])
        self.assertEqual(self.page._latest_trial["status"], "passed")
        self.now.assert_called_once_with()

    def test_returning_to_the_page_and_replaying_the_same_request_preserves_progress(self):
        self.load()
        self.start()
        self.page.hide()
        self.page.show()
        self.page.load_validation_data(deepcopy(self.sample))
        self.assertTrue(self.page._coag_timer.isActive())
        self.assertEqual(self.validation["session_started_at"], START_TEXT)
        self.assess()
        self.page._on_dosage_adjusted(30.0, 15.0)
        self.load()
        self.assertTrue(self.page._retest_pending)
        self.assertEqual(self.page._current_dosage, 30.0)
        self.assertEqual(self.validation["session_started_at"], START_TEXT)
        self.now.assert_called_once_with()

    def test_running_coagulation_is_protected_and_confirmed_switch_gets_its_own_start(self):
        self.load()
        self.start()
        old = self.validation
        old_timer = self.page._coag_timer.timerId()
        self.now.return_value = START + timedelta(hours=1)
        other = dict(self.sample, sample_ref_number="SMPL-0002", analysis_request_id="analysis-2")
        with self.assertRaisesRegex(ValueError, "running"):
            self.page.load_validation_data(other)
        self.assertIs(self.validation, old)
        self.assertEqual(self.page._coag_timer.timerId(), old_timer)
        self.fire(self.page._coag_timer)
        self.page.load_validation_data(other, resolve_conflict=lambda *_: "discard")
        self.assertFalse(self.page._coag_timer.isActive())
        self.assertIsNone(self.validation["session_started_at"])
        self.assertIsNone(self.validation["finished_session_at"])
        self.assertEqual(self.page._trial_no, 1)
        self.assertFalse(self.bar.is_sample_secured())
        self.start()
        self.assertEqual(self.validation["session_started_at"], "2026-12-31T16:58:00.123456Z")
        self.assertEqual(old["session_started_at"], START_TEXT)
        self.assertEqual(self.now.call_count, 2)

    def test_rejected_pacl_handoff_does_not_reset_active_session(self):
        self.load()
        self.start()
        invalid = deepcopy(self.sample)
        invalid["recommendation"]["predicted_treatment"] = "PACL"
        with self.assertRaises(ValueError):
            self.page.load_validation_data(invalid)
        self.assertEqual(self.validation["session_started_at"], START_TEXT)
        self.assertTrue(self.page._coag_timer.isActive())
        self.now.assert_called_once_with()

    def test_existing_record_cannot_be_reinitialized_as_a_fresh_prediction(self):
        self.load()
        self.start()
        for fields in (
            {"session_started_at": START_TEXT},
            {"finished_session_at": "2026-12-31T16:32:00Z"},
            {"validation_trials": [{"trial_no": 1}]},
        ):
            with self.subTest(fields=fields):
                incoming = dict(self.sample, analysis_request_id="old", validation=fields)
                with self.assertRaises(ValueError):
                    self.page.load_validation_data(incoming)
                self.assertEqual(self.validation["session_started_at"], START_TEXT)
                self.assertTrue(self.page._coag_timer.isActive())
        self.now.assert_called_once_with()

    def test_finalized_session_cannot_be_started_again_as_a_retest(self):
        self.load()
        self.start()
        self.assess()
        # The later save workflow supplies this field after the operator finishes.
        self.validation["finished_session_at"] = "2026-12-31T16:32:00Z"
        self.page._on_dosage_adjusted(30.0, 15.0)
        self.bar.chamber_switch.setChecked(True)
        self.page._handle_start_coagulation()
        self.assertFalse(self.page._coag_timer.isActive())
        self.assertEqual(self.page._trial_no, 1)
        self.assertEqual(self.validation["session_started_at"], START_TEXT)
        self.assertEqual(self.validation["finished_session_at"], "2026-12-31T16:32:00Z")
        self.now.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
