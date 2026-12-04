"""MIDI output backend (mido + rtmidi) and PipeWire routing helpers.

``mido`` is imported lazily so the core package stays importable with zero
dependencies. The MIDI backend is Linux/PipeWire oriented (the project is
Linux-only).
"""
from __future__ import annotations

import subprocess

from .events import ControlChange, Event, NoteOff, NoteOn


class MidiOut:
    """Opens a virtual ALSA MIDI port and sends engine events out of it."""

    def __init__(self, port_name: str = "ArpForge", virtual: bool = True):
        import mido
        self._mido = mido
        self._port = mido.open_output(port_name, virtual=virtual)
        self.port_name = port_name

    def send(self, event: Event) -> None:
        m = self._mido
        if isinstance(event, NoteOn):
            self._port.send(m.Message("note_on", note=event.note,
                                      velocity=event.velocity, channel=event.channel))
        elif isinstance(event, NoteOff):
            self._port.send(m.Message("note_off", note=event.note,
                                      velocity=0, channel=event.channel))
        elif isinstance(event, ControlChange):
            self._port.send(m.Message("control_change", control=event.control,
                                      value=event.value, channel=event.channel))
        # OscMessage has no MIDI equivalent; ignored here.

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

    def __init__(self, port_name: str = "ArpForge In", virtual: bool = True):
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
