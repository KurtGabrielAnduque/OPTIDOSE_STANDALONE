"""OptiDose Part 5.4. Exercise saved sessions through History and the real Qt widgets.

python -m unittest discover -s tests/unit/history_part -p "test_history_consistency.py" -v
"""

import os
import unittest
from copy import deepcopy
from unittest.mock import patch

from app.mock_data.history_data import history_dashboard_data
from app.mock_data.treatment_data import validation_result_data
from app.ui.pages.history.components.history_detail_modal import HistoryDetailModal
from app.ui.pages.history.history_page import HistoryPage
from app.utils.history_utils import HistoryResult, amount_text, matches_history_search
from app.utils.treatment_utils import EXCEEDED_MINIMUM
from PySide6.QtCore import QCoreApplication, QDate, QEvent, QPoint, Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QScrollArea, QTableWidget


def sample(number):
    return deepcopy(history_dashboard_data[number - 1])


def labels(widget):
    return [label.text() for label in widget.findChildren(QLabel)]


class HistoryResultTests(unittest.TestCase):
    def test_selected_recommendation_wins_over_the_main_pacl_prediction(self):
        record = sample(9)
        self.assertEqual(record["main_prediction"]["predicted_dosage"], 52)
        result = HistoryResult.from_record(record)
        self.assertEqual(result.predicted_dose, 78)
        self.assertEqual(result.applied_dose, 82)
        self.assertIsNone(result.validated_dose)
        self.assertEqual(result.final_ntu, 9.5)

    def test_saved_snapshot_takes_priority_and_fallback_needs_a_role(self):
        record = sample(9)
        record["recommendation"] = {"predicted_dosage": "31.5"}
        self.assertEqual(HistoryResult.from_record(record).predicted_dose, 31.5)
        del record["recommendation"]
        self.assertEqual(HistoryResult.from_record(record).predicted_dose, 78)
        del record["selected_for_validation"]
        self.assertIsNone(HistoryResult.from_record(record).predicted_dose)

    def test_no_validated_dose_is_inferred_from_a_successful_trial(self):
        record = sample(1)
        del record["validation"]["final_validated_dosage"]
        result = HistoryResult.from_record(record)
        self.assertEqual(result.applied_dose, 30)
        self.assertIsNone(result.validated_dose)
        self.assertEqual(result.status_label, "VALIDATED")

    def test_non_validated_status_cannot_display_a_stray_validated_dose(self):
        record = sample(9)
        for status in ("not_validated", "in_progress", "completed", None, "custom"):
            with self.subTest(status=status):
                record["validation"].update(overall_status=status, final_validated_dosage=999)
                result = HistoryResult.from_record(record)
                self.assertIsNone(result.validated_dose)
                self.assertNotEqual(result.badge_name, "StatusBadgeValid")
                self.assertEqual(record["validation"]["final_validated_dosage"], 999)

    def test_confirmation_requires_literal_true_and_an_above_target_result(self):
        record = sample(9)
        val = record["validation"]
        self.assertIn("operator confirmed", HistoryResult.from_record(record).outcome_note)
        for flag in (1, "true", "false", None, False):
            val["above_target_confirmed"] = flag
            self.assertIn(
                "No operator confirmation", HistoryResult.from_record(record).outcome_note
            )
        del val["above_target_confirmed"]
        self.assertIn("No operator confirmation", HistoryResult.from_record(record).outcome_note)
        record = sample(10)
        record["validation"]["above_target_confirmed"] = True
        self.assertEqual(HistoryResult.from_record(record).outcome_note, "")

    def test_saved_status_is_preserved_when_the_measurement_disagrees(self):
        record = sample(9)
        record["validation"]["overall_status"] = "validated"
        result = HistoryResult.from_record(record)
        self.assertEqual(result.status_label, "VALIDATED")
        self.assertEqual(result.final_ntu, 9.5)
        self.assertIn("disagree", result.outcome_note)

    def test_applied_dose_and_ntu_come_from_the_same_completed_trial(self):
        record = sample(1)
        trials = record["validation"]["validation_trials"]
        trials.reverse()
        trials.append(
            {
                "trial_no": 3,
                "status": "pending",
                "applied_dosage": 100,
                "resulting_water_quality": {"turbidity": 0.01},
            }
        )
        original = deepcopy(record)
        result = HistoryResult.from_record(record)
        self.assertEqual((result.applied_dose, result.final_ntu), (30, 1.2))
        self.assertEqual(record, original)

    def test_ambiguous_highest_trial_has_no_final_application(self):
        record = sample(9)
        trials = record["validation"]["validation_trials"]
        trials.append(deepcopy(trials[-1]))
        result = HistoryResult.from_record(record)
        self.assertIsNone(result.applied_dose)
        self.assertIsNone(result.final_ntu)
        self.assertEqual(result.outcome_note, "Final measurement unavailable.")

    def test_amounts_use_shared_rounding_and_reject_unusable_doses(self):
        self.assertEqual(amount_text("2.015"), "2.02 mg/L")
        self.assertEqual(amount_text(0.001, "mL"), "0.0010 mL")
        for value in (False, 0, -1, None, "", "bad", "nan", "inf"):
            with self.subTest(value=value):
                self.assertEqual(amount_text(value), "—")
                self.assertEqual(amount_text(value, fallback="--"), "--")

    def test_status_and_sample_search_are_case_insensitive(self):
        record = sample(9)
        record["validation"]["overall_status"] = "  NOT_VALIDATED  "
        for text in (
            "not validated",
            " Not   Validated ",
            "not_validated",
            "not-validated",
            "invalid",
            "not valid",
            "mPl-0009",
        ):
            with self.subTest(text=text):
                self.assertTrue(matches_history_search(record, text))
        self.assertFalse(matches_history_search(record, "validated"))
        self.assertFalse(matches_history_search(record, "valid"))


class HistoryConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.page = HistoryPage(records=[])
        self.addCleanup(self.page.deleteLater)
        self.addCleanup(self.page.close)
        self.table = self.page.history_table
        self.bar = self.page.filter_bar

    def tearDown(self):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def row(self, index=0):
        return self.table.rows_layout.itemAt(index).widget()

    def refs(self):
        return [
            self.row(i).findChild(QLabel, "RowSampleId").text()
            for i in range(self.table.rows_layout.count())
        ]

    def detail(self, record):
        modal = HistoryDetailModal(record, parent=self.page)
        self.addCleanup(modal.deleteLater)
        return modal

    def kpis(self, modal):
        strip = modal.findChild(QFrame, "DetailMonolithStrip")
        return dict(
            zip(
                [x.text() for x in strip.findChildren(QLabel, "TodayEyebrow")],
                [x.text() for x in strip.findChildren(QLabel, "DetailKpiValue")],
                strict=True,
            )
        )

    def grid(self, modal, row, column):
        grid = modal.findChild(QFrame, "DetailSectionCard").layout()
        return grid.itemAtPosition(row, column).widget().text()

    def test_badges_match_across_all_twenty_rows_and_details(self):
        records = deepcopy(history_dashboard_data)
        self.page.set_records(records)
        for idx, record in enumerate(records):
            with self.subTest(sample=record["sample_ref_number"]):
                rejected = record["sample_ref_number"] in {"SMPL-0009", "SMPL-0019"}
                expected = "NOT VALIDATED" if rejected else "VALIDATED"
                name = "StatusBadgeFailed" if rejected else "StatusBadgeValid"
                self.assertEqual(self.row(idx).findChild(QLabel, name).text(), expected)
                header = self.detail(record).findChild(QFrame, "ModalHeader")
                self.assertEqual(header.findChild(QLabel, name).text(), expected)
        self.assertEqual(records, history_dashboard_data)

    def test_full_status_search_and_legacy_aliases_return_the_same_records(self):
        self.page.set_records(deepcopy(history_dashboard_data))
        for text in ("NOT VALIDATED", "not_validated", " Not   Validated ", "invalid", "not valid"):
            self.bar.search_input.setText(text)
            self.assertEqual(self.refs(), ["SMPL-0009", "SMPL-0019"])
        for text in ("validated", "valid"):
            self.bar.search_input.setText(text)
            self.assertEqual(len(self.refs()), 18)
            self.assertFalse({"SMPL-0009", "SMPL-0019"}.intersection(self.refs()))

    def test_combined_search_range_and_manila_date_survive_refresh_and_reset(self):
        self.page.set_records([sample(1), sample(9)])
        self.bar.search_input.setText("not validated")
        self.bar._on_ntu_range_applied(EXCEEDED_MINIMUM, None)
        day = QDate(2026, 12, 1)
        self.bar.date_edit.setDate(day)
        self.bar.date_edit.calendarWidget().clicked.emit(day)
        self.assertEqual(self.refs(), [])
        self.page.set_records(deepcopy(history_dashboard_data))
        self.assertEqual(self.refs(), ["SMPL-0019"])
        self.assertEqual(self.page.count_lbl.text(), "Showing 1 of 20 entries")
        self.page.reset_filters_btn.click()
        self.assertEqual(len(self.refs()), 20)

    def test_empty_history_is_distinct_from_a_filter_with_no_matches(self):
        self.assertEqual(self.table.empty_lbl.text(), "No treatment sessions saved yet.")
        self.page.set_records([sample(1)])
        self.bar.search_input.setText("no match")
        self.assertIn("active filters", self.table.empty_lbl.text())
        self.bar.reset_all()
        self.assertTrue(self.table.empty_lbl.isHidden())
        self.assertEqual(self.refs(), ["SMPL-0001"])

    def test_final_ntu_colour_uses_full_precision_and_missing_is_neutral(self):
        records = [sample(10), sample(9), sample(1)]
        records[1]["validation"]["validation_trials"][-1]["resulting_water_quality"][
            "turbidity"
        ] = 5.001
        records[2]["validation"]["validation_trials"] = []
        self.page.set_records(records)
        self.page.show()
        self.app.processEvents()
        for i, (text, outcome, colour) in enumerate(
            (
                ("5.00 NTU", "passed", "#065f46"),
                ("5.001 NTU", "failed", "#991b1b"),
                ("--", "pending", "#71717a"),
            )
        ):
            label = self.row(i).findChild(QLabel, "RowFinalNtu")
            self.assertEqual(label.text(), text)
            self.assertEqual(label.property("outcome"), outcome)
            self.assertEqual(label.palette().color(QPalette.ColorRole.WindowText).name(), colour)

    def test_advanced_snapshot_distinguishes_prediction_application_and_validation(self):
        record = sample(9)
        self.page.set_records([record])
        self.assertEqual(self.row().layout().itemAt(3).widget().text(), "78.00 mg/L")
        self.assertEqual(self.row().layout().itemAt(4).widget().text(), "--")
        dialog = self.detail(record)
        strip = self.kpis(dialog)
        self.assertEqual(strip["SELECTED CHEMICAL"], "ALUMINUM SULFATE")
        self.assertEqual(strip["PREDICTED DOSE"], "78.00 mg/L")
        self.assertEqual(strip["FINAL APPLIED"], "82.00 mg/L")
        self.assertEqual(strip["VALIDATED DOSE"], "—")
        self.assertEqual(strip["REDUCTION"], "98.8%")
        self.assertIn("operator confirmed", dialog.findChild(QLabel, "OutcomeNote").text())
        self.assertIn("VALIDATION TRIALS LOG (3)", labels(dialog))
        self.assertIn("Main: PACl  ·  52.00 mg/L  ·  Prediction only", labels(dialog))
        self.assertIn(
            "Alternative: Aluminum sulfate  ·  78.00 mg/L  ·  Selected for treatment",
            labels(dialog),
        )

    def test_standard_retest_keeps_original_predicted_dose_and_analysis_time(self):
        record = sample(1)
        modal = self.detail(record)
        strip = self.kpis(modal)
        self.assertEqual(strip["PREDICTED DOSE"], "28.00 mg/L")
        self.assertEqual(strip["FINAL APPLIED"], "30.00 mg/L")
        self.assertEqual(strip["VALIDATED DOSE"], "30.00 mg/L")
        self.assertIn("Standard  ·  ESP32  ·  1000 mL sample", labels(modal))
        self.assertIn("Analyzed at: 2026-12-01 09:00:00", labels(modal))
        self.assertIn("Analysis Configuration", labels(modal))
        self.assertIsNone(modal.findChild(QLabel, "OutcomeNote"))

    def test_manual_record_cannot_inherit_a_sensor_configuration(self):
        record = sample(2)
        proc = record["validation"]["treatment_procedure_configuration"]
        proc["analysis_config"] = sample(1)["analysis_config"]
        modal = self.detail(record)
        self.assertIn("Advanced  ·  Manual  ·  1000 mL sample", labels(modal))
        self.assertNotIn("Analysis Configuration", labels(modal))
        self.assertIn("Coagulation Process", labels(modal))
        self.assertIn("Stock Solution", labels(modal))

    def test_raw_alkalinity_has_a_source_and_treated_alkalinity_stays_empty(self):
        for number, source in ((1, "estimated"), (9, "entered manually")):
            record = sample(number)
            modal = self.detail(record)
            self.assertIn(
                f"Raw alkalinity was {source}. Treated alkalinity was not measured.", labels(modal)
            )
            self.assertEqual(
                self.grid(modal, 5, 1), f"{record['raw_water_quality']['alkalinity']:.2f}"
            )
            self.assertEqual(self.grid(modal, 5, 2), "—")
            self.assertNotIn("Flow Rate", labels(modal))

    def test_older_treated_alkalinity_value_is_not_overwritten(self):
        record = sample(1)
        record["validation"]["validation_trials"][-1]["resulting_water_quality"]["alkalinity"] = 0
        modal = self.detail(record)
        self.assertEqual(self.grid(modal, 5, 2), "0.00")
        self.assertFalse(any("not measured" in text for text in labels(modal)))

    def test_invalid_readings_keep_row_and_dialog_available(self):
        invalid = sample(1)
        invalid["recommendation"]["predicted_dosage"] = "bad"
        invalid["validation"]["final_validated_dosage"] = False
        invalid["raw_water_quality"]["turbidity"] = "-1"
        self.page.set_records([invalid, sample(2)])
        self.assertEqual(self.refs(), ["SMPL-0001", "SMPL-0002"])
        self.assertEqual(
            [self.row().layout().itemAt(i).widget().text() for i in (2, 3, 4)], ["--", "--", "--"]
        )
        modal = self.detail(invalid)
        self.assertEqual(self.grid(modal, 1, 1), "—")
        for key in ("PREDICTED DOSE", "VALIDATED DOSE", "REDUCTION"):
            self.assertEqual(self.kpis(modal)[key], "—")

    def test_zero_raw_ntu_is_visible_and_does_not_divide_by_zero(self):
        record = sample(1)
        record["raw_water_quality"]["turbidity"] = 0
        modal = self.detail(record)
        self.assertEqual(self.grid(modal, 1, 1), "0.00")
        self.assertEqual(self.kpis(modal)["REDUCTION"], "—")

    def test_malformed_fields_do_not_block_the_next_record(self):
        bad = {
            "sample_ref_number": "OLD",
            "raw_water_quality": None,
            "recommendation": "bad",
            "validation": [None],
        }
        self.page.set_records([None, bad, sample(9)])
        self.assertEqual(self.refs(), ["OLD", "SMPL-0009"])
        self.assertEqual(self.row().findChild(QLabel, "StatusBadgePending").text(), "UNAVAILABLE")
        self.assertIn("UNAVAILABLE", labels(self.detail(bad)))
        self.bar._on_ntu_range_applied(EXCEEDED_MINIMUM, None)
        self.assertEqual(self.refs(), ["SMPL-0009"])

    def test_non_object_sequence_entries_are_ignored_and_valid_steps_sort(self):
        record = sample(1)
        proc = record["validation"]["treatment_procedure_configuration"]
        steps = proc["coagulation_config"]["slow_mixing_configurations"]
        steps.reverse()
        steps.append(None)
        before = deepcopy(record)
        table = self.detail(record).findChild(QTableWidget, "SequenceTable")
        self.assertEqual(
            [table.item(i, 0).text() for i in range(table.rowCount())],
            ["Sequence 1", "Sequence 2", "Sequence 3"],
        )
        self.assertEqual(record, before)

    def test_sample_identifiers_are_literal_text_in_both_views(self):
        record = sample(1)
        record["sample_ref_number"] = "<b>A</b> & B"
        self.page.set_records([record])
        for label in (
            self.row().findChild(QLabel, "RowSampleId"),
            self.detail(record).findChild(QLabel, "ModalTitle"),
        ):
            self.assertEqual(label.textFormat(), Qt.TextFormat.PlainText)
            self.assertIn("<b>A</b> & B", label.text())

    def test_both_treatment_examples_survive_filtered_row_clicks_and_refresh(self):
        records = deepcopy(validation_result_data)
        self.page.set_records(records)
        opened = []

        def inspect(dialog):
            opened.append((self.kpis(dialog), dialog.findChild(QLabel, "ModalTitle").text()))
            return 0

        with patch.object(HistoryDetailModal, "exec", inspect):
            for sample_id in ("SMPL-0021", "SMPL-0022"):
                self.bar.search_input.setText(sample_id)
                self.assertEqual(self.refs(), [sample_id])
                self.row().click()
        self.assertEqual([title for _, title in opened], ["Sample SMPL-0021", "Sample SMPL-0022"])
        self.assertEqual(
            [values["FINAL APPLIED"] for values, _ in opened], ["30.00 mg/L", "32.00 mg/L"]
        )
        self.assertEqual([values["VALIDATED DOSE"] for values, _ in opened], ["30.00 mg/L", "—"])
        self.assertEqual(records, validation_result_data)

    def test_narrow_history_scrolls_the_headers_with_the_row_and_preserves_controls(self):
        self.page.resize(532, 500)
        self.page.set_records(deepcopy(history_dashboard_data))
        self.page.show()
        self.app.processEvents()
        self.assertFalse(
            self.bar.search_input.geometry().intersects(self.bar.ntu_range_btn.geometry())
        )
        scroll = self.table.scroll_area.horizontalScrollBar()
        self.assertGreater(scroll.maximum(), 0)
        headers = self.table.findChildren(QLabel, "TableHeaderCol")
        self.assertEqual(len(headers), 7)
        for offset in (0, scroll.maximum()):
            scroll.setValue(offset)
            self.app.processEvents()
            for index, header in enumerate(headers):
                cell = self.row(8).layout().itemAt(index).widget()
                self.assertEqual(
                    header.mapTo(self.table, QPoint()).x(), cell.mapTo(self.table, QPoint()).x()
                )
                self.assertGreaterEqual(cell.width(), cell.sizeHint().width())

    def test_above_target_dialog_reuses_the_original_size_without_horizontal_scroll(self):
        modal = self.detail(sample(9))
        modal.show()
        self.app.processEvents()
        self.assertEqual((modal.width(), modal.height()), (680, 480))
        area = modal.findChild(QScrollArea, "ModalScrollArea")
        self.assertEqual(area.horizontalScrollBar().maximum(), 0)
        self.assertGreater(area.verticalScrollBar().maximum(), 0)


if __name__ == "__main__":
    unittest.main()
