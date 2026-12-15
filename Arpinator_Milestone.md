# Arpinator (Mjaupeggio) — Milestone & Rebuild Specification

> **This document is written for AI agents, not humans.** It is the single source
> of truth to understand, rebuild, and extend the Arpinator project. Read it fully
> before touching code.

---

## 1. What this is

**Arpinator** is a live MIDI arpeggiator for progressive rock, melodic metal, and
trance. It turns a held chord into a musical arpeggio and sends it out as MIDI
(never audio) to a synth or DAW.

Three non-negotiable requirements that shape every decision:

1. **The engine is pure and deterministic** — core modules import *only* the
   Python standard library. Given the same inputs it always produces the same
   output. MIDI/OSC/GUI are lazy-imported, optional layers.
2. **MIDI-only output** — Arpinator never makes sound; it emits MIDI events.
3. **No hardcoding** — every tweakable value is a `Parameter`, and every
   parameter is MIDI-learnable (CC → parameter) and saved/restored as JSON.

Platform: **Linux only** (PipeWire / ALSA / JACK). Package manager: **uv**.

---

## 2. The core concept: Anchor + Movement

This is the single most important idea and the reason Arpinator is not just
another note-order arpeggiator.

A pattern is built from two layers over N steps (default 16):

- **Anchor** — the sparse, repeating *groove*. One to three of the *lowest*
  chord tones placed on downbeat-pulsed steps (a rhythmic skeleton). ~64
  selectable anchor patterns (bitmask-ish density, seeded).
- **Movement** — the *melodic fill*. The remaining chord tones, spread across
  octaves, fill the gaps between anchors, following a *shape* at a given
  *density*.

Each step is tagged with a `role`: `"anchor"`, `"movement"`, or `""` (rest).
The IDE colors them blue (anchor) and orange (movement).

