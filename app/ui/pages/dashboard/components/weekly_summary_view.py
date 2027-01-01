from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.utils.dashboard_computations import format_number
from app.utils.treatment_utils import format_turbidity

WEEKLY_COLS = [
    ("Sample Ref", 11, Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter),
    ("Session Started", 20, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Raw NTU", 11, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Applied Dose", 13, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Final NTU", 12, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Trials", 6, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Result", 16, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
]


WEEKLY_COLS_HEADER = [
    ("Sample Ref", 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
    ("Session Started", 22, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Raw NTU", 16, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Applied Dose", 15, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Final NTU", 12, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
    ("Trials", 9, Qt.AlignmentFlag.AlignCenter),
    ("Result", 15, Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter),
]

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
        self.count_sub_lbl = QLabel("Monday–Sunday · Asia/Manila · 0 sessions recorded")
        self.count_sub_lbl.setObjectName("CardSubtitle")
        info_col.addWidget(self.week_range_lbl)
        info_col.addWidget(self.count_sub_lbl)

        week_lbl = QLabel("Select Week:")
        week_lbl.setObjectName("MiniCellBold")

        self.week_combo = QComboBox()
        self.week_combo.setObjectName("WeekSelectorCombo")
        self.week_combo.setFixedSize(230, 34)
        self.week_combo.currentIndexChanged.connect(self._on_combo_changed)

        top_bar.addLayout(info_col)
        top_bar.addStretch()
        top_bar.addWidget(week_lbl)
        top_bar.addWidget(self.week_combo)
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
        h_layout = QHBoxLayout(header_bar)
        h_layout.setContentsMargins(14, 0, 14, 0)
        h_layout.setSpacing(8)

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

    def update_summary(self, summary: dict) -> None:
        self.week_range_lbl.setText(f"Week of {summary['weekLabel']}")
        count = summary["sessionCount"]
        noun = "session" if count == 1 else "sessions"
        self.count_sub_lbl.setText(f"Monday–Sunday · Asia/Manila · {count} {noun} recorded")

        # Refresh dropdown without firing recursive signals
        self.week_combo.blockSignals(True)
        self.week_combo.clear()
        selected_idx = 0
        for idx, opt in enumerate(summary["weekOptions"]):
            self.week_combo.addItem(opt["label"], opt["key"])
            if opt["key"] == summary["selectedWeek"]:
                selected_idx = idx
        self.week_combo.setCurrentIndex(selected_idx)
        self.week_combo.blockSignals(False)

        while self.rows_layout.count():
            child = self.rows_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        rows = summary["rows"]
        if not rows:
            self.scroll.hide()
            self.empty_lbl.show()
            return

        self.empty_lbl.hide()
        self.scroll.show()

        for row in rows:
            self.rows_layout.addWidget(self._build_row(row))

    def _build_row(self, row: dict) -> QFrame:
        frame = QFrame()
        frame.setObjectName("WeeklyRowFrame")
        frame.setFixedHeight(40)
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 0, 14, 0)
        layout.setSpacing(8)

        vals = [
            (row["sampleId"], "MiniCellBold"),
            (row["startLabel"], "MiniCellMuted"),
            (format_number(row["rawNTU"]), "MiniCellLabel"),
            (f"{format_number(row['appliedDose'])} mg/L", "MiniCellLabel"),
            (format_turbidity(row["treatedNTU"], with_unit=True), "MiniCellBold"),
            (format_number(row["trialCount"], 0), "MiniCellLabel"),
        ]

        for idx, (text, obj_name) in enumerate(vals):
            lbl = QLabel(text)
            lbl.setObjectName(obj_name)
            lbl.setAlignment(WEEKLY_COLS[idx][2])
            layout.addWidget(lbl, stretch=WEEKLY_COLS[idx][1])

        # Result Badge
        badge_wrap = QWidget()
        b_layout = QHBoxLayout(badge_wrap)
        b_layout.setContentsMargins(0, 0, 0, 0)
        b_layout.addStretch()

        res = row["result"]
        badge = QLabel(res["label"].upper())
        tone = res["tone"]
        if tone == "pass":
            badge.setObjectName("BadgePass")
        elif tone == "fail":
            badge.setObjectName("BadgeFail")
        else:
            badge.setObjectName("BadgePending")
        b_layout.addWidget(badge)
        layout.addWidget(badge_wrap, stretch=WEEKLY_COLS[6][1])

        return frame