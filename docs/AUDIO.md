# Audio & MIDI setup (PipeWire / JACK / ALSA)

A short reference for the Linux audio stack this project runs on, and how the
pieces wire together. You do **not** need to run a separate JACK server.

## The stack, bottom to top

```
LMMS · FluidSynth · Arpinator · browsers · games
        │   (apps talk to one of these APIs)
        ▼
┌─────────────────────────────────────────────────┐
│  PipeWire  ← one router/graph for audio AND MIDI │
│    ├─ pipewire-pulse  → PulseAudio apps          │
│    └─ JACK shim (pw-jack) → JACK apps            │
└─────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────┐
│  ALSA  ← kernel drivers (sound cards, MIDI)      │
└─────────────────────────────────────────────────┘
```

- **ALSA** = kernel drivers. Bottom layer; you rarely touch it directly.
- **PipeWire** = the router that *replaced* both PulseAudio and JACK. Always
  running as a user service (`pipewire`, `pipewire-pulse`, `wireplumber`).
- **JACK** = not running. PipeWire *pretends* to be JACK for apps that demand
  it (`pw-jack`). `qjackctl` is just a graph viewer here.
- **MIDI** has two parallel views of the same thing:
  - **ALSA sequencer** — classic view via `aconnect -l` (MPK261, FluidSynth).
  - **PipeWire MIDI** — via `pw-link`; ALSA-MIDI devices appear as
    `Midi-Bridge:*` ports, so everything is routable in one graph.

**Rule of thumb:** use `pw-link` for all routing. `aconnect` still works for
ALSA-MIDI devices but it's a second, separate view of the same wires.

## Devices on this machine

| What | Where | Notes |
|---|---|---|
| MPK261 keyboard | ALSA MIDI, `Midi-Bridge:MPK261:*` | 4 ports; **Port A** = keys/pads |
| PreSonus AudioBox USB 96 | default sink `…iec958-stereo` | digital out, 48 kHz |
| FluidSynth | `-a pipewire -m alsa_seq` | quick-play synth (default-GM.sf3) |
| LMMS | DAW | must enable ALSA-seq MIDI input (below) |
| Arpinator | virtual MIDI out `Arpinator` | self-connects via `pw-link` |

## Using `start-audio`

```bash
start-audio              # stack up, AudioBox default, FluidSynth + LMMS, MPK261→FluidSynth
start-audio status       # show ports, links, default sink
start-audio route lmms   # Arpinator MIDI → LMMS
start-audio route fluid  # Arpinator MIDI → FluidSynth (default)
start-audio stop         # stop FluidSynth
NO_LMMS=1 start-audio    # quick jam, skip LMMS
```

The script is tracked in this repo as `scripts/start-audio`; put it on
`PATH` with `install -m755 scripts/start-audio ~/.local/bin/`. This machine's
rebuild notes (packages, versions, gotchas) are in [`SETUP.md`](SETUP.md).

Two common flows:

**Jam** — `start-audio`, then play the MPK261 (→ FluidSynth → AudioBox), or run
Arpinator and click **🔊 Sound** (auto-connects to FluidSynth).

**DAW session** — `start-audio` (LMMS starts too), then `start-audio route lmms`
once Arpinator is running with **🔊 Sound** on, so the arpeggiated notes play
LMMS's own instruments instead of FluidSynth.

## One manual step in LMMS

LMMS only listens for MIDI once you set its MIDI interface:

1. `Edit → Settings → MIDI` (the "MIDI" tab).
2. Set the interface to **ALSA Sequencer**.
3. Enable the MIDI input on the instrument track you want the arp to play.

After that, LMMS shows up in `pw-link -i` as `Midi-Bridge:LMMS:*`, and
`start-audio route lmms` can reach it.

## Useful commands

```bash
pactl list sinks short          # audio outputs (the AudioBox)
pactl get-default-sink          # where new apps play
pw-link -o                      # MIDI/audio outputs
pw-link -i                      # MIDI/audio inputs
pw-link -l                      # current links (the patchbay graph)
aconnect -l                     # the classic ALSA-MIDI view
```

## What the old script got wrong (now fixed)

- `aconnect 20:0` hard-coded the AudioBox MIDI port (fragile + wrong target).
  Now ports are found by name (`MPK261`, `FLUID Synth`).
- `pactl move-sink-input "$FSINK"` fed a *sink* ID to a *sink-input* command
  (no-op). Removed — FluidSynth already routes to the default sink.
- `xdg-terminal-exec` launched FluidSynth in a throwaway terminal. Now it runs
  headless and survives the terminal.
- `pw-jack qjackctl` was redundant; removed (use `pw-link -l` instead).
