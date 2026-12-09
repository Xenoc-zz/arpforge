"""Controller panel — the MPK261-style performance surface.

Shows the macros + a set of key parameters as sliders/toggles, each with a
"learn" (🔗) button that binds the next incoming MIDI CC to that control.

After binding, the button shows ``CC<n>``, and the control's label flashes when
that CC is received. ``sync()`` refreshes widgets from the arp (call each tick).
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget,
)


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
        v.addLayout(self._toggle_row("anchor_on", learnable=True))
        v.addLayout(self._toggle_row("progression_on", learnable=False))
        v.addStretch(1)

    # --- building ----------------------------------------------------------
    def _section(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color: #6a7280; font-weight: bold; font-size: 10px;")
        return lbl

    def _row(self, name, lo, hi, *, is_macro, value, fmt):
        h = QHBoxLayout()
        name_lbl = QLabel(name)
        name_lbl.setFixedWidth(88)
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(0, 1000)
        s.setValue(int((value - lo) / (hi - lo) * 1000))
        val = QLabel(fmt.format(value))
        val.setFixedWidth(40)
        learn = QPushButton("🔗")
        learn.setFixedWidth(44)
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
        h.addWidget(name_lbl)
        h.addWidget(s, 1)
        h.addWidget(val)
        h.addWidget(learn)
        self._controls.append(dict(
            name=name, is_macro=is_macro, target=name, widget=s,
            value_label=val, learn_btn=learn, name_label=name_lbl, lo=lo, hi=hi,
        ))
        return h

    def _toggle_row(self, name, learnable=False):
        h = QHBoxLayout()
        cb = QCheckBox(name)
        cb.setChecked(bool(self.arp.params.get(name)) if name == "anchor_on"
                      else bool(getattr(self.arp, name, False)))
        learn = None
        if learnable:
            learn = QPushButton("🔗")
            learn.setFixedWidth(44)
            learn.setToolTip(f"Learn a MIDI CC for '{name}'")

            def arm():
                if name == "anchor_on":
                    self.arp.learn(name)

            learn.clicked.connect(arm)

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
            name=name, is_macro=False, target=name, widget=cb,
            value_label=None, learn_btn=learn, name_label=None, lo=0.0, hi=1.0,
        ))
        return h

    # --- helpers -----------------------------------------------------------
    def _bound_cc(self, c: dict):
        if c["is_macro"]:
            return self.arp.macros.macros[c["target"]].cc
        p = self.arp.params.params.get(c["target"])
        return p.cc if p is not None else None

    def _flash(self, label: QLabel) -> None:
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
                if cc is not None:
                    c["learn_btn"].setText(f"CC{cc}")
                    c["learn_btn"].setToolTip(f"Bound to CC {cc}")
                else:
                    c["learn_btn"].setText("🔗")
            w = c["widget"]
            if isinstance(w, QSlider):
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
            elif isinstance(w, QCheckBox):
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
