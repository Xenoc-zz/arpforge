"""Real-time player: schedules a Song's events against wall-clock time.

The engine renders events in ticks (tempo-independent); the player maps
ticks -> seconds via BPM and fires them on a scheduler thread. This is the
bridge from the pure engine to actual sound.

Design notes
------------
* Renders one full pass of the song up front, then loops it (or plays once).
* A single scheduler thread sleeps until the next event's due time, sends it,
  and advances; ``stop()`` interrupts the sleep promptly and sends a MIDI
  panic (all notes off) so nothing hangs.
* ``midi_out`` may be ``None`` (dry run) or any object with ``send(event)`` and
  ``panic()``.
"""
from __future__ import annotations

import threading
import time

from .clock import PPQN
from .events import Event
from .song import Song


class Player:
    def __init__(self, song: Song, *, bpm: float | None = None,
                 midi_out=None, loop: bool = True):
        self.song = song
        self.bpm = float(bpm if bpm is not None else song.tempo_bpm)
        self.midi_out = midi_out
        self.loop = loop
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self.midi_out is not None:
            self.midi_out.panic()

    def _run(self) -> None:
        events = sorted(self.song.render(), key=lambda e: e.time)
        total_ticks = sum(s.ticks for s in self.song.sections) or (4 * PPQN)
        if not events:
            return

        tick_seconds = 60.0 / (self.bpm * PPQN)
        loop_seconds = total_ticks * tick_seconds
        start = time.monotonic()

        i, n, cycle = 0, len(events), 0
        while not self._stop.is_set():
            fire = start + events[i].time * tick_seconds + cycle * loop_seconds
            now = time.monotonic()
            if fire > now:
                self._stop.wait(fire - now)  # returns immediately on stop()
                continue

            if self.midi_out is not None:
                self.midi_out.send(events[i])
            i += 1
            if i >= n:
                if not self.loop:
                    break
                i = 0
                cycle += 1
