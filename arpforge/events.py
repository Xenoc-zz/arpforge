"""Event primitives produced by the engine.

Events are immutable, tag a wall-clock-free ``time`` (absolute ticks), and are
handed to an output backend (MIDI, OSC, log). The engine never touches I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Union


@dataclass(frozen=True)
class NoteOn:
    note: int              # MIDI note number 0..127
    velocity: int          # 0..127
    channel: int = 0       # 0..15
    time: int = 0          # absolute ticks from song start


@dataclass(frozen=True)
class NoteOff:
    note: int
    channel: int = 0
    time: int = 0


@dataclass(frozen=True)
class ControlChange:
    control: int           # CC number 0..127
    value: int             # 0..127
    channel: int = 0
    time: int = 0


@dataclass(frozen=True)
class OscMessage:
    address: str           # e.g. "/arp1/note"
    args: tuple = ()
    time: int = 0


Event = Union[NoteOn, NoteOff, ControlChange, OscMessage]


def sorted_by_time(events: list[Event]) -> list[Event]:
    """Return events ordered by their tick time (stable)."""
    return sorted(events, key=lambda e: e.time)
