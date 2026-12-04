"""Tests for chord parsing, progressions, and patch save/load."""
import os
import tempfile
import unittest

from arpforge.clock import PPQN
from arpforge.live import LiveArp
from arpforge.progression import get
from arpforge.theory import parse_chord, parse_note


class FakeClock:
    def __init__(self):
        self.t = 0

    def ticks(self):
        return self.t

    def set(self, t):
        self.t = t


class TestChordParsing(unittest.TestCase):
    def test_parse_note(self):
        self.assertEqual(parse_note("A"), 57)
        self.assertEqual(parse_note("C4"), 60)
        self.assertEqual(parse_note("Bb"), 58)

    def test_parse_chord(self):
        self.assertEqual(parse_chord("Am"), [57, 60, 64])
        self.assertEqual(parse_chord("F"), [53, 57, 60])
        self.assertEqual(parse_chord("G7"), [55, 59, 62, 65])


class TestProgression(unittest.TestCase):
    def test_preset_resolves(self):
        chords = get("Am - F - C - G")
        self.assertEqual(len(chords), 4)
        self.assertEqual(chords[0], (57, 60, 64))  # Am


class TestLiveProgression(unittest.TestCase):
    def test_advances_per_bar(self):
        clock = FakeClock()
        arp = LiveArp(clock=clock)
        arp.set_progression([(57, 60, 64), (53, 57, 60)])  # Am, F
        arp.progression_on = True
        clock.set(0)
        arp.tick()
        self.assertEqual(arp._active_chord(), (57, 60, 64))
        clock.set(4 * PPQN)  # one 4/4 bar later
        arp.tick()
        self.assertEqual(arp._active_chord(), (53, 57, 60))

    def test_wraps(self):
        clock = FakeClock()
        arp = LiveArp(clock=clock)
        arp.set_progression([(57, 60, 64), (53, 57, 60)])
        arp.progression_on = True
        clock.set(0)
        arp.tick()
        clock.set(8 * PPQN)  # two bars -> wraps back to index 0
        arp.tick()
        self.assertEqual(arp._active_chord(), (57, 60, 64))


class TestPatchSaveLoad(unittest.TestCase):
    def test_roundtrip(self):
        arp = LiveArp(root=57, scale="dorian")
        arp.set_param("swing", 0.5)
        arp.set_progression([(57, 60, 64)], 2)
        arp.progression_on = True

        d = tempfile.mkdtemp()
        path = os.path.join(d, "patch.json")
        try:
            arp.save_patch(path)
            arp2 = LiveArp()
            arp2.load_patch(path)
            self.assertEqual(arp2.root, 57)
            self.assertEqual(arp2.scale, "dorian")
            self.assertAlmostEqual(arp2.params.get("swing"), 0.5)
            self.assertEqual(arp2.progression, [(57, 60, 64)])
            self.assertEqual(arp2.bars_per_chord, 2)
            self.assertTrue(arp2.progression_on)
        finally:
            os.remove(path)
            os.rmdir(d)


if __name__ == "__main__":
    unittest.main()
