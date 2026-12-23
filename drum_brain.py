#!/usr/bin/env python3
"""Drum Brain — a Markov-chain drummer for melodic hard progressive trance metal.

Learn a model of "which drums hit next" from example grooves, then predict the
next hit or generate whole new grooves in the learned style.

Single file, Python 3 standard library only. If `mido` is installed it can
stream a groove out as MIDI (route it to D4WN / HERZRASEN for the sounds).

Model
-----
A groove is one lane per drum; each lane is a string of 16ths: 'x' = hit,
'.' = rest (16 steps = one 4/4 bar). The brain treats each 16th as a *step
vector* — the set of drums that hit there — and learns an N-th-order Markov
chain::

    P(next step | last N steps)

"Predict the next drum hit" is literally sampling that distribution.

Usage
-----
    python3 drum_brain.py styles
    python3 drum_brain.py generate --style trance --bars 4
    python3 drum_brain.py generate --style hard --bars 8 --port DrumBrain --bpm 138 --loop
    aconnect 'DrumBrain' D4WN   # route the port to your drum voice
    python3 drum_brain.py predict --style trance --context K...S
    python3 drum_brain.py learn --file grooves.txt --out model.json
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict

# ---------------------------------------------------------------- drums
# General MIDI note numbers. HERZRASEN and D4WN's built-in kit both map these
# to their sounds, so one pattern can drive either "voice".
DRUMS = {
    "kick": 36, "snare": 38, "clap": 39, "rim": 37,
    "chat": 42,  # closed hi-hat
    "ohat": 46,  # open hi-hat
    "ride": 51,
    "tom_lo": 45, "tom_mid": 47, "tom_hi": 50,
    "crash": 49, "perc": 62,
}
_INDEX = {name: i for i, name in enumerate(DRUMS)}
_NAMES = list(DRUMS)

# per-drum velocity accent (the "great drum sounds" feel comes from the voice,
# but a good accent map helps it groove)
_ACCENT = {
    "kick": 86, "snare": 77, "clap": 77, "rim": 64, "chat": 61,
    "ohat": 64, "ride": 59, "tom_lo": 70, "tom_mid": 69, "tom_hi": 67,
    "crash": 74, "perc": 56,
}


def mask(*names: str) -> int:
    """Bitmask of the drums that hit on one 16th-note step."""
    m = 0
    for n in names:
        m |= 1 << _INDEX[n]
    return m


def mask_names(m: int) -> list[str]:
    return [n for n in _NAMES if m & (1 << _INDEX[n])]


# --------------------------------------------------------------- parsing
def lanes_to_steps(lanes: dict[str, str]) -> list[int]:
    """{'kick': 'x...', ...} -> list of per-step bitmasks (16 steps/bar)."""
    steps = [0] * 16
    for name, lane in lanes.items():
        for i, ch in enumerate(lane[:16]):
            if ch in "xX1":
                steps[i] |= 1 << _INDEX[name]
    return steps


def steps_to_lanes(steps: list[int]) -> dict[str, str]:
    lanes = {n: "" for n in _NAMES}
    for m in steps:
        hit = set(mask_names(m))
        for n in _NAMES:
            lanes[n] += "x" if n in hit else "."
    return lanes


def parse_groove(text: str) -> list[int]:
    """Parse a groove. Two notations:

    1. lanes (one drum per line)::

           kick  x...x...x...x...
           clap  ....x.......x...

    2. single line of 16 cells::

           K...S...K...S...

       K=kick S=snare C=clap H=hat O=open-hat R=ride T=tom X=crash P=perc
       .=rest
    """
    text = text.strip()
    lines = [ln.strip() for ln in text.splitlines()
             if ln.strip() and not ln.strip().startswith("#")]
    if len(lines) > 1:
        lanes = {}
        for ln in lines:
            name, lane = ln.split()[:2]
            lanes[name] = lane
        return lanes_to_steps(lanes)
    key = {"K": "kick", "S": "snare", "C": "clap", "H": "chat", "O": "ohat",
           "R": "ride", "T": "tom_hi", "X": "crash", "P": "perc"}
    steps = [0] * 16
    for i, ch in enumerate(text[:16]):
        if ch in key:
            steps[i] |= 1 << _INDEX[key[ch]]
    return steps


def parse_sequence(text: str) -> list[int]:
    """Like parse_groove but returns only the steps given (no 16-padding) —
    used for a predict context like ``K...S``."""
    key = {"K": "kick", "S": "snare", "C": "clap", "H": "chat", "O": "ohat",
           "R": "ride", "T": "tom_hi", "X": "crash", "P": "perc"}
    steps = []
    for ch in text:
        if ch in key:
            steps.append(1 << _INDEX[key[ch]])
        elif ch == ".":
            steps.append(0)
    return steps


# ------------------------------------------------------------ the brain
class DrumBrain:
    """N-th-order Markov model over step vectors."""

    def __init__(self, order: int = 2):
        self.order = order
        self.transitions: dict[tuple, Counter] = defaultdict(Counter)

    def learn(self, steps: list[int]) -> None:
        steps = steps + steps[: self.order]  # wrap so the bar loops
        for i in range(len(steps) - self.order):
            ctx = tuple(steps[i : i + self.order])
            self.transitions[ctx][steps[i + self.order]] += 1

    def learn_many(self, grooves: list[list[int]]) -> None:
        for g in grooves:
            self.learn(g)

    def _counts(self, context) -> Counter | None:
        """Back-off lookup: the longest exact context match; failing that, a
        subset match on the last step (any training step containing those drums),
        so a coarse context like "a kick" still predicts what follows it."""
        ctx = list(context)
        for n in range(min(self.order, len(ctx)), 0, -1):
            counts = self.transitions.get(tuple(ctx[-n:]))
            if counts:
                return counts
        last = ctx[-1] if ctx else 0
        if last:
            agg = Counter()
            for key, counts in self.transitions.items():
                if key[-1] & last == last:
                    agg.update(counts)
            if agg:
                return agg
        return None

    def predict(self, context) -> list[tuple[int, float]]:
        """Top next-step predictions, as [(mask, probability)]."""
        counts = self._counts(context)
        if not counts:
            return []
        total = sum(counts.values())
        return [(m, c / total) for m, c in counts.most_common()]

    def sample(self, context, temperature: float = 1.0) -> int:
        """Sample the next step from P(next | context), with a temperature."""
        counts = self._counts(context)
        if not counts:
            return 0
        if temperature <= 0:
            return counts.most_common(1)[0][0]
        items = list(counts.items())
        weights = [c ** (1.0 / temperature) for _, c in items]
        total = sum(weights)
        r = random.random() * total
        for (m, _), w in zip(items, weights):
            r -= w
            if r <= 0:
                return m
        return items[-1][0]

    def generate(self, bars: int, seed=None, temperature: float = 1.0) -> list[int]:
        """Generate `bars` of 16-step grooves, seeded by a context.

        With no seed, start from a context that actually occurs in the training
        data so generation can't get stuck on all-rests."""
        if seed is not None:
            ctx = list(seed)
        elif self.transitions:
            ctx = list(random.choice(list(self.transitions.keys())))
        else:
            ctx = [0] * self.order
        out = []
        for _ in range(bars * 16):
            m = self.sample(ctx, temperature)
            out.append(m)
            ctx.append(m)
        return out

    def save(self, path: str) -> None:
        data = {
            "order": self.order,
            "transitions": {",".join(map(str, k)): {str(a): b for a, b in v.items()}
                            for k, v in self.transitions.items()},
        }
        with open(path, "w") as f:
            json.dump(data, f, indent=1)

    def load(self, path: str) -> None:
        data = json.load(open(path))
        self.order = data["order"]
        self.transitions = defaultdict(Counter)
        for k, v in data["transitions"].items():
            self.transitions[tuple(map(int, k.split(",")))] = Counter(
                {int(a): b for a, b in v.items()})


