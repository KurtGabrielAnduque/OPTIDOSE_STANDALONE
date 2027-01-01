"""In-memory prediction workflow for the UI. No model, database or ESP32 calls."""

from copy import deepcopy
from itertools import count
from math import isclose, isfinite
from re import fullmatch
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from app.mock_data import dosage_data as examples

from app.utils.datetime_utils import get_current_utc_timestamp # shared utilitiy for the date and time
from app.mock_data.dosage_data import ALTERNATIVE, ALUM, MAIN, PACL, RAW_SAMPLE_VOLUME_ML
from app.utils.dosage_utils import calculate_dispense_volume, calculate_stock_concentration

# UI ranges, not trained model limits. Flow rate is expressed in MLD.
READING_LIMITS = {
    "turbidity": 5000,
    "ph": 14,
    "conductivity": 10000,
    "temperature": 60,
    "alkalinity": 1000,
    "flow_rate": 1000,
}


def _validate_readings(values: dict, keys) -> dict:
    if not isinstance(values, dict) or set(values) != set(keys):
        raise ValueError("Supply all required water readings.")
    for key in keys:
        value = values[key]
        if type(value) not in (float, int) or not 0 <= value <= READING_LIMITS[key]:
            raise ValueError(f"Check the {key.replace('_', ' ')} reading.")
    return dict(values)


def _positive_float(value, name):
    """Check that a calculated value survives conversion to a JSON number."""
    if isinstance(value, (bool, str)) or value is None:
        raise ValueError(f"Invalid {name}.")
    value = float(value)
    if not isfinite(value) or value <= 0:
        raise ValueError(f"Invalid {name}.")
    return value


def _candidate(chemical, dose, strength, stock=None):
    volume = None
    if strength is not None:
        ml = calculate_dispense_volume(dose, RAW_SAMPLE_VOLUME_ML, strength)
        volume = _positive_float(ml, "volume")
        strength = _positive_float(strength, "concentration")
    return {
        "predicted_treatment": chemical,
        "predicted_dosage": _positive_float(dose, "dose"),
        "treatment_supported": chemical == ALUM,
        "volume_to_dispense": volume,
        "stock_concentration_mg_per_ml": strength,
        "concentration_configuration": stock,
    }


def _next_identifiers(records):
    """Read the three independent sequences once, including legacy recommendations."""
    sample = prediction = candidate = 0
    for record in records or ():
        if not isinstance(record, dict):
            continue
        ref = record.get("sample_ref_number")
        if isinstance(ref, str):
            match = fullmatch(r"SMPL-([0-9]{4,})", ref.strip().upper())
            if match:
                try:
                    sample = max(sample, int(match.group(1)))
                except ValueError:
                    # Ignore invalid legacy values beyond Python's integer string limit.
                    pass

        # The saved record's own id belongs to History, not Prediction.
        prediction_id = record.get("prediction_id")
        if type(prediction_id) is int:
            prediction = max(prediction, prediction_id)

        for key in (MAIN, ALTERNATIVE, "recommendation"):
            choice = record.get(key)
            if isinstance(choice, dict) and type(choice.get("id")) is int:
                candidate = max(candidate, choice["id"])

    return sample + 1, prediction + 1, candidate + 1


