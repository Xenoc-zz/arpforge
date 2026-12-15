"""Arpinator fullscreen visualizer — reacts to the arp's OSC output.

Run the arp with OSC out, then launch this:

    python -m arpforge live --osc 9000 --connect fluid &
    python -m arpforge.visualizer --fullscreen

Notes light up as vertical bars (pitch -> hue, velocity -> height/brightness)
and decay over time. ESC quits.
"""
from __future__ import annotations

import os
import sys
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from .osc import OscIn

NOTE_MIN = 36   # C2
NOTE_MAX = 96   # C7


class Visualizer(QWidget):
    """A fullscreen note-level meter driven by ``/arp/note`` OSC messages."""

    def __init__(self, port: int = 9000):
        super().__init__()
        self._osc = OscIn(port=port)
        self._levels: dict[int, tuple[float, float]] = {}  # note -> (level, vel)
        self._last = time.monotonic()
        self._decay = 0.6  # level lost per second
        self.setStyleSheet("background-color: #05070c;")
        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 fps
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        now = time.monotonic()
        dt = now - self._last
        self._last = now
        for addr, args in self._osc.poll():
            if addr == "/arp/note" and len(args) >= 2:
                note = int(args[0])
                vel = max(0.0, min(1.0, int(args[1]) / 127.0))
                self._levels[note] = (1.0, vel)
        for note in list(self._levels):
            level, vel = self._levels[note]
            level -= dt * self._decay
            if level <= 0:
                del self._levels[note]
            else:
                self._levels[note] = (level, vel)
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            QApplication.quit()

    def paintEvent(self, event):
        p = QPainter(self)
        w = self.width()
        h = self.height()
        n = NOTE_MAX - NOTE_MIN + 1
        bw = w / n
        for note in range(NOTE_MIN, NOTE_MAX + 1):
            level, vel = self._levels.get(note, (0.0, 0.0))
            if level <= 0:
                continue
            x = (note - NOTE_MIN) * bw
            hue = (note - NOTE_MIN) / n
            color = QColor.fromHsvF(hue, 0.85, 0.55 + 0.45 * vel)
            color.setAlphaF(level)
            bar_h = h * (0.15 + 0.85 * vel) * (0.3 + 0.7 * level)
            p.fillRect(int(x), int(h - bar_h), max(1, int(bw)), int(bar_h), color)


def main(argv=None) -> int:
    args = list(sys.argv if argv is None else argv)
    port = 9000
    if "--port" in args:
        port = int(args[args.index("--port") + 1])
    fullscreen = "--fullscreen" in args

    app = QApplication(args)
    win = Visualizer(port)
    win.setWindowTitle("Arpinator (Mjaupeggio) — Visualizer")
    win.resize(1280, 720)
    if fullscreen:
        win.showFullScreen()
    else:
        win.show()
    print(f"Visualizer listening on OSC port {port} (ESC to quit)", flush=True)

    rc = app.exec()
    os._exit(rc)  # skip PySide6 shutdown finalization


if __name__ == "__main__":
    main()
