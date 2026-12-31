"""Hearing while ElevenLabs has no credit: the sound goes to OpenAI while he talks, over one connection that stays open between questions.
At the release only the end of it is still on its way.

The upload of the whole recording is the way back. It starts at once when the connection is gone, and beside the connection when that one
takes too long: the first words win, so words are never lost.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from typing import Any, Awaitable, Callable, Optional

from .hearing import KEY_TERMS, LANGUAGE, RATE, OpenAIEars, Refused

logger = logging.getLogger("muthis.v6.live_hearing")

URL = "wss://api.openai.com/v1/realtime?intent=transcription"
SENT_RATE = 24000                        # the only rate it takes
USD_PER_MINUTE = {"gpt-transcribe": 0.0045, "gpt-live-transcribe": 0.017}     # read on 31 December 2026: developers.openai.com/api/docs/models
MODEL, DELAY = "gpt-transcribe", ""      # the delay is a setting of gpt-live-transcribe only
OPEN_LIMIT_S = 12.0                      # it opens between two questions; 1.1 to 9.1 s were seen on one evening
GONE_S = 0.2                             # for a connection that is not there at the release
PATIENCE_S = 1.2                         # for the words, before the upload starts beside it
ALIVE_S = 0.8                            # for the answer to a ping at key-down
OLD_S = 25 * 60.0                        # a session has an end; ours is changed between two questions
REFUSED_S = 300.0                        # a key or an account that was refused is not asked at every press
BLOCK_BYTES = RATE * 2 // 20             # 50 ms

Connect = Callable[[str, dict], Awaitable[Any]]


async def _connect(url: str, headers: dict) -> Any:
    import websockets
    from .net import SOON, tls
    return await websockets.connect(url, additional_headers=headers, open_timeout=OPEN_LIMIT_S, max_size=None, ssl=tls(), **SOON)


def session(model: str, delay: str) -> dict:
    how: dict[str, Any] = {"model": model, "languages": [LANGUAGE], "keywords": list(KEY_TERMS)}
    if delay:
        how["delay"] = delay
    return {"type": "session.update", "session": {"type": "transcription", "audio": {"input": {
        "format": {"type": "audio/pcm", "rate": SENT_RATE}, "transcription": how, "turn_detection": None}}}}


class Upsampler:
    """16 to 24 kHz, block by block: two samples in, three out, through a windowed sinc of 16 taps."""
    TAPS = 16

    def __init__(self) -> None:
        import numpy as np
        self._np, middle = np, self.TAPS // 2 - 1
        at = np.arange(self.TAPS) - middle

        def kernel(part: float) -> Any:
            shape = np.sinc(at - part) * np.cos(np.pi * (at - part) / (self.TAPS + 1)) ** 2
            return (shape / shape.sum()).astype(np.float32)
        self._kernels = [kernel(0.0), kernel(2 / 3), kernel(1 / 3)]
        self._kept = np.zeros(middle, np.float32)

    def push(self, pcm: bytes, *, last: bool = False) -> bytes:
        np = self._np
        self._kept = np.concatenate([self._kept, np.frombuffer(pcm, "<i2").astype(np.float32), np.zeros(self.TAPS if last else 0, np.float32)])
        pairs = (len(self._kept) - self.TAPS + 1) // 2
        if pairs <= 0:
            return b""
        windows = np.lib.stride_tricks.sliding_window_view(self._kept, self.TAPS)[:pairs * 2]
        out = np.stack([windows[0::2] @ self._kernels[0], windows[0::2] @ self._kernels[1], windows[1::2] @ self._kernels[2]], axis=1).ravel()
        self._kept = self._kept[pairs * 2:].copy()
        return np.clip(np.rint(out), -32768, 32767).astype("<i2").tobytes()


class Line:
    """The one connection. `hold` gives a transcriber for one press of the key."""

    def __init__(self, key: str, *, model: str = MODEL, delay: str = DELAY, connect: Connect = _connect,
                 reserve: Optional[Callable[[bytes], Awaitable[str]]] = None, clock: Callable[[], float] = time.monotonic) -> None:
        self._key, self.model, self.delay, self._connect, self.reserve, self._clock = key, model, delay, connect, reserve, clock
        self._socket: Any = None
        self._opening: Optional[asyncio.Task] = None
        self._reader: Optional[asyncio.Task] = None
        self._shutting: Optional[asyncio.Task] = None
        self._since, self._refused_at = 0.0, -1e9
        self._asked: list[Hold] = []                # holds that wait for the name of their sound
        self._named: dict[str, Hold] = {}

    def hold(self, loop: asyncio.AbstractEventLoop) -> "Hold":
        return Hold(self, loop)

    @property
    def open(self) -> bool:
        return self._socket is not None

    def soon(self) -> None:
        """Open it in the background."""
        self._warming = asyncio.ensure_future(self.warm())

    async def warm(self) -> None:
        try:
            await self.socket()
        except Exception as error:  # noqa: BLE001 - the next press tries again, and the upload hears him anyway
            logger.info("[hearing] the live connection is not open (%s)", type(error).__name__)

    async def socket(self) -> Any:
        if self._socket is not None and self._clock() - self._since > OLD_S and not self._asked and not self._named:
            self._drop("old")
        if self._socket is not None:
            return self._socket
        if self._clock() - self._refused_at < REFUSED_S:
            raise Refused("refused a moment ago")
        if self._opening is None or self._opening.done():
            self._opening = asyncio.ensure_future(self._open())
        return await asyncio.shield(self._opening)

    async def _open(self) -> Any:
        began, socket = self._clock(), None
        try:
            async with asyncio.timeout(OPEN_LIMIT_S):
                socket = await self._connect(URL, {"Authorization": f"Bearer {self._key}"})
                await socket.send(json.dumps(session(self.model, self.delay)))
                while (event := json.loads(await socket.recv())).get("type") != "session.updated":
                    if event.get("type") == "error":
                        raise Refused(str((event.get("error") or {}).get("code") or "error"))
        except BaseException as error:
            if isinstance(error, Refused) or getattr(getattr(error, "response", None), "status_code", 0) in (401, 403, 429):
                self._refused_at = self._clock()
            if socket is not None:
                asyncio.ensure_future(_shut(socket))
            raise
        self._socket, self._since = socket, self._clock()
        self._reader = asyncio.ensure_future(self._read(socket))
        logger.info("[hearing] %s is ready after %d ms", self.model, (self._since - began) * 1000)
        return socket

    async def alive(self) -> None:
        """At key-down: a connection that died in the sleep of the laptop still takes sound, and never answers."""
        socket = self._socket
        if socket is None:
            return
        try:
            await asyncio.wait_for(await socket.ping(), ALIVE_S)
        except Exception:  # noqa: BLE001 - closed, or silent
            if socket is self._socket:
                self._drop("silent")

    async def _read(self, socket: Any) -> None:
        try:
            while True:
                self._event(json.loads(await socket.recv()))
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - closed by the other side
            if socket is self._socket:
                self._drop(type(error).__name__)

    def _event(self, event: dict) -> None:
        kind, name = str(event.get("type", "")), str(event.get("item_id", ""))
        if kind == "input_audio_buffer.committed" and self._asked:
            self._named[name] = self._asked.pop(0)
        elif kind.endswith("input_audio_transcription.delta") and name in self._named:
            self._named[name].partial += str(event.get("delta", ""))
        elif kind.endswith("input_audio_transcription.completed") and name in self._named:
            self._named.pop(name).words(str(event.get("transcript") or ""))
        elif kind.endswith("input_audio_transcription.failed") and name in self._named:
            self._named.pop(name).lost("failed")
        elif kind == "error":
            code = str((event.get("error") or {}).get("code") or "error")
            logger.warning("[hearing] the live connection says %s", code)
            if self._asked:
                self._asked.pop(0).lost(code)

    def _drop(self, why: str) -> None:
        socket, self._socket = self._socket, None
        waiting, self._asked, self._named = [*self._asked, *self._named.values()], [], {}
        for hold in waiting:
            hold.lost(why)
        if self._reader is not None and self._reader is not asyncio.current_task():
            self._reader.cancel()
        if socket is not None:
            logger.info("[hearing] the live connection is closed (%s)", why)
            self._shutting = asyncio.ensure_future(_shut(socket))

    def forget(self, hold: "Hold") -> None:
        """A cut question: its answer may still come, and belongs to nobody."""
        hold.lost("cut")

    async def aclose(self) -> None:
        if self._opening is not None and not self._opening.done():
            self._opening.cancel()
            await asyncio.gather(self._opening, return_exceptions=True)
        self._drop("closed")
        if self._shutting is not None:
            await self._shutting


async def _shut(socket: Any) -> None:
    try:
        await asyncio.wait_for(socket.close(), 2)
    except Exception:  # noqa: BLE001 - it is gone either way
        pass


class Hold:
    """One press of the key, with the face of `hearing.Transcriber`. `push` may be called from the audio thread."""

    def __init__(self, line: Line, loop: asyncio.AbstractEventLoop) -> None:
        self._line, self._loop = line, loop
        self.model, self.way, self.partial, self.cost_usd = line.model, "live", "", 0.0
        self._queue: asyncio.Queue[Optional[bytes]] = asyncio.Queue()
        self._bytes = 0
        self._task: Optional[asyncio.Task] = None
        self._answer: asyncio.Future[str] = loop.create_future()
        self._answer.add_done_callback(lambda f: f.cancelled() or f.exception())       # it may come when nobody waits any more

    @property
    def waiting(self) -> int:
        return self._queue.qsize()

    def push(self, pcm: bytes) -> None:
        self._loop.call_soon_threadsafe(self._queue.put_nowait, bytes(pcm))

    def start(self) -> None:
        self._task = asyncio.ensure_future(self._run())

    def words(self, text: str) -> None:
        if not self._answer.done():
            self._answer.set_result(text.strip())

    def lost(self, why: str) -> None:
        if not self._answer.done():
            self._answer.set_exception(Refused(why))

    async def _run(self) -> str:
        await self._line.alive()
        socket = await self._line.socket()
        await socket.send('{"type":"input_audio_buffer.clear"}')           # what a cut question left there
        up, pending, ended = Upsampler(), b"", False
        while not ended:
            block = await self._queue.get()
            ended = block is None
            pending += block or b""
            if ended or len(pending) >= BLOCK_BYTES:
                self._bytes += len(pending)
                sound, pending = up.push(pending, last=ended), b""
                if sound:
                    await socket.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(sound).decode()}))
        self.cost_usd += self._bytes / (RATE * 2) / 60 * USD_PER_MINUTE.get(self._line.model, 0.0)
        if socket is not self._line._socket:
            raise Refused("closed")
        self._line._asked.append(self)
        await socket.send('{"type":"input_audio_buffer.commit"}')
        return await self._answer

    async def finish(self, wav: Optional[bytes] = None) -> str:
        """The key was released."""
        self._queue.put_nowait(None)
        if self._task is None:
            self.start()
        began, live, reserve = time.monotonic(), self._task, self._line.reserve
        await asyncio.wait({live}, timeout=PATIENCE_S if self._line.open else GONE_S)
        if live.done() and not live.cancelled() and live.exception() is None and (live.result() or not wav):
            return self._said(live.result(), began)
        if reserve is None or not wav:
            return self._said(await live, began)
        if live.done() and not live.cancelled() and live.exception() is not None:
            logger.warning("[hearing] live transcription lost (%s)", live.exception())
        # an empty answer, a dead connection or a slow one: the whole recording goes too, and the first words win
        self.cost_usd += reserve.price(wav) if hasattr(reserve, "price") else 0.0
        upload, problem = asyncio.ensure_future(reserve(wav)), None
        running = {upload} if live.done() else {upload, live}
        try:
            while running:
                done, running = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    if task.exception() is not None:
                        problem = task.exception() if task is upload else problem or task.exception()
                    elif (task.result() or "").strip():
                        self.model, self.way = (self._line.model, "live") if task is live else (OpenAIEars.MODEL, "upload")
                        return self._said(task.result().strip(), began)
            if problem is not None and not (live.done() and live.exception() is None):
                raise problem
            return ""
        finally:
            upload.cancel()

    def _said(self, words: str, began: float) -> str:
        logger.info("[hearing] %s (%s), %d characters, %d ms after release", self.model, self.way, len(words), (time.monotonic() - began) * 1000)
        return words

    async def abort(self) -> None:
        self._line.forget(self)
        if self._task is not None and not self._task.done():
            self._task.cancel()
        if self._task is not None:
            await asyncio.gather(self._task, return_exceptions=True)


__all__ = ["DELAY", "Hold", "Line", "MODEL", "USD_PER_MINUTE", "Upsampler", "session"]
