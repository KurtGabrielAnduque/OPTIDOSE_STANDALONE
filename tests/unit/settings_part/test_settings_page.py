"""Run from the OptiDose project root with the existing Settings suite.

python -m unittest discover -s tests/unit/settings_part -p "test_settings_page.py" -v
"""

import os
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton

from app.mock_data.settings_payload import create_settings_payload, settings_payload
from app.ui.pages.settings.components.lab_settings_display import LabSettingsDisplay
from app.ui.pages.settings.settings_page import SettingsPage


def process_layout():
    """Let Qt finish pending resize events and remove widgets scheduled for deletion."""
    for _ in range(3):
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class SettingsPageTests(TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        if "WINDIR" in os.environ and cls.app.platformName() == "offscreen":
            fonts = Path(os.environ["WINDIR"]) / "Fonts"
            for filename in ("segoeui.ttf", "segoeuib.ttf"):
                path = fonts / filename
                if path.is_file():
                    QFontDatabase.addApplicationFont(str(path))

    def open_page(self, seed=settings_payload):
        page = SettingsPage(active_settings=deepcopy(seed))
        self.addCleanup(self.close_page, page)
        page.resize(756, 500)
        page.show()
        process_layout()
        return page

    @staticmethod
    def close_page(page):
        if page._modal is not None:
            page._modal.reject()
        page.close()
        page.deleteLater()
        process_layout()

    def submit(self, page, *, fail=False):
        service = page.settings_service
        service.fail_next_save = fail
        saved = QSignalSpy(service.configuration_saved)
        failed = QSignalSpy(service.save_failed)
        reply = failed if fail else saved
        draft = deepcopy(create_settings_payload)
        draft["name"] = "Next operator"
        page.settings_submitted.emit(draft)
        self.assertTrue(reply.count() or reply.wait(3000), "Missing expected mock service reply.")
        process_layout()
        self.assertEqual((saved.count(), failed.count()), (0, 1) if fail else (1, 0))

    def scroll_down(self, page):
        bar = page.scroll_area.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        bar.setValue(bar.maximum())
        process_layout()
        self.assertGreater(bar.value(), 0)
        return bar.value()

    def test_empty_state_has_one_creation_action(self):
        page = self.open_page(None)
        self.assertIsNone(page.display_widget)
        self.assertTrue(page.empty_state_widget.isVisible())
        for widget in (
            page.active_badge,
            page.operator_lbl,
            page.date_lbl,
            page.create_btn,
            page.scroll_area,
        ):
            self.assertFalse(widget.isVisible())
        button = page.empty_state_widget.findChild(QPushButton, "PrimaryActionBtn")
        self.assertTrue(button.isVisible())
        button.click()
        process_layout()
        self.assertTrue(page._modal.isVisible())

    def test_inactive_record_does_not_show_active_badge(self):
        page = self.open_page({**settings_payload, "is_active": False})
        self.assertTrue(page.empty_state_widget.isVisible())
        self.assertFalse(page.active_badge.isVisible())
        self.assertIsNone(page.scroll_area.widget())

    def test_initial_active_configuration_renders_exactly_once(self):
        original = LabSettingsDisplay.render_settings
        with patch.object(
            LabSettingsDisplay, "render_settings", autospec=True, side_effect=original
        ) as render:
            page = self.open_page()
            self.assertEqual(render.call_count, 1, "The display constructor already renders once.")
        self.assertIs(page.scroll_area.widget(), page.display_widget)
        self.assertEqual(len(page.display_widget.findChildren(QFrame, "SectionCard")), 3)

    def test_header_layout_at_both_window_sizes(self):
        page = self.open_page({**settings_payload, "name": "Kurt Gabriel Anduque"})
        title = page.findChild(QLabel, "PageTitle")
        self.assertEqual(title.text(), "Lab Settings")
        self.assertIsNone(page.findChild(QLabel, "PageSubtitle"))
        self.assertEqual(page.active_badge.objectName(), "ActiveBadge")
        self.assertEqual(page.active_badge.text(), "Active")
        # Approximate the remaining page width after the sidebar at 800 and 1024 px.
        for width in (532, 756):
            with self.subTest(page_width=width):
                page.resize(width, 500)
                process_layout()
                self.assertEqual(page.operator_lbl.text(), "Operator: Kurt Gabriel Anduque")
                self.assertLess(title.geometry().right(), page.active_badge.geometry().left())
                self.assertLess(title.geometry().bottom(), page.operator_lbl.geometry().top())
                self.assertLess(
                    page.operator_lbl.geometry().bottom(), page.date_lbl.geometry().top()
                )
                self.assertTrue(page.create_btn.isVisible())
                for label in (title, page.active_badge, page.operator_lbl, page.date_lbl):
                    self.assertTrue(label.isVisible())
                    self.assertFalse(label.geometry().intersects(page.create_btn.geometry()))
                    self.assertGreaterEqual(label.width(), label.minimumSizeHint().width())

    def test_long_operator_name_recovers_when_window_widens(self):
        name = "Maria Christina Angela Santos Rodriguez Dela Cruz Hernandez III"
        full = f"Operator: {name}"
        page = self.open_page({**settings_payload, "name": name})
        page.resize(532, 500)
        process_layout()
        label = page.operator_lbl
        self.assertEqual(label.textFormat(), Qt.TextFormat.PlainText)
        self.assertTrue(label.text().endswith("…"), label.text())
        self.assertEqual(label.toolTip(), full)
        self.assertEqual(label.accessibleName(), full)
        self.assertTrue(page.create_btn.isVisible())
        page.resize(label.fontMetrics().horizontalAdvance(full) + 360, 500)
        process_layout()
        self.assertEqual(label.text(), full)
        self.assertEqual(label.toolTip(), "")

    def test_philippine_time_for_utc_and_explicit_offsets(self):
        cases = {
            "2026-11-19T10:15:59.009215Z": "2026-11-19 18:15:59",
            "2026-01-04T12:00:00+08:00": "2026-01-04 12:00:00",
            "2026-12-31T16:05:00+00:00": "2027-01-01 00:05:00",
            "2026-11-19T05:15:00-05:00": "2026-11-19 18:15:00",
        }
        for stamp, expected in cases.items():
            with self.subTest(stamp=stamp):
                page = self.open_page({**settings_payload, "created_at": stamp})
                self.assertEqual(page.date_lbl.text(), f"Created: {expected}")
                self.assertEqual(page.date_lbl.toolTip(), "Philippine time (UTC+08:00)")
                self.assertEqual(page._active_settings["created_at"], stamp)

    def test_new_save_displays_local_time_and_retains_utc_in_settings(self):
        page = self.open_page({**settings_payload, "created_at": "bad-date"})
        self.assertEqual(page.date_lbl.text(), "Created: Unavailable")
        self.assertEqual(page.date_lbl.toolTip(), "")
        fixed = datetime(2026, 12, 31, 16, 5, 7, 123456, tzinfo=UTC)
        with patch("app.utils.datetime_utils._now_utc", return_value=fixed):
            self.submit(page)
        self.assertEqual(page.date_lbl.text(), "Created: 2027-01-01 00:05:07")
        self.assertEqual(page.date_lbl.toolTip(), "Philippine time (UTC+08:00)")
        saved = page.settings_service.get_active_configuration()
        self.assertEqual(saved["created_at"], "2026-12-31T16:05:07.123456Z")

    def test_missing_invalid_or_ambiguous_dates_keep_the_page_usable(self):
        seed = deepcopy(settings_payload)
        seed.pop("created_at", None)
        for stamp in (None, "", "bad-date", 1234, "2026-11-19T10:15:00", "2026-02-30T03:00:00Z"):
            with self.subTest(stamp=stamp):
                page = self.open_page(seed if stamp is None else {**seed, "created_at": stamp})
                self.assertEqual(page.date_lbl.text(), "Created: Unavailable")
                self.assertEqual(page.date_lbl.toolTip(), "")
                self.assertTrue(page.active_badge.isVisible())
                self.assertTrue(page.display_widget.isVisible())

    def test_first_save_creates_one_display_and_shows_active_information(self):
        page = self.open_page(None)
        self.submit(page)
        self.assertTrue(page.active_badge.isVisible())
        self.assertTrue(page.create_btn.isVisible())
        self.assertEqual(page.operator_lbl.text(), "Operator: Next operator")
        self.assertNotEqual(page.date_lbl.text(), "Created: Unavailable")
        self.assertFalse(page.empty_state_widget.isVisible())
        self.assertEqual(len(page.findChildren(LabSettingsDisplay)), 1)
        self.assertIs(page.scroll_area.widget(), page.display_widget)

    def test_success_reuses_display_and_returns_to_top(self):
        page = self.open_page()
        display = page.display_widget
        self.scroll_down(page)
        with patch.object(display, "render_settings", wraps=display.render_settings) as render:
            self.submit(page)
            render.assert_called_once()
        self.assertIs(page.scroll_area.widget(), display)
        self.assertEqual(page.operator_lbl.text(), "Operator: Next operator")
        self.assertEqual(page.scroll_area.verticalScrollBar().value(), 0)

    def test_failed_save_preserves_header_and_scroll_position(self):
        page = self.open_page()
        before = self.scroll_down(page)
        old_header = (page.operator_lbl.text(), page.date_lbl.text())
        self.submit(page, fail=True)
        self.assertEqual((page.operator_lbl.text(), page.date_lbl.text()), old_header)
        self.assertTrue(page.active_badge.isVisible())
        self.assertEqual(page.scroll_area.verticalScrollBar().value(), before)

    def test_cancel_preserves_scroll_and_allows_reopening(self):
        page = self.open_page()
        before = self.scroll_down(page)
        for _ in range(2):
            page.create_btn.click()
            process_layout()
            self.assertTrue(page._modal.isVisible())
            page._modal.cancel_btn.click()
            process_layout()
            self.assertIsNone(page._modal)
            self.assertEqual(page.scroll_area.verticalScrollBar().value(), before)
