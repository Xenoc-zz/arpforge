"""MIDI LFO — low-frequency oscillators that emit CC values to modulate
synth/plugin parameters (inspired by QMidiArp's LFO module).

Pure math here; the scheduler samples these and sends CC messages. The value is
deterministic given ``t`` (seconds), so it's testable and reproducible.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

WAVEFORMS = ("sine", "triangle", "square", "saw", "random")


def wave_value(waveform: str, phase: float) -> float:
    """Waveform value in -1..1 for a phase in 0..1."""
    if waveform == "triangle":
        return 1 - 4 * abs(phase - 0.5)
    if waveform == "square":
        return 1.0 if phase < 0.5 else -1.0
    if waveform == "saw":
        return 2 * phase - 1
    # default: sine
    return math.sin(2 * math.pi * phase)


@dataclass
class LFO:
    """A single CC LFO.

    waveform — "sine" / "triangle" / "square" / "saw" / "random"
    rate     — cycles per second (Hz)
    depth    — 0..1 amplitude around the offset
    offset   — center of the output, 0..1 (0.5 = CC 64)
    cc       — MIDI CC number to write (0..127)
    channel  — MIDI channel (0..15)
    """

    waveform: str = "sine"
    rate: float = 0.5
    depth: float = 1.0
    offset: float = 0.5
    cc: int = 1
    channel: int = 0

    def phase_at(self, t: float) -> float:
        return (t * self.rate) % 1.0

    def value(self, t: float) -> int:
        """CC value in 0..127 at time ``t`` (seconds)."""
        phase = self.phase_at(t)
        if self.waveform == "random":
            # deterministic pseudo-random per cycle (repeatable)
            cycle = int(t * self.rate)
            x = (cycle * 2654435761) & 0xFFFFFFFF
            v = (x / 0xFFFFFFFF) * 2 - 1
        else:
            v = wave_value(self.waveform, phase)
        return max(0, min(127, round((self.offset + self.depth * v) * 127)))

    def cc_message(self, t: float) -> tuple[int, int, int]:
        """Return ``(channel, cc, value)`` for time ``t``."""
        return self.channel, self.cc, self.value(t)
