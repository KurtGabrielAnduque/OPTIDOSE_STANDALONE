from datetime import datetime, timedelta, timezone
import math

TURBIDITY_LIMIT = 5.0
MANILA_TZ = timezone(timedelta(hours=8))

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

def number_or_none(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str) and value.strip() == "":
        return None
    try:
        num = float(value)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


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


def format_measurement(value: float | None, unit: str = "", decimals: int = 2) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    suffix = f" {unit}" if unit else ""
    return f"{format_number(value, decimals)}{suffix}"


# --------------------------------------------------
# Date & week helpers (Asia/Manila UTC+8)
# --------------------------------------------------

def parse_session_timestamp(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value.astimezone(MANILA_TZ) if value.tzinfo else value.replace(tzinfo=MANILA_TZ)
    if not isinstance(value, str):
        return None

    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
        return dt.astimezone(MANILA_TZ) if dt.tzinfo else dt.replace(tzinfo=MANILA_TZ)
    except ValueError:
        return None


def get_week_start_key(value=None) -> str:
    dt = datetime.now(MANILA_TZ) if value is None else parse_session_timestamp(value)
    if dt is None:
        dt = datetime.now(MANILA_TZ)
    monday = dt.date() - timedelta(days=dt.weekday())
    return monday.isoformat()


def format_session_start(dt: datetime | None) -> str:
    if dt is None:
        return "Start time unavailable"
    return dt.strftime("%b %d, %Y · %I:%M %p")


def format_week_range(week_key: str) -> str:
    start = datetime.fromisoformat(week_key).date()
    end = start + timedelta(days=6)
    return f"{start.strftime('%b %d, %Y')} – {end.strftime('%b %d, %Y')}"


# --------------------------------------------------
# Normalization & metric calculations
# --------------------------------------------------

def normalize_trial_status(value) -> str:
    status = str(value or "").strip().lower()
    if status in {"passed", "pass", "success", "successful"}:
        return "passed"
    if status in {"failed", "fail", "failure", "validation_failed"}:
        return "failed"
    return "pending"


def normalize_sessions(data: list[dict] | None) -> list[dict]:
    if not isinstance(data, list):
        return []

    sessions = []
    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            continue

        validation = item.get("validation") or {}
        recommendation = item.get("recommendation") or {}
        raw = item.get("raw_water_quality") or {}
        trial_data = validation.get("validation_trials") or []

        trials = []
        for t_idx, trial in enumerate(trial_data):
            if not isinstance(trial, dict):
                continue
            result = trial.get("resulting_water_quality") or {}
            status = normalize_trial_status(trial.get("status"))
            trials.append(
                {
                    "trialNo": int(number_or_none(trial.get("trial_no")) or (t_idx + 1)),
                    "appliedDose": number_or_none(trial.get("applied_dosage")),
                    "treatedNTU": number_or_none(result.get("turbidity")),
                    "status": status,
                    "completed": status in {"passed", "failed"},
                }
            )

        trials.sort(key=lambda t: t["trialNo"])

        first_trial = next(
            (t for t in trials if t["trialNo"] == 1 and t["completed"]),
            None,
        )
        latest_trial = next(
            (t for t in reversed(trials) if t["completed"] and t["treatedNTU"] is not None),
            None,
        )

        dt = parse_session_timestamp(
            validation.get("session_started_at") or validation.get("validated_at")
        )
        sample_id = str(item.get("sample_ref_number") or f"Session {idx + 1}")

        raw_map = {}
        for param in RAW_PARAMETERS:
            k = param["key"]
            val = raw.get("ph") if k == "ph" and "ph" in raw else raw.get("pH" if k == "ph" else k)
            raw_map[k] = number_or_none(val)

        sessions.append(
            {
                "id": item.get("id", idx + 1),
                "sampleId": sample_id,
                "dt": dt,
                "raw": raw_map,
                "predictedDose": number_or_none(recommendation.get("predicted_dosage")),
                "validatedDose": number_or_none(validation.get("final_validated_dosage")),
                "trials": trials,
                "firstTrial": first_trial,
                "latestTrial": latest_trial,
            }
        )

    sessions.sort(key=lambda s: (s["dt"] is None, s["dt"] or datetime.max.replace(tzinfo=MANILA_TZ)))
    return sessions


def _get_dose_offset(session: dict) -> float | None:
    if session["predictedDose"] is None or session["validatedDose"] is None:
        return None
    return session["validatedDose"] - session["predictedDose"]


def _get_turbidity_result(value: float | None) -> dict:
    if value is None:
        return {"label": "Awaiting result", "tone": "pending"}
    if value <= TURBIDITY_LIMIT:
        return {"label": "Meets limit", "tone": "pass"}
    return {"label": "Above limit", "tone": "fail"}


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
        "trialCount": len(session["trials"]),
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
    compliant_count = sum(1 for v in treated_values if v <= TURBIDITY_LIMIT)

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
        "hasTreatedResults": len(treated_values) > 0,
        "trendChart": rows,
        "rawWaterConditions": raw_conditions,
    }

    # 2. Model Recommendation Performance
    first_trials = [s["firstTrial"] for s in sessions if s["firstTrial"] is not None]
    first_passes = sum(1 for t in first_trials if t["status"] == "passed")
    dose_offsets = [off for s in sessions if (off := _get_dose_offset(s)) is not None]
    total_trials = sum(len(s["trials"]) for s in sessions)

    turbidity_groups = []
    for group in TURBIDITY_GROUPS:
        members = [
            s for s in sessions
            if (t := s["raw"]["turbidity"]) is not None and group["min"] <= t < group["max"]
        ]
        g_first = [s["firstTrial"] for s in members if s["firstTrial"] is not None]
        g_passes = sum(1 for t in g_first if t["status"] == "passed")
        g_extra = [sum(1 for t in s["trials"] if t["trialNo"] > 1) for s in members]
        g_offsets = [off for s in members if (off := _get_dose_offset(s)) is not None]

        turbidity_groups.append(
            {
                "label": group["label"],
                "sessionCount": len(members),
                "firstTrialPassRate": percentage(g_passes, len(g_first)),
                "averageAdditionalTrials": average(g_extra),
                "averageDoseOffset": average(g_offsets),
            }
        )

    model = {
        "kpis": {
            "firstTrialPassRate": percentage(first_passes, len(first_trials)),
            "averageDoseDifference": average([abs(o) for o in dose_offsets]),
            "averageTrialsPerSession": (total_trials / len(sessions)) if sessions else None,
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
        "weekLabel": format_week_range(week_key),
        "weekOptions": week_options,
        "rows": weekly_rows,
        "sessionCount": len(weekly_rows),
        "undatedCount": sum(1 for r in rows if r["dt"] is None),
    }

    return {"operations": operations, "model": model, "weekly": weekly}