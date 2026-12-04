"""Preset loading from JSON files — data-driven, no hardcoded presets in code.

A preset is a JSON document describing a single looping section (harmony +
pattern + tempo). These live in ``presets/*.json`` next to the package.
"""
from __future__ import annotations

import json
from pathlib import Path

from .harmony import HarmonyContext
from .pattern import Pattern, Step, pattern_from_chord
from .song import Section, Song

PRESET_DIR = Path(__file__).resolve().parent.parent / "presets"


def list_presets() -> list[str]:
    if not PRESET_DIR.is_dir():
        return []
    return sorted(p.stem for p in PRESET_DIR.glob("*.json"))


def load_preset(name: str) -> Song:
    path = PRESET_DIR / f"{name}.json"
    if not path.is_file():
        raise FileNotFoundError(f"preset not found: {name!r} (in {PRESET_DIR})")
    return song_from_dict(json.loads(path.read_text()))


def song_from_dict(data: dict) -> Song:
    h = data.get("harmony", {})
    harmony = HarmonyContext(
        root=h.get("root", 48),
        scale=h.get("scale", "natural_minor"),
        chord=tuple(h.get("chord", ())),
        chord_degree=h.get("chord_degree", 0),
    )
    pattern = pattern_from_dict(data.get("pattern", {}), harmony)
    section = Section(name=data.get("name", "section"), pattern=pattern,
                      harmony=harmony, bars=data.get("bars", 1))
    return Song(name=data.get("name", "song"),
                tempo_bpm=data.get("tempo_bpm", 120.0),
                sections=[section])


def pattern_from_dict(d: dict, harmony: HarmonyContext) -> Pattern:
    kind = d.get("kind", "chord_arp")
    rate = d.get("rate", 16)
    swing = d.get("swing", 0.0)
    octaves = d.get("octaves", 1)

    if kind == "steps":
        steps = []
        for s in d.get("steps", []):
            if isinstance(s, int):
                steps.append(Step(pitch=s, gate=d.get("gate", 0.8)))
            else:
                steps.append(Step(**s))
        return Pattern(name=d.get("name", "pattern"), steps=steps,
                       pitch_mode=d.get("pitch_mode", "degree"),
                       octaves=octaves, rate=rate, swing=swing)

    # chord_arp: classic "hold a chord" arpeggiator
    chord = list(harmony.chord) if harmony.chord else harmony.chord_tones
    return pattern_from_chord(chord, note_order=d.get("note_order", "up"),
                              octaves=octaves, gate=d.get("gate", 0.8),
                              rate=rate, name=d.get("name", "arp"))
