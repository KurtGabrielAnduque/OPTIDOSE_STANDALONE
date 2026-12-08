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

        # prepare the parameters for computation
        self._raw_sample_volume_ml = raw_sample_volume_ml
        self._stock_solution_volume_l = stock_solution_volume_l
        self._alum_mass_g = alum_mass_g

        # create a follow up catcher if the receive improper data

        #========
        
        # function here in UI DIALOGBOX

        #==============

        # setup the UI
        self._setup_ui(predicted_dosage, current_dosage)

    def _setup_ui(self, predicted_dosage: float, current_dosage: float) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)


        # Body
        body = QVBoxLayout()
        body.setContentsMargins(20, 16, 20, 60)
        body.setSpacing(12)

        desc = QLabel(
            f"ML Model predicted {predicted_dosage:.2f} mg/L. Enter a new target dosage below; "
            f"pump dispense volume recalculates automatically from your {self._alum_mass_g:g} g/L stock."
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
        f_layout.setContentsMargins(12, 12, 20, 0)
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
        # Calculate prepared stock solution concentration (mg/L)
        stock_concentration_mg_per_l = (self._alum_mass_g * 1000) / self._stock_solution_volume_l

        # Convert raw-water treatment volume from mL to L
        raw_sample_volume_l = (self._raw_sample_volume_ml / 1000)

        # Calculate the required alum mass (mg)
        required_alum_mass_mg = (dosage * raw_sample_volume_l)

        # Calculate stock solution volume (L)
        dispense_volume_l = (required_alum_mass_mg/ stock_concentration_mg_per_l)

        # Convert L to mL
        return round(dispense_volume_l * 1000, 2)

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