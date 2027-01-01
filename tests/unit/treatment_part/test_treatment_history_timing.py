"""OptiDose Treatment Part 4. Run from the project root with
python -m unittest discover -s tests/unit/treatment_part -p "test_treatment_history_timing.py" -v
"""

import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime, timedelta, timezone
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QDate, QEvent
from PySide6.QtGui import QTextDocumentFragment
from PySide6.QtWidgets import QApplication, QFrame, QLabel

from app.mock_data.dosage_data import ALUM
from app.mock_data.history_data import history_dashboard_data
from app.mock_data.treatment_data import initial_validation_data
from app.mock_services.mock_treatment_service import MockTreatmentService
from app.ui.pages.history.components.history_detail_modal import HistoryDetailModal
from app.ui.pages.history.history_page import HistoryPage
from app.utils.dashboard_computations import calculate_dashboard_metrics
from app.utils.datetime_utils import format_session_duration

START = "2026-12-31T15:45:00Z"
FINISH = "2026-12-31T17:00:00Z"
MANILA_TIP = "Philippine time (UTC+08:00)"


def example(start=START, finish=FINISH):
    return {
        "sample_ref_number": "SMPL-0021",
        "validation": {
            "session_started_at": start,
            "finished_session_at": finish,
            "overall_status": "validated",
            "treatment_procedure_configuration": {"name": "Ana Reyes"},
        },
    }


class SessionDurationTests(unittest.TestCase):
    def test_hours_minutes_and_seconds_are_zero_padded(self):
        self.assertEqual(format_session_duration(START, FINISH), "01:15:00")
        self.assertEqual(format_session_duration(START, "2026-12-31T15:48:07Z"), "00:03:07")

    def test_offset_strings_and_aware_datetime_inputs_describe_the_same_interval(self):
        local_zone = timezone(timedelta(hours=8))
        end = datetime(2027, 1, 1, 1, tzinfo=local_zone)
        for start in (START, "2026-12-31T23:45:00+08:00", "2026-12-31T10:45:00-05:00"):
            with self.subTest(start=start):
                self.assertEqual(format_session_duration(start, end), "01:15:00")

    def test_more_than_a_day_does_not_wrap_to_clock_time(self):
        self.assertEqual(format_session_duration(START, "2027-01-01T17:00:03Z"), "25:15:03")

    def test_fractional_seconds_are_dropped_only_after_subtraction(self):
        # Subtracting the two formatted clock values would produce two seconds.
        result = format_session_duration(
            "2026-12-31T23:59:59.900000Z", "2027-01-01T00:00:01.100000Z"
        )
        self.assertEqual(result, "00:00:01")

    def test_zero_and_a_positive_fraction_have_distinct_displays(self):
        self.assertEqual(format_session_duration(START, START), "00:00:00")
        self.assertEqual(format_session_duration(START, "2026-12-31T15:45:00.000001Z"), "< 1 s")

    def test_invalid_or_timezone_free_endpoints_are_unavailable(self):
        for bad in (
            None,
            "",
            "invalid",
            "2026-02-30T01:00:00Z",
            "2026-12-31",
            0,
            False,
            "2026-12-31T16:00:00",
            datetime(2026, 12, 31, 16),
        ):
            with self.subTest(value=bad):
                self.assertEqual(format_session_duration(START, bad), "Unavailable")
                self.assertEqual(format_session_duration(bad, FINISH), "Unavailable")

    def test_reversed_time_is_rejected_before_rounding(self):
        self.assertEqual(format_session_duration(FINISH, START), "Unavailable")
        value = format_session_duration("2026-12-31T15:45:00.000001Z", START, fallback="—")
        self.assertEqual(value, "—")


