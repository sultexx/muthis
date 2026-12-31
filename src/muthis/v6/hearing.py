"""Live transcription: the microphone is streamed to ElevenLabs while F9 is held. When ElevenLabs has no credit, refuses or
stays silent, the whole recording goes to `gpt-transcribe` of OpenAI after the release."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import time
import wave
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import urlencode

from .vendors.base import NO_MONEY

logger = logging.getLogger("muthis.v6.hearing")

URL = "wss://api.elevenlabs.io/v1/speech-to-text/realtime"
MODELS = ("scribe_v3_live", "scribe_v2_realtime")
LANGUAGE = "ar"
RATE = 16000
CHUNK_BYTES = RATE * 2 // 10           # 100 ms
COMMIT_LIMIT_S = 2.0                 # 0.43 s measured
# English words he says inside Arabic. At most 50, each under 20 characters.
KEY_TERMS = ("Python", "JavaScript", "VS Code", "GitHub", "Docker", "Arduino", "ESP32", "Raspberry Pi", "PlatformIO",
             "print", "import", "function", "class", "loop", "error", "bug", "commit", "branch", "terminal", "Chrome",
             "Edge", "Windows", "Bluetooth", "WiFi", "API", "JSON", "HTML", "CSS", "SQL", "Excel", "PowerPoint",
             "Settings", "Downloads", "LED", "GPIO", "PWM", "sensor", "motor", "resistor", "volt")

Connect = Callable[[str, dict], Any]


def address(model: str) -> str:
    query = [("model_id", model), ("language_code", LANGUAGE), ("audio_format", f"pcm_{RATE}"),
             ("commit_strategy", "manual")] + [("keyterms", term) for term in KEY_TERMS]
    return f"{URL}?{urlencode(query)}"


def _connect(url: str, headers: dict) -> Any:
    import websockets
    from .net import SOON, tls
    return websockets.connect(url, additional_headers=headers, open_timeout=5, max_size=None, ssl=tls(), **SOON)


class Refused(RuntimeError):
    """The provider answered with an error message."""


class NoCredit(Refused):
    """The account of `who` is empty, so its other models need not be asked."""

    def __init__(self, reason: str = "", who: str = "ElevenLabs") -> None:
        super().__init__(reason)
        self.who = who


class OpenAIEars:
    """The reserve: one request with the whole recording. Arabic and the key terms go along as hints."""
    MODEL = "gpt-transcribe"
    USD_PER_MINUTE = 0.0045            # read on 30 December 2026: developers.openai.com/api/docs/models/gpt-transcribe
    LIMIT_S = 6.0

    def __init__(self, key: str, *, client: Any = None) -> None:
        self._key, self._client = key, client

    def price(self, wav: bytes) -> float:
        with wave.open(io.BytesIO(wav)) as sound:
            return sound.getnframes() / sound.getframerate() / 60 * self.USD_PER_MINUTE

    def _service(self) -> Any:
        if self._client is None:
            import openai
            self._client = openai.AsyncOpenAI(api_key=self._key, max_retries=1, timeout=self.LIMIT_S)
        return self._client

    async def warm(self) -> None:
        """Open the connection while he is still talking. Median of 38 clips on 30 December 2026: 0.95 s with it, 0.98 without."""
        try:
            await self._service().models.retrieve(self.MODEL)        # costs nothing
        except Exception as error:  # noqa: BLE001 - the real request will say what is wrong
            logger.info("[hearing] the reserve is not warm (%s)", type(error).__name__)

    async def __call__(self, wav: bytes) -> str:
        try:
            answer = await self._service().audio.transcriptions.create(
                file=("speech.wav", wav, "audio/wav"), model=self.MODEL, languages=[LANGUAGE], keywords=list(KEY_TERMS))
        except Exception as error:  # noqa: BLE001
            if getattr(error, "code", None) in NO_MONEY:
                raise NoCredit(error.code, "OpenAI") from None
            raise
        return answer.text or ""


class Transcriber:
    """One hold. `push` may be called from the audio thread; everything else runs on the loop."""

    def __init__(self, loop: asyncio.AbstractEventLoop, api_key: str, *, connect: Connect = _connect,
                 reserve: Optional[Callable[[bytes], Awaitable[str]]] = None, models: tuple[str, ...] = MODELS,
                 on_refused: Callable[[str], None] = lambda reason: None) -> None:
        self._loop, self._key, self._connect, self._reserve, self._models = loop, api_key, connect, reserve, models
        self._on_refused = on_refused
        self.cost_usd = 0.0             # of the reserve; ElevenLabs is paid in credits
        self._queue: asyncio.Queue[Optional[bytes]] = asyncio.Queue()
        self._audio = bytearray()       # kept so that a broken stream never loses what he said
        self._task: Optional[asyncio.Task] = None
        self._warming: Optional[asyncio.Task] = None
        self.model = ""
        self.partial = ""

    @property
    def waiting(self) -> int:
        return self._queue.qsize()

    def push(self, pcm: bytes) -> None:
        self._loop.call_soon_threadsafe(self._take, bytes(pcm))

    def _take(self, pcm: bytes) -> None:
        self._audio += pcm
        self._queue.put_nowait(pcm)

    def start(self) -> None:
        self._task = asyncio.ensure_future(self._run())

    async def _run(self) -> str:
        sent = 0
        for model in self._models:
            try:
                async with self._connect(address(model), {"xi-api-key": self._key}) as socket:
                    self.model = model
                    return await self._stream(socket)
            except Exception as error:  # noqa: BLE001 - next model, then the whole recording
                logger.warning("[hearing] %s failed (%s)", model, type(error).__name__)
                if not self._ended and hasattr(self._reserve, "warm"):
                    self._warming = self._warming or asyncio.ensure_future(self._reserve.warm())
                if isinstance(error, NoCredit):
                    raise
                if self._ended and self._reserve is not None:
                    break                       # he is waiting now, and the reserve is quicker than a second try
                sent = len(self._audio)
                self._replay()
        raise Refused(f"no live model, {sent} bytes kept")

    def _replay(self) -> None:
        """Queue everything again for the next connection, keeping an end that already came."""
        ended = False
        while not self._queue.empty():
            ended = self._queue.get_nowait() is None or ended
        ended = ended or self._ended
        self._queue.put_nowait(bytes(self._audio))
        if ended:
            self._queue.put_nowait(None)

    _ended = False

    async def _stream(self, socket) -> str:
        done: asyncio.Future[str] = self._loop.create_future()

        async def receive() -> None:
            try:
                while True:
                    data = json.loads(await socket.recv())
                    kind = data.get("message_type", "")
                    if kind == "partial_transcript":
                        self.partial = data.get("text") or ""
                    elif kind.startswith("committed_transcript"):
                        if not done.done():
                            done.set_result(data.get("text") or "")
                        return
                    elif "error" in data or "error" in kind or kind in ("quota_exceeded", "rate_limited"):
                        raise NoCredit(kind) if kind == "quota_exceeded" else Refused(kind or "error")
            except Exception as error:  # noqa: BLE001
                if not done.done():
                    done.set_exception(error if isinstance(error, Refused) else Refused(type(error).__name__))

        reader = asyncio.ensure_future(receive())
        try:
            pending, sent = b"", 0
            while True:
                block = await self._next(done)
                pending += block or b""
                while len(pending) >= CHUNK_BYTES and block is not None:
                    await self._send(socket, pending[:CHUNK_BYTES], commit=False)
                    sent, pending = sent + CHUNK_BYTES, pending[CHUNK_BYTES:]
                if block is None:
                    # The commit needs audio in it; a short silence carries it when nothing is left.
                    await self._send(socket, pending or b"\0" * 640, commit=True)
                    return (await asyncio.wait_for(done, COMMIT_LIMIT_S)).strip()
        finally:
            reader.cancel()
            if done.done() and not done.cancelled():
                done.exception()

    async def _next(self, done: asyncio.Future) -> Optional[bytes]:
        """The next block, or the provider's error as soon as it arrives."""
        get = asyncio.ensure_future(self._queue.get())
        await asyncio.wait({get, done}, return_when=asyncio.FIRST_COMPLETED)
        if done.done() and done.exception():
            if get.done() and get.result() is None:
                self._ended = True
            get.cancel()
            raise done.exception()
        return await get

    async def _send(self, socket, pcm: bytes, *, commit: bool) -> None:
        await socket.send(json.dumps({"message_type": "input_audio_chunk", "sample_rate": RATE, "commit": commit,
                                      "audio_base_64": base64.b64encode(pcm).decode()}))

    async def finish(self, wav: Optional[bytes] = None) -> str:
        """The key was released: commit, and return the words. The whole recording is the way back."""
        self._ended = True
        self._queue.put_nowait(None)
        if self._task is None:
            self.start()
        started = time.monotonic()
        try:
            words = await self._task
            logger.info("[hearing] %s, %d characters, %d ms after release", self.model, len(words),
                        (time.monotonic() - started) * 1000)
            return words
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001
            logger.warning("[hearing] live transcription lost (%s)", type(error).__name__)
            self._on_refused("no_credit" if isinstance(error, NoCredit) else "refused")
            if self._reserve is None:
                raise
        if not wav:
            return ""
        self.model = OpenAIEars.MODEL
        self.cost_usd += self._reserve.price(wav) if hasattr(self._reserve, "price") else 0.0
        words = (await self._reserve(wav) or "").strip()
        logger.info("[hearing] %s, %d characters, %d ms after release", self.model, len(words),
                    (time.monotonic() - started) * 1000)
        return words

    async def abort(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)


__all__ = ["KEY_TERMS", "MODELS", "NoCredit", "OpenAIEars", "Refused", "Transcriber", "address"]
