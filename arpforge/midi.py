"""MIDI output backend (mido + rtmidi) and PipeWire routing helpers.

``mido`` is imported lazily so the core package stays importable with zero
dependencies. The MIDI backend is Linux/PipeWire oriented (the project is
Linux-only).
"""
from __future__ import annotations

import re
import subprocess

from .events import ControlChange, Event, NoteOff, NoteOn


class MidiOut:
    """Opens a virtual ALSA MIDI port and sends engine events out of it."""

    def __init__(self, port_name: str = "Arpinator", virtual: bool = True):
        import mido
        self._mido = mido
        self._port = mido.open_output(port_name, virtual=virtual)
        self.port_name = port_name

    def send(self, event: Event) -> None:
        m = self._mido
        if isinstance(event, NoteOn):
            # Clamp defensively: the arp can push a pitch out of 0..127 when
            # octaves + octave-shift stack on high held notes; mido raises
            # ValueError otherwise, which killed the scheduler thread.
            note = max(0, min(127, int(event.note)))
            vel = max(0, min(127, int(event.velocity)))
            self._port.send(m.Message("note_on", note=note,
                                      velocity=vel, channel=event.channel))
        elif isinstance(event, NoteOff):
            note = max(0, min(127, int(event.note)))
            self._port.send(m.Message("note_off", note=note,
                                      velocity=0, channel=event.channel))
        elif isinstance(event, ControlChange):
            self._port.send(m.Message("control_change", control=event.control,
                                      value=event.value, channel=event.channel))
        # OscMessage has no MIDI equivalent; ignored here.

    def tick16(self) -> None:
        """Send a 16th-note tick (CC 102) that the drum brain follows.

        (rtmidi's ALSA backend can't send MIDI clock 0xF8, so we use an
        undefined CC as a tick instead.)
        """
        self._port.send(self._mido.Message("control_change", control=102,
                                           value=127, channel=0))

    def bar_reset(self) -> None:
        """Send a bar-boundary reset (CC 103); the drum brain snaps to step 0."""
        self._port.send(self._mido.Message("control_change", control=103,
                                           value=127, channel=0))

    def drum_mode(self, mode: int) -> None:
        """Send the drum directive CC (104): 0=normal 1=stomper 2=roll 3=solo."""
        self._port.send(self._mido.Message("control_change", control=104,
                                           value=min(3, max(0, mode)) * 32,
                                           channel=0))

    def panic(self) -> None:
        """Send All-Notes-Off on every channel (used on stop)."""
        m = self._mido
        for ch in range(16):
            self._port.send(m.Message("control_change", control=123,
                                      value=0, channel=ch))

    def close(self) -> None:
        self._port.close()


class MidiIn:
    """Opens a virtual ALSA MIDI input port and yields incoming messages.

    ``poll()`` is meant to be called repeatedly from a single thread (the
    live-arp scheduler thread); it returns ``(kind, data)`` tuples:

    * ``("note_on", (note, velocity))``
    * ``("note_off", (note,))``
    * ``("cc", (control, value))``
    """

    def __init__(self, port_name: str = "Arpinator In", virtual: bool = True):
        import mido
        self._mido = mido
        self._port = mido.open_input(port_name, virtual=virtual)
        self.port_name = port_name

    def poll(self):
        for msg in self._port.iter_pending():
            if msg.type == "note_on":
                yield ("note_on", (msg.note, msg.velocity))
            elif msg.type == "note_off":
                yield ("note_off", (msg.note,))
            elif msg.type == "control_change":
                yield ("cc", (msg.control, msg.value))

    def close(self) -> None:
        self._port.close()


def list_ports() -> list[str]:
    import mido
    return mido.get_output_names()


def connect_pipewire(source_substr: str, target_substr: str) -> tuple[str, str]:
    """Connect two PipeWire/JACK MIDI ports by substring match.

    Finds the first output port containing ``source_substr`` and the first
    input port containing ``target_substr``, then links them via ``pw-link``.
    Linux/PipeWire only (the project's target platform).
    """
    def _find(args: list[str], needle: str) -> str:
        out = subprocess.run(args, capture_output=True, text=True,
                             check=True).stdout
        needle = needle.lower()
        for line in out.splitlines():
            line = line.strip()
            if needle in line.lower():
                return line
        raise RuntimeError(f"no port matching {needle!r} in `pw-link {' '.join(args[1:])}`")

    src = _find(["pw-link", "-o"], source_substr)
    dst = _find(["pw-link", "-i"], target_substr)
    subprocess.run(["pw-link", src, dst], check=True)
    return src, dst


def disconnect_pipewire(source_substr: str, target_substr: str) -> bool:
    """Disconnect two PipeWire/JACK MIDI ports by substring match (best-effort).

    Returns True if both ports were found (whether or not a link existed).
    """
    def _find(args: list[str], needle: str):
        out = subprocess.run(args, capture_output=True, text=True).stdout
        needle = needle.lower()
        for line in out.splitlines():
            if needle in line.lower():
                return line.strip()
        return None

    src = _find(["pw-link", "-o"], source_substr)
    dst = _find(["pw-link", "-i"], target_substr)
    if not src or not dst:
        return False
    subprocess.run(["pw-link", "-d", src, dst], capture_output=True)
    return True


# --- direct ALSA sequencer routing (bypasses PipeWire's MIDI bridge) --------

def _alsa_ports() -> list[tuple[str, str, str]]:
    """Parse ``aconnect -l`` into ``[(client, port, "client_name port_name")]``."""
    out = subprocess.run(["aconnect", "-l"], capture_output=True,
                         text=True, check=True).stdout
    client = cname = None
    ports: list[tuple[str, str, str]] = []
    for line in out.splitlines():
        m = re.match(r"^client (\d+): '([^']*)'", line)
        if m:
            client, cname = m.group(1), m.group(2)
            continue
        p = re.match(r"^\s+(\d+)\s+'([^']*)'", line)
        if p and client:
            ports.append((client, p.group(1), f"{cname} {p.group(2)}"))
    return ports


