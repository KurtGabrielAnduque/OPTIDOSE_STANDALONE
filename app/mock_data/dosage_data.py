# import all necessary libraries for creating the mock data for simulation
from copy import deepcopy
from datetime import datetime, timezone
from itertools import count
from math import isclose
from sys import float_info
from uuid import uuid4

from app.mock_data.settings_payload import settings_payload

RAW_SAMPLE_VOLUME_ML = 1000 # this one is constant because our system only support 1L raw water sample


# since our system only support the configuration of the ALUMINUM SULFATE and its contianer
# for now we create a mock concentration so we can provide a computation of volume to dispense
# base on the predicted PACL dosage
MOCK_PACL_STOCK_MG_PER_ML: float | None = 3.0

# Retain the existing internal identifier for compatibility with OptiDose.
ALUM = "ALUMINA"  # Display as "Aluminum sulfate".
PACL = "PACL" 
MAIN = "main_prediction" # this property is use so system know which checmical is predicted by the model to be used
ALTERNATIVE = "alternative_prediction" # this property is used to show the prediction in chemical that is not predicted by the system
# so operator can also test its effectiveness

_SENSOR_EXAMPLE = {
    "turbidity": 200.0,
    "ph": 6.0,
    "conductivity": 100.0,
    "temperature": 25.0,
    "alkalinity": 40.0,  # Simulated Model 0 estimate.
    "flow_rate": None,  # No flow-rate measurement in standard mode.
}
# Same ranges and units as the manual input modal. Flow rate is in MLD.
_MANUAL_LIMITS = {
    "turbidity": 5000,
    "ph": 14,
    "conductivity": 10000,
    "temperature": 60,
    "alkalinity": 1000,
    "flow_rate": 1000,
}
_sample_ids = count(1)


def _positive(value: float, label: str) -> float:
    if type(value) not in (int, float) or not 0 < value <= float_info.max:
        raise ValueError(f"{label} must be a positive finite number.")
    return float(value)

# This function checks whether the operator supplied all six required parameters.
def _manual_readings(params: dict) -> dict:
    if not isinstance(params, dict) or set(params) != set(_MANUAL_LIMITS):
        raise ValueError("Enter all six manual readings, including flow rate.")
    for key, maximum in _MANUAL_LIMITS.items():
        if type(params[key]) not in (int, float) or not 0 <= params[key] <= maximum:
            raise ValueError(f"Check the value of {key}.")
    return dict(params)


def _alum_strength(stock: dict) -> float:
    if not isinstance(stock, dict):
        raise ValueError("Aluminum sulfate stock settings are required.")
    grams = _positive(stock.get("alum_mass_g"), "Aluminum sulfate mass")
    liters = _positive(stock.get("stock_solution_volume_l"), "Final stock volume")
    return grams / liters  # g/L is numerically equal to mg/mL.

# this one is the function for calculation of volume to be present
def _volume_ml(dose_mg_per_l: float, strength_mg_per_ml: float) -> float:
    """Keep full precision until display. The sample and stock volumes are separate."""
    dose = _positive(dose_mg_per_l, "Dose")
    strength = _positive(strength_mg_per_ml, "Stock concentration")
    volume = dose * (RAW_SAMPLE_VOLUME_ML / 1000) / strength
    # folowing the C1V1 = C2V2 formula
    return _positive(volume, "Calculated volume")


def _prediction(
    prediction_id: int,
    chemical: str,
    dose: float,
    strength: float | None,
    stock_config: dict | None = None,
) -> dict:
    """Return the same fields for both chemicals. Missing stock means unknown volume."""
    return {
        "id": prediction_id,
        "predicted_treatment": chemical,
        "predicted_dosage": dose,  # mg/L
        "treatment_supported": chemical == ALUM,
        "volume_to_dispense": _volume_ml(dose, strength) if strength is not None else None,
        "stock_concentration_mg_per_ml": strength,
        # Only aluminum sulfate has a preparation record in the current Settings page.
        "concentration_configuration": stock_config,
    }


