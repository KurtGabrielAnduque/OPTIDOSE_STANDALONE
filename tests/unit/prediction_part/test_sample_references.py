"""OptiDose Part 5.2. From the project root run
python -m unittest discover -s tests/unit/prediction_part -p "test_sample_references.py" -v
"""

import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime
from unittest.mock import Mock, patch
from uuid import UUID

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QLabel

from app.mock_data.dosage_data import (
    ALTERNATIVE, ALUM, MAIN, PACL, advanced_dosage_recommendation_payload,
    dosage_recommendation_payload, manual_prediction_input, mock_sensor_readings,
)
from app.mock_data.history_data import history_dashboard_data as HISTORY
from app.mock_data.settings_payload import settings_payload
from app.mock_data.treatment_data import (
    app_prediction_examples,
    final_data_for_prediction_page,
    initial_validation_data,
    mock_assessment_readings,
    validation_result_data,
)
from app.mock_services.mock_prediction_service import MockPredictionService
from app.mock_services.mock_treatment_service import MockTreatmentService
from app.ui.main_window import MainWindow
from app.utils.datetime_utils import parse_timestamp

CLOCK = "app.utils.datetime_utils._now_utc"


class QtCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def fire(self, timer):
        self.assertTrue(timer.isActive())
        timer.stop()
        timer.timeout.emit()


class ReferenceSequenceTests(QtCase):
    def make_service(self, records):
        self.results, self.errors = [], []
        service = MockPredictionService(lambda: settings_payload, existing_records=records)
        service.prediction_completed.connect(self.results.append)
        service.prediction_failed.connect(self.errors.append)
        self.addCleanup(service.deleteLater)
        self.addCleanup(service.cancel_prediction)
        self.service = service

    def predict(self, manual=False):
        count = len(self.results)
        if manual:
            self.service.run_advanced_prediction(deepcopy(manual_prediction_input))
        else:
            self.service.start_water_analysis()
            self.fire(self.service._timer)
        self.assertEqual(len(self.results), count + 1, self.errors)
        return self.results[-1]

    def check_ids(self, result, reference, prediction, alum, pacl):
        self.assertEqual(result["sample_ref_number"], reference)
        self.assertEqual(result["id"], prediction)
        choices = {result[k]["predicted_treatment"]: result[k]["id"] for k in (MAIN, ALTERNATIVE)}
        self.assertEqual(choices, {ALUM: alum, PACL: pacl})
        self.assertEqual(UUID(result["analysis_request_id"]).version, 4)

    def test_empty_history_starts_all_three_sequences_at_one(self):
        for records in ([], None, ()):
            with self.subTest(records=records):
                self.make_service(records)
                self.check_ids(self.predict(), "SMPL-0001", 1, 1, 2)

    def test_standard_then_advanced_continue_all_three_sequences(self):
        self.make_service(HISTORY)
        first, second = self.predict(), self.predict(manual=True)
        self.check_ids(first, "SMPL-0021", 1021, 2041, 2042)
        self.check_ids(second, "SMPL-0022", 1022, 2043, 2044)
        self.assertNotEqual(first["analysis_request_id"], second["analysis_request_id"])

    def test_manual_first_does_not_swap_candidate_ids_or_restart_the_sequence(self):
        self.make_service(HISTORY)
        first = self.predict(manual=True)
        self.assertEqual(first[MAIN]["predicted_treatment"], PACL)
        self.check_ids(first, "SMPL-0021", 1021, 2041, 2042)
        self.check_ids(self.predict(), "SMPL-0022", 1022, 2043, 2044)

    def test_gaps_sort_order_and_unrelated_record_ids_have_no_effect(self):
        rows = [
            {"id": 50000, "sample_ref_number": "SMPL-0080", "prediction_id": 3},
            {"sample_ref_number": "SMPL-0001", "prediction_id": 17, MAIN: {"id": 90}},
            {"sample_ref_number": "SMPL-0003", "prediction_id": 8, ALTERNATIVE: {"id": 96}},
        ]
        for order in (rows, rows[::-1]):
            with self.subTest(first=order[0]):
                self.make_service(iter(order))
                self.check_ids(self.predict(), "SMPL-0081", 18, 97, 98)

    def test_legacy_recommendation_id_also_reserves_a_candidate_number(self):
        self.make_service([{"sample_ref_number": "SMPL-0100", "recommendation": {"id": 301}}])
        self.check_ids(self.predict(), "SMPL-0101", 1, 302, 303)

    def test_malformed_history_does_not_consume_or_reset_valid_identifiers(self):
        self.make_service([
            None, {}, {"sample_ref_number": "SMPL-0003", "prediction_id": 7, MAIN: {"id": 12}},
            {"sample_ref_number": "SMPL-9999-extra", "prediction_id": "52", MAIN: []},
            {"sample_ref_number": "TEST-9999", "prediction_id": True, ALTERNATIVE: {"id": -4}},
            {"sample_ref_number": 8000, "prediction_id": -8, "recommendation": {"id": "77"}},
            {"sample_ref_number": "SMPL-0.99"}, {"sample_ref_number": "SMPL-0003"},
        ])
        self.check_ids(self.predict(), "SMPL-0004", 8, 13, 14)

    def test_numeric_order_and_width_beyond_9999(self):
        self.make_service([{"sample_ref_number": "SMPL-9999"}])
        self.assertEqual(self.predict()["sample_ref_number"], "SMPL-10000")
        self.make_service([{"sample_ref_number": " smpl-10000 "}, {"sample_ref_number": "SMPL-9999"}])
        self.assertEqual(self.predict()["sample_ref_number"], "SMPL-10001")

    def test_failed_or_cancelled_analysis_allocates_nothing(self):
        self.make_service(HISTORY)
        self.service.start_water_analysis()
        self.service.cancel_prediction()
        self.service.run_advanced_prediction(dict(manual_prediction_input, flow_rate=-1))
        with patch.dict(mock_sensor_readings, ph=15.0):
            self.service.start_water_analysis()
            self.fire(self.service._timer)
        self.assertEqual(len(self.errors), 2)
        self.assertEqual(self.results, [])
        self.check_ids(self.predict(), "SMPL-0021", 1021, 2041, 2042)

    def test_startup_scan_neither_mutates_nor_retains_source_rows(self):
        snapshot = deepcopy(HISTORY)
        self.make_service(snapshot)
        self.assertEqual(snapshot, HISTORY)
        snapshot.clear()
        self.check_ids(self.predict(), "SMPL-0021", 1021, 2041, 2042)

    def test_reconstruct_service_with_twenty_two_saved_sessions(self):
        self.make_service(HISTORY + validation_result_data)
        self.check_ids(self.predict(manual=True), "SMPL-0023", 1023, 2045, 2046)

    def test_fixed_examples_are_detached_and_use_consistent_new_identities(self):
        standalone = [dosage_recommendation_payload, advanced_dosage_recommendation_payload]
        self.assertEqual([p["id"] for p in standalone], [1, 2])
        rows = HISTORY + validation_result_data
        for key in ("id", "analysis_request_id", "sample_ref_number", "prediction_id"):
            self.assertEqual(len({r[key] for r in rows}), 22)
        ids = [r[k]["id"] for r in rows for k in (MAIN, ALTERNATIVE)]
        self.assertEqual(len(set(ids)), 44)
        for i, prediction in enumerate(app_prediction_examples):
            self.assertIsNone(prediction["selected_for_validation"])
            self.assertNotIn("recommendation", prediction)
            self.assertNotEqual(prediction["analysis_request_id"], standalone[i]["analysis_request_id"])
            self.assertIsNot(prediction[MAIN], standalone[i][MAIN])
            self.assertGreater(parse_timestamp(prediction["analyzed_at"]),
                               parse_timestamp(settings_payload["created_at"]))
            saved = validation_result_data[i]
            self.assertEqual(saved["prediction_id"], prediction["id"])
            for key in ("analysis_request_id", "sample_ref_number", "analyzed_at", MAIN, ALTERNATIVE):
                self.assertEqual(saved[key], prediction[key])
            self.assertEqual(saved["recommendation"], prediction[saved["selected_for_validation"]])


