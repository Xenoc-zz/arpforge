"""Phase 1 UI primitives for the ArpIDE redesign.

Small, reusable, engine-import-free widgets built on the theme tokens:

* ``Knob`` — 270° arc performance knob (normalized 0..1, optional automation
  badge, keyboard/drag accessible).
* ``SegmentedControl`` — mutually-exclusive button group.
* ``ValueLabel`` — tabular-monospace value readout.
* ``Chip`` / ``Pill`` — compact badges.
* ``Toggle`` — checkable on/off switch.
* ``StatusDot`` — coloured status dot (always paired with text elsewhere).
* ``SectionHeader`` + ``CollapsibleSection`` — chevron disclosure with an
  animated ease-out.

None of these import the engine (``live.py`` / ``parameters.py``); they expose
plain Qt signals/slots so controllers can bind them later.
"""
from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, Signal,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget,
)

from .theme import COLORS

_ACCENT = COLORS["accent"]
_TEXT = COLORS["text"]
_TEXT_MUTED = COLORS["text_muted"]
_BORDER = COLORS["border"]
_SURFACE = COLORS["surface"]
_SURFACE_2 = COLORS["surface_2"]
_BG_1 = COLORS["bg_1"]


# ---------------------------------------------------------------------------
class Knob(QWidget):
    """A 270° arc knob with a label, mono value readout and optional badge.

    The value is normalized 0..1; ``set_range(lo, hi)`` only affects the
    displayed value. Drag vertically or use the arrow keys to change it.
    """

    valueChanged = Signal(float)  # normalized 0..1

    def __init__(self, label: str = "", parent=None):
        super().__init__(parent)
        self._value = 0.5
        self._label = label
        self._lo = 0.0
        self._hi = 1.0
        self._badge = ""          # "", "A" (automation), "EXP" (armed)
        self._drag_origin = None
        self._drag_value = 0.0
        self.setMinimumSize(52, 78)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    # ---- API -------------------------------------------------------------
    def set_range(self, lo: float, hi: float) -> None:
        self._lo, self._hi = lo, hi
        self.update()

    def set_value(self, v: float) -> None:
        self._value = max(0.0, min(1.0, float(v)))
        self.update()

    def value(self) -> float:
        return self._value

    def set_badge(self, badge: str) -> None:
        self._badge = badge
        self.update()

    def set_label(self, label: str) -> None:
        self._label = label
        self.update()

    def _display_value(self) -> float:
        return self._lo + (self._hi - self._lo) * self._value

    # ---- interaction -----------------------------------------------------
    def _emit(self) -> None:
        self.valueChanged.emit(self._value)
        self.update()

    def mousePressEvent(self, event):
        self._drag_origin = event.position().y()
        self._drag_value = self._value

    def mouseMoveEvent(self, event):
        if self._drag_origin is None:
            return
        dy = self._drag_origin - event.position().y()
        self._value = max(0.0, min(1.0, self._drag_value + dy / 140.0))
        self._emit()

    def mouseReleaseEvent(self, event):
        self._drag_origin = None

    def keyPressEvent(self, event):
        k = event.key()
        if k in (Qt.Key.Key_Up, Qt.Key.Key_Right):
            self._value = min(1.0, self._value + 0.05)
            self._emit()
        elif k in (Qt.Key.Key_Down, Qt.Key.Key_Left):
            self._value = max(0.0, self._value - 0.05)
            self._emit()
        else:
            super().keyPressEvent(event)

    def wheelEvent(self, event):
        self._value = max(0.0, min(1.0, self._value + (0.03 if event.angleDelta().y() > 0 else -0.03)))
        self._emit()

    # ---- painting --------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        size = min(w, h - 20)
        rect = QRectF((w - size) / 2.0, 2.0, size, size).adjusted(7, 7, -7, -7)

        # background arc
        pen_bg = QPen(QColor(_SURFACE_2), 5)
        pen_bg.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen_bg)
        p.drawArc(rect, 135 * 16, -270 * 16)

        # value arc
        pen_val = QPen(QColor(_ACCENT), 5)
        pen_val.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen_val)
        p.drawArc(rect, 135 * 16, -int(self._value * 270 * 16))

        # pointer
        cx, cy = rect.center().x(), rect.center().y()
        r = rect.width() / 2.0 - 7
        ang = math.radians(135 + self._value * 270)
        px, py = cx + r * math.sin(ang), cy - r * math.cos(ang)
        p.setPen(QPen(QColor(_TEXT), 2))
        p.drawLine(QPointF(cx, cy), QPointF(px, py))

        # badge (top-left)
        if self._badge:
            p.setPen(QPen(QColor(_ACCENT)))
            f = QFont()
            f.setPixelSize(9)
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(0, 0, w, 12), Qt.AlignCenter, self._badge)

        # value (mono) + label (below)
        vf = QFont("monospace")
        vf.setPixelSize(10)
        p.setPen(QPen(QColor(_TEXT)))
        p.setFont(vf)
        p.drawText(QRectF(0, size + 2, w, 14), Qt.AlignCenter, self._fmt())
        lf = QFont()
        lf.setPixelSize(10)
        p.setPen(QPen(QColor(_TEXT_MUTED)))
        p.setFont(lf)
        p.drawText(QRectF(0, size + 15, w, 12), Qt.AlignCenter, self._label)
        p.end()

    def _fmt(self) -> str:
        v = self._display_value()
        if abs(v - round(v)) < 1e-9:
            return str(int(round(v)))
        return f"{v:.2f}"


