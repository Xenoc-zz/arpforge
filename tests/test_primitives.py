"""Smoke tests for the Phase 1 UI primitives (offscreen Qt)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest

from PySide6.QtWidgets import QApplication, QWidget

_app = None


def _get_app():
    global _app
    if _app is None:
        _app = QApplication.instance() or QApplication([])
    return _app


class TestPrimitives(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _get_app()

    def test_knob(self):
        from arpforge.ide.primitives import Knob
        k = Knob("Tension")
        vals = []
        k.valueChanged.connect(vals.append)
        k.set_range(0.15, 1.0)
        k.set_value(0.62)
        self.assertAlmostEqual(k.value(), 0.62, places=6)
        # programmatic set is silent (avoids feedback loops)
        self.assertFalse(vals)

    def test_segmented_control(self):
        from arpforge.ide.primitives import SegmentedControl
        seg = SegmentedControl(["Off", "Hold", "Latch", "Chord"])
        seg.set_current("Latch")
        self.assertEqual(seg.current(), "Latch")

    def test_collapsible_section(self):
        from arpforge.ide.primitives import CollapsibleSection
        sec = CollapsibleSection("Anchor")
        sec.addWidget(QWidget())
        sec._header.setChecked(False)
        sec._header.setChecked(True)


if __name__ == "__main__":
    unittest.main()
