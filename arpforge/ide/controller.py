"""Controller panel — the MPK261-style performance surface.

Shows macros + key parameters + pattern + progression as controls, each with a
"learn" (🔗) button that binds the next incoming MIDI CC. After binding the
button shows ``CC<n>`` and the control's label flashes when that CC fires.

``sync()`` refreshes widgets from the arp (call each tick). Compact layout for
smaller screens.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QSlider,
    QVBoxLayout, QWidget,
)

from ..progression import PRESETS, get
from .primitives import CollapsibleSection, Knob

# The 5 "performance" macros get knob treatment; the other 3 hide behind
# a "More" disclosure (per the redesign's macro-first inspector).
CORE_MACROS = ["Tension", "Density", "Brightness", "Complexity", "Motion"]
SECONDARY_MACROS = ["Groove", "Rhythm", "Widen"]


class ControllerPanel(QWidget):
    def __init__(self, arp, parent=None):
        super().__init__(parent)
        self.arp = arp
        self._controls: list[dict] = []
        self._flashed: set = set()
        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(self._unflash)

        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 4)
        v.setSpacing(2)

        title = QLabel("PERFORM")
        title.setStyleSheet(
            "color: #00d1b2; font-weight: bold; font-size: 13px; padding: 2px;")
        v.addWidget(title)

        v.addWidget(self._section("MACROS"))
        v.addWidget(self._macro_row(CORE_MACROS))
        more = CollapsibleSection("More (3)")
        more.addWidget(self._macro_row(SECONDARY_MACROS))
        v.addWidget(more)

        v.addWidget(self._section("HOLD"))
        v.addLayout(self._choice_row("hold_mode",
                                     ["none", "hold_all", "latch", "chord", "toggle"]))

        v.addWidget(self._section("PROGRESSION"))
        v.addLayout(self._toggle_row("progression_on", learnable=False))
        v.addLayout(self._preset_row())

        v.addStretch(1)

    # --- building ----------------------------------------------------------
    def _section(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color: #6a7280; font-weight: bold; font-size: 10px;")
        return lbl

    def _range_row(self, name, lo, hi, *, is_macro, value, fmt):
        h = QHBoxLayout()
        h.setSpacing(2)
        name_lbl = QLabel(name)
        name_lbl.setFixedWidth(100)
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(0, 1000)
        s.setValue(int((value - lo) / (hi - lo) * 1000))
        val = QLabel(fmt.format(value))
        val.setFixedWidth(36)
        learn = QPushButton("🔗")
        learn.setFixedWidth(34)
        learn.setToolTip(f"Learn a MIDI CC for '{name}'")

        def changed(v):
            x = lo + (hi - lo) * (v / 1000.0)
            if is_macro:
                self.arp.macros.set(name, x)
            else:
                self.arp.set_param(name, x)
            val.setText(fmt.format(x))

        def arm():
            self.arp.learn_macro(name) if is_macro else self.arp.learn(name)
            learn.setText("⏳")

        s.valueChanged.connect(changed)
        learn.clicked.connect(arm)
        for w in (name_lbl, s, val, learn):
            h.addWidget(w)
        h.setStretchFactor(s, 1)
        self._controls.append(dict(
            name=name, kind="range", is_macro=is_macro, target=name, widget=s,
            value_label=val, learn_btn=learn, name_label=name_lbl, lo=lo, hi=hi,
        ))
        return h

    def _macro_knob(self, name: str) -> QWidget:
        """A macro rendered as a Knob with a learn button underneath."""
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(1)
        m = self.arp.macros.macros[name]
        knob = Knob(name)
        knob.set_value(m.value)
        learn = QPushButton("🔗")
        learn.setFixedHeight(16)
        learn.setToolTip(f"Learn a MIDI CC for '{name}'")

        def changed(v):
            self.arp.macros.set(name, v)

        def arm():
            self.arp.learn_macro(name)
            learn.setText("⏳")

        knob.valueChanged.connect(changed)
        learn.clicked.connect(arm)
        lay.addWidget(knob)
        lay.addWidget(learn)
        self._controls.append(dict(
            name=name, kind="knob", is_macro=True, target=name, widget=knob,
            value_label=None, learn_btn=learn, name_label=None, lo=0.0, hi=1.0,
        ))
        return box

    def _macro_row(self, names) -> QWidget:
        row = QWidget()
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(0)
        for name in names:
            hl.addWidget(self._macro_knob(name))
        hl.addStretch(1)
        return row

    def _choice_row(self, name, choices):
        h = QHBoxLayout()
        h.setSpacing(2)
        name_lbl = QLabel(name)
        name_lbl.setFixedWidth(100)
        combo = QComboBox()
        for c in choices:
            combo.addItem(str(c), c)
        cur = self.arp.params.get(name)
        idx = combo.findData(cur)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        learn = QPushButton("🔗")
        learn.setFixedWidth(34)
        learn.setToolTip(f"Learn a MIDI CC for '{name}'")

        def changed():
            self.arp.set_param(name, combo.currentData())

        def arm():
            self.arp.learn(name)
            learn.setText("⏳")

        combo.currentIndexChanged.connect(lambda _: changed())
        learn.clicked.connect(arm)
        h.addWidget(name_lbl)
        h.addWidget(combo, 1)
        h.addWidget(learn)
        self._controls.append(dict(
            name=name, kind="choice", is_macro=False, target=name, widget=combo,
            value_label=None, learn_btn=learn, name_label=name_lbl, lo=0.0, hi=0.0,
            choices=choices,
        ))
        return h

    def _preset_row(self):
        h = QHBoxLayout()
        h.setSpacing(2)
        name_lbl = QLabel("preset")
        name_lbl.setFixedWidth(100)
        combo = QComboBox()
        for name in PRESETS:
            combo.addItem(name, name)
        learn = QPushButton("🔗")
        learn.setFixedWidth(34)
        learn.setToolTip("Learn a MIDI CC to switch the progression preset")

        def changed():
            self.arp.set_progression(get(combo.currentData()))
            self.arp.progression_on = True

        def arm():
            self.arp.learn_progression()
            learn.setText("⏳")

        combo.currentIndexChanged.connect(lambda _: changed())
        learn.clicked.connect(arm)
        h.addWidget(name_lbl)
        h.addWidget(combo, 1)
        h.addWidget(learn)
        self._controls.append(dict(
            name="progression", kind="preset", is_macro=False, target="progression",
            widget=combo, value_label=None, learn_btn=learn, name_label=name_lbl,
            lo=0.0, hi=0.0,
        ))
        return h

    def _toggle_row(self, name, learnable=False):
        h = QHBoxLayout()
        h.setSpacing(2)
        cb = QCheckBox(name)
        cb.setChecked(bool(self.arp.params.get(name)) if name == "anchor_on"
                      else bool(getattr(self.arp, name, False)))
        learn = None
        if learnable:
            learn = QPushButton("🔗")
            learn.setFixedWidth(34)
            learn.setToolTip(f"Learn a MIDI CC for '{name}'")
            learn.clicked.connect(lambda: self.arp.learn(name))

        def toggled(state):
            if name == "anchor_on":
                self.arp.set_param(name, bool(state))
            else:
                setattr(self.arp, name, bool(state))
                self.arp._refresh()

        cb.toggled.connect(toggled)
        h.addWidget(cb)
        h.addStretch(1)
        if learn is not None:
            h.addWidget(learn)
        self._controls.append(dict(
            name=name, kind="toggle", is_macro=False, target=name, widget=cb,
            value_label=None, learn_btn=learn, name_label=None, lo=0.0, hi=0.0,
        ))
        return h

    # --- helpers -----------------------------------------------------------
    def _bound_cc(self, c: dict):
        if c["kind"] == "preset":
            return self.arp.progression_cc
        if c["is_macro"]:
            return self.arp.macros.macros[c["target"]].cc
        p = self.arp.params.params.get(c["target"])
        return p.cc if p is not None else None

    def _flash(self, label) -> None:
        label.setStyleSheet("color: #00d1b2; font-weight: bold;")
        self._flashed.add(label)
        self._flash_timer.start(400)

    def _unflash(self) -> None:
        for lbl in self._flashed:
            lbl.setStyleSheet("")
        self._flashed.clear()

    # --- live updates ------------------------------------------------------
    def sync(self) -> None:
        for c in self._controls:
            cc = self._bound_cc(c)
            if c["learn_btn"] is not None:
                c["learn_btn"].setText(f"CC{cc}" if cc is not None else "🔗")
            w = c["widget"]
            if c["kind"] == "range":
                if c["is_macro"]:
                    cur = self.arp.macros.macros[c["target"]].value
                    lo, hi = 0.0, 1.0
                else:
                    cur = self.arp.params.get(c["target"])
                    lo, hi = c["lo"], c["hi"]
                w.blockSignals(True)
                w.setValue(int((cur - lo) / (hi - lo) * 1000))
                w.blockSignals(False)
                c["value_label"].setText(f"{cur:.2f}")
            elif c["kind"] == "choice":
                cur = self.arp.params.get(c["target"])
                idx = w.findData(cur)
                if idx >= 0:
                    w.blockSignals(True)
                    w.setCurrentIndex(idx)
                    w.blockSignals(False)
            elif c["kind"] == "knob":
                w.set_value(self.arp.macros.macros[c["target"]].value)
            elif c["kind"] == "toggle":
                state = (self.arp.params.get(c["target"])
                         if c["target"] == "anchor_on"
                         else getattr(self.arp, c["target"], False))
                w.blockSignals(True)
                w.setChecked(bool(state))
                w.blockSignals(False)

    def on_cc(self, cc: int) -> None:
        """Flash any control bound to the just-received CC."""
        for c in self._controls:
            if self._bound_cc(c) == cc and c["name_label"] is not None:
                self._flash(c["name_label"])
