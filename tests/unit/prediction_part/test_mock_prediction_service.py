"""Exercise the mock service through its public signals, without device or model calls."""

import json
import os
from copy import deepcopy
from datetime import datetime
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from app.mock_data import dosage_data as examples
from app.mock_data.dosage_data import ALTERNATIVE, ALUM, MAIN, PACL
from app.mock_services.mock_prediction_service import MockPredictionService
from app.mock_data.settings_payload import settings_payload


class MockPredictionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.settings = deepcopy(settings_payload)
        self.manual = dict(examples.manual_prediction_input)
        self.service = MockPredictionService(
            lambda: self.settings, delay_ms=0, pacl_stock_mg_per_ml=3
        )
        self.results, self.failures, self.validated, self.rejected = [], [], [], []
        self.service.prediction_completed.connect(self.results.append)
        self.service.prediction_failed.connect(self.failures.append)
        self.service.validation_prepared.connect(self.validated.append)
        self.service.validation_failed.connect(self.rejected.append)
        self.addCleanup(self.service.deleteLater)
        self.addCleanup(self.service.cancel_prediction)

    def standard(self):
        before = len(self.results)
        self.service.start_water_analysis()
        QCoreApplication.processEvents()
        self.assertEqual(len(self.results), before + 1, self.failures)
        return self.results[-1]

    def advanced(self):
        before = len(self.results)
        self.service.run_advanced_prediction(self.manual)
        self.assertEqual(len(self.results), before + 1, self.failures)
        return self.results[-1]

    def test_examples_do_not_consume_live_ids(self):
        self.assertEqual(examples.dosage_recommendation_payload["id"], 1)
        self.assertEqual(examples.advanced_dosage_recommendation_payload["id"], 2)
        first, second = self.standard(), self.advanced()
        self.assertEqual(
            [first["sample_ref_number"], second["sample_ref_number"]], ["SMPL-0001", "SMPL-0002"]
        )
        self.assertEqual([first["id"], second["id"]], [1, 2])
        self.assertNotEqual(first["analysis_request_id"], second["analysis_request_id"])
        for result in (first, second):
            self.assertEqual(UUID(result["analysis_request_id"]).version, 4)
            self.assertEqual(
                datetime.fromisoformat(result["analyzed_at"]).utcoffset().total_seconds(), 0
            )
            self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_runtime_responses_match_fixed_examples_except_time_and_request_id(self):
        for actual, expected in (
            (self.standard(), examples.dosage_recommendation_payload),
            (self.advanced(), examples.advanced_dosage_recommendation_payload),
        ):
            data = deepcopy(actual)
            for key in ("analysis_request_id", "analyzed_at"):
                data[key] = expected[key]
            self.assertEqual(data, expected)

    def test_new_service_starts_its_own_sequence(self):
        self.advanced()
        other = MockPredictionService(lambda: self.settings, parent=self.service)
        results = []
        other.prediction_completed.connect(results.append)
        other.run_advanced_prediction(self.manual)
        self.assertEqual(results[0]["sample_ref_number"], "SMPL-0001")
        self.assertEqual(self.advanced()["sample_ref_number"], "SMPL-0002")

    def test_sensor_workflow_uses_analysis_settings_and_model_zero(self):
        with (
            patch.object(
                self.service,
                "_simulate_sensor_readings",
                wraps=self.service._simulate_sensor_readings,
            ) as sensor,
            patch.object(
                self.service, "_simulate_alkalinity_prediction", return_value=73.0
            ) as estimate,
        ):
            data = self.standard()
            sensor.assert_called_once_with(self.settings["analysis_config"])
            estimate.assert_called_once_with(examples.mock_sensor_readings)
        self.assertEqual(data["raw_water_quality"]["alkalinity"], 73.0)
        self.assertEqual(data["alkalinity_source"], "estimated")
        self.assertIsNone(data["raw_water_quality"]["flow_rate"])

    def test_manual_preserves_zero_flow_and_skips_sensor_and_estimator(self):
        self.manual.update(flow_rate=0, ph=7.8)
        with (
            patch.object(self.service, "_simulate_sensor_readings") as sensor,
            patch.object(self.service, "_simulate_alkalinity_prediction") as estimate,
        ):
            data = self.advanced()
            sensor.assert_not_called()
            estimate.assert_not_called()
        self.assertFalse(self.service.is_busy)
        self.assertEqual(data["raw_water_quality"], self.manual)
        self.assertIsNone(data["analysis_config"])
        self.manual["ph"] = 1
        self.assertEqual(data["raw_water_quality"]["ph"], 7.8)

    def test_duplicate_requests_are_ignored_until_standard_finishes(self):
        self.service.start_water_analysis()
        self.service.start_water_analysis()
        self.service.run_advanced_prediction(self.manual)
        QCoreApplication.processEvents()
        self.assertEqual(len(self.results), 1)
        self.assertEqual(self.results[0]["input_source"], "esp32")
        self.assertFalse(self.failures)
        self.assertEqual(self.advanced()["id"], 2)

    def test_cancel_has_no_late_result_and_costs_no_id(self):
        cancelled = []
        self.service.prediction_cancelled.connect(lambda: cancelled.append(True))
        self.service.start_water_analysis()
        self.service.cancel_prediction()
        self.service.cancel_prediction()
        QCoreApplication.processEvents()
        self.assertEqual(cancelled, [True])
        self.assertFalse(self.results or self.failures or self.service.is_busy)
        self.assertEqual(self.advanced()["id"], 1)

    def test_invalid_manual_requests_never_consume_a_sample(self):
        invalid = [None, {}, {"ph": 7}, {**self.manual, "extra": 1}, {**self.manual, "ph": 14.1}]
        invalid += [
            {**self.manual, "flow_rate": v}
            for v in (None, "", -1, 1001, True, float("nan"), float("inf"))
        ]
        for params in invalid:
            self.service.run_advanced_prediction(params)
        self.assertEqual(len(self.failures), len(invalid))
        self.assertFalse(self.results)
        self.assertEqual(self.advanced()["id"], 1)

    def test_analysis_requires_active_settings(self):
        for bad in (None, {}, {**settings_payload, "is_active": False}):
            self.settings = bad
            self.service.start_water_analysis()
            self.service.run_advanced_prediction(self.manual)
        self.assertEqual(len(self.failures), 6)
        self.assertFalse(self.results or self.service.is_busy)

    def test_bad_stirring_configuration_blocks_standard_only(self):
        self.settings["analysis_config"]["stirring_duration"] = 0
        self.service.start_water_analysis()
        self.assertTrue(self.failures)
        self.assertEqual(self.advanced()["id"], 1)

    def test_in_flight_settings_and_result_are_independent(self):
        self.settings["id"] = 7
        stock = self.settings["concentration_config"]
        stock.update(stock_solution_volume_l=2, alum_mass_g=6)
        self.service.start_water_analysis()
        stock["alum_mass_g"] = 8
        self.settings["analysis_config"]["stirring_speed"] = 555
        QCoreApplication.processEvents()
        result = self.results[0]
        self.assertEqual(result["settings_id"], 7)
        self.assertEqual(result["analysis_config"]["stirring_speed"], 120)
        self.assertEqual(result[MAIN]["concentration_configuration"]["alum_mass_g"], 6)
        self.assertAlmostEqual(result[MAIN]["volume_to_dispense"], 28 / 3)
        result[MAIN]["concentration_configuration"]["alum_mass_g"] = 99
        self.assertEqual(stock["alum_mass_g"], 8)
        self.assertEqual(self.standard()[MAIN]["volume_to_dispense"], 7)

    def test_both_roles_use_one_volume_field(self):
        for result in (self.standard(), self.advanced()):
            self.assertEqual(set(result[MAIN]), set(result[ALTERNATIVE]))
            for item in (result[MAIN], result[ALTERNATIVE]):
                self.assertNotIn("comparison_volume_ml", item)
                self.assertNotIn("comparison_stock_mg_per_ml", item)
                self.assertAlmostEqual(
                    item["volume_to_dispense"] * item["stock_concentration_mg_per_ml"],
                    item["predicted_dosage"] * result["raw_sample_volume_ml"] / 1000,
                )

    def test_changing_one_stock_does_not_change_the_other(self):
        self.settings["concentration_config"]["alum_mass_g"] = 4
        data = self.advanced()
        self.assertEqual(data[MAIN]["volume_to_dispense"], 7)
        self.assertEqual(data[ALTERNATIVE]["volume_to_dispense"], 8)
        self.service.pacl_stock_mg_per_ml = 6
        changed = self.advanced()
        self.assertEqual(changed[MAIN]["volume_to_dispense"], 3.5)
        self.assertEqual(changed[ALTERNATIVE]["volume_to_dispense"], 8)

    def test_missing_pacl_stock_retains_prediction_in_both_positions(self):
        self.service.pacl_stock_mg_per_ml = None
        for item in (self.standard()[ALTERNATIVE], self.advanced()[MAIN]):
            self.assertEqual(item["predicted_treatment"], PACL)
            self.assertGreater(item["predicted_dosage"], 0)
            self.assertIs(item["treatment_supported"], False)
            for key in (
                "stock_concentration_mg_per_ml",
                "volume_to_dispense",
                "concentration_configuration",
            ):
                self.assertIsNone(item[key])

    def test_calculation_failures_release_service_and_preserve_first_id(self):
        for v in (0, -1, True, "2", float("inf"), float("nan")):
            self.service.pacl_stock_mg_per_ml = v
            self.service.start_water_analysis()
            QCoreApplication.processEvents()
            self.assertFalse(self.service.is_busy)
            self.service.pacl_stock_mg_per_ml = 3
            for field in ("stock_solution_volume_l", "alum_mass_g"):
                self.settings["concentration_config"][field] = v
                self.service.run_advanced_prediction(self.manual)
                self.settings = deepcopy(settings_payload)
        self.assertFalse(self.results)
        self.assertEqual(len(self.failures), 18)
        self.assertEqual(self.standard()["sample_ref_number"], "SMPL-0001")

    def test_ranking_is_read_from_the_mock_output(self):
        with patch.dict(examples.mock_model_predictions["standard"], recommended_chemical=PACL):
            data = self.standard()
        self.assertEqual(data[MAIN]["predicted_treatment"], PACL)
        self.assertEqual(data[ALTERNATIVE]["predicted_treatment"], ALUM)
        self.service.prepare_validation(data, ALTERNATIVE)
        self.assertEqual(self.validated[0][ALTERNATIVE]["volume_to_dispense"], 14)

    def test_validation_is_copy_only_and_keeps_both_predictions_unrounded(self):
        self.service.pacl_stock_mg_per_ml = 11
        for result, role in ((self.standard(), MAIN), (self.advanced(), ALTERNATIVE)):
            original = deepcopy(result)
            self.service.prepare_validation(result, role)
            payload = self.validated[-1]
            self.assertEqual(payload, {**original, "selected_for_validation": role})
            payload[role]["concentration_configuration"]["alum_mass_g"] = 999
            self.assertEqual(result, original)
        self.assertAlmostEqual(self.validated[-1][MAIN]["volume_to_dispense"], 21 / 11)
        self.assertEqual(self.standard()["id"], 3)

    def test_pacl_cannot_pass_even_with_forged_support_flag(self):
        for result, role in ((self.standard(), ALTERNATIVE), (self.advanced(), MAIN)):
            self.service.prepare_validation(result, role)
            result[role].update(
                treatment_supported=True,
                concentration_configuration=self.settings["concentration_config"],
            )
            self.service.prepare_validation(result, role)
        self.assertFalse(self.validated)
        self.assertEqual(len(self.rejected), 4)
        self.assertTrue(all("Only aluminum sulfate" in x for x in self.rejected))

    def test_invalid_selection_status_or_sample_is_rejected(self):
        data = self.standard()
        for key in (None, "", "recommendation", ALTERNATIVE, PACL):
            self.service.prepare_validation(data, key)
        self.service.prepare_validation({**data, "raw_sample_volume_ml": 900}, MAIN)
        self.service.prepare_validation({**data, "status": "pending"}, MAIN)
        self.assertEqual(len(self.rejected), 7)
        self.assertFalse(self.validated)

    def test_invalid_alum_selection_is_rejected(self):
        result = self.standard()
        for field, value in (
            ("volume_to_dispense", None),
            ("volume_to_dispense", 999),
            ("predicted_dosage", 0),
            ("treatment_supported", False),
            ("stock_concentration_mg_per_ml", None),
            ("stock_concentration_mg_per_ml", 3),
            ("concentration_configuration", None),
        ):
            data = deepcopy(result)
            data[MAIN][field] = value
            self.service.prepare_validation(data, MAIN)
        self.assertFalse(self.validated)
        self.assertEqual(len(self.rejected), 7)

    def test_validation_rechecks_current_settings_and_active_work(self):
        data = self.standard()
        self.service.start_water_analysis()
        self.service.prepare_validation(data, MAIN)
        self.service.cancel_prediction()
        self.settings["id"] = 2
        self.service.prepare_validation(data, MAIN)
        self.settings = None
        self.service.prepare_validation(data, MAIN)
        self.assertFalse(self.validated)
        self.assertEqual(len(self.rejected), 3)
