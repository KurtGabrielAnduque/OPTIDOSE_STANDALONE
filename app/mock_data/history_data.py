"""Shared OptiDose History and Dashboard examples (Part 5.1).

Each item has the shape of a saved Treatment session. Importing this module
requires no UI, database, device, model, random generator or current clock.
The 20 scenarios are synthetic. Historical sample labels, starts, raw values,
trial doses and four measured results are retained for regression testing.
The two candidate predictions, flow rates, times surrounding the start, and
operator decisions are simulated examples, not laboratory observations.
"""

from copy import deepcopy
from datetime import datetime, timedelta
from typing import NamedTuple
from uuid import NAMESPACE_URL, uuid5

from app.mock_data.dosage_data import (
    ALTERNATIVE,
    ALUM,
    MAIN,
    MOCK_PACL_STOCK_MG_PER_ML,
    PACL,
    RAW_SAMPLE_VOLUME_ML,
)
from app.mock_data.settings_payload import settings_payload
from app.utils.treatment_utils import get_latest_completed_trial, turbidity_status
from app.utils.datetime_utils import parse_timestamp
from app.utils.dosage_utils import calculate_dispense_volume, calculate_stock_concentration


# The reading order is the same for raw and treated water.
class _Raw(NamedTuple):
    turbidity: float
    ph: float
    conductivity: float
    temperature: float
    alkalinity: float
    flow_rate: float | None = None  # MLD, manual input only


class _Trial(NamedTuple):
    dose: float  # Applied ALUM in mg/L
    turbidity: float
    ph: float
    conductivity: float
    temperature: float


class _Scenario(NamedTuple):
    number: int
    started_at: str
    raw: _Raw
    pacl_dose: float  # Separate illustrative model output in mg/L
    trials: tuple[_Trial, ...]
    above_target_confirmed: bool = False


