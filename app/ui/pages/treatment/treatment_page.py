from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.mock_data.dosage_data import ALUM, RAW_SAMPLE_VOLUME_ML
from app.mock_data.treatment_data import validation_result_data
from app.ui.pages.treatment.components.baseline_summary_bar import BaselineSummaryBar
from app.ui.pages.treatment.components.dosage_adjustment_modal import DosageAdjustmentModal
from app.ui.pages.treatment.components.treatment_action_bar import TreatmentActionBar
from app.ui.pages.treatment.components.treatment_stage_view import TreatmentStageView


class TreatmentPage(QFrame):
    go_to_analysis_requested = Signal()
    validation_session_saved = Signal(dict)

    def __init__(self):
        super().__init__()
        self.setObjectName("TreatmentPageFrame")

        self._validation_data: dict | None = None
        self._trial_no = 1
        self._current_dosage = 0.0
        self._current_volume = 0.0
        self._stock_solution_volume_l = 1.0
        self._alum_mass_g = 2.0
        self._latest_trial: dict | None = None
        self._retest_pending = False

        # simulation timer ============================================
        self._coag_timer = QTimer(self)
        self._coag_timer.setSingleShot(True)
        self._coag_timer.timeout.connect(self._on_coagulation_complete)

        # extraction time
        self._extraction_timer = QTimer(self)
        self._extraction_timer.setSingleShot(True)
        self._extraction_timer.timeout.connect(self._on_extraction_complete)

        self._assess_timer = QTimer(self)
        self._assess_timer.setSingleShot(True)
        self._assess_timer.timeout.connect(self._on_assessment_complete)

        # ==============================================================

        self._load_style()
        self._setup_ui()

    def _load_style(self) -> None:
        qss_path = Path(__file__).parent / "styles" / "treatment_page_style.qss"
        if qss_path.exists():
            self.setStyleSheet(qss_path.read_text(encoding="utf-8"))

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(10)

        self.root_stack = QStackedWidget()
        self.empty_view = self._build_empty_state()
        self.active_view = self._build_active_workspace()

        self.root_stack.addWidget(self.empty_view)
        self.root_stack.addWidget(self.active_view)
        root.addWidget(self.root_stack)

        self.root_stack.setCurrentWidget(self.empty_view)

    # if the operator havent started the raw quality analysis or prediction
    # we must show that they must perform that task first before proceeding here
    def _build_empty_state(self) -> QFrame:
        frame = QFrame()
        layout = QVBoxLayout(frame)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(8)

        eyebrow = QLabel("DOSAGE VALIDATION")
        eyebrow.setObjectName("HeaderEyebrow")
        eyebrow.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("No Completed Raw-Water Analysis")
        title.setObjectName("EmptyTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        desc = QLabel(
            "Complete a raw-water quality analysis and ML dosage prediction first\n"
            "before running coagulation validation trials."
        )
        desc.setObjectName("EmptyDesc")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)

        go_btn = QPushButton("Go to Dosage Prediction")
        go_btn.setObjectName("PrimaryBlackBtn")
        go_btn.setFixedSize(200, 40)
        go_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        go_btn.clicked.connect(self.go_to_analysis_requested.emit)

        layout.addWidget(eyebrow)
        layout.addWidget(title)
        layout.addWidget(desc)
        layout.addSpacing(8)
        layout.addWidget(go_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        return frame

    def _build_active_workspace(self) -> QWidget:
        workspace = QWidget()
        layout = QVBoxLayout(workspace)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        #  Header Row
        header_row = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)

        eyebrow = QLabel("TREATMENT ASSESSMENT")
        eyebrow.setObjectName("HeaderEyebrow")

        title = QLabel("Coagulation Treatment & Dosage Validation")
        title.setObjectName("HeaderTitle")

        subtitle = QLabel(
            "Execute automated jar-test coagulation and verify post-treatment turbidity (≤ 5.00 NTU)."
        )
        subtitle.setObjectName("HeaderSubtitle")

        title_col.addWidget(eyebrow)
        title_col.addWidget(title)
        title_col.addWidget(subtitle)

        # Right Sample & Trial Pills
        pills_row = QHBoxLayout()
        pills_row.setSpacing(8)
        self.sample_pill = QLabel("SMPL-0001")
        self.sample_pill.setObjectName("SampleRefPill")

        self.trial_pill = QLabel("TRIAL 1")
        self.trial_pill.setObjectName("TrialNumberPill")

        pills_row.addWidget(self.sample_pill)
        pills_row.addWidget(self.trial_pill)

        header_row.addLayout(title_col)
        header_row.addStretch()
        header_row.addLayout(pills_row)
        layout.addLayout(header_row)

        top_div = QFrame()
        top_div.setObjectName("HairlineDivider")
        top_div.setFixedHeight(1)
        layout.addWidget(top_div)

        main_content_scroll = QScrollArea()
        main_content_scroll.setObjectName("ScrollableContent")

        # make the scrollable area automatically resize it children objects and remove any styles
        main_content_scroll.setWidgetResizable(True)
        main_content_scroll.setFrameShape(QFrame.Shape.NoFrame)

        # create a vertical kind of scroll bar
        main_content_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        # create a main Widget
        scroll_content = QWidget()
        scroll_content.setObjectName("TreatmentScrollableContent")

        # set the layout
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        scroll_layout.setSpacing(10)

        # let the layout itself determine its minimum size
        scroll_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        # =========================================
        # get the raw water summary component
        self.summary_bar = BaselineSummaryBar()

        # flex 1
        self.summary_bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        scroll_layout.addWidget(self.summary_bar)  # add the widget to the layout

        # =============================================
        # Center Stage WorkSpace Components
        self.stage_view = TreatmentStageView()

        # flex
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        scroll_layout.addWidget(self.stage_view)

        # add the treatment stage view and summary bar parent widget to the main scroll bar
        main_content_scroll.setWidget(scroll_content)

        # add the scrollable are to the layout

        layout.addWidget(main_content_scroll, stretch=1)

        # Bottom Action Bar
        bot_div = QFrame()
        bot_div.setObjectName("HairlineDivider")
        bot_div.setFixedHeight(1)
        layout.addWidget(bot_div)

        self.action_bar = TreatmentActionBar()
        layout.addWidget(self.action_bar)

        # Wire Signals
        self.action_bar.start_coagulation_clicked.connect(self._handle_start_coagulation)
        self.action_bar.start_assessment_clicked.connect(self._handle_start_assessment)
        self.action_bar.adjust_dosage_clicked.connect(self._open_adjust_modal)
        self.action_bar.save_results_clicked.connect(self._handle_save_results)

        return workspace

    def load_validation_data(self, prediction_data: dict) -> None:
        """Called by MainWindow when transitioning from DosageRecommendationPage."""
        rec = prediction_data.get("recommendation") or {}
        if (
            rec.get("predicted_treatment") != ALUM
            or rec.get("treatment_supported", True) is not True
        ):
            raise ValueError("Only aluminum sulfate can be validated.")
        conc = rec["concentration_configuration"]

        self._coag_timer.stop()
        self._extraction_timer.stop()
        self._assess_timer.stop()
        self._validation_data = prediction_data
        self._retest_pending = False
        self._trial_no = 1
        self._latest_trial = None
        self._current_dosage = float(rec["predicted_dosage"])
        self._current_volume = float(rec["volume_to_dispense"])
        self._stock_solution_volume_l = float(conc["stock_solution_volume_l"])
        self._raw_sample_volume_ml = float(
            prediction_data.get("raw_sample_volume_ml", RAW_SAMPLE_VOLUME_ML)
        )
        self._alum_mass_g = float(conc["alum_mass_g"])

        self.sample_pill.setText(prediction_data.get("sample_ref_number"))
        self.trial_pill.setText(f"TRIAL {self._trial_no}")
        self.summary_bar.set_data(self._validation_data, self._current_dosage, self._current_volume)

        self.stage_view.set_stage("idle")
        self.action_bar.set_stage("idle")
        self.root_stack.setCurrentWidget(self.active_view)

    def _handle_start_coagulation(self) -> None:
        if not self.action_bar.is_sample_secured():
            self.action_bar.show_warning(
                "Please secure the 1L raw-water sample in the chamber first."
            )
            return

        # Increment only when the next trial is actually starting
        if self._retest_pending:
            self._trial_no += 1
            self._retest_pending = False

        self.trial_pill.setText(f"TRIAL {self._trial_no}")

        self.stage_view.set_stage("treating")
        self.action_bar.set_stage("treating")
        self._coag_timer.start(2000)  # Simulated coagulation duration for UI preview

    def _on_coagulation_complete(self) -> None:
        self.stage_view.set_stage("coagulation_complete")
        self.action_bar.set_stage("coagulation_complete")

    def _handle_start_assessment(self) -> None:
        if not self.action_bar.is_sample_secured():
            self.action_bar.show_warning(
                "Please place an empty jar for the transfer of the extracted clarified water."
            )
            return
        # commands the esp32 to start the extraction process
        # extraction phase
        self.stage_view.set_stage("extracting")
        self.action_bar.set_stage("extracting")
        self._extraction_timer.start(2000)

    def _on_extraction_complete(self) -> None:
        # assessment phase
        # after the extraction process it will send a status of analyzing just notify the user that extraction is complete
        # but it will continue it self to the assessment
        self.stage_view.set_stage("analyzing")
        self.action_bar.set_stage("analyzing")
        self._assess_timer.start(1500)  # Simulated treated-water sensor reading

    def _on_assessment_complete(self) -> None:
        # The UI mock has two outcomes. Additional retests reuse the last example.
        trials = validation_result_data[0]["validation"]["validation_trials"]
        mock_idx = min(self._trial_no, len(trials)) - 1
        template = trials[mock_idx]
        if self._trial_no > len(trials):
            self.trial_pill.setText(f"TRIAL {self._trial_no} · REUSED MOCK")

        self._latest_trial = {
            **template,
            "is_mock": True,
            "mock_source_trial": template["trial_no"],
            "trial_no": self._trial_no,
            "applied_dosage": self._current_dosage,
            "applied_volume": self._current_volume,
        }

        # send the result of the system along with signal
        initial_turb = float(
            self._validation_data.get("raw_water_quality", {}).get("turbidity", 0.0)
        )
        self.stage_view.set_stage("results", self._latest_trial, initial_turb)
        self.action_bar.set_stage("results")

    def _open_adjust_modal(self) -> None:
        if not self._validation_data:
            return
        pred = float(self._validation_data.get("recommendation", {}).get("predicted_dosage", 0.0))

        # if the modal is opened send the following parameters for real time computation during adjustment
        modal = DosageAdjustmentModal(
            predicted_dosage=pred,
            current_dosage=self._current_dosage,
            raw_sample_volume_ml=self._raw_sample_volume_ml,
            stock_solution_volume_l=self._stock_solution_volume_l,
            alum_mass_g=self._alum_mass_g,
            parent=self,
        )

        modal.dosage_adjusted.connect(self._on_dosage_adjusted)
        modal.exec()
        modal.deleteLater()

    def _on_dosage_adjusted(self, new_dosage: float, new_volume: float) -> None:
        self._retest_pending = True
        self._current_dosage = new_dosage
        self._current_volume = new_volume

        # Clear previous trial result
        self._latest_trial = None

        self.trial_pill.setText(f"TRIAL {self._trial_no}")
        self.summary_bar.set_data(self._validation_data, self._current_dosage, self._current_volume)

        # Require confirmation for the new trial.
        self.stage_view.set_stage("idle")
        self.action_bar.set_stage("retest_idle")

    # Future UPDATE:
    # Prevent premature finalization display
    # when the operator clicks Accept & Save Validated Results. (WRONG IN ORDER)
    """
    Scenario that could fail the systemscenario:
        1. Operator clicks Accept & Save.
        2. UI displays "Validation Session Finalized & Saved".
        3. Database encounters an error.
        4. Nothing was actually saved.
    """

    def _handle_save_results(self) -> None:
        if self._validation_data and self._latest_trial:
            self.action_bar.set_stage("validated")
            self.validation_session_saved.emit(
                {
                    "sample": self._validation_data,
                    "final_trial": self._latest_trial,
                }
            )
