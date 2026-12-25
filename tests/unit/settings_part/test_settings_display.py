"""OptiDose Settings display tests. Run from the project root.

python -m unittest discover -s tests/unit/settings_part -p "test_settings_display.py" -v

The tests use the real SettingsPage, its QSS, and the in-memory mock service.
Expected labels are written independently of the utility functions under test.
"""

import os
from copy import deepcopy
from pathlib import Path
from unittest import TestCase

from app.mock_data.settings_payload import settings_payload
from app.ui.pages.settings.components.kpi_metric_box import KpiMetricBox
from app.ui.pages.settings.components.lab_settings_display import LabSettingsDisplay
from app.ui.pages.settings.settings_page import SettingsPage
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QFontDatabase, QPalette
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFrame,
    QLabel,
    QTableWidget,
)


def process_layout():
    """Qt defers widget deletion and table resizing until it processes events."""
    for _ in range(3):
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def sample_config():
    """Use the finalized field names with a repeatable set of test values."""
    config = deepcopy(settings_payload)
    config["name"] = "Display test"
    config["is_active"] = True
    config["analysis_config"] = {"stirring_speed": 120, "stirring_duration": 60}
    config["coagulation_config"] = {
        "flash_mixing_speed": 185,
        "flash_mixing_duration": 8,
        "coagulant_dispense_timing": 5,
        "slow_mixing_configurations": [
            {"sequence_no": 1, "rpm": 85, "duration": 100},
            {"sequence_no": 2, "rpm": 45, "duration": 60},
            {"sequence_no": 3, "rpm": 30, "duration": 120},
        ],
        "settling_duration": 960,
    }
    config["concentration_config"] = {"stock_solution_volume_l": 1.0, "alum_mass_g": 2.0}
    return config


