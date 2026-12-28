from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from app.utils.dosage_utils import (
    calculate_dispense_volume,
    calculate_stock_concentration,
    format_amount,
)


class DosageAdjustmentModal(QDialog):
    dosage_adjusted = Signal(float, float)  # (new_dosage_mg_l, new_volume_ml)

    def __init__(
        self,
        predicted_dosage: float,
        current_dosage: float,
        raw_sample_volume_ml: float,
        stock_solution_volume_l: float,
        alum_mass_g: float,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Adjust Coagulant Dosage")
        self.setModal(True)
        self.setFixedWidth(440)
        self.setObjectName("AdjustDosageDialog")

        self._raw_sample_volume_ml = raw_sample_volume_ml
        try:
            self._strength = calculate_stock_concentration(stock_solution_volume_l, alum_mass_g)
        except ValueError:
            self._strength = None
        self._setup_ui(predicted_dosage, current_dosage)

    def _setup_ui(self, predicted_dosage: float, current_dosage: float) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Body
        body = QVBoxLayout()
        body.setContentsMargins(20, 16, 20, 60)
        body.setSpacing(12)

        stock_text = (
            f"Aluminum sulfate stock at {format_amount(self._strength)} g/L."
            if self._strength is not None
            else "Stock concentration unavailable."
        )
        self.desc = QLabel(
            f"Predicted dose {predicted_dosage:.2f} mg/L. {stock_text} "
            "Enter a new dose to preview the required volume."
        )
        self.desc.setObjectName("ModalDesc")
        self.desc.setWordWrap(True)
        body.addWidget(self.desc)

        input_lbl = QLabel("NEW TARGET DOSAGE (mg/L)")
        input_lbl.setObjectName("ModalFieldLabel")
        body.addWidget(input_lbl)

        self.dosage_input = QLineEdit(f"{current_dosage:.2f}")
        self.dosage_input.setObjectName("ModalDosageInput")
        validator = QDoubleValidator(0.01, 5000.0, 2, self.dosage_input)
        validator.setNotation(QDoubleValidator.Notation.StandardNotation)
        locale = QLocale.c()
        locale.setNumberOptions(QLocale.NumberOption.RejectGroupSeparator)
        validator.setLocale(locale)
        self.dosage_input.setValidator(validator)
        body.addWidget(self.dosage_input)

        # Live Pump Volume Preview
        preview_box = QFrame()
        preview_box.setObjectName("ModalPreviewBox")
        p_layout = QHBoxLayout(preview_box)
        p_layout.setContentsMargins(12, 10, 12, 10)
        p_lbl = QLabel("Recalculated Pump Volume:")
        p_lbl.setObjectName("ModalPreviewLabel")
        self.vol_preview_lbl = QLabel()
        self.vol_preview_lbl.setObjectName("ModalPreviewValue")
        p_layout.addWidget(p_lbl)
        p_layout.addStretch()
        p_layout.addWidget(self.vol_preview_lbl)
        body.addWidget(preview_box)

        # Error Label
        self.error_lbl = QLabel()
        self.error_lbl.setObjectName("ModalErrorBanner")
        self.error_lbl.setWordWrap(True)
        self.error_lbl.hide()
        body.addWidget(self.error_lbl)

        root.addLayout(body)

        # Footer
        footer = QFrame()
        footer.setObjectName("ModalFooter")
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(12, 12, 20, 0)
        f_layout.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryOutlineBtn")
        cancel_btn.setFixedHeight(36)
        cancel_btn.clicked.connect(self.reject)

        apply_btn = QPushButton("Apply && Retest")
        apply_btn.setObjectName("PrimaryBlackBtn")
        apply_btn.setFixedHeight(36)
        apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        apply_btn.clicked.connect(self._handle_apply)

        f_layout.addWidget(cancel_btn)
        f_layout.addWidget(apply_btn)
        root.addWidget(footer)

        self.dosage_input.textChanged.connect(self._on_dosage_changed)
        self._recalculate_volume()

    def _compute_volume(self, dosage: float) -> float:
        if self._strength is None:
            raise ValueError("Check the aluminum sulfate stock configuration.")
        return float(calculate_dispense_volume(dosage, self._raw_sample_volume_ml, self._strength))

    def _read_dose(self) -> float:
        if not self.dosage_input.hasAcceptableInput():
            raise ValueError("Enter 0.01 to 5000 mg/L with up to two decimal places.")
        return float(self.dosage_input.text())

    def _recalculate_volume(self) -> None:
        try:
            volume = self._compute_volume(self._read_dose())
            self.vol_preview_lbl.setText(f"{format_amount(volume, compact=True)} mL")
        except ValueError:
            self.vol_preview_lbl.setText("— mL")

    def _handle_apply(self) -> None:
        try:
            dosage = self._read_dose()
            volume = self._compute_volume(dosage)
        except ValueError as exc:
            self.error_lbl.setText(str(exc))
            self.error_lbl.show()
            return
        self.dosage_adjusted.emit(dosage, volume)
        self.accept()

    def _on_dosage_changed(self) -> None:
        self.error_lbl.hide()
        self._recalculate_volume()
