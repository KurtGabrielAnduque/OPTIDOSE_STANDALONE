"""Part 2. Exercise the OptiDose History date controls without changing the PC clock.

Run from the project root with
python -m unittest discover -s tests/unit/history_part -p "test_history_filter_bar.py" -v
"""

import os
import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QDate, QEvent
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication, QLabel

from app.ui.pages.history.components.history_filter_bar import HistoryFilterBar

# Midnight in Manila falls at 16:00 UTC on the previous calendar day.
BEFORE_MIDNIGHT = datetime(2026, 12, 31, 15, 59, 59, tzinfo=UTC)
MIDNIGHT = datetime(2026, 12, 31, 16, 0, 0, tzinfo=UTC)


class HistoryFilterBarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        clock = patch("app.utils.datetime_utils._now_utc", return_value=BEFORE_MIDNIGHT)
        self.now = clock.start()
        self.addCleanup(clock.stop)
        self.bar = HistoryFilterBar()
        self.addCleanup(self.close_bar)
        self.bar.show()
        self.app.processEvents()
        self.today = self.bar.findChild(QLabel, "TodayDateValue")
        self.edit = self.bar.date_edit
        self.calendar = self.edit.calendarWidget()
        self.changes = QSignalSpy(self.bar.filters_changed)

    def close_bar(self):
        self.bar.close()
        self.bar.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_today_label_and_picker_use_the_same_manila_calendar_date(self):
        self.assertEqual(self.today.text(), "2026-12-31")
        self.assertEqual(self.today.toolTip(), "Philippine time (UTC+08:00)")
        self.assertEqual(self.edit.displayFormat(), "yyyy-MM-dd")
        self.assertEqual(self.edit.date(), QDate(2026, 12, 31))
        self.assertTrue(self.edit.calendarPopup())

    def test_initial_date_is_a_default_and_does_not_filter_history(self):
        self.assertEqual(
            self.bar.get_filter_state(),
            {"search": "", "min_ntu": None, "max_ntu": None, "date": None},
        )
        self.assertTrue(self.bar.clear_date_btn.isHidden())
        self.assertEqual(self.edit.objectName(), "DateFilterEditInactive")

    def test_clicking_already_displayed_today_activates_date_filter(self):
        # No dateChanged signal is produced when the displayed date is reselected.
        self.calendar.clicked.emit(self.edit.date())
        self.assertEqual(self.bar.get_filter_state()["date"], "2026-12-31")
        self.assertTrue(self.bar.clear_date_btn.isVisible())
        self.assertEqual(self.changes.count(), 1)

    def test_calendar_activation_also_accepts_the_displayed_date(self):
        self.calendar.activated.emit(self.edit.date())
        self.assertEqual(self.bar.get_filter_state()["date"], "2026-12-31")
        self.assertEqual(self.changes.count(), 1)

    def test_changed_date_and_calendar_confirmation_emit_only_once(self):
        selected = QDate(2026, 12, 1)
        self.edit.setDate(selected)
        self.calendar.clicked.emit(selected)
        self.calendar.activated.emit(selected)
        self.assertEqual(self.bar.get_filter_state()["date"], "2026-12-01")
        self.assertEqual(self.edit.objectName(), "DateFilterEditActive")
        self.assertEqual(self.changes.count(), 1)
        self.edit.setDate(QDate(2026, 12, 2))
        self.assertEqual(self.bar.get_filter_state()["date"], "2026-12-02")
        self.assertEqual(self.changes.count(), 2)

    def test_refresh_after_manila_midnight_moves_only_the_default_date(self):
        self.assertTrue(self.bar._today_timer.isActive())
        self.assertEqual(self.bar._today_timer.interval(), 60_000)
        self.now.return_value = MIDNIGHT
        self.bar._today_timer.timeout.emit()
        self.assertEqual(self.today.text(), "2027-01-01")
        self.assertEqual(self.edit.date(), QDate(2027, 1, 1))
        self.assertIsNone(self.bar.get_filter_state()["date"])
        self.assertEqual(self.changes.count(), 0)

    def test_refresh_preserves_an_explicit_selection_across_midnight(self):
        self.edit.setDate(QDate(2026, 12, 1))
        self.now.return_value = MIDNIGHT
        self.bar._today_timer.timeout.emit()
        self.assertEqual(self.today.text(), "2027-01-01")
        self.assertEqual(self.edit.date(), QDate(2026, 12, 1))
        self.assertEqual(self.bar.get_filter_state()["date"], "2026-12-01")
        self.assertEqual(self.changes.count(), 1)

    def test_returning_to_history_refreshes_today_without_activating_a_filter(self):
        self.bar.hide()
        self.now.return_value = MIDNIGHT
        self.bar.show()
        self.app.processEvents()
        self.assertEqual(self.today.text(), "2027-01-01")
        self.assertEqual(self.edit.date(), QDate(2027, 1, 1))
        self.assertIsNone(self.bar.get_filter_state()["date"])
        self.assertEqual(self.changes.count(), 0)

    def test_clear_restores_today_and_keeps_search_and_ntu(self):
        self.bar.search_input.setText(" SMPL-0001 ")
        self.bar._on_ntu_range_applied(0.0, 5.0)
        self.edit.setDate(QDate(2026, 12, 1))
        self.now.return_value = MIDNIGHT
        before = self.changes.count()
        self.bar.clear_date_btn.click()
        self.assertEqual(self.changes.count(), before + 1)
        self.assertEqual(self.edit.date(), QDate(2027, 1, 1))
        self.assertTrue(self.bar.clear_date_btn.isHidden())
        self.assertEqual(self.edit.objectName(), "DateFilterEditInactive")
        self.assertEqual(
            self.bar.get_filter_state(),
            {"search": "smpl-0001", "min_ntu": 0.0, "max_ntu": 5.0, "date": None},
        )

    def test_reset_all_clears_every_filter_and_emits_once(self):
        self.bar.search_input.setText("valid")
        self.bar._on_ntu_range_applied(1.0, 4.0)
        self.edit.setDate(QDate(2026, 12, 1))
        before = self.changes.count()
        self.bar.reset_all()
        self.assertEqual(self.changes.count(), before + 1)
        self.assertEqual(self.edit.date(), QDate(2026, 12, 31))
        self.assertEqual(
            self.bar.get_filter_state(),
            {"search": "", "min_ntu": None, "max_ntu": None, "date": None},
        )

    def test_today_can_be_selected_again_immediately_after_clear(self):
        self.calendar.clicked.emit(self.edit.date())
        self.bar.clear_date_btn.click()
        self.assertIsNone(self.bar.get_filter_state()["date"])
        self.calendar.clicked.emit(self.edit.date())
        self.assertEqual(self.bar.get_filter_state()["date"], "2026-12-31")
        self.assertEqual(self.changes.count(), 3)


if __name__ == "__main__":
    unittest.main()
