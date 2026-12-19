from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class ModelPredictionResult(QFrame):
    advance_model_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PredictionMonolithCard")
        self.setFixedWidth(265)
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(6)

        tag = QLabel("PREDICTED DOSAGE")
        tag.setObjectName("PredictionTag")

        self.chemical_lbl = QLabel("Chemical: —")
        self.chemical_lbl.setObjectName("ChemicalTitle")

        # Main Dosage Number + Unit inline
        dosage_row = QHBoxLayout()
        dosage_row.setContentsMargins(0, 4, 0, 2)
        dosage_row.setSpacing(6)

        self.dosage_val_lbl = QLabel("——")
        self.dosage_val_lbl.setObjectName("DosageMainValueEmpty")

        self.dosage_unit_lbl = QLabel("mg/L")
        self.dosage_unit_lbl.setObjectName("DosageMainUnit")
        self.dosage_unit_lbl.setAlignment(Qt.AlignmentFlag.AlignBottom)

        dosage_row.addWidget(self.dosage_val_lbl)
        dosage_row.addWidget(self.dosage_unit_lbl)
        dosage_row.addStretch()

        self.model_caption = QLabel("Predicted by ML Model")
        self.model_caption.setObjectName("PredictionSubtext")

        # Hairline Divider
        divider = QFrame()
        divider.setObjectName("PredictionDivider")
        divider.setFixedHeight(1)

        # Stock Solution Dispense Section
        dispense_caption = QLabel("Stock solution to dispense")
        dispense_caption.setObjectName("PredictionSubtext")

        self.volume_val_lbl = QLabel("—— mL")
        self.volume_val_lbl.setObjectName("DispenseVolumeEmpty")

        self.sample_concentration_caption = QLabel("Using the —— g/L stock solution")
        self.sample_concentration_caption.setObjectName("PredictionSubtext")

        # Advance Model Modal Trigger
        self.advance_model = QPushButton("ADVANCE MODEL")
        self.advance_model.setObjectName("AdvanceModelStyle")
        self.advance_model.setFixedHeight(30)
        self.advance_model.setCursor(Qt.CursorShape.PointingHandCursor)
        self.advance_model.clicked.connect(self.advance_model_requested.emit)

        layout.addWidget(tag)
        layout.addWidget(self.chemical_lbl)
        layout.addLayout(dosage_row)
        layout.addWidget(self.model_caption)
        layout.addSpacing(10)
        layout.addWidget(divider)
        layout.addSpacing(10)
        layout.addWidget(dispense_caption)
        layout.addWidget(self.volume_val_lbl)
        layout.addWidget(self.sample_concentration_caption)
        layout.addStretch()
        layout.addWidget(self.advance_model)

    def set_prediction(self, data: dict | None) -> None:
        if not data or "recommendation" not in data:
            self.chemical_lbl.setText("Chemical: —")
            self.dosage_val_lbl.setText("——")
            self.dosage_val_lbl.setObjectName("DosageMainValueEmpty")
            self.volume_val_lbl.setText("—— mL")
            self.volume_val_lbl.setObjectName("DispenseVolumeEmpty")
            self.sample_concentration_caption.setText("Using the —— g/L stock solution")
            self.model_caption.setText("Predicted by ML Model")
        else:
            rec = data["recommendation"]
            dosage = float(rec["predicted_dosage"])
            volume = float(rec["volume_to_dispense"])

            cfg = rec.get("concentration_configuration") or {}
            mass_g = float(cfg.get("alum_mass_g", 0))
            vol_l = float(cfg.get("stock_solution_volume_l", 0))
            concentration = (mass_g / vol_l) if vol_l > 0 else None

            treatment = rec.get("predicted_treatment")
            if treatment == "ALUM":
                self.chemical_lbl.setText("Chemical: Aluminum Sulfate")
            elif treatment == "PACL":
                self.chemical_lbl.setText("Chemical: PACL")
            else:
                self.chemical_lbl.setText("Chemical: —")

            self.dosage_val_lbl.setText(f"{dosage:.2f}")
            self.dosage_val_lbl.setObjectName("DosageMainValue")
            self.volume_val_lbl.setText(f"{volume:.2f} mL")
            self.volume_val_lbl.setObjectName("DispenseVolumeValue")

            if concentration is not None:
                self.sample_concentration_caption.setText(
                    f"Using the {concentration:.2f} g/L stock solution"
                )
            else:
                self.sample_concentration_caption.setText("Using the —— g/L stock solution")

            mode = data.get("prediction_mode", "standard")
            self.model_caption.setText(
                "Predicted by Advance Model" if mode == "advance" else "Predicted by ML Model"
            )

        for widget in (self.dosage_val_lbl, self.volume_val_lbl):
            widget.style().unpolish(widget)
            widget.style().polish(widget)
