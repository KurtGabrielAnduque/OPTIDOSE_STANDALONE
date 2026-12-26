from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout

from app.mock_data.dosage_data import (
    ALTERNATIVE,
    ALUM,
    MAIN,
    build_mock_prediction,
    build_validation_payload,
)
from app.mock_data.settings_payload import settings_payload
from app.ui.pages.dosage_recommendation.components.advance_model_modal import (
    AdvanceModelModal,
)
from app.ui.pages.dosage_recommendation.components.bottom_action_bar import (
    BottomActionBar,
)
from app.ui.pages.dosage_recommendation.components.model_prediction_result import (
    ModelPredictionResult,
)
from app.ui.pages.dosage_recommendation.components.parameter_table import ParameterTable


class DosageRecommendationPage(QFrame):
    validate_dosage_requested = Signal(dict)

    def __init__(self, *, get_settings=None):
        super().__init__()
        self.setObjectName("DosagePageFrame")
        self._get_settings = get_settings or (lambda: settings_payload)
        self._pending_settings: dict | None = None
        self._visible_role = MAIN
        self._current_data: dict | None = None
        self._analysis_timer = QTimer(self)
        self._analysis_timer.setSingleShot(True)
        self._analysis_timer.timeout.connect(self._on_analysis_complete)

        self._load_style()
        self._setup_ui()

    def _load_style(self) -> None:
        qss_path = Path(__file__).parent / "styles" / "dosage_recommendation_style.qss"
        if qss_path.exists():
            self.setStyleSheet(qss_path.read_text(encoding="utf-8"))

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)

        # 1. Top Header
        root.addLayout(self._build_header())

        top_divider = QFrame()
        top_divider.setObjectName("HairlineDivider")
        top_divider.setFixedHeight(1)
        root.addWidget(top_divider)

        # 2. Main Split Body (Left Telemetry Grid + Right Black Dosage Monolith)
        body_row = QHBoxLayout()
        body_row.setSpacing(14)

        self.parameter_table = ParameterTable()
        self.prediction_panel = ModelPredictionResult()

        # Allow the components to expand vertically
        self.parameter_table.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        self.prediction_panel.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

        body_row.addWidget(self.parameter_table, stretch=1)
        body_row.addWidget(self.prediction_panel, stretch=0)
        # Give the body all remaining vertical space
        root.addLayout(body_row, stretch=1)

        # 3. Bottom Divider + Action Bar
        bottom_divider = QFrame()
        bottom_divider.setObjectName("HairlineDivider")
        bottom_divider.setFixedHeight(1)
        root.addWidget(bottom_divider)

        self.action_bar = BottomActionBar()
        self.action_bar.chamber_lbl.setWordWrap(True)
        self.action_bar.analyzing_btn.setText("Simulating water analysis and prediction…")
        root.addWidget(self.action_bar)

        # Connect Signals
        self.action_bar.start_clicked.connect(self._handle_start_analysis)
        self.action_bar.reset_clicked.connect(self._reset)
        self.action_bar.validate_clicked.connect(self._handle_validate)
        self.prediction_panel.advance_model_requested.connect(self._open_advance_model_modal)
        self.prediction_panel.alternative_requested.connect(self._toggle_prediction)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.parameter_table.set_compact(event.size().width() < 720)

    def _build_header(self) -> QVBoxLayout:
        header = QVBoxLayout()
        header.setSpacing(2)

        eyebrow = QLabel("WATER ANALYSIS   /   SIMULATION")
        eyebrow.setObjectName("HeaderEyebrow")

        title = QLabel("Water Analysis & Dosage Prediction")
        title.setObjectName("HeaderTitle")

        subtitle = QLabel(
            "Compare simulated predictions. Only aluminum sulfate is available for validation."
        )
        subtitle.setObjectName("HeaderSubtitle")

        self.note = QLabel()
        self.note.setObjectName("HeaderNote")
        self.show_notice()

        header.addWidget(eyebrow)
        header.addWidget(title)
        header.addSpacing(2)
        header.addWidget(subtitle)
        header.addWidget(self.note)
        return header

    def show_notice(self, message: str = "") -> None:
        self.note.setText(
            message or "Secure a 1 L raw-water sample before starting water analysis."
        )
        self.note.setProperty("error", bool(message))
        self.note.style().unpolish(self.note)
        self.note.style().polish(self.note)

    def _active_settings(self) -> dict | None:
        settings = self._get_settings()
        if not settings or settings.get("is_active") is not True:
            self.show_notice("Create an active configuration in Settings first.")
            return None
        self.show_notice()
        return deepcopy(settings)

    def _handle_start_analysis(self) -> None:
        if self._pending_settings is not None:
            return
        settings = self._active_settings()
        if not settings:
            return
        if not self.action_bar.is_sample_secured():
            self.action_bar.show_sample_warning()
            return

        self._pending_settings = settings
        self._current_data = None
        self.parameter_table.set_state("analyzing")
        self.prediction_panel.set_prediction(None)
        self.prediction_panel.advance_model.setEnabled(False)
        self.action_bar.set_state("analyzing")
        self._analysis_timer.start(2000)

    def _on_analysis_complete(self) -> None:
        if self._pending_settings is not None:
            self._run_mock(self._pending_settings)

    def _run_mock(self, settings: dict, manual_params: dict | None = None) -> None:
        try:
            result = build_mock_prediction(settings, manual_params)
        except (KeyError, TypeError, ValueError, OverflowError):
            self._reset()
            self.show_notice("Check the active stock settings and water readings, then try again.")
            return
        self.show_prediction(result)

    def show_prediction(self, data: dict) -> None:
        self._analysis_timer.stop()
        self._pending_settings = None
        self._current_data = deepcopy(data)
        self._visible_role = MAIN
        self.show_notice()
        self.parameter_table.set_state("complete", self._current_data)
        self.action_bar.set_state("complete")
        self.prediction_panel.advance_model.setEnabled(True)
        self._render_candidate()

    def _toggle_prediction(self) -> None:
        if self._current_data:
            self._visible_role = ALTERNATIVE if self._visible_role == MAIN else MAIN
            self._render_candidate()

    def _render_candidate(self) -> None:
        # Viewing an alternative never changes the stored recommendation.
        self.prediction_panel.set_prediction(self._current_data, self._visible_role)
        item = self._current_data[self._visible_role]
        allowed = item["predicted_treatment"] == ALUM and item["treatment_supported"] is True
        button = self.action_bar.validate_btn
        button.setEnabled(allowed)
        if not allowed:
            button.setText("Prediction only")
        elif self._visible_role == ALTERNATIVE:
            button.setText("Validate Alternative Dosage")
        else:
            button.setText("Validate Predicted Dosage")

    def _handle_validate(self) -> None:
        if not self._current_data:
            return
        try:
            payload = build_validation_payload(self._current_data, self._visible_role)
        except ValueError as exc:
            self.show_notice(str(exc))
            return
        settings = self._active_settings()
        if not settings:
            return
        if payload["settings_id"] != settings["id"]:
            self.show_notice("Settings changed. Run a new prediction before validation.")
            return
        self.validate_dosage_requested.emit(payload)

    def _reset(self) -> None:
        self._analysis_timer.stop()
        self._pending_settings = None
        self._current_data = None
        self._visible_role = MAIN
        self.show_notice()
        self.parameter_table.set_state("idle")
        self.prediction_panel.set_prediction(None)
        self.prediction_panel.advance_model.setEnabled(True)
        self.action_bar.set_state("idle")

    def _open_advance_model_modal(self) -> None:
        if self._pending_settings is not None or not self._active_settings():
            return
        current_raw = (self._current_data or {}).get("raw_water_quality", {})
        modal = AdvanceModelModal(current_params=current_raw, parent=self)
        modal.parameters_submitted.connect(self._handle_advance_model_submit)
        modal.exec()
        modal.deleteLater()

    def _handle_advance_model_submit(self, manual_params: dict) -> None:
        if self._pending_settings is not None:
            return
        settings = self._active_settings()
        if settings:
            self._run_mock(settings, manual_params)
