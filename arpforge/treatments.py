"""Treatments: rhythm patterns, chord-tone selection, octave spread.

Ported from the arpeggiator-mjau project and adapted to Arpinator's
Anchor+Movement engine. Pure data / pure functions — no side effects.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


# ---------------------------------------------------------------------------
# Rhythm patterns (per-step gate/accent/rest)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RhythmStep:
    """One step of a rhythm pattern.

    active  — whether a note is played on this step
    accent  — velocity multiplier (1.0 = normal, >1 louder, <1 softer)
    gate    — length multiplier (1.0 = normal)
    """
    active: bool = True
    accent: float = 1.0
    gate: float = 1.0


# Named rhythm presets: strings of symbols
#   '.' = rest, '-' = normal, 'x' = accent, '_' = ghost, '=' = legato
RHYTHM_PRESETS: dict[str, str] = {
    "Straight 16ths":          "----------------",
    "Straight 16ths accented": "x-x-x-x-x-x-x-x-",
    "Offbeat":                 "-.-.-.-.-.-.-.-.",
    "Gallop":                  "--.---.---.---.-",
    "Dotted":                  "-_._-_._-_._-_._",
    "Triplet swing":           "x--x--x--x--x--x",
    "Tresillo":                "x--x--x---x--x--",
    "Clave (3-2)":             "x--x--x-----x---",
    "Clave (2-3)":             "---x--x---x--x--",
    "Chaar (5-stroke)":        "x.x.x.x.x.x.x.x.",
    "Breakbeat":               "x-.x-..-x-.x-..-",
}


def parse_rhythm(spec: str) -> list[RhythmStep]:
    """Parse a rhythm spec string into RhythmStep objects.

    Symbols: ``-`` normal, ``x`` accent, ``_`` ghost, ``=`` legato, ``.`` rest.
    Spaces/commas are ignored.
    """
    symbols = [c for c in spec if c in "-x_=."]
    if not symbols:
        return [RhythmStep() for _ in range(16)]
    steps: list[RhythmStep] = []
    for sym in symbols:
        if sym == "-":
            steps.append(RhythmStep(active=True))
        elif sym == "x":
            steps.append(RhythmStep(active=True, accent=1.3))
        elif sym == "_":
            steps.append(RhythmStep(active=True, accent=0.6))
        elif sym == "=":
            steps.append(RhythmStep(active=True, gate=1.5))
        elif sym == ".":
            steps.append(RhythmStep(active=False))
    return steps


def rhythm_at(steps: list[RhythmStep], index: int) -> RhythmStep:
    """Get the rhythm step at an index, cycling as needed."""
    if not steps:
        return RhythmStep()
    return steps[index % len(steps)]


# ---------------------------------------------------------------------------
# Chord-tone selection
# ---------------------------------------------------------------------------

TONE_SELECTORS = ("all", "root", "no_fifth", "root_5", "shell", "top_tones")


def select_tones(intervals: list[int], selector: str) -> list[int]:
    """Filter chord intervals (semitones above root) by selector.

    ``selector`` is one of ``TONE_SELECTORS``.
    """
    if not intervals or selector in ("", "all"):
        return list(intervals)

    if selector == "root":
        return [0]

    def degree_of(semi: int) -> Optional[int]:
        s = semi % 12
        if s == 0:
            return 1    # root
        if s in (3, 4):
            return 3    # third
        if s in (6, 7, 8):
            return 5    # fifth
        if s in (9, 10, 11):
            return 7    # seventh
        if s in (1, 2):
            return 9    # ninth
        return None

    degrees = [degree_of(i) for i in intervals]

    if selector == "no_fifth":
        return [i for i, d in zip(intervals, degrees) if d != 5]
    if selector == "root_5":
        return [i for i, d in zip(intervals, degrees) if d in (1, 5)]
    if selector == "shell":
        return [i for i, d in zip(intervals, degrees) if d in (1, 3, 7)]
    if selector == "top_tones":
        return [i for i, d in zip(intervals, degrees) if d in (3, 5, 7)]
    return list(intervals)


# ---------------------------------------------------------------------------
# Octave spread modes
# ---------------------------------------------------------------------------

OCTAVE_SPREADS = ("linear", "octave_up", "root_bass", "expanding", "converging")


def apply_octave_spread(notes: list[int], mode: str, num_octaves: int = 2) -> list[int]:
    """Transform a note list according to an octave-spread mode."""
    if not notes or mode in ("", "linear"):
        return notes

    if mode == "octave_up":
        result = []
        for i, n in enumerate(notes):
            result.append(n + (i // 4) % num_octaves * 12)
        return result

    if mode == "root_bass":
        root = notes[0]
        return [root - 12 if i % 2 == 0 else n for i, n in enumerate(notes)]

    if mode == "expanding":
        half = len(notes) // 2
        return notes[:half] + [n + 12 for n in notes[half:]]

    if mode == "converging":
        half = len(notes) // 2
        return [n + 12 for n in notes[:half]] + notes[half:]

    return notes


# ---------------------------------------------------------------------------
# Pattern scope (per chord vs global)
# ---------------------------------------------------------------------------

class PatternScope:
    """Whether a direction pattern restarts on each chord.

    PER_CHORD — restart on every chord (clear harmonic articulation).
    GLOBAL    — run continuously across chord boundaries (hypnotic ostinato).
    """
    PER_CHORD = "per_chord"
    GLOBAL = "global"


# ---------------------------------------------------------------------------
# Trance gate
# ---------------------------------------------------------------------------
# A trance gate is the tempo-locked on/off + velocity "pump" that turns a
# sustained arpeggio into the driving, gated feel of trance. Each entry is a
# 16-step grid (one 4/4 bar of 16ths): '.' = rest, anything else = sounding.

TRANCE_PATTERNS: dict[str, str] = {
    "off":         "................",
    "offbeat_8":   ".X.X.X.X.X.X.X.X",   # offbeat 8ths — the driving bounce
    "straight_16": "XXXXXXXXXXXXXXXX",   # full 16th roll — wall of sound
    "roll":        "X.X.X.X.X.X.XX.X",  # syncopated rolling 16ths
    "stab":        "X...X...X...X...",   # quarter-note stabs
}


def trance_gate_steps(pattern: str, gate: float = 0.5,
                      pump: float = 0.0) -> list[RhythmStep]:
    """Build the 16-step rhythm of a trance gate.

    pattern is a key of TRANCE_PATTERNS (or "off"). gate is the note length
    (0.05..1.0, absolute). pump (0..1) adds the sidechain "duck": downbeats
    accented, offbeats ghosted — the breathing of a trance gate.
    """
    grid = TRANCE_PATTERNS.get(pattern, TRANCE_PATTERNS["off"])
    steps: list[RhythmStep] = []
    for i, ch in enumerate(grid):
        if ch == ".":
            steps.append(RhythmStep(active=False))
        else:
            acc = 1.0
            if pump > 0:
                if i % 4 == 0:       # downbeat — full
                    acc = 1.0
                elif i % 2 == 1:     # offbeat — ducked
                    acc = 1.0 - 0.40 * pump
                else:                # on-beat — lightly ducked
                    acc = 1.0 - 0.20 * pump
            steps.append(RhythmStep(active=True, accent=acc, gate=gate))
    return steps
