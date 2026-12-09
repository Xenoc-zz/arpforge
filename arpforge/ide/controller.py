"""Controller panel — the MPK261-style performance surface.

Shows the macros + a set of key parameters as sliders/toggles, each with a
"learn" (🔗) button that binds the next incoming MIDI CC to that control.

``sync()`` refreshes the widgets from the arp's current values (call it on each
tick so hardware CC changes are reflected).
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget,
)


class ControllerPanel(QWidget):
    def __init__(self, arp, parent=None):
        super().__init__(parent)
        self.arp = arp
        self._sliders: dict[str, tuple[QSlider, QLabel, str, bool]] = {}
        # (name -> (slider, value_label, target, is_macro))
        #   target: for macros = macro name; for params = param name

        v = QVBoxLayout(self)

        v.addWidget(self._section("MACROS"))
        for m in self.arp.macros.macros.values():
            v.addLayout(self._row(m.name, 0.0, 1.0, is_macro=True,
                                  value=m.value, fmt="{:.2f}"))

        v.addWidget(self._section("PARAMETERS"))
        for name, lo, hi in (
            ("swing", 0.0, 0.6), ("humanize", 0.0, 0.3),
            ("gate", 0.1, 1.0), ("velocity", 0.3, 1.0),
            ("density", 0.0, 1.0), ("octave_amount", 0.0, 1.0),
            ("rhythm_amount", 0.0, 1.0),
        ):
            v.addLayout(self._row(name, lo, hi, is_macro=False,
                                  value=arp.params.get(name), fmt="{:.2f}"))

        v.addWidget(self._section("TOGGLES"))
        v.addLayout(self._toggle_row("anchor_on"))
        v.addLayout(self._toggle_row("progression_on"))
        v.addStretch(1)

    # --- building ----------------------------------------------------------
    def _section(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color: #6a7280; font-weight: bold; font-size: 10px;")
        return lbl

    def _row(self, name, lo, hi, *, is_macro, value, fmt):
        h = QHBoxLayout()
        lbl = QLabel(name)
        lbl.setFixedWidth(88)
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(0, 1000)
        s.setValue(int((value - lo) / (hi - lo) * 1000))
        val = QLabel(fmt.format(value))
        val.setFixedWidth(40)
        learn = QPushButton("🔗")
        learn.setFixedWidth(28)
        learn.setToolTip(f"Learn a MIDI CC for '{name}'")

        def changed(v):
            x = lo + (hi - lo) * (v / 1000.0)
            if is_macro:
                self.arp.macros.set(name, x)
            else:
                self.arp.set_param(name, x)
            val.setText(fmt.format(x))

        def arm():
            if is_macro:
                self.arp.learn_macro(name)
            else:
                self.arp.learn(name)
            learn.setText("⏳")

        s.valueChanged.connect(changed)
        learn.clicked.connect(arm)
        h.addWidget(lbl)
        h.addWidget(s, 1)
        h.addWidget(val)
        h.addWidget(learn)
        self._sliders[name] = (s, val, name, is_macro)
        return h

    def _toggle_row(self, name):
        h = QHBoxLayout()
        cb = QCheckBox(name)
        cb.setChecked(bool(self.arp.params.get(name)) if name == "anchor_on"
                      else bool(getattr(self.arp, name, False)))
        learn = QPushButton("🔗")
        learn.setFixedWidth(28)
        learn.setToolTip(f"Learn a MIDI CC for '{name}'")

        def toggled(state):
            if name == "anchor_on":
                self.arp.set_param(name, bool(state))
            else:
                setattr(self.arp, name, bool(state))
                self.arp._refresh()

        def arm():
            self.arp.learn(name) if name == "anchor_on" else None
            learn.setText("⏳")

        cb.toggled.connect(toggled)
        learn.clicked.connect(arm)
        h.addWidget(cb)
        h.addStretch(1)
        h.addWidget(learn)
        self._sliders[name] = (cb, None, name, False)
        return h

    # --- sync from the arp (call on tick) ---------------------------------
    def sync(self) -> None:
        for name, (w, val, target, is_macro) in self._sliders.items():
            if isinstance(w, QSlider):
                if is_macro:
                    cur = self.arp.macros.macros[target].value
                    lo, hi = 0.0, 1.0
                else:
                    cur = self.arp.params.get(target)
                    lo, hi = self._range_of(target)
                w.blockSignals(True)
                w.setValue(int((cur - lo) / (hi - lo) * 1000))
                w.blockSignals(False)
                if val is not None:
                    val.setText(f"{cur:.2f}")
            elif isinstance(w, QCheckBox):
                state = (self.arp.params.get(target)
                         if target == "anchor_on"
                         else getattr(self.arp, target, False))
                w.blockSignals(True)
                w.setChecked(bool(state))
                w.blockSignals(False)

    def _range_of(self, name: str) -> tuple[float, float]:
        for n, lo, hi in (("swing", 0.0, 0.6), ("humanize", 0.0, 0.3),
                          ("gate", 0.1, 1.0), ("velocity", 0.3, 1.0),
                          ("density", 0.0, 1.0), ("octave_amount", 0.0, 1.0),
                          ("rhythm_amount", 0.0, 1.0)):
            if n == name:
                return lo, hi
        return 0.0, 1.0
