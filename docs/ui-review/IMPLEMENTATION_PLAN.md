# ArpIDE UI redesign — implementation plan (UI-only steps)

**Guardrail:** these steps deliberately do **not** touch the pure engine or
runtime modules (`events.py`, `clock.py`, `theory.py`, `harmony.py`,
`parameters.py`, `pattern.py`, `arplab.py`, `treatments.py`, `engine.py`,
`progression.py`, `song.py`, `outputs.py`, `player.py`, `live.py`, `midi.py`,
`jackclock.py`, `osc.py`, `presets.py`, `lfo.py`, `macros.py`). Work happens in
`arpforge/ide/` (new UI modules/widgets) and `docs/ui-review/`. Any behaviour
that needs engine/parameter-layer changes is marked **needs decision** and is
parked.

Existing safety lessons to preserve while editing UI:
- Keep `PySide6==6.8.3` pinned; avoid frequent custom `QPainter` repaints on
  real displays (the old `none_dealloc` crash). Keep `os._exit(rc)` in GUI
  `main()` and default `QT_QPA_PLATFORM=xcb` until re-tested.
- Do not add subprocess/ALSA/PipeWire logic to plugin-bound widgets.

---

## Phase 0 — Design system foundation (started)

- [x] `docs/ui-review/04-design-tokens.svg`, `05-song-scene-timeline.svg`,
  `02-desktop-ide-redesign.svg`, `03-plugin-ui-concept.svg`.
- [x] `arpforge/ide/theme.py` — pure-Python tokens (`COLORS`, `LANE_COLORS`,
  `METRICS`, `FONTS`, sizes), `build_qss()`, `build_palette()`,
  `apply_theme(app)`. **Not wired into `MainWindow` yet**; importing it without
  PySide6 works.
- [ ] Wire `apply_theme(app)` into `ide/app.py` (`main()` after `QApplication`)
  and remove the inline `MainWindow.__init__` stylesheet in the same change.
  Acceptance: Compose / Live / Setup tabs still work; no visual regressions on
  sliders, combos, spins, buttons; existing 83+ unit tests unchanged.
- [ ] Add small `ide/icons.py` (bundle inline SVGs/`QIcon` helpers: play, stop,
  save, load, link, pedal, gear, undo/redo, plus/cross). Replaces emoji in
  `app.py`/`controller.py` labels one screen at a time. Keep text labels beside
  icons.

## Phase 1 — UI primitives (`arpforge/ide/widgets/` or extend `widgets.py`)

Build reusable, testable widgets with no engine imports:

- [ ] `Knob` — 270° arc, value, label, optional automation badge (`A`),
  keyboard/focus accessible, `valueChanged(float)` signal with 0..1 normalized
  API (`Knob.set_range(lo, hi)` helper).
- [ ] `SegmentedControl` — mutually exclusive buttons (Hold modes, Octaves,
  Notes, Perform/Edit/Compose/Song, plugin mode switch).
- [ ] `Chip`, `Pill`, `Toggle`, `ValueLabel` (tabular mono), `Dropdown`.
- [ ] `AutomationBadge` / pin badge (`EXP`) for identified knobs.
- [ ] `SectionHeader` + `CollapsibleSection` (chevron, summary text, 120–160 ms
  ease-out; respects `QSettings`/state expansion).
- [ ] `StatusDot` (always paired with text).
- [ ] Keep all new widgets free of `live.py`/`parameters.py` imports; expose
  plain Qt signals/slots so controllers can bind them later.

Acceptance: a small offscreen smoke script can instantiate each widget and
emit signals without importing the engine.

## Phase 2 — Pattern grid upgrade (Compose canvas)

- [ ] `NoteGrid` (new implementation) — fixed pitch-lane piano-roll:
  - Y axis: fixed pitch range with lane shading for black keys + labels for
    C notes and held chord tones; no min–max auto-normalisation, no vertical
    jumps when regeneration changes pitches.
  - X axis: step columns grouped by beats with a bar/beat ruler; optional
    step numbers; horizontal zoom / scroll for 32–64 steps.
  - Notes: role = colour + marker shape (square anchor, round movement),
    gate = block width, velocity = opacity, rest = muted tick; playhead =
    teal line + column wash + ruler triangle.
  - Editing tools: Draw, Erase, role brush (Anchor/Movement), explicit
    `Manual` toggle, Snap (1/16), right-click context menu, click-add/drag-paint
    keeps existing semantics.
  - Undo/redo stack for structural edits (pure Python list of pattern step
    snapshots; no engine changes).
- [ ] Keep the existing `NoteGrid.set_pattern/set_active/stepEdited` signal
  contract so `MainWindow` can switch over without touching `LiveArp`.