class SettingsDisplayTests(TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        # Support a standalone run on Windows as well as an existing Qt test session.
        if "WINDIR" in os.environ and cls.app.platformName() == "offscreen":
            fonts = Path(os.environ["WINDIR"]) / "Fonts"
            for filename in ("segoeui.ttf", "segoeuib.ttf"):
                path = fonts / filename
                if path.is_file():
                    QFontDatabase.addApplicationFont(str(path))

    def setUp(self):
        self.cfg = sample_config()
        self.page = SettingsPage(active_settings=deepcopy(self.cfg))
        self.addCleanup(self.close_page)
        self.page.resize(800, 500)
        self.page.show()
        process_layout()

    def close_page(self):
        self.page.close()
        self.page.deleteLater()
        process_layout()

    @property
    def display(self):
        widget = self.page.display_widget
        self.assertIsInstance(widget, LabSettingsDisplay)
        return widget

    def render(self):
        self.display.render_settings(self.cfg)
        process_layout()

    def only(self, widget_type, name):
        found = self.display.findChildren(widget_type, name)
        self.assertEqual(len(found), 1, f"Expected one visible display widget named {name!r}.")
        self.assertTrue(found[0].isVisible(), f"{name} is hidden.")
        return found[0]

    def summary(self, name):
        return self.only(QLabel, name).text().strip()

    def metrics(self, section):
        for card in self.display.findChildren(QFrame, "SectionCard"):
            title = card.findChild(QLabel, "SectionTitle")
            if title and title.text() == section:
                return [
                    (box.title_lbl.text().casefold(), box.value_lbl.text(), box.unit_lbl.text())
                    for box in card.findChildren(KpiMetricBox)
                    if box.isVisible()
                ]
        self.fail(f"Missing section {section!r}.")

    def test_three_configuration_cards(self):
        titles = [title.text() for title in self.display.findChildren(QLabel, "SectionTitle")]
        self.assertCountEqual(
            titles, ["Analysis Configuration", "Coagulation Process", "Stock Solution"]
        )
        self.assertEqual(len(self.display.findChildren(QFrame, "SectionCard")), 3)

    def test_analysis_speed_duration_and_units(self):
        self.assertCountEqual(
            self.metrics("Analysis Configuration"),
            [("stirring speed", "120", "RPM"), ("stirring duration", "60", "sec")],
        )

    def test_flash_values_and_settling_duration(self):
        self.assertCountEqual(
            self.metrics("Coagulation Process"),
            [
                ("speed", "185", "RPM"),
                ("duration", "8", "sec"),
                ("dispense start time", "5", "sec"),
                ("duration", "960 sec (16 min)", ""),
            ],
        )

    def test_dispensing_window_and_boundary_values(self):
        for start, remaining in [(5, 3), (0, 8), (7, 1)]:
            with self.subTest(start=start):
                self.cfg["coagulation_config"]["coagulant_dispense_timing"] = start
                self.render()
                self.assertEqual(
                    self.summary("RemainingDispenseLabel"),
                    f"Available Dispensing Time = {remaining} sec",
                )

    def test_sequence_headers_and_cells(self):
        table = self.only(QTableWidget, "SequenceTable")
        self.assertEqual((table.rowCount(), table.columnCount()), (3, 3))
        self.assertEqual(
            [table.horizontalHeaderItem(i).text() for i in range(3)],
            ["Sequence No.", "Speed (RPM)", "Duration (sec)"],
        )
        expected = [
            ("Sequence 1", "85", "100"),
            ("Sequence 2", "45", "60"),
            ("Sequence 3", "30", "120"),
        ]
        for row, values in enumerate(expected):
            for col, text in enumerate(values):
                cell = table.item(row, col)
                self.assertIsNotNone(cell, f"Missing sequence cell at ({row}, {col}).")
                self.assertEqual(cell.text(), text)
                self.assertEqual(cell.textAlignment(), Qt.AlignmentFlag.AlignCenter.value)

    def test_sequence_table_is_read_only(self):
        table = self.only(QTableWidget, "SequenceTable")
        self.assertEqual(table.editTriggers(), QAbstractItemView.EditTrigger.NoEditTriggers)
        self.assertEqual(table.selectionMode(), QAbstractItemView.SelectionMode.NoSelection)

    def test_one_three_and_twelve_rows_fit_without_nested_scrolling(self):
        # Inspect real viewport geometry after applying QSS. Avoid hard-coded pixel heights.
        for count in (1, 3, 12):
            with self.subTest(rows=count):
                self.cfg["coagulation_config"]["slow_mixing_configurations"] = [
                    {"sequence_no": i, "rpm": 90 - i, "duration": 30} for i in range(1, count + 1)
                ]
                self.render()
                table = self.only(QTableWidget, "SequenceTable")
                self.assertEqual(table.rowCount(), count)
                self.assertEqual(
                    table.verticalScrollBar().maximum(), 0, "Table scrolls internally."
                )
                self.assertEqual(table.horizontalScrollBar().maximum(), 0)
                self.assertGreaterEqual(
                    table.viewport().height(),
                    table.verticalHeader().length(),
                    "The last row is clipped. Check AdjustToContents and the vertical size policy.",
                )
                self.assertEqual(table.item(count - 1, 0).text(), f"Sequence {count}")

    def test_total_slow_mixing_duration(self):
        self.assertEqual(
            self.summary("TotalSlowDuration"), "Total Slow Mixing Duration = 280 sec (4 min 40 sec)"
        )

    def test_overall_duration_counts_flash_only_once(self):
        # 8 + 280 + 960 = 1248. Changing raw stirring or dispense start cannot add time.
        expected = "Overall Treatment Duration = 1,248 sec (20 min 48 sec)"
        self.assertEqual(self.summary("OverallTreatmentTime"), expected)
        self.cfg["analysis_config"]["stirring_duration"] = 300
        self.cfg["coagulation_config"]["coagulant_dispense_timing"] = 0
        self.render()
        self.assertEqual(self.summary("OverallTreatmentTime"), expected)

    def test_stock_captions_units_and_two_decimal_places(self):
        self.assertCountEqual(
            self.metrics("Stock Solution"),
            [("final stock solution volume", "1.00", "L"), ("aluminum sulfate mass", "2.00", "g")],
        )

    def test_stock_concentration_label_and_units(self):
        self.assertEqual(
            self.summary("StockConcentration"),
            "Calculated Stock Solution Concentration = 2.00 g/L (2.00 mg/mL)",
        )

    def test_stock_rounding_and_dilute_values(self):
        for volume, mass, expected in [
            (2.0, 2.01, "1.01"),
            (1.5, 5.0, "3.33"),
            (100000.0, 0.01, "0.00000010"),
        ]:
            with self.subTest(volume=volume, mass=mass):
                self.cfg["concentration_config"] = {
                    "stock_solution_volume_l": volume,
                    "alum_mass_g": mass,
                }
                self.render()
                self.assertEqual(
                    self.summary("StockConcentration"),
                    f"Calculated Stock Solution Concentration = {expected} g/L ({expected} mg/mL)",
                )

    def test_render_does_not_mutate_saved_data(self):
        before = deepcopy(self.cfg)
        self.render()
        self.assertEqual(self.cfg, before)

    def test_refresh_replaces_old_cards_and_values(self):
        self.cfg["analysis_config"]["stirring_speed"] = 77
        self.cfg["coagulation_config"]["slow_mixing_configurations"] = [
            {"sequence_no": 1, "rpm": 29, "duration": 45}
        ]
        self.cfg["coagulation_config"]["settling_duration"] = 60
        self.cfg["concentration_config"] = {"stock_solution_volume_l": 2.5, "alum_mass_g": 10.0}
        self.render()
        self.render()
        self.assertEqual(len(self.display.findChildren(QFrame, "SectionCard")), 3)
        self.assertIn(("stirring speed", "77", "RPM"), self.metrics("Analysis Configuration"))
        self.assertEqual(self.only(QTableWidget, "SequenceTable").rowCount(), 1)
        self.assertEqual(self.summary("TotalSlowDuration"), "Total Slow Mixing Duration = 45 sec")
        self.assertEqual(
            self.summary("OverallTreatmentTime"),
            "Overall Treatment Duration = 113 sec (1 min 53 sec)",
        )
        self.assertTrue(self.summary("StockConcentration").endswith("4.00 g/L (4.00 mg/mL)"))

    def create_request(self):
        keys = ("name", "analysis_config", "coagulation_config", "concentration_config")
        return {key: deepcopy(self.cfg[key]) for key in keys}

    def test_display_refreshes_after_mock_save(self):
        service = self.page.settings_service
        saved = QSignalSpy(service.configuration_saved)
        draft = self.create_request()
        draft["name"] = "Second operator"
        draft["coagulation_config"]["flash_mixing_duration"] = 12
        draft["concentration_config"]["alum_mass_g"] = 7.5
        self.page.settings_submitted.emit(draft)
        self.assertTrue(saved.count() or saved.wait(2500), "The mock did not confirm the save.")
        process_layout()
        self.assertEqual(saved.count(), 1)
        self.assertIn("Second operator", self.page.operator_lbl.text())
        self.assertEqual(
            self.summary("RemainingDispenseLabel"), "Available Dispensing Time = 7 sec"
        )
        self.assertTrue(self.summary("StockConcentration").endswith("7.50 g/L (7.50 mg/mL)"))

    def test_display_keeps_previous_values_on_mock_failure(self):
        service = self.page.settings_service
        service.fail_next_save = True
        failed = QSignalSpy(service.save_failed)
        draft = self.create_request()
        draft["concentration_config"]["alum_mass_g"] = 7.5
        self.page.settings_submitted.emit(draft)
        self.assertTrue(failed.count() or failed.wait(2500), "The mock did not signal the failure.")
        process_layout()
        self.assertTrue(self.summary("StockConcentration").endswith("2.00 g/L (2.00 mg/mL)"))

    def test_display_summary_styles(self):
        # Verify the applied style, including the spelling of the QSS selectors.
        for name in (
            "RemainingDispenseLabel",
            "TotalSlowDuration",
            "OverallTreatmentTime",
            "StockConcentration",
        ):
            with self.subTest(label=name):
                label = self.only(QLabel, name)
                self.assertEqual(
                    self.colors(label),
                    ("#000000", "#ffffff"),
                    f"Check the spelling and colors of QLabel#{name} in settings_page_style.qss.",
                )
                self.assertTrue(label.font().bold(), f"{name} should use the bold summary style.")

    @staticmethod
    def colors(label):
        palette = label.palette()
        return (
            palette.color(QPalette.ColorRole.Window).name(),
            palette.color(QPalette.ColorRole.WindowText).name(),
        )

    def test_modal_preview_text_colors(self):
        # The modal and display share a StockConcentration object name.
        self.page.create_btn.click()
        modal = self.page._modal
        self.assertIsNotNone(modal)
        self.addCleanup(modal.reject)
        modal.flash_dur_input.setText("8")
        modal.dispense_timing_input.setText("5")
        modal.stock_solution_volume_input.setText("1.00")
        modal.alum_mass_input.setText("2.00")
        process_layout()
        labels = (modal.available_time_label, modal.stock_concentration_label)
        for label in labels:
            self.assertEqual(
                self.colors(label),
                ("#000000", "#ffffff"),
                f"{label.objectName()} should be white on black. "
                "Check value.setStyleSheet() in _add_preview_row().",
            )
        modal.dispense_timing_input.setText("8")
        modal.stock_solution_volume_input.setText("0")
        process_layout()
        for label in labels:
            self.assertTrue(label.property("invalid"))
            self.assertEqual(self.colors(label), ("#fafafa", "#dd2727"))
