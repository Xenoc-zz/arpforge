# Arpinator UI review — desktop ArpIDE + DAW plugin

**Scope:** read-only review of the current UI source; no existing application
code was modified (the only added code is the unwired `arpforge/ide/theme.py`)
and the app was not launched (PySide6 is not installed in this environment).
Layout diagrams are reconstructed from source and paired with proposed
mockups.

**Files reviewed:** `arpforge/ide/app.py`, `arpforge/ide/widgets.py`,
`arpforge/ide/controller.py`, `arpforge/visualizer.py`, `arpforge/live.py`,
`arpforge/macros.py`, `arpforge/parameters.py`, `arpforge/progression.py`,
`README.md`, `ARCHITECTURE.md`, `Arpinator_Milestone.md`.

**Visual deliverables in this folder:**

| File | What it shows |
|------|---------------|
| [`01-current-ui-audit.svg`](01-current-ui-audit.svg) | Current Compose layout reconstructed from source, with 6 numbered findings |
| [`02-desktop-ide-redesign.svg`](02-desktop-ide-redesign.svg) | Proposed desktop Compose view (1280×820) |
| [`03-plugin-ui-concept.svg`](03-plugin-ui-concept.svg) | Proposed plugin Perform view (960×600) for a DAW |
| [`04-design-tokens.svg`](04-design-tokens.svg) | Shared palette, role encoding, components, type and layout tokens |
| [`05-song-scene-timeline.svg`](05-song-scene-timeline.svg) | Best-bid Song / Scenes timeline: MIDI-file source, scene blocks, Arp/Bass/Drums lanes, reusable FX instances at varied lengths, identified-knob automation, pedal cues |
| [`06-live-pedal-performance.svg`](06-live-pedal-performance.svg) | Live / Perform pedal flow: arp playing, guitar in hands, 1 expression + 2 switches (TAP = scene/build, HOLD = toggle/momentary effect), live FX rack, scene map, action library |
| [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) | Small UI-only implementation steps (no engine changes), phases 0–5 |
| `arpforge/ide/theme.py` (new, unwired) | Shared tokens + Qt QSS/palette foundation from the design tokens |

---

## 1. What exists today (as found in source)

### Desktop ArpIDE (`MainWindow`, PySide6)

- **Window:** `1040×700` default, dark inline stylesheet (`#1b1e24` background,
  `#e6e6e6` text, `#2a2f38` controls, `#3a3f48` borders, `#00d1b2` teal accent).
- **Always-visible transport row:** `▶ Play`, `🔊 Sound` (MIDI out + `aconnect`),
  `Synth: yoshimi` menu, `🎹 MIDI In` (opens `Arpinator In`, connects MPK261),
  `😱 Panic`, and a narrow `now` note label.
- **Three tabs:**
  - **Compose:** edit row (`Clear`, `🎲 Randomize`, `✏️ Manual`, `💾 Save`,
    `📂 Load`), a two-column scrollable `STUDIO` panel of five `QGroupBox`
    forms (**Anchor**, **Movement**, **Global**, **Progression**, **Modifiers**,
    **Trance gate**), then a bottom row with the on-screen `Piano` (3/5 width)
    and `NoteGrid` (2/5 width, stretch 1 vs 3 for the parameter panel).
  - **Live:** `SCENES` panel (name combo, Save/Recall/Delete, learn-next-scene)
    and `ControllerPanel` (`PERFORM`: all 8 standard macros as horizontal
    sliders with `🔗` MIDI-learn buttons, `HOLD` choice, `PROGRESSION` toggle +
    preset).
  - **Setup:** text instructions, “apply default MPK261 mapping”, “reset
    parameters to defaults”.
- **Status bar:** held notes, last CC readout (skips CC 1), and MIDI/Audio
  connection indicators polled every 1 s via subprocess (`/proc/asound/seq/clients`,
  `pactl get-default-sink`).
- **Piano:** click-to-hold keyboard, C2–C7 (61 keys), held keys blue.
- **NoteGrid:** QLabel cells, 16 default steps, bars anchored to the bottom;
  bar height = pitch **normalised to the pattern's min–max pitch**, colour =
  role (blue anchor / orange movement), brightness = velocity. Empty step = 4 px
  tick. Active step = white outline playhead. Click cycles empty→anchor→movement→
  delete; right-click deletes; drag paints. Click-to-place pitch maps to C3–C6.
