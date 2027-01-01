import math
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from app.utils.treatment_utils import TURBIDITY_LIMIT, format_turbidity
from app.utils.dashboard_computations import (
    format_measurement,
    format_signed_number,
)


class _BaseLineChart(QWidget):
    def __init__(self, y_unit: str, empty_text: str, parent=None):
        super().__init__(parent)
        self._y_unit = y_unit
        self._empty_text = empty_text
        self._rows: list[dict] = []
        self._point_coords: list[tuple[QPointF, dict]] = []
        self._hovered_idx: int | None = None
        self.setMouseTracking(True)
        self.setMinimumHeight(195)

    def set_data(self, rows: list[dict]) -> None:
        self._rows = list(rows)
        self._hovered_idx = None
        self.update()

    def _plot_rect(self) -> QRectF:
        return QRectF(46, 22, max(40, self.width() - 64), max(40, self.height() - 52))

    def _draw_grid_and_axes(self, painter: QPainter, plot: QRectF, y_max: float) -> None:
        grid_pen = QPen(QColor("#E4E4E7"), 1, Qt.PenStyle.DashLine)
        label_font = QFont("Segoe UI", 8)
        painter.setFont(label_font)

        steps = 4
        for i in range(steps + 1):
            frac = i / steps
            y = plot.bottom() - frac * plot.height()
            val = frac * y_max

            painter.setPen(grid_pen)
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))

            painter.setPen(QColor("#71717A"))
            painter.drawText(
                QRectF(0, y - 8, plot.left() - 6, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{val:.0f}",
            )

        # Y-axis unit tag
        painter.setPen(QColor("#52525B"))
        painter.drawText(QRectF(4, 2, 42, 16), Qt.AlignmentFlag.AlignCenter, self._y_unit)

        # X-axis sample labels
        n = len(self._rows)
        if n == 0:
            return
        step = max(1, math.ceil(n / 6))
        for idx, row in enumerate(self._rows):
            if idx % step != 0 and idx != n - 1:
                continue
            x = self._x_for_index(idx, n, plot)
            painter.setPen(QColor("#71717A"))
            painter.drawText(
                QRectF(x - 28, plot.bottom() + 6, 56, 18),
                Qt.AlignmentFlag.AlignCenter,
                row.get("sampleLabel", ""),
            )

    @staticmethod
    def _x_for_index(idx: int, count: int, plot: QRectF) -> float:
        if count <= 1:
            return plot.center().x()
        return plot.left() + (idx / (count - 1)) * plot.width()

    def mouseMoveEvent(self, event) -> None:
        if not self._point_coords:
            return
        pos = event.position()
        closest_idx = None
        closest_dist = 24.0

        for idx, (pt, _row) in enumerate(self._point_coords):
            dist = math.hypot(pt.x() - pos.x(), pt.y() - pos.y())
            if dist < closest_dist:
                closest_dist = dist
                closest_idx = idx

        if closest_idx != self._hovered_idx:
            self._hovered_idx = closest_idx
            self.update()

        if closest_idx is not None:
            _pt, row = self._point_coords[closest_idx]
            QToolTip.showText(event.globalPosition().toPoint(), self._format_tooltip(row), self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, event) -> None:
        self._hovered_idx = None
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)

    def _format_tooltip(self, row: dict) -> str:
        return row.get("sampleId", "")


class TurbidityTrendChart(_BaseLineChart):
    """Latest Treated Turbidity trend with the treatment target reference line."""

    def __init__(self, parent=None):
        super().__init__(y_unit="NTU", empty_text="No treated turbidity results available.", parent=parent)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        values = [r["treatedNTU"] for r in self._rows if r.get("treatedNTU") is not None]
        if not values:
            painter.setPen(QColor("#71717A"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._empty_text)
            return

        y_max = max(max(values) * 1.15, TURBIDITY_LIMIT * 1.4, 10.0)
        plot = self._plot_rect()
        self._draw_grid_and_axes(painter, plot, y_max)

        # Treatment target reference line
        limit_y = plot.bottom() - (TURBIDITY_LIMIT / y_max) * plot.height()
        limit_pen = QPen(QColor("#D97706"), 1.5, Qt.PenStyle.DashLine)
        painter.setPen(limit_pen)
        painter.drawLine(QPointF(plot.left(), limit_y), QPointF(plot.right(), limit_y))

        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QColor("#B45309"))
        painter.drawText(
            QRectF(plot.right() - 88, limit_y - 16, 86, 14),
            Qt.AlignmentFlag.AlignRight,
            f"{TURBIDITY_LIMIT} NTU limit",
        )

        # Trend line + points
        n = len(self._rows)
        self._point_coords = []
        path = QPainterPath()
        started = False

        for idx, row in enumerate(self._rows):
            val = row.get("treatedNTU")
            if val is None:
                started = False
                continue
            pt = QPointF(
                self._x_for_index(idx, n, plot),
                plot.bottom() - (val / y_max) * plot.height(),
            )
            self._point_coords.append((pt, row))
            if not started:
                path.moveTo(pt)
                started = True
            else:
                path.lineTo(pt)

        painter.setPen(QPen(QColor("#09090B"), 2.0))
        painter.drawPath(path)

        for p_idx, (pt, row) in enumerate(self._point_coords):
            is_fail = row.get("result", {}).get("tone") == "fail"
            radius = 5.5 if p_idx == self._hovered_idx else 4.0
            painter.setPen(QPen(QColor("#FFFFFF"), 1.5))
            painter.setBrush(QColor("#DC2626") if is_fail else QColor("#09090B"))
            painter.drawEllipse(pt, radius, radius)

    def _format_tooltip(self, row: dict) -> str:
        return (
            f"<b>{row['sampleId']}</b> ({row['startLabel']})<br>"
            f"Raw Turbidity: <b>{format_measurement(row['rawNTU'], 'NTU')}</b><br>"
            f"Treated Turbidity: <b>{format_turbidity(row['treatedNTU'], with_unit=True)}</b><br>"
            f"Applied Dose: <b>{format_measurement(row['appliedDose'], 'mg/L')}</b> "
            f"(Trial {row['latestTrialNo'] or '—'})"
        )


