import math
from collections import Counter
from datetime import date, datetime, timedelta
from decimal import Decimal

from app.utils.datetime_utils import (
    MANILA_TZ,
    convert_to_manila_time,
    format_date,
    format_datetime,
    format_session_duration,
    get_current_manila_date,
)
from app.utils.dosage_utils import format_amount
from app.utils.history_utils import (
    HistoryResult,
    as_dict,
    dict_rows,
    positive_amount,
    sample_reference,
    selected_recommendation,
)

# Re-export the previous names so existing imports continue to work.
from app.utils.treatment_utils import (
    TURBIDITY_LIMIT,  # noqa: F401
    get_latest_completed_trial,  # noqa: F401
    get_trial_number,
    get_trial_status,
    get_trial_turbidity,
    normalize_trial_status,  # noqa: F401
    number_or_none,
    turbidity_status,
)

RAW_PARAMETERS = [
    {"key": "turbidity", "label": "Turbidity", "unit": "NTU"},
    {"key": "ph", "label": "pH", "unit": "—"},
    {"key": "conductivity", "label": "Conductivity", "unit": "µS/cm"},
    {"key": "temperature", "label": "Temperature", "unit": "°C"},
    {"key": "alkalinity", "label": "Alkalinity", "unit": "mg/L CaCO₃"},
]

TURBIDITY_GROUPS = [
    {"label": "<200 NTU", "min": 0.0, "max": 200.0},
    {"label": "200 – <500 NTU", "min": 200.0, "max": 500.0},
    {"label": "≥ 500 NTU", "min": 500.0, "max": math.inf},
]


# --------------------------------------------------
# Number & formatting helpers
# --------------------------------------------------
def average(values: list[float | None]) -> float | None:
    valid = [v for v in values if v is not None and math.isfinite(v)]
    return (sum(valid) / len(valid)) if valid else None


def percentage(count: int, total: int) -> float | None:
    return (count / total) * 100.0 if total > 0 else None


def format_number(value: float | None, decimals: int = 2) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    return f"{value:,.{decimals}f}"


def format_percent(value: float | None) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    return f"{value:,.1f}%"


def format_signed_number(value: float | None, decimals: int = 2) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    prefix = "+" if value > 0 else ""
    return f"{prefix}{format_number(value, decimals)}"


def format_dose(value: float | None, *, signed: bool = False) -> str:
    """Use the shared dose precision, retaining zero for differences and offsets."""
    if value is None or not math.isfinite(value):
        return "—"
    if value == 0:
        return "0.00"
    sign = "-" if value < 0 else ("+" if signed else "")
    return sign + format_amount(abs(value), compact=True)


def format_measurement(value: float | None, unit: str = "", decimals: int = 2) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    suffix = f" {unit}" if unit else ""
    return f"{format_number(value, decimals)}{suffix}"


# --------------------------------------------------
# Date & week helpers (Asia/Manila UTC+8)
# --------------------------------------------------

def parse_session_timestamp(value) -> datetime | None:
    return convert_to_manila_time(value)


def get_week_start_key(value=None) -> str:
    # The selector supplies a calendar date, while sessions supply an instant.
    day_text = format_date(value, fallback="")
    day = date.fromisoformat(day_text) if day_text else get_current_manila_date()

    monday = day - timedelta(days=day.weekday())
    return monday.isoformat()


def format_session_start(dt: datetime | None) -> str:
    return format_datetime(dt)


def format_week_range(week_key: str) -> str:
    start = date.fromisoformat(week_key)
    end = start + min(timedelta(days=6), date.max - start)

    return f"{format_date(start)} – {format_date(end)}"


# Normalization & metric calculations
# --------------------------------------------------

def _chemical(value) -> str:
    return str(value or "").strip().upper()


