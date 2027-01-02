from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QBoxLayout,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.mock_data.history_data import history_dashboard_data
from app.ui.pages.dashboard.components.model_performance_view import (
    ModelPerformanceView,
)
from app.ui.pages.dashboard.components.operations_view import OperationsView
from app.ui.pages.dashboard.components.weekly_summary_view import (
    WeeklySessionSummaryView,
)
from app.utils.dashboard_computations import calculate_dashboard_metrics
from app.utils.history_utils import dict_rows


class DashBoardPage(QFrame):
    def __init__(self, data: list[dict] | None = None):
        super().__init__()
        self.setObjectName("DashboardFrame")
        self._data = dict_rows(history_dashboard_data if data is None else data)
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
        # Let the header reflow before Qt applies the full tab labels as a minimum width.
        header = QWidget()
        header.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._wide_minimum = None
        top_row = self._top_row = QHBoxLayout(header)
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(12)

        header_col = QVBoxLayout()
        header_col.setSpacing(2)
        eyebrow = QLabel("ANALYTICS OVERVIEW")
        eyebrow.setObjectName("HeaderEyebrow")
        title = QLabel("Dashboard & Analytics")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("Treatment results and selected dose predictions")
        subtitle.setWordWrap(True)
        subtitle.setObjectName("HeaderSubtitle")
        header_col.addWidget(eyebrow)
        header_col.addWidget(title)
        header_col.addWidget(subtitle)
        top_row.addLayout(header_col)
        top_row.setStretch(0, 1)

        # Segmented Sub-Navigation Pill
        seg_bar = QFrame()
        seg_bar.setObjectName("SegmentedTabBar")
        seg_layout = QHBoxLayout(seg_bar)
        seg_layout.setContentsMargins(3, 3, 3, 3)
        seg_layout.setSpacing(3)

        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)

        tab_labels = ["Operations && Quality", "Model Performance", "Weekly Summary"]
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
        root.addWidget(header)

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

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._wide_minimum is None:
            self._wide_minimum = max(730, self._top_row.minimumSize().width() + 52)
        compact = self.width() < self._wide_minimum
        self._top_row.setDirection(
            QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
        )
        self._top_row.setSpacing(5 if compact else 12)
        labels = (
            ("Operations", "Model", "Weekly") if compact
            else ("Operations && Quality", "Model Performance", "Weekly Summary")
        )
        for index, label in enumerate(labels):
            self.tab_group.button(index).setText(label)

    def _on_tab_changed(self, index: int) -> None:
        self.stack.setCurrentIndex(index)

    def _on_week_changed(self, week_key: str) -> None:
        # Only the operator can pin a week. An empty key resumes automatic selection.
        self._selected_week = week_key or None
        metrics = calculate_dashboard_metrics(self._data, self._selected_week)
        self.weekly_view.update_summary(metrics["weekly"])

    def set_data(self, data: list[dict]) -> None:
        self._data = dict_rows(data)
        self.refresh_dashboard()

    def refresh_dashboard(self) -> None:
        metrics = calculate_dashboard_metrics(self._data, self._selected_week)
        self.operations_view.update_metrics(metrics["operations"])
        self.model_view.update_metrics(metrics["model"])
        self.weekly_view.update_summary(metrics["weekly"])