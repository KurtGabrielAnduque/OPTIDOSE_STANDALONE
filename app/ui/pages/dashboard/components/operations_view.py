from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
    QScrollArea,
    QScroller

)

from app.ui.pages.dashboard.components.dashboard_charts import TurbidityTrendChart
from app.utils.dashboard_computations import format_number, format_percent
from app.utils.treatment_utils import TURBIDITY_LIMIT, format_turbidity


class OperationsView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._kpi_values: dict[str, QLabel] = {}
        self._raw_cells: dict[str, tuple[QLabel, QLabel]] = {}
        self._setup_ui()

    def _setup_ui(self) -> None:

        # setup the outer layer to hold the scroll area
        outer_layout = QVBoxLayout(self)
        outer_layout.setObjectName('OperationsOuterLayer')
        outer_layout.setContentsMargins(0,0,0,0)
        outer_layout.setSpacing(0)

        scroll_area = QScrollArea()
        scroll_area.setObjectName("DashboardScrollArea")
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        # Enables kinetic touch/drag scrolling on the touchscreen
        QScroller.grabGesture(scroll_area.viewport(), QScroller.ScrollerGestureType.LeftMouseButtonGesture,)

        content_widget = QWidget()
        content_widget.setObjectName("ScrollContent")

        root = QVBoxLayout(content_widget)
        root.setObjectName("OperationsRootFrame")
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # 1. Top 4 KPI Cards Row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(8)

        kpi_specs = [
            ("totalSessions", "TOTAL SESSIONS", "", "Recorded treatment runs"),
            ("averageAppliedDose", "AVG APPLIED DOSE", "mg/L", "Latest completed session of OPTIDOSE"),
            ("turbidityComplianceRate", "PNSDW COMPLIANCE", "", f"Results ≤ {TURBIDITY_LIMIT:.2f} NTU"),
            ("averageTreatedTurbidity", "AVG FINAL TURBIDITY", "NTU", "Latest measured result"),
        ]
        for key, title, unit, desc in kpi_specs:
            card = self._build_kpi_card(key, title, unit, desc)
            kpi_row.addWidget(card, stretch=1)

        root.addLayout(kpi_row)

        # 2. Split Content: Turbidity Trend Chart (Left) + Raw Water Conditions (Right)
        split = QVBoxLayout()
        split.setSpacing(10)

        # Left Chart Card
        chart_card = QFrame()
        chart_card.setObjectName("AnalyticsCard")
        c_layout = QVBoxLayout(chart_card)
        c_layout.setContentsMargins(14, 12, 14, 10)
        c_layout.setSpacing(2)

        c_title = QLabel("Latest Treated Turbidity")
        c_title.setObjectName("CardTitle")
        c_sub = QLabel(
            f"Hover or tap a point to inspect sample details. Red dots exceed {TURBIDITY_LIMIT} NTU."
        )
        c_sub.setObjectName("CardSubtitle")

        self.trend_chart = TurbidityTrendChart()
        self.trend_chart.setMinimumHeight(230)

        c_layout.addWidget(c_title)
        c_layout.addWidget(c_sub)
        c_layout.addWidget(self.trend_chart, stretch=1)
        split.addWidget(chart_card, stretch=3)

        # Right Raw Water Conditions Card
        raw_card = QFrame()
        raw_card.setObjectName("AnalyticsCard")
        r_layout = QVBoxLayout(raw_card)
        r_layout.setContentsMargins(14, 12, 14, 12)
        r_layout.setSpacing(6)

        r_title = QLabel("Raw Water Conditions")
        r_title.setObjectName("CardTitle")
        r_sub = QLabel("Observed averages & min–max ranges")
        r_sub.setObjectName("CardSubtitle")
        r_layout.addWidget(r_title)
        r_layout.addWidget(r_sub)

        grid = QGridLayout()
        grid.setSpacing(6)

        # Apply column stretch to the outer grid
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)

        # Parameter header
        for col_idx, h_text in enumerate(["Parameter", "Avg", "Min–Max"]):
            h_lbl = QLabel(h_text)
            h_lbl.setObjectName("MiniTableHeader")

            if col_idx > 0:
                h_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)

            grid.addWidget(h_lbl, 0, col_idx)

            raw_specs = [
                ("turbidity", "Turbidity (NTU)"),
                ("ph", "pH"),
                ("conductivity", "Cond. (µS/cm)"),
                ("temperature", "Temp. (°C)"),
                ("alkalinity", "Alkalinity (mg/L)"),
            ]

        # Labels and values
        for row_idx, (key, label_text) in enumerate(raw_specs, start=1):
            labels_container = QFrame()
            labels_container.setObjectName("RowLabelContainer")

            labels_layout = QGridLayout(labels_container)
            labels_layout.setContentsMargins(0, 0, 0, 0)
            labels_layout.setSpacing(6)

            # Match the outer grid's column proportions
            labels_layout.setColumnStretch(0, 2)
            labels_layout.setColumnStretch(1, 1)
            labels_layout.setColumnStretch(2, 1)

            p_lbl = QLabel(label_text)
            p_lbl.setObjectName("MiniCellLabel")

            avg_lbl = QLabel("")
            avg_lbl.setObjectName("MiniCellBold")
            avg_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)

            rng_lbl = QLabel("")
            rng_lbl.setObjectName("MiniCellMuted")
            rng_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)

            self._raw_cells[key] = (avg_lbl, rng_lbl)

            labels_layout.addWidget(p_lbl, 0, 0)
            labels_layout.addWidget(avg_lbl, 0, 1)
            labels_layout.addWidget(rng_lbl, 0, 2)

            grid.addWidget(labels_container, row_idx, 0, 1, 3)


        r_layout.addLayout(grid)
        r_layout.addStretch()
        split.addWidget(raw_card, stretch=2)

        root.addLayout(split)
        root.addStretch()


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

    def update_metrics(self, operations: dict) -> None:
        kpis = operations["kpis"]
        self._kpi_values["totalSessions"].setText(format_number(kpis["totalSessions"], 0))
        self._kpi_values["averageAppliedDose"].setText(format_number(kpis["averageAppliedDose"]))
        self._kpi_values["turbidityComplianceRate"].setText(format_percent(kpis["turbidityComplianceRate"]))
        self._kpi_values["averageTreatedTurbidity"].setText(format_turbidity(kpis["averageTreatedTurbidity"]))

        self.trend_chart.set_data(operations["trendChart"])

        for param in operations["rawWaterConditions"]:
            cells = self._raw_cells.get(param["key"])
            if not cells:
                continue
            avg_lbl, rng_lbl = cells
            avg_lbl.setText(format_number(param["average"]))
            if param["min"] is None:
                rng_lbl.setText("—")
            else:
                rng_lbl.setText(f"{format_number(param['min'], 1)} – {format_number(param['max'], 1)}")