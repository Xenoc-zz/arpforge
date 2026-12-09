import unittest

from arpforge.macros import Macro, MacroBank, MacroTarget, smoothstep, standard_macros


class FakeParams:
    def __init__(self):
        self.values = {}

    def set(self, name, value):
        self.values[name] = value


class TestSmoothstep(unittest.TestCase):
    def test_endpoints(self):
        self.assertEqual(smoothstep(0.0), 0.0)
        self.assertEqual(smoothstep(1.0), 1.0)

    def test_midpoint(self):
        self.assertEqual(smoothstep(0.5), 0.5)


class TestMacroTarget(unittest.TestCase):
    def test_range_linear(self):
        t = MacroTarget("density", lo=0.2, hi=1.0)
        self.assertAlmostEqual(t.value(0.0), 0.2, places=6)
        self.assertAlmostEqual(t.value(1.0), 1.0, places=6)
        self.assertAlmostEqual(t.value(0.5), 0.6, places=6)

    def test_range_ease(self):
        t = MacroTarget("density", lo=0.0, hi=1.0, curve="ease")
        # ease slows near the ends, so t=0.5 stays 0.5
        self.assertAlmostEqual(t.value(0.5), 0.5, places=6)
        self.assertLess(t.value(0.25), 0.25)   # eased down near the low end

    def test_choices(self):
        t = MacroTarget("shape", kind="choices", choices=("up", "down", "up-down"))
        self.assertEqual(t.value(0.0), "up")
        self.assertEqual(t.value(0.99), "up-down")
        self.assertEqual(t.value(1.0), "up-down")

    def test_reverse(self):
        t = MacroTarget("x", lo=0.0, hi=1.0, reverse=True)
        self.assertAlmostEqual(t.value(0.0), 1.0, places=6)
        self.assertAlmostEqual(t.value(1.0), 0.0, places=6)


class TestMacro(unittest.TestCase):
    def test_apply_writes_all_targets(self):
        p = FakeParams()
        m = Macro("T", [
            MacroTarget("a", lo=0.0, hi=1.0),
            MacroTarget("b", kind="choices", choices=("x", "y")),
        ], value=0.0)
        changed = m.apply(p)
        self.assertEqual(changed, ["a", "b"])
        self.assertAlmostEqual(p.values["a"], 0.0, places=6)
        self.assertEqual(p.values["b"], "x")


class TestMacroBank(unittest.TestCase):
    def setUp(self):
        self.p = FakeParams()
        self.b = MacroBank().bind(self.p)
        self.b.add(Macro("M", [MacroTarget("d", lo=0.0, hi=1.0)]))

    def test_set_applies(self):
        self.b.set("M", 1.0)
        self.assertAlmostEqual(self.p.values["d"], 1.0, places=6)

    def test_set_clamps(self):
        self.b.set("M", 5.0)
        self.assertEqual(self.b["M"].value, 1.0)

    def test_on_cc(self):
        self.b.learn("M", 7)
        changed = self.b.on_cc(7, 127)   # full CC -> value 1.0
        self.assertEqual(changed, ["d"])
        self.assertAlmostEqual(self.p.values["d"], 1.0, places=6)

    def test_snapshot_restore(self):
        self.b.set("M", 0.25)
        self.b.learn("M", 9)
        snap = self.b.snapshot()
        self.b.set("M", 1.0)
        self.b.restore(snap)
        self.assertAlmostEqual(self.b["M"].value, 0.25, places=6)
        self.assertEqual(self.b["M"].cc, 9)


class TestStandardMacros(unittest.TestCase):
    def test_names_and_targets(self):
        ms = standard_macros()
        names = [m.name for m in ms]
        self.assertIn("Tension", names)
        self.assertIn("Density", names)
        self.assertIn("Brightness", names)
        self.assertIn("Complexity", names)
        self.assertIn("Motion", names)
        for m in ms:
            self.assertTrue(m.targets, f"{m.name} has no targets")

    def test_apply_all_to_params(self):
        p = FakeParams()
        for m in standard_macros():
            m.value = 0.0
            m.apply(p)
            m.value = 1.0
            m.apply(p)
        # every target param got a value at both ends
        self.assertTrue(p.values)


if __name__ == "__main__":
    unittest.main()
