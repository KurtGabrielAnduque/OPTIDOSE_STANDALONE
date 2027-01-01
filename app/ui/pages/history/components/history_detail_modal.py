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

from app.ui.pages.settings.components.kpi_metric_box import KpiMetricBox
from app.utils.datetime_utils import format_datetime, format_session_duration
from app.utils.dosage_utils import calculate_stock_concentration, format_amount
from app.utils.history_utils import (
    HistoryResult,
    amount_text,
    as_dict,
    dict_rows,
    positive_amount,
    sample_reference,
    selected_recommendation,
)
from app.utils.treatment_utils import (
    format_turbidity,
    get_trial_number,
    get_trial_status,
    get_trial_turbidity,
    number_or_none,
)


def _display_val(value):
    return "—" if value is None or value == "" else value


class HistoryDetailModal(QDialog):
    def __init__(self, record: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Treatment Record — {sample_reference(record)}")
        self.setModal(True)
        self.setFixedSize(680, 480)
        self.setObjectName("HistoryDetailDialog")
        self._setup_ui(record)

    def _setup_ui(self, record: dict) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        result = HistoryResult.from_record(record)
        raw_wq = as_dict(record.get("raw_water_quality"))
        rec = selected_recommendation(record)
        val = as_dict(record.get("validation"))
        proc = as_dict(val.get("treatment_procedure_configuration"))
        analysis_cfg = as_dict(record.get("analysis_config", proc.get("analysis_config")))
        if record.get("input_source") == "manual" or record.get("prediction_mode") == "advance":
            analysis_cfg = {}
        coag_cfg = as_dict(proc.get("coagulation_config"))
        conc_cfg = as_dict(rec.get("concentration_configuration"))

        # Preserve the complete log while reading final values from one completed trial.
        trials = sorted(
            dict_rows(val.get("validation_trials")),
            key=lambda trial: get_trial_number(trial) or 0,
        )
        final_rwq = as_dict(as_dict(result.final_trial).get("resulting_water_quality"))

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

        sample_lbl = QLabel(f"Sample {sample_reference(record)}")
        sample_lbl.setTextFormat(Qt.TextFormat.PlainText)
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

        status_badge = QLabel(result.status_label)
        status_badge.setObjectName(result.badge_name)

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

        # The selected prediction, final application and validated dose can differ.
        predicted_treatment = str(rec.get("predicted_treatment") or "").strip().upper()
        raw_turb = result.raw_ntu
        final_turb = result.final_ntu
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

        self._add_kpi(kpi_layout, "SELECTED CHEMICAL", predicted_treatment.replace("_", " ") or "—")
        self._add_kpi(kpi_layout, "PREDICTED DOSE", amount_text(result.predicted_dose))
        self._add_kpi(kpi_layout, "FINAL APPLIED", amount_text(result.applied_dose))
        self._add_kpi(kpi_layout, "VALIDATED DOSE", amount_text(result.validated_dose))
        reduction_text = f"{reduction:.1f}%" if number_or_none(reduction) is not None else "—"
        self._add_kpi(kpi_layout, "REDUCTION", reduction_text)
        body.addWidget(kpi_strip)

        if message := result.outcome_note:
            note = QLabel(message)
            note.setObjectName("OutcomeNote")
            note.setWordWrap(True)
            body.addWidget(note)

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

        raw_ph = raw_wq.get("ph", raw_wq.get("pH"))
        final_ph = final_rwq.get("ph", final_rwq.get("pH"))
        param_rows = [
            ("Turbidity", raw_turb, final_turb, "NTU"),
            ("pH", raw_ph, final_ph, "—"),
            ("Conductivity", raw_wq.get("conductivity"), final_rwq.get("conductivity"), "µS/cm"),
            ("Temperature", raw_wq.get("temperature"), final_rwq.get("temperature"), "°C"),
            ("Alkalinity", raw_wq.get("alkalinity"), final_rwq.get("alkalinity"), "mg/L"),
        ]

        for r_idx, (name, raw_v, fin_v, unit) in enumerate(param_rows, start=1):
            raw_num = number_or_none(raw_v)
            fin_num = number_or_none(fin_v)

            n_lbl = QLabel(name)
            n_lbl.setObjectName("GridCellBold")
            if unit == "NTU":
                r_lbl = QLabel(format_turbidity(raw_num))
                f_lbl = QLabel(format_turbidity(fin_num))
            else:
                r_lbl = QLabel(f"{raw_num:.2f}" if raw_num is not None else "—")
                f_lbl = QLabel(f"{fin_num:.2f}" if fin_num is not None else "—")
            r_lbl.setObjectName("GridCellNormal")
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
        notes = []
        if number_or_none(raw_wq.get("alkalinity")) is not None:
            if record.get("alkalinity_source") == "estimated":
                notes.append("Raw alkalinity was estimated.")
            elif record.get("alkalinity_source") == "manual":
                notes.append("Raw alkalinity was entered manually.")
        if "alkalinity" in final_rwq and final_rwq["alkalinity"] is None:
            notes.append("Treated alkalinity was not measured.")
        if notes:
            hint = QLabel(" ".join(notes))
            hint.setWordWrap(True)
            hint.setObjectName("GridCellMuted")
            result_comparison_layout.addWidget(hint)
        body.addWidget(result_comparison_container)
        # =====================================================================================

        # ======================== Validation Trials Breakdown =========================
        trial_container = QFrame()
        trial_container.setObjectName("TrialContainer")
        trial_layout = QVBoxLayout(trial_container)
        trial_layout.setContentsMargins(0, 0, 0, 0)
        trial_layout.setSpacing(6)

        trials_header = QLabel(f"VALIDATION TRIALS LOG ({len(trials)})")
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
                chemical = str(t.get("applied_chemical") or "").strip()
                t_chem = escape(chemical.replace("_", " ") or "Not recorded")
                dose_str = amount_text(t.get("applied_dosage"))
                vol_str = amount_text(t.get("applied_volume"), "mL")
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
                t_badge.setObjectName({
                    "passed": "StatusBadgeValid",
                    "failed": "StatusBadgeFailed",
                }.get(t_status, "StatusBadgePending"))

                t_layout.addWidget(info_lbl, stretch=1)
                t_layout.addWidget(t_badge)
                trial_layout.addWidget(t_card)

        body.addWidget(trial_container)

        if record.get("prediction_mode") or any(
            as_dict(record.get(role)) for role in ("main_prediction", "alternative_prediction")
        ):
            body.addWidget(self._build_prediction_card(record))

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
        if coag_cfg:
            settings_layout.addWidget(self._build_coagulation_card(coag_cfg))
        if conc_cfg:
            settings_layout.addWidget(self._build_stock_solution_card(conc_cfg))
        if analysis_cfg or coag_cfg or conc_cfg:
            body.addWidget(settings_section)
        # ===================================================

        # Give the chemical name more room than the numeric fields.
        kpi_layout.setStretch(0, 2)

        # Let wider fonts use another line inside the fixed-width dialog.
        for label in body_widget.findChildren(QLabel):
            if label.objectName() in {
                "TodayEyebrow",
                "DetailKpiValue",
                "ModalFieldLabel",
                "KpiCaption",
            }:
                label.setWordWrap(True)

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

    def _build_prediction_card(self, record: dict) -> QFrame:
        """Show the original ranking separately from the selected dosing target."""
        card, layout = self._create_section_card("Prediction details")

        def line(text: str) -> QLabel:
            label = QLabel(text)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setObjectName("GridCellNormal")
            label.setWordWrap(True)
            layout.addWidget(label)
            return label

        mode = {"standard": "Standard", "advance": "Advanced"}.get(str(record.get("prediction_mode")))
        source = {"esp32": "ESP32", "manual": "Manual"}.get(str(record.get("input_source")))
        volume = positive_amount(record.get("raw_sample_volume_ml"))
        context = [mode, source, f"{volume:g} mL sample" if volume else None]
        if any(context):
            line("  ·  ".join(part for part in context if part))
        if "analyzed_at" in record:
            stamp = format_datetime(record["analyzed_at"])
            analysis = line(f"Analyzed at: {stamp}")
            if stamp != "Unavailable":
                analysis.setToolTip("Philippine time (UTC+08:00)")

        for role, caption in (("main_prediction", "Main"), ("alternative_prediction", "Alternative")):
            candidate = as_dict(record.get(role))
            if not candidate:
                continue
            name = str(candidate.get("predicted_treatment") or "—").strip()
            chemical = "PACl" if name == "PACL" else name.replace("_", " ").capitalize()
            dose = amount_text(candidate.get("predicted_dosage"))
            tags = []
            if candidate.get("treatment_supported") is False:
                tags.append("Prediction only")
            elif role == record.get("selected_for_validation"):
                tags.append("Selected for treatment")
            line("  ·  ".join([f"{caption}: {chemical}", dose, *tags]))
        return card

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
            dict_rows(coag.get("slow_mixing_configurations")),
            key=lambda s: number_or_none(s.get("sequence_no")) or 0,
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
            vol_l = positive_amount(conc.get("stock_solution_volume_l"))
            mass_g = positive_amount(conc.get("alum_mass_g"))
            row.addWidget(
                KpiMetricBox(
                    "Stock Solution Vol.",
                    _display_val(vol_l),
                    "L",
                    large=True,
                )
            )
            row.addWidget(
                KpiMetricBox("Alum Mass", _display_val(mass_g), "g", large=True)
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

    def _add_kpi(self, parent_layout: QHBoxLayout, label: str, value: str) -> None:
        col = QVBoxLayout()
        col.setSpacing(2)
        lbl = QLabel(label)
        lbl.setObjectName("TodayEyebrow")
        val = QLabel(value)
        val.setTextFormat(Qt.TextFormat.PlainText)
        val.setObjectName("DetailKpiValue")
        col.addWidget(lbl)
        col.addWidget(val)
        parent_layout.addLayout(col, stretch=1)


