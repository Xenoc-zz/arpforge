"""Tests for the parameter / MIDI-learn layer."""
import unittest

from arpforge.parameters import Parameter, ParameterBank


class TestParameter(unittest.TestCase):
    def test_numeric_clamp(self):
        p = Parameter("swing", 0.0, min=0.0, max=1.0)
        self.assertEqual(p.set(2.0), 1.0)
        self.assertEqual(p.set(-1.0), 0.0)

    def test_choices(self):
        p = Parameter("rate", 16, choices=[4, 8, 16, 32])
        p.set(8)
        self.assertEqual(p.value, 8)
        with self.assertRaises(ValueError):
            p.set(7)

    def test_cc_mapping_continuous(self):
        p = Parameter("gate", 0.5, min=0.0, max=1.0)
        p.set_from_cc(0)
        self.assertAlmostEqual(p.value, 0.0)
        p.set_from_cc(127)
        self.assertAlmostEqual(p.value, 1.0)

    def test_cc_mapping_choices(self):
        p = Parameter("rate", 16, choices=[4, 8, 16, 32])
        p.set_from_cc(0)
        self.assertEqual(p.value, 4)
        p.set_from_cc(127)
        self.assertEqual(p.value, 32)


class TestParameterBank(unittest.TestCase):
    def setUp(self):
        self.bank = ParameterBank()
        self.bank.add(Parameter("swing", 0.0, min=0.0, max=1.0))
        self.bank.add(Parameter("rate", 16, choices=[4, 8, 16, 32]))

    def test_learn_and_cc(self):
        self.bank.learn("swing", 74)
        self.assertEqual(self.bank["swing"].cc, 74)
        changed = self.bank.on_cc(74, 127)
        self.assertEqual(changed, ["swing"])
        self.assertAlmostEqual(self.bank.get("swing"), 1.0)

    def test_snapshot_roundtrip(self):
        self.bank.set("swing", 0.5)
        self.bank.learn("rate", 20)
        snap = self.bank.snapshot()
        # mutate, then restore
        self.bank.set("swing", 0.0)
        self.bank.restore(snap)
        self.assertAlmostEqual(self.bank.get("swing"), 0.5)
        self.assertEqual(self.bank["rate"].cc, 20)


if __name__ == "__main__":
    unittest.main()
