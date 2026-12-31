"""One turn's voice: one ElevenLabs generation, with the time of every sentence inside the audio.

When the provider refuses before the first sound, a reserve says the same sentences from the start.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

from ..tts_diacritics import apply_diacritics
from ..tts_session import SpeechSession
from .numbers import speak_numbers
from .player import Player

logger = logging.getLogger("muthis.v6.voice")

RATE = 22050
BYTES_PER_S = 2 * RATE
CHARS_PER_S = 10.87             # measured in October; used only until the provider sends real times
POLL_S = 0.02
OPEN_LIMIT_S = 4.0
SOUND_LIMIT_S = 4.0            # from the first words sent to the first sound
FEED_LIMIT_S = 4.0             # for one sentence to be taken; a voice that hangs must not keep all the others waiting


@dataclass
class Sentence:
    id: int
    text: str                    # what the captions and the memory keep
    letters: tuple[int, int]     # its place in the spoken copy, counted without spaces
    start_ms: Optional[int] = None
    end_ms: Optional[int] = None
    announced: bool = False
    kept: bool = True            # False for a fixed line, which never reaches the memory
    flush: bool = False


class TimedSession(SpeechSession):
    """The reused session, asked for character times (`sync_alignment`), with v6's own player."""

    def __init__(self, *, on_times: Callable[[list[str], list[int], list[int]], None], **kwargs: Any) -> None:
        kwargs.setdefault("player_factory", lambda: Player(RATE))
        super().__init__(**kwargs)
        self._uri += "&sync_alignment=true"
        self._on_times = on_times
        self._bytes = 0

    async def _read_audio(self) -> None:
        while True:
            try:
                data = json.loads(await self._ws.recv())
            except (ValueError, TypeError):
                continue
            except Exception:  # noqa: BLE001 - closed; close() judges the outcome
                return
            if data.get("error"):
                self._error = RuntimeError(f"ElevenLabs error: {data['error']}")
                return
            pcm = base64.b64decode(data.get("audio") or "")
            times = data.get("alignment") or {}
            starts = times.get("charStartTimesMs") or []
            if starts:
                # Documented as relative to the chunk, observed as counted from the start of the generation.
                before = self._bytes * 1000 // BYTES_PER_S
                base = before if starts[0] < before - 80 else 0
                self._on_times(times["chars"], [s + base for s in starts], times["charDurationsMs"])
            if pcm:
                self._bytes += len(pcm)
                self._player.feed(pcm)
            if data.get("isFinal"):
                return

    def hush(self) -> None:
        if self._player is not None:
            self._player.hush()

    async def abort(self) -> None:
        """The sound stops first. Saying goodbye to the provider takes up to two seconds and comes after it."""
        if self._player is not None:
            await self._player.abort()
        await super().abort()

    @property
    def error(self) -> Optional[BaseException]:
        """What the provider refused with, as soon as it says so."""
        return self._error


SessionFactory = Callable[[Callable[[list[str], list[int], list[int]], None]], Any]


