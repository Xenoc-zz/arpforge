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
        # lead voice (channel 0) stays within the held chord across 2 octaves
        allowed = {57, 60, 64, 69, 72, 76}
        lead = [e for e in ons if e.channel == 0]
        self.assertTrue(all(e.note in allowed for e in lead))
        # bass voice (channel 1) pulses the chord root an octave down
        bass = [e for e in ons if e.channel == 1]
        self.assertTrue(bass)
        self.assertEqual({e.note for e in bass}, {57 - 12})

    def test_no_notes_when_nothing_held(self):
        sink = RecordingSink()
        arp = LiveArp(bpm=120, midi_out=sink)
        arp.start()
        time.sleep(0.3)
        arp.stop()
        self.assertEqual([e for e in sink.events if isinstance(e, NoteOn)], [])


class TestLiveStateRoundTrip(unittest.TestCase):
    """Autosave state: save everything, load into a fresh arp, compare."""

    def test_round_trip_preserves_everything(self):
        import os
        import tempfile
        arp = LiveArp(root=57, scale="natural_minor")
        arp.set_param("density", 0.42)
        arp.set_param("hold_mode", "latch")
        arp.set_param("shape", "down-up")
        arp.set_param("bpm", 96)
        arp.macros.set("Tension", 0.77)
        arp.set_progression([(57, 60, 64)], bars_per_chord=2)
        arp.progression_on = True
        arp.params.learn("gate", 21)
        arp.macros.learn("Density", 22)
        arp.set_manual(True)
        arp.edit_step(1, Step(pitch=72, role="anchor"))

        path = tempfile.mktemp(suffix=".json")
        try:
            arp.save_state(path)
            arp2 = LiveArp(root=48, scale="major")
            self.assertTrue(arp2.load_state(path))
            self.assertEqual(arp2.root, 57)
            self.assertEqual(arp2.scale, "natural_minor")
            self.assertEqual(arp2.params.get("hold_mode"), "latch")
            self.assertEqual(arp2.params.get("shape"), "down-up")
            self.assertEqual(arp2.params.get("bpm"), 96)
            self.assertAlmostEqual(arp2.macros.macros["Tension"].value, 0.77)
            self.assertEqual(arp2.progression, [(57, 60, 64)])
            self.assertEqual(arp2.bars_per_chord, 2)
            self.assertTrue(arp2.progression_on)
            self.assertEqual(arp2.params["gate"].cc, 21)
            self.assertEqual(arp2.macros.macros["Density"].cc, 22)
            self.assertTrue(arp2.manual)
            self.assertEqual(arp2.pattern.steps[1].pitch, 72)
        finally:
            os.remove(path)

    def test_load_missing_returns_false(self):
        arp = LiveArp()
        self.assertFalse(arp.load_state("/nonexistent/arpforge-state.json"))


if __name__ == "__main__":
    unittest.main()


class TestBuildDropPedal(unittest.TestCase):
    """Sustain pedal (CC 64) toggles build -> drop -> normal."""

    def test_cycle(self):
        arp = LiveArp(root=57, scale="natural_minor", bpm=123)
        arp.params.set("build_target", 150.0)
        # press 1 -> build (roll + ramp)
        arp.on_cc(64, 127)
        self.assertEqual(arp._drop_state, 1)
        self.assertEqual(arp._drum_mode, 2)
        self.assertEqual(arp._bass_mode, 1)
        self.assertEqual(arp._ramp_to, 150.0)
        # press 2 -> drop (stomper + pump at peak)
        arp.on_cc(64, 127)
        self.assertEqual(arp._drop_state, 2)
        self.assertEqual(arp._drum_mode, 1)
        self.assertEqual(arp._bass_mode, 2)
        self.assertEqual(arp._clock.bpm, 150.0)
        # press 3 -> reset (normal + home tempo)
        arp.on_cc(64, 127)
        self.assertEqual(arp._drop_state, 0)
        self.assertEqual(arp._drum_mode, 0)
        self.assertEqual(arp._bass_mode, 0)
        self.assertAlmostEqual(arp._clock.bpm, 123.0, places=3)

    def test_knob_sets_build_target(self):
        arp = LiveArp(root=57, scale="natural_minor", bpm=123)
        self.assertEqual(arp.params.get("build_target"), 150.0)
        arp.on_cc(17, 127)  # K6 max
        self.assertEqual(arp.params.get("build_target"), 240.0)
        arp.on_cc(17, 0)    # K6 min
        self.assertEqual(arp.params.get("build_target"), 60.0)

    def test_expression_pedal_autocalibration(self):
        arp = LiveArp(root=57, scale="natural_minor")
        arp.macros.learn("Tension", 11)
        # establish range (debounced: 2 readings each)
        arp.on_cc(11, 36); arp.on_cc(11, 36)
        arp.on_cc(11, 127); arp.on_cc(11, 127)
        arp.on_cc(11, 36)   # toe-up -> sparse + soft + narrow
        self.assertAlmostEqual(arp.params.get("density"), 0.15, places=2)
        self.assertEqual(arp.params.get("octaves"), 1)
        arp.on_cc(11, 127)  # toe-down -> dense + loud + wide
        self.assertAlmostEqual(arp.params.get("density"), 1.0, places=2)
        self.assertEqual(arp.params.get("octaves"), 4)

    def test_expression_pedal_glitch_ignored(self):
        arp = LiveArp(root=57, scale="natural_minor")
        arp.macros.learn("Tension", 11)
        arp.on_cc(11, 40); arp.on_cc(11, 40)   # real min = 40
        arp.on_cc(11, 127); arp.on_cc(11, 127) # real max = 127
        arp.on_cc(11, 0)    # single stray glitch (dirty pot)
        arp.on_cc(11, 40)   # back to real toe-up
        # the glitch must NOT have locked the min at 0
        self.assertGreaterEqual(arp._expr_min, 40)
        arp.on_cc(11, 40)
        self.assertAlmostEqual(arp.params.get("density"), 0.15, places=2)
