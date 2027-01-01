from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.mock_data.dosage_data import ALUM, RAW_SAMPLE_VOLUME_ML # constants



from app.mock_services.mock_treatment_service import (
    MockTreatmentService,
    checked_trial,
    prepare_treatment_session,
)

from app.ui.pages.treatment.components.baseline_summary_bar import BaselineSummaryBar
from app.ui.pages.treatment.components.dosage_adjustment_modal import DosageAdjustmentModal
from app.ui.pages.treatment.components.treatment_action_bar import TreatmentActionBar
from app.ui.pages.treatment.components.treatment_stage_view import TreatmentStageView

from app.utils.treatment_utils import TURBIDITY_LIMIT, format_turbidity

from app.utils.datetime_utils import ( # shared date time utilitty
    get_current_utc_timestamp,
    validate_session_start,
) 

class TreatmentPage(QFrame):
    go_to_analysis_requested = Signal()
    validation_session_saved = Signal(dict)

    def __init__(self, *, records=None):
        super().__init__()
        self.setObjectName("TreatmentPageFrame")
        self._saving = False
        self._choosing_session = False
        self.treatment_service = MockTreatmentService(records, parent=self)
        self.treatment_service.session_saved.connect(self._on_session_saved)
        self.treatment_service.save_failed.connect(self._on_save_failed)

        self._validation_data: dict | None = None
        self._trial_no = 1
        self._current_dosage = 0.0
        self._current_volume = 0.0
        self._stock_solution_volume_l = 1.0
        self._alum_mass_g = 2.0
        self._latest_trial: dict | None = None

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
            "Execute automated jar-test coagulation and verify post-treatment turbidity "
            f"(≤ {TURBIDITY_LIMIT:.2f} NTU)."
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

    @property
    def _retest_pending(self) -> bool:
        return self.action_bar.current_stage == "retest_idle"

    def _show_stage(self, stage: str, trial: dict | None = None) -> None:
        """Keep the center card and the available actions in sync."""
        if stage not in ("saving", "finished"):
            view_stage = "idle" if stage == "retest_idle" else stage
            initial = float(self._validation_data["raw_water_quality"]["turbidity"]) if trial else 0.0
            self.stage_view.set_stage(view_stage, trial, initial)
        self.action_bar.set_stage(stage)

    def _is_locked(self) -> bool:
        return (
            self._saving
            or self._choosing_session
            or self._validation_data is None
            or self._validation_data["validation"]["finished_session_at"] is not None
        )

    def has_unfinished_session(self) -> bool:
        if self._validation_data is None:
            return False
        val = self._validation_data["validation"]
        return val["finished_session_at"] is None and (
            val["session_started_at"] is not None
            or bool(val["validation_trials"])
            or self._retest_pending
        )

    def load_validation_data(
        self, prediction_data: dict, *, procedure=None, resolve_conflict=None
    ) -> bool:
        """Return True to show Treatment, False to stay on Prediction."""
        if self._saving:
            raise ValueError("Please wait for the current session to finish saving.")
        if self._choosing_session:
            raise ValueError("Finish the current session choice first.")

        candidate = prepare_treatment_session(prediction_data, procedure=procedure)
        request_id = candidate["analysis_request_id"]
        current = self._validation_data
        if current and current.get("analysis_request_id") == request_id:
            if current["sample_ref_number"] != candidate["sample_ref_number"]:
                raise ValueError("The analysis request ID belongs to a different sample.")
            # Preserve the existing stage, trial list, adjusted dose and settings.
            # A saved session stays read-only.
            return True

        self.treatment_service.require_unsaved_sample(candidate)

        if self.has_unfinished_session():
            if self.action_bar.current_stage not in ("coagulation_complete", "results", "retest_idle"):
                raise ValueError("Treatment is running. Wait for the current step to finish.")
            if resolve_conflict is None:
                raise ValueError("An unfinished Treatment session needs an operator decision.")

            self._choosing_session = True
            try:
                choice = resolve_conflict(
                    current["sample_ref_number"],
                    candidate["sample_ref_number"],
                    len(current["validation"]["validation_trials"]),
                )
            finally:
                self._choosing_session = False

            if choice == "resume":
                return True
            if choice != "discard":
                return False

        # Only this path may replace the active page.
        self._install_session(candidate)
        return True

    def _install_session(self, session: dict) -> None:
        rec = session["recommendation"]
        stock = rec["concentration_configuration"]
        self._coag_timer.stop()
        self._extraction_timer.stop()
        self._assess_timer.stop()
        self._validation_data = session
        self._trial_no = 1
        self._latest_trial = None
        self._current_dosage = float(rec["predicted_dosage"])
        self._current_volume = float(rec["volume_to_dispense"])
        self._stock_solution_volume_l = float(stock["stock_solution_volume_l"])
        self._raw_sample_volume_ml = float(session["raw_sample_volume_ml"])
        self._alum_mass_g = float(stock["alum_mass_g"])

        self.sample_pill.setText(session["sample_ref_number"])
        self.trial_pill.setText("TRIAL 1")
        self.summary_bar.set_data(session, self._current_dosage, self._current_volume)
        self._show_stage("idle")
        self.root_stack.setCurrentWidget(self.active_view)

    def _handle_start_coagulation(self) -> None:
        if self._is_locked() or self.action_bar.current_stage not in ("idle", "retest_idle"):
            return
        validation = self._validation_data["validation"]
        if validation["session_started_at"] is not None and not self._retest_pending:
            return
        if not self.action_bar.is_sample_secured():
            self.action_bar.show_warning(
                "Please secure the 1L raw-water sample in the chamber first."
            )
            return

        if validation["session_started_at"] is None:
            candidate = get_current_utc_timestamp()
            try:
                validate_session_start(self._validation_data.get("analyzed_at"), candidate)
            except ValueError as exc:
                self.action_bar.show_warning(str(exc))
                return
            validation["session_started_at"] = candidate

        # An adjustment alone never consumes a trial number.
        self._trial_no = len(validation["validation_trials"]) + 1
        self.trial_pill.setText(f"TRIAL {self._trial_no}")
        self._show_stage("treating")
        self._coag_timer.start(2000)

    def _on_coagulation_complete(self) -> None:
        if self._is_locked() or self.action_bar.current_stage != "treating":
            return
        self._show_stage("coagulation_complete")

    def _assessment_error(self, message: str) -> None:
        self._latest_trial = None
        self._show_stage("coagulation_complete")
        self.action_bar.show_warning(f"{message} Repeat the assessment.")

    def _handle_start_assessment(self) -> None:
        if self._is_locked() or self.action_bar.current_stage != "coagulation_complete":
            return
        if not self.action_bar.is_sample_secured():
            self.action_bar.show_warning("Please secure the empty collection jar first.")
            return

        # Progress only. The application receives no partial readings.
        self._show_stage("extracting")
        self._extraction_timer.start(2000)

    def _on_extraction_complete(self) -> None:
        if self._is_locked() or self.action_bar.current_stage != "extracting":
            return
        self._show_stage("analyzing")
        self._assess_timer.start(1500)

    def _on_assessment_complete(self) -> None:
        if self._is_locked() or self.action_bar.current_stage != "analyzing":
            return
        validation = self._validation_data["validation"]
        trials = validation["validation_trials"]
        if validation["session_started_at"] is None or len(trials) != self._trial_no - 1:
            self._assessment_error("Incomplete trial.")
            return

        try:
            trial = self.treatment_service.complete_assessment(
                self._trial_no,
                chemical=self._validation_data["recommendation"]["predicted_treatment"],
                dosage=self._current_dosage,
                volume=self._current_volume,
            )
        except ValueError as exc:
            self._assessment_error(str(exc))
            return

        if trial["mock_source_trial"] != self._trial_no:
            self.trial_pill.setText(f"TRIAL {self._trial_no} · REUSED MOCK")
        trials.append(trial)
        self._latest_trial = trial
        self._show_stage("results", trial)

    def _open_adjust_modal(self) -> None:
        if self._is_locked() or self.action_bar.current_stage not in ("idle", "results", "retest_idle"):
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
        if self._is_locked() or self.action_bar.current_stage not in ("idle", "results", "retest_idle"):
            return
        
        self._current_dosage = new_dosage
        self._current_volume = new_volume

        # Clear previous trial result
        self._latest_trial = None

        self.trial_pill.setText(f"TRIAL {self._trial_no}")
        self.summary_bar.set_data(self._validation_data, self._current_dosage, self._current_volume)

        # Require confirmation for the new trial.
        self._show_stage("retest_idle")

    def _confirm_above_target(self, ntu: float) -> bool:
        buttons = QMessageBox.StandardButton
        choice = QMessageBox.warning(
            self,
            "Turbidity above target",
            f"Trial {self._trial_no} measured {format_turbidity(ntu, with_unit=True)}. "
            f"The target is ≤ {TURBIDITY_LIMIT:g} NTU.\n\n"
            "Finish and save this session as Not Validated? "
            "No dosage will be marked as validated. Choose Cancel to continue testing.",
            buttons.Save | buttons.Cancel,
            buttons.Cancel,
        )
        return choice == buttons.Save

    def _handle_save_results(self) -> None:
        if self._is_locked() or self.action_bar.current_stage != "results" or self._latest_trial is None:
            return
        validation = self._validation_data["validation"]
        trials = validation["validation_trials"]
        if (
            validation["session_started_at"] is None
            or len(trials) != self._trial_no
            or not trials
            or trials[-1] != self._latest_trial  # Reject a stale result in the active session.
        ):
            return

        # Guard against a second click even while the confirmation dialog is open.
        self._saving = True
        try:
            last = checked_trial(self._latest_trial)
            above_target = last["status"] == "failed"
            if above_target and not self._confirm_above_target(
                last["resulting_water_quality"]["turbidity"]
            ):
                self._saving = False
                return

            self._show_stage("saving")
            self.treatment_service.save_session(
                self._validation_data, above_target_confirmed=above_target
            )
        except ValueError as exc:
            self._on_save_failed(str(exc))

    def _on_save_failed(self, message: str) -> None:
        if not self._saving:
            return
        self._show_stage("results")

        QMessageBox.warning(self, "Session was not saved", message)
        self._saving = False

    def _on_session_saved(self, record: dict) -> None:
        if not self._saving or self.action_bar.current_stage != "saving":
            return
        self._validation_data = deepcopy(record)
        self._latest_trial = self._validation_data["validation"]["validation_trials"][-1]
        self._saving = False
        self._show_stage("finished")
        self.validation_session_saved.emit(deepcopy(record))