- **Separate fullscreen OSC `Visualizer`:** 30 fps note-level meter (pitch→hue,
  velocity→height), not part of the IDE window.

### What already works well (keep this)

- **Anchor + Movement concept is legible** — blue/orange two-layer colour code
  is a strong identity; it maps directly to the musical model.
- **Core engine is pure, deterministic and tick-based** — this is the single
  best asset for a plugin: host tempo/position can drive the same engine.
- **Editable step grid + on-screen piano** make the IDE a real instrument, not
  just a form.
- **Pure `ParameterBank` with MIDI-learn/OSC/snapshot** gives a head start for
  host automation and state.
- **Diffed 60 Hz UI updates** (only touch widgets when values change) is a good
  pattern to keep for both desktop and plugin editors.
- **Macro system exists conceptually** (`Tension`, `Density`, `Brightness`,
  `Complexity`, `Motion`, `Groove`, `Rhythm`, `Widen`) even though the desktop
  renders them as plain sliders in a separate tab.
- **Scenes, autosave, progression presets** already cover live-use basics.

---

## 2. Findings — current desktop UI

Numbered to match `01-current-ui-audit.svg`.

1. **Parameter wall comes first.** Five grouped forms (two columns) consume most
   of the vertical space. At 1040×700 the grid row gets the 1/4 stretch
   (~138 px) and the parameter panel gets the 3/4 stretch (~400 px); at smaller
   heights the form scrolls while the pattern shrinks further. The creative
   output is literally below the configuration.
2. **Pattern output is squeezed and visually unstable.** The grid is 2/5 of the
   row width; 32–64 steps reduce each cell to roughly 6–13 px, so click/drag
   editing becomes impractical. Because bar height is normalised to the
   pattern's current min–max pitch, the whole display rescales every time the
   pattern regenerates (changing density/seed/shape can make the same note
   jump vertically).
3. **Grid has no pitch axis, beat ruler, or fixed lanes.** You cannot see what
   pitch a bar is without reading the tooltip-less colour block, and there is
   no beat/bar grouping. Click-to-place spans C3–C6 while the piano spans
   C2–C7 (mismatched ranges). Gate is not visualised (every block is cell-wide
   regardless of `Step.gate`), and velocity is brightness-only.
4. **Editing grammar is hidden.** The only way to set role is repeated clicks
   (anchor→movement→delete); there is no explicit tool/brush or context menu.
   `Step` carries `gate`, `velocity`, `ratchet` and `rest`, but the UI exposes
   none of them for editing. No undo/redo. Manual mode is implicitly toggled
   on first edit; the playhead is only a white outline; there is no rest-by-
   default lane or step-number/bar affordance.
5. **Emoji are doing icon duty.** `▶ 🔊 🎹 ✏️ 🎲 💾 📂 🔧 🎛️ 🔗 ⏳ 😱 🗑 🎯 ⚡ ↺`
   are embedded in button/tab/status strings. Metrics and baseline vary with
   the system emoji font, can render as tofu/blank in minimal Linux themes, and
   look informal next to a pro-audio surface. There is no icon system.
6. **Theme and typography are scattered.** The entire stylesheet lives inline
   in `MainWindow.__init__`; widgets also set local styles. Section labels use
   `#6a7280` on `#1b1e24` = **3.44:1** contrast (below WCAG AA 4.5:1 for small
   text); labels are often 10 px. There is no shared token/theme module.
7. **Performance controls are in a different tab from the pattern.** Scenes
   and the Perform panel live in **Live**, while the pattern and editing live
   in **Compose**, and the transport is global. A player tweaking a macro sees
   no pattern/playhead; an editor sees no scenes. `hold_mode` and
   `Progression` are also duplicated between Compose and Live.
8. **Macro surface is sliders, not knobs.** All 8 macros are stacked as
   horizontal sliders in a scrollable column. This is functional but doesn't
   match the "performance knob" mental model, and the roadmap's 5 core macros
   (Tension/Density/Brightness/Complexity/Motion) are not visually separated
   from the other 3 (`Groove`, `Rhythm`, `Widen`).
