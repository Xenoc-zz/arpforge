"""Custom widgets for the ArpIDE (on-screen piano and note grid).

The note grid is built from plain QLabel cells and a moving playhead — no
custom QPainter — to avoid a PySide6 "none_dealloc" refcount bug that crashes
on the Wayland paint path under frequent repaints. The piano still paints with
QPainter (integer QRect + fillRect/drawRect only), but it repaints rarely
(only on click) and is unaffected.
"""
from __future__ import annotations

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen
from PySide6.QtWidgets import QLabel, QWidget

from ..pattern import Step

WHITE_PCS = {0, 2, 4, 5, 7, 9, 11}

# RGB colors (created lazily per-paint)
_WHITE_HELD = (76, 158, 255)
_WHITE_NORMAL = (240, 240, 240)
_BLACK_HELD = (0, 102, 204)
_BLACK_NORMAL = (26, 26, 26)
_KEY_BORDER = (51, 51, 51)

# Note-grid cell colors (hex, for QLabel stylesheets)
_COLOR_EMPTY = "#2c333d"
_COLOR_ANCHOR = "#3b82f6"
_COLOR_MOVEMENT = "#f97316"


class Piano(QWidget):
    """A click-to-hold on-screen piano keyboard."""

    noteOn = Signal(int)
    noteOff = Signal(int)

    def __init__(self, start_note: int = 48, octaves: int = 2, parent=None):
        super().__init__(parent)
        self.start_note = start_note
        self.octaves = octaves
        self.held: set[int] = set()
        self.setMinimumHeight(64)
        self.setMaximumHeight(96)

    def _note_range(self):
        # octaves*12 + 1 -> includes the top C, so 5 octaves = a 61-key C..C span
        return range(self.start_note, self.start_note + self.octaves * 12 + 1)

    def _layout(self):
        w = self.width()
        h = self.height()
        white = [n for n in self._note_range() if n % 12 in WHITE_PCS]
        n_white = len(white)
        ww = w // n_white
        index = {n: i for i, n in enumerate(white)}
        white_rects, black_rects = [], []
        bw = max(1, int(ww * 0.6))
        bh = int(h * 0.62)
        for n in self._note_range():
            if n % 12 in WHITE_PCS:
                i = index[n]
                white_rects.append((n, QRect(i * ww, 0, ww, h)))
            else:
                i = index[n - 1]
                x = (i + 1) * ww - bw // 2
                black_rects.append((n, QRect(x, 0, bw, bh)))
        return white_rects, black_rects

    def _note_at(self, pos):
        white_rects, black_rects = self._layout()
        for n, r in black_rects:
            if r.contains(int(pos.x()), int(pos.y())):
                return n
        for n, r in white_rects:
            if r.contains(int(pos.x()), int(pos.y())):
                return n
        return None

    def mousePressEvent(self, event):
        n = self._note_at(event.position())
        if n is None:
            return
        if n in self.held:
            self.held.discard(n)
            self.noteOff.emit(n)
        else:
            self.held.add(n)
            self.noteOn.emit(n)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        white_held = QBrush(QColor(*_WHITE_HELD))
        white_norm = QBrush(QColor(*_WHITE_NORMAL))
        black_held = QBrush(QColor(*_BLACK_HELD))
        black_norm = QBrush(QColor(*_BLACK_NORMAL))
        border = QPen(QColor(*_KEY_BORDER))

        white_rects, black_rects = self._layout()
        for n, r in white_rects:
            p.fillRect(r, white_held if n in self.held else white_norm)
            p.setPen(border)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r)
        for n, r in black_rects:
            p.fillRect(r, black_held if n in self.held else black_norm)
            p.setPen(border)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r)


