"""Treatment results for the OptiDose UI simulation. Storage lasts until app exit."""

from copy import deepcopy

from PySide6.QtCore import QObject, QTimer, Signal

from app.mock_data.dosage_data import ALUM
from app.utils.dashboard_computations import TURBIDITY_LIMIT, number_or_none
from app.utils.datetime_utils import (
    get_current_utc_timestamp,
    parse_timestamp,
    validate_session_start,
)

def checked_trial(trial: dict) -> dict:
    """Use the measured value at full precision, even if a mock status disagrees."""
    result = deepcopy(trial)
    quality = result.get("resulting_water_quality")
    if not isinstance(quality, dict) or "turbidity" not in quality:
        raise ValueError("Missing water quality readings.")
    try:
        ntu = number_or_none(quality.get("turbidity"))
        dose = number_or_none(result.get("applied_dosage"))
        volume = number_or_none(result.get("applied_volume"))
    except OverflowError as exc:
        raise ValueError("A reading is outside the numeric range.") from exc
    if ntu is None or ntu < 0:
        raise ValueError("Invalid turbidity reading.")
    if dose is None or dose <= 0 or volume is None or volume <= 0:
        raise ValueError("Invalid applied dosage or volume.")
    if result.get("applied_chemical") != ALUM:
        raise ValueError("Only aluminum sulfate can be validated.")
    quality["turbidity"] = ntu
    result["applied_dosage"] = dose
    result["applied_volume"] = volume
    result["status"] = "passed" if ntu <= TURBIDITY_LIMIT else "failed"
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
