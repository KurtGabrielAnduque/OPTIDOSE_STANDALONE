"""OptiDose Part 5. Run from the project root with
python -m unittest discover -s tests/unit/treatment_part -p "test_datetime_consistency.py" -v
"""

import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from app.mock_data.dosage_data import ALUM, manual_prediction_input
from app.mock_data.treatment_data import final_data_for_prediction_page
from app.mock_services.mock_treatment_service import MockTreatmentService, build_result_payload
from app.ui.main_window import MainWindow
from app.ui.pages.history.components.history_table import COLUMN_SPECS, COLUMN_SPECS_HEADER
from app.ui.pages.treatment.treatment_page import TreatmentPage
from app.utils.datetime_utils import require_analysis_time, validate_session_start

CLOCK = "app.utils.datetime_utils._now_utc"
TIME = datetime(2026, 12, 29, 0, 10, 0, 123456, tzinfo=UTC)
ANALYSIS = "2026-12-29T00:10:00.123456Z"
EARLIER = "2026-12-29T00:10:00.123455Z"
BAD_TIMES = (None, "", "bad", "2026-02-30T00:00:00Z", "2026-12-29T08:10:00", False, 0)


def prediction():
    sample = deepcopy(final_data_for_prediction_page[0])
    sample.update(analysis_request_id="manual-check", analyzed_at=ANALYSIS)
    return sample


def open_session(ntu=3.0):
    sample = prediction()
    sample["validation"] = {
        "session_started_at": ANALYSIS,
        "finished_session_at": None,
        "overall_status": "in_progress",
        "validation_trials": [
            {
                "trial_no": 1,
                "applied_chemical": ALUM,
                "applied_dosage": 28.0,
                "applied_volume": 14.0,
                "resulting_water_quality": {"turbidity": ntu},
            }
        ],
    }
    return sample


class TimestampOrderTests(unittest.TestCase):
    def test_equal_instants_in_different_offsets_are_valid(self):
        self.assertEqual(validate_session_start("2026-12-29T08:10:00.123456+08:00", ANALYSIS), TIME)
        self.assertEqual(validate_session_start(TIME, "2026-12-28T19:10:00.123456-05:00"), TIME)

    def test_one_microsecond_early_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_session_start(ANALYSIS, EARLIER)

    def test_invalid_or_naive_timestamps_are_rejected_on_both_sides(self):
        for value in (*BAD_TIMES, TIME.replace(tzinfo=None)):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    require_analysis_time(value)
                with self.assertRaises(ValueError):
                    validate_session_start(ANALYSIS, value)

    def test_clock_change_hidden_by_a_local_date_is_detected(self):
        # The second timestamp is later on the calendar but earlier in UTC.
        with self.assertRaises(ValueError):
            validate_session_start("2026-12-31T18:00:00Z", "2027-01-01T01:00:00+08:00")

    def test_crossing_manila_midnight_is_allowed(self):
        result = validate_session_start("2026-12-31T15:59:59Z", "2027-01-01T00:00:00+08:00")
        self.assertEqual(result, datetime(2026, 12, 31, 16, tzinfo=UTC))

    def test_save_rejects_an_early_start_even_if_finish_would_be_later(self):
        for ntu in (3.0, 9.0):
            data = open_session(ntu)
            data["validation"]["session_started_at"] = EARLIER
            original = deepcopy(data)
            with self.subTest(ntu=ntu), patch(CLOCK, return_value=TIME + timedelta(hours=1)) as now:
                with self.assertRaises(ValueError):
                    build_result_payload(data, above_target_confirmed=ntu > 5.0)
                now.assert_not_called()
                self.assertEqual(data, original)

    def test_direct_save_requires_a_valid_analysis_and_start(self):
        for key in ("analyzed_at", "session_started_at"):
            for bad in BAD_TIMES:
                with self.subTest(field=key, value=bad):
                    data = open_session()
                    owner = data if key == "analyzed_at" else data["validation"]
                    if bad is None:
                        owner.pop(key)
                    else:
                        owner[key] = bad
                    with self.assertRaises(ValueError):
                        build_result_payload(data)

    def test_finish_before_start_still_fails(self):
        data = open_session()
        data["analyzed_at"] = "2026-12-29T00:00:00Z"
        with (
            patch(CLOCK, return_value=TIME - timedelta(microseconds=1)),
            self.assertRaisesRegex(ValueError, "clock"),
        ):
            build_result_payload(data)
        self.assertIsNone(data["validation"]["finished_session_at"])

    def test_equal_analysis_start_and_finish_preserve_original_values(self):
        data = open_session()
        data["analyzed_at"] = "2026-12-29T08:10:00.123456+08:00"
        original = deepcopy(data)
        with patch(CLOCK, return_value=TIME) as now:
            result = build_result_payload(data)
        now.assert_called_once_with()
        self.assertEqual(result["analyzed_at"], data["analyzed_at"])
        self.assertEqual(result["validation"]["session_started_at"], ANALYSIS)
        self.assertEqual(result["validation"]["finished_session_at"], ANALYSIS)
        self.assertNotIn("validated_at", result["validation"])
        self.assertEqual(data, original)


class PartFiveQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def keep(self, widget):
        self.addCleanup(self.dispose, widget)
        return widget

    def dispose(self, widget):
        widget.close()
        widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def loaded_page(self):
        page = self.keep(TreatmentPage())
        page.load_validation_data(prediction())
        page.action_bar.chamber_switch.setChecked(True)
        return page

    def fire(self, timer):
        self.assertTrue(timer.isActive())
        timer.stop()
        timer.timeout.emit()

    def test_clock_rollback_blocks_start_and_a_corrected_clock_allows_retry(self):
        with patch(CLOCK, return_value=TIME - timedelta(minutes=5)) as now:
            page = self.loaded_page()
            now.assert_not_called()
            before = deepcopy(page._validation_data)
            bar = page.action_bar
            bar.start_coag_btn.click()
            self.assertIn("clock", bar.toggle_lbl.text().lower())
            self.assertEqual(bar._current_stage, "idle")
            self.assertFalse(page._coag_timer.isActive())
            self.assertEqual(page._validation_data, before)
            self.assertEqual(page._trial_no, 1)
            now.return_value = TIME
            bar.start_coag_btn.click()
            self.assertTrue(page._coag_timer.isActive())
            self.assertEqual(page._validation_data["validation"]["session_started_at"], ANALYSIS)
            self.assertEqual(now.call_count, 2)

    def test_bad_new_analysis_cannot_reset_an_existing_session(self):
        with patch(CLOCK, return_value=TIME):
            page = self.loaded_page()
            page.action_bar.start_coag_btn.click()
            old = deepcopy(page._validation_data)
            for bad in BAD_TIMES:
                new = dict(prediction(), analysis_request_id="different", analyzed_at=bad)
                if bad is None:
                    new.pop("analyzed_at")
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    page.load_validation_data(new)
                self.assertEqual(page._validation_data, old)
                self.assertTrue(page._coag_timer.isActive())

    def test_invalid_prediction_stays_on_prediction_page_with_feedback(self):
        window = self.keep(MainWindow())
        page = window.dosage_recommendation
        window._navigate_to(page)
        page._handle_advance_model_submit(manual_prediction_input)
        page.prediction_panel.alt_btn.click()
        page._current_data.pop("analyzed_at")
        page.action_bar.validate_btn.click()
        self.assertIs(window.pages.currentWidget(), page)
        self.assertIn("analysis time", page.note.text().lower())
        self.assertIsNone(window.treatment._validation_data)

    def test_retest_keeps_the_first_stamp_without_a_second_clock_read(self):
        with patch(CLOCK, return_value=TIME) as now:
            page = self.loaded_page()
            bar = page.action_bar
            bar.start_coag_btn.click()
            self.fire(page._coag_timer)
            bar.chamber_switch.setChecked(True)
            bar.start_assess_btn.click()
            self.fire(page._extraction_timer)
            self.fire(page._assess_timer)
            page._on_dosage_adjusted(30, 15)
            now.return_value = TIME + timedelta(minutes=20)
            bar.chamber_switch.setChecked(True)
            bar.start_coag_btn.click()
            self.assertEqual(page._trial_no, 2)
            self.assertEqual(page._validation_data["validation"]["session_started_at"], ANALYSIS)
            now.assert_called_once_with()

    def test_invalid_save_never_queues_a_record_and_a_valid_retry_works(self):
        service = MockTreatmentService()
        self.addCleanup(service.deleteLater)
        saved = []
        service.session_saved.connect(saved.append)
        invalid = open_session()
        invalid["validation"]["session_started_at"] = EARLIER
        with patch(CLOCK, return_value=TIME):
            with self.assertRaises(ValueError):
                service.save_session(invalid)
            self.assertFalse(service._timer.isActive())
            self.assertEqual(saved, [])
            self.assertEqual(service.list_records(), [])
            service.save_session(open_session())
            self.fire(service._timer)
        self.assertEqual(len(saved), 1)
        self.assertEqual(service.list_records(), saved)

    def test_save_recheck_keeps_trials_available_in_the_ui(self):
        with patch(CLOCK, return_value=TIME), patch.object(QMessageBox, "warning") as warning:
            page = self.loaded_page()
            bar = page.action_bar
            bar.start_coag_btn.click()
            self.fire(page._coag_timer)
            bar.chamber_switch.setChecked(True)
            bar.start_assess_btn.click()
            self.fire(page._extraction_timer)
            self.fire(page._assess_timer)
            page._validation_data["validation"]["session_started_at"] = EARLIER
            before = deepcopy(page._validation_data)
            warning.return_value = QMessageBox.StandardButton.Save
            bar.save_btn.click()
            self.assertIn("clock", warning.call_args.args[2].lower())
            self.assertEqual(page._validation_data, before)
            self.assertEqual(page.treatment_service.list_records(), [])
            self.assertFalse(page._saving)
            self.assertEqual(bar._current_stage, "results")

    def test_history_and_dashboard_use_shared_data_and_the_started_label(self):
        window = self.keep(MainWindow())
        table = window.history.history_table
        self.assertEqual(COLUMN_SPECS[1][0], "Session Started")
        self.assertEqual(COLUMN_SPECS_HEADER[1][0], "Session Started")
        headers = [label.text() for label in table.findChildren(QLabel, "TableHeaderCol")]
        self.assertEqual(headers.count("Session Started"), 1)
        self.assertNotIn("Session Created", headers)
        self.assertEqual(window.history._records, window.dashboard._data)
        self.assertEqual(window.history._records, window.treatment.treatment_service.list_records())
        table.populate([{"validation": {"session_started_at": "2026-12-31T16:00:00Z"}}])
        row = table.rows_layout.itemAt(0).widget()
        self.assertEqual(row.findChild(QLabel, "RowDateText").text(), "2027-01-01 00:00:00")


if __name__ == "__main__":
    unittest.main()
