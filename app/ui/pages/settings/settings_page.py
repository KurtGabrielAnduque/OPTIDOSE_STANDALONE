"""OptiDose Settings page and active configuration header."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
)

from app.mock_services.mock_settings_service import MockSettingsService
from app.ui.pages.settings.components.lab_config_modal import LabConfigModal
from app.ui.pages.settings.components.lab_settings_display import LabSettingsDisplay

MANILA_TIME = timezone(timedelta(hours=8), "PHT")


def _format_created_at(value: str | None) -> str:
    """Format a timestamp with an explicit UTC offset in Philippine time."""
    if not isinstance(value, str):
        return "Unavailable"

    try:
        stamp = datetime.fromisoformat(value.strip())
        if stamp.tzinfo is None:
            # Avoid guessing the time zone from the PC's local clock.
            return "Unavailable"
        local = stamp.astimezone(MANILA_TIME)
    except (ValueError, OverflowError):
        return "Unavailable"

    hour = local.hour % 12 or 12
    period = "AM" if local.hour < 12 else "PM"
    return f"{local:%b} {local.day}, {local.year} • {hour}:{local.minute:02d} {period}"


class _OperatorLabel(QLabel):
    """Fit a long operator name on one line and keep the full name available."""

    def __init__(self):
        super().__init__()
        self._full_text = ""
        self.setObjectName("OperatorNameLabel")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_operator(self, name: str) -> None:
        self._full_text = f"Operator: {name}"
        self.setAccessibleName(self._full_text)
        self._fit_text()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_text()

    def _fit_text(self) -> None:
        shown = self.fontMetrics().elidedText(
            self._full_text, Qt.TextElideMode.ElideRight, self.contentsRect().width()
        )
        self.setText(shown)
        self.setToolTip(self._full_text if shown != self._full_text else "")


class SettingsPage(QFrame):
    settings_submitted = Signal(dict)

    def __init__(self, active_settings: dict | None = None):
        super().__init__()
        self.setObjectName("SettingsFrame")
        self._modal: LabConfigModal | None = None
        self.display_widget: LabSettingsDisplay | None = None
        self.settings_service = MockSettingsService(active_settings, parent=self)
        self._active_settings = self.settings_service.get_active_configuration()

        # Connect once per page, even when the operator opens multiple dialogs.
        self.settings_submitted.connect(self.settings_service.create_configuration)
        self.settings_service.configuration_saved.connect(self._on_configuration_saved)
        self.settings_service.save_failed.connect(self._on_save_failed)

        self._load_style()
        self._setup_ui()
        self._refresh_view()

    def _load_style(self) -> None:
        qss_path = Path(__file__).parent / "styles" / "settings_page_style.qss"
        if qss_path.exists():
            self.setStyleSheet(qss_path.read_text(encoding="utf-8"))

    def _setup_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 10)
        root_layout.setSpacing(0)
        root_layout.addWidget(self._build_header())

        self.scroll_area = QScrollArea()
        self.scroll_area.setObjectName("SettingsScroll")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.empty_state_widget = self._build_empty_state()

        root_layout.addWidget(self.scroll_area, 1)
        root_layout.addWidget(self.empty_state_widget, 1)

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("MainLabelFrame")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(14)

        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        title = QLabel("Lab Settings")
        title.setObjectName("PageTitle")
        self.active_badge = QLabel("Active")
        self.active_badge.setObjectName("ActiveBadge")
        self.active_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.active_badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        title_row.addWidget(title)
        title_row.addWidget(self.active_badge)
        title_row.addStretch()

        self.operator_lbl = _OperatorLabel()
        self.date_lbl = QLabel()
        self.date_lbl.setObjectName("DateCreatedLabel")

        details = QVBoxLayout()
        details.setSpacing(3)
        details.addLayout(title_row)
        details.addWidget(self.operator_lbl)
        details.addWidget(self.date_lbl)

        self.create_btn = QPushButton("+ New Configuration")
        self.create_btn.setObjectName("PrimaryActionBtn")
        self.create_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.create_btn.setFixedHeight(36)
        self.create_btn.clicked.connect(self._open_create_modal)

        layout.addLayout(details, 1)
        layout.addWidget(self.create_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        return header

    def _build_empty_state(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("EmptyStateFrame")
        layout = QVBoxLayout(frame)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(10)

        heading = QLabel("No Active Configuration Found")
        heading.setObjectName("EmptyHeading")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)

        desc = QLabel(
            "There are currently no active lab configurations in the system.\n"
            "You must create one first before proceeding."
        )
        desc.setObjectName("EmptyDesc")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)

        btn = QPushButton("+ Create Configuration")
        btn.setObjectName("PrimaryActionBtn")
        btn.setFixedHeight(40)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self._open_create_modal)

        layout.addWidget(heading)
        layout.addWidget(desc)
        layout.addSpacing(8)
        layout.addWidget(btn, alignment=Qt.AlignmentFlag.AlignCenter)
        return frame

    def _refresh_view(self) -> None:
        cfg = self._active_settings
        has_config = cfg is not None and cfg.get("is_active") is True
        for widget in (self.active_badge, self.operator_lbl, self.date_lbl, self.create_btn):
            widget.setVisible(has_config)

        self.empty_state_widget.setVisible(not has_config)
        if not has_config:
            self.scroll_area.hide()
            return

        self.operator_lbl.set_operator(cfg["name"])
        created = _format_created_at(cfg.get("created_at"))
        self.date_lbl.setText(f"Created: {created}")
        self.date_lbl.setToolTip("Philippine time (UTC+8)" if created != "Unavailable" else "")

        # The display constructor already renders the first configuration.
        if self.display_widget is None:
            self.display_widget = LabSettingsDisplay(cfg)
            self.scroll_area.setWidget(self.display_widget)
        else:
            self.display_widget.render_settings(cfg)
        self.scroll_area.show()

    def _open_create_modal(self) -> None:
        if self._modal is not None:
            self._modal.raise_()
            return
        self._modal = LabConfigModal(self)
        self._modal.configuration_submitted.connect(self.settings_submitted.emit)
        self._modal.finished.connect(self._on_modal_finished)
        self._modal.open()

    def _on_modal_finished(self, _result: int) -> None:
        if self._modal is not None:
            self._modal.deleteLater()
            self._modal = None

    def _on_configuration_saved(self, saved: dict) -> None:
        self._active_settings = saved
        self._refresh_view()
        self.scroll_area.verticalScrollBar().setValue(0)
        self.scroll_area.horizontalScrollBar().setValue(0)
        if self._modal is not None:
            self._modal.on_save_success()

    def _on_save_failed(self, message: str) -> None:
        if self._modal is not None:
            self._modal.on_save_failed(message)
