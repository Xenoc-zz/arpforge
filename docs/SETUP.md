# Rig setup — rebuild notes

What this machine runs, how it was installed, and the traps found on the way.
Companion to [`AUDIO.md`](AUDIO.md) (concepts) and
[`AUDIO-COOKBOOK.md`](AUDIO-COOKBOOK.md) (wiring recipes).

The previous laptop (and its only copy of `start-audio`) was destroyed, so
everything below was rebuilt from scratch and verified piece by piece.

## Host

| | |
|---|---|
| OS | Ubuntu 26.04 LTS, kernel `7.0.0-48-generic` (no realtime-kernel work needed) |
| Audio | PipeWire 1.6.2 + `pipewire-pulse` + WirePlumber — no JACK server, no `qjackctl` |
| RAM | 8 GB, plus 4 GB disk swap and a 4 GB zram device (zstd) |
| Interface | PreSonus AudioBox USB 96 (`194f:0303`) → `alsa_output.usb-PreSonus_…analog-stereo` |
| Keyboard | AKAI MPK261, USB `09e8:0025`, ALSA client with Port A/B/MIDI/Remote |

MIDI is routed through the **ALSA sequencer** (`aconnect`), not `pw-link`:
Arpinator's rtmidi ports only exist in that view, and routing ALSA-MIDI through
PipeWire has crashed this stack before.

## Installed with apt

```bash
sudo apt-get update
sudo apt-get install -y pulseaudio-utils alsa-utils libasound2-plugins \
                        ardour lmms carla hydrogen yoshimi synthv1
```

| Package | Why |
|---|---|
| `pulseaudio-utils` | `pactl` (sink list/volume) and `parec` (monitor recording) |
| `alsa-utils` | `aconnect`, `amidi`, `alsamixer` — the MIDI routing tools |
| `libasound2-plugins` | ALSA→PipeWire bridge, so plain-ALSA apps (Helm) reach PipeWire |
| `ardour` | DAW, apt build 9.0.0 (not Flatpak — flatpak is not installed here) |
| `lmms` | second DAW / sketchpad, also useful as a plain ALSA-seq MIDI target |
| `carla` | plugin host if Helm should run as a plugin instead of standalone |
| `hydrogen` | drum machine |
| `yoshimi` | Helm replacement: ZynAddSubFX engine, ALSA-MIDI that accepts `aconnect`, audio via ALSA `default` → PipeWire → AudioBox |
| `synthv1` | lightweight subtractive polysynth (Qt), ALSA-MIDI, trance pad/mono partner |

## Helm 0.9.0

Not in the Ubuntu archive; the official 64-bit `.deb` works:

```bash
wget -O /tmp/helm.deb https://tytel.org/static/dist/helm_0.9.0_amd64_r.deb
sudo apt-get install -y /tmp/helm.deb
```

Its 14.04-era dependencies all resolve on 26.04: `libasound2` is provided by
`libasound2t64`, `libgcc1` by `libgcc-s1`, plus `libgl1`. Installs
`/usr/bin/helm` and the LV2/LXvst plugin copies (`ldd` clean).

## Deliberately NOT installed

| | Why |
|---|---|
| `fluidsynth` | not wanted; Helm covers the synth role. `start-audio` skips every fluid step when the binary is missing |
| `surge-xt` | not wanted; those profiles stay as graceful "not installed" stubs |
| `qjackctl` | there is no JACK server — `pw-link -l` is the patchbay |

## Python environment

`uv sync --all-groups` with **Python 3.12** on purpose: `uv.lock` pins
`python-rtmidi` 1.5.8, whose wheels stop at cp312. 3.13/3.15 try to build from
source and fail without a C++ toolchain.

```
Python 3.12.3 · mido 1.3.3 · python-rtmidi 1.5.8 · PySide6 6.8.3 · pytest
```

```bash
uv run python -m unittest discover -s tests   # 98 tests, OK
uv run python examples/demo.py                # renders the trance/prog examples
uv run python -m arpforge.ide                 # ArpIDE
```

## `start-audio`

The original lived only on the dead laptop, so `scripts/start-audio` is a
rebuild from these docs. Install it onto `PATH`:

```bash
install -m755 scripts/start-audio ~/.local/bin/start-audio
```

