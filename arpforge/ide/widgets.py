"""Custom widgets for the ArpIDE (on-screen piano and note grid).

The note grid is a fixed-lane piano-roll. Static content (pitch lanes, beat
ruler, note blocks) is painted with QPainter only when the pattern changes or
on resize; the per-tick playhead is a plain QLabel moved with ``setGeometry``,
so the parent does *not* repaint every tick (this keeps clear of the PySide6
"none_dealloc" Wayland repaint crash — we stay on 6.8.3 and xcb anyway).

The on-screen piano still paints with QPainter, but only on click.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QLabel, QWidget

from ..pattern import Step
from .theme import COLORS, LANE_COLORS

WHITE_PCS = {0, 2, 4, 5, 7, 9, 11}

# ---- token-derived colours (resolved once at import) --------------------
_ACCENT = COLORS["accent"]
_ANCHOR = COLORS["anchor"]
_MOVEMENT = COLORS["movement"]
_TEXT = COLORS["text"]
_TEXT_MUTED = COLORS["text_muted"]
_BORDER = COLORS["border"]
_LANE_WHITE = LANE_COLORS["lane_white"]
_LANE_BLACK = LANE_COLORS["lane_black"]
_REST = LANE_COLORS["rest"]

# Piano key colours (role tokens per docs/ui-review: held = anchor blue).
_PIANO_WHITE_HELD = COLORS["anchor"]
_PIANO_WHITE_NORMAL = "#E6E6E6"
_PIANO_BLACK_HELD = "#1D4ED8"
_PIANO_BLACK_NORMAL = "#101318"
_KEY_BORDER = "#2B313B"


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
                white_rects.append((n, QRectF(i * ww, 0, ww, h)))
            else:
                i = index[n - 1]
                x = (i + 1) * ww - bw // 2
                black_rects.append((n, QRectF(x, 0, bw, bh)))
        return white_rects, black_rects

    def _note_at(self, pos):
        white_rects, black_rects = self._layout()
        for n, r in black_rects:
            if r.contains(pos.x(), pos.y()):
                return n
        for n, r in white_rects:
            if r.contains(pos.x(), pos.y()):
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
        white_held = QColor(_PIANO_WHITE_HELD)
        white_norm = QColor(_PIANO_WHITE_NORMAL)
        black_held = QColor(_PIANO_BLACK_HELD)
        black_norm = QColor(_PIANO_BLACK_NORMAL)
        border = QPen(QColor(_KEY_BORDER))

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
    """Fixed-lane piano-roll editor for the Anchor+Movement pattern.

    * Y axis — fixed pitch lanes C2..C7 (36..96) with black-key shading and
      C-note labels. No min/max normalisation, so notes never jump when the
      pattern regenerates.
    * X axis — step columns grouped into beats, with a bar/beat ruler and
      subtle per-bar shading.
    * Notes — role = colour + marker shape (square anchor / round movement),
      gate = block width, velocity = opacity, rest = muted tick.
    * Playhead — teal column wash + left edge line (child QLabel, per tick).

    Editing contract is unchanged from the previous grid: ``stepEdited(index,
    Step|None)``; left-click cycles rest→anchor→movement→delete, right-click
    deletes, drag paints anchors.
    """

    stepEdited = Signal(int, object)  # (index, Step or None)

    PITCH_LO = 36   # C2
    PITCH_HI = 96   # C7

    _RULER_H = 18

    def __init__(self, parent=None):
        super().__init__(parent)
        self._steps: list = []
        self._active = 0
        self._playhead = QLabel(self)
        self._playhead.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._playhead.setStyleSheet(
            f"background-color: rgba(0, 209, 178, 0.16);"
            f"border-left: 2px solid {_ACCENT};")
        self._playhead.hide()
        self.setMinimumHeight(180)

    # ------------------------------------------------------------------ API
    def set_pattern(self, steps) -> None:
        """Set the step content (call when the pattern changes)."""
        self._steps = list(steps)
        self._move_playhead()
        self.update()

    def set_active(self, idx: int) -> None:
        """Move the playhead (cheap; call every tick)."""
        self._active = idx
        self._move_playhead()

    # -------------------------------------------------------------- playhead
    def _column_width(self) -> float:
        n = len(self._steps)
        return self.width() / n if n else 0.0

    def _move_playhead(self) -> None:
        n = len(self._steps)
        if n == 0:
            if self._playhead.isVisible():
                self._playhead.hide()
            return
        self._playhead.show()
        cw = self._column_width()
        idx = self._active % n
        self._playhead.setGeometry(
            int(idx * cw), self._RULER_H,
            max(1, int(cw)), max(1, self.height() - self._RULER_H))
        self._playhead.raise_()

    # -------------------------------------------------------------- painting
    def _lane_height(self) -> float:
        span = self.PITCH_HI - self.PITCH_LO + 1
        return (self.height() - self._RULER_H) / span

    def _pitch_y(self, pitch: int) -> float:
        """Top edge of a pitch lane (pitch LO is at the bottom)."""
        lane = max(0, min(self.PITCH_HI - self.PITCH_LO, pitch - self.PITCH_LO))
        return self._RULER_H + (self.PITCH_HI - self.PITCH_LO - lane) * self._lane_height()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        n = len(self._steps)
        if n == 0:
            p.end()
            return

        w, h = self.width(), self.height()
        cw = self._column_width()
        lh = self._lane_height()

        # --- pitch lanes: black-key shading + C labels -------------------
        lane_white = QColor(_LANE_WHITE)
        lane_black = QColor(_LANE_BLACK)
        for pitch in range(self.PITCH_LO, self.PITCH_HI + 1):
            y = self._pitch_y(pitch)
            p.fillRect(QRectF(0, y, w, lh + 0.5),
                       lane_black if (pitch % 12) not in WHITE_PCS else lane_white)
            if pitch % 12 == 0:  # label each C
                p.setPen(QPen(QColor(_TEXT_MUTED)))
                f = QFont()
                f.setPixelSize(9)
                p.setFont(f)
                octave = pitch // 12 - 1
                p.drawText(QRectF(2, y - lh * 0.5, 20, lh),
                           Qt.AlignLeft | Qt.AlignVCenter, f"C{octave}")

        # --- per-bar shading ----------------------------------------------
        bar_fill = QColor(255, 255, 255, 10)
        for b in range(0, n, 16):
            p.fillRect(QRectF(b * cw, self._RULER_H, 16 * cw, h - self._RULER_H),
                       bar_fill)

        # --- beat ruler ----------------------------------------------------
        p.setPen(QPen(QColor(_BORDER)))
        p.drawLine(0, self._RULER_H, w, self._RULER_H)
        p.setPen(QPen(QColor(_TEXT_MUTED)))
        f = QFont()
        f.setPixelSize(9)
        p.setFont(f)
        steps_per_beat = 4
        for b in range(0, n, steps_per_beat):
            x = b * cw
            if b % 16 == 0:  # bar line
                p.setPen(QPen(QColor(_BORDER)))
                p.drawLine(int(x), self._RULER_H, int(x), h)
                p.setPen(QPen(QColor(_TEXT_MUTED)))
            else:
                p.setPen(QPen(QColor(_TEXT_MUTED)))
                p.drawLine(int(x), self._RULER_H, int(x), self._RULER_H + 4)
            p.drawText(QRectF(x + 3, 0, 14, self._RULER_H),
                       Qt.AlignLeft | Qt.AlignVCenter, str(b // steps_per_beat + 1))

        # --- notes ---------------------------------------------------------
        p.setPen(Qt.PenStyle.NoPen)
        for i, s in enumerate(self._steps):
            x = i * cw
            if s.rest:
                # muted tick centred on the lane's vertical middle
                y = self._pitch_y(48) if s.pitch <= 0 else self._pitch_y(s.pitch)
                p.setBrush(QColor(_REST))
                p.drawRect(QRectF(x + cw * 0.3, y + lh * 0.5 - 1, cw * 0.4, 2))
                continue
            pitch = max(self.PITCH_LO, min(self.PITCH_HI, int(s.pitch)))
            y = self._pitch_y(pitch)
            bw = max(2.0, s.gate * cw * 0.85)
            bx = x + (cw - bw) / 2
            bh = lh * 0.85
            by = y + lh * 0.075
            colour = QColor(_ANCHOR if s.role == "anchor" else _MOVEMENT)
            colour.setAlphaF(max(0.15, min(1.0, float(s.velocity))))
            p.setBrush(colour)
            rect = QRectF(bx, by, bw, bh)
            if s.role == "anchor":
                p.drawRect(rect)          # square
            else:
                p.drawEllipse(rect)       # round
        p.end()

    # --------------------------------------------------------------- input
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._move_playhead()
        self.update()

    def _cell_at(self, pos) -> int | None:
        n = len(self._steps)
        if n == 0:
            return None
        idx = int(pos.x() // self._column_width())
        return idx if 0 <= idx < n else None

    def _pitch_at(self, y: float) -> int:
        pitch = self.PITCH_HI - int((y - self._RULER_H) / self._lane_height())
        return max(self.PITCH_LO, min(self.PITCH_HI, pitch))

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
