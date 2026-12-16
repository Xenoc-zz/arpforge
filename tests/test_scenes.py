import os
import unittest

from arpforge.live import LiveArp


class TestScenes(unittest.TestCase):
    def test_save_recall_delete(self):
        arp = LiveArp(root=57, scale="dorian", bpm=138)
        path = "/tmp/arpforge-test-scenes.json"
        if os.path.exists(path):
            os.remove(path)
        arp.set_param("shape", "down")
        arp.set_param("trance_gate", "stab")
        arp.save_scene("drop", path=path)
        self.assertIn("drop", arp.list_scenes(path))

        arp.set_param("shape", "up")
        arp.set_param("trance_gate", "off")
        self.assertTrue(arp.recall_scene("drop", path=path))
        self.assertEqual(arp.params.get("shape"), "down")
        self.assertEqual(arp.params.get("trance_gate"), "stab")

        self.assertTrue(arp.delete_scene("drop", path=path))
        self.assertNotIn("drop", arp.list_scenes(path))
        os.remove(path)


if __name__ == "__main__":
    unittest.main()
