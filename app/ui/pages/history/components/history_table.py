from datetime import datetime
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

# (Header Label, Stretch Weight, Horizontal Alignment)
COLUMN_SPECS = [
    ("Sample ID", 14, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
    ("Session Created", 16, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
    ("Raw NTU", 11, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Predicted Dose", 13, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignCenter),
    ("Validated Dose", 13, Qt.AlignmentFlag.AlignCenter),
    ("Final NTU", 11, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Status", 17, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
]

COLUMN_SPECS_HEADER = [
    ("Sample ID", 7, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Session Created", 20, Qt.AlignmentFlag.AlignRight| Qt.AlignmentFlag.AlignVCenter),
    ("Raw NTU", 15, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Predicted Dose", 14, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
    ("Validated Dose", 15, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
    ("Final NTU", 13, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
    ("Status", 12, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
]


class HistoryRowButton(QPushButton):
    """Full-width clickable row button representing a single treatment record."""

    def __init__(self, record: dict, parent=None):
        super().__init__(parent)
        self.record = record
        self.setObjectName("HistoryRowBtn")
        self.setFixedHeight(46)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._setup_ui()

    def _setup_ui(self) -> None:
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 14, 0)
        row.setSpacing(8)

        raw_wq = self.record.get("raw_water_quality", {})
        rec = self.record.get("recommendation", {})
        val = self.record.get("validation", {})
        trials = val.get("validation_trials", [])

        sample_id = self.record.get("sample_ref_number", "--")
        session_started_at = self._format_timestamp(val.get("session_started_at"))
        raw_ntu = f"{float(raw_wq.get('turbidity', 0)):.2f}"
        raw_ntu = self.data_format(raw_wq.get("turbidity"), "NTU")


        pred_dose = rec.get("predicted_dosage")
        pred_str = f"{float(pred_dose):.2f} mg/L" if pred_dose is not None else "--"

        final_dose = val.get("final_validated_dosage")
        final_dose_str = f"{float(final_dose):.2f} mg/L" if final_dose is not None else "--"
        dose_adjusted = (
            pred_dose is not None
            and final_dose is not None
            and float(final_dose) != float(pred_dose)
        )

        final_ntu_str = "--"
        if trials:
            last_turb = trials[-1].get("resulting_water_quality", {}).get("turbidity")
            if last_turb not in (None, ""):
                final_ntu_str = f"{float(last_turb):.2f} NTU"

        status_raw = val.get("overall_status", "in_progress")

        # Col 0: Sample ID
        lbl_id = QLabel(sample_id)
        lbl_id.setObjectName("RowSampleId")
        lbl_id.setAlignment(COLUMN_SPECS[0][2])
        row.addWidget(lbl_id, stretch=COLUMN_SPECS[0][1])

        # Col 1: Date Validated
        lbl_date = QLabel(session_started_at)
        lbl_date.setObjectName("RowDateText")
        lbl_date.setAlignment(COLUMN_SPECS[1][2])
        row.addWidget(lbl_date, stretch=COLUMN_SPECS[1][1])

        # Col 2: Raw NTU
        lbl_raw = QLabel(raw_ntu)
        lbl_raw.setObjectName("RowMetricText")
        lbl_raw.setAlignment(COLUMN_SPECS[2][2])
        row.addWidget(lbl_raw, stretch=COLUMN_SPECS[2][1])

        # Col 3: Predicted Dose
        lbl_pred = QLabel(pred_str)
        lbl_pred.setObjectName("RowMetricText")
        lbl_pred.setAlignment(COLUMN_SPECS[3][2])
        row.addWidget(lbl_pred, stretch=COLUMN_SPECS[3][1])

        # Col 4: Validated Dose (Highlight amber if operator adjusted from AI dose)
        lbl_val_dose = QLabel(final_dose_str)
        lbl_val_dose.setObjectName("RowDoseAdjusted" if dose_adjusted else "RowDoseText")
        lbl_val_dose.setAlignment(COLUMN_SPECS[4][2])
        row.addWidget(lbl_val_dose, stretch=COLUMN_SPECS[4][1])

        # Col 5: Final NTU
        lbl_final_ntu = QLabel(final_ntu_str)
        lbl_final_ntu.setObjectName("RowFinalNtu")
        lbl_final_ntu.setAlignment(COLUMN_SPECS[5][2])
        row.addWidget(lbl_final_ntu, stretch=COLUMN_SPECS[5][1])

        # Col 6: Status Badge + Chevron Cue
        status_box = QWidget()
        status_box.setObjectName("RowStatusContainer")
        s_layout = QHBoxLayout(status_box)
        s_layout.setContentsMargins(10, 10, 10, 10)
        s_layout.setSpacing(6)
        s_layout.addStretch()

        badge = QLabel(status_raw.upper())
        if status_raw in {'not_validated'}:
            badge.setText('INVALID')

        if status_raw in {"validated", "completed"}:
            badge.setObjectName("StatusBadgeValid")
        elif status_raw == "not_validated":
            badge.setObjectName("StatusBadgeFailed")
        else:
            badge.setObjectName("StatusBadgePending")

        chevron = QLabel("›")
        chevron.setObjectName("RowChevron")

        s_layout.addWidget(badge)
        s_layout.addWidget(chevron)
        row.addWidget(status_box, stretch=COLUMN_SPECS[6][1])

    # create a function to handle to reading presentation
    def data_format(self, data, unit=""):
        if data is None:
            return "--"

        try:
            formatted = f"{float(data):.2f}"
        except (TypeError, ValueError):
            return "--"

        return f"{formatted} {unit}".strip()

    @staticmethod
    def _format_timestamp(iso_str: str | None) -> str:
        if not iso_str:
            return "Pending"
        try:
            dt = datetime.fromisoformat(iso_str)
            return dt.strftime("%b %d, %Y · %I:%M %p")
        except ValueError:
            return iso_str

    


class HistoryTable(QFrame):
    record_selected = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("HistoryTableCard")
        self._setup_ui()

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 1. Fixed Column Header Bar
        header_bar = QFrame()
        header_bar.setObjectName("TableHeaderBar")
        header_bar.setFixedHeight(36)
        header_layout = QHBoxLayout(header_bar)
        header_layout.setContentsMargins(14, 0, 14, 0)
        header_layout.setSpacing(8)

        for title, weight, align in COLUMN_SPECS_HEADER:
            lbl = QLabel(title)
            lbl.setObjectName("TableHeaderCol")
            lbl.setAlignment(align)
            header_layout.addWidget(lbl, stretch=weight)

        root.addWidget(header_bar)

        # 2. Scrollable List of Row Buttons
        self.scroll_area = QScrollArea()
        self.scroll_area.setObjectName("HistoryScrollArea")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.rows_container = QWidget()
        self.rows_container.setObjectName("HistoryRowsContainer")
        self.rows_layout = QVBoxLayout(self.rows_container)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(0)
        self.rows_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.scroll_area.setWidget(self.rows_container)
        root.addWidget(self.scroll_area, stretch=1)

        # 3. Empty State Label
        self.empty_lbl = QLabel("No treatment records match the active filters.")
        self.empty_lbl.setObjectName("TableEmptyLabel")
        self.empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_lbl.hide()
        root.addWidget(self.empty_lbl, stretch=1)

    def populate(self, records: list[dict]) -> None:
        # Remove existing row buttons cleanly
        while self.rows_layout.count():
            child = self.rows_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not records:
            self.scroll_area.hide()
            self.empty_lbl.show()
            return

        self.empty_lbl.hide()
        self.scroll_area.show()

        for record in records:
            row_btn = HistoryRowButton(record)
            row_btn.clicked.connect(
                lambda _checked=False, rec=record: self.record_selected.emit(rec)
            )
            self.rows_layout.addWidget(row_btn)


