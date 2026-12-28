"""OptiDose History, Part 4. Check the detail header and trial log.

From the project root run
python -m unittest discover -s tests/unit/history_part -p "test_history_detail_modal.py" -v
"""

import os
import unittest
from copy import deepcopy

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QTextDocumentFragment
from PySide6.QtWidgets import QApplication, QFrame, QLabel

from app.mock_data.history_data import history_dashboard_data
from app.ui.pages.history.components.history_detail_modal import HistoryDetailModal
from app.ui.pages.history.components.history_table import HistoryTable


def plain(label):
    """Read the visible text without depending on the rich-text styling."""
    return QTextDocumentFragment.fromHtml(label.text()).toPlainText().strip()


def record_with_time(stamp):
    return {"sample_ref_number": "TEST-001", "validation": {"session_started_at": stamp}}


class HistoryDetailModalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def details(self, record):
        modal = HistoryDetailModal(record)
        self.addCleanup(modal.deleteLater)
        return modal

    def header(self, modal):
        return [plain(label) for label in modal.findChildren(QLabel, "ModalDesc")]

    def check_time(self, modal, expected):
        labels = [
            label
            for label in modal.findChildren(QLabel, "ModalDesc")
            if plain(label).startswith("Session Started:")
        ]
        self.assertEqual(len(labels), 1, "The modal should show exactly one session start")
        self.assertEqual(plain(labels[0]), f"Session Started: {expected}")
        tooltip = "" if expected == "Unavailable" else "Philippine time (UTC+08:00)"
        self.assertEqual(labels[0].toolTip(), tooltip)

    def trials(self, modal):
        return [
            plain(row.findChild(QLabel, "GridCellNormal"))
            for row in modal.findChildren(QFrame, "TrialLogRow")
        ]

    def test_all_twenty_clicked_rows_match_the_modal_and_keep_utc(self):
        records = deepcopy(history_dashboard_data)
        original = deepcopy(records)
        table = HistoryTable()
        self.addCleanup(table.deleteLater)
        selected = []
        table.record_selected.connect(selected.append)
        table.populate(records)
        self.assertEqual(table.rows_layout.count(), 20)
        for index, record in enumerate(original):
            sample = record["sample_ref_number"]
            with self.subTest(sample=sample):
                row = table.rows_layout.itemAt(index).widget()
                row.click()
                self.assertEqual(len(selected), index + 1)
                self.assertEqual(selected[-1], record)
                modal = self.details(selected[-1])
                self.assertEqual(modal.findChild(QLabel, "ModalTitle").text(), f"Sample {sample}")
                self.check_time(modal, row.findChild(QLabel, "RowDateText").text())
                self.assertEqual(selected[-1], record)
        self.assertEqual(records, original)

    def test_utc_converts_to_manila_with_seconds_and_no_fractional_rounding(self):
        record = record_with_time("2026-12-01T01:45:07.999999Z")
        record["validation"]["validated_at"] = "2026-12-01T05:00:00Z"
        self.check_time(self.details(record), "2026-12-01 09:45:07")

    def test_midnight_in_manila_moves_to_the_next_year(self):
        for stamp, expected in (
            ("2026-12-31T15:59:59Z", "2026-12-31 23:59:59"),
            ("2026-12-31T16:00:00Z", "2027-01-01 00:00:00"),
        ):
            with self.subTest(stamp=stamp):
                self.check_time(self.details(record_with_time(stamp)), expected)

    def test_equivalent_offsets_do_not_shift_manila_time_twice(self):
        for stamp in (
            "2026-12-01T11:45:00Z",
            "2026-12-01T11:45:00+00:00",
            "2026-12-01T19:45:00+08:00",
            "2026-12-01T06:45:00-05:00",
        ):
            with self.subTest(stamp=stamp):
                self.check_time(self.details(record_with_time(stamp)), "2026-12-01 19:45:00")

    def test_missing_session_start_is_unavailable_without_a_tooltip(self):
        for record in ({}, {"validation": None}, {"validation": {}}, record_with_time(None)):
            with self.subTest(record=record):
                self.check_time(self.details(record), "Unavailable")

    def test_invalid_or_naive_time_is_never_echoed_in_the_header(self):
        for value in (
            "",
            "  ",
            "not a date",
            "2026-02-30T00:00:00Z",
            "2026-12-01",
            "2026-12-01T09:45:00",
            123,
        ):
            with self.subTest(value=value):
                self.check_time(self.details(record_with_time(value)), "Unavailable")

    def test_reopening_the_same_record_preserves_the_original_payload(self):
        record = record_with_time("2026-12-01T11:45:00Z")
        original = deepcopy(record)
        for _ in range(2):
            self.check_time(self.details(record), "2026-12-01 19:45:00")
            self.assertEqual(record, original)

    def test_configuration_name_is_the_only_operator_and_is_trimmed(self):
        record = {
            "operator_name": "Ignored record name",
            "validation": {
                "operator_name": "Ignored validation name",
                "treatment_procedure_configuration": {"name": "  Ana Reyes  "},
            },
        }
        lines = self.header(self.details(record))
        operators = [line for line in lines if line.startswith("Operator")]
        self.assertEqual(operators, ["Operator: Ana Reyes"])
        self.assertFalse(any(line.startswith("Procedure:") for line in lines))

    def test_missing_or_blank_configuration_name_omits_operator_and_procedure(self):
        for config in (None, {}, {"name": None}, {"name": ""}, {"name": "   "}):
            with self.subTest(config=config):
                record = {
                    "operator_name": "Ignored record name",
                    "validation": {
                        "operator_name": "Ignored validation name",
                        "treatment_procedure_configuration": config,
                    },
                }
                lines = self.header(self.details(record))
                self.assertFalse(any(line.startswith(("Operator", "Procedure:")) for line in lines))
                self.assertIn("Session Started: Unavailable", lines)

    def test_operator_special_characters_are_displayed_as_literal_text(self):
        name = "Reyes <b>Lab A</b> & Co."
        record = {"validation": {"treatment_procedure_configuration": {"name": name}}}
        original = deepcopy(record)
        lines = self.header(self.details(record))
        self.assertIn(f"Operator: {name}", lines)
        self.assertEqual(record, original)

    def test_missing_applied_chemical_is_never_inferred_from_prediction(self):
        for prediction in ("PACL", "ALUMINUM_SULFATE"):
            with self.subTest(prediction=prediction):
                record = {
                    "recommendation": {"predicted_treatment": prediction},
                    "validation": {
                        "validation_trials": [
                            {"trial_no": 1},
                            {"trial_no": 2, "applied_chemical": "  "},
                        ]
                    },
                }
                modal = self.details(record)
                values = [label.text() for label in modal.findChildren(QLabel, "DetailKpiValue")]
                self.assertIn(prediction.replace("_", " "), values)
                trials = self.trials(modal)
                self.assertEqual(len(trials), 2)
                for line in trials:
                    self.assertIn("Chem: Not recorded", line)

    def test_aluminum_sulfate_trial_keeps_the_original_pacl_prediction(self):
        record = {
            "recommendation": {"predicted_treatment": "PACL"},
            "validation": {
                "validation_trials": [
                    {
                        "trial_no": 1,
                        "applied_chemical": "ALUMINUM_SULFATE",
                        "applied_dosage": 32,
                        "applied_volume": 16,
                    }
                ]
            },
        }
        original = deepcopy(record)
        modal = self.details(record)
        self.assertIn(
            "PACL", [label.text() for label in modal.findChildren(QLabel, "DetailKpiValue")]
        )
        line = self.trials(modal)[0]
        self.assertIn("Chem: ALUMINUM SULFATE", line)
        self.assertIn("32.00 mg/L", line)
        self.assertIn("16.00 mL", line)
        self.assertEqual(record, original)

    def test_trial_order_and_each_chemical_are_preserved(self):
        record = {
            "validation": {
                "validation_trials": [
                    {"trial_no": 2, "applied_chemical": "ALUMINUM_SULFATE"},
                    {"trial_no": 1},
                ]
            }
        }
        first, second = self.trials(self.details(record))
        self.assertIn("Trial 1", first)
        self.assertIn("Chem: Not recorded", first)
        self.assertIn("Trial 2", second)
        self.assertIn("Chem: ALUMINUM SULFATE", second)


if __name__ == "__main__":
    unittest.main()
