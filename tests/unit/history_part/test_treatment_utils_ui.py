"""OptiDose Part 5.3. Exercise the shared rules across Qt screens and the save service.

python -m unittest discover -s tests/unit/history_part -p "test_treatment_utils_ui.py" -v
"""

import math
import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QMessageBox, QPushButton

from app.mock_data.history_data import history_dashboard_data
from app.mock_data.treatment_data import (
    initial_validation_data,
    mock_assessment_readings,
    validation_result_data,
)
from app.mock_services.mock_treatment_service import build_result_payload
from app.ui.main_window import MainWindow
from app.ui.pages.dashboard.dash_board_page import DashBoardPage
from app.ui.pages.history.components.history_detail_modal import HistoryDetailModal
from app.ui.pages.history.components.ntu_range_modal import NtuRangeModal
from app.ui.pages.history.history_page import HistoryPage
from app.utils.dashboard_computations import calculate_dashboard_metrics


def record(ref, ntu):
    item = deepcopy(validation_result_data[1])
    item["sample_ref_number"] = ref
    val = item["validation"]
    trial = val["validation_trials"][0]
    trial["resulting_water_quality"]["turbidity"] = ntu
    passed = ntu <= 5.0
    trial["status"] = "passed" if passed else "failed"
    val.update(
        overall_status="validated" if passed else "not_validated",
        above_target_confirmed=not passed,
        final_validated_dosage=trial["applied_dosage"] if passed else None,
    )
    return item


class TreatmentResultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enterContext(patch(
            "app.utils.datetime_utils._now_utc", return_value=datetime(2027, 1, 1, tzinfo=UTC)
        ))

    def keep(self, widget):
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget.close)
        return widget

    def tearDown(self):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def fire(self, timer):
        self.assertTrue(timer.isActive())
        timer.stop()
        timer.timeout.emit()

    def refs(self, page):
        rows = page.history_table.rows_layout
        return [rows.itemAt(i).widget().record["sample_ref_number"] for i in range(rows.count())]

    def grid_value(self, modal, row=1):
        grid = modal.findChild(QFrame, "DetailSectionCard").layout()
        return grid.itemAtPosition(row, 2).widget().text()

    def final_label(self, page):
        widget = page.history_table.rows_layout.itemAt(0).widget()
        return widget.findChild(QLabel, "RowFinalNtu").text()

    def modal(self, page):
        state = page.filter_bar.get_filter_state()
        dialog = self.keep(NtuRangeModal(state["min_ntu"], state["max_ntu"]))
        dialog.range_applied.connect(page.filter_bar._on_ntu_range_applied)
        return dialog

    def click(self, dialog, text):
        matches = [b for b in dialog.findChildren(QPushButton) if text in b.text()]
        self.assertEqual(len(matches), 1)
        matches[0].click()

    def test_5_001_survives_treatment_warning_save_history_and_weekly_summary(self):
        window = self.keep(MainWindow())
        page, treatment = window.dosage_recommendation, window.treatment
        window._navigate_to(page)
        page.action_bar.chamber_switch.setChecked(True)
        page.action_bar.start_btn.click()
        self.fire(window.prediction_service._timer)
        page.action_bar.validate_btn.click()
        bar = treatment.action_bar
        bar.chamber_switch.setChecked(True)
        bar.start_coag_btn.click()
        self.fire(treatment._coag_timer)
        bar.chamber_switch.setChecked(True)
        bar.start_assess_btn.click()
        self.fire(treatment._extraction_timer)
        with patch.dict(mock_assessment_readings[0], turbidity=5.001):
            self.fire(treatment._assess_timer)
        self.assertEqual(treatment.stage_view.final_turb_lbl.text(), "5.001")
        self.assertIn("FAILED", treatment.stage_view.criterion_badge.text())
        self.assertIn("Final: 5.001 NTU", treatment.stage_view.comparison_lbl.text())

        with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Save) as warn:
            bar.save_btn.click()
            warn.assert_called_once()
            self.assertIn("5.001 NTU", warn.call_args.args[2])
        self.fire(treatment.treatment_service._timer)
        saved = window.history._records[-1]
        self.assertEqual(saved, window.dashboard._data[-1])
        val = saved["validation"]
        self.assertEqual(val["overall_status"], "not_validated")
        self.assertTrue(val["above_target_confirmed"])
        self.assertIsNone(val["final_validated_dosage"])
        self.assertEqual(val["validation_trials"][0]["resulting_water_quality"]["turbidity"], 5.001)

        window.history.filter_bar.search_input.setText(saved["sample_ref_number"])
        self.assertEqual(self.final_label(window.history), "5.001 NTU")
        detail = self.keep(HistoryDetailModal(saved))
        self.assertEqual(self.grid_value(detail), "5.001")
        self.assertTrue(any("5.001 NTU" in w.text() for w in detail.findChildren(QLabel)))

        metrics = calculate_dashboard_metrics([saved])
        chart = window.dashboard.operations_view.trend_chart
        point = metrics["operations"]["trendChart"][0]
        self.assertIn("5.001 NTU", chart._format_tooltip(point))
        self.assertEqual(point["result"]["tone"], "fail")
        window.dashboard._on_week_changed(point["weekKey"])
        weekly = window.dashboard.weekly_view.rows_layout.itemAt(0).widget()
        texts = [lbl.text() for lbl in weekly.findChildren(QLabel)]
        self.assertIn("5.001 NTU", texts)
        self.assertIn("FAILED", texts)

    def test_reversed_trials_select_the_same_final_reading_and_dose_everywhere(self):
        item = deepcopy(history_dashboard_data[0])
        item["validation"]["validation_trials"].reverse()
        before = deepcopy(item)
        page = self.keep(HistoryPage([item]))
        self.assertEqual(self.final_label(page), "1.20 NTU")
        page.filter_bar._on_ntu_range_applied(1.2, 1.2)
        self.assertEqual(self.refs(page), ["SMPL-0001"])
        detail = self.keep(HistoryDetailModal(item))
        self.assertEqual(self.grid_value(detail), "1.20")
        self.assertEqual(self.grid_value(detail, 2), "7.08")
        point = calculate_dashboard_metrics([item])["operations"]["trendChart"][0]
        self.assertEqual((point["latestTrialNo"], point["treatedNTU"], point["appliedDose"]),
                         (2, 1.2, 30))
        self.assertEqual(item, before)

    def test_pending_trial_is_logged_but_does_not_replace_previous_failed_trial(self):
        item = record("PENDING", 9.5)
        item["validation"]["validation_trials"].append({
            "trial_no": 2, "status": "pending", "applied_dosage": 99,
            "resulting_water_quality": {"turbidity": 0.1},
        })
        page = self.keep(HistoryPage([item]))
        self.assertEqual(self.final_label(page), "9.50 NTU")
        detail = self.keep(HistoryDetailModal(item))
        self.assertEqual(len(detail.findChildren(QFrame, "TrialLogRow")), 2)
        self.assertEqual(self.grid_value(detail), "9.50")
        point = calculate_dashboard_metrics([item])["operations"]["trendChart"][0]
        self.assertEqual(point["latestTrialNo"], 1)
        self.assertEqual(point["appliedDose"], 32)
        self.assertEqual(point["result"]["label"], "Failed")

    def test_missing_measurement_is_unavailable_and_excluded_from_compliance(self):
        item = record("MISSING", 1)
        item["validation"]["validation_trials"] = [
            None, {"trial_no": 1, "status": "passed", "resulting_water_quality": "bad"},
            {"trial_no": 2, "status": "failed", "resulting_water_quality": {"turbidity": -1}},
        ]
        page = self.keep(HistoryPage([item]))
        self.assertEqual(self.final_label(page), "--")
        self.assertEqual(self.grid_value(self.keep(HistoryDetailModal(item))), "—")
        page.filter_bar._on_ntu_range_applied(0, None)
        self.assertEqual(self.refs(page), [])
        ops = calculate_dashboard_metrics([item])["operations"]
        self.assertIsNone(ops["kpis"]["turbidityComplianceRate"])
        self.assertIsNone(ops["kpis"]["averageTreatedTurbidity"])
        self.assertEqual(ops["trendChart"][0]["result"]["tone"], "pending")

    def test_filter_presets_partition_results_including_the_next_float(self):
        samples = [
            record("ZERO", 0), record("BELOW", 4.999), record("LIMIT", 5),
            record("NEXT", math.nextafter(5.0, math.inf)), record("NEAR", 5.001),
            record("OVER", 5.01),
        ]
        page = self.keep(HistoryPage(samples))
        dialog = self.modal(page)
        self.click(dialog, "(Passed)")
        self.click(dialog, "Apply NTU")
        self.assertEqual(self.refs(page), ["ZERO", "BELOW", "LIMIT"])
        dialog = self.modal(page)
        self.click(dialog, "(Exceeded)")
        self.click(dialog, "Apply NTU")
        self.assertEqual(self.refs(page), ["NEXT", "NEAR", "OVER"])
        self.assertIn("> 5.00", page.filter_bar.ntu_range_btn.text())

    def test_reopening_exceeded_preserves_strict_minimum_until_manually_edited(self):
        page = self.keep(HistoryPage([record("LIMIT", 5), record("NEAR", 5.001)]))
        dialog = self.modal(page)
        self.click(dialog, "(Exceeded)")
        self.click(dialog, "Apply NTU")
        again = self.modal(page)
        self.assertEqual(again.min_input.text(), "5.00")
        self.assertIn("GREATER THAN", again.min_lbl.text())
        self.click(again, "Apply NTU")
        self.assertEqual(self.refs(page), ["NEAR"])
        edit = self.modal(page)
        edit.min_input.clear()
        edit.min_input.setText("5.00")
        self.click(edit, "Apply NTU")
        self.assertEqual(self.refs(page), ["LIMIT", "NEAR"])

    def test_manual_range_keeps_exact_inclusive_bounds_reopens_and_clears(self):
        page = self.keep(HistoryPage([record("A", 5), record("B", 5.001), record("C", 5.002)]))
        dialog = self.modal(page)
        dialog.min_input.setText("5.001")
        dialog.max_input.setText("5.001")
        self.assertTrue(dialog.min_input.hasAcceptableInput())
        self.click(dialog, "Apply NTU")
        self.assertEqual(self.refs(page), ["B"])
        again = self.modal(page)
        self.assertEqual(again.min_input.text(), "5.001")
        self.assertEqual(again.max_input.text(), "5.001")
        self.click(again, "Clear Range")
        self.assertEqual(self.refs(page), ["A", "B", "C"])

    def test_incomplete_or_reversed_ranges_do_not_change_filters(self):
        page = self.keep(HistoryPage([record("A", 5.001)]))
        dialog = self.modal(page)
        for low, high in ((".", ""), ("6", "5"), ("-1", ""), ("", "NaN")):
            dialog.min_input.setText(low)
            dialog.max_input.setText(high)
            self.click(dialog, "Apply NTU")
            self.assertFalse(dialog.error_lbl.isHidden())
            self.assertIsNone(page.filter_bar.get_filter_state()["min_ntu"])
            self.assertIsNone(page.filter_bar.get_filter_state()["max_ntu"])

    def test_operations_and_first_trial_use_measurements_without_rewriting_saved_fields(self):
        item = record("STALE", 5.001)
        item["validation"]["validation_trials"][0]["status"] = "passed"
        original = deepcopy(item)
        dashboard = self.keep(DashBoardPage([item]))
        kpis = dashboard.operations_view._kpi_values
        self.assertEqual(kpis["averageTreatedTurbidity"].text(), "5.001")
        metrics = calculate_dashboard_metrics([item])
        self.assertEqual(metrics["operations"]["kpis"]["turbidityComplianceRate"], 0)
        self.assertEqual(metrics["model"]["kpis"]["firstTrialPassRate"], 0)
        self.assertEqual(item, original)

    def test_save_still_rejects_reversed_trials_despite_tolerant_readers(self):
        session = deepcopy(initial_validation_data[0])
        val = session["validation"]
        val["session_started_at"] = "2026-12-21T01:45:00Z"
        val["validation_trials"] = deepcopy(validation_result_data[0]["validation"]["validation_trials"])
        val["validation_trials"].reverse()
        before = deepcopy(session)
        with self.assertRaisesRegex(ValueError, "trial sequence"):
            build_result_payload(session)
        self.assertEqual(session, before)


if __name__ == "__main__":
    unittest.main()
