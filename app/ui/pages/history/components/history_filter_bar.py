from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)
from app.ui.pages.history.components.ntu_range_modal import NtuRangeModal


class HistoryFilterBar(QFrame):
    filters_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("HistoryFilterBar")

        self._min_ntu: float | None = None
        self._max_ntu: float | None = None
        self._date_filter_active = False

        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # 1. Today's Date Pill
        today_box = QFrame()
        today_box.setObjectName("TodayDateBox")
        today_box.setFixedHeight(38)
        t_layout = QVBoxLayout(today_box)
        t_layout.setContentsMargins(10, 4, 10, 4)
        t_layout.setSpacing(0)  

        today_tag = QLabel("TODAY")
        today_tag.setObjectName("TodayEyebrow")
        today_val = QLabel(QDate.currentDate().toString("MMM dd, yyyy"))
        today_val.setObjectName("TodayDateValue")

        t_layout.addWidget(today_tag)
        t_layout.addWidget(today_val)
        layout.addWidget(today_box)

        # 2. Search Bar (Sample ID or Status)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("HistorySearchInput")
        self.search_input.setFixedHeight(38)
        self.search_input.setFixedWidth(280)
        self.search_input.setPlaceholderText("Search Sample ID (e.g., SMPL-0001) or status...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(lambda _t: self.filters_changed.emit())
        layout.addWidget(self.search_input, stretch=1)

        # 3. NTU Range Modal Trigger Button
        self.ntu_range_btn = QPushButton("NTU Range: All")
        self.ntu_range_btn.setObjectName("FilterTriggerBtn")
        self.ntu_range_btn.setFixedHeight(38)
        self.ntu_range_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ntu_range_btn.clicked.connect(self._open_ntu_modal)
        layout.addWidget(self.ntu_range_btn)

        # 4. Date Filter (QDateEdit + Clear Button)
        self.date_box = QFrame()
        self.date_box.setObjectName("DateFilterBox")
        self.date_box.setFixedHeight(38)
        d_layout = QHBoxLayout(self.date_box)
        d_layout.setContentsMargins(8, 0, 6, 0)
        d_layout.setSpacing(4)

        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setObjectName("DateFilterEditInactive")
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.setCalendarPopup(True)
        self.date_edit.dateChanged.connect(self._on_date_picked)

        self.clear_date_btn = QPushButton("✕")
        self.clear_date_btn.setObjectName("ClearDateBtn")
        self.clear_date_btn.setFixedSize(22, 22)
        self.clear_date_btn.setToolTip("Clear Date Filter")
        self.clear_date_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_date_btn.clicked.connect(self.clear_date_filter)
        self.clear_date_btn.hide()

        d_layout.addWidget(self.date_edit)
        d_layout.addWidget(self.clear_date_btn)
        layout.addWidget(self.date_box)

    def _open_ntu_modal(self) -> None:
        modal = NtuRangeModal(self._min_ntu, self._max_ntu, parent=self)
        modal.range_applied.connect(self._on_ntu_range_applied)
        modal.exec()

    def _on_ntu_range_applied(self, min_ntu: float | None, max_ntu: float | None) -> None:
        self._min_ntu = min_ntu
        self._max_ntu = max_ntu

        if min_ntu is None and max_ntu is None:
            self.ntu_range_btn.setText("NTU Range: All")
            self.ntu_range_btn.setObjectName("FilterTriggerBtn")
        else:
            lo = f"{min_ntu:.1f}" if min_ntu is not None else "0"
            hi = f"{max_ntu:.1f}" if max_ntu is not None else "∞"
            self.ntu_range_btn.setText(f"NTU: {lo}–{hi}")
            self.ntu_range_btn.setObjectName("FilterTriggerBtnActive")

        self.ntu_range_btn.style().unpolish(self.ntu_range_btn)
        self.ntu_range_btn.style().polish(self.ntu_range_btn)
        self.filters_changed.emit()

    def _on_date_picked(self, _date: QDate) -> None:
        self._date_filter_active = True
        self.date_box.setObjectName("DateFilterBoxActive")
        self.date_edit.setObjectName("DateFilterEditActive")
        self.clear_date_btn.show()
        for w in (self.date_box, self.date_edit):
            w.style().unpolish(w)
            w.style().polish(w)
        self.filters_changed.emit()

    def clear_date_filter(self) -> None:
        self._date_filter_active = False
        self.date_box.setObjectName("DateFilterBox")
        self.date_edit.setObjectName("DateFilterEditInactive")
        self.clear_date_btn.hide()
        for w in (self.date_box, self.date_edit):
            w.style().unpolish(w)
            w.style().polish(w)
        self.filters_changed.emit()

    def reset_all(self) -> None:
        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self._min_ntu = None
        self._max_ntu = None
        self.ntu_range_btn.setText("NTU Range: All")
        self.ntu_range_btn.setObjectName("FilterTriggerBtn")
        self.ntu_range_btn.style().unpolish(self.ntu_range_btn)
        self.ntu_range_btn.style().polish(self.ntu_range_btn)
        self.clear_date_filter()

    def get_filter_state(self) -> dict:
        return {
            "search": self.search_input.text().strip().lower(),
            "min_ntu": self._min_ntu,
            "max_ntu": self._max_ntu,
            "date": self.date_edit.date().toString("yyyy-MM-dd") if self._date_filter_active else None,
        }