```bash
start-audio                  # jam: Helm (FluidSynth only if installed), keyboard wired
start-audio helm             # launch Helm, keyboard -> Helm
start-audio yoshimi          # launch Yoshimi, keyboard -> Yoshimi (recommended synth)
start-audio synthv1          # launch synthv1, keyboard -> synthv1
start-audio helm-arp         # Helm + keyboard -> Arpinator -> Helm
start-audio ardour|lmms|carla|hydrogen
start-audio arp [--no-fluid]
start-audio route <yoshimi|synthv1|helm|lmms|ardour|carla|hydrogen>
start-audio status           # sinks, processes, ALSA ports, PipeWire links
start-audio stop             # stop FluidSynth
```

Facts that shaped the script:

- **Arpinator's port only appears in `aconnect -l`.** rtmidi virtual ports are
  invisible to `aconnect -i`/`-o`, so the script parses `-l` and prefers an
  *exact* port-name match — `Arpinator`, never the `Arpinator In` shadow.
- **GUI apps publish their MIDI port a second or two after launch.** The script
  polls for it (`wait_port`, up to 10 s) instead of failing once.
- **MPK261 Port A is keys/pads.** Over USB it is `MPK261 Port A`; through a
  5-pin DIN into the AudioBox the notes arrive on `AudioBox USB 96 MIDI 1`,
  which the script uses as a fallback.
- FluidSynth, Surge XT and Flatpak paths are all guarded by binary presence, so
  a machine without them still works.

## Checks

```bash
start-audio status        # sinks, processes, ALSA ports, PipeWire links
scripts/test-audio-path   # 3 stages, plays a 0.5 s tone and measures it
```

`test-audio-path` reports: keyboard port found → keyboard subscribed into the
synth → synth stream linked to the sink → a 440 Hz tone actually reaches the
sink (measured from the sink monitor). It cannot check that a synth turns notes
into sound — see the first trap below.

## Traps worth remembering

- **Helm's MIDI inputs cannot be patched into from outside.** The JUCE/ALSA
  ports show `(-we-)` in `/proc/asound/seq/clients`, so
  `aconnect <src> <helm-port>` fails with EPERM for every source, in both
  directions. Helm subscribes at startup to *every* hardware input — including
  MPK261 Port B, MIDI and Remote. If pads or faders start misbehaving, that is
  the reason; trim it in Helm's MIDI settings.
- **Drive Arpinator into Yoshimi (or synthv1), not Helm or ZynAddSubFX.** Helm refuses external MIDI (above). ZynAddSubFX (already installed) also won't do: its ALSA backend grabs the *first* hardware card (`hw:0`, the laptop's ALC285) instead of ALSA `default`, so its audio never reaches the AudioBox. Yoshimi and synthv1 use ALSA `default` → PipeWire → AudioBox.
- **Ardour on the ALSA backend takes over the AudioBox.** While its engine runs,
  PipeWire cannot use the box — do not run `start-audio jam` simultaneously.
- **The sink sits at 100 %, gain belongs to the AudioBox knob.** It defaults to
  40 % (−24 dB) after install, which is easily mistaken for "no sound".
- **`set -e` in an interactive shell closes the terminal** on the first failing
  command — including a declined `sudo` or a `grep` with no match. Keep it in
  script files only.
- **`pw-record --target=<sink>.monitor` recorded pure silence here**;
  `parec --device=<sink>.monitor` works. `test-audio-path` uses `parec`.
- `/proc/asound/seq/clients` right-aligns client numbers (`Client  24 :`), so
  `^Client [0-9]` only matches three-digit clients — use `^Client[ \t]+[0-9]`.

## 8 GB RAM tuning

Compressed swap in RAM beats disk swap on this box:

```bash
sudo apt-get install -y systemd-zram-generator
```

`/etc/systemd/zram-generator.conf`:

```ini
[zram0]
zram-size = 4096
compression-algorithm = zstd
```

`/etc/sysctl.d/99-zram.conf`: `vm.swappiness=100`.

Order matters: the generator reads the config when the unit starts, so write
the file **before** `systemctl daemon-reload && systemctl start
systemd-zram-setup@zram0.service`, otherwise the device comes up with the
defaults (`lzo-rle`, half of RAM). Verify with `zramctl` — you want
`zstd` and `4G`, priority 100 above the disk swap.
