"""Reusable visual components with an instrumentation / control-room feel."""

from __future__ import annotations

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import theme


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")


class SubCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SubCard")


class SectionTitle(QLabel):
    def __init__(self, text: str, parent=None):
        super().__init__(text.upper(), parent)
        self.setObjectName("SectionTitle")


class MonoLabel(QLabel):
    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setObjectName("Mono")
        font = QFont(theme.MONO, 10)
        self.setFont(font)


class MutedLabel(QLabel):
    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setObjectName("Muted")
        self.setWordWrap(True)


class Pill(QLabel):
    COLORS = {
        "draft": theme.DIM,
        "scheduled": theme.CYAN,
        "active": theme.GREEN,
        "completed": theme.MUTED,
        "cancelled": theme.RED,
        "pending_review": theme.AMBER,
        "approved": theme.GREEN,
        "rejected": theme.RED,
        "open": theme.CYAN,
        "submitted": theme.AMBER,
        "expired": theme.DIM,
        "info": theme.CYAN,
    }

    def __init__(self, text: str, kind: str = "info", parent=None):
        super().__init__(text.upper().replace("_", " "), parent)
        self.setAlignment(Qt.AlignCenter)
        self.set_kind(kind)

    def set_kind(self, kind: str) -> None:
        color = self.COLORS.get(kind, theme.MUTED)
        self.setStyleSheet(
            f"color: {color}; border: 1px solid {color}; border-radius: 3px;"
            f"padding: 2px 8px; font-size: 9px; font-weight: 700; letter-spacing: 1px;"
        )


class StatCard(QFrame):
    def __init__(self, caption: str, accent: str = theme.ACCENT, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.accent = accent
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(2)

        self.caption = QLabel(caption.upper())
        self.caption.setStyleSheet(
            f"color: {theme.MUTED}; font-size: 9px; font-weight: 700; letter-spacing: 1.5px;"
        )
        self.value = QLabel("0")
        self.value.setStyleSheet(
            f"color: {theme.TEXT}; font-family: '{theme.MONO}'; font-size: 26px; font-weight: 600;"
        )
        self.sub = QLabel("—")
        self.sub.setStyleSheet(f"color: {theme.DIM}; font-size: 9px;")

        layout.addWidget(self.caption)
        layout.addWidget(self.value)
        layout.addWidget(self.sub)
        self.setMinimumHeight(96)

    def set_value(self, value, sub: str | None = None) -> None:
        self.value.setText(str(value))
        if sub is not None:
            self.sub.setText(sub)

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(0, 0, 4, self.height(), QColor(self.accent))


class ArcGauge(QWidget):
    """Circular countdown gauge drawn with QPainter."""

    def __init__(self, parent=None, caption: str = "TIME LEFT"):
        super().__init__(parent)
        self._fraction = 0.0
        self._title = "--:--:--"
        self._caption = caption
        self._sub = ""
        self.setMinimumSize(190, 190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_data(self, fraction: float, title: str, sub: str = "") -> None:
        self._fraction = max(0.0, min(1.0, fraction))
        self._title = title
        self._sub = sub
        self.update()

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - 18
        rect = QRectF(
            (self.width() - side) / 2,
            (self.height() - side) / 2,
            side,
            side,
        )

        painter.setPen(QPen(QColor(theme.BORDER), 9, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(rect, 0, 360 * 16)

        color = theme.ACCENT
        if self._fraction < 0.15:
            color = theme.RED
        elif self._fraction < 0.35:
            color = theme.AMBER
        painter.setPen(QPen(QColor(color), 9, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(rect, 90 * 16, -int(360 * 16 * self._fraction))

        painter.setPen(QColor(theme.TEXT))
        font = QFont(theme.MONO, 18)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.drawText(rect.adjusted(0, -10, 0, -10), Qt.AlignCenter, self._title)

        painter.setPen(QColor(theme.MUTED))
        painter.setFont(QFont(theme.BODY, 8, QFont.Bold))
        painter.drawText(
            rect.adjusted(0, 34, 0, 34),
            Qt.AlignCenter,
            self._caption.upper(),
        )
        if self._sub:
            painter.setPen(QColor(theme.DIM))
            painter.setFont(QFont(theme.MONO, 8))
            painter.drawText(rect.adjusted(0, 56, 0, 56), Qt.AlignCenter, self._sub)


class GridPanel(QFrame):
    """Panel that paints a faint engineering grid and corner brackets."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        grid = QColor(theme.BORDER)
        grid.setAlpha(90)
        painter.setPen(QPen(grid, 1))
        step = 28
        for x in range(step, self.width(), step):
            painter.drawLine(x, 0, x, self.height())
        for y in range(step, self.height(), step):
            painter.drawLine(0, y, self.width(), y)

        painter.setPen(QPen(QColor(theme.ACCENT), 1))
        size = 12
        m = 6
        for x, y, dx, dy in (
            (m, m, 1, 1),
            (self.width() - m, m, -1, 1),
            (m, self.height() - m, 1, -1),
            (self.width() - m, self.height() - m, -1, -1),
        ):
            painter.drawLine(x, y, x + dx * size, y)
            painter.drawLine(x, y, x, y + dy * size)


class Divider(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setStyleSheet(f"background: {theme.BORDER};")


def row(*widgets, spacing: int = 8, stretch_last: bool = False) -> QWidget:
    container = QWidget()
    layout = QHBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    for widget in widgets:
        layout.addWidget(widget)
    if stretch_last:
        layout.addStretch(1)
    return container


def labelled(label: str, widget: QWidget) -> QWidget:
    container = QWidget()
    layout = QVBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    caption = QLabel(label.upper())
    caption.setStyleSheet(
        f"color: {theme.MUTED}; font-size: 9px; font-weight: 700; letter-spacing: 1px;"
    )
    layout.addWidget(caption)
    layout.addWidget(widget)
    return container