# ---------------------------------------------------------------------------
class SegmentedControl(QWidget):
    """A row of mutually-exclusive buttons. Emits the chosen option."""

    valueChanged = Signal(str)

    def __init__(self, options: list[str], parent=None):
        super().__init__(parent)
        self._buttons: list[QPushButton] = []
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for i, opt in enumerate(options):
            b = QPushButton(opt)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, o=opt: self.valueChanged.emit(o))
            self._group.addButton(b, i)
            self._buttons.append(b)
            lay.addWidget(b)
        if self._buttons:
            self._buttons[0].setChecked(True)

    def set_current(self, option: str) -> None:
        for b in self._buttons:
            if b.text() == option:
                b.setChecked(True)
                return

    def current(self) -> str:
        for b in self._buttons:
            if b.isChecked():
                return b.text()
        return ""


# ---------------------------------------------------------------------------
class ValueLabel(QLabel):
    """A tabular-monospace value readout."""

    def __init__(self, text: str = "—", parent=None):
        super().__init__(text, parent)
        f = QFont("monospace")
        f.setPixelSize(11)
        self.setFont(f)


# ---------------------------------------------------------------------------
class Chip(QLabel):
    """A small rounded badge (e.g. 'CC 11', 'EXP', 'BUILD')."""

    def __init__(self, text: str = "", accent: bool = False, parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            f"background: {_SURFACE_2}; color: {_ACCENT if accent else _TEXT_MUTED};"
            f"border: 1px solid {_BORDER}; border-radius: 8px; padding: 1px 7px;"
            f"font-size: 10px;")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)


class Pill(QLabel):
    """A status pill (coloured text on a tinted background)."""

    def __init__(self, text: str = "", color: str = _TEXT_MUTED, parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._set(color)

    def set_color(self, color: str) -> None:
        self._set(color)

    def _set(self, color: str) -> None:
        self.setStyleSheet(
            f"color: {color}; background: {_BG_1};"
            f"border: 1px solid {_BORDER}; border-radius: 9px; padding: 1px 8px;"
            f"font-size: 10px;")


# ---------------------------------------------------------------------------
class Toggle(QCheckBox):
    """A labelled on/off toggle."""

    def __init__(self, label: str = "", parent=None):
        super().__init__(label, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class StatusDot(QWidget):
    """A coloured status dot. Always pair it with a text label."""

    def __init__(self, color: str = _TEXT_MUTED, parent=None):
        super().__init__(parent)
        self._color = color
        self.setFixedSize(8, 8)

    def set_color(self, color: str) -> None:
        self._color = color
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self._color))
        p.drawEllipse(QRectF(0, 0, self.width(), self.height()))
        p.end()


# ---------------------------------------------------------------------------
class SectionHeader(QPushButton):
    """A clickable section header with a chevron."""

    toggled = Signal(bool)

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._section_text = text
        self.setCheckable(True)
        self.setChecked(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._chevron = "▾"
        self.toggled.connect(self._update_text)
        self._update_text(True)
        self.setStyleSheet(
            f"QPushButton {{ text-align: left; background: transparent; border: none;"
            f" color: {_TEXT_MUTED}; padding: 4px 2px; font-weight: bold; }}")

    def _update_text(self, expanded: bool) -> None:
        self._chevron = "▾" if expanded else "▸"
        self.setText(f"{self._chevron}  {self._section_text}")

    def set_section_text(self, text: str) -> None:
        self._section_text = text
        self._update_text(self.isChecked())


class CollapsibleSection(QWidget):
    """A SectionHeader above a collapsible body, animated with an ease-out."""

    def __init__(self, title: str, body: QWidget | None = None, parent=None):
        super().__init__(parent)
        self._header = SectionHeader(title)
        self._body = body if body is not None else QWidget()
        self._body_lay = QVBoxLayout(self._body)
        self._body_lay.setContentsMargins(8, 4, 8, 4)
        self._body_lay.setSpacing(4)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._header)
        lay.addWidget(self._body)
        self._header.toggled.connect(self._on_toggle)

    def _on_toggle(self, expanded: bool) -> None:
        anim = QPropertyAnimation(self._body, b"maximumHeight", self)
        anim.setDuration(140)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        if expanded:
            self._body.setVisible(True)
            anim.setStartValue(0)
            anim.setEndValue(self._body.sizeHint().height())
        else:
            anim.setStartValue(self._body.height())
            anim.setEndValue(0)
            anim.finished.connect(lambda: self._body.setVisible(False))
        anim.start()

    def addWidget(self, widget: QWidget) -> None:
        self._body_lay.addWidget(widget)

    def addLayout(self, layout) -> None:
        self._body_lay.addLayout(layout)