class MockPredictionService(QObject):
    """One instance per application session. Only completed predictions take an ID."""

    prediction_started = Signal()
    prediction_completed = Signal(dict)
    prediction_failed = Signal(str)
    prediction_cancelled = Signal()
    validation_prepared = Signal(dict)
    validation_failed = Signal(str)

    def __init__(
        self,
        get_settings,
        parent=None,
        *,
        delay_ms=2000,
        pacl_stock_mg_per_ml=examples.MOCK_PACL_STOCK_MG_PER_ML,
        existing_records=(),
    ):
        super().__init__(parent)
        self._get_settings = get_settings
        self.pacl_stock_mg_per_ml = pacl_stock_mg_per_ml
        sample, prediction, candidate = _next_identifiers(existing_records)
        self._sample_ids = count(sample)
        self._prediction_ids = count(prediction)
        self._candidate_ids = count(candidate)
        self._pending = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(delay_ms)
        self._timer.timeout.connect(self._finish_prediction)

    @property
    def is_busy(self):
        return self._pending is not None

    def has_active_settings(self) -> bool:
        settings = self._get_settings()
        return isinstance(settings, dict) and settings.get("is_active") is True

    def _active_settings(self):
        settings = self._get_settings()
        if not isinstance(settings, dict) or settings.get("is_active") is not True:
            raise ValueError("Create an active configuration in Settings first.")
        if type(settings.get("id")) is not int or settings["id"] < 1:
            raise ValueError("Check the saved configuration ID in Settings.")
        return deepcopy(settings)

    @Slot()
    def start_water_analysis(self):
        self._start("standard")

    @Slot(dict)
    def run_advanced_prediction(self, params):
        self._start("advance", params)

    def _start(self, mode, params=None):
        if self.is_busy:
            return
        try:
            settings = self._active_settings()
            if mode == "advance":
                params = _validate_readings(params, READING_LIMITS)
            else:
                analysis = settings.get("analysis_config")
                if not isinstance(analysis, dict) or any(
                    type(analysis.get(k)) is not int or analysis[k] <= 0
                    for k in ("stirring_speed", "stirring_duration")
                ):
                    raise ValueError("Check the stirring settings before starting analysis.")
        except ValueError as exc:
            self.prediction_failed.emit(str(exc))
            return

        # The operator may change settings while analysis is running.
        request = (mode, settings, params, self.pacl_stock_mg_per_ml)
        self._pending = request
        if mode == "standard":
            self._timer.start()
        self.prediction_started.emit()
        # Manual readings bypass both the device delay and the alkalinity estimator.
        if mode == "advance" and self._pending is request:
            self._finish_prediction()

    @Slot()
    def cancel_prediction(self):
        if self.is_busy:
            self._timer.stop()
            self._pending = None
            self.prediction_cancelled.emit()

    def _simulate_sensor_readings(self, analysis_config):
        # A real device would receive this snapshot of speed and duration.
        keys = ("turbidity", "ph", "conductivity", "temperature")
        return _validate_readings(examples.mock_sensor_readings, keys)

    def _simulate_alkalinity_prediction(self, sensor_readings):
        # Model 0 will use the four measurements here.
        return _validate_readings(
            {"alkalinity": examples.mock_predicted_alkalinity}, ("alkalinity",)
        )["alkalinity"]

    @Slot()
    def _finish_prediction(self):
        if not self.is_busy:
            return
        self._timer.stop()
        request = self._pending
        self._pending = None
        try:
            result = self._build_prediction_payload(*request)
        except ValueError as exc:
            self.prediction_failed.emit(str(exc))
            return
        except (TypeError, KeyError, ArithmeticError):
            self.prediction_failed.emit("Check the stock settings and mock prediction values.")
            return
        self.prediction_completed.emit(result)

    def _build_prediction_payload(self, mode, settings, readings, pacl_strength):
        manual = mode == "advance"
        analysis = None if manual else settings["analysis_config"]
        if not manual:
            sensors = self._simulate_sensor_readings(analysis)
            readings = {
                **sensors,
                "alkalinity": self._simulate_alkalinity_prediction(sensors),
                "flow_rate": None,
            }

        # The two mock model outputs are independent of the stock preparation.
        model = examples.mock_model_predictions[mode]
        stock = settings["concentration_config"]
        strength = calculate_stock_concentration(**stock)
        alum = _candidate(ALUM, model["aluminum_sulfate_dosage"], strength, stock)
        pacl = _candidate(PACL, model["pacl_dosage"], pacl_strength)
        if model["recommended_chemical"] not in (ALUM, PACL):
            raise ValueError("Unknown mock chemical recommendation.")
        primary, alternative = (
            (alum, pacl) if model["recommended_chemical"] == ALUM else (pacl, alum)
        )
        request_id = str(uuid4())
        analyzed_at = get_current_utc_timestamp()

        # One allocation per completed analysis. Ranking does not affect chemical IDs.
        number = next(self._sample_ids)
        prediction_id = next(self._prediction_ids)
        alum["id"] = next(self._candidate_ids)
        pacl["id"] = next(self._candidate_ids)
        return {
            "id": prediction_id,
            "analysis_request_id": request_id,
            "sample_ref_number": f"SMPL-{number:04d}",
            "settings_id": settings["id"],
            "is_mock": True,
            "prediction_mode": mode,
            "input_source": "manual" if manual else "esp32",
            "analysis_config": analysis,
            "alkalinity_source": "manual" if manual else "estimated",
            "raw_sample_volume_ml": RAW_SAMPLE_VOLUME_ML,
            "raw_water_quality": readings,
            MAIN: primary,
            ALTERNATIVE: alternative,
            "selected_for_validation": None,
            "status": "prediction_complete",
            "analyzed_at": analyzed_at,
        }

    def validation_target(self, data, selected_key):
        """Guard the explicit selection at both validation and Treatment handoff."""
        if self.is_busy:
            raise ValueError("Wait for the current analysis to finish.")
        if selected_key not in (MAIN, ALTERNATIVE):
            raise ValueError("Select a prediction to validate.")
        if (
            not isinstance(data, dict)
            or data.get("status") != "prediction_complete"
            or data.get("raw_sample_volume_ml") != RAW_SAMPLE_VOLUME_ML
        ):
            raise ValueError("A completed prediction for a 1 L sample is required.")
        chosen = data.get(selected_key)
        if (
            not isinstance(chosen, dict)
            or chosen.get("predicted_treatment") != ALUM
            or chosen.get("treatment_supported") is not True
        ):
            raise ValueError("Only aluminum sulfate can be validated.")

        current = self._active_settings()
        stock = chosen.get("concentration_configuration")
        if not isinstance(stock, dict) or (
            data.get("settings_id") != current["id"] or stock != current.get("concentration_config")
        ):
            raise ValueError("Settings changed. Run a new prediction before validation.")
        try:
            strength = calculate_stock_concentration(**stock)
            volume = calculate_dispense_volume(
                chosen.get("predicted_dosage"), RAW_SAMPLE_VOLUME_ML, strength
            )
            for field, expected in (
                ("stock_concentration_mg_per_ml", strength),
                ("volume_to_dispense", volume),
            ):
                value = chosen.get(field)
                if type(value) not in (float, int) or not isclose(
                    value, float(expected), rel_tol=1e-9
                ):
                    raise ValueError("Check the aluminum sulfate concentration and volume.")
        except (TypeError, ArithmeticError) as exc:
            raise ValueError("Invalid aluminum sulfate stock settings.") from exc
        return deepcopy(chosen)

    @Slot(dict, str)
    def prepare_validation(self, data, selected_key):
        try:
            self.validation_target(data, selected_key)
        except ValueError as exc:
            self.validation_failed.emit(str(exc))
            return
        payload = deepcopy(data)
        payload["selected_for_validation"] = selected_key
        self.validation_prepared.emit(payload)
