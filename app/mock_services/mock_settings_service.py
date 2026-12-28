"""In-memory Settings service for the UI. No database or ESP32 calls."""

from copy import deepcopy
from app.utils.datetime_utils import get_current_utc_timestamp
from math import isfinite

from PySide6.QtCore import QObject, QTimer, Signal, Slot


class MockSettingsService(QObject):
    configuration_saved = Signal(dict)
    save_failed = Signal(str)

    def __init__(self, active_settings=None, parent=None, *, delay_ms=400):
        super().__init__(parent)
        self._records = []
        if active_settings:
            seed = deepcopy(active_settings)
            seed.setdefault("id", 1)  # Older mock records did not include an ID.
            self._records.append(seed)

        self.fail_next_save = False
        self._pending = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(delay_ms)
        self._timer.timeout.connect(self._finish_save)

    def get_active_configuration(self):
        for record in reversed(self._records):
            if record["is_active"]:
                return deepcopy(record)
        return None

    def list_configurations(self):
        return deepcopy(self._records)

    @Slot(dict)
    def create_configuration(self, payload):
        # One modal can have only one outstanding request.
        if self._pending is not None:
            return
        self._pending = deepcopy(payload)
        self._timer.start()

    def _finish_save(self):
        data = self._pending
        if data is None:
            return
        self._pending = None

        if self.fail_next_save:
            self.fail_next_save = False
            self.save_failed.emit("Simulated save failed. Your entries are intact. Please retry.")
            return

        try:
            self._validate(data)
        except (KeyError, TypeError, ValueError, OverflowError):
            self.save_failed.emit("Invalid settings. Check the configuration and try again.")
            return

        # Finish preparing the new record before changing the current one.
        next_id = max((record["id"] for record in self._records), default=0) + 1
        saved = {
            "id": next_id,
            **data,
            "is_active": True,
            "created_at": get_current_utc_timestamp(),
        }
        for record in self._records:
            record["is_active"] = False
        self._records.append(saved)
        self.configuration_saved.emit(deepcopy(saved))

    @staticmethod
    def _validate(data):
        """Check the request independently of the widgets and reject extra fields."""

        def check_keys(group, keys):
            if not isinstance(group, dict) or set(group) != set(keys):
                raise ValueError

        def positive_int(value, maximum=100_000):
            return type(value) is int and 1 <= value <= maximum

        check_keys(data, ("name", "analysis_config", "coagulation_config", "concentration_config"))
        if not isinstance(data["name"], str) or not data["name"].strip():
            raise ValueError

        analysis = data["analysis_config"]
        check_keys(analysis, ("stirring_speed", "stirring_duration"))
        if not all(positive_int(v) for v in analysis.values()):
            raise ValueError

        coag = data["coagulation_config"]
        check_keys(
            coag,
            (
                "flash_mixing_speed",
                "flash_mixing_duration",
                "coagulant_dispense_timing",
                "slow_mixing_configurations",
                "settling_duration",
            ),
        )
        for key in ("flash_mixing_speed", "flash_mixing_duration", "settling_duration"):
            if not positive_int(coag[key]):
                raise ValueError
        start = coag["coagulant_dispense_timing"]
        if type(start) is not int or not 0 <= start < coag["flash_mixing_duration"]:
            raise ValueError

        stages = coag["slow_mixing_configurations"]
        if not isinstance(stages, list) or not stages:
            raise ValueError
        for index, stage in enumerate(stages, start=1):
            check_keys(stage, ("sequence_no", "rpm", "duration"))
            if type(stage["sequence_no"]) is not int or stage["sequence_no"] != index:
                raise ValueError
            if not positive_int(stage["rpm"], 5000) or not positive_int(stage["duration"], 86400):
                raise ValueError

        stock = data["concentration_config"]
        check_keys(stock, ("stock_solution_volume_l", "alum_mass_g"))
        for value in stock.values():
            if (
                type(value) not in (int, float)
                or not isfinite(value)
                or not 0.01 <= value <= 100_000
                or round(value, 2) != value
            ):
                raise ValueError