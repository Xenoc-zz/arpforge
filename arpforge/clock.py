"""Musical time: ticks, subdivisions and swing.

The engine is *tempo-independent*: it works entirely in integer ticks
(``PPQN`` per quarter note). Tempo (BPM) only matters in the real-time layer
(ArPlayer) that maps ticks -> wall-clock seconds. This keeps the engine a pure,
deterministic function of tick positions.
"""
from __future__ import annotations

import time as _time
from dataclasses import dataclass

PPQN = 960  # ticks (pulses) per quarter note


@dataclass(frozen=True)
class Position:
    """A point in musical time, measured in absolute ticks from song start."""
    tick: int = 0

    def __add__(self, ticks: int) -> "Position":
        return Position(self.tick + ticks)


def subdivision_ticks(rate: int) -> int:
    """Ticks for one step of the given note value.

    ``rate`` is the note value as an integer: 4 = quarter, 8 = eighth,
    16 = sixteenth, 32 = thirty-second, etc.
    """
    return PPQN // (rate // 4)


def swing_offset(step_index: int, swing: float, step_ticks: int) -> int:
    """Onset delay (ticks) for a step, for a simple swing feel.

    ``swing`` is 0.0..1.0. 0.0 = straight. Odd steps (the off-beats) are
    delayed; ~0.66 approximates a triplet shuffle. This is a deliberately
    simple model — a proper swing/groove template is a later extension.
    """
    if swing <= 0 or step_index % 2 == 0:
        return 0
    return int(step_ticks * swing * 0.5)


class TempoClock:
    """Wall-clock -> ticks mapping for a fixed tempo.

    This lives in the *real-time* layer, not the engine: the engine is
    tempo-independent (pure ticks). ``TempoClock`` turns BPM + elapsed wall
    time into engine ticks. It is the seam where a JACK-transport clock can be
    swapped in later — any object exposing ``ticks()`` will do.
    """

    def __init__(self, bpm: float = 120.0):
        self.bpm = float(bpm)
        self._t0 = _time.monotonic()
        self._acc = 0.0

    def reset(self) -> None:
        self._t0 = _time.monotonic()
        self._acc = 0.0

    def ticks(self) -> int:
        elapsed = _time.monotonic() - self._t0
        return int(self._acc + elapsed * self.bpm * PPQN / 60.0)

    def set_bpm(self, bpm: float) -> None:
        """Change tempo without jumping the tick position (rebases the origin)."""
        self._acc = float(self.ticks())
        self._t0 = _time.monotonic()
        self.bpm = float(bpm)
