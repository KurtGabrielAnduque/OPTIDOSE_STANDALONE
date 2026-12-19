from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

# (dict_key, display_label, unit, min_val, max_val, placeholder)
ADVANCE_PARAM_SPECS = [
    ("turbidity", "TURBIDITY", "NTU", 0.0, 5000.0, "e.g., 200.00"),
    ("ph", "pH LEVEL", "pH", 0.0, 14.0, "e.g., 7.46"),
    ("conductivity", "CONDUCTIVITY", "µS/cm", 0.0, 10000.0, "e.g., 106.00"),
    ("temperature", "TEMPERATURE", "°C", 0.0, 60.0, "e.g., 28.40"),
    ("alkalinity", "ALKALINITY", "mg/L as CaCO₃", 0.0, 1000.0, "e.g., 66.00"),
    ("flow_rate", "FLOW RATE", "Million Liters per Day", 0.0, 1000.0, "e.g., 860.00"),
]


class AdvanceModelModal(QDialog):
    parameters_submitted = Signal(dict)

    def __init__(self, current_params: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Advance Model — Manual Parameters")
        self.setModal(True)
        self.setFixedWidth(480)
        self.setObjectName("AdvanceModelDialog")
        self._inputs: dict[str, QLineEdit] = {}
        self._setup_ui(current_params or {})

    def _setup_ui(self, current_params: dict) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header
        header = QFrame()
        header.setObjectName("ModalHeader")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(20, 14, 20, 14)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Advance Model Parameters")
        title.setObjectName("ModalTitle")
        subtitle = QLabel("Manually enter measured water quality values to run a prediction.")
        subtitle.setObjectName("ModalDesc")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)

        h_layout.addLayout(title_col)
        h_layout.addStretch()
        root.addWidget(header)

        # Body: 2-Column Parameter Grid
        body = QVBoxLayout()
        body.setContentsMargins(20, 16, 20, 16)
        body.setSpacing(12)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(12)

        total = len(ADVANCE_PARAM_SPECS)
        for idx, (key, label, unit, min_v, max_v, placeholder) in enumerate(ADVANCE_PARAM_SPECS):
            field_col = QVBoxLayout()
            field_col.setSpacing(4)

            lbl = QLabel(f"{label}  <span style='color:#71717A; font-weight:500;'>({unit})</span>")
            lbl.setObjectName("ModalFieldLabel")

            inp = QLineEdit()
            inp.setObjectName("ModalParamInput")
            inp.setFixedHeight(36)
            inp.setPlaceholderText(placeholder)

            # StandardNotation prevents scientific notation like "1e5"
            validator = QDoubleValidator(min_v, max_v, 2, inp)
            validator.setNotation(QDoubleValidator.Notation.StandardNotation)
            inp.setValidator(validator)

            # Pre-fill from existing reading if available (handles "ph" / "pH")
            existing = (
                current_params.get("ph") if "ph" in current_params else current_params.get("pH")
            ) if key == "ph" else current_params.get(key)

            if existing is not None:
                try:
                    inp.setText(f"{float(existing):.2f}")
                except (TypeError, ValueError):
                    pass

            self._inputs[key] = inp
            field_col.addWidget(lbl)
            field_col.addWidget(inp)

            row_idx = idx // 2
            col_idx = idx % 2
            # If the last item sits alone on a row, span both columns
            col_span = 2 if (idx == total - 1 and col_idx == 0) else 1
            grid.addLayout(field_col, row_idx, col_idx, 1, col_span)

        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        body.addLayout(grid)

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
        f_layout.setSpacing(8)

        clear_btn = QPushButton("Clear All")
        clear_btn.setObjectName("SecondaryOutlineBtn")
        clear_btn.setFixedHeight(36)
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.clicked.connect(self._handle_clear)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryOutlineBtn")
        cancel_btn.setFixedHeight(36)
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)

        submit_btn = QPushButton("Run Prediction")
        submit_btn.setObjectName("PrimaryBlackBtn")
        submit_btn.setFixedHeight(36)
        submit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        submit_btn.clicked.connect(self._handle_submit)

        f_layout.addWidget(clear_btn)
        f_layout.addStretch()
        f_layout.addWidget(cancel_btn)
        f_layout.addWidget(submit_btn)
        root.addWidget(footer)

    def _handle_clear(self) -> None:
        self.error_lbl.hide()
        for inp in self._inputs.values():
            inp.clear()

    def _handle_submit(self) -> None:
        parsed: dict[str, float] = {}
        errors: list[str] = []

        # Explicit bounds check (QDoubleValidator alone allows intermediate out-of-range input)
        for key, label, unit, min_v, max_v, _ in ADVANCE_PARAM_SPECS:
            raw_text = self._inputs[key].text().strip()
            pretty_name = "pH" if key == "ph" else label.title()
            if not raw_text:
                errors.append(f"{pretty_name} is required.")
                continue
            try:
                val = float(raw_text)
            except ValueError:
                errors.append(f"{pretty_name} must be a valid number.")
                continue
            if not (min_v <= val <= max_v):
                errors.append(f"{pretty_name} must be between {min_v:g} and {max_v:g} {unit}.")
                continue
            parsed[key] = val

        if errors:
            self.error_lbl.setText("\n".join(errors))
            self.error_lbl.show()
            return

        self.error_lbl.hide()
        self.parameters_submitted.emit(parsed)
        self.accept()
