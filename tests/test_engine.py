"""Tests for the Arpinator core engine (pure, stdlib-only)."""
import unittest

from arpforge import (
    HarmonyContext, Pattern, Step, note_name, pattern_from_chord, render,
    subdivision_ticks, PPQN,
)
from arpforge.events import NoteOn, NoteOff


class TestClock(unittest.TestCase):
    def test_subdivision(self):
        self.assertEqual(subdivision_ticks(4), 960)
        self.assertEqual(subdivision_ticks(8), 480)
        self.assertEqual(subdivision_ticks(16), 240)
        self.assertEqual(subdivision_ticks(32), 120)


class TestTheory(unittest.TestCase):
    def test_note_name(self):
        self.assertEqual(note_name(60), "C4")
        self.assertEqual(note_name(57), "A3")
        self.assertEqual(note_name(69), "A4")

    def test_scale_notes(self):
        # A natural minor: A B C D E F G
        self.assertEqual(scale_notes_check(), True)


def scale_notes_check():
    from arpforge import scale_notes
    return scale_notes(57, "natural_minor") == [57, 59, 60, 62, 64, 65, 67]


class TestEngine(unittest.TestCase):
    def setUp(self):
        # A minor: A3 C4 E4
        self.harmony = HarmonyContext(root=57, scale="natural_minor",
                                      chord=(57, 60, 64))

    def test_degree_resolution(self):
        pat = Pattern(steps=[Step(pitch=0), Step(pitch=1), Step(pitch=2)],
                      pitch_mode="degree", octaves=1, rate=16)
        evs = render(pat, self.harmony, end=3 * subdivision_ticks(16))
        notes = [e.note for e in evs if isinstance(e, NoteOn)]
        self.assertEqual(notes, [57, 60, 64])

    def test_absolute_mode(self):
        pat = Pattern(steps=[Step(pitch=72)], pitch_mode="absolute", rate=16)
        evs = render(pat, self.harmony, end=subdivision_ticks(16))
        self.assertEqual(evs[0].note, 72)

    def test_gate_duration(self):
        pat = Pattern(steps=[Step(pitch=0, gate=0.5)], pitch_mode="degree",
                      rate=16)
        evs = render(pat, self.harmony, end=subdivision_ticks(16))
        on, off = evs[0], evs[1]
        self.assertIsInstance(on, NoteOn)
        self.assertIsInstance(off, NoteOff)
        self.assertEqual(off.time - on.time, int(240 * 0.5))

    def test_polymeter(self):
        # 7-step pattern over a 4/4 bar (16 sixteenths): cycles independently
        steps = [Step(pitch=i) for i in range(7)]
        pat = Pattern(steps=steps, pitch_mode="degree", octaves=2, rate=16)
        evs = render(pat, self.harmony, end=4 * PPQN)
        ons = [e for e in evs if isinstance(e, NoteOn)]
        self.assertEqual(len(ons), 16)  # 16 sixteenth slots filled
        # slot 14 wraps back to step 0 (7 % 7 == 0)
        slot14 = [e.note for e in ons if e.time == 14 * 240][0]
        slot0 = [e.note for e in ons if e.time == 0][0]
        self.assertEqual(slot14, slot0)

    def test_probability_seeded(self):
        pat = Pattern(steps=[Step(pitch=0, probability=0.5) for _ in range(100)],
                      pitch_mode="degree", rate=16)
        evs = render(pat, self.harmony, end=100 * subdivision_ticks(16),
                     rng=__import__("random").Random(42))
        ons = [e for e in evs if isinstance(e, NoteOn)]
        # ~50%, deterministic under a fixed seed
        self.assertTrue(35 < len(ons) < 65)

    def test_rest_skipped(self):
        pat = Pattern(steps=[Step(pitch=0), Step(pitch=0, rest=True)],
                      pitch_mode="degree", rate=16)
        evs = render(pat, self.harmony, end=2 * subdivision_ticks(16))
        self.assertEqual(len([e for e in evs if isinstance(e, NoteOn)]), 1)


class TestPatternFromChord(unittest.TestCase):
    def test_up_down_order(self):
        pat = pattern_from_chord([57, 60, 64], note_order="up-down", octaves=1)
        # up then down over the sorted chord A3 C4 E4: 57, 60, 64, 60
        self.assertEqual([s.pitch for s in pat.steps], [57, 60, 64, 60])
        self.assertEqual(pat.pitch_mode, "absolute")
        self.assertEqual(len(pat.steps), 4)


if __name__ == "__main__":
    unittest.main()
