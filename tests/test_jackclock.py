"""Tests for the JACK clock (struct layout guard; no JACK connection needed)."""
import ctypes
import unittest

from arpforge.jackclock import _JackPosition


class TestJackPositionLayout(unittest.TestCase):
    def test_size_and_offsets(self):
        # jack2 jack_position_t ABI: 136 bytes, BBT fields at fixed offsets
        self.assertEqual(ctypes.sizeof(_JackPosition), 136)
        self.assertEqual(_JackPosition.bar.offset, 28)
        self.assertEqual(_JackPosition.beat.offset, 32)
        self.assertEqual(_JackPosition.tick.offset, 36)
        self.assertEqual(_JackPosition.beats_per_bar.offset, 48)
        self.assertEqual(_JackPosition.ticks_per_beat.offset, 56)
        self.assertEqual(_JackPosition.beats_per_minute.offset, 64)


if __name__ == "__main__":
    unittest.main()