# ------------------------------------------------------------- presets
# Grooves in the style of melodic hard progressive trance metal: 4-on-the-floor
# kick, clap on 2 & 4, offbeat open hats, rolling 16ths, and for the harder
# side double-kick runs, snare rolls and tom fills. 16 chars per lane.
STYLES: dict[str, list[str]] = {
    "trance": [
        "kick  x...x...x...x...\n"
        "clap  ....x.......x...\n"
        "chat  xxxxxxxxxxxxxxxx\n"
        "ohat  ..x...x...x...x.\n",
        "kick  x...x...x...x...\n"
        "clap  ....x.......x...\n"
        "chat  xxxxxxxxxxxxxxxx\n"
        "ohat  ..x...x...x...x.\n"
        "crash x...............\n",
        "kick  x...x...x...x.x.\n"
        "clap  ....x.......x...\n"
        "chat  xxxxxxxxxxxxxxxx\n"
        "ohat  ..x...x...x...x.\n",
    ],
    "hard": [
        "kick  x...x...x...x.xx\n"
        "snare ....x.......x...\n"
        "chat  xxxxxxxxxxxxxxxx\n"
        "ohat  ..x...x...x...x.\n"
        "crash x...............\n",
        "kick  x...x...x...xxxx\n"
        "snare ....x.......x...\n"
        "chat  xxxxxxxxxxxxxxxx\n"
        "ohat  ..x...x...x...x.\n",
    ],
    "metal": [
        "kick  xx.xx.xx.xx.xx.x\n"
        "snare ....x.......x...\n"
        "chat  xxxxxxxxxxxxxxxx\n"
        "crash x...............\n"
        "tom_hi ..............x.\n",
        "kick  xx.xx.xx.xx.xxxx\n"
        "snare ....x.......x...\n"
        "chat  xxxxxxxxxxxxxxxx\n"
        "ohat  ..x...x...x...x.\n"
        "crash x...............\n",
    ],
    "prog": [
        "kick  x...x...x...x...\n"
        "snare ....x.......x...\n"
        "chat  ..x...x...x...x.\n"
        "ride  x...x...x...x...\n"
        "tom_lo ...........x...\n",
        "kick  x...x...x...x...\n"
        "snare ....x.......x...\n"
        "chat  ..x...x...x...x.\n"
        "ride  x...x...x...x...\n"
        "ohat  ..x...x...x...x.\n",
    ],
}


