from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
)

from app.mock_data.history_data import history_dashboard_data
from app.ui.pages.dashboard.components.model_performance_view import ModelPerformanceView
from app.ui.pages.dashboard.components.operations_view import OperationsView
from app.ui.pages.dashboard.components.weekly_summary_view import WeeklySessionSummaryView
from app.utils.dashboard_computations import calculate_dashboard_metrics


class DashBoardPage(QFrame):
    def __init__(self, data: list[dict] | None = None):
        super().__init__()
        self.setObjectName("DashboardFrame")
        self._data: list[dict] = list(data) if data is not None else list(history_dashboard_data)
        self._selected_week: str | None = None

        self._load_style()
        self._setup_ui()
        self.refresh_dashboard()

    def _load_style(self) -> None:
        qss_path = Path(__file__).parent / "styles" / "dashboard_page_style.qss"
        if qss_path.exists():
            self.setStyleSheet(qss_path.read_text(encoding="utf-8"))

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(10)

        # 1. Header + Segmented View Switcher
        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        header_col = QVBoxLayout()
        header_col.setSpacing(2)
        eyebrow = QLabel("ANALYTICS OVERVIEW")
        eyebrow.setObjectName("HeaderEyebrow")
        title = QLabel("Dashboard & Analytics")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("Treatment performance, ML model reliability, and weekly validation activity.")
        subtitle.setObjectName("HeaderSubtitle")
        header_col.addWidget(eyebrow)
        header_col.addWidget(title)
        header_col.addWidget(subtitle)
        top_row.addLayout(header_col)
        top_row.addStretch()

        # Segmented Sub-Navigation Pill
        seg_bar = QFrame()
        seg_bar.setObjectName("SegmentedTabBar")
        seg_layout = QHBoxLayout(seg_bar)
        seg_layout.setContentsMargins(3, 3, 3, 3)
        seg_layout.setSpacing(3)

        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)

        tab_labels = ["Operations & Quality", "Model Performance", "Weekly Summary"]
        for idx, label in enumerate(tab_labels):
            btn = QPushButton(label)
            btn.setObjectName("SegmentTabBtn")
            btn.setCheckable(True)
            btn.setFixedHeight(30)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if idx == 0:
                btn.setChecked(True)
            self.tab_group.addButton(btn, idx)
            seg_layout.addWidget(btn)

        self.tab_group.idClicked.connect(self._on_tab_changed)
        top_row.addWidget(seg_bar, alignment=Qt.AlignmentFlag.AlignBottom)
        root.addLayout(top_row)

        divider = QFrame()
        divider.setObjectName("HairlineDivider")
        divider.setFixedHeight(1)
        root.addWidget(divider)

        # 2. Stacked Views
        self.stack = QStackedWidget()
        self.operations_view = OperationsView()
        self.model_view = ModelPerformanceView()
        self.weekly_view = WeeklySessionSummaryView()
        self.weekly_view.week_changed.connect(self._on_week_changed)

        self.stack.addWidget(self.operations_view)
        self.stack.addWidget(self.model_view)
        self.stack.addWidget(self.weekly_view)

        root.addWidget(self.stack, stretch=1)

    def _on_tab_changed(self, index: int) -> None:
        self.stack.setCurrentIndex(index)

    def _on_week_changed(self, week_key: str) -> None:
        self._selected_week = week_key
        self.refresh_dashboard()

    def set_data(self, data: list[dict]) -> None:
        self._data = list(data)
        self.refresh_dashboard()

    def refresh_dashboard(self) -> None:
        metrics = calculate_dashboard_metrics(self._data, self._selected_week)
        self._selected_week = metrics["weekly"]["selectedWeek"]
        self.operations_view.update_metrics(metrics["operations"])
        self.model_view.update_metrics(metrics["model"])
        self.weekly_view.update_summary(metrics["weekly"])