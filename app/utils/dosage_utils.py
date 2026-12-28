"""Unit-explicit stock calculations shared by Settings, Prediction and Treatment.

These functions take parsed numbers. Decimal arithmetic keeps the calculation
independent of display precision. Convert to float only at a JSON or Qt boundary.
"""

from decimal import ROUND_HALF_UP, Decimal, DecimalException

Number = int | float | Decimal


def _positive_decimal(value: Number, name: str) -> Decimal:
    if type(value) not in (int, float, Decimal):
        raise ValueError(f"{name} must be a number.")
    number = Decimal(str(value))
    if not number.is_finite() or number <= 0:
        raise ValueError(f"{name} must be finite and greater than zero.")
    return number


def calculate_stock_concentration(stock_solution_volume_l: Number, alum_mass_g: Number) -> Decimal:
    """Aluminum sulfate in g/L (numerically equal to mg/mL) using final stock volume."""
    volume = _positive_decimal(stock_solution_volume_l, "Final stock solution volume")
    mass = _positive_decimal(alum_mass_g, "Aluminum sulfate mass")
    try:
        return _positive_decimal(mass / volume, "Stock concentration")
    except DecimalException as exc:
        raise ValueError("Stock concentration is outside the supported range.") from exc


def calculate_dispense_volume(
    dosage_mg_per_l: Number, raw_sample_volume_ml: Number, stock_concentration_mg_per_ml: Number
) -> Decimal:
    """Return mL of stock. The dose and concentration must use the same mass basis."""
    dose = _positive_decimal(dosage_mg_per_l, "Dosage")
    sample = _positive_decimal(raw_sample_volume_ml, "Raw sample volume")
    strength = _positive_decimal(stock_concentration_mg_per_ml, "Stock concentration")
    try:
        required_mg = dose * (sample / 1000)
        return _positive_decimal(required_mg / strength, "Calculated volume")
    except DecimalException as exc:
        raise ValueError("Calculated volume is outside the supported range.") from exc


def format_amount(value: Number, *, compact: bool = False) -> str:
    """Round only the label. Keep small positive readings visible."""
    number = _positive_decimal(value, "Value")
    if compact and (number >= 100000 or number < Decimal("0.0001")):
        return f"{float(number):.3g}"
    step = Decimal("0.01")
    if number < step:
        step = Decimal(1).scaleb(number.adjusted() - 1)
    return f"{number.quantize(step, rounding=ROUND_HALF_UP):f}"


def format_stock_concentration(concentration: Number) -> str:
    """Display equivalent g/L and mg/mL units in Settings."""
    shown = format_amount(concentration)
    return f"{shown} g/L ({shown} mg/mL)"
