"""Harmonic context: what the engine resolves pitches against.

A ``HarmonyContext`` describes the current chord and scale. The engine turns
it into a *note pool* (the concrete MIDI notes available to arpeggiate), and a
step's pitch indexes into that pool.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import theory


@dataclass(frozen=True)
class HarmonyContext:
    root: int = 48                 # tonic MIDI note
    scale: str = "natural_minor"
    chord: tuple[int, ...] = ()    # explicit chord tones (MIDI notes);
                                   # empty => derive from scale degree
    chord_degree: int = 0          # scale degree the chord is built on

    @property
    def chord_tones(self) -> list[int]:
        if self.chord:
            return sorted(self.chord)
        return theory.diatonic_triad(self.root, self.scale, self.chord_degree)


def note_pool(ctx: HarmonyContext, octaves: int) -> list[int]:
    """Sorted MIDI notes available for arpeggiation, across ``octaves``."""
    if ctx.chord:
        base = sorted(set(ctx.chord))
        return [n + 12 * o for o in range(octaves) for n in base]
    return theory.scale_notes(ctx.root, ctx.scale, octaves)
