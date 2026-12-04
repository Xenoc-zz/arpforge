"""Scales, modes, and chord construction.

Intervals are semitone offsets from a root. MIDI note = root + interval.
All data is static tables — no hardcoded behavior elsewhere.
"""
from __future__ import annotations

import re

# --- scales / modes (semitones from tonic) --------------------------------
SCALES: dict[str, list[int]] = {
    "major":             [0, 2, 4, 5, 7, 9, 11],
    "natural_minor":     [0, 2, 3, 5, 7, 8, 10],
    "harmonic_minor":    [0, 2, 3, 5, 7, 8, 11],
    "melodic_minor":     [0, 2, 3, 5, 7, 9, 11],
    "dorian":            [0, 2, 3, 5, 7, 9, 10],
    "phrygian":          [0, 1, 3, 5, 7, 8, 10],
    "phrygian_dominant": [0, 1, 4, 5, 7, 8, 10],
    "lydian":            [0, 2, 4, 6, 7, 9, 11],
    "mixolydian":        [0, 2, 4, 5, 7, 9, 10],
    "locrian":           [0, 1, 3, 5, 6, 8, 10],
    "minor_pentatonic":  [0, 3, 5, 7, 10],
    "major_pentatonic":  [0, 2, 4, 7, 9],
    "blues":             [0, 3, 5, 6, 7, 10],
}

# --- chord qualities (intervals from the chord's own root) ----------------
CHORDS: dict[str, list[int]] = {
    "maj":   [0, 4, 7],
    "min":   [0, 3, 7],
    "dim":   [0, 3, 6],
    "aug":   [0, 4, 8],
    "sus2":  [0, 2, 7],
    "sus4":  [0, 5, 7],
    "7":     [0, 4, 7, 10],
    "maj7":  [0, 4, 7, 11],
    "min7":  [0, 3, 7, 10],
    "m7b5":  [0, 3, 6, 10],
    "dim7":  [0, 3, 6, 9],
    "add9":  [0, 4, 7, 14],
    "min9":  [0, 3, 7, 10, 14],
}

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_name(midi: int) -> str:
    """Human-readable name for a MIDI note, e.g. 60 -> 'C4'."""
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"


def scale_notes(root: int, name: str, octaves: int = 1) -> list[int]:
    """All MIDI notes of ``name`` scale from ``root`` across ``octaves``."""
    intervals = SCALES[name]
    return [root + 12 * o + iv for o in range(octaves) for iv in intervals]


def chord_notes(root: int, quality: str, octaves: int = 1) -> list[int]:
    """MIDI notes of a chord of ``quality`` rooted at ``root``."""
    return [root + 12 * o + iv for o in range(octaves) for iv in CHORDS[quality]]


def diatonic_triad(root: int, scale: str, degree: int) -> list[int]:
    """Triad built on ``degree`` (0-based) of ``scale``, stacked in thirds."""
    ivs = SCALES[scale]
    d = degree % 7
    return [root + ivs[(d + off) % 7] + 12 * ((d + off) // 7)
            for off in (0, 2, 4)]


def diatonic_seventh(root: int, scale: str, degree: int) -> list[int]:
    """Seventh chord built on ``degree`` (0-based) of ``scale``."""
    ivs = SCALES[scale]
    d = degree % 7
    return [root + ivs[(d + off) % 7] + 12 * ((d + off) // 7)
            for off in (0, 2, 4, 6)]


_NOTE_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

_QUALITY_ALIASES = {
    "": "maj", "maj": "maj", "M": "maj",
    "m": "min", "min": "min",
    "7": "7", "dom7": "7",
    "maj7": "maj7", "M7": "maj7",
    "m7": "min7", "min7": "min7",
    "dim": "dim", "dim7": "dim7",
    "sus2": "sus2", "sus4": "sus4",
    "add9": "add9",
}


def parse_note(name: str, default_octave: int = 3) -> int:
    """Parse a note name to a MIDI note, e.g. 'A' -> 57, 'C#4' -> 61, 'Bb' -> 58."""
    m = re.match(r"^([A-Ga-g])([#b]?)(-?\d*)$", name.strip())
    if not m:
        raise ValueError(f"invalid note name: {name!r}")
    letter, acc, octv = m.group(1).upper(), m.group(2), m.group(3)
    pc = _NOTE_PC[letter]
    if acc == "#":
        pc += 1
    elif acc == "b":
        pc -= 1
    octave = int(octv) if octv else default_octave
    return (octave + 1) * 12 + (pc % 12)


def parse_chord(symbol: str, default_octave: int = 3) -> list[int]:
    """Parse a chord symbol to MIDI notes, e.g. 'Am' -> [57,60,64], 'G7' -> ..."""
    m = re.match(r"^([A-Ga-g][#b]?)(.*)$", symbol.strip())
    if not m:
        raise ValueError(f"invalid chord: {symbol!r}")
    root = parse_note(m.group(1), default_octave)
    quality = _QUALITY_ALIASES.get(m.group(2).strip(), "maj")
    return chord_notes(root, quality)
