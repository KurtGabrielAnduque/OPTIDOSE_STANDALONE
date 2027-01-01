from PySide6.QtCore import QDate, QSignalBlocker, Qt, QTimer, Signal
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

# LETS IMPORT THE SHARED DATE UTILITY
from app.utils.datetime_utils import format_date, get_current_manila_date
from app.utils.treatment_utils import EXCEEDED_MINIMUM, TURBIDITY_LIMIT


class HistoryFilterBar(QFrame):
    filters_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("HistoryFilterBar")

        self._min_ntu: float | None = None
        self._max_ntu: float | None = None
        self._date_filter_active = False

        self._setup_ui() 
        self._refresh_today() # get today date

        self._today_timer = QTimer(self)
        self._today_timer.timeout.connect(self._refresh_today)
        self._today_timer.start(60_000)
        # Every 60 seconds, the application checks the current Manila date. 
        # This accommodates situations where OptiDose remains open overnight.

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
        self.today_val = QLabel()
        self.today_val.setObjectName("TodayDateValue")
        self.today_val.setToolTip("Philippine time (UTC+08:00)")

        t_layout.addWidget(today_tag)
        t_layout.addWidget(self.today_val)
        layout.addWidget(today_box)

        # 2. Search Bar (Sample ID or Status)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("HistorySearchInput")
        self.search_input.setFixedHeight(38)
        self.search_input.setMinimumWidth(72)
        self.search_input.setMaximumWidth(280)
        self.search_input.setPlaceholderText("Sample ID or status")
        self.search_input.setToolTip("Search by sample ID, Validated or Not validated")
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

        self.date_edit = QDateEdit()
        self.date_edit.setObjectName("DateFilterEditInactive")
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.setCalendarPopup(True)
        self.date_edit.dateChanged.connect(self._on_date_picked)

        calendar = self.date_edit.calendarWidget()
        calendar.clicked.connect(self._on_calendar_confirmed)
        calendar.activated.connect(self._on_calendar_confirmed)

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
        try:
            modal.exec()
        finally:
            modal.deleteLater()

    def _on_ntu_range_applied(self, min_ntu: float | None, max_ntu: float | None) -> None:
        self._min_ntu = min_ntu
        self._max_ntu = max_ntu

        if min_ntu is None and max_ntu is None:
            self.ntu_range_btn.setText("NTU Range: All")
            self.ntu_range_btn.setObjectName("FilterTriggerBtn")
        else:
            if min_ntu == EXCEEDED_MINIMUM:
                text = f"> {TURBIDITY_LIMIT:.2f}"
                if max_ntu is not None:
                    text += f" to {max_ntu}"
            else:
                lo = str(min_ntu) if min_ntu is not None else "0"
                hi = str(max_ntu) if max_ntu is not None else "∞"
                text = f"{lo}–{hi}"
            self.ntu_range_btn.setText(f"NTU: {text}")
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
        self._refresh_today() # after clearning date filter we must refresh the date presentation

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

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._refresh_today()

    def _refresh_today(self) -> None:
        today = get_current_manila_date()
        self.today_val.setText(format_date(today))

        if not self._date_filter_active:
            current = QDate(today.year, today.month, today.day)

            if self.date_edit.date() != current:
                with QSignalBlocker(self.date_edit):
                    self.date_edit.setDate(current)

    def _on_calendar_confirmed(self, selected: QDate) -> None:
        # Selecting the displayed date does not emit dateChanged.
        if not self._date_filter_active and selected == self.date_edit.date():
            self._on_date_picked(selected)