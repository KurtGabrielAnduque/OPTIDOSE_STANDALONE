"""Shared rules for treated turbidity and saved trial results.

These helpers are independent of Qt and storage. Read paths tolerate older
payloads. The Treatment service still validates live trials before saving.
"""

import math


TURBIDITY_LIMIT = 5.0  # NTU, inclusive
# History's range signal uses inclusive bounds. This is the smallest float
# satisfying the strict "Exceeded" preset, at any supported precision.
EXCEEDED_MINIMUM = math.nextafter(TURBIDITY_LIMIT, math.inf)


def number_or_none(value) -> float | None:
    """Accept finite numbers and numeric strings, including zero."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def turbidity_or_none(value) -> float | None:
    """Return a valid NTU value. Missing or invalid readings are never zero."""
    number = number_or_none(value)
    if number is None or number < 0:
        return None
    return 0.0 if number == 0 else number


def turbidity_status(value) -> str:
    """Classify the unrounded NTU value. A missing reading has no outcome."""
    ntu = turbidity_or_none(value)
    if ntu is None:
        return "pending"
    return "passed" if ntu <= TURBIDITY_LIMIT else "failed"


def format_turbidity(value, *, with_unit: bool = False, fallback: str = "—") -> str:
    """Use two decimals unless rounding would hide which side of the limit we are on."""
    ntu = turbidity_or_none(value)
    if ntu is None:
        return fallback

    text = f"{ntu:.2f}"
    rounded = float(text)
    if (ntu < TURBIDITY_LIMIT <= rounded) or (rounded <= TURBIDITY_LIMIT < ntu):
        # str(float) preserves even the nearest representable value above the limit.
        text = str(ntu)
    return f"{text} NTU" if with_unit else text


def normalize_trial_status(value) -> str:
    """Recognize the legacy Dashboard status spellings."""
    status = str(value or "").strip().lower()
    if status in {"passed", "pass", "success", "successful"}:
        return "passed"
    if status in {"failed", "fail", "failure", "validation_failed"}:
        return "failed"
    return "pending"


def get_trial_number(trial) -> int | None:
    """Use positive whole trial numbers, never the list position or database ID."""
    if not isinstance(trial, dict):
        return None
    raw = trial.get("trial_no")
    if type(raw) is int:
        return raw if raw > 0 else None
    number = number_or_none(raw)
    if number is None or number < 1 or not number.is_integer():
        return None
    return int(number)


def get_trial_turbidity(trial) -> float | None:
    """Read a single trial without inferring a result from raw water."""
    if not isinstance(trial, dict):
        return None
    quality = trial.get("resulting_water_quality")
    if not isinstance(quality, dict):
        return None
    return turbidity_or_none(quality.get("turbidity"))


def get_trial_status(trial) -> str:
    """Respect explicit pending states and recompute completed outcomes from NTU.

    Legacy rows may omit the status key altogether. In that case a valid
    measurement is sufficient. An explicit unknown or pending state is skipped.
    """
    if not isinstance(trial, dict):
        return "pending"
    if "status" in trial and normalize_trial_status(trial["status"]) == "pending":
        return "pending"
    return turbidity_status(get_trial_turbidity(trial))


def get_latest_completed_trial(trials) -> dict | None:
    """Return the unique highest numbered completed trial without mutating the list.

    Both passing and failing trials qualify. If two completed trials share
    the highest number, the final result is ambiguous and stays unavailable.
    """
    if not isinstance(trials, (list, tuple)):
        return None
    latest = None
    highest = 0
    for trial in trials:
        number = get_trial_number(trial)
        if number is None or number < highest or get_trial_status(trial) == "pending":
            continue
        if number == highest:
            latest = None
        else:
            highest = number
            latest = trial
    return latest


def get_final_turbidity(trials) -> float | None:
    """Return the final NTU value at full precision for display or filtering."""
    return get_trial_turbidity(get_latest_completed_trial(trials))
