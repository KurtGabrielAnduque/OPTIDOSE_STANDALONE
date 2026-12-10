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


class NtuRangeModal(QDialog):
    range_applied = Signal(object, object)  # (min_ntu: float | None, max_ntu: float | None)

    def __init__(
        self,
        current_min: float | None = None,
        current_max: float | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Filter by Final Turbidity (NTU)")
        self.setModal(True)
        self.setFixedWidth(400)
        self.setObjectName("NtuRangeDialog")
        self._setup_ui(current_min, current_max)

    def _setup_ui(self, current_min: float | None, current_max: float | None) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header
        header = QFrame()
        header.setObjectName("ModalHeader")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(20, 14, 20, 14)

        title = QLabel("Filter by Final Result (NTU)")
        title.setObjectName("ModalTitle")


        h_layout.addWidget(title)
        h_layout.addStretch()
        root.addWidget(header)

        # Body
        body = QVBoxLayout()
        body.setContentsMargins(20, 16, 20, 16)
        body.setSpacing(12)

        desc = QLabel("Set minimum and/or maximum post-treatment turbidity bounds in NTU.")
        desc.setObjectName("ModalDesc")
        desc.setWordWrap(True)
        body.addWidget(desc)

        # Quick Presets for Touchscreen
        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)

        pass_preset = QPushButton("≤ 5.00 NTU (Passed)")
        pass_preset.setObjectName("PresetChipBtn")
        pass_preset.setFixedHeight(32)
        pass_preset.setCursor(Qt.CursorShape.PointingHandCursor)
        pass_preset.clicked.connect(lambda: self._fill_inputs("0.00", "5.00"))

        fail_preset = QPushButton("> 5.00 NTU (Exceeded)")
        fail_preset.setObjectName("PresetChipBtn")
        fail_preset.setFixedHeight(32)
        fail_preset.setCursor(Qt.CursorShape.PointingHandCursor)
        fail_preset.clicked.connect(lambda: self._fill_inputs("5.01", ""))

        preset_row.addWidget(pass_preset)
        preset_row.addWidget(fail_preset)
        body.addLayout(preset_row)

        # Min & Max Side-by-Side Inputs
        inputs_row = QHBoxLayout()
        inputs_row.setSpacing(12)

        validator = QDoubleValidator(0.0, 10000.0, 2)

        min_col = QVBoxLayout()
        min_col.setSpacing(4)
        min_lbl = QLabel("MIN TURBIDITY (NTU)")
        min_lbl.setObjectName("ModalFieldLabel")
        self.min_input = QLineEdit("" if current_min is None else f"{current_min:.2f}")
        self.min_input.setObjectName("ModalNtuInput")
        self.min_input.setPlaceholderText("0.00")
        self.min_input.setValidator(validator)
        min_col.addWidget(min_lbl)
        min_col.addWidget(self.min_input)

        max_col = QVBoxLayout()
        max_col.setSpacing(4)
        max_lbl = QLabel("MAX TURBIDITY (NTU)")
        max_lbl.setObjectName("ModalFieldLabel")
        self.max_input = QLineEdit("" if current_max is None else f"{current_max:.2f}")
        self.max_input.setObjectName("ModalNtuInput")
        self.max_input.setPlaceholderText("Any")
        self.max_input.setValidator(validator)
        max_col.addWidget(max_lbl)
        max_col.addWidget(self.max_input)

        inputs_row.addLayout(min_col)
        inputs_row.addLayout(max_col)
        body.addLayout(inputs_row)

        self.error_lbl = QLabel()
        self.error_lbl.setObjectName("ModalErrorBanner")
        self.error_lbl.hide()
        body.addWidget(self.error_lbl)

        root.addLayout(body)

        # Footer
        footer = QFrame()
        footer.setObjectName("ModalFooter")
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(20, 12, 20, 12)
        f_layout.setSpacing(8)

        clear_btn = QPushButton("Clear Range")
        clear_btn.setObjectName("SecondaryOutlineBtn")
        clear_btn.setFixedHeight(36)
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.clicked.connect(self._handle_clear)

        apply_btn = QPushButton("Apply NTU Range")
        apply_btn.setObjectName("PrimaryBlackBtn")
        apply_btn.setFixedHeight(36)
        apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        apply_btn.clicked.connect(self._handle_apply)

        f_layout.addWidget(clear_btn)
        f_layout.addStretch()
        f_layout.addWidget(apply_btn)
        root.addWidget(footer)

    def _fill_inputs(self, min_val: str, max_val: str) -> None:
        self.error_lbl.hide()
        self.min_input.setText(min_val)
        self.max_input.setText(max_val)

    def _handle_clear(self) -> None:
        self.range_applied.emit(None, None)
        self.accept()

    def _handle_apply(self) -> None:
        min_text = self.min_input.text().strip()
        max_text = self.max_input.text().strip()

        min_val = float(min_text) if min_text else None
        max_val = float(max_text) if max_text else None

        if min_val is not None and max_val is not None and min_val > max_val:
            self.error_lbl.setText("Minimum NTU cannot be greater than Maximum NTU.")
            self.error_lbl.show()
            return

        self.range_applied.emit(min_val, max_val)
        self.accept()