# Fixed "directive" patterns (selected live via CC 104) — the build/drop shapes.
MODES = {
    "stomper": "kick  x...x...x...x...\nchat  ..x...x...x...x.\n",
    "roll":    "snare xxxxxxxxxxxxxxxx\nkick  x...............\n",
    "solo":    "kick  x...x...x...x...\nsnare ....x.......x...\n"
               "tom_lo ....x...x...x...\ncrash x...............\n",
}


def build_brain(style: str) -> DrumBrain:
    if style not in STYLES:
        raise SystemExit(f"unknown style '{style}' — try: {', '.join(STYLES)}")
    brain = DrumBrain(order=2)
    brain.learn_many([parse_groove(g) for g in STYLES[style]])
    return brain


# ------------------------------------------------------------- rendering
def render(steps: list[int], bars: int = 1) -> str:
    lanes = steps_to_lanes(steps[: bars * 16])
    active = [n for n in _NAMES if "x" in lanes[n]]
    lines = []
    width = max(len(n) for n in active)
    for n in active:
        lines.append(f"{n:>{width}}  {lanes[n]}")
    # beat markers
    bar = "  " + " " * width
    mark = "   |...|...|...|...|"
    lines.append(mark)
    return "\n".join(lines)


def describe_step(m: int) -> str:
    names = mask_names(m)
    return "+".join(names) if names else "rest"


