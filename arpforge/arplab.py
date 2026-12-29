"""Anchor + Movement pattern generator (Arpeggio-Lab-style).

Takes a held chord plus parameters and produces a :class:`Pattern` whose steps
are tagged with a ``role`` ("anchor" / "movement" / "") for UI coloring:

* **Anchor** — the sparse, repeating *groove*: 1..3 of the lowest chord notes
  on a downbeat-pulsed subset of steps (64 patterns, 0 = off).
* **Movement** — the *melody*: the remaining chord notes (spread over octaves)
  fill the gaps between anchor notes, following a shape at a given density.

Pitches are resolved to absolute MIDI notes here, so the engine just plays the
resulting step list. Everything is deterministic given ``seed``.
"""
from __future__ import annotations

import random

from .pattern import Pattern, Step, order_indices
from .treatments import apply_octave_spread, parse_rhythm, rhythm_at, select_tones, trance_gate_steps

SHAPES = ["up", "down", "up-down", "down-up", "random"]
#TODO add chord or notes held

def generate_pattern(
    held,
    *,
    steps: int = 16,
    anchor_pattern: int = 1,
    anchor_notes: int = 1,
    shape: str = "up",
    density: float = 0.6,
    octaves: int = 2,
    seed: int = 0,
    anchor_gate: float = 0.6,
    movement_gate: float = 0.5,
    anchor_velocity: float = 1.0,
    movement_velocity: float = 0.8,
    rhythm_mode: str = "off",
    rhythm_amount: float = 0.0,
    octave_mode: str = "off",
    octave_amount: float = 0.0,
    mod_seed: int = 0,
    tone_selector: str = "all",
    rhythm_spec: str = "",
    octave_spread: str = "linear",
    trance_gate: str = "off",
    trance_gate_len: float = 0.5,
    trance_pump: float = 0.0,
) -> Pattern:
    held = sorted(set(held))
    held = _apply_tone_selector(held, tone_selector)
    anchor = _anchor(steps, anchor_pattern, anchor_notes, seed, held)
    movement = _movement(steps, anchor, shape, density, octaves, seed, held)

    out = []
    for i in range(steps):
        if anchor[i] is not None:
            out.append(Step(pitch=anchor[i], gate=anchor_gate,
                            velocity=anchor_velocity, role="anchor"))
        elif movement[i] is not None:
            out.append(Step(pitch=movement[i], gate=movement_gate,
                            velocity=movement_velocity, role="movement"))
        else:
            out.append(Step(rest=True))

    _apply_modifiers(out, rhythm_mode, rhythm_amount, octave_mode,
                     octave_amount, mod_seed)
    _apply_octave_spread(out, octave_spread)
    _apply_rhythm(out, rhythm_spec)
    _apply_trance_gate(out, trance_gate, trance_gate_len, trance_pump)
    return Pattern(name="arplab", steps=out, pitch_mode="absolute")


_RATCHETS = {"double": 2, "triple": 3, "quad": 4}
_OCTAVE_SHIFT = {"-2": -2, "-1": -1, "+1": 1, "+2": 2}


def _apply_modifiers(out, rhythm_mode, rhythm_amount, octave_mode,
                     octave_amount, mod_seed):
    """Apply random mute/ratchet and octave-shift to a subset of steps."""
    if rhythm_mode in _RATCHETS and rhythm_amount > 0:
        rng = random.Random(f"{mod_seed}:rhythm")
        ratchet = _RATCHETS[rhythm_mode]
        for s in out:
            if not s.rest and rng.random() < rhythm_amount:
                s.ratchet = ratchet
    elif rhythm_mode == "mute" and rhythm_amount > 0:
        rng = random.Random(f"{mod_seed}:rhythm")
        for s in out:
            if not s.rest and rng.random() < rhythm_amount:
                s.rest = True
                s.role = ""

    if octave_mode in _OCTAVE_SHIFT and octave_amount > 0:
        rng = random.Random(f"{mod_seed}:octave")
        shift = _OCTAVE_SHIFT[octave_mode]
        for s in out:
            if not s.rest and rng.random() < octave_amount:
                s.pitch += shift * 12


def _apply_tone_selector(held, selector):
    """Filter held MIDI notes down to the selected chord tones."""
    if selector in ("", "all") or not held:
        return held
    root = min(held)
    intervals = [n - root for n in held]
    selected = select_tones(intervals, selector)
    return sorted({root + i for i in selected})


def _apply_rhythm(out, rhythm_spec):
    """Apply a rhythm pattern (active/accent/gate) over the step list."""
    if not rhythm_spec:
        return
    rhythm = parse_rhythm(rhythm_spec)
    for i, s in enumerate(out):
        r = rhythm_at(rhythm, i)
        if not r.active:
            if not s.rest:
                s.rest = True
                s.role = ""
            continue
        if s.rest:
            continue
        if r.accent != 1.0:
            s.velocity = max(0.05, min(1.0, s.velocity * r.accent))
        if r.gate != 1.0:
            s.gate = min(1.0, s.gate * r.gate)


def _apply_trance_gate(out, pattern, gate_len, pump):
    """Apply the trance gate: mute non-pattern steps, set gate length, add pump."""
    if not pattern or pattern == "off":
        return
    steps = trance_gate_steps(pattern, gate_len, pump)
    for i, s in enumerate(out):
        r = rhythm_at(steps, i)
        if not r.active:
            if not s.rest:
                s.rest = True
                s.role = ""
            continue
        if s.rest:
            continue
        if r.accent != 1.0:
            s.velocity = max(0.05, min(1.0, s.velocity * r.accent))
        s.gate = min(1.0, max(0.05, r.gate))   # absolute gate length


def _apply_octave_spread(out, octave_spread):
    """Apply an octave-spread mode to the sequence of sounding pitches."""
    if octave_spread in ("", "linear"):
        return
    notes = [s.pitch for s in out if not s.rest]
    if not notes:
        return
    spread = apply_octave_spread(notes, octave_spread)
    it = iter(spread)
    for s in out:
        if not s.rest:
            s.pitch = next(it)


def _anchor(steps, pattern_num, anchor_notes, seed, held):
    anchor = [None] * steps
    if pattern_num <= 0 or not held:
        return anchor
    rng = random.Random(f"{seed}:anchor:{pattern_num}")
    k = min(anchor_notes, len(held))
    density = 0.12 + (pattern_num / 63.0) * 0.55   # sparse -> dense
    anchor[0] = held[0]                            # downbeat pulse
    for i in range(1, steps):
        if rng.random() < density:
            anchor[i] = held[rng.randrange(k)]
    return anchor


def _movement(steps, anchor, shape, density, octaves, seed, held):
    movement = [None] * steps
    if density <= 0 or not held:
        return movement
    pool = [n + 12 * o for o in range(octaves) for n in held]
    order = order_indices(len(pool), shape, random.Random(f"{seed}:movement"))
    gaps = [i for i in range(steps) if anchor[i] is None]
    n_fill = int(round(len(gaps) * density))
    if n_fill == 0:
        return movement
    if n_fill == 1:
        chosen = [gaps[0]]
    else:
        stride = (len(gaps) - 1) / (n_fill - 1)
        chosen = [gaps[int(round(t * stride))] for t in range(n_fill)]
    for j, gap in enumerate(chosen):
        movement[gap] = pool[order[j % len(order)]]
    return movement
