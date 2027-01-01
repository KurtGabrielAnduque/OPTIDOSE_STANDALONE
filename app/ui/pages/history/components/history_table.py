
from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.utils.datetime_utils import format_datetime
from app.utils.history_utils import (
    HistoryResult,
    amount_text,
    as_dict,
    sample_reference,
)
from app.utils.treatment_utils import format_turbidity, turbidity_status

# Header and rows must distribute the available space identically.
_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_CENTER = Qt.AlignmentFlag.AlignCenter
COLUMN_SPECS = [
    ("Sample ID", 13, _LEFT),
    ("Session Started", 20, _LEFT),
    ("Raw NTU", 12, _CENTER),
    ("Predicted Dose", 14, _CENTER),
    ("Validated Dose", 14, _CENTER),
    ("Final NTU", 12, _CENTER),
    ("Status", 18, _CENTER),
]
COLUMN_SPECS_HEADER = COLUMN_SPECS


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

        result = HistoryResult.from_record(self.record)
        val = as_dict(self.record.get("validation"))
        sample_id = sample_reference(self.record)
        session_text = format_datetime(val.get("session_started_at"))
        raw_ntu = format_turbidity(result.raw_ntu, with_unit=True, fallback="--")
        pred_str = amount_text(result.predicted_dose, fallback="--")
        final_dose_str = amount_text(result.validated_dose, fallback="--")
        dose_adjusted = (
            result.predicted_dose is not None
            and result.validated_dose is not None
            and result.validated_dose != result.predicted_dose
        )
        final_ntu_str = format_turbidity(result.final_ntu, with_unit=True, fallback="--")

        # Col 0: Sample ID
        lbl_id = QLabel(sample_id)
        lbl_id.setTextFormat(Qt.TextFormat.PlainText)
        lbl_id.setObjectName("RowSampleId")
        lbl_id.setAlignment(COLUMN_SPECS[0][2])
        row.addWidget(lbl_id, stretch=COLUMN_SPECS[0][1])

        # Col 1: Session Started (Philippine time)
        lbl_date = QLabel(session_text)
        lbl_date.setObjectName("RowDateText")

        if session_text != "Unavailable":
            lbl_date.setToolTip("Philippine time (UTC+08:00)")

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
        lbl_final_ntu.setProperty("outcome", turbidity_status(result.final_ntu))
        lbl_final_ntu.setAlignment(COLUMN_SPECS[5][2])
        row.addWidget(lbl_final_ntu, stretch=COLUMN_SPECS[5][1])

        # Col 6: Status Badge + Chevron Cue
        status_box = QWidget()
        status_box.setObjectName("RowStatusContainer")
        s_layout = QHBoxLayout(status_box)
        s_layout.setContentsMargins(0, 10, 0, 10)
        s_layout.setSpacing(5)
        s_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        badge = QLabel(result.status_label)
        badge.setObjectName(result.badge_name)
        badge.setToolTip(result.outcome_note)

        chevron = QLabel("›")
        chevron.setObjectName("RowChevron")

        s_layout.addWidget(badge)
        s_layout.addWidget(chevron)
        row.addWidget(status_box, stretch=COLUMN_SPECS[6][1])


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
        self._header_bar = header_bar
        self._titles = QWidget(header_bar)
        header_layout = QHBoxLayout(self._titles)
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
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_area.horizontalScrollBar().valueChanged.connect(self._align_titles)

        self.rows_container = QWidget()
        self.rows_container.setObjectName("HistoryRowsContainer")
        self.rows_layout = QVBoxLayout(self.rows_container)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(0)
        self.rows_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.rows_container.installEventFilter(self)
        self.scroll_area.setWidget(self.rows_container)
        root.addWidget(self.scroll_area, stretch=1)

        # 3. Empty State Label
        self.empty_lbl = QLabel("No treatment records match the active filters.")
        self.empty_lbl.setObjectName("TableEmptyLabel")
        self.empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_lbl.hide()
        root.addWidget(self.empty_lbl, stretch=1)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize and obj is self.rows_container:
            self._align_titles()
        return super().eventFilter(obj, event)

    def _align_titles(self) -> None:
        # Pin the header vertically while following the actual row width and scroll offset.
        offset = self.scroll_area.horizontalScrollBar().value()
        self._titles.setGeometry(-offset, 0, self.rows_container.width(), self._header_bar.height())

    def _size_columns(self, rows: list[HistoryRowButton]) -> None:
        self._titles.ensurePolished()
        layouts = [self._titles.layout(), *(row.layout() for row in rows)]
        for index in range(len(COLUMN_SPECS)):
            cells = [layout.itemAt(index).widget() for layout in layouts]
            cells[0].setMinimumWidth(0)
            width = max(cell.sizeHint().width() for cell in cells)
            for cell in cells:
                cell.setMinimumWidth(width)
        self.rows_container.setMinimumWidth(self._titles.layout().minimumSize().width())
        self._align_titles()

    def populate(self, records: list[dict], *, filtering: bool = False) -> None:
        # Remove existing row buttons cleanly
        while self.rows_layout.count():
            child = self.rows_layout.takeAt(0)
            if child.widget():
                child.widget().hide()
                child.widget().deleteLater()

        self.scroll_area.horizontalScrollBar().setValue(0)
        self.scroll_area.verticalScrollBar().setValue(0)
        if not records:
            self._header_bar.hide()
            self.empty_lbl.setText(
                "No treatment records match the active filters." if filtering
                else "No treatment sessions saved yet."
            )
            self.scroll_area.hide()
            self.empty_lbl.show()
            return

        self._header_bar.show()
        self.empty_lbl.hide()
        self.scroll_area.show()
        rows = []

        for record in records:
            row_btn = HistoryRowButton(record)
            row_btn.clicked.connect(
                lambda _checked=False, rec=record: self.record_selected.emit(rec)
            )
            self.rows_layout.addWidget(row_btn)
            row_btn.ensurePolished()
            rows.append(row_btn)
        self._size_columns(rows)


