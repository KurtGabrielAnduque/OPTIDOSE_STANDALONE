from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


from app.mock_data.history_data import history_dashboard_data
from app.ui.pages.history.components.history_filter_bar import HistoryFilterBar
from app.ui.pages.history.components.history_table import HistoryTable
from app.ui.pages.history.components.history_detail_modal import HistoryDetailModal

from app.utils.datetime_utils import convert_to_manila_time # import from  shared time utility



class HistoryPage(QFrame):
    def __init__(self, records: list[dict] | None = None):
        super().__init__()
        self.setObjectName("HistoryFrame")
        self._records: list[dict] = list(records) if records is not None else list(history_dashboard_data)

        self._load_style()
        self._setup_ui()
        self._apply_filters()

    def _load_style(self) -> None:
        qss_path = Path(__file__).parent / "styles" / "history_page_style.qss"
        if qss_path.exists():
            self.setStyleSheet(qss_path.read_text(encoding="utf-8"))

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(10)

        # 1. Header
        root.addLayout(self._build_header())

        top_divider = QFrame()
        top_divider.setObjectName("HairlineDivider")
        top_divider.setFixedHeight(1)
        root.addWidget(top_divider)

        # 2. Filter Bar (Today's Date, Search, NTU Range Modal, Date Picker)
        self.filter_bar = HistoryFilterBar()
        self.filter_bar.filters_changed.connect(self._apply_filters)
        root.addWidget(self.filter_bar)

        # 3. Records Table
        self.history_table = HistoryTable()
        self.history_table.record_selected.connect(self._open_detail_modal)
        root.addWidget(self.history_table, stretch=1)

        # 4. Compact Footer Bar
        footer_row = QHBoxLayout()
        self.count_lbl = QLabel("Showing 0 entries")
        self.count_lbl.setObjectName("FooterCountLabel")

        self.reset_filters_btn = QPushButton("Reset All Filters")
        self.reset_filters_btn.setObjectName("ResetLinkBtn")
        self.reset_filters_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_filters_btn.clicked.connect(self.filter_bar.reset_all)
        self.reset_filters_btn.hide()

        footer_row.addWidget(self.count_lbl)
        footer_row.addStretch()
        footer_row.addWidget(self.reset_filters_btn)
        root.addLayout(footer_row)

    def _build_header(self) -> QVBoxLayout:
        header = QVBoxLayout()
        header.setSpacing(2)

        eyebrow = QLabel("TREATMENT LOGS")
        eyebrow.setObjectName("HeaderEyebrow")

        title = QLabel("Water Treatment Activities History")
        title.setObjectName("HeaderTitle")

        subtitle = QLabel("Display, filter, or inspect completed water treatment validation records.")
        subtitle.setObjectName("HeaderSubtitle")

        header.addWidget(eyebrow)
        header.addWidget(title)
        header.addWidget(subtitle)
        return header

    def set_records(self, records: list[dict]) -> None:
        self._records = list(records)
        self._apply_filters()

    def _apply_filters(self) -> None:
        state = self.filter_bar.get_filter_state()
        search = state["search"]
        min_ntu = state["min_ntu"]
        max_ntu = state["max_ntu"]
        selected_date = state["date"]

        has_active_filter = bool(search or min_ntu is not None or max_ntu is not None or selected_date)
        self.reset_filters_btn.setVisible(has_active_filter)


        # prepare the search input before the loop happens
        search = state["search"].strip().lower()
        status_aliases = {
            "valid": "validated",
            "validated": "validated",
            "invalid": "not_validated",
            "not valid": "not_validated",
        }
        search_status = status_aliases.get(search)

        filtered = []
        for item in self._records:
            val = item.get("validation", {})
            trials = val.get("validation_trials", [])
            sample_id = str(item.get("sample_ref_number") or "").lower()
            status = str(val.get("overall_status") or "").lower()

            # Search filter (Sample ID or Status)
            if search:
                if search_status:
                    if status != search_status:
                        continue
                elif search not in sample_id and search not in status:
                    continue

            # Filter by the session's Philippine calendar date.
            if selected_date:
                local_start = convert_to_manila_time(val.get("session_started_at"))
                if local_start is None or local_start.date().isoformat() != selected_date:
                    continue

            # Final Turbidity (NTU) Range filter
            if min_ntu is not None or max_ntu is not None:
                if not trials:
                    continue

                latest_trial = max(trials, key = lambda trial: trial.get("trial_no",0) , default=None)
                final_turb = latest_trial.get("resulting_water_quality", {}).get("turbidity")
                if final_turb is None:
                    continue
                turb_val = float(final_turb)
                if min_ntu is not None and turb_val < min_ntu:
                    continue
                if max_ntu is not None and turb_val > max_ntu:
                    continue

            filtered.append(item)

        self.history_table.populate(filtered)
        self.count_lbl.setText(f"Showing {len(filtered)} of {len(self._records)} entries")

    def _open_detail_modal(self, record: dict) -> None:
        modal = HistoryDetailModal(record, parent=self)
        modal.exec()