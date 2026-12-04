"""Tests for the Anchor + Movement pattern generator."""
import unittest

from arpforge.arplab import generate_pattern
from arpforge.pattern import Pattern


class TestGeneratePattern(unittest.TestCase):
    def setUp(self):
        self.held = [57, 60, 64]  # A minor

    def test_anchor_off_density_full_is_full_arp(self):
        p = generate_pattern(self.held, steps=16, anchor_pattern=0, density=1.0)
        # every step is movement, none rest
        self.assertEqual(len(p.steps), 16)
        self.assertTrue(all(not s.rest for s in p.steps))
        self.assertTrue(all(s.role == "movement" for s in p.steps))

    def test_roles_present(self):
        p = generate_pattern(self.held, steps=16, anchor_pattern=8, density=0.6)
        roles = {s.role for s in p.steps}
        self.assertIn("anchor", roles)
        self.assertIn("movement", roles)

    def test_downbeat_is_anchor(self):
        p = generate_pattern(self.held, steps=16, anchor_pattern=8)
        self.assertEqual(p.steps[0].role, "anchor")

    def test_deterministic(self):
        a = generate_pattern(self.held, steps=16, seed=42)
        b = generate_pattern(self.held, steps=16, seed=42)
        self.assertEqual([s.pitch for s in a.steps], [s.pitch for s in b.steps])
        self.assertEqual([s.role for s in a.steps], [s.role for s in b.steps])

    def test_empty_held(self):
        p = generate_pattern([], steps=16)
        self.assertEqual(len(p.steps), 16)
        self.assertTrue(all(s.rest for s in p.steps))

    def test_anchor_pattern_zero_gives_no_anchor(self):
        p = generate_pattern(self.held, steps=16, anchor_pattern=0, density=0.5)
        self.assertTrue(all(s.role != "anchor" for s in p.steps))


class TestModifiers(unittest.TestCase):
    def setUp(self):
        self.held = [57, 60, 64]

    def test_rhythm_mute(self):
        p = generate_pattern(self.held, steps=16, density=1.0, anchor_pattern=0,
                             rhythm_mode="mute", rhythm_amount=1.0)
        self.assertTrue(all(s.rest for s in p.steps))

    def test_rhythm_double(self):
        p = generate_pattern(self.held, steps=16, density=1.0, anchor_pattern=0,
                             rhythm_mode="double", rhythm_amount=1.0)
        self.assertTrue(all(s.ratchet == 2 for s in p.steps if not s.rest))

    def test_octave_shift(self):
        base = generate_pattern(self.held, steps=16, density=1.0,
                                anchor_pattern=0, seed=1)
        shifted = generate_pattern(self.held, steps=16, density=1.0,
                                   anchor_pattern=0, seed=1,
                                   octave_mode="+1", octave_amount=1.0)
        for a, b in zip(base.steps, shifted.steps):
            if not a.rest:
                self.assertEqual(b.pitch, a.pitch + 12)

    def test_mod_deterministic(self):
        kw = dict(steps=16, density=1.0, anchor_pattern=0,
                  rhythm_mode="double", rhythm_amount=0.5, mod_seed=7)
        a = generate_pattern(self.held, **kw)
        b = generate_pattern(self.held, **kw)
        self.assertEqual([s.ratchet for s in a.steps], [s.ratchet for s in b.steps])


if __name__ == "__main__":
    unittest.main()