class NoteGrid(QWidget):
    """The Anchor+Movement note display + drag-to-edit step editor.

    Blue = Anchor, orange = Movement, dark tick = empty. Bar height follows
    pitch; the active step is outlined in white. Click a cell to add/change a
    note, right-click to delete, drag to paint.

    Rendered with plain QLabel cells (no QPainter) for Wayland safety.
    """

    stepEdited = Signal(int, object)  # (index, Step or None)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._steps: list = []
        self._active = 0
        self._bars: list[QLabel] = []
        self._playhead = QLabel(self)
        self._playhead.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._playhead.setStyleSheet(
            "border: 2px solid #ffffff; background-color: transparent;")
        self.setStyleSheet("background-color: #15171c;")
        self.setMinimumHeight(70)

    def set_pattern(self, steps) -> None:
        """Set the step content (rebuilds cells; call when the pattern changes)."""
        self._steps = list(steps)
        n = len(self._steps)
        if len(self._bars) != n:
            for lbl in self._bars:
                lbl.setParent(None)
                lbl.deleteLater()
            self._bars = []
            for _ in range(n):
                lbl = QLabel(self)
                lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                lbl.show()   # parent already visible -> must show explicitly
                self._bars.append(lbl)
        self._layout_bars()
        self._playhead.raise_()   # keep playhead on top (once, not every tick)
        self._move_playhead()

    def set_active(self, idx: int) -> None:
        """Move the playhead (cheap; call every tick)."""
        self._active = idx
        self._move_playhead()

    def _move_playhead(self) -> None:
        n = len(self._steps)
        if n == 0:
            if self._playhead.isVisible():
                self._playhead.hide()
            return
        if not self._playhead.isVisible():
            self._playhead.show()
        cw = self.width() // n
        idx = self._active % n
        self._playhead.setGeometry(idx * cw, 0, cw, self.height())

    @staticmethod
    def _velocity_color(base_hex: str, velocity: float) -> str:
        """Dim a base color toward dark by velocity (0 = dim, 1 = full bright)."""
        v = max(0.0, min(1.0, velocity))
        base = base_hex.lstrip("#")
        r, g, b = int(base[0:2], 16), int(base[2:4], 16), int(base[4:6], 16)
        dr, dg, db = 18, 22, 28  # dark floor (keeps a hint of colour)
        r = int(dr + (r - dr) * v)
        g = int(dg + (g - dg) * v)
        b = int(db + (b - db) * v)
        return f"#{r:02x}{g:02x}{b:02x}"

    def _layout_bars(self) -> None:
        n = len(self._steps)
        if n == 0:
            return
        cw = self.width() // n
        pad = 3
        h = self.height()
        notes = [s.pitch for s in self._steps if not s.rest]
        lo = min(notes) if notes else 0
        span = max(1, max(notes) - lo) if notes else 1
        for i, (s, lbl) in enumerate(zip(self._steps, self._bars)):
            x = i * cw + pad
            w = max(1, cw - 2 * pad)
            if s.rest:
                lbl.setGeometry(x, h // 2 - 2, w, 4)
                lbl.setStyleSheet(f"background-color: {_COLOR_EMPTY}; border-radius: 2px;")
            else:
                frac = 0.25 + 0.75 * ((s.pitch - lo) / span)
                bar_h = max(1, int(frac * (h - 16)))
                y = h - bar_h - pad
                base = _COLOR_ANCHOR if s.role == "anchor" else _COLOR_MOVEMENT
                color = self._velocity_color(base, s.velocity)
                lbl.setGeometry(x, y, w, bar_h)
                lbl.setStyleSheet(f"background-color: {color}; border-radius: 2px;")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_bars()
        self._move_playhead()

    def _cell_at(self, pos) -> int | None:
        n = len(self._steps)
        if n == 0:
            return None
        cw = self.width() / n
        idx = int(pos.x() // cw)
        return idx if 0 <= idx < n else None

    def _pitch_at(self, y: float) -> int:
        h = max(1, self.height())
        frac = 1.0 - (y / h)          # 0 = bottom, 1 = top
        return int(round(48 + frac * 36))   # C3..C6 (48..84)

    def mousePressEvent(self, event):
        idx = self._cell_at(event.position())
        if idx is None:
            return
        if event.button() == Qt.RightButton:
            self.stepEdited.emit(idx, None)          # delete
            return
        s = self._steps[idx]
        if s.rest:
            self.stepEdited.emit(idx, Step(pitch=self._pitch_at(event.position().y()),
                                           gate=0.8, role="anchor"))
        elif s.role == "anchor":
            self.stepEdited.emit(idx, Step(pitch=s.pitch, gate=s.gate, role="movement"))
        else:
            self.stepEdited.emit(idx, None)          # movement -> delete

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton):
            return
        idx = self._cell_at(event.position())
        if idx is None:
            return
        s = self._steps[idx]
        if s.rest:
            self.stepEdited.emit(idx, Step(pitch=self._pitch_at(event.position().y()),
                                           gate=0.8, role="anchor"))
