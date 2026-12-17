# Arpinator — Architecture

## Goal

Two products, one engine:

1. **ArpIDE** — studio tool: timeline, drag-and-drop arp builder, filters/effects,
   visual setup, time sync. For *composing and testing* arpeggios.
2. **ArPlayer** — live runtime: runs the show, remote/footswitch control, low
   latency, locked to a clock/click.

Both are thin front-ends over a shared, pure engine.

## Layers

```
ArpIDE (Qt)                    ArPlayer (Qt, low-latency)
        \                          /
         +------------------------+
         |      CORE ENGINE       |   pure Python, stdlib only
         |  deterministic, headless|
         +------------------------+
         |    PARAMETER LAYER     |   Parameter + ParameterBank
         +------------------------+
         |      I/O BACKENDS      |   mido/rtmidi, JACK, python-osc
         +------------------------+
```

## Key decisions

### 1. The engine is a pure function of tick positions

```
render(pattern, harmony, start, end) -> [NoteOn, NoteOff, CC, OscMessage]
```

- No global state, no threads, no wall-clock. Deterministic under a fixed RNG
  seed, which makes it trivially unit-testable.
- Because ArpIDE and ArPlayer call the *same* `render()`, what you preview in
  the IDE is exactly what plays live.

### 2. Tempo independence

All timing is in integer **ticks** (`PPQN = 960` per quarter note). Tempo (BPM)
only appears in ArPlayer's real-time scheduler, which maps `tick -> seconds`.
The engine never knows or cares about BPM. This separation is what keeps the
engine pure and makes the same pattern playable at any tempo.

### 3. Chord-aware + scale-aware

A `HarmonyContext` (tonic, scale, current chord) is resolved into a **note
pool**. Steps reference pitches in one of two modes:

- `degree` — an index into the note pool (re-harmonizes automatically when the
  chord changes — the "drag and drop" grid model).
- `absolute` — a literal MIDI note (the "hold a chord" arpeggiator model).

Classic note-order arpeggios (`up`, `down`, `up-down`, `random`) are generated
by `pattern_from_chord()` into an editable step list, so both models coexist.

### 4. Polymeter is free

Pattern length (in steps) is independent of bar length. A 7-step pattern over a
4/4 bar drifts and re-aligns naturally — the core of the "prog" feel. No special
case needed.

### 5. No hardcoding — the parameter layer

Every tweakable value is a `Parameter(name, default, min, max, choices, ...)`.
A `ParameterBank` provides:

- MIDI-learn (`learn(name, cc)`), so any MPK261/controller CC can drive any knob.
- OSC addresses, so any parameter can drive the visualizer or be remote-controlled.
- snapshot/restore, so a whole setup is a JSON document.

The engine reads its inputs from parameters; it never owns magic numbers.

### 6. Backends are swappable

The engine emits abstract `Event` objects. `Sink`s adapt them:

- `PrintSink` / `CollectSink` — headless (now).
- `MidiSink` (mido/rtmidi, JACK MIDI) — ArPlayer.
- `OscSink` (python-osc) — visualizer / remote.

## Roadmap (next)

- [x] **MIDI out** — `mido`/`rtmidi` virtual ALSA port, PipeWire auto-routing.
- [x] **ArPlayer (basic)** — real-time scheduler thread (`player.py`), internal
  `TempoClock`, CLI (`python -m arpforge play ...`).
- [x] **Live arpeggiator + MIDI-learn** — `live.py`: hold a chord (MIDI in) ->
  arpeggiate (MIDI out); every parameter is CC-learnable and persisted.
- [x] **JACK transport clock** — `jackclock.py` (ctypes, no deps): the live arp
  and player can lock to JACK transport (bar/beat/tick) instead of the internal
  clock; a tick jump/locate resyncs instead of bursting.
- [x] **OSC output** — `osc.py` (stdlib): per-note and per-param OSC for a
  visualizer or remote control.
- [~] **ArpIDE (in progress)** — PySide6, redesigned around the Anchor+Movement
  model: colored note grid, on-screen piano, grouped parameter panel,
  Play/Clear/Randomize, MIDI-out ("Sound"), chord progressions, patch save/load
  (JSON), drag-to-edit step editor (Manual mode), and Modifiers (mute/double/
  triple/quad, octave shift, New Seed). The note grid uses QLabel cells (no
  custom QPainter) and the app defaults to `QT_QPA_PLATFORM=xcb` (XWayland) to
  avoid a PySide6 6.12 native-Wayland "none_dealloc" refcount crash under
  sustained repaints; override with `QT_QPA_PLATFORM=wayland` if desired.
- [ ] **ArPlayer (full)** — footswitch/CC remote control.
- [ ] **Velocity/gate LFO** — a slow LFO on the arp's own velocity/gate, so the
  sound "breathes" from sparse to full automatically (the dynamic counterpart
  to the static trance gate).
- [ ] **Model training** — the deterministic engine doubles as a data generator
  (`pattern -> events -> audio`), enabling a model that suggests patterns.
