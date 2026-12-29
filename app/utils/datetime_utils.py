"""Shared UTC timestamps and Philippine calendar dates for OptiDose.

Store event times in UTC. Convert to Philippine time before displaying an event
or deciding which local day it belongs to. Mixing and settling durations are
elapsed seconds and do not need timezone conversion.
"""

import re
from datetime import UTC, date, datetime, timedelta, timezone

MANILA_TZ = timezone(timedelta(hours=8), "PhST")
DATE_FORMAT = "%Y-%m-%d"
TIME_FORMAT = "%H:%M:%S"
DATETIME_FORMAT = f"{DATE_FORMAT} {TIME_FORMAT}"

# Check the input format separately because fromisoformat() accepts extra forms
# such as unusual separators and can normalize malformed offsets like +07:60.
_DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"

_TIMESTAMP = re.compile(
    _DATE
    + r"[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?"
    + r"(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _now_utc() -> datetime:
    """Use one clock for both the service timestamp and the local date."""
    return datetime.now(UTC)

def get_current_manila_date() -> date:
    """Return today's date in the Philippines regardless of the PC timezone."""
    return _now_utc().astimezone(MANILA_TZ).date()

def get_current_utc_timestamp() -> str:
    """Return the current UTC timestamp ending in Z, preserving microseconds."""
    return _now_utc().isoformat().replace("+00:00", "Z")


def parse_timestamp(value: str | datetime | None) -> datetime | None:
    """Normalize an offset-aware event to UTC, returning None on invalid input.

    Strings need a full date, T, hours, minutes, seconds and Z or a numeric
    offset. Fractional seconds are accepted at Python's microsecond precision.
    A missing offset must never silently inherit the computer's timezone.
    """
    try:
        if isinstance(value, str):
            text = value.strip()
            if not _TIMESTAMP.fullmatch(text):
                return None
            stamp = datetime.fromisoformat(text.upper())
        elif isinstance(value, datetime):
            stamp = value
        else:
            return None

        if stamp.tzinfo is None or stamp.utcoffset() is None:
            return None
        return stamp.astimezone(UTC)
    except (ValueError, OverflowError, TypeError):
        return None


def convert_to_manila_time(value: str | datetime | None) -> datetime | None:
    """Return the same instant at UTC+08:00, or None if unrepresentable."""
    stamp = parse_timestamp(value)
    if stamp is None:
        return None
    try:
        return stamp.astimezone(MANILA_TZ)
    except OverflowError:
        return None


def format_datetime(value: str | datetime | None, *, fallback: str = "Unavailable") -> str:
    """Display Philippine time using a 24-hour clock, down to whole seconds."""
    local = convert_to_manila_time(value)
    if local is None:
        return fallback
    # Some systems omit leading zeros for years before 1000 when using %Y.
    return local.strftime(DATETIME_FORMAT).zfill(19)


def format_date(value: str | date | datetime | None, *, fallback: str = "Unavailable") -> str:
    """Format a Manila event date or preserve a calendar date such as a week key."""
    # datetime is a subclass of date. Convert it before reading the calendar day.
    if isinstance(value, date) and not isinstance(value, datetime):
        day = value
    elif isinstance(value, str) and re.fullmatch(_DATE, value.strip()):
        try:
            day = date.fromisoformat(value.strip())
        except ValueError:
            return fallback
    else:
        local = convert_to_manila_time(value)
        if local is None:
            return fallback
        day = local.date()
    return day.strftime(DATE_FORMAT).zfill(10)


def format_time(value: str | datetime | None, *, fallback: str = "Unavailable") -> str:
    """Display only the Philippine clock time of an event."""
    local = convert_to_manila_time(value)
    return local.strftime(TIME_FORMAT) if local is not None else fallback


def format_session_duration(started_at: str | datetime | None,
    finished_at: str | datetime | None,
    *,
    fallback: str = "Unavailable",
    ) -> str:    # lets output it as string

    """Display elapsed time using total hours, including any full days."""
    start = parse_timestamp(started_at)
    finish = parse_timestamp(finished_at)

    if start is None or finish is None or finish < start:
        return fallback

    elapsed = finish - start
    seconds = elapsed // timedelta(seconds=1)

    if elapsed and seconds == 0:
        return "< 1 s"

    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


# function for time checking of analysis activity 
# Just to ensures that a valid analysis timestamp exists.
def require_analysis_time(
        analyzed_at: str | datetime | None) -> datetime:
    # Require an offset-aware analysis time for a new Treatment session.
    analysis = parse_timestamp(analyzed_at)

    if analysis is None:
        raise ValueError("Invalid analysis time. Run a new prediction.")

    return analysis

# this function is used to maintain consistent chronological order of activities
# done inside the system
def validate_session_start(
        analyzed_at: str | datetime | None,
        session_started_at: str | datetime | None,
    ) -> datetime:

    # Return the start in UTC if it is at or after the analysis.
    analysis = require_analysis_time(analyzed_at)
    start = parse_timestamp(session_started_at)

    if start is None:
        raise ValueError("Invalid start. Check the clock.")

    if start < analysis:
        raise ValueError("Clock is behind analysis time.")

    return start