"""Shared calculations and display text for OptiDose Settings.

Pass parsed numbers from the modal or numeric values from the saved settings.
Keep the original payload unchanged. Format results only when displaying them.
"""

from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal


# this one is for modal validation
def _positive_decimal(value: float | Decimal, name: str) -> Decimal:
    if type(value) not in (int, float, Decimal):
        raise ValueError(f"{name} must be a number.")
    number = Decimal(str(value))
    if not number.is_finite() or number <= 0:
        raise ValueError(f"{name} must be finite and greater than zero.")
    return number

# this one is for modal validation
def _check_seconds(value: int, name: str, *, allow_zero: bool = False) -> None:
    minimum = 0 if allow_zero else 1
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be a whole number of seconds, at least {minimum}.")


def calculate_stock_concentration(stock_solution_volume_l: float, alum_mass_g: float) -> Decimal:
    """Return grams per liter using the final stock volume, separate from the raw sample."""
    volume_l = _positive_decimal(stock_solution_volume_l, "Final stock solution volume")
    mass_g = _positive_decimal(alum_mass_g, "Aluminum sulfate mass")
    return mass_g / volume_l


def format_stock_concentration(concentration: Decimal) -> str:
    """Match the modal's rounding and show equivalent g/L and mg/mL values."""
    strength = _positive_decimal(concentration, "Stock concentration")
    step = Decimal("0.01")
    if strength < step:
        # Keep two significant digits for dilute solutions so they never display as zero.
        step = Decimal(1).scaleb(strength.adjusted() - 1)
    shown = strength.quantize(step, rounding=ROUND_HALF_UP)
    return f"{shown:f} g/L ({shown:f} mg/mL)"


def calculate_available_dispensing_time(
    flash_mixing_duration: int, coagulant_dispense_timing: int
) -> int:
    """Return seconds remaining in flash mixing when dispensing starts."""
    _check_seconds(flash_mixing_duration, "Flash mixing duration")
    _check_seconds(coagulant_dispense_timing, "Dispense start time", allow_zero=True)
    if coagulant_dispense_timing >= flash_mixing_duration:
        raise ValueError(
            f"Start dispensing before flash mixing ends at {flash_mixing_duration:,} sec."
        )
    return flash_mixing_duration - coagulant_dispense_timing


def calculate_total_slow_mixing_duration(
    slow_mixing_configurations: Sequence[Mapping[str, int]],
) -> int:
    """Return the total duration in seconds of all configured slow mixing rows."""
    if not slow_mixing_configurations:
        raise ValueError("Add at least one slow mixing sequence.")

    total = 0
    for index, row in enumerate(slow_mixing_configurations, start=1):
        if not isinstance(row, Mapping) or "duration" not in row:
            raise ValueError(f"Sequence {index} needs a duration.")
        duration = row["duration"]
        _check_seconds(duration, f"Sequence {index} duration")
        total += duration
    return total


def calculate_total_treatment_duration(coagulation_config: dict) -> int:
    """Return the configured flash, slow mixing and settling time in seconds.

    Dispensing overlaps flash mixing. Raw analysis, extraction and measurements
    are separate operations and are outside this total.
    """
    flash = coagulation_config["flash_mixing_duration"]
    settling = coagulation_config["settling_duration"]
    _check_seconds(flash, "Flash mixing duration")
    _check_seconds(settling, "Settling duration")
    slow = calculate_total_slow_mixing_duration(coagulation_config["slow_mixing_configurations"])
    return flash + slow + settling


def format_duration(seconds: int, *, include_breakdown: bool = True) -> str:
    """Return '960 sec (16 min)' or just '960 sec' for a compact label."""
    _check_seconds(seconds, "Duration", allow_zero=True)
    label = f"{seconds:,} sec"
    if seconds < 60 or not include_breakdown:
        return label

    hours, remainder = divmod(seconds, 3600)
    minutes, seconds_left = divmod(remainder, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hr")
    if minutes:
        parts.append(f"{minutes} min")
    if seconds_left:
        parts.append(f"{seconds_left} sec")
    return f"{label} ({' '.join(parts)})"
