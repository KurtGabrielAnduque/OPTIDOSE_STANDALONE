from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
    QScroller,
    QScrollArea
)

from app.ui.pages.dashboard.components.dashboard_charts import DoseComparisonChart
from app.utils.dashboard_computations import (
    TURBIDITY_GROUPS,
    format_number,
    format_percent,
    format_signed_number,
)


class ModelPerformanceView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._kpi_values: dict[str, QLabel] = {}
        self._group_cells: dict[str, tuple[QLabel, QLabel, QLabel, QLabel]] = {}
        self._setup_ui()

    def _setup_ui(self) -> None:

        # create the out layout to hold the scrolling content
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0,0,0,0)
        outer_layout.setSpacing(0)
    
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True) # let child object become resizable
        scroll_area.setFrameShape(QFrame.Shape.NoFrame) # remove the default frame created in scroll area
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff) # disable the scroll bar

        QScroller.grabGesture(scroll_area.viewport(), QScroller.ScrollerGestureType.LeftMouseButtonGesture)

        content_widget = QWidget()
        content_widget.setObjectName('ModelPerformanceScrollContent')


        root = QVBoxLayout(content_widget)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # 1. Top 3 KPI Cards
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(8)

        kpi_specs = [
            ("firstTrialPassRate", "FIRST-TRIAL PASS RATE", "", "Success rate of OPTIDOSE Mahine Learning \nmodel in finding optimal dose"),
            ("averageDoseDifference", "AVG DOSE DIFFERENCE", "mg/L", "Mean |actual − predicted|"),
            ("averageTrialsPerSession", "AVG TRIALS / SESSION", "trials", "Model trial + retest trials"),
        ]
        for key, title, unit, desc in kpi_specs:
            kpi_row.addWidget(self._build_kpi_card(key, title, unit, desc), stretch=1)

        root.addLayout(kpi_row)

        # 2. Split Content: Dose Comparison Chart (Left) + Turbidity Bucket Table (Right)
        split = QVBoxLayout()
        split.setSpacing(10)

        chart_card = QFrame()
        chart_card.setObjectName("AnalyticsCard")
        c_layout = QVBoxLayout(chart_card)
        c_layout.setContentsMargins(14, 12, 14, 10)
        c_layout.setSpacing(2)

        c_title = QLabel("Predicted vs. Validated Dose")
        c_title.setObjectName("CardTitle")
        c_sub = QLabel("Gaps in the green line indicate unvalidated sessions.")
        c_sub.setObjectName("CardSubtitle")

        self.dose_chart = DoseComparisonChart()
        self.dose_chart.setMaximumHeight(230)

        c_layout.addWidget(c_title)
        c_layout.addWidget(c_sub)
        c_layout.addWidget(self.dose_chart, stretch=1)
        split.addWidget(chart_card, stretch=1)

        # Right: Model Performance by Raw Turbidity
        bucket_card = QFrame()
        bucket_card.setObjectName("AnalyticsCard")
        b_layout = QVBoxLayout(bucket_card)
        b_layout.setContentsMargins(14, 12, 14, 12)
        b_layout.setSpacing(8)

        b_title = QLabel("Performance by Raw Turbidity")
        b_title.setObjectName("CardTitle")
        b_sub = QLabel("Outcomes segmented by raw water turbidity range")
        b_sub.setObjectName("CardSubtitle")
        b_layout.addWidget(b_title)
        b_layout.addWidget(b_sub)

        grid = QGridLayout()
        grid.setSpacing(8)

        # Apply column stretch to the outer grid
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        grid.setColumnStretch(3, 1)
        grid.setColumnStretch(4, 1)


        headers = ["Turbidity Range", "Runs", "1st Pass", "Extra Trials", "Dose Offset"]
        for c_idx, h_text in enumerate(headers):
            lbl = QLabel(h_text)
            lbl.setObjectName("MiniTableHeader")
            if c_idx > 0:
                lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
            grid.addWidget(lbl, 0, c_idx)

        for r_idx, group in enumerate(TURBIDITY_GROUPS, start=1):

            row_container = QFrame()
            row_container.setObjectName("RowContainer")


            row_container_layout = QGridLayout(row_container)
            row_container_layout.setContentsMargins(0, 0, 0, 0)
            row_container_layout.setSpacing(6)

            # Match the outer grid's column proportions
            row_container_layout.setColumnStretch(0, 2)
            row_container_layout.setColumnStretch(1, 1)
            row_container_layout.setColumnStretch(2, 1)
            row_container_layout.setColumnStretch(3, 1)
            row_container_layout.setColumnStretch(4, 1)

            g_label = group["label"]
            name_lbl = QLabel(g_label)
            name_lbl.setObjectName("MiniCellBold")

            runs_lbl = QLabel("0")
            runs_lbl.setObjectName("MiniCellLabel")
            runs_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)

            pass_lbl = QLabel("")
            pass_lbl.setObjectName("MiniCellLabel")
            pass_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)

            extra_lbl = QLabel("")
            extra_lbl.setObjectName("MiniCellLabel")
            extra_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)

            offset_lbl = QLabel("")
            offset_lbl.setObjectName("MiniCellBold")
            offset_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)

            self._group_cells[g_label] = (runs_lbl, pass_lbl, extra_lbl, offset_lbl)
            row_container_layout.addWidget(name_lbl, 0, 0)
            row_container_layout.addWidget(runs_lbl, 0, 1)
            row_container_layout.addWidget(pass_lbl, 0, 2)
            row_container_layout.addWidget(extra_lbl, 0, 3)
            row_container_layout.addWidget(offset_lbl, 0, 4)

            grid.addWidget(row_container, r_idx, 0, 1, 5)

        b_layout.addLayout(grid)
        b_layout.addStretch()

        note_lbl = QLabel(
                        "Dose offset represents the difference between the validated (actual) "
                        "dosage and the model-predicted dosage.\n"
                        "Dose offset = validated dose − predicted dose "
                        "(+ indicates a higher actual dose; − indicates a lower actual dose)."
                    )
        
        note_lbl.setObjectName("CardSubtitle")
        note_lbl.setWordWrap(True)
        b_layout.addWidget(note_lbl)


        split.addWidget(bucket_card, stretch=1)

        root.addLayout(split)

        scroll_area.setWidget(content_widget)
        outer_layout.addWidget(scroll_area)


    def _build_kpi_card(self, key: str, title: str, unit: str, desc: str) -> QFrame:
        card = QFrame()
        card.setObjectName("KpiStatCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(2)

        t_lbl = QLabel(title)
        t_lbl.setObjectName("KpiEyebrow")

        val_row = QHBoxLayout()
        val_row.setSpacing(4)
        v_lbl = QLabel("—")
        v_lbl.setObjectName("KpiBigValue")
        self._kpi_values[key] = v_lbl
        val_row.addWidget(v_lbl)

        if unit:
            u_lbl = QLabel(unit)
            u_lbl.setObjectName("KpiUnitText")
            u_lbl.setAlignment(Qt.AlignmentFlag.AlignBottom)
            val_row.addWidget(u_lbl)
        val_row.addStretch()

        d_lbl = QLabel(desc)
        d_lbl.setObjectName("KpiFootDesc")

        layout.addWidget(t_lbl)
        layout.addLayout(val_row)
        layout.addWidget(d_lbl)
        return card

    def update_metrics(self, model: dict) -> None:
        kpis = model["kpis"]
        self._kpi_values["firstTrialPassRate"].setText(format_percent(kpis["firstTrialPassRate"]))
        self._kpi_values["averageDoseDifference"].setText(format_number(kpis["averageDoseDifference"]))
        self._kpi_values["averageTrialsPerSession"].setText(format_number(kpis["averageTrialsPerSession"]))

        self.dose_chart.set_data(model["doseChart"])

        for group in model["turbidityGroups"]:
            cells = self._group_cells.get(group["label"])
            if not cells:
                continue
            runs_lbl, pass_lbl, extra_lbl, offset_lbl = cells
            runs_lbl.setText(format_number(group["sessionCount"], 0))
            pass_lbl.setText(format_percent(group["firstTrialPassRate"]))
            extra_lbl.setText(format_number(group["averageAdditionalTrials"]))
            offset_lbl.setText(format_signed_number(group["averageDoseOffset"]))