class DoseComparisonChart(_BaseLineChart):
    """Predicted vs. Validated Dosage dual-line chart."""

    def __init__(self, parent=None):
        super().__init__(y_unit="mg/L", empty_text="No dosage comparison data available.", parent=parent)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        all_doses = [
            v
            for r in self._rows
            for v in (r.get("predictedDose"), r.get("validatedDose"))
            if v is not None
        ]
        if not all_doses:
            painter.setPen(QColor("#71717A"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._empty_text)
            return

        y_max = max(max(all_doses) * 1.18, 10.0)
        plot = self._plot_rect()
        self._draw_grid_and_axes(painter, plot, y_max)

        # Inline Legend (top right)
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#71717A"), 1.8, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(plot.right() - 190, 10), QPointF(plot.right() - 172, 10))
        painter.setPen(QColor("#52525B"))
        painter.drawText(QRectF(plot.right() - 168, 2, 74, 16), Qt.AlignmentFlag.AlignLeft, "Predicted")

        painter.setPen(QPen(QColor("#059669"), 2.0))
        painter.drawLine(QPointF(plot.right() - 90, 10), QPointF(plot.right() - 72, 10))
        painter.setPen(QColor("#065F46"))
        painter.drawText(QRectF(plot.right() - 68, 2, 68, 16), Qt.AlignmentFlag.AlignLeft, "Validated")

        n = len(self._rows)
        self._point_coords = []

        # Series 1: Predicted Dose (Dashed Zinc Line)
        pred_path = QPainterPath()
        pred_pts = []
        started = False
        for idx, row in enumerate(self._rows):
            val = row.get("predictedDose")
            if val is None:
                started = False
                continue
            pt = QPointF(
                self._x_for_index(idx, n, plot),
                plot.bottom() - (val / y_max) * plot.height(),
            )
            pred_pts.append(pt)
            self._point_coords.append((pt, row))
            if not started:
                pred_path.moveTo(pt)
                started = True
            else:
                pred_path.lineTo(pt)

        painter.setPen(QPen(QColor("#71717A"), 1.8, Qt.PenStyle.DashLine))
        painter.drawPath(pred_path)
        for pt in pred_pts:
            painter.setPen(QPen(QColor("#FFFFFF"), 1.2))
            painter.setBrush(QColor("#71717A"))
            painter.drawEllipse(pt, 3.2, 3.2)

        # Series 2: Validated Dose (Solid Emerald Line — breaks on None)
        val_path = QPainterPath()
        val_pts = []
        started = False
        for idx, row in enumerate(self._rows):
            val = row.get("validatedDose")
            if val is None:
                started = False
                continue
            pt = QPointF(
                self._x_for_index(idx, n, plot),
                plot.bottom() - (val / y_max) * plot.height(),
            )
            val_pts.append(pt)
            self._point_coords.append((pt, row))
            if not started:
                val_path.moveTo(pt)
                started = True
            else:
                val_path.lineTo(pt)

        painter.setPen(QPen(QColor("#059669"), 2.2))
        painter.drawPath(val_path)
        for pt in val_pts:
            painter.setPen(QPen(QColor("#FFFFFF"), 1.5))
            painter.setBrush(QColor("#059669"))
            painter.drawEllipse(pt, 4.0, 4.0)

    def _format_tooltip(self, row: dict) -> str:
        offset = row.get("doseOffset")
        offset_str = "—" if offset is None else f"{format_signed_number(offset)} mg/L"
        return (
            f"<b>{row['sampleId']}</b><br>"
            f"Predicted Dose: <b>{format_measurement(row['predictedDose'], 'mg/L')}</b><br>"
            f"Validated Dose: <b>{format_measurement(row['validatedDose'], 'mg/L')}</b><br>"
            f"Dose Offset: <b>{offset_str}</b>"
        )