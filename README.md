# Arpinator

An **Anchor + Movement** arpeggiator for progressive rock and melodic metal,
borrowing the best ideas from trance and hip-hop arpeggios.

**Status: working live arp + IDE.** The core is a pure, dependency-free Python
library; the GUI (ArpIDE) and live runtime are built on top.

## Quick start (with `uv`)

```bash
uv sync                                   # install deps (mido, rtmidi, PySide6)
uv run python -m unittest discover -s tests   # run the tests
uv run python -m arpforge.ide             # launch the IDE
```

> The IDE defaults to `QT_QPA_PLATFORM=xcb` (X11/XWayland) to avoid a PySide6
> 6.12 native-Wayland `none_dealloc` crash. To force native Wayland, set
> `QT_QPA_PLATFORM=wayland` (may crash under sustained animation).

The **core engine** alone needs nothing (pure stdlib):

```bash
uv run python examples/demo.py             # render trance + prog arp examples
```

## CLI

```bash
uv run python -m arpforge list                       # list presets
uv run python -m arpforge play trance --connect fluid --seconds 10

# live arp: hold a chord, tweak via MIDI-learn; sync to JACK; emit OSC
uv run python -m arpforge live --in-substr mpk --connect fluid
uv run python -m arpforge live --sync jack --connect fluid
uv run python -m arpforge live --osc 9000 --connect fluid
```

`--connect <substr>` auto-links the Arpinator MIDI port to the first PipeWire
input whose name contains `<substr>` (e.g. `fluid`, `carla`, a plugin name).

## ArpIDE (GUI)

The Anchor + Movement screen: on-screen piano (click to hold a chord), a colored
note grid (**blue = Anchor, orange = Movement**, bar height = pitch, active step
outlined), and a grouped parameter panel. The note grid is **editable**: click a
cell to add a note, click again to cycle Anchor→Movement→delete, right-click to
delete, drag to paint. Toolbar: **▶ Play · Clear · 🎲 Randomize · 🔊 Sound ·
💾 Save · 📂 Load · ✏️ Manual**. Panels: **Anchor / Movement / Global /
Progression / Modifiers** (rhythm mute/double/triple/quad, octave shift, New
Seed).

```bash
uv run python -m arpforge.ide
```

**To hear sound:** start a synth first (e.g. `fluidsynth -a pipewire -m alsa_seq
/usr/share/sounds/sf3/default-GM.sf3`), then toggle **🔊 Sound** in the toolbar —
it opens the `Arpinator` MIDI port and auto-connects to the first synth it finds.

(Run with `--screenshot FILE` to render the window offscreen to a PNG — used for
the screenshots in this repo.)

## Parameters (all MIDI-learnable)

`steps`, `anchor_on`, `anchor_pattern`, `anchor_notes`, `shape`, `density`,
`octaves`, `gate`, `velocity`, `rate`, `swing`, `humanize`, `seed`,
`rhythm_mode`, `rhythm_amount`, `octave_mode`, `octave_amount`, `mod_seed`,
`bpm`, `hold_mode`. CC bindings persist to
`~/.config/arpforge/mappings.json`.

## Project layout

```
arpforge/          # the core package
  events.py         #   NoteOn/NoteOff/CC/OSC primitives
  clock.py          #   ticks, subdivisions, swing + TempoClock
  theory.py         #   scales, modes, chords, note/chord parsing
  harmony.py        #   HarmonyContext + note-pool resolution
  parameters.py     #   Parameter + ParameterBank (MIDI-learn / OSC)
  pattern.py        #   Step, Pattern, classic-arp generators
  arplab.py         #   Anchor + Movement pattern generator
  engine.py         #   render(): pattern+harmony -> events  (pure)
  progression.py    #   chord progressions (presets + resolve)
  song.py           #   Section + Song (timeline)
  outputs.py        #   event sinks (print / collect)
  midi.py           #   MidiOut/MidiIn (mido/rtmidi) + PipeWire routing
  player.py         #   real-time scheduler (engine -> wall clock -> MIDI)
  live.py           #   live arp (Anchor+Movement, hold modes, progression)
  jackclock.py      #   JACK transport clock (ctypes, no deps)
  osc.py            #   minimal OSC encoder (stdlib, UDP out)
  presets.py        #   JSON preset loader
  ide/              #   ArpIDE (PySide6)
  __main__.py       #   CLI (list / play / live)
presets/            #   trance.json, prog.json
tests/              #   53 unit tests (unittest)
examples/demo.py    #   runnable trance + prog render demos
docs/               #   AUDIO.md (concepts) + AUDIO-COOKBOOK.md (wiring) + SETUP.md (rig rebuild)
scripts/            #   start-audio (rig session manager) + test-audio-path
ARCHITECTURE.md     #   design notes
```

## Design principles

1. **The engine is pure and headless** — a deterministic function of
   `(pattern, harmony, time range) -> events`. No I/O, no threads, no tempo.
2. **Everything is data** — no hardcoded numbers. Every knob is a `Parameter`
   that can be MIDI-learned and OSC-addressed.
3. **Tempo-independent** — the engine works in ticks; tempo only matters in the
   real-time layer (ArPlayer).

See `ARCHITECTURE.md` for the full picture.
