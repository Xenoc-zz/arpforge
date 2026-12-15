import unittest

from arpforge.arplab import generate_pattern
from arpforge.treatments import TRANCE_PATTERNS, trance_gate_steps


class TestTranceGate(unittest.TestCase):
    def test_patterns_are_16_steps(self):
        for name, grid in TRANCE_PATTERNS.items():
            self.assertEqual(len(grid), 16, name)

    def test_offbeat_8_sounds_offbeats_only(self):
        steps = trance_gate_steps("offbeat_8", 0.5, 0.0)
        self.assertEqual(len(steps), 16)
        for i, s in enumerate(steps):
            self.assertEqual(s.active, i % 2 == 1, f"step {i}")

    def test_pump_ducks_offbeats(self):
        steps = trance_gate_steps("straight_16", 0.5, 1.0)
        self.assertEqual(steps[0].accent, 1.0)            # downbeat full
        self.assertLess(steps[1].accent, steps[0].accent)  # offbeat ducked
        self.assertLess(steps[1].accent, steps[2].accent)  # offbeat < on-beat

    def test_gate_length_is_absolute(self):
        steps = trance_gate_steps("stab", 0.4, 0.0)
        self.assertEqual(steps[0].gate, 0.4)

    def test_generate_stab_confines_to_stab_steps(self):
        pat = generate_pattern([57, 60, 64], steps=16, trance_gate="stab",
                               trance_gate_len=0.5, trance_pump=0.0)
        sounding = [i for i, s in enumerate(pat.steps) if not s.rest]
        for i in sounding:
            self.assertIn(i, (0, 4, 8, 12))
        self.assertIn(0, sounding)

    def test_off_does_nothing(self):
        a = generate_pattern([57, 60, 64], steps=16, trance_gate="off")
        b = generate_pattern([57, 60, 64], steps=16)
        self.assertEqual([s.rest for s in a.steps],
                         [s.rest for s in b.steps])


if __name__ == "__main__":
    unittest.main()
