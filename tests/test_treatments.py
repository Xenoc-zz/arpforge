import unittest

from arpforge.arplab import generate_pattern
from arpforge.treatments import (
    RHYTHM_PRESETS, apply_octave_spread, parse_rhythm, rhythm_at, select_tones,
)


class TestRhythm(unittest.TestCase):
    def test_parse_symbols(self):
        steps = parse_rhythm("-x_=.")
        self.assertEqual(len(steps), 5)
        self.assertTrue(steps[0].active)
        self.assertEqual(steps[0].accent, 1.0)
        self.assertEqual(steps[1].accent, 1.3)
        self.assertEqual(steps[2].accent, 0.6)
        self.assertEqual(steps[3].gate, 1.5)
        self.assertFalse(steps[4].active)

    def test_ignores_non_symbols(self):
        steps = parse_rhythm("x - x")
        self.assertEqual(len(steps), 3)

    def test_presets_exist(self):
        self.assertIn("Gallop", RHYTHM_PRESETS)
        self.assertIn("Tresillo", RHYTHM_PRESETS)
        self.assertIn("Clave (3-2)", RHYTHM_PRESETS)

    def test_rhythm_at_cycles(self):
        steps = parse_rhythm("x-")
        self.assertEqual(rhythm_at(steps, 0).accent, 1.3)
        self.assertEqual(rhythm_at(steps, 1).accent, 1.0)
        self.assertEqual(rhythm_at(steps, 2).accent, 1.3)


class TestToneSelector(unittest.TestCase):
    def test_all(self):
        self.assertEqual(select_tones([0, 4, 7, 11], "all"), [0, 4, 7, 11])

    def test_root(self):
        self.assertEqual(select_tones([0, 4, 7], "root"), [0])

    def test_shell_removes_fifth(self):
        # Cmaj7: root 0, 3rd 4, 5th 7, 7th 11 -> shell drops the 5th
        self.assertEqual(select_tones([0, 4, 7, 11], "shell"), [0, 4, 11])

    def test_top_tones_drops_root(self):
        self.assertEqual(select_tones([0, 4, 7, 11], "top_tones"), [4, 7, 11])

    def test_root_5(self):
        self.assertEqual(select_tones([0, 4, 7], "root_5"), [0, 7])


class TestOctaveSpread(unittest.TestCase):
    def test_linear_identity(self):
        self.assertEqual(apply_octave_spread([60, 64, 67], "linear"), [60, 64, 67])

    def test_expanding(self):
        self.assertEqual(apply_octave_spread([60, 64, 67, 71], "expanding"),
                         [60, 64, 79, 83])

    def test_converging(self):
        self.assertEqual(apply_octave_spread([60, 64, 67, 71], "converging"),
                         [72, 76, 67, 71])

    def test_root_bass(self):
        self.assertEqual(apply_octave_spread([60, 64, 67], "root_bass"),
                         [48, 64, 48])


class TestIntegration(unittest.TestCase):
    def setUp(self):
        self.held = [57, 60, 64, 67]  # Am7

    def test_tone_selector_shell(self):
        p = generate_pattern(self.held, steps=16, density=1.0, anchor_pattern=0,
                             seed=1, tone_selector="shell")
        pitches = {s.pitch for s in p.steps if not s.rest}
        self.assertIn(57, pitches)   # root
        self.assertIn(60, pitches)   # 3rd
        self.assertIn(67, pitches)   # 7th
        self.assertNotIn(64, pitches)  # 5th dropped

    def test_rhythm_spec_mutes_most(self):
        p = generate_pattern(self.held, steps=16, density=1.0, anchor_pattern=0,
                             seed=1, rhythm_spec="x...............")
        self.assertFalse(p.steps[0].rest)
        self.assertTrue(all(s.rest for s in p.steps[1:]))

    def test_rhythm_spec_accents(self):
        p = generate_pattern(self.held, steps=16, density=1.0, anchor_pattern=0,
                             seed=1, rhythm_spec="x-")
        sounding = [s for s in p.steps if not s.rest]
        self.assertGreater(len(sounding), 0)
        # accent on even indices (x), normal on odd (-)
        self.assertGreater(sounding[0].velocity, sounding[1].velocity)

    def test_octave_spread_deterministic(self):
        kw = dict(steps=16, density=1.0, anchor_pattern=0, seed=1,
                  octave_spread="root_bass")
        a = generate_pattern(self.held, **kw)
        b = generate_pattern(self.held, **kw)
        self.assertEqual([s.pitch for s in a.steps], [s.pitch for s in b.steps])

    def test_defaults_unchanged(self):
        # with no treatments, generation matches the previous behavior (no crash)
        p = generate_pattern(self.held, steps=16, density=0.6)
        self.assertGreater(len(p.steps), 0)


if __name__ == "__main__":
    unittest.main()
