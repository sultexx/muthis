"""The Arabic voice of Windows: the reserve for the time when the real voice refuses. It costs nothing and needs no network.

It has the four verbs of `TimedSession`, so captions, marks and F9 work the same way. Measured on 30 December 2026:
2.5 s for the first sentence of a process (`warm` takes that), then about 40 ms for each.
"""

from __future__ import annotations

import array
import asyncio
import io
import logging
import wave
from typing import Any, Callable, Optional

from ..tts_diacritics import apply_diacritics
from .player import Player

logger = logging.getLogger("muthis.v6.windows_voice")

RATE = 16000
QUIET = 300                    # a sample below this is silence
TAIL_S = 0.18                  # the voice leaves 0.7 s of silence after every sentence; this much stays

Synthesise = Callable[[str, float], Any]
_made: Optional[Any] = None


async def synthesise(text: str, pace: float) -> bytes:
    """Mono 16-bit sound at `RATE`. Raises when Windows has no Arabic voice."""
    global _made
    _made = _made or await asyncio.to_thread(_make)                # half a second and more, the first time
    from winrt.windows.storage.streams import DataReader
    _made.options.speaking_rate = pace
    stream = await _made.synthesize_text_to_stream_async(text)
    reader = DataReader(stream.get_input_stream_at(0))
    await reader.load_async(stream.size)
    data = bytearray(stream.size)
    reader.read_bytes(data)
    with wave.open(io.BytesIO(bytes(data))) as sound:
        if (sound.getframerate(), sound.getnchannels(), sound.getsampwidth()) != (RATE, 1, 2):
            raise RuntimeError("another sound format")
        return sound.readframes(sound.getnframes())


def _make() -> Any:
    from winrt.windows.media.speechsynthesis import SpeechSynthesizer
    from winrt.windows.storage.streams import DataReader  # noqa: F401 - loaded here, not on the loop
    made = SpeechSynthesizer()
    made.voice = next((v for v in SpeechSynthesizer.all_voices if v.language.startswith("ar")), None) or _no_voice()
    return made


def _no_voice() -> Any:
    raise RuntimeError("no Arabic voice in Windows")


async def warm() -> bool:
    try:
        await synthesise("أهلا", 1.0)
        return True
    except Exception as error:  # noqa: BLE001 - then the answers are captions
        logger.warning("[windows voice] not ready (%s)", type(error).__name__)
        return False


def without_tail(pcm: bytes) -> bytes:
    """The sound without the long silence at its end."""
    samples = array.array("h", pcm)
    end = len(samples)
    while end and abs(samples[end - 1]) < QUIET:
        end -= 1
    return pcm[:2 * min(len(samples), end + int(TAIL_S * RATE))]


class WindowsSession:
    def __init__(self, *, on_times: Callable[[list[str], list[int], list[int]], None], pace: float = 1.0,
                 player_factory: Callable[[], Any] = lambda: Player(RATE), say: Synthesise = synthesise) -> None:
        self._on_times, self._pace, self._make_player, self._say = on_times, pace, player_factory, say
        self._player: Any = None
        self._bytes, self._dead = 0, False
        self.error: Optional[BaseException] = None

    async def open(self) -> None:
        self._player = self._make_player()
        self._player.start()

    async def feed(self, text: str, *, flush: bool = False) -> None:
        """One sentence. Its letters share its time evenly: the start of a sentence is exact, a word inside it is not."""
        spoken = apply_diacritics(text)
        pcm = without_tail(await self._say(spoken, self._pace))
        if self._dead:
            return
        start, size = self._bytes * 1000 // (2 * RATE), len(pcm) * 1000 // (2 * RATE)
        letters = max(1, len(spoken))
        self._on_times(list(spoken), [start + size * i // letters for i in range(len(spoken))],
                       [max(1, size // letters)] * len(spoken))
        self._bytes += len(pcm)
        self._player.feed(pcm)

    def played_seconds(self) -> float:
        return self._player.played_seconds() if self._player is not None else 0.0

    async def close(self) -> None:
        await self._player.finish()

    def hush(self) -> None:
        self._dead = True
        if self._player is not None:
            self._player.hush()

    async def abort(self) -> None:
        self._dead = True
        if self._player is not None:
            await self._player.abort()


__all__ = ["RATE", "WindowsSession", "synthesise", "warm", "without_tail"]
