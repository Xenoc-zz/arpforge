"""Output backends.

The core engine is backend-agnostic: it only produces events. Sinks adapt
those events to a destination. For the skeleton we provide an in-memory sink
and a human-readable print sink; the real MIDI (mido/rtmidi/JACK) and OSC
(python-osc) sinks are added when we build ArPlayer/ArpIDE.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from .events import Event, NoteOn, NoteOff, ControlChange, OscMessage
from .theory import note_name


class Sink(ABC):
    @abstractmethod
    def send(self, events: list[Event]) -> None: ...


class CollectSink(Sink):
    """Append events to an in-memory list (for tests and preview)."""

    def __init__(self) -> None:
        self.events: list[Event] = []

    def send(self, events: list[Event]) -> None:
        self.events.extend(events)


class PrintSink(Sink):
    """Print one line per event (for quick headless demos)."""

    def send(self, events: list[Event]) -> None:
        for e in events:
            print(format_event(e))


def format_event(e: Event) -> str:
    if isinstance(e, NoteOn):
        return f"t={e.time:5d}  ON   {note_name(e.note):>4}  vel={e.velocity:3d}  ch={e.channel}"
    if isinstance(e, NoteOff):
        return f"t={e.time:5d}  OFF  {note_name(e.note):>4}  ch={e.channel}"
    if isinstance(e, ControlChange):
        return f"t={e.time:5d}  CC   {e.control:3d} = {e.value:3d}  ch={e.channel}"
    if isinstance(e, OscMessage):
        return f"t={e.time:5d}  OSC  {e.address} {e.args}"
    return str(e)
