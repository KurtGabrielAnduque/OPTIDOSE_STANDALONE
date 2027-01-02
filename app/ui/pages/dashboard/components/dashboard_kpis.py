"""Shared Dashboard cards that reflow with the available viewport width."""

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout


class DashboardKpis(QGridLayout):
    def __init__(self, viewport, specs):
        super().__init__()
        self.setSpacing(8)
        self._viewport = viewport
        self._columns = 0
        self._cards = []
        self.values = {}
        self.captions = {}
        for key, title, unit in specs:
            card = QFrame()
            card.setObjectName("KpiStatCard")
            layout = QVBoxLayout(card)
            layout.setContentsMargins(12, 10, 12, 10)
            layout.setSpacing(3)

            heading = QLabel(title)
            heading.setObjectName("KpiEyebrow")
            heading.setWordWrap(True)
            layout.addWidget(heading)

            row = QHBoxLayout()
            row.setSpacing(4)
            value = QLabel("—")
            value.setObjectName("KpiBigValue")
            self.values[key] = value
            row.addWidget(value)
            if unit:
                suffix = QLabel(unit)
                suffix.setObjectName("KpiUnitText")
                suffix.setAlignment(Qt.AlignmentFlag.AlignBottom)
                row.addWidget(suffix)
            row.addStretch()
            layout.addLayout(row)

            caption = QLabel()
            caption.setObjectName("KpiFootDesc")
            caption.setWordWrap(True)
            self.captions[key] = caption
            layout.addWidget(caption)
            self._cards.append(card)

        self.reflow()
        viewport.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize and obj is self._viewport:
            self.reflow()
        return super().eventFilter(obj, event)

    def reflow(self):
        # Measure the current labels so wide fallback fonts can use another row.
        width = self._viewport.width()
        minimum = max(146, *(card.minimumSizeHint().width() for card in self._cards))
        columns = len(self._cards)
        if columns * minimum + (columns - 1) * self.spacing() > width:
            columns = 2 if columns == 4 and width >= 2 * minimum + self.spacing() else 1
        if columns == self._columns:
            return
        self._columns = columns
        while self.count():
            self.takeAt(0)
        for index, card in enumerate(self._cards):
            self.addWidget(card, index // columns, index % columns)
