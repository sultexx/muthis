"""The microphone: opened once, started for a press, stopped at the release.

Opening it takes 200 ms on this laptop, and the first word was lost in them; starting an open one takes a few. While it waits no
sound reaches us. It has a thread of its own: Windows hands every key of the PC to our keyboard hook and
waits for it, so the hook only leaves a note here. Each press has its own recording: a new one can never take the sound of the last one.

`stop` means what it means in `muthis.mic.Mic`: None when the microphone did not open, an empty recording for a tap.
"""

from __future__ import annotations

import asyncio
import logging
import queue
import threading
from typing import Any, Callable, Optional

from ..mic import BYTES_PER_SECOND, CHANNELS, SAMPLE_RATE, Mic
from .player import preferred_name

logger = logging.getLogger("muthis.v6.microphone")

MIN_S = 0.35                             # shorter is a tap
SILENT_S = 0.3                           # a microphone that gives no block for so long after its start is opened again

OnBlock = Callable[[bytes], None]


def open_default(on_block: Callable[..., None]) -> Any:
    """The microphone that Windows prefers now. The audio library reads the devices only once, so when he has plugged in a headset since then,
    the first MME device is used: it follows the choice of Windows."""
    import sounddevice as sd
    common: dict[str, Any] = {"samplerate": SAMPLE_RATE, "channels": CHANNELS, "dtype": "int16", "latency": "low", "callback": on_block}
    try:
        api = next(a for a in sd.query_hostapis() if "WASAPI" in a["name"])
        device, now = api["default_input_device"], preferred_name("In")
        if device >= 0 and now and sd.query_devices(device)["name"].startswith(now):
            return sd.RawInputStream(device=device, extra_settings=sd.WasapiSettings(auto_convert=True), **common)
    except Exception as error:  # noqa: BLE001 - this device does not take the format there
        logger.info("[mic] WASAPI is not used (%s)", type(error).__name__)
    mapper = next((d for a in sd.query_hostapis() if a["name"] == "MME" for d in a["devices"] if sd.query_devices(d)["max_input_channels"] > 0), None)
    return sd.RawInputStream(device=mapper, **common)


class _Hold:
    """The recording of one press. `listener` gets every block at once."""

    def __init__(self, listener: Optional[OnBlock]) -> None:
        self.blocks: list[bytes] = []
        self.stream: Any = None
        self.heard = threading.Event()
        self._listener = listener

    def take(self, data: Any, *_: Any) -> None:
        block = bytes(data)                          # PortAudio uses the same memory again
        self.blocks.append(block)
        self.heard.set()
        if self._listener is not None:
            self._listener(block)


class Microphone:
    """`stand_in`: a recorded clip or a test, made anew for every press."""

    def __init__(self, stand_in: Optional[Callable[[Callable[..., None]], Any]] = None, *, open_stream: Callable[[Callable[..., None]], Any] = open_default,
                 name: Callable[[], str] = lambda: preferred_name("In")) -> None:
        self._stand_in, self._open, self._name = stand_in, open_stream, name
        self._hold: Optional[_Hold] = None
        self._kept: Any = None                       # the open stream
        self._kept_name = ""
        self._sink: Optional[_Hold] = None           # who gets the blocks of the kept stream
        self._work: queue.SimpleQueue = queue.SimpleQueue()
        threading.Thread(target=self._run, name="muthis-mic", daemon=True).start()

    @property
    def is_recording(self) -> bool:
        return self._hold is not None

    def warm(self) -> None:
        """Open it before the first press."""
        if self._stand_in is None:
            self._work.put(self._ready)

    def start(self, listener: Optional[OnBlock] = None) -> None:
        """On the thread of the keyboard: costs nothing."""
        self.reset()
        hold = self._hold = _Hold(listener)
        self._work.put(lambda: self._begin(hold))

    async def stop(self) -> Optional[bytes]:
        """The whole recording as WAV. It waits for a microphone that is still opening."""
        hold, self._hold = self._hold, None
        if hold is None:
            return None
        loop = asyncio.get_running_loop()
        done: asyncio.Future = loop.create_future()

        def answer(wav: Optional[bytes]) -> None:
            if not done.done():
                done.set_result(wav)
        self._work.put(lambda: loop.call_soon_threadsafe(answer, self._end(hold)))
        return await done

    def reset(self) -> None:
        """Stop what still records; nobody wants its sound."""
        hold, self._hold = self._hold, None
        if hold is not None:
            self._work.put(lambda: self._end(hold))

    def close(self) -> None:
        self.reset()
        self._work.put(self._drop)

    # ── its own thread ──

    def _run(self) -> None:
        while True:
            try:
                self._work.get()()
            except Exception as error:  # noqa: BLE001 - the next press must still find this thread
                logger.warning("[mic] %s", type(error).__name__)

    def _ready(self) -> Any:
        """The open stream of the microphone that Windows prefers now."""
        name = self._name()
        if self._kept is not None and name != self._kept_name:
            logger.info("[mic] he uses another microphone now")
            self._drop()
        if self._kept is None:
            self._kept, self._kept_name = self._open(self._to_sink), name
        return self._kept

    def _to_sink(self, data: Any, *_: Any) -> None:
        sink = self._sink
        if sink is not None:
            sink.take(data)

    def _drop(self) -> None:
        kept, self._kept = self._kept, None
        if kept is not None:
            try:
                kept.close()
            except Exception as error:  # noqa: BLE001 - it was pulled out
                logger.info("[mic] it did not close (%s)", type(error).__name__)

    def _begin(self, hold: _Hold) -> None:
        if self._stand_in is not None:
            hold.stream = self._stand_in(hold.take)
            hold.stream.start()
            return
        for again in (False, True):                  # a stream that was open during the sleep of the laptop may be dead
            try:
                stream = self._ready()
                self._sink = hold
                stream.start()
                hold.stream = stream
                if again or hold.heard.wait(SILENT_S):
                    return
                logger.warning("[mic] it is silent, opening it again")
            except Exception as error:  # noqa: BLE001 - no device, or another program has it
                logger.error("[mic] it did not start (%s)", type(error).__name__)
            self._drop()
            hold.stream = None

    def _end(self, hold: _Hold) -> Optional[bytes]:
        if hold.stream is None:
            return None
        try:
            hold.stream.stop()                       # returns when the last block has come
            if hold.stream is not self._kept:
                hold.stream.close()
        except Exception as error:  # noqa: BLE001 - pulled out while he talked: what came before is kept
            logger.error("[mic] it did not stop (%s)", type(error).__name__)
            self._drop()
            if not hold.blocks:
                return None
        self._sink = None
        sound = b"".join(hold.blocks)
        return Mic._to_wav(sound if len(sound) >= MIN_S * BYTES_PER_SECOND else b"")


__all__ = ["Microphone", "open_default"]
