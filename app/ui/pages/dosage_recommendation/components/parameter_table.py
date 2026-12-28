
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
)

from app.utils.datetime_utils import format_datetime

TOP_ROW_PARAMS = [
    ("Turbidity", "turbidity", "NTU"),
    ("pH", "ph", "—"),
    ("Conductivity", "conductivity", "µS/cm"),
]

BOTTOM_ROW_PARAMS = [
    ("Temperature", "temperature", "°C"),
    ("Alkalinity", "alkalinity", "mg/L"),
]


class TelemetryCard(QFrame):
    """Individual bordered parameter box matching the Figma telemetry cards."""

    def __init__(self, label: str, unit: str, parent=None):
        super().__init__(parent)
        self.setObjectName("TelemetryCard")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)

        self.name_lbl = QLabel(label)
        self.name_lbl.setObjectName("TelemetryLabel")

        self.value_lbl = QLabel("--")
        self.value_lbl.setObjectName("TelemetryValueEmpty")

        self.unit_lbl = QLabel(unit)
        self.unit_lbl.setObjectName("TelemetryUnit")

        layout.addWidget(self.name_lbl)
        layout.addWidget(self.value_lbl)
        layout.addWidget(self.unit_lbl)

    def set_value(self, value: float | int | None) -> None:
        if value is None:
            self.value_lbl.setText("--")
            self.value_lbl.setObjectName("TelemetryValueEmpty")
        else:
            formatted = f"{value:.2f}" if isinstance(value, (float, int)) else str(value)
            self.value_lbl.setText(formatted)
            self.value_lbl.setObjectName("TelemetryValue")

        self.value_lbl.setProperty("longNumber", len(self.value_lbl.text()) > 6)
        self.value_lbl.style().unpolish(self.value_lbl)
        self.value_lbl.style().polish(self.value_lbl)


class ParameterTable(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("LeftTelemetryColumn")
        self._cards: dict[str, TelemetryCard] = {}
        self._setup_ui()

    def _setup_ui(self) -> None:
        # TAKEOVER THE REMAINING SPACE
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # 1. Top Black Sample ID & Status Bar
        status_bar = QFrame()
        status_bar.setObjectName("SampleStatusBar")
        status_bar.setFixedHeight(44)
        bar_layout = QHBoxLayout(status_bar)
        bar_layout.setContentsMargins(14, 0, 14, 0)
        bar_layout.setSpacing(6)

        id_prefix = QLabel("Sample ID:")
        id_prefix.setObjectName("SampleIdPrefix")

        self.sample_id_lbl = QLabel("Waiting for analysis")
        self.sample_id_lbl.setObjectName("SampleIdText")

        self.status_lbl = QLabel("Status: Ready")
        self.status_lbl.setObjectName("SampleStatusText")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        bar_layout.addWidget(id_prefix)
        bar_layout.addWidget(self.sample_id_lbl)
        bar_layout.addStretch()
        bar_layout.addWidget(self.status_lbl)
        root.addWidget(status_bar)

        # 2. Row 1: 3 Cards (Turbidity, pH, Conductivity)
        row1 = QHBoxLayout()
        row1.setSpacing(10)
        for label, key, unit in TOP_ROW_PARAMS:
            card = TelemetryCard(label, unit)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self._cards[key] = card
            row1.addWidget(card, stretch=1)

        root.addLayout(row1, stretch=1)

        # 3. Row 2: 2 Cards (Temperature, Alkalinity)
        row2 = QHBoxLayout()
        row2.setSpacing(10)
        for label, key, unit in BOTTOM_ROW_PARAMS:
            card = TelemetryCard(label, unit)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self._cards[key] = card
            row2.addWidget(card, stretch=1)

        root.addLayout(row2, stretch=1)

        # 4. Bottom Timestamp Caption
        self.timestamp_lbl = QLabel("Awaiting water analysis")
        self.timestamp_lbl.setObjectName("AnalyzedTimestamp")
        root.addWidget(self.timestamp_lbl)
        self._rows = (row1, row2)
        self._id_prefix = id_prefix
        self._compact = False

    def set_compact(self, compact: bool) -> None:
        """At narrow widths keep all five readings visible beside the dosage."""
        if compact == self._compact:
            return
        self._compact = compact
        direction = QBoxLayout.Direction
        self._id_prefix.setVisible(not compact)
        self.layout().setSpacing(4 if compact else 10)
        for i, row in enumerate(self._rows, start=1):
            row.setDirection(direction.TopToBottom if compact else direction.LeftToRight)
            row.setSpacing(4 if compact else 10)
            self.layout().setStretch(i, row.count() if compact else 1)
        for card in self._cards.values():
            layout = card.layout()
            layout.setDirection(direction.LeftToRight if compact else direction.TopToBottom)
            margins = (6, 2, 6, 2) if compact else (14, 10, 14, 10)
            layout.setContentsMargins(*margins)
            layout.setStretch(0, 1 if compact else 0)
        self.setProperty("compact", compact)
        for widget in self.findChildren(QLabel):
            widget.style().unpolish(widget)
            widget.style().polish(widget)
            widget.updateGeometry()

    def set_state(self, state: str, data: dict | None = None) -> None:

        self.timestamp_lbl.setToolTip("")

        if state == "idle":
            self.sample_id_lbl.setText("Waiting for analysis")
            self.status_lbl.setText("Status: Ready")
            self.timestamp_lbl.setText("Awaiting water analysis")
            for card in self._cards.values():
                card.set_value(None)

        elif state == "analyzing":
            self.sample_id_lbl.setText("Pending...")
            self.status_lbl.setText("Analyzing sample…")
            self.timestamp_lbl.setText("Simulating water analysis…")

        elif state == "complete" and data:
            self.sample_id_lbl.setText(data.get("sample_ref_number", "--"))
            self.status_lbl.setText("Analysis complete")

            wq = data.get("raw_water_quality", {})
            for key, card in self._cards.items():
                card.set_value(wq.get(key))

            analyzed = format_datetime(data.get("analyzed_at"),fallback="")

            if analyzed:
                self.timestamp_lbl.setText(f"Analyzed {analyzed}")
                self.timestamp_lbl.setToolTip("Philippine time (UTC+08:00)")
            else:
                self.timestamp_lbl.setText(
                    "Analysis time unavailable"
                )
