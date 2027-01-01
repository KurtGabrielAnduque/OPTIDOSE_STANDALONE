"""Read-only presentation rules for saved History records. No Qt or service calls."""

from dataclasses import dataclass

from app.utils.dosage_utils import format_amount
from app.utils.treatment_utils import (
    TURBIDITY_LIMIT,
    get_latest_completed_trial,
    get_trial_turbidity,
    number_or_none,
    turbidity_or_none,
    turbidity_status,
)


def as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def dict_rows(value) -> list[dict]:
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in value if isinstance(item, dict)]


def sample_reference(record: dict) -> str:
    return str(record.get("sample_ref_number") or "").strip() or "--"


def _status_key(value) -> str:
    text = str(value or "").strip().lower().replace("-", " ").replace("_", " ")
    return "_".join(text.split())


def session_status(validation: dict) -> str:
    """Read the stored session decision independently of the measured trial result."""
    key = _status_key(validation.get("overall_status"))
    if key in {"validated", "not_validated", "in_progress", "completed", "pending", "cancelled"}:
        return key
    return "unavailable"


def matches_history_search(record: dict, query: str) -> bool:
    """Full status queries are exact. Partial sample references remain searchable."""
    text = query.strip().lower()
    if not text:
        return True
    status = session_status(as_dict(record.get("validation")))
    aliases = {"valid": "validated", "invalid": "not_validated", "not_valid": "not_validated"}
    key = _status_key(text)
    key = aliases.get(key, key)
    if key in {"validated", "not_validated"}:
        return key == status
    return text in sample_reference(record).lower() or bool(key and key in status)


def positive_amount(value) -> float | None:
    number = number_or_none(value)
    return number if number is not None and number > 0 else None


def amount_text(value, unit: str = "mg/L", *, fallback: str = "—") -> str:
    number = positive_amount(value)
    if number is None:
        return fallback
    return f"{format_amount(number, compact=True)} {unit}"


def selected_recommendation(record: dict) -> dict:
    """Prefer the saved snapshot. Only an explicit role can identify a fallback."""
    snapshot = as_dict(record.get("recommendation"))
    if snapshot:
        return snapshot
    role = record.get("selected_for_validation")
    if role in ("main_prediction", "alternative_prediction"):
        return as_dict(record.get(role))
    return {}


@dataclass(frozen=True)
class HistoryResult:
    """Shared values for one row and its dialog. The payload remains untouched."""

    status: str
    raw_ntu: float | None
    predicted_dose: float | None
    validated_dose: float | None
    final_trial: dict | None
    above_target_confirmed: bool

    @classmethod
    def from_record(cls, record: dict) -> "HistoryResult":
        validation = as_dict(record.get("validation"))
        status = session_status(validation)
        validated = positive_amount(validation.get("final_validated_dosage"))
        return cls(
            status=status,
            raw_ntu=turbidity_or_none(as_dict(record.get("raw_water_quality")).get("turbidity")),
            predicted_dose=positive_amount(selected_recommendation(record).get("predicted_dosage")),
            validated_dose=validated if status == "validated" else None,
            final_trial=get_latest_completed_trial(validation.get("validation_trials")),
            above_target_confirmed=validation.get("above_target_confirmed") is True,
        )

    @property
    def status_label(self) -> str:
        return self.status.replace("_", " ").upper()

    @property
    def badge_name(self) -> str:
        if self.status == "validated":
            return "StatusBadgeValid"
        if self.status == "not_validated":
            return "StatusBadgeFailed"
        return "StatusBadgePending"

    @property
    def final_ntu(self) -> float | None:
        return get_trial_turbidity(self.final_trial)

    @property
    def applied_dose(self) -> float | None:
        return positive_amount(as_dict(self.final_trial).get("applied_dosage"))

    @property
    def outcome_note(self) -> str:
        outcome = turbidity_status(self.final_ntu)
        if outcome == "pending":
            return (
                "Final measurement unavailable."
                if self.status in {"validated", "not_validated"}
                else ""
            )
        if (self.status, outcome) in {("validated", "failed"), ("not_validated", "passed")}:
            return "The saved session status and final turbidity disagree. Check the trial log."
        if self.status == "not_validated" and outcome == "failed":
            if self.above_target_confirmed:
                return f"The operator confirmed saving this result above {TURBIDITY_LIMIT:.2f} NTU."
            return (
                f"Final result above {TURBIDITY_LIMIT:.2f} NTU. No operator confirmation recorded."
            )
        return ""
