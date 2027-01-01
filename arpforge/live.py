"""Live arpeggiator (Anchor + Movement model).

Hold a chord (MIDI in / piano) and it plays an *Anchor + Movement* arpeggio:

* **Anchor** — a sparse, downbeat-pulsed groove (1..3 low chord notes).
* **Movement** — melodic notes filling the gaps, shaped and densitied.

Parameters are live-tweakable via MIDI CC (MIDI-learn). The scheduler is
tick-driven and clock-agnostic (internal ``TempoClock`` or ``JackClock``).

Threading model (v0): a single scheduler thread polls MIDI input, updates state,
advances steps and sends output. A GUI can instead drive :meth:`tick` from a
QTimer (single-threaded).
"""
from __future__ import annotations

import json
import os
import random
import threading

from .arplab import generate_pattern
from .clock import PPQN, TempoClock, subdivision_ticks, swing_offset
from .events import NoteOff, NoteOn
from .parameters import Parameter, ParameterBank
from .pattern import Pattern

DEFAULT_MAPPINGS = "~/.config/arpforge/mappings.json"
DEFAULT_STATE = "~/.config/arpforge/state.json"
DEFAULT_SCENES = "~/.config/arpforge/scenes.json"
STATUS_PATH = "~/.config/arpforge/status.txt"

# Default CC -> parameter map for the MPK261 (preset 24 "MidiOut").
# Faders F1-F8 = 18, 21-27; knobs K1-K8 = 3, 9, 14-17, 20, 19; mod wheel = 1.
DEFAULT_CC_MAP = {
    "trance_pump": 1,      # mod wheel
    "gate": 18,            # F1
    "density": 21,         # F2
    "velocity": 22,        # F3
    "swing": 23,           # F4
    "octave_amount": 24,   # F5
    "rhythm_amount": 25,   # F6
    "humanize": 26,        # F7
    "bpm": 27,             # F8 — speed
    "shape": 3,            # K1
    "octaves": 9,          # K2
    "trance_gate": 14,     # K3
    "trance_gate_len": 15, # K4
    "anchor_pattern": 16,  # K5
    "build_target": 17,    # K6 — where the build pedal peaks (BPM)
    "bass_level": 20,      # K7 — bass voice level (0=off, 1=full)
}

# params whose change requires regenerating the pattern (vs. applied live)
_REGEN = {"steps", "anchor_pattern", "anchor_notes", "shape", "density",
          "octaves", "anchor_on", "seed", "rhythm_mode", "rhythm_amount",
          "octave_mode", "octave_amount", "mod_seed",
          "tone_selector", "octave_spread", "rhythm_spec",
          "trance_gate", "trance_gate_len", "trance_pump"}


