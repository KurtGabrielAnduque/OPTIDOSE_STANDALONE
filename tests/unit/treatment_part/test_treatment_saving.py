"""OptiDose Treatment Part 3. Run these tests from the project root with
python -m unittest discover -s tests/unit/treatment_part -p "test_treatment_saving.py" -v
"""

import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from app.mock_data.dosage_data import ALTERNATIVE, ALUM, MAIN, PACL, manual_prediction_input
from app.mock_data.history_data import history_dashboard_data
from app.mock_data.treatment_data import final_data_for_prediction_page, validation_result_data
from app.mock_services.mock_treatment_service import build_result_payload
from app.ui.main_window import MainWindow
from app.ui.pages.treatment.treatment_page import TreatmentPage
from app.utils.dashboard_computations import calculate_dashboard_metrics
from app.utils.datetime_utils import format_datetime, parse_timestamp

START = datetime(2026, 12, 31, 15, 58, 0, 123456, tzinfo=UTC)
FINISH = START + timedelta(minutes=7)
BUTTONS = QMessageBox.StandardButton


class TreatmentSavingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.now = self.enterContext(patch("app.utils.datetime_utils._now_utc", return_value=START))
        self.notice = self.enterContext(
            patch.object(QMessageBox, "warning", return_value=BUTTONS.Cancel)
        )
        self.sample = deepcopy(final_data_for_prediction_page[0])
        self.sample["analysis_request_id"] = "request-1"
        self.attach(TreatmentPage())
        self.addCleanup(self.dispose, self.page)
        self.page.load_validation_data(self.sample)

    def attach(self, page):
        self.page = page
        self.bar = page.action_bar
        self.service = page.treatment_service
        self.saved = []
        page.validation_session_saved.connect(self.saved.append)

    def dispose(self, widget):
        widget.close()
        widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    @property
    def val(self):
        return self.page._validation_data["validation"]

    def fire(self, timer):
        self.assertTrue(timer.isActive())
        timer.stop()
        timer.timeout.emit()

    def assess(self, ntu=15.2):
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_coag_btn.click()
        self.fire(self.page._coag_timer)
        self.measure(ntu)

    def measure(self, ntu):
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_assess_btn.click()
        self.fire(self.page._extraction_timer)
        templates = validation_result_data[0]["validation"]["validation_trials"]
        template = templates[min(self.page._trial_no, len(templates)) - 1]
        with patch.dict(template["resulting_water_quality"], turbidity=ntu):
            self.fire(self.page._assess_timer)

    def save(self, when=FINISH):
        self.now.return_value = when
        self.bar.save_btn.click()

    def commit(self):
        self.fire(self.service._timer)
        self.assertEqual(self.bar._current_stage, "finished")
        self.assertFalse(self.bar.finalized_lbl.isHidden())
        return self.saved[-1]

    def test_prediction_stays_clean_and_session_starts_empty(self):
        self.assertNotIn("validation", self.sample)
        self.assertEqual(self.val["validation_trials"], [])
        self.assertEqual(self.val["overall_status"], "in_progress")
        self.assertIsNone(self.val["final_validated_dosage"])
        self.assertIsNone(self.val["finished_session_at"])
        self.now.assert_not_called()

    def test_no_save_before_assessment_or_while_retest_is_pending(self):
        self.page._handle_save_results()
        self.assess()
        self.page._on_dosage_adjusted(30, 15)
        self.page._handle_save_results()
        self.assertEqual(len(self.val["validation_trials"]), 1)
        self.assertFalse(self.service._timer.isActive())
        self.assertIsNone(self.val["finished_session_at"])
        self.notice.assert_not_called()
        self.now.assert_called_once_with()

    def test_preview_without_a_start_never_enables_save_or_records_a_trial(self):
        self.page._on_assessment_complete()
        self.page._handle_save_results()
        self.assertTrue(self.bar.save_btn.isHidden())
        self.assertEqual(self.val["validation_trials"], [])
        self.assertIsNone(self.val["session_started_at"])
        self.assertFalse(self.service._timer.isActive())
        self.now.assert_not_called()

    def test_incoming_invalid_validation_cannot_erase_the_current_session(self):
        self.assess()
        before = deepcopy(self.val)
        for invalid in ([], False, "bad", {"overall_status": "validated"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.page.load_validation_data(dict(self.sample, validation=invalid))
        self.assertEqual(self.val, before)

    def test_one_trial_per_assessment_with_independent_sensor_data(self):
        self.assess(7.0)
        self.page._on_assessment_complete()
        trials = self.val["validation_trials"]
        self.assertEqual(len(trials), 1)
        trial = trials[0]
        self.assertEqual(trial["resulting_water_quality"]["turbidity"], 7.0)
        self.assertEqual(trial["applied_chemical"], ALUM)
        self.assertEqual((trial["applied_dosage"], trial["applied_volume"]), (28, 14))
        self.assertNotIn("id", trial)
        self.assertIsNone(self.val["finished_session_at"])

    def test_invalid_reading_cannot_pass_or_be_saved_and_can_be_remeasured(self):
        self.assess(None)
        for value in ("", False, "bad", float("inf"), float("nan"), -0.1):
            with self.subTest(reading=value):
                self.assertEqual(self.bar._current_stage, "coagulation_complete")
                self.measure(value)
                self.page._handle_save_results()
                self.assertEqual(self.val["validation_trials"], [])
                self.assertIsNone(self.page._latest_trial)
                self.assertFalse(self.service._timer.isActive())
        self.measure(0.0)
        self.assertEqual(self.val["validation_trials"][0]["status"], "passed")
        self.now.assert_called_once_with()

    def test_exactly_five_passes_even_when_the_mock_template_says_failed(self):
        self.assess(5.0)
        self.assertEqual(self.page.stage_view.criterion_badge.text(), "PASSED ≤ 5 NTU")
        self.save()
        result = self.commit()["validation"]
        self.notice.assert_not_called()
        self.assertEqual(result["overall_status"], "validated")
        self.assertEqual(result["validation_trials"][0]["status"], "passed")
        self.assertEqual(result["final_validated_dosage"], 28)
        self.assertFalse(result["above_target_confirmed"])

    def test_above_target_cancel_is_default_and_keeps_the_same_session_open(self):
        self.assess(5.001)
        self.assertIn("5.001", self.page.stage_view.final_turb_lbl.text())
        before = deepcopy(self.val)
        self.save()
        args = self.notice.call_args.args
        self.assertIn("5.001 NTU", args[2])
        self.assertIn("Not Validated", args[2])
        self.assertEqual(args[3], BUTTONS.Save | BUTTONS.Cancel)
        self.assertEqual(args[4], BUTTONS.Cancel)
        self.assertEqual(self.val, before)
        self.assertEqual(self.bar._current_stage, "results")
        self.assertFalse(self.page._saving)
        self.assertFalse(self.service._timer.isActive())
        self.assertEqual(self.saved, [])
        self.now.assert_called_once_with()

    def test_above_target_confirmation_saves_failed_trial_without_validating_dose(self):
        self.assess(9.0)
        self.notice.return_value = BUTTONS.Save
        self.save()
        record = self.commit()
        val = record["validation"]
        self.assertEqual(val["overall_status"], "not_validated")
        self.assertIsNone(val["final_validated_dosage"])
        self.assertTrue(val["above_target_confirmed"])
        self.assertEqual(val["validation_trials"][-1]["applied_dosage"], 28)
        self.assertEqual(val["validation_trials"][-1]["status"], "failed")
        self.assertEqual(val["finished_session_at"], "2026-12-31T16:05:00.123456Z")
        metrics = calculate_dashboard_metrics([record])
        self.assertIsNone(metrics["model"]["kpis"]["averageDoseDifference"])
        self.assertEqual(metrics["operations"]["kpis"]["turbidityComplianceRate"], 0)

    def test_final_dose_comes_from_adjusted_trial_and_all_trials_are_saved(self):
        self.assess(13.0)
        self.save()  # Cancel and retest.
        self.page._on_dosage_adjusted(33, 16.5)
        self.assess(2.2)
        self.save()
        record = self.commit()
        val = record["validation"]
        self.assertEqual([t["status"] for t in val["validation_trials"]], ["failed", "passed"])
        self.assertEqual([t["applied_dosage"] for t in val["validation_trials"]], [28, 33])
        self.assertEqual(val["validation_trials"][-1]["applied_volume"], 16.5)
        self.assertEqual(val["final_validated_dosage"], 33)
        self.assertEqual(record["recommendation"]["predicted_dosage"], 28)
        self.assertEqual(record["analyzed_at"], self.sample["analyzed_at"])
        self.assertNotIn("validated_at", val)
        self.assertNotIn("sample", record)
        self.assertNotIn("final_trial", record)
        self.notice.assert_called_once()
        scores = calculate_dashboard_metrics([record])["model"]["kpis"]
        self.assertEqual(scores["firstTrialPassRate"], 0)
        self.assertEqual(scores["averageDoseDifference"], 5)

    def test_reused_mock_gets_its_own_trial_identity_and_actual_status(self):
        self.assess()
        for dose, ntu in ((30, 9), (32, 7)):
            self.page._on_dosage_adjusted(dose, dose / 2)
            self.assess(ntu)
        self.notice.return_value = BUTTONS.Save
        self.save()
        trials = self.commit()["validation"]["validation_trials"]
        self.assertEqual([t["trial_no"] for t in trials], [1, 2, 3])
        self.assertEqual(len({t["id"] for t in trials}), 3)
        self.assertEqual(trials[2]["mock_source_trial"], 2)
        self.assertEqual(trials[2]["status"], "failed")

    def test_finish_is_confirmation_time_even_across_manila_midnight(self):
        self.assess(7)

        def confirm(*args):
            self.now.return_value = FINISH
            return BUTTONS.Save

        self.notice.side_effect = confirm
        self.save(START + timedelta(minutes=1))
        self.now.return_value = FINISH + timedelta(minutes=3)
        record = self.commit()
        val = record["validation"]
        start = parse_timestamp(val["session_started_at"])
        end = parse_timestamp(val["finished_session_at"])
        self.assertEqual((end - start).total_seconds(), 420)
        self.assertEqual(format_datetime(start), "2026-12-31 23:58:00")
        self.assertEqual(format_datetime(end), "2027-01-01 00:05:00")
        row = calculate_dashboard_metrics([record])["operations"]["trendChart"][0]
        self.assertEqual(row["startLabel"], "2026-12-31 23:58:00")

    def test_duplicate_clicks_and_navigation_during_save_cannot_replace_the_result(self):
        self.assess(4)
        self.save()
        self.assertEqual(self.bar._current_stage, "saving")
        self.assertTrue(self.bar.finalized_lbl.isHidden())
        self.assertIsNone(self.val["finished_session_at"])
        self.assertEqual(self.service.list_records(), [])
        self.assertEqual(self.saved, [])
        self.page._handle_save_results()
        self.page._on_dosage_adjusted(50, 25)
        with self.assertRaises(ValueError):
            self.page.load_validation_data(dict(self.sample, analysis_request_id="different"))
        self.commit()
        self.page._handle_save_results()
        self.page._on_assessment_complete()
        self.page.load_validation_data(self.sample)
        self.service._finish_save()
        self.assertEqual(self.bar._current_stage, "finished")
        self.assertEqual(len(self.saved), 1)
        self.assertEqual(len(self.service.list_records()), 1)
        self.assertEqual(self.val["final_validated_dosage"], 28)
        self.assertEqual(self.now.call_count, 2)

    def test_save_failure_leaves_trials_intact_and_retry_uses_new_confirmation(self):
        self.assess(9)
        before = deepcopy(self.val)
        self.service.fail_next_save = True
        self.notice.return_value = BUTTONS.Save
        self.save()
        self.fire(self.service._timer)
        self.assertIn("failed", self.notice.call_args.args[2])
        self.assertEqual(self.bar._current_stage, "results")
        self.assertTrue(self.bar.finalized_lbl.isHidden())
        self.assertEqual(self.val, before)
        self.assertEqual(self.saved, [])
        self.assertEqual(self.service.list_records(), [])
        self.notice.reset_mock()
        self.save(FINISH + timedelta(minutes=2))
        result = self.commit()
        self.notice.assert_called_once()
        self.assertEqual(result["validation"]["finished_session_at"], "2026-12-31T16:07:00.123456Z")
        self.assertEqual(len(self.service.list_records()), 1)

    def test_service_rechecks_failed_result_even_with_forged_trial_status(self):
        self.assess(13)
        self.val["validation_trials"][-1]["status"] = "passed"
        with self.assertRaisesRegex(ValueError, "Confirm"):
            self.service.save_session(self.page._validation_data)
        self.assertFalse(self.service._timer.isActive())
        self.now.assert_called_once_with()

    def test_bad_clock_does_not_commit_a_negative_duration(self):
        self.assess(2)
        self.save(START - timedelta(seconds=1))
        self.assertIn("clock", self.notice.call_args.args[2])
        self.assertEqual(self.bar._current_stage, "results")
        self.assertIsNone(self.val["finished_session_at"])
        self.assertFalse(self.service._timer.isActive())
        self.assertEqual(self.saved, [])

    def test_service_rejects_incomplete_sessions_and_corrupted_trials(self):
        with self.assertRaises(ValueError):
            build_result_payload(self.page._validation_data)
        self.assess(4)
        for changes in (
            {"trial_no": 3},
            {"trial_no": True},
            {"applied_volume": 0},
            {"applied_dosage": True},
            {"applied_chemical": PACL},
            {"resulting_water_quality": {}},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                data = deepcopy(self.page._validation_data)
                data["validation"]["validation_trials"][0].update(changes)
                build_result_payload(data, above_target_confirmed=True)
        self.save()
        done = self.commit()
        with self.assertRaises(ValueError):
            build_result_payload(done)

    def test_pending_snapshot_signal_and_storage_are_independent(self):
        self.assess(3)
        self.save()
        self.val["validation_trials"][0]["resulting_water_quality"]["turbidity"] = 99
        signalled = self.commit()
        signalled["validation"]["validation_trials"].clear()
        self.service.list_records()[0]["validation"].clear()
        stored = self.service.list_records()[0]["validation"]
        self.assertEqual(stored["validation_trials"][0]["resulting_water_quality"]["turbidity"], 3)
        self.assertEqual(self.val, stored)
        self.assertNotIn("validation", self.sample)

    def test_next_prediction_keeps_past_record_but_starts_with_empty_trials(self):
        self.assess(4)
        self.save()
        self.commit()
        other = dict(self.sample, analysis_request_id="request-2", sample_ref_number="SMPL-0002")
        self.page.load_validation_data(other)
        self.assertIsNone(self.val["session_started_at"])
        self.assertIsNone(self.val["finished_session_at"])
        self.assertEqual(self.val["validation_trials"], [])
        self.assess(2)
        self.save(FINISH + timedelta(minutes=4))
        self.commit()
        records = self.service.list_records()
        self.assertEqual([r["sample_ref_number"] for r in records], ["SMPL-0001", "SMPL-0002"])
        self.assertEqual([r["id"] for r in records], [1, 2])

    def test_main_window_alternative_refreshes_history_and_dashboard_on_success_only(self):
        window = MainWindow()
        self.addCleanup(self.dispose, window)
        self.attach(window.treatment)
        prediction = window.dosage_recommendation
        original = deepcopy(history_dashboard_data)
        prediction._handle_advance_model_submit(manual_prediction_input)
        prediction.prediction_panel.alt_btn.click()
        prediction.action_bar.validate_btn.click()
        self.assertIs(window.pages.currentWidget(), self.page)
        self.assertNotIn("validation", prediction._current_data)
        operator = window.settings.settings_service.get_active_configuration()["name"]
        self.assess(3)
        self.save()
        self.assertEqual(window.history._records, original)
        self.assertEqual(window.dashboard._data, original)
        saved = self.commit()
        self.assertEqual(window.history._records, original + [saved])
        self.assertEqual(window.dashboard._data, original + [saved])
        self.assertEqual(history_dashboard_data, original)
        self.assertNotIn(saved["id"], {item["id"] for item in original})
        self.assertEqual(saved["prediction_id"], prediction._current_data["id"])
        self.assertEqual(saved["selected_for_validation"], ALTERNATIVE)
        self.assertEqual(saved[MAIN]["predicted_treatment"], PACL)
        self.assertEqual(saved["recommendation"], saved[ALTERNATIVE])
        self.assertEqual(saved["recommendation"]["predicted_treatment"], ALUM)
        self.assertEqual(saved["validation"]["treatment_procedure_configuration"]["name"], operator)
        self.assertEqual(saved["validation"]["validation_trials"][0]["applied_chemical"], ALUM)


if __name__ == "__main__":
    unittest.main()
