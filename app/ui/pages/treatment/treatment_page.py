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
from app.mock_data.treatment_data import validation_result_data # mock data
from app.mock_services.mock_treatment_service import MockTreatmentService, checked_trial # mock treatment service layer
from app.ui.pages.treatment.components.baseline_summary_bar import BaselineSummaryBar
from app.ui.pages.treatment.components.dosage_adjustment_modal import DosageAdjustmentModal
from app.ui.pages.treatment.components.treatment_action_bar import TreatmentActionBar
from app.ui.pages.treatment.components.treatment_stage_view import TreatmentStageView

from app.utils.dashboard_computations import TURBIDITY_LIMIT # threshold checker

from app.utils.datetime_utils import ( # shared date time utilitty
    get_current_utc_timestamp,
    require_analysis_time,
    validate_session_start,
) 

class TreatmentPage(QFrame):
    go_to_analysis_requested = Signal()
    validation_session_saved = Signal(dict)

    def __init__(self, *, records=None):
        super().__init__()
        self.setObjectName("TreatmentPageFrame")
        self._saving = False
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

    def _is_locked(self) -> bool:
        return (
            self._saving
            or self._validation_data is None
            or self._validation_data["validation"]["finished_session_at"] is not None
        )

    def load_validation_data(self, prediction_data: dict, *, procedure=None) -> None:
        """Create an independent Treatment session from a prediction."""
        if self._saving:
            raise ValueError("Please wait for the current session to finish saving.")
        rec = prediction_data.get("recommendation") or {}
        if (
            rec.get("predicted_treatment") != ALUM
            or rec.get("treatment_supported", True) is not True
        ):
            raise ValueError("Only aluminum sulfate can be validated.")
        conc = rec["concentration_configuration"]

        # Prediction normally has no validation key. Accept an unused Part 1 template.
        incoming = prediction_data.get("validation")
        if incoming is None:
            incoming = {}
        if (
            not isinstance(incoming, dict)
            or incoming.get("session_started_at") is not None
            or incoming.get("finished_session_at") is not None
            or incoming.get("validation_trials")
            or incoming.get("overall_status", "in_progress") != "in_progress"
        ):
            raise ValueError("An existing session cannot be loaded as a new prediction.")

        request_id = prediction_data.get("analysis_request_id")
        current = self._validation_data
        if (
            request_id
            and current
            and current.get("analysis_request_id") == request_id
            and current["validation"]["session_started_at"] is not None
        ):
            return

        # Check the new prediction before stopping any existing session timers.
        require_analysis_time(prediction_data.get("analyzed_at"))

        if procedure is None:
            procedure = incoming.get("treatment_procedure_configuration", {})

        self._coag_timer.stop()
        self._extraction_timer.stop()
        self._assess_timer.stop()
        self._validation_data = deepcopy(prediction_data)
        self._validation_data["validation"] = {
            "session_started_at": None,
            "finished_session_at": None,
            "treatment_procedure_configuration": deepcopy(procedure),
            "validation_trials": [],
            "final_validated_dosage": None,
            "overall_status": "in_progress",
        }

        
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
        if self._is_locked():
            return

        validation = self._validation_data["validation"]

        first_start = validation["session_started_at"] is None
        if not first_start and not self._retest_pending:
            return

        if not self.action_bar.is_sample_secured():
            self.action_bar.show_warning(
                "Please secure the 1L raw-water sample in the chamber first."
            )
            return

        if first_start:
            # get the current time stamp to be set as session start
            candidate = get_current_utc_timestamp()

            try:
                # check the chronological time order
                # by comparing it with this function
                validate_session_start(
                    self._validation_data.get("analyzed_at"),
                    candidate,
                )
            except ValueError as exc:
                self.action_bar.show_warning(str(exc))
                return

            validation["session_started_at"] = candidate
        else:
            self._trial_no += 1

        self._retest_pending = False
        self.trial_pill.setText(f"TRIAL {self._trial_no}")
        self.stage_view.set_stage("treating")
        self.action_bar.set_stage("treating")
        self._coag_timer.start(2000)

    def _on_coagulation_complete(self) -> None:
        if self._is_locked():
            return
        self.stage_view.set_stage("coagulation_complete")
        self.action_bar.set_stage("coagulation_complete")

    def _handle_start_assessment(self) -> None:
        if self._is_locked():
            return
        if not self.action_bar.is_sample_secured():
            self.action_bar.show_warning(
                "Please place an empty jar for the transfer of the extracted clarified water."
            )
            return
        # Simulate extraction before taking the treated-water readings.
        self.stage_view.set_stage("extracting")
        self.action_bar.set_stage("extracting")
        self._extraction_timer.start(2000)

    def _on_extraction_complete(self) -> None:
        if self._is_locked():
            return
        self.stage_view.set_stage("analyzing")
        self.action_bar.set_stage("analyzing")
        self._assess_timer.start(1500)  # Simulated treated-water sensor reading

    def _on_assessment_complete(self) -> None:
        if self._is_locked() or self._retest_pending:
            return
        validation = self._validation_data["validation"]
        trials = validation["validation_trials"]
        if len(trials) >= self._trial_no:
            return

        templates = validation_result_data[0]["validation"]["validation_trials"]
        template = templates[min(self._trial_no, len(templates)) - 1]
        if self._trial_no > len(templates):
            self.trial_pill.setText(f"TRIAL {self._trial_no} · REUSED MOCK")

        try:
            trial = checked_trial({
                "trial_no": self._trial_no,
                "is_mock": True,
                "mock_source_trial": template["trial_no"],
                "applied_chemical": self._validation_data["recommendation"]["predicted_treatment"],
                "applied_dosage": self._current_dosage,
                "applied_volume": self._current_volume,
                "resulting_water_quality": template.get("resulting_water_quality"),
            })
        except ValueError as exc:
            self._latest_trial = None
            self._on_coagulation_complete()
            self.action_bar.show_warning(f"{exc} Repeat the assessment.")
            return

        self._latest_trial = trial
        if validation["session_started_at"] is None:
            return  # A mock preview cannot create a session or enable saving.
        trials.append(trial)

        initial_turb = float(self._validation_data["raw_water_quality"]["turbidity"])
        self.stage_view.set_stage("results", trial, initial_turb)
        self.action_bar.set_stage("results")

    def _open_adjust_modal(self) -> None:
        if self._is_locked():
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
        if self._is_locked():
            return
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

    def _confirm_above_target(self, ntu: float) -> bool:
        buttons = QMessageBox.StandardButton
        choice = QMessageBox.warning(
            self,
            "Turbidity above target",
            f"Trial {self._trial_no} measured {ntu} NTU. The target is ≤ {TURBIDITY_LIMIT:g} NTU.\n\n"
            "Finish and save this session as Not Validated? "
            "No dosage will be marked as validated. Choose Cancel to continue testing.",
            buttons.Save | buttons.Cancel,
            buttons.Cancel,
        )
        return choice == buttons.Save

    def _handle_save_results(self) -> None:
        if self._is_locked() or self._retest_pending or self._latest_trial is None:
            return
        validation = self._validation_data["validation"]
        trials = validation["validation_trials"]
        if (
            validation["session_started_at"] is None
            or len(trials) != self._trial_no
            or not trials
            or trials[-1] != self._latest_trial
        ):
            return

        # Guard against a second click even while the confirmation dialog is open.
        self._saving = True
        try:
            last = checked_trial(trials[-1])
            above_target = last["status"] == "failed"
            if above_target and not self._confirm_above_target(
                last["resulting_water_quality"]["turbidity"]
            ):
                self._saving = False
                return

            self.action_bar.set_stage("saving")
            self.treatment_service.save_session(
                self._validation_data, above_target_confirmed=above_target
            )
        except ValueError as exc:
            self._on_save_failed(str(exc))

    def _on_save_failed(self, message: str) -> None:
        self.action_bar.set_stage("results")
        QMessageBox.warning(self, "Session was not saved", message)
        self._saving = False

    def _on_session_saved(self, record: dict) -> None:
        self._validation_data = deepcopy(record)
        self._latest_trial = self._validation_data["validation"]["validation_trials"][-1]
        self._saving = False
        self.action_bar.set_stage("finished")
        self.validation_session_saved.emit(deepcopy(record))