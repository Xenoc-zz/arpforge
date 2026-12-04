import unittest

from arpforge.lfo import LFO, wave_value


class TestWaveValue(unittest.TestCase):
    def test_sine(self):
        self.assertAlmostEqual(wave_value("sine", 0.0), 0.0, places=6)
        self.assertAlmostEqual(wave_value("sine", 0.25), 1.0, places=6)
        self.assertAlmostEqual(wave_value("sine", 0.75), -1.0, places=6)

    def test_square(self):
        self.assertEqual(wave_value("square", 0.1), 1.0)
        self.assertEqual(wave_value("square", 0.6), -1.0)

    def test_saw(self):
        self.assertAlmostEqual(wave_value("saw", 0.0), -1.0, places=6)
        self.assertAlmostEqual(wave_value("saw", 0.5), 0.0, places=6)
        self.assertAlmostEqual(wave_value("saw", 1.0), 1.0, places=6)

    def test_triangle(self):
        self.assertAlmostEqual(wave_value("triangle", 0.0), -1.0, places=6)
        self.assertAlmostEqual(wave_value("triangle", 0.25), 0.0, places=6)
        self.assertAlmostEqual(wave_value("triangle", 0.5), 1.0, places=6)


class TestLFO(unittest.TestCase):
    def test_value_range(self):
        lfo = LFO(waveform="sine", rate=1.0, depth=1.0, offset=0.5)
        for t in (0.0, 0.1, 0.25, 0.5, 0.9):
            self.assertTrue(0 <= lfo.value(t) <= 127)

    def test_sine_peak_to_peak(self):
        lfo = LFO(waveform="sine", rate=1.0, depth=1.0, offset=0.5)
        # at phase 0.25 -> sin = 1 -> offset+depth*1 = 1.0 -> 127
        self.assertEqual(lfo.value(0.25), 127)
        # at phase 0.75 -> sin = -1 -> offset-depth*1 = 0.0 -> 0
        self.assertEqual(lfo.value(0.75), 0)

    def test_deterministic(self):
        lfo = LFO(waveform="random", rate=0.5)
        self.assertEqual(lfo.value(1.0), lfo.value(1.0))
        # same cycle index -> same value
        self.assertEqual(lfo.value(2.0), lfo.value(2.0))

    def test_cc_message(self):
        lfo = LFO(waveform="sine", rate=1.0, cc=7, channel=2)
        ch, cc, val = lfo.cc_message(0.25)
        self.assertEqual((ch, cc, val), (2, 7, 127))


if __name__ == "__main__":
    unittest.main()
