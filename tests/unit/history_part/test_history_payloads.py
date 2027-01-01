"""OptiDose Part 5.1. Run from the project root with
python -m unittest discover -s tests/unit/history_part -p "test_history_payloads.py" -v
"""

import json
import os
import unittest
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta
from unittest.mock import patch
from uuid import UUID

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QTextDocumentFragment
from PySide6.QtWidgets import QApplication, QLabel

from app.mock_data import history_data
from app.mock_data.dosage_data import ALTERNATIVE, ALUM, MAIN, MOCK_PACL_STOCK_MG_PER_ML, PACL
from app.mock_data.history_data import history_dashboard_data as RECORDS
from app.mock_data.settings_payload import settings_payload
from app.mock_data.treatment_data import validation_result_data
from app.mock_services.mock_prediction_service import MockPredictionService
from app.mock_services.mock_treatment_service import (
    MockTreatmentService,
    checked_trial,
    prepare_treatment_session,
)
from app.ui.pages.history.components.history_detail_modal import HistoryDetailModal
from app.utils.dashboard_computations import calculate_dashboard_metrics
from app.utils.datetime_utils import format_session_duration


MANUAL_IDS = {2, 5, 6, 9, 14, 15, 16, 20}
TRIAL_COUNTS = [2, 1, 3, 1, 3, 1, 2, 1, 3, 1, 2, 1, 3, 1, 1, 1, 2, 1, 3, 1]
FINAL_NTU = [
    1.2, 2.35, 2.1, 1.8, 3.4, 4.2, 2.8, 0.85, 9.5, 5.0,
    3.2, 3.15, 4.6, 2.6, 4.75, 1.45, 3.5, 2.85, 7.2, 3.9,
]


def trials(row):
    return row["validation"]["validation_trials"]