# ------------------------------------------------------------- MIDI out
def play_midi(steps: list[int], bpm: int, port: str, loop: bool) -> None:
    """Stream the groove as MIDI, synced to Arpinator's 16th-note tick (CC 102).

    Follows a mode CC (104): 0=normal, 1=stomper, 2=roll, 3=solo, so a scene can
    switch the drums' behavior live (four-on-floor thump, snare roll, solo).
    """
    import time
    try:
        import mido
    except ImportError:
        raise SystemExit("mido not installed — pip install mido python-rtmidi")
    out = mido.open_output(port, virtual=True)
    inp = mido.open_input("DrumBrain In", virtual=True)
    patterns = [steps] + [parse_groove(MODES[n]) for n in ("stomper", "roll", "solo")]
    mode = 0
    step = 0
    print(f"following Arpinator's tick on 'DrumBrain In' "
          f"(CC 104: 0=normal 1=stomper 2=roll 3=solo) — Ctrl-C to stop")
    try:
        while True:
            for msg in inp.iter_pending():
                if msg.type == "control_change":
                    if msg.control == 102:   # 16th-note tick
                        pat = patterns[mode]
                        prev = pat[(step - 1) % len(pat)]
                        for name in mask_names(prev):
                            out.send(mido.Message("note_off", note=DRUMS[name],
                                                  velocity=0, channel=9))
                        m = pat[step % len(pat)]
                        for name in mask_names(m):
                            out.send(mido.Message("note_on", note=DRUMS[name],
                                                  velocity=_ACCENT[name], channel=9))
                        step += 1
                    elif msg.control == 103:  # bar reset
                        step = 0
                    elif msg.control == 104:  # mode select
                        mode = min(len(patterns) - 1, max(0, msg.value // 32))
                        step = 0
            time.sleep(0.001)
            if not loop and step >= len(patterns[mode]):
                break
    except KeyboardInterrupt:
        pass
    finally:
        for n in DRUMS.values():
            out.send(mido.Message("note_off", note=n, velocity=0, channel=9))
        out.close()
        inp.close()


def export_midi(steps: list[int], bpm: int, path: str) -> None:
    """Write the generated groove to a standard MIDI file (.mid).

    The result is a self-contained drum track (GM notes on channel 10) that any
    DAW or drum instrument can load and re-voice — a reusable rhythm skeleton.
    """
    import mido
    mid = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack()
    mid.tracks.append(track)
    track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm)))
    track.append(mido.MetaMessage("time_signature", numerator=4, denominator=4))
    step_ticks = mid.ticks_per_beat // 4  # a 16th note
    events = []
    for i, m in enumerate(steps):
        for name in mask_names(m):
            events.append((i * step_ticks, "on", DRUMS[name], _ACCENT[name]))
            events.append(((i + 1) * step_ticks, "off", DRUMS[name], 0))
    events.sort(key=lambda e: e[0])
    last = 0
    for t, kind, note, vel in events:
        msg_type = "note_on" if kind == "on" else "note_off"
        track.append(mido.Message(msg_type, note=note, velocity=vel,
                                  channel=9, time=t - last))
        last = t
    mid.save(path)
    print(f"exported {len(events) // 2} hits -> {path}")


# ------------------------------------------------------------------ main
def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="drum_brain", description="Markov drum brain")
    sub = p.add_subparsers(dest="cmd")

    sub.add_parser("styles", help="list built-in styles")

    gen = sub.add_parser("generate", help="generate a groove in a style")
    gen.add_argument("--style", default="trance")
    gen.add_argument("--bars", type=int, default=4)
    gen.add_argument("--temp", type=float, default=1.0,
                     help="temperature: <1 tamer, >1 wilder")
    gen.add_argument("--seed", type=int, default=None)
    gen.add_argument("--port", default="DrumBrain",
                     help="name of the MIDI port to open (needs mido); then "
                          "aconnect it to your drum voice")
    gen.add_argument("--bpm", type=int, default=138)
    gen.add_argument("--loop", action="store_true")
    gen.add_argument("--export", default=None, help="also export to a .mid file")

    prd = sub.add_parser("predict", help="predict the next drum hit")
    prd.add_argument("--style", default="trance")
    prd.add_argument("--context", required=True, help="e.g. K...S")

    learn = sub.add_parser("learn", help="learn custom grooves from a file")
    learn.add_argument("--file", required=True)
    learn.add_argument("--out", default="model.json")

    args = p.parse_args(argv)

    if args.cmd is None:
        p.print_help()
        return 1

    if args.cmd == "styles":
        for s, grooves in STYLES.items():
            print(f"{s:8} {len(grooves)} groove(s)")
        return 0

    if args.cmd == "learn":
        text = open(args.file).read()
        grooves = [parse_groove(g) for g in text.split("\n\n") if g.strip()]
        brain = DrumBrain()
        brain.learn_many(grooves)
        brain.save(args.out)
        print(f"learned {len(grooves)} groove(s) -> {args.out}")
        return 0

    brain = build_brain(args.style)

    if args.cmd == "predict":
        ctx = parse_sequence(args.context)
        top = brain.predict(ctx)
        print(f"context {args.context!r} ({[describe_step(s) for s in ctx]})")
        if not top:
            print("  no transitions seen for that context")
            return 0
        print("  next hit:")
        for m, prob in top[:4]:
            print(f"    {prob:5.1%}  {describe_step(m)}")
        return 0

    # generate
    if args.seed is not None:
        random.seed(args.seed)
    steps = brain.generate(args.bars, temperature=args.temp)
    print(render(steps, bars=args.bars))
    if args.port:
        play_midi(steps, args.bpm, args.port, args.loop)
    if args.export:
        export_midi(steps, args.bpm, args.export)
    return 0


if __name__ == "__main__":
    sys.exit(main())
