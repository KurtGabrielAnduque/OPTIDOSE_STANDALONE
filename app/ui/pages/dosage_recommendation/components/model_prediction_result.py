from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from app.mock_data.dosage_data import ALUM, MAIN, PACL
from app.utils.dosage_utils import format_amount

PACL_WARNING = (
    "PACl treatment is currently unsupported by the dispensing system. "
    "This prediction is provided for comparison purposes only."
)
CHEMICAL_NAMES = {ALUM: "Aluminum sulfate", PACL: "PACl"}


def _display_number(value: float) -> str:
    return format_amount(value, compact=True)


class ModelPredictionResult(QFrame):
    advance_model_requested = Signal()
    alternative_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PredictionMonolithCard")
        self.setFixedWidth(265)
        self._setup_ui()
        self.set_prediction(None)

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)

        def label(name, text=""):
            widget = QLabel(text)
            widget.setObjectName(name)
            return widget

        heading = QHBoxLayout()
        heading.addWidget(label("PredictionTag", "PREDICTED DOSAGE"))
        heading.addStretch()
        self.role_badge = label("PredictionRole")
        heading.addWidget(self.role_badge)
        layout.addLayout(heading)
        layout.addStretch(1)

        self.chemical_lbl = label("ChemicalTitle")
        layout.addWidget(self.chemical_lbl)
        dose = QHBoxLayout()
        self.dosage_val_lbl = label("DosageMainValue")
        self.dosage_unit_lbl = label("DosageMainUnit", "mg/L")
        dose.addWidget(self.dosage_val_lbl)
        dose.addWidget(self.dosage_unit_lbl, alignment=Qt.AlignmentFlag.AlignBottom)
        dose.addStretch()
        layout.addLayout(dose)

        controls = QHBoxLayout()
        self.model_caption = label("PredictionSubtext")
        self.alt_btn = QPushButton()
        self.alt_btn.setObjectName("AlternativeBtn")
        self.alt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.alt_btn.clicked.connect(self.alternative_requested.emit)
        controls.addWidget(self.model_caption)
        controls.addStretch()
        controls.addWidget(self.alt_btn)
        layout.addLayout(controls)
        layout.addStretch(1)

        divider = QFrame()
        divider.setObjectName("PredictionDivider")
        divider.setFixedHeight(1)
        layout.addWidget(divider)
        layout.addStretch(1)

        self.dispense_caption = label("PredictionSubtext", "Stock solution to dispense")
        self.volume_val_lbl = label("DispenseVolumeValue")
        self.sample_concentration_caption = label("PredictionSubtext")
        self.warning_lbl = label("PredictionWarning", PACL_WARNING)
        self.warning_lbl.setWordWrap(True)
        self.volume_layout = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self.volume_layout.setSpacing(2)
        self.volume_layout.addWidget(self.dispense_caption)
        self.volume_layout.addWidget(self.volume_val_lbl)
        layout.addLayout(self.volume_layout)
        layout.addWidget(self.sample_concentration_caption)
        layout.addWidget(self.warning_lbl)
        layout.addStretch(1)

        self.advance_model = QPushButton("ADVANCED MODEL")
        self.advance_model.setObjectName("AdvanceModelStyle")
        self.advance_model.setFixedHeight(30)
        self.advance_model.setCursor(Qt.CursorShape.PointingHandCursor)
        self.advance_model.clicked.connect(self.advance_model_requested.emit)
        layout.addWidget(self.advance_model)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Leave space for the full PACl warning even in the smallest app window.
        compact = event.size().height() < 350
        if self.property("compact") == compact:
            return
        self.setProperty("compact", compact)
        direction = QBoxLayout.Direction
        self.volume_layout.setDirection(direction.LeftToRight if compact else direction.TopToBottom)
        self.volume_layout.setStretch(0, 1 if compact else 0)
        self.layout().setSpacing(2 if compact else 4)
        for widget in self.findChildren(QLabel):
            widget.style().unpolish(widget)
            widget.style().polish(widget)
            widget.updateGeometry()

    def set_prediction(self, data: dict | None, role: str = MAIN) -> None:
        """Render one candidate. The page owns the view state and the original ranking."""
        main = role == MAIN
        item = data[role] if data else {}
        chemical = item.get("predicted_treatment")
        pacl = chemical == PACL
        self.warning_lbl.setVisible(pacl)
        self.dispense_caption.setText("Comparison volume" if pacl else "Stock solution to dispense")
        self.role_badge.setVisible(bool(data))
        self.alt_btn.setVisible(bool(data))
        self.alt_btn.setEnabled(bool(data))
        self.chemical_lbl.setText(CHEMICAL_NAMES.get(chemical, "Chemical pending"))
        self.volume_val_lbl.setText("— mL")
        if not data:
            self.dosage_val_lbl.setText("—")
            self.model_caption.setText("Awaiting prediction")
            self.sample_concentration_caption.setText("Awaiting stock settings")
            return

        self.role_badge.setText("Recommended" if main else "Alternative")
        self.role_badge.setProperty("alternative", not main)
        self.role_badge.style().unpolish(self.role_badge)
        self.role_badge.style().polish(self.role_badge)
        self.alt_btn.setText("Check Alternative\nPrediction" if main else "Show Main\nPrediction")
        self.alt_btn.setAccessibleName(self.alt_btn.text().replace("\n", " "))
        self.dosage_val_lbl.setText(f"{item['predicted_dosage']:.2f}")
        if main:
            model = "Advanced Model" if data["prediction_mode"] == "advance" else "ML Model"
            self.model_caption.setText(f"Predicted by\n{model}")
        else:
            original = CHEMICAL_NAMES[data[MAIN]["predicted_treatment"]]
            self.model_caption.setText(f"Main prediction\n{original}")

        # The volume is a prediction. Eligibility is checked independently on validation.
        volume = item["volume_to_dispense"]
        strength = item["stock_concentration_mg_per_ml"]
        if volume is None or strength is None:
            self.sample_concentration_caption.setText(
                f"{CHEMICAL_NAMES[chemical]} stock unavailable"
            )
            return

        self.volume_val_lbl.setText(f"{_display_number(volume)} mL")
        if pacl:
            stock_label = f"Mock PACl stock  ·  {_display_number(strength)} mg/mL"
        else:
            stock_label = f"Using {_display_number(strength)} g/L aluminum sulfate stock"
        self.sample_concentration_caption.setText(stock_label)
