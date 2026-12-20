"""ArpIDE main window and entry point."""
from __future__ import annotations

import os
import random
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QMainWindow, QMenu, QPushButton,
    QScrollArea, QSlider, QSpinBox, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

from ..live import LiveArp
from ..progression import PRESETS, get
from ..theory import note_name
from ..treatments import RHYTHM_PRESETS
from ..ccnames import cc_name
from .controller import ControllerPanel
from .widgets import NoteGrid, Piano


# Synths Arpinator can route its MIDI out to, switchable from the toolbar.
# "Approved" = verified to accept aconnect and make sound. yoshimi is the
# reference (ALSA); synthv1 needs pipewire-jack for audio. Extend freely.
SYNTH_CHOICES = ["yoshimi", "synthv1"]


class MainWindow(QMainWindow):
    def __init__(self, arp: LiveArp | None = None):
        super().__init__()
        self.arp = arp or LiveArp(root=57, scale="natural_minor", bpm=120)
        self._playing = False

        self.setWindowTitle("Arpinator — ArpIDE")
        self.resize(1040, 700)
        self.setStyleSheet(
            "QMainWindow, QDockWidget, QWidget { background: #1b1e24; color: #e6e6e6; }"
            "QLabel { color: #e6e6e6; }"
            "QGroupBox { border: 1px solid #3a3f48; margin-top: 10px; "
            "padding-top: 8px; font-weight: bold; }"
            "QGroupBox::title { subcontrol-origin: margin; left: 8px; }"
            "QComboBox, QSpinBox { background: #2a2f38; color: #e6e6e6; "
            "border: 1px solid #3a3f48; padding: 3px; }"
            "QSlider::handle:horizontal { background: #00d1b2; width: 14px; "
            "margin: -4px 0; border-radius: 7px; }"
            "QSlider::groove:horizontal { background: #2a2f38; height: 6px; "
            "border-radius: 3px; }"
            "QToolBar { background: #23272e; border: none; }"
            "QPushButton { background: #2a2f38; border: 1px solid #3a3f48; "
            "padding: 4px 10px; border-radius: 4px; }"
            "QPushButton:hover { background: #343a45; }"
            "QPushButton:checked { background: #00d1b2; color: #0e1319; "
            "font-weight: bold; border-color: #00d1b2; }"
            "QScrollArea { border: none; background: transparent; }"
            "QScrollBar:vertical { background: #23272e; width: 14px; margin: 0; }"
            "QScrollBar::handle:vertical { background: #4a5261; min-height: 30px; "
            "border-radius: 7px; }"
            "QScrollBar::handle:vertical:hover { background: #5a6475; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { "
            "height: 0; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { "
            "background: none; }"
        )

        self.now_label = QLabel("—")
        self.now_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.now_label.setMinimumWidth(52)
        self.now_label.setStyleSheet(
            "font-size: 16px; font-weight: bold; color: #00d1b2;")
        self.note_grid = NoteGrid()
        self.piano = Piano(start_note=36, octaves=5)
        self.held_label = QLabel("Held: (none)")
        self._midi = None
        self._midi_in = None
        self._last_pattern_id = None
        self._last_shown_note = None
        self._last_shown_step = -1
        self._last_shown_held = None
        self._last_cc = None
        self._last_cc_pair = (None, None)
        self._sliders: dict = {}
        self._combos: dict = {}
        self._spins: dict = {}

        self.piano.noteOn.connect(self.arp.note_on)
        self.piano.noteOff.connect(self.arp.note_off)
        self.note_grid.stepEdited.connect(self._on_step_edited)

        self._build_params()
        self._build_controller()
        self._build_central()
        self.statusBar().addWidget(self.held_label)
        self.cc_label = QLabel("CC: —")
        self.cc_label.setStyleSheet("color: #ffd166; font-weight: bold; padding: 0 10px;")
        self.statusBar().addWidget(self.cc_label)

        self.midi_status = QLabel("🎹 MIDI: —")
        self.audio_status = QLabel("🔊 Audio: —")
        self.statusBar().addPermanentWidget(self.midi_status)
        self.statusBar().addPermanentWidget(self.audio_status)
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(1000)
        self._status_timer.timeout.connect(self._update_connection_status)
        self._status_timer.start()

        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._on_tick)
        self.timer.start()   # always poll MIDI input (piano reflects MPK261)

        # autosave: persist state every few seconds + on close
        self._autosave = QTimer(self)
        self._autosave.setInterval(5000)
        self._autosave.timeout.connect(self._save_state)
        self._autosave.start()

    # --- layout -----------------------------------------------------------
    def _build_transport_row(self):
        h = QHBoxLayout()
        h.setSpacing(4)
        self.play_btn = QPushButton("▶ Play")
        self.play_btn.setCheckable(True)
        self.play_btn.toggled.connect(self._toggle_play)
        h.addWidget(self.play_btn)
        self.sound_btn = QPushButton("🔊 Sound")
        self.sound_btn.setCheckable(True)
        self.sound_btn.toggled.connect(self._toggle_sound)
        h.addWidget(self.sound_btn)
        self.synth_btn = QToolButton()
        self.synth_btn.setText("Synth: yoshimi")
        self.synth_btn.setToolTip("Route Arpinator's MIDI out to this synth")
        self.synth_btn.setPopupMode(QToolButton.InstantPopup)
        self._synth_menu = QMenu(self.synth_btn)
        for s in SYNTH_CHOICES:
            self._synth_menu.addAction(s, lambda s=s: self._select_synth(s))
        self.synth_btn.setMenu(self._synth_menu)
        h.addWidget(self.synth_btn)
        self.midi_in_btn = QPushButton("🎹 MIDI In")
        self.midi_in_btn.setCheckable(True)
        self.midi_in_btn.toggled.connect(self._toggle_midi_in)
        h.addWidget(self.midi_in_btn)
        self.panic_btn = QPushButton("😱 Panic")
        self.panic_btn.setToolTip("Stop all sound — all notes off on every channel")
        self.panic_btn.clicked.connect(self._panic)
        h.addWidget(self.panic_btn)
        h.addSpacing(10)
        h.addWidget(self.now_label)
        h.addStretch(1)
        return h

    def _build_edit_row(self):
        h = QHBoxLayout()
        h.setSpacing(4)
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self._clear)
        h.addWidget(clear_btn)
        rnd_btn = QPushButton("🎲 Randomize")
        rnd_btn.clicked.connect(self._randomize)
        h.addWidget(rnd_btn)
        self.manual_btn = QPushButton("✏️ Manual")
        self.manual_btn.setCheckable(True)
        self.manual_btn.toggled.connect(self._toggle_manual)
        self.manual_btn.setChecked(self.arp.manual)
        h.addWidget(self.manual_btn)
        save_btn = QPushButton("💾 Save")
        save_btn.clicked.connect(self._save)
        h.addWidget(save_btn)
        load_btn = QPushButton("📂 Load")
        load_btn.clicked.connect(self._load)
        h.addWidget(load_btn)
        h.addStretch(1)
        return h

    def _build_central(self) -> None:
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(4)

        # global transport (always visible in every mode)
        outer.addLayout(self._build_transport_row())

        self.tabs = QTabWidget()

        # Compose: studio panel + note grid + piano
        compose = QWidget()
        cl = QVBoxLayout(compose)
        cl.setContentsMargins(0, 4, 0, 0)
        cl.setSpacing(4)
        cl.addLayout(self._build_edit_row())
        cl.addWidget(self._scroll(self.params_panel), 3)
        grid_row = QHBoxLayout()
        grid_row.setSpacing(6)
        grid_row.addWidget(self.piano, 3)
        grid_row.addWidget(self.note_grid, 2)
        cl.addLayout(grid_row, 1)
        self.tabs.addTab(compose, "✏️ Compose")

        # Live: scenes + the performance surface
        live = QWidget()
        ll = QVBoxLayout(live)
        ll.setContentsMargins(0, 4, 0, 0)
        ll.addWidget(self._build_scenes())
        ll.addWidget(self._scroll(self.controller), 1)
        self.tabs.addTab(live, "🎛️ Live")

        # Setup: rig wiring + MIDI-learn guide
        setup = QWidget()
        sl = QVBoxLayout(setup)
        sl.setContentsMargins(12, 12, 12, 12)
        sl.setSpacing(6)
        t = QLabel("Setup")
        t.setStyleSheet("color: #00d1b2; font-weight: bold; font-size: 15px;")
        sl.addWidget(t)
        sl.addWidget(QLabel("• Synth — the toolbar dropdown (after 🔊 Sound) routes Arpinator's MIDI."))
        sl.addWidget(QLabel("• Keyboard — 🎹 MIDI In ON; the 🎹 light (bottom bar) shows MPK261 is wired in."))
        sl.addWidget(QLabel("• Audio — the 🔊, light shows the AudioBox is the output."))
        sl.addWidget(QLabel("• Launch synths:  start-audio arp yoshimi"))
        sl.addWidget(QLabel("• MIDI-learn — in the 🎛️ Live tab, click 🔗 on a control, then move a knob/fader/pad on the MPK261."))
        map_btn = QPushButton("⚡ Apply default MPK261 mapping")
        map_btn.clicked.connect(self._apply_default_mapping)
        sl.addWidget(map_btn)
        sl.addWidget(QLabel("  (mod wheel→pump, faders→gate/density/velocity…, knobs→shape/trance gate)"))
        sl.addWidget(QLabel("  (pedals: expression→Tension sweep, sustain switch→next scene, portamento switch→cycle which macro the expression controls)"))
        reset_btn = QPushButton("↺ Reset parameters to defaults")
        reset_btn.clicked.connect(self._reset_to_defaults)
        sl.addWidget(reset_btn)
        sl.addStretch(1)
        self.tabs.addTab(setup, "🔧 Setup")

        outer.addWidget(self.tabs, 1)
        self.setCentralWidget(central)

    @staticmethod
    def _scroll(w: QWidget) -> QScrollArea:
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QScrollArea.Shape.NoFrame)
        sa.setWidget(w)
        return sa

    def _build_params(self) -> None:
        panel = QWidget()
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(6, 4, 6, 4)
        outer.setSpacing(6)

        title = QLabel("STUDIO")
        title.setStyleSheet(
            "color: #00d1b2; font-weight: bold; font-size: 13px; padding: 2px;")
        outer.addWidget(title)

        # two columns of group boxes (compress the long single-column stack)
        cols = QHBoxLayout()
        cols.setSpacing(6)
        col1 = QVBoxLayout()
        col2 = QVBoxLayout()
        cols.addLayout(col1, 1)
        cols.addLayout(col2, 1)

        anchor = QGroupBox("Anchor")
        af = QFormLayout(anchor)
        self.anchor_on = QCheckBox("enabled")
        self.anchor_on.setChecked(bool(self.arp.params.get("anchor_on")))
        self.anchor_on.toggled.connect(
            lambda v: self.arp.set_param("anchor_on", v))
        af.addRow(self.anchor_on)
        self._slider_row(af, "Pattern", 0, 63, "anchor_pattern", 1, "{:.0f}")
        self.anchor_notes = self._combo([1, 2, 3], "anchor_notes")
        af.addRow("Notes", self.anchor_notes)
        col1.addWidget(anchor)

        mov = QGroupBox("Movement")
        mf = QFormLayout(mov)
        self.shape_combo = self._combo(
            ["up", "down", "up-down", "down-up", "random"], "shape")
        mf.addRow("Shape", self.shape_combo)
        self._slider_row(mf, "Density", 0, 100, "density", 0.01, "{:.2f}")
        self.oct_combo = self._combo([1, 2, 3, 4], "octaves")
        mf.addRow("Octaves", self.oct_combo)
        col1.addWidget(mov)

        glob = QGroupBox("Global")
        gf = QFormLayout(glob)
        self.steps_combo = self._combo(
            [4, 8, 12, 16, 24, 32, 48, 64], "steps")
        gf.addRow("Steps", self.steps_combo)
        self.rate_combo = self._combo([4, 8, 16, 32], "rate", fmt="1/{v}")
        gf.addRow("Rate", self.rate_combo)
        self._slider_row(gf, "Gate", 5, 100, "gate", 0.01, "{:.2f}")
        self._slider_row(gf, "Velocity", 0, 100, "velocity", 0.01, "{:.2f}")
        self._slider_row(gf, "Swing", 0, 100, "swing", 0.01, "{:.2f}")
        self._slider_row(gf, "Humanize", 0, 100, "humanize", 0.01, "{:.2f}")
        self.bpm_spin = self._spin(40, 240, "bpm")
        gf.addRow("BPM", self.bpm_spin)
        self.seed_spin = self._spin(0, 9999, "seed")
        gf.addRow("Seed", self.seed_spin)
        self.hold_combo = self._combo(
            ["none", "hold_all", "latch", "chord", "toggle"], "hold_mode")
        gf.addRow("Hold mode", self.hold_combo)
        col1.addWidget(glob)

        prog = QGroupBox("Progression")
        pf = QFormLayout(prog)
        self.prog_on = QCheckBox("enabled")
        self.prog_on.setChecked(self.arp.progression_on)
        self.prog_on.toggled.connect(self._toggle_progression)
        pf.addRow(self.prog_on)
        self.prog_combo = QComboBox()
        self.prog_combo.addItem("(off)", None)
        for name in PRESETS:
            self.prog_combo.addItem(name, name)
        self.prog_combo.setCurrentIndex(self._prog_index_for())
        self.prog_combo.currentIndexChanged.connect(self._set_progression)
        pf.addRow("Preset", self.prog_combo)
        self.bars_spin = QSpinBox()
        self.bars_spin.setRange(1, 8)
        self.bars_spin.setValue(self.arp.bars_per_chord)
        self.bars_spin.valueChanged.connect(
            lambda v: setattr(self.arp, "bars_per_chord", v))
        pf.addRow("Bars/chord", self.bars_spin)
        col2.addWidget(prog)

        mod = QGroupBox("Modifiers")
        mf = QFormLayout(mod)
        self.rhythm_mode_combo = self._combo(
            ["off", "mute", "double", "triple", "quad"], "rhythm_mode")
        mf.addRow("Rhythm", self.rhythm_mode_combo)
        self._slider_row(mf, "Rhythm amount", 0, 100, "rhythm_amount",
                         0.01, "{:.2f}")
        self.octmod_combo = self._combo(
            ["off", "-2", "-1", "+1", "+2"], "octave_mode")
        mf.addRow("Octave", self.octmod_combo)
        self._slider_row(mf, "Octave amount", 0, 100, "octave_amount",
                         0.01, "{:.2f}")

        # mjau treatments
        self.tone_combo = self._combo(
            ["all", "root", "no_fifth", "root_5", "shell", "top_tones"],
            "tone_selector")
        mf.addRow("Tones", self.tone_combo)
        self.spread_combo = self._combo(
            ["linear", "octave_up", "root_bass", "expanding", "converging"],
            "octave_spread")
        mf.addRow("Octave spread", self.spread_combo)
        self.rhythm_spec_combo = QComboBox()
        self.rhythm_spec_combo.addItem("Off", "")
        for name, spec in RHYTHM_PRESETS.items():
            self.rhythm_spec_combo.addItem(name, spec)
        self._combos["rhythm_spec"] = self.rhythm_spec_combo
        spec_idx = self.rhythm_spec_combo.findData(
            self.arp.params.get("rhythm_spec"))
        self.rhythm_spec_combo.setCurrentIndex(spec_idx if spec_idx >= 0 else 0)
        self.rhythm_spec_combo.currentIndexChanged.connect(
            lambda _: self.arp.set_param(
                "rhythm_spec", self.rhythm_spec_combo.currentData()))
        mf.addRow("Rhythm pattern", self.rhythm_spec_combo)

        seed_btn = QPushButton("New Seed")
        seed_btn.clicked.connect(self._new_mod_seed)
        mf.addRow(seed_btn)
        col2.addWidget(mod)

        gate = QGroupBox("Trance gate")
        ggf = QFormLayout(gate)
        self.tgate_combo = self._combo(
            ["off", "offbeat_8", "straight_16", "roll", "stab"],
            "trance_gate")
        ggf.addRow("Pattern", self.tgate_combo)
        self._slider_row(ggf, "Length", 5, 100, "trance_gate_len", 0.01, "{:.2f}")
        self._slider_row(ggf, "Pump", 0, 100, "trance_pump", 0.01, "{:.2f}")
        col2.addWidget(gate)

        outer.addLayout(cols)
        outer.addStretch(1)
        self.params_panel = panel

    def _build_controller(self) -> None:
        """The performance surface (macros + params, MIDI-learnable)."""
        self.controller = ControllerPanel(self.arp)

    def _build_scenes(self) -> QWidget:
        """Scenes: save/recall named arp snapshots (live-triggerable)."""
        panel = QWidget()
        v = QVBoxLayout(panel)
        v.setContentsMargins(6, 4, 6, 4)
        v.setSpacing(4)
        title = QLabel("SCENES")
        title.setStyleSheet("color: #00d1b2; font-weight: bold; font-size: 13px; padding: 2px;")
        v.addWidget(title)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.scene_combo = QComboBox()
        self.scene_combo.setEditable(True)
        self.scene_combo.addItems(self.arp.list_scenes())
        self.scene_combo.setToolTip("Type a name and Save, or pick one and Recall")
        row.addWidget(self.scene_combo, 1)
        save_btn = QPushButton("💾 Save")
        save_btn.clicked.connect(self._save_scene)
        row.addWidget(save_btn)
        recall_btn = QPushButton("▶ Recall")
        recall_btn.clicked.connect(self._recall_scene)
        row.addWidget(recall_btn)
        v.addLayout(row)
        del_btn = QPushButton("🗑 Delete scene")
        del_btn.clicked.connect(self._delete_scene)
        v.addWidget(del_btn)
        next_btn = QPushButton("🎯 Learn 'next scene' (pedal/pad)")
        next_btn.clicked.connect(self._learn_scene_trigger)
        v.addWidget(next_btn)
        return panel

    def _save_scene(self) -> None:
        name = self.scene_combo.currentText().strip()
        if not name:
            self.statusBar().showMessage("type a scene name first")
            return
        self.arp.save_scene(name)
        self._refresh_scenes()
        self.statusBar().showMessage(f"scene '{name}' saved")

    def _recall_scene(self) -> None:
        name = self.scene_combo.currentText().strip()
        if self.arp.recall_scene(name):
            self._sync_widgets()
            self.statusBar().showMessage(f"scene '{name}' recalled")
        else:
            self.statusBar().showMessage(f"no scene named '{name}'")

    def _delete_scene(self) -> None:
        name = self.scene_combo.currentText().strip()
        if self.arp.delete_scene(name):
            self._refresh_scenes()
            self.statusBar().showMessage(f"scene '{name}' deleted")
        else:
            self.statusBar().showMessage(f"no scene named '{name}'")

    def _refresh_scenes(self) -> None:
        cur = self.scene_combo.currentText()
        self.scene_combo.blockSignals(True)
        self.scene_combo.clear()
        self.scene_combo.addItems(self.arp.list_scenes())
        self.scene_combo.setCurrentText(cur)
        self.scene_combo.blockSignals(False)

    def _apply_default_mapping(self) -> None:
        self.arp.apply_default_mappings()
        self.statusBar().showMessage("default MPK261 mapping applied")

    def _reset_to_defaults(self) -> None:
        self.arp.reset_to_defaults()
        self._sync_widgets()
        self.statusBar().showMessage("parameters reset to defaults")

    def _learn_scene_trigger(self) -> None:
        self.arp.learn_scene_trigger()
        self.statusBar().showMessage("move a knob/pedal to bind 'next scene'")

    # --- param widget helpers --------------------------------------------
    def _slider_row(self, form, label, lo, hi, param, scale, fmt):
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        s = QSlider(Qt.Horizontal)
        s.setRange(lo, hi)
        val = self.arp.params.get(param)
        s.setValue(int(round(val / scale)))
        lbl = QLabel(fmt.format(val))

        def update(v):
            x = v * scale
            self.arp.set_param(param, x)
            lbl.setText(fmt.format(x))

        s.valueChanged.connect(update)
        h.addWidget(s, 1)
        h.addWidget(lbl)
        form.addRow(label, row)
        self._sliders[param] = (s, scale, lbl, fmt)
        return s

    def _combo(self, values, param, fmt="{v}"):
        c = QComboBox()
        for v in values:
            c.addItem(fmt.format(v=v), v)
        # pick index matching the current param value
        cur = self.arp.params.get(param)
        idx = next((i for i, v in enumerate(values) if v == cur), 0)
        c.setCurrentIndex(idx)
        c.currentIndexChanged.connect(
            lambda _: self.arp.set_param(param, c.currentData()))
        self._combos[param] = c
        return c

    def _spin(self, lo, hi, param):
        s = QSpinBox()
        s.setRange(lo, hi)
        s.setValue(int(self.arp.params.get(param)))
        s.valueChanged.connect(lambda v: self.arp.set_param(param, v))
        self._spins[param] = s
        return s

    # --- actions ----------------------------------------------------------
    def _toggle_play(self, playing: bool) -> None:
        self._playing = playing
        if playing:
            self.arp.reset()
        else:
            self.arp.release_all()

    def _clear(self) -> None:
        self.arp.clear()
        self.piano.held.clear()
        self.piano.update()
        # refresh the grid/labels immediately (don't wait for the next tick)
        self.note_grid.set_pattern(self.arp.pattern.steps)
        self.note_grid.set_active(self.arp.step_index)
        self._last_pattern_id = None
        self._last_shown_step = -1
        self._last_shown_held = None
        self.held_label.setText("Held: (none)")
        self.now_label.setText("—")

    def _toggle_midi_in(self, on: bool) -> None:
        if on:
            from ..midi import MidiIn, connect_alsa, disconnect_alsa_all
            import time
            try:
                self._midi_in = MidiIn("Arpinator In", virtual=True)
                self.arp.midi_in = self._midi_in
                self.statusBar().showMessage("MIDI in 'Arpinator In' open")
                src = dst = None
                for _ in range(30):  # retry ~3s for the port to appear
                    try:
                        src, dst = connect_alsa("MPK261 Port A", "Arpinator In")
                        break
                    except Exception:  # noqa: BLE001
                        time.sleep(0.1)
                if src:
                    self.statusBar().showMessage(f"MIDI in: {src} -> {dst}")
                else:
                    self.statusBar().showMessage("MIDI in open, MPK261 not linked")
                # avoid double notes: drop the direct MPK261 -> synth links so
                # the arp is the ONLY sound source for the keyboard.
                try:
                    dropped = [s for s in ("FLUID Synth", "Helm", "Surge")
                               if disconnect_alsa_all("MPK261 Port A", s)]
                except Exception:  # noqa: BLE001
                    dropped = []
                if dropped:
                    self.statusBar().showMessage(
                        "MIDI in ready (dropped direct MPK261->"
                        + ", ".join(dropped) + ")")
            except Exception as e:  # noqa: BLE001
                self.statusBar().showMessage(f"MIDI in error: {e}")
                self.midi_in_btn.setChecked(False)
        else:
            self.arp.midi_in = None
            if self._midi_in is not None:
                self._midi_in.close()
                self._midi_in = None
            # restore the direct keyboard->synth link we dropped when turning on
            try:
                from ..midi import connect_alsa
                for synth in ("Helm", "FLUID Synth"):
                    try:
                        src, dst = connect_alsa("MPK261 Port A", synth)
                        self.statusBar().showMessage(
                            f"MIDI in off (restored {src} -> {dst})")
                        break
                    except RuntimeError:
                        continue
            except Exception:  # noqa: BLE001
                self.statusBar().showMessage("MIDI in off (no synth running)")

    def _on_step_edited(self, idx, step) -> None:
        self.arp.edit_step(idx, step)
        self.note_grid.set_pattern(self.arp.pattern.steps)
        self.note_grid.set_active(self.arp.step_index)
        self._last_pattern_id = None
        self.manual_btn.setChecked(True)

    def _toggle_manual(self, on: bool) -> None:
        self.arp.set_manual(on)
        self.note_grid.set_pattern(self.arp.pattern.steps)
        self.note_grid.set_active(self.arp.step_index)
        self._last_pattern_id = None

    def _new_mod_seed(self) -> None:
        self.arp.set_param("mod_seed", random.randint(0, 9999))

    def _randomize(self) -> None:
        # "Mutation" (the corridor): amt=1 is a full re-roll, amt=0 keeps the
        # current character, and in between nudges each param toward a random
        # target. So the randomize becomes a controllable "shift", not a reset.
        amt = self.arp.params.get("mutation")

        def mutate_cont(name, lo, hi):
            cur = self.arp.params.get(name)
            self.arp.set_param(name, cur + amt * (random.uniform(lo, hi) - cur))

        def mutate_choice(name, choices):
            if random.random() < amt:
                self.arp.set_param(name, random.choice(choices))

        mutate_cont("anchor_pattern", 0, 63)
        mutate_choice("shape", ["up", "down", "up-down", "down-up", "random"])
        mutate_cont("density", 0.0, 1.0)
        mutate_choice("octaves", [1, 2, 3, 4])
        mutate_cont("swing", 0.0, 0.6)
        self.arp.set_param("seed", random.randint(0, 9999))
        self._sync_widgets()

    def _toggle_progression(self, on: bool) -> None:
        self.arp.progression_on = on
        self.arp._prog_idx = -1
        self.arp._refresh()

    def _set_progression(self) -> None:
        name = self.prog_combo.currentData()
        if name:
            self.arp.set_progression(get(name))
            self.prog_on.setChecked(True)
        else:
            self.arp.set_progression([])

    def _toggle_sound(self, on: bool) -> None:
        if on:
            from ..midi import MidiOut, AlsaRefused, connect_alsa
            import time
            try:
                self._midi = MidiOut("Arpinator")
                self.arp.midi_out = self._midi
                self.statusBar().showMessage("MIDI port 'Arpinator' open")
                src = dst = None
                refused: list[str] = []
                for _ in range(30):  # retry ~3s for the out port to appear
                    for target in ("yoshimi", "synthv1", "helm", "fluid",
                                   "synth", "carla", "ardour", "lmms"):
                        if target in refused:
                            continue
                        try:
                            src, dst = connect_alsa("RtMidiOut", target)
                            break
                        except AlsaRefused:
                            # port exists but won't take an external link
                            refused.append(target)
                        except Exception:  # noqa: BLE001
                            continue
                    if src:
                        break
                    time.sleep(0.1)
                if src:
                    self.statusBar().showMessage(f"connected {src} -> {dst}")
                elif refused:
                    blocked = ", ".join(refused)
                    self.statusBar().showMessage(
                        f"MIDI out open, but {blocked} refused the link — "
                        "host Helm in Carla (or use LMMS/Ardour) to take Arpinator MIDI")
                else:
                    self.statusBar().showMessage(
                        "MIDI out open, no synth linked")
            except Exception as e:  # noqa: BLE001
                self.statusBar().showMessage(f"MIDI error: {e}")
                self.sound_btn.setChecked(False)
        else:
            # stop sounding notes before closing the port, so the synth
            # doesn't hang on stuck notes
            self.arp.release_all()
            self.arp.midi_out = None
            if self._midi is not None:
                self._midi.panic()   # all-notes-off on every channel
                self._midi.close()
                self._midi = None
            self.statusBar().showMessage("MIDI out off")

    def _select_synth(self, target) -> None:
        """Route Arpinator's MIDI out to the chosen synth (Sound must be ON)."""
        if not target:
            return
        self.synth_btn.setText(f"Synth: {target}")
        if self._midi is None:
            self.statusBar().showMessage("turn on 🔊 Sound first")
            return
        from ..midi import AlsaRefused, connect_alsa, disconnect_alsa_all
        for s in SYNTH_CHOICES:
            try:
                disconnect_alsa_all("RtMidiOut", s)
            except Exception:  # noqa: BLE001
                pass
        try:
            connect_alsa("RtMidiOut", target)
            self.synth_btn.setText(f"Synth: {target} ✓")
            self.statusBar().showMessage(f"Arpinator → {target}")
        except AlsaRefused:
            self.statusBar().showMessage(f"{target} refused the link (read-only port)")
        except Exception:  # noqa: BLE001
            self.statusBar().showMessage(f"{target} not running — start it, then pick again")

    def _panic(self) -> None:
        """Stop everything: clear held notes + all-notes-off to the synth."""
        self.arp.clear()   # clears held/down + all notes off + refresh
        if self._midi is not None:
            self._midi.panic()   # CC 123 all-notes-off on every channel
        self.statusBar().showMessage("panic — held cleared, all notes off")

    def _update_connection_status(self) -> None:
        midi_ok, audio_ok = self._check_connections()
        self.midi_status.setText("🎹 MPK261 ✓" if midi_ok else "🎹 MIDI —")
        self.midi_status.setStyleSheet("color: #00d1b2" if midi_ok else "color: #6a7280")
        self.audio_status.setText("🔊 AudioBox ✓" if audio_ok else "🔊 Audio —")
        self.audio_status.setStyleSheet("color: #00d1b2" if audio_ok else "color: #6a7280")

    def _check_connections(self):
        """Return (midi_ok, audio_ok): keyboard wired into Arpinator, AudioBox is sink."""
        midi_ok = False
        audio_ok = False
        try:
            import subprocess
            seq = subprocess.run(["cat", "/proc/asound/seq/clients"],
                                 capture_output=True, text=True).stdout
            lines = seq.splitlines()
            for i, ln in enumerate(lines):
                if "Arpinator In" in ln:
                    for j in range(i + 1, min(i + 4, len(lines))):
                        if "Connected From" in lines[j]:
                            midi_ok = True
                            break
                    break
        except Exception:  # noqa: BLE001
            pass
        try:
            import subprocess
            sink = subprocess.run(["pactl", "get-default-sink"],
                                  capture_output=True, text=True).stdout.strip()
            audio_ok = "PreSonus" in sink or "AudioBox" in sink
        except Exception:  # noqa: BLE001
            pass
        return midi_ok, audio_ok

    def _save(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save patch", "", "Arpinator patch (*.json)")
        if path:
            self.arp.save_patch(path)
            self.statusBar().showMessage(f"saved {path}")

    def _load(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load patch", "", "Arpinator patch (*.json)")
        if path:
            self.arp.load_patch(path)
            self._sync_widgets()
            self.statusBar().showMessage(f"loaded {path}")

    def _sync_widgets(self) -> None:
        """Push current arp state back into the widgets (after load/randomize)."""
        p = self.arp.params
        for param, (s, scale, lbl, fmt) in self._sliders.items():
            val = p.get(param)
            s.blockSignals(True)
            s.setValue(int(round(val / scale)))
            s.blockSignals(False)
            lbl.setText(fmt.format(val))
        for param, c in self._combos.items():
            idx = c.findData(p.get(param))
            if idx >= 0:
                c.blockSignals(True)
                c.setCurrentIndex(idx)
                c.blockSignals(False)
        for param, s in self._spins.items():
            s.blockSignals(True)
            s.setValue(int(p.get(param)))
            s.blockSignals(False)
        self.anchor_on.blockSignals(True)
        self.anchor_on.setChecked(bool(p.get("anchor_on")))
        self.anchor_on.blockSignals(False)
        self.prog_on.blockSignals(True)
        self.prog_on.setChecked(bool(self.arp.progression_on))
        self.prog_on.blockSignals(False)
        self.prog_combo.blockSignals(True)
        self.prog_combo.setCurrentIndex(self._prog_index_for())
        self.prog_combo.blockSignals(False)
        self.bars_spin.blockSignals(True)
        self.bars_spin.setValue(self.arp.bars_per_chord)
        self.bars_spin.blockSignals(False)
        self.manual_btn.blockSignals(True)
        self.manual_btn.setChecked(self.arp.manual)
        self.manual_btn.blockSignals(False)

    def _prog_index_for(self) -> int:
        """Index of the progression preset matching arp.progression, else 0."""
        target = [tuple(sorted(c)) for c in self.arp.progression]
        if not target:
            return 0
        for i, name in enumerate(PRESETS, start=1):
            if [tuple(sorted(c)) for c in get(name)] == target:
                return i
        return 0

    def _save_state(self) -> None:
        """Autosave the whole engine state (never raise on a write hiccup)."""
        try:
            self.arp.save_state()
        except OSError:
            pass

    def _update_cc_label(self) -> None:
        """Show the last touched control in the status bar, skipping the
        jittering mod wheel (CC 1) so a parked wheel can't flap the readout."""
        cc = self.arp.last_cc
        if cc is None or cc == 1:
            return
        name = cc_name(cc)
        val = self.arp.last_cc_value
        self.cc_label.setText(f"{name} · CC {cc} · {val if val is not None else '—'}")

    def _on_tick(self) -> None:
        if self._playing:
            self.arp.tick()
        else:
            self.arp.poll_input()
        cc = self.arp.last_cc
        if cc is not None and cc != self._last_cc:
            self._last_cc = cc
            self.controller.on_cc(cc)
        ccv = self.arp.last_cc_value
        if (cc, ccv) != self._last_cc_pair:
            self._last_cc_pair = (cc, ccv)
            self._update_cc_label()
        # Minimal GUI updates: only touch a widget when its value actually
        # changed, so the 60 Hz timer doesn't hammer Qt with no-op repaints.
        note = self.arp.last_note
        if note != self._last_shown_note:
            self._last_shown_note = note
            self.now_label.setText(note_name(note) if note is not None else "—")

        step = self.arp.step_index
        if step != self._last_shown_step:
            self._last_shown_step = step
            self.note_grid.set_active(step)

        if id(self.arp.pattern) != self._last_pattern_id:
            self._last_pattern_id = id(self.arp.pattern)
            self.note_grid.set_pattern(self.arp.pattern.steps)

        held_key = tuple(sorted(self.arp.held))
        if held_key != self._last_shown_held:
            self._last_shown_held = held_key
            held = "  ".join(note_name(n) for n in held_key)
            self.held_label.setText("Held: " + (held or "(none)"))

        self.controller.sync()

        # reflect the arp's held notes on the on-screen piano (hardware keys show)
        if self.piano.held != self.arp.held:
            self.piano.held = set(self.arp.held)
            self.piano.update()

    def closeEvent(self, event) -> None:
        self.timer.stop()
        self.arp.release_all()
        if self._midi is not None:
            self._midi.close()
        if self._midi_in is not None:
            self._midi_in.close()
        self._save_state()
        super().closeEvent(event)


def main(argv=None) -> int:
    # Run under X11/XWayland by default (a conservative choice; the earlier
    # "none_dealloc" crashes were a PySide6 6.12 bug, fixed by pinning 6.8.3).
    # Override with QT_QPA_PLATFORM=wayland to force native Wayland.
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

    args = list(sys.argv if argv is None else argv)
    shot_path = None
    if "--screenshot" in args:
        i = args.index("--screenshot")
        if i + 1 < len(args):
            shot_path = args[i + 1]
            del args[i:i + 2]
        else:
            shot_path = "arpide.png"
            del args[i:i + 1]

    app = QApplication(args)
    arp = LiveArp(root=57, scale="natural_minor", bpm=120)
    arp.load_state()          # resume exactly where we left off (autosave)
    win = MainWindow(arp)
    win.show()

    if "--seconds" in args:
        i = args.index("--seconds")
        QTimer.singleShot(int(args[i + 1]) * 1000, win.close)

    if shot_path:
        for n in (57, 60, 64, 67):   # Am7
            win.piano.held.add(n)
            arp.note_on(n)
        win.piano.update()
        win.play_btn.setChecked(True)

        def _shot():
            import gc
            pix = win.grab()
            pix.save(shot_path)
            print(f"screenshot saved to {shot_path}", flush=True)
            del pix
            gc.collect()
            app.exit(0)

        QTimer.singleShot(900, _shot)

    # os._exit skips Python finalization, avoiding a PySide6 shutdown refcount
    # crash ("none_dealloc") triggered by GC of our signal/lambda connections.
    rc = app.exec()
    os._exit(rc)


if __name__ == "__main__":
    sys.exit(main())
