from PySide6.QtCore import Qt, Signal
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
from app.ui.pages.treatment.components.treatment_action_bar import ChamberToggle


class DosageAdjustmentModal(QDialog):
    dosage_adjusted = Signal(float, float)  # (new_dosage_mg_l, new_volume_ml)

    def __init__(
        self,
        predicted_dosage: float,
        current_dosage: float,
        sample_volume: float,
        stock_concentration: float,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Adjust Coagulant Dosage")
        self.setModal(True)
        self.setFixedWidth(440)
        self.setObjectName("AdjustDosageDialog")

        self._sample_volume = sample_volume
        self._stock_concentration = stock_concentration
        self._setup_ui(predicted_dosage, current_dosage)

    def _setup_ui(self, predicted_dosage: float, current_dosage: float) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header
        header = QFrame()
        header.setObjectName("ModalHeader")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(20, 14, 20, 14)

        title = QLabel("Adjust Coagulant Dosage")
        title.setObjectName("ModalTitle")
        close_btn = QPushButton("✕")
        close_btn.setObjectName("ModalCloseBtn")
        close_btn.setFixedSize(26, 26)
        close_btn.clicked.connect(self.reject)

        h_layout.addWidget(title)
        h_layout.addStretch()
        h_layout.addWidget(close_btn)
        root.addWidget(header)

        # Body
        body = QVBoxLayout()
        body.setContentsMargins(20, 16, 20, 16)
        body.setSpacing(12)

        desc = QLabel(
            f"ML Model predicted {predicted_dosage:.2f} mg/L. Enter a new target dosage below; "
            f"pump dispense volume recalculates automatically from your {self._stock_concentration:g} g/L stock."
        )
        desc.setObjectName("ModalDesc")
        desc.setWordWrap(True)
        body.addWidget(desc)

        input_lbl = QLabel("NEW TARGET DOSAGE (mg/L)")
        input_lbl.setObjectName("ModalFieldLabel")
        body.addWidget(input_lbl)

        self.dosage_input = QLineEdit(f"{current_dosage:.2f}")
        self.dosage_input.setObjectName("ModalDosageInput")
        self.dosage_input.setValidator(QDoubleValidator(0.01, 5000.0, 2))
        self.dosage_input.textChanged.connect(self._recalculate_volume)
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

        # Fresh 1L Raw Water Sample Confirmation Toggle
        self.ack_box = QFrame()
        self.ack_box.setObjectName("ChamberConfirmBox")
        self.ack_box.setCursor(Qt.CursorShape.PointingHandCursor)
        ack_layout = QHBoxLayout(self.ack_box)
        ack_layout.setContentsMargins(12, 10, 12, 10)
        ack_layout.setSpacing(10)

        self.ack_switch = ChamberToggle()
        self.ack_switch.toggled.connect(self._on_ack_toggled)
        self.ack_box.mousePressEvent = lambda _e: self.ack_switch.toggle()

        self.ack_lbl = QLabel("Confirm a fresh 1L raw-water sample from the same source is secured")
        self.ack_lbl.setObjectName("ChamberLabelNormal")
        self.ack_lbl.setWordWrap(True)

        ack_layout.addWidget(self.ack_switch)
        ack_layout.addWidget(self.ack_lbl, stretch=1)
        body.addWidget(self.ack_box)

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
        f_layout.setContentsMargins(20, 12, 20, 12)
        f_layout.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryOutlineBtn")
        cancel_btn.setFixedHeight(36)
        cancel_btn.clicked.connect(self.reject)

        apply_btn = QPushButton("Apply & Retest")
        apply_btn.setObjectName("PrimaryBlackBtn")
        apply_btn.setFixedHeight(36)
        apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        apply_btn.clicked.connect(self._handle_apply)

        f_layout.addWidget(cancel_btn)
        f_layout.addWidget(apply_btn)
        root.addWidget(footer)

        self._recalculate_volume()

    def _compute_volume(self, dosage: float) -> float:
        return round((dosage * self._sample_volume) / self._stock_concentration, 2)

    def _recalculate_volume(self) -> None:
        try:
            dosage = float(self.dosage_input.text())
            if dosage > 0:
                self.vol_preview_lbl.setText(f"{self._compute_volume(dosage):.2f} mL")
                return
        except ValueError:
            pass
        self.vol_preview_lbl.setText("-- mL")

    def _on_ack_toggled(self, checked: bool) -> None:
        self.error_lbl.hide()
        self.ack_box.setObjectName("ChamberConfirmBoxChecked" if checked else "ChamberConfirmBox")
        self.ack_lbl.setObjectName("ChamberLabelChecked" if checked else "ChamberLabelNormal")
        for w in (self.ack_box, self.ack_lbl):
            w.style().unpolish(w)
            w.style().polish(w)

    def _handle_apply(self) -> None:
        try:
            dosage = float(self.dosage_input.text())
        except ValueError:
            self.error_lbl.setText("Please enter a valid numerical dosage.")
            self.error_lbl.show()
            return

        if dosage <= 0:
            self.error_lbl.setText("Target dosage must be greater than zero.")
            self.error_lbl.show()
            return

        if not self.ack_switch.isChecked():
            self.error_lbl.setText("Please confirm a fresh 1L raw-water sample is secured before retesting.")
            self.error_lbl.show()
            return

        self.dosage_adjusted.emit(dosage, self._compute_volume(dosage))
        self.accept()