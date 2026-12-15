"""Arpinator engine demo.

Runs with zero dependencies:

    python3 examples/demo.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arpforge import (
    HarmonyContext, Pattern, Step, PPQN, pattern_from_chord, render,
)
from arpforge.outputs import PrintSink
from arpforge.theory import note_name


def show(title: str, events, limit: int) -> None:
    print("=" * 66)
    print(title)
    print("=" * 66)
    sink = PrintSink()
    sink.send(events[:limit])
    print()


# ---------------------------------------------------------------------------
# 1. TRANCE — A natural minor, Am chord, up-down, 2 octaves, 16ths, gate 50%
# ---------------------------------------------------------------------------
chord = (57, 60, 64)  # A3 C4 E4  (A minor)
trance_pat = pattern_from_chord(list(chord), note_order="up-down",
                                octaves=2, gate=0.5, rate=16, name="trance")
trance_harmony = HarmonyContext(root=57, scale="natural_minor", chord=chord)
trance_events = render(trance_pat, trance_harmony, end=4 * PPQN)  # one 4/4 bar

show("TRANCE  |  A natural minor, Am, up-down, 2 octaves, 16ths, gate 50%",
     trance_events, limit=48)

# ---------------------------------------------------------------------------
# 2. PROG — D dorian, 7-step pattern over a 4/4 bar (polymeter), swing 0.5
# ---------------------------------------------------------------------------
prog_steps = [Step(pitch=i, gate=0.6) for i in range(7)]
prog_pat = Pattern(name="prog-polymeter", steps=prog_steps,
                   pitch_mode="degree", octaves=2, rate=16, swing=0.5)
prog_harmony = HarmonyContext(root=50, scale="dorian", chord=(50, 53, 57))  # Dm
prog_events = render(prog_pat, prog_harmony, end=4 * PPQN)

show("PROG    |  D dorian, 7-step pattern vs 4/4 bar (polymeter), swing 0.5",
     prog_events, limit=56)

# ---------------------------------------------------------------------------
# 3. Show the note pool for the prog example (what "degree" indexes into)
# ---------------------------------------------------------------------------
from arpforge.harmony import note_pool
pool = note_pool(prog_harmony, 2)
print("Prog note pool (chord D F A across 2 octaves):",
      [note_name(n) for n in pool])
