"""Example inputs and expected responses. Importing this module never runs a prediction.

The two reference responses use fixed IDs, times and example stock values.
Only MockPredictionService assigns IDs to operator requests. Its live mock
outputs come from mock_model_predictions and the active Settings snapshot.
"""

RAW_SAMPLE_VOLUME_ML = 1000
# Fictional PACl strength for this UI simulation. None means unknown stock.
MOCK_PACL_STOCK_MG_PER_ML: float | None = 3.0

ALUM = "ALUMINUM_SULFATE"
PACL = "PACL"
MAIN = "main_prediction"
ALTERNATIVE = "alternative_prediction"

mock_sensor_readings = {
    "turbidity": 200.0,
    "ph": 6.0,
    "conductivity": 100.0,
    "temperature": 25.0,
}
mock_predicted_alkalinity = 40.0  # Simulates Model 0.

manual_prediction_input = {
    "turbidity": 350.0,
    "ph": 7.4,
    "conductivity": 125.0,
    "temperature": 27.0,
    "alkalinity": 52.0,
    "flow_rate": 800.0,  # MLD
}

# Two fixed demo rankings for exercising both branches before models are available.
mock_model_predictions = {
    "standard": {
        "aluminum_sulfate_dosage": 28.0,
        "pacl_dosage": 18.0,
        "recommended_chemical": ALUM,
    },
    "advance": {
        "aluminum_sulfate_dosage": 32.0,
        "pacl_dosage": 21.0,
        "recommended_chemical": PACL,
    },
}

# Illustrative responses for tests and card previews only. They do not seed history.
dosage_recommendation_payload = {
    "id": 1,
    "analysis_request_id": "550e8400-e29b-41d4-a716-446655440000",
    "sample_ref_number": "SMPL-0001",
    "settings_id": 1,
    "is_mock": True,
    "prediction_mode": "standard",
    "input_source": "esp32",
    "analysis_config": {"stirring_speed": 120, "stirring_duration": 60},
    "alkalinity_source": "estimated",
    "raw_sample_volume_ml": RAW_SAMPLE_VOLUME_ML,
    "raw_water_quality": {**mock_sensor_readings, "alkalinity": 40.0, "flow_rate": None},
    "main_prediction": {
        "id": 1,
        "predicted_treatment": ALUM,
        "predicted_dosage": 28.0,
        "treatment_supported": True,
        "volume_to_dispense": 14.0,
        "stock_concentration_mg_per_ml": 2.0,
        "concentration_configuration": {"stock_solution_volume_l": 1.0, "alum_mass_g": 2.0},
    },
    "alternative_prediction": {
        "id": 2,
        "predicted_treatment": PACL,
        "predicted_dosage": 18.0,
        "treatment_supported": False,
        "volume_to_dispense": 6.0,
        "stock_concentration_mg_per_ml": 3.0,
        "concentration_configuration": None,
    },
    "selected_for_validation": None,
    "status": "prediction_complete",
    "analyzed_at": "2026-12-01T01:00:00Z",
}

advanced_dosage_recommendation_payload = {
    "id": 2,
    "analysis_request_id": "550e8400-e29b-41d4-a716-446655440001",
    "sample_ref_number": "SMPL-0002",
    "settings_id": 1,
    "is_mock": True,
    "prediction_mode": "advance",
    "input_source": "manual",
    "analysis_config": None,
    "alkalinity_source": "manual",
    "raw_sample_volume_ml": RAW_SAMPLE_VOLUME_ML,
    "raw_water_quality": {**manual_prediction_input},
    "main_prediction": {
        "id": 4,
        "predicted_treatment": PACL,
        "predicted_dosage": 21.0,
        "treatment_supported": False,
        "volume_to_dispense": 7.0,
        "stock_concentration_mg_per_ml": 3.0,
        "concentration_configuration": None,
    },
    "alternative_prediction": {
        "id": 3,
        "predicted_treatment": ALUM,
        "predicted_dosage": 32.0,
        "treatment_supported": True,
        "volume_to_dispense": 16.0,
        "stock_concentration_mg_per_ml": 2.0,
        "concentration_configuration": {"stock_solution_volume_l": 1.0, "alum_mass_g": 2.0},
    },
    "selected_for_validation": None,
    "status": "prediction_complete",
    "analyzed_at": "2026-12-01T01:05:00Z",
}