def normalize_sessions(data: list[dict] | None) -> list[dict]:
    """Project saved records into detached chart values without changing History."""
    sessions = []
    for idx, item in enumerate(dict_rows(data)):
        validation = as_dict(item.get("validation"))
        raw = as_dict(item.get("raw_water_quality"))
        result = HistoryResult.from_record(item)
        selected = selected_recommendation(item)
        chemical = _chemical(selected.get("predicted_treatment"))

        latest_trial = None
        trials = []
        for trial in dict_rows(validation.get("validation_trials")):
            number = get_trial_number(trial)
            if number is None:
                continue
            status = get_trial_status(trial)
            normalized = {
                "trialNo": number,
                "appliedDose": positive_amount(trial.get("applied_dosage")),
                "chemical": _chemical(trial.get("applied_chemical")),
                "treatedNTU": get_trial_turbidity(trial),
                "status": status,
                "completed": status in {"passed", "failed"},
            }
            trials.append(normalized)
            if trial is result.final_trial:
                latest_trial = normalized

        # A duplicate completed number is ambiguous. Pending entries never add a retest.
        trials.sort(key=lambda t: t["trialNo"])
        counts = Counter(t["trialNo"] for t in trials if t["completed"])
        completed = {
            t["trialNo"]: t for t in trials if t["completed"] and counts[t["trialNo"]] == 1
        }
        first_trial = completed.get(1)
        tested_prediction = bool(
            first_trial
            and result.predicted_dose is not None
            and first_trial["appliedDose"] == result.predicted_dose
            and chemical
            and first_trial["chemical"] == chemical
            and selected.get("treatment_supported") is not False
        )

        start = validation.get("session_started_at")
        finish = validation.get("finished_session_at")
        raw_map = {param["key"]: number_or_none(raw.get(param["key"])) for param in RAW_PARAMETERS}
        raw_map["turbidity"] = result.raw_ntu
        raw_map["ph"] = number_or_none(raw.get("ph", raw.get("pH")))

        sessions.append(
            {
                "id": item.get("id", idx + 1),
                "sampleId": sample_reference(item),
                "dt": parse_session_timestamp(start),
                "finishLabel": format_datetime(finish),
                "durationLabel": format_session_duration(start, finish),
                "statusLabel": result.status_label,
                "outcomeNote": result.outcome_note,
                "raw": raw_map,
                "predictedDose": result.predicted_dose,
                "validatedDose": result.validated_dose,
                "trials": trials,
                "trialCount": len(completed),
                "retestCount": sum(number > 1 for number in completed),
                "firstTrial": first_trial,
                "testedPrediction": tested_prediction,
                "latestTrial": latest_trial,
            }
        )

    sessions.sort(key=lambda s: (s["dt"] is None, s["dt"] or datetime.max.replace(tzinfo=MANILA_TZ)))
    return sessions


def _get_dose_offset(session: dict) -> float | None:
    if session["predictedDose"] is None or session["validatedDose"] is None:
        return None
    return float(Decimal(str(session["validatedDose"])) - Decimal(str(session["predictedDose"])))


def _get_turbidity_result(value: float | None) -> dict:
    status = turbidity_status(value)
    if status == "pending":
        return {"label": "Awaiting result", "tone": "pending"}
    if status == "passed":
        return {"label": "Passed", "tone": "pass"}
    return {"label": "Failed", "tone": "fail"}


def _create_session_row(session: dict) -> dict:
    latest = session["latestTrial"]
    treated_ntu = latest["treatedNTU"] if latest else None
    sample_id = session["sampleId"]

    return {
        "id": session["id"],
        "sampleId": sample_id,
        "sampleLabel": sample_id.replace("SMPL-", "#"),
        "dt": session["dt"],
        "startLabel": format_session_start(session["dt"]),
        "weekKey": get_week_start_key(session["dt"]) if session["dt"] else None,
        "rawNTU": session["raw"]["turbidity"],
        "treatedNTU": treated_ntu,
        "appliedDose": latest["appliedDose"] if latest else None,
        "latestTrialNo": latest["trialNo"] if latest else None,
        "predictedDose": session["predictedDose"],
        "validatedDose": session["validatedDose"],
        "doseOffset": _get_dose_offset(session),
        "trialCount": session["trialCount"],
        "finishLabel": session["finishLabel"],
        "durationLabel": session["durationLabel"],
        "statusLabel": session["statusLabel"],
        "outcomeNote": session["outcomeNote"],
        "result": _get_turbidity_result(treated_ntu),
    }


