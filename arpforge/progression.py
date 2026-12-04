"""Chord progressions (data) that the arp can cycle through.

A progression is a list of chord symbols, each resolved to MIDI notes. Presets
are common prog/rock/metal progressions; more can be added as data.
"""
from __future__ import annotations

from .theory import parse_chord

PRESETS: dict[str, list[str]] = {
    "Am - F - C - G":     ["Am", "F", "C", "G"],
    "Dm - Bb - F - C":    ["Dm", "Bb", "F", "C"],
    "Em - C - G - D":     ["Em", "C", "G", "D"],
    "Am - G - F - G":     ["Am", "G", "F", "G"],
    "Cm - Ab - Eb - Bb":  ["Cm", "Ab", "Eb", "Bb"],
    "Em - C - Am - B":    ["Em", "C", "Am", "B"],
    "Dm - C - Bb - A":    ["Dm", "C", "Bb", "A"],
    "Am - F - Dm - E":    ["Am", "F", "Dm", "E"],
}


def resolve(symbols: list[str], octave: int = 3) -> list[tuple[int, ...]]:
    """Resolve chord symbols to note tuples."""
    return [tuple(parse_chord(s, octave)) for s in symbols]


def get(name: str, octave: int = 3) -> list[tuple[int, ...]]:
    if name not in PRESETS:
        raise KeyError(f"unknown progression: {name!r}")
    return resolve(PRESETS[name], octave)