def build_mock_prediction(
    settings: dict,
    manual_params: dict | None = None,
    *,
    pacl_stock_mg_per_ml: float | None = MOCK_PACL_STOCK_MG_PER_ML,
) -> dict:
    """Build a fresh, independent result using a snapshot of active settings."""
    if not isinstance(settings, dict) or settings.get("is_active") is not True:
        raise ValueError("Create an active configuration in Settings first.")

    manual = manual_params is not None
    readings = _manual_readings(manual_params) if manual else _SENSOR_EXAMPLE.copy()
    stock = deepcopy(settings["concentration_config"])
    
    #  demo predictions in mg/L. Each pair belongs to the same sample.
    alum_dose, pacl_dose = (32.0, 21.0) if manual else (28.0, 18.0)
    number = next(_sample_ids)
    alum = _prediction(2 * number - 1, ALUM, alum_dose, _alum_strength(stock), stock)
    pacl = _prediction(2 * number, PACL, pacl_dose, pacl_stock_mg_per_ml)

    return {
        "id": number,
        "analysis_request_id": str(uuid4()), 
        # the id above is important when esp32 finishes the rraw water quality analysis
        # in in order for the service layer to determine which sample ID does it alocate the results
        "sample_ref_number": f"SMPL-{number:04d}",
        "settings_id": settings["id"],
        "is_mock": True,
        "prediction_mode": "advance" if manual else "standard",
        "input_source": "manual" if manual else "esp32",
        "analysis_config": None if manual else deepcopy(settings["analysis_config"]),
        "alkalinity_source": "manual" if manual else "estimated",
        "raw_sample_volume_ml": RAW_SAMPLE_VOLUME_ML,
        "raw_water_quality": readings,
        "main_prediction": pacl if manual else alum,
        "alternative_prediction": alum if manual else pacl,
        "selected_for_validation": None,
        "status": "prediction_complete",
        "analyzed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }

# this build function will check first if the selected checmica is capable of proceeding to the validation page
# wherein if alum is the selected to be validated the operator can proceed to treatment assessment
# if not then rejected
def build_validation_payload(data: dict, selected_key: str) -> dict:
    """Select the viewed aluminum sulfate result only after an explicit validation click."""
    if selected_key not in (MAIN, ALTERNATIVE):
        raise ValueError("Select a prediction to validate.")
    
    if (
        not isinstance(data, dict)
        or data.get("status") != "prediction_complete"
        or data.get("raw_sample_volume_ml") != RAW_SAMPLE_VOLUME_ML
    ):
        raise ValueError("A completed prediction for a 1 L sample is required.")

    chosen = data.get(selected_key)

    if ( # the selected chemical is not alum then reject
        not isinstance(chosen, dict)
        or chosen.get("predicted_treatment") != ALUM
        or chosen.get("treatment_supported") is not True
    ):
        raise ValueError("Only aluminum sulfate can be validated.")

    
    stock = chosen.get("concentration_configuration")
    strength = _alum_strength(stock)
    reported = _positive(chosen.get("stock_concentration_mg_per_ml"), "Stock concentration")
    
    if not isclose(reported, strength, rel_tol=1e-9):
        raise ValueError("Check the aluminum sulfate concentration against the saved stock.")
    
    expected = _volume_ml(chosen.get("predicted_dosage"), strength)
    volume = _positive(chosen.get("volume_to_dispense"), "Dispense volume")

    if not isclose(volume, expected, rel_tol=1e-9):
        raise ValueError("Check the aluminum sulfate volume against the saved stock.")

    payload = deepcopy(data)
    payload["selected_for_validation"] = selected_key
    return payload


# Two examples for reviewing the payload and testing the card in isolation.
# The live UI calls build_mock_prediction() for every new analysis.

# for real life simulation of changing settings its important to import the mock data of the settings
# which is also under a mock service layer so changing the settings will take effect
dosage_recommendation_payload = build_mock_prediction(settings_payload)

advanced_dosage_recommendation_payload = build_mock_prediction(
    settings_payload,
    {
        "turbidity": 350.0,
        "ph": 7.4,
        "conductivity": 125.0,
        "temperature": 27.0,
        "alkalinity": 52.0,
        "flow_rate": 800.0,
    },
)