# Trial 1 uses the selected ALUM prediction. Further doses represent retests.
# Each scenario supplies its own readings, including distinct third trials.
# The eight manual examples keep PACl ranked first and select ALUM instead.
_SCENARIOS = (
    _Scenario(
        1, "2026-12-01T01:45:00Z",
        _Raw(200.0, 7.46, 106.0, 28.4, 66.0),
        pacl_dose=18.0,
        trials=(
            _Trial(28.0, 15.20, 7.31, 109.0, 28.4),
            _Trial(30.0, 1.20, 7.08, 108.0, 28.4),
        ),
    ),
    _Scenario(
        2, "2026-12-02T01:45:00Z",
        _Raw(150.0, 7.13, 107.0, 24.6, 64.0, flow_rate=720.0),
        pacl_dose=16.0,
        trials=(
            _Trial(24.0, 2.35, 6.85, 107.0, 24.6),
        ),
    ),
    _Scenario(
        3, "2026-12-03T01:45:00Z",
        _Raw(350.0, 6.80, 266.0, 28.2, 88.0),
        pacl_dose=27.0,
        trials=(
            _Trial(42.0, 8.40, 6.65, 274.0, 28.2),
            _Trial(44.0, 5.80, 6.41, 271.0, 28.2),
            _Trial(46.0, 2.10, 6.60, 270.0, 28.2),
        ),
    ),
    _Scenario(
        4, "2026-12-04T01:45:00Z",
        _Raw(80.0, 7.94, 186.0, 24.6, 83.0),
        pacl_dose=11.0,
        trials=(
            _Trial(16.0, 1.80, 7.85, 197.0, 24.6),
        ),
    ),
    _Scenario(
        5, "2026-12-05T01:45:00Z",
        _Raw(500.0, 6.90, 111.0, 28.4, 50.0, flow_rate=860.0),
        pacl_dose=37.0,
        trials=(
            _Trial(58.0, 12.60, 6.41, 123.0, 28.4),
            _Trial(60.0, 6.20, 6.60, 122.0, 28.4),
            _Trial(62.0, 3.40, 6.76, 113.0, 28.4),
        ),
    ),
    _Scenario(
        6, "2026-12-06T01:45:00Z",
        _Raw(120.0, 7.49, 297.0, 25.7, 45.0, flow_rate=685.0),
        pacl_dose=13.0,
        trials=(
            _Trial(20.0, 4.20, 7.06, 300.0, 25.7),
        ),
    ),
    _Scenario(
        7, "2026-12-07T01:45:00Z",
        _Raw(275.0, 6.92, 262.0, 29.0, 55.0),
        pacl_dose=24.0,
        trials=(
            _Trial(36.0, 6.80, 6.70, 268.0, 29.0),
            _Trial(34.0, 2.80, 6.75, 264.0, 29.0),
        ),
    ),
    _Scenario(
        8, "2026-12-08T01:45:00Z",
        _Raw(45.0, 7.45, 236.0, 28.4, 55.0),
        pacl_dose=8.0,
        trials=(
            _Trial(12.0, 0.85, 7.19, 244.0, 28.4),
        ),
    ),
    _Scenario(
        9, "2026-12-09T01:45:00Z",
        _Raw(800.0, 7.53, 156.0, 28.1, 42.0, flow_rate=925.0),
        pacl_dose=52.0,
        trials=(
            _Trial(78.0, 25.40, 7.38, 157.0, 28.1),
            _Trial(80.0, 18.20, 7.30, 158.0, 28.1),
            _Trial(82.0, 9.50, 7.07, 166.0, 28.1),
        ),
        above_target_confirmed=True,
    ),
    _Scenario(
        10, "2026-12-10T01:45:00Z",
        _Raw(180.0, 7.48, 201.0, 29.3, 93.0),
        pacl_dose=17.0,
        trials=(
            _Trial(26.0, 5.00, 7.37, 205.0, 29.3),
        ),
    ),
    _Scenario(
        11, "2026-12-11T01:45:00Z",
        _Raw(320.0, 7.62, 237.0, 25.6, 89.0),
        pacl_dose=26.0,
        trials=(
            _Trial(40.0, 5.01, 7.17, 249.0, 25.6),
            _Trial(42.0, 3.20, 7.47, 241.0, 25.6),
        ),
    ),
    _Scenario(
        12, "2026-12-12T01:45:00Z",
        _Raw(95.0, 7.24, 293.0, 24.3, 49.0),
        pacl_dose=12.0,
        trials=(
            _Trial(18.0, 3.15, 7.12, 298.0, 24.3),
        ),
    ),
    _Scenario(
        13, "2026-12-13T01:45:00Z",
        _Raw(650.0, 7.13, 116.0, 26.3, 94.0),
        pacl_dose=45.0,
        trials=(
            _Trial(70.0, 18.50, 6.84, 116.0, 26.3),
            _Trial(72.0, 8.20, 6.76, 124.0, 26.3),
            _Trial(74.0, 4.60, 6.93, 125.0, 26.3),
        ),
    ),
    _Scenario(
        14, "2026-12-14T01:45:00Z",
        _Raw(230.0, 6.74, 100.0, 29.7, 68.0, flow_rate=740.0),
        pacl_dose=21.0,
        trials=(
            _Trial(32.0, 2.60, 6.25, 105.0, 29.7),
        ),
    ),
    _Scenario(
        15, "2026-12-15T01:45:00Z",
        _Raw(400.0, 7.87, 322.0, 27.8, 99.0, flow_rate=810.0),
        pacl_dose=31.0,
        trials=(
            _Trial(48.0, 4.75, 7.55, 326.0, 27.8),
        ),
    ),
    _Scenario(
        16, "2026-12-16T01:45:00Z",
        _Raw(60.0, 7.64, 238.0, 29.7, 35.0, flow_rate=650.0),
        pacl_dose=9.0,
        trials=(
            _Trial(14.0, 1.45, 7.32, 253.0, 29.7),
        ),
    ),
    _Scenario(
        17, "2026-12-17T01:45:00Z",
        _Raw(550.0, 6.67, 192.0, 29.3, 74.0),
        pacl_dose=42.0,
        trials=(
            _Trial(64.0, 7.80, 6.51, 199.0, 29.3),
            _Trial(62.0, 3.50, 6.19, 194.0, 29.3),
        ),
    ),
    _Scenario(
        18, "2026-12-18T01:45:00Z",
        _Raw(175.0, 7.72, 350.0, 28.6, 51.0),
        pacl_dose=16.0,
        trials=(
            _Trial(25.0, 2.85, 7.61, 365.0, 28.6),
        ),
    ),
    _Scenario(
        19, "2026-12-01T11:45:00Z",
        _Raw(950.0, 6.75, 235.0, 29.2, 89.0),
        pacl_dose=59.0,
        trials=(
            _Trial(90.0, 32.50, 6.27, 241.0, 29.2),
            _Trial(94.0, 15.80, 6.52, 246.0, 29.2),
            _Trial(98.0, 7.20, 6.30, 249.0, 29.2),
        ),
        above_target_confirmed=True,
    ),
    _Scenario(
        20, "2026-12-20T01:45:00Z",
        _Raw(310.0, 6.87, 116.0, 26.0, 64.0, flow_rate=780.0),
        pacl_dose=25.0,
        trials=(
            _Trial(38.0, 3.90, 6.56, 116.0, 26.0),
        ),
    ),
)


def _utc_text(value: datetime) -> str:
    # parse_timestamp normalizes the scenario's fixed starting instant to UTC.
    return value.isoformat().replace("+00:00", "Z")