class HistoryTimingTests(unittest.TestCase):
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

    def fields(self, modal):
        values = {}
        for label in modal.findChildren(QLabel, "ModalDesc"):
            text = QTextDocumentFragment.fromHtml(label.text()).toPlainText()
            key, _, value = text.partition(": ")
            self.assertNotIn(key, values, "Duplicate header field")
            values[key] = (value, label.toolTip())
        return values

    def details(self, record):
        return self.fields(self.keep(HistoryDetailModal(record)))

    def test_both_dates_cross_manila_midnight_and_include_tooltips(self):
        fields = self.details(example())
        self.assertEqual(fields["Session Started"], ("2026-12-31 23:45:00", MANILA_TIP))
        self.assertEqual(fields["Session Finished"], ("2027-01-01 01:00:00", MANILA_TIP))
        self.assertEqual(fields["Session Duration"][0], "01:15:00")
        self.assertIn("HH:MM:SS", fields["Session Duration"][1])
        self.assertNotIn("UTC", fields["Session Duration"][1])

    def test_older_records_do_not_borrow_another_timestamp_or_read_the_clock(self):
        record = deepcopy(history_dashboard_data[0])
        val = record["validation"]
        val.pop("finished_session_at", None)
        val["validated_at"] = FINISH
        record.update(analyzed_at=FINISH, finished_session_at=FINISH)
        for has_key in (False, True):
            if has_key:
                val["finished_session_at"] = None
            with self.subTest(has_key=has_key), patch("app.utils.datetime_utils._now_utc") as clock:
                fields = self.details(record)
                clock.assert_not_called()
                self.assertNotEqual(fields["Session Started"][0], "Unavailable")
                self.assertEqual(fields["Session Finished"], ("Unavailable", ""))
                self.assertEqual(fields["Session Duration"], ("Unavailable", ""))

    def test_missing_or_bad_finish_keeps_the_valid_start(self):
        for bad in ("", "<b>bad</b>", "2027-01-01T01:00:00", "2026-12-31T17:00:00+07:60"):
            with self.subTest(finish=bad):
                fields = self.details(example(finish=bad))
                self.assertEqual(fields["Session Started"][0], "2026-12-31 23:45:00")
                self.assertEqual(fields["Session Finished"], ("Unavailable", ""))
                self.assertEqual(fields["Session Duration"], ("Unavailable", ""))

    def test_finish_can_be_displayed_independently_of_start(self):
        fields = self.details(example(start=None))
        self.assertEqual(fields["Session Started"], ("Unavailable", ""))
        self.assertEqual(fields["Session Finished"], ("2027-01-01 01:00:00", MANILA_TIP))
        self.assertEqual(fields["Session Duration"], ("Unavailable", ""))

    def test_reversed_values_remain_visible_without_a_negative_duration(self):
        fields = self.details(example(FINISH, START))
        self.assertEqual(fields["Session Started"][0], "2027-01-01 01:00:00")
        self.assertEqual(fields["Session Finished"][0], "2026-12-31 23:45:00")
        self.assertEqual(fields["Session Duration"], ("Unavailable", ""))

    def test_duration_and_operator_are_escaped_and_payload_stays_unchanged(self):
        record = example(finish="2026-12-31T15:45:00.500000Z")
        name = "Ana <b>QA</b> & Co."
        record["validation"]["treatment_procedure_configuration"]["name"] = name
        original = deepcopy(record)
        for _ in range(2):
            fields = self.details(record)
            self.assertEqual(fields["Session Duration"][0], "< 1 s")
            self.assertEqual(fields["Operator"][0], name)
            self.assertNotIn("Procedure", fields)
        self.assertEqual(record, original)

    def test_date_filter_table_and_dashboard_keep_the_start_even_across_weeks(self):
        # Sunday 23:45 to Monday 01:00 in the Philippines.
        record = example("2026-12-27T15:45:00Z", "2026-12-27T17:00:00Z")
        page = self.keep(HistoryPage(records=[record]))
        calendar = page.filter_bar.date_edit
        rows = page.history_table.rows_layout
        for day, count in ((27, 1), (28, 0)):
            date = QDate(2026, 12, day)
            calendar.setDate(date)
            calendar.calendarWidget().clicked.emit(date)
            self.assertEqual(rows.count(), count)
            if count:
                row = rows.itemAt(0).widget()
                self.assertEqual(row.findChild(QLabel, "RowDateText").text(), "2026-12-27 23:45:00")
        report = calculate_dashboard_metrics([record])
        self.assertEqual(report["operations"]["trendChart"][0]["weekKey"], "2026-12-21")

    def test_header_fits_the_existing_dialog_without_overlapping_the_status(self):
        page = self.keep(HistoryPage(records=[]))
        record = example()
        record["validation"]["overall_status"] = "not_validated"
        modal = self.keep(HistoryDetailModal(record, parent=page))
        modal.show()
        self.app.processEvents()
        self.assertEqual((modal.width(), modal.height()), (680, 480))
        header = modal.findChild(QFrame, "ModalHeader")
        fields = header.findChildren(QLabel, "ModalDesc")
        self.assertEqual(len(fields), 4)
        badge = header.findChild(QLabel, "StatusBadgeFailed")
        self.assertTrue(badge.isVisible())
        for index, field in enumerate(fields):
            self.assertTrue(field.isVisible())
            self.assertTrue(header.rect().contains(field.geometry()))
            self.assertFalse(field.geometry().intersects(badge.geometry()))
            for other in fields[:index]:
                self.assertFalse(field.geometry().intersects(other.geometry()))

    def test_part_3_saved_records_reach_history_for_both_outcomes(self):
        service = MockTreatmentService()
        self.addCleanup(service.deleteLater)
        records = []
        service.session_saved.connect(records.append)
        for sample, ntu in zip(initial_validation_data, (5.0, 9.0), strict=True):
            session = deepcopy(sample)
            session["validation"].update(
                session_started_at=START,
                finished_session_at=None,
                validation_trials=[
                    {
                        "trial_no": 1,
                        "applied_chemical": ALUM,
                        "applied_dosage": sample["recommendation"]["predicted_dosage"],
                        "applied_volume": sample["recommendation"]["volume_to_dispense"],
                        "resulting_water_quality": {"turbidity": ntu},
                    }
                ],
            )
            with patch(
                "app.utils.datetime_utils._now_utc",
                return_value=datetime(2026, 12, 31, 17, tzinfo=UTC),
            ):
                service.save_session(session, above_target_confirmed=ntu > 5.0)
            service._timer.stop()
            service._timer.timeout.emit()

        self.assertEqual(len(records), 2)
        original = deepcopy(records)
        page = self.keep(HistoryPage(records=records))
        opened = []

        def inspect_dialog(modal):
            opened.append(modal)
            return 0

        # Use the actual History row and modal constructor without a blocking event loop.
        with patch.object(HistoryDetailModal, "exec", inspect_dialog):
            for i, badge in enumerate(("StatusBadgeValid", "StatusBadgeFailed")):
                page.history_table.rows_layout.itemAt(i).widget().click()
                self.assertEqual(len(opened), i + 1)
                modal = opened[-1]
                fields = self.fields(modal)
                self.assertEqual(fields["Session Finished"][0], "2027-01-01 01:00:00")
                self.assertEqual(fields["Session Duration"][0], "01:15:00")
                header = modal.findChild(QFrame, "ModalHeader")
                self.assertIsNotNone(header.findChild(QLabel, badge))
        self.assertEqual(records, original)


if __name__ == "__main__":
    unittest.main()
