"""OptiDose 5.5. Dashboard regression tests using copies of saved sessions.

python -m unittest discover -s tests/unit/history_part -p "test_dashboard_consistency.py" -v
"""

import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime
from unittest.mock import patch

from app.mock_data.history_data import history_dashboard_data
from app.mock_data.treatment_data import (
    mock_assessment_readings,
    validation_result_data,
)
from app.ui.main_window import MainWindow
from app.ui.pages.dashboard.dash_board_page import DashBoardPage
from app.utils.dashboard_computations import calculate_dashboard_metrics, format_dose
from app.utils.history_utils import HistoryResult
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt
from PySide6.QtGui import QPainter
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QLabel, QToolTip


def sample(n):
    return deepcopy(history_dashboard_data[n - 1])


def trials(record):
    return record["validation"]["validation_trials"]


def metrics(*items):
    return calculate_dashboard_metrics(list(items))


def row_for(record):
    return metrics(record)["operations"]["trendChart"][0]


class DashboardMetricTests(unittest.TestCase):
    def test_history_and_both_treatment_examples_agree_without_mutation(self):
        data = deepcopy(history_dashboard_data + validation_result_data)
        report = calculate_dashboard_metrics(data)
        rows = {r["sampleId"]: r for r in report["operations"]["trendChart"]}
        self.assertEqual(len(rows), 22)
        for item in data:
            result = HistoryResult.from_record(item)
            row = rows[item["sample_ref_number"]]
            self.assertEqual(row["predictedDose"], result.predicted_dose)
            self.assertEqual(row["appliedDose"], result.applied_dose)
            self.assertEqual(row["validatedDose"], result.validated_dose)
            self.assertEqual(row["treatedNTU"], result.final_ntu)
            self.assertEqual(row["statusLabel"], result.status_label)
        self.assertEqual(data, history_dashboard_data + validation_result_data)

    def test_default_denominators_reconcile_with_twenty_sessions(self):
        report = calculate_dashboard_metrics(history_dashboard_data)
        self.assertEqual(
            report["operations"]["counts"], {"applied": 20, "measured": 20, "passed": 18}
        )
        self.assertEqual(
            report["model"]["counts"],
            {"tested": 20, "firstPassed": 11, "pairs": 18, "trials": 34, "trialSessions": 20},
        )
        groups = report["model"]["turbidityGroups"]
        self.assertEqual([g["sessionCount"] for g in groups], [8, 7, 5])
        self.assertEqual([g["pairCount"] for g in groups], [8, 7, 3])
        self.assertAlmostEqual(groups[-1]["averageDoseOffset"], 2)
        self.assertAlmostEqual(groups[-1]["averageAdditionalTrials"], 1.8)

    def test_above_target_confirmation_does_not_validate_an_applied_dose(self):
        record = sample(9)
        report = metrics(record)
        row = report["weekly"]["rows"][0]
        self.assertEqual((row["predictedDose"], row["appliedDose"]), (78, 82))
        self.assertEqual(row["treatedNTU"], 9.5)
        self.assertEqual(row["trialCount"], 3)
        self.assertEqual(row["statusLabel"], "NOT VALIDATED")
        self.assertEqual(row["result"]["tone"], "fail")
        self.assertIn("operator confirmed", row["outcomeNote"])
        self.assertEqual(report["operations"]["kpis"]["averageAppliedDose"], 82)
        self.assertIsNone(row["validatedDose"])
        self.assertIsNone(row["doseOffset"])
        self.assertIsNone(report["model"]["kpis"]["averageDoseDifference"])

    def test_stray_dose_in_nonvalidated_record_cannot_change_pair_average(self):
        record = sample(9)
        for status in ("not_validated", "in_progress", "completed", "unrecognized", None):
            with self.subTest(status=status):
                record["validation"].update(overall_status=status, final_validated_dosage=999)
                model = metrics(sample(1), record)["model"]
                self.assertIsNone(model["doseChart"][1]["validatedDose"])
                self.assertEqual(model["kpis"]["averageDoseDifference"], 2)
                self.assertEqual(model["counts"]["pairs"], 1)

    def test_missing_recommendation_uses_explicit_choice_only(self):
        record = sample(9)
        record.pop("recommendation")
        self.assertEqual(row_for(record)["predictedDose"], 78)
        record.pop("selected_for_validation")
        self.assertIsNone(row_for(record)["predictedDose"])
        self.assertIsNone(metrics(record)["model"]["kpis"]["firstTrialPassRate"])

    def test_trial_one_after_a_dose_adjustment_is_still_an_operational_result(self):
        record = sample(2)
        trials(record)[0]["applied_dosage"] += 0.001
        report = metrics(record)
        self.assertEqual(report["operations"]["kpis"]["turbidityComplianceRate"], 100)
        self.assertEqual(report["model"]["counts"]["tested"], 0)
        self.assertIsNone(report["model"]["kpis"]["firstTrialPassRate"])
        self.assertIsNone(report["model"]["turbidityGroups"][0]["firstTrialPassRate"])
        self.assertEqual(report["model"]["kpis"]["averageTrialsPerSession"], 1)

    def test_missing_or_different_first_trial_chemical_is_unverified(self):
        for chemical in (None, "", "PACL"):
            record = sample(1)
            trials(record)[0]["applied_chemical"] = chemical
            model = metrics(record, sample(2))["model"]
            self.assertEqual(model["counts"]["tested"], 1)
            self.assertEqual(model["kpis"]["firstTrialPassRate"], 100)

    def test_first_trial_cannot_credit_an_unsupported_prediction(self):
        record = sample(2)
        record["recommendation"]["treatment_supported"] = False
        self.assertEqual(metrics(record)["model"]["counts"]["tested"], 0)

    def test_reversed_order_and_pending_retests_keep_one_completed_retest(self):
        record = sample(1)
        log = trials(record)
        log.reverse()
        log.extend(
            [
                None,
                {
                    "trial_no": 3,
                    "status": "pending",
                    "applied_dosage": 777,
                    "resulting_water_quality": {"turbidity": 0.1},
                },
            ]
        )
        report = metrics(record)
        row = report["weekly"]["rows"][0]
        self.assertEqual(
            (row["latestTrialNo"], row["appliedDose"], row["treatedNTU"]), (2, 30, 1.2)
        )
        self.assertEqual(row["trialCount"], 2)
        self.assertEqual(report["model"]["kpis"]["firstTrialPassRate"], 0)
        self.assertEqual(report["model"]["turbidityGroups"][1]["averageAdditionalTrials"], 1)

    def test_duplicate_first_trial_is_ambiguous_regardless_of_input_order(self):
        record = sample(1)
        duplicate = deepcopy(trials(record)[0])
        duplicate["resulting_water_quality"]["turbidity"] = 0
        trials(record).append(duplicate)
        for _ in range(2):
            report = metrics(record)
            self.assertEqual(report["model"]["counts"]["tested"], 0)
            self.assertEqual(report["model"]["counts"]["trials"], 1)
            self.assertEqual(report["weekly"]["rows"][0]["latestTrialNo"], 2)
            trials(record).reverse()

    def test_duplicate_final_trial_does_not_supply_a_dose_or_measurement(self):
        record = sample(9)
        trials(record).append(deepcopy(trials(record)[-1]))
        row = row_for(record)
        self.assertIsNone(row["appliedDose"])
        self.assertIsNone(row["treatedNTU"])
        self.assertEqual(row["trialCount"], 2)
        self.assertEqual(row["result"]["tone"], "pending")

    def test_missing_trial_one_is_never_replaced_by_trial_two(self):
        record = sample(1)
        trials(record).pop(0)
        report = metrics(record)
        self.assertEqual(report["model"]["counts"]["tested"], 0)
        self.assertEqual(report["operations"]["kpis"]["turbidityComplianceRate"], 100)
        self.assertEqual(report["model"]["turbidityGroups"][1]["averageAdditionalTrials"], 1)

    def test_no_completed_trials_do_not_dilute_means(self):
        record = sample(9)
        record["validation"]["validation_trials"] = [{"trial_no": 1, "status": "pending"}]
        report = metrics(record, sample(1))
        self.assertEqual(report["operations"]["kpis"]["totalSessions"], 2)
        self.assertEqual(report["operations"]["kpis"]["averageAppliedDose"], 30)
        self.assertEqual(report["model"]["kpis"]["averageTrialsPerSession"], 2)
        self.assertIsNone(report["model"]["turbidityGroups"][2]["averageAdditionalTrials"])
        self.assertIsNone(metrics(record)["model"]["kpis"]["averageTrialsPerSession"])

    def test_invalid_dose_can_still_have_a_real_zero_turbidity(self):
        record = sample(2)
        trials(record)[0]["resulting_water_quality"]["turbidity"] = 0
        for value in (False, 0, -1, "bad", "NaN", "inf"):
            trials(record)[0]["applied_dosage"] = value
            record["recommendation"]["predicted_dosage"] = value
            record["validation"]["final_validated_dosage"] = value
            report = metrics(record)
            self.assertEqual(
                report["operations"]["counts"], {"passed": 1, "measured": 1, "applied": 0}
            )
            self.assertEqual(report["operations"]["kpis"]["averageTreatedTurbidity"], 0)
            self.assertIsNone(report["operations"]["kpis"]["averageAppliedDose"])
            self.assertFalse(report["model"]["hasDoseData"])

    def test_raw_turbidity_group_boundaries_and_invalid_values(self):
        data = [sample(1) for _ in range(8)]
        for item, value in zip(
            data, (0, 199.99, "200", 499.999, 500, -1, False, None), strict=True
        ):
            item["raw_water_quality"]["turbidity"] = value
        report = calculate_dashboard_metrics(data)
        groups = report["model"]["turbidityGroups"]
        self.assertEqual([g["sessionCount"] for g in groups], [2, 2, 1])
        raw = report["operations"]["rawWaterConditions"][0]
        self.assertEqual((raw["min"], raw["max"]), (0, 500))
        self.assertAlmostEqual(raw["average"], (199.99 + 200 + 499.999 + 500) / 5)

    def test_signed_offsets_do_not_cancel_in_absolute_difference(self):
        report = metrics(sample(1), sample(7))
        self.assertEqual([r["doseOffset"] for r in report["model"]["doseChart"]], [2, -2])
        self.assertEqual(report["model"]["kpis"]["averageDoseDifference"], 2)
        self.assertEqual(report["model"]["turbidityGroups"][1]["averageDoseOffset"], 0)

    def test_display_rounds_only_after_dose_subtraction(self):
        record = sample(1)
        record["recommendation"]["predicted_dosage"] = 28.11
        record["validation"]["final_validated_dosage"] = 28.115
        self.assertEqual(row_for(record)["doseOffset"], 0.005)
        self.assertEqual(format_dose(0.005, signed=True), "+0.0050")
        self.assertEqual(format_dose(-2.015, signed=True), "-2.02")
        self.assertEqual(format_dose(0, signed=True), "0.00")
        self.assertEqual(format_dose(None), "—")

    def test_legacy_and_malformed_nested_fields_do_not_block_good_records(self):
        bad = {"validation": "bad", "raw_water_quality": [1], "recommendation": 42}
        legacy = sample(1)
        legacy["raw_water_quality"] = {"pH": "7.35"}
        report = metrics(None, bad, legacy)
        self.assertEqual(report["operations"]["kpis"]["totalSessions"], 2)
        self.assertEqual(report["operations"]["rawWaterConditions"][1]["average"], 7.35)
        self.assertEqual(report["weekly"]["undatedCount"], 1)
        self.assertEqual(report["weekly"]["rows"][0]["sampleId"], "SMPL-0001")


class DashboardWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enterContext(
            patch(
                "app.utils.datetime_utils._now_utc", return_value=datetime(2027, 1, 2, tzinfo=UTC)
            )
        )
        self.page = DashBoardPage()
        self.addCleanup(self.page.deleteLater)
        self.addCleanup(self.page.close)
        self.week = self.page.weekly_view
        self.ops = self.page.operations_view
        self.model = self.page.model_view

    def tearDown(self):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def show_tab(self, index, width=756):
        self.page.resize(width, 576)
        self.page.show()
        self.page.tab_group.button(index).click()
        for _ in range(3):
            self.app.processEvents()

    def test_cards_show_the_records_used_by_each_rate(self):
        self.assertEqual(self.ops._kpi_values["averageAppliedDose"].text(), "40.15")
        self.assertEqual(self.ops._kpi_values["turbidityComplianceRate"].text(), "90.0%")
        self.assertIn("18 of 20", self.ops.kpis.captions["turbidityComplianceRate"].text())
        self.assertIn("11 of 20", self.model.kpis.captions["firstTrialPassRate"].text())
        self.assertIn(
            "18 validated pairs", self.model.kpis.captions["averageDoseDifference"].text()
        )
        self.assertIn(
            "34 completed trials", self.model.kpis.captions["averageTrialsPerSession"].text()
        )
        self.assertEqual(self.model._kpi_values["averageDoseDifference"].text(), "1.11")

    def test_tooltip_keeps_applied_and_validated_values_distinct(self):
        row = row_for(sample(9))
        text = self.model.dose_chart._format_tooltip(row)
        self.assertIn("78.00 mg/L", text)
        self.assertIn("82.00 mg/L", text)
        self.assertIn("Validated dose: <b>—</b>", text)
        self.assertIn("Dose offset: <b>—</b>", text)
        self.assertIn("NOT VALIDATED", text)
        self.assertIn("Trial 3", self.ops.trend_chart._format_tooltip(row))

    def test_both_tooltips_escape_sample_references(self):
        record = sample(1)
        record["sample_ref_number"] = "<b>X</b> & Y"
        for chart in (self.ops.trend_chart, self.model.dose_chart):
            self.assertIn("&lt;b&gt;X&lt;/b&gt; &amp; Y", chart._format_tooltip(row_for(record)))

    def test_dose_chart_has_only_one_point_for_each_unvalidated_sample(self):
        self.show_tab(1)
        chart = self.model.dose_chart
        chart.grab()
        ids = [r["sampleId"] for _, r in chart._point_coords]
        self.assertEqual(len(ids), 38)
        self.assertEqual(ids.count("SMPL-0009"), 1)
        self.assertEqual(ids.count("SMPL-0019"), 1)
        self.assertEqual(ids.count("SMPL-0001"), 2)

    def test_dose_lines_use_strokes_without_a_filled_polygon(self):
        self.show_tab(1)
        observed = []

        class RecordingPainter(QPainter):
            def drawPath(self, path):
                observed.append(self.brush().style())
                super().drawPath(path)

        with patch("app.ui.pages.dashboard.components.dashboard_charts.QPainter", RecordingPainter):
            self.model.dose_chart.grab()
        self.assertGreaterEqual(len(observed), 2)
        self.assertTrue(all(style == Qt.BrushStyle.NoBrush for style in observed))

    def test_refresh_to_empty_clears_old_chart_points_and_card_values(self):
        for index, chart in enumerate((self.ops.trend_chart, self.model.dose_chart)):
            self.show_tab(index)
            chart.grab()
            self.assertTrue(chart._point_coords)
        self.page.set_data([])
        for chart in (self.ops.trend_chart, self.model.dose_chart):
            self.assertEqual(chart._point_coords, [])
            self.assertIsNone(chart._hovered_idx)
        self.assertEqual(self.ops._kpi_values["totalSessions"].text(), "0")
        self.assertEqual(self.model._kpi_values["averageTrialsPerSession"].text(), "—")
        self.assertFalse(self.week.empty_lbl.isHidden())
        self.assertEqual(self.week.rows_layout.count(), 0)

    def test_tapping_a_point_uses_the_selected_sample(self):
        self.page.set_data([sample(9)])
        self.show_tab(0)
        chart = self.ops.trend_chart
        chart.grab()
        point = chart._point_coords[0][0]
        with patch.object(QToolTip, "showText") as show:
            QTest.mouseClick(chart, Qt.MouseButton.LeftButton, pos=point.toPoint())
            self.assertTrue(show.called)
            self.assertIn("SMPL-0009", show.call_args.args[1])

    def test_week_follows_new_data_until_operator_selects_a_week(self):
        self.assertEqual(self.week.week_combo.currentData(), "2026-12-14")
        self.page.set_data(history_dashboard_data + validation_result_data)
        self.assertEqual(self.week.week_combo.currentData(), "2026-12-21")
        self.assertEqual(self.week.rows_layout.count(), 2)
        self.week.week_combo.setCurrentIndex(self.week.week_combo.findData("2026-12-07"))
        self.page.set_data([sample(1), sample(9)])
        self.assertEqual(self.week.week_combo.currentData(), "2026-12-07")
        self.page.set_data([sample(1)])
        self.assertEqual(self.week.week_combo.currentData(), "2026-12-07")
        self.assertEqual(self.week.rows_layout.count(), 0)
        self.week.latest_btn.click()
        self.assertEqual(self.week.week_combo.currentData(), "2026-11-30")
        self.assertFalse(self.week.latest_btn.isEnabled())
        self.page.set_data([sample(9)])
        self.assertEqual(self.week.week_combo.currentData(), "2026-12-07")

    def test_week_change_emits_once_without_resetting_charts(self):
        chart = self.ops.trend_chart
        before = chart._rows
        spy = QSignalSpy(self.week.week_changed)
        self.week.week_combo.setCurrentIndex(self.week.week_combo.findData("2026-12-07"))
        self.assertEqual(spy.count(), 1)
        self.assertIs(chart._rows, before)
        self.assertEqual(self.ops._kpi_values["totalSessions"].text(), "20")
        self.assertEqual(self.week.rows_layout.count(), 7)

    def test_weekly_row_distinguishes_measurement_and_saved_status(self):
        self.page.set_data([sample(9)])
        frame = self.week.rows_layout.itemAt(0).widget()
        values = [lbl.text() for lbl in frame.findChildren(QLabel)]
        self.assertIn("82.00 mg/L", values)
        self.assertIn("9.50 NTU", values)
        self.assertIn("FAILED", values)
        self.assertIn("NOT VALIDATED", frame.toolTip())
        self.assertIn("Duration: 01:30:00", frame.toolTip())
        self.assertIn("operator confirmed", frame.toolTip())

    def test_missing_dose_has_no_unit_and_unknown_date_is_explained(self):
        item = sample(1)
        trials(item)[1]["applied_dosage"] = None
        self.page.set_data([item, {"sample_ref_number": "OLD"}])
        self.assertIn("Undated records excluded: 1", self.week.count_sub_lbl.text())
        frame = self.week.rows_layout.itemAt(0).widget()
        self.assertEqual(frame.layout().itemAt(3).widget().text(), "—")

    def test_weekly_header_tracks_long_rows_while_scrolling(self):
        item = sample(9)
        item["sample_ref_number"] = "SMPL-" + "9" * 65
        self.page.set_data([item])
        self.show_tab(2, 532)
        scrollbar = self.week.scroll.horizontalScrollBar()
        self.assertGreater(scrollbar.maximum(), 0)
        for offset in (0, scrollbar.maximum()):
            scrollbar.setValue(offset)
            self.app.processEvents()
            row = self.week.rows_layout.itemAt(0).widget()
            for i in range(7):
                title = self.week._titles.layout().itemAt(i).widget()
                cell = row.layout().itemAt(i).widget()
                self.assertLessEqual(
                    abs(title.mapTo(self.week, QPoint()).x() - cell.mapTo(self.week, QPoint()).x()),
                    1,
                )
                self.assertGreaterEqual(cell.width(), cell.sizeHint().width())

    def test_narrow_and_wide_windows_preserve_all_kpi_cards(self):
        for width in (532, 1100, 532):
            for idx, view in enumerate((self.ops, self.model)):
                self.show_tab(idx, width)
                strip = view.kpis
                self.assertEqual(strip.count(), 4 if idx == 0 else 3)
                if width == 532 and idx == 0:
                    self.assertLess(strip._columns, 4)
                for i in range(strip.count()):
                    card = strip.itemAt(i).widget()
                    self.assertTrue(card.isVisible())
                    for j in range(i):
                        self.assertFalse(
                            card.geometry().intersects(strip.itemAt(j).widget().geometry())
                        )

    def test_actual_save_refreshes_history_dashboard_and_latest_week(self):
        window = MainWindow()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)

        def fire(timer):
            self.assertTrue(timer.isActive())
            timer.stop()
            timer.timeout.emit()

        page = window.dosage_recommendation
        window._navigate_to(page)
        page.action_bar.chamber_switch.setChecked(True)
        page.action_bar.start_btn.click()
        fire(window.prediction_service._timer)
        page.action_bar.validate_btn.click()
        treatment = window.treatment
        bar = treatment.action_bar
        bar.chamber_switch.setChecked(True)
        bar.start_coag_btn.click()
        fire(treatment._coag_timer)
        bar.chamber_switch.setChecked(True)
        bar.start_assess_btn.click()
        fire(treatment._extraction_timer)
        with patch.dict(mock_assessment_readings[0], turbidity=4.0):
            fire(treatment._assess_timer)
        bar.save_btn.click()
        fire(treatment.treatment_service._timer)
        self.assertEqual(window.history._records, window.dashboard._data)
        self.assertEqual(window.dashboard.operations_view._kpi_values["totalSessions"].text(), "21")
        weekly = window.dashboard.weekly_view
        self.assertEqual(weekly.week_combo.currentData(), "2026-12-28")
        self.assertEqual(weekly.rows_layout.count(), 1)
        self.assertIn(
            "SMPL-0021",
            [w.text() for w in weekly.rows_layout.itemAt(0).widget().findChildren(QLabel)],
        )


if __name__ == "__main__":
    unittest.main()
