"""Macro system — one control drives several linked parameters (music-theory).

A ``Macro`` is a normalized 0..1 "performance knob". Turning it writes a
musically-linked set of parameters at once, so one gesture produces a coherent
change (the "sweetspot" design: every position sounds good). This is the bridge
between the fine-grained parameters and the high-level performance surface
(MPK261 knobs, the performance view, MIDI-learn).

Pure and deterministic: macros only write Parameter values, no side effects.
``MacroBank`` mirrors ``ParameterBank`` — MIDI-learn (CC → macro) and
snapshot/restore.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence


def smoothstep(t: float) -> float:
    """S-curve 0→1 (ease-in-out) — slow at the ends, fast in the middle."""
    return t * t * (3.0 - 2.0 * t)


@dataclass(frozen=True)
class MacroTarget:
    """Map a macro value (0..1) to one Parameter value.

    kind    — "range" (continuous ``lo``→``hi``) or "choices" (ordered tuple)
    lo/hi   — for "range": param value at macro=0 / macro=1
    choices — for "choices": macro=0 → first, macro=1 → last
    curve   — "linear" | "ease" (smoothstep) | "inv_ease"
    reverse — True → macro=1 maps to lo/first (invert the knob)
    """
    param: str
    kind: str = "range"
    lo: float = 0.0
    hi: float = 1.0
    choices: Sequence = ()
    curve: str = "linear"
    reverse: bool = False

    def value(self, x: float) -> Any:
        t = 1.0 - x if self.reverse else x
        t = min(1.0, max(0.0, t))
        if self.curve == "ease":
            t = smoothstep(t)
        elif self.curve == "inv_ease":
            t = 1.0 - smoothstep(1.0 - t)
        if self.kind == "choices":
            idx = int(t * len(self.choices))
            return self.choices[min(idx, len(self.choices) - 1)]
        return self.lo + (self.hi - self.lo) * t


@dataclass
class Macro:
    """A named performance knob: a 0..1 value + its parameter targets."""
    name: str
    targets: list[MacroTarget]
    value: float = 0.5
    cc: int | None = None          # learned MIDI CC (0..127)

    def apply(self, params) -> list[str]:
        """Write this macro's value into the target parameters.

        ``params`` may be a ``ParameterBank`` (has ``.set``) or a ``LiveArp``
        (has ``.set_param``, which also triggers regeneration).
        """
        setter = getattr(params, "set_param", None) or params.set
        for t in self.targets:
            setter(t.param, t.value(self.value))
        return [t.param for t in self.targets]


@dataclass
class MacroBank:
    """A set of macros, MIDI-learnable (CC → macro), snapshot/restore."""
    name: str = "root"
    macros: dict[str, Macro] = field(default_factory=dict)
    params: Any = None             # bound via :meth:`bind` (a ParameterBank)

    def bind(self, params) -> "MacroBank":
        self.params = params
        return self

    def add(self, m: Macro) -> Macro:
        self.macros[m.name] = m
        return m

    def __getitem__(self, name: str) -> Macro:
        return self.macros[name]

    def set(self, name: str, value: float) -> list[str]:
        """Set a macro's value (0..1) and apply to the bound params."""
        m = self.macros[name]
        m.value = max(0.0, min(1.0, value))
        return m.apply(self.params) if self.params is not None else []

    def learn(self, name: str, cc: int) -> None:
        self.macros[name].cc = cc

    def on_cc(self, cc: int, value: int) -> list[str]:
        """Apply a 0..127 CC to any macro bound to it; returns changed params."""
        changed = []
        for m in self.macros.values():
            if m.cc == cc:
                changed += self.set(m.name, value / 127.0)
        return changed

    def snapshot(self) -> dict:
        return {n: {"value": m.value, "cc": m.cc} for n, m in self.macros.items()}

    def restore(self, data: dict) -> None:
        for n, d in data.items():
            if n in self.macros:
                self.macros[n].value = d["value"]
                self.macros[n].cc = d.get("cc")


def standard_macros() -> list[Macro]:
    """The default performance macros (the "sweetspot" set)."""
    return [
        Macro("Tension", [
            MacroTarget("velocity", lo=0.4, hi=1.0),
            MacroTarget("octaves", kind="choices", choices=(1, 2, 3, 4)),
            MacroTarget("density", lo=0.15, hi=1.0),
            MacroTarget("tone_selector", kind="choices",
                        choices=("root_5", "shell", "no_fifth", "top_tones", "all")),
            MacroTarget("octave_spread", kind="choices",
                        choices=("linear", "root_bass", "octave_up", "expanding", "converging")),
        ]),
        Macro("Density", [
            MacroTarget("density", lo=0.2, hi=1.0, curve="ease"),
            MacroTarget("anchor_pattern", lo=1, hi=40),
            MacroTarget("rate", kind="choices", choices=(4, 8, 16, 32)),
        ]),
        Macro("Brightness", [
            MacroTarget("octaves", kind="choices", choices=(1, 2, 3, 4)),
            MacroTarget("octave_mode", kind="choices", choices=("off", "-1", "+1", "+2")),
            MacroTarget("tone_selector", kind="choices",
                        choices=("root_5", "shell", "no_fifth", "top_tones", "all"),
                        reverse=True),
        ]),
        Macro("Complexity", [
            MacroTarget("rhythm_mode", kind="choices",
                        choices=("off", "mute", "double", "triple", "quad")),
            MacroTarget("rhythm_amount", lo=0.0, hi=1.0),
            MacroTarget("humanize", lo=0.0, hi=0.15),
        ]),
        Macro("Motion", [
            MacroTarget("swing", lo=0.0, hi=0.6),
            MacroTarget("shape", kind="choices",
                        choices=("up", "down", "up-down", "down-up", "random")),
            MacroTarget("octave_spread", kind="choices",
                        choices=("linear", "octave_up", "expanding", "converging")),
        ]),
        Macro("Groove", [
            MacroTarget("gate", lo=0.4, hi=0.9),
            MacroTarget("velocity", lo=0.5, hi=1.0),
            MacroTarget("swing", lo=0.0, hi=0.4),
        ]),
        Macro("Rhythm", [
            MacroTarget("rhythm_spec", kind="choices",
                        choices=("", "x-.x-..-x-.x-..-", "--.---.---.---.-",
                                 "x--x--x---x--x--")),
            MacroTarget("rhythm_amount", lo=0.0, hi=1.0),
            MacroTarget("octave_amount", lo=0.0, hi=1.0),
        ]),
        Macro("Widen", [
            MacroTarget("octaves", kind="choices", choices=(1, 2, 3, 4)),
            MacroTarget("octave_spread", kind="choices",
                        choices=("linear", "octave_up", "expanding", "converging")),
            MacroTarget("anchor_notes", kind="choices", choices=(1, 2, 3)),
        ]),
    ]