def _build_prediction_candidate(candidate_id: int, chemical: str, dose: float) -> dict:
    if chemical == ALUM:
        stock = deepcopy(settings_payload["concentration_config"])
        strength = calculate_stock_concentration(**stock)
    elif chemical == PACL:
        stock = None
        strength = MOCK_PACL_STOCK_MG_PER_ML
    else:
        raise ValueError(f"Unknown prediction chemical {chemical!r}.")

    volume = None
    if strength is not None:
        volume = float(calculate_dispense_volume(dose, RAW_SAMPLE_VOLUME_ML, strength))

    return {
        "id": candidate_id,
        "predicted_treatment": chemical,
        "predicted_dosage": dose,
        "treatment_supported": chemical == ALUM,
        "volume_to_dispense": volume,
        "stock_concentration_mg_per_ml": float(strength) if strength is not None else None,
        "concentration_configuration": stock,
    }


def _build_trial(trial_id: int, trial_no: int, reading: _Trial, alum: dict) -> dict:
    volume = calculate_dispense_volume(
        reading.dose, RAW_SAMPLE_VOLUME_ML, alum["stock_concentration_mg_per_ml"]
    )
    return {
        "id": trial_id,
        "trial_no": trial_no,
        "is_mock": True,
        # Position in this scenario's readings, independent of the live mock sequence.
        "mock_source_trial": trial_no,
        "applied_chemical": alum["predicted_treatment"],
        "applied_dosage": reading.dose,
        "applied_volume": float(volume),
        "resulting_water_quality": {
            "turbidity": reading.turbidity,
            "ph": reading.ph,
            "conductivity": reading.conductivity,
            "temperature": reading.temperature,
            "alkalinity": None,
        },
        "status": turbidity_status(reading.turbidity),
    }


def _build_history_record(case: _Scenario, first_trial_id: int) -> dict:
    ref = f"SMPL-{case.number:04d}"
    if not case.trials:
        raise ValueError(f"{ref} needs at least one completed assessment.")

    # Keep fixture prediction IDs away from the low IDs of the live examples.
    # Each request UUID is deterministic and distinct from the Treatment fixtures.
    prediction_id = 1000 + case.number
    alum = _build_prediction_candidate(2 * prediction_id - 1, ALUM, case.trials[0].dose)
    pacl = _build_prediction_candidate(2 * prediction_id, PACL, case.pacl_dose)
    # These examples mirror the rankings in the two mock model outputs.
    manual = case.raw.flow_rate is not None
    main, alternative = (pacl, alum) if manual else (alum, pacl)

    trials = [
        _build_trial(first_trial_id + number - 1, number, reading, alum)
        for number, reading in enumerate(case.trials, start=1)
    ]
    last = get_latest_completed_trial(trials)
    if last is None or last["trial_no"] != len(trials):
        raise ValueError(f"{ref} needs a valid final trial.")
    passed = last["status"] == "passed"
    if case.above_target_confirmed != (last["status"] == "failed"):
        raise ValueError(f"{ref} confirmation must match its final trial.")

    # Timing assumptions for these fixtures only. Each 30-minute trial includes
    # mixing, settling, extraction, assessment and operator time.
    started = parse_timestamp(case.started_at)
    if started is None:
        raise ValueError(f"{ref} needs a valid session start.")
    analyzed = started - timedelta(minutes=15 if manual else 45)
    finished = started + timedelta(minutes=30 * len(trials))
    procedure = {
        key: deepcopy(settings_payload[key]) for key in ("id", "name", "coagulation_config")
    }

    return {
        "id": case.number,
        "prediction_id": prediction_id,
        "analysis_request_id": str(uuid5(NAMESPACE_URL, f"urn:optidose:mock-history:{ref}")),
        "sample_ref_number": ref,
        "settings_id": settings_payload["id"],
        "is_mock": True,
        "prediction_mode": "advance" if manual else "standard",
        "input_source": "manual" if manual else "esp32",
        "analyzed_at": _utc_text(analyzed),
        "analysis_config": None if manual else deepcopy(settings_payload["analysis_config"]),
        "alkalinity_source": "manual" if manual else "estimated",
        "raw_sample_volume_ml": RAW_SAMPLE_VOLUME_ML,
        "raw_water_quality": case.raw._asdict(),
        MAIN: main,
        ALTERNATIVE: alternative,
        "selected_for_validation": ALTERNATIVE if manual else MAIN,
        "recommendation": deepcopy(alum),
        "validation": {
            "id": case.number,
            "session_started_at": _utc_text(started),
            "finished_session_at": _utc_text(finished),
            "treatment_procedure_configuration": procedure,
            "validation_trials": trials,
            "final_validated_dosage": last["applied_dosage"] if passed else None,
            "overall_status": "validated" if passed else "not_validated",
            "above_target_confirmed": case.above_target_confirmed,
        },
    }


def _build_history_records() -> list[dict]:
    records = []
    first_trial_id = 1
    for case in _SCENARIOS:
        records.append(_build_history_record(case, first_trial_id))
        first_trial_id += len(case.trials)
    return records


# Public dataset shared by MainWindow, History and Dashboard.
history_dashboard_data = _build_history_records()