- [ ] Add pitch/gate/velocity editing: inline drag modifiers or inspector
  fields on selected step. Store via existing `Step` shape
  (`pitch, gate, velocity, role, rest, ratchet`).
- [ ] On-screen `Piano`: shift palette to token colours (held white
  `#3B82F6` / black `#1D4ED8`), keep click-to-hold; optional "show held" label.

Acceptance: existing `Manual`/edit-step behaviour works through
`LiveArp.edit_step`/`set_manual`; no engine edits; smoke test at 16 and 64
steps; screenshot render offscreen.

## Phase 3 — Desktop layout reflow (Compose / Perform / Setup)

- [ ] Restructure `MainWindow` Compose:
  - Header: brand, mode segmented (`Compose | Song | Perform | Setup`),
    transport, clock, patch, save, settings.
  - Pattern card dominant with edit toolbar + grid + docked chord keyboard.
  - Right inspector: `Macros` (5 core knobs from `standard_macros()`:
    Tension, Density, Brightness, Complexity, Motion + `More (3)` for Groove,
    Rhythm, Widen) then collapsible Anchor / Movement / Global / Progression /
    Modifiers / Trance gate; reuse existing `_slider_row`/`_combo`/`_spin`
    binding logic behind the new containers; Mutation slider at bottom.
  - Footer: scene chips (existing `save_scene`/`recall_scene`/`delete_scene`
    via `LiveArp`) + Hold mode segmented control; no duplicate hold/progression
    controls between Compose and Live.
  - Replace `Setup` text wall with grouped diagnostics + "Apply default
    MPK261 mapping" / "Reset parameters" actions; keep desktop-only routing in
    Setup (not in plugin surface).
- [ ] `Live` tab becomes a compact `Perform` surface reusing Phase 1
  primitives (macros, scenes, hold, progression) — same vocabulary as plugin
  mockup; keep existing scene/MIDI-learn bindings.
- [ ] Move `ControllerPanel` MIDI-learn buttons to compact `CC<n>` / link
  chips; keep flashing label feedback and `cc_name()`.
- [ ] Replace emoji in `app.py`/`controller.py` with `icons.py` icons; verify
  labels don't clip at min size.
- [ ] Status strip: pair dots with text, reduce redundant connection label
  rewrites (only update when state changes), move connection probes out of the
  16 ms timer path.

Acceptance: every existing control still maps to the same `LiveArp` param/action
(keep a control-ID checklist); manual QA on Compose/Live/Setup; no changes to
`live.py`.

## Phase 4 — Song / Scenes timeline (`05-song-scene-timeline.svg`)

UI-only first: add a `SongView` widget (`arpforge/ide/song_view.py`) using a
**read-only adapter** over existing data so the engine stays untouched:

- [ ] Data adapter (`arpforge/ide/song_model.py`, pure UI-side):
  - Song map: bars/4/4, sections from existing `Song`/`Section` + scenes
    timeline (`LiveArp.scene_timeline` bar→name pairs).
  - Scene blocks: snapshot names/order; scene values are read via existing
    `load_scenes()` for summaries.
  - Lanes: Arp (current pattern preview), Bass (mode blocks from
    `LiveArp._bass_mode`/CC 68), Drums (mode blocks from `_drum_mode`/CC 67),
    FX/mutations (UI-side event list), automation lanes (UI-side values),
    pedal/cue events (UI-side list).
  - MIDI import: `mido.MidiFile` in this adapter (lazy import) — map tracks by
    channel/name: ch 0 → Arp, ch 1 → Bass, ch 9/10 → Drums, other → FX/cue
    markers; extract per-track clips/section boundaries. **No engine edit.**
  - Capture output: first version can consume `LiveArp` emitted events via a
    collector sink or offline `Song.render()` in the adapter; no changes to
    engine.
- [ ] Timeline rendering: bar ruler, loop bracket, playhead, scene blocks,
  Arp/Bass/Drums clips, FX blocks, automation curves with nodes, pedal/cues
  lane, dashed drop zone.
- [ ] **Reusable FX instances**: FX library strip (Trance gate, LFO, Build,
  Drop) — drag a type onto the FX lanes any number of times; each instance has
  its own start bar, length (edge drag / numeric field), per-instance params
  and optional S1/S2 live binding. UI-side model only; playback execution of
  arbitrary timeline FX is **needs decision** (park until engine sign-off).
- [ ] Interactions: click select, drag move, edge resize, double-click edit,
  drop FX blocks, click/drag automation nodes, alt-drag duplicate, undo/redo
  (UI-side).
