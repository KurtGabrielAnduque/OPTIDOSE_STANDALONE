from PySide6.QtCore import QEvent, QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.utils.dashboard_computations import format_number
from app.utils.history_utils import amount_text
from app.utils.treatment_utils import format_turbidity

_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_CENTER = Qt.AlignmentFlag.AlignCenter
WEEKLY_COLS = [
    ("Sample ID", 12, _LEFT),
    ("Session Started", 21, _LEFT),
    ("Raw NTU", 11, _CENTER),
    ("Applied dose", 14, _CENTER),
    ("Final NTU", 13, _CENTER),
    ("Trials", 8, _CENTER),
    ("NTU result", 14, _CENTER),
]
WEEKLY_COLS_HEADER = WEEKLY_COLS


class WeeklySessionSummaryView(QWidget):
    week_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # Top Control Strip
        top_bar = QHBoxLayout()
        top_bar.setSpacing(10)

        info_col = QVBoxLayout()
        info_col.setSpacing(1)
        self.week_range_lbl = QLabel("Weekly Session Summary")
        self.week_range_lbl.setObjectName("CardTitle")
        self.week_range_lbl.setWordWrap(True)
        self.count_sub_lbl = QLabel()
        self.count_sub_lbl.setObjectName("CardSubtitle")
        self.count_sub_lbl.setWordWrap(True)
        info_col.addWidget(self.week_range_lbl)
        info_col.addWidget(self.count_sub_lbl)

        self.week_combo = QComboBox()
        self.week_combo.setObjectName("WeekSelectorCombo")
        self.week_combo.setAccessibleName("Reporting week in Philippine time")
        self.week_combo.setMinimumWidth(194)
        self.week_combo.setFixedHeight(34)
        self.week_combo.currentIndexChanged.connect(self._on_combo_changed)

        self.latest_btn = QPushButton("Latest")
        self.latest_btn.setObjectName("LatestWeekButton")
        self.latest_btn.setFixedHeight(34)
        self.latest_btn.setToolTip("Follow the most recent week with saved sessions")
        self.latest_btn.clicked.connect(lambda: self.week_changed.emit(""))

        top_bar.addLayout(info_col, stretch=1)
        top_bar.addWidget(self.week_combo)
        top_bar.addWidget(self.latest_btn)
        root.addLayout(top_bar)

        # Table Card
        table_card = QFrame()
        table_card.setObjectName("AnalyticsCard")
        t_layout = QVBoxLayout(table_card)
        t_layout.setContentsMargins(0, 0, 0, 0)
        t_layout.setSpacing(0)

        header_bar = QFrame()
        header_bar.setObjectName("WeeklyHeaderBar")
        header_bar.setFixedHeight(34)
        self._header_bar = header_bar
        self._titles = QWidget(header_bar)
        h_layout = QHBoxLayout(self._titles)
        h_layout.setContentsMargins(8, 0, 8, 0)
        h_layout.setSpacing(6)

        for title, weight, align in WEEKLY_COLS_HEADER:
            lbl = QLabel(title)
            lbl.setObjectName("MiniTableHeaderWeekly")
            lbl.setAlignment(align)
            h_layout.addWidget(lbl, stretch=weight)

        t_layout.addWidget(header_bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.rows_container = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_container)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(0)
        self.rows_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.rows_container.setObjectName("WeeklyRows")
        self.rows_container.installEventFilter(self)
        self.scroll.horizontalScrollBar().valueChanged.connect(self._align_titles)
        self.scroll.setWidget(self.rows_container)
        t_layout.addWidget(self.scroll, stretch=1)

        self.empty_lbl = QLabel("No sessions recorded for this week.")
        self.empty_lbl.setObjectName("CardSubtitle")
        self.empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_lbl.hide()
        t_layout.addWidget(self.empty_lbl, stretch=1)

        root.addWidget(table_card, stretch=1)

    def _on_combo_changed(self, index: int) -> None:
        if index >= 0:
            week_key = self.week_combo.itemData(index)
            if week_key:
                self.week_changed.emit(week_key)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize and obj is self.rows_container:
            self._align_titles()
        return super().eventFilter(obj, event)

    def _align_titles(self):
        offset = self.scroll.horizontalScrollBar().value()
        self._titles.setGeometry(-offset, 0, self.rows_container.width(), self._header_bar.height())

    def _size_columns(self, frames):
        self._titles.ensurePolished()
        layouts = [self._titles.layout(), *(frame.layout() for frame in frames)]
        for index in range(len(WEEKLY_COLS)):
            cells = [layout.itemAt(index).widget() for layout in layouts]
            cells[0].setMinimumWidth(0)
            width = max(cell.sizeHint().width() for cell in cells)
            for cell in cells:
                cell.setMinimumWidth(width)
        self.rows_container.setMinimumWidth(self._titles.layout().minimumSize().width())
        self._align_titles()

    def update_summary(self, summary: dict) -> None:
        count = summary["sessionCount"]
        noun = "session" if count == 1 else "sessions"
        self.week_range_lbl.setText(f"{count} {noun} in selected week")
        caption = "Monday–Sunday · Asia/Manila"
        if summary["undatedCount"]:
            caption += f" · Undated records excluded: {summary['undatedCount']}"
        self.count_sub_lbl.setText(caption)
        self.latest_btn.setEnabled(not summary["followLatest"])
        with QSignalBlocker(self.week_combo):
            self.week_combo.clear()
            for opt in summary["weekOptions"]:
                self.week_combo.addItem(opt["label"], opt["key"])
            self.week_combo.setCurrentIndex(self.week_combo.findData(summary["selectedWeek"]))

        while self.rows_layout.count():
            widget = self.rows_layout.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()

        rows = summary["rows"]
        self._header_bar.setVisible(bool(rows))
        self.scroll.setVisible(bool(rows))
        self.empty_lbl.setVisible(not rows)
        self.scroll.horizontalScrollBar().setValue(0)
        self.scroll.verticalScrollBar().setValue(0)
        if not rows:
            return

        frames = []
        for row in rows:
            frame = self._build_row(row)
            self.rows_layout.addWidget(frame)
            frame.ensurePolished()
            frames.append(frame)
        self._size_columns(frames)

    def _build_row(self, row: dict) -> QFrame:
        frame = QFrame()
        frame.setObjectName("WeeklyRowFrame")
        frame.setFixedHeight(40)
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(6)

        vals = [
            (row["sampleId"], "MiniCellBold"),
            (row["startLabel"], "MiniCellMuted"),
            (format_turbidity(row["rawNTU"]), "MiniCellLabel"),
            (amount_text(row["appliedDose"]), "MiniCellLabel"),
            (format_turbidity(row["treatedNTU"], with_unit=True), "MiniCellBold"),
            (format_number(row["trialCount"], 0), "MiniCellLabel"),
        ]

        for idx, (text, obj_name) in enumerate(vals):
            lbl = QLabel(text)
            lbl.setTextFormat(Qt.TextFormat.PlainText)
            lbl.setObjectName(obj_name)
            lbl.setAlignment(WEEKLY_COLS[idx][2])
            layout.addWidget(lbl, stretch=WEEKLY_COLS[idx][1])

        # Result Badge
        badge_wrap = QWidget()
        b_layout = QHBoxLayout(badge_wrap)
        b_layout.setContentsMargins(0, 0, 0, 0)
        b_layout.setAlignment(_CENTER)

        res = row["result"]
        badge = QLabel(res["label"].upper())
        tone = res["tone"]
        if tone == "pass":
            badge.setObjectName("BadgePass")
        elif tone == "fail":
            badge.setObjectName("BadgeFail")
        else:
            badge.setObjectName("BadgePending")
        details = [
            f"Session: {row['statusLabel']}",
            f"Finished (Manila): {row['finishLabel']}",
            f"Duration: {row['durationLabel']}",
            f"Selected prediction: {amount_text(row['predictedDose'])}",
            f"Final applied: {amount_text(row['appliedDose'])}",
            f"Validated dose: {amount_text(row['validatedDose'])}",
        ]
        if row["outcomeNote"]:
            details.append(row["outcomeNote"])
        frame.setToolTip("\n".join(details))
        b_layout.addWidget(badge)
        layout.addWidget(badge_wrap, stretch=WEEKLY_COLS[6][1])

        return frame