def calculate_dashboard_metrics(
    data: list[dict] | None,
    selected_week: str | None = None,
) -> dict:
    sessions = normalize_sessions(data)
    rows = [_create_session_row(s) for s in sessions]

    # 1. Operations & Water Quality
    treated_values = [r["treatedNTU"] for r in rows if r["treatedNTU"] is not None]
    applied_doses = [r["appliedDose"] for r in rows if r["appliedDose"] is not None]
    compliant_count = sum(1 for v in treated_values if turbidity_status(v) == "passed")

    raw_conditions = []
    for param in RAW_PARAMETERS:
        vals = [s["raw"][param["key"]] for s in sessions if s["raw"][param["key"]] is not None]
        raw_conditions.append(
            {
                **param,
                "average": average(vals),
                "min": min(vals) if vals else None,
                "max": max(vals) if vals else None,
            }
        )

    operations = {
        "kpis": {
            "totalSessions": len(sessions),
            "averageAppliedDose": average(applied_doses),
            "turbidityComplianceRate": percentage(compliant_count, len(treated_values)),
            "averageTreatedTurbidity": average(treated_values),
        },
        "counts": {
            "applied": len(applied_doses),
            "measured": len(treated_values),
            "passed": compliant_count,
        },
        "hasTreatedResults": len(treated_values) > 0,
        "trendChart": rows,
        "rawWaterConditions": raw_conditions,
    }

    # 2. Model Recommendation Performance
    first_trials = [s["firstTrial"] for s in sessions if s["testedPrediction"]]
    first_passes = sum(t["status"] == "passed" for t in first_trials)
    dose_offsets = [r["doseOffset"] for r in rows if r["doseOffset"] is not None]
    trial_counts = [s["trialCount"] for s in sessions if s["trialCount"]]

    turbidity_groups = []
    for group in TURBIDITY_GROUPS:
        members = [
            s for s in sessions
            if (t := s["raw"]["turbidity"]) is not None and group["min"] <= t < group["max"]
        ]
        g_first = [s["firstTrial"] for s in members if s["testedPrediction"]]
        g_passes = sum(1 for t in g_first if t["status"] == "passed")
        g_extra = [s["retestCount"] for s in members if s["trialCount"]]
        g_offsets = [off for s in members if (off := _get_dose_offset(s)) is not None]

        turbidity_groups.append(
            {
                "label": group["label"],
                "sessionCount": len(members),
                "testedCount": len(g_first),
                "trialSessionCount": len(g_extra),
                "pairCount": len(g_offsets),
                "firstTrialPassRate": percentage(g_passes, len(g_first)),
                "averageAdditionalTrials": average(g_extra),
                "averageDoseOffset": average(g_offsets),
            }
        )

    model = {
        "kpis": {
            "firstTrialPassRate": percentage(first_passes, len(first_trials)),
            "averageDoseDifference": average([abs(o) for o in dose_offsets]),
            "averageTrialsPerSession": average(trial_counts),
        },
        "counts": {
            "firstPassed": first_passes,
            "tested": len(first_trials),
            "pairs": len(dose_offsets),
            "trials": sum(trial_counts),
            "trialSessions": len(trial_counts),
        },
        "hasDoseData": any(
            r["predictedDose"] is not None or r["validatedDose"] is not None for r in rows
        ),
        "doseChart": rows,
        "turbidityGroups": turbidity_groups,
    }

    # 3. Weekly Session Summary
    current_week = get_week_start_key()
    data_weeks = [r["weekKey"] for r in rows if r["weekKey"] is not None]
    default_week = selected_week or (data_weeks[-1] if data_weeks else current_week)
    week_key = get_week_start_key(default_week)

    unique_weeks = sorted(
        {current_week, week_key, *data_weeks},
        reverse=True,
    )
    week_options = [{"key": wk, "label": format_week_range(wk)} for wk in unique_weeks]

    weekly_rows = sorted(
        [r for r in rows if r["weekKey"] == week_key],
        key=lambda r: r["dt"] or datetime.min.replace(tzinfo=MANILA_TZ),
        reverse=True,
    )

    weekly = {
        "selectedWeek": week_key,
        "followLatest": not selected_week,
        "weekLabel": format_week_range(week_key),
        "weekOptions": week_options,
        "rows": weekly_rows,
        "sessionCount": len(weekly_rows),
        "undatedCount": sum(1 for r in rows if r["dt"] is None),
    }

    return {"operations": operations, "model": model, "weekly": weekly}