This mirrors the original inspiration (Reason's "Arpeggio Lab") but is expressed
as *groove + fill* rather than *note-order + octave*.

---

## 3. Architecture (module map)

```
arpforge/
  __init__.py      # re-exports the event types
  __main__.py      # CLI: python -m arpforge list|play|live [--osc/--connect/--sync]
  events.py        # Event, NoteOn, NoteOff, ControlChange, OscMessage
  clock.py         # PPQN constant, TempoClock (bpm, swing), subdivision_ticks()
  theory.py        # NOTE_NAMES, SCALES, CHORD_QUALITIES, scale_notes(), chord_notes(), note_name(), parse_chord(), parse_note()
  harmony.py       # chord/scale voice-leading helpers
  pattern.py       # Step, Pattern, order_indices() (shape -> note order)
  arplab.py        # generate_pattern(): the Anchor+Movement generator + modifiers
  treatments.py    # rhythm patterns, chord-tone selection, octave spread (ported from arpeggiator-mjau)
  engine.py        # render(): pattern + harmony -> list[Event] (pure)
  player.py        # real-time scheduler: engine -> wall clock (TempoClock) -> events
  live.py          # LiveArp: the stateful live arp (params, hold modes, progression, manual mode, tick())
  progression.py   # chord progressions (presets + Roman-numeral parsing + resolve)
  song.py          # Section + Song (timeline)
  outputs.py       # Sink ABC, CollectSink, PrintSink, format_event()
  midi.py          # MidiOut/MidiIn (mido/rtmidi), connect_pipewire/connect_alsa + disconnect helpers
  osc.py           # stdlib OSC encoder (pack_message, OscOut) + decoder (unpack_message, OscIn)
  jackclock.py     # JackClock: JACK transport sync via ctypes (no deps)
  lfo.py           # LFO: CC LFO (sine/triangle/square/saw/random), deterministic
  presets.py       # JSON preset loader
  parameters.py    # Parameter, ParameterBank (MIDI-learn, snapshot/restore, bindings)
  visualizer.py    # fullscreen OSC-reactive note-level meter (PySide6)
  ide/
    __init__.py
    __main__.py    # python -m arpforge.ide
    app.py         # MainWindow + main() (PySide6 GUI)
    widgets.py     # Piano (QPainter) + NoteGrid (QLabel cells, NO QPainter)
```

---

## 4. Data model

### `Step` (in `pattern.py`)
Fields: `pitch` (int, MIDI note), `gate` (float 0..1 length), `velocity`
(float 0..1), `role` (`"anchor"|"movement"|""`), `rest` (bool), `ratchet` (int,
1 = no ratchet). A step is either `rest=True` OR has a `pitch` + `role`.

### `Pattern`
`name`, `steps: list[Step]`, `pitch_mode` (`"absolute"`).

### `Event` (in `events.py`)
`NoteOn(note, velocity, channel)`, `NoteOff(note, channel)`,
`ControlChange(control, value, channel)`, `OscMessage(address, args)`.
Each carries a `time` (tick). `channel` defaults to 0.

### `Parameter` (in `parameters.py`)
`name`, `default`, `min`/`max` (numeric) OR `choices` (enum), `value`, `cc`
(learned MIDI CC), `osc`. `set_from_cc(0..127)` maps a CC onto the domain.
`ParameterBank` holds them, learns CCs, snapshots/restores.

---

## 5. The generation pipeline

`generate_pattern(held, ...)` in `arplab.py` — the heart of the engine:

1. **Normalize** the held MIDI notes: `sorted(set(held))`.
2. **Tone selection** (`tone_selector`): filter to `all|root|no_fifth|root_5|shell|top_tones`
   using `select_tones(intervals, selector)` (semitones-above-root → degree → filter).
3. **Anchor** (`_anchor`): seeded; `anchor[0] = lowest note` (downbeat pulse), then
   random sparse hits at `density = 0.12 + (pattern/63)*0.55` choosing from the
   lowest `anchor_notes` chord tones.
4. **Movement** (`_movement`): pool = chord tones × octaves; order them by `shape`
   (`up|down|up-down|down-up|random`) via `order_indices`; fill the non-anchor
   gaps up to `density` fraction, evenly strided.
5. **Build steps**: anchor → `role="anchor"`; movement → `role="movement"`; else rest.
6. **Modifiers** (`_apply_modifiers`): random rhythm (mute/double/triple/quad
   ratchets) + random octave shift (±1/±2), each seeded separately by `mod_seed`.
7. **Octave spread** (`_apply_octave_spread`): `linear|octave_up|root_bass|expanding|converging`.
8. **Rhythm pattern** (`_apply_rhythm`): the `rhythm_spec` language
   (`-` normal, `x` accent ×1.3, `_` ghost ×0.6, `=` legato gate ×1.5, `.` rest),
   applied per step via `rhythm_at` (cycled). 11 named presets in `RHYTHM_PRESETS`
   (Gallop, Tresillo, Clave 3-2/2-3, Breakbeat, Dotted, Triplet swing, …).
9. Return `Pattern(name="arplab", steps=out, pitch_mode="absolute")`.

Determinism: every RNG is `random.Random(f"{seed}:...")` — never the global RNG.

---

## 6. The live arp (`live.py`)

`LiveArp(root, scale, bpm)` holds a `ParameterBank` and drives everything.

- **Hold modes** (`hold_mode`): `none` (held = pressed), `hold_all` (latch each
  note), `latch` (new chord replaces), `chord` (chord released on all-keys-up),
  `toggle` (tap to latch/unlatch).
- **Progression**: `set_progression(chords, bars_per_chord)` cycles the chord per
  bar; `progression_on` toggles it. Chord change → `_refresh()`.
- **Manual mode**: `set_manual(True)` stops regeneration; `edit_step(i, step)`
  edits one step (creates an all-rest 16-step pattern on first edit).
- **`tick()`** (called from the GUI timer / scheduler thread):
  1. poll `midi_in` (note_on/note_off/cc) → `note_on`/`note_off`/`on_cc`.
  2. `now_tick = clock.ticks()`; advance progression if needed.
  3. send NoteOff for expired sounding notes.
  4. fire due pending onsets (NoteOn), record sounding-off time.
  5. `while last_tick + step_ticks <= now_tick: schedule_step()` — advances
     `step_index` and schedules the current step (with swing, humanize, ratchet).
- **`_refresh()`**: regenerate `self.pattern` from the active chord + params
  (unless manual). Any param in `_REGEN` triggers it.
- **`_REGEN`** = the set of param names whose change requires regeneration
  (`steps, anchor_pattern, anchor_notes, shape, density, octaves, anchor_on,
  seed, rhythm_mode, rhythm_amount, octave_mode, octave_amount, mod_seed,
  tone_selector, octave_spread, rhythm_spec`).

---

## 7. The GUI (ArpIDE, `ide/app.py`)

Single-threaded: a `QTimer(16ms)` drives `LiveArp.tick()`, and `_on_tick` only
updates widgets whose value actually changed (diffing), to avoid hammering Qt.

- **Piano** (top): click keys to hold a chord (`noteOn/noteOff` signals → arp).
- **NoteGrid**: QLabel cells (one per step) colored by role; a separate playhead
  QLabel moved via `setGeometry` (NOT `QPainter` — see lessons). Click/drag to
  edit (switches to Manual mode).
- **Toolbar**: ▶ Play · Clear · 🎲 Randomize · 🔊 Sound · 🎹 MIDI In · 💾 Save ·
  📂 Load · ✏️ Manual.
- **Parameter panels**: Anchor / Movement / Global / Progression / Modifiers
  (rhythm mode+amount, octave mode+amount, tone selector, octave spread, rhythm
  pattern dropdown, New Seed).
- **🔊 Sound** = open `MidiOut("Arpinator")` + `connect_alsa("RtMidiOut", target)`
  (tries `fluid, synth, carla, ardour, lmms`).
- **🎹 MIDI In** = open `MidiIn("Arpinator In")` + `connect_alsa("MPK261 Port A",
  "Arpinator In")` + drop the direct `MPK261 → synth` link. Turning it OFF
  reconnects `MPK261 → FluidSynth`.
- Patches save/load as JSON (`root, scale, params`).

`main()` sets `QT_QPA_PLATFORM=xcb` (XWayland) as a conservative default and
ends with `os._exit(rc)` (skips PySide6 shutdown finalization — see lessons).

---

## 8. The audio/MIDI rig (hard-won, read carefully)

### The stack
```
Apps ──▶ PipeWire (router: audio + MIDI, *is* the PulseAudio + JACK server)
        ──▶ ALSA (kernel drivers → AudioBox USB 96, MPK261)
```

### MIDI has TWO parallel views of the same wires
- **ALSA sequencer** (`aconnect -l`): classic. Hardware + mido/rtmidi ports.
- **PipeWire MIDI** (`pw-link`): the `Midi-Bridge:*` ports that bridge ALSA-seq
  clients into PipeWire.

### ⚠️ Critical lesson: route MIDI via `aconnect`, NOT `pw-link`
PipeWire 1.6.2 segfaults (`libspa-alsa.so`, SIGSEGV, in a worker thread) when
MIDI/audio clients churn — it crashes every ~7 min under active playing. The
workaround is **direct ALSA sequencer routing** (`connect_alsa`/`disconnect_alsa`
in `midi.py`, and `aconnect` in `start-audio`), bypassing PipeWire's MIDI bridge
entirely. The bridge still *monitors* clients, but doesn't *route* them.

### The three MIDI "pipes" (the mental model to document everywhere)
1. **Keyboard → arp** (🎹 MIDI In) — the arp's *input*.
2. **Arp → synth** (🔊 Sound) — the arp's *output*.
3. **Keyboard → synth** (direct) — Juce synths (Helm, Surge XT) *auto-connect*
   to any MIDI keyboard; this is a third, uncontrolled wire that causes
   double-triggering unless the synth's own MIDI input is disabled.

### The `start-audio` script (`~/.local/bin/start-audio`)
Profile-based session manager. Profiles: `jam, ardour, lmms, carla, helm, surge,
helm-arp, surge-arp, arp [--no-fluid], status, stop, route <name>`. It:
- ensures PipeWire + AudioBox default sink;
- starts FluidSynth headless (`fluidsynth -s -a pipewire -m alsa_seq -g 2 <sf3>`,
  the `-s` is required or it reads stdin and dies);
- launches apps (Ardour is a **Flatpak** with the **ALSA backend**, so it owns
  the AudioBox while its engine runs — don't run FluidSynth at the same time);
- wires the arp chain via `aconnect` (drop direct keyboard→synth, keyboard→arp,
  arp→FluidSynth or auto-connect for Helm/Surge).

### Hardware
- **MPK261** MIDI keyboard: 4 ALSA-seq ports — `Port A` (keys + pads + knobs),
  `Port B`, `MIDI` (5-pin DIN), `Remote` (DAW CCs). The **16 pads send GM drum
  notes (35=kick, 38=snare, 45/50=toms) on channel 1**; they need a *drum* sound
  source (MT-PowerDrumKit VST3, Hydrogen), not a melodic synth.
- **AudioBox USB 96**: default sink, `iec958` (digital) output.
- Synths: **Helm** (`/usr/bin/Helm`, Juce), **Surge XT** (`/usr/bin/Surge XT`),
  both auto-connect; **FluidSynth** for quick GM jams; **MT-PowerDrumKit** /
  **DrumGroovePro** VST3s in `~/.vst3`.

---

## 9. Lessons learned (things we rewrote or got wrong)

1. **PySide6 6.12.0 crashes** with `none_dealloc: deallocating None` (shiboken
   refcount bug) under sustained Qt updates on real displays. **Fix: pin
   `PySide6==6.8.3`.** (Also avoid custom `QPainter` repaints every frame —
   use QLabel cells + a moving playhead.)
2. **PipeWire 1.6.2 segfaults** (see §8). **Fix: `aconnect` routing.** (Also:
   kernel 7.0.0-43 crashed PipeWire; boot the 6.17 kernel.)
3. **FluidSynth needs `-s`** (server mode) or it reads EOF from stdin and exits.
4. **Juce synths auto-connect** to MIDI — can't be fully controlled from
   Arpinator; disable their MIDI input in the synth if you want arp-only.
5. **OSC encoder must null-terminate** strings and type tags before 4-byte
   padding (`_pad`), or the decoder can't parse them.
6. **`os._exit()` at the end of the GUI `main()`** avoids a PySide6 shutdown
   finalization crash (GC of signal/lambda connections).
7. **`uv` is a snap**; if `uv run` fails with `snap-confine`, use
   `.venv/bin/python` directly.

---

## 10. What is done

- Pure deterministic engine + Anchor+Movement generator.
- Live arp (hold modes, chord progressions, manual editing, modifiers).
- Treatments (rhythm patterns, tone selection, octave spread) — ported from the
  sibling project `arpeggiator-mjau`.
- MIDI LFO module, stdlib OSC encoder+decoder, fullscreen OSC visualizer.
- ArpIDE (PySide6) with piano, editable note grid, param panels, MIDI In/Out,
  patch save/load.
- MIDI learn (CC → parameter), JSON patches.
- Profile-based `start-audio` + `aconnect` routing + cookbook docs.
- 83 unit tests. GitHub repo `Xenoc-zz/arpforge`. Package renamed from
  `arp4progr` to `arpforge`.

## 11. What is NOT done yet (the roadmap)

1. **Macro system** (highest priority) — normalized 0..1 "macros" that map to
   multiple parameters via curves, in a music-theory way. Confirmed as the right
   design by the swtdr34mz plugins ("every knob is a macro that rests on
   sweetspots so the sound always works"). Suggested macros:
   `Tension` (mode→extensions→density), `Density` (movement→spread→rhythm),
   `Brightness` (octave→tone selector), `Complexity` (rhythm→ratchets→humanize),
   `Motion` (swing→LFO depth→shape).
2. **MPK261 controller panel** — UI of the 8 faders + 8 knobs + 8 buttons,
   each MIDI-learned to a macro or parameter.
3. **Performance view** — simplified live UI (macros + transport + grid).
4. **ArPlayer** — live-only app (footswitch/CC remote).
5. **Drums** — finish MT-PowerDrumKit/Carla wiring for the pads.
6. **Model training** — the deterministic engine as a data generator; a
   **Bayesian/probabilistic rhythm model** (see the `AI-Drum-Pattern-Generator`
   reference: parse MIDI → train a Bayesian Network → conditional sampling) is a
   lightweight, trainable approach worth porting for a "learned rhythm" feature.

## 12. Rebuild steps (from a blank repo)

1. `uv init` (or scaffold `pyproject.toml`): name `arpforge`, deps
   `mido, python-rtmidi, PySide6==6.8.3`; dev `pytest`.
2. Create the `arpforge/` package in the module order of §3, bottom-up:
   `events → theory → pattern → clock → harmony → arplab → treatments → engine →
   parameters → outputs → player → progression → song → live → presets → osc →
   midi → jackclock → lfo → visualizer → __main__ → ide/`.
3. Keep the core stdlib-only; lazy-import `mido`, `PySide6`, `rtmidi` only where
   needed.
4. Recreate the generation pipeline (§5) and the live arp (§6) exactly — the
   determinism (seeded RNG) and the `_REGEN` set are the subtle parts.
5. Recreate the GUI (§7) — remember the QLabel-based NoteGrid and `os._exit()`.
6. Write the tests (83 currently): treatments, theory, arplab, engine, live,
   parameters, osc (pack/unpack round-trip), lfo, progression, player.
7. Set up `start-audio` + the `aconnect` routing (§8) and the cookbook.
8. Run: `uv sync`, `uv run python -m arpforge.ide`, `uv run python -m unittest
   discover -s tests`.