class ReferenceWorkflowTests(QtCase):
    def setUp(self):
        self.enterContext(patch(CLOCK, return_value=datetime(2026, 12, 31, 1, tzinfo=UTC)))

    def open_window(self):
        self.w = MainWindow()
        self.addCleanup(self.w.deleteLater)
        self.addCleanup(self.w.close)
        self.p, self.t = self.w.dosage_recommendation, self.w.treatment
        self.bar = self.t.action_bar
        self.w._navigate_to(self.p)

    def test_main_window_uses_the_supplied_snapshot_in_all_pages(self):
        records = deepcopy(HISTORY[3:5])
        with patch("app.ui.main_window.history_dashboard_data", records):
            self.open_window()
        self.assertEqual(self.w.history._records, records)
        self.assertEqual(self.w.dashboard._data, records)
        self.assertEqual(self.t.treatment_service.list_records(), records)
        self.p._handle_advance_model_submit(deepcopy(manual_prediction_input))
        self.assertEqual(self.p._current_data["sample_ref_number"], "SMPL-0006")
        self.assertEqual(self.p._current_data["id"], 1006)

    def test_unsaved_prediction_gap_and_retest_keep_the_correct_history_relationships(self):
        self.open_window()
        self.p._handle_advance_model_submit(deepcopy(manual_prediction_input))
        self.assertEqual(self.p._current_data["sample_ref_number"], "SMPL-0021")
        self.p.action_bar.chamber_switch.setChecked(True)
        self.p.action_bar.start_btn.click()
        self.fire(self.w.prediction_service._timer)
        prediction = deepcopy(self.p._current_data)
        self.assertEqual(prediction["sample_ref_number"], "SMPL-0022")
        self.p.action_bar.validate_btn.click()
        self.assertEqual(self.t.sample_pill.text(), "SMPL-0022")
        for number in (1, 2):
            if number == 2:
                self.t._on_dosage_adjusted(30.0, 15.0)
            self.bar.chamber_switch.setChecked(True)
            self.bar.start_coag_btn.click()
            self.fire(self.t._coag_timer)
            self.bar.chamber_switch.setChecked(True)
            self.bar.start_assess_btn.click()
            self.fire(self.t._extraction_timer)
            self.fire(self.t._assess_timer)
            self.assertEqual(self.t.sample_pill.text(), "SMPL-0022")
        self.bar.save_btn.click()
        self.fire(self.t.treatment_service._timer)
        rows = self.w.history._records
        self.assertEqual(rows, self.w.dashboard._data)
        self.assertEqual(rows[:-1], HISTORY)
        saved = rows[-1]
        self.assertEqual(saved["id"], 21)
        self.assertEqual(saved["prediction_id"], 1022)
        self.assertEqual(saved["sample_ref_number"], "SMPL-0022")
        self.assertEqual(saved["analysis_request_id"], prediction["analysis_request_id"])
        self.assertEqual(saved["recommendation"]["id"], 2043)
        self.assertEqual(saved["validation"]["id"], 21)
        self.assertEqual([t["id"] for t in saved["validation"]["validation_trials"]], [35, 36])
        self.assertEqual(len({r["sample_ref_number"] for r in rows}), 21)
        self.w.history.filter_bar.search_input.setText("SMPL-0022")
        table = self.w.history.history_table
        self.assertEqual(table.rows_layout.count(), 1)
        row = table.rows_layout.itemAt(0).widget()
        self.assertEqual(row.findChild(QLabel, "RowSampleId").text(), "SMPL-0022")
        self.w._navigate_to(self.p)
        self.p._handle_advance_model_submit(deepcopy(manual_prediction_input))
        self.assertEqual(self.p._current_data["sample_ref_number"], "SMPL-0023")

    def test_already_saved_label_cannot_displace_an_unfinished_session(self):
        self.open_window()
        self.t.load_validation_data(final_data_for_prediction_page[0])
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_coag_btn.click()
        self.fire(self.t._coag_timer)
        original = deepcopy(self.t._validation_data)
        decision = Mock(return_value="discard")
        candidate = dict(final_data_for_prediction_page[1], sample_ref_number="SMPL-0001")
        with self.assertRaisesRegex(ValueError, "History"):
            self.t.load_validation_data(candidate, resolve_conflict=decision)
        decision.assert_not_called()
        self.assertEqual(self.t._validation_data, original)
        self.assertTrue(self.t.has_unfinished_session())

    def test_direct_save_rejects_a_duplicate_reference_or_request_without_scheduling(self):
        service = MockTreatmentService(HISTORY)
        self.addCleanup(service.deleteLater)
        sample = deepcopy(initial_validation_data[0])
        val = sample["validation"]
        val["session_started_at"] = "2026-12-30T01:00:00Z"
        val["validation_trials"] = deepcopy(validation_result_data[0]["validation"]["validation_trials"])
        for trial in val["validation_trials"]:
            trial.pop("id")
        for changes in (
            {"sample_ref_number": "SMPL-0001"},
            {"sample_ref_number": "smpl-0001"},
            {"analysis_request_id": HISTORY[-1]["analysis_request_id"]},
        ):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "History"):
                service.save_session(dict(sample, **changes))
            self.assertFalse(service._timer.isActive())
            self.assertEqual(service.list_records(), HISTORY)
        service.save_session(sample)
        self.fire(service._timer)
        self.assertEqual(len(service.list_records()), 21)
        with self.assertRaisesRegex(ValueError, "History"):
            service.save_session(sample)
        self.assertFalse(service._timer.isActive())

    def test_failed_save_retry_keeps_one_identity_and_does_not_burn_a_number(self):
        self.open_window()
        self.p._handle_advance_model_submit(deepcopy(manual_prediction_input))
        request_id = self.p._current_data["analysis_request_id"]
        self.p.prediction_panel.alt_btn.click()
        self.p.action_bar.validate_btn.click()
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_coag_btn.click()
        self.fire(self.t._coag_timer)
        self.bar.chamber_switch.setChecked(True)
        self.bar.start_assess_btn.click()
        self.fire(self.t._extraction_timer)
        with patch.dict(mock_assessment_readings[0], turbidity=4.5):
            self.fire(self.t._assess_timer)
        service = self.t.treatment_service
        service.fail_next_save = True
        with patch("PySide6.QtWidgets.QMessageBox.warning"):
            self.bar.save_btn.click()
            self.fire(service._timer)
        self.assertEqual(self.w.history._records, HISTORY)
        self.bar.save_btn.click()
        self.fire(service._timer)
        self.assertEqual(len(self.w.history._records), 21)
        saved = self.w.history._records[-1]
        self.assertEqual(saved["sample_ref_number"], "SMPL-0021")
        self.assertEqual(saved["analysis_request_id"], request_id)
        self.assertEqual(saved["recommendation"]["id"], 2041)
        self.w._navigate_to(self.p)
        self.p._handle_advance_model_submit(deepcopy(manual_prediction_input))
        self.assertEqual(self.p._current_data["sample_ref_number"], "SMPL-0022")


if __name__ == "__main__":
    unittest.main()
