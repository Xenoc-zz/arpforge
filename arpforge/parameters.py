"""Parameter model with MIDI-learn and OSC — the "no hardcoding" backbone.

Every tweakable value is a :class:`Parameter`. A :class:`ParameterBank` holds
them, binds them to MIDI CC numbers and OSC addresses, and snapshots/restores
them. The IDE and ArPlayer both read and write through this layer, so the
engine has no hardcoded numbers anywhere.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Parameter:
    name: str
    default: Any
    min: float | None = None        # numeric bounds (for continuous params)
    max: float | None = None
    choices: list[Any] | None = None  # for enum-like params (note order, scale…)
    units: str = ""
    value: Any = field(init=False)
    cc: int | None = None           # learned MIDI CC (0..127), None = not bound
    osc: str | None = None          # OSC address, e.g. "/arp1/swing"

    def __post_init__(self) -> None:
        self.value = self.default

    def set(self, value: Any) -> Any:
        if self.choices is not None:
            if value not in self.choices:
                raise ValueError(f"{value!r} not a valid choice for '{self.name}'")
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if self.min is not None and value < self.min:
                value = self.min
            elif self.max is not None and value > self.max:
                value = self.max
        self.value = value
        return self.value

    def set_from_cc(self, cc_value: int) -> Any:
        """Map an incoming 0..127 CC value onto this parameter's domain."""
        if self.choices is not None:
            idx = round((cc_value / 127) * (len(self.choices) - 1))
            return self.set(self.choices[idx])
        lo = 0.0 if self.min is None else float(self.min)
        hi = 127.0 if self.max is None else float(self.max)
        return self.set(lo + (cc_value / 127) * (hi - lo))


@dataclass
class ParameterBank:
    name: str = "root"
    params: dict[str, Parameter] = field(default_factory=dict)

    def add(self, p: Parameter) -> Parameter:
        self.params[p.name] = p
        return p

    def __getitem__(self, name: str) -> Parameter:
        return self.params[name]

    def get(self, name: str) -> Any:
        return self.params[name].value

    def set(self, name: str, value: Any) -> Any:
        return self.params[name].set(value)

    def learn(self, name: str, cc: int) -> Parameter:
        """Bind a parameter to a MIDI CC (the MIDI-learn operation)."""
        self.params[name].cc = cc
        return self.params[name]

    def on_cc(self, cc: int, value: int) -> list[str]:
        """Apply an incoming CC message; returns names of changed params."""
        changed = []
        for p in self.params.values():
            if p.cc == cc:
                p.set_from_cc(value)
                changed.append(p.name)
        return changed

    def snapshot(self) -> dict:
        return {
            name: {"value": p.value, "cc": p.cc, "osc": p.osc}
            for name, p in self.params.items()
        }

    def restore(self, data: dict) -> None:
        for name, d in data.items():
            if name in self.params:
                p = self.params[name]
                p.value = d["value"]
                p.cc = d.get("cc")
                p.osc = d.get("osc")

    def bindings(self) -> dict[str, int]:
        """Return the learned MIDI CC bindings (param name -> CC)."""
        return {name: p.cc for name, p in self.params.items() if p.cc is not None}

    def set_bindings(self, mapping: dict[str, int]) -> None:
        """Restore MIDI CC bindings from a name -> CC mapping."""
        for name, cc in mapping.items():
            if name in self.params:
                self.params[name].cc = cc
