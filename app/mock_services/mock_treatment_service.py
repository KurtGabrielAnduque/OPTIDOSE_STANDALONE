"""Treatment results for the OptiDose UI simulation. Storage lasts until app exit."""

from copy import deepcopy

from PySide6.QtCore import QObject, QTimer, Signal

from app.mock_data.dosage_data import ALUM
from app.mock_data.treatment_data import mock_assessment_readings
from app.utils.dashboard_computations import TURBIDITY_LIMIT, number_or_none
from app.utils.datetime_utils import (
    get_current_utc_timestamp,
    parse_timestamp,
    validate_session_start,
)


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
    result["status"] = "passed" if quality["turbidity"] <= TURBIDITY_LIMIT else "failed"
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

    last = trials[-1]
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

    def list_records(self) -> list[dict]:
        return deepcopy(self._records)

    def save_session(self, session: dict, *, above_target_confirmed: bool = False) -> None:
        if self._pending is not None:
            raise ValueError("A session is already being saved.")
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

        # Prediction and the existing History examples can share a sample reference.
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
