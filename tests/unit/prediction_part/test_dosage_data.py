"""Pure Python tests for the mock responses and validation selection."""

import json
import unittest
from copy import deepcopy

from app.mock_data.dosage_data import (
    advanced_dosage_recommendation_payload,
    dosage_recommendation_payload,
    manual_prediction_input,
    mock_predicted_alkalinity,
    mock_sensor_readings,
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
        self.assertEqual(data["main_prediction"]["predicted_treatment"], "ALUMINUM_SULFATE")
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
        self.assertEqual(data["alternative_prediction"]["predicted_treatment"], "ALUMINUM_SULFATE")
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

    def test_standard_fixture_has_four_sensor_readings_and_estimated_alkalinity(self):
        self.assertEqual(
            set(mock_sensor_readings), {"ph", "turbidity", "temperature", "conductivity"}
        )
        self.assertEqual(
            dosage_recommendation_payload["raw_water_quality"],
            {**mock_sensor_readings, "alkalinity": mock_predicted_alkalinity, "flow_rate": None},
        )

    def test_manual_and_example_dicts_are_independent(self):
        self.assertEqual(self.manual, manual_prediction_input)
        self.assertIsNot(
            advanced_dosage_recommendation_payload["raw_water_quality"], manual_prediction_input
        )
        self.assertIsNot(
            dosage_recommendation_payload["main_prediction"]["concentration_configuration"],
            advanced_dosage_recommendation_payload["alternative_prediction"][
                "concentration_configuration"
            ],
        )


if __name__ == "__main__":
    unittest.main()