9. **Desktop-rig coupling is visible in the main UI.** `Synth:` dropdown,
   `MIDI In`, `Sound`, Setup routing instructions and 1 Hz `aconnect`/`pactl`
   probes are specific to the local Linux desktop setup. They are genuinely
   useful there, but they are not plugin concepts.
10. **Minor feedback gaps.** Connection chips rewrite text every second even
    when unchanged; the `now` note label is fixed at 52 px minimum; scene
    save/recall uses a free-text combo; there is no visible automation/
    mapping overview beyond the `🔗` / `CC<n>` button text.

---

## 3. Implications for a VST/plugin inside a DAW

The engine is a good fit (pure, tick-based, deterministic), but the **UI shell
and host boundary need rethinking**:

| Concern | Current desktop | In a DAW plugin |
|---------|-----------------|-----------------|
| **Clock / tempo** | Internal `TempoClock`, BPM spin box, optional JACK transport | Host provides tempo, metre, bar/beat and playing state. Show a read-only host-sync pill; keep internal clock only as standalone fallback. |
| **MIDI input** | `MIDI In` opens `Arpinator In`, `aconnect` MPK261, drops direct synth links | Host routes MIDI into the plugin; remove the toggle/routing UI (or hide under standalone diagnostics). |
| **MIDI output** | `Sound` opens `RtMidiOut` + picks `Synth:` | Plugin emits MIDI to the host (or bypasses internally). Keep a simple `MIDI Out` enable + `All notes off` panic; drop the synth picker. |
| **Audio status** | `pactl` / ALSA `/proc` probes at 1 Hz | Meaningless inside a host (and spawning subprocesses in a plugin is bad practice). Remove or replace with host callback state. |
| **State / presets** | `QFileDialog` JSON patch save/load; scenes JSON; autosave | Host owns plugin state via its state chunk + preset browser. Save/load file dialogs should not be modal inside the plugin; scenes remain internal snapshots. |
| **Automation** | `ParameterBank` has name/min/max/choices + CC/OSC; UI has MIDI-learn | Host automation needs **stable parameter IDs**, normalized 0..1 values, display strings, and UI affordances (right-click assign, `A` badge / active ring when the host writes). CC learn remains useful for standalone and pass-through. |
| **Editor lifecycle** | Window owns/creates `LiveArp`; closing calls `_save_state()` | Host may create/destroy the GUI independently of audio processing. Audio/engine state must live in the processor; the editor must be a disposable view with its own timers only for display. |
| **Threading** | `QTimer(16 ms)` calls `LiveArp.tick()` on the GUI thread | Scheduling must be driven by the host process block (sample-accurate) on the audio thread; UI polls snapshots. Keep the diffed-update idea, but never tick the engine from Qt. |
| **Window** | 1040×700 with 3 tabs + scrollable form | Host frames/wraps the editor; needs a compact Perform-first default (~960×600, min ~860×540), scaling for HiDPI, and no reliance on nested tabs or scrolling for the main loop. |
| **Technology** | Python + PySide6 | A Python/Qt window cannot be embedded as a VST directly; a plugin shell (e.g. C++/JUCE, Rust/nih-plug + egui, or similar) will need to port or wrap the pure engine. The design above is implementation-agnostic. |
| **Icons/theme** | Emoji + inline QSS | Bundle vector icons; shared tokens/theme so desktop and plugin match independent of system fonts. |

Additional plugin-format notes for this Linux-first project: the practical
targets are likely **VST3 / CLAP / LV2** (host-dependent); decide early whether
Arpinator is a **MIDI-effect** plugin (host passes MIDI in, plugin emits MIDI
out) or an **instrument** (needs its own sound source — it does not currently
make audio by design), and whether the standalone app remains a separate
executable sharing the same UI code.

---

## 4. Proposed design direction

### Desktop ArpIDE (see `02-desktop-ide-redesign.svg`)

- **Pattern-first layout.** The piano-roll grid becomes the dominant canvas
  (~65% width, ~73% height at 1280×820); header keeps brand, mode switcher,
  transport/clock, patch, save/settings. Scenes + Hold sit in a slim footer;
  the chord keyboard stays docked under the grid.
