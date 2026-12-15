# Audio & MIDI Cookbook

A plain-English "what connects to what, and in what order" reference for this
rig. For the underlying concepts (PipeWire vs JACK vs ALSA), see
[`AUDIO.md`](AUDIO.md).

---

## The 30-second mental model

```
Arpinator · Ardour · LMMS · FluidSynth · Helm   ← apps
        │
        ▼
   PipeWire  ← the one router (replaced PulseAudio AND JACK)
        │
        ▼
      ALSA   ← kernel drivers → AudioBox, MPK261
```

- **ALSA** = kernel drivers for the hardware. You never touch it directly.
- **PipeWire** = the router. It *is* both the PulseAudio server and the JACK
  server now. MIDI hardware shows up as `Midi-Bridge:*` ports.
- **MIDI has two views of the same wires**: `aconnect -l` (classic ALSA view)
  and `pw-link` (PipeWire view). Use `pw-link` for everything.

## Your gear

| Thing | Type | Connects via | Notes |
|---|---|---|---|
| **AudioBox USB 96** | audio interface | USB | your speakers/inputs hang off it |
| **MPK261** | MIDI keyboard/controller | USB | 4 ports: **Port A = keys/pads**, Port B, MIDI (5-pin DIN), Remote |
| **FluidSynth** | software synth | ALSA MIDI in, PipeWire audio out | quick-play piano (jam) |
| **Arpinator** | arpeggiator | MIDI in → MIDI out | our app |
| **Ardour 9** | DAW | Flatpak, **ALSA backend** | your main DAW |
| **LMMS** | DAW | native | alternative DAW |
| **Helm** | synth **plugin** (LV2/VST) | loaded *inside* Ardour/Carla | not a standalone app |
| **Hydrogen** | drum machine | — | **not installed yet** |
| **Carla** | plugin host | native | run Helm standalone if you want |

---

## The two main setups

### Setup A — Jam (quick play)

```
MPK261  ──MIDI──▶  FluidSynth  ──audio──▶  AudioBox
Arpinator ──MIDI──▶ FluidSynth  ──audio──▶  AudioBox
```

```bash
start-audio jam              # FluidSynth + MPK261 wired
uv run python -m arpforge.ide
```

In the IDE: **🔊 Sound** (arp → FluidSynth), **🎹 MIDI In** (MPK261 → arp),
then play a chord on the keyboard.

### Setup B — Ardour (DAW session)

```
MPK261  ──MIDI──▶  Ardour  (records / plays its instruments)
Arpinator ──MIDI──▶ Ardour  (arpeggio into a track)
Ardour  ──audio──▶ AudioBox  (Ardour owns the box via ALSA)
```

```bash
start-audio ardour           # launches Ardour (Flatpak)
uv run python -m arpforge.ide
```

**Important:** Ardour uses the **ALSA backend**, so while its engine is running
it *takes over the AudioBox* and PipeWire can't use it (device reservation).
So don't run `start-audio jam` (FluidSynth) at the same time as Ardour's engine
— they fight over the box. Stop Ardour's engine to hand the box back.

---

## Order of operations (the sequence that works)

1. **Boot the machine**, run one profile:
   - `start-audio jam` — for a quick play.
   - `start-audio ardour` — for a DAW session.
2. **In Ardour**: open **Window → Audio/MIDI Setup**, start the **engine**
   (backend = ALSA, device = AudioBox USB 96). This exposes Ardour's MIDI ports.
