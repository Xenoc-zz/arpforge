"""JACK transport clock via ctypes — reads transport BBT position.

Linux/PipeWire only. Loads PipeWire's JACK shim directly so it connects to the
running PipeWire graph with no real jackd and no ``pw-jack`` wrapper. Any object
exposing ``ticks() -> int`` can be the clock for the live arp / player, so this
is a drop-in for :class:`~arpforge.clock.TempoClock`.

``ticks()`` returns ticks *normalized to the engine's PPQN* (960/quarter), so
the engine's step math is unchanged regardless of the transport's own tick
resolution (JACK's default is typically 1920/beat).
"""
from __future__ import annotations

import ctypes
import glob

from .clock import PPQN

_JACK_NO_START_SERVER = 0x01
_JACK_USE_EXACT_NAME = 0x02
_JACK_POSITION_BBT = 0x10
_TRANSPORT_ROLLING = 1  # states >= 1 advance (rolling/looping/starting)


class _JackPosition(ctypes.Structure):
    _fields_ = [
        ("unique_1", ctypes.c_uint64),
        ("usecs", ctypes.c_uint64),
        ("frame_rate", ctypes.c_uint32),
        ("frame", ctypes.c_uint32),
        ("valid", ctypes.c_uint32),
        ("bar", ctypes.c_int32),
        ("beat", ctypes.c_int32),
        ("tick", ctypes.c_int32),
        ("bar_start_tick", ctypes.c_double),
        ("beats_per_bar", ctypes.c_float),
        ("beat_type", ctypes.c_float),
        ("ticks_per_beat", ctypes.c_double),
        ("beats_per_minute", ctypes.c_double),
        ("frame_time", ctypes.c_double),
        ("next_time", ctypes.c_uint32),
        ("bbt_offset", ctypes.c_uint32),
        ("audio_frames_per_video_frame", ctypes.c_double),
        ("video_offset", ctypes.c_uint32),
        ("padding", ctypes.c_int32 * 7),
        ("unique_2", ctypes.c_uint64),
    ]


def _find_jack_lib() -> str:
    for pat in (
        "/usr/lib/x86_64-linux-gnu/pipewire-*/jack/libjack.so.0",
        "/usr/lib/pipewire-*/jack/libjack.so.0",
        "/usr/lib64/pipewire-*/jack/libjack.so.0",
    ):
        hits = glob.glob(pat)
        if hits:
            return hits[0]
    return "libjack.so.0"


class JackClock:
    def __init__(self, client_name: str = "arpforge-clock"):
        self._lib = ctypes.CDLL(_find_jack_lib())

        self._lib.jack_client_open.restype = ctypes.c_void_p
        self._lib.jack_client_open.argtypes = [
            ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        self._lib.jack_transport_query.restype = ctypes.c_int
        self._lib.jack_transport_query.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(_JackPosition)]
        self._lib.jack_activate.restype = ctypes.c_int
        self._lib.jack_activate.argtypes = [ctypes.c_void_p]
        self._lib.jack_client_close.argtypes = [ctypes.c_void_p]

        status = ctypes.c_int(0)
        self._client = self._lib.jack_client_open(
            client_name.encode(),
            _JACK_NO_START_SERVER | _JACK_USE_EXACT_NAME,
            ctypes.byref(status),
        )
        if not self._client:
            raise RuntimeError("cannot connect to JACK (is PipeWire running?)")

        self._lib.jack_activate(self._client)
        self._pos = _JackPosition()
        self._last_ticks = 0

    def _query(self) -> int:
        return self._lib.jack_transport_query(self._client, ctypes.byref(self._pos))

    @property
    def rolling(self) -> bool:
        return self._query() >= _TRANSPORT_ROLLING

    @property
    def bpm(self) -> float:
        self._query()
        return float(self._pos.beats_per_minute)

    def ticks(self) -> int:
        self._query()
        if not (self._pos.valid & _JACK_POSITION_BBT):
            return self._last_ticks
        scale = PPQN / self._pos.ticks_per_beat
        beats = (self._pos.bar - 1) * self._pos.beats_per_bar + (self._pos.beat - 1)
        jack_ticks = beats * self._pos.ticks_per_beat + self._pos.tick
        self._last_ticks = int(jack_ticks * scale)
        return self._last_ticks

    def close(self) -> None:
        if self._client:
            self._lib.jack_client_close(self._client)
            self._client = None
