from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.utils.datetime_utils import format_datetime, format_session_duration # shared date time utitlity

from app.ui.pages.settings.components.kpi_metric_box import KpiMetricBox
from app.utils.dosage_utils import calculate_stock_concentration, format_amount
from app.utils.treatment_utils import (
    format_turbidity,
    get_latest_completed_trial,
    get_trial_number,
    get_trial_status,
    get_trial_turbidity,
    number_or_none as _safe_float,
)


def _display_val(value):
    return "—" if value is None or value == "" else value


class HistoryDetailModal(QDialog):
    def __init__(self, record: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Treatment Record — {record.get('sample_ref_number', '')}")
        self.setModal(True)
        self.setFixedSize(680, 480)
        self.setObjectName("HistoryDetailDialog")
        self._setup_ui(record)

    def _setup_ui(self, record: dict) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        raw_wq = record.get("raw_water_quality") or {}
        rec = record.get("recommendation") or {}
        val = record.get("validation") or {}
        proc = val.get("treatment_procedure_configuration") or {}
        analysis_cfg = record.get("analysis_config") or proc.get("analysis_config") or {}
        coag_cfg = proc.get("coagulation_config") or {}
        conc_cfg = rec.get("concentration_configuration") or {}

        # Keep pending trials in the log, but use a completed measurement for the grid.
        source = val.get("validation_trials")
        if not isinstance(source, (list, tuple)):
            source = []
        trials = sorted(
            (trial for trial in source if isinstance(trial, dict)),
            key=lambda trial: get_trial_number(trial) or 0,
        )
        final_trial = get_latest_completed_trial(trials)
        final_rwq = (final_trial.get("resulting_water_quality") or {}) if final_trial else {}

        # 1. ======================= Header ===================
        header = QFrame()
        header.setObjectName("ModalHeader")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(20, 12, 20, 12)
        h_layout.setSpacing(10)

        title_col = QGridLayout()
        title_col.setHorizontalSpacing(32)
        title_col.setVerticalSpacing(2)
        title_col.setColumnStretch(0, 1)
        title_col.setColumnStretch(1, 1)

        sample_lbl = QLabel(f"Sample {record.get('sample_ref_number', '--')}")
        sample_lbl.setObjectName("ModalTitle")
        title_col.addWidget(sample_lbl, 0, 0, 1, 2)

        def add_header_line(caption: str, value: str, row: int, col: int) -> QLabel:
            label = QLabel(
                f"<span style='font-weight: 700; color: #09090B;'>{caption}:</span> "
                f"{escape(value)}"
            )
            label.setObjectName("ModalDesc")
            title_col.addWidget(label, row, col)
            return label

        started_at = val.get("session_started_at")
        finished_at = val.get("finished_session_at")

        for row, caption, stamp in (
            (1, "Session Started", started_at),
            (2, "Session Finished", finished_at),
        ):
            text = format_datetime(stamp)
            label = add_header_line(caption, text, row, 0)
            if text != "Unavailable":
                label.setToolTip("Philippine time (UTC+08:00)")

        duration = format_session_duration(started_at, finished_at)
        duration_lbl = add_header_line("Session Duration", duration, 1, 1)
        if duration != "Unavailable":
            duration_lbl.setToolTip("Elapsed time including retests (HH:MM:SS)")

        operator = str(proc.get("name") or "").strip()
        if operator:
            operator_lbl = add_header_line("Operator", operator, 2, 1)
            operator_lbl.setWordWrap(True)

        status_raw = str(val.get("overall_status") or "in_progress").strip().lower()
        status_badge = QLabel(status_raw.replace("_", " ").upper())
        status_badge.setObjectName(self._badge_object_name(status_raw))

        h_layout.addLayout(title_col, stretch=1)
        h_layout.addWidget(status_badge, alignment=Qt.AlignmentFlag.AlignTop)
        root.addWidget(header)

        # ======================================================================================

        # --- SCROLLABLE BODY ---
        scroll = QScrollArea()
        scroll.setObjectName("ModalScrollArea")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        body_widget = QWidget()
        body_widget.setObjectName("ModalBodyWidget")
        body = QVBoxLayout(body_widget)
        body.setContentsMargins(20, 14, 20, 14)
        body.setSpacing(14)

        # ========================== Predicted & Validated Dosage Monolith Strip ==========================
        pred_dose = _safe_float(rec.get("predicted_dosage"))
        predicted_treatment = str(rec.get("predicted_treatment") or "—").upper().replace("_", " ")
        final_dose = _safe_float(val.get("final_validated_dosage"))
        raw_turb = _safe_float(raw_wq.get("turbidity"))
        final_turb = get_trial_turbidity(final_trial)

        reduction = (
            ((raw_turb - final_turb) / raw_turb) * 100.0
            if (raw_turb is not None and raw_turb > 0 and final_turb is not None)
            else None
        )

        kpi_strip = QFrame()
        kpi_strip.setObjectName("DetailMonolithStrip")
        kpi_layout = QHBoxLayout(kpi_strip)
        kpi_layout.setContentsMargins(14, 12, 14, 12)
        kpi_layout.setSpacing(10)

        self._add_kpi(
            kpi_layout, 
            "PREDICTED CHEMICAL", 
            predicted_treatment
        )
        
        self._add_kpi(
            kpi_layout, 
            "PREDICTED DOSE", 
            f"{pred_dose:.2f} mg/L" if pred_dose is not None else "—"
        )

        self._add_kpi(
            kpi_layout,
            "VALIDATED DOSE",
            f"{final_dose:.2f} mg/L" if final_dose is not None else "—",
        )

        self._add_kpi(
            kpi_layout, 
            "REDUCTION", 
            f"{reduction:.1f}%" if reduction is not None else "—"
        )

        self._add_kpi(
            kpi_layout, 
            "TRIALS", 
            f"{len(trials)} Trial(s)"
        )
        
        body.addWidget(kpi_strip)
        # =================================================================================================

        # ======================= Raw vs. Post-Treatment Water Quality Grid =====================
        result_comparison_container = QFrame()
        result_comparison_container.setObjectName("ComparisonCard")
        result_comparison_layout = QVBoxLayout(result_comparison_container)
        result_comparison_layout.setContentsMargins(0, 0, 0, 0)
        result_comparison_layout.setSpacing(6)

        wq_header = QLabel("WATER QUALITY COMPARISON (RAW VS. FINAL TREATED)")
        wq_header.setObjectName("ModalFieldLabel")
        result_comparison_layout.addWidget(wq_header)

        wq_card = QFrame()
        wq_card.setObjectName("DetailSectionCard")
        grid = QGridLayout(wq_card)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setSpacing(8)

        for c, h_text in enumerate(["Parameter", "Raw Water", "Final Treated", "Unit"]):
            lbl = QLabel(h_text)
            lbl.setObjectName("GridHeaderLabel")
            grid.addWidget(lbl, 0, c)

        raw_ph = raw_wq.get("ph") if "ph" in raw_wq else raw_wq.get("pH")
        final_ph = final_rwq.get("pH") if "pH" in final_rwq else final_rwq.get("ph")
        param_rows = [
            ("Turbidity", raw_wq.get("turbidity"), final_rwq.get("turbidity"), "NTU"),
            ("pH", raw_ph, final_ph, "—"),
            ("Conductivity", raw_wq.get("conductivity"), final_rwq.get("conductivity"), "µS/cm"),
            ("Temperature", raw_wq.get("temperature"), final_rwq.get("temperature"), "°C"),
            ("Alkalinity", raw_wq.get("alkalinity"), final_rwq.get("alkalinity"), "mg/L"),
        ]

        for r_idx, (name, raw_v, fin_v, unit) in enumerate(param_rows, start=1):
            raw_num = _safe_float(raw_v)
            fin_num = _safe_float(fin_v)

            n_lbl = QLabel(name)
            n_lbl.setObjectName("GridCellBold")
            r_lbl = QLabel(f"{raw_num:.2f}" if raw_num is not None else "—")
            r_lbl.setObjectName("GridCellNormal")
            if unit == "NTU":
                f_lbl = QLabel(format_turbidity(fin_num))
            else:
                f_lbl = QLabel(f"{fin_num:.2f}" if fin_num is not None else "—")
            f_lbl.setObjectName("GridCellBold")
            u_lbl = QLabel(unit)
            u_lbl.setObjectName("GridCellMuted")

            grid.addWidget(n_lbl, r_idx, 0)
            grid.addWidget(r_lbl, r_idx, 1)
            grid.addWidget(f_lbl, r_idx, 2)
            grid.addWidget(u_lbl, r_idx, 3)

        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        grid.setColumnStretch(3, 1)

        result_comparison_layout.addWidget(wq_card)
        body.addWidget(result_comparison_container)
        # =====================================================================================

        # ======================== Validation Trials Breakdown =========================
        trial_container = QFrame()
        trial_container.setObjectName("TrialContainer")
        trial_layout = QVBoxLayout(trial_container)
        trial_layout.setContentsMargins(0, 0, 0, 0)
        trial_layout.setSpacing(6)

        trials_header = QLabel("VALIDATION TRIALS LOG")
        trials_header.setObjectName("ModalFieldLabel")
        trial_layout.addWidget(trials_header)

        if not trials:
            empty_lbl = QLabel("No validation trials recorded for this session.")
            empty_lbl.setObjectName("GridCellMuted")
            trial_layout.addWidget(empty_lbl)
        else:
            for t in trials:
                t_card = QFrame()
                t_card.setObjectName("TrialLogRow")
                t_layout = QHBoxLayout(t_card)
                t_layout.setContentsMargins(12, 8, 12, 8)
                t_layout.setSpacing(10)

                t_status = get_trial_status(t)
                t_turb = get_trial_turbidity(t)
                t_dose = _safe_float(t.get("applied_dosage"))
                t_vol = _safe_float(t.get("applied_volume"))

                #
                chemical = str(t.get("applied_chemical") or "").strip()
                t_chem = escape(chemical.replace("_", " ") or "Not recorded")
                
                dose_str = f"{t_dose:.2f} mg/L" if t_dose is not None else "—"
                vol_str = f"{t_vol:.2f} mL" if t_vol is not None else "—"
                turb_str = format_turbidity(t_turb, with_unit=True)

                info_lbl = QLabel(
                    f"<b>Trial {get_trial_number(t) or '?'}</b>  ·  "
                    f"Chem: <b>{t_chem}</b>  ·  "
                    f"Applied: <b>{dose_str}</b> ({vol_str})  →  "
                    f"Result: <b>{turb_str}</b>"
                )
                info_lbl.setObjectName("GridCellNormal")
                info_lbl.setWordWrap(True)

                t_badge = QLabel(t_status.upper())
                t_badge.setObjectName(self._badge_object_name(t_status))

                t_layout.addWidget(info_lbl, stretch=1)
                t_layout.addWidget(t_badge)
                trial_layout.addWidget(t_card)

        body.addWidget(trial_container)
        # ================================================

        # ==================== Settings Used — mirrors LabSettingsDisplay card layout ==============================
        settings_section = QFrame()
        settings_section.setObjectName("SettingsDisplayContainer")
        settings_layout = QVBoxLayout(settings_section)
        settings_layout.setContentsMargins(0, 0, 0, 0)
        settings_layout.setSpacing(10)

        settings_header = QLabel("CONFIGURATION & SETTINGS USED")
        settings_header.setObjectName("ModalFieldLabel")
        settings_layout.addWidget(settings_header)

        if analysis_cfg:
            settings_layout.addWidget(self._build_analysis_card(analysis_cfg))
        settings_layout.addWidget(self._build_coagulation_card(coag_cfg))
        settings_layout.addWidget(self._build_stock_solution_card(conc_cfg))

        body.addWidget(settings_section)
        # ===================================================

        scroll.setWidget(body_widget)
        root.addWidget(scroll, stretch=1)

        # --- FOOTER ---
        footer = QFrame()
        footer.setObjectName("ModalFooter")
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(20, 10, 20, 10)
        f_layout.addStretch()

        done_btn = QPushButton("Close")
        done_btn.setObjectName("PrimaryBlackBtn")
        done_btn.setFixedSize(100, 34)
        done_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        done_btn.clicked.connect(self.accept)
        f_layout.addWidget(done_btn)
        root.addWidget(footer)

    # ------------------------------------------------------------------
    # Settings Section Builders (mirrors LabSettingsDisplay)
    # ------------------------------------------------------------------

    def _create_section_card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("SectionCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        header = QLabel(title)
        header.setObjectName("SectionTitle")
        layout.addWidget(header)
        return card, layout

    def _build_analysis_card(self, analysis: dict) -> QFrame:
        card, layout = self._create_section_card("Analysis Configuration")
        row = QHBoxLayout()
        row.setSpacing(12)

        row.addWidget(
            KpiMetricBox(
                "Stirring Speed", _display_val(analysis.get("stirring_speed")), "RPM", large=True
            )
        )
        row.addWidget(
            KpiMetricBox(
                "Stirring Duration",
                _display_val(analysis.get("stirring_duration")),
                "sec",
                large=True,
            )
        )
        layout.addLayout(row)
        return card

    def _build_coagulation_card(self, coag: dict) -> QFrame:
        card, layout = self._create_section_card("Coagulation Process")

        # Flash Mixing Phase
        flash_lbl = QLabel("Flash Mixing Phase")
        flash_lbl.setObjectName("SubSectionTitle")
        layout.addWidget(flash_lbl)

        flash_row = QHBoxLayout()
        flash_row.setSpacing(12)
        flash_row.addWidget(
            KpiMetricBox("Speed", _display_val(coag.get("flash_mixing_speed")), "RPM", large=False)
        )
        flash_row.addWidget(
            KpiMetricBox(
                "Duration", _display_val(coag.get("flash_mixing_duration")), "sec", large=False
            )
        )
        flash_row.addWidget(
            KpiMetricBox(
                "Dispense Timing",
                _display_val(coag.get("coagulant_dispense_timing")),
                "sec",
                large=False,
            )
        )
        layout.addLayout(flash_row)

        # Slow Mixing Sequence Table (sorted by sequence_no)
        seq_lbl = QLabel("Slow Mixing Sequence")
        seq_lbl.setObjectName("SubSectionTitle")
        layout.addWidget(seq_lbl)

        sequences = sorted(
            coag.get("slow_mixing_configurations") or [],
            key=lambda s: int(_safe_float(s.get("sequence_no")) or 0),
        )

        if not sequences:
            empty_seq = QLabel("No slow mixing sequence recorded.")
            empty_seq.setObjectName("GridCellMuted")
            layout.addWidget(empty_seq)
        else:
            table = QTableWidget(len(sequences), 3)
            table.setObjectName("SequenceTable")
            table.setHorizontalHeaderLabels(["Sequence No.", "Speed (RPM)", "Duration (sec)"])
            table.verticalHeader().setVisible(False)
            table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
            table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

            header = table.horizontalHeader()
            header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            header.setFixedHeight(32)

            for row_idx, step in enumerate(sequences):
                table.setRowHeight(row_idx, 36)

                item1 = QTableWidgetItem(f"Sequence {step.get('sequence_no', row_idx + 1)}")
                item2 = QTableWidgetItem(str(_display_val(step.get("rpm"))))
                item3 = QTableWidgetItem(str(_display_val(step.get("duration"))))

                for item in (item1, item2, item3):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                table.setItem(row_idx, 0, item1)
                table.setItem(row_idx, 1, item2)
                table.setItem(row_idx, 2, item3)

            table.setFixedHeight(header.height() + (len(sequences) * 36) + 4)
            layout.addWidget(table)

        # Settling Phase
        settling_lbl = QLabel("Settling Phase")
        settling_lbl.setObjectName("SubSectionTitle")
        layout.addWidget(settling_lbl)

        settling_row = QHBoxLayout()
        settling_row.addWidget(
            KpiMetricBox(
                "Duration", _display_val(coag.get("settling_duration")), "sec", large=False
            )
        )
        settling_row.addStretch()
        layout.addLayout(settling_row)

        return card

    def _build_stock_solution_card(self, conc: dict) -> QFrame:
        card, layout = self._create_section_card("Stock Solution")
        row = QHBoxLayout()
        row.setSpacing(12)

        if "stock_solution_volume_l" in conc or "alum_mass_g" in conc:
            vol_l = _safe_float(conc.get("stock_solution_volume_l"))
            mass_g = _safe_float(conc.get("alum_mass_g"))
            row.addWidget(
                KpiMetricBox(
                    "Stock Solution Vol.",
                    _display_val(conc.get("stock_solution_volume_l")),
                    "L",
                    large=True,
                )
            )
            row.addWidget(
                KpiMetricBox("Alum Mass", _display_val(conc.get("alum_mass_g")), "g", large=True)
            )
            try:
                strength = format_amount(calculate_stock_concentration(vol_l, mass_g), compact=True)
            except ValueError:
                strength = "—"
            row.addWidget(KpiMetricBox("Stock Concentration", strength, "g/L", large=True))
        else:
            row.addWidget(
                KpiMetricBox(
                    "Sample Volume", _display_val(conc.get("sample_volume")), "L", large=True
                )
            )
            row.addWidget(
                KpiMetricBox(
                    "Stock Concentration",
                    _display_val(conc.get("stock_concentration")),
                    "g/L",
                    large=True,
                )
            )

        layout.addLayout(row)
        return card

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _badge_object_name(status: str) -> str:
        if status in {"validated", "completed", "passed"}:
            return "StatusBadgeValid"
        if status in {"failed", "not_validated"}:
            return "StatusBadgeFailed"
        return "StatusBadgePending"

    def _add_kpi(self, parent_layout: QHBoxLayout, label: str, value: str) -> None:
        col = QVBoxLayout()
        col.setSpacing(2)
        lbl = QLabel(label)
        lbl.setObjectName("TodayEyebrow")
        val = QLabel(value)
        val.setObjectName("DetailKpiValue")
        col.addWidget(lbl)
        col.addWidget(val)
        parent_layout.addLayout(col, stretch=1)


