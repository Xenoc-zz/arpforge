"""Command-line interface.

Usage:
    python -m arpforge list
    python -m arpforge play <preset> [--bpm 138] [--connect fluid] [--seconds 10]
    python -m arpforge live [--bpm 120] [--connect fluid] [--learn swing] ...
"""
from __future__ import annotations

import argparse
import sys
import time


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="arpforge", description="Arpinator arpeggiator")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("list", help="list available presets")

    sub.add_parser("status", help="show the running arp's current state")

    play = sub.add_parser("play", help="play a preset loop live")
    play.add_argument("preset", help="preset name")
    play.add_argument("--bpm", type=float, default=None, help="override tempo")
    play.add_argument("--port", default="Arpinator", help="MIDI port name")
    play.add_argument("--connect", metavar="SUBSTR",
                      help="auto-connect the MIDI port to a PipeWire input matching SUBSTR")
    play.add_argument("--seconds", type=float, default=None,
                      help="auto-stop after N seconds (omit to play until Ctrl-C)")

    live = sub.add_parser("live", help="live arpeggiator: hold a chord, tweak via CC")
    live.add_argument("--root", type=int, default=48, help="tonic MIDI note")
    live.add_argument("--scale", default="natural_minor", help="scale/mode name")
    live.add_argument("--bpm", type=float, default=120.0, help="tempo")
    live.add_argument("--connect", metavar="SUBSTR",
                      help="auto-connect MIDI out to a PipeWire input matching SUBSTR")
    live.add_argument("--in-substr", metavar="SUBSTR",
                      help="auto-connect a MIDI source (e.g. 'mpk') to the input port")
    live.add_argument("--learn", action="append", metavar="PARAM", default=[],
                      help="MIDI-learn: bind the next CC to PARAM (repeatable)")
    live.add_argument("--sync", choices=["internal", "jack"], default="internal",
                      help="clock source: internal tempo, or JACK transport")
    live.add_argument("--osc", type=int, metavar="PORT", default=None,
                      help="send OSC (note/param) to 127.0.0.1:PORT")
    live.add_argument("--mappings", default="~/.config/arpforge/mappings.json",
                      help="file to persist MIDI CC bindings")
    live.add_argument("--seconds", type=float, default=None,
                      help="auto-stop after N seconds")
    live.add_argument("--build-target", type=float, default=150.0, metavar="BPM",
                      help="build/drop pedal ramps to this BPM")
    live.add_argument("--build-bars", type=int, default=4, metavar="N",
                      help="bars over which the build pedal ramps")

    scene = sub.add_parser("scene", help="manage scenes (list, order, loop, set)")
    scene.add_argument("action", choices=["list", "order", "loop", "timeline", "set"],
                       help="what to do")
    scene.add_argument("names", nargs="*",
                       help="scene names (for 'order'), or on/off (for 'loop')")
    scene.add_argument("--drum-mode", type=int, metavar="N",
                       help="0=normal 1=stomper 2=roll 3=solo")
    scene.add_argument("--bass-mode", type=int, metavar="N",
                       help="0=normal 1=roll 2=pump")
    scene.add_argument("--bpm-ramp", type=float, metavar="TARGET",
                       help="accelerate to this BPM over --bpm-ramp-bars bars")
    scene.add_argument("--bpm-ramp-bars", type=int, metavar="N",
                       help="bars over which --bpm-ramp accelerates")

    args = parser.parse_args(argv)
    if args.cmd is None:
        parser.print_help()
        return 1

    from .presets import list_presets, load_preset

    if args.cmd == "list":
        for name in list_presets():
            print(name)
        return 0

    if args.cmd == "status":
        return _run_status()

    if args.cmd == "play":
        return _run_play(args)

    if args.cmd == "scene":
        return _run_scene(args)

    return _run_live(args)


def _run_play(args) -> int:
    from .midi import MidiOut, connect_pipewire
    from .player import Player
    from .presets import load_preset

    song = load_preset(args.preset)
    midi = MidiOut(args.port)
    print(f"opened MIDI port '{args.port}'")
    if args.connect:
        src, dst = connect_pipewire(args.port, args.connect)
        print(f"connected {src} -> {dst}")

    player = Player(song, bpm=args.bpm, midi_out=midi)
    print(f"playing '{args.preset}' @ {player.bpm} BPM "
          f"(port '{args.port}') — Ctrl-C to stop")
    player.start()
    try:
        _wait(args.seconds)
    except KeyboardInterrupt:
        pass
    finally:
        player.stop()
        midi.close()
    return 0