class LiveArp:
    def __init__(self, *, root: int = 48, scale: str = "natural_minor",
                 bpm: float = 120.0, midi_out=None, midi_in=None,
                 osc_out=None, clock=None, mappings_path: str | None = None):
        self.root = root
        self.scale = scale
        self.midi_out = midi_out
        self.midi_in = midi_in
        self.osc_out = osc_out
        self.mappings_path = mappings_path
        self._clock = clock if clock is not None else TempoClock(bpm)

        self.params = ParameterBank(name="live")
        p = self.params.add
        p(Parameter("steps", 16, choices=[4, 8, 12, 16, 24, 32, 48, 64]))
        p(Parameter("anchor_on", True, choices=[False, True]))
        p(Parameter("anchor_pattern", 8, 0, 63))
        p(Parameter("anchor_notes", 1, choices=[1, 2, 3]))
        p(Parameter("shape", "up", choices=["up", "down", "up-down",
                                             "down-up", "random"]))
        p(Parameter("density", 0.6, 0.0, 1.0))
        p(Parameter("octaves", 2, choices=[1, 2, 3, 4]))
        p(Parameter("gate", 0.7, 0.05, 1.0))
        p(Parameter("velocity", 0.8, 0.0, 1.0))
        p(Parameter("rate", 16, choices=[4, 8, 16, 32]))
        p(Parameter("swing", 0.0, 0.0, 1.0))
        p(Parameter("humanize", 0.0, 0.0, 1.0))
        p(Parameter("seed", 0, 0, 9999))
        p(Parameter("mutation", 1.0, 0.0, 1.0))
        p(Parameter("rhythm_mode", "off",
                    choices=["off", "mute", "double", "triple", "quad"]))
        p(Parameter("rhythm_amount", 0.0, 0.0, 1.0))
        p(Parameter("octave_mode", "off", choices=["off", "-2", "-1", "+1", "+2"]))
        p(Parameter("octave_amount", 0.0, 0.0, 1.0))
        p(Parameter("mod_seed", 0, 0, 9999))
        p(Parameter("tone_selector", "all",
                    choices=["all", "root", "no_fifth", "root_5", "shell", "top_tones"]))
        p(Parameter("octave_spread", "linear",
                    choices=["linear", "octave_up", "root_bass", "expanding", "converging"]))
        p(Parameter("rhythm_spec", ""))
        p(Parameter("trance_gate", "off",
                    choices=["off", "offbeat_8", "straight_16", "roll", "stab"]))
        p(Parameter("trance_gate_len", 0.5, 0.05, 1.0))
        p(Parameter("trance_pump", 0.0, 0.0, 1.0))
        p(Parameter("bpm", bpm, 40.0, 240.0))
        p(Parameter("build_target", 150.0, 60.0, 240.0))  # build pedal peaks here
        p(Parameter("bass_level", 0.5, 0.0, 1.0))         # bass voice level (knob)
        p(Parameter("hold_mode", "none",
                    choices=["none", "hold_all", "latch", "chord", "toggle"]))

        # performance macros (one knob -> several linked parameters)
        from .macros import MacroBank, standard_macros
        self.macros = MacroBank().bind(self)
        for m in standard_macros():
            self.macros.add(m)

        self.down: set[int] = set()   # keys physically held
        self.held: set[int] = set()   # notes the arp plays
        self.pattern: Pattern = Pattern(name="empty", steps=[],
                                        pitch_mode="absolute")
        self.manual = False
        self.progression: list[tuple[int, ...]] = []
        self.bars_per_chord = 1
        self.progression_on = False
        self._prog_idx = -1
        self._step_index = 0
        self.last_note: int | None = None
        self.last_cc: int | None = None
        self.last_cc_value: int | None = None
        self._sounding: dict[int, list[int]] = {}  # note -> note-off ticks (one per note-on)
        self._pending_onsets: list[tuple] = []     # (on_tick, note, vel, dur)
        self._learn_targets: list[str] = []
        self._learn_macro: str | None = None
        self._learn_progression = False
        self.progression_cc: int | None = None
        self.scene_trigger_cc: int | None = None   # manual next-scene CC (off by default)
        self.expression_cc = 11                  # expression pedal -> macro sweep
        self.expression_cycle_cc = 65            # portamento switch -> next macro
        self.save_scene_cc: int | None = 66      # spare CC: save state as a scene
        self.drum_mode_cc: int | None = 67       # CC 67: cycle drum mode
        self.bass_mode_cc: int | None = 68       # CC 68: cycle bass mode
        self.build_drop_cc: int | None = 64      # sustain pedal -> build/drop toggle
        self._drop_state = 0                     # 0=normal 1=build 2=drop
        self._build_start_bpm = 120.0
        self._expr_min: int | None = None        # expression pedal auto-calibration
        self._expr_max: int | None = None
        self._expr_lo: int | None = None        # pending low (debounced)
        self._expr_hi: int | None = None        # pending high (debounced)
        self.build_bars = 4                      # bars over which the build ramps
        self._learn_scene_trigger = False
        self.scene_index = -1
        self.scene_timeline: list[tuple[int, str]] = []   # (bar, scene_name)
        self._timeline_start_tick = 0
        self._timeline_fired: set = set()
        self._ramp_to: float | None = None
        self._ramp_from = 0.0
        self._ramp_bars = 0
        self._ramp_bar = 0
        self._drum_mode = 0
        self._bass_mode = 0
        self._bass_sounding: dict[int, list[int]] = {}
        self._bass_step = 0
        self._bass_last_tick = 0
        self._bass_active = False
        self._last_tick = 0
        self._tick16 = 0
        self._last_bar = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

        if self.mappings_path:
            self.load_mappings(self.mappings_path)
        # Expression pedal (CC 11) -> Tension macro, unless a saved mapping
        # already bound the expression pedal to a macro.
        if self.current_expression_target() is None:
            self.macros.learn("Tension", 11)
        # Default param CC bindings (the MPK faders/knobs control these params).
        for name, cc in DEFAULT_CC_MAP.items():
            param = self.params.params.get(name)
            if param is not None and param.cc is None:
                param.cc = cc
        # scene timeline ("_timeline": [[bar, name], ...]) from scenes.json
        self.scene_timeline = [tuple(item) for item in
                               self.load_scenes().get("_timeline", [])]
        self._write_status()

    # --- input handlers (called from the scheduler thread's poll) ---------
    def learn(self, param: str) -> None:
        if param in self.params.params:
            self._learn_targets.append(param)

    def learn_macro(self, name: str) -> None:
        """Bind the next incoming CC to the named macro."""
        if name in self.macros.macros:
            self._learn_macro = name

    def learn_progression(self) -> None:
        """Bind the next incoming CC to the progression preset selector."""
        self._learn_progression = True

    def learn_scene_trigger(self) -> None:
        """Bind the next incoming CC to "recall next scene" (footswitch/pad)."""
        self._learn_scene_trigger = True

    def apply_default_mappings(self) -> None:
        """Bind a sensible default CC map for the MPK261."""
        self.params.set_bindings(dict(DEFAULT_CC_MAP))
        # Pedals: expression -> Tension macro (sweep the build), switches -> scenes.
        self.macros.learn("Tension", 11)   # CC 11 = expression pedal
        self.scene_trigger_cc = None        # manual next-scene off (timeline drives scenes)
        self.build_drop_cc = 64             # CC 64 = sustain pedal -> build/drop toggle
        self.expression_cycle_cc = 65       # CC 65 = portamento switch -> next macro
        if self.mappings_path:
            self.save_mappings(self.mappings_path)

    def reset_to_defaults(self) -> None:
        """Restore every parameter to its default value (one-click sanity)."""
        for p in self.params.params.values():
            p.value = p.default
        if isinstance(self._clock, TempoClock):
            self._clock.set_bpm(self.params.get("bpm"))
        self._refresh()

    def _scene_names(self) -> list[str]:
        """Scenes in playback order (explicit _order, else alphabetical)."""
        names = self.list_scenes()
        order = self.load_scenes().get("_order", [])
        if order:
            ordered = [n for n in order if n in names]
            ordered += [n for n in names if n not in ordered]
            return ordered
        return names

    def _recall_next_scene(self) -> None:
        """Step to the next scene in order; stop at the end unless looping."""
        names = self._scene_names()
        if not names:
            return
        nxt = self.scene_index + 1
        if nxt >= len(names):
            if not self.load_scenes().get("_loop", False):
                return  # end of scenes: stop
            nxt = 0
        self.scene_index = nxt
        self.recall_scene(names[nxt])
        self._write_status()

    def set_scene_timeline(self, items) -> None:
        """Set the scene timeline: a list of (bar, scene_name) pairs."""
        self.scene_timeline = sorted(tuple(i) for i in items)
        self._timeline_fired = set()
        scenes = self.load_scenes()
        scenes["_timeline"] = [[b, n] for b, n in self.scene_timeline]
        p = self._scenes_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(scenes, open(p, "w"), indent=2)

    def reset_scene_timeline(self) -> None:
        """Restart the tape from the current clock position."""
        self._timeline_start_tick = self._clock.ticks()
        self._timeline_fired = set()

    def ramp_to(self, target_bpm: float, bars: int) -> None:
        """Start a stepped tempo ramp to target_bpm over 'bars' bars."""
        self._ramp_from = self._clock.bpm
        self._ramp_to = float(target_bpm)
        self._ramp_bars = max(1, bars)
        self._ramp_bar = 0

    def set_drum_mode(self, mode: int) -> None:
        """Set the drum directive (0=normal 1=stomper 2=roll 3=solo)."""
        self._drum_mode = min(3, max(0, mode))
        if self.midi_out is not None:
            getattr(self.midi_out, "drum_mode", lambda m: None)(self._drum_mode)

    def set_bass_mode(self, mode: int) -> None:
        """Set the bass voice mode (0=normal 1=roll 2=pump)."""
        self._bass_mode = min(2, max(0, mode))

    # --- build / drop pedal (sustain switch) ------------------------------
    def _build_drop_toggle(self) -> None:
        """Cycle the build/drop pedal: normal -> build -> drop -> normal."""
        if self._drop_state == 0:
            self.trigger_build()
        elif self._drop_state == 1:
            self.trigger_drop()
        else:
            self.reset_drop()

    def trigger_build(self) -> None:
        """Build: drums+bass go to roll, BPM ramps up to the target."""
        self._build_start_bpm = self._clock.bpm
        self._drop_state = 1
        self.set_drum_mode(2)   # roll
        self.set_bass_mode(1)   # roll
        self.ramp_to(self.params.get("build_target"), self.build_bars)

    def trigger_drop(self) -> None:
        """Drop: stomper + pump bass land at the peak BPM."""
        self._drop_state = 2
        self._ramp_to = None
        if isinstance(self._clock, TempoClock):
            self._clock.set_bpm(self.params.get("build_target"))
        self.set_drum_mode(1)   # stomper
        self.set_bass_mode(2)   # pump

    def reset_drop(self) -> None:
        """Back to normal: drums/bass normal, BPM returns to the pre-build tempo."""
        self._drop_state = 0
        self._ramp_to = None
        if isinstance(self._clock, TempoClock):
            self._clock.set_bpm(self._build_start_bpm)
        self.set_drum_mode(0)
        self.set_bass_mode(0)

    def _schedule_bass_step(self, at_tick: int) -> None:
        """Play one bass pulse: the chord root, an octave or two down."""
        chord = self._active_chord()
        if not chord:
            return
        note = min(chord) - 12
        while note > 60:
            note -= 12
        while note < 24:
            note += 12
        level = self.params.get("bass_level")   # 0.0 (off) .. 1.0 (full)
        if level <= 0.0:
            return
        if self._bass_mode == 2:      # pump: downbeat accent, soft offbeat
            vel = int(127 * level * (0.9 if self._bass_step % 2 == 0 else 0.5))
        else:                          # normal 8ths / roll 16ths (under the lead)
            vel = int(127 * level * (0.8 if self._bass_mode == 0 else 0.65))
        self._bass_step += 1
        bass_ticks = PPQN // 2 if self._bass_mode != 1 else PPQN // 4
        dur = int(bass_ticks * 0.85)
        self._send(NoteOn(note, vel, channel=1))
        self._bass_sounding.setdefault(note, []).append(at_tick + dur)

    def _expire_bass(self, now_tick: int) -> None:
        """Send due bass note-offs (channel 1)."""
        for note in list(self._bass_sounding):
            offs = self._bass_sounding[note]
            due = 0
            while due < len(offs) and offs[due] <= now_tick:
                due += 1
            for _ in range(due):
                self._send(NoteOff(note, channel=1))
            if due == len(offs):
                del self._bass_sounding[note]
            else:
                self._bass_sounding[note] = offs[due:]

    def set_bpm_ramp(self, target_bpm: float, bars: int) -> None:
        """Set the scene's BPM ramp (target + bars) and start it."""
        self.ramp_to(target_bpm, bars)

    def _save_next_scene(self) -> str:
        """Snapshot the current state as 'scene-N' (auto-numbered)."""
        n = 0
        for name in self.list_scenes():
            if name.startswith("scene-"):
                try:
                    n = max(n, int(name.split("-", 1)[1]))
                except ValueError:
                    pass
        name = f"scene-{n + 1}"
        self.save_scene(name)
        return name

    def _write_status(self) -> None:
        """Write a human-readable status snapshot for arpforge status."""
        path = os.path.expanduser(STATUS_PATH)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        expr = self.current_expression_target() or "-"
        lines = [
            "expression -> " + expr,
            "velocity   " + f"{self.params.get('velocity'):.2f}",
            "bpm        " + f"{self.params.get('bpm'):.0f}",
            "octaves    " + f"{self.params.get('octaves')}",
            "density    " + f"{self.params.get('density'):.2f}",
            "gate       " + f"{self.params.get('gate'):.2f}",
        ]
        with open(path, "w") as f:
            f.write(chr(10).join(lines))

    def current_expression_target(self) -> str | None:
        """Which macro the expression pedal (CC 11) currently drives."""
        for name, m in self.macros.macros.items():
            if m.cc == self.expression_cc:
                return name
        return None

    def cycle_expression_target(self) -> str | None:
        """Move the expression pedal to the next macro; returns its name.

        Resets params to defaults first so each macro starts from a clean slate
        instead of inheriting the previous macro's leftover values."""
        self.reset_to_defaults()
        names = list(self.macros.macros.keys())
        if not names:
            return None
        cur = self.current_expression_target()
        cur_idx = names.index(cur) if cur in names else -1
        if cur_idx >= 0:
            self.macros.macros[names[cur_idx]].cc = None
        nxt = names[(cur_idx + 1) % len(names)]
        self.macros.learn(nxt, self.expression_cc)
        if self.mappings_path:
            self.save_mappings(self.mappings_path)
        self._write_status()
        return nxt

    def note_on(self, note: int) -> None:
        mode = self.params.get("hold_mode")
        first = not self.down
        self.down.add(note)
        if mode == "none":
            self.held.add(note)
        elif mode == "hold_all":
            self.held.add(note)
        elif mode == "latch":
            if first:
                self.held.clear()
            self.held.add(note)
        elif mode == "chord":
            self.held.add(note)
        elif mode == "toggle":
            if note in self.held:
                self.held.discard(note)
            else:
                self.held.add(note)
        if not self.held:
            self._all_notes_off()
        if first:
            self._step_index = 0
        self._refresh()

    def note_off(self, note: int) -> None:
        mode = self.params.get("hold_mode")
        self.down.discard(note)
        if mode == "none":
            self.held.discard(note)
        elif mode == "chord":
            if not self.down:
                self.held.clear()
        if not self.held:
            self._all_notes_off()
        self._refresh()

    def clear(self) -> None:
        """Clear all held/latched notes (the 'Clear' button)."""
        self.held.clear()
        self.down.clear()
        self._all_notes_off()
        self._refresh()

    def on_cc(self, cc: int, value: int) -> None:
        self.last_cc = cc
        self.last_cc_value = value
        # Auto-calibrate the expression pedal: map its physical range (e.g.
        # 36..127, not 0..127) onto the full sweep so the macro uses its whole
        # range. Debounced: a new extreme needs a 2nd reading before it expands
        # the range, so a stray spike from a dirty pot can't lock it.
        if cc == self.expression_cc:
            if self._expr_min is None:
                self._expr_min = self._expr_max = value
            if value < self._expr_min:
                if self._expr_lo is not None:
                    self._expr_min = min(value, self._expr_lo)
                    self._expr_lo = None
                else:
                    self._expr_lo = value
            else:
                self._expr_lo = None
            if value > self._expr_max:
                if self._expr_hi is not None:
                    self._expr_max = max(value, self._expr_hi)
                    self._expr_hi = None
                else:
                    self._expr_hi = value
            else:
                self._expr_hi = None
            if self._expr_max is not None and self._expr_min is not None \
                    and self._expr_max > self._expr_min:
                value = int((value - self._expr_min)
                            / (self._expr_max - self._expr_min) * 127)
        # The MPK261's mod wheel (CC 1) jitters when parked; never let it steal
        # an armed learn (it's already pre-mapped to "pump").
        learn_armed = (self._learn_scene_trigger or self._learn_macro is not None
                       or bool(self._learn_targets) or self._learn_progression)
        if cc == 1 and learn_armed:
            return
        if self._learn_scene_trigger:
            self.scene_trigger_cc = cc
            self._learn_scene_trigger = False
            if self.mappings_path:
                self.save_mappings(self.mappings_path)
        if self.scene_trigger_cc is not None and cc == self.scene_trigger_cc and value >= 64:
            self._recall_next_scene()
        if cc == self.expression_cycle_cc and value >= 64:
            self.cycle_expression_target()
        if self.save_scene_cc is not None and cc == self.save_scene_cc and value >= 64:
            self._save_next_scene()
        if self.build_drop_cc is not None and cc == self.build_drop_cc and value >= 64:
            self._build_drop_toggle()
        if self.drum_mode_cc is not None and cc == self.drum_mode_cc and value >= 64:
            self.set_drum_mode((self._drum_mode + 1) % 4)
        if self.bass_mode_cc is not None and cc == self.bass_mode_cc and value >= 64:
            self.set_bass_mode((self._bass_mode + 1) % 3)
        if self._learn_macro is not None:
            self.macros.learn(self._learn_macro, cc)
            self._learn_macro = None
            if self.mappings_path:
                self.save_mappings(self.mappings_path)
        if self._learn_targets:
            self.params.learn(self._learn_targets.pop(0), cc)
            if self.mappings_path:
                self.save_mappings(self.mappings_path)
        if self._learn_progression:
            self.progression_cc = cc
            self._learn_progression = False
            if self.mappings_path:
                self.save_mappings(self.mappings_path)
        if self.progression_cc is not None and cc == self.progression_cc:
            from .progression import PRESETS, get
            names = list(PRESETS.keys())
            idx = min(len(names) - 1, int(value / 128 * len(names)))
            self.set_progression(get(names[idx]))
            self.progression_on = True
        changed = self.params.on_cc(cc, value)
        changed += self.macros.on_cc(cc, value)
        if _REGEN & set(changed):
            self._refresh()
        if "bpm" in changed and isinstance(self._clock, TempoClock):
            self._clock.set_bpm(self.params.get("bpm"))
        if self.osc_out is not None:
            for name in changed:
                self._send_osc(f"/arp/param/{name}", self.params.get(name))
        if changed:
            self._write_status()

    def set_param(self, name: str, value) -> None:
        """Set a parameter programmatically (GUI), mirroring CC behaviour."""
        self.params.set(name, value)
        if name in _REGEN:
            self._refresh()
        if name == "bpm" and isinstance(self._clock, TempoClock):
            self._clock.set_bpm(value)

    def release_all(self) -> None:
        self._all_notes_off()

    @property
    def step_index(self) -> int:
        return self._step_index

    # --- state ------------------------------------------------------------
    def _active_chord(self):
        if self.progression_on and self.progression:
            return self.progression[self._prog_idx % len(self.progression)]
        return self.held

    def _refresh(self) -> None:
        if self.manual:
            return
        chord = self._active_chord()
        if chord:
            self.pattern = generate_pattern(
                chord,
                steps=self.params.get("steps"),
                anchor_pattern=self.params.get("anchor_pattern")
                if self.params.get("anchor_on") else 0,
                anchor_notes=self.params.get("anchor_notes"),
                shape=self.params.get("shape"),
                density=self.params.get("density"),
                octaves=self.params.get("octaves"),
                seed=int(self.params.get("seed")),
                rhythm_mode=self.params.get("rhythm_mode"),
                rhythm_amount=self.params.get("rhythm_amount"),
                octave_mode=self.params.get("octave_mode"),
                octave_amount=self.params.get("octave_amount"),
                mod_seed=int(self.params.get("mod_seed")),
                tone_selector=self.params.get("tone_selector"),
                octave_spread=self.params.get("octave_spread"),
                rhythm_spec=self.params.get("rhythm_spec"),
                trance_gate=self.params.get("trance_gate"),
                trance_gate_len=self.params.get("trance_gate_len"),
                trance_pump=self.params.get("trance_pump"),
            )
        else:
            self.pattern = Pattern(name="empty", steps=[], pitch_mode="absolute")

    def set_progression(self, chords, bars_per_chord: int = 1) -> None:
        self.progression = [tuple(sorted(c)) for c in chords]
        self.bars_per_chord = max(1, bars_per_chord)
        self._prog_idx = -1
        self._refresh()

    def set_manual(self, on: bool) -> None:
        """Toggle manual (user-edited) pattern mode.

        In manual mode the pattern is NOT regenerated on chord/param changes;
        it is edited step-by-step via :meth:`edit_step`. Turning it off
        regenerates from the current parameters.
        """
        self.manual = on
        if not on:
            self._refresh()

    def edit_step(self, index: int, step) -> None:
        """Set one step in manual mode. ``step`` is a Step or None (delete)."""
        from .pattern import Step as _Step
        if not self.manual:
            self.set_manual(True)
        n = self.params.get("steps")
        if len(self.pattern.steps) != n:
            self.pattern = Pattern(name="manual", pitch_mode="absolute",
                                   steps=[_Step(rest=True) for _ in range(n)])
        self.pattern.steps[index] = step if step is not None else _Step(rest=True)

    def _all_notes_off(self) -> None:
        for note, offs in list(self._sounding.items()):
            for _ in offs:
                self._send(NoteOff(note))
        self._sounding.clear()
        self._pending_onsets.clear()
        for note, offs in list(self._bass_sounding.items()):
            for _ in offs:
                self._send(NoteOff(note, channel=1))
        self._bass_sounding.clear()
        self._bass_active = False

    # --- scheduler --------------------------------------------------------
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self._all_notes_off()
        if self.midi_out is not None:
            getattr(self.midi_out, "panic", lambda: None)()

    def reset(self) -> None:
        if isinstance(self._clock, TempoClock):
            self._clock.reset()
        self._last_tick = self._clock.ticks()
        self._step_index = 0
        self._all_notes_off()

    def _step_ticks(self) -> int:
        return subdivision_ticks(self.params.get("rate"))

    def poll_input(self) -> None:
        """Poll pending MIDI input and apply it (no clock advance, no output).

        Used so the GUI can capture held notes / light the piano even while
        the transport is stopped (MIDI input must not depend on Play running).
        """
        if self.midi_in is None:
            return
        for kind, data in self.midi_in.poll():
            if kind == "note_on":
                note, vel = data
                self.note_off(note) if vel == 0 else self.note_on(note)
            elif kind == "note_off":
                self.note_off(data[0])
            elif kind == "cc":
                self.on_cc(*data)

    def tick(self) -> None:
        self.poll_input()

        now_tick = self._clock.ticks()
        step_ticks = self._step_ticks()

        # scene timeline: fire scenes at their bar positions (the tape)
        if self.scene_timeline:
            bar = (now_tick - self._timeline_start_tick) // (4 * PPQN)
            for b, name in self.scene_timeline:
                if b <= bar and name not in self._timeline_fired:
                    self._timeline_fired.add(name)
                    self.recall_scene(name)

        # advance the chord progression (4/4 bars; see _active_chord)
        if self.progression_on and self.progression:
            chord_ticks = 4 * PPQN * self.bars_per_chord
            idx = (now_tick // chord_ticks) % len(self.progression)
            if idx != self._prog_idx:
                self._prog_idx = idx
                self._refresh()

        if now_tick < self._last_tick or now_tick - self._last_tick > step_ticks * 8:
            self._last_tick = now_tick
            self._all_notes_off()

        for note in list(self._sounding):
            offs = self._sounding[note]
            due = 0
            while due < len(offs) and offs[due] <= now_tick:
                due += 1
            for _ in range(due):
                self._send(NoteOff(note))
            if due == len(offs):
                del self._sounding[note]
            else:
                self._sounding[note] = offs[due:]

        still = []
        for item in self._pending_onsets:
            on_tick, note, vel, dur = item
            if on_tick <= now_tick:
                self._send(NoteOn(note, vel))
                self._sounding.setdefault(note, []).append(on_tick + dur)
            else:
                still.append(item)
        self._pending_onsets = still

        while self._last_tick + step_ticks <= now_tick:
            self._last_tick += step_ticks
            self._schedule_step(self._last_tick)

        # bass voice (channel 1): root-note pulse on its own grid
        # modes: 0=normal (8ths), 1=roll (16ths), 2=pump (8ths w/ downbeat accent)
        self._expire_bass(now_tick)
        if self._active_chord():
            bass_ticks = PPQN // 2 if self._bass_mode != 1 else PPQN // 4
            if not self._bass_active:
                self._bass_active = True
                self._bass_last_tick = now_tick - (now_tick % bass_ticks)
                self._bass_step = 0
            while self._bass_last_tick + bass_ticks <= now_tick:
                self._bass_last_tick += bass_ticks
                self._schedule_bass_step(self._bass_last_tick)
        else:
            self._bass_active = False

    def _schedule_step(self, at_tick: int) -> None:
        steps = self.pattern.steps
        if not steps:
            return
        step = steps[self._step_index % len(steps)]
        self._step_index += 1
        if step.rest:
            return

        step_ticks = self._step_ticks()
        self.last_note = step.pitch

        velocity = self.params.get("velocity") * step.velocity
        humanize = self.params.get("humanize")
        delay = swing_offset(self._step_index, self.params.get("swing"), step_ticks)
        if humanize > 0:
            velocity *= 1.0 + random.uniform(-humanize, humanize)
            delay += int(random.uniform(-humanize, humanize) * step_ticks * 0.3)
        vel = max(1, min(127, int(round(velocity * 127))))
        dur = max(1, int(step_ticks * self.params.get("gate")))
        ratchet = getattr(step, "ratchet", 1)
        if ratchet <= 1:
            self._pending_onsets.append((at_tick + delay, step.pitch, vel, dur))
        else:
            sub = max(1, step_ticks // ratchet)
            sub_dur = max(1, int(sub * self.params.get("gate")))
            for r in range(ratchet):
                self._pending_onsets.append(
                    (at_tick + delay + r * sub, step.pitch, vel, sub_dur))

    def _send(self, event) -> None:
        if self.midi_out is not None:
            self.midi_out.send(event)
        if self.osc_out is not None:
            if isinstance(event, NoteOn):
                self._send_osc("/arp/note", event.note, event.velocity)
            elif isinstance(event, NoteOff):
                self._send_osc("/arp/note_off", event.note)

    def _send_osc(self, address: str, *args) -> None:
        if self.osc_out is not None:
            self.osc_out.send(address, *args)

    def _run(self) -> None:
        self._last_tick = self._clock.ticks()
        self._tick16 = self._last_tick
        self._last_bar = self._last_tick // (4 * PPQN)
        while not self._stop.is_set():
            self.tick()
            self._send_clock()
            self._stop.wait(0.001)

    def _send_clock(self) -> None:
        """Advance the 16th-note tick + bar-reset clock (CC 102/103 — the drum
        brain follows these), plus the BPM ramp. Called by ``_run`` (headless
        thread) and by the IDE's tick loop so both keep the drums in sync."""
        now = self._clock.ticks()
        step16 = PPQN // 4  # a 16th note
        while now - self._tick16 >= step16:
            self._tick16 += step16
            if self.midi_out is not None:
                getattr(self.midi_out, "tick16", lambda: None)()
        bar = now // (4 * PPQN)
        if bar != self._last_bar:
            self._last_bar = bar
            if self.midi_out is not None:
                getattr(self.midi_out, "bar_reset", lambda: None)()
            if self._ramp_to is not None:
                self._ramp_bar += 1
                if self._ramp_bar <= self._ramp_bars:
                    frac = self._ramp_bar / self._ramp_bars
                    new_bpm = self._ramp_from + (self._ramp_to - self._ramp_from) * frac
                    if isinstance(self._clock, TempoClock):
                        self._clock.set_bpm(new_bpm)
                else:
                    self._ramp_to = None

    # --- persistence ------------------------------------------------------
    def save_mappings(self, path: str) -> None:
        path = os.path.expanduser(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {
            "params": self.params.bindings(),
            "macros": {n: m.cc for n, m in self.macros.macros.items()
                       if m.cc is not None},
        }
        with open(path, "w") as f:
            json.dump(data, f, indent=2)

    def load_mappings(self, path: str) -> None:
        path = os.path.expanduser(path)
        if os.path.exists(path):
            with open(path) as f:
                data = json.load(f)
            if isinstance(data, dict) and "params" in data:
                self.params.set_bindings(data.get("params", {}))
                for n, cc in data.get("macros", {}).items():
                    if n in self.macros.macros:
                        self.macros.macros[n].cc = cc
            else:  # legacy format: {param_name: cc}
                self.params.set_bindings(data)

    # --- patch (save/load everything) ------------------------------------
    def save_patch(self, path: str) -> None:
        path = os.path.expanduser(path)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        data = {
            "root": self.root,
            "scale": self.scale,
            "params": self.params.snapshot(),
            "progression": [list(c) for c in self.progression],
            "bars_per_chord": self.bars_per_chord,
            "progression_on": self.progression_on,
            "drum_mode": self._drum_mode,
            "bpm_ramp": self._ramp_to,
            "bpm_ramp_bars": self._ramp_bars,
            "bass_mode": self._bass_mode,
        }
        with open(path, "w") as f:
            json.dump(data, f, indent=2)

    def load_patch(self, path: str) -> None:
        with open(os.path.expanduser(path)) as f:
            data = json.load(f)
        self.root = data.get("root", self.root)
        self.scale = data.get("scale", self.scale)
        self.params.restore(data.get("params", {}))
        self.progression = [tuple(c) for c in data.get("progression", [])]
        self.bars_per_chord = data.get("bars_per_chord", 1)
        self.progression_on = data.get("progression_on", False)
        self._prog_idx = -1
        if isinstance(self._clock, TempoClock):
            self._clock.set_bpm(self.params.get("bpm"))
        drum_mode = data.get("drum_mode", 0)
        if drum_mode:
            self.set_drum_mode(drum_mode)
        self.set_bass_mode(data.get("bass_mode", 0))
        target = data.get("bpm_ramp")
        bars = data.get("bpm_ramp_bars", 0)
        if target is not None and bars > 0:
            self.ramp_to(target, bars)
        else:
            self._ramp_to = None
        self._refresh()

    # --- scenes (named snapshots) -----------------------------------------
    def snapshot_scene(self) -> dict:
        """Current arp state as a scene dict (params + progression + root/scale)."""
        return {
            "root": self.root,
            "scale": self.scale,
            "params": self.params.snapshot(),
            "progression": [list(c) for c in self.progression],
            "bars_per_chord": self.bars_per_chord,
            "progression_on": self.progression_on,
            "drum_mode": self._drum_mode,
            "bpm_ramp": self._ramp_to,
            "bpm_ramp_bars": self._ramp_bars,
            "bass_mode": self._bass_mode,
        }

    def apply_scene(self, scene: dict) -> None:
        """Apply a scene dict and refresh the pattern."""
        self.root = scene.get("root", self.root)
        self.scale = scene.get("scale", self.scale)
        self.params.restore(scene.get("params", {}))
        self.progression = [tuple(c) for c in scene.get("progression", [])]
        self.bars_per_chord = scene.get("bars_per_chord", 1)
        self.progression_on = scene.get("progression_on", False)
        self._prog_idx = -1
        if isinstance(self._clock, TempoClock):
            self._clock.set_bpm(self.params.get("bpm"))
        drum_mode = scene.get("drum_mode", 0)
        if drum_mode:
            self.set_drum_mode(drum_mode)
        self.set_bass_mode(scene.get("bass_mode", 0))
        target = scene.get("bpm_ramp")
        bars = scene.get("bpm_ramp_bars", 0)
        if target is not None and bars > 0:
            self.ramp_to(target, bars)
        else:
            self._ramp_to = None
        self._refresh()

    def _scenes_path(self, path: str | None = None) -> str:
        return os.path.expanduser(path or DEFAULT_SCENES)

    def load_scenes(self, path: str | None = None) -> dict:
        p = self._scenes_path(path)
        if not os.path.exists(p):
            return {}
        try:
            with open(p) as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def list_scenes(self, path: str | None = None) -> list[str]:
        return sorted(n for n in self.load_scenes(path).keys()
                      if n not in ("_order", "_loop", "_timeline"))

    def save_scene(self, name: str, path: str | None = None) -> None:
        name = (name or "").strip()
        if not name:
            return
        scenes = self.load_scenes(path)
        scenes[name] = self.snapshot_scene()
        p = self._scenes_path(path)
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        with open(p, "w") as f:
            json.dump(scenes, f, indent=2)

    def recall_scene(self, name: str, path: str | None = None) -> bool:
        scenes = self.load_scenes(path)
        if name not in scenes:
            return False
        self.apply_scene(scenes[name])
        return True

    def delete_scene(self, name: str, path: str | None = None) -> bool:
        scenes = self.load_scenes(path)
        if name not in scenes:
            return False
        del scenes[name]
        p = self._scenes_path(path)
        with open(p, "w") as f:
            json.dump(scenes, f, indent=2)
        return True

    # --- state (autosave everything) -------------------------------------
    def save_state(self, path: str | None = None) -> str:
        """Persist every tweakable to JSON (params, macros, progression, manual
        pattern). ``path`` defaults to ``~/.config/arpforge/state.json``."""
        from dataclasses import asdict
        path = os.path.expanduser(path or DEFAULT_STATE)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        data = {
            "root": self.root,
            "scale": self.scale,
            "params": self.params.snapshot(),
            "macros": self.macros.snapshot(),
            "progression": [list(c) for c in self.progression],
            "bars_per_chord": self.bars_per_chord,
            "progression_on": self.progression_on,
            "progression_cc": self.progression_cc,
            "scene_trigger_cc": self.scene_trigger_cc,
            "build_bars": self.build_bars,
            "manual": self.manual,
            "manual_pattern": ([asdict(s) for s in self.pattern.steps]
                               if self.manual else None),
        }
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
        return path

    def load_state(self, path: str | None = None) -> bool:
        """Restore a previously-saved state. Returns True if one was loaded."""
        from .pattern import Step
        path = os.path.expanduser(path or DEFAULT_STATE)
        if not os.path.exists(path):
            return False
        with open(path) as f:
            data = json.load(f)
        self.root = data.get("root", self.root)
        self.scale = data.get("scale", self.scale)
        self.params.restore(data.get("params", {}))
        self.macros.restore(data.get("macros", {}))
        self.progression = [tuple(c) for c in data.get("progression", [])]
        self.bars_per_chord = data.get("bars_per_chord", 1)
        self.progression_on = data.get("progression_on", False)
        self.progression_cc = data.get("progression_cc")
        self.scene_trigger_cc = data.get("scene_trigger_cc")
        self.build_bars = data.get("build_bars", 4)
        self.manual = bool(data.get("manual", False))
        mp = data.get("manual_pattern")
        self._prog_idx = -1
        if isinstance(self._clock, TempoClock):
            self._clock.set_bpm(self.params.get("bpm"))
        if self.manual and mp:
            self.pattern = Pattern(name="manual", pitch_mode="absolute",
                                   steps=[Step(**d) for d in mp])
        else:
            self._refresh()
        return True
