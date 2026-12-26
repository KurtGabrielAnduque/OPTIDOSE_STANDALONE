"""Pure Python tests for the mock responses and validation selection."""

import json
import unittest
from copy import deepcopy
from datetime import datetime
from uuid import UUID

from app.mock_data.dosage_data import (
    advanced_dosage_recommendation_payload,
    build_mock_prediction,
    build_validation_payload,
    dosage_recommendation_payload,
)
from app.mock_data.settings_payload import settings_payload


class PredictionDataTests(unittest.TestCase):
    def setUp(self):
        self.settings = deepcopy(settings_payload)
        self.manual = deepcopy(advanced_dosage_recommendation_payload["raw_water_quality"])

    def test_standard_example(self):
        data = dosage_recommendation_payload
        self.assertEqual(data["prediction_mode"], "standard")
        self.assertEqual(data["input_source"], "esp32")
        self.assertEqual(data["analysis_config"], self.settings["analysis_config"])
        self.assertEqual(data["alkalinity_source"], "estimated")
        self.assertIsNone(data["raw_water_quality"]["flow_rate"])
        self.assertEqual(data["main_prediction"]["predicted_treatment"], "ALUMINA")
        self.assertEqual(data["main_prediction"]["predicted_dosage"], 28)
        self.assertEqual(data["main_prediction"]["volume_to_dispense"], 14)
        self.assertEqual(data["alternative_prediction"]["predicted_treatment"], "PACL")

    def test_advanced_example(self):
        data = advanced_dosage_recommendation_payload
        self.assertEqual(data["prediction_mode"], "advance")
        self.assertEqual(data["input_source"], "manual")
        self.assertEqual(data["alkalinity_source"], "manual")
        self.assertIsNone(data["analysis_config"])
        self.assertEqual(data["raw_water_quality"]["flow_rate"], 800)
        self.assertEqual(data["main_prediction"]["predicted_treatment"], "PACL")
        self.assertEqual(data["main_prediction"]["predicted_dosage"], 21)
        self.assertEqual(data["alternative_prediction"]["predicted_treatment"], "ALUMINA")
        self.assertEqual(data["alternative_prediction"]["predicted_dosage"], 32)
        self.assertEqual(data["alternative_prediction"]["volume_to_dispense"], 16)

    def test_json_contract_has_two_distinct_unselected_predictions(self):
        for data in (dosage_recommendation_payload, advanced_dosage_recommendation_payload):
            self.assertTrue(data["is_mock"])
            self.assertEqual(data["status"], "prediction_complete")
            self.assertIsNone(data["selected_for_validation"])
            self.assertNotIn("recommendation", data)
            self.assertNotEqual(data["main_prediction"]["id"], data["alternative_prediction"]["id"])
            self.assertEqual(data["raw_sample_volume_ml"], 1000)
            self.assertEqual(data["settings_id"], self.settings["id"])
            self.assertEqual(json.loads(json.dumps(data, allow_nan=False)), data)

    def test_new_results_have_distinct_request_and_sample_ids(self):
        first = build_mock_prediction(self.settings)
        second = build_mock_prediction(self.settings)
        for key in ("id", "sample_ref_number", "analysis_request_id"):
            self.assertNotEqual(first[key], second[key])
        self.assertEqual(UUID(second["analysis_request_id"]).version, 4)
        self.assertIsNotNone(datetime.fromisoformat(second["analyzed_at"]).tzinfo)

    def test_manual_zero_is_different_from_missing_flow(self):
        self.manual.update(flow_rate=0, ph=7.8)
        data = build_mock_prediction(self.settings, self.manual)
        self.assertEqual(data["raw_water_quality"], self.manual)
        self.manual["ph"] = 1
        self.assertEqual(data["raw_water_quality"]["ph"], 7.8)
        self.assertEqual(data["raw_water_quality"]["flow_rate"], 0)

    def test_missing_or_invalid_manual_data_is_rejected(self):
        cases = [{}, {"ph": 7}, {**self.manual, "ph": 15}]
        for value in (None, "", float("nan"), float("inf"), -1, 1001, False):
            cases.append({**self.manual, "flow_rate": value})
        for params in cases:
            with self.subTest(params=params), self.assertRaises(ValueError):
                build_mock_prediction(self.settings, params)

    def test_active_settings_are_required(self):
        for cfg in (None, {}, {**self.settings, "is_active": False}):
            with self.subTest(settings=cfg), self.assertRaises(ValueError):
                build_mock_prediction(cfg)

    def test_stock_snapshot_is_independent_and_sample_stays_one_liter(self):
        self.settings["id"] = 7
        stock = self.settings["concentration_config"]
        stock.update(stock_solution_volume_l=2, alum_mass_g=6)
        data = build_mock_prediction(self.settings)
        stock["alum_mass_g"] = 8
        self.settings["analysis_config"]["stirring_speed"] = 555
        self.assertEqual(data["settings_id"], 7)
        self.assertEqual(data["raw_sample_volume_ml"], 1000)
        self.assertEqual(data["analysis_config"]["stirring_speed"], 120)
        alum = data["main_prediction"]
        self.assertEqual(alum["concentration_configuration"]["alum_mass_g"], 6)
        self.assertAlmostEqual(alum["volume_to_dispense"], 28 / 3)

    def test_predictions_share_one_volume_field_and_matching_keys(self):
        for params in (None, self.manual):
            data = build_mock_prediction(self.settings, params, pacl_stock_mg_per_ml=3)
            left, right = data["main_prediction"], data["alternative_prediction"]
            self.assertEqual(set(left), set(right))
            for item in (left, right):
                self.assertNotIn("comparison_volume_ml", item)
                self.assertNotIn("comparison_stock_mg_per_ml", item)
                self.assertGreater(item["volume_to_dispense"], 0)
                self.assertAlmostEqual(
                    item["volume_to_dispense"] * item["stock_concentration_mg_per_ml"],
                    item["predicted_dosage"] * data["raw_sample_volume_ml"] / 1000,
                )

    def test_changing_one_stock_only_changes_its_own_volume(self):
        self.settings["concentration_config"]["alum_mass_g"] = 4
        data = build_mock_prediction(self.settings, self.manual, pacl_stock_mg_per_ml=3)
        self.assertEqual(data["main_prediction"]["volume_to_dispense"], 7)
        self.assertEqual(data["alternative_prediction"]["volume_to_dispense"], 8)
        self.assertEqual(data["alternative_prediction"]["stock_concentration_mg_per_ml"], 4)
        changed = build_mock_prediction(self.settings, self.manual, pacl_stock_mg_per_ml=6)
        self.assertEqual(changed["main_prediction"]["volume_to_dispense"], 3.5)
        self.assertEqual(changed["alternative_prediction"]["volume_to_dispense"], 8)

    def test_unrounded_pacl_volume_is_preserved_in_validation_copy(self):
        data = build_mock_prediction(self.settings, self.manual, pacl_stock_mg_per_ml=11)
        payload = build_validation_payload(data, "alternative_prediction")
        self.assertAlmostEqual(payload["main_prediction"]["volume_to_dispense"], 21 / 11)
        self.assertEqual(payload["alternative_prediction"]["volume_to_dispense"], 16)
        self.assertEqual(payload["selected_for_validation"], "alternative_prediction")

    def test_unknown_pacl_stock_never_uses_alum_settings(self):
        for params, key in [(None, "alternative_prediction"), (self.manual, "main_prediction")]:
            data = build_mock_prediction(self.settings, params, pacl_stock_mg_per_ml=None)
            pacl = data[key]
            self.assertIs(pacl["treatment_supported"], False)
            for field in (
                "stock_concentration_mg_per_ml",
                "volume_to_dispense",
                "concentration_configuration",
            ):
                self.assertIsNone(pacl[field])

    def test_separate_pacl_stock_is_comparison_only_in_both_positions(self):
        for params, key, expected in [
            (None, "alternative_prediction", 6),
            (self.manual, "main_prediction", 7),
        ]:
            data = build_mock_prediction(self.settings, params, pacl_stock_mg_per_ml=3)
            self.assertEqual(data[key]["volume_to_dispense"], expected)
            self.assertEqual(data[key]["stock_concentration_mg_per_ml"], 3)
            self.assertIsNone(data[key]["concentration_configuration"])
            self.assertFalse(data[key]["treatment_supported"])
            with self.assertRaises(ValueError):
                build_validation_payload(data, key)

    def test_invalid_concentrations_are_rejected(self):
        for value in (-1, 0, True, "2", float("inf"), float("nan")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_mock_prediction(self.settings, pacl_stock_mg_per_ml=value)
            for field in ("alum_mass_g", "stock_solution_volume_l"):
                cfg = deepcopy(self.settings)
                cfg["concentration_config"][field] = value
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    build_mock_prediction(cfg)

    def test_validate_main_or_alternative_preserves_original_ranking(self):
        for params, key in [(None, "main_prediction"), (self.manual, "alternative_prediction")]:
            data = build_mock_prediction(self.settings, params)
            original = deepcopy(data)
            result = build_validation_payload(data, key)
            self.assertEqual(result, {**original, "selected_for_validation": key})
            result[key]["concentration_configuration"]["alum_mass_g"] = 99
            self.assertEqual(data, original)

    def test_support_flag_cannot_enable_pacl(self):
        data = build_mock_prediction(self.settings, self.manual, pacl_stock_mg_per_ml=3)
        # An otherwise valid stock and volume must never override the chemical check.
        data["main_prediction"].update(
            treatment_supported=True,
            concentration_configuration={"alum_mass_g": 3.0, "stock_solution_volume_l": 1.0},
        )
        with self.assertRaises(ValueError):
            build_validation_payload(data, "main_prediction")

    def test_invalid_validation_selection_is_rejected(self):
        data = build_mock_prediction(self.settings)
        for key in (None, "", "recommendation", "alternative_prediction", "PACL"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                build_validation_payload(data, key)

    def test_invalid_alum_target_is_rejected(self):
        for changes in (
            {"volume_to_dispense": None},
            {"volume_to_dispense": 999},
            {"predicted_dosage": 0},
            {"treatment_supported": False},
            {"concentration_configuration": None},
            {"stock_concentration_mg_per_ml": None},
            {"stock_concentration_mg_per_ml": 3.0},
        ):
            data = build_mock_prediction(self.settings)
            data["main_prediction"].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                build_validation_payload(data, "main_prediction")


if __name__ == "__main__":
    unittest.main()
