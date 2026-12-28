from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

POST_PARAMS = [
    ("pH", "ph", "—"),
    ("Conductivity", "conductivity", "µS/cm"),
    ("Temperature", "temperature", "°C"),
    ("Alkalinity", "alkalinity", "mg/L"),
]


class TreatmentStageView(QStackedWidget):
    """Center workspace switching cleanly across all treatment and assessment stages."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TreatmentStageStack")
        self._post_tiles: dict[str, QLabel] = {}

        # idle state
        self._page_idle = self._build_status_card(
            eyebrow="STAGE 1 · READY FOR JAR TEST",
            title="Awaiting Coagulation Sequence",
            desc=(
                "Confirm that the 1L raw-water sample is secured in the treatment chamber, "
                "then start the automated dispensing, flash mixing, slow mixing, and settling sequence."
            ),
            highlight=False,
        )

        # when treating state after sending a signal to the esp32
        # to perform coagulation treatment process
        self._page_treating = self._build_status_card(
            eyebrow="STAGE 1 · IN PROGRESS",
            title="Running Coagulation & Flocculation Sequence...",
            desc=(
                "Dispensing alum stock solution and executing flash mixing, slow mixing stages, "
                "and sedimentation settling. Please wait until all phases settle."
            ),
            highlight=True,
        )

        # state coagulation_complete after esp 32 send a complete process to the service layer
        self._page_coag_done = self._build_status_card(
            eyebrow="STAGE 2 · POST-TREATMENT MEASUREMENT",
            title="Coagulation & Settling Complete",
            desc=(
                "All mixing and settling phases have finished."
                "Please secure the an empty Jar for dispensing of the extracted clarified water"
                "This process also perform the post treatment analysis after the extraction"
            ),
            highlight=False,
        )

        # state extraction after the the operator start the treatment assessment button 
        # service layer sends a signal to the esp32 to perform clarified water extraction
        self._page_extracting = self._build_status_card(
            eyebrow="STAGE 2.1 · MEASURING CLARIFIED WATER",
            title="Extraction of the Clarified Water...",
            desc=(
                "The system is transferring clarified water "
                "from the treatment chamber to the sensor chamber."
            ),
            highlight=True,
        )

        # state analyzing: after the extraction phase in the system the esp32 will just send a status of analyzing
        # just to notify the user that its measuring the clarified water
        self._page_analyzing = self._build_status_card(
            eyebrow="STAGE 2.2 · MEASURING CLARIFIED WATER",
            title="Analyzing Post-Treatment Water Quality...",
            desc=(
                "Measuring treated-water turbidity, pH, "
                "conductivity, and temperature. Alkalinity "
                "will be estimated by the Python service."
            ),
            highlight=True,
        )

        # state results after esp32 return the treatment assessment result
        self._page_results = self._build_results_view()

        # following signals
        for page in (
            self._page_idle, # default state 
            self._page_treating, # si
            self._page_coag_done,
            self._page_extracting,
            self._page_analyzing,
            self._page_results,
        ):
            self.addWidget(page)

    def _build_status_card(self, eyebrow: str, title: str, desc: str, highlight: bool) -> QFrame:
        card = QFrame()
        card.setObjectName("StageMonolithCard" if highlight else "StageOutlineCard")
        layout = QVBoxLayout(card)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setContentsMargins(36, 24, 36, 24)
        layout.setSpacing(8)

        eye_lbl = QLabel(eyebrow)
        eye_lbl.setObjectName("StageEyebrowDark" if highlight else "StageEyebrowLight")
        eye_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title_lbl = QLabel(title)
        title_lbl.setObjectName("StageTitleDark" if highlight else "StageTitleLight")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        desc_lbl = QLabel(desc)
        desc_lbl.setObjectName("StageDescDark" if highlight else "StageDescLight")
        desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_lbl.setWordWrap(True)
        desc_lbl.setMaximumWidth(520)

        layout.addWidget(eye_lbl)
        layout.addWidget(title_lbl)
        layout.addWidget(desc_lbl)
        return card

    def _build_results_view(self) -> QWidget:
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # ======================================================================
        # LEFT FRAME: HERO CARD FOR THE TURBIDITY 
        self.turbidity_hero = QFrame()
        self.turbidity_hero.setObjectName("TurbidityHeroPassed")
        self.turbidity_hero.setFixedWidth(265)
        hero_layout = QVBoxLayout(self.turbidity_hero)
        hero_layout.setContentsMargins(18, 14, 18, 14)
        hero_layout.setSpacing(4)

        top_row = QHBoxLayout()
        hero_tag = QLabel("FINAL TURBIDITY")
        hero_tag.setObjectName("HeroTag")
        self.criterion_badge = QLabel("PASSED ≤ 5 NTU")
        self.criterion_badge.setObjectName("BadgePassed")
        top_row.addWidget(hero_tag)
        top_row.addStretch()
        top_row.addWidget(self.criterion_badge)
        hero_layout.addLayout(top_row)

        val_row = QHBoxLayout()
        val_row.setSpacing(6)
        self.final_turb_lbl = QLabel("1.20")
        self.final_turb_lbl.setObjectName("HeroTurbidityValue")
        unit_lbl = QLabel("NTU")
        unit_lbl.setObjectName("HeroTurbidityUnit")
        unit_lbl.setAlignment(Qt.AlignmentFlag.AlignBottom)
        val_row.addWidget(self.final_turb_lbl)
        val_row.addWidget(unit_lbl)
        val_row.addStretch()
        hero_layout.addLayout(val_row)

        self.reduction_lbl = QLabel("99.4% Turbidity Reduction") # place holder
        self.reduction_lbl.setObjectName("HeroReductionText") 
        hero_layout.addWidget(self.reduction_lbl)

        hero_layout.addStretch()

        # fram to visualize the raw water turbidity to the resulting water turbidity
        divider = QFrame()
        divider.setObjectName("HeroDivider")
        divider.setFixedHeight(1)
        hero_layout.addWidget(divider)
        hero_layout.addSpacing(4)

        self.comparison_lbl = QLabel("Initial: 200.00 NTU  →  Final: 1.20 NTU")
        self.comparison_lbl.setObjectName("HeroComparisonText")
        hero_layout.addWidget(self.comparison_lbl)

        layout.addWidget(self.turbidity_hero)
        # =================================================================

        # =================================================================
                # RIGHT FRAME : KPI CARDS FOR the other resulting water quality parameter
        # Right 2x2 Grid: Post-Treatment Sub-Parameters + Trial Summary
        right_col = QVBoxLayout()
        right_col.setSpacing(8)

        grid = QGridLayout()
        grid.setSpacing(8)
        for idx, (label, key, unit) in enumerate(POST_PARAMS):
            tile = QFrame()
            tile.setObjectName("PostParamTile")
            t_layout = QVBoxLayout(tile)
            t_layout.setContentsMargins(14, 10, 14, 10)
            t_layout.setSpacing(2)

            name_lbl = QLabel(label)
            name_lbl.setObjectName("PostParamName")

            # INPUT THE RESULTING POST WATER QUALITY VALUES
            val_lbl = QLabel("--")
            val_lbl.setObjectName("PostParamValue")
            self._post_tiles[key] = val_lbl

            unit_lbl = QLabel(unit)
            unit_lbl.setObjectName("PostParamUnit")

            t_layout.addWidget(name_lbl)
            t_layout.addWidget(val_lbl)
            t_layout.addWidget(unit_lbl)
            grid.addWidget(tile, idx // 2, idx % 2)

        right_col.addLayout(grid, stretch=1)
        # =========================================

        # ==========================================
        # Applied Dosage & Volume Footer Strip
        applied_bar = QFrame()
        applied_bar.setObjectName("AppliedTrialStrip")
        applied_layout = QHBoxLayout(applied_bar)
        applied_layout.setContentsMargins(14, 8, 14, 8)

        self.applied_summary_lbl = QLabel("Trial 1 Applied: 28.00 mg/L (14.00 mL dispensed)")
        self.applied_summary_lbl.setObjectName("AppliedTrialText")

        self.trial_outcome_lbl = QLabel("Target Standard: ≤ 5.00 NTU")
        self.trial_outcome_lbl.setObjectName("AppliedTrialSub")

        applied_layout.addWidget(self.applied_summary_lbl)
        applied_layout.addStretch()
        applied_layout.addWidget(self.trial_outcome_lbl)
        right_col.addWidget(applied_bar)

        layout.addLayout(right_col, stretch=1)
        # =========================================

        # add to main container
        return container

    # function to determine what frame to show base on the current status
    def set_stage(self, stage: str, trial: dict | None = None, initial_turbidity: float = 0.0) -> None:
        stage_map = {
            "idle": self._page_idle,
            "treating": self._page_treating,
            "coagulation_complete": self._page_coag_done,
            "extracting": self._page_extracting,
            "analyzing": self._page_analyzing,
            "results": self._page_results,
        }

        widget = stage_map.get(stage, self._page_idle)
        self.setCurrentWidget(widget)

        # setup the resulting water quality result after finishing the
        # extraction of clarified water
        if stage == "results" and trial:
            resulting_water_quality = trial.get("resulting_water_quality", {})
            final_turb = resulting_water_quality["turbidity"] 
            passed = trial["status"] == "passed"
            ntu_text = f"{final_turb:.2f}"
            if not passed and ntu_text == "5.00":
                ntu_text = str(final_turb)

            self.turbidity_hero.setObjectName("TurbidityHeroPassed" if passed else "TurbidityHeroFailed")
            self.criterion_badge.setObjectName("BadgePassed" if passed else "BadgeFailed")
            self.criterion_badge.setText("PASSED ≤ 5 NTU" if passed else "FAILED > 5 NTU")

            for w in (self.turbidity_hero, self.criterion_badge):
                w.style().unpolish(w)
                w.style().polish(w)

            self.final_turb_lbl.setText(ntu_text)
            reduction = ((initial_turbidity - final_turb) / initial_turbidity * 100) if initial_turbidity > 0 else 0.0
            self.reduction_lbl.setText(f"{reduction:.1f}% Turbidity Reduction")
            self.comparison_lbl.setText(f"Initial: {initial_turbidity:.2f} NTU  →  Final: {ntu_text} NTU")

            for key, lbl in self._post_tiles.items():
                val = resulting_water_quality.get(key)
                lbl.setText(f"{float(val):.2f}" if val is not None else "--")

            trial_no = trial.get("trial_no", 1)
            dosage = float(trial.get("applied_dosage", 0.0))
            vol = float(trial.get("applied_volume", 0.0))
            self.applied_summary_lbl.setText(
                f"Trial {trial_no} Applied: {dosage:.2f} mg/L  ({vol:.2f} mL dispensed)"
            )