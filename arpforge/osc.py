"""Minimal OSC encoder (stdlib only, UDP out).

Only the small subset we need — int, float and string arguments — which is
enough for driving a visualizer or remote control. Keeps the core dependency-
free; a full-featured OSC library (python-osc) can be swapped in later.
"""
from __future__ import annotations

import socket
import struct


def _pad(b: bytes) -> bytes:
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
