from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout

from app.mock_data.dosage_data import ALTERNATIVE, ALUM, MAIN
from app.mock_services.mock_prediction_service import MockPredictionService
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
    analysis_requested = Signal()
    advanced_prediction_requested = Signal(dict)
    validation_requested = Signal(dict, str)
    cancellation_requested = Signal()
    validate_dosage_requested = Signal(dict)

    def __init__(self, *, prediction_service=None, get_settings=None):
        super().__init__()
        self.setObjectName("DosagePageFrame")
        # MainWindow supplies one shared service. A standalone card preview can use its own.
        self.prediction_service = prediction_service or MockPredictionService(
            get_settings or (lambda: settings_payload), parent=self
        )
        self._visible_role = MAIN
        self._current_data: dict | None = None
        self._load_style()
        self._setup_ui()

        service = self.prediction_service
        self.analysis_requested.connect(service.start_water_analysis)
        self.advanced_prediction_requested.connect(service.run_advanced_prediction)
        self.validation_requested.connect(service.prepare_validation)
        self.cancellation_requested.connect(service.cancel_prediction)
        service.prediction_started.connect(self._on_prediction_started)
        service.prediction_completed.connect(self.show_prediction)
        service.prediction_failed.connect(self._on_prediction_failed)
        service.prediction_cancelled.connect(self._show_idle)
        service.validation_prepared.connect(self.validate_dosage_requested.emit)
        service.validation_failed.connect(self.show_notice)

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
        self.action_bar.analyzing_btn.setText("Analyzing sample…")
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

    def _handle_start_analysis(self) -> None:
        if self.prediction_service.is_busy:
            return
        if not self.action_bar.is_sample_secured():
            self.action_bar.show_sample_warning()
            return
        self.analysis_requested.emit()

    def _on_prediction_started(self) -> None:
        self._current_data = None
        self.show_notice()
        self.parameter_table.set_state("analyzing")
        self.prediction_panel.set_prediction(None)
        self.prediction_panel.advance_model.setEnabled(False)
        self.action_bar.set_state("analyzing")

    def _on_prediction_failed(self, message: str) -> None:
        self._show_idle()
        self.show_notice(message)

    def show_prediction(self, data: dict) -> None:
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
        if self._current_data and not self.prediction_service.is_busy:
            self.validation_requested.emit(self._current_data, self._visible_role)

    def _reset(self) -> None:
        if self.prediction_service.is_busy:
            self.cancellation_requested.emit()
        else:
            self._show_idle()

    def _show_idle(self) -> None:
        self._current_data = None
        self._visible_role = MAIN
        self.show_notice()
        self.parameter_table.set_state("idle")
        self.prediction_panel.set_prediction(None)
        self.prediction_panel.advance_model.setEnabled(True)
        self.action_bar.set_state("idle")

    def _open_advance_model_modal(self) -> None:
        if self.prediction_service.is_busy:
            return
        if not self.prediction_service.has_active_settings():
            self.show_notice("Create an active configuration in Settings first.")
            return
        current_raw = (self._current_data or {}).get("raw_water_quality", {})
        modal = AdvanceModelModal(current_params=current_raw, parent=self)
        modal.parameters_submitted.connect(self._handle_advance_model_submit)
        modal.exec()
        modal.deleteLater()

    def _handle_advance_model_submit(self, manual_params: dict) -> None:
        if not self.prediction_service.is_busy:
            self.advanced_prediction_requested.emit(manual_params)