- [ ] Inspector: selected effect instance editor (`Instance n of m`, start
  bar / length, target knob `build_target` = K6, range, ramp, `MUTATES
  FURTHER` list, trigger mapping, expression pin) — read/write through adapter;
  needs engine execution for anything beyond scene recall → **needs decision**.
- [ ] Pedal dock: one expression (CC 11) + two switches (CC 65 / CC 64) with
  **TAP / HOLD dual actions**. Proposed live defaults: S1 TAP = next scene,
  S1 HOLD = toggle FX (Trance gate); S2 TAP = Build/Drop, S2 HOLD = momentary
  FX (LFO). Exp sweeps the armed knob/effect depth. Show live CC values, armed
  macro, mode state and last pedal events by reading existing attributes;
  tap/hold detection & remappable slots live in a small controller/UI layer
  (keep CC 64 build/drop, `cycle_expression_target()` available as an action).
  Pedal/Cues recording to timeline is UI-side first.

### Phase 4b — Live / Perform pedal flow (`06-live-pedal-performance.svg`)

- [ ] `PerformView` widget (desktop Perform tab + plugin Perform shell): live
  map strip (scenes + FX instance ticks + playhead), armed macro knobs with
  `EXP` pin, Live FX rack cards (state, instance schedule strip, pedal binding,
  depth/target), scenes + scene-follow selector, Pedal Action Library chips,
  pedal deck cards.
- [ ] Controller layer (`ide/pedal_controller.py` or equivalent, UI-side):
  map expression (CC 11) to armed target, detect switch tap vs hold (proposed
  ~400 ms) on CC 65 / CC 64, dispatch actions (next scene, toggle FX, momentary
  FX, build/drop, arm/cycle EXP target) through `LiveArp` public calls only;
  show override states and clear momentary overrides on release / toggles on
  next scene or next press.
- [ ] Action library drag/drop to TAP/HOLD slots (remapping); persist in UI
  settings; last-pedal-events readout.
- [ ] Acceptance: existing play/stop/MIDI flows unchanged; tap/hold and
  remapping work under simulated CC messages; no engine/parameter files change.
- [ ] Scene timeline playback: keep using `LiveArp.set_scene_timeline` and
  existing timelines; bar-locked events beyond scene recall require
  **needs decision** (do not modify `live.py` until signed off).

Acceptance: switching to Song view renders from existing scenes/state;
play/pause still uses current transport; no engine/parameter files changed;
adapter unit tests for pure functions (bar math, MIDI track mapping).

## Phase 5 — Plugin editor boundary (**needs architecture decision**)

- [ ] Decide stack and plugin format(s) (VST3 / CLAP / LV2; C++/JUCE,
  Rust/nih-plug + egui, or wrapper). Python/PySide6 cannot embed directly.
- [ ] Port `build_qss`/tokens to the plugin UI toolkit (or generate CSS from
  `theme.COLORS`/`METRICS` so both stay in sync).
- [ ] Implement the Perform view (`03-plugin-ui-concept.svg`) as a thin editor:
  same layout/sections as desktop Perform, host-sync pill placeholder, no
  ALSA/pactl/synth UI.
- [ ] Define editor/processor separation: host can close/reopen the editor;
  state and scheduling live in the processor; UI polls snapshots.
- [ ] Define stable parameter IDs + normalized 0..1 automation mapping (this
  reaches the parameter layer/engine and is explicitly outside the UI-only
  guardrail until approved).
- [ ] Replace desktop-only features per host context (Synth picker, MIDI In,
  Sound toggle, Setup routing, 1 Hz probes); keep MIDI Out enable + all-notes-
  off. Add right-click "assign macro / automation" affordances and `A` badge.

## Cross-cutting checks

- [ ] Contrast: muted text `#9AA3B2` ≥ 4.5:1 on `#151920`/`#1B1E24`; never
  colour-only meaning (role marker shapes; status dot + text).
- [ ] All icon-only buttons have tooltips/accessible names; focus ring visible;
  keyboard shortcuts (`Space` play, `Ctrl+Z`/`Ctrl+Shift+Z` undo/redo).
- [ ] Offscreen `--screenshot` works after every phase; keep `os._exit(rc)`.
- [ ] Run `uv run python -m unittest discover -s tests` after each phase; no
  engine tests should change.

## Suggested order

1. Phase 0 wiring + Phase 1 primitives (low risk, immediately useful).
2. Phase 2 grid upgrade (largest UX win).
3. Phase 3 Compose/Perform reflow.
4. Phase 4 Song view (adapter + view, UI-only data first).
5. Phase 5 plugin shell (only after architecture decision).
