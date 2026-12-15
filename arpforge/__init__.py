"""Arpinator — a scale/chord-aware arpeggiator engine for prog rock & melodic metal.

The core package is pure Python (stdlib only, zero dependencies). It models
musical time in ticks, resolves patterns against a harmonic context, and emits
MIDI/OSC events. The GUI (ArpIDE) and the live runtime (ArPlayer) are separate
layers that both consume this engine.
"""

__version__ = "0.1.0"

from .events import NoteOn, NoteOff, ControlChange, OscMessage, Event
from .clock import PPQN, Position, subdivision_ticks, swing_offset
from .theory import SCALES, CHORDS, scale_notes, note_name
from .harmony import HarmonyContext, note_pool
from .parameters import Parameter, ParameterBank
from .pattern import Step, Pattern, pattern_from_chord
from .engine import render, resolve_pitch

__all__ = [
    "NoteOn", "NoteOff", "ControlChange", "OscMessage", "Event",
    "PPQN", "Position", "subdivision_ticks", "swing_offset",
    "SCALES", "CHORDS", "scale_notes", "note_name",
    "HarmonyContext", "note_pool",
    "Parameter", "ParameterBank",
    "Step", "Pattern", "pattern_from_chord",
    "render", "resolve_pitch",
]