- **Piano-roll Anchor + Movement grid.** Fixed pitch lanes with octave/chord-
  tone labels, beat ruler (1–4), bar shading, a teal playhead column, and notes
  drawn as blocks: **role = colour + marker shape** (square = anchor, round =
  movement), **gate = block width**, **velocity = opacity**, rest = muted tick.
  Add zoom/scroll for 32–64 steps.
- **Macro-first inspector.** 5 core macros as knobs (Tension, Density,
  Brightness, Complexity, Motion) with `More (3)` for secondary macros;
  collapsible Anchor/Movement/Global/Progression/Modifiers/Trance gate sections
  with one-line summaries when closed. Mutation slider at the bottom.
- **Modes stay, but lose the data silo.** `Compose / Perform / Setup` in the
  header; Perform should reuse the same pattern/macro/scene vocabulary as the
  plugin; Setup remains desktop-only.
- **Direct manipulation affordances.** Draw/Erase or role-brush tools, explicit
  `Manual` toggle, snap selector, undo/redo, per-note gate/velocity (inline or
  inspector), right-click context actions, keyboard shortcuts (Space, Ctrl+Z).
- **Status strip.** Held notes, Now, last CC (desktop), and pair status dots
  with text; keep muted text ≥ 4.5:1.

### Plugin editor (see `03-plugin-ui-concept.svg`)

- **Perform-first, single screen** at 960×600: header (brand, Perform/Edit
  segmented, preset `< name >`, **HOST · 120.0 BPM · 4/4** pill, MIDI Out,
  settings); 5 large macro knobs; live mini piano-roll + scene pads (2×2) +
  Hold segmented + Progression + Mutation; status strip (Held, Now, AUTO
  indicator, All notes off).
- **Edit mode** slides in the same inspector (collapsible sections) over/next
  to the canvas rather than opening another window; when the host closes the
  editor nothing about audio state is lost.
- **DAW-aware controls:** drop Synth dropdown/MIDI In/Setup routing; keep MIDI
  Out enable and All notes off; host owns presets/state. Expose stable
  parameters for automation; show an `A` badge and light the ring/dot when
  host automation is active. Right-click maps a control to a macro or host
  parameter.
- **Automation-aware visuals:** don't animate control positions from the UI
  when host automation is writing; reflect host values, keep playhead/notes
  instant, animate only panel expand/collapse.

### Shared visual system (see `04-design-tokens.svg`)

- **Palette:** preserve identity (`#00d1b2` accent, `#3b82f6` anchor, `#f97316`
  movement) and formalize surfaces (`#0b0e13` → `#101318` → `#151920` →
  `#1f252f`), borders (`#262c36`/`#323a46`), and muted text `#9aa3b2` (5.4:1
  on panel; replaces `#6a7280` at 3.44:1). Warning `#ffd166`, danger `#ef4444`.
- **Role encoding:** never colour alone — anchor square marker, movement round
  marker, rest tick; teal playhead + column wash for active step.
- **Components:** knobs (with `A` automation badge), sliders, segmented
  controls, chips, primary/secondary/ghost/danger buttons, dropdowns,
  checkboxes, status pills, scene pads. 4 px spacing grid; 10 px card / 6 px
  control radii; 2 px teal focus ring; hit targets ≥ 24 px (plugin) / 28 px
  (desktop).
- **Type:** Inter/UI sans + tabular mono for BPM, values, step numbers and pitch
  labels; sizes ≈ 20 display / 15 title / 13 body / 10–11 label & value.
- **Motion:** instant for playhead/notes; 120–160 ms ease-out only for
  disclosure panels.

### Priority suggestion (not implementation)

1. **P0:** move grid to the primary canvas with pitch lanes/beat ruler; build
   plugin Perform shell + separate editor/processor boundary; host tempo/MIDI/
   state mapping; stable parameter IDs + automation UI.
2. **P1:** 5-macro knob surface; scenes/Hold in footer; explicit edit tools,
   undo/redo, gate/velocity editing; shared theme/icons; raise muted contrast.
3. **P2:** 32–64 step zoom/scroll, MPK261 hardware mirror panel, preset browser
   UX, OSC visualizer parity with new role/colour tokens.

---