def _run_live(args) -> int:
    from .live import LiveArp
    from .midi import MidiIn, MidiOut, connect_pipewire

    midi_out = MidiOut("Arpinator")
    midi_in = MidiIn("Arpinator In")

    clock = None
    if args.sync == "jack":
        from .jackclock import JackClock
        clock = JackClock()
        print("sync: JACK transport (play/pause follows the transport)")

    osc_out = None
    if args.osc:
        from .osc import OscOut
        osc_out = OscOut("127.0.0.1", args.osc)
        print(f"OSC out -> 127.0.0.1:{args.osc}")

    arp = LiveArp(root=args.root, scale=args.scale, bpm=args.bpm,
                  midi_out=midi_out, midi_in=midi_in, osc_out=osc_out,
                  clock=clock, mappings_path=args.mappings)
    arp.params.set("build_target", args.build_target)
    arp.build_bars = args.build_bars
    for param in args.learn:
        arp.learn(param)

    print(f"live arp: root={args.root} scale={args.scale} bpm={args.bpm} "
          f"sync={args.sync}")
    if args.connect:
        src, dst = connect_pipewire("Arpinator", args.connect)
        print(f"out: {src} -> {dst}")
    if args.in_substr:
        src, dst = connect_pipewire(args.in_substr, "Arpinator In")
        print(f"in:  {src} -> {dst}")
    if args.learn:
        print(f"MIDI-learn queued for: {', '.join(args.learn)} — "
              "twist a knob on your controller to bind each")

    arp.start()
    try:
        _wait(args.seconds)
    except KeyboardInterrupt:
        pass
    finally:
        arp.stop()
        midi_out.close()
        midi_in.close()
        if clock is not None:
            clock.close()
        if osc_out is not None:
            osc_out.close()
    return 0


def _run_scene(args) -> int:
    import json, os
    from .live import DEFAULT_SCENES
    path = os.path.expanduser(DEFAULT_SCENES)
    scenes = {}
    if os.path.exists(path):
        scenes = json.load(open(path))
    if args.action == "list":
        names = [n for n in sorted(scenes) if n not in ("_order", "_loop", "_timeline")]
        order = scenes.get("_order", [])
        loop = scenes.get("_loop", False)
        tl = scenes.get("_timeline", [])
        print("scenes:", ", ".join(names) if names else "(none)")
        print("order: ", " -> ".join(order) if order else "(alphabetical)")
        print("loop:  ", "on" if loop else "off (stop at end)")
        if tl:
            print("timeline:", " -> ".join(f"{b}:{n}" for b, n in tl))
        return 0
    if args.action == "order":
        scenes["_order"] = args.names
        json.dump(scenes, open(path, "w"), indent=2)
        print("order set:", " -> ".join(args.names))
        return 0
    if args.action == "loop":
        on = args.names[0].lower() in ("on", "true", "1", "yes") if args.names else True
        scenes["_loop"] = on
        json.dump(scenes, open(path, "w"), indent=2)
        print("loop:", "on" if on else "off")
        return 0
    if args.action == "timeline":
        tl = []
        for item in args.names:
            bar, _, name = item.partition(":")
            tl.append([int(bar), name])
        scenes["_timeline"] = tl
        json.dump(scenes, open(path, "w"), indent=2)
        print("timeline:", " -> ".join(f"{b}:{n}" for b, n in tl))
        return 0
    if args.action == "set":
        if not args.names:
            warn = "usage: arpforge scene set <name> [--drum-mode N] [--bass-mode N] [--bpm-ramp TARGET --bpm-ramp-bars N]"
            print(warn)
            return 1
        name = args.names[0]
        if name not in scenes:
            print(f"no scene named '{name}' — save one first (CC 66), or run 'scene list'")
            return 1
        sc = scenes[name]
        if args.drum_mode is not None:
            sc["drum_mode"] = min(3, max(0, args.drum_mode))
        if args.bass_mode is not None:
            sc["bass_mode"] = min(2, max(0, args.bass_mode))
        if args.bpm_ramp is not None:
            sc["bpm_ramp"] = args.bpm_ramp
            sc["bpm_ramp_bars"] = args.bpm_ramp_bars or 4
        json.dump(scenes, open(path, "w"), indent=2)
        dm = sc.get("drum_mode", 0); bm = sc.get("bass_mode", 0)
        print(f"scene '{name}': drum_mode={dm} bass_mode={bm} "
              f"bpm_ramp={sc.get('bpm_ramp')}@{sc.get('bpm_ramp_bars', 0)}bars")
        return 0
    return 0


def _run_status() -> int:
    import os
    from .live import STATUS_PATH
    path = os.path.expanduser(STATUS_PATH)
    if os.path.exists(path):
        print(open(path).read())
    else:
        print("no status yet (is the arp running?)")
    return 0


def _wait(seconds: float | None) -> None:
    if seconds is not None:
        time.sleep(seconds)
    else:
        while True:
            time.sleep(1)


if __name__ == "__main__":
    sys.exit(main())
