"""Minimal OSC encoder (stdlib only, UDP out).

Only the small subset we need — int, float and string arguments — which is
enough for driving a visualizer or remote control. Keeps the core dependency-
free; a full-featured OSC library (python-osc) can be swapped in later.
"""
from __future__ import annotations

import socket
import struct


def _pad(b: bytes) -> bytes:
    # OSC strings are null-terminated, then padded to a 4-byte boundary.
    b += b"\x00"
    return b + b"\x00" * ((4 - len(b) % 4) % 4)


def _type_tag(v) -> str:
    if isinstance(v, bool):
        return "i"
    if isinstance(v, int):
        return "i"
    if isinstance(v, float):
        return "f"
    if isinstance(v, str):
        return "s"
    return "i"


def _encode(v) -> bytes:
    if isinstance(v, bool):
        v = int(v)
    if isinstance(v, int):
        return struct.pack(">i", v)
    if isinstance(v, float):
        return struct.pack(">f", v)
    if isinstance(v, str):
        return _pad(v.encode())
    return struct.pack(">i", int(v))


def pack_message(address: str, args: tuple) -> bytes:
    addr = _pad(address.encode())
    typetag = _pad(("," + "".join(_type_tag(a) for a in args)).encode())
    return addr + typetag + b"".join(_encode(a) for a in args)


class OscOut:
    """Send OSC messages over UDP to a host:port (e.g. a visualizer)."""

    def __init__(self, host: str = "127.0.0.1", port: int = 9000):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._addr = (host, port)

    def send(self, address: str, *args) -> None:
        self._sock.sendto(pack_message(address, args), self._addr)

    def close(self) -> None:
        self._sock.close()


def unpack_message(data: bytes):
    """Decode a single OSC message; returns ``(address, args)`` or ``None``."""
    try:
        if not data or b"\x00" not in data:
            return None
        addr_end = data.index(b"\x00")
        address = data[:addr_end].decode("utf-8", errors="replace")
        pos = (addr_end + 4) & ~3
        if pos >= len(data) or data[pos:pos + 1] != b",":
            return None
        pos += 1
        tag_end = data.index(b"\x00", pos)
        typetag = data[pos:tag_end].decode()
        pos = (tag_end + 4) & ~3
        args = []
        for t in typetag:
            if t == "i":
                args.append(struct.unpack(">i", data[pos:pos + 4])[0])
                pos += 4
            elif t == "f":
                args.append(struct.unpack(">f", data[pos:pos + 4])[0])
                pos += 4
            elif t == "s":
                end = data.index(b"\x00", pos)
                args.append(data[pos:end].decode("utf-8", errors="replace"))
                pos = (end + 4) & ~3
            else:
                break
        return address, args
    except (ValueError, IndexError, struct.error):
        return None


class OscIn:
    """Receive OSC messages over UDP (non-blocking :meth:`poll`)."""

    def __init__(self, host: str = "127.0.0.1", port: int = 9000):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind((host, port))
        self._sock.setblocking(False)

    @property
    def port(self) -> int:
        return self._sock.getsockname()[1]

    def poll(self):
        """Return a list of ``(address, args)`` messages received since last call."""
        out = []
        while True:
            try:
                data, _ = self._sock.recvfrom(65536)
            except BlockingIOError:
                break
            m = unpack_message(data)
            if m:
                out.append(m)
        return out

    def close(self) -> None:
        self._sock.close()
