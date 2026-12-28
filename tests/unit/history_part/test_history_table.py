"""Part 3 of OptiDose History. Check what the Qt table actually displays.

Run from the project root with
python -m unittest discover -s tests/unit/history_part -p "test_history_table.py" -v
"""

import os
import unittest
from copy import deepcopy

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication, QLabel

from app.mock_data.history_data import history_dashboard_data
from app.ui.pages.history.components.history_table import HistoryTable


def make_record(stamp):
    return {
        "sample_ref_number": "TEST-001",
        "raw_water_quality": {"turbidity": 75},
        "recommendation": {"predicted_dosage": 28},
        "validation": {
            "session_started_at": stamp,
            "final_validated_dosage": 30,
            "overall_status": "validated",
            "validation_trials": [{"trial_no": 1, "resulting_water_quality": {"turbidity": 1.2}}],
        },
    }


class HistoryTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.table = HistoryTable()
        self.addCleanup(self.close_table)
        self.table.resize(1100, 500)
        self.table.show()

    def close_table(self):
        self.table.close()
        self.table.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def row(self, index=0):
        item = self.table.rows_layout.itemAt(index)
        self.assertIsNotNone(item, f"Missing row at index {index}")
        return item.widget()

    def date_label(self, index=0):
        label = self.row(index).findChild(QLabel, "RowDateText")
        self.assertIsNotNone(label, "Keep the RowDateText object name for the stylesheet")
        return label

    def test_all_twenty_sessions_show_the_original_manila_times(self):
        records = deepcopy(history_dashboard_data)
        self.table.populate(records)
        self.assertEqual(self.table.rows_layout.count(), 20)
        for index, record in enumerate(records):
            sample = record["sample_ref_number"]
            with self.subTest(sample=sample):
                self.assertEqual(self.row(index).findChild(QLabel, "RowSampleId").text(), sample)
                # SMPL-0019 is the evening session on Dec 1, not a Dec 19 session.
                expected = (
                    "2026-12-01 19:45:00"
                    if sample == "SMPL-0019"
                    else f"2026-12-{sample[-2:]} 09:45:00"
                )
                self.assertEqual(self.date_label(index).text(), expected)

    def test_session_started_at_is_the_time_shown_with_zone_tooltip(self):
        record = make_record("2026-12-01T01:45:07.999999Z")
        record["validation"]["validated_at"] = "2026-12-01T03:15:00Z"
        self.table.populate([record])
        self.assertEqual(self.date_label().text(), "2026-12-01 09:45:07")
        self.assertEqual(self.date_label().toolTip(), "Philippine time (UTC+08:00)")

    def test_manila_midnight_changes_the_day_and_year(self):
        self.table.populate(
            [
                make_record("2026-12-31T15:59:59Z"),
                make_record("2026-12-31T16:00:00Z"),
            ]
        )
        self.assertEqual(self.date_label(0).text(), "2026-12-31 23:59:59")
        self.assertEqual(self.date_label(1).text(), "2027-01-01 00:00:00")

    def test_equivalent_offsets_do_not_add_eight_hours_twice(self):
        for stamp in (
            "2026-12-01T11:45:00Z",
            "2026-12-01T11:45:00+00:00",
            "2026-12-01T19:45:00+08:00",
            "2026-12-01T06:45:00-05:00",
        ):
            with self.subTest(stamp=stamp):
                self.table.populate([make_record(stamp)])
                self.assertEqual(self.date_label().text(), "2026-12-01 19:45:00")

    def test_missing_session_start_has_no_time_or_timezone_tooltip(self):
        record = make_record(None)
        del record["validation"]["session_started_at"]
        self.table.populate([record, make_record(None), make_record(""), make_record("  ")])
        for index in range(4):
            with self.subTest(index=index):
                self.assertEqual(self.date_label(index).text(), "Unavailable")
                self.assertEqual(self.date_label(index).toolTip(), "")

    def test_invalid_or_timezone_free_input_never_appears_as_a_session_time(self):
        for stamp in ("bad-date", "2026-02-30T00:00:00Z", "2026-12-01", "2026-12-01T09:45:00", 123):
            with self.subTest(stamp=stamp):
                self.table.populate([make_record(stamp)])
                self.assertEqual(self.date_label().text(), "Unavailable")
                self.assertEqual(self.date_label().toolTip(), "")

    def test_invalid_time_does_not_prevent_the_next_row_from_rendering(self):
        self.table.populate([make_record("bad-date"), make_record("2026-12-01T01:45:00Z")])
        self.assertEqual(self.date_label(0).text(), "Unavailable")
        self.assertEqual(self.date_label(1).text(), "2026-12-01 09:45:00")

    def test_repopulating_preserves_utc_and_does_not_shift_time(self):
        record = make_record("2026-12-01T01:45:00Z")
        original = deepcopy(record)
        for _ in range(3):
            self.table.populate([record])
            self.assertEqual(self.table.rows_layout.count(), 1)
            self.assertEqual(self.date_label().text(), "2026-12-01 09:45:00")
            self.assertEqual(record, original)

    def test_click_sends_the_selected_record_with_its_original_utc_timestamp(self):
        records = deepcopy(history_dashboard_data[:2])
        expected = deepcopy(records[1])
        selected = QSignalSpy(self.table.record_selected)
        self.table.populate(records)
        self.row(1).click()
        self.assertEqual(selected.count(), 1)
        self.assertEqual(selected.at(0)[0], expected)

    def test_missing_or_malformed_raw_turbidity_does_not_break_the_row(self):
        for value in (None, "", "bad reading"):
            with self.subTest(value=value):
                record = make_record("2026-12-01T01:45:00Z")
                record["raw_water_quality"]["turbidity"] = value
                self.table.populate([record])
                self.assertEqual(self.row().layout().itemAt(2).widget().text(), "--")
                self.assertEqual(self.date_label().text(), "2026-12-01 09:45:00")

    def test_zero_raw_ntu_and_other_metrics_keep_their_formatting(self):
        record = make_record("2026-12-01T01:45:00Z")
        record["raw_water_quality"]["turbidity"] = 0
        self.table.populate([record])
        row = self.row()
        metrics = [row.layout().itemAt(i).widget().text() for i in range(2, 6)]
        self.assertEqual(metrics, ["0.00 NTU", "28.00 mg/L", "30.00 mg/L", "1.20 NTU"])
        self.assertEqual(row.findChild(QLabel, "StatusBadgeValid").text(), "VALIDATED")

    def test_empty_table_can_show_records_again(self):
        self.table.populate([])
        self.assertTrue(self.table.empty_lbl.isVisible())
        self.assertTrue(self.table.scroll_area.isHidden())
        self.table.populate([make_record("2026-12-01T01:45:00Z")])
        self.assertTrue(self.table.empty_lbl.isHidden())
        self.assertTrue(self.table.scroll_area.isVisible())
        self.assertEqual(self.date_label().text(), "2026-12-01 09:45:00")


if __name__ == "__main__":
    unittest.main()
