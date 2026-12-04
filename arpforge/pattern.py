"""Step sequencer: :class:`Step`, :class:`Pattern`, and classic-arp generators.

Two representations coexist:

* **Explicit steps** (the drag-and-drop grid): a ``Pattern`` is a list of
  ``Step``s whose ``pitch`` is either an absolute MIDI note or an index into
  the resolved note pool (``pitch_mode``).
* **Classic arpeggiator** (the "hold a chord" model): :func:`pattern_from_chord`
  generates a step list from a held chord + note order + octave range, which is
  then editable like any other pattern.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field


@dataclass
class Step:
    pitch: int = 0            # meaning depends on Pattern.pitch_mode
    gate: float = 0.8         # 0..1 fraction of the step that sustains
    velocity: float = 1.0     # 0..1 (scaled to 0..127 on output)
    probability: float = 1.0  # 0..1 chance this step fires
    ratchet: int = 1          # number of repeats within the step
    rest: bool = False        # True = no note this step
    role: str = ""            # "", "anchor", or "movement" (UI coloring)


@dataclass
class Pattern:
    name: str = "pattern"
    steps: list[Step] = field(default_factory=list)
    pitch_mode: str = "degree"  # "degree" (index into note pool) | "absolute"
    octaves: int = 1            # how many octaves the note pool spans
    rate: int = 16              # subdivision note value (4, 8, 16, 32, ...)
    swing: float = 0.0          # 0..1

    @property
    def length(self) -> int:
        return len(self.steps)


def order_indices(n: int, note_order: str, rng: random.Random | None = None) -> list[int]:
    """Order of indices into a note pool for a classic arpeggiator.

    ``note_order`` is one of "up", "down", "up-down", "down-up", "random".
    """
    if rng is None:
        rng = random.Random()
    idx = list(range(n))
    if note_order == "down":
        idx = idx[::-1]
    elif note_order == "up-down":
        idx = idx + idx[-2:0:-1]
    elif note_order == "down-up":
        idx = idx[::-1] + idx[1:-1]
    elif note_order == "random":
        rng.shuffle(idx)
    # "up" (default) and "as-played" fall through to ascending
    return idx


def pattern_from_chord(
    chord: list[int],
    note_order: str = "up",
    octaves: int = 1,
    gate: float = 0.8,
    rate: int = 16,
    name: str = "arp",
    seed: int | None = None,
) -> Pattern:
    """Classic arpeggiator: build steps cycling through a held chord.

    ``note_order`` is one of "up", "down", "up-down", "down-up", "random".
    """
    rng = random.Random(seed)
    pool = [n + 12 * o for o in range(octaves) for n in sorted(chord)]
    indices = order_indices(len(pool), note_order, rng)
    steps = [Step(pitch=pool[idx], gate=gate) for idx in indices]
    return Pattern(name=name, steps=steps, pitch_mode="absolute",
                   octaves=octaves, rate=rate)
