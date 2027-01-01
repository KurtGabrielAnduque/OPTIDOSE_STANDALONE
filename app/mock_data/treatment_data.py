"""OptiDose Treatment examples. Importing this module never starts or saves a session.

Index 0 follows Standard analysis through a successful retest.
Index 1 follows Advanced analysis through a confirmed above-target save.
The lists are independent snapshots of the same two examples.
"""

from copy import deepcopy
from uuid import NAMESPACE_URL, uuid5

from app.mock_data.dosage_data import (
    ALTERNATIVE,
    ALUM,
    MAIN,
    advanced_dosage_recommendation_payload,
    dosage_recommendation_payload,
)
from app.mock_data.settings_payload import settings_payload
from app.utils.dosage_utils import calculate_dispense_volume
from app.utils.treatment_utils import get_latest_completed_trial, turbidity_status


# The standalone Prediction examples start from empty history. These fixed
# expectations describe the next two results in the app with 20 saved sessions.
# They never initialize or advance any live service counter.
def _app_prediction(
    source: dict, *, ref: str, prediction_id: int, alum_id: int, pacl_id: int, analyzed_at: str
) -> dict:
    sample = deepcopy(source)
    sample.update(
        id=prediction_id,
        sample_ref_number=ref,
        analysis_request_id=str(uuid5(NAMESPACE_URL, f"urn:optidose:mock-treatment:{ref}")),
        analyzed_at=analyzed_at,
    )
    for role in (MAIN, ALTERNATIVE):
        choice = sample[role]
        choice["id"] = alum_id if choice["predicted_treatment"] == ALUM else pacl_id
    return sample


app_prediction_examples = [
    _app_prediction(
        dosage_recommendation_payload, ref="SMPL-0021", prediction_id=1021,
        alum_id=2041, pacl_id=2042, analyzed_at="2026-12-21T01:00:00Z",
    ),
    _app_prediction(
        advanced_dosage_recommendation_payload, ref="SMPL-0022", prediction_id=1022,
        alum_id=2043, pacl_id=2044, analyzed_at="2026-12-22T01:05:00Z",
    ),
]


# A. Inputs after the operator selects an eligible prediction in MainWindow.
def _treatment_input(prediction: dict, role: str) -> dict:
    sample = deepcopy(prediction)
    selected = sample[role]
    if selected["predicted_treatment"] != ALUM or selected["treatment_supported"] is not True:
        raise ValueError("The Treatment examples require a supported aluminum sulfate prediction.")
    sample["selected_for_validation"] = role
    sample["recommendation"] = deepcopy(selected)
    return sample


final_data_for_prediction_page = [
    _treatment_input(app_prediction_examples[0], MAIN),
    _treatment_input(app_prediction_examples[1], ALTERNATIVE),
]


# B. Snapshot the same Settings fields MainWindow supplies to Treatment.
def _procedure_snapshot() -> dict:
    return {key: deepcopy(settings_payload[key]) for key in ("id", "name", "coagulation_config")}


# C. Initial sessions have no validation ID or trial IDs yet.
def _initial_session(sample: dict) -> dict:
    session = deepcopy(sample)
    session["validation"] = {
        "session_started_at": None,
        "finished_session_at": None,
        "treatment_procedure_configuration": _procedure_snapshot(),
        "validation_trials": [],
        "final_validated_dosage": None,
        "overall_status": "in_progress",
    }
    return session


initial_validation_data = [_initial_session(sample) for sample in final_data_for_prediction_page]


# D. One complete device response per example, delivered after assessment.
# Both prediction modes use these fixed values for UI testing.
mock_assessment_readings = (
    {"turbidity": 15.20, "ph": 6.0, "conductivity": 100.0, "temperature": 25.0},
    {"turbidity": 1.20, "ph": 5.9, "conductivity": 105.0, "temperature": 25.0},
)

# The stored record keeps the nullable field used by History.
_first_readings = {**mock_assessment_readings[0], "alkalinity": None}
_retest_readings = {**mock_assessment_readings[1], "alkalinity": None}


def _trial(
    session: dict,
    *,
    trial_id: int,
    trial_no: int,
    readings: dict,
    adjusted_dose: float | None = None,
) -> dict:
    selected = session["recommendation"]
    dose = selected["predicted_dosage"]
    volume = selected["volume_to_dispense"]
    if adjusted_dose is not None:
        dose = adjusted_dose
        volume = float(
            calculate_dispense_volume(
                dose, session["raw_sample_volume_ml"], selected["stock_concentration_mg_per_ml"]
            )
        )
    return {
        "id": trial_id,
        "trial_no": trial_no,
        "is_mock": True,
        "mock_source_trial": trial_no,
        "applied_chemical": selected["predicted_treatment"],
        "applied_dosage": dose,
        "applied_volume": volume,
        "resulting_water_quality": deepcopy(readings),
        "status": turbidity_status(readings["turbidity"]),
    }


# E. Expected records after saving. IDs are fixed examples, never runtime counters.
def _saved_example(
    initial: dict,
    *,
    record_id: int,
    started_at: str,
    finished_at: str,
    trials: list[dict],
    above_target_confirmed: bool,
) -> dict:
    record = deepcopy(initial)
    record["prediction_id"] = record.pop("id")
    record["id"] = record_id
    record.pop("status")
    last = get_latest_completed_trial(trials)
    if last is None or last["trial_no"] != len(trials):
        raise ValueError("Check the final trial of this example.")
    passed = last["status"] == "passed"
    if above_target_confirmed != (last["status"] == "failed"):
        raise ValueError("Check the confirmation flag for this example's last trial.")
    record["validation"].update(
        id=record_id,
        session_started_at=started_at,
        finished_session_at=finished_at,
        validation_trials=deepcopy(trials),
        final_validated_dosage=last["applied_dosage"] if passed else None,
        overall_status="validated" if passed else "not_validated",
        above_target_confirmed=above_target_confirmed,
    )
    return record


_standard, _advanced = initial_validation_data
validation_result_data = [
    _saved_example(
        _standard,
        record_id=21,
        started_at="2026-12-21T01:45:00Z",
        finished_at="2026-12-21T02:45:00Z",
        trials=[
            _trial(_standard, trial_id=35, trial_no=1, readings=_first_readings),
            _trial(
                _standard,
                trial_id=36,
                trial_no=2,
                readings=_retest_readings,
                adjusted_dose=30.0,
            ),
        ],
        above_target_confirmed=False,
    ),
    _saved_example(
        _advanced,
        record_id=22,
        started_at="2026-12-22T01:20:00Z",
        finished_at="2026-12-22T01:50:00Z",
        trials=[
            _trial(_advanced, trial_id=37, trial_no=1, readings=_first_readings),
        ],
        above_target_confirmed=True,
    ),
]