class HistoryPayloadTests(unittest.TestCase):
    def test_twenty_sessions_and_34_trials_keep_their_ids_and_order(self):
        self.assertEqual([r["id"] for r in RECORDS], list(range(1, 21)))
        self.assertEqual([r["validation"]["id"] for r in RECORDS], list(range(1, 21)))
        self.assertEqual([len(trials(r)) for r in RECORDS], TRIAL_COUNTS)
        self.assertEqual([t["id"] for r in RECORDS for t in trials(r)], list(range(1, 35)))
        for i, row in enumerate(RECORDS, 1):
            self.assertEqual(row["sample_ref_number"], f"SMPL-{i:04d}")
            expected_numbers = list(range(1, len(trials(row)) + 1))
            self.assertEqual([t["trial_no"] for t in trials(row)], expected_numbers)

    def test_unique_requests_predictions_and_candidates_including_treatment_examples(self):
        rows = RECORDS + validation_result_data
        requests = [UUID(r["analysis_request_id"]) for r in rows]
        self.assertEqual(len(set(requests)), len(rows))
        self.assertEqual(len({r["prediction_id"] for r in rows}), len(rows))
        ids = [r[role]["id"] for r in rows for role in (MAIN, ALTERNATIVE)]
        self.assertEqual(len(set(ids)), 2 * len(rows))

    def test_exact_saved_record_keys_and_json_round_trip(self):
        self.assertEqual(json.loads(json.dumps(RECORDS, allow_nan=False)), RECORDS)
        for row in RECORDS:
            with self.subTest(sample=row["sample_ref_number"]):
                ref = validation_result_data[1 if row["id"] in MANUAL_IDS else 0]
                self.assertEqual(set(row), set(ref))
                for key in ("validation", "raw_water_quality", MAIN, ALTERNATIVE, "recommendation"):
                    self.assertEqual(set(row[key]), set(ref[key]))
                self.assertIs(row["is_mock"], True)
                self.assertNotIn("status", row)
                self.assertNotIn("validated_at", row["validation"])
                self.assertNotIn("session_duration", row["validation"])
                for trial in trials(row):
                    self.assertEqual(set(trial), set(trials(ref)[0]))
                    self.assertIs(trial["is_mock"], True)
                    self.assertEqual(trial["mock_source_trial"], trial["trial_no"])

    def test_independent_snapshots_and_repeatable_generation(self):
        # Detect aliasing anywhere, including nested lists of mixing stages.
        seen = set()

        def visit(obj):
            if isinstance(obj, (list, dict)):
                self.assertNotIn(id(obj), seen, "Shared mutable configuration or reading")
                seen.add(id(obj))
                for child in obj.values() if isinstance(obj, dict) else obj:
                    visit(child)

        with patch("app.utils.datetime_utils._now_utc") as clock:
            fresh = history_data._build_history_records()
            clock.assert_not_called()
        self.assertEqual(RECORDS, fresh)
        visit([settings_payload, RECORDS, fresh])

    def test_standard_preserves_mixing_and_estimated_alkalinity(self):
        standard = [r for r in RECORDS if r["prediction_mode"] == "standard"]
        self.assertEqual({r["id"] for r in standard}, set(range(1, 21)) - MANUAL_IDS)
        for r in standard:
            self.assertEqual(r["input_source"], "esp32")
            self.assertEqual(r["alkalinity_source"], "estimated")
            self.assertEqual(r["analysis_config"], settings_payload["analysis_config"])
            self.assertIsNone(r["raw_water_quality"]["flow_rate"])
            self.assertEqual(r["selected_for_validation"], MAIN)

    def test_advanced_preserves_manual_inputs_and_pacl_first_ranking(self):
        manual = [r for r in RECORDS if r["prediction_mode"] == "advance"]
        self.assertEqual({r["id"] for r in manual}, MANUAL_IDS)
        for r in manual:
            self.assertEqual(r["input_source"], "manual")
            self.assertEqual(r["alkalinity_source"], "manual")
            self.assertIsNone(r["analysis_config"])
            self.assertTrue(0 < r["raw_water_quality"]["flow_rate"] <= 1000)
            self.assertEqual(r[MAIN]["predicted_treatment"], PACL)
            self.assertEqual(r["selected_for_validation"], ALTERNATIVE)

    def test_settings_snapshot_and_operator_match_the_configuration_used(self):
        expected = {k: settings_payload[k] for k in ("id", "name", "coagulation_config")}
        for row in RECORDS:
            self.assertEqual(row["settings_id"], settings_payload["id"])
            proc = row["validation"]["treatment_procedure_configuration"]
            self.assertEqual(proc, expected)
            self.assertTrue(proc["name"].strip())
            self.assertEqual(row["raw_sample_volume_ml"], 1000)

    def test_event_order_and_elapsed_time_include_retests(self):
        created = datetime.fromisoformat(settings_payload["created_at"])
        for row in RECORDS:
            with self.subTest(sample=row["sample_ref_number"]):
                val = row["validation"]
                start, finish = val["session_started_at"], val["finished_session_at"]
                times = [row["analyzed_at"], start, finish]
                self.assertTrue(all(s.endswith("Z") for s in times))
                analysis, begin, end = map(datetime.fromisoformat, times)
                self.assertLessEqual(created, analysis)
                self.assertLessEqual(analysis, begin)
                self.assertLess(begin, end)
                self.assertEqual(end - begin, timedelta(minutes=30 * len(trials(row))))
                self.assertNotEqual(format_session_duration(start, finish), "Unavailable")

    def test_only_the_selected_alum_candidate_can_be_applied(self):
        for row in RECORDS:
            chosen = row["recommendation"]
            other = row[ALTERNATIVE if row["selected_for_validation"] == MAIN else MAIN]
            self.assertEqual(chosen, row[row["selected_for_validation"]])
            self.assertEqual(chosen["predicted_treatment"], ALUM)
            self.assertIs(chosen["treatment_supported"], True)
            self.assertEqual(other["predicted_treatment"], PACL)
            self.assertIs(other["treatment_supported"], False)
            self.assertIsNone(other["concentration_configuration"])
            self.assertEqual(other["stock_concentration_mg_per_ml"], MOCK_PACL_STOCK_MG_PER_ML)
            self.assertTrue(all(t["applied_chemical"] == ALUM for t in trials(row)))

    def test_stock_and_volumes_use_the_correct_units_for_every_dose(self):
        # Compute independent expectations in mg, L and mL.
        for row in RECORDS:
            liters = row["raw_sample_volume_ml"] / 1000
            selected = row["recommendation"]
            stock = selected["concentration_configuration"]
            self.assertEqual(stock, settings_payload["concentration_config"])
            strength = stock["alum_mass_g"] / stock["stock_solution_volume_l"]
            self.assertAlmostEqual(selected["stock_concentration_mg_per_ml"], strength)
            for candidate in (row[MAIN], row[ALTERNATIVE]):
                concentration = candidate["stock_concentration_mg_per_ml"]
                if concentration is None:
                    self.assertIsNone(candidate["volume_to_dispense"])
                else:
                    self.assertGreater(concentration, 0)
                    expected = candidate["predicted_dosage"] * liters / concentration
                    self.assertAlmostEqual(candidate["volume_to_dispense"], expected)
            for trial in trials(row):
                expected = trial["applied_dosage"] * liters / strength
                self.assertAlmostEqual(trial["applied_volume"], expected)

    def test_retests_keep_the_selected_prediction_and_both_adjustment_directions(self):
        changes = set()
        for row in RECORDS:
            first, last = trials(row)[0], trials(row)[-1]
            self.assertEqual(first["applied_dosage"], row["recommendation"]["predicted_dosage"])
            self.assertEqual(first["applied_volume"], row["recommendation"]["volume_to_dispense"])
            if len(trials(row)) > 1:
                changes.add(last["applied_dosage"] > first["applied_dosage"])
                self.assertNotEqual(first["applied_dosage"], last["applied_dosage"])
        self.assertEqual(changes, {True, False})
        self.assertEqual([t["applied_dosage"] for t in trials(RECORDS[0])], [28, 30])

    def test_raw_and_treated_quality_use_lowercase_ph_and_nullable_treated_alkalinity(self):
        measured = {"turbidity", "ph", "conductivity", "temperature"}
        for row in RECORDS:
            raw = row["raw_water_quality"]
            self.assertEqual(set(raw), measured | {"alkalinity", "flow_rate"})
            self.assertTrue(0 <= raw["ph"] <= 14)
            self.assertGreater(raw["alkalinity"], 0)
            for trial in trials(row):
                quality = trial["resulting_water_quality"]
                self.assertEqual(set(quality), measured | {"alkalinity"})
                self.assertIsNone(quality["alkalinity"])
                self.assertEqual(checked_trial(trial), trial)

    def test_all_final_readings_and_the_five_ntu_boundary(self):
        actual = [trials(r)[-1]["resulting_water_quality"]["turbidity"] for r in RECORDS]
        self.assertEqual(actual, FINAL_NTU)
        self.assertEqual(trials(RECORDS[9])[0]["status"], "passed")
        self.assertEqual(trials(RECORDS[10])[0]["resulting_water_quality"]["turbidity"], 5.01)
        self.assertEqual([t["status"] for t in trials(RECORDS[10])], ["failed", "passed"])
        for row in RECORDS:
            for trial in trials(row):
                ntu = trial["resulting_water_quality"]["turbidity"]
                self.assertEqual(trial["status"], "passed" if ntu <= 5 else "failed")

    def test_session_outcome_comes_from_the_final_trial(self):
        outcomes = Counter()
        for row in RECORDS:
            v = row["validation"]
            last = trials(row)[-1]
            passed = last["status"] == "passed"
            self.assertEqual(v["overall_status"], "validated" if passed else "not_validated")
            self.assertIs(v["above_target_confirmed"], not passed)
            expected_dose = last["applied_dosage"] if passed else None
            self.assertEqual(v["final_validated_dosage"], expected_dose)
            outcomes[len(trials(row)), passed] += 1
        self.assertEqual(outcomes, {(1, True): 11, (2, True): 4, (3, True): 3, (3, False): 2})

    def test_two_confirmed_failures_preserve_applied_dose_without_validating_it(self):
        failed = [r for r in RECORDS if r["validation"]["above_target_confirmed"]]
        self.assertEqual([r["id"] for r in failed], [9, 19])
        self.assertEqual([trials(r)[-1]["applied_dosage"] for r in failed], [82, 98])
        for row in failed:
            self.assertIsNone(row["validation"]["final_validated_dosage"])

    def test_builder_rejects_missing_trials_or_mismatched_confirmation(self):
        passed, failed = history_data._SCENARIOS[0], history_data._SCENARIOS[8]
        for invalid in (
            passed._replace(trials=()),
            passed._replace(above_target_confirmed=True),
            failed._replace(above_target_confirmed=False),
        ):
            with self.subTest(sample=invalid.number), self.assertRaises(ValueError):
                history_data._build_history_record(invalid, 1)

    def test_dashboard_uses_selected_doses_and_excludes_unvalidated_offsets(self):
        metrics = calculate_dashboard_metrics(RECORDS)
        rows = {r["id"]: r for r in metrics["model"]["doseChart"]}
        for row in RECORDS:
            chart = rows[row["id"]]
            self.assertEqual(chart["predictedDose"], row["recommendation"]["predicted_dosage"])
            self.assertEqual(chart["appliedDose"], trials(row)[-1]["applied_dosage"])
            self.assertEqual(chart["treatedNTU"], FINAL_NTU[row["id"] - 1])
        self.assertEqual(rows[1]["doseOffset"], 2)
        for number in (9, 19):
            self.assertIsNone(rows[number]["doseOffset"])
            self.assertEqual(rows[number]["result"]["label"], "Failed")
        self.assertAlmostEqual(metrics["model"]["kpis"]["firstTrialPassRate"], 55)
        self.assertAlmostEqual(metrics["operations"]["kpis"]["turbidityComplianceRate"], 90)


class HistoryConsumerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_all_twenty_records_round_trip_through_prediction_and_treatment(self):
        # Replay the stored readings through the real selection, handoff and save
        # checks. The live two-reading simulation is separate from these examples.
        prediction = MockPredictionService(lambda: settings_payload)
        treatment = MockTreatmentService(records=[])
        saved = []
        treatment.session_saved.connect(saved.append)
        for expected in RECORDS:
            with self.subTest(sample=expected["sample_ref_number"]):
                data = deepcopy(expected)
                val = data.pop("validation")
                data["id"] = data.pop("prediction_id")
                data["status"] = "prediction_complete"
                chosen = data.pop("recommendation")
                role = data["selected_for_validation"]
                data["recommendation"] = prediction.validation_target(data, role)
                self.assertEqual(data["recommendation"], chosen)
                with self.assertRaises(ValueError):
                    prediction.validation_target(data, MAIN if role == ALTERNATIVE else ALTERNATIVE)
                session = prepare_treatment_session(
                    data, procedure=val["treatment_procedure_configuration"]
                )
                session["validation"]["session_started_at"] = val["session_started_at"]
                for trial in val["validation_trials"]:
                    trial.pop("id")  # The save service assigns all trial IDs.
                    trials(session).append(trial)
                with patch(
                    "app.mock_services.mock_treatment_service.get_current_utc_timestamp",
                    return_value=val["finished_session_at"],
                ):
                    treatment.save_session(
                        session, above_target_confirmed=val["above_target_confirmed"]
                    )
                    self.assertTrue(treatment._timer.isActive())
                    treatment._timer.stop()
                    treatment._timer.timeout.emit()
                self.assertEqual(saved[-1], expected)
        self.assertEqual(saved, RECORDS)
        self.assertEqual(treatment.list_records(), RECORDS)

    def test_loaded_history_recognizes_saved_requests_and_returns_detached_copies(self):
        service = MockTreatmentService(records=RECORDS)
        for row in RECORDS:
            self.assertTrue(service.has_saved_request(row["analysis_request_id"]))
        for row in validation_result_data:
            self.assertFalse(service.has_saved_request(row["analysis_request_id"]))
        records = service.list_records()
        trials(records[0])[0]["resulting_water_quality"]["ph"] = 1.0
        self.assertEqual(service.list_records(), RECORDS)
        self.assertEqual(trials(RECORDS[0])[0]["resulting_water_quality"]["ph"], 7.31)

    def test_history_details_show_operator_time_chemical_and_applicable_settings(self):
        for number in (1, 2, 9, 19):
            with self.subTest(sample=number):
                row = deepcopy(RECORDS[number - 1])
                modal = HistoryDetailModal(row)
                self.addCleanup(modal.deleteLater)
                labels = [
                    QTextDocumentFragment.fromHtml(w.text()).toPlainText()
                    for w in modal.findChildren(QLabel)
                ]
                self.assertIn("Operator: " + settings_payload["name"], labels)
                self.assertEqual("Analysis Configuration" in labels, number not in MANUAL_IDS)
                self.assertIn("Stock Solution", labels)
                self.assertIn("Coagulation Process", labels)
                self.assertEqual(
                    sum("Chem: ALUMINUM SULFATE" in text for text in labels), len(trials(row))
                )
                self.assertFalse(any("Not recorded" in text for text in labels))
                self.assertTrue(
                    any(text.startswith("Session Finished: 2026-12-") for text in labels)
                )
                duration = {1: "00:30:00", 2: "01:00:00", 3: "01:30:00"}[len(trials(row))]
                self.assertIn("Session Duration: " + duration, labels)
                self.assertEqual(row, RECORDS[number - 1])


if __name__ == "__main__":
    unittest.main()