3. **Create a MIDI track**, add **Helm** (LV2) or another instrument to it.
4. **Launch Arpinator**, click **🔊 Sound** and **🎹 MIDI In**.
5. **Route the arp into Ardour** (see below), or just play the MPK261 into
   Ardour directly (it's already a configured MIDI device).
6. **Save**: Arpinator → 💾 Save (patch JSON); Ardour → Session → Save.

## Where MIDI goes / comes from

| Port | Direction | Feeds |
|---|---|---|
| MPK261 Port A | out | your playing → arp (🎹 MIDI In) or DAW |
| Arpinator | out | the arpeggio → FluidSynth / Ardour (🔊 Sound) |
| Arpinator In | in | receives MPK261 (chord hold + CC MIDI-learn) |
| FluidSynth | in | receives notes → plays audio |
| Ardour | in/out | records MIDI, sends to plugins |

## Routing the arp into Ardour

Arpinator's MIDI output is an ALSA-sequencer port named **`Arpinator`**. To send
the arpeggio into an Ardour track:

1. Start Ardour's engine (so its MIDI ports appear).
2. `start-audio route ardour`  — or use `pw-link`:
   ```bash
   pw-link -o | grep -i Arpinator        # find the arp's output
   pw-link -i | grep -i -i ardour        # find Ardour's MIDI input
   pw-link "<arp output>" "<ardour input>"
   ```
3. In Ardour, set the track's MIDI input to the port you just connected.

If `route ardour` says "not found", Ardour's engine isn't running yet.

## MIDI-learn (map MPK261 knobs → Arpinator params)

With **🎹 MIDI In** on, the MPK261's knobs/faders send CC messages that
Arpinator can MIDI-learn to any parameter. (CC → parameter, saved to
`~/.config/arpforge/mappings.json`.)

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| No sound in jam | Walk the chain: FluidSynth running? `pactl get-default-sink` = AudioBox? 🔊 Sound on? MPK261 linked? (`pw-link -l`) |
| "AudioBox not available" | Ardour's engine owns it. Stop Ardour's engine (or use `ardour` profile). |
| Double notes | MPK261 is wired to *both* FluidSynth directly *and* the arp. Disconnect one. |
| `route ardour` not found | Ardour engine not started — start it in Audio/MIDI Setup. |
| PipeWire crash (SIGSEGV) | Kernel 7.0 bug — boot 6.17 (see "Known issue" below). Re-run `start-audio` to re-wire. |

## Walkthrough: Arpinator → Helm in Ardour (step by step)

The full "make the arp play Helm" flow. Do this after booting the **6.17** kernel.

1. **Launch the DAW session**
   ```bash
   start-audio ardour          # starts Ardour (Flatpak)
   ```

2. **Start Ardour's engine** — `Window → Audio/MIDI Setup`, backend **ALSA**,
   device **AudioBox USB 96**, press **Start**. (Until the engine runs, Ardour
   exposes no MIDI/audio ports.)

3. **Make a session + MIDI track** — `Session → New`, then add a **MIDI track**
   (`Track → Add Track or Bus → MIDI`).

4. **Load Helm on the track** — in that track's mixer strip, right-click the
   plugin area → **New Plugin →** search **"Helm"** → add it. Helm is the synth
   that turns the arp's MIDI into sound.

5. **Launch Arpinator**
   ```bash
   uv run python -m arpforge.ide
   ```
   Click **🔊 Sound** (opens Arpinator's MIDI out) and **🎹 MIDI In** (MPK261 → arp).

6. **Route Arpinator → Ardour**
   ```bash
   start-audio route ardour
   ```
   (Or manually: `pw-link` the `Arpinator` output to Ardour's MIDI input.)

7. **Point the track at the arp** — in Ardour, open the track's **input selector**
   and pick the **Arpinator** MIDI port.

8. **Play** — hold a chord (MPK261 or on-screen piano), press **▶ Play** in
   Arpinator. Helm now plays the arpeggio.

9. **Record** — arm the track (red circle), press Ardour's **record + play**.
   The arpeggio lands as editable MIDI. Tweak Helm's sound, quantize,
   re-instrument.

**Troubleshooting this setup**

- No sound → engine running? Helm on the *same* track? track input = Arpinator?
  🔊 Sound on?
- `route ardour` says "not found" → Ardour's engine isn't running yet (step 2).
- "AudioBox unavailable" → Ardour owns it (normal); don't run `start-audio jam`
  at the same time.

**Transport sync** — Arpinator has a `JackClock`. It only applies if Ardour uses
the **JACK/PipeWire** backend (its ALSA backend doesn't speak JACK transport).
To follow Ardour's playhead, switch Ardour's engine to "JACK/Pipewire" and run
`uv run python -m arpforge live --sync jack`.

## Known issue: PipeWire SIGSEGV (kernel 7.0)

PipeWire 1.6.2 crashes (SIGSEGV in `spa.alsa`) on **kernel 7.0.0-43** when ALSA
devices/MIDI clients churn. It does *not* appear on **kernel 6.17.0-41**.
**Fix: boot the 6.17 kernel** (Advanced options → `Linux 6.17.0-41-generic`).
Crash reports are captured in `/var/crash/` (`_usr_bin_pipewire.*.crash`).

To make 6.17 the *permanent* default (so a normal boot no longer lands on 7.0):

```bash
sudo sed -i "s|^GRUB_DEFAULT=.*|GRUB_DEFAULT='Advanced options for Ubuntu>Ubuntu, with Linux 6.17.0-41-generic'|" /etc/default/grub
sudo update-grub
```

## Quick reference — the IDE buttons

| Button | What it does |
|---|---|
| ▶ Play | start/stop the arpeggiator |
| Clear | clear held chord + grid |
| 🎲 Randomize | random params |
| 🔊 Sound | open Arpinator's MIDI output + auto-connect to a synth |
| 🎹 MIDI In | wire the MPK261 into the arp |
| 💾 Save / 📂 Load | save/load a patch (JSON) |
| ✏️ Manual | edit the note grid by hand |
