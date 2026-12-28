from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout

from app.utils.dosage_utils import format_amount


class BaselineSummaryBar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("BaselineSummaryBar")
        self._raw_value_labels: dict[str, QLabel] = {}
        self._setup_ui()

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # Left Box: Raw Water Baseline (5 compact readouts)
        raw_box = QFrame()
        raw_box.setObjectName("SummaryGroupBox")
        raw_layout = QVBoxLayout(raw_box)
        raw_layout.setContentsMargins(12, 8, 12, 8)
        raw_layout.setSpacing(6)

        raw_title = QLabel("SUMMARY OF RAW WATER QUALITY")
        raw_title.setObjectName("SummaryGroupCaption")
        raw_layout.addWidget(raw_title)

        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(8)

        baseline_specs = [
            ("Turbidity", "turbidity", "NTU"),
            ("pH", "ph", ""),
            ("Conductivity", "conductivity", "µS/cm"),
            ("Temp", "temperature", "°C"),
            ("Alkalinity", "alkalinity", "mg/L"),
        ]

        for label, key, unit in baseline_specs:
            cell_frame = QFrame()
            cell_frame.setObjectName("RawWaterParameterResult")
            cell = QVBoxLayout(cell_frame)
            cell.setSpacing(1)
            lbl = QLabel(label)
            lbl.setObjectName("MiniMetricLabel")
            val = QLabel("--")
            val.setObjectName("MiniMetricValue")
            self._raw_value_labels[key] = val
            cell.addWidget(lbl)
            cell.addWidget(val)
            metrics_row.addWidget(cell_frame)

        raw_layout.addLayout(metrics_row)

        # Right Box: Aluminum sulfate dosing target (Predicted, Current Target, Pump Volume)
        dose_box = QFrame()
        dose_box.setObjectName("SummaryDoseBox")
        dose_layout = QVBoxLayout(dose_box)
        dose_layout.setContentsMargins(14, 8, 14, 8)
        dose_layout.setSpacing(6)

        self.dose_title = QLabel("ALUMINUM SULFATE DOSING TARGET")
        self.dose_title.setObjectName("SummaryDoseCaption")
        dose_layout.addWidget(self.dose_title)

        dose_row = QHBoxLayout()
        dose_row.setSpacing(8)

        self.pred_val = self._add_dose_col(dose_row, "AI Predicted")
        self.curr_val = self._add_dose_col(dose_row, "Active Target")
        self.vol_val = self._add_dose_col(dose_row, "Pump Volume")

        dose_layout.addLayout(dose_row)

        root.addWidget(raw_box, stretch=3)
        root.addWidget(dose_box, stretch=2)

    def _add_dose_col(self, parent_row: QHBoxLayout, title: str) -> QLabel:
        col_frame = QFrame()
        col_frame.setObjectName("DoseCondition")
        col_frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        col = QVBoxLayout(col_frame)
        col.setSpacing(1)
        lbl = QLabel(title)
        lbl.setObjectName("DoseMiniLabel")
        val = QLabel("--")
        val.setObjectName("DoseMiniValue")
        col.addWidget(lbl)
        col.addWidget(val)
        parent_row.addWidget(col_frame)
        return val

    def set_data(self, validation_data: dict, current_dosage: float, current_volume: float) -> None:
        recommendation = validation_data.get("recommendation", {})
        predicted_treatment = recommendation.get("predicted_treatment", "").replace("_", " ")
        predicted_dose = recommendation.get("predicted_dosage", 0.0)

        wq = validation_data.get("raw_water_quality", {})
        units = {
            "turbidity": " NTU",
            "ph": "",
            "conductivity": " µS/cm",
            "temperature": " °C",
            "alkalinity": " mg/L",
        }
        for key, lbl in self._raw_value_labels.items():
            val = wq.get(key)
            lbl.setText(f"{float(val):.2f}{units[key]}" if val is not None else "--")

        self.dose_title.setText(f"{predicted_treatment} DOSING TARGET")
        self.pred_val.setText(f"{float(predicted_dose):.2f} mg/L")
        self.curr_val.setText(f"{float(current_dosage):.2f} mg/L")
        self.vol_val.setText(f"{format_amount(current_volume, compact=True)} mL")