class Voice:
    """open -> speak()* -> finish, or abort at any moment. An aborted voice ignores everything after."""

    def __init__(self, make_session: SessionFactory, *, reserve: Optional[SessionFactory] = None,
                 on_say: Callable[[Sentence, int, int], None] = lambda *a: None,
                 on_problem: Callable[[str], None] = lambda reason: None,
                 on_refused: Callable[[str], None] = lambda reason: None) -> None:
        self._reserve, self._on_refused = reserve, on_refused
        self._session = self._made(make_session)
        self._on_say, self._on_problem = on_say, on_problem
        self._one = asyncio.Lock()   # one sentence, or one change of the session, at a time
        self._fed = 0                # sentences given to this session
        self._opening: Optional[asyncio.Task] = None
        self.sentences: list[Sentence] = []
        self._letters = 0            # letters sent
        self._timed = 0              # letters whose time is known
        self._starts: list[int] = []
        self._ends: list[int] = []
        self.dead = False
        self.complete = False        # no more sentences will come
        self.failed = ""
        self.first_audio_at: Optional[float] = None
        self._fed_at: Optional[float] = None
        self._watch: Optional[asyncio.Task] = None
        self.characters = 0          # for the bill

    def _made(self, make: SessionFactory) -> Any:
        """A session whose times count only as long as it is the one that speaks."""
        def times(*args: Any) -> None:
            if self._session is session:
                self._times(*args)
        session = make(times)
        return session

    def open(self) -> None:
        """Connect while the user is still talking."""
        self._opening = asyncio.ensure_future(self._open())

    async def _open(self) -> bool:
        try:
            await asyncio.wait_for(self._session.open(), OPEN_LIMIT_S)
        except Exception as error:  # noqa: BLE001
            logger.warning("[voice] could not open (%s)", type(error).__name__)
            if not await self._rescue(self._session, type(error).__name__):
                return False
        if self.dead:                 # cancelled while it was connecting
            await self._session.abort()
            return False
        self._watch = asyncio.ensure_future(self._announce())
        return True

    async def _rescue(self, refused: Any, reason: str) -> bool:
        """The reserve takes over and gets every sentence again. False when there is none, or he already heard a word."""
        async with self._one:
            if self._session is not refused:
                return not self.failed              # somebody else was quicker
            if self.dead or self.started or self._reserve is None:
                self.failed = self.failed or reason
                return False
            make, self._reserve = self._reserve, None
            logger.warning("[voice] refused (%s), the reserve speaks", reason)
            self._on_refused(reason)
            self._session = self._made(make)
            self._fed, self._fed_at, self._starts, self._ends, self._timed = 0, None, [], [], 0
            for sentence in self.sentences:
                sentence.start_ms, sentence.end_ms, sentence.announced = None, None, False
            asyncio.ensure_future(_quietly(refused.abort()))
            try:
                await self._session.open()
            except Exception as error:  # noqa: BLE001 - then the answer is a caption
                self.failed = type(error).__name__
                return False
            return True

    async def _deliver(self) -> bool:
        """Give the session what it has not got yet, in order."""
        while not self.dead and not self.failed:
            session = self._session
            try:
                async with self._one:
                    if self._session is not session:
                        continue
                    if self._fed >= len(self.sentences):
                        return True
                    if getattr(session, "error", None):
                        raise RuntimeError("refused")
                    sentence = self.sentences[self._fed]
                    self._fed_at = self._fed_at or time.monotonic()
                    spoken = speak_numbers(sentence.text)
                    await asyncio.wait_for(session.feed(spoken, flush=sentence.flush), FEED_LIMIT_S)
                    self._fed += 1
                    self.characters += len(spoken)
            except Exception as error:  # noqa: BLE001
                await self._rescue(session, type(error).__name__)
        return False

    async def speak(self, text: str, *, flush: bool = False, kept: bool = True) -> Optional[Sentence]:
        """Queue one piece. The voice gets words for the digits; the sentence keeps the digits."""
        if self.dead or not re.search(r"\w", text):
            return None
        spoken = speak_numbers(text)
        size = len(re.sub(r"\s", "", apply_diacritics(spoken)))
        sentence = Sentence(len(self.sentences) + 1, text, (self._letters, self._letters + size), kept=kept, flush=flush)
        self._letters += size
        self.sentences.append(sentence)
        if self._opening is None:
            self.open()
        if not await asyncio.shield(self._opening) or not await self._deliver():
            self._problem()
        return sentence

    def _problem(self) -> None:
        if not self.dead and self.failed:
            self._on_problem(self.failed)

    # ── times ──

    def _times(self, chars: list[str], starts: list[int], durations: list[int]) -> None:
        for char, start, duration in zip(chars, starts, durations):
            if not char.isspace():
                self._starts.append(start)
                self._ends.append(start + duration)
        self._timed = len(self._starts)
        for sentence in self.sentences:
            first, last = sentence.letters
            if sentence.start_ms is None and first < self._timed:
                sentence.start_ms = self._starts[first]
            if last <= self._timed and last > first:
                sentence.end_ms = self._ends[last - 1]

    def position_ms(self) -> int:
        """How much of this turn's audio he has heard."""
        return int(self._session.played_seconds() * 1000)

    @property
    def started(self) -> bool:
        return self._session.played_seconds() > 0

    def _guess(self, sentence: Sentence) -> tuple[int, int]:
        """Its place when the provider gave no times for it."""
        start = sentence.start_ms
        if start is None:
            before = [s for s in self.sentences if s.id < sentence.id]
            start = sum(self._guess(before[-1])) if before else 0
        if sentence.end_ms is not None:
            return start, max(1, sentence.end_ms - start)
        return start, max(200, int((sentence.letters[1] - sentence.letters[0]) * 1.2 / CHARS_PER_S * 1000))

    async def _announce(self) -> None:
        """Send `say` once the place of a sentence is known, and note the first sound."""
        while not self.dead:
            if self.started and self.first_audio_at is None:
                self.first_audio_at = time.monotonic() - self._session.played_seconds()
            session = self._session
            refused = "refused" if getattr(session, "error", None) else ""
            if not self.started and (refused or (self._fed_at and time.monotonic() - self._fed_at > SOUND_LIMIT_S)):
                if await self._rescue(session, refused or "no sound") and await self._deliver():
                    continue
                self._problem()
                await self._session.abort()           # also frees whoever waits in finish()
                return
            for sentence in self.sentences:
                if sentence.announced:
                    continue
                late = self.started and self._guess(sentence)[0] <= self.position_ms()
                if sentence.end_ms is None and not late:
                    break
                sentence.announced = True
                self._on_say(sentence, *self._guess(sentence))
            await asyncio.sleep(POLL_S)

    async def wait_for(self, sentence_id: int) -> bool:
        """Returns when the sentence starts playing. False when the voice was cut before it.
        A sentence that never comes (a mark at the very end) counts as the last one."""
        while not self.dead:
            if self.complete:
                sentence_id = min(sentence_id, len(self.sentences))
            sentence = next((s for s in self.sentences if s.id == sentence_id), None)
            if sentence is not None and self.started and self._guess(sentence)[0] <= self.position_ms():
                return True
            await asyncio.sleep(POLL_S)
        return False

    def heard_text(self) -> str:
        """The words that were really spoken, in their written form."""
        now, out = self.position_ms(), []
        for sentence in self.sentences:
            start, length = self._guess(sentence)
            if now <= start or not self.started:
                break
            if not sentence.kept:
                continue
            if now >= start + length:
                out.append(sentence.text)
                continue
            first, last = sentence.letters
            if last <= self._timed:
                share = sum(self._ends[i] <= now for i in range(first, last)) / max(1, last - first)
            else:
                share = (now - start) / length
            words = sentence.text.split()
            out.append(" ".join(words[:int(share * len(words))]))
            break
        return " ".join(part for part in out if part).strip()

    def time_of(self, position_ms: int) -> Optional[float]:
        """The clock time at which a place in the audio was heard (no gaps assumed)."""
        return self.first_audio_at + position_ms / 1000 if self.first_audio_at is not None else None

    # ── endings ──

    def hush(self) -> None:
        """Silence before anything else is done about the end; `abort` follows."""
        stop = getattr(self._session, "hush", None)
        if stop is not None:
            stop()

    async def finish(self) -> None:
        """Say the end and wait until everything was heard."""
        self.complete = True
        if self.dead:
            return
        if not self.sentences:
            await self.abort()
            return
        if self._opening is None or not await asyncio.shield(self._opening) or self.dead or self.failed:
            self._problem()
            return
        try:
            while await self._deliver():
                session = self._session
                try:
                    await session.close()
                except Exception as error:  # noqa: BLE001
                    if self._session is session and not await self._rescue(session, type(error).__name__):
                        logger.warning("[voice] ended badly (%s)", self.failed)
                        break
                if self._session is session:
                    break                             # nobody took over meanwhile, so everything was heard
            self._problem()
        finally:
            await asyncio.sleep(0)
            for sentence in self.sentences:
                if not sentence.announced and not self.dead and not self.failed:
                    sentence.announced = True
                    self._on_say(sentence, *self._guess(sentence))
            if self._watch:
                self._watch.cancel()

    def let_go(self) -> None:
        """The question is over: nobody is told any more, and it does not stay in the memory because of us."""
        self._on_say, self._on_problem = (lambda *a: None), (lambda reason: None)

    async def abort(self) -> None:
        """Silence now."""
        self.dead = True
        if self._watch:
            self._watch.cancel()
        if self._opening is not None and not self._opening.done():
            return                    # _open() sees `dead` and closes what it opened
        try:
            await self._session.abort()
        except Exception as error:  # noqa: BLE001 - silencing must always end
            logger.warning("[voice] abort (%s)", type(error).__name__)


async def _quietly(work: Any) -> None:
    await asyncio.gather(work, return_exceptions=True)


__all__ = ["Sentence", "TimedSession", "Voice"]
