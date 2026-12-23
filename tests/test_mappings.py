import unittest

from arpforge.live import DEFAULT_CC_MAP, LiveArp


class TestMappings(unittest.TestCase):
    def test_default_mapping_binds_ccs(self):
        arp = LiveArp(root=57)
        arp.apply_default_mappings()
        b = arp.params.bindings()
        self.assertEqual(b.get("trance_pump"), 1)
        self.assertEqual(b.get("gate"), 18)
        self.assertEqual(b.get("shape"), 3)
        self.assertEqual(b.get("bpm"), 27)

    def test_reset_to_defaults(self):
        arp = LiveArp(root=57)
        arp.set_param("velocity", 0.1)
        arp.set_param("gate", 0.1)
        arp.reset_to_defaults()
        self.assertGreater(arp.params.get("velocity"), 0.7)
        self.assertGreater(arp.params.get("gate"), 0.6)

    def test_default_map_keys_are_known_params(self):
        arp = LiveArp(root=57)
        for name in DEFAULT_CC_MAP:
            self.assertIn(name, arp.params.params, name)


if __name__ == "__main__":
    unittest.main()
