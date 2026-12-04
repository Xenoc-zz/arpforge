"""Tests for the live arpeggiator (Anchor+Movement model, hold modes, learn)."""
import time
import unittest

from arpforge.events import NoteOn
from arpforge.live import LiveArp
from arpforge.pattern import Step


class RecordingSink:
    def __init__(self):
        self.events = []

    def send(self, event):
        self.events.append(event)

    def panic(self):
        pass


class TestLiveState(unittest.TestCase):
    def setUp(self):
        self.arp = LiveArp(root=57, scale="natural_minor")

    def test_hold_notes_build_pattern(self):
        for n in (57, 60, 64):
            self.arp.note_on(n)
        self.assertEqual(len(self.arp.pattern.steps), 16)
        self.assertTrue(any(not s.rest for s in self.arp.pattern.steps))

    def test_note_off_clears(self):
        self.arp.note_on(57)
        self.arp.note_off(57)
        self.assertEqual(self.arp.held, set())
        self.assertEqual(self.arp.pattern.steps, [])

    def test_latch_replaces_on_new_chord(self):
        self.arp.set_param("hold_mode", "latch")
        self.arp.note_on(57)
        self.arp.note_off(57)     # latched, still held
        self.assertEqual(self.arp.held, {57})
        self.arp.note_on(60)      # new chord replaces
        self.assertEqual(self.arp.held, {60})

    def test_toggle_mode(self):
        self.arp.set_param("hold_mode", "toggle")
        self.arp.note_on(57)
        self.assertEqual(self.arp.held, {57})
        self.arp.note_on(57)      # play again -> remove
        self.assertEqual(self.arp.held, set())

    def test_clear(self):
        for n in (57, 60, 64):
            self.arp.note_on(n)
        self.arp.clear()
        self.assertEqual(self.arp.held, set())


class TestManualEdit(unittest.TestCase):
    def setUp(self):
        self.arp = LiveArp(root=57, scale="natural_minor")
        for n in (57, 60, 64):
            self.arp.note_on(n)

    def test_edit_step_switches_manual(self):
        self.assertFalse(self.arp.manual)
        self.arp.edit_step(0, Step(pitch=60, role="anchor"))
        self.assertTrue(self.arp.manual)
        self.assertEqual(self.arp.pattern.steps[0].pitch, 60)

    def test_manual_preserves_edits(self):
        self.arp.edit_step(0, Step(pitch=72, role="anchor"))
        self.arp.set_param("density", 0.1)   # would regen, but manual skips
        self.assertEqual(self.arp.pattern.steps[0].pitch, 72)

    def test_manual_off_regenerates(self):
        self.arp.edit_step(0, Step(pitch=72, role="anchor"))
        self.arp.set_manual(False)
        self.assertFalse(self.arp.manual)
        self.assertGreater(len(self.arp.pattern.steps), 0)

    def test_edit_delete_sets_rest(self):
        self.arp.edit_step(3, None)
        self.assertTrue(self.arp.pattern.steps[3].rest)


class TestLiveLearn(unittest.TestCase):
    def test_learn_binds_and_applies_cc(self):
        arp = LiveArp()
        arp.learn("swing")
        arp.on_cc(74, 127)
        self.assertEqual(arp.params["swing"].cc, 74)
        self.assertAlmostEqual(arp.params.get("swing"), 1.0)

    def test_octaves_cc_regenerates(self):
        arp = LiveArp(root=57, scale="natural_minor")
        for n in (57, 60, 64):
            arp.note_on(n)
        n_notes = sum(not s.rest for s in arp.pattern.steps)
        arp.learn("octaves")
        arp.on_cc(75, 0)  # octaves = 1
        self.assertEqual(arp.params.get("octaves"), 1)
        self.assertLessEqual(sum(not s.rest for s in arp.pattern.steps), n_notes)


class TestLiveScheduler(unittest.TestCase):
    def test_plays_notes_when_held(self):
        sink = RecordingSink()
        arp = LiveArp(root=57, scale="natural_minor", bpm=120, midi_out=sink)
        for n in (57, 60, 64):
            arp.note_on(n)
        arp.start()
        time.sleep(0.4)
        arp.stop()
        ons = [e for e in sink.events if isinstance(e, NoteOn)]
        self.assertTrue(ons)
        # all notes within the held chord across 2 octaves
        allowed = {57, 60, 64, 69, 72, 76}
        self.assertTrue(all(e.note in allowed for e in ons))

    def test_no_notes_when_nothing_held(self):
        sink = RecordingSink()
        arp = LiveArp(bpm=120, midi_out=sink)
        arp.start()
        time.sleep(0.3)
        arp.stop()
        self.assertEqual([e for e in sink.events if isinstance(e, NoteOn)], [])


if __name__ == "__main__":
    unittest.main()
