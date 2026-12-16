import unittest

from arpforge.live import DEFAULT_CC_MAP, LiveArp


class TestMappings(unittest.TestCase):
    def test_default_mapping_binds_ccs(self):
        arp = LiveArp(root=57)
        arp.apply_default_mappings()
        b = arp.params.bindings()
        self.assertEqual(b.get("trance_pump"), 1)
        self.assertEqual(b.get("gate"), 12)
        self.assertEqual(b.get("shape"), 70)

    def test_default_map_keys_are_known_params(self):
        arp = LiveArp(root=57)
        for name in DEFAULT_CC_MAP:
            self.assertIn(name, arp.params.params, name)


if __name__ == "__main__":
    unittest.main()
