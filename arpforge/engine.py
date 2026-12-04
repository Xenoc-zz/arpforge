"""The deterministic render core.

:func:`render` is a pure function of (pattern, harmony, time range) -> events.
No I/O, no threads, no global state, and no tempo: everything is in ticks.

This is the one function both ArpIDE (preview) and ArPlayer (live) call, which
guarantees what you hear live is exactly what you built in the IDE.
"""
from __future__ import annotations

import random

from .clock import subdivision_ticks, swing_offset
from .events import Event, NoteOn, NoteOff
from .harmony import HarmonyContext, note_pool
from .pattern import Pattern, Step


def resolve_pitch(step: Step, pool: list[int], pitch_mode: str) -> int:
    """Resolve a step's pitch to a concrete MIDI note."""
    if pitch_mode == "absolute":
        return step.pitch
    # "degree": index into the pool, wrapping around (allows > pool size)
    if not pool:
        return 60
    return pool[step.pitch % len(pool)]


def render(
    pattern: Pattern,
    harmony: HarmonyContext,
    start: int = 0,
    end: int | None = None,
    *,
    channel: int = 0,
    velocity_scale: int = 127,
    rng: random.Random | None = None,
) -> list[Event]:
    """Render ``pattern`` against ``harmony`` over tick range [start, end).

    ``end`` defaults to one 4/4 bar (``4 * PPQN``). The pattern length (in
    steps) is independent of the bar length, so a 7-step pattern over a 16-step
    bar naturally produces polymeter. Note-ons whose sustain crosses ``end``
    still emit their NoteOff so notes never hang.
    """
    from .clock import PPQN
    if end is None:
        end = start + 4 * PPQN

    step_ticks = subdivision_ticks(pattern.rate)
    pool = note_pool(harmony, pattern.octaves)
    n_steps = len(pattern.steps)
    if n_steps == 0:
        return []

    rng = rng or random.Random(0)
    events: list[Event] = []

    first = start // step_ticks
    last = (end - 1) // step_ticks

    for si in range(first, last + 1):
        step = pattern.steps[si % n_steps]
        if step.rest:
            continue
        if step.probability < 1.0 and rng.random() > step.probability:
            continue

        onset = si * step_ticks + swing_offset(si, pattern.swing, step_ticks)
        note = resolve_pitch(step, pool, pattern.pitch_mode)
        vel = max(1, min(127, int(round(step.velocity * velocity_scale))))

        if step.ratchet <= 1:
            dur = max(1, int(step_ticks * step.gate))
            events.append(NoteOn(note, vel, channel, onset))
            events.append(NoteOff(note, channel, onset + dur))
        else:
            sub = step_ticks // step.ratchet
            for r in range(step.ratchet):
                on = onset + r * sub
                dur = max(1, int(sub * step.gate))
                events.append(NoteOn(note, vel, channel, on))
                events.append(NoteOff(note, channel, on + dur))

    events.sort(key=lambda e: e.time)
    return events
