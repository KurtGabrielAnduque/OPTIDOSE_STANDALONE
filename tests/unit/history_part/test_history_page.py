"""OptiDose History, Part 5. Exercise the page through its real Qt filter controls.

From the project root run
python -m unittest discover -s tests/unit/history_part -p "test_history_page.py" -v
"""

import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QDate, QEvent
from PySide6.QtWidgets import QApplication, QLabel

from app.mock_data.history_data import history_dashboard_data
from app.ui.pages.history.history_page import HistoryPage

# Philippine time is UTC+08:00. Both constants are on Dec 31 in UTC.
BEFORE = "2026-12-31T15:59:59.999999Z"
MIDNIGHT = "2026-12-31T16:00:00Z"


def record(sample, stamp, *, status="validated", ntu=1.0):
    trials = []
    if ntu is not None:
        trials = [{"trial_no": 1, "resulting_water_quality": {"turbidity": ntu}}]
    return {
        "sample_ref_number": sample,
        "validation": {
            "session_started_at": stamp,
            "overall_status": status,
            "validation_trials": trials,
        },
    }


class HistoryPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        # Keep the default calendar date independent of the machine and test run.
        clock = patch(
            "app.utils.datetime_utils._now_utc", return_value=datetime(2026, 12, 1, tzinfo=UTC)
        )
        clock.start()
        self.addCleanup(clock.stop)
        self.page = HistoryPage(records=[])
        self.addCleanup(self.close_page)
        self.page.resize(1150, 600)
        self.page.show()
        self.app.processEvents()
        self.bar = self.page.filter_bar
        self.table = self.page.history_table

    def close_page(self):
        self.page.close()
        self.page.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def select_date(self, day):
        date = QDate.fromString(day, "yyyy-MM-dd")
        self.assertTrue(date.isValid())
        self.bar.date_edit.setDate(date)
        # Clicking today's already-displayed date does not fire dateChanged.
        self.bar.date_edit.calendarWidget().clicked.emit(date)
        self.assertEqual(self.bar.get_filter_state()["date"], day)

    def row(self, index):
        return self.table.rows_layout.itemAt(index).widget()

    def assert_rows(self, expected, total):
        samples = [
            self.row(i).findChild(QLabel, "RowSampleId").text()
            for i in range(self.table.rows_layout.count())
        ]
        self.assertEqual(samples, expected)
        self.assertEqual(self.page.count_lbl.text(), f"Showing {len(expected)} of {total} entries")
        self.assertEqual(self.table.empty_lbl.isVisible(), not expected)

    def test_default_calendar_date_does_not_limit_the_twenty_records(self):
        self.page.set_records(deepcopy(history_dashboard_data))
        self.assertIsNone(self.bar.get_filter_state()["date"])
        self.assertTrue(self.page.reset_filters_btn.isHidden())
        self.assert_rows([r["sample_ref_number"] for r in history_dashboard_data], 20)

    def test_selecting_today_keeps_both_december_first_sessions(self):
        self.page.set_records(deepcopy(history_dashboard_data))
        self.select_date("2026-12-01")
        self.assert_rows(["SMPL-0001", "SMPL-0019"], 20)
        self.assertTrue(self.page.reset_filters_btn.isVisible())
        self.assertEqual(self.row(1).findChild(QLabel, "RowDateText").text(), "2026-12-01 19:45:00")

    def test_midnight_in_manila_changes_the_filter_day_and_year(self):
        self.page.set_records(
            [
                record("BEFORE", BEFORE),
                record("START", MIDNIGHT),
                record("END", "2027-01-01T15:59:59Z"),
                record("NEXT", "2027-01-01T16:00:00Z"),
            ]
        )
        self.select_date("2026-12-31")
        self.assert_rows(["BEFORE"], 4)
        self.select_date("2027-01-01")
        self.assert_rows(["START", "END"], 4)
        self.assertEqual(self.row(0).findChild(QLabel, "RowDateText").text(), "2027-01-01 00:00:00")
        self.select_date("2027-01-02")
        self.assert_rows(["NEXT"], 4)

    def test_equivalent_offsets_match_and_a_later_timezone_can_move_back_a_day(self):
        self.page.set_records(
            [
                record("UTC", MIDNIGHT),
                record("LOCAL", "2027-01-01T00:00:00+08:00"),
                record("WEST", "2026-12-31T11:00:00-05:00"),
                record("EAST", "2027-01-01T00:30:00+09:00"),
            ]
        )
        self.select_date("2027-01-01")
        self.assert_rows(["UTC", "LOCAL", "WEST"], 4)
        self.select_date("2026-12-31")
        self.assert_rows(["EAST"], 4)

    def test_aware_datetime_is_supported_and_timezone_free_datetime_is_excluded(self):
        self.select_date("2027-01-01")
        self.page.set_records(
            [
                record("NAIVE", datetime(2027, 1, 1)),
                record("AWARE", datetime(2026, 12, 31, 16, tzinfo=UTC)),
            ]
        )
        self.assert_rows(["AWARE"], 2)

    def test_date_prefix_alone_never_makes_an_invalid_timestamp_match(self):
        stamps = [
            "2027-01-01",
            "2027-01-01T00:00:00",
            "2027-01-01T25:00:00Z",
            "2027-01-01T12:00:00+07:60",
            "2027-01-01junk",
            " ",
            123,
            None,
        ]
        self.select_date("2027-01-01")
        records = [record(str(i), stamp) for i, stamp in enumerate(stamps)]
        self.page.set_records(records + [record("OK", MIDNIGHT)])
        self.assert_rows(["OK"], len(records) + 1)

    def test_missing_start_remains_visible_until_a_date_is_selected(self):
        missing = record("UNKNOWN", None)
        del missing["validation"]["session_started_at"]
        missing["validation"]["validated_at"] = MIDNIGHT
        session = record("STARTED", MIDNIGHT)
        session["validation"]["validated_at"] = BEFORE
        self.page.set_records([missing, session])
        self.assert_rows(["UNKNOWN", "STARTED"], 2)
        self.assertEqual(self.row(0).findChild(QLabel, "RowDateText").text(), "Unavailable")
        self.select_date("2027-01-01")
        self.assert_rows(["STARTED"], 2)
        self.bar.clear_date_btn.click()
        self.assert_rows(["UNKNOWN", "STARTED"], 2)
        self.assertTrue(self.page.reset_filters_btn.isHidden())

    def test_no_matches_shows_empty_state_and_can_recover(self):
        self.page.set_records([record("ONE", MIDNIGHT)])
        self.select_date("2026-12-31")
        self.assert_rows([], 1)
        self.assertTrue(self.page.reset_filters_btn.isVisible())
        self.select_date("2027-01-01")
        self.assert_rows(["ONE"], 1)

    def test_sample_search_and_exact_status_aliases_combine_with_date(self):
        self.page.set_records(
            [
                record("SMPL-0001", MIDNIGHT),
                record("SMPL-0002", MIDNIGHT, status="not_validated"),
                record("SMPL-0003", BEFORE),
            ]
        )
        self.select_date("2027-01-01")
        for search, expected in (
            (" VALID ", "SMPL-0001"),
            ("validated", "SMPL-0001"),
            ("invalid", "SMPL-0002"),
            ("not valid", "SMPL-0002"),
            (" smpl-0002 ", "SMPL-0002"),
        ):
            with self.subTest(search=search):
                self.bar.search_input.setText(search)
                self.assert_rows([expected], 3)

    def test_date_and_ntu_range_include_zero_and_both_endpoints(self):
        self.page.set_records(
            [
                record("ZERO", MIDNIGHT, ntu=0),
                record("LIMIT", MIDNIGHT, ntu=5),
                record("OVER", MIDNIGHT, ntu=5.01),
                record("EMPTY", MIDNIGHT, ntu=None),
                record("OTHER DAY", BEFORE, ntu=2),
            ]
        )
        self.select_date("2027-01-01")
        self.bar._on_ntu_range_applied(0, 5)
        self.assert_rows(["ZERO", "LIMIT"], 5)
        self.bar._on_ntu_range_applied(None, 0)
        self.assert_rows(["ZERO"], 5)
        self.bar._on_ntu_range_applied(5, None)
        self.assert_rows(["LIMIT", "OVER"], 5)

    def test_clearing_only_date_keeps_search_and_ntu_range(self):
        self.page.set_records(
            [
                record("LAB-1", BEFORE),
                record("LAB-2", MIDNIGHT),
                record("LAB-3", MIDNIGHT, ntu=9),
                record("OTHER", MIDNIGHT),
            ]
        )
        self.bar.search_input.setText("lab")
        self.bar._on_ntu_range_applied(0, 2)
        self.select_date("2027-01-01")
        self.assert_rows(["LAB-2"], 4)
        self.bar.clear_date_btn.click()
        self.assert_rows(["LAB-1", "LAB-2"], 4)
        self.assertTrue(self.page.reset_filters_btn.isVisible())

    def test_reset_restores_all_records_and_hides_reset_button(self):
        self.page.set_records([record("A", BEFORE), record("B", MIDNIGHT, ntu=8)])
        self.bar.search_input.setText("A")
        self.bar._on_ntu_range_applied(0, 2)
        self.select_date("2027-01-01")
        self.assert_rows([], 2)
        self.page.reset_filters_btn.click()
        self.assert_rows(["A", "B"], 2)
        self.assertTrue(self.page.reset_filters_btn.isHidden())
        self.assertIsNone(self.bar.get_filter_state()["date"])

    def test_set_records_reapplies_the_date_without_mutating_the_input(self):
        self.page.set_records([record("OLD", MIDNIGHT)])
        self.select_date("2027-01-01")
        self.assert_rows(["OLD"], 1)
        incoming = [record("YESTERDAY", BEFORE), record("NEW", MIDNIGHT)]
        original = deepcopy(incoming)
        self.page.set_records(incoming)
        self.assert_rows(["NEW"], 2)
        self.bar.clear_date_btn.click()
        self.assert_rows(["YESTERDAY", "NEW"], 2)
        self.assertEqual(incoming, original)

    def test_clicking_a_filtered_row_opens_the_correct_original_utc_record(self):
        chosen = record("CHOSEN", MIDNIGHT)
        chosen["validation"]["treatment_procedure_configuration"] = {"name": "Ana Reyes"}
        original = deepcopy(chosen)
        self.page.set_records([record("EXCLUDED", BEFORE), chosen])
        self.select_date("2027-01-01")
        self.assert_rows(["CHOSEN"], 2)
        # Exercise the actual row signal without blocking on the dialog's event loop.
        with patch("app.ui.pages.history.history_page.HistoryDetailModal") as modal:
            self.row(0).click()
            modal.assert_called_once_with(original, parent=self.page)
            modal.return_value.exec.assert_called_once_with()
        self.assertEqual(chosen, original)


if __name__ == "__main__":
    unittest.main()