def _alsa_find(needle: str, ports) -> str:
    for client, port, name in ports:
        if needle.lower() in name.lower():
            return f"{client}:{port}"
    raise RuntimeError(f"no ALSA port matching {needle!r}")


class AlsaRefused(Exception):
    """An ALSA port exists but refused a subscription (``aconnect`` returned EPERM).

    Deliberately *not* a ``RuntimeError``: callers use ``except RuntimeError``
    to mean "port not found (keep looking)", whereas this means "port found but
    it will not take the link" (give up on that target).
    """


def connect_alsa(source_substr: str, target_substr: str) -> tuple[str, str]:
    """Connect two ALSA sequencer ports by name substring (direct, no PipeWire).

    Raises ``AlsaRefused`` when both ports exist but the connection is refused
    (e.g. a synth whose JUCE ports are not subscribable from outside, like Helm)
    so callers can react instead of silently retrying.
    """
    ports = _alsa_ports()
    src = _alsa_find(source_substr, ports)
    dst = _alsa_find(target_substr, ports)
    res = subprocess.run(["aconnect", src, dst], capture_output=True, text=True)
    if res.returncode != 0:
        reason = (res.stderr or res.stdout or "").strip() or "connection refused"
        raise AlsaRefused(f"aconnect {src} -> {dst}: {reason}")
    return src, dst


def disconnect_alsa(source_substr: str, target_substr: str) -> bool:
    """Disconnect two ALSA sequencer ports by name substring (best-effort)."""
    try:
        ports = _alsa_ports()
        src = _alsa_find(source_substr, ports)
        dst = _alsa_find(target_substr, ports)
    except RuntimeError:
        return False
    subprocess.run(["aconnect", "-x", src, dst])
    return True


def disconnect_alsa_all(source_substr: str, target_substr: str) -> bool:
    """Disconnect ``source`` from *every* port matching ``target``.

    Multi-port synths (e.g. Helm) create one input per MIDI device, so the
    single-port :func:`disconnect_alsa` misses the actual link. This cuts the
    source from all of them. Returns True if any matching target was found.
    """
    ports = _alsa_ports()
    try:
        src = _alsa_find(source_substr, ports)
    except RuntimeError:
        return False
    found = False
    for client, port, name in ports:
        if target_substr.lower() in name.lower():
            subprocess.run(["aconnect", "-x", src, f"{client}:{port}"],
                           capture_output=True)
            found = True
    return found


def connect_alsa_all(source_substr: str, target_substr: str) -> int:
    """Connect *every* source port matching ``source_substr`` to ``target``.

    Multi-port controllers (e.g. MPK261: Port A/B + MIDI + Remote) expose their
    keys on one port and their faders/knobs on another, so connecting just the
    first match leaves controls dead. Returns the number of links made.
    """
    ports = _alsa_ports()
    try:
        dst = _alsa_find(target_substr, ports)
    except RuntimeError:
        return 0
    made = 0
    for client, port, name in ports:
        if source_substr.lower() in name.lower():
            res = subprocess.run(["aconnect", f"{client}:{port}", dst],
                                 capture_output=True, text=True)
            if res.returncode == 0:
                made += 1
    return made


def disconnect_alsa_every(source_substr: str, target_substr: str) -> int:
    """Disconnect *every* source port matching ``source_substr`` from every port
    matching ``target_substr`` (best-effort). Returns the number removed."""
    ports = _alsa_ports()
    srcs = [(c, p) for c, p, n in ports if source_substr.lower() in n.lower()]
    dsts = [(c, p) for c, p, n in ports if target_substr.lower() in n.lower()]
    made = 0
    for sc, sp in srcs:
        for dc, dp in dsts:
            res = subprocess.run(["aconnect", "-x", f"{sc}:{sp}", f"{dc}:{dp}"],
                                 capture_output=True, text=True)
            if res.returncode == 0:
                made += 1
    return made


def wire_ide() -> int:
    """Wire the full IDE rig, idempotently.

    Links: MPK261 (all ports) -> Arpinator In, Arpinator -> yoshimi,
    DrumBrain -> yoshimi, Arpinator -> DrumBrain In (clock). Uses exact port
    names so "Arpinator" (out) never collides with "Arpinator In". Returns the
    number of links made (or kept).
    """
    ports = _alsa_ports()

    def port_endswith(needle: str, *, hint: str | None = None) -> str | None:
        """First port whose full name ends with ``needle`` (optionally filtered
        by a client-name hint)."""
        for client, port, name in ports:
            if not name.rstrip().lower().endswith(needle.lower()):
                continue
            if hint and hint.lower() not in name.lower():
                continue
            return f"{client}:{port}"
        return None

    arpin = port_endswith("Arpinator In")
    arpout = port_endswith("Arpinator")
    drums = port_endswith("DrumBrain")
    drumin = port_endswith("DrumBrain In")
    yosh = next((f"{c}:{p}" for c, p, n in ports
                 if "yoshimi" in n.lower() and "input" in n.lower()), None)

    made = 0

    def link(src: str | None, dst: str | None) -> bool:
        if not src or not dst:
            return False
        return subprocess.run(["aconnect", src, dst],
                              capture_output=True).returncode == 0

    # every MPK port -> arp in
    for client, port, name in ports:
        if "mpk261" in name.lower() and arpin:
            if link(f"{client}:{port}", arpin):
                made += 1
    for src, dst in ((arpout, yosh), (drums, yosh), (arpout, drumin)):
        if link(src, dst):
            made += 1
    return made
