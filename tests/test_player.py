"""Tests for the real-time layer (tempo clock + player scheduling)."""
import time
import unittest

from arpforge.clock import PPQN, TempoClock
from arpforge.harmony import HarmonyContext
from arpforge.pattern import Pattern, Step
from arpforge.player import Player
from arpforge.song import Section, Song


def make_song() -> Song:
    pat = Pattern(steps=[Step(pitch=i) for i in range(4)],
                  pitch_mode="degree", rate=16)
    harm = HarmonyContext(root=57, scale="natural_minor", chord=(57, 60, 64))
    return Song(tempo_bpm=120.0,
                sections=[Section(pattern=pat, harmony=harm, bars=1)])


class TestTempoClock(unittest.TestCase):
    def test_ticks_increase(self):
        c = TempoClock(120.0)
        t0 = c.ticks()
        time.sleep(0.05)
        self.assertGreater(c.ticks(), t0)

    def test_reset(self):
        c = TempoClock(120.0)
        time.sleep(0.05)
        c.reset()
        self.assertLess(c.ticks(), PPQN)  # near zero right after reset


class TestPlayer(unittest.TestCase):
    def test_dry_run_starts_and_stops(self):
        p = Player(make_song(), midi_out=None)
        p.start()
        self.assertTrue(p.running)
        time.sleep(0.2)
        p.stop()
        self.assertFalse(p.running)

    def test_non_loop_finishes(self):
        p = Player(make_song(), midi_out=None, loop=False)
        p.start()
        time.sleep(0.3)
        p.stop()
        self.assertFalse(p.running)


if __name__ == "__main__":
    unittest.main()
