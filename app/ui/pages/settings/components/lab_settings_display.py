from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QAbstractScrollArea,
    QSizePolicy,
)
from app.ui.pages.settings.components.kpi_metric_box import KpiMetricBox

# import utilities
from app.ui.pages.settings.utilities.settings_utils import (
    calculate_stock_concentration,
    format_stock_concentration,
    calculate_available_dispensing_time,
    calculate_total_slow_mixing_duration,
    calculate_total_treatment_duration,
    format_duration,
)
class LabSettingsDisplay(QFrame):
    def __init__(self, active_settings: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("SettingsDisplayContainer")

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 6, 0)
        self._layout.setSpacing(14)

        self.render_settings(active_settings)

    def render_settings(self, cfg: dict) -> None:
        # Clear previous widgets when refreshing after modal save
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self._layout.addWidget(self._build_analysis_card(cfg["analysis_config"]))
        self._layout.addWidget(self._build_coagulation_card(cfg["coagulation_config"]))
        self._layout.addWidget(self._build_stock_solution_card(cfg["concentration_config"]))
        self._layout.addStretch()

    def _create_section_card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("SectionCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        header = QLabel(title)
        header.setObjectName("SectionTitle")
        layout.addWidget(header)
        return card, layout

    def _build_analysis_card(self, analysis: dict) -> QFrame:
        card, layout = self._create_section_card("Analysis Configuration")
        row = QHBoxLayout()
        row.setSpacing(12)

        row.addWidget(KpiMetricBox("Stirring Speed", analysis["stirring_speed"], "RPM", large=True))
        row.addWidget(KpiMetricBox("Stirring Duration", analysis["stirring_duration"], "sec", large=True))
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
        flash_row.addWidget(KpiMetricBox("Speed", coag["flash_mixing_speed"], "RPM", large=False))
        flash_row.addWidget(KpiMetricBox("Duration", coag["flash_mixing_duration"], "sec", large=False))
        flash_row.addWidget(KpiMetricBox("Dispense Start Time", coag["coagulant_dispense_timing"], "sec", large=False))
        layout.addLayout(flash_row)

        available_time = calculate_available_dispensing_time(coag["flash_mixing_duration"],coag["coagulant_dispense_timing"])
        remain_dispense_lbl = QLabel(f"Available Dispensing Time = {format_duration(available_time)}")
        remain_dispense_lbl.setObjectName("RemainingDispenseLabel")
        layout.addWidget(remain_dispense_lbl)
        layout.addWidget(remain_dispense_lbl)

        # Slow Mixing Sequence Table
        seq_lbl = QLabel("Slow Mixing Sequence")
        seq_lbl.setObjectName("SubSectionTitle")
        layout.addWidget(seq_lbl)

        sequences = coag.get("slow_mixing_configurations", [])
        table = QTableWidget(len(sequences), 3)
        table.setObjectName("SequenceTable")
        table.setHorizontalHeaderLabels(["Sequence No.", "Speed (RPM)", "Duration (sec)"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        for row_idx, step in enumerate(sequences):
            table.setRowHeight(row_idx, 36)

            item1 = QTableWidgetItem(f"Sequence {step['sequence_no']}")
            item2 = QTableWidgetItem(str(step["rpm"]))
            item3 = QTableWidgetItem(str(step["duration"]))

            item1.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item2.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item3.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            table.setItem(row_idx, 0, item1)
            table.setItem(row_idx, 1, item2)
            table.setItem(row_idx, 2, item3)

        # Auto-fit table height to rows so it never nests scrollbars
        table.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
        table.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)

        layout.addWidget(table)
        # total slow duration computation function
        total_slow_duration = calculate_total_slow_mixing_duration(sequences)
        total_slow_dur_lbl = QLabel(f"Total Slow Mixing Duration = {format_duration(total_slow_duration)}")
        total_slow_dur_lbl.setObjectName("TotalSlowDuration")
        layout.addWidget(total_slow_dur_lbl)
        layout.addWidget(total_slow_dur_lbl)

        # Settling Phase
        settling_lbl = QLabel("Settling Phase")
        settling_lbl.setObjectName("SubSectionTitle")
        layout.addWidget(settling_lbl)

        settling_row = QHBoxLayout()
        settling_row.addWidget(KpiMetricBox("Duration", format_duration(coag["settling_duration"]), "", large=False))
        settling_row.addStretch()
        layout.addLayout(settling_row)

        total_treatment_duration = calculate_total_treatment_duration(coag)
        overall_treatment_time = QLabel(f"Overall Treatment Duration = {format_duration(total_treatment_duration)}")
        overall_treatment_time.setObjectName("OverallTreatmentTime")
        layout.addWidget(overall_treatment_time)

        return card

    def _build_stock_solution_card(self, conc: dict) -> QFrame:
        card, layout = self._create_section_card("Stock Solution")
        row = QHBoxLayout()
        row.setSpacing(12)

        row.addWidget(KpiMetricBox("Final Stock Solution Volume", f'{conc["stock_solution_volume_l"]:.2f}', "L", large=True))
        row.addWidget(KpiMetricBox("Aluminum Sulfate Mass", f'{conc["alum_mass_g"]:.2f}', "g", large=True))
        layout.addLayout(row)

        stock_concentration = calculate_stock_concentration(stock_solution_volume_l=conc["stock_solution_volume_l"],alum_mass_g=conc["alum_mass_g"])
        stock_concentration_lbl = QLabel(f"Calculated Stock Solution Concentration = "f"{format_stock_concentration(stock_concentration)}")
        stock_concentration_lbl.setObjectName("StockConcentration")
        layout.addWidget(stock_concentration_lbl)

        return card