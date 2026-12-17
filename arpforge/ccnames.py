"""MPK261 (preset 24 "MidiOut") Q-Link CC -> friendly-name map.

Names follow the physical layout: K = knob, F = fader, S = switch.
The Q-Link section sends the same CCs on every control bank (only the pads
have banks), so names are bank-free. If a banked mapping is ever needed, add
aK1/bK1/cK1... here and cc_name() picks them up automatically.

CC 1 is the mod wheel (pre-mapped to the "pump" macro).
"""

MPK261_Q_LINK = {
    # Knobs (K1-K8)
    3: "K1", 9: "K2", 14: "K3", 15: "K4", 16: "K5", 17: "K6", 20: "K7", 19: "K8",
    # Faders (F1-F8)
    18: "F1", 21: "F2", 22: "F3", 23: "F4", 24: "F5", 25: "F6", 26: "F7", 27: "F8",
    # Switches (S1-S8)
    28: "S1", 29: "S2", 30: "S3", 31: "S4", 35: "S5", 41: "S6", 46: "S7", 47: "S8",
    # Mod wheel
    1: "ModWheel",
}


def cc_name(cc: int) -> str:
    """Friendly name for a CC, or a plain "CC n" fallback."""
    return MPK261_Q_LINK.get(cc, f"CC {cc}")
