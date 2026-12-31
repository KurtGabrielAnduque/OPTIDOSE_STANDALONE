"""Treatment Part 4. Run from the OptiDose root with
python -m unittest discover -s tests/unit/treatment_part -p "test_treatment_session_handoff.py" -v
"""

import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch

from PySide6.QtCore import QCoreApplication, QEvent, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from app.mock_data.dosage_data import (
    ALTERNATIVE,
    advanced_dosage_recommendation_payload,
    dosage_recommendation_payload,
)
from app.mock_data.settings_payload import create_settings_payload
from app.mock_data.treatment_data import final_data_for_prediction_page, mock_assessment_readings
from app.ui.main_window import MainWindow

START = datetime(2026, 12, 31, 8, tzinfo=UTC)
BUTTONS = QMessageBox.StandardButton


class TreatmentSessionHandoffTests(unittest.TestCase):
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
        self.w = MainWindow()
        self.clock.reset_mock()  # Count only activity after the other pages have initialized.
        self.addCleanup(self.dispose)
        self.t = self.w.treatment
        self.p = self.w.dosage_recommendation
        self.bar = self.t.action_bar
        self.service = self.t.treatment_service
        self.saved = []
        self.t.validation_session_saved.connect(self.saved.append)
        self.dialog = self.w._choose_treatment_session
        self.choose = self.enterContext(
            patch.object(self.w, "_choose_treatment_session", return_value="cancel")
        )
        self.first = deepcopy(dosage_recommendation_payload)
        self.second = deepcopy(advanced_dosage_recommendation_payload)

    def dispose(self):
        self.w.close()
        self.w.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    @property
    def val(self):
        return self.t._validation_data["validation"]

    def fire(self, timer):
        self.assertTrue(timer.isActive())
        timer.stop()
        timer.timeout.emit()

    def offer(self, data):
        self.w._navigate_to(self.p)
        self.p.show_prediction(data)
        if data["prediction_mode"] == "advance":
            self.p.prediction_panel.alt_btn.click()
        self.assertTrue(self.p.action_bar.validate_btn.isEnabled())
        self.p.action_bar.validate_btn.click()

    def start(self):
        self.offer(self.first)
        self.assertIs(self.w.pages.currentWidget(), self.t)
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_coag_btn.click()
        self.assertTrue(self.t._coag_timer.isActive())

    def assess(self, ntu=15.2):
        self.start()
        self.fire(self.t._coag_timer)
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_assess_btn.click()
        self.fire(self.t._extraction_timer)
        with patch.dict(mock_assessment_readings[0], turbidity=ntu):
            self.fire(self.t._assess_timer)
        self.assertEqual(self.bar.current_stage, "results")

    def test_unstarted_prediction_can_change_but_needs_fresh_confirmation(self):
        self.assertFalse(self.t.has_unfinished_session())
        self.offer(self.first)
        self.bar.chamber_switch.setChecked(True)
        self.assertFalse(self.t.has_unfinished_session())
        self.offer(self.second)
        self.choose.assert_not_called()
        self.assertIs(self.w.pages.currentWidget(), self.t)
        self.assertEqual(self.t._validation_data["selected_for_validation"], ALTERNATIVE)
        self.assertFalse(self.bar.is_sample_secured())
        self.assertFalse(self.t.has_unfinished_session())
        self.assertIsNone(self.val["session_started_at"])
        self.clock.assert_not_called()

    def test_same_request_keeps_the_running_timer_and_does_not_reinitialize(self):
        self.start()
        timer_id = self.t._coag_timer.timerId()
        original = self.t._validation_data
        self.offer(deepcopy(self.first))
        self.assertIs(self.w.pages.currentWidget(), self.t)
        self.assertIs(self.t._validation_data, original)
        self.assertEqual(self.t._coag_timer.timerId(), timer_id)
        self.assertTrue(self.t.has_unfinished_session())
        self.choose.assert_not_called()
        self.clock.assert_called_once_with()

    def test_busy_phases_reject_new_prediction_and_complete_the_original_trial(self):
        self.start()
        current = self.t._validation_data
        for stage, timer in (
            ("treating", self.t._coag_timer),
            ("extracting", self.t._extraction_timer),
            ("analyzing", self.t._assess_timer),
        ):
            with self.subTest(stage=stage):
                timer_id = timer.timerId()
                self.offer(self.second)
                self.assertIn("running", self.p.note.text())
                self.assertIs(self.w.pages.currentWidget(), self.p)
                self.assertIs(self.t._validation_data, current)
                self.assertEqual(self.bar.current_stage, stage)
                self.assertEqual(timer.timerId(), timer_id)
                self.fire(timer)
                if stage == "treating":
                    self.bar.chamber_switch.setChecked(True)
                    self.bar.start_assess_btn.click()
        self.choose.assert_not_called()
        self.assertEqual(len(self.val["validation_trials"]), 1)
        self.assertEqual(self.val["validation_trials"][0]["applied_dosage"], 28)
        self.assertEqual(self.t.sample_pill.text(), "SMPL-0001")

    def test_waiting_for_collection_jar_is_already_an_unfinished_session(self):
        self.start()
        self.fire(self.t._coag_timer)
        self.bar.chamber_switch.setChecked(True)
        self.choose.return_value = "resume"
        self.offer(self.second)
        self.choose.assert_called_once_with("SMPL-0001", "SMPL-0002", 0)
        self.assertIs(self.w.pages.currentWidget(), self.t)
        self.assertEqual(self.bar.current_stage, "coagulation_complete")
        self.assertTrue(self.bar.is_sample_secured())
        self.assertEqual(self.val["validation_trials"], [])
        self.assertIsNone(self.val["finished_session_at"])

    def test_cancel_leaves_both_pages_intact_and_the_new_prediction_available(self):
        self.assess()
        old = deepcopy(self.t._validation_data)
        history = deepcopy(self.w.history._records)
        self.offer(self.second)
        self.assertIs(self.w.pages.currentWidget(), self.p)
        self.assertEqual(self.p._current_data, self.second)
        self.assertEqual(self.t._validation_data, old)
        self.assertEqual(self.w.history._records, history)
        self.assertEqual(self.w.dashboard._data, history)
        self.assertEqual(self.saved, [])
        self.choose.return_value = "resume"
        self.p.action_bar.validate_btn.click()
        self.assertIs(self.w.pages.currentWidget(), self.t)
        self.assertEqual(self.t._validation_data, old)
        self.assertEqual(self.bar.current_stage, "results")
        self.assertEqual(self.t.stage_view.final_turb_lbl.text(), "15.20")
        self.assertEqual(self.p._visible_role, ALTERNATIVE)
        self.clock.assert_called_once_with()

    def test_resume_preserves_pending_retest_dose_and_settings_snapshot(self):
        self.assess()
        self.t._on_dosage_adjusted(36.0, 18.0)
        self.bar.chamber_switch.setChecked(True)
        old = deepcopy(self.t._validation_data)
        self.choose.return_value = "resume"
        self.offer(self.second)
        self.assertEqual(self.t._validation_data, old)
        self.assertTrue(self.t._retest_pending)
        self.assertTrue(self.bar.is_sample_secured())
        self.assertEqual((self.t._current_dosage, self.t._current_volume), (36, 18))
        self.assertEqual(self.t._trial_no, 1)
        self.bar.start_coag_btn.click()
        self.assertEqual(self.t._trial_no, 2)
        self.clock.assert_called_once_with()

    def test_explicit_discard_resets_the_workspace_without_fabricating_a_record(self):
        self.assess()
        old = self.t._validation_data
        before = deepcopy(old)
        records = self.service.list_records()
        self.choose.return_value = "discard"
        self.offer(self.second)
        self.choose.assert_called_once_with("SMPL-0001", "SMPL-0002", 1)
        self.assertEqual(old, before)
        self.assertEqual(self.saved, [])
        self.assertEqual(self.service.list_records(), records)
        self.assertEqual(self.w.history._records, records)
        self.assertEqual(self.w.dashboard._data, records)
        self.assertIs(self.w.pages.currentWidget(), self.t)
        self.assertEqual(self.bar.current_stage, "idle")
        self.assertFalse(self.bar.is_sample_secured())
        self.assertIsNone(self.t._latest_trial)
        self.assertEqual(self.t.trial_pill.text(), "TRIAL 1")
        self.assertEqual(self.t.sample_pill.text(), "SMPL-0002")
        self.assertEqual((self.t._current_dosage, self.t._current_volume), (32, 16))
        self.assertEqual(self.val["validation_trials"], [])
        self.assertIsNone(self.val["session_started_at"])
        self.assertIsNone(self.val["finished_session_at"])
        self.assertIsNone(self.val["final_validated_dosage"])
        self.assertFalse(self.t.has_unfinished_session())
        self.clock.assert_called_once_with()
        self.clock.return_value = START + timedelta(minutes=30)
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_coag_btn.click()
        self.assertEqual(self.val["session_started_at"], "2026-12-31T08:30:00Z")

    def test_same_display_reference_with_a_new_request_still_needs_a_decision(self):
        self.assess()
        same_label = dict(self.first, analysis_request_id="different-request")
        self.offer(same_label)
        self.choose.assert_called_once_with("SMPL-0001", "SMPL-0001", 1)
        self.assertEqual(
            self.t._validation_data["analysis_request_id"], self.first["analysis_request_id"]
        )

    def test_mismatched_reference_on_same_request_rejected_before_switch(self):
        self.assess()
        before = deepcopy(self.t._validation_data)
        self.offer(dict(self.first, sample_ref_number="SMPL-9898"))
        self.assertIs(self.w.pages.currentWidget(), self.p)
        self.assertIn("different sample", self.p.note.text())
        self.assertEqual(self.t._validation_data, before)
        self.choose.assert_not_called()

    def test_invalid_prediction_never_offers_discard_or_resets_progress(self):
        self.assess()
        old = deepcopy(self.t._validation_data)
        self.choose.return_value = "discard"
        for changes in (
            {"analysis_request_id": " "},
            {"analysis_request_id": None},
            {"sample_ref_number": ""},
            {"analyzed_at": "bad"},
            {"raw_water_quality": {}},
            {"raw_water_quality": dict(self.second["raw_water_quality"], ph=float("nan"))},
            {"validation": {"validation_trials": [{}]}},
            {"settings_id": 99},
        ):
            with self.subTest(changes=changes):
                incoming = dict(self.second, selected_for_validation=ALTERNATIVE, **changes)
                self.w._navigate_to(self.p)
                self.w._handle_validate_dosage(incoming)
                self.assertIs(self.w.pages.currentWidget(), self.p)
                self.assertTrue(self.p.note.property("error"))
                self.assertEqual(self.t._validation_data, old)
        self.choose.assert_not_called()

    def test_direct_calls_and_unknown_choices_cannot_drop_trials(self):
        self.assess()
        original = self.t._validation_data
        other = final_data_for_prediction_page[1]
        with self.assertRaisesRegex(ValueError, "operator decision"):
            self.t.load_validation_data(other)
        for choice in (None, False, "cancel", "other"):
            with self.subTest(choice=choice):
                self.assertFalse(
                    self.t.load_validation_data(other, resolve_conflict=Mock(return_value=choice))
                )
                self.assertIs(self.t._validation_data, original)
                self.assertEqual(len(self.val["validation_trials"]), 1)

    def test_switch_decision_blocks_reentry_and_releases_guard_if_interrupted(self):
        self.assess()
        original = deepcopy(self.t._validation_data)
        other = final_data_for_prediction_page[1]

        def nested(*args):
            with self.assertRaisesRegex(ValueError, "choice"):
                self.t.load_validation_data(other, resolve_conflict=Mock(return_value="discard"))
            self.t._on_dosage_adjusted(40, 20)
            self.t._handle_save_results()
            raise ValueError("Interrupted decision")

        with self.assertRaisesRegex(ValueError, "Interrupted"):
            self.t.load_validation_data(other, resolve_conflict=nested)
        self.warning.assert_not_called()
        self.assertEqual(self.t._validation_data, original)
        self.assertFalse(self.t._is_locked())
        self.assertTrue(
            self.t.load_validation_data(other, resolve_conflict=Mock(return_value="resume"))
        )

    def test_settings_changed_in_dialog_prevent_a_stale_replacement(self):
        self.assess()
        old = deepcopy(self.t._validation_data)
        settings = self.w.settings.settings_service
        data = deepcopy(create_settings_payload)
        data["name"] = "Another operator"
        settings.create_configuration(data)

        def change_settings(*args):
            self.fire(settings._timer)
            return "discard"

        self.choose.side_effect = change_settings
        self.offer(self.second)
        self.assertIs(self.w.pages.currentWidget(), self.p)
        self.assertIn("Settings changed", self.p.note.text())
        self.assertEqual(self.t._validation_data, old)
        self.assertFalse(self.t._is_locked())

    def test_during_save_the_incoming_request_cannot_replace_the_record(self):
        self.assess(4.0)
        self.bar.save_btn.click()
        self.assertEqual(self.bar.current_stage, "saving")
        self.offer(self.second)
        self.assertIs(self.w.pages.currentWidget(), self.p)
        self.assertIn("saving", self.p.note.text())
        self.assertTrue(self.service._timer.isActive())
        self.choose.assert_not_called()
        self.fire(self.service._timer)
        self.assertEqual(self.saved[0]["sample_ref_number"], "SMPL-0001")
        self.assertEqual(self.bar.current_stage, "finished")
        self.assertFalse(self.t.has_unfinished_session())
        self.p.action_bar.validate_btn.click()
        self.assertEqual(self.t.sample_pill.text(), "SMPL-0002")
        self.assertEqual(self.bar.current_stage, "idle")
        self.choose.assert_not_called()

    def test_save_failure_keeps_the_unsaved_result_protected(self):
        self.assess(4.0)
        self.service.fail_next_save = True
        self.bar.save_btn.click()
        self.fire(self.service._timer)
        self.assertTrue(self.t.has_unfinished_session())
        self.offer(self.second)
        self.choose.assert_called_once()
        self.assertEqual(self.bar.current_stage, "results")
        self.assertEqual(self.saved, [])

    def test_resume_and_save_above_target_then_accept_the_incoming_prediction(self):
        self.assess(9.0)
        self.choose.return_value = "resume"
        self.offer(self.second)
        self.warning.assert_not_called()
        self.bar.save_btn.click()
        self.assertTrue(self.t.has_unfinished_session())
        self.assertEqual(self.saved, [])
        self.warning.return_value = BUTTONS.Save
        self.bar.save_btn.click()
        self.fire(self.service._timer)
        self.assertEqual(len(self.saved), 1)
        self.assertEqual(self.saved[0]["validation"]["overall_status"], "not_validated")
        self.assertIsNone(self.saved[0]["validation"]["final_validated_dosage"])
        self.w._navigate_to(self.p)
        self.p.action_bar.validate_btn.click()
        self.assertIs(self.w.pages.currentWidget(), self.t)
        self.assertEqual(self.t.sample_pill.text(), "SMPL-0002")
        self.assertEqual(self.w.history._records[-1], self.saved[0])
        self.assertEqual(self.w.dashboard._data[-1], self.saved[0])
        self.choose.assert_called_once()

    def test_saved_request_is_read_only_and_cannot_reopen_over_a_later_session(self):
        self.assess(4.0)
        self.bar.save_btn.click()
        self.fire(self.service._timer)
        self.offer(self.first)
        self.assertEqual(self.bar.current_stage, "finished")
        self.assertTrue(self.t._is_locked())
        self.offer(self.second)
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_coag_btn.click()
        self.fire(self.t._coag_timer)
        current = self.t._validation_data
        self.offer(self.first)
        self.assertIs(self.w.pages.currentWidget(), self.p)
        self.assertIn("History", self.p.note.text())
        self.assertIs(self.t._validation_data, current)
        self.assertEqual(self.bar.current_stage, "coagulation_complete")
        self.assertEqual(len(self.saved), 1)
        self.choose.assert_not_called()

    def interact(self, action):
        """Use the actual modal event loop. Never leave it open on a test failure."""
        observed = []

        def click():
            box = self.app.activeModalWidget()
            if not isinstance(box, QMessageBox):
                return
            try:
                observed.append(
                    (
                        box.defaultButton().text(),
                        box.standardButton(box.escapeButton()),
                        box.text(),
                        box.informativeText(),
                    )
                )
                if action == "enter":
                    QTest.keyClick(box, Qt.Key.Key_Return)
                elif action == "escape":
                    QTest.keyClick(box, Qt.Key.Key_Escape)
                elif action == "discard":
                    next(
                        b
                        for b in box.buttons()
                        if box.buttonRole(b) == QMessageBox.ButtonRole.DestructiveRole
                    ).click()
                else:
                    box.close()
            finally:
                if box.isVisible():
                    box.reject()

        self.choose.side_effect = self.dialog
        self.w.show()
        self.app.processEvents()
        QTimer.singleShot(0, click)
        self.offer(self.second)
        self.assertEqual(len(observed), 1)
        default, escape, title, detail = observed[0]
        self.assertEqual(default.replace("&", ""), "Resume session")
        self.assertEqual(escape, BUTTONS.Cancel)
        self.assertIn("SMPL-0001", title)
        self.assertIn("SMPL-0002", detail)
        self.assertIn("1 unsaved trial", detail)

    def test_enter_in_the_actual_dialog_resumes_the_current_result(self):
        self.assess()
        old = deepcopy(self.t._validation_data)
        self.interact("enter")
        self.assertIs(self.w.pages.currentWidget(), self.t)
        self.assertEqual(self.t._validation_data, old)
        self.assertEqual(self.bar.current_stage, "results")

    def test_escape_and_window_close_in_actual_dialog_preserve_both_samples(self):
        self.assess()
        old = deepcopy(self.t._validation_data)
        for action in ("escape", "close"):
            with self.subTest(action=action):
                self.interact(action)
                self.assertIs(self.w.pages.currentWidget(), self.p)
                self.assertEqual(self.t._validation_data, old)
                self.assertEqual(self.p._current_data, self.second)
                self.assertEqual(self.saved, [])

    def test_explicit_destructive_button_in_actual_dialog_loads_the_next_sample(self):
        self.assess()
        self.interact("discard")
        self.assertIs(self.w.pages.currentWidget(), self.t)
        self.assertEqual(self.t.sample_pill.text(), "SMPL-0002")
        self.assertFalse(self.t.has_unfinished_session())
        self.assertEqual(self.saved, [])


if __name__ == "__main__":
    unittest.main()
