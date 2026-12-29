from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton


class ChamberToggle(QCheckBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(40, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        track = QColor("#09090B") if self.isChecked() else QColor("#D4D4D8")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(0, 0, self.width(), self.height(), 11, 11)

        knob_x = self.width() - 19 if self.isChecked() else 3
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(knob_x, 3, 16, 16)
        painter.end()


class TreatmentActionBar(QFrame):
    start_coagulation_clicked = Signal()
    start_assessment_clicked = Signal()
    adjust_dosage_clicked = Signal()
    save_results_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TreatmentActionBar")
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(12)

        # Shared Chamber Confirmation Toggle Box (used in idle & coagulation_complete)
        self.toggle_box = QFrame()
        self.toggle_box.setObjectName("ChamberConfirmBox")
        self.toggle_box.setFixedHeight(42)
        self.toggle_box.setCursor(Qt.CursorShape.PointingHandCursor)
        t_layout = QHBoxLayout(self.toggle_box)
        t_layout.setContentsMargins(12, 0, 12, 0)
        t_layout.setSpacing(10)

        self.chamber_switch = ChamberToggle()
        self.chamber_switch.toggled.connect(self._on_toggled)
        self.toggle_box.mousePressEvent = lambda _e: self.chamber_switch.toggle()

        self.toggle_lbl = QLabel()
        self.toggle_lbl.setObjectName("ChamberLabelNormal")

        t_layout.addWidget(self.chamber_switch)
        t_layout.addWidget(self.toggle_lbl)
        t_layout.addStretch()

        # Primary Buttons
        self.start_coag_btn = QPushButton("Start Coagulation Sequence")
        self.start_coag_btn.setObjectName("PrimaryBlackBtn")
        self.start_coag_btn.setFixedHeight(42)
        self.start_coag_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_coag_btn.clicked.connect(self.start_coagulation_clicked.emit)

        self.start_assess_btn = QPushButton("Start Treated Water Assessment")
        self.start_assess_btn.setObjectName("PrimaryBlackBtn")
        self.start_assess_btn.setFixedHeight(42)
        self.start_assess_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_assess_btn.clicked.connect(self.start_assessment_clicked.emit)

        self.busy_btn = QPushButton()
        self.busy_btn.setObjectName("BusyDisabledBtn")
        self.busy_btn.setFixedHeight(42)
        self.busy_btn.setEnabled(False)

        # Results State Buttons
        self.adjust_btn = QPushButton("Adjust Dosage and Retest")
        self.adjust_btn.setObjectName("SecondaryOutlineBtn")
        self.adjust_btn.setFixedHeight(42)
        self.adjust_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.adjust_btn.clicked.connect(self.adjust_dosage_clicked.emit)

        self.save_btn = QPushButton("Finish and Save Session")  
        self.save_btn.setObjectName("PrimaryBlackBtn")
        self.save_btn.setFixedHeight(42)
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_results_clicked.emit)

        # Validated / Finalized Banner
        self.finalized_lbl = QLabel("✓  Session saved in memory until the app closes")
        self.finalized_lbl.setObjectName("FinalizedBanner")
        self.finalized_lbl.setFixedHeight(42)
        self.finalized_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        for w in (
            self.toggle_box,
            self.start_coag_btn,
            self.start_assess_btn,
            self.busy_btn,
            self.adjust_btn,
            self.save_btn,
            self.finalized_lbl,
        ):
            layout.addWidget(w, stretch=1)

        self._current_stage = "idle"
        self.set_stage("idle")

    def _on_toggled(self, checked: bool) -> None:
        self.toggle_box.setObjectName("ChamberConfirmBoxChecked" if checked else "ChamberConfirmBox")
        self.toggle_lbl.setObjectName("ChamberLabelChecked" if checked else "ChamberLabelNormal")

        if self._current_stage == "coagulation_complete":
            self.toggle_lbl.setText(
                "Empty collection jar secured"
                if checked
                else "Confirm the empty collection jar is secured"
            )

        if self._current_stage in ("idle", "retest_idle"):
            self.toggle_lbl.setText(
                "Fresh 1L raw-water sample secured"
                if checked
                else "Confirm fresh 1L raw-water sample is secured"
            )

        for w in (self.toggle_box, self.toggle_lbl):
            w.style().unpolish(w)
            w.style().polish(w)

    def show_warning(self, message: str) -> None:
        self.toggle_box.setObjectName("ChamberConfirmBoxWarning")
        self.toggle_lbl.setObjectName("ChamberLabelWarning")
        self.toggle_lbl.setText(f"⚠  {message}")
        for w in (self.toggle_box, self.toggle_lbl):
            w.style().unpolish(w)
            w.style().polish(w)

    # Expose the existing stage through a read-only property.
    @property
    def current_stage(self) -> str:
        return self._current_stage

    def is_sample_secured(self) -> bool:
        return self.chamber_switch.isChecked()

    def set_stage(self, stage: str, trial_no: int | None = None) -> None:
        self._current_stage = stage

        for w in (
            self.toggle_box,
            self.start_coag_btn,
            self.start_assess_btn,
            self.busy_btn,
            self.adjust_btn,
            self.save_btn,
            self.finalized_lbl,
        ):
            w.hide()

        if stage == "idle":
            self.chamber_switch.setChecked(False)
            self._on_toggled(False)
            self.toggle_box.show()
            self.start_coag_btn.show()

        # this must appear if the trial is greater than 1
        elif stage == "retest_idle":
            self.chamber_switch.setChecked(False)
            self._on_toggled(False)
            self.toggle_box.show()
            self.start_coag_btn.show()
            self.adjust_btn.show()

        elif stage == "treating":
            self.busy_btn.setText("Coagulation & Settling Sequence Running...")
            self.busy_btn.show()

        elif stage == "coagulation_complete":
            self.chamber_switch.setChecked(False)
            self._on_toggled(False)
            self.toggle_box.show()
            self.start_assess_btn.show()

        elif stage == "extracting":
            self.busy_btn.setText("Extracting clarified water…")
            self.busy_btn.show()

        elif stage == "analyzing":
            self.busy_btn.setText("Measuring clarified water turbidity…")
            self.busy_btn.show()

        elif stage == "results":
            self.adjust_btn.show()
            self.save_btn.show()

        elif stage == "saving":
            self.busy_btn.setText("Saving session…")
            self.busy_btn.show()

        elif stage == "finished":
            self.finalized_lbl.show()