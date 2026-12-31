"""Plays the voice. One thread owns the device stream from its opening to its end.

v5's player aborts the stream from another thread. On 29 December 2026 that crashed the process on this laptop
(an access violation inside the write call, twice in 25 cuts), and when it did not crash, the device went on until
the piece it was writing had ended, up to two seconds later. Here nobody else touches the stream: the owner writes
10 ms at a time and looks at a flag in between.
"""

from __future__ import annotations

import asyncio
import logging
import queue
import threading
import time
from typing import Any, Callable, Optional

logger = logging.getLogger("muthis.v6.player")

BLOCK_S = 0.01
_END = object()


def preferred_name(way: str = "Out") -> str:
    """The device Windows prefers at this moment for `Out` or `In` (its first 31 characters), "" when unknown."""
    import ctypes
    from ctypes import wintypes

    class Caps(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("mid", wintypes.WORD), ("pid", wintypes.WORD), ("version", wintypes.UINT),
                    ("name", wintypes.WCHAR * 32), ("formats", wintypes.DWORD), ("channels", wintypes.WORD),
                    ("reserved", wintypes.WORD), ("support", wintypes.DWORD)]
    winmm = ctypes.windll.winmm
    number, flags, caps = wintypes.DWORD(), wintypes.DWORD(), Caps()
    mapper, preferred_get = ctypes.c_void_p(0xFFFFFFFF), 0x2015
    if getattr(winmm, f"wave{way}Message")(mapper, preferred_get, ctypes.byref(number), ctypes.byref(flags)):
        return ""
    if getattr(winmm, f"wave{way}GetDevCapsW")(ctypes.c_size_t(number.value), ctypes.byref(caps), ctypes.sizeof(caps)):
        return ""
    return caps.name


def open_stream(rate: int) -> Any:
    """WASAPI is heard 25 ms after a write, MME 91 to 183 ms. But the audio library reads the devices only once, so
    when he has changed to headphones since then, the MME mapper is used: it follows the choice of Windows."""
    import sounddevice as sd
    try:
        api = next(a for a in sd.query_hostapis() if "WASAPI" in a["name"])
        device, now = api["default_output_device"], preferred_name()
        if device >= 0 and now and sd.query_devices(device)["name"].startswith(now):
            return sd.RawOutputStream(samplerate=rate, channels=1, dtype="int16", device=device, latency="low",
                                      extra_settings=sd.WasapiSettings(auto_convert=True))
    except Exception as error:  # noqa: BLE001 - the mapper below plays on every machine
        logger.info("[player] WASAPI is not used (%s)", type(error).__name__)
    return sd.RawOutputStream(samplerate=rate, channels=1, dtype="int16", latency="low")


class Player:
    """start -> feed()* -> finish, or abort at any moment. `played_seconds` is what he has really heard."""

    def __init__(self, rate: int, *, open_stream: Callable[[int], Any] = open_stream) -> None:
        self._rate, self._open = rate, open_stream
        self._queue: queue.Queue = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._error: Optional[BaseException] = None
        self._cut = threading.Event()
        self._silent = threading.Event()         # the device was stopped, or there is nothing to stop
        self._first: Optional[float] = None      # when the first sample is heard
        self._written_s = 0.0
        self._stopped_at: Optional[float] = None
        self.got_audio = False

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="muthis-v6-player", daemon=True)
            self._thread.start()

    def feed(self, pcm: bytes) -> None:
        if pcm:
            self.got_audio = True
            self._queue.put(pcm)

    def played_seconds(self) -> float:
        if self._first is None:
            return 0.0
        return max(0.0, min((self._stopped_at or time.monotonic()) - self._first, self._written_s))

    def _run(self) -> None:
        try:
            with self._open(self._rate) as stream:
                if self._play(stream):
                    stream.stop()                # waits until the last sample was heard
                else:
                    stream.abort()               # drops what the device still holds
                self._silent.set()
        except BaseException as error:  # noqa: BLE001 - finish() raises it
            self._error = error
            logger.warning("[player] failed (%s)", type(error).__name__)
        finally:
            self._silent.set()

    def _play(self, stream: Any) -> bool:
        """False when it was cut."""
        size, latency = int(self._rate * BLOCK_S) * 2, float(getattr(stream, "latency", 0.0) or 0.0)
        while True:
            piece = self._queue.get()
            if piece is _END or self._cut.is_set():
                return not self._cut.is_set()
            now = time.monotonic()
            if self._first is None:
                self._first = now + latency
            else:
                # The device ran dry: that silence is not speech.
                self._first += max(0.0, now + latency - (self._first + self._written_s) - 0.02)
            for start in range(0, len(piece), size):
                if self._cut.is_set():
                    return False
                block = piece[start:start + size]
                stream.write(block)
                self._written_s += len(block) / (2 * self._rate)

    async def finish(self) -> None:
        """The end was fed: wait until everything was heard."""
        self._queue.put(_END)
        if self._thread is not None:
            await asyncio.to_thread(self._thread.join)
        if self._error is not None:
            raise self._error

    def hush(self) -> None:
        """Silence now, in one step. The thread of the player does the rest."""
        self._stopped_at = self._stopped_at or time.monotonic()
        self._cut.set()
        self._queue.put(_END)

    async def abort(self) -> None:
        """Silence now. Returns when the device was stopped; its closing goes on in the background."""
        self.hush()
        if self._thread is not None and not self._silent.is_set():
            await asyncio.to_thread(self._silent.wait, 2.0)


__all__ = ["Player", "open_stream", "preferred_name"]
