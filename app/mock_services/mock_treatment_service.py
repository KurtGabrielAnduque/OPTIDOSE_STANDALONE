"""Treatment results for the OptiDose UI simulation. Storage lasts until app exit."""

from copy import deepcopy

from PySide6.QtCore import QObject, QTimer, Signal

from app.mock_data.dosage_data import ALTERNATIVE, ALUM, MAIN, RAW_SAMPLE_VOLUME_ML
from app.mock_services.mock_prediction_service import READING_LIMITS
from app.mock_data.treatment_data import mock_assessment_readings
from app.utils.treatment_utils import get_latest_completed_trial, number_or_none, turbidity_status
from app.utils.datetime_utils import (
    get_current_utc_timestamp,
    parse_timestamp,
    require_analysis_time,
    validate_session_start,
)


def _analysis_identity(data: dict) -> tuple[str, str]:
    for key in ("analysis_request_id", "sample_ref_number"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip() or value != value.strip():
            raise ValueError("Check the analysis request ID and sample reference.")
    return data["analysis_request_id"], data["sample_ref_number"]


def prepare_treatment_session(prediction: dict, *, procedure=None) -> dict:
    """Check the new input without changing the open session or starting a clock."""
    if not isinstance(prediction, dict) or prediction.get("status") != "prediction_complete":
        raise ValueError("A completed prediction is required.")
    _analysis_identity(prediction)
    require_analysis_time(prediction.get("analyzed_at"))

    incoming = prediction.get("validation")
    if incoming is None:
        incoming = {}
    if (
        not isinstance(incoming, dict)
        or incoming.get("id") is not None
        or incoming.get("session_started_at") is not None
        or incoming.get("finished_session_at") is not None
        or incoming.get("validation_trials", []) != []
        or incoming.get("final_validated_dosage") is not None
        or incoming.get("overall_status", "in_progress") != "in_progress"
    ):
        raise ValueError("An existing session cannot be loaded as a new prediction.")

    rec = prediction.get("recommendation")
    role = prediction.get("selected_for_validation")
    if (
        not isinstance(rec, dict)
        or rec.get("predicted_treatment") != ALUM
        or rec.get("treatment_supported") is not True
        or role not in (MAIN, ALTERNATIVE)
        or prediction.get(role) != rec
    ):
        raise ValueError("Select a supported aluminum sulfate prediction.")
    stock = rec.get("concentration_configuration")
    raw = prediction.get("raw_water_quality")
    if not isinstance(stock, dict) or not isinstance(raw, dict):
        raise ValueError("Missing stock configuration or raw readings.")
    if prediction.get("raw_sample_volume_ml") != RAW_SAMPLE_VOLUME_ML:
        raise ValueError("A 1 L raw sample is required.")

    # Validate everything the page will format before retiring the current session.
    try:
        for key in ("turbidity", "ph", "conductivity", "temperature", "alkalinity"):
            value = number_or_none(raw.get(key))
            if value is None or not 0 <= value <= READING_LIMITS[key]:
                raise ValueError(f"Invalid raw {key} reading.")
        for value in (
            rec.get("predicted_dosage"), rec.get("volume_to_dispense"),
            stock.get("stock_solution_volume_l"), stock.get("alum_mass_g"),
        ):
            number = number_or_none(value)
            if number is None or number <= 0:
                raise ValueError("Check the dosage, dispensing volume and stock configuration.")
    except OverflowError as exc:
        raise ValueError("A prediction value is outside the numeric range.") from exc

    if procedure is None:
        procedure = incoming.get("treatment_procedure_configuration", {})
    if not isinstance(procedure, dict):
        raise ValueError("Invalid treatment configuration.")
    session = deepcopy(prediction)
    session["validation"] = {
        "session_started_at": None,
        "finished_session_at": None,
        "treatment_procedure_configuration": deepcopy(procedure),
        "validation_trials": [],
        "final_validated_dosage": None,
        "overall_status": "in_progress",
    }
    return session

def _checked_quality(readings: dict, *, full: bool) -> dict:
    """New mock trials need all four readings. Older calls can supply just NTU."""
    if not isinstance(readings, dict):
        raise ValueError("Missing water quality readings.")
    if full and readings.get("alkalinity") is not None:
        raise ValueError("Treated alkalinity is not collected.")

    fields = ("turbidity", "ph", "conductivity", "temperature") if full else ("turbidity",)
    quality = {} if full else dict(readings)
    for key in fields:
        try:
            value = number_or_none(readings.get(key))
        except OverflowError as exc:
            raise ValueError(f"Invalid {key} reading.") from exc
        if (
            value is None
            or (key == "ph" and not 0 <= value <= 14)
            or (key in ("turbidity", "conductivity") and value < 0)
        ):
            raise ValueError(f"Invalid {key} reading.")
        quality[key] = value
    if full:
        quality["alkalinity"] = None
    return quality


def checked_trial(trial: dict) -> dict:
    """Validate the applied dose and derive the outcome from unrounded NTU."""
    result = deepcopy(trial)
    quality = _checked_quality(
        result.get("resulting_water_quality"), full=result.get("is_mock") is True
    )
    try:
        dose = number_or_none(result.get("applied_dosage"))
        volume = number_or_none(result.get("applied_volume"))
    except OverflowError as exc:
        raise ValueError("A reading is outside the numeric range.") from exc
    if dose is None or dose <= 0 or volume is None or volume <= 0:
        raise ValueError("Invalid applied dosage or volume.")
    if result.get("applied_chemical") != ALUM:
        raise ValueError("Only aluminum sulfate can be validated.")
    result["resulting_water_quality"] = quality
    result["applied_dosage"] = dose
    result["applied_volume"] = volume
    result["status"] = turbidity_status(quality["turbidity"])
    return result


def build_result_payload(session: dict, *, above_target_confirmed: bool = False) -> dict:
    """Prepare a detached History record at the operator's decision time."""
    record = deepcopy(session)
    val = record.get("validation")
    if not isinstance(val, dict) or not val:
        raise ValueError("Treatment session data is required.")
    
    if val.get("finished_session_at") is not None:
        raise ValueError("This session has already finished.")

    start = validate_session_start(
        record.get("analyzed_at"),
        val.get("session_started_at"),
    )
        
    trials = val.get("validation_trials")
    if not isinstance(trials, list) or not trials:
        raise ValueError("Complete an assessment before saving.")
    for index, trial in enumerate(trials, start=1):
        if (
            not isinstance(trial, dict)
            or type(trial.get("trial_no")) is not int
            or trial["trial_no"] != index
        ):
            raise ValueError("Check the trial sequence before saving.")
        trials[index - 1] = checked_trial(trial)

    # Read helpers must never make an incomplete live sequence eligible for saving.
    last = get_latest_completed_trial(trials)
    if last is None or last["trial_no"] != len(trials):
        raise ValueError("Complete the final assessment before saving.")
    passed = last["status"] == "passed"
    if not passed and above_target_confirmed is not True:
        raise ValueError("Confirm the above-target result before saving.")

    finish_text = get_current_utc_timestamp()
    finish = parse_timestamp(finish_text)
    if finish is None or finish < start:
        raise ValueError("Check the system clock. The finish time must be at or after the start.")

    val["finished_session_at"] = finish_text
    val["overall_status"] = "validated" if passed else "not_validated"
    val["final_validated_dosage"] = last["applied_dosage"] if passed else None
    val["above_target_confirmed"] = not passed
    record["prediction_id"] = record.pop("id", None)
    record.pop("status", None)  # prediction_complete belongs to the prediction stage.
    record["is_mock"] = True
    return record


class MockTreatmentService(QObject):
    """One outstanding save for one Treatment page, with a controllable failure."""

    session_saved = Signal(dict)
    save_failed = Signal(str)

    def __init__(self, records=None, parent=None, *, delay_ms=400):
        super().__init__(parent)
        self._records = deepcopy(list(records or []))
        self._pending = None
        self.fail_next_save = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(delay_ms)
        self._timer.timeout.connect(self._finish_save)


    def complete_assessment(
        self, trial_no: int, *, chemical: str, dosage: float, volume: float
    ) -> dict:
        """Simulate one final response and attach the current trial's dosing data."""
        if type(trial_no) is not int or trial_no < 1 or not mock_assessment_readings:
            raise ValueError("No mock readings for this trial.")
        source = min(trial_no, len(mock_assessment_readings))
        readings = mock_assessment_readings[source - 1]
        return checked_trial({
            "trial_no": trial_no,
            "is_mock": True,
            "mock_source_trial": source,
            "applied_chemical": chemical,
            "applied_dosage": dosage,
            "applied_volume": volume,
            "resulting_water_quality": readings,
        })

    def has_saved_request(self, request_id: str) -> bool:
        return any(row.get("analysis_request_id") == request_id for row in self._records)

    def require_unsaved_sample(self, sample: dict) -> None:
        """Reject a duplicate before replacing an open session or scheduling a save."""
        request_id, sample_ref = _analysis_identity(sample)
        if self.has_saved_request(request_id):
            raise ValueError("This analysis was already saved. Open History to review it.")
        if any(
            str(row.get("sample_ref_number") or "").strip().upper() == sample_ref.upper()
            for row in self._records
        ):
            raise ValueError("This sample reference is already in History. Run a new prediction.")

    def list_records(self) -> list[dict]:
        return deepcopy(self._records)

    def save_session(self, session: dict, *, above_target_confirmed: bool = False) -> None:
        if self._pending is not None:
            raise ValueError("A session is already being saved.")
        self.require_unsaved_sample(session)
        self._pending = build_result_payload(session, above_target_confirmed=above_target_confirmed)
        self._timer.start()

    def _finish_save(self) -> None:
        record = self._pending
        if record is None:
            return
        self._pending = None
        if self.fail_next_save:
            self.fail_next_save = False
            self.save_failed.emit("The mock save failed. Your trials are intact. Please retry.")
            return

        # Allocate storage IDs independently. Keep the original prediction and sample IDs.
        record["id"] = max((r["id"] for r in self._records), default=0) + 1
        val = record["validation"]
        val["id"] = max((r["validation"]["id"] for r in self._records), default=0) + 1
        last_id = max(
            (t["id"] for r in self._records for t in r["validation"]["validation_trials"]),
            default=0,
        )
        for index, trial in enumerate(val["validation_trials"], start=1):
            trial["id"] = last_id + index
        self._records.append(record)
        self.session_saved.emit(deepcopy(record))
