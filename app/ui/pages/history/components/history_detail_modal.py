from datetime import datetime
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


class HistoryDetailModal(QDialog):
    def __init__(self, record: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Treatment Record — {record.get('sample_ref_number', '')}")
        self.setModal(True)
        self.setFixedSize(640, 480)
        self.setObjectName("HistoryDetailDialog")
        self._setup_ui(record)

    def _setup_ui(self, record: dict) -> None:
        root = QVBoxLayout(self)
        root.setObjectName('MainModalContainer')
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        raw_wq = record.get("raw_water_quality", {})
        rec = record.get("recommendation", {})
        val = record.get("validation", {})
        proc = val.get("treatment_procedure_configuration", {})

        # get the lates trial not search by index but rather searching using trial numbering 
        # base on the given data. because SQL can behave differently even if we do ORDER
        trials = val.get("validation_trials", [])
        final_trial = max(trials, key= lambda trial : trial.get("trial_no",0), default=None)
        final_rwq = final_trial.get("resulting_water_quality", {}) if trials else {}

        # --- HEADER ---
        header = QFrame()
        header.setObjectName("ModalHeader")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(20, 12, 20, 12)
        h_layout.setSpacing(10)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        sample_lbl = QLabel(f"Sample {record.get('sample_ref_number', '--')}")
        sample_lbl.setObjectName("ModalTitle")

        ts_str = self._format_ts(val.get("session_started_at"))
        sub_lbl1 = QLabel("<span style='font-weight: 700; color: #09090B;'> Date Session Started: </span>"
                          f" {ts_str}"
                          )
        sub_lbl1.setObjectName("ModalDesc")

        sub_lbl2 = QLabel("<span style='font-weight: 700; color: #09090B;'> Operator Name: </span>"
                          f" {proc.get('name', 'Standard Procedure')}")
        sub_lbl2.setObjectName("ModalDesc")

        title_col.addWidget(sample_lbl)
        title_col.addWidget(sub_lbl1)
        title_col.addWidget(sub_lbl2)

        status_raw = val.get("overall_status", "in_progress")
        status_badge = QLabel(status_raw.replace("_", " ").upper())
        status_badge.setObjectName(
            "StatusBadgeValid" if status_raw in {"validated", "completed"} else "StatusBadgePending"
        )

        h_layout.addLayout(title_col)
        h_layout.addStretch()
        h_layout.addWidget(status_badge)
        root.addWidget(header)

        # --- SCROLLABLE BODY ---
        scroll = QScrollArea()
        scroll.setObjectName('MainModalContainer')
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        body_widget = QWidget()
        body = QVBoxLayout(body_widget)
        body.setContentsMargins(20, 14, 20, 14)
        body.setSpacing(12)

        # 1. Dosage & Reduction Monolith Strip
        pred_dose = float(rec.get("predicted_dosage", 0))

        # if there are no final dosage received
        final_dose_raw = val.get("final_validated_dosage")
        final_dose = (float(final_dose_raw) if final_dose_raw is not None else None)
        
        
        raw_turb = float(raw_wq.get("turbidity", 0))
        raw_final_turb = final_rwq.get("turbidity") if final_rwq else None

        try:
            final_turb = float(raw_final_turb) if raw_final_turb not in (None, "") else None
        except (ValueError, TypeError):
            final_turb = None
        
        reduction = ((raw_turb - final_turb) / raw_turb * 100) if raw_turb > 0 and final_turb else 0.0

        kpi_strip = QFrame()
        kpi_strip.setObjectName("DetailMonolithStrip")
        kpi_layout = QHBoxLayout(kpi_strip)
        kpi_layout.setContentsMargins(16, 12, 16, 12)
        kpi_layout.setSpacing(16)

        self._add_kpi(kpi_layout, "AI PREDICTED DOSE", f"{pred_dose:.2f} mg/L")

        final_dose_text = ( f"{final_dose:.2f} mg/L" if final_dose is not None else "--")
        self._add_kpi(kpi_layout, "FINAL VALIDATED DOSE", f"{final_dose_text}")


        self._add_kpi(kpi_layout, "TURBIDITY REDUCTION", f"{reduction:.1f}%" if final_rwq else "--")
        self._add_kpi(kpi_layout, "TRIALS EXECUTED", f"{len(trials)} Trial(s)")
        body.addWidget(kpi_strip)

        # 2. Raw vs. Post-Treatment Water Quality Grid
        result_comparison_container = QFrame()
        result_comparison_container.setObjectName('ComparisonCard')
        result_comparison_layout = QVBoxLayout(result_comparison_container)


        # header part
        wq_header = QLabel("WATER QUALITY COMPARISON (RAW VS. FINAL TREATED)")
        wq_header.setObjectName("ModalFieldLabel")
        result_comparison_layout.addWidget(wq_header)


        wq_card = QFrame()
        wq_card.setObjectName("DetailSectionCard")
        grid = QGridLayout(wq_card)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setSpacing(8)

        headers = ["Parameter", "Raw Water", "Final Treated", "Unit"]
        for c, h_text in enumerate(headers):
            lbl = QLabel(h_text)
            lbl.setObjectName("GridHeaderLabel")
            grid.addWidget(lbl, 0, c)

        param_rows = [
            ("Turbidity", raw_wq.get("turbidity"), final_rwq.get("turbidity"), "NTU"),
            ("pH", raw_wq.get("ph"), final_rwq.get("pH") if "pH" in final_rwq else final_rwq.get("ph"), "—"),
            ("Conductivity", raw_wq.get("conductivity"), final_rwq.get("conductivity"), "µS/cm"),
            ("Temperature", raw_wq.get("temperature"), final_rwq.get("temperature"), "°C"),
            ("Alkalinity", raw_wq.get("alkalinity"), final_rwq.get("alkalinity"), "mg/L"),
        ]

        for r_idx, (name, raw_v, fin_v, unit) in enumerate(param_rows, start=1):
            n_lbl = QLabel(name)
            n_lbl.setObjectName("GridCellBold")
            r_lbl = QLabel(f"{float(raw_v):.2f}" if raw_v not in (None, "") else "--")
            r_lbl.setObjectName("GridCellNormal")
            f_lbl = QLabel(f"{float(fin_v):.2f}" if fin_v not in (None, "") else "--")
            f_lbl.setObjectName("GridCellBold")
            u_lbl = QLabel(unit)
            u_lbl.setObjectName("GridCellMuted")

            grid.addWidget(n_lbl, r_idx, 0)
            grid.addWidget(r_lbl, r_idx, 1)
            grid.addWidget(f_lbl, r_idx, 2)
            grid.addWidget(u_lbl, r_idx, 3)

        result_comparison_layout.addWidget(wq_card)
        body.addWidget(result_comparison_container)

        # 3. Validation Trials Breakdown


        trial_container = QFrame()
        trial_container.setObjectName('TrialContainer')
        trial_layout = QVBoxLayout(trial_container)

        trials_header = QLabel("VALIDATION TRIALS LOG")
        trials_header.setObjectName("ModalFieldLabel")

        trial_layout.addWidget(trials_header)

        for t in trials:
            t_card = QFrame()
            t_card.setObjectName("TrialLogRow")
            t_layout = QHBoxLayout(t_card)
            t_layout.setContentsMargins(12, 8, 12, 8)
            t_layout.setSpacing(10)

            t_rwq = t.get("resulting_water_quality", {})
            t_status = t.get("status", "pending")
            t_turb = t_rwq.get("turbidity")
            t_turb_str = f"{float(t_turb):.2f} NTU" if t_turb not in (None, "") else "--"

            info_lbl = QLabel(
                f"Trial {t.get('trial_no', '?')}   ·   "
                f"Applied: {float(t.get('applied_dosage', 0)):.2f} mg/L ({float(t.get('applied_volume', 0)):.2f} mL)   →   "
                f"Result: {t_turb_str}"
            )
            info_lbl.setObjectName("GridCellBold")

            t_badge = QLabel(t_status.upper())
            t_badge.setObjectName("StatusBadgeValid" if t_status == "passed" else "StatusBadgeFailed")

            t_layout.addWidget(info_lbl)
            t_layout.addStretch()
            t_layout.addWidget(t_badge)
            trial_layout.addWidget(t_card)

        # add the trial container to body
        body.addWidget(trial_container)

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

    @staticmethod
    def _format_ts(iso_str: str | None) -> str:
        if not iso_str:
            return "Pending"
        try:
            return datetime.fromisoformat(iso_str).strftime("%b %d, %Y at %I:%M %p")
        except ValueError:
            return iso_str