## 5. Song / Scenes timeline — best-bid concept (`05-song-scene-timeline.svg`)

A new `Song` view turns the whole arrangement into a bar-locked timeline and
makes the Arp / Bass / Drums generators, reusable FX instances, knob automation
and pedals visible in one place. It also answers the "MIDI file / song output as
timeline" idea. The companion `06-live-pedal-performance.svg` shows how the
same effects and scenes are controlled hands-free in live performance.

**How it is sourced**

- Toolbar `SOURCE` pill: `MIDI file: song.mid` with `Import MIDI…` and
  `● Capture output` (capture Arpinator's current MIDI output into the same
  timeline). Import dialog / SOURCE tooltip holds the track mapping, e.g.
  `song.mid → T1 Arp · T2 Bass · T3 Drums · T4 FX cues`.
- The song is 32 bars / 4/4; scenes, clips, FX and automation all snap to the
  bar ruler. Loop range is a bar bracket (`Loop 9–25`) and the playhead reads
  `BAR 14.4`.
- Tracks map to lanes; sections become **scene blocks** (snapshots on the
  tape). For an imported MIDI song, files can carry arrangement/cue markers
  (track names, lyric/text markers, or the first bar of each section) that
  seed scene boundaries; the user can override by dragging.
- **Effects are reusable instances**: the `FX LIBRARY` footer strip (currently
  `+ Trance gate ×2`, `+ LFO ×2`, `+ Build ×3`, `+ Drop ×2`) lets any effect
  type be dragged onto the timeline any number of times. Each instance has its
  own start bar, length (drag edges) and per-instance parameters — the same
  effect can appear several times with different lengths.

**Lanes**

| Lane | Content | Interaction |
|------|---------|-------------|
| **SCENES** | Scene snapshot blocks: Intro 1–8, Lift 9–16, Drop 17–24, Outro 25–32 | Click select, drag to move, drag edge to resize; `+ Scene` captures the current state at the playhead; double-click rename; loop bracket shows active range |
| **ARPEGGIO** (MIDI ch 0) | Anchor/Movement clips per section, mini note preview (role colour, gate width, velocity) | Click selects clip; opens in Compose/Edit grid; drag/duplicate |
| **BASS** (MIDI ch 1) | Generator mode clips: NORMAL 8ths → ROLL 16ths → PUMP accent → NORMAL | Mode blocks align to Build/Drop; K7 / `bass_level` is a lane knob |
| **DRUMS** (MIDI ch 9) | Generator mode clips: NORMAL → ROLL → STOMPER → SOLO | Mode blocks align to Build/Drop; drum mode can also be driven by CC 67 or timeline |
| **FX 1 · MODULATION** | Reusable instances at different lengths: Trance gate 4 bars (5–8), LFO 4 bars (9–12), Trance gate 6 bars (19–24), LFO 8 bars (25–32) | Drag types from the FX library repeatedly; drag edges to set length; right-click duplicate/delete; each instance keeps its own params |
| **FX 2 · TRANSITIONS** | Reusable transitions: Build 2b (7–8), **BUILD 4b** (13–16, selected), Drop 2b (17–18), Build 2b (23–24), Drop 2b (25–26); dashed drop zone for more | Same instance editing; `S2` badge marks the block bound to the live switch; blocks reference knob IDs (K6 `build_target`, K7 `bass_level`) and mutate child targets |
| **TENSION** | Automation curve for the identified EXP knob (6 nodes, 0.42 → 0.50 → 0.70 → 0.95 → 0.48 → 0.38) | Click to add node, drag nodes, right-click curve/delete; `EXP` pill shows it is the armed expression target |
| **BASS LEVEL** | Second knob automation lane (K7 · CC 20 · 0..1) | Same node editing; shows 0.45 → 1.00 at the drop |
| **PEDAL / CUES** | Recorded switch events: `S1 · ARM` at bar 9, `S2 · BUILD` at bar 13, `S2 · DROP` at bar 17 | Events can be recorded from live pedal presses or added as timeline cues |

**Selected effect-instance inspector (right)**

Selecting the second **BUILD** block shows how a timeline effect "mutates
further":

- Instance: `Instance 2 of 3 · bars 13–16 (4 bars)`; `START / LENGTH`
  `bar 13 → 17 · 4 bars` (editable via edge drag or fields).
- Target knob: `build_target` (range 60–240 BPM, ramp 120 → 150 over 4 bars,
  CC 17 · K6) with a mini knob showing 150 BPM.
- **MUTATES FURTHER** — four concrete target changes:
  `TENSION 0.70 → 0.95`, `DRUMS normal → roll`, `BASS normal → roll`,
  `BPM 120 → 150 · 4 bars`.
- Trigger: `S2 · BUILD / DROP` (CC 64), with the press cycle
  build → drop → reset; also `S1 tap next scene · S1 hold toggle Gate`.
- Expression pedal: `→ TENSION`, live 0.86, auto-calibrated 36–127.

**Pedal dock (Song view)**

- **EXPRESSION** (CC 11, auto-calibrated): sweeps the **armed/identified macro**
  (here TENSION 0.86). Clicking a knob's pin badge arms it.
- **SWITCH 1** (CC 65): `TAP SCENE / HOLD FX` — tap advances to the next scene
  (`Lift → Drop`), hold toggles Trance Gate (latched ON/OFF).
- **SWITCH 2** (CC 64): `TAP BUILD/DROP · HOLD LFO` — tap runs the two-stage
  Build/Drop state (`NORMAL → BUILD → DROP`), hold applies LFO momentarily
  while held. (Existing default CC 64 build/drop is preserved; CC 65 changes
  from pure "cycle EXP target" to a dual scene/FX action; "Cycle EXP target"
  remains available in the live action library.)
- **MIDI IN** monitor shows the last pedal CC/value (`CC 11 · 109`).
- Other current bindings (CC 66 save scene, CC 67 drum mode, CC 68 bass mode)
  stay available through a mapping popover; the dock defaults to one
  expression + two switches as requested.

---

## 5b. Live / Perform pedal flow (`06-live-pedal-performance.svg`)

The live problem: the arp is playing, the guitarist's hands are on the guitar,
and the feet must be able to **both apply effects and change scenes** without
menu diving. The design uses 1 expression + 2 MIDI switches, each switch with
**TAP / HOLD dual actions** (hold threshold proposed ~400 ms; every slot is
remappable from a drag-and-drop action library).

- **Live map (top strip)**: Intro → Lift → Drop → Outro blocks with `NOW` /
  `NEXT` tags, playhead at bar 14.4 (`Lift`), `next: Drop`, Loop 9–25, plus two
  mini FX rows under the blocks showing repeated variable-length instances
  (modulation & transitions) across the whole song.
- **Macros**: the 5 core knobs; `TENSION` is armed for the expression pedal
  (`EXP` pin, value 0.86) and the header repeats `EXP → TENSION · 0.86`.
  Clicking any knob's pin badge re-arms the expression pedal; it can also
  sweep an effect's depth instead of a macro knob.
- **Live FX rack** (4 cards, each with state, instance schedule strip +
  playhead, pedal binding, depth/target bar, live detail line):
  - `TRANCE GATE` — `ON` (latched via S1 HOLD), 2 instances `4b + 6b`,
    `S1 HOLD · TOGGLE FX`, depth 0.35; overrides timeline until next scene.
  - `LFO · VEL` — `MOMENTARY`, 2 instances `4b + 8b`, `S2 HOLD · MOMENTARY FX`,
    depth 0.45; ON only while S2 is held.
  - `BUILD` — `ACTIVE`, 3 instances `2b + 4b + 2b`, `S2 TAP · BUILD / DROP`,
    target 150 BPM; playing bars 13–16.
  - `DROP` — `NEXT · BAR 17`, 2 instances `2b + 2b`, `S2 TAP · 2nd PRESS`,
    target 150 BPM; stomper + pump bass at bar 17.
- **Scenes + live set**: scene pads Intro / Lift (NOW, active) / Drop (NEXT) /
  Outro; `SCENE FOLLOW` Timeline / Pedal selector (next Drop in 2.6 bars);
  **Pedal Action Library** chips: `Next scene`, `Prev scene`, `Recall scene…`,
  `Loop toggle`, `Toggle effect`, `Momentary FX`, `Build / Drop`, `Arm knob`,
  `Cycle EXP target`, `Play / stop`, `All notes off` — drag any onto a TAP/HOLD
  slot; `LAST PEDAL EVENTS` shows `S1 HOLD → Trance Gate ON (latched) · 1.4 s ago`.
- **Pedal deck**:
  - **EXPRESSION** — `→ TENSION`, live 0.86, auto-calibrated 36–127; armed
    knob chip; sweeps armed knob or effect depth.
  - **SWITCH 1 · CC 65 (DUAL ACTION)** — TAP `NEXT SCENE` (`Lift → Drop`);
    HOLD `TOGGLE FX · TRANCE GATE` (`ON`, hold 400 ms).
  - **SWITCH 2 · CC 64 (DUAL ACTION)** — TAP `BUILD / DROP` (press 1 build →
    press 2 drop → press 3 reset, state `BUILD`); HOLD `MOMENTARY FX · LFO`
    (on while held, release = off, state `OFF`).
- **Override rule (proposed):** timeline FX/scene automation runs as the base
  show; live pedal actions create temporary manual overrides — momentary
  effects clear on release, toggles clear on next scene (or next toggle), scene
  changes jump/advance the scene while the clock keeps running. Everything is
  visible in the FX rack states and last-pedal-events readout.
- **Note:** tap/hold detection (CC press/release timing) and remappable
  TAP/HOLD slots need a small controller/UI layer; this is separate from the
  pure engine. A simple first cut can ship the fixed mapping shown, with the
  action library shown read-only.

**Notes / trade-offs**

- The "scene" model today is a param snapshot (`live.py` scenes) plus a
  bar → scene-name timeline; the mockup keeps that, and adds song-level
  FX/automation instances as data alongside it. Proposed rule: **scene = base
  snapshot, automation lanes and FX instances = explicit overrides on top**.
- Repeated FX instances with per-instance length/params are a new data model;
  executing them during playback requires a timeline-effect executor (not in
  the current engine) — park engine execution as **needs decision** and build
  the UI-side model/adapter first.
- MIDI-file import needs mapping rules (track number/name → lane; channel 0 →
  Arp, channel 1 → Bass, channel 9/10 → Drums; remaining tracks → FX/cue
  markers). This should live in a non-engine adapter module.
- Recording live pedal presses into the Pedal/Cues lane is a natural extension
  of "capture output"; the first version can show cues read-only.

## 6. Open decisions to confirm before building

- Plugin formats/stack (VST3 vs CLAP/LV2, C++/JUCE vs Rust/nih-plug vs hybrid)
  and whether the plugin is MIDI-effect or must also generate audio (see §7).
- Keep desktop Linux-only ALSA/PipeWire routing as-is, or unify with a portable
  backend used by both standalone and plugin.
- 5 macros vs all 8 — show 5 primary + 3 secondary (as mocked), or expose all
  on a second page/expander.
- Editing depth: inline gate/velocity drag vs inspector; whether ratchets are
  editable; undo/redo granularity.
- Whether the standalone desktop app should adopt the plugin Perform view for
  its Perform mode (recommended: yes, one design language).

## 7. Plugin stack notes — Rust / nih-plug

`nih-plug` is a **Rust framework for building audio plugins** — a set of crates
that provide the plugin boilerplate (parameters, state, audio callback, event
handling, GUI embedding) and compile your Rust code into native shared-library
plugins that a DAW loads. It is **not** an audio file format, a synth engine, or
a DAW. "Audio type" splits into two questions: **plugin format** and **plugin
role**.

### Plugin formats

A `nih-plug` plugin builds as a native library with wrappers for:

- **VST3** — widest DAW compatibility.
- **CLAP** — modern, Linux-friendly, clean note-port/MIDI model.
- **LV2** — native Linux/Linux-DAW format.

On Linux these are `.vst3` / `.clap` / `.lv2` bundles containing a `.so`. The
actual audio is not a file format: the host streams **float sample buffers**
(typically non-interleaved `f32`) at the project sample rate, in blocks
(e.g. 64–1024 samples).

### Plugin roles — what "audio type" means in host terms

- VST3 mostly has two classes: **Audio Effect** and **Instrument**. There is no
  dedicated "MIDI effect" class in VST3; a MIDI-only plugin is normally an
  **Audio Effect** with MIDI input/output, passing audio through unchanged (or
  silent).
