"""Song / arrangement: a timeline of sections.

The smallest arrangement unit is a :class:`Section` (a pattern + harmonic
context lasting N bars). A :class:`Song` lays sections sequentially and renders
the whole timeline. This is the model behind the ArpIDE timeline, where
arpeggio "snippets" are attached to sections.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .clock import PPQN
from .engine import render
from .events import Event
from .harmony import HarmonyContext
from .pattern import Pattern


@dataclass
class Section:
    name: str = "section"
    pattern: Pattern | None = None
    harmony: HarmonyContext | None = None
    bars: int = 1
    beats_per_bar: int = 4

    @property
    def ticks(self) -> int:
        return self.bars * self.beats_per_bar * PPQN


@dataclass
class Song:
    name: str = "song"
    tempo_bpm: float = 120.0       # informational; engine is tempo-independent
    sections: list[Section] = field(default_factory=list)

    def render(self, start: int = 0, end: int | None = None) -> list[Event]:
        events: list[Event] = []
        cursor = 0
        for sec in self.sections:
            sec_end = cursor + sec.ticks
            if sec.pattern is not None and sec.harmony is not None:
                events += render(sec.pattern, sec.harmony, start=cursor, end=sec_end)
            cursor = sec_end
        if end is not None:
            events = [e for e in events if start <= e.time < end or isinstance(e, Event) and e.time >= start]
        events.sort(key=lambda e: e.time)
        return events