- CLAP is more explicit: it has separate **audio ports** and **note ports**, so
  a note-effect / MIDI-effect is a natural fit.
- In `nih-plug`, `MidiConfig` declares the role: `None`, `MidiInput` (plugin
  consumes MIDI, produces audio — instrument/synth), `MidiOutput` (emits MIDI),
  or both `MidiInput` + `MidiOutput` (MIDI-effect: notes/CCs in, arpeggiated
  MIDI out).

**Arpinator in `nih-plug` would be a MIDI-effect plugin** (or hybrid): MIDI in
from the DAW, MIDI out to the DAW, audio passthrough/silence. It does not need
to generate audio — but the host must support routing MIDI out from a plugin to
a synth, which varies by DAW (CLAP/recent hosts handle this more naturally than
VST3 in some DAWs). It could become an **instrument** only if it ships its own
sound source, which the current engine deliberately does not.

### What `process()` receives

In `nih-plug`'s `process()` callback the plugin gets:

- **Audio buffers** — non-interleaved `f32` samples, host block size.
- **MIDI events** — note on/off, CCs, sample-accurate offsets within the block.
- **Transport info** — tempo, musical position, playing state, loop/bar
  position.
- **Host automation** for declared parameters.
- Returns **audio + outgoing MIDI events**, sample-accurate.

This maps well onto Arpinator:

- The engine already works in ticks and is deterministic/tempo-independent.
- The host gives tempo + bar/beat position, so the internal `TempoClock` /
  `QTimer` is replaced with **transport + sample offsets**.
- The one expression + two switches become **CC 11 / CC 64 / CC 65 events in
  `process()`** — no ALSA/aconnect/Qt timers needed inside the plugin; tap/hold
  can be measured in samples/time against the host transport.
- Pedal state, scenes, FX instances and automation live in the plugin processor;
  the GUI only reads snapshots.

### Practical implications for Arpinator

- **Real-time constraints:** `process()` runs on the audio thread — no
  allocations, locks, blocking or Python GC. The pure, deterministic Python
  engine would need to be **ported to Rust** (keeping the Python engine as
  reference) with parity tests. Note the seeded RNG: Python's
  `random.Random("seed:...")` output is Python-specific; replicating exact
  patterns in Rust requires porting the RNG/generator algorithm or accepting a
  parity break.
- **State:** parameters, scenes, patterns and pedal mappings become plugin state
  saved/loaded by the host (`State` trait) + host automation via stable
  parameter IDs and normalized 0..1 values — matching the "stable IDs" issue
  from the UI review.
- **GUI:** `nih-plug` uses **egui** (`nih_plug_egui`) or Vizia, embedded in the
  host-provided window via baseview. It is not a widget toolkit like Qt or
  Kivy; immediate-mode drawing is fine for custom knobs, piano-roll grid,
  timeline, pedal deck and on/off states. The editor is disposable — the host
  can close/reopen it while the processor keeps running; the design tokens would
  be ported to Rust/egui.
- **Licence caution:** `nih-plug` is open source under the **GPL-3.0** (verify
  the current repo/licence before committing). That matters if you distribute a
  closed-source plugin — GPL obligations apply unless different terms are
  obtained. JUCE (C++) and DPF (C++/C) are alternatives with different
  licensing/ecosystem trade-offs.
- **Build pieces:** `nih_plug` provides the core; `nih_plug_egui` /
  `nih_plug_vizia` provide editors; `cargo-nih-plug` / xtask builds the bundles.
  The DSP/MIDI logic and UI are still written by the developer.

### Bottom line

Rust/nih-plug is a **native plugin framework producing VST3 / CLAP / LV2**; its
"audio type" is **host-streamed float audio buffers + MIDI events**, and for
Arpinator the right shape is a **MIDI-effect plugin** (MIDI in/out, audio
passthrough/silence) — not a synth. It is a clean long-term home for the
host-bound plugin (no Python/Qt/Kivy inside the DAW), but it means a Rust port
of the pure engine and a separate Rust/egui editor sharing the same design
tokens, while the desktop ArpIDE can stay Python (Qt